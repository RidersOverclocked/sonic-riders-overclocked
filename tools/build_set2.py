"""BOOST: second track set, the non-Mario-Kart tracks (user 2026-12-05): Hyrule Field, Termina Field,
Delfino Plaza, Bianco Hills - original terrain, course line = the route the user approved
(work/verlauf_vorschlaege/<name>_verlauf_linie.json, drawn with verlauf.py on the game collision).

    python tools/build_set2.py [hyrule termina delfino bianco]

Like tools/build_mkdd.py: look from the library level (no collision, flag 2), the game's own collision as
invisible floor, Sunshine water surfaces (kol_01xx) as rideable water (flag 1), sea floor (kol_06xx) left
out, an invisible band over floorless stretches (gaps, canal crossings), rings / item boxes / dash panels
along the course (strecke_bauen.auto_objects), lap scaled to ZIEL_RUNDE Riders units.
"""
import json
import os
import shutil
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_mkdd as bm  # noqa: E402
import export_level  # noqa: E402
import strecke_bauen  # noqa: E402

ROOT = bm.ROOT
LIB = bm.LIB
VERLAUF = os.path.join(ROOT, "work", "verlauf_vorschlaege")
ZIEL_RUNDE = 3600.0
HALB = 42.0                 # corridor half width (Riders units): open terrain, the walls give the course

STRECKEN = {
    # look from Ocarina of Time 3D (user 2026-12-06: "die sehen schöner aus"), same coordinates as the N64
    # scene; floor from the 3DS mesh itself (its ground differs up to 250 units), walls from the 3DS scene collision (17.12., before: N64)
    "hyrule": {"lib": "_3ds_aqep/scene_spot00_0_info_spot00_0_info", "lib_kol": "_3ds_aqep/scene_spot00_info_spot00_info",
               "boden_optik": r"(hana|_ki_|saku|riv_|window|ken_)", "rand": 0.6,
               "linie": "hyrule", "ordner": "z_hyrule_field", "schilder": False,
               "name": "Hyrule Field", "region": 5, "himmel": "tag", "units": "oot",
               # guard rail (user 2026-12-05: "In Hyrule und Termina gibt es Zäune"): Lon Lon's white fence
               # 17.12. (user: "nur die 3DS Rom"): walls from OoT3D's own scene collision (grezzo.zsi_kollision), fence =
               # OoT3D's s00_saku_02 (same place as the N64 one, 40.4 wide per 90.8 high in the scene)
               "zaun": {"textur": "scene_spot00_0_info__s00_saku_02", "hoehe": 6.0, "kachel_rel": 40.4 / 90.8}},
    # look from Majora's Mask 3D (its alpha is real transparency; the N64 vertex alpha needed "deckend")
    "termina": {"lib": "_3ds_ajrp/scenes_z2_00keikoku_0_info_z2_00keikoku_0_info",
                "lib_kol": "_3ds_ajrp/scenes_z2_00keikoku_info_z2_00keikoku_info",
                # kusa_01 = tall grass tufts (user 14.12.: collision at 2 places), the lawn is kusa_02
                "boden_optik": r"(_ki_|saku|hata|water|umi_|hunsui|mark_|sideloo|rbill|kusa_01)", "rand": 0.6,
                "linie": "termina", "ordner": "z_termina_field", "fass_rand": 10.0,
                "name": "Termina Field", "region": 8, "himmel": "tag", "units": "mm",
                # 17.12.: MM3D collision + MM3D fence tl_saku_05 (next to the N64 fence, 64.8 wide per 65.3 high)
                "zaun": {"textur": "scenes_z2_00keikoku_0_info__tl_saku_05", "hoehe": 6.0, "kachel_rel": 64.8 / 65.3}},
    "delfino": {"lib": "_sms/data_scene_dolpic0_map", "linie": "delfino", "ordner": "sms_delfino_plaza",
                "name": "Delfino Plaza", "region": 3, "himmel": "tag", "units": "sms",
                # region 3 is Egg Factory (indoors, red): Splash Canyon's day sky (user test 2026-12-05)
                "sky_stage": 2,
                # ... but Egg Factory's slot does not draw the sky group at all (user test 2026-12-06: "der
                # Himmel ist da auch noch rot") -> Delfino's own sky dome + clouds as part of the map
                "himmel_modell": ["_sms/models/data_scene_dolpic0", 19],
                # Pianta railing from Delfino's own models, one piece per edge segment
                "zaun": {"modell": ["_sms/models/data_scene_dolpic0", 35], "art": "segment", "laengsachse": 2,
                         "hoehe": 5.0, "spanne": 2}},
    "bianco": {"lib": "_sms/data_scene_bianco0_map", "linie": "bianco", "ordner": "sms_bianco_hills",
               "name": "Bianco Hills", "region": 6, "himmel": "tag", "units": "sms",
               # Bianco's own fence panels, one per edge segment (user test 2026-12-05: the sparse wooden
               # posts did not show the course)
               "zaun": {"modell": ["_sms/models/data_scene_bianco0", 49], "art": "segment", "laengsachse": 0,
                        "hoehe": 7.0, "spanne": 1},
               # the lake / river surface is a separate model (not in the map): its texture, tinted like the
               # game's water material (user test: "die Wassertextur fehlt")
               "wasser_optik": {"modell": ["_sms/models/data_scene_bianco0", 16], "teil": "biank_liv_si4",
                                "farbe": [80, 165, 185], "alpha": 190},
               # user 2026-12-07 "In Bianco fehlt auch die Brücke": the big bridge is its own model (already in
               # map coordinates) with its own collision, not part of the map
               # ... it is only a frame (two long beams, cross girders, air between): "belag" = our own plank
               # floor between the beams (look: the bridge's wood texture), the road narrowed to it
               "extra_modelle": [{"modell": ["_sms/models/data_scene_bianco0", 35],
                                  "kollision": "_sms/data_scene_bianco0_biabridge_kollision",
                                  "belag": {"x": [6706.0, 7417.0], "x_sicht": [6797.0, 7327.0], "z": [-4771.0, -1940.0],
                                            "y": 4113.0, "uv": 260.0}}]},
}


STEIGUNG = 0.53             # steepest ramp the profile builds (tan 28 degrees)
SENKE_MAX = 140.0           # dips up to this long (Riders units) are bridged flat
STUFE_HOCH = 3.0            # the floor search follows steps up to this high (stairs, kerbs; Riders units)
SENKE_TIEF = 4.0            # a dip deeper than this is bridged
UNTER = 8                   # profile samples per route segment (~3 units)


def fahrprofil(K, pts, hs, sc, W=None, offen=False, sperre=None, ref_vorrang=False):
    """rideable height profile along the course line (user test 2026-12-05: "sehr viele Pfadfahrten, da
    brauchen wir eine andere Lösung", stairs in Delfino "da müssen wir Rampen hin machen", Termina's
    telescope "da kann man nicht hoch"): the floor every ~3 units; stretches without floor and short dips
    (canals, ditches) bridged flat; every step up gets a ramp of at most STEIGUNG in front of it.
    -> (samples (x, z) [m, 2], floor g [m], profile p [m], route point index of each sample)
    offen: section track (no wrap from the end to the start); sperre: route points of path rides (no ramps /
    bridges built through them - the ride carries the riders there); ref_vorrang: the user's own line
    (editor): a floor right at the drawn height wins over following the level (Bianco's bridge deck 60 Riders
    above the ground before it, user 2026-12-07 "In Bianco fehlt auch die Brücke")"""
    n = len(pts)
    xs, ref, own = [], [], []
    for i in range(n):
        j = (i + 1) % n
        if offen and i == n - 1:
            j = i
        for t in (np.zeros(1) if offen and i == n - 1 else np.arange(UNTER) / UNTER):
            xs.append(pts[i] + (pts[j] - pts[i]) * t)
            ref.append(hs[i][0] + (hs[j][0] - hs[i][0]) * t)
            own.append(i)
    xs, ref = np.array(xs), np.array(ref)
    m = len(xs)
    kand = boden_kandidaten(K, xs)
    if W is not None and len(W):
        # water counts only where no ground lies above it (Bianco's lake plane runs on under the hills)
        for i, wk in enumerate(boden_kandidaten(W, xs)):
            if len(wk):
                oben = kand[i].max() if len(kand[i]) else -1e30
                kand[i] = np.sort(np.concatenate([kand[i], wk[wk > oben]]))
    # follow the level the rider is on (user test 2026-12-05: the approved line's heights hopped onto roofs,
    # trees and the observatory - spikes of up to 250 units): among the floors from 60 below to STUFE_HOCH
    # above the previous one take the nearest (the approved height breaks ties); none -> nearest to it
    g = np.full(m, np.nan)
    prev = hs[0][0]
    for i in range(m):
        c = kand[i]
        if not len(c):
            continue
        im = (c >= prev - 60.0 * sc) & (c <= prev + STUFE_HOCH * sc)
        nah = np.abs(c - ref[i]) < 4.0 * sc
        if ref_vorrang and nah.any() and not (im & nah).any():
            h = float(c[nah][np.argmin(np.abs(c[nah] - ref[i]))])
        elif im.any():
            cc = c[im]
            h = float(cc[np.argmin(np.abs(cc - prev) + 0.25 * np.abs(cc - ref[i]))])
        else:
            h = float(c[np.argmin(np.abs(c - ref[i]))])
            if abs(h - ref[i]) > 60.0 * sc:
                continue
            # a new level only if it goes on (a single sample on a fence / sign top is no level)
            if not all(i + d < m and len(kand[i + d]) and np.abs(kand[i + d] - h).min() < STUFE_HOCH * sc
                       for d in (1, 2, 3)):
                continue
        g[i] = prev = h
    # no floor: linear between the floors around (closed lap)
    ok = ~np.isnan(g)
    fahrprofil.leer = ~ok                              # samples without any floor (build_set3: band there)
    if not ok.all():
        idx = np.arange(m)
        g = np.interp(idx, idx[ok], g[ok]) if offen else             np.interp(idx, np.concatenate([idx[ok] - m, idx[ok], idx[ok] + m]), np.tile(g[ok], 3))
    gesperrt = np.zeros(m, bool) if sperre is None else np.asarray(sperre, bool)[np.array(own)]
    ds = np.linalg.norm(np.roll(xs, -1, 0) - xs, axis=1) / sc          # Riders units to the next sample
    p = g.copy()
    # short dips: bridged flat from edge to edge
    cum = np.concatenate([[0], np.cumsum(np.tile(ds, 2))])
    for a in range(m):
        unten = p[a] - 0.5 * sc
        if (offen and a + 1 >= m) or gesperrt[a] or g[(a + 1) % m] >= unten:
            continue
        b = a + 1
        while cum[b] - cum[a] <= SENKE_MAX and g[b % m] < unten and not (offen and b >= m - 1):
            b += 1
        if gesperrt[a:b + 1].any() or (offen and b >= m) or b <= a + 1:
            continue
        if cum[b] - cum[a] > SENKE_MAX:
            continue                                   # a long descent, not a dip
        if p[a] - min(g[k % m] for k in range(a + 1, b)) < SENKE_TIEF * sc:
            continue
        for k in range(a + 1, b):
            t = (cum[k] - cum[a]) / max(cum[b] - cum[a], 1e-9)
            p[k % m] = max(p[k % m], p[a] + (g[b % m] - p[a]) * t)
    # ramps in front of every step up (two passes round the closed lap)
    for _ in range(2):
        for a in range(m - 1, -1, -1):
            b = (a + 1) % m
            if (offen and b == 0) or gesperrt[a] or gesperrt[b]:
                continue
            p[a] = max(p[a], p[b] - STEIGUNG * ds[a] * sc)
    return xs, g, p, np.array(own)


def belag_dreiecke(bl, xkey):
    """flat floor rectangle bl[xkey] x bl["z"] at height bl["y"] -> 2 triangles facing up"""
    (x0, x1), (z0, z1), y = bl[xkey], bl["z"], bl["y"]
    A, B, C, D = [x0, y, z0], [x0, y, z1], [x1, y, z1], [x1, y, z0]
    return np.array([[A, B, C], [A, C, D]], float)


def boden_kandidaten(K, xs):
    """all floor heights (floor = not steeper than export_seaside.FLOOR_MIN_NY) under each sample (x, z)"""
    nrm = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    K = K[np.abs(nrm[:, 1]) / (np.linalg.norm(nrm, axis=1) + 1e-12) >= 0.25]
    lo, hi = K[:, :, [0, 2]].min(1), K[:, :, [0, 2]].max(1)
    out = []
    for a in range(0, len(xs), 64):
        blk = xs[a:a + 64]
        sel = np.where(np.all((lo <= blk.max(0) + 1e-3) & (hi >= blk.min(0) - 1e-3), 1))[0]
        T = K[sel]
        A, B, C = T[:, 0], T[:, 1], T[:, 2]
        v0, v1 = C[:, [0, 2]] - A[:, [0, 2]], B[:, [0, 2]] - A[:, [0, 2]]
        d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
        den = d00 * d11 - d01 * d01
        den[np.abs(den) < 1e-12] = 1e-12
        for q in blk:
            v2 = q - A[:, [0, 2]]
            d02, d12 = (v0 * v2).sum(1), (v1 * v2).sum(1)
            u = (d11 * d02 - d01 * d12) / den
            v = (d00 * d12 - d01 * d02) / den
            ok = (u >= -1e-3) & (v >= -1e-3) & (u + v <= 1 + 1e-3)
            out.append(np.sort((A[ok, 1] + u[ok] * (C[ok, 1] - A[ok, 1]) + v[ok] * (B[ok, 1] - A[ok, 1]))))
    return out


def rampen(xs, g, p, own, wl, wr, sc, schwelle=0.8, offen=False, steil=1.0, breite=0.95, weich=False):
    """floor triangles over the stretches where the profile lies above the floor (ramps, bridges) - one
    closed band over 0.95 of the corridor; -> (triangles [k, 3, 3], planar UV in level units).
    User test 2026-12-06 (Delfino, Bianco): the old band was one loose quad per sample (own side vector,
    the width of its route point) - edges did not meet, riders fell through. Now every sample has ONE left
    and ONE right edge point (side vector from the neighbours, width interpolated between the route
    points) shared by both quads, and the band starts / ends flush on the floor (no lip)."""
    m = len(xs)
    hoch = (p - g) > schwelle * sc
    rand = (np.roll(hoch, 1) | np.roll(hoch, -1)) & ~hoch          # one sample on the floor at each end
    teil = hoch | rand
    if not teil.any():
        return np.zeros((0, 3, 3)), np.zeros((0, 3, 2))
    n_pts = len(wl)
    t = (np.arange(m) % UNTER) / UNTER
    nx = (own + 1) % n_pts
    wl_s = (np.asarray(wl, float)[own] * (1 - t) + np.asarray(wl, float)[nx] * t) * breite * sc
    wr_s = (np.asarray(wr, float)[own] * (1 - t) + np.asarray(wr, float)[nx] * t) * breite * sc
    tg = np.roll(xs, -1, 0) - np.roll(xs, 1, 0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    if weich:
        # CPU test 2026-12-09 (Windfall stairs): at a kink of the line the inner edge points of a wide band ran
        # backwards, the quads folded over each other at two heights - riders rode the lower one and ended up
        # under the upper one (fell through to the sea). The side vectors turn gradually instead, until the
        # inner edge moves forwards everywhere (w * turn per sample < 0.7 * sample spacing).
        ds = np.linalg.norm(np.roll(xs, -1, 0) - xs, axis=1)
        w_max = np.maximum(wl_s, wr_s)
        for _ in range(400):
            c = np.clip((tg * np.roll(tg, -1, 0)).sum(1), -1, 1)
            zu = (w_max * np.sqrt(1 - c * c) >= 0.7 * ds) & teil & np.roll(teil, -1)
            if offen:
                zu[-1] = False
            if not zu.any():
                break
            neu = (np.roll(tg, 1, 0) + 2 * tg + np.roll(tg, -1, 0)) / 4
            if offen:
                neu[0], neu[-1] = tg[0], tg[-1]
            tg = neu / (np.linalg.norm(neu, axis=1, keepdims=True) + 1e-9)
    sd = np.column_stack([tg[:, 1], -tg[:, 0]])
    y = np.where(rand, g + 0.02 * sc, p)
    L = np.column_stack([xs[:, 0] - sd[:, 0] * wl_s, y, xs[:, 1] - sd[:, 1] * wl_s])
    R = np.column_stack([xs[:, 0] + sd[:, 0] * wr_s, y, xs[:, 1] + sd[:, 1] * wr_s])
    tris = []
    for a in range(m - 1 if offen else m):
        b = (a + 1) % m
        if not (teil[a] and teil[b]) or not (hoch[a] or hoch[b]):
            continue
        if (y[b] - y[a]) < -steil * np.linalg.norm(xs[b] - xs[a]):
            continue                                   # a drop: riders fall down there, no steep strip
        for tr in ((L[a], R[a], R[b]), (L[a], R[b], L[b])):
            n_ = np.cross(tr[1] - tr[0], tr[2] - tr[0])
            tris.append(tr if n_[1] > 0 else (tr[0], tr[2], tr[1]))
    T = np.array(tris, float).reshape(-1, 3, 3)
    return T, T[:, :, [0, 2]].copy()


def runden(p, g, sc, breite=7, offen=False):
    """round the kinks of the profile (foot and top of the ramps, user test 2026-12-06 "nicht abgerundet"):
    moving average over `breite` samples (~20 Riders units), only upwards: the concave foot is filled
    smoothly, the top stays where it is (lowering it would leave a lip at the upper floor's edge)"""
    k = np.ones(breite) / breite
    rand = (np.full(breite, p[0]), np.full(breite, p[-1])) if offen else (p[-breite:], p[:breite])
    q = np.convolve(np.concatenate([rand[0], p, rand[1]]), k, "same")[breite:-breite]
    return np.maximum(q, p)


def strassen_material(P, UV, M, mats, pts, hs):
    """the look material lying under most course points (the road) and its texture repeats per level
    unit (from its own UVs) -> (material index, repeats per unit) or (None, None)"""
    cen = P.mean(1)
    lo, hi = P[:, :, [0, 2]].min(1), P[:, :, [0, 2]].max(1)
    zaehl = {}
    for q, (h, ok) in zip(pts[::3], hs[::3]):
        sel = np.where(np.all((lo <= q + 1e-3) & (hi >= q - 1e-3), 1))[0]
        if not len(sel):
            continue
        r = bm.boden_hoehen(P[sel], [q], h)[0]
        if not r[1]:
            continue
        k = sel[np.argmin(np.abs(cen[sel, 1] - r[0]))]
        if mats[M[k]]:
            zaehl[int(M[k])] = zaehl.get(int(M[k]), 0) + 1
    if not zaehl:
        return None, None
    mi = max(zaehl, key=zaehl.get)
    sel = np.where(M == mi)[0][:2000]
    return mi, None if not len(sel) else float(np.median(
        np.linalg.norm(UV[sel, 1] - UV[sel, 0], axis=1) /
        (np.linalg.norm(P[sel, 1] - P[sel, 0], axis=1) + 1e-9)))



def _kanten(pts, wl, wr):
    """left / right corridor edge points (x, z) - side vector like export_seaside (+ = right)"""
    tg = np.roll(pts, -1, 0) - np.roll(pts, 1, 0)
    tg /= np.linalg.norm(tg, axis=1, keepdims=True) + 1e-9
    sd = np.stack([tg[:, 1], -tg[:, 0]], 1)
    return pts - sd * np.asarray(wl)[:, None] * 0, sd


def rand_frei(E, pts, rand, links):
    """fence line = wall line of the editor's boundary mode (user 2026-12-09, Termina): same rule as
    export_seaside._free_edges - a free edge point ("kl" / "kr", offset [dx, dz] in level units) sits at
    point + offset, a deleted one ("ol" / "or") is skipped and its neighbours are joined straight
    (positions on that stretch by length along the line). E: computed edge (n, 2) -> new edge (n, 2)"""
    n = len(pts)
    if not rand or len(rand) != n:
        return E
    kf, ko = ("kl", "ol") if links else ("kr", "or")
    fr = [q.get(kf) for q in rand]
    of = [bool(q.get(ko)) for q in rand]
    if not any(f is not None for f in fr) and not any(of) or all(of):
        return E
    A = np.array(E, float)
    for i in range(n):
        if fr[i] is not None and not of[i]:
            A[i] = pts[i] + np.asarray(fr[i], float)
    seg = np.linalg.norm(np.roll(pts, -1, 0) - pts, axis=1)      # length i -> i+1 (closed lap)
    out = A.copy()
    for i in range(n):
        if not of[i]:
            continue
        a = i
        while of[a % n]:
            a -= 1
        b = i
        while of[b % n]:
            b += 1
        d_ai = sum(seg[t % n] for t in range(a, i))
        d_ab = sum(seg[t % n] for t in range(a, b))
        u = d_ai / d_ab if d_ab > 1e-9 else 0.0
        out[i] = A[a % n] + (A[b % n] - A[a % n]) * u
    return out


def zaun_teile(k, pts, hs, wl, wr, frei, KW, sc, rand=None):
    """guard rails along both corridor edges in the source game's own style (user 2026-12-05):
    Zelda - quads with the map's fence texture, Sunshine - copies of a fence / post model.
    -> [(name, png path, P, UV, C)] in level units. Left out over jumps and stretches without floor."""
    z = k.get("zaun")
    if not z:
        return []
    import baukasten
    n = len(pts)
    _p, sd = _kanten(pts, wl, wr)
    H = z["hoehe"] * sc
    out = []
    for seite, w in ((-1.0, np.asarray(wl) * sc), (1.0, np.asarray(wr) * sc)):
        E = rand_frei(pts + seite * sd * w[:, None], pts, rand, seite < 0)
        # 14.12. (user, Hyrule): the straight join over deleted edge points and the inner edge of tight bends
        # (P138-141 / P145-148 ran backwards) made the fence cross itself -> cut every short loop at the crossing
        # (the walls get the same from export_seaside._unfold)
        import rand_schleifen
        E, k_ = rand_schleifen.entschleifen(E, True, 12)
        if k_:
            print("Zaun %s: %d Schleifen abgeschnitten" % ("links" if seite < 0 else "rechts", k_))
        ref = np.array([h for h, _ok in hs])
        gh = bm.boden_hoehen(KW, E, ref, toleranz=30.0 * sc)
        Y = np.array([h if ok else r for (h, ok), r in zip(gh, ref)])
        nutzbar = [hs[i][1] and gh[i][1] and i not in frei for i in range(n)]
        if "textur" in z:
            kachel = H * z["kachel_rel"]
            P, UV, cum = [], [], 0.0
            for i in range(n):
                j = (i + 1) % n
                L = float(np.linalg.norm(E[j] - E[i]))
                if nutzbar[i] and nutzbar[j] and L > 1e-3:
                    a0 = [E[i][0], Y[i], E[i][1]]; a1 = [E[j][0], Y[j], E[j][1]]
                    b0 = [E[i][0], Y[i] + H, E[i][1]]; b1 = [E[j][0], Y[j] + H, E[j][1]]
                    u0, u1 = cum / kachel, (cum + L) / kachel
                    for tri, uv in (((a0, a1, b1), ((u0, 1), (u1, 1), (u1, 0))), ((a0, b1, b0), ((u0, 1), (u1, 0), (u0, 0)))):
                        P.append(tri); UV.append(uv)
                        P.append(tri[::-1]); UV.append(uv[::-1])          # both faces
                cum += L
            if P:
                out.append((z["textur"], None, np.array(P, float), np.array(UV, float),
                            np.full((len(P), 3, 4), 255, np.uint8)))
        else:
            arch, idx = z["modell"]
            teile = baukasten.model_parts({"archive": arch, "index": idx, "texmap": "_sms/texmap.json", "game": "sms"})
            allp = np.concatenate([t[2] for t in teile]).reshape(-1, 3)
            lo, hi = allp.min(0), allp.max(0)
            s_h = H / max(hi[1] - lo[1], 1e-6)
            for name, png, MP, MUV, MC in teile:
                P, UV, C = [], [], []
                for i in range(n):
                    j = (i + 1) % n
                    if z["art"] == "pfosten":
                        if i % z.get("jeder", 1) or not nutzbar[i]:
                            continue
                        Q = (MP - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]) * s_h
                        Q = Q + [E[i][0], Y[i], E[i][1]]
                    else:
                        sp_ = z.get("spanne", 1)
                        if i % sp_:
                            continue
                        j = (i + sp_) % n
                        if not all(nutzbar[(i + t) % n] for t in range(sp_ + 1)):
                            continue
                        ax = z.get("laengsachse", 2)
                        L = float(np.linalg.norm(E[j] - E[i]))
                        if L < 1e-3:
                            continue
                        q = MP - [(lo[0] + hi[0]) / 2, lo[1], (lo[2] + hi[2]) / 2]
                        t_ = (q[..., ax] - (lo[ax] - (lo[ax] + hi[ax]) / 2)) / max(hi[ax] - lo[ax], 1e-6)   # 0..1 along
                        quer = q[..., 2 if ax == 0 else 0] * s_h
                        d = (E[j] - E[i]) / L
                        nq = np.array([d[1], -d[0]])
                        x = E[i][0] + d[0] * t_ * L + nq[0] * quer
                        zz = E[i][1] + d[1] * t_ * L + nq[1] * quer
                        y = Y[i] + (Y[j] - Y[i]) * t_ + q[..., 1] * s_h
                        Q = np.stack([x, y, zz], -1)
                    P.append(Q); UV.append(MUV); C.append(MC)
                if P:
                    out.append((name, png, np.concatenate(P), np.concatenate(UV), np.concatenate(C)))
    return out


def boden_aus_optik(m, P, M, K, ohne):
    """floor = the look's own ground (3DS remakes: remodelled terrain), walls = steep triangles of the original
    collision (invisible borders stay). ohne: regex of look materials that are no floor (trees, fences, water)"""
    import re
    rx = re.compile(ohne, re.I)
    namen = [x["texture"].split("__")[-1] for x in m["materials"]]
    weg = np.array([bool(rx.search(n)) for n in namen] or [False])
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    ny = n[:, 1] / (np.linalg.norm(n, axis=1) + 1e-9)
    boden = P[(np.abs(ny) > 0.5) & ~weg[M]]
    nk = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    nky = nk[:, 1] / (np.linalg.norm(nk, axis=1) + 1e-9)
    waende = K[np.abs(nky) <= 0.5]
    print("Boden aus der Optik: %d Dreiecke, Wände aus der Original-Kollision: %d" % (len(boden), len(waende)))
    return np.concatenate([boden, waende]).astype(K.dtype)


def zaun_bild(k, m, lib, zname):
    """fence texture of the look, else of the original scene (3DS looks use the N64 fence image)"""
    from PIL import Image
    for mm_, ll in ((m, lib), (None, os.path.join(LIB, k.get("lib_kol", k["lib"])))):
        mm_ = mm_ or json.load(open(os.path.join(ll, "level.json")))
        for x in mm_["materials"]:
            if x["texture"] == zname and x.get("file"):
                return Image.open(os.path.join(ll, x["file"]))
    raise ValueError("Zauntextur %s nicht gefunden" % zname)


def kollision(lib):
    km, K, _c, _u, KM = bm.level_lesen(os.path.join(LIB, lib + "_kollision"))
    names = [x["texture"] for x in km["materials"]]
    nm = np.array([names[i] for i in KM]) if names else np.array([""] * len(K))
    grund = np.char.startswith(nm.astype(str), "kol_06")
    wasser = np.char.startswith(nm.astype(str), "kol_01")
    return K[~grund & ~wasser], K[wasser]


def bauen(key, ziel_ordner=None, eingaben_ordner=None):
    """build one track; ziel_ordner / eingaben_ordner: see tools/bauweg.py (default: its track folder)"""
    import bauweg
    return bauweg.mit_tabelle(STRECKEN, key, _bauen, ziel_ordner, eingaben_ordner)


def _bauen(key):
    k = STRECKEN[key]
    out = os.path.join(LIB, k["ordner"])
    import editor_schutz
    rp = os.path.join(out, "route.json")
    alt = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    schutz = editor_schutz.Schutz(alt)
    eigen_linie = schutz.eigen("points")
    lib = os.path.join(LIB, k["lib"])
    m, P, C, UV, M = bm.level_lesen(lib)
    K, W = kollision(k.get("lib_kol", k["lib"]))
    for em in k.get("extra_modelle", []):              # separate models of the map (Bianco's bridge): floor too
        if em.get("kollision"):
            _k = bm.level_lesen(os.path.join(LIB, em["kollision"]))[1]
            K = np.concatenate([K, _k])
            print("Zusatzmodell-Kollision %s: %d Dreiecke" % (em["kollision"], len(_k)))
        if em.get("belag"):
            K = np.concatenate([K, belag_dreiecke(em["belag"], "x")])
    if k.get("boden_optik"):
        K = boden_aus_optik(m, P, M, K, k["boden_optik"])
    if eigen_linie:
        # the user's own course line from the editor (user 2026-12-06 for Hyrule: "besser, wenn ich einen
        # Streckenverlauf festlege"): x/z and widths as drawn, heights from the floor profile below
        Q = np.array([q["p"] for q in alt["points"]], float)
        sc = float(alt["scale"])
        pts, ref_y = Q[:, [0, 2]].copy(), Q[:, 1] - bm.LIFT
        total = float(np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1).sum())
        print("Fahrlinie aus dem Editor: %d Punkte" % len(Q))
    else:
        import bauweg
        lin = json.load(open(bauweg.verlauf_pfad(out, os.path.join(VERLAUF, k["linie"] + "_verlauf_linie.json"))))
        R = np.array(lin["punkte"], float)
        sc = lin["laenge"] / ZIEL_RUNDE
        # the approved route's own heights (verlauf.py sampled them on the collision) are the reference for
        # the floor under each point - the chained search went under a hill in Bianco Hills
        R3 = np.column_stack([R[:, 0], np.array(lin["hoehen"], float), R[:, 1]])
        pts, ref_y, total = bm.schliessen_mit_hoehe(R3, bm.ABSTAND * sc)
        i0 = int(np.argmin(np.linalg.norm(pts - R[0], axis=1)))
        pts, ref_y = np.roll(pts, -i0, 0), np.roll(ref_y, -i0)
    hs = bm.boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
    # water: where the water surface lies above the floor found (or there is no floor), ride on the water
    hw = bm.boden_hoehen(W, pts, ref_y, toleranz=60.0 * sc) if len(W) else [(0, False)] * len(pts)
    nass = 0
    for i, ((h, ok), (w, wok)) in enumerate(zip(hs, hw)):
        if wok and (not ok or w > h):
            hs[i] = (w, True)
            nass += 1
    _n0 = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    _ny = np.abs(_n0[:, 1]) / (np.linalg.norm(_n0, axis=1) + 1e-12)
    _kb = np.concatenate([K[_ny >= 0.25], W]) if len(W) else K[_ny >= 0.25]
    _kw = K[_ny < 0.25]
    if not eigen_linie and k.get("wand_frei", True):
        # the automatic line ran through house walls (Bianco / Delfino / Termina, night 06./07.12.):
        # shift points sideways until no wall stands across the road at driving height
        import linie_reparieren
        _h = np.array([h if ok else r_ for (h, ok), r_ in zip(hs, ref_y)], float)
        pts, _h2, ber = linie_reparieren.wand_frei(pts, _h, _kb, K[_ny < 0.25], sc)
        if ber["verschoben"] or ber["noch_blockiert"]:
            print("Linie um Wände geführt: %d Punkte verschoben, noch blockiert: %s"
                  % (len(ber["verschoben"]), ber["noch_blockiert"]))
            ref_y = _h2
            hs = bm.boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
            hw = bm.boden_hoehen(W, pts, ref_y, toleranz=60.0 * sc) if len(W) else [(0, False)] * len(pts)
            for i, ((h, ok), (w, wok)) in enumerate(zip(hs, hw)):
                if wok and (not ok or w > h):
                    hs[i] = (w, True)
    s0 = 0 if eigen_linie else bm.flacher_start(hs, sc)
    if s0:
        pts, ref_y, hs = np.roll(pts, -s0, 0), np.roll(ref_y, -s0), hs[s0:] + hs[:s0]
        print("Start um %d Punkte verschoben (kein Gefälle zur Linie)" % s0)
    KW0 = np.concatenate([K, W]) if len(W) else K
    # rideable profile instead of jump rides (user test 2026-12-05): bridges over dips / gaps, ramps
    # in front of steps; the course line follows it
    # 25.12. (user: "warum können wir nicht einfach die unnötige Platte so entfernen, wie du sie eingebaut hast"):
    # route "bruecken_aus": [[von, bis], ...] route point ranges (own editor line) where no dip is bridged and no
    # ramp is built - the line rides the floor there (Hyrule Kp 103-109: the band over the dip had to be cut away)
    _sperre = None
    if alt.get("bruecken_aus"):
        if eigen_linie:
            _sperre = np.zeros(len(pts), bool)
            for a_, b_ in alt["bruecken_aus"]:
                _sperre[int(a_):int(b_) + 1] = True
            print("Keine Brücken/Rampen (bruecken_aus): %d Routenpunkte" % int(_sperre.sum()))
        else:
            print("bruecken_aus ignoriert: nur mit eigener Editor-Linie")
    for _durchgang in range(3):
        xs, g_, prof, own = fahrprofil(K, pts, hs, sc, W, ref_vorrang=eigen_linie, sperre=_sperre)
        prof = runden(prof, g_, sc)
        if os.environ.get("SET2_PROFIL"):                  # diagnosis: profile along the line
            np.savez(os.environ["SET2_PROFIL"], xs=xs, g=g_, p=prof, own=own, sc=sc)
        hs = [(float(prof[i * UNTER]), True) for i in range(len(pts))]
        half = np.full(len(pts), HALB)
        route_pts = [{"p": [round(float(x), 2), round(h + bm.LIFT, 2), round(float(z), 2)], "wl": HALB, "wr": HALB}
                     for (x, z), (h, _ok) in zip(pts, hs)]
        wl, wr, n_kante = bm.breite_auf_boden(KW0, pts, hs, half, half, sc)
        for q, a_, b_ in zip(route_pts, wl, wr):
            q["wl"], q["wr"] = round(float(a_), 1), round(float(b_), 1)
        print("Breite an Kanten begrenzt: %d Seiten" % n_kante)
        if eigen_linie:                                    # the user's widths
            for q, a_ in zip(route_pts, alt["points"]):
                q["wl"], q["wr"] = a_.get("wl", q["wl"]), a_.get("wr", q["wr"])
                for f_ in ("kl", "kr", "ol", "or"):        # boundary mode's edge points (09.12.): keep
                    if f_ in a_:
                        q[f_] = a_[f_]
            for em in k.get("extra_modelle", []):          # on a narrow bridge floor: the road fits on it
                bl = em.get("belag")
                if not bl:
                    continue
                hb = (bl["x"][1] - bl["x"][0]) / 2 / sc - 1.0
                for q, (x_, z_), (h_, _o) in zip(route_pts, pts, hs):
                    if bl["x"][0] <= x_ <= bl["x"][1] and bl["z"][0] <= z_ <= bl["z"][1] and abs(h_ - bl["y"]) < 5 * sc:
                        q["wl"], q["wr"] = round(min(q["wl"], hb), 1), round(min(q["wr"], hb), 1)
                # narrow gradually toward the bridge (at most 6 Riders per point, both ways round the lap)
                for _ in range(2):
                    for i_ in list(range(len(route_pts))) + list(range(len(route_pts) - 1, -1, -1)):
                        for sd in ("wl", "wr"):
                            nb = min(route_pts[i_ - 1][sd], route_pts[(i_ + 1) % len(route_pts)][sd])
                            route_pts[i_][sd] = round(min(route_pts[i_][sd], nb + 6.0), 1)
            wl, wr = np.array([q["wl"] for q in route_pts]), np.array([q["wr"] for q in route_pts])
        wo = bm.wand_oben(pts, hs, wl, wr, sc)
        for q, w_ in zip(route_pts, wo):
            if w_ < 40.0:
                q["wo"] = round(float(w_), 1)
        rides, frei = [], set()
        g_band = g_
        if k.get("luecken_band", True):
            # night 06./07.12. (like build_set3): holes without any floor under the line (Delfino's canal
            # crossings, Bianco point 25) get the visible band instead of a fall into the void
            leer = fahrprofil.leer.copy()
            _nk = np.cross(KW0[:, 1] - KW0[:, 0], KW0[:, 2] - KW0[:, 0])
            _Kb = KW0[np.abs(_nk[:, 1]) / (np.linalg.norm(_nk, axis=1) + 1e-12) > 0.5]
            for i, c in enumerate(boden_kandidaten(_Kb, xs)):
                if not ((c >= prof[i] - 40.0 * sc) & (c <= prof[i] + 5.0 * sc)).any():
                    leer[i] = True
            if leer.any():
                g_band = np.where(leer, np.minimum(g_, prof - 5.0 * sc), g_)
                print("Lückenband: %d Profilpunkte ohne Boden" % int(leer.sum()))
        band, band_uv = rampen(xs, g_band, prof, own, wl, wr, sc, steil=2.0 if k.get("luecken_band", True) else 1.0)
        n_band = int(((prof - g_) > 0.8 * sc).sum())
        print("Rampen/Brücken: %d Profilpunkte über dem Boden, %d Dreiecke" % (n_band, len(band)))
        if eigen_linie or not k.get("wand_frei", True):
            break
        # second look with the final profile (bridges over dips, ramps): the band may run through a wall
        import linie_reparieren
        _kb2 = np.concatenate([_kb, band]) if len(band) else _kb
        _hp = np.array([prof[i * UNTER] for i in range(len(pts))], float)
        pts2, _h3, ber = linie_reparieren.wand_frei(pts, _hp, _kb2, _kw, sc)
        if not ber["verschoben"]:
            break
        print("Profil-Durchgang %d: %d Punkte um Wände geführt, noch blockiert: %s"
              % (_durchgang + 1, len(ber["verschoben"]), ber["noch_blockiert"]))
        pts, ref_y = pts2, _h3
        hs = bm.boden_hoehen(K, pts, ref_y, toleranz=60.0 * sc)
        hw = bm.boden_hoehen(W, pts, ref_y, toleranz=60.0 * sc) if len(W) else [(0, False)] * len(pts)
        for i, ((h, ok), (w, wok)) in enumerate(zip(hs, hw)):
            if wok and (not ok or w > h):
                hs[i] = (w, True)
    # ---- look: everything inside the collision area (sky domes / far sea planes out)
    lo, hi = K.reshape(-1, 3).min(0), K.reshape(-1, 3).max(0)
    span = (hi - lo).max()
    cen = P.mean(1)
    rand = k.get("rand", 0.15)                 # 3DS looks: keep the mountains around the field
    inside = np.all((cen[:, [0, 2]] > lo[[0, 2]] - rand * span) & (cen[:, [0, 2]] < hi[[0, 2]] + rand * span), axis=1)
    inside &= cen[:, 1] < hi[1] + 0.5 * span
    mats = [x["texture"] for x in m["materials"]]
    praefix = bm._praefix([t for t in mats if t]) if len([t for t in mats if t]) > 1 else ""
    from PIL import Image
    parts, images, kurz = [], [], {}
    tag = {"oot": "z_", "mm": "z_", "sms": "s_"}.get(k["units"], "x_")
    for mi, t in enumerate(mats):
        sel = inside & (M == mi)
        if t and any(w in t.lower() for w in ("shadow", "kage")):
            continue        # shadow overlays multiply the ground in the original; Riders would draw them white
        if not sel.any():
            continue
        name = (tag + (t[len(praefix):] if t else "ohne"))[:31]
        while name in kurz.values():
            name = name[:27] + "_%03d" % len(kurz)
        kurz[t] = name
        Cs = C[sel]
        if k.get("deckend"):
            Cs = Cs.copy()
            Cs[..., 3] = 255
        parts.append((name, 0, P[sel], UV[sel], Cs))
        f = m["materials"][mi].get("file")
        if f and os.path.exists(os.path.join(lib, f)):
            images.append((name, Image.open(os.path.join(lib, f))))
    wo = k.get("wasser_optik")
    if wo:
        import baukasten
        from PIL import ImageChops
        for tex, png, WP, WUV, WC in baukasten.model_parts({"archive": wo["modell"][0], "index": wo["modell"][1],
                                                           "texmap": "_sms/texmap.json", "game": "sms"}):
            if wo["teil"] not in tex.lower():
                continue
            im = Image.open(png).convert("RGBA")
            farbe = Image.new("RGBA", im.size, tuple(wo["farbe"]) + (255,))
            im = ImageChops.multiply(im, farbe)
            im = Image.merge("RGBA", im.split()[:3] + (Image.new("L", im.size, 255),))
            wn = (tag + "wasser")[:31]
            images.append((wn, im))
            WC = WC.copy()
            WC[..., :3] = 255
            WC[..., 3] = wo["alpha"]
            parts.append((wn, 0, WP, WUV, WC))
            print("Wasser sichtbar: %d Dreiecke" % len(WP))
    for nr_em, em in enumerate(k.get("extra_modelle", [])):
        import baukasten
        n_em = 0
        for nr, (tex, png, EP, EUV, EC) in enumerate(baukasten.model_parts({"archive": em["modell"][0], "index": em["modell"][1],
                                                                           "texmap": "_sms/texmap.json", "game": k["units"]})):
            en = (tag + "zm%d_%s" % (nr_em, os.path.splitext(os.path.basename(png))[0].split("__")[-1] if png else "ohne%d" % nr))[:31]
            while en in [x[0] for x in images] and not png:
                en = en[:28] + "_%d" % nr
            if en not in [x[0] for x in images]:
                images.append((en, Image.open(png) if png and os.path.exists(png) else Image.new("RGBA", (8, 8), (255, 255, 255, 255))))
            parts.append((en, 0, EP, EUV, EC))
            n_em += len(EP)
            if em.get("belag") and nr == 0:            # plank floor with the model's (first) texture
                BP = belag_dreiecke(em["belag"], "x_sicht" if "x_sicht" in em["belag"] else "x")
                BUV = BP[:, :, [0, 2]] / em["belag"].get("uv", 256.0)
                parts.append((en, 0, BP, BUV, np.full((len(BP), 3, 4), 255, np.uint8)))
                n_em += len(BP)
        print("Zusatzmodell %s #%d sichtbar: %d Dreiecke" % (em["modell"][0], em["modell"][1], n_em))
    hm = k.get("himmel_modell")
    if hm:
        import baukasten
        # around the course (not the whole map with its sea planes: the far clip of the slot would cut a
        # dome of 4000+ units): course centre, radius = farthest course point + 400 Riders units
        alle = np.concatenate([p_[2] for p_ in parts]).reshape(-1, 3)
        c_ = (pts.min(0) + pts.max(0)) / 2
        mitte = np.array([c_[0], float(alle[:, 1].min()), c_[1]])
        R_ = float(np.linalg.norm(pts - c_, axis=1).max()) + 400.0 * sc
        teile = baukasten.model_parts({"archive": hm[0], "index": hm[1], "texmap": "_sms/texmap.json", "game": "sms"})
        r0 = max(float(np.abs(T_[:, :, [0, 2]]).max()) for _t, _p, T_, _u, _c in teile if _t == "ohne_textur")             if any(t_[0] == "ohne_textur" for t_ in teile) else 150000.0
        f_ = R_ / r0
        n_h = 0
        for nr, (tex, png, HP, HUV, HC) in enumerate(teile):
            hn = (tag + "himmel%d" % nr)[:31]
            if png and os.path.exists(png):
                images.append((hn, Image.open(png)))
            else:                                      # colour gradient only: white texture
                images.append((hn, Image.new("RGBA", (8, 8), (255, 255, 255, 255))))
                HUV = np.zeros_like(HUV)
            parts.append((hn, 0, HP * f_ + mitte, HUV, HC))
            n_h += len(HP)
        print("Himmelskuppel: %d Dreiecke, Radius %.0f Riders" % (n_h, R_ / sc))
    if len(band):
        smi, rep = strassen_material(P, UV, M, mats, pts, hs)
        if smi is not None and mats[smi] in kurz:
            parts.append((kurz[mats[smi]], 0, band, band_uv * (rep or 0.02), np.full((len(band), 3, 4), 255, np.uint8)))
            print("Rampen sichtbar mit Textur", kurz[mats[smi]])
    # ---- guard rails (fences of the source game) along the corridor edges: look only, the invisible
    # corridor walls stand at the same place
    KW = np.concatenate([K, W, band]) if len(band) else KW0
    n_zaun = 0
    for zname, png, ZP, ZUV, ZC in zaun_teile(k, pts, hs, wl, wr, frei, KW, sc,
                                                  rand=route_pts if eigen_linie else None):
        if png is None:                                   # Zelda: a texture of the map itself
            # own material "z_zaun" always (17.12.: the 3DS fence image is also a map texture -> its short name
            # z_saku_.. was taken by "zaeune_entfernen" together with the original fences)
            zk = ("zaun", zname)
            if zk not in kurz:
                kurz[zk] = (tag + "zaun")[:31]
                images.append((kurz[zk], zaun_bild(k, m, lib, zname)))
            zname = kurz[zk]
        else:                                             # Sunshine: a model's texture
            kn = (tag + "zaun_" + os.path.splitext(os.path.basename(png))[0].split("__")[-1])[:31]
            if kn not in [x[0] for x in images]:
                images.append((kn, Image.open(png)))
            zname = kn
        parts.append((zname, 0, ZP, ZUV, ZC))
        n_zaun += len(ZP)
    if n_zaun:
        print("Zaun: %d Dreiecke" % n_zaun)
    import set2_extras
    Kf = np.concatenate([K, W, band]) if len(band) else KW0
    gesperrt = [i for i in range(len(pts)) if prof[i * UNTER] - g_[i * UNTER] > 0.8 * sc]
    ex_parts, ex_images, ex_felder = set2_extras.ausstatten(
        pts, hs, wl, wr, sc, Kf, gesperrt=gesperrt, name=k["name"],
        eigene_schienen=alt.get("rails") if schutz.eigen("rails") else None,
        eigene_rampen=alt.get("ramps") if schutz.eigen("ramps") else None, schilder=k.get("schilder", True), fass_rand=k.get("fass_rand", 4.0))
    parts += ex_parts
    images += [im for im in ex_images if im[0] not in [i[0] for i in images]]
    KK = bm.nahe(bm.teilen(bm.nahe(np.concatenate([K, band]) if len(band) else K, pts, (HALB + 80) * sc), bm.TEILEN * sc), pts, (HALB + 80) * sc)
    # 14.12. (Termina, user: riders bounce off the tall grass): route "kollision_weg" entries with "waende_weg" -
    # steep collision triangles whose three corners lie in the outline (x, z level units) go, like build_mkdd
    for w_ in alt.get("kollision_weg") or ():
        if w_.get("waende_weg") and len(KK):
            poly = np.asarray(w_["punkte"], float)
            drin = np.ones(len(KK), bool)
            ecken = [KK.mean(1)] if w_.get("mitte") else [KK[:, e] for e in range(3)]   # "mitte": centre inside
            for mk in ecken:
                ecke = np.zeros(len(KK), bool)
                for (x0, z0), (x1, z1) in zip(poly, np.roll(poly, -1, axis=0)):
                    kreuzt = (z0 > mk[:, 2]) != (z1 > mk[:, 2])
                    xs_ = x0 + (mk[:, 2] - z0) * (x1 - x0) / ((z1 - z0) if z1 != z0 else 1e-12)
                    ecke ^= kreuzt & (mk[:, 0] < xs_)
                drin &= ecke
            nv3 = np.cross(KK[:, 1] - KK[:, 0], KK[:, 2] - KK[:, 0])
            drin &= np.abs(nv3[:, 1]) <= 0.5 * (np.linalg.norm(nv3, axis=1) + 1e-12)     # walls only
            if w_.get("max_hoehe"):                   # only low walls (Riders units): kerbs / ridges, not cliffs
                drin &= np.ptp(KK[:, :, 1], axis=1) <= float(w_["max_hoehe"]) * sc
            if w_.get("normale"):
                rv = np.asarray(w_["normale"], float)
                drin &= np.abs(nv3[:, [0, 2]] @ rv) > 0.85 * np.linalg.norm(nv3[:, [0, 2]], axis=1) * np.linalg.norm(rv)
            print("Wände entfernt (kollision_weg): %d Dreiecke" % int(drin.sum()))
            KK = KK[~drin]
    parts.append(("kol_boden", 1, KK, np.zeros((len(KK), 3, 2)), np.full((len(KK), 3, 4), 255, np.uint8)))
    if len(W):
        W = bm.nahe(bm.teilen(bm.nahe(W, pts, (HALB + 80) * sc), bm.TEILEN * sc), pts, (HALB + 80) * sc)
        parts.append(("kol_wasser", 2, W, np.zeros((len(W), 3, 2)), np.full((len(W), 3, 4), 255, np.uint8)))
    if os.path.isdir(os.path.join(out, "tex")):
        shutil.rmtree(os.path.join(out, "tex"))
    meta = export_level.write_level_np(parts, ["optik", "kollision", "wasser"], out, images,
                                       "set2:" + k["lib"], k["units"])
    n = meta["triangles"]
    import rezept                       # fresh level -> fresh nachschritte.json (else every rebuild appended
    rezept.neu(out)                     # add_editor_models/sky_png once more, 13.12.)
    raw = bytearray(open(os.path.join(out, "level.bin"), "rb").read())
    lay = np.frombuffer(bytes(raw[n * 72:n * 73]), np.uint8)
    F = np.select([lay == 0, lay == 2], [2, 1], 8).astype(np.uint8)   # flag 8: steep collision = solid walls
    raw[n * 73:n * 74] = F.tobytes()
    open(os.path.join(out, "level.bin"), "wb").write(raw)
    if alt.get("zaeune_entfernen"):
        # 14.12. (user, Hyrule: black original fences seen in the editor): the fences the exporter removes
        # (route "zaeune_entfernen", look + their wall collision) go out of level.bin already, editor = game
        import ausschnitt as au_
        import export_seaside as es_
        rp_ = os.path.join(out, "route.json")
        r_ = json.load(open(rp_, encoding="utf-8")) if os.path.exists(rp_) else {}
        if r_.get("zaeune_entfernen") != alt["zaeune_entfernen"]:
            r_ = dict(r_, zaeune_entfernen=alt["zaeune_entfernen"], scale=sc)
            json.dump(r_, open(rp_, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
        meta_, A_ = au_.lesen(out)
        weg_ = es_.zaun_maske(out, meta_, A_["pos"], A_["lay"], A_["mat"])
        if weg_.any():
            B_ = {k_: v_[~weg_] for k_, v_ in A_.items()}
            nt_ = len(B_["pos"])
            meta_["triangles"], meta_["vertices"] = nt_, 3 * nt_
            cnt_ = np.bincount(B_["mat"].astype(int), minlength=len(meta_["materials"]))
            meta_["ranges"] = [[int(cnt_[:i].sum()), int(cnt_[i])] for i in range(len(cnt_))]
            open(os.path.join(out, "level.bin"), "wb").write(au_.roh(B_))
            json.dump(meta_, open(os.path.join(out, "level.json"), "w"), indent=1)
            n = nt_
    D = np.array([[q["p"][0], q["p"][1] - bm.LIFT + strecke_bauen.LIFT * sc, q["p"][2]] for q in route_pts])
    objs = strecke_bauen.auto_objects(D, sc, True)
    # item boxes and dash panels on the floor right under their own position (on slopes the course line's
    # height beside the line was off by up to 19); the originals sit on the floor (Metal City)
    boden_obj = [o for o in objs if o["type"] in (strecke_bauen.ITEM, strecke_bauen.PANEL)]
    if boden_obj:
        KW = np.concatenate([K, W, band]) if len(band) else (np.concatenate([K, W]) if len(W) else K)
        bh = bm.boden_hoehen(KW, np.array([[o["pos"][0] * sc, o["pos"][2] * sc] for o in boden_obj]),
                             np.array([o["pos"][1] * sc for o in boden_obj]), toleranz=30.0 * sc)
        for o, (h, ok) in zip(boden_obj, bh):
            if ok:
                o["pos"][1] = round(float(h / sc) + (0.0 if o["type"] == strecke_bauen.ITEM else 0.2), 3)
    if frei:            # no item boxes / dash panels hanging in the air over the jumps (rings may stay)
        Pr = np.array([q["p"] for q in route_pts]) / sc
        objs = [o for o in objs if o["type"] == strecke_bauen.RING
                or int(np.argmin(np.linalg.norm(Pr - np.array(o["pos"]), axis=1))) not in frei]
    objs += ex_felder["objects"]
    route = {"scale": round(float(sc), 4), "units": k["units"], "name": k["name"], "points": route_pts,
             "sections": [], "ramps": [], "rides": rides, "rails": [], "shortcuts": [], "objects": objs,
             "objects_auto": False, "max_tex": 256, "kollision_original": True, "sky": strecke_bauen.SKY_KIND.get(k["himmel"]),
             "quelle": {"lib": k["lib"], "verlauf": k["linie"] + "_verlauf_linie.json",
                        "erzeugt_von": "tools/build_set2.py"}}
    if k.get("sky_stage"):
        route["sky_stage"], route["sky_replace"] = k["sky_stage"], True
    for f in ("ramps", "ramp_kickers", "rail_paths", "rails"):
        route[f] = ex_felder[f]
    route["luecken_fahrten"] = False         # drops from roofs / cliffs: fall onto the ground below
    for f in ("weltenteile", "uv_scroll", "model_swaps", "vorschau_auto", "vorschau_kamera", "ausschnitte", "models"):   # editor-only fields
        if f in alt:
            route[f] = alt[f]
    if schutz.eigen("rides"):
        route["luecken_fahrten"] = alt.get("luecken_fahrten", False)
    schutz.abschliessen(route, selbst=("points",))    # the user's line (x/z, widths) / rides / rails / ramps / objects
    json.dump(route, open(rp, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    import streckenbau                               # library models placed in the Strecken-Editor (2026-12-09:
    streckenbau.DIR = out                            # were missing on every Nintendo track)
    streckenbau.add_editor_models(route)
    try:
        import sky_png
        sky_png.sky_png(route.get("sky_stage") or k["region"], out, route.get("sky") or False)   # 14.12. own sky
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
    print("%s: Massstab 1/%.1f, Runde %.0f Riders, %d Routenpunkte (%d über Wasser, Band %d), Optik %d + "
          "Kollision %d + Wasser %d Dreiecke, %d Objekte"
          % (k["name"], sc, total / sc, len(route_pts), nass, n_band, int((lay == 0).sum()), len(KK), len(W), len(objs)))


if __name__ == "__main__":
    import bauweg
    _namen, _ziel, _eingaben = bauweg.cli(sys.argv[1:])
    for a in _namen or list(STRECKEN):
        bauen(a, _ziel, _eingaben)
