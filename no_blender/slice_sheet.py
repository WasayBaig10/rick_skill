"""Slice a keyed character sheet into transparent rig pieces + rig.json.

Usage:
  python -I no_blender/slice_sheet.py sheet_keyed.png out_rig_dir/ [--name victorian_man]

The slicer finds connected pieces, guesses what each is (count-based row match
for eyes/mouths/brows, size/shape for the rest) and writes:
  <out>/pieces/*.png      one transparent PNG per piece
  <out>/pieces.json       piece name -> file, bbox  (EDITABLE: rename here)
  <out>/layout.json       piece -> placement/pivot in character space (EDITABLE)
  <out>/rig.json          final rig consumed by riglib
  <out>/preview_assembled.png   all body parts assembled so you can check it

Placements are estimates from the T-pose proportions (head ~40% of height).
Check preview_assembled.png and fix layout.json, then re-run with --finalize.
"""
import argparse
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

try:
    from scipy import ndimage
except ImportError:
    sys.exit("scipy required: pip install scipy")

ROWS = {
    "eyes": ["open", "half", "closed", "wide"],
    "mouth": ["neutral", "open", "shout", "smirk", "gag"],
    "brows": ["neutral", "angry", "worried", "raised"],
}


def find_pieces(rgba):
    a = np.asarray(rgba)[..., 3] > 24
    lab, n = ndimage.label(a)
    pieces = []
    for sl in ndimage.find_objects(lab):
        h = sl[0].stop - sl[0].start
        w = sl[1].stop - sl[1].start
        if h < 8 or w < 8:
            continue
        mask = lab[sl] > 0
        fill = mask.mean()
        pieces.append({"bbox": (sl[1].start, sl[0].start, w, h), "area": int(mask.sum()),
                       "fill": float(fill)})
    pieces.sort(key=lambda p: -p["area"])
    return pieces


def cluster_rows(items):
    """Group small pieces into horizontal rows by y-centre."""
    rows = []
    for p in sorted(items, key=lambda p: p["bbox"][1] + p["bbox"][3] / 2):
        yc = p["bbox"][1] + p["bbox"][3] / 2
        for row in rows:
            tol = 0.7 * (row["h"] + p["bbox"][3])
            if abs(row["yc"] - yc) < tol:
                row["items"].append(p)
                row["yc"] = sum(i["bbox"][1] + i["bbox"][3] / 2 for i in row["items"]) / len(row["items"])
                row["h"] = max(row["h"], p["bbox"][3])
                break
        else:
            rows.append({"yc": yc, "h": p["bbox"][3], "items": [p]})
    return rows


def cluster_x(items):
    """Split a row into state groups by x-gap (an eye pair's halves sit close
    together; neighbouring states are far apart)."""
    if len(items) <= 1:
        return [list(items)]
    items = sorted(items, key=lambda p: p["bbox"][0])
    widths = sorted(p["bbox"][2] for p in items)
    med_w = widths[len(widths) // 2]
    thr = 2.5 * med_w
    groups, cur = [], [items[0]]
    for a, b in zip(items, items[1:]):
        gap = b["bbox"][0] - (a["bbox"][0] + a["bbox"][2])
        if gap <= thr:
            cur.append(b)
        else:
            groups.append(cur)
            cur = [b]
    groups.append(cur)
    return groups


def merge_group(group):
    """Union bbox of a state group (e.g. both eyes of a pair)."""
    x0 = min(p["bbox"][0] for p in group)
    y0 = min(p["bbox"][1] for p in group)
    x1 = max(p["bbox"][0] + p["bbox"][2] for p in group)
    y1 = max(p["bbox"][1] + p["bbox"][3] for p in group)
    return {"bbox": (x0, y0, x1 - x0, y1 - y0),
            "area": sum(p["area"] for p in group), "fill": 1.0}


def partition_row(items, k):
    """Split a row's x-sorted components into k contiguous groups.

    Valid when every between-group gap is more than twice every within-group
    gap (state pieces sit far apart, pair halves sit close together).
    Returns the partition or None."""
    if len(items) < k:
        return None
    items = sorted(items, key=lambda p: p["bbox"][0])
    gaps = [b["bbox"][0] - (a["bbox"][0] + a["bbox"][2]) for a, b in zip(items, items[1:])]
    for t in [min(gaps) - 1] + sorted(set(gaps)):
        groups, cur = [], [items[0]]
        for a, b, g in zip(items, items[1:], gaps):
            if g > t:
                groups.append(cur)
                cur = [b]
            else:
                cur.append(b)
        groups.append(cur)
        if len(groups) != k:
            continue
        intra = [g for g in gaps if g <= t]
        inter = [g for g in gaps if g > t]
        if not inter:
            continue
        if intra and min(inter) <= 2.0 * max(intra):
            continue
        return groups
    return None


def classify(pieces):
    """Name the pieces. Returns list of (name, piece)."""
    if not pieces:
        return []
    rest = sorted(pieces, key=lambda p: -p["area"])
    out = []
    tpose = rest.pop(0)
    out.append(("tpose", tpose))
    ta = tpose["area"]
    smalls = [p for p in rest if p["area"] < 0.06 * ta]
    mids = [p for p in rest if p["area"] >= 0.06 * ta]

    rows = cluster_rows(smalls)
    rows.sort(key=lambda r: min(p["bbox"][1] for p in r["items"]))

    row_info = []
    for row in rows:
        part5 = partition_row(row["items"], 5)
        part4 = partition_row(row["items"], 4)
        if part5 and not part4:
            row_info.append(("mouth", part5))
        elif part4 and not part5:
            row_info.append(("quad", part4))
        else:
            row_info.append((None, None))

    leftover_smalls = []
    quads = [i for i, (kind, _) in enumerate(row_info) if kind == "quad"]
    for i, (kind, part) in enumerate(row_info):
        if kind == "mouth":
            for st, g in zip(ROWS["mouth"], [merge_group(g) for g in part]):
                g["name"] = f"mouth_{st}"
                out.append((g["name"], g))
        elif kind is None:
            leftover_smalls.extend(rows[i]["items"])
    for j, i in enumerate(quads[:2]):
        prefix = "eyes" if j == 0 else "brows"
        for st, g in zip(ROWS[prefix], [merge_group(g) for g in row_info[i][1]]):
            g["name"] = f"{prefix}_{st}"
            out.append((g["name"], g))

    pool = mids + leftover_smalls

    def take(pred, name):
        for p in pool:
            if pred(p):
                pool.remove(p)
                out.append((name, p))
                return p
        return None

    def aspect(p):
        return p["bbox"][2] / max(1, p["bbox"][3])

    take(lambda p: 0.6 < aspect(p) < 1.5 and p["area"] > 0.10 * ta, "head")
    take(lambda p: aspect(p) < 2.2 and p["area"] > 0.08 * ta, "torso")
    take(lambda p: 0.6 < aspect(p) < 2.0 and 0.02 * ta < p["area"] < 0.20 * ta, "hat")
    for side in ("l", "r"):
        take(lambda p: aspect(p) < 0.5 and p["area"] < 0.15 * ta, f"arm_{side}")
    for side in ("l", "r"):
        take(lambda p: aspect(p) < 0.5 and p["area"] < 0.15 * ta, f"leg_{side}")
    take(lambda p: 0.5 < aspect(p) < 2.0 and p["area"] < 0.02 * ta, "nose")
    take(lambda p: aspect(p) > 1.5 and p["area"] < 0.05 * ta, "mustache")
    for i, p in enumerate(pool):
        out.append((f"extra_{i}", p))
    return out


PIVOTS = {
    "tpose": ("bottom", "center"), "head": ("bottom", "center"), "hat": ("bottom", "center"),
    "torso": ("top", "center"), "arm_l": ("top", "center"), "arm_r": ("top", "center"),
    "leg_l": ("top", "center"), "leg_r": ("top", "center"), "nose": ("center", "center"),
    "mustache": ("center", "center"),
}


def pivot_for(name, w, h):
    vy, vx = PIVOTS.get(name.split("_")[0] if name.split("_")[0] in PIVOTS else name,
                         ("center", "center"))
    y = 0 if vy == "top" else (h - 1 if vy == "bottom" else h / 2)
    x = 0 if vx == "left" else (w - 1 if vx == "right" else w / 2)
    return [x, y]


def default_layout(names, tpose_h):
    """Estimated character-space placements. y is negative above the ground.
    Bean-head proportions: head ~40% of height, torso ~30%, legs ~30%."""
    H = tpose_h
    L = {}
    for name in names:
        base = name.split("_")[0]
        if name.startswith("eyes"):
            L[name] = [0, -0.68 * H]
        elif name.startswith("brows"):
            L[name] = [0, -0.73 * H]
        elif name.startswith("mouth"):
            L[name] = [0, -0.55 * H]
        elif base == "head":
            L[name] = [0, -0.52 * H]
        elif base == "hat":
            L[name] = [0, -0.84 * H]
        elif base == "torso":
            L[name] = [0, -0.55 * H]
        elif name.startswith("arm_l"):
            L[name] = [-0.10 * H, -0.545 * H]
        elif name.startswith("arm_r"):
            L[name] = [0.10 * H, -0.545 * H]
        elif name.startswith("leg_l"):
            L[name] = [-0.05 * H, -0.33 * H]
        elif name.startswith("leg_r"):
            L[name] = [0.05 * H, -0.33 * H]
        elif base == "nose":
            L[name] = [0, -0.63 * H]
        elif base == "mustache":
            L[name] = [0, -0.585 * H]
        else:
            L[name] = [0, -0.5 * H]
    return L


def slice_sheet(src, out_dir, name="character", layout=None):
    rgba = Image.open(src).convert("RGBA")
    os.makedirs(os.path.join(out_dir, "pieces"), exist_ok=True)
    pieces = find_pieces(rgba)
    if len(pieces) < 6:
        raise SystemExit(f"only {len(pieces)} pieces found - is the sheet keyed?")
    named = classify(pieces)
    tpose_h = named[0][1]["bbox"][3]
    pieces_json, parts = {}, []
    for nm, p in named:
        x, y, w, h = p["bbox"]
        crop = rgba.crop((x, y, x + w, y + h))
        fn = f"{nm}.png"
        crop.save(os.path.join(out_dir, "pieces", fn))
        pieces_json[nm] = {"file": f"pieces/{fn}", "bbox": [x, y, w, h]}
    with open(os.path.join(out_dir, "pieces.json"), "w") as f:
        json.dump({"name": name, "pieces": pieces_json}, f, indent=2)

    L = layout or default_layout(list(pieces_json), tpose_h)
    for nm, meta in pieces_json.items():
        x, y, w, h = meta["bbox"]
        parts.append({"name": nm, "file": meta["file"], "w": w, "h": h,
                      "pivot": pivot_for(nm, w, h), "placement": L.get(nm, [0, 0]),
                      "group": (nm.split("_")[0] if nm.startswith(("eyes", "mouth", "brows"))
                                else None)})
    order = {"tpose": 0, "leg_l": 1, "leg_r": 1, "torso": 2, "arm_l": 3, "arm_r": 3,
             "head": 4, "hat": 5, "nose": 6, "mustache": 6}
    for p in parts:
        p.setdefault("z", order.get(p["name"].split("_")[0], 7))
        if p["name"] in ("leg_l", "leg_r", "arm_l", "arm_r"):
            p["z"] = order[p["name"]]
    rig = {"name": name, "height": tpose_h, "parts": sorted(parts, key=lambda p: p["z"])}
    with open(os.path.join(out_dir, "rig.json"), "w") as f:
        json.dump(rig, f, indent=2)

    # preview: assemble body parts at estimated placements
    pw, ph = 600, int(600 * 1.7)
    prev = Image.new("RGBA", (pw, ph), (240, 238, 232, 255))
    seen_groups = set()
    for p in sorted(rig["parts"], key=lambda q: q["z"]):
        if p["name"] == "tpose":
            continue
        if p.get("group"):
            if p["group"] in seen_groups:
                continue
            seen_groups.add(p["group"])
        img = Image.open(os.path.join(out_dir, p["file"]))
        px = int(pw / 2 + p["placement"][0] - p["pivot"][0])
        py = int(ph * 0.82 + p["placement"][1] - p["pivot"][1])
        prev.alpha_composite(img, (px, py))
    prev.save(os.path.join(out_dir, "preview_assembled.png"))
    print(f"sliced {len(parts)} pieces -> {out_dir}")
    print(f"check {out_dir}/preview_assembled.png; fix layout/pieces in pieces.json + layout.json, "
          f"then re-run with --finalize")
    return rig


def finalize(out_dir):
    with open(os.path.join(out_dir, "pieces.json")) as f:
        meta = json.load(f)["pieces"]
    layout_path = os.path.join(out_dir, "layout.json")
    L = None
    if os.path.exists(layout_path):
        with open(layout_path) as f:
            L = json.load(f)
    return slice_sheet(os.path.join(out_dir, "pieces", "_sheet.png"), out_dir,
                       layout=L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("out_dir")
    ap.add_argument("--name", default="character")
    a = ap.parse_args()
    slice_sheet(a.sheet, a.out_dir, a.name)


if __name__ == "__main__":
    main()
