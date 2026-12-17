"""SEGA Legends (sega_mix_bau), City Escape part: houses and walls cut a few units under the street, a wide flat
street surface under them (user 15.12. via main session: "können wir die Dreiecke nicht auch verringern, indem wir
die Gebäude kürzen? ... dann sieht es so aus, als stünden die Gebäude auf dem Boden, statt dass sie schweben").

Works on level.bin/level.json of a track folder (default: a COPY for the test export; the library folder only by
hand). Usage: python tools/sega_ce_kuerzen.py <track folder>
  * facades f1-f6 and the deck sides (scity128_44) of City Escape: everything below (local street height - CUT)
    is clipped away (triangles cut at the plane, uv / colour interpolated); the cloud sea stays
  * surface: from the sidewalk edge (ROAD_HALF + 7) out to ROAD_HALF + BREIT on both sides, City Escape road
    texture scity128_1, follows the street height, solid floor; outer edge a short skirt (SCHUERZE) down
  * pieces that would come near another part of the course (other index, within ROAD_HALF + 12) are left out"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rezept  # noqa: E402

SC = 7.0
ROAD_HALF = 30.0
CUT = 2.0                 # Riders units under the street surface
BREIT = 48.0              # surface reaches ROAD_HALF + BREIT from the course line
SCHUERZE = 4.0
LIFT = 15.0               # design_tracks.LIFT (level units)
SCHNEIDEN = ("scity128_44", "scity128_26", "scity128_10", "scity128_13", "scity128_35", "scity128_37", "scity128_3")
FLAECHE, RAND = "scity128_1", "scity128_44"


def laden(d):
    meta = json.load(open(os.path.join(d, "level.json")))
    b = open(os.path.join(d, "level.bin"), "rb").read()
    nv, nt = meta["vertices"], meta["triangles"]
    assert nv == 3 * nt
    A = {"pos": np.frombuffer(b, "<f4", nv * 3, 0).reshape(nt, 3, 3).copy(),
         "col": np.frombuffer(b, np.uint8, nv * 4, nv * 12).reshape(nt, 3, 4).copy(),
         "uv": np.frombuffer(b, "<f4", nv * 2, nv * 16).reshape(nt, 3, 2).copy(),
         "lay": np.frombuffer(b, np.uint8, nt, nv * 24).copy(),
         "flg": np.frombuffer(b, np.uint8, nt, nv * 24 + nt).copy(),
         "mat": np.frombuffer(b, "<u2", nt, nv * 24 + 2 * nt).copy()}
    return meta, A


def speichern(d, meta, A):
    # 15.12.: sort stably by material and write the draw ranges like every other track (export_level format:
    # one [first, count] per material). Without ranges the BOOST editor and other readers could not open the level.
    o = np.argsort(A["mat"], kind="stable")
    A = {k: v[o] for k, v in A.items()}
    n = len(A["pos"])
    meta["triangles"], meta["vertices"] = n, 3 * n
    cnt = np.bincount(A["mat"].astype(np.int64), minlength=len(meta["materials"]))
    meta["ranges"] = [[int(a), int(c)] for a, c in zip(np.concatenate([[0], np.cumsum(cnt)[:-1]]), cnt)]
    raw = (A["pos"].astype("<f4").tobytes() + A["col"].astype(np.uint8).tobytes() + A["uv"].astype("<f4").tobytes()
           + A["lay"].astype(np.uint8).tobytes() + A["flg"].astype(np.uint8).tobytes() + A["mat"].astype("<u2").tobytes())
    open(os.path.join(d, "level.bin"), "wb").write(raw)
    json.dump(meta, open(os.path.join(d, "level.json"), "w"), indent=1)


def kurs(d):
    import build_sega
    route = json.load(open(os.path.join(d, "route.json")))
    P = np.array([q["p"] for q in route["points"]], float)
    P[:, 1] -= LIFT
    P /= SC
    import design_tracks as dt
    C = dt.expand(dt.TRACKS[build_sega.NAME]["pts"])
    _Q, parts = dt.closed_spline(C, dt.STEP, closed=False)
    return P, np.array(parts[:len(P)])


def schneiden(tri, h):
    """keep the part of a triangle above y = h: list of (pos 3x3, uv 3x2, col 3x4) triangles"""
    p, u, c = tri
    oben = p[:, 1] >= h
    if oben.all():
        return [tri]
    if not oben.any():
        return []
    poly = []
    for i in range(3):
        j = (i + 1) % 3
        if oben[i]:
            poly.append((p[i], u[i], c[i].astype(float)))
        if oben[i] != oben[j]:
            t = (h - p[i, 1]) / (p[j, 1] - p[i, 1])
            poly.append((p[i] + (p[j] - p[i]) * t, u[i] + (u[j] - u[i]) * t, c[i] + (c[j].astype(float) - c[i]) * t))
    out = []
    for k in range(1, len(poly) - 1):
        q = [poly[0], poly[k], poly[k + 1]]
        out.append((np.array([x[0] for x in q]), np.array([x[1] for x in q]), np.array([x[2] for x in q])))
    return out


@rezept.schritt("sega_ce_kuerzen.main", lambda a: a[0])
def main(d):
    """15.12. (D3): recorded in nachschritte.json, so the recipe (bake + steps) gives the shortened level too"""
    meta, A = laden(d)
    mats = [m["texture"] for m in meta["materials"]]
    P, parts = kurs(d)
    ce = np.where(parts == 0)[0]
    Pce = P[ce]
    n0 = len(A["pos"])
    sel = np.isin(A["mat"], [mats.index(t) for t in SCHNEIDEN if t in mats])
    # local street height: nearest City Escape course point (xz) of the triangle centre
    mitte = A["pos"][sel].mean(1) / SC
    j = np.argmin(((mitte[:, None, [0, 2]] - Pce[None, :, [0, 2]]) ** 2).sum(-1), 1)
    hcut = (Pce[j, 1] - CUT) * SC
    neu = {k: [] for k in A}
    idx = np.where(sel)[0]
    weg = np.zeros(n0, bool)
    for t, h in zip(idx, hcut):
        if A["pos"][t][:, 1].min() >= h:
            continue
        weg[t] = True
        for p, u, c in schneiden((A["pos"][t], A["uv"][t], A["col"][t]), h):
            neu["pos"].append(p); neu["uv"].append(u); neu["col"].append(np.clip(np.round(c), 0, 255))
            neu["lay"].append(A["lay"][t]); neu["flg"].append(A["flg"][t]); neu["mat"].append(A["mat"][t])
    n_schnitt = len(neu["pos"])
    # street surface + skirt
    import build_moonlit as bm
    pts = bm.dense(Pce, 3.0, closed=False)
    hF, hS = bm.frames(pts, closed=False)
    andere = np.delete(np.arange(len(P)), np.arange(max(0, ce[0] - 2), ce[-1] + 3))
    PA = P[andere][:, [0, 2]]
    for t in (FLAECHE, RAND):
        if t not in mats:
            mats.append(t)
            meta["materials"].append({"texture": t, "file": "tex/%s.png" % t, "water": False})
    mf, mr = mats.index(FLAECHE), mats.index(RAND)
    lay0 = int(np.bincount(A["lay"][sel]).argmax()) if sel.any() else 0
    n_fl = 0

    def quad(q, m, flg, uvs):
        for a, b, c in ((0, 1, 2), (0, 2, 3)):
            neu["pos"].append(np.array([q[a], q[b], q[c]]) * SC)
            neu["uv"].append(np.array([uvs[a], uvs[b], uvs[c]], float))
            neu["col"].append(np.full((3, 4), 255.0)); neu["lay"].append(lay0); neu["flg"].append(flg); neu["mat"].append(m)
    for i in range(len(pts) - 1):
        k = i + 1
        for sgn in (1, -1):
            a0, a1 = pts[i] + hS[i] * sgn * (ROAD_HALF + 6), pts[k] + hS[k] * sgn * (ROAD_HALF + 6)
            b0, b1 = pts[i] + hS[i] * sgn * (ROAD_HALF + BREIT), pts[k] + hS[k] * sgn * (ROAD_HALF + BREIT)
            ecken = np.array([a0, a1, b1, b0])
            if len(PA) and (np.linalg.norm(PA[None, :, :] - ecken[:, None, [0, 2]], axis=2) < ROAD_HALF + 12).any():
                continue
            y0, y1 = pts[i][1] - 0.15, pts[k][1] - 0.15
            q = [a0 * [1, 0, 1] + [0, y0, 0], a1 * [1, 0, 1] + [0, y1, 0], b1 * [1, 0, 1] + [0, y1, 0], b0 * [1, 0, 1] + [0, y0, 0]]
            if sgn < 0:
                q = q[::-1]
            quad(q, mf, 0, [(x[0] / 20, x[2] / 20) for x in q])
            r = [b0 * [1, 0, 1] + [0, y0, 0], b1 * [1, 0, 1] + [0, y1, 0], b1 * [1, 0, 1] + [0, y1 - SCHUERZE, 0], b0 * [1, 0, 1] + [0, y0 - SCHUERZE, 0]]
            if sgn > 0:
                r = r[::-1]
            quad(r, mr, 2, [(0, 0), (1, 0), (1, SCHUERZE / 16), (0, SCHUERZE / 16)])
            n_fl += 1
    bleib = ~weg
    for k in A:
        add = np.array(neu[k]).astype(A[k].dtype) if neu[k] else np.zeros((0,) + A[k].shape[1:], A[k].dtype)
        A[k] = np.concatenate([A[k][bleib], add])
    speichern(d, meta, A)
    print("City Escape gekürzt: %d Dreiecke geschnitten -> %d Reststücke, Straßenfläche %d Stücke; Dreiecke %d -> %d"
          % (int(weg.sum()), n_schnitt, n_fl, n0, len(A["pos"])))


if __name__ == "__main__":
    main(sys.argv[1])
