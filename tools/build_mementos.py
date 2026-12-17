"""BOOST: Mementos (Persona 5 Royal, PC) als eigene Strecke - Platz 7-5 (Nutzer 12.12.2026).

    python tools/build_mementos.py [rot gruen lila]     # Optik/Kollision je Thema in die Bibliothek
    python tools/build_mementos.py --strecke            # Strecke strecken/mementos (rote Runde) bauen + Spuren
    python tools/build_mementos.py --spuren             # nur die Hüllen je Runde + route.json "rundenwechsel"
    python tools/build_mementos.py --bibliothek         # Bibliothek (3 Farben + Schatten) aus strecken/_p5r/roh
    python tools/build_mementos.py [mementos] --ziel <ordner> [--eingaben <ordner>]   # Bauanleitung (bauweg)

Die Gänge von Mementos sind Kacheln auf einem Raster von 3200 (cm). Jede Kachel hat Öffnungen an den
Seiten N (z-), S (z+), W (x-), O (x+), 1200 breit, Boden auf Höhe 0 oder 300 (gemessen 12.12.2026):

    Gerade 203/204/206/209    N0 S0          Rampe 210     N0 S300
    Kurve 220                 N0 W300        Kurve 221     N300 W0
    (T-Stücke 230-232, Kreuzungen 240/241, Halle 205, Ruheraum 160 - noch nicht im Kurs)

KURS legt die Zellen in Fahrtrichtung fest; Drehung und Höhe jeder Kachel sucht das Skript so, dass
die Öffnungen und Höhen der Nachbarn passen (sonst bricht es ab). Daraus entstehen:
- strecken/_p5r/mementos_kurs_<thema> (Optik, Punktfarben = Thema-Farbe; P5R färbt erst im Licht)
- strecken/_p5r/mementos_kurs_<thema>_kollision (Knoten atari*)
- work/mementos/kurs_linie.json + kurs.json (Mittellinie durch die Öffnungen, Höhen)
Die Strecke selbst baut build_set3.bauen() (unverändert benutzt): Profil, Breiten, Objekte, route.json.

Spieldaten bleiben lokal (strecken/_p5r mit roh/, strecken/mementos); veröffentlicht wird nur
dieses Rezept.
"""
import json
import math
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import p5r  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIBP = os.environ.get("P5R_LIB") or os.path.join(ROOT, "strecken", "_p5r")   # P5R_LIB: Testbibliothek (13.12.)
# P5R-Dateien kommen aus der Bibliothek (tools/p5r.py einlesen <Spielordner>, 45 Dateien mit SHA-1), nicht mehr aus
# work/mementos/raw (13.12., Bauanleitung)
ROH = os.path.join(LIBP, "roh")
RAW = os.path.join(ROH, "MODEL", "FIELD_TEX")
ZIEL = os.path.join(ROOT, "strecken", "mementos")      # Streckenordner; bauen(ziel_ordner=...) setzt ihn um
RASTER = 3200.0
HALB_GANG = 600.0                 # halbe Öffnungsbreite (cm)
# Nutzer 12.12. „Maßstab zu hoch, in Mementos hat man ein größeres Auto“: Gang 1200 cm = 60 Riders (vorher 84);
# Richtwert (Auto ~2,2 m breit im 12-m-Gang), im Spiel prüfen
CM_JE_RIDERS = float(os.environ.get("MEMENTOS_CM", "20.0"))
ZIEL_DREIECKE = int(os.environ.get("MEMENTOS_ZIEL", "40000")) or None

KACHELN = {
    "206": {"N": 0, "S": 0}, "209": {"N": 0, "S": 0},
    "210": {"N": 0, "S": 300},
    "220": {"N": 0, "W": 300}, "221": {"N": 300, "W": 0},
    # T-Stücke und Kreuzungen (gemessen 12.12.: 241 = Kreuzung mit Senke, N/S fallen von 300 zur Mitte auf 0)
    "230": {"N": 0, "W": 300, "O": 0}, "231": {"N": 0, "W": 0, "O": 300}, "232": {"N": 300, "W": 0, "O": 0},
    "240": {"N": 0, "S": 300, "W": 300, "O": 0}, "241": {"N": 300, "S": 300, "W": 0, "O": 0},
    # Stichgang: 206 mit seiner Abschlusswand am S-Ende (schließt unbenutzte Abzweige ab)
    "sack": {"N": 0},
}
DATEI = {"sack": "206"}
GERADE = ("206", "209", "210")       # 204 = Sackgasse mit Objekt im Gang, 203 ungeprüft
KURVE = ("220", "221")

# Nutzer 12.12.: Runde 1 rot, 2 grün, 3 lila mit Knochen ("mit jeder Runde gruseliger")
# Zielfarben aus den Nutzer-Videos (12.12., Rot/Grün/Lila.mp4, Median über Standbilder alle 2 s, Bildbereiche
# linke Wand / Decke / Boden links; gesichert gemessen). Vertexfarbe = Ziel / mittlere Texturhelligkeit
# (Wände ~160, Boden ~60) -> Bild im Spiel trifft das Video im Mittel.
VIDEO = {
    # Rot gegenüber dem Video ins Rote und dunkler geschoben (Lauf look1: Rot rosa-magenta, kaum von Lila zu
    # unterscheiden); Messwert Video: Wand (63, 26, 34), Decke (38, 8, 24), Boden (47, 13, 32)
    "rot": {"wand": (58, 18, 20), "decke": (30, 4, 8), "boden": (44, 9, 12)},
    "gruen": {"wand": (76, 70, 26), "decke": (45, 43, 9), "boden": (54, 48, 20)},
    "lila": {"wand": (59, 27, 43), "decke": (29, 1, 36), "boden": (43, 0, 42)},
}
TEX_HELL = {"wand": 160.0, "decke": 160.0, "boden": 60.0}
# Gleise: im Video hell und deutlich (Metall-/Knochenglanz); eigene Vertexfarbe statt Bodenlicht
GLEIS = re.compile(r"(rail|bone)", re.I)
GLEIS_FARBE = {"rot": (255, 200, 205), "gruen": (255, 250, 190), "lila": (240, 190, 255)}
THEMEN = {
    "rot": {"feld": "091", "farbe": (225, 90, 80), "licht": (255, 55, 45), "ader": (255, 45, 30)},
    "gruen": {"feld": "093", "farbe": (95, 205, 105), "licht": (35, 165, 60), "ader": (255, 40, 30)},
    "lila": {"feld": "094", "farbe": (165, 95, 230), "licht": (185, 70, 255), "ader": (200, 70, 255)},
}
LICHT = {"grund": 0.05, "boden": 0.5, "abfall": 260.0, "lampe": 0.45, "lampe_r": 350.0, "lampe_farbe": (255, 225, 190)}
FLAECHE = {"black": (8, 8, 10), "code": "thema"}          # Farbflächen für Materialien ohne Textur
# Requisiten weglassen (Budget; gemessen 12.12. in F094: Dosen/Fässer d_misc ~60k, Zaun 16k, Grabkäfige 12k)
# f090_shadow_* (schwarzes Wurzelgeflecht an den Wänden, im Original multipliziert) bleibt: typisch Mementos,
# als Alphamaske schwarz kommt es dem Original nahe (Nutzer 12.12. „sieht nicht nach Mementos aus“)
# 12.12. abends: fremde Requisiten (Schilder, Absperrungen, Beton aus Stadtfeldern) und Blutgefäße (dünne Röhren,
# werden beim Verkleinern zu schrägen Platten) raus -> Lila verträgt das Budget besser
DEKO_WEG = re.compile(r"(d_misc_01|f092_misc001|light_glow|^tes_|road_sign|f011_conc|f005_misc|blood_vessel)", re.I)
# light_glow: additive Leuchtkarten (F094), in Riders deckende Flächen
# Grabsteine (P5R Sheriruth: blau-weiße Käfige neben den Gleisen, Knoten tomb_cage35 in F094/209, Textur
# f092_tomb01). Nutzer 15.12.: „die Grabsteine bei gelb und Lila“ -> Runde 2 (grün/gelb) und 3 (lila), reine Deko
# am Rand ohne Kollision. 9 Käfige je Kachel = 4000 Dreiecke; Budget: je zweite Gerade 209, je Seite ein Käfig.
GRAB = re.compile(r"tomb", re.I)
GRAB_THEMEN = ("gruen", "lila")
# 15.12. abends (Nutzer: „Knochen sehe ich, aber einen Grabstein habe ich so nicht sehen können. Also mehr
# Grabsteine“): vorher 10 Käfige je Runde, 2 m hoch, dunkel beleuchtet, halb abgeschnitten (nur in jeder zweiten
# 209). Jetzt eigene Aufstellung: nur die Grabplatte des Käfigs (60 Dreiecke), vergrößert, voll hell, entlang der
# ganzen Fahrlinie abwechselnd links/rechts direkt hinter der Korridorwand (5,2-6 m) auf flachem Boden.
GRAB_SKALA = 1.5           # Platte 1,25 x 2 m -> 1,9 x 3 m
GRAB_SEITE = 610.0         # Abstand Plattenmitte von der Mittellinie (Grün: Bordstein ab ~640, Wand ~700)
GRAB_ABSTAND = 800.0       # entlang der Linie, Seiten abwechselnd -> je Seite alle 16 m
# P5R-Kollision der hochgewundenen Wirbel-Schienen (Kachel 209, 180 Dreiecke, 0 -> 2,8 m). Seit die Wirbel-Optik
# nur noch am Portal steht, waren das unsichtbare Rampen mit 2,3 m Abbruch in allen neun 209 (Video 15.12.:
# Abheben/Aufprall in jeder Runde an denselben Stellen, auch an den Fliegerampen fly0/fly1). Nutzer 15.12.:
# Lösung A, auch am Portal ohne Kollision (Optik bleibt).
KOLL_WEG = ("atari_rail",)
LEUCHT = re.compile(r"(lamp|code|light|hikari|ref)", re.I)    # bleiben weiß (leuchten im Original)

G = ("209", "206", "210")
K = ("220", "221")
T = ("230", "231", "232")
X = ("241", "240")
# Hauptweg (gx, gz) in Fahrtrichtung mit erlaubten Kacheln (Reihenfolge = Vorliebe), Draufsicht x rechts, z unten.
# Nutzer 12.12. "etwas langweilig": Gabelung oben (zwei Wege, die sich wieder treffen), Kreuzung mit Senke und
# Stichgängen, Knick in der Mitte; unbenutzte Abzweige schließt der Löser mit Stichgängen ("sack") ab.
FLACH = ("209", "206")
HAUPT = [
    # Start/Ziel auf flacher Geraden (Spieltest 12.12.: Start lag in einer Kurve, jede Kurve steigt 300 cm ->
    # Fahrer standen schief). Aufstellung reicht ~43 Riders = 860 cm zurück in (1,0), ebenfalls flach.
    ((2, 0), FLACH), ((3, 0), T), ((4, 0), ("210",) + G), ((5, 0), T), ((6, 0), K),
    ((6, 1), G), ((6, 2), ("210",) + G), ((6, 3), K),
    ((5, 3), G), ((4, 3), K),
    ((4, 4), X), ((4, 5), K),
    ((3, 5), G), ((2, 5), ("210",) + G), ((1, 5), G), ((0, 5), K),
    ((0, 4), G), ((0, 3), ("210",) + G), ((0, 2), G), ((0, 1), G), ((0, 0), K),
    ((1, 0), FLACH),
]
# Verzerrung vor dem Ziel (Nutzer 12.12.): erzwingt dort den Farbwechsel wie in Digital Dimension
PORTAL_ZELLE = (0, 1)
# Nebenwege: Zellen von einem T des Hauptwegs zum nächsten (Gabelung)
ZWEIGE = [
    [(3, -1), (4, -1), (5, -1)],
]
NEBEN_KACHELN = {"gerade": ("206", "209", "210"), "kurve": K}

SEITE = {"N": (0, -1), "S": (0, 1), "W": (-1, 0), "O": (1, 0)}
CW = {"N": "O", "O": "S", "S": "W", "W": "N"}


def drehen_seite(s, k):
    for _ in range(k):
        s = CW[s]
    return s


def drehen_xz(x, z, k):
    for _ in range(k):
        x, z = -z, x
    return x, z


def seite_zu(a, b):
    d = (b[0] - a[0], b[1] - a[1])
    return next(s for s, v in SEITE.items() if v == d)


GEGEN = {"N": "S", "S": "N", "W": "O", "O": "W"}


def _oeffnungen(t, k, basis):
    return {drehen_seite(s_, k): basis + y for s_, y in KACHELN[t].items()}


def kurs_loesen():
    """Drehung/Höhe jeder Kachel so, dass alle Öffnungen zueinander passen (Suche mit Rücksprung).
    -> [{"zelle", "t", "k", "basis", "seiten" (benutzte Weltseiten), "pfad": (ein, aus, h_ein, h_aus) | None}]"""
    n = len(HAUPT)
    aufgaben = []                                       # (zelle, kandidaten, pflichtseiten, pfad-ein/aus)
    for i, (z, kand) in enumerate(HAUPT):
        ein, aus = seite_zu(z, HAUPT[i - 1][0]), seite_zu(z, HAUPT[(i + 1) % n][0])
        aufgaben.append((z, kand, {ein, aus}, (ein, aus)))
    haupt_zellen = {z for z, _ in HAUPT}
    for zw in ZWEIGE:
        for j, z in enumerate(zw):
            vor = zw[j - 1] if j else next(h for h in haupt_zellen if abs(h[0] - z[0]) + abs(h[1] - z[1]) == 1)
            nach = zw[j + 1] if j + 1 < len(zw) else next(
                h for h in haupt_zellen if abs(h[0] - z[0]) + abs(h[1] - z[1]) == 1 and h != vor)
            ein, aus = seite_zu(z, vor), seite_zu(z, nach)
            aufgaben.append((z, NEBEN_KACHELN["gerade" if GEGEN[ein] == aus else "kurve"], {ein, aus}, None))
    pfad_zellen = {a[0] for a in aufgaben}
    platz = {}

    def passt(z, o):
        for s_, h in o.items():
            nb = (z[0] + SEITE[s_][0], z[1] + SEITE[s_][1])
            if nb in platz:
                if platz[nb]["offen"].get(GEGEN[s_]) != h:
                    return False
        for s_, (dx, dz) in SEITE.items():
            nb = (z[0] + dx, z[1] + dz)
            if s_ not in o and nb in platz and GEGEN[s_] in platz[nb]["offen"]:
                return False
        return True

    def suche(i):
        if i == len(aufgaben):
            return True
        z, kand, pflicht, pfad = aufgaben[i]
        for t in kand:
            for k in range(4):
                lok = _oeffnungen(t, k, 0)
                if not pflicht <= set(lok):
                    continue
                # Basis aus einem schon gesetzten Nachbarn (sonst 0)
                basis = 0.0
                for s_ in lok:
                    nb = (z[0] + SEITE[s_][0], z[1] + SEITE[s_][1])
                    if nb in platz and GEGEN[s_] in platz[nb]["offen"]:
                        basis = platz[nb]["offen"][GEGEN[s_]] - lok[s_]
                        break
                o = _oeffnungen(t, k, basis)
                # freie Öffnungen dürfen nur auf Pfadzellen oder freie Zellen zeigen
                if not passt(z, o):
                    continue
                platz[z] = {"zelle": z, "t": t, "k": k, "basis": basis, "offen": o, "seiten": set(pflicht),
                            "pfad": pfad}
                if suche(i + 1):
                    return True
                del platz[z]
        return False

    if not suche(0):
        raise SystemExit("Kein passender Kurs: Kacheln/Höhen lassen sich nicht verbinden")
    # Stichgänge vor unbenutzte Öffnungen
    for z, c in list(platz.items()):
        for s_, h in c["offen"].items():
            nb = (z[0] + SEITE[s_][0], z[1] + SEITE[s_][1])
            if nb in platz:
                c["seiten"].add(s_)
                continue
            k = next(k for k in range(4) if drehen_seite("N", k) == GEGEN[s_])
            o = _oeffnungen("sack", k, h)
            for s2, (dx, dz) in SEITE.items():
                nb2 = (nb[0] + dx, nb[1] + dz)
                if s2 != GEGEN[s_] and nb2 in platz and GEGEN[s2] in platz[nb2]["offen"]:
                    raise SystemExit("Stichgang %s stößt an %s" % (nb, nb2))
            platz[nb] = {"zelle": nb, "t": "sack", "k": k, "basis": h, "offen": o, "seiten": {GEGEN[s_]}, "pfad": None}
            c["seiten"].add(s_)
    out = []
    for z, kand, pflicht, pfad in aufgaben[:n]:
        c = platz[z]
        ein, aus = pfad
        c["pfad"] = (ein, aus, c["offen"][ein], c["offen"][aus])
    reihen = [platz[a[0]] for a in aufgaben] + [c for c in platz.values() if c["t"] == "sack"]
    return reihen


def mittellinie(kurs, schritt=100.0):
    pts = []
    for c in kurs:
        if not c["pfad"]:
            continue
        (gx, gz), (ein, aus, h0, h1) = c["zelle"], c["pfad"]
        cx, cz = gx * RASTER, gz * RASTER
        e = np.array(SEITE[ein], float) * RASTER / 2
        a = np.array(SEITE[aus], float) * RASTER / 2
        if GEGEN[ein] == aus:
            L = RASTER
            seg = [e + (a - e) * s for s in np.arange(0, 1, schritt / L)]
        else:
            ecke = e + a                       # Ecke der Kachel zwischen den beiden Seiten
            w0 = math.atan2(e[1] - ecke[1], e[0] - ecke[0])
            w1 = math.atan2(a[1] - ecke[1], a[0] - ecke[0])
            dw = (w1 - w0 + math.pi) % (2 * math.pi) - math.pi
            L = abs(dw) * RASTER / 2
            seg = [ecke + RASTER / 2 * np.array([math.cos(w0 + dw * s), math.sin(w0 + dw * s)])
                   for s in np.arange(0, 1, schritt / L)]
        for j, p in enumerate(seg):
            pts.append((cx + p[0], cz + p[1], h0 + (h1 - h0) * j / len(seg)))
    return np.array(pts)


INNEN_KACHELN = ("209",)   # nur die T-Kachel: in Kurven/Kreuzungen (220/221/230/241) sind es echte Wände
INNEN_X = 590.0   # 16.12. Trailer-Video: senkrechte P5R-Kollision innerhalb der Seitenwände (±600) fällt weg


def innenwand(T):
    """senkrechtes Kollisionsdreieck (Kachel-Koordinaten) mit einer Ecke innerhalb |x| < INNEN_X.
    atari_floor der T-Kachel 209 hat 5 m hohe Querwände (lokal z 0 bei |x| 227–600, z 773 bei |x| < 227);
    der Fahrraum-Filter nahm sie nur dreieckweise heraus, je Viereck blieb eine unsichtbare Flosse bis 2,27 m an
    die Mitte (Nutzer 16.12.: Abprall nach Schiene 2 und neben fly1, alle Runden). Seitenwände bei ±600 bleiben."""
    v1, v2, v3 = (np.array(q, float) for q in T)
    nn = np.cross(v2 - v1, v3 - v1)
    ln = np.linalg.norm(nn)
    if ln == 0 or abs(nn[1]) / ln >= 0.5:
        return False
    return min(abs(v1[0]), abs(v2[0]), abs(v3[0])) < INNEN_X


def kachel_lesen(feld, nr, cache={}):
    key = (feld, nr)
    if key not in cache:
        g = p5r.read_gfd(open(os.path.join(RAW, "F%s_%s_0.GFS" % (feld, nr)), "rb").read())
        tp = os.path.join(RAW, "TEXTURES", "TEX%s_%s_00_00.BIN" % (feld, nr))
        tex = p5r.read_texpack(open(tp, "rb").read()) if os.path.exists(tp) else {}
        cache[key] = (g, tex)
    return cache[key]


def versperrt(Q, offen):
    """Dreieck (Kachel-Koordinaten) steht quer in einer benutzten Öffnung: nah an deren Randebene, reicht über
    die Gangmitte und in den Fahrraum (gemessen 12.12.: 206 und 204 haben am S-Ende eine Abschlusswand, sichtbar
    'wall' und Kollision 'atari*', dazu bei 204 eine Lampe davor)."""
    ys = [q[1] for q in Q]
    for s_, h in offen.items():
        ax = 2 if s_ in "NS" else 0
        val = SEITE[s_][1 if ax == 2 else 0] * RASTER / 2
        if max(abs(q[ax] - val) for q in Q) < 150:
            o = [q[2 - ax] for q in Q]
            if min(o) < HALB_GANG and max(o) > -HALB_GANG and max(ys) > h + 50 and min(ys) < h + 1200:
                return True
    return False


def knoten_name(n):
    """GFD-Namen sind UTF-8 (p5r liest latin-1): 'シェイプ01' statt Zeichensalat"""
    try:
        return n.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return n


def im_fahrraum(Q, FL, breite=420.0, frei=60.0, decke=320.0):
    """Steiles Dreieck mitten im Gang: Schwerpunkt waagrecht < breite von der Fahrlinie, Höhe zwischen Linie + frei
    und (tiefster Punkt) Linie + decke. Böden (flach), Wände (seitlich) und Decke/Bögen (oben) bleiben."""
    A = np.array(Q, float)
    n = np.cross(A[1] - A[0], A[2] - A[0])
    ln = np.linalg.norm(n)
    if ln < 1e-6 or abs(n[1]) / ln > 0.7:
        return False
    c = A.mean(0)
    d = np.hypot(FL[:, 0] - c[0], FL[:, 1] - c[2])
    i = int(d.argmin())
    if d[i] > breite:
        return False
    h = FL[i, 2]
    return c[1] > h + frei and A[:, 1].min() < h + decke


def video_vc(thema, teil):
    return np.clip(np.array(VIDEO[thema][teil], float) / TEX_HELL[teil] * 255.0, 0, 255)


def licht(A, FL, LA, th, thema=None, key=""):
    """Vertexfarben nach den Nutzer-Videos: Boden (bis 60 über der Fahrlinie) -> Wand -> Decke (ab 700),
    weich überblendet; Gleise hell; dazu warme Lampeninseln"""
    D = np.hypot(A[:, None, 0] - FL[None, :, 0], A[:, None, 2] - FL[None, :, 1])
    i = D.argmin(1)
    hh = np.maximum(A[:, 1] - FL[i, 2], 0.0)
    if thema is None:
        f = LICHT["grund"] + LICHT["boden"] * np.exp(-hh / LICHT["abfall"])
        rgb = np.array(th["licht"], float)[None, :] * f[:, None]
    elif key.endswith("_gleis") and not key.startswith("farbe_"):
        rgb = np.tile(np.array(GLEIS_FARBE[thema], float), (len(A), 1))
    else:
        b, w, d = video_vc(thema, "boden"), video_vc(thema, "wand"), video_vc(thema, "decke")
        t1 = np.clip((hh - 30.0) / 120.0, 0, 1)[:, None]          # Boden -> Wand
        t2 = np.clip((hh - 400.0) / 500.0, 0, 1)[:, None]         # Wand -> Decke
        rgb = b * (1 - t1) + w * t1
        rgb = rgb * (1 - t2) + d * t2
    if len(LA):
        dl = np.linalg.norm(A[:, None, :] - LA[None, :, :], axis=2).min(1)
        rgb += np.array(LICHT["lampe_farbe"], float)[None, :] * (LICHT["lampe"] * np.exp(-(dl / LICHT["lampe_r"]) ** 2))[:, None]
    out = np.full((len(A), 4), 255, np.uint8)
    out[:, :3] = np.clip(rgb, 0, 255)
    return out


BEZUG_FELD = "091"      # Kollision kommt aus dem roten Satz; andere Themen werden auf dessen Bodenhöhe gebracht


def boden_gitter(feld, nr, schritt=100.0, cache={}):
    """Bodenhöhe (Kollision 'atari', flache Dreiecke) auf einem Gitter über die Kachel, NaN wo kein Boden"""
    key = (feld, nr)
    if key in cache:
        return cache[key]
    g, _ = kachel_lesen(feld, nr)
    ax = np.arange(-RASTER / 2, RASTER / 2 + 1, schritt)
    X, Z = np.meshgrid(ax, ax, indexing="ij")
    H = np.full(X.shape, np.nan)
    for n in g["nodes"]:
        if not n["name"].lower().startswith("atari") or n["name"].lower().startswith(KOLL_WEG):
            continue
        for m in n["meshes"]:
            P = np.array([p5r.apply(n["mtx"], p) for p in m["pos"]], float)
            for tri in m["tris"]:
                Q = P[list(tri)]
                nn = np.cross(Q[1] - Q[0], Q[2] - Q[0])
                ln = np.linalg.norm(nn)
                if ln == 0 or nn[1] / ln < 0.7:
                    continue
                (x1, y1, z1), (x2, y2, z2), (x3, y3, z3) = Q
                d = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
                if abs(d) < 1e-9:
                    continue
                a = ((z2 - z3) * (X - x3) + (x3 - x2) * (Z - z3)) / d
                b = ((z3 - z1) * (X - x3) + (x1 - x3) * (Z - z3)) / d
                c = 1 - a - b
                inn = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
                y = a * y1 + b * y2 + c * y3
                H = np.where(inn & (np.isnan(H) | (y > H)), y, H)
    cache[key] = (ax, H)
    return cache[key]


def boden_angleich(feld, nr, P):
    """Spieltest 12.12. (Lauf licht1): F094 hat an T-Stücken/Kreuzungen einen Buckel bis 170 cm, wo F091 flach ist ->
    Fahrer fuhren unter dem lila Boden. Optik der anderen Themen auf die Bodenhöhe des Bezugssatzes ziehen: Versatz
    Delta(x,z) = Boden(feld) - Boden(Bezug), voll bis Boden + 300, ausgeblendet bis Boden + 800 (Wände/Decke bleiben)"""
    if feld == BEZUG_FELD:
        return P
    ax, H = boden_gitter(feld, nr)
    _, HB = boden_gitter(BEZUG_FELD, nr)
    D = np.nan_to_num(H - HB)
    A = np.array(P, float)
    i = np.clip(np.round((A[:, 0] - ax[0]) / (ax[1] - ax[0])).astype(int), 0, len(ax) - 1)
    j = np.clip(np.round((A[:, 2] - ax[0]) / (ax[1] - ax[0])).astype(int), 0, len(ax) - 1)
    d = D[i, j]
    hb = np.nan_to_num(H[i, j], nan=0.0)
    w = np.clip(1.0 - (A[:, 1] - hb - 300.0) / 500.0, 0.0, 1.0)
    A[:, 1] -= d * w
    return [tuple(v) for v in A]


def schneidet_fahrhoehe(Pl, Qw, FL, nr, breite=450.0, flaeche=2e4):
    """Großes Dreieck nahe der Fahrlinie, das die Fahrhöhe (Boden des Bezugssatzes + 150 cm) schneidet. Spieltest
    12.12. (Lauf licht2): ein Rohr f092_pipe in F094-Kreuzung 241 lag nach boden_angleich schräg durch die Fahrer.
    Pl: Kachel-Koordinaten (nach Angleich), Qw: Welt"""
    A = np.array(Pl, float)
    if np.linalg.norm(np.cross(A[1] - A[0], A[2] - A[0])) / 2 < flaeche:
        return False
    W = np.array(Qw, float)
    c = W.mean(0)
    if np.hypot(FL[:, 0] - c[0], FL[:, 1] - c[2]).min() > breite:
        return False
    ax, HB = boden_gitter(BEZUG_FELD, nr)
    m = A.mean(0)
    i = int(np.clip(round((m[0] - ax[0]) / (ax[1] - ax[0])), 0, len(ax) - 1))
    j = int(np.clip(round((m[2] - ax[0]) / (ax[1] - ax[0])), 0, len(ax) - 1))
    hb = HB[i, j]
    if np.isnan(hb):
        return False
    # Böden folgen dem Bezugsboden (dh klein); 12.12.: Rohr lag mit -93 … +147 cm über dem Boden schräg im Gang
    return A[:, 1].min() < hb + 60 and A[:, 1].max() > hb + 100


# Verzerrung (P5R: Ende eines Weges in Mementos = schwarz-rote Wand mit Wurzelmuster). Modell M091_002 aus dem
# Feldsatz (Knoten Cylinder01/02 + wall: Material shadow_tonnel, Textur f091_tonnel01 = Muster nur im Alphakanal;
# outer_red: red_zone mit Verlauf f091_dk). Gesichert 12.12.: Geometrie sitzt am S-Ende einer Kachel (z 1336-1624).
VERZERRUNG = "M091_002"
WIRBEL_KNOTEN = ("オブジェクト02", "オブジェクト03")      # in 209: Schienen, die sich bis 12 m hochwinden
# Wirbel = alle hochgewundenen Schienen/Knochengleise (Gleis-Textur, nicht flach). In F094/209 heißen sie anders
# (senro08, オブジェクト04, シェイプ01; gesichert 15.12. per Seitenansicht) und standen in jeder lila Geraden.
# Nutzer 15.12.: „Die Wirbel raus, außer der vor dem Farbwechsel“ -> nur an PORTAL_ZELLE (Art "wirbel").
# Ausnahme: die aufrechten Rippen obj_bone_base* (Knochen neben der Strecke, nur F094) bleiben.
RIPPEN = "obj_bone"


def objekt_lesen(name, cache={}):
    if name not in cache:
        g = p5r.read_gfd(open(os.path.join(RAW, "OBJECT", name + ".GMD"), "rb").read())
        tp = os.path.join(RAW, "TEXTURES", "TEX090_200_00_00.BIN")
        cache[name] = (g, p5r.read_texpack(open(tp, "rb").read()))
    return cache[name]


def verzerrung_bild(bilder, material, th):
    """Eigene Bilder für die Verzerrung (Riders kennt die P5R-Shader nicht): Wurzelmuster schwarz auf dunklem Rot,
    Randring leuchtend rot mit Verlauf"""
    from PIL import Image
    _, tp = objekt_lesen(VERZERRUNG)
    if material.startswith("red"):
        key = "vz_rand"
        if key not in bilder:
            g = np.asarray(p5r.dds_image(tp["f091_dk.dds"]).convert("L"), float) / 255.0
            rgb = np.stack([255 * g, 30 * g, 25 * g], -1)
            bilder[key] = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")
        return key
    key = "vz_wurzel"
    if key not in bilder:
        a = np.asarray(p5r.dds_image(tp["f091_tonnel01.dds"]))[..., 3].astype(float) / 255.0
        grund = np.array([150, 10, 20], float)
        rgb = grund[None, None, :] * (1 - a[..., None]) + np.array([8, 0, 2], float) * a[..., None]
        bilder[key] = Image.fromarray(rgb.astype(np.uint8)).convert("RGBA")
    return key


def thema_von(th):
    return next(k for k, v in THEMEN.items() if v is th)


def grab_vorlage():
    """Grabplatte aus F094/209 tomb_cage35: das Teil mit 60 Dreiecken und der geringsten Tiefe (der Stein ohne
    Gitterstäbe). -> (Punkte um die Fußmitte, Breite x, Höhe y, Tiefe z; UV; Dreiecke; Texturname; Texturen)"""
    g, tex = kachel_lesen("094", "209")
    n = next(n for n in g["nodes"] if GRAB.search(n["name"]))
    m = n["meshes"][0]
    maps = g["mat"].get(m.get("material"), [])
    tn = next((x for bit, x in maps if bit == 20), "")
    P = np.array([p5r.apply(n["mtx"], p) for p in m["pos"]], float)
    UV = m["uv"] or [(0.0, 0.0)] * len(P)
    tri = np.array(m["tris"])
    par = list(range(len(P)))

    def wurzel(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    for a, b, c in tri:
        par[wurzel(a)] = wurzel(b)
        par[wurzel(a)] = wurzel(c)
    gleich = {}
    for i, q in enumerate(np.round(P, 1)):
        k = tuple(q)
        if k in gleich:
            par[wurzel(i)] = wurzel(gleich[k])
        else:
            gleich[k] = i
    teile = {}
    for t, (a, _b, _c) in enumerate(tri):
        teile.setdefault(wurzel(a), []).append(t)
    platten = [ts for ts in teile.values() if len(ts) == 60]
    ts = min(platten, key=lambda ts: np.ptp(P[tri[ts]].reshape(-1, 3), 0)[2])
    T = tri[ts]
    idx = sorted(set(T.ravel()))
    neu = {i: j for j, i in enumerate(idx)}
    Q = P[idx]
    lo, hi = Q.min(0), Q.max(0)
    Q = Q - np.array([(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2])
    return Q, [UV[i] for i in idx], [tuple(neu[i] for i in t) for t in T], tn, tex


def grab_meshes(kurs, thema, meshes):
    """Grabplatten entlang der Fahrlinie (Hauptweg + Gabelung), abwechselnd links/rechts GRAB_SEITE neben der Mitte,
    auf dem flachen Boden dieser Runde (höchste nach oben zeigende Fläche bis 80 cm um den Kollisionsboden an der
    Linie). Ausgelassen: Portal-Zelle, Kreuzungen, Stellen ohne passenden Boden (Öffnungen, Senken).
    -> (Mesh-Einträge wie in thema_bauen, Texturquelle)"""
    Q0, UV0, T0, tn, tex = grab_vorlage()
    fahr = [dict(c, pfad=c["pfad"] or (lambda a, b: (a, b, c["offen"][a], c["offen"][b]))(*sorted(c["seiten"])))
            for c in kurs if c["t"] != "sack" and (c["pfad"] or len(c["seiten"]) == 2)]
    FL = mittellinie(fahr, 50.0)
    x0, z0, st, H = kollision_boden()
    oben = []
    for key, kol, _l, Q, _uv, tris in meshes:
        if kol:
            continue
        A = np.array(Q, float)[np.array(tris)]
        nn = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0])
        oben.append(A[nn[:, 1] > 0.8 * (np.linalg.norm(nn, axis=1) + 1e-9)])
    O = np.concatenate(oben)
    lo, hi = O.min(1), O.max(1)

    def boden_an(x, z, yref):
        s = np.nonzero((lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z))[0]
        best = None
        for (a1, y1, c1), (a2, y2, c2), (a3, y3, c3) in O[s]:
            d = (c2 - c3) * (a1 - a3) + (a3 - a2) * (c1 - c3)
            if abs(d) < 1e-9:
                continue
            a = ((c2 - c3) * (x - a3) + (a3 - a2) * (z - c3)) / d
            b = ((c3 - c1) * (x - a3) + (a1 - a3) * (z - c3)) / d
            if min(a, b, 1 - a - b) < -1e-6:
                continue
            y = a * y1 + b * y2 + (1 - a - b) * y3
            if abs(y - yref) <= 80 and (best is None or y > best):
                best = y
        return best

    aus = {PORTAL_ZELLE} | {c["zelle"] for c in kurs if c["t"] in X}
    Q, UV, tris = [], [], []
    stand, k, rest = 0, 0, GRAB_ABSTAND / 2
    for i in range(1, len(FL)):
        schritt = math.hypot(FL[i, 0] - FL[i - 1, 0], FL[i, 1] - FL[i - 1, 1])
        if schritt > 200:                     # Sprung zwischen Zellen der Gabelung: neu ansetzen
            rest = GRAB_ABSTAND / 2
            continue
        rest -= schritt
        if rest > 0:
            continue
        rest += GRAB_ABSTAND
        seite = 1 if k % 2 == 0 else -1
        k += 1
        x, z = FL[i, 0], FL[i, 1]
        if (int(math.floor(x / RASTER + 0.5)), int(math.floor(z / RASTER + 0.5))) in aus:
            continue
        j = i + 1 if i + 1 < len(FL) and math.hypot(FL[i + 1, 0] - x, FL[i + 1, 1] - z) < 200 else i - 1
        t = np.array([FL[j, 0] - x, FL[j, 1] - z]) * (1 if j > i else -1)
        t /= np.linalg.norm(t) + 1e-9
        nrm = np.array([-t[1], t[0]]) * seite
        ii = int(np.clip(round((x - x0) / st), 0, H.shape[0] - 1))
        jj = int(np.clip(round((z - z0) / st), 0, H.shape[1] - 1))
        yref = H[ii, jj]
        if not np.isfinite(yref):
            continue
        px, pz = x + nrm[0] * GRAB_SEITE, z + nrm[1] * GRAB_SEITE
        y = boden_an(px, pz, yref)
        if y is None:
            continue
        basis = len(Q)
        for lx, ly, lz in Q0 * GRAB_SKALA:     # Breite längs der Linie, Tiefe quer (Rückseite zur Wand)
            Q.append((px + t[0] * lx + nrm[0] * lz, y + ly, pz + t[1] * lx + nrm[1] * lz))
        UV += UV0
        tris += [(a + basis, b + basis, c + basis) for a, b, c in T0]
        stand += 1
    key = os.path.splitext(tn)[0].lower() + "_grab"
    print("  Grabsteine: %d Platten (%d Dreiecke)" % (stand, len(tris)))
    return ([(key, False, True, Q, UV, tris)] if tris else []), (key, (tn, tex))


def zell_quellen(kurs, th):
    """Je Zelle die Modellquellen: (zelle, gfd, texturen, art, z-Versatz). art: kachel | wirbel | portal"""
    for c in kurs:
        t = c["t"]
        g, tex = kachel_lesen(th["feld"], DATEI.get(t, t))
        yield c, g, tex, "kachel", 0.0
        if t == "sack" or c["zelle"] == PORTAL_ZELLE:
            og, ot = objekt_lesen(VERZERRUNG)
            # Stichgang: Verzerrung am Ende (S-Seite der Kachel); Ziel: mitten in der Zelle, wird durchfahren
            yield c, og, ot, "portal", (0.0 if t == "sack" else -1480.0)
            if c["zelle"] != PORTAL_ZELLE:
                continue                          # 15.12.: Wirbel nur noch vor dem Farbwechsel, nicht in Stichgängen
            for feld in (th["feld"], BEZUG_FELD):
                wg, wt = kachel_lesen(feld, "209")
                if any(knoten_name(n["name"]) in WIRBEL_KNOTEN for n in wg["nodes"]):
                    yield c, wg, wt, "wirbel", 0.0
                    break


# Schatten (Gegner in Mementos). Nutzer 12.12. mit Bild: „Die Schatten sind aber keine Wolken“ -> Modell
# MODEL/CHARACTER/ENEMY/SYMBOL/SYM900.GMD (Feld-Schatten Mementos: schwarzer Körper „haikai_mementos“ mit
# Masken, Mittelmaske „lasdan_kamen“ mit türkisen Augen; SYM901 = Royal-Fassung mit Tentakeln). Gewichtete Netze
# liegen im Bindungsraum Z-oben -> (x, z, -y); starre Teile über die Knotenmatrix. T-Pose (Bindungshaltung).
# Ohne Leuchthüllen (outline/glow) und Augen-Lichtkegel. Reine Deko ohne Kollision.
SCHATTEN = {"modell": "SYM900", "anzahl": 6, "dreiecke": 1200, "arm_winkel": 72.0, "bremse_laenge": 500.0,
            "bremse_breite": 320.0, "rand": 2500.0, "seite": 220.0, "massstab": 1.0}
AUGE = (80, 255, 230)


def schatten_modell(cache={}):
    """-> Liste (schlüssel, P [n,3,3], UV [n,3,2]) + Bilder; Fußpunkt bei y=0, Blick +z"""
    if cache:
        return cache["teile"], cache["bilder"]
    import verkleinern
    f = os.path.join(ROH, "MODEL", "CHARACTER", "ENEMY", "SYMBOL",
                     SCHATTEN["modell"] + ".GMD")
    g = p5r.read_gfd(open(f, "rb").read())
    tex = {k.lower(): v for k, v in g["tex"].items()}
    P, UV, K = [], [], []
    schl = []
    # Arme hängen lassen (Nutzer 12.12.: Bild zeigt hängende Arme, Datei ist T-Pose). Knochen -> Knoten über die
    # Gelenklage: inverse Bindungsmatrix (Zeilenform) invertiert = Gelenk im Z-oben-Raum; (x, z, -y) trifft die
    # Knotenposition exakt (gemessen 0,0 cm für alle 30 Knochen). Die u16-Knotennummern der Datei zählen anders.
    NP = np.array([np.array(n["mtx"])[:3, 3] for n in g["nodes"]])
    k2n = []
    for ib in g.get("inv_bind", []):
        J = np.linalg.inv(np.array(ib).reshape(4, 4).T)[:3, 3]
        k2n.append(int(np.linalg.norm(NP - np.array([J[0], J[2], -J[1]]), axis=1).argmin()))

    def unter(i):                           # Knoten i und alle Nachfahren
        out = {i}
        for j, n in enumerate(g["nodes"]):
            if n["parent"] in out:
                out.add(j)
        return out
    dreh = {}                               # Knoten -> 4x4 Drehung um das Schultergelenk
    for nm, vz in (("Bip01 L UpperArm", -1.0), ("Bip01 R UpperArm", 1.0)):
        i = next((j for j, n in enumerate(g["nodes"]) if n["name"] == nm), None)
        if i is None:
            continue
        # Drehung, die die Armrichtung (Schulter -> Hand) auf „schräg nach unten“ bringt (Rodrigues)
        hand = next((j for j in unter(i) if g["nodes"][j]["name"].endswith("Hand")), None)
        d = NP[hand] - NP[i] if hand is not None else np.array([np.sign(NP[i][0]), 0.0, 0.0])
        d = d / np.linalg.norm(d)
        a = math.radians(SCHATTEN["arm_winkel"])
        ziel = np.array([np.sign(d[0]) * math.cos(a), -math.sin(a), d[2] * math.cos(a)])
        ziel /= np.linalg.norm(ziel)
        ax = np.cross(d, ziel)
        sa, ca = np.linalg.norm(ax), float(d @ ziel)
        ax = ax / (sa + 1e-12)
        Kx = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        R = np.eye(4)
        R[:3, :3] = np.eye(3) + sa * Kx + (1 - ca) * (Kx @ Kx)
        T0 = np.eye(4)
        T0[:3, 3] = NP[i]
        T1 = np.eye(4)
        T1[:3, 3] = -NP[i]
        M_ = T0 @ R @ T1
        for j in unter(i):
            dreh[j] = M_
    for n in g["nodes"]:
        for m in n["meshes"]:
            mat = (m.get("material") or "").lower()
            if "glow" in mat or "outline" in mat or "eye_light" in mat:
                continue
            maps = g["mat"].get(m.get("material"), [])
            tn = next((x for bit, x in maps if bit == 20), "").lower()
            key = "vz_s_" + (os.path.splitext(tn)[0] if tn else re.sub(r"[^a-z0-9]", "", mat))
            if key not in schl:
                schl.append(key)
            ni = g["nodes"].index(n)
            if m["flags"] & 1 and m.get("gewichte") and k2n:
                pos = []
                for q, (w, ix) in zip(m["pos"], m["gewichte"]):
                    v = np.array([q[0], q[2], -q[1], 1.0])
                    pos.append(tuple(sum(wk * (dreh.get(k2n[ik], np.eye(4)) @ v) for wk, ik in zip(w, ix)
                                         if wk > 0)[:3]))
            elif m["flags"] & 1:
                pos = [(q[0], q[2], -q[1]) for q in m["pos"]]
            else:
                M_ = dreh.get(ni, np.eye(4))
                pos = [tuple((M_ @ np.array([*p5r.apply(n["mtx"], q), 1.0]))[:3]) for q in m["pos"]]
            uv = m["uv"] or [(0.0, 0.0)] * len(pos)
            for t in m["tris"]:
                P.append([pos[i] for i in t])
                UV.append([uv[i] for i in t])
                K.append(schl.index(key))
    P, UV, K = np.array(P, float), np.array(UV, float), np.array(K)
    P[:, :, 1] -= P[:, :, 1].min()
    Pn, w = verkleinern.reduzieren(P, SCHATTEN["dreiecke"], extra=K)
    UV, K = UV[w], K[w]
    from PIL import Image
    bilder = {}
    for i, key in enumerate(schl):
        tn = key[5:] + ".dds"
        if tn in tex:
            # Alphakanal der Figurentexturen ist in P5R keine Transparenz (Maske für Glanz/Leuchten); in Riders
            # würde er per Alphatest Löcher stanzen (Lauf look2: Schatten unsichtbar) -> deckend
            bilder[key] = p5r.dds_image(tex[tn]).convert("RGB").convert("RGBA")
        else:
            bilder[key] = Image.new("RGBA", (8, 8), AUGE + (255,) if "eye" in key else (15, 15, 18, 255))
    cache["teile"] = [(key, Pn[K == i], UV[K == i]) for i, key in enumerate(schl) if (K == i).any()]
    cache["bilder"] = bilder
    return cache["teile"], cache["bilder"]


def schatten_orte(kurs):
    """[(x, z, boden_y, richtung_xz)] der Schatten: entlang des Hauptwegs, abwechselnd links/rechts auf den Gleisen"""
    L = mittellinie([c for c in kurs if c["pfad"] and c["zelle"] != PORTAL_ZELLE], 50.0)
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(L[:, :2], axis=0).T))]
    out = []
    for k, s_ in enumerate(np.linspace(SCHATTEN["rand"], d[-1] - SCHATTEN["rand"], SCHATTEN["anzahl"])):
        i = min(max(int(np.searchsorted(d, s_)), 1), len(L) - 1)
        t = L[i, :2] - L[i - 1, :2]
        t = t / (np.linalg.norm(t) + 1e-9)
        nrm = np.array([-t[1], t[0]])
        mx, mz = L[i, :2] + nrm * SCHATTEN["seite"] * (1 if k % 2 else -1)
        out.append((float(mx), float(mz), float(L[i, 2]), t))
    return out


# 0x1B6C lud auf 7-5 nicht (12.12.). Vermutet: unteres Byte 0x6C = Kartengruppe 0x6C des Rundenwechsels
# -> Ice-Factory-Roboter 0x1CFC (SetTask_ColdEggRobo, src 11, Werte wie das Oasis-E-1000)
# 13.12.: 0x1CFC lädt mit COLDROBO-Patch, bleibt aber unsichtbar (zeichnet über eine Vertex-Animation, die aus dem
# Original-Modell gebaut wird; das angehängte Modell fehlt) -> zurück auf 0x1B6C (GetSet_GnoTex2, wie die sichtbaren
# Oasis-Geister) mit eigenem Patch EGGROBO (Felder +0x64/+0x68 -> +0x144/+0x148)
SCHATTEN_ROBO = {"typ": 0x1B6C, "src": 3, "variant": 10, "par": [15.0, 10.0, 3.0], "hoehe": 9.0,
                 "lib": "_p5r/schatten_sym900", "dreiecke": 2000}
# Vorlage Oasis Ruins (Geister, track-drafts „Gegner + Modelltausch“): SetTask_EggRoboT läuft in jeder Stufe,
# die Objektgruppe kommt per src 3 aus Egg Factory; Aussehen per object_swap (Geometrie ans Robotermodell,
# Verhalten/Treffer bleiben vom Roboter). Höhe 9 Riders = 1,8 m bei 1/20 (vermutet passend, im Spiel prüfen)


def schatten_bibliothek():
    """Schatten-Modell (Arme hängend) als Bibliotheks-Ebene für object_swap ("kind": "level")"""
    import export_level
    alt = SCHATTEN["dreiecke"]
    SCHATTEN["dreiecke"] = SCHATTEN_ROBO["dreiecke"]
    schatten_modell.__defaults__[0].clear()
    try:
        teile, bilder = schatten_modell()
    finally:
        SCHATTEN["dreiecke"] = alt
        schatten_modell.__defaults__[0].clear()
    tris = []
    for key, Pm, UVm in teile:
        for p, uv in zip(Pm, UVm):
            tris.append((key, 0, 0, tuple((tuple(map(float, p[k])), tuple(map(float, uv[k])), (255, 255, 255, 255))
                                          for k in range(3))))
    ziel = os.path.join(LIBP, "schatten_sym900")
    meta = export_level.write_level(tris, ["sichtbar"], ziel, sorted(bilder.items()), "p5r:" + SCHATTEN["modell"],
                                    units="p5r")
    return [x["texture"] for x in meta["materials"]], len(tris)


def schatten_bibliothek_lesen():
    """(Texturnamen, Dreiecke) des Bibliotheksteils schatten_sym900, ohne ihn neu zu schreiben (der Streckenbau
    liest die Bibliothek nur; gebaut wird sie mit --bibliothek)"""
    lp = os.path.join(LIBP, "schatten_sym900", "level.json")
    if not os.path.exists(lp):
        raise SystemExit("Bibliotheksteil _p5r/schatten_sym900 fehlt: python tools/build_mementos.py --bibliothek")
    m = json.load(open(lp, encoding="utf-8"))
    return [x["texture"] for x in m["materials"]], m["triangles"]


def schatten_objekte(kurs, boden):
    """6 Roboter-Objekte (Riders-Einheiten) + model_swaps-Eintrag"""
    x0, z0, st, H = boden
    obj = []
    for mx, mz, y0, t in schatten_orte(kurs):
        i, j = int(round((mx - x0) / st)), int(round((mz - z0) / st))
        if 0 <= i < H.shape[0] and 0 <= j < H.shape[1] and np.isfinite(H[i, j]):
            y0 = float(H[i, j])
        yaw = math.degrees(math.atan2(-t[0], -t[1]))          # Blick gegen die Fahrtrichtung (im Spiel prüfen)
        obj.append({"type": SCHATTEN_ROBO["typ"], "src": SCHATTEN_ROBO["src"],
                    "pos": [round(mx / CM_JE_RIDERS, 2), round(y0 / CM_JE_RIDERS, 2), round(mz / CM_JE_RIDERS, 2)],
                    "yaw": round(yaw, 1), "variant": SCHATTEN_ROBO["variant"], "par": list(SCHATTEN_ROBO["par"]),
                    "mementos_schatten": True})
    mats, n = schatten_bibliothek_lesen()
    swap = {"type": SCHATTEN_ROBO["typ"], "height": SCHATTEN_ROBO["hoehe"], "centre": False,
            "source": {"kind": "level", "source": SCHATTEN_ROBO["lib"], "box": [-1e6, -1e6, -1e6, 1e6, 1e6, 1e6],
                       "materials": mats}}
    print("Schatten: %d Roboter-Objekte 0x%X, Modell %d Dreiecke, %d Texturen" % (len(obj), SCHATTEN_ROBO["typ"], n,
                                                                              len(mats)))
    return obj, swap


def schatten_bremse(kurs, boden):
    """Offroad-Flächen (Kollisionstyp 3, bremst) unter jedem Schatten (Nutzer 12.12.: „dafür sorgen, dass sie den
    Fahrer ausbremsen“). Höhe aus der Kollision in Gangmitte + 2 cm. Koordinaten wie die Hüllen (P5R-cm, ohne LIFT)"""
    x0, z0, st, H = boden
    out = []
    for mx, mz, y0, t in schatten_orte(kurs):
        nrm = np.array([-t[1], t[0]])
        lg, br = SCHATTEN["bremse_laenge"] / 2, SCHATTEN["bremse_breite"] / 2
        # Gitter 6 x 4, jede Ecke auf dem höchsten Boden an ihrer Stelle + 2 cm (Strecken-Karte 12.12.: an einer
        # Stelle zwei Böden 0 und 30 cm, die ebene Fläche lag unter dem oberen und wirkte nicht; Rampen sind schräg)
        def hoehe(qx, qz):
            i, j = int(round((qx - x0) / st)), int(round((qz - z0) / st))
            best = None
            for di in (0,):
                for dj in (0,):
                    ii, jj = i + di, j + dj
                    if 0 <= ii < H.shape[0] and 0 <= jj < H.shape[1] and np.isfinite(H[ii, jj]):
                        h = float(H[ii, jj])
                        if abs(h - y0) < 150 and (best is None or h > best):
                            best = h
            return (best if best is not None else y0) + 8.0
        A_, B_ = np.linspace(-lg, lg, 6), np.linspace(-br, br, 4)
        G = [[None] * len(B_) for _ in A_]
        for ia, a_ in enumerate(A_):
            for ib, b_ in enumerate(B_):
                qx, qz = np.array([mx, mz]) + t * a_ + nrm * b_
                G[ia][ib] = [round(float(qx), 1), round(hoehe(qx, qz), 1), round(float(qz), 1)]
        for ia in range(len(A_) - 1):
            for ib in range(len(B_) - 1):
                p00, p10, p11, p01 = G[ia][ib], G[ia + 1][ib], G[ia + 1][ib + 1], G[ia][ib + 1]
                out.append([[p00, p11, p10], [p00, p01, p11]])
    return {"typ": 3, "untertyp": 0, "kind": 0, "einheiten": "wie spuren/ (P5R-cm, Boden ohne LIFT)",
            "zweck": "Schatten bremsen (Offroad)", "tris": [t_ for q in out for t_ in q]}


def schatten_meshes(kurs):
    """Schatten-Modelle an schatten_orte(), Blick gegen die Fahrtrichtung (den Fahrern entgegen)"""
    teile, _ = schatten_modell()
    out = []
    for mx, mz, y0, t in schatten_orte(kurs):
        # Modell +z soll auf -t zeigen: Drehung um y
        fz = -t                                   # neue z-Achse (x, z)
        fx = np.array([fz[1], -fz[0]])            # neue x-Achse
        for key, Pm, UVm in teile:
            X = Pm[..., 0] * SCHATTEN["massstab"]
            Y = Pm[..., 1] * SCHATTEN["massstab"]
            Z = Pm[..., 2] * SCHATTEN["massstab"]
            wx = mx + X * fx[0] + Z * fz[0]
            wz = mz + X * fx[1] + Z * fz[1]
            Q = np.stack([wx, Y + y0, wz], -1).reshape(-1, 3)
            n = len(Pm)
            tris = [(3 * j, 3 * j + 1, 3 * j + 2) for j in range(n)]
            out.append((key, False, True, [tuple(q) for q in Q], [tuple(u) for u in UVm.reshape(-1, 2)], tris))
    return out


# Eigene Gleise (Nutzer-Videos 12.12.: zwei Gleise deutlich sichtbar). Die Originalgleise sind dünne Röhren mit
# Tausenden Dreiecken; das Verkleinern machte sie zu Klumpen (Lila: „die Knochen fehlen“). Lage aus den Kacheln
# gemessen (091/210, 094/206): Schienen bei ±220 und ±420 cm, Schwellen ±180..±460.
GLEIS_BAU = {"schienen": (-420.0, -220.0, 220.0, 420.0), "breite": 16.0, "hoehe": 8.0, "schritt": 250.0,
             "schwelle_abstand": 150.0, "schwelle_breite": 24.0, "schwellen": ((-470.0, -170.0), (170.0, 470.0))}
GLEIS_TEX = {"091": "f091_rail", "093": "f093_rail", "094": "f094_bone001"}


def gleis_meshes(kurs, th):
    boden = kollision_boden(50.0)
    x0, z0, st, H = boden

    def h_an(x, z, h_alt):
        i = int(round((x - x0) / st))
        j = int(round((z - z0) / st))
        if 0 <= i < H.shape[0] and 0 <= j < H.shape[1] and np.isfinite(H[i, j]):
            return H[i, j] + 2.0
        return h_alt
    key = GLEIS_TEX[th["feld"]] + "_gleis"
    Q, UV, tris = [], [], []
    SQ, SUV, stris = [], [], []
    for c in kurs:
        if c["t"] == "sack":
            continue
        pf = c["pfad"] or (len(c["seiten"]) == 2 and (lambda a, b: (a, b, c["offen"][a], c["offen"][b]))(
            *sorted(c["seiten"])))
        if not pf:
            continue
        L = mittellinie([dict(c, pfad=pf)], 25.0)
        # Ende der Zelle anhängen (mittellinie lässt den letzten Punkt weg)
        (gx, gz), (ein, aus) = c["zelle"], pf[:2]
        e = np.array([gx, gz], float) * RASTER + np.array(SEITE[aus], float) * RASTER / 2
        L = np.vstack([L, [e[0], e[1], pf[3]]])
        d = np.r_[0, np.cumsum(np.hypot(*np.diff(L[:, :2], axis=0).T))]
        T = np.gradient(L[:, :2], axis=0)
        T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-9
        N = np.stack([-T[:, 1], T[:, 0]], 1)

        def punkt(s_, o):
            # Höhe aus der Gangmitte: seitlich liegen Bahnsteige/Stege, die das Gitter (höchster Boden) anhebt
            i = min(int(np.searchsorted(d, s_)), len(L) - 1)
            x, z = L[i, :2] + N[i] * o
            return x, z, h_an(L[i, 0], L[i, 1], L[i, 2])
        st_ = np.r_[np.arange(0, d[-1], GLEIS_BAU["schritt"]), d[-1]]
        for o in GLEIS_BAU["schienen"]:
            prev = None
            for s_ in st_:
                xl, zl, yl = punkt(s_, o - GLEIS_BAU["breite"] / 2)
                xr, zr, yr = punkt(s_, o + GLEIS_BAU["breite"] / 2)
                # flaches Band knapp über dem Boden (spart Dreiecke; von oben sieht man nur die Oberseite)
                ring = [(xl, yl + GLEIS_BAU["hoehe"], zl), (xr, yr + GLEIS_BAU["hoehe"], zr)]
                if prev is not None:
                    b = len(Q)
                    Q += prev + ring
                    u0, u1 = (s_ - GLEIS_BAU["schritt"]) / 200.0, s_ / 200.0
                    UV += [(u0, 0.0), (u0, 1.0), (u1, 0.0), (u1, 1.0)]
                    tris += [(b, b + 1, b + 3), (b, b + 3, b + 2), (b, b + 3, b + 1), (b, b + 2, b + 3)]
                prev = ring
        for s_ in np.arange(GLEIS_BAU["schwelle_abstand"] / 2, d[-1], GLEIS_BAU["schwelle_abstand"]):
            for a0, a1 in GLEIS_BAU["schwellen"]:
                ecken = []
                for o, ds in ((a0, -1), (a1, -1), (a1, 1), (a0, 1)):
                    x, z, y = punkt(s_ + ds * GLEIS_BAU["schwelle_breite"] / 2, o)
                    ecken.append((x, y - 1.0, z))
                b = len(SQ)
                SQ += ecken
                SUV += [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
                stris += [(b, b + 1, b + 2), (b, b + 2, b + 3), (b, b + 2, b + 1), (b, b + 3, b + 2)]
    return [(key, False, False, Q, UV, tris), ("farbe_schwelle_gleis", False, False, SQ, SUV, stris)]


def thema_bauen(thema, kurs):
    import export_level
    th = THEMEN[thema]
    farbe = tuple(th["farbe"]) + (255,)
    tris_o, tris_k, bilder = [], [], {}
    texquellen = {}
    weg = 0
    # Fahrraum: Mittellinie aller befahrbaren Zellen (Hauptweg + Gabelung). Spieltest 12.12. (Strecken-Karte): CPU
    # blieben in 209 an einem Deko-Objekt („オブジェ“, mitten im Gang, mit Kollision) hängen
    fahr = [dict(c, pfad=c["pfad"] or (lambda a, b: (a, b, c["offen"][a], c["offen"][b]))(*sorted(c["seiten"])))
            for c in kurs if c["t"] != "sack" and (c["pfad"] or len(c["seiten"]) == 2)]
    FL = mittellinie(fahr, 50.0)
    hindernis = 0
    flossen = {}
    wirbel = 0
    meshes, lampen = [], []
    for c, g, tex, art, dz in zell_quellen(kurs, th):
        (gx, gz), t, k, basis = c["zelle"], c["t"], c["k"], c["basis"]
        # benutzte Öffnungen in Kachel-Koordinaten (vor der Drehung)
        offen = {drehen_seite(s_, (4 - k) % 4): KACHELN[t][drehen_seite(s_, (4 - k) % 4)] for s_ in c["seiten"]}
        for n in g["nodes"]:
            low = n["name"].lower()
            if any(low.startswith(s) for s in p5r.SKIP_NODES) or low.startswith("effect") or "shadow" in low:
                continue
            if art == "kachel" and knoten_name(n["name"]) in WIRBEL_KNOTEN:
                continue                       # verwirbelte Schienen nur an den Verzerrungen (Nutzer 12.12.)
            if art == "wirbel" and knoten_name(n["name"]) not in WIRBEL_KNOTEN:
                continue
            if low.startswith(KOLL_WEG):
                continue                       # Wirbel-Schienen ohne Kollision (15.12., KOLL_WEG)
            kol = low.startswith("atari")
            if kol and art != "kachel":
                continue
            for m in n["meshes"]:
                maps = g["mat"].get(m.get("material"), [])
                tn = next((x for bit, x in maps if bit == 20), "") if not kol else "atari"
                key = os.path.splitext(tn)[0].lower()
                if art == "portal":
                    key = verzerrung_bild(bilder, m.get("material") or "", th)
                elif not kol and not key:
                    # Material ohne Textur (schwarze Wände "black", Leuchtlinien "code"): Farbfläche
                    key = "farbe_" + re.sub(r"[^a-z0-9]", "", (m.get("material") or "x").lower())
                    if key not in bilder:
                        from PIL import Image
                        f = FLAECHE.get(key[6:], (90, 90, 90))
                        if f == "thema":
                            f = th["ader"]             # Leuchtadern an den Wänden in der Thema-Farbe
                        bilder[key] = Image.new("RGBA", (8, 8), tuple(f) + (255,))
                elif not kol and DEKO_WEG.search(key):
                    continue
                elif not kol and GRAB.search(key):
                    continue                           # Original-Grabkäfige raus, eigene Aufstellung (grab_meshes)
                elif not kol:
                    texquellen.setdefault(key, (tn, tex))
                    hy = [p5r.apply(n["mtx"], p)[1] for p in m["pos"]]
                    flach = max(hy) - min(hy) < 400.0
                    if GLEIS.search(key) and flach and art == "kachel":
                        # Gleise am Boden: ersetzt durch eigene, schlanke Gleise (gleis_meshes)
                        texquellen.setdefault(GLEIS_TEX[th["feld"]] + "_gleis", (GLEIS_TEX[th["feld"]] + ".dds", tex))
                        continue
                    elif GLEIS.search(key) and art == "kachel" and not knoten_name(n["name"]).startswith(RIPPEN):
                        wirbel += 1                    # hochgewundene Schienen: nur vor dem Farbwechsel (15.12.)
                        continue
                    elif GLEIS.search(key) and knoten_name(n["name"]).startswith(RIPPEN):
                        # Knochen (Rippen neben der Strecke, Nutzer 15.12. „die Knochen nur bei Lila“): eigenes
                        # Budget, im Gesamtbudget blieben von 12 600 nur 156 Dreiecke
                        texquellen.setdefault(key + "_rippe", (tn, tex))
                        key = key + "_rippe"
                P = [p5r.apply(n["mtx"], p) for p in m["pos"]]
                if dz:
                    P = [(x, y, z + dz) for x, y, z in P]
                if not kol and art != "portal":
                    P = boden_angleich(th["feld"], DATEI.get(t, t), P)
                Q = []
                for x, y, z in P:
                    x2, z2 = drehen_xz(x, z, k)
                    Q.append((x2 + gx * RASTER, y + basis, z2 + gz * RASTER))
                UV = m["uv"] or [(0.0, 0.0)] * len(Q)
                tris = []
                for a, b, cc in m["tris"]:
                    if art == "portal":
                        tris.append((a, b, cc))
                        continue
                    if "shadow" in key:
                        # Wurzel-Decals flach am Boden: in Riders deckend schwarz (Lauf umbau1: schwarzes Querband
                        # über den Boden in Rot) -> nur die an den Wänden bleiben
                        v1, v2, v3 = (np.array(P[i], float) for i in (a, b, cc))
                        nn = np.cross(v2 - v1, v3 - v1)
                        if abs(nn[1]) > 0.7 * (np.linalg.norm(nn) + 1e-9):
                            weg += 1
                            continue
                    if kol and t in INNEN_KACHELN and innenwand([P[i] for i in (a, b, cc)]):
                        flossen[t] = flossen.get(t, 0) + 1
                        continue
                    if art == "kachel" and versperrt([P[i] for i in (a, b, cc)], offen):
                        weg += 1
                        continue
                    if im_fahrraum([Q[i] for i in (a, b, cc)], FL) or (
                            not kol and schneidet_fahrhoehe([P[i] for i in (a, b, cc)], [Q[i] for i in (a, b, cc)],
                                                            FL, DATEI.get(t, t))):
                        hindernis += 1
                        continue
                    tris.append((a, b, cc))
                if not tris:
                    continue
                if not kol and "lamp" in low:
                    lampen.append(np.mean(Q, axis=0))
                meshes.append((key, kol, bool(LEUCHT.search(key)) or key.startswith("vz_") or key == "farbe_code", Q, UV, tris))
    # Licht einbacken (Nutzer 12.12. „sieht nicht wirklich nach Mementos aus“: zu hell/pastell). Mementos lebt von
    # Dunkelheit: Boden im Themenlicht, nach oben dunkel, helle Inseln an den Lampen; Leuchtteile bleiben voll hell
    # Kollision zuerst schreiben (13.12., Bauanleitung): gleis_meshes liest die Bodenhöhe aus der roten Kollision
    # (BEZUG_FELD). Beim Bau mit leerer Bibliothek fehlte sie, weil sie erst am Ende dieses Schritts entstand. Die
    # Gleise sind keine Kollision, die Datei ist also dieselbe wie vorher am Ende geschrieben.
    sid = "mementos_kurs_" + thema
    for key, kol, leucht, Q, UV, tris in meshes:
        if kol:
            for a, b, cc in tris:
                tris_k.append((key, 1, 0, tuple((Q[i], UV[i], (255, 255, 255, 255)) for i in (a, b, cc))))
    mk = export_level.write_level(tris_k, ["kollision"], os.path.join(LIBP, sid + "_kollision"), [],
                                  "p5r:mementos_kurs", units="p5r")
    gm = gleis_meshes(kurs, th)
    meshes += gm
    from PIL import Image
    bilder["farbe_schwelle_gleis"] = Image.new("RGBA", (8, 8), (70, 58, 48, 255))
    print("  Gleise: %d + %d Schwellen-Dreiecke" % (len(gm[0][5]), len(gm[1][5])))
    if thema in GRAB_THEMEN:
        gg, (gkey, gquelle) = grab_meshes(kurs, thema, meshes)   # nach den Gleisen: Boden dieser Runde steht
        meshes += gg
        texquellen.setdefault(gkey, gquelle)
    # Schatten nicht mehr als Deko in der Hülle: Nutzer 12.12. „echte Hindernisse mit der Roboter-Logik aus Egg
    # Factory“ -> Objekte 0x1B6C + model_swaps (schatten_objekte)
    LA = np.array(lampen) if lampen else np.zeros((0, 3))
    for key, kol, leucht, Q, UV, tris in meshes:
        if kol:
            continue                                        # schon oben geschrieben
        A = np.array(Q, float)
        if kol or leucht:
            VC = np.full((len(A), 4), 255, np.uint8)
        else:
            VC = licht(A, FL, LA, th, thema, key)
        for a, b, cc in tris:
            tri = tuple((Q[i], UV[i], tuple(int(v) for v in VC[i])) for i in (a, b, cc))
            (tris_k if kol else tris_o).append((key, 1 if kol else 0, 0, tri))
    for key, (tn, tex) in texquellen.items():
        if key in bilder:
            continue
        d = tex.get(tn.lower())
        if d and len(d) > 300:
            bilder[key] = p5r.dds_image(d)
    print("  %d Flächen vor benutzten Öffnungen entfernt (Sackgassen-Abschlüsse 206/204)" % weg)
    print("  %d Flächen aus dem Fahrraum entfernt (Hindernisse im Gang)" % hindernis)
    print("  senkrechte Kollision innerhalb der Seitenwände entfernt: %s" % flossen)
    print("  %d Wirbel-Teile (hochgewundene Schienen) außerhalb der Verzerrung weggelassen" % wirbel)
    tris_o = [t for t in tris_o if t[0] in bilder]          # ohne Textur zeichnet das Original nichts Sichtbares
    mo = export_level.write_level(tris_o, ["sichtbar"], os.path.join(LIBP, sid), sorted(bilder.items()),
                                  "p5r:mementos_kurs", units="p5r")
    ixp = os.path.join(LIBP, "index.json")
    ix = json.load(open(ixp)) if os.path.exists(ixp) else {}
    for s, mm in ((sid, mo), (sid + "_kollision", mk)):
        ix[s] = {"id": s, "triangles": mm["triangles"], "materials": len(mm["materials"]), "gruppe": "Mementos Kurs"}
    json.dump(ix, open(ixp, "w"), indent=1)
    print("%s: Optik %d Dreiecke, %d Texturen; Kollision %d" % (sid, mo["triangles"], len(bilder), mk["triangles"]))


def linie_schreiben(kurs):
    L = mittellinie(kurs)
    ring = np.vstack([L[:, [0, 1]], L[:1, [0, 1]]])
    laenge = float(np.linalg.norm(np.diff(ring, axis=0), axis=1).sum())
    os.makedirs(ZIEL, exist_ok=True)              # Zwischenergebnis des Baus, liegt im Streckenordner (13.12.)
    lin = {"punkte": L[:, [0, 1]].round(1).tolist(), "hoehen": L[:, 2].round(1).tolist(), "laenge": laenge}
    json.dump(lin, open(os.path.join(ZIEL, "kurs_linie.json"), "w"))
    cfg = {"titel": "Mementos", "punkte": [[float(L[0, 0]), float(L[0, 1]), "Start"]]}
    json.dump(cfg, open(os.path.join(ZIEL, "kurs.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("Mittellinie: %d Punkte, %.0f cm = %.0f Riders" % (len(L), laenge, laenge / CM_JE_RIDERS))
    return laenge


def strecke_bauen(laenge):
    import build_set3 as s3
    k = {"lib": "_p5r/mementos_kurs_rot", "lib_kol": "_p5r/mementos_kurs_rot",
         "linie_datei": os.path.join(ZIEL, "kurs_linie.json"), "verlauf_datei": os.path.join(ZIEL, "kurs.json"),
         "ordner": ZIEL, "name": "Mementos", "region": 7, "himmel": "nacht", "units": "p5r",
         "ziel": laenge / CM_JE_RIDERS, "rand": 0.05, "ziel_dreiecke": ZIEL_DREIECKE,
         "erzeugt_von": "tools/build_mementos.py"}
    # 15.12. (GameCube-Test, Nutzer: „Schweben“ im kurzen Abschnitt nach oben): Der allgemeine Streckenbau überbrückt
    # Senken bis SENKE_MAX (140 Riders) flach mit einem Band (build_set2.fahrprofil). Die Kreuzung 241 hat eine
    # 2,5 m tiefe Senke -> unsichtbare Brücke (Hauptkarte wird mit Rundenwechsel nicht gezeichnet), Fahrer schwebten
    # über der Senke. Gesichert offline: Spielkollision bis 254 cm über dem sichtbaren Boden, nur in Zelle 4,4.
    # Für Mementos keine Senkenbrücken: nur hier im Bauprozess, build_set2 selbst bleibt unverändert.
    import build_set2 as s2
    alt = s2.SENKE_MAX
    s2.SENKE_MAX = 0.0
    try:
        s3.bauen(k)
    finally:
        s2.SENKE_MAX = alt


# Rundenwechsel (Mechanik wie Digital Dimension, boost/docs/WISSEN.md "Rundenwechsel"): der Spurzähler startet
# bei 1 und springt, sobald der Führende die Typ-12-Zone verlässt. Zone direkt hinter der Startlinie ->
# Spur 1 nur im Countdown, Runde 1 = Spur 2, Runde 2 = Spur 3, Runde 3 = Spur 1.
# Zone in der Verzerrung vor dem Ziel: Countdown + Runde 1 = Spur 1, jede Zieldurchfahrt schaltet weiter
SPUREN = {"1": "rot", "2": "gruen", "3": "lila"}
# Dreiecke je Hülle (gezeichnet wird immer nur eine): Lila braucht mehr für Knochen und Bögen (Test 12.12.: bei
# 16k zerfielen die Knochen)
SPUR_ZIEL = {"rot": 30000, "gruen": 35200, "lila": 43000}   # 15.12. +Grabsteine; Lila: Bögen weg, Rippen eigen   # je Kamera nur eine Hülle; Hauptkarte leer
# Knochenbögen eigenes Teilbudget (Spieltest 12.12.: ungedeckelt fraßen sie 26k von 30k, Wände/Boden zerfielen in
# große rote/schwarze Splitter)
BOGEN_ZIEL = 8000      # 15.12.: Bögen waren die Wirbel in F094/209, entfallen (Schlüssel _bogen bleibt leer)
# Grabsteine eigenes Teilbudget (5 Geraden x 2 Käfige = 5160 Dreiecke, gemessen 15.12.): ganz, ohne Verkleinern
GRAB_ZIEL = 6000          # 15.12. abends: eigene Grabplatten, ~80 x 60 Dreiecke
RIPPEN_ZIEL = 6000         # Rippen obj_bone_base (F094, 12 600 Dreiecke in 230/241)
# Gleise eigenes Teilbudget (Nutzer 12.12. „die Knochen fehlen“: Knochengleise zerfielen im Gesamtbudget)
BODEN_ZIEL = {"rot": 5000, "gruen": 5000, "lila": 7000}
GLEIS_ZIEL = {"rot": 20000, "gruen": 20000, "lila": 20000}     # eigene Gleise: praktisch nie verkleinert
ZONE_PUNKTE = None                # aus PORTAL_ZELLE berechnet (Routenpunkte an Ein- und Ausgang der Zelle)


def kollision_boden(schritt=100.0):
    """Bodenhöhe der Strecken-Kollision (roter Satz, Welt) auf einem Gitter: (x0, z0, schritt, H)"""
    import build_mkdd as bm
    m, P, C, UV, M = bm.level_lesen(os.path.join(LIBP, "mementos_kurs_%s_kollision" % next(
        t for t, v in THEMEN.items() if v["feld"] == BEZUG_FELD)))
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    fl = P[n[:, 1] / (np.linalg.norm(n, axis=1) + 1e-9) > 0.5]
    x0, z0 = fl[:, :, 0].min(), fl[:, :, 2].min()
    gx = np.arange(x0, fl[:, :, 0].max() + 1, schritt)
    gz = np.arange(z0, fl[:, :, 2].max() + 1, schritt)
    H = np.full((len(gx), len(gz)), np.nan)
    for Q in fl:
        ii = np.nonzero((gx >= Q[:, 0].min()) & (gx <= Q[:, 0].max()))[0]
        jj = np.nonzero((gz >= Q[:, 2].min()) & (gz <= Q[:, 2].max()))[0]
        if not len(ii) or not len(jj):
            continue
        X, Z = np.meshgrid(gx[ii], gz[jj], indexing="ij")
        (a1, y1, c1), (a2, y2, c2), (a3, y3, c3) = Q
        d = (c2 - c3) * (a1 - a3) + (a3 - a2) * (c1 - c3)
        if abs(d) < 1e-9:
            continue
        a = ((c2 - c3) * (X - a3) + (a3 - a2) * (Z - c3)) / d
        b = ((c3 - c1) * (X - a3) + (a1 - a3) * (Z - c3)) / d
        c = 1 - a - b
        inn = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6)
        y = a * y1 + b * y2 + c * y3
        sub = H[np.ix_(ii, jj)]
        H[np.ix_(ii, jj)] = np.where(inn & (np.isnan(sub) | (y > sub)), y, sub)
    return x0, z0, schritt, H


def fahrband_frei(P, FL, boden, breite=400.0):
    """False für Dreiecke nahe der Fahrlinie, die vom Boden (< +60 cm) in die Fahrhöhe (> +100 cm) reichen"""
    x0, z0, s, H = boden
    V = P.reshape(-1, 3)
    i = np.clip(np.round((V[:, 0] - x0) / s).astype(int), 0, H.shape[0] - 1)
    j = np.clip(np.round((V[:, 2] - z0) / s).astype(int), 0, H.shape[1] - 1)
    dh = (V[:, 1] - H[i, j]).reshape(-1, 3)
    c = P.mean(1)
    D = np.full(len(c), np.inf)
    for k in range(0, len(c), 4000):
        cc = c[k:k + 4000]
        D[k:k + 4000] = np.hypot(cc[:, None, 0] - FL[None, :, 0], cc[:, None, 2] - FL[None, :, 1]).min(1)
    weg = (D < breite) & np.isfinite(dh).all(1) & (dh.min(1) < 60) & (dh.max(1) > 100)
    return ~weg


def portal_zone(route):
    """Routenpunkte am Ein- und Ausgang der Verzerrungs-Zelle -> {"sub0", "sub1"}"""
    import build_mkdd as bm
    kurs = kurs_loesen()
    c = next(c for c in kurs if c["zelle"] == PORTAL_ZELLE)
    ein, aus = c["pfad"][:2]
    mitte = np.array(PORTAL_ZELLE, float) * RASTER
    pe = mitte + np.array(SEITE[ein], float) * RASTER / 2
    pa = mitte + np.array(SEITE[aus], float) * RASTER / 2
    R = np.array([q["p"] for q in route["points"]], float)
    i0 = int(np.hypot(R[:, 0] - pe[0], R[:, 2] - pe[1]).argmin())
    i1 = int(np.hypot(R[:, 0] - pa[0], R[:, 2] - pa[1]).argmin())
    # 13.12. (Nutzer: „Der kommt nicht während man durch die Verzerrung fährt, sondern später“): Das Spiel schaltet,
    # wenn der Führende Sub 1 durchfährt UND niemand mehr zwischen Sub 0 und Sub 1 ist. Mit der ganzen Zelle als
    # Zone (Ein- bis Ausgang, ~3500 cm) kam der Wechsel erst ~2000 cm hinter der Verzerrung, mit Nachzüglern noch
    # später. Jetzt: Sub 1 am Punkt der Verzerrung (Zellmitte), Sub 0 einen Punkt davor (~500 cm) -> Wechsel beim
    # Hineinfahren, Wartezeit auf Nachzügler höchstens dieses kurze Stück.
    im = int(np.hypot(R[:, 0] - mitte[0], R[:, 2] - mitte[1]).argmin())
    n = len(R)
    vor = (im - 1) % n if (i1 - i0) % n > 0 else (im + 1) % n           # Punkt davor in Fahrtrichtung
    return {"sub0": vor, "sub1": im}


def spuren_bauen():
    """Je Thema eine verkleinerte Hülle in strecken/mementos/spuren/<thema> (gleiche Koordinaten und Einheiten
    wie die Optik der Strecke) + Block "rundenwechsel" in route.json. Die Hauptkarte der Strecke bleibt rot
    (Editor, Fassung ohne Wechsel)."""
    import build_mkdd as bm
    import export_level
    import verkleinern
    from PIL import Image
    out = ZIEL
    rp = os.path.join(out, "route.json")
    route = json.load(open(rp, encoding="utf-8"))
    anker = np.array([q["p"] for q in route["points"]], float)
    anker[:, 1] -= bm.LIFT
    fahr = [dict(c, pfad=c["pfad"] or (lambda a, b: (a, b, c["offen"][a], c["offen"][b]))(*sorted(c["seiten"])))
            for c in kurs_loesen() if c["t"] != "sack" and (c["pfad"] or len(c["seiten"]) == 2)]
    FLs = mittellinie(fahr, 50.0)
    boden = kollision_boden()
    for thema in sorted(set(SPUREN.values())):
        lib = os.path.join(LIBP, "mementos_kurs_" + thema)
        if not os.path.exists(os.path.join(lib, "level.json")):
            print("Spur %s: Thema noch nicht gebaut (python tools/build_mementos.py %s)" % (thema, thema))
            continue
        m, P, C, UV, M = bm.level_lesen(lib)
        tx = [x["texture"] for x in m["materials"]] or [""]
        vz = np.array([t.startswith("vz_") for t in tx])[M]
        ip = np.nonzero(vz)[0]
        teile, rest = [], ~vz
        # Boden in Gangnähe eigenes Teilbudget (Lauf look2: in Lila fehlte nach dem Verkleinern der Boden in
        # Zelle 6,1 und an der Startgeraden -> Fahrer über Schwarz). Boden = flach (ny > 0,8), bis 40 cm am
        # Kollisionsboden, bis 700 cm von der Linie
        x0_, z0_, st_, H_ = boden
        nn = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        flach = np.abs(nn[:, 1]) > 0.8 * (np.linalg.norm(nn, axis=1) + 1e-9)
        cc = P.mean(1)
        ii_ = np.clip(np.round((cc[:, 0] - x0_) / st_).astype(int), 0, H_.shape[0] - 1)
        jj_ = np.clip(np.round((cc[:, 2] - z0_) / st_).astype(int), 0, H_.shape[1] - 1)
        hb = H_[ii_, jj_]
        nah = np.full(len(cc), np.inf)
        for k_ in range(0, len(cc), 4000):
            c_ = cc[k_:k_ + 4000]
            nah[k_:k_ + 4000] = np.hypot(c_[:, None, 0] - FLs[None, :, 0], c_[:, None, 2] - FLs[None, :, 1]).min(1)
        bodenmaske = flach & np.isfinite(hb) & (np.abs(cc[:, 1] - hb) < 40) & (nah < 700) & rest
        bodenmaske &= ~np.array([t.endswith(("_gleis", "_bogen", "_grab", "_rippe")) for t in tx])[M]
        for endung, budget in (("_bogen", BOGEN_ZIEL), ("_grab", GRAB_ZIEL), ("_rippe", RIPPEN_ZIEL), ("_gleis", GLEIS_ZIEL[thema]),
                               ("#boden", BODEN_ZIEL[thema])):
            if endung == "#boden":
                sel = bodenmaske & rest
            else:
                sel = np.array([t.endswith(endung) for t in tx])[M] & rest
            rest &= ~sel
            ii = np.nonzero(sel)[0]
            if len(ii) > budget:
                Pi, wi = verkleinern.reduzieren(P[ii], budget, anker=anker[::3], extra=M[ii])
                ii = ii[wi]
            else:
                Pi = P[ii]
            teile.append((ii, Pi))
        ir = np.nonzero(rest)[0]
        fest = sum(len(ii) for ii, _ in teile) + len(ip)
        Pr, w = verkleinern.reduzieren(P[ir], max(2000, SPUR_ZIEL[thema] - fest), anker=anker[::3], extra=M[ir])
        wahl = np.concatenate([ip] + [ii for ii, _ in teile] + [ir[w]])
        Pn = np.concatenate([P[ip]] + [Pi for _, Pi in teile] + [Pr])
        C, UV, M = C[wahl], UV[wahl], M[wahl]
        # Verkleinern verschmilzt Punkte: neue große Dreiecke können schräg durch die Fahrhöhe laufen (Spieltest
        # 12.12. Lauf licht2: Sonic halb in einer lila Platte an der Kreuzung) -> danach noch einmal freiräumen
        frei = fahrband_frei(Pn, FLs, boden) | np.array(
            [m["materials"][mi]["texture"].startswith("vz_") for mi in M])
        print("  Spur %s: %d Dreiecke aus der Fahrhöhe entfernt (%s)" % (
            thema, (~frei).sum(), ", ".join("%s %d" % (m["materials"][mi]["texture"], k) for mi, k in
                                             zip(*np.unique(M[~frei], return_counts=True)))))
        Pn, C, UV, M = Pn[frei], C[frei], UV[frei], M[frei]
        parts, images = [], []
        for mi, x in enumerate(m["materials"]):
            sel = M == mi
            if not sel.any() or not x.get("file"):
                continue
            name = ("x_" + thema[0] + "_" + x["texture"])[:31]
            parts.append((name, 0, Pn[sel], UV[sel], C[sel]))
            images.append((name, Image.open(os.path.join(lib, x["file"]))))
        ziel = os.path.join(out, "spuren", thema)
        meta = export_level.write_level_np(parts, ["optik"], ziel, images, "p5r:mementos_kurs_" + thema, "p5r")
        print("Spur-Hülle %s: %d -> %d Dreiecke, %d Texturen" % (thema, len(P), meta["triangles"], len(images)))
    n = len(route["points"])
    route["rundenwechsel"] = {
        "art": "digital_dimension",
        "spuren": {s_: "spuren/" + t for s_, t in SPUREN.items()},
        "hauptkarte_ohne": True,        # mit Wechsel: Optik der Hauptkarte weglassen, nur die Hüllen zeichnen
        "zone": portal_zone(route),
        "hinweis": "Startwert Spur 1 (Countdown + Runde 1, rot), Zone kurz vor bis an die Verzerrung (Wechsel beim "
                   "Hineinfahren): "
                   "Runde 2 = Spur 2 (grün), Runde 3 = Spur 3 (lila). Exporter: 0x6C-Karte Knoten 3/4/5, "
                   "Kollision Typ 12 Sub 0/1, siehe boost/docs/WISSEN.md",
    }
    # Bremsflächen entfallen (Nutzer 12.12.: Schatten als Roboter-Hindernisse statt Offroad)
    route.pop("kollision_zusatz", None)
    # 12.12. 21:50 (Strecken-Karte, Gegenproben): mit 0x1B6C-Objekten lädt 7-5 nicht, auch ohne Modelltausch;
    # ohne sie lädt es. Bis die Ursache klar ist, nur auf Wunsch (MEMENTOS_SCHATTEN=1)
    # 13.12.: Ursache gefunden (Stufe 7 belegt die gsStObj-Felder der Roboter), patches_us COLDROBO_WORDS leitet
    # 0x1CFC um; im Spiel geladen (Strecken-Karte). Abschalten mit MEMENTOS_SCHATTEN=0
    # 13.12. abends: mit Portalbuchstabe 'B' im Export (Rundenwechsel) sind Schatten, Ringe und Boxen im Spiel
    # sichtbar (Strecken-Karte, test_roboter_1b6c, 2 Runden, im Ziel). Daher Standard an; MEMENTOS_SCHATTEN=0 aus.
    if os.environ.get("MEMENTOS_SCHATTEN", "1") == "1":
        so, sw = schatten_objekte(kurs_loesen(), boden)
    else:
        so, sw = [], None
    route["objects"] = [o for o in route.get("objects", []) if not o.get("mementos_schatten")] + so
    route["model_swaps"] = [x for x in route.get("model_swaps", []) if x.get("type") not in (0x1B6C, 0x1CFC)] + ([sw] if sw else [])
    if not route["model_swaps"]:
        route.pop("model_swaps")
    json.dump(route, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    print("route.json: Block rundenwechsel + %d Schatten-Objekte + model_swaps geschrieben" % len(so))


def bibliothek_bauen():
    """Bibliotheksteile aus den eingelesenen P5R-Dateien (strecken/_p5r/roh): drei Farben (Optik + Kollision) und
    das Schattenmodell. Läuft nach tools/p5r.py einlesen; der Streckenbau liest sie nur."""
    kurs = kurs_loesen()
    for th in THEMEN:
        thema_bauen(th, kurs)
    mats, n = schatten_bibliothek()
    print("schatten_sym900: %d Dreiecke, %d Texturen" % (n, len(mats)))


def bibliothek_fehlt():
    teile = ["mementos_kurs_" + t for t in THEMEN] + ["mementos_kurs_%s_kollision" % t for t in THEMEN]
    return [t for t in teile + ["schatten_sym900"] if not os.path.exists(os.path.join(LIBP, t, "level.json"))]


def bauen(name="mementos", ziel_ordner=None, eingaben_ordner=None):
    """Einheitlicher Bauaufruf (tools/bauweg.py, Plan Bauanleitung): Strecke + drei Hüllen + route.json nach
    ziel_ordner (Standard strecken/mementos). Liest nur die Bibliothek strecken/_p5r und eingaben_ordner; setzt
    strecken/mementos nicht voraus."""
    import bauweg
    global ZIEL
    if name != "mementos":
        raise SystemExit("build_mementos kennt nur die Strecke mementos")
    fehlt = bibliothek_fehlt()
    if fehlt:
        raise SystemExit("Bibliothek unvollständig (%s): erst Persona 5 Royal einlesen bzw. "
                         "python tools/build_mementos.py --bibliothek" % ", ".join(fehlt))
    alt = ZIEL
    if ziel_ordner and not eingaben_ordner and not os.path.isdir(alt):
        ziel = os.path.abspath(ziel_ordner)               # keine Mementos-Strecke im Projekt: frisch bauen
        os.makedirs(ziel, exist_ok=True)
    else:
        ziel = bauweg.ziel_vorbereiten("mementos", ziel_ordner, eingaben_ordner)
    ZIEL = ziel
    try:
        kurs = kurs_loesen()
        laenge = linie_schreiben(kurs)
        strecke_bauen(laenge)
        spuren_bauen()
    finally:
        ZIEL = alt
    return ziel


def main():
    args = sys.argv[1:]
    if "--bibliothek" in args:
        bibliothek_bauen()
        return
    if "--ziel" in args or "--eingaben" in args:
        import bauweg
        namen, ziel, eingaben = bauweg.cli(args if not args[0].startswith("--") else ["mementos"] + args)
        bauen(namen[0], ziel, eingaben)
        return
    kurs = kurs_loesen()
    for c in kurs:
        p_ = c["pfad"]
        print("  Zelle %3d,%3d: %-4s gedreht %3d, Basis %4.0f, offen %s%s" % (
            c["zelle"][0], c["zelle"][1], c["t"], c["k"] * 90, c["basis"], "".join(sorted(c["seiten"])),
            ", Weg %s->%s %4.0f->%4.0f" % p_ if p_ else ""))
    laenge = linie_schreiben(kurs)
    themen = [a for a in args if a in THEMEN] or ([] if any(a.startswith("--") for a in args) else list(THEMEN))
    for th in themen:
        thema_bauen(th, kurs)
    if "--strecke" in args:
        strecke_bauen(laenge)
    if "--strecke" in args or "--spuren" in args:
        spuren_bauen()


if __name__ == "__main__":
    main()
