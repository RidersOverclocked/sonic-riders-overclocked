"""Sonic Riders (GameCube) archive + compression tool.

Format knowledge ported from Sewer56.SonicRiders (Parser/Archive), which itself
ports romhack's sonic_riders_lzss.

Usage:
  python riders.py decompress <in> <out>
  python riders.py compress   <in> <out>
  python riders.py unpack     <archive (compressed or raw)> <outdir>
  python riders.py pack       <dir created by unpack> <out> [--compress]
  python riders.py info       <archive>
"""
import json
import os
import struct
import sys

SIG = 0x80000001
GC_START = 0x20


# ---------------------------------------------------------------- compression
def is_compressed(data):
    return len(data) >= 8 and struct.unpack_from(">I", data, 0)[0] == SIG


def decompress(data):
    size = struct.unpack_from(">I", data, 4)[0]
    out = bytearray(size)
    pos = GC_START * 8  # bit position
    o = 0
    buf = data
    n = len(buf)

    def read8(bp):
        i, r = bp >> 3, bp & 7
        if r == 0:
            return buf[i]
        b2 = buf[i + 1] if i + 1 < n else 0
        return ((buf[i] << r) | (b2 >> (8 - r))) & 0xFF

    while o < size:
        flag = (buf[pos >> 3] >> (7 - (pos & 7))) & 1
        pos += 1
        if flag:
            off = read8(pos)
            ln = read8(pos + 8)
            pos += 16
            s = o - off
            if s + ln <= o:
                out[o:o + ln] = out[s:s + ln]
            else:
                for k in range(ln):
                    out[o + k] = out[s + k]
            o += ln
        else:
            out[o] = read8(pos)
            pos += 8
            o += 1
    return bytes(out)


class _BitWriter:
    def __init__(self):
        self.out = bytearray()
        self.acc = 0
        self.nbits = 0

    def bits(self, value, count):
        self.acc = (self.acc << count) | value
        self.nbits += count
        while self.nbits >= 8:
            self.nbits -= 8
            self.out.append((self.acc >> self.nbits) & 0xFF)
        self.acc &= (1 << self.nbits) - 1

    def finish(self):
        if self.nbits:
            self.out.append((self.acc << (8 - self.nbits)) & 0xFF)
            self.nbits = 0
            self.acc = 0
        return bytes(self.out)


def compress(data):
    """Greedy LZ77 with 255-byte window / 255-byte max length (hash-chain search)."""
    w = _BitWriter()
    n = len(data)
    heads = {}  # 2-byte key -> list of recent positions
    i = 0
    while i < n:
        best_len, best_off = 0, 0
        if i + 1 < n:
            key = data[i:i + 2]
            cands = heads.get(key)
            if cands:
                lim = min(255, n - i)
                for p in reversed(cands):
                    off = i - p
                    if off > 255:
                        break
                    ln = 2
                    while ln < lim and data[p + ln] == data[i + ln]:
                        ln += 1
                    if ln > best_len:
                        best_len, best_off = ln, off
                        if ln == lim:
                            break
        step = best_len if best_len >= 2 else 1
        if best_len >= 2:
            w.bits(1, 1)
            w.bits(best_off, 8)
            w.bits(best_len, 8)
        else:
            w.bits(0, 1)
            w.bits(data[i], 8)
        for k in range(i, i + step):
            if k + 1 < n:
                lst = heads.setdefault(data[k:k + 2], [])
                lst.append(k)
                if len(lst) > 64 and k - lst[0] > 255:
                    del lst[:len(lst) - 32]
        i += step
    header = struct.pack(">II", SIG, n) + b"\0" * (GC_START - 8)
    return header + w.finish()


# ------------------------------------------------------------------- archives
def read_archive(data):
    count = struct.unpack_from(">I", data, 0)[0]
    p = 4
    file_counts = list(data[p:p + count])
    p += count
    p = (p + 3) & ~3
    first_idx = list(struct.unpack_from(">%dH" % count, data, p))
    p += 2 * count
    ids = list(struct.unpack_from(">%dH" % count, data, p))
    p += 2 * count
    total = sum(file_counts)
    offsets = list(struct.unpack_from(">%dI" % total, data, p))
    groups = []
    k = 0
    for g in range(count):
        files = []
        for _ in range(file_counts[g]):
            off = offsets[k]
            nxt = k + 1
            while nxt < total and offsets[nxt] == 0:
                nxt += 1
            end = offsets[nxt] if nxt < total else len(data)
            files.append(data[off:end] if off > 0 else b"")
            k += 1
        groups.append({"id": ids[g], "first": first_idx[g], "files": files})
    return groups


def write_archive(groups, align=0x20):
    count = len(groups)
    total = sum(len(g["files"]) for g in groups)
    hdr = bytearray(struct.pack(">I", count))
    hdr += bytes(len(g["files"]) for g in groups)
    while len(hdr) % 4:
        hdr.append(0)
    firsts, cum = [], 0                     # start index of each group in the file table:
    for g in groups:                         # always recomputed (groups may be added / removed)
        firsts.append(cum)
        cum += len(g["files"])
    hdr += struct.pack(">%dH" % count, *firsts)
    hdr += struct.pack(">%dH" % count, *[g["id"] for g in groups])
    off_pos = len(hdr)
    hdr += b"\0" * (4 * total)
    body = bytearray(hdr)
    offsets = []
    for g in groups:
        for f in g["files"]:
            if not f:
                offsets.append(0)
                continue
            while len(body) % align:
                body.append(0)
            offsets.append(len(body))
            body += f
    struct.pack_into(">%dI" % total, body, off_pos, *offsets)
    return bytes(body)


def guess_ext(b):
    if not b:
        return "empty"
    m4 = b[:4]
    known = {b"GCAX": "gcax", b"gcax": "gcax", b"NGIF": "gno", b"NGTL": "gno",
             b"NGOB": "gno", b"NGNL": "gno", b"NGMO": "gnm", b"GVRT": "gvr",
             b"GBIX": "gvr", b"AFS\0": "afs"}
    for k, v in known.items():
        if m4 == k:
            return v
    if b[:2] == b"\x80\x00":
        return "adx"
    return "bin"


def main():
    cmd = sys.argv[1]
    if cmd == "decompress":
        open(sys.argv[3], "wb").write(decompress(open(sys.argv[2], "rb").read()))
    elif cmd == "compress":
        open(sys.argv[3], "wb").write(compress(open(sys.argv[2], "rb").read()))
    elif cmd in ("unpack", "info"):
        data = open(sys.argv[2], "rb").read()
        comp = is_compressed(data)
        if comp:
            data = decompress(data)
        groups = read_archive(data)
        if cmd == "info":
            print(f"compressed={comp} size={len(data)} groups={len(groups)}")
            for gi, g in enumerate(groups):
                sizes = [len(f) for f in g["files"]]
                exts = [guess_ext(f) for f in g["files"]]
                print(f"  [{gi:2d}] id=0x{g['id']:04X} first={g['first']} files={len(sizes)} {list(zip(exts, sizes))}")
            return
        out = sys.argv[3]
        os.makedirs(out, exist_ok=True)
        manifest = {"compressed": comp, "groups": []}
        for gi, g in enumerate(groups):
            names = []
            for fi, f in enumerate(g["files"]):
                name = f"{gi:02d}_{g['id']:04X}_{fi:02d}.{guess_ext(f)}"
                if f:
                    open(os.path.join(out, name), "wb").write(f)
                names.append(name if f else None)
            manifest["groups"].append({"id": g["id"], "first": g["first"], "files": names})
        json.dump(manifest, open(os.path.join(out, "manifest.json"), "w"), indent=1)
        print(f"unpacked {len(groups)} groups to {out}")
    elif cmd == "pack":
        src = sys.argv[2]
        man = json.load(open(os.path.join(src, "manifest.json")))
        groups = []
        for g in man["groups"]:
            files = [open(os.path.join(src, n), "rb").read() if n else b"" for n in g["files"]]
            groups.append({"id": g["id"], "first": g["first"], "files": files})
        data = write_archive(groups)
        if "--compress" in sys.argv or man.get("compressed"):
            data = compress(data)
        open(sys.argv[3], "wb").write(data)
        print(f"packed {len(data)} bytes")


if __name__ == "__main__":
    main()
