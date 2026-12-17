"""Custom-Cup picture (user 2026-12-03): like the Heroes (blue, gold Sonic emblem) and Babylon (green)
cup pictures, but red, with an OWN emblem that only recalls the Black Arms sign (Shadow the Hedgehog) -
angular, black and red, metal rim - not a copy of it (we want to publish).

    python tools/cup_emblem.py [out.png]      -> drawing at 1164 x 504 (6 x the 194 x 84 cup frame)
"""
import math
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

W, H = 1164, 504
SS = 3                                      # supersampling


def _band(w, h):
    """chrome band: dark red top, bright reflection line, deep red bottom, dark ends"""
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        t = y / (h - 1)
        if t < 0.42:
            k = t / 0.42
            c = (int(120 + 120 * k), int(18 + 70 * k), int(22 + 60 * k))          # dark red -> light
        elif t < 0.47:
            c = (255, 214, 200)                                                     # reflection line
        else:
            k = (t - 0.47) / 0.53
            c = (int(200 - 110 * k), int(28 - 18 * k), int(30 - 18 * k))           # red -> deep red
        for x in range(w):
            e = min(x, w - 1 - x) / (w * 0.06)
            f = 0.55 + 0.45 * min(1.0, e)                                           # darker ends
            px[x, y] = tuple(int(v * f) for v in c)
    return im


def _emblem_polys(cx, cy, s):
    """own crest: a sharp chevron head with swept horns and two slanted eyes"""
    P = lambda pts: [(cx + x * s, cy + y * s) for x, y in pts]      # noqa: E731
    outer = P([(0, -1.00), (0.20, -0.42), (0.62, -0.78), (0.50, -0.18), (1.10, -0.30), (0.62, 0.22),
               (0.86, 0.62), (0.30, 0.48), (0, 1.00), (-0.30, 0.48), (-0.86, 0.62), (-0.62, 0.22),
               (-1.10, -0.30), (-0.50, -0.18), (-0.62, -0.78), (-0.20, -0.42)])
    eye_r = P([(0.10, -0.02), (0.56, -0.12), (0.34, 0.16), (0.12, 0.12)])
    eye_l = [(2 * cx - x, y) for x, y in eye_r]
    mouth = P([(0, 0.30), (0.16, 0.44), (0, 0.72), (-0.16, 0.44)])
    return outer, eye_l, eye_r, mouth


def draw(out=None, size=(W, H)):
    """-> the picture at `size` (saved to `out` if given)"""
    w, h = W * SS, H * SS
    im = _band(w, h).filter(ImageFilter.GaussianBlur(14 * SS)).convert("RGBA")   # soft like the Heroes picture
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, w - 1, h - 1], outline=(40, 0, 0, 255), width=6 * SS)
    cx, cy, s = w / 2, h / 2, h * 0.40
    outer, eye_l, eye_r, mouth = _emblem_polys(cx, cy, s)
    # metal rim (gold like the Heroes emblem): a black outline, a gold band, then the black body
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).polygon([(x + 10 * SS, y + 12 * SS) for x, y in outer], fill=(0, 0, 0, 150))
    im.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(8 * SS)))
    d = ImageDraw.Draw(im)
    d.polygon(outer, fill=(10, 6, 6, 255))
    gold = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gold)
    gd.line(outer + [outer[0]], fill=(255, 255, 255, 255), width=int(16 * SS), joint="curve")
    grad = Image.new("RGBA", (w, h))
    gp = ImageDraw.Draw(grad)
    for y in range(h):
        t = (y - (cy - s)) / (2 * s)
        t = min(1, max(0, t))
        c = (int(250 - 90 * t), int(220 - 110 * t), int(120 - 90 * t), 255) if t > 0.5 else \
            (int(255 - 10 * t), int(240 - 40 * t), int(170 - 100 * t), 255)
        gp.line([(0, y), (w, y)], fill=c)
    im.paste(grad, (0, 0), gold.split()[3])
    d = ImageDraw.Draw(im)
    d.line(outer + [outer[0]], fill=(20, 8, 0, 255), width=int(3 * SS), joint="curve")
    inner = [(cx + (x - cx) * 0.93, cy + (y - cy) * 0.93) for x, y in outer]
    d.polygon(inner, fill=(18, 10, 10, 255))
    # red glowing eyes and mouth mark
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gl = ImageDraw.Draw(glow)
    for poly in (eye_l, eye_r, mouth):
        gl.polygon(poly, fill=(255, 40, 30, 255))
    im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10 * SS)))
    d = ImageDraw.Draw(im)
    for poly in (eye_l, eye_r, mouth):
        d.polygon(poly, fill=(235, 20, 20, 255), outline=(255, 150, 120, 255))
    im = im.resize(size, Image.LANCZOS)
    if out:
        im.save(out)
    return im


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "work", "cup_custom_emblem.png")
    draw(out)
    print(out)
