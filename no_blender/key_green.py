"""Chroma-key a bright-green generator background to transparency, with despill.

Usage:
  python -I no_blender/key_green.py in.png out.png [--tol 0.30] [--spill 0.5]

Works on character sheets and on street layers whose sky was generated on green.
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageFilter


def key_green(path_in, path_out, tol=0.30, spill=0.5, blur=1.0):
    img = Image.open(path_in).convert("RGB")
    a = np.asarray(img, dtype=np.float32) / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # greenness: how far g exceeds max(r, b)
    greenness = g - np.maximum(r, b)
    alpha = np.clip(1.0 - (greenness / max(1e-6, tol)), 0.0, 1.0)
    # hard floor: nearly pure green -> 0
    alpha[greenness > tol] = 0.0
    alpha[greenness < -0.05] = 1.0
    # despill: clamp green to the mean of r/b where alpha is partial
    spill_fix = (r + b) / 2.0
    g2 = np.where((greenness > 0) & (alpha > 0), np.minimum(g, spill_fix + spill * (g - spill_fix)), g)
    out = np.zeros(a.shape[:2] + (4,), dtype=np.float32)
    out[..., 0] = r
    out[..., 1] = g2
    out[..., 2] = b
    out[..., 3] = alpha
    res = Image.fromarray((out * 255).astype(np.uint8), "RGBA")
    if blur > 0:
        res.putalpha(res.getchannel("A").filter(ImageFilter.GaussianBlur(blur)))
    res.save(path_out)
    cov = float(alpha.mean())
    print(f"keyed {path_in} -> {path_out} (kept {cov * 100:.0f}% of pixels)")
    return cov


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--tol", type=float, default=0.30)
    ap.add_argument("--spill", type=float, default=0.5)
    ap.add_argument("--blur", type=float, default=1.0)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.output)), exist_ok=True)
    key_green(a.input, a.output, a.tol, a.spill, a.blur)


if __name__ == "__main__":
    main()
