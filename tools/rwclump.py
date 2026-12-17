"""RenderWare clump (.DFF) reader for Sonic Heroes / Shadow the Hedgehog (GameCube).

Clump 0x10 -> Frame list 0x0E (rotation 3x3, position, parent), Geometry list 0x1A
(Geometry 0x0F: material list + BinMesh 0x50E + GameCube Native Data 0x510, or
plain little-endian arrays), Atomics 0x14 (frame index, geometry index).
Every atomic's triangles are transformed by its frame's world matrix.

read_clump(path_or_bytes) -> {'materials': [...], 'meshes': [{'material', 'tris'}]}
(same shape as rwworld.read_world, tris = ((pos, uv, rgba) x3)).
"""
import struct

import rwworld
from rwworld import chunks, read_material_list, parse_native, CH_STRUCT, CH_EXT, CH_MATLIST, PLG_BINMESH, PLG_NATIVE

CH_FRAMELIST, CH_GEOMETRY, CH_CLUMP, CH_ATOMIC, CH_GEOMLIST = 0x0E, 0x0F, 0x10, 0x14, 0x1A


def _frames(d, o, s):
    st = next(chunks(d, o, o + s))
    n = struct.unpack_from("<I", d, st[1])[0]
    fr = []
    for i in range(n):
        v = struct.unpack_from("<12fiI", d, st[1] + 4 + 56 * i)
        rot = v[0:9]
        pos = v[9:12]
        fr.append((rot, pos, v[12]))
    world = []
    for i, (rot, pos, parent) in enumerate(fr):
        m = (rot, pos)
        if 0 <= parent < i:
            m = _mul(world[parent], m)
        world.append(m)
    return world


def _mul(a, b):
    """world = a * b (row vectors: p' = p * R + t)"""
    ra, ta = a
    rb, tb = b
    r = [sum(rb[i * 3 + k] * ra[k * 3 + j] for k in range(3)) for i in range(3) for j in range(3)]
    t = [sum(tb[k] * ra[k * 3 + j] for k in range(3)) + ta[j] for j in range(3)]
    return (r, t)


def _xf(m, p):
    r, t = m
    return tuple(p[0] * r[j] + p[1] * r[3 + j] + p[2] * r[6 + j] + t[j] for j in range(3))


def _geometry(d, o, s):
    it = list(chunks(d, o, o + s))
    st = next(x for x in it if x[0] == CH_STRUCT)
    fmt, ntri, nvert, nmorph = struct.unpack_from("<IiiI", d, st[1])
    mats = []
    binmesh = native = None
    for t, co, cs in it:
        if t == CH_MATLIST:
            mats = read_material_list(d, co, cs)
        elif t == CH_EXT:
            for t2, po, ps in chunks(d, co, co + cs):
                if t2 == PLG_BINMESH:
                    binmesh = (po, ps)
                elif t2 == PLG_NATIVE:
                    native = (po, ps)
    meshes = []
    if not binmesh:
        return mats, meshes
    bflags, nmesh, nidx = struct.unpack_from("<III", d, binmesh[0])
    if native:
        mesh_mats = [struct.unpack_from("<II", d, binmesh[0] + 12 + 8 * i)[1] for i in range(nmesh)]
        data, order, lists = parse_native(d, native[0], native[1], mesh_mats)
        ipos = order.index(0x09)
        iuv = order.index(0x0D) if 0x0D in order else None
        icol = order.index(0x0B) if 0x0B in order else None
        for m, tris in lists:
            meshes.append({"material": m, "tris": [tuple((data[0x09][v[ipos]],
                                                          data[0x0D][v[iuv]] if iuv is not None else (0.0, 0.0),
                                                          data[0x0B][v[icol]] if icol is not None else (255, 255, 255, 255))
                                                         for v in tri) for tri in tris]})
        return mats, meshes
    # plain geometry: [prelit], [uv sets], triangles, then morph target(s)
    p = st[1] + 16
    col = [(255, 255, 255, 255)] * nvert
    if fmt & 0x08:
        col = [tuple(d[p + 4 * i:p + 4 * i + 4]) for i in range(nvert)]
        p += 4 * nvert
    nuv = (fmt >> 16) & 0xFF or (2 if fmt & 0x80 else 1 if fmt & 0x04 else 0)
    uv = [(0.0, 0.0)] * nvert
    if nuv:
        uv = [struct.unpack_from("<2f", d, p + 8 * i) for i in range(nvert)]
        p += 8 * nvert * nuv
    p += 8 * ntri
    p += 16                                                  # bounding sphere
    has_v, has_n = struct.unpack_from("<II", d, p)
    p += 8
    pos = [struct.unpack_from("<3f", d, p + 12 * i) for i in range(nvert)] if has_v else []
    q = binmesh[0] + 12
    for _ in range(nmesh):
        n, m = struct.unpack_from("<II", d, q)
        idx = struct.unpack_from("<%dI" % n, d, q + 8)
        q += 8 + 4 * n
        tris = []
        if bflags & 1:
            for i in range(n - 2):
                a, b, c = idx[i], idx[i + 1], idx[i + 2]
                if a != b and b != c and a != c:
                    tris.append((a, b, c) if i % 2 == 0 else (b, a, c))
        else:
            tris = [idx[i:i + 3] for i in range(0, n - 2, 3)]
        if pos:
            meshes.append({"material": m, "tris": [tuple((pos[v], uv[v], col[v]) for v in t) for t in tris if max(t) < nvert]})
    return mats, meshes


def read_clump(src):
    d = open(src, "rb").read() if isinstance(src, str) else src
    t, o, s = next(((t, o, s) for t, o, s in chunks(d, 0, len(d)) if t != 0x29), (None, 0, 0))
    if t != CH_CLUMP:
        raise ValueError("not a RenderWare clump")
    world, geoms, atomics = [], [], []
    for t, co, cs in chunks(d, o, o + s):
        if t == CH_FRAMELIST:
            world = _frames(d, co, cs)
        elif t == CH_GEOMLIST:
            for t2, go, gs in chunks(d, co, co + cs):
                if t2 == CH_GEOMETRY:
                    geoms.append(_geometry(d, go, gs))
        elif t == CH_ATOMIC:
            st = next(chunks(d, co, co + cs))
            fi, gi = struct.unpack_from("<II", d, st[1])
            atomics.append((fi, gi))
    materials, meshes = [], []
    for fi, gi in atomics or [(0, i) for i in range(len(geoms))]:
        if gi >= len(geoms):
            continue
        mats, gm = geoms[gi]
        base = len(materials)
        materials += mats
        m = world[fi] if fi < len(world) else None
        for mesh in gm:
            tris = mesh["tris"]
            if m:
                tris = [tuple((_xf(m, p), uv, c) for p, uv, c in tri) for tri in tris]
            meshes.append({"material": base + mesh["material"], "tris": tris})
    return {"materials": materials, "meshes": meshes}
