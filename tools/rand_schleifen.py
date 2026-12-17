"""Loops in an edge line (user 2026-12-14, Hyrule: after deleting edge points ("ol"/"or") the straight join
crossed the neighbouring stretch, the white fence and the wall formed a small loop at the inside of tight bends).
entschleifen: where the line crosses itself within a short window, the loop is cut at the crossing - every point
of the loop goes to the crossing point (the number of points stays, so callers keep their indexing).
Used by build_set2.rand_frei (fences) and export_seaside._free_edges (walls), so fence and wall stay together."""
import numpy as np

FENSTER = 40          # look at most this many segments ahead (a loop is local; never cut the whole lap)


def _schnitt(a, b, c, d):
    """proper crossing of segments a-b and c-d (2D) -> (t on a-b, point) or None"""
    r, s = b - a, d - c
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        return None
    q = c - a
    t = (q[0] * s[1] - q[1] * s[0]) / den
    u = (q[0] * r[1] - q[1] * r[0]) / den
    if 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6:
        return t, a + r * t
    return None


def entschleifen(Q, geschlossen=True, fenster=FENSTER, aktiv=None):
    """Q: (n, 2) xz points -> (new (n, 2) array, number of loops cut). aktiv: optional bool per point - only
    loops that contain at least one such point are cut (the user's edited stretches)."""
    Q = np.array(Q, float)
    n = len(Q)
    if n < 4:
        return Q, 0
    m = n if geschlossen else n - 1
    loops = 0
    i = 0
    while i < m:
        a, b = Q[i % n], Q[(i + 1) % n]
        if np.linalg.norm(b - a) < 1e-9:
            i += 1
            continue
        best = None
        for j in range(i + 2, min(i + 2 + fenster, i + m - 1 if geschlossen else m)):
            c, d = Q[j % n], Q[(j + 1) % n]
            hit = _schnitt(a, b, c, d)
            if hit is not None:
                best = (j, hit[1])          # the farthest crossing in the window: cut the biggest loop
        if best is not None:
            j, X = best
            idx = [k % n for k in range(i + 1, j + 1)]
            if aktiv is None or any(aktiv[k] for k in idx + [i % n, (j + 1) % n]):
                Q[idx] = X
                loops += 1
                i = j + 1
                continue
        i += 1
    return Q, loops
