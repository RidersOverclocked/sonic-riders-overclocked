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
    return bef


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
