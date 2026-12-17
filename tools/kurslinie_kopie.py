"""Course line and AI line of a copied original track ("Weg 2", step 6, 2026-12-12; WISSEN 10.29).

The route points of a copy come from the original course line 0xD2 (import_riders.course_route: main line,
a point every 40 units, half widths). As long as they are unchanged, 0xD2 and 0xDC stay byte-exact.

When the editor changes them (points moved, added, removed, widths), the original lines are WARPED, not
rebuilt: every changed stretch of route points (difflib blocks, unchanged neighbours = anchors) maps the old
route polyline between the anchors onto the new one by arc-length fraction. Every line point (course line,
its branches, AI line with its ideal line and branches) whose nearest route position lies inside such a
stretch moves with it: same fraction along the new polyline, same sideways / height offset (turned with the
local direction). So point and segment counts, flags, params, branches and the end table stay as they are;
only point coordinates, segment lengths, the distance chain (dist = previous dist + previous length, branch
start = distance of its start point), the header total and - on the course line - the half widths of the
changed stretch (old width + change of the route width) are rewritten in place.

First version (replace the stretch by the route points, 2026-12-12) lost the AI ideal line: CPU laps 67-134 s
instead of ~50 s on Metal City (work/umbenennung_sicherung/kurslinie_kopie_v1_ersetzen.py).

A change at the first route point (start line) is not supported (the lap start must stay where it is).

anwenden(groups, route, stufe) -> report or None (groups changed in place)
"""
import difflib
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpath  # noqa: E402
import import_riders  # noqa: E402
import paths  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOL = 0.05
REICHWEITE = 120.0     # line points farther than this from the route are not moved (other level / far branch)


def _p(q):
    return [float(v) for v in (q["p"] if isinstance(q, dict) else q)]


def _w(q):
    if isinstance(q, dict):
        return max(6.0, (float(q.get("wl", 30)) + float(q.get("wr", 30))) / 2)
    return 30.0


def _key(q):
    return tuple(round(v / TOL) for v in _p(q)) + (round(_w(q) / TOL),)


def bloecke(alt, neu):
    """changed stretches: [(i0, i1, j0, j1)] alt[i0:i1] -> neu[j0:j1] (anchors alt[i0-1], alt[i1])"""
    sm = difflib.SequenceMatcher(None, [_key(q) for q in alt], [_key(q) for q in neu], autojunk=False)
    out = []
    for tag, i0, i1, j0, j1 in sm.get_opcodes():
        if tag == "equal":
            continue
        if out and i0 - out[-1][1] < 1:
            out[-1] = (out[-1][0], i1, out[-1][2], j1)
        else:
            out.append((i0, i1, j0, j1))
    return out


def _nearest(poly, p):
    """closed polyline -> (segment k, t, distance)"""
    best = (0, 0.0, 1e30)
    n = len(poly)
    for k in range(n):
        a, b = poly[k], poly[(k + 1) % n]
        d = [b[i] - a[i] for i in range(3)]
        ln2 = sum(x * x for x in d) or 1e-9
        t = max(0.0, min(1.0, sum((p[i] - a[i]) * d[i] for i in range(3)) / ln2))
        q = [a[i] + d[i] * t for i in range(3)]
        dd = math.dist(p, q)
        if dd < best[2]:
            best = (k, t, dd)
    return best


def _cum(poly):
    c = [0.0]
    for k in range(len(poly) - 1):
        c.append(c[-1] + math.dist(poly[k], poly[k + 1]))
    return c


def _at(poly, cum, u):
    """open polyline at arc length u -> (point, segment index, t)"""
    u = max(0.0, min(cum[-1], u))
    for k in range(len(poly) - 1):
        if u <= cum[k + 1] or k == len(poly) - 2:
            ln = cum[k + 1] - cum[k] or 1e-9
            t = (u - cum[k]) / ln
            a, b = poly[k], poly[k + 1]
            return [a[i] + (b[i] - a[i]) * t for i in range(3)], k, t
    return list(poly[-1]), len(poly) - 2, 1.0


def _yaw(a, b):
    return math.atan2(b[0] - a[0], b[2] - a[2])


def verzerrung(alt, neu):
    """-> (function(point) -> (new point, width change) or None outside every changed stretch, blocks)"""
    bl = bloecke(alt, neu)
    if not bl:
        return None, []
    for i0, i1, _j0, _j1 in bl:
        if i0 == 0 or i1 >= len(alt):
            raise SystemExit("Kurslinie: Änderung am ersten oder letzten Routenpunkt (Startlinie) geht noch nicht")
    ring = [_p(q) for q in alt]
    stuecke = []
    for i0, i1, j0, j1 in bl:
        po = [_p(q) for q in alt[i0 - 1:i1 + 1]]
        pn = [_p(q) for q in neu[j0 - 1:j1 + 1]]
        wo = [_w(q) for q in alt[i0 - 1:i1 + 1]]
        wn = [_w(q) for q in neu[j0 - 1:j1 + 1]]
        stuecke.append((i0 - 1, i1, po, pn, _cum(po), _cum(pn), wo, wn))

    def f(p):
        k, t, d = _nearest(ring, p)
        if d > REICHWEITE:
            return None
        for a, b, po, pn, co, cn, wo, wn in stuecke:
            if a <= k < b and not (k == a and t <= 0.0) and not (k == b - 1 and t >= 1.0):
                kk = k - a
                u = co[kk] + (co[kk + 1] - co[kk]) * t
                frac = u / (co[-1] or 1e-9)
                q_old = [po[kk][i] + (po[kk + 1][i] - po[kk][i]) * t for i in range(3)]
                q_new, kn, tn = _at(pn, cn, frac * cn[-1])
                off = [p[i] - q_old[i] for i in range(3)]
                r = _yaw(pn[kn], pn[kn + 1]) - _yaw(po[kk], po[kk + 1])
                c, s = math.cos(r), math.sin(r)
                ox, oz = off[0] * c + off[2] * s, -off[0] * s + off[2] * c
                w_old = wo[kk] + (wo[kk + 1] - wo[kk]) * t
                w_new = wn[kn] + (wn[kn + 1] - wn[kn]) * tn
                return (q_new[0] + ox, q_new[1] + off[1], q_new[2] + oz), w_new - w_old
        return None
    return f, bl


def verbiegen(blob, f, breite=True):
    """line blob warped in place -> (blob, moved points)"""
    c = cpath.read(blob)
    b = bytearray(blob)
    po, so = struct.unpack_from(">II", b, 8)
    pts = [tuple(p) for p in c["points"]]
    dw = {}
    bewegt = 0
    for i, p in enumerate(pts):
        r = f(p)
        if r is not None:
            pts[i], dw[i] = r[0], r[1]
            bewegt += 1
            struct.pack_into(">3f", b, po + 12 * i, *pts[i])
    if not bewegt:
        return blob, 0
    segs = c["segs"]
    main = sorted((k for k, s in enumerate(segs) if s["id"] >> 16 == 0), key=lambda k: segs[k]["id"] & 0xFFFF)
    neu_len = {k: math.dist(pts[segs[k]["p0"]], pts[segs[k]["p1"]]) for k in range(len(segs))}
    neu_dist, d = {}, 0.0
    for k in main:
        neu_dist[k] = d
        d += neu_len[k]
    total = d
    dist_of_pt = {segs[k]["p0"]: neu_dist[k] for k in main}
    alt_tab = [(segs[k]["dist"], neu_dist[k]) for k in main] + [(c["total"], total)]

    def umrechnen(x):
        for (a0, a1), (b0, b1) in zip(alt_tab, alt_tab[1:]):
            if a0 <= x <= b0:
                return a1 + (b1 - a1) * ((x - a0) / (b0 - a0) if b0 > a0 else 0.0)
        return x
    for L in range(1, c["lines"]):
        br = sorted((k for k, s in enumerate(segs) if s["id"] >> 16 == L), key=lambda k: segs[k]["id"] & 0xFFFF)
        for n, k in enumerate(br):
            if n == 0:
                s0 = segs[k]["p0"]
                neu_dist[k] = dist_of_pt[s0] if s0 in dist_of_pt else umrechnen(segs[k]["dist"])
            else:
                neu_dist[k] = neu_dist[br[n - 1]] + neu_len[br[n - 1]]
            dist_of_pt.setdefault(segs[k]["p0"], neu_dist[k])
    for k, s in enumerate(segs):
        o = so + 0x30 * k
        if breite and s["p0"] in dw and abs(dw[s["p0"]]) > 1e-6:
            struct.pack_into(">f", b, o + 8, max(6.0, s["width"] + dw[s["p0"]]))
        struct.pack_into(">f", b, o + 0x20, neu_len[k])
        struct.pack_into(">f", b, o + 0x24, neu_dist.get(k, s["dist"]))
    struct.pack_into(">f", b, 0x18, total)
    return bytes(b), bewegt


def original_punkte(stufe):
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(stufe)))
    G = {g["id"]: g["files"] for g in groups}
    return import_riders.course_route(G[0xD2][0])


def geaendert(route, stufe):
    return bool(bloecke(original_punkte(stufe), route.get("points") or []))


def anwenden(groups, route, stufe, alt=None):
    alt = list(alt if alt is not None else original_punkte(stufe))
    f, bl = verzerrung(alt, route.get("points") or [])
    if f is None:
        return None
    info = {"stuecke": [[i0, i1, j0, j1] for i0, i1, j0, j1 in bl]}
    for g in groups:
        if g["id"] in (0xD2, 0xDC) and g["files"]:
            nb, n = verbiegen(g["files"][0], f, breite=g["id"] == 0xD2)
            g["files"] = [nb] + list(g["files"][1:])
            info["kurs" if g["id"] == 0xD2 else "ki"] = n
    return info


def probe(ordner):
    route = json.load(open(os.path.join(ordner, "route.json")))
    st = route["basis_original"]
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(st)))
    alt = {g["id"]: cpath.read(g["files"][0]) for g in groups if g["id"] in (0xD2, 0xDC)}
    info = anwenden(groups, route, st)
    print("Kurslinie:", json.dumps(info, ensure_ascii=False))
    if info:
        for g in groups:
            if g["id"] not in (0xD2, 0xDC):
                continue
            c, a = cpath.read(g["files"][0]), alt[g["id"]]
            weit = max(math.dist(p, q) for p, q in zip(c["points"], a["points"]))
            print(hex(g["id"]), "Punkte", len(c["points"]), "Abschnitte", len(c["segs"]), "Linien", c["lines"],
                  "Länge", round(a["total"], 1), "->", round(c["total"], 1), "größte Verschiebung", round(weit, 1))
    return info


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "probe":
        probe(a[1] if os.path.isdir(a[1]) else os.path.join(ROOT, "strecken", a[1]))
    else:
        print(__doc__)
