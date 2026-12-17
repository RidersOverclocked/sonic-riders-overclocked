"""Builds strecken/bibliothek_viewer.json (catalogue for Bibliothek-Viewer.html) and one
texture map per game (strecken/_<game>/texmap.json: lower-case material texture key -> png path
relative to strecken/).

Material texture keys:
  heroes / shadow / riders: plain texture name (".gvr" suffix ignored)
  sa2b / sadx models:       "<texture archive>#<index>" (index into the archive's GVM order)
"""
import json
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import prs  # noqa: E402
import nachschlage  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
LIB = os.path.join(ROOT, "strecken")
GAMES = [("import", "Eigene Modelle (Import)"), ("heroes", "Sonic Heroes"), ("shadow", "Shadow the Hedgehog"), ("riders", "Sonic Riders"),
         ("sa2b", "Sonic Adventure 2 Battle"), ("sadx", "Sonic Adventure DX"), ("sadx_dc", "Sonic Adventure (Dreamcast)"), ("slw", "Sonic Lost World"), ("gens", "Sonic Generations"), ("shadowgens", "Shadow Generations"), ("oot", "Zelda: Ocarina of Time"), ("mm", "Zelda: Majora's Mask"),
         ("sms", "Super Mario Sunshine"), ("tww", "Zelda: The Wind Waker"), ("tp", "Zelda: Twilight Princess"),
         ("mkdd", "Mario Kart: Double Dash!!"), ("p5r", "Persona 5 Royal")]
KONSOLE = {"import": "", "heroes": "GameCube", "shadow": "GameCube", "riders": "GameCube", "sa2b": "GameCube",
           "sadx": "GameCube", "sadx_dc": "Dreamcast", "slw": "PC", "gens": "PC", "shadowgens": "PC", "oot": "N64",
           "mm": "N64", "sms": "GameCube", "tww": "GameCube", "tp": "GameCube", "mkdd": "GameCube", "p5r": "PC"}
_w = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "strecken", "weitere_spiele.json")
if os.path.exists(_w):                       # every other game read with BOOST (GameCube, Wii, 3DS, Wii U)
    for _k, _v in json.load(open(_w, encoding="utf-8")).items():
        _k = _k[1:] if _k.startswith("_") else _k
        GAMES.append((_k, _v["name"]))
        KONSOLE[_k] = (_v.get("konsole") or _v.get("plattform", "GameCube").split(",")[0]).strip()
        if _v.get("mod"):
            KONSOLE[_k + "|mod"] = True


def clean(n):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", n)


def gvm_names(b):
    if b[:4] != b"GVMH":
        return []
    flags, n = struct.unpack_from(">HH", b, 8)
    es = 2 + 28 + (2 if flags & 8 else 0) + (2 if flags & 4 else 0) + (4 if flags & 3 else 0)
    return [b[0x0C + es * i + 2:0x0C + es * i + 30].split(bytes(1))[0].decode("latin-1") for i in range(n)]


def texmap(game):
    tdir = os.path.join(LIB, "_" + game, "textures")
    m = {}
    if not os.path.isdir(tdir):
        return m
    for dp, _dn, fs in os.walk(tdir):
        for f in fs:
            if f.lower().endswith(".png"):
                rel = os.path.relpath(os.path.join(dp, f), LIB).replace("\\", "/")
                m.setdefault(f[:-4].lower(), rel)
    reihen = nachschlage.laden(game, "gvm_reihenfolge.json") if game in ("sa2b", "sadx") else None
    if reihen is not None:                    # GVM order saved at import (tools/nachschlage.py)
        for sub in os.listdir(tdir):
            for i, n in enumerate(reihen.get(sub.lower()) or []):
                p = "_%s/textures/%s/%s.png" % (game, sub, clean(n))
                if os.path.exists(os.path.join(LIB, p)):
                    m["%s#%d" % (sub.lower(), i)] = p
    elif game in ("sa2b", "sadx") and os.path.isdir(os.path.join(ROOT, "work", "iso", game, "files")):
        # "<archive>#<i>" keys: GVM order of the archive (sub folder of textures/)
        src = os.path.join(ROOT, "work", "iso", game, "files")
        for sub in os.listdir(tdir):
            if not os.path.isdir(os.path.join(tdir, sub)):
                continue
            cands = [f for f in os.listdir(src) if os.path.splitext(f)[0].lower() == sub.lower()]
            for f in cands:
                try:
                    b = open(os.path.join(src, f), "rb").read()
                    if f.lower().endswith(".prs"):
                        b = prs.prs_decompress(b)
                    names = gvm_names(b)
                except Exception:
                    continue
                for i, n in enumerate(names):
                    p = "_%s/textures/%s/%s.png" % (game, sub, clean(n))
                    if os.path.exists(os.path.join(LIB, p)):
                        m["%s#%d" % (sub.lower(), i)] = p
                break
    return m


def main():
    cat = {"games": []}
    import fortschritt
    da = [(g, t) for g, t in GAMES if os.path.isdir(os.path.join(LIB, "_" + g))]
    z = fortschritt.Zaehler("Katalog", len(da), "Spiele", alle=0)
    for g, title in da:
        gdir = os.path.join(LIB, "_" + g)
        levels = []
        ix = {}                               # import chain index: group, place, collision, reduced copy
        if os.path.exists(os.path.join(gdir, "index.json")):
            try:
                ix = json.load(open(os.path.join(gdir, "index.json")))
            except ValueError:
                ix = {}
        kurse = {}                            # group -> course data file with a driving line
        kdir = os.path.join(gdir, "kurse")
        if os.path.isdir(kdir):
            for f in sorted(os.listdir(kdir)):
                try:
                    k = json.load(open(os.path.join(kdir, f), encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                v = k.get("verbund") or k.get("gruppe")
                if k.get("fahrlinie") and v and (v not in kurse or "battle" in kurse[v].lower()):
                    if v not in kurse or "battle" not in f.lower():
                        kurse[v] = "_%s/kurse/%s" % (g, f)
        for d in sorted(os.listdir(gdir)):
            lj = os.path.join(gdir, d, "level.json")
            if os.path.exists(lj):
                meta = json.load(open(lj))
                e = {"id": d, "path": "_%s/%s" % (g, d), "triangles": meta["triangles"]}
                x = ix.get(d) or {}
                for f in ("gruppe", "verbund", "ort", "haupt", "gc_von"):
                    if x.get(f):
                        e[f] = x[f]
                if d.endswith("_kollision") or d.endswith("_kollision_gc"):
                    e["kollision"] = True
                v = x.get("verbund") or x.get("gruppe")
                if v in kurse:
                    e["kurs"] = kurse[v]
                levels.append(e)
        archives = []
        mdir = os.path.join(gdir, "models")
        if os.path.isdir(mdir):
            for f in sorted(os.listdir(mdir)):
                if f.endswith(".json") and f != "index.json":
                    try:
                        d = json.load(open(os.path.join(mdir, f), encoding="latin-1"))
                    except Exception:
                        continue
                    archives.append({"id": f[:-5], "path": "_%s/models/%s" % (g, f[:-5]),
                                     "models": [[m["name"], m["count"]] for m in d["models"]]})
        tm = texmap(g)
        json.dump(tm, open(os.path.join(gdir, "texmap.json"), "w"))
        cat["games"].append({"id": g, "title": title, "levels": levels, "archives": archives,
                             "texmap": "_%s/texmap.json" % g, "konsole": KONSOLE.get(g, "GameCube"),
                             **({"mod": True} if KONSOLE.get(g + "|mod") or g.startswith("mod_") else {})})
        z.weiter(zusatz="%s: %d Levels, %d Archive, %d Modelle, %d Texturen" % (
            g, len(levels), len(archives), sum(len(a["models"]) for a in archives), len(tm)))
    json.dump(cat, open(os.path.join(LIB, "bibliothek_viewer.json"), "w"))


if __name__ == "__main__":
    main()
