"""Level mesh format of the Strecken-Editor / Baukasten (writers).

Output (in strecken/<name>/):
  level.bin   non-indexed triangles, sorted by material:
                float32 x,y,z per vertex
                uint8   r,g,b,a per vertex (prelit colour)
                float32 u,v per vertex
                uint8   layer id per triangle
                uint8   flags per triangle (bit 0 = water)
                uint16  material per triangle
  level.json  metadata: counts, layers, materials (texture names), draw ranges, bbox
  tex/*.png   textures

write_level: from a triangle list, write_level_np: from numpy arrays (Baukasten bake).
"""
import glob
import json
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))

# textures shown as water surface in the editor (Heroes Seaside Hill: umi = sea, mizu = water, nami = waves)
WATER_TEXTURES = {"k1_umi02", "k1_umi03", "tk1_mizu", "tk1_nam1"}

def write_level(tris, layers, out_dir, images=(), source="", units="heroes"):
    """tris: [(texture name, layer id, water flag, ((p, uv, rgba) x3))], images: [(name, PIL image)]"""
    materials = sorted({t[0] for t in tris})
    mindex = {m: i for i, m in enumerate(materials)}
    tris.sort(key=lambda t: mindex[t[0]])
    counts = {}
    for t in tris:
        counts[t[0]] = counts.get(t[0], 0) + 1
    ranges, start = [], 0
    for m in materials:
        ranges.append([start, counts[m]])
        start += counts[m]
    pos, col, uvs, lay, flags, mat = bytearray(), bytearray(), bytearray(), bytearray(), bytearray(), bytearray()
    bb = [1e30, 1e30, 1e30, -1e30, -1e30, -1e30]
    for tex, lid, water, tri in tris:
        for (p, uv, c) in tri:
            pos += struct.pack("<3f", *p)
            col += bytes(c)
            uvs += struct.pack("<2f", *uv)
            for i in range(3):
                bb[i] = min(bb[i], p[i])
                bb[3 + i] = max(bb[3 + i], p[i])
        lay.append(lid)
        flags.append(water)
        mat += struct.pack("<H", mindex[tex])
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "level.bin"), "wb") as f:
        for part in (pos, col, uvs, lay, flags, mat):
            f.write(part)
    texdir = os.path.join(out_dir, "tex")
    if images:
        os.makedirs(texdir, exist_ok=True)
        for name, img in images:
            if img is not None and name:
                img.save(os.path.join(texdir, name + ".png"), format="PNG")
    have = {os.path.splitext(f)[0] for f in os.listdir(texdir)} if os.path.isdir(texdir) else set()
    meta = {"version": 2, "source": source, "vertices": len(tris) * 3, "triangles": len(tris),
            "layers": layers, "materials": [{"texture": m, "file": ("tex/" + m + ".png") if m in have else None,
                                             "water": m in WATER_TEXTURES} for m in materials],
            "ranges": ranges, "water_triangles": sum(1 for f in flags if f & 1), "bbox": bb, "units": units}
    json.dump(meta, open(os.path.join(out_dir, "level.json"), "w"), indent=1)
    return meta


if __name__ == "__main__":
    m = export(sys.argv[1], sys.argv[2], txd=sys.argv[3] if len(sys.argv) > 3 else None)
    print(m["triangles"], "triangles,", len(m["materials"]), "materials,", m["water_triangles"], "water,",
          sum(1 for x in m["materials"] if not x["file"]), "without texture")


def write_level_np(parts, layers, out_dir, images, source, units):
    """parts: [(texture name, layer id, P[n,3,3], UV[n,3,2], C[n,3,4])]"""
    mats = sorted({p[0] for p in parts})
    mi = {m: i for i, m in enumerate(mats)}
    parts = sorted(parts, key=lambda p: mi[p[0]])
    P = np.concatenate([p[2] for p in parts]).astype("<f4") if parts else np.zeros((0, 3, 3), "<f4")
    UV = np.concatenate([p[3] for p in parts]).astype("<f4") if parts else np.zeros((0, 3, 2), "<f4")
    C = np.concatenate([p[4] for p in parts]).astype(np.uint8) if parts else np.zeros((0, 3, 4), np.uint8)
    L = np.concatenate([np.full(len(p[2]), p[1], np.uint8) for p in parts]) if parts else np.zeros(0, np.uint8)
    M = np.concatenate([np.full(len(p[2]), mi[p[0]], "<u2") for p in parts]) if parts else np.zeros(0, "<u2")
    n = len(P)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "level.bin"), "wb") as f:
        f.write(P.tobytes())
        f.write(C.tobytes())
        f.write(UV.tobytes())
        f.write(L.tobytes())
        f.write(np.zeros(n, np.uint8).tobytes())
        f.write(M.tobytes())
    texdir = os.path.join(out_dir, "tex")
    os.makedirs(texdir, exist_ok=True)
    have = set()
    for name, img in images:
        if img is not None and name in mi:
            img.save(os.path.join(texdir, name + ".png"))
            have.add(name)
    counts = np.bincount(M, minlength=len(mats)) if n else np.zeros(len(mats), int)
    ranges, s = [], 0
    for c in counts:
        ranges.append([s, int(c)])
        s += int(c)
    flat = P.reshape(-1, 3) if n else np.zeros((1, 3))
    bb = [float(v) for v in flat.min(0)] + [float(v) for v in flat.max(0)]
    meta = {"version": 2, "source": source, "vertices": n * 3, "triangles": n, "layers": layers,
            "materials": [{"texture": m, "file": ("tex/" + m + ".png") if m in have else None, "water": False} for m in mats],
            "ranges": ranges, "water_triangles": 0, "bbox": bb, "units": units}
    json.dump(meta, open(os.path.join(out_dir, "level.json"), "w"), indent=1)
    return meta
