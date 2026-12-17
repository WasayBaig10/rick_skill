"""Render one shot from a shots.json spec to PNG frames.

Usage:
  python -I no_blender/render_shot.py --spec shots.json --shot s1 \
      --out frames/s1_v1 --frames 1-96 [--pct 45]

Per frame: eased camera -> parallax layers -> actors (walk/face/lipsync, shadow,
breath, blinks) -> practical light pools -> day/night grade -> vignette.
Everything moves every frame; there are no freeze frames by construction.
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import camlib
import lighting
import lipsync
import riglib
import scene as scene_mod


def lerp_keys(keys, f, fps=24):
    keys = sorted(keys)
    if f <= keys[0][0]:
        return keys[0][1]
    if f >= keys[-1][0]:
        return keys[-1][1]
    for a, b in zip(keys, keys[1:]):
        if a[0] <= f <= b[0]:
            t = camlib.smootherstep((f - a[0]) / max(1, b[0] - a[0]))
            return a[1] + (b[1] - a[1]) * t
    return keys[-1][1]


def char_ground_px(actor, f, cam_state, W):
    x_world = actor.get("x", 0.0)
    if "move" in actor:
        m = actor["move"]
        t = camlib.smootherstep((f - m["from_f"]) / max(1, m["to_f"] - m["from_f"]))
        t = min(1.0, max(0.0, t))
        x_world = m["from_x"] + (m["to_x"] - m["from_x"]) * t
    ppu = (cam_state["lens"] / max(0.35, camlib.CHARS_Z - cam_state["z"])) * (W / 36.0)
    return W / 2 + (x_world - cam_state["x"]) * ppu


def render(spec_path, shot_id, out_dir, frames=None, pct=100.0, preview_w=1080):
    spec_dir = os.path.dirname(os.path.abspath(spec_path))
    with open(spec_path) as f:
        spec = json.load(f)
    fps = spec.get("fps", 24)
    scene = scene_mod.Scene(os.path.join(spec_dir, spec["scene"]))
    W, H = scene.size
    chars = {}
    actors = None
    shot = None
    for s in spec["shots"]:
        if s["id"] == shot_id:
            shot = s
            break
    if shot is None:
        raise SystemExit(f"shot '{shot_id}' not in spec")
    f0, f1 = shot["f0"], shot["f1"]
    if frames:
        a, b = frames.split("-")
        f0, f1 = int(a), int(b)

    cam = camlib.EaseCam([tuple(k) for k in shot["cam"]], fps)
    for w in camlib.validate_keys([tuple(k) for k in shot["cam"]]):
        print(f"CAMERA WARNING: {w}", file=sys.stderr)

    rigs = {}
    for name, path in spec["chars"].items():
        rigs[name] = riglib.Character(os.path.join(spec_dir, path), name=name)

    words = []
    if shot.get("vo_words"):
        words = lipsync.load_words(os.path.join(spec_dir, shot["vo_words"]))
    T0 = shot.get("T0", 0.0)

    actors = shot.get("actors", [])
    os.makedirs(out_dir, exist_ok=True)

    prev_x = {}
    for f in range(f0, f1 + 1):
        cs = cam.sample(f)
        tod = lerp_keys([tuple(k) for k in shot.get("tod", [[f0, 0.0]])], f)
        scroll = lerp_keys([tuple(k) for k in shot.get("sky_scroll", [[f0, 0.0]])], f)
        canvas = scene.draw(cs, frame=f, sky_scroll=scroll, tod=tod)
        gy = scene.ground_screen_y(cs)

        for actor in actors:
            ch = rigs[actor["char"]]
            gx = char_ground_px(actor, f, cs, W)
            scale = camlib.EaseCam.layer_scale(camlib.CHARS_Z, cs) * actor.get("scale0", 1.0)
            dx_px = 0.0
            if actor["char"] in prev_x:
                dx_px = gx - prev_x[actor["char"]]
            prev_x[actor["char"]] = gx
            moving = "move" in actor and actor["move"]["from_f"] <= f <= actor["move"]["to_f"]
            if moving and abs(dx_px) > 0.01:
                ch.step(dx_px / max(0.05, scale))
            else:
                ch.idle(f)
            for fc, eyes, mouth, brows in actor.get("faces", []):
                if fc == f:
                    ch.set_face(f, eyes, mouth, brows)
            ch.apply_face(f)
            for fr, word, fi, span, stressed in lipsync.words_in_frame_range(
                    words, fps, T0, f0, f1):
                if fr == f:
                    ch.say(word, fi, span, frame=f)
                    if stressed:
                        ch.bob -= ch.height * 0.004
            light_dir = lighting.sun_dir_at(tod)
            ch.shadow(canvas, int(gx), int(gy), scale, light_dir, tod)
            ch.draw(canvas, int(gx), int(gy), scale, light_dir)

        for pool in shot.get("pools", []):
            if tod >= pool.get("tod_from", 0.5):
                strg = pool.get("strength", 0.35) * min(1.0, (tod - pool.get("tod_from", 0.5)) / 0.25 + 0.3)
                overlay = lighting.light_pool((W, H), tuple(pool["center"]), pool["radius"],
                                              tuple(pool.get("color", (255, 214, 140))), strg)
                canvas = lighting.screen_blend(canvas, overlay)

        canvas = lighting.grade(canvas, tod)
        canvas = lighting.multiply_darken(canvas, lighting.vignette((W, H)))

        if pct < 100.0:
            pw = int(W * pct / 100.0)
            canvas = canvas.resize((pw, int(H * pw / W)), Image.LANCZOS)
        canvas.convert("RGB").save(os.path.join(out_dir, f"f{f:04d}.png"))

    n = f1 - f0 + 1
    print(f"rendered {n} frames -> {out_dir}")
    return out_dir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--shot", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frames", default=None)
    ap.add_argument("--pct", type=float, default=100.0)
    a = ap.parse_args()
    render(a.spec, a.shot, a.out, a.frames, a.pct)


if __name__ == "__main__":
    main()
