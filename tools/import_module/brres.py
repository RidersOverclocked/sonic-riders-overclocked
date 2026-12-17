"""Wii models and textures: BRRES (MDL0 models, TEX0 textures, PLT0 palettes).

MDL0 versions 8-11. Geometry: vertex arrays (positions, colours, UVs; direct or indexed), objects with
GX display lists, bones (world matrix from the bone's transform matrix), draw list (DrawOpa / DrawXlu:
material <-> object), texture links (texture name <-> material). Weighted (skinned) vertices are taken in
bind pose (= as stored)."""
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import gc_nintendo  # noqa: E402

NAME = "Wii BRRES (Modelle/Texturen)"
PRIO = 50

# places: Mario Kart Wii course_model, stage / field / map models of other games
ORT = re.compile(r"(^|/)(course_model|course|stage|field|map|bg|land|level|room)[^/]*\.brres$", re.I)
NICHT_ORT = re.compile(r"(map_model|vrcorn|sky|minimap|_ui|icon)", re.I)
# texture layers that only add light / shadow / reflections (the colour comes from another layer)
LICHT = re.compile(r"(kage|shadow|_shd|lightmap|_lm\b|^lm_|light|ambient|spec|^env|_env|refl|^ref_|^ind_|_ind\b|"
                   r"glow|mask|noise|^ef_)", re.I)


def _cstr(d, o):
    return d[o:d.index(b"\0", o)].decode("latin-1") if 0 < o < len(d) else ""


def gruppe(d, o):
    """index group at o -> [(name, absolute data offset)]"""
    _size, n = struct.unpack_from(">II", d, o)
    out = []
    for i in range(1, n + 1):
        e = o + 8 + 16 * i
        no, do = struct.unpack_from(">ii", d, e + 8)
        out.append((_cstr(d, o + no), o + do))
    return out


def inhalt(d):
    """BRRES -> {folder: [(name, offset)]}"""
    ro = struct.unpack_from(">H", d, 0x0C)[0]
    if d[ro:ro + 4] != b"root":
        return {}
    return {name: gruppe(d, off) for name, off in gruppe(d, ro + 8)}


# ------------------------------------------------------------------ textures
def _kern(n):
    return re.sub(r"^(tex|tx|t|pl|plt|pal|p)_", "", n.lower())


def tex0(d, o, paletten):
    data_off, name_off = struct.unpack_from(">ii", d, o + 0x10)
    ver = struct.unpack_from(">I", d, o + 8)[0]
    p = o + (0x14 if ver < 3 else 0x14)
    flags, w, h, fmt = struct.unpack_from(">IHHI", d, o + 0x18)
    name = _cstr(d, o + name_off)
    pal, pf = None, 2
    if fmt in (8, 9, 10):
        pal, pf = paletten.get(name, (None, 2))
        if pal is None:                                  # e.g. tex_bridge <-> pl_bridge
            kern = _kern(name)
            for k, v in paletten.items():
                if _kern(k) == kern:
                    pal, pf = v
                    break
        if pal is None and len(paletten) == 1:
            pal, pf = next(iter(paletten.values()))
    del p, flags
    return name, gc_nintendo.gx_bild(fmt, w, h, d[o + data_off:], pal, pf)


def plt0(d, o):
    data_off, name_off, pf = struct.unpack_from(">iiI", d, o + 0x10)
    n = struct.unpack_from(">H", d, o + 0x1C)[0]
    return _cstr(d, o + name_off), (d[o + data_off:o + data_off + 2 * n], pf)


# ------------------------------------------------------------------ MDL0
VTX_TYP = {0: ">u1", 1: ">i1", 2: ">u2", 3: ">i2", 4: ">f4"}


def _array(d, o, art):
    """vertex / colour / uv array entry -> (index, numpy array)"""
    data_off = struct.unpack_from(">i", d, o + 8)[0]
    idx = struct.unpack_from(">I", d, o + 0x10)[0]
    if art == "clr":
        comp, fmt, stride, _p, n = struct.unpack_from(">IIBBH", d, o + 0x14)
        raw = d[o + data_off:]
        if fmt in (0, 3):
            v = np.frombuffer(raw[:2 * n], ">u2").astype(np.uint32)
            if fmt == 0:
                c = gc_nintendo._rgb565(v)
            else:
                c = np.stack([(v >> 12 & 15) * 17, (v >> 8 & 15) * 17, (v >> 4 & 15) * 17, (v & 15) * 17], -1)
        elif fmt == 4:                                    # RGBA6 (24 bit)
            b = np.frombuffer(raw[:3 * n], np.uint8).reshape(n, 3).astype(np.uint32)
            v = b[:, 0] << 16 | b[:, 1] << 8 | b[:, 2]
            c = np.stack([(v >> 18 & 63) * 255 // 63, (v >> 12 & 63) * 255 // 63, (v >> 6 & 63) * 255 // 63,
                          (v & 63) * 255 // 63], -1)
        else:
            sz = {1: 3, 2: 4, 5: 4}.get(fmt, 4)
            b = np.frombuffer(raw[:sz * n], np.uint8).reshape(n, sz)
            c = np.concatenate([b[:, :3], b[:, 3:4] if fmt == 5 else np.full((n, 1), 255, np.uint8)], 1)
        return idx, np.asarray(c, np.uint8)
    comp, fmt, frac, stride, n = struct.unpack_from(">IIBBH", d, o + 0x14)
    nk = {"pos": 3 if comp else 2, "uv": 2 if comp else 1, "nrm": 3}[art]
    typ = VTX_TYP.get(fmt, ">f4")
    sz = np.dtype(typ).itemsize
    stride = stride or nk * sz
    raw = np.frombuffer(d[o + data_off:o + data_off + stride * n], np.uint8).reshape(n, stride)[:, :nk * sz]
    a = raw.copy().view(typ).reshape(n, nk).astype(np.float64)
    if fmt != 4:
        a /= float(1 << frac)
    if art == "pos" and nk == 2:
        a = np.concatenate([a, np.zeros((n, 1))], 1)
    if art == "uv" and nk == 1:
        a = np.concatenate([a, np.zeros((n, 1))], 1)
    return idx, a


def _draw_list(d, o):
    """DrawOpa / DrawXlu bytecode -> [(material index, object index, bone index)]"""
    out = []
    while o < len(d):
        c = d[o]
        if c == 0x01 or c == 0:
            break
        if c == 0x04:
            m, ob, b = struct.unpack_from(">HHH", d, o + 1)
            out.append((m, ob, b))
            o += 8
        elif c == 0x02:
            o += 5
        elif c == 0x03:
            o += 4 + 6 * d[o + 3]
        elif c == 0x05:
            o += 5
        elif c == 0x06:
            o += 8
        else:
            break
    return out


def ebenen(d, o):
    """MDL0 at o -> {material index: [texture names of the layers]}"""
    ver = struct.unpack_from(">I", d, o + 8)[0]
    nsec = 14 if ver >= 10 else 11
    s_mat = struct.unpack_from(">%di" % nsec, d, o + 0x10)[8 if ver >= 10 else 6]
    out = {}
    for _nm, m in (gruppe(d, o + s_mat) if s_mat else []):
        try:
            i = struct.unpack_from(">I", d, m + 0x0C)[0]
            n, lo = struct.unpack_from(">Ii", d, m + 0x2C)
            if 0 < n <= 8 and lo > 0:
                out[i] = [_cstr(d, m + lo + 0x34 * k + struct.unpack_from(">i", d, m + lo + 0x34 * k)[0])
                          for k in range(n)]
        except (struct.error, ValueError):
            continue
    return out


def wahl(lagen, grau):
    """colour layer of a material: not a light / shadow / reflection layer, not grey if a coloured one exists.
    grau(name) -> True / False / None (unknown). Returns layer index or None if it cannot be decided yet."""
    kand = [k for k, t in enumerate(lagen) if t and not LICHT.search(t)] or [k for k, t in enumerate(lagen) if t]
    if len(kand) <= 1:
        return kand[0] if kand else 0
    g = [grau(lagen[k]) for k in kand]
    if None in g:
        return None
    bunt = [k for k, x in zip(kand, g) if not x]
    return (bunt or kand)[0]


def mdl0(d, o, tex_key, grau=lambda n: None):
    """MDL0 at o -> [(texture name, P, UV, C)]"""
    ver = struct.unpack_from(">I", d, o + 8)[0]
    nsec = 14 if ver >= 10 else 11
    sec = struct.unpack_from(">%di" % nsec, d, o + 0x10)
    if ver >= 10:
        s_def, s_bone, s_vtx, s_nrm, s_clr, s_uv, s_mat, s_obj, s_tex = (sec[0], sec[1], sec[2], sec[3], sec[4],
                                                                          sec[5], sec[8], sec[10], sec[11])
    else:
        s_def, s_bone, s_vtx, s_nrm, s_clr, s_uv, s_mat, s_obj, s_tex = (sec[0], sec[1], sec[2], sec[3], sec[4],
                                                                          sec[5], sec[6], sec[8], sec[9])
    info = o + 0x10 + 4 * nsec + 4
    bt_off = struct.unpack_from(">i", d, info + 0x24)[0]
    bone_tab = []
    if bt_off:
        nb = struct.unpack_from(">I", d, info + bt_off)[0]
        if nb < 100000:
            bone_tab = list(struct.unpack_from(">%di" % nb, d, info + bt_off + 4))

    def grp(s):
        return gruppe(d, o + s) if s else []
    # bones: world matrix per bone index
    bone_m = {}
    for _n, b in grp(s_bone):
        bi = struct.unpack_from(">I", d, b + 0x0C)[0]
        m = np.array(struct.unpack_from(">12f", d, b + 0x70), np.float64).reshape(3, 4)
        bone_m[bi] = m

    def node_matrix(node):
        if 0 <= node < len(bone_tab) and bone_tab[node] >= 0:
            return bone_m.get(bone_tab[node])
        return None                                     # envelope: bind pose = as stored
    arrays = {"pos": {}, "nrm": {}, "clr": {}, "uv": {}}
    for art, s in (("pos", s_vtx), ("clr", s_clr), ("uv", s_uv)):
        for _n, a in grp(s):
            try:
                i, arr = _array(d, a, art)
                arrays[art][i] = arr
            except (struct.error, ValueError):
                pass
    # materials: index -> texture
    mat_off = {}
    mat_idx = {}
    for nm, m in grp(s_mat):
        i = struct.unpack_from(">I", d, m + 0x0C)[0]
        mat_off[m] = i
        mat_idx[i] = nm
    mat_tex = {}                                        # material index -> (texture, uv set)
    for i, lagen in ebenen(d, o).items():
        k = wahl(lagen, grau)
        k = 0 if k is None else k
        if lagen[k]:
            mat_tex[i] = (lagen[k], k)
    for tname, lk in grp(s_tex):                        # fallback: texture links
        n = struct.unpack_from(">I", d, lk)[0]
        for k in range(min(n, 4096)):
            mo, _lo = struct.unpack_from(">ii", d, lk + 4 + 8 * k)
            if lk + mo in mat_off:
                mat_tex.setdefault(mat_off[lk + mo], (tname, 0))
    # draw lists: object -> material
    obj_mat = {}
    for nm, p in grp(s_def):
        if nm.startswith("Draw"):
            for m, ob, _b in _draw_list(d, p):
                obj_mat.setdefault(ob, m)
    parts = []
    for _nm, ob in grp(s_obj):
        try:
            parts += _objekt(d, ob, ver, arrays, obj_mat, mat_tex, node_matrix, tex_key)
        except (struct.error, IndexError, ValueError):
            continue
    return parts


def _objekt(d, ob, ver, arrays, obj_mat, mat_tex, node_matrix, tex_key):
    bone_idx = struct.unpack_from(">i", d, ob + 0x08)[0]
    vcd_lo, vcd_hi = struct.unpack_from(">II", d, ob + 0x0C)
    _pbs, psize, poff = struct.unpack_from(">IIi", d, ob + 0x24)
    index = struct.unpack_from(">I", d, ob + 0x3C)[0]
    ids = struct.unpack_from(">hhhh8h", d, ob + 0x48)
    pos_i, _nrm_i, clr_i = ids[0], ids[1], ids[2]
    m = obj_mat.get(index)
    tex, lage = mat_tex.get(m, (None, 0)) if m is not None else (None, 0)
    uvk = lage if lage < 8 and ids[4 + lage] >= 0 else 0
    uv_i = ids[4 + uvk]
    ml_off = struct.unpack_from(">i", d, ob + (0x64 if ver >= 10 else 0x60))[0]
    mtx_liste = []
    if ml_off:
        n = struct.unpack_from(">I", d, ob + ml_off)[0]
        if n < 64:
            mtx_liste = list(struct.unpack_from(">%dH" % n, d, ob + ml_off + 4))
    pos = arrays["pos"].get(pos_i)
    if pos is None:
        return []
    clr = arrays["clr"].get(clr_i) if clr_i >= 0 else None
    uv = arrays["uv"].get(uv_i) if uv_i >= 0 else None
    # attribute order and sizes (VCD): 0 none, 1 direct, 2 index8, 3 index16
    attr = []
    if vcd_lo & 1:
        attr.append(("pnmtx", 1))
    for t in range(8):
        if vcd_lo >> (1 + t) & 1:
            attr.append(("tmtx", 1))
    for nm, sh in (("pos", 9), ("nrm", 11), ("clr0", 13), ("clr1", 15)):
        t = vcd_lo >> sh & 3
        if t:
            attr.append((nm, t))
    for k in range(8):
        t = vcd_hi >> (2 * k) & 3
        if t:
            attr.append(("uv%d" % k, t))
    # direct sizes for the few direct attributes BRRES uses
    direkt = {"pnmtx": 1, "tmtx": 1, "pos": 12, "nrm": 12, "clr0": 4, "clr1": 4}
    q = ob + 0x24 + poff
    ende = q + psize
    tris_p, tris_m, tris_uv, tris_c = [], [], [], []
    vals_cache = []
    while q < ende:
        op = d[q]
        if op == 0:
            q += 1
            continue
        if op in (0x20, 0x28, 0x30, 0x38):
            q += 5
            continue
        if op == 0x08:
            q += 6
            continue
        if op == 0x10:
            n = struct.unpack_from(">H", d, q + 1)[0]
            q += 5 + 4 * (n + 1)
            continue
        if op == 0x61:
            q += 5
            continue
        prim = op & 0xF8
        if prim not in (0x80, 0x90, 0x98, 0xA0, 0xA8, 0xB0, 0xB8):
            break
        cnt = struct.unpack_from(">H", d, q + 1)[0]
        q += 3
        verts = []
        for _ in range(cnt):
            v = {}
            for nm, t in attr:
                if t == 1 or nm in ("pnmtx", "tmtx"):
                    sz = direkt.get(nm, 8)
                    if nm == "pnmtx":
                        v["m"] = d[q]
                    q += sz
                elif t == 2:
                    v[nm] = d[q]
                    q += 1
                else:
                    v[nm] = d[q] << 8 | d[q + 1]
                    q += 2
            verts.append(v)
        if prim == 0x90:
            folge = [(i, i + 1, i + 2) for i in range(0, cnt - 2, 3)]
        elif prim == 0x98:
            folge = [(i, i + 1, i + 2) if i % 2 == 0 else (i + 1, i, i + 2) for i in range(cnt - 2)]
        elif prim == 0xA0:
            folge = [(0, i, i + 1) for i in range(1, cnt - 1)]
        elif prim == 0x80:
            folge = [t for i in range(0, cnt - 3, 4) for t in ((i, i + 1, i + 2), (i, i + 2, i + 3))]
        else:
            folge = []
        for tri in folge:
            vals_cache.append([verts[i] for i in tri])
    if not vals_cache:
        return []
    n = len(vals_cache)
    pi = np.array([[v.get("pos", 0) for v in t] for t in vals_cache], np.int64)
    pi = np.minimum(pi, len(pos) - 1)
    P = pos[pi]                                          # n,3,3
    mi = np.array([[v.get("m", 0) // 3 for v in t] for t in vals_cache], np.int64)
    if mtx_liste:
        mats = []
        for k in range(len(mtx_liste)):
            m = node_matrix(mtx_liste[k])
            mats.append(m if m is not None else np.hstack([np.eye(3), np.zeros((3, 1))]))
        M = np.array(mats)
        mi = np.minimum(mi, len(M) - 1)
        Mv = M[mi]                                       # n,3,3,4
        P = np.einsum("tvij,tvj->tvi", Mv[..., :3], P) + Mv[..., 3]
    elif bone_idx >= 0:
        m = node_matrix(bone_idx)
        if m is not None:
            P = P @ m[:, :3].T + m[:, 3]
    if uv is not None and any("uv%d" % uvk in v for v in vals_cache[0]):
        ui = np.minimum(np.array([[v.get("uv%d" % uvk, 0) for v in t] for t in vals_cache], np.int64), len(uv) - 1)
        UV = uv[ui]
    else:
        UV = np.zeros((n, 3, 2))
    if clr is not None and any("clr0" in v for v in vals_cache[0]):
        ci = np.minimum(np.array([[v.get("clr0", 0) for v in t] for t in vals_cache], np.int64), len(clr) - 1)
        C = clr[ci]
    else:
        C = np.full((n, 3, 4), 255, np.uint8)
    return [(tex_key(tex) if tex else "", P, UV, C)]


# ------------------------------------------------------------------ module
def erkenne(name, d):
    return d[:4] == b"bres"


def lesen(name, d, ctx):
    teile = inhalt(d)
    paletten = {}
    for n, o in teile.get("Palettes(NW4R)", []):
        if d[o:o + 4] == b"PLT0":
            k, v = plt0(d, o)
            paletten[k or n] = v
    for n, o in teile.get("Textures(NW4R)", []):
        if d[o:o + 4] == b"TEX0":
            try:
                tn, im = tex0(d, o, paletten)
                ctx.textur(tn or n, im)
            except (struct.error, ValueError) as ex:
                ctx.bericht["fehler"].append("%s TEX0 %s: %s" % (name, n, ex))
    basis = os.path.basename(name)
    for n, o in teile.get("3DModels(NW4R)", []):
        if d[o:o + 4] != b"MDL0":
            continue
        ort = bool(ORT.search("/" + name)) and not NICHT_ORT.search(name + "/" + n)
        mname = re.sub(r"\.brres$", "", basis, flags=re.I) + ("" if n == basis.split(".")[0] else "_" + n)

        def tu(o=o, ort=ort, mname=mname):
            ctx.modell(mname, mdl0(d, o, ctx.tex_schluessel, ctx.ist_grau), ort=ort)
        offen = any(wahl(lagen, ctx.ist_grau) is None for lagen in ebenen(d, o).values())
        if offen:                                         # textures of another file decide: at the end
            ctx.nachher(tu)
        else:
            tu()
