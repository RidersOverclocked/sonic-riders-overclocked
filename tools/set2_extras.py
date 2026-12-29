"""BOOST: air refill for the second track set (MKDD / Sunshine / Zelda courses, user test 2026-12-05:
"bei allen Strecken fehlen die Rampen und Abkürzungen, um Luft aufzufüllen").

The source maps keep their own geometry, so no new roads: everything sits on / along the course
(the user's rule: per type one real shortcut is enough, the others may be pure air paths):
  * 4 trick ramps (kicker surfaces, route "ramps" + ramp_kickers, alternating far / high) with a
    visible wedge,
  * 2 fly ramps (type 0x11 flat plate, only flyers take off) at the edge, dash-ring chain straight ahead first
    (29 / 46 / 59, ~12 high, par [170, 0.8, 0] like Splash Canyon), then along the course,
  * 2 grind rails (path group 0xCA) along the edge, Metal City bar, ~1.2 above the floor,
  * power: rows of breakable barrels (0x822 v0, Splash Canyon) at the course edges every ~200
    (Babylon Guardian style: power riders refill along the whole lap),
  * no type signs any more (24.12.: tools/schilder_setzen.nach_bau() after the build; 0x802: 0 Speed, 1 Power, 2 Fly).
All inputs in level units (pts xz, floor heights, floor triangles), output: look parts / images for
export_level and route fields (ramps, rail_paths, rails, objects) in the units the exporter expects.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "Strecken")

SCHRITT = 2.0            # dense sampling of the course (Riders units)
START_FREI = 160.0       # nothing in the start / finish zone
ENDE_FREI = 90.0
RING, SIGN, BARREL, DASHRING = 0x834, 0x802, 0x822, 0x848
RAIL_LEN = 340.0
RAMPEN = (0.13, 0.38, 0.63, 0.88)        # target lap fractions
FLY = (0.25, 0.75)
RAILS = (0.52, 0.06)
POWER_ABSTAND = 160.0
POWER_REIHE = 5


def _bilder():
    """small generated textures: trick ramp (orange / white chevrons), fly ramp (yellow / black)"""
    out = []
    for name, a, b in (("x_rampe_trick", (250, 140, 30), (255, 255, 255)),
                       ("x_rampe_flug", (250, 215, 30), (40, 40, 40))):
        im = Image.new("RGBA", (32, 32), a + (255,))
        d = ImageDraw.Draw(im)
        for k in range(-1, 3):
            y = k * 16
            d.polygon([(0, y + 10), (16, y), (32, y + 10), (32, y + 16), (16, y + 6), (0, y + 16)], fill=b + (255,))
        out.append((name, im))
    # 24.12. (Nutzer „4: Ja“): Keil-Seiten als dunkle Holzplanken (vorher grau 8x8), planar gelegt in
    # export_seaside.rampen_keile (RAMPE_SEITE_KACHEL), Farbton wie die Editor-Seiten
    im = Image.new("RGBA", (64, 64), (78, 46, 18, 255))
    d = ImageDraw.Draw(im)
    rng = np.random.default_rng(3)
    for y in range(0, 64, 16):
        d.line([(0, y), (63, y)], fill=(40, 22, 8, 255), width=2)
        for k in range(6):
            yy = y + 3 + int(rng.integers(0, 11))
            d.line([(int(rng.integers(0, 30)), yy), (int(rng.integers(34, 64)), yy)], fill=(92, 56, 24, 255))
        x = int(rng.integers(8, 56))
        d.line([(x, y), (x, y + 15)], fill=(40, 22, 8, 255), width=2)
    out.append(("x_rampe_seite", im))
    # 15.12. far / high ramp when there is no Splash Canyon import (export_seaside.RAMPE_BILD): chevrons up the
    # ramp (FF, "nach vorn") / down the ramp (BF, "nach unten"); image top = top edge of the ramp
    for name, a, zeig in (("x_rampe_weit", (250, 140, 30), 1), ("x_rampe_hoch", (20, 160, 170), -1)):
        im = Image.new("RGBA", (64, 64), a + (255,))
        d = ImageDraw.Draw(im)
        for k in range(2):
            y = k * 32 + 6
            pts = [(0, y + 16), (32, y), (64, y + 16), (64, y + 24), (32, y + 8), (0, y + 24)]
            if zeig < 0:
                pts = [(x_, 2 * y + 24 - y_) for x_, y_ in pts]
            d.polygon(pts, fill=(255, 255, 255, 255))
        out.append((name, im))
    return out


class Kurs:
    """dense closed course line in Riders units with distance lookups"""

    def __init__(self, pts, hs, wl, wr, sc, offen=False):
        P = np.column_stack([pts[:, 0] / sc, np.asarray(hs, float) / sc, pts[:, 1] / sc])
        seg = np.linalg.norm(np.diff(np.vstack([P, P[:1]])[:, [0, 2]], axis=0), axis=1)
        cum = np.concatenate([[0], np.cumsum(seg)])
        self.total = float(cum[-1])
        self.d = np.arange(0, self.total, SCHRITT)
        Pc = np.vstack([P, P[:1]])
        self.p = np.column_stack([np.interp(self.d, cum, Pc[:, k]) for k in range(3)])
        wlc, wrc = np.append(wl, wl[0]), np.append(wr, wr[0])
        self.wl, self.wr = np.interp(self.d, cum, wlc), np.interp(self.d, cum, wrc)
        n = len(self.d)
        f = self.p[(np.arange(n) + 2) % n] - self.p[(np.arange(n) - 2) % n]
        f[:, 1] = 0
        self.f = f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9)
        self.s = np.column_stack([self.f[:, 2], np.zeros(n), -self.f[:, 0]])      # one side (sign "+")
        self.head = np.degrees(np.arctan2(self.f[:, 0], self.f[:, 2]))
        self.belegt = np.zeros(n, bool)          # features placed
        self.sperre = np.zeros(n, bool)          # jump rides / bridges: no ramps there
        a = int(START_FREI / SCHRITT)
        self.belegt[:a] = True
        self.belegt[n - int(ENDE_FREI / SCHRITT):] = True
        # open tracks (City Escape, Sand Hill, Rooftop Run): the closing piece from the goal back to the start
        # is no course - ramps / barrels landed there in the void (night 06./07.12., Rooftop trick2/3, fly1)
        self.ende = float(cum[-2]) if offen else self.total
        if offen:
            self.belegt[self.d >= self.ende - ENDE_FREI] = True
            self.sperre[self.d >= self.ende - ENDE_FREI] = True

    def i(self, d):
        return int(round((d % self.total) / SCHRITT)) % len(self.d)

    def idx(self, d0, d1):
        return np.array([self.i(x) for x in np.arange(d0, d1, SCHRITT)])

    def drehung(self, d0, d1):
        h = self.head[self.idx(d0, d1)]
        dh = (np.diff(h) + 180) % 360 - 180
        return float(np.abs(np.cumsum(dh)).max()) if len(dh) else 0.0

    def frei(self, d0, d1, sperre=True):
        ii = self.idx(d0, d1)
        return not (self.belegt[ii].any() or (sperre and self.sperre[ii].any()))

    def belegen(self, d0, d1):
        self.belegt[self.idx(d0, d1)] = True


def _boden(Kf, sc, xz_riders, ref_riders, tol=6.0):
    """floor heights (Riders) under points, the floor closest to the reference"""
    import build_mkdd as bm
    r = bm.boden_hoehen(Kf, np.asarray(xz_riders) * sc, np.asarray(ref_riders) * sc, toleranz=tol * sc)
    return [(h / sc, ok) for h, ok in r]


LIFT = 0.15                      # ramp surface above the floor (was 0.4: a step you drove into)


def _rampen_boden(Kf, sc, p, f, L):
    """(floor height at p, slope along f over L) from the real floor triangles (Riders units)"""
    xz = [p[[0, 2]], (p + f * L)[[0, 2]], (p + f * L * 0.5)[[0, 2]]]
    fl = _boden(Kf, sc, xz, [p[1]] * 3, tol=4.0)
    h = [hv if o else p[1] for hv, o in fl]
    return float(h[0]), float((h[1] - h[0]) / L)


def _suche(k, ziel, pruef, weite=0.12):
    """nearest course distance to the target fraction where pruef(d) holds"""
    t = ziel * k.total
    for off in np.arange(0, weite * k.total, 6.0):
        for d in (t + off, t - off):
            d = d % k.total
            if pruef(d):
                return d
    return None


def _keil(p, f, n, w, L, hh, tex, sc, neigung=0.0):
    """visible wedge (Riders units in, level units out) matching export_seaside.ramp_kickers:
    starts flush on the floor at p (LIFT above it) and follows the floor slope `neigung` (rise per
    unit along f), so it neither floats nor sinks in on slopes"""
    up = np.array([0, 1.0, 0])
    a0, a1 = p - n * w + up * LIFT, p + n * w + up * LIFT
    b0, b1 = a0 + f * L + up * (hh + neigung * L), a1 + f * L + up * (hh + neigung * L)
    g0, g1 = p - n * w + f * L + up * (neigung * L - 1.5), p + n * w + f * L + up * (neigung * L - 1.5)
    tris, uvs = [], []
    # top (chevrons along the ramp)
    for t, uv in (((a0, a1, b1), ((0, 0), (1, 0), (1, L / 8))), ((a0, b1, b0), ((0, 0), (1, L / 8), (0, L / 8)))):
        tris.append((tex, t, uv))
    # front face and sides
    for t in ((b0, b1, g1), (b0, g1, g0), (a0, b0, g0), (a1, g1, b1)):
        tris.append(("x_rampe_seite", t, ((0, 0), (1, 0), (1, 1))))
    out = {}
    for tx, t, uv in tris:
        out.setdefault(tx, ([], []))
        out[tx][0].append(np.array(t) * sc)
        out[tx][1].append(uv)
    return out


def ausstatten(pts, hs, wl, wr, sc, Kf, gesperrt=(), name="", eigene_schienen=None, eigene_rampen=None, offen=False,
               rampen_aus=(), schilder=True, fass_rand=4.0):
    """pts (n,2) xz and hs (n,) floor heights in level units, wl / wr half widths (Riders), Kf floor
    triangles (level units), gesperrt: route point indices to keep clear (jump rides, bridges).
    eigene_schienen / eigene_rampen: route "rails" / "ramps" the user made in the editor (level units,
    editor_schutz) - used instead of generated ones; rail bars and ramp wedges are built for them.
    -> (parts, images, route_fields)"""
    from streckenbau import rail_bar, RAIL_BAR_TEX, RAIL_GLOW_TEX
    schilder_an = schilder
    hs = np.array([h[0] if isinstance(h, tuple) else h for h in hs], float)
    k = Kurs(pts, hs, np.asarray(wl, float), np.asarray(wr, float), sc, offen=offen)
    n_pts = len(pts)
    cum_pts = np.linspace(0, k.total, n_pts, endpoint=False)
    for j in gesperrt:
        k.sperre[k.idx(cum_pts[j % n_pts] - 30, cum_pts[j % n_pts] + 40)] = True
    teile, ramps, objs, rails, schilder = {}, [], [], [], []

    def dist_von(q):
        """course distance of the dense course point nearest to q (Riders units)"""
        return float(k.d[int(np.argmin(np.linalg.norm(k.p[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1)))])

    def eben(d0, d1, tol, steil=0.3):
        """even slope: small residual against a straight fit, not too steep"""
        ii = k.idx(d0, d1)
        x, y = np.arange(len(ii)) * SCHRITT, k.p[ii, 1]
        a, b = np.polyfit(x, y, 1)
        return abs(a) < steil and float(np.abs(y - (a * x + b)).max()) < tol

    def anstieg(d):
        ii = k.idx(d - 10, d + 14)
        return float(np.polyfit(np.arange(len(ii)) * SCHRITT, k.p[ii, 1], 1)[0])

    rampen_belegt = np.zeros(len(k.d), bool)
    schienen = []

    def schild(d, seite, var):
        i = k.i(d)
        w = (k.wl[i] if seite < 0 else k.wr[i])
        q = k.p[i] + k.s[i] * seite * max(4.0, w - 3.0)
        schilder.append((q, k.head[i], var))

    # ---- grind rails along the edge (smooth, close to the course floor, else another place)
    def schiene(d):
        ii = k.idx(d, d + RAIL_LEN)
        seite = 1 if k.wr[ii].mean() >= k.wl[ii].mean() else -1
        for versuch in (0, 1):
            if versuch == 0:
                w = np.minimum(k.wr[ii] if seite > 0 else k.wl[ii], 40.0)
                lat = seite * np.maximum(4.0, w - 6.0)
                lat = np.convolve(np.pad(lat, 10, mode="edge"), np.ones(21) / 21, "valid")
            else:
                lat = seite * np.full(len(ii), 6.0)
            xz = k.p[ii][:, [0, 2]] + (k.s[ii] * lat[:, None])[:, [0, 2]]
            fl = _boden(Kf, sc, xz, k.p[ii, 1], tol=3.0)
            if sum(1 for _h, o in fl if not o) <= 0.1 * len(fl):
                break
        else:
            return None
        y = np.array([h if o else k.p[j, 1] for (h, o), j in zip(fl, ii)])
        r = 3                      # over bumps, never into them: running max over +-6, then smoothed
        ym = np.array([y[max(0, a - r):a + r + 1].max() for a in range(len(y))])
        ym = np.convolve(np.pad(ym, 4, mode="edge"), np.ones(9) / 9, "valid")
        ym = np.maximum(ym, y) + 1.2
        pts_r = np.column_stack([xz[:, 0], ym, xz[:, 1]])
        st = np.abs(np.diff(ym)) / np.maximum(np.linalg.norm(np.diff(xz, axis=0), axis=1), 1e-6)
        if st.max() > 0.5 or np.abs(ym - k.p[ii, 1]).max() > 8.0:
            return None
        return pts_r, seite

    if eigene_schienen is not None:
        from streckenbau import rail_spline
        for r in eigene_schienen:
            cp = np.asarray(r.get("points") or [], float) / sc
            if len(cp) < 2:
                continue
            pts_r = rail_spline(cp, 2.0)
            rails.append({"pts": np.asarray(pts_r).round(3).tolist(), "speed": r.get("speed", 240)})
            d0, d1 = dist_von(pts_r[0]), dist_von(pts_r[-1])
            if d1 < d0:
                d1 += k.total
            k.belegen(d0 - 20, d1 + 10)
            mid = pts_r[len(pts_r) // 2]
            j = k.i(dist_von(mid))
            seite = 1 if float(np.dot(np.asarray(mid) - k.p[j], k.s[j])) >= 0 else -1
            schienen.append((d0 - 20, d1 + 10, seite))
    for nr, z in enumerate(RAILS if eigene_schienen is None else ()):
        gef = {}

        def ok(d):
            if not k.frei(d - 20, d + RAIL_LEN + 10, sperre=False):
                return False
            gef["r"] = schiene(d)
            return gef["r"] is not None
        d = _suche(k, z, ok, weite=0.25)
        if d is None:
            continue
        pts_r, seite = gef["r"]
        rails.append({"pts": pts_r.round(3).tolist(), "speed": 240})
        k.belegen(d - 20, d + RAIL_LEN + 10)
        schienen.append((d - 20, d + RAIL_LEN + 10, seite))
        schild(d - 35, seite, 0)
    # ---- the user's ramps (editor): wedges for them, floor height / slope measured again
    for r in eigene_rampen or ():
        r = dict(r)
        fly = bool(r.get("fly")) or r.get("type") == "FLY"
        L = float(r.get("length", 20.0 if fly else 14.0))
        hh = float(r.get("height", 6.0 if fly else 4.5))
        w = float(r.get("half_width", 15.0 if fly else 9.0))
        hd = math.radians(float(r.get("heading", 0.0)))
        f = np.array([math.sin(hd), 0.0, math.cos(hd)])
        n_ = np.array([-f[2], 0.0, f[0]])
        p = np.asarray(r["p"], float) / sc
        if not r.get("original") and not r.get("neigung_fest"):   # original ramps (13.12.): slope measured on the source
            # ramp itself; "neigung_fest" (15.12., editor fields Neigung / quer / "Boden folgen"): the user's height,
            # slope and sideways slope stay as set
            p[1], ng = _rampen_boden(Kf, sc, p, f, L)
            r["p"] = [round(float(v * sc), 2) for v in p]
            r["neigung"] = round(ng, 4)
        ramps.append(r)
        d = dist_von(p)
        k.belegen(d - 30, d + 70)
        rampen_belegt[k.idx(d - 30, d + 70)] = True
        # (wedge: built by the exporter from route.ramps, 2026-12-09 ramps = one object)
    # ---- trick ramps
    for nr, z in enumerate(RAMPEN if eigene_rampen is None else ()):
        # route["rampen_aus"]: generated ramps left out by id (13.12., Mushroom Bridge trick2 at P91 sat in a long bend,
        # the riders flew straight on, landed outside the fence and hung in a dead end at P99 in 9 of 9 CPU runs)
        if "trick%d" % nr in rampen_aus:
            continue

        def ok(d):
            if not k.frei(d - 30, d + 70):
                return False
            if k.drehung(d - 20, d + 60) > 25 or not eben(d - 10, d + 24, 1.5):
                return False
            y0, a = k.p[k.i(d), 1], anstieg(d)
            ii = k.idx(d + 14, d + 60)
            return float((k.p[ii, 1] - (y0 + a * (np.arange(len(ii)) * SCHRITT + 14))).max()) < 4.0
        d = _suche(k, z, ok)
        if d is None:
            continue
        k.belegen(d - 30, d + 70)
        rampen_belegt[k.idx(d - 30, d + 70)] = True
        i = k.i(d)
        w = float(min(14.0, min(k.wl[i], k.wr[i]) - 1.0))
        typ = "FF" if nr % 2 == 0 else "BF"
        p = k.p[i].copy()
        # 15.12. high ramps like the originals (quarter circle, user "Und ja, der Umbau darf passieren"): 9 x 6.5
        L_, H_ = (9.0, 6.5) if typ == "BF" else (14.0, 4.5)
        p[1], ng = _rampen_boden(Kf, sc, p, k.f[i], L_)
        ramps.append({"p": [round(float(v * sc), 2) for v in p], "heading": round(float(k.head[i]), 1), "type": typ,
                      "auto": True, "half_width": round(w, 1), "length": L_, "height": H_, "neigung": round(ng, 4),
                      "id": "trick%d" % nr})
        # (wedge: built by the exporter from route.ramps, 2026-12-09 ramps = one object)
    # ---- fly ramps + dash-ring chains
    n_ring = 0
    for nr, z in enumerate(FLY if eigene_rampen is None else ()):
        if "fly%d" % nr in rampen_aus:
            continue

        def ok(d):
            return k.frei(d - 30, d + 110) and k.drehung(d, d + 70) < 20 and eben(d - 10, d + 30, 2.5)
        d = _suche(k, z, ok)
        if d is None:
            continue
        k.belegen(d - 30, d + 110)
        rampen_belegt[k.idx(d - 30, d + 110)] = True
        i = k.i(d)
        seite = 1 if k.wr[i] >= k.wl[i] else -1
        w = k.wr[i] if seite > 0 else k.wl[i]
        lat = seite * max(0.0, min(w - 10.0, 18.0))
        # only as far out as the floor goes on at the course height (Music Park fly1 hung over the edge,
        # 14 above the floor below, night 06./07.12.)
        while abs(lat) > 0:
            q = k.p[i] + k.s[i] * lat
            h_, ok_ = _boden(Kf, sc, [q[[0, 2]]], [k.p[i][1]], tol=2.0)[0]
            if ok_:
                break
            lat = seite * max(0.0, abs(lat) - 3.0)
        p = k.p[i] + k.s[i] * lat
        p[1], ng = _rampen_boden(Kf, sc, p, k.f[i], 16.0)
        ramps.append({"p": [round(float(v * sc), 2) for v in p], "heading": round(float(k.head[i]), 1), "type": "FLY",
                      "fly": True, "auto": True, "half_width": 7.0, "length": 16.0, "height": 5.0, "neigung": round(ng, 4),
                      "id": "fly%d" % nr})
        # (wedge: built by the exporter from route.ramps, 2026-12-09 ramps = one object)
        kette = [p + k.f[i] * a + np.array([0, 12.0, 0]) for a in (29.0, 46.0, 59.0)]
        for a in np.arange(100.0, 420.0, 40.0):
            j = k.i(d + a)
            q = k.p[j] + k.s[j] * lat * max(0.0, 1 - (a - 100) / 200)      # back to the middle
            ymax = float(k.p[k.idx(d + a - 20, d + a + 20), 1].max())
            kette.append(np.array([q[0], max(q[1], ymax) + 10.0, q[2]]))
        for a_, b_ in zip(kette, kette[1:] + [kette[-1] + (kette[-1] - kette[-2])]):
            v = b_ - a_
            objs.append({"type": DASHRING, "pos": [round(float(x), 3) for x in a_],
                         "yaw": round(math.degrees(math.atan2(v[0], v[2])), 1),
                         "pitch": round(-math.degrees(math.atan2(v[1], math.hypot(v[0], v[2]))), 1) if a_ is not kette[0] else -10.0,
                         "par": [170.0, 0.8, 0.0]})
            n_ring += 1
        schild(d - 35, seite, 2)            # 2 = FLY (gelb), 24.12.
    # ---- power barrels at the edges
    n_fass = 0
    seite = 1
    for d in np.arange(START_FREI + 40, k.ende - ENDE_FREI - 20, POWER_ABSTAND):
        if rampen_belegt[k.idx(d - 10, d + 3 * POWER_REIHE + 10)].any():
            continue
        if any(a <= d <= b for a, b, _s in schienen):          # beside a rail: the other side
            seite = -next(s_ for a, b, s_ in schienen if a <= d <= b)
        reihe = []
        for b in range(POWER_REIHE):
            j = k.i(d + 3.0 * b)
            w = k.wr[j] if seite > 0 else k.wl[j]
            # fass_rand: distance of the barrel row from the corridor wall (14.12. Termina: CPU riders running along the
            # wall hit the row 4 from it head-on, stopped, turned round and were reset by the game - build_set2 "fass_rand")
            q = k.p[j] + k.s[j] * seite * max(4.0, min(w, 40.0) - fass_rand)
            reihe.append((q, j))
        fl = _boden(Kf, sc, [q[[0, 2]] for q, _j in reihe], [q[1] for q, _j in reihe])
        for (q, j), (h, o) in zip(reihe, fl):
            if not o:
                continue
            objs.append({"type": BARREL, "pos": [round(float(q[0]), 3), round(float(h) + 1.6, 3), round(float(q[2]), 3)],
                         "yaw": round(float(k.head[j]), 1), "par": [0.0, 1.0, 0.0], "variant": 0, "src": 2})   # model centred: half its height up
            n_fass += 1
        if n_fass and len(schilder) < 12 and abs(d - (START_FREI + 40)) < 1:
            schild(d - 35, seite, 1)        # 1 = POWER (rot), 24.12.
        seite = -seite
    # 24.12. (Nutzer „ja“): keine Typ-Schilder mehr von hier - tools/schilder_setzen.nach_bau() setzt sie nach dem Bau
    # (build_set2/3). Die Liste oben bleibt nur, weil das Power-Schild davon abhing (len(schilder) < 12); "schilder": False
    # (Hyrule, 14.12.) gilt jetzt über schilder_setzen.OHNE / route "schilder_aus".
    schilder = []
    for q, h, var in schilder:
        fl = _boden(Kf, sc, [q[[0, 2]]], [q[1]])[0]
        objs.append({"type": SIGN, "pos": [round(float(q[0]), 3), round(float(fl[0] if fl[1] else q[1]), 3),
                                           round(float(q[2]), 3)], "yaw": round(float(h), 1), "variant": var})
    # ---- look parts
    parts, images = [], _bilder()
    for tx, (T, U) in teile.items():
        T = np.array(T, float)
        parts.append((tx, 0, T, np.array(U, float), np.full((len(T), 3, 4), 255, np.uint8)))
    bars = []
    for r in rails:
        bars += rail_bar(r["pts"], sc, None)
    gruppen = {}
    for tex, _lay, _fl, tri in bars:
        g = gruppen.setdefault(tex, ([], [], []))
        g[0].append([v[0] for v in tri])
        g[1].append([v[1] for v in tri])
        g[2].append([v[2] for v in tri])
    for tex, (T, U, C) in gruppen.items():
        parts.append((tex, 0, np.array(T, float), np.array(U, float), np.array(C, np.uint8)))
    for tname, path in (RAIL_BAR_TEX,) + RAIL_GLOW_TEX:
        images.append((tname, Image.open(os.path.join(LIB, path)).convert("RGBA")))
    felder = {"ramps": ramps, "ramp_kickers": True, "rail_paths": rails,
              "rails": [{"points": [[round(v * sc, 2) for v in q] for q in r["pts"][::8]], "speed": r["speed"]} for r in rails],
              "objects": objs}
    print("%s Luft: %d Trickrampen, %d Fliegerampen (%d Dash-Ringe), %d Schienen, %d Power-Fässer, %d Schilder"
          % (name, sum(1 for r in ramps if r["type"] != "FLY"), sum(1 for r in ramps if r["type"] == "FLY"),
             n_ring, len(rails), n_fass, len(schilder)))
    return parts, images, felder
