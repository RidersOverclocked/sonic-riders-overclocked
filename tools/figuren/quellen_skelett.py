"""Skelette der Wunschfiguren aus den eigenen ISO-Kopien lesen (nur lesend, Analyse-Karte).
J3D (Double Dash, Wind Waker): JNT1 Gelenke + INF1 Baum + EVP1/DRW1 Gewichte.
    py quellen_skelett.py <iso> <datei-in-iso> [<pfad-im-arc> ...]    ohne Pfad: listet .bmd/.bdl im Archiv"""
import os, re, struct, sys
import numpy as np
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER)
import figuren_ort as ORT  # noqa: E402
ROOT = ORT.ROOT
import gcm, gc_nintendo as gn

ISOS = os.path.join(ROOT, "work", "spielfunktionen", "isos")


def hole(iso, name):
    f = open(os.path.join(ISOS, iso), "rb")
    for n, o, s in gcm.read_fst(f):
        if n == name:
            f.seek(o)
            return f.read(s)
    raise KeyError(name)


def j3d_skelett(d):
    ab = gn._abschnitte(d)
    o = ab["JNT1"]
    n = struct.unpack_from(">H", d, o + 8)[0]
    eo, _ro, no = struct.unpack_from(">III", d, o + 0xC)
    namen = gn._namen(d, o + no)
    rmap = struct.unpack_from(">%dH" % n, d, o + _ro) if _ro else range(n)
    gel = []
    for i in range(n):
        e = o + eo + 0x40 * rmap[i]
        s = struct.unpack_from(">3f", d, e + 4)
        r = struct.unpack_from(">3h", d, e + 0x10)
        t = struct.unpack_from(">3f", d, e + 0x18)
        gel.append({"name": namen[i], "S": s, "R": r, "T": t, "eltern": -1, "kinder": []})
    # Baum aus INF1
    o = ab["INF1"]
    so = struct.unpack_from(">I", d, o + 0x14)[0]
    q, stapel, letzter = o + so, [], -1
    while True:
        typ, idx = struct.unpack_from(">HH", d, q)
        q += 4
        if typ == 0:
            break
        if typ == 1:
            stapel.append(letzter)
        elif typ == 2:
            letzter = stapel.pop()
        elif typ == 0x10:
            eltern = next((x for x in reversed(stapel) if x is not None and x >= 0), -1)
            # Eltern = letztes offenes Gelenk
            gel[idx]["eltern"] = eltern
            if eltern >= 0:
                gel[eltern]["kinder"].append(idx)
            letzter = idx
        else:
            letzter = letzter if typ != 0x12 else letzter
    # Weltlagen
    welt = [None] * n

    def w(i):
        if welt[i] is None:
            m = gn._mat(gel[i]["S"], gel[i]["R"], gel[i]["T"])
            welt[i] = m if gel[i]["eltern"] < 0 else w(gel[i]["eltern"]) @ m
        return welt[i]
    for i in range(n):
        gel[i]["welt"] = tuple(round(float(v), 1) for v in w(i)[:3, 3])
    evp = struct.unpack_from(">H", d, ab["EVP1"] + 8)[0] if "EVP1" in ab else 0
    vtx_anz = None
    return gel, {"gelenke": n, "gewichtsmischungen": evp}


def baum(gel):
    out = []

    def geh(i, t):
        g = gel[i]
        out.append("%s%2d %-22s Welt(%.1f %.1f %.1f)" % ("  " * t, i, g["name"], *g["welt"]))
        for k in g["kinder"]:
            geh(k, t + 1)
    for i, g in enumerate(gel):
        if g["eltern"] < 0:
            geh(i, 0)
    return out


if __name__ == "__main__":
    iso, datei = sys.argv[1], sys.argv[2]
    roh = hole(iso, datei)
    arc = gn.rarc(roh) if roh[:4] in (b"RARC", b"Yaz0") else {datei: roh}
    pfade = sys.argv[3:] or [k for k in sorted(arc) if k.endswith((".bmd", ".bdl"))]
    if not sys.argv[3:]:
        print("\n".join("%s %d" % (k, len(arc[k])) for k in pfade))
        sys.exit()
    for p in pfade:
        gel, info = j3d_skelett(gn.entpacke(arc[p]))
        print("==", p, info)
        print("\n".join(baum(gel)))
