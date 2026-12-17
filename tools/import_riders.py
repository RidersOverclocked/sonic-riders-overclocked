"""Original Sonic Riders race track -> editor track folder (strecken/original_<nn>_<name>).

    python tools/import_riders.py            all 16 race tracks
    python tools/import_riders.py 1 9        only these stages

Writes level.bin/level.json (map chunks 0xA5-0xA7, textures from the map texture archive,
one layer per chunk group), route.json (course line 0xD2 as route points, units = Riders,
scale 1, layout objects 0x131 incl. start, grind rails 0xCA, "original": stage) and sky.png.
Only reads the extracted game files - the folder is for local editing, never for publishing.
"""
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpath  # noqa: E402
import export_level  # noqa: E402
import gno_read  # noqa: E402
import model_library  # noqa: E402
import paths  # noqa: E402
import sky_png  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TRACKS = {1: "Metal City", 2: "Splash Canyon", 3: "Egg Factory", 4: "Green Cave", 5: "Sand Ruins",
          6: "Babylon Garden", 7: "Digital Dimension", 8: "SEGA Carnival", 9: "Night Chase",
          10: "Red Canyon", 11: "Ice Factory", 12: "White Cave", 13: "Dark Desert", 14: "Sky Road",
          15: "Babylon Guardian", 16: "SEGA Illusion"}
MAP_GROUPS = {0x64: "karte_64", 0x65: "karte_65", 0x66: "karte_66", 0x67: "karte_67", 0x68: "karte_68",
              0x69: "karte_69", 0xA5: "karte_a5", 0xA6: "karte_a6", 0xA7: "karte_a7"}   # one model or chunks
ROM_FILES = os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files")   # BOOST: files of the chosen ROM
FRESH_ROUTE = "--route" in sys.argv    # overwrite route.json (objects / rails) from the game
ROUTE_STEP = 40.0           # route point spacing along the course line (Riders units)
# menu preview camera (fraction along the course, height, look ahead) where the default hits a wall
MENU_KAMERA = {2: (0.2, 40.0, 200.0), 4: (0.2, 12.0, 250.0), 5: (0.6, 40.0, 200.0), 6: (0.2, 40.0, 200.0),
               10: (0.2, 12.0, 250.0), 14: (0.6, 12.0, 250.0)}


def folder(st):
    return os.path.join(ROOT, "strecken", "original_%02d_%s" % (st, TRACKS[st].lower().replace(" ", "_")))


def texture_archive(b):
    """GCIX texture archive (u16 n, u8 0, u8 name flag, n offsets, names) -> [(name, PIL image)]"""
    n, z, hf = struct.unpack_from(">HBB", b, 0)
    offs = struct.unpack_from(">%dI" % n, b, 4)
    q = 4 + 4 * n + (n if hf else 0)
    out = []
    for k in range(n):
        e = b.index(b"\0", q)
        name = b[q:e].decode("latin-1").split("\\")[-1].replace("/", "_")
        q = e + 1
        try:
            img = model_library.gvr_png(b[offs[k]:])
        except Exception:
            img = None
        out.append((name or "tex%03d" % k, img))
    return out


def is_texture_archive(b):
    if len(b) < 8:
        return False
    n, z, _hf = struct.unpack_from(">HBB", b, 0)
    o = struct.unpack_from(">I", b, 4)[0] if n else 0
    return 0 < n < 2000 and z == 0 and o < len(b) and b[o:o + 4] == b"GCIX"


def course_route(blob):
    """main course line (line 0) -> route points every ROUTE_STEP with the segment half widths"""
    c = cpath.read(blob)
    segs = sorted((s for s in c["segs"] if s["id"] >> 16 == 0), key=lambda s: s["id"] & 0xFFFF)
    pts, out, acc = c["points"], [], ROUTE_STEP
    for s in segs:
        a, b = pts[s["p0"]], pts[s["p1"]]
        ln = math.dist(a, b)
        t = 0.0
        while ln > 0 and acc + (ln - t) >= ROUTE_STEP:
            t += ROUTE_STEP - acc
            acc = 0.0
            f = t / ln
            w = round(max(6.0, s["width"]), 1)
            out.append({"p": [round(a[i] + (b[i] - a[i]) * f, 2) for i in range(3)], "wl": w, "wr": w})
        acc += ln - t
    return out


def layout_objects(b):
    """layout 0x131 file 0 (48-byte entries) -> editor objects in Riders units"""
    n = struct.unpack_from(">H", b, 2)[0]
    out = []
    for i in range(n):
        e = b[8 + 48 * i:8 + 48 * i + 48]
        typ, _k, letter, _z, flags, variant = struct.unpack_from(">HBBHHI", e, 0)
        pos = struct.unpack_from(">3f", e, 0x0C)
        rot = struct.unpack_from(">3f", e, 0x18)
        par = struct.unpack_from(">3f", e, 0x24)
        o = {"type": typ, "pos": [round(v, 3) for v in pos], "pitch": round(rot[0], 3), "yaw": round(rot[1], 3),
             "roll": round(rot[2], 3), "par": [round(v, 4) for v in par], "variant": variant,
             "template": len([q for q in out if q["type"] == typ]), "original": i}
        out.append(o)
    return out


def schritt(text):                                  # progress line for BOOST ("ROM umwandeln" looked stuck, laptop test 13.12.)
    print("   " + text + " …", flush=True)


def import_stage(st, nr=None, von=None):
    print((f"Strecke {nr}/{von} ({100 * (nr - 1) // von} %): " if nr else "Strecke: ") + f"{TRACKS[st]} …", flush=True)
    schritt("Spieldateien lesen")
    groups, _c = paths.load_stage(os.path.join(ROM_FILES, str(st)))
    G = {g["id"]: g["files"] for g in groups}
    texnames, images = [], []
    for gid in MAP_GROUPS:
        for b in G.get(gid, ()):
            if is_texture_archive(b):
                arc = texture_archive(b)
                texnames = [a[0] for a in arc]
                images = arc
    layers = list(MAP_GROUPS.values())
    schritt("Modelle lesen")
    tris = []
    for li, gid in enumerate(MAP_GROUPS):
        for b in G.get(gid, ()):
            if b[:4] != b"NGIF":
                continue
            try:
                r = gno_read.read_gno(b)
            except ValueError:                       # motion / material animation, no model
                continue
            for m in r["meshes"]:
                t = r["materials"][m["material"]]["texture"] if m["material"] < len(r["materials"]) else "#0"
                t = t or "ohne_textur"
                if t.lower().endswith(".gvr"):              # named texture list (NGTL): archive names have no extension
                    t = t[:-4]
                if t.startswith("#"):
                    k = int(t[1:])
                    t = texnames[k] if k < len(texnames) else "ohne_textur"
                for tri in m["tris"]:
                    tris.append((t, li, 0, tri))
    out = folder(st)
    schritt("Gelände und Texturen schreiben")
    meta = export_level.write_level(tris, layers, out, images, source="riders:%d" % st, units="riders")
    route = {"version": 1, "units": "riders", "scale": 1, "original": st, "name": TRACKS[st],
             "points": [], "sections": [], "ramps": [], "rides": [], "rails": [], "objects_auto": False}
    schritt("Kurslinie, Objekte und Schienen")
    if G.get(0xD2):
        route["points"] = course_route(G[0xD2][0])
    if G.get(0x131):
        route["objects"] = layout_objects(G[0x131][0])
    if G.get(0xCA):
        try:
            route["rails"] = [{"points": [[round(v, 3) for v in p] for p in q["points"]],
                               "speed": struct.unpack_from(">H", q["tail"], 2)[0] or 240}
                              for q in paths.read_paths(G[0xCA][0]) if len(q["points"]) > 1 and q["points"][0][1] > -5000]
        except AssertionError:
            pass
    old = os.path.join(out, "route.json")
    if os.path.exists(old) and not FRESH_ROUTE:      # keep the route (objects, rails edited in the editor)
        route = json.load(open(old))
    else:
        json.dump(route, open(old, "w"), indent=1)
    schritt("Himmel")
    sky_png.sky_png(st, out)
    if not os.path.exists(os.path.join(out, "menu_preview.png")):   # picture for BOOST (Platz 1/2)
        schritt("Vorschaubild zeichnen")
        try:
            import menu_preview
            f, up, ahead = MENU_KAMERA.get(st, (0.04, 40.0, 200.0))
            menu_preview.render(os.path.basename(out), f, up, ahead)
        except Exception as e:
            print("Vorschau fehlgeschlagen:", e)
    print(f"{st:2d} {TRACKS[st]}: {meta['triangles']} Dreiecke, {len(meta['materials'])} Materialien, "
          f"{len(route['points'])} Routenpunkte, {len(route.get('objects', []))} Objekte, {len(route['rails'])} Schienen", flush=True)
    return meta


if __name__ == "__main__":
    liste = [int(a) for a in sys.argv[1:] if a.isdigit()] or sorted(TRACKS)
    for nr, st in enumerate(liste, 1):
        import_stage(st, nr, len(liste))
