// Renders one clip of a track the way Segue's engine would play it, block by
// block, with key lock switching itself in and out (docs in README.md).
//
//   keylock ENGINE MODE IN.f32 RATE START LENGTH SPEED T0 RAMP HOLD OUT.f32
//
// ENGINE  signalsmith | rubberband | bungee
// MODE    switch     bypassed at 0 %, key lock fades in when the tempo moves
//         fade       the same, but with a plain 20 ms crossfade on the way back
//         always     key lock on the whole time
//         varispeed  no key lock: pitch follows the tempo
//         broken     a deliberately bad switch, to check the listener
// The tempo leaves 0 % at T0, reaches SPEED (1.04 = +4 %) after RAMP seconds,
// holds for HOLD, and ramps back. Times in seconds, audio is stereo float32.
//
// Order of the parts: file -> corrector (pitch / speed) -> resampler at the
// playhead. The resampler comes last, so tempo moves take effect at once and
// both paths always share one playhead. The corrector's latency is hidden by
// reading ahead in the file; it only shows as a short delay of the *pitch*
// correction, which no player can avoid because the tempo is not known ahead.
#include <algorithm>
#include <cmath>
#include <complex>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <stdexcept>
#include <string>
#include <vector>

#include "bungee/Stream.h"
#include "rubberband/RubberBandStretcher.h"
#include "signalsmith-stretch.h"

static const int BLOCK = 256;        // one sound card buffer
static const double FADE = 0.020;    // bypass <-> key lock crossfade
static const double SETTLE = 0.25;   // key lock runs on this long at 0 % ...
static const double HOME = 0.25;     // ... then turns back into the file
static const double PREROLL = 1.5;   // corrector is warm before the clip

struct Source {
  FILE *f;
  long frames;
  std::vector<float> io;
  explicit Source(const char *path) : f(fopen(path, "rb")) {
    if (!f) throw std::runtime_error("cannot open input");
    fseek(f, 0, SEEK_END);
    frames = ftell(f) / 8;
  }
  ~Source() { fclose(f); }
  // Silence outside the file.
  void read(long pos, int n, float *l, float *r) {
    std::fill(l, l + n, 0.f);
    std::fill(r, r + n, 0.f);
    long a = std::max(pos, 0L), b = std::min(pos + n, frames);
    if (a >= b) return;
    io.resize((b - a) * 2);
    fseek(f, a * 8, SEEK_SET);
    if (fread(io.data(), 8, b - a, f) != size_t(b - a)) throw std::runtime_error("short read");
    for (long i = a; i < b; i++) l[i - pos] = io[(i - a) * 2], r[i - pos] = io[(i - a) * 2 + 1];
  }
};

// A pitch shifter that reads the file itself. Output frame k belongs to file
// frame start + k, for every engine: latency is dealt with in here.
struct Corrector {
  Source &src;
  long in;  // next file frame to feed
  std::vector<float> a[2], b[2];
  float *ip[2], *op[2];
  Corrector(Source &s, long start) : src(s), in(start) {}
  virtual ~Corrector() {}
  void feed(int n) {
    for (int c = 0; c < 2; c++) a[c].resize(std::max(n, 1)), ip[c] = a[c].data();
    src.read(in, n, ip[0], ip[1]);
    in += n;
  }
  void room(int n) {
    for (int c = 0; c < 2; c++) b[c].assign(n, 0.f), op[c] = b[c].data();
  }
  virtual void pull(double pitch) = 0;  // BLOCK frames into op
};

struct Signalsmith : Corrector {
  signalsmith::stretch::SignalsmithStretch<float> s{1};  // fixed seed
  Signalsmith(Source &src, long start, double rate, double pitch) : Corrector(src, start) {
    s.presetDefault(2, rate, true);
    int skip = s.inputLatency() + s.outputLatency();
    in -= PREROLL * rate;
    long lead = start - in + skip;
    in -= (BLOCK - lead % BLOCK) % BLOCK;
    for (lead = start - in + skip; lead > 0; lead -= BLOCK) pull(pitch);
  }
  void pull(double pitch) override {
    s.setTransposeFactor(pitch);
    feed(BLOCK);
    room(BLOCK);
    s.process(ip, BLOCK, op, BLOCK);
  }
};

struct RubberBandR3 : Corrector {
  typedef RubberBand::RubberBandStretcher R;
  R s;
  RubberBandR3(Source &src, long start, double rate, double pitch)
      : Corrector(src, start),
        s(rate, 2, R::OptionProcessRealTime | R::OptionEngineFiner | R::OptionChannelsTogether |
                       R::OptionPitchHighConsistency) {
    s.setMaxProcessSize(8192);
    // The first frame out belongs to file frame in + pad - delay.
    int pad = s.getPreferredStartPad(), delay = s.getStartDelay();
    in -= long(PREROLL * rate) + pad;
    long lead = start - in + delay - pad;
    feed(pad);
    if (pad) s.process(ip, pad, false);
    if (lead % BLOCK) take(lead % BLOCK);
    for (lead -= lead % BLOCK; lead > 0; lead -= BLOCK) pull(pitch);
  }
  void take(int n) {
    while (s.available() < n) {
      int need = std::min<int>(std::max<int>(s.getSamplesRequired(), 1), 4096);
      feed(need);
      s.process(ip, need, false);
    }
    room(n);
    s.retrieve(op, n);
  }
  void pull(double pitch) override {
    s.setPitchScale(pitch);
    take(BLOCK);
  }
};

struct BungeeBasic : Corrector {
  Bungee::Stretcher<Bungee::Basic> st;
  Bungee::Stream<Bungee::Basic> s;
  BungeeBasic(Source &src, long start, double rate, double pitch)
      : Corrector(src, start), st({int(rate), int(rate)}, 2), s(st, BLOCK, 2) {
    int skip = latency(rate);
    in -= PREROLL * rate;
    in -= (BLOCK - (start - in + skip) % BLOCK) % BLOCK;
    for (long lead = start - in + skip; lead > 0; lead -= BLOCK) pull(pitch);
  }
  // Bungee only knows its latency once it is running.
  static int latency(double rate) {
    Bungee::Stretcher<Bungee::Basic> st({int(rate), int(rate)}, 2);
    Bungee::Stream<Bungee::Basic> s(st, BLOCK, 2);
    std::vector<float> quiet(BLOCK), out(BLOCK + 8);
    const float *i[2] = {quiet.data(), quiet.data()};
    float *o[2] = {out.data(), out.data()};
    for (int fed = 0; fed < 2 * st.maxInputFrameCount(); fed += BLOCK) s.process(i, o, BLOCK, BLOCK, 1);
    return int(lround(s.latency()));
  }
  void pull(double pitch) override {
    feed(BLOCK);
    room(BLOCK + 8);
    s.process(ip, op, BLOCK, BLOCK, pitch);
  }
};

// Windowed sinc, exact at whole frames.
struct Interpolator {
  static const int HALF = 32, STEPS = 1024;
  std::vector<double> t;
  Interpolator() : t((2 * HALF) * STEPS + 2, 0.) {
    auto i0 = [](double x) {
      double s = 1, k = 1;
      for (int i = 1; i < 40; i++) k *= (x / 2 / i) * (x / 2 / i), s += k;
      return s;
    };
    for (int i = 0; i <= 2 * HALF * STEPS; i++) {
      double x = double(i) / STEPS - HALF, w = x / HALF;
      t[i] = (x == 0 ? 1 : sin(M_PI * x) / (M_PI * x)) * i0(10 * sqrt(std::max(0., 1 - w * w))) / i0(10);
    }
  }
  float at(const float *x, double frac) const {  // x points at the whole frame
    if (frac == 0) return x[0];
    double s = 0;
    for (int k = -HALF + 1; k <= HALF; k++) {
      double p = (k - frac + HALF) * STEPS;
      int i = int(p);
      s += x[k] * (t[i] + (t[i + 1] - t[i]) * (p - i));
    }
    return float(s);
  }
};

// The way back to the file. At 0 % Rubber Band finds back to the file's phases
// by itself; Signalsmith and Bungee keep whatever phase they ended up with, for
// good, so a plain crossfade can cancel the bass. This turns each partial the
// short way round to the file's phase over `n` frames, for every engine alike.
// `wet` and `dry` must have WIN frames on both sides. WIN is a power of two.
typedef std::complex<double> Cx;
static void fft(std::vector<Cx> &x, int sign) {
  size_t n = x.size();
  for (size_t i = 1, j = 0; i < n; i++) {
    size_t bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    if (i < (j ^= bit)) std::swap(x[i], x[j]);
  }
  for (size_t len = 2; len <= n; len *= 2) {
    std::vector<Cx> w(len / 2);
    for (size_t k = 0; k < len / 2; k++) w[k] = std::polar(1., sign * 2 * M_PI * k / len);
    for (size_t i = 0; i < n; i += len)
      for (size_t k = 0; k < len / 2; k++) {
        Cx a = x[i + k], b = x[i + k + len / 2] * w[k];
        x[i + k] = a + b, x[i + k + len / 2] = a - b;
      }
  }
}

static void turnHome(const float *const wet[2], const float *const dry[2], int n, int win,
                     std::vector<float> out[2]) {
  const int hop = win / 4, bins = win / 2 + 1;
  std::vector<double> hann(win), sum[2], turned(bins, 0.);
  for (int i = 0; i < win; i++) hann[i] = 0.5 - 0.5 * cos(2 * M_PI * i / win);
  for (auto &s : sum) s.assign(n + 2 * win, 0.);
  for (int at = -win + hop; at < n; at += hop) {
    double amount = std::max(0., std::min(1., double(at + win / 2) / n));
    std::vector<Cx> w[2], d[2], cross(bins);
    for (int c = 0; c < 2; c++) {
      w[c].resize(win), d[c].resize(win);
      for (int i = 0; i < win; i++) w[c][i] = wet[c][at + i] * hann[i], d[c][i] = dry[c][at + i] * hann[i];
      fft(w[c], -1), fft(d[c], -1);
      for (int b = 0; b < bins; b++) cross[b] += d[c][b] * std::conj(w[c][b]);
    }
    std::vector<Cx> turn(bins), near(bins);
    for (int b = 0; b < bins; b++)
      for (int k = std::max(0, b - 2); k <= std::min(bins - 1, b + 2); k++) near[b] += cross[k];
    std::vector<double> angle(bins);
    for (int b = 0; b < bins; b++) {
      // Bins of one partial must turn the same way round, or it cancels itself
      // when it is half a turn off. So each bin follows the strongest near it.
      int peak = b;
      for (int k = std::max(0, b - 3); k <= std::min(bins - 1, b + 3); k++)
        if (std::norm(near[k]) > std::norm(near[peak])) peak = k;
      double lead = std::arg(near[peak]), a = std::arg(near[b]);
      // Near half a turn either way is short: keep the direction it had.
      if (std::abs(lead) > 2.8) lead += 2 * M_PI * std::round((turned[peak] - lead) / (2 * M_PI));
      angle[b] = a + 2 * M_PI * std::round((lead - a) / (2 * M_PI));
      turn[b] = std::polar(1., angle[b] * amount);
    }
    turned = angle;
    for (int c = 0; c < 2; c++) {
      for (int b = 0; b < bins; b++) {
        Cx y = w[c][b] * turn[b];
        y = y * (1 - amount) + d[c][b] * std::polar(1., turned[b] * (amount - 1)) * amount;
        w[c][b] = y;
        if (b && b < win / 2) w[c][win - b] = std::conj(y);
      }
      w[c][0] = w[c][0].real(), w[c][win / 2] = w[c][win / 2].real();
      fft(w[c], 1);
      for (int i = 0; i < win; i++) sum[c][at + win + i] += w[c][i].real() * hann[i] / win / 1.5;
    }
  }
  for (int c = 0; c < 2; c++) out[c].assign(sum[c].begin() + win, sum[c].begin() + win + n);
}

int main(int argc, char **v) try {
  if (argc != 12) throw std::runtime_error("expected 11 arguments");
  std::string engine = v[1], mode = v[2];
  Source src(v[3]);
  const double rate = atof(v[4]), length = atof(v[6]), speed = atof(v[7]);
  const long start = lround(atof(v[5]) * rate), frames = lround(length * rate);
  const double t0 = atof(v[8]), ramp = std::max(atof(v[9]), 1e-9), hold = atof(v[10]);
  const bool always = mode == "always", vari = mode == "varispeed", broken = mode == "broken", fade = mode == "fade";
  if (!always && !vari && !broken && !fade && mode != "switch") throw std::runtime_error("unknown mode");

  const int H = Interpolator::HALF;
  const long base = start - H;  // file frame of dry[0] and wet[0]
  auto speedAt = [&](double t) {
    double up = (t - t0) / ramp, down = (t0 + ramp + hold + ramp - t) / ramp;
    return 1 + (speed - 1) * std::max(0., std::min(1., std::min(up, down)));
  };

  std::unique_ptr<Corrector> corr;
  if (engine == "signalsmith") corr.reset(new Signalsmith(src, base, rate, 1 / speedAt(0)));
  else if (engine == "rubberband") corr.reset(new RubberBandR3(src, base, rate, 1 / speedAt(0)));
  else if (engine == "bungee") corr.reset(new BungeeBasic(src, base, rate, 1 / speedAt(0)));
  else throw std::runtime_error("unknown engine");

  Interpolator lerp;
  std::vector<float> dry[2], wet[2], out(frames * 2);
  double pos = H, mix = always ? 1 : 0, glide = 0;
  long still = 0, glideLeft = 0;  // frames since the tempo came back to 0 %
  bool moved = false;
  std::vector<float> home[2];
  const int win = rate > 50000 ? 8192 : 4096, homeLen = lround(HOME * rate);
  const long settle = lround(SETTLE * rate);
  const int bad = broken ? int(0.015 * rate) : 0;

  for (long i = 0; i < frames; i++) {
    double r = speedAt(i / rate);
    if (r != 1) {
      moved = true;
      still = 0;
    } else if (moved && ++still == 1) {
      // Land on a whole frame while key lock still runs: at most one frame in
      // 0.2 s, far below hearing, and after it the bypass is the file again.
      glideLeft = lround(0.2 * rate);
      glide = (ceil(pos) - pos) / glideLeft;
    }
    bool turning = moved && mode == "switch" && r == 1 && still >= settle && still < settle + homeLen;
    if (i % BLOCK == 0 || (turning && still == settle)) {
      long need = long(pos + BLOCK * 1.5) + H + 2 + (turning ? homeLen + win : 0);
      while (long(wet[0].size()) < need + bad) {
        corr->pull(1 / r);
        for (int c = 0; c < 2; c++) wet[c].insert(wet[c].end(), corr->op[c], corr->op[c] + BLOCK);
      }
      long have = dry[0].size();
      if (have < need) {
        for (int c = 0; c < 2; c++) dry[c].resize(need);
        src.read(base + have, need - have, &dry[0][have], &dry[1][have]);
      }
    }
    if (turning) {
      if (still == settle) {
        const float *w[2] = {&wet[0][long(pos)], &wet[1][long(pos)]}, *d[2] = {&dry[0][long(pos)], &dry[1][long(pos)]};
        turnHome(w, d, homeLen, win, home);
      }
      for (int c = 0; c < 2; c++) out[i * 2 + c] = home[c][still - settle];
      mix = 0;
      pos += 1;
      continue;
    }
    bool want = always || (!vari && moved && (r != 1 || still < (broken ? 1 : settle)));
    double step = broken ? 1 : 1 / (FADE * rate);
    mix = std::max(0., std::min(1., mix + (want ? step : -step)));

    long whole = long(pos);
    double frac = pos - whole;
    for (int c = 0; c < 2; c++) {
      float y = mix < 1 ? lerp.at(&dry[c][whole], frac) : 0;
      if (mix > 0) {
        float w = lerp.at(&wet[c][whole + bad], frac) * (broken ? 0.6f : 1.f);
        y = mix < 1 ? float(y + (w - y) * mix) : w;
      }
      out[i * 2 + c] = y;
    }
    if (glideLeft > 0) {
      pos += 1 + glide;
      if (--glideLeft == 0) pos = round(pos);
    } else {
      pos += r;
    }
  }
  FILE *f = fopen(v[11], "wb");
  if (!f || fwrite(out.data(), 8, frames, f) != size_t(frames) || fclose(f)) throw std::runtime_error("cannot write output");
} catch (const std::exception &e) {
  fprintf(stderr, "keylock: %s\n", e.what());
  return 1;
}
