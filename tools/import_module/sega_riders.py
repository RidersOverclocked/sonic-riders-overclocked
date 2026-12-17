"""SEGA Sonic Riders engine: Sonic Riders Zero Gravity (Wii) and other games with the same files.

  CRI CVM images (Image1.cvm ...: "CVMH" + ISO 9660 "CRI ROFS", unencrypted) - read from disk
  .P files: "OOCH" header (unpacked size at 0x0C, data from 0x800) + the LZSS of Sonic Riders (GameCube)
  "pack" archives: u16 group count, u16 0x0201, file counts[n], flags[n], first index[n], ids[n], offsets
  NGIF models (tools/gno_read.py), GCIX/GVRT texture archives
Stage geometry = groups 0x64-0x69 / 0xA5-0xA7 like Sonic Riders (GameCube); every other model is a
library part (object id = group id)."""
import os
import re
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NAME = "SEGA Riders-Engine (CVM/OOCH/pack/GNO)"
PRIO = 20
MAP_GROUPS = (0x64, 0x65, 0x66, 0x67, 0x68, 0x69, 0xA5, 0xA6, 0xA7)
# track files that become places: NN_1V (race, 1 player), BA/SB NN_1V (battle / survival), else models only
ORT_DATEI = re.compile(r"(^|/)((BA|SB)?\d\d_1V|\d{1,2}|\d{1,2}V)\.P(\.raw)?$", re.I)


# ------------------------------------------------------------------ CVM (on disk)
def _cvm_dateien(pfad):
    with open(pfad, "rb") as f:
        base = 0x1800

        def sec(n, c=1):
            f.seek(base + n * 0x800)
            return f.read(0x800 * c)
        pvd = sec(16)
        if pvd[1:6] != b"CD001":
            raise ValueError("CVM ohne ISO-9660-Teil (verschlüsselt?)")

        def rec(b, o):
            return (b[o], struct.unpack_from("<I", b, o + 2)[0], struct.unpack_from("<I", b, o + 10)[0], b[o + 25],
                    b[o + 33:o + 33 + b[o + 32]])
        out = []

        def ls(e, z, path, tiefe=0):
            d = sec(e, (z + 0x7FF) // 0x800)
            o = 0
            while o < len(d):
                if d[o] == 0:
                    o = (o // 0x800 + 1) * 0x800
                    continue
                ln, ee, zz, fl, n = rec(d, o)
                o += ln
                if n in (b"\0", b"\1"):
                    continue
                p = path + "/" + n.decode("latin-1").split(";")[0]
                if fl & 2:
                    if tiefe < 20:
                        ls(ee, zz, p, tiefe + 1)
                else:
                    out.append((p.lstrip("/"), base + ee * 0x800, zz))
        r = rec(pvd[156:190], 0)
        ls(r[1], r[2], "")
    return out


def erkenne_pfad(rel, kopf):
    return kopf[:4] == b"CVMH"


def lesen_pfad(rel, pfad, ctx):
    dateien = _cvm_dateien(pfad)
    ctx.melde("  %s: %d Dateien" % (rel, len(dateien)))
    with open(pfad, "rb") as f:
        for n, off, size in dateien:
            if n.upper().endswith((".SFD", ".ADX", ".AHX", ".AFS")):
                continue
            f.seek(off)
            ctx.unter_gruppe(os.path.basename(n), f.read(size))


# ------------------------------------------------------------------ OOCH / pack
def ooch(d):
    import riders
    size = struct.unpack_from(">I", d, 0x0C)[0]
    return riders.decompress(struct.pack(">II", riders.SIG, size) + bytes(0x18) + d[0x800:])


def pack(d):
    """-> [(group id, [file bytes])]"""
    n = struct.unpack_from(">H", d, 4)[0]
    counts = list(d[8:8 + n])
    p = (8 + 2 * n + 3) & ~3
    p += 2 * n                                          # first index
    ids = struct.unpack_from(">%dH" % n, d, p)
    p = (p + 2 * n + 3) & ~3
    tot = sum(counts)
    offs = struct.unpack_from(">%dI" % tot, d, p)
    ende = sorted(set(o for o in offs if o)) + [len(d)]
    nach = {o: ende[i + 1] for i, o in enumerate(ende[:-1])}
    out, k = [], 0
    for g in range(n):
        fs = []
        for o in offs[k:k + counts[g]]:
            fs.append(d[o:nach[o]] if o else b"")
        k += counts[g]
        out.append((ids[g], fs))
    return out


def tex_archiv(b):
    """GCIX texture archive -> [(name, PIL image or None)] or None"""
    if len(b) < 8:
        return None
    n, z, hf = struct.unpack_from(">HBB", b, 0)
    o = struct.unpack_from(">I", b, 4)[0] if n else 0
    if not (0 < n < 4000 and z == 0 and o < len(b) and b[o:o + 4] in (b"GCIX", b"GVRT")):
        return None
    import model_library
    offs = struct.unpack_from(">%dI" % n, b, 4)
    q = 4 + 4 * n + (n if hf else 0)
    out = []
    for k in range(n):
        e = b.index(b"\0", q)
        name = b[q:e].decode("latin-1").split("\\")[-1].replace("/", "_")
        q = e + 1
        try:
            img = model_library.gvr_png(b[offs[k]:])
        except Exception:                                # noqa: BLE001
            img = None
        out.append((name or "tex%03d" % k, img))
    return out


def gno_teile(b, texnamen, key):
    """NGIF -> parts [(texture key, P, UV, C)]"""
    import gno_read
    r = gno_read.read_gno(b)
    teile = []
    for m in r["meshes"]:
        if not m["tris"]:
            continue
        t = r["materials"][m["material"]]["texture"] if m["material"] < len(r["materials"]) else None
        t = t or ""
        if t.lower().endswith(".gvr"):
            t = t[:-4]
        if t.startswith("#"):
            k = int(t[1:])
            t = texnamen[k] if k < len(texnamen) else ""
        tr = m["tris"]
        P = np.array([[p for p, _uv, _c in tri] for tri in tr], np.float32)
        UV = np.array([[uv for _p, uv, _c in tri] for tri in tr], np.float32)
        C = np.array([[c for _p, _uv, c in tri] for tri in tr], np.uint8)
        teile.append((key(t) if t else "", P, UV, C))
    return teile


def erkenne(name, d):
    return d[:4] in (b"OOCH", b"pack")


def lesen(name, d, ctx):
    if d[:4] == b"OOCH":
        return ctx.datei(name + ".raw" if not name.endswith(".raw") else name, ooch(d))
    gruppen = pack(d)
    basis = os.path.basename(name).split(".")[0]
    ort = bool(ORT_DATEI.search(name))
    # textures: every archive of the file; map textures are referenced by index ("#k")
    karten_tex = []
    for gid, fs in gruppen:
        for i, b in enumerate(fs):
            arc = tex_archiv(b)
            if arc is None:
                continue
            namen = []
            for tn, img in arc:
                ctx.textur(tn, img)
                namen.append(tn)
            if gid in MAP_GROUPS:
                karten_tex = namen
    karte = []
    for gid, fs in gruppen:
        letzte_tex = []
        for i, b in enumerate(fs):
            arc = tex_archiv(b) if b[:4] != b"NGIF" else None
            if arc:
                letzte_tex = [a[0] for a in arc]
        for i, b in enumerate(fs):
            if b[:4] != b"NGIF":
                continue
            try:
                teile = gno_teile(b, karten_tex if gid in MAP_GROUPS else letzte_tex, ctx.tex_schluessel)
            except (ValueError, struct.error, IndexError):
                continue
            if not teile:
                continue
            if gid in MAP_GROUPS:
                karte += teile
            else:
                ctx.modell("%s_%04X_%d" % (basis, gid, i), teile)
    if karte:
        ctx.modell("%s_karte" % basis, karte, ort=ort)
