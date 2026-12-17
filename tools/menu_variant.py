"""Adds the track slot art (entries 3-5 of every region: "nX", "nY", "nZ") to the course menu files TSGM<lang>.

Archive group 0x9C50: file 2 = 2D scene of the course menus, file 3 = its texture
archive (GVR list). The scene's part table (at the offset in header +0x0C:
u32 count, u32 0, then count x {u32 texture, f32 u, v, w, h}) maps the part
numbers used by the menu code (course images 17-32, names 111-126 from the
"stagename" atlas) to texture rectangles. Two textures and two parts are
appended: MENU_PART_IMG (preview) and MENU_PART_NAME (name).

Usage: python tools/menu_variant.py  -> work/us/menu/TSGM<E,F,G,I,J,S>
"""
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import gno  # noqa: E402
import riders  # noqa: E402
import patches_us  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
LANGS = "EFGIJS"
GROUP = 0x9C50
# third track per region (region index 0-7 = stage 1-8): name, preview image or None
# (None = the region's hero preview, colour graded for the theme, marked "IN ARBEIT"),
# grade colours (dark, light)
REGIONS = [     # placeholder until a track slot is set (zielplaetze.json): name, image, grade colours
    ("Strecke 1-3", None, ((60, 20, 40), (255, 170, 90))),        # region 1: city
    ("Strecke 2-3", None, ((5, 10, 40), (120, 170, 255))),        # region 2: canyon
    ("Strecke 3-3", None, ((30, 10, 45), (190, 120, 255))),       # region 3: factory
    ("Strecke 4-3", None, ((0, 20, 25), (90, 255, 170))),         # region 4: cave
    ("Strecke 5-3", None, ((40, 30, 10), (250, 230, 150))),       # region 5: desert
    ("Strecke 6-3", None, ((15, 15, 30), (200, 200, 255))),       # region 6: Babylon Garden
    ("Strecke 7-3", None, ((10, 0, 40), (0, 255, 255))),          # region 7: digital
    ("Strecke 8-3", None, ((20, 30, 60), (120, 200, 255))),       # region 8: SEGA
]
OUT_DIR = os.path.join(ROOT, "work", "us", "menu")


def encode_rgb5a3(img):
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    out = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 4):
            for y in range(by, by + 4):
                for x in range(bx, bx + 4):
                    r, g, b, a = px[x, y]
                    if a >= 0xE0:
                        v = 0x8000 | (r >> 3) << 10 | (g >> 3) << 5 | (b >> 3)
                    else:
                        v = (a >> 5) << 12 | (r >> 4) << 8 | (g >> 4) << 4 | (b >> 4)
                    out += struct.pack(">H", v)
    return bytes(out)


PREVIEW_RECT = (1 / 256, 1 / 128, 194 / 256, 84 / 128)
NAME_RECT = (0.0, 0.0, 160 / 256, 24 / 32)


def hero_preview(textures, region):
    """Decoded hero course image of a region (texture courseimg_0<n>, C8 + palette)."""
    import gctex
    names, arch = textures
    i = names.index(next(n for n in names if n.endswith("courseimg_%02d" % (region + 1))))
    n = struct.unpack_from(">H", arch, 0)[0]
    o = struct.unpack_from(">I", arch, 4 + 4 * i)[0]
    g = arch[o:]
    fmt = g[0x1B]
    w, h = struct.unpack_from(">HH", g, 0x1C)
    body = g[0x20:]
    pal = 32 if fmt == 8 else 512
    img = gctex.decode(fmt, w, h, body[pal:], body[:pal], 2)
    return img.crop((1, 2, 195, 86))      # visible part (UV rect of the original parts)


FREE_NAME = "– frei –"     # empty slot (user 2026-12-03: name "None", black image; cannot be started)


def slot_entry(region, variant=3):
    """name / preview of a region's slot entry (variant 3-5): track slot from strecken/zielplaetze.json
    (name, menu_preview.png in the track folder); empty slot -> FREE_NAME and no image"""
    import zielplaetze
    name, path, grade = FREE_NAME, None, REGIONS[region][2]
    for r, v, track, n in zielplaetze.slots():
        if (r, v) == (region + 1, variant):
            name = n
            p = os.path.join(ROOT, "strecken", track, "menu_preview.png")
            if os.path.exists(p):
                path = p
    return name, path, grade


def make_preview(region, textures, variant=3):
    name, path, grade = slot_entry(region, variant)
    canvas = Image.new("RGBA", (256, 128), (0, 0, 0, 255))
    if path:
        im = Image.open(path).convert("RGBA").resize((194, 84), Image.LANCZOS)
    elif name == FREE_NAME:                   # empty slot: black with "– frei –" and the slot number
        im = Image.new("RGBA", (194, 84), (0, 0, 0, 255))
        d = ImageDraw.Draw(im)
        d.text((97, 36), FREE_NAME, font=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18), anchor="mm",
               fill=(150, 150, 160, 255))
        d.text((97, 60), "Platz %d-%d" % (region + 1, variant), font=ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 11),
               anchor="mm", fill=(90, 90, 100, 255))
    else:
        from PIL import ImageOps
        base = hero_preview(textures, region).convert("RGB")
        im = ImageOps.colorize(ImageOps.grayscale(base), grade[0], grade[1]).convert("RGBA")
        d = ImageDraw.Draw(im)
        font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 16)
        d.text((97, 66), "IN ARBEIT", font=font, anchor="mm", fill=(255, 255, 255, 255), stroke_width=2,
               stroke_fill=(0, 0, 0, 255))
    canvas.paste(im, (1, 1))
    return canvas


def make_name(region, variant=3):
    text = slot_entry(region, variant)[0]
    canvas = Image.new("RGBA", (256, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    size = 19
    while True:
        font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", size)
        if d.textlength(text, font=font) + 8 <= 160 or size <= 12:
            break
        size -= 1
    d.text((3, 0), text, font=font, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
    return canvas


def texture_image(arch, i):
    """decoded texture i of a texture archive (GVRT inside, palette formats as in the header)"""
    import gctex
    n = struct.unpack_from(">H", arch, 0)[0]
    o = struct.unpack_from(">I", arch, 4 + 4 * i)[0]
    g = arch[o:]
    j = g.find(b"GVRT")
    fl, fmt = g[j + 0x0A], g[j + 0x0B]
    w, h = struct.unpack_from(">HH", g, j + 0x0C)
    body = g[j + 0x10:]
    if fmt in (8, 9):
        pal = 32 if fmt == 8 else 512
        return gctex.decode(fmt, w, h, body[pal:], body[:pal], fl >> 4).convert("RGBA")
    return gctex.decode(fmt, w, h, body).convert("RGBA")


def texture_names(arch):
    n, z, hf = struct.unpack_from(">HBB", arch, 0)
    p = 4 + 4 * n + (n if hf else 0)
    out = []
    for _ in range(n):
        e = arch.index(b"\0", p)
        out.append(arch[p:e].decode("latin-1"))
        p = e + 1
    return out


def append_texture(arch, name, gvr):
    """Texture archive: u16 n, u8 0, u8 hasFlags, offsets, flags, names, data -> new archive with one more."""
    n, z, hf = struct.unpack_from(">HBB", arch, 0)
    offs = list(struct.unpack_from(">%dI" % n, arch, 4))
    flags = arch[4 + 4 * n:4 + 5 * n] if hf else b""
    p = 4 + 4 * n + (n if hf else 0)
    names = []
    for _ in range(n):
        e = arch.index(b"\0", p)
        names.append(arch[p:e].decode("latin-1"))
        p = e + 1
    bodies = [arch[offs[i]:(offs[i + 1] if i + 1 < n else len(arch))] for i in range(n)]
    base = names[0].rsplit("\\", 1)[0] + "\\" if "\\" in names[0] else ""
    names.append(base + name)
    bodies.append(gvr)
    flags = bytes(flags) + (bytes([flags[-1]]) if hf else b"")
    n += 1
    head = bytearray(struct.pack(">HBB", n, z, hf)) + bytes(4 * n) + flags
    for nm in names:
        head += nm.encode("latin-1") + b"\0"
    head += bytes(-len(head) % 0x20)
    data = bytearray()
    for i, bdy in enumerate(bodies):
        struct.pack_into(">I", head, 4 + 4 * i, len(head) + len(data))
        data += bdy
        data += bytes(-len(data) % 0x20)
    return bytes(head + data), n - 1


def append_parts(scene, parts):
    po = struct.unpack_from(">I", scene, 0x0C)[0]
    n = struct.unpack_from(">I", scene, po)[0]
    if po + 8 + 20 * n > len(scene):
        raise ValueError("unexpected part table")
    if n != patches_us.MENU_PART_IMG:
        raise ValueError(f"part table has {n} parts, expected {patches_us.MENU_PART_IMG}")
    out = bytearray(scene[:po + 8 + 20 * n])
    for tex, rect in parts:
        out += struct.pack(">I4f", tex, *rect)
    struct.pack_into(">I", out, po, n + len(parts))
    return bytes(out + bytes(-len(out) % 0x20))


# ---------------------------------------------------------------- three rows (2026-12-02)
# Scene format (file 2): header u16 640, u16 480, ..., u32 +0x0C part table (absolute), u32 +0x10
# object count, u32 +0x14 part table (relative to 0x10), object offsets from 0x18 (relative to 0x10).
# Object: u32 element count, u32 size, element offsets (relative to the object). Element 0 holds the
# number of animations (u16 at +4). Element: u16 keys + 1, u16 0x2C, u32 animation count, u32 type<<24 |
# part, u32, u32, u32, s16 x, s16 y, u32, 4 x RGBA; then one key per animation, highest first:
# (u16 kind, u16 anim, u16 flags, u16 words) + data - empty (2, a, 0, 2), colour (3, a, 1, 7) + 0x00180010 +
# 4 x RGBA, part (2, a, 1, 4) + 0 + 0x04000000 | part. Object 0 = the course list (2 rows); the Grand Prix
# list (object 2) has 3 rows at y 16 / 49 / 82 - the course list gets the same layout plus animation 3.
WHITE, DIM_NAME, HIDE_NAME, DIM_PLATE, BLACK = 0xFFFFFFFF, 0x32323280, 0x32323200, 0x323232FF, 0x000000FF


def _element(part, x, y, base, keys):
    """keys: {anim: None (base) | ("c", rgba) | ("p", part)} for animations 3..0"""
    out = bytearray(struct.pack(">HHIIIIIhhI", len(keys) + 1, 0x2C, len(keys), 0x04000000 | part, 0x02000000, 0x04000400, 0,
                                x, y, 0) + struct.pack(">4I", *([base] * 4)))
    for an in sorted(keys, reverse=True):
        k = keys[an]
        if k is None:
            out += struct.pack(">HHHH", 2, an, 0, 2)
        elif k[0] == "c":
            out += struct.pack(">HHHHI4I", 3, an, 1, 7, 0x00180010, *([k[1]] * 4))
        else:
            out += struct.pack(">HHHHII", 2, an, 1, 4, 0, 0x04000000 | k[1])
    return bytes(out)


def _object(scene, idx):
    n = struct.unpack_from(">I", scene, 0x10)[0]
    offs = list(struct.unpack_from(">%dI" % n, scene, 0x18))
    o = offs[idx] + 0x10
    cnt, size = struct.unpack_from(">II", scene, o)
    eo = struct.unpack_from(">%dI" % cnt, scene, o + 8)
    return [bytes(scene[o + eo[k]:o + (eo[k + 1] if k + 1 < cnt else size)]) for k in range(cnt)]


def _replace_object(scene, idx, els):
    """rebuild object idx from element byte strings; later objects and the part table move"""
    scene = bytearray(scene)
    n = struct.unpack_from(">I", scene, 0x10)[0]
    offs = list(struct.unpack_from(">%dI" % n, scene, 0x18))
    o = offs[idx] + 0x10
    size = struct.unpack_from(">I", scene, o + 4)[0]
    head = 8 + 4 * len(els)
    body, rel = bytearray(), []
    for e in els:
        rel.append(head + len(body))
        body += e
    obj = struct.pack(">II", len(els), head + len(body)) + struct.pack(">%dI" % len(els), *rel) + body
    delta = len(obj) - size
    out = scene[:o] + obj + scene[o + size:]
    for k in range(idx + 1, n):
        struct.pack_into(">I", out, 0x18 + 4 * k, offs[k] + delta)
    struct.pack_into(">I", out, 0x0C, struct.unpack_from(">I", out, 0x0C)[0] + delta)
    struct.pack_into(">I", out, 0x14, struct.unpack_from(">I", out, 0x14)[0] + delta)
    return bytes(out)


CUP_PART_IMG = patches_us.CUP_PART_IMG            # after the 3 x 8 x (image, name) of the slots
CUP_PART_NAME = CUP_PART_IMG + 1
ROW_NAME = patches_us.ROW_PARTS[:3]                # placeholder parts of the rows (the menu code maps them)
ROW_IMG = patches_us.ROW_PARTS[3]


def part_entry(scene, n):
    """(texture, rect) of part n of the scene's part table"""
    po = struct.unpack_from(">I", scene, 0x0C)[0]
    t, *rect = struct.unpack_from(">I4f", scene, po + 8 + 20 * n)
    return t, tuple(rect)


def gp_custom(scene):
    """Grand Prix cup list (object 2: Helden-Cup / Babylon-Cup / Regel-Einstell.): the third row shows
    "Custom-Cup" and the cup image of the third tracks (animation 1 = third row highlighted)"""
    els = _object(scene, 2)
    if struct.unpack_from(">I", els[3], 8)[0] & 0xFFFFFF != 0x4A:
        raise ValueError("Grand Prix cup list not as expected (already patched?)")
    e3 = bytearray(els[3])
    struct.pack_into(">I", e3, 8, 0x04000000 | CUP_PART_NAME)
    e7 = bytes(els[7])
    keys, p = [], 0x30
    while p < len(e7):
        kind, an, fl, words = struct.unpack_from(">HHHH", e7, p)
        keys.append((an, e7[p:p + words * 4]))
        p += words * 4
    new7 = bytearray(e7[:0x30])
    for an, raw in keys:
        if an == 1:
            raw = struct.pack(">HHHHIII4I", 3, 1, 2, 9, 4, 0x00180010, 0x04000000 | CUP_PART_IMG, *([WHITE] * 4))
        new7 += raw
    els[3], els[7] = bytes(e3), bytes(new7)
    # the game plays animation (cursor + 2) when the Babylon cup is open: the third row asks for
    # animation 4, which the original list does not have (rules: no image) -> everything stayed in
    # the base state and the cup image (base alpha 0) was invisible (user test 2026-12-03). New
    # animation 4: rows / plates in their base state (rows 1-2 grey, row 3 bright), image = Custom-Cup
    e0 = bytearray(els[0])
    struct.pack_into(">H", e0, 4, 5)
    els[0] = bytes(e0)
    def key_of(el, an):
        q = 0x30
        while q + 8 <= len(el):
            kind, a_, fl, words = struct.unpack_from(">HHHH", el, q)
            if a_ == an:
                return bytearray(el[q:q + words * 4])
            q += words * 4
        return bytearray(struct.pack(">HHHH", 2, an, 0, 2))
    # rows / plates: unselected like in the other cups' animations, the third plate like the selected
    # first plate (animation 2 = Helden-Cup selected), the third row like "rules selected" (animation 1)
    src = {1: (1, 3), 2: (2, 2), 3: (3, 1), 4: (4, 3), 5: (5, 2), 6: (4, 2)}
    for k in range(1, 8):
        e = bytearray(els[k])
        if k == 7:
            key = struct.pack(">HHHHIII4I", 3, 4, 2, 9, 4, 0x00180010, 0x04000000 | CUP_PART_IMG, *([WHITE] * 4))
        else:
            key = key_of(els[src[k][0]], src[k][1])
            struct.pack_into(">H", key, 2, 4)
        struct.pack_into(">H", e, 0, struct.unpack_from(">H", e, 0)[0] + 1)
        struct.pack_into(">I", e, 4, 5)
        els[k] = bytes(e[:0x30] + key + e[0x30:])
    return _replace_object(scene, 2, els)


CUP_NAMES = ("Custom-Cup", "Custom-Cup 2", "Custom-Cup 3")   # cups 2-4 = slot sets 3 / 4 / 5
CUP_HUES = (0, 150, 85)                                      # red, blue, green (PIL hue 0-255)


def set_complete(variant):
    """all 8 regions of a slot set have a track"""
    return all(slot_entry(r, variant)[0] != FREE_NAME for r in range(8))


def make_cup_preview(scale=1, cup=2):
    """Custom-Cup image: red chrome band with our own emblem (tools/cup_emblem.py, user 2026-12-03: "ein
    rotes mit einer Anlehnung an das Black Arms Logo") like the Heroes / Babylon cup pictures, plus the
    hint that Z opens the rule settings (the list's third row used to be "Regel-Einstell.").
    scale 8 = HD version for Dolphin (tools/hd_texturen.py)"""
    import cup_emblem
    k = scale
    canvas = Image.new("RGBA", (256 * k, 128 * k), (0, 0, 0, 255))
    im = cup_emblem.draw(size=(194 * k, 84 * k)).convert("RGBA")
    bar = Image.new("RGBA", (194 * k, 13 * k), (0, 0, 0, 150))
    im.alpha_composite(bar, (0, 71 * k))
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 10 * k)
    d.text((97 * k, 77.5 * k), "Z = Regel-Einstellungen", font=font, anchor="mm", fill=(255, 255, 255, 255), stroke_width=k, stroke_fill=(0, 0, 0, 255))
    if CUP_HUES[cup - 2]:                       # the other Custom-Cups: same emblem in another colour
        alpha = im.split()[3]
        h, s_, v = im.convert("RGB").convert("HSV").split()
        h = h.point(lambda x: (x + CUP_HUES[cup - 2]) % 256)
        im = Image.merge("HSV", (h, s_, v)).convert("RGB").convert("RGBA")
        im.putalpha(alpha)
    if not set_complete(cup + 1):               # set without all 8 tracks: cannot be started
        im = Image.blend(im, Image.new("RGBA", im.size, (0, 0, 0, 255)), 0.6)
        d = ImageDraw.Draw(im)
        d.text((97 * k, 36 * k), FREE_NAME, font=ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 18 * k),
               anchor="mm", fill=(255, 255, 255, 255), stroke_width=k, stroke_fill=(0, 0, 0, 255))
    canvas.paste(im, (k, k))
    return canvas


STRIP_X0, STRIP_DX, STRIP_Y, THUMB = 34, 72, 98, 67    # 8 thumbnails across the screen (screen units)
STRIP_W, STRIP_H, STRIP_ROW = 576, 68, 80              # one cup row in the strip texture (1024 x 512, CMPR)
STRIP_TEX_H = 512
LIST_ORIGIN = (0, 239)                                  # screen position of the Grand Prix list (object 2)


def _cell(sheet, k):
    """cell k (0-8) of a 256 x 256 3 x 3 thumbnail sheet (84 px cells)"""
    return sheet.crop(((k % 3) * 84, (k // 3) * 84, (k % 3) * 84 + 84, (k // 3) * 84 + 84))


def make_strip_sheet(variant=3):
    """the Custom-Cup tracks like the game's coursechoose_00 / _01: 256 x 256, 3 x 3 cells of 84 with a
    rounded white frame, cell k = region k"""
    sheet = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for r in range(8):
        _n, path, _g = slot_entry(r, variant)
        cell = Image.new("RGBA", (84, 84), (0, 0, 0, 0))
        mask = Image.new("L", (84, 84), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, 83, 83], radius=9, fill=255)
        cell.paste(Image.new("RGBA", (84, 84), (255, 255, 255, 255)), (0, 0), mask)
        if path:
            src = Image.open(path).convert("RGBA")
            s_ = min(src.width, src.height)
            src = src.crop(((src.width - s_) // 2, (src.height - s_) // 2, (src.width + s_) // 2, (src.height + s_) // 2))
            m2 = Image.new("L", (76, 76), 0)
            ImageDraw.Draw(m2).rounded_rectangle([0, 0, 75, 75], radius=6, fill=255)
            cell.paste(src.resize((76, 76), Image.LANCZOS), (4, 4), m2)
        sheet.paste(cell, ((r % 3) * 84, (r // 3) * 84), cell)
    return sheet


def thumb_from_courseimg(img):
    """a strip thumbnail (84 x 84, rounded corners) from a big course image (visible 194 x 84 part)"""
    vis = img.convert("RGBA").crop((1, 2, 195, 86))
    sq = vis.crop((55, 0, 139, 84))
    mask = Image.new("L", (84, 84), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, 83, 83], radius=8, fill=255)
    out = Image.new("RGBA", (84, 84), (0, 0, 0, 0))
    out.paste(sq, (0, 0), mask)
    return out


def make_cup_strips(hero_sheet, babylon_sheet, extra=None):
    """Grand Prix strip pictures (user 2026-12-03: all 8 tracks of the cup on top): 1024 x 256, rows at
    y 0 / 80 / 160 = Heroes / Babylon / Custom, each 8 thumbnails of THUMB px, STRIP_DX apart.
    coursechoose_01 only holds the five Babylon-Cup tracks, cells 5-7 are battle stages (user 2026-12-03:
    "die letzten 3 ... sind die Wettkampf Stages") -> Sky Road / Babylon Guardian / SEGA Illusion come
    from courseimg_14-16 (extra: {k: 84 x 84 thumbnail})"""
    out = Image.new("RGBA", (1024, STRIP_TEX_H), (0, 0, 0, 0))
    for row, sheet in enumerate((hero_sheet, babylon_sheet) + tuple(make_strip_sheet(v) for v in SLOT_VARIANTS)):
        for k in range(8):
            cell = (extra or {}).get(k) if row == 1 else None
            t = (cell if cell is not None else _cell(sheet.convert("RGBA"), k)).resize((THUMB, THUMB), Image.LANCZOS)
            out.alpha_composite(t, (k * STRIP_DX, row * STRIP_ROW))
    return out


def gp_strip(scene):
    """the game's Grand Prix strip (10 tasks drawing at the anchors of object 12, sliding per cup) is hidden;
    instead the cup list (object 2, animation = cursor + 2, or 0 / 1 while Babylon is locked) gets one more
    element: the strip picture of the chosen cup (parts STRIP_PART0 + 0/1/2), no sliding"""
    els = _object(scene, 12)
    if len(els) != 11:
        raise ValueError("Grand Prix strip not as expected")
    for i in range(1, 11):                     # the old anchors off screen (also in every key)
        e = bytearray(els[i])
        struct.pack_into(">h", e, 0x18, 1000)
        p = 0x30
        while p + 8 <= len(e):
            kind, an, fl, words = struct.unpack_from(">HHHH", e, p)
            if kind == 2 and fl == 1 and words == 4:
                struct.pack_into(">h", e, p + 12, 1000)
            p += max(words, 2) * 4
        els[i] = bytes(e)
    scene = _replace_object(scene, 12, els)
    els = _object(scene, 10)                   # arrows between the old frames
    for i in range(1, len(els)):
        e = bytearray(els[i])
        struct.pack_into(">h", e, 0x18, 1000)
        els[i] = bytes(e)
    return _replace_object(scene, 10, els)


def _rekey(el, part, base, keys):
    """element el (original header kept) with part / base colour and new keys {anim: key bytes}"""
    e = bytearray(el[:0x30])
    struct.pack_into(">H", e, 0, len(keys) + 1)
    struct.pack_into(">I", e, 4, len(keys))
    if part is not None:
        struct.pack_into(">I", e, 8, (struct.unpack_from(">I", e, 8)[0] & 0xFF000000) | part)
    struct.pack_into(">4I", e, 0x20, *([base] * 4))
    for an in sorted(keys, reverse=True):
        e += keys[an]
    return bytes(e)


def _key_c(an, rgba): return struct.pack(">HHHHI4I", 3, an, 1, 7, 0x00180010, *([rgba] * 4))
def _key_p(an, part): return struct.pack(">HHHHII", 2, an, 1, 4, 0, 0x04000000 | part)
def _key_pc(an, part, rgba): return struct.pack(">HHHHIII4I", 3, an, 2, 9, 4, 0x00180010, 0x04000000 | part, *([rgba] * 4))


GP_ANIMS = 2 + patches_us.GP_CUPS          # the game plays animation cursor + 2 (0 / 1 while Babylon is locked)


def gp_cursor(an):
    """cursor (cup) shown by animation an; animation 0 / 1 = locked Babylon cup (cursor 0 / 2)"""
    return an - 2 if an >= 2 else (0, 2)[an]


def gp_scroll(c):
    """first cup in the top row for cursor c (3 rows, the cursor goes down to the last row, then the list moves)"""
    return min(max(c - 2, 0), patches_us.GP_CUPS - 3)


def gp_five(scene):
    """Grand Prix cup list (object 2) with 5 cups in its 3 rows (user 2026-12-05: Custom Cup 4 und 5).
    Original object 2: element 0 = animation count, 1-3 = row names (Helden-Cup 0x8A, Babylon-Cup 0x8B,
    Regel-Einstell. 0x4A), 4-6 = plates, 7 = cup image, 8 = frame. Everything per animation (= cursor + 2):
    row k shows cup scroll + k (name part), the cursor's row / plate bright, image + strip of the cursor's cup"""
    els = _object(scene, 2)
    if len(els) != 9 or struct.unpack_from(">I", els[3], 8)[0] & 0xFFFFFF != 0x4A:
        raise ValueError("Grand Prix cup list not as expected (already patched?)")
    def key_part(el, an):
        q = 0x30
        while q + 8 <= len(el):
            kind, a_, fl, words = struct.unpack_from(">HHHH", el, q)
            if a_ == an:                                 # part only: attr, part; part + colour: attrs, attr, part
                return struct.unpack_from(">I", el, q + (16 if fl == 2 else 12))[0] & 0xFFFFFF
            q += words * 4
        raise ValueError("cup image key missing")
    c45 = patches_us.CUP45_PART0
    names = [0x8A, 0x8B, CUP_PART_NAME, c45 + 1, c45 + 3]
    images = [key_part(els[7], 2), key_part(els[7], 3), CUP_PART_IMG, c45, c45 + 2]
    strips = [patches_us.STRIP_PART0 + c for c in range(patches_us.GP_CUPS)]
    e0 = bytearray(els[0])
    struct.pack_into(">H", e0, 4, GP_ANIMS)
    new = [bytes(e0)]
    for k in range(3):                                   # row names
        keys = {}
        for an in range(GP_ANIMS):
            c = gp_cursor(an)
            s_ = gp_scroll(c)
            keys[an] = _key_pc(an, names[s_ + k], WHITE if c - s_ == k else DIM_NAME)
        new.append(_rekey(els[1 + k], names[k], DIM_NAME, keys))
    for k in range(3):                                   # plates
        keys = {}
        for an in range(GP_ANIMS):
            c = gp_cursor(an)
            keys[an] = _key_c(an, WHITE if c - gp_scroll(c) == k else DIM_PLATE)
        new.append(_rekey(els[4 + k], None, DIM_PLATE, keys))
    new.append(_rekey(els[7], images[0], WHITE, {an: _key_pc(an, images[gp_cursor(an)], WHITE) for an in range(GP_ANIMS)}))
    new.append(els[8])                                   # frame
    new.append(_element(strips[0], STRIP_X0 - LIST_ORIGIN[0], STRIP_Y - LIST_ORIGIN[1], WHITE,
                        {an: ("p", strips[gp_cursor(an)]) for an in range(GP_ANIMS)}))
    return _replace_object(scene, 2, new)


def make_text_name(text):
    canvas = Image.new("RGBA", (256, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(canvas)
    font = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 19)
    d.text((3, 0), text, font=font, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
    return canvas


def three_rows(scene):
    scene = bytearray(scene)
    n = struct.unpack_from(">I", scene, 0x10)[0]
    offs = list(struct.unpack_from(">%dI" % n, scene, 0x18))
    o = offs[0] + 0x10
    cnt, size = struct.unpack_from(">II", scene, o)
    eo = struct.unpack_from(">%dI" % cnt, scene, o + 8)
    els = [bytes(scene[o + eo[k]:o + (eo[k + 1] if k + 1 < cnt else size)]) for k in range(cnt)]
    if cnt != 7 or struct.unpack_from(">I", els[1], 8)[0] & 0xFFFFFF != 0x6F:
        raise ValueError("course list object not as expected (already patched?)")
    e0 = bytearray(els[0])
    struct.pack_into(">H", e0, 4, 4)                       # 4 animations (0..3)
    new = [bytes(e0),
           _element(ROW_NAME[0], 15, 18, DIM_NAME, {3: None, 2: None, 1: ("c", WHITE), 0: ("c", WHITE)}),
           _element(ROW_NAME[1], 15, 50, DIM_NAME, {3: None, 2: ("c", WHITE), 1: None, 0: ("c", HIDE_NAME)}),
           _element(ROW_NAME[2], 15, 83, DIM_NAME, {3: ("c", WHITE), 2: None, 1: None, 0: ("c", HIDE_NAME)}),
           _element(0x22, 15, 16, DIM_PLATE, {3: None, 2: None, 1: ("c", WHITE), 0: ("c", WHITE)}),
           _element(0x22, 15, 49, DIM_PLATE, {3: None, 2: ("c", WHITE), 1: None, 0: ("c", BLACK)}),
           _element(0x22, 15, 82, DIM_PLATE, {3: ("c", WHITE), 2: None, 1: None, 0: ("c", BLACK)}),
           _element(ROW_IMG, 186, 20, WHITE, {3: None, 2: None, 1: None, 0: None}),   # image of the chosen entry
           els[6]]                                         # frame unchanged
    head = 8 + 4 * len(new)
    body, rel = bytearray(), []
    for e in new:
        rel.append(head + len(body))
        body += e
    obj = struct.pack(">II", len(new), head + len(body)) + struct.pack(">%dI" % len(new), *rel) + body
    delta = len(obj) - size
    out = scene[:o] + obj + scene[o + size:]
    for k in range(1, n):
        struct.pack_into(">I", out, 0x18 + 4 * k, offs[k] + delta)
    struct.pack_into(">I", out, 0x0C, struct.unpack_from(">I", out, 0x0C)[0] + delta)
    struct.pack_into(">I", out, 0x14, struct.unpack_from(">I", out, 0x14)[0] + delta)
    return bytes(out + bytes(-len(out) % 0x20))


SLOT_VARIANTS = (3, 4, 5)          # zielplaetze variants with menu art ("nX", "nY", "nZ")


def tex_name(variant, region, kind):
    """texture name in the menu archive (also used by tools/hd_texturen.py)"""
    if variant == 3:
        return "third_%s_%d" % (kind, region + 1)
    return "slot%d_%s_%d" % (variant, kind, region + 1)


# Riders Future (14.12.): the whole TSGME stays in memory and Future's "Normal Race" screen needs ~3 MB more heap
# for its preview video; with the full-size art (+2.4 MB) the heap overflows and the game hangs. Future builds
# therefore get small art: previews / cup images CMPR 128x64, names IA4 256x16, cup strip CMPR at half size.
# Measured (gsHeapInfo): free on the Normal Race screen with Future's own TSGME 522 KB (incl. our mod code).
FUTURE_NORMALRACE_FREE = 522 * 1024
FUTURE_MIN_RESERVE = 150 * 1024


def encode_ia4(img):
    """PIL image -> GX IA4 (8x4 tiles, byte = alpha << 4 | intensity)"""
    img = img.convert("RGBA")
    w, h = img.size
    px = img.load()
    out = bytearray()
    for ty in range(0, h, 4):
        for tx in range(0, w, 8):
            for y in range(ty, ty + 4):
                for x in range(tx, tx + 8):
                    r, g, b, a = px[x, y]
                    out.append(((a * 15 + 127) // 255) << 4 | ((r * 299 + g * 587 + b * 114) // 1000 * 15 + 127) // 255)
    return bytes(out)


def _art_gvr(img, name, klein):
    """preview / name texture: RGB5A3 at full size (US) or small formats (Future, see above)"""
    if not klein:
        w, h = img.size
        return gno.gvr(0x05, w, h, encode_rgb5a3(img), 1)
    if name:                                  # half height (14.12.: 256x32 left only ~127 KB reserve)
        return gno.gvr(0x02, 256, 16, encode_ia4(img.convert("RGBA").resize((256, 16), Image.LANCZOS)), 1)
    import gcenc
    import numpy
    small = img.convert("RGBA").resize((128, 64), Image.LANCZOS)
    return gno.gvr(0x0E, 128, 64, gcenc.encode_cmpr(numpy.asarray(small)), 1)


def build(src_dir=None, out_dir=None, langs=None, settings=False):
    # settings: the story entry of the main menu becomes "Einstellungen" (tools/einstellungen.py)
    """src_dir: folder with the base game's TSGM<lang> files (default: the US copy); out_dir: output
    folder; langs: languages present on the base disc (SR Future only has TSGME)"""
    global OUT_DIR
    OUT_DIR = out_dir or os.path.join(ROOT, "work", "us", "menu")
    src_dir = src_dir or os.path.join(ROOT, "extracted_us", "files")
    os.makedirs(OUT_DIR, exist_ok=True)
    out = {}
    art = None
    # unchanged inputs (base menus, slot names / previews, this code): keep the last result
    # (re-packing six languages takes ~45 s - BOOST quick swap)
    import hashlib
    import json
    h = hashlib.sha1()
    here = os.path.dirname(os.path.abspath(__file__))
    files = [os.path.join(src_dir, "TSGM" + lang) for lang in (langs or LANGS)]
    files += [os.path.join(here, f) for f in ("menu_variant.py", "patches_us.py", "gno.py", "riders.py", "zielplaetze.py", "cup_emblem.py",
                                              "einstellungen.py")]
    h.update(b"settings" if settings else b"-")
    klein = bool(getattr(patches_us, "FUTURE_LAYOUT", False))
    if klein:
        h.update(b"klein")
    files += [os.path.join(ROOT, "strecken", "zielplaetze.json")]
    for v in SLOT_VARIANTS:
        for r in range(len(REGIONS)):
            n, path, _g = slot_entry(r, v)
            h.update(("%d %d %s;" % (v, r, n)).encode())
            if path:
                files.append(path)
    for f in files:
        if os.path.exists(f):
            st = os.stat(f)
            h.update(("%s|%d|%d;" % (os.path.basename(f), st.st_size, int(st.st_mtime))).encode())
    cache = os.path.join(OUT_DIR, "_boost.json")
    if os.path.exists(cache):
        c = json.load(open(cache, encoding="utf-8"))
        if c.get("key") == h.hexdigest() and all(os.path.exists(os.path.join(ROOT, v)) for v in c["out"].values()):
            print("menu: unverändert, übernommen")
            return c["out"]
    for lang in (langs or LANGS):
        src = os.path.join(src_dir, "TSGM" + lang)
        d = open(src, "rb").read()
        comp = riders.is_compressed(d)
        if comp:
            d = riders.decompress(d)
        groups = riders.read_archive(d)
        g = next(g for g in groups if g["id"] == GROUP)
        tex = g["files"][3]
        if art is None:                       # images are the same for every language
            art = {}
            for v in SLOT_VARIANTS:
                for r in range(len(REGIONS)):
                    prev, name = make_preview(r, (texture_names(tex), tex), v), make_name(r, v)
                    sfx = "%d" % (r + 1) if v == 3 else "%d_%d" % (r + 1, v)
                    prev.save(os.path.join(OUT_DIR, "preview_%s.png" % sfx))
                    name.save(os.path.join(OUT_DIR, "name_%s.png" % sfx))
                    art[v, r] = (_art_gvr(prev, False, klein), _art_gvr(name, True, klein))
            cup_art = []
            for cup in (2, 3, 4):                         # Custom-Cups = slot sets 3 / 4 / 5
                cup_img, cup_name = make_cup_preview(cup=cup), make_text_name(CUP_NAMES[cup - 2])
                cup_img.save(os.path.join(OUT_DIR, "cup_custom.png" if cup == 2 else "cup_custom%d.png" % (cup - 1)))
                cup_art.append((_art_gvr(cup_img, False, klein), _art_gvr(cup_name, True, klein)))
            import gcenc
            names_ = texture_names(tex)
            sheets = [texture_image(tex, names_.index(next(n_ for n_ in names_ if n_.endswith(c)))) for c in ("coursechoose_00", "coursechoose_01")]
            extra = {k: thumb_from_courseimg(texture_image(tex, names_.index(next(n_ for n_ in names_ if n_.endswith("courseimg_%02d" % (9 + k))))))
                     for k in (5, 6, 7)}
            strip = make_cup_strips(*sheets, extra=extra)
            strip.save(os.path.join(OUT_DIR, "cup_strips.png"))
            if klein:                            # same UVs, half the texels
                small = strip.convert("RGBA").resize((512, STRIP_TEX_H // 2), Image.LANCZOS)
                strip_art = gno.gvr(0x0E, 512, STRIP_TEX_H // 2, gcenc.encode_cmpr(__import__("numpy").asarray(small)), 1)
            else:
                strip_art = gno.gvr(0x0E, 1024, STRIP_TEX_H, gcenc.encode_cmpr(__import__("numpy").asarray(strip)), 1)
        parts = []
        for v in SLOT_VARIANTS:              # part numbers: patches_us.menu_part(v - 2, r)
            for r in range(len(REGIONS)):
                gp, gn = art[v, r]
                tex, ti = append_texture(tex, tex_name(v, r, "img"), gp)
                tex, tn = append_texture(tex, tex_name(v, r, "name"), gn)
                parts += [(ti, PREVIEW_RECT), (tn, NAME_RECT)]
        tex, ti = append_texture(tex, "cup_custom_img", cup_art[0][0])
        tex, tn = append_texture(tex, "cup_custom_name", cup_art[0][1])
        parts += [(ti, PREVIEW_RECT), (tn, NAME_RECT)]
        scene = g["files"][2]                # row placeholders: shown as hero name / babylon name / X name / hero image
        parts += [part_entry(scene, 0x6F), part_entry(scene, 0x77), parts[1], part_entry(scene, 0x11)]
        tex, ts = append_texture(tex, "cup_strips", strip_art)
        parts += [(ts, (0.0, row * STRIP_ROW / STRIP_TEX_H, STRIP_W / 1024, STRIP_H / STRIP_TEX_H))
                  for row in range(patches_us.GP_CUPS)]
        assert len(parts) == patches_us.CUP45_PART0 - patches_us.MENU_PART_IMG
        for cup in (3, 4):                                # image / name of the 4th and 5th cup
            tex, ti = append_texture(tex, "cup_custom%d_img" % (cup - 1), cup_art[cup - 2][0])
            tex, tn = append_texture(tex, "cup_custom%d_name" % (cup - 1), cup_art[cup - 2][1])
            parts += [(ti, PREVIEW_RECT), (tn, NAME_RECT)]
        g["files"][3] = tex
        if settings:                         # main menu: story label -> "Einstellungen"
            import einstellungen
            einstellungen.patch_main_menu(lang, g["files"]).save(os.path.join(OUT_DIR, "einstellungen_%s.png" % lang))
        g["files"][2] = gp_five(gp_strip(three_rows(append_parts(g["files"][2], parts))))
        data = riders.write_archive(groups)
        if klein:                            # Future: heap left on the Normal Race screen
            reserve = FUTURE_NORMALRACE_FREE - (len(data) - len(d))
            print("menu: Future-Reserve im Normal-Race-Bildschirm etwa %d KB (Menüdatei +%d KB)" % (reserve // 1024, (len(data) - len(d)) // 1024))
            if reserve < FUTURE_MIN_RESERVE:
                raise ValueError("Future: Menüdatei zu groß - im Normal-Race-Bildschirm blieben nur etwa %d KB Speicher "
                                 "(mindestens %d KB nötig), das Spiel würde dort hängen." % (reserve // 1024, FUTURE_MIN_RESERVE // 1024))
        if comp:
            data = riders.compress(data)
        dst = os.path.join(OUT_DIR, "TSGM" + lang)
        open(dst, "wb").write(data)
        out["TSGM" + lang] = os.path.relpath(dst, ROOT).replace("\\", "/")
    print("menu: slot art in", ", ".join(out))
    json.dump({"key": h.hexdigest(), "out": out}, open(cache, "w", encoding="utf-8"))
    return out


if __name__ == "__main__":
    build()
