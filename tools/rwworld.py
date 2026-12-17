"""RenderWare world (BSP) reader for Sonic Heroes GameCube levels.

Reads World (0x0B) chunks whose atomic sectors store their geometry as
GameCube native data (Native Data PLG 0x0510), as in Heroes' .BSP/.RG1 files.
Format details follow igorseabra4/RenderWareFile (NativeDataGC.cs).

Usage:
  python rwworld.py obj <out.obj> <file.bsp|.rg1> [...]
"""
import os
import struct
import sys

CH_STRUCT, CH_STRING, CH_EXT, CH_TEXTURE, CH_MATERIAL, CH_MATLIST = 0x01, 0x02, 0x03, 0x06, 0x07, 0x08
CH_ATOMIC_SECTOR, CH_PLANE_SECTOR, CH_WORLD = 0x09, 0x0A, 0x0B
PLG_BINMESH, PLG_NATIVE = 0x050E, 0x0510


def chunks(d, o, end):
    while o + 12 <= end:
        t, s, v = struct.unpack_from("<III", d, o)
        yield t, o + 12, s
        o += 12 + s


def read_material_list(d, o, s):
    it = chunks(d, o, o + s)
    t, so, ss = next(it)
    n = struct.unpack_from("<I", d, so)[0]
    refs = struct.unpack_from("<%di" % n, d, so + 4)
    mats = []
    for t, mo, ms in it:
        if t != CH_MATERIAL:
            continue
        tex = None
        color = (255, 255, 255, 255)
        for t2, o2, s2 in chunks(d, mo, mo + ms):
            if t2 == CH_STRUCT:
                color = tuple(d[o2 + 4:o2 + 8])
            if t2 == CH_TEXTURE:
                for t3, o3, s3 in chunks(d, o2, o2 + s2):
                    if t3 == CH_STRING and tex is None:
                        tex = d[o3:o3 + s3].split(b"\0")[0].decode("latin-1")
        mats.append({"texture": tex, "color": color})
    out = []
    for r in refs:
        out.append(mats.pop(0) if r < 0 else out[r])
    return out


def parse_native(d, o, s, mesh_materials):
    """Native Data PLG -> (positions, colors, uvs, [(material, [tri, ...])])"""
    t, so, ss = next(chunks(d, o, o + s))                    # Struct
    ntype, hlen, dlen = struct.unpack_from("<III", d, so)
    if ntype != 6:
        raise ValueError("not GameCube native data")
    p = so + 12
    token, serial, flags, nattr = struct.unpack_from(">HHII", d, p)
    p += 12
    attrs = []
    for i in range(nattr):
        start, attr, stride, itype, pad = struct.unpack_from(">IBBBB", d, p)
        attrs.append((start, attr, stride, itype))
        p += 8
    lists = []
    for m in mesh_materials:
        start, size = struct.unpack_from(">II", d, p)
        lists.append((m, start, size))
        p += 8
    base = p

    def parse_lists(fix):
        res = []
        for m, start, size in lists:
            q, end, tris = base + start, base + start + size, []
            while q < end:
                prim = d[q]
                q += 1
                if prim == 0:
                    continue
                if prim != 0x98:
                    raise ValueError("primitive %02X" % prim)
                n = struct.unpack_from(">H", d, q)[0]
                q += 2
                strip = []
                for _ in range(n):
                    if fix:
                        q += 1
                    idx = []
                    for (_, attr, _, itype) in attrs:
                        if itype == 2:
                            idx.append(d[q]); q += 1
                        elif itype == 3:
                            idx.append(struct.unpack_from(">H", d, q)[0]); q += 2
                        else:
                            raise ValueError("index type %d" % itype)
                    strip.append(tuple(idx))
                for k in range(2, len(strip)):
                    a, b, c = strip[k - 2], strip[k - 1], strip[k]
                    tri = (a, b, c) if k % 2 == 0 else (b, a, c)
                    if a[0] != b[0] and b[0] != c[0] and a[0] != c[0]:
                        tris.append(tri)
            if q != end:
                raise ValueError("display list overrun")
            res.append((m, tris))
        return res

    try:
        lists_out = parse_lists(False)
    except (ValueError, struct.error, IndexError):
        lists_out = parse_lists(True)

    data = {}
    for i, (start, attr, stride, itype) in enumerate(attrs):
        nxt = attrs[i + 1][0] if i + 1 < len(attrs) else dlen
        blob = d[base + start:base + nxt]
        if attr in (0x09, 0x0A):
            data[attr] = [struct.unpack_from(">3f", blob, k) for k in range(0, len(blob) - 11, 12)]
        elif attr == 0x0B:
            data[attr] = [tuple(blob[k:k + 4]) for k in range(0, len(blob) - 3, 4)]
        elif attr == 0x0D:
            data[attr] = [struct.unpack_from(">2f", blob, k) for k in range(0, len(blob) - 7, 8)]
    order = [a[1] for a in attrs]
    return data, order, lists_out


def read_world(path):
    """-> {'materials': [...], 'meshes': [{'material': i, 'tris': [((pos),(pos),(pos)) ...], 'uv':..., 'col':...}]}"""
    d = open(path, "rb").read()
    t, o, s = next(((t, o, s) for t, o, s in chunks(d, 0, len(d)) if t != 0x29), (None, 0, 0))   # Shadow: 0x29 group header
    if t != CH_WORLD:
        raise ValueError("not a RenderWare world")
    materials, meshes = [], []

    def sector(o, s):
        for t, co, cs in chunks(d, o, o + s):
            if t == CH_PLANE_SECTOR:
                sector(co, cs)
            elif t == CH_ATOMIC_SECTOR:
                atomic(co, cs)

    def atomic(o, s):
        it = list(chunks(d, o, o + s))
        st = next(x for x in it if x[0] == CH_STRUCT)
        window = struct.unpack_from("<I", d, st[1])[0]
        ext = next((x for x in it if x[0] == CH_EXT), None)
        if not ext:
            return
        binmesh = native = None
        for t, po, ps in chunks(d, ext[1], ext[1] + ext[2]):
            if t == PLG_BINMESH:
                binmesh = (po, ps)
            elif t == PLG_NATIVE:
                native = (po, ps)
        if binmesh and not native:
            plain(st, binmesh, window)
            return
        if not binmesh or not native:
            return
        flags, nmesh, nidx = struct.unpack_from("<III", d, binmesh[0])
        mesh_mats = [window + struct.unpack_from("<II", d, binmesh[0] + 12 + 8 * i)[1] for i in range(nmesh)]
        data, order, lists = parse_native(d, native[0], native[1], mesh_mats)
        ipos = order.index(0x09)
        iuv = order.index(0x0D) if 0x0D in order else None
        icol = order.index(0x0B) if 0x0B in order else None
        for m, tris in lists:
            out = []
            for tri in tris:
                out.append(tuple((data[0x09][v[ipos]],
                                  data[0x0D][v[iuv]] if iuv is not None else (0.0, 0.0),
                                  data[0x0B][v[icol]] if icol is not None else (255, 255, 255, 255)) for v in tri))
            meshes.append({"material": m, "tris": out})

    wflags = [0]

    def plain(st, binmesh, window):
        """Plain (non-native) atomic sector: little-endian arrays in the struct
        (positions, [normals], [prelit colours], UVs, triangles) + BinMesh index lists."""
        so = st[1]
        ntri, nvert = struct.unpack_from("<II", d, so + 4)
        p = so + 44
        pos = [struct.unpack_from("<3f", d, p + 12 * i) for i in range(nvert)]
        p += 12 * nvert
        fl = wflags[0]
        if fl & 0x10:                                     # normals
            p += 4 * nvert
        col = [(255, 255, 255, 255)] * nvert
        if fl & 0x08:                                     # prelit colours
            col = [tuple(d[p + 4 * i:p + 4 * i + 4]) for i in range(nvert)]
            p += 4 * nvert
        uv = [(0.0, 0.0)] * nvert
        if fl & 0x84:                                     # texture coordinates
            uv = [struct.unpack_from("<2f", d, p + 8 * i) for i in range(nvert)]
        bflags, nmesh, nidx = struct.unpack_from("<III", d, binmesh[0])
        q = binmesh[0] + 12
        for _ in range(nmesh):
            n, m = struct.unpack_from("<II", d, q)
            idx = struct.unpack_from("<%dI" % n, d, q + 8)
            q += 8 + 4 * n
            tris = []
            if bflags & 1:                                # triangle strip
                for i in range(n - 2):
                    a, b, c = idx[i], idx[i + 1], idx[i + 2]
                    if a == b or b == c or a == c:
                        continue
                    tris.append((a, b, c) if i % 2 == 0 else (b, a, c))
            else:
                tris = [idx[i:i + 3] for i in range(0, n - 2, 3)]
            out = [tuple((pos[v], uv[v], col[v]) for v in t) for t in tris if max(t) < nvert]
            meshes.append({"material": window + m, "tris": out})

    for t, co, cs in chunks(d, o, o + s):
        if t == CH_STRUCT and not wflags[0]:
            wflags[0] = struct.unpack_from("<I", d, co + 0x24)[0] if cs >= 0x28 else 0
        if t == CH_MATLIST:
            materials = read_material_list(d, co, cs)
        elif t in (CH_PLANE_SECTOR, CH_ATOMIC_SECTOR):
            (sector if t == CH_PLANE_SECTOR else atomic)(co, cs)
    return {"materials": materials, "meshes": meshes}


def write_obj(out_path, worlds, scale=1.0):
    mtl_path = os.path.splitext(out_path)[0] + ".mtl"
    texnames = set()
    with open(out_path, "w") as f:
        f.write("mtllib %s\n" % os.path.basename(mtl_path))
        vi = 1
        for name, w in worlds:
            f.write("o %s\n" % name)
            for mesh in w["meshes"]:
                tex = w["materials"][mesh["material"]]["texture"] if mesh["material"] < len(w["materials"]) else None
                texnames.add(tex or "none")
                f.write("usemtl %s\n" % (tex or "none"))
                for tri in mesh["tris"]:
                    for (p, uv, c) in tri:
                        f.write("v %.3f %.3f %.3f %.3f %.3f %.3f\nvt %.5f %.5f\n" % (
                            p[0] * scale, p[1] * scale, p[2] * scale, c[0] / 255, c[1] / 255, c[2] / 255, uv[0], 1 - uv[1]))
                    f.write("f %d/%d %d/%d %d/%d\n" % (vi, vi, vi + 1, vi + 1, vi + 2, vi + 2))
                    vi += 3
    with open(mtl_path, "w") as f:
        for t in sorted(texnames):
            f.write("newmtl %s\nKd 1 1 1\n%s\n" % (t, "" if t == "none" else "map_Kd textures/%s.png" % t))


if __name__ == "__main__":
    if sys.argv[1] == "obj":
        worlds = [(os.path.basename(p), read_world(p)) for p in sys.argv[3:]]
        write_obj(sys.argv[2], worlds)
        print(sum(len(m["tris"]) for _, w in worlds for m in w["meshes"]), "triangles")
