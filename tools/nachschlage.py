"""Lookup data from an unpacked game disc, written once while a game is read in (tools/spiele.py).

Afterwards BOOST does not need the unpacked disc any more (work/iso/<key>, work/<key>_one, work/heroes_iso):
the library holds models / textures / places, and these small files hold the rest that tools read later.

    strecken/_mkdd/kurse_bol/<archiv>.bol     Double Dash course data (start, checkpoints, routes) for
                                              tools/build_mkdd.py
    strecken/_<sa2b|sadx>/gvm_reihenfolge.json   texture order per GVM archive (library_index.texmap:
                                              model texture keys "<archiv>#<i>")
    strecken/_<sa2b|heroes|shadow>/dolphin_namen.json   Dolphin texture names (hash of the GC data) for
                                              the HD packs (tools/hd_strecken.pack_sources)

    python tools/nachschlage.py <spiel-key> [<entpackter files-Ordner>]
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")


def pfad(key, name):
    return os.path.join(LIB, "_" + key, name)


def laden(key, name):
    """lookup file of a game or None"""
    p = pfad(key, name)
    if not os.path.exists(p):
        return None
    try:
        return json.load(open(p, encoding="utf-8"))
    except ValueError:
        return None


def _schreiben(key, name, daten):
    os.makedirs(os.path.join(LIB, "_" + key), exist_ok=True)
    json.dump(daten, open(pfad(key, name), "w", encoding="utf-8"), indent=0)


# ------------------------------------------------------------------ Double Dash
def mkdd_kurse(files, melde=print):
    """Course/*.arc -> strecken/_mkdd/kurse_bol/<arc>.bol (the .bol file of each course archive)"""
    import gc_nintendo
    out = pfad("mkdd", "kurse_bol")
    os.makedirs(out, exist_ok=True)
    n = 0
    for a in sorted(glob.glob(os.path.join(files, "Course", "*.arc"))):
        try:
            arc = gc_nintendo.rarc(open(a, "rb").read())
        except Exception:                                   # noqa: BLE001 - not a course archive
            continue
        name = next((k for k in arc if k.endswith(".bol")), None)
        if name:
            open(os.path.join(out, os.path.splitext(os.path.basename(a))[0] + ".bol"), "wb").write(arc[name])
            n += 1
    melde("  Double Dash: %d Kursdateien (.bol)" % n)


# ------------------------------------------------------------------ Adventure games: GVM archives
def _gvm(files):
    """top-level GVM / PRS files of the disc -> [(file, decompressed bytes)] in os.listdir order"""
    import prs
    for f in os.listdir(files):
        low = f.lower()
        p = os.path.join(files, f)
        if os.path.isdir(p):
            continue
        try:
            b = open(p, "rb").read()
            if low.endswith(".prs"):
                b = prs.prs_decompress(b)
        except Exception:                                   # noqa: BLE001
            continue
        if b[:4] == b"GVMH":
            yield f, b


def gvm_reihenfolge(key, files, melde=print):
    """texture names in GVM order per archive (first archive of a name wins, like library_index.texmap)"""
    import library_index
    r = {}
    for f, b in _gvm(files):
        stem = os.path.splitext(f)[0].lower()
        if stem in r:
            continue
        try:
            r[stem] = library_index.gvm_names(b)
        except Exception:                                   # noqa: BLE001
            continue
    _schreiben(key, "gvm_reihenfolge.json", r)
    melde("  %s: Texturreihenfolge von %d Archiven" % (key, len(r)))


def dolphin_sa2b(files, melde=print):
    """[[name, "<file>_<i>", dolphin name]] for every GVM texture (sorted file order, like hd_strecken)"""
    import dolphin_tex as dtx
    import hd_strecken
    import prs
    r = []
    for f in sorted(os.listdir(files)):
        low = f.lower()
        if not low.endswith((".prs", ".gvm")):
            continue
        try:
            b = open(os.path.join(files, f), "rb").read()
            if low.endswith(".prs"):
                b = prs.prs_decompress(b)
            if b[:4] != b"GVMH":
                continue
            for i, (nm, fmt, w, h, body, pal, mips) in enumerate(hd_strecken.gvm_raw(b)):
                try:
                    d = dtx.name(fmt, w, h, body, pal, mips).lower()
                except Exception:                           # noqa: BLE001
                    continue
                r.append([nm.lower(), "%s_%d" % (os.path.splitext(low)[0], i), d])
        except Exception:                                   # noqa: BLE001
            continue
    _schreiben("sa2b", "dolphin_namen.json", r)
    melde("  sa2b: %d Dolphin-Namen" % len(r))


def dolphin_txd(key, txd_dateien, melde=print):
    """[[name, dolphin name]] for every TXD texture with a block format (Heroes / Shadow)"""
    import dolphin_tex as dtx
    import gctex
    import hd_strecken
    r = []
    for f in txd_dateien:
        try:
            texs = gctex.read_txd_raw(f)
        except Exception:                                   # noqa: BLE001
            continue
        for t in texs:
            if t["fmt"] in dtx.BLOCKS:
                r.append([t["name"].lower(), hd_strecken.safe_name(t)])
    _schreiben(key, "dolphin_namen.json", r)
    melde("  %s: %d Dolphin-Namen" % (key, len(r)))


# ------------------------------------------------------------------ per game
def alles(key, files, melde=print):
    """everything later tools read from this game's disc; files = the unpacked "files" folder"""
    if key == "mkdd":
        mkdd_kurse(files, melde)
    elif key in ("sa2b", "sadx"):
        gvm_reihenfolge(key, files, melde)
        if key == "sa2b":
            dolphin_sa2b(files, melde)
    elif key == "heroes":
        dolphin_txd("heroes", sorted(glob.glob(os.path.join(files, "textures", "*.txd"))), melde)
    elif key == "shadow":
        dolphin_txd("shadow", sorted(glob.glob(os.path.join(ROOT, "work", "shadow_one", "**", "*.TXD"),
                                               recursive=True)), melde)


def main(a):
    if not a:
        print(__doc__)
        return
    key = a[0]
    files = a[1] if len(a) > 1 else os.path.join(ROOT, "work", "iso", key, "files")
    alles(key, files)


if __name__ == "__main__":
    main(sys.argv[1:])
