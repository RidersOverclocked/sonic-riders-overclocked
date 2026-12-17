"""Visible grind rails for ORIGINAL tracks (user 2026-12-02, "Weg 2": "alles übernehmen und nur die
Änderungen neu reinschreiben"; the original tracks stay playable as they are - the user keeps theirs
untouched, but others may edit them, so this has to work for every stage).

New or changed editor rails get the standard rail look (Metal City rail 1: yellow bar st01_rail02,
blue glow st01_rail00 at the start, red st01_rail01 at the end; streckenbau.rail_bar). The triangles
are appended to the stage's own map models with tools/gno_append.py (original data byte-exact):

  * each triangle goes to the map model whose bounding sphere is nearest (inside it if possible),
    so it is drawn together with the map piece around it;
  * materials: the original Metal City material blocks of the three rail textures (rail kit), the bar
    opaque (0x101), the glow translucent (0x102, additive blend from the original block);
  * textures: missing rail textures are appended to the stage's map texture archive (raw GVR bytes
    from Metal City; old indices keep their numbers). Models with a named texture list (NGTL) get the
    new names appended too (the list has the archive's order).

add_rails(groups, rails) -> number of triangles added; groups as from paths.load_stage (changed in place),
rails: [[(x, y, z), ...], ...] editor points.
"""
import math
import os
import struct

import numpy as np

import gno_append
import gno_read
import paths
from import_riders import MAP_GROUPS, is_texture_archive, texture_archive

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT_STAGE = 1
KIT_NAMES = ("st01_rail02", "st01_rail00", "st01_rail01")       # bar, start glow, end glow
_kit = None
CELL = 40.0                                                     # grid cell for the map-piece choice


def _arc_raw(b):
    """texture archive -> (name flag, [(flag byte, raw name bytes, raw GVR bytes)])"""
    n, _z, hf = struct.unpack_from(">HBB", b, 0)
    offs = struct.unpack_from(">%dI" % n, b, 4)
    flags = b[4 + 4 * n:4 + 5 * n] if hf else bytes(n)
    q = 4 + 4 * n + (n if hf else 0)
    names = []
    for _k in range(n):
        e = b.index(b"\0", q)
        names.append(b[q:e])
        q = e + 1
    ends = sorted(set(offs)) + [len(b)]
    raw = [b[o:ends[ends.index(o) + 1]] for o in offs]
    return hf, [(flags[k], names[k], raw[k]) for k in range(n)]


def _arc_write(hf, entries):
    n = len(entries)
    head = bytearray(struct.pack(">HBB", n, 0, hf)) + bytes(4 * n)
    if hf:
        head += bytes(e[0] for e in entries)
    for e in entries:
        head += e[1] + b"\0"
    head += bytes(-len(head) % 0x20)
    data = bytearray()
    for i, e in enumerate(entries):
        struct.pack_into(">I", head, 4 + 4 * i, len(head) + len(data))
        data += e[2]
        data += bytes(-len(data) % 0x20)
    return bytes(head + data)


def _map_files(groups):
    """[(group, file index)] of map models and the map texture archive (group, index)"""
    models, arc = [], None
    for g in groups:
        if g["id"] not in MAP_GROUPS:
            continue
        for i, b in enumerate(g["files"]):
            if is_texture_archive(b):
                arc = (g, i)
            elif b[:4] == b"NGIF" and b"NGOB" in b[:0x40] or (b[:4] == b"NGIF" and b[0x20:0x24] == b"NGTL"):
                try:
                    gno_read.read_gno(b)
                except Exception:
                    continue
                models.append((g, i))
    return models, arc


def kit():
    """Metal City: {name: (material block 0x5C, texmap 0x14, archive flag, raw name, raw GVR)}"""
    global _kit
    if _kit is None:
        groups, _c = paths.load_stage(os.path.join(ROOT, "extracted_us", "files", str(KIT_STAGE)))
        models, (ag, ai) = _map_files(groups)
        _hf, ents = _arc_raw(ag["files"][ai])
        names = [n for n, _i in texture_archive(ag["files"][ai])]
        _kit = {}
        for g, i in models:
            for m in gno_read.read_gno(g["files"][i])["materials"]:
                if not m["texmap"]:
                    continue
                ti = struct.unpack_from(">I", m["texmap"], 4)[0]
                nm = names[ti] if ti < len(names) else None
                if nm in KIT_NAMES and nm not in _kit:
                    _kit[nm] = (m["desc"], m["texmap"], ents[ti][0], ents[ti][1], ents[ti][2])
        assert set(_kit) == set(KIT_NAMES), "Schienen-Materialien in Metal City nicht gefunden"
    return _kit


def _sphere_of(blob):
    ch = {t: o for t, o, _s in gno_append._chunks(blob)}
    objoff = struct.unpack_from(">I", blob, ch[b"NGOB"] + 8)[0]
    return struct.unpack_from(">4f", blob, 0x20 + objoff)


def add_rails(groups, rails):
    import streckenbau as se
    tris = []
    for pts in rails:
        if len(pts) > 1:
            tris += se.rail_bar(se.rail_spline(np.array(pts, float)), 1.0)
    if not tris:
        return 0
    models, arc = _map_files(groups)
    if not models or not arc:
        return 0                                    # e.g. Metal City 1M / 1V: no map of their own
    K = kit()
    ag, ai = arc
    hf, ents = _arc_raw(ag["files"][ai])
    names = [n for n, _i in texture_archive(ag["files"][ai])]
    tex_idx = {}
    for nm in KIT_NAMES:
        if nm in names:
            tex_idx[nm] = names.index(nm)
        else:
            _d, _t, flag, rawname, gvr = K[nm]
            ents.append((flag, rawname, gvr))
            names.append(nm)
            tex_idx[nm] = len(names) - 1
    if len(ents) > len(texture_archive(ag["files"][ai])):
        ag["files"][ai] = _arc_write(hf, ents)
    # map model per triangle: the one with the most own geometry around it (CELL grid, 3x3x3 cells);
    # the game hides map pieces by course section, the bounding-sphere centre picked pieces that were
    # hidden where the rail is seen ("verschwindet an ein paar Stellen", 2026-12-02); fallback: sphere
    spheres = [_sphere_of(g["files"][i]) for g, i in models]
    grid = {}
    for j, (g, i) in enumerate(models):
        for m in gno_read.read_gno(g["files"][i])["meshes"]:
            for tri in m["tris"]:
                for v in tri:
                    k = tuple(int(math.floor(x / CELL)) for x in v[0])
                    cnt = grid.setdefault(k, {})
                    cnt[j] = cnt.get(j, 0) + 1
    per = {}
    for t in tris:
        tex, _l, _f, tri = t
        c = [sum(p[0][k] for p in tri) / 3 for k in range(3)]
        ck = tuple(int(math.floor(x / CELL)) for x in c)
        score = {}
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for j, n in grid.get((ck[0] + dx, ck[1] + dy, ck[2] + dz), {}).items():
                        score[j] = score.get(j, 0) + n
        if score:
            best = max(score, key=score.get)
        else:
            best = min(range(len(models)), key=lambda j: max(0.0, math.dist(c, spheres[j][:3]) - spheres[j][3]) * 1e6
                       + math.dist(c, spheres[j][:3]))
        per.setdefault(best, {}).setdefault(tex, []).append(tuple((p, col, uv) for p, uv, col in tri))
    for j, by_tex in per.items():
        g, i = models[j]
        meshes = [{"tris": tl, "tex": tex_idx[tex], "desc": K[tex][0], "texmap": K[tex][1],
                   "mtype": 0x101 if tex == KIT_NAMES[0] else 0x102} for tex, tl in by_tex.items()]
        g["files"][i] = gno_append.append_meshes(g["files"][i], meshes, names)
    return len(tris)
