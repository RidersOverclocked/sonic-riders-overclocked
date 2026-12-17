"""Sonic Riders collision files (stage archive groups 0x71 / 0x72).

File:  u16 0x0101, u16 1, u16 mesh count, u16 0, then mesh records (0x30 bytes):
  +0x00 bounding sphere centre xyz, +0x0C radius SQUARED (f32)
  +0x10 offset of strip table, +0x14 u32 surface attribute, +0x18 u32 0
  +0x1C offset of vertices (f32 xyz, strips stored sequentially)
  +0x20 offset of normals (one f32 xyz per triangle)
  +0x24 u8 strip count, +0x25 u8 kind, +0x26..0x2F 0
Strip table entry: u16 type (1 = triangle strip, 0 = triangle list), u16 triangle count.
"""
import math
import struct


def read(blob):
    n = struct.unpack_from(">H", blob, 4)[0]
    meshes = []
    for k in range(n):
        o = 8 + 0x30 * k
        cx, cy, cz, r, so, attr, z0, vo, no = struct.unpack_from(">4f5I", blob, o)
        ns, kind = blob[o + 0x24], blob[o + 0x25]
        strips = [struct.unpack_from(">HH", blob, so + 4 * i) for i in range(ns)]
        tris, v = [], vo
        for typ, cnt in strips:
            nv = cnt + 2 if typ == 1 else cnt * 3
            vs = [struct.unpack_from(">3f", blob, v + 12 * i) for i in range(nv)]
            v += 12 * nv
            if typ == 1:
                for i in range(cnt):
                    a, b, c = vs[i], vs[i + 1], vs[i + 2]
                    tris.append((a, b, c) if i % 2 == 0 else (b, a, c))
            else:
                tris += [tuple(vs[3 * i:3 * i + 3]) for i in range(cnt)]
        normals = [struct.unpack_from(">3f", blob, no + 12 * i) for i in range(len(tris))]
        meshes.append({"sphere": (cx, cy, cz, r), "attr": attr, "kind": kind, "strips": strips,
                       "tris": tris, "normals": normals, "z0": z0})
    return meshes


LIST_MAX = 30          # originals never have more than 32 triangles in one list


def write(meshes):
    """meshes: [{'tris': [(a,b,c)...], 'attr': int, 'kind': int}] -> bytes (triangle lists
    of at most LIST_MAX triangles each)."""
    n = len(meshes)
    head = bytearray(struct.pack(">HHHH", 0x0101, 1, n, 0)) + bytes(0x30 * n)
    strip_tab = bytearray()
    strip_at = len(head)
    # strip tables first, then vertex + normal blocks
    tab_of = []
    for m in meshes:
        tab_of.append(strip_at + len(strip_tab))
        n = len(m["tris"])
        for i in range(0, n, LIST_MAX):
            strip_tab += struct.pack(">HH", 0, min(LIST_MAX, n - i))
    p = strip_at + len(strip_tab)
    p = (p + 0x1F) & ~0x1F
    pad = p - (strip_at + len(strip_tab))
    body = bytearray()
    for k, m in enumerate(meshes):
        tris = m["tris"]
        pts = [q for t in tris for q in t]
        lo = [min(q[i] for q in pts) for i in range(3)]
        hi = [max(q[i] for q in pts) for i in range(3)]
        c = [(lo[i] + hi[i]) / 2 for i in range(3)]
        r = max(math.dist(c, q) for q in pts)
        vo = p + len(body)
        for t in tris:
            for q in t:
                body += struct.pack(">3f", *q)
        no = p + len(body)
        for a, b, cc in tris:
            u = [b[i] - a[i] for i in range(3)]
            v = [cc[i] - a[i] for i in range(3)]
            nn = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            l = math.sqrt(sum(x * x for x in nn)) or 1.0
            body += struct.pack(">3f", *[x / l for x in nn])
        nlists = (len(tris) + LIST_MAX - 1) // LIST_MAX
        if nlists > 255:
            raise ValueError("collision mesh too large")
        struct.pack_into(">4f5I2B", head, 8 + 0x30 * k, *c, r * r, tab_of[k], m.get("attr", 0), 0, vo, no,
                         nlists, m.get("kind", 0))
    out = bytes(head) + bytes(strip_tab) + bytes(pad) + bytes(body)
    return out + bytes(-len(out) % 0x20)
