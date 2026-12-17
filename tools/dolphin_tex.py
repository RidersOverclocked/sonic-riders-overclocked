"""Dolphin HD texture names (Load/Textures/<GameID>/tex1_<w>x<h>[_m]_<hash>[_<tlut>]_<fmt>.png/.dds).

Dolphin finds a replacement by the name it computes from the texture as the game loads it:
XXH64 (seed 0) of the base level's raw GameCube texel data (tiled, padded to whole blocks),
for palette formats (C4 / C8 / C14X2) plus XXH64 of the palette range the texels use
(entries min..max index). Recomputing that here lets us name HD images for our own textures
(new tracks, menu art) without dumping them in Dolphin first.

Usage: python tools/dolphin_tex.py check <pack dir> <archive> ...   -> which textures of the
       archives the pack replaces
"""
import os
import struct
import sys

M = (1 << 64) - 1
P1, P2, P3, P4, P5 = 11400714785074694791, 14029467366897019727, 1609587929392839161, 9650029242287828579, 2870177450012600261


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & M


def _round(acc, v):
    return (_rotl((acc + v * P2) & M, 31) * P1) & M


def _merge(acc, v):
    return ((acc ^ _round(0, v)) * P1 + P4) & M


def xxh64(data, seed=0):
    n = len(data)
    p = 0
    if n >= 32:
        v1, v2, v3, v4 = (seed + P1 + P2) & M, (seed + P2) & M, seed, (seed - P1) & M
        lim = n - 32
        q = struct.unpack_from("<%dQ" % ((n // 32) * 4), data, 0)
        for i in range(0, len(q), 4):
            v1 = _round(v1, q[i]); v2 = _round(v2, q[i + 1]); v3 = _round(v3, q[i + 2]); v4 = _round(v4, q[i + 3])
        p = (n // 32) * 32
        h = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & M
        for v in (v1, v2, v3, v4):
            h = _merge(h, v)
    else:
        h = (seed + P5) & M
    h = (h + n) & M
    while p + 8 <= n:
        k = _round(0, struct.unpack_from("<Q", data, p)[0])
        h = (_rotl(h ^ k, 27) * P1 + P4) & M
        p += 8
    if p + 4 <= n:
        h = (_rotl(h ^ (struct.unpack_from("<I", data, p)[0] * P1 & M), 23) * P2 + P3) & M
        p += 4
    while p < n:
        h = (_rotl(h ^ (data[p] * P5 & M), 11) * P1) & M
        p += 1
    h ^= h >> 33; h = h * P2 & M; h ^= h >> 29; h = h * P3 & M; h ^= h >> 32
    return h


# format -> (block w, block h, bits per texel)
BLOCKS = {0: (8, 8, 4), 1: (8, 4, 8), 2: (8, 4, 8), 3: (4, 4, 16), 4: (4, 4, 16), 5: (4, 4, 16), 6: (4, 4, 32),
          8: (8, 8, 4), 9: (8, 4, 8), 10: (4, 4, 16), 14: (8, 8, 4)}


def tex_size(fmt, w, h):
    bw, bh, bpp = BLOCKS[fmt]
    return ((w + bw - 1) // bw * bw) * ((h + bh - 1) // bh * bh) * bpp // 8


def name(fmt, w, h, data, tlut=None, mips=False):
    """Dolphin base name (without extension) for the base level `data` (raw GC texels)"""
    data = bytes(data[:tex_size(fmt, w, h)])
    s = "tex1_%dx%d%s_%016x" % (w, h, "_m" if mips else "", xxh64(data))
    if fmt in (8, 9, 10):
        if fmt == 8:
            idx = [b >> 4 for b in data] + [b & 15 for b in data]
        elif fmt == 9:
            idx = data
        else:
            idx = [struct.unpack_from(">H", data, i)[0] & 0x3FFF for i in range(0, len(data), 2)]
        lo, hi = min(idx), max(idx)
        s += "_%016x" % xxh64(bytes(tlut[2 * lo:2 * (hi + 1)]))
    return s + "_%d" % fmt


def gvr_textures(arch):
    """GVR texture archive (u16 n, u8, u8 flags, offsets, [flags], names) -> [(name, fmt, w, h, data, tlut, mips)]"""
    n, _z, hf = struct.unpack_from(">HBB", arch, 0)
    offs = struct.unpack_from(">%dI" % n, arch, 4)
    p = 4 + 4 * n + (n if hf else 0)
    out = []
    for i in range(n):
        e = arch.index(b"\0", p)
        nm = arch[p:e].decode("latin-1")
        p = e + 1
        g = arch[offs[i]:]
        j = g.find(b"GVRT")
        if j < 0:
            continue
        g = g[j:]
        fmt, w, h = g[0x0B], *struct.unpack_from(">HH", g, 0x0C)
        flags = g[0x0A]
        body = g[0x10:]
        tlut = None
        if fmt in (8, 9):
            pal = 32 if fmt == 8 else 512
            tlut, body = body[:pal], body[pal:]
        out.append((nm, fmt, w, h, body, tlut, bool(flags & 1)))
    return out


def pack_names(pack):
    out = {}
    for root, _d, files in os.walk(pack):
        for f in files:
            b, ext = os.path.splitext(f)
            if b.startswith("tex1_"):
                out[b.lower()] = os.path.join(root, f)
    return out


if __name__ == "__main__" and sys.argv[1] == "check":
    sys.path.insert(0, os.path.dirname(__file__))
    import riders
    pk = pack_names(sys.argv[2])
    for a in sys.argv[3:]:
        d = open(a, "rb").read()
        if riders.is_compressed(d):
            d = riders.decompress(d)
        hit = tot = 0
        for g in riders.read_archive(d):
            for k, f in enumerate(g["files"]):
                if len(f) < 16 or b"GVRT" not in f:
                    continue
                try:
                    texs = gvr_textures(f)
                except Exception:
                    continue
                for nm, fmt, w, h, body, tlut, mips in texs:
                    if fmt not in BLOCKS:
                        continue
                    tot += 1
                    b = name(fmt, w, h, body, tlut, mips).lower()
                    if b in pk:
                        hit += 1
                        print("  TREFFER %s  %s -> %s" % (nm, b, os.path.relpath(pk[b], sys.argv[2])))
        print(os.path.basename(a), "Texturen", tot, "im Paket", hit)
