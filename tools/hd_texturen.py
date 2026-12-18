"""HD textures for Dolphin: course images with our songs (like the SR Future HD pack).

Dolphin replaces a texture by name (tools/dolphin_tex.py computes the names). This writes into
Dolphin's Load/Textures folder:

  0_Sonic Riders Overclocked/        own folder, applies to SRXE8P and SRXF8P (marker files
                                  SRXE8P.txt / SRXF8P.txt); "0_" sorts before other packs, so
                                  where two packs replace the same texture ours wins
    kurs_NN.png                   course images 1-16 (8x, 2048x1024): screenshot left, the four
                                  songs of the stage with their D-pad direction right
    dritte_N.png / name_N.png     third-track images and names (8x)
  <HD pack>/SRXE8P.txt, SRXF8P.txt  lets an existing Riders HD pack (e.g. the Future pack in
                                  GXEE8P) work for our versions too

The course images of the US game and SR Future are identical, so the Future pack's song lists
would show Future's songs in our versions - ours replace them. Screenshots come from the HD
pack when it is there (local only, nothing of it is copied elsewhere), else the original image
is upscaled.

    python tools/hd_texturen.py [pack folder name, default GXEE8P]
"""
import json
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import dolphin_tex as dtx  # noqa: E402
import riders  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
IDS = ("SRXE8P", "SRXF8P")
OWN = "0_Sonic Riders Overclocked"
S = 8                                       # scale of the HD images (pack: 2048x1024 for 256x128)
VIS = (1 * S, 2 * S, 195 * S, 86 * S)       # part of the course texture the menu shows
FONT_B = "C:/Windows/Fonts/seguibli.ttf"    # Segoe UI Black Italic
FONT_S = "C:/Windows/Fonts/seguisbi.ttf"
STAGES = ["Metal City", "Splash Canyon", "Egg Factory", "Green Cave", "Sand Ruins", "Babylon Garden",
          "Digital Dimension", "SEGA Carnival", "Night Chase", "Red Canyon", "Ice Factory", "White Cave",
          "Dark Desert", "Sky Road", "Babylon Guardian", "SEGA Illusion"]
SHOW = "URLD"                               # list order on the image (as the Future pack)


def textures_dir():
    for p in (os.path.expanduser("~/OneDrive/Dokumente/Dolphin Emulator/Load/Textures"),
              os.path.expanduser("~/OneDrive/Documents/Dolphin Emulator/Load/Textures"),
              os.path.expanduser("~/Documents/Dolphin Emulator/Load/Textures"),
              os.path.join(os.environ.get("APPDATA", ""), "Dolphin Emulator/Load/Textures"),
              os.path.expanduser("~/Library/Application Support/Dolphin/Load/Textures")):      # Mac
        if os.path.isdir(p) and os.listdir(p):
            ordner_umziehen(p)
            return p
    raise SystemExit("Dolphin-Ordner Load/Textures nicht gefunden")


OWN_ALT = "0_Sonic Riders Extended"          # name until 2026-12-09 (project renamed to Overclocked)


def ordner_umziehen(tdir):
    """move the own HD folder from the old project name to the new one, once. Moved, not copied: two
    folders with the same pictures would make Dolphin warn about duplicates. Dolphin finds the folder by
    its marker files (SRXE8P.txt ...), not by its name."""
    alt, neu = os.path.join(tdir, OWN_ALT), os.path.join(tdir, OWN)
    if not os.path.isdir(alt):
        return
    if os.path.isdir(neu):
        print(f"Hinweis: es gibt „{OWN_ALT}“ und „{OWN}“ - der alte Ordner bleibt liegen, bitte von Hand löschen")
        return
    try:
        os.rename(alt, neu)
        print(f"HD-Ordner umbenannt: {OWN_ALT} -> {OWN}")
    except OSError as e:
        print(f"HD-Ordner konnte nicht umbenannt werden ({e}) - ist Dolphin offen oder synchronisiert OneDrive gerade?")


def menu_textures(path):
    """{texture name: (dolphin name, decoded image)} of the course menu archive (group 0x9C50)"""
    import gctex
    d = open(path, "rb").read()
    if riders.is_compressed(d):
        d = riders.decompress(d)
    g = next(g for g in riders.read_archive(d) if g["id"] == 0x9C50)
    out = {}
    for nm, fmt, w, h, body, tlut, mips in dtx.gvr_textures(g["files"][3]):
        short = nm.replace("\\", "/").rsplit("/", 1)[-1]
        img = gctex.decode(fmt, w, h, body, tlut, 2) if fmt in (8, 9) else None
        out[short] = (dtx.name(fmt, w, h, body, tlut, mips), img)
    return out


def dpad(size, d):
    """D-pad icon, direction d (U/R/L/D) highlighted"""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    a = size // 3
    grey, dark, hi = (190, 190, 190, 255), (120, 120, 120, 255), (255, 165, 20, 255)
    dr.rounded_rectangle((a, 0, 2 * a, size - 1), a // 4, fill=grey, outline=dark, width=max(2, size // 40))
    dr.rounded_rectangle((0, a, size - 1, 2 * a), a // 4, fill=grey, outline=dark, width=max(2, size // 40))
    arms = {"U": (a, 0, 2 * a, a), "D": (a, 2 * a, 2 * a, size - 1), "L": (0, a, a, 2 * a), "R": (2 * a, a, size - 1, 2 * a)}
    m = a // 4
    for k, (x0, y0, x1, y1) in arms.items():
        if k == d:
            dr.rounded_rectangle((x0, y0, x1, y1), a // 4, fill=hi)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        tri = {"U": [(cx, cy - m), (cx - m, cy + m * .6), (cx + m, cy + m * .6)],
               "D": [(cx, cy + m), (cx - m, cy - m * .6), (cx + m, cy - m * .6)],
               "L": [(cx - m, cy), (cx + m * .6, cy - m), (cx + m * .6, cy + m)],
               "R": [(cx + m, cy), (cx - m * .6, cy - m), (cx - m * .6, cy + m)]}[k]
        dr.polygon(tri, fill=(255, 255, 255, 255) if k == d else dark)
    dr.ellipse((size / 2 - a / 3, size / 2 - a / 3, size / 2 + a / 3, size / 2 + a / 3), fill=dark)
    return im


def fit(dr, text, path, size, width, least):
    """largest font (size .. least) the text fits in; None if it does not fit even at least"""
    while size >= least:
        f = ImageFont.truetype(path, size)
        if dr.textlength(text, font=f) <= width:
            return f
        size -= 2
    return None


def fit_lines(dr, text, path, size, width, least):
    """text on one line, or on two (split at the best word break) -> (font, lines); every song
    name must be readable in full (user 2026-12-03)"""
    f = fit(dr, text, path, size, width, least + (size - least) // 3)
    if f:
        return f, [text]
    words = text.split()
    for sz in range(min(size, least + (size - least) // 3), 2 * S, -2):
        f = ImageFont.truetype(path, sz)
        best = None
        for i in range(1, len(words)):
            a, b = " ".join(words[:i]), " ".join(words[i:])
            wmax = max(dr.textlength(a, font=f), dr.textlength(b, font=f))
            if wmax <= width and (best is None or wmax < best[0]):
                best = (wmax, [a, b])
        if best:
            return f, best[1]
        if len(words) == 1 and dr.textlength(text, font=f) <= width:
            return f, [text]
    raise ValueError("Titel passt nicht: " + text)


def framed(img, box):
    """img scaled to cover box, with a black frame -> (image, position)"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    sc = max(w / img.width, h / img.height)
    im = img.convert("RGBA").resize((round(img.width * sc), round(img.height * sc)), Image.LANCZOS)
    l, t = (im.width - w) // 2, (im.height - h) // 2
    im = im.crop((l, t, l + w, t + h))
    ImageDraw.Draw(im).rectangle((0, 0, w - 1, h - 1), outline=(0, 0, 0, 255), width=S)
    return im


def course_image(stage, shot, titles):
    """2048x1024 course image: screenshot + the stage's four songs"""
    out = Image.new("RGBA", (256 * S, 128 * S), (0, 0, 0, 0))
    box = (3 * S, 2 * S, 105 * S, 72 * S)
    out.alpha_composite(framed(shot, box), box[:2])
    dr = ImageDraw.Draw(out)
    x_icon, x_text, right = 107 * S, 120 * S, VIS[2] - 2 * S
    row = (VIS[3] - VIS[1]) // 4
    for i, d in enumerate(SHOW):
        y = VIS[1] + i * row - S
        out.alpha_composite(dpad(12 * S, d), (x_icon, y + S))
        title, game = titles.get("%02d%s" % (stage, d), ["", ""])
        if not title:
            title, game = "Zufall", "aus den Liedern der Strecke"
        f1, lines = fit_lines(dr, title, FONT_B, 9 * S, right - x_text, 6 * S)
        ty = y - S
        for ln in lines:
            dr.text((x_text, ty), ln, font=f1, fill=(0, 0, 0, 255))
            ty += round(f1.size * (1.2 if len(lines) == 1 else 1.0))
        if game:
            ty += S // 2 if len(lines) > 1 else 0
            f2, glines = fit_lines(dr, game, FONT_S, 5 * S, right - x_text, 3 * S)
            for ln in glines[:1] if len(lines) > 1 else glines:
                if len(lines) > 1 and len(glines) > 1:
                    ln = " ".join(glines)
                    f2 = fit(dr, ln, FONT_S, 4 * S, right - x_text, 2 * S) or f2
                dr.text((x_text, ty), ln, font=f2, fill=(0, 0, 0, 255))
                ty += round(f2.size * 1.05)
    return out


def third_image(region, preview):
    """2048x1024 third-track image: the preview over the whole visible part + music note"""
    out = Image.new("RGBA", (256 * S, 128 * S), (0, 0, 0, 0))
    out.alpha_composite(framed(preview, VIS), VIS[:2])
    dr = ImageDraw.Draw(out)
    txt = "Zufallsmusik: %s + %s   ·   A = Original" % (STAGES[region], STAGES[region + 8])
    f = fit(dr, txt, FONT_S, 5 * S, VIS[2] - VIS[0] - 8 * S, 2 * S)
    w = dr.textlength(txt, font=f)
    x1, y1 = VIS[2] - 2 * S, VIS[3] - 2 * S
    dr.rounded_rectangle((x1 - w - 4 * S, y1 - 8 * S, x1, y1), 2 * S, fill=(0, 0, 0, 170))
    dr.text((x1 - w - 2 * S, y1 - 7.5 * S), txt, font=f, fill=(255, 255, 255, 255))
    return out


def name_image(text):
    """HD of menu_variant.make_name (256x32 -> 2048x256)"""
    out = Image.new("RGBA", (256 * S, 32 * S), (0, 0, 0, 0))
    dr = ImageDraw.Draw(out)
    size = 19 * S
    while size > 12 * S:
        f = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", size)
        if dr.textlength(text, font=f) + 8 * S <= 160 * S:
            break
        size -= S
    dr.text((3 * S, 0), text, font=f, fill=(255, 255, 255, 255), stroke_width=2 * S, stroke_fill=(0, 0, 0, 255))
    return out


def build(pack="GXEE8P", menus=None):
    import menu_variant as mv
    tdir = textures_dir()
    own = os.path.join(tdir, OWN)
    os.makedirs(own, exist_ok=True)
    for f in os.listdir(own):
        if f.startswith("tex1_"):
            os.remove(os.path.join(own, f))
    for i in IDS:
        open(os.path.join(own, i + ".txt"), "w").close()
    pk_dir = os.path.join(tdir, pack)
    pk = dtx.pack_names(pk_dir) if os.path.isdir(pk_dir) else {}
    if pk:
        for i in IDS:
            open(os.path.join(pk_dir, i + ".txt"), "w").close()
    titles = json.load(open(os.path.join(ROOT, "musik", "titel.json"), encoding="utf-8"))
    menus = menus or [os.path.join(ROOT, "work", "us", "menu", "TSGME"), os.path.join(ROOT, "work", "future", "menu", "TSGME")]
    tex = {}
    for m in menus:
        if os.path.exists(m):
            for k, v in menu_textures(m).items():
                tex.setdefault(k, []).append(v)
    written = set()

    def save(dname, img, label):
        if dname in written:
            return
        written.add(dname)
        img.save(os.path.join(own, dname + ".png"))
        print("  %-22s -> %s.png" % (label, dname))

    from_pack = 0
    for st in range(1, 17):
        for dname, img in tex.get("courseimg_%02d" % st, []):
            shot = img.crop((1, 2, 195, 86))
            src = pk.get(dname.lower())
            if src:
                hd = Image.open(src).convert("RGBA")
                shot = hd.crop((26, 16, 940, 644))         # the pack's screenshot (left part)
                from_pack += 1
            save(dname, course_image(st, shot, titles), "Kurs %02d %s" % (st, STAGES[st - 1]))
    for v in mv.SLOT_VARIANTS:                       # entries 3-5 of every region ("nX", "nY", "nZ")
        for r in range(8):
            name, path, _g = mv.slot_entry(r, v)
            if not path and name == mv.FREE_NAME:    # empty slot: the small black image is enough
                continue
            for dname, _img in tex.get(mv.tex_name(v, r, "img"), []):
                prev = Image.open(path) if path else Image.new("RGB", (920, 400), (0, 0, 0))
                save(dname, third_image(r, prev), "Platz %d-%d %s" % (r + 1, v, name))
            for dname, _img in tex.get(mv.tex_name(v, r, "name"), []):
                save(dname, name_image(name), "Name %d-%d" % (r + 1, v))
    for cup in (2, 3, 4):                            # Custom-Cups (slot sets 3 / 4 / 5)
        key = "cup_custom_img" if cup == 2 else "cup_custom%d_img" % (cup - 1)
        for dname, _img in tex.get(key, []):
            save(dname, mv.make_cup_preview(S, cup), mv.CUP_NAMES[cup - 2])
    try:                                             # track textures in full size (+ list "Externe Texturen.md")
        import hd_strecken
        hd_strecken.build(own)
    except Exception as e:
        print("Strecken-HD übersprungen:", e)
    print("HD-Texturen: %d Bilder in %s (Screenshots aus dem Paket: %d); Paket %s für %s freigeschaltet: %s"
          % (len(written), own, from_pack, pack, "/".join(IDS), "ja" if pk else "nein (nicht gefunden)"))
    return own


if __name__ == "__main__":
    build(*(sys.argv[1:2] or ["GXEE8P"]))
