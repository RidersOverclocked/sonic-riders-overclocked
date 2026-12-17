"""CRI CPK archives (Sonic Lost World, Generations, ... PC).

CPK: "CPK " header, @UTF header table at 0x10 (TocOffset, ContentOffset, ...), "TOC " chunk
with an @UTF table (DirName, FileName, FileSize, ExtractSize, FileOffset). File data at
FileOffset + TocOffset (Lost World style; ContentOffset when TocOffset is 0). Files whose
ExtractSize > FileSize are CRILAYLA compressed. @UTF tables may be XOR-masked.

Usage: python tools/cpk.py list <file.cpk> [filter]
       python tools/cpk.py extract <file.cpk> <out dir> [filter regex]
"""
import os
import re
import struct
import sys


def _unmask(b):
    out = bytearray(b)
    m, t = 0x655F, 0x4115
    for i in range(len(out)):
        out[i] ^= m & 0xFF
        m = (m * t) & 0xFFFFFFFF
    return bytes(out)


def read_utf(b):
    """@UTF table -> list of row dicts"""
    if b[:4] != b"@UTF":
        b = _unmask(b)
        if b[:4] != b"@UTF":
            raise ValueError("not an @UTF table")
    size = struct.unpack_from(">I", b, 4)[0]
    t = b[8:8 + size]
    rows_off = struct.unpack_from(">H", t, 2)[0]
    str_off, data_off = struct.unpack_from(">II", t, 4)
    ncols, rowlen, nrows = struct.unpack_from(">HHI", t, 0x10)

    def cstr(o):
        o += str_off
        return t[o:t.index(b"\0", o)].decode("latin-1")

    def val(typ, o):
        if typ in (0, 1):
            return t[o] if typ == 0 else struct.unpack_from(">b", t, o)[0], 1
        if typ in (2, 3):
            return struct.unpack_from(">H" if typ == 2 else ">h", t, o)[0], 2
        if typ in (4, 5):
            return struct.unpack_from(">I" if typ == 4 else ">i", t, o)[0], 4
        if typ in (6, 7):
            return struct.unpack_from(">Q" if typ == 6 else ">q", t, o)[0], 8
        if typ == 8:
            return struct.unpack_from(">f", t, o)[0], 4
        if typ == 0xA:
            return cstr(struct.unpack_from(">I", t, o)[0]), 4
        if typ == 0xB:
            do, ds = struct.unpack_from(">II", t, o)
            return t[data_off + do:data_off + do + ds], 8
        raise ValueError("column type %d" % typ)

    cols, p = [], 0x18
    for _ in range(ncols):
        fl = t[p]
        name = cstr(struct.unpack_from(">I", t, p + 1)[0])
        p += 5
        const = None
        if fl & 0xF0 == 0x30:
            const, n = val(fl & 0x0F, p)
            p += n
        cols.append((name, fl & 0xF0, fl & 0x0F, const))
    rows = []
    for r in range(nrows):
        o = rows_off + r * rowlen
        row = {}
        for name, st, typ, const in cols:
            if st == 0x50:
                row[name], n = val(typ, o)
                o += n
            elif st == 0x30:
                row[name] = const
            else:
                row[name] = None
        rows.append(row)
    return rows


def crilayla(src):
    """CRILAYLA decompression (bits read backwards from the end)."""
    usize, hoff = struct.unpack_from("<II", src, 8)
    res = bytearray(usize + 0x100)
    res[:0x100] = src[hoff + 0x10:hoff + 0x110]
    pos = len(src) - 0x100 - 1
    out_end = 0x100 + usize - 1
    pool = left = 0
    done = 0

    def bits(n):
        nonlocal pos, pool, left
        v = got = 0
        while got < n:
            if left == 0:
                pool, left = src[pos], 8
                pos -= 1
            k = min(left, n - got)
            v = (v << k) | ((pool >> (left - k)) & ((1 << k) - 1))
            left -= k
            got += k
        return v
    while done < usize:
        if bits(1):
            off = out_end - done + bits(13) + 3
            ln = 3
            for lv, w in enumerate((2, 3, 5, 8)):
                x = bits(w)
                ln += x
                if x != (1 << w) - 1:
                    break
            else:
                while True:
                    x = bits(8)
                    ln += x
                    if x != 255:
                        break
            for _ in range(ln):
                res[out_end - done] = res[off]
                off -= 1
                done += 1
        else:
            res[out_end - done] = bits(8)
            done += 1
    return bytes(res)


class CPK:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        h = self.f.read(0x10 + 0x10000)
        if h[:4] != b"CPK ":
            raise ValueError("not a CPK")
        hdr = read_utf(h[0x10:])[0]
        self.toc_off = hdr.get("TocOffset") or 0
        self.content_off = hdr.get("ContentOffset") or 0
        self.f.seek(self.toc_off)
        th = self.f.read(0x10)
        tsize = struct.unpack_from("<Q", th, 8)[0]
        toc = self.f.read(tsize)
        self.files = []
        base = min(x for x in (self.toc_off, self.content_off) if x) if (self.toc_off or self.content_off) else 0
        for r in read_utf(toc):
            name = (r.get("DirName") or "") + "/" + r["FileName"] if r.get("DirName") else r["FileName"]
            self.files.append({"name": name, "size": r["FileSize"], "usize": r.get("ExtractSize") or r["FileSize"],
                               "offset": r["FileOffset"] + base})

    def read(self, e):
        self.f.seek(e["offset"])
        d = self.f.read(e["size"])
        if e["usize"] > e["size"] or d[:8] == b"CRILAYLA":
            d = crilayla(d)
        return d


if __name__ == "__main__":
    c = CPK(sys.argv[2])
    rx = re.compile(sys.argv[4] if sys.argv[1] == "extract" and len(sys.argv) > 4 else
                    (sys.argv[3] if sys.argv[1] == "list" and len(sys.argv) > 3 else "."))
    if sys.argv[1] == "list":
        for e in c.files:
            if rx.search(e["name"]):
                print("%10d %10d %s" % (e["size"], e["usize"], e["name"]))
        print(len(c.files), "files")
    elif sys.argv[1] == "extract":
        n = 0
        for e in c.files:
            if rx.search(e["name"]):
                p = os.path.join(sys.argv[3], e["name"])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(c.read(e))
                n += 1
        print(n, "files extracted")
