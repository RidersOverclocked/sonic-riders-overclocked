"""GVM texture archives (Sonic Adventure DX / SA2 Battle, GameCube).

GVMH: "GVMH", u32le header size, u16be flags, u16be count, then count entries:
u16be id, char name[28], (flags & 8: u8 pixel fmt + u8 data fmt), (flags & 4: u16 dims),
(flags & 2/1: u32 global index). Texture data starts at 8 + header size: per texture
an optional GBIX/GCIX block (16 bytes) and a GVRT chunk ("GVRT", u32le size, u16 0,
u8 flags, u8 format, u16be w, u16be h, data).
"""
import struct


def read_gvm(b):
    """-> [(name, PIL image or None)]"""
    import gctex
    if b[:4] != b"GVMH":
        raise ValueError("not a GVM")
    hsize = struct.unpack_from("<I", b, 4)[0]
    flags, n = struct.unpack_from(">HH", b, 8)
    esize = 2 + 28 + (2 if flags & 8 else 0) + (2 if flags & 4 else 0) + (4 if flags & 3 else 0)
    names = []
    for i in range(n):
        o = 0x0C + esize * i
        names.append(b[o + 2:o + 30].split(bytes(1))[0].decode("latin-1"))
    p = 8 + hsize
    out = []
    for i in range(n):
        while p < len(b) and b[p:p + 4] not in (b"GBIX", b"GCIX", b"GVRT"):
            p += 4
        if b[p:p + 4] in (b"GBIX", b"GCIX"):
            p += 8 + struct.unpack_from("<I", b, p + 4)[0]
        if b[p:p + 4] != b"GVRT":
            break
        size = struct.unpack_from("<I", b, p + 4)[0]
        fl, fmt = b[p + 0x0A], b[p + 0x0B]
        w, h = struct.unpack_from(">HH", b, p + 0x0C)
        body = b[p + 0x10:p + 8 + size]
        img = None
        try:
            pal = None
            if fmt in (8, 9) and fl & 0x08:
                pn = 32 if fmt == 8 else 512
                pal, body = body[:pn], body[pn:]
            img = gctex.decode(fmt, w, h, body, pal, (fl >> 4) & 3 or 2)
        except Exception:
            img = None
        out.append((names[i] if i < len(names) else "tex%d" % i, img))
        p += 8 + size
    return out
