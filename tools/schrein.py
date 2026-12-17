"""Master Emerald shrine from Sonic Adventure (user 2026-12-03, SEGA Legends: "Könnten wir am Ziel den
Schrein des Master Emeralds aus Sonic Adventure platzieren?").

The altar of the Past (SADX GC, library level _sadx/Adv03_1, centred on the origin): round platform
with water basins, a ring of pillars, the domed top with the pedestal. Cut out as a cylinder (r 352,
without the cliffs and grass around it), plus our own Master Emerald (a green gem, own texture) on
the pedestal - in the game the emerald is an object, not level geometry.

    piece(track_dir, track) -> baukasten piece dict (kind "raw"), texture names (no collision)
Local units = SADX units, outer ring floor at y 0, the stairs point to +z.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402

SRC = "_sadx/Adv03_1"
RADIUS, Y_MIN = 352.0, -60.0
PEDESTAL_Y = 87.0
EMERALD = "master_emerald_eigen"


def _emerald_png(path):
    """own texture: green facets with a light streak"""
    im = Image.new("RGB", (64, 64))
    d = ImageDraw.Draw(im)
    for y in range(64):
        g = int(150 + 90 * (1 - abs(y - 20) / 44))
        d.line([(0, y), (63, y)], fill=(30, min(255, g), 70))
    d.polygon([(8, 4), (22, 4), (12, 40), (2, 40)], fill=(170, 255, 190))
    im.save(path)


def _gem(r=26.0, h_top=26.0, h_mid=20.0, h_bot=30.0, k=8):
    """Master Emerald: flat top, a facet ring, pointed bottom (local y 0 = tip)"""
    tris = []
    ring_lo = [(r * 0.85 * math.cos(2 * math.pi * i / k), h_bot, r * 0.85 * math.sin(2 * math.pi * i / k)) for i in range(k)]
    ring_hi = [(r * math.cos(2 * math.pi * (i + 0.5) / k), h_bot + h_mid, r * math.sin(2 * math.pi * (i + 0.5) / k)) for i in range(k)]
    top = [(r * 0.55 * math.cos(2 * math.pi * i / k), h_bot + h_mid + h_top, r * 0.55 * math.sin(2 * math.pi * i / k)) for i in range(k)]
    tip, ctop = (0.0, 0.0, 0.0), (0.0, h_bot + h_mid + h_top, 0.0)
    for i in range(k):
        j = (i + 1) % k
        tris += [(tip, ring_lo[j], ring_lo[i])]
        tris += [(ring_lo[i], ring_lo[j], ring_hi[i]), (ring_lo[j], ring_hi[j], ring_hi[i])]
        tris += [(ring_hi[i], ring_hi[j], top[j]), (ring_hi[i], top[j], top[i])]
        tris += [(top[i], top[j], ctop)]
    return np.array(tris, np.float32)


def piece(track_dir, track):
    L = bk.load_level(SRC)
    C = L["pos"].mean(1)
    sel = (np.hypot(C[:, 0], C[:, 2]) < RADIUS) & (C[:, 1] > Y_MIN)
    mats = L["meta"]["materials"]
    textures, pos, uv, col, mat, src = [], [], [], [], [], []
    for mi in np.unique(L["mat"][sel]):
        m = mats[mi]
        if not m.get("file") or "kuro" in m["texture"] or "shitamizu" in m["texture"]:   # black filler / deep shaft walls under the platform
            continue
        s = sel & (L["mat"] == mi)
        textures.append({"name": "sadx_" + m["texture"], "url": SRC + "/" + m["file"]})
        pos.append(L["pos"][s])
        uv.append(L["uv"][s])
        col.append(L["col"][s])
        mat.append(np.full(int(s.sum()), len(textures) - 1, np.int32))
        src += [(SRC, int(ti), 1) for ti in np.nonzero(s)[0]]          # provenance (tools/herkunft.py)
    png = os.path.join(track_dir, EMERALD + ".png")
    _emerald_png(png)
    g = _gem() + np.array([0, PEDESTAL_Y, 0], np.float32)
    textures.append({"name": EMERALD, "url": track + "/" + EMERALD + ".png"})
    gu = np.array([[[0.2, 0.9], [0.8, 0.9], [0.5, 0.1]]] * len(g), np.float32)
    pos.append(g)
    uv.append(gu)
    col.append(np.full((len(g), 3, 4), 255, np.uint8))
    mat.append(np.full(len(g), len(textures) - 1, np.int32))
    src += [None] * len(g)
    import herkunft
    d = {"pos": np.concatenate(pos).astype(np.float32), "uv": np.concatenate(uv).astype(np.float32),
         "col": np.concatenate(col).astype(np.uint8), "mat": np.concatenate(mat)}
    d.update(herkunft.pack(src, d["pos"], d["uv"], d["col"]))
    np.savez_compressed(os.path.join(track_dir, "schrein.npz"), **d)
    pc = {"kind": "raw", "name": "Schrein des Master Emeralds (Sonic Adventure)", "file": track + "/schrein.npz",
          "textures": textures}
    return pc, [t["name"] for t in textures]
