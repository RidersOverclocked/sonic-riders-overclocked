"""Hedgehog Engine 1 (Sonic Lost World PC; Generations-style data) -> editor library.

PACx v2 ("PACx201L"): root .pac + splits .pac.00, .01 ... Type tree at 0x30 (u32 count,
u32 offset; entries {name*, file tree*}), file tree {u32 count, offset; entries {name*, entry*}},
entry {u32 size, u32, u32, u32 flags (0x80 = stored in a split)} + data. Offsets absolute, LE.

Mirage files (big endian): Lost World header u32 0x80000000|size, u32 0x0133054A, u32 table,
u32 count; nodes from 0x10 (u32 flags<<29|size, u32 value, char[8] name); data of node
"Contexts"; pointers relative to 0x10. Classic header: u32 size, u32 version, u32 rootsize,
u32 root address (pointers relative to it), u32 offset table, u32 0.
terrain-model: mesh count, mesh table*, name*, has instances. model: same first two fields.
Mesh: slots (count, submesh table*) solid / transparent / punch-through.
Submesh (0x2C): material name*, u32 index count, indices* (u16 strips, 0xFFFF restart), u32 vertex
count, u32 stride, vertices*, format*, bones, bone table*, tex units, tex units*.
Vertex format (12 bytes): u32 offset (> 1000 ends), u32 type, u16 usage, u8 index.
Material: shader*, subshader*, texset*, textures* (+0x0C), ...; texture {file name*, u32, unit*}.
terrain-instanceinfo: model name*, 4x4 matrix* (row major, translation in column 3), name*.

Usage: python tools/hedgehog.py slw-extract | slw-levels [w1a01 ...] | slw-models
"""
import glob
import io
import json
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.join(os.path.dirname(__file__), "..")
import projconf  # noqa: E402
STEAM = projconf.get("steam_common", os.path.join(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"), "Steam", "steamapps", "common"))
SLW_CPK = projconf.get("slw_cpk", os.path.join(STEAM, "Sonic Lost World", "disk", "sonic2013_0.cpk"))
SLW_RAW = os.path.join(ROOT, "work", "slw")
LIB = os.path.join(ROOT, "strecken")


# ------------------------------------------------------------------ PACx v2
def _cs(b, o):
    return b[o:b.index(b"\0", o)].decode("latin-1")


def pac_entries(b):
    """-> {type: {name: bytes}} (proxy entries skipped)"""
    out = {}
    if b[:4] != b"PACx":
        return out
    tc, to = struct.unpack_from("<II", b, 0x30)
    for i in range(tc):
        no, do = struct.unpack_from("<II", b, to + 8 * i)
        typ = _cs(b, no).split(":")[0]
        fc, fo = struct.unpack_from("<II", b, do)
        for k in range(fc):
            fno, fdo = struct.unpack_from("<II", b, fo + 8 * k)
            size, _a, _b, fl = struct.unpack_from("<IIII", b, fdo)
            if fl & 0x80:
                continue
            out.setdefault(typ, {})[_cs(b, fno)] = b[fdo + 16:fdo + 16 + size]
    return out


def pac_load(root_path):
    """root .pac plus all splits -> merged {type: {name: bytes}}"""
    out = {}
    for p in [root_path] + sorted(glob.glob(root_path + ".[0-9][0-9]")):
        for t, files in pac_entries(open(p, "rb").read()).items():
            out.setdefault(t, {}).update(files)
    return out


# ------------------------------------------------------------------ AR (Generations)
def ar_entries(b, out=None, nested=True):
    """Generations .ar / .pfd: header {0, 0x10, 0x14, align}, entries {u32 entry size, u32 data
    size, u32 data offset (from entry), u64 stamp, name}. Nested .ar files are opened too.
    -> {name: bytes}"""
    if out is None:
        out = {}
    if len(b) < 16 or struct.unpack_from("<III", b, 0) != (0, 0x10, 0x14):
        return out
    p = 0x10
    while p + 0x14 <= len(b):
        esize, dsize, doff = struct.unpack_from("<III", b, p)
        if esize == 0:
            break
        name = _cs(b, p + 0x14)
        data = b[p + doff:p + doff + dsize]
        if nested and name.lower().endswith(".ar"):
            ar_entries(data, out)
        else:
            out[name] = data
        p += esize
    return out


GENS_RAW = projconf.get("gens_raw", os.path.join(STEAM, "SONIC_X_SHADOW_GENERATIONS", "image", "x64", "generations", "raw"))


def gens_stage_files(folder):
    """all files of a Generations stage folder (<id>.ar.NN, Stage.pfd, Stage-Add.pfd)"""
    files = {}
    for p in sorted(glob.glob(os.path.join(folder, "*.ar.[0-9][0-9]")) + glob.glob(os.path.join(folder, "*.pfd"))):
        ar_entries(open(p, "rb").read(), files)
    return files


def gens_level(stage, extra=()):
    folder = os.path.join(GENS_RAW, "Packed", stage)
    files = gens_stage_files(folder)
    for e in extra:
        files.update(e)
    by_ext = {}
    for n, d in files.items():
        base, _, ext = n.partition(".")
        by_ext.setdefault(ext, {})[base] = d
    models = by_ext.get("terrain-model", {})
    mats = by_ext.get("material", {})
    texs = by_ext.get("dds", {})
    texsets = by_ext.get("texset", {})
    texfiles = by_ext.get("texture", {})
    inst = []
    placed = set()
    for name, d in by_ext.get("terrain-instanceinfo", {}).items():
        try:
            mname, m = instance(d)
            inst.append((mname, m))
            placed.add(mname)
        except Exception:
            pass
    for mname in models:
        if mname not in placed:
            inst.append((mname, np.eye(4)))
    cache, parts, matcache = {}, [], {}
    for mname, m in inst:
        if mname not in models:
            continue
        if mname not in cache:
            try:
                cache[mname] = read_model(models[mname], True)
            except Exception:
                cache[mname] = []
        for mat, P, UV, C, slot in cache[mname]:
            if mat not in matcache:
                tex = ""
                if mat in mats:
                    try:
                        tex = material_diffuse(mats[mat], texsets, texfiles) or ""
                    except Exception:
                        tex = ""
                matcache[mat] = clean(tex)
            Q = P @ m[:3, :3].T + m[:3, 3]
            parts.append((matcache[mat], slot, Q, UV, C))
    used = {p[0] for p in parts}
    images = [(clean(n), dds_image(b)) for n, b in texs.items() if clean(n) in used]
    out = os.path.join(LIB, "_gens", stage)
    return write_level_np(parts, ["solid", "transparent", "punch"], out, images, stage, "gens")


def gens_levels(only=None):
    out = os.path.join(LIB, "_gens")
    os.makedirs(out, exist_ok=True)
    idx_p = os.path.join(out, "index.json")
    index = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    for st in sorted(os.listdir(os.path.join(GENS_RAW, "Packed"))):
        if only and st not in only:
            continue
        if not glob.glob(os.path.join(GENS_RAW, "Packed", st, "Stage.pfd")):
            continue
        try:
            meta = gens_level(st)
            index[st] = {"id": st, "triangles": meta["triangles"], "materials": len(meta["materials"])}
            print(st, meta["triangles"], "Dreiecke", len(meta["materials"]), "Materialien",
                  sum(1 for m in meta["materials"] if not m["file"]), "ohne Textur", flush=True)
        except Exception:
            import traceback
            print(st, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_p, "w"), indent=1)


def _models_to_archive(models_raw, mats, texsets, texfiles, out_base):
    """models_raw: {name: bytes} -> model archive via model_library (one per source archive)"""
    import model_library
    models = []
    for name, d in sorted(models_raw.items()):
        try:
            subs = read_model(d, False)
        except Exception:
            continue
        materials, meshes, mi = [], [], {}
        for mat, P, UV, C, slot in subs:
            tex = ""
            if mat in mats:
                try:
                    tex = clean(material_diffuse(mats[mat], texsets, texfiles) or "")
                except Exception:
                    pass
            if tex not in mi:
                mi[tex] = len(materials)
                materials.append({"texture": tex})
            tris = [tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k]))
                          for k in range(3)) for t in range(len(P))]
            meshes.append({"material": mi[tex], "tris": tris})
        if meshes:
            models.append((name, {"materials": materials, "meshes": meshes}))
    return model_library.write_archive_models(out_base, models) if models else 0


def gens_models():
    """every .model in every Generations .ar / .pfd (objects, characters, enemies, bosses)"""
    out = os.path.join(LIB, "_gens", "models")
    tdir = os.path.join(LIB, "_gens", "textures")
    os.makedirs(out, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    groups = {}
    for p in glob.glob(os.path.join(GENS_RAW, "**", "*.ar.[0-9][0-9]"), recursive=True) +             glob.glob(os.path.join(GENS_RAW, "**", "*.ar"), recursive=True):
        key = os.path.relpath(p, GENS_RAW).split(".ar")[0]
        groups.setdefault(key, []).append(p)
    summary = {}
    for key in sorted(groups):
        files = {}
        for p in sorted(groups[key]):
            try:
                ar_entries(open(p, "rb").read(), files)
            except Exception:
                pass
        by_ext = {}
        for n, d in files.items():
            base, _, ext = n.partition(".")
            by_ext.setdefault(ext, {})[base] = d
        if "model" not in by_ext:
            continue
        for name, b in by_ext.get("dds", {}).items():
            tp = os.path.join(tdir, clean(name) + ".png")
            if not os.path.exists(tp):
                im = dds_image(b)
                if im is not None:
                    im.save(tp)
        okey = clean(key.replace(os.sep, "_").replace("/", "_"))
        n = _models_to_archive(by_ext["model"], by_ext.get("material", {}), by_ext.get("texset", {}),
                               by_ext.get("texture", {}), os.path.join(out, okey))
        if n:
            summary[okey] = n
            print(okey, n, "Modelle", flush=True)
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(sum(summary.values()), "Modelle")


# ------------------------------------------------------------------ Mirage
def mirage(d):
    """-> (data offset, pointer base)"""
    if struct.unpack_from(">I", d, 4)[0] == 0x0133054A:
        p = 0x10
        end = len(d)
        while p + 16 <= end:
            w, _v = struct.unpack_from(">II", d, p)
            size, flags = w & 0x1FFFFFFF, w >> 29
            name = d[p + 8:p + 16].rstrip(b" \0").decode("latin-1")
            if name == "Contexts":
                return p + 16, 0x10
            if flags & 1:                      # leaf: skip
                p += size
            else:                              # descend into children
                p += 16
        raise ValueError("no Contexts node")
    base = struct.unpack_from(">I", d, 12)[0]
    return base, base


class R:
    """pointer reader; a = address size (4, or 8 in the 64-bit Generations remaster files)"""
    def __init__(self, d):
        self.d = d
        self.data, self.base = mirage(d)
        self.a = 4
        self.selfrel = False
        if struct.unpack_from(">I", d, 4)[0] == 0x0133054A:
            # HE2 (Frontiers / Shadow Generations): pointers are little endian and relative to
            # their own position; counts, floats and vertex data stay big endian
            if struct.unpack_from(">I", d, self.data + 4)[0] > len(d) and                     0 < struct.unpack_from("<i", d, self.data + 4)[0] < len(d):
                self.selfrel = True
        else:
            tab = struct.unpack_from(">I", d, 16)[0]
            if tab and tab + 8 <= len(d):
                n, e = struct.unpack_from(">II", d, tab)
                if n and self.base + e + 4 <= len(d) and struct.unpack_from(">I", d, self.base + e)[0] == 0:
                    self.a = 8

    def u32(self, o):
        return struct.unpack_from(">I", self.d, o)[0]

    def ptr(self, o):
        if self.selfrel:
            return o + struct.unpack_from("<i", self.d, o)[0]
        v = struct.unpack_from(">Q" if self.a == 8 else ">I", self.d, o)[0]
        return v + self.base

    def s(self, o):
        return _cs(self.d, self.ptr(o))

    def nonnull(self, o):
        raw = struct.unpack_from(">Q" if self.a == 8 else ">I", self.d, o)[0]
        return raw != 0


TYPES = {0x2A23B9: ("f4", 3), 0x2C23A5: ("f4", 2), 0x1A23A6: ("f4", 4), 0x2C235F: ("f2", 2),
         0x1A2086: ("u1", 4), 0x1A2386: ("u1", 4), 0x1A2286: ("u1", 4), 0x2A2190: ("u1", 4)}


def _strip(idx):
    tris = []
    run = []
    for v in list(idx) + [0xFFFF]:
        if v == 0xFFFF:
            for k in range(len(run) - 2):
                a, b, c = run[k], run[k + 1], run[k + 2]
                if a == b or b == c or a == c:
                    continue
                tris.append((a, b, c) if k % 2 == 0 else (b, a, c))
            run = []
        else:
            run.append(v)
    return tris


def submesh(r, o, list_topology=False):
    """-> (material name, P[n,3,3], UV[n,3,2], C[n,3,4] uint8)"""
    d, a = r.d, r.a
    mat = r.s(o)
    nidx = r.u32(o + a)
    fo = r.ptr(o + 2 * a)
    nv, stride = r.u32(o + 3 * a), r.u32(o + 3 * a + 4)
    vo, fmt = r.ptr(o + 3 * a + 8), r.ptr(o + 4 * a + 8)
    idx = np.frombuffer(d, ">u2", nidx, fo)
    if list_topology:
        tri = idx[:len(idx) // 3 * 3].reshape(-1, 3)[:, ::-1].astype(np.int64)
    else:
        tri = np.array(_strip(idx.tolist()), dtype=np.int64).reshape(-1, 3)
    raw = np.frombuffer(d, np.uint8, nv * stride, vo).reshape(nv, stride)
    pos = uv = col = None
    for i in range(64):
        off, typ = struct.unpack_from(">II", d, fmt + 12 * i)
        if off > 1000:
            break
        use, ui = struct.unpack_from(">HB", d, fmt + 12 * i + 8)
        t = TYPES.get(typ)
        if not t:
            continue
        kind, n = t
        size = {"f4": 4, "f2": 2, "u1": 1}[kind] * n
        cols = np.ascontiguousarray(raw[:, off:off + size])
        if kind == "f4":
            v = cols.view(">f4").reshape(nv, n).astype(np.float32)
        elif kind == "f2":
            v = cols.view(">f2").reshape(nv, n).astype(np.float32)
        else:
            v = cols.reshape(nv, n)
        if use == 0 and pos is None:
            pos = v[:, :3]
        elif use == 5 and ui == 0 and uv is None:
            uv = v[:, :2]
        elif use == 10 and col is None:
            col = (np.clip(v, 0, 1) * 255).astype(np.uint8) if kind != "u1" else v[:, [3, 2, 1, 0]] if typ == 0x1A2086 else v
    if pos is None or not len(tri):
        return mat, None, None, None
    tri = tri[(tri < nv).all(1)]
    if uv is None:
        uv = np.zeros((nv, 2), np.float32)
    if col is None:
        col = np.full((nv, 4), 255, np.uint8)
    return mat, pos[tri], uv[tri], col[tri]


def read_model(d, terrain=True):
    """-> [(material, P, UV, C, layer)] layer 0 solid, 1 transparent, 2 punch"""
    r = R(d)
    list_top = False
    if struct.unpack_from(">I", d, 4)[0] == 0x0133054A:
        list_top = b"Topology" in d[:r.data]       # Topology node only written for lists
    a = r.a
    nm, mt = r.u32(r.data), r.ptr(r.data + a)
    out = []
    for m in range(nm):
        mo = r.ptr(mt + a * m)
        for slot in range(3):
            cnt = r.u32(mo + 2 * a * slot)
            if not cnt or cnt > 100000:
                continue
            st = r.ptr(mo + 2 * a * slot + a)
            for k in range(cnt):
                mat, P, UV, C = submesh(r, r.ptr(st + a * k), list_top)
                if P is not None:
                    out.append((mat, P, UV, C, slot))
    return out


def material_diffuse(d, texsets=None, texfiles=None):
    """diffuse texture file name. Inline texture records (Lost World / Generations), else the
    material's texset -> .texture files (Unleashed style)."""
    r = R(d)
    o, a = r.data, r.a
    n = d[o + 4 * a + 7]
    tex_p = r.nonnull(o + 3 * a)
    first = None
    if tex_p:
        tex = r.ptr(o + 3 * a)
        for i in range(min(n, 16)):
            t = r.ptr(tex + a * i)
            name, unit = r.s(t), r.s(t + 2 * a)
            if first is None:
                first = name
            if unit == "diffuse":
                return name
        return first
    # texset by name: string at texset* (+8) when it is a single name
    ts_p = r.nonnull(o + 2 * a)
    if ts_p and texsets is not None:
        names = []
        tsn = r.ptr(o + 2 * a)
        for i in range(min(n, 16)):
            try:
                names.append(r.s(tsn + a * i))
            except Exception:
                break
        for nm in names:
            if texfiles and nm in texfiles:
                tr = R(texfiles[nm])
                fname, unit = tr.s(tr.data), tr.s(tr.data + 2 * tr.a)
                if first is None:
                    first = fname
                if unit == "diffuse":
                    return fname
    return first


def instance(d):
    r = R(d)
    o = r.data
    name = r.s(o)
    m = np.frombuffer(d, ">f4", 16, r.ptr(o + r.a)).astype(np.float64).reshape(4, 4)
    return name, m


# ------------------------------------------------------------------ textures
def dds_image(b, maxsize=512):
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(b))
        im.load()
    except Exception:
        return None
    im = im.convert("RGBA")
    if max(im.size) > maxsize:
        f = maxsize / max(im.size)
        im = im.resize((max(1, int(im.size[0] * f)), max(1, int(im.size[1] * f))))
    return im


def clean(n):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", n)


# ------------------------------------------------------------------ level writer (numpy)
from export_level import write_level_np  # noqa: E402,F401  (moved: general level writer)


# ------------------------------------------------------------------ Lost World
def slw_extract(rx=r"\.pac(\.\d\d)?$"):
    import cpk
    c = cpk.CPK(SLW_CPK)
    want = re.compile(rx)
    n = 0
    for e in c.files:
        if not want.search(e["name"]):
            continue
        p = os.path.join(SLW_RAW, e["name"])
        if os.path.exists(p) and os.path.getsize(p) == e["usize"]:
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(c.read(e))
        n += 1
        if n % 50 == 0:
            print(n, "Dateien", flush=True)
    print(n, "Dateien entpackt")


def _textures(pacs):
    tex = {}
    for pk in pacs:
        tex.update(pk.get("dds", {}))
    return tex


def slw_level(stage):
    """stage folder (e.g. w1a01): terrain (trr_*) + far + sky as layers"""
    folder = os.path.join(SLW_RAW, stage)
    roots = sorted(p for p in glob.glob(os.path.join(folder, "*.pac")))
    layer_names, parts = [], []
    all_tex, all_mat = {}, {}
    loaded = []
    for p in roots:
        base = os.path.basename(p)[:-4]
        kind = base[len(stage) + 1:] or base
        if not (kind.startswith("trr") or kind in ("far", "sky")):
            continue
        pk = pac_load(p)
        loaded.append((kind, pk))
        all_tex.update(pk.get("dds", {}))
        all_mat.update(pk.get("material", {}))
    common = os.path.join(SLW_RAW, "CommonObject.pac")
    for kind, pk in loaded:
        lid = len(layer_names)
        layer_names.append(kind)
        models = {}
        for typ in ("terrain-model", "model"):
            models.update({k: (typ, v) for k, v in pk.get(typ, {}).items()})
        placed = set()
        inst = []
        for name, d in pk.get("terrain-instanceinfo", {}).items():
            try:
                inst.append(instance(d))
            except Exception:
                pass
        for mname, m in inst:
            placed.add(mname)
        for mname in models:
            if mname not in placed:
                inst.append((mname, np.eye(4)))
        cache = {}
        for mname, m in inst:
            if mname not in models:
                continue
            if mname not in cache:
                typ, d = models[mname]
                try:
                    cache[mname] = read_model(d, typ == "terrain-model")
                except Exception as e:
                    cache[mname] = []
            for mat, P, UV, C, slot in cache[mname]:
                md = all_mat.get(mat)
                tex = ""
                if md:
                    try:
                        tex = clean(material_diffuse(md) or "")
                    except Exception:
                        tex = ""
                Q = P @ m[:3, :3].T + m[:3, 3]
                parts.append((tex, lid, Q, UV, C))
    images = []
    used = {p[0] for p in parts}
    for name, b in all_tex.items():
        if clean(name) in used:
            images.append((clean(name), dds_image(b)))
    out = os.path.join(LIB, "_slw", stage)
    return write_level_np(parts, layer_names, out, images, stage, "slw")


def slw_levels(only=None):
    out = os.path.join(LIB, "_slw")
    os.makedirs(out, exist_ok=True)
    idx_p = os.path.join(out, "index.json")
    index = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    stages = sorted(d for d in os.listdir(SLW_RAW) if os.path.isdir(os.path.join(SLW_RAW, d))
                    and glob.glob(os.path.join(SLW_RAW, d, d + "_trr*.pac")))
    for st in stages:
        if only and st not in only:
            continue
        try:
            meta = slw_level(st)
            index[st] = {"id": st, "triangles": meta["triangles"], "materials": len(meta["materials"])}
            print(st, meta["triangles"], "Dreiecke", len(meta["materials"]), "Materialien", flush=True)
        except Exception as e:
            import traceback
            print(st, "FEHLER", traceback.format_exc().splitlines()[-1], flush=True)
        json.dump(index, open(idx_p, "w"), indent=1)


def slw_models():
    """every .model in every non-stage pac -> model archives (one per pac) + textures"""
    import model_library
    out = os.path.join(LIB, "_slw", "models")
    tdir = os.path.join(LIB, "_slw", "textures")
    os.makedirs(out, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    summary = {}
    for p in sorted(glob.glob(os.path.join(SLW_RAW, "**", "*.pac"), recursive=True)):
        rel = os.path.relpath(p, SLW_RAW)
        try:
            pk = pac_load(p)
        except Exception:
            continue
        mats = pk.get("material", {})
        models = []
        for name, d in pk.get("model", {}).items():
            try:
                subs = read_model(d, False)
            except Exception:
                continue
            materials, meshes, mi = [], [], {}
            for mat, P, UV, C, slot in subs:
                tex = ""
                if mat in mats:
                    try:
                        tex = clean(material_diffuse(mats[mat]) or "")
                    except Exception:
                        pass
                if tex not in mi:
                    mi[tex] = len(materials)
                    materials.append({"texture": tex})
                tris = [tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k]))
                              for k in range(3)) for t in range(len(P))]
                meshes.append({"material": mi[tex], "tris": tris})
            if meshes:
                models.append((name, {"materials": materials, "meshes": meshes}))
        for name, b in pk.get("dds", {}).items():
            tp = os.path.join(tdir, clean(name) + ".png")
            if not os.path.exists(tp):
                im = dds_image(b)
                if im is not None:
                    im.save(tp)
        if models:
            key = clean(rel.replace(os.sep, "_")[:-4])
            n = model_library.write_archive_models(os.path.join(out, key), models)
            summary[key] = n
            print(key, n, "Modelle", flush=True)
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(sum(summary.values()), "Modelle")


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "slw-extract":
        slw_extract()
    elif cmd == "slw-levels":
        slw_levels(sys.argv[2:] or None)
    elif cmd == "slw-models":
        slw_models()
    elif cmd == "gens-levels":
        gens_levels(sys.argv[2:] or None)
    elif cmd == "gens-models":
        gens_models()
