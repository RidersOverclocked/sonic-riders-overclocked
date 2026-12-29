"""Offline check of a built track against the collision the game really gets (spielkollision.bin).

    python tools/streckenpruefung.py                 -> all tracks in strecken/zielplaetze.json
    python tools/streckenpruefung.py <ordner> ...    -> only these
    python tools/streckenpruefung.py --json out.json -> also machine-readable

Checks (all in Riders units, the scale of route.json):
  * line: floor under every course point (no floor within 40 = "kein Boden"), line under the floor
    ("im Boden"), wall triangles crossing the segment to the next point ("Wand quer")
    -- points covered by a ride (Pfadfahrt) are skipped
  * start: slope of the start grid, closing segment (last point == first point breaks the lap count)
  * rides: floor under the end of every ride
  * objects: item boxes / power objects / signs / obstacles in or far above the floor
  * ramps: floor under the ramp foot
  * ramp front edges: hovering over the level floor (--rampen: list for every folder in strecken/)
  * overlapping road (19.12.): the road of another course part reaching into this one as a step (two floor
    layers 1.2-8 apart); power obstacles closer than 17 to the line (hint); pit stops 0x82A exactly on the topmost
    floor layer (like the originals); item boxes < 1 s apart on one lane (200 km/h); landing space behind FF/BF
    ramps for charge levels 0-4 (wall / ceiling / obstacle / outside the boundary / other course part)
  * power slots (built archive work/us/stages/<arc>, --archive <dir> for another folder): every barrel
    0x822 needs a slot with motion, otherwise the GC freezes when it breaks (14.12.)
It changes nothing.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

VORAB = "--vorab" in sys.argv
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ST = os.path.join(ROOT, "strecken")

# objects that should stand on the floor: type -> (allowed below floor, allowed above floor) in Riders
# calibrated on the 16 originals (median height over floor: item box 0, power barrel 1.6 or 0, block 0,
# signs 7-15 (hanging), obstacles 0-5)
STAND = {2010: (0.25, 4.0), 2082: (0.3, 4.0), 2080: (0.3, 4.0), 2084: (1.5, 6.0)}
NAMEN = {2010: "Itembox", 2082: "Power-Fass", 2080: "Power-Block", 2050: "Schild", 2084: "Hindernis"}


class Kol:
    def __init__(self, ordner, sc):
        if VORAB:
            self._aus_level(ordner, sc)
            return
        meta = json.load(open(os.path.join(ST, ordner, "spielkollision.json")))
        a = np.fromfile(os.path.join(ST, ordner, "spielkollision.bin"), "<f4").reshape(-1, 3, 3).astype(np.float64) / sc
        n = meta["anzahl"]
        self.boden = a[:n[0]]
        self.wand = a[n[0]:n[0] + n[1]]
        self.alle = a[:n[0] + n[1] + n[2] + n[3]]
        # the game treats steep "floor" down to ny 0.25 as floor; walls are the wall group
        self._pre = {}

    def _aus_level(self, ordner, sc):
        """--vorab: right after building, before the export: the collision layer of level.bin
        (no corridor walls of the exporter)"""
        b = open(os.path.join(ST, ordner, "level.bin"), "rb").read()
        n = len(b) // 76
        P = np.frombuffer(b[:36 * n], "<f4").reshape(n, 3, 3).astype(np.float64) / sc
        L = np.frombuffer(b[72 * n:73 * n], np.uint8)
        K = P[(L == 1) | (L == 2)]
        nr = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
        ny = np.abs(nr[:, 1]) / (np.linalg.norm(nr, axis=1) + 1e-12)
        self.boden, self.wand = K[ny >= 0.25], K[ny < 0.25]
        self.alle = K
        self._pre = {}

    def _p(self, key, T):
        if key not in self._pre:
            a, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
            lo, hi = T.min(1), T.max(1)
            self._pre[key] = (a, e1, e2, lo, hi)
        return self._pre[key]

    def ray(self, key, T, o, d, tmax):
        """distances t (0..tmax) where the ray o + t*d hits triangles of T (d normalised)"""
        a, e1, e2, lo, hi = self._p(key, T)
        end = o + d * tmax
        bl, bh = np.minimum(o, end) - 0.01, np.maximum(o, end) + 0.01
        m = np.all((hi >= bl) & (lo <= bh), 1)
        if not m.any():
            return np.zeros(0)
        a, e1, e2 = a[m], e1[m], e2[m]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-12
        f = 1 / np.where(ok, det, 1)
        s = o - a
        u = f * (s * h).sum(1)
        q = np.cross(s, e1)
        v = f * (q * d).sum(1)
        t = f * (e2 * q).sum(1)
        hit = ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t >= 0) & (t <= tmax)
        return t[hit]

    def boden_unter(self, p, hoch=3.0, tief=40.0):
        """height of the nearest floor below p + hoch (None if none within tief)"""
        o = np.array(p, float) + [0, hoch, 0]
        t = self.ray("b", self.boden, o, np.array([0, -1.0, 0]), hoch + tief)
        return None if not len(t) else float(o[1] - t.min())

    def boden_ueber(self, p, bis=15.0):
        t = self.ray("b", self.boden, np.array(p, float), np.array([0, 1.0, 0]), bis)
        return None if not len(t) else float(t.min())

    def wand_quer(self, p, q, hoehe=(1.5, 4.0)):
        """None (free) / "eben" (wall on a level road: floor goes on at the same height behind it) /
        "stufe" (floor behind it more than 1.5 higher). Drops (floor behind lower) are not reported."""
        d = np.array(q, float) - p
        L = np.linalg.norm(d)
        if L < 1e-6:
            return None
        d /= L
        for h in hoehe:
            o = np.array(p, float) + [0, h, 0]
            t = self.ray("w", self.wand, o, d, L)
            t = t[(t > 0.02 * L) & (t < 0.98 * L)]
            if not len(t):
                continue
            t0 = float(t.min())
            vor = self.boden_unter(o + d * max(t0 - 1.0, 0), 1.0, 40)
            hin = self.boden_unter(o + d * (t0 + 1.0), 3.0, 40)
            if vor is None or hin is None:
                continue
            vor = max(vor, float(p[1]))           # the line's own floor (a line in the air over a drop)
            if hin > vor + 1.5:
                return "stufe"
            if hin > vor - 1.5:
                return "eben"
        return None


def bereiche(fehler, n):
    """[3, 4, 5, 9] -> '3–5, 9'"""
    out, s = [], None
    for i in sorted(fehler) + [None]:
        if s is None:
            s = e = i
        elif i is not None and i == e + 1:
            e = i
        else:
            out.append(str(s) if s == e else "%d–%d" % (s, e))
            s = e = i
    return ", ".join(out)


def basis_stufe(ordner):
    """base stage (extracted_us/files/<n>) of the slot the track sits on in zielplaetze.json, else None"""
    try:
        import zielplaetze
        z = json.load(open(os.path.join(ST, "zielplaetze.json"), encoding="utf-8"))["plaetze"]
        for slot, e in z.items():
            if e.get("strecke") == ordner:
                rr, vv = map(int, slot.split("-"))
                return int(zielplaetze.stage_of(rr, vv))
    except Exception:                                 # noqa: BLE001
        return None
    return None


def pruefen(ordner, name=None):
    r = json.load(open(os.path.join(ST, ordner, "route.json"), encoding="utf-8"))
    sc = float(r["scale"])
    k = Kol(ordner, sc)
    P = np.array([q["p"] for q in r["points"]], float) / sc
    n = len(P)
    offen = bool(r.get("abschnitte")) or r.get("loop") is False
    bef = {"ordner": ordner, "name": name or r.get("name", ordner), "punkte": n, "fehler": {}}

    # points covered by rides: nearest course point to ride start .. ride end (forward)
    def naechster(x):
        return int(np.argmin(((P - x) ** 2).sum(1)))
    in_fahrt = set()
    fahrt_enden = []
    for rd in r.get("rides", []):
        pts = np.array(rd.get("points", []), float) / sc
        if len(pts) < 2:
            continue
        i0, i1 = naechster(pts[0]), naechster(pts[-1])
        j = i0
        while j != i1 and len(in_fahrt) < 10 * n:
            in_fahrt.add(j)
            j = (j + 1) % n
        in_fahrt.add(i1)
        fahrt_enden.append(pts[-1])

    kein, im, quer, stufe = [], [], [], []
    rampen = np.array([np.array(rp["p"], float) / sc for rp in r.get("ramps", [])]).reshape(-1, 3)
    for i, p in enumerate(P):
        if i in in_fahrt:
            continue
        b = k.boden_unter(p)
        if b is None:
            kein.append(i)
            u = k.boden_ueber(p)
            if u is not None:
                im.append(i)
        j = i + 1
        if j >= n:
            if offen:
                continue
            j = 0
        if j in in_fahrt and i in in_fahrt:
            continue
        art = k.wand_quer(p if b is None else np.array([p[0], b, p[2]]), P[j] if k.boden_unter(P[j]) is None
                          else np.array([P[j][0], k.boden_unter(P[j]), P[j][2]]))
        if art and len(rampen) and (np.linalg.norm(rampen - p, axis=1) < 20).any():
            art = None                                # the ramp's own faces
        if art == "eben":
            quer.append(i)
        elif art == "stufe":
            stufe.append(i)
    F = bef["fehler"]
    if kein:
        F["Linie ohne Boden"] = (len(kein), bereiche(kein, n))
    if im:
        F["Linie im Boden (Boden darüber)"] = (len(im), bereiche(im, n))
    if quer:
        F["Wand quer auf ebener Fahrbahn"] = (len(quer), bereiche(quer, n))
    if stufe:
        F["Stufe/Wand aufwärts"] = (len(stufe), bereiche(stufe, n))

    # start grid: the riders stand ~43 behind the gate; floor sloping DOWN towards the line lets them slide
    # over it before "GO" (DK Mountain 2026-12-05). Same limits as build_mkdd.flacher_start: 1/2 points
    # behind at most 0.3, 3 points behind at most 1.5 higher than the start
    if not offen:
        hs = [k.boden_unter(P[i % n]) for i in (0, -1, -2, -3)]
        if None in hs:
            F["Start ohne Boden"] = (1, str([None if h is None else round(h, 1) for h in hs]))
        else:
            d = [hs[j] - hs[0] for j in (1, 2, 3)]
            if d[0] > 1.0 or d[1] > 1.0 or d[2] > 2.0:          # Sunset (0.5) runs fine in the game
                F["Startfeld fällt zur Linie ab"] = (1, "hinter dem Start höher um %.1f / %.1f / %.1f" % tuple(d))
    if not offen and np.linalg.norm(P[-1] - P[0]) < 0.5:
        F["Letzter Punkt = Startpunkt"] = (1, "Runde zählt nicht")

    # rides end over floor
    ohne = [str(i) for i, e in enumerate(fahrt_enden) if k.boden_unter(e, 5, 30) is None]
    if ohne:
        F["Pfadfahrt endet ohne Boden"] = (len(ohne), ", ".join(ohne))

    # objects (as the exporter writes them: it lifts buried item boxes / power objects onto the floor)
    import export_seaside
    # per shown model (15.12.): the power slot shows a different model per base stage (Green Cave v1 = arrow
    # sign, foot on the floor); the exporter places those by STEH_MODELL, so judge them by that, not by type
    stufe = basis_stufe(ordner)
    export_seaside.STUFE_BASIS[0] = stufe
    roh = r.get("objects", [])
    if stufe is not None:
        roh = export_seaside.power_objects_for_base(roh, os.path.join(ROOT, "extracted_us", "files", str(stufe)))
    objekte = export_seaside.objekte_auf_boden(roh, [{"attr": 0, "tris": k.boden}])
    modell_falsch = []
    for o in objekte:
        m = export_seaside.STEH_MODELL.get((o.get("src", stufe), o.get("type"), int(o.get("variant", 0))))
        if m is None:
            continue
        p = np.array(o["pos"], float)
        b = k.boden_unter(p, 2.0, 10.0)
        if b is not None and abs(p[1] - b - m) > 0.6:
            modell_falsch.append(round(float(p[1] - b - m), 1))
    if modell_falsch:
        F["Power-Modell (Schild) nicht auf dem Boden"] = (len(modell_falsch), "Abweichung: %s" % sorted(modell_falsch)[:8])
    for typ, (unten, oben) in STAND.items():
        schlecht = []
        for o in objekte:
            if o.get("type") != typ:
                continue
            if export_seaside.STEH_MODELL.get((o.get("src", stufe), o.get("type"), int(o.get("variant", 0)))) is not None:
                continue                              # judged per model above
            p = np.array(o["pos"], float)
            b = k.boden_unter(p, 2.0, 10.0)
            if b is None:
                continue  # object over a gap / on a rail: not judged
            dy = p[1] - b
            if dy < -unten or dy > oben:
                schlecht.append(round(dy, 1))
        if schlecht:
            F["%s im/über Boden" % NAMEN[typ]] = (len(schlecht), "Höhe über Boden: %s" % [float(x) for x in sorted(schlecht)[:8]])

    # ramp front edge over the road (15.12.: riders drove under the kicker) - as the exporter writes it
    if r.get("ramps"):
        sw = rampen_abstand(ordner)
        if sw["schwebt_nachher"]:
            F["Rampen-Vorderkante schwebt"] = (len(sw["schwebt_nachher"]), ", ".join(
                "%s (+%.2f)" % (i, dd) for i, dd in sw["schwebt_nachher"][:12]))
        if sw["ohne_boden"]:
            bef["hinweise"] = bef.get("hinweise", []) + ["Rampe ohne Boden unter der Vorderkante: %s"
                                                         % ", ".join(map(str, sw["ohne_boden"]))]

    # ramps
    schwebt = []
    for i, rp in enumerate(r.get("ramps", [])):
        p = np.array(rp["p"], float) / sc
        b = k.boden_unter(p, 3.0, 10.0)
        if b is None or abs(p[1] - b) > 1.0:
            schwebt.append("%s (%s)" % (rp.get("id", i), "kein Boden" if b is None else "%.1f" % (p[1] - b)))
    if schwebt:
        F["Rampe nicht am Boden"] = (len(schwebt), ", ".join(schwebt))

    # 19.12.: road of another course part reaching into this one as a step; power obstacles near the line
    if not VORAB:
        ue = ueberdeckte_fahrbahn(r, sc, k.boden)
        if ue:
            kps = sorted({a for a, _b, _h in ue})
            fr = sorted({b for _a, b, _h in ue})
            F["Überdeckte Fahrbahn (Stufe)"] = (len(kps), "Kp %s, Fahrbahn von Kp %s, Stufe bis %.1f"
                                                % (bereiche(kps, n), bereiche(fr, n), max(h for _a, _b, h in ue)))
    if not VORAB:
        bx = itemboxen_dicht(r)
        if bx:
            F["Itemboxen < 1 s hintereinander"] = (len(bx), ", ".join("Obj %d→%d Kp %d (%.2f s)" % x for x in bx[:10])
                                                   + (" … (%d)" % len(bx) if len(bx) > 10 else ""))
        rl = rampen_landung(ordner, r)
        if rl:
            F["Rampe: Landeplatz"] = (len(rl), ", ".join("%s Kp %d Stufe %d: %s" % x for x in rl))
    tb = tankstellen_boden(r, k.boden)
    if tb:
        F["Tankstelle nicht auf dem Boden"] = (len(tb), ", ".join("Obj %d (%s)" % x for x in tb))
    ph = power_nah_linie(r, sc)
    if ph:
        bef["hinweise"] = bef.get("hinweise", []) + ["Power-Hindernis nahe der CPU-Linie (Modell je Grundstufe prüfen): %s"
                                                     % ", ".join("Obj %d Kp %d (%+.0f)" % x for x in ph[:12])
                                                     + (" … (%d)" % len(ph) if len(ph) > 12 else "")]
    return bef


# --- 19.12. (1.0.1, DH CPU hangs Kp 161-168): overlapping road of another course part, power obstacles near the line
UEB_ZELLE = 2.0


def _boden_gitter(T):
    """floor triangles -> grid cell (2 units) -> triangle indices"""
    import collections
    import math
    g = collections.defaultdict(list)
    lo, hi = T[:, :, [0, 2]].min(1), T[:, :, [0, 2]].max(1)
    a, b = np.floor(lo / UEB_ZELLE).astype(int), np.floor(hi / UEB_ZELLE).astype(int)
    for i in range(len(T)):
        for x in range(a[i, 0], b[i, 0] + 1):
            for z in range(a[i, 1], b[i, 1] + 1):
                g[(x, z)].append(i)
    return g


def _lagen(T, g, x, z, ref):
    """floor heights at (x, z) within ref-12 .. ref+10, sorted"""
    import math
    hs = []
    for i in g.get((int(math.floor(x / UEB_ZELLE)), int(math.floor(z / UEB_ZELLE))), ()):
        A, B, C = T[i]
        d = (B[2] - C[2]) * (A[0] - C[0]) + (C[0] - B[0]) * (A[2] - C[2])
        if abs(d) < 1e-9:
            continue
        l1 = ((B[2] - C[2]) * (x - C[0]) + (C[0] - B[0]) * (z - C[2])) / d
        l2 = ((C[2] - A[2]) * (x - C[0]) + (A[0] - C[0]) * (z - C[2])) / d
        if min(l1, l2, 1 - l1 - l2) >= -1e-6:
            y = l1 * A[1] + l2 * B[1] + (1 - l1 - l2) * C[1]
            if ref - 12 <= y <= ref + 10:
                hs.append(y)
    return sorted(hs)


def _kurs_glatt(r, sc):
    import export_seaside
    corr = export_seaside.Corridor(r, sc)
    corr.loop = True
    S, WL, WR, SEG = corr._smooth()
    Tn = np.gradient(S, axis=0)
    Tn[:, 1] = 0
    Tn /= np.maximum(np.linalg.norm(Tn, axis=1)[:, None], 1e-9)
    Nn = np.stack([-Tn[:, 2], np.zeros(len(S)), Tn[:, 0]], 1)            # left
    return S, WL, WR, SEG, Nn


def ueberdeckte_fahrbahn(r, sc, boden):
    """the road of ANOTHER course part (along the line further than max(60, 1.5 x widths), height +-8) reaches into
    this road and two floor layers 1.2-8 apart lie there: a step in the middle of the road (Data Highway Kp 166-168:
    the upper hairpin leg's road lay 2.5 above the lower one, CPUs stuck at its edge). Level crossings (one layer)
    do not count. -> [(kp, other kp, step height)]"""
    S, WL, WR, SEG, Nn = _kurs_glatt(r, sc)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))])
    tot = cum[-1]
    W = np.maximum(WL, WR)
    g = _boden_gitter(boden)
    out = []
    for i in range(0, len(S), 2):
        ds = np.abs(cum - cum[i])
        ds = np.minimum(ds, tot - ds)
        fern = (ds > np.maximum(60.0, 1.5 * (W + W[i]))) & (np.abs(S[:, 1] - S[i][1]) < 8.0)
        if not fern.any():
            continue
        for u in np.arange(-(WR[i] - 3.0), WL[i] - 3.0 + 1e-6, 2.0):
            q = S[i] + Nn[i] * u
            dd = np.hypot(S[:, 0] - q[0], S[:, 2] - q[2])
            f = fern & (dd < W + 2)
            if not f.any():
                continue
            k = np.nonzero(f)[0][np.argmin(dd[f])]
            v = q - S[k]
            lat = v[0] * Nn[k, 0] + v[2] * Nn[k, 2]
            if abs(lat) >= (WL[k] if lat > 0 else WR[k]) - 1:
                continue
            hs = _lagen(boden, g, q[0], q[2], S[i][1])
            zw = [b - a for a, b in zip(hs, hs[1:]) if 1.2 < b - a < 8.0]
            if zw:
                out.append((int(SEG[i]) - 1, int(SEG[k]) - 1, round(float(max(zw)), 1)))
    return out


POWER_HINDERNIS = range(2080, 2086)


# --- 19.12. (1.0.1): item boxes too close in a row; landing space behind FF/BF ramps
# (work/spielfunktionen/analyse_1912/itemboxen.md 4.2, rampen_tricks.md 2.2; pictures: work/release_1712/v101/boxen_rampen)
BOX_EINHEIT_S = 55.6     # 200 km/h in Riders units per second (1 unit/frame = 216 km/h)
BOX_SPUR, BOX_LENK = 4.0, 0.25


def itemboxen_dicht(r):
    """item box pairs on the same lane (course or the same shortcut / fork) less than 1 s apart at 200 km/h: after a
    box the rider is locked for 60 frames, a second box in that time vanishes without an item. Same lane = sideways
    offset <= 4 + 0.25 x distance (light steering). Only boxes one behind the other in driving direction (along > 3 and
    >= 2 x sideways offset); rows across the road never count, however close (user 19.12.).
    -> [(obj a, obj b, kp, seconds)]"""
    import math
    import export_seaside
    sc = r.get("scale", 7) or 7
    c = export_seaside.Corridor(r, sc)
    S, WL, WR, SEG = c._smooth()
    cum = np.concatenate([[0], np.cumsum(np.hypot(np.diff(S[:, 0]), np.diff(S[:, 2])))])
    T = np.gradient(S[:, [0, 2]], axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None] + 1e-9
    wege = [np.array(s_["pts"], float) for s_ in r.get("shortcuts", [])] + \
           [np.array(f_["pts"], float) / sc for f_ in r.get("forks", [])]
    hw = [float(s_.get("half_width", 16)) for s_ in r.get("shortcuts", [])] + [float(f_.get("half_width", 32)) for f_ in r.get("forks", [])]
    B, seen = [], set()
    for k, o in enumerate(r.get("objects", [])):
        if o.get("type") != 0x7DA:
            continue
        p = np.array(o["pos"], float)
        if tuple(np.round(p, 1)) in seen:
            continue
        seen.add(tuple(np.round(p, 1)))
        dd = np.hypot(S[:, 0] - p[0], S[:, 2] - p[2]) + np.where(np.abs(S[:, 1] - p[1]) < 25, 0, 1e9)
        i = int(np.argmin(dd))
        if dd[i] > 1e8:
            continue
        u = float((p[0] - S[i, 0]) * -T[i, 1] + (p[2] - S[i, 2]) * T[i, 0])
        e = dict(obj=k, s=float(cum[i]), u=u, y=p[1], kp=int(SEG[i]) - 1, spur=-1)
        if abs(u) > max(WL[i], WR[i]) + 2:
            for wi, Q in enumerate(wege):
                if len(Q) < 2:
                    continue
                cq = np.concatenate([[0], np.cumsum(np.hypot(np.diff(Q[:, 0]), np.diff(Q[:, 2])))])
                best = None
                for j in range(len(Q) - 1):
                    a, b = Q[j], Q[j + 1]
                    ab = b - a
                    l2 = ab[0] ** 2 + ab[2] ** 2 or 1.0
                    t = min(1, max(0, ((p[0] - a[0]) * ab[0] + (p[2] - a[2]) * ab[2]) / l2))
                    cc = a + ab * t
                    d_ = math.hypot(p[0] - cc[0], p[2] - cc[2])
                    if best is None or d_ < best[0]:
                        n_ = np.array([-ab[2], ab[0]]) / math.sqrt(l2)
                        best = (d_, cq[j] + t * math.sqrt(l2), float((p[0] - cc[0]) * n_[0] + (p[2] - cc[2]) * n_[1]))
                if best and best[0] <= hw[wi] + 5:
                    e.update(spur=wi, s=best[1], u=best[2])
                    break
        B.append(e)
    out, tot, loop = [], cum[-1], not r.get("abschnitte")
    for a in B:
        for b in B:
            if a is b or a["spur"] != b["spur"]:
                continue
            ds = b["s"] - a["s"]
            if loop and ds < 0 and a["spur"] == -1:
                ds += tot
            du = abs(b["u"] - a["u"])
            # only one behind the other in driving direction (user 19.12.: boxes side by side across the road, even
            # close together, are not reported): distance along >= 2 x sideways offset
            if 3.0 < ds < BOX_EINHEIT_S and ds >= 2 * du and abs(a["y"] - b["y"]) <= 10 and du <= BOX_SPUR + BOX_LENK * ds:
                out.append((a["obj"], b["obj"], a["kp"], ds / BOX_EINHEIT_S))
    return sorted(out, key=lambda x: x[3])


_KICKER = {}


def _kicker_zeile(typ, stufe):
    """row of the US kicker table (fwd1, fwdAcc1, fwd2, fwdAcc2, rise, gravity1, gravity2, frames)"""
    import struct
    if "rel" not in _KICKER:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import rel as R
        _KICKER["rel"] = R.Rel(os.path.join(ROOT, "extracted_us", "files", "_Main.rel"), base=0x80800000, bss_base=0x80A72A60)
    us = _KICKER["rel"]
    a = {"FF": 0x809C58E0, "BF": 0x809C5980, "BF_00": 0x809C5A20}[typ] + 32 * stufe
    f = lambda x: struct.unpack(">f", struct.pack(">I", us.u32(x)))[0]
    return [f(a + 4 * i) for i in range(7)] + [us.u32(a + 28)]


def _seg_tri(A, B, T):
    d = B - A
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    h = np.cross(d, e2)
    a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-9
    f = np.where(ok, 1.0 / np.where(ok, a, 1), 0)
    s_ = A - T[:, 0]
    u = f * (s_ * h).sum(1)
    q = np.cross(s_, e1)
    v = f * (q * d).sum(1)
    t = f * (e2 * q).sum(1)
    m = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t >= 0) & (t <= 1)
    return float(t[m].min()) if m.any() else None


def rampen_landung(ordner, r):
    """flight path of every FF / BF ramp for charge levels 0 (driving over) .. 4 (full), straight in the ramp's
    direction from its top edge (US kicker tables, model checked against measurements), against the built game
    collision (spielkollision.bin) and fixed obstacles (power 2080-2085, pit stop 0x82A): wall / ceiling / obstacle /
    deadly surface in the path, landing outside the boundary (begrenzung.json) or on another course part.
    -> [(ramp, kp, level, finding)]; [] without spielkollision / begrenzung (track not built yet)"""
    import math
    import export_seaside as es
    d = os.path.join(ST, ordner)
    if not all(os.path.exists(os.path.join(d, f)) for f in ("spielkollision.bin", "spielkollision.json", "begrenzung.json")):
        return []
    sc = r.get("scale", 7) or 7
    m = json.load(open(os.path.join(d, "spielkollision.json")))
    A = np.fromfile(os.path.join(d, "spielkollision.bin"), "<f4").reshape(-1, 3, 3).astype(float) / sc
    G, k0 = {}, 0
    for name, c in zip(m["gruppen"], m["anzahl"]):
        G[name] = A[k0:k0 + c]
        k0 += c
    bg = json.load(open(os.path.join(d, "begrenzung.json")))
    off = np.array([0, es.LIFT / sc, 0])
    L, Rr = np.array(bg["links"]) / sc - off, np.array(bg["rechts"]) / sc - off

    def innen(q):
        a, b, c, e = L[:-1], Rr[:-1], Rr[1:], L[1:]
        sd = lambda p1, p2: (p2[:, 0] - p1[:, 0]) * (q[2] - p1[:, 2]) - (p2[:, 2] - p1[:, 2]) * (q[0] - p1[:, 0])
        s1, s2, s3, s4 = sd(a, b), sd(b, c), sd(c, e), sd(e, a)
        mm = ((s1 >= 0) & (s2 >= 0) & (s3 >= 0) & (s4 >= 0)) | ((s1 <= 0) & (s2 <= 0) & (s3 <= 0) & (s4 <= 0))
        mm &= np.abs((a[:, 1] + b[:, 1]) / 2 - q[1]) < 20
        return sorted({bg["kp"][i] for i in np.nonzero(mm)[0]})
    corr = es.Corridor(r, sc)
    nk = len(r["points"])
    obj = [(k, np.array(o["pos"], float)) for k, o in enumerate(r.get("objects", []))
           if o.get("type") in set(range(2080, 2086)) | {0x82A}]
    out = []
    for i, rp in enumerate(r.get("ramps", [])):
        typ = es._rampen_typ(rp)
        if typ not in ("FF", "BF"):
            continue
        w, hh, Ln = es._rampen_mass(rp, typ)
        p = [v / sc for v in rp["p"]]
        hd = math.radians(rp.get("heading", 0.0))
        f = np.array([math.sin(hd), 0, math.cos(hd)])
        ng = float(rp.get("neigung", 0.0))
        lift = float(rp.get("lift", 0.4 if "neigung" not in rp else 0.15))
        K = np.array([p[0] + f[0] * Ln, p[1] + ng * Ln + hh + lift, p[2] + f[2] * Ln])
        kp = corr.nearest(tuple(K))[3]
        tab = "BF_00" if typ == "BF" and int(rp.get("untertyp", 0)) == 1 else typ
        for st in range(5):
            fw1, a1, fw2, a2, rise, g1, g2, _n = _kicker_zeile(tab, st)
            x = y = 0.0
            v, vy, ph = fw1, rise, 1
            Pp = [K.copy()]
            for _ in range(400):
                x += v
                y += vy
                if ph == 1:
                    v += a1
                    vy -= g1
                    if vy <= 0:
                        ph, v = 2, fw2
                else:
                    v += a2
                    vy -= g2
                Pp.append(K + f * x + np.array([0, y, 0]))
            Pp = np.array(Pp)
            lo, hi = Pp.min(0) - 8, Pp.max(0) + 8
            sel = {g: T[(T.max(1)[:, 0] >= lo[0]) & (T.min(1)[:, 0] <= hi[0]) & (T.max(1)[:, 2] >= lo[2]) & (T.min(1)[:, 2] <= hi[2])
                        & (T.max(1)[:, 1] >= lo[1] - 100) & (T.min(1)[:, 1] <= hi[1] + 10)] for g, T in G.items()}
            befund, land = None, None
            for t in range(1, len(Pp)):
                a, b = Pp[t - 1], Pp[t]
                up = np.array([0, 1.5, 0])
                hits = []
                for g, nm, dv in (("wand", "Wand in der Flugbahn", up), ("toedlich", "Todesfläche", 0), ("boden", "Boden", 0)):
                    if len(sel.get(g, ())) and (g != "boden" or t > 3):
                        tt = _seg_tri(a + dv, b + dv, sel[g])
                        if tt is not None:
                            hits.append((tt, nm))
                for k_, q in obj:
                    ab = b - a
                    l2 = ab[0] ** 2 + ab[2] ** 2 or 1
                    tt = min(1, max(0, ((q[0] - a[0]) * ab[0] + (q[2] - a[2]) * ab[2]) / l2))
                    cc = a + ab * tt
                    if math.hypot(cc[0] - q[0], cc[2] - q[2]) < 4 and -1 < cc[1] - q[1] < 6:
                        hits.append((tt, "Hindernis Obj %d in der Flugbahn" % k_))
                if hits:
                    tt, nm = min(hits)
                    if nm == "Boden":
                        if b[1] > a[1] and t < 70:
                            befund = "Decke in der Flugbahn"
                        else:
                            land = a + (b - a) * tt
                    else:
                        befund = nm
                    break
                if b[1] < K[1] - 120:
                    befund = "Landung im Aus (kein Boden)"
                    break
            if land is not None and befund is None:
                kps = innen(land)
                if not kps:
                    befund = "Landung außerhalb der Begrenzung"
                elif not [q for q in kps if 0 <= (q - kp) % nk <= 25 or (kp - q) % nk <= 3]:
                    befund = "Landung auf anderem Kursteil (Kp %s)" % ",".join(map(str, kps[:4]))
            if befund:
                out.append((str(rp.get("id", i)), kp, st, befund))
    return out


def tankstellen_boden(r, boden, tol=0.05):
    """pit stops (0x82A) must stand exactly on the topmost floor layer under them, like in the originals (median 0.00):
    19.12., DH Kp 163 / Mystic / Oasis - a second floor layer ~1 above the pit and riders were held in state 0 beside
    it ("Sie sitzt zu tief."). -> [(object, "+0.38" / "Boden 0.7 darüber" / "kein Boden")]"""
    g = _boden_gitter(boden)
    out = []
    for k, ob in enumerate(r.get("objects", [])):
        if ob.get("type") != 0x82A:
            continue
        x, y, z = (float(c) for c in ob["pos"])
        hs = [h for h in _lagen(boden, g, x, z, y) if y - 3 <= h <= y + 3]
        if not hs:
            out.append((k, "kein Boden"))
        elif max(hs) > y + tol:
            out.append((k, "Boden %.2f darüber" % (max(hs) - y)))
        elif y - max(hs) > tol:
            out.append((k, "%+.2f über dem Boden" % (y - max(hs))))
    return out


def power_nah_linie(r, sc, nah=17.0):
    """power obstacles (2080-2085) closer than 17 to the course line and inside the road (width - 10): non-power
    CPUs drive into them (Data Highway: the shortcut barrier rows Obj 31-36 / 43-48 stood on the main road, 19.12.).
    A hint only: the model differs per base stage (on some bases a sign or breakable crates)."""
    S, WL, WR, SEG, Nn = _kurs_glatt(r, sc)
    out = []
    for k, ob in enumerate(r.get("objects", [])):
        if ob.get("type") not in POWER_HINDERNIS:
            continue
        p = np.array(ob["pos"], float)
        dd = np.hypot(S[:, 0] - p[0], S[:, 2] - p[2]) + np.where(np.abs(S[:, 1] - p[1]) < 20, 0, 1e9)
        i = int(np.argmin(dd))
        if dd[i] >= 1e8:
            continue
        u = float(np.dot((p - S[i])[[0, 2]], Nn[i][[0, 2]]))
        if abs(u) < min((WL[i] if u > 0 else WR[i]) - 10.0, nah):
            out.append((k, int(SEG[i]) - 1, round(u, 1)))
    return out


def rampen_abstand(ordner):
    """front edge - floor (level.bin floor, as export_seaside.rampen_vorn measures it) per route ramp:
    before (route height + lift) and after (sunk front edge); > 0 = hovers"""
    import export_seaside
    src = os.path.join(ST, ordner)
    r = json.load(open(os.path.join(src, "route.json"), encoding="utf-8"))
    v = export_seaside.rampen_vorn(src, r)
    out = {"anzahl": len(v), "kicker": bool(r.get("ramp_kickers")), "schwebt_vorher": [], "schwebt_nachher": [],
           "ohne_boden": [], "fest": []}
    for i, (e, rp) in enumerate(zip(v, r.get("ramps", []))):
        name = rp.get("id", i)
        if rp.get("original"):
            continue
        if e["boden"] is None:
            out["ohne_boden"].append(name)
            continue
        if rp.get("hoehe_fest"):
            out["fest"].append(name)
        vor = e["alt"] - e["boden"]
        nach = (e["neu"] if e["neu"] is not None else e["alt"]) - e["boden"]
        if vor > 0:
            out["schwebt_vorher"].append((name, round(vor, 2)))
        if nach > 0:
            out["schwebt_nachher"].append((name, round(nach, 2)))
    return out


RING_WINKEL = 30.0      # warning: last rings point this far off the course direction at the landing


def ringketten(route, mit_auto=True):
    """dash ring chains (0x848, like export_seaside.fly_paths: gap > 75 = new chain) and, with mit_auto, the
    chains the exporter adds for fly ramps without one (flugringe_auto). Per chain: fall per ring (Riders units,
    negative = falls), angle between the direction of the last rings and the course direction at the course
    point nearest the last ring (deg), lateral distance of the last ring from the line."""
    import math
    import export_seaside as es
    sc = float(route.get("scale", 7))
    corr = es.Corridor(route, sc)
    objs = [o for o in route.get("objects", []) if o.get("type") == es.DASHRING]
    # 17.12.: the exporter no longer adds automatic ring chains (flugringe_auto removed), mit_auto has no effect
    ketten, cur = [], []
    for o in objs:
        q = o["pos"]
        if cur and (math.dist(cur[-1]["pos"], q) > 75.0 or bool(cur[-1].get("auto_flug")) != bool(o.get("auto_flug"))):
            ketten.append(cur)
            cur = []
        cur.append(o)
    if cur:
        ketten.append(cur)
    P = np.array(corr.p, float)
    out = []
    for k in ketten:
        if len(k) < 2:
            continue
        Q = np.array([o["pos"] for o in k], float)
        fall = [round(float(v), 1) for v in np.diff(Q[:, 1])]
        d = Q[-1] - Q[-2]
        d = d[[0, 2]] / (np.linalg.norm(d[[0, 2]]) or 1.0)
        j = int(np.argmin(((P[:, [0, 2]] - Q[-1][[0, 2]]) ** 2).sum(1)))
        t = (P[min(len(P) - 1, j + 1)] - P[max(0, j - 1)])[[0, 2]]
        t = t / (np.linalg.norm(t) or 1.0)
        w = math.degrees(math.acos(max(-1.0, min(1.0, float(d @ t)))))
        out.append({"ringe": len(k), "auto": bool(k[0].get("auto_flug")), "fall": fall, "winkel": round(w, 1),
                    "seitlich": round(float(np.linalg.norm((Q[-1] - P[j])[[0, 2]])), 1), "kurspunkt": j,
                    "start": [round(float(v), 1) for v in Q[0]]})
    return out


def _flug_ordner():
    """(folder, route, collision) of every track folder with a route and spielkollision.bin"""
    import flugkorrektur as fk
    for d in sorted(os.listdir(ST)):
        rp = os.path.join(ST, d, "route.json")
        if not os.path.exists(rp) or not os.path.exists(os.path.join(ST, d, "spielkollision.bin")):
            continue
        try:
            r = json.load(open(rp, encoding="utf-8"))
        except ValueError:
            continue
        if not r.get("points") or len(r["points"]) < 3:
            continue
        yield d, r, fk.kollision_aus_ordner(os.path.join(ST, d), float(r.get("scale", 7)))


def ringe_regeln():
    """--ringe (A3, 15.12.): every chain against the original rules (tools/flugkorrektur.py), as it is in
    route.json and as the export corrects it"""
    import flugkorrektur as fk
    for d, r, K in _flug_ordner():
        if not any(o.get("type") == fk.DASHRING for o in r.get("objects", ())):
            continue
        _o, _l, pr = fk.ringe_korrigieren(r, K)
        for e in pr:
            v, n = e["vorher"], e["nachher"]
            print("%-28s Kette %d (%s): route %s | Export %s | Ring 1 %s, Ausgang %.0f°, Wand %s" % (
                d, e["kette"], e["start"] or "ohne Rampe", ", ".join(v["fehler"]) or "ok",
                ", ".join(n["fehler"]) or "ok", n["ring1"], n["ausgang"], n["wand"] or "-"))


def rampenlandung():
    """--rampenlandung (A5, 15.12.): per jump ramp wall hit (levels) and landing angle, now and after the turn the
    write-back (tools/flugkorrektur_zurueck.py) would make"""
    import flugkorrektur as fk
    for d, r, K in _flug_ordner():
        if not r.get("ramps"):
            continue
        kurs = fk.Kurs(r)
        sc = float(r.get("scale", 7))
        aend, offen = fk.rampen_drehen(r, K)
        da = {e["index"]: e for e in aend}
        do = {e["index"]: e for e in offen}
        for i, x in enumerate(r["ramps"]):
            b = fk.rampe_bewerten(K, kurs, x, sc)
            if b is None or fk.rampen_typ(x) in ("FLY", "OPT"):
                continue
            n = fk._rampe_note(b)
            txt = "ok" if i not in da and i not in do else (
                "drehen %s° -> %s°: Wand %d, Winkel %s°" % (da[i]["alt"], da[i]["neu"], da[i]["nachher"]["wand"],
                                                          da[i]["nachher"]["winkel"]) if i in da else "NICHT lösbar")
            print("%-28s Rampe %-8s Wand %d von %d Stufen, Winkel max %.0f° | %s" % (d, x.get("id"), n[0], len(b), n[1], txt))


def ringe_liste():
    """--ringe-alt: every track folder in strecken/ with dash rings or fly ramps (old check before A3)"""
    for d in sorted(os.listdir(ST)):
        rp = os.path.join(ST, d, "route.json")
        if not os.path.exists(rp):
            continue
        try:
            r = json.load(open(rp, encoding="utf-8"))
        except ValueError:
            continue
        if not r.get("points") or len(r["points"]) < 3:
            continue
        if not any(o.get("type") == 0x848 for o in r.get("objects", ())) and \
                not any(x.get("fly") or x.get("type") == "FLY" for x in r.get("ramps", ())):
            continue
        try:
            K = ringketten(r)
        except Exception as e:                     # noqa: BLE001
            print("%-28s Fehler: %s" % (d, e))
            continue
        if not K:
            print("%-28s Fly-Rampe(n) ohne Kette" % d)
        for k in K:
            warn = "  WARNUNG Ausgang %.0f° zur Kursrichtung" % k["winkel"] if k["winkel"] > RING_WINKEL else ""
            steigt = "  steigt" if any(f > 0.5 for f in k["fall"][2:]) else ""
            print("%-28s %s %2d Ringe ab %s, Ende Kurspunkt %d (%.0f seitlich), Fall je Ring %s, Winkel %.0f°%s%s" % (
                d, "auto" if k["auto"] else "    ", k["ringe"], k["start"], k["kurspunkt"], k["seitlich"], k["fall"],
                k["winkel"], warn, steigt))


def rampen_liste():
    """--rampen: every track folder in strecken/ with route.ramps: hovering front edges before / after"""
    for d in sorted(os.listdir(ST)):
        rp = os.path.join(ST, d, "route.json")
        if not os.path.exists(rp):
            continue
        try:
            r = json.load(open(rp, encoding="utf-8"))
        except ValueError:
            continue
        if not r.get("ramps"):
            continue
        try:
            a = rampen_abstand(d)
        except Exception as e:  # noqa: BLE001 - list keeps going
            print("%-28s Fehler: %s" % (d, e))
            continue
        mx = lambda L: max((x for _n, x in L), default=0.0)
        print("%-28s %3d Rampen%s  schwebt vorher %2d (max +%.2f)  nachher %2d%s%s" % (
            d, a["anzahl"], "" if a["kicker"] else " (ohne ramp_kickers: nicht im Spiel)",
            len(a["schwebt_vorher"]), mx(a["schwebt_vorher"]), len(a["schwebt_nachher"]),
            "  ohne Boden: %s" % a["ohne_boden"] if a["ohne_boden"] else "",
            "  hoehe_fest: %s" % a["fest"] if a["fest"] else ""))


POWER = range(0x820, 0x826)


def fass_slots(archiv):
    """Power objects of a BUILT stage archive: the layout field +8 is the slot = index over all power
    groups 0x820-0x825 in archive order (TE decomp text.s 0x3F4D8 ff.). A barrel 0x822 reads the motion
    of its slot when it breaks (0xD3378) - only 0x822/0x823 groups have one, anything else freezes the GC
    (14.12.). -> (fehler {text: (count, where)}, hinweise [text]). Other types on a slot of another group
    type are normal (Digital Dimension: 63 x 0x824 on the 0x825 slot), slots past the end are listed."""
    import struct
    import paths
    groups, _c = paths.load_stage(archiv)
    pg = [g["id"] for g in groups if g["id"] in POWER]
    lay = next((g for g in groups if g["id"] == 0x131), None)
    if lay is None or not lay["files"]:
        return {}, []
    b = lay["files"][0]
    n = struct.unpack_from(">H", b, 2)[0]
    ohne, aussen = {}, {}
    for i in range(n):
        t = struct.unpack_from(">H", b, 8 + 48 * i)[0]
        if t not in POWER:
            continue
        v = struct.unpack_from(">I", b, 8 + 48 * i + 8)[0]
        if v >= len(pg):
            aussen[(t, v)] = aussen.get((t, v), 0) + 1
        elif t == 0x822 and pg[v] not in (0x822, 0x823):
            ohne[(t, v, pg[v])] = ohne.get((t, v, pg[v]), 0) + 1
    F = {}
    if ohne:
        F["Fass-Slot ohne Bewegung (Absturz beim Zerstören)"] = (
            sum(ohne.values()), ", ".join("%#x v%d -> Gruppe %#x: %d" % (k + (c,)) for k, c in ohne.items()))
    if any(t == 0x822 for t, _v in aussen):
        F["Fass-Slot fehlt (Absturz beim Zerstören)"] = (
            sum(c for (t, _v), c in aussen.items() if t == 0x822),
            ", ".join("%#x v%d: %d" % (t, v, c) for (t, v), c in aussen.items() if t == 0x822))
    hinweise = ["%#x v%d: Slot fehlt (%d Objekte, Power-Gruppen %s)" % (t, v, c, [hex(x) for x in pg])
                for (t, v), c in aussen.items() if t != 0x822]
    return F, hinweise


ARCHIV_DIR = os.path.join(ROOT, "work", "us", "stages")      # --archive <dir>: check other built archives


def archiv_von(platz):
    """built stage archive of a slot "r-v" (variant 3/4/5 -> rX/rY/rZ), or None"""
    if not platz:
        return None
    d = sys.argv[sys.argv.index("--archive") + 1] if "--archive" in sys.argv else ARCHIV_DIR
    r, v = platz.split("-")
    p = os.path.join(d, r + {"3": "X", "4": "Y", "5": "Z"}.get(v, ""))
    return p if os.path.exists(p) else None


def main():
    if "--rampenlandung" in sys.argv:
        rampenlandung()
        return
    if "--ringe-alt" in sys.argv:
        ringe_liste()
        return
    if "--ringe" in sys.argv:
        ringe_regeln()
        return
    if "--ringe" in sys.argv:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        ringe_liste()
        return
    if "--rampen" in sys.argv:
        rampen_liste()
        return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    jpfad = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if jpfad in args:
        args.remove(jpfad)
    if "--archive" in sys.argv:
        args = [a for a in args if a != sys.argv[sys.argv.index("--archive") + 1]]
    liste = []
    if args:
        liste = [(a, None, None) for a in args]
    else:
        zp = json.load(open(os.path.join(ST, "zielplaetze.json"), encoding="utf-8"))["plaetze"]
        liste = [(v["strecke"], v.get("name"), k) for k, v in sorted(zp.items())]
    alle = []
    for ordner, name, platz in liste:
        if not VORAB and not os.path.exists(os.path.join(ST, ordner, "spielkollision.bin")):
            print("%-6s %-24s (keine spielkollision.bin – erst bauen)" % (platz or "", ordner))
            continue
        b = pruefen(ordner, name)
        b["platz"] = platz
        arc = archiv_von(platz)
        if arc:
            ff, hw = fass_slots(arc)
            b["fehler"].update(ff)
            if hw:
                b["hinweise"] = hw
        alle.append(b)
        print("%-6s %-22s %d Punkte%s" % (platz or "", b["name"], b["punkte"], "  ok" if not b["fehler"] else ""))
        for t, (anz, wo) in b["fehler"].items():
            print("         %-34s %3d  %s" % (t, anz, wo[:110]))
        for t in b.get("hinweise", ()):
            print("         Hinweis: %s" % t)
    if jpfad:
        json.dump(alle, open(jpfad, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
