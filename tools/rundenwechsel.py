"""Rundenwechsel (Mementos, 12.12.2026): the Digital Dimension lane switch for our own tracks.

Region 7 draws its map with DrawMap07_15 (US 0x8090D1FC). It reads, per map index i, gsStObj
(runtime 0x8060C4A8 in the US build) +0x4C+4i model, +0x58+4i node motion (NGMO), +0x64+4i model
copy, +0x70+4i material motion (NGMA), +0x7C+4i texture list. GetSet_Map fills i = 0 from group
0x67 and i = 1 / 2 from the two 0x6C groups (read live in Dolphin 12.12., work/mementos_strecke/
lesetest.json). Each of these groups holds 4 files: model, texture archive, NGMO, NGMA.
The lane counter gsStObj+0x90 runs 1 -> 2 -> 3 -> 1; the model of the first 0x6C group gets
bit 0x10 (hidden) in the node states of nodes 3/4/5 except the node of the active lane.

route["rundenwechsel"] = {"spuren": {"1": "spuren/lila", ...}, "hauptkarte_ohne": true,
                          "zone": {"sub0": point index, "sub1": point index}}
-> 0x67: tiny model (hauptkarte_ohne) , 0x6C #1: one model with nodes 3/4/5 = lanes 1/2/3,
   0x6C #2: tiny model, 0x71 file 1: collision type 12 sub 0 / sub 1 gates across the course.
See boost/docs/WISSEN.md 10.28."""
import json
import os
import struct

import gno
import paths

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DD = os.path.join(ROOT, "extracted_us", "files", "7")
MESH_MAX = 15000             # triangles per mesh (write_model: at most 65535 vertices per mesh)
ZONE_UNTEN, ZONE_OBEN, ZONE_RAND = 20.0, 60.0, 20.0   # gate below / above the course point, extra width


def aktiv(route):
    return bool((route or {}).get("rundenwechsel"))


def _dd_motion():
    """node motion of Digital Dimension's first 0x6C group ("st07_map_pulsewave"): 180 degrees about
    x, y and z of node 0 = no change at all. Used for every map group (each needs a valid NGMO)."""
    g, _c = paths.load_stage(DD)
    return next(x for x in g if x["id"] == 0x6C)["files"][2]


def archiv(entries):
    """texture archive as the single-model maps have it (DD 0x67/0x6C file 1): u16 count, u8 0, u8 0 (no flag
    bytes - our chunk archives have u8 1 + one flag byte per texture), offsets, names, data at 0x20 steps"""
    n = len(entries)
    head = bytearray(struct.pack(">HBB", n, 0, 0)) + bytes(4 * n)
    for name, _g in entries:
        head += name.encode("ascii") + b"\0"
    head += bytes(-len(head) % 0x20)
    data = bytearray()
    for i, (_n, g) in enumerate(entries):
        struct.pack_into(">I", head, 4 + 4 * i, len(head) + len(data))
        data += g
        data += bytes(-len(data) % 0x20)
    return bytes(head + data)


def mit_ngtl(model, names):
    """write_model output -> the same model with a named texture list (NGTL) in front of NGOB, as Digital
    Dimension's 0x67/0x6C models have it. GetSet_Map binds the textures by these names (without NGTL the race
    did not load, Dolphin test 12.12.). Entry 0x14: u32 0, name ptr, u16 5, u16 1, 8 x 0; then count + ptr."""
    n_data, d0, dsize, nof_abs, nof_len = struct.unpack_from(">5I", model, 8)
    assert n_data == 1 and d0 == 0x20 and model[0x20:0x24] == b"NGOB"
    D = bytearray(model[0x20:nof_abs])
    cnt = struct.unpack_from(">I", model, nof_abs + 8)[0]
    ptrs = list(struct.unpack_from(">%dI" % cnt, model, nof_abs + 16))
    rest = model[nof_abs + nof_len:]                                  # NFN0 / NEND
    T = bytearray(b"NGTL" + bytes(4) + bytes(8))
    ent = len(T)
    T += bytes(0x14 * len(names))
    hdr = len(T)
    T += struct.pack(">II", len(names), ent)
    tptr = [hdr + 4]
    for i, nm in enumerate(names):
        struct.pack_into(">IIHHII", T, ent + 0x14 * i, 0, len(T), 5, 1, 0, 0)
        tptr.append(ent + 0x14 * i + 4)
        T += nm.encode("ascii") + b".gvr\0"
    T += bytes(-len(T) % 0x20)
    struct.pack_into(">I", T, 8, hdr)
    struct.pack_into("<I", T, 4, len(T) - 8)
    S = len(T)
    for q in ptrs:                                                    # pointers inside NGOB move by S
        struct.pack_into(">I", D, q, struct.unpack_from(">I", D, q)[0] + S)
    struct.pack_into(">I", D, 8, struct.unpack_from(">I", D, 8)[0] + S)   # NGOB +8: object offset
    allp = sorted(tptr + [q + S for q in ptrs])
    nof = bytearray(b"NOF0" + bytes(4) + struct.pack(">II", len(allp), 0))
    for q in allp:
        nof += struct.pack(">I", q)
    nof += bytes(-len(nof) % 0x20)
    struct.pack_into("<I", nof, 4, len(nof) - 8)
    body = bytes(T) + bytes(D)
    head = b"NGIF" + struct.pack("<I", 0x18) + struct.pack(">5I", 2, 0x20, len(body), 0x20 + len(body), len(nof)) + struct.pack(">I", 1)
    return head + body + bytes(nof) + rest


BUCHSTABE = ord("B")          # letter of the one camera portal box (export_seaside.portal_all)


def knoten(model, letter=BUCHSTABE):
    """node flags and portal letters as in Digital Dimension's 0x6C model (root 0x1C6, parts 0xA001C6 with
    letter 'J'): with letter 0 the parts were never drawn (Dolphin 12.12.). Our parts get the letter of the
    camera box."""
    m = bytearray(model)
    D = 0x20
    obj = struct.unpack_from(">I", m, D + 8)[0]
    n_node = struct.unpack_from(">i", m, D + obj + 0x28)[0]
    p_node = struct.unpack_from(">I", m, D + obj + 0x30)[0]
    for k in range(n_node):
        o = D + p_node + 0x80 * k
        struct.pack_into(">I", m, o, 0x1C6 if k == 0 else 0xA001C6)
        if k:
            struct.pack_into(">I", m, o + 0x70, letter)
    return bytes(m)


def _material_motion():
    return gno.write_uv_scroll([(0, 0, 0.0)])     # material 0 moved by 0 = valid, changes nothing


def _lane_meshes(ordner, sc, tex_base, gain):
    """level.bin of a lane hull -> ({material: [tri, ...]}, [(png path, texture name), ...])"""
    import numpy as np
    meta = json.load(open(os.path.join(ordner, "level.json")))
    d = open(os.path.join(ordner, "level.bin"), "rb").read()
    nv, nt = meta["vertices"], meta["triangles"]
    if nv != 3 * nt:
        raise ValueError("%s: indizierte Leveldaten werden hier nicht gelesen" % ordner)
    pos = np.frombuffer(d, "<f4", nv * 3, 0).reshape(nt, 3, 3) / sc
    col = np.frombuffer(d, np.uint8, nv * 4, nv * 12).reshape(nt, 3, 4).astype(np.float32)
    col[..., :3] = np.minimum(255, np.floor(col[..., :3] * gain))
    uv = np.frombuffer(d, "<f4", nv * 2, nv * 16).reshape(nt, 3, 2)
    mat = np.frombuffer(d, "<u2", nt, nv * 24 + 2 * nt)
    out = {}
    for t in range(nt):
        tri = tuple((tuple(float(x) for x in pos[t, k]), tuple(int(x) for x in col[t, k]),
                     (float(uv[t, k, 0]), float(uv[t, k, 1]))) for k in range(3))
        out.setdefault(tex_base + int(mat[t]), []).append(tri)
    texs = [(os.path.join(ordner, "tex", (m.get("texture") or "") + ".png"), m.get("texture") or "")
            for m in meta["materials"]]
    return out, texs


def _textures(texs, max_tex, area):
    """[(png, name)] -> (archive, {index in texs: (texture index, kind)}); same png only once"""
    from PIL import Image
    import gcenc
    entries, tex_of, seen, names = [], {}, {}, set()
    for i, (png, name) in enumerate(texs):
        if not name or not os.path.exists(png):
            continue
        key = os.path.abspath(png)
        if key not in seen:
            img = Image.open(png).convert("RGBA")
            w, h, mips, data = gcenc.encode_cmpr_mips(img, max_tex, area) if area else gcenc.encode_cmpr_mips(img, max_tex)
            kind = "punch" if img.getchannel("A").getextrema()[0] < 128 else "opaque"
            seen[key] = (len(entries), kind)
            nm, k = name[:27], 1
            while nm in names:                       # same name in two lanes: names must be unique (NGTL binds by name)
                nm, k = name[:24] + "_%d" % k, k + 1
            names.add(nm)
            entries.append((nm, gno.gvr(0x0E, w, h, data, mips)))
        tex_of[i] = seen[key]
    return archiv(entries), tex_of, [n for n, _g in entries]


def _tiny_tri(far):
    return (((0.0, far, 0.0), (0, 0, 0, 0), (0.0, 0.0)), ((0.0, far, 0.1), (0, 0, 0, 0), (0.0, 0.0)),
            ((0.1, far, 0.0), (0, 0, 0, 0), (0.0, 0.0)))


def _tiny_texture():
    import gcenc
    from PIL import Image
    w, h, mips, data = gcenc.encode_cmpr_mips(Image.new("RGBA", (8, 8), (0, 0, 0, 255)), 8)
    return archiv([("rw_leer", gno.gvr(0x0E, w, h, data, mips))])


def _gruppe(model, tex):
    return [model, tex, _dd_motion(), _material_motion()]


def karten(src, route, sc, tpl, far, gain, max_tex, area=None, keile=None, schienen=None):
    """-> {"0x67": 4 files, "0x6C": [4 files, 4 files]} for route["rundenwechsel"]. keile: ramp wedges of
    export_seaside.rampen_keile [(texture, P (3,3) level units, UV (3,2))] -> drawn in every lane (15.12., Mementos:
    the lap-switch map is only the lane hulls, the wedges of route.ramps were missing = invisible ramps).
    schienen: grind paths (Riders units, route.rail_paths) -> Metal City rail bar in every lane (same reason)"""
    rw = route["rundenwechsel"]
    tiny = mit_ngtl(knoten(gno.write_model([{"kind": "opaque", "tex": 0, "tris": [_tiny_tri(far)]}], tpl, letters=[0])),
                    ["rw_leer"])
    if not rw.get("hauptkarte_ohne"):
        raise ValueError("rundenwechsel: Hauptkarte mit Optik ist noch nicht umgesetzt (nur hauptkarte_ohne)")
    leer = _tiny_texture()
    # lanes 1/2/3 -> parts 2/3/4 = nodes 3/4/5 (node 0 = root, part k = node k + 1); parts 0/1 = nodes 1/2
    # get one hidden triangle each (the game writes two floats per lane into nodes 1/2)
    meshes, texs = [], []
    for part in (0, 1):
        meshes.append({"kind": "opaque", "tex": 0, "tris": [_tiny_tri(far)], "node": part})
    lanes = []
    for spur in ("1", "2", "3"):
        ordner = os.path.join(src, rw["spuren"][spur])
        tris_of, t = _lane_meshes(ordner, sc, len(texs), gain)
        texs += t
        lanes.append(tris_of)
    if keile:
        import tempfile
        import set2_extras
        bilder = dict(set2_extras._bilder())
        import export_seaside
        for _n in ("x_rampe_flugplatte", "x_rampe_weit", "x_rampe_hoch"):   # fly plate (A1), far / high ramp (15.12.)
            fp = export_seaside._rampen_bild(_n)
            if fp is not None:
                bilder[_n] = fp
        d = os.path.join(tempfile.gettempdir(), "riders_rampen_tex")
        os.makedirs(d, exist_ok=True)
        idx = {}
        for name in sorted({t for t, _p, _u in keile}):
            if name in bilder:
                png = os.path.join(d, name + ".png")
                bilder[name].save(png)
                idx[name] = len(texs)
                texs.append((png, name))
        for tris_of in lanes:
            for name, P, UV in keile:
                if name in idx:
                    tris_of.setdefault(idx[name], []).append(tuple(
                        (tuple(float(c) / sc for c in P[k]), (255, 255, 255, 255), (float(UV[k][0]), float(UV[k][1])))
                        for k in range(3)))
        print("rundenwechsel: %d Rampendreiecke in jeder Spur" % len(keile))
    if schienen:
        import numpy as np
        import streckenbau as se
        bar, png = se.RAIL_BAR_TEX[0], os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "strecken", se.RAIL_BAR_TEX[1])
        if os.path.exists(png):
            ti = len(texs)
            texs.append((png, bar))
            n = 0
            for pts in schienen:
                if len(pts) < 2:
                    continue
                for tex, _l, _f, tri in se.rail_bar(se.rail_spline(np.array(pts, float)), 1.0):
                    if tex != bar:                    # glow markers need additive blending: left out here
                        continue
                    for tris_of in lanes:
                        tris_of.setdefault(ti, []).append(tuple((tuple(p_), tuple(c_), tuple(uv)) for p_, uv, c_ in tri))
                    n += 1
            print("rundenwechsel: %d Schienendreiecke in jeder Spur" % n)
        else:
            print("rundenwechsel: Schienentextur fehlt (%s), Schienen unsichtbar" % png)
    archive, tex_of, tnames = _textures(texs, max_tex, area)
    ntex = len(tnames)
    n = [0, 0, 0]
    for k, tris_of in enumerate(lanes):
        for mi, tris in sorted(tris_of.items()):
            if mi not in tex_of:
                continue
            ti, kind = tex_of[mi]
            for i in range(0, len(tris), MESH_MAX):
                meshes.append({"kind": kind, "tex": ti, "tris": tris[i:i + MESH_MAX], "node": 2 + k})
            n[k] += len(tris)
    if not ntex:
        raise ValueError("rundenwechsel: keine Texturen in den Spuren")
    spuren = mit_ngtl(knoten(gno.write_model(meshes, tpl, letters=[0] * 5)), tnames)
    print("rundenwechsel: Spuren 1/2/3 = %s Dreiecke, %d Texturen, Modell %d Bytes" % (n, ntex, len(spuren)))
    return {0x67: _gruppe(tiny, leer), 0x6C: [_gruppe(spuren, archive), _gruppe(tiny, leer)]}


def zone(route, corr, coll_files):
    """collision type 12 gates (sub 0 at point zone.sub0, sub 1 at zone.sub1) into 0x71 file 1"""
    import collision
    z = route["rundenwechsel"].get("zone") or {}
    meshes = [m for m in collision.read(coll_files[1])] if len(coll_files) > 1 else []
    meshes = [m for m in meshes if m["attr"] != 0 or m["tris"][0][0][1] > -1000]   # dummy out
    for sub, key in ((0, "sub0"), (1, "sub1")):
        i = z.get(key)
        if i is None:
            continue
        p = corr.p[i]
        a, b = corr.p[max(0, i - 1)], corr.p[min(len(corr.p) - 1, i + 1)]
        tx, tz = b[0] - a[0], b[2] - a[2]
        ln = (tx * tx + tz * tz) ** 0.5 or 1.0
        lx, lz = -tz / ln, tx / ln                     # left of the driving direction
        q = route["points"][i]
        wl = q.get("wl", 40) / corr_scale(route) + ZONE_RAND
        wr = q.get("wr", 40) / corr_scale(route) + ZONE_RAND
        L = (p[0] + lx * wl, p[2] + lz * wl)
        R = (p[0] - lx * wr, p[2] - lz * wr)
        y0, y1 = p[1] - ZONE_UNTEN, p[1] + ZONE_OBEN
        A, B, C, D = (L[0], y0, L[1]), (R[0], y0, R[1]), (R[0], y1, R[1]), (L[0], y1, L[1])
        tris = [(A, B, C), (A, C, D), (A, C, B), (A, D, C)]       # both sides
        meshes.append({"tris": tris, "attr": (12 << 16) | sub, "kind": 0})
    if len(coll_files) < 2:
        raise ValueError("rundenwechsel: 0x71 hat keine Datei 1 für die Zone")
    out = list(coll_files)
    out[1] = collision.write(meshes)
    return out


def corr_scale(route):
    return route.get("scale", 7) or 7
