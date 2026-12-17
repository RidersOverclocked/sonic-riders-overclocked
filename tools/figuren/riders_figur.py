"""Riders-Figurenmodell (GNO/NGOB) lesen: Knotenbaum, Matrix-Palette, Vertexlisten, Primitive mit Matrixindex.
Nur lesend, Analyse-Karte. Aufbau NN-Knoten (0x80 Byte, gesichert an Sonic/Future-Modellen):
  +0 u32 Typ  +4 s16 Matrix-Nr. (-1 = keine)  +6 s16 Eltern  +8 s16 Kind  +A s16 Geschwister
  +C f32 T[3]  +18 s32 R[3] (BAMS 0x10000 = 360°)  +24 f32 S[3]  +30 f32 inverse Bindmatrix 3x4
  +60 f32 Mitte[3]  +6C f32 Radius  +70 ...
    py riders_figur.py <Archiv> [Datei-Nr.]"""
import os, sys, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figuren_ort as ORT  # noqa: E402
ROOT = ORT.ROOT
import paths, gno_read


def knoten(b):
    ngob = [o for t, o, s in gno_read._chunks(b) if t == b"NGOB"][0]
    D = b[0x20:]
    objoff = struct.unpack_from(">I", b, ngob + 8)[0]
    h = struct.unpack_from(">4f15i", D, objoff)
    nMat, pMat, nVL, pVL, nPL, pPL, nNode, maxD, pNode, nMtx, nSub, pSub = h[4:16]
    out = []
    for i in range(nNode):
        o = pNode + 0x80 * i
        typ, mtx, par, kind, ges = struct.unpack_from(">Ihhhh", D, o)
        T = struct.unpack_from(">3f", D, o + 0xC)
        R = [v * 360.0 / 65536 for v in struct.unpack_from(">3i", D, o + 0x18)]
        S = struct.unpack_from(">3f", D, o + 0x24)
        inv = struct.unpack_from(">12f", D, o + 0x30)
        out.append({"nr": i, "typ": typ, "mtx": mtx, "eltern": par, "kind": kind, "geschw": ges, "T": T, "R": R, "S": S,
                    "welt": gno_read._inv34(inv)})
    return out, {"nMat": nMat, "nVL": nVL, "nPL": nPL, "nNode": nNode, "nMtx": nMtx, "nSub": nSub, "maxD": maxD}


def baum(kn):
    zeilen = []

    def geh(i, tiefe):
        while i >= 0:
            k = kn[i]
            w = k["welt"][1] if k["welt"] else (0, 0, 0)
            zeilen.append("%s%2d mtx %3d  T(%.2f %.2f %.2f)  Welt(%.2f %.2f %.2f)  typ %X" % (
                "  " * tiefe, i, k["mtx"], *k["T"], *w, k["typ"]))
            if k["kind"] >= 0:
                geh(k["kind"], tiefe + 1)
            i = k["geschw"]
    geh(0, 0)
    return zeilen


if __name__ == "__main__":
    g, _ = paths.load_stage(sys.argv[1])
    b = g[0]["files"][int(sys.argv[2]) if len(sys.argv) > 2 else 0]
    kn, h = knoten(b)
    print(h)
    print("\n".join(baum(kn)))
