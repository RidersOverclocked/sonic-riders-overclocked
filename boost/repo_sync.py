"""Copies the publishable part of the project into the git repository folder.

    python boost/repo_sync.py [target folder]      (default: work/veroeffentlichung/git_repo in the project)

Only an explicit list of our own code goes in: BOOST, the editors, every tool BOOST reaches (also the readers of
other games and the build scripts recipes replay - user 2026-12-12), and the public repo texts prepared in
work/veroeffentlichung/repo (README, GETTING-STARTED, CREDITS, LICENSE, issue templates; English first).
Never copied: ROMs, extracted game files, strecken/ (tracks, library), musik/, work/ (except the repo texts),
local settings (boost/config.json, boost/python.txt), built exes, external programs (Dolphin, DolphinTool,
Node, Real-ESRGAN: found on the user's PC or chosen by the user, never bundled).
Files of the repository that are no longer in the list are removed there (below boost/ and tools/).
Check before publishing: python work/veroeffentlichung/paket_pruefen.py
"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TARGET = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "veroeffentlichung", "git_repo")

FILES = [
    "boost/boost.py", "boost/werkzeuge.py", "boost/cloud_ordner.py", "boost/convert.py", "boost/build_exe.py", "boost/exe_entry.py", "boost/repo_sync.py", "boost/version.py", "boost/dialoge.py",
    "boost/ui/index.html", "boost/ui/boost.png", "boost/ui/boostfs.js", "boost/ui/i18n.js",
    "boost/ui/modellnamen.js", "boost/launcher/boost.ico", "boost/launcher/BOOST.cs",
    "boost/launcher/icon_zeichnen.py", "boost/docs/WISSEN.md", "boost/docs/KNOWLEDGE.md",
    "boost/editoren/Baukasten.html", "boost/editoren/Bibliothek-Viewer.html",
    "boost/editoren/Karte-aus-Spiel.html", "boost/editoren/Musik-Editor.html",
    "boost/editoren/Strecken-Editor.html", "tools/strecke.js", "tools/adx.js", "tools/loopfind.js",
    "tools/musikproc.js", "tools/musik_formate.js", "tools/bilder/banner_overclocked_schrift.png",
    "tools/zelda64_namen.json", "tools/sfd_schwarz.m1v", "tools/import_module/LIESMICH.md",
    "tools/import_module/archive.py", "tools/import_module/brres.py", "tools/import_module/byaml.py",
    "tools/import_module/ctr.py", "tools/import_module/grezzo.py", "tools/import_module/gx_texturen.py",
    "tools/import_module/kcl_kmp.py", "tools/import_module/sega_riders.py", "tools/import_module/wiiu.py",
]
TOOLS = [  # every tools/*.py BOOST reaches: imports, job scripts, track build scripts, recipe steps (paket_pruefen.py)
    "abgeleitet", "adventure_library", "ausschnitt", "ausschnitt_kopie", "banner", "bauweg", "banner_schriftzug",
    "bauanleitung", "baukasten", "begrenzung", "build_data", "build_import", "build_mementos", "build_mkdd", "build_moonlit",
    "build_mystic", "build_oasis", "build_original_kopie", "build_overclocked", "build_sega", "build_set2",
    "build_set3", "build_storm", "build_sunset_neu", "build_toxic", "collision", "cpath", "cpk",
    "cpu_testlauf", "cup_emblem", "design_sunset", "design_tracks", "dolphin_cheat_air", "dolphin_steuerung",
    "dolphin_tex", "editor_schutz", "einstellungen", "export_level", "export_original", "export_seaside",
    "flaechen_kopie", "flug_messen", "flugkorrektur", "fortschritt", "future_codes", "gc_nintendo", "gcenc", "gcm", "gctex", "iso_fingerabdruck", "gno", "gno_append", "gno_cut",
    "gno_read", "gvm", "hd_alles", "hd_strecken", "hd_texturen", "hd_umgestaltet", "hedgehog", "herkunft",
    "heroes", "heroes_library", "import_modell", "import_riders", "importkette", "karte_aus_spiel",
    "kollision_kopie", "kollision_luecken", "kurslinie_kopie", "library_fremd", "library_index", "linie_reparieren", "lz4b",
    "menu_preview", "menu_variant", "menue_deutsch", "menue_korrektur", "minimap", "mkdd_bol", "model_library", "musik_rezept", "musik_spiele",
    "nachschlage", "ninja", "object_swap", "p5r", "pac4", "patches_us", "paths",
    "projconf", "prs", "rail_model", "rand_kopie", "rand_schleifen", "rel", "relfile", "render_preview", "rezept", "riders",
    "rides", "risse_finden", "rooftop_runde_linie", "rundenwechsel", "rwclump", "rwworld", "sacomp",
    "schilder_setzen", "schnellstart", "schnellwechsel", "schrein", "seaside_bridges", "sega_ce_kuerzen", "set2_extras", "sfd", "shadowgens",
    "sky_png", "spiele", "strecke_bauen", "strecke_check", "streckenbau", "streckenpruefung", "sunset_extras",
    "testfahrt", "verkleinern", "weltenteile", "zelda64", "zielplaetze",
]
FILES += ["tools/%s.py" % t for t in TOOLS]
FIGUREN = [  # tools/figuren/: the character build tool (analysis card, release 24.12.; own code + own number tables)
    "anker_pruefung", "auswahl_bilder", "auswahl_seite2", "ergebnisbild", "ersatzfigur", "figuren_bau", "figuren_ort",
    "figuren_plaetze", "figurplaetze", "fremdfigur", "funk_us", "kartensymbole", "koerper_tausch", "lis_paare",
    "mario_probe", "modell_bild", "ppc_mini", "quellen_skelett", "riders_figur", "stimmen", "super_bauen", "vorschau",
]
FIGUREN_TABELLEN = ["anker_index.json", "figuren_adressen.json", "plaetze_us.json"]   # numbers only (addresses, offsets, checksums)
FILES += ["tools/figuren/%s.py" % t for t in FIGUREN] + ["tools/figuren/%s" % t for t in FIGUREN_TABELLEN]
REPO_TEXTS = os.path.join(ROOT, "work", "veroeffentlichung", "repo")   # README.md, LICENSE, .github/ ... -> repo root


def main():
    os.makedirs(TARGET, exist_ok=True)
    n = 0
    for rel in FILES:
        src = os.path.join(ROOT, *rel.split("/"))
        if not os.path.exists(src):
            print("fehlt:", rel)
            continue
        dst = os.path.join(TARGET, *rel.split("/"))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        n += 1
    if os.path.isdir(REPO_TEXTS):
        for dp, _dn, fs in os.walk(REPO_TEXTS):
            for f in fs:
                src = os.path.join(dp, f)
                dst = os.path.join(TARGET, os.path.relpath(src, REPO_TEXTS))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
    # remove what is no longer part of BOOST (only below boost/ and tools/, never .git)
    want = {os.path.normcase(os.path.join(TARGET, *rel.split("/"))) for rel in FILES}
    gone = 0
    for sub in ("boost", "tools"):
        for dp, dn, fs in os.walk(os.path.join(TARGET, sub)):
            dn[:] = [d for d in dn if d != "__pycache__"]
            for f in fs:
                p = os.path.join(dp, f)
                if os.path.normcase(p) not in want:
                    os.remove(p)
                    gone += 1
    print("%d Dateien nach %s, %d entfernt" % (n, TARGET, gone))


if __name__ == "__main__":
    main()
