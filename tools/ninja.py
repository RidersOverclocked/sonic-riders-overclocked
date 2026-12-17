"""SEGA Ninja models of Sonic Adventure 2 Battle / Sonic Adventure DX (GameCube, big endian).

Works on a relocated memory image (tools/rel.py Rel object or anything with .read(addr, n)).
- NJS_OBJECT (0x34): u32 flags, attach*, f32 pos[3], s32 rot[3] (BAMS), f32 scale[3], child*, sibling*
- SA2B GC attach: vertex attribute list*, 0, opaque mesh list*, translucent mesh list*,
  u16 opaque count, u16 translucent count, bounds (f32 x4)
  vertex attribute entry (16): u8 attr (1 pos, 2 nrm, 3 col, 5 uv, 0xFF end), u8 stride, u16 count,
  u32 format flags, u32 data*, u32 data size
  mesh (16): parameter list*, u32 param count, primitive data*, u32 primitive size
  parameter (8): u8 type, 3 pad, u32 value; 1 = index attribute flags, 8 = texture (low u16 = id)
  primitives: GX display list (0x90 triangles, 0x98 strip, 0xA0 fan, u16 count, indices)
- SA2 LandTable: s16 COL count, s16 visible (GC) count, ..., f32 far clip @0x0C, COL* @0x10,
  anim* @0x14, char* texture file @0x18, texlist* @0x1C. COL (0x20): f32 centre[3], f32 radius,
  NJS_OBJECT* @0x10, ..., u32 flags @0x1C (0x80000000 visible)
"""
import math
import struct


def _rot(rx, ry, rz, zyx=False):
    f = lambda a: a * math.pi * 2 / 65536
    cx, sx, cy, sy, cz, sz = math.cos(f(rx)), math.sin(f(rx)), math.cos(f(ry)), math.sin(f(ry)), math.cos(f(rz)), math.sin(f(rz))
    # Ninja njRotateXYZ: M = Rx*Ry*Rz (column vectors) -> the vertex is rotated about Z, then Y, then X
    # (row vectors: v * Rz * Ry * Rx); flag 0x20 (ROTATE_ZYX) reverses it
    rz_ = [[cz, sz, 0], [-sz, cz, 0], [0, 0, 1]]
    rx_ = [[1, 0, 0], [0, cx, sx], [0, -sx, cx]]
    ry_ = [[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]]
    mul = lambda a, b: [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return mul(mul(rx_, ry_), rz_) if zyx else mul(mul(rz_, ry_), rx_)


def _xf(m, p):
    r, t = m
    return tuple(p[0] * r[0][j] + p[1] * r[1][j] + p[2] * r[2][j] + t[j] for j in range(3))


def _cat(a, b):
    """world = local a then parent b"""
    ra, ta = a
    rb, tb = b
    r = [[sum(ra[i][k] * rb[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    t = [sum(ta[k] * rb[k][j] for k in range(3)) + tb[j] for j in range(3)]
    return (r, t)


def walk_objects(mem, addr, parent=None, out=None, depth=0, seen=None):
    """-> [(attach*, world matrix)] for an NJS_OBJECT tree"""
    if out is None:
        out = []
    if seen is None:
        seen = set()
    while addr and depth < 256 and addr not in seen and len(seen) < 4096:
        seen.add(addr)
        o = mem.read(addr, 0x34)
        flags, att = struct.unpack_from(">II", o, 0)
        pos = struct.unpack_from(">3f", o, 8)
        rot = struct.unpack_from(">3i", o, 20)
        scl = struct.unpack_from(">3f", o, 32)
        child, sib = struct.unpack_from(">II", o, 44)
        r = _rot(*rot, zyx=bool(flags & 0x20)) if not flags & 2 else [[1, 0, 0], [0, 1, 0], [0, 0, 1]]
        if not flags & 4:
            r = [[r[i][j] * scl[i] for j in range(3)] for i in range(3)]
        local = (r, list(pos) if not flags & 1 else [0, 0, 0])
        world = _cat(local, parent) if parent else local
        if att and not flags & 8:                    # 8 = hidden
            out.append((att, world))
        if child and not flags & 0x10:               # 0x10 = no children
            walk_objects(mem, child, world, out, depth + 1, seen)
        addr = sib
        depth += 1
    return out


def read_gc_attach(mem, att):
    """SA2B GC attach -> [{'texture': id or None, 'tris': [((pos, uv, rgba) x3)]}]"""
    va, _z, op, tr, nop, ntr = struct.unpack_from(">IIIIHH", mem.read(att, 0x14), 0)
    if nop > 4096 or ntr > 4096:
        raise ValueError("not a GC attach")
    arrays, order = {}, []
    q = va
    for _ in range(16):
        e = mem.read(q, 16)
        attr, stride, cnt = e[0], e[1], struct.unpack_from(">H", e, 2)[0]
        fmt, data, size = struct.unpack_from(">III", e, 4)
        if attr == 0xFF:
            break
        raw = mem.read(data, size)
        if attr == 1:
            arrays[1] = [struct.unpack_from(">3f", raw, 12 * i) for i in range(size // 12)]
        elif attr == 2:
            arrays[2] = None
        elif attr == 3:
            arrays[3] = [tuple(raw[4 * i:4 * i + 4]) for i in range(size // 4)]
        elif attr == 5:
            if stride == 8:
                arrays[5] = [struct.unpack_from(">2f", raw, 8 * i) for i in range(size // 8)]
            else:
                arrays[5] = [tuple(v / 256 for v in struct.unpack_from(">2h", raw, 4 * i)) for i in range(size // 4)]
        order.append(attr)
        q += 16
    order.sort()
    out = []
    state = {"flags": 0, "tex": None}
    for lst, cnt in ((op, nop), (tr, ntr)):
        for k in range(cnt):
            pp, pc, prim, psize = struct.unpack_from(">IIII", mem.read(lst + 16 * k, 16), 0)
            if pc > 64 or psize > 0x100000:
                raise ValueError("bad GC mesh")
            for i in range(pc):
                pr = mem.read(pp + 8 * i, 8)
                typ, val = pr[0], struct.unpack_from(">I", pr, 4)[0]
                if typ == 1:
                    state["flags"] = val
                elif typ == 8:
                    state["tex"] = val & 0xFFFF
            # index layout: one nibble per vertex attribute in attribute order
            # (bit 3 = index present, bit 2 = 16-bit index)
            fl = state["flags"]
            layout = []
            for n, attr in enumerate(order):
                nib = fl >> (4 * n) & 0xF
                if nib & 8:
                    layout.append((attr, 2 if nib & 4 else 1))
            d = mem.read(prim, psize)
            tris = []
            p = 0
            while p + 3 <= len(d):
                op_ = d[p]
                if op_ & 0xF8 not in (0x90, 0x98, 0xA0):
                    break
                n = struct.unpack_from(">H", d, p + 1)[0]
                p += 3
                verts = []
                for _ in range(n):
                    v = {}
                    for attr, nb in layout:
                        v[attr] = d[p] if nb == 1 else struct.unpack_from(">H", d, p)[0]
                        p += nb
                    verts.append(v)

                def V(v):
                    pos = arrays[1][v[1]]
                    uv = arrays[5][v[5]] if 5 in v and arrays.get(5) else (0.0, 0.0)
                    col = arrays[3][v[3]] if 3 in v and arrays.get(3) else (255, 255, 255, 255)
                    return (pos, uv, col)
                kind = op_ & 0xF8
                if kind == 0x90:
                    for i in range(0, n - 2, 3):
                        tris.append((V(verts[i]), V(verts[i + 1]), V(verts[i + 2])))
                elif kind == 0x98:
                    for i in range(n - 2):
                        a, b, c = verts[i], verts[i + 1], verts[i + 2]
                        tris.append((V(a), V(b), V(c)) if i % 2 == 0 else (V(b), V(a), V(c)))
                else:
                    for i in range(1, n - 1):
                        tris.append((V(verts[0]), V(verts[i]), V(verts[i + 1])))
            out.append({"texture": state["tex"], "tris": tris, "translucent": lst == tr})
    return out


# ----------------------------------------------------------------------------- chunk models
def read_chunk_attach(mem, att, verts=None, mtx=None):
    """Ninja chunk attach (NJCM): vertex chunk list*, poly chunk list*, bounds.
    -> [{'texture': id, 'tris': [((pos, uv, rgba) x3)], 'world': bool}] (big endian).
    With mtx the vertex cache holds world positions (weighted/skinned models share the cache
    across objects: weight status 0 = set, 1/2 = add)."""
    vp, pp = struct.unpack_from(">II", mem.read(att, 8))
    if verts is None:                                   # vertex cache is shared across a model's objects
        verts = {}
    q = vp
    for _ in range(64):
        if not vp:
            break
        h = mem.read(q, 8)
        if len(h) < 8:
            break
        w0, w1 = struct.unpack_from(">II", h)      # GC stores the little-endian u32 words big endian
        typ = w0 & 0xFF
        if typ == 255:
            break
        wstat = (w0 >> 8) & 3
        size, ioff, cnt = w0 >> 16, w1 & 0xFFFF, w1 >> 16
        body = mem.read(q + 8, size * 4 - 4)
        stride = (size * 4 - 4) // cnt if cnt else 0
        nflag = {0x25: 12, 0x2C: 24}.get(typ)         # offset of the ninja (weight) flags
        for i in range(cnt):
            if stride < 12 or stride * i + 12 > len(body):
                break
            p = struct.unpack_from(">3f", body, stride * i)
            if mtx is not None:
                p = _xf(mtx, p)
            if nflag is not None and stride * i + nflag + 4 <= len(body):
                f = struct.unpack_from(">I", body, stride * i + nflag)[0]
                idx, w = ioff + (f & 0xFFFF), ((f >> 16) & 0xFF) / 255.0
                if wstat == 0 or idx not in verts:
                    verts[idx] = tuple(c * w for c in p)
                else:
                    o = verts[idx]
                    verts[idx] = tuple(o[k] + p[k] * w for k in range(3))
            else:
                verts[ioff + i] = p
        q += 4 + size * 4
    out = []
    st = {"tex": None}
    pc = verts.setdefault("__polycache", {})

    def run(q, depth=0):
        for _ in range(4096):
            h = mem.read(q, 4)
            if len(h) < 2:
                break
            typ = struct.unpack_from(">H", h)[0] & 0xFF       # u16 chunk header: type in the low byte
            if typ == 255:
                break
            if typ == 0:
                q += 2
                continue
            if typ < 8:                                          # bits
                fl = struct.unpack_from(">H", h)[0] >> 8
                if typ == 4:                                     # cache polygon list: rest of the list is drawn later
                    pc[fl] = q + 2
                    return
                if typ == 5 and fl in pc and depth < 4:          # draw cached polygon list (with the current vertex cache)
                    run(pc[fl], depth + 1)
                q += 2
                continue
            if typ < 16:                                         # tiny: texture id
                st["tex"] = struct.unpack_from(">H", h, 2)[0] & 0x1FFF
                q += 4
                continue
            size = struct.unpack_from(">H", h, 2)[0]
            if typ < 56:                                         # material
                q += 4 + size * 2
                continue
            if typ < 64:                                         # volume
                q += 4 + size * 2
                continue
            if typ <= 75:                                        # strips
                body = mem.read(q + 4, size * 2)
                hdr = struct.unpack_from(">H", body, 0)[0]
                nstrip, uflags = hdr & 0x3FFF, hdr >> 14
                uv = typ in (65, 66, 68, 69, 71, 72, 74, 75)
                uvdiv = 1023.0 if typ in (66, 69, 72, 75) else 255.0
                nrm = typ in (67, 68, 69)
                col = typ in (70, 71, 72)
                uv2 = typ in (74, 75)
                p = 2
                tris = []
                for _s in range(nstrip):
                    n = struct.unpack_from(">h", body, p)[0]
                    p += 2
                    rev = n < 0
                    n = abs(n)
                    sv = []
                    for k in range(n):
                        idx = struct.unpack_from(">H", body, p)[0]
                        p += 2
                        t = (0.0, 0.0)
                        if uv:
                            u, v = struct.unpack_from(">hh", body, p)
                            t = (u / uvdiv, v / uvdiv)
                            p += 4
                        if uv2:
                            p += 4
                        if nrm:
                            p += 6
                        if col:
                            p += 4
                        if k >= 2 and uflags:
                            p += 2 * uflags
                        sv.append((idx, t))
                    for k in range(n - 2):
                        a, b, c = sv[k], sv[k + 1], sv[k + 2]
                        if (k % 2 == 1) != rev:
                            a, b = b, a
                        if a[0] in verts and b[0] in verts and c[0] in verts:
                            tris.append(tuple((verts[x[0]], x[1], (255, 255, 255, 255)) for x in (a, b, c)))
                out.append({"texture": st["tex"], "tris": tris, "world": mtx is not None})
                q += 4 + size * 2
                continue
            break

    if pp:
        run(pp)
    return out


def read_attach(mem, att, cache=None, mtx=None):
    """GC attach or chunk attach. GC: second word 0 and the first vertex attribute entry is a
    position list (attr 1, stride 12). A chunk attach without polygons (bone carrying only
    weighted vertices) also has a zero second word, so the first word decides."""
    return read_gc_attach(mem, att) if is_gc_attach(mem, att) else read_chunk_attach(mem, att, cache, mtx)


def is_gc_attach(mem, att):
    try:
        va, second = struct.unpack_from(">II", mem.read(att, 8))
        if second:
            return False
        e = mem.read(va, 4)
        return len(e) == 4 and e[0] == 1 and e[1] == 12 and not 0x20 <= e[3] <= 0x32
    except Exception:
        return False


def read_basic_attach(mem, att):
    """Ninja basic model (SADX GameCube, non-DX layout): points*, normals*, s32 nvert, meshsets*,
    materials*, u16 nmesh, u16 nmat. Meshset (0x18): u16 mat|type<<14, s16 npoly, polys*, attr,
    normals*, vcolor*, uv* (per index in poly order, s16 U,V / 255). Material (0x14): texture id @0x0C.
    -> [{'texture': id, 'tris': [...]}]"""
    pts, _n, nv, ms, mats, nms, nmat = struct.unpack_from(">IIiIIHH", mem.read(att, 0x18))
    if not (0 < nv < 200000) or nms > 4096:
        return []
    raw = mem.read(pts, 12 * nv)
    P = [struct.unpack_from(">3f", raw, 12 * i) for i in range(len(raw) // 12)]
    out = []
    for k in range(nms):
        m = mem.read(ms + 0x18 * k, 0x18)
        v, npoly, polys, _a, _pn, vc, uv = struct.unpack_from(">HhIIIII", m)
        mat, typ = v & 0x3FFF, v >> 14
        tex = None
        if mats and mat < max(nmat, 1):
            tex = struct.unpack_from(">i", mem.read(mats + 0x14 * mat + 0x0C, 4))[0] & 0xFFFF
        # polygon index lists
        lists, q = [], polys
        for _ in range(max(npoly, 0)):
            if typ == 0:
                lists.append((False, list(struct.unpack_from(">3H", mem.read(q, 6)))))
                q += 6
            elif typ == 1:
                lists.append((False, list(struct.unpack_from(">4H", mem.read(q, 8)))))
                q += 8
            else:
                n = struct.unpack_from(">H", mem.read(q, 2))[0]
                rev, n = bool(n & 0x8000), n & 0x7FFF
                lists.append((rev, list(struct.unpack_from(">%dH" % n, mem.read(q + 2, 2 * n)))))
                q += 2 + 2 * n
        total = sum(len(l) for _, l in lists)
        UV = [tuple(x / 255 for x in struct.unpack_from(">2h", mem.read(uv + 4 * i, 4))) for i in range(total)] if uv else None
        VC = [tuple(mem.read(vc + 4 * i, 4)) for i in range(total)] if vc else None
        tris, c = [], 0

        def V(i, j):
            return (P[i] if i < len(P) else (0.0, 0.0, 0.0), UV[j] if UV else (0.0, 0.0),
                    VC[j] if VC else (255, 255, 255, 255))
        for rev, l in lists:
            idx = [(l[i], c + i) for i in range(len(l))]
            c += len(l)
            if typ == 0:
                tris.append(tuple(V(*x) for x in idx))
            elif typ == 1:                                   # quad = 0,1,2 + 1,3,2
                a, b, cc, d = idx
                tris.append((V(*a), V(*b), V(*cc)))
                tris.append((V(*b), V(*d), V(*cc)))
            elif typ == 2:                                   # n-gon as fan
                for i in range(1, len(idx) - 1):
                    tris.append((V(*idx[0]), V(*idx[i]), V(*idx[i + 1])))
            else:
                for i in range(len(idx) - 2):
                    a, b, cc = idx[i], idx[i + 1], idx[i + 2]
                    if a[0] == b[0] or b[0] == cc[0] or a[0] == cc[0]:
                        continue
                    if (i % 2 == 1) != rev:
                        a, b = b, a
                    tris.append((V(*a), V(*b), V(*cc)))
        out.append({"texture": tex, "tris": tris})
    return out


def model_tris(mem, obj, basic=False):
    """All triangles of an NJS_OBJECT tree in model space -> [(texture id, tri)].
    Chunk models may draw a cached polygon list before the object that caches it (the game uses
    the list from the previous frame), so chunk models are walked twice and the second pass is kept."""
    objs = walk_objects(mem, obj)
    polycache = {}
    for rnd in (1,):                                   # one pass: draws before their cache are skipped
        out = []
        cache = {"__polycache": polycache}
        for att, m in objs:
            try:
                meshes = read_basic_attach(mem, att) if basic else read_attach(mem, att, cache, m)
            except Exception:
                continue
            for mesh in meshes:
                for tri in mesh["tris"]:
                    if mesh.get("world"):
                        out.append((mesh["texture"], tri))
                    else:
                        out.append((mesh["texture"], tuple((_xf(m, p), uv, c) for p, uv, c in tri)))
    return out
