"""Sonic Riders path containers (stage archive groups 0xC8-0xCC, "\\x01\\x02GC").

Container: magic 01 02 47 43, u32 0, u32 count, u32 offset[count] (file relative).
Path header (0x30 bytes):
  +0x00 offset of segments  ((count-1) x 28 bytes: p0 xyz, p1 xyz, f32 param)
  +0x04 offset of points    (count x 3 f32, B-spline control points)
  +0x08 offset of up vectors (count x 3 f32, rider orientation)
  +0x0C bounding sphere centre xyz, +0x18 radius
  +0x1C u16 point count, rest 0
Group 0xC9 = object paths (gpsPath[1]); ActionPathMove_Task moves a player along one
of them (used by the Green Cave centipede, and by our "Pfadfahrt" rides).

Usage: python tools/paths.py list <stage file> [group hex]
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
import riders  # noqa: E402

MAGIC = b"\x01\x02GC"


def read_paths(blob):
    assert blob[:4] == MAGIC, blob[:4]
    n = struct.unpack_from(">I", blob, 8)[0]
    out = []
    for o in struct.unpack_from(">%dI" % n, blob, 12):
        so, po, uo = struct.unpack_from(">3I", blob, o)
        cnt = struct.unpack_from(">H", blob, o + 0x1C)[0]
        pts = [struct.unpack_from(">3f", blob, po + 12 * i) for i in range(cnt)]
        ups = [struct.unpack_from(">3f", blob, uo + 12 * i) for i in range(cnt)]
        par = [struct.unpack_from(">f", blob, so + 28 * i + 24)[0] for i in range(cnt - 1)]
        out.append({"points": pts, "ups": ups, "param": par, "tail": blob[o + 0x1E:o + 0x30]})
    return out


def write_paths(paths):
    n = len(paths)
    head = MAGIC + struct.pack(">II", 0, n)
    p = len(head) + 4 * n
    offs, body = [], bytearray()
    for path in paths:
        pts, ups = path["points"], path["ups"]
        cnt = len(pts)
        par = path.get("param") or [5.0] * (cnt - 1)
        o = p + len(body)
        offs.append(o)
        so = o + 0x30
        po = so + 28 * (cnt - 1)
        uo = po + 12 * cnt
        lo = [min(q[k] for q in pts) for k in range(3)]
        hi = [max(q[k] for q in pts) for k in range(3)]
        c = [(lo[k] + hi[k]) / 2 for k in range(3)]
        rad = max(math.dist(c, q) for q in pts)
        if "sphere" in path:
            c, rad = path["sphere"][:3], path["sphere"][3]
        h = struct.pack(">3I4fH", so, po, uo, *c, rad, cnt) + path.get("tail", bytes(0x12))
        seg = b"".join(struct.pack(">7f", *pts[i], *pts[i + 1], par[i]) for i in range(cnt - 1))
        body += h + seg + b"".join(struct.pack(">3f", *q) for q in pts) + b"".join(struct.pack(">3f", *u) for u in ups)
    out = head + b"".join(struct.pack(">I", x) for x in offs) + bytes(body)
    return out + bytes(-len(out) % 0x20)


def _sphere(blob, o):
    return list(struct.unpack_from(">4f", blob, o + 0x0C))


def roundtrip(blob):
    paths = read_paths(blob)
    n = struct.unpack_from(">I", blob, 8)[0]
    for path, o in zip(paths, struct.unpack_from(">%dI" % n, blob, 12)):
        path["sphere"] = _sphere(blob, o)
    return write_paths(paths)


# --------------------------------------------------------------- generation
def _norm(v):
    l = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / l for x in v]


def make_path(points, spacing=6.5, ups=None, orient="upright"):
    """Polyline (Riders units) -> path dict with evenly spaced control points.
    ups: optional list of up vectors per input point; otherwise orient
    'upright' (world up without the tangent part) or 'center' (loops: the rider's
    up points to the centre of the input points)."""
    # resample
    seg = [math.dist(points[i], points[i + 1]) for i in range(len(points) - 1)]
    total = sum(seg)
    n = max(4, int(round(total / spacing)) + 1)
    out, out_up = [], []
    for k in range(n):
        d = total * k / (n - 1)
        i = 0
        while i < len(seg) - 1 and d > seg[i]:
            d -= seg[i]
            i += 1
        t = min(1.0, d / seg[i]) if seg[i] else 0.0
        out.append([points[i][j] + (points[i + 1][j] - points[i][j]) * t for j in range(3)])
        if ups:
            out_up.append(_norm([ups[i][j] + (ups[i + 1][j] - ups[i][j]) * t for j in range(3)]))
    if not ups and orient == "center":
        c = [sum(q[j] for q in points) / len(points) for j in range(3)]
        for k in range(n):
            a, b = out[max(0, k - 1)], out[min(n - 1, k + 1)]
            tng = _norm([b[j] - a[j] for j in range(3)])
            v = [c[j] - out[k][j] for j in range(3)]
            d = sum(v[j] * tng[j] for j in range(3))
            out_up.append(_norm([v[j] - d * tng[j] for j in range(3)]))
    elif not ups:                                # upright: world up minus the tangent part
        for k in range(n):
            a, b = out[max(0, k - 1)], out[min(n - 1, k + 1)]
            tng = _norm([b[j] - a[j] for j in range(3)])
            up = [0.0, 1.0, 0.0]
            d = sum(up[j] * tng[j] for j in range(3))
            u = [up[j] - d * tng[j] for j in range(3)]
            out_up.append(_norm(u) if math.sqrt(sum(x * x for x in u)) > 1e-3 else [0.0, 0.0, 1.0])
    return {"points": out, "ups": out_up, "param": [5.0] * (n - 1)}


# --------------------------------------------------------------- archives
def load_stage(path):
    d = open(path, "rb").read()
    comp = riders.is_compressed(d)
    if comp:
        d = riders.decompress(d)
    return riders.read_archive(d), comp


def save_stage(path, groups, compress):
    d = riders.write_archive(groups)
    if compress:
        d = riders.compress(d)
    open(path, "wb").write(d)


if __name__ == "__main__":
    if sys.argv[1] == "list":
        groups, comp = load_stage(sys.argv[2])
        gid = int(sys.argv[3], 16) if len(sys.argv) > 3 else 0xC9
        for g in groups:
            if g["id"] == gid:
                blob = g["files"][0]
                for i, p in enumerate(read_paths(blob)):
                    L = sum(math.dist(p["points"][k], p["points"][k + 1]) for k in range(len(p["points"]) - 1))
                    print(i, len(p["points"]), "points, length %.0f" % L, "start", [round(x) for x in p["points"][0]],
                          "end", [round(x) for x in p["points"][-1]])
                print("roundtrip identical:", roundtrip(blob) == blob, "| compressed archive:", comp)
