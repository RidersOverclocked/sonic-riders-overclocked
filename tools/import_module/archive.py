"""Compression and archives of Nintendo consoles (Wii, 3DS, Wii U):
Yaz0 (.szs), LZ10/LZ11 (3DS, "LZ77" wrapper of the Wii), U8 (.arc), RARC, SARC (3DS / Wii U, both byte
orders), DARC (3DS), GARC (3DS), zlib with 4-byte size (Wii U)."""
import struct
import zlib

NAME = "Nintendo-Archive"
PRIO = 10

ENDUNG_NACH_KENNUNG = {b"bres": ".brres", b"CGFX": ".bcres", b"BCH\0": ".bch", b"FRES": ".bfres", b"SARC": ".sarc",
                       b"Yaz0": ".szs", b"U\xaa8-": ".arc", b"RARC": ".arc", b"darc": ".arc", b"CRAG": ".garc",
                       b"RKMD": ".kmp", b"DMDC": ".kmp", b"BY\0\x02": ".byaml", b"YB\x02\0": ".byaml",
                       b"Gfx2": ".gtx", b"CTPK": ".ctpk", b"FLIM": ".bflim", b"CLIM": ".bclim"}


def yaz0(src):
    size = struct.unpack_from(">I", src, 4)[0]
    dst = bytearray(size)
    s, d, n = 16, 0, len(src)
    while d < size and s < n:
        code = src[s]
        s += 1
        for bit in (0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1):
            if d >= size:
                break
            if code & bit:
                dst[d] = src[s]
                d += 1
                s += 1
            else:
                b1, b2 = src[s], src[s + 1]
                s += 2
                dist = ((b1 & 0x0F) << 8 | b2) + 1
                ln = b1 >> 4
                if ln == 0:
                    ln = src[s] + 0x12
                    s += 1
                else:
                    ln += 2
                st = d - dist
                if dist >= ln:
                    dst[d:d + ln] = dst[st:st + ln]
                else:                                    # overlapping: repeat the pattern
                    pat = dst[st:d]
                    rep = (pat * (ln // dist + 1))[:ln]
                    dst[d:d + ln] = rep
                d += ln
    return bytes(dst)


def lz1x(src, o=0):
    """LZ10 / LZ11 (GBA / DS / 3DS); raises on broken data"""
    typ = src[o]
    size = int.from_bytes(src[o + 1:o + 4], "little")
    s = o + 4
    if size == 0:
        size = struct.unpack_from("<I", src, s)[0]
        s += 4
    dst = bytearray(size)
    d, n = 0, len(src)
    while d < size:
        flags = src[s]
        s += 1
        for bit in (0x80, 0x40, 0x20, 0x10, 8, 4, 2, 1):
            if d >= size:
                break
            if not flags & bit:
                dst[d] = src[s]
                d += 1
                s += 1
                continue
            if typ == 0x10:
                b1, b2 = src[s], src[s + 1]
                s += 2
                ln = (b1 >> 4) + 3
                dist = ((b1 & 15) << 8 | b2) + 1
            else:
                b1 = src[s]
                ind = b1 >> 4
                if ind == 0:
                    ln = ((b1 & 15) << 4 | src[s + 1] >> 4) + 0x11
                    dist = ((src[s + 1] & 15) << 8 | src[s + 2]) + 1
                    s += 3
                elif ind == 1:
                    ln = ((b1 & 15) << 12 | src[s + 1] << 4 | src[s + 2] >> 4) + 0x111
                    dist = ((src[s + 2] & 15) << 8 | src[s + 3]) + 1
                    s += 4
                else:
                    ln = ind + 1
                    dist = ((b1 & 15) << 8 | src[s + 1]) + 1
                    s += 2
            st = d - dist
            if st < 0 or s > n:
                raise ValueError("LZ: ungültiger Verweis")
            if dist >= ln:
                dst[d:d + ln] = dst[st:st + ln]
            else:
                dst[d:d + ln] = (dst[st:d] * (ln // dist + 1))[:ln]
            d += ln
    return bytes(dst), s


def _lz_versuch(name, d):
    """plausible LZ10/11 stream (3DS files often carry no extension for it)"""
    if d[:1] not in (b"\x10", b"\x11") or len(d) < 8 or len(d) > 1 << 26:
        return None
    size = int.from_bytes(d[1:4], "little") or struct.unpack_from("<I", d, 4)[0]
    if not (len(d) <= size * 1.2 + 16 and size <= len(d) * 30):
        return None
    try:
        out, used = lz1x(d)
    except (IndexError, ValueError):
        return None
    if used < len(d) - 32 and not name.lower().endswith((".lz", ".cmp", ".lz77", ".lzs")):
        return None
    return out


def u8(d):
    root, _hs, _do = struct.unpack_from(">III", d, 4)
    total = struct.unpack_from(">I", d, root + 8)[0]
    st = root + total * 12
    out, stapel = {}, [(total, "")]
    for i in range(1, total):
        while stapel and i >= stapel[-1][0]:
            stapel.pop()
        t = d[root + i * 12]
        no = int.from_bytes(d[root + i * 12 + 1:root + i * 12 + 4], "big")
        a, b = struct.unpack_from(">II", d, root + i * 12 + 4)
        e = d.index(b"\0", st + no)
        pfad = (stapel[-1][1] if stapel else "") + "/" + d[st + no:e].decode("latin-1")
        if t == 1:
            stapel.append((b, pfad))
        else:
            out[pfad.lstrip("/")] = d[a:a + b]
    return out


def rarc(d):
    fdo = struct.unpack_from(">I", d, 0x0C)[0] + 0x20
    _nn, no, _ne, eo, _ss, so = struct.unpack_from(">IIIIII", d, 0x20)
    no, eo, so = no + 0x20, eo + 0x20, so + 0x20
    out = {}

    def name(o):
        return d[so + o:d.index(b"\0", so + o)].decode("latin-1")

    def knoten(i, pfad, tiefe=0):
        _t, _nm, _h, cnt, first = struct.unpack_from(">4sIHHI", d, no + 16 * i)
        for k in range(cnt):
            _fid, _hh, flags, _p, nmo, off, size = struct.unpack_from(">HHBBHII", d, eo + 20 * (first + k))
            n = name(nmo)
            if n in (".", ".."):
                continue
            if flags & 0x02:
                if tiefe < 30:
                    knoten(off, pfad + n + "/", tiefe + 1)
            else:
                out[pfad + n] = d[fdo + off:fdo + off + size]
    knoten(0, "")
    return out


def sarc(d):
    e = "<" if d[6:8] == b"\xff\xfe" else ">"
    hl = struct.unpack_from(e + "H", d, 4)[0]
    doff = struct.unpack_from(e + "I", d, 0x0C)[0]
    n = struct.unpack_from(e + "H", d, hl + 6)[0]
    p = hl + 12
    nt = p + n * 16 + 8                                  # SFNT data
    out = {}
    for i in range(n):
        h, a, s, en = struct.unpack_from(e + "IIII", d, p + i * 16)
        data = d[doff + s:doff + en]
        if a >> 24:                                      # has a name
            no = (a & 0xFFFFFF) * 4
            nm = d[nt + no:d.index(b"\0", nt + no)].decode("utf-8", "replace")
        else:
            nm = "%08x%s" % (h, ENDUNG_NACH_KENNUNG.get(data[:4], ".bin"))
        out[nm] = data
    return out


def darc(d):
    _bom, _hl, _ver, _fs, to, tl, _do = struct.unpack_from("<HHIIIII", d, 4)
    n = struct.unpack_from("<I", d, to + 8)[0]
    nt = to + n * 12
    out, stapel = {}, [(n, "")]
    for i in range(1, n):
        while stapel and i >= stapel[-1][0]:
            stapel.pop()
        no, off, size = struct.unpack_from("<III", d, to + i * 12)
        ist_ordner = no >> 24
        no &= 0xFFFFFF
        e = nt + no
        while d[e:e + 2] != b"\0\0":
            e += 2
        nm = d[nt + no:e].decode("utf-16le")
        pfad = (stapel[-1][1] if stapel else "") + "/" + nm
        if ist_ordner:
            stapel.append((size, pfad))
        else:
            out[pfad.lstrip("/")] = d[off:off + size]
    return out


def garc(d):
    hl = struct.unpack_from("<I", d, 4)[0]
    data_off = struct.unpack_from("<I", d, 0x10)[0]
    p = hl
    # FATO
    assert d[p:p + 4] == b"OTAF"
    fato_len, n = struct.unpack_from("<IH", d, p + 4)
    offs = struct.unpack_from("<%dI" % n, d, p + 12)
    fatb = p + fato_len
    out = {}
    for i, o in enumerate(offs):
        q = fatb + 12 + o
        bits = struct.unpack_from("<I", d, q)[0]
        q += 4
        k = 0
        for b in range(32):
            if bits >> b & 1:
                s, e, _l = struct.unpack_from("<III", d, q + 12 * k)
                data = d[data_off + s:data_off + e]
                out["%04d_%d%s" % (i, b, ENDUNG_NACH_KENNUNG.get(data[:4], ".bin"))] = data
                k += 1
    return out


def erkenne(name, d):
    k = d[:4]
    if k in (b"Yaz0", b"U\xaa8-", b"RARC", b"SARC", b"darc", b"CRAG", b"LZ77"):
        return True
    if d[:1] in (b"\x10", b"\x11") and _lz_versuch(name, d) is not None:
        return True
    if name.lower().endswith((".zs", ".zlib", ".cmp")) and len(d) > 6 and d[4] == 0x78:
        return True
    return False


def lesen(name, d, ctx):
    k = d[:4]
    if k == b"Yaz0":
        return ctx.datei(name[:-4] if name.lower().endswith(".szs") else name + ".raw", yaz0(d))
    if k == b"LZ77":
        return ctx.datei(name, lz1x(d, 4)[0])
    if d[:1] in (b"\x10", b"\x11"):
        out = _lz_versuch(name, d)
        if out is not None:
            return ctx.datei(name + ".raw", out)
    if name.lower().endswith((".zs", ".zlib", ".cmp")) and d[4] == 0x78:
        return ctx.datei(name.rsplit(".", 1)[0], zlib.decompress(d[4:]))
    teile = {b"U\xaa8-": u8, b"RARC": rarc, b"SARC": sarc, b"darc": darc, b"CRAG": garc}[k](d)
    for n, data in teile.items():
        ctx.datei(name + "/" + n, data)
