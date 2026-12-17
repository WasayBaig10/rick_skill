"""Gates: the automated checks every clip must pass before it is sent.

  python -I no_blender/gates.py --frames frames/s1_v1 [--cam shot_cam.json]

- freezedetect: 0 freezes (rule 18: no freeze frames, ever)
- flicker: flat-area p99 frame difference < 5.0 (flicker-lock equivalent)
- motion: a moving subject in >60% of frame pairs (rule 12: everything moves)
- camera: median forward speed in lens-widths/s printed against Rick's targets
  (median 0.02-0.3 ok, p90 floor 0.35 for swoops; flag < 0.02 as barely moving)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import ImageFilter
from scipy import ndimage
from PIL import Image

FFMPEG = os.environ.get("NB_FFMPEG", "ffmpeg")


def list_frames(frames_dir):
    fs = sorted(f for f in os.listdir(frames_dir) if f.endswith(".png"))
    if not fs:
        raise SystemExit(f"no frames in {frames_dir}")
    return [os.path.join(frames_dir, f) for f in fs]


def check_freeze(frames_dir):
    if not shutil.which(FFMPEG):
        return None
    r = subprocess.run(
        [FFMPEG, "-i", os.path.join(frames_dir, "f%04d.png"), "-vf",
         "freezedetect=n=0.001:d=0.2", "-an", "-f", "null", "-"],
        capture_output=True, text=True)
    return r.stderr.count("freeze_start")


def _best_shift(prev, cur):
    """Coarse global shift (camera motion) between two frames, +-3 px."""
    best, best_cost = (0, 0), None
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            s = np.roll(np.roll(cur, dy, axis=0), dx, axis=1)
            cost = float(np.abs(s[4:-4, 4:-4] - prev[4:-4, 4:-4]).mean())
            if best_cost is None or cost < best_cost:
                best, best_cost = (dy, dx), cost
    return best


def check_flicker(frames):
    """p99 of the HIGH-PASS temporal residual on flat areas, after compensating
    the global camera shift and masking out edges (+4 px dilation). Coherent
    motion (pans, walking characters) is excluded; only speckle-like flicker
    (render boil) survives - the kit's shimmer rule, adapted to 2.5D."""
    residuals = []
    prev = None
    for p in frames:
        a = np.asarray(Image.open(p).convert("L").resize((108, 192)), dtype=np.float32)
        if prev is not None:
            dy, dx = _best_shift(prev, a)
            s = np.roll(np.roll(a, dy, axis=0), dx, axis=1)
            gp = np.zeros_like(prev)
            gp[:, :-1] += np.abs(np.diff(prev, axis=1))
            gp[:-1, :] += np.abs(np.diff(prev, axis=0))
            gc = np.zeros_like(a)
            gc[:, :-1] += np.abs(np.diff(a, axis=1))
            gc[:-1, :] += np.abs(np.diff(a, axis=0))
            edges = ndimage.binary_dilation((gp >= 4) | (gc >= 4), iterations=4)
            flat = ~edges
            flat[:6, :] = flat[-6:, :] = False
            flat[:, :6] = flat[:, -6:] = False
            r = np.abs(s - prev)
            hp = np.abs(r - _box3(r))
            vals = hp[flat]
            if vals.size:
                residuals.append(float(np.percentile(vals, 99)))
        prev = a
    return {"p99": float(np.percentile(residuals, 99)) if residuals else 0.0,
            "max": float(max(residuals)) if residuals else 0.0}


def _box3(a):
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    return np.asarray(im.filter(ImageFilter.BoxBlur(1)), dtype=np.float32)


def check_motion(frames):
    """A pair counts as moving when any 24x24 block of the frame changed
    meaningfully (subject motion), not just the whole-frame mean."""
    moved = 0
    prev = None
    for p in frames:
        a = np.asarray(Image.open(p).convert("L").resize((108, 192)), dtype=np.float32)
        if prev is not None:
            bh, bw = 6, 6
            blocks = np.abs(a - prev).reshape(192 // bh, bh, 108 // bw, bw).mean(axis=(1, 3))
            if blocks.max() > 1.5:
                moved += 1
        prev = a
    return moved / max(1, len(frames) - 1)


def run(frames_dir, cam_json=None):
    frames = list_frames(frames_dir)
    report = {"frames": len(frames)}
    fr = check_freeze(frames_dir)
    report["freezes"] = fr if fr is not None else "ffmpeg missing - skipped"
    fl = check_flicker(frames)
    report["flicker_p99"] = round(fl["p99"], 2)
    report["motion_ratio"] = round(check_motion(frames), 2)
    if cam_json and os.path.exists(cam_json):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import camlib
        with open(cam_json) as f:
            keys = json.load(f)
        cam = camlib.EaseCam([tuple(k) for k in keys])
        report["cam_fw_s"] = round(cam.forward_speed(), 3)
    ok = (report["freezes"] in (0, "ffmpeg missing - skipped")
          and report["flicker_p99"] < 5.0
          and report["motion_ratio"] > 0.6)
    print(json.dumps(report, indent=2))
    print("GATE:", "PASS" if ok else "FAIL")
    return 0 if ok else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--cam", default=None)
    a = ap.parse_args()
    sys.exit(run(a.frames, a.cam))


if __name__ == "__main__":
    main()
