"""Remove triangles from an ORIGINAL SEGA NN GameCube model (.gno / NGIF) ("Weg 2", step 5, 2026-12-12).

Counterpart of gno_append: the NGOB data stays where it is; a primitive list that loses triangles gets a NEW
display list behind the original data (the kept triangles as a triangle list 0x90 with the very same vertex
bytes - indices, colours, UVs untouched), and its primitive record points there. Commands that are not
primitives (CP / XF loads, the list's head) are copied as they are. Untouched lists keep their bytes. Only the
pointer / size field of the changed primitive records, the NGOB size, the NOF0 table position and the NGIF
header change; the NOF0 entries stay the same (the pointer fields were in the table already).

dreiecke(blob) -> [{"pl": primitive list index, "vl": vertex list index, "mat": material, "mtype": set type,
                    "tris": [((x,y,z), (u,v), (r,g,b,a)) x3]}]   (triangles in display-list order)
entfernen(blob, weg) -> new blob;  weg = {pl: set of triangle numbers (order of dreiecke)}
"""
import struct

import gno_read

POS_FRAC = gno_read.POS_FRAC


def _chunks(b):
    return gno_read._chunks(b)


def _header(b):
    ch = {tag: (o, size) for tag, o, size in _chunks(b)}
    D = b[0x20:]
    objoff = struct.unpack_from(">I", b, ch[b"NGOB"][0] + 8)[0]
    h = struct.unpack_from(">4f15i", D, objoff)
    return ch, D, h


def _arrays(D, pVL, nVL):
    vls = []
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
                elif fmt in POS_FRAC:
                    f = 1.0 / (1 << POS_FRAC[fmt])
                    arr["pos"] = [tuple(v * f for v in struct.unpack_from(">3h", D, ptr + 6 * k)) for k in range(cnt)]
            elif s == 2:
                arr["col"] = [tuple(D[ptr + 4 * k:ptr + 4 * k + 4]) for k in range(cnt)]
            elif s == 3:
                if fmt == 1:
                    arr["uv"] = [struct.unpack_from(">2f", D, ptr + 8 * k) for k in range(cnt)]
                else:
                    arr["uv"] = [tuple(v / 256 for v in struct.unpack_from(">2h", D, ptr + 4 * k)) for k in range(cnt)]
        vls.append(arr)
    return vls


def _parse(D, dl, size):
    """-> list of items: ("raw", bytes) or ("prim", op, [(raw vertex bytes, decoded dict)])"""
    vcd_lo = vcd_hi = 0
    q, end, items = dl, dl + size, []
    while q < end:
        op = D[q]
        if op == 0x08:
            reg = D[q + 1]
            val = struct.unpack_from(">I", D, q + 2)[0]
            if reg == 0x50:
                vcd_lo = val
            elif reg == 0x60:
                vcd_hi = val
            items.append(("raw", bytes(D[q:q + 6])))
            q += 6
        elif op == 0x10:
            n = struct.unpack_from(">H", D, q + 1)[0] + 1
            items.append(("raw", bytes(D[q:q + 5 + 4 * n])))
            q += 5 + 4 * n
        elif op == 0x00:
            items.append(("raw", b"\0"))
            q += 1
        elif op & 0xF8 in (0x90, 0x98, 0xA0):
            n = struct.unpack_from(">H", D, q + 1)[0]
            layout = []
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
            q0 = q
            q += 3
            verts = []
            for _ in range(n):
                vv, s0 = {}, q
                for kind, nb in layout:
                    vv[kind] = D[q] if nb == 1 else struct.unpack_from(">H", D, q)[0]
                    q += nb
                verts.append((bytes(D[s0:q]), vv))
            items.append(("prim", op, verts, bytes(D[q0:q])))
        else:                                            # unknown command: keep the rest as it is
            items.append(("raw", bytes(D[q:end])))
            break
    return items


def _prim_tris(op, verts):
    """triangle vertex index triples (into verts) in the order gno_read uses"""
    t = op & 0xF8
    out = []
    if t == 0x98:
        for i in range(len(verts) - 2):
            out.append((i, i + 1, i + 2) if i % 2 == 0 else (i + 1, i, i + 2))
    elif t == 0x90:
        for i in range(0, len(verts) - 2, 3):
            out.append((i, i + 1, i + 2))
    elif t == 0xA0:
        for i in range(1, len(verts) - 1):
            out.append((0, i, i + 1))
    return out


def _listen(b):
    """primitive lists with their vertex list / material / set type: {pl: (vl, mat, mtype)}"""
    _ch, D, h = _header(b)
    nSub, pSub = h[14], h[15]
    out = {}
    for s in range(nSub):
        typ, cnt, pm = struct.unpack_from(">III", D, pSub + 20 * s)
        for k in range(cnt):
            _c = struct.unpack_from(">4f", D, pm + 0x24 * k)
            node, mtx, mat, vl, pl = struct.unpack_from(">5I", D, pm + 0x24 * k + 16)
            if pl in out and out[pl][0] != vl:
                out[pl] = None                           # shared with another vertex list: not cut
            elif pl not in out:
                out[pl] = (vl, mat, typ)
    return {k: v for k, v in out.items() if v is not None}


def dreiecke(b):
    _ch, D, h = _header(b)
    nVL, pVL, nPL, pPL = h[6], h[7], h[8], h[9]
    vls = _arrays(D, pVL, nVL)
    out = []
    for pl, (vl, mat, typ) in sorted(_listen(b).items()):
        if vl >= len(vls) or vls[vl].get("pos") is None or pl >= nPL:
            continue
        arr = vls[vl]
        _t, pp = struct.unpack_from(">II", D, pPL + 8 * pl)
        _fl, dl, dsize, _z = struct.unpack_from(">4I", D, pp)
        try:
            items = _parse(D, dl, dsize)
        except Exception:
            continue

        def vtx(v):
            uv = arr["uv"][v["uv"]] if "uv" in v and "uv" in arr else (0.0, 0.0)
            col = arr["col"][v["col"]] if "col" in v and "col" in arr else (255, 255, 255, 255)
            return (arr["pos"][v["pos"]], uv, col)
        tris = []
        for it in items:
            if it[0] == "prim":
                verts = it[2]
                tris += [tuple(vtx(verts[i][1]) for i in tri) for tri in _prim_tris(it[1], verts)]
        out.append({"pl": pl, "vl": vl, "mat": mat, "mtype": typ, "tris": tris})
    return out


def entfernen(b, weg):
    """weg = {pl: set(triangle numbers)} -> new blob (b itself when nothing goes)"""
    weg = {pl: s for pl, s in weg.items() if s}
    if not weg:
        return b
    ch, D0, h = _header(b)
    ngob_o, ngob_size = ch[b"NGOB"]
    nof_o, nof_size = ch[b"NOF0"]
    assert nof_o == ngob_o + 8 + ngob_size, "NOF0 expected right behind NGOB"
    D = bytearray(b[0x20:ngob_o + 8 + ngob_size])
    nPL, pPL = h[8], h[9]
    for pl in sorted(weg):
        if pl >= nPL:
            continue
        _t, pp = struct.unpack_from(">II", D, pPL + 8 * pl)
        _fl, dl, dsize, _z = struct.unpack_from(">4I", D, pp)
        items = _parse(D, dl, dsize)
        n = 0
        neu = bytearray()
        for it in items:
            if it[0] == "raw":
                neu += it[1]
                continue
            _k, op, verts, roh = it
            tris = _prim_tris(op, verts)
            keep = [tri for j, tri in enumerate(tris) if n + j not in weg[pl]]
            n += len(tris)
            if len(keep) == len(tris):
                neu += roh
                continue
            for i in range(0, len(keep), 21000):
                part = keep[i:i + 21000]
                neu += struct.pack(">BH", 0x90 | (op & 7), 3 * len(part))
                for tri in part:
                    for k in tri:
                        neu += verts[k][0]
        neu += bytes(-len(neu) % 0x20)
        D += bytes(-len(D) % 0x20)
        at = len(D)
        D += neu
        struct.pack_into(">I", D, pp + 4, at)
        struct.pack_into(">I", D, pp + 8, len(neu))
    D += bytes(-len(D) % 0x20)
    struct.pack_into("<I", D, ngob_o - 0x20 + 4, len(D) - (ngob_o - 0x20) - 8)   # NGOB size
    nof = b[nof_o:nof_o + 8 + nof_size]
    rest = b[nof_o + 8 + nof_size:]
    head = bytearray(b[:0x20])
    nof_abs = 0x20 + len(D)
    n_data = struct.unpack_from(">I", b, 8)[0]
    struct.pack_into(">5I", head, 8, n_data, 0x20, nof_abs - 0x20, nof_abs, len(nof))
    return bytes(head) + bytes(D) + bytes(nof) + bytes(rest)
