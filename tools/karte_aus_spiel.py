"""BOOST: a Riders track with a game place as its base ("Karte aus einem Spiel", user 2026-12-09:
"wir brauchen für Boost die Möglichkeit, direkt eine Map aus einem Spiel als Basis zu importieren").

Any place of the library (strecken/_<game>/), not only places with their own driving line (those keep
tools/build_import.py). The author sets waypoints on a top view, this tool follows the ground between them
(heights, steep parts, gaps, water, steps), scales the lap to Riders size and builds the track the same way as
the showcase tracks (tools/build_set3.py: look of the place, invisible floor along the course, rings, item
boxes, ramps, air refill).

    python tools/karte_aus_spiel.py orte [<spiel>] [--suche <text>]        list places
    python tools/karte_aus_spiel.py bild <spiel> <ort>                      top view (work/karte_aus_spiel/)
    python tools/karte_aus_spiel.py pruefen <verlauf.json>                  check waypoints, profile picture
    python tools/karte_aus_spiel.py anlegen <verlauf.json> "<Name>" <ordner> [region]
    python tools/karte_aus_spiel.py <ordner>                                rebuild (BOOST "Neu bauen")

verlauf.json: {"spiel": "tww", "ort": "res_Stage_sea_Room11", "punkte": [[x, z, "Text"], ...], "offen": false,
"wasser": 0.0 | null, "ziel": 3600, "himmel": "tag"}. The track folder keeps spiel_quelle.json (game, place,
waypoints) - the recipe only names the place, the game data come from the receiver's own copy.
"""
import json
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")
AUS = os.path.join(ROOT, "work", "karte_aus_spiel")
QUELLE = "spiel_quelle.json"
SCHRITT = 20.0              # sample step along the waypoint spline (source units, scaled by the place size)
ZIEL = 3600.0               # Riders units per lap (showcase tracks)
STUFE = 0.04                # a height jump above this share of the lap length counts as a step / edge
BODEN_NY = 0.45
OHNE_BODEN = r"(tree|leaf|ki_|kusa|grass|water|wasser|nami|umi|sky|cloud|kumo|shadow|kage|light|glow|ef_)"

SPIELE = {"tww": "The Legend of Zelda: The Wind Waker", "tp": "The Legend of Zelda: Twilight Princess",
          "oot": "Zelda: Ocarina of Time (N64)", "mm": "Zelda: Majora's Mask (N64)", "sms": "Super Mario Sunshine",
          "mkdd": "Mario Kart: Double Dash!!", "heroes": "Sonic Heroes", "shadow": "Shadow the Hedgehog",
          "sa2b": "Sonic Adventure 2 Battle", "sadx": "Sonic Adventure DX", "riders": "Sonic Riders",
          "gens": "Sonic Generations", "slw": "Sonic Lost World", "shadowgens": "Shadow Generations"}


# ------------------------------------------------------------------ places
def _spiel_namen():
    namen = dict(SPIELE)
    w = os.path.join(LIB, "weitere_spiele.json")
    if os.path.exists(w):
        for k, v in json.load(open(w, encoding="utf-8")).items():
            namen[k] = v.get("name", k)
    return namen


def _stamm(lid):
    """look id -> place stem: Wind Waker 'res_Stage_sea_Room11_model1' -> 'res_Stage_sea_Room11'"""
    return re.sub(r"_model\d*$", "", lid)


def orte(spiel=None, suche=None, min_dreiecke=800):
    """[{spiel, ort, name, teile, kollision, dreiecke}] - one entry per place; look parts of a place (Wind Waker
    room models 'model', 'model1', ...) are grouped, the collision found by name"""
    namen = _spiel_namen()
    out = []
    for d in sorted(os.listdir(LIB)):
        if not d.startswith("_") or not os.path.exists(os.path.join(LIB, d, "index.json")):
            continue
        key = d[1:]
        if spiel and key != spiel:
            continue
        idx = json.load(open(os.path.join(LIB, d, "index.json"), encoding="utf-8"))
        kol = {k[:-len("_kollision")]: v.get("triangles", 0) for k, v in idx.items() if k.endswith("_kollision")}
        gruppen = {}
        for lid, v in idx.items():
            if lid.endswith("_kollision") or not os.path.exists(os.path.join(LIB, d, lid, "level.json")):
                continue
            gruppen.setdefault(_stamm(lid), []).append((lid, int(v.get("triangles", 0))))
        for stamm, teile in gruppen.items():
            n = sum(t for _l, t in teile)
            if n < min_dreiecke:
                continue
            kand = [k for k in kol if k == stamm or k.startswith(stamm + "_") or k in [l for l, _t in teile]]
            kid = max(kand, key=lambda k: kol[k]) if kand else None
            text = "%s · %s" % (namen.get(key, key), stamm)
            if suche and suche.lower() not in text.lower():
                continue
            out.append({"spiel": key, "ort": stamm, "name": text, "teile": sorted(l for l, _t in teile),
                        "kollision": kid, "dreiecke": n})
    return out


def ort(spiel, stamm):
    for o in orte(spiel, min_dreiecke=0):
        if o["ort"] == stamm:
            return o
    raise ValueError("Ort %s/%s nicht in der Bibliothek" % (spiel, stamm))


def versatz(o):
    """offset look -> collision. Wind Waker's sea rooms: models in room space, the collision in world space
    (7 x 7 grid of 100 000 units, room n at ((n-1) % 7 - 3, (n-1) // 7 - 3) * 100 000; checked 2026-12-09 for
    Windfall = room 11 and Outset = room 44). Others: the bounding box centres of look and collision when they
    lie far apart."""
    m = re.match(r"res_Stage_sea_Room(\d+)$", o["ort"]) if o["spiel"] == "tww" else None
    if m:
        n = int(m.group(1)) - 1
        return np.array([(n % 7 - 3) * 100000.0, 0.0, (n // 7 - 3) * 100000.0])
    if not o["kollision"]:
        return np.zeros(3)
    import build_mkdd as bm
    K = bm.level_lesen(os.path.join(LIB, "_" + o["spiel"], o["kollision"] + "_kollision"))[1].reshape(-1, 3)
    L = np.concatenate([bm.level_lesen(os.path.join(LIB, "_" + o["spiel"], t))[1].reshape(-1, 3) for t in o["teile"]])
    ck, cl = np.median(K, 0), np.median(L, 0)
    groesse = float(np.percentile(K, 95, 0).max() - np.percentile(K, 5, 0).min())
    d = ck - cl
    return d if float(np.linalg.norm(d[[0, 2]])) > 0.5 * max(groesse, 1.0) else np.zeros(3)


def optik_bibliothek(o):
    """library id of the place's look (several parts or an offset look -> one level '<stem>_verbund' in the
    collision's coordinates)"""
    off = versatz(o)
    if len(o["teile"]) == 1 and not off.any():
        return "_%s/%s" % (o["spiel"], o["teile"][0])
    import build_mkdd as bm
    import build_set3
    name = "_%s/%s_verbund" % (o["spiel"], o["ort"])
    out = os.path.join(LIB, name)
    if os.path.exists(os.path.join(out, "level.json")):
        return name
    Ps, Cs, UVs, Ms, mats, idx = [], [], [], [], [], {}
    for lid in o["teile"]:
        d = os.path.join(LIB, "_" + o["spiel"], lid)
        m, P, C, UV, M = bm.level_lesen(d)
        for x in m["materials"]:
            if x["texture"] not in idx:
                idx[x["texture"]] = len(mats)
                f = x.get("file")
                mats.append(dict(x, file=os.path.relpath(os.path.join(d, f), out).replace("\\", "/") if f else None))
        Ps.append(P)
        Cs.append(C)
        UVs.append(UV)
        Ms.append(np.array([idx[m["materials"][i]["texture"]] for i in M], np.int64))
    P, C, UV, M = np.concatenate(Ps), np.concatenate(Cs), np.concatenate(UVs), np.concatenate(Ms)
    P = P + off
    teile = [(mi, np.nonzero(M == mi)[0]) for mi in range(len(mats)) if (M == mi).any()]
    build_set3._schreiben_bibliothek(out, mats, teile, P, UV, C)
    return name


# ------------------------------------------------------------------ floor of a place
class Boden:
    """floor triangles of a place (its collision, else the look without trees / water / effects)"""

    def __init__(self, o, max_dreieck=20000.0):
        import build_mkdd as bm
        if o["kollision"]:
            K = bm.level_lesen(os.path.join(LIB, "_" + o["spiel"], o["kollision"] + "_kollision"))[1]
        else:
            m, P, _c, _u, M = bm.level_lesen(os.path.join(LIB, optik_bibliothek(o)))
            rx = re.compile(OHNE_BODEN, re.I)
            weg = np.array([bool(rx.search((x.get("texture") or "").split("__")[-1])) for x in m["materials"]])
            K = P[~weg[M]] if len(weg) else P
        K = np.asarray(K, np.float64)
        ext = K.max(1) - K.min(1)
        K = K[ext[:, [0, 2]].max(1) < max_dreieck]        # sea floors / skyboxes of giant triangles
        nr = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
        ny = np.abs(nr[:, 1]) / (np.linalg.norm(nr, axis=1) + 1e-12)
        self.alle, self.boden, self.wand = K, K[ny > BODEN_NY], K[ny <= BODEN_NY]
        T = self.boden
        self.a, self.lo, self.hi = T[:, 0], T.min(1), T.max(1)
        self.v0, self.v1 = T[:, 2, [0, 2]] - T[:, 0, [0, 2]], T[:, 1, [0, 2]] - T[:, 0, [0, 2]]

    def hoehen(self, x, z):
        m = (self.lo[:, 0] <= x) & (x <= self.hi[:, 0]) & (self.lo[:, 2] <= z) & (z <= self.hi[:, 2])
        if not m.any():
            return np.zeros(0)
        a, v0, v1 = self.a[m], self.v0[m], self.v1[m]
        T = self.boden[m]
        v2 = np.array([x, z]) - a[:, [0, 2]]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        d02, d12 = (v0 * v2).sum(1), (v1 * v2).sum(1)
        den = d00 * d11 - d01 * d01
        den[den == 0] = 1e-12
        u, v = (d11 * d02 - d01 * d12) / den, (d00 * d12 - d01 * d02) / den
        ok = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4)
        h = T[:, 0, 1] + u * (T[:, 2, 1] - T[:, 0, 1]) + v * (T[:, 1, 1] - T[:, 0, 1])
        return h[ok]


# ------------------------------------------------------------------ top view
def _farbe(t):
    t = min(max(t, 0.0), 1.0)
    return (int(40 + 200 * t), int(90 + 120 * (1 - abs(t - .55) * 1.8)), int(210 - 170 * t))


def bild(spiel, stamm, breite=1200, neu=False):
    """top view of the place's floor coloured by height, walls dark; json beside it maps pixels <-> world
    (x = (px - rand) / s + x0, z = (py - rand) / s + z0)"""
    from PIL import Image, ImageDraw
    os.makedirs(AUS, exist_ok=True)
    stem = os.path.join(AUS, "%s__%s" % (spiel, stamm))
    if not neu and os.path.exists(stem + ".png") and os.path.exists(stem + ".json"):
        return stem + ".png", json.load(open(stem + ".json"))
    o = ort(spiel, stamm)
    B = Boden(o)
    xz = B.alle[:, :, [0, 2]].reshape(-1, 2)
    lo, hi = np.percentile(xz, 0.5, axis=0), np.percentile(xz, 99.5, axis=0)
    span = hi - lo
    lo, hi = lo - span * 0.04, hi + span * 0.04
    rand = 20
    s = (breite - 2 * rand) / float((hi - lo).max())
    W, H = int((hi - lo)[0] * s) + 2 * rand, int((hi - lo)[1] * s) + 2 * rand
    im = Image.new("RGB", (W, H), (14, 16, 30))
    dr = ImageDraw.Draw(im)
    yb = B.boden[:, :, 1].mean(1)
    y0, y1 = (np.percentile(yb, 2), np.percentile(yb, 98)) if len(yb) else (0.0, 1.0)
    P = lambda v: (rand + (v[0] - lo[0]) * s, rand + (v[2] - lo[1]) * s)
    for i in np.argsort(yb):
        dr.polygon([P(v) for v in B.boden[i]], fill=_farbe((yb[i] - y0) / max(y1 - y0, 1e-6)))
    for t in B.wand:
        q = [P(v) for v in t]
        if max(abs(q[0][0] - q[1][0]), abs(q[1][0] - q[2][0]), abs(q[0][1] - q[2][1])) < 300:
            dr.line(q + [q[0]], fill=(30, 30, 40))
    im.save(stem + ".png")
    meta = {"x0": float(lo[0]), "z0": float(lo[1]), "s": float(s), "rand": rand, "breite": W, "hoehe": H,
            "y_min": float(y0), "y_max": float(y1), "kollision": bool(o["kollision"]), "ort": o}
    json.dump(meta, open(stem + ".json", "w"), ensure_ascii=False)
    return stem + ".png", meta


# ------------------------------------------------------------------ waypoints -> line
def spline(W, schritt, offen=False):
    W = np.array(W, float)
    n = len(W)
    out = []
    if offen:
        W = np.vstack([2 * W[0] - W[1], W, 2 * W[-1] - W[-2]])
    for i in (range(1, n) if offen else range(n)):
        if offen:
            p0, p1, p2, p3 = W[i - 1], W[i], W[i + 1], W[i + 2]
        else:
            p0, p1, p2, p3 = W[i - 1], W[i], W[(i + 1) % n], W[(i + 2) % n]
        k = max(int(np.linalg.norm(p2 - p1) / schritt), 1)
        for t in np.arange(k + (1 if offen and i == n - 1 else 0)) / k:
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    return np.array(out)


def pruefen(v, bild_datei=None):
    """v = verlauf dict -> line with heights + findings. Height choice: the floor closest to the previous height
    (within a climb step), water where no land lies above the water level; no floor at all = gap."""
    o = ort(v["spiel"], v["ort"])
    B = Boden(o)
    offen = bool(v.get("offen"))
    W = [p[:2] for p in v["punkte"]]
    if len(W) < 3:
        raise ValueError("Mindestens 3 Wegpunkte setzen.")
    roh = spline(W, 1.0, offen)
    L_roh = float(np.linalg.norm(np.diff(roh if offen else np.vstack([roh, roh[:1]]), axis=0), axis=1).sum())
    schritt = max(L_roh / 1500.0, 1.0)
    R = spline(W, schritt, offen)
    seg = np.linalg.norm(np.diff(R if offen else np.vstack([R, R[:1]]), axis=0), axis=1)
    L = float(seg.sum())
    stufe = max(L * STUFE, 1.0)
    wasser = v.get("wasser")
    H, art = [], []
    prev = None
    for x, z in R:
        hs = B.hoehen(x, z)
        land = hs if wasser is None else hs[hs > wasser + 0.02 * stufe]
        if prev is None:
            prev = float(land.max()) if len(land) else (wasser if wasser is not None else 0.0)
        if len(land):
            nah = land[np.abs(land - prev) <= stufe]
            h = float(nah[np.argmin(np.abs(nah - prev))]) if len(nah) else float(land[np.argmin(np.abs(land - prev))])
            a = "land" if len(nah) else "kante"
        elif wasser is not None:
            h, a = float(wasser), "wasser"
        else:
            h, a = prev, "luecke"
        H.append(h)
        art.append(a)
        prev = h
    H = np.array(H)
    ziel = float(v.get("ziel", ZIEL))
    fak = ziel / L                                      # Riders units per source unit
    steig = np.abs(np.diff(np.append(H, H[-1] if offen else H[0]))) / np.maximum(seg, 1e-6)
    def gruppen(maske):
        g, i = [], 0
        while i < len(maske):
            if maske[i]:
                j = i
                while j + 1 < len(maske) and maske[j + 1]:
                    j += 1
                g.append({"von": i, "bis": j, "x": float(R[(i + j) // 2][0]), "z": float(R[(i + j) // 2][1]),
                          "laenge_riders": round(float(seg[i:j + 1].sum()) * fak, 1)})
                i = j + 1
            else:
                i += 1
        return g
    a = np.array(art)
    befund = {"laenge": L, "faktor": fak, "massstab": round(1.0 / fak, 4), "ziel": ziel,
              "hoehe_min": float(H.min()), "hoehe_max": float(H.max()),
              "hoehenunterschied_riders": round(float(H.max() - H.min()) * fak, 1),
              "luecken": gruppen(a == "luecke"), "kanten": gruppen(a == "kante"),
              "wasser": gruppen(a == "wasser"), "steil": gruppen(steig > 0.35),
              "punkte": len(R)}
    linie = {"punkte": R.tolist(), "hoehen": H.tolist(), "laenge": L, "arten": art}
    if bild_datei:
        _profilbild(v, R, H, art, steig, befund, bild_datei)
    return linie, befund


def _profilbild(v, R, H, art, steig, befund, datei):
    from PIL import Image, ImageDraw, ImageFont
    pfad, meta = bild(v["spiel"], v["ort"])
    im = Image.open(pfad).convert("RGB")
    dr = ImageDraw.Draw(im)
    T = lambda p: (meta["rand"] + (p[0] - meta["x0"]) * meta["s"], meta["rand"] + (p[1] - meta["z0"]) * meta["s"])
    pts = [T(p) for p in R]
    zu = pts if v.get("offen") else pts + [pts[0]]
    dr.line(zu, fill=(0, 0, 0), width=9)
    dr.line(zu, fill=(255, 255, 255), width=5)
    farbe = {"wasser": (0, 220, 255), "luecke": (255, 0, 255), "kante": (255, 40, 40)}
    for i in range(len(pts) - (1 if v.get("offen") else 0)):
        c = farbe.get(art[i]) or ((255, 60, 60) if steig[i] > .35 else (255, 200, 40) if steig[i] > .18 else None)
        if c:
            dr.line([pts[i], pts[(i + 1) % len(pts)]], fill=c, width=7)
    try:
        fk = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        fk = ImageFont.load_default()
    for k, w in enumerate(v["punkte"]):
        p = T(w[:2])
        dr.ellipse([p[0] - 11, p[1] - 11, p[0] + 11, p[1] + 11], fill=(200, 30, 30) if k == 0 else (30, 30, 30),
                   outline="white", width=2)
        dr.text(p, "S" if k == 0 else str(k), font=fk, fill="white", anchor="mm")
        if len(w) > 2 and w[2]:
            dr.text((p[0] + 14, p[1] - 9), w[2], font=fk, fill="white", stroke_width=3, stroke_fill="black")
    PH = 110
    im2 = Image.new("RGB", (im.size[0], im.size[1] + PH), (0, 0, 0))
    im2.paste(im, (0, 0))
    dr = ImageDraw.Draw(im2)
    y0 = im.size[1] + 8
    hs_ = (PH - 40) / max(H.max() - H.min(), 1e-6)
    xs_ = (im.size[0] - 20) / max(len(H) - 1, 1)
    dr.line([(10 + i * xs_, y0 + PH - 40 - (H[i] - H.min()) * hs_) for i in range(len(H))], fill=(120, 220, 120), width=2)
    dr.text((10, im2.size[1] - 22), "Runde %.0f Riders (Maßstab 1/%.2f) · Höhenunterschied %.0f Riders · Lücken %d · "
            "Kanten %d · Wasser %d" % (befund["ziel"], befund["massstab"], befund["hoehenunterschied_riders"],
                                         len(befund["luecken"]), len(befund["kanten"]), len(befund["wasser"])),
            font=fk, fill=(255, 230, 80))
    im2.save(datei)


# ------------------------------------------------------------------ track folder
def konfig(ordner):
    """spiel_quelle.json of a track folder -> build_set3 configuration"""
    d = os.path.join(LIB, ordner)
    q = json.load(open(os.path.join(d, QUELLE), encoding="utf-8"))
    o = ort(q["spiel"], q["ort"])
    k = {"lib": optik_bibliothek(o), "ordner": ordner, "name": q["name"], "region": int(q["region"]),
         "himmel": q.get("himmel", "tag"), "units": q["spiel"][:8], "ziel": float(q.get("ziel", ZIEL)),
         "luecken_band": True, "offen": bool(q.get("offen")), "rand": float(q.get("rand", 0.25)),
         "linie_datei": os.path.join(d, "verlauf_linie.json"), "verlauf_datei": os.path.join(d, "verlauf.json"),
         "fahrten": q.get("fahrten", []), "glatt": q.get("glatt", []), "erzeugt_von": "tools/karte_aus_spiel.py"}
    if o["kollision"]:
        k["lib_kol"] = "_%s/%s" % (q["spiel"], o["kollision"])
        k["kol_roh"] = True
    else:
        k["kol_aus_optik"] = True
        k["boden_optik"] = q.get("ohne_boden", OHNE_BODEN)
    if q.get("wasser") is not None:
        k["wasser_ebene"] = {"y": float(q["wasser"]), "textur": q.get("wasser_textur"),
                             "farbe": q.get("wasser_farbe", [40, 110, 190])}
    for f in ("sky_stage", "sky_replace") + ("nebel_stufe", "licht_stufe", "nebel", "hintergrund"):   # 14.12. sky / fog / light
        if q.get(f):
            k[f] = q[f]
    if q.get("verschiebung"):                  # 14.12.: move the place towards the origin (s16 portal boxes)
        k["verschiebung"] = [float(v) for v in q["verschiebung"]]
    if q.get("ziel_dreiecke"):
        k["ziel_dreiecke"] = int(q["ziel_dreiecke"])
    return k


def anlegen(v, name, ordner, region=None):
    d = os.path.join(LIB, ordner)
    os.makedirs(d, exist_ok=True)
    linie, befund = pruefen(v, os.path.join(d, "verlauf.png"))
    json.dump(linie, open(os.path.join(d, "verlauf_linie.json"), "w"))
    json.dump(v, open(os.path.join(d, "verlauf.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    q = {k: v[k] for k in ("spiel", "ort", "offen", "wasser", "wasser_textur", "ziel", "himmel", "fahrten",
                           "ohne_boden", "ziel_dreiecke", "glatt") if k in v}
    q.update({"name": name, "region": int(region or v.get("region", 1)), "erzeugt_von": "tools/karte_aus_spiel.py"})
    json.dump(q, open(os.path.join(d, QUELLE), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    return befund


def bauen(ordner, ziel_ordner=None, eingaben_ordner=None):
    """ziel_ordner / eingaben_ordner: see tools/bauweg.py (default: strecken/<ordner>)"""
    import bauweg
    import build_set3
    if ziel_ordner or eingaben_ordner:
        ordner = bauweg.ziel_vorbereiten(ordner, ziel_ordner, eingaben_ordner)   # absolute path
    build_set3.bauen(konfig(ordner))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__)
    elif a[0] == "orte":
        s = a[1] if len(a) > 1 and not a[1].startswith("--") else None
        such = a[a.index("--suche") + 1] if "--suche" in a else None
        for o in orte(s, such):
            print("%-10s %-50s %7d Dreiecke  Kollision: %s" % (o["spiel"], o["ort"], o["dreiecke"], o["kollision"] or "-"))
    elif a[0] == "bild":
        print(bild(a[1], a[2], neu=True)[0])
    elif a[0] == "pruefen":
        v = json.load(open(a[1], encoding="utf-8"))
        _l, b = pruefen(v, a[1][:-5] + ".png")
        print(json.dumps({k: b[k] for k in b if k not in ("luecken", "kanten", "wasser", "steil")}, ensure_ascii=False))
        for k in ("luecken", "kanten", "steil"):
            print(k, [(g["von"], round(g["x"]), round(g["z"]), g["laenge_riders"]) for g in b[k]])
        print("wasser", len(b["wasser"]), "Abschnitte,", round(sum(g["laenge_riders"] for g in b["wasser"])), "Riders")
    elif a[0] == "anlegen":
        v = json.load(open(a[1], encoding="utf-8"))
        print(json.dumps(anlegen(v, a[2], a[3], a[4] if len(a) > 4 else None), ensure_ascii=False)[:600])
    else:
        import bauweg
        _namen, _ziel, _eingaben = bauweg.cli(a)
        for n in _namen:
            bauen(n, _ziel, _eingaben)
