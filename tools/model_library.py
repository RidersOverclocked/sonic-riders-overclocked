"""Model + texture library (shared by all source games).

models:   strecken/_<game>/models/<archive>.bin + .json
          .bin: per triangle 3 x (pos f32x3, uv f32x2, rgba u8x4) little endian = 3*24 bytes
          .json: {"models": [{"name", "first", "count", "bbox", "materials": [texture names], "tri_material": offset}]}
          tri_material: u16 per triangle (index into the model's materials) at that byte offset
textures: strecken/_<game>/textures/<name>.png (first mip level), index.json {name: source file}

Usage:
  python tools/model_library.py riders          Sonic Riders objects + textures (BOOST ROM conversion)
Own models (OBJ / glTF / FBX): tools/import_modell.py
"""
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.join(os.path.dirname(__file__), "..")


def write_archive_models(out_base, models):
    """models: [(name, {'materials', 'meshes'})] -> out_base.bin/.json"""
    tri_bytes, mat_bytes, index = bytearray(), bytearray(), []
    count = 0
    for name, c in models:
        first = count
        mats = [m.get("texture") for m in c["materials"]]
        lo, hi = [1e30] * 3, [-1e30] * 3
        for mesh in c["meshes"]:
            for tri in mesh["tris"]:
                for p, uv, col in tri:
                    tri_bytes += struct.pack("<3f2f4B", *p, *uv, *col)
                    for i in range(3):
                        lo[i] = min(lo[i], p[i])
                        hi[i] = max(hi[i], p[i])
                mat_bytes += struct.pack("<H", mesh["material"])
                count += 1
        if count > first:
            index.append({"name": name, "first": first, "count": count - first,
                          "bbox": [round(v, 2) for v in lo + hi], "materials": mats})
    if not index:
        return 0
    open(out_base + ".bin", "wb").write(bytes(tri_bytes) + bytes(mat_bytes))
    json.dump({"triangles": count, "tri_material": len(tri_bytes), "models": index}, open(out_base + ".json", "w"))
    return len(index)


def gvr_png(g):
    """GCIX/GVRT texture -> PIL image (first level; palette formats with inline palette)."""
    import gctex
    o = 0x10 if g[:4] == b"GCIX" else 0
    fmt = g[o + 0x0B]
    w, h = struct.unpack_from(">HH", g, o + 0x0C)
    body = g[o + 0x10:]
    pal = None
    if fmt in (8, 9):
        pn = 32 if fmt == 8 else 512
        pal, body = body[:pn], body[pn:]
    return gctex.decode(fmt, w, h, body, pal, 2)


def riders_library(files_dir, game):
    """All NGIF models + GVR texture archives of every Riders archive file."""
    import riders
    import gno_read
    out = os.path.join(ROOT, "strecken", "_" + game)
    mdir, tdir = os.path.join(out, "models"), os.path.join(out, "textures")
    os.makedirs(mdir, exist_ok=True)
    os.makedirs(tdir, exist_ok=True)
    tex_index, summary = {}, {}
    import fortschritt                             # laptop test 13.12.: minutes without output
    dateien = [fn for fn in sorted(os.listdir(files_dir)) if not os.path.isdir(os.path.join(files_dir, fn))
               and not fn.upper().endswith((".ADX", ".SFD", ".REL", ".DOL", ".BNR", ".STR"))]
    zaehler = fortschritt.Zaehler("Bibliothek", len(dateien), "Dateien")
    stand = lambda: "%d Modelle, %d Texturen" % (sum(summary.values()), len(tex_index))     # noqa: E731
    for fn in dateien:
        p = os.path.join(files_dir, fn)
        zaehler.weiter(0, zusatz=fn + " · " + stand())   # every 3 s while a big file is read
        d = open(p, "rb").read()
        try:
            if riders.is_compressed(d):
                d = riders.decompress(d)
            groups = riders.read_archive(d)
        except Exception:
            zaehler.weiter(zusatz=stand())
            continue
        models = []
        for g in groups:
            for i, b in enumerate(g["files"]):
                zaehler.weiter(0, zusatz=fn + " · " + stand())   # prints only when 3 s have passed
                if b[:4] == b"NGIF":
                    try:
                        r = gno_read.read_gno(b)
                        if any(m["tris"] for m in r["meshes"]):
                            models.append(("%04X_%d" % (g["id"], i), r))
                    except Exception:
                        pass
                elif len(b) > 8:
                    n, z, hf = struct.unpack_from(">HBB", b, 0)
                    o = struct.unpack_from(">I", b, 4)[0] if n else 0
                    if not (0 < n < 2000 and z == 0 and o < len(b) and b[o:o + 4] == b"GCIX"):
                        continue
                    offs = struct.unpack_from(">%dI" % n, b, 4)
                    q = 4 + 4 * n + (n if hf else 0)
                    for k in range(n):
                        e = b.index(b"\0", q)
                        name = b[q:e].decode("latin-1").split("\\")[-1]
                        q = e + 1
                        if not name or name in tex_index:
                            continue
                        try:
                            gvr_png(b[offs[k]:]).save(os.path.join(tdir, name.replace("/", "_") + ".png"))
                            tex_index[name] = "%s/%04X/%d" % (fn, g["id"], i)
                        except Exception:
                            pass
        n = write_archive_models(os.path.join(mdir, fn), models)
        if n:
            summary[fn] = n
        zaehler.weiter(zusatz=stand())
    zaehler.fertig(stand())
    json.dump(summary, open(os.path.join(mdir, "index.json"), "w"), indent=1)
    json.dump(tex_index, open(os.path.join(tdir, "index.json"), "w"))


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "riders":
        riders_library(os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files"), "riders")
    else:                                           # readers for other games: local only (library_fremd.py)
        import library_fremd
        library_fremd.main(what)
