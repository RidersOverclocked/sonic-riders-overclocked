"""Storm Temple (Babylon Garden region, third track): Babylon Garden's floating palace fortress in
the storm with its big ring; inside, the temple shows it is an ancient spaceship (Astral Babylon).
Lap = lying 8 (user 2026-12-02: "wie eine Fliege").

    python tools/build_storm.py

  * Außenring (left loop): the fortress ring - wide stone deck with gold edge and blue light line,
    spokes to a hub, an open rubble field (no road, fallen pillars / dome pieces as obstacles);
  * Tempel (the knot): upper pass = throne room (ornament walls, glowing glyphs, star map in the
    big dome, control consoles), lower pass = engine room (circuit walls, glowing conduits, engine
    cores, bulkhead gates) - they cross one above the other;
  * Windhose (right loop): a tornado (cloud funnel) carries the riders up a spiral (path ride) to
    the minarets, palace gardens (hedges, trees, pools) lead back down;
  * everything floats: a cloud sea far below kills (flag 4), purple lightning strikes the
    minarets' rods; Babylon Garden's own storm sky stays;
  * shortcuts balanced over a Grand Prix (fly short, speed / power longer); power = rows of Babylon
    Garden breakables (0x824 v2) + groups along the road; air stations, air boxes, trick ramps.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402
import build_moonlit as bm  # noqa: E402
import design_tracks as dt  # noqa: E402
import export_seaside as es  # noqa: E402
import sunset_extras as se  # noqa: E402
from build_moonlit import Mesh, dense, frames, nearest  # noqa: E402
from build_oasis import box, emblem  # noqa: E402

NAME = "storm_temple"
TRACK = NAME + "_bau"
DIR = os.path.join(bk.LIB, TRACK)
SC = dt.SCALE
BG = "original_06_babylon_garden/tex/"


def t_(name):
    return {"name": name, "url": BG + name + ".png"}


TEX = {   # solid (collision where flagged)
    "deck": t_("GRA_JM00002"), "edge": t_("GRA_SK00031"), "ringtop": t_("GRA_BB00000"), "floor": t_("obj_floor_01"),
    "wall": t_("SUB_gtwall4"), "wall2": t_("SUB_gtwall5"), "arch": t_("GRA_KB00021"), "sand": t_("GRA_KB00030"),
    "tile": t_("SUB_ti51"), "tile2": t_("SUB_ti42"), "gold": t_("GRA_SK00030"), "pole": t_("obj_pole_01"),
    "met": t_("SUB_met"), "girder": t_("GRA_HS00007"), "rock": t_("GRA_IW00000"), "rubble": t_("GRA_JM00005"),
    "circuit": t_("GRA_CR00002"),
}
GLOWTEX = {   # deco, not tinted (they glow)
    "cyan": t_("GRA_HK00002"), "capsule": t_("GRA_MK00011"), "panel": t_("GRA_JM00040"), "stars": t_("GRA_MK00006"),
    "glyph": t_("GRA_MK00002"), "thunder": {"name": "tx_blitz", "url": TRACK + "/blitz.png"},
}
DECOTEX = {
    "hedge": t_("GRA_KS00004"), "hedge2": t_("GRA_KS00007"), "crown": t_("GRA_KI00002"), "ivy": t_("SUB_twgivy"),
    "cloud": t_("GRA_KM00001"), "water": t_("GRA_CR00001"), "cloud2": t_("GRA_kr00001"),
}
DEADTEX = {"sea": t_("GRA_EN0005")}
ALL = {**TEX, **GLOWTEX, **DECOTEX, **DEADTEX}
ROAD_TEX = [TEX["deck"], t_("GRA_JM00026"), TEX["floor"]]
SOLID, DECO, DEADLY = list(TEX), list(GLOWTEX) + list(DECOTEX), list(DEADTEX)

ROAD_HALF = dt.ROAD_W / 2 / SC
HALL_HALF = 40.0
HA, HB = 52.0, 60.0               # throne room / engine room wall height (engine room roof stays below the throne room deck)
ITEM_H = 0.0
POWER = 0x824                     # Babylon Garden breakable, variant 2 (as the 74 in the original), par [0, 6, 0]
PIT = 0x82A
GLOW = [255, 255, 255, 255]
STORM_DIM = [112, 112, 132, 255]


def bolt_texture():
    """Babylon Garden's lightning (black background, drawn additively in the original) -> own copy
    with alpha from the brightness, so it is a cut-out in our export (otherwise black boxes)"""
    from PIL import Image
    im = np.asarray(Image.open(os.path.join(bk.LIB, BG + "thunder.png")).convert("RGB")).astype(np.float32)
    lum = im.max(-1)
    a = np.clip((lum - 40) * 2.2, 0, 255)
    rgb = np.clip(im * 1.25 + 20, 0, 255)
    Image.fromarray(np.dstack([rgb, a]).astype(np.uint8), "RGBA").save(os.path.join(DIR, "blitz.png"))


def course():
    route = json.load(open(os.path.join(DIR, "route.json")))
    P = np.array([q["p"] for q in route["points"]], float)
    P[:, 1] -= dt.LIFT
    P /= SC
    spec = dt.TRACKS[NAME]
    f = 1.0
    for _ in range(4):
        C = dt.expand(dt.scaled(spec["pts"], f))
        Q, parts = dt.closed_spline(C, dt.STEP)
        f_used = f
        f *= spec.get("lap", dt.LAP_TARGET) / (len(Q) * dt.STEP / SC)
    return route, P, np.array(parts[:len(P)]), f_used


def road_skip(Plevel, parts):
    return np.zeros(len(Plevel), bool)


def runs_of(idx):
    runs, cur = [], []
    for i in idx:
        if cur and i != cur[-1] + 1:
            runs.append(cur)
            cur = []
        cur.append(i)
    if cur:
        runs.append(cur)
    return runs


def main():
    spec = dt.TRACKS[NAME]
    spec["road_tex"] = ROAD_TEX
    spec["road_skip"] = road_skip
    dt.write_track(NAME, spec, fresh=False)
    route, P, parts, f_used = course()
    bolt_texture()
    n = len(P)
    for o in route.get("open", []):               # rubble field: collision corridor as wide as the field
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            route["points"][i]["wl"] = route["points"][i]["wr"] = round(max(30.0, o["half"][k] / SC + 4), 1)
    corr = es.Corridor(route, SC)
    total_r = corr.cum[-1]
    rng = np.random.default_rng(6)
    F, S = frames(P)
    plan = json.load(open(os.path.join(DIR, "bauplan.json"), encoding="utf-8"))
    pieces, placed = plan["pieces"], plan["placed"]
    Dd = np.arange(0, total_r, 5.0)
    R = np.array([es._route_at(corr, x) for x in Dd])

    def at(dd):
        return np.array(es._route_at(corr, dd % total_r))

    def frame(dd):
        p, q = at(dd), at(dd + 6)
        f = q - p
        f[1] = 0
        f /= np.linalg.norm(f) + 1e-9
        return p, f, np.array([f[2], 0, -f[0]])

    def course_d(q, near_y=None):
        d = np.linalg.norm(R[:, [0, 2]] - np.asarray(q)[[0, 2]], axis=1)
        if near_y is not None:
            d = d + np.abs(R[:, 1] - near_y) * 3
        return float(Dd[np.argmin(d)])

    def heading(f):
        return math.degrees(math.atan2(f[0], f[2]))

    def turn(d0, d1):
        return abs((heading(frame(d1)[1]) - heading(frame(d0)[1]) + 180) % 360 - 180)

    # zones
    hx = next(w for w in spec["pts"] if "helix" in w)
    cx_, cz_, rad_, _turns, _rise = hx["helix"]
    sp_c = np.array([cx_ * f_used, 0.0, cz_ * f_used])
    sp_r = rad_ * f_used
    spiral = [i for i in range(n) if math.hypot(P[i][0] - sp_c[0], P[i][2] - sp_c[2]) < sp_r * 1.2 and parts[i] == 1]
    spiral = list(range(spiral[0], spiral[-1] + 1)) if spiral else []
    temple = [i for i in range(n) if parts[i] == 2]
    halls = runs_of(temple)
    if len(halls) > 2 and halls[0][0] == 0 and halls[-1][-1] == n - 1:
        halls = [halls[-1] + halls[0]] + halls[1:-1]
    halls.sort(key=lambda r_: -np.mean(P[r_][:, 1]))            # [throne room (upper), engine room (lower)]
    ring = [i for i in range(n) if parts[i] == 0]
    gardens = [i for i in range(n) if parts[i] == 1 and (not spiral or i > spiral[-1])]
    opens = route.get("open", [])
    forks = [np.array(fk["pts"], float) / SC for fk in route.get("forks", [])]
    centre = P[halls[0][len(halls[0]) // 2]].copy() if halls else P[0].copy()
    print(f"Spirale {len(spiral)} Punkte (Radius {sp_r:.0f}), Hallen {[len(h_) for h_ in halls]}, Ring {len(ring)}, Gärten {len(gardens)}")

    placed[:] = [p_ for p_ in placed if p_["piece"] == "fahrbahn"]
    solid = Mesh([ALL[k]["name"] for k in SOLID])
    deco = Mesh([ALL[k]["name"] for k in DECO])
    deadly = Mesh([ALL[k]["name"] for k in DEADLY])
    T_ = lambda k: ALL[k]["name"]                       # noqa: E731

    # 1. shortcuts: speed = rails, fly = ring chains, power = floating stone roads with breakables
    drafts = [dict(s, pts=(np.array(s["pts"], float) / SC).tolist()) for s in route["shortcuts"] if "saved" in s]
    shortcuts, objects, rails, ramps, roads, fly_chains = [], [], [], [], [], []
    for sh in drafts:
        Sp = np.array(sh["pts"], float)
        A, B = Sp[0], Sp[-1]
        if sh["type"] == "speed":
            pts = dense(Sp, 2.0, closed=False)
            k = np.arange(len(pts))
            w = np.minimum(np.clip(k / 15, 0, 1), np.clip((len(pts) - 1 - k) / 15, 0, 1))
            pts[:, 1] = pts[:, 1] + 1.0 + 6.0 * w
            rails.append({"pts": pts.tolist(), "speed": 240})
            shortcuts.append({"type": "speed", "pts": pts.tolist(), "half_width": 6})
        elif sh["type"] == "fly":
            p, f, _s = frame(course_d(A, A[1]))
            chain = [p + f * x + [0, hh, 0] for x, hh in se.fly_start_rings()]   # measured flight path (flugbahn.json)
            P3 = chain[-1]
            k_end = int(np.argmin(np.linalg.norm(Sp[:, [0, 2]] - P3[[0, 2]], axis=1)))
            line = dense(np.vstack([[P3], Sp[max(k_end + 1, len(Sp) // 6):]]), 2.0, closed=False)
            line[:, 1] = np.interp(np.arange(len(line)), [0, len(line) - 1], [P3[1], B[1] + 8]) + 8 * np.sin(np.linspace(0, math.pi, len(line)))
            cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
            nn = max(3, int(round(cl[-1] / 45.0)))
            for kk in range(1, nn + 1):
                chain.append(np.array([np.interp(cl[-1] * kk / nn, cl, line[:, c]) for c in range(3)]))
            fly_chains.append((p, f, chain))
            shortcuts.append({"type": "fly", "pts": [A.tolist(), B.tolist()], "half_width": 14})
        else:
            seg = dense(Sp, 2.0, closed=False)
            d0, d1 = course_d(seg[0], seg[0][1]), course_d(seg[-1], seg[-1][1])
            pre = [at(d0 - x) for x in np.arange(24.0, 0.0, -2.0)]
            post = [at(d1 + x) for x in np.arange(2.0, 24.1, 2.0)]
            seg = np.vstack([pre, seg, post])
            seg[:, 1] -= 0.05
            roads.append(seg)
            shortcuts.append({"type": "power", "pts": seg[::4].tolist(), "half_width": 16})

    # 2. busy stretches, trick ramps (not on the spiral / in the temple / shortcuts / rubble field)
    def dspan(idx):
        return (course_d(P[idx[0]], P[idx[0]][1]) - 30, course_d(P[idx[-1]], P[idx[-1]][1]) + 40)
    sp_d = dspan(spiral) if spiral else (0, 0)
    busy_sc = [(course_d(np.array(sh["pts"][0]), sh["pts"][0][1]) - 25, course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1]) + 25) for sh in shortcuts]
    busy_sc += [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    busy_sc.append(sp_d)
    busy_sc += [dspan(h_) for h_ in halls if h_[0] != 0 and h_[-1] != n - 1]
    busy_sc += [(0, 80), (total_r - 60, total_r)]
    trick_at = []
    for dd in np.arange(100.0, total_r - 200, 10.0):
        if any(a_ - 20 < dd < b_ + 20 for a_, b_ in busy_sc) or any(abs(dd - x) < 380 for x in trick_at):
            continue
        if any(a_ < dd < b_ for a_, b_ in [dspan(h_) for h_ in halls]):
            continue
        if max(abs(at(dd + x)[1] - at(dd)[1]) for x in range(0, 121, 20)) > 14:
            continue
        if max(turn(dd, dd + x) for x in range(20, 121, 20)) > 24:
            continue
        trick_at.append(dd)
        if len(trick_at) >= 4:
            break
    for k, dd in enumerate(trick_at):
        pr, fr, _ = frame(dd)
        ramps.append({"p": (pr * SC).tolist(), "heading": round(heading(fr), 1), "type": "FF" if k % 2 == 0 else "BF",
                      "auto": True, "id": "trick%d" % k})
    print(f"Trickrampen: {len(trick_at)} bei {[round(x) for x in trick_at]}")

    # helpers ---------------------------------------------------------------------------------
    keep_p = np.concatenate([dense(P, 3.0)] + [dense(f_, 3.0, closed=False) for f_ in forks]
                            + [dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts])
    hall_p = np.concatenate([dense(P[h_], 3.0, closed=False) for h_ in halls]) if halls else np.zeros((0, 3))

    def free_spot(c, r, ylevel=None, yband=40.0):
        dd_ = np.hypot(keep_p[:, 0] - c[0], keep_p[:, 2] - c[2])
        if ylevel is not None:
            dd_ = np.where(np.abs(keep_p[:, 1] - ylevel) < yband, dd_, 1e9)
        if len(hall_p) and np.min(np.hypot(hall_p[:, 0] - c[0], hall_p[:, 2] - c[2])) < r + HALL_HALF - ROAD_HALF + 2:
            return False
        return np.min(dd_) > r

    def tube(mesh, pts, rad, mat, k=6, cols=None, uv_len=8.0):
        pts = np.asarray(pts, float)
        tF, tS = frames(pts, closed=False)
        up = np.cross(tS, tF)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        ring_ = lambda i, a: pts[i] + (tS[i] * math.cos(2 * math.pi * a / k) + up[i] * math.sin(2 * math.pi * a / k)) * rad   # noqa: E731
        for i in range(len(pts) - 1):
            for a in range(k):
                mesh.quad(ring_(i, a), ring_(i + 1, a), ring_(i + 1, a + 1), ring_(i, a + 1), mat, cols=cols,
                          uvs=[(cum[i] / uv_len, a / k), (cum[i + 1] / uv_len, a / k), (cum[i + 1] / uv_len, (a + 1) / k), (cum[i] / uv_len, (a + 1) / k)])

    def revolve(mesh, c, prof, mat, k=12, cols=None, inner=None, utile=4.0):
        """surface of revolution: prof = [(radius, height)] bottom -> top; inner: also the inside (other texture)"""
        for j in range(len(prof) - 1):
            (r0, y0), (r1, y1) = prof[j], prof[j + 1]
            for a in range(k):
                a0, a1 = 2 * math.pi * a / k, 2 * math.pi * (a + 1) / k
                p00 = c + [r0 * math.cos(a0), y0, r0 * math.sin(a0)]
                p01 = c + [r0 * math.cos(a1), y0, r0 * math.sin(a1)]
                p10 = c + [r1 * math.cos(a0), y1, r1 * math.sin(a0)]
                p11 = c + [r1 * math.cos(a1), y1, r1 * math.sin(a1)]
                uv = [(a / k * utile, 1 - j / (len(prof) - 1)), ((a + 1) / k * utile, 1 - j / (len(prof) - 1)),
                      ((a + 1) / k * utile, 1 - (j + 1) / (len(prof) - 1)), (a / k * utile, 1 - (j + 1) / (len(prof) - 1))]
                mesh.quad(p00, p10, p11, p01, mat, cols=cols, uvs=[uv[0], uv[3], uv[2], uv[1]])
                if inner:
                    inner[0].quad(p00, p01, p11, p10, inner[1], cols=[GLOW] * 4, uvs=uv)

    def onion(mesh, c, R_, mat, k=12):
        prof = [(R_, 0), (R_ * 1.15, R_ * 0.35), (R_ * 1.08, R_ * 0.7), (R_ * 0.75, R_ * 1.05), (R_ * 0.35, R_ * 1.35), (R_ * 0.06, R_ * 1.62), (0.0, R_ * 1.75)]
        revolve(mesh, c, prof, mat, k=k)

    def tower(c, R_, h, dome_mat):
        """round palace tower with gold band and onion dome, standing on c"""
        revolve(solid, c, [(R_, 0), (R_, h)], T_("arch"), k=12, utile=6)
        revolve(solid, c + [0, h, 0], [(R_ * 1.08, 0), (R_ * 1.08, 4)], T_("edge"), k=12)
        onion(solid, c + [0, h + 4, 0], R_ * 0.95, dome_mat)

    rods = []

    def minaret(c, h, r=4.5):
        revolve(solid, c, [(r, 0), (r, h)], T_("pole"), k=8, utile=2)
        revolve(solid, c + [0, h * 0.72, 0], [(r * 1.9, 0), (r * 1.9, 2.5)], T_("edge"), k=10)
        onion(solid, c + [0, h, 0], r * 1.3, T_("gold"), k=8)
        tip = c + [0, h + r * 2.3, 0]
        revolve(solid, tip, [(0.5, 0), (0.15, 14)], T_("gold"), k=4)       # lightning rod
        rods.append(tip + [0, 14, 0])

    def deck(idx, half, thick, top=None, edge=True, closed=False):
        """floating stone deck under the road: wider top, gold edge, sides tapering to a keel"""
        pts = dense(P[idx], 3.0, closed=closed)
        dF, dS = frames(pts, closed=closed)
        hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(idx)), half) if np.ndim(half) else np.full(len(pts), half)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        for i in range(len(pts) - 1):
            for sgn in (1, -1):
                o0, o1 = dS[i] * sgn * hw[i], dS[i + 1] * sgn * hw[i + 1]
                r0, r1 = dS[i] * sgn * ROAD_HALF, dS[i + 1] * sgn * ROAD_HALF
                if top and hw[i] > ROAD_HALF + 0.5:                 # deck surface beside the road band
                    q = [pts[i] + r0 + [0, -0.1, 0], pts[i + 1] + r1 + [0, -0.1, 0], pts[i + 1] + o1 + [0, -0.1, 0], pts[i] + o0 + [0, -0.1, 0]]
                    solid.quad(*(q if sgn < 0 else q[::-1]), top, uvs=[(cum[i] / 30, 0), (cum[i + 1] / 30, 0), (cum[i + 1] / 30, 1), (cum[i] / 30, 1)])
                if edge:
                    lq = [pts[i] + o0 * (1 - 1.4 / hw[i]) + [0, 0.05, 0], pts[i + 1] + o1 * (1 - 1.4 / hw[i + 1]) + [0, 0.05, 0],
                          pts[i + 1] + o1 + [0, 0.05, 0], pts[i] + o0 + [0, 0.05, 0]]
                    deco.quad(*(lq if sgn < 0 else lq[::-1]), T_("cyan"), cols=[[140, 200, 255, 255]] * 4, uvs=[(0.5, 0.45), (0.5, 0.55), (0.52, 0.55), (0.52, 0.45)])
                    q = [pts[i] + o0, pts[i + 1] + o1, pts[i + 1] + o1 + [0, -3.5, 0], pts[i] + o0 + [0, -3.5, 0]]
                    solid.quad(*(q if sgn > 0 else q[::-1]), T_("edge"), uvs=[(cum[i] / 12, 0), (cum[i + 1] / 12, 0), (cum[i + 1] / 12, 1), (cum[i] / 12, 1)])
                k0, k1 = dS[i] * sgn * hw[i] * 0.35, dS[i + 1] * sgn * hw[i + 1] * 0.35
                q = [pts[i] + o0 + [0, -3.5, 0], pts[i + 1] + o1 + [0, -3.5, 0], pts[i + 1] + k1 + [0, -thick, 0], pts[i] + k0 + [0, -thick, 0]]
                solid.quad(*(q if sgn > 0 else q[::-1]), T_("deck"), uvs=[(cum[i] / 25, 0), (cum[i + 1] / 25, 0), (cum[i + 1] / 25, 1), (cum[i] / 25, 1)])
            a, b = pts[i] + dS[i] * hw[i] * 0.35 + [0, -thick, 0], pts[i + 1] + dS[i + 1] * hw[i + 1] * 0.35 + [0, -thick, 0]
            c_, d_ = pts[i + 1] - dS[i + 1] * hw[i + 1] * 0.35 + [0, -thick, 0], pts[i] - dS[i] * hw[i] * 0.35 + [0, -thick, 0]
            solid.quad(a, b, c_, d_, T_("deck"))
        return pts, dF, dS, hw

    # 3. decks along the whole course (ring, spiral, gardens, temple), the rubble field top
    open_half = {}
    for o in opens:
        for k, i in enumerate(range(o["ia"], o["ib"] + 1)):
            open_half[i] = o["half"][k] / SC
    halls_set = set(i for h_ in halls for i in h_)
    half = np.array([open_half.get(i, HALL_HALF + 3 if i in halls_set else ROAD_HALF + (12 if parts[i] == 0 else 3 if i in spiral else 14))
                     for i in range(n)])
    deck(list(range(n)), half, 14.0, top=None, closed=True)
    # deck tops beside the road (ring stone / garden tiles / temple floor); the rubble field is all deck
    for run_idx, mat in ((ring, "deck"), (gardens, "deck"), (temple, "floor")):
        for run in runs_of(run_idx):
            if len(run) < 2:
                continue
            pts = dense(P[run], 3.0, closed=False)
            dF, dS = frames(pts, closed=False)
            hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(run)), half[run])
            jo = nearest(pts, P)[1]
            for i in range(len(pts) - 1):
                in_open = jo[i] in open_half and jo[i + 1] in open_half
                for sgn in (1, -1):
                    inner = 0.0 if in_open else ROAD_HALF
                    if hw[i] <= inner + 0.5:
                        continue
                    q = [pts[i] + dS[i] * sgn * inner + [0, -0.1, 0], pts[i + 1] + dS[i + 1] * sgn * inner + [0, -0.1, 0],
                         pts[i + 1] + dS[i + 1] * sgn * hw[i + 1] + [0, -0.1, 0], pts[i] + dS[i] * sgn * hw[i] + [0, -0.1, 0]]
                    uv = [(p_[0] / 30, p_[2] / 30) for p_ in q]
                    solid.quad(*(q if sgn < 0 else q[::-1]), T_("ringtop" if in_open else mat), uvs=uv if sgn < 0 else uv[::-1])
    # 4. the ring: spokes to a hub in the middle of the left loop, blue light line along the inner edge
    hub = P[ring].mean(0)
    hub[1] = P[ring][:, 1].min() - 30
    revolve(solid, hub, [(46, -40), (52, -6), (52, 0), (30, 6), (0, 10)], T_("gold"), k=16)
    revolve(solid, hub + [0, -40, 0], [(0, -110), (20, -60), (46, 0)], T_("rock"), k=12)
    onion(solid, hub + [0, 10, 0], 18, T_("tile2"))
    for i in ring[3:-3:9]:
        if i in open_half:
            continue
        to_hub = hub - P[i]
        to_hub[1] = 0
        L_ = np.linalg.norm(to_hub)
        dirv = to_hub / (L_ + 1e-9)
        a = P[i] + dirv * (half[i] - 2) + [0, -6, 0]
        b = hub + [0, -2, 0] - dirv * 50
        if not free_spot((a + b) / 2, 6, (a[1] + b[1]) / 2, 25):
            continue
        sd = np.array([dirv[2], 0, -dirv[0]]) * 2.2
        for y0, y1 in ((0, 0), (-4, -4)):
            pass
        corners = [a - sd, b - sd, b + sd, a + sd]
        solid.quad(*corners, T_("girder"))
        solid.quad(*[c + [0, -3.5, 0] for c in corners[::-1]], T_("girder"))
        for e0, e1 in ((0, 1), (2, 3)):
            q = [corners[e0], corners[e1], corners[e1] + [0, -3.5, 0], corners[e0] + [0, -3.5, 0]]
            solid.quad(*q, T_("girder"))
    # rubble in the open field: fallen pillars, broken dome shells (obstacles, flag 8)
    n_rubble = 0
    for o in opens:
        for _ in range(300):
            if n_rubble >= 9:
                break
            jj = int(rng.integers(o["ia"] + 1, o["ib"]))
            hwj = o["half"][jj - o["ia"]] / SC
            c = P[jj] + S[jj] * rng.uniform(-hwj + 12, hwj - 12)
            if np.min(np.hypot(P[:, 0] - c[0], P[:, 2] - c[2])) < 16:
                continue
            c[1] = P[jj][1]
            if rng.random() < 0.6:                                     # a fallen pillar
                yaw = float(rng.uniform(0, 180))
                d_ = np.array([math.cos(math.radians(yaw)), 0, math.sin(math.radians(yaw))])
                L_ = float(rng.uniform(18, 34))
                tube(solid, [c - d_ * L_ / 2 + [0, 4, 0], c + d_ * L_ / 2 + [0, 4, 0]], 4.0, T_("rubble"), k=8, uv_len=10)
            else:                                                      # half buried dome shell
                revolve(solid, c + [0, -3, 0], [(9, 0), (10, 4), (8, 9), (3, 12), (0, 13)], T_("tile"), k=10)
            n_rubble += 1

    # 5. temple: throne room (upper) and engine room (lower), the big dome over the crossing
    n_glyph = 0
    for hi_, run in enumerate(halls):
        throne = hi_ == 0
        HH = HA if throne else HB
        pts = dense(P[run], 4.0, closed=False)
        hF, hS = frames(pts, closed=False)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        idx_ = np.arange(len(pts))
        near_run = set(range(run[0] - 3, run[-1] + 4))
        Dall = dense(P, 3.0)
        jall = nearest(Dall, P)[1]
        other_main = Dall[np.array([j not in near_run for j in jall])]
        sc_pts = np.concatenate([dense(np.array(s_["pts"]), 3.0, closed=False) for s_ in shortcuts]) if shortcuts else np.zeros((0, 3))

        def blocked(q, i, y0, y1):
            dd2 = np.hypot(pts[:, 0] - q[0], pts[:, 2] - q[2])
            if ((dd2 < HALL_HALF - 1) & (np.abs(idx_ - i) > HALL_HALF / 4 + 3)).any():
                return True
            for Q_, r_ in ((other_main, ROAD_HALF + 6), (sc_pts, 20)):
                if not len(Q_):
                    continue
                m = (Q_[:, 1] > y0 - 12) & (Q_[:, 1] < y1 + 4)      # only roads at the wall's height
                if m.any() and np.min(np.hypot(Q_[m, 0] - q[0], Q_[m, 2] - q[2])) < r_:
                    return True
            return False
        for i in range(len(pts) - 1):
            for sgn in (1, -1):
                a, b = pts[i] + hS[i] * sgn * HALL_HALF, pts[i + 1] + hS[i + 1] * sgn * HALL_HALF
                if blocked((a + b) / 2, i, a[1], a[1] + HH):
                    continue
                bands = ((-1, 12, "wall2"), (12, HH, "wall")) if throne else ((-1, 22, "circuit"), (22, HH, "met"))
                for y0, y1, m in bands:
                    q = [(a[0], a[1] + y0, a[2]), (b[0], b[1] + y0, b[2]), (b[0], b[1] + y1, b[2]), (a[0], a[1] + y1, a[2])]
                    solid.quad(*(q if sgn > 0 else q[::-1]), T_(m),
                               uvs=[(cum[i] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, (y1 - y0) / 20), (cum[i + 1] / 20, 0), (cum[i] / 20, 0)])
                    q2 = [(a[0], a[1] + y0, a[2]), (b[0], b[1] + y0, b[2]), (b[0], b[1] + y1, b[2]), (a[0], a[1] + y1, a[2])]
                    o_ = hS[i] * sgn * 3                               # outside face (thick wall)
                    solid.quad(*[np.array(p_) + o_ for p_ in (q2[::-1] if sgn > 0 else q2)], T_("arch"),
                               uvs=[(0, 0), (cum[i + 1] / 20 - cum[i] / 20, 0), (cum[i + 1] / 20 - cum[i] / 20, 1), (0, 1)])
            # roof (throne room: open round the big dome over the crossing)
            L1, R1 = pts[i] + hS[i] * HALL_HALF, pts[i] - hS[i] * HALL_HALF
            L2, R2 = pts[i + 1] + hS[i + 1] * HALL_HALF, pts[i + 1] - hS[i + 1] * HALL_HALF
            mid = (pts[i] + pts[i + 1]) / 2
            if throne and math.hypot(mid[0] - centre[0], mid[2] - centre[2]) < 58:
                continue
            solid.quad(*[(p_[0], p_[1] + HH, p_[2]) for p_ in (L1, L2, R2, R1)], T_("sand" if throne else "met"))
        # walls inside: glowing glyph panels (throne room) / conduits (engine room)
        for i in range(3, len(pts) - 3, 4):
            for sgn in (1, -1):
                w = pts[i] + hS[i] * sgn * (HALL_HALF - 0.4)
                if blocked(w, i, w[1], w[1] + HH):
                    continue
                if throne:
                    emblem(deco, w + [0, 26, 0], -hS[i] * sgn, 11, T_("glyph"))
                    n_glyph += 1
        if not throne:
            for sgn in (1, -1):
                for yy in (16.0, 34.0):
                    line = [pts[i] + hS[i] * sgn * (HALL_HALF - 1.6) + [0, yy, 0] for i in range(0, len(pts), 2)]
                    ok = [not blocked(q, i * 2, q[1] - yy, q[1] - yy + HH) for i, q in enumerate(line)]
                    seg_ = []
                    for q, good in zip(line, ok):
                        if good:
                            seg_.append(q)
                        elif len(seg_) > 1:
                            tube(deco, seg_, 1.1, T_("cyan"), k=6, cols=[GLOW] * 4, uv_len=6)
                            seg_ = []
                        else:
                            seg_ = []
                    if len(seg_) > 1:
                        tube(deco, seg_, 1.1, T_("cyan"), k=6, cols=[GLOW] * 4, uv_len=6)
            # engine cores beside the crossing (pulsing: scrolling texture)
            kc = int(np.argmin(np.hypot(pts[:, 0] - centre[0], pts[:, 2] - centre[2])))
            for sgn in (1, -1):
                c = pts[kc] + hS[kc] * sgn * (HALL_HALF - 5) + hF[kc] * 14
                revolve(deco, c, [(4.5, 0), (4.5, HH)], T_("panel"), k=10, cols=[GLOW] * 4, utile=2)
                for yy in (6.0, HH / 2, HH - 6):
                    revolve(solid, c + [0, yy, 0], [(6.2, 0), (6.2, 2.0)], T_("gold"), k=10)
        # gates at both ends: arches (throne) / bulkhead gates with tech panels (engine room)
        for e, f_dir in ((0, -1), (len(pts) - 1, 1)):
            q0, fe, se_ = pts[e], hF[e] * f_dir, hS[e]
            for sgn in (1, -1):
                box(solid, q0 + se_ * sgn * (HALL_HALF + 4), 4.5, 4.5, HH + 12, heading(fe), T_("arch" if throne else "met"), T_("gold"), y0=q0[1] - 1)
            l0, l1 = q0 + se_ * (HALL_HALF + 8.5) + [0, HH, 0], q0 - se_ * (HALL_HALF + 8.5) + [0, HH, 0]
            solid.quad(l0, l1, l1 + [0, 12, 0], l0 + [0, 12, 0], T_("edge" if throne else "met"), uvs=[(0, 1), (8, 1), (8, 0), (0, 0)])
            if not throne:                                              # bulkhead: door halves pushed aside, tech panel above
                for sgn in (1, -1):
                    box(solid, q0 + se_ * sgn * (HALL_HALF - 3) + fe * 1.0, 3.5, 1.2, HH - 4, heading(fe), T_("met"), T_("met"), y0=q0[1] - 0.5)
                emblem(deco, q0 + [0, HH - 9, 0] + fe * 0.5, fe, 16, T_("capsule"))
            else:
                emblem(deco, q0 + [0, HH + 22, 0] + fe * 0.8, fe, 26, T_("glyph"))
    if halls:
        # the big dome over the crossing: tiles outside, star map inside (glowing)
        HH = HA
        c = centre + [0, HH - 1, 0]
        prof = [(60, 0), (64, 14), (60, 30), (46, 48), (26, 62), (6, 70), (0, 74)]
        revolve(solid, c, prof, T_("tile2"), k=16, inner=(deco, T_("stars")))
        revolve(solid, c + [0, 74, 0], [(1.0, 0), (0.2, 22)], T_("gold"), k=4)
        rods.append(c + [0, 96, 0])
        # control consoles in the throne room (both sides of the crossing)
        run = halls[0]
        pts = dense(P[run], 4.0, closed=False)
        hF, hS = frames(pts, closed=False)
        kc = int(np.argmin(np.hypot(pts[:, 0] - centre[0], pts[:, 2] - centre[2])))
        for sgn in (1, -1):
            c = pts[kc] + hS[kc] * sgn * (HALL_HALF - 5) - hF[kc] * 16
            box(solid, c, 2.5, 4.0, 4.5, heading(hF[kc]), T_("gold"), T_("gold"))
            top = c + [0, 4.6, 0]
            deco.quad(top - hF[kc] * 3.5 - hS[kc] * 2, top + hF[kc] * 3.5 - hS[kc] * 2, top + hF[kc] * 3.5 + hS[kc] * 2 + [0, 1.5, 0],
                      top - hF[kc] * 3.5 + hS[kc] * 2 + [0, 1.5, 0], T_("capsule"), cols=[GLOW] * 4, uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            emblem(deco, c + [0, 14, 0] - hS[kc] * sgn * 0.6 + hS[kc] * sgn * 4.2, -hS[kc] * sgn, 12, T_("stars"))
        # the fortress: a hanging rock under the temple, towers and domes round the crossing
        low = min(P[i][1] for i in temple) - 16
        revolve(solid, centre * [1, 0, 1] + [0, low, 0], [(0, -260), (60, -190), (150, -90), (230, -20), (250, 0)], T_("rock"), k=18, utile=5)
        n_tower = 0
        for _ in range(400):
            if n_tower >= 7:
                break
            a = float(rng.uniform(0, 2 * math.pi))
            dist = float(rng.uniform(90, 230))
            c = centre * [1, 0, 1] + [math.cos(a) * dist, low, math.sin(a) * dist]
            R_ = float(rng.uniform(12, 22))
            if not free_spot(c, R_ + 6):
                continue
            tower(c, R_, float(rng.uniform(110, 190)), T_(rng.choice(["tile2", "gold"])))
            n_tower += 1
        print(f"Türme am Tempel: {n_tower}")

    # 6. tornado round the spiral (cloud funnel, scrolling), floating debris in it
    if spiral:
        y0 = min(P[i][1] for i in spiral) - 70
        y1 = max(P[i][1] for i in spiral) + 110
        tr = sp_r - ROAD_HALF - 7
        c = sp_c * [1, 0, 1]
        for k_, (rr0, rr1) in enumerate(((0.35, 1.0), (0.55, 1.15))):
            prof = [(tr * (rr0 + (rr1 - rr0) * t) * (1 + 0.06 * math.sin(t * 9)), y0 + (y1 - y0) * t) for t in np.linspace(0, 1, 9)]
            revolve(deco, c, prof, T_("cloud"), k=14, cols=[[150, 145, 185, 255]] * 4, utile=3 + k_)
        for _ in range(10):
            a = float(rng.uniform(0, 2 * math.pi))
            yy = float(rng.uniform(y0 + 30, y1 - 20))
            q = c + [math.cos(a) * tr * 0.7, yy, math.sin(a) * tr * 0.7]
            revolve(deco, q, [(0, -5), (4, -1), (3, 2), (0, 4)], T_("hedge2"), k=5)
    # 7. gardens: hedges along the deck edge, trees, pools, minarets with lightning rods
    n_min = 0
    for run in runs_of(gardens):
        pts = dense(P[run], 3.0, closed=False)
        gF, gS = frames(pts, closed=False)
        hw = np.interp(np.arange(len(pts)), np.linspace(0, len(pts) - 1, len(run)), half[run])
        for i in range(0, len(pts) - 2, 2):
            for sgn in (1, -1):
                a, b = pts[i] + gS[i] * sgn * (hw[i] - 1.5), pts[i + 2] + gS[i + 2] * sgn * (hw[i + 2] - 1.5)
                deco.quad(a, b, b + [0, 4.5, 0], a + [0, 4.5, 0], T_("hedge"), uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        for i in range(4, len(pts) - 4, 9):
            sgn = 1 if (i // 9) % 2 else -1
            c = pts[i] + gS[i] * sgn * (ROAD_HALF + 7)
            if (i // 9) % 3 == 0:                                       # pool
                for s2 in (1,):
                    q = [c - gF[i] * 9 - gS[i] * 5, c + gF[i] * 9 - gS[i] * 5, c + gF[i] * 9 + gS[i] * 5, c - gF[i] * 9 + gS[i] * 5]
                    deco.quad(*[p_ + [0, 0.15, 0] for p_ in q], T_("water"), uvs=[(0, 0), (2, 0), (2, 1), (0, 1)])
            elif (i // 9) % 3 == 1:                                     # tree: trunk + crossed crowns
                revolve(solid, c, [(1.2, 0), (0.9, 16)], T_("pole"), k=6)
                for a in (0.0, math.pi / 2):
                    dv = np.array([math.cos(a), 0, math.sin(a)]) * 8
                    deco.quad(c - dv + [0, 12, 0], c + dv + [0, 12, 0], c + dv + [0, 28, 0], c - dv + [0, 28, 0], T_("crown"),
                              uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
            else:                                                       # minaret
                minaret(c, float(rng.uniform(60, 110)))
                n_min += 1
    # minarets beside the fly chains (lightning rods the rings pass between)
    for p, f, chain in fly_chains:
        for k in (len(chain) // 3, 2 * len(chain) // 3):
            q = chain[k]
            fq = (chain[k + 1] - chain[k - 1]) if 0 < k < len(chain) - 1 else f
            fq = np.array([fq[0], 0, fq[2]]) / (np.linalg.norm([fq[0], fq[2]]) + 1e-9)
            sq = np.array([fq[2], 0, -fq[0]])
            for sgn in (1, -1):
                c = q + sq * sgn * 26
                if not free_spot(c, 8, c[1], 60):
                    continue
                base = c + [0, -60, 0]
                revolve(solid, base + [0, -40, 0], [(0, 0), (8, 30), (10, 40)], T_("rock"), k=8)
                minaret(base, (q[1] - base[1]) + 22)
                n_min += 1
    # lightning from the storm into the rods (purple bolts, glowing)
    n_bolt = 0
    for tip in rods[::2][:9]:
        hh = float(rng.uniform(160, 260))
        for a in (0.3, 0.3 + math.pi / 2):
            dv = np.array([math.cos(a), 0, math.sin(a)]) * 24
            deco.quad(tip - dv, tip + dv, tip + dv + [0, hh, 0], tip - dv + [0, hh, 0], T_("thunder"), cols=[GLOW] * 4,
                      uvs=[(0, 1), (1, 1), (1, 0), (0, 0)])
        n_bolt += 1
    # floating rocks round the fortress, the deadly cloud sea far below
    allc = P[:, [0, 2]]
    lo, hi = allc.min(0) - 500, allc.max(0) + 500
    for _ in range(26):
        c = np.array([rng.uniform(lo[0] + 300, hi[0] - 300), rng.uniform(300, 560), rng.uniform(lo[1] + 300, hi[1] - 300)])
        if not free_spot(c, 70, c[1], 120):
            continue
        r_ = float(rng.uniform(8, 26))
        revolve(solid, c, [(0, -r_ * 2.2), (r_ * 0.6, -r_), (r_, -r_ * 0.2), (r_ * 0.9, 0), (0, r_ * 0.15)], T_("rock"), k=8)
    # Babylon Garden's storm (user 2026-12-02: "eine Art Kuppel ... können wir den kopieren?"): the cloud
    # sphere round the original level (GRA_EN0005, its bottom bowl kills = flag 4), the inner cloud layer
    # (GRA_kr00001) and the fixed purple lightning bolts (thunder), moved onto this course; the
    # 8 is wider than the original, so x is stretched
    L = bk.load_level("original_06_babylon_garden")
    mats = [m_["texture"] for m_ in L["meta"]["materials"]]
    Ro = np.array([q["p"] for q in json.load(open(os.path.join(bk.LIB, "original_06_babylon_garden", "route.json")))["points"]], float)
    oc = (Ro.min(0) + Ro.max(0)) / 2
    nc = (P.min(0) + P.max(0)) / 2
    # the storm sphere is closed (top cap included) and widest between y -600 and -200 (radius ~870-977);
    # the original course runs in its narrow upper part - our 8 is far wider (user test 2026-12-02: "die
    # Sturmkuppel schneidet die Map"). So our course sits in the widest zone (original y -400 -> our
    # course middle) and the sphere is scaled evenly until it is 260 clear of every road point
    sel_ = L["mat"] == mats.index("GRA_EN0005")
    Vd = L["pos"][sel_].reshape(-1, 3) - oc
    wide = (Vd[:, 1] + oc[1] > -600) & (Vd[:, 1] + oc[1] < -200)
    rr_ = float(np.percentile(np.hypot(Vd[wide, 0], Vd[wide, 2]), 5))
    need = float(np.hypot(P[:, 0] - nc[0], P[:, 2] - nc[2]).max()) + 260
    sx = sz = sy = max(1.0, need / rr_)
    oc = np.array([oc[0], -400.0, oc[2]])
    print(f"Sturmkugel: Radius {rr_:.0f}, nötig {need:.0f}, Maßstab {sx:.2f}")
    n_storm = {}
    for tex_name, mesh, cols in (("GRA_EN0005", deadly, "dim"), ("thunder", deco, [GLOW] * 3)):
        # (the inner cloud layer GRA_kr00001 lay right inside our much taller course - left out, user test)
        mi = mats.index(tex_name)
        sel = L["mat"] == mi
        pl = mesh.platzierung()
        for ti, T, U, Cc in zip(np.nonzero(sel)[0], L["pos"][sel], L["uv"][sel], L["col"][sel]):
            Q_ = (T - oc) * [sx, sy, sz] + nc
            cc = (Cc.astype(np.float32) * [0.5, 0.5, 0.62, 1.0]).astype(np.uint8).tolist() if cols == "dim" else cols
            mesh.tri(*Q_, "tx_blitz" if tex_name == "thunder" else tex_name, cols=cc, uvs=U,
                     src=("original_06_babylon_garden", int(ti), pl, [0.5, 0.5, 0.62, 1.0] if cols == "dim" else None))
        n_storm[tex_name] = int(sel.sum())
    print(f"Sturm aus Babylon Garden: {n_storm}, Streckung x {sx:.2f}, z {sz:.2f}")
    print(f"Speichen/Ring ok, Geröll {n_rubble}, Glyphen {n_glyph}, Minarette {n_min}, Blitze {n_bolt}")

    # 8. road band (none over the rubble field), power roads on floating decks
    Pd = dense(P, 6.0)
    _dd, near_i = nearest(Pd, P)
    skip_d = np.zeros(len(Pd), bool)
    for o in opens:
        skip_d |= (near_i > o["ia"]) & (near_i < o["ib"] - 1)
    zone_mat = [int(parts[j]) for j in near_i]
    band = dt.road_band(Pd * SC, zone_mat, skip=skip_d, rail=0)
    band["col"] = (band["col"].astype(np.float32) * np.array([0.46, 0.46, 0.56, 1.0])).astype(np.uint8)   # storm light
    np.savez_compressed(os.path.join(DIR, "fahrbahn.npz"), **band)
    for seg in roads:
        fb = dt.shortcut_band(seg, dense(P, 3.0), ROAD_HALF, SC, half=110, rail=0)   # no step at the joins (2026-12-03)
        for T, U in zip(fb["pos"], fb["uv"]):
            solid.tri(*(T / SC), T_("ringtop"), uvs=U)
        Dmain = dense(P, 3.0)
        dist = nearest(seg, Dmain)[0]
        off = np.nonzero(dist > ROAD_HALF + 2)[0]
        if len(off) > 3:
            sub = seg[off[0]:off[-1] + 1]
            sF, sS = frames(sub, closed=False)
            hw_ = 110 / SC + 2
            for i in range(len(sub) - 1):
                for sgn in (1, -1):
                    o0, o1 = sS[i] * sgn * hw_, sS[i + 1] * sgn * hw_
                    q = [sub[i] + o0, sub[i + 1] + o1, sub[i + 1] + o1 * 0.3 + [0, -10, 0], sub[i] + o0 * 0.3 + [0, -10, 0]]
                    solid.quad(*(q if sgn > 0 else q[::-1]), T_("deck"))

    # 9. objects
    def place_ramp_pieces():
        for r_ in ramps:
            fly = r_.get("fly")
            pid = "rampe_%s" % r_.get("id", len(pieces))
            pieces[pid] = {"kind": "prim", "name": {"FLY": "Fliegerampe", "FF": "Weit-Rampe", "BF": "Hoch-Rampe"}[r_["type"]], "type": "pillarpath",
                           "params": {"length": round((r_.get("length", 16.0) if fly else se.RAMP_LEN) * SC),
                                      "width": (2 * r_.get("half_width", 7.0) if fly else se.RAMP_W * 2) * SC,
                                      "height": round(1.0 * SC, 1), "rise": round((r_.get("height", 5.0) if fly else se.RAMP_H) * SC, 1), "tile": 120},
                           "texture": TEX["gold"], "texture2": se.MARK_TEX}
            placed.append({"piece": pid, "pos": [r_["p"][0], r_["p"][1] + 0.5, r_["p"][2]], "yaw": r_["heading"], "pitch": 0, "roll": 0, "scale": 1})
    for k_, (p, f, chain) in enumerate(fly_chains):
        ramps.append({"p": (p * SC).tolist(), "heading": round(heading(f), 1), "type": "FLY", "fly": True, "auto": True,
                      "half_width": 7.0, "length": 16.0, "height": 5.0, "id": "fly%d" % k_})
        for k, q in enumerate(chain):
            nxt = chain[min(k + 1, len(chain) - 1)] - q if k < len(chain) - 1 else q - chain[k - 1]
            pitch = -math.degrees(math.atan2(nxt[1], math.hypot(nxt[0], nxt[2])))
            objects.append({"type": se.DASHRING, "pos": q.tolist(), "yaw": heading(nxt), "pitch": round(pitch, 1), "par": [170.0, 0.8, 0.0]})
    n_pow = 0
    for seg in roads:                                             # rows of breakables on the power roads
        sF, sS = frames(seg, closed=False)
        sL = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(seg, axis=0), axis=1))])
        dist = nearest(seg, dense(P, 3.0))[0]
        i0 = next((i for i in range(len(seg)) if dist[i] > ROAD_HALF + 6), len(seg) // 4)
        for dd_ in np.arange(sL[i0], sL[-1] - 30, 26.0)[:5]:
            i = int(np.searchsorted(sL, dd_))
            for o in np.linspace(-110 / SC + 3, 110 / SC - 3, 6):
                objects.append({"type": POWER, "pos": (seg[i] + sS[i] * o + [0, 0.1, 0]).tolist(), "yaw": heading(sF[i]), "variant": 2, "par": [0.0, 6.0, 0.0]})
                n_pow += 1
    busy = [(course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) - 30, course_d(np.array(r_["p"]) / SC, r_["p"][1] / SC) + 40) for r_ in ramps]
    busy.append(sp_d)
    for sh in shortcuts:
        d1, d2 = course_d(np.array(sh["pts"][0]), sh["pts"][0][1]), course_d(np.array(sh["pts"][-1]), sh["pts"][-1][1])
        busy += [(d1 - 30, d1 + 60), (d2 - 60, d2 + 30)]
        p, f, s = frame(max(0.0, d1 - 25))
        to = np.array(sh["pts"][min(len(sh["pts"]) - 1, 5)]) - p
        side = 1.0 if (to[0] * s[0] + to[2] * s[2]) >= 0 else -1.0
        objects.append({"type": se.SIGN, "pos": (p + s * side * 27 + [0, se.SIGN_H, 0]).tolist(),
                        "yaw": heading(f) + 180.0, "variant": {"speed": 0, "fly": 1, "power": 2}[sh["type"]]})
    free = lambda a, b: all(b < x or a > y for x, y in busy)       # noqa: E731
    for dd in np.arange(200, total_r - 120, 120.0):                 # breakables along the road (Babylon Guardian style)
        if not free(dd - 10, dd + 30):
            continue
        p, f, s = frame(dd)
        sgn = 1 if int(dd / 120) % 2 else -1
        for k in range(5):
            q = at(dd + k * 6) + s * sgn * (ROAD_HALF - 5 - (k % 2) * 4) + [0, 0.1, 0]
            objects.append({"type": POWER, "pos": q.tolist(), "yaw": heading(f), "variant": 2, "par": [0.0, 6.0, 0.0]})
            n_pow += 1
    n_pit = 0
    open_d = [(course_d(P[o["ia"]], P[o["ia"]][1]) - 20, course_d(P[o["ib"]], P[o["ib"]][1]) + 20) for o in opens]
    for frac in (0.20, 0.55, 0.85):
        x = next((x for x in sorted(np.arange(frac * total_r - 160, frac * total_r + 160, 10.0), key=lambda v: abs(v - frac * total_r))
                  if free(x - 25, x + 25) and not any(a_ - 10 < x < b_ + 10 for a_, b_ in open_d)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for var, side, turn_ in ((1, 16.0, 165.0), (0, -16.0, 15.0)):
            objects.append({"type": PIT, "pos": (p + s * side + [0, 0.2, 0]).tolist(), "yaw": round((heading(f) + turn_ + 180) % 360 - 180, 1),
                            "variant": var, "par": [0.0, 0.0, 0.0]})
            n_pit += 1
        busy.append((x - 30, x + 30))
    for dd in np.arange(140, total_r - 80, 160.0):
        if not free(dd, dd + 30):
            continue
        for k in range(4):
            p, f, s = frame(dd + 6 * k)
            for o in (-13, 0, 13):
                objects.append({"type": se.RING, "pos": (at(dd + 6 * k) + s * o + [0, se.RING_H, 0]).tolist(), "yaw": 0.0})
    for dd in np.arange(300, total_r - 80, 220.0):
        x = next((x for x in np.arange(dd, dd + 120, 10) if free(x - 10, x + 10)), None)
        if x is None:
            continue
        p, f, s = frame(x)
        for o in (-12, 0, 12):
            objects.append({"type": se.ITEM, "pos": (p + s * o + [0, ITEM_H, 0]).tolist(), "yaw": heading(f), **({"variant": 4} if o == 0 else {})})
    for dd in np.arange(700, total_r - 80, 700.0):
        x = next((x for x in np.arange(dd, dd + 150, 10) if free(x - 10, x + 10)), None)
        if x is not None:
            p, f, s = frame(x)
            objects.append({"type": se.PANEL, "pos": (p + [0, 0.2, 0]).tolist(), "yaw": heading(f), "par": [200.0, 0.0, 0.0]})

    # 10. path ride up the tornado spiral
    if spiral:
        rp = [P[max(0, spiral[0] - 1)]] + [P[i] for i in spiral] + [P[min(n - 1, spiral[-1] + 1)]]
        route["rides"] = [{"points": [[round(float(v) * SC, 2) for v in q] for q in rp], "radius": 18, "orient": "upright"}]

    # 11. save; storm darkness (user: "zu hell für einen Gewittersturm"): every surface that kept full white
    # vertex colour gets the storm colour - glowing things (glyphs, star map, circuits, lightning) stay bright
    glow_names = set(GLOWTEX[k]["name"] for k in GLOWTEX) | {TEX["circuit"]["name"]}
    for mesh in (solid, deco):
        for k_, c_ in enumerate(mesh.col):
            if mesh.names[mesh.mat[k_]] in glow_names:
                continue
            if (c_[:, :3] >= 250).all():
                mesh.col[k_] = np.array([STORM_DIM] * 3, np.uint8)
    solid.save(os.path.join(DIR, "gelaende.npz"))
    deco.save(os.path.join(DIR, "deko.npz"))
    deadly.save(os.path.join(DIR, "wolken.npz"))
    pieces["gelaende"] = {"kind": "raw", "name": "Festung, Ring, Tempel, Gärten", "file": TRACK + "/gelaende.npz", "textures": [ALL[k] for k in SOLID]}
    pieces["deko"] = {"kind": "raw", "name": "Windhose, Blitze, Leuchtflächen, Hecken", "file": TRACK + "/deko.npz", "textures": [ALL[k] for k in DECO]}
    pieces["wolken"] = {"kind": "raw", "name": "Wolkenmeer (tödlich)", "file": TRACK + "/wolken.npz", "textures": [ALL[k] for k in DEADLY]}
    pieces["fahrbahn"]["textures"] = ROAD_TEX
    placed.append({"piece": "gelaende", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    placed.append({"piece": "deko", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1, "nocoll": True})
    placed.append({"piece": "wolken", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})
    # 2026-12-09 ramps = one object each: no ramp pieces any more (the exporter builds the wedge from
    # route.ramps); ramps already in route.json (editor) are kept 1:1, generated ones only for an empty list
    route["ramps"] = route.get("ramps") or ramps
    route["ramp_kickers"] = True
    plan["tint"] = {"color": "#6a6aa8", "amount": 0.34, "skip": [GLOWTEX[k]["name"] for k in GLOWTEX] + [TEX["circuit"]["name"]]}
    json.dump(plan, open(os.path.join(DIR, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    if route.get("objects_auto") is False:
        print("Objekte: von Hand bearbeitet, bleiben")
    else:
        route["objects"] = objects
    n_obj = len(route.get("objects", objects))
    assert n_obj <= 520, f"{n_obj} Objekte - Kollisionsvorrat des Spiels (599) wird knapp"
    route["shortcuts"] = shortcuts
    route["rail_paths"] = rails
    route["rails"] = [{"points": [[round(v * SC, 2) for v in q] for q in r["pts"][::8]], "speed": r["speed"]} for r in rails]
    route["sky"] = "sturm"
    route.pop("sky_stage", None)
    route["uv_scroll"] = {DEADTEX["sea"]["name"]: [0.02, 0.0], DECOTEX["cloud2"]["name"]: [0.03, 0.0], DECOTEX["cloud"]["name"]: [1.6, -0.3], GLOWTEX["panel"]["name"]: [0.0, 0.8]}
    import editor_schutz                       # 2026-12-13: an existing route.json (editor) wins
    route = editor_schutz.baukasten_nachher(DIR, route)
    json.dump(route, open(os.path.join(DIR, "route.json"), "w"), indent=1)
    meta = bk.bake(TRACK)
    se.DIR = DIR
    bm.DIR = DIR
    se.mark_no_collision(se.NO_COLLISION + tuple(ALL[k]["name"] for k in DECO))
    ndead = bm.mark_flags((DEADTEX["sea"]["name"],), 4)
    # walls only for the obstacles in the open rubble field (fallen pillars "rubble", dome shells "tile"):
    # everything else lies outside the course corridor, whose invisible walls already stop the riders
    # (with all buildings flagged the collision was 1.26 MB)
    nsolid = bm.mark_flags(tuple(TEX[k]["name"] for k in ("rubble", "tile")), 8)
    nb = se.add_rail_bars(rails, SC, se.rail_style("gold", TEX["gold"]["url"], tile=2.0))
    se.add_editor_models(route)            # models placed in the Strecken-Editor (with collision type)
    se.add_flaechen(route)                 # areas drawn in the Strecken-Editor
    import sky_png
    sky_png.sky_png(6, DIR, "sturm")
    kinds = {}
    for o in objects:
        kinds[o["type"]] = kinds.get(o["type"], 0) + 1
    print(f"Storm Temple: Runde {total_r:.0f}, {meta['triangles']} Dreiecke, {nb} Schienen, Wolkenmeer {ndead}, Hindernis-Kollision {nsolid}, "
          f"Rampen {[r_['type'] for r_ in ramps]}, {n_pow} Power-Objekte, {n_pit // 2} Tankstellen, Objekte {n_obj}: "
          f"{', '.join('%#x: %d' % kv for kv in sorted(kinds.items()))}")


if __name__ == "__main__":
    main()
    import strecke_check                     # power objects onto the real floor (2026-12-03)
    strecke_check.snap_objects(TRACK)
