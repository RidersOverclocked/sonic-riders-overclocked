"""BOOST: third track set "Showcase" (user 2026-12-06, for the BOOST trailer) - the places without Mario Kart
course data: Gerudo Valley (OoT 3D), City in the Sky (Twilight Princess), City Escape (SA2B), Sand Hill (SADX),
Rooftop Run (Sonic Generations). The Mario Kart places of the set (Toads Fabrik, Pilzschlucht, Music Park)
are built by tools/build_import.py.

    python tools/build_set3.py [gerudo wolkenstadt cityescape sandhill rooftop]

Same way as tools/build_set2.py (look of the place, invisible floor, rideable profile, rings / items /
air refill), plus:
- section tracks ("offen"): City Escape, Sand Hill and Rooftop Run run downhill from A to B (route
  "abschnitte", three sections instead of laps), flat start platform with a run-up behind the gate
- path rides ("fahrten"): Gerudo's climb out of the canyon, the flight between the islands of the City in the
  Sky - no ramps / bridges are built through them
- floor from the look where the game has no collision of its own (Sonic stages; Twilight Princess rooms)
- backdrop walls ("kulisse", user idea 2026-12-06 for Rooftop Run's 3.6 million triangles: "nur 1 oder 2
  Gebäude um die Strecke herum modelliert, der Rest quasi nur eine bemalte Wand"): the look stays as a model
  near the course, everything beyond is rendered from the course line onto walls on both sides
- at most MAT_MAX look textures (the stage slot holds ~70; the rest gets the nearest kept texture by colour)
The course lines are the approved drafts work/verlauf_vorschlaege/s3_<name>_verlauf_linie.json (verlauf.py).
"""
import glob
import json
import os
import re
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_mkdd as bm  # noqa: E402
import build_set2 as s2  # noqa: E402
import export_level  # noqa: E402
import strecke_bauen  # noqa: E402

ROOT = bm.ROOT
LIB = bm.LIB
VERLAUF = s2.VERLAUF
AUSLOESER_ZURUECK = 28.0         # Riders units: 3D-ride trigger centre this far before the path start
HALB = s2.HALB
UNTER = s2.UNTER
MAT_MAX = 56                # look textures kept (slot ~70: rails, rings, ramps, backdrop atlases need room)

STRECKEN = {
    # OoT 3D look, N64 walls; the river surface of the 3DS look is rideable water; ride up the canyon wall
    "gerudo": {"lib": "_3ds_aqep/scene_spot09_0_info_spot09_0_info", "lib_kol": "_oot/szene_5a_gerudo_valley",
               "boden_optik": r"(water|taki|_obj_)", "wasser_optik": r"water", "rand": 0.6,
               "linie": "s3_gerudo", "ordner": "z_gerudo_tal", "name": "Gerudo Valley", "region": 2,
               "himmel": "tag", "units": "oot", "fahrten": [[14, 16]], "ziel": 3600.0, "luecken_band": True},
    # Twilight Princess: all rooms of the City in the Sky as one place (duplicate shells dropped), floor from
    # the look (the room collisions are interiors), flight from the east island to the dome island
    "wolkenstadt": {"lib": "_tp/res_Stage_D_MN07_alle", "verbund_tp": True, "kol_aus_optik": True,
                    "boden_optik": r"(sky|kumo|cloud|ef_|light|glow|shadow)", "rand": 0.35,
                    "linie": "s3_wolkenstadt", "ordner": "tp_stadt_in_den_wolken", "name": "City in the Sky",
                    "region": 6, "himmel": "tag", "units": "tp", "fahrten": [[12, 15]], "ziel": 3600.0, "luecken_band": True,
                    "ziel_dreiecke": 70000, "boden_unverkleinert": True},
    "cityescape": {"lib": "_sa2b/stg13", "kol_aus_optik": True, "boden_optik": r"(^$|tree|ki_|leaf)",
                   "rand": 0.08, "linie": "s3_cityescape", "ordner": "sa2_city_escape", "name": "City Escape",
                   "region": 1, "himmel": "tag", "units": "sa2", "offen": True, "luecken_band": True, "ziel": 9000.0,
                   "ziel_dreiecke": 70000, "start_flach": 40.0},
    "sandhill": {"lib": "_sadx/sboard_0", "kol_aus_optik": True, "boden_optik": r"(^owb$|sdmt)", "rand": 0.15,
                 "linie": "s3_sandhill", "ordner": "sadx_sand_hill", "name": "Sand Hill", "region": 5,
                 "himmel": "tag", "units": "sadx", "offen": True, "luecken_band": True, "ziel": 9000.0},
    # Generations: near the course the look as a model (reduced), beyond it backdrop walls
    # 07.12.: Rooftop Run as a lap around the giant clock tower (user: "eine Rundenbasierte Strecke", spiral up,
    # spring to the top, grind down) - line from tools/rooftop_runde_linie.py; the old section track (A->B
    # through the whole city with backdrop walls) is "rooftop_abschnitt"
    "rooftop": {"lib": "_gens/euc200", "kol_aus_optik": True,
                "boden_optik": r"(far|tree|plant|flower|alleywall|windowall|sky|cloud|topbdhouse|loofwall)",
                "optik_ohne": r"(topbdhouse|farmt|sky|cloud)",
                "linie": "s3_rooftoprunde3d", "ordner": "gens_rooftop_run", "name": "Rooftop Run", "region": 8,
                "himmel": "tag", "units": "gens", "luecken_band": True, "ziel": 3760.0, "ziel_dreiecke": 60000,
                "kol_max": 40000, "band_textur": "yy_road02", "wand_frei": False, "rand": 1.2,
                "kuppel": {"rand": 400.0, "segmente": 8, "px": 256, "hoehe": 512, "teppich": "topbdhouse",
                           "teppich_y": 17.0, "teppich_kachel": 251.0},
                "grind_schiene": {"radius": 1.2, "unter": 1.5, "textur": "grind01"},
                "feder": {"archive": "_gens/models/cmn200", "index": 23, "texmap": "_gens/texmap.json", "game": "gens", "groesse": 6.0}},
    "rooftop_abschnitt": {"lib": "_gens/euc200", "kol_aus_optik": True,
                "boden_optik": r"(far|tree|plant|flower|alleywall|windowall|sky|cloud|topbdhouse)",
                "linie": "s3_rooftoprun", "ordner": "gens_rooftop_run", "name": "Rooftop Run", "region": 8,
                "himmel": "tag", "units": "gens", "offen": True, "luecken_band": True, "ziel": 9000.0, "ziel_dreiecke": 60000, "kol_max": 40000, "band_textur": "yy_road02",
                "waende_optik": True, "wand_weit": 110.0,
                "kulisse": {"abstand": 100.0, "breite": 130.0, "hoehe": 90.0, "px": 128, "atlas": 512,
                            "ohne": r"(sky|cloud)"}},
}


# ------------------------------------------------------------------ places
def tp_verbund(name):
    """all room models of a Twilight Princess stage as one library level (their exterior shells repeat in
    several rooms: identical triangles once); textures stay in the room folders"""
    out = os.path.join(LIB, name)
    if os.path.exists(os.path.join(out, "level.json")):
        return
    basis = name[:-len("_alle")]
    Ps, Cs, UVs, Ms, mats, idx = [], [], [], [], [], {}
    for d in sorted(glob.glob(os.path.join(LIB, basis + "_R*_00_model*"))):
        m, P, C, UV, M = bm.level_lesen(d)
        for mi, x in enumerate(m["materials"]):
            key = x["texture"]
            if key not in idx:
                idx[key] = len(mats)
                f = x.get("file")
                mats.append(dict(x, file=os.path.relpath(os.path.join(d, f), out).replace("\\", "/") if f else None))
        Ps.append(P)
        Cs.append(C)
        UVs.append(UV)
        Ms.append(np.array([idx[m["materials"][i]["texture"]] for i in M], np.int64))
    P, C, UV, M = np.concatenate(Ps), np.concatenate(Cs), np.concatenate(UVs), np.concatenate(Ms)
    _u, first = np.unique(np.concatenate([P.reshape(len(P), 9).round(1), M[:, None]], 1), axis=0, return_index=True)
    sel = np.sort(first)
    print("Stadt in den Wolken: %d Dreiecke aus %d Räumen, %d doppelte weg" % (len(sel), len(Ps), len(P) - len(sel)))
    teile = []
    for mi, x in enumerate(mats):
        w = sel[M[sel] == mi]
        if len(w):
            teile.append((mi, w))
    _schreiben_bibliothek(out, mats, teile, P, UV, C)


def _schreiben_bibliothek(out, mats, teile, P, UV, C):
    """a library level (level.json / level.bin like the import chain) with texture paths kept"""
    os.makedirs(out, exist_ok=True)
    order = np.concatenate([w for _mi, w in teile])
    n = len(order)
    ranges, a = [], 0
    for _mi, w in teile:
        ranges.append([a, len(w)])
        a += len(w)
    Mn = np.concatenate([np.full(len(w), i, np.uint16) for i, (_mi, w) in enumerate(teile)])
    buf = bytearray()
    buf += P[order].astype("<f4").tobytes()
    buf += C[order].astype(np.uint8).tobytes()
    buf += UV[order].astype("<f4").tobytes()
    buf += bytes(2 * n)                                   # layer / flag bytes (look, no collision)
    buf += Mn.astype("<u2").tobytes()
    open(os.path.join(out, "level.bin"), "wb").write(bytes(buf))
    json.dump({"triangles": n, "materials": [mats[mi] for mi, _w in teile], "ranges": ranges},
              open(os.path.join(out, "level.json"), "w"))


# ------------------------------------------------------------------ course line
def offen_mit_hoehe(M3, step):
    """open 3D line -> evenly spaced points in the plane + the line's height as reference"""
    xz = M3[:, [0, 2]]
    seg = np.linalg.norm(np.diff(xz, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = float(cum[-1])
    n = max(2, int(round(total / step)) + 1)
    s = np.linspace(0, total, n)
    pts = np.column_stack([np.interp(s, cum, xz[:, 0]), np.interp(s, cum, xz[:, 1])])
    return pts, np.interp(s, cum, M3[:, 1]), total


GLATT_STEIGUNG = 0.45        # stair surfaces: steepest rise (Riders ramps ~0.53, the game lets riders sink into 0.73)


def fahrt_indizes(lin_punkte, pts, fahrten):
    """approved draft point numbers (verlauf cfg) -> route point index ranges"""
    out = []
    for a, b in fahrten:
        ia = int(np.argmin(np.linalg.norm(pts - np.asarray(lin_punkte[a][:2], float), axis=1)))
        ib = int(np.argmin(np.linalg.norm(pts - np.asarray(lin_punkte[b][:2], float), axis=1)))
        out.append((ia, ib))
    return out


def ride_punkte(route_pts, ia, ib, sc):
    """path ride over route points ia..ib: from the height at ia to the height at ib in an arc"""
    n = len(route_pts)
    idx = list(range(ia, ib + 1)) if ia <= ib else list(range(ia, n)) + list(range(0, ib + 1))
    Q = np.array([route_pts[i]["p"] for i in idx], float)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q[:, [0, 2]], axis=0), axis=1))])
    t = L / max(L[-1], 1e-9)
    y0, y1 = Q[0, 1], Q[-1, 1]
    hub = min(max(L[-1] * 0.12, 30.0 * sc), 120.0 * sc)
    y = y0 + (y1 - y0) * t + hub * 4 * t * (1 - t) + max(0.0, y1 - y0) * 0.15 * np.sin(np.pi * t)
    return idx, [[round(float(q[0]), 2), round(float(h), 2), round(float(q[2]), 2)] for q, h in zip(Q, y)]


# ------------------------------------------------------------------ look
def _im_korridor(T, pts, ref_y, sc, rand=10.0, unten=20.0, oben=15.0):
    """triangles T [n, 3, 3] with a corner (or the centre) within HALB + rand of the line and reaching into the
    height band ref_y - unten .. ref_y + oben at the nearest line point (B4 13.12., Stadt in den Wolken)"""
    lo, hi = T[:, :, 1].min(1), T[:, :, 1].max(1)
    out = np.zeros(len(T), bool)
    R = (HALB + rand) * sc
    for i in range(len(pts)):           # any line point (not only the nearest: floors above each other)
        band = (hi > ref_y[i] - unten * sc) & (lo < ref_y[i] + oben * sc) & ~out
        if not band.any():
            continue
        idx = np.nonzero(band)[0]
        nah = np.zeros(len(idx), bool)
        for c in (T[idx].mean(1), T[idx, 0], T[idx, 1], T[idx, 2]):
            nah |= np.hypot(c[:, 0] - pts[i, 0], c[:, 2] - pts[i, 1]) < R
        out[idx[nah]] = True
    return out


def abstand_linie(X, pts):
    """horizontal distance of points X [n, 2] to the course polyline (sampled) pts [k, 2]"""
    d = np.full(len(X), np.inf)
    for i in range(0, len(pts), 32):
        a = pts[i:i + 32]
        d = np.minimum(d, np.sqrt(((X[:, None, :] - a[None]) ** 2).sum(-1)).min(1))
    return d


def material_grenze(parts, images, grenze):
    """at most `grenze` look textures: the most used stay, every other part takes the kept texture closest in
    average colour (export_seaside._limit_textures does the same, but would also drop backdrop atlases)"""
    bild = dict(images)
    zaehl = {}
    for name, lay, P_, _uv, _c in parts:
        if lay == 0 and name in bild:
            zaehl[name] = zaehl.get(name, 0) + len(P_)
    if len(zaehl) <= grenze:
        return parts, images
    behalten = sorted(zaehl, key=lambda n: -zaehl[n])[:grenze]
    farbe = {n: np.asarray(bild[n].convert("RGB").resize((1, 1)).getpixel((0, 0)), float) for n in zaehl}
    ersatz = {}
    for n in zaehl:
        if n not in behalten:
            ersatz[n] = min(behalten, key=lambda b: float(((farbe[b] - farbe[n]) ** 2).sum()))
    neu = [(ersatz.get(name, name), lay, P_, uv, c) for name, lay, P_, uv, c in parts]
    print("Texturen: %d -> %d (Rest nach Farbe ersetzt)" % (len(zaehl), grenze))
    return neu, [(n, im) for n, im in images if n not in ersatz]


def kulissen(k, m, lib, P, UV, C, M, pts, hs, sc, offen):
    """backdrop walls: every `breite` Riders units a wall on each side, `abstand` from the course line, the
    place beyond it rendered from the course line (perspective of a rider) into one image per wall, packed
    into atlases. -> (parts, images)"""
    import render_preview as rp
    from PIL import Image
    kc = k["kulisse"]
    D, B, H2 = kc["abstand"] * sc, kc["breite"] * sc, kc["hoehe"] * sc
    rx = re.compile(kc.get("ohne", "$^"), re.I)
    namen = [x["texture"] for x in m["materials"]]
    weg = np.array([bool(rx.search(n)) for n in namen])
    sel = ~weg[M]
    # the far place, coarser away from the course (rendering speed)
    Pf, wahl = (P[sel], np.arange(sel.sum()))
    anker = np.column_stack([pts[:, 0], [h for h, _ok in hs], pts[:, 1]])
    import verkleinern
    Pf, wahl = verkleinern.reduzieren(Pf, 450000, anker=anker[::4], extra=M[sel])
    UVf, Cf, Mf = UV[sel][wahl], C[sel][wahl], M[sel][wahl]
    texs = []
    for x in m["materials"]:
        t = None
        if x.get("file"):
            try:
                im = Image.open(os.path.join(lib, x["file"])).convert("RGBA")
                im.thumbnail((64, 64))
                t = np.asarray(im, np.float32)
            except Exception:
                t = None
        texs.append(t)
    cen = Pf.mean(1)
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1) if offen else np.linalg.norm(np.roll(pts, -1, 0) - pts, axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    h_line = np.array([h for h, _ok in hs], float)
    if not offen:
        h_line = np.append(h_line, h_line[0])
        pts_c = np.vstack([pts, pts[:1]])
    else:
        pts_c = pts

    def at(s):
        x = np.interp(s, cum, pts_c[:, 0])
        z = np.interp(s, cum, pts_c[:, 1])
        y = np.interp(s, cum, h_line)
        e = 2.0 * sc
        t = np.array([np.interp(s + e, cum, pts_c[:, 0]) - np.interp(s - e, cum, pts_c[:, 0]),
                      np.interp(s + e, cum, pts_c[:, 1]) - np.interp(s - e, cum, pts_c[:, 1])])
        t /= np.linalg.norm(t) + 1e-9
        return np.array([x, z]), y, t
    px = kc["px"]
    bilder, quads = [], []
    n_w = int(total // B)
    for i in range(n_w):
        s0, s1 = i * B, min((i + 1) * B, total)
        sm = (s0 + s1) / 2
        c, yc, t = at(sm)
        for seite in (-1, 1):
            nrm = np.array([t[1], -t[0]]) * seite                   # + = right of the course
            a0, _y0, t0 = at(s0)
            a1, _y1, t1 = at(s1)
            e0 = a0 + np.array([t0[1], -t0[0]]) * seite * D
            e1 = a1 + np.array([t1[1], -t1[0]]) * seite * D
            sehne = e1 - e0
            if np.dot(sehne, t) <= 0.2 * B:                         # inside of a tight curve: walls overlap
                continue
            wn = np.array([sehne[1], -sehne[0]]) / (np.linalg.norm(sehne) + 1e-9)
            if np.dot(wn, nrm) < 0:
                wn = -wn
            augen_y = yc + 4.0 * sc
            eye = np.array([c[0], augen_y, c[1]])
            d_ebene = float(np.dot(np.array([e0[0] - c[0], e0[1] - c[1]]), wn))
            if d_ebene < D * 0.5:
                continue
            # camera looks straight at the wall: the wall plane is parallel to the image plane
            tg = eye + np.array([wn[0], 0.0, wn[1]])
            r_ = np.cross(np.array([wn[0], 0.0, wn[1]]), [0, 1, 0])
            r_ /= np.linalg.norm(r_)
            xs_ = [float(np.dot(np.array([q[0] - c[0], 0.0, q[1] - c[1]]), r_)) for q in (e0, e1)]
            xmax = max(abs(xs_[0]), abs(xs_[1])) * 1.02
            hpx = int(round(px * H2 / xmax / 2)) * 2
            fov = 2 * np.arctan(xmax / d_ebene)
            # only what lies behind the wall, in front of the camera, within the view
            rel = cen - eye
            vorn = rel[:, 0] * wn[0] + rel[:, 2] * wn[1]
            quer = rel[:, 0] * r_[0] + rel[:, 2] * r_[2]
            w_ = (vorn > d_ebene * 0.98) & (np.abs(quer) < vorn * (xmax / d_ebene) + 30 * sc) & (vorn < 900 * sc)
            if not w_.any():
                continue
            im = rp.raster(Pf[w_], UVf[w_], Cf[w_], Mf[w_], texs, eye, tg, size=(px, hpx), fov=float(fov),
                           near=d_ebene * 0.98, transparent=True)
            if np.asarray(im)[..., 3].mean() < 8:
                continue                                             # nothing behind: no wall
            # wall corners in the plane and their image coordinates (u = x across, v = height)
            y_lo, y_hi = augen_y - H2, augen_y + H2
            # only the rows with content (the skyline is a thin strip; the rest of the wall was empty)
            zeilen = np.nonzero((np.asarray(im)[..., 3] > 20).any(1))[0]
            r0, r1 = max(int(zeilen[0]) - 1, 0), min(int(zeilen[-1]) + 2, hpx)
            y_hi, y_lo = augen_y + H2 - 2 * H2 * r0 / hpx, augen_y + H2 - 2 * H2 * r1 / hpx
            im = im.crop((0, r0, px, r1))
            hpx = r1 - r0
            ecken = []
            for q, xq in ((e0, xs_[0]), (e1, xs_[1])):
                u = 0.5 + xq / (2 * xmax)
                ecken.append((q, u))
            bilder.append(im)
            quads.append((ecken, y_lo, y_hi, hpx))
    print("Kulisse: %d Wände (je %d px breit)" % (len(quads), px))
    # atlases: at most kc["atlanten"] (the stage slot holds ~70 textures; 6 are reserved for the backdrop)
    A = kc["atlas"]
    flaeche = sum(im.size[0] * im.size[1] for im in bilder)
    budget = kc.get("atlanten", 6) * A * A * 0.78                 # shelf packing wastes ~20 %
    if flaeche > budget:
        f = (budget / flaeche) ** 0.5
        bilder = [im.resize((max(8, int(im.size[0] * f)), max(4, int(im.size[1] * f))), Image.LANCZOS) for im in bilder]
        print("Kulisse: Bilder auf %.0f %% verkleinert (Platz für %d Atlanten)" % (f * 100, kc.get("atlanten", 6)))
    folge = sorted(range(len(bilder)), key=lambda i: -bilder[i].size[1])     # tall first: tighter shelves
    bilder, quads = [bilder[i] for i in folge], [quads[i] for i in folge]
    parts, images = [], []
    x0 = y0 = 0
    zeile = 0
    atlas = None
    nr = -1
    for im, (ecken, y_lo, y_hi, hpx) in zip(bilder, quads):
        w, h = im.size
        if atlas is None or x0 + w > A:
            x0, y0 = 0, y0 + zeile
            zeile = 0
        if atlas is None or y0 + h > A:
            nr += 1
            atlas = Image.new("RGBA", (A, A), (0, 0, 0, 0))
            images.append(("k_kulisse%02d" % nr, atlas))
            parts.append(("k_kulisse%02d" % nr, 0, [], [], []))
            x0 = y0 = zeile = 0
        atlas.paste(im, (x0, y0))
        (q0, u0), (q1, u1) = ecken
        U = lambda u: (x0 + u * w) / A
        V = lambda v: (y0 + v * h) / A
        A0, A1 = [q0[0], y_hi, q0[1]], [q1[0], y_hi, q1[1]]
        B0, B1 = [q0[0], y_lo, q0[1]], [q1[0], y_lo, q1[1]]
        tris = [(A0, A1, B1, (U(u0), V(0)), (U(u1), V(0)), (U(u1), V(1))),
                (A0, B1, B0, (U(u0), V(0)), (U(u1), V(1)), (U(u0), V(1)))]
        tris += [(a_, c_, b_, ua, uc, ub) for a_, b_, c_, ua, ub, uc in tris]   # both windings (culling)
        name, lay, Pl, Ul, Cl = parts[-1]
        for a_, b_, c_, ua, ub, uc in tris:
            Pl.append([a_, b_, c_])
            Ul.append([ua, ub, uc])
            Cl.append([[255, 255, 255, 255]] * 3)
        x0 += w
        zeile = max(zeile, h)
    print("Kulisse: %d Atlanten" % len(images))
    out = []
    for name, lay, Pl, Ul, Cl in parts:
        out.append((name, lay, np.array(Pl, float), np.array(Ul, float), np.array(Cl, np.uint8)))
    return out, images


# ------------------------------------------------------------------ build
def kuppel(k, m, lib, P, UV, C, M, pts, hs, sc):
    """panorama dome (user 2026-12-07 for the Rooftop lap: "dass unten und seitlich Gebäude sind und über dem
    Horizont dann der Himmel"): the whole source place incl. its own sky rendered from the course centre onto a
    sphere around the course - `segmente` side images (perspective, the dome's UVs are the exact projection of
    each corner) plus a cap above and below. Names "himmel": the exporter always draws it and keeps it exact.
    -> (parts, images)"""
    import math
    import render_preview as rp
    import verkleinern
    from PIL import Image
    kc = k["kuppel"]
    h_line = np.array([h for h, _ok in hs], float)
    c_ = (pts.min(0) + pts.max(0)) / 2
    eye = np.array([c_[0], float(np.median(h_line)) + kc.get("augen", 40.0) * sc, c_[1]])
    Rd = (float(np.linalg.norm(pts - c_, axis=1).max()) / sc + kc.get("rand", 400.0)) * sc
    # what lies beyond the dome (the course's own surroundings are real geometry inside it)
    cen = P.mean(1)
    d_ = np.linalg.norm(cen - eye, axis=1)
    sel = d_ > Rd * 0.9
    ring = np.array([[eye[0] + math.cos(a) * Rd, eye[1], eye[2] + math.sin(a) * Rd] for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)])
    Pf, wahl = verkleinern.reduzieren(P[sel], kc.get("dreiecke", 600000), anker=ring, extra=M[sel])
    UVf, Cf, Mf = UV[sel][wahl], C[sel][wahl], M[sel][wahl]
    texs = []
    for x in m["materials"]:
        t = None
        if x.get("file"):
            try:
                im = Image.open(os.path.join(lib, x["file"])).convert("RGBA")
                im.thumbnail((128, 128))
                t = np.asarray(im, np.float32)
            except Exception:
                t = None
        texs.append(t)
    N, W, H = kc.get("segmente", 8), kc.get("px", 256), kc.get("hoehe", 512)
    hf = 2 * math.pi / N
    vf = 2 * math.atan(math.tan(hf / 2) * H / W)
    e_lim = math.atan(math.tan(vf / 2) * math.cos(hf / 2)) * 0.98      # rows the side images cover everywhere
    near = Rd * 0.97
    parts, images = [], []

    def cam(f):
        f = np.asarray(f, float) / np.linalg.norm(f)
        r = np.cross(f, [0, 1, 0])
        r /= np.linalg.norm(r)
        return f, r, np.cross(r, f)

    def uv_von(D, f, r, u, fov, w, h):
        foc = (w / 2) / math.tan(fov / 2)
        x, y, z = D @ r, D @ u, D @ f
        return np.column_stack([(w / 2 + foc * x / z) / w, (h / 2 - foc * y / z) / h])

    def dreiecke(V, UVv, nr, nc):
        T, TU = [], []
        for i in range(nr - 1):
            for j in range(nc - 1):
                a, b, c2, d2 = i * nc + j, i * nc + j + 1, (i + 1) * nc + j, (i + 1) * nc + j + 1
                for tri in ((a, b, d2), (a, d2, c2), (a, d2, b), (a, c2, d2)):      # both sides
                    T.append(V[list(tri)])
                    TU.append(UVv[list(tri)])
        return np.array(T), np.array(TU)

    # background where the place has nothing: the region's Riders sky panorama above the horizon (u = azimuth,
    # v = 0 zenith .. 1 horizon), sea below (the source's own sky meshes do not render)
    himmel_bild = None
    try:                                     # the sky panorama of the region's stage (as tools/sky_png.py)
        import struct
        import gctex
        import paths as _paths
        _g, _c = _paths.load_stage(os.path.join(os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files"), str(int(k.get("region", 1)))))
        _t = next(g for g in _g if g["id"] == 0x82)["files"][1]
        _o = _t.find(b"GVRT")
        _z, _fl, _fmt, _w, _h = struct.unpack_from(">HBBHH", _t, _o + 8)
        himmel_bild = np.asarray(gctex.decode(_fmt, _w, _h, _t[_o + 16:]).convert("RGB"), np.float32)
    except Exception as e:
        print("Kuppel: kein Riders-Himmel (%s)" % e)
    meer = np.array(kc.get("meer", [38, 66, 92]), np.float32)
    teppich = None
    if kc.get("teppich"):
        _ti = [x for x in m["materials"] if kc["teppich"] in (x.get("texture") or "") and x.get("file")]
        if _ti:
            teppich = np.asarray(Image.open(os.path.join(lib, _ti[0]["file"])).convert("RGB"), np.float32)

    def bild(name, f, size, fov):
        f_, r_, u_ = cam(f)
        im = rp.raster(Pf, UVf, Cf, Mf, texs, eye, eye + f_, size=size, fov=float(fov), near=near, transparent=True)
        a_ = np.asarray(im, np.float32)
        w, h = size
        foc = (w / 2) / math.tan(fov / 2)
        gx, gy = np.meshgrid(np.arange(w) + 0.5 - w / 2, np.arange(h) + 0.5 - h / 2)
        D = f_[None, None] + gx[..., None] / foc * r_[None, None] - gy[..., None] / foc * u_[None, None]
        D /= np.linalg.norm(D, axis=-1, keepdims=True)
        el = np.arcsin(np.clip(D[..., 1], -1, 1))
        az = (np.arctan2(D[..., 2], D[..., 0]) / (2 * math.pi)) % 1.0
        bg = np.zeros((h, w, 3), np.float32)
        if himmel_bild is not None:
            hh, hw = himmel_bild.shape[:2]
            vy = np.clip((1 - el / (math.pi / 2)) * (hh - 1), 0, hh - 1).astype(int)
            vx = np.clip(az * (hw - 1), 0, hw - 1).astype(int)
            bg[:] = himmel_bild[vy, vx]
        else:
            bg[:] = [120, 170, 230]
        unten = el < 0
        if teppich is not None:
            # 07.12. (user: "auf der Unterseite eine Kuppel mit Gebäuden"): below the horizon a carpet of the
            # source's far roof texture on the roof plane, fading into the horizon haze
            Dy = np.minimum(D[..., 1], -1e-4)
            t_ = (kc.get("teppich_y", 17.0) - eye[1]) / Dy
            X = eye[0] + t_ * D[..., 0]
            Z = eye[2] + t_ * D[..., 2]
            th, tw = teppich.shape[:2]
            kach = kc.get("teppich_kachel", 251.0)
            tx = (np.floor(X / kach * tw).astype(np.int64)) % tw
            ty = (np.floor(Z / kach * th).astype(np.int64)) % th
            dist = np.abs(t_) * np.hypot(D[..., 0], D[..., 2])
            dunst = (np.clip((dist - kc.get("dunst_ab", 300.0)) / kc.get("dunst_weite", 3000.0), 0, 1) ** 0.6)[..., None]
            hor = himmel_bild[-1].mean(0) if himmel_bild is not None else np.array([190, 205, 220], np.float32)
            boden = teppich[ty, tx] * (1 - dunst) + hor * dunst
            bg[unten] = boden[unten]
        else:
            tief = np.clip(-el / 0.6, 0, 1)[..., None]
            bg[unten] = (meer * (1 - 0.5 * tief))[unten]
        al = a_[..., 3:] / 255.0
        rgb = a_[..., :3] * al + bg * (1 - al)
        images.append((name, Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))))
        return f_, r_, u_
    for s_ in range(N):
        a0 = 2 * math.pi * s_ / N
        f_, r_, u_ = bild("g_himmel%02d" % s_, [math.cos(a0), 0, math.sin(a0)], (W, H), hf)
        az = a0 + np.linspace(-hf / 2, hf / 2, 9)
        el = np.linspace(-e_lim, e_lim, 17)
        D = np.array([[math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a)] for e in el for a in az])
        T, TU = dreiecke(eye + D * Rd, uv_von(D, f_, r_, u_, hf, W, H), len(el), len(az))
        parts.append(("g_himmel%02d" % s_, 0, T, TU, np.full((len(T), 3, 4), 255, np.uint8)))
    for nr_, sg in ((N, 1.0), (N + 1, -1.0)):                         # caps above / below
        fov = 2 * (math.pi / 2 - e_lim) * 1.08
        f_, r_, u_ = bild("g_himmel%02d" % nr_, [0.0, sg, 1e-4], (W, W), fov)
        el = sg * np.linspace(e_lim, math.pi / 2 * 0.999, 7)
        az = np.linspace(0, 2 * math.pi, 33)
        D = np.array([[math.cos(e) * math.cos(a), math.sin(e), math.cos(e) * math.sin(a)] for e in el for a in az])
        T, TU = dreiecke(eye + D * Rd, uv_von(D, f_, r_, u_, fov, W, W), len(el), len(az))
        parts.append(("g_himmel%02d" % nr_, 0, T, TU, np.full((len(T), 3, 4), 255, np.uint8)))
    print("Panorama-Kuppel: Radius %.0f Riders, %d Bilder, %d Dreiecke, Quelle %d Dreiecke"
          % (Rd / sc, len(images), sum(len(p_[2]) for p_ in parts), len(Pf)))
    return parts, images


def wasser_ebene(we, pts, sc, offen=False):
    """sea / lake as rideable water (karte_aus_spiel, Wind Waker islands: the sea is drawn by the game's own
    ocean renderer, it is in no room model): flat grid at height we["y"] around the course; returns
    (triangles, uv) in source units"""
    lo, hi = pts.min(0), pts.max(0)
    rand = float(we.get("rand", 600.0)) * sc
    zelle = float(we.get("zelle", 120.0)) * sc
    xs = np.arange(lo[0] - rand, hi[0] + rand + zelle, zelle)
    zs = np.arange(lo[1] - rand, hi[1] + rand + zelle, zelle)
    y = float(we.get("y", 0.0))
    T, U = [], []
    kach = float(we.get("kachel", 60.0)) * sc
    for i in range(len(xs) - 1):
        for j in range(len(zs) - 1):
            a, b, c, d = (xs[i], y, zs[j]), (xs[i + 1], y, zs[j]), (xs[i + 1], y, zs[j + 1]), (xs[i], y, zs[j + 1])
            for t in ((a, c, b), (a, d, c)):
                T.append(t)
                U.append([(v[0] / kach, v[2] / kach) for v in t])
    return np.array(T, np.float64), np.array(U, np.float64)


def bauen(key, ziel_ordner=None, eingaben_ordner=None):
    """build one track; ziel_ordner / eingaben_ordner: see tools/bauweg.py (default: its track folder)"""
    import bauweg
    if isinstance(key, dict):                         # karte_aus_spiel hands in its config (ordner already set)
        return _bauen(key)
    return bauweg.mit_tabelle(STRECKEN, key, _bauen, ziel_ordner, eingaben_ordner)


def _bauen(key):
    k = key if isinstance(key, dict) else STRECKEN[key]
    if k.get("verbund_tp"):
        tp_verbund(k["lib"])
    out = os.path.join(LIB, k["ordner"])
    os.makedirs(out, exist_ok=True)
    import editor_schutz
    rp_ = os.path.join(out, "route.json")
    alt = json.load(open(rp_, encoding="utf-8")) if os.path.exists(rp_) else {}
    schutz = editor_schutz.Schutz(alt)
    eigen_linie = schutz.eigen("points")
    offen = bool(k.get("offen"))
    lib = os.path.join(LIB, k["lib"])
    m, P, C, UV, M = bm.level_lesen(lib)
    namen = [x["texture"] for x in m["materials"]]
    # ---- floor / walls / water
    if k.get("kol_aus_optik"):
        K, W = np.zeros((0, 3, 3), P.dtype), np.zeros((0, 3, 3), P.dtype)
    elif k.get("kol_roh"):
        # karte_aus_spiel: a game collision whose material names are plain indices (Wind Waker "kol_0113"):
        # no Mario Kart surface kinds (kol_01 water / kol_06 ground); giant sea-floor triangles left out
        K = bm.level_lesen(os.path.join(LIB, k["lib_kol"] + "_kollision"))[1]
        _ext = K.max(1) - K.min(1)
        K = K[_ext[:, [0, 2]].max(1) < float(k.get("kol_max_dreieck", 20000.0))]
        W = np.zeros((0, 3, 3), K.dtype)
    else:
        K, W = s2.kollision(k.get("lib_kol", k["lib"]))
    if k.get("boden_optik"):
        K = s2.boden_aus_optik(m, P, M, K, k["boden_optik"])
    if k.get("wasser_optik"):
        rx = re.compile(k["wasser_optik"], re.I)
        wm = np.array([bool(rx.search(n)) for n in namen])
        nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
        ny = np.abs(nrm[:, 1]) / (np.linalg.norm(nrm, axis=1) + 1e-9)
        W = P[wm[M] & (ny > 0.7)].astype(K.dtype)
        print("Wasser aus der Optik: %d Dreiecke" % len(W))
    if k.get("linie_datei"):                            # karte_aus_spiel: line + waypoints in the track folder
        lin = json.load(open(k["linie_datei"]))
        cfg = json.load(open(k["verlauf_datei"], encoding="utf-8"))
    else:
        import bauweg
        lin = json.load(open(bauweg.verlauf_pfad(out, os.path.join(VERLAUF, k["linie"] + "_verlauf_linie.json"))))
        cfg = json.load(open(bauweg.verlauf_pfad(out, os.path.join(VERLAUF, k["linie"] + ".json")), encoding="utf-8"))
    if k.get("verschiebung"):
        # 14.12. (Windfall, user: "Ja, bitte beides umsetzen"): the game stores the portal boxes of the area
        # chunks as s16 - a map far from the origin (Wind Waker sea room 11 at z -200 000) was never drawn.
        # The whole place moves by this vector (level units) at build time; the line files in the track folder
        # stay in the source game's coordinates (Karte-aus-Spiel window), route.json is in the moved ones.
        sh_ = np.asarray(k["verschiebung"], float)
        P = P + sh_.astype(P.dtype)
        K = K + sh_.astype(K.dtype)
        W = W + sh_.astype(W.dtype)
        lin = dict(lin, punkte=[[x_ + sh_[0], z_ + sh_[2]] for x_, z_ in lin["punkte"]])
        cfg = dict(cfg, punkte=[[q_[0] + sh_[0], q_[1] + sh_[2]] + list(q_[2:]) for q_ in cfg["punkte"]])
        print("Verschiebung zum Ursprung: %s" % sh_.tolist())
    ziel = k.get("ziel", s2.ZIEL_RUNDE)
    if eigen_linie:
        Q = np.array([q["p"] for q in alt["points"]], float)
        sc = float(alt["scale"])
        pts, ref_y = Q[:, [0, 2]].copy(), Q[:, 1] - bm.LIFT
        ring = pts if offen else np.vstack([pts, pts[:1]])
        total = float(np.linalg.norm(np.diff(ring, axis=0), axis=1).sum())
        print("Fahrlinie aus dem Editor: %d Punkte" % len(Q))
    else:
        R = np.array(lin["punkte"], float)
        sc = lin["laenge"] / ziel
        R3 = np.column_stack([R[:, 0], np.array(lin["hoehen"], float), R[:, 1]])
        if offen:
            pts, ref_y, total = offen_mit_hoehe(R3, bm.ABSTAND * sc)
        else:
            pts, ref_y, total = bm.schliessen_mit_hoehe(R3, bm.ABSTAND * sc)
            i0 = int(np.argmin(np.linalg.norm(pts - R[0], axis=1)))
            pts, ref_y = np.roll(pts, -i0, 0), np.roll(ref_y, -i0)
    # 07.12. Rooftop Run lap: line parts with their own 3D heights (tools/rooftop_runde_linie.py) -
    # "fest": fixed heights with a visible band (the spiral around the clock tower), "fahrt_3d": a path
    # ride along the line's heights (spring up the tower + grind down)
    fest_idx, fahrt3d = set(), []
    if lin.get("marken") and not eigen_linie:
        _Rl = np.array(lin["punkte"], float)
        _cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.vstack([_Rl, _Rl[:1]]), axis=0), axis=1))])
        _ri = lambda j: int(round(_cl[j] / _cl[-1] * len(pts))) % len(pts)
        for a_, b_ in lin["marken"].get("fest", []):
            fest_idx.update(range(_ri(a_), _ri(b_) + 1))
        for a_, b_ in lin["marken"].get("fahrt_3d", []):
            fahrt3d.append((_ri(a_), _ri(b_)))
        print("Feste Höhen: %d Punkte, 3D-Pfadfahrten: %s" % (len(fest_idx), fahrt3d))
    # ---- the look near the course only (big places), reduced to the budget
    cen = P.mean(1)
    lo_, hi_ = pts.min(0), pts.max(0)
    span = float((hi_ - lo_).max())
    rand = k.get("rand", 0.15)
    inside = np.all((cen[:, [0, 2]] > lo_ - rand * span - 200 * sc) & (cen[:, [0, 2]] < hi_ + rand * span + 200 * sc), axis=1)
    if k.get("kuppel"):
        # inside the panorama dome only (beyond it the dome shows the place)
        _c2 = (pts.min(0) + pts.max(0)) / 2
        _Rd = (float(np.linalg.norm(pts - _c2, axis=1).max()) / sc + k["kuppel"].get("rand", 400.0)) * sc
        inside &= np.linalg.norm(cen[:, [0, 2]] - _c2, axis=1) < _Rd * 0.9
    if k.get("optik_ohne"):
        # LOD duplicates of the source (Rooftop Run: flat roof boards floating above the real houses)
        _rxo = re.compile(k["optik_ohne"], re.I)
        inside &= ~np.array([bool(_rxo.search(n_)) for n_ in namen])[M]
    kul_parts, kul_images = [], []
    if k.get("kulisse"):
        D = k["kulisse"]["abstand"] * sc
        inside &= abstand_linie(cen[:, [0, 2]], pts[::2]) < D
    nz = k.get("ziel_dreiecke")
    keep = np.nonzero(inside)[0]
    if nz and len(keep) > nz:
        anker = np.column_stack([pts[:, 0], ref_y, pts[:, 1]])[::3]
        fest = np.zeros(len(keep), bool)
        y_schutz = ref_y
        if k.get("boden_unverkleinert") and len(alt.get("points") or ()) == len(pts):
            # the draft line's heights are not the ride heights yet (Stadt in den Wolken P9: 138 instead of -11):
            # the heights of the last build's route (same points) when it matches
            _A = np.array([q["p"] for q in alt["points"]], float)
            if np.abs(_A[:, [0, 2]] - pts).max() < 1.0 * sc:
                y_schutz = _A[:, 1] - bm.LIFT
        if k.get("boden_unverkleinert"):
            # B4 13.12. (Stadt in den Wolken): vertex clustering merged floor, moss and gate corners into sloped
            # triangles up to 6 above the collision (taken from the unreduced look) - everything in the corridor
            # from 20 below to 15 above the line stays as it is
            fest = _im_korridor(P[keep], pts, y_schutz, sc, rand=40.0)
        rest = keep[~fest]
        Pn, wahl = __import__("verkleinern").reduzieren(P[rest], nz - int(fest.sum()), anker=anker, extra=M[rest])
        print("Optik verkleinert: %d -> %d Dreiecke%s" % (len(keep), len(Pn) + int(fest.sum()),
              " (%d Dreiecke im Korridor unverändert)" % fest.sum() if fest.any() else ""))
        if fest.any():
            # merged triangles that end up as a floor in the corridor are no original surface (they stood up to
            # 6 above the protected real floor): out
            _nn = np.cross(Pn[:, 1] - Pn[:, 0], Pn[:, 2] - Pn[:, 0])
            _geist = (np.abs(_nn[:, 1]) / (np.linalg.norm(_nn, axis=1) + 1e-12) > 0.6) & _im_korridor(Pn, pts, y_schutz, sc, rand=40.0)
            print("Verkleinerte Bodenstücke im Korridor entfernt: %d" % int(_geist.sum()))
            Pn, wahl = Pn[~_geist], wahl[~_geist]
        P_look = P.copy()
        P_look[rest[wahl]] = Pn
        keep = np.sort(np.concatenate([keep[fest], rest[wahl]]))
    else:
        P_look = P
    # floor only where the look stays (no floor under a removed far roof)
    if k.get("kol_aus_optik") and len(K):
        Kc = K.mean(1)
        K = K[abstand_linie(Kc[:, [0, 2]], pts[::2]) < (HALB + 120) * sc]
        if k.get("kol_max") and len(K) > k["kol_max"]:
            # Rooftop Run: 220k collision triangles from the dense look -> finer near the line, coarser away
            n0 = len(K)
            K = __import__("verkleinern").reduzieren(K, k["kol_max"], anker=np.column_stack([pts[:, 0], ref_y, pts[:, 1]])[::3])[0]
            print("Kollision verkleinert: %d -> %d Dreiecke" % (n0, len(K)))
    meer_T = meer_U = None
    if k.get("wasser_ebene"):
        meer_T, meer_U = wasser_ebene(k["wasser_ebene"], pts, sc)
        W = np.concatenate([W, meer_T.astype(W.dtype)]) if len(W) else meer_T.astype(K.dtype)
        print("Wasserfläche: %d Dreiecke auf Höhe %.0f" % (len(meer_T), k["wasser_ebene"].get("y", 0.0)))
    # ---- profile
    hs = bm.boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
    hw = bm.boden_hoehen(W, pts, ref_y, toleranz=60.0 * sc) if len(W) else [(0, False)] * len(pts)
    nass = 0
    for i, ((h, ok), (w, wok)) in enumerate(zip(hs, hw)):
        if wok and (not ok or w > h):
            hs[i] = (w, True)
            nass += 1
    fahrten = [] if schutz.eigen("rides") else fahrt_indizes(cfg["punkte"], pts, k.get("fahrten", []))
    # stairs to ride up (user 2026-12-09, Windfall: "eine kleine Fläche auf die Stufen legen"): draft point ranges
    glatt = fahrt_indizes(cfg["punkte"], pts, k.get("glatt", []))
    ist3d = [False] * len(fahrten)
    if not schutz.eigen("rides"):
        fahrten += fahrt3d
        ist3d += [True] * len(fahrt3d)
    for i in fest_idx | {j for (a_, b_) in fahrt3d for j in (range(a_, b_ + 1) if a_ <= b_ else list(range(a_, len(pts))) + list(range(0, b_ + 1)))}:
        hs[i] = (float(ref_y[i]), True)
    sperre = np.zeros(len(pts), bool)
    for ia, ib in fahrten:
        if ia <= ib:
            sperre[ia:ib + 1] = True
        else:
            sperre[ia:] = True
            sperre[:ib + 1] = True
    if not eigen_linie and k.get("wand_frei", True):
        # night 06./07.12.: lead the automatic line around walls standing across it (tools/linie_reparieren.py)
        import linie_reparieren
        _n = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
        _ny = np.abs(_n[:, 1]) / (np.linalg.norm(_n, axis=1) + 1e-12)
        _kb = np.concatenate([K[_ny >= 0.25], W]) if len(W) else K[_ny >= 0.25]
        _h = np.array([h if ok else r_ for (h, ok), r_ in zip(hs, ref_y)], float)
        _kw = K[_ny < 0.25]
        if k.get("waende_optik"):
            # 07.12.: Rooftop Run has no wall collision at all (Generations' Havok is not read) - the line ran
            # into towers of the look. Steep look triangles near the line count as walls for the line only.
            _rx = re.compile(k.get("boden_optik", "$^"), re.I)
            _weg = np.array([bool(_rx.search(n.split("__")[-1])) for n in namen])
            _no = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
            _noy = np.abs(_no[:, 1]) / (np.linalg.norm(_no, axis=1) + 1e-12)
            _sel = (_noy < 0.25) & ~_weg[M]
            _ix = np.nonzero(_sel)[0]
            _c = P[_ix].mean(1)[:, [0, 2]]
            _nah = np.concatenate([abstand_linie(_c[j:j + 100000], pts[::2]) < (HALB + 80) * sc
                                   for j in range(0, len(_c), 100000)] or [np.zeros(0, bool)])
            _sel[:] = False
            _sel[_ix[_nah]] = True
            _kw = np.concatenate([_kw, P[_sel].astype(K.dtype)])
            print("Wände aus der Optik für die Linie: %d Dreiecke" % int(_sel.sum()))
        pts, _h2, ber = linie_reparieren.wand_frei(pts, _h, _kb, _kw, sc, offen=offen, weit=k.get("wand_weit", 60.0),
                                                   fest=set(np.nonzero(sperre)[0].tolist()))
        if ber["verschoben"] or ber["noch_blockiert"]:
            print("Linie um Wände geführt: %d Punkte verschoben, noch blockiert: %s"
                  % (len(ber["verschoben"]), ber["noch_blockiert"]))
            ref_y = _h2
            if k.get("waende_optik") and ber["noch_blockiert"]:
                # 07.12.: where no way around is left (Rooftop towers), cut a passage into the look
                # (it has no collision there anyway): drop the look triangles the corridor rays hit
                _nl = np.cross(P_look[keep][:, 1] - P_look[keep][:, 0], P_look[keep][:, 2] - P_look[keep][:, 0])
                _tw = np.nonzero(np.abs(_nl[:, 1]) / (np.linalg.norm(_nl, axis=1) + 1e-12) < 0.25)[0]
                _R = linie_reparieren._Ray(P_look[keep[_tw]] / sc)
                _P3 = np.column_stack([pts[:, 0], _h2, pts[:, 1]]) / sc
                _weg_t = set()
                for i in ber["noch_blockiert"]:
                    for j0 in (i - 1, i, i + 1):
                        if not 0 <= j0 < len(_P3) - 1:
                            continue
                        a_, b_ = _P3[j0], _P3[j0 + 1]
                        d_ = b_ - a_
                        L_ = float(np.linalg.norm(d_))
                        d_ = d_ / (L_ + 1e-9)
                        q_ = np.array([-d_[2], 0, d_[0]])
                        q_ /= np.linalg.norm(q_) + 1e-9
                        for quer in np.linspace(-HALB * 0.6, HALB * 0.6, 7):
                            for hh in (0.5, 2.0, 4.0, 7.0, 10.0):
                                o_ = a_ + q_ * quer + [0, hh, 0]
                                m_ = np.all((_R.hi >= np.minimum(o_, o_ + d_ * L_) - 1e-3) &
                                            (_R.lo <= np.maximum(o_, o_ + d_ * L_) + 1e-3), 1)
                                for ti in np.nonzero(m_)[0]:
                                    if len(linie_reparieren._Ray(_R.T[ti:ti + 1]).hits(o_, d_, L_)):
                                        _weg_t.add(int(_tw[ti]))
                if _weg_t:
                    keep = np.delete(keep, sorted(_weg_t))
                    print("Durchfahrt in die Optik geschnitten: %d Dreiecke an Punkt %s"
                          % (len(_weg_t), ber["noch_blockiert"]))
            hs = bm.boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
            hw = bm.boden_hoehen(W, pts, ref_y, toleranz=60.0 * sc) if len(W) else [(0, False)] * len(pts)
            for i, ((h, ok), (w, wok)) in enumerate(zip(hs, hw)):
                if wok and (not ok or w > h):
                    hs[i] = (w, True)
    if not offen and not eigen_linie and not sperre[:6].any():
        s0 = bm.flacher_start(hs, sc)
        if s0:
            pts, ref_y, hs, sperre = np.roll(pts, -s0, 0), np.roll(ref_y, -s0), hs[s0:] + hs[:s0], np.roll(sperre, -s0)
            fahrten = [((a - s0) % len(pts), (b - s0) % len(pts)) for a, b in fahrten]
            glatt = [((a - s0) % len(pts), (b - s0) % len(pts)) for a, b in glatt]
            fest_idx = {(i - s0) % len(pts) for i in fest_idx}
            print("Start um %d Punkte verschoben (kein Gefälle zur Linie)" % s0)
    KW0 = np.concatenate([K, W]) if len(W) else K
    xs, g_, prof, own = s2.fahrprofil(K, pts, hs, sc, W, offen=offen, sperre=sperre)
    leer = s2.fahrprofil.leer.copy()                  # samples without any floor in the source
    if offen:
        # flat start platform (the riders stand still before "GO"), then down at most 0.8 to the floor
        dsx = np.linalg.norm(np.diff(xs, axis=0), axis=1) / sc
        cum = np.concatenate([[0], np.cumsum(dsx)])
        flach = cum <= float(k.get("start_flach", 110.0))   # City Escape 10.12.: start on the flat top, 40
        h0 = prof[0]
        prof[flach] = np.maximum(prof[flach], h0)
        kante = int(np.nonzero(flach)[0][-1])
        for i in range(kante + 1, len(prof)):
            soll = h0 - 0.8 * (cum[i] - cum[kante]) * sc
            if soll <= prof[i]:
                break
            prof[i] = soll
    # path rides: the line runs straight through the air there, no band below it
    def _hoehe_linie(idx):
        # samples of the route points idx get the line's own heights (linear between the points)
        for i in idx:
            S_ = np.nonzero(own == i)[0]
            j = (i + 1) % len(pts)
            for kk, s_ in enumerate(S_):
                prof[s_] = ref_y[i] + (ref_y[j] - ref_y[i]) * kk / len(S_)
    for (ia, ib), d3 in zip(fahrten, ist3d):
        sa = np.nonzero(own == ia)[0][0]
        sb = np.nonzero(own == ib)[0][0]
        rng = np.arange(sa, sb + 1) if sa <= sb else np.concatenate([np.arange(sa, len(prof)), np.arange(0, sb + 1)])
        if d3:
            _hoehe_linie(range(ia, ib + 1) if ia <= ib else list(range(ia, len(pts))) + list(range(0, ib + 1)))
        else:
            prof[rng] = np.linspace(prof[sa], prof[sb], len(rng))
        g_[rng] = prof[rng]
        leer[rng] = False
    # stairs: a smooth surface resting on the step edges (upper hull of the floor profile over the stretch);
    # the band (s2.rampen) is built wherever the profile lies above the floor, i.e. over every step's foot
    glatt_flaechen = []
    for ia, ib in glatt:
        sa = np.nonzero(own == ia)[0][0]
        sb = np.nonzero(own == ib)[0][0]
        rng = np.arange(sa, sb + 1) if sa <= sb else np.concatenate([np.arange(sa, len(prof)), np.arange(0, sb + 1)])
        if len(rng) < 3:
            continue
        dx = np.linalg.norm(np.diff(xs[rng], axis=0), axis=1)
        L = np.concatenate([[0], np.cumsum(dx)])
        hv = prof[rng].copy()
        huelle = []                                  # upper convex hull (monotone chain) of (L, hv)
        for i in range(len(L)):
            while len(huelle) >= 2:
                i0, i1 = huelle[-2], huelle[-1]
                if (L[i1] - L[i0]) * (hv[i] - hv[i0]) - (hv[i1] - hv[i0]) * (L[i] - L[i0]) >= 0:
                    huelle.pop()
                else:
                    break
            huelle.append(i)
        h = np.interp(L, L[huelle], hv[huelle]) + 1.0 * sc       # 1 above the step edges: the band covers all
        prof[rng] = np.maximum(prof[rng], h)
        # at most GLATT_STEIGUNG: the stairs' top rose 0.73, riders went into the slope and fell through
        # (CPU test 2026-12-09) - the ramp starts earlier instead (up to 120 Riders before the stairs)
        vor = int(round(120.0 * sc / max(float(np.median(dx)), 1e-6)))
        rng2 = np.concatenate([(np.arange(sa - vor, sa) % len(prof)), rng])
        dx2 = np.linalg.norm(np.diff(xs[rng2], axis=0), axis=1)
        L2 = np.concatenate([[0], np.cumsum(dx2)])
        p2 = prof[rng2].copy()
        for i in range(len(p2) - 2, -1, -1):           # from the top backwards: p_i >= p_{i+1} - s * dx
            p2[i] = max(p2[i], p2[i + 1] - GLATT_STEIGUNG * (L2[i + 1] - L2[i]))
        prof[rng2] = p2
        rng = rng2
        glatt_flaechen.append(rng)
        leer[rng] = False
        print("Treppe geglättet: Profil %d-%d (%.0f lang, %.0f hoch), bis %.1f über den Stufen"
              % (sa, sb, L[-1] / sc, (hv.max() - hv.min()) / sc, float((h - hv).max()) / sc))
    # band only between two spiral points (not up the spring that starts at the last one)
    _fest_s = np.isin(own, sorted(i for i in fest_idx if (i + 1) % len(pts) in fest_idx)) if fest_idx else np.zeros(len(prof), bool)
    _hoehe_linie(sorted(fest_idx))
    _p_fix = prof.copy()
    prof = s2.runden(prof, g_, sc, offen=offen)
    _alle3d = np.zeros(len(prof), bool)
    for (ia, ib), d3 in zip(fahrten, ist3d):
        if d3:
            _alle3d |= np.isin(own, range(ia, ib + 1) if ia <= ib else list(range(ia, len(pts))) + list(range(0, ib + 1)))
    prof[_fest_s | _alle3d] = _p_fix[_fest_s | _alle3d]
    hs = [(float(prof[np.nonzero(own == i)[0][0]]), True) for i in range(len(pts))]
    half = np.full(len(pts), HALB)
    route_pts = [{"p": [round(float(x), 2), round(h + bm.LIFT, 2), round(float(z), 2)], "wl": HALB, "wr": HALB}
                 for (x, z), (h, _ok) in zip(pts, hs)]
    wl, wr, n_kante = bm.breite_auf_boden(KW0, pts, hs, half, half, sc)
    for i, (q, a_, b_) in enumerate(zip(route_pts, wl, wr)):
        if sperre[i]:
            a_, b_ = HALB * 0.7, HALB * 0.7
        if i in fest_idx:
            a_, b_ = HALB * 0.6, HALB * 0.6           # spiral around the tower: a band of its own width
        q["wl"], q["wr"] = round(float(a_), 1), round(float(b_), 1)
    print("Breite an Kanten begrenzt: %d Seiten" % n_kante)
    if eigen_linie:
        for q, a_ in zip(route_pts, alt["points"]):
            q["wl"], q["wr"] = a_.get("wl", q["wl"]), a_.get("wr", q["wr"])
            for f_ in ("kl", "kr", "ol", "or"):            # boundary mode's edge points (09.12.): keep
                if f_ in a_:
                    q[f_] = a_[f_]
    wl, wr = np.array([q["wl"] for q in route_pts]), np.array([q["wr"] for q in route_pts])
    wo = bm.wand_oben(pts, hs, wl, wr, sc)
    for q, w_ in zip(route_pts, wo):
        if w_ < 40.0:
            q["wo"] = round(float(w_), 1)
    rides, frei = [], set()
    for (ia, ib), d3 in zip(fahrten, ist3d):
        idx, rpkt = ride_punkte(route_pts, ia, ib, sc)
        if d3:
            rpkt = [list(route_pts[i]["p"]) for i in idx]
        rides.append({"points": rpkt, "radius": 18, "orient": "upright"})
        if d3:
            # 07.12. user: the trigger sits on the road before the spring, not past the road's end in the air.
            # Centre AUSLOESER_ZURUECK Riders back along the line, at road height; the sphere ends at the spring.
            _back, _j, _p = AUSLOESER_ZURUECK * sc, ia, np.array(route_pts[ia]["p"], float)
            while _back > 0 and _j > 0:
                _q = np.array(route_pts[_j - 1]["p"], float)
                _d = float(np.linalg.norm(_q - _p))
                if _d >= _back:
                    _p = _p + (_q - _p) * (_back / _d)
                    break
                _back -= _d
                _p, _j = _q, _j - 1
            rides[-1]["ausloeser"] = [round(float(v), 3) for v in (_p - [0, bm.LIFT - 2 * sc, 0])]
        if d3 and k.get("fahrt_tempo"):
            rides[-1]["speed"] = int(k["fahrt_tempo"])
        frei.update(idx)
    if rides:
        print("Pfadfahrten: %d (%s Punkte)" % (len(rides), ", ".join(str(len(r["points"])) for r in rides)))
    # 07.12. (user: "Haben wir eine Grindschiene als Modell drin?"): a visible rail under the grind part of
    # the 3D rides (look only; the path ride carries the riders) - from the top of the spring down
    schienen_teile = []
    if k.get("grind_schiene"):
        gs = k["grind_schiene"]
        for r_, d3 in zip(rides, ist3d):
            if not d3:
                continue
            Q = np.array(r_["points"], float)
            top = int(np.argmax(Q[:, 1]))
            Q = Q[top:]
            Q[:, 1] -= gs.get("unter", 1.5) * sc + gs.get("radius", 1.0) * sc
            rad, nseg = gs.get("radius", 1.0) * sc, 6
            T_, U_ = [], []
            Lc = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(Q, axis=0), axis=1))])
            ringe = []
            for i in range(len(Q)):
                t = Q[min(i + 1, len(Q) - 1)] - Q[max(i - 1, 0)]
                t /= np.linalg.norm(t) + 1e-9
                a1 = np.cross(t, [0, 1, 0])
                a1 /= np.linalg.norm(a1) + 1e-9
                a2 = np.cross(a1, t)
                ringe.append([Q[i] + rad * (np.cos(w) * a1 + np.sin(w) * a2) for w in np.linspace(0, 2 * np.pi, nseg + 1)])
            for i in range(len(Q) - 1):
                for j in range(nseg):
                    p00, p01, p10, p11 = ringe[i][j], ringe[i][j + 1], ringe[i + 1][j], ringe[i + 1][j + 1]
                    u0, u1 = Lc[i] / (8 * sc), Lc[i + 1] / (8 * sc)
                    for tri, uv in (((p00, p10, p11), ((u0, j / nseg), (u1, j / nseg), (u1, (j + 1) / nseg))),
                                    ((p00, p11, p01), ((u0, j / nseg), (u1, (j + 1) / nseg), (u0, (j + 1) / nseg)))):
                        T_.append(tri)
                        U_.append(uv)
                        T_.append(tri[::-1])
                        U_.append(uv[::-1])
            schienen_teile.append((np.array(T_), np.array(U_)))
        if schienen_teile:
            print("Grindschiene sichtbar: %d Dreiecke" % sum(len(t_) for t_, _u in schienen_teile))
    g_band = g_
    if k.get("luecken_band"):
        # also where only steep walls lie under the profile (counted by fahrprofil, no floor in the game)
        KW_ = np.concatenate([K, W]) if len(W) else K   # water counts as floor (Gerudo's river)
        nk = np.cross(KW_[:, 1] - KW_[:, 0], KW_[:, 2] - KW_[:, 0])
        Kb = KW_[np.abs(nk[:, 1]) / (np.linalg.norm(nk, axis=1) + 1e-12) > 0.5]
        for i, c in enumerate(s2.boden_kandidaten(Kb, xs)):
            if not ((c >= prof[i] - 40.0 * sc) & (c <= prof[i] + 5.0 * sc)).any():
                leer[i] = True
        for ia, ib in fahrten:
            sa, sb = np.nonzero(own == ia)[0][0], np.nonzero(own == ib)[0][0]
            leer[np.arange(sa, sb + 1) if sa <= sb else np.concatenate([np.arange(sa, len(prof)), np.arange(0, sb + 1)])] = False
    if fest_idx:
        leer[_fest_s] = True
    if k.get("luecken_band") and leer.any():
        # the source has no floor there (Sand Hill's sand river is an object of its own, City Escape's jumps):
        # a visible band at the profile instead of a fall into the void
        g_band = np.where(leer, np.minimum(g_, prof - 5.0 * sc), g_)
        print("Lückenband: %d Profilpunkte ohne Boden in der Quelle" % int(leer.sum()))
    band, band_uv = s2.rampen(xs, g_band, prof, own, wl, wr, sc, offen=offen,
                              steil=2.0 if k.get("luecken_band") else 1.0,
                              breite=1.4 if k.get("glatt") else 0.95, schwelle=0.3 if k.get("glatt") else 0.8,
                              weich=bool(k.get("glatt")))   # 09.12. Windfall: rider slipped into the gap band edge / wall   # steep dunes, walls (user: keep the drops)
    if k.get("glatt") and len(band):
        # band ends pulled down to a lower floor make a 20-unit wall in the road (Windfall stairs, CPU test 2026-12-09)
        _nb = np.cross(band[:, 1] - band[:, 0], band[:, 2] - band[:, 0])
        _ok = np.abs(_nb[:, 1]) / (np.linalg.norm(_nb, axis=1) + 1e-12) >= 0.5
        if (~_ok).any():
            print("Band: %d steile Stücke entfernt" % int((~_ok).sum()))
            band, band_uv = band[_ok], band_uv[_ok]
    n_band = int(((prof - g_) > 0.8 * sc).sum())
    print("Rampen/Brücken: %d Profilpunkte über dem Boden, %d Dreiecke" % (n_band, len(band)))
    if offen:
        # run-up behind the start gate (the riders line up ~45 Riders units behind it)
        t0 = pts[1] - pts[0]
        t0 /= np.linalg.norm(t0) + 1e-9
        sd = np.array([t0[1], -t0[0]])
        y = prof[0]
        a_, b_ = pts[0] + t0 * 2 * sc, pts[0] - t0 * 90 * sc
        wa = HALB * sc
        Lq = [[a_[0] - sd[0] * wa, y, a_[1] - sd[1] * wa], [a_[0] + sd[0] * wa, y, a_[1] + sd[1] * wa],
              [b_[0] + sd[0] * wa, y, b_[1] + sd[1] * wa], [b_[0] - sd[0] * wa, y, b_[1] - sd[1] * wa]]
        anlauf = np.array([[Lq[0], Lq[2], Lq[1]], [Lq[0], Lq[3], Lq[2]]], float)
        anlauf = np.array([t if np.cross(t[1] - t[0], t[2] - t[0])[1] > 0 else t[[0, 2, 1]] for t in anlauf])
        band = np.concatenate([band, anlauf]) if len(band) else anlauf
        band_uv = np.concatenate([band_uv, anlauf[:, :, [0, 2]]]) if len(band_uv) else anlauf[:, :, [0, 2]]
    # ---- look parts
    mats = namen
    praefix = bm._praefix([t for t in mats if t]) if len([t for t in mats if t]) > 1 else ""
    from PIL import Image
    parts, images, kurz = [], [], {}
    tag = {"oot": "z_", "tp": "t_", "sa2": "a_", "sadx": "d_", "gens": "g_"}.get(k["units"], "x_")
    keep_mask = np.zeros(len(P), bool)
    keep_mask[keep] = True
    for mi, t in enumerate(mats):
        sel = keep_mask & (M == mi)
        if t and any(w in t.lower() for w in ("shadow", "kage")):
            continue
        if not sel.any():
            continue
        name = (tag + (t[len(praefix):] if t else "ohne"))[:31]
        while name in kurz.values():
            name = name[:27] + "_%03d" % len(kurz)
        kurz[t] = name
        f = m["materials"][mi].get("file")
        if not (f and os.path.exists(os.path.join(lib, f))):
            continue                                   # no texture: the original draws nothing visible there
        parts.append((name, 0, P_look[sel], UV[sel], C[sel]))
        images.append((name, bm.effekt_bild(t, Image.open(os.path.join(lib, f)))))
    if len(band):
        smi, rep = s2.strassen_material(P, UV, M, mats, pts, hs)
        if k.get("band_textur"):                       # Rooftop Run: the road, not the house facade under the line
            wahl = [i for i, t in enumerate(mats) if re.search(k["band_textur"], t, re.I) and t in kurz]
            if wahl:
                smi, rep = wahl[0], rep or 0.02
        if smi is not None and mats[smi] in kurz and any(p_[0] == kurz[mats[smi]] for p_ in parts):
            parts.append((kurz[mats[smi]], 0, band, band_uv * (rep or 0.02), np.full((len(band), 3, 4), 255, np.uint8)))
            print("Rampen sichtbar mit Textur", kurz[mats[smi]])
    if meer_T is not None:
        _wt = k["wasser_ebene"].get("textur")
        _wi = Image.open(os.path.join(LIB, _wt)) if _wt and os.path.exists(os.path.join(LIB, _wt)) else             Image.new("RGBA", (16, 16), tuple(k["wasser_ebene"].get("farbe", (40, 110, 190))) + (255,))
        _wi = _wi.convert("RGBA")
        _a = np.asarray(_wi, np.float32)
        if float(np.abs(_a[..., 0] - _a[..., 2]).mean()) < 6.0:
            # grey intensity texture (Wind Waker's sea lines: the game colours them in its renderer): tint
            _f = np.array(k["wasser_ebene"].get("farbe", (40, 110, 190)), np.float32)
            _g = _a[..., :3].mean(2, keepdims=True) / 255.0
            _a[..., :3] = _f * (1 - _g) + 255.0 * _g
            _a[..., 3] = 255.0
            _wi = Image.fromarray(_a.astype(np.uint8), "RGBA")
        images.append(("x_meer", _wi))
        parts.append(("x_meer", 0, meer_T, meer_U, np.full((len(meer_T), 3, 4), 255, np.uint8)))
    parts, images = material_grenze(parts, images, MAT_MAX - (6 if k.get("kulisse") else 0) - (10 if k.get("kuppel") else 0))
    if k.get("feder"):
        # 07.12. (user: "Auf Bild 5 hört die Straße auf"): Generations' red spring where the band ends and the
        # path ride shoots the riders up the tower
        import baukasten
        fc = k["feder"]
        for (ia, ib), d3 in zip(fahrten, ist3d):
            if not d3:
                continue
            q0 = np.array(route_pts[ia]["p"], float) - [0, bm.LIFT, 0]
            _teile = list(baukasten.model_parts(fc))
            # 07.12. user: the star sat below - each part was set on the floor on its own; the whole model's bottom counts
            _ymin = min(float(t_[2][..., 1].min()) for t_ in _teile)
            for nr_, (tex_, png_, FP, FU, FC) in enumerate(_teile):
                nm = ("g_feder%d" % nr_)[:31]
                if png_ and os.path.exists(png_):
                    images.append((nm, Image.open(png_)))
                else:
                    images.append((nm, Image.new("RGBA", (8, 8), (220, 40, 40, 255))))
                FP2 = FP * fc.get("groesse", 6.0) * sc / 0.6 + q0 - [0, _ymin * fc.get("groesse", 6.0) * sc / 0.6, 0]
                parts.append((nm, 0, FP2, FU, FC))
            print("Feder an Punkt %d" % ia)
    if schienen_teile:
        _gt = [x for x in m["materials"] if re.search(k["grind_schiene"].get("textur", "grind"), x.get("texture") or "") and x.get("file")]
        _gi = Image.open(os.path.join(lib, _gt[0]["file"])) if _gt else Image.new("RGBA", (8, 8), (170, 170, 180, 255))
        images.append(("g_grindschiene", _gi))
        for T_, U_ in schienen_teile:
            parts.append(("g_grindschiene", 0, T_, U_, np.full((len(T_), 3, 4), 255, np.uint8)))
    if k.get("kuppel"):
        kp_parts, kp_images = kuppel(k, m, lib, P, UV, C, M, pts, hs, sc)
        parts += kp_parts
        images += kp_images
    if k.get("kulisse"):
        kul_parts, kul_images = kulissen(k, m, lib, P, UV, C, M, pts, hs, sc, offen)
        parts += kul_parts
        images += kul_images
    import set2_extras
    Kf = np.concatenate([K, W, band]) if len(band) else KW0
    gesperrt = sorted(set(i for i in range(len(pts)) if prof[np.nonzero(own == i)[0][0]] - g_[np.nonzero(own == i)[0][0]] > 0.8 * sc) | frei)
    ex_parts, ex_images, ex_felder = set2_extras.ausstatten(
        pts, hs, wl, wr, sc, Kf, gesperrt=gesperrt, name=k["name"],
        eigene_schienen=alt.get("rails") if schutz.eigen("rails") else None,
        eigene_rampen=alt.get("ramps") if schutz.eigen("ramps") else None, offen=offen)
    parts += ex_parts
    images += [im for im in ex_images if im[0] not in [i[0] for i in images]]
    if glatt_flaechen:
        # split first: a big steep source triangle with its centre far away reached on to the stairs' top as one
        # piece only after bm.teilen (CPU test 2026-12-09)
        K = bm.teilen(K, bm.TEILEN * sc)
    for rng in glatt_flaechen:
        # the steps under the stair surface leave the collision (their risers are walls in the game: the riders
        # bumped into them and stopped, CPU test 2026-12-09) - the band is the floor there
        # every corner under the surface (a big floor triangle reaching on to the plaza stayed: CPU test 2026-12-09)
        # only where the band really lies (prof above the floor): the run-up before the stairs lost its floor
        # without a band over it, all riders fell into the sea (CPU test 2026-12-09)
        rng = rng[(prof[rng] - g_[rng]) > 0.3 * sc]     # = band threshold for glatt tracks (schwelle 0.3)
        if not len(rng):
            continue
        Q = xs[rng]
        unter = np.ones(len(K), bool)
        for e in range(3):
            V = K[:, e]
            d2 = ((V[:, None, 0] - Q[None, :, 0]) ** 2 + (V[:, None, 2] - Q[None, :, 1]) ** 2)
            j = d2.argmin(1)
            unter &= (j > 0) & (j < len(rng) - 1)     # beyond the band's ends: floor stays (stairs foot hole 2026-12-09)
            unter &= (np.sqrt(d2[np.arange(len(K)), j]) < HALB * 1.05 * sc) & (V[:, 1] < prof[rng][j] + 0.2 * sc)                 & (V[:, 1] > prof[rng][j] - 60.0 * sc)
        # + the steep risers (walls in the game, the riders stopped at them) whose centre lies under the surface
        Kc = K.mean(1)
        d2 = ((Kc[:, None, 0] - Q[None, :, 0]) ** 2 + (Kc[:, None, 2] - Q[None, :, 1]) ** 2)
        j = d2.argmin(1)
        nk = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
        steil_ = np.abs(nk[:, 1]) / (np.linalg.norm(nk, axis=1) + 1e-12) < 0.5
        unter |= steil_ & (j > 0) & (j < len(rng) - 1) & (np.sqrt(d2[np.arange(len(K)), j]) < HALB * 1.05 * sc)             & (K[:, :, 1].max(1) < prof[rng][j] + 15.0 * sc) & (K[:, :, 1].min(1) > prof[rng][j] - 30.0 * sc)
        # (+15: a steep piece of the original collision across the stairs' top stood 12 above the surface and
        # pushed riders under it, CPU test 2026-12-09)
        print("Treppe: %d Stufendreiecke unter der Fläche aus der Kollision" % int(unter.sum()))
        K = K[~unter]
    KK = bm.nahe(bm.teilen(bm.nahe(np.concatenate([K, band]) if len(band) else K, pts, (HALB + 80) * sc), bm.TEILEN * sc), pts, (HALB + 80) * sc)
    parts.append(("kol_boden", 1, KK, np.zeros((len(KK), 3, 2)), np.full((len(KK), 3, 4), 255, np.uint8)))
    if len(W):
        W = bm.nahe(bm.teilen(bm.nahe(W, pts, (HALB + 80) * sc), bm.TEILEN * sc), pts, (HALB + 80) * sc)
        parts.append(("kol_wasser", 2, W, np.zeros((len(W), 3, 2)), np.full((len(W), 3, 4), 255, np.uint8)))
    if os.path.isdir(os.path.join(out, "tex")):
        shutil.rmtree(os.path.join(out, "tex"))
    meta = export_level.write_level_np(parts, ["optik", "kollision", "wasser"], out, images,
                                       "set3:" + k["lib"], k["units"])
    n = meta["triangles"]
    import rezept                       # fresh level -> fresh nachschritte.json (else every rebuild appended
    rezept.neu(out)                     # add_editor_models/sky_png once more, 13.12.)
    raw = bytearray(open(os.path.join(out, "level.bin"), "rb").read())
    lay = np.frombuffer(bytes(raw[n * 72:n * 73]), np.uint8)
    F = np.select([lay == 0, lay == 2], [2, 1], 8).astype(np.uint8)
    raw[n * 73:n * 74] = F.tobytes()
    open(os.path.join(out, "level.bin"), "wb").write(raw)
    D3 = np.array([[q["p"][0], q["p"][1] - bm.LIFT + strecke_bauen.LIFT * sc, q["p"][2]] for q in route_pts])
    objs = strecke_bauen.auto_objects(D3, sc, not offen)
    boden_obj = [o for o in objs if o["type"] in (strecke_bauen.ITEM, strecke_bauen.PANEL)]
    if boden_obj:
        KW = np.concatenate([K, W, band]) if len(band) else KW0
        bh = bm.boden_hoehen(KW, np.array([[o["pos"][0] * sc, o["pos"][2] * sc] for o in boden_obj]),
                             np.array([o["pos"][1] * sc for o in boden_obj]), toleranz=30.0 * sc)
        for o, (h, ok) in zip(boden_obj, bh):
            if ok:
                o["pos"][1] = round(float(h / sc) + (0.0 if o["type"] == strecke_bauen.ITEM else 0.2), 3)
    Pr = np.array([q["p"] for q in route_pts]) / sc
    objs = [o for o in objs if int(np.argmin(np.linalg.norm(Pr - np.array(o["pos"]), axis=1))) not in frei
            or o["type"] == strecke_bauen.RING]
    if offen:                                          # nothing on the start platform
        objs = [o for o in objs if int(np.argmin(np.linalg.norm(Pr - np.array(o["pos"]), axis=1))) > 5]
    objs += ex_felder["objects"]
    route = {"scale": round(float(sc), 4), "units": k["units"], "name": k["name"], "points": route_pts,
             "sections": [], "ramps": [], "rides": rides, "rails": [], "shortcuts": [], "objects": objs,
             "objects_auto": False, "max_tex": 512 if (k.get("kulisse") or k.get("kuppel")) else 256, "max_tex_nur": "^k_kulisse" if k.get("kulisse") else ("himmel" if k.get("kuppel") else None), "max_tex_rest": 256, "kollision_original": True,
             "sky": strecke_bauen.SKY_KIND.get(k["himmel"]),
             "quelle": {"lib": k["lib"], "verlauf": (os.path.basename(k["linie_datei"]) if k.get("linie_datei") else k["linie"] + "_verlauf_linie.json"),
                        "erzeugt_von": k.get("erzeugt_von", "tools/build_set3.py")}}
    if offen:
        route["abschnitte"] = True
        seg = np.linalg.norm(np.diff(np.array([q["p"] for q in route_pts]), axis=0), axis=1)
        L_ = float(seg.sum())
        route["sections"] = [round(L_ / 3, 1), round(2 * L_ / 3, 1)]
    for f in ("ramps", "ramp_kickers", "rail_paths", "rails"):
        route[f] = ex_felder[f]
    route["luecken_fahrten"] = False
    if k.get("sky_stage"):                           # 14.12. (V4 swap): sky / fog / light of another Riders stage
        route["sky_stage"], route["sky_replace"] = int(k["sky_stage"]), bool(k.get("sky_replace", True))
    for f in ("nebel_stufe", "licht_stufe", "nebel", "hintergrund"):   # export_seaside.nebel_licht
        if k.get(f):
            route[f] = k[f]
    for f in ("weltenteile", "uv_scroll", "model_swaps", "vorschau_auto", "vorschau_kamera", "ausschnitte", "models"):   # editor-only fields
        if f in alt:
            route[f] = alt[f]
    if schutz.eigen("rides"):
        route["luecken_fahrten"] = alt.get("luecken_fahrten", False)
    schutz.abschliessen(route, selbst=("points",))
    json.dump(route, open(rp_, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    import streckenbau                               # library models placed in the Strecken-Editor (2026-12-09:
    streckenbau.DIR = out                            # were missing on every Nintendo track)
    streckenbau.add_editor_models(route)
    try:
        import sky_png
        sky_png.sky_png(route.get("sky_stage") or k["region"], out, route.get("sky") or False)
    except Exception as e:
        print("Himmel-Vorschau übersprungen:", e)
    try:
        if not os.path.exists(os.path.join(out, "menu_preview.png")) or route.get("vorschau_auto", True):
            import menu_preview
            menu_preview.render(k["ordner"], 0.04, 40.0, 200.0)
    except Exception as e:
        print("Vorschaubild übersprungen:", e)
    import schilder_setzen                           # 24.12. (Nutzer „ja“): Typ-Schilder aus Schienen / Fly-Rampen / Power-
    schilder_setzen.nach_bau(out)                    # Objekten wie der Knopf in BOOST (set2_extras setzt keine mehr)
    L_r = (float(np.linalg.norm(np.diff(np.array([q["p"] for q in route_pts]), axis=0), axis=1).sum())) / sc
    print("%s: Massstab 1/%.2f, %s %.0f Riders, %d Routenpunkte (%d über Wasser, Band %d), Optik %d + "
          "Kollision %d + Wasser %d Dreiecke, %d Objekte, %d Pfadfahrten"
          % (k["name"], sc, "Abschnittsstrecke" if offen else "Runde", L_r, len(route_pts), nass, n_band,
             int((lay == 0).sum()), len(KK), len(W), len(objs), len(rides)))


if __name__ == "__main__":
    import bauweg
    _namen, _ziel, _eingaben = bauweg.cli(sys.argv[1:])
    for a in _namen or list(STRECKEN):
        bauen(a, _ziel, _eingaben)
