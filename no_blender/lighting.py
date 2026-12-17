"""2.5D lighting: one key light, soft fills, real-looking shadows — faked in 2D.

Maps the kit's light rules:
- one key light: a single global direction (light_dir -1 = light from screen
  left). Card shading gradients and shadow offsets both follow it.
- day->night on a locked shot: a per-frame `tod` grade (0 = day, 1 = night)
  darkens, cools, and raises practical pools; clouds race by scrolling the sky.
- violet/blue shadows, never brown; night lit enough to read.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

DAY_MULT = (1.00, 0.99, 0.96)
NIGHT_MULT = (0.34, 0.38, 0.58)
DAY_LIFT = (0, 0, 0)
NIGHT_LIFT = (2, 4, 18)


def grade(img: Image.Image, tod: float) -> Image.Image:
    tod = min(1.0, max(0.0, tod))
    alpha = img.getchannel("A") if img.mode == "RGBA" else None
    r, g, b = img.convert("RGB").split()
    arrs = []
    for ch, (d, n) in zip((r, g, b),
                          zip(DAY_MULT, NIGHT_MULT)):
        a = np.asarray(ch, dtype=np.float32)
        a = a * (d + (n - d) * tod) + (DAY_LIFT[0] + (NIGHT_LIFT[0] - DAY_LIFT[0]) * tod)
        arrs.append(np.clip(a, 0, 255).astype(np.uint8))
    out = Image.merge("RGB", [Image.fromarray(a) for a in arrs])
    if alpha is not None:
        out.putalpha(alpha)
    return out


def card_shade(img: Image.Image, strength: float = 0.16, light_dir: float = -1.0) -> Image.Image:
    """Half-Lambert-ish gradient across a character card: lit side lifted,
    far side darkened. Replaces the Blender normal-map card lighting."""
    arr = np.asarray(img, dtype=np.float32)
    h, w = arr.shape[:2]
    xs = np.linspace(-1.0, 1.0, w, dtype=np.float32)
    if light_dir < 0:
        xs = -xs  # light from screen left: left side brighter
    grad = 1.0 + strength * xs  # 0.84 .. 1.16
    out = arr.copy()
    out[..., :3] = np.clip(out[..., :3] * grad[None, :, None], 0, 255)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def light_pool(size, center, radius, color=(255, 220, 150), strength=0.35):
    """Radial practical-light pool, screen-blended by the renderer."""
    w, h = size
    pool = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(pool)
    steps = 24
    for i in range(steps, 0, -1):
        f = i / steps
        a = int(255 * strength * (1.0 - f) ** 1.8)
        d.ellipse([center[0] - radius * f, center[1] - radius * f,
                   center[0] + radius * f, center[1] + radius * f], fill=a)
    pool = pool.filter(ImageFilter.GaussianBlur(radius // 6 + 2))
    tint = Image.new("RGBA", (w, h), color + (0,))
    tint.putalpha(pool)
    return tint


def vignette(size, strength=0.28):
    w, h = size
    v = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(v)
    d.ellipse([-w * 0.25, -h * 0.25, w * 1.25, h * 1.25], fill=255)
    v = v.filter(ImageFilter.GaussianBlur(min(w, h) // 5))
    arr = np.asarray(v, dtype=np.float32)
    alpha = np.clip((255.0 - arr) * strength, 0, 255).astype(np.uint8)
    dark = Image.fromarray(alpha)
    out = Image.new("RGBA", (w, h), (5, 4, 12, 0))
    out.putalpha(dark)
    return out


def screen_blend(base: Image.Image, overlay: Image.Image) -> Image.Image:
    b = np.asarray(base.convert("RGB"), dtype=np.float32) / 255.0
    o = np.asarray(overlay, dtype=np.float32) / 255.0
    a = o[..., 3:4]
    s = 1.0 - (1.0 - b) * (1.0 - o[..., :3])  # screen formula
    out = b * (1 - a) + s * a
    res = Image.fromarray(np.clip(out * 255, 0, 255).astype(np.uint8), "RGB")
    if base.mode == "RGBA":
        res.putalpha(base.getchannel("A"))
    return res


def multiply_darken(base: Image.Image, overlay: Image.Image) -> Image.Image:
    b = np.asarray(base, dtype=np.float32)
    o = np.asarray(overlay, dtype=np.float32)
    a = o[..., 3:4] / 255.0
    out = b[..., :3] * (1 - (1 - o[..., :3] / 255.0) * a)
    res = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")
    if base.mode == "RGBA":
        res.putalpha(base.getchannel("A"))
    return res


def sun_dir_at(tod: float) -> float:
    """Key-light direction drifts slightly over a day; -1 = from screen left."""
    return -1.0 + 0.3 * math.sin(tod * math.pi)
