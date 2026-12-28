"""The key a tag holds, as a Camelot code ('8A'), however it was written."""
import re

from mixscore import key_name, parse_key

_TONICS = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}
_MUSICAL = re.compile(r'([A-G])([#♯b♭]?)\s*(m|min|minor|maj|major|)', re.IGNORECASE)


def camelot(tag):
    """'Am', 'A minor', '8a' and '1m' (Open Key) -> '8A'. Unknown -> None."""
    text = (tag or '').strip()
    if parse_key(text) is not None:
        return key_name(parse_key(text))
    open_key = re.fullmatch(r'(1[0-2]|[1-9])([md])', text, re.IGNORECASE)
    if open_key:
        number = (int(open_key[1]) + 6) % 12 + 1
        return f"{number}{'A' if open_key[2].lower() == 'm' else 'B'}"
    found = _MUSICAL.fullmatch(text)
    if not found:
        return None
    letter, sign, mode = found.groups()
    pitch = _TONICS[letter.upper()] + {'': 0, '#': 1, '♯': 1, 'b': -1, '♭': -1}[sign]
    minor = mode == 'm' or mode.lower() in ('min', 'minor')  # 'M' alone is major
    if mode == 'M':
        minor = False
    # A minor key sits with its relative major, three semitones up. 8B is C.
    major = (pitch + 3 if minor else pitch) % 12
    return f"{(major * 7 + 7) % 12 + 1}{'A' if minor else 'B'}"
