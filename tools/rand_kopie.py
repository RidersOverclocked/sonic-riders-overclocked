"""Boundary (edge points) of a copied original track ("Weg 2", step 4, 2026-12-12; WISSEN 10.27).

The editor's boundary mode writes per route point "kl" / "kr" = [dx, dz] (free left / right wall edge, offset from
the point) and "ol" / "or" (edge point deleted: the wall runs straight from the previous to the next remaining
one) - the same fields as for our own tracks (export_seaside._free_edges). An original keeps its own collision
walls; a copy gets NEW invisible walls (collision type 1, both windings, WALL_LOW below / WALL_HIGH above the
points) only on the route pieces next to an edited point: from the previous to the next remaining edge point.
A normal edge point = route point +- its width "wl" / "wr" across the course (left = (-tz, 0, tx), as in
export_seaside). Old walls that are in the way are removed with "kollision_weg" (editor, kollision/index.json).
The course is a lap: the search runs over the lap end.

waende(route) -> [((x,y,z) x3), ...] wall triangles in Riders units.
"""
import math

WALL_LOW, WALL_HIGH = 15.0, 40.0           # as export_seaside


def _punkt(q):
    return q["p"] if isinstance(q, dict) else q


def waende(route):
    pts = route.get("points") or []
    n = len(pts)
    if n < 3:
        return []
    P = [tuple(float(v) for v in _punkt(q)) for q in pts]
    out = []
    for left, kk, ko, kw in ((True, "kl", "ol", "wl"), (False, "kr", "or", "wr")):
        special = [isinstance(q, dict) and bool(q.get(kk) or q.get(ko)) for q in pts]
        if not any(special):
            continue
        offen = [isinstance(q, dict) and bool(q.get(ko)) for q in pts]
        if all(offen):
            continue

        def anchor(i):
            q, p = pts[i], P[i]
            if offen[i]:
                return None
            if isinstance(q, dict) and q.get(kk):
                return (p[0] + q[kk][0], p[1], p[2] + q[kk][1])
            a, b = P[(i - 1) % n], P[(i + 1) % n]
            tx, tz = b[0] - a[0], b[2] - a[2]
            l = math.hypot(tx, tz) or 1.0
            tx, tz = tx / l, tz / l
            w = float(q.get(kw, 30.0)) if isinstance(q, dict) else 30.0
            sx, sz = (-tz, tx) if left else (tz, -tx)
            return (p[0] + sx * w, p[1], p[2] + sz * w)
        stuecke = set()
        for i in range(n):
            j = (i + 1) % n
            if not (special[i] or special[j]):
                continue
            a = i
            while offen[a]:
                a = (a - 1) % n
            b = j
            while offen[b]:
                b = (b + 1) % n
            if a != b:
                stuecke.add((a, b))
        for a, b in sorted(stuecke):
            A, B = anchor(a), anchor(b)
            q = [(A[0], A[1] - WALL_LOW, A[2]), (B[0], B[1] - WALL_LOW, B[2]),
                 (B[0], B[1] + WALL_HIGH, B[2]), (A[0], A[1] + WALL_HIGH, A[2])]
            for o in ((0, 1, 2), (0, 2, 3), (0, 2, 1), (0, 3, 2)):              # both sides
                out.append(tuple(q[k] for k in o))
    return out
