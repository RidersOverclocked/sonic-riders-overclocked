"""Weltenteile (BOOST Paket 1, 2026-12-04): a custom track is cut into map portal areas
'A', 'B', ... along the course, like the original stages.

How the game uses them (read in the TE decomp, checked against all 16 original stages):
- map portal file (group 0x79 file 0, stage 8: 0x78): boxes with a letter; the first box that
  holds the CAMERA gives the current letter.
- CHUNKED maps (groups 0xA5/0xA6/0xA7, all our tracks; read in MultiDrawMap_Div / SetArchiveBinary
  and checked live 2026-12-05): the per-node clip (GNO word +0x70) is NOT run. Chunk i of group
  0xA7 gets the letter 'A'+i and is drawn while the camera letter is that letter or a neighbour;
  group 0xA5 chunks are always drawn. -> one 0xA7 chunk per area, area code 0 into 0xA5
  (export_seaside._build_area_models). At most 26 chunks in all.
- object portal file (group 0x12D): the same for the RIDER position; layout byte +3 of every
  object is its letter: current / next letter active, '?' always active, otherwise off.
- collision knows no portals.
Original stages draw 13-25 thousand triangles in their worst view (Metal City 16k of 48k).

Settings in route.json "weltenteile" (all optional, editor writes them):
  "aus": true                 -> old behaviour (everything always drawn)
  "anzahl": N                 -> number of areas (default: course length / 450, 6..16)
  "grenzen": [d, ...]         -> course distances (source units like route points) where areas start
  "zonen": [{"min": [x,y,z], "max": [x,y,z], "bereich": "C" | "immer"}]  (source units)
  "sichtweite": R             -> fixed view range (Riders units); default: as far as the budget allows

Map parts get their letter by VIEW, not by place (GameCube test 2026-12-04: by place, parts two areas
ahead were missing - you see further than one area in open tracks): a part is visible from every area
that has a course point within the view range; its letter must cover all those areas (letter +-1),
otherwise it is always drawn. The view range is the largest one whose worst view stays in budget,
"unendlich" = everything always drawn (no pop-in at all). Objects keep the letter of their place
(they are activated by the RIDER position, like in the original stages).
"""
import math
import struct

import numpy as np

AREA_LEN = 450.0                 # Riders units per area (original stages: ~400-550)
MIN_AREAS, MAX_AREAS = 6, 16
STEP = 10.0                      # course sample spacing
CROSS_R = 110.0                  # geometry this close (real 3D distance) to a non-neighbour area's course
                                 # stays always visible (bridge of Storm Temple's eight: 85 above the road)
DY_WEIGHT = 2.0                  # height counts double when looking for the nearest course point
BOX_LEN = 150.0                  # camera box length along the course
BOX_SIDE, BOX_BELOW, BOX_ABOVE = 140.0, 220.0, 220.0
CROSS_SIDE, CROSS_BELOW, CROSS_ABOVE = 30.0, 40.0, 70.0
NODE_CELL = 220.0                # parts of an area (own clip box: the game skips parts behind the camera)
ALWAYS_TYPES = (0, 0x7D0)        # rider slots, start gate
# boxes beside foreign course parts (found 2026-12-05 by simulating GetPortal: the wide boxes held
# course points of non-neighbour areas -> wrong letter, objects off, map parts missing)
TIGHT_SIDE, TIGHT_BELOW, TIGHT_ABOVE = 10.0, 25.0, 50.0
SC_BOX_LEN, SC_SIDE, SC_BELOW, SC_ABOVE = 60.0, 12.0, 30.0, 60.0   # shortcut boxes (2026-12-05)
SC_VIEW = 170.0                  # shortcut box letter: course within this distance votes
LANES = (-0.7, 0.0, 0.7)         # simulated rider lanes (share of the half width)
RIDE_DY = 10.0                   # simulated rider height above the course line
START_BACK = 80.0                # round tracks: this stretch before the goal line (start grid) gets 'A' boxes (2026-12-15)
CAM_BACK = 3                     # camera trails the rider by about 3 course samples (30 units)
OBJ_R = 45.0                     # rider this close to an object -> it must be active
DASHRING = 0x848


def letter(code):
    """area code 1..N -> 'A'.., 0 -> always"""
    return 0 if code == 0 else 0x40 + int(code)


class Areas:
    def __init__(self, corr, route, sc, loop=True):
        cfg = route.get("weltenteile") or {}
        self.off = bool(cfg.get("aus"))
        self.cfg_zellen = bool(cfg.get("zellen"))        # keep 220-unit grid parts (export NETZE_ZUSAMMEN)
        P, cum = corr.p, corr.cum
        L = cum[-1]
        self.length = L
        d = np.arange(0.0, L, STEP)
        self.d = d
        self.R = np.array([_at(P, cum, x) for x in d])
        self.W = np.array([max(corr.wl[min(i, len(corr.wl) - 1)], corr.wr[min(i, len(corr.wr) - 1)])
                           for i in np.searchsorted(cum, d)], float)
        if cfg.get("grenzen"):
            g = sorted(x / sc for x in cfg["grenzen"] if 0 < x / sc < L)
            self.bounds = [0.0] + g
        else:
            n = int(cfg.get("anzahl") or max(MIN_AREAS, min(MAX_AREAS, round(L / AREA_LEN))))
            self.bounds = [L * i / n for i in range(n)]
        self.n = len(self.bounds)
        # open tracks: one empty letter after the last area, so start and end are no neighbours
        self.loop = loop
        self.letters = self.n if loop else self.n + 1
        self.area_of_sample = np.searchsorted(self.bounds, d, side="right")      # 1..n
        self.rv = cfg.get("sichtweite")       # None: fitted by fit(); float("inf"): always drawn
        if self.rv is not None:
            self.rv = float(self.rv)
        self.rv_fixed = self.rv
        self.objects = [o for o in route.get("objects", ()) if "pos" in o]
        # shortcuts (points in Riders units like the course): own boxes, see _shortcut_boxes
        self.shortcuts = [(np.array(s["pts"], float), float(s.get("half_width") or 6))
                          for s in route.get("shortcuts", ()) if len(s.get("pts") or ()) >= 3]
        self._box_cache = self._sim_cache = None
        self.obj_stats = {"geprueft": 0, "angepasst": 0, "immer_wegen_konflikt": 0}
        self.zones = [(np.array(z["min"], float) / sc, np.array(z["max"], float) / sc,
                       0 if str(z.get("bereich", "immer")).lower() == "immer" else ord(str(z["bereich"]).upper()[0]) - 0x40)
                      for z in cfg.get("zonen", ())]
        # samples close to a sample of a non-neighbouring area (crossings, the figure eight)
        self.cross = np.zeros(len(d), bool)
        for i in range(0, len(d), 512):
            dd = self._wdist(self.R[i:i + 512], self.R, 1.0)
            far = self._far(self.area_of_sample[i:i + 512, None], self.area_of_sample[None, :])
            self.cross[i:i + 512] = ((dd < CROSS_R * 1.5) & far).any(1)

    def _wdist(self, A, B, wy=DY_WEIGHT):
        dx = A[:, None, 0] - B[None, :, 0]
        dz = A[:, None, 2] - B[None, :, 2]
        dy = (A[:, None, 1] - B[None, :, 1]) * wy
        return np.sqrt(dx * dx + dy * dy + dz * dz)

    def _far(self, a, b):
        k = np.abs(a - b) % self.letters
        return np.minimum(k, self.letters - k) > 1

    def _area_dist(self, cen):
        """(n, areas) smallest real distance of every centre to the course samples from which the
        CAMERA gets each letter (simulated boxes: at area borders the camera keeps the letter of the
        area it comes from, so that area must see the part too)"""
        R, sl = self._view_pairs()
        order = np.argsort(sl, kind="stable")
        R, sl = R[order].astype(np.float32), sl[order]
        out = np.full((len(cen), self.n), np.inf, np.float32)
        present = [a for a in range(1, self.n + 1) if (sl == a).any()]
        starts = np.searchsorted(sl, present)
        cols = np.array(present) - 1
        for i in range(0, len(cen), 1024):
            c = np.asarray(cen[i:i + 1024], np.float32)
            d2 = ((c[:, None, :] - R[None]) ** 2).sum(-1)
            out[i:i + 1024, cols] = np.sqrt(np.minimum.reduceat(d2, starts, axis=1))
        return out

    def _view_pairs(self):
        """(view points, camera letter code): course samples with the letters the simulated camera has
        there, plus the simulated shortcut paths (2026-12-05: parts seen from a shortcut must be drawn)"""
        sim = self._sim()
        m = sim["sample"] >= 0
        si, sl = sim["sample"][m], sim["let"][m]
        back = np.clip(si + CAM_BACK, 0, len(self.d) - 1)       # the camera trails: letter of i also 3 samples on
        pairs = np.unique(np.concatenate([np.stack([si, sl], 1), np.stack([back, sl], 1)]), axis=0)
        s = sim["sample"] == -2
        return (np.concatenate([self.R[pairs[:, 0]], sim["pts"][s]]),
                np.concatenate([pairs[:, 1], sim["let"][s]]))

    # --- portal boxes and their simulation -------------------------------------------------------
    def _lane_points(self):
        P = self.R
        tang = np.gradient(P, axis=0)
        tang[:, 1] = 0
        side = np.stack([tang[:, 2], np.zeros(len(P)), -tang[:, 0]], 1)
        side /= np.linalg.norm(side, axis=1, keepdims=True) + 1e-9
        return [P + side * (self.W[:, None] * f) + np.array([0.0, RIDE_DY, 0.0]) for f in LANES]

    def _order(self, a):
        """box order: the area you come from wins - except 'A' on round tracks, which wins first, so the camera
        already has 'A' on the start grid (user 2026-12-15: stutter at the start came from the last area's letter)"""
        if self.loop and self.n > 1:
            return -1 if a == 1 else a % self.n
        return a

    def _boxes(self):
        """(lo, hi, letter code) in game order. No box may hold rider lane points (or points above
        them) of a non-neighbour area; boxes there are narrowed, then cut down to single samples."""
        if self._box_cache is not None:
            return self._box_cache
        lanes = self._lane_points()
        LP = np.concatenate(lanes + [lanes[1] + np.array([0.0, 40.0, 0.0])])
        AS = self.area_of_sample.copy()
        if self.loop and self.n > 1:                  # start grid behind the goal line -> 'A' boxes
            AS[self.d > self.length - START_BACK] = 1
        LA = np.tile(AS, len(lanes) + 1)

        def conflict(lo, hi, a):
            inside = np.all((LP >= lo) & (LP <= hi), 1)
            return bool(self._far(a, LA[inside]).any()) if inside.any() else False

        def box(idx, side, below, above):
            q = self.R[idx]
            w = self.W[idx].max() + side
            lo = [q[:, 0].min() - w, q[:, 1].min() - below, q[:, 2].min() - w]
            hi = [q[:, 0].max() + w, q[:, 1].max() + above, q[:, 2].max() + w]
            # rounded and clamped like the file stores them (s16), so the simulation is exact
            return tuple(np.array([max(-32760, min(32760, int(round(v)))) for v in x], float) for x in (lo, hi))

        out = []
        k = max(1, int(BOX_LEN / STEP))
        for i0 in range(0, len(self.d), k):
            seg = np.arange(i0, min(len(self.d), i0 + k + 1))
            for a in np.unique(AS[seg]):
                idx = seg[AS[seg] == a]
                for m in ((BOX_SIDE, BOX_BELOW, BOX_ABOVE), (CROSS_SIDE, CROSS_BELOW, CROSS_ABOVE)):
                    lo, hi = box(idx, *m)
                    if not conflict(lo, hi, a):
                        out.append((lo, hi, int(a)))
                        break
                else:
                    for j in idx[::2]:                  # single samples, tight around the road
                        lo, hi = box(np.array([j, min(j + 1, len(self.d) - 1)]), TIGHT_SIDE, TIGHT_BELOW, TIGHT_ABOVE)
                        if not conflict(lo, hi, a):
                            out.append((lo, hi, int(a)))
        out.sort(key=lambda b: self._order(b[2]))
        self._box_cache = self._shortcut_boxes(conflict) + out
        return self._box_cache

    def _shortcut_boxes(self, conflict):
        """boxes along every shortcut (user 2026-12-05, Data Highway: the speed shortcut skipped the
        next area's trigger, the main course boxes kept the old letter). The letter runs with the
        progress from the entry area to the exit area; these boxes come FIRST, so they win where they
        overlap the main course - narrow, and only where no non-neighbour lane point lies inside."""
        segs = []
        L = self.length
        for si, (P, hw) in enumerate(self.shortcuts):
            ia = int(self._wdist(P[:1], self.R).argmin()); ib = int(self._wdist(P[-1:], self.R).argmin())
            da, db = self.d[ia], self.d[ib]
            if self.loop and db < da - L / 2:
                db += L
            seg = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
            tot = seg[-1] or 1.0
            k0 = 0
            while k0 < len(P) - 1:
                k1 = int(min(len(P) - 1, np.searchsorted(seg, seg[k0] + SC_BOX_LEN)))
                k1 = max(k1, k0 + 1)
                q = P[k0:k1 + 1]
                t = 0.5 * (seg[k0] + seg[k1]) / tot
                dd = (da + t * (db - da)) % L if self.loop else min(da + t * (db - da), L - 1e-6)
                a0 = int(np.searchsorted(self.bounds, dd, side="right"))
                # letter by view: the one whose +-1 window holds most course nearby AHEAD (closer counts more);
                # tie -> the progress letter
                fwd = q[-1] - q[0]; fwd[1] = 0; fwd /= np.linalg.norm(fwd) + 1e-9
                rel = self.R - q[0]
                dist = np.linalg.norm(rel, axis=1)
                wgt = np.clip(SC_VIEW - dist, 0, None) * ((rel @ fwd) > -20)     # the camera looks ahead
                best = (-1.0, 0, a0)
                for cand in range(1, self.n + 1):
                    k = np.abs(self.area_of_sample - cand) % self.letters
                    near = np.minimum(k, self.letters - k) <= 1
                    sc_ = float(wgt[near].sum())
                    kd = abs(cand - a0) % self.letters
                    key = (round(sc_, 3), -min(kd, self.letters - kd))
                    if key > best[:2]:
                        best = (key[0], key[1], cand)
                let = best[2]
                dn = self.d[self._wdist(q, self.R).argmin(axis=1)] if self.loop else np.zeros(0)
                if self.loop and self.n > 1 and let == self.n and ((dd > L - START_BACK or dd < START_BACK)
                                                                   or ((dn > L - START_BACK) | (dn < START_BACK)).any()):
                    let = 1                             # start grid / goal line: 'A' like the main boxes (2026-12-15)
                segs.append((si, q, let, hw))
                k0 = k1
        # crossing shortcuts (Sunset 2026-12-05: a box of one shortcut lay over another one far
        # ahead): no box may hold points of another shortcut whose letter is no neighbour
        SP = np.concatenate([q + [0.0, RIDE_DY, 0.0] for _s, q, _a, _h in segs]) if segs else np.zeros((0, 3))
        SA = np.concatenate([np.full(len(q), a) for _s, q, a, _h in segs]) if segs else np.zeros(0, int)
        SI = np.concatenate([np.full(len(q), si) for si, q, _a, _h in segs]) if segs else np.zeros(0, int)
        out = []
        for si, q, a, hw in segs:
            for side, below, above in ((hw + SC_SIDE, SC_BELOW, SC_ABOVE), (hw + 2, TIGHT_BELOW, TIGHT_ABOVE)):
                lo = [q[:, 0].min() - side, q[:, 1].min() - below, q[:, 2].min() - side]
                hi = [q[:, 0].max() + side, q[:, 1].max() + above, q[:, 2].max() + side]
                lo, hi = (np.array([max(-32760, min(32760, int(round(v)))) for v in x], float) for x in (lo, hi))
                ins = np.all((SP >= lo) & (SP <= hi), 1) & (SI != si)
                if not conflict(lo, hi, a) and not (ins.any() and self._far(a, SA[ins]).any()):
                    out.append((lo, hi, a))
                    break
        return out

    def _run(self, pts, start):
        """GetPortal along a path: first box holding the point wins, no box -> old letter stays"""
        B = self._boxes()
        lo = np.array([b[0] for b in B]); hi = np.array([b[1] for b in B]); L = np.array([b[2] for b in B])
        res = np.empty(len(pts), np.int32)
        for i in range(0, len(pts), 4096):
            p = pts[i:i + 4096]
            ins = np.all((p[:, None, :] >= lo[None]) & (p[:, None, :] <= hi[None]), 2)
            res[i:i + 4096] = np.where(ins.any(1), L[ins.argmax(1)], 0)
        cur = start
        for i in range(len(res)):
            if res[i] == 0:
                res[i] = cur
            cur = res[i]
        return res

    def _sim(self):
        """simulated rider letters: lanes (two laps on loops, the 2nd counts) and the ring chains"""
        if self._sim_cache is not None:
            return self._sim_cache
        pts, let, smp = [], [], []
        n = len(self.d)
        for lane in self._lane_points():
            if self.loop:
                r = self._run(np.concatenate([lane, lane]), self.n)[n:]
            else:
                r = self._run(lane, 1)
            pts.append(lane); let.append(r); smp.append(np.arange(n))
        mid = let[1]
        rings = [np.array(o["pos"], float) for o in self.objects if o.get("type") == DASHRING]
        chains, cur = [], []
        for q in rings:
            if cur and np.linalg.norm(cur[-1] - q) > 75.0:
                chains.append(cur); cur = []
            cur.append(q)
        if cur:
            chains.append(cur)
        for ch in chains:
            j = int(np.linalg.norm(self.R - ch[0], axis=1).argmin())
            j0 = max(0, j - 3)
            way = [self.R[j0] + np.array([0.0, RIDE_DY, 0.0])] + ch
            path = []
            for a, b in zip(way[:-1], way[1:]):
                m = max(1, int(np.linalg.norm(b - a) / STEP))
                path += [a + (b - a) * t for t in np.arange(m) / m]
            path.append(way[-1])
            path = np.array(path)
            pts.append(path); let.append(self._run(path, int(mid[j0]))); smp.append(np.full(len(path), -1))
        for P, hw in self.shortcuts:                 # shortcuts: from the middle lane into the shortcut
            j = int(self._wdist(P[:1], self.R).argmin())
            j0 = max(0, j - 3)
            way = [self.R[j0]] + list(P)
            path = []
            for a, b in zip(way[:-1], way[1:]):
                m = max(1, int(np.linalg.norm(b - a) / STEP))
                path += [a + (b - a) * t for t in np.arange(m) / m]
            path.append(way[-1])
            path = np.array(path) + np.array([0.0, RIDE_DY, 0.0])
            pts.append(path); let.append(self._run(path, int(mid[j0]))); smp.append(np.full(len(path), -2))
        self._sim_cache = {"pts": np.concatenate(pts), "let": np.concatenate(let), "sample": np.concatenate(smp)}
        return self._sim_cache

    def _by_view(self, dmin, base, rv):
        """letters by view: every area with a course point closer than rv must be in letter +-1"""
        if rv == float("inf"):
            return np.zeros(len(base), np.int32)
        vis = np.zeros((len(dmin), self.letters + 1), bool)
        vis[:, 1:self.n + 1] = dmin < rv
        nl = self.letters
        out = np.zeros(len(base), np.int32)
        done = ~vis.any(1)                     # seen from nowhere: letter of its place
        out[done] = base[done]
        tot = vis.sum(1)
        win_ok = []
        for L in range(1, nl + 1):
            w = [(L - 2) % nl + 1, L, L % nl + 1]
            win_ok.append(vis[:, w].sum(1) == tot)
        win_ok = np.stack(win_ok, 1)           # (n, nl) letter L covers all
        own = (base >= 1) & win_ok[np.arange(len(base)), np.clip(base, 1, nl) - 1]
        pick = np.where(own, base, win_ok.argmax(1) + 1)
        pick = np.where(win_ok.any(1), pick, 0)
        out[~done] = pick[~done]
        return out

    RV_STEPS = (float("inf"), 2000.0, 1500.0, 1100.0, 800.0, 600.0, 450.0, 350.0, 280.0, 220.0, 170.0, 130.0)

    def fit(self, cen, budget=None):
        """chooses the view range (largest that keeps the worst view within budget) -> worst view"""
        budget = budget or BUDGET["dreiecke"][0]
        if self.off:
            return len(cen)
        cen = np.asarray(cen, float)
        base = self.assign(cen, by_view=False)
        dmin = self._area_dist(cen)
        steps = [self.rv_fixed] if self.rv_fixed is not None else self.RV_STEPS
        best = None
        for rv in steps:
            code = self._zone(cen, self._by_view(dmin, base, rv))
            w = self._worst(code)
            best = (rv, w)
            if w <= budget:
                break
        self.rv = best[0]
        return best[1]

    def _worst(self, code):
        nl = self.letters
        T = np.bincount(code, minlength=nl + 1)
        return int(max(T[a] + T[(a - 2) % nl + 1] + T[a % nl + 1] for a in range(1, self.n + 1)) + T[0])

    def _zone(self, cen, out):
        for lo, hi, code in self.zones:
            inside = np.all((cen >= lo) & (cen <= hi), 1)
            out[inside] = code
        return out

    def assign(self, cen, by_view=True):
        """triangle / object centres (n, 3) Riders units -> area codes (0 = always, 1..n).
        by_view: map parts (letter by view, needs the view range from fit); False: by place"""
        cen = np.asarray(cen, float)
        out = np.zeros(len(cen), np.int32)
        if self.off:
            return out
        for i in range(0, len(cen), 2048):
            dd = self._wdist(cen[i:i + 2048], self.R)
            j = dd.argmin(1)
            a = self.area_of_sample[j]
            near = self._wdist(cen[i:i + 2048], self.R, 1.0) < CROSS_R
            far = self._far(a[:, None], self.area_of_sample[None, :])
            a = np.where((near & far).any(1), 0, a)
            out[i:i + 2048] = a
        if by_view and self.rv is not None:
            out = self._by_view(self._area_dist(cen), out, self.rv)
        return self._zone(cen, out)

    def portal_file(self):
        """portal boxes along the course (camera 0x78/0x79 and rider 0x12D use the same boxes)"""
        if self.off:
            return _portal([((-32000,) * 3, (32000,) * 3, 0x41)], 1)
        boxes = self._boxes()
        if len(boxes) > 250:
            raise ValueError("zu viele Bereichskästen: %d" % len(boxes))
        return _portal([(b[0], b[1], letter(b[2])) for b in boxes], self.letters)

    def object_letter(self, typ, pos):
        """letter of an object: active (current or next letter) wherever the simulated rider passes
        it; no letter fits all -> '?' (always active); no rider near -> letter of its place"""
        if self.off:
            return ord("A")
        if typ in ALWAYS_TYPES:
            return ord("?")
        place = int(self.assign([pos], by_view=False)[0])
        if place == 0:
            return ord("?")
        sim = self._sim()
        near = np.linalg.norm(sim["pts"] - np.asarray(pos, float), axis=1) < OBJ_R
        if not near.any():
            return letter(place)
        self.obj_stats["geprueft"] += 1
        nl = self.letters
        C = np.unique(sim["let"][near])
        ok = [L for L in range(1, nl + 1) if all((L - c) % nl in (0, 1) for c in C)]
        if not ok:
            self.obj_stats["immer_wegen_konflikt"] += 1
            return ord("?")
        if place in ok:
            return letter(place)
        self.obj_stats["angepasst"] += 1
        return letter(min(ok, key=lambda L: min((L - place) % nl, (place - L) % nl)))

    def parts(self, cen, codes):
        """-> part key per triangle: (area code, grid cell); parts of one area share its letter"""
        cx = np.floor(cen[:, 0] / NODE_CELL).astype(int)
        cz = np.floor(cen[:, 2] / NODE_CELL).astype(int)
        return list(zip(codes.tolist(), cx.tolist(), cz.tolist()))

    def worst_view(self, cen):
        """triangles drawn in the worst view (area +-1 + always) for these triangle centres"""
        return self._worst(self.assign(cen))

    def stats(self, tri_code, mesh_code, tex_code):
        """per area: triangles, meshes (draw calls), textures; and the worst view (area +-1 + always)"""
        out = []
        n, nl = self.n, self.letters
        T = np.bincount(tri_code, minlength=nl + 1)
        M = np.bincount(mesh_code, minlength=nl + 1) if len(mesh_code) else np.zeros(nl + 1, int)
        for a in range(1, n + 1):
            vis = {a, (a - 2) % nl + 1, a % nl + 1, 0}
            out.append({"bereich": chr(0x40 + a), "von": round(self.bounds[a - 1], 1),
                        "dreiecke": int(T[a]), "netze": int(M[a]),
                        "texturen": len({t for c, t in tex_code if c == a}),
                        "sicht_dreiecke": int(sum(T[v] for v in vis)), "sicht_netze": int(sum(M[v] for v in vis)),
                        "sicht_texturen": len({t for c, t in tex_code if c in vis})})
        return {"bereiche": out, "immer_dreiecke": int(T[0]), "immer_netze": int(M[0]),
                "laenge": round(self.length, 1)}


def _at(P, cum, d):
    for i in range(len(P) - 1):
        if cum[i + 1] >= d:
            t = (d - cum[i]) / max(cum[i + 1] - cum[i], 1e-6)
            return tuple(P[i][k] + (P[i + 1][k] - P[i][k]) * t for k in range(3))
    return tuple(P[-1])


def _portal(boxes, n):
    clamp = lambda v: max(-32760, min(32760, int(round(v))))
    out = bytearray(struct.pack(">BBBBI", 0x80, len(boxes), ord("A"), 0x40 + max(1, n), 0))
    for lo, hi, let in boxes:
        out += struct.pack(">6hBBH3i", *[clamp(v) for v in lo], *[clamp(v) for v in hi], let, 0xFF, 0, 0, 0, 0)
    return bytes(out + bytes(-len(out) % 0x20))


# GameCube limits (start values from the original stages; refined by the Moonlit tests)
# GameCube test 2026-12-04 (Moonlit copies): 42k triangles / 147 meshes in the worst view still smooth;
# 391 meshes in the Egg Factory region: map not drawn (region 3's own draw task, see patches_us).
# Original stages have up to 1000 meshes in all and 165 per model. Objects: 395 ok, 795 freezes on loading.
GRENZEN = {"dreiecke": (35000, 45000), "netze": (300, 450), "objekte": (400, 600)}
# BUDGET = what the build aims at (view range / savings steps); unchanged so builds stay bit-identical
BUDGET = dict(GRENZEN)
# 18.12.2026 (1.0.1, user: "Dreiecke pro Weltenteil prüfen und darauf basierend die Warnung umbauen"): the WARNING
# limits come from the 16 original stages (work/veroeffentlichung/dreiecke_originale.py/.md, US disc):
# view = area +-1 + always (second-set parts counted as always = upper bound); part = one area's own triangles;
# whole = all map triangles (loading / memory). The originals run smoothly on the GameCube.
ORIGINALE = {
    "blick": {"p95": 37717, "max": 49978, "max_name": "Digital Dimension"},
    "teil": {"p95": 11978, "max": 30744, "max_name": "SEGA Carnival"},
    "gesamt": {"max": 76700, "max_name": "Digital Dimension"},
}
GRENZEN["dreiecke"] = (ORIGINALE["blick"]["p95"], ORIGINALE["blick"]["max"])   # green <= p95, yellow <= max, red above


def ampel(wert, art):
    g, y = GRENZEN[art]
    return "gruen" if wert <= g else "gelb" if wert <= y else "rot"
