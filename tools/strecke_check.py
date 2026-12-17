"""Geometry checks of a built track (user 2026-12-03, Sunset Heights / SEGA Legends: roofs through
the road, power objects in the ground, power shortcuts not reachable).

    python tools/strecke_check.py <track folder name> [--obj]

Reads strecken/<track>/level.bin + level.json (Heroes units, scale from route.json) and route.json:
  * Fahrraum: triangles that cut into the space above the road (course + shortcuts), 1.5 .. 12 Riders
    units over the road surface, inside the road half width -> list with material and course distance
  * Objekte: floor height under every power object (0x824) vs. its height
  * Abkürzungen: floor profile from the course into each shortcut (steps > 4 units are reported)
"""
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
POWER = 0x824


def load(track):
    d = os.path.join(ROOT, "strecken", track)
    meta = json.load(open(os.path.join(d, "level.json")))
    route = json.load(open(os.path.join(d, "route.json")))
    n = meta["triangles"]
    raw = open(os.path.join(d, "level.bin"), "rb").read()
    P = np.frombuffer(raw[:n * 36], "<f4").reshape(n, 3, 3).astype(float)
    flags = np.frombuffer(raw[n * 73:n * 74], np.uint8)
    M = np.frombuffer(raw[n * 74:n * 76], "<u2")
    mats = [m["texture"] for m in meta["materials"]]
    sc = route.get("scale", 7)
    return route, P / sc, flags, np.array(mats)[M], sc


class Grid:
    def __init__(self, T, cell=20.0):
        self.T, self.cell = T, cell
        lo, hi = T.min(1), T.max(1)
        self.lo, self.hi = lo, hi
        self.cells = {}
        for t in range(len(T)):
            for gx in range(int(lo[t, 0] // cell), int(hi[t, 0] // cell) + 1):
                for gz in range(int(lo[t, 2] // cell), int(hi[t, 2] // cell) + 1):
                    self.cells.setdefault((gx, gz), []).append(t)

    def heights(self, x, z):
        """[(triangle, y)] of every triangle above / below (x, z)"""
        out = []
        for t in self.cells.get((int(x // self.cell), int(z // self.cell)), ()):
            a, b, c = self.T[t]
            d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(d) < 1e-9:
                continue
            l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
            l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
            l3 = 1 - l1 - l2
            if min(l1, l2, l3) >= -1e-6:
                out.append((t, l1 * a[1] + l2 * b[1] + l3 * c[1]))
        return out

    def crossing(self, x, z, y0, y1, r=0.0):
        """triangles whose span reaches into the vertical slab y0..y1 near (x, z) - also steep ones"""
        out = []
        for gx in range(int((x - r) // self.cell), int((x + r) // self.cell) + 1):
            for gz in range(int((z - r) // self.cell), int((z + r) // self.cell) + 1):
                for t in self.cells.get((gx, gz), ()):
                    if self.lo[t, 1] > y1 or self.hi[t, 1] < y0:
                        continue
                    if self.lo[t, 0] > x + r or self.hi[t, 0] < x - r or self.lo[t, 2] > z + r or self.hi[t, 2] < z - r:
                        continue
                    out.append(t)
        return set(out)


def dense(pts, step):
    pts = np.asarray(pts, float)
    out = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        k = max(1, int(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * (i / k) for i in range(1, k + 1)]
    return np.array(out)


def frames(pts):
    f = np.gradient(pts, axis=0)
    f[:, 1] = 0
    f /= np.linalg.norm(f, axis=1)[:, None] + 1e-9
    return f, np.stack([f[:, 2], np.zeros(len(f)), -f[:, 0]], 1)


def main(track, show_obj=False):
    route, T, flags, mats, sc = load(track)
    g = Grid(T)
    C = np.array([q["p"] for q in route["points"]], float) / sc
    widths = np.array([max(q.get("wl", 27), q.get("wr", 27)) for q in route["points"]], float) / sc
    lines = [("Kurs", C if route.get("abschnitte") else np.vstack([C, C[:1]]), None)]   # section tracks are open
    for k, s in enumerate(route.get("shortcuts", [])):
        if s["type"] in ("power", "speed") and len(s["pts"]) > 2:
            lines.append(("%s-Abkürzung %d" % (s["type"].capitalize(), k), np.array(s["pts"], float), s.get("half_width", 8)))
    # --- 1. space above the road
    print("== Fahrraum ==")
    hits = {}
    for name, L, hw in lines:
        pts = dense(L, 3.0)
        F, S = frames(pts)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        for i, q in enumerate(pts):
            if hw is None:
                j = int(np.argmin(np.linalg.norm(C - q, axis=1)))
                w = min(widths[j], 16.0) - 3
            else:
                w = hw - 3
            for o in np.linspace(-w, w, 5):
                x, z = q[0] + S[i, 0] * o, q[2] + S[i, 2] * o
                hs = g.heights(x, z)
                floor = [y for t, y in hs if abs(y - q[1]) < 6]
                fy = max(floor) if floor else q[1]
                for t, y in hs:
                    if fy + 1.5 < y < fy + 12 and not (flags[t] & 0):
                        key = (name, mats[t])
                        hits.setdefault(key, []).append((round(cum[i]), round(y - fy, 1), round(x), round(z)))
    if not hits:
        print("  frei")
    for (name, m), v in sorted(hits.items(), key=lambda kv: -len(kv[1])):
        ds = sorted({h[0] // 20 * 20 for h in v})
        print("  %-22s %-40s %4d Treffer, bei %s ... (Höhe über Fahrbahn %s)" % (
            name, m, len(v), ds[:12], sorted({h[1] for h in v})[:6]))
    # --- 2. power objects
    print("== Power-Objekte ==")
    bad = 0
    for o in route.get("objects", []):
        if o["type"] != POWER:
            continue
        x, y, z = o["pos"]
        hs = [yy for t, yy in g.heights(x, z) if abs(yy - y) < 15]
        fy = max([yy for yy in hs if yy <= y + 3], default=None)
        above = [yy for yy in hs if yy > y + 0.5]
        if fy is None or abs(fy - y) > 1.0 or above:
            bad += 1
            if show_obj or bad <= 15:
                print("  (%.0f %.0f %.0f) Boden %s, darüber %s" % (x, y, z, None if fy is None else round(fy - y, 2),
                                                                  [round(a - y, 1) for a in above][:4]))
    print("  auffällig: %d" % bad)
    # --- 3. shortcut floor profile
    print("== Abkürzungen: Bodenprofil ==")
    for name, L, hw in lines[1:]:
        pts = dense(L, 2.0)
        prev, steps, holes = None, [], 0
        for i, q in enumerate(pts):
            hs = [y for t, y in g.heights(q[0], q[2]) if abs(y - q[1]) < 8]
            if not hs:
                holes += 1
                continue
            fy = min(hs, key=lambda y: abs(y - q[1]))
            if prev is not None and abs(fy - prev) > 4:
                steps.append((i * 2, round(fy - prev, 1)))
            prev = fy
        print("  %-22s Länge %4.0f, Stufen %s, Löcher %d" % (name, (len(pts) - 1) * 2, steps[:8], holes))


def snap_objects(track, types=(POWER,), lift=0.1):
    """after the bake: put objects of these types onto the real floor under them (banked roads put
    cars at the edge into the ground) and drop those with a road / roof right above them (a car half
    under the course edge where a shortcut rejoins). Rewrites route.json; -> (moved, dropped)"""
    route, T, flags, mats, sc = load(track)
    g = Grid(T)
    keep, moved, dropped = [], 0, 0
    for o in route.get("objects", []):
        if o["type"] not in types:
            keep.append(o)
            continue
        x, y, z = o["pos"]
        hs = [yy for t, yy in g.heights(x, z) if abs(yy - y) < 6 and not flags[t] & 2]
        if not hs:
            keep.append(o)
            continue
        fy = min(hs, key=lambda yy: abs(yy - y))
        if any(fy + 0.5 < yy < fy + 7 for t, yy in g.heights(x, z) if not flags[t] & 2) or \
                any(fy + 0.5 < yy < fy + 7 for t, yy in g.heights(x + 2.5, z) + g.heights(x - 2.5, z) + g.heights(x, z + 2.5) + g.heights(x, z - 2.5)
                    if not flags[t] & 2):
            dropped += 1
            continue
        if abs(fy + lift - y) > 0.05:
            o["pos"] = [x, round(fy + lift, 3), z]
            moved += 1
        keep.append(o)
    route["objects"] = keep
    json.dump(route, open(os.path.join(ROOT, "strecken", track, "route.json"), "w"), indent=1)
    print("Power-Objekte auf den Boden gesetzt: %d verschoben, %d unter Fahrbahn/Dach entfernt" % (moved, dropped))
    return moved, dropped


if __name__ == "__main__":
    if "--snap" in sys.argv:
        snap_objects(sys.argv[1])
    else:
        main(sys.argv[1], "--obj" in sys.argv)
