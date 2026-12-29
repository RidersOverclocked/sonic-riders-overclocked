"""Reader for SEGA NN GameCube models (.gno / NGIF) as used by Sonic Riders.

read_gno(blob) -> {'materials': [{'texture': name or '#index'}], 'meshes': [{'material', 'tris'}],
                   'skipped': vertex lists with fixed-point positions (not decoded yet)}
Same shape as rwworld/rwclump, tris = ((pos, uv, rgba) x3), positions in model space
(node matrices = inverse of the stored inverse bind matrices).
"""
import struct


def _chunks(b):
    o = 0
    while o + 8 <= len(b):
        tag = b[o:o + 4]
        size = struct.unpack_from("<I", b, o + 4)[0]
        yield tag, o, size
        if tag == b"NEND":
            break
        o += 8 + size


def _inv34(m):
    """inverse of a 3x4 row-major affine matrix [r00 r01 r02 t0, ...]"""
    a = [[m[0], m[1], m[2]], [m[4], m[5], m[6]], [m[8], m[9], m[10]]]
    t = [m[3], m[7], m[11]]
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-12:
        return None
    inv = [[(a[(j + 1) % 3][(i + 1) % 3] * a[(j + 2) % 3][(i + 2) % 3] - a[(j + 1) % 3][(i + 2) % 3] * a[(j + 2) % 3][(i + 1) % 3]) / det
            for j in range(3)] for i in range(3)]
    ti = [-(inv[i][0] * t[0] + inv[i][1] * t[1] + inv[i][2] * t[2]) for i in range(3)]
    return inv, ti


# Vertex positions are already in model space (2026-12-02: Metal City map, 535 sub meshes: centre
# to the stored bounding sphere median 19 units raw, 263 with the node matrix applied -> the map
# looked scattered). Applying the (bind) node matrices is wrong for these static models.
APPLY_NODES = False
POS_FRAC = {4: 4, 5: 6}   # s16 position formats -> fraction bits (checked against the mesh spheres)


def read_gno(b):
    texnames = None
    ngob = None
    for tag, o, size in _chunks(b):
        if tag == b"NGTL":
            D = b[0x20:]
            cnt_off = struct.unpack_from(">I", b, o + 8)[0]
            n, p = struct.unpack_from(">II", D, cnt_off)
            texnames = []
            for i in range(n):
                np_ = struct.unpack_from(">I", D, p + 0x14 * i + 4)[0]
                e = D.index(b"\0", np_)
                texnames.append(D[np_:e].decode("latin-1"))
        elif tag == b"NGOB":
            ngob = o
    if ngob is None:
        raise ValueError("no NGOB chunk")
    D = b[0x20:]
    objoff = struct.unpack_from(">I", b, ngob + 8)[0]
    h = struct.unpack_from(">4f15i", D, objoff)
    nMat, pMat, nVL, pVL, nPL, pPL, nNode, maxD, pNode, nMtx, nSub, pSub = h[4:16]
    # node matrices
    nodes = []
    for i in range(nNode):
        inv = struct.unpack_from(">12f", D, pNode + 0x80 * i + 0x30)
        nodes.append(_inv34(inv))
    # materials -> texture name
    mats = []
    for i in range(nMat):
        bits, _ff, pd = struct.unpack_from(">HHI", D, pMat + 8 * i)
        tex = None
        if bits & 2:
            tidx = struct.unpack_from(">I", D, pd + 0x5C + 4)[0]
            tex = texnames[tidx] if texnames and tidx < len(texnames) else "#%d" % tidx
        mats.append({"texture": tex, "bits": bits, "desc": bytes(D[pd:pd + 0x5C]),
                     "texmap": bytes(D[pd + 0x5C:pd + 0x70]) if bits & 2 else None})
    # vertex lists
    vls = []
    skipped = 0
    for i in range(nVL):
        _t, p = struct.unpack_from(">II", D, pVL + 8 * i)
        arr = {}
        for s in range(7):
            fmt, cnt, ptr = struct.unpack_from(">HHI", D, p + 8 * s)
            if not ptr:
                continue
            if s == 0:
                if fmt == 1:
                    arr["pos"] = [struct.unpack_from(">3f", D, ptr + 12 * k) for k in range(cnt)]
                elif fmt in POS_FRAC:                        # s16 xyz fixed point (e.g. SEGA Carnival)
                    f = 1.0 / (1 << POS_FRAC[fmt])
                    arr["pos"] = [tuple(v * f for v in struct.unpack_from(">3h", D, ptr + 6 * k)) for k in range(cnt)]
                    arr["model_space"] = True                # already in model space (= node bind position)
                else:
                    arr["pos"] = None
            elif s == 2:
                arr["col"] = [tuple(D[ptr + 4 * k:ptr + 4 * k + 4]) for k in range(cnt)]
            elif s == 3:
                if fmt == 1:
                    arr["uv"] = [struct.unpack_from(">2f", D, ptr + 8 * k) for k in range(cnt)]
                else:
                    arr["uv"] = [tuple(v / 256 for v in struct.unpack_from(">2h", D, ptr + 4 * k)) for k in range(cnt)]
        vls.append(arr)
    # primitive lists
    def parse_dl(dl, size):
        vcd_lo = vcd_hi = 0
        q, end, prims = dl, dl + size, []
        while q < end:
            op = D[q]
            if op == 0x08:                              # CP register
                reg = D[q + 1]
                val = struct.unpack_from(">I", D, q + 2)[0]
                if reg == 0x50:
                    vcd_lo = val
                elif reg == 0x60:
                    vcd_hi = val
                q += 6
            elif op == 0x10:                            # XF load
                n = struct.unpack_from(">H", D, q + 1)[0] + 1
                q += 5 + 4 * n
            elif op == 0x00:
                q += 1
            elif op & 0xF8 in (0x90, 0x98, 0xA0, 0x80):
                n = struct.unpack_from(">H", D, q + 1)[0]
                q += 3
                layout = []                             # (kind, bytes)
                if vcd_lo & 1:
                    layout.append(("mtx", 1))
                for t in range(8):
                    if vcd_lo >> (1 + t) & 1:
                        layout.append(("tmtx", 1))
                for kind, shift, src in (("pos", 9, vcd_lo), ("nrm", 11, vcd_lo), ("col", 13, vcd_lo), ("col1", 15, vcd_lo),
                                         ("uv", 0, vcd_hi)):
                    v = src >> shift & 3
                    if v == 2:
                        layout.append((kind, 1))
                    elif v == 3:
                        layout.append((kind, 2))
                    elif v == 1:
                        raise ValueError("direct attribute")
                for t in range(1, 8):
                    v = vcd_hi >> (2 * t) & 3
                    if v:
                        layout.append(("uv%d" % t, 1 if v == 2 else 2))
                verts = []
                for _ in range(n):
                    vv = {}
                    for kind, nb in layout:
                        vv[kind] = D[q] if nb == 1 else struct.unpack_from(">H", D, q)[0]
                        q += nb
                    verts.append(vv)
                prims.append((op & 0xF8, verts))
            else:
                break
        return prims

    meshes = []
    for s in range(nSub):
        typ, cnt, pm = struct.unpack_from(">III", D, pSub + 20 * s)
        for k in range(cnt):
            cx, cy, cz, r, node, mtx, mat, vl, pl = struct.unpack_from(">4f5I", D, pm + 0x24 * k)
            if vl >= len(vls) or vls[vl].get("pos") is None:
                skipped += 1
                continue
            arr = vls[vl]
            _t, pp = struct.unpack_from(">II", D, pPL + 8 * pl)
            _fl, dl, dsize, _z = struct.unpack_from(">4I", D, pp)
            m = nodes[node] if APPLY_NODES and node < len(nodes) and not arr.get("model_space") else None
            tris = []
            try:
                prims = parse_dl(dl, dsize)
            except Exception:
                skipped += 1
                continue

            def vtx(v):
                p = arr["pos"][v["pos"]]
                if m:
                    r, t = m
                    p = tuple(r[i][0] * p[0] + r[i][1] * p[1] + r[i][2] * p[2] + t[i] for i in range(3))
                uv = arr["uv"][v["uv"]] if "uv" in v and "uv" in arr else (0.0, 0.0)
                col = arr["col"][v["col"]] if "col" in v and "col" in arr else (255, 255, 255, 255)
                return (p, uv, col)
            for prim, verts in prims:
                if prim == 0x98:
                    for i in range(len(verts) - 2):
                        a, b_, c = verts[i], verts[i + 1], verts[i + 2]
                        tris.append((vtx(a), vtx(b_), vtx(c)) if i % 2 == 0 else (vtx(b_), vtx(a), vtx(c)))
                elif prim == 0x90:
                    for i in range(0, len(verts) - 2, 3):
                        tris.append((vtx(verts[i]), vtx(verts[i + 1]), vtx(verts[i + 2])))
                elif prim == 0xA0:                       # fan
                    for i in range(1, len(verts) - 1):
                        tris.append((vtx(verts[0]), vtx(verts[i]), vtx(verts[i + 1])))
            meshes.append({"material": mat, "tris": tris, "mtype": typ, "node": node})
    return {"materials": mats, "meshes": meshes, "skipped": skipped}
