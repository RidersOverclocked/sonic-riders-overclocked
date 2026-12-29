"""Abkürzungs-Schilder (Objekt 2050 = 0x802) aus den Abkürzungen einer Strecke setzen (24.12.2026, Nutzer: Variante B).

Richtwert aus den 8 Originalstrecken (work/release_1712/v101/schilder_2412/bericht.md):
  * Variante = Farbe im Spiel: 0 = SPEED (blau), 1 = POWER (rot), 2 = FLY (gelb)
  * schwebend, Modellmitte = Boden + 10 (Originale 7-16)
  * 0-25 vor der Einfahrt (Median 9), direkt über dem eigenen Weg (an einer Gabelung jedes über seinem Weg)
  * yaw = Fahrtrichtung der Kurslinie (kein Original ist um 180° gedreht)

Quellen:
  * Strecken mit shortcuts[] (Set 1, Baukasten): jede Abkürzung vom Typ speed/power/fly, Einfahrt = pts[0].
  * ohne shortcuts[] (Importe Set 2): rails[] (Speed, Anfang in Fahrtrichtung), ramps[] vom Typ FLY (Fly),
    erste Gruppe Power-Objekte 2080-2085 (Power, wie bisher nur ein Schild).

Kennzeichnung: jedes gesetzte Schild bekommt "auto_schild": "<abkürzung>" und "auto_pos" (gesetzte Lage).
Ein neuer Lauf ersetzt nur Schilder mit dieser Marke. Hat der Nutzer ein Auto-Schild im Editor verschoben
(pos != auto_pos), bleibt es stehen, und für seine Abkürzung entsteht kein neues. Schilder ohne Marke
(von Hand oder von den alten Bauskripten) bleiben, außer mit --alte-ersetzen.

Aufruf:
  python tools/schilder_setzen.py <ordner|platz|alle> [--schreiben] [--alte-ersetzen] [--json DATEI] [--aus-boost]
    <ordner>          Ordnername unter strecken/ (z. B. sunset_neu_bau)
    <platz>           Platz aus strecken/zielplaetze.json (z. B. 1-3)
    alle              alle Plätze aus zielplaetze.json (Originale werden nie angefasst)
    ohne --schreiben  Trockenlauf: zeigt nur, was passieren würde
    --schreiben       sichert route.json nach work/bau_sicherung/schilder_<zeit>/<ordner>/ und schreibt sie
    --alte-ersetzen   auch Schilder ohne Marke entfernen (einmalig für die alten, falsch gesetzten)
    --json DATEI      Bericht als JSON (je Strecke: entfernt, gesetzt, behalten, warnungen)
    --aus-boost       BOOST ruft auf: Port-8766-Sperre überspringen (BOOST lädt die Strecke danach neu)
Rückgabe: 0 = ok, 1 = Fehler, 2 = gesperrt (BOOST läuft, ohne --aus-boost).
Strecken ohne Schilder: route.json "schilder_aus": true (OHNE unten ist seit 25.12. leer: Schilder auf jeder Strecke).
Braucht spielkollision.bin der Strecke (Boden unter dem Schild), also einmal exportiert.
"""
import datetime
import json
import math
import os
import shutil
import socket
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import streckenpruefung as sp  # noqa: E402

ST = os.path.join(ROOT, "strecken")
SIGN = 2050
POWER_T = {2080, 2081, 2082, 2083, 2084, 2085}
SCHILD_VARIANTE = {"speed": 0, "power": 1, "fly": 2}
OHNE = set()                       # 25.12. Nutzer: „Ich will eigentlich auf jeder Strecke die Schilder stehen haben.“ (vorher Hyrule)

VOR = 9.0            # Schild so weit vor der Einfahrt (Kurslinie, längs)
HOEHE = 10.0         # Modellmitte über dem Boden
H_MIN, H_MAX = 7.0, 16.0
UEBER_EINFAHRT = 5.0  # mindestens so hoch über der Einfahrt (Schienen beginnen oft über dem Boden)
TRENN = 6.0          # Abkürzung gilt als getrennt, wenn sie so weit seitlich von ihrem Anfang abweicht
TRENN_BIS = 60.0     # nur so weit die Bahn entlang suchen
ABSTAND = 8.0        # Mindestabstand zwischen zwei Schildern (Modell 7,5 breit)
DECKE = 6.0          # über der Modellmitte frei
MODELL_UNTEN = 1.7


def heading(v):
    return math.degrees(math.atan2(v[0], v[2]))


class Linie:
    """geschlossene Kurslinie in Spieleinheiten"""

    def __init__(self, P):
        Q = np.vstack([P, P[:1]])
        self.P, self.A, self.B = P, Q[:-1], Q[1:]
        self.seg = self.B - self.A
        self.L = np.linalg.norm(self.seg, axis=1)
        self.cum = np.concatenate([[0], np.cumsum(self.L)])
        self.total = float(self.cum[-1])

    def proj(self, p):
        p = np.asarray(p, float)
        t = np.clip(((p - self.A) * self.seg).sum(1) / np.maximum(self.L ** 2, 1e-9), 0, 1)
        q = self.A + self.seg * t[:, None]
        dd = q - p
        dist = np.sqrt(dd[:, 0] ** 2 + dd[:, 2] ** 2 + 4 * dd[:, 1] ** 2)   # Höhe doppelt (Stockwerke)
        i = int(np.argmin(dist))
        return float(self.cum[i] + t[i] * self.L[i])

    def rahmen(self, d):
        """Punkt, Fahrtrichtung (waagerecht), Seitenvektor an Länge d"""
        d %= self.total
        i = int(np.searchsorted(self.cum, d, "right") - 1)
        i = min(max(i, 0), len(self.L) - 1)
        t = (d - self.cum[i]) / max(self.L[i], 1e-9)
        f = self.seg[i] / max(self.L[i], 1e-9)
        fh = np.array([f[0], 0.0, f[2]])
        fh /= max(np.linalg.norm(fh), 1e-9)
        return self.A[i] + self.seg[i] * t, fh, np.array([-fh[2], 0.0, fh[0]])

    def quer(self, p):
        d = self.proj(p)
        q, f, s = self.rahmen(d)
        return d, float(((np.asarray(p, float) - q) * s).sum())

    def dd(self, a, b):
        x = (b - a) % self.total
        return x - self.total if x > self.total / 2 else x


def _einheit_schiene(R, lin, sc):
    """rails[] stehen in Level-Einheiten (selten schon in Spieleinheiten)"""
    if sc != 1 and np.min(np.linalg.norm(lin.P - R[0] / sc, axis=1)) < np.min(np.linalg.norm(lin.P - R[0], axis=1)):
        return R / sc
    return R


def _gruppen(pts, r):
    out, frei = [], list(range(len(pts)))
    while frei:
        g, st = [frei.pop(0)], None
        st = list(g)
        while st:
            j = st.pop()
            for k in list(frei):
                if np.linalg.norm(pts[k] - pts[j]) < r:
                    frei.remove(k)
                    g.append(k)
                    st.append(k)
        out.append(g)
    return out


def einfahrten(r, lin, sc):
    """Liste {id, typ, p (Einfahrt), bahn (Punkte des eigenen Wegs ab Einfahrt) }"""
    E = []
    sh = [s for s in r.get("shortcuts", []) if s.get("type") in SCHILD_VARIANTE and s.get("pts")]
    if sh:
        for n, s in enumerate(r["shortcuts"]):
            if s.get("type") in SCHILD_VARIANTE and s.get("pts"):
                Q = np.array(s["pts"], float)
                E.append({"id": "%s#%d" % (s["type"], n), "typ": s["type"], "p": Q[0], "bahn": Q})
        return E
    for n, rl in enumerate(r.get("rails", [])):
        R = np.array(rl.get("points", []), float)
        if len(R) < 2:
            continue
        R = _einheit_schiene(R, lin, sc)
        if lin.dd(lin.proj(R[0]), lin.proj(R[-1])) < 0:
            R = R[::-1]
        v = R[min(2, len(R) - 1)] - R[0]
        E.append({"id": "schiene#%d" % n, "typ": "speed", "p": R[0], "bahn": R, "richtung": v})
    for n, rp in enumerate(r.get("ramps", [])):
        if rp.get("type") != "FLY" or not rp.get("p"):
            continue
        p = np.array(rp["p"], float) / sc
        h = math.radians(rp.get("heading", 0))
        fw = np.array([math.sin(h), 0, math.cos(h)])
        E.append({"id": "fly:%s" % rp.get("id", n), "typ": "fly", "p": p, "bahn": np.array([p, p + fw * 15]), "richtung": fw})
    obs = r.get("objects", [])
    P = [np.array(o["pos"], float) for o in obs if o.get("type") in POWER_T]
    gr = [g for g in _gruppen(P, 45.0) if len(g) >= 3]
    if gr:
        # nur die erste Power-Gruppe nach dem Start (so war es in set2_extras gewollt)
        def erste(g):
            return min(lin.proj(P[k]) for k in g)
        g = min(gr, key=erste)
        k0 = min(g, key=lambda k: lin.proj(P[k]))
        d0 = lin.proj(P[k0])
        E.append({"id": "power@%d" % (int(d0) // 10 * 10), "typ": "power", "p": P[k0], "bahn": np.array([P[k0]])})
    return E


def _trenn_quer(e, lin):
    """seitliche Lage des eigenen Wegs, wo er sich von der Kurslinie trennt"""
    Q = e["bahn"]
    _d0, q0 = lin.quer(Q[0])
    s = 0.0
    for j in range(1, len(Q)):
        s += float(np.linalg.norm(Q[j] - Q[j - 1]))
        if s > TRENN_BIS:
            break
        _d, q = lin.quer(Q[j])
        if abs(q - q0) >= TRENN:
            return q0 + math.copysign(TRENN, q - q0)
    return q0


def plane(ordner, r, kol=None):
    sc = r.get("scale", 1) or 1
    P = np.array([p["p"] if isinstance(p, dict) else p for p in r["points"]], float) / sc
    lin = Linie(P)
    K = kol or sp.Kol(ordner, sc)
    S = []
    for e in einfahrten(r, lin, sc):
        d0, _q0 = lin.quer(e["p"])
        rv = e.get("richtung")
        if rv is not None and math.hypot(rv[0], rv[2]) > 1e-6:
            # Schiene / Fly-Rampe (Importe): vor der Einfahrt in ihrer eigenen Richtung, Blick in diese Richtung
            f = np.array([rv[0], 0.0, rv[2]]) / math.hypot(rv[0], rv[2])
            xz = e["p"] - f * VOR
            d, quer = lin.quer(xz)
            q = lin.rahmen(d)[0]
        else:
            quer = _trenn_quer(e, lin)
            d = d0 - VOR
            q, f, s = lin.rahmen(d)
            xz = q + s * quer
        warn = []
        ref = max(float(q[1]), float(e["p"][1]))
        b = K.boden_unter([xz[0], ref, xz[2]], 6.0, 60.0)
        if b is None:
            b = float(e["p"][1])
            warn.append("kein Boden unter dem Schild (Höhe aus der Einfahrt)")
        y = min(max(b + HOEHE, float(e["p"][1]) + UEBER_EINFAHRT), b + H_MAX)
        decke = K.boden_ueber([xz[0], b + 0.5, xz[2]], HOEHE + DECKE)
        if decke is not None:
            y_d = b + 0.5 + decke - DECKE
            if y_d < y:
                y = max(y_d, b + H_MIN)
                if y_d < b + H_MIN:
                    warn.append("Decke tief über dem Schild")
        S.append({"id": e["id"], "typ": e["typ"], "variant": SCHILD_VARIANTE[e["typ"]],
                  "pos": [float(xz[0]), float(y), float(xz[2])], "yaw": round(heading(f), 1),
                  "d": d, "quer": quer, "boden": b, "einfahrt": e["p"].tolist(), "warn": warn})
    # Mindestabstand: seitlich auseinander schieben (jedes bleibt auf seiner Seite)
    for _ in range(4):
        for i in range(len(S)):
            for j in range(i + 1, len(S)):
                a, c = np.array(S[i]["pos"]), np.array(S[j]["pos"])
                v = c - a
                if math.hypot(v[0], v[2]) >= ABSTAND or abs(v[1]) > 6:
                    continue
                _q, _f, s = lin.rahmen(S[i]["d"])
                seite = float((v * s).sum())
                if abs(seite) < 1e-3:
                    seite = 1.0 if S[j]["quer"] >= S[i]["quer"] else -1.0
                fehl = (ABSTAND - math.hypot(v[0], v[2])) / 2 + 0.1
                for k, sg in ((i, -1), (j, 1)):
                    p = np.array(S[k]["pos"]) + s * math.copysign(fehl, seite) * sg
                    S[k]["pos"] = p.tolist()
                    S[k]["quer"] += math.copysign(fehl, seite) * sg
    # Sichtlinie aus 40 vor dem Schild (3 über der Kurslinie)
    for x in S:
        p = np.array(x["pos"])
        a = lin.rahmen(x["d"] - 40)[0] + [0, 3.0, 0]
        v = p - a
        L = float(np.linalg.norm(v))
        t = K.ray("a", K.alle, a, v / L, L)
        if len(t[(t > 0.5) & (t < L - 4.0)]):
            x["warn"].append("Sicht aus 40 davor verdeckt")
        h = x["pos"][1] - x["boden"]
        x["h_boden"] = h
        for k in ("pos",):
            x[k] = [round(c, 3) for c in x[k]]
    return S


def _gleich(a, b, tol=0.5):
    return a is not None and b is not None and all(abs(float(x) - float(y)) <= tol for x, y in zip(a, b))


def anwenden(r, plan, alte_ersetzen):
    """neue objects-Liste; Nicht-Schilder bleiben in ihrer Reihenfolge, neue Schilder ans Ende"""
    obs = r.get("objects", [])
    behalten_ids, entfernt, behalten = set(), [], []
    neu = []
    for o in obs:
        if o.get("type") != SIGN:
            neu.append(o)
            continue
        if o.get("auto_schild"):
            if not _gleich(o.get("pos"), o.get("auto_pos")):
                behalten.append(o)              # vom Nutzer verschoben
                behalten_ids.add(o["auto_schild"])
                neu.append(o)
            else:
                entfernt.append(o)
        elif alte_ersetzen:
            entfernt.append(o)
        else:
            behalten.append(o)
            neu.append(o)
    gesetzt = []
    for x in plan:
        if x["id"] in behalten_ids:
            continue
        o = {"type": SIGN, "pos": x["pos"], "yaw": x["yaw"], "variant": x["variant"],
             "auto_schild": x["id"], "auto_pos": list(x["pos"])}
        neu.append(o)
        gesetzt.append(o)
    return neu, entfernt, gesetzt, behalten


def _schreiben(ordner, pfad, r, neu, stempel):
    """route.json sichern (work/bau_sicherung/schilder_<zeit>/<ordner>/) und atomar schreiben"""
    sich = os.path.join(ROOT, "work", "bau_sicherung", "schilder_" + stempel, os.path.basename(os.path.normpath(ordner)))
    os.makedirs(sich, exist_ok=True)
    shutil.copy2(pfad, os.path.join(sich, "route.json"))
    r["objects"] = neu
    tmp = pfad + ".schilder_tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(r, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, pfad)
    return sich


def nach_bau(ordner):
    """24.12. (Nutzer „ja“): am Ende der Bauskripte (build_data/moonlit/mystic/oasis/storm/sunset_neu/toxic,
    build_set2/set3) statt ihrer eigenen Schildblöcke - wie der Knopf in BOOST, ohne --alte-ersetzen.
    ordner: Name unter strecken/ oder absoluter Pfad (build_set2/3 --ziel). Kein Port-8766-Riegel: das
    Bauskript schreibt route.json selbst schon. Boden: spielkollision.bin des letzten Exports; gibt es noch
    keinen Export, die Kollisionslage von level.bin (wie streckenpruefung --vorab)."""
    name = os.path.basename(os.path.normpath(ordner))
    pfad = os.path.join(ST, ordner, "route.json")
    if name.startswith("original_") or not os.path.exists(pfad):
        print("Schilder:", name, ": übersprungen (Original oder keine route.json)")
        return 0
    r = json.load(open(pfad, encoding="utf-8"))
    if name in OHNE or r.get("schilder_aus"):
        print("Schilder:", name, ": ohne Schilder (gewollt), übersprungen")
        return 0
    kol = None
    if not os.path.exists(os.path.join(ST, ordner, "spielkollision.bin")):
        if not os.path.exists(os.path.join(ST, ordner, "level.bin")):
            print("Schilder:", name, ": weder Export noch level.bin, übersprungen")
            return 1
        alt, sp.VORAB = sp.VORAB, True
        try:
            kol = sp.Kol(ordner, r.get("scale", 1) or 1)
        finally:
            sp.VORAB = alt
        print("Schilder:", name, ": noch kein Export - Boden aus level.bin; nach dem ersten Export in BOOST "
              "„Schilder setzen“ drücken, dann sitzen sie auf dem echten Boden")
    plan = plane(ordner, r, kol)
    neu, entfernt, gesetzt, behalten = anwenden(r, plan, False)
    if [o for o in r.get("objects", [])] == neu:
        print("Schilder:", name, ": unverändert (%d)" % sum(1 for o in neu if o.get("type") == SIGN))
        return 0
    sich = _schreiben(ordner, pfad, r, neu, datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    print("Schilder:", name, ": %d entfernt, %d gesetzt, %d behalten; Sicherung %s"
          % (len(entfernt), len(gesetzt), len(behalten), sich))
    for x in plan:
        if x["warn"]:
            print("   %-12s %s" % (x["id"], "; ".join(x["warn"])))
    return 0


def boost_laeuft():
    s = socket.socket()
    s.settimeout(0.3)
    try:
        return s.connect_ex(("127.0.0.1", 8766)) == 0
    finally:
        s.close()


def ordner_liste(arg):
    z = json.load(open(os.path.join(ST, "zielplaetze.json"), encoding="utf-8"))["plaetze"]
    if arg == "alle":
        return [v["strecke"] for k, v in sorted(z.items(), key=lambda kv: (kv[0][2:], kv[0][0]))]
    if arg in z:
        return [z[arg]["strecke"]]
    return [arg]


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    ziel, schreiben = argv[0], "--schreiben" in argv
    alte = "--alte-ersetzen" in argv
    jpfad = argv[argv.index("--json") + 1] if "--json" in argv else None
    if schreiben and "--aus-boost" not in argv and boost_laeuft():
        print("BOOST läuft (Port 8766): erst BOOST schließen oder den Knopf in BOOST nutzen. Nichts geschrieben.")
        return 2
    stempel = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    bericht = {}
    for ordner in ordner_liste(ziel):
        pfad = os.path.join(ST, ordner, "route.json")
        if ordner.startswith("original_"):
            print(ordner, ": Originalstrecke, wird nicht angefasst")
            continue
        if not os.path.exists(pfad):
            print(ordner, ": keine route.json")
            return 1
        r = json.load(open(pfad, encoding="utf-8"))
        if ordner in OHNE or r.get("schilder_aus"):
            print(ordner, ": ohne Schilder (gewollt), übersprungen")
            continue
        plan = plane(ordner, r)
        neu, entfernt, gesetzt, behalten = anwenden(r, plan, alte)
        print("==", ordner, ": %d entfernt, %d gesetzt, %d behalten" % (len(entfernt), len(gesetzt), len(behalten)))
        for x in plan:
            print("   %-12s %-5s var %d  h %.1f  quer %+.1f  yaw %6.1f  %s" % (
                x["id"], x["typ"], x["variant"], x["h_boden"], x["quer"], x["yaw"], "; ".join(x["warn"])))
        bericht[ordner] = {"entfernt": entfernt, "gesetzt": gesetzt, "behalten": behalten,
                           "plan": [{k: v for k, v in x.items()} for x in plan]}
        if schreiben:
            sich = _schreiben(ordner, pfad, r, neu, stempel)
            print("   geschrieben, Sicherung:", sich)
    if jpfad:
        json.dump(bericht, open(jpfad, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
    if not schreiben:
        print("(Trockenlauf, nichts geschrieben)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
