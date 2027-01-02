"""
`audio_sig`: a signature of the sound in a file, not of the file (#159).

Writing tags must not change it, so only the audio bytes are hashed. Which
bytes those are is read from the container in-process; starting ffmpeg costs
more than the hashing itself.

Two kinds of signature, told apart by their prefix:

`pcm:<rate>:<channels>:<bits>:<md5>`
    The decoded samples, in the exact form FLAC keeps in its own header
    (interleaved, signed, little-endian). AIFF, WAV and FLAC of the same sound
    are therefore equal, and FLAC costs nothing. ALAC can get one too, but
    only by decoding, see `decoded()`.
`<codec>:<sha256>`
    The compressed audio as stored: MP3, AAC, ALAC and the rest.

Two different signatures only mean "not proven to be the same sound". An MP3
and a FLAC of one recording never match here; that is for identity.py to weigh.

The whole audio is always hashed. Sampling parts of it would be faster and is
wrong for this library: a clean and an explicit edit can have the same length
and differ for under a second.
"""
import hashlib
import os
import shutil
import struct
import subprocess
from array import array
from dataclasses import dataclass

from mediafile import MediaFile, UnreadableFileError

_CHUNK = 12 * 87382          # about 1 MB, whole samples at 16, 24 and 32 bit
_SF_DATALESS = 0x40000000    # macOS: the file is in iCloud, not on this disk
_FFMPEG_DIRS = ('/opt/homebrew/bin', '/usr/local/bin')


@dataclass
class Audio:
    """What one file says about itself."""
    sig: str
    codec: str
    length_ms: int
    artist: str
    title: str
    bits: int


def read(path):
    """The `Audio` in a file, or None if it can't be read right now (missing,
    drive not mounted, still in iCloud, damaged, or changed while reading)."""
    try:
        before = os.stat(path)
        if getattr(before, 'st_flags', 0) & _SF_DATALESS:
            return None      # opening it would start a download
        media = MediaFile(path)
        sig = _signature(path, media)
        after = os.stat(path)
    except (OSError, UnreadableFileError, ValueError, OverflowError,
            struct.error):
        return None
    if not sig or stat_key(before) != stat_key(after):
        return None
    return Audio(sig, media.type, round((media.length or 0) * 1000),
                 media.artist or '', media.title or '', media.bitdepth or 0)


def stat_key(st):
    """Decides if a file must be read again. Never evidence of identity."""
    return st.st_size, st.st_mtime_ns


def decoded(path, audio):
    """The `pcm:` signature of a file that stores lossless audio compressed
    (ALAC), or None. Decodes the whole file, so ask only when there is
    something to compare it with."""
    if audio.codec != 'alac' or audio.bits not in (16, 24, 32):
        return None
    media = MediaFile(path)
    digest = _ffmpeg_md5(path, '-c:a', f'pcm_s{audio.bits}le')
    return digest and _pcm(media.samplerate, media.channels, audio.bits, digest)


def _pcm(rate, channels, bits, digest):
    return f'pcm:{rate}:{channels}:{bits}:{digest}'


def _signature(path, media):
    with open(path, 'rb') as f:
        size = os.fstat(f.fileno()).st_size
        kind = media.type
        if kind == 'flac':
            info = media.mgfile.info
            # Zero means the encoder never computed it, not "equal".
            if info.md5_signature:
                return _pcm(info.sample_rate, info.channels,
                            info.bits_per_sample, f'{info.md5_signature:032x}')
            return _hash(f, kind, [_flac_frames(f, size)])
        if kind == 'aiff':
            return _aiff(f, size)
        if kind == 'wav':
            return _wav(f, size)
        if kind == 'mp3':
            return _hash(f, kind, [_without_tags(f, size)])
        if kind in ('aac', 'alac'):
            return _hash(f, kind, _mdat(f, size))
    digest = _ffmpeg_md5(path, '-c:a', 'copy')
    return digest and f'{kind}:{digest}'


# ── Hashing ──────────────────────────────────────────────────────────────

def _chunks(f, start, end):
    f.seek(start)
    left = end - start
    while left > 0:
        data = f.read(min(_CHUNK, left))
        if not data:
            return
        left -= len(data)
        yield data


def _hash(f, kind, spans):
    spans = [(a, b) for a, b in spans if b > a]
    if not spans:
        return None
    h = hashlib.sha256()
    for start, end in spans:
        for data in _chunks(f, start, end):
            h.update(data)
    return f'{kind}:{h.hexdigest()}'


def _swap(data, width):
    if width != 3:
        words = array('H' if width == 2 else 'I', data)
        words.byteswap()
        return words
    swapped = bytearray(data)
    swapped[0::3], swapped[2::3] = data[2::3], data[0::3]
    return swapped


def _hash_pcm(f, start, end, rate, channels, bits, big_endian):
    width = bits // 8
    end -= (end - start) % (width * channels)
    if end <= start:
        return None
    h = hashlib.md5(usedforsecurity=False)
    for data in _chunks(f, start, end):
        h.update(_swap(data, width) if big_endian else data)
    return _pcm(rate, channels, bits, h.hexdigest())


def _ffmpeg_md5(path, *codec):
    exe = shutil.which('ffmpeg') or shutil.which(
        'ffmpeg', path=os.pathsep.join(_FFMPEG_DIRS))
    if not exe:
        return None
    out = subprocess.run(
        [exe, '-v', 'error', '-nostdin', '-i', path, '-map', '0:a:0', *codec,
         '-f', 'md5', '-'], capture_output=True)
    text = out.stdout.decode('ascii', 'replace').strip()
    if out.returncode or not text.startswith('MD5='):
        return None
    return text[4:]


# ── Finding the audio ────────────────────────────────────────────────────

def _skip_id3v2(f, pos):
    while True:
        f.seek(pos)
        head = f.read(10)
        if len(head) < 10 or head[:3] != b'ID3':
            return pos
        size = 0
        for byte in head[6:10]:
            size = size << 7 | byte & 0x7f
        pos += 10 + size + (10 if head[5] & 0x10 else 0)


def _without_tags(f, size):
    """MP3: ID3v2 in front; ID3v1, APEv2 and Lyrics3v2 behind, in any order."""
    start, end = _skip_id3v2(f, 0), size
    while end > start:
        f.seek(max(start, end - 128))
        if end - start >= 128 and f.read(3) == b'TAG':
            end -= 128
            continue
        f.seek(max(start, end - 32))
        foot = f.read(32)
        length, _, flags = struct.unpack('<III', foot[12:24].ljust(12, b'\0'))
        if foot[:8] == b'APETAGEX' and length >= 32:
            end -= length + (32 if flags & 0x80000000 else 0)
            continue
        if foot[-9:] == b'LYRICS200' and foot[-15:-9].isdigit():
            end -= int(foot[-15:-9]) + 15
            continue
        break
    return start, end


def _flac_frames(f, size):
    pos = _skip_id3v2(f, 0) + 4
    while True:
        f.seek(pos)
        head = f.read(4)
        if len(head) < 4:
            return size, size
        pos += 4 + int.from_bytes(head[1:], 'big')
        if head[0] & 0x80:
            return pos, size


def _mdat(f, size):
    """MP4: tags live in `moov`, the audio in `mdat`."""
    spans, pos = [], 0
    while pos + 8 <= size:
        f.seek(pos)
        length, name = struct.unpack('>I4s', f.read(8))
        head = 8
        if length == 1:
            length, head = struct.unpack('>Q', f.read(8))[0], 16
        elif length == 0:
            length = size - pos
        if length < head:
            break
        if name == b'mdat':
            spans.append((pos + head, min(pos + length, size)))
        pos += length
    return spans


def _iff_chunks(f, size, fmt):
    """(name, start, end) of each chunk after a 12-byte FORM/RIFF header."""
    pos = 12
    while pos + 8 <= size:
        f.seek(pos)
        name, length = struct.unpack(fmt, f.read(8))
        yield name, pos + 8, min(pos + 8 + length, size)
        pos += 8 + length + (length & 1)


def _aiff(f, size):
    comm = ssnd = None
    for name, start, end in _iff_chunks(f, size, '>4sI'):
        if name == b'COMM':
            f.seek(start)
            comm = f.read(end - start)
        elif name == b'SSND' and end - start >= 8:
            f.seek(start)
            ssnd = start + 8 + struct.unpack('>I', f.read(4))[0], end
    if not comm or not ssnd:
        return None
    channels, _, bits = struct.unpack('>hIh', comm[:8])
    exponent, mantissa = struct.unpack('>HQ', comm[8:18])
    rate = int(mantissa * 2.0 ** ((exponent & 0x7fff) - 16383 - 63))
    layout = comm[18:22] or b'NONE'
    if bits in (16, 24, 32) and layout in (b'NONE', b'twos', b'sowt', b'in24', b'in32'):
        return _hash_pcm(f, *ssnd, rate, channels, bits, layout != b'sowt')
    return _hash(f, 'aiff', [ssnd])


def _wav(f, size):
    fmt = data = None
    for name, start, end in _iff_chunks(f, size, '<4sI'):
        if name == b'fmt ':
            f.seek(start)
            fmt = f.read(end - start)
        elif name == b'data' and data is None:
            data = start, end
    if not fmt or not data:
        return None
    layout, channels, rate, _, _, bits = struct.unpack('<HHIIHH', fmt[:16])
    if layout == 0xfffe and len(fmt) >= 26:       # WAVE_FORMAT_EXTENSIBLE
        layout = struct.unpack('<H', fmt[24:26])[0]
    if layout == 1 and bits in (16, 24, 32):
        return _hash_pcm(f, *data, rate, channels, bits, False)
    return _hash(f, 'wav', [data])
