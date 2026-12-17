"""Provenance of foreign triangles in own mesh files (BOOST package 2 "Bauanleitung statt Spieldateien",
step 1, 2026-12-05).

Some build scripts copy triangles of a library level (game data: Babylon Garden's storm sphere, Egg
Factory pieces, the Sand Ruins colosseum, the SA2B Eggman statue, the SADX Master Emerald shrine) into
their own .npz files. To share a track without game data, these triangles must be rebuilt from the
receiver's own library. So every foreign triangle carries in the .npz:

    herkunft_platz  (n,) int32   placement number, -1 = own triangle
    herkunft_index  (n,) int32   triangle index in the source level (level.bin order)
    herkunft_json   0-d string   {"version": 1, "plaetze": [{"quelle", "matrix" 3x4, "uv", "farbe",
                                  "fehler"}], "quellen": {level: sha1 of level.bin}}
    herkunft_rest   (f,3,3) float64  stored minus rebuilt position of each foreign triangle (rounding
                                  rest of the fitted matrix, at most MAX_FEHLER - no game data), so the
                                  rebuild is bit-identical

A placement is one copy with one affine transform (e.g. one statue). The matrix is FITTED here from
the source and the stored vertices (no transform bookkeeping at the call sites) and checked:
"fehler" = largest vertex deviation. uv: "quelle" (source uv, shifted by whole tiles like Mesh.tri
does) or "eigen"; farbe: "quelle", a factor list [r, g, b, a] (col = (src * f) as uint8) or "eigen".
Own data (matrix, indices, own colours) may be published, the source triangles never.

    python tools/herkunft.py [strecke ...]     check all .npz files: own / foreign / rebuildable
"""
import hashlib
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402

VERSION = 1
MAX_FEHLER = 0.05          # largest allowed vertex deviation of a rebuilt triangle (npz units)
_SHA = {}


def level_sha1(quelle):
    if quelle not in _SHA:
        h = hashlib.sha1()
        with open(os.path.join(bk.LIB, quelle, "level.bin"), "rb") as f:
            for blk in iter(lambda: f.read(1 << 20), b""):
                h.update(blk)
        _SHA[quelle] = h.hexdigest()
    return _SHA[quelle]


def _uv_norm(U):
    """Mesh.tri: uv shifted per triangle by whole tiles so the smallest value lies in [0, 1)"""
    U = np.asarray(U, float)
    return U - np.floor(U.min(1, keepdims=True))


def pack(src, pos, uv, col):
    """src: per triangle None or (quelle, index, platz[, farbfaktor]); pos/uv/col as saved
    -> extra arrays for np.savez"""
    n = len(src)
    hp = np.full(n, -1, np.int32)
    hi = np.full(n, -1, np.int32)
    keys, plaetze, quellen = {}, [], {}
    for t, s in enumerate(src):
        if s is None:
            continue
        k = (s[0], s[2])
        if k not in keys:
            keys[k] = len(plaetze)
            plaetze.append({"quelle": s[0], "_tris": [], "_cf": s[3] if len(s) > 3 else None})
        hp[t] = keys[k]
        hi[t] = int(s[1])
        plaetze[keys[k]]["_tris"].append(t)
    for p in plaetze:
        L = bk.load_level(p["quelle"])
        quellen[p["quelle"]] = level_sha1(p["quelle"])
        tris = np.array(p.pop("_tris"))
        cf = p.pop("_cf")
        idx = hi[tris]
        X = L["pos"][idx].reshape(-1, 3).astype(float)
        Y = pos[tris].reshape(-1, 3).astype(float)
        A = np.hstack([X, np.ones((len(X), 1))])
        M = np.linalg.lstsq(A, Y, rcond=None)[0].T                   # (3, 4)
        err = float(np.abs(A @ M.T - Y).max()) if len(X) else 0.0
        p["matrix"] = [[float(v) for v in row] for row in M]
        p["fehler"] = round(err, 5)
        su = L["uv"][idx]
        p["uv"] = "quelle" if np.allclose(_uv_norm(su), uv[tris], atol=1e-5) else (
            "quelle_roh" if np.allclose(su, uv[tris], atol=1e-5) else "eigen")
        sc = L["col"][idx]
        if np.array_equal(sc, col[tris]):
            p["farbe"] = "quelle"
        elif cf is not None and np.array_equal((sc.astype(np.float32) * np.array(cf, np.float32)).astype(np.uint8), col[tris]):
            p["farbe"] = [float(v) for v in cf]
        else:
            p["farbe"] = "eigen"
        p["dreiecke"] = int(len(tris))
    info = {"version": VERSION, "plaetze": plaetze, "quellen": quellen}
    out = {"herkunft_platz": hp, "herkunft_index": hi, "herkunft_json": np.array(json.dumps(info))}
    out["herkunft_rest"] = rest(dict(out, pos=pos, uv=uv, col=col), info)
    return out


def rest(d, info=None):
    """stored minus rebuilt positions of the foreign triangles (float64: the difference of two float32
    values is exact there, so (rebuilt + rest) cast to float32 gives the stored bits back)"""
    d = {k: v for k, v in d.items() if k != "herkunft_rest"}
    m, pos, _, _ = rebuild(d, info)
    r = np.asarray(d["pos"][m], np.float64) - pos.astype(np.float64)
    if not np.array_equal((pos.astype(np.float64) + r).astype(np.float32), d["pos"][m]):
        raise ValueError("Rest nicht exakt darstellbar")
    if m.any() and float(np.abs(r).max()) > MAX_FEHLER:
        raise ValueError(f"Rest {float(np.abs(r).max()):.4f} größer als {MAX_FEHLER}")
    return r


def info_of(d):
    return json.loads(str(d["herkunft_json"])) if "herkunft_json" in d else None


def rebuild(d, info=None):
    """-> pos, uv, col of the foreign triangles (mask herkunft_platz >= 0) rebuilt from the library;
    colours / uv marked "eigen" are taken from d"""
    info = info or info_of(d)
    hp, hi = d["herkunft_platz"], d["herkunft_index"]
    m = hp >= 0
    pos = np.zeros((int(m.sum()), 3, 3), np.float32)
    uv = np.array(d["uv"][m], np.float32) if "uv" in d else np.zeros((int(m.sum()), 3, 2), np.float32)
    col = np.array(d["col"][m], np.uint8) if "col" in d else np.zeros((int(m.sum()), 3, 4), np.uint8)
    sel = np.nonzero(m)[0]
    for k, p in enumerate(info["plaetze"]):
        w = hp[sel] == k
        if not w.any():
            continue
        L = bk.load_level(p["quelle"])
        idx = hi[sel][w]
        M = np.array(p["matrix"], float)
        X = L["pos"][idx].reshape(-1, 3).astype(float)
        pos[w] = (X @ M[:, :3].T + M[:, 3]).reshape(-1, 3, 3).astype(np.float32)
        if p["uv"] == "quelle":
            uv[w] = _uv_norm(L["uv"][idx]).astype(np.float32)
        elif p["uv"] == "quelle_roh":
            uv[w] = L["uv"][idx]
        if p["farbe"] == "quelle":
            col[w] = L["col"][idx]
        elif isinstance(p["farbe"], list):
            col[w] = (L["col"][idx].astype(np.float32) * np.array(p["farbe"], np.float32)).astype(np.uint8)
    if "herkunft_rest" in d and len(d["herkunft_rest"]) == len(pos):
        pos = (pos.astype(np.float64) + d["herkunft_rest"]).astype(np.float32)
    return m, pos, uv, col


def check_file(path):
    d = dict(np.load(path))
    n = len(d["pos"])
    info = info_of(d)
    if info is None:
        return {"datei": path, "dreiecke": n, "fremd": 0, "herkunft": False}
    m, pos, uv, col = rebuild(d, info)
    dp = float(np.abs(pos - d["pos"][m]).max()) if m.any() else 0.0
    return {"datei": path, "dreiecke": n, "fremd": int(m.sum()), "herkunft": True, "abweichung_pos": round(dp, 5),
            "uv_gleich": bool(np.allclose(uv, d["uv"][m], atol=1e-5)) if m.any() else True,
            "farbe_gleich": bool(np.array_equal(col, d["col"][m])) if m.any() else True,
            "quellen": info["quellen"],
            "plaetze": [{k: v for k, v in p.items() if k != "matrix"} for p in info["plaetze"]]}


def main(tracks):
    tracks = tracks or sorted(t for t in os.listdir(bk.LIB) if t.endswith("_bau"))
    for t in tracks:
        for f in sorted(os.listdir(os.path.join(bk.LIB, t))):
            if not f.endswith(".npz"):
                continue
            r = check_file(os.path.join(bk.LIB, t, f))
            if not r["herkunft"]:
                print(f"{t}/{f}: {r['dreiecke']} Dreiecke, keine Herkunftsangaben (alles eigen?)")
                continue
            ok = r["abweichung_pos"] <= MAX_FEHLER and r["uv_gleich"] and r["farbe_gleich"]
            print(f"{t}/{f}: {r['dreiecke']} Dreiecke, davon {r['fremd']} fremd aus {sorted(r['quellen'])} - "
                  f"{'wiederherstellbar' if ok else 'NICHT wiederherstellbar'} (Abweichung {r['abweichung_pos']}, "
                  f"uv {'ok' if r['uv_gleich'] else 'abweichend'}, Farbe {'ok' if r['farbe_gleich'] else 'abweichend'}), "
                  f"{len(r['plaetze'])} Platzierungen")


if __name__ == "__main__":
    main(sys.argv[1:])
