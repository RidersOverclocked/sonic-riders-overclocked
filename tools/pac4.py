"""PACx v4.05 (Sonic X Shadow Generations, Shadow part): outer header
  "PACx405L", u32 uid, u32 file size, u32 root offset, u32 root compressed size,
  u32 root size, ..., u32 chunk count @0x48, chunks (u32 compressed, u32 size) @0x4C.
Root (LZ4 blocks of 64 KB) = embedded PACx v3-style archive: header 0x30, node trees with
64-bit offsets (node 0x28: name*, data*, children* (s32 indices), parent, global index, data
index, u16 child count, u8 has data, u8 path size). Type tree at 0x30 -> per type a file tree,
file data entry: u32 uid, u32 size, u64 0, u64 data*, u64 0, u64 extension*, u64 flags.
Splits info after the nodes: u64 count, u64 offset -> {u64 0, u32 compressed, u32 size,
u32 file offset, u32 chunk count, u64 chunks*} - each split is another embedded archive.
"""
import struct
import lz4b


def _cs(b, o):
    return b[o:b.index(b"\0", o)].decode("latin-1")


def _tree(b, hdr):
    n, dn, nodes = struct.unpack_from("<IIQ", b, hdr)
    N = []
    for i in range(n):
        o = nodes + 0x28 * i
        name, data, ch, par, gi, di, cc, hd, fps = struct.unpack_from("<QQQiiiHBB", b, o)
        N.append((_cs(b, name) if name else "", data, list(struct.unpack_from("<%di" % cc, b, ch)) if cc else [], hd))
    out = []

    def walk(i, prefix):
        name, data, ch, hd = N[i]
        p = prefix + name
        if hd:
            out.append((p, data))
        for c in ch:
            walk(c, p)
    if N:
        walk(0, "")
    return out


def _blocks(f, off, chunks):
    f.seek(off)
    out = bytearray()
    for c, u in chunks:
        blk = f.read(c)
        out += blk if c == u else lz4b.decompress(blk, u, bytes(out[-0x10000:]))
    return bytes(out)


def entries(b, root=True):
    """embedded archive -> {type: {name: (bytes or None, ext)}} and splits"""
    out = {}
    for t, d in _tree(b, 0x30):
        for name, de in _tree(b, d):
            uid, size, _z, doff, _z2, ext, fl = struct.unpack_from("<IIQQQQQ", b, de)
            data = b[doff:doff + size] if doff and doff + size <= len(b) else None
            out.setdefault(t, {})[name] = data
    if not root:
        return out, []
    nodes_size = struct.unpack_from("<I", b, 0x10)[0]
    so = 0x30 + nodes_size
    cnt, off = struct.unpack_from("<QQ", b, so)
    splits = []
    if cnt > 64 or off + 0x20 * cnt > len(b):
        return out, []
    for i in range(cnt):
        _n, cs, us, foff, nch, chp = struct.unpack_from("<QIIIIQ", b, off + 0x20 * i)
        chs = [struct.unpack_from("<II", b, chp + 8 * k) for k in range(nch)] if nch else [(cs, us)]
        splits.append((foff, chs))
    return out, splits


def load(path):
    """-> {type: {name: bytes}} (root + all splits)"""
    f = open(path, "rb")
    h = f.read(0x10000)
    if h[:4] != b"PACx" or h[4:7] != b"405":
        raise ValueError("not PACx 405")
    ro = struct.unpack_from("<I", h, 0x10)[0]
    ndep = struct.unpack_from("<Q", h, 0x30)[0] if struct.unpack_from("<I", h, 0x20)[0] else 0
    p = 0x40 + 8 * ndep                                  # dependency name offsets, then chunks
    if ndep == 0:
        p = 0x30
    n = struct.unpack_from("<I", h, p)[0]
    ch = [struct.unpack_from("<II", h, p + 4 + 8 * i) for i in range(n)]
    root = _blocks(f, ro, ch)
    res, splits = entries(root)
    merged = {}
    for t, files in res.items():
        for k, v in files.items():
            if v is not None:
                merged.setdefault(t, {})[k] = v
    for foff, chs in splits:
        sb = _blocks(f, foff, chs)
        if len(sb) < 0x40:
            continue
        sres, _ = entries(sb, False)
        for t, files in sres.items():
            for k, v in files.items():
                if v is not None:
                    merged.setdefault(t, {})[k] = v
    return merged
