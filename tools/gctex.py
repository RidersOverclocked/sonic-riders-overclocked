"""GameCube (GX) texture decoding and RenderWare TXD reading (Sonic Heroes).

Format details follow igorseabra4/RenderWareFile (GameCubeTextureHandler.cs).

Usage:
  python gctex.py txd <file.txd> <outdir>     -> one PNG per texture (first mip level)
"""
import os
import struct
import sys

from PIL import Image


def _rgb5a3(v):
    if v & 0x8000:
        return ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255
    return ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, ((v >> 12) & 7) * 255 // 7


def _rgb565(v):
    return ((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31, 255


def _ia8(v):
    i = v & 0xFF
    return i, i, i, v >> 8


BLOCKS = {0x0: (8, 8, 32), 0x1: (8, 4, 32), 0x2: (8, 4, 32), 0x3: (4, 4, 32), 0x4: (4, 4, 32), 0x5: (4, 4, 32),
          0x6: (4, 4, 64), 0x8: (8, 8, 32), 0x9: (8, 4, 32), 0xE: (8, 8, 32)}


def decode(fmt, w, h, data, palette=None, pal_fmt=0):
    """GX texture data -> PIL RGBA image."""
    bw, bh, bb = BLOCKS[fmt]
    img = Image.new("RGBA", (w, h))
    px = img.load()
    pal = None
    if palette is not None:
        conv = {0: _ia8, 1: _rgb565, 2: _rgb5a3}.get(pal_fmt, _rgb5a3)
        pal = [conv(struct.unpack_from(">H", palette, i)[0]) for i in range(0, len(palette), 2)]
    o = 0
    for by in range(0, h, bh):
        for bx in range(0, w, bw):
            blk = data[o:o + bb]
            o += bb
            if len(blk) < bb:
                return img
            if fmt == 0xE:                                     # CMPR: 2x2 DXT1 sub-blocks
                for sb in range(4):
                    s = blk[sb * 8:sb * 8 + 8]
                    c0, c1 = struct.unpack_from(">HH", s, 0)
                    a, b = _rgb565(c0), _rgb565(c1)
                    if c0 > c1:
                        cols = [a, b, tuple((2 * a[k] + b[k]) // 3 for k in range(3)) + (255,),
                                tuple((a[k] + 2 * b[k]) // 3 for k in range(3)) + (255,)]
                    else:
                        cols = [a, b, tuple((a[k] + b[k]) // 2 for k in range(3)) + (255,), (0, 0, 0, 0)]
                    bits = struct.unpack_from(">I", s, 4)[0]
                    ox, oy = bx + (sb & 1) * 4, by + (sb >> 1) * 4
                    for p in range(16):
                        x, y = ox + (p & 3), oy + (p >> 2)
                        if x < w and y < h:
                            px[x, y] = cols[(bits >> (30 - 2 * p)) & 3]
                continue
            for p in range(bw * bh):
                x, y = bx + p % bw, by + p // bw
                if fmt == 0x0:
                    v = (blk[p >> 1] >> (4 if p % 2 == 0 else 0)) & 15
                    c = (v * 17,) * 3 + (255,)
                elif fmt == 0x1:
                    c = (blk[p],) * 3 + (255,)
                elif fmt == 0x2:
                    v = blk[p]
                    c = ((v & 15) * 17,) * 3 + ((v >> 4) * 17,)
                elif fmt == 0x3:
                    c = _ia8(struct.unpack_from(">H", blk, p * 2)[0])
                elif fmt == 0x4:
                    c = _rgb565(struct.unpack_from(">H", blk, p * 2)[0])
                elif fmt == 0x5:
                    c = _rgb5a3(struct.unpack_from(">H", blk, p * 2)[0])
                elif fmt == 0x6:                               # AR block then GB block
                    a_, r_ = blk[p * 2], blk[p * 2 + 1]
                    g_, b_ = blk[32 + p * 2], blk[32 + p * 2 + 1]
                    c = (r_, g_, b_, a_)
                elif fmt == 0x8:
                    v = (blk[p >> 1] >> (4 if p % 2 == 0 else 0)) & 15
                    c = pal[v] if pal else (v * 17,) * 3 + (255,)
                elif fmt == 0x9:
                    c = pal[blk[p]] if pal else (blk[p],) * 3 + (255,)
                else:
                    c = (255, 0, 255, 255)
                if x < w and y < h:
                    px[x, y] = c
    return img


def read_txd(path):
    """-> list of (name, PIL image)"""
    d = open(path, "rb").read()
    out = []

    def chunks(o, end):
        while o + 12 <= end:
            t, s, v = struct.unpack_from("<III", d, o)
            yield t, o + 12, s, v
            o += 12 + s

    for t, o, s, v in chunks(0, len(d)):
        if t != 0x16:
            continue
        for t2, o2, s2, v2 in chunks(o, o + s):
            if t2 != 0x15:
                continue
            t3, so, ss, v3 = next(chunks(o2, o2 + s2))         # struct
            p = so
            platform = struct.unpack_from("<I", d, p)[0]
            p += 8                                           # platform, filter/address id
            p += 16                                          # maxAniso, biasClamp, edgeLod, lodBias
            name = d[p:p + 32].split(b"\0")[0].decode("latin-1")
            p += 64                                          # texture + alpha name
            raster, w, h = struct.unpack_from(">IHH", d, p)
            p += 8
            depth, mips, fmt, comp = d[p:p + 4]
            p += 4
            p += 4                                           # unknown
            palette = None
            if raster & 0x2000 or fmt == 0x8:
                palette = d[p:p + 32]; p += 32
            elif raster & 0x4000 or fmt == 0x9:
                palette = d[p:p + 512]; p += 512
            size = struct.unpack_from(">I", d, p)[0]
            p += 4
            if fmt not in BLOCKS:
                print("  skip", name, "format", hex(fmt))
                continue
            try:
                img = decode(fmt, w, h, d[p:p + size], palette, comp if v3 > 0x0 else 2)
            except Exception as e:                           # keep going on odd textures
                print("  failed", name, e)
                continue
            out.append((name, img))
    return out


def read_txd_raw(path):
    """-> list of dicts {name, fmt, w, h, mips, data (all levels), palette, pal_fmt}"""
    d = open(path, "rb").read()
    out = []

    def chunks(o, end):
        while o + 12 <= end:
            t, s, v = struct.unpack_from("<III", d, o)
            yield t, o + 12, s, v
            o += 12 + s

    for t, o, s, v in chunks(0, len(d)):
        if t != 0x16:
            continue
        for t2, o2, s2, v2 in chunks(o, o + s):
            if t2 != 0x15:
                continue
            t3, so, ss, v3 = next(chunks(o2, o2 + s2))
            p = so + 8 + 16
            name = d[p:p + 32].split(b"\0")[0].decode("latin-1")
            p += 64
            raster, w, h = struct.unpack_from(">IHH", d, p)
            p += 8
            depth, mips, fmt, comp = d[p:p + 4]
            p += 8
            palette = None
            if raster & 0x2000 or fmt == 0x8:
                palette = d[p:p + 32]; p += 32
            elif raster & 0x4000 or fmt == 0x9:
                palette = d[p:p + 512]; p += 512
            size = struct.unpack_from(">I", d, p)[0]
            p += 4
            out.append({"name": name, "fmt": fmt, "w": w, "h": h, "mips": mips, "data": d[p:p + size],
                        "palette": palette, "pal_fmt": comp})
    return out


def level_size(fmt, w, h):
    bw, bh, bb = BLOCKS[fmt]
    return ((w + bw - 1) // bw) * ((h + bh - 1) // bh) * bb


if __name__ == "__main__":
    if sys.argv[1] == "txd":
        os.makedirs(sys.argv[3], exist_ok=True)
        for name, img in read_txd(sys.argv[2]):
            img.save(os.path.join(sys.argv[3], name + ".png"))
            print(name, img.size)
