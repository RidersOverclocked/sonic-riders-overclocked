"""Python side of Baukasten.html: primitive geometry, cut pieces, instance transforms and baking
(same conventions as the page, so plans can be edited in either).

Instance matrix: T(pos) * Ry(yaw) * Rx(pitch) * Rz(roll) * S(scale), angles in degrees,
column vectors, Ry maps local +Z to (sin yaw, 0, cos yaw).
bake(track) writes strecken/<track>/level.bin/json + tex/ (library format, tint applied).
"""
import json
import math
import os

import numpy as np

ROOT = os.path.join(os.path.dirname(__file__), "..")
LIB = os.path.join(ROOT, "strecken")
T = 1 / 300


# ------------------------------------------------------------------ primitives (port of primGeometry)
def prim_geometry(typ, p):
    V, U = [], []

    def quad(a, b, c, d, ua, ub, uc, ud):
        V.extend([a, b, c, a, c, d])
        U.extend([ua, ub, uc, ua, uc, ud])

    anchors = []

    def strip(pts, half, rail):
        for a, b in zip(pts, pts[1:]):
            L = lambda q, s: [q["x"] - q["dz"] * s, q["y"], q["z"] + q["dx"] * s]
            al, ar, bl, br = L(a, -half), L(a, half), L(b, -half), L(b, half)
            quad(al, bl, br, ar, [0, a["s"] * T], [0, b["s"] * T], [1, b["s"] * T], [1, a["s"] * T])
            if rail > 0:
                for side in (-half, half):
                    p0, p1 = L(a, side), L(b, side)
                    quad(p0, [p0[0], p0[1] + rail, p0[2]], [p1[0], p1[1] + rail, p1[2]], p1,
                         [0, a["s"] * T], [0.25, a["s"] * T], [0.25, b["s"] * T], [0, b["s"] * T])

    if typ in ("road", "ramp"):
        ln = p["length"]
        h = p["height"] if typ == "ramp" else p.get("rise", 0)
        n = max(2, math.ceil(ln / 100))
        pts = [{"x": 0, "y": (h * t * t if typ == "ramp" else h * t), "z": ln * t, "dx": 0, "dz": 1, "s": ln * t}
               for t in (i / n for i in range(n + 1))]
        strip(pts, p["width"] / 2, 0 if typ == "ramp" else p.get("rail", 0))
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [0, h, ln], "yaw": 0}]
    elif typ == "curve":
        R, A = p["radius"], math.radians(p["angle"])
        n = max(4, math.ceil(abs(p["angle"]) / 7.5))
        sgn = math.copysign(1, A) if A else 1
        pts = []
        for i in range(n + 1):
            t = i / n
            a = A * t
            pts.append({"x": sgn * (R - R * math.cos(a)), "y": p.get("rise", 0) * t, "z": R * math.sin(abs(a)),
                        "dx": sgn * math.sin(abs(a)), "dz": math.cos(a), "s": R * abs(a)})
        strip(pts, p["width"] / 2, p.get("rail", 0))
        e = pts[-1]
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [e["x"], e["y"], e["z"]], "yaw": math.atan2(e["dx"], e["dz"])}]
    elif typ == "hall":
        L, W, H = p["length"], p["width"] / 2, p["height"]
        quad([-W, 0, 0], [-W, 0, L], [W, 0, L], [W, 0, 0], [0, 0], [0, L * T], [W * 2 * T, L * T], [W * 2 * T, 0])
        quad([-W, H, 0], [W, H, 0], [W, H, L], [-W, H, L], [0, 0], [W * 2 * T, 0], [W * 2 * T, L * T], [0, L * T])
        for s in (-W, W):
            quad([s, 0, 0], [s, H, 0], [s, H, L], [s, 0, L], [0, 0], [0, H * T], [L * T, H * T], [L * T, 0])
        step, r = max(150, p.get("pillars", 400)), 30
        z = step / 2
        while z < L:
            for x in (-W / 2, W / 2):
                c = [[x - r, z - r], [x + r, z - r], [x + r, z + r], [x - r, z + r]]
                for i in range(4):
                    a, b = c[i], c[(i + 1) % 4]
                    quad([a[0], 0, a[1]], [a[0], H, a[1]], [b[0], H, b[1]], [b[0], 0, b[1]], [0, 0], [0, H * T], [0.2, H * T], [0.2, 0])
            z += step
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [0, 0, L], "yaw": 0}]
    elif typ == "tube":
        L, R, n = p["length"], p["radius"], max(6, int(p["sides"]))
        segs = max(2, math.ceil(L / 150))
        for s in range(segs):
            z0, z1 = L * s / segs, L * (s + 1) / segs
            for i in range(n):
                a0 = math.pi * 2 * i / n - math.pi / 2
                a1 = math.pi * 2 * (i + 1) / n - math.pi / 2
                P = lambda a, z: [math.cos(a) * R, R + math.sin(a) * R, z]
                quad(P(a0, z0), P(a1, z0), P(a1, z1), P(a0, z1), [i / n, z0 * T], [(i + 1) / n, z0 * T], [(i + 1) / n, z1 * T], [i / n, z1 * T])
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [0, 0, L], "yaw": 0}]
    elif typ == "pillarpath":
        L, W, H, R, tl = p["length"], p["width"] / 2, p["height"], p.get("rise", 0), max(1, p.get("tile", 480))
        n = max(1, math.ceil(L / 200))
        top = lambda z: R * z / L
        for i in range(n):
            z0, z1 = L * i / n, L * (i + 1) / n
            quad([-W, -H, z1], [-W, top(z1), z1], [-W, top(z0), z0], [-W, -H, z0],
                 [z1 / tl, (H + top(z1)) / tl], [z1 / tl, 0], [z0 / tl, 0], [z0 / tl, (H + top(z0)) / tl])
            quad([W, -H, z0], [W, top(z0), z0], [W, top(z1), z1], [W, -H, z1],
                 [z0 / tl, (H + top(z0)) / tl], [z0 / tl, 0], [z1 / tl, 0], [z1 / tl, (H + top(z1)) / tl])
        quad([-W, -H, 0], [-W, 0, 0], [W, 0, 0], [W, -H, 0], [0, H / tl], [0, 0], [2 * W / tl, 0], [2 * W / tl, H / tl])
        quad([W, -H, L], [W, R, L], [-W, R, L], [-W, -H, L], [0, (H + R) / tl], [0, 0], [2 * W / tl, 0], [2 * W / tl, (H + R) / tl])
        p["_walls"] = len(V) // 3
        for i in range(n):
            z0, z1 = L * i / n, L * (i + 1) / n
            quad([-W, top(z0), z0], [-W, top(z1), z1], [W, top(z1), z1], [W, top(z0), z0],
                 [0, z0 / (2 * W)], [0, z1 / (2 * W)], [1, z1 / (2 * W)], [1, z0 / (2 * W)])
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [0, R, L], "yaw": 0}]
    elif typ == "building":
        L, W, H = p["length"], p["width"] / 2, p["height"]

        def wall(a, b, ln):
            quad([a[0], -H, a[1]], [a[0], 0, a[1]], [b[0], 0, b[1]], [b[0], -H, b[1]], [0, H * T], [0, 0], [ln * T, 0], [ln * T, H * T])
        wall([-W, 0], [W, 0], 2 * W)
        wall([W, 0], [W, L], L)
        wall([W, L], [-W, L], 2 * W)
        wall([-W, L], [-W, 0], L)
        p["_walls"] = len(V) // 3
        quad([-W, 0, 0], [-W, 0, L], [W, 0, L], [W, 0, 0], [0, 0], [0, L * T], [W * 2 * T, L * T], [W * 2 * T, 0])
        anchors = [{"p": [0, 0, 0], "yaw": math.pi}, {"p": [0, 0, L], "yaw": 0}]
    elif typ == "pillar":
        H, r = p["height"], p["size"] / 2
        c = [[-r, -r], [r, -r], [r, r], [-r, r]]
        for i in range(4):
            a, b = c[i], c[(i + 1) % 4]
            quad([a[0], -H, a[1]], [a[0], 0, a[1]], [b[0], 0, b[1]], [b[0], -H, b[1]], [0, 0], [0, H * T], [p["size"] * T, H * T], [p["size"] * T, 0])
        anchors = [{"p": [0, 0, 0], "yaw": 0}]
    pos = np.array(V, np.float32).reshape(-1, 3, 3)
    uv = np.array(U, np.float32).reshape(-1, 3, 2)
    return pos, uv, anchors


# ------------------------------------------------------------------ transforms
def inst_matrix(it):
    y, x, z = (math.radians(it.get(k, 0)) for k in ("yaw", "pitch", "roll"))
    cy, sy, cx, sx, cz, sz = math.cos(y), math.sin(y), math.cos(x), math.sin(x), math.cos(z), math.sin(z)
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = Ry @ Rx @ Rz * it.get("scale", 1)
    m[:3, 3] = it["pos"]
    return m


# ------------------------------------------------------------------ levels / cut pieces
_LEVELS = {}


def load_level(path):
    if path in _LEVELS:
        return _LEVELS[path]
    m = json.load(open(os.path.join(LIB, path, "level.json")))
    n = m["triangles"]
    b = open(os.path.join(LIB, path, "level.bin"), "rb").read()
    L = {"meta": m, "n": n,
         "pos": np.frombuffer(b, np.float32, n * 9).reshape(n, 3, 3),
         "col": np.frombuffer(b, np.uint8, n * 12, n * 36).reshape(n, 3, 4),
         "uv": np.frombuffer(b, np.float32, n * 6, n * 48).reshape(n, 3, 2),
         "layer": np.frombuffer(b, np.uint8, n, n * 72),
         "mat": np.frombuffer(b, np.uint16, n, n * 74)}
    _LEVELS[path] = L
    return L


def cut_mask(L, box, layers):
    C = L["pos"].mean(1)
    sel = ((C[:, 0] >= box[0]) & (C[:, 0] <= box[3]) & (C[:, 1] >= box[1]) & (C[:, 1] <= box[4]) &
           (C[:, 2] >= box[2]) & (C[:, 2] <= box[5]))
    if layers is not None:
        sel &= np.isin(L["layer"], layers)
    return sel


_ARCHIVES, _TEXMAPS = {}, {}


def model_parts(pc):
    """library model (kind "model": archive "_<game>/models/<name>", index, texmap): the archive is
    written by model_library.write_archive_models - per triangle 3 x (3f pos, 2f uv, 4B colour),
    then one u16 material per triangle; materials -> png via the game's texmap.json"""
    a = pc["archive"]
    if a not in _ARCHIVES:
        meta = json.load(open(os.path.join(LIB, a + ".json")))
        _ARCHIVES[a] = (meta, open(os.path.join(LIB, a + ".bin"), "rb").read())
    meta, raw = _ARCHIVES[a]
    m = meta["models"][pc["index"]]
    tm = pc.get("texmap")
    if tm and tm not in _TEXMAPS:
        try:
            _TEXMAPS[tm] = json.load(open(os.path.join(LIB, tm)))
        except OSError:
            _TEXMAPS[tm] = {}
    texmap = _TEXMAPS.get(tm, {})
    n, f = m["count"], m["first"]
    rec = np.frombuffer(raw, np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("c", "u1", 4)]), n * 3, f * 72)
    mat = np.frombuffer(raw, "<u2", n, meta["tri_material"] + 2 * f)
    P, UV, C = rec["p"].reshape(n, 3, 3), rec["uv"].reshape(n, 3, 2), rec["c"].reshape(n, 3, 4)
    out = []
    for mi in np.unique(mat):
        s = mat == mi
        name = m["materials"][mi] if mi < len(m["materials"]) else None
        key = (name or "").lower()
        key = key[:-4] if key.endswith(".gvr") else key
        f_ = texmap.get(key)
        # file-safe name (":" / "#" made the png save fail -> library models were baked untextured, 2026-12-02)
        tex = (pc.get("game", "lib") + "_" + key).replace("#", "_").replace(":", "_") if key else "ohne_textur"
        out.append((tex, os.path.join(LIB, f_) if f_ else None, P[s].copy(), UV[s].copy(), C[s].copy()))
    return out


def piece_parts(pc):
    """-> [(texture name, texture png path or None, pos (n,3,3) local, uv, col)]"""
    if pc["kind"] == "model":
        return model_parts(pc)
    if pc["kind"] == "raw":                         # generated mesh (e.g. canyon terrain): <track>/<file>.npz
        d = np.load(os.path.join(LIB, pc["file"]))  # pos (n,3,3) uv (n,3,2) col (n,3,4) mat (n,) + pc["textures"]
        out = []
        for mi, tex in enumerate(pc["textures"]):
            s = d["mat"] == mi
            if s.any():
                out.append((tex["name"], os.path.join(LIB, tex["url"]), d["pos"][s], d["uv"][s], d["col"][s]))
        return out
    if pc["kind"] == "prim":
        prm = dict(pc["params"])
        pos, uv, _a = prim_geometry(pc["type"], prm)
        col = np.full((len(pos), 3, 4), 255, np.uint8)
        tex = pc.get("texture") or {}
        url = os.path.join(LIB, tex["url"]) if tex.get("url") else None
        if pc["type"] in ("building", "pillarpath"):  # walls + top (second texture)
            k = prm["_walls"]
            t2 = pc.get("texture2") or tex
            url2 = os.path.join(LIB, t2["url"]) if t2.get("url") else None
            return [(tex.get("name", ""), url, pos[:k], uv[:k], col[:k]), (t2.get("name", ""), url2, pos[k:], uv[k:], col[k:])]
        return [(tex.get("name", ""), url, pos, uv, col)]
    L = load_level(pc["source"])
    sel = cut_mask(L, pc["box"], pc.get("layers"))
    piv = np.array(pc["pivot"], np.float32)
    out = []
    mats = L["meta"]["materials"]
    for mi in np.unique(L["mat"][sel]):
        s = sel & (L["mat"] == mi)
        m = mats[mi]
        url = os.path.join(LIB, pc["source"], m["file"]) if m.get("file") else None
        out.append((m["texture"], url, L["pos"][s] - piv, L["uv"][s], L["col"][s]))
    return out


def piece_anchors(pc):
    if pc["kind"] == "prim":
        return prim_geometry(pc["type"], pc["params"])[2]
    piv = pc["pivot"]
    return [{"p": [a["p"][i] - piv[i] for i in range(3)], "yaw": a["yaw"]} for a in pc.get("anchors", [])]


# ------------------------------------------------------------------ bake
def bake(track):
    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    import export_level
    from PIL import Image
    plan = json.load(open(os.path.join(LIB, track, "bauplan.json"), encoding="utf-8"))
    import rezept                                   # steps after baking are recorded anew (BOOST recipes)
    rezept.neu(os.path.join(LIB, track))
    tint = plan.get("tint", {"color": "#ffffff", "amount": 0})
    tc = np.array([int(tint["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
    amt = tint.get("amount", 0)
    cache, parts, texpath = {}, [], {}
    centre = None
    rp = os.path.join(LIB, track, "route.json")
    if os.path.exists(rp):
        pts = json.load(open(rp)).get("points", [])
        if len(pts) >= 3:                           # dense centre line for carving
            P0 = np.array([q["p"] for q in pts], float)
            P0[:, 1] -= 15
            P1 = np.roll(P0, -1, 0)
            centre = np.concatenate([P0 + (P1 - P0) * t for t in np.linspace(0, 1, 8, endpoint=False)])
    for it in plan["placed"]:
        pc = plan["pieces"][it["piece"]]
        if it["piece"] not in cache:
            cache[it["piece"]] = piece_parts(pc)
        m = inst_matrix(it)
        lid = 1 if pc["kind"] == "prim" else 0
        if it.get("nocoll"):                        # placed without collision (Strecken-Editor)
            lid = 2
        for name, url, P, UV, C in cache[it["piece"]]:
            Q = (P.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]).reshape(-1, 3, 3)
            if it.get("carve") and centre is not None:     # cut the driving corridor free
                import streckenbau
                keep = ~streckenbau.corridor_hits(Q.reshape(-1, 3), centre).reshape(-1, 3).any(1)
                Q, UV, C = Q[keep], UV[keep], C[keep]
            parts.append((name, lid, Q, UV, C))
            if url:
                texpath[name] = url
    images = []
    for name, url in texpath.items():
        try:
            im = Image.open(url).convert("RGBA")
            if amt > 0 and name not in tint.get("skip", ()):     # glowing textures stay untinted
                a = np.asarray(im, np.float32)
                a[..., :3] = np.clip(a[..., :3] * (1 - amt) + a[..., :3] * tc * 1.6 * amt, 0, 255)
                im = Image.fromarray(a.astype(np.uint8), "RGBA")
            images.append((name, im))
        except Exception:
            pass
    meta = export_level.write_level_np(parts, ["bauteile", "grundformen", "ohne_kollision"], os.path.join(LIB, track), images,
                                   "baukasten:" + plan["style"], plan["style"])
    if any(p[1] == 2 for p in parts):               # layer "ohne_kollision" -> flag bit 2 (export skips it)
        d = os.path.join(LIB, track)
        lm = json.load(open(os.path.join(d, "level.json")))
        n = lm["triangles"]
        raw = bytearray(open(os.path.join(d, "level.bin"), "rb").read())
        lay = np.frombuffer(bytes(raw[n * 72:n * 73]), np.uint8)
        fl = np.frombuffer(bytes(raw[n * 73:n * 74]), np.uint8) | np.where(lay == 2, 2, 0).astype(np.uint8)
        raw[n * 73:n * 74] = fl.tobytes()
        open(os.path.join(d, "level.bin"), "wb").write(raw)
    return meta
