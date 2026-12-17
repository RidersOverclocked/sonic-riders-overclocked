"""Rough draft of Sunset Heights (Baukasten plan strecken/sunset_heights_bau).

The drivable road is a chain of Baukasten primitives (Shadow highway asphalt), closed exactly;
the city around it are pieces cut from Shadow's Westopolis / Lethal Highway / Central City.
Sequence (design): start bridge over the rooftops -> down through an office hall -> spiral down
through a car park -> street canyon -> long ramp back up to the start.
Writes bauplan.json (editable in Baukasten.html), bakes the level and writes route.json.
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import baukasten as bk  # noqa: E402

TRACK = "sunset_heights_bau"
LIB = bk.LIB
ROAD_W, RAIL = 420, 35
Y0 = 2400                       # start bridge height (Shadow units)
ROAD_TEX = {"name": "s0202_nn002", "url": "_shadow/stg0202/tex/s0202_nn002.png"}
GROUND_TEX = {"name": "s0100_nn004", "url": "_shadow/stg0100/tex/s0100_nn004.png"}
FACADES = [{"name": n, "url": "_shadow/stg0100/tex/%s.png" % n} for n in ("s0100_nn015", "s0100_nn034", "s0100_nn014", "s0100_nn039", "s0100_nn046")]
ROOF_TEX = {"name": "s0100_nn033", "url": "_shadow/stg0100/tex/s0100_nn033.png"}
PARK_TEX = {"name": "s0100_nn044", "url": "_shadow/stg0100/tex/s0100_nn044.png"}
OFFICE_TEX = {"name": "s0100_nn022", "url": "_shadow/stg0100/tex/s0100_nn022.png"}
HALL_TEX = {"name": "s0100_nn011", "url": "_shadow/stg0400/tex/s0100_nn011.png"}
LIFT = 15


CLEAR_SIDE = ROAD_W / 2 + 140     # free space beside the road centre (Shadow units)
CLEAR_BELOW, CLEAR_ABOVE = 60, 650


def world_tris(pc, it):
    m = bk.inst_matrix(it)
    P = np.concatenate([p[2] for p in bk.piece_parts(pc)])
    return (P.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)


def centreline(segs, pieces, step):
    """dense road centre points [(x, y, z)] of the primitive chain"""
    out = []
    for it, (p0, y0), (p1, y1), ln in segs:
        prm = pieces[it["piece"]]["params"]
        typ = pieces[it["piece"]]["type"]
        m = bk.inst_matrix(it)
        n = max(1, int(ln // step))
        for k in range(n):
            t = k / n
            if typ == "road":
                loc = [0, prm.get("rise", 0) * t, prm["length"] * t]
            else:
                A = math.radians(prm["angle"]) * t
                sg = 1 if prm["angle"] >= 0 else -1
                loc = [sg * (prm["radius"] - prm["radius"] * math.cos(A)), prm.get("rise", 0) * t, prm["radius"] * math.sin(abs(A))]
            out.append(m[:3, :3] @ np.array(loc) + m[:3, 3])
    return np.array(out)


def corridor_hits(Q, centre):
    """bool per point of Q: inside the driving corridor (beside and above the road)"""
    hit = np.zeros(len(Q), bool)
    for i in range(0, len(Q), 4096):
        q = Q[i:i + 4096]
        d = np.hypot(q[:, None, 0] - centre[None, :, 0], q[:, None, 2] - centre[None, :, 2])
        near = d < CLEAR_SIDE
        dy = q[:, None, 1] - centre[None, :, 1]
        hit[i:i + 4096] = (near & (dy > -CLEAR_BELOW) & (dy < CLEAR_ABOVE)).any(1)
    return hit


def main():
    path = os.path.join(LIB, TRACK, "bauplan.json")
    plan = json.load(open(path, encoding="utf-8"))
    pieces = {k: v for k, v in plan["pieces"].items() if v["kind"] == "cut"}   # keep the cut pieces
    placed = []
    prim_ids = {}

    def prim(typ, **params):
        key = typ + json.dumps(params, sort_keys=True)
        if key not in prim_ids:
            pid = "g%02d" % len(prim_ids)
            base = {"road": dict(width=ROAD_W, rise=0, rail=RAIL), "curve": dict(width=ROAD_W, rise=0, rail=RAIL),
                    "hall": dict(pillars=500)}.get(typ, {})
            base.update(params)
            names = {"road": "Fahrbahn", "curve": "Kurve", "hall": "Halle"}
            tex = HALL_TEX if typ == "hall" else ROAD_TEX
            pieces[pid] = {"kind": "prim", "name": names.get(typ, typ) + " " + "/".join(str(round(v)) for v in base.values()),
                           "type": typ, "params": base, "texture": tex}
            prim_ids[key] = pid
        return prim_ids[key]

    # ---------------------------------------------------------------- road chain (turtle)
    def chain(seq):
        """seq: [(type, params)] -> list of (piece id, pose before, pose after, length)"""
        pos, yaw = np.array([0.0, Y0, 0.0]), 0.0
        out = []
        for typ, prm in seq:
            pid = prim(typ, **prm)
            pc = pieces[pid]
            anc = bk.prim_geometry(typ, pc["params"])[2]
            it = {"piece": pid, "pos": pos.tolist(), "yaw": math.degrees(yaw), "pitch": 0, "roll": 0, "scale": 1}
            m = bk.inst_matrix(it)
            end = m[:3, :3] @ np.array(anc[1]["p"]) + m[:3, 3]
            ln = prm.get("length") or abs(math.radians(prm["angle"])) * prm["radius"]
            out.append((it, (pos.copy(), yaw), (end, yaw + anc[1]["yaw"]), ln))
            pos, yaw = end, yaw + anc[1]["yaw"]
        return out, pos, yaw

    def sequence(c_len, d_len, ramp_rise):
        R = 1300
        return [
            ("road", dict(length=2600)),                                   # 0 start / finish bridge
            ("road", dict(length=1600, rise=-200)),                        # 1 over the rooftops
            ("curve", dict(radius=R, angle=90, rise=-100)),                # 2
            ("road", dict(length=900, rise=-200)),                         # 3
            ("curve", dict(radius=1600, angle=-35)),                       # 4 S-bend between towers
            ("curve", dict(radius=1600, angle=35)),                        # 5
            ("road", dict(length=1400, rise=-300)),                        # 6 office hall
            ("curve", dict(radius=R, angle=90, rise=-100)),                # 7
            ("road", dict(length=500)),                                    # 8
            ("curve", dict(radius=650, angle=360, rise=-700)),            # 9 car park spiral
            ("road", dict(length=c_len)),                                  # 10 street canyon
            ("curve", dict(radius=R, angle=90, rise=250)),                 # 11
            ("curve", dict(radius=1600, angle=35, rise=200)),              # 12 S-bend back
            ("curve", dict(radius=1600, angle=-35, rise=200)),             # 13
            ("road", dict(length=d_len, rise=ramp_rise)),                  # 14 long ramp up
            ("curve", dict(radius=R, angle=90, rise=250)),                 # 15 into the start straight
        ]

    # solve closure: lengths of the street canyon (heading after 2 turns) and of the ramp
    c_len, d_len = 3600.0, 2400.0
    for _ in range(20):
        segs, end, yaw = chain(sequence(c_len, d_len, 0))
        # heading of segment 10 (street canyon) and 14 (ramp)
        h10 = segs[10][1][1]
        h14 = segs[14][1][1]
        e = end - np.array([0, Y0, 0])
        A = np.array([[math.sin(h10), math.sin(h14)], [math.cos(h10), math.cos(h14)]])
        dl = np.linalg.solve(A, -np.array([e[0], e[2]]))
        c_len, d_len = c_len + dl[0], d_len + dl[1]
        if np.hypot(e[0], e[2]) < 0.01:
            break
    segs, end, yaw = chain(sequence(c_len, d_len, 0))
    rise = Y0 - end[1]   # remainder of the climb on the long ramp
    segs, end, yaw = chain(sequence(c_len, d_len, rise))
    print(f"closure error {np.linalg.norm(end - np.array([0, Y0, 0])):.3f}, heading {math.degrees(yaw) % 360:.2f}, "
          f"street {c_len:.0f}, ramp {d_len:.0f} (+{rise:.0f})")
    for it, *_ in segs:
        placed.append(it)
    lap = sum(s[3] for s in segs)
    centre = centreline(segs, pieces, 60)

    def clear(pid, it):
        """True when no triangle of the placed piece reaches into the driving corridor"""
        Q = world_tris(pieces[pid], it).reshape(-1, 3)
        return not corridor_hits(Q, centre).any()

    # ---------------------------------------------------------------- scenery
    def pose_at(i, f=0.5):
        (p0, y0), (p1, y1), ln = segs[i][1], segs[i][2], segs[i][3]
        return p0 + (p1 - p0) * f, y0 + (y1 - y0) * f

    def place_scenery(pid, i, side, offset, y_road_to_piece, extra_yaw=0.0, f=0.5):
        """put cut piece pid beside segment i: side +1 = inside of the loop, -1 = outside"""
        p, yw = pose_at(i, f)
        n_in = np.array([math.cos(yw), 0, -math.sin(yw)])
        for k in range(12):                         # push outwards until it leaves the corridor
            pos = p + n_in * side * (offset + 350 * k)
            pos[1] = p[1] + y_road_to_piece
            it = {"piece": pid, "pos": pos.tolist(), "yaw": math.degrees(yw) + extra_yaw, "pitch": 0, "roll": 0, "scale": 1}
            if clear(pid, it):
                placed.append(it)
                return
        print(f"  {pieces[pid]['name']} at segment {i}: no free spot, left out")

    def road_info(pid, textures):
        """centre, direction and floor height of the piece's own road (relative to its pivot)"""
        pc = pieces[pid]
        L = bk.load_level(pc["source"])
        sel = bk.cut_mask(L, pc["box"], pc.get("layers"))
        names = [m["texture"] for m in L["meta"]["materials"]]
        road = sel & np.isin(L["mat"], [i for i, n in enumerate(names) if n in textures])
        C = L["pos"][road].mean(1) - np.array(pc["pivot"])
        c = C.mean(0)
        u, s, vt = np.linalg.svd(C[:, [0, 2]] - c[[0, 2]], full_matrices=False)
        d = vt[0]
        return c, math.atan2(d[0], d[1]), float(np.median(C[:, 1]))

    # street canyon: Westopolis main street aligned with segment 10, its street under our road
    c, ang, fy = road_info("w_strasse", {"s0100_nn004", "s0100_nn002", "s0100_nn003"})
    p, yw = pose_at(10)
    yaw_deg = math.degrees(yw - ang)
    R = bk.inst_matrix({"pos": [0, 0, 0], "yaw": yaw_deg})[:3, :3]
    pos = p - R @ c
    pos[1] = p[1] - fy - 8
    placed.append({"piece": "w_strasse", "pos": pos.tolist(), "yaw": yaw_deg, "pitch": 0, "roll": 0, "scale": 1, "carve": True})
    # second copy further along, turned around, so the canyon is lined on its whole length
    p2, _ = pose_at(10, 0.85)
    pos2 = p2 - R @ c
    pos2[1] = pos[1]
    placed.append({"piece": "w_strasse", "pos": pos2.tolist(), "yaw": yaw_deg, "pitch": 0, "roll": 0, "scale": 1, "carve": True})

    street_y = segs[10][1][0][1]

    def seg_eval(i, t):
        """exact point and heading on road segment i at fraction t"""
        it = segs[i][0]
        pc = pieces[it["piece"]]
        prm = pc["params"]
        m = bk.inst_matrix(it)
        if pc["type"] == "road":
            loc, hd = [0, prm.get("rise", 0) * t, prm["length"] * t], 0.0
        else:
            A = math.radians(prm["angle"]) * t
            sg = 1 if prm["angle"] >= 0 else -1
            loc = [sg * (prm["radius"] - prm["radius"] * math.cos(A)), prm.get("rise", 0) * t, prm["radius"] * math.sin(abs(A))]
            hd = A
        return m[:3, :3] @ np.array(loc) + m[:3, 3], math.radians(it["yaw"]) + hd

    def custom(name, typ, params, tex, tex2=None):
        pid = "b%03d" % len([k for k in pieces if k.startswith("b")])
        pieces[pid] = {"kind": "prim", "name": name, "type": typ, "params": params, "texture": tex}
        if tex2:
            pieces[pid]["texture2"] = tex2
        return pid

    def road_through(it, half_w, depth, length, dbg=None):
        """True when any point of the whole route runs through the box (local x +-half_w,
        y -depth..0, z 0..length) of a building/pillar placed with it (plus clearance)"""
        m = bk.inst_matrix(it)
        loc = (centre - m[:3, 3]) @ m[:3, :3]          # rotation only (scale 1): inverse = transpose
        side = half_w + ROAD_W / 2 + 20
        hit = ((np.abs(loc[:, 0]) < side) & (loc[:, 2] > -20) & (loc[:, 2] < length + 20)
               & (loc[:, 1] < -2) & (loc[:, 1] > -depth - 80))
        if dbg and hit.any() and os.environ.get("DBG"):
            j = np.where(hit)[0]
            print("  blocked", dbg, "centre idx", j[:3], "...", j[-1:], "loc", loc[j[0]].round(0))
        return bool(hit.any())

    # ---- buildings under the elevated road: their roofs carry it ("over the rooftops"),
    #      the short open stretches between them read as bridges
    nb = skipped = lowered = 0
    for i in list(range(0, 9)) + [15]:
        ln = segs[i][3]
        sloped = abs(segs[i][2][0][1] - segs[i][1][0][1]) > 20
        k = max(1, round(ln / (450 if sloped else 700)))     # roofs follow the slope
        for b in range(k):
            t0, t1 = (b + 0.07) / k, (b + 0.93) / k            # gaps between neighbouring buildings
            p0, _h0 = seg_eval(i, t0)
            p1, _h1 = seg_eval(i, t1)
            pm, _hm = seg_eval(i, (t0 + t1) / 2)
            # roof follows the road slope (no steps or gaps beside a sloped road): 4 below the road
            # at both ends, lowered further if the road sags in the middle
            top0, top1 = p0[1] - 4, p1[1] - 4
            sag = max(0.0, (top0 + top1) / 2 - (pm[1] - 4))
            top0, top1 = top0 - sag, top1 - sag
            top = min(top0, top1)
            if top - street_y < 250:
                continue
            chord = p1 - p0
            length = float(np.hypot(chord[0], chord[2]))
            w = ROAD_W + 260 + (nb * 97) % 180
            fac = FACADES[nb % len(FACADES)]
            it = {"pos": [float(p0[0]), float(top0), float(p0[2])],
                  "yaw": math.degrees(math.atan2(chord[0], chord[2])), "pitch": 0, "roll": 0, "scale": 1}
            # the roof must stay 4 below every road that passes over its footprint (incl. road width):
            # neighbouring, lower stretches of a curved / sloped road would otherwise be covered
            m_ = bk.inst_matrix(it)
            loc = (centre - m_[:3, 3]) @ m_[:3, :3]
            over = (np.abs(loc[:, 0]) < w / 2 + ROAD_W / 2) & (loc[:, 2] > -10) & (loc[:, 2] < length + 10)
            if over.any():
                zc = np.clip(loc[over, 2], 0, length)
                roof = top0 + (top1 - top0) * zc / max(1.0, length)
                need = float((roof - (centre[over, 1] - 4)).max())
                if need > 1.0:
                    top0, top1, top = top0 - need, top1 - need, top - need
                    it["pos"][1] = float(top0)
                    lowered += 1
                    if top - street_y < 120:            # too flat after lowering: leave it out
                        skipped += 1
                        continue
            if road_through(dict(it, pos=[it["pos"][0], top, it["pos"][2]]), w / 2, top - street_y + 40, length, dbg=(i, b)):
                skipped += 1
                continue
            pid = custom("Gebäude", "pillarpath", {"length": round(length), "width": w, "height": round(top0 - street_y + 40),
                                                   "rise": round(top1 - top0, 1), "tile": 480}, fac, ROOF_TEX)
            placed.append(dict(it, piece=pid))
            nb += 1
    # ---- concrete pillars under the climb back to the start (viaduct)
    pil = 0
    for i in (11, 12, 13, 14):
        ln = segs[i][3]
        for b in range(max(1, int(ln // 550))):
            pt, hd = seg_eval(i, (b + 0.5) / max(1, int(ln // 550)))
            h = pt[1] - street_y - 6
            if h < 120:
                continue
            it = {"pos": [float(pt[0]), float(pt[1] - 46), float(pt[2])], "yaw": math.degrees(hd),
                  "pitch": 0, "roll": 0, "scale": 1}
            if road_through(dict(it, pos=[it["pos"][0], it["pos"][1] + 40, it["pos"][2] - 85]), 85, h - 40, 170):
                skipped += 1
                continue
            pid = custom("Pfeiler", "pillar", {"height": round(h - 40), "size": 170}, PARK_TEX)
            placed.append(dict(it, piece=pid))
            pil += 1
    print(f"{nb} buildings under the road ({lowered} roofs lowered below a neighbouring road), {pil} pillars, "
          f"{skipped} left out (route runs through them)")

    # ---- skyline: Westopolis towers and Lethal Highway / Central City pieces further out
    for i, side, off, dy, turn in [(0, -1, 2100, -450, 30), (1, 1, 2200, -550, 120), (3, -1, 2100, -600, 250),
                                   (5, 1, 2300, -700, 140), (15, -1, 2300, -500, 80), (2, -1, 2400, -500, 60)]:
        place_scenery("w_daecher", i, side, off, dy, extra_yaw=turn)
    # Lethal Highway pieces left out: their cut boxes contain highways / blocks that float in the
    # sky in Shadow's level (they reached 1300+ above the street here)
    place_scenery("c_schleifen", 14, -1, 3000, street_y - pose_at(14)[0][1] + 466, extra_yaw=0)
    place_scenery("c_schleifen", 12, 1, 2800, street_y - pose_at(12)[0][1] + 466, extra_yaw=180)

    # ---- scenery pieces must stand on the city floor: ones whose lowest point floats more than 30
    #      above it are moved down (or left out when the spot below is not free)
    grounded = dropped = 0
    for idx in range(len(placed) - 1, -1, -1):
        it = placed[idx]
        pc = pieces.get(it["piece"])
        if not pc or pc.get("kind") == "prim" or it.get("carve"):
            continue
        Q = world_tris(pc, it).reshape(-1, 3)
        lift = float(Q[:, 1].min()) - (street_y - 6)
        if lift > 30:
            moved = dict(it, pos=[it["pos"][0], it["pos"][1] - lift, it["pos"][2]])
            if clear(it["piece"], moved):
                placed[idx] = moved
                grounded += 1
            else:
                del placed[idx]
                dropped += 1
    print(f"scenery: {grounded} floating pieces set down on the ground, {dropped} left out (no free spot)")

    # ---- city floor (asphalt) at street level
    # tiles instead of one huge quad: the exporter keeps geometry by distance to the route and
    # UVs are stored as s16 (/256), so a 40000-unit quad was dropped and its UVs overflowed
    TILE, NT = 2400, 14
    ground = custom("Stadtboden", "road", {"length": TILE, "width": TILE, "rise": 0, "rail": 0}, GROUND_TEX)
    c_all = np.mean([q[1][0] for q in segs], axis=0)
    for gx in range(NT):
        for gz in range(NT):
            placed.append({"piece": ground, "pos": [float(c_all[0] + (gx - (NT - 1) / 2) * TILE), float(street_y - 6),
                                                    float(c_all[2] + (gz - NT / 2) * TILE)],
                           "yaw": 0, "pitch": 0, "roll": 0, "scale": 1})

    # ---- office: hall standing directly on the road of segment 6 (the building below carries it)
    (p0, y0) = segs[6][1]
    hall_id = custom("Bürohalle", "hall", {"length": 1420, "width": 1000, "height": 460, "pillars": 470}, OFFICE_TEX)
    placed.append({"piece": hall_id, "pos": (p0 + np.array([0, -2, 0])).tolist(), "yaw": math.degrees(y0),
                   "pitch": -math.degrees(math.atan2(-300, 1400)), "roll": 0, "scale": 1})
    # ---- car park around the spiral, standing on the street
    park_id = custom("Parkhaus", "hall", {"length": 2200, "width": 2200, "height": 1050, "pillars": 99999}, PARK_TEX)
    (p9, y9) = segs[9][1]
    n_in = np.array([math.cos(y9), 0, -math.sin(y9)])
    spiral_c = p9 + n_in * 650
    fwd = np.array([math.sin(y9), 0, math.cos(y9)])
    placed.append({"piece": park_id, "pos": (spiral_c - fwd * 1100 + np.array([0, street_y - spiral_c[1] - 4, 0])).tolist(),
                   "yaw": math.degrees(y9), "pitch": 0, "roll": 0, "scale": 1})
    core = custom("Parkhaus-Kern", "pillar", {"height": 1050, "size": 320}, PARK_TEX)
    placed.append({"piece": core, "pos": [float(spiral_c[0]), float(street_y + 1046), float(spiral_c[2])],
                   "yaw": math.degrees(y9), "pitch": 0, "roll": 0, "scale": 1})

    plan["pieces"] = pieces
    plan["placed"] = placed
    plan["tint"] = {"color": "#ffb070", "amount": 0.22}
    json.dump(plan, open(path, "w", encoding="utf-8"), indent=1, ensure_ascii=False)

    # ---------------------------------------------------------------- route along the road chain
    pts = []
    for it, (p0, y0), (p1, y1), ln in segs:
        pc = pieces[it["piece"]]
        prm = pc["params"]
        n = max(1, int(ln // 250))
        m = bk.inst_matrix(it)
        for k in range(n):
            t = k / n
            if pc["type"] == "road":
                loc = np.array([0, prm.get("rise", 0) * t, prm["length"] * t])
            else:
                A = math.radians(prm["angle"]) * t
                sg = 1 if prm["angle"] >= 0 else -1
                loc = np.array([sg * (prm["radius"] - prm["radius"] * math.cos(A)), prm.get("rise", 0) * t,
                                prm["radius"] * math.sin(abs(A))])
            w = m[:3, :3] @ loc + m[:3, 3]
            pts.append({"p": [round(float(w[0]), 2), round(float(w[1] + LIFT), 2), round(float(w[2]), 2)],
                        "wl": 27, "wr": 27})
    # trick ramps: straight, roofless stretches with road behind (course distance, Riders units) as
    # ordinary editor ramps; the exporter turns them into kicker surfaces ("ramp_kickers")
    cum = np.concatenate([[0], np.cumsum([math.dist(pts[i]["p"], pts[i + 1]["p"]) for i in range(len(pts) - 1)])])

    def route_at(d):
        i = int(np.clip(np.searchsorted(cum, d) - 1, 0, len(pts) - 2))
        t = (d - cum[i]) / max(1e-6, cum[i + 1] - cum[i])
        a, b = np.array(pts[i]["p"]), np.array(pts[i + 1]["p"])
        return a + (b - a) * t, b - a
    ramps = []
    for d in (120, 1080, 2560, 2860):
        q, dv = route_at(d * plan["scale"])
        ramps.append({"p": [round(float(q[0]), 1), round(float(q[1] - LIFT), 1), round(float(q[2]), 1)],
                      "heading": round(math.degrees(math.atan2(dv[0], dv[2])), 1), "type": "FF", "auto": True})
    route = {"scale": plan["scale"], "points": pts, "sections": [], "ramps": ramps, "rides": [],
             "ramp_kickers": True, "sky": "abend"}
    rp = os.path.join(LIB, TRACK, "route.json")
    if os.path.exists(rp):                       # keep what was made in the Strecken-Editor
        old = json.load(open(rp))
        for key in ("rails", "ramps"):
            if old.get(key):
                route[key] = old[key]
        if old.get("objects_auto") is False:     # objects edited by hand: keep them
            route["objects_auto"] = False
            route["objects"] = old.get("objects", [])
    json.dump(route, open(rp, "w"), indent=1)
    meta = bk.bake(TRACK)
    print(f"lap {lap:.0f} Shadow units = {lap / plan['scale']:.0f} Riders units, {len(pts)} route points, "
          f"{len(placed)} placed, {meta['triangles']} triangles, {len(meta['materials'])} materials")


if __name__ == "__main__":
    main()
    import sunset_extras            # objects, shortcuts and ramp markings on top of the baked track
    sunset_extras.main()
