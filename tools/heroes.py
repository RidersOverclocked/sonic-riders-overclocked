"""Sonic Heroes (GameCube) file formats: PRS compression and ONE archives.

Usage:
  python heroes.py one <file.one> [outdir]     list / extract a ONE archive
"""
import os
import struct
import sys


# --------------------------------------------------------------------- PRS
def prs_decompress(src):
    """SEGA PRS (LZ77 with interleaved control bits, LSB first)."""
    out = bytearray()
    pos = 0
    ctrl = 0
    bits = 0
    n = len(src)

    def bit():
        nonlocal ctrl, bits, pos
        if bits == 0:
            ctrl = src[pos]
            pos += 1
            bits = 8
        b = ctrl & 1
        ctrl >>= 1
        bits -= 1
        return b

    while pos < n:
        if bit():
            out.append(src[pos])
            pos += 1
            continue
        if bit():
            if pos + 1 >= n:
                break
            data = src[pos] | (src[pos + 1] << 8)
            pos += 2
            if data == 0:
                break
            offset = (data >> 3) - 0x2000
            size = data & 7
            if size == 0:
                size = src[pos] + 1
                pos += 1
            else:
                size += 2
        else:
            size = ((bit() << 1) | bit()) + 2
            offset = src[pos] - 0x100
            pos += 1
        start = len(out) + offset
        if start < 0:
            raise ValueError("PRS: bad offset")
        if -offset >= size:
            out += out[start:start + size]
        else:
            for k in range(size):
                out.append(out[start + k])
    return bytes(out)


# --------------------------------------------------------------------- ONE
def read_one(data):
    """-> list of (name, decompressed bytes)"""
    size = struct.unpack_from("<I", data, 4)[0] + 0xC
    names_size = struct.unpack_from("<I", data, 0x10)[0]
    names = []
    for i in range(names_size // 64):
        raw = data[0x18 + i * 64:0x18 + (i + 1) * 64]
        names.append(raw.split(b"\0")[0].decode("latin-1"))
    p = 0x18 + names_size
    out = []
    while p + 12 <= min(size, len(data)):
        idx, csize, ver = struct.unpack_from("<III", data, p)
        p += 12
        blob = data[p:p + csize]
        p += csize
        out.append((names[idx] if idx < len(names) else f"#{idx}", prs_decompress(blob)))
    return out


def read_one_shadow(data):
    """Shadow the Hedgehog ONE ("One Ver 0.60"): u32 count @0x1C, entries @0xB0 of 0x38 bytes:
    name[0x2C], u32 size (uncompressed), u32 offset (+0x0C), u32 1; data PRS compressed."""
    n = struct.unpack_from("<I", data, 0x1C)[0]
    ents = []
    for i in range(n):
        o = 0xB0 + 0x38 * i
        name = data[o:o + 0x2C].split(bytes(1))[0].decode("latin-1")
        size, off = struct.unpack_from("<II", data, o + 0x2C)
        ents.append((name, size, off))
    out = []
    for i, (name, size, off) in enumerate(ents):
        end = ents[i + 1][2] + 0x0C if i + 1 < n else len(data)
        blob = prs_decompress(data[off + 0x0C:end])            # offsets count from after the 12-byte header
        out.append((name, blob[:size]))
    return out


def read_any_one(data):
    if data[0x0C:0x18] == b"One Ver 0.60":
        return read_one_shadow(data)
    return read_one(data)


# --------------------------------------------------------------------- layout
# Object layout (s01_P1.bin / s01_DB.bin): 0x18000 bytes of 0x30-byte entries, then misc data
# (0x24 bytes per entry). Entry: pos 3 x f32, rot 3 x u32 (BAMS, 65536 = 360 deg), list u8 @0x28,
# type u8 @0x29, misc index u32 @0x2C. Big endian.
OBJECT_NAMES = {(0, 0): "Ring", (0, 1): "Feder", (0, 2): "Dreifachfeder"}


def read_layout(data):
    out = []
    for i in range(0x18000 // 0x30):
        e = data[i * 0x30:(i + 1) * 0x30]
        if len(e) < 0x30:
            break
        lst, typ = e[0x28], e[0x29]
        if lst == 0 and typ == 0 and not any(e[:12]):
            continue
        pos = struct.unpack_from(">3f", e, 0)
        rot = [v * 360.0 / 65536 for v in struct.unpack_from(">3i", e, 12)]
        misc_i = struct.unpack_from(">I", e, 0x2C)[0]
        mo = 0x18000 + 0x24 * misc_i + 4
        misc = data[mo:mo + 0x20]
        obj = {"index": i, "list": lst, "type": typ, "pos": [round(v, 2) for v in pos],
               "rot": [round(v, 2) for v in rot], "name": OBJECT_NAMES.get((lst, typ), f"Objekt {lst:02X}/{typ:02X}")}
        if (lst, typ) in ((0, 1), (0, 2)) and len(misc) >= 4:
            obj["power"] = round(struct.unpack_from(">f", misc, 0)[0], 3)
        out.append(obj)
    return out


if __name__ == "__main__":
    if sys.argv[1] == "one":
        files = read_one(open(sys.argv[2], "rb").read())
        outdir = sys.argv[3] if len(sys.argv) > 3 else None
        if outdir:
            os.makedirs(outdir, exist_ok=True)
        for name, blob in files:
            print(f"{len(blob):9d}  {name}")
            if outdir:
                open(os.path.join(outdir, name), "wb").write(blob)
    elif sys.argv[1] == "layout":                    # layout <bin...> <out.json>
        import json
        objs = []
        for f in sys.argv[2:-1]:
            for o in read_layout(open(f, "rb").read()):
                o["file"] = os.path.basename(f)
                objs.append(o)
        json.dump({"units": "heroes", "objects": objs}, open(sys.argv[-1], "w"), indent=0)
        from collections import Counter
        print(len(objs), "objects;", Counter(o["name"] for o in objs).most_common(12))
