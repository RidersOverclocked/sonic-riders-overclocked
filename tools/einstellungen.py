"""Settings menu ("Einstellungen", user 2026-12-06): texts, font tables and the main menu label.

The menu is drawn with the game's own text routine RenderText (main.dol 0x80007300) and the menu
font that the main menu already has loaded: subfont 0 = group 0xA08C of TSGM<lang> (file 0 = text
table, file 1 = 1024 x 64 glyph texture, cells 18 x 18, 56 per row). A string is a list of 2-byte
glyphs: (0x40 | width, cell index); 0x80 0x02 = space, 0x80 0x01 = new line, 0x80 0x00 = end.
Every language file holds only the glyphs its own help texts need, in its own order -> the glyph
indices are found per language by comparing the cells with the German font, whose cells were
identified by eye (GERMAN_CELLS). Our strings live in the mod section (no game data is copied).

The main menu label of the (hidden) story entry becomes "Einstellungen": a new texture cut from the
game's own label atlas ms_so_txt_00 (e.g. "Audio-Einstellungen" -> "Einstellungen").
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))

FONT_GROUP = 0xA08C
CELL = 18
COLS = 56
LANG_ORDER = "JEFGSI"            # geMessageLanguage 0-5

# cell index -> character of TSGMG group 0xA08C (identified 2026-12-06)
GERMAN_CELLS = "ilIfj',.rt!()/:;}" + "\0\0" + '"*-Jksvxyz' + "LTaceßäEFXZbdghnopquöü+0123456789?ABCKPRSVÄDGHNUw®ÜOQmMW×‖○"
assert len(GERMAN_CELLS) == 88

# rows of the menu: (German, English, bit is "on" for the German/English value?)
# value texts: ON_ID / OFF_ID; "inverse" rows show "Aus" when their bit is set (bit = change from the game)
ROWS = (
    ("Rennmusik", "Race music", True),
    ("Unendlich Luft", "Infinite air", False),
    ("Unendlich Ringe", "Infinite rings", False),
    ("Anzeigen im Rennen", "Race display", True),
    ("Nebel", "Fog", True),
    ("Autopilot (Z + unten)", "Autopilot (z + down)", False),
    ("Angriffe", "Attacks", True),
    ("Leistungsanzeige", "Performance display", False),        # 2026-12-15, OPT_PERF (bit 7)
    ("Alle Typen", "All types", False),                         # 2026-12-15, OPT_TYPES (bit 8)
)
VALUES = (("An", "On"), ("Aus", "Off"))
HINT = ("Links/Rechts: ändern     B: zurück", "Left/Right: change     B: back")
N_ROWS = len(ROWS)
ON_ID, OFF_ID, HINT_ID = N_ROWS, N_ROWS + 1, N_ROWS + 2


def _font(path):
    """(alpha array of the glyph texture, {cell: width}) of a TSGM file's menu font, or None"""
    import numpy as np
    import riders
    import menu_variant as mv
    if not os.path.exists(path):
        return None
    d = open(path, "rb").read()
    if riders.is_compressed(d):
        d = riders.decompress(d)
    g = next((g for g in riders.read_archive(d) if g["id"] == FONT_GROUP), None)
    if g is None:
        return None
    t, tx = g["files"][0], g["files"][1]
    alpha = np.array(mv.texture_image(tx, 0).split()[3]).astype(int)
    cnt = struct.unpack_from(">I", t, 8)[0]
    widths = {}
    for o in struct.unpack_from(">%dI" % cnt, t, 12):
        while o + 1 < len(t):
            a, b = t[o], t[o + 1]
            if a & 0x80:
                if b == 0:
                    break
            else:
                widths[b] = a & 0x3F
            o += 2
    return alpha, widths


def _cell(alpha, i):
    r, c = divmod(i, COLS)
    return alpha[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL]


def char_map(path, ref_path):
    """{character: (cell, width)} of the font in TSGM file `path` (German reference `ref_path`)"""
    import numpy as np
    ref = _font(ref_path)
    cur = _font(path)
    if not ref or not cur:
        return {}
    ra, rw = ref
    ca, cw = cur
    refcells = [(i, _cell(ra, i)) for i in rw if i < len(GERMAN_CELLS) and GERMAN_CELLS[i] != "\0"]
    out = {}
    for i, w in cw.items():
        c = _cell(ca, i)
        j, cell = min(refcells, key=lambda jc: np.abs(c - jc[1]).sum())
        if np.abs(c - cell).sum() < 200:
            ch = GERMAN_CELLS[j]
            if ch not in out:
                out[ch] = (i, w)
    return out


def encode(text, cmap):
    """glyph string (bytes) of text; characters the font lacks are dropped (returned as 2nd value)"""
    out, missing = bytearray(), []
    for ch in text:
        if ch == " ":
            out += b"\x80\x02"
        elif ch in cmap:
            i, w = cmap[ch]
            out += bytes((0x40 | w, i))
        else:
            missing.append(ch)
    out += b"\x80\x00"
    return bytes(out), missing


def strings(german):
    k = 0 if german else 1
    return [r[k] for r in ROWS] + [VALUES[0][k], VALUES[1][k], HINT[k]]


def value_ids():
    """bytes: for every row (value id with bit clear, value id with bit set)"""
    out = bytearray()
    for _g, _e, inverse in ROWS:
        out += bytes((ON_ID, OFF_ID) if inverse else (OFF_ID, ON_ID))
    return bytes(out)


def build_tables(src_dir, langs, base):
    """Text tables for the mod section at address `base`.
    Returns (bytes, address of the 6 language pointers). Layout: 6 pointers (JEFGSI) to a SubFont-like
    struct like the game's SubFont {u32 header (set by the code every frame from gasSubFont[0]),
    u32 string table, u32 0}, then the
    structs, the string pointer arrays and the glyph strings."""
    ref = os.path.join(src_dir, "TSGMG")
    if not os.path.exists(ref):                     # SR Future: English only -> reference from the US copy
        ref = os.path.join(os.path.dirname(__file__), "..", "extracted_us", "files", "TSGMG")
    tables = {}
    for lang in LANG_ORDER:
        if lang not in langs:
            continue
        cmap = char_map(os.path.join(src_dir, "TSGM" + lang), ref)
        if not cmap:
            continue
        enc = [encode(s, cmap) for s in strings(lang == "G")]
        miss = sorted({m for _s, ms in enc for m in ms})
        if miss:
            print("einstellungen: Schrift %s ohne %s" % (lang, "".join(miss)))
        tables[lang] = [s for s, _m in enc]
    if not tables:
        raise ValueError("einstellungen: keine Menüschrift gefunden")
    fallback = tables.get("E") or next(iter(tables.values()))
    out = bytearray()
    ptrs = base
    n_str = len(fallback)
    struct_at = base + 4 * 6
    uniq = [lang for lang in LANG_ORDER if lang in tables]
    struct_addr = {lang: struct_at + 12 * k for k, lang in enumerate(uniq)}
    arrays_at = struct_at + 12 * len(uniq)
    array_addr = {lang: arrays_at + 4 * n_str * k for k, lang in enumerate(uniq)}
    p = arrays_at + 4 * n_str * len(uniq)
    str_addr = {}
    blob = bytearray()
    for lang in uniq:
        for k, s in enumerate(tables[lang]):
            str_addr[lang, k] = p + len(blob)
            blob += s
            blob += bytes(-len(blob) % 2)
    for lang in LANG_ORDER:
        out += struct.pack(">I", struct_addr[lang if lang in tables else ("E" if "E" in tables else uniq[0])])
    for lang in uniq:
        out += struct.pack(">III", 0, array_addr[lang], 0)
    for lang in uniq:
        out += struct.pack(">%dI" % n_str, *[str_addr[lang, k] for k in range(n_str)])
    out += blob
    out += bytes(-len(out) % 4)
    return bytes(out), ptrs


# ---------------------------------------------------------------- main menu label
LABEL_PART = 6                    # part of the story entry ("Story-Modus") in TSGM file 0
LABEL_ROW_H = 24
# (part with the source words, word to keep: "last" = after the last gap) per language
LABEL_SRC = {"G": (37, "after-"), "F": (33, "first"), "S": (41, "first"), "I": (45, "first")}
LABEL_EN = (29, "last")           # "Audio Setting" -> "Setting" + "s" of "Records" (part 24)


def _words(img):
    """[(x0, x1)] of the ink runs; words of the outlined label font are split by (at least) one
    fully transparent column, letters of a word always touch"""
    import numpy as np
    cols = (np.array(img.split()[3]) > 20).any(0)
    runs, x, w = [], 0, len(cols)
    while x < w:
        if cols[x]:
            s = x
            while x < w and cols[x]:
                x += 1
            runs.append((s, x))
        else:
            x += 1
    return runs


def _hyphen_split(img):
    """x behind the hyphen of e.g. "Audio-Einstellungen": the first block of >= 3 columns whose ink
    spans only a few rows (the letters span the whole height)"""
    import numpy as np
    a = np.array(img.split()[3]) > 20
    ext = []
    for x in range(a.shape[1]):
        ys = np.nonzero(a[:, x])[0]
        ext.append(ys[-1] - ys[0] if len(ys) else -1)
    run = 0
    for x, e in enumerate(ext):
        if 0 <= e <= 7 and x > 20:
            run += 1
        else:
            if run >= 3:
                return x
            run = 0
    return None


def label_image(lang, scene, tex):
    """RGBA 256 x 32 image with the word "Einstellungen" (or the language's word) in the game's label font"""
    from PIL import Image
    import menu_variant as mv
    cache = {}

    def part(i):
        t, (u, v, w, h) = mv.part_entry(scene, i)
        if t not in cache:
            cache[t] = mv.texture_image(tex, t)
        im = cache[t]
        W, H = im.size
        return im.crop((round(u * W), round(v * H), round((u + w) * W), round((v + h) * H)))

    out = Image.new("RGBA", (256, 32), (0, 0, 0, 0))
    src, mode = LABEL_SRC.get(lang, LABEL_EN)
    im = part(src)
    if mode == "after-":
        x0 = _hyphen_split(im) or 0
        runs = _words(im.crop((x0, 0, im.width, im.height)))
        word = im.crop((x0 + runs[0][0], 0, x0 + runs[-1][1] + 1, im.height))
        import numpy as np
        a = np.array(word.split()[3]) > 20
        k = 0
        while k < a.shape[1] and (lambda ys: len(ys) == 0 or ys[-1] - ys[0] < 13)(np.nonzero(a[:, k])[0]):
            k += 1
        word = word.crop((max(0, k - 2), 0, word.width, word.height))     # rest of the hyphen
    else:
        runs = _words(im)
        r = runs[0] if mode == "first" else runs[-1]
        word = im.crop((max(0, r[0] - 1), 0, r[1] + 1, im.height))
    out.alpha_composite(word, (2, 0))
    if lang == "E":                                  # + "s" (last letter of "Records")
        rec = part(24)
        r = _words(rec)[-1]
        s_img = rec.crop((max(r[0], r[1] - 12), 0, r[1] + 1, rec.height))
        out.alpha_composite(s_img, (2 + word.width - 2, 0))
    return out


def set_part(scene, n, tex, rect):
    po = struct.unpack_from(">I", scene, 0x0C)[0]
    out = bytearray(scene)
    struct.pack_into(">I4f", out, po + 8 + 20 * n, tex, *rect)
    return bytes(out)


def patch_main_menu(lang, files):
    """TSGM group 0x9C50 file list (modified in place): story label -> settings label.
    Returns the label image."""
    import gno
    import menu_variant as mv
    scene, tex = files[0], files[1]
    img = label_image(lang, scene, tex)
    tex, ti = mv.append_texture(tex, "x_einstellungen", gno.gvr(0x05, 256, 32, mv.encode_rgb5a3(img), 1))
    files[1] = tex
    files[0] = set_part(scene, LABEL_PART, ti, (0.0, 0.0, 196 / 256, LABEL_ROW_H / 32))
    return img


if __name__ == "__main__":
    src = os.path.join(os.path.dirname(__file__), "..", "extracted_us", "files")
    data, ptrs = build_tables(src, LANG_ORDER, 0x80233E40)
    print(len(data), "bytes")
