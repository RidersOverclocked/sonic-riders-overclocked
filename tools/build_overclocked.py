"""Builds the Overclocked ISO (paths: boost/config.json rom_us / out_us) from the US base copy.

Steps:
  1. build the banner (image + texts) from the US banner,
  2. patch modified files into a copy of the base ISO,
  3. apply code patches to main.dol (tools/patches_us.py),
  4. set game ID and internal name.

The game ID must differ from the original (GXEE8P) so Dolphin does not apply
the original game's cheats/patches/settings to the mod.
"""
import json
import os
import struct
import subprocess
import sys

sys.path.insert(0, os.path.dirname(__file__))
import gcm  # noqa: E402
import patches_us  # noqa: E402
import zielplaetze  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import projconf  # noqa: E402
BASE_ISO = projconf.get("rom_us", os.path.join(ROOT, "Spiele", "Sonic Riders (USA).iso"))
OUT_ISO = projconf.get("out_us", os.path.join(os.path.dirname(ROOT), "Sonic Riders Overclocked.iso"))
OUT_ISO = os.environ.get("OC_OUT_ISO") or OUT_ISO   # 2026-12-13: test builds (2x build check) without touching the user's ISO
GAME_ID = b"SRXE8P"
GAME_NAME = b"Sonic Riders Overclocked"
# --future: the same changes on top of SR Future 1.2 (user 2026-12-03: "auf Future porten ... als Riders
# Future Extended im GC Ordner", renamed 2026-12-09 to Overclocked). Future's _Main.rel is byte-identical to the US one; its own changes are
# Gecko codes run by a code handler built into its main.dol (list at 0x8021CFE0, none touches our sites)
FUTURE = "--future" in sys.argv
SCHNELL = "--schnell" in sys.argv          # quick swap for Dolphin (tools/schnellwechsel.py) instead of an ISO
HD = "--hd" in sys.argv                    # HD textures for Dolphin + 8x minimaps (BOOST box "hd_texturen", 2026-12-13:
                                           # optional, they took most of the build time)
# --nur 3-3[,2-5]: only these slots are exported again; every other slot keeps its last export as it is, even
# when the exporter changed (2026-12-09: test Toxic with the new ramps without rebuilding the other tracks)
NUR = set(sys.argv[sys.argv.index("--nur") + 1].split(",")) if "--nur" in sys.argv else None

BANNER_SRC = "extracted_us/files/opening.bnr"
BANNER_IMG = "work/banner/overclocked.png"
BANNER_OUT = "work/banner_us/opening.bnr"
BANNER_TEXT = {
    "short": "SONIC RIDERS OVERCLOCKED",
    "long": "SONIC RIDERS OVERCLOCKED",
    "maker": projconf.get("banner_maker", "BOOST"),        # disc banner "maker" line (boost/config.json)
    "long_maker": projconf.get("banner_maker", "BOOST"),
    "desc": "Sonic Riders Overclocked - Custom Tracks, Custom Riders",     # user 15.12. English; 17.12. text
}

REL_SRC = "extracted_us/files/_Main.rel"
REL_OUT = "work/us/_Main_patched.rel"
DOL_SRC = "extracted_us/sys/main.dol"
DOL_OUT = "work/us/main_patched.dol"
if FUTURE:
    BASE_ISO = projconf.get("rom_future", os.path.join(ROOT, "Spiele", "SR-Future 1.2.iso"))
    OUT_ISO = projconf.get("out_future", os.path.join(os.path.dirname(ROOT), "Overclocked auf Riders Future.iso"))
    GAME_ID = b"SRXF8P"
    GAME_NAME = b"Overclocked auf Riders Future"
    BANNER_SRC = "work/future/files/opening.bnr"
    BANNER_OUT = "work/banner_future/opening.bnr"
    BANNER_TEXT = dict(BANNER_TEXT, short="FUTURE + OVERCLOCKED", long="RIDERS FUTURE + OVERCLOCKED",
                       desc="Riders Future Overclocked - New Custom Tracks")
    REL_SRC, REL_OUT = "work/future/_Main.rel", "work/future/_Main_patched.rel"
    DOL_SRC, DOL_OUT = "work/future/main.dol", "work/future/main_patched.dol"

# iso path -> local file (relative to ROOT). Paths not on the disc are added.
REPLACEMENTS = {
    # stage archives of the track slots (strecken/zielplaetze.json) are added by stage_files()
    "_Main.rel": REL_OUT,
    "sys/main.dol": DOL_OUT,
    "opening.bnr": BANNER_OUT,
}
if FUTURE:                                           # Future's second code list, code 796 skips <region>CMN for our slots
    import future_codes
    REPLACEMENTS["codes"] = os.path.relpath(future_codes.build(BASE_ISO, os.path.join(ROOT, "work", "future", "codes")), ROOT)


def r(p):
    return os.path.join(ROOT, p)


# Videos (tools/sfd.py, contents checked on stills 2026-12-02): TITLE_G = anime intro (kept,
# re-encoded smaller); OPENING / STORY / ENDING = story mode CG, TUTO_G_E = tutorial, MENU01-06
# = gameplay demos on the title screen -> 1 s black placeholders (the files stay on the disc,
# so nothing that still opens them can fail).
# TITLE_G unchanged from the receiver's own ROM (user 2026-12-13: "Da die ISO größer sein darf, müssen wir das doch
# nicht kürzen oder?" - an oversized ISO loads, 10.x / 03.12.: M16L at 1547 MB ran on the GameCube) -> the ISO build
# needs no ffmpeg at all; the placeholders come from sfd.stub without ffmpeg
VIDEOS = {"TITLE_G.SFD": ("original",), "OPENING.SFD": ("stub",), "STORY.SFD": ("stub",),
          "ENDING.SFD": ("stub",), "TUTO_G_E.SFD": ("stub",),
          **{"MENU%02d.SFD" % i: ("stub",) for i in range(1, 7)}}


def build_videos():
    """-> {iso name: local file}; encoded once into work/us/video (delete a file to redo it)"""
    import sfd
    out = {}
    ff = None                                        # 13.12.: no re-encoding any more (TITLE_G stays the original)
    for name, how in VIDEOS.items():
        if how[0] == "original":
            out[name] = "extracted_us/files/" + name
            continue
        dst = r("work/us/video/" + name)
        marke = dst + ".platzhalter"                 # placeholder made for lack of ffmpeg -> redo once ffmpeg is found
        if how[0] == "shrink" and ff and os.path.exists(marke):
            os.remove(marke)
            if os.path.exists(dst):
                os.replace(dst, dst + ".alt")
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if how[0] == "shrink" and ff:
                sfd.shrink(r("extracted_us/files/" + name), dst, how[1])
            elif how[0] == "shrink":
                print("Hinweis: ffmpeg wurde nicht gefunden – Titelvideo bleibt Platzhalter (schwarzes Bild). "
                      "ffmpeg.exe in boost/config.json unter \"ffmpeg\" eintragen, dann wird es beim nächsten Bau verkleinert.")
                sfd.stub(r("extracted_us/files/" + name), dst)
                open(marke, "w").close()
            else:
                sfd.stub(r("extracted_us/files/" + name), dst)
        out[name] = "work/us/video/" + name
    return out


def make_banner_image():
    """work/banner/overclocked.png from the receiver's own ROM: the original logo (opening.bnr), made smaller
    and moved up, above our own "OVERCLOCKED" lettering (tools/bilder/banner_overclocked_schrift.png, drawn by tools/banner_schriftzug.py)"""
    import banner
    from PIL import Image
    logo = banner.decode(open(r(BANNER_SRC), "rb").read()).convert("RGBA").resize((66, 22), Image.LANCZOS)
    img = Image.new("RGBA", (96, 32), (0, 0, 0, 0))
    img.paste(logo, (15, 0))
    schrift = Image.open(r("tools/bilder/banner_overclocked_schrift.png")).convert("RGBA")
    img.alpha_composite(schrift, (0, 22))
    os.makedirs(os.path.dirname(r(BANNER_IMG)), exist_ok=True)
    img.save(r(BANNER_IMG))
    print("Banner aus dem eigenen ROM erzeugt:", BANNER_IMG)


def build_banner():
    if not os.path.exists(r(BANNER_IMG)):
        make_banner_image()
    args = projconf.python_cmd() + [r("tools/banner.py"), "build", r(BANNER_SRC), r(BANNER_IMG), r(BANNER_OUT)]
    for k, v in BANNER_TEXT.items():
        args += [f"--{k}", v]
    os.makedirs(os.path.dirname(r(BANNER_OUT)), exist_ok=True)
    subprocess.run(args, check=True)


def musik_ordner():
    """folder of the ADX files: musik/, or with MUSIK_JSON the folder of that JSON (19.12.: test ISO with the release
    music from work/tutorial/projekt/musik - same names as the personal songs in musik/, so musik/ must not be read)"""
    j = os.environ.get("MUSIK_JSON")
    return os.path.dirname(os.path.abspath(j)) if j else r("musik")


def music_slots():
    """Songs from musik/musik.json (written by Musik-Editor.html) -> {slot: iso file name}.
    The same song on several slots (song library of the Musik-Editor, 2026-12-12: every slot keeps its own copy
    M<key><d>.ADX) goes onto the disc only once: slots whose files have the same bytes all get the file name of
    the first of them. The game's music table holds one name pointer per slot (patches_us._music_data), and
    ADXT_StartFname only takes a name, so several slots may name the same file. The bytes decide, not
    slot.lied (the same song with another cut is another file; a copied file without slot.lied is the same)."""
    cfg_path = os.environ.get("MUSIK_JSON") or r("musik/musik.json")   # MUSIK_JSON: test assignment, files from its own folder
    if not os.path.exists(cfg_path):
        return {}
    import json, hashlib
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    out, seen, saved, shared = {}, {}, 0, 0
    for slot, s in sorted(cfg.get("slots", {}).items()):
        path = os.path.join(musik_ordner(), s["file"])
        if not os.path.exists(path):
            print(f"warning: {slot}: {s['file']} missing in musik/ - slot skipped")
            continue
        size = os.path.getsize(path)
        key = (size, hashlib.sha1(open(path, "rb").read()).hexdigest())
        if key in seen:
            out[slot] = seen[key]
            saved += size
            shared += 1
        else:
            seen[key] = out[slot] = s["file"]
    print(f"music: {len(out)} songs from musik/musik.json, {len(set(out.values()))} files on the disc"
          + (f" ({shared} slots share a file, {saved / 1e6:.1f} MB saved)" if shared else ""))
    return out


# Section tracks (Mario Kart style): stage -> course distances at which a "lap"
# is counted (applies to the stage's variant "<n>X").
# Prototype: Metal City variant, one physical lap (2741.6 units) = 3 sections.
SECTIONS = {1: [914.0, 1828.0]}


# Path rides ("Pfadfahrt", tools/rides.py): stage -> (source archive base, rides).
# The player is carried along the path by the game's centipede-ride routine.
# Test on the Metal City variant: about 80 units after the start line a hump
# 50 units high over the street, landing ~190 units further on.
import rides as rides_mod  # noqa: E402
RIDES = {
    1: ("extracted_us/files/1", [
        {"trigger": [-48.9, -25.0, -81.0], "radius": 14.0,
         "points": rides_mod.arc([-48.9, -23.0, -81.0], [-48.9, -42.0, 106.0], 50.0)},
    ]),
}


# Track slots (region / variant / name) come from strecken/zielplaetze.json, set in the
# Strecken-Editor (tools/zielplaetze.py). A slot is exported as soon as its route has at
# least 3 points; until then the slot keeps its previous content.
SEASIDE_RIDES = False                       # test switch, see build_rides()


_EDITED = None


def edited_originals():
    """original tracks edited in the Strecken-Editor (strecken/original_NN_*, objects or rails
    differ from the game) without an entry in zielplaetze.json: back onto their own slot"""
    global _EDITED
    if FUTURE:                                       # Future's own (changed) original stages stay as they are
        return []
    if _EDITED is None:
        import json
        import export_original
        taken = {(r_, v) for r_, v, *_x in zielplaetze.slots()}
        _EDITED = []
        cache_p = r("work/us/originale_bearbeitet.json")         # route.json unchanged -> same answer
        cache = json.load(open(cache_p)) if os.path.exists(cache_p) else {}
        code = os.stat(export_original.__file__)
        for d in sorted(os.listdir(r("strecken"))):
            if not d.startswith("original_"):
                continue
            rp = r(f"strecken/{d}/route.json")
            st = json.load(open(rp)).get("original")
            region, variant = (st, 1) if st <= 8 else (st - 8, 2)
            if (region, variant) in taken:
                continue
            key = "%d|%d|%d|%d" % (os.path.getsize(rp), int(os.path.getmtime(rp)), code.st_size, int(code.st_mtime))
            if cache.get(d, [None])[0] != key:
                cache[d] = [key, export_original.is_edited(r("strecken/" + d), st)]
            if cache[d][1]:
                _EDITED.append((region, variant, d, zielplaetze.REGIONS[region - 1][variant]))
        os.makedirs(os.path.dirname(cache_p), exist_ok=True)
        json.dump(cache, open(cache_p, "w"))
    return _EDITED


# "Weg 2" step 7 (2026-12-12): a copy may go on slot X/Y/Z of its own region (same stage code) and on X/Y/Z of
# another region (stage code of that region with the copied archives). Game test 2026-12-12: Metal City under
# the Splash Canyon stage code (slot 2-1): CPU lap 52 s like the original, sky / objects / start of Metal City
# (WISSEN 10.29). False = only the own region.
KOPIE_FREMDE_STUFE = True


def kopie_stufe(track):
    """stage of a copied original track (strecken/kopie_*, "Weg 2", WISSEN 10.20/10.22), else None"""
    import json
    if not track.startswith("kopie_"):
        return None
    try:
        return int(json.load(open(r(f"strecken/{track}/route.json"), encoding="utf-8"))["basis_original"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def built_slots():
    """[(region, variant, track, name, archive)] the game can offer (variant <= GAME_MAX_SETS)"""
    out = []
    for region, variant, track, name in sorted(zielplaetze.slots() + edited_originals()):
        if variant > zielplaetze.GAME_MAX_SETS:
            print(f"Hinweis: {track} auf Variante {variant} – das Kursmenü kann bisher nur "
                  f"{zielplaetze.GAME_MAX_SETS} Einträge, Platz übersprungen")
            continue
        if track.startswith("kopie_"):
            ks = kopie_stufe(track)
            if ks is None:
                print(f"Hinweis: {track} hat kein basis_original in route.json, Platz {region}-{variant} übersprungen")
                continue
            hier = zielplaetze.stage_of(region, variant)
            if variant <= 2 and hier != ks:            # slots 1/2 belong to the originals of the region
                print(f"Hinweis: {track} (Kopie von Stufe {ks}) darf auf Platz 1/2 nur auf ihren Stammplatz, "
                      f"Platz {region}-{variant} übersprungen")
                continue
            if hier != ks and not KOPIE_FREMDE_STUFE:   # step 7: other region = stage code of stage <hier>
                print(f"Hinweis: {track} (Kopie von Stufe {ks}) auf Platz {region}-{variant} läuft mit dem "
                      f"Stufencode von Stufe {hier} – noch nicht freigegeben (KOPIE_FREMDE_STUFE), übersprungen")
                continue
        out.append((region, variant, track, name, zielplaetze.archive_name(region, variant)))
    return out


def stage_files():
    """iso file -> local file for every built slot (single, 2 player 'M', 3-4 player 'V')"""
    return {arc + sfx: f"work/us/stages/{arc}{sfx}" for *_x, arc in built_slots() for sfx in ("", "M", "V")}


# laptop 24.12. (every quick swap exported all 16 tracks): the export itself writes these files into the track folder
# (editor views) and test drives land in testfahrten/ - they are no export input, so they stay out of the cache key
CACHE_OHNE = {"weltenteile.json", "spielkollision.bin", "spielkollision.json", "begrenzung.json"}
CACHE_OHNE_ORDNER = {"testfahrten"}


def cached_export(src, base, out, loop=False, fest=False):
    """export_seaside.export, skipped when nothing changed since the last export of this slot
    (track folder, base stage, exporter code): BOOST's quick swap only re-exports edited tracks"""
    import hashlib
    import json
    import export_seaside
    h = hashlib.sha1()
    parts = [base + sfx for sfx in ("", "M", "V")] + [os.path.join(os.path.dirname(__file__), f) for f in ("export_seaside.py", "collision.py", "gno.py", "paths.py", "weltenteile.py", "rides.py", "rundenwechsel.py")]
    for dp, dn, fs in os.walk(src):
        if ".versionen" in dp:
            continue
        if os.path.normpath(dp) == os.path.normpath(src):
            dn[:] = [d for d in dn if d not in CACHE_OHNE_ORDNER]
            fs = [f for f in fs if f not in CACHE_OHNE]
        parts += [os.path.join(dp, f) for f in sorted(fs)]
    for p in parts:
        if os.path.exists(p):
            st = os.stat(p)
            h.update(("%s|%d|%d;" % (os.path.relpath(p, ROOT), st.st_size, int(st.st_mtime))).encode())
    h.update(b"loop" if loop else b"sect")
    for v in ("KI_LINIE_NEU", "KI_ABZWEIGE", "KI_LINIE_AUS", "OC_WELTENTEILE_AUS", "OC_NETZE_ZELLEN"):   # exporter switches (AI tests): own cache key
        if os.environ.get(v):
            h.update(("%s=%s;" % (v, os.environ[v])).encode())
    key, cache = h.hexdigest(), out + ".boost.json"
    if os.path.exists(cache) and all(os.path.exists(out + sfx) for sfx in ("", "M", "V")):
        c = json.load(open(cache))
        if fest:
            print("  --nur: alter Export übernommen:", os.path.basename(out))
            return c["info"]
        if c.get("key") == key:
            print("  unverändert, Export übernommen:", os.path.basename(out))
            return c["info"]
        print("  Strecke oder Exporter geändert, Export neu:", os.path.basename(out))
    info = export_seaside.export(src=src, base=base, out=out, loop=loop)
    json.dump({"key": key, "info": info}, open(cache, "w"))
    return info


def build_rides():
    """Writes the stage archives of all track slots -> {stage: ride trigger tuples}.
    Seaside Hill (section track: stone walkways, then exported with sections) and the
    Baukasten lap tracks; slots from strecken/zielplaetze.json."""
    import json
    import export_seaside
    out = {}
    import fortschritt                       # laptop test 13.12.: progress per slot (exports take minutes there)
    _slots = built_slots()
    _z = fortschritt.Zaehler("Strecken exportieren", len(_slots), "Plätze", alle=0.0, einruecken="  ")
    for _i, (region, variant, track, name, arc) in enumerate(_slots):
        _z.weiter(auf=_i, zusatz="jetzt %d-%d %s" % (region, variant, name))      # done so far, then the current one
        st = zielplaetze.stage_of(region, variant)
        base = r(f"extracted_us/files/{st}")
        k = region + 8 * (variant - 3) if variant >= 3 else 100 + region   # slot index (patches_us), 100+: not a variant
        if track.startswith("kopie_"):                 # copied original ("Weg 2"): original archives as base
            import build_original_kopie
            build_original_kopie.bauen(r("strecken/" + track), arc)
            print(f"{name}: {track} -> {arc} (Kopie von Stufe {st})")
            continue
        if track.startswith("original_"):              # original map kept, editor changes written in
            import json
            import export_original
            orig = json.load(open(r(f"strecken/{track}/route.json")))["original"]
            export_original.export(r("strecken/" + track), arc, orig)
            continue
        if track == "seaside_hill":
            try:                                # local special case of one track (not part of BOOST)
                import seaside_bridges
                seaside_bridges.build()         # stone pillar walkways over every gap (no rides needed)
            except ImportError:
                pass
            info = export_seaside.export(src=r("strecken/seaside_hill_br"), base=base, out=r(f"work/us/stages/{arc}"))
            SECTIONS[k] = info["sections"]
            # TEST (2026-12-01): Seaside Hill without path rides - does the map stay visible?
            if info["rides"] and SEASIDE_RIDES:
                out[k] = info["rides"]
            print(f"{name}: {track} -> {arc} (Abschnitte)")
            continue
        src = "strecken/" + track
        _fest = NUR is not None and "%d-%d" % (region, variant) not in NUR
        rp = r(src + "/route.json")
        pts = json.load(open(rp)).get("points", []) if os.path.exists(rp) else []
        if len(pts) < 3 or not os.path.exists(r(src + "/level.bin")):
            print(f"{name}: {track} hat noch keine Route - {arc} bleibt unverändert")
            continue
        if json.load(open(rp)).get("abschnitte"):
            # section track (open route, e.g. the SEGA mix): no lap, a goal call at each section end
            info = cached_export(r(src), base, r(f"work/us/stages/{arc}"), fest=_fest)
            SECTIONS[k] = info["sections"]
            RIDES.pop(k, None)
            if info["rides"]:
                out[k] = info["rides"]
            print(f"{name}: {track} -> {arc} (Abschnitte {[round(x) for x in info['sections']]})")
            continue
        li = cached_export(r(src), base, r(f"work/us/stages/{arc}"), loop=True, fest=_fest)
        SECTIONS.pop(k, None)
        RIDES.pop(k, None)
        if li["rides"]:
            out[k] = li["rides"]
        print(f"{name}: {track} -> {arc}, {li['length']:.0f} Einheiten pro Runde")
    _z.fertig()
    for st, (src, rides) in RIDES.items():
        for suffix in ("", "M", "V"):
            trig = rides_mod.add_rides(r(src + suffix), r(f"work/us/stages/{st}X{suffix}"), rides)
        out[st] = trig
        print(f"rides: stage {st}X, {len(trig)} ride(s), path ids {[t[4] for t in trig]}")
    return out


# Stages whose variant is offered as third entry in the course type menu
# (art from tools/menu_variant.py). Other variants: hold Z while loading.
MENU_STAGES = (1, 2, 3, 4, 5, 6, 7, 8)       # all regions (unbuilt ones load the hero stage)


def variant_stages():
    """{1: regions with an "<n>X" archive, 2: "<n>Y", 3: "<n>Z"} (track slots 3 / 4 / 5), plus the
    Metal City ride test (RIDES) while stage 1 has no slot of its own."""
    out = {m: set() for m in (1, 2, 3)}
    for region, variant, *_x in built_slots():
        if 3 <= variant <= 5:
            out[variant - 2].add(region)
    out[1] |= {s for s in RIDES if s <= 8}
    return {m: sorted(v) for m, v in out.items()}


def kill_heights():
    """{(region, variant 1-3): kill height} of the own tracks on slots 3-5 (2026-12-09, CPU test run): the game
    resets riders below a per-stage height (-500, Metal City -120); own tracks get 150 below their lowest floor,
    never higher than -500 (patches_us.KILL_*)"""
    import numpy as np
    out = {}
    for region, variant, track, *_x in built_slots():
        if not 3 <= variant <= 5:
            continue
        d = r(os.path.join("strecken", track))
        y = None
        try:
            sc = float(json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))["scale"])
            if os.path.exists(os.path.join(d, "spielkollision.bin")):
                n = json.load(open(os.path.join(d, "spielkollision.json")))["anzahl"]
                a = np.fromfile(os.path.join(d, "spielkollision.bin"), "<f4").reshape(-1, 3, 3)[:n[0] + n[1]]
            else:
                b = open(os.path.join(d, "level.bin"), "rb").read()
                k = len(b) // 76
                a = np.frombuffer(b[:36 * k], "<f4").reshape(k, 3, 3)
            y = float(a[:, :, 1].min()) / sc
        except (OSError, ValueError, KeyError):
            pass
        h = patches_us.KILL_DEFAULT if y is None else min(patches_us.KILL_DEFAULT, y - 150.0)
        try:
            # track on a game place with a sea (karte_aus_spiel, e.g. Windfall): whoever falls into the sea is
            # put back at once instead of sinking 800 units past the cliffs (CPU test 2026-12-09)
            q = json.load(open(os.path.join(d, "spiel_quelle.json"), encoding="utf-8"))
            if q.get("wasser") is not None and y is not None:
                h = round(float(q["wasser"]) / sc - 40.0, 1)
        except (OSError, ValueError):
            pass
        out[(region, variant - 2)] = round(h, 1)
    return out


MINIMAP = {}     # minimap.build(): files, table, HD images (filled in __main__)


# Mementos lane switch (WISSEN 10.28): the exporter writes 0x67 + 0x6C for route "rundenwechsel" (tools/rundenwechsel.py),
# these slots keep DrawMap07 and draw map 1 from the start (patches_us MAPIDX). Dolphin test 12.12.: loads, lane 1 at
# the countdown, switch 1 -> 2 seen. False = back to the swap - then route "rundenwechsel" must go too (no 0xA7 map).
RUNDENWECHSEL_BEREIT = True


def map_keep():
    """{(region, variant 1-3)} of variant slots whose track has a lap lane switch (route "rundenwechsel", Mementos):
    they keep their region's own draw task instead of patches_us.MAP_REGION_SWAP (WISSEN 10.28)"""
    import json
    out = set()
    if not RUNDENWECHSEL_BEREIT:
        return out
    for region, variant, track, _n, _a in built_slots():
        if variant < 3 or region not in patches_us.MAP_REGION_SWAP:
            continue
        rp = r(f"strecken/{track}/route.json")
        try:
            if json.load(open(rp, encoding="utf-8")).get("rundenwechsel"):
                out.add((region, variant - 2))
        except (OSError, ValueError):
            pass
    return out


def kurstexte():
    """course menu texts (2026-12-15): ({slot index: text}, font folder, languages). The text belongs to the track:
    "beschreibung" in strecken/<track>/route.json of the track on the slot (zielplaetze.json); none -> no text."""
    out = {}
    for region, variant, track, _name in zielplaetze.slots():
        if not 3 <= variant <= min(5, zielplaetze.GAME_MAX_SETS):
            continue
        try:
            t = (json.load(open(r(os.path.join("strecken", track, "route.json")), encoding="utf-8")).get("beschreibung") or "").strip()
        except (OSError, ValueError):
            t = ""
        if t:
            out[(variant - 3) * 8 + region - 1] = t
    if FUTURE:
        fonts = r("work/future/files") if os.path.exists(r("work/future/files/TSGME")) else r("extracted_us/files")
        return out, fonts, "E"
    return out, r("extracted_us/files"), "JEFGSI"


def _figuren_mod():
    """figuren_bau: tools/figuren (package, 16.12.), else the analysis card's working copy; None -> build unchanged"""
    d = next((x for x in (r(os.path.join("tools", "figuren")), r(os.path.join("work", "spielfunktionen", "figuren")))
              if os.path.exists(os.path.join(x, "figuren_bau.py"))), None)
    if not d:
        return None
    if d not in sys.path:
        sys.path.insert(0, d)
    import figuren_bau
    return figuren_bau


def _figuren_rel(rel):
    """US only: new characters into the REL; any error -> REL without them (release fallback, OC_FIGUREN=0 = off)"""
    try:
        fb = _figuren_mod()
        return fb.rel(ROOT, rel, r("extracted_us/files")) if fb else rel
    except Exception as e:                           # noqa: BLE001
        print("[Figuren] FEHLER, Bau ohne neue Figuren:", e)
        _FIG_FEHLER.append(e)
        return rel


def _figuren_dateien(files):
    if _FIG_FEHLER:                                  # REL without characters -> no character files either
        return {}
    try:
        fb = _figuren_mod()
        return fb.dateien(ROOT, r("extracted_us/files"),
                          menue={k: r(v) for k, v in files.items() if k.startswith("TSGM")}) if fb else {}
    except Exception as e:                           # noqa: BLE001
        raise SystemExit("[Figuren] Dateien fehlgeschlagen (%s) - Bau abgebrochen, mit OC_FIGUREN=0 ohne Figuren bauen" % e)


_FIG_FEHLER = []


def build_code(slots, rides=None):
    extra = dict(lang=False, main_menu=None) if FUTURE else {}     # Future: English only, its own main menu
    if not FUTURE:                                   # settings menu (story entry of the main menu, 2026-12-06)
        extra["settings"] = (r("extracted_us/files"), "JEFGSI")
    if MINIMAP:
        extra["minimaps"] = MINIMAP["table"]
    extra["kurstexte"] = kurstexte()
    extra["pfadkamera"] = os.environ.get("OC_PFADKAMERA") == "1"     # test only (2026-12-15), off in real builds
    extra["leistung"] = os.environ.get("OC_LEISTUNG", "1") == "1"     # code always in, setting off by default (15.12.)
    extra["kill_heights"] = kill_heights()
    if not FUTURE:                                   # 16.12. user: no cheering crowd on Hyrule (5-4 = stage 5 variant Y)
        extra["publikum_aus"] = (2,)
    extra["map_keep"] = map_keep()
    if extra["map_keep"]:
        print("Kartentausch aus (eigene Zeichenroutine der Region):", ", ".join("%d-%d" % (r_, v + 2) for r_, v in sorted(extra["map_keep"])))
    print("Todeshöhen eigener Strecken:", ", ".join("%d-%d %.0f" % (st, v + 2, h) for (st, v), h in sorted(extra["kill_heights"].items())))
    dol_p, rel_p = patches_us.build_patches(slots, variant_stages(), SECTIONS, rides, MENU_STAGES,
                                            menu_entries=zielplaetze.GAME_MAX_SETS, **extra)
    rel = patches_us.apply_rel_patches(open(r(REL_SRC), "rb").read(), rel_p)
    if not FUTURE:                                   # new character slots 17-31 (figuren/plaetze.json, 16.12.)
        rel = _figuren_rel(rel)
    dol = patches_us.apply_dol_patches(open(r(DOL_SRC), "rb").read(), dol_p)
    os.makedirs(os.path.dirname(r(REL_OUT)), exist_ok=True)
    open(r(REL_OUT), "wb").write(rel)
    open(r(DOL_OUT), "wb").write(dol)
    print("_Main.rel patched:", ", ".join(rel_p), "| main.dol patched:", ", ".join(dol_p),
          "| variants:", variant_stages())


class _Uhr:
    """build time per step (user 2026-12-13: measure before / after the minimap cache and optional HD)"""
    def __init__(self):
        import time
        self.t0 = self.t = time.time()
        self.teile = []

    def __call__(self, name):
        import time
        now = time.time()
        self.teile.append((name, now - self.t))
        self.t = now

    def bericht(self):
        import time
        print("Bauzeit: " + ", ".join("%s %.0f s" % (n, d) for n, d in self.teile)
              + " | gesamt %.0f s" % (time.time() - self.t0))


if __name__ == "__main__":
    import fortschritt                               # numbered steps, % and signs of life (laptop test 13.12.)
    schritt = fortschritt.Schritte("Schnellwechsel" if SCHNELL else "ISO bauen", 7 + bool(HD))
    uhr = _Uhr()
    import minimap                                   # course minimaps of the third tracks (<r>XTE / <r>XTJ)
    with schritt("Minikarten"):
        MINIMAP["files"], MINIMAP["table"], MINIMAP["hd"] = minimap.build(hd=HD)
    uhr("Minikarten")
    with schritt("Banner und Musik"):
        build_banner()
        slots = music_slots()
    with schritt("Strecken exportieren"):
        _rides = build_rides()
    uhr("Export")
    with schritt("Spielcode (Patches)"):
        build_code(slots, _rides)
    uhr("Code")
    files = dict(REPLACEMENTS)
    files.update(stage_files())
    with schritt("Videos"):
        if not FUTURE:                               # Future already removed / replaced the videos
            files.update(build_videos())
    uhr("Videos")
    files.update({f"{st}X{sfx}": f"work/us/stages/{st}X{sfx}" for st in RIDES for sfx in ("", "M", "V")})   # ride test
    import menu_variant
    with schritt("Menü"):
        if FUTURE:
            files.update(menu_variant.build(src_dir=r("work/future/files"), out_dir=r("work/future/menu"), langs="E"))
        else:
            files.update(menu_variant.build(settings=True))
            files.update(_figuren_dateien(files))
            import menue_korrektur                   # 1.0.1: typo "S-R Exterme Gear" (TSC) + German graphics (GTSG/TSGMG/TSEXG)
            files.update(menue_korrektur.einbauen(files, ROOT, r("work/us/menue_korrektur")))
    files.update({name: os.path.join(musik_ordner(), name) for name in slots.values()})
    files.update(MINIMAP["files"])
    uhr("Menü")
    _packen = schritt("Dateien in den Schnellordner" if SCHNELL else "ISO schreiben")
    _packen.__enter__()
    if SCHNELL:                                      # quick swap: extracted folder for Dolphin, no ISO
        import schnellwechsel
        folder = r("work/schnell/" + ("future" if FUTURE else "us"))
        schnellwechsel.ensure_base(BASE_ISO, folder)
        schnellwechsel.apply({k: r(v) for k, v in files.items()}, folder, GAME_ID, GAME_NAME)
        print("schnell", schnellwechsel.dolphin_target(folder), GAME_ID.decode())
        if FUTURE:                                   # FST that Dolphin builds from the folder (12 bytes per entry + names)
            _n, _names = 1, 0
            for _dp, _dn, _fn in os.walk(os.path.join(folder, "files")):
                for _x in _dn + _fn:
                    _n, _names = _n + 1, _names + len(_x.encode("shift_jis", "replace")) + 1
            print("Future: Platz über dem Mod-Code %d Bytes" % patches_us.future_fst_check(12 * _n + _names + 1))
    else:
        gcm.patch(BASE_ISO, OUT_ISO, {k: r(v) for k, v in files.items()})
        with open(OUT_ISO, "r+b") as f:
            f.seek(0)
            f.write(GAME_ID)
            f.seek(0x20)
            f.write(GAME_NAME + b"\0" * (0x40 - len(GAME_NAME)))
        print("built", OUT_ISO, GAME_ID.decode())
        if FUTURE:                                   # FST size of the written ISO (header 0x428)
            with open(OUT_ISO, "rb") as f:
                f.seek(0x428)
                print("Future: Platz über dem Mod-Code %d Bytes"
                      % patches_us.future_fst_check(struct.unpack(">I", f.read(4))[0]))
    _packen.__exit__(None, None, None)
    uhr("Packen")
    if not HD:
        print("HD-Texturen nicht erzeugt (Kästchen in BOOST)")
    else:
        _hd = schritt("HD-Texturen")
        _hd.__enter__()
        try:                                         # HD course images for Dolphin (stay in sync with the menu art)
            import hd_texturen
            own = hd_texturen.build()
            for dname, img in MINIMAP["hd"]:        # minimaps and stage names in HD
                img.save(os.path.join(own, dname + ".png"))
        except (Exception, SystemExit) as e:
            print("HD-Texturen übersprungen:", e)
        _hd.__exit__(None, None, None)
        uhr("HD")
    print("%s – fertig (100 %%)" % schritt.titel, flush=True)
    uhr.bericht()
