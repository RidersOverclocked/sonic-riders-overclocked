"""Library readers for OTHER games (Heroes, Shadow, SA2B, SADX ...): local only, not part of BOOST.
Moved out of model_library.py; write the same library format (model_library.write_archive_models).

    python tools/model_library.py <heroes-models | heroes-textures | shadow-models | shadow-textures |
                                   sadx-textures | sa2b-textures>
"""
import glob
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(__file__))
from model_library import ROOT, write_archive_models, gvr_png  # noqa: E402,F401


def heroes_models(game="heroes", src_dir="heroes_one"):
    import rwclump
    src = os.path.join(ROOT, "work", src_dir)
    out = os.path.join(ROOT, "strecken", "_" + game, "models")
    os.makedirs(out, exist_ok=True)
    total = 0
    summary = {}
    for arch in sorted(os.listdir(src)):
        dffs = sorted(glob.glob(os.path.join(src, arch, "**", "*.DFF"), recursive=True))
        if not dffs:
            continue
        models = []
        for p in dffs:
            try:
                models.append((os.path.basename(p)[:-4], rwclump.read_clump(p)))
            except Exception:
                pass
        n = write_archive_models(os.path.join(out, arch), models)
        if n:
            summary[arch] = n
            total += n
    json.dump(summary, open(os.path.join(out, "index.json"), "w"), indent=1)
    print(total, "Modelle in", len(summary), "Archiven")


def txd_textures(txd_files, out_dir):
    """Decode every texture of the given TXD files once (by name) to PNG."""
    import gctex
    os.makedirs(out_dir, exist_ok=True)
    idx_path = os.path.join(out_dir, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    for n, p in enumerate(txd_files):
        try:
            texs = gctex.read_txd_raw(p)
        except Exception:
            continue
        for t in texs:
            name = t["name"]
            if not name or name in index:
                continue
            try:
                img = gctex.decode(t["fmt"], t["w"], t["h"], t["data"], t["palette"], t["pal_fmt"])
                img.save(os.path.join(out_dir, name.replace("/", "_") + ".png"))
                index[name] = os.path.relpath(p, ROOT).replace("\\", "/")
            except Exception:
                pass
        if n % 20 == 0:
            json.dump(index, open(idx_path, "w"))
            print(n, "/", len(txd_files), len(index), "Texturen", flush=True)
    json.dump(index, open(idx_path, "w"))
    print(len(index), "Texturen")


def gvm_textures(game):
    """All GVM archives (raw or PRS compressed) of an Adventure game -> PNG library.
    Names can repeat between archives: stored as <archive>/<name>.png."""
    import gvm
    import heroes
    src = os.path.join(ROOT, "work", "iso", game, "files")
    out = os.path.join(ROOT, "strecken", "_" + game, "textures")
    os.makedirs(out, exist_ok=True)
    index = {}
    for p in sorted(glob.glob(os.path.join(src, "**", "*"), recursive=True)):
        if os.path.isdir(p):
            continue
        d = open(p, "rb").read()
        if d[:4] != b"GVMH":
            if not p.lower().endswith(".prs"):
                continue
            try:
                d = heroes.prs_decompress(d)
            except Exception:
                continue
            if d[:4] != b"GVMH":
                continue
        arch = os.path.splitext(os.path.basename(p))[0]
        try:
            texs = gvm.read_gvm(d)
        except Exception:
            continue
        os.makedirs(os.path.join(out, arch), exist_ok=True)
        names = []
        for name, img in texs:
            if img is not None:
                import re
                safe = re.sub(r"[^A-Za-z0-9_.-]", "_", name).strip(". ") or "tex"
                img.save(os.path.join(out, arch, safe + ".png"), format="PNG")
                names.append(safe)
        index[arch] = names
    json.dump(index, open(os.path.join(out, "index.json"), "w"))
    print(game, len(index), "Archive,", sum(len(v) for v in index.values()), "Texturen")


def main(what):
    if what in ("sadx-textures", "sa2b-textures"):
        gvm_textures(what.split("-")[0])
    elif what == "shadow-models":
        heroes_models("shadow", "shadow_one")
    elif what == "shadow-textures":
        files = sorted(glob.glob(os.path.join(ROOT, "work", "iso", "shadow", "files", "**", "*.txd"), recursive=True)) +             sorted(glob.glob(os.path.join(ROOT, "work", "shadow_one", "**", "*.TXD"), recursive=True))
        txd_textures(files, os.path.join(ROOT, "strecken", "_shadow", "textures"))
    elif what == "heroes-models":
        heroes_models()
    elif what == "heroes-textures":
        files = sorted(glob.glob(os.path.join(os.environ.get("HEROES_ISO") or os.path.join(ROOT, "work", "heroes_iso"), "**", "*.txd"), recursive=True)) +             sorted(glob.glob(os.path.join(ROOT, "work", "heroes_one", "**", "*.TXD"), recursive=True))
        txd_textures(files, os.path.join(ROOT, "strecken", "_heroes", "textures"))
    else:
        raise SystemExit("unbekannt: " + what)
