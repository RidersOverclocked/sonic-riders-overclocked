"""Nintendo Wii U models and textures: BFRES (magic "FRES", big endian, version 3/4: models FMDL and
textures FTEX) and BFLIM layout images. Textures are GX2 surfaces (BC1-BC5, RGBA8, RGB565 ...) stored
tiled by the GPU address library (AddrLib, R600 family: 2 pipes, 4 banks, 256-byte groups); they are
de-tiled here and decoded with Pillow's BCn decoder.

BFRES: every offset is a signed 32-bit value relative to its own position. Index groups (dictionaries)
hold the named entries (first entry is the root). Model: skeleton (FSKL), vertex buffers (FVTX with named
attributes _p0 position, _u0 UV, _c0 colour, _i0 bone index), shapes (FSHP -> LOD -> index buffer), materials
(FMAT -> texture references + samplers, "_a0" = albedo)."""
import os
import re
import struct

import numpy as np
from PIL import Image

NAME = "Wii U BFRES/GX2 (Modelle/Texturen)"
PRIO = 50

ORT = re.compile(r"(^|/)(course|stage|field|map|bg|land|level|room|scene|area|world|dungeon)[^/]*$", re.I)
NICHT_ORT = re.compile(r"(minimap|sky|vr_|icon|_ui|_mapobj)", re.I)
LICHT = re.compile(r"(kage|shadow|_shd|lightmap|_lm\b|^lm_|light|ambient|spec|^env|_env|refl|^ref_|_nrm|normal|"
                   r"_n$|_nml|_ind\b|^ind_|glow|mask|noise|toon|lut|^bake|_bake|_ao$|_ao\d|_emm|_emi|_spm|_rgh|_mtl)",
                   re.I)
ALBEDO = ("_a0", "_a1", "_a2", "_a3")


# ------------------------------------------------------------------ GX2 / AddrLib de-tiling
NUM_PIPES, NUM_BANKS, GROUP_BITS, PIPE_BITS, BANK_BITS = 2, 4, 8, 1, 2


def _pixel_index(x, y, bpp):
    """bit position of an element inside its 8x8 micro tile (thin tiles, colour surfaces)"""
    b = lambda v, n: (v >> n) & 1  # noqa: E731
    if bpp == 8:
        bits = (b(x, 0), b(x, 1), b(x, 2), b(y, 1), b(y, 0), b(y, 2))
    elif bpp == 16:
        bits = (b(x, 0), b(x, 1), b(x, 2), b(y, 0), b(y, 1), b(y, 2))
    elif bpp == 64:
        bits = (b(x, 0), b(y, 0), b(x, 1), b(x, 2), b(y, 1), b(y, 2))
    elif bpp == 128:
        bits = (b(y, 0), b(x, 0), b(x, 1), b(x, 2), b(y, 1), b(y, 2))
    else:                                                     # 32 / 96
        bits = (b(x, 0), b(x, 1), b(y, 0), b(x, 2), b(y, 1), b(y, 2))
    return sum(v << i for i, v in enumerate(bits))


def _addr_micro(x, y, bpp, pitch):
    tile_bytes = 64 * bpp // 8
    return (bpp * _pixel_index(x, y, bpp) >> 3) + tile_bytes * ((x >> 3) + (y >> 3) * (pitch >> 3))


def _addr_macro(x, y, bpp, pitch, tile_mode, pipe_sw, bank_sw):
    tile_bits = bpp * 64
    elem = (bpp * _pixel_index(x, y, bpp)) >> 3
    pipe = ((y >> 3) ^ (x >> 3)) & 1
    bank = (((y // (16 * NUM_PIPES)) ^ (x >> 3)) & 1) | ((((y // (8 * NUM_PIPES)) ^ (x >> 4)) & 1) << 1)
    bank_pipe = pipe + NUM_PIPES * bank
    rotation = NUM_PIPES * ((NUM_BANKS >> 1) - 1)
    swizzle = pipe_sw + NUM_PIPES * bank_sw
    bank_pipe = (bank_pipe ^ (swizzle + 0 * rotation)) % (NUM_PIPES * NUM_BANKS)
    pipe, bank = bank_pipe % NUM_PIPES, bank_pipe // NUM_PIPES
    mt_pitch, mt_height = 8 * NUM_BANKS, 8 * NUM_PIPES
    if tile_mode in (5, 9):
        mt_pitch, mt_height = mt_pitch // 2, mt_height * 2
    elif tile_mode in (6, 10):
        mt_pitch, mt_height = mt_pitch // 4, mt_height * 4
    per_row = max(pitch // mt_pitch, 1)
    mt_bytes = (tile_bits * mt_height * mt_pitch // 64 + 7) // 8
    mx, my = x // mt_pitch, y // mt_height
    mt_off = (mx + per_row * my) * mt_bytes
    if tile_mode in (8, 9, 10, 11, 14, 15):                   # bank swapped modes
        order = np.array([0, 1, 3, 2, 6, 7, 5, 4, 0, 0])
        swap_w = max(_bank_swap_width(bpp, pitch), 1)
        bank = bank ^ order[(mt_pitch * mx // swap_w) & (NUM_BANKS - 1)]
    mask = (1 << GROUP_BITS) - 1
    total = elem + (mt_off >> (BANK_BITS + PIPE_BITS))
    return (bank << (PIPE_BITS + GROUP_BITS)) | (pipe << GROUP_BITS) | (total & mask) | \
        ((total & ~mask) << (BANK_BITS + PIPE_BITS))


def _bank_swap_width(bpp, pitch):
    bytes_per_sample = 8 * bpp
    swap_tiles = max(256 // bytes_per_sample, 1)
    width = swap_tiles * 8 * NUM_BANKS
    while width > 2 * pitch and width > 8 * NUM_BANKS:
        width //= 2
    return width


# GX2 surface format (low 6 bits) -> (bits per element, block size)
GX2_FMT = {0x01: (8, 1), 0x02: (8, 1), 0x05: (16, 1), 0x07: (16, 1), 0x08: (16, 1), 0x0A: (16, 1), 0x0B: (16, 1),
           0x19: (32, 1), 0x1A: (32, 1), 0x31: (64, 4), 0x32: (128, 4), 0x33: (128, 4), 0x34: (64, 4),
           0x35: (128, 4)}


def gx2_linear(data, w, h, fmt, tile_mode, swizzle, pitch):
    """GX2 surface level 0 -> linear element bytes [hb, wb, bpp/8]"""
    bpp, blk = GX2_FMT[fmt & 0x3F]
    wb, hb = (w + blk - 1) // blk, (h + blk - 1) // blk
    if tile_mode in (4, 5, 6, 7, 8, 9, 10, 11) and (wb < 8 * NUM_BANKS or hb < 8 * NUM_PIPES):
        tile_mode = 2                                         # too small for macro tiles -> 1D tiled
    if pitch <= 0:                                            # not stored (BFLIM): padded width
        al = 8 * NUM_BANKS if tile_mode >= 4 else 8 if tile_mode >= 2 else 64
        pitch = (wb + al - 1) // al * al
    pitch = max(pitch, wb)
    y, x = np.mgrid[0:hb, 0:wb].astype(np.int64)
    if tile_mode in (0, 1):
        a = (y * pitch + x) * (bpp // 8)
    elif tile_mode in (2, 3):
        a = _addr_micro(x, y, bpp, pitch)
    else:
        a = _addr_macro(x, y, bpp, pitch, tile_mode, (swizzle >> 8) & 1, (swizzle >> 9) & 3)
    eb = bpp // 8
    src = np.frombuffer(data, np.uint8)
    idx = a[..., None] + np.arange(eb)
    idx = np.clip(idx, 0, len(src) - 1)
    return src[idx]


def _kanaele(rgba, comp_sel):
    sel = [(comp_sel >> s) & 0xFF for s in (24, 16, 8, 0)]
    if sel == [0, 1, 2, 3]:
        return rgba
    quelle = [rgba[..., 0], rgba[..., 1], rgba[..., 2], rgba[..., 3],
              np.zeros(rgba.shape[:2], np.uint8), np.full(rgba.shape[:2], 255, np.uint8)]
    return np.stack([quelle[s] if s < 6 else quelle[0] for s in sel], -1)


def gx2_bild(data, w, h, fmt, tile_mode, swizzle, pitch, comp_sel=0x00010203):
    f = fmt & 0x3F
    if f not in GX2_FMT or w <= 0 or h <= 0:
        return None
    lin = gx2_linear(data, w, h, fmt, tile_mode, swizzle, pitch)
    hb, wb = lin.shape[:2]
    if f in (0x31, 0x32, 0x33, 0x34, 0x35):
        n = {0x31: 1, 0x32: 2, 0x33: 3, 0x34: 4, 0x35: 5}[f]
        mode = {4: "L", 5: "RGB"}.get(n, "RGBA")
        im = Image.frombytes(mode, (wb * 4, hb * 4), lin.tobytes(), "bcn", (n,))
        rgba = np.asarray(im.convert("RGBA")).copy()
        if n == 4:
            rgba[..., 1] = rgba[..., 2] = rgba[..., 0]
        rgba = rgba[:h, :w]
    else:
        v = lin.reshape(hb, wb, -1)
        if f == 0x1A:
            rgba = v[..., :4].copy()
        elif f == 0x19:                                       # RGB10A2 (little bits first)
            u = v[..., 0].astype(np.uint32) | v[..., 1].astype(np.uint32) << 8 | \
                v[..., 2].astype(np.uint32) << 16 | v[..., 3].astype(np.uint32) << 24
            rgba = np.stack([(u >> s & 0x3FF) >> 2 for s in (0, 10, 20)] + [(u >> 30) * 85], -1).astype(np.uint8)
        elif f in (0x01, 0x02):
            g = v[..., 0]
            rgba = np.stack([g, g, g, np.full_like(g, 255)], -1)
        elif f == 0x07:
            rgba = np.stack([v[..., 0], v[..., 1], np.zeros_like(v[..., 0]), np.full_like(v[..., 0], 255)], -1)
        else:
            u = v[..., 0].astype(np.uint32) | v[..., 1].astype(np.uint32) << 8
            if f == 0x08:                                     # RGB565
                r, g, b = u >> 11 & 31, u >> 5 & 63, u & 31
                rgba = np.stack([r * 255 // 31, g * 255 // 63, b * 255 // 31, np.full_like(r, 255)], -1)
            elif f == 0x0A:                                   # RGB5A1
                rgba = np.stack([(u & 31) * 255 // 31, (u >> 5 & 31) * 255 // 31, (u >> 10 & 31) * 255 // 31,
                                 (u >> 15) * 255], -1)
            elif f == 0x0B:                                   # RGBA4
                rgba = np.stack([(u >> s & 15) * 17 for s in (0, 4, 8, 12)], -1)
            else:
                rgba = np.stack([v[..., 1], v[..., 1], v[..., 1], np.full_like(v[..., 0], 255)], -1)
        rgba = rgba.astype(np.uint8)[:h, :w]
    return Image.fromarray(_kanaele(np.ascontiguousarray(rgba), comp_sel), "RGBA")


# ------------------------------------------------------------------ BFRES
class _F:
    def __init__(self, d):
        self.d = d

    def u8(self, p):
        return self.d[p]

    def u16(self, p):
        return struct.unpack_from(">H", self.d, p)[0]

    def u32(self, p):
        return struct.unpack_from(">I", self.d, p)[0]

    def rel(self, p):
        v = struct.unpack_from(">i", self.d, p)[0]
        return p + v if v else 0

    def s(self, p):
        p = self.rel(p)
        if not p:
            return ""
        e = self.d.find(b"\0", p)
        return self.d[p:e].decode("latin-1")

    def gruppe(self, p):
        p = self.rel(p)
        if not p:
            return []
        n = struct.unpack_from(">i", self.d, p + 4)[0]
        return [(self.s(p + 8 + 16 * i + 8), self.rel(p + 8 + 16 * i + 12)) for i in range(1, n + 1)]


def ftex(f, t):
    d = f.d
    dim, w, h, depth, mips, fmt = struct.unpack_from(">6I", d, t + 4)
    size = f.u32(t + 0x24)
    tile, swz, _align, pitch = struct.unpack_from(">4I", d, t + 0x34)
    comp = f.u32(t + 0x88)
    data = f.rel(t + 0xB0)
    if not data:
        return None
    return gx2_bild(d[data:data + size], w, h, fmt, tile, swz, pitch, comp)


ATTR_FMT = {0x00: ("u1", 1, 255.0), 0x04: ("u1", 2, 255.0), 0x07: (">u2", 2, 65535.0), 0x0A: ("u1", 4, 255.0),
            0x100: ("u1", 1, 1.0), 0x104: ("u1", 2, 1.0), 0x10A: ("u1", 4, 1.0), 0x200: ("i1", 1, 127.0),
            0x204: ("i1", 2, 127.0), 0x207: (">i2", 2, 32767.0), 0x20A: ("i1", 4, 127.0), 0x806: (">f4", 1, 1.0),
            0x808: (">f2", 2, 1.0), 0x80D: (">f4", 2, 1.0), 0x80F: (">f2", 4, 1.0), 0x811: (">f4", 3, 1.0),
            0x813: (">f4", 4, 1.0), 0x107: (">u2", 2, 1.0), 0x10B: (">u2", 4, 1.0), 0x20B: None}


def fvtx(f, v):
    d = f.d
    na, nb = d[v + 4], d[v + 5]
    n = f.u32(v + 8)
    aa, ba = f.rel(v + 0x10), f.rel(v + 0x18)
    bufs = []
    for i in range(nb):
        b = ba + 0x18 * i
        bufs.append((f.rel(b + 0x14), f.u32(b + 4), f.u16(b + 0x0C)))
    out = {}
    for i in range(na):
        a = aa + 12 * i
        name, bi, off, fmt = f.s(a), d[a + 4], f.u16(a + 6), f.u32(a + 8)
        info = ATTR_FMT.get(fmt)
        if not info or bi >= nb:
            continue
        p, size, stride = bufs[bi]
        dt, k, sc = info
        it = np.dtype(dt).itemsize
        if not p or not stride or off + k * it > stride:
            continue
        cnt = min(n, size // stride)
        raw = np.frombuffer(d[p:p + cnt * stride], np.uint8).reshape(cnt, stride)[:, off:off + k * it]
        out[name] = np.ascontiguousarray(raw).view(dt).reshape(cnt, k).astype(np.float64) / sc
    return out


def _quat(q):
    x, y, z, w = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def _euler(r):
    cx, cy, cz = np.cos(r)
    sx, sy, sz = np.sin(r)
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz @ ry @ rx


def fskl(f, s):
    """skeleton -> (world matrices [n,4,4], matrix index list -> bone)"""
    d = f.d
    if d[s:s + 4] != b"FSKL":
        return [], []
    flags = f.u32(s + 4)
    nb, nsm, nrg = f.u16(s + 8), f.u16(s + 0xA), f.u16(s + 0xC)
    arr = f.rel(s + 0x14)
    welt = []
    for i in range(nb):
        b = arr + 0x40 * i
        parent = struct.unpack_from(">h", d, b + 6)[0]
        bfl = f.u32(b + 0x10)
        sc = np.array(struct.unpack_from(">3f", d, b + 0x14))
        rot = np.array(struct.unpack_from(">4f", d, b + 0x20))
        tr = np.array(struct.unpack_from(">3f", d, b + 0x30))
        euler = (bfl & 0x7000) == 0x1000 or (flags & 0x7000) == 0x1000
        r = _euler(rot[:3]) if euler else _quat(rot)
        m = np.eye(4)
        m[:3, :3] = r * sc
        m[:3, 3] = tr
        if 0 <= parent < len(welt):
            m = welt[parent] @ m
        welt.append(m)
    lst = f.rel(s + 0x18)
    mtx = [f.u16(lst + 2 * i) for i in range(nsm + nrg)] if lst else []
    return welt, mtx


def fmdl(f, m, tex_key):
    """model -> parts [(texture key, P, UV, C)]"""
    d = f.d
    welt, mtx = fskl(f, f.rel(m + 0x0C))
    vtx_arr = f.rel(m + 0x10)
    shapes = f.gruppe(m + 0x14)
    mats = f.gruppe(m + 0x18)
    mat_tex = []
    for _n, mo in mats:
        n_ref, n_smp = d[mo + 0x10], d[mo + 0x11]
        refs, smps = f.rel(mo + 0x28), f.rel(mo + 0x2C)
        namen = [f.s(refs + 8 * i) for i in range(n_ref)] if refs else []
        smp = [f.s(smps + 0x18 * i + 0x10) for i in range(n_smp)] if smps else []
        wahl = [i for i, s in enumerate(smp) if s in ALBEDO and i < len(namen)]
        if not wahl:
            wahl = [i for i, t in enumerate(namen) if not LICHT.search(t)] or list(range(len(namen)))
        mat_tex.append(namen[wahl[0]] if wahl else None)
    parts = []
    for _sn, sh in shapes:
        mi, bone, vi = f.u16(sh + 0x0E), f.u16(sh + 0x10), f.u16(sh + 0x12)
        skin = d[sh + 0x16]
        v = fvtx(f, vtx_arr + 0x20 * vi)
        if "_p0" not in v:
            continue
        P = v["_p0"][:, :3]
        if skin == 0 and bone < len(welt):
            mw = welt[bone]
            P = P @ mw[:3, :3].T + mw[:3, 3]
        elif skin == 1 and "_i0" in v and mtx:
            bi = v["_i0"][:, 0].astype(np.int64)
            bi = np.array([mtx[i] if i < len(mtx) else 0 for i in range(len(mtx))])[np.clip(bi, 0, len(mtx) - 1)]
            W = np.stack([welt[b] if b < len(welt) else np.eye(4) for b in range(len(welt))])
            Mv = W[bi]
            P = np.einsum("nij,nj->ni", Mv[:, :3, :3], P) + Mv[:, :3, 3]
        lod = f.rel(sh + 0x24)
        if not lod:
            continue
        prim, ifmt, cnt = struct.unpack_from(">3I", d, lod)
        ib = f.rel(lod + 0x14)
        first = f.u32(lod + 0x18)
        ip, isz = f.rel(ib + 0x14), f.u32(ib + 4)
        dt = {0: "<u2", 1: "<u4", 4: ">u2", 9: ">u4"}.get(ifmt, ">u2")
        ii = np.frombuffer(d[ip:ip + isz], dt)[:cnt].astype(np.int64) + first
        if prim == 4:
            T = ii[:len(ii) // 3 * 3].reshape(-1, 3)
        elif prim == 6:
            T = np.array([(ii[i], ii[i + 1], ii[i + 2]) if i % 2 == 0 else (ii[i + 1], ii[i], ii[i + 2])
                          for i in range(len(ii) - 2)], np.int64).reshape(-1, 3)
        else:
            continue
        T = T[(T < len(P)).all(1)]
        if not len(T):
            continue
        uv = v.get("_u0")
        UV = uv[T][..., :2].copy() if uv is not None and len(uv) == len(P) else np.zeros((len(T), 3, 2))
        col = v.get("_c0")
        if col is not None and len(col) == len(P):
            cc = col[T]
            if cc.shape[-1] == 3:
                cc = np.concatenate([cc, np.ones(cc.shape[:-1] + (1,))], -1)
            C = np.clip(cc * 255.0, 0, 255).astype(np.uint8)
        else:
            C = np.full((len(T), 3, 4), 255, np.uint8)
        tex = mat_tex[mi] if mi < len(mat_tex) else None
        parts.append((tex_key(tex) if tex else "", P[T], UV, C))
    return parts


def bflim(d):
    if d[-0x28:-0x24] != b"FLIM":
        return None
    i = len(d) - 0x14
    if d[i:i + 4] != b"imag":
        return None
    w, h, _al, fmt, swz = struct.unpack_from(">HHHBB", d, i + 8)
    size = struct.unpack_from(">I", d, i + 0x10)[0]
    gx = {0: 0x01, 1: 0x01, 2: 0x02, 3: 0x07, 5: 0x08, 6: 0x1A, 7: 0x0A, 8: 0x0B, 9: 0x1A, 0xC: 0x31, 0xD: 0x32,
          0xE: 0x33, 0xF: 0x34, 0x10: 0x34, 0x11: 0x35, 0x14: 0x1A, 0x15: 0x31, 0x16: 0x32, 0x17: 0x33,
          0x18: 0x19}.get(fmt)
    if gx is None:
        return None
    return gx2_bild(d[:size], w, h, gx, swz & 0x1F, ((swz >> 5) & 7) << 8, 0)


# ------------------------------------------------------------------ module
def erkenne(name, d):
    return d[:4] == b"FRES" and d[8:10] == b"\xfe\xff" or (len(d) > 0x28 and d[-0x28:-0x24] == b"FLIM")


def lesen(name, d, ctx):
    basis = os.path.basename(name).rsplit(".", 1)[0]
    if d[:4] != b"FRES":
        im = bflim(d)
        if im is not None:
            ctx.textur(basis, im)
        return
    f = _F(d)
    gr = [0x20 + 4 * i for i in range(12)]
    for tn, t in f.gruppe(gr[1]):
        if d[t:t + 4] != b"FTEX":
            continue
        try:
            im = ftex(f, t)
            if im is not None:
                ctx.textur(tn, im)
        except (struct.error, ValueError, IndexError) as ex:
            ctx.bericht["fehler"].append("%s FTEX %s: %s" % (name, tn, ex))
    for mn, m in f.gruppe(gr[0]):
        if d[m:m + 4] != b"FMDL":
            continue
        ort = (bool(ORT.search(basis)) or bool(ORT.search(mn))) and not NICHT_ORT.search(basis + "/" + mn)
        try:
            ctx.modell(basis + ("" if mn == basis else "_" + mn), fmdl(f, m, ctx.tex_schluessel), ort=ort)
        except (struct.error, ValueError, IndexError) as ex:
            ctx.bericht["fehler"].append("%s FMDL %s: %s" % (name, mn, ex))
