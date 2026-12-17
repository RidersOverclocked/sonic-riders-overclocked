"""Sonic X Shadow Generations (Shadow part, Hedgehog Engine 2) -> editor library.

Packages: PACx v4.05 (tools/pac4.py). Models: ResMirageTerrainModel = SampleChunk Mirage file,
ResModel = Needle archive (NEDARCV1) whose first NEDMDLV5 block is LOD 0. Model data use
self-relative little-endian pointers (tools/hedgehog.R handles both).
Placement: ResPointcloudModel (BINA, "CPIC"): instances {name*, model*, pos f3, rot f3 (radians),
u32, scale f3, pad} 0x40 bytes, offsets relative to 0x40.
Textures: ResTexture is a DDS or "NTSI" (streamed): package name @0x18, DDS header inside, pixel
data in raw/texture_streaming/<package>.ntsp ("PSTN": u32 version, u32 textures, u32 blocks,
u32 data start; textures {u32 hash, u32 first block, u32 mips, u16 w, u16 h, u32 name*, u32}
0x18 each; blocks {u64 offset, u64 size}; mips largest first).

Usage: python tools/shadowgens.py levels [w01a10 ...] | models
"""
import glob
import io
import json
import math
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import hedgehog as hh  # noqa: E402
import pac4  # noqa: E402

GAME = hh.projconf.get("sxsg_raw", os.path.join(hh.STEAM, "SONIC_X_SHADOW_GENERATIONS", "image", "x64", "raw"))
LIB = os.path.join(os.path.dirname(__file__), "..", "strecken")
TEX_MAX = 512
SKIP = re.compile(r"occluder|m_shadow|shadow_mat|_col$|invisible", re.I)


# ------------------------------------------------------------------ streamed textures
_NTSP = {}


def _ntsp(pkg):
    if pkg in _NTSP:
        return _NTSP[pkg]
    p = os.path.join(GAME, "texture_streaming", pkg + ".ntsp")
    if not os.path.exists(p):
        _NTSP[pkg] = None
        return None
    f = open(p, "rb")
    h = f.read(0x18)
    _v, ne, nb, _ds = struct.unpack_from("<IIII", h, 4)
    tab = f.read(0x18 * ne + 16 * nb)
    blocks = [struct.unpack_from("<QQ", tab, 0x18 * ne + 16 * i) for i in range(nb)]
    names_raw = f.read(0x40000)
    idx = {}
    for i in range(ne):
        _h, first, mips, w, hgt, noff, _z = struct.unpack_from("<IIIHHII", tab, 0x18 * i)
        o = noff - (0x18 + len(tab))
        if 0 <= o < len(names_raw):
            name = names_raw[o:names_raw.index(b"\0", o)].decode("latin-1")
            idx[name] = blocks[first:first + mips]
    _NTSP[pkg] = (f, idx)
    return _NTSP[pkg]


def texture_bytes(name, b):
    """ResTexture payload -> complete DDS bytes (or None)"""
    if b[:4] == b"DDS ":
        return b
    if b[:4] != b"NTSI":
        return None
    pkg = hh._cs(b, 0x18)
    k = b.find(b"DDS ")
    if k < 0:
        return None
    hl = 128 + (20 if b[k + 84:k + 88] == b"DX10" else 0)
    head = bytearray(b[k:k + hl])
    st = _ntsp(pkg)
    if not st or name not in st[1]:
        return None
    f, blocks = st[0], st[1][name]
    data = bytearray()
    for off, size in blocks:
        f.seek(off)
        data += f.read(size)
    struct.pack_into("<I", head, 28, len(blocks))        # mip count = streamed mips
    return bytes(head) + bytes(data)


def texture_image(name, b):
    d = texture_bytes(name, b)
    return hh.dds_image(d, TEX_MAX) if d else None


# ------------------------------------------------------------------ models
def model_bytes(d):
    """ResModel (Needle archive) -> first Mirage model (LOD 0); terrain models pass through"""
    if d[:8] == b"NEDARCV1":
        k = d.find(b"NEDMDLV5")
        if k < 0:
            return None
        o = k + 8
        o = d.index(b"\0", o) + 1
        o = (o + 3) & ~3
        size = struct.unpack_from(">I", d, o)[0]
        return d[o + 4:o + 4 + size]
    return d


def pointcloud(d):
    B = 0x40
    if d[B:B + 4] != b"CPIC":
        return []
    off, cnt = struct.unpack_from("<QQ", d, B + 8)
    out = []
    for i in range(cnt):
        o = B + off + 0x40 * i
        nm, rs = struct.unpack_from("<QQ", d, o)
        pos = struct.unpack_from("<3f", d, o + 16)
        rot = struct.unpack_from("<3f", d, o + 28)
        scl = struct.unpack_from("<3f", d, o + 44)
        out.append((hh._cs(d, B + rs), pos, rot, scl))
    return out


def matrix(pos, rot, scl):
    """scale, then rotation X, Y, Z (radians), then translation; column vectors"""
    cx, sx, cy, sy, cz, sz = (math.cos(rot[0]), math.sin(rot[0]), math.cos(rot[1]), math.sin(rot[1]),
                              math.cos(rot[2]), math.sin(rot[2]))
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = ROT_ORDER(Rx, Ry, Rz) @ np.diag(scl)
    m[:3, 3] = pos
    return m


def ROT_ORDER(Rx, Ry, Rz):
    return Ry @ Rx @ Rz


def load_pacs(paths):
    merged = {}
    for p in paths:
        try:
            m = pac4.load(p)
        except Exception as e:
            print("  Paket", os.path.basename(p), "FEHLER", e, flush=True)
            continue
        for t, files in m.items():
            merged.setdefault(t, {}).update(files)
    return merged


def stage(stage_id):
    world = stage_id[:3]
    folder = os.path.join(GAME, "stage", stage_id)
    paths = sorted(glob.glob(os.path.join(folder, "*.pac")))
    paths += [p for p in (os.path.join(GAME, "stage", world + "_common.pac"),
                          os.path.join(GAME, "stage", world + "_floor.pac")) if os.path.exists(p)]
    res = load_pacs(paths)
    models = dict(res.get("ResMirageTerrainModel", {}))
    models.update(res.get("ResModel", {}))
    mats = res.get("ResMirageMaterial", {})
    texs = res.get("ResTexture", {})
    inst = []
    for name, d in res.get("ResPointcloudModel", {}).items():
        try:
            inst += pointcloud(d)
        except Exception:
            pass
    layers = ["terrain", "modelle"]
    cache, matcache, parts = {}, {}, []
    for mname, pos, rot, scl in inst:
        if mname not in models:
            continue
        if mname not in cache:
            try:
                md = model_bytes(models[mname])
                cache[mname] = hh.read_model(md, True) if md else []
            except Exception:
                cache[mname] = []
        if not cache[mname]:
            continue
        m = matrix(pos, rot, scl)
        lid = 0 if mname in res.get("ResMirageTerrainModel", {}) else 1
        for mat, P, UV, C, slot in cache[mname]:
            if SKIP.search(mat):
                continue
            if mat not in matcache:
                tex = ""
                if mat in mats:
                    try:
                        tex = hh.material_diffuse(mats[mat]) or ""
                    except Exception:
                        tex = ""
                matcache[mat] = hh.clean(tex)
            Q = P @ m[:3, :3].T + m[:3, 3]
            parts.append((matcache[mat], lid, Q, UV, C))
    used = {p[0] for p in parts}
    images = []
    for n, b in texs.items():
        if hh.clean(n) in used:
            try:
                images.append((hh.clean(n), texture_image(n, b)))
            except Exception:
                pass
    out = os.path.join(LIB, "_shadowgens", stage_id)
    meta = hh.write_level_np(parts, layers, out, images, stage_id, "shadowgens")
    return meta, len(inst)


def levels(only=None):
    out = os.path.join(LIB, "_shadowgens")
    os.makedirs(out, exist_ok=True)
    idx_p = os.path.join(out, "index.json")
    index = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    for st in sorted(os.listdir(os.path.join(GAME, "stage"))):
        if not os.path.isdir(os.path.join(GAME, "stage", st)) or (only and st not in only):
            continue
        try:
            meta, ni = stage(st)
            index[st] = {"id": st, "triangles": meta["triangles"], "materials": len(meta["materials"])}
            print(st, ni, "Instanzen,", meta["triangles"], "Dreiecke,", len(meta["materials"]), "Materialien,",
                  sum(1 for m in meta["materials"] if not m["file"]), "ohne Textur", flush=True)
        except Exception:
            import traceback
            print(st, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_p, "w"), indent=1)


def models():
    """every ResModel of every package outside stage/ (characters, bosses, enemies, objects)"""
    import model_library
    out = os.path.join(LIB, "_shadowgens", "models")
    tdir = os.path.join(LIB, "_shadowgens", "textures")
    os.makedirs(out, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    summary = {}
    paths = [p for p in glob.glob(os.path.join(GAME, "**", "*.pac"), recursive=True)
             if os.sep + "stage" + os.sep not in p and "/stage/" not in p.replace(os.sep, "/")]
    paths += glob.glob(os.path.join(GAME, "stage", "*.pac"))
    for p in sorted(paths):
        try:
            res = pac4.load(p)
        except Exception:
            continue
        raw = res.get("ResModel", {})
        if not raw:
            continue
        mats = res.get("ResMirageMaterial", {})
        conv = {}
        for name, d in raw.items():
            md = model_bytes(d)
            if md:
                conv[name] = md
        for n, b in res.get("ResTexture", {}).items():
            tp = os.path.join(tdir, hh.clean(n) + ".png")
            if not os.path.exists(tp):
                try:
                    im = texture_image(n, b)
                    if im is not None:
                        im.save(tp)
                except Exception:
                    pass
        key = hh.clean(os.path.relpath(p, GAME).replace(os.sep, "_").replace("/", "_")[:-4])
        n = hh._models_to_archive(conv, mats, None, None, os.path.join(out, key))
        if n:
            summary[key] = n
            print(key, n, "Modelle", flush=True)
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(sum(summary.values()), "Modelle")


if __name__ == "__main__":
    if sys.argv[1] == "levels":
        levels(sys.argv[2:] or None)
    elif sys.argv[1] == "models":
        models()
