"""Nintendo course collision and course data (Mario Kart Wii / 7 and other games using KCL):
KCL (prism collision, big endian on Wii, little endian on 3DS) and KMP course data (RKMD big endian,
DMDC little endian): start, driving line (ENPT), item points (ITPT), checkpoints, objects, areas."""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

NAME = "Nintendo KCL/KMP (Kollision, Kursdaten)"
PRIO = 40


def kcl(d, v2=False):
    """KCL v1 -> (triangles [n,3,3], attributes [n]); KCL v2 (Wii U, 02 02 00 00) = list of v1 models"""
    if d[:4] == b"\x02\x02\x00\x00":
        mo, mc = struct.unpack_from(">II", d, 8)
        offs = list(struct.unpack_from(">%dI" % mc, d, mo)) + [len(d)]
        tri, att = [], []
        for a, e in zip(offs, offs[1:]):
            r = kcl(d[a:e], True) if 0 < a < e <= len(d) else None
            if r is not None:
                tri.append(r[0])
                att.append(r[1])
        return (np.concatenate(tri), np.concatenate(att)) if tri else None
    for e in (">", "<"):
        po, no, pro, oo = struct.unpack_from(e + "IIII", d, 0)
        if 0 < po < no < pro < oo <= len(d):
            break
    else:
        return None
    pos = np.frombuffer(d[po:no - (no - po) % 12], e + "f4").reshape(-1, 3).astype(np.float64)
    nrm = np.frombuffer(d[no:pro - (pro - no) % 12], e + "f4").reshape(-1, 3).astype(np.float64)
    st, a0 = (0x14, pro) if v2 else (0x10, pro + 0x10)   # v2 sub model: 0x14-byte prisms, no dummy entry
    n = (oo - a0) // st
    raw = d[a0:a0 + st * n]
    h = np.frombuffer(raw, e + "f4").reshape(n, st // 4)[:, 0].astype(np.float64)
    ix = np.frombuffer(raw, e + "u2").reshape(n, st // 2)[:, 2:8].astype(np.int64)
    ok = (ix[:, 0] < len(pos)) & (ix[:, 1:5] < len(nrm)).all(1)
    ix, h = ix[ok], h[ok]
    p, fn, e1, e2, e3 = pos[ix[:, 0]], nrm[ix[:, 1]], nrm[ix[:, 2]], nrm[ix[:, 3]], nrm[ix[:, 4]]
    ca, cb = np.cross(e1, fn), np.cross(e2, fn)
    with np.errstate(divide="ignore", invalid="ignore"):
        v2 = p + cb * (h / (cb * e3).sum(1))[:, None]
        v3 = p + ca * (h / (ca * e3).sum(1))[:, None]
    tri = np.stack([p, v2, v3], 1)
    gut = np.isfinite(tri).all((1, 2)) & (np.abs(tri) < 1e7).all((1, 2))
    return tri[gut].astype(np.float32), ix[gut, 5].astype(np.int32)


def _ist_kcl(d):
    if len(d) < 0x40:
        return False
    for e in (">", "<"):
        po, no, pro, oo = struct.unpack_from(e + "IIII", d, 0)
        if po in (0x38, 0x3C) and po < no < pro < oo <= len(d):
            return True
    return False


def kmp(d):
    e = ">" if d[:4] == b"RKMD" else "<"
    n, hl = struct.unpack_from(e + "HH", d, 8)
    offs = [o for o in struct.unpack_from(e + "%dI" % n, d, 0x10) if hl + o + 8 <= len(d)]
    ab = []
    for i, o in enumerate(offs):
        a = hl + o
        tag = d[a:a + 4].decode("latin-1")
        if e == "<":
            tag = tag[::-1]
        cnt = struct.unpack_from(e + "H", d, a + 4)[0]
        ende = hl + min([x for x in offs if x > o] + [len(d) - hl])
        size = (ende - a - 8) // cnt if cnt else 0
        ab.append((tag, a + 8, cnt, size))
    out = {"format": "KMP", "einheit": "Mario-Kart-Einheiten"}

    def f(o, k):
        return [round(float(x), 3) for x in struct.unpack_from(e + "%df" % k, d, o)]
    for tag, a, cnt, size in ab:
        if not cnt or size <= 0:
            continue
        rows = [a + i * size for i in range(cnt)]
        if tag == "KTPT":
            out["start"] = [{"pos": f(r, 3), "rot": f(r + 12, 3)} for r in rows]
        elif tag in ("ENPT", "ITPT"):
            out["fahrlinie" if tag == "ENPT" else "items"] = [
                {"pos": f(r, 3), "breite": f(r + 12, 1)[0] if size >= 16 else 1.0} for r in rows]
        elif tag in ("ENPH", "ITPH", "CKPH"):
            gr = []
            for r in rows:
                if size in (16, 22) or e == ">":              # Wii (and 3DS CKPH / GLPH): u8 fields, 6 links
                    s, ln = d[r], d[r + 1]
                    gr.append({"start": s, "anzahl": ln, "vor": [x for x in d[r + 2:r + 8] if x != 0xFF],
                               "nach": [x for x in d[r + 8:r + 14] if x != 0xFF]})
                else:                                         # 3DS ENPH (72 B: 16 links) / ITPH (28 B: 6 links)
                    m = 16 if size >= 68 else (size - 4) // 4
                    v = struct.unpack_from("<%dH" % (2 + 2 * m), d, r)
                    gr.append({"start": v[0], "anzahl": v[1], "vor": [x for x in v[2:2 + m] if x != 0xFFFF],
                               "nach": [x for x in v[2 + m:2 + 2 * m] if x != 0xFFFF]})
            out[{"ENPH": "fahrlinie_wege", "ITPH": "items_wege", "CKPH": "checkpoint_wege"}[tag]] = gr
        elif tag == "CKPT":
            out["checkpoints"] = [{"links": f(r, 2), "rechts": f(r + 8, 2), "art": d[r + 17]} for r in rows]
        elif tag == "GOBJ":
            out["objekte"] = [{"id": struct.unpack_from(e + "H", d, r)[0], "pos": f(r + 4, 3), "rot": f(r + 16, 3),
                               "skal": f(r + 28, 3),
                               # 14.12.: the 8 object settings (Mushroom Gorge: setting 1 = red / green mushroom)
                               "einst": list(struct.unpack_from(e + "8H", d, r + 42))} for r in rows]
        elif tag == "AREA":
            out["bereiche"] = [{"form": d[r], "art": d[r + 1], "pos": f(r + 4, 3)} for r in rows]
        elif tag == "STGI":
            out["runden"] = d[a]
    fl = out.get("fahrlinie")
    if not out.get("start") and fl and len(fl) > 1:      # MK7: KTPT leer -> erster Fahrlinienpunkt
        import math
        (x0, _, z0), (x1, _, z1) = fl[0]["pos"], fl[1]["pos"]
        out["start"] = [{"pos": fl[0]["pos"], "rot": [0.0, round(math.degrees(math.atan2(x1 - x0, z1 - z0)), 3), 0.0],
                         "ersatz": True}]
    return out


def erkenne(name, d):
    if d[:4] in (b"RKMD", b"DMDC"):
        return True
    if d[:4] == b"\x02\x02\x00\x00" and len(d) > 0x40:
        return 0 < struct.unpack_from(">I", d, 12)[0] < 0x10000
    return name.lower().endswith(".kcl") and _ist_kcl(d) or (d[:4] in (b"\0\0\0<", b"<\0\0\0", b"\0\0\x008", b"8\0\0\0")
                                                              and _ist_kcl(d) and not name.lower().endswith(".brres"))


def lesen(name, d, ctx):
    if d[:4] in (b"RKMD", b"DMDC"):
        return ctx.kurs(name, kmp(d))
    r = kcl(d)
    if r is not None and len(r[0]):
        ctx.kollision(os.path.basename(name).rsplit(".", 1)[0], r[0], r[1])
