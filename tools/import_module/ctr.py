"""Nintendo 3DS models and textures: CGFX (.bcres / .bcmdl / .bctex, magic "CGFX"), PICA200 textures
(RGBA8, RGB8, RGBA5551, RGB565, RGBA4, LA8, HILO8, L8, A8, LA4, L4, A4, ETC1, ETC1A4; 8x8 tiles in
Z order, stored bottom row first), CLIM / FLIM layout images (.bclim).

CGFX: little endian, every pointer relative to its own position. DATA block = 16 dictionaries
(models, textures, ...). Model (CMDL): meshes (shape + material), shapes (sub meshes -> faces -> index
lists, interleaved vertex buffers with scale per attribute), materials (texture mappers -> texture
reference by name)."""
import os
import re
import struct

import numpy as np
from PIL import Image

NAME = "3DS CGFX (Modelle/Texturen)"
PRIO = 50

ORT = re.compile(r"(^|/)(course|stage|field|map|bg|grd_|land|level|room|scene|area|world)[^/]*$", re.I)
GRUPPE_ORT = re.compile(r"(^|_)(course|stage|field|map|bg|land|level|room|scene|area|world)", re.I)
NICHT_ORT = re.compile(r"(_perm|minimap|sky|vr_|icon|_ui)", re.I)
LICHT = re.compile(r"(kage|shadow|_shd|lightmap|_lm\b|^lm_|light|ambient|spec|^env|_env|refl|^ref_|_nrm|normal|"
                   r"_n$|_nml|Env\d*$|_ind\b|^ind_|glow|mask|noise|toon|lut)", re.I)


# ------------------------------------------------------------------ PICA200 textures
def _morton8():
    m = np.zeros(64, np.int64)
    for i in range(64):
        x = (i & 1) | (i >> 1 & 2) | (i >> 2 & 4)
        y = (i >> 1 & 1) | (i >> 2 & 2) | (i >> 3 & 4)
        m[i] = y * 8 + x
    return m


MORTON = _morton8()
BPP = {0: 32, 1: 24, 2: 16, 3: 16, 4: 16, 5: 16, 6: 16, 7: 8, 8: 8, 9: 8, 10: 4, 11: 4, 12: 4, 13: 8}
ETC_TAB = np.array([[2, 8, -2, -8], [5, 17, -5, -17], [9, 29, -9, -29], [13, 42, -13, -42], [18, 60, -18, -60],
                    [24, 80, -24, -80], [33, 106, -33, -106], [47, 183, -47, -183]], np.int32)


def _etc1(blocks):
    """blocks: uint64 big-endian words [n] -> pixels [n, 4(x), 4(y), 3]"""
    w = blocks.astype(np.uint64)

    def bits(lo, n):
        return ((w >> np.uint64(lo)) & np.uint64((1 << n) - 1)).astype(np.int32)
    diff, flip = bits(33, 1), bits(32, 1)
    cw1, cw2 = bits(37, 3), bits(34, 3)
    r1i, r2i, g1i, g2i, b1i, b2i = bits(60, 4), bits(56, 4), bits(52, 4), bits(48, 4), bits(44, 4), bits(40, 4)

    def d3(v):
        return np.where(v >= 4, v - 8, v)
    r1d, g1d, b1d = bits(59, 5), bits(51, 5), bits(43, 5)
    r2d, g2d, b2d = r1d + d3(bits(56, 3)), g1d + d3(bits(48, 3)), b1d + d3(bits(40, 3))

    def e5(v):
        v = np.clip(v, 0, 31)
        return (v << 3) | (v >> 2)
    dm = diff.astype(bool)
    c1 = np.stack([np.where(dm, e5(r1d), r1i * 17), np.where(dm, e5(g1d), g1i * 17), np.where(dm, e5(b1d), b1i * 17)], -1)
    c2 = np.stack([np.where(dm, e5(r2d), r2i * 17), np.where(dm, e5(g2d), g2i * 17), np.where(dm, e5(b2d), b2i * 17)], -1)
    lo32 = (w & np.uint64(0xFFFFFFFF)).astype(np.uint32)
    out = np.zeros((len(w), 4, 4, 3), np.int32)
    for x in range(4):
        for y in range(4):
            i = x * 4 + y
            idx = ((lo32 >> np.uint32(16 + i)) & 1) * 2 + ((lo32 >> np.uint32(i)) & 1)
            zweit = np.where(flip.astype(bool), y >= 2, x >= 2)
            cw = np.where(zweit, cw2, cw1)
            base = np.where(zweit[:, None], c2, c1)
            mod = ETC_TAB[cw, idx.astype(np.int64)]
            out[:, x, y] = np.clip(base + mod[:, None], 0, 255)
    return out


def pica_bild(fmt, w, h, data):
    """PICA200 texture -> PIL RGBA (upright) or None"""
    if fmt not in BPP or w <= 0 or h <= 0 or w % 8 or h % 8 or w * h > 1 << 24:
        return None
    n = w * h * BPP[fmt] // 8
    if len(data) < n:
        return None
    raw = np.frombuffer(data[:n], np.uint8)
    tiles = (w // 8) * (h // 8)
    if fmt in (12, 13):
        blk = 16 if fmt == 13 else 8
        b = raw.reshape(tiles * 4, blk)
        farbe = b[:, -8:][:, ::-1].copy().view(">u8").reshape(-1)      # little endian -> big endian word
        px = _etc1(farbe)                                                # n,4x,4y,3
        if fmt == 13:
            a = b[:, :8].copy().view("<u8").reshape(-1)
            al = np.stack([((a >> np.uint64(4 * i)) & np.uint64(15)).astype(np.int32) * 17 for i in range(16)], -1)
            al = al.reshape(-1, 4, 4)                                   # n, x, y
        else:
            al = np.full(px.shape[:3], 255, np.int32)
        rgba = np.concatenate([px, al[..., None]], -1).transpose(0, 2, 1, 3)   # n, y, x, 4
        rgba = rgba.reshape(tiles, 2, 2, 4, 4, 4)                       # tile, by, bx, y, x
        rgba = rgba.transpose(0, 1, 3, 2, 4, 5).reshape(tiles, 8, 8, 4)
    else:
        if BPP[fmt] == 4:
            v = np.stack([raw & 15, raw >> 4], -1).reshape(-1).astype(np.int32)
        elif BPP[fmt] == 8:
            v = raw.astype(np.int32)
        elif BPP[fmt] == 16:
            v = raw.view("<u2").astype(np.int32)
        else:
            v = raw
        if fmt == 0:
            p = raw.reshape(-1, 4)[:, ::-1]
        elif fmt == 1:
            p = np.concatenate([raw.reshape(-1, 3)[:, ::-1], np.full((w * h, 1), 255, np.uint8)], 1)
        elif fmt == 2:
            p = np.stack([(v >> 11 & 31) * 255 // 31, (v >> 6 & 31) * 255 // 31, (v >> 1 & 31) * 255 // 31, (v & 1) * 255], -1)
        elif fmt == 3:
            p = np.stack([(v >> 11 & 31) * 255 // 31, (v >> 5 & 63) * 255 // 63, (v & 31) * 255 // 31, np.full_like(v, 255)], -1)
        elif fmt == 4:
            p = np.stack([(v >> 12 & 15) * 17, (v >> 8 & 15) * 17, (v >> 4 & 15) * 17, (v & 15) * 17], -1)
        elif fmt == 5:
            p = np.stack([v >> 8, v >> 8, v >> 8, v & 255], -1)
        elif fmt == 6:
            p = np.stack([v & 255, v >> 8, np.full_like(v, 255), np.full_like(v, 255)], -1)
        elif fmt == 7:
            p = np.stack([v, v, v, np.full_like(v, 255)], -1)
        elif fmt == 8:
            p = np.stack([np.full_like(v, 255)] * 3 + [v], -1)
        elif fmt == 9:
            p = np.stack([(v >> 4) * 17] * 3 + [(v & 15) * 17], -1)
        elif fmt == 10:
            p = np.stack([v * 17] * 3 + [np.full_like(v, 255)], -1)
        else:
            p = np.stack([np.full_like(v, 255)] * 3 + [v * 17], -1)
        p = np.asarray(p, np.int32).reshape(tiles, 64, 4)
        rgba = np.zeros((tiles, 64, 4), np.int32)
        rgba[:, MORTON] = p
        rgba = rgba.reshape(tiles, 8, 8, 4)
    img = rgba.reshape(h // 8, w // 8, 8, 8, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)[::-1], "RGBA")


# ------------------------------------------------------------------ CGFX
class _C:
    def __init__(self, d):
        self.d = d

    def u32(self, p):
        return struct.unpack_from("<I", self.d, p)[0]

    def rel(self, p):
        v = struct.unpack_from("<i", self.d, p)[0]
        return p + v if v else 0

    def cs(self, p):
        if not p or p >= len(self.d):
            return ""
        return self.d[p:self.d.index(b"\0", p)].decode("latin-1")

    def liste(self, p_count, p_ptr):
        n, base = self.u32(p_count), self.rel(p_ptr)
        return [self.rel(base + 4 * i) for i in range(n)] if base and n < 100000 else []

    def dic(self, p):
        if not p or self.d[p:p + 4] != b"DICT":
            return []
        n = self.u32(p + 8)
        return [(self.cs(self.rel(p + 0x1C + 16 * i + 8)), self.rel(p + 0x1C + 16 * i + 12)) for i in range(n)]


def cgfx_inhalt(d):
    c = _C(d)
    hl = struct.unpack_from("<H", d, 6)[0]
    if d[hl:hl + 4] != b"DATA":
        return c, [], []
    modelle = c.dic(c.rel(hl + 12)) if c.u32(hl + 8) else []
    texturen = c.dic(c.rel(hl + 20)) if c.u32(hl + 16) else []
    return c, modelle, texturen


def txob(c, t):
    """image texture -> (name, PIL image)"""
    d = c.d
    name = c.cs(c.rel(t + 0x0C))
    h, w = c.u32(t + 0x18), c.u32(t + 0x1C)
    fmt = c.u32(t + 0x34)
    size, ptr = c.u32(t + 0x44), c.rel(t + 0x48)
    if not ptr or c.u32(t + 0x3C) != h or c.u32(t + 0x40) != w:       # other layout: search the size fields
        for o in range(0x30, 0x60, 4):
            if c.u32(t + o) == h and c.u32(t + o + 4) == w and o + 12 < 0x70:
                fmt, size, ptr = c.u32(t + o - 8), c.u32(t + o + 8), c.rel(t + o + 12)
                break
    return name, pica_bild(fmt, w, h, d[ptr:ptr + size]) if ptr else None


def _mat_texturen(c, m, ende):
    """texture names of a material's mappers, in mapper order"""
    d, out = c.d, []
    for k in range(0, min(ende - m, 0x800) if ende > m else 0x600, 4):
        t = c.rel(m + k)
        if not (0 < t < len(d) - 0x20):
            continue
        t2 = c.rel(t + 8)
        if 0 < t2 < len(d) - 0x20 and d[t2 + 4:t2 + 8] == b"TXOB":
            n = c.cs(c.rel(t2 + 0x18)) or c.cs(c.rel(t2 + 0x0C))
            out.append(n)
            if len(out) == 3:
                break
        elif out:
            break
    return out


FMT = {0x1400: "i1", 0x1401: "u1", 0x1402: "<i2", 0x1403: "<u2", 0x1406: "<f4", 0: "i1", 1: "u1", 2: "<i2", 3: "<f4"}


def _vertices(c, shp):
    """shape -> {usage: array [n, k]}"""
    d = c.d
    out = {}
    off = np.array(struct.unpack_from("<3f", d, shp + 0x20))
    for vb in c.liste(shp + 0x38, shp + 0x3C):
        typ = c.u32(vb)
        if typ == 0x40000002:                                  # interleaved
            slen, sp, stride = c.u32(vb + 0x14), c.rel(vb + 0x18), c.u32(vb + 0x24)
            if not sp or not stride:
                continue
            n = slen // stride
            raw = np.frombuffer(d[sp:sp + n * stride], np.uint8).reshape(n, stride)
            for a in c.liste(vb + 0x28, vb + 0x2C):
                use = c.u32(a + 4)
                f, k, sc, o = c.u32(a + 0x24), c.u32(a + 0x28), struct.unpack_from("<f", d, a + 0x2C)[0], c.u32(a + 0x30)
                dt = np.dtype(FMT.get(f, "<f4"))
                if not 0 < k <= 4 or o + k * dt.itemsize > stride:
                    continue
                v = raw[:, o:o + k * dt.itemsize].copy().view(dt).reshape(n, k).astype(np.float64) * sc
                out[use] = v
        elif typ == 0x80000000 or typ == 0x40000001:            # fixed attribute (one value for all)
            use = c.u32(vb + 4)
            try:
                k = c.u32(vb + 0x28)
                sc = struct.unpack_from("<f", d, vb + 0x2C)[0]
                vals = struct.unpack_from("<%df" % min(k, 4), d, vb + 0x34) if 0 < k <= 4 else None
                if vals:
                    out.setdefault(("fest", use), np.array(vals) * (sc or 1))
            except struct.error:
                pass
    if 0 in out:
        p = out[0]
        if p.shape[1] == 3:
            out[0] = p + off
    return out


def cmdl(c, m, tex_key, grau=lambda n: None):
    """model -> parts [(texture key, P, UV, C)]"""
    d = c.d
    meshes = c.liste(m + 0xB4, m + 0xB8)
    mats = c.dic(c.rel(m + 0xC0))
    shapes = c.liste(m + 0xC4, m + 0xC8)
    mat_ende = sorted(x[1] for x in mats) + [len(d)]
    mat_tex = []
    for _n, mo in mats:
        lagen = _mat_texturen(c, mo, mat_ende[mat_ende.index(mo) + 1])
        kand = [k for k, t in enumerate(lagen) if not LICHT.search(t)] or list(range(len(lagen)))
        bunt = [k for k in kand if grau(lagen[k]) is False]
        k = (bunt or kand or [0])[0]
        mat_tex.append((lagen[k], k) if lagen else (None, 0))
    parts = []
    for me in meshes:
        si, mi = c.u32(me + 0x18), c.u32(me + 0x1C)
        if si >= len(shapes):
            continue
        shp = shapes[si]
        v = _vertices(c, shp)
        if 0 not in v:
            continue
        P = v[0][:, :3] if v[0].shape[1] >= 3 else np.concatenate([v[0], np.zeros((len(v[0]), 1))], 1)
        tex, k = mat_tex[mi] if mi < len(mat_tex) else (None, 0)
        uv = v.get(4 + k, v.get(4))
        col = v.get(3)
        idx = []
        for sm in c.liste(shp + 0x2C, shp + 0x30):
            for fc in c.liste(sm + 0x0C, sm + 0x10):
                for fd in c.liste(fc, fc + 4):
                    f, prim, cnt, ip = c.u32(fd), d[fd + 4], c.u32(fd + 8), c.rel(fd + 0x0C)
                    if not ip or cnt > 1 << 22:
                        continue
                    ii = np.frombuffer(d[ip:ip + (cnt & ~1 if f == 0x1403 else cnt)], "<u2" if f == 0x1403 else "u1").astype(np.int64)  # cnt = Bytes
                    if prim == 0:
                        t = ii[:len(ii) // 3 * 3].reshape(-1, 3)
                    elif prim == 1:
                        t = np.array([(ii[i], ii[i + 1], ii[i + 2]) if i % 2 == 0 else (ii[i + 1], ii[i], ii[i + 2])
                                      for i in range(len(ii) - 2)], np.int64).reshape(-1, 3)
                    else:
                        t = np.array([(ii[0], ii[i], ii[i + 1]) for i in range(1, len(ii) - 1)], np.int64).reshape(-1, 3)
                    idx.append(t)
        if not idx:
            continue
        T = np.concatenate(idx)
        T = T[(T < len(P)).all(1)]
        if not len(T):
            continue
        UV = uv[T][..., :2].copy() if uv is not None and len(uv) == len(P) else np.zeros((len(T), 3, 2))
        UV[..., 1] = 1.0 - UV[..., 1]                       # GL convention -> image top = v 0
        if col is not None and len(col) == len(P):
            cc = col[T]
            if cc.shape[-1] == 3:
                cc = np.concatenate([cc, np.ones(cc.shape[:-1] + (1,))], -1)
            C = np.clip(cc * (255.0 if cc.max() <= 1.01 else 1.0), 0, 255).astype(np.uint8)
        else:
            C = np.full((len(T), 3, 4), 255, np.uint8)
        parts.append((tex_key(tex) if tex else "", P[T], UV, C))
    return parts


# ------------------------------------------------------------------ CLIM / FLIM
CLIM_FMT = {0: 7, 1: 8, 2: 9, 3: 5, 4: 6, 5: 3, 6: 1, 7: 2, 8: 4, 9: 0, 10: 12, 11: 13, 12: 10, 13: 11}


def clim(d):
    if d[-0x28:-0x24] != b"CLIM":
        return None
    i = len(d) - 0x14
    if d[i:i + 4] != b"imag":
        return None
    w, h, f = struct.unpack_from("<HHI", d, i + 8)
    return pica_bild(CLIM_FMT.get(f, -1), w, h, d) if w % 8 == 0 and h % 8 == 0 else None


# ------------------------------------------------------------------ module
def erkenne(name, d):
    return d[:4] == b"CGFX" or (len(d) > 0x28 and d[-0x28:-0x24] == b"CLIM")


def lesen(name, d, ctx):
    if d[:4] != b"CGFX":
        return ctx.textur(os.path.basename(name).rsplit(".", 1)[0], clim(d))
    c, modelle, texturen = cgfx_inhalt(d)
    for n, t in texturen:
        if d[t + 4:t + 8] == b"TXOB":
            try:
                tn, im = txob(c, t)
                ctx.textur(tn or n, im)
            except (struct.error, ValueError) as ex:
                ctx.bericht["fehler"].append("%s TXOB %s: %s" % (name, n, ex))
    basis = os.path.basename(name).rsplit(".", 1)[0]
    for n, m in modelle:
        if d[m + 4:m + 8] != b"CMDL":
            continue
        eigen = ctx.gruppe.lower().endswith("_" + n.lower()) and bool(GRUPPE_ORT.search(ctx.gruppe))
        ort = (bool(ORT.search(basis)) or bool(ORT.search(n)) or eigen) and not NICHT_ORT.search(n)

        def tu(m=m, n=n, ort=ort):
            ctx.modell(basis + ("" if n == basis else "_" + n), cmdl(c, m, ctx.tex_schluessel, ctx.ist_grau), ort=ort)
        mats = c.dic(c.rel(m + 0xC0))
        ende = sorted(x[1] for x in mats) + [len(d)]
        offen = False
        for _mn, mo in mats:
            lagen = [t for t in _mat_texturen(c, mo, ende[ende.index(mo) + 1]) if not LICHT.search(t)]
            if len(lagen) > 1 and any(ctx.ist_grau(t) is None for t in lagen):
                offen = True
                break
        if offen:
            ctx.nachher(tu)
        else:
            tu()
