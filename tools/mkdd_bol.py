"""Mario Kart: Double Dash!! course data (.bol, "0015") -> course line, item boxes, start.

Decoded 2026-12-05 (see boost/docs/WISSEN.md 16.10):
  header counts at 0x18 (u16 each): unknown, enemy points, checkpoint groups, objects, areas,
  cameras, routes, respawns; section offsets at 0x44 (11 x u32):
  [0] enemy points (0x20 each)  [1] checkpoint groups (0x14: u16 count, u16 link, s16 prev[4],
  s16 next[4]), directly followed by the checkpoints (0x1C: f32x3 left edge, f32x3 right edge, ...)
  [2] routes  [3] route points  [4] objects (0x40: f32x3 pos, f32x3 scale, s16x3 forward and s16x3 up (x10000), u16 id @0x24)
  [5] kart start (0x28: f32x3 pos, f32x3 scale, s32x3 forward ...)  [6] areas  [7] cameras  [8] respawns

    python tools/mkdd_bol.py <Course.arc>
"""
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gc_nintendo  # noqa: E402

ITEM_BOX = 1


def lesen(bol):
    d = bol
    if d[:4] != b"0015":
        raise ValueError("keine BOL-Datei")
    cnt = struct.unpack_from(">8H", d, 0x18)
    off = struct.unpack_from(">11I", d, 0x44)
    n_groups, n_obj = cnt[2], cnt[3]
    groups, total = [], 0
    for i in range(n_groups):
        c, link = struct.unpack_from(">HH", d, off[1] + 0x14 * i)
        prev = struct.unpack_from(">4h", d, off[1] + 0x14 * i + 4)
        nxt = struct.unpack_from(">4h", d, off[1] + 0x14 * i + 12)
        groups.append({"count": c, "first": total, "prev": prev, "next": nxt})
        total += c
    cps, cp0 = [], off[1] + 0x14 * n_groups
    for k in range(total):
        a = struct.unpack_from(">3f", d, cp0 + 0x1C * k)
        b = struct.unpack_from(">3f", d, cp0 + 0x1C * k + 12)
        cps.append((a, b))
    # main loop: follow next[0] from group 0 until it comes back
    order, g, seen = [], 0, set()
    while g >= 0 and g not in seen:
        seen.add(g)
        gr = groups[g]
        order += list(range(gr["first"], gr["first"] + gr["count"]))
        g = gr["next"][0]
    objs = []
    for i in range(n_obj):
        o = off[4] + 0x40 * i
        p = struct.unpack_from(">3f", d, o)
        scale = struct.unpack_from(">3f", d, o + 0x0C)
        fwd = np.array(struct.unpack_from(">3h", d, o + 0x18), float) / 10000.0
        up = np.array(struct.unpack_from(">3h", d, o + 0x1E), float) / 10000.0
        oid = struct.unpack_from(">H", d, o + 0x24)[0]
        objs.append({"id": oid, "pos": p, "scale": scale, "fwd": fwd, "up": up})
    st = off[5]
    start = {"pos": struct.unpack_from(">3f", d, st),
             "fwd": np.array(struct.unpack_from(">3h", d, st + 0x18), float) / 10000.0}
    gegner = [struct.unpack_from(">3f", d, off[0] + 0x20 * i) for i in range(cnt[1])]
    gegner_gruppe = [d[off[0] + 0x20 * i + 0x16] for i in range(cnt[1])]     # AI point group (path piece)
    # junction id (s16 at +0x0E) on the first and last point of a group: groups join where ids match
    gegner_link = [struct.unpack_from(">h", d, off[0] + 0x20 * i + 0x0E)[0] for i in range(cnt[1])]
    L = np.array([cps[k][0] for k in order], float)
    R = np.array([cps[k][1] for k in order], float)
    return {"links": L, "rechts": R, "objekte": objs, "start": start, "gegner": np.array(gegner, float), "gegner_gruppe": np.array(gegner_gruppe), "gegner_link": np.array(gegner_link), "gruppen": groups, "reihenfolge": order}


def aus_archiv(arc_path):
    files = gc_nintendo.rarc(open(arc_path, "rb").read())
    name = next(k for k in files if k.endswith(".bol"))
    return lesen(files[name])


if __name__ == "__main__":
    b = aus_archiv(sys.argv[1])
    M = (b["links"] + b["rechts"]) / 2
    W = np.linalg.norm(b["links"] - b["rechts"], axis=1)
    lap = np.linalg.norm(np.diff(np.vstack([M, M[:1]]), axis=0), axis=1).sum()
    print("Checkpoints %d, Gruppen %d, Runde %.0f, Breite median %.0f (min %.0f max %.0f)"
          % (len(M), len(b["gruppen"]), lap, np.median(W), W.min(), W.max()))
    print("Start", b["start"])
    ids = {}
    for o in b["objekte"]:
        ids[o["id"]] = ids.get(o["id"], 0) + 1
    print("Objekte", ids)
