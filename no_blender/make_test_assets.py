"""Generate synthetic test assets (character sheet on green + street layers)
so the pipeline can be smoke-tested without the user's real art. Test-only.
"""
import math
import os
import random

from PIL import Image, ImageDraw, ImageFilter

GREEN = (60, 200, 70)
INK = (43, 33, 52)
SKIN = (250, 238, 222)
JACKET = (52, 46, 54)
WAIST = (168, 44, 52)


def _o(d, shape, fill, w=5):
    d(shape, fill=fill, outline=INK, width=w)


def make_sheet(path):
    S = 3
    W, H = 1500, 1700
    img = Image.new("RGB", (W, H), GREEN)
    d = ImageDraw.Draw(img)

    def ell(cx, cy, rx, ry, fill, w=5):
        d.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=fill, outline=INK, width=w)

    def rrect(cx, cy, rx, ry, fill, w=5):
        d.rounded_rectangle([cx - rx, cy - ry, cx + rx, cy + ry], radius=12,
                            fill=fill, outline=INK, width=w)

    # 1) T-pose full character
    bx, by = 300, 900          # body centre; feet at by+420
    ell(bx, by - 380, 190, 200, SKIN)                    # head
    rrect(bx, by - 30, 110, 190, JACKET)                 # torso
    d.rounded_rectangle([bx - 45, by - 160, bx + 45, by - 30], radius=10, fill=WAIST)
    rrect(bx - 170, by - 180, 120, 32, JACKET)           # arm L (horizontal, T)
    rrect(bx + 170, by - 180, 120, 32, JACKET)           # arm R
    rrect(bx - 60, by + 230, 34, 190, JACKET)            # leg L
    rrect(bx + 60, by + 230, 34, 190, JACKET)            # leg R
    d.rectangle([bx - 120, by - 620, bx + 120, by - 560], fill=(20, 18, 24))     # hat brim
    rrect(bx, by - 670, 90, 70, (20, 18, 24))                                     # hat top
    # 2) blank head
    ell(830, 290, 190, 200, SKIN)
    # 3) hat
    d.rectangle([830 - 120, 640, 830 + 120, 700], fill=(20, 18, 24), outline=INK, width=5)
    rrect(830, 590, 90, 70, (20, 18, 24))
    # 4) torso
    rrect(1210, 560, 110, 190, JACKET)
    d.rounded_rectangle([1210 - 45, 460, 1210 + 45, 590], radius=10, fill=WAIST)
    # 5/6) arms (vertical, straight, with ball hands)
    rrect(1010, 960, 34, 180, JACKET); ell(1010, 1170, 40, 40, SKIN)
    rrect(1150, 960, 34, 180, JACKET); ell(1150, 1170, 40, 40, SKIN)
    # 7) legs
    rrect(1420, 960, 34, 180, JACKET)
    rrect(1330, 1180, 34, 180, JACKET)
    # 8) mouths row (5)
    names = ["neutral", "open", "shout", "smirk", "gag"]
    for i in range(5):
        cx = 190 + i * 270
        if i == 0:
            d.line([cx - 60, 1400, cx + 60, 1400], fill=INK, width=8)
        elif i in (1, 2):
            ry = 50 if i == 2 else 40
            ell(cx, 1400, 34, ry, (90, 30, 34))
        elif i == 3:
            d.arc([cx - 60, 1390, cx + 60, 1450], 200, 340, fill=INK, width=8)
        else:
            d.ellipse([cx, 1385, cx + 60, 1415], fill=(90, 30, 34), outline=INK, width=5)
    # 9) eyes row (4): open dots, half, closed arcs, WIDE white circles
    for i in range(4):
        cx = 190 + i * 270
        if i == 0:
            ell(cx - 35, 1550, 10, 12, INK, 0); ell(cx + 35, 1550, 10, 12, INK, 0)
        elif i == 1:
            d.line([cx - 55, 1550, cx - 15, 1550], fill=INK, width=8)
            d.line([cx + 15, 1550, cx + 55, 1550], fill=INK, width=8)
        elif i == 2:
            d.arc([cx - 55, 1540, cx - 15, 1560], 0, 180, fill=INK, width=8)
            d.arc([cx + 15, 1540, cx + 55, 1560], 0, 180, fill=INK, width=8)
        else:
            ell(cx - 35, 1550, 30, 30, (255, 255, 255), 5); ell(cx - 35, 1550, 9, 9, INK, 0)
            ell(cx + 35, 1550, 30, 30, (255, 255, 255), 5); ell(cx + 35, 1550, 9, 9, INK, 0)
    # 10) brows row (4)
    brows = [(0, 0), (-18, 12), (-12, -10), (0, -16)]
    for i, (tilt, dy) in enumerate(brows):
        cx = 190 + i * 270
        cy = 1650 + dy
        d.line([cx - 55 + tilt, cy + (8 if tilt else 0), cx + 55 - tilt, cy - (8 if tilt else 0)],
               fill=INK, width=10)
    # nose + mustache as separate pieces, clear of every row
    ell(950, 1265, 26, 26, (196, 60, 56), 5)
    d.rounded_rectangle([615, 1245, 785, 1285], radius=18, fill=(70, 52, 44))
    img.save(path)
    return path


def make_street(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rnd = random.Random(7)
    # sky with cloud blobs (never a flat sky)
    sky = Image.new("RGB", (2200, 1000), (128, 178, 235))
    d = ImageDraw.Draw(sky)
    for y in range(1000):
        f = y / 1000.0
        d.line([0, y, 2200, y], fill=(int(128 - 40 * f), int(178 - 30 * f), int(235 - 20 * f)))
    for _ in range(24):
        cx, cy = rnd.randint(0, 2200), rnd.randint(40, 500)
        rw, rh = rnd.randint(90, 260), rnd.randint(24, 54)
        col = (245, 248, 252)
        d.ellipse([cx, cy, cx + rw, cy + rh], fill=col)
        d.ellipse([cx + rw * 0.25, cy - rh * 0.6, cx + rw * 0.8, cy + rh], fill=col)
    sky.save(os.path.join(out_dir, "sky.png"))
    # far buildings (RGBA)
    b = Image.new("RGBA", (2400, 1000), (0, 0, 0, 0))
    d = ImageDraw.Draw(b)
    x = 0
    while x < 2400:
        w = rnd.randint(140, 300)
        h = rnd.randint(320, 780)
        col = rnd.choice([(150, 140, 150, 255), (134, 128, 142, 255), (160, 148, 148, 255)])
        d.rectangle([x, 1000 - h, x + w, 1000], fill=col, outline=(60, 50, 66, 255), width=4)
        for wy in range(1000 - h + 40, 960, 90):
            for wx in range(x + 20, x + w - 30, 70):
                lit = rnd.random() < 0.7
                d.rectangle([wx, wy, wx + 34, wy + 48],
                            fill=(220, 210, 170, 255) if lit else (90, 84, 100, 255))
        x += w + rnd.randint(10, 60)
    b.save(os.path.join(out_dir, "buildings.png"))
    # road (RGBA)
    r = Image.new("RGBA", (2600, 560), (0, 0, 0, 0))
    d = ImageDraw.Draw(r)
    d.rectangle([0, 0, 2600, 560], fill=(96, 92, 100, 255))
    d.rectangle([0, 0, 2600, 30], fill=(70, 66, 76, 255))
    for x in range(0, 2600, 220):
        d.rectangle([x, 260, x + 110, 290], fill=(210, 200, 170, 255))
    r.save(os.path.join(out_dir, "road.png"))
    return out_dir


if __name__ == "__main__":
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "example", "assets")
    os.makedirs(base, exist_ok=True)
    make_sheet(os.path.join(base, "sheet_green.png"))
    make_street(os.path.join(base, "street"))
    print("test assets written to", os.path.abspath(base))
