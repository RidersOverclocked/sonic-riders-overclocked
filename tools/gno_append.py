"""Append meshes to an ORIGINAL SEGA NN GameCube model (.gno / NGIF) without touching what is
there (user 2026-12-02: "alles übernehmen und nur die Änderungen neu reinschreiben").

The NGOB data stays byte-identical; behind it come the new vertex data, display lists, vertex /
primitive list descriptors, material blocks and copies of the four pointer arrays (vertex lists,
primitive lists, materials, mesh sets) extended by the new entries. Only the object header counts /
pointers, the NGOB size, the NOF0 pointer table and the NGIF header change. Old material, node and
list indices keep their numbers, so motion (NGMO) and material animations (NGMA) stay valid.

append_meshes(blob, meshes) -> new blob
meshes: [{"tris": [((x, y, z), (r, g, b, a), (u, v)) x3, ...], "tex": texture index (stage archive),
          "desc": material block 0x5C bytes, "texmap": 0x14 bytes, "mtype": 0x101 / 0x102 / 0x104}]
Vertices are in model space, like the chunk's own (node / matrix fields copied from its first mesh).
"""
import math
import struct

import gno


def _chunks(b):
    o = 0
    while o + 8 <= len(b):
        tag = b[o:o + 4]
        size = struct.unpack_from("<I", b, o + 4)[0]
        yield tag, o, size
        if tag == b"NEND":
            break
        o += 8 + size


def append_meshes(blob, meshes, tex_names=None):
    """tex_names: the stage texture archive's names after any appended textures - a model with a
    named texture list (NGTL, stages 4-7, 12-15, 17-19) gets the missing entries appended to it"""
    if not meshes:
        return blob
    ch = {tag: (o, size) for tag, o, size in _chunks(blob)}
    ngob_o, ngob_size = ch[b"NGOB"]
    nof_o, nof_size = ch[b"NOF0"]
    assert nof_o == ngob_o + 8 + ngob_size, "NOF0 expected right behind NGOB"
    D = bytearray(blob[0x20:ngob_o + 8 + ngob_size])             # pointers are relative to 0x20
    nptr = struct.unpack_from(">I", blob, nof_o + 8)[0]
    ptrs = list(struct.unpack_from(">%dI" % nptr, blob, nof_o + 16))
    pset = set(ptrs)
    objoff = struct.unpack_from(">I", blob, ngob_o + 8)[0]
    h = list(struct.unpack_from(">4f13i", D, objoff))            # object header: 4f 13i (ends at the NGOB end)
    nMat, pMat, nVL, pVL, nPL, pPL = h[4:10]
    nSub, pSub = h[14], h[15]
    # node / matrix fields of the chunk's first mesh (same space as the original vertices)
    typ0, cnt0, pm0 = struct.unpack_from(">III", D, pSub)
    node0, mtx0 = struct.unpack_from(">II", D, pm0 + 0x10)

    B = gno.Buf()
    B.b = D                                                     # append behind the original data

    def ptr(at, target):
        struct.pack_into(">I", B.b, at, target)
        B.ptrs.append(at)

    B.align(0x20)
    vl_new, pl_new, info = [], [], []
    for m in meshes:
        pos, col, uv, idx = {}, {}, {}, []
        for tri in m["tris"]:
            # UVs are s16 / 256 (max 127.99): long rails (u = 0.101 * length) overflowed and the end
            # turned into one stretched texel row ("gegen Ende nur Orange", 2026-12-02) -> shift every
            # triangle by whole texture repeats (the textures wrap, nothing visible changes)
            du = math.floor(min(t[0] for _p, _c, t in tri))
            dv = math.floor(min(t[1] for _p, _c, t in tri))
            tri = [(p, c, (t[0] - du, t[1] - dv)) for p, c, t in tri]
            for p, c, t in tri:
                kp = tuple(round(float(x), 4) for x in p)
                kt = (max(-32768, min(32767, int(round(t[0] * 256)))), max(-32768, min(32767, int(round(t[1] * 256)))))
                idx.append((pos.setdefault(kp, len(pos)), col.setdefault(tuple(c), len(col)), uv.setdefault(kt, len(uv))))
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
        B.align(0x20)
        dl = B.tell()
        B.b += gno.DL_HEAD
        strips, rest = gno.stripify([tuple(idx[i:i + 3]) for i in range(0, len(idx), 3)])
        for st in strips:
            B.put("BH", 0x99, len(st))
            for a, b_, c in st:
                B.put("3H", a, b_, c)
        for i in range(0, len(rest), 21000):
            part = rest[i:i + 21000]
            B.put("BH", 0x91, 3 * len(part))
            for tri in part:
                for a, b_, c in tri:
                    B.put("3H", a, b_, c)
        B.align(0x20)
        ds = B.tell() - dl
        c, r, lo, hi = gno._sphere(list(pos))
        vl_new.append((po, len(pos), co, len(col), uo, len(uv)))
        pl_new.append((dl, ds))
        info.append((c, r, lo, hi))
    # vertex list descriptors + primitive records
    B.align(4)
    slot_at = []
    for po, npos, co, ncol, uo, nuv in vl_new:
        o = B.tell()
        slot_at.append(o)
        for fmt, cnt, p_ in ((1, npos, po), (0, 0, 0), (1, ncol, co), (2, nuv, uo), (0, 0, 0), (0, 0, 0), (0, 0, 0)):
            so = B.put("HHI", fmt, cnt, 0)
            if p_:
                ptr(so + 4, p_)
    prim_at = []
    for dl, ds in pl_new:
        o = B.put("4I", gno.PRIM_FLAGS, 0, ds, 0)
        ptr(o + 4, dl)
        prim_at.append(o)
    # material blocks
    desc_at = []
    for m in meshes:
        B.align(4)
        o = B.tell()
        B.b += m["desc"]
        tm = bytearray(m["texmap"])
        struct.pack_into(">I", tm, 4, m["tex"])
        B.b += tm
        desc_at.append(o)

    def copy_array(p_old, n_old, stride, ptr_offs, extra):
        """old array entries (stride bytes; pointer fields = those in the NOF0 table) + new entries"""
        B.align(4)
        o = B.tell()
        for i in range(n_old):
            src = p_old + stride * i
            e = bytes(D[src:src + stride])
            at = B.tell()
            B.b += e
            for k in range(0, stride, 4):
                if src + k in pset:
                    B.ptrs.append(at + k)
        for fields in extra:
            at = B.tell()
            B.b += fields[0]
            for po_, target in fields[1]:
                ptr(at + po_, target)
        return o
    new_pVL = copy_array(pVL, nVL, 8, (4,), [(struct.pack(">II", 1, 0), [(4, o)]) for o in slot_at])
    new_pPL = copy_array(pPL, nPL, 8, (4,), [(struct.pack(">II", 4, 0), [(4, o)]) for o in prim_at])
    new_pMat = copy_array(pMat, nMat, 8, (4,), [(struct.pack(">HHI", 0x0003, 0xFFFF, 0), [(4, o)]) for o in desc_at])
    # mesh entries of the new set(s): one set per mesh type
    sets = []
    by_type = {}
    for i, m in enumerate(meshes):
        by_type.setdefault(m["mtype"], []).append(i)
    for typ, ids in by_type.items():
        B.align(4)
        mo = B.tell()
        for i in ids:
            c, r, _lo, _hi = info[i]
            B.put("4f5I", *c, r, node0, mtx0, nMat + i, nVL + i, nPL + i)
        to = B.tell()
        for i in ids:
            B.put("I", meshes[i]["tex"])
        sets.append((typ, len(ids), mo, to))
    # named texture list (NGTL): entries for the appended archive textures (same order as the archive)
    if b"NGTL" in ch and tex_names:
        tl_o = ch[b"NGTL"][0]
        cnt_off = struct.unpack_from(">I", blob, tl_o + 8)[0]
        n_tl, p_tl = struct.unpack_from(">II", D, cnt_off)
        if len(tex_names) > n_tl:
            name_at = []
            for nm in tex_names[n_tl:]:
                name_at.append(B.tell())
                B.b += nm.encode("ascii") + b".gvr\0"
            tmpl = bytes(D[p_tl + 0x14 * (n_tl - 1):p_tl + 0x14 * n_tl])
            new_tl = copy_array(p_tl, n_tl, 0x14, (), [(tmpl[:4] + bytes(4) + tmpl[8:], [(4, a)]) for a in name_at])
            struct.pack_into(">II", D, cnt_off, len(tex_names), new_tl)
    new_pSub = copy_array(pSub, nSub, 20, (8, 16), [(struct.pack(">5I", typ, n, 0, n, 0), [(8, mo), (16, to)]) for typ, n, mo, to in sets])
    # object header: counts / pointers; bounding sphere grown to include the new meshes
    oc, orad = list(h[0:3]), h[3]
    for c, r, _lo, _hi in info:
        d = math.dist(oc, c) + r
        if d > orad:
            orad = d * 1.001
    struct.pack_into(">4f", B.b, objoff, *oc, orad)
    for k, v in ((4, nMat + len(meshes)), (5, new_pMat), (6, nVL + len(meshes)), (7, new_pVL), (8, nPL + len(meshes)),
                 (9, new_pPL), (14, nSub + len(sets)), (15, new_pSub)):
        struct.pack_into(">i", B.b, objoff + 16 + 4 * (k - 4), v)
    B.align(0x20)
    struct.pack_into("<I", B.b, ngob_o - 0x20 + 4, len(B.b) - (ngob_o - 0x20) - 8)   # NGOB size
    # NOF0: original pointers + new ones (pointer fields inside the copied arrays included)
    allp = sorted(set(ptrs) | set(B.ptrs))
    nof = bytearray(b"NOF0" + struct.pack("<I", 0) + struct.pack(">II", len(allp), 0))
    for q in allp:
        nof += struct.pack(">I", q)
    nof += bytes(-len(nof) % 0x20)
    struct.pack_into("<I", nof, 4, len(nof) - 8)
    rest = blob[nof_o + 8 + nof_size:]                           # NEND (and anything after it)
    head = bytearray(blob[:0x20])
    nof_abs = 0x20 + len(B.b)
    # +8 = number of data chunks: keep it (2 with a texture list NGTL in front of NGOB - writing 1 there
    # made the game's model loader return no object: crash in GetSet_GnoTex2, test 2026-12-02)
    n_data = struct.unpack_from(">I", blob, 8)[0]
    struct.pack_into(">5I", head, 8, n_data, 0x20, nof_abs - 0x20, nof_abs, len(nof))
    return bytes(head) + bytes(B.b) + bytes(nof) + bytes(rest)
