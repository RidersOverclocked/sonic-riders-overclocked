"""Builds the Seaside Hill stage archives 8X / 8XM / 8XV (SEGA region variant).

Inputs (strecken/seaside_hill/): level.bin + level.json (tools/export_level.py),
route.json (Strecken-Editor.html). Base: the Sega Carnival archives (8, 8M, 8V),
whose object models, effects and textures stay in place.

Replaced groups:
  0x71  collision: level floors along the route corridor (+ sea) and invisible
        walls on the corridor edges; second file (gimmick collision) emptied
  0x72  camera collision: emptied
  0xD2  course line, 0xDC AI line: the route (point to point: the line returns
        from the goal far below the level to the start, so nobody is ever
        matched to the return part)
  0x131 object layout: only the start gate at the route start
  0xC8/0xCA/0xCB/0xCC paths: emptied, 0xC9: path rides from route.json
  0xA5/0xA7 stage model: tools/gno.py (when available)

Coordinates: Riders = Heroes / scale (route.json "scale", default 7).

Usage: python tools/export_seaside.py [--no-model]
"""
import json
import bisect
import math
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import collision  # noqa: E402
import cpath  # noqa: E402
import paths  # noqa: E402
import rides as rides_mod  # noqa: E402
import gctex  # noqa: E402
import gno  # noqa: E402
import weltenteile  # noqa: E402
import rundenwechsel  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
SRC = os.path.join(ROOT, "strecken", "seaside_hill")
BASE = os.path.join(ROOT, "extracted_us", "files", "8")
OUT = os.path.join(ROOT, "work", "us", "stages", "8X")
SMOOTH_STEP = 3.0                # spacing of the smooth course line for walls / floor choice (Riders units)
LIFT = 15.0                      # editor: route points float this far above the surface (Heroes units)
CELL = 170.0                     # collision mesh grid (Riders units)
MAX_TRIS = 240                   # triangles per collision mesh (originals: up to 522)
KANTEN_WAND = True               # corridor walls pulled in to the floor's edge where it drops off beside the road
DEEP_FLOOR = 80.0                # floor up to this far below the line is kept where nothing lies above it
WALL_LOW, WALL_HIGH = 15.0, 40.0  # invisible walls below / above the corridor edge (Riders units)
FLOOR_MIN_NY = 0.25              # steeper surfaces are no floor (walls come from the corridor)
SINK = 3000.0                    # return line depth below the level
PRE_START = 60.0                 # start grid area behind the first route point (Riders units)


# ------------------------------------------------------------------ input
# ------------------------------------------------------------------ ramps = one object each (2026-12-09)
# User 2026-12-09: a ramp is ONE entry in route.ramps; its visible model is made here from exactly that entry
# (same corners as ramp_kickers). Old ramp models baked into level.bin are dropped at export: the set-2/3
# wedges (textures x_rampe_*) and the Baukasten ramp pieces (bauplan names below, matched triangle by triangle).
RAMPEN_TEILE = ("Weit-Rampe", "Hoch-Rampe", "Fliegerampe", "Trick-Rampe")
RAMPE_TEX = ("x_rampe_trick", "x_rampe_flug", "x_rampe_seite", "x_rampe_flugplatte", "x_rampe_weit", "x_rampe_hoch")
_LEVEL_CACHE = {}


def _rampen_typ(r):
    return "FLY" if r.get("fly") else r.get("type", "FF")


# fly ramp = flat plate like the originals (A1, user 15.12.: "Im Original sind die Fly Rampen so klein, dass man als
# ein anderer Charakter einfach drüberfahren kann ohne herunterzufallen und Tempo zu verlieren"; Green Cave plate
# ~24 x 25, rise ~3, Splash Canyon plates 7 x 6). route values only as upper limits, route.json unchanged.
# 15.12. second form (user drives with Tails / Super Sonic: "In Toxic bin ich sofort abgehoben, in Green Cave erst nach
# der Rampe"; measured in the originals' collision): a short ~15 deg kicker of normal road (Splash Canyon 4 over 12,
# White Cave 3 over 12) with the 0x11 trigger only as a strip at the top edge (Splash 3-4 deep x 5.5-7 wide, White
# Cave 1 x 12.5, Night Chase 4 x 9; Green Cave alone has its whole 12.5 x 22 plate 0x11). Flight starts at the edge.
FLY_HALB = float(os.environ.get("OC_FLY_HALB", "10"))
FLY_HOCH = float(os.environ.get("OC_FLY_HOCH", "3.5"))
FLY_LANG = float(os.environ.get("OC_FLY_LANG", "12"))
FLY_STREIFEN = float(os.environ.get("OC_FLY_STREIFEN", "4"))   # depth of the 0x11 strip at the top edge (0 = all)
# back slope behind the fly plate (normal road, kind 0): speed / power characters roll down instead of
# jumping off the 2.5 edge (Dolphin 15.12. Toxic ramp 2: little jump, tempo 1.0 -> 0.51 vs 0.80 beside). 0 = off
FLY_RUECK = float(os.environ.get("OC_FLY_RUECK", "12"))
FLY_BILD = ("strecken/original_04_green_cave/tex/st04_fly01.png", "strecken/kopie_04_green_cave/tex/st04_fly01.png")


# A3 optional jump surface (collision type 9, kind 2; 31 original surfaces, two forms): route ramps type "OPT" with
# "form": "kante" = flat strip at a step edge (ny 1.0, ~20-40 wide x 5 deep, no visible body), "rampe" = small
# ramp (ny ~0.96, median 20 x 10 x 2.9). Stunt possible, not needed (Metal City before the tunnel).
OPT_KANTE = (15.0, 0.0, 5.0)        # half width, height, length
OPT_RAMPE = (10.0, 2.9, 10.0)


def _rampen_mass(r, typ):
    """(half width, height, length) of a route ramp as the export builds it"""
    if typ == "OPT":
        hw, hh, L = OPT_KANTE if r.get("form", "kante") == "kante" else OPT_RAMPE
        return float(r.get("half_width", hw)), (0.0 if r.get("form", "kante") == "kante" else float(r.get("height", hh))), \
            float(r.get("length", L))
    if typ == "FLY":
        return (min(float(r.get("half_width", FLY_HALB)), FLY_HALB), min(float(r.get("height", FLY_HOCH)), FLY_HOCH),
                min(float(r.get("length", FLY_LANG)), FLY_LANG))
    return float(r.get("half_width", 9.0)), float(r.get("height", 4.5)), float(r.get("length", 14.0))


RAMPE_VERSENKT = 0.5     # front edge this far below the lowest floor under it (Riders units, GC test 15.12.)
_RAMPEN_VORN = {}


def rampen_vorn(src, route=None):
    """15.12. (GC test: on X-3 / 2-4 the wedge's front edge hovered just above the road, riders drove under the
    kicker): per route ramp the floor of level.bin (collision triangles, old ramp models left out) under the front
    edge - both corners, half and middle of the width and 1.5 before the edge, the lowest hit within 4 below /
    2 above the ramp point -> front edge RAMPE_VERSENKT below it (never higher than before; the top stays).
    Ramps with "hoehe_fest": true or "original" keep their height. -> [{"alt", "boden", "neu"}] (Riders units,
    boden/neu None = unchanged)."""
    import numpy as np
    src = src or SRC
    route = route or json.load(open(os.path.join(src, "route.json")))
    ramps = route.get("ramps", [])
    key = (os.path.abspath(src), json.dumps(ramps, sort_keys=True)) + tuple(
        os.path.getmtime(os.path.join(src, f)) if os.path.exists(os.path.join(src, f)) else 0
        for f in ("level.bin", "bauplan.json"))
    if key in _RAMPEN_VORN:
        return _RAMPEN_VORN[key]
    sc = route.get("scale", 7) or 7
    out = []
    T = None
    if ramps and os.path.exists(os.path.join(src, "level.bin")):
        meta = json.load(open(os.path.join(src, "level.json")))
        d = open(os.path.join(src, "level.bin"), "rb").read()
        nv, nt = meta["vertices"], meta["triangles"]
        if nv == 3 * nt:
            pos = np.frombuffer(d, "<f4", nv * 3, 0).reshape(nt, 3, 3)
            flg = np.frombuffer(d, np.uint8, nt, nv * 24 + nt)
            mat = np.frombuffer(d, "<u2", nt, nv * 24 + 2 * nt)
            ok = ~alte_rampen_maske(src, meta, pos, mat) & ((flg & 6) == 0)
            T = pos[ok].astype(np.float64) / sc
            nr = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
            T = T[np.abs(nr[:, 1]) / (np.linalg.norm(nr, axis=1) + 1e-12) > 0.5]
    if T is not None and len(T):
        a_, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
        lo, hi = T.min(1), T.max(1)
    for r in ramps:
        typ = _rampen_typ(r)
        p = [v / sc for v in r["p"]]
        ng = float(r.get("neigung", 0.0))
        lift = float(r.get("lift", 0.4 if "neigung" not in r else 0.15))
        alt = p[1] + lift
        e = {"alt": alt, "boden": None, "neu": None}
        out.append(e)
        if T is None or not len(T) or r.get("original"):
            continue
        h = math.radians(r.get("heading", 0.0))
        f = (math.sin(h), math.cos(h))
        nx, nz = -f[1], f[0]
        w = _rampen_mass(r, typ)[0]
        qu = float(r.get("quer", 0.0))
        hs = []
        for vor in (0.0, 1.5):
            for g in ((-1, -0.5, 0, 0.5, 1) if vor == 0 else (-1, 0, 1)):
                x, z = p[0] + nx * w * g - f[0] * vor, p[2] + nz * w * g - f[1] * vor
                m = (lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z)
                if not m.any():
                    continue
                A, E1, E2 = a_[m], e1[m], e2[m]
                det = E1[:, 0] * E2[:, 2] - E1[:, 2] * E2[:, 0]
                okd = np.abs(det) > 1e-9
                dx, dz = x - A[:, 0], z - A[:, 2]
                u = np.where(okd, (dx * E2[:, 2] - dz * E2[:, 0]) / np.where(okd, det, 1), -1)
                v = np.where(okd, (E1[:, 0] * dz - E1[:, 2] * dx) / np.where(okd, det, 1), -1)
                hit = okd & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6)
                y = (A[:, 1] + u * E1[:, 1] + v * E2[:, 1])[hit]
                y = y[(y >= p[1] - 4.0) & (y <= p[1] + 2.0)]
                if len(y):
                    hs.append(float(y.max()) - qu * w * g)   # road surface here, as front-edge height at the middle
                                                            # (15.12. "quer": the corner sits qu*w*g above it)
        if hs:
            e["boden"] = min(hs)
            if not r.get("hoehe_fest"):
                e["neu"] = min(alt, e["boden"] - RAMPE_VERSENKT)
    _RAMPEN_VORN[key] = out
    return out


# 15.12. (user: "die hohen Rampen eher so kreisförmig nach oben ... viertelkreismäßig"; "Und ja, der Umbau darf
# passieren"): high ramps (BF) are a quarter circle like the originals (27 original BF surfaces: 3-5 facets, the
# angle rising evenly from ~10-30 deg to 53-58 deg), far ramps (FF) stay one flat plane (16 originals, ~15 deg).
# One formula for the look, the kicker and the editor (Strecken-Editor rampProfil): circle angle BF_WINKEL[0] ->
# [1] in BF_FACETTEN equal steps, stretched to the ramp's length and height; steepest facet <= BF_MAX_GRAD.
BF_WINKEL = (10.0, 55.0)
BF_FACETTEN = 5
BF_MAX_GRAD = 60.0
# textures (user 15.12.: "die zweite für die hohen Rampen und die dritte für die weite Rampe ... Dann zeigt einem die
# Rampe, wohin man lenken muss"): Splash Canyon's own ramp textures from the user's import (ROM), never shipped;
# chevrons down the ramp on BF (st02_ffkick_01y, its BF texture), up the ramp on FF (st02_ffkick_02y). Without the
# import the generated ones of set2_extras.
RAMPE_BILD = {"x_rampe_hoch": "st02_ffkick_01y", "x_rampe_weit": "st02_ffkick_02y"}
RAMPE_BILD_ORDNER = ("strecken/original_02_splash_canyon/tex", "strecken/kopie_02_splash_canyon/tex")
RAMPE_KACHEL = {"x_rampe_weit": 7.5, "x_rampe_trick": 8.0}     # Riders units per texture repeat up the ramp
                                                                # (Splash Canyon FF 0.133-0.152 per unit); BF: once
# 24.12. (user "4: Ja"): wedge sides / back as walls (rampen_waende) and wooden planks laid flat over them
RAMPE_SEITE_KACHEL = 4.0     # Riders units per plank image (u along the ramp / across the back, v height)
KEIL_WAND_AB = 0.0           # walls only this far above the floor under the ramp (0 = whole face)


def rampen_profil(r, typ=None, L=None, H=None):
    """[(along 0..1, up 0..1)] of the ramp's top from the front edge to the top edge: BF quarter circle, else
    straight. Same in the editor (rampProfil)."""
    typ = typ or _rampen_typ(r)
    if typ != "BF" or r.get("gerade"):
        return [(0.0, 0.0), (1.0, 1.0)]
    if L is None or H is None:
        _w, H, L = _rampen_mass(r, typ)
    a0, a1 = (math.radians(v) for v in BF_WINKEL)
    for _k in range(40):                              # flatten until the steepest facet is <= BF_MAX_GRAD
        sx, sy = math.sin(a1) - math.sin(a0), math.cos(a0) - math.cos(a1)
        P = [((math.sin(a0 + (a1 - a0) * k / BF_FACETTEN) - math.sin(a0)) / sx,
              (math.cos(a0) - math.cos(a0 + (a1 - a0) * k / BF_FACETTEN)) / sy) for k in range(BF_FACETTEN + 1)]
        steil = max(math.degrees(math.atan2((P[k + 1][1] - P[k][1]) * H, (P[k + 1][0] - P[k][0]) * L))
                    for k in range(BF_FACETTEN))
        if steil <= BF_MAX_GRAD or a1 - a0 < math.radians(2):
            break
        a1 -= math.radians(1.0)
        a0 = max(0.0, a0 - math.radians(0.5))
    return P


def _rampen_oben(r, typ, p, f, nx, nz, w, hh, L, ya, lift, qu, ng):
    """top points of a ramp (Riders units): [(left, right)] per profile point, front edge at ya, top edge at
    floor + ng*L + hh + lift; sideways slope qu (rise per unit to the right)"""
    yq = p[1] + ng * L + lift
    out = []
    for t, u in rampen_profil(r, typ, L, hh):
        c = (p[0] + f[0] * L * t, p[2] + f[2] * L * t)
        y = ya + (yq - ya) * t + hh * u
        out.append(tuple((c[0] + nx * w * g, y + qu * w * g, c[1] + nz * w * g) for g in (-1, 1)))
    return out


def rampen_keile(ramps, sc, vorn=None):
    """visible wedge per ramp (level units): top exactly on the kicker surface of ramp_kickers (BF: the facets of
    rampen_profil), front face down to the floor, two sides -> [(texture, P (3,3), UV (3,2))]"""
    out = []
    for i, r in enumerate(ramps):
        if r.get("original"):                        # 13.12.: the source game's own slope is the ramp (no wedge)
            continue
        typ = _rampen_typ(r)
        if typ == "OPT" and r.get("form", "kante") == "kante":
            continue                                 # edge strip: collision only, no visible body
        p = [v / sc for v in r["p"]]
        h = math.radians(r.get("heading", 0.0))
        f = (math.sin(h), 0.0, math.cos(h))
        nx, nz = -f[2], f[0]
        w, hh, L = _rampen_mass(r, typ)
        ng = float(r.get("neigung", 0.0))
        lift = float(r.get("lift", 0.4 if "neigung" not in r else 0.15))
        q = (p[0] + f[0] * L, p[1] + ng * L, p[2] + f[2] * L)
        ya = vorn[i]["neu"] if vorn and vorn[i]["neu"] is not None else p[1] + lift   # 15.12.: sunk front edge
        qu = float(r.get("quer", 0.0))                # 15.12.: rise per unit to the right (side +1), like the editor
        O = _rampen_oben(r, typ, p, f, nx, nz, w, hh, L, ya, lift, qu, ng)
        (a0, a1), (b0, b1) = O[0], O[-1]
        g0, g1 = [(q[0] + nx * w * g, q[1] - 1.5 + qu * w * g, q[2] + nz * w * g) for g in (-1, 1)]
        tris = []
        if typ == "FLY":                             # the original plate image once over the whole plate
            tex = "x_rampe_flugplatte"
            tris = [(tex, (a0, a1, b1), ((0, 1), (1, 1), (1, 0))), (tex, (a0, b1, b0), ((0, 1), (1, 0), (0, 0)))]
        else:
            # v falls up the ramp like on the originals (Splash Canyon: image top = top edge), u across
            tex = {"FF": "x_rampe_weit", "BF": "x_rampe_hoch"}.get(typ, "x_rampe_trick")
            lang = [0.0]
            for k in range(len(O) - 1):
                lang.append(lang[-1] + math.dist(O[k][0], O[k + 1][0]))
            kach = RAMPE_KACHEL.get(tex, lang[-1] or 1.0)
            V = [(lang[-1] - x) / kach for x in lang]
            for k in range(len(O) - 1):
                (c0, c1), (d0, d1) = O[k], O[k + 1]
                tris += [(tex, (c0, c1, d1), ((0, V[k]), (1, V[k]), (1, V[k + 1]))),
                         (tex, (c0, d1, d0), ((0, V[k]), (1, V[k + 1]), (0, V[k + 1])))]
        side = [(b0, b1, g1), (b0, g1, g0)]           # front face
        for k in range(len(O) - 1):                   # side walls down to the foot line (front edge -> g0/g1)
            t0 = (O[k][0][0] - a0[0]) * f[0] + (O[k][0][2] - a0[2]) * f[2]
            t1 = (O[k + 1][0][0] - a0[0]) * f[0] + (O[k + 1][0][2] - a0[2]) * f[2]
            s0, s1 = (t0 / L if L else 0.0), (t1 / L if L else 1.0)
            u0 = [tuple(a + (g - a) * s0 for a, g in zip(A, G)) for A, G in ((a0, g0), (a1, g1))]
            u1 = [tuple(a + (g - a) * s1 for a, g in zip(A, G)) for A, G in ((a0, g0), (a1, g1))]
            (T0, T1), (N0, N1) = O[k], O[k + 1]
            side += [(T0, N0, u1[0]), (T0, u1[0], u0[0]), (T1, u1[1], N1), (T1, u0[1], u1[1])]
        def _uv_seite(t):                           # 24.12.: planks laid flat (u along / across, v height)
            nn = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            quer = abs(nn[0] * f[0] + nn[2] * f[2]) > abs(nn[0] * nx + nn[2] * nz)   # back / front face
            return tuple((((v[0] - p[0]) * nx + (v[2] - p[2]) * nz) if quer else ((v[0] - p[0]) * f[0] + (v[2] - p[2]) * f[2]))
                         / RAMPE_SEITE_KACHEL for v in t), tuple(-(v[1] - p[1]) / RAMPE_SEITE_KACHEL for v in t)
        for t in side:
            if len({tuple(round(c, 6) for c in v) for v in t}) == 3:   # drop the degenerate one at the front edge
                U_, V_ = _uv_seite(t)
                tris.append(("x_rampe_seite", t, tuple(zip(U_, V_))))
        if typ == "FLY" and FLY_RUECK > 0:          # back slope down to the floor
            e = (q[0] + f[0] * FLY_RUECK, q[1] + ng * FLY_RUECK - 0.3, q[2] + f[2] * FLY_RUECK)
            e0, e1 = [(e[0] + nx * w * g, e[1] + qu * w * g, e[2] + nz * w * g) for g in (-1, 1)]
            for t in ((b0, b1, e1), (b0, e1, e0), (b0, e0, g0), (b1, g1, e1)):
                U_, V_ = _uv_seite(t)
                tris.append(("x_rampe_seite", t, tuple(zip(U_, V_))))
        for tx, t, uv in tris:
            n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            if (tx != "x_rampe_seite" or (typ == "FLY" and t[0] in (b0, b1) and t[1] in (b1, e1, b0, e0)
                                           and t[2] in (e1, e0))) and n[1] < 0:
                t, uv = (t[0], t[2], t[1]), (uv[0], uv[2], uv[1])
            out.append((tx, [[c * sc for c in v] for v in t], uv))
    return out


def rampen_waende(route, sc):
    """24.12. (user "4: Ja"): the steep wedge faces of rampen_keile (sides, back; not the kicker top, not the FLY
    back slope) as walls in Riders units for build_collision - the same geometry the eye sees. Only routes with
    ramp_kickers (like the wedges). KEIL_WAND_AB > 0 keeps the lowest part of each face free (clipped there)."""
    route = route or {}
    if not route.get("ramp_kickers"):
        return []
    ramps = route.get("ramps", [])
    vorn = rampen_vorn(SRC, route)
    out = []
    for i, r in enumerate(ramps):
        p = [v / sc for v in r["p"]]
        h = math.radians(r.get("heading", 0.0))
        fx, fz, ng = math.sin(h), math.cos(h), float(r.get("neigung", 0.0))
        for tx, t, _uv in rampen_keile([r], sc, [vorn[i]] if vorn else None):
            if tx != "x_rampe_seite":
                continue
            t = [tuple(c / sc for c in v) for v in t]
            n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            if abs(n[1]) >= 0.7 * math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2):   # flat: FLY back slope stays floor
                continue
            if KEIL_WAND_AB <= 0:
                out.append(tuple(t))
                continue
            hoch = [v[1] - (p[1] + ng * ((v[0] - p[0]) * fx + (v[2] - p[2]) * fz)) - KEIL_WAND_AB for v in t]
            poly = []                                  # clip the triangle to hoch >= 0
            for k in range(3):
                a, b, da, db = t[k], t[(k + 1) % 3], hoch[k], hoch[(k + 1) % 3]
                if da >= 0:
                    poly.append(a)
                if (da >= 0) != (db >= 0):
                    s = da / (da - db)
                    poly.append(tuple(a[j] + (b[j] - a[j]) * s for j in range(3)))
            out += [(poly[0], poly[k], poly[k + 1]) for k in range(1, len(poly) - 1)]
    return out


def _bauplan_rampen(src):
    """triangle keys (rounded corners, level units) of the Baukasten ramp pieces in bauplan.json"""
    bp = os.path.join(src, "bauplan.json")
    if not os.path.exists(bp):
        return set()
    import numpy as np
    import baukasten
    plan = json.load(open(bp, encoding="utf-8"))
    keys = set()
    for it in plan.get("placed", []):
        pc = plan["pieces"].get(it["piece"], {})
        if pc.get("name") not in RAMPEN_TEILE:
            continue
        m = baukasten.inst_matrix(it)
        for _n, _u, P, _uv, _c in baukasten.piece_parts(pc):
            Q = (np.asarray(P, float).reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
            for t in Q.astype(np.float32):
                keys.add(tuple(sorted(tuple(round(float(c), 1) for c in v) for v in t)))
    return keys


# Zelda fields: the original fences ("saku") go, look and collision (user 2026-12-12: "auf den Ebenen von Hyrule
# und Termina noch die originalen Zäune entfernen, daran hängen die Fahrer noch"). Filter in the build, the track
# folders stay as they are. Collision: wall triangles (|normal y| < 0.5) of the collision layer whose three corners
# lie within ZAUN_ABSTAND Riders units (top view) of a fence triangle and within its height band (+-ZAUN_HOEHE);
# the banks and cliffs under a fence reach far below it and stay.
ZAUN_MATERIAL = {"z_hyrule_field": ("z_saku_",), "z_termina_field": ("z_keikoku_saku_", "z_tl_saku_")}
ZAUN_ABSTAND = 4.0
ZAUN_HOEHE = 2.0


def _zaun_naehe(P, F, abstand, band):
    """bool per point P (n, 3): within `abstand` (top view) of a fence triangle F (m, 3, 3) and inside its
    height band widened by `band`"""
    import numpy as np
    ok = np.zeros(len(P), bool)
    Q = P[:, [0, 2]]
    for t in F:
        y0, y1 = t[:, 1].min() - band, t[:, 1].max() + band
        hd = np.full(len(P), 1e18)
        for i in range(3):
            p, q = t[i, [0, 2]], t[(i + 1) % 3, [0, 2]]
            pq = q - p
            u = np.clip(((Q - p) @ pq) / max(float(pq @ pq), 1e-9), 0, 1)
            hd = np.minimum(hd, np.linalg.norm(Q - (p + np.outer(u, pq)), axis=1))
        ok |= (hd < abstand) & (P[:, 1] >= y0) & (P[:, 1] <= y1)
    return ok


def zaun_praefixe(src):
    """fence materials to remove: route field "zaeune_entfernen" (list of material prefixes, 13.12.: a recipe builds
    the same in any folder), else the folder name list ZAUN_MATERIAL (old copies)"""
    try:
        f = json.load(open(os.path.join(src, "route.json"), encoding="utf-8")).get("zaeune_entfernen")
    except (OSError, ValueError):
        f = None
    if f:
        return tuple(f)
    return ZAUN_MATERIAL.get(os.path.basename(os.path.normpath(src)))


def zaun_maske(src, meta, pos, lay, mat):
    """-> bool mask of the fence triangles (look + their wall collision) for the tracks in ZAUN_MATERIAL"""
    import numpy as np
    weg = np.zeros(len(mat), bool)
    pre = zaun_praefixe(src)
    if not pre:
        return weg
    names = [m_.get("texture") or "" for m_ in meta["materials"]]
    zaun = np.array([names[k].startswith(pre) for k in mat]) & (lay == 0)
    if not zaun.any():
        return weg
    sc = json.load(open(os.path.join(src, "route.json"))).get("scale", 7) or 7
    F = pos[zaun].astype(float)
    ki = np.where(lay == 1)[0]
    K = pos[ki].astype(float)
    nrm = np.cross(K[:, 1] - K[:, 0], K[:, 2] - K[:, 0])
    wand = np.abs(nrm[:, 1]) / (np.linalg.norm(nrm, axis=1) + 1e-9) < 0.5
    nah = np.stack([_zaun_naehe(K[:, j], F, ZAUN_ABSTAND * sc, ZAUN_HOEHE * sc) for j in range(3)], 1).all(1)
    kw = ki[wand & nah]
    weg[zaun] = True
    weg[kw] = True
    print("Zäune: %d Optik-Dreiecke und %d Wand-Kollisionsdreiecke entfernt" % (int(zaun.sum()), len(kw)))
    return weg


# free-standing posts/pillars at the line (user 2026-12-12 via main session: "Die sollen gleich mit rein"):
# connected pieces of the collision layer at most PFOSTEN_BREITE wide (top view), at least 0.8 high, centre
# within PFOSTEN_LINIE of a route point; plus the look triangles lying fully inside their box above its foot.
# By shape and place, not by material (z_tl_yuka_* is floor too). Termina: 5 pillars 5.6 x 45 x 5.6.
PFOSTEN_BREITE = 6.0
PFOSTEN_LINIE = 40.0


def pfosten_maske(src, meta, pos, lay, mat):
    import numpy as np
    import collections
    weg = np.zeros(len(mat), bool)
    if not zaun_praefixe(src):
        return weg
    route = json.load(open(os.path.join(src, "route.json")))
    sc = route.get("scale", 7) or 7
    P = np.array([[q["p"][0] / sc, q["p"][2] / sc] for q in route["points"]])
    ki = np.where(lay == 1)[0]
    K = pos[ki].astype(float) / sc
    par = list(range(len(K)))

    def wurzel(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    seen = {}
    for i, t in enumerate(K):
        for v in t:
            k = (round(v[0], 2), round(v[1], 2), round(v[2], 2))
            if k in seen:
                par[wurzel(i)] = wurzel(seen[k])
            else:
                seen[k] = i
    teile = collections.defaultdict(list)
    for i in range(len(K)):
        teile[wurzel(i)].append(i)
    A = pos.astype(float) / sc
    optik = lay == 0
    n = 0
    for c in teile.values():
        V = K[c].reshape(-1, 3)
        lo, hi = V.min(0), V.max(0)
        ext = hi - lo
        if max(ext[0], ext[2]) > PFOSTEN_BREITE or ext[1] < 0.8:
            continue
        if np.linalg.norm(P - V.mean(0)[[0, 2]], axis=1).min() > PFOSTEN_LINIE:
            continue
        weg[ki[c]] = True
        lo2, hi2 = lo - (0.5, -0.3, 0.5), hi + 0.5
        drin = optik & np.all((A >= lo2) & (A <= hi2), axis=(1, 2))
        weg |= drin
        n += 1
    if n:
        print("Pfosten: %d Stück entfernt (%d Dreiecke Optik + Kollision)" % (n, int(weg.sum())))
    return weg


# ------------------------------------------------------------------ ramps -> path rides (was tools/ramps_to_rides.js)
# 12.12. (EINE-DATEI.md 4a: no external tools): Python port of strecke.js rideFromRamp / obstacleAfter / groundAt /
# routeCumul / routeAt / projectOnRoute, so the export needs no Node.js. Only used for tracks without
# route.ramp_kickers. Same results as the JS (checked against node on every track with ramps, 2026-12-12).
# groundAt casts a vertical ray against ALL level triangles (optics too, like the JS raycast).

def _js_round1(v):
    return math.floor(v * 10 + 0.5) / 10                      # Math.round(v * 10) / 10


class _RampenLevel:
    def __init__(self, src):
        import numpy as np
        meta = json.load(open(os.path.join(src, "level.json"), encoding="utf-8"))
        nv = meta["vertices"]
        pos = np.fromfile(os.path.join(src, "level.bin"), dtype="<f4", count=nv * 3).astype(np.float64)
        t = pos.reshape(-1, 3, 3)
        self.a, self.b, self.c = t[:, 0], t[:, 1], t[:, 2]
        self.xmin = t[:, :, 0].min(1); self.xmax = t[:, :, 0].max(1)
        self.zmin = t[:, :, 2].min(1); self.zmax = t[:, :, 2].max(1)

    def ground_at(self, p, up, down):
        """strecke.js groundAt(L, p, up, down, false): y of the first hit of a ray straight down from p + up"""
        import numpy as np
        x, z = p[0], p[2]
        oy = p[1] + up
        k = np.nonzero((self.xmin <= x) & (self.xmax >= x) & (self.zmin <= z) & (self.zmax >= z))[0]
        if not len(k):
            return None
        a, b, c = self.a[k], self.b[k], self.c[k]
        # Moeller-Trumbore with d = (0, -1, 0)
        e1, e2 = b - a, c - a
        h = np.stack([-e2[:, 2], np.zeros(len(k)), e2[:, 0]], 1)          # cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) >= 1e-7
        f = np.where(ok, 1 / np.where(ok, det, 1), 0)
        s_ = np.array([x, oy, z]) - a
        u = f * (s_ * h).sum(1)
        q = np.cross(s_, e1)
        v = f * (-q[:, 1])                                               # dot(d, q)
        tt = f * (e2 * q).sum(1)
        hit = ok & (u >= 0) & (u <= 1) & (v >= 0) & (u + v <= 1) & (tt > 1e-3) & (tt <= up + down)
        if not hit.any():
            return None
        return oy - tt[hit].min()


def _rampen_cum(P):
    d = [0.0]
    for i in range(1, len(P)):
        d.append(d[-1] + math.dist(P[i]["p"], P[i - 1]["p"]))
    return d


def _rampen_at(P, dist, c):
    for i in range(1, len(c)):
        if dist <= c[i]:
            t = (dist - c[i - 1]) / ((c[i] - c[i - 1]) or 1)
            a, b = P[i - 1]["p"], P[i]["p"]
            return [a[j] + (b[j] - a[j]) * t for j in range(3)]
    return None


def _rampen_project(P, p, c):
    best = None
    for i in range(1, len(P)):
        a, b = P[i - 1]["p"], P[i]["p"]
        ab = [b[j] - a[j] for j in range(3)]
        l2 = sum(v * v for v in ab) or 1
        t = max(0.0, min(1.0, sum((p[j] - a[j]) * ab[j] for j in range(3)) / l2))
        q = [a[j] + ab[j] * t for j in range(3)]
        score = math.hypot(p[0] - q[0], p[2] - q[2]) + abs(p[1] - q[1]) * 0.5
        if best is None or score < best[0]:
            best = (score, c[i - 1] + t * math.sqrt(l2), i - 1)
    return (best[1], best[2]) if best else (0.0, 0)


def _rampen_hindernis(L, P, dist, sc, c):
    total, step, look = c[-1], 4 * sc, 120 * sc
    von = bis = prev = None
    d = dist
    while d <= min(total, dist + look if von is None else von + 1500 * sc):
        a = _rampen_at(P, d, c)
        if a is None:
            break
        g = L.ground_at(a, 60, 120)
        steil = prev is not None and math.atan2(abs(a[1] - prev[1]), math.hypot(a[0] - prev[0], a[2] - prev[2])) > math.radians(35)
        if g is None or steil:
            if von is None:
                von = d
            bis = d
        elif von is not None and d - bis > 3 * step:
            break
        prev = a
        d += step
    return None if von is None else (von, bis + step)


def _fahrt_aus_rampe(L, route, r, sc):
    P = route["points"]
    c = _rampen_cum(P)
    total = c[-1]
    d0, seg = _rampen_project(P, r["p"], c)
    obst = _rampen_hindernis(L, P, d0, sc, c)
    d1 = min(total, obst[1] + 15 * sc if obst else d0 + 60 * sc)
    n = max(6, min(40, math.floor((d1 - d0) / (25 * sc) + 0.5)))
    ys, ye = r["p"][1] + 3 * sc, _rampen_at(P, d1, c)[1]
    peak = max(ys, ye)
    for k in range(41):
        q = _rampen_at(P, d0 + (d1 - d0) * k / 40, c)
        if q is not None:
            peak = max(peak, q[1])
    H = max(8 * sc, peak + 10 * sc - (ys + ye) / 2)
    pts = []
    for k in range(n + 1):
        t = k / n
        q = _rampen_at(P, d0 + (d1 - d0) * t, c)
        pts.append([q[0], ys + (ye - ys) * t + H * 4 * t * (1 - t), q[2]])
    pts[0] = [r["p"][0], ys, r["p"][2]]
    pt = P[min(len(P) - 1, seg)]
    return {"points": [[_js_round1(v) for v in q] for q in pts],
            "radius": max(14, max(pt.get("wl") or 30, pt.get("wr") or 30) + 5),
            "orient": "upright", "fromRamp": {"spring": r["spring"]} if r.get("spring") else True,
            "needed": obst is not None}


def rampen_zu_fahrten(src, alle=False):
    """route.ramps in front of an obstacle -> path rides (ramps_to_rides.js); alle=True also the optional ones"""
    route = json.load(open(os.path.join(src, "route.json"), encoding="utf-8"))
    if not route.get("ramps"):
        return []
    L = _RampenLevel(src)
    sc = route.get("scale") or 7
    out = [_fahrt_aus_rampe(L, route, r, sc) for r in route["ramps"]]
    return out if alle else [o for o in out if o["needed"]]


def alte_rampen_maske(src, meta, pos, mat):
    """bool per level.bin triangle: old ramp model (x_rampe_* wedges of set 2/3, Baukasten ramp pieces).
    The exporter drops them; the editor hides the same ones (BOOST /api/rampen_alt), so both show one ramp."""
    import numpy as np
    mats = [m_.get("texture") or "" for m_ in meta["materials"]]
    weg = np.isin(mat, [i for i, t in enumerate(mats) if t.startswith("x_rampe_")])
    try:
        bk = _bauplan_rampen(src)
    except Exception as e:                           # a broken plan must not stop the export
        print("Rampen-Bauteile nicht erkannt:", e)
        bk = set()
    if bk:
        for t in range(len(pos)):
            if tuple(sorted(tuple(round(float(c), 1) for c in v) for v in pos[t])) in bk:
                weg[t] = True
    return weg


def alte_rampen(src):
    """indices of the old ramp triangles in level.bin of a track folder (for the editor)"""
    import numpy as np
    meta = json.load(open(os.path.join(src, "level.json")))
    nv, nt = meta["vertices"], meta["triangles"]
    if nv != 3 * nt:
        return []
    d = open(os.path.join(src, "level.bin"), "rb").read()
    pos = np.frombuffer(d, "<f4", nv * 3, 0).reshape(nt, 3, 3)
    mat = np.frombuffer(d, "<u2", nt, nv * 24 + 2 * nt)
    return [int(i) for i in np.nonzero(alte_rampen_maske(src, meta, pos, mat))[0]]


# rail looks of the build scripts (streckenbau.rail_style calls): name -> (tile, along); colour from the old bar
SCHIENEN_STIL = {"sch_holz": (3.0, "v"), "sch_liane": (2.5, "u"), "sch_saeule": (3.0, "v"), "sch_seaside": (2.0, "u"),
                 "sch_greenhill": (1.5, "u"), "sch_highway": (3.0, "v"), "sch_sanctuary": (2.0, "u"),
                 "sch_gold": (2.0, "u"), "sch_bruecke": (2.5, "u"), "sch_warnung": (1.2, "u"), "sch_leiterbahn": (3.0, "v")}
SCHIENEN_GLUEHEN = ("st01_rail00", "st01_rail01")
SCHIENE_BALKEN_NAH = 4.0         # Riders units: old bar triangles lie this close to the old rail line


def schienen_balken(route, pos, col, flg, mat, mats):
    """visible bars of the rails schienen_frisch() changed: (bool mask of old bar triangles to drop,
    [(texture, layer, flags, ((p, uv, rgba) x3))] new bars in level units). Old bar = rail texture (Metal City bar,
    glow markers, sch_*), no-collision flag, every corner within SCHIENE_BALKEN_NAH of the old line."""
    import numpy as np
    import streckenbau
    weg = np.zeros(len(mat), bool)
    alt = route.get("rail_paths") or []
    frisch, neu = schienen_frisch(route)
    if not neu:
        return weg, []
    sc = float(route.get("scale") or 7)
    railtex = [i for i, t in enumerate(mats) if t in ("st01_rail02",) + SCHIENEN_GLUEHEN or t.startswith("sch_")]
    kand = np.where(np.isin(mat, railtex) & ((flg & 2) != 0))[0]
    out = []
    for i in neu:
        stil = None
        if i < len(alt) and len(alt[i].get("pts") or []) >= 2 and len(kand):
            old = np.array(alt[i]["pts"], float)
            ecken = pos[kand].reshape(-1, 3).astype(float) / sc
            a, d = old[:-1], old[1:] - old[:-1]
            L2 = (d * d).sum(1) + 1e-9
            nah = np.zeros(len(ecken), bool)
            for s0 in range(0, len(ecken), 4096):
                E = ecken[s0:s0 + 4096]
                t = np.clip(np.einsum("nk,mk->nm", E, d) - (a * d).sum(1), 0, None) / L2
                t = np.clip(t, 0, 1)
                q = a[None] + d[None] * t[:, :, None]
                nah[s0:s0 + 4096] = np.sqrt(((q - E[:, None]) ** 2).sum(2)).min(1) <= SCHIENE_BALKEN_NAH
            hit = kand[nah.reshape(-1, 3).all(1)]
            weg[hit] = True
            namen = [mats[m] for m in mat[hit] if mats[m] not in SCHIENEN_GLUEHEN]
            if namen:
                name = max(set(namen), key=namen.count)
                if name.startswith("sch_"):
                    tile, along = SCHIENEN_STIL.get(name, (2.0, "u"))
                    c = col[hit][0][:4] if len(hit) else (254, 254, 254, 255)
                    stil = {"name": name, "url": "", "tile": tile, "along": along, "col": tuple(int(x) for x in c)}
        bars = streckenbau.rail_bar(frisch[i]["pts"], sc, stil)
        fehlt = {b[0] for b in bars} - set(mats)
        if fehlt:
            print("Schiene %d: Balken nicht gebaut, Texturen fehlen in der Strecke: %s" % (i, sorted(fehlt)))
            continue
        out += bars
    print("Schienen-Balken: %d alte Dreiecke entfernt, %d neue (Schienen %s)" % (int(weg.sum()), len(out), neu))
    return weg, out


def level_daten(src=None):
    """(meta, level.bin bytes) as the exporter uses them: old ramp models out, one wedge per route ramp in
    (only tracks with ramp_kickers). Cached per track folder."""
    import numpy as np
    src = src or SRC
    key = (os.path.abspath(src),) + tuple(os.path.getmtime(os.path.join(src, f)) if os.path.exists(os.path.join(src, f))
                                          else 0 for f in ("level.bin", "route.json", "bauplan.json"))
    if key in _LEVEL_CACHE:
        return _LEVEL_CACHE[key]
    meta = json.load(open(os.path.join(src, "level.json")))
    d = open(os.path.join(src, "level.bin"), "rb").read()
    nv, nt = meta["vertices"], meta["triangles"]
    if nv != 3 * nt:
        _LEVEL_CACHE[key] = (meta, d)
        return meta, d
    pos = np.frombuffer(d, "<f4", nv * 3, 0).reshape(nt, 3, 3)
    col = np.frombuffer(d, np.uint8, nv * 4, nv * 12).reshape(nt, 12)
    uv = np.frombuffer(d, "<f4", nv * 2, nv * 16).reshape(nt, 6)
    lay = np.frombuffer(d, np.uint8, nt, nv * 24)
    flg = np.frombuffer(d, np.uint8, nt, nv * 24 + nt)
    mat = np.frombuffer(d, "<u2", nt, nv * 24 + 2 * nt)
    mats = [m_.get("texture") or "" for m_ in meta["materials"]]
    weg = alte_rampen_maske(src, meta, pos, mat) | zaun_maske(src, meta, pos, lay, mat) | pfosten_maske(src, meta, pos, lay, mat)
    route = json.load(open(os.path.join(src, "route.json")))
    sweg, balken = schienen_balken(route, pos, col, flg, mat, mats)     # A4: edited rails get a new bar
    weg = weg | sweg
    keile = rampen_keile(route.get("ramps", []), route.get("scale", 7) or 7, rampen_vorn(src, route)) \
        if route.get("ramp_kickers") else []
    if not weg.any() and not keile and not balken and not route.get("ausschnitte") and not route.get("zaun_rand") \
            and not route.get("textur_ersetzen"):
        _LEVEL_CACHE[key] = (meta, d)
        return meta, d
    bleib = ~weg
    if route.get("ausschnitte"):                     # cut-outs (editor, tools/ausschnitt.py): after the old ramps
        import ausschnitt
        meta, A = ausschnitt.level_anwenden(meta, {"pos": pos[bleib], "col": col[bleib], "uv": uv[bleib],
                                                   "lay": lay[bleib], "flg": flg[bleib], "mat": mat[bleib]}, route)
        pos, col, uv, lay, flg, mat = (A[x] for x in ("pos", "col", "uv", "lay", "flg", "mat"))
        bleib = np.ones(len(pos), bool)
        mats = [m_.get("texture") or "" for m_ in meta["materials"]]
    meta = json.loads(json.dumps(meta))
    if route.get("textur_ersetzen"):
        # 15.12. (Data Highway, user "Ja, alle drei freigegeben"): route "textur_ersetzen" [{"von", "nach", "punkte":
        # [a, b], "breite": Riders, "hoehe": Riders}] - the road from course point a to b looked like the cyber sky
        # (same grid texture), it gets another texture of the track. Only triangles of "von" near that stretch.
        mat = np.array(mat)
        sc_ = route.get("scale", 7) or 7
        PP = np.array([q["p"] for q in route["points"]], float)
        cen = pos.mean(1)
        for e in route["textur_ersetzen"]:
            if e["von"] not in mats or not os.path.exists(os.path.join(src, "tex", e["nach"] + ".png")):
                continue
            if e["nach"] not in mats:
                mats.append(e["nach"])
                meta["materials"].append({"texture": e["nach"], "file": "tex/%s.png" % e["nach"], "water": False})
            a_, b_ = int(e["punkte"][0]), int(e["punkte"][1])
            S = np.concatenate([[PP[i] + (PP[(i + 1) % len(PP)] - PP[i]) * t for t in np.linspace(0, 1, 6)]
                                for i in range(a_, b_ + 1)])
            ids = np.nonzero((mat == mats.index(e["von"])) & bleib)[0]
            br, ho = float(e.get("breite", 32.0)) * sc_, float(e.get("hoehe", 8.0)) * sc_
            treff = np.zeros(len(ids), bool)
            for k0 in range(0, len(ids), 2048):
                c = cen[ids[k0:k0 + 2048]]
                dxz = np.sqrt(((c[:, None, [0, 2]] - S[None, :, [0, 2]]) ** 2).sum(-1))
                dy = np.abs(c[:, None, 1] - S[None, :, 1])
                treff[k0:k0 + 2048] = ((dxz < br) & (dy < ho)).any(1)
            mat[ids[treff]] = mats.index(e["nach"])
            print("Textur ersetzt: %d Dreiecke %s -> %s (Punkte %d-%d)" % (int(treff.sum()), e["von"], e["nach"], a_, b_))
    hat_keile = bool(keile)
    if route.get("zaun_rand"):                       # fences along the corridor edges (route "zaun_rand")
        keile = keile + zaun_rand(route, pos[bleib], flg[bleib])
        tx = route["zaun_rand"]["textur"]
        if tx not in mats:
            mats.append(tx)
            meta["materials"].append({"texture": tx, "file": "tex/%s.png" % tx, "water": False})
    for tx in RAMPE_TEX:
        if hat_keile and tx not in mats:
            mats.append(tx)
            meta["materials"].append({"texture": tx, "file": "tex/%s.png" % tx, "water": False})
    k = len(keile)
    P = np.concatenate([pos[bleib], np.array([t for _x, t, _u in keile], np.float32).reshape(k, 3, 3)])
    C = np.concatenate([col[bleib], np.full((k, 12), 255, np.uint8)])
    U = np.concatenate([uv[bleib], np.array([u for _x, _t, u in keile], np.float32).reshape(k, 6)])
    Ly = np.concatenate([lay[bleib], np.zeros(k, np.uint8)])
    Fl = np.concatenate([flg[bleib], np.full(k, 2, np.uint8)])            # 2 = look only, the kicker is the floor
    M = np.concatenate([mat[bleib], np.array([mats.index(x) for x, _t, _u in keile], np.uint16)])
    if balken:                                      # rail bars: own layer / flags / colours per triangle
        k2 = len(balken)
        P = np.concatenate([P, np.array([[v[0] for v in t[3]] for t in balken], np.float32).reshape(k2, 3, 3)])
        C = np.concatenate([C, np.array([[c for v in t[3] for c in v[2]] for t in balken], np.uint8).reshape(k2, 12)])
        U = np.concatenate([U, np.array([[c for v in t[3] for c in v[1]] for t in balken], np.float32).reshape(k2, 6)])
        Ly = np.concatenate([Ly, np.array([t[1] for t in balken], np.uint8)])
        Fl = np.concatenate([Fl, np.array([t[2] for t in balken], np.uint8)])
        M = np.concatenate([M, np.array([mats.index(t[0]) for t in balken], np.uint16)])
    n2 = len(P)
    meta["triangles"], meta["vertices"] = n2, 3 * n2
    raw = (P.astype("<f4").tobytes() + C.tobytes() + U.astype("<f4").tobytes() + Ly.tobytes() + Fl.tobytes()
           + M.astype("<u2").tobytes())
    print("Rampen: %d alte Rampendreiecke entfernt, %d Keile aus route.ramps (%d Dreiecke)"
          % (int(weg.sum()), len(route.get("ramps", [])) if keile else 0, k))
    _LEVEL_CACHE[key] = (meta, raw)
    return meta, raw


def zaun_rand(route, pos, flg):
    """14.12. (Windfall W3, user "1 ja, 2 a und b" + plan W3): route "zaun_rand" {"textur": name in tex/,
    "hoehe": Riders, "kachel_rel": tile length / height} -> fence quads (both faces, look only) along both
    corridor edges at wl / wr like build_set2.zaun_teile (Hyrule), for tracks not built by build_set2.
    Left out where no floor lies near the line height and over long gaps. -> [(texture, P (3,3), UV (3,2))]"""
    z = route.get("zaun_rand")
    if not z:
        return []
    # no image (e.g. "bild" points to a track the recipient has not built yet): leave the fence out
    bild = (os.path.join(SRC, "tex", z["latten_aus"] + ".png") if z.get("latten_aus") else
            os.path.join(ROOT, z["bild"]) if z.get("bild") else os.path.join(SRC, "tex", z["textur"] + ".png"))
    if not os.path.exists(bild):
        print("Zaun am Rand: Bild fehlt (%s), kein Zaun" % bild)
        return []
    import numpy as np
    import build_mkdd as bm
    import build_set2 as b2
    import rand_schleifen
    sc = route.get("scale", 7) or 7
    pts3 = np.array([q["p"] for q in route["points"]], float)
    pts = pts3[:, [0, 2]]
    n = len(pts)
    wl = np.array([q.get("wl", 15.0) for q in route["points"]]) * sc
    wr = np.array([q.get("wr", 15.0) for q in route["points"]]) * sc
    _p, sd = b2._kanten(pts, wl, wr)
    nrm = np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0])
    ny = nrm[:, 1] / (np.linalg.norm(nrm, axis=1) + 1e-9)
    K = pos[(ny > 0.5) & (flg != 2)].astype(float)
    H = float(z.get("hoehe", 6.0)) * sc
    kachel = H * float(z.get("kachel_rel", 1.0))
    seg = np.linalg.norm(np.roll(pts, -1, 0) - pts, axis=1)
    lang = 3.0 * float(np.median(seg))
    out = []
    # 15.12. (Data Highway): "aus_punkte" [[a, b], ...] both sides, "aus_links" / "aus_rechts" [i, ...] one side
    # (memory field, branches) - segment i (point i to i+1) gets no fence
    aus = {i for a_, b_ in z.get("aus_punkte") or [] for i in range(int(a_), int(b_) + 1)}
    aus_seite = {-1.0: aus | set(z.get("aus_links") or []), 1.0: aus | set(z.get("aus_rechts") or [])}
    for seite, w in ((-1.0, wl), (1.0, wr)):
        Ek = b2.rand_frei(pts + seite * sd * w[:, None], pts, route["points"], seite < 0)
        Ek, _k = rand_schleifen.entschleifen(Ek, True, 12)
        gh = bm.boden_hoehen(K, Ek, pts3[:, 1], toleranz=30.0 * sc)
        Y = np.array([h if ok else r for (h, ok), r in zip(gh, pts3[:, 1])])
        ok = [bool(o) for _h, o in gh]
        cum = 0.0
        for i in range(n):
            j = (i + 1) % n
            L = float(np.linalg.norm(Ek[j] - Ek[i]))
            if ok[i] and ok[j] and 1e-3 < L < lang and i not in aus_seite[seite]:
                a0 = (Ek[i][0], Y[i], Ek[i][1]); a1 = (Ek[j][0], Y[j], Ek[j][1])
                b0 = (Ek[i][0], Y[i] + H, Ek[i][1]); b1 = (Ek[j][0], Y[j] + H, Ek[j][1])
                u0, u1 = cum / kachel, (cum + L) / kachel
                for tri, uv in (((a0, a1, b1), ((u0, 1), (u1, 1), (u1, 0))), ((a0, b1, b0), ((u0, 1), (u1, 0), (u0, 0)))):
                    out.append((z["textur"], [list(v) for v in tri], uv))
                    out.append((z["textur"], [list(v) for v in tri[::-1]], uv[::-1]))
            cum += L
    print("Zaun am Rand: %d Dreiecke (%s)" % (len(out), z["textur"]))
    return out


def latten_bild(png, n=64):
    """14.12. (Windfall W3, main: every track only needs its own source): rail fence image from a wood texture of
    the track itself - two horizontal boards and a post at the left edge, transparent in between (n x n)"""
    from PIL import Image
    if not os.path.exists(png):
        return None
    holz = Image.open(png).convert("RGBA").resize((n, n))
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    for y0, y1 in ((n * 5 // 64, n * 21 // 64), (n * 33 // 64, n * 49 // 64)):      # boards
        out.paste(holz.crop((0, y0, n, y1)), (0, y0))
    pf = holz.rotate(90).crop((0, 0, n * 9 // 64, n))                              # post
    out.paste(pf, (0, 0))
    return out


def _rampen_bild(name):
    """the generated ramp textures (set2_extras) for tracks whose tex folder has none; cut-out linings
    (x_aus_*, tools/ausschnitt.py) from their image under strecken/"""
    z = (CUR_ROUTE or {}).get("zaun_rand") or {}
    if z.get("latten_aus") and name == z.get("textur"):   # fence image computed from an own wood texture
        return latten_bild(os.path.join(SRC, "tex", z["latten_aus"] + ".png"))
    if z.get("bild") and name == z.get("textur"):     # route "zaun_rand" "bild": image path (from ROOT), survives rebuilds
        from PIL import Image
        f = os.path.join(ROOT, z["bild"])
        return Image.open(f).convert("RGBA") if os.path.exists(f) else None
    if name.startswith("x_aus_"):
        import ausschnitt
        from PIL import Image
        f = ausschnitt.textur_datei(name, CUR_ROUTE)
        return Image.open(f).convert("RGBA") if f else None
    if not name.startswith("x_rampe_"):
        return None
    import set2_extras
    if name in RAMPE_BILD:                             # 15.12.: Splash Canyon's ramp texture from the user's import
        from PIL import Image
        for d_ in RAMPE_BILD_ORDNER:
            f = os.path.join(ROOT, d_, RAMPE_BILD[name] + ".png")
            if os.path.exists(f):
                return Image.open(f).convert("RGBA")
    if name == "x_rampe_flugplatte":                   # the Green Cave fly plate from the user's own import
        from PIL import Image
        for f in FLY_BILD:
            if os.path.exists(os.path.join(ROOT, f)):
                return Image.open(os.path.join(ROOT, f)).convert("RGBA")
        name = "x_rampe_flug"                          # no import: the generated yellow / black one
    return dict(set2_extras._bilder()).get(name)


def load_level():
    meta, d = level_daten()
    nv, nt = meta["vertices"], meta["triangles"]
    pos = struct.unpack_from("<%df" % (nv * 3), d, 0)
    flags = d[nv * 24 + nt:nv * 24 + 2 * nt]
    tris = [(tuple(pos[9 * t:9 * t + 3]), tuple(pos[9 * t + 3:9 * t + 6]), tuple(pos[9 * t + 6:9 * t + 9])) for t in range(nt)]
    # 28.12.: triangles of the editor areas ("flaechen", textures fl_*) - their floor keeps its exact height in
    # the game collision (simplify), see FLAECHEN_KEYS
    mats = [(m.get("texture") or "").startswith("fl_") for m in meta.get("materials", [])]
    try:
        mat = struct.unpack_from("<%dH" % nt, d, nv * 24 + 2 * nt)
    except struct.error:                              # old level.bin without materials: no areas
        mat = [len(mats)] * nt
    FLAECHEN_TRIS.clear()
    FLAECHEN_TRIS.update(t for t in range(nt) if mat[t] < len(mats) and mats[mat[t]])
    FLAECHEN_FUER[:] = [tris]                         # the indices belong to exactly this list
    return meta, tris, flags


def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def norm(a):
    l = math.sqrt(a[0] ** 2 + a[1] ** 2 + a[2] ** 2) or 1.0
    return (a[0] / l, a[1] / l, a[2] / l)


# ------------------------------------------------------------------ corridor
class Corridor:
    """Route polyline in Riders units with left/right half widths per point."""

    def __init__(self, route, sc):
        self.p = [(q["p"][0] / sc, (q["p"][1] - LIFT) / sc, q["p"][2] / sc) for q in route["points"]]
        self.wl = [q.get("wl", 30) for q in route["points"]]
        self.wr = [q.get("wr", 30) for q in route["points"]]
        self.cum = [0.0]
        for i in range(1, len(self.p)):
            self.cum.append(self.cum[-1] + math.dist(self.p[i - 1], self.p[i]))
        # start grid area: the riders line up 43 units behind the start gate, so floor,
        # walls and the end of the course line reach PRE_START units behind the first point
        a, b = self.p[0], self.p[1]
        d = norm((b[0] - a[0], 0.0, b[2] - a[2]))
        self.dir = d
        self.pre = (a[0] - d[0] * PRE_START, a[1], a[2] - d[2] * PRE_START)
        self.cp = [self.pre] + self.p
        self.cwl = [self.wl[0]] + self.wl
        self.cwr = [self.wr[0]] + self.wr
        # optional "wo" per route point: corridor wall top above the course (Riders units) where another part
        # of the course runs above (Rainbow Road's final spiral: the lower turn's walls cut through the upper
        # road and pushed riders off over the finish, user test 2026-12-05)
        self.wo = [min(q.get("wo", WALL_HIGH), WALL_HIGH) for q in route["points"]]
        # free edge points (editor, user 2026-12-09): "kl" / "kr" = [dx, dz] of the left / right wall edge from the
        # route point (level units) instead of the width across the course direction; index = cp index
        self.kfrei = {True: [None] + [(q["kl"][0] / sc, q["kl"][1] / sc) if q.get("kl") else None for q in route["points"]],
                      False: [None] + [(q["kr"][0] / sc, q["kr"][1] / sc) if q.get("kr") else None for q in route["points"]]}
        # deleted edge points ("ol" / "or"): skipped, the wall runs straight from the previous to the next edge point
        self.koffen = {True: [False] + [bool(q.get("ol")) for q in route["points"]],
                       False: [False] + [bool(q.get("or")) for q in route["points"]]}
        self.cwo = [self.wo[0]] + self.wo

    def _smooth(self):
        """the course line as a smooth curve (centripetal Catmull-Rom through the route points, every
        ~3 units, user 2026-12-05: "Strecken glätten"): collision walls and the floor choice follow
        it instead of straight pieces with a corner at every route point. The route points themselves
        (course data for the game, sections, areas) stay as they are."""
        import numpy as np
        if getattr(self, "_sm", None) is not None:
            return self._sm
        P = np.asarray(self.cp, float)
        n = len(P)
        pts, wl, wr, seg, tt = [], [], [], [], []
        for i in range(n - 1):
            p1, p2 = P[i], P[i + 1]
            p0 = P[i - 1] if i > 0 else 2 * p1 - p2
            p3 = P[i + 2] if i + 2 < n else 2 * p2 - p1
            k = max(1, int(np.linalg.norm(p2 - p1) / SMOOTH_STEP))
            t01 = max(np.linalg.norm(p1 - p0) ** 0.5, 1e-6)
            t12 = max(np.linalg.norm(p2 - p1) ** 0.5, 1e-6)
            t23 = max(np.linalg.norm(p3 - p2) ** 0.5, 1e-6)
            m1 = p2 - p1 + t12 * ((p1 - p0) / t01 - (p2 - p0) / (t01 + t12))
            m2 = p2 - p1 + t12 * ((p3 - p2) / t23 - (p3 - p1) / (t12 + t23))
            if i == 0:                                   # the start grid stretch stays straight
                m1 = m2 = p2 - p1
            for t in np.arange(k) / k:
                t2, t3 = t * t, t * t * t
                pts.append((2 * t3 - 3 * t2 + 1) * p1 + (t3 - 2 * t2 + t) * m1 + (-2 * t3 + 3 * t2) * p2 + (t3 - t2) * m2)
                wl.append(self.cwl[i] + (self.cwl[i + 1] - self.cwl[i]) * t)
                wr.append(self.cwr[i] + (self.cwr[i + 1] - self.cwr[i]) * t)
                seg.append(i); tt.append(float(t))
        pts.append(P[-1]); wl.append(self.cwl[-1]); wr.append(self.cwr[-1]); seg.append(n - 2); tt.append(1.0)
        self._smt = np.array(tt)
        self._sm = (np.array(pts), np.array(wl, float), np.array(wr, float), np.array(seg))
        return self._sm

    def nearest(self, q):
        """-> (lateral distance (horizontal), height above route, allowed half width, segment of the
        route points) - measured against the smooth course line"""
        import numpy as np
        S, WL, WR, SEG = self._smooth()
        a, b = S[:-1], S[1:]
        ab = b[:, [0, 2]] - a[:, [0, 2]]
        l2 = (ab * ab).sum(1)
        l2[l2 == 0] = 1.0
        t = np.clip(((q[0] - a[:, 0]) * ab[:, 0] + (q[2] - a[:, 2]) * ab[:, 1]) / l2, 0.0, 1.0)
        x, z = a[:, 0] + ab[:, 0] * t, a[:, 2] + ab[:, 1] * t
        y = a[:, 1] + (b[:, 1] - a[:, 1]) * t
        lat = np.hypot(q[0] - x, q[2] - z)
        dy = q[1] - y
        k = int(np.argmin(lat + np.abs(dy) * 2))
        w = max(WL[k], WR[k], WL[k + 1], WR[k + 1])
        return float(lat[k]), float(dy[k]), float(w), max(0, int(SEG[k]) - 1)


# ------------------------------------------------------------------ collision
SCHIENE_AUSLAUF = (10.0, 40.0, 8.0)   # opening at a rail end: back along the rail, ahead, half width (Riders)


SCHIENE_FAHRT_NAH, SCHIENE_FAHRT_R = 12.0, 35.0
# 16.12. (user approval via main session, Sunset grind 1: "Auslöser vergrößern, dass man mit allen Boards
# reinkommt"): radius 20 -> 35 and the sphere SCHIENE_FAHRT_ZURUECK units back along the rail from its end
SCHIENE_FAHRT_ZURUECK = 10.0


def schienen_zu_fahrten(route, rides):
    """rail end on a path ride but outside its trigger (Sunset 15.12., user: "die erste Speed-Abkürzung setzt einen
    nach dem Auslöser für die Pfadfahrt ab"): a second trigger at the rail end for the same path from the ride point
    there on. Only when the rail's run-out misses the ride's trigger sphere; route.json is not changed."""
    out = []
    for rp in route.get("rail_paths") or []:
        P = rp.get("pts") or []
        if len(P) < 2:
            continue
        E = P[-1]
        a = P[max(0, len(P) - 6)]
        d = [E[0] - a[0], E[2] - a[2]]
        l = math.hypot(*d) or 1.0
        d = [d[0] / l, d[1] / l]
        for rd in list(rides):
            T, r = rd["trigger"], rd.get("radius", 14.0)
            if min(math.dist([E[0] + d[0] * s_, E[1], E[2] + d[1] * s_], T) for s_ in range(0, 80, 4)) < r:
                continue
            pts = rd["points"]
            j = min(range(len(pts)), key=lambda k: math.dist(pts[k], E))
            if math.dist(pts[j], E) > SCHIENE_FAHRT_NAH or j >= len(pts) - 2:
                continue
            T2 = [pts[j][0] - d[0] * SCHIENE_FAHRT_ZURUECK, pts[j][1], pts[j][2] - d[1] * SCHIENE_FAHRT_ZURUECK]
            out.append({"trigger": T2, "radius": SCHIENE_FAHRT_R, "points": pts[j:],
                        "orient": rd.get("orient", "upright")})
            print("Schienenende auf Pfadfahrt: zweiter Auslöser bei %s r %.0f (Fahrtpunkt %d)" % (
                tuple(round(v) for v in T2), SCHIENE_FAHRT_R, j))
    return out


def schienen_enden(route):
    """route["schienen_enden_offen"]: true (all rail_paths) or a list of rail_path indices (14.12., Dino Dino
    Jungle: the user's grind rail runs just outside the left boundary, riders leaving it hit the corridor wall).
    A short opener along the rail's last stretch and its straight run-out: the corridor wall opens where that
    crosses it, nothing else changes. Off unless the route asks for it (originals stay bit-identical)."""
    wahl = route.get("schienen_enden_offen")
    if not wahl:
        return []
    out = []
    for k, rp in enumerate(route.get("rail_paths") or []):
        if wahl is not True and k not in wahl:
            continue
        P = rp.get("pts") or []
        if len(P) < 2:
            continue
        e = P[-1]
        a = P[max(0, len(P) - 6)]
        dx, dz = e[0] - a[0], e[2] - a[2]
        l = math.hypot(dx, dz) or 1.0
        dx, dz = dx / l, dz / l
        zur, vor, halb = SCHIENE_AUSLAUF
        # route "schienen_auslauf": {"<rail_path index>": run-out length} (15.12., Dino rail 0: the visible ramp
        # back to the course lies 100-155 beside the line, the corridor filter dropped its floor -> riders fell)
        vor = float((route.get("schienen_auslauf") or {}).get(str(k), vor))
        out.append({"type": "schiene_ende", "half_width": halb, "offen": "ueberall",
                    "pts": [[e[0] - dx * zur, e[1], e[2] - dz * zur], list(e), [e[0] + dx * vor, e[1], e[2] + dz * vor]]})
    if out:
        print("Schienenenden offen: %d" % len(out))
    return out


# grind rails (A4, GameCube test 15.12.): the editor stores the control points route.rails, the build scripts wrote the
# dense line route.rail_paths once - an edited rail (Dino 15.12. 07:38) never reached the game. Now the exporter
# computes every rail from route.rails with the editor's curve (Strecken-Editor railCurve = streckenbau.rail_spline:
# centripetal Catmull-Rom, points in level units / scale, a sample about every 4 Riders units). The stored dense line
# is kept only while the rail is unedited: every control point still lies on it (SCHIENE_GLEICH; the build scripts took
# the control points from the dense line - every 8th point - or made the line from them, so an unedited rail has all
# of them on its line, its tail past the last control point stays). A moved or added point -> the editor curve.
SCHIENE_GLEICH = 0.5
SCHIENE_SCHRITT = 4.0


def _linie_abstand(A, B):
    """largest distance of the points A (n, 3) from the polyline B (m, 3)"""
    import numpy as np
    A, B = np.asarray(A, float), np.asarray(B, float)
    if len(B) < 2:
        return float(np.linalg.norm(A - B[:1], axis=1).max()) if len(B) else 1e9
    a, d = B[:-1], B[1:] - B[:-1]
    L2 = (d * d).sum(1) + 1e-9
    best = 0.0
    for p in A:
        t = np.clip(((p - a) * d).sum(1) / L2, 0, 1)
        best = max(best, float(np.sqrt(((a + d * t[:, None] - p) ** 2).sum(1)).min()))
    return best


def schienen_frisch(route):
    """-> (rail_paths, changed indices): one dense rail per route.rails entry (Riders units). Routes without
    route.rails keep their rail_paths unchanged (e.g. hand-made rail_paths)."""
    import numpy as np
    from streckenbau import rail_spline
    rails, alt = route.get("rails") or [], route.get("rail_paths") or []
    if not rails:
        return alt, []
    sc = float(route.get("scale") or 7)
    out, neu = [], []
    for i, r in enumerate(rails):
        cp = np.array(r.get("points") or [], float)
        if len(cp) < 2:
            continue
        frisch = rail_spline(cp / sc, SCHIENE_SCHRITT)
        a = alt[i] if i < len(alt) else None
        if a and len(a.get("pts") or []) >= 2:
            old = np.array(a["pts"], float)
            if (np.linalg.norm(old[0] - frisch[0]) <= SCHIENE_GLEICH
                    and _linie_abstand(cp / sc, old) <= SCHIENE_GLEICH):
                out.append(a)                              # unchanged rail: the stored line (with its tail)
                continue
        e = dict(a or {})
        e["pts"] = [[round(float(v), 3) for v in q] for q in frisch]
        e.setdefault("speed", r.get("speed", 240))
        out.append(e)
        neu.append(len(out) - 1)
    return out, neu


SCHIENE_WEG = (40.0, 10.0, 3.0)     # run-out behind the rail end, floor band half width, wall opener half width


def schienen_wege(route, corr):
    """every rail_path counts like a shortcut for the collision (15.12., user approval via main session:
    Dino Dino Jungle rails ran outside the corridor, floor under the second rail was dropped, the corridor
    wall closed the way back): floor kept along the rail and a run-out of SCHIENE_WEG[0] behind its end that
    bends towards the nearest course line point; the corridor wall opens only where rail or run-out cross it
    (narrow opener, so a rail running parallel outside the wall does not open the whole stretch).
    Routes without rail_paths are unchanged; the original tracks go through export_original (not here)."""
    lauf, halb, offen = SCHIENE_WEG
    out = []
    for rp in route.get("rail_paths") or []:
        P = [list(map(float, q)) for q in (rp.get("pts") or [])]
        if len(P) < 2:
            continue
        e = P[-1]
        a = P[max(0, len(P) - 6)]
        dx, dz = e[0] - a[0], e[2] - a[2]
        l = math.hypot(dx, dz) or 1.0
        dx, dz = dx / l, dz / l
        m = [e[0] + dx * lauf * 0.4, e[1], e[2] + dz * lauf * 0.4]
        ziel = [e[0] + dx * lauf, e[1], e[2] + dz * lauf]
        _lat, dy, _w, _s = corr.nearest(tuple(ziel))
        # nearest line point to the straight run-out end: the run-out bends there
        best = min(corr.p, key=lambda q: (q[0] - ziel[0]) ** 2 + (q[2] - ziel[2]) ** 2)
        k = min(1.0, lauf * 0.6 / (math.hypot(best[0] - m[0], best[2] - m[2]) or 1.0))
        end = [m[0] + (best[0] - m[0]) * k, m[1] + (best[1] - m[1]) * k, m[2] + (best[2] - m[2]) * k]
        weg = P + [m, end]
        out.append({"type": "schiene", "pts": weg, "half_width": halb, "offen": "nie"})
        out.append({"type": "schiene_oeffner", "pts": weg, "half_width": offen, "offen": "kreuzung"})
    if out:
        print("Schienen als Abkürzung: %d Schienen (Boden %.0f breit, Auslauf %.0f)" % (len(out) // 2, 2 * halb, lauf))
    return out


def _seg_kreuz(p, q, r, s):
    """top view: segments p-q and r-s cross"""
    def o(a, b, c):
        return (b[0] - a[0]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[0] - a[0])
    return o(p, q, r) * o(p, q, s) < 0 and o(r, s, p) * o(r, s, q) < 0


def _near_shortcut(q, shortcuts, extra=0.0, hoehe=None):
    """-> (horizontal distance, height of the shortcut line there) of the closest shortcut
    segment to point q, or None. shortcuts: [{'pts': [[x,y,z],...], 'half_width': w}]
    hoehe=dy: only segments whose line lies at most dy above/below q. Used only with route.json
    "kollision_abk_hoehe": true (24.12., Sunset: a fly path 60 above the Power approach won the horizontal
    match and the floor was dropped for |dy| > 30 -> hole in the collision). Without hoehe as before."""
    best = None
    for s in shortcuts:
        P = s["pts"]
        for i in range(len(P) - 1):
            a, b = P[i], P[i + 1]
            ab = (b[0] - a[0], b[2] - a[2])
            l2 = ab[0] ** 2 + ab[1] ** 2 or 1.0
            t = max(0.0, min(1.0, ((q[0] - a[0]) * ab[0] + (q[2] - a[2]) * ab[1]) / l2))
            d = math.hypot(q[0] - a[0] - ab[0] * t, q[2] - a[2] - ab[1] * t) - s["half_width"] - extra
            if hoehe is not None and abs(q[1] - (a[1] + (b[1] - a[1]) * t)) > hoehe:
                continue
            if best is None or d < best[0]:
                best = (d, a[1] + (b[1] - a[1]) * t)
    return best


COVER_H = 20.0      # a floor triangle with another floor at most this far above it is an underside


def drop_covered(floor, cand=None, return_index=False):
    """drop floor triangles lying right under another floor (undersides of decks / slabs, turned up
    by the winding fix): they caught riders under the road (user 2026-12-03, Storm Temple: "ich falle
    ständig unter die Straße" - rode on the deck's keel 14 units below the road). Only candidates
    (cand[k]: more than 3 below the course line) are dropped - the road itself always stays, also
    under a tunnel ceiling. (Winding is no help: generated deck tops face down as often as not.)"""
    import numpy as np
    if not floor:
        return floor
    T = np.array(floor, float)
    lo, hi = T.min(1), T.max(1)
    cell = 16.0
    grid = {}
    for k in range(len(T)):
        for gx in range(int(lo[k, 0] // cell), int(hi[k, 0] // cell) + 1):
            for gz in range(int(lo[k, 2] // cell), int(hi[k, 2] // cell) + 1):
                grid.setdefault((gx, gz), []).append(k)

    def height(k, x, z):
        a, b, c = T[k]
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-9:
            return None
        l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        l3 = 1 - l1 - l2
        if min(l1, l2, l3) < -1e-6:
            return None
        return l1 * a[1] + l2 * b[1] + l3 * c[1]
    keep = []
    for k in range(len(T)):
        if cand is not None and not cand[k]:
            keep.append(k if return_index else floor[k])
            continue
        cen = T[k].mean(0)
        covered = False
        for px, py, pz in [cen] + [cen + (v - cen) * 0.85 for v in T[k]]:     # centre and near the corners
            for j in grid.get((int(px // cell), int(pz // cell)), ()):
                if j == k or lo[j, 1] > py + COVER_H or hi[j, 1] < py + 0.3:
                    continue
                h = height(j, px, pz)
                if h is not None and py + 0.3 < h <= py + COVER_H:
                    covered = True
                    break
            if covered:
                break
        if not covered:
            keep.append(k if return_index else floor[k])
    print(f"collision: {len(floor) - len(keep)} covered floor triangles (undersides) left out")
    return keep


STACK_LO, STACK_HI = 0.6, 8.0


def drop_stacked(floor, dys):
    """two floors a few units apart (terrain / plaza / deck just above or below the road, user
    2026-12-03: "da ist ein Versatz drin" - riders slip under the upper one and ride on until they fall
    out): where they overlap only the floor nearer the course height stays a floor"""
    import numpy as np
    if not floor:
        return floor
    T = np.array(floor, float)
    lo, hi = T.min(1), T.max(1)
    cell = 16.0
    grid = {}
    for k in range(len(T)):
        for gx in range(int(lo[k, 0] // cell), int(hi[k, 0] // cell) + 1):
            for gz in range(int(lo[k, 2] // cell), int(hi[k, 2] // cell) + 1):
                grid.setdefault((gx, gz), []).append(k)

    def height(j, x, z):
        a, b, c = T[j]
        d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(d) < 1e-9:
            return None
        l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / d
        l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / d
        l3 = 1 - l1 - l2
        if min(l1, l2, l3) < -1e-6:
            return None
        return l1 * a[1] + l2 * b[1] + l3 * c[1]
    # a triangle is only left out when the nearer floor covers ALL of it (centre and all three corners):
    # dropping half-covered ones tore holes where the road band ends in a tight bend and only the
    # terrain lies under the inner edge (2026-12-05, Oasis hairpin before the goal: riders fell through)
    keep = []
    for k in range(len(T)):
        cen = T[k].mean(0)
        drop = True
        for px, py, pz in [cen] + [cen + (v - cen) * 0.85 for v in T[k]]:
            covered = False
            for j in grid.get((int(px // cell), int(pz // cell)), ()):
                if j == k or dys[j] + 0.3 >= dys[k]:
                    continue
                if lo[j, 1] > py + STACK_HI or hi[j, 1] < py - STACK_HI:
                    continue
                h = height(j, px, pz)
                if h is not None and STACK_LO < abs(h - py) < STACK_HI:
                    covered = True
                    break
            if not covered:
                drop = False
                break
        if not drop:
            keep.append(floor[k])
    print(f"collision: {len(floor) - len(keep)} stacked floor triangles left out (a floor nearer the road lies over / under them)")
    return keep


FLOOR_GAPS = None                # result of floor_check for weltenteile.json
WALL_STEP = 9.0                  # wall pieces along the smooth course line (Riders units)


def _floor_gaps(floor, pts, below=60.0, above=3.0):
    """per point (x, y, z): y minus the highest floor in [y - below, y + above] under it, 0 without floor.
    The corridor walls reach WALL_LOW below the course line; where the line floats above the floor
    (Rooftop Run: 25 above the roofs) riders slipped out under them (CPU test run 2026-12-09)."""
    import numpy as np
    if not floor or not pts:
        return [0.0] * len(pts)
    F = np.asarray(floor, dtype=np.float64)
    lo, hi = F.min(1), F.max(1)
    a, b, c = F[:, 0], F[:, 1], F[:, 2]
    dd = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(dd) > 1e-9
    out = []
    for x, y, z in pts:
        m = ok & (lo[:, 0] <= x) & (x <= hi[:, 0]) & (lo[:, 2] <= z) & (z <= hi[:, 2])
        idx = np.nonzero(m)[0]
        g = 0.0
        if len(idx):
            A, B, C, D = a[idx], b[idx], c[idx], dd[idx]
            l1 = ((B[:, 2] - C[:, 2]) * (x - C[:, 0]) + (C[:, 0] - B[:, 0]) * (z - C[:, 2])) / D
            l2 = ((C[:, 2] - A[:, 2]) * (x - C[:, 0]) + (A[:, 0] - C[:, 0]) * (z - C[:, 2])) / D
            l3 = 1 - l1 - l2
            h = l1 * A[:, 1] + l2 * B[:, 1] + l3 * C[:, 1]
            sel = (l1 >= 0) & (l2 >= 0) & (l3 >= 0) & (h >= y - below) & (h <= y + above)
            if sel.any():
                g = max(0.0, y - float(h[sel].max()))
        out.append(g)
    return out


def _edge_widths(floor, P, side_norms, widths, step=2.0, min_w=7.0):
    """per point: lateral distance where the floor under the line ends (drop-off beside the road), else the
    corridor width. CPU test run 2026-12-09: walls stood 30 beside the line while the road was 15-20 wide
    (Mushroom Gorge, Bianco start, Rooftop roofs) - riders went over the edge in front of the wall.
    Only where the line itself has floor; a missing floor needs 2 samples in a row (cracks are patched)."""
    import numpy as np
    if not floor:
        return list(widths)
    F = np.asarray(floor, dtype=np.float64)
    lo, hi = F.min(1), F.max(1)
    a, b, c = F[:, 0], F[:, 1], F[:, 2]
    dd = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    ok = np.abs(dd) > 1e-9

    def hoehen(x, z, sel):
        idx = sel[(lo[sel, 0] <= x) & (x <= hi[sel, 0]) & (lo[sel, 2] <= z) & (z <= hi[sel, 2])]
        if not len(idx):
            return np.zeros(0)
        A, B, C, D = a[idx], b[idx], c[idx], dd[idx]
        l1 = ((B[:, 2] - C[:, 2]) * (x - C[:, 0]) + (C[:, 0] - B[:, 0]) * (z - C[:, 2])) / D
        l2 = ((C[:, 2] - A[:, 2]) * (x - C[:, 0]) + (A[:, 0] - C[:, 0]) * (z - C[:, 2])) / D
        l3 = 1 - l1 - l2
        m = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        return (l1 * A[:, 1] + l2 * B[:, 1] + l3 * C[:, 1])[m]

    out = []
    for (x, y, z), nrm, w in zip(P, side_norms, widths):
        r = w + 4
        sel = np.nonzero(ok & (hi[:, 0] >= x - r) & (lo[:, 0] <= x + r) & (hi[:, 2] >= z - r) & (lo[:, 2] <= z + r)
                         & (hi[:, 1] >= y - 70) & (lo[:, 1] <= y + 10))[0]
        h0 = hoehen(x, z, sel)
        h0 = h0[(h0 >= y - 60) & (h0 <= y + 3)]
        if not len(h0):
            out.append(w)
            continue
        ref, miss, kante = float(h0.max()), 0, None
        d = step
        while d <= w + 1e-6:
            hs = hoehen(x + nrm[0] * d, z + nrm[2] * d, sel)
            tol = 4.0 + 0.6 * d
            if len(hs) and np.any(np.abs(hs - ref) <= tol):
                miss = 0
            else:
                miss += 1
                if miss == 2:
                    kante = d - step
                    break
            d += step
        out.append(w if kante is None else max(min_w, min(w, kante)))
    return out


def _free_edges(edge, P, SEG, TT, corr, left):
    """edge points of the editor's boundary mode (user 2026-12-09): free ones ("kl" / "kr" = point + offset) and
    deleted ones ("ol" / "or", skipped). Every course piece next to such a point gets a straight wall edge from
    the previous to the next remaining edge point (a normal one = the computed edge there), so a deleted point
    leaves no hole (user: "zwischen den Punkten links und rechts soll dann eine Wand entstehen").
    Lap tracks (corr.loop): the search for the previous / next remaining point runs over the lap end
    (last route point -> point 0), not into the start run-up "pre"; samples of the run-up are laid backwards from point 0 onto the lap end
    (Termina 2026-12-09: point 0 deleted, the run-up's wall was joined to point 1 and stood across the road)."""
    fr, of = corr.kfrei[left], corr.koffen[left]
    nc = len(corr.cp)
    if not any(fr) and not any(of):
        return edge
    first = {}
    for k, c in enumerate(SEG):
        first.setdefault(c, k)

    def anchor(c):                                # wall edge at cp index c (None: deleted)
        if of[c]:
            return None
        if fr[c] is not None:
            p = corr.cp[c]
            return (p[0] + fr[c][0], p[2] + fr[c][1])
        e = edge[first.get(c, len(edge) - 1)]
        return (e[0], e[2])
    special = [bool(fr[c] is not None or of[c]) for c in range(nc)]
    out, n = list(edge), 0
    if getattr(corr, "loop", False) and nc > 3:
        m = nc - 1                                # route points = cp 1..m, lap index j = cp j+1
        lc = [0.0]
        for j in range(1, m):
            lc.append(lc[-1] + math.dist(corr.cp[j], corr.cp[j + 1]))
        tot = lc[-1] + math.dist(corr.cp[m], corr.cp[1])
        if all(of[1:]):
            return edge
        reg_s, reg_k = [], []                     # lap position of the ordinary samples (course pieces)
        for k, (c, t) in enumerate(zip(SEG, TT)):
            if c > 0:
                j0 = c - 1
                reg_s.append(lc[j0] + (lc[min(c, m - 1)] - lc[j0]) * t if c < m else lc[j0])
                reg_k.append(k)
        lap_end = special[1] or special[m]        # the run-up is only moved where the lap end has edited points
        for k, (c, t) in enumerate(zip(SEG, TT)):
            if c == 0:                            # start run-up: laid backwards from point 0 onto the lap end
                if not lap_end:
                    continue
                s = (tot - (1.0 - t) * math.dist(corr.cp[0], corr.cp[1])) % tot
                if s >= lc[m - 1]:
                    j0, j1 = m - 1, 0
                else:
                    j0 = max(0, bisect.bisect_right(lc, s) - 1)
                    j1 = j0 + 1
                if not (special[j0 + 1] or special[j1 % m + 1]):
                    # ordinary piece: the computed wall edge of the course sample at the same lap position
                    q = min(range(len(reg_s)), key=lambda i: min(abs(reg_s[i] - s), tot - abs(reg_s[i] - s)))
                    e = edge[reg_k[q]]
                    out[k] = (e[0], P[k][1], e[2])
                    n += 1
                    continue
            else:
                j0, j1 = c - 1, c
                s = lc[j0] + (lc[min(j1, m - 1)] - lc[j0]) * t if j1 < m else lc[j0]
            if not (special[j0 + 1] or special[j1 % m + 1]):
                continue
            a = j0                                # previous remaining edge point (over the lap end)
            while of[a + 1]:
                a = (a - 1) % m
            b = j1 % m                            # next remaining edge point
            while of[b + 1]:
                b = (b + 1) % m
            A, B = anchor(a + 1), anchor(b + 1)
            dab = (lc[b] - lc[a]) % tot
            if A is None or B is None or dab < 1e-6:
                continue
            u = min(1.0, max(0.0, ((s - lc[a]) % tot) / dab))
            out[k] = (A[0] + (B[0] - A[0]) * u, P[k][1], A[1] + (B[1] - A[1]) * u)
            n += 1
        print("Freie/gelöschte Randpunkte %s: %d Wandstücke (Runde)" % ("links" if left else "rechts", n))
        return out
    cum = [0.0]
    for c in range(1, nc):
        cum.append(cum[-1] + math.dist(corr.cp[c - 1], corr.cp[c]))
    for k, (c, t) in enumerate(zip(SEG, TT)):
        if not (special[c] or (c + 1 < nc and special[c + 1])):
            continue
        a = c                                     # previous remaining edge point
        while a > 0 and of[a]:
            a -= 1
        b = min(c + 1, nc - 1)                    # next remaining edge point
        while b < nc - 1 and of[b]:
            b += 1
        A, B = anchor(a), anchor(b)
        if A is None or B is None or cum[b] - cum[a] < 1e-6:
            continue
        u = (cum[c] + (cum[min(c + 1, nc - 1)] - cum[c]) * t - cum[a]) / (cum[b] - cum[a])
        u = min(1.0, max(0.0, u))
        out[k] = (A[0] + (B[0] - A[0]) * u, P[k][1], A[1] + (B[1] - A[1]) * u)
        n += 1
    print("Freie/gelöschte Randpunkte %s: %d Wandstücke" % ("links" if left else "rechts", n))
    return out


def _unfold(E, window=40, schnitte=None, seite=None):
    """inner wall edge of a tight bend (radius < half width) runs backwards and folds over itself; every
    loop it makes (a piece crossing a later one) is pulled together into the crossing point - the same
    guard the road band has (design_tracks.road_band), now for the walls too (2026-12-05)"""
    E = [list(p) for p in E]
    n = len(E)

    def cross_t(p1, p2, p3, p4):
        d1 = (p2[0] - p1[0], p2[2] - p1[2])
        d2 = (p4[0] - p3[0], p4[2] - p3[2])
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:
            return None
        t = ((p3[0] - p1[0]) * d2[1] - (p3[2] - p1[2]) * d2[0]) / den
        u = ((p3[0] - p1[0]) * d1[1] - (p3[2] - p1[2]) * d1[0]) / den
        return t if 0 <= t <= 1 and 0 <= u <= 1 else None
    i = 0
    while i < n - 1:
        hit = None
        for j in range(i + 2, min(n - 1, i + window)):
            tt = cross_t(E[i], E[i + 1], E[j], E[j + 1])
            if tt is not None:
                hit = (j, tt)
        if hit:
            j, tt = hit
            piv = [E[i][k] + (E[i + 1][k] - E[i][k]) * tt for k in range(3)]
            if schnitte is not None:
                schnitte.append({"seite": "links" if seite else "rechts", "von": i, "bis": j + 1, "punkt": list(piv)})
            for k in range(i + 1, j + 1):
                E[k] = list(piv)
            i = j
        i += 1
    return [tuple(p) for p in E]


# route.json "kollision_original": true - the level's collision layer is a game's own collision (Mario Kart,
# Zelda, Sunshine: tools/build_mkdd.py, build_set2.py), not the look: keep all of its floor near the course
ORIGINAL_KOLLISION = False


def _boden_waehlen(tris, flags, corr, sc, shortcuts=(), solid=False):
    """floor triangles of the game collision near the corridor (+ solid walls, death planes) - the first part of
    build_collision, also used by wandkanten() for the editor (19.12., user: "Der Streckeneditor soll immer genau
    das anzeigen, was im Spiel landet.")"""
    floor, solid_walls, death = [], [], []
    floor_up, floor_dy = [], []
    # route switch (24.12., only Sunset): match floors only to shortcuts at a similar height (see _near_shortcut).
    # General fix after 1.0.1 with a play test - it would add floor on 33 tracks (work/.../power_neu/rueckpruefung)
    abk_hoehe = 30.0 if (CUR_ROUTE or {}).get("kollision_abk_hoehe") else None
    deep = []                                         # floor 40-80 below the line, kept where nothing covers it
    FLAECHEN_KEYS.clear()
    fl_idx = FLAECHEN_TRIS if FLAECHEN_FUER and FLAECHEN_FUER[0] is tris else ()
    for t, (a, b, c) in enumerate(tris):
        if flags[t] & 2:                              # marked "no collision" (e.g. grind rail tubes)
            continue
        if flags[t] & 4:                              # deadly surface (poison pools): collision type 2
            death.append(tuple((v[0] / sc, v[1] / sc, v[2] / sc) for v in (a, b, c)))
            continue
        a, b, c = [(v[0] / sc, v[1] / sc, v[2] / sc) for v in (a, b, c)]
        if t in fl_idx:
            FLAECHEN_KEYS.add(tuple(sorted((a, b, c))))
        n = norm(cross(sub(b, a), sub(c, a)))
        if n[1] < 0:                                  # Heroes winding varies: floors face up
            b, c = c, b
            n = (-n[0], -n[1], -n[2])
        # flag 16: a game collision's steep slope that is a wall there (Mario Kart has no vertical walls - its
        # rock faces are 60-75 degree slopes; as floor the riders drove up and over them, user test 2026-12-05)
        if n[1] < FLOOR_MIN_NY or flags[t] & 16:
            if (solid or flags[t] & 24) and (abs(n[1]) < 0.7 or flags[t] & 16):   # flag 8: marked obstacle (container, pillar)
                cen = tuple((a[i] + b[i] + c[i]) / 3 for i in range(3))
                lat, dy, w, _ = corr.nearest(cen)
                size = max(math.dist(cen, a), math.dist(cen, b), math.dist(cen, c))
                near = _near_shortcut(cen, shortcuts) if shortcuts and not (lat < w + 25 + size) else None
                if (lat < w + 25 + size and -WALL_LOW - size < dy < WALL_HIGH + size) or \
                        (near is not None and near[0] <= size + 10 and -WALL_LOW - size < cen[1] - near[1] < WALL_HIGH + size):
                    solid_walls += [(a, b, c), (a, c, b)]          # also walls drawn beside shortcuts / areas (editor)
            continue
        cen = tuple((a[i] + b[i] + c[i]) / 3 for i in range(3))
        lat, dy, w, _ = corr.nearest(cen)
        water = flags[t] & 1
        reach = w + 3.0                               # a little beyond the walls
        size = max(math.dist(cen, a), math.dist(cen, b), math.dist(cen, c))
        ok = lat <= reach + size and (water or abs(dy) <= 40.0)   # other levels are left out
        if not ok and ORIGINAL_KOLLISION and lat <= reach + size:
            # game collision (library tracks): big terrain triangles - compare the course height with
            # the triangle's whole height range, not only its centre
            ys = (a[1], b[1], c[1])
            kurs_y = cen[1] - dy
            ok = min(ys) - 40.0 <= kurs_y <= max(ys) + 40.0
        if not ok and shortcuts:
            near = _near_shortcut(cen, shortcuts, hoehe=abk_hoehe)
            ok = near is not None and near[0] <= size and abs(cen[1] - near[1]) <= 30.0
        if not ok and lat <= reach + size and -DEEP_FLOOR <= dy < -40.0 and not water:
            deep.append(((a, b, c), abs(dy)))
        if ok:
            floor.append((a, b, c))
            low = dy < -3.0 or min(corr.nearest(v)[1] for v in (a, b, c)) < -3.0   # a corner below the course line
            floor_up.append(low and not water)                                    # -> may be an underside
            floor_dy.append(abs(dy))
    if deep:
        # the line floats over a dip (Mushroom Gorge 2026-12-09: 44 above the floor, the floor was left out,
        # riders fell through a hole of 6 line points): keep it where no kept floor lies above it
        cen = [tuple((t[0][i] + t[1][i] + t[2][i]) / 3 + (DEEP_FLOOR + 20.0 if i == 1 else 0.0) for i in range(3)) for t, _d in deep]
        cov = _floor_gaps(floor, cen, below=DEEP_FLOOR + 18.0, above=0.0)
        for (t, dyv), g in zip(deep, cov):
            if g <= 0.0:
                floor.append(t)
                floor_up.append(False)
                floor_dy.append(dyv)
    if not ORIGINAL_KOLLISION:                   # game collision has no undersides / stacked copies
        keep = drop_covered(floor, floor_up, return_index=True)          # floor_up here: "candidate" flags
        floor, floor_dy = [floor[k] for k in keep], [floor_dy[k] for k in keep]
        floor = drop_stacked(floor, floor_dy)
    return floor, solid_walls, death


def wandkanten(corr, floor, schnitte=None):
    """corridor wall edges as they land in the game, per side (True = left): smooth course line, width, pulled in
    to the floor edge (KANTEN_WAND), free / deleted edge points of the editor, and every fold of the edge cut at
    its crossing point (_unfold). -> (P, SEG, TT, WO, {True: edge, False: edge}), Riders units. The editor draws
    the same edges (tools/begrenzung.py, 19.12.). schnitte: list, gets one entry per cut."""
    S_, SWL, SWR, _seg = corr._smooth()
    _st = max(1, int(round(WALL_STEP / SMOOTH_STEP)))
    P = [tuple(q) for q in S_[::_st]] + ([tuple(S_[-1])] if (len(S_) - 1) % _st else [])
    SEG = list(_seg[::_st]) + ([_seg[-1]] if (len(S_) - 1) % _st else [])
    TT = list(corr._smt[::_st]) + ([corr._smt[-1]] if (len(S_) - 1) % _st else [])
    WO = [min(corr.cwo[k], corr.cwo[min(k + 1, len(corr.cwo) - 1)]) for k in SEG]
    PW = {True: list(SWL[::max(1, int(round(WALL_STEP / SMOOTH_STEP)))]), False: list(SWR[::max(1, int(round(WALL_STEP / SMOOTH_STEP)))])}
    if len(PW[True]) < len(P):
        PW[True].append(SWL[-1]); PW[False].append(SWR[-1])
    kanten = {}
    for side in (1, -1):
        edge = []
        nrms = []
        for i in range(len(P)):
            a, b = P[max(0, i - 1)], P[min(len(P) - 1, i + 1)]
            t = norm((b[0] - a[0], 0.0, b[2] - a[2]))
            nrms.append((-t[2] * side, 0.0, t[0] * side))     # outwards on this side
        ws = list(PW[side == 1][:len(P)])
        if KANTEN_WAND:
            ws2 = _edge_widths(floor, P, nrms, ws)
            print("Kantenwand %s: %d von %d Wandstücken an die Bodenkante gezogen"
                  % ("links" if side == 1 else "rechts", sum(1 for u, v in zip(ws, ws2) if v < u - 0.5), len(ws)))
            ws = ws2
        for i in range(len(P)):
            w = ws[i]
            edge.append((P[i][0] + nrms[i][0] * w, P[i][1], P[i][2] + nrms[i][2] * w))
        edge = _free_edges(edge, P, SEG, TT, corr, side == 1)
        edge = _unfold(edge, schnitte=schnitte, seite=side == 1)
        kanten[side == 1] = edge
    return P, SEG, TT, WO, kanten


def build_collision(tris, flags, corr, sc, solid=False, shortcuts=()):
    """solid=True: steep visible surfaces close to the corridor (building walls, hall walls,
    pillars) also become walls, double-sided. shortcuts: floors along them are kept and the
    corridor walls are opened where they leave / rejoin the course."""
    # fork roads with "offen": "enden" (route.forks, 2026-12-13 Dino Dino Jungle: wide bridge running beside the
    # narrow one) open the corridor walls only where they branch off / join (first and last two segments), not
    # along the whole stretch where they run parallel to the line - else riders fall off the narrow bridge
    oeffner = []
    for s_ in shortcuts:
        if s_.get("offen") in ("nie", "kreuzung"):   # floor only (rail band) / opened by real crossings below
            continue
        if s_.get("offen") == "enden" and len(s_["pts"]) > 4:
            oeffner += [dict(s_, pts=s_["pts"][:3]), dict(s_, pts=s_["pts"][-3:])]
        else:
            oeffner.append(s_)
    floor, solid_walls, death = _boden_waehlen(tris, flags, corr, sc, shortcuts, solid)
    walls = []
    del SCHNITTE[:]
    P, SEG, TT, WO, KANTEN = wandkanten(corr, floor, SCHNITTE)
    for side in (1, -1):
        edge = KANTEN[side == 1]
        # rails and their run-outs ("offen": "kreuzung", schienen_wege): the wall opens only where a rail segment
        # really crosses a wall segment (+-1 segment), not along a rail running parallel just outside the wall
        kreuz = set()
        for s_ in shortcuts:
            if s_.get("offen") != "kreuzung":
                continue
            R = s_["pts"]
            for i in range(len(edge) - 1):
                e0, e1 = edge[i], edge[i + 1]
                for q in range(len(R) - 1):
                    a_, b_ = R[q], R[q + 1]
                    if _seg_kreuz(e0, e1, a_, b_) and -WALL_LOW - 10 < (a_[1] + b_[1]) / 2 - (e0[1] + e1[1]) / 2 < WALL_HIGH + 10:
                        kreuz.update((i - 1, i, i + 1))
                        break
        if kreuz:
            print("Schienen kreuzen die Kantenwand %s: %d Wandstücke offen" % ("links" if side == 1 else "rechts", len(kreuz)))
        WALL_EDGES[side == 1] = list(edge)            # the AI line 0xDC runs between these (build_ai_line)
        WALL_EDGES["seg"] = list(SEG)
        # wall foot down to the floor where the line floats above it (gap measured at the line and the edge)
        gap = [max(g1, g2) for g1, g2 in zip(_floor_gaps(floor, P), _floor_gaps(floor, edge))]
        for i in range(len(edge) - 1):
            e0, e1 = edge[i], edge[i + 1]
            if math.hypot(e1[0] - e0[0], e1[2] - e0[2]) < 1e-3:     # pulled together at a tight bend
                continue
            lo0, hi0 = (e0[0], e0[1] - WALL_LOW - gap[i], e0[2]), (e0[0], e0[1] + WO[i], e0[2])
            lo1, hi1 = (e1[0], e1[1] - WALL_LOW - gap[i + 1], e1[2]), (e1[0], e1[1] + WO[i + 1], e1[2])
            q = [(lo0, lo1, hi1), (lo0, hi1, hi0)]
            # face the track: normal must point towards the route
            mid = P[i]
            n = cross(sub(q[0][1], q[0][0]), sub(q[0][2], q[0][0]))
            to_track = sub(mid, lo0)
            if n[0] * to_track[0] + n[2] * to_track[2] < 0:
                q = [(x, z, y) for (x, y, z) in q]
            if i in kreuz:
                continue
            if shortcuts:                             # opening where a shortcut crosses the edge
                m = ((e0[0] + e1[0]) / 2, (e0[1] + e1[1]) / 2, (e0[2] + e1[2]) / 2)
                near = _near_shortcut(m, oeffner, extra=6.0) if oeffner else None
                if near is not None and near[0] <= 0 and m[1] - WALL_LOW - 10 < near[1] < m[1] + WALL_HIGH + 10:
                    continue
            walls += q
    floor = simplify(floor, SNAP)
    # guaranteed floor under the start grid (flat, at the height of the first route point)
    s0, d = corr.p[0], corr.dir
    nx, nz = -d[2], d[0]
    w = max(corr.wl[0], corr.wr[0])
    q = [(s0[0] + d[0] * f + nx * w * g, s0[1], s0[2] + d[2] * f + nz * w * g) for f, g in ((-PRE_START, -1), (-PRE_START, 1), (10, 1), (10, -1))]

    def has_floor(x, z, y):
        for t in floor:
            a, b, c = t
            dd = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
            if abs(dd) < 1e-9:
                continue
            l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / dd
            l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / dd
            if min(l1, l2, 1 - l1 - l2) >= 0 and abs(l1 * a[1] + l2 * b[1] + (1 - l1 - l2) * c[1] - y) < 8:
                return True
        return False
    # only where the road does not already carry the grid: on a closed lap the road before the line rises
    # or falls, a flat extra floor there was a step riders slipped under (2026-12-03, Storm Temple)
    grid_pts = [(s0[0] - d[0] * f, s0[2] - d[2] * f) for f in (5, 20, 35, PRE_START - 2)]
    if not all(has_floor(x, z, s0[1]) for x, z in grid_pts):
        for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
            n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            floor.append(t if n[1] > 0 else (t[0], t[2], t[1]))
    walls += solid_walls
    walls += rampen_waende(CUR_ROUTE, sc)            # 24.12.: wedge sides / back as walls
    global WALL_TRIS
    WALL_TRIS = list(walls)
    # floor patches over cracks found by the CPU test run (route "boden_flicken", tools/risse_finden.py, 2026-12-09):
    # [x, y, z, half size x, slope x, slope z(, half size z)] in Riders units - a flat rectangle following the
    # surrounding floor
    for fl in (CUR_ROUTE or {}).get("boden_flicken", ()):
        x, y, z, h = (float(v) for v in fl[:4])
        gx, gz = (float(fl[4]), float(fl[5])) if len(fl) >= 6 else (0.0, 0.0)
        hz = float(fl[6]) if len(fl) >= 7 else h
        Q = [(x + dx, y + gx * dx + gz * dz - 0.05, z + dz) for dx, dz in ((-h, -hz), (h, -hz), (h, hz), (-h, hz))]
        for t in ((Q[0], Q[1], Q[2]), (Q[0], Q[2], Q[3])):
            n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
            floor.append(t if n[1] > 0 else (t[0], t[2], t[1]))
    global FLOOR_FINAL
    FLOOR_FINAL = floor
    meshes = grid_meshes(floor, 0) + grid_meshes(walls, 0x10000)
    if death:                                         # death plane: the game resets the rider
        fixed = []
        for a, b, c in death:
            n = cross(sub(b, a), sub(c, a))
            fixed.append((a, b, c) if n[1] > 0 else (a, c, b))
        meshes += grid_meshes(fixed, 0x20000)
    return meshes, len(floor), len(walls)


KICK_LEN = 12.0       # trick ramp surface length along the route (Riders units)


def ramp_kickers(ramps, corr, sc, vorn=None):
    """Editor ramps (p in level units, heading in degrees) -> sloped ramp patches on the wedge.
    Type per ramp: "FF" trick ramp = collision 5, "BF" high ramp = 6, "FLY" fly ramp = 0x11 (17).
    Fly ramp: GameCube test 15.12. - on type 9 (the optional jump surface) flyers only charged a jump;
    every original fly plate is type 0x11, kind 2, a small sloped plate (ny 0.96-0.996, 16-285 sq. units,
    measured in the 16 originals' collision). Every original ramp surface has the
    mesh kind byte 2 (measured 2026-12-02) - with 0 the game ignored ours ("nur drüberfahren")."""
    tris = {}
    for i, r in enumerate(ramps):
        typ = "FLY" if r.get("fly") else r.get("type", "FF")
        p = tuple(v / sc for v in r["p"])
        h = math.radians(r.get("heading", 0.0))
        f = (math.sin(h), 0.0, math.cos(h))
        nx, nz = -f[2], f[0]
        w, hh, L = _rampen_mass(r, typ)                                   # FLY: flat plate (FLY_*)
        # "neigung" (rise per unit along the heading, set2_extras) lets the wedge follow a sloped floor;
        # "lift": surface above the floor at the start (set-2 ramps 0.15 = flush; old ramps 0.4)
        ng = float(r.get("neigung", 0.0))
        lift = float(r.get("lift", 0.4 if "neigung" not in r else 0.15))
        q = (p[0] + f[0] * L, p[1] + ng * L, p[2] + f[2] * L)
        if typ == "OPT" and r.get("form", "kante") == "kante":
            lift = float(r.get("lift", 0.1))                               # flat strip just over the floor
            ya = p[1] + lift
        else:
            ya = vorn[i]["neu"] if vorn and vorn[i]["neu"] is not None else p[1] + lift   # same front edge as the wedge
        qu = float(r.get("quer", 0.0))                # 15.12.: sideways slope, same corners as rampen_keile
        c = [(p[0] + nx * w * g, ya + qu * w * g, p[2] + nz * w * g) for g in (-1, 1)] + \
            [(q[0] + nx * w * g, q[1] + hh + lift + qu * w * g, q[2] + nz * w * g) for g in (1, -1)]
        teile = [(typ, c)]
        if typ == "BF":                               # 15.12.: quarter circle, one quad per facet (rampen_profil)
            O = _rampen_oben(r, typ, p, f, nx, nz, w, hh, L, ya, lift, qu, ng)
            teile = [(typ, [O[k][0], O[k][1], O[k + 1][1], O[k + 1][0]]) for k in range(len(O) - 1)]
        if typ == "FLY" and 0 < FLY_STREIFEN < L:     # kicker of normal road, 0x11 strip at the top edge
            t = 1.0 - FLY_STREIFEN / L
            m = [tuple(c[0][k] + (c[3][k] - c[0][k]) * t for k in range(3)),
                 tuple(c[1][k] + (c[2][k] - c[1][k]) * t for k in range(3))]
            teile = [("BODEN", [c[0], c[1], m[1], m[0]]), ("FLY", [m[0], m[1], c[2], c[3]])]
        for art, cc in teile:
            for tr in ((cc[0], cc[1], cc[2]), (cc[0], cc[2], cc[3])):
                n = cross(sub(tr[1], tr[0]), sub(tr[2], tr[0]))
                tris.setdefault(art, []).append(tr if n[1] > 0 else (tr[0], tr[2], tr[1]))
        if typ == "FLY" and FLY_RUECK > 0:          # back slope = normal road (FLY_RUECK)
            e = (q[0] + f[0] * FLY_RUECK, q[1] + ng * FLY_RUECK - 0.3, q[2] + f[2] * FLY_RUECK)
            d = [c[3], c[2]] + [(e[0] + nx * w * g, e[1] + qu * w * g, e[2] + nz * w * g) for g in (1, -1)]
            for tr in ((d[0], d[1], d[2]), (d[0], d[2], d[3])):
                n = cross(sub(tr[1], tr[0]), sub(tr[2], tr[0]))
                tris.setdefault("BODEN", []).append(tr if n[1] > 0 else (tr[0], tr[2], tr[1]))
    out = []
    for typ, ts in tris.items():
        if typ == "BODEN":
            out += grid_meshes(ts, 0)
            continue
        out += grid_meshes(ts, {"FF": 0x50000, "BF": 0x60000, "FLY": 0x110000, "OPT": 0x90000}.get(typ, 0x50000), kind=2)
    return out


def kickers(corr, dists):
    """Trick ramps (collision type 5, front facing): a flat patch 0.3 above the road at each
    course distance; jumping off it starts the kicker arc and gives a trick (air refill)."""
    tris = []
    for d in dists:
        p = _route_at(corr, d)
        q = _route_at(corr, d + KICK_LEN)
        t = norm((q[0] - p[0], 0.0, q[2] - p[2]))
        nx, nz = -t[2], t[0]
        seg = corr.nearest(p)[3]
        w = max(corr.wl[min(seg, len(corr.wl) - 1)], corr.wr[min(seg, len(corr.wr) - 1)])
        c = [(p[0] + nx * w * g, p[1] + 0.3, p[2] + nz * w * g) for g in (-1, 1)] +             [(q[0] + nx * w * g, q[1] + 0.3, q[2] + nz * w * g) for g in (1, -1)]
        for tr in ((c[0], c[1], c[2]), (c[0], c[2], c[3])):
            n = cross(sub(tr[1], tr[0]), sub(tr[2], tr[0]))
            tris.append(tr if n[1] > 0 else (tr[0], tr[2], tr[1]))
    return grid_meshes(tris, 0x50000, kind=2) if tris else []


SNAP = 0.5                       # collision vertex clustering grid (Riders units)
# 28.12. (user: "A: Export anpassen"): floors of the editor areas ("flaechen", textures fl_*) keep their exact
# height - only x / z snap. With y on the 0.5 grid a gently falling area road became a staircase (Mystic canal:
# 0.075 fall per 2 units -> 6-8 units flat, then 0.25 down over 2 units, 18 times; riders kept "sagging").
# Original / imported geometry is snapped as before (tracks without areas stay bit-identical).
FLAECHEN_TRIS = set()            # load_level: triangle indices with an fl_* texture
FLAECHEN_FUER = []               # ... of this tris list (no stale indices for another list)
FLAECHEN_KEYS = set()            # _boden_waehlen: those triangles in Riders units (sorted corners)


def simplify(tris, g):
    """Vertex clustering: snap corners to a grid, drop collapsed and duplicate triangles.
    Area floors (FLAECHEN_KEYS) snap only x / z and keep their height."""
    out, seen = [], set()
    for t in tris:
        if FLAECHEN_KEYS and tuple(sorted(t)) in FLAECHEN_KEYS:
            q = tuple((round(v[0] / g) * g, v[1], round(v[2] / g) * g) for v in t)
            if (q[0][0], q[0][2]) in ((q[1][0], q[1][2]), (q[2][0], q[2][2])) or (q[1][0], q[1][2]) == (q[2][0], q[2][2]):
                continue
        else:
            q = tuple(tuple(round(v[i] / g) * g for i in range(3)) for v in t)
        if q[0] == q[1] or q[1] == q[2] or q[0] == q[2]:
            continue
        n = cross(sub(q[1], q[0]), sub(q[2], q[0]))
        if n[1] <= 0 or math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) < 1e-3:
            continue
        key = tuple(sorted(q))
        if key in seen:
            continue
        seen.add(key)
        out.append(q)
    return out


def grid_meshes(tris, attr, kind=0):
    cells = {}
    for t in tris:
        cx = sum(v[0] for v in t) / 3
        cz = sum(v[2] for v in t) / 3
        cells.setdefault((math.floor(cx / CELL), math.floor(cz / CELL)), []).append(t)
    out = []
    for k in sorted(cells):
        ts = cells[k]
        for i in range(0, len(ts), MAX_TRIS):
            out.append({"tris": ts[i:i + MAX_TRIS], "attr": attr, "kind": kind})
    return out


def dummy_collision():
    far = -SINK * 2
    return collision.write([{"tris": [((0.0, far, 0.0), (0.0, far, 1.0), (1.0, far, 0.0))], "attr": 0, "kind": 0}])


# ------------------------------------------------------------------ course line
def _ueber_boden(q, a=None, n=8):
    """q lifted to 0.5 above the game floor where the floor lies up to 12 above it (also checked along a -> q).
    The game puts a fallen rider back onto the course line: a line point inside a rising floor (Bianco Hills,
    behind the start line 2.2 below the road) set riders under the floor again and again (CPU test 2026-12-09)."""
    if not FLOOR_FINAL:
        return q
    y = q[1]
    for t in ([1.0] if a is None else [i / n for i in range(n + 1)]):
        x = q[0] if a is None else a[0] + (q[0] - a[0]) * t
        z = q[2] if a is None else a[2] + (q[2] - a[2]) * t
        yr = q[1] if a is None else a[1] + (q[1] - a[1]) * t
        h = floor_top(x, z, yr - 1.0, yr + 12.0)
        if h is not None and h + 0.5 > yr:
            y = max(y, q[1] + (h + 0.5 - yr) / max(t, 0.2))    # the line a -> q rises with t
    return (q[0], y, q[2])


SCHNITTE = []                    # build_collision: cuts of the wall edges at their crossing points (wandkanten)
WALL_EDGES = {}                  # build_collision: final corridor wall edges per side (True = left) + "seg"
WALL_TRIS = []                   # build_collision: every wall triangle of the export
AI_MARGIN = 5.0                  # AI line: distance kept from the walls (Riders units)
AI_MIN = 4.0                     # AI line: smallest half width
# tracks that keep the course line as AI line: CPU tests 2026-12-10 (three variants of the new line) - City Escape,
# Mushroom Bridge, City in the Sky finished more often / faster with the old line
KI_LINIE_ALT = {"mk_mushroom_bridge", "tp_stadt_in_den_wolken"}
AI_MAX = 30.0                    # AI line: largest half width (original AI lines: mostly 15, at most 40)
# KI_LINIE_NEU="breite=20,innen=0.5" (test 2026-12-12, analysis of the 16 original AI lines,
# work/cpu_testlauf/Analyse_Originallinien_2026-12-12.md: half width median 15, at most 25-40; in tight bends the
# original line lies 3-7 inside): half width at most `breite`; in bends the point moves towards the inside by
# `innen` x the free room on that side (x bend strength, full from KURVE_VOLL degrees over +-2 points). The wall
# distance of rule 3 stays first. Without the variable the build is unchanged.
KURVE_VOLL = 30.0


def _ki_neu():
    v = os.environ.get("KI_LINIE_NEU")
    if not v:
        return None
    d = {"breite": 20.0, "innen": 0.5}
    for teil in v.split(","):
        if "=" in teil:
            k, w = teil.split("=", 1)
            d[k.strip()] = float(w)
    return d


def _wall_between(a, b):
    """True if a wall triangle of the export stands between a and b (riding height 1.5 and 4 above)"""
    import numpy as np
    if not WALL_TRIS:
        return False
    T = getattr(_wall_between, "_T", None)
    if T is None or getattr(_wall_between, "_n", -1) != len(WALL_TRIS):
        T = np.array(WALL_TRIS, float)
        _wall_between._T, _wall_between._n = T, len(WALL_TRIS)
        _wall_between._lo, _wall_between._hi = T.min(1), T.max(1)
    for hgt in (1.5, 4.0):
        o = np.array([a[0], a[1] + hgt, a[2]])
        e = np.array([b[0], a[1] + hgt + (b[1] - a[1]), b[2]])
        dv = e - o
        L = float(np.linalg.norm(dv))
        if L < 1e-6:
            continue
        d = dv / L
        bl, bh = np.minimum(o, e) - 0.01, np.maximum(o, e) + 0.01
        m = np.all((_wall_between._hi >= bl) & (_wall_between._lo <= bh), 1)
        if not m.any():
            continue
        A = T[m]
        e1, e2 = A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]
        h = np.cross(d, e2)
        det = (e1 * h).sum(1)
        ok = np.abs(det) > 1e-12
        f = 1 / np.where(ok, det, 1)
        sv = o - A[:, 0]
        u = f * (sv * h).sum(1)
        q = np.cross(sv, e1)
        v = f * (q * d).sum(1)
        t = f * (e2 * q).sum(1)
        if (ok & (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (t > 0.02 * L) & (t < 0.98 * L)).any():
            return True
    return False


def build_ai_line(corr, n, widths):
    """AI line 0xDC from the real road (user 2026-12-10, Dino Dino: the CPUs cut the hairpin at point 128 and
    points 13-15 into the fences, the editor's edge points had moved the walls but the AI line still had
    max(wl, wr) on both sides). Point i = middle between the final left / right wall edge at route point i
    (the exporter's own walls: width, floor edge, free / deleted edge points), half width = half the road
    minus AI_MARGIN (at least AI_MIN). A point stays on the course line where the middle is doubtful (wall
    between, edges folded, far off). The original stages also have their own AI line (other points, half
    widths mostly 15 where the course line has 30). -> (points, half widths) for the first n route points"""
    if True not in WALL_EDGES or False not in WALL_EDGES:
        return None
    seg = WALL_EDGES["seg"]
    first = {}
    for k, c in enumerate(seg):
        first.setdefault(c, k)
    pts, ws, mitte, zurueck = [], [], 0, 0
    lage = []                        # per point: (lat_l, lat_r, c) where the middle was usable, else None
    nc = len(corr.cp)
    for i in range(n):
        k = first.get(i + 1, len(seg) - 1) if i + 1 < nc - 1 else len(seg) - 1
        Lq, Rq = WALL_EDGES[True][k], WALL_EDGES[False][k]
        p = corr.p[i]
        a, b = corr.p[max(0, i - 1)], corr.p[min(n - 1, i + 1)]
        t = norm((b[0] - a[0], 0.0, b[2] - a[2]))
        nl = (-t[2], 0.0, t[0])                                      # towards the left wall
        lat_l = (Lq[0] - p[0]) * nl[0] + (Lq[2] - p[2]) * nl[2]
        lat_r = (Rq[0] - p[0]) * nl[0] + (Rq[2] - p[2]) * nl[2]
        breite = math.hypot(Lq[0] - Rq[0], Lq[2] - Rq[2])
        # only a side where a real wall stands inside the band counts (CPU test 2026-12-10 v2: narrowing at open
        # floor edges / drops - Mushroom Bridge, City in the Sky - made the CPUs stop more often)
        reach = widths[i] + AI_MARGIN
        if not _wall_between(p, (p[0] + nl[0] * reach, p[1], p[2] + nl[2] * reach)):
            lat_l = max(lat_l, reach)
        if not _wall_between(p, (p[0] - nl[0] * reach, p[1], p[2] - nl[2] * reach)):
            lat_r = min(lat_r, -reach)
        # as little as needed (CPU test 2026-12-10: the middle with at most 30 made City in the Sky, Mushroom
        # Gorge stop finishing): keep the course point and its width, narrow / shift only where the band
        # would reach closer than AI_MARGIN to a wall
        hw = max(AI_MIN, min(widths[i], (lat_l - lat_r) / 2 - AI_MARGIN))
        c = min(max(0.0, lat_r + AI_MARGIN + hw), lat_l - AI_MARGIN - hw) if lat_l - lat_r > 2 * (AI_MIN + AI_MARGIN) \
            else (lat_l + lat_r) / 2
        m = (p[0] + nl[0] * c, p[1], p[2] + nl[2] * c)
        off = abs(c)
        ok = lat_l > 1.0 and lat_r < -1.0 and off <= max(widths[i], 1.0)
        if ok and off > 0.5 and _wall_between(p, m):
            ok = False
        if ok:
            pts.append(m if off > 0.05 else p)
            ws.append(hw)
            mitte += off > 0.5
            lage.append((lat_l, lat_r, c, nl))
        else:                                                         # course point, its own room to the walls
            room = min(abs(lat_l), abs(lat_r)) if lat_l > 0 > lat_r else widths[i]
            pts.append(p)
            ws.append(max(AI_MIN, min(room - AI_MARGIN, widths[i], AI_MAX)))
            zurueck += 1
            lage.append(None)
    neu = _ki_neu()
    if neu:
        pts, ws = _ki_ideallinie(corr, n, pts, ws, widths, lage, neu)
    # a straight AI segment must not cut through a wall where the course segment does not
    for i in range(n):
        j = (i + 1) % n
        if pts[i] is corr.p[i] and pts[j] is corr.p[j]:
            continue
        if _wall_between(pts[i], pts[j]) and not _wall_between(corr.p[i], corr.p[j]):
            for q in (i, j):
                if pts[q] is not corr.p[q]:
                    pts[q] = corr.p[q]
                    zurueck += 1
    print("KI-Linie: %d von %d Punkten zur Fahrbahnmitte verschoben, %d auf der Kurslinie, Halbbreite %.1f..%.1f"
          % (sum(1 for i in range(n) if pts[i] is not corr.p[i] and math.dist(pts[i], corr.p[i]) > 0.5), n, zurueck,
             min(ws), max(ws)))
    return pts, ws


def _ki_ideallinie(corr, n, pts, ws, widths, lage, neu):
    """KI_LINIE_NEU: narrower band + points towards the inside of bends (see _ki_neu). Only points whose wall
    middle was usable (lage not None) move; the shift is smoothed only between such neighbours (no smoothing
    across points without floor / walls)."""
    loop = bool(getattr(corr, "loop", False))
    P = corr.p
    def idx(k):
        return k % n if loop else min(max(k, 0), n - 1)
    ws = [min(w, neu["breite"]) for w in ws]
    roh = [0.0] * n
    for i in range(n):
        if lage[i] is None:
            continue
        a, m, b = P[idx(i - 2)], P[i], P[idx(i + 2)]
        t1 = (m[0] - a[0], m[2] - a[2])
        t2 = (b[0] - m[0], b[2] - m[2])
        if math.hypot(*t1) < 1e-6 or math.hypot(*t2) < 1e-6:
            continue
        links = -t1[1] * t2[0] + t1[0] * t2[1]                      # > 0: the course turns left
        winkel = math.degrees(abs(math.atan2(links, t1[0] * t2[0] + t1[1] * t2[1])))
        if winkel < 3.0:
            continue
        lat_l, lat_r, c, _nl = lage[i]
        frei = (lat_l - c if links > 0 else c - lat_r) - ws[i] - AI_MARGIN
        frei = min(frei, widths[i] - abs(c))                          # stay inside the course band
        if frei <= 0:
            continue
        roh[i] = (1 if links > 0 else -1) * neu["innen"] * frei * min(1.0, winkel / KURVE_VOLL)
    glatt = list(roh)
    for i in range(n):                                                # [1,2,3,2,1] over usable neighbours only
        if lage[i] is None:
            continue
        sw = sv = 0.0
        for d_, g in ((-2, 1), (-1, 2), (0, 3), (1, 2), (2, 1)):
            j = i + d_
            if not loop and not 0 <= j < n:
                continue
            j %= n
            if lage[j] is None:
                if abs(d_) == 1:
                    break
                continue
            sw += g
            sv += g * roh[j]
        if sw:
            glatt[i] = sv / sw
    out, bewegt = list(pts), 0
    for i in range(n):
        if lage[i] is None or abs(glatt[i]) < 0.3:
            continue
        lat_l, lat_r, c, nl = lage[i]
        c2 = min(max(c + glatt[i], lat_r + AI_MARGIN + ws[i]), lat_l - AI_MARGIN - ws[i])
        c2 = max(-widths[i], min(widths[i], c2))
        p = P[i]
        q = (p[0] + nl[0] * c2, pts[i][1], p[2] + nl[2] * c2)
        if _wall_between(p, q):
            continue
        out[i] = q
        bewegt += 1
    print("KI-Linie neu (breite %.0f, innen %.2f): %d Punkte zur Kurveninnenseite, Halbbreite %.1f..%.1f"
          % (neu["breite"], neu["innen"], bewegt, min(ws), max(ws)))
    return out, ws


# KI_ABZWEIGE=1 (user 2026-12-12 "Ja, einbauen"; work/cpu_testlauf/Analyse_Originallinien_2026-12-12.md, Nachtrag):
# shortcuts become own sub-lines of the AI line 0xDC like in the original stages, plus a target speed.
# Read in the game code: upper flag half = type number (1 Speed, 2 Fly, 3 Power; the CPU takes a segment only if
# its type mask has bit number-1), +0x2C priority (smallest wins), +0x2D weight for the random choice among equal
# priorities, +0x0C target speed (originals 120-190), half width: next segment once closer than width + 1.
# Sources: grind rails (route.rail_paths, Speed), dash ring chains (fly_paths, Fly), old shortcuts
# (route.shortcuts speed / fly / power). A branch whose link to the course crosses a wall is left out (rule 3).
# Without the variable the build is unchanged.
KI_ABZ_PRIO, KI_ABZ_GEWICHT, KI_HAUPT_GEWICHT = 100, 40, 60
KI_ABZ_NAH = 60.0                # branch start / end at most this far from the AI line
KI_ABZ_SCHRITT = 40.0            # point spacing on a branch
KI_ABZ_BREITE = {1: 8.0, 2: 15.0, 3: 15.0}
KI_TEMPO_VOR = 150.0             # target speed on the 2 AI segments before a branch / ramp
KI_TEMPO_KURVE = 120.0           # ... in tight bends (> KI_KURVE_ENG degrees over +-2 points)
KI_TEMPO_SCHIENE = 170.0         # ... on a rail branch
KI_KURVE_ENG = 45.0
TYPZAHL = {"speed": 1, "fly": 2, "power": 3}


def _ki_quellen(corr):
    """-> [(type number, points in Riders units)]"""
    route = CUR_ROUTE or {}
    out = []
    for r in route.get("rail_paths") or []:
        out.append((1, [tuple(map(float, q)) for q in r["pts"]], "Schiene"))
    if os.environ.get("KI_ABZWEIGE"):              # repair 16.12. (fallstellen.md): chains from the CORRECTED rings,
        out += _ki_ringketten(route, corr)         # built in the second pass after flugkorrektur (route["_ki_ringe_korr"])
    else:
        for f in fly_paths(route, corr):
            out.append((2, [tuple(map(float, q)) for q in f["pts"]], "Ringkette"))
    for sh in route.get("shortcuts") or []:
        t = TYPZAHL.get(sh.get("type"))
        if t and len(sh.get("pts") or []) >= 2:
            out.append((t, [tuple(map(float, q)) for q in sh["pts"]], "Abkürzung " + sh["type"]))
    return out


KI_RING_RAMPE = 130.0           # fly ramp at most this far behind ring 1 (flugkorrektur.START_SUCHE)
KI_RING_ANLAUF = 15.0           # AI point this far before the ramp along its heading: the riders cross the ramp straight
KI_RING_LANDUNG = 40.0          # landing point this far beyond the last ring along its exit (flugkorrektur.LANDE_WEG)
KI_RING_MAX = 12.0              # every game ring at most this far from the AI chain, else the chain is not offered
# user 2026-12-16 "Schienen + sturzfreie": only the ring chains without any fall of Tails/Wave in KI-Test 2
# (work/ki_test_1512/ergebnis2.md) become AI branches. Track folder -> {chain number: ring count}; a chain whose
# ring count no longer matches (track edited since) is left out. Rails are not affected by this list.
KI_RINGKETTEN_FREI = {
    "tww_windfall_island": {0: 11, 1: 11},
    "mystic_jungle_bau": {1: 11},          # Kette 0 (line 3): 4 falls at ring 2
    "oasis_ruins_bau": {0: 12},
    "z_hyrule_field": {0: 5, 1: 9},
    "storm_temple_bau": {1: 11},           # Kette 0 (line 3): 1 fall
    "data_highway_bau": {0: 13},
    "mementos": {0: 11},
    "z_termina_field": {0: 5, 1: 5},
    "mk_dino_dino_jungle": {1: 5},
}


def _ki_ringketten(route, corr):
    """KI_ABZWEIGE, repair 16.12.: ring chains as AI branches from the rings the game really gets (after
    flugkorrektur.ringe_korrigieren). Points: run-up before the fly ramp, ramp, EVERY ring, landing point.
    -> [(2, pts, "Ringkette:<info>")]; nothing in the first pass (before the ring correction)"""
    if not route.get("_ki_ringe_korr"):
        return []
    import flugkorrektur
    objs = route.get("objects", [])
    sc = float(route.get("scale", 7) or 7)
    out = []
    for kn, idx in enumerate(flugkorrektur.ketten(objs)):
        R = [tuple(map(float, objs[i]["pos"])) for i in idx]
        if len(R) < 2:
            continue
        r1 = R[0]
        nach = (R[1][0] - r1[0], R[1][2] - r1[2])
        best = None
        for rp in route.get("ramps") or []:
            if not (rp.get("fly") or rp.get("type") == "FLY"):
                continue
            q = (rp["p"][0] / sc, (rp["p"][1] - LIFT) / sc, rp["p"][2] / sc)
            d = (r1[0] - q[0], r1[2] - q[2])
            L = math.hypot(*d)
            if L < KI_RING_RAMPE and (best is None or L < best[0]):
                best = (L, q, math.radians(rp.get("heading", 0.0)))
        info = "Kette %d (%d Ringe)" % (kn, len(R))
        if KI_RINGKETTEN_FREI.get(os.path.basename(os.path.normpath(SRC)), {}).get(kn) != len(R):
            out.append((2, [], "Ringkette:%s nicht freigegeben" % info))
            continue
        if best is None:
            out.append((2, [], "Ringkette:%s ohne Flugrampe" % info))
            continue
        _L, q, h = best
        f = (math.sin(h), math.cos(h))
        if f[0] * (r1[0] - q[0]) + f[1] * (r1[2] - q[2]) < 0:      # heading points away from the rings: use ramp -> ring 1
            d = (r1[0] - q[0], r1[2] - q[2]); n_ = math.hypot(*d) or 1.0
            f = (d[0] / n_, d[1] / n_)
        anlauf = (q[0] - f[0] * KI_RING_ANLAUF, q[1], q[2] - f[1] * KI_RING_ANLAUF)
        e = (R[-1][0] - R[-2][0], R[-1][2] - R[-2][2]); n_ = math.hypot(*e) or 1.0
        lx, lz = R[-1][0] + e[0] / n_ * KI_RING_LANDUNG, R[-1][2] + e[1] / n_ * KI_RING_LANDUNG
        ly = floor_top(lx, lz, R[-1][1] - 150.0, R[-1][1] + 5.0) if FLOOR_FINAL else None
        if ly is None:
            k = min(range(len(corr.p)), key=lambda i: (corr.p[i][0] - lx) ** 2 + (corr.p[i][2] - lz) ** 2)
            ly = corr.p[k][1]
            info += ", Landung auf Kurshöhe"
        out.append((2, [anlauf, q] + R + [(lx, ly, lz)], "Ringkette:" + info))
    return out


def _ki_abzweige(pts, ws, corr, n_main):
    """AI line blob with branches (KI_ABZWEIGE) or None when the variable is not set"""
    if not os.environ.get("KI_ABZWEIGE"):
        return None
    n = len(pts)
    P = [tuple(map(float, q)) for q in pts]
    segs, dist = [], 0.0
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        ln = math.dist(a, b)
        segs.append({"p0": i, "p1": (i + 1) % n, "flags": 0x80, "width": ws[i], "f1": 0.0, "param": 10.0 * i,
                     "length": ln, "dist": dist, "id": i, "tail": bytes([100, 100, 0x3F, 0])})
        dist += ln
    total = dist

    def naechster(q):
        k = min(range(n_main), key=lambda i: math.dist(P[i], q))
        return k, math.dist(P[k], q)
    tempo = {}
    # 15.12. (WISSEN 10.49, user OK for the night AI test): target speeds stay off, only rail branches
    nur_schiene = True
    # tight bends
    for i in range(n_main if not nur_schiene else 0):
        a, m, b = P[(i - 2) % n_main], P[i], P[(i + 2) % n_main]
        t1, t2 = (m[0] - a[0], m[2] - a[2]), (b[0] - m[0], b[2] - m[2])
        if math.hypot(*t1) > 1e-6 and math.hypot(*t2) > 1e-6:
            w = math.degrees(abs(math.atan2(t1[0] * t2[1] - t1[1] * t2[0], t1[0] * t2[0] + t1[1] * t2[1])))
            if w > KI_KURVE_ENG:
                tempo[i] = KI_TEMPO_KURVE
    # ramps (editor ramps, source units)
    sc = (CUR_ROUTE or {}).get("scale", 7) or 7
    for rp in ((CUR_ROUTE or {}).get("ramps") or []) if not nur_schiene else []:
        q = (rp["p"][0] / sc, (rp["p"][1] - LIFT) / sc, rp["p"][2] / sc)
        k, d = naechster(q)
        if d < KI_ABZ_NAH:
            for j in (k - 2, k - 1):
                tempo[j % n_main] = KI_TEMPO_VOR
    lines, bericht = 1, []
    for typ, roh, name in _ki_quellen(corr):
        if nur_schiene and name not in ("Schiene", "Ringkette") and not name.startswith("Ringkette:"):   # rails + ring chains, no shortcuts / forks (Mystic 4-3: fly riders stuck 11x without chains)
            bericht.append("%s: übersprungen (nur Schienen und Ringketten)" % name)
            continue
        if not roh:
            bericht.append("%s: übersprungen" % name)
            continue
        ka, da = naechster(roh[0])
        kb, db = naechster(roh[-1])
        if (kb - ka) % n_main > n_main // 2:          # runs against the course: turn round
            roh = roh[::-1]
            ka, da, kb, db = kb, db, ka, da
        if da > KI_ABZ_NAH or db > KI_ABZ_NAH or (kb - ka) % n_main < 2:
            bericht.append("%s: übersprungen (Abstand %.0f/%.0f, Länge %d)" % (name, da, db, (kb - ka) % n_main))
            continue
        a_i, b_i = (ka - 1) % n_main, (kb + 1) % n_main
        if name.startswith("Ringkette:") and b_i < a_i and len(roh) > 3:   # landing past the lap start: end at the last ring
            roh = roh[:-1]
            kb, db = naechster(roh[-1])
            b_i = (kb + 1) % n_main
        if nur_schiene and b_i < a_i:                     # branch across the lap start (Moonlit 16.12.: 122->4)
            bericht.append("%s: übersprungen (über den Rundenstart %d->%d)" % (name, a_i, b_i))
            continue
        if nur_schiene and 0 in (a_i, b_i):               # no branch may start / end at point 0 (Analyse-Karte 15.12.)
            bericht.append("%s: übersprungen (Abzweig an Punkt 0)" % name)
            continue
        if name.startswith("Ringkette:"):            # repair 16.12.: every ring stays a point (the AI flies through each centre)
            mid = list(roh)
        else:
            # resample the branch
            mid = [roh[0]]
            for q in roh[1:]:
                if math.dist(mid[-1], q) >= KI_ABZ_SCHRITT:
                    mid.append(q)
            if math.dist(mid[-1], roh[-1]) > 1.0:
                mid.append(roh[-1])
        kette = [P[a_i]] + mid + [P[b_i]]
        if name.startswith("Ringkette:"):            # safety check: every game ring on the AI chain
            # rings of THIS chain as the game gets them (route objects after flugkorrektur = layout positions);
            # neighbouring chains / lone rings are not counted (Mystic 16.12.: the next chain 23/32 away)
            ringe = [tuple(map(float, o["pos"])) for o in (CUR_ROUTE or {}).get("objects", []) if o.get("type") == DASHRING
                     and min(math.dist(o["pos"], q) for q in mid[2:-1] or mid) < 1.0]
            def _abst(r):
                best = 1e9
                for u, v in zip(kette, kette[1:]):
                    ab = [v[j] - u[j] for j in range(3)]; ll = sum(x * x for x in ab) or 1e-9
                    t = max(0.0, min(1.0, sum((r[j] - u[j]) * ab[j] for j in range(3)) / ll))
                    best = min(best, math.dist(r, [u[j] + ab[j] * t for j in range(3)]))
                return best
            weit = max((_abst(r) for r in ringe), default=0.0)
            if weit > KI_RING_MAX:
                bericht.append("%s: übersprungen (Spielring %.0f von der KI-Kette)" % (name, weit))
                continue
        if any(_wall_between(kette[k], kette[k + 1]) for k in (0, len(kette) - 2)):
            bericht.append("%s: übersprungen (Wand zwischen Linie und Abzweig)" % name)
            continue
        idx = [a_i] + list(range(len(P), len(P) + len(mid))) + [b_i]
        P += [tuple(q) for q in mid]
        pa, pb = 10.0 * a_i, 10.0 * b_i
        if pb <= pa:
            pb += 10.0 * n
        m = len(kette) - 1
        d = segs[a_i]["dist"]
        for k in range(m):
            ln = math.dist(P[idx[k]], P[idx[k + 1]])
            segs.append({"p0": idx[k], "p1": idx[k + 1], "flags": (typ << 16) | 0x80,
                         "width": KI_ABZ_BREITE.get(typ, 15.0),
                         "f1": KI_TEMPO_SCHIENE if typ == 1 and 0 < k < m - 1 and not nur_schiene else 0.0,
                         "param": pa + (pb - pa) * k / m, "length": ln, "dist": d, "id": (lines << 16) | k,
                         "tail": bytes([KI_ABZ_PRIO, KI_ABZ_GEWICHT, 0x3F, 0])})
            d += ln
        segs[a_i]["tail"] = bytes([100, KI_HAUPT_GEWICHT, 0x3F, 0])
        for j in (a_i - 1, a_i) if not nur_schiene else ():
            tempo[j % n_main] = KI_TEMPO_VOR
        bericht.append("%s: Abzweig %d->%d, %d Punkte, Typ %d" % (name, a_i, b_i, len(mid), typ))
        lines += 1
    for i, v in tempo.items():
        segs[i]["f1"] = v
    for z in bericht:
        print("KI-Abzweig:", z)
    print("KI-Abzweige: %d Teillinien, Zieltempo auf %d Abschnitten" % (lines - 1, len(tempo)))
    # the game looks for the successors of an AI point backwards through the list and stops at the first
    # section with a smaller start point (NextAILineSerarch, WISSEN 10.49): sort by p0 like the 16 originals
    segs.sort(key=lambda s: s["p0"])
    return cpath.build(P, segs, lines, 10.0 * (n - 1), total)


def build_course(corr, loop=False):
    # 09.12.: lifting the course line onto the floor did not change the respawn height (that is the gate's,
    # see build_layout) and pulled the line up onto floors above it (City in the Sky, Oasis Ruins stopped
    # finishing in CPU test 4) - off; _ueber_boden stays for the section-track run-up only
    P = list(corr.p)
    if False and loop and FLOOR_FINAL:
        # also between the points (the respawn spot lies anywhere on a segment; Bianco: 45 behind the line)
        for _ in range(2):
            for i in range(len(P)):
                a_, b_ = P[i], P[(i + 1) % len(P)]
                d = 0.0
                for k in range(1, 8):
                    t = k / 8
                    yr = a_[1] + (b_[1] - a_[1]) * t
                    h = floor_top(a_[0] + (b_[0] - a_[0]) * t, a_[2] + (b_[2] - a_[2]) * t, yr - 1.0, yr + 12.0)
                    if h is not None:
                        d = max(d, h + 0.5 - yr)
                if d > 0:
                    P[i] = (a_[0], a_[1] + d, a_[2])
                    j = (i + 1) % len(P)
                    P[j] = (P[j][0], P[j][1] + d, P[j][2])
    gehoben = sum(1 for q, o in zip(P, corr.p) if q[1] > o[1] + 1e-6)
    widths = [max(corr.wl[i], corr.wr[i]) for i in range(len(P))]
    if loop:                                      # closed lap course: last point connects to the start
        # the board and the lap count need the riders to move from the LAST segment onto segment 0. A last
        # point beside or ahead of the start (Bianco Hills: 10 to the side, CPU test 2026-12-09 - Sonic and
        # Knuckles never got their board and walked for 6 minutes) makes the closing segment run across the
        # road: drop such points so the closing segment comes from behind the line.
        d0 = norm((P[1][0] - P[0][0], 0.0, P[1][2] - P[0][2]))
        weg = 0
        while len(P) > 4 and (P[-1][0] - P[0][0]) * d0[0] + (P[-1][2] - P[0][2]) * d0[2] > -5.0:
            P.pop()
            widths.pop()
            weg += 1
        if weg:
            print("Kurslinie: %d Punkt(e) neben/vor dem Start am Rundenende weggelassen" % weg)
        if gehoben:
            print("Kurslinie über den Boden gehoben: %d Punkte" % gehoben)
        ai = build_ai_line(corr, len(P), widths)
        ai_blob = (_ki_abzweige(ai[0], ai[1], corr, len(P)) or cpath.write_loop(ai[0], ai[1])) if ai else None
        return cpath.write_loop(P, widths), corr.cum[len(P) - 1] + math.dist(P[-1], P[0]), ai_blob
    e, pre = P[-1], _ueber_boden(corr.pre, P[0])
    gehoben += pre[1] > corr.pre[1] + 1e-6
    if gehoben:
        print("Kurslinie über den Boden gehoben: %d Punkte" % gehoben)
    # return line: goal -> far below -> below the start grid -> up to the grid -> start line
    n_main = len(P)
    ai = build_ai_line(corr, n_main, widths)
    P += [(e[0], e[1] - SINK, e[2]), (pre[0], pre[1] - SINK, pre[2]), pre]
    widths += [5.0, 5.0, widths[0]]
    ai_blob = None
    if ai:                                        # same return line below the level, AI points on the road
        ai_blob = _ki_abzweige(list(ai[0]) + P[n_main:], list(ai[1]) + widths[n_main:], corr, n_main) \
            or cpath.write_loop(list(ai[0]) + P[n_main:], list(ai[1]) + widths[n_main:])
    return cpath.write_loop(P, widths), corr.cum[-1], ai_blob


# ------------------------------------------------------------------ layout
_LAYOUT_CACHE = {}


def _layout_of_stage(st):
    """-> (layout bytes, entry count) of an original US stage (template source)"""
    if st not in _LAYOUT_CACHE:
        groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(st)))
        b = next(g for g in groups if g["id"] == 0x131)["files"][0]
        _LAYOUT_CACHE[st] = (b, struct.unpack_from(">H", b, 2)[0])
    return _LAYOUT_CACHE[st]


ITEMBOX, ITEMBOX_ZUFALL = 0x7DA, 11
DASHRING, DASHRING_SPERRE = 0x848, 25


def _object_entry(o, base, n):
    """Extra layout object {'type', 'pos' (Riders units), 'yaw'/'pitch'/'roll' (degrees),
    optional 'par' (3 floats at +0x24), 'src' (stage whose layout gives the template)}:
    a copy of the first original entry of that type, letter 'A' (visible with the single
    object portal box), new position / rotation."""
    t = o["type"]
    b, nb = (base, n) if not o.get("src") else _layout_of_stage(o["src"])
    idx = [i for i in range(nb) if struct.unpack_from(">H", b, 8 + 48 * i)[0] == t]
    if not idx:
        b, nb = _layout_of_stage(9)
        idx = [i for i in range(nb) if struct.unpack_from(">H", b, 8 + 48 * i)[0] == t]
    i = idx[min(len(idx) - 1, o.get("template", 0))]
    e = bytearray(b[8 + 48 * i:8 + 48 * i + 48])
    tv = struct.unpack_from(">H", b, 8 + 48 * nb + 2 * i)[0]
    e[3] = ord("A")
    struct.pack_into(">3f", e, 0x0C, *[float(v) for v in o["pos"]])
    struct.pack_into(">3f", e, 0x18, float(o.get("pitch", 0.0)), float(o.get("yaw", 0.0)), float(o.get("roll", 0.0)))
    if "par" in o:
        struct.pack_into(">3f", e, 0x24, *[float(v) for v in o["par"]])
    if "variant" in o:                                 # e.g. type sign 0x802: 0 Speed, 1 Power, 2 Fly (24.12.)
        struct.pack_into(">I", e, 8, int(o["variant"]))
    elif t == ITEMBOX:                                 # 15.12.: the first box of the base stage is the template, its
        struct.pack_into(">I", e, 8, ITEMBOX_ZUFALL)   # +8 too (stage 7: 12 Ring100, 8: 13 AirMax, 3: 2, 6: 0) ->
                                                       # imported tracks got golden boxes everywhere; random box
    if t == DASHRING:                                  # 16.12. (user approval): dash ring +8 = steering lock after the
        struct.pack_into(">I", e, 8, DASHRING_SPERRE)  # ring (template Metal City 55 = no steering in Windfall/Sunset,
                                                       # Green Cave 25 = Dino, steerable) -> all our tracks 25
    if t in POWER_SHIFT:                               # copied power group: slot behind the base's groups
        struct.pack_into(">I", e, 8, struct.unpack_from(">I", e, 8)[0] + POWER_SHIFT[t])
    return bytes(e), tv


# power objects 0x820-0x825: the layout field +8 ("variant") is the object's SLOT = index over ALL power
# groups of the stage archive in archive order (one shared counter, TE decomp text.s 0x3F4D8 ff.; object
# init 0xBD60 stores it at +0x67). A barrel 0x822 reads the motion of its slot when it breaks (0xD3378);
# a slot without motion (0x824/0x825 group) = null pointer -> GC freeze (GC test 14.12.: 1-4, 3-4, 5-4,
# 6-4). Copied groups go behind the base's groups, so their objects get +number of power groups before.
POWER_TYPES = range(0x820, 0x826)
POWER_SHIFT = {}


def power_shift(groups, objects):
    """-> {type: slot offset} for the barrel groups (0x822/0x823) export() copies from other stages (same
    order and counts as the copy loop there; every copied power group counts for the slots behind it)"""
    have = {g["id"] for g in groups}
    n = sum(1 for g in groups if g["id"] in POWER_TYPES)
    out = {}
    for o in objects:
        t = o.get("type")
        if t not in POWER_TYPES or t in have or t in out:
            continue
        if not o.get("src") and have & set(POWER_TYPES):  # A2: region object, no copy (same rule as export)
            continue
        src_groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(o.get("src", 9))))
        k = sum(1 for g in src_groups if g["id"] == t)
        if k:
            if t in (0x822, 0x823):        # only barrels read the motion of their slot; other power objects
                out[t] = n                 # keep their variant (Sunset Heights 1-3: Night Chase cars 0x824 v3 are
            n += k                         # already written for the slot behind Metal City's 0x825)
    return out


FLOOR_FINAL = []                 # game floor of the current export (Riders units), set by build_collision


def floor_top(x, z, y_lo, y_hi):
    """highest game floor at (x, z) between y_lo and y_hi, or None"""
    best = None
    for a, b, c in FLOOR_FINAL:
        if not (min(a[0], b[0], c[0]) <= x <= max(a[0], b[0], c[0]) and min(a[2], b[2], c[2]) <= z <= max(a[2], b[2], c[2])):
            continue
        dd = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
        if abs(dd) < 1e-9:
            continue
        l1 = ((b[2] - c[2]) * (x - c[0]) + (c[0] - b[0]) * (z - c[2])) / dd
        l2 = ((c[2] - a[2]) * (x - c[0]) + (a[0] - c[0]) * (z - c[2])) / dd
        if min(l1, l2, 1 - l1 - l2) < 0:
            continue
        y = l1 * a[1] + l2 * b[1] + (1 - l1 - l2) * c[1]
        if y_lo <= y <= y_hi and (best is None or y > best):
            best = y
    return best


def _behind(p, heading, f):
    h = math.radians(heading)
    return p[0] - math.sin(h) * f, p[2] - math.cos(h) * f


NEBEL_FELDER = ("nebel_stufe", "licht_stufe", "nebel", "hintergrund")


def nebel_licht(files, route, suffix=""):
    """Fog, background (clear) colour and light per track (user 2026-12-14: "JA, bitte umsetzen"; code analysis
    side-session-notes himmel-nebel-analyse-1412.md). The game reads them from group 0x131 of the stage archive:
    file 1 = light (u32 n + n x 0x58), file 2 = fog (u32 n; head 0x14 {u32 clear RGBA, f32 near, f32 far x3};
    n x 0x1C {f32 start, f32 end, f32 r, g, b (0-1), f32 speed, u8 GX type, 3 pad}). The export keeps the base
    region's files; route keys change them:
      nebel_stufe: n     fog head (clear colour, clip) + fog entry 0 of Riders stage n, on every fog zone of the base
      licht_stufe: n     the light file of stage n as a whole (u32 n + n x 0x58)
      nebel: {"farbe": [r, g, b] 0-1, "beginn": f, "ende": f} or {"aus": true} (start = end = 0 -> GX no fog)
      hintergrund: "RRGGBB"   clear colour
    Nothing set -> files unchanged (bit-identical exports)."""
    if not any(route.get(k) for k in NEBEL_FELDER) or len(files) < 3:
        return files
    files = list(files)

    def spender(stufe):
        d = os.path.join(ROOT, "extracted_us", "files")
        p = os.path.join(d, str(int(stufe)) + suffix)
        groups, _c = paths.load_stage(p if os.path.exists(p) else os.path.join(d, str(int(stufe))))
        return next(g for g in groups if g["id"] == 0x131)["files"]

    fog = bytearray(files[2])
    n = struct.unpack_from(">I", fog, 0)[0]
    if route.get("nebel_stufe"):
        df = spender(route["nebel_stufe"])[2]
        fog[4:0x18] = df[4:0x18]
        for i in range(n):
            fog[0x18 + 0x1C * i:0x34 + 0x1C * i] = df[0x18:0x34]
    nb = route.get("nebel") or {}
    for i in range(n):
        o = 0x18 + 0x1C * i
        if nb.get("aus"):
            struct.pack_into(">2f", fog, o, 0.0, 0.0)
            continue
        if nb.get("beginn") is not None:
            struct.pack_into(">f", fog, o, float(nb["beginn"]))
        if nb.get("ende") is not None:
            struct.pack_into(">f", fog, o + 4, float(nb["ende"]))
        if nb.get("farbe"):
            struct.pack_into(">3f", fog, o + 8, *[min(1.0, max(0.0, float(c))) for c in nb["farbe"][:3]])
    if route.get("hintergrund"):
        fog[4:8] = bytes.fromhex(str(route["hintergrund"]).lstrip("#")[:6]) + b"\xff"
    files[2] = bytes(fog)
    if route.get("licht_stufe"):
        # the whole light file of that stage (its own count: GetSet_Light reads n from the file; 14.12. V4 swap:
        # Gorge keeps Green Cave's 6 lights on Babylon Garden's slot = exactly its old look)
        files[1] = bytes(spender(route["licht_stufe"])[1])
    print("nebel/licht:", ", ".join("%s=%s" % (k, route[k]) for k in NEBEL_FELDER if route.get(k)))
    return files


def build_layout(base_files, start, heading, extra=(), areas=None, letter=None):
    """letter: object portal letter for every entry (Mementos with lap switch: rundenwechsel.BUCHSTABE 'B',
    test 2026-12-13 - with 'A' all objects stay invisible there); None = as before.
    Rider start slots (type 0: each one runs InitPlayer for one rider) and the start
    gate (0x7D0), moved and turned from the original gate to the route start.
    base_files: original 0x131 files (2nd/3rd kept)."""
    b = base_files[0]
    n = struct.unpack_from(">H", b, 2)[0]
    ents = []
    for i in range(n):
        e = bytearray(b[8 + 48 * i:8 + 48 * i + 48])
        typ = struct.unpack_from(">H", e, 0)[0]
        if typ in (0, 0x7D0):
            ents.append((typ, e, struct.unpack_from(">H", b, 8 + 48 * n + 2 * i)[0]))
    gate = next(e for t, e, _ in ents if t == 0x7D0)
    g0 = struct.unpack_from(">3f", gate, 0x0C)
    r0 = struct.unpack_from(">f", gate, 0x1C)[0]
    d = math.radians(heading - r0)
    out_e, tails = bytearray(), bytearray()
    gate_lift = 0.0
    if FLOOR_FINAL:
        # the game puts riders that fall before the first lap back behind the line at the gate's height
        # (Bianco Hills, CPU test 2026-12-09: respawn y = gate y 106.8 while the road behind rises to 109 ->
        # endless fall). Gate up to the highest road of the run-up (+0.5).
        for f in range(0, int(PRE_START) + 1, 3):
            # run-up: from the gate back against the driving direction (heading = atan2(dx, dz))
            gx, gz = _behind(start, heading, f)
            h = floor_top(gx, gz, start[1] - 1.0, start[1] + 12.0)
            if h is not None:
                gate_lift = max(gate_lift, h + 0.5 - start[1])
        if gate_lift > 0:
            print("Starttor auf die Fahrbahn gehoben: %.1f" % gate_lift)
    for typ, e, tv in ents:
        p = struct.unpack_from(">3f", e, 0x0C)
        x, y, z = p[0] - g0[0], p[1] - g0[1], p[2] - g0[2]
        q = (start[0] + x * math.cos(d) + z * math.sin(d), start[1] + y, start[2] - x * math.sin(d) + z * math.cos(d))
        if typ == 0x7D0 and gate_lift > 0:
            q = (q[0], q[1] + gate_lift, q[2])
        if typ == 0 and FLOOR_FINAL:
            # rider slot: never below the floor (CPU test run 2026-12-09, Bianco Hills: the road behind the line
            # rises, riders started 2.4 below it, fell through and respawned there again and again)
            h = floor_top(q[0], q[2], start[1] - 8.0, start[1] + 12.0)
            if h is not None and h + 1.0 > q[1]:
                q = (q[0], h + 1.0, q[2])
        rx, ry, rz = struct.unpack_from(">3f", e, 0x18)
        struct.pack_into(">3f", e, 0x0C, *q)
        struct.pack_into(">3f", e, 0x18, rx, ry + (heading - r0), rz)
        if areas is not None:
            e[3] = areas.object_letter(typ, q)
        elif letter is not None:
            e[3] = letter
        out_e += e
        tails += struct.pack(">H", tv)
    for o in extra:
        e, tv = _object_entry(o, b, n)
        if areas is not None:
            e = bytearray(e)
            e[3] = areas.object_letter(o["type"], struct.unpack_from(">3f", e, 0x0C))
            e = bytes(e)
        elif letter is not None:
            e = bytearray(e); e[3] = letter; e = bytes(e)
        out_e += e
        tails += struct.pack(">H", tv)
    k = len(ents) + len(extra)
    out = bytearray(struct.pack(">HHI", 0x8000, k, 46 * k + 8)) + out_e + tails
    out += bytes(-len(out) % 0x20)
    return [bytes(out)] + base_files[1:]


VIS_MARGIN = 120.0               # portal boxes reach this far beside / around each route segment
VIS_BELOW, VIS_ABOVE = 250.0, 200.0


def portal_all():
    """Map portal file: one box around the whole world with letter 'B', letters 'A'..'C'
    -> the game always draws chunks A, B and C (current letter and both neighbours)."""
    out = bytearray(struct.pack(">BBBBI", 0x80, 1, ord("A"), ord("A") + N_CHUNKS - 1, 0))
    out += struct.pack(">6hBBH3i", -32000, -32000, -32000, 32000, 32000, 32000, ord("B"), 0xFF, 0, 0, 0, 0)
    return bytes(out + bytes(-len(out) % 0x20))


def visibility_boxes(corr):
    """Group 0x12D: portal boxes (u8 0x80, u8 count, first/last letter, u32 0, entries
    s16 min[3], s16 max[3], u8 letter, u8 0xFF (axis aligned), u16 0, s32 rot[3]).
    GetPortal takes the first box containing the camera/player; the map chunks of group 0xA7
    carry the letters 'A' + chunk index and only the current letter and its neighbours
    (letter +-1, wrapping between first and last) are drawn. Objects use the same letters.
    One box per route segment with the letter of the chunk that segment's geometry went to."""
    if corr is None:                                   # one box 'A' around everything (objects always visible)
        out = bytearray(struct.pack(">BBBBI", 0x80, 1, ord("A"), ord("A"), 0))
        out += struct.pack(">6hBBH3i", -32000, -32000, -32000, 32000, 32000, 32000, ord("A"), 0xFF, 0, 0, 0, 0)
        return bytes(out + bytes(-len(out) % 0x20))
    nseg = len(corr.p) - 1
    boxes = []
    for seg in range(nseg):
        a, b = corr.p[seg], corr.p[seg + 1]
        w = max(corr.wl[seg], corr.wr[seg]) + VIS_MARGIN
        lo = [min(a[0], b[0]) - w, min(a[1], b[1]) - VIS_BELOW, min(a[2], b[2]) - w]
        hi = [max(a[0], b[0]) + w, max(a[1], b[1]) + VIS_ABOVE, max(a[2], b[2]) + w]
        if seg == 0:                                   # start grid behind the first point
            for i in (0, 2):
                lo[i] = min(lo[i], corr.pre[i] - w)
                hi[i] = max(hi[i], corr.pre[i] + w)
        ci = min(N_CHUNKS - 1, seg * N_CHUNKS // max(1, nseg))
        boxes.append((lo, hi, ord("A") + ci))
    clamp = lambda v: max(-32760, min(32760, int(round(v))))
    out = bytearray(struct.pack(">BBBBI", 0x80, len(boxes), ord("A"), ord("A") + N_CHUNKS - 1, 0))
    for lo, hi, letter in boxes:
        out += struct.pack(">6hBBH3i", *[clamp(v) for v in lo], *[clamp(v) for v in hi], letter, 0xFF, 0, 0, 0, 0)
    return bytes(out + bytes(-len(out) % 0x20))


SKY_RADIUS = 2700.0              # inner radius of the stage sky dome (group 0x82, about +-2770)


def fit_sky(blob, corr, margin=1200.0):
    """Sky dome (group 0x82): stays at a fixed place around the origin. A track that leaves it
    looks at the dome from outside and everything behind it disappears. Move the dome's root node
    to the middle of the course and scale its geometry node so the whole course is inside."""
    import numpy as np
    P = np.array(corr.cp)
    cx, cz = (P[:, 0].min() + P[:, 0].max()) / 2, (P[:, 2].min() + P[:, 2].max()) / 2
    need = float(np.hypot(P[:, 0] - cx, P[:, 2] - cz).max()) + margin
    k = 1.0       # scaling makes the dome disappear (beyond the camera's far plane): move it only
    b = bytearray(blob)
    o = 0
    while o + 8 <= len(b) and b[o:o + 4] != b"NGOB":
        o += 8 + struct.unpack_from("<I", b, o + 4)[0]
    D0 = 0x20
    objoff = struct.unpack_from(">I", b, o + 8)[0] + D0
    h = struct.unpack_from(">4f15i", b, objoff)
    nNode, pNode = h[10], h[12] + D0
    for i in range(nNode):
        n = pNode + 0x80 * i
        par = struct.unpack_from(">h", b, n + 4)[0]
        if par == -1:                                  # root: move to the course centre
            x, y, z = struct.unpack_from(">3f", b, n + 0x0C)
            struct.pack_into(">3f", b, n + 0x0C, cx, y, cz)
        else:                                          # geometry: scale (position, scale, clip sphere)
            pos = struct.unpack_from(">3f", b, n + 0x0C)
            struct.pack_into(">3f", b, n + 0x0C, *[v * k for v in pos])
            sph = struct.unpack_from(">4f", b, n + 0x60)
            struct.pack_into(">4f", b, n + 0x60, sph[0] * k, sph[1] * k, sph[2] * k, sph[3] * k)
    # the game ignores the node scale for the sky: scale the vertex positions themselves
    for i in range(h[6]):
        _t, vp = struct.unpack_from(">II", b, h[7] + D0 + 8 * i)
        fmt, cnt, ptr = struct.unpack_from(">HHI", b, vp + D0)
        if fmt == 1:
            for j in range(cnt):
                q = ptr + D0 + 12 * j
                struct.pack_into(">3f", b, q, *[v * k for v in struct.unpack_from(">3f", b, q)])
    ox, oy, oz, orr = h[:4]
    struct.pack_into(">4f", b, objoff, cx + ox * k, oy * k, cz + oz * k, orr * k)
    print(f"sky dome: centre ({cx:.0f}, {cz:.0f}), scaled x{k:.2f}")
    return bytes(b)


def allow_tex_anim(model, tex_archive, scroll):
    """Texture-animated materials have bit 0x40000000 CLEARED in the first word of their texmap
    block (Splash Canyon: 0x000C0101 on the moving waterfalls, 0x400C0101 on every static texture);
    with the bit set the game ignored our NGMA (user test 2026-12-02: "nicht animiert")."""
    from import_riders import texture_archive
    names = [n for n, _i in texture_archive(tex_archive)]
    b = bytearray(model)
    ngob = b.find(b"NGOB")
    objoff = struct.unpack_from(">I", b, ngob + 8)[0]
    D = 0x20
    nMat, pMat = struct.unpack_from(">ii", b, D + objoff + 16)
    for k in range(nMat):
        bits, _ff, pd = struct.unpack_from(">HHI", b, D + pMat + 8 * k)
        if not bits & 2:
            continue
        tm = D + pd + 0x5C
        w0, ti = struct.unpack_from(">II", b, tm)
        if ti < len(names) and names[ti] in scroll:
            struct.pack_into(">I", b, tm, w0 & ~0x40000000)
    return bytes(b)


def uv_scroll_anim(model, tex_archive, scroll):
    """route "uv_scroll" {texture name: [du, dv] per 300 frames} -> NGMA for this chunk (or None)"""
    import gno_read
    from import_riders import texture_archive
    names = [n for n, _i in texture_archive(tex_archive)]
    entries = []
    for k, m in enumerate(gno_read.read_gno(model)["materials"]):
        if not m.get("texmap"):
            continue
        ti = struct.unpack_from(">I", m["texmap"], 4)[0]
        nm = names[ti] if ti < len(names) else None
        if nm in scroll:
            du, dv = scroll[nm]
            if du:
                entries.append((k, 0, du))
            if dv:
                entries.append((k, 1, dv))
    return gno.write_uv_scroll(entries) if entries else None


def evening_sky(tex):
    """Sky texture archive (group 0x82, one CMPR panorama without mips): evening colours.
    Sky: deep violet at the top to orange at the horizon; clouds warm pink/orange."""
    import numpy as np
    import gcenc
    b = bytearray(tex)
    o = b.find(b"GVRT")
    _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", b, o + 8)
    if fmt != 0x0E:
        return tex
    size = w * h // 2
    img = np.asarray(gctex.decode(fmt, w, h, bytes(b[o + 16:o + 16 + size])).convert("RGBA")).astype(np.float32)
    rgb = img[..., :3] / 255.0
    cloud = np.clip((rgb.min(-1) - 0.45) / 0.45, 0, 1)[..., None]        # white = cloud, blue = sky
    lum = rgb.mean(-1, keepdims=True)
    t = (np.arange(h, dtype=np.float32) / (h - 1))[:, None, None] ** 1.6   # 0 top .. 1 horizon
    top, hor = np.array([0.22, 0.16, 0.42]), np.array([1.0, 0.55, 0.22])
    sky = top * (1 - t) + hor * t
    cl = np.array([1.0, 0.70, 0.55]) * (0.55 + 0.6 * lum) * (1 - 0.35 * (1 - t)) + hor * 0.15
    out = np.clip(sky * (1 - cloud) + cl * cloud, 0, 1)
    img[..., :3] = out * 255
    b[o + 16:o + 16 + size] = gcenc.encode_cmpr(img.astype(np.uint8))
    print("sky: evening colours")
    return bytes(b)


def night_sky(tex):
    """Sky texture archive (group 0x82, CMPR panorama): night sky.
    Deep navy at the top to dark blue at the horizon, clouds dim blue-grey, stars in the clear
    sky and a moon with a soft halo."""
    import numpy as np
    import gcenc
    b = bytearray(tex)
    o = b.find(b"GVRT")
    _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", b, o + 8)
    if fmt != 0x0E:
        return tex
    size = w * h // 2
    img = np.asarray(gctex.decode(fmt, w, h, bytes(b[o + 16:o + 16 + size])).convert("RGBA")).astype(np.float32)
    rgb = img[..., :3] / 255.0
    cloud = np.clip((rgb.min(-1) - 0.45) / 0.45, 0, 1)[..., None]
    lum = rgb.mean(-1, keepdims=True)
    t = (np.arange(h, dtype=np.float32) / (h - 1))[:, None, None] ** 1.4
    top, hor = np.array([0.02, 0.03, 0.10]), np.array([0.10, 0.16, 0.34])
    sky = top * (1 - t) + hor * t
    rng = np.random.default_rng(7)
    stars = (rng.random((h, w)) > 0.9965).astype(np.float32)[..., None] * (1 - t) * rng.uniform(0.5, 1.0, (h, w, 1))
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    mx, my, mr = w * 0.30, h * 0.30, max(3.0, h * 0.045)
    dist = np.hypot(xx - mx, yy - my)[..., None]
    moon = np.clip(1.5 - dist / mr, 0, 1)
    halo = np.exp(-(dist / (mr * 4)) ** 2) * 0.35
    cl = np.array([0.30, 0.36, 0.50]) * (0.35 + 0.5 * lum) + halo * 0.6
    out = sky * (1 - cloud) + cl * cloud + stars * (1 - cloud) + halo * np.array([0.6, 0.7, 0.9])
    out = np.where(moon > 0, out * (1 - moon) + np.array([0.95, 0.96, 0.88]) * moon, out)
    img[..., :3] = np.clip(out, 0, 1) * 255
    b[o + 16:o + 16 + size] = gcenc.encode_cmpr(img.astype(np.uint8))
    print("sky: night")
    return bytes(b)


def storm_sky(tex):
    """Sky texture archive (group 0x82, CMPR panorama): thunderstorm sky (
    Babylon Garden's own sky is a blue day sky). Dark slate-violet, heavy clouds from the
    brightness of the original, a few pale lightning glows."""
    import numpy as np
    import gcenc
    b = bytearray(tex)
    o = b.find(b"GVRT")
    _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", b, o + 8)
    if fmt != 0x0E:
        return tex
    size = w * h // 2
    img = np.asarray(gctex.decode(fmt, w, h, bytes(b[o + 16:o + 16 + size])).convert("RGBA")).astype(np.float32)
    rgb = img[..., :3] / 255.0
    lum = rgb.mean(-1, keepdims=True)
    t = (np.arange(h, dtype=np.float32) / (h - 1))[:, None, None]
    top, hor = np.array([0.10, 0.10, 0.16]), np.array([0.26, 0.24, 0.34])
    base = top * (1 - t) + hor * t
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    swirl = 0.5 + 0.25 * np.sin(xx / w * 2 * np.pi * 5 + yy / h * 7) + 0.25 * np.sin(xx / w * 2 * np.pi * 9 - yy / h * 11)
    cloud = np.clip(lum * 0.9 + swirl[..., None] * 0.35, 0, 1)
    out = base * (0.6 + 0.6 * cloud)
    rng = np.random.default_rng(11)
    for _ in range(4):                                   # lightning glow inside the clouds
        cx, cy = rng.uniform(0, w), rng.uniform(h * 0.15, h * 0.6)
        r = max(4.0, h * rng.uniform(0.06, 0.12))
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))[..., None]
        out = out + g * np.array([0.55, 0.45, 0.75]) * 0.7
    img[..., :3] = np.clip(out, 0, 1) * 255
    b[o + 16:o + 16 + size] = gcenc.encode_cmpr(img.astype(np.uint8))
    print("sky: storm")
    return bytes(b)


def data_sky(tex):
    """Sky texture archive (group 0x82, CMPR panorama): cyberspace sky.
    Near-black blue at the top, deep teal at the horizon, a cyan perspective grid near the horizon,
    falling green / cyan data streaks and a few glowing nodes."""
    import numpy as np
    import gcenc
    b = bytearray(tex)
    o = b.find(b"GVRT")
    _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", b, o + 8)
    if fmt != 0x0E:
        return tex
    size = w * h // 2
    img = np.asarray(gctex.decode(fmt, w, h, bytes(b[o + 16:o + 16 + size])).convert("RGBA")).astype(np.float32)
    t = (np.arange(h, dtype=np.float32) / (h - 1))[:, None, None]
    top, hor = np.array([0.01, 0.02, 0.06]), np.array([0.02, 0.20, 0.28])
    out = top * (1 - t ** 1.3) + hor * t ** 1.3
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # grid in the lower part (lines denser towards the horizon)
    low = np.clip((yy / h - 0.55) / 0.45, 0, 1)
    gx = np.abs(((xx / w * 48) % 1.0) - 0.5) < 0.04
    gy = np.abs((((1 - low) ** 0.5 * 14) % 1.0) - 0.5) < 0.06
    grid = ((gx | gy) & (low > 0)).astype(np.float32)[..., None] * low[..., None] ** 0.8
    out = out + grid * np.array([0.10, 0.75, 0.85]) * 0.55
    rng = np.random.default_rng(23)
    for _ in range(70):                                  # falling data streaks
        cx = int(rng.uniform(0, w))
        y0 = rng.uniform(0, h * 0.5)
        ln = rng.uniform(h * 0.05, h * 0.25)
        m = (np.abs(xx - cx) < 0.8) & (yy > y0) & (yy < y0 + ln)
        fade = np.clip((yy - y0) / ln, 0, 1)
        col = np.array([0.15, 0.95, 0.55]) if rng.random() < 0.5 else np.array([0.20, 0.80, 1.0])
        out = out + (m * fade)[..., None] * col * 0.8
    for _ in range(14):                                  # glowing nodes
        cx, cy = rng.uniform(0, w), rng.uniform(h * 0.1, h * 0.55)
        r = max(1.5, h * rng.uniform(0.01, 0.025))
        g = np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))[..., None]
        out = out + g * np.array([0.3, 0.9, 1.0])
    img[..., :3] = np.clip(out, 0, 1) * 255
    b[o + 16:o + 16 + size] = gcenc.encode_cmpr(img.astype(np.uint8))
    print("sky: data")
    return bytes(b)


def rail_paths(rails):
    """Group 0xCA (gpsPath[2]) = grind rails (verified live in a Splash Canyon mission: the
    rider follows these paths while grinding). Path tail: u16 0, u16 grind speed, rest 0."""
    out = []
    for r in rails:
        p = paths.make_path([list(map(float, q)) for q in r["pts"]], 6.5)
        p["tail"] = struct.pack(">HH", 0, int(r.get("speed", 240))) + bytes(14)
        out.append(p)
    return paths.write_paths(out)


def empty_paths():
    """Path group with one harmless dummy path far below the level: code (e.g. the
    AI) reads path 0 without checking the count, an empty group gives null pointers."""
    y = -SINK * 2
    pts = [[0.0, y, 0.0], [0.0, y, 10.0], [0.0, y, 20.0], [0.0, y, 30.0]]
    return paths.write_paths([paths.make_path(pts, 10.0)])


# ------------------------------------------------------------------ model
N_CHUNKS = 3                     # compact spatial chunks (see build_model); unused 0xA7 slots get a tiny model
MAX_TEX = 128                    # larger textures lose their top mip levels
COLOR_GAIN = 1.9                 # Heroes prelit colours are stored darkened


def load_level_full():
    meta, d = level_daten()
    nv, nt = meta["vertices"], meta["triangles"]
    pos = struct.unpack_from("<%df" % (nv * 3), d, 0)
    col = d[nv * 12:nv * 16]
    uv = struct.unpack_from("<%df" % (nv * 2), d, nv * 16)
    mat = struct.unpack_from("<%dH" % nt, d, nv * 24 + 2 * nt)
    return meta, pos, col, uv, mat


# textures drawn additively (GX blend SRCALPHA / ONE, read from Metal City's material blocks 2026-12-02):
# the rail glow markers (start blue, end red)
ADDITIVE_TEXTURES = ("st01_rail00", "st01_rail01")


def build_textures(meta, limit=None, usage=None):
    """-> (archive bytes, {material index: (global texture index, kind)})"""
    from PIL import Image
    import gcenc
    txd = os.path.join(ROOT, "work", "heroes", "textures_s01.txd")
    raw = {t["name"]: t for t in gctex.read_txd_raw(txd)} if "seaside" in os.path.basename(os.path.normpath(SRC)) else {}
    entries, tex_of = [], {}
    for mi, m in enumerate(meta["materials"]):
        t = raw.get(m["texture"])
        png = os.path.join(SRC, "tex", m["texture"] + ".png")
        eigen = _rampen_bild(m["texture"]) if not os.path.exists(png) else None   # ramp wedges (level_daten)
        if (t is None or t["fmt"] not in (0x0E, 0x05, 0x04, 0x06)) and m["texture"] and (os.path.exists(png) or eigen):
            # any other track (Baukasten, library levels): encode the PNG as CMPR with mip maps
            img = eigen or Image.open(png).convert("RGBA")
            # route.json "max_tex": n -> up to n x n pixels per texture (library tracks with atlas textures)
            mt = (CUR_ROUTE or {}).get("max_tex")
            nur = (CUR_ROUTE or {}).get("max_tex_nur")     # e.g. "^k_kulisse": only the backdrop atlases get it
            if mt and nur and not re.search(nur, m["texture"]):
                mt = (CUR_ROUTE or {}).get("max_tex_rest")   # the other textures (None = MAX_TEX)
            w, h, mips, data = (gcenc.encode_cmpr_mips(img, MAX_TEX, int(mt) ** 2) if mt
                                else gcenc.encode_cmpr_mips(img, MAX_TEX))
            kind = "punch" if img.getchannel("A").getextrema()[0] < 128 else "opaque"
            if m["texture"] in ADDITIVE_TEXTURES:          # glow on black: added like in the original game
                kind = "add"
            # route "additiv_textur": regex - textures the source game draws additively (14.12., Mushroom Bridge:
            # MKDD's morning mist "asamoya" was four opaque grey walls; added it is only the light cloud)
            elif (CUR_ROUTE or {}).get("additiv_textur") and re.search(CUR_ROUTE["additiv_textur"], m["texture"]):
                kind = "add"
            tex_of[mi] = (len(entries), kind)
            entries.append((m["texture"][:31], gno.gvr(0x0E, w, h, data, mips)))
            continue
        if t is None or t["fmt"] not in (0x0E, 0x05, 0x04, 0x06):
            continue
        fmt, w, h, mips, data = t["fmt"], t["w"], t["h"], t["mips"], t["data"]
        while max(w, h) > MAX_TEX and mips > 1:
            data = data[gctex.level_size(fmt, w, h):]
            w, h, mips = max(1, w // 2), max(1, h // 2), mips - 1
        kind = "opaque"
        png = os.path.join(SRC, "tex", m["texture"] + ".png")
        if os.path.exists(png):
            a = Image.open(png).convert("RGBA").getchannel("A")
            if a.getextrema()[0] < 128:
                kind = "punch"
        tex_of[mi] = (len(entries), kind)
        entries.append((m["texture"][:31], gno.gvr(fmt, w, h, data, mips)))
    if limit and len(entries) > limit:
        entries, tex_of = _limit_textures(meta, entries, tex_of, limit, usage or {})
    return gno.write_texture_archive(entries), tex_of


def _limit_textures(meta, entries, tex_of, limit, usage):
    """The stage slot only has room for as many textures as the original stage had (Metal City:
    70); textures beyond are not drawn at all. Keep the most used ones, give every other material
    the kept texture closest in average colour (same kind)."""
    from PIL import Image
    use = [0] * len(entries)
    for mi, (ti, _k) in tex_of.items():
        use[ti] += usage.get(mi, 0)
    colour, kind_of = {}, {}
    for mi, (ti, k) in tex_of.items():
        kind_of[ti] = k
        if ti not in colour:
            png = os.path.join(SRC, "tex", meta["materials"][mi]["texture"] + ".png")
            colour[ti] = (Image.open(png).convert("RGB").resize((1, 1), Image.BOX).getpixel((0, 0))
                          if os.path.exists(png) else (128, 128, 128))
    order = sorted(range(len(entries)), key=lambda i: -use[i])
    keep = sorted(order[:limit])
    new_index = {old: n for n, old in enumerate(keep)}
    for old in order[limit:]:
        same = [k for k in keep if kind_of.get(k) == kind_of.get(old)] or keep
        best = min(same, key=lambda k: sum((a - b) ** 2 for a, b in zip(colour[k], colour[old])))
        new_index[old] = new_index[best]
    dropped = [entries[i][0] for i in order[limit:]]
    print(f"textures: {len(entries)} -> {limit} (slot limit), replaced: {', '.join(dropped)}")
    return [entries[i] for i in keep], {mi: (new_index[ti], k) for mi, (ti, k) in tex_of.items()}


KEEP_DIST = 900.0                # geometry further than this from the route is left out (Riders units)


SUB_MIN = 40.0          # triangles near the course are split until their edges are this short
SUB_REL = 0.5           # ... or shorter than this fraction of their distance to the course
# savings steps (Weltenteile, BOOST Paket 1): scenery distance kept per step, coarser splitting for step 3
SPAR_KEEP = {0: 900.0, 1: 600.0, 2: 600.0, 3: 600.0}
SPAR_SUB = (80.0, 1.0)          # step 3 - still to be checked on the GameCube (vanishing big triangles);
                                # Sunset: worst view 47k -> 20k (60/0.7: 33k, 120/1.5: 15k), measured 2026-12-04
SPAR_SUB_BAND = (50.0, 40.0)    # step 3 keeps edges <= 40 within 50 of the course (user 2026-12-05, SEGA City
                                # Escape: smeared stripes in the floor = big triangles at the camera)
SPAR_AUTO_MAX = 3               # automatic up to step 3 (GameCube test 2026-12-04: Sunset with step 3 looked fine)
SPAR_RV_GOOD = 350.0            # steps 1-2 cost little: use them while the view range is shorter than this
SPAR_CLUSTER, SPAR_CLUSTER_FROM = 6.0, 150.0     # step 2: vertex grid (Riders units) beyond this distance
SPAR_STUFE = 0
CUR_ROUTE = {}


WEGE_SCHRITT = 10.0     # befahrbare_wege: point spacing (Riders units) of the drivable paths


def befahrbare_wege(route, corr, sc):
    """29.12. (user: "Ich denke A ist besser"): every drivable path besides the main course - shortcuts, fork
    roads, fly paths / ring chains, rails, path rides and the editor areas of kind "weg"/"platte" - as dense
    points (Riders units). _cluster_far measures the distance to these too, so the look near ANY drivable path
    stays exact (Mystic's Power canal lay 150-170 beside the course: walls jagged, floor 2.9 too low)."""
    import numpy as np
    linien = [s.get("pts") or [] for s in kollision_abkuerzungen(route or {}, corr, sc)]
    linien += [[[v / sc for v in q] for q in rd.get("points") or []] for rd in (route or {}).get("rides") or []]
    linien += [[[v / sc for v in q] for q in f.get("punkte") or []] for f in (route or {}).get("flaechen") or []
               if f.get("art") in ("weg", "platte")]
    out = []
    for L in linien:
        L = np.asarray([q[:3] for q in L if len(q) >= 3], float)
        if not len(L):
            continue
        out.append(L[:1])
        for a, b in zip(L[:-1], L[1:]):
            n = max(1, int(np.ceil(np.linalg.norm(b - a) / WEGE_SCHRITT)))
            out.append(a + (b - a) * (np.arange(1, n + 1)[:, None] / n))
    return np.concatenate(out) if out else np.zeros((0, 3))


def _cluster_far(P, C, U, M, R, wege=None):
    """far scenery coarser: snap the corners of triangles further than SPAR_CLUSTER_FROM from the
    course (and, since 29.12., from every drivable path: wege = befahrbare_wege) to a grid, drop the
    triangles that collapse (simple vertex clustering)"""
    import numpy as np
    if wege is not None and len(wege):
        R = np.concatenate([R, wege])
    # per CORNER, not per triangle (user test 2026-12-05: "Die Welt ist deutlich löchriger"): with a grid
    # chosen per triangle, two neighbours moved their shared corner to different grids -> cracks (Oasis:
    # 10,600 new open edges). Now the grid depends only on the corner itself (fixed steps 1x/2x/4x), so a
    # shared corner always lands on the same point and the surface stays closed.
    V = P.reshape(-1, 3)
    dist = np.concatenate([np.sqrt(((V[i:i + 4096, None, :] - R[None]) ** 2).sum(-1)).min(1)
                           for i in range(0, len(V), 4096)]) if len(V) else np.zeros(0)
    lvl = np.where(dist > SPAR_CLUSTER_FROM * 3, 4.0, np.where(dist > SPAR_CLUSTER_FROM * 2, 2.0, 1.0))
    snap = dist > SPAR_CLUSTER_FROM
    g = (SPAR_CLUSTER * lvl)[snap, None]
    Q = V.copy()
    Q[snap] = np.round(V[snap] / g) * g
    Q = Q.reshape(P.shape)
    far = snap.reshape(-1, 3).any(1)
    a, b, c = Q[:, 0], Q[:, 1], Q[:, 2]
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1)
    ok = ~far | (area > 1e-6)
    print(f"Sparstufe 2: ferne Kulisse vergröbert, {int((~ok).sum())} von {int(far.sum())} fernen Dreiecken entfallen")
    return Q[ok], C[ok], U[ok], M[ok]


def subdivide_near(P, C, U, M, R, sub_min=None, sub_rel=None, band=None):
    """Split long triangles (longest-edge bisection, colours and UVs interpolated) while the
    longest edge is > max(SUB_MIN, SUB_REL * distance to the course). The GameCube rasteriser
    drops big triangles whose corners lie far outside the view (behind the camera) - seen as
    missing floors and striped ground strips in the game; the original stages only use small
    triangles near the track."""
    import numpy as np
    done = []
    rounds = 0
    while len(P):
        e = np.stack([np.linalg.norm(P[:, (i + 1) % 3] - P[:, i], axis=-1) for i in range(3)], 1)
        li = e.argmax(1)
        le = e[np.arange(len(P)), li]
        cen = P.mean(1)
        dist = np.concatenate([np.sqrt(((cen[i:i + 4096, None, :] - R[None]) ** 2).sum(-1)).min(1)
                               for i in range(0, len(P), 4096)]) if len(P) else np.zeros(0)
        lim = np.maximum(sub_min or SUB_MIN, (sub_rel or SUB_REL) * np.maximum(0.0, dist - le / 2))
        if band is not None:                       # (distance, edge): finer splitting of FLOORS close to the course
            nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
            flat = np.abs(nrm[:, 1]) > 0.7 * (np.linalg.norm(nrm, axis=1) + 1e-9)
            lim = np.where(flat & (dist - le / 2 < band[0]), np.minimum(lim, band[1]), lim)
        split = le > lim
        done.append((P[~split], C[~split], U[~split], M[~split]))
        P, C, U, M, li = P[split], C[split], U[split], M[split], li[split]
        if not len(P) or rounds > 20:
            if len(P):
                done.append((P, C, U, M))
            break
        n = np.arange(len(P))
        ia, ib, ic = li, (li + 1) % 3, (li + 2) % 3
        out = []
        for X in (P, C, U):
            a, b, c = X[n, ia], X[n, ib], X[n, ic]
            m = (a + b) / 2
            out.append((np.stack([a, m, c], 1), np.stack([m, b, c], 1)))
        P = np.concatenate(out[0]); C = np.concatenate(out[1]); U = np.concatenate(out[2])
        M = np.concatenate([M, M])
        rounds += 1
    P, C, U, M = (np.concatenate([d[i] for d in done]) for i in range(4))
    print(f"subdivided near the course: {len(P)} triangles")
    return P, C, U, M


def build_model(corr, sc, tpl, tex_limit=None, areas=None, n_slots=3):
    """Map chunks as compact spatial groups (k-means over the triangle centres) with their real
    bounding spheres - like the original stages, whose chunks are small and close together;
    the game stops drawing a chunk when the camera is far from its centre."""
    import numpy as np
    meta, pos, col, uv, mat = load_level_full()
    import collections
    archive, tex_of = build_textures(meta, tex_limit, collections.Counter(mat))
    nt = meta["triangles"]
    P = np.asarray(pos, np.float32).reshape(nt, 3, 3) / sc
    cen = P.mean(1)
    keep = np.array([tex_of.get(mat[t]) is not None for t in range(nt)])
    # distance to the route (horizontal), from a dense centre line
    R = np.array([_route_at(corr, d) for d in np.arange(0, corr.cum[-1], 15.0)])
    dist = np.full(nt, np.inf, np.float32)
    for i in range(0, nt, 4096):
        c = cen[i:i + 4096]
        dist[i:i + 4096] = np.sqrt(((c[:, None, [0, 2]] - R[None, :, [0, 2]]) ** 2).sum(-1)).min(1)
    base_keep = keep.copy()
    col_a = (np.frombuffer(bytes(col), np.uint8) if isinstance(col, (bytes, bytearray, memoryview))
             else np.asarray(col)).astype(np.float32).reshape(nt, 3, 4)
    uv_a = (np.frombuffer(bytes(uv), np.float32) if isinstance(uv, (bytes, bytearray, memoryview))
            else np.asarray(uv, np.float32)).reshape(nt, 3, 2)
    cfg = CUR_ROUTE.get("weltenteile") or {}
    # savings steps (BOOST Paket 1): 0 none, 1 scenery only up to 600 from the course, 2 far scenery
    # coarser (vertex grid), 3 coarser splitting near the course (only after the GameCube test).
    # "sparstufe": n fixed; otherwise automatic (up to SPAR_AUTO_MAX) until the worst view is yellow at most
    fixed = cfg.get("sparstufe")
    steps = [int(fixed)] if fixed is not None else list(range(0, SPAR_AUTO_MAX + 1))
    if areas is None or areas.off or cfg.get("auto_sparen") is False:
        steps = steps[:1]
    # sky domes built into the map (build_set2 "himmel_modell", texture names with "himmel"): never left out
    # for distance, always drawn (area 0) - Egg Factory's slot does not draw the sky group (2026-12-06)
    global HIMMEL_MATS
    HIMMEL_MATS = {i for i, m_ in enumerate(meta["materials"]) if "himmel" in (m_.get("texture") or "").lower()}
    himmel = np.isin(np.asarray(mat), list(HIMMEL_MATS)) if HIMMEL_MATS else np.zeros(nt, bool)
    wege = None
    for stufe in steps:
        keep = base_keep & ((dist <= SPAR_KEEP[stufe]) | himmel)
        idx = np.where(keep)[0]
        TP = P[idx].astype(np.float64)
        TC = col_a[idx].copy()
        TC[..., :3] = np.minimum(255, np.floor(TC[..., :3] * COLOR_GAIN))
        TU = uv_a[idx].astype(np.float64)
        TM = np.asarray(mat)[idx]
        if stufe >= 2:
            # sky domes stay exact (07.12.: Rooftop's panorama dome - its UVs belong to the exact corners)
            hk = np.isin(TM, list(HIMMEL_MATS)) if HIMMEL_MATS else np.zeros(len(TM), bool)
            if wege is None:
                wege = befahrbare_wege(CUR_ROUTE, corr, sc)
                print(f"Sparstufe 2: {len(wege)} Punkte befahrbarer Wege neben der Kurslinie")
            A_ = _cluster_far(TP[~hk], TC[~hk], TU[~hk], TM[~hk], R, wege)
            TP, TC, TU, TM = (np.concatenate([a_, b_]) for a_, b_ in zip(A_, (TP[hk], TC[hk], TU[hk], TM[hk])))
        TP, TC, TU, TM = subdivide_near(TP, TC, TU, TM, R, *(SPAR_SUB if stufe >= 3 else (SUB_MIN, SUB_REL)),
                                        band=SPAR_SUB_BAND if stufe >= 3 else None)
        if areas is None or areas.off:
            break
        # view range: as far as the budget allows (inf = all drawn); the LEISTUNGSTEST triangle
        # factor is applied afterwards, with the range chosen here
        worst = areas.fit(TP.mean(1))
        rv = "unendlich" if areas.rv == float("inf") else int(areas.rv)
        print(f"Sparstufe {stufe}: Sichtweite {rv}, schlimmster Blick {worst} Dreiecke")
        if stufe == steps[-1] or (worst <= weltenteile.BUDGET["dreiecke"][1]
                                  and (areas.rv >= SPAR_RV_GOOD or stufe >= 2)):
            break
    global SPAR_STUFE
    SPAR_STUFE = stufe
    if LEISTUNGSTEST.get("dreiecke_faktor"):
        TP, TC, TU, TM = _inflate(TP, TC, TU, TM, float(LEISTUNGSTEST["dreiecke_faktor"]))
    if areas is not None and not areas.off:
        return _build_area_models(areas, TP, TC, TU, TM, tex_of, tpl, n_slots, archive, keep, cen, nt)
    # k-means in x/z, initialised along the route
    X = TP.mean(1)[:, [0, 2]]
    k = min(N_CHUNKS, max(1, len(X)))
    C = R[np.linspace(0, len(R) - 1, k).astype(int)][:, [0, 2]]
    for _ in range(25):
        lab = np.concatenate([((X[i:i + 8192, None, :] - C[None]) ** 2).sum(-1).argmin(1) for i in range(0, len(X), 8192)])
        C = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
    chunks = [dict() for _ in range(k)]
    for t, ci in enumerate(lab):
        verts = tuple((tuple(float(x) for x in TP[t, kk]), tuple(int(x) for x in TC[t, kk]),
                       (float(TU[t, kk, 0]), float(TU[t, kk, 1]))) for kk in range(3))
        chunks[ci].setdefault(int(TM[t]), []).append(verts)
    models = []
    for ch in chunks:
        meshes = [{"kind": tex_of[mi][1], "tex": tex_of[mi][0], "tris": tris} for mi, tris in sorted(ch.items())]
        models.append(gno.write_model(meshes, tpl) if meshes else None)
    print(f"chunks: {[sum(len(v) for v in ch.values()) for ch in chunks]} triangles, "
          f"{int((~keep).sum())} far triangles left out")
    global LAST_AREA_INFO, LAST_ALWAYS_MODELS
    LAST_AREA_INFO = None
    LAST_ALWAYS_MODELS = []
    return models, archive, len(tex_of)


LAST_AREA_INFO = None            # {"stats", "src_codes"} of the last build (for the editor)
HIMMEL_MATS = set()              # material indices of sky domes in the map (build_model)
LAST_ALWAYS_MODELS = []          # Weltenteile: always-visible parts -> group 0xA5 (always drawn)
MAX_DIV_CHUNKS = 26              # game tables gc8MapDivPortalType / gpsObject_DivMap: 26 chunks in all
# GameCube limit tests (BOOST Paket 1): route.json "leistungstest" {"dreiecke_faktor": f (same look, every
# triangle split until f times as many), "netze_faktor": k (every mesh split into k draw calls)}
LEISTUNGSTEST = {}
COLL_TRIS = 0


def _inflate(P, C, U, M, factor):
    """split triangles at their longest edge (look unchanged) until there are factor times as many"""
    import numpy as np
    want = int(len(P) * factor)
    while len(P) < want:
        k = min(len(P), want - len(P))                 # split the first k triangles
        e = np.stack([np.linalg.norm(P[:k, (i + 1) % 3] - P[:k, i], axis=-1) for i in range(3)], 1)
        li = e.argmax(1)
        n = np.arange(k)
        ia, ib, ic = li, (li + 1) % 3, (li + 2) % 3
        parts = []
        for X in (P, C, U):
            a, b, c = X[n, ia], X[n, ib], X[n, ic]
            m = (a + b) / 2
            parts.append(np.concatenate([np.stack([a, m, c], 1), np.stack([m, b, c], 1), X[k:]]))
        P, C, U = parts
        M = np.concatenate([M[:k], M[:k], M[k:]])
    print(f"Leistungstest: Dreiecke x{factor} -> {len(P)}")
    return P, C, U, M


def write_area_info(areas, sc, route):
    """strecken/<track>/weltenteile.json for the editor: areas, borders (source units), per area
    triangles / draw calls / textures (after subdivision, as the GameCube gets them), worst view,
    and the area code of every source triangle (base64, 0 = always, 255 = left out)"""
    import base64
    info = {"version": 1, "aus": areas.off, "anzahl": areas.n, "einstellung": route.get("weltenteile") or {},
            "grenzen": [round(b * sc, 1) for b in areas.bounds], "laenge": round(areas.length * sc, 1),
            "grenzwerte": weltenteile.GRENZEN, "originale": weltenteile.ORIGINALE, "kollision_dreiecke": COLL_TRIS, "boden_luecken": FLOOR_GAPS, "sparstufe": SPAR_STUFE,
            "sichtweite": None if areas.rv is None else ("unendlich" if areas.rv == float("inf") else round(areas.rv * sc, 1)),
            "objekte": len(route.get("objects", ())),
            "ampel_objekte": weltenteile.ampel(len(route.get("objects", ())), "objekte")}
    if not areas.off:
        # self check (2026-12-05): simulated rider on 3 lanes + ring chains, every object it passes
        # must be active; letters are chosen that way, objects without a fitting letter become '?'
        areas.obj_stats = {"geprueft": 0, "angepasst": 0, "immer_wegen_konflikt": 0}
        for o in route.get("objects", ()):
            if "pos" in o:
                areas.object_letter(o["type"], tuple(o["pos"]))
        info["objekt_pruefung"] = dict(areas.obj_stats, kaesten=len(areas._boxes()))
        print("Objekt-Prüfung: %(geprueft)d Objekte am Fahrweg, %(angepasst)d Buchstaben angepasst, "
              "%(immer_wegen_konflikt)d immer aktiv" % areas.obj_stats + ", %d Bereichskästen" % len(areas._boxes()))
    if LAST_AREA_INFO:
        info.update(LAST_AREA_INFO["stats"])
        info["laenge"] = round(areas.length * sc, 1)
        for b in info["bereiche"]:
            b["von"] = round(b["von"] * sc, 1)
            b["ampel"] = weltenteile.ampel(b["sicht_dreiecke"], "dreiecke")
            b["ampel_netze"] = weltenteile.ampel(b["sicht_netze"], "netze")
        info["dreieck_bereich"] = base64.b64encode(LAST_AREA_INFO["src_codes"].tobytes()).decode()
    with open(os.path.join(SRC, "weltenteile.json"), "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False)
MAX_PARTS_PER_MODEL = 80         # original stage models have up to 84 nodes
# 2026-12-15 (user: stutter = draw calls): one part per area instead of 220-unit grid cells, so every texture of
# an area is ONE mesh / draw call. route["weltenteile"]["zellen"] = true keeps the old grid cells.
NETZE_ZUSAMMEN = True
NETZ_MAX_TRIS = 18000            # split merged meshes below the u16 vertex index limit


def _build_area_models(areas, TP, TC, TU, TM, tex_of, tpl, n_slots, archive, keep, src_cen, nt):
    """Weltenteile: every triangle gets the area of its nearest course point (0 = always drawn at
    crossings / zones), areas are cut into grid parts (own node + clip box).
    ONE 0xA7 model per area, in area order (2026-12-05, read in the game code and checked live):
    with a chunked map the game never runs the per-node portal clip (MultiDrawMap_Div); it gives
    chunk i of group 0xA7 the letter 'A'+i and draws it while the camera letter is that letter or
    a neighbour. Group 0xA5 chunks are always drawn -> the always-visible parts go there
    (LAST_ALWAYS_MODELS). Before, 11 areas shared 9 slots, chunk letter != area letter: whole
    stretches (Oasis start, tunnel) were not drawn."""
    import numpy as np
    global LAST_AREA_INFO, LAST_ALWAYS_MODELS
    cen = TP.mean(1)
    code = areas.assign(cen)
    if HIMMEL_MATS:
        code = np.where(np.isin(TM, list(HIMMEL_MATS)), 0, code)
    zusammen = NETZE_ZUSAMMEN and not (getattr(areas, "cfg_zellen", False)) and not os.environ.get("OC_NETZE_ZELLEN")   # 16.12. test only (Data Highway gap)
    keys = [(c, 0, 0) for c in code.tolist()] if zusammen else areas.parts(cen, code)
    part_ids = {}
    pid = np.array([part_ids.setdefault(k, len(part_ids)) for k in keys])
    parts = list(part_ids)                               # (area, cx, cz)
    n = areas.n
    per_model = [[] for _ in range(n)]                  # model k = area k + 1 (chunk letter 'A' + k)
    always = []
    for p in range(len(parts)):
        a = parts[p][0]
        (always if a == 0 else per_model[min(n, a) - 1]).append(p)
    always_models = [always[i:i + MAX_PARTS_PER_MODEL] for i in range(0, len(always), MAX_PARTS_PER_MODEL)]
    for k, lst in enumerate(per_model):
        if len(lst) > MAX_PARTS_PER_MODEL:
            print(f"WARNUNG: Bereich {chr(0x41 + k)} hat {len(lst)} Teile (Original höchstens 84)")
    tris_of = {}
    netze_k = max(1, int(LEISTUNGSTEST.get("netze_faktor", 1)))
    for t in range(len(TP)):
        verts = tuple((tuple(float(x) for x in TP[t, kk]), tuple(int(x) for x in TC[t, kk]),
                       (float(TU[t, kk, 0]), float(TU[t, kk, 1]))) for kk in range(3))
        tris_of.setdefault((int(pid[t]), int(TM[t]), t % netze_k), []).append(verts)
    if zusammen:                                         # merged meshes: split very large ones
        for key in [k for k, v in tris_of.items() if len(v) > NETZ_MAX_TRIS]:
            v = tris_of.pop(key)
            for j in range(0, len(v), NETZ_MAX_TRIS):
                tris_of[key[:2] + (key[2] + 1000 * (j // NETZ_MAX_TRIS),)] = v[j:j + NETZ_MAX_TRIS]
    mesh_code, tex_code = [], set()

    def model_of(lst):
        if not lst:
            return None
        local = {p: i for i, p in enumerate(lst)}
        meshes = []
        for (p, mi, _k), tris in sorted(tris_of.items()):
            if p in local:
                meshes.append({"kind": tex_of[mi][1], "tex": tex_of[mi][0], "tris": tris, "node": local[p],
                               "mat": mi})
                mesh_code.append(parts[p][0])
                tex_code.add((parts[p][0], tex_of[mi][0]))
        # node letters 0: the chunk letter decides (the node clip does not run for chunked maps)
        return gno.write_model(meshes, tpl, letters=[0] * len(lst))
    models = [model_of(lst) for lst in per_model]
    LAST_ALWAYS_MODELS = [model_of(lst) for lst in always_models]
    stats = areas.stats(code, np.array(mesh_code, int), tex_code)
    # area code of every SOURCE triangle (editor colours); 255 = left out
    src = np.full(nt, 255, np.uint8)
    src[keep] = areas.assign(src_cen[keep]).astype(np.uint8)
    LAST_AREA_INFO = {"stats": stats, "src_codes": src}
    worst = max(stats["bereiche"], key=lambda b: b["sicht_dreiecke"])
    print(f"Weltenteile: {n} Bereiche, {len(parts)} Teile in {sum(1 for m in models if m)} Bereichsstücken "
          f"+ {len(LAST_ALWAYS_MODELS)} Immer-Stück(en), "
          f"immer sichtbar {stats['immer_dreiecke']} Dreiecke; schlimmster Blick Bereich {worst['bereich']}: "
          f"{worst['sicht_dreiecke']} Dreiecke / {worst['sicht_netze']} Netze")
    return models, archive, len(tex_of)


def tiny_model(tpl, far):
    tri = (((0.0, far, 0.0), (0, 0, 0, 0), (0.0, 0.0)), ((0.0, far, 0.1), (0, 0, 0, 0), (0.0, 0.0)),
           ((0.1, far, 0.0), (0, 0, 0, 0), (0.0, 0.0)))
    return gno.write_model([{"kind": "opaque", "tex": 0, "tris": [tri]}], tpl)


# ------------------------------------------------------------------ gap rides
GAP_DROP = 25.0          # no drivable floor within this distance below the route = gap
GAP_RUN = 30.0           # ride starts this far before the gap and lands this far behind it
GAP_STEP = 5.0
GAP_ABOVE = 10.0         # floor up to this far above the route line still carries the rider
GAP_SIDE = 12.0          # support is also probed this far left / right of the route line


def _floor_heights(meshes):
    """XZ grid index over drivable collision triangles (not walls, not death planes)."""
    import numpy as np
    T = [t for m in meshes if (m["attr"] >> 16) == 0 and m["attr"] & 0xFF != 2 for t in m["tris"]]
    return np.array(T, dtype=float)


def _floor_at(T, x, z, ymax=1e30):
    import numpy as np
    A, B, C = T[:, 0], T[:, 1], T[:, 2]
    v0, v1 = C[:, [0, 2]] - A[:, [0, 2]], B[:, [0, 2]] - A[:, [0, 2]]
    v2 = np.array([x, z]) - A[:, [0, 2]]
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = d00 * d11 - d01 * d01
    den[den == 0] = 1e-9
    u, v = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    ok = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4)
    if not ok.any():
        return None
    y = A[ok, 1] + u[ok] * (C[ok, 1] - A[ok, 1]) + v[ok] * (B[ok, 1] - A[ok, 1])
    y = y[y <= ymax]                       # arches / bridges above the rider are no support
    return y.max() if len(y) else None


def _route_at(corr, d):
    """point on the route polyline at course distance d"""
    P, cum = corr.p, corr.cum
    for i in range(len(P) - 1):
        if cum[i + 1] >= d:
            t = (d - cum[i]) / max(cum[i + 1] - cum[i], 1e-6)
            return tuple(P[i][k] + (P[i + 1][k] - P[i][k]) * t for k in range(3))
    return P[-1]


def _route_dist(corr, q):
    """course distance of the route point nearest to q"""
    best, bd = 0.0, 1e30
    d = 0.0
    while d <= corr.cum[-1]:
        p = _route_at(corr, d)
        e = sum((p[k] - q[k]) ** 2 for k in range(3))
        if e < bd:
            best, bd = d, e
        d += GAP_STEP
    return best


BAND_HALF = 22.0         # half width of the invisible road over narrow stretches
BAND_MAX_TRIS = 200


def narrow_bands(meshes, corr):
    """Stretches where the route runs on a strip narrower than the rider can hold (rails,
    thin ledges: floor under the route line but not GAP_SIDE to the left and right) get an
    invisible road band at the strip's height. Returns extra collision meshes."""
    T = _floor_heights(meshes)
    total = corr.cum[-1]
    samples = []                                   # (d, point, normal, floor y or None)
    d = 0.0
    while d <= total:
        p = _route_at(corr, d)
        q = _route_at(corr, min(total, d + GAP_STEP))
        dx, dz = q[0] - p[0], q[2] - p[2]
        ln = math.hypot(dx, dz) or 1.0
        nx, nz = -dz / ln, dx / ln
        fc = _floor_at(T, p[0], p[2], p[1] + GAP_ABOVE)
        narrow = None
        if fc is not None and fc >= p[1] - GAP_DROP:
            sides = 0
            for off in (-GAP_SIDE, GAP_SIDE):
                f = _floor_at(T, p[0] + nx * off, p[2] + nz * off, p[1] + GAP_ABOVE)
                sides += f is not None and f >= fc - 3.0
            if sides == 0:
                narrow = fc
        samples.append((d, p, (nx, nz), narrow))
        d += GAP_STEP
    tris, total_len = [], 0.0
    for (d0, p0, n0, y0), (d1, p1, n1, y1) in zip(samples, samples[1:]):
        if y0 is None or y1 is None:
            continue
        total_len += d1 - d0
        a = (p0[0] - n0[0] * BAND_HALF, y0, p0[2] - n0[1] * BAND_HALF)
        b = (p0[0] + n0[0] * BAND_HALF, y0, p0[2] + n0[1] * BAND_HALF)
        c = (p1[0] - n1[0] * BAND_HALF, y1, p1[2] - n1[1] * BAND_HALF)
        e = (p1[0] + n1[0] * BAND_HALF, y1, p1[2] + n1[1] * BAND_HALF)
        for t in ((a, c, b), (b, c, e)):          # wound to face up, like the other floors
            n = norm(cross(sub(t[1], t[0]), sub(t[2], t[0])))
            tris.append(t if n[1] > 0 else (t[0], t[2], t[1]))
    print(f"narrow stretches: {total_len:.0f} units get an invisible road band ({len(tris)} triangles)")
    return [{"tris": tris[i:i + BAND_MAX_TRIS], "attr": 0, "kind": 0} for i in range(0, len(tris), BAND_MAX_TRIS)]


def gap_rides(meshes, corr, rides):
    """Every stretch of the route without floor below it (sea between the islands) that no
    ride spans gets a path ride: from GAP_RUN before the gap in an arc to GAP_RUN behind it."""
    T = _floor_heights(meshes)
    total = corr.cum[-1]
    gaps, start, d = [], None, 0.0
    while d <= total:
        p = _route_at(corr, d)
        f = _floor_at(T, p[0], p[2], p[1] + GAP_ABOVE)
        hole = f is None or f < p[1] - GAP_DROP
        if hole and start is None:
            start = d
        if not hole and start is not None:
            if d - start >= 10:
                gaps.append((start, d))
            start = None
        d += GAP_STEP
    spans = []
    for r in rides:
        spans.append((_route_dist(corr, r["points"][0]), _route_dist(corr, r["points"][-1])))
    out = []
    for g0, g1 in gaps:
        if any(a <= g0 + 5 and b >= g1 - 5 for a, b in spans):
            continue
        d0, d1 = max(0.0, g0 - GAP_RUN), min(total, g1 + GAP_RUN)
        n = max(6, int((d1 - d0) / 12))
        h = max(25.0, min(70.0, (d1 - d0) * 0.25))
        pts = []
        for i in range(n + 1):
            t = i / n
            q = _route_at(corr, d0 + (d1 - d0) * t)
            pts.append([q[0], q[1] + 3.0 + h * 4 * t * (1 - t), q[2]])
        out.append({"trigger": pts[0], "radius": 40, "points": pts, "orient": "upright"})
        print(f"gap ride: course {g0:.0f}-{g1:.0f}, length {d1 - d0:.0f}, height {h:.0f}")
    return out


# ------------------------------------------------------------------ main
def a7_template(base):
    """the base stage's chunked map group 0xA7. Stages with ONE big NGTL map (0x64-0x67: Sand
    Ruins 5, 13, ...) have none, but their 2-player archive does (5M: 0xA7 with 28 files) - the
    stage code loads either format, so 5M's group serves as template (2026-12-02)."""
    for b in (base, base + "M", base + "V"):
        if os.path.exists(b):
            g = next((g for g in paths.load_stage(b)[0] if g["id"] == 0xA7), None)
            if g:
                return g
    return next(g for g in paths.load_stage(os.path.join(ROOT, "extracted_us", "files", "8"))[0] if g["id"] == 0xA7)


DASHRING = 0x848


SEAM_MAX = 4.0        # floor gaps up to this length along the course count as seams and get bridged


def close_seams(meshes, corr, route, sc):
    """thin cracks ACROSS the road (user 2026-12-05, SEGA Legends: fell through right after the start;
    found: a 2-unit gap over the whole width between the start run-up and the road, the 5-unit floor check
    stepped over it). Walks the course centre every 0.5 units; a gap of at most SEAM_MAX with floor before
    and after at nearly the same height (< 3) gets a strip over the full road width, from the floor
    height before to the floor height after. Longer gaps (jumps, path rides) stay open."""
    import numpy as np
    floor = np.array([t for m in meshes if m.get("attr", 0) == 0 for t in m["tris"]], float)
    if not len(floor):
        return []
    P = np.array(corr.cp)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]) - PRE_START
    lo2, hi2 = floor[:, :, [0, 2]].min(1), floor[:, :, [0, 2]].max(1)
    A, B, C = floor[:, 0], floor[:, 1], floor[:, 2]

    def at(d):
        i = min(max(np.searchsorted(cum, d) - 1, 0), len(P) - 2)
        t = (d - cum[i]) / max(cum[i + 1] - cum[i], 1e-6)
        p = P[i] + (P[i + 1] - P[i]) * t
        tg = np.array([P[i + 1][0] - P[i][0], 0, P[i + 1][2] - P[i][2]])
        tg /= np.linalg.norm(tg) + 1e-9
        return p, tg, i

    def height(q):
        idx = np.where(np.all((lo2 <= q[[0, 2]] + 1e-3) & (hi2 >= q[[0, 2]] - 1e-3), 1))[0]
        if not len(idx):
            return None
        a, b, c = A[idx], B[idx], C[idx]
        v0 = c[:, [0, 2]] - a[:, [0, 2]]; v1 = b[:, [0, 2]] - a[:, [0, 2]]; v2 = q[[0, 2]] - a[:, [0, 2]]
        d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
        d02 = (v0 * v2).sum(1); d12 = (v1 * v2).sum(1)
        den = d00 * d11 - d01 * d01
        den[den == 0] = 1e-9
        u = (d11 * d02 - d01 * d12) / den; v = (d00 * d12 - d01 * d02) / den
        y = a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1])
        ok = (u >= -1e-5) & (v >= -1e-5) & (u + v <= 1 + 1e-5) & (np.abs(y - q[1]) < 40)
        if not ok.any():
            return None
        return float(y[ok][np.argmin(np.abs(y[ok] - q[1]))])

    ds = np.arange(cum[0], cum[-1], 0.5)
    hs = [height(at(d)[0]) for d in ds]
    strips, k = [], 0
    while k < len(ds):
        if hs[k] is not None:
            k += 1
            continue
        j = k
        while j < len(ds) and hs[j] is None:
            j += 1
        if 0 < k and j < len(ds) and (j - k) * 0.5 <= SEAM_MAX and abs(hs[k - 1] - hs[j]) < 3:
            d0, d1 = ds[k - 1] - 1.5, ds[j] + 1.5
            (p0, t0, i0), (p1, t1, i1) = at(d0), at(d1)
            y0, y1 = hs[k - 1], hs[j]
            w0l, w0r, w1l, w1r = corr.cwl[i0], corr.cwr[i0], corr.cwl[i1], corr.cwr[i1]
            s0, s1 = np.array([t0[2], 0, -t0[0]]), np.array([t1[2], 0, -t1[0]])
            q = [p0 - s0 * w0l, p0 + s0 * w0r, p1 + s1 * w1r, p1 - s1 * w1l]
            q = [(float(v[0]), y, float(v[2])) for v, y in zip(q, (y0, y0, y1, y1))]
            for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                n = cross(sub(t[1], t[0]), sub(t[2], t[0]))
                strips.append(t if n[1] > 0 else (t[0], t[2], t[1]))
            print(f"Naht geschlossen: Kurs {ds[k]:.1f}–{ds[j - 1]:.1f} ({(j - k) * 0.5:.1f} Einheiten Spalt, Höhe {y0:.1f}/{y1:.1f})")
        k = j
    if strips:
        meshes += grid_meshes(strips, 0)
    return strips


def floor_check(meshes, corr, route, sc):
    """self check (2026-12-05, user: falling through in Oasis / Sunset): points across the inner road
    (-0.6 .. 0.6 of the half width, every 5 units) need a floor within 40 of the course height; path
    rides are left out (no floor wanted there). Prints the stretches without floor."""
    import numpy as np
    floor = np.array([t for m in meshes if m.get("attr", 0) == 0 for t in m["tris"]], float)
    if not len(floor):
        return []
    P = np.array(corr.cp)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]) - PRE_START
    skip = []
    for rd in route.get("rides", ()):
        a = np.array(rd["points"][0]) / sc
        b = np.array(rd["points"][-1]) / sc
        da = float(cum[np.argmin(np.linalg.norm(P - a, axis=1))])
        db = float(cum[np.argmin(np.linalg.norm(P - b, axis=1))])
        skip.append((min(da, db) - 40, max(da, db) + 40))
    lo2, hi2 = floor[:, :, [0, 2]].min(1), floor[:, :, [0, 2]].max(1)
    A, B, C = floor[:, 0], floor[:, 1], floor[:, 2]
    bad = []
    for d in np.arange(cum[0], cum[-1], 5.0):
        if any(x0 <= d <= x1 for x0, x1 in skip):
            continue
        i = min(max(np.searchsorted(cum, d) - 1, 0), len(P) - 2)
        t = (d - cum[i]) / max(cum[i + 1] - cum[i], 1e-6)
        p = P[i] + (P[i + 1] - P[i]) * t
        tg = np.array([P[i + 1][0] - P[i][0], 0, P[i + 1][2] - P[i][2]])
        tg /= np.linalg.norm(tg) + 1e-9
        sd = np.array([tg[2], 0, -tg[0]])
        for f in (-0.6, -0.3, 0.0, 0.3, 0.6):
            q = p + sd * f * (corr.cwl[i] if f < 0 else corr.cwr[i])
            idx = np.where(np.all((lo2 <= q[[0, 2]] + 1e-3) & (hi2 >= q[[0, 2]] - 1e-3), 1))[0]
            ok = False
            if len(idx):
                a, b, c = A[idx], B[idx], C[idx]
                v0 = c[:, [0, 2]] - a[:, [0, 2]]; v1 = b[:, [0, 2]] - a[:, [0, 2]]; v2 = q[[0, 2]] - a[:, [0, 2]]
                d00 = (v0 * v0).sum(1); d01 = (v0 * v1).sum(1); d11 = (v1 * v1).sum(1)
                d02 = (v0 * v2).sum(1); d12 = (v1 * v2).sum(1)
                den = d00 * d11 - d01 * d01
                den[den == 0] = 1e-9
                u = (d11 * d02 - d01 * d12) / den; v = (d00 * d12 - d01 * d02) / den
                y = a[:, 1] + u * (c[:, 1] - a[:, 1]) + v * (b[:, 1] - a[:, 1])
                ok = bool(((u >= -1e-4) & (v >= -1e-4) & (u + v <= 1 + 1e-4) & (np.abs(y - q[1]) < 40)).any())
            if not ok:
                bad.append(float(d))
    spans = sorted({int(b // 50 * 50) for b in bad})
    print(f"Boden-Prüfung: {len(bad)} Prüfpunkte ohne Boden auf der inneren Fahrbahn"
          + (f" (Kursabschnitte ab Start, Riders-Einheiten: {spans[:20]})" if bad else ""))
    return bad


def kollision_abkuerzungen(route, corr, sc):
    """shortcuts, fork roads, fly paths and rails that keep floor / open the corridor walls (export, wandkanten)"""
    coll_short = list(route.get("shortcuts", ())) + [
        {"type": "fork", "pts": [[v / sc for v in q] for q in fk["pts"]], "half_width": fk.get("half_width", 32.0),
         "offen": fk.get("offen", "ueberall")}
        for fk in route.get("forks", ())]
    coll_short += fly_paths(route, corr)
    coll_short += schienen_enden(route)
    coll_short += schienen_wege(route, corr)
    return coll_short


def begrenzung_daten(sc, kanten=None, seg=None, schnitte=None):
    """corridor wall edges in route coordinates (level units, height like the route points = + LIFT), as the
    editor draws them (19.12.): {"links", "rechts", "kp" (course point per edge point, -1 = start run-up), "schnitte"}"""
    kanten = WALL_EDGES if kanten is None else kanten
    seg = kanten.get("seg") if seg is None else seg
    schnitte = SCHNITTE if schnitte is None else schnitte

    def lv(q):
        return [round(float(q[0]) * sc, 3), round(float(q[1]) * sc + LIFT, 3), round(float(q[2]) * sc, 3)]
    kp = [int(c) - 1 for c in seg]
    out = {"einheit": "route", "links": [lv(q) for q in kanten[True]], "rechts": [lv(q) for q in kanten[False]],
           "kp": kp, "schnitte": []}
    for c in schnitte:
        out["schnitte"].append({"seite": c["seite"], "von": c["von"], "bis": c["bis"],
                                "kp_von": kp[c["von"]], "kp_bis": kp[min(c["bis"], len(kp) - 1)], "punkt": lv(c["punkt"])})
    return out


def dump_collision(meshes, sc):
    """the collision exactly as the game gets it, for the Strecken-Editor's view "Spielkollision"
    (user 2026-12-03: "Wie kann ich mir in BOOST die Kollision anschauen?"): SRC/spielkollision.bin =
    float32 triangles (level units) grouped floor / wall / deadly / other, counts in spielkollision.json"""
    import numpy as np
    groups = {"boden": [], "wand": [], "toedlich": [], "sonstig": []}
    for m in meshes:
        key = {0: "boden", 0x10000: "wand", 0x20000: "toedlich"}.get(m.get("attr", 0), "sonstig")
        groups[key] += m["tris"]
    order = ["boden", "wand", "toedlich", "sonstig"]
    arr = [np.array(groups[k], np.float32).reshape(-1, 9) * sc for k in order]
    with open(os.path.join(SRC, "spielkollision.bin"), "wb") as f:
        for a in arr:
            f.write(a.astype("<f4").tobytes())
    json.dump({"gruppen": order, "anzahl": [len(a) for a in arr], "einheit": "level"},
              open(os.path.join(SRC, "spielkollision.json"), "w"))
    if True in WALL_EDGES and False in WALL_EDGES:   # the boundary as it lands in the game, for the editor check
        with open(os.path.join(SRC, "begrenzung.json"), "w", encoding="utf-8") as f:
            json.dump(begrenzung_daten(sc), f)


# dash ring chains for fly ramps without one (15.12., user via main session: "Erstmal automatisch setzen ... man
# fällt beim Fliegen immer leicht" and "nicht entlang der Fahrtrichtung aus der Abkürzung herausgelassen").
# Spacing and fall from the 16 originals (work/fassfix_test/ringe_original.py: 37 chains, spacing median 46.5,
# height change median -2.2 per ring); the editor has no flight simulation for fly ramps (strecke.js KICKERS.FLY).
FLUG_ABSTAND = 46.5          # ring spacing
FLUG_SUCHE = 150.0           # a ring this close ahead of the ramp (+-50 deg) counts as its chain
FLUG_FALL = 2.2              # fall per ring at the start of the free chain, grows ballistically
FLUG_UEBER = 7.0             # last ring this high above the course line, every ring at least this above it
FLUG_GERADE = 15.0           # landing: course turns less than this (deg) over the next 60 units
RING_PAR = [170.0, 0.8, 0.0]


FLUGWEG_NAH = 30.0           # a ring this close to a point of a stored "flugwege" path: its chain has a path


def fly_paths(route, corr, gap=75.0):
    """flight paths of the ring chains (dash rings 0x848, route objects in Riders units) as shortcut
    lines: the corridor walls open along them. The fly shortcuts only stored start and goal, the rings
    swing out to the side - riders hit the invisible wall there (user 2026-12-03, Oasis Ruins / Mystic
    Jungle: "da ich aus dem Streckenrand herausfliegen würde")
    17.12. night: route "flugwege" (written back with the rings, ringe_fest.py) = the corridors as the export made
    them before the ring correction was removed - kept as stored so the game files stay byte-identical"""
    rings = [o["pos"] for o in route.get("objects", []) if o.get("type") == DASHRING]
    chains, cur = [], []
    for q in rings:
        if cur and math.dist(cur[-1], q) > gap:
            chains.append(cur)
            cur = []
        cur.append(q)
    if cur:
        chains.append(cur)
    out = []
    if route.get("flugwege") is not None:
        out = [{"type": "fly", "pts": [list(map(float, q)) for q in f["pts"]], "half_width": f.get("half_width", 18)}
               for f in route["flugwege"]]
        # 18.12. (1.0.1): a chain no stored path is near (a ring chain added later in the editor) gets a computed
        # path as before - else it had no wall gap at all. The 15 tracks of 17.12.: the closest ring of every
        # chain is within 12 of a point of its stored path, so nothing is added there. Same rule in the editor.
        chains = [ch for ch in chains
                  if not any(math.dist(q, p) <= FLUGWEG_NAH for f in out for p in f["pts"] for q in ch)]
    for ch in chains:
        if len(ch) < 2:
            continue
        i0 = corr.nearest(tuple(ch[0]))[3]                 # from the course before the first ring
        start = corr.p[max(0, i0 - 1)]
        pts = [list(start)] + [list(q) for q in ch]
        out.append({"type": "fly", "pts": pts, "half_width": 18})
    if out:
        print(f"fly paths: {len(out)} ring chains open the corridor walls ({sum(len(o['pts']) for o in out)} points)")
    return out


# objects that stand on the floor: type -> height of the origin above the floor (calibrated on the 16
# originals: item box 0, centred power barrel 1.6, block 0x820 0)
STEH_HOEHE = {0x7DA: 0.0, 0x822: 1.6, 0x820: 0.0}
# power objects whose slot shows another model than a barrel: (stage of the power group, type, slot) -> height
# of the origin above the floor, measured on the originals (15.12., Mystic Jungle 4-3 on Green Cave's groups:
# slot 0 = grapes 2.0 above the visible floor (median of 61), slot 1 = wooden arrow sign, foot on the floor
# (median -0.13 of 5); the barrel rule lifted the signs to +1.6 = "schwebende Pfeil-Schilder", user 15.12.)
# These are also lowered onto the floor (highest game floor below, up to STEH_TIEF), not only lifted.
STEH_MODELL = {(4, 0x822, 1): 0.0, (4, 0x822, 0): 4.06}   # GNO y range: sign 0..5, grapes -4.06..1.94 (user 15.12.: "Die Trauben sollen auf dem Boden stehen.")
STEH_TIEF = 40.0
STUFE_BASIS = [None]             # stage number of the base archive of the current export (export())


def objekte_auf_boden(objs, meshes, ueber=4.0, unter=3.0):
    """lift item boxes / power objects that sit in the floor the game really gets (Nacht 06./07.12.:
    tools/streckenpruefung.py found barrels up to 2 Riders deep in City Escape, Gerudo, Sand Hill, City in
    the Sky, Rooftop Run, Mystic Jungle - the extras measure the floor on the source surfaces, the game
    collision is thinned / subdivided afterwards). Only lifts, never lowers; the editor route stays as is."""
    import numpy as np
    T = [m["tris"] for m in meshes if m.get("attr", 0) == 0 and len(m.get("tris", ()))]
    if not T or not objs:
        return objs
    T = np.concatenate([np.asarray(t, np.float64).reshape(-1, 3, 3) for t in T])
    lo, hi = T.min(1), T.max(1)
    a, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    out, n = [], 0
    for o in objs:
        basis = STEH_HOEHE.get(o.get("type"))
        stufe = o.get("src", STUFE_BASIS[0])
        modell = STEH_MODELL.get((stufe, o.get("type"), int(o.get("variant", 0))))
        if modell is not None:
            basis = modell
        if basis is None or (o.get("type") == 0x822 and "src" not in o and "par" not in o and modell is None):
            out.append(o)
            continue
        x, y, z = o["pos"]
        m = (lo[:, 0] <= x) & (hi[:, 0] >= x) & (lo[:, 2] <= z) & (hi[:, 2] >= z)
        if not m.any():
            out.append(o)
            continue
        # vertical line through (x, z): barycentric in xz
        A, E1, E2 = a[m], e1[m], e2[m]
        det = E1[:, 0] * E2[:, 2] - E1[:, 2] * E2[:, 0]
        ok = np.abs(det) > 1e-9
        dx, dz = x - A[:, 0], z - A[:, 2]
        u = np.where(ok, (dx * E2[:, 2] - dz * E2[:, 0]) / np.where(ok, det, 1), -1)
        v = np.where(ok, (E1[:, 0] * dz - E1[:, 2] * dx) / np.where(ok, det, 1), -1)
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1)
        hs_alle = (A[:, 1] + u * E1[:, 1] + v * E2[:, 1])[hit]
        hs = hs_alle[(hs_alle <= y - basis + ueber) & (hs_alle >= y - basis - unter)]
        if modell is not None:                      # model with its foot on the floor: lift and lower
            oben = y - basis + ueber if basis <= 0.5 else y + 3.0   # tall foot (grapes 4.06): origin may sit in the floor
            hs = hs_alle[(hs_alle <= oben) & (hs_alle >= y - basis - STEH_TIEF)]
            if len(hs):
                soll = float(hs.max()) + basis
                if abs(y - soll) > 0.2:
                    o = dict(o, pos=[x, round(soll, 3), z])
                    n += 1
        elif len(hs):
            soll = float(hs.max()) + basis
            if y < soll - 0.2:
                o = dict(o, pos=[x, round(soll, 3), z])
                n += 1
        out.append(o)
    if n:
        print(f"Objekte auf den Boden gehoben: {n}")
    return out


# A2 (GameCube test 15.12., user: power objects only work from the slot's own region): a power object 0x820-0x825
# takes its model from the slot list of the stage archive (layout +8 = slot, see POWER_TYPES); groups copied in from
# other stages worked on the GC only partly or not at all (Windfall / Toad's / Hyrule / Mushroom Gorge barrels from
# Splash Canyon, SEGA: Night Chase lanterns 0x824 v3 landed on a Carnival 0x820 slot -> crash). Rule:
#  * kept: (type, slot) as in the base stage's original layout; or a non-barrel type the base lacks (its groups are
#    copied in behind - Sunset's Night Chase cars, GC ok)
#  * everything else becomes the region's standard power object below (most common in the original, measured
#    15.12. work/fassfix_test/power_liste.py; SEGA Carnival: 0x820 slot 4 like Termina, GC ok), standing on the
#    floor like in the original (median height above the floor, power_hoehe.py)
#  * route field "power_slot" (editor placeholder, later): that slot of the region, clamped to the existing ones
# (type, slot, par, height above the floor) per base stage 1-16
POWER_STANDARD = {1: (0x824, 0, (0, 0, 0), 0.10), 2: (0x822, 0, (0, 1, 0), 1.55), 3: (0x824, 0, (0, 1, 0), 1.56),
                  4: (0x822, 0, (0, 4, 0), 2.08), 5: (0x824, 1, (0, 0, 0), 5.27), 6: (0x824, 2, (0, 6, 0), -0.07),
                  7: (0x824, 0, (0, 0, 0), -0.18), 8: (0x820, 4, (2, 0, 0), 0.0), 9: (0x824, 1, (0, 6, 0), 0.0),
                  10: (0x822, 0, (0, 1, 0), 1.55), 11: (0x824, 0, (0, 1, 0), 1.50), 12: (0x822, 0, (0, 0, 0), 0.0),
                  13: (0x824, 1, (0, 0, 0), 4.40), 14: (0x824, 2, (0, 6, 0), -0.06), 15: (0x824, 0, (0, 0, 0), 0.0),
                  16: (0x822, 0, (0, 0, 0), 1.58)}
POWER_HOEHE_QUELLE = {(2, 0x822, 0): 1.55}       # copied barrels: height above the floor in their source stage


def _power_info(st):
    """-> (slot types in archive order, {(type, slot): first layout index of that type with this slot})"""
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(st)))
    slots = [g["id"] for g in groups if g["id"] in POWER_TYPES]
    b, nb = _layout_of_stage(st)
    erst = {}
    seen = {}
    for i in range(nb):
        t = struct.unpack_from(">H", b, 8 + 48 * i)[0]
        if t in POWER_TYPES:
            k = seen.get(t, 0)
            seen[t] = k + 1
            v = struct.unpack_from(">I", b, 8 + 48 * i + 8)[0]
            erst.setdefault((t, v), k)                # template index = position among the entries of this type
    return slots, erst


def power_objects_for_base(objs, base, src=None):
    """route objects -> objects for this base stage (rule above). src: track folder (floor for moved objects)."""
    try:
        st = int(os.path.basename(os.path.normpath(str(base))).rstrip("MV") or 0)
    except ValueError:
        return objs
    if st not in POWER_STANDARD:
        return objs
    slots, erst = _power_info(st)
    std_t, std_v, std_par, std_h = POWER_STANDARD[st]
    boden = None
    out, n_neu, n_klemm = [], 0, 0
    for o in objs:
        t = o.get("type")
        if t not in POWER_TYPES:
            out.append(o)
            continue
        v = int(o.get("variant", 0))
        if "power_slot" in o and slots:               # editor placeholder: a slot of this region
            k = max(0, min(int(o["power_slot"]), len(slots) - 1))
            n_klemm += k != int(o["power_slot"])
            tt = slots[k] if slots[k] in (0x820, 0x822, 0x823) else 0x824
            o = {kk: vv for kk, vv in o.items() if kk not in ("src", "template")}
            o.update(type=tt, variant=k)
            if (tt, k) in erst:
                o["template"] = erst[(tt, k)]
            out.append(o)
            continue
        if (t, v) in erst and v < len(slots):         # as in the original of this stage
            out.append(o)
            continue
        if o.get("src") and t not in slots and t not in (0x822, 0x823):    # copied model, own slot behind
            out.append(o)
            continue
        q = {kk: vv for kk, vv in o.items() if kk not in ("src", "par", "template", "variant")}
        q.update(type=std_t, variant=std_v, par=list(std_par), template=erst.get((std_t, std_v), 0))
        x, y, z = (float(c) for c in o["pos"])
        fy = None
        if src:
            if boden is None:
                boden = _RampenLevel(src)
            sc = float(json.load(open(os.path.join(src, "route.json"))).get("scale") or 7)
            g = boden.ground_at((x * sc, y * sc, z * sc), 3 * sc, 40 * sc)
            fy = g / sc if g is not None else None
        if fy is None:
            fy = y - POWER_HOEHE_QUELLE.get((o.get("src"), t, v), 0.0)
        q["pos"] = [x, round(fy + std_h, 3), z]
        out.append(q)
        n_neu += 1
    if n_neu or n_klemm:
        print("Power-Objekte: %d auf das Standardobjekt der Stufe %d (%s Slot %d) gesetzt, %d Slots geklemmt"
              % (n_neu, st, hex(std_t), std_v, n_klemm))
    return out


def export(with_model=True, src=None, base=None, out=None, loop=False):
    """src: strecken/<track> (level.bin/json, tex, route.json), base: original stage archive whose
    groups are reused, out: target archive. loop=True: ordinary laps (no sections, no return line)."""
    global SRC, BASE, OUT
    SRC, BASE, OUT = src or SRC, base or BASE, out or OUT
    _b = os.path.basename(os.path.normpath(BASE))
    STUFE_BASIS[0] = int(_b) if _b.isdigit() else None
    meta, tris, flags = load_level()
    route = json.load(open(os.path.join(SRC, "route.json")))
    route["rail_paths"], _neu = schienen_frisch(route)
    if _neu:
        print("Schienen aus route.rails neu berechnet: %s" % _neu)
    route["objects"] = power_objects_for_base(route.get("objects", []), BASE, SRC)
    sc = route.get("scale", 7)
    corr = Corridor(route, sc)
    corr.loop = loop                             # _free_edges: lap end instead of the start run-up
    if os.environ.get("OC_WELTENTEILE_AUS"):         # 16.12. test only (Oasis holes: missing part or culling?)
        areas = weltenteile.Areas(corr, dict(route, weltenteile=dict(route.get("weltenteile") or {}, aus=True)), sc, loop=loop)
    else:
        areas = weltenteile.Areas(corr, route, sc, loop=loop)
    global LEISTUNGSTEST
    LEISTUNGSTEST = route.get("leistungstest") or {}
    global CUR_ROUTE, ORIGINAL_KOLLISION
    CUR_ROUTE = route
    ORIGINAL_KOLLISION = bool(route.get("kollision_original"))
    # fork roads count like shortcuts for the collision (floor along them, corridor walls open where they
    # branch off / join) - without that they had no floor and were closed off (found 2026-12-02)
    coll_short = kollision_abkuerzungen(route, corr, sc)
    meshes, nf, nw = build_collision(tris, flags, corr, sc, shortcuts=coll_short)
    close_seams(meshes, corr, route, sc)
    global FLOOR_GAPS
    FLOOR_GAPS = len(floor_check(meshes, corr, route, sc))
    if route.get("ramp_kickers"):                   # editor ramps become kicker surfaces (type 5)
        vorn = rampen_vorn(SRC, route)
        meshes += ramp_kickers(route.get("ramps", []), corr, sc, vorn)
        nv_ = [e for e in vorn if e["neu"] is not None and e["neu"] < e["alt"] - 1e-6]
        if nv_:
            print("Rampen versenkt: %d von %d, Vorderkante im Mittel %.2f tiefer" % (
                len(nv_), len(vorn), sum(e["alt"] - e["neu"] for e in nv_) / len(nv_)))
    else:
        meshes += kickers(corr, [d / sc for d in route.get("kickers", [])])
    # extra collision surfaces from route.json (Mementos card 2026-12-12: offroad patches under the shadows that
    # slow the riders down). "kollision_zusatz": [{"typ", "untertyp", "kind", "tris": [[[x,y,z]x3], ...]}] in
    # level units like the map triangles (divided by the scale, no LIFT), normals as given.
    zusatz = 0
    for e in route.get("kollision_zusatz") or []:
        ts = [tuple(tuple(float(v) / sc for v in p) for p in t) for t in e.get("tris") or []]
        if ts:
            meshes += grid_meshes(ts, (int(e["typ"]) << 16) | int(e.get("untertyp", 0)), kind=int(e.get("kind", 0)))
            zusatz += len(ts)
    if zusatz:
        print(f"Kollision zusätzlich: {zusatz} Dreiecke aus route.kollision_zusatz")
    # route "auto_waende" (2026-12-13, plan_auto_waende_kollision.md B3, set by tools/kollision_luecken.py --setzen):
    # invisible straight walls a -> b (route units like points; foot height = a/b y), from "unten" below to "oben"
    # above the foot (Riders units), double-sided; entries with "aus": true are switched off (editor layer)
    aw = []
    for e in route.get("auto_waende") or []:
        if e.get("aus"):
            continue
        a_ = [float(v) / sc for v in e["a"]]
        b_ = [float(v) / sc for v in e["b"]]
        lo0, hi0 = (a_[0], a_[1] - float(e.get("unten", 3)), a_[2]), (a_[0], a_[1] + float(e.get("oben", 8)), a_[2])
        lo1, hi1 = (b_[0], b_[1] - float(e.get("unten", 3)), b_[2]), (b_[0], b_[1] + float(e.get("oben", 8)), b_[2])
        aw += [(lo0, lo1, hi1), (lo0, hi1, hi0), (lo0, hi1, lo1), (lo0, hi0, hi1)]
    if aw:
        meshes += grid_meshes(aw, 1 << 16)
        print(f"Auto-Wände: {len(aw) // 4} Wände ({len(aw)} Dreiecke) aus route.auto_waende")
    coll = collision.write(meshes)
    course, length, ai_course = build_course(corr, loop)
    # 13.12.: route field "ki_linie": "kurslinie" decides (a recipe builds the same in any folder); the folder
    # name list stays only as a fallback for old copies
    if ai_course is None or os.environ.get("KI_LINIE_AUS") or (CUR_ROUTE or {}).get("ki_linie") == "kurslinie" \
            or os.path.basename(os.path.normpath(SRC)) in KI_LINIE_ALT:
        ai_course = course
        print("KI-Linie = Kurslinie (wie bisher)")
    a, b = corr.p[0], corr.p[1]
    heading = math.degrees(math.atan2(b[0] - a[0], b[2] - a[2]))
    # path rides: drawn in the editor + every ramp in front of an obstacle (the game has
    # no custom ramps yet, rides are known to work)
    conv = [] if route.get("ramp_kickers") else rampen_zu_fahrten(SRC)
    rides = rides_mod.from_route(dict(route, rides=list(route.get("rides", [])) + conv))
    rides += schienen_zu_fahrten(route, rides)
    meshes = meshes + narrow_bands(meshes, corr)
    coll = collision.write(meshes)
    dump_collision(meshes, sc)
    # 17.12. night (user: "Wenn man eine Sache baut, soll die auch exakt so im Spiel landen."): the automatic ring
    # correction (flugkorrektur.ringe_korrigieren) and the automatic ring chains for fly ramps (flugringe_auto) are
    # gone - the export takes the rings of route.json as they are. The rings the old export made for the release
    # tracks were written back once (route objects "fest"/"fest_dreh", corridors in route "flugwege").
    import flugkorrektur
    if True:
        # ring par at least like the originals (par1 0.8 was never hit in Dolphin, 1.0 is; route.json keeps its par)
        for o in route["objects"]:
            if o.get("type") == DASHRING:
                q = list(o.get("par") or [0.0, 0.0, 0.0]) + [0.0] * 3
                o["par"] = [max(float(q[0]), flugkorrektur.RING_PAR_MIN[0]), max(float(q[1]), flugkorrektur.RING_PAR_MIN[1]), float(q[2])]
    route["objects"] = objekte_auf_boden(route.get("objects", []), meshes)
    if os.environ.get("KI_ABZWEIGE") and ai_course is not course:   # repair 16.12.: AI branches from the corrected rings
        route["_ki_ringe_korr"] = True
        try:
            _c2, _l2, _ai2 = build_course(corr, loop)
        finally:
            route.pop("_ki_ringe_korr", None)
        if _ai2:
            ai_course = _ai2
            print("KI-Linie nach der Ringkorrektur neu gebaut")
    global COLL_TRIS
    COLL_TRIS = sum(len(m["tris"]) for m in meshes)
    if COLL_TRIS > 5000:
        print(f"WARNUNG: {COLL_TRIS} Kollisionsdreiecke (Originale 2.000-4.000)")
    # route "luecken_fahrten": false (second set, Sunshine / Zelda 2026-12-06): drops from roofs / cliffs land on
    # real ground - no automatic path rides there (user: "zu viele Pfadfahrten")
    gaps = gap_rides(meshes, corr, rides) if route.get("luecken_fahrten", True) else []
    rides += gaps
    print(f"rides: {len(route.get('rides', []))} drawn + {len(conv)} from ramps + {len(gaps)} over gaps")
    secs = [d / sc for d in route.get("sections", [])]
    print(f"collision: {nf} floor + {nw} wall triangles in {len(meshes)} meshes ({len(coll)} bytes)")
    print(f"course: {len(corr.p)} points, {length:.0f} units; start {tuple(round(v, 1) for v in a)} heading {heading:.1f}")
    triggers = {}
    model = None
    rw_files = None
    if with_model and rundenwechsel.aktiv(route):
        # Rundenwechsel (WISSEN 10.28): map groups 0x67 / 0x6C as Digital Dimension has them, no 0xA7 chunks
        _bg, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", "8"))
        _tpl = gno.read_templates(next(g for g in _bg if g["id"] == 0xA7)["files"][0])
        _mt = route.get("max_tex")
        _keile = rampen_keile(route.get("ramps", []), sc, rampen_vorn(SRC, route)) if route.get("ramp_kickers") else None
        rw_files = rundenwechsel.karten(SRC, route, sc, _tpl, -SINK * 2, COLOR_GAIN, MAX_TEX,
                                        int(_mt) ** 2 if _mt else None, keile=_keile,
                                        schienen=[r["pts"] for r in route.get("rail_paths") or []])
    elif with_model:
        # material templates always from SEGA Carnival (stage 8): known to load in any stage slot
        base_groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", "8"))
        a7 = next(g for g in base_groups if g["id"] == 0xA7)
        tpl = gno.read_templates(a7["files"][0])
        own_a7 = a7_template(BASE)
        tex_limit = struct.unpack_from(">H", own_a7["files"][-1], 0)[0]   # textures the slot holds
        models, tex_archive, ntex = build_model(corr, sc, tpl, tex_limit, areas=areas,
                                               n_slots=(len(own_a7["files"]) - 1) // 3)
        write_area_info(areas, sc, route)
        model = (models, tex_archive, tiny_model(tpl, -SINK * 2), list(LAST_ALWAYS_MODELS) if areas is not None and not areas.off else [])
        print(f"model: {sum(1 for m in models if m)} chunks, {sum(len(m) for m in models if m)} bytes, "
              f"{ntex} textures ({len(tex_archive)} bytes)")
    for suffix in ("", "M", "V"):
        groups, comp = paths.load_stage(BASE + suffix)
        # sky_stage = the base stage itself (14.12., V4 swap: a track keeps its old sky on its old region) ->
        # keep the base's own group in place, the archive stays bit-identical to an export without sky_stage
        eigen_himmel = route.get("sky_stage") and os.path.basename(os.path.normpath(BASE)) == str(route["sky_stage"])
        if route.get("sky_stage") and route.get("sky_replace") and not eigen_himmel:
            groups = [g for g in groups if g["id"] != 0x82]     # base stage's own sky replaced (Green Cave: cave ceiling)
        if route.get("sky_stage") and not any(g["id"] == 0x82 for g in groups):
            # stages without a sky (Egg Factory is indoors) get the sky dome group of another stage
            src_groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(route["sky_stage"])))
            sky = next((g for g in src_groups if g["id"] == 0x82), None)
            if sky:
                k = next((i for i, g in enumerate(groups) if g["id"] > 0x82), len(groups))
                groups.insert(k, {"id": 0x82, "first": 0, "files": list(sky["files"])})
                print(f"sky: group 0x82 copied from stage {route['sky_stage']}")
        if model and not any(g["id"] == 0xA7 for g in groups):
            # single-model map (0x64-0x67) -> chunked map group 0xA7 in its place
            k = next((i for i, g in enumerate(groups) if 0x64 <= g["id"] <= 0x69), 0)
            groups = [g for g in groups if not 0x64 <= g["id"] <= 0x69]
            groups.insert(k, {"id": 0xA7, "first": 0, "files": list(own_a7["files"])})
            print("map: single model replaced by chunk group 0xA7 (template", len(own_a7["files"]), "files)")
        area_chunks = bool(model and model[3]) or bool(model and areas is not None and not areas.off)
        if model and area_chunks and model[3] and not any(g["id"] == 0xA5 for g in groups):
            # Weltenteile: always-visible parts need group 0xA5 (chunk type 0 = always drawn)
            k = next(i for i, g in enumerate(groups) if g["id"] in (0xA6, 0xA7))
            groups.insert(k, {"id": 0xA5, "first": 0, "files": [b"", b"", b""]})
            print("map: group 0xA5 added for the always-visible parts")
        for g in groups:
            gid = g["id"]
            if model and gid == 0xA7:
                # slots of 3 files (model, motion, material motion) + texture archive last;
                # every model slot must hold a model (GetSet_Map reads it unconditionally)
                models, tex_archive, _tiny = model[:3]
                if area_chunks:
                    # one chunk per area: chunk i gets the letter 'A' + i from the game
                    n_other = sum(len(h["files"]) // 3 for h in groups if h["id"] == 0xA6) + max(1, len(model[3]))
                    if len(models) + n_other > MAX_DIV_CHUNKS:
                        raise ValueError(f"zu viele Kartenstücke: {len(models)} Bereiche + {n_other} (Spiel: höchstens {MAX_DIV_CHUNKS})")
                    g["files"] = [b""] * (3 * len(models) + 1)
                files = [b""] * len(g["files"])
                for i in range((len(files) - 1) // 3):
                    files[3 * i] = (models[i] if i < len(models) else None) or _tiny
                    if i < len(models) and models[i] and route.get("uv_scroll"):
                        files[3 * i] = allow_tex_anim(files[3 * i], tex_archive, route["uv_scroll"])
                        files[3 * i + 2] = uv_scroll_anim(models[i], tex_archive, route["uv_scroll"]) or b""
                files[-1] = tex_archive
                g["files"] = files
                continue
            if model and gid == 0xA5 and model[3]:  # Weltenteile: always-visible parts (always drawn)
                files = []
                for m in model[3]:
                    f0, f2 = m, b""
                    if route.get("uv_scroll"):
                        f0 = allow_tex_anim(m, model[1], route["uv_scroll"])
                        f2 = uv_scroll_anim(m, model[1], route["uv_scroll"]) or b""
                    files += [f0, b"", f2]
                g["files"] = files
                continue
            if model and gid in (0xA5, 0xA6):       # other map chunk groups: placeholders only
                files = [b""] * len(g["files"])
                for i in range(0, len(files), 3):
                    files[i] = model[2]
                g["files"] = files
                continue
            if gid == 0x71:
                g["files"] = [coll] + [dummy_collision() for _ in g["files"][1:]]
            elif gid == 0x72:
                g["files"] = [dummy_collision() for _ in g["files"]]
            elif gid == 0xD2:
                g["files"] = [course]
            elif gid == 0xDC:                        # AI line: middle of the real road (build_ai_line)
                g["files"] = [ai_course]
            elif gid == 0x131:
                POWER_SHIFT.clear()
                POWER_SHIFT.update(power_shift(groups, route.get("objects", ())))
                if POWER_SHIFT:
                    print("power slots: " + ", ".join("%#x +%d" % kv for kv in sorted(POWER_SHIFT.items())))
                # objects: always active again, as before the Weltenteile (user test 2026-12-05:
                # "Bisher haben die Objekte funktioniert, erst seit den Weltteilen nicht mehr") -
                # one object portal box 'A' around everything, every object letter 'A'
                g["files"] = build_layout(g["files"], a, heading, route.get("objects", ()), None,
                                          letter=rundenwechsel.BUCHSTABE if rundenwechsel.aktiv(route) else None)
                g["files"] = nebel_licht(g["files"], route, suffix)      # fog / light per track (14.12.)
            elif gid == 0x12D:
                # 15.12. (Mementos 7-4, read live): with the lap switch the game took gpsObjPortal from this file
                # ('A' box -> gsaObjPortalType A,A,A), every object has letter 'B' -> rings, item boxes, dash rings
                # and shadows invisible. Same 'B' box (letters A..C) as the map portal file -> types C,B,A
                g["files"] = [portal_all() if rundenwechsel.aktiv(route) else visibility_boxes(None)]
            elif gid == 0x82 and g["files"] and g["files"][0][:4] == b"NGIF":
                g["files"] = [fit_sky(g["files"][0], corr)] + g["files"][1:]
                if route.get("sky") == "abend" and len(g["files"]) > 1:
                    g["files"][1] = evening_sky(g["files"][1])
                elif route.get("sky") == "nacht" and len(g["files"]) > 1:
                    g["files"][1] = night_sky(g["files"][1])
                elif route.get("sky") == "sturm" and len(g["files"]) > 1:
                    g["files"][1] = storm_sky(g["files"][1])
                elif route.get("sky") == "daten" and len(g["files"]) > 1:
                    g["files"][1] = data_sky(g["files"][1])
            elif gid == 0xCA and route.get("rail_paths"):
                g["files"] = [rail_paths(route["rail_paths"])]
            elif gid in (0xC8, 0xC9, 0xCA, 0xCB, 0xCC):
                g["files"] = [empty_paths()]
        if rw_files:
            ids = [g["id"] for g in groups]
            if ids.count(0x67) != 1 or ids.count(0x6C) != 2:
                raise ValueError("Rundenwechsel braucht als Basis Digital Dimension (eine 0x67- und zwei 0x6C-Gruppen)")
            k6c = 0
            for g in groups:
                if g["id"] == 0x67:
                    g["files"] = list(rw_files[0x67])
                elif g["id"] == 0x6C:
                    g["files"] = list(rw_files[0x6C][k6c])
                    k6c += 1
                elif g["id"] == 0x71:
                    g["files"] = rundenwechsel.zone(route, corr, g["files"])
            print("rundenwechsel: 0x67 + 2x 0x6C + Zone Typ 12 geschrieben")
        # map portals (0x78 / 0x79): only the chunks whose letter is the camera's portal box letter
        # or its neighbour are drawn (verified live in Dolphin). Removing them is not possible:
        # Metal City calls GetPortal without a null check (crash). One box 'B' around everything
        # with letters A..C draws chunks A, B and C - the course always has N_CHUNKS = 3.
        have = {g["id"] for g in groups}
        hat_power = bool(have & set(POWER_TYPES))
        for o in route.get("objects", ()):
            if o["type"] in POWER_TYPES and hat_power and not o.get("src"):
                continue                     # A2: region power object, its slot is one of the base's groups
            if o["type"] not in have:
                src_groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(o.get("src", 9))))
                # ALL groups with this id, in their order: Night Chase has three 0x824 groups
                # (one model per variant 1..3 + debris); copying only the first gave every
                # barrier the small variant-1 model (2026-12-02)
                srcs = [g for g in src_groups if g["id"] == o["type"]]
                for src in srcs:
                    groups.append({"id": src["id"], "first": 0, "files": list(src["files"])})
                if srcs:
                    have.add(o["type"])
                    print(f"object models {o['type']:#x} copied from stage {o.get('src', 9)} ({len(srcs)} groups)")
        if route.get("model_swaps"):                 # other looks for objects (tools/object_swap.py)
            import object_swap
            object_swap.apply(groups, route["model_swaps"])
        for g in groups:
            if g["id"] in (0x78, 0x79):
                # Weltenteile: camera boxes with the area letters (nodes only use the main set,
                # so the same boxes in every file are harmless)
                g["files"] = [areas.portal_file() if model else portal_all() for _ in g["files"]]
        dst = OUT + suffix
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        paths.save_stage(dst, groups, comp)
        if rides:
            triggers = rides_mod.add_rides(dst, dst, rides)
        print("wrote", os.path.relpath(dst, ROOT))
    # section boundaries (course distance, Riders units): editor sections + just before the goal
    # three "laps" = three goal calls; without editor sections the route is split in thirds
    if loop:
        return {"sections": None, "rides": triggers, "length": length}
    inner = [d for d in secs if 0 < d < length - 20]
    if len(inner) != 2:
        inner = [length / 3, 2 * length / 3]
    bounds = inner + [length - 10.0]
    return {"sections": bounds, "rides": triggers, "length": length}


if __name__ == "__main__":
    info = export("--no-model" not in sys.argv)
    print(json.dumps({k: v for k, v in info.items() if k != "rides"}), len(info["rides"]), "rides")
