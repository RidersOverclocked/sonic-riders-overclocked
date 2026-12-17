"""Give a Sonic Riders object (layout type) another look: the object's model in its stage archive
group (file 0 = NGIF model with a named texture list, file 1 = its texture archive) keeps all its
nodes / materials / lists; new meshes are appended (tools/gno_append.py) and the original mesh sets
are switched off (count 0). Behaviour, collision and hit size stay those of the original object.

Example: Egg Factory robots (0x1B6C, ObjectEggRoboT) -> Pyramid Cave
ghosts, Ice Factory robots (0x1CFC, ObjectColdEggRobo) -> E-1000, Sand Ruins power block
(0x824 variant 1) -> small Eggman statue.

route.json "model_swaps": [{"type": 0x1B6C, "group": 0 (n-th group of that id), "height": 3.5,
    "source": {"kind": "sa2b_model", "archive": "_sa2b/models/stg28D", "index": 290,
               "textures": ["_sa2b/textures/e_ghostex/obake01.png", ...] (per material number),
               "up": "y" | "z", "yaw": 0} | {"kind": "level", "source": "_sa2b/stg25", "box": [...],
               "materials": ["kd_dc_sekizo2", ...]}}]
"""
import json
import math
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gno  # noqa: E402
import gno_append  # noqa: E402
import gno_read  # noqa: E402
import rail_model  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "strecken")
MAX_TEX = 128


def source_tris(src):
    """-> [(pos (3,3), uv (3,2), rgba (3,4), png path)] in source units"""
    out = []
    if src["kind"] == "sa2b_model":
        meta = json.load(open(os.path.join(LIB, src["archive"] + ".json")))
        raw = open(os.path.join(LIB, src["archive"] + ".bin"), "rb").read()
        m = meta["models"][src["index"]]
        n, f = m["count"], m["first"]
        rec = np.frombuffer(raw, np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("c", "u1", 4)]), n * 3, f * 72)
        mat = np.frombuffer(raw, "<u2", n, meta["tri_material"] + 2 * f)
        P, UV, C = rec["p"].reshape(n, 3, 3), rec["uv"].reshape(n, 3, 2), rec["c"].reshape(n, 3, 4)
        for k in range(n):
            name = m["materials"][mat[k]]
            ti = int(name.split("#")[1]) if "#" in name else 0
            png = src["textures"][ti % len(src["textures"])]
            out.append((P[k].astype(float), UV[k].astype(float), C[k], os.path.join(LIB, png)))
    else:                                            # cut from a library level (e.g. the Death Chamber statue)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import baukasten as bk
        L = bk.load_level(src["source"])
        mats = L["meta"]["materials"]
        b = src["box"]
        Cn = L["pos"].mean(1)
        sel = ((Cn[:, 0] >= b[0]) & (Cn[:, 0] <= b[3]) & (Cn[:, 1] >= b[1]) & (Cn[:, 1] <= b[4]) & (Cn[:, 2] >= b[2]) & (Cn[:, 2] <= b[5]))
        sel &= np.isin(L["mat"], [k for k, mm in enumerate(mats) if mm["texture"] in src["materials"]])
        for k in np.nonzero(sel)[0]:
            mm = mats[L["mat"][k]]
            out.append((L["pos"][k].astype(float), L["uv"][k].astype(float), L["col"][k],
                        os.path.join(LIB, src["source"], mm["file"])))
    return out


def place(tris, height, up="y", yaw=0.0, centre=True):
    """scale to height (model units of the object), up axis -> y, turned by yaw, centred on the
    bottom middle (centre=True: on the middle of the box, like the Sand Ruins power block)"""
    P = np.array([t[0] for t in tris])
    if up == "z":
        P = P[:, :, [0, 2, 1]] * [1, 1, -1]
    lo, hi = P.reshape(-1, 3).min(0), P.reshape(-1, 3).max(0)
    s = height / max(hi[1] - lo[1], 1e-6)
    mid = (lo + hi) / 2
    base = np.array([mid[0], mid[1] if centre else lo[1], mid[2]])
    P = (P - base) * s
    a = math.radians(yaw)
    x, z = P[..., 0].copy(), P[..., 2].copy()
    P[..., 0], P[..., 2] = x * math.cos(a) + z * math.sin(a), -x * math.sin(a) + z * math.cos(a)
    return [(P[k], t[1], t[2], t[3]) for k, t in enumerate(tris)]


def encode_png(path):
    from PIL import Image
    import gcenc
    img = Image.open(path).convert("RGBA")
    w, h, mips, data = gcenc.encode_cmpr_mips(img, MAX_TEX)
    return gno.gvr(0x0E, w, h, data, mips)


def swap(files, tris, model_i=0, arc_i=1):
    """files of one object group -> new files; tris from place()"""
    files = list(files)
    blob = files[model_i]
    old = gno_read.read_gno(blob)
    desc, texmap = next((m["desc"], m["texmap"]) for m in old["materials"] if m["texmap"])
    hf, ents = rail_model._arc_raw(files[arc_i])
    names = [n for n, _i in rail_model.texture_archive(files[arc_i])]
    by_png = {}
    for p, uv, c, png in tris:
        by_png.setdefault(png, []).append(tuple((tuple(map(float, p[k])), tuple(int(x) for x in c[k]), tuple(map(float, uv[k]))) for k in range(3)))
    meshes = []
    for png, tl in by_png.items():
        nm = ("x_" + os.path.splitext(os.path.basename(png))[0])[:31]
        if nm not in names:
            ents.append((0, nm.encode("ascii"), encode_png(png)))
            names.append(nm)
        meshes.append({"tris": tl, "tex": names.index(nm), "desc": desc, "texmap": texmap, "mtype": 0x101})
    files[arc_i] = rail_model._arc_write(hf, ents)
    # the model's own mesh sets off: their counts -> 0 (lists stay, indices of nodes / materials too)
    ch = {t: o for t, o, _s in gno_append._chunks(blob)}
    objoff = struct.unpack_from(">I", blob, ch[b"NGOB"] + 8)[0]
    n_sub_old = struct.unpack_from(">4f13i", blob[0x20:], objoff)[14]
    new = gno_append.append_meshes(blob, meshes, names)
    ch = {t: o for t, o, _s in gno_append._chunks(new)}
    objoff = struct.unpack_from(">I", new, ch[b"NGOB"] + 8)[0]
    h = struct.unpack_from(">4f13i", new[0x20:], objoff)
    p_sub = h[15]
    nb = bytearray(new)
    for k in range(n_sub_old):
        o = 0x20 + p_sub + 20 * k
        struct.pack_into(">I", nb, o + 4, 0)
        struct.pack_into(">I", nb, o + 12, 0)
    files[model_i] = bytes(nb)
    return files


def apply(groups, swaps):
    """route["model_swaps"] on the loaded stage groups (after the object groups were copied in)"""
    done = []
    for sw in swaps:
        same = [g for g in groups if g["id"] == sw["type"]]
        if len(same) <= sw.get("group", 0):
            print(f"Modelltausch {sw['type']:#x}: Gruppe fehlt")
            continue
        g = same[sw.get("group", 0)]
        tris = place(source_tris(sw["source"]), sw["height"], sw["source"].get("up", "y"), sw["source"].get("yaw", 0.0),
                     sw.get("centre", True))
        g["files"] = swap(g["files"], tris)
        done.append(f"{sw['type']:#x}/{sw.get('group', 0)}: {len(tris)} Dreiecke")
    if done:
        print("Modelltausch:", ", ".join(done))
