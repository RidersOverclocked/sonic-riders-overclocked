"""Bring imported places down to GameCube size (BOOST library).

Big levels from Wii / 3DS / Wii U games (Mario Kart 8: 120 000+ triangles, 1024 px textures) are far above
what a Sonic Riders course can show (about 50 000 triangles, textures up to 256 px). This tool writes a
reduced copy "<level>_gc" next to the original; the original stays untouched.

Triangles: vertex clustering with distance tiers. Every vertex gets a grid cell size that grows with its
distance to the course line (driving line from kurse/*.json of the same group, otherwise the level centre):
fine near the track, coarse in the far landscape. Vertices of one cell are merged to their mean position;
triangles that collapse are dropped. The base grid is searched until the triangle budget is met. Shared
vertices always fall into the same cell, so no cracks open between parts or materials. UV and colours stay
per corner.

Collision levels ("..._kollision") are reduced the same way (own budget), attributes are kept.

Textures: scaled down to at most --tex pixels (longest side).

    python tools/verkleinern.py <spiel-key> [--ziel 50000] [--kollision 12000] [--tex 256] [--nur text]
"""
import argparse
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_level  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")


# ------------------------------------------------------------------ reading
def level_lesen(path):
    m = json.load(open(os.path.join(path, "level.json")))
    n = m["triangles"]
    b = open(os.path.join(path, "level.bin"), "rb").read()
    P = np.frombuffer(b, np.float32, n * 9).reshape(n, 3, 3).astype(np.float64)
    C = np.frombuffer(b, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(b, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(b, np.uint8, n, n * 72)
    M = np.frombuffer(b, np.uint16, n, n * 74)
    return m, P, UV, C, L, M


# ------------------------------------------------------------------ reduction
def _abstand(V, anker):
    """distance of every vertex to the nearest anchor point"""
    if anker is None or not len(anker):
        return np.zeros(len(V))
    d = np.full(len(V), np.inf)
    for i in range(0, len(anker), 64):
        a = anker[i:i + 64]
        d = np.minimum(d, np.sqrt(((V[:, None, :] - a[None]) ** 2).sum(-1)).min(1))
    return d


def _clustern(V, stufe, g):
    """vertices -> cluster id (per distance tier its own grid g * 2^tier)"""
    zelle = g * (2.0 ** stufe)
    q = np.floor(V / zelle[:, None]).astype(np.int64)
    key = np.concatenate([stufe[:, None].astype(np.int64), q], 1)
    _u, inv = np.unique(key, axis=0, return_inverse=True)
    return inv.reshape(-1)


def reduzieren(P, ziel, anker=None, extra=None, max_stufe=5):
    """P [n,3,3] -> (P_neu, auswahl) with at most `ziel` triangles. `extra` [n] (material / attribute) keeps
    triangles of different kinds apart when removing duplicates."""
    n = len(P)
    if n <= ziel:
        return P, np.arange(n)
    V, inv0 = np.unique(P.reshape(-1, 3).round(4), axis=0, return_inverse=True)
    inv0 = inv0.reshape(-1)
    lo, hi = V.min(0), V.max(0)
    ext = float(np.max(hi - lo)) or 1.0
    d = _abstand(V, anker)
    R = ext * 0.04 if anker is not None and len(anker) else ext * 0.08
    stufe = np.clip(np.floor(np.log2(1.0 + d / R)), 0, max_stufe)
    ex = np.zeros(n, np.int64) if extra is None else np.asarray(extra, np.int64)

    def versuch(g):
        cid = _clustern(V, stufe, g)
        t = cid[inv0].reshape(n, 3)
        ok = (t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])
        s = np.sort(t, 1)
        key = np.concatenate([s, ex[:, None]], 1)
        idx = np.nonzero(ok)[0]
        _u, first = np.unique(key[idx], axis=0, return_index=True)
        return cid, t, np.sort(idx[first])

    a, b = ext * 1e-5, ext * 0.2
    beste = None
    for _ in range(18):                                     # search the base grid (log scale)
        g = (a * b) ** 0.5
        cid, t, sel = versuch(g)
        if len(sel) > ziel:
            a = g
        else:
            b, beste = g, (cid, t, sel)
    if beste is None:
        beste = versuch(b)
    cid, t, sel = beste
    k = cid.max() + 1
    mittel = np.zeros((k, 3))
    np.add.at(mittel, cid, V)
    mittel /= np.bincount(cid, minlength=k)[:, None]
    return mittel[t[sel]], sel


# ------------------------------------------------------------------ levels
def _anker(key, gruppe):
    """driving line points of the course data of this group"""
    pts = []
    for f in glob.glob(os.path.join(LIB, "_" + key, "kurse", "*.json")):
        try:
            k = json.load(open(f))
        except (OSError, ValueError):
            continue
        if gruppe and (k.get("verbund") or k.get("gruppe")) != gruppe:
            continue
        for feld in ("fahrlinie", "checkpoints_pfad", "items"):
            for p in k.get(feld) or []:
                if isinstance(p, dict) and len(p.get("pos") or []) == 3:
                    pts.append(p["pos"])
    return np.array(pts, np.float64) if pts else None


def _bild_klein(pfad, tex):
    im = Image.open(pfad)
    if max(im.size) > tex:
        f = tex / max(im.size)
        im = im.resize((max(1, round(im.size[0] * f)), max(1, round(im.size[1] * f))), Image.LANCZOS)
    return im


def level_verkleinern(key, lv, ziel, tex, gruppe=None, melde=print):
    src = os.path.join(LIB, "_" + key, lv)
    m, P, UV, C, L, M = level_lesen(src)
    anker = _anker(key, gruppe)
    P2, sel = reduzieren(P, ziel, anker, extra=M)
    mats = [x["texture"] for x in m["materials"]]
    teile = []
    for mi in np.unique(M[sel]):
        w = M[sel] == mi
        teile.append((mats[mi], 0, P2[w], UV[sel][w], C[sel][w]))
    bilder = []
    for x in m["materials"]:
        if x.get("file") and os.path.isfile(os.path.join(src, x["file"])):
            bilder.append((x["texture"], _bild_klein(os.path.join(src, x["file"]), tex)))
    meta = export_level.write_level_np(teile, m.get("layers", ["visible"]), src + "_gc", bilder,
                                       m.get("source", "") + " (GC-Maß)", m.get("units", key))
    melde("  %s: %d -> %d Dreiecke%s" % (lv, len(P), meta["triangles"], "" if anker is not None else " (ohne Fahrlinie)"))
    return meta


def kollision_verkleinern(key, lv, ziel, gruppe=None, melde=print):
    """collision levels are written by gc_nintendo.kol_schreiben (same level layout, attribute in the layer
    byte); reduced copy keeps the attribute per triangle"""
    src = os.path.join(LIB, "_" + key, lv)
    m, P, UV, C, L, M = level_lesen(src)
    anker = _anker(key, gruppe)
    P2, sel = reduzieren(P, ziel, anker, extra=L.astype(np.int64) * 65536 + M)
    import shutil
    dst = src + "_gc"
    os.makedirs(dst, exist_ok=True)
    n = len(sel)
    with open(os.path.join(dst, "level.bin"), "wb") as f:
        f.write(P2.astype("<f4").tobytes())
        f.write(np.ascontiguousarray(C[sel]).tobytes())
        f.write(np.ascontiguousarray(UV[sel]).astype("<f4").tobytes())
        f.write(np.ascontiguousarray(L[sel]).tobytes())
        f.write(np.zeros(n, np.uint8).tobytes())
        f.write(np.ascontiguousarray(M[sel]).astype("<u2").tobytes())
    m2 = dict(m, triangles=n, vertices=n * 3, source=m.get("source", "") + " (GC-Maß)")
    if "ranges" in m2:
        counts = np.bincount(M[sel], minlength=len(m.get("materials", [])) or 1)
        m2["ranges"], s = [], 0
        for c in counts:
            m2["ranges"].append([s, int(c)])
            s += int(c)
    flat = P2.reshape(-1, 3)
    m2["bbox"] = [float(v) for v in flat.min(0)] + [float(v) for v in flat.max(0)]
    json.dump(m2, open(os.path.join(dst, "level.json"), "w"), indent=1)
    for extra in os.listdir(src):
        if extra not in ("level.bin", "level.json") and not os.path.exists(os.path.join(dst, extra)):
            q = os.path.join(src, extra)
            (shutil.copytree if os.path.isdir(q) else shutil.copy2)(q, os.path.join(dst, extra))
    melde("  %s: %d -> %d Dreiecke" % (lv, len(P), n))
    return m2


def spiel_verkleinern(key, ziel=50000, kol_ziel=12000, tex=256, nur=None, melde=print):
    base = os.path.join(LIB, "_" + key)
    ip = os.path.join(base, "index.json")
    index = json.load(open(ip))
    neu = {}
    for lv, e in list(index.items()):
        if lv.endswith("_gc") or (nur and nur.lower() not in lv.lower()):
            continue
        if e.get("ort") and e.get("triangles", 0) > ziel:
            v = e.get("verbund") or e.get("gruppe")
            meta = level_verkleinern(key, lv, ziel, tex, v, melde)
            neu[lv + "_gc"] = {"id": lv + "_gc", "triangles": meta["triangles"], "gruppe": e.get("gruppe"),
                               "verbund": v, "ort": True, "gc_von": lv}
        elif lv.endswith("_kollision") and e.get("triangles", 0) > kol_ziel:
            v = e.get("verbund") or e.get("gruppe")
            meta = kollision_verkleinern(key, lv, kol_ziel, v, melde)
            neu[lv + "_gc"] = {"id": lv + "_gc", "triangles": meta["triangles"], "gruppe": e.get("gruppe"),
                               "verbund": v, "haupt": e.get("haupt", False), "gc_von": lv}
    index.update(neu)
    json.dump(index, open(ip, "w"), indent=1)
    melde("%d Ebenen verkleinert" % len(neu))
    return neu


def main():
    ap = argparse.ArgumentParser(description="Importierte Orte aufs GameCube-Maß verkleinern")
    ap.add_argument("key")
    ap.add_argument("--ziel", type=int, default=50000)
    ap.add_argument("--kollision", type=int, default=12000)
    ap.add_argument("--tex", type=int, default=256)
    ap.add_argument("--nur")
    a = ap.parse_args()
    spiel_verkleinern(a.key, a.ziel, a.kollision, a.tex, a.nur)


if __name__ == "__main__":
    main()
