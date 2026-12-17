"""Scene: layered depth planes with true parallax (the 2.5D world).

scene.json:
{
  "size": [1080, 1920],
  "ground_y": 1500,              // screen y of the character plane's ground at design cam
  "layers": [
    {"name": "sky",       "image": "sky.png",      "depth": 120.0, "kind": "sky", "y": 0,    "scale0": 1.0},
    {"name": "buildings", "image": "buildings.png","depth": 40.0,  "kind": "back", "y": 640, "scale0": 1.0},
    {"name": "road",      "image": "road.png",     "depth": 6.5,   "kind": "ground", "y": 1380, "scale0": 1.0}
  ]
}
- depth in metres; character plane is at 5.0 (camlib.CHARS_Z). Sky is near-infinite
  and must never be a flat colour: it carries the clouds and races during a
  day->night time-lapse.
- each layer is drawn at its design scale times the camera's layer_scale, with
  the camera-x parallax offset. `y` is its screen anchor at the design camera.
"""
import json
import math
import os

from PIL import Image

import camlib


class Scene:
    def __init__(self, path):
        with open(path) as f:
            self.cfg = json.load(f)
        self.size = tuple(self.cfg["size"])
        self.ground_y = self.cfg["ground_y"]
        self.layers = []
        for l in self.cfg["layers"]:
            img = Image.open(os.path.join(os.path.dirname(path), l["image"]))
            if img.mode != "RGBA":
                img = img.convert("RGBA")
            self.layers.append({**l, "img": img})

    def draw(self, cam_state, frame=None, sky_scroll=0.0, tod=0.0):
        """Compose all layers; returns RGBA canvas at scene size."""
        canvas = Image.new("RGBA", self.size, (0, 0, 0, 255))
        for l in sorted(self.layers, key=lambda x: -x["depth"]):
            scale = camlib.EaseCam.layer_scale(l["depth"], cam_state) * l.get("scale0", 1.0)
            off = camlib.EaseCam.layer_offset_px(l["depth"], cam_state, self.size[0])
            img = l["img"]
            w, h = img.size
            nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
            img = img.resize((nw, nh), Image.LANCZOS)
            x = int(self.size[0] / 2 - nw / 2 + off + (l.get("x", 0)))
            # y anchors to the design ground line and scales around it, so
            # layers stay planted on the ground as the camera moves
            anchor = l.get("anchor_y", self.ground_y)
            y = int(anchor + (l.get("y", 0) - anchor) * scale)
            if l["kind"] == "sky":
                # sky scrolls horizontally for cloud drift; fast during time-lapses
                sw = nw
                sx = int(sky_scroll * scale * 40.0) % sw
                canvas.alpha_composite(img, (x - sx - sw, y))
                canvas.alpha_composite(img, (x - sx, y))
                if x - sx + sw < self.size[0]:
                    canvas.alpha_composite(img, (x - sx + sw, y))
            else:
                canvas.alpha_composite(img, (x, y))
        return canvas

    def ground_screen_y(self, cam_state):
        scale = camlib.EaseCam.layer_scale(camlib.CHARS_Z, cam_state)
        return self.ground_y  # character plane is the design plane: ground stays put
