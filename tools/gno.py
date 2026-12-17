"""Writes SEGA NN GameCube models (.gno, "NGIF") for Sonic Riders stage chunks,
and Riders texture archives (GVR list).

Model layout (as in the stage chunks of archive group 0xA7):
  NGIF header, NGOB chunk (big-endian payload, pointers relative to 0x20),
  NOF0 (offsets of all non-null pointers), NEND.
  One root node (identity), one vertex list + one primitive list per mesh,
  separately indexed attributes: positions f32x3 (fmt 1), colours RGBA8 (fmt 1),
  UVs s16x2 / 256 (fmt 2). Display list: GX triangles, u16 indices POS, CLR0, TEX0.
Material descriptors are copied from an original stage chunk (templates), only
the texture index changes. Texture indices are global indices into the stage
texture archive (last file of group 0xA7).
"""
import math
import struct

MESH_OPAQUE, MESH_PUNCH, MESH_TRANS = 0x101, 0x104, 0x102
PRIM_FLAGS = 0x00E1002A          # pos + colour + uv
DL_HEAD = bytes.fromhex("0850000066000860000000031000001008000000" "11")   # VCD lo/hi, XF invtxspec


def stripify(tris):
    """Greedy triangle strips. tris: [(v0, v1, v2)] (vertices = hashable index tuples, GX
    order). -> (strips [[v...]] with >= 2 triangles, leftover single triangles)."""
    edge = {}
    for i, (a, b, c) in enumerate(tris):
        for e in ((a, b), (b, c), (c, a)):
            edge.setdefault(e, []).append(i)
    used = [False] * len(tris)
    strips, rest = [], []

    def nxt(u, v):                      # unused triangle containing directed edge (v, u)
        for j in edge.get((v, u), ()):
            if not used[j]:
                return j
        return None
    for i, (a, b, c) in enumerate(tris):
        if used[i]:
            continue
        used[i] = True
        best = None
        for s0, s1, s2 in ((a, b, c), (b, c, a), (c, a, b)):
            st = [s0, s1, s2]
            taken = []
            while True:
                u, v = st[-2], st[-1]
                # strip parity: triangle k uses (st[k], st[k+1], st[k+2]), odd ones reversed
                odd = (len(st) - 2) % 2 == 1
                j = nxt(v, u) if not odd else nxt(u, v)
                if j is None or j in taken:
                    break
                t = tris[j]
                w = [x for x in t if x != u and x != v]
                if len(w) != 1:
                    break
                cand = st + [w[0]]
                k = len(cand) - 3
                tri = (cand[k], cand[k + 1], cand[k + 2]) if k % 2 == 0 else (cand[k + 1], cand[k], cand[k + 2])
                if tri not in ((t[0], t[1], t[2]), (t[1], t[2], t[0]), (t[2], t[0], t[1])):
                    break
                used[j] = True
                taken.append(j)
                st = cand
            if best is None or len(st) > len(best[0]):
                if best:
                    for j in best[1]:
                        used[j] = False
                best = (st, taken)
            else:
                for j in taken:
                    used[j] = False
        st, taken = best
        for j in taken:
            used[j] = True
        if len(st) > 3:
            strips.append(st)
        else:
            rest.append(tris[i])
    return strips, rest


class Buf:
    def __init__(self):
        self.b = bytearray()
        self.ptrs = []           # offsets (relative to data start) of pointer fields

    def tell(self):
        return len(self.b)

    def align(self, n):
        self.b += bytes(-len(self.b) % n)

    def put(self, fmt, *v):
        o = len(self.b)
        self.b += struct.pack(">" + fmt, *v)
        return o

    def ptr_at(self, off, value):
        struct.pack_into(">I", self.b, off, value)
        if value:
            self.ptrs.append(off)


def read_templates(chunk):
    """-> {'opaque': (desc 0x5C bytes, texmap 0x14), 'punch': ..., 'node': node record} from an original chunk."""
    D = chunk[0x20:]
    objoff = struct.unpack_from(">I", D, 8)[0]
    h = struct.unpack_from(">4f15i", D, objoff)
    nMat, pMat, nNode, pNode, nSub, pSub = h[4], h[5], h[10], h[12], h[14], h[15]
    mats = [struct.unpack_from(">HHI", D, pMat + 8 * i) for i in range(nMat)]
    usage = {}
    for i in range(nSub):
        typ, cnt, pm = struct.unpack_from(">III", D, pSub + 20 * i)
        for k in range(cnt):
            mat = struct.unpack_from(">I", D, pm + 0x24 * k + 0x18)[0]
            usage.setdefault(typ, mat)
    out = {}
    for typ, key in ((MESH_OPAQUE, "opaque"), (MESH_PUNCH, "punch"), (MESH_TRANS, "trans")):
        m = usage.get(typ, usage.get(MESH_OPAQUE))
        pd = mats[m][2]
        out[key] = (bytes(D[pd:pd + 0x5C]), bytes(D[pd + 0x5C:pd + 0x5C + 0x14]))
    for i in range(nNode):
        rec = bytes(D[pNode + 0x80 * i:pNode + 0x80 * (i + 1)])
        if struct.unpack_from(">h", rec, 4)[0] >= 0:       # node with a matrix (carries meshes)
            out.setdefault("node", rec)
        else:
            out.setdefault("root", rec)                     # root node (no matrix, parent of all)
    return out


def _sphere(points):
    lo = [min(p[i] for p in points) for i in range(3)]
    hi = [max(p[i] for p in points) for i in range(3)]
    c = [(lo[i] + hi[i]) / 2 for i in range(3)]
    return c, max(math.dist(c, p) for p in points), lo, hi


def _node_record(tpl_rec, flags, mtx, parent, child, sibling, c, r, half, word70):
    """0x80-byte node: u32 flags, s16 matrix / parent / child / sibling, identity transform,
    clip sphere +0x60 (centre, radius), +0x70 visibility word (byte +0x73 = map portal letter,
    0 = always drawn; byte +0x72 = second portal set), +0x74 half extents of the clip box
    (flag 0x00200000; checked against Metal City 2026-12-04: = half the vertex bounds)."""
    node = bytearray(tpl_rec)
    struct.pack_into(">I4h", node, 0, flags, mtx, parent, child, sibling)
    struct.pack_into(">3f3i3f", node, 0x0C, 0, 0, 0, 0, 0, 0, 1, 1, 1)
    struct.pack_into(">12f", node, 0x30, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
    struct.pack_into(">4f", node, 0x60, *c, r)
    struct.pack_into(">I3f", node, 0x70, word70, *half)
    return node


def write_model(meshes, tpl, origin_spheres=False, letters=None):
    """meshes: [{'kind': 'opaque'|'punch'|'trans', 'tex': global texture index,
                 'tris': [((pos, rgba, uv) x3), ...], optional 'node': part index}] -> .gno bytes
    origin_spheres: node / mesh bounding spheres centred on the origin and enclosing everything
    (the stage map draw culls chunks far from the origin otherwise).
    letters: one map portal letter per part (0 = always drawn) -> a root node plus one node per
    part, each with its own clip sphere / box; the game draws a part only while the camera's
    portal box letter is its letter or a neighbour (Weltenteile, BOOST Paket 1, 2026-12-04)."""
    B = Buf()
    B.put("4sI", b"NGOB", 0)          # size patched later (little endian)
    B.put("II", 0, 0)                 # object offset, pad
    # ---- vertex data per mesh
    vls, pls, info = [], [], []
    for m in meshes:
        pos, col, uv = {}, {}, {}
        idx = []
        for tri in m["tris"]:
            for p, c, t in tri:
                kp = tuple(round(x, 4) for x in p)
                kc = tuple(c)
                kt = (max(-32768, min(32767, int(round(t[0] * 256)))), max(-32768, min(32767, int(round(t[1] * 256)))))
                idx.append((pos.setdefault(kp, len(pos)), col.setdefault(kc, len(col)), uv.setdefault(kt, len(uv))))
        if max(len(pos), len(col), len(uv)) > 65535:
            raise ValueError("mesh too large")
        B.align(0x20)
        po = B.tell()
        for p in pos:
            B.put("3f", *p)
        B.align(4)
        co = B.tell()
        for c in col:
            B.put("4B", *c)
        B.align(4)
        uo = B.tell()
        for t in uv:
            B.put("2h", *t)
        # display list
        B.align(0x20)
        dl = B.tell()
        B.b += DL_HEAD
        strips, rest = stripify([tuple(idx[i:i + 3]) for i in range(0, len(idx), 3)])
        for st in strips:
            B.put("BH", 0x99, len(st))             # GX_TRIANGLESTRIP | VAT1
            for a, b, c in st:
                B.put("3H", a, b, c)
        for i in range(0, len(rest), 21000):
            part = rest[i:i + 21000]
            B.put("BH", 0x91, 3 * len(part))       # GX_TRIANGLES | VAT1
            for tri in part:
                for a, b, c in tri:
                    B.put("3H", a, b, c)
        B.align(0x20)
        dsize = B.tell() - dl
        allp = [p for p in pos]
        c, r, lo, hi = _sphere(allp)
        if origin_spheres:
            c, r = [0.0, 0.0, 0.0], max(math.dist((0, 0, 0), q) for q in allp) * 1.01 + 1.0
        vls.append((po, len(pos), co, len(col), uo, len(uv)))
        pls.append((dl, dsize))
        info.append((c, r, lo, hi))
    # ---- vertex list descriptors (7 slots each) and entries
    B.align(4)
    slot_at = []
    for po, npos, co, ncol, uo, nuv in vls:
        o = B.tell()
        slot_at.append(o)
        for fmt, cnt, ptr in ((1, npos, po), (0, 0, 0), (1, ncol, co), (2, nuv, uo), (0, 0, 0), (0, 0, 0), (0, 0, 0)):
            so = B.put("HHI", fmt, cnt, 0)
            B.ptr_at(so + 4, ptr)
    pVL = B.tell()
    for o in slot_at:
        e = B.put("II", 1, 0)
        B.ptr_at(e + 4, o)
    # ---- primitive lists
    prim_at = []
    for dl, ds in pls:
        o = B.put("4I", PRIM_FLAGS, 0, ds, 0)
        B.ptr_at(o + 4, dl)
        prim_at.append(o)
    pPL = B.tell()
    for o in prim_at:
        e = B.put("II", 4, 0)
        B.ptr_at(e + 4, o)
    # ---- materials (one per mesh)
    desc_at = []
    for m in meshes:
        kind = m.get("kind", "opaque")
        if m.get("desc_raw"):                     # original material block kept as it is (rewritten map chunk)
            desc, texmap = bytearray(m["desc_raw"]), m["texmap_raw"]
        else:
            desc, texmap = tpl["trans" if kind == "add" else kind]
            desc = bytearray(desc)
            if kind == "add":                     # GX blend: mode 1 (blend), src 4 SRCALPHA, dst 1 ONE = additive
                struct.pack_into(">3I", desc, 0x34, 1, 4, 1)
            struct.pack_into(">I", desc, 0, struct.unpack_from(">I", desc, 0)[0] | 0x2)   # no backface culling
        B.align(4)
        o = B.tell()
        B.b += desc
        tm = bytearray(texmap)
        struct.pack_into(">I", tm, 4, m["tex"])
        B.b += tm
        desc_at.append(o)
    pMat = B.tell()
    for o in desc_at:
        e = B.put("HHI", 0x0003, 0xFFFF, 0)
        B.ptr_at(e + 4, o)
    # ---- node
    allpts = [q for _c, _r, lo, hi in info for q in (lo, hi)]
    oc, orad, olo, ohi = _sphere(allpts)
    if origin_spheres:
        orad = max(max(math.dist((0, 0, 0), q) for q in allpts), max(r for _c, r, _l, _h in info)) * 1.01 + 1.0
        oc, olo, ohi = [0.0, 0.0, 0.0], [-orad] * 3, [orad] * 3
    B.align(4)
    pNode = B.tell()
    if letters is None:
        node = bytearray(tpl["node"])
        struct.pack_into(">I4h", node, 0, struct.unpack_from(">I", node, 0)[0], 0, -1, -1, -1)
        struct.pack_into(">3f3i3f", node, 0x0C, 0, 0, 0, 0, 0, 0, 1, 1, 1)
        struct.pack_into(">12f", node, 0x30, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
        struct.pack_into(">4f", node, 0x60, *oc, orad)
        struct.pack_into(">3f", node, 0x74, *[ohi[i] - olo[i] for i in range(3)])
        B.b += node
        n_node, n_mtx, depth = 1, 1, 1
        node_of = [(0, 0)] * len(meshes)
    else:
        K = len(letters)
        cflags = struct.unpack_from(">I", tpl["node"], 0)[0] | 0x00200000   # box clip
        root = tpl.get("root") or tpl["node"]
        B.b += _node_record(root, struct.unpack_from(">I", root, 0)[0] if tpl.get("root") else 0x000001CF,
                            -1, -1, 1 if K else -1, -1, oc, orad, [(ohi[i] - olo[i]) / 2 for i in range(3)], 0)
        for k in range(K):
            pts = [q for i, m in enumerate(meshes) if m.get("node", 0) == k for q in (info[i][2], info[i][3])]
            if pts:
                c, r, lo, hi = _sphere(pts)
                r = max(math.dist(c, q) for i, m in enumerate(meshes) if m.get("node", 0) == k
                        for q in [info[i][0]]) + max(info[i][1] for i, m in enumerate(meshes) if m.get("node", 0) == k)
                r = min(r, math.dist(lo, hi) / 2) * 1.01 + 0.5
                half = [(hi[j] - lo[j]) / 2 + 0.5 for j in range(3)]
            else:
                c, r, half = [0.0, -1e4, 0.0], 0.5, [0.5] * 3
            B.b += _node_record(tpl["node"], cflags, k, 0, -1, k + 2 if k + 1 < K else -1, c, r, half,
                                int(letters[k]) & 0xFFFF)
        n_node, n_mtx, depth = K + 1, K, 2
        node_of = [(m.get("node", 0) + 1, m.get("node", 0)) for m in meshes]
    # ---- mesh sets grouped by kind
    groups = {}
    for i, m in enumerate(meshes):
        typ = m.get("mtype") or {"opaque": MESH_OPAQUE, "punch": MESH_PUNCH, "trans": MESH_TRANS, "add": MESH_TRANS}[m.get("kind", "opaque")]
        groups.setdefault(typ, []).append(i)
    sets = []
    for typ in [MESH_OPAQUE, MESH_PUNCH, MESH_TRANS] + sorted(t for t in groups if t not in (MESH_OPAQUE, MESH_PUNCH, MESH_TRANS)):
        if typ not in groups:
            continue
        mo = B.tell()
        for i in groups[typ]:
            c, r, _lo, _hi = info[i]
            B.put("4f5I", *c, r, node_of[i][0], node_of[i][1], i, i, i)
        to = B.tell()
        for i in groups[typ]:
            B.put("I", meshes[i]["tex"])
        sets.append((typ, len(groups[typ]), mo, to))
    pSub = B.tell()
    for typ, n, mo, to in sets:
        e = B.put("5I", typ, n, 0, n, 0)
        B.ptr_at(e + 8, mo)
        B.ptr_at(e + 16, to)
    # ---- object header
    objoff = B.tell()
    ntex = len({m["tex"] for m in meshes})
    o = B.put("4f15i", *oc, orad, len(meshes), 0, len(meshes), 0, len(meshes), 0, n_node, depth, 0, n_mtx, len(sets), 0, ntex, 0, 0)
    B.ptr_at(o + 0x14, pMat)
    B.ptr_at(o + 0x1C, pVL)
    B.ptr_at(o + 0x24, pPL)
    B.ptr_at(o + 0x30, pNode)
    B.ptr_at(o + 0x3C, pSub)
    struct.pack_into(">I", B.b, 8, objoff)
    B.align(0x20)
    ngob = B.b
    struct.pack_into("<I", ngob, 4, len(ngob) - 8)
    # ---- NOF0 / NEND
    ptrs = sorted(B.ptrs)
    nof = bytearray(b"NOF0" + struct.pack("<I", 0) + struct.pack(">II", len(ptrs), 0))
    for p in ptrs:
        nof += struct.pack(">I", p)
    nof += bytes(-len(nof) % 0x20)
    struct.pack_into("<I", nof, 4, len(nof) - 8)
    nend = b"NEND" + struct.pack("<I", 8) + bytes(8)
    nend += bytes(-(len(nend)) % 0x20)
    nof_abs = 0x20 + len(ngob)
    head = b"NGIF" + struct.pack("<I", 0x18) + struct.pack(">5I", 1, 0x20, nof_abs - 0x20, nof_abs, len(nof)) + bytes([1, 0, 0, 0])
    return head + bytes(ngob) + bytes(nof) + nend


def write_uv_scroll(entries, frames=300.0):
    """Material animation (NGIF/NGMA, the map chunk's third slot) that scrolls textures, as Splash
    Canyon's waterfalls do (decoded 2026-12-02 from its st02 chunks):
      chunk +8: offset of the motion header (relative to the NGMA chunk start, not in NOF0)
      header (0x20): u32 0x10040010, f32 start 0, f32 end, u32 sub count, ptr subs, f32 30 fps, 0, 0
      sub (0x28): u32 0x01000001 (texture offset), u32 0x00020002, u16 material, u16 0 = U / 1 = V,
                  f32 0, f32 end, f32 0, f32 end, u32 key count 2, u32 key size 8, ptr keys
      key: f32 frame, f32 offset (linear, looping: Splash Canyon moves 10 repeats in 300 frames)
    entries: [(material index, 0 U / 1 V, offset at the end)]"""
    D = bytearray(b"NGMA" + bytes(4) + bytes(8))
    ptrs = []
    keys = []
    for mat, comp, off in entries:
        keys.append(len(D))
        D += struct.pack(">4f", 0.0, 0.0, frames, float(off))
    subs = len(D)
    for (mat, comp, off), ko in zip(entries, keys):
        o = len(D)
        D += struct.pack(">IIHHffffIII", 0x01000001, 0x00020002, mat, comp, 0.0, frames, 0.0, frames, 2, 8, ko)
        ptrs.append(o + 0x24)
    hdr = len(D)
    D += struct.pack(">IffIIfII", 0x10040010, 0.0, frames, len(entries), subs, 30.0, 0, 0)
    ptrs.append(hdr + 0x10)
    D += bytes(-len(D) % 0x10)
    struct.pack_into(">I", D, 8, hdr)
    struct.pack_into("<I", D, 4, len(D) - 8)
    nof = bytearray(b"NOF0" + struct.pack("<I", 0) + struct.pack(">II", len(ptrs), 0))
    for q in sorted(ptrs):
        nof += struct.pack(">I", q)
    nof += bytes(-len(nof) % 0x20)
    struct.pack_into("<I", nof, 4, len(nof) - 8)
    nend = b"NEND" + struct.pack("<I", 8) + bytes(8)
    nend += bytes(-(len(nend)) % 0x20)
    nof_abs = 0x20 + len(D)
    head = b"NGIF" + struct.pack("<I", 0x18) + struct.pack(">5I", 1, 0x20, nof_abs - 0x20, nof_abs, len(nof)) + bytes([0, 0, 0, 1])
    return head + bytes(D) + bytes(nof) + nend


# ------------------------------------------------------------------ textures
def gvr(fmt, w, h, data, mips):
    flags = 0x01 if mips > 1 else 0x00
    body = struct.pack(">HBBHH", 0, flags, fmt, w, h) + data
    out = b"GCIX" + struct.pack("<I", 8) + bytes(8) + b"GVRT" + struct.pack("<I", len(body)) + body
    return out + bytes(-len(out) % 0x20)


def write_texture_archive(textures):
    """textures: [(name, gvr bytes)] -> archive (u16 count, u8 0, u8 1, offsets, flags, names, data)"""
    n = len(textures)
    head = bytearray(struct.pack(">HBB", n, 0, 1)) + bytes(4 * n) + bytes(n)
    for name, _g in textures:
        head += name.encode("ascii") + b"\0"
    head += bytes(-len(head) % 0x20)
    data = bytearray()
    for i, (_n, g) in enumerate(textures):
        struct.pack_into(">I", head, 4 + 4 * i, len(head) + len(data))
        data += g
    return bytes(head + data)


def read_model(blob):
    """Minimal reader for checks: -> (meshes count, triangles, vertices)"""
    D = blob[0x20:]
    objoff = struct.unpack_from(">I", D, 8)[0]
    h = struct.unpack_from(">4f15i", D, objoff)
    tris = 0
    for i in range(h[8]):
        _t, p = struct.unpack_from(">II", D, h[9] + 8 * i)
        fl, dl, ds, _z = struct.unpack_from(">4I", D, p)
        o = dl + len(DL_HEAD)
        while o < dl + ds and D[o] in (0x91, 0x99):
            n = struct.unpack_from(">H", D, o + 1)[0]
            tris += n // 3 if D[o] == 0x91 else n - 2
            o += 3 + 6 * n
    return h[4], tris
