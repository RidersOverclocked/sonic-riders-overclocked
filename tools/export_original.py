"""Write an edited ORIGINAL track (editor folder strecken/original_NN_*, tools/import_riders.py)
back into the game: the original stage archives stay as they are (map, collision, textures,
sky, AI and course line), only what the editor changes is replaced.

    python tools/export_original.py <track folder> <archive name>     e.g. original_01_metal_city 1

Plan (2026-12-02), based on tools/poc_rings_to_itemboxes.py (all Metal City rings -> item boxes,
patched in place into 1 / 1M / 1V):
  * layout 0x131: one entry per editor object. Objects that came from the original layout
    ("original" = entry index) keep their 48 bytes and tail word; position, rotation, par and
    variant are written from the editor. New objects are built from a template entry like the
    own tracks (export_seaside._object_entry); deleted objects are left out.
  * models of object types the stage does not have are copied from the "src" stage (all
    groups with that id: Night Chase has three 0x824 groups, one per variant).
  * grind rails 0xCA: kept byte-exact while unchanged, else rebuilt from the editor rails; new or
    changed rails also get a visible model appended to the map (rail_model.py).
  * the layout, rails and course line are byte-identical in n / nM / nV (checked for Metal City
    and SEGA Carnival): the same change goes into all three.
Writes work/us/stages/<archive>{,M,V}.
"""
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import export_seaside as es  # noqa: E402
import paths  # noqa: E402
import rail_model  # noqa: E402
import streckenbau as se  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EPS = 1e-3
# RAIL_GROUP: Digital Dimension has three 0xCA groups (different rail sets); the editor import
# (import_riders.py, dict by group id) took the LAST one -> compare / write that one too (2026-12-02:
# taking the first made the untouched Digital Dimension count as edited)


def _entries(b):
    n = struct.unpack_from(">H", b, 2)[0]
    return n, [bytes(b[8 + 48 * i:8 + 48 * i + 48]) for i in range(n)], \
        [struct.unpack_from(">H", b, 8 + 48 * n + 2 * i)[0] for i in range(n)]


def _same(a, b):
    return all(abs(float(x) - float(y)) <= EPS for x, y in zip(a, b)) and len(a) == len(b)


def build_layout(orig, objects):
    """-> (new layout file 0, changed / new / removed counts)"""
    n, ents, tails = _entries(orig)
    out_e, out_t = bytearray(), bytearray()
    changed = new = 0
    used = set()
    for o in objects:
        i = o.get("original")
        if i is not None and 0 <= i < n and struct.unpack_from(">H", ents[i], 0)[0] == o["type"]:
            e = bytearray(ents[i])
            used.add(i)
            before = bytes(e)
            struct.pack_into(">3f", e, 0x0C, *[float(v) for v in o["pos"]])
            struct.pack_into(">3f", e, 0x18, float(o.get("pitch", 0.0)), float(o.get("yaw", 0.0)), float(o.get("roll", 0.0)))
            if "par" in o:
                struct.pack_into(">3f", e, 0x24, *[float(v) for v in o["par"]])
            if "variant" in o:
                struct.pack_into(">I", e, 8, int(o["variant"]))
            # unchanged values (rounded in route.json): keep the original bytes exactly
            if _same(struct.unpack_from(">9f", before, 0x0C), struct.unpack_from(">9f", e, 0x0C)) and before[8:12] == bytes(e[8:12]):
                e = bytearray(before)
            else:
                changed += 1
            out_e += e
            out_t += struct.pack(">H", tails[i])
        else:
            e, tv = es._object_entry(o, orig, n)
            out_e += e
            out_t += struct.pack(">H", tv)
            new += 1
    k = len(out_e) // 48
    out = bytearray(struct.pack(">HHI", 0x8000, k, 46 * k + 8)) + out_e + out_t
    out += bytes(-len(out) % 0x20)
    return bytes(out), changed, new, n - len(used)


def rails_changed(orig_blob, rails):
    try:
        orig = [q for q in paths.read_paths(orig_blob) if len(q["points"]) > 1 and q["points"][0][1] > -5000]
    except AssertionError:
        return True
    if len(orig) != len(rails):
        return True
    for q, r in zip(orig, rails):
        if len(q["points"]) != len(r["points"]) or not all(_same(a, b) for a, b in zip(q["points"], r["points"])):
            return True
    return False


def export(src, archive, stage, ziel=None):
    """ziel: folder for the archives (default work/us/stages; 13.12. for test builds / Bauanleitung)"""
    route = json.load(open(os.path.join(src, "route.json")))
    base = os.path.join(ROOT, "extracted_us", "files", str(stage))
    out = os.path.join(ziel or os.path.join(ROOT, "work", "us", "stages"), archive)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    report = None
    for suffix in ("", "M", "V"):
        groups, comp = paths.load_stage(base + suffix)
        lay = next(g for g in groups if g["id"] == 0x131)
        new_lay, changed, new, removed = build_layout(lay["files"][0], route.get("objects", []))
        lay["files"] = [new_lay] + lay["files"][1:]
        rails = route.get("rails", [])
        g_ca = ([g for g in groups if g["id"] == 0xCA] or [None])[-1]   # see RAIL_GROUP
        rails_new = bool(g_ca and rails_changed(g_ca["files"][0], rails))
        rail_tris = 0
        if rails_new:
            # unchanged original rails stay byte-exact (their tails / samples), only new or changed
            # ones are generated (es.rail_paths: 6.5-unit samples, tail = 0, grind speed)
            blob = g_ca["files"][0]
            orig = paths.read_paths(blob)
            offs = struct.unpack_from(">%dI" % len(orig), blob, 12)
            for q, o in zip(orig, offs):
                q["sphere"] = paths._sphere(blob, o)
            kept = [q for q in orig if len(q["points"]) > 1 and q["points"][0][1] > -5000]
            out_paths, drawn = [], []
            for i, r in enumerate(rails):
                if i < len(kept) and len(kept[i]["points"]) == len(r["points"]) and all(_same(a, b) for a, b in zip(kept[i]["points"], r["points"])):
                    out_paths.append(kept[i])
                else:
                    # grind path along the same Catmull-Rom curve as the visible bar and the editor
                    # (a straight polyline through the points was up to 8.5 units off, user 2026-12-02)
                    curve = se.rail_spline(np.array(r["points"], float)).tolist()
                    pth = paths.make_path(curve, 6.5)
                    pth["tail"] = struct.pack(">HH", 0, int(r.get("speed", 240))) + bytes(14)
                    out_paths.append(pth)
                    drawn.append([list(map(float, q)) for q in r["points"]])
            g_ca["files"] = [paths.write_paths(out_paths)]
            # new / changed rails get a visible model in the map (rail_model.py, original data kept)
            rail_tris = rail_model.add_rails(groups, drawn)
        have = {g["id"] for g in groups}
        copied = []
        for o in route.get("objects", ()):
            if o["type"] not in have and o.get("src"):
                src_groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(o["src"])))
                for sg in [g for g in src_groups if g["id"] == o["type"]]:
                    groups.append({"id": sg["id"], "first": 0, "files": list(sg["files"])})
                have.add(o["type"])
                copied.append(hex(o["type"]))
        paths.save_stage(out + suffix, groups, comp)
        report = report or {"changed": changed, "new": new, "removed": removed, "rails": rails_new, "copied": copied,
                            "rail_tris": rail_tris}
    print(f"{os.path.basename(src)} -> {archive}: {report['changed']} Objekte geändert, {report['new']} neu, "
          f"{report['removed']} entfernt, Schienen {'neu' if report['rails'] else 'original'}"
          + (f" ({report['rail_tris']} Dreiecke sichtbar)" if report["rail_tris"] else "")
          + (f", Modelle kopiert: {', '.join(report['copied'])}" if report["copied"] else ""))
    return report


def is_edited(src, stage):
    """True if the editor folder differs from its original stage (objects or rails)"""
    route = json.load(open(os.path.join(src, "route.json")))
    groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(stage)))
    lay = next(g for g in groups if g["id"] == 0x131)["files"][0]
    new_lay, changed, new, removed = build_layout(lay, route.get("objects", []))
    if changed or new or removed:
        return True
    g_ca = ([g for g in groups if g["id"] == 0xCA] or [None])[-1]       # see RAIL_GROUP
    return bool(g_ca and rails_changed(g_ca["files"][0], route.get("rails", [])))


if __name__ == "__main__":
    folder, arc = sys.argv[1], sys.argv[2]
    src = folder if os.path.isdir(folder) else os.path.join(ROOT, "strecken", folder)
    st = json.load(open(os.path.join(src, "route.json")))["original"]
    export(src, arc, st)
