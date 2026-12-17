"""Rooftop Run as a lap around the giant clock tower (user 2026-12-07): the walls / aqueduct / castle part
comes from the approved draft (work/verlauf_vorschlaege/s3_rooftoprunde.json, verlauf.py on the wall tops),
this script adds the 3D part the drawing tool cannot do:

- the spiral ramp: two turns around the tower, ridden by the player (fixed heights, visible band)
- the "spring": straight up along the tower to the top (path ride)
- the grind: from the top down in an arc back to the walls (path ride, same ride as the spring)

and writes work/verlauf_vorschlaege/s3_rooftoprunde_verlauf_linie.json with "marken" (line sample index
ranges: "fest" = fixed heights with band, "fahrt_3d" = path ride along the line's own heights).

    python tools/rooftop_runde_linie.py
"""
import json
import os

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERLAUF = os.path.join(ROOT, "work", "verlauf_vorschlaege")

TURM = np.array([-401.0, -1400.0])     # clock tower centre (Gens units, euc200)
R_SPIRALE = 72.0                         # spiral radius: tower ~40 incl. ledges + half band width
WINDUNGEN = 2.0
STEIG = 0.22                             # spiral slope
OBEN = 560.0                             # top platform under the spire (spring target)
SCHRITT = 20.0                           # sample spacing like verlauf.py
GRIND = [(-300, -1290, 0.85), (-335, -1200, 0.64), (-255, -1145, 0.45), (-180, -1205, 0.28), (-195, -1300, 0.1)]
START_PUNKT = 2                          # draft point the lap starts at (start grid on the east wall)


def spline3(W, schritt):
    """open Catmull-Rom through 3D points, sampled every ~schritt (3D length)"""
    W = np.asarray(W, float)
    W = np.vstack([2 * W[0] - W[1], W, 2 * W[-1] - W[-2]])
    out = []
    for i in range(1, len(W) - 2):
        p0, p1, p2, p3 = W[i - 1], W[i], W[i + 1], W[i + 2]
        k = max(int(np.linalg.norm(p2 - p1) / schritt), 1)
        for t in np.arange(k) / k:
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(W[-2])
    return np.array(out)


def main():
    cfg = json.load(open(os.path.join(VERLAUF, "s3_rooftoprunde.json"), encoding="utf-8"))
    lin = json.load(open(os.path.join(VERLAUF, "s3_rooftoprunde_verlauf_linie.json")))
    R, H = np.array(lin["punkte"], float), np.array(lin["hoehen"], float)
    namen = [p[2] if len(p) > 2 else "" for p in cfg["punkte"]]
    fuss = np.array(cfg["punkte"][namen.index("Uhrturm-Fuss")][:2], float)
    i_fuss = int(np.argmin(np.linalg.norm(R - fuss, axis=1)))
    i_start = int(np.argmin(np.linalg.norm(R - np.array(cfg["punkte"][0][:2], float), axis=1)))
    stadt = np.column_stack([R[:i_fuss + 1, 0], H[:i_fuss + 1], R[:i_fuss + 1, 1]])     # start .. foot
    # ---- spiral: from the foot onto the circle, turning the way the line arrives
    a0 = np.arctan2(stadt[-1, 2] - TURM[1], stadt[-1, 0] - TURM[0])
    d_in = stadt[-1, [0, 2]] - stadt[-4, [0, 2]]
    radial = np.array([np.cos(a0), np.sin(a0)])
    sinn = 1.0 if (radial[0] * d_in[1] - radial[1] * d_in[0]) > 0 else -1.0      # counter-/clockwise
    # end the spiral facing the "(Grind)" point (the spring there, the grind leaves toward the east wall):
    # the number of turns nearest to WINDUNGEN that ends at that angle
    gp0 = np.array(cfg["punkte"][namen.index("(Grind)")][:2], float) - TURM
    a_z = np.arctan2(gp0[1], gp0[0])
    rest = ((a_z - a0) * sinn) % (2 * np.pi) / (2 * np.pi)
    windungen = min((w for w in (np.floor(WINDUNGEN) - 1 + rest, np.floor(WINDUNGEN) + rest)), key=lambda w: abs(w - WINDUNGEN))
    L_sp = 2 * np.pi * R_SPIRALE * windungen
    n_sp = int(L_sp / SCHRITT)
    t = np.arange(1, n_sp + 1) / n_sp
    a = a0 + sinn * t * 2 * np.pi * windungen
    r = R_SPIRALE + (np.linalg.norm(stadt[-1, [0, 2]] - TURM) - R_SPIRALE) * np.clip(1 - t * 6, 0, 1)
    y0 = stadt[-1, 1]
    spirale = np.column_stack([TURM[0] + np.cos(a) * r, y0 + t * L_sp * STEIG, TURM[1] + np.sin(a) * r])
    # ---- spring: straight up along the tower face (a little forward, the line needs horizontal length)
    e = spirale[-1]
    tang = np.array([-np.sin(a[-1]), np.cos(a[-1])]) * sinn
    rad = np.array([np.cos(a[-1]), np.sin(a[-1])])
    feder = [e + np.array([tang[0], 0, tang[1]]) * 12 + np.array([0, (OBEN - e[1]) * f, 0]) + np.array([rad[0], 0, rad[1]]) * 8 * f
             for f in (0.35, 0.75, 1.0)]
    oben = feder[-1]
    # ---- grind: from the top outward and down in an arc to the draft's "(Grind)" point, then onto the wall
    gp = np.array(cfg["punkte"][namen.index("(Grind)")][:2], float)
    ziel = np.column_stack([R[i_start:i_start + 4, 0], H[i_start:i_start + 4], R[i_start:i_start + 4, 1]]) \
        if i_start + 4 < len(R) else np.column_stack([R[:4, 0], H[:4], R[:4, 1]])
    # a wide descending loop south of the tower (inside the walls, it does not cross the lap), then onto
    # the east wall heading north (fixed points, Gens units; height share between the wall and the top)
    hz = float(ziel[2, 1])
    wege = [oben]
    for (x, z, h) in GRIND:
        wege.append([x, hz + (OBEN - hz) * h, z])
    wege += [ziel[2]]
    grind = spline3(wege, SCHRITT)
    # ---- the lap: start .. foot | spiral | spring + grind | (back at the start)
    teile = [stadt[i_start + 2:], spirale, np.array(feder), grind[1:-1]]
    L3 = np.vstack(teile)
    n_st, n_sp_, n_fe = len(stadt) - i_start - 2, len(spirale), len(feder)
    fest = [n_st - 1, n_st + n_sp_ - 1]
    fahrt = [n_st + n_sp_ - 1, len(L3) - 1]
    # rotate so the lap begins at draft point START_PUNKT (start grid on the wall, not behind the grind)
    s0 = int(np.argmin(np.linalg.norm(L3[:n_st, [0, 2]] - np.array(cfg["punkte"][START_PUNKT][:2], float), axis=1)))
    L3 = np.roll(L3, -s0, 0)
    fest = [fest[0] - s0, fest[1] - s0]
    fahrt = [fahrt[0] - s0, (fahrt[1] - s0) % len(L3)]
    seg = np.linalg.norm(np.diff(np.vstack([L3, L3[:1]])[:, [0, 2]], axis=0), axis=1)
    out = {"punkte": L3[:, [0, 2]].tolist(), "hoehen": L3[:, 1].tolist(), "laenge": float(seg.sum()),
           "marken": {"fest": [fest], "fahrt_3d": [fahrt]},
           "turm": {"mitte": TURM.tolist(), "radius": R_SPIRALE, "oben": OBEN}}
    json.dump(out, open(os.path.join(VERLAUF, "s3_rooftoprunde3d_verlauf_linie.json"), "w"))
    json.dump(cfg, open(os.path.join(VERLAUF, "s3_rooftoprunde3d.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    L_fahr = seg[:fahrt[0]].sum() if fahrt[0] > 0 else 0
    print("Runde: %d Punkte, %.0f Gens waagerecht (Mauern %.0f, Spirale %.0f), Spirale %.0f -> %.0f hoch, Feder bis %.0f, Grind %d Punkte"
          % (len(L3), seg.sum(), np.linalg.norm(np.diff(stadt[:, [0, 2]], axis=0), axis=1).sum(), L_sp, y0, spirale[-1, 1], OBEN, len(grind)))
    print("Windungen %.2f" % windungen, "fest", fest, "fahrt", fahrt, "Richtung", "gegen" if sinn > 0 else "mit", "Uhrzeigersinn (x/z)")


if __name__ == "__main__":
    main()
