"""Lead an automatic course line around walls of the source collision (night 06./07.12.).

The automatic lines of the second / third set (work/verlauf_vorschlaege, sampled on the floor only) ran
straight through house walls in Bianco Hills / Delfino Plaza / Termina / Gerudo (found with
tools/streckenpruefung.py: walls 20-40 Riders tall across a level road -> the riders crash, "lange Wände"
in the user test). Here every segment that hits a wall at driving height while the floor goes on level
behind it gets its points shifted sideways (up to `weit` Riders) until the line passes free.

    neu_xz, neu_h, bericht = wand_frei(pts_xz, hoehen, K_boden, K_wand, sc)

pts_xz: (n, 2) level units, hoehen: floor height per point (level units), K_*: (m, 3, 3) level units.
Drops (floor behind the wall lower) are left alone: the riders fall down there, as in the original.
"""
import numpy as np


class _Ray:
    def __init__(self, T):
        self.T = np.asarray(T, np.float64).reshape(-1, 3, 3)
        self.a = self.T[:, 0]
        self.e1 = self.T[:, 1] - self.a
        self.e2 = self.T[:, 2] - self.a
        self.lo, self.hi = self.T.min(1), self.T.max(1)

    def hits(self, o, d, tmax):
        end = o + d * tmax
        bl, bh = np.minimum(o, end) - 1e-3, np.maximum(o, end) + 1e-3
        m = np.all((self.hi >= bl) & (self.lo <= bh), 1)
        if not m.any():
            return np.zeros(0)
        a, e1, e2 = self.a[m], self.e1[m], self.e2[m]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-12
        f = 1 / np.where(ok, det, 1)
        s = o - a
        u = f * (s * h).sum(1)
        q = np.cross(s, e1)
        v = f * (q * d).sum(1)
        t = f * (e2 * q).sum(1)
        return t[ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= tmax)]


class Pruefer:
    """walls / floor in Riders units"""

    def __init__(self, K_boden, K_wand, sc):
        self.boden = _Ray(np.asarray(K_boden, float) / sc)
        self.wand = _Ray(np.asarray(K_wand, float) / sc)

    def boden_bei(self, x, z, ref, tol=6.0):
        o = np.array([x, ref + tol, z])
        t = self.boden.hits(o, np.array([0, -1.0, 0]), 2 * tol)
        return None if not len(t) else float(o[1] - t.min())

    def blockiert(self, p, q):
        """wall at driving height between floor points p, q (Riders) with level floor behind it"""
        d = q - p
        L = float(np.linalg.norm(d))
        if L < 1e-6:
            return False
        d = d / L
        for hh in (1.0, 2.0, 3.0, 4.5):        # a bit stricter than streckenpruefung (1.5 / 4)
            o = p + [0, hh, 0]
            t = self.wand.hits(o, d, L)
            t = t[(t > 0.02 * L) & (t < 0.98 * L)]
            if not len(t):
                continue
            t0 = float(t.min())
            ref = p[1] + (q[1] - p[1]) * t0 / L
            hin = self.boden_bei(*(o + d * (t0 + 1.0))[[0, 2]], ref)
            if hin is None or hin < ref - 1.5:
                continue                      # a drop: the riders fall down, as in the original
            return True
        return False


def wand_frei(pts_xz, hoehen, K_boden, K_wand, sc, weit=60.0, schritt=4.0, runden=8, offen=False, fest=()):
    P = np.column_stack([np.asarray(pts_xz, float)[:, 0], np.asarray(hoehen, float), np.asarray(pts_xz, float)[:, 1]]) / sc
    n = len(P)
    pr = Pruefer(K_boden, K_wand, sc)
    fest = set(fest)

    def seg(i):
        j = i + 1
        if j >= n:
            if offen:
                return False
            j = 0
        return pr.blockiert(P[i], P[j])

    def seite(i):
        a, b = P[(i - 1) % n], P[(i + 1) % n]
        t = (b - a)[[0, 2]]
        t = t / (np.linalg.norm(t) + 1e-9)
        return np.array([-t[1], 0, t[0]])

    # candidate shapes: (point offsets relative to the segment start, weights)
    formen = [((0,), (1.0,)), ((1,), (1.0,)), ((0, 1), (1.0, 1.0)),
              ((-1, 0, 1, 2), (0.5, 1.0, 1.0, 0.5)), ((-2, -1, 0, 1, 2, 3), (0.3, 0.7, 1.0, 1.0, 0.7, 0.3))]
    verschoben = set()
    for _r in range(runden):
        schlecht = [i for i in range(n) if seg(i)]
        if not schlecht:
            break
        for i in schlecht:
            if not seg(i):
                continue                       # fixed by a neighbour's shift
            gut = False
            for off in np.arange(schritt, weit + 1e-6, schritt):
                for s in (1, -1):
                    for rel, gew in formen:
                        idx = [(i + r_) % n for r_ in rel]
                        if offen and any(not 0 <= i + r_ < n for r_ in rel):
                            continue
                        if fest & set(idx):
                            continue
                        alt = {j: P[j].copy() for j in idx}
                        sd = {j: seite(j) for j in idx}
                        ok = True
                        for j, g in zip(idx, gew):
                            q = alt[j] + sd[j] * s * off * g
                            h = pr.boden_bei(q[0], q[2], alt[j][1])
                            if h is None:
                                ok = False
                                break
                            P[j] = np.array([q[0], h, q[2]])
                        if ok:
                            nb = sorted({(j + k) % n for j in idx for k in (-1, 0)})
                            ok = not any(seg(k) for k in nb)
                        if ok:
                            verschoben.update(idx)
                            gut = True
                            break
                        for j, v in alt.items():
                            P[j] = v
                    if gut:
                        break
                if gut:
                    break
    rest = [i for i in range(n) if seg(i)]
    bericht = {"verschoben": sorted(int(i) for i in verschoben), "noch_blockiert": rest}
    return P[:, [0, 2]] * sc, P[:, 1] * sc, bericht
