"""Sonic Riders course paths (stage archive groups 0xD2 = course line, 0xDC = AI line).

Header (0x30):
  +0x00 "GC" 00 00, +0x04 u32 0xBF, +0x08 offset points, +0x0C offset segments,
  +0x10 offset end-point table, +0x14 f32 = param (+0x1C) of the last main line segment
  (the one ending at the start line; ChackStartGoal compares against it),
  +0x18 f32 total length (main line), +0x1C u16 0, u16 point count, u16 0, u16 segment count,
  +0x24 u16 line count (main + branches), rest 0.
Points: f32 xyz.
Segment (0x30): u16 p0, u16 p1, u32 flags, f32 half width, f32 (0), 4 x f32 0,
  +0x1C f32 10 * index on its line (branches: interpolated), +0x20 f32 length,
  +0x24 f32 distance from the start line, +0x28 u32 (line << 16) | index on line,
  +0x2C u8 100, u8 100, u8 0x3F, u8 0.
End-point table: u32 segment that ends at point 0, then (u16 point, u16 segment)
  for every segment ending at a point > 0 sorted by point, then (0, 0).
"""
import math
import struct


def read(blob):
    h = struct.unpack_from(">HHIIIIffHHHHH", blob, 0)
    po, so, xo = h[3], h[4], h[5]
    npts, nseg, nlines = h[9], h[11], h[12]
    pts = [struct.unpack_from(">3f", blob, po + 12 * i) for i in range(npts)]
    segs = []
    for i in range(nseg):
        o = so + 0x30 * i
        p0, p1, fl = struct.unpack_from(">HHI", blob, o)
        w, f1, a, b, c, par, ln, dist = struct.unpack_from(">8f", blob, o + 8)
        lid = struct.unpack_from(">I", blob, o + 0x28)[0]
        segs.append({"p0": p0, "p1": p1, "flags": fl, "width": w, "f1": f1, "abc": (a, b, c), "param": par, "length": ln,
                     "dist": dist, "id": lid, "tail": blob[o + 0x2C:o + 0x30]})
    return {"points": pts, "segs": segs, "lines": nlines, "unk": h[2], "param": h[6], "total": h[7]}


def write_loop(points, widths, flags=0x80, extra=0):
    """One closed main line through points (last point connects to point 0)."""
    n = len(points)
    segs = []
    dist = 0.0
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        ln = math.dist(a, b)
        segs.append({"p0": i, "p1": (i + 1) % n, "flags": flags, "width": widths[i], "f1": 0.0,
                     "param": 10.0 * i, "length": ln, "dist": dist, "id": i, "tail": bytes([100, 100, 0x3F, 0])})
        dist += ln
    return build(points, segs, 1, 10.0 * (n - 1), dist)   # = param of the segment that closes the loop


def build(points, segs, lines, param, total):
    po = 0x30
    so = (po + 12 * len(points) + 0xF) & ~0xF
    xo = so + 0x30 * len(segs)
    out = bytearray(struct.pack(">HHIIIIffHHHHH", 0x4743, 0, 0xBF, po, so, xo, param, total,
                                0, len(points), 0, len(segs), lines))
    out += bytes(0x30 - len(out))
    for p in points:
        out += struct.pack(">3f", *p)
    out += bytes(so - len(out))
    for s in segs:
        out += struct.pack(">HHI", s["p0"], s["p1"], s["flags"])
        out += struct.pack(">8f", s["width"], s["f1"], *s.get("abc", (0, 0, 0)), s["param"], s["length"], s["dist"])
        out += struct.pack(">I", s["id"]) + s["tail"]
    ends = sorted((s["p1"], k) for k, s in enumerate(segs))
    to0 = [k for p, k in ends if p == 0]
    out += struct.pack(">I", to0[0] if to0 else 0)
    for p, k in ends:
        if p:
            out += struct.pack(">HH", p, k)
    out += struct.pack(">HH", 0, 0)
    return bytes(out) + bytes(-len(out) % 0x20)


def roundtrip(blob):
    c = read(blob)
    return build(c["points"], c["segs"], c["lines"], c["param"], c["total"])
