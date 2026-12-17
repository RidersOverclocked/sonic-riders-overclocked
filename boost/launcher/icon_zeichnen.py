"""Draws the BOOST icon (own artwork, no game data): a swung B in blue / yellow / red.
    python boost/launcher/icon_zeichnen.py <out>   -> <out>.png (256), <out>.ico, <out>_vorschau.png"""
import math, sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageFont
S = 1024
out = sys.argv[1]
FONT = "C:/Windows/Fonts/ariblk.ttf"
def lerp(a, b, t): return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))

bg = Image.new("RGBA", (S, S)); px = bg.load()
for y in range(S):
    for x in range(S):
        r = math.hypot(x - 600, y - 360) / 880
        px[x, y] = lerp((0, 170, 240), (6, 20, 80), min(1, r) ** 0.9) + (255,)
mask = Image.new("L", (S, S), 0)
ImageDraw.Draw(mask).rounded_rectangle([24, 24, S - 24, S - 24], 210, fill=255)

def swoosh(d, p0, p1, p2, w0, col, skew=0.8):
    L, R = [], []
    for k in range(61):
        t = k / 60
        x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0]
        y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]
        dx = 2 * (1 - t) * (p1[0] - p0[0]) + 2 * t * (p2[0] - p1[0])
        dy = 2 * (1 - t) * (p1[1] - p0[1]) + 2 * t * (p2[1] - p1[1])
        l = math.hypot(dx, dy) or 1; nx, ny = -dy / l, dx / l
        w = w0 * math.sin(math.pi * t ** skew) ** 0.9
        L.append((x + nx * w, y + ny * w)); R.append((x - nx * w, y - ny * w))
    d.polygon(L + R[::-1], fill=col)

# air trails behind
air = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(air)
swoosh(d, (60, 760), (360, 980), (930, 640), 34, (255, 255, 255, 170))
swoosh(d, (100, 300), (420, 120), (960, 250), 24, (200, 245, 255, 140))
swoosh(d, (40, 560), (200, 600), (420, 560), 14, (255, 255, 255, 150))
air = air.filter(ImageFilter.GaussianBlur(1.5))

# the letter, sheared to lean forward
font = ImageFont.truetype(FONT, 760)
m = Image.new("L", (S, S), 0)
ImageDraw.Draw(m).text((S / 2 + 20, S / 2 + 10), "B", font=font, fill=255, anchor="mm")
sh = 0.28
m = m.transform((S, S), Image.AFFINE, (1, sh, -sh * S / 2, 0, 1, 0), resample=Image.BICUBIC)
# speed tail out of the lower left of the B (part of the letter)
tail = Image.new("L", (S, S), 0); td = ImageDraw.Draw(tail)
swoosh(td, (70, 840), (250, 790), (470, 700), 46, 255, skew=1.4)
swoosh(td, (120, 640), (230, 610), (360, 560), 26, 255, skew=1.4)
m = ImageChops.lighter(m, tail)

# fill: yellow top -> orange -> red bottom
grad = Image.new("RGBA", (S, S)); gp = grad.load()
for y in range(S):
    t = min(1, max(0, (y - 170) / 680))
    c = lerp((255, 225, 30), (255, 130, 0), t / 0.55) if t < 0.55 else lerp((255, 130, 0), (215, 20, 35), (t - 0.55) / 0.45)
    for x in range(S):
        gp[x, y] = c + (255,)
letter = Image.new("RGBA", (S, S), (0, 0, 0, 0)); letter.paste(grad, (0, 0), m)
# outline (navy) and drop shadow
outline = m.filter(ImageFilter.MaxFilter(31))
shadow = Image.new("RGBA", (S, S), (2, 8, 40, 0)); shadow.putalpha(outline.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.7)))
shadow = ImageChops.offset(shadow, 16, 22)
ol = Image.new("RGBA", (S, S), (12, 18, 60, 0)); ol.putalpha(outline)
# white rim between outline and fill
rim = Image.new("RGBA", (S, S), (255, 255, 255, 0)); rim.putalpha(m.filter(ImageFilter.MaxFilter(11)))
# glossy highlight on the upper part of the letter
hl = Image.new("L", (S, S), 0); ImageDraw.Draw(hl).ellipse([150, -260, 1000, 470], fill=110)
hl = ImageChops.multiply(hl, m.filter(ImageFilter.MinFilter(21)))
gloss = Image.new("RGBA", (S, S), (255, 255, 255, 0)); gloss.putalpha(hl)

img = Image.alpha_composite(bg, air)
for layer in (shadow, ol, rim, letter, gloss):
    img = Image.alpha_composite(img, layer)
ring = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(ring).rounded_rectangle([24, 24, S - 24, S - 24], 210, outline=(255, 208, 0, 255), width=36)
img = Image.alpha_composite(img, ring)
img.putalpha(ImageChops.multiply(img.split()[3], mask))
big = img.resize((256, 256), Image.LANCZOS)
big.save(out + ".png"); img.resize((512, 512), Image.LANCZOS).save(out + "_vorschau.png")
big.save(out + ".ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
for s in (16, 32): big.resize((s, s), Image.LANCZOS).resize((128, 128), Image.NEAREST).save(out + "_k%d.png" % s)
