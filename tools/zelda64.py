"""Zelda 64 engine (Ocarina of Time, Majora's Mask): scenes -> library levels.

ROM layout (documented by the zeldaret decompilation projects):
  - dmadata: file table, 16-byte entries (vromStart, vromEnd, romStart, romEnd); romEnd 0 = stored uncompressed,
    otherwise Yaz0 at romStart. Found by its first entry (0, 0x1060, 0, 0).
  - scene table and object table: arrays of (vromStart, vromEnd) pairs inside the "code" file. Found by content:
    the longest run of entries whose pairs are dmadata files (stride 20 = OoT scenes, 16 = MM scenes, 8 = objects).
  - scene / room headers: 8-byte commands. 0x03 collision, 0x04 room list, 0x07 keep object, 0x0A room mesh, 0x14 end.
  - room meshes: F3DEX2 display lists, 16-byte vertices (s16 xyz, s16 st, rgba / normal).
  - collision: CollisionHeader (vertex list, 16-byte polygons).

Output: strecken/_oot/<id>/ and strecken/_mm/<id>/ (level.bin/json + tex), plus <id>_kollision (collision only).

Usage:
  python zelda64.py <rom.z64|.n64|.v64> [scene ids, e.g. 0x51]   -> all scenes or the listed ones
  python zelda64.py info <rom>
"""
import json
import os
import struct
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_level  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")

# names of scenes and objects: from the decompilation tables (tools/zelda64_namen.json)
_NAMEN = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "zelda64_namen.json"), encoding="utf-8"))


def szenen_name(spiel, sid):
    return _NAMEN.get(spiel, {}).get("szenen", {}).get("%02x" % sid)


def objekt_name(spiel, oid):
    n = _NAMEN.get(spiel, {}).get("objekte", {}).get("%03x" % oid)
    return n[7:] if n and n.startswith("object_") else n


SPIEL = {"NZL": "oot", "CZL": "oot", "NZS": "mm"}


# ------------------------------------------------------------------ ROM, Yaz0, dmadata
def rom_lesen(path):
    b = bytearray(open(path, "rb").read())
    kopf = bytes(b[:4])
    if kopf == b"\x37\x80\x40\x12":                    # .v64: byte-swapped 16-bit words
        a = np.frombuffer(b, ">u2").byteswap()
        b = bytearray(a.tobytes())
    elif kopf == b"\x40\x12\x37\x80":                  # .n64 little-endian words
        a = np.frombuffer(b, ">u4").byteswap()
        b = bytearray(a.tobytes())
    elif kopf != b"\x80\x37\x12\x40":
        raise ValueError("kein N64-ROM (Kopf %s)" % kopf.hex())
    return bytes(b)


def spiel_von_rom(rom):
    code = rom[0x3B:0x3E].decode("latin-1")
    return SPIEL.get(code), rom[0x3B:0x3F].decode("latin-1")


def yaz0(src, off=0):
    assert src[off:off + 4] == b"Yaz0", "kein Yaz0"
    size = struct.unpack_from(">I", src, off + 4)[0]
    dst = bytearray(size)
    s, d = off + 16, 0
    while d < size:
        code = src[s]
        s += 1
        for bit in range(7, -1, -1):
            if d >= size:
                break
            if code >> bit & 1:
                dst[d] = src[s]
                d += 1
                s += 1
            else:
                b1, b2 = src[s], src[s + 1]
                s += 2
                dist = ((b1 & 0x0F) << 8 | b2) + 1
                n = b1 >> 4
                if n == 0:
                    n = src[s] + 0x12
                    s += 1
                else:
                    n += 2
                st = d - dist
                if dist >= n:
                    dst[d:d + n] = dst[st:st + n]
                    d += n
                else:
                    for i in range(n):
                        dst[d] = dst[st + i]
                        d += 1
    return bytes(dst)


class Rom:
    def __init__(self, path):
        self.rom = rom_lesen(path)
        self.spiel, self.code = spiel_von_rom(self.rom)
        i = self.rom.find(b"\0\0\0\0\0\0\x10\x60\0\0\0\0\0\0\0\0")
        if i < 0:
            raise ValueError("Dateitabelle (dmadata) nicht gefunden")
        self.dma = []
        while True:
            e = struct.unpack_from(">4I", self.rom, i + 16 * len(self.dma))
            if e == (0, 0, 0, 0) and self.dma:
                break
            self.dma.append(e)
        self.by_vrom = {e[0]: k for k, e in enumerate(self.dma)}
        self._cache = {}

    def datei(self, k):
        if k not in self._cache:
            vs, ve, ps, pe = self.dma[k]
            if ps == 0xFFFFFFFF:
                data = b""
            elif pe == 0:
                data = self.rom[ps:ps + ve - vs]
            else:
                data = yaz0(self.rom, ps)
            self._cache[k] = data
        return self._cache[k]

    def datei_vrom(self, vs):
        k = self.by_vrom.get(vs)
        return None if k is None else self.datei(k)

    def tabelle(self, schritt, mind=30, max_dateien=80, luecke=2):
        """table of (vromStart, vromEnd) entries with the given stride inside the first files ("code"):
        the run with the most entries that are dmadata files; zero entries and up to `luecke` foreign entries
        in a row (files missing in this version) are allowed inside"""
        paare = {(e[0], e[1]) for e in self.dma}
        best = (0, None, 0, 0)
        for k in range(min(max_dateien, len(self.dma))):
            vs, ve = self.dma[k][:2]
            if ve - vs < 0x10000:
                continue
            d = self.datei(k)
            a = np.frombuffer(d[:len(d) // 4 * 4], ">u4")
            w = schritt // 4
            for start in range(w):
                n = (len(a) - start) // w
                if n < mind:
                    continue
                mm = a[start:start + n * w].reshape(n, w)
                m = mm[:, :2]
                echt = np.array([(int(x), int(y)) in paare and x != 0 for x, y in m])
                if w == 4:                              # an 8-byte table read with stride 16: not this one
                    echt &= ~np.array([(int(x), int(y)) in paare for x, y in mm[:, 2:4]])
                null = (m[:, 0] == 0) & (m[:, 1] == 0)
                i = 0
                while i < n:
                    if not echt[i]:
                        i += 1
                        continue
                    j, schlecht, letzt, zahl = i, 0, i, 0
                    while j < n and schlecht <= luecke:
                        if echt[j]:
                            zahl, letzt, schlecht = zahl + 1, j, 0
                        elif not null[j]:
                            schlecht += 1
                        j += 1
                    if zahl > best[0] and zahl >= 0.75 * (letzt - i + 1 - int(null[i:letzt + 1].sum())):
                        best = (zahl, k, (start * 4 + i * schritt), letzt - i + 1)
                    i = letzt + 1
        if best[1] is None or best[0] < mind:
            return []
        d = self.datei(best[1])
        anfang, n = best[2], best[3]
        tab = [struct.unpack_from(">2I", d, anfang + schritt * i) for i in range(n)]
        if schritt == 8:
            # object table: entry 0 empty, 1-3 = gameplay_keep, field_keep, dangeon_keep (all sizeable);
            # the run found may start a few entries early
            for i in range(min(16, len(tab) - 4)):
                if tab[i] == (0, 0) and all(tab[i + k][1] - tab[i + k][0] > 0x8000 for k in (1, 2, 3)):
                    return tab[i:]
            if all(tab[k][1] - tab[k][0] > 0x8000 for k in (0, 1, 2)):   # empty entry 0 not part of the run
                return [(0, 0)] + tab
        return tab


# ------------------------------------------------------------------ textures (N64, linear)
def _rgba16(v):
    v = v.astype(np.uint32)
    r = (v >> 11 & 31) * 255 // 31
    g = (v >> 6 & 31) * 255 // 31
    b = (v >> 1 & 31) * 255 // 31
    a = (v & 1) * 255
    return np.stack([r, g, b, a], -1).astype(np.uint8)


def textur(data, fmt, siz, w, h, pal=None):
    if w <= 0 or h <= 0 or w * h > 1 << 20:
        return None
    bits = 4 << siz
    n = w * h * bits // 8
    raw = np.frombuffer(data[:n].ljust(n, b"\0"), np.uint8)
    if bits == 4:
        px = np.stack([raw >> 4, raw & 15], -1).reshape(-1)
    elif bits == 8:
        px = raw
    elif bits == 16:
        px = raw.view(">u2")
    else:
        px = raw.view(">u4")
    px = px[:w * h]
    if fmt == 0 and siz == 2:
        rgba = _rgba16(px)
    elif fmt == 0 and siz == 3:
        rgba = np.stack([(px >> s & 255) for s in (24, 16, 8, 0)], -1).astype(np.uint8)
    elif fmt == 2:                                     # CI4 / CI8, palette RGBA16
        p = _rgba16(np.frombuffer((pal or b"").ljust(512, b"\0")[:512], ">u2"))
        rgba = p[px.astype(np.int64)]
    elif fmt == 3 and siz == 0:                        # IA4
        i = ((px >> 1) & 7) * 255 // 7
        rgba = np.stack([i, i, i, (px & 1) * 255], -1).astype(np.uint8)
    elif fmt == 3 and siz == 1:                        # IA8
        i = (px >> 4) * 17
        rgba = np.stack([i, i, i, (px & 15) * 17], -1).astype(np.uint8)
    elif fmt == 3 and siz == 2:                        # IA16
        i = px >> 8
        rgba = np.stack([i, i, i, px & 255], -1).astype(np.uint8)
    elif fmt == 4:                                     # I4 / I8
        i = (px * 17) if bits == 4 else px
        rgba = np.stack([i, i, i, i], -1).astype(np.uint8)
    else:
        return None
    return Image.fromarray(rgba.reshape(h, w, 4), "RGBA")


# ------------------------------------------------------------------ display lists
class Segmente:
    def __init__(self):
        self.s = {}

    def lies(self, addr, n):
        seg, off = addr >> 24 & 0xFF, addr & 0xFFFFFF
        d = self.s.get(seg)
        if d is None or off + n > len(d):
            return None
        return d[off:off + n]

    def daten(self, addr):
        seg, off = addr >> 24 & 0xFF, addr & 0xFFFFFF
        d = self.s.get(seg)
        return None if d is None or off >= len(d) else (d, off)


def dl_lesen(seg, addr, tris, texturen, tag, matrizen=None, info=None, basis=None):
    """walk a display list; tris: [(texname, ((p, uv, rgba) x3))]; texturen: name -> PIL image"""
    vbuf = [None] * 64
    tiles = [dict(fmt=0, siz=0, tmem=0, pal=0, w=32, h=32, uls=0, ult=0) for _ in range(8)]
    tmem_addr = {}
    st = dict(timg=None, tfmt=0, tsiz=0, tlut=None, scale=(1.0, 1.0), licht=False, prim=(255, 255, 255, 255))
    aktuell = {"name": None}
    mat = [basis]                             # vertex matrix; flex skeletons: G_MTX 0x0D000000 + 0x40*k
    stack = [addr]
    schritte = 0

    def tex_name():
        t = tiles[0]
        a = tmem_addr.get(t["tmem"])
        if a is None:
            return "", t
        name = "%s_%08x_%d%d_%dx%d" % (tag, a, t["fmt"], t["siz"], t["w"], t["h"])
        if t["fmt"] == 2:
            name += "_p%08x" % (st["tlut"] or 0)
        if name not in texturen:
            n = t["w"] * t["h"] * (4 << t["siz"]) // 8
            data = seg.lies(a, n)
            pal = seg.lies(st["tlut"], 512 if t["siz"] == 1 else 32) if (t["fmt"] == 2 and st["tlut"]) else None
            if pal is not None and t["siz"] == 0:
                pal = pal.ljust(512, b"\0")
            texturen[name] = textur(data, t["fmt"], t["siz"], t["w"], t["h"], pal) if data else None
        return name, t

    def tri(i0, i1, i2):
        if max(i0, i1, i2) >= 64:
            return
        vs = [vbuf[i] for i in (i0, i1, i2)]
        if any(v is None for v in vs):
            return
        if aktuell["name"] is None:
            aktuell["name"], aktuell["tile"] = tex_name()
        name, t = aktuell["name"], aktuell["tile"]
        out = []
        for (x, y, z, s, tt, c) in vs:
            u = (s / 32.0 * st["scale"][0] - t["uls"] / 4.0) / max(t["w"], 1)
            v = (tt / 32.0 * st["scale"][1] - t["ult"] / 4.0) / max(t["h"], 1)
            col = (255, 255, 255, c[3]) if st["licht"] else c
            out.append(((float(x), float(y), float(z)), (u, v), col))
        tris.append((name, tuple(out)))

    while stack and schritte < 200000:
        pc = stack.pop()
        while schritte < 200000:
            schritte += 1
            cmd = seg.lies(pc, 8)
            if cmd is None:
                break
            w0, w1 = struct.unpack(">II", cmd)
            op = w0 >> 24
            pc += 8
            if op == 0x01:                                       # G_VTX
                n = (w0 >> 12) & 0xFF
                v0 = ((w0 >> 1) & 0x7F) - n
                raw = seg.lies(w1, 16 * n)
                if raw is None:
                    continue
                for i in range(n):
                    x, y, z, _f, s, t = struct.unpack_from(">hhhHhh", raw, 16 * i)
                    c = tuple(raw[16 * i + 12:16 * i + 16])
                    if 0 <= v0 + i < 64:
                        if mat[0] is not None:
                            m = mat[0]
                            x, y, z = (m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
                                       m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
                                       m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3])
                        vbuf[v0 + i] = (x, y, z, s, t, c)
            elif op == 0x05:                                     # G_TRI1
                tri((w0 >> 16 & 0xFF) // 2, (w0 >> 8 & 0xFF) // 2, (w0 & 0xFF) // 2)
            elif op in (0x06, 0x07):                             # G_TRI2 / G_QUAD
                tri((w0 >> 16 & 0xFF) // 2, (w0 >> 8 & 0xFF) // 2, (w0 & 0xFF) // 2)
                tri((w1 >> 16 & 0xFF) // 2, (w1 >> 8 & 0xFF) // 2, (w1 & 0xFF) // 2)
            elif op == 0xDE:                                     # G_DL
                if (w0 >> 16 & 0xFF) == 0:
                    stack.append(pc)
                pc = w1
            elif op == 0xDF:                                     # G_ENDDL
                break
            elif op == 0xDA:                                     # G_MTX
                if matrizen is not None and w1 >> 24 == 0x0D:
                    i = (w1 & 0xFFFFFF) // 0x40
                    if i < len(matrizen) and matrizen[i] is not None:
                        mat[0] = matrizen[i]
                        if info is not None:
                            info["flex"] = True
            elif op == 0xE1:                                     # G_RDPHALF_1 (target of G_BRANCH_Z)
                st["half1"] = w1
            elif op == 0x04:                                     # G_BRANCH_Z: LOD - take the near (detailed) branch
                if st.get("half1"):
                    pc = st["half1"]
            elif op == 0xD7:                                     # G_TEXTURE
                st["scale"] = (((w1 >> 16) & 0xFFFF) / 65536.0 or 1.0, (w1 & 0xFFFF) / 65536.0 or 1.0)
            elif op == 0xD9:                                     # G_GEOMETRYMODE
                clear, setb = (~w0) & 0xFFFFFF, w1
                st["licht"] = bool(((1 if st["licht"] else 0) * 0x20000 & ~clear | setb) & 0x20000)
            elif op == 0xFD:                                     # G_SETTIMG
                st["timg"], st["tfmt"], st["tsiz"] = w1, (w0 >> 21) & 7, (w0 >> 19) & 3
            elif op == 0xF5:                                     # G_SETTILE
                tl = tiles[(w1 >> 24) & 7]
                tl["fmt"], tl["siz"], tl["tmem"] = (w0 >> 21) & 7, (w0 >> 19) & 3, w0 & 0x1FF
                tl["pal"] = (w1 >> 20) & 15
                ms, mt = (w1 >> 4) & 15, (w1 >> 14) & 15
                tl["ms"], tl["mt"] = ms, mt
                aktuell["name"] = None
            elif op in (0xF3, 0xF4):                             # G_LOADBLOCK / G_LOADTILE
                tl = tiles[(w1 >> 24) & 7]
                tmem_addr[tl["tmem"]] = st["timg"]
                aktuell["name"] = None
            elif op == 0xF0:                                     # G_LOADTLUT
                st["tlut"] = st["timg"]
                aktuell["name"] = None
            elif op == 0xF2:                                     # G_SETTILESIZE
                tl = tiles[(w1 >> 24) & 7]
                tl["uls"], tl["ult"] = (w0 >> 12) & 0xFFF, w0 & 0xFFF
                tl["w"] = (((w1 >> 12) & 0xFFF) - tl["uls"]) // 4 + 1
                tl["h"] = ((w1 & 0xFFF) - tl["ult"]) // 4 + 1
                if tl.get("ms"):
                    tl["w"] = min(tl["w"], 1 << tl["ms"]) if tl["w"] > (1 << tl["ms"]) else tl["w"]
                if tl.get("mt"):
                    tl["h"] = min(tl["h"], 1 << tl["mt"]) if tl["h"] > (1 << tl["mt"]) else tl["h"]
                tl["uls"] = tl["ult"] = 0 if (w1 >> 24) & 7 == 0 and False else tl["uls"]
                aktuell["name"] = None
    return tris


# ------------------------------------------------------------------ scenes
def befehle(d, off):
    out = []
    for i in range(64):
        if off + 8 * i + 8 > len(d):
            break
        cmd, d1, d2 = d[off + 8 * i], d[off + 8 * i + 1], struct.unpack_from(">I", d, off + 8 * i + 4)[0]
        if cmd == 0x14:
            break
        out.append((cmd, d1, d2))
    return out


def kollision(scene, addr):
    off = addr & 0xFFFFFF
    nv = struct.unpack_from(">H", scene, off + 0x0C)[0]
    vp = struct.unpack_from(">I", scene, off + 0x10)[0] & 0xFFFFFF
    npl = struct.unpack_from(">H", scene, off + 0x14)[0]
    pp = struct.unpack_from(">I", scene, off + 0x18)[0] & 0xFFFFFF
    v = np.frombuffer(scene[vp:vp + 6 * nv], ">i2").reshape(nv, 3).astype(np.float32)
    p = np.frombuffer(scene[pp:pp + 16 * npl], ">u2").reshape(npl, 8)
    idx = np.stack([p[:, 1] & 0x1FFF, p[:, 2] & 0x1FFF, p[:, 3] & 0x1FFF], 1).astype(np.int64)
    idx = idx[(idx < nv).all(1)]
    return v[idx]                                                # [n, 3, 3]


def szene_lesen(rom, sid, eintrag, keeps):
    sd = rom.datei_vrom(eintrag[0])
    if not sd:
        return None
    cmds = befehle(sd, 0)
    seg = Segmente()
    seg.s[2] = sd
    raeume, koll, keep = [], None, 0
    for cmd, d1, d2 in cmds:
        if cmd == 0x04:
            o = d2 & 0xFFFFFF
            raeume = [struct.unpack_from(">2I", sd, o + 8 * i) for i in range(d1)]
        elif cmd == 0x03:
            koll = d2
        elif cmd == 0x07:
            keep = d2
    seg.s[4] = keeps.get(1, b"")
    if keep in keeps:
        seg.s[5] = keeps[keep]
    tris, texturen = [], {}
    tag = "%02x" % sid
    for rs, _re in raeume:
        rd = rom.datei_vrom(rs)
        if not rd:
            continue
        seg.s[3] = rd
        for cmd, d1, d2 in befehle(rd, 0):
            if cmd != 0x0A:
                continue
            mo = d2 & 0xFFFFFF
            typ = rd[mo]
            if typ == 1:
                continue
            n = rd[mo + 1]
            start = struct.unpack_from(">I", rd, mo + 4)[0] & 0xFFFFFF
            schritt = 8 if typ == 0 else 16
            for i in range(n):
                e = start + schritt * i
                opa, xlu = struct.unpack_from(">II", rd, e + (0 if typ == 0 else 8))
                for dl in (opa, xlu):
                    if dl >> 24 == 3:
                        # room-local texture names: same address in another room is another texture
                        dl_lesen(seg, dl, tris, texturen, tag + "r%x" % raeume.index((rs, _re)))
    k = kollision(sd, koll) if koll else None
    return tris, texturen, k


# ------------------------------------------------------------------ objects (models)
GUELTIG = {0x00, 0x01, 0x03, 0x04, 0x05, 0x06, 0x07, 0xD3, 0xD7, 0xD8, 0xD9, 0xDA, 0xDB, 0xDC, 0xDD, 0xDE, 0xDF, 0xE1,
           0xE2, 0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xED, 0xEE, 0xEF, 0xF0, 0xF1, 0xF2, 0xF3, 0xF4, 0xF5,
           0xF6, 0xF7, 0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF}


def dl_bloecke(d, sn=6):
    """display lists stored in an object file: runs of valid commands ending with G_ENDDL, at least one
    G_VTX + triangle; -> [(offset, referenced DL offsets)]"""
    out, i, n = [], 0, len(d) // 8 * 8
    while i < n:
        j, ok, vtx, tri, refs = i, True, False, False, []
        while j < n:
            op = d[j]
            if op not in GUELTIG:
                ok = False
                break
            if op == 0x01:
                vtx = vtx or d[j + 4] == sn
            elif op in (0x05, 0x06, 0x07):
                tri = True
            elif op == 0xDE and d[j + 4] == sn:
                refs.append(struct.unpack_from(">I", d, j + 4)[0] & 0xFFFFFF)
            j += 8
            if op == 0xDF:
                break
        if ok and j > i and d[j - 8] == 0xDF and (vtx and tri or refs):
            out.append((i, refs))
            i = j
        else:
            i = (j if not ok else i) + 8
    return out


def skelette(d, sn=6):
    """(limb table offset, count, flex) candidates: a pointer to a table of `count` limb pointers, each limb
    = jointPos s16x3, child u8, sibling u8, dl ptr (and a second dl ptr for LOD limbs)"""
    out = []
    for o in range(0, len(d) - 8, 4):
        p = struct.unpack_from(">I", d, o)[0]
        cnt = d[o + 4]
        if p >> 24 != sn or not 2 <= cnt <= 100 or d[o + 5:o + 8] != bytes(3):
            continue
        t = p & 0xFFFFFF
        if t + 4 * cnt > len(d):
            continue
        limbs = struct.unpack_from(">%dI" % cnt, d, t)
        if not all(l >> 24 == sn and (l & 0xFFFFFF) + 12 <= len(d) for l in limbs):
            continue
        gut = True
        for l in limbs:
            lo = l & 0xFFFFFF
            ch, sib = d[lo + 6], d[lo + 7]
            dl = struct.unpack_from(">I", d, lo + 8)[0]
            if (ch != 0xFF and ch >= cnt) or (sib != 0xFF and sib >= cnt) or (dl and dl >> 24 != sn):
                gut = False
                break
        if gut:
            out.append((o, t, cnt, False))
    return out


def animationen(d, sn=6):
    """AnimationHeader candidates: s16 frames, pad, frameData ptr, jointIndices ptr, u16 staticIndexMax"""
    out = []
    for o in range(0, len(d) - 16, 4):
        fr, pad, fd, ji, smax, pad2 = struct.unpack_from(">hHIIHH", d, o)
        if 0 < fr < 3000 and pad == 0 and pad2 == 0 and fd >> 24 == sn and ji >> 24 == sn                 and (fd & 0xFFFFFF) < len(d) and (ji & 0xFFFFFF) < len(d) and fd < ji:
            out.append((fd & 0xFFFFFF, ji & 0xFFFFFF, smax))
    return out


def _pose(d, anims, cnt):
    """frame 0 of the first animation that fits `cnt` limbs -> (root translation, [rotation per limb])"""
    for fd, ji, smax in anims:
        if ji + 6 * (cnt + 1) > len(d):
            continue
        idx = struct.unpack_from(">%dH" % (3 * (cnt + 1)), d, ji)
        nwerte = (ji - fd) // 2
        if max(idx) >= nwerte:
            continue
        werte = [struct.unpack_from(">h", d, fd + 2 * i)[0] for i in idx]
        return werte[:3], [werte[3 + 3 * i:6 + 3 * i] for i in range(cnt)]
    return None


def _mat(t, r):
    """T * Rz * Ry * Rx (Matrix_TranslateRotateZYX), r in binary angles"""
    import math
    ax, ay, az = (v * math.pi / 32768.0 for v in r)
    cx, sx, cy, sy, cz, sz = math.cos(ax), math.sin(ax), math.cos(ay), math.sin(ay), math.cos(az), math.sin(az)
    rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    m = np.eye(4)
    m[:3, :3] = rz @ ry @ rx
    m[:3, 3] = t
    return m


def skelett_lesen(seg, d, t, cnt, flex, tris, texturen, tag, anims=()):
    limbs = []
    for i in range(cnt):
        lo = struct.unpack_from(">I", d, t + 4 * i)[0] & 0xFFFFFF
        x, y, z = struct.unpack_from(">3h", d, lo)
        limbs.append(dict(p=(x, y, z), ch=d[lo + 6], sib=d[lo + 7], dl=struct.unpack_from(">I", d, lo + 8)[0]))
    pose = _pose(d, anims, cnt)
    welt = [None] * cnt

    def lauf(i, basis):
        while i != 0xFF and i < cnt and welt[i] is None:
            l = limbs[i]
            tr = pose[0] if (pose and i == 0) else l["p"]
            welt[i] = basis @ _mat(tr, pose[1][i] if pose else (0, 0, 0))
            if l["ch"] != 0xFF:
                lauf(l["ch"], welt[i])
            i = l["sib"]
    lauf(0, np.eye(4))
    # flex skeletons: matrix k = k-th limb that has a display list
    flexm = [welt[i].tolist() for i, l in enumerate(limbs) if l["dl"] and welt[i] is not None]
    benutzt = set()
    for i, l in enumerate(limbs):
        if not l["dl"] or welt[i] is None:
            continue
        benutzt.add(l["dl"] & 0xFFFFFF)
        info = {}
        vor = len(tris)
        dl_lesen(seg, l["dl"], tris, texturen, tag, matrizen=flexm, info=info, basis=welt[i].tolist())
        if info.get("flex"):
            pass                                # vertices placed per G_MTX
        del vor
    return benutzt


def objekt_lesen(rom, oid, eintrag, keeps):
    d = rom.datei_vrom(eintrag[0])
    if not d:
        return []
    seg = Segmente()
    sn = 4 if oid == 1 else 5 if oid in (2, 3) else 6       # keeps live in segments 4 / 5
    seg.s[4] = keeps.get(1, b"")
    seg.s[sn] = d
    tag = "o%03x" % oid
    modelle, texturen = [], {}
    benutzt = set()
    sk = skelette(d, sn)
    anims = animationen(d, sn) if sk else []
    for k, (o, t, cnt, flex) in enumerate(sk):
        tris = []
        benutzt |= skelett_lesen(seg, d, t, cnt, flex, tris, texturen, tag, anims)
        if tris:
            modelle.append(("%s_skelett_%06x" % (tag, o), tris))
    bloecke = dl_bloecke(d, sn)
    referenziert = {r for _o, refs in bloecke for r in refs}
    for o, _refs in bloecke:
        if o in referenziert or o in benutzt:
            continue
        tris = []
        dl_lesen(seg, sn << 24 | o, tris, texturen, tag)
        if tris:
            modelle.append(("%s_dl_%06x" % (tag, o), tris))
    return modelle, texturen


def objekte_schreiben(rom, objekte, keeps, melde, nur=None):
    from model_library import write_archive_models
    out = os.path.join(LIB, "_" + rom.spiel)
    mdir, tdir = os.path.join(out, "models"), os.path.join(out, "textures")
    os.makedirs(mdir, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    summe_m = summe_t = 0
    for oid, e in enumerate(objekte):
        if not e[0] or (nur and oid not in nur):
            continue
        try:
            r = objekt_lesen(rom, oid, e, keeps)
        except Exception as ex:                 # noqa: BLE001
            melde("  Objekt %03x: übersprungen (%s)" % (oid, ex))
            continue
        if not r or not r[0]:
            continue
        modelle, texturen = r
        on = objekt_name(rom.spiel, oid)
        name = "objekt_%03x" % oid + ("_" + on if on else "")
        os.makedirs(os.path.join(tdir, name), exist_ok=True)
        for tn, im in texturen.items():
            if im is not None:
                im.save(os.path.join(tdir, name, tn + ".png"))
        archiv = []
        for mn, tris in modelle:
            mats = sorted({t for t, _ in tris})
            mi = {m: i for i, m in enumerate(mats)}
            archiv.append((mn, {"materials": [{"texture": m if texturen.get(m) is not None else None} for m in mats],
                                "meshes": [{"material": mi[t], "tris": [tri]} for t, tri in tris]}))
        summe_m += write_archive_models(os.path.join(mdir, name), archiv)
        summe_t += sum(1 for im in texturen.values() if im is not None)
    melde("  %d Modelle, %d Texturen aus %d Objekten" % (summe_m, summe_t, len(objekte)))


def einlesen(path, nur=None, melde=print):
    rom = Rom(path)
    if not rom.spiel:
        raise ValueError("ROM %s wird nicht unterstützt (nur Ocarina of Time und Majora's Mask)" % rom.code)
    out = os.path.join(LIB, "_" + rom.spiel)
    os.makedirs(out, exist_ok=True)
    szenen = rom.tabelle(20 if rom.spiel == "oot" else 16)
    objekte = rom.tabelle(8, mind=100)
    melde("%s (%s): %d Dateien, %d Szenen, %d Objekte" % (rom.spiel, rom.code, len(rom.dma), len(szenen), len(objekte)))
    keeps = {}
    for oid in (1, 2, 3):                       # gameplay_keep, field_keep, dangeon_keep
        if oid < len(objekte) and objekte[oid][0]:
            keeps[oid] = rom.datei_vrom(objekte[oid][0]) or b""
    index_p = os.path.join(out, "index.json")
    index = json.load(open(index_p)) if os.path.exists(index_p) else {}
    for sid, e in enumerate(szenen):
        if nur and sid not in nur:
            continue
        if not e[0]:
            continue
        try:
            r = szene_lesen(rom, sid, e, keeps)
        except Exception as ex:                 # noqa: BLE001 - a broken scene must not stop the rest
            melde("  Szene %02x: übersprungen (%s)" % (sid, ex))
            continue
        if not r:
            continue
        tris, texturen, k = r
        sn = szenen_name(rom.spiel, sid)
        name = "szene_%02x" % sid + ("_" + sn if sn else "")
        if len(tris) >= 20:
            daten = [(t, 0, 0, tri) for t, tri in tris]
            bilder = [(n, im) for n, im in texturen.items() if im is not None]
            meta = export_level.write_level(daten, ["visible"], os.path.join(out, name), bilder,
                                            "%s:%s:szene %02x" % (rom.spiel, rom.code, sid), units=rom.spiel)
            index[name] = {"id": name, "szene": sid, "triangles": meta["triangles"], "materials": len(meta["materials"])}
            fehlt = sum(1 for im in texturen.values() if im is None)
            melde("  %s: %d Dreiecke, %d Texturen%s" % (name, meta["triangles"], len(bilder),
                                                      (", %d nicht lesbar" % fehlt) if fehlt else ""))
        if k is not None and len(k):
            grau = (150, 150, 150, 255)
            daten = [("", 1, 0, tuple((tuple(map(float, p)), (0.0, 0.0), grau) for p in tri)) for tri in k]
            export_level.write_level(daten, ["visible", "kollision"], os.path.join(out, name + "_kollision"), (),
                                     "%s:%s:szene %02x kollision" % (rom.spiel, rom.code, sid), units=rom.spiel)
            index[name + "_kollision"] = {"id": name + "_kollision", "szene": sid, "triangles": int(len(k))}
    json.dump(index, open(index_p, "w"), indent=1)
    if not nur:
        objekte_schreiben(rom, objekte, keeps, melde)
    return rom.spiel


def main(a):
    if a and a[0] == "info":
        rom = Rom(a[1])
        sz = rom.tabelle(20 if rom.spiel == "oot" else 16)
        ob = rom.tabelle(8, mind=100)
        print(rom.spiel, rom.code, "Dateien", len(rom.dma), "Szenen", len(sz), "Objekte", len(ob))
        for i, e in enumerate(sz):
            print("  %02x %-28s %08x-%08x" % (i, szenen_name(rom.spiel, i) or "-", *e))
        return
    nur = [int(x, 0) for x in a[1:]] or None
    einlesen(a[0], nur)


if __name__ == "__main__":
    main(sys.argv[1:])
