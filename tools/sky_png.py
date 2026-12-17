"""Sky panorama of a stage (group 0x82, file 1: one CMPR texture) as sky.png for the editor.

    python tools/sky_png.py <stage number> <track folder> [abend|nacht]
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gctex  # noqa: E402
import paths  # noqa: E402
import rezept  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@rezept.schritt("sky_png.sky_png", lambda a: a[1] if len(a) > 1 else None)
def sky_png(stage, out_dir, evening=False):
    groups, _c = paths.load_stage(os.path.join(os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files"), str(stage)))
    g = next((g for g in groups if g["id"] == 0x82), None)
    if not g or len(g["files"]) < 2:
        return None
    tex = g["files"][1]
    if evening:
        import export_seaside
        tex = {"nacht": export_seaside.night_sky, "sturm": export_seaside.storm_sky, "daten": export_seaside.data_sky}.get(evening, export_seaside.evening_sky)(tex)
    o = tex.find(b"GVRT")
    if o < 0:
        return None
    _z, _fl, fmt, w, h = struct.unpack_from(">HBBHH", tex, o + 8)
    img = gctex.decode(fmt, w, h, tex[o + 16:])
    path = os.path.join(out_dir, "sky.png")
    img.convert("RGB").save(path)
    print(f"sky.png: Stufe {stage}, {w}x{h}, Format {fmt:#x}{', Abend' if evening else ''} -> {path}")
    return path


if __name__ == "__main__":
    sky_png(int(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else False)
