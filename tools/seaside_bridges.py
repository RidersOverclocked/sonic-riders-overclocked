"""Seaside Hill: solid pillar walkways (Baukasten primitive "pillarpath") over every gap of the
route instead of invisible path rides. Writes strecken/seaside_hill_br = the Heroes level plus the
walkways (Heroes units), which export_seaside exports like the original.

Gap = no drivable floor under the route centre (same rule as export_seaside.gap_rides).
Each gap gets a chain of boxes following the route (heading and height), RUN units onto the
islands at both ends; top = route surface, textures from the level itself.
"""
import json
import math
import os
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import baukasten as bk  # noqa: E402
import export_seaside as es  # noqa: E402

SRC = os.path.join(bk.LIB, "seaside_hill")
OUT = os.path.join(bk.LIB, "seaside_hill_br")
TOP_TEX, SIDE_TEX = "m1_1010", "m1_2012"      # temple stone blocks: pale stone top, red ornament band sides
RUN = 40.0            # Riders units into the island at both ends (block lies partly inside it)
SINK = 1.5            # block top this far below the island floor: the island's rounded edge drops
                      # away onto the block without a step
SEG = 45.0            # box length (Riders units) along the route
SEA_Y = -40.0         # box bottom (Riders units)


def gaps(corr, T):
    total = corr.cum[-1]
    out, start, d = [], None, 0.0
    while d <= total:
        p = es._route_at(corr, d)
        q = es._route_at(corr, min(total, d + es.GAP_STEP))
        dx, dz = q[0] - p[0], q[2] - p[2]
        ln = math.hypot(dx, dz) or 1.0
        nx, nz = -dz / ln, dx / ln
        hole = True                                   # gap only if there is no floor across the whole width
        for off in (-20.0, -10.0, 0.0, 10.0, 20.0):
            f = es._floor_at(T, p[0] + nx * off, p[2] + nz * off, p[1] + es.GAP_ABOVE)
            if f is not None and f >= p[1] - es.GAP_DROP:
                hole = False
                break
        if hole and start is None:
            start = d
        if not hole and start is not None:
            if d - start >= 20:
                out.append((start, d))
            start = None
        d += es.GAP_STEP
    return out


def build():
    es.SRC = SRC
    meta, tris, flags = es.load_level()
    route = json.load(open(os.path.join(SRC, "route.json")))
    sc = route.get("scale", 7)
    corr = es.Corridor(route, sc)
    meshes, _nf, _nw = es.build_collision(tris, flags, corr, sc)
    T = es._floor_heights(meshes)
    spans = gaps(corr, T)
    boxes = []
    total = corr.cum[-1]

    def ground(d):
        p = es._route_at(corr, d)
        f = es._floor_at(T, p[0], p[2], p[1] + es.GAP_ABOVE)
        return f if f is not None and f >= p[1] - es.GAP_DROP else None

    for g0, g1 in spans:
        d0, d1 = max(0.0, g0 - RUN), min(total, g1 + RUN)
        # top height: island floor deep inside both ends (away from the rounded edge), straight between
        h0, h1 = ground(d0), ground(d1)
        if h0 is None:
            h0 = es._route_at(corr, d0)[1]
        if h1 is None:
            h1 = es._route_at(corr, d1)[1]
        h0, h1 = h0 - SINK, h1 - SINK

        def top(d):
            return h0 + (h1 - h0) * (d - d0) / max(1e-6, d1 - d0)
        n = max(1, math.ceil((d1 - d0) / SEG))
        for k in range(n):
            da, db = d0 + (d1 - d0) * k / n, d0 + (d1 - d0) * (k + 1) / n
            a = np.array(es._route_at(corr, da)); a[1] = top(da)
            b = np.array(es._route_at(corr, db)); b[1] = top(db)
            seg = corr.nearest(tuple(a))[3]
            half = max(corr.wl[min(seg, len(corr.wl) - 1)], corr.wr[min(seg, len(corr.wr) - 1)]) + 6
            ln = math.hypot(b[0] - a[0], b[2] - a[2]) + 2.0           # slight overlap between boxes
            params = {"length": ln * sc, "width": 2 * half * sc, "height": (a[1] - SEA_Y) * sc,
                      "rise": (b[1] - a[1]) * sc, "tile": 480}
            it = {"pos": [a[0] * sc, a[1] * sc, a[2] * sc], "yaw": math.degrees(math.atan2(b[0] - a[0], b[2] - a[2])),
                  "pitch": 0, "roll": 0, "scale": 1}
            pos, uv, _anc = bk.prim_geometry("pillarpath", params)
            m = bk.inst_matrix(it)
            Q = (pos.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
            k_w = params["_walls"]
            boxes.append((Q[:k_w], uv[:k_w], SIDE_TEX))
            boxes.append((Q[k_w:], uv[k_w:], TOP_TEX))
        r0, r1 = es._route_at(corr, g0)[1], es._route_at(corr, g1)[1]
        print(f"  gap {g0:7.0f}-{g1:7.0f}: island {h0 + SINK:6.1f} / {h1 + SINK:6.1f}, route line {r0:6.1f} / {r1:6.1f}")
    print(f"{len(spans)} gaps bridged with {len(boxes) // 2} boxes")
    # copy the track folder and append the boxes to the level (keeps layers and water flags)
    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(SRC, OUT)
    import export_level
    m = json.load(open(os.path.join(SRC, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(SRC, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    L = np.frombuffer(raw, np.uint8, n, n * 72)
    F = np.frombuffer(raw, np.uint8, n, n * 73)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    layers = list(m["layers"]) + ["saeulenwege"]
    lid = len(layers) - 1
    out = []
    for t in range(n):
        out.append((m["materials"][M[t]]["texture"], int(L[t]), int(F[t]),
                    tuple((tuple(map(float, P[t, k])), tuple(map(float, UV[t, k])), tuple(int(x) for x in C[t, k])) for k in range(3))))
    for Q, U, tex in boxes:
        for t in range(len(Q)):
            out.append((tex, lid, 0, tuple((tuple(map(float, Q[t, k])), tuple(map(float, U[t, k])), (200, 200, 200, 255)) for k in range(3))))
    meta = export_level.write_level(out, layers, OUT, (), source=SRC)
    print(f"{meta['triangles']} triangles in {OUT}")
    return spans


if __name__ == "__main__":
    build()
