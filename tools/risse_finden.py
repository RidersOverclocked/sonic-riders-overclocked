"""Find cracks in the game floor from CPU test runs (tools/cpu_testlauf.py, 2026-12-09).

A crack = a rider switches from driving (state 5) to falling (7) at a spot where the game collision
(spielkollision.bin, else level.bin collision layer) has no floor triangle under it, while floor of about
the same height is right next to it. Prints / returns one entry per spot (merged within 6 units).

    python tools/risse_finden.py [ordner ...]      (default: all tracks with a *_cpu.json)
"""
import glob
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import streckenpruefung as sp  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRIVE, FALL = 5, 7


def kollision(ordner, sc):
    k = sp.Kol.__new__(sp.Kol)
    if os.path.isfile(os.path.join(ROOT, "strecken", ordner, "spielkollision.bin")):
        k.__init__(ordner, sc)
    else:
        k._aus_level(ordner, sc)
    return k


def boeden(x, z, T):
    """heights of the floor triangles of T above (x, z)"""
    a, b, c = T[:, 0], T[:, 1], T[:, 2]
    v0 = c[:, [0, 2]] - a[:, [0, 2]]
    v1 = b[:, [0, 2]] - a[:, [0, 2]]
    v2 = np.array([x, z]) - a[:, [0, 2]]
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1)
    u = (d11 * d20 - d01 * d21) / den
    v = (d00 * d21 - d01 * d20) / den
    m = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
    return (a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1]))[m]


def risse(ordner, fahrten=None):
    r = json.load(open(os.path.join(ROOT, "strecken", ordner, "route.json"), encoding="utf-8"))
    sc = float(r["scale"])
    k = kollision(ordner, sc)
    B = k.boden
    if fahrten is None:
        fahrten = sorted(glob.glob(os.path.join(ROOT, "strecken", ordner, "testfahrten", "*_cpu.json")))[-1:]
    stellen = []
    for f in fahrten:
        d = json.load(open(f, encoding="utf-8"))
        for fa in d.get("fahrer", []):
            P = fa["punkte"]
            for q0, q1 in zip(P, P[1:]):
                if not (q0[5] == DRIVE and q1[5] == FALL):
                    continue
                y = q0[2]
                # where between the two samples is there no floor near the rider's height?
                for s in np.linspace(0, 1, 9):
                    x = q0[1] + s * (q1[1] - q0[1])
                    z = q0[3] + s * (q1[3] - q0[3])
                    h = boeden(x, z, B)
                    if not len(h) or np.min(np.abs(h - y)) > 4:
                        # floor of about the same height around it = crack, otherwise a real edge
                        nb = [boeden(x + dx, z + dz, B) for dx, dz in ((4, 0), (-4, 0), (0, 4), (0, -4))]
                        um = sum(1 for n in nb if len(n) and np.min(np.abs(n - y)) < 4)
                        stellen.append({"p": [round(x, 1), round(y, 1), round(z, 1)], "fahrer": fa["nr"], "t": q1[0],
                                        "nachbarn": um})
                        break
    # merge
    out = []
    for s in stellen:
        for o in out:
            if (o["p"][0] - s["p"][0]) ** 2 + (o["p"][2] - s["p"][2]) ** 2 < 36 and abs(o["p"][1] - s["p"][1]) < 8:
                o["anzahl"] += 1
                o["nachbarn"] = max(o["nachbarn"], s["nachbarn"])
                break
        else:
            out.append(dict(s, anzahl=1))
    return out


def flicken(ordner, rs, min_nachbarn=3, max_halb=12.0):
    """one patch per crack: the hole around the spot at the rider's height (grid step 1, radius 15) is measured;
    holes wider than 2 * max_halb are no crack (a real gap) and are left alone. -> [[x, y, z, half, gx, gz]]"""
    r = json.load(open(os.path.join(ROOT, "strecken", ordner, "route.json"), encoding="utf-8"))
    B = kollision(ordner, float(r["scale"])).boden
    out = []
    for s in rs:
        if s["nachbarn"] < min_nachbarn:
            continue
        x0, y0, z0 = s["p"]
        c = B.mean(1)
        T = B[((c[:, 0] - x0) ** 2 + (c[:, 2] - z0) ** 2 < 40 ** 2) & (np.abs(c[:, 1] - y0) < 15)]
        if not len(T):
            continue
        V = T.reshape(-1, 3)
        V = V[((V[:, 0] - x0) ** 2 + (V[:, 2] - z0) ** 2 < 25 ** 2) & (np.abs(V[:, 1] - y0) < 8)]
        if len(V) < 3:
            continue
        A = np.column_stack([V[:, 0] - x0, V[:, 2] - z0, np.ones(len(V))])
        (gx, gz, yc), *_ = np.linalg.lstsq(A, V[:, 1], rcond=None)
        loch = []
        for dx in np.arange(-15, 15.1, 1.0):
            for dz in np.arange(-15, 15.1, 1.0):
                if dx * dx + dz * dz > 225:
                    continue
                y = yc + gx * dx + gz * dz
                h = boeden(x0 + dx, z0 + dz, T)
                if not len(h) or np.min(np.abs(h - y)) > 2.5:
                    loch.append((dx, dz))
        # only the hole cells connected to the spot
        loch = set(loch)
        start = min(loch, key=lambda q: q[0] ** 2 + q[1] ** 2) if loch else None
        if start is None or start[0] ** 2 + start[1] ** 2 > 9:
            continue
        seen, stack = {start}, [start]
        while stack:
            q = stack.pop()
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (q[0] + d[0], q[1] + d[1])
                if n in loch and n not in seen:
                    seen.add(n)
                    stack.append(n)
        if len(seen) > 400:                           # more than ~400 square units missing: a real gap, not a crack
            s["zu_gross"] = len(seen)
            continue
        # one strip per grid row (1 unit), overlapping a little into the existing floor
        for dz in sorted({q[1] for q in seen}):
            xs = sorted(q[0] for q in seen if q[1] == dz)
            run = [xs[0]]
            for xv in xs[1:] + [None]:
                if xv is not None and xv == run[-1] + 1:
                    run.append(xv)
                    continue
                cx = (run[0] + run[-1]) / 2
                out.append([round(x0 + cx, 2), round(yc + gx * cx + gz * dz, 2), round(z0 + dz, 2),
                            round((run[-1] - run[0]) / 2 + 1.0, 2), round(float(gx), 4), round(float(gz), 4), 0.75])
                run = [xv] if xv is not None else []
    return out


if __name__ == "__main__":
    ordner = sys.argv[1:] or sorted({os.path.basename(os.path.dirname(os.path.dirname(f)))
                                     for f in glob.glob(os.path.join(ROOT, "strecken", "*", "testfahrten", "*_cpu.json"))})
    for o in ordner:
        rs = risse(o)
        print("%s: %d Stelle(n)" % (o, len(rs)))
        for s in sorted(rs, key=lambda s: -s["anzahl"]):
            print("   %s  %d× (Nachbarn mit Boden %d/4, zuerst %.1f s)" % (s["p"], s["anzahl"], s["nachbarn"], s["t"]))
