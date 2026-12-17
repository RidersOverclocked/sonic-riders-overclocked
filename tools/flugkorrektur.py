"""flugkorrektur.py - A3 dash ring chains and A5 jump ramp rotation (15.12., user approval relayed by the main
session: A3 "Ja, gib beides weiter.", A5 "Ja, das kann automatisch korrigiert werden ...", write-back to route.json
"Variante 2 finde ich einfacher.").

All positions in Riders units (route objects "pos"; ramps p / scale). Collision = list of (tris (n,3,3) Riders units,
is_wall bool array) from export_seaside meshes or from <track>/spielkollision.bin.

Ring rules (original chains, work/fassfix_test/ringe_muster.py, 56 chains):
  * start a) fly plate 0x11: ring 1 on the measured unassisted flight (Dolphin 15.12. Mushroom Bridge, plate 24 long
    2.5 high, speed 1.0: path ahead/height over the front edge (9, 1.4) (17, 2.9) (31, 3.4) (38, 2.5) (44, 0.6)),
    so RING1_FLY ahead / high. A ring pulls the rider on to the next one (Green Cave original: 12.8 -> 46).
  * start b) optional jump surface (type 9): ring 1 in reach of a jump (WISSEN 8.5: uncharged apex +13, landing ~50)
  * spacing 40-65 (median 52), ring 2 at most +25 over ring 1, afterwards falling gently (-10..+2 per ring),
    turn <= 50 deg per ring, last ring <= 15 deg to the course direction at the landing, no wall between rings
    and from the last ring to the landing.
Ramp rule (A5): the jump arcs of all 5 levels (strecke.js simulateJump, same tables) must not hit a wall before
the landing and land <= 15 deg to the course direction; otherwise turn the ramp about its foot point in 2.5 deg
steps up to +-30 deg. Fly plates and optional jump surfaces are left out (no kicker arc)."""
import json
import math
import os

import numpy as np

KICKERS = {
    "FF": [[1.889, -0.027, 0.278, 0.010, 0.500, 0.008, 0.006], [1.843, -0.025, 0.324, 0.009, 0.500, 0.008, 0.006],
           [1.963, -0.027, 0.370, 0.010, 0.833, 0.014, 0.010], [2.083, -0.028, 0.417, 0.011, 1.167, 0.019, 0.014],
           [2.204, -0.029, 0.463, 0.015, 1.667, 0.027, 0.020]],
    "BF": [[0.463, -0.002, 0.370, -0.000, 0.667, 0.011, 0.008], [0.694, -0.009, 0.139, 0.006, 1.000, 0.016, 0.012],
           [0.648, -0.008, 0.185, 0.005, 1.167, 0.019, 0.014], [0.602, -0.006, 0.231, 0.004, 1.333, 0.022, 0.016],
           [0.639, -0.006, 0.278, 0.003, 1.667, 0.027, 0.020]],
    "BF_00": [[1.019, -0.020, 0.231, 0.020, 0.600, 0.015, 0.015], [1.019, -0.020, 0.231, 0.020, 0.750, 0.018, 0.018],
              [1.435, -0.040, 0.231, 0.020, 1.200, 0.039, 0.022], [1.435, -0.040, 0.231, 0.020, 1.533, 0.049, 0.028],
              [2.315, -0.103, 0.463, 0.008, 2.889, 0.152, 0.032]],
}
DASHRING = 0x848
EINZEL_NAH = 45.0             # a lone ring this close to a chain line is a left-over
KETTE_LUECKE = 75.0            # like export_seaside.fly_paths: gap > 75 = new chain
START_SUCHE = 130.0            # a fly / optional ramp this close behind ring 1 (+-50 deg) starts the chain
RING1_FLY = (28.0, 11.0)       # ahead of the plate foot, height over it: on the launch arc of the kicker (user drive
                               # 15.12. rennen_10, Tails: ring 1 triggered in both Toxic chains, passed 1.5-2 beside)
RING1_OPT = (36.0, 9.0)        # optional jump surface: uncharged jump apex +13 (WISSEN 8.5)
HANG_ANTEIL = 0.62             # rennen_40: +5.2 over ring 1 at slope 0.30 over 28 ahead
ABSTAND = (40.0, 65.0)
STEIG2, FALL, STEIG = 30.0, -18.0, 15.0     # rule limits per ring (Green Cave original: +28, +13, -17)
# height profile over ring 1 (user drives 15.12.): the climb comes from the rings - a ring sets the flight
# direction to its rotation, so the chain climbs like the original (ring 2 +20, ring 3 +10 more), holds and drops
# over the last two rings. Peak lowered in steps while anything (also a ceiling) is between two rings.
PROFIL_STEIG = (20.0, 10.0)
PROFIL_FALL = -12.0
PROFIL_SPITZEN = (30.0, 25.0, 20.0, 15.0, 10.0, 5.0, 0.0)
# user drives 15.12. (Tails, no steering): the flyer cuts into the inside of the chain's turns and keeps the offset
# (Mushroom Bridge chain 1: +77 deg to the left -> 5.7 left of the ring centres; Toxic: -30 -> -1..-3). Model:
# offset += QUER_JE_GRAD * turn at the ring; the ring is moved by it to where the flyer passes. |offset| <= QUER_MAX.
QUER_JE_GRAD = float(os.environ.get("FK_QUER", "0"))   # 0: wrong model (drive 15.12. abends: rings moved, flyer moved with them)
# the ring fires ~5.5 before its centre (user drives 15.12., rennen_26: boost at 5.0-5.8 distance) and the new direction
# starts THERE: in a turn the flyer passes the next ring offset to the inside by ~5 * sin(turn), adding up over the chain
# (Mushroom Bridge chain 1, +77 deg: model 2.1/3.2/4.5/5.6, measured 2.2/3.1/4.2/4.9). Fix: aim each ring's yaw from
# that trigger point to the centre of the next ring.
AUSLOESE = float(os.environ.get("FK_AUSLOESE", "5"))
# after the last ring the flyer glides straight on, falling ~3.5 per 12 ahead (rennen_13/26). Mushroom Bridge chain 1
# ended +58 over the bridge -> glide ~190 long, straight, while the bridge curves: fell into the void (rennen_26).
GLEIT = 3.5 / 12.0
ENDE_HOCH = float(os.environ.get("FK_ENDE", "22"))      # last ring at most this far above the floor
DECKE_MIN, DECKE_SUCH, DECKE_LUFT = 8.0, 80.0, 15.0                    # rings / line at least 8 below a roof found up to 80 above the floor
LINIE_MIN = 8.0                                       # the straight line between two rings this far above the floor
FALL_ENDE = -24.0                                     # steepest step allowed while lowering the chain end
QUER_MAX = 8.0
# a ring this far above the floor at least (Toxic chain 1, user: "die letzten 2 oder 3 Ringe sind auf dem Boden, da
# kann man normal reinfahren" - the terrain rose to the flight height, rings sat at floor + 4)
BODEN_MIN = float(os.environ.get("FK_BODEN", "14"))
DREH_MAX, AUSGANG_MAX = 30.0, 15.0     # 30: CPU flight overshoots ~8 deg per ring (Dolphin 15.12.), rule <= 50
# a passed ring sets the flight direction to its rotation (Dolphin 15.12.), then the rider sags ~7-9 over 40 units:
# rings point this much higher than the straight line to the next ring (pitch negative = up)
PITCH_HUB = float(os.environ.get("FK_HUB", "1"))     # originals 1.9; user drives 15.12.: Super Sonic +0.7, Tails -2.3 deg vs the ring pitch
# ring par: par1 0.8 (old build scripts) was never hit in Dolphin, [200, 1.0] like the originals (180-260, 1.0-1.1) is
RING_PAR_MIN = (200.0, 1.0)
GLEIT_MAX = float(os.environ.get("FK_GLEIT_MAX", "50"))  # Storm K2 15.12.: the course fell away under the glide,
                               # the rider floated 150 far and lost speed -> lower the end until the glide lands by then
FAHRT_SUCH, FAHRT_VOR, FAHRT_HOCH = 130.0, 24.0, 7.0   # Storm K1 15.12.: a chain ending near a path ride start must set
FALL_FAHRT = -30.0             # the rider down at the trigger (last ring FAHRT_VOR before it, FAHRT_HOCH over it)
LANDE_WEG = 40.0               # landing point: this far beyond the last ring along its exit direction
RAMPE_WINKEL, RAMPE_DREH, RAMPE_SCHRITT = 15.0, 30.0, 2.5


# ---------------------------------------------------------------- collision
def _optik(tris):
    """visual triangles (Riders units) for the ceiling check: tunnel roofs have no collision (Dino 15.12.)"""
    t = np.asarray(tris, float).reshape(-1, 3, 3)
    return _koll(t, np.zeros(len(t), bool)) if len(t) else None


def kollision_aus_meshes(meshes, optik=None):
    K = _kollision_aus_meshes(meshes)
    if optik is not None:
        K["optik"] = _optik(optik)
    return K


def _kollision_aus_meshes(meshes):
    T, W = [], []
    for m in meshes:
        t = np.asarray(m.get("tris") or [], float).reshape(-1, 3, 3)
        if not len(t):
            continue
        typ = m.get("attr", 0) >> 16
        T.append(t)
        W.append(np.full(len(t), typ == 1))
    return _koll(np.concatenate(T), np.concatenate(W))


def kollision_aus_ordner(src, sc):
    """<track>/spielkollision.bin (export_seaside.dump_collision; level units) -> Riders units"""
    j = json.load(open(os.path.join(src, "spielkollision.json")))
    a = np.fromfile(os.path.join(src, "spielkollision.bin"), "<f4").reshape(-1, 3, 3).astype(float) / sc
    w = np.zeros(len(a), bool)
    o = 0
    for g, n in zip(j["gruppen"], j["anzahl"]):
        if g == "wand":
            w[o:o + n] = True
        o += n
    K = _koll(a, w)
    lv = os.path.join(src, "level.bin")
    if os.path.exists(lv):
        b = np.fromfile(lv, np.uint8)
        k = len(b) // 76
        K["optik"] = _optik(b[:36 * k].view("<f4").reshape(k, 3, 3).astype(float) / sc)
    return K


ZELLE = 16.0


def _koll(T, W):
    lo, hi = T.min(1), T.max(1)
    gitter = {}                                          # xz grid -> triangle indices (fast vertical rays)
    a = np.floor(lo[:, [0, 2]] / ZELLE).astype(int)
    b = np.floor(hi[:, [0, 2]] / ZELLE).astype(int)
    for i in range(len(T)):
        for gx in range(a[i, 0], b[i, 0] + 1):
            for gz in range(a[i, 1], b[i, 1] + 1):
                gitter.setdefault((gx, gz), []).append(i)
    return {"T": T, "W": W, "lo": lo, "hi": hi, "gitter": {k: np.array(v) for k, v in gitter.items()}}


def strahl(K, a, b):
    """first hit on segment a -> b: (t 0..1, is_wall, point) or None"""
    lo, hi = np.minimum(a, b) - 0.5, np.maximum(a, b) + 0.5
    if "gitter" in K and a[0] == b[0] and a[2] == b[2]:     # vertical ray: only the triangles of its grid cell
        k = K["gitter"].get((int(math.floor(a[0] / ZELLE)), int(math.floor(a[2] / ZELLE))))
        if k is None:
            return None
        k = k[np.all(K["hi"][k] >= lo, 1) & np.all(K["lo"][k] <= hi, 1)]
    else:
        k = np.nonzero(np.all(K["hi"] >= lo, 1) & np.all(K["lo"] <= hi, 1))[0]
    if not len(k):
        return None
    T = K["T"][k]
    d = b - a
    e1, e2 = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    p = np.cross(d, e2)
    det = (e1 * p).sum(1)
    ok = np.abs(det) > 1e-9
    inv = np.where(ok, 1 / np.where(ok, det, 1), 0)
    s = a - T[:, 0]
    u = (s * p).sum(1) * inv
    q = np.cross(s, e1)
    v = (q * d).sum(1) * inv
    t = (q * e2).sum(1) * inv
    hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t <= 1)
    if not hit.any():
        return None
    i = np.nonzero(hit)[0][np.argmin(t[hit])]
    return float(t[i]), bool(K["W"][k[i]]), a + d * t[i]


def decke(K, p):
    """lowest visual surface above the floor under p (tunnel roof), None without one within DECKE_SUCH"""
    if not K or K.get("optik") is None:
        return None
    g = boden(K, p, 3.0, 200.0)
    if g is None:
        return None
    h = strahl(K["optik"], np.array([p[0], g + 3.0, p[2]]), np.array([p[0], g + DECKE_SUCH, p[2]]))
    if h is None or h[2][1] - g < DECKE_LUFT:          # lower: a house / awning the chain flies over (Windfall)
        return None
    return float(h[2][1])


def zu_hoch(K, q):
    """q too close to / inside a roof: below a ceiling by less than DECKE_MIN, or above its underside while more
    visual mass lies above q (Dino: ring inside the tunnel roof). Above a roof with open sky (a house the chain
    flies over, Windfall) it is fine. -> (True, ceiling) / (False, None)"""
    c = decke(K, q)
    if c is None or q[1] <= c - DECKE_MIN:
        return False, None
    if q[1] < c:
        return True, c
    oben = strahl(K["optik"], np.array(q, float) + np.array([0.0, 0.5, 0.0]), np.array(q, float) + np.array([0.0, DECKE_SUCH, 0.0]))
    return (oben is not None), (c if oben is not None else None)


def boden(K, p, oben=20.0, unten=80.0):
    h = strahl(K, np.array([p[0], p[1] + oben, p[2]]), np.array([p[0], p[1] - unten, p[2]]))
    return None if h is None else float(h[2][1])


# ---------------------------------------------------------------- course
class Kurs:
    def __init__(self, route):
        sc = float(route.get("scale", 7))
        self.P = np.array([[c / sc for c in q["p"]] for q in route["points"]], float)
        self.fahrten = []                              # (start, unit 2d direction) of every path ride
        for rd in route.get("rides") or []:
            pts = np.array(rd.get("points") or [], float) / sc
            if len(pts) >= 2:
                e = (pts[1] - pts[0])[[0, 2]]
                self.fahrten.append((pts[0], e / (np.linalg.norm(e) or 1.0)))

    def naechster(self, x):
        return int(np.argmin(((self.P[:, [0, 2]] - np.asarray(x)[[0, 2]]) ** 2).sum(1)))

    def richtung(self, i):
        n = len(self.P)
        t = (self.P[min(n - 1, i + 1)] - self.P[max(0, i - 1)])[[0, 2]]
        return t / (np.linalg.norm(t) or 1.0)


def _winkel(a, b):
    a = a / (np.linalg.norm(a) or 1.0)
    b = b / (np.linalg.norm(b) or 1.0)
    return math.degrees(math.acos(max(-1.0, min(1.0, float(a @ b)))))


def _dreh2(v, grad):
    c, s = math.cos(math.radians(grad)), math.sin(math.radians(grad))
    return np.array([v[0] * c + v[1] * s, -v[0] * s + v[1] * c])


# ---------------------------------------------------------------- A5 ramps
def rampen_typ(r):
    if r.get("fly") or r.get("type") == "FLY":
        return "FLY"
    return r.get("type", "FF")


def _bahn(start, heading, prm, frames, ymin):
    h = math.radians(heading)
    d = np.array([math.sin(h), 0.0, math.cos(h)])
    fwd, fwdAcc, fwd2, fwdAcc2, vy, g, g2 = prm
    p = np.array(start, float)
    pfad, phase = [p.copy()], 1
    for f in range(frames):
        p = p + d * fwd + np.array([0.0, vy, 0.0])
        pfad.append(p.copy())
        fwd = max(0.0, fwd + fwdAcc)
        vy -= g
        if phase == 1 and vy <= 0:
            phase, fwd, fwdAcc, g = 2, fwd2, fwdAcc2, g2
        elif phase == 2:
            fwd = max(0.0, fwd + fwdAcc)
        if p[1] < ymin:
            break
    return np.array(pfad)


def sprung(K, start, heading, prm, frames=900):
    """strecke.js simulateJump in Riders units (landing check from frame 3 on) -> (path, landing point or None,
    wall hit). The free arc is computed first, the collision is tested per chunk of 16 segments."""
    B = _bahn(start, heading, prm, frames, K["lo"][:, 1].min() - 50)
    for c0 in range(3, len(B) - 1, 16):
        C = B[c0:min(len(B), c0 + 17)]
        lo, hi = C.min(0) - 0.5, C.max(0) + 0.5
        k = np.nonzero(np.all(K["hi"] >= lo, 1) & np.all(K["lo"] <= hi, 1))[0]
        if not len(k):
            continue
        sub = {"T": K["T"][k], "W": K["W"][k], "lo": K["lo"][k], "hi": K["hi"][k]}
        for j in range(len(C) - 1):
            hit = strahl(sub, C[j], C[j + 1])
            if hit:
                return list(B[:c0 + j + 1]) + [hit[2]], hit[2], hit[1]
    return list(B), None, False


def rampen_start(r, sc, heading=None):
    """15.12.: jump start = middle of the ramp's top edge (Riders units), as strecke.js rampStart (test runs: the
    ramp state begins at 0.8-1.16 of the length, height about H). Sizes as export_seaside._rampen_mass."""
    typ = "FLY" if r.get("fly") else r.get("type", "FF")
    lift = float(r.get("lift", 0.4 if "neigung" not in r else 0.15))
    if typ == "OPT":
        k = r.get("form", "kante") == "kante"
        L, H = float(r.get("length", 5.0 if k else 10.0)), (0.0 if k else float(r.get("height", 2.9)))
        lift = float(r.get("lift", 0.1)) if k else lift
    elif typ == "FLY":
        L, H = min(float(r.get("length", 12.0)), 12.0), min(float(r.get("height", 3.5)), 3.5)
    else:
        L, H = float(r.get("length", 14.0)), float(r.get("height", 4.5))
    h = math.radians(r.get("heading", 0.0) if heading is None else heading)
    p = np.array(r["p"], float) / sc
    return p + np.array([math.sin(h) * L, float(r.get("neigung", 0.0)) * L + H + lift, math.cos(h) * L])


def rampe_bewerten(K, kurs, r, sc, heading=None):
    """-> list per level {wand, winkel, land} for the ramp turned to heading"""
    typ = rampen_typ(r)
    if typ not in KICKERS and not (typ == "CUSTOM" and r.get("params")):
        return None
    lv = [r["params"]] if typ == "CUSTOM" else KICKERS[typ]
    hd = r.get("heading", 0.0) if heading is None else heading
    start = rampen_start(r, sc, hd)                            # strecke.js rampStart: middle of the top edge
    out = []
    for prm in lv:
        pfad, land, wand = sprung(K, start, hd, prm)
        w = None
        if land is not None:
            i = kurs.naechster(land)
            hr = math.radians(hd)
            w = _winkel(np.array([math.sin(hr), math.cos(hr)]), kurs.richtung(i))
        out.append({"wand": wand or land is None, "winkel": w, "land": None if land is None else [round(float(c), 1) for c in land]})
    return out


def _rampe_note(b):
    if b is None:
        return None
    wand = sum(1 for e in b if e["wand"])
    w = max((e["winkel"] or 0.0) for e in b)
    return wand, w


def rampen_drehen(route, K):
    """-> (changes [{index, id, alt, neu, vorher, nachher}], not solvable [{...}]); route is not changed"""
    sc = float(route.get("scale", 7))
    kurs = Kurs(route)
    aend, offen = [], []
    for i, r in enumerate(route.get("ramps") or []):
        if r.get("original") or rampen_typ(r) in ("FLY", "OPT"):
            continue
        b0 = rampe_bewerten(K, kurs, r, sc)
        if b0 is None:
            continue
        n0 = _rampe_note(b0)
        if n0[0] == 0 and n0[1] <= RAMPE_WINKEL:
            continue
        h0 = float(r.get("heading", 0.0))
        best = None
        for k in range(1, int(RAMPE_DREH / RAMPE_SCHRITT) + 1):
            for s in (1, -1):
                hd = h0 + s * k * RAMPE_SCHRITT
                n = _rampe_note(rampe_bewerten(K, kurs, r, sc, hd))
                if n[0] == 0 and n[1] <= RAMPE_WINKEL:
                    best = (hd, n)
                    break
            if best:
                break
        e = {"index": i, "id": r.get("id"), "alt": round(h0, 1), "vorher": {"wand": n0[0], "winkel": round(n0[1], 1)}}
        if best:
            e.update(neu=round((best[0] + 180) % 360 - 180, 1), nachher={"wand": best[1][0], "winkel": round(best[1][1], 1)})
            aend.append(e)
        else:
            offen.append(e)
    return aend, offen


# ---------------------------------------------------------------- A3 ring chains
def ketten(objs):
    """[[index into objs, ...], ...] consecutive dash rings, gap > KETTE_LUECKE = new chain"""
    out, cur = [], []
    for i, o in enumerate(objs):
        if o.get("type") != DASHRING:
            continue
        if cur and (math.dist(objs[cur[-1]]["pos"], o["pos"]) > KETTE_LUECKE
                    or bool(objs[cur[-1]].get("auto_flug")) != bool(o.get("auto_flug"))):
            out.append(cur)
            cur = []
        cur.append(i)
    if cur:
        out.append(cur)
    return out


def kette_start(route, Q):
    """ramp that starts the chain (ring 1 = Q[0]): (kind 'fly'|'opt', p, heading) or None"""
    sc = float(route.get("scale", 7))
    best = None
    for r in route.get("ramps") or []:
        typ = rampen_typ(r)
        if typ not in ("FLY", "OPT"):
            continue
        p = np.array(r["p"], float) / sc
        h = math.radians(r.get("heading", 0.0))
        f = np.array([math.sin(h), math.cos(h)])
        d = (Q[0] - p)[[0, 2]]
        l = float(np.linalg.norm(d))
        if l < START_SUCHE and (l < 10 or float(d @ f) / l > math.cos(math.radians(50))):
            if best is None or l < best[0]:
                best = (l, "fly" if typ == "FLY" else "opt", p, float(r.get("heading", 0.0)))
    if best is None:
        return None
    # ramp on a slope (Hyrule fly1 15.12., rennen_40: ground +0.30 along the heading, the flyer passed 5.2 over ring 1):
    # the launch arc follows the ground -> a virtual foot height + RING1 ahead * slope * HANG_ANTEIL
    l, kind, p, hd = best
    P = np.array([q["p"] for q in route.get("points") or []], float) / sc
    if len(P) > 2:
        i = int(np.argmin(((P[:, [0, 2]] - p[[0, 2]]) ** 2).sum(1)))
        a_, b_ = P[(i - 1) % len(P)], P[(i + 1) % len(P)]
        hz = float(np.linalg.norm((b_ - a_)[[0, 2]])) or 1.0
        hr = math.radians(hd)
        auf = float((b_ - a_)[[0, 2]] @ np.array([math.sin(hr), math.cos(hr)])) / hz      # course along the heading
        hang = (b_[1] - a_[1]) / hz * (1.0 if auf >= 0 else -1.0)
        if abs(hang) > 0.03:
            p = p.copy()
            p[1] += (RING1_FLY[0] if kind == "fly" else RING1_OPT[0]) * hang * HANG_ANTEIL
    return kind, p, hd


def gleitflug(K, A, d2, schritt=6.0, weit=360.0):
    """glide beyond the last ring A along d2 (unit 2d), falling GLEIT per unit -> (landing point, hole) where hole
    is the first point with no floor below at all (None if the floor is there all the way)"""
    d3 = np.array([d2[0], 0.0, d2[1]])
    loch = None
    w = schritt
    while w <= weit:
        x = A + d3 * w - np.array([0.0, GLEIT * w, 0.0])
        g = boden(K, x, 2.0, 400.0)
        if g is None:
            loch = loch if loch is not None else x
        elif x[1] <= g + 1.0:
            return np.array([x[0], g + 1.0, x[2]]), loch
        w += schritt
    return x, (loch if loch is not None else x)


def _landung(K, kurs, A, d2):
    """aim point beyond the last ring A along d2 (unit 2d): floor under A + d2 * LANDE_WEG (exit direction and wall
    check; the real glide is checked by gleitflug - using its far end here turned whole chains, Toxic 15.12.)"""
    x = A + np.array([d2[0], 0.0, d2[1]]) * LANDE_WEG
    g = boden(K, np.array([x[0], A[1], x[2]]), 5.0, 120.0) if K else None
    return np.array([x[0], (g if g is not None else A[1] - 15.0) + 1.0, x[2]])


def kette_pruefen(K, kurs, Q, start=None):
    """rule check of one chain (Q (n,3)) -> dict"""
    f = []
    sp = [float(np.linalg.norm(Q[i + 1] - Q[i])) for i in range(len(Q) - 1)]
    dh = [float(Q[i + 1][1] - Q[i][1]) for i in range(len(Q) - 1)]
    zur_fahrt = any(float(np.linalg.norm((Q[-1] - S)[[0, 2]])) < FAHRT_VOR + 10 for S, e in getattr(kurs, "fahrten", []))
    nah = len(Q) > 1 and float(np.linalg.norm((Q[-1] - _auf_linie(kurs, Q[-1]))[[0, 2]])) <= KURS_ENDE_SEITE + 1 \
        and abs(Q[-1][1] - _auf_linie(kurs, Q[-1])[1] - KURS_ENDE_HOCH) < 2
    fall_ende = FALL_FAHRT if (zur_fahrt or nah) else FALL_ENDE
    dreh = []
    for i in range(1, len(Q) - 1):
        dreh.append(_winkel((Q[i] - Q[i - 1])[[0, 2]], (Q[i + 1] - Q[i])[[0, 2]]))
    if any(s < ABSTAND[0] - 1 or s > ABSTAND[1] + 1 for s in sp):
        f.append("Abstand")
    if dh and dh[0] > STEIG2 + 0.5:
        f.append("Ring 2 zu hoch")
    # the final descent (all steps from there on <= 0) may fall up to FALL_ENDE (chain end lowered for the glide)
    if any(v > STEIG + 0.5 or v < (fall_ende if all(w <= 0.5 for w in dh[i + 1:]) else FALL) - 0.5
           for i, v in enumerate(dh) if i):
        f.append("Höhenstufe")
    if any(w > DREH_MAX + 1 for w in dreh):
        f.append("Drehung")
    d2 = (Q[-1] - Q[-2])[[0, 2]] if len(Q) > 1 else np.array([0.0, 1.0])
    d2 = d2 / (np.linalg.norm(d2) or 1.0)
    L = _landung(K, kurs, Q[-1], d2)
    aus = _winkel(d2, kurs.richtung(kurs.naechster(L)))
    if aus > AUSGANG_MAX + 0.5 and not zur_fahrt:
        f.append("Ausgang")
    wand = []
    if K:
        for i in range(len(Q) - 1):
            h = strahl(K, Q[i], Q[i + 1])
            if h and h[1]:
                wand.append(i)
        h = strahl(K, Q[-1], L)
        if h and h[1]:
            wand.append(len(Q) - 1)
        hang = len(Q) > 1 and am_hang(K, Q)
        if gleitflug(K, Q[-1], d2)[1] is not None and not hang:
            f.append("Gleitflug")
        g = boden(K, Q[-1], 2.0, 400.0)
        if g is not None and Q[-1][1] - g > ENDE_HOCH + 2:
            f.append("Ende hoch")
        if len(Q) > 1 and _gleit_weit(K, Q) > GLEIT_MAX + 10 and not hang:
            f.append("Gleitweg")
    for S, e in getattr(kurs, "fahrten", []):
        if len(Q) >= 3 and min(float(np.linalg.norm((q - S)[[0, 2]])) for q in Q[-3:]) <= FAHRT_SUCH:
            if float(np.linalg.norm((Q[-1] - S)[[0, 2]])) > FAHRT_VOR + 15 or Q[-1][1] - S[1] > FAHRT_HOCH + 6:
                f.append("Fahrt verfehlt")
    if K:
        pass
        if K.get("optik") is not None:
            for i in range(len(Q)):
                pts = [Q[i]] + ([Q[i] + (Q[i + 1] - Q[i]) * t for t in (0.25, 0.5, 0.75)] if i < len(Q) - 1 else [])
                if any(zu_hoch(K, q - np.array([0.0, 0.5, 0.0]))[0] for q in pts):
                    f.append("Decke")
                    break
    if wand:
        f.append("Wand")
    r1 = None
    if start:
        kind, p, hd = start
        hr = math.radians(hd)
        fv = np.array([math.sin(hr), math.cos(hr)])
        r1 = (round(float((Q[0] - p)[[0, 2]] @ fv), 1), round(float(Q[0][1] - p[1]), 1))
        soll = RING1_FLY if kind == "fly" else RING1_OPT
        if abs(r1[0] - soll[0]) > 8 or abs(r1[1] - soll[1]) > 3:
            f.append("Ring 1")
    return {"fehler": f, "abstand": [round(s) for s in sp], "dh": [round(v, 1) for v in dh],
            "dreh": [round(w) for w in dreh], "ausgang": round(aus, 1), "wand": wand, "ring1": r1}


def _gleichmaessig(Q, n, s):
    """n points along the polyline Q with spacing s (extended along the last direction)"""
    seg = np.linalg.norm(np.diff(Q, axis=0), axis=1)
    cum = np.r_[0, np.cumsum(seg)]
    out = []
    for k in range(n):
        t = k * s
        if t <= cum[-1]:
            j = min(len(seg) - 1, int(np.searchsorted(cum, t, side="right")) - 1)
            a = (t - cum[j]) / (seg[j] or 1.0)
            out.append(Q[j] + (Q[j + 1] - Q[j]) * a)
        else:
            d = Q[-1] - Q[-2]
            out.append(Q[-1] + d / (np.linalg.norm(d) or 1.0) * (t - cum[-1]))
    return out


def _bauen(R0, segs):
    R = [np.array(R0, float)]
    for d, l, dy in segs:
        R.append(R[-1] + np.array([d[0] * l, dy, d[1] * l]))
    return R


def _drehe_zu(d, ziel, max_grad):
    """unit 2d d turned towards ziel by at most max_grad"""
    w = _winkel(d, ziel)
    if w <= max_grad:
        return ziel / (np.linalg.norm(ziel) or 1.0)
    sgn = 1 if (d[0] * ziel[1] - d[1] * ziel[0]) < 0 else -1
    return _dreh2(d, sgn * max_grad)


def _vorrichtung(kurs, x, weg=50.0):
    """direction from x to the course line point ~weg further on (2d unit)"""
    j = kurs.naechster(x)
    k, s = j, 0.0
    n = len(kurs.P)
    while s < weg and k < j + n - 1:
        s += float(np.linalg.norm((kurs.P[(k + 1) % n] - kurs.P[k % n])[[0, 2]]))
        k += 1
    v = (kurs.P[k % n] - x)[[0, 2]]
    return v / (np.linalg.norm(v) or 1.0)


def kette_korrigieren(K, kurs, Q, start=None):
    """-> corrected positions (n,3) and ring rotations [(yaw, pitch)] (degrees, export_seaside convention:
    yaw = atan2(dx, dz), pitch = -atan(dy / horizontal) of the direction to the next ring).
    The chain is a start ring plus segments (horizontal direction, horizontal length, height change)."""
    Q = np.array(Q, float)
    n = len(Q)
    if n < 2:
        return Q, None
    if start:
        kind, p, hd = start
        hr = math.radians(hd)
        fv = np.array([math.sin(hr), 0.0, math.cos(hr)])
        a, hh = RING1_FLY if kind == "fly" else RING1_OPT
        if os.environ.get("FK_RING1"):                 # test only: "ahead,high,side"
            a, hh, seite = (float(v) for v in os.environ["FK_RING1"].split(","))
        else:
            seite = 0.0
        r1 = p + fv * a + np.array([-fv[2], 0.0, fv[0]]) * seite
        r1[1] = p[1] + hh
        rest = [q for q in Q[1:] if float((q - r1)[[0, 2]] @ fv[[0, 2]]) > 5]
        poly = np.array([r1] + (rest or [r1 + fv * 40]))
        d0 = fv[[0, 2]]
    else:
        poly = Q.copy()
        d0 = (Q[1] - Q[0])[[0, 2]]
        d0 = d0 / (np.linalg.norm(d0) or 1.0)
    laenge = float(np.linalg.norm(np.diff(poly[:, [0, 2]], axis=0), axis=1).sum())
    s = min(ABSTAND[1] - 3, max(ABSTAND[0] + 2, laenge / max(1, n - 1)))
    best = None
    for spitze in PROFIL_SPITZEN:
        kand = []
        for s_ in [s] + [v for v in (41.0, 46.0, 52.0, 60.0) if abs(v - s) > 2]:
            kand.append(_mit_abstand(K, kurs, poly, n, s_, d0, start, spitze))
            if kand[-1][0] < 1000 and len(kand) == 1:
                break
        kand.sort(key=lambda k: k[0])
        if best is None or kand[0][0] < best[0]:
            best = kand[0]
        if kand[0][0] < 1000 and _frei(K, kand[0][1]):
            return kand[0][1], kand[0][2]
    return best[1], best[2]


def _profil(n, spitze):
    """height change per segment (n rings): climb PROFIL_STEIG up to the peak, hold, last two segments drop"""
    dys, h = [], 0.0
    for i in range(n - 1):
        ziel = min(spitze, sum(PROFIL_STEIG[:i + 1]) if i < len(PROFIL_STEIG) else spitze)
        if n >= 5 and i >= n - 3:
            ziel = h + PROFIL_FALL
        dys.append(ziel - h)
        h = ziel
    return dys


def _frei(K, R):
    """nothing (wall, floor, ceiling) on the straight lines between the rings"""
    if not K:
        return True
    return all(strahl(K, R[i], R[i + 1]) is None for i in range(len(R) - 1))


def _mit_abstand(K, kurs, poly, n, s, d0, start, spitze=PROFIL_SPITZEN[0]):
    R = _gleichmaessig(poly, n, s)
    segs = []
    prev = d0
    prof = _profil(n, spitze)
    for i in range(1, n):
        d = (R[i] - R[i - 1])[[0, 2]]
        d = d / (np.linalg.norm(d) or 1.0)
        if i >= 2 or start:
            d = _drehe_zu(prev, d, DREH_MAX if i >= 2 else 30.0)
        dy = prof[i - 1]
        segs.append([d, s, dy])
        prev = d
    R0 = R[0]
    kandidaten = []
    for m in range(0, len(segs) + 1):                   # m = last segments that follow the course line
        sg = [[d.copy(), l, dy] for d, l, dy in segs]
        Rk, rot = _ausarbeiten(K, kurs, R0, sg, d0, n, m)
        pr = kette_pruefen(K, kurs, Rk, start)
        note = len([f for f in pr["fehler"] if f not in ("Höhenstufe",)]) * 1000 + pr["ausgang"] + m
        kandidaten.append((note, m, Rk, rot))
        if note < 1000 and m == 0:
            break
    kandidaten.sort(key=lambda k: k[0])
    return kandidaten[0][0], kandidaten[0][2], kandidaten[0][3]


def _grenze(segs, d0):
    for k in range(len(segs)):
        vor = segs[k - 1][0] if k else d0
        segs[k][0] = _drehe_zu(vor, segs[k][0], DREH_MAX if k else 50.0)


def _ausarbeiten(K, kurs, R0, segs, d0, n, m):
    R = _bauen(R0, segs)
    for k in range(len(segs) - m, len(segs)):
        segs[k][0] = _vorrichtung(kurs, R[k])
        R = _bauen(R0, segs)
    _grenze(segs, d0)
    for _ in range(int(os.environ.get("FK_RUNDEN", "16"))):
        _grenze(segs, d0)
        R = _bauen(R[0], segs)
        # exit: the last segments turn towards the course direction at the landing (<= 50 deg per ring)
        d_last = segs[-1][0]
        L = _landung(K, kurs, R[-1], d_last)
        t = kurs.richtung(kurs.naechster(L))
        if _winkel(d_last, t) > AUSGANG_MAX:
            m = min(3, len(segs))
            for k in range(len(segs) - m, len(segs)):
                anteil = (k - (len(segs) - m) + 1) / m
                vor = segs[k - 1][0] if k else d0
                ziel = _dreh2(segs[k][0], 0) * (1 - anteil) + t * anteil
                segs[k][0] = _drehe_zu(vor, ziel / (np.linalg.norm(ziel) or 1), DREH_MAX)
            continue
        # walls between rings / to the landing: turn that segment towards the course line ahead
        fix = False
        if K:
            R = _bauen(R[0], segs)
            for i in range(len(segs) + 1):
                a = R[i]
                if i < len(segs):
                    b = R[i + 1]
                else:
                    b = _landung(K, kurs, R[-1], segs[-1][0])
                h = strahl(K, a, b)
                if h and h[1]:
                    k = min(i, len(segs) - 1)
                    vor = segs[k - 1][0] if k else d0
                    segs[k][0] = _drehe_zu(vor, _vorrichtung(kurs, R[k]), DREH_MAX)
                    fix = True
                    break
        if not fix:
            break
    R = _bauen(R[0], segs)
    # floor clearance: a ring never below floor + 4 (lifts the following rings with it)
    if K:
        for i in range(n):
            g = boden(K, R[i], 30.0, 60.0)
            mind = BODEN_MIN if i else 4.0               # ring 1 sits on the launch arc right after the ramp
            if g is not None and R[i][1] < g + mind:
                dlt = g + mind - R[i][1]
                for j in range(i, n):
                    R[j] = R[j] + np.array([0.0, dlt, 0.0])
    R = np.array(R)
    if K:                                               # the line between two rings too (Windfall K1 15.12.: line
        for i in range(1, n):                           # 99->100 passed 6 below a root, the flight broke off there)
            need = 0.0
            for t in (0.2, 0.35, 0.5, 0.65, 0.8):
                q = R[i - 1] + (R[i] - R[i - 1]) * t
                g = boden(K, q, 40.0, 80.0)
                if g is not None:
                    need = max(need, g + LINIE_MIN - q[1])
            if need > 0:
                R[i - 1:] = R[i - 1:] + np.array([0.0, need, 0.0])
    if K and n >= 3:                                    # chain end low enough for a short glide (see ENDE_HOCH)
        R = _ende_senken(K, kurs, R, n)
        R = _gleit_kurz(K, kurs, R, n)
        T = kurs_ende(K, kurs, R)
        if T is not None:
            R = T
    if K and K.get("optik") is not None:               # ceiling (Dino 15.12.: the chain rose through the tunnel roof)
        R = _decke_kappen(K, R, n)
    return _drehungen(K, kurs, R)


def _ende_senken(K, kurs, R, n, extra=0.0):
    g = boden(K, R[-1], 2.0, 400.0)
    if g is None:                                       # last ring over the void beside the course (Storm Temple K2):
        g = float(kurs.P[kurs.naechster(R[-1])][1])     # course height there
    if R[-1][1] - g > ENDE_HOCH or extra > 0:
        if True:
            D = max(0.0, R[-1][1] - g - ENDE_HOCH) + extra
            for m in range(2, n):
                T = R.copy()
                for k in range(m):
                    j = n - m + k
                    T[j, 1] -= D * (k + 1) / m
                    gj = boden(K, T[j], 2.0, 400.0)
                    if gj is not None and T[j, 1] < gj + BODEN_MIN:
                        T[j, 1] = gj + BODEN_MIN
                if all(T[i + 1, 1] - T[i, 1] >= FALL_ENDE - 0.5 for i in range(n - m - 1, n - 1)) and _frei(K, T):
                    return T
    return R


KURS_ENDE_HOCH, KURS_ENDE_SEITE = 5.0, 8.0   # Storm K2 15.12.: course falls 0.42/unit, the glide only 0.29 -> the
                               # rider floated 150 far and lost speed: end rings down onto the course line


def _kurs_weiter(kurs, x, weg):
    """point on the course line ~weg further on from the point nearest x"""
    n = len(kurs.P)
    j = kurs.naechster(x)
    s = 0.0
    a = kurs.P[j]
    for k in range(j, j + n):
        b = kurs.P[(k + 1) % n]
        l = float(np.linalg.norm((b - a)[[0, 2]]))
        if s + l >= weg:
            return a + (b - a) * ((weg - s) / (l or 1.0))
        s += l
        a = b
    return a


def _auf_linie(kurs, q):
    """nearest point on the course polyline (2d distance)"""
    j = kurs.naechster(q)
    n = len(kurs.P)
    best = None
    for a, b in ((kurs.P[j - 1], kurs.P[j]), (kurs.P[j], kurs.P[(j + 1) % n])):
        ab = b - a
        t = float(np.clip(((q - a)[[0, 2]] @ ab[[0, 2]]) / ((ab[[0, 2]] @ ab[[0, 2]]) or 1.0), 0.0, 1.0))
        c = a + ab * t
        dd = float(np.linalg.norm((q - c)[[0, 2]]))
        if best is None or dd < best[0]:
            best = (dd, c)
    return best[1]


def am_hang(K, R, weit=60.0, max_hoch=15.0):
    """glide beyond the last ring stays close above a falling floor (course steeper than the glide, Storm K2):
    floor under it everywhere within weit and at most max_hoch below"""
    e = (R[-1] - R[-2])[[0, 2]]
    e = e / (np.linalg.norm(e) or 1.0)
    for w in np.arange(0.0, weit + 1, 12.0):
        x = R[-1] + np.array([e[0], 0.0, e[1]]) * w - np.array([0.0, GLEIT * w, 0.0])
        g = boden(K, x, 2.0, 200.0)
        if g is None or x[1] - g > max_hoch:
            return False
    return True


def kurs_ende(K, kurs, R):
    """glide with a hole / too long (course curving and falling away under it, Storm K2 15.12.): the last m rings
    are drawn to the course line (at most KURS_ENDE_SEITE beside it) and down to KURS_ENDE_HOCH over it -> R or None"""
    n = len(R)
    if n < 4:
        return None
    d2 = (R[-1] - R[-2])[[0, 2]]
    d2 = d2 / (np.linalg.norm(d2) or 1.0)
    if gleitflug(K, R[-1], d2)[1] is None or am_hang(K, R):     # only a glide into a hole (Storm K2)
        return None
    for m in (3, 4, 2):
        T = np.array(R, float)
        for k, j in enumerate(range(n - m, n)):
            c = _auf_linie(kurs, T[j])
            v = (T[j] - c)[[0, 2]]
            l = float(np.linalg.norm(v))
            a = (k + 1) / m
            v = v / (l or 1.0) * (l * (1 - a) + min(l, KURS_ENDE_SEITE) * a)
            T[j] = np.array([c[0] + v[0], T[j][1] * (1 - a) + (c[1] + KURS_ENDE_HOCH) * a, c[2] + v[1]])
        dh = [T[i + 1][1] - T[i][1] for i in range(n - m - 1, n - 1)]
        sp = [float(np.linalg.norm((T[i + 1] - T[i])[[0, 2]])) for i in range(n - m - 1, n - 1)]
        dreh = [_winkel((T[i] - T[i - 1])[[0, 2]], (T[i + 1] - T[i])[[0, 2]]) for i in range(n - m - 1, n - 1)]
        if min(dh) < FALL_FAHRT - 0.5 or max(dh) > STEIG + 0.5 or min(sp) < ABSTAND[0] - 1:
            continue
        if max(dreh) > DREH_MAX + 1 or not _frei(K, T):
            continue
        e = (T[-1] - T[-2])[[0, 2]]
        e = e / (np.linalg.norm(e) or 1.0)
        if am_hang(K, T) or (gleitflug(K, T[-1], e)[1] is None and _gleit_weit(K, T) <= GLEIT_MAX + 10):
            return T
    return None


def _gleit_weit(K, R):
    d2 = (R[-1] - R[-2])[[0, 2]]
    d2 = d2 / (np.linalg.norm(d2) or 1.0)
    L, _ = gleitflug(K, R[-1], d2)
    return float(np.linalg.norm((L - R[-1])[[0, 2]]))


def _gleit_kurz(K, kurs, R, n):
    """lower the chain end in 6-steps until the glide lands within GLEIT_MAX (course falling away below it)"""
    if _gleit_weit(K, R) <= GLEIT_MAX + 10 or am_hang(K, R):   # same limit as the check (chains passed before stay)
        return R
    for extra in range(6, 121, 6):
        T = _ende_senken(K, kurs, R, n, float(extra))
        if T is R:
            break
        if _gleit_weit(K, T) <= GLEIT_MAX:
            return T
        last = T
    return locals().get("last", R)


def _decke_kappen(K, R, n):
    if True:
        for _ in range(3):
            for i in range(n):
                hoch, c = zu_hoch(K, R[i])
                if hoch:
                    g = boden(K, R[i], 3.0, 200.0)
                    R[i][1] = max(c - DECKE_MIN, (g + c) / 2.0 if g is not None and c - g < BODEN_MIN + DECKE_MIN else -1e9)
            for i in range(1, n):
                for t in (0.25, 0.5, 0.75):
                    q = R[i - 1] + (R[i] - R[i - 1]) * t
                    hoch, c = zu_hoch(K, q)
                    if hoch:
                        d = q[1] - (c - DECKE_MIN)
                        R[i - 1][1] -= d
                        R[i][1] -= d
    return R


def fahrt_ende(K, kurs, R):
    """chain ending near a path ride start (FAHRT_SUCH): rings beyond the trigger go, the chain ends with rings
    descending to FAHRT_VOR before the start, FAHRT_HOCH over it, along the ride direction -> new R or None"""
    if not getattr(kurs, "fahrten", None) or len(R) < 3:
        return None
    for S, e in kurs.fahrten:
        if min(float(np.linalg.norm((q - S)[[0, 2]])) for q in R[-3:]) > FAHRT_SUCH:
            continue
        T = S - np.array([e[0], 0.0, e[1]]) * FAHRT_VOR
        T[1] = S[1] + FAHRT_HOCH
        best = None
        for j in range(len(R) - 2, 0, -1):             # latest ring j from which the approach fits the limits
            v = (T - R[j])[[0, 2]]
            dh = float(np.linalg.norm(v))
            if float(v @ e) <= 0 or dh < ABSTAND[0]:
                continue
            k = max(1, int(math.ceil(dh / (ABSTAND[1] - 7))))
            if dh / k < ABSTAND[0] - 1 or (T[1] - R[j][1]) / k < FALL_FAHRT:
                continue
            if _winkel((R[j] - R[j - 1])[[0, 2]], v) > DREH_MAX or _winkel(v, e) > 35:
                continue
            neu = np.array(list(R[:j + 1]) + [R[j] + (T - R[j]) * (i / k) for i in range(1, k + 1)])
            if _frei(K, neu[j:]):
                best = neu
                break
        if best is not None:
            return best
    return None


def _drehungen(K, kurs, R):
    n = len(R)
    rot = []
    if QUER_JE_GRAD:                                    # inside cut of the flyer in turns (see QUER_JE_GRAD)
        yaw = [math.atan2(*(R[min(i + 1, n - 1)] - R[min(i, n - 2)])[[0, 2]]) for i in range(n)]
        off = 0.0
        for i in range(1, n):
            dreh = math.degrees((yaw[i] - yaw[i - 1] + math.pi) % (2 * math.pi) - math.pi)
            off = max(-QUER_MAX, min(QUER_MAX, off + QUER_JE_GRAD * dreh))
            links = np.array([math.cos(yaw[i]), 0.0, -math.sin(yaw[i])])     # up x forward (+yaw turns this way)
            R[i] = R[i] + links * off
    for i in range(n):
        if i < n - 1:
            d = R[i + 1] - R[i]
            if i and AUSLOESE:                          # horizontal aim from where the ring fires (see AUSLOESE)
                e = (R[i] - R[i - 1])[[0, 2]]
                e = e / (np.linalg.norm(e) or 1.0)
                q = R[i + 1][[0, 2]] - (R[i][[0, 2]] - e * AUSLOESE)
                d = np.array([q[0], d[1], q[1]]) * (np.linalg.norm(d[[0, 2]]) / (np.linalg.norm(q) or 1.0))
        else:
            e2 = (R[-1] - R[-2])[[0, 2]]
            hz2 = float(np.linalg.norm(e2)) or 1.0
            L = _landung(K, kurs, R[-1], e2 / hz2)
            t = kurs.richtung(kurs.naechster(L))
            for S, e in getattr(kurs, "fahrten", []):  # aimed at a ride trigger: keep its direction
                if float(np.linalg.norm((S - R[-1])[[0, 2]])) < FAHRT_VOR + 10:
                    t = e
            d = np.array([t[0], (R[-1][1] - R[-2][1]) / hz2, t[1]])
        hz = math.hypot(d[0], d[2]) or 1e-6
        rot.append((round(math.degrees(math.atan2(d[0], d[2])), 1),
                    round(-math.degrees(math.atan2(d[1], hz)) - (PITCH_HUB if i < n - 1 else 0.0), 1)))
    return R, rot


def ringe_korrigieren(route, K, objs=None):
    """-> (new objects list, log [{kette, ring, alt, neu}], checks before/after). objs: default route objects"""
    objs = [dict(o) for o in (objs if objs is not None else route.get("objects", []))]
    kurs = Kurs(route)
    log, pruef = [], []
    for kn, idx in enumerate(ketten(objs)):
        Q = np.array([objs[i]["pos"] for i in idx], float)
        if len(Q) < 2:
            continue
        st = kette_start(route, Q)
        vor = kette_pruefen(K, kurs, Q, st)
        if all(objs[i].get("fest") for i in idx):       # hand-placed chain (Dino 15.12., approved plan): positions
            R, rot = _drehungen(K, kurs, Q)            # stay, only the rotations (last ring along the course)
            for k, i in enumerate(idx):
                if objs[i].get("fest_dreh"):           # written back from an export (15.12.): rotation stays as stored
                    continue
                objs[i]["yaw"], objs[i]["pitch"] = rot[k]
            pruef.append({"kette": kn, "vorher": vor, "nachher": vor, "start": st and st[0], "fest": True})
            continue
        if not vor["fehler"]:
            pruef.append({"kette": kn, "vorher": vor, "nachher": vor, "start": st and st[0]})
            continue
        R, rot = kette_korrigieren(K, kurs, Q, st)
        F = fahrt_ende(K, kurs, R)
        if F is not None:                              # ends at a ride trigger (rings beyond it go, see FAHRT_*)
            R, rot = _drehungen(K, kurs, F)
            while len(R) > len(idx):                   # more rings needed: copies of the chain's last ring object
                objs.append(dict(objs[idx[-1]]))
                idx = list(idx) + [len(objs) - 1]
            for i in idx[len(R):]:
                objs[i]["_weg"] = True
                log.append({"kette": kn, "ring": idx.index(i), "alt": {"pos": list(objs[i]["pos"])}, "neu": None,
                            "auto": bool(objs[i].get("auto_flug"))})
            idx = idx[:len(R)]
        nach = kette_pruefen(K, kurs, R, st)
        for k, i in enumerate(idx):
            o = objs[i]
            neu = [round(float(c), 2) for c in R[k]]
            alt = (list(o["pos"]), o.get("yaw"), o.get("pitch"))
            o["pos"] = neu
            o["yaw"], o["pitch"] = rot[k]
            log.append({"kette": kn, "ring": k, "alt": {"pos": alt[0], "yaw": alt[1], "pitch": alt[2]},
                        "neu": {"pos": neu, "yaw": rot[k][0], "pitch": rot[k][1]}, "auto": bool(o.get("auto_flug"))})
        pruef.append({"kette": kn, "vorher": vor, "nachher": nach, "start": st and st[0]})
    # single dash rings right on a chain (Sunset 15.12., user: "ein Fly-Ring zu viel": a left-over ring of the old
    # chain sat between ring 2 and 3 of the corrected one) are dropped
    ch = [c for c in ketten(objs) if len(c) >= 2]
    for c in ketten(objs):
        if len(c) != 1:
            continue
        q = np.array(objs[c[0]]["pos"], float)
        for k in ch:
            Q = np.array([objs[i]["pos"] for i in k if not objs[i].get("_weg")], float)
            nah = min(float(np.linalg.norm(q - (Q[i] + (Q[i + 1] - Q[i]) * t)))
                      for i in range(len(Q) - 1) for t in np.linspace(0, 1, 9))
            if nah < EINZEL_NAH:
                objs[c[0]]["_weg"] = True
                log.append({"kette": -1, "ring": 0, "alt": {"pos": list(objs[c[0]]["pos"])}, "neu": None, "auto": False})
                break
    objs = [o for o in objs if not o.pop("_weg", False)]
    return objs, log, pruef
