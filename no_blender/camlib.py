"""Eased camera: move, land, hold. No-Blender port of the kit's shotlib.EaseCam.

Keys are (frame, x, z, lens_mm). x/z are world units (metres); lens in mm on a
36 mm-wide sensor. The design camera sits at z = 0 with lens 28 mm, which is how
scene layers and characters were authored (character plane at CHARS_Z metres).
One continuous path per beat, every segment eased, repeated keys = hold.
"""
import math

LENS0 = 28.0
CHARS_Z = 5.0
SENSOR_W = 36.0  # mm
_FIRST_STATE = {"x": 0.0, "z": 0.0, "lens": LENS0}


def smootherstep(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


class EaseCam:
    def __init__(self, keys, fps=24):
        self.keys = sorted(keys, key=lambda k: k[0])
        self.fps = fps
        if self.keys[0][0] > 1:
            raise ValueError("camera keys must start at frame 1")
        if len(self.keys) < 2:
            raise ValueError("need at least 2 camera keys")

    def sample(self, frame: int):
        ks = self.keys
        if frame <= ks[0][0]:
            return self._state(ks[0])
        if frame >= ks[-1][0]:
            return self._state(ks[-1])
        for i in range(len(ks) - 1):
            a, b = ks[i], ks[i + 1]
            if a[0] <= frame <= b[0]:
                span = max(1, b[0] - a[0])
                t = smootherstep((frame - a[0]) / span)
                return self._state(tuple(a[j] + (b[j] - a[j]) * t for j in range(4)))
        return self._state(ks[-1])

    @staticmethod
    def _state(key):
        return {"x": key[1], "z": key[2], "lens": key[3]}

    @staticmethod
    def _px_per_unit(lens, depth, width):
        d = max(0.35, depth)
        return (lens / d) * (width / SENSOR_W)

    @staticmethod
    def layer_scale(depth: float, state=None) -> float:
        """Scale multiplier for a layer at world depth, vs its design scale."""
        st = state or _FIRST_STATE
        now = EaseCam._px_per_unit(st["lens"], depth - st["z"], 36.0)
        dsg = EaseCam._px_per_unit(LENS0, depth, 36.0)
        return now / dsg

    @staticmethod
    def layer_offset_px(depth: float, state=None, width=1080) -> float:
        """Horizontal px offset caused by camera x (positive = content slides left)."""
        st = state or _FIRST_STATE
        return -st["x"] * EaseCam._px_per_unit(st["lens"], depth - st["z"], width)

    def forward_speed(self) -> float:
        """Median move speed in frame-widths per second at the character plane
        (the kit's camera gate: Rick's median ~0.065, normal <= 0.3)."""
        speeds = []
        for a, b in zip(self.keys, self.keys[1:]):
            if b[0] <= a[0]:
                continue
            dist = math.hypot(b[1] - a[1], b[2] - a[2])
            if dist < 1e-6:
                continue
            frame_w = max(0.5, (CHARS_Z - a[2])) * SENSOR_W / a[3]
            speeds.append((dist / frame_w) / ((b[0] - a[0]) / self.fps))
        if not speeds:
            return 0.0
        speeds.sort()
        return speeds[len(speeds) // 2]


def validate_keys(keys):
    warns = []
    for a, b in zip(keys, keys[1:]):
        if b[0] - a[0] < 12:
            warns.append(f"segment {a[0]}->{b[0]} is under the 12-frame camera ease minimum")
    return warns
