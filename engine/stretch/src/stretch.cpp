// The little of Signalsmith Stretch that lib.rs uses, on frames of two channels.
#include "signalsmith-stretch.h"

using Stretch = signalsmith::stretch::SignalsmithStretch<float>;

namespace {
struct Channel {
  float *at;
  float &operator[](int i) const { return at[i * 2]; }
};
struct Frames {
  float *at;
  Channel operator[](int channel) const { return {at + channel}; }
};
}  // namespace

extern "C" {
Stretch *stretch_new(float rate) {
  auto *s = new Stretch(1);  // a fixed seed: the same sound every time
  s->presetDefault(2, rate);
  return s;
}
void stretch_free(Stretch *s) { delete s; }
void stretch_reset(Stretch *s) { s->reset(); }
int stretch_input_latency(const Stretch *s) { return s->inputLatency(); }
int stretch_output_latency(const Stretch *s) { return s->outputLatency(); }
void stretch_pitch(Stretch *s, float factor) { s->setTransposeFactor(factor); }
void stretch_seek(Stretch *s, const float *in, int frames) {
  s->seek(Frames{const_cast<float *>(in)}, frames, 1.0);
}
void stretch_process(Stretch *s, const float *in, float *out, int frames) {
  s->process(Frames{const_cast<float *>(in)}, frames, Frames{out}, frames);
}
}
