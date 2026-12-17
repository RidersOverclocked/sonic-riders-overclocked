"""Course minimaps for the third tracks (user 2026-12-03).

For every third-track slot (strecken/zielplaetze.json, variant 3 of region r = stage r):
  * map image 128 x 256 in the style of the originals (grey road, white edge, cyan start line),
    drawn from route.json (course line + road widths), 16-colour palette of St01_Map
  * name image 256 x 64 ("Metal City" style lettering, palette of St01_Name_E)
  * files work/us/minimap/<r>XTE and <r>XTJ = copy of the original <r>TE with both textures
    replaced (same GVR headers and sizes)
  * the stage's map table entry (A, B, C, D) for patches_us.MAP_TABLE:
    texel = ((A - x) * 128 / B, (C - z) * 256 / D), x/z in Riders units, D = 2 B
Also returns HD versions (8x) for Dolphin (hd_texturen writes them).

    python tools/minimap.py      -> writes the files + work/us/minimap/vorschau.png
"""
import json
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

sys.path.insert(0, os.path.dirname(__file__))
import dolphin_tex as dtx  # noqa: E402
import riders  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "strecken")
OUT = os.path.join(ROOT, "work", "us", "minimap")
SRC = os.path.join(ROOT, "extracted_us", "files")
MW, MH = 128, 256
FILL, EDGE, START = (68, 68, 68, 145), (255, 255, 255, 255), (8, 255, 246, 255)


def rgb5a3(v):
    if v & 0x8000:
        return ((v >> 10 & 31) * 255 // 31, (v >> 5 & 31) * 255 // 31, (v & 31) * 255 // 31, 255)
    return ((v >> 8 & 15) * 17, (v >> 4 & 15) * 17, (v & 15) * 17, (v >> 12 & 7) * 255 // 7)


def gvr_positions(arch):
    """texture archive -> [(name, offset of GVRT, fmt, w, h)]"""
    out, p = [], arch.find(b"GVRT")
    names = [n for n in arch[:0x40].split(b"\0") if n.startswith(b"St")]
    while p >= 0:
        fmt, (w, h) = arch[p + 0x0B], struct.unpack_from(">HH", arch, p + 0x0C)
        # name by size: the header splits "St01_Map" off unreliably (bytes before it are not
        # zero-separated) -> 128x256 is the map, 256x64 the stage name
        out.append(("_Map" if (w, h) == (128, 256) else "_Name" if (w, h) == (256, 64)
                    else names[len(out)].decode() if len(out) < len(names) else "", p, fmt, w, h))
        p = arch.find(b"GVRT", p + 4)
    return out


def encode_c4(img, pal):
    """RGBA image -> C4 texels (8x8 tiles) with the nearest palette colour (RGBA distance)"""
    a = np.asarray(img.convert("RGBA"), np.float32)
    P = np.array([rgb5a3(v) for v in pal], np.float32)
    d = ((a[:, :, None, :] - P[None, None]) ** 2 * [1, 1, 1, 2]).sum(-1)
    # fully transparent pixels -> the transparent entry
    idx = d.argmin(-1)
    idx[a[..., 3] < 16] = int(np.argmin(P[:, 3]))
    h, w = idx.shape
    out = bytearray()
    for by in range(0, h, 8):
        for bx in range(0, w, 8):
            for y in range(by, by + 8):
                row = idx[y, bx:bx + 8]
                for x in range(0, 8, 2):
                    out.append((int(row[x]) << 4) | int(row[x + 1]))
    return bytes(out)


def course(track):
    r = json.load(open(os.path.join(LIB, track, "route.json")))
    sc = r.get("scale", 1) or 1
    P = np.array([q["p"] for q in r["points"]], float) / sc
    WL = np.array([q.get("wl", 30) for q in r["points"]], float) / sc
    WR = np.array([q.get("wr", 30) for q in r["points"]], float) / sc
    return P[:, [0, 2]], WL, WR, not r.get("abschnitte")


def table_entry(xz):
    xmin, zmin = xz.min(0)
    xmax, zmax = xz.max(0)
    B = max(xmax - xmin, (zmax - zmin) / 2) * 1.12 + 40
    D = 2 * B
    return (float((xmin + xmax) / 2 + B / 2), float(B), float((zmin + zmax) / 2 + D / 2), float(D))


def draw_map(track, entry, scale=1):
    """map image (128 x 256) * scale, RGBA"""
    A, B, C, D = entry
    xz, WL, WR, closed = course(track)
    ss = 4 * scale
    W, H = MW * ss, MH * ss

    def px(p):
        return ((A - p[..., 0]) * MW / B * ss, (C - p[..., 1]) * MH / D * ss)
    F = np.roll(xz, -1, 0) - np.roll(xz, 1, 0) if closed else np.gradient(xz, axis=0)
    F /= np.linalg.norm(F, axis=1, keepdims=True) + 1e-9
    S = np.stack([-F[:, 1], F[:, 0]], 1)
    wmin = 3.5 * B / MW                                # at least 7 texels wide, like the originals
    WL, WR = np.maximum(WL, wmin), np.maximum(WR, wmin)
    left, right = xz + S * WL[:, None], xz - S * WR[:, None]
    road = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(road)
    n = len(xz)
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        quad = np.array([left[i], left[j], right[j], right[i]])
        X, Y = px(quad)
        d.polygon(list(zip(X, Y)), fill=255)
    rm = np.asarray(road) > 0
    edge = np.asarray(road.filter(ImageFilter.MaxFilter(2 * (ss // 2) + 1))) > 0
    edge &= ~np.asarray(road.filter(ImageFilter.MinFilter(2 * (ss // 2) + 1))).astype(bool) | ~rm
    img = np.zeros((H, W, 4), np.float32)
    img[rm] = FILL
    img[edge] = EDGE
    out = Image.fromarray(img.astype(np.uint8), "RGBA")
    dd = ImageDraw.Draw(out)                              # start line across the road at point 0
    X, Y = px(np.array([left[0], right[0]]))
    dd.line(list(zip(X, Y)), fill=START, width=int(3 * ss))
    return out.resize((MW * scale, MH * scale), Image.LANCZOS)


def draw_name(text, scale=1):
    """lettering like the original stage names: heavy italic, white-blue gradient, blue outline"""
    W, H = 256 * scale, 64 * scale
    size = 44 * scale
    while True:
        font = ImageFont.truetype("C:/Windows/Fonts/seguibli.ttf", size)
        bb = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=font, stroke_width=3 * scale)
        if bb[2] - bb[0] <= W - 8 * scale or size <= 18 * scale:
            break
        size -= scale
    mask = Image.new("L", (W, H), 0)
    x = (W - (bb[2] - bb[0])) // 2 - bb[0]
    y = (H - (bb[3] - bb[1])) // 2 - bb[1]
    ImageDraw.Draw(mask).text((x, y), text, font=font, fill=255)
    outline = Image.new("L", (W, H), 0)
    ImageDraw.Draw(outline).text((x, y), text, font=font, fill=255, stroke_width=3 * scale, stroke_fill=255)
    glow = outline.filter(ImageFilter.GaussianBlur(3 * scale))
    grad = np.linspace(0, 1, H)[:, None]
    body = np.zeros((H, W, 4), np.float32)
    body[..., 0] = 255 - 135 * grad
    body[..., 1] = 255 - 100 * grad
    body[..., 2] = 255
    body[..., 3] = np.asarray(mask)
    out = np.zeros((H, W, 4), np.float32)
    g = np.asarray(glow, np.float32) / 255
    out[..., :3] = [85, 136, 238]
    out[..., 3] = np.clip(g * 1.4, 0, 1) * 200
    o = np.asarray(outline, np.float32) / 255
    out[..., :3] = out[..., :3] * (1 - o[..., None]) + np.array([51, 119, 221]) * o[..., None]
    out[..., 3] = np.maximum(out[..., 3], o * 230)
    m = body[..., 3:] / 255
    out[..., :3] = out[..., :3] * (1 - m) + body[..., :3] * m
    out[..., 3] = np.maximum(out[..., 3], body[..., 3])
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


CACHE = os.path.join(OUT, "cache")


def _schluessel(track, name, r, v, raw):
    """cache key of one slot's minimap (user 2026-12-13: "Für die Minimaps brauchen wir so einen Zwischenspeicher, da
    ich an den Streckenverläufen nie etwas ändere, nur an den Begrenzungen und den Objekten."): course line, road
    widths, scale, sections, name, slot, the original TE file and this module's code - objects and edge points
    do not change the map"""
    import hashlib
    rt = json.load(open(os.path.join(LIB, track, "route.json")))
    d = {"slot": [r, v], "name": name, "scale": rt.get("scale", 1), "abschnitte": rt.get("abschnitte"),
         "p": [q["p"] for q in rt["points"]], "wl": [q.get("wl", 30) for q in rt["points"]],
         "wr": [q.get("wr", 30) for q in rt["points"]]}
    h = hashlib.sha1(json.dumps(d, sort_keys=True).encode())
    h.update(hashlib.sha1(raw).digest())
    h.update(open(os.path.abspath(__file__), "rb").read())
    return h.hexdigest()


def build(hd=True):
    """hd=False: no 8x images for Dolphin (build_overclocked without --hd). Unchanged slots come from
    work/us/minimap/cache/ (archive, table entry, images, HD images once drawn)."""
    import zielplaetze
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    files, table, hd_out, sheet = {}, {}, [], []
    neu = alt = 0
    import fortschritt                                       # laptop test 13.12.: 8x HD maps take ~100 s per slot
    _alle = [(r, v, t, n) for r, v, t, n in sorted(zielplaetze.slots())
             if 3 <= v <= zielplaetze.GAME_MAX_SETS and os.path.exists(os.path.join(LIB, t, "route.json"))]
    _z = fortschritt.Zaehler("Minikarten", len(_alle), "Plätze", alle=0.0 if hd else 3.0, einruecken="  ")
    for _i, (r, v, track, name) in enumerate(_alle):
        _z.weiter(auf=_i, zusatz="jetzt %d-%d %s" % (r, v, name))
        arc = zielplaetze.archive_name(r, v)                 # "1X", "1Y", "1Z"
        idx = r + 8 * (v - 3)                                # slot index of patches_us.MAP_TABLE
        raw = open(os.path.join(SRC, "%dTE" % r), "rb").read()
        key = _schluessel(track, name, r, v, raw)
        cj = os.path.join(CACHE, arc + ".json")
        cb = lambda n: os.path.join(CACHE, "%s_%s" % (arc, n))
        info = json.load(open(cj)) if os.path.exists(cj) else {}
        if info.get("key") == key and all(os.path.exists(cb(n)) for n in ("T.bin", "map.png", "name.png", "karte.png")):
            out = open(cb("T.bin"), "rb").read()
            entry = tuple(info["entry"])
            mp, nm = Image.open(cb("map.png")).convert("RGBA"), Image.open(cb("name.png")).convert("RGBA")
            if hd:
                for k, (dn, art) in enumerate(info["hd_namen"]):
                    f = cb("hd%d.png" % k)
                    if not os.path.exists(f):
                        (draw_map(track, entry, 8) if art == "map" else draw_name(name, 8)).save(f)
                    hd_out.append((dn, Image.open(f)))
            for lang in "EJ":
                p = os.path.join(OUT, "%sT%s" % (arc, lang))
                if not os.path.exists(p) or open(p, "rb").read() != out:
                    open(p, "wb").write(out)
                files["%sT%s" % (arc, lang)] = os.path.relpath(p, ROOT).replace("\\", "/")
            kp = os.path.join(OUT, "karte_%d.png" % r if v == 3 else "karte_%d_%d.png" % (r, v))
            if not os.path.exists(kp):
                Image.open(cb("karte.png")).save(kp)
            table[idx] = entry
            sheet.append((name, mp, nm))
            alt += 1
            continue
        for f in os.listdir(CACHE):                       # old HD images of this slot
            if f.startswith(arc + "_hd"):
                os.remove(os.path.join(CACHE, f))
        neu += 1
        xz = course(track)[0]
        entry = table_entry(xz)
        mp, nm = draw_map(track, entry), draw_name(name)
        data = bytearray(riders.decompress(raw) if riders.is_compressed(raw) else raw)
        groups = riders.read_archive(bytes(data))
        arch = bytearray(groups[0]["files"][0])
        hd_namen = []
        for tname, p, fmt, w, h in gvr_positions(bytes(arch)):
            if fmt != 8:
                raise ValueError("%dTE: unexpected texture format %d" % (r, fmt))
            pal = list(struct.unpack_from(">16H", arch, p + 0x10))
            img = mp if tname.endswith("_Map") else nm
            texels = encode_c4(img.resize((w, h), Image.LANCZOS), pal)
            arch[p + 0x30:p + 0x30 + len(texels)] = texels
            hd_namen.append((dtx.name(8, w, h, bytes(arch[p + 0x30:]), bytes(arch[p + 0x10:p + 0x30]), False),
                             "map" if tname.endswith("_Map") else "name"))
        if hd:
            for k, (dn, art) in enumerate(hd_namen):
                im = draw_map(track, entry, 8) if art == "map" else draw_name(name, 8)
                im.save(cb("hd%d.png" % k))
                hd_out.append((dn, im))
        groups[0]["files"][0] = bytes(arch)
        out = riders.write_archive(groups)
        if riders.is_compressed(raw):
            out = riders.compress(out)
        for lang in "EJ":
            p = os.path.join(OUT, "%sT%s" % (arc, lang))
            open(p, "wb").write(out)
            files["%sT%s" % (arc, lang)] = os.path.relpath(p, ROOT).replace("\\", "/")
        table[idx] = entry
        sheet.append((name, mp, nm))
        big = Image.new("RGBA", (MW * 2, MH * 2), (40, 40, 48, 255))       # per-slot preview for BOOST
        big.alpha_composite(draw_map(track, entry, 2))
        big.save(os.path.join(OUT, "karte_%d.png" % r if v == 3 else "karte_%d_%d.png" % (r, v)))
        print("Minikarte %d-%d %-16s A %.0f B %.0f C %.0f D %.0f" % (r, v, name, *entry))
        open(cb("T.bin"), "wb").write(out)
        mp.save(cb("map.png"))
        nm.save(cb("name.png"))
        big.save(cb("karte.png"))
        json.dump({"key": key, "entry": list(entry), "hd_namen": hd_namen}, open(cj, "w"))
    if sheet:
        prev = Image.new("RGBA", (len(sheet) * 140, 340), (60, 60, 60, 255))
        for i, (n, mp, nm) in enumerate(sheet):
            prev.alpha_composite(mp, (i * 140 + 6, 4))
            prev.alpha_composite(nm.resize((128, 32)), (i * 140 + 6, 270))
        prev.save(os.path.join(OUT, "vorschau.png"))
    json.dump({str(k): v for k, v in table.items()}, open(os.path.join(OUT, "tabelle.json"), "w"), indent=1)
    _z.fertig()
    print("Minikarten: %d neu gezeichnet, %d aus dem Zwischenspeicher%s" % (neu, alt, "" if hd else " (ohne HD)"))
    return files, table, hd_out


if __name__ == "__main__":
    build(hd="--hd" in sys.argv)
