"""Lip sync from word timings: words -> syllables -> mouth states on 2s.

Input: vo_words.json = [{"w": "the", "s": 0.00, "e": 0.12}, ...] (seconds),
the same file the Blender kit produces with cartoon-daily/tools/words.py.
Mouth chatter runs on 2s (8 frames at 24 fps); m/b/p start closed for 3 frames,
f/v starts on a teeth shape; the nod lands on stressed (long) words.
"""
import json

STRESSED_MIN = 0.30  # seconds: words this long get a head nod


def load_words(path):
    with open(path) as f:
        return json.load(f)


def words_in_frame_range(words, fps, T0, f0, f1):
    """Yield (frame, word, frame_in_word, word_frames, stressed) for a shot."""
    for w in words:
        s0 = max(w["s"], T0)
        s1 = min(w["e"], T0 + (f1 - f0 + 1) / fps)
        if s1 <= s0:
            continue
        wf0 = f0 + round((s0 - T0) * fps)
        wf1 = f0 + round((s1 - T0) * fps)
        span = max(1, wf1 - wf0)
        stressed = (w["e"] - w["s"]) >= STRESSED_MIN
        for fr in range(wf0, wf1 + 1):
            if f0 <= fr <= f1:
                yield fr, w["w"], fr - wf0, span, stressed
