"""Builds the Sonic Heroes library: every level in the editor format.

Input:  work/heroes_iso (raw ISO files), work/heroes_one (decompressed ONE archives)
Output: strecken/_heroes/<level>/  level.bin + level.json + tex/*.png (+ objects.json)
        strecken/_heroes/index.json  overview (name, triangles, materials, size)

Usage: python tools/heroes_library.py [level ...]
"""
import glob
import json
import os
import re
import sys
import traceback

sys.path.insert(0, os.path.dirname(__file__))
import export_level  # noqa: E402
import heroes  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
ISO = os.environ.get("HEROES_ISO") or os.path.join(ROOT, "work", "heroes_iso")   # BOOST: work/iso/heroes/files
ONE = os.path.join(ROOT, "work", "heroes_one")
OUT = os.path.join(ROOT, "strecken", "_heroes")

NAMES = {
    "s01": "Seaside Hill", "s02": "Ocean Palace", "s03": "Grand Metropolis", "s04": "Power Plant",
    "stg05": "Casino Park", "stg06": "BINGO Highway", "stg07": "Rail Canyon", "stg08": "Bullet Station",
    "stg09": "Frog Forest", "stg10": "Lost Jungle", "s11": "Hang Castle", "s12": "Mystic Mansion",
    "s13": "Egg Fleet", "s14": "Final Fortress",
}



# Seaside Hill: sea surface and wave overlays (umi = sea, mizu = water, nami = waves)
WATER_TEXTURES = {"k1_umi02", "k1_umi03", "tk1_mizu", "tk1_nam1"}


def export_world(src_dir, out_dir, skip=("DN",), txd=None, files=None):
    """Heroes / Shadow RenderWare world files -> level mesh (moved here from export_level)"""
    tris = []                      # (material name, layer id, water, ((p, uv, c) x3))
    layers = []
    for path in (files if files is not None else sorted(glob.glob(os.path.join(src_dir, "*")))):
        parts = os.path.basename(path).split("_")
        layer = parts[1] if len(parts) > 2 else "?"
        if layer in skip:
            continue
        if layer not in layers:
            layers.append(layer)
        try:
            import rwworld                       # Heroes / Shadow worlds (local library readers)
            w = rwworld.read_world(path)
        except ValueError:                         # not a world (models, splines ... in the same archive)
            continue
        for mesh in w["meshes"]:
            m = w["materials"][mesh["material"]] if mesh["material"] < len(w["materials"]) else {}
            tex = m.get("texture") or ""
            for tri in mesh["tris"]:
                tris.append((tex, layers.index(layer), 1 if tex in WATER_TEXTURES else 0, tri))
    images = []
    if txd:
        import gctex
        for t in ([txd] if isinstance(txd, str) else txd):
            images += gctex.read_txd(t)
    source = os.path.abspath(src_dir) if src_dir else os.path.dirname(os.path.abspath(files[0]))
    return export_level.write_level(tris, layers, out_dir, images, source)

def levels():
    out = []
    for d in sorted(os.listdir(ONE)):
        if re.fullmatch(r"(s|stg)\d+", d) and os.path.isdir(os.path.join(ONE, d)):
            out.append(d)
    return out


def export(lv):
    txd = os.path.join(ISO, "textures", lv + ".txd")
    dst = os.path.join(OUT, lv)
    meta = export_world(os.path.join(ONE, lv), dst, skip=(), txd=txd if os.path.exists(txd) else None)
    lay = [p for p in (os.path.join(ISO, lv + "_P1.bin"), os.path.join(ISO, lv + "_DB.bin")) if os.path.exists(p)]
    nobj = 0
    if lay:
        objs = []
        for p in lay:
            for o in heroes.read_layout(open(p, "rb").read()):
                o["file"] = os.path.basename(p)
                objs.append(o)
        json.dump({"units": "heroes", "objects": objs}, open(os.path.join(dst, "objects.json"), "w"))
        nobj = len(objs)
    bb = meta["bbox"]
    return {"id": lv, "name": NAMES.get(lv, lv), "triangles": meta["triangles"], "materials": len(meta["materials"]),
            "layers": meta["layers"], "objects": nobj, "size": [round(bb[3] - bb[0]), round(bb[4] - bb[1]), round(bb[5] - bb[2])]}


def shadow_levels():
    """Shadow the Hedgehog: work/shadow_one/stgNNNN/<parts>/ -> strecken/_shadow/stgNNNN"""
    import glob
    src = os.path.join(ROOT, "work", "shadow_one")
    out = os.path.join(ROOT, "strecken", "_shadow")
    os.makedirs(out, exist_ok=True)
    idx_path = os.path.join(out, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    for lv in sorted(d for d in os.listdir(src) if re.fullmatch(r"stg\d+", d)):
        files = sorted(p for p in glob.glob(os.path.join(src, lv, "*", "*"))
                       if p.upper().endswith((".BSP", ".RG1")) and "_COLI_" not in os.path.basename(p).upper())
        txds = sorted(glob.glob(os.path.join(src, lv, "*", "*.TXD")))
        if not files:
            continue
        try:
            meta = export_world(None, os.path.join(out, lv), skip=(), txd=txds, files=files)
            bb = meta["bbox"]
            index[lv] = {"id": lv, "triangles": meta["triangles"], "materials": len(meta["materials"]),
                         "size": [round(bb[3] - bb[0]), round(bb[4] - bb[1]), round(bb[5] - bb[2])]}
            print(lv, meta["triangles"], "tris", flush=True)
        except Exception:
            print(lv, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_path, "w"), indent=1)


if __name__ == "__main__" and sys.argv[1:2] == ["shadow"]:
    shadow_levels()
    sys.exit(0)

if __name__ == "__main__":
    todo = sys.argv[1:] or levels()
    os.makedirs(OUT, exist_ok=True)
    idx_path = os.path.join(OUT, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    for lv in todo:
        try:
            index[lv] = export(lv)
            print(lv, index[lv]["name"], index[lv]["triangles"], "tris", flush=True)
        except Exception:
            print(lv, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_path, "w"), indent=1)
