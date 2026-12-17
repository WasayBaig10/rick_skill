"""Character rig from sliced sheet pieces + rig.json.

Port of the kit's Toon rig rules to 2.5D:
- face changes are hard swaps at the key frame (FACE_T snap, never a melt)
- blinks every 46-96 frames, breath and sway every frame
- walking is driven by distance travelled (world-space step events), never a
  walk cycle in place; feet plant, body bobs, arms counter-swing
- one soft shadow blob per character, offset by the key-light direction
"""
import json
import math
import os
import random

from PIL import Image, ImageFilter

FACE_T = 2  # frames of snap before a face key (hard swap inside this window)


def _rotate_about_pivot(img, deg, pivot):
    """Rotate RGBA about a pivot; returns (rotated, pivot_pos_in_rotated)."""
    if abs(deg) < 0.05:
        return img, pivot
    w, h = img.size
    c = (w / 2.0, h / 2.0)
    a = math.radians(deg)
    cos_a, sin_a = math.cos(a), math.sin(a)
    # PIL rotates counter-clockwise in image coords (y down) for positive deg
    vx, vy = pivot[0] - c[0], pivot[1] - c[1]
    nvx = vx * cos_a + vy * sin_a
    nvy = -vx * sin_a + vy * cos_a
    rot = img.rotate(deg, resample=Image.BICUBIC, expand=True)
    nw, nh = rot.size
    return rot, (nw / 2.0 + nvx, nh / 2.0 + nvy)


class Character:
    def __init__(self, rig_dir, name=None):
        rig_path = os.path.join(rig_dir, "rig.json")
        with open(rig_path) as f:
            rig = json.load(f)
        self.name = name or rig.get("name", os.path.basename(rig_dir.rstrip("/")))
        self.height = rig.get("height", rig.get("size", [0, 0])[1])
        self.parts = {}
        self.groups = {}  # group_name -> list of part names (e.g. mouths)
        for p in rig["parts"]:
            img = Image.open(os.path.join(rig_dir, p["file"])).convert("RGBA")
            self.parts[p["name"]] = {"img": img, "pos": list(p["placement"]),
                                     "pivot": list(p["pivot"]), "group": p.get("group"),
                                     "z": p.get("z", 0)}
            g = p.get("group")
            if g:
                self.groups.setdefault(g, []).append(p["name"])
        self.active = {}      # group -> active part name
        for g, names in self.groups.items():
            self.active[g] = names[0]
        self.arm_angle = {"arm_l": 0.0, "arm_r": 0.0}
        self.leg_angle = {"leg_l": 0.0, "leg_r": 0.0}
        self.bob = 0.0
        self.lean = 0.0
        self.walk_phase = 0.0
        self.sway_x = 0.0
        self.breath_t = random.uniform(0.0, 6.28)
        self.blink_at = random.randint(46, 96)
        self._rng = random.Random(hash(self.name) & 0xFFFF)

    # ---- face ------------------------------------------------------------
    def set_face(self, frame: int, eyes=None, mouth=None, brows=None):
        """Hard swap at `frame`. Call once per key from the action timeline."""
        if frame % 1 != 0:
            raise ValueError("face keys must be whole frames")
        self._pending = getattr(self, "_pending", [])
        if eyes:
            self._pending.append((frame, "eyes", eyes))
        if mouth:
            self._pending.append((frame, "mouth", mouth))
        if brows:
            self._pending.append((frame, "brows", brows))

    def apply_face(self, frame: int):
        for f, g, part in getattr(self, "_pending", []):
            if frame >= f - FACE_T + 1:
                names = self.groups.get(g, [])
                if part not in names:
                    resolved = _pick(names, part)
                    if not resolved:
                        raise KeyError(f"{self.name}: {g} '{part}' not in rig (have {names})")
                    part = resolved
                self.active[g] = part
        if getattr(self, "_pending", None):
            self._pending = [p for p in self._pending if frame < p[0] - FACE_T + 1]

    def say(self, word, frame_in_word: int, word_frames: int, frame: int | None = None):
        """Mouth shape for one frame of a spoken word. Chatter runs on a global
        2s cycle (8 frames at 24 fps) 2s cycle (4 frames); m/b/p
        start closed for 3 frames, f/v starts on a teeth shape."""
        w = word.lower().strip(".,!?;:\"'")
        if not w:
            return
        first = w[0]
        if first in "mbp" and frame_in_word < 3:
            self.active["mouth"] = _pick(self.groups.get("mouth", []), "closed", "neutral")
            return
        if first in "fv" and frame_in_word < 3:
            self.active["mouth"] = _pick(self.groups.get("mouth", []), "teeth", "half", "neutral")
            return
        cyc = (frame if frame is not None else frame_in_word) % 4
        open_state = _pick(self.groups.get("mouth", []), "open", "shout", "open")
        self.active["mouth"] = open_state if cyc < 2 else _pick(
            self.groups.get("mouth", []), "neutral", "closed", "neutral")

    # ---- body ------------------------------------------------------------
    def step(self, dx_pixels: float, stride_px: float = 60.0, period: float = 12.0):
        """Advance the walk by dx_pixels of ground travel (no slide: phase from distance)."""
        self.walk_phase += (dx_pixels / stride_px) * period
        ph = self.walk_phase
        self.leg_angle = {"leg_l": 20.0 * math.sin(math.radians(ph)),
                          "leg_r": 20.0 * math.sin(math.radians(ph + 180.0))}
        self.arm_angle = {"arm_l": -14.0 * math.sin(math.radians(ph + 180.0)),
                          "arm_r": -14.0 * math.sin(math.radians(ph))}
        self.bob = -abs(math.sin(math.radians(ph))) * self.height * 0.012

    def idle(self, frame: int):
        self.breath_t += 0.10
        self.leg_angle = {"leg_l": 0.0, "leg_r": 0.0}
        self.arm_angle = {"arm_l": 4.0 * math.sin(self.breath_t * 0.6),
                          "arm_r": -4.0 * math.sin(self.breath_t * 0.6 + 0.5)}
        self.bob = (math.sin(self.breath_t) * 0.014
                    + math.sin(self.breath_t * 2.3 + 1.0) * 0.006) * self.height
        self.sway_x = (math.sin(self.breath_t * 0.5 + 1.0) * 0.008
                       + math.sin(self.breath_t * 1.7) * 0.004) * self.height
        self.lean = math.sin(self.breath_t * 0.4) * 0.6
        if frame >= self.blink_at:
            self._blink_until = frame + 2
            self.blink_at = frame + self._rng.randint(46, 96)
        if frame <= getattr(self, "_blink_until", -1):
            cur = self.groups.get("eyes", [])
            closed = _pick(cur, "closed", "eyes_closed")
            if closed:
                self.active["eyes"] = closed

    # ---- draw ------------------------------------------------------------
    def _shaded(self, name, img, light_dir):
        cache = getattr(self, "_shade_cache", None)
        if cache is None:
            cache = self._shade_cache = {}
        key = (name, round(light_dir, 1))
        if key not in cache:
            import lighting  # deferred: optional shading
            try:
                cache[key] = lighting.card_shade(img, light_dir=light_dir)
            except Exception:
                cache[key] = img
        return cache[key]

    def draw(self, canvas: Image.Image, ground_x: int, ground_y: int, scale: float,
             light_dir: float = -1.0):
        breath = 1.0 + 0.006 * math.sin(self.breath_t)
        order = sorted(self.parts.items(), key=lambda kv: kv[1].get("z", 0))
        for name, p in order:
            if name == "tpose":
                continue  # reference pose from the sheet, not a body part
            if name in self.groups.get("eyes", []) + self.groups.get("mouth", []) \
                    + self.groups.get("brows", []):
                if name != self.active.get(p["group"]):
                    continue
            img = self._shaded(name, p["img"], light_dir)
            pivot = tuple(p["pivot"])
            ang = 0.0
            if name in ("arm_l", "arm_r"):
                ang = self.arm_angle.get(name, 0.0)
            elif name in ("leg_l", "leg_r"):
                ang = self.leg_angle.get(name, 0.0)
            if ang:
                img, pivot = _rotate_about_pivot(img, ang, pivot)
            w, h = img.size
            nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
            img = img.resize((nw, nh), Image.LANCZOS)
            px = (ground_x + self.sway_x * scale + (p["pos"][0] - pivot[0]) * scale,
                  ground_y + self.bob * scale + (p["pos"][1] - pivot[1]) * scale * breath)
            canvas.alpha_composite(img, (round(px[0]), round(px[1])))

    def shadow(self, canvas, ground_x, ground_y, scale, light_dir=-1.0, tod=0.0):
        """Soft ellipse at the feet; stretches away from the key light."""
        w = int(self.height * scale * 0.55)
        h = max(6, int(w * 0.16))
        stretch = 1.0 + 0.9 * tod
        sw, sh = int(w * stretch), h
        blob = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        from PIL import ImageDraw
        d = ImageDraw.Draw(blob)
        alpha = int(90 * (1.0 - 0.45 * tod))
        d.ellipse([0, 0, sw - 1, sh - 1], fill=(10, 8, 20, alpha))
        blob = blob.filter(ImageFilter.GaussianBlur(max(2, sh // 3)))
        ox = int(light_dir * sw * 0.25 * (0.4 + 0.6 * tod))
        canvas.alpha_composite(blob, (ground_x - sw // 2 + ox, ground_y - sh // 2))


def _pick(names, *prefs):
    for p in prefs:
        for n in names:
            if p in n:
                return n
    return names[0] if names else None
