"""Grezzo formats of the 3DS Zelda remakes (Ocarina of Time 3D, Majora's Mask 3D).

LzS (compression), ZAR / GAR (archives), ZSI (scenes and rooms: the room mesh is an embedded CMB),
CMB (models with their textures), CTXB (texture packs). Textures are PICA200 like CGFX (ctr.pica_bild).
Field notes: noclip.website (src/OcarinaOfTime3D), checked on the games' data.

Rooms (ZSI with a mesh) become places; Hyrule Field = scene/spot00_0_info.zsi (OoT3D),
Termina Field = scenes/z2_00keikoku_0_info.zsi (MM3D). Same coordinates as the N64 originals.
The scene collision (ZSI command 0x03, 2026-12-17) is read like the N64 one, little endian: header min/max
(6 x i16), numVerts, numPolys, numSurfaceTypes, numCams, numWaterboxes (5 x u16, pad), then offsets (+0x10) of
vertices (3 x i16), polygons (20 bytes: type, a, b, c (& 0x1FFF), pad, normal, dist), surface types, ...
-> <scene>_kollision, material kol_<polygon type index>. OoT3D Hyrule Field 3754 polygons (N64 1579, remodelled,
same bounds), MM3D Termina Field 2914 (N64 1685).
"""
import math
import os
import struct

import importlib.util

import numpy as np

_spec = importlib.util.spec_from_file_location("import_module_ctr_fuer_grezzo",
                                               os.path.join(os.path.dirname(os.path.abspath(__file__)), "ctr.py"))
ctr = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ctr)                              # PICA200 texture decoder of the CGFX module

NAME = "3DS Grezzo (ZSI/CMB/CTXB, Zelda 3D)"
PRIO = 40

# GL texture format -> ctr.pica_bild format number
GL_FMT = {0x675A: 12, 0x675B: 13, 0x14016754: 1, 0x14016752: 0, 0x80336752: 4, 0x80346752: 2, 0x83636754: 3,
          0x14016756: 8, 0x67616756: 11, 0x14016757: 7, 0x67616757: 10, 0x14016758: 5, 0x67606758: 9,
          0x14016759: 6}
GL_TYP = {0x1400: "i1", 0x1401: "u1", 0x1402: "<i2", 0x1403: "<u2", 0x1404: "<i4", 0x1405: "<u4", 0x1406: "<f4"}


# ------------------------------------------------------------------ LzS
def lzs(d):
    if d[:4] != b"LzS\x01":
        return d
    n = struct.unpack_from("<I", d, 8)[0]
    ring = bytearray(4096)
    r = 4078
    out = bytearray()
    p, ende = 0x10, len(d)
    while len(out) < n and p < ende:
        fl = d[p]
        p += 1
        for b in range(8):
            if len(out) >= n or p >= ende:
                break
            if fl >> b & 1:
                c = d[p]
                p += 1
                out.append(c)
                ring[r] = c
                r = (r + 1) & 4095
            else:
                if p + 1 >= ende:
                    break
                b0, b1 = d[p], d[p + 1]
                p += 2
                o = b0 | ((b1 & 0xF0) << 4)
                for k in range((b1 & 0xF) + 3):
                    c = ring[(o + k) & 4095]
                    out.append(c)
                    ring[r] = c
                    r = (r + 1) & 4095
    return bytes(out)


# ------------------------------------------------------------------ ZAR / GAR
def zar(d):
    gar = d[:4] == b"GAR\x02"
    nf = struct.unpack_from("<H", d, 0x0A)[0]
    ft, dt = struct.unpack_from("<II", d, 0x10)
    out = {}
    for i in range(nf):
        e = ft + i * (12 if gar else 8)
        size = struct.unpack_from("<I", d, e)[0]
        no = struct.unpack_from("<I", d, e + (8 if gar else 4))[0]
        name = d[no:no + 0xFF].split(b"\0")[0].decode("latin-1") or "datei%d" % i
        do = struct.unpack_from("<I", d, dt + 4 * i)[0]
        if 0 < do < len(d) and size:
            out[name] = d[do:do + size]
    return out


# ------------------------------------------------------------------ textures
def tex_kette(d, tex, daten):
    """'tex ' chunk -> [(name, PIL image or None)]; daten = start of the texture data block (None: external)"""
    n = struct.unpack_from("<I", d, tex + 8)[0]
    out = []
    for i in range(n):
        e = tex + 0x0C + 0x24 * i
        size, _ml, _etc, _cube, w, h, fmt, do = struct.unpack_from("<IHBBHHII", d, e)
        name = d[e + 0x14:e + 0x24].split(b"\0")[0].decode("latin-1")
        im = None
        if daten is not None and fmt in GL_FMT:
            im = ctr.pica_bild(GL_FMT[fmt], w, h, d[daten + do:daten + do + size])
        out.append((name, im))
    return out


def ctxb(d):
    tex, daten = struct.unpack_from("<II", d, 0x10)
    return tex_kette(d, tex, daten)


# ------------------------------------------------------------------ CMB
def _matrix(s, r, t):
    cx, sx = math.cos(r[0]), math.sin(r[0])
    cy, sy = math.cos(r[1]), math.sin(r[1])
    cz, sz = math.cos(r[2]), math.sin(r[2])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = rz @ ry @ rx @ np.diag(s)
    m[:3, 3] = t
    return m


def _knochen(d, o, skl, mm):
    if not skl:
        return [np.eye(4)]
    n = struct.unpack_from("<I", d, o + skl + 8)[0]
    st = 0x2C if mm else 0x28
    lokal, eltern = [], []
    for i in range(n):
        b = o + skl + 0x10 + st * i
        _bid, par = struct.unpack_from("<hh", d, b)
        v = struct.unpack_from("<9f", d, b + 4)
        lokal.append(_matrix(v[0:3], v[3:6], v[6:9]))
        eltern.append(par)
    welt = [None] * n
    for i in range(n):
        kette, j = [], i
        while 0 <= j < n and welt[j] is None and j not in kette:
            kette.append(j)
            j = eltern[j]
        for k in reversed(kette):
            p = eltern[k]
            welt[k] = (welt[p] if 0 <= p < n and welt[p] is not None else np.eye(4)) @ lokal[k]
    return welt or [np.eye(4)]


def cmb(d, o=0, tex_key=lambda n: n, textur=None):
    """CMB at offset o -> parts [(texture key, P, UV, C)]; textur(name, img) stores embedded textures"""
    if d[o:o + 4] != b"cmb ":
        return []
    ver = struct.unpack_from("<I", d, o + 8)[0]
    mm = ver >= 0x0A
    t = list(struct.unpack_from("<9I", d, o + 0x24))
    if mm:
        t.pop(1)                                            # 'qtrs'
    skl, mats, tex, sklm, _luts, vatr, ib, td = t[:8]
    texs = tex_kette(d, o + tex, o + td if td else None)
    if textur:
        for n, im in texs:
            if im is not None:
                textur(n, im)
    nmat = struct.unpack_from("<I", d, o + mats + 8)[0]
    mst = 0x16C if mm else 0x15C
    mat_tex, mat_uv = [], []
    for i in range(nmat):
        m = o + mats + 0x0C + mst * i
        ti = struct.unpack_from("<h", d, m + 0x10)[0]
        nb = struct.unpack_from("<I", d, m + 8)[0]
        mat_tex.append(texs[ti][0] if nb and 0 <= ti < len(texs) else None)
        src, = struct.unpack_from("<B", d, m + 0x58)
        ss, st, ts, tt = struct.unpack_from("<4f", d, m + 0x58 + 4)
        mat_uv.append((src, ss, st, ts, tt))
    welt = _knochen(d, o, skl, mm)
    nva = 9 if mm else 8
    va = o + vatr
    puffer = [struct.unpack_from("<II", d, va + 0x0C + 8 * i) for i in range(nva)]
    # attribute slots: pos, nrm, [tan], col, uv0, uv1, uv2, bidx, bw
    slot = {"pos": 0, "col": 3 if mm else 2, "uv": 4 if mm else 3, "bidx": 7 if mm else 6}
    kompo = {"pos": 3, "col": 4, "uv": 2}
    sh = o + sklm
    mshs = sh + struct.unpack_from("<I", d, sh + 8)[0]
    shp = sh + struct.unpack_from("<I", d, sh + 0x0C)[0]
    nshp = struct.unpack_from("<I", d, shp + 8)[0]
    sepds = [shp + struct.unpack_from("<H", d, shp + 0x10 + 2 * i)[0] for i in range(nshp)]
    nmesh = struct.unpack_from("<I", d, mshs + 8)[0]
    est = 0x0C if mm else 0x04
    parts = []
    for i in range(nmesh):
        si, mi = struct.unpack_from("<HB", d, mshs + 0x10 + est * i)
        if si >= len(sepds):
            continue
        sp = sepds[si]
        nprms, flags = struct.unpack_from("<HH", d, sp + 8)
        farbe = bool(flags & (8 if mm else 4))

        def attr(name, k):
            a = sp + 0x24 + 0x1C * slot[name]
            start, scale, typ, mode = struct.unpack_from("<IfHH", d, a)
            if mode == 1 or typ not in GL_TYP:
                return None, np.array(struct.unpack_from("<4f", d, a + 0x0C)[:k])
            size, off = puffer[slot[name]]
            dt = np.dtype(GL_TYP[typ])
            roh = d[va + off + start:va + off + size]
            n = len(roh) // (dt.itemsize * k)
            return np.frombuffer(roh[:n * dt.itemsize * k], dt).reshape(n, k).astype(np.float64) * scale, None

        P, _ = attr("pos", 3)
        if P is None:
            continue
        UV, uv_fest = attr("uv", 2)
        C, c_fest = attr("col", 4) if farbe else (None, None)
        bdim_off = sp + 0x24 + 0x1C * nva
        bdim = struct.unpack_from("<H", d, bdim_off)[0]
        prms_off = bdim_off + 4
        for k in range(nprms):
            pr = sp + struct.unpack_from("<H", d, prms_off + 2 * k)[0]
            skin, ntab = struct.unpack_from("<HH", d, pr + 0x0C)
            tab_p, prm_p = struct.unpack_from("<II", d, pr + 0x10)
            tab = struct.unpack_from("<%dH" % ntab, d, pr + tab_p) if ntab else (0,)
            prm = pr + prm_p
            ityp, = struct.unpack_from("<H", d, prm + 0x10)
            cnt, ioff = struct.unpack_from("<HH", d, prm + 0x14)
            idt = "u1" if ityp == 0x1401 else "<u2"
            sz = 1 if ityp == 0x1401 else 2
            ii = np.frombuffer(d[o + ib + ioff * 2:o + ib + ioff * 2 + cnt * sz], idt).astype(np.int64)
            T = ii[:len(ii) // 3 * 3].reshape(-1, 3)
            T = T[(T < len(P)).all(1)]
            if not len(T):
                continue
            Q = P.copy()
            if skin == 0 or skin == 1:                      # vertices in bone space
                if skin == 1 and bdim:
                    BI, _ = attr("bidx", bdim)
                    bi = np.zeros(len(P), int)
                    if BI is not None:                      # the index buffer may be shorter / longer
                        n_ = min(len(BI), len(P))
                        bi[:n_] = BI[:n_, 0].astype(int)
                else:
                    bi = np.zeros(len(P), int)
                for b in np.unique(bi[np.unique(T)]):
                    j = tab[b] if b < len(tab) else 0
                    M = welt[j] if j < len(welt) else np.eye(4)
                    w = bi == b
                    Q[w] = Q[w] @ M[:3, :3].T + M[:3, 3]
            name = mat_tex[mi] if mi < len(mat_tex) else None
            if UV is not None and len(UV) >= len(P):
                src, ss, st, ts, tt = mat_uv[mi] if mi < len(mat_uv) else (0, 1, 1, 0, 0)
                uv = UV[:len(P)].copy()
                uv[:, 0] = uv[:, 0] * (ss or 1) + ts
                uv[:, 1] = uv[:, 1] * (st or 1) + tt
                uvt = uv[T]
            else:
                uvt = np.zeros((len(T), 3, 2)) + (uv_fest[:2] if uv_fest is not None else 0)
            # v stays: CMB uses image rows top down after pica_bild flips the PICA data (checked: Hyrule atlas)
            if C is not None and len(C) >= len(P):
                cc = C[T]
            elif c_fest is not None and farbe:
                cc = np.broadcast_to(c_fest, (len(T), 3, 4))
            else:
                cc = np.ones((len(T), 3, 4))
            col = np.clip(cc * (255.0 if cc.max() <= 1.01 else 1.0), 0, 255).astype(np.uint8)
            parts.append((tex_key(name) if name else "", Q[T], uvt, col))
    return parts


# ------------------------------------------------------------------ ZSI
def zsi_cmbs(d):
    """room ZSI -> offsets of the embedded CMBs (opaque, translucent) of the main setup"""
    base, p, out = 0x10, 0x10, []
    while p + 8 <= len(d):
        c1, c2 = struct.unpack_from(">I", d, p)[0], struct.unpack_from("<I", d, p + 4)[0]
        cid = c1 >> 24
        if cid == 0x14:
            break
        if cid == 0x0A and base + c2 + 8 <= len(d):
            mh = base + c2
            kopf = struct.unpack_from(">I", d, mh)[0]
            typ, n = kopf >> 24, (kopf >> 16) & 0xFF
            ent = base + struct.unpack_from("<I", d, mh + 4)[0]
            if typ == 2:
                for i in range(n):
                    e = ent + 0x10 * i
                    for x in struct.unpack_from("<II", d, e + 8):
                        if x and d[base + x:base + x + 4] == b"cmb ":
                            out.append(base + x)
        p += 8
    return out


def zsi_kollision(d):
    """scene ZSI -> (triangles [n, 3, 3], polygon type) of command 0x03, or None"""
    p = 0x10
    while p + 8 <= len(d):
        c1, c2 = struct.unpack_from(">I", d, p)[0], struct.unpack_from("<I", d, p + 4)[0]
        cid = c1 >> 24
        if cid == 0x14:
            return None
        if cid == 0x03 and 0x10 + c2 + 0x2C <= len(d):
            h = 0x10 + c2
            nv, npl = struct.unpack_from("<2H", d, h + 12)
            vp, pp = struct.unpack_from("<2I", d, h + 24)
            if not nv or not npl or 0x10 + pp + 20 * npl > len(d) or 0x10 + vp + 6 * nv > len(d):
                return None
            v = np.frombuffer(d, "<i2", nv * 3, 0x10 + vp).reshape(nv, 3).astype(np.float32)
            pl = np.frombuffer(d, "<u2", npl * 10, 0x10 + pp).reshape(npl, 10)
            idx = (pl[:, 1:4] & 0x1FFF).astype(np.int64)
            ok = (idx < nv).all(1)
            return v[idx[ok]], pl[ok, 0].astype(np.int64)
        p += 8
    return None


# ------------------------------------------------------------------ module
def erkenne(name, d):
    k = d[:4]
    return k in (b"LzS\x01", b"ZAR\x01", b"GAR\x02", b"cmb ", b"ctxb") or (k[:3] == b"ZSI" and k[3] in (1, 9))


def lesen(name, d, ctx):
    k = d[:4]
    basis = os.path.basename(name).rsplit(".", 1)[0]
    if k == b"LzS\x01":
        return ctx.datei(name[:-4] if name.lower().endswith(".lzs") else name, lzs(d))
    if k in (b"ZAR\x01", b"GAR\x02"):
        for n, data in zar(d).items():
            ctx.datei(name + "/" + n, data)
        return
    if k == b"ctxb":
        for n, im in ctxb(d):
            ctx.textur(n, im)
        return
    if k == b"cmb ":
        ctx.modell(basis, cmb(d, 0, ctx.tex_schluessel, ctx.textur))
        return
    teile = []
    for o in zsi_cmbs(d):
        teile += cmb(d, o, ctx.tex_schluessel, ctx.textur)
    if teile:                                               # a room: becomes a place
        ctx.modell(basis, teile, ort=True)
    k = zsi_kollision(d)
    if k is not None and len(k[0]):                         # a scene: its collision (2026-12-17)
        ctx.kollision(basis, k[0], k[1])
