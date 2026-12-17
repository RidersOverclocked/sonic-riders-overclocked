// ===========================================================================
// Shared track logic for Strecken-Editor.html and tools/place_ramps.js:
// level geometry queries (grid + ray casts), Sonic Riders ramp ("kicker")
// jump simulation and automatic ramp placement at Sonic Heroes springs.
// Works in Node (require) and in the browser (global STRECKE).
// ===========================================================================
var STRECKE = (function () {
"use strict";

// ------------------------------------------------------------------ vectors
const V = {
  sub: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], add: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  mul: (a, s) => [a[0] * s, a[1] * s, a[2] * s], dot: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  cross: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  len: a => Math.hypot(a[0], a[1], a[2]), norm: a => { const l = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / l, a[1] / l, a[2] / l]; },
  lerp: (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t],
};

// ------------------------------------------------------------------ level
// level: { pos Float32Array (9 floats per triangle), flags Uint8Array, ntri, bbox }
function parseLevel(meta, buf) {
  const nv = meta.vertices, nt = meta.triangles, L = { meta, ntri: nt, bbox: meta.bbox };
  L.pos = new Float32Array(buf, 0, nv * 3);
  L.col = new Uint8Array(buf, nv * 12, nv * 4);
  if (meta.version >= 2) {
    L.uv = new Float32Array(buf, nv * 16, nv * 2);
    L.layer = new Uint8Array(buf, nv * 24, nt); L.flags = new Uint8Array(buf, nv * 24 + nt, nt); L.ranges = meta.ranges;
  } else {
    L.uv = new Float32Array(nv * 2);
    L.layer = new Uint8Array(buf, nv * 16, nt); L.flags = new Uint8Array(buf, nv * 16 + nt, nt); L.ranges = [[0, nt]];
  }
  buildGrid(L);
  return L;
}
const CELL = 400;
function buildGrid(L) {
  const [x0, , z0, x1, , z1] = L.bbox;
  const nx = Math.ceil((x1 - x0) / CELL) + 1, nz = Math.ceil((z1 - z0) / CELL) + 1;
  const counts = new Uint32Array(nx * nz), p = L.pos;
  const cellsOf = (t, cb) => {
    let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity;
    for (let k = 0; k < 3; k++) { const x = p[(t * 3 + k) * 3], z = p[(t * 3 + k) * 3 + 2]; a = Math.min(a, x); b = Math.max(b, x); c = Math.min(c, z); d = Math.max(d, z); }
    const i0 = Math.floor((a - x0) / CELL), i1 = Math.floor((b - x0) / CELL), j0 = Math.floor((c - z0) / CELL), j1 = Math.floor((d - z0) / CELL);
    for (let i = i0; i <= i1; i++) for (let j = j0; j <= j1; j++) cb(j * nx + i);
  };
  for (let t = 0; t < L.ntri; t++) cellsOf(t, c => counts[c]++);
  const start = new Uint32Array(nx * nz + 1);
  for (let c = 0; c < nx * nz; c++) start[c + 1] = start[c] + counts[c];
  const items = new Uint32Array(start[nx * nz]), fill = start.slice(0, nx * nz);
  for (let t = 0; t < L.ntri; t++) cellsOf(t, c => { items[fill[c]++] = t; });
  L.grid = { nx, nz, x0, z0, start, items };
}
function triHit(L, t, o, d) {          // Möller–Trumbore, distance or -1
  const p = L.pos, i = t * 9;
  const e1 = [p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]], e2 = [p[i + 6] - p[i], p[i + 7] - p[i + 1], p[i + 8] - p[i + 2]];
  const h = V.cross(d, e2), a = V.dot(e1, h);
  if (Math.abs(a) < 1e-7) return -1;
  const f = 1 / a, s = [o[0] - p[i], o[1] - p[i + 1], o[2] - p[i + 2]], u = f * V.dot(s, h);
  if (u < 0 || u > 1) return -1;
  const q = V.cross(s, e1), v = f * V.dot(d, q);
  if (v < 0 || u + v > 1) return -1;
  const tt = f * V.dot(e2, q);
  return tt > 1e-3 ? tt : -1;
}
// ray through the XZ grid (2D DDA); opt.noWater skips water, opt.all returns every hit (sorted)
function raycast(L, o, d, maxDist, opt) {
  const g = L.grid, seen = new Set(), all = opt && opt.all ? [] : null;
  let best = null;
  let cx = Math.floor((o[0] - g.x0) / CELL), cz = Math.floor((o[2] - g.z0) / CELL);
  const stepX = d[0] > 0 ? 1 : -1, stepZ = d[2] > 0 ? 1 : -1;
  const tdx = Math.abs(CELL / (d[0] || 1e-9)), tdz = Math.abs(CELL / (d[2] || 1e-9));
  let tmx = (((cx + (stepX > 0 ? 1 : 0)) * CELL + g.x0) - o[0]) / (d[0] || 1e-9);
  let tmz = (((cz + (stepZ > 0 ? 1 : 0)) * CELL + g.z0) - o[2]) / (d[2] || 1e-9);
  let tcur = 0;
  for (let it = 0; it < 4000 && tcur <= maxDist; it++) {
    if (cx >= 0 && cz >= 0 && cx < g.nx && cz < g.nz) {
      const c = cz * g.nx + cx;
      for (let k = g.start[c]; k < g.start[c + 1]; k++) {
        const t = g.items[k];
        if (seen.has(t)) continue; seen.add(t);
        if (opt && opt.noWater && (L.flags[t] & 1)) continue;
        const dist = triHit(L, t, o, d);
        if (dist > 0 && dist <= maxDist) {
          if (all) all.push({ dist, tri: t });
          if (!best || dist < best.dist) best = { dist, tri: t };
        }
      }
      if (!all && best && best.dist <= Math.min(tmx, tmz)) break;
    } else if ((cx < -1 && stepX < 0) || (cz < -1 && stepZ < 0) || (cx > g.nx && stepX > 0) || (cz > g.nz && stepZ > 0)) break;
    if (tmx < tmz) { tcur = tmx; tmx += tdx; cx += stepX; } else { tcur = tmz; tmz += tdz; cz += stepZ; }
  }
  if (all) {
    all.sort((a, b) => a.dist - b.dist);
    const out = [];
    for (const h of all) if (!out.length || h.dist - out[out.length - 1].dist > 5) { h.point = V.add(o, V.mul(d, h.dist)); out.push(h); }
    return out;
  }
  if (best) best.point = V.add(o, V.mul(d, best.dist));
  return best;
}
function groundAt(L, p, up, down, noWater) {
  const h = raycast(L, [p[0], p[1] + up, p[2]], [0, -1, 0], up + down, { noWater });
  return h ? { y: h.point[1], tri: h.tri, water: !!(L.flags[h.tri] & 1) } : null;
}

// ------------------------------------------------------------------ route
function routeCumul(route) {
  const d = [0];
  for (let i = 1; i < route.points.length; i++) d.push(d[i - 1] + V.len(V.sub(route.points[i].p, route.points[i - 1].p)));
  return d;
}
function routeAt(route, dist, cum) {
  const c = cum || routeCumul(route);
  for (let i = 1; i < c.length; i++) if (dist <= c[i]) {
    const t = (dist - c[i - 1]) / ((c[i] - c[i - 1]) || 1);
    return { p: V.lerp(route.points[i - 1].p, route.points[i].p, t), seg: i - 1, t };
  }
  return null;
}
// closest point on the route to p -> { dist (along route), p, lateral (horizontal), dy }
function projectOnRoute(route, p, cum) {
  const c = cum || routeCumul(route), P = route.points;
  let best = null;
  for (let i = 1; i < P.length; i++) {
    const a = P[i - 1].p, b = P[i].p, ab = V.sub(b, a), l2 = V.dot(ab, ab) || 1;
    const t = Math.max(0, Math.min(1, V.dot(V.sub(p, a), ab) / l2)), q = V.add(a, V.mul(ab, t));
    const lat = Math.hypot(p[0] - q[0], p[2] - q[2]), dy = p[1] - q[1], score = lat + Math.abs(dy) * 0.5;
    if (!best || score < best.score) best = { score, dist: c[i - 1] + t * Math.sqrt(l2), p: q, lateral: lat, dy, seg: i - 1 };
  }
  // 07.12. (user redrew Termina Field: 1 point left, the editor's draw loop broke every frame and with it
  // flying): a route with fewer than two points projects onto its single point (or p itself)
  if (!best) {
    const q = P.length ? P[0].p : p;
    best = { score: 0, dist: 0, p: q, lateral: Math.hypot(p[0] - q[0], p[2] - q[2]), dy: p[1] - q[1], seg: 0 };
  }
  return best;
}
function headingAt(route, dist, cum) {
  const a = routeAt(route, Math.max(0, dist - 60), cum), b = routeAt(route, dist + 60, cum);
  if (!a || !b) return 0;
  return Math.atan2(b.p[0] - a.p[0], b.p[2] - a.p[2]) * 180 / Math.PI;
}

// ------------------------------------------------------------------ ramps (kickers)
// Sonic Riders ramp jump parameters (_Main.rel cosKickerParam_*, identical in PAL and US).
// 5 levels x 8 floats: [fwd1, fwdAcc1, fwd2, fwdAcc2, rise, gravity1, gravity2, frames(int)]
// Phase 1: forward speed fwd1 (+fwdAcc1 per frame), vertical speed `rise` minus gravity1
// per frame; when the vertical speed reaches 0, phase 2 uses fwd2/fwdAcc2/gravity2.
// Values are Riders units per frame at 60 fps (US); PAL scales speeds by 50/60.
// Which level is used depends on the charge/trick input at the ramp edge.
const KICKERS = {
  FF: { name: "Sprungrampe (FF, nach vorn)", levels: [
    [1.889, -0.027, 0.278, 0.010, 0.500, 0.008, 0.006], [1.843, -0.025, 0.324, 0.009, 0.500, 0.008, 0.006],
    [1.963, -0.027, 0.370, 0.010, 0.833, 0.014, 0.010], [2.083, -0.028, 0.417, 0.011, 1.167, 0.019, 0.014],
    [2.204, -0.029, 0.463, 0.015, 1.667, 0.027, 0.020]] },
  BF: { name: "Hochrampe (BF, nach oben)", levels: [
    [0.463, -0.002, 0.370, -0.000, 0.667, 0.011, 0.008], [0.694, -0.009, 0.139, 0.006, 1.000, 0.016, 0.012],
    [0.648, -0.008, 0.185, 0.005, 1.167, 0.019, 0.014], [0.602, -0.006, 0.231, 0.004, 1.333, 0.022, 0.016],
    [0.639, -0.006, 0.278, 0.003, 1.667, 0.027, 0.020]] },
  BF_00: { name: "Weitsprung-Rampe (BF_00)", levels: [
    [1.019, -0.020, 0.231, 0.020, 0.600, 0.015, 0.015], [1.019, -0.020, 0.231, 0.020, 0.750, 0.018, 0.018],
    [1.435, -0.040, 0.231, 0.020, 1.200, 0.039, 0.022], [1.435, -0.040, 0.231, 0.020, 1.533, 0.049, 0.028],
    [2.315, -0.103, 0.463, 0.008, 2.889, 0.152, 0.032]] },
};
const LEVEL_COLORS = ["#90caf9", "#4fc3f7", "#26c6da", "#66bb6a", "#ffee58"];
KICKERS.CUSTOM = { name: "Sonderrampe (eigene Werte)", levels: null };
// fly ramp (collision type 9, measured 2026-12-02): no tricks, the others just drive on; flyers
// (or a fly board) take off. No jump arcs to simulate.
KICKERS.FLY = { name: "Fliegerampe (nur Flug-Figuren heben ab)", levels: [], fly: true };
function kickerLevels(ramp) {
  if (ramp.type === "CUSTOM") return ramp.params ? [ramp.params] : [];
  return (KICKERS[ramp.type] || KICKERS.FF).levels;
}

// simulate one jump; positions in level units, scale = level units per Riders unit
function simulateJump(L, start, headingDeg, params, scale, maxFrames) {
  const h = headingDeg * Math.PI / 180, dir = [Math.sin(h), 0, Math.cos(h)];
  let [fwd, fwdAcc, fwd2, fwdAcc2, vy, g, g2] = params;
  let p = start.slice(), phase = 1;
  const path = [p.slice()];
  for (let f = 0; f < (maxFrames || 900); f++) {
    const np = V.add(p, V.add(V.mul(dir, fwd * scale), [0, vy * scale, 0]));
    if (f > 2) {                                        // landing: first surface between p and np
      const d = V.sub(np, p), len = V.len(d);
      const hit = len > 0 && raycast(L, p, V.mul(d, 1 / len), len + 1, {});
      if (hit) { path.push(hit.point); return { path, land: hit.point, water: !!(L.flags[hit.tri] & 1), frames: f }; }
    }
    p = np; path.push(p.slice());
    fwd = Math.max(0, fwd + fwdAcc); vy -= g;
    if (phase === 1 && vy <= 0) { phase = 2; fwd = fwd2; fwdAcc = fwdAcc2; g = g2; }
    else if (phase === 2) fwd = Math.max(0, fwd + fwdAcc);
    if (p[1] < L.bbox[1] - 2000) break;
  }
  return { path, land: null, frames: maxFrames };
}

// obstacle on the route right after a ramp: stretch without ground below the route or a
// step/slope steeper than 35 deg. Returns { from, to } (route distances) or null.
function obstacleAfter(L, route, dist, scale, cum) {
  const c = cum || routeCumul(route), total = c[c.length - 1], step = 4 * scale, look = 120 * scale;
  let from = null, to = null, prev = null;
  for (let d = dist; d <= Math.min(total, from === null ? dist + look : from + 1500 * scale); d += step) {
    const a = routeAt(route, d, c); if (!a) break;
    const g = groundAt(L, a.p, 60, 120, false);
    const steep = prev && Math.atan2(Math.abs(a.p[1] - prev[1]), Math.hypot(a.p[0] - prev[0], a.p[2] - prev[2])) > 35 * Math.PI / 180;
    if (!g || steep) { if (from === null) from = d; to = d; }
    else if (from !== null && d - to > 3 * step) break;
    prev = a.p;
  }
  return from === null ? null : { from, to: to + step };
}

// 15.12.: where the jump starts - the middle of the ramp's TOP edge (test runs: the ramp state begins between 0.8
// and 1.16 of the length, 1023 take-offs, height about H). Sizes as export_seaside._rampen_mass / ramp_kickers
// (Riders units, defaults included); "quer" is 0 at the middle. Level units out.
function rampDimsJS(ramp) {
  const t = ramp.fly ? "FLY" : (ramp.type || "FF");
  if (t === "OPT") {
    const k = (ramp.form || "kante") === "kante";
    return { L: +(ramp.length ?? (k ? 5 : 10)), H: k ? 0 : +(ramp.height ?? 2.9),
             lift: +(ramp.lift ?? (k ? 0.1 : ramp.neigung === undefined ? 0.4 : 0.15)) };
  }
  if (t === "FLY") return { L: Math.min(+(ramp.length ?? 12), 12), H: Math.min(+(ramp.height ?? 3.5), 3.5),
                            lift: +(ramp.lift ?? (ramp.neigung === undefined ? 0.4 : 0.15)) };
  return { L: +(ramp.length ?? 14), H: +(ramp.height ?? 4.5), lift: +(ramp.lift ?? (ramp.neigung === undefined ? 0.4 : 0.15)) };
}
function rampStart(ramp, scale) {
  const d = rampDimsJS(ramp), ng = +(ramp.neigung ?? 0), h = (ramp.heading || 0) * Math.PI / 180;
  return [ramp.p[0] + Math.sin(h) * d.L * scale, ramp.p[1] + (ng * d.L + d.H + d.lift) * scale, ramp.p[2] + Math.cos(h) * d.L * scale];
}

// all levels of a ramp; judges each landing against the route (corridor in Riders units).
// A landing counts only past the obstacle the ramp has to clear (if there is one).
function rampArcs(L, route, ramp, scale) {
  const cum = routeCumul(route), out = [], custom = ramp.type === "CUSTOM";
  const start = rampStart(ramp, scale);
  const rampPos = projectOnRoute(route, ramp.p, cum);
  const obst = obstacleAfter(L, route, rampPos.dist, scale, cum);
  out.obstacle = obst;
  kickerLevels(ramp).forEach((prm, i) => {
    const sim = simulateJump(L, start, ramp.heading, prm, scale);
    let ok = false, info = null;
    if (sim.land && route.points.length > 1) {
      const pr = projectOnRoute(route, sim.land, cum), pt = route.points[pr.seg + 1] || route.points[pr.seg];
      const width = ((pt.wl + pt.wr) / 2 || 30) * scale;
      ok = pr.dist > (obst ? obst.to : rampPos.dist) && pr.lateral <= width && Math.abs(pr.dy) < 60 * scale / 7;
      info = { along: pr.dist - rampPos.dist, lateral: pr.lateral, dy: pr.dy, short: !!(obst && pr.dist <= obst.to) };
    }
    out.push({ level: i, path: sim.path, land: sim.land, water: sim.water, ok, info, color: custom ? "#ff7043" : LEVEL_COLORS[i] });
  });
  return out;
}

// custom kicker that clears the obstacle after the ramp: a ballistic arc (constant forward
// speed, one gravity) from the ramp to the route just past the obstacle, apex `clear` Riders
// units above the higher end. Tries a few landing spots / apex heights, keeps the first one
// whose simulated flight (with level collision) lands on the route. Params in Riders units.
function solveCustom(L, route, ramp, scale) {
  const cum = routeCumul(route), rp = projectOnRoute(route, ramp.p, cum);
  const obst = obstacleAfter(L, route, rp.dist, scale, cum);
  const total = cum[cum.length - 1], g = 0.02;
  const baseTargets = obst ? [obst.to + 15 * scale, obst.to + 30 * scale, obst.to + 50 * scale] : [rp.dist + 40 * scale];
  for (const td of baseTargets) for (const clear of [6, 12, 20, 35, 60]) {
    if (td > total) continue;
    const t = routeAt(route, td, cum), gr = groundAt(L, t.p, 60, 120, false);
    const target = [t.p[0], gr ? gr.y : t.p[1], t.p[2]];
    const start = rampStart(Object.assign({}, ramp, { heading: Math.atan2(target[0] - ramp.p[0], target[2] - ramp.p[2]) * 180 / Math.PI }), scale);
    const dx = Math.hypot(target[0] - start[0], target[2] - start[2]) / scale, dy = (target[1] - start[1]) / scale;
    const apex = Math.max(0, dy) + clear, vy = Math.sqrt(2 * g * apex);
    const T = vy / g + Math.sqrt(2 * (apex - dy) / g), fwd = dx / T;
    const heading = Math.atan2(target[0] - start[0], target[2] - start[2]) * 180 / Math.PI;
    const params = [fwd, 0, fwd, 0, vy, g, g].map(v => Math.round(v * 10000) / 10000);
    const arcs = rampArcs(L, route, Object.assign({}, ramp, { heading, type: "CUSTOM", params }), scale);
    if (arcs[0] && arcs[0].ok) return { params, heading: Math.round(heading * 10) / 10, distance: dx, height: dy, apex };
  }
  return null;
}

// ride ("Pfadfahrt") replacing a ramp: an arc along the route from the ramp to just behind
// the obstacle (or 60 units on), high enough to clear everything in between
function rideFromRamp(L, route, r, sc) {
  const cum = routeCumul(route), total = cum[cum.length - 1];
  const d0 = projectOnRoute(route, r.p, cum).dist, obst = obstacleAfter(L, route, d0, sc, cum);
  const d1 = Math.min(total, obst ? obst.to + 15 * sc : d0 + 60 * sc);
  const n = Math.max(6, Math.min(40, Math.round((d1 - d0) / (25 * sc))));
  const ys = r.p[1] + 3 * sc, ye = routeAt(route, d1, cum).p[1];
  let peak = Math.max(ys, ye);
  for (let k = 0; k <= 40; k++) { const q = routeAt(route, d0 + (d1 - d0) * k / 40, cum); if (q) peak = Math.max(peak, q.p[1]); }
  const H = Math.max(8 * sc, peak + 10 * sc - (ys + ye) / 2);
  const pts = [];
  for (let k = 0; k <= n; k++) {
    const t = k / n, q = routeAt(route, d0 + (d1 - d0) * t, cum).p;
    pts.push([q[0], ys + (ye - ys) * t + H * 4 * t * (1 - t), q[2]]);
  }
  pts[0] = [r.p[0], ys, r.p[2]];
  const pt = route.points[Math.min(route.points.length - 1, projectOnRoute(route, r.p, cum).seg)];
  return { points: pts.map(q => q.map(v => Math.round(v * 10) / 10)), radius: Math.max(14, Math.max(pt.wl || 30, pt.wr || 30) + 5),
    orient: "upright", fromRamp: r.spring ? { spring: r.spring } : true, needed: !!obst };
}

// ------------------------------------------------------------------ auto placement
// springs: [{ pos:[x,y,z], power, ... }] (Sonic Heroes). One ramp per spring cluster on the
// route; the type whose levels land on the route most often wins (FF preferred).
function autoPlaceRamps(L, route, springs, scale, opt) {
  opt = Object.assign({ maxLateral: 500, maxDy: 500, cluster: 500 }, opt || {});
  const cum = routeCumul(route), near = [];
  for (const s of springs) {
    const pr = projectOnRoute(route, s.pos, cum);
    if (pr && pr.lateral < opt.maxLateral && Math.abs(pr.dy) < opt.maxDy) near.push({ s, pr });
  }
  near.sort((a, b) => a.pr.dist - b.pr.dist);
  const ramps = [];
  for (const n of near) {
    if (ramps.length && n.pr.dist - ramps[ramps.length - 1].routeDist < opt.cluster) continue;
    // the ramp goes where the route still has ground: walk back from the spring if the route
    // is already in the air there (e.g. a straight line up a chain of springs)
    let rd = n.pr.dist, g = null;
    for (let k = 0; k < 60 && rd >= 0; k++, rd -= 4 * scale) {
      g = groundAt(L, routeAt(route, rd, cum).p, 60, 120, false);
      if (g) break;
    }
    if (!g) { rd = n.pr.dist; g = groundAt(L, n.pr.p, 200, 600, false); }
    const rp = routeAt(route, Math.max(0, rd), cum).p, heading = headingAt(route, Math.max(0, rd), cum);
    const p = [rp[0], g ? g.y : rp[1], rp[2]];
    let best = null;
    for (const type of ["FF", "BF", "BF_00"]) {
      const arcs = rampArcs(L, route, { p, heading, type }, scale);
      const hits = arcs.filter(a => a.ok).length;
      if (!best || hits > best.hits) best = { type, hits, arcs };
    }
    const obst = best.arcs.obstacle;
    const r = { p: p.map(v => Math.round(v * 10) / 10), heading: Math.round(heading * 10) / 10, type: best.type, routeDist: n.pr.dist,
      spring: { pos: n.s.pos, power: n.s.power }, auto: true, needed: !!obst };
    const what = obst ? "Pflichtsprung über " + ((obst.to - obst.from) / scale).toFixed(0) + " Einheiten: " : "optional: ";
    if (best.hits) r.note = what + best.hits + " von 5 Stufen landen auf der Strecke";
    else {
      const c = obst && solveCustom(L, route, r, scale);
      if (c) { r.type = "CUSTOM"; r.params = c.params; r.heading = c.heading;
        r.note = what + "Sonderrampe, " + c.distance.toFixed(0) + " weit, " + (c.height >= 0 ? "+" : "") + c.height.toFixed(0) + " hoch"; }
      else r.note = what + "keine Stufe erreicht die Strecke – Plattform nötig";
    }
    ramps.push(r);
  }
  return ramps;
}

return { V, parseLevel, buildGrid, raycast, groundAt, routeCumul, routeAt, projectOnRoute, headingAt,
  KICKERS, LEVEL_COLORS, kickerLevels, simulateJump, obstacleAfter, rampStart, rampArcs, solveCustom, autoPlaceRamps, rideFromRamp };
})();
if (typeof module !== "undefined") module.exports = STRECKE;
