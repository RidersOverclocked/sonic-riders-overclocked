"""Nintendo GameCube standard formats: any GC disc -> library.

  Yaz0 (.szs, compressed .arc), RARC archives, textures (BTI, TPL, TEX1 inside J3D models),
  J3D models (BMD/BDL: INF1, VTX1, EVP1, DRW1, JNT1, SHP1, MAT3, TEX1).

Every disc: all textures found go to strecken/_<key>/textures/<archive>/, every J3D model to
strecken/_<key>/models/<archive>; stage models (Sunshine map.bmd, Wind Waker / Twilight Princess rooms,
Mario Kart courses) additionally become levels strecken/_<key>/<name>/.

Usage:
  python gc_nintendo.py <files folder of the unpacked disc> <key>
"""
import json
import os
import re
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_level  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")


# ------------------------------------------------------------------ Yaz0 / RARC
def yaz0(src):
    import zelda64
    return zelda64.yaz0(src, 0)


def entpacke(data):
    """Yaz0 -> raw (repeatedly)"""
    while data[:4] == b"Yaz0":
        data = yaz0(data)
    return data


def rarc(data):
    """RARC -> {path: bytes}"""
    data = entpacke(data)
    if data[:4] != b"RARC":
        return None
    fdo = struct.unpack_from(">I", data, 0x0C)[0] + 0x20
    nn, no, ne, eo, _ss, so = struct.unpack_from(">IIIIII", data, 0x20)
    no, eo, so = no + 0x20, eo + 0x20, so + 0x20

    def name(o):
        e = data.index(b"\0", so + o)
        return data[so + o:e].decode("latin-1")
    out = {}

    def knoten(i, pfad):
        _t, nmo, _h, cnt, first = struct.unpack_from(">4sIHHI", data, no + 16 * i)
        for k in range(cnt):
            fid, _hh, flags, _p, nmo2, off, size = struct.unpack_from(">HHBBHII", data, eo + 20 * (first + k))
            n = name(nmo2)
            if n in (".", ".."):
                continue
            if flags & 0x02:
                knoten(off, pfad + n + "/")
            else:
                out[pfad + n] = data[fdo + off:fdo + off + size]
    knoten(0, "")
    return out


# ------------------------------------------------------------------ GX textures (numpy)
BLOCK = {0: (8, 8, 4), 1: (8, 4, 8), 2: (8, 4, 8), 3: (4, 4, 16), 4: (4, 4, 16), 5: (4, 4, 16), 6: (4, 4, 32),
         8: (8, 8, 4), 9: (8, 4, 8), 10: (4, 4, 16), 14: (8, 8, 4)}


def _rgb565(v):
    v = v.astype(np.uint32)
    return np.stack([(v >> 11 & 31) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31,
                     np.full_like(v, 255)], -1).astype(np.uint8)


def _rgb5a3(v):
    v = v.astype(np.uint32)
    hi = (v & 0x8000) != 0
    r = np.where(hi, (v >> 10 & 31) * 255 // 31, (v >> 8 & 15) * 17)
    g = np.where(hi, (v >> 5 & 31) * 255 // 31, (v >> 4 & 15) * 17)
    b = np.where(hi, (v & 31) * 255 // 31, (v & 15) * 17)
    a = np.where(hi, 255, (v >> 12 & 7) * 255 // 7)
    return np.stack([r, g, b, a], -1).astype(np.uint8)


def _ia8(v):
    v = v.astype(np.uint32)
    i = v & 255
    return np.stack([i, i, i, v >> 8], -1).astype(np.uint8)


def _palette(pal, pf):
    if pal is None:
        return None
    v = np.frombuffer(pal[:len(pal) // 2 * 2], ">u2")
    return {0: _ia8, 1: _rgb565, 2: _rgb5a3}.get(pf, _rgb5a3)(v)


def gx_bild(fmt, w, h, data, pal=None, pf=2):
    """GX texture -> PIL RGBA (None if unknown / too short)"""
    if fmt not in BLOCK or w <= 0 or h <= 0 or w * h > 1 << 22:
        return None
    bw, bh, bpp = BLOCK[fmt]
    nx, ny = (w + bw - 1) // bw, (h + bh - 1) // bh
    nbytes = nx * ny * bw * bh * bpp // 8
    if len(data) < nbytes:
        return None
    raw = np.frombuffer(data[:nbytes], np.uint8)
    if fmt == 14:                                        # CMPR: 8x8 blocks of four 4x4 DXT1 sub-blocks
        s = raw.reshape(ny, nx, 2, 2, 8)
        c0 = s[..., 0].astype(np.uint16) << 8 | s[..., 1]
        c1 = s[..., 2].astype(np.uint16) << 8 | s[..., 3]
        a, b = _rgb565(c0).astype(np.int32), _rgb565(c1).astype(np.int32)
        mehr = (c0 > c1)[..., None]
        p2 = np.where(mehr, (2 * a + b) // 3, (a + b) // 2)
        p3 = np.where(mehr, (a + 2 * b) // 3, 0)
        p2[..., 3] = 255
        p3[..., 3] = np.where(mehr[..., 0], 255, 0)
        tab = np.stack([a, b, p2, p3], -2)                      # ny nx 2 2 4(colours) 4(rgba)
        bits = (s[..., 4].astype(np.uint32) << 24 | s[..., 5].astype(np.uint32) << 16 |
                s[..., 6].astype(np.uint32) << 8 | s[..., 7])
        idx = np.stack([(bits >> (30 - 2 * p)) & 3 for p in range(16)], -1)   # ny nx 2 2 16
        px = np.take_along_axis(tab, idx[..., None].astype(np.int64), -2)     # ny nx 2 2 16 4
        px = px.reshape(ny, nx, 2, 2, 4, 4, 4).transpose(0, 2, 4, 1, 3, 5, 6).reshape(ny * 8, nx * 8, 4)
        return Image.fromarray(px[:h, :w].astype(np.uint8), "RGBA")
    if fmt == 6:                                         # RGBA8: AR plane then GB plane per block
        blk = raw.reshape(ny * nx, 2, 16, 2)
        px = np.stack([blk[:, 0, :, 1], blk[:, 1, :, 0], blk[:, 1, :, 1], blk[:, 0, :, 0]], -1)
    else:
        if bpp == 4:
            v = np.stack([raw >> 4, raw & 15], -1).reshape(-1)
        elif bpp == 8:
            v = raw
        else:
            v = raw.view(">u2")
        v = v.reshape(ny * nx, bw * bh)
        if fmt == 0:
            i = (v * 17).astype(np.uint8)
            px = np.stack([i, i, i, np.full_like(i, 255)], -1)
        elif fmt == 1:
            px = np.stack([v, v, v, np.full_like(v, 255)], -1).astype(np.uint8)
        elif fmt == 2:
            i = ((v & 15) * 17).astype(np.uint8)
            px = np.stack([i, i, i, ((v >> 4) * 17).astype(np.uint8)], -1)
        elif fmt == 3:
            px = _ia8(v)
        elif fmt == 4:
            px = _rgb565(v)
        elif fmt == 5:
            px = _rgb5a3(v)
        else:                                            # 8 / 9 / 10: palette
            p = _palette(pal, pf)
            if p is None or not len(p):
                return None
            px = p[np.minimum(v.astype(np.int64), len(p) - 1)]
    px = px.reshape(ny, nx, bh, bw, 4).transpose(0, 2, 1, 3, 4).reshape(ny * bh, nx * bw, 4)
    return Image.fromarray(px[:h, :w].astype(np.uint8), "RGBA")


def bti(d, o=0):
    """BTI header at offset o (offsets relative to the header) -> image"""
    fmt, _a, w, h = struct.unpack_from(">BBHH", d, o)
    pf = d[o + 9]
    pc, po = struct.unpack_from(">HI", d, o + 0x0A)
    io = struct.unpack_from(">I", d, o + 0x1C)[0]
    pal = d[o + po:o + po + 2 * pc] if fmt in (8, 9, 10) and pc else None
    return gx_bild(fmt, w, h, d[o + io:], pal, pf)


def tpl(d):
    if d[:4] != b"\x00\x20\xaf\x30":
        return []
    n, to = struct.unpack_from(">II", d, 4)
    out = []
    for i in range(n):
        io, po = struct.unpack_from(">II", d, to + 8 * i)
        h, w, fmt, do = struct.unpack_from(">HHII", d, io)
        pal, pf = None, 2
        if po:
            pc, _u, _p, pf, pdo = struct.unpack_from(">HBBII", d, po)
            pal = d[pdo:pdo + 2 * pc]
        out.append(gx_bild(fmt, w, h, d[do:], pal, pf))
    return out


# ------------------------------------------------------------------ J3D
def _namen(d, o):
    n = struct.unpack_from(">H", d, o)[0]
    out = []
    for i in range(n):
        so = struct.unpack_from(">H", d, o + 4 + 4 * i + 2)[0]
        e = d.index(b"\0", o + so)
        out.append(d[o + so:e].decode("latin-1"))
    return out


def _abschnitte(d):
    n = struct.unpack_from(">I", d, 0x0C)[0]
    o, out = 0x20, {}
    for _ in range(n):
        if o + 8 > len(d):
            break
        tag, size = d[o:o + 4].decode("latin-1"), struct.unpack_from(">I", d, o + 4)[0]
        out[tag] = o
        if size <= 0:
            break
        o += size
    return out


def _mat(s, r, t):
    import math
    ax, ay, az = (v * math.pi / 32768.0 for v in r)
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    m = np.eye(4)
    m[:3, :3] = rz @ ry @ rx @ np.diag(s)
    m[:3, 3] = t
    return m


VTX_TYP = {0: ("B", 1), 1: ("b", 1), 2: ("H", 2), 3: ("h", 2), 4: ("f", 4)}


def j3d(d, tex_praefix=""):
    """BMD/BDL -> (tris [(texname, ((p, uv, rgba) x3))], {texname: image})"""
    if d[:4] != b"J3D2":
        return None
    ab = _abschnitte(d)
    for need in ("INF1", "VTX1", "SHP1", "JNT1", "DRW1"):
        if need not in ab:
            return None
    # ---- textures
    texturen, texnamen = {}, []
    if "TEX1" in ab:
        o = ab["TEX1"]
        n, ho, no = struct.unpack_from(">H2xII", d, o + 8)
        namen = _namen(d, o + no) if no else ["t%d" % i for i in range(n)]
        for i in range(n):
            nm = tex_praefix + re.sub(r"[^A-Za-z0-9_.-]", "_", namen[i] if i < len(namen) else "t%d" % i)
            texnamen.append(nm)
            if nm not in texturen:
                try:
                    texturen[nm] = bti(d, o + ho + 0x20 * i)
                except Exception:                    # noqa: BLE001
                    texturen[nm] = None
    # ---- materials: texture + colour
    mats = []
    if "MAT3" in ab:
        o = ab["MAT3"]
        n = struct.unpack_from(">H", d, o + 8)[0]
        offs = struct.unpack_from(">30I", d, o + 0x0C)
        eo, ro, co, to = offs[0], offs[1], offs[5], offs[15]
        remap = struct.unpack_from(">%dH" % n, d, o + ro)
        for i in range(n):
            e = o + eo + 0x14C * remap[i]
            ti = struct.unpack_from(">H", d, e + 0x84)[0]
            ci = struct.unpack_from(">H", d, e + 0x08)[0]
            tex = None
            if ti != 0xFFFF and to:
                k = struct.unpack_from(">H", d, o + to + 2 * ti)[0]
                tex = texnamen[k] if k < len(texnamen) else None
            col = tuple(d[o + co + 4 * ci:o + co + 4 * ci + 4]) if ci != 0xFFFF and co else (255, 255, 255, 255)
            mats.append((tex, col))
    # ---- joints
    o = ab["JNT1"]
    nj, eoj, roj = struct.unpack_from(">H2xII", d, o + 8)
    jremap = struct.unpack_from(">%dH" % nj, d, o + roj)
    lokal = []
    for i in range(nj):
        e = o + eoj + 0x40 * jremap[i]
        s = struct.unpack_from(">3f", d, e + 4)
        r = struct.unpack_from(">3h", d, e + 0x10)
        t = struct.unpack_from(">3f", d, e + 0x18)
        lokal.append(_mat(s, r, t))
    # ---- hierarchy (INF1): joint world matrices, material -> shape
    o = ab["INF1"]
    ho = struct.unpack_from(">I", d, o + 0x14)[0]
    welt = [None] * nj
    stapel, letzt_j, letzt_m = [], None, None
    j_eltern = []
    shape_mat = {}
    p = o + ho
    while True:
        typ, idx = struct.unpack_from(">HH", d, p)
        p += 4
        if typ == 0:
            break
        if typ == 1:
            stapel.append(letzt_j)
            j_eltern.append(letzt_m)
        elif typ == 2:
            letzt_j = stapel.pop() if stapel else None
            letzt_m = j_eltern.pop() if j_eltern else None
        elif typ == 0x10 and idx < nj:
            eltern = stapel[-1] if stapel else None
            welt[idx] = (welt[eltern] if eltern is not None and welt[eltern] is not None else np.eye(4)) @ lokal[idx]
            letzt_j = idx
        elif typ == 0x11:
            letzt_m = idx
        elif typ == 0x12:
            m = letzt_m
            if m is None:
                for x in reversed(j_eltern):
                    if x is not None:
                        m = x
                        break
            shape_mat[idx] = m
    welt = [w if w is not None else np.eye(4) for w in welt]
    # ---- draw matrices
    o = ab["DRW1"]
    nd, wo, do = struct.unpack_from(">H2xII", d, o + 8)
    gewichtet = d[o + wo:o + wo + nd]
    drw = struct.unpack_from(">%dH" % nd, d, o + do)
    drw_mat = [np.eye(4) if gewichtet[i] else welt[drw[i]] if drw[i] < nj else np.eye(4) for i in range(nd)]
    # ---- vertex arrays
    o = ab["VTX1"]
    fo = struct.unpack_from(">I", d, o + 8)[0]
    doffs = list(struct.unpack_from(">13I", d, o + 0x0C))
    vsize = struct.unpack_from(">I", d, o + 4)[0]
    fmt = {}
    p = o + fo
    while True:
        attr, cnt, ctyp, frac = struct.unpack_from(">IIIB", d, p)
        p += 16
        if attr == 0xFF:
            break
        fmt[attr] = (cnt, ctyp, frac)

    def array(slot, attr):
        if not doffs[slot] or attr not in fmt:
            return None
        start = o + doffs[slot]
        ende = o + min([x for x in doffs if x > doffs[slot]] + [vsize])
        cnt, ctyp, frac = fmt[attr]
        if attr in (11, 12):                               # colours
            if ctyp == 5:
                return np.frombuffer(d[start:ende - (ende - start) % 4], np.uint8).reshape(-1, 4)
            if ctyp == 1:
                a = np.frombuffer(d[start:ende - (ende - start) % 3], np.uint8).reshape(-1, 3)
                return np.concatenate([a, np.full((len(a), 1), 255, np.uint8)], 1)
            if ctyp == 2:
                a = np.frombuffer(d[start:ende - (ende - start) % 4], np.uint8).reshape(-1, 4).copy()
                a[:, 3] = 255
                return a
            if ctyp == 3:
                v = np.frombuffer(d[start:ende - (ende - start) % 2], ">u2").astype(np.uint32)
                return np.stack([(v >> 12 & 15) * 17, (v >> 8 & 15) * 17, (v >> 4 & 15) * 17, (v & 15) * 17], -1).astype(np.uint8)
            if ctyp == 0:
                return _rgb565(np.frombuffer(d[start:ende - (ende - start) % 2], ">u2"))
            return None
        n_comp = (3 if cnt else 2) if attr == 9 else (2 if cnt else 1) if attr >= 13 else 3
        ch, sz = VTX_TYP.get(ctyp, ("f", 4))
        n = (ende - start) // (sz * n_comp)
        a = np.frombuffer(d[start:start + n * sz * n_comp], ">" + ch).astype(np.float64).reshape(n, n_comp)
        if ctyp != 4:
            a = a / (1 << frac)
        if attr == 9 and n_comp == 2:
            a = np.concatenate([a, np.zeros((n, 1))], 1)
        if attr >= 13 and n_comp == 1:
            a = np.concatenate([a, np.zeros((n, 1))], 1)
        return a
    pos = array(0, 9)
    col = array(3, 11)
    uv0 = array(5, 13)
    if pos is None:
        return None
    # ---- shapes
    o = ab["SHP1"]
    ns = struct.unpack_from(">H", d, o + 8)[0]
    so_, sro, _sno, ao, mto, dlo, mdo, plo = struct.unpack_from(">8I", d, o + 0x0C)
    sremap = struct.unpack_from(">%dH" % ns, d, o + sro)
    tris = []
    for si in range(ns):
        e = o + so_ + 0x28 * sremap[si]
        pcount, attroff, firstmd, firstpk = struct.unpack_from(">HHHH", d, e + 2)
        attrs = []
        p = o + ao + attroff
        while True:
            a_, t_ = struct.unpack_from(">II", d, p)
            p += 8
            if a_ == 0xFF:
                break
            attrs.append((a_, t_))
        mi = shape_mat.get(si)
        tex, mcol = mats[mi] if mi is not None and mi < len(mats) else (None, (255, 255, 255, 255))
        mats_slots = [np.eye(4)] * 10
        for k in range(pcount):
            _u, mcount, mfirst = struct.unpack_from(">HHI", d, o + mdo + 8 * (firstmd + k))
            for sl in range(mcount):
                di = struct.unpack_from(">H", d, o + mto + 2 * (mfirst + sl))[0]
                if di != 0xFFFF and di < len(drw_mat):
                    mats_slots = mats_slots[:sl] + [drw_mat[di]] + mats_slots[sl + 1:]
            psize, poff = struct.unpack_from(">II", d, o + plo + 8 * (firstpk + k))
            q, qend = o + dlo + poff, o + dlo + poff + psize
            while q < qend:
                op = d[q]
                if op == 0:
                    break
                cnt = struct.unpack_from(">H", d, q + 1)[0]
                q += 3
                verts = []
                for _ in range(cnt):
                    v = {}
                    for a_, t_ in attrs:
                        if t_ == 1:
                            sz = 1 if a_ <= 8 else 0
                            v[a_] = d[q]
                            q += max(sz, 1)
                        elif t_ == 2:
                            v[a_] = d[q]
                            q += 1
                        elif t_ == 3:
                            v[a_] = struct.unpack_from(">H", d, q)[0]
                            q += 2
                    verts.append(v)
                prim = op & 0xF8
                if prim == 0x90:
                    folge = [(verts[i], verts[i + 1], verts[i + 2]) for i in range(0, cnt - 2, 3)]
                elif prim == 0x98:
                    folge = [((verts[i], verts[i + 1], verts[i + 2]) if i % 2 == 0 else (verts[i + 1], verts[i], verts[i + 2]))
                             for i in range(cnt - 2)]
                elif prim == 0xA0:
                    folge = [(verts[0], verts[i], verts[i + 1]) for i in range(1, cnt - 1)]
                elif prim == 0x80:
                    folge = [t for i in range(0, cnt - 3, 4) for t in ((verts[i], verts[i + 1], verts[i + 2]),
                                                                      (verts[i], verts[i + 2], verts[i + 3]))]
                else:
                    folge = []
                for tri in folge:
                    out = []
                    for v in tri:
                        pi = v.get(9)
                        if pi is None or pi >= len(pos):
                            break
                        m = mats_slots[v.get(0, 0) // 3] if 0 in v else mats_slots[0]
                        x, y, z = pos[pi]
                        pw = m[:3, :3] @ (x, y, z) + m[:3, 3]
                        ti = v.get(13)
                        uv = tuple(uv0[ti]) if (uv0 is not None and ti is not None and ti < len(uv0)) else (0.0, 0.0)
                        ci = v.get(11)
                        c = col[ci] if (col is not None and ci is not None and ci < len(col)) else (255, 255, 255, 255)
                        c = tuple(int(c[k]) * mcol[k] // 255 for k in range(4))
                        out.append(((float(pw[0]), float(pw[1]), float(pw[2])), (float(uv[0]), float(uv[1])), c))
                    if len(out) == 3:
                        tris.append((tex or "", tuple(out)))
    return tris, texturen


# ------------------------------------------------------------------ collision
def kol_bco(d):
    """Mario Kart Double Dash course collision (.bco, magic "0003"): triangles 0x24 bytes
    (u32 a, b, c; f32 d; ...; u8 surface at +0x16, u8 variant at +0x17), vertices f32x3.
    Surface (checked 2026-12-05 on Diddy/Donkey/Nokonoko/Rainbow): 1 road, 2 off-road, 10 fall-out zone
    (variant = respawn number), 15 water plane, 3/8/9/18/... special (boost, cannon, ...)"""
    if d[:4] != b"0003":
        return None
    to, vo, eo = struct.unpack_from(">III", d, 0x20)
    v = np.frombuffer(d[vo:eo - (eo - vo) % 12], ">f4").reshape(-1, 3)
    n = (vo - to) // 0x24
    t = np.frombuffer(d[to:to + n * 0x24], np.uint8).reshape(n, 0x24)
    idx = t[:, :12].copy().view(">u4").reshape(n, 3).astype(np.int64)
    attr = t[:, 0x16].astype(np.int32) << 8 | t[:, 0x17]
    ok = (idx < len(v)).all(1)
    return v[idx[ok]], attr[ok]


def kol_col(d):
    """Super Mario Sunshine map collision (.col): vertices f32x3, groups of 0x18 bytes
    (u16 surface, u16 triangle count, ..., u32 index offset) with u16x3 triangles"""
    nv, vo, ng, go = struct.unpack_from(">IIII", d, 0)
    if not (0 < nv < 1 << 20 and 0 < ng < 1 << 16 and vo + 12 * nv <= len(d)):
        return None
    v = np.frombuffer(d[vo:vo + 12 * nv], ">f4").reshape(nv, 3)
    tris, attr = [], []
    for i in range(ng):
        sf, nt, _f, _x, io = struct.unpack_from(">HHHHI", d, go + 0x18 * i)
        idx = np.frombuffer(d[io:io + 6 * nt], ">u2").reshape(nt, 3).astype(np.int64)
        tris.append(idx)
        attr.append(np.full(nt, sf, np.int32))
    idx, attr = np.concatenate(tris), np.concatenate(attr)
    ok = (idx < nv).all(1)
    return v[idx[ok]], attr[ok]


def kol_dzb(d):
    """Wind Waker room collision (.dzb): u32 vertex count/offset, triangle count/offset; triangles 10 bytes
    (u16 a, b, c, property, group)"""
    nv, vo, nt, to = struct.unpack_from(">IIII", d, 0)
    if not (0 < nv < 1 << 20 and vo + 12 * nv <= len(d) and to + 10 * nt <= len(d)):
        return None
    v = np.frombuffer(d[vo:vo + 12 * nv], ">f4").reshape(nv, 3)
    t = np.frombuffer(d[to:to + 10 * nt], ">u2").reshape(nt, 5).astype(np.int64)
    ok = (t[:, :3] < nv).all(1)
    return v[t[ok, :3]], t[ok, 3].astype(np.int32)


def kol_kcl(d):
    """KCL (Twilight Princess rooms): prisms 0x10 bytes (f32 height, u16 position, face normal, three edge
    normals, attribute); triangle corners from the prism (A = edge1 x face, B = edge2 x face)"""
    po, no, pro, oo = struct.unpack_from(">IIII", d, 0)
    if not (0 < po < no < pro < oo <= len(d)):
        return None
    pos = np.frombuffer(d[po:no - (no - po) % 12], ">f4").reshape(-1, 3).astype(np.float64)
    nrm = np.frombuffer(d[no:pro - (pro - no) % 12], ">f4").reshape(-1, 3).astype(np.float64)
    n = (oo - pro) // 0x10 - 1
    raw = d[pro + 0x10:pro + 0x10 + 0x10 * n]
    h = np.frombuffer(raw, ">f4").reshape(n, 4)[:, 0].astype(np.float64)
    ix = np.frombuffer(raw, ">u2").reshape(n, 8)[:, 2:].astype(np.int64)    # pos, fnrm, e1, e2, e3, attr
    ok = (ix[:, 0] < len(pos)) & (ix[:, 1:5] < len(nrm)).all(1)
    ix, h = ix[ok], h[ok]
    p, fn, e1, e2, e3 = pos[ix[:, 0]], nrm[ix[:, 1]], nrm[ix[:, 2]], nrm[ix[:, 3]], nrm[ix[:, 4]]
    ca, cb = np.cross(e1, fn), np.cross(e2, fn)
    with np.errstate(divide="ignore", invalid="ignore"):
        v2 = p + cb * (h / (cb * e3).sum(1))[:, None]
        v3 = p + ca * (h / (ca * e3).sum(1))[:, None]
    tri = np.stack([p, v2, v3], 1)
    gut = np.isfinite(tri).all((1, 2))
    return tri[gut].astype(np.float32), ix[gut, 5].astype(np.int32)


KOLLISION = {".bco": kol_bco, ".col": kol_col, ".dzb": kol_dzb, ".kcl": kol_kcl}


def kol_schreiben(out, name, tri, attr, quelle, key):
    """collision -> level <name>_kollision; material per surface type "kol_xxxx" (colour from the type)"""
    daten = []
    for t, a in zip(tri, attr):
        a = int(a)
        c = ((a * 97) % 200 + 55, (a * 57) % 200 + 55, (a * 31) % 200 + 55, 255)
        daten.append(("kol_%04x" % (a & 0xFFFF), 1, 0, tuple((tuple(map(float, p)), (0.0, 0.0), c) for p in t)))
    return export_level.write_level(daten, ["visible", "kollision"], os.path.join(out, name + "_kollision"), (),
                                    quelle + " kollision", units=key)


# ------------------------------------------------------------------ disc walk
STUFE = re.compile(r"(^|/)(map/map/map\.bmd|bdl/model\d*\.bdl|bmd[a-z]?/(room|model\d*)\.(bmd|bdl)|[^/]*_course\.bmd)$", re.I)


def dateien(files):
    """every file of the disc, archives opened: yields (archive name or '', inner path, bytes)"""
    for dp, _dn, fs in os.walk(files):
        for f in sorted(fs):
            p = os.path.join(dp, f)
            rel = os.path.relpath(p, files).replace("\\", "/")
            if f.lower().endswith((".thp", ".aw", ".afc", ".adp", ".dsp", ".ast", ".str", ".h4m", ".sfd")):
                continue
            try:
                d = open(p, "rb").read()
            except OSError:
                continue
            kopf = d[:4]
            if kopf == b"Yaz0" or kopf == b"RARC":
                try:
                    inhalt = rarc(d)
                except Exception:                     # noqa: BLE001
                    inhalt = None
                if inhalt is None:
                    try:
                        yield "", rel, entpacke(d)
                    except Exception:                 # noqa: BLE001
                        pass
                    continue
                for ip, idat in inhalt.items():
                    if idat[:4] in (b"Yaz0", b"RARC"):       # archives inside archives (Twilight Princess)
                        try:
                            inner = rarc(idat)
                        except Exception:             # noqa: BLE001
                            inner = None
                        if inner:
                            for ip2, d2 in inner.items():
                                yield rel + "/" + ip, ip2, d2
                            continue
                        idat = entpacke(idat)
                    yield rel, ip, idat
            else:
                yield "", rel, d


def kurz(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", re.sub(r"\.(szs|arc|bmd|bdl|bti|tpl|bco|col|dzb|kcl)$", "", s, flags=re.I))[:80]


def einlesen(files, key, melde=print):
    from model_library import write_archive_models
    out = os.path.join(LIB, "_" + key)
    mdir, tdir = os.path.join(out, "models"), os.path.join(out, "textures")
    os.makedirs(mdir, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    modelle_je_archiv, n_tex, n_mod, n_lvl, n_kol = {}, 0, 0, 0, 0
    index = {}
    for arch, ip, d in dateien(files):
        gruppe = kurz(arch or os.path.dirname(ip) or "disc")
        name = kurz(os.path.basename(ip))
        tdir_g = os.path.join(tdir, gruppe)
        k4 = d[:4]
        try:
            if k4 == b"J3D2" and d[4:8] in (b"bmd3", b"bdl4", b"bmd2"):
                praefix = gruppe + "__" + name + "__"
                r = j3d(d, praefix)
                if not r:
                    continue
                tris, texturen = r
                os.makedirs(tdir_g, exist_ok=True)
                for tn, im in texturen.items():
                    if im is not None:
                        im.save(os.path.join(tdir_g, tn + ".png"))
                        n_tex += 1
                if not tris:
                    continue
                if STUFE.search(ip):
                    lv = (gruppe + "_" + name)[:90]
                    daten = [(t, 0, 0, tri) for t, tri in tris]
                    bilder = [(n, im) for n, im in texturen.items() if im is not None]
                    meta = export_level.write_level(daten, ["visible"], os.path.join(out, lv), bilder,
                                                    "%s:%s/%s" % (key, arch, ip), units=key)
                    index[lv] = {"id": lv, "triangles": meta["triangles"]}
                    n_lvl += 1
                mats = sorted({t for t, _ in tris})
                mi = {m: i for i, m in enumerate(mats)}
                modelle_je_archiv.setdefault(gruppe, []).append(
                    (gruppe + "_" + name, {"materials": [{"texture": m if texturen.get(m) is not None else None} for m in mats],
                                           "meshes": [{"material": mi[t], "tris": [tri]} for t, tri in tris]}))
            elif os.path.splitext(ip.lower())[1] in KOLLISION:
                r = KOLLISION[os.path.splitext(ip.lower())[1]](d)
                if r is not None and len(r[0]):
                    lv = (gruppe + "_" + name)[:90]
                    meta = kol_schreiben(out, lv, r[0], r[1], "%s:%s/%s" % (key, arch, ip), key)
                    index[lv + "_kollision"] = {"id": lv + "_kollision", "triangles": meta["triangles"]}
                    n_kol += 1
            elif ip.lower().endswith(".bti") and len(d) > 0x20:
                im = bti(d)
                if im is not None:
                    os.makedirs(tdir_g, exist_ok=True)
                    im.save(os.path.join(tdir_g, gruppe + "__" + name + ".png"))
                    n_tex += 1
            elif k4 == b"\x00\x20\xaf\x30":
                for i, im in enumerate(tpl(d)):
                    if im is not None:
                        os.makedirs(tdir_g, exist_ok=True)
                        im.save(os.path.join(tdir_g, "%s__%s_%d.png" % (gruppe, name, i)))
                        n_tex += 1
        except Exception as ex:                       # noqa: BLE001 - one broken file must not stop the disc
            melde("  %s/%s: übersprungen (%s)" % (arch, ip, ex))
    for gruppe, ms in modelle_je_archiv.items():
        n_mod += write_archive_models(os.path.join(mdir, gruppe), ms)
    json.dump(index, open(os.path.join(out, "index.json"), "w"), indent=1)
    melde("  %d Orte, %d Kollisionen, %d Modelle, %d Texturen" % (n_lvl, n_kol, n_mod, n_tex))


if __name__ == "__main__":
    einlesen(sys.argv[1], sys.argv[2])
