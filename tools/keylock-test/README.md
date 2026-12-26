# Key lock by ear

Check 1 of the Segue design: which stretcher can switch in and out without you hearing it? (#209)

```
python3 tools/keylock-test/app.py
```

Needs `ffmpeg` (`brew install ffmpeg`) and Apple's command line tools (`xcode-select --install`). The first run fetches Signalsmith Stretch, Rubber Band and Bungee at fixed commits and builds them; that takes a minute or two. A page opens. Choose three tracks and listen, about half an hour in all. Answers are saved as you go. Everything lands in `.work/`, which git ignores, and your files are only read.

## What you hear

| Part | A against B | Counts |
|---|---|---|
| Warm-up, 3 tries | Clean, against a deliberately bad switch | No, you are told the answer |
| Small moves, 10 per stretcher | Tempo moves 0.25 %. One clip lets pitch follow (4 cents, about unhearable, so it is untouched sound). The other switches key lock in and out | Yes |
| Big moves, 10 per stretcher | Tempo moves 2 or 4 %. Key lock on all the time, against switching in and out | Yes |
| Hidden bad switches, 5 | As the warm-up | Miss two and the run does not count |
| Best and worst, 6 rounds | The three stretchers at +6 and -6 %, matched in loudness | Settles it between those that pass |

**Pass:** the switch is picked in at most 14 of 20. A stretcher picked 9 or 10 times out of 10 in either half is flagged even if the total passes.

There is no clean recording of a real track at +4 % in its own key, so nothing can be the "right answer" for a big move. That is why the two halves ask different things, and why sound quality at 6 % is a separate comparison.

**What makes it fair:** all three stretchers get the same moments, in mixed order. A and B have the same timing, and the loop point is faded. The page is not told which stretcher plays or where the switch is, and there are no scores until the end.

**What a pass does not prove:** someone who hears the switch 3 times out of 4 when it is there still passes more than a third of the time. Close scores are worth a second run.

## How the switch works (`keylock.cpp`)

file → pitch corrector → resampler at the playhead → fade against the file

- **0 %:** the output is the file, bit for bit. Safari may still convert it if the sound card runs at another rate.
- **Tempo moves:** the resampler comes last, so speed changes at once and both paths share one playhead. The corrector is already warm and fades in over 20 ms. Its pitch follows a little later, by the stretcher's own latency.
- **Back to 0 %:** the playhead glides onto a whole frame (at most one frame over 0.2 s). Key lock runs on for 0.25 s, then turns back into the file over another 0.25 s.

The last step is an addition to the design. A plain 20 ms crossfade only suits Rubber Band, which finds the file's phases again by itself. Signalsmith and Bungee keep whatever phase they ended with, sometimes nearly upside down, so a plain fade cancels notes. Here each partial is turned the short way round to the file instead.

## Measured, not heard

Lowest level on the way back, against the quieter of the two paths. A 25 s drum and bass excerpt, 20 returns per stretcher:

| Stretcher | Plain fade, mids: median / worst | Turned home, mids: median / worst |
|---|---|---|
| Signalsmith | -2.2 / -9.4 dB | -0.6 / -1.8 dB |
| Rubber Band R3 | -0.3 / -3.4 dB | -0.1 / -0.9 dB |
| Bungee | -2.2 / -5.5 dB | -0.8 / -2.7 dB |

- **Rubber Band dips by itself** when it returns to 0 %: up to 9 dB in a held synthetic 55 Hz bass, for about 0.3 s. This happens in the stretcher, so fading differently does not help. In the big moves it is in both clips, so only the small moves can catch it.
- **Bungee** can still lose a held pure tone on the way back (17 dB in the worst synthetic case).

Not covered: loops, jumps, scratching, a second move before the first has settled, and CPU load.

`python test_keylock.py` checks the sound path, the scoring and the page.
