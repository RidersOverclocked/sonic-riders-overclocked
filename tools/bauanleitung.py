"""Track recipes instead of game files (BOOST package 2, 2026-12-05).

A track folder holds own work (route.json, bauplan.json, nachschritte.json, generated meshes) and
files made from game data (level.bin, tex/, sky.png, ...). A recipe (*.boost, a zip) carries ONLY
the own work plus a list of the library / ROM files it needs, each with its SHA1. The receiver
rebuilds the track from his own library; the result is checked against the SHA1 of the sender's
level.bin.

    python tools/bauanleitung.py export <track> [ziel.boost]
    python tools/bauanleitung.py import <datei.boost> [neuer_ordnername]
    python tools/bauanleitung.py pruefen <datei.boost>        needs / present / missing
    python tools/bauanleitung.py status <track>               can it be saved? (art, reason)
    python tools/bauanleitung.py alle [ordner]                every track on a menu slot (user 13.12.)

Kinds ("art", 13.12., plan "jede Strecke als Bauanleitung"): "baukasten" (bauplan.json, VERSION 3, below) and
"import" (VERSION 4): a build script of the fixed list BAUWEGE (tools/bauweg.py call bauen(name, ziel, eingaben))
rebuilds the track from the receiver's library; the recipe carries only the inputs EINGABEN. Test build twice in
a scratch folder, the result must equal the sender's track and itself.

How the needed files are found: a test build (baukasten.bake + the recorded steps after baking,
tools/rezept.py) in a scratch folder with every file read recorded. Files read from the library
or the ROM are references; files read from the track folder are own inputs. The export stops if
  * the test build does not give the same level.bin (bit for bit) - the recipe would be wrong,
  * an own file is byte-identical to a library / ROM file (game data in disguise),
  * a mesh holds foreign triangles without provenance (tools/herkunft.py) - unknown origin.
Foreign triangles WITH provenance are emptied (positions 0, uv/colour too where they come from the
source); the import rebuilds them from the receiver's library.
"""
import builtins
import hashlib
import io
import json
import os
import shutil
import sys
import time
import zipfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abgeleitet  # noqa: E402
import baukasten as bk  # noqa: E402
import herkunft  # noqa: E402
import fortschritt  # noqa: E402
import rezept  # noqa: E402
import spiele  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIB = os.path.abspath(bk.LIB)
FORMAT, VERSION = "boost-strecke", 4   # 2: derived images as steps ("abgeleitet"); 3: own models ("eigene_bibliothek");
VERSION_BAUKASTEN = 3                  # 4: "art" import (build script). Baukasten recipes stay 3, older BOOSTs read them
MANIFEST = "strecke.boost.json"
EIGENE_JSON = ("route.json", "bauplan.json", "nachschritte.json")
PROBE = "_bauanleitung_probe"
EIGEN = PROBE + "_%d" % os.getpid()      # own scratch folders per process: two exports at the same time (13.12.: save-all
                                         # run + a single export elsewhere) must not delete each other's test builds


def boost_version():
    """BOOST's version number from boost/version.py (one place), for "erstellt_mit" in the manifest"""
    try:
        g = {}
        exec(open(os.path.join(ROOT, "boost", "version.py"), encoding="utf-8").read(), g)
        return g.get("VERSION", "?")
    except OSError:
        return "?"


def rom_files():
    return os.path.abspath(os.environ.get("BOOST_ROM_FILES") or os.path.join(ROOT, "extracted_us", "files"))


def sha1_file(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def _under(p, root):
    p, root = _norm(p), _norm(root)
    return p == root or p.startswith(root + os.sep)


# ------------------------------------------------------------------ test build with file tracking
class _Spur:
    """records every file opened while active: reads (that were not written before) and writes"""
    def __init__(self):
        self.gelesen, self.geschrieben = [], set()

    def __enter__(self):
        self._open = builtins.open
        spur = self

        def open_(file, mode="r", *a, **k):
            if isinstance(file, (str, bytes, os.PathLike)):
                p = _norm(os.fsdecode(file))
                if any(c in mode for c in "wax+"):
                    spur.geschrieben.add(p)
                elif p not in spur.geschrieben and p not in spur.gelesen:
                    spur.gelesen.append(p)
            return spur._open(file, mode, *a, **k)
        builtins.open = io.open = open_
        return self

    def __exit__(self, *exc):
        builtins.open = io.open = self._open
        return False


def _umbenennen(text, alt, neu):
    return text.replace('"' + alt + "/", '"' + neu + "/")


def _ordner_kopieren(src_track, dst_track, nur=None):
    """copy the own files of a track into another library folder, folder name in paths replaced"""
    s, d = os.path.join(LIB, src_track), os.path.join(LIB, dst_track)
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(d)
    for f in os.listdir(s):
        p = os.path.join(s, f)
        if os.path.isdir(p) or (nur is not None and f not in nur):
            continue
        if f.endswith(".json"):
            open(os.path.join(d, f), "w", encoding="utf-8").write(
                _umbenennen(open(p, encoding="utf-8").read(), src_track, dst_track))
        else:
            shutil.copy2(p, os.path.join(d, f))
    return d


def probebau(track, eingaben=None):
    """bake + steps of <track> in the scratch folder -> (Spur, scratch folder)"""
    d = _ordner_kopieren(track, EIGEN, eingaben)
    with _Spur() as sp:
        rezept.abspielen(EIGEN)
    return sp, d


# ------------------------------------------------------------------ export
def _bibliothek_groessen():
    """size -> [paths] of all library and ROM files (to find own files that are game data)"""
    out = {}
    for root in (LIB, rom_files()):
        for r, dirs, fs in os.walk(root):
            if _norm(r) == _norm(LIB):                  # own tracks (with a bauplan) are no game data
                dirs[:] = [x for x in dirs if not x.startswith(PROBE) and not x.endswith("_import_tmp")
                           and not os.path.exists(os.path.join(r, x, "bauplan.json"))]
                fs = [f for f in fs if f.endswith((".png", ".bin", ".npz"))]
            for f in fs:
                p = os.path.join(r, f)
                try:
                    out.setdefault(os.path.getsize(p), []).append(p)
                except OSError:
                    pass
    return out


def _ist_spieldatei(data, groessen, eigener_ordner):
    """-> path of a library / ROM file with exactly these bytes, or None"""
    h = hashlib.sha1(data).hexdigest()
    for p in groessen.get(len(data), ()):
        if _under(p, eigener_ordner):
            continue
        try:
            if sha1_file(p) == h:
                return p
        except OSError:
            pass
    return None


def _npz_leeren(path):
    """own mesh file for the recipe: foreign triangles with provenance emptied -> (bytes, info)"""
    d = dict(np.load(path))
    info = herkunft.info_of(d)
    if info is None:
        return None, None
    m = d["herkunft_platz"] >= 0
    pl = d["herkunft_platz"][m]
    d["pos"] = d["pos"].copy()
    d["pos"][m] = 0
    for k, p in enumerate(info["plaetze"]):
        w = np.zeros(len(d["pos"]), bool)
        w[np.nonzero(m)[0][pl == k]] = True
        if p["uv"] in ("quelle", "quelle_roh"):
            d["uv"] = d["uv"].copy()
            d["uv"][w] = 0
        if p["farbe"] != "eigen":
            d["col"] = d["col"].copy()
            d["col"][w] = 0
    m2, pos, uv, col = herkunft.rebuild(d, info)          # the receiver's rebuild must give the same bytes
    o = dict(np.load(path))
    if not (np.array_equal(pos, o["pos"][m]) and np.array_equal(uv, o["uv"][m]) and np.array_equal(col, o["col"][m])):
        raise Abbruch(f"{os.path.basename(path)}: fremde Dreiecke lassen sich nicht bitgleich wiederherstellen "
                      "(herkunft_rest fehlt? python tools/herkunft.py)")
    buf = io.BytesIO()
    np.savez_compressed(buf, **d)
    return buf.getvalue(), info


def _eintraege(refs, teile):
    """manifest list of the library files: path, SHA1, content (or content of the used part), game"""
    out = []
    for k, v in sorted(refs.items()):
        e = {"pfad": k, "sha1": v, "spiel": spiele.spiel_von_pfad(k)}
        if k in teile:
            e["teil"] = teile[k]
            e["inhalt"] = spiele.teil_inhalt(k, teile[k], list(refs))
        else:
            e["inhalt"] = spiele.inhalt(os.path.join(LIB, k))
        out.append(e)
    return out


def _platz_von(track):
    """course menu slot of the track (strecken/zielplaetze.json) -> {"platz": "1-3", "name"} or None"""
    import zielplaetze
    for r, v, t, n in zielplaetze.slots():
        if t == track:
            return {"platz": "%d-%d" % (r, v), "name": n}
    return None


def _platz_setzen(info, ordner, melde):
    """recipe slot -> the receiver's zielplaetze.json, if that slot is still free
    -> None (recipe has no slot) / {"platz", "gesetzt": True} / {"platz", "gesetzt": False, "belegt": name}"""
    import zielplaetze
    if not info:
        return None
    cfg = zielplaetze.load()
    eintrag = cfg["plaetze"].get(info["platz"], {})
    belegt = eintrag.get("strecke")
    if belegt and belegt != ordner:
        wer = eintrag.get("name") or belegt
        melde(f"Menüplatz {info['platz']} ist schon mit {wer} belegt - Strecke in BOOST selbst auf einen Platz ziehen")
        return {"platz": info["platz"], "gesetzt": False, "belegt": wer}
    cfg["plaetze"][info["platz"]] = {"strecke": ordner, "name": info["name"]}
    r, v = (int(x) for x in info["platz"].split("-"))
    cfg["sets"] = max(cfg.get("sets", 3), v)
    os.makedirs(os.path.dirname(zielplaetze.PATH), exist_ok=True)
    with open(zielplaetze.PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=1, ensure_ascii=False)
    melde(f"Menüplatz {info['platz']} ({zielplaetze.REGIONS[r - 1][0]}): {info['name']}")
    return {"platz": info["platz"], "gesetzt": True}


class Abbruch(Exception):
    pass


def _eigene_modelle(refs, groessen):
    """own models of the library (_import, BOOST „Eigene Modelle importieren“, 07.12.): self-made ones are packed
    into the recipe (taken out of refs), models from a game / mod stay a reference to that source.
    -> ({library path: bytes}, {library path: (game key, source, model name)})"""
    import re
    import import_modell
    her = import_modell.herkunft_lesen()
    eig, fremd = {}, {}
    for r in [r for r in refs if r.startswith("_import/")]:
        t = r.split("/")
        if len(t) < 3 or t[1] not in ("models", "textures"):
            continue
        mn = t[2] if t[1] == "textures" else t[2].split(".")[0]
        h = her.get(mn)
        if not h:
            raise Abbruch(f"Eigenes Modell „{mn}“: keine Herkunft angegeben - bitte in BOOST (Reiter „Bibliothek“, "
                          f"Eigene Modelle importieren) neu importieren und die Herkunft wählen")
        if h["art"] == "selbst":
            data = open(os.path.join(LIB, r), "rb").read()
            treffer = _ist_spieldatei(data, groessen, os.path.join(LIB, "_import"))
            if treffer:
                raise Abbruch(f"Eigenes Modell „{mn}“: {r} ist byte-gleich mit der Spieldatei "
                              f"{os.path.relpath(treffer, ROOT)} - wird nicht weitergegeben")
            eig[r] = data
            del refs[r]
        else:
            q = h.get("quelle") or "?"
            fremd[r] = ("fremd_" + (re.sub(r"\W+", "_", q.lower()).strip("_")[:40] or "unbekannt"), q, mn)
    return eig, fremd


def _fremd_spiele(fremd):
    """game entries for models the sender imported from a game / mod: the receiver imports them the same way"""
    out = {}
    for k, q, mn in fremd.values():
        e = out.setdefault(k, {"spiel": k, "name": q, "name_en": q, "plattform": "eigener Import", "ordner": [], "modelle": set()})
        e["modelle"].add(mn)
    for e in out.values():
        m = ", ".join(sorted(e.pop("modelle")))
        e["hinweis"] = f"Modell selbst daraus importieren (Reiter „Bibliothek“, Eigene Modelle importieren) unter dem Namen: {m}"
        e["hinweis_en"] = f"import the model from it yourself (tab “Library”, Import own models) with the name: {m}"
    return list(out.values())


def exportieren(track, ziel=None, melde=print):
    st = status(track)
    if not st["ok"]:
        raise Abbruch(f"{track}: {st['grund']}")
    if st["art"] == "import":
        return exportieren_import(track, ziel, melde)
    if st["art"] == "kopie":
        return exportieren_kopie(track, ziel, melde)
    src = os.path.join(LIB, track)
    for f in EIGENE_JSON:
        if not os.path.exists(os.path.join(src, f)):
            raise Abbruch(f"{track}: {f} fehlt" + (" - die Strecke muss einmal neu gebacken werden, damit die Schritte "
                                                   "nach dem Backen aufgezeichnet sind" if f == "nachschritte.json" else ""))
    schritt = fortschritt.Schritte(f"Bauanleitung {track}", 3, melde)
    with schritt("Probebau (Backen + Nachschritte)"):
        sp, probe = probebau(track)
    try:
        soll = sha1_file(os.path.join(src, "level.bin"))
        ist = sha1_file(os.path.join(probe, "level.bin"))
        if soll != ist:
            raise Abbruch(f"{track}: der Probebau ergibt eine andere level.bin - die Bauanleitung gibt die Strecke "
                          f"nicht genau wieder (aufgezeichnete Schritte passen nicht zum gespeicherten Stand)")
        tex_soll = {}
        for f in sorted(os.listdir(os.path.join(probe, "tex"))):
            tex_soll["tex/" + f] = spiele.inhalt(os.path.join(probe, "tex", f))      # by content (pixels)
        refs, eigene, rom = {}, [], {}
        for p in sp.gelesen:
            if _under(p, probe):
                rel = os.path.relpath(p, probe).replace("\\", "/")
                if rel not in eigene:
                    eigene.append(rel)
            elif _under(p, rom_files()):
                rom[os.path.relpath(p, rom_files()).replace("\\", "/")] = sha1_file(p)
            elif _under(p, LIB):
                rel = os.path.relpath(p, LIB).replace("\\", "/")
                if rel.split("/")[0] == track:          # pieces still pointing at the original folder
                    rel2 = rel.split("/", 1)[1]
                    if rel2 not in eigene:
                        eigene.append(rel2)
                    continue
                refs[rel] = sha1_file(p)
            # other reads (python modules, fonts) are program files, not track data
        melde(f"Probebau bitgleich. {len(refs)} Bibliotheksdateien, {len(rom)} ROM-Dateien, eigene Eingaben: {', '.join(eigene)}")
        # own files: the three JSON files, every own input the test build read
        # derived images (game pixels, recomputed): the step goes into the recipe, not the picture
        abl = [s for s in abgeleitet.lesen(src) if s["pfad"] in eigene]
        if abl:
            pruef = os.path.join(probe, "_abgeleitet_pruefung")
            for s in abl:
                neu = abgeleitet.erzeugen(s, pruef)
                if spiele.inhalt(neu) != spiele.inhalt(os.path.join(src, s["pfad"])):
                    raise Abbruch(f"{track}: {s['pfad']} lässt sich nicht genau aus {s['quelle']} neu berechnen")
                refs[s["quelle"]] = sha1_file(os.path.join(LIB, s["quelle"]))
            shutil.rmtree(pruef, ignore_errors=True)
            melde("Abgeleitete Bilder als Rechenschritt: " + ", ".join(s["pfad"] for s in abl))
        abl_pfade = {s["pfad"] for s in abl}
        paket = {}
        with schritt("eigene Dateien gegen die Spieldateien prüfen"):
            groessen = _bibliothek_groessen()
        herk = {}
        for f in list(EIGENE_JSON) + [e for e in eigene if e not in EIGENE_JSON and e not in abl_pfade]:
            p = os.path.join(src, f)
            if not os.path.exists(p):
                raise Abbruch(f"{track}: Eingabe {f} fehlt im Streckenordner")
            if f.endswith(".npz"):
                data, info = _npz_leeren(p)
                if info is not None:
                    herk[f] = {q: v for q, v in info["quellen"].items()}
                    for q in info["quellen"]:
                        refs.setdefault(q + "/level.bin", herkunft.level_sha1(q))
                        refs.setdefault(q + "/level.json", sha1_file(os.path.join(LIB, q, "level.json")))
                else:
                    data = open(p, "rb").read()
            else:
                data = open(p, "rb").read()
            treffer = _ist_spieldatei(data, groessen, src)
            if treffer:
                raise Abbruch(f"{track}: {f} ist byte-gleich mit der Spieldatei {os.path.relpath(treffer, ROOT)} - "
                              f"wird nicht weitergegeben")
            paket[f] = data
        eig_bib, fremd_imp = _eigene_modelle(refs, groessen)
        teile = {k: {"art": "karte"} for k in refs if os.path.basename(k).startswith("texmap")}
        for f in herk:                                  # foreign triangle sources: only the used triangles count
            dd = np.load(os.path.join(src, f))
            info = herkunft.info_of(dd)
            for i, pl in enumerate(info["plaetze"]):
                k = pl["quelle"] + "/level.bin"
                used = dd["herkunft_index"][dd["herkunft_platz"] == i]
                old_i = teile.get(k, {}).get("index", [])
                teile[k] = {"art": "dreiecke", "index": sorted(set(old_i) | set(int(x) for x in used))}
        manifest = {"format": FORMAT, "version": VERSION_BAUKASTEN, "strecke": track,
                    "erstellt": time.strftime("%Y-%m-%d %H:%M:%S"), "erstellt_mit": "BOOST " + boost_version(),
                    # the whole game entry (07.12.: a receiver who never read that game still sees exactly which
                    # disc / mod it needs: name, platform, disc ID, checksum, how to read it)
                    "spiele": [dict({f: spiele.SPIELE[k][f] for f in SPIEL_FELDER if f in spiele.SPIELE[k]}, spiel=k)
                               for k in sorted({spiele.spiel_von_pfad(r) or "?" for r in refs} | ({"riders"} if rom else set()))
                               if k in spiele.SPIELE] + _fremd_spiele(fremd_imp),
                    "bibliothek": [dict(e, spiel=fremd_imp[e["pfad"]][0]) if e["pfad"] in fremd_imp else e
                                   for e in _eintraege(refs, teile)],
                    "eigene_bibliothek": [{"pfad": k, "sha1": hashlib.sha1(v).hexdigest()} for k, v in eig_bib.items()],
                    "rom": [{"pfad": k, "sha1": v, "spiel": "riders"} for k, v in sorted(rom.items())],
                    "eigene_dateien": [{"pfad": k, "sha1": hashlib.sha1(v).hexdigest()} for k, v in paket.items()],
                    "herkunft": herk,
                    "abgeleitet": abl,
                    "platz": _platz_von(track),
                    "ergebnis": {"level.bin": soll, "level.json": sha1_file(os.path.join(src, "level.json")),
                                 "tex": tex_soll}}
        import musik_rezept                                  # B4: music of the slot as a recipe (game songs by reference only)
        schritt("Bauanleitung schreiben").ende.set()
        mus, mus_spiele = musik_rezept.ausfuhr(manifest["platz"])
        if mus:
            manifest["musik"], manifest["musik_spiele"] = mus, mus_spiele
        ziel = ziel or os.path.join(ROOT, "work", track + ".boost")
        with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=1, ensure_ascii=False))
            for k, v in paket.items():
                z.writestr("strecke/" + k, v)
            for k, v in eig_bib.items():
                z.writestr("bibliothek/" + k, v)
        funde = musik_rezept.scan(ziel)                     # never ship audio or paths into the music folders
        if funde:
            os.remove(ziel)
            raise Abbruch(f"{track}: Bauanleitung enthält Musikdaten oder Pfade von diesem PC (z. B. E:/...), die beim Empfänger nicht stimmen: " + "; ".join(funde[:5]))
        melde(f"Bauanleitung geschrieben: {ziel} ({os.path.getsize(ziel) // 1024} KB, {len(paket)} eigene Dateien)")
        return ziel, manifest
    finally:
        shutil.rmtree(probe, ignore_errors=True)


# ------------------------------------------------------------------ art "import" (VERSION 4, 13.12.)
BAUWEGE = ("build_mkdd", "build_set2", "build_set3", "build_import", "karte_aus_spiel", "build_mementos")
EINGABEN = ("route.json", "verlauf.json", "verlauf_linie.json", "import_quelle.json", "spiel_quelle.json")
ERGEBNIS_ORDNER = ("tex", "spuren")                     # built folders compared file by file
ERGEBNIS_DATEIEN = ("level.bin", "level.json", "sky.png")
NICHT_GEBAUT = ("menu_preview.png", "spielkollision.bin", "spielkollision.json", "weltenteile.json",   # made later:
                "nachschritte.json", "verlauf.png", "testfahrten", ".versionen")    # ISO export, menu picture, drafts
PROGRAMM = ("tools", "boost")                           # reads there are program files, not track data


def bauweg_von(track):
    """-> {"skript", "name"} of the build script that makes this track, or None"""
    d = os.path.join(LIB, track)
    if track == "mementos":
        return {"skript": "build_mementos", "name": "mementos"}
    if os.path.exists(os.path.join(d, "import_quelle.json")):
        return {"skript": "build_import", "name": track}
    if os.path.exists(os.path.join(d, "spiel_quelle.json")):
        return {"skript": "karte_aus_spiel", "name": track}
    import importlib
    for skript, tab in (("build_mkdd", "KURSE"), ("build_set2", "STRECKEN"), ("build_set3", "STRECKEN")):
        for k, v in getattr(importlib.import_module(skript), tab).items():
            if isinstance(v, dict) and v.get("ordner") == track:
                return {"skript": skript, "name": k}          # first key wins (Rooftop: "rooftop")
    return None


def status(track):
    """quick check without a test build -> {"ok", "art", "grund", "grund_en"}"""
    def nein(de, en, art=None):
        return {"ok": False, "art": art, "grund": de, "grund_en": en}
    if not NAME_RX.fullmatch(track or "") or not os.path.isdir(os.path.join(LIB, track)):
        return nein("Diese Strecke gibt es nicht.", "This track does not exist.")
    d = os.path.join(LIB, track)
    if track.startswith("original_"):
        return nein("Diese Strecke stammt aus dem Spiel selbst und wird nicht weitergegeben.",
                    "This track comes from the game itself and is not passed on.", "original")
    if not os.path.exists(os.path.join(d, "route.json")):
        return nein("Die Strecke hat keine Kurslinie (route.json).", "The track has no course line (route.json).")
    if os.path.exists(os.path.join(d, "bauplan.json")):
        if not os.path.exists(os.path.join(d, "nachschritte.json")):
            return nein("Die Strecke muss einmal neu gebaut werden, damit alle Bauschritte aufgezeichnet sind.",
                        "Rebuild the track once so that every build step is recorded.", "baukasten")
        return {"ok": True, "art": "baukasten", "grund": "", "grund_en": ""}
    try:
        rt = json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))
    except (OSError, ValueError):
        rt = {}
    if track.startswith("kopie_") or rt.get("basis_original"):
        if not os.path.exists(os.path.join(d, "basis.json")):
            return nein("Der Kopie fehlt basis.json - bitte neu als Kopie anlegen.",
                        "The copy has no basis.json - please create it again as a copy.", "kopie")
        return {"ok": True, "art": "kopie", "grund": "", "grund_en": ""}
    try:
        bw = bauweg_von(track)
    except Exception:                                   # noqa: BLE001 - a broken script must not break the list
        bw = None
    if not bw:
        return nein("Für diese Strecke gibt es noch keinen Bauweg.", "There is no build path for this track yet.")
    if not os.path.exists(os.path.join(d, "level.bin")):
        return nein("Die Strecke ist noch nicht gebaut.", "The track has not been built yet.", "import")
    return {"ok": True, "art": "import", "grund": "", "grund_en": "", "bauweg": bw}


def _bauen(bw, ziel, eingaben):
    import importlib
    if bw.get("skript") not in BAUWEGE:
        raise Abbruch(f"Unsichere Bauanleitung: unbekannter Bauweg {bw.get('skript')!r}")
    mod = importlib.import_module(bw["skript"])
    try:
        mod.bauen(sicherer_name(bw["name"], "Bauweg-Name"), ziel, eingaben)
    except SystemExit as e:                            # the scripts stop with SystemExit("reason")
        raise Abbruch(f"Bau fehlgeschlagen: {e}")


def _ergebnis(d):
    """built files of a track folder -> {relative path: hash} (PNG by pixel content)"""
    out = {}
    namen = [f for f in ERGEBNIS_DATEIEN if os.path.exists(os.path.join(d, f))]
    for o in ERGEBNIS_ORDNER:
        if os.path.isdir(os.path.join(d, o)):
            for r, _dirs, fs in os.walk(os.path.join(d, o)):
                namen += [os.path.relpath(os.path.join(r, f), d).replace("\\", "/") for f in fs]
    for f in sorted(namen):
        p = os.path.join(d, f)
        out[f] = spiele.inhalt(p) if f.lower().endswith(".png") else sha1_file(p)
    return out


def _unterschiede(a, b):
    return sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))


def _probebau_import(track, bw, nr):
    """inputs only (EINGABEN) -> build into strecken/_bauanleitung_probe<nr>/<track> (same folder name: some
    exports still look at the name) -> (Spur, target, inputs folder)"""
    eing = os.path.join(LIB, EIGEN + "_eingaben", track)
    if nr == 1:
        shutil.rmtree(os.path.dirname(eing), ignore_errors=True)
        os.makedirs(eing)
        for f in EINGABEN:
            if os.path.exists(os.path.join(LIB, track, f)):
                shutil.copy2(os.path.join(LIB, track, f), os.path.join(eing, f))
    ziel = os.path.join(LIB, EIGEN + "_" + str(nr), track)
    shutil.rmtree(os.path.dirname(ziel), ignore_errors=True)
    os.makedirs(os.path.dirname(ziel))
    with _Spur() as sp:
        _bauen(bw, ziel, eing)
    return sp, ziel, eing


def _lesungen(gelesen, track, eing, ziele):
    """reads of the test builds -> (library refs, ROM refs, own inputs); anything else stops the export"""
    refs, rom, eigene = {}, {}, set()
    for p in gelesen:
        if any(_under(p, z) for z in ziele):
            continue
        if _under(p, eing):
            eigene.add(os.path.relpath(p, eing).replace("\\", "/"))
        elif _under(p, rom_files()):
            rom[os.path.relpath(p, rom_files()).replace("\\", "/")] = sha1_file(p)
        elif _under(p, LIB):
            rel = os.path.relpath(p, LIB).replace("\\", "/")
            top = rel.split("/")[0]
            if "/" not in rel and rel.endswith(".json"):   # lists in strecken/ (weitere_spiele.json ...): the
                continue                                   # receiver has his own, they describe no track
            if top == track:
                raise Abbruch(f"{track}: der Bau liest noch aus dem echten Streckenordner ({rel}) statt aus seinen "
                              f"Eingaben - Bauskript {track} prüfen")
            if not (top.startswith("_") or top.startswith("original_")) or top.startswith(PROBE):   # originals come
                # from the receiver's own ROM ("ROM umwandeln"), spiele.py counts them as Sonic Riders
                raise Abbruch(f"{track}: der Bau liest aus einer anderen Strecke ({rel}) - das kann der Empfänger nicht nachbauen")
            refs[rel] = sha1_file(p)
            if rel.endswith("/level.json"):                # parts used later (ISO export, model swaps) need their mesh
                b = os.path.join(os.path.dirname(p), "level.bin")
                if os.path.exists(b):
                    refs[rel[:-len("level.json")] + "level.bin"] = sha1_file(b)
        elif _under(p, ROOT):
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            if rel.split("/")[0] in PROGRAMM or rel.endswith((".py", ".pyc")):
                continue
            raise Abbruch(f"{track}: der Bau liest {rel} außerhalb von Strecke und Bibliothek - "
                          f"das hat der Empfänger nicht")
        # outside the project: Python, fonts, Windows - program files
    return refs, rom, eigene


def _verbund_beiseite():
    """library parts the build scripts make themselves (karte_aus_spiel: '<place>_verbund', several look parts in
    one level) -> moved into a hidden folder for the test builds: build 1 then writes them and reads their parts,
    which go into the recipe. Referenzbau D2 14.12.: Windfall listed the existing compound as a game file, the
    receiver never has it ("fehlt 2") -> [(original, hidden)]"""
    import glob
    weg = os.path.join(LIB, EIGEN + "_verbund")
    paare = []
    for d in sorted(glob.glob(os.path.join(LIB, "_*", "*_verbund"))):
        if os.path.basename(os.path.dirname(d)).startswith(PROBE):
            continue
        z = os.path.join(weg, os.path.basename(os.path.dirname(d)), os.path.basename(d))
        os.makedirs(os.path.dirname(z), exist_ok=True)
        os.replace(d, z)
        paare.append((d, z))
    return paare


def _verbund_zurueck(paare, pruefen=False):
    """compare the rebuilt compounds with the originals (pruefen) and put the originals back"""
    anders = []
    for d, z in paare:
        if pruefen and os.path.isdir(d):
            for f in sorted(os.listdir(z)):
                a, b = os.path.join(z, f), os.path.join(d, f)
                if f.endswith(".json"):
                    gleich = os.path.exists(b) and json.load(open(a, encoding="utf-8")) == json.load(open(b, encoding="utf-8"))
                else:
                    gleich = os.path.exists(b) and sha1_file(a) == sha1_file(b)
                if not gleich:
                    anders.append(os.path.relpath(b, LIB).replace("\\", "/"))
        if os.path.isdir(z):
            shutil.rmtree(d, ignore_errors=True)
            os.replace(z, d)
    if paare:
        shutil.rmtree(os.path.join(LIB, EIGEN + "_verbund"), ignore_errors=True)
    return anders


def exportieren_import(track, ziel=None, melde=print):
    src = os.path.join(LIB, track)
    bw = bauweg_von(track)
    melde(f"Bauweg: {bw['skript']} {bw['name']}")
    schritt = fortschritt.Schritte(f"Bauanleitung {track}", 4, melde)
    ziele = []
    verbund = _verbund_beiseite()
    try:
        with schritt("Probebau 1 von 2"):
            sp1, z1, eing = _probebau_import(track, bw, 1)
        ziele.append(z1)
        with schritt("Probebau 2 von 2"):
            sp2, z2, _ = _probebau_import(track, bw, 2)
        ziele.append(z2)
        lz = schritt("vergleichen und gegen die Spieldateien prüfen")
        with lz:
            e1, e2 = _ergebnis(z1), _ergebnis(z2)
        anders = _unterschiede(e1, e2)
        if anders:
            raise Abbruch(f"{track}: zwei Probebauten ergeben verschiedene Dateien ({', '.join(anders[:6])}) - "
                          f"der Bau ist nicht gleichbleibend")
        soll = _ergebnis(src)
        anders = _unterschiede({k: v for k, v in soll.items() if k in e1 or k in ERGEBNIS_DATEIEN}, e1)
        if anders == ["level.json"]:             # Delfino 13.12.: level.bin equal, only the list of materials is older
            raise Abbruch(f"{track}: nur die Materialliste (level.json) ist älter als die Bauregeln, die Strecke selbst "
                          f"(level.bin) ist gleich - einmal im Editor neu bauen, dann geht die Bauanleitung")
        if anders:
            raise Abbruch(f"{track}: der Probebau weicht vom gespeicherten Stand ab ({', '.join(anders[:8])}) - "
                          f"die Strecke wurde seit dem letzten Bau geändert, erst neu bauen")
        fehlen = sorted(k for k in soll if k not in e1)
        if fehlen:
            melde("Hinweis: diese Dateien entstehen beim Empfänger nicht: " + ", ".join(fehlen[:10]))
        if sha1_file(os.path.join(z1, "route.json")) != sha1_file(os.path.join(src, "route.json")):
            melde("Hinweis: der Bau schreibt die route.json anders, der Empfänger bekommt deine route.json")
        anders = _verbund_zurueck(verbund, pruefen=True)    # build 1 wrote the compounds again: same bytes?
        verbund = []
        if anders:
            raise Abbruch(f"{track}: der Bau setzt {', '.join(anders[:4])} anders zusammen als die Bibliothek - "
                          f"Verbund prüfen")
        # what build 1 wrote (compounds) the receiver's build writes too - not a game file he must have
        refs, rom, eigene = _lesungen(list(dict.fromkeys(sp1.gelesen + [p for p in sp2.gelesen if p not in sp1.geschrieben])),
                                      track, eing, ziele)
        # every input of the list that the sender has goes along: the scripts copy their inputs with shutil.copytree,
        # which on Windows copies without open() - the recording does not see those reads (Windfall: spiel_quelle.json)
        eigene = sorted(set(eigene) | {f for f in EINGABEN if os.path.exists(os.path.join(eing, f))})
        melde(f"Probebau zweimal bitgleich. {len(refs)} Bibliotheksdateien, {len(rom)} ROM-Dateien, "
              f"eigene Eingaben: {', '.join(eigene)}")
        with fortschritt.Lebenszeichen("Spieldateien vergleichen", melde):
            groessen = _bibliothek_groessen()
        paket = {}
        for f in eigene:
            data = open(os.path.join(src, f), "rb").read()
            treffer = _ist_spieldatei(data, groessen, src)
            if treffer:
                raise Abbruch(f"{track}: {f} ist byte-gleich mit der Spieldatei {os.path.relpath(treffer, ROOT)} - "
                              f"wird nicht weitergegeben")
            paket[f] = data
        teile = {k: {"art": "karte"} for k in refs if os.path.basename(k).startswith("texmap")}
        schritt("Bauanleitung schreiben").ende.set()
        manifest = {"format": FORMAT, "version": VERSION, "art": "import", "strecke": track,
                    "erstellt": time.strftime("%Y-%m-%d %H:%M:%S"), "erstellt_mit": "BOOST " + boost_version(), "bauweg": bw,
                    "spiele": [dict({f: spiele.SPIELE[k][f] for f in SPIEL_FELDER if f in spiele.SPIELE[k]}, spiel=k)
                               for k in sorted({spiele.spiel_von_pfad(r) or "?" for r in refs} | ({"riders"} if rom else set()))
                               if k in spiele.SPIELE],
                    "bibliothek": _eintraege(refs, teile),
                    "rom": [{"pfad": k, "sha1": v, "spiel": "riders"} for k, v in sorted(rom.items())],
                    "eigene_dateien": [{"pfad": k, "sha1": hashlib.sha1(v).hexdigest()} for k, v in paket.items()],
                    "platz": _platz_von(track),
                    "ergebnis": e1}
        import musik_rezept
        mus, mus_spiele = musik_rezept.ausfuhr(manifest["platz"])
        if mus:
            manifest["musik"], manifest["musik_spiele"] = mus, mus_spiele
        ziel = ziel or os.path.join(ROOT, "work", track + ".boost")
        with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=1, ensure_ascii=False))
            for k, v in paket.items():
                z.writestr("strecke/" + k, v)
        funde = musik_rezept.scan(ziel)
        if funde:
            os.remove(ziel)
            raise Abbruch(f"{track}: Bauanleitung enthält Musikdaten oder Pfade von diesem PC (z. B. E:/...), die beim Empfänger nicht stimmen: " + "; ".join(funde[:5]))
        melde(f"Bauanleitung geschrieben: {ziel} ({os.path.getsize(ziel) // 1024} KB, {len(paket)} eigene Dateien, "
              f"Art: Spiel-Import)")
        return ziel, manifest
    finally:
        _verbund_zurueck(verbund)
        for p in (EIGEN + "_1", EIGEN + "_2", EIGEN + "_eingaben"):
            shutil.rmtree(os.path.join(LIB, p), ignore_errors=True)


def _importieren_import(datei, manifest, name, d, melde):
    """own inputs -> build with the receiver's library into a scratch folder of the same name -> compare -> d"""
    alt = manifest["strecke"]
    eing = os.path.join(LIB, EIGEN + "_neu_eingaben", name)
    neu = os.path.join(LIB, EIGEN + "_neu", name)
    for p in (eing, neu):
        shutil.rmtree(os.path.dirname(p), ignore_errors=True)
    os.makedirs(eing)
    os.makedirs(os.path.dirname(neu))
    try:
        with zipfile.ZipFile(datei) as z:
            for e in manifest["eigene_dateien"]:
                data = z.read("strecke/" + e["pfad"])
                if hashlib.sha1(data).hexdigest() != e["sha1"]:
                    raise Abbruch(f"{e['pfad']}: Prüfsumme stimmt nicht - Datei beschädigt")
                if alt != name:
                    data = _umbenennen(data.decode("utf-8"), alt, name).encode("utf-8")
                open(sicher_darin(eing, sicherer_pfad(e["pfad"], (".json",), was="Datei")), "wb").write(data)
        melde(f"Bauen ({manifest['bauweg']['skript']}) ...")
        _bauen(manifest["bauweg"], neu, eing)
        shutil.copy2(os.path.join(eing, "route.json"), os.path.join(neu, "route.json"))   # the sender's route wins
        ist = _ergebnis(neu)
        anders = _unterschiede(manifest["ergebnis"], ist)
        if os.path.exists(d):
            shutil.rmtree(d)
        os.replace(neu, d)
        return anders
    finally:
        for p in (eing, neu):
            shutil.rmtree(os.path.dirname(p), ignore_errors=True)


# ------------------------------------------------------------------ art "kopie" (copy of an original, VERSION 4)
KOPIE_EINGABEN = ("route.json", "basis.json")


def _kopie_ziel_moeglich(ordner, st):
    """a copy with changed objects / rails is built by export_original.export, which wrote to work/us/stages until it
    learned a target folder (13.12.) - never let a test build touch the real build folder"""
    import inspect
    import export_original
    if not export_original.is_edited(ordner, st):
        return True
    return "ziel" in inspect.signature(export_original.export).parameters


def _kopie_bauen(ordner, ziel):
    """look from the own disc (original folder), then the archives n, nM, nV -> ziel; -> {archive: sha1}"""
    import build_original_kopie as bok
    try:
        bok.aussehen(ordner)
        bok.bauen(ordner, None, ziel)
    except SystemExit as e:
        raise Abbruch(f"Bau fehlgeschlagen: {e}")
    return {f: sha1_file(os.path.join(ziel, f)) for f in sorted(os.listdir(ziel))}


def exportieren_kopie(track, ziel=None, melde=print):
    import build_original_kopie as bok
    src = os.path.join(LIB, track)
    basis = json.load(open(os.path.join(src, "basis.json"), encoding="utf-8"))
    st = int(basis["stufe"])
    if not 1 <= st <= 16:
        raise Abbruch(f"{track}: basis.json nennt keine Stufe 1–16")
    if not _kopie_ziel_moeglich(src, st):
        raise Abbruch(f"{track}: Kopien mit geänderten Objekten oder Schienen lassen sich noch nicht als Bauanleitung "
                      f"speichern - der Bau dafür schreibt noch nicht in einen Probeordner")
    wurzel = os.path.join(LIB, EIGEN + "_kopie")
    shutil.rmtree(wurzel, ignore_errors=True)
    schritt = fortschritt.Schritte(f"Bauanleitung {track}", 4, melde)
    try:
        melde(f"Kopie von Stufe {st} ({bok.import_riders.TRACKS[st]})")
        try:
            with schritt("Archive aus deinem Stand bauen"):
                bok.bauen(src, None, os.path.join(wurzel, "soll"))
        except SystemExit as e:
            raise Abbruch(f"{track}: {e}")
        soll = {f: sha1_file(os.path.join(wurzel, "soll", f)) for f in sorted(os.listdir(os.path.join(wurzel, "soll")))}
        gelesen = []
        ergebnisse = []
        for nr in (1, 2):
            eing = os.path.join(wurzel, "eingaben%d" % nr, track)
            os.makedirs(eing)
            for f in KOPIE_EINGABEN:
                shutil.copy2(os.path.join(src, f), os.path.join(eing, f))
            with schritt(f"Probebau {nr} von 2 (nur route.json + basis.json, Aussehen aus der Disc)"), _Spur() as sp:
                ergebnisse.append(_kopie_bauen(eing, os.path.join(wurzel, "archive%d" % nr)))
            gelesen += [p for p in sp.gelesen if not _under(p, eing)]
        if not soll or not ergebnisse[0]:
            raise Abbruch(f"{track}: der Bau hat keine Archive in den Probeordner geschrieben")
        if ergebnisse[0] != ergebnisse[1]:
            raise Abbruch(f"{track}: zwei Probebauten ergeben verschiedene Archive - der Bau ist nicht gleichbleibend")
        if ergebnisse[0] != soll:
            raise Abbruch(f"{track}: aus route.json + basis.json entstehen andere Archive als aus dem ganzen Ordner "
                          f"({', '.join(_unterschiede(soll, ergebnisse[0]))}) - eine Änderung steckt in einer Datei, "
                          f"die nicht mitgegeben wird")
        orig = {f: sha1_file(os.path.join(rom_files(), f)) for f in soll}
        unveraendert = orig == soll
        refs, rom, _eig = _lesungen(list(dict.fromkeys(gelesen)), track, os.path.join(wurzel, "nichts"),
                                    [os.path.join(wurzel, "archive1"), os.path.join(wurzel, "archive2")])
        klein = {k.lower(): k for k in soll}               # reads are recorded lower case (normcase): one name each
        rom = {klein.get(k.lower(), k): v for k, v in rom.items()}
        for f in soll:                                   # the stage archives themselves: always from the own disc
            rom.setdefault(f, orig[f])
        melde(f"Probebau zweimal bitgleich ({'unverändert: genau die Original-Archive' if unveraendert else 'mit deinen Änderungen'}). "
              f"{len(refs)} Bibliotheksdateien, {len(rom)} ROM-Dateien")
        with schritt("gegen die Spieldateien prüfen und schreiben"):
            groessen = _bibliothek_groessen()
        paket = {}
        for f in KOPIE_EINGABEN:
            data = open(os.path.join(src, f), "rb").read()
            treffer = _ist_spieldatei(data, groessen, src)
            if treffer:
                raise Abbruch(f"{track}: {f} ist byte-gleich mit der Spieldatei {os.path.relpath(treffer, ROOT)}")
            paket[f] = data
        manifest = {"format": FORMAT, "version": VERSION, "art": "kopie", "strecke": track,
                    "erstellt": time.strftime("%Y-%m-%d %H:%M:%S"), "erstellt_mit": "BOOST " + boost_version(), "stufe": st, "unveraendert": unveraendert,
                    "spiele": [dict({f: spiele.SPIELE[k][f] for f in SPIEL_FELDER if f in spiele.SPIELE[k]}, spiel=k)
                               for k in sorted({spiele.spiel_von_pfad(r) or "?" for r in refs} | {"riders"})
                               if k in spiele.SPIELE],
                    "bibliothek": _eintraege(refs, {}),
                    "rom": [{"pfad": k, "sha1": v, "spiel": "riders"} for k, v in sorted(rom.items())],
                    "eigene_dateien": [{"pfad": k, "sha1": hashlib.sha1(v).hexdigest()} for k, v in paket.items()],
                    "platz": _platz_von(track),
                    "ergebnis": soll}
        import musik_rezept
        mus, mus_spiele = musik_rezept.ausfuhr(manifest["platz"])
        if mus:
            manifest["musik"], manifest["musik_spiele"] = mus, mus_spiele
        ziel = ziel or os.path.join(ROOT, "work", track + ".boost")
        with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(MANIFEST, json.dumps(manifest, indent=1, ensure_ascii=False))
            for k, v in paket.items():
                z.writestr("strecke/" + k, v)
        funde = musik_rezept.scan(ziel)
        if funde:
            os.remove(ziel)
            raise Abbruch(f"{track}: Bauanleitung enthält Musikdaten oder Pfade von diesem PC (z. B. E:/...), die beim Empfänger nicht stimmen: " + "; ".join(funde[:5]))
        melde(f"Bauanleitung geschrieben: {ziel} ({os.path.getsize(ziel) // 1024} KB, Art: Kopie von Stufe {st}"
              f"{', unverändert' if unveraendert else ''})")
        return ziel, manifest
    finally:
        shutil.rmtree(wurzel, ignore_errors=True)


def _importieren_kopie(datei, manifest, name, d, melde):
    """route.json + basis.json -> look from the receiver's disc -> archives compared -> strecken/<name>"""
    wurzel = os.path.join(LIB, EIGEN + "_kopie_neu")
    eing = os.path.join(wurzel, name)
    shutil.rmtree(wurzel, ignore_errors=True)
    os.makedirs(eing)
    try:
        with zipfile.ZipFile(datei) as z:
            for e in manifest["eigene_dateien"]:
                data = z.read("strecke/" + e["pfad"])
                if hashlib.sha1(data).hexdigest() != e["sha1"]:
                    raise Abbruch(f"{e['pfad']}: Prüfsumme stimmt nicht - Datei beschädigt")
                open(sicher_darin(eing, sicherer_pfad(e["pfad"], (".json",), was="Datei")), "wb").write(data)
        if not _kopie_ziel_moeglich(eing, manifest["stufe"]):
            raise Abbruch("Diese Kopie hat geänderte Objekte oder Schienen - dein BOOST kann sie noch nicht nachbauen")
        melde(f"Kopie von Stufe {manifest['stufe']}: Aussehen aus deiner Disc, dann bauen ...")
        ist = _kopie_bauen(eing, os.path.join(wurzel, "_archive"))
        abw = _unterschiede(manifest["ergebnis"], ist)
        if os.path.exists(d):
            shutil.rmtree(d)
        os.replace(eing, d)
        return abw
    finally:
        shutil.rmtree(wurzel, ignore_errors=True)


def originale_als_kopien(melde=print):
    """plan 9 (user 13.12.: "können wir die Originale also ausblenden und gleich in eine mit uns kompatible Kopie
    umwandeln?"): one editable copy kopie_<nn>_<name> per original stage, made once. A stage that already has a
    copy (folder kopie_* with basis.json "stufe" or route "basis_original") gets none, nothing is overwritten. The
    copy takes the original folder's route.json (the user's edits so far)."""
    import build_original_kopie as bok
    import import_riders
    if not os.path.isdir(rom_files()):
        melde("Originalstrecken: die US-ROM ist noch nicht umgewandelt - keine Kopien angelegt")
        return []
    da = set()
    for f in os.listdir(LIB):
        if not f.startswith("kopie_"):
            continue
        d = os.path.join(LIB, f)
        for datei, feld in (("basis.json", "stufe"), ("route.json", "basis_original")):
            try:
                st = json.load(open(os.path.join(d, datei), encoding="utf-8")).get(feld)
            except (OSError, ValueError):
                continue
            if isinstance(st, int):
                da.add(st)
                break
    neu = []
    fehlen = [st for st in range(1, 17) if st not in da]
    for i, st in enumerate(fehlen, 1):
        name = "kopie_%02d_%s" % (st, bok._name(st))
        n = 2
        while os.path.exists(os.path.join(LIB, name)):           # a folder of that name without basis: keep it
            name = "kopie_%02d_%s_%d" % (st, bok._name(st), n)
            n += 1
        melde(f"Kopie {i}/{len(fehlen)}: {import_riders.TRACKS[st]} -> {name}")
        try:
            bok.anlegen(st, ordner=name)
            neu.append(name)
        except (SystemExit, Exception) as e:                     # noqa: BLE001 - one stage must not stop the rest
            shutil.rmtree(os.path.join(LIB, name), ignore_errors=True)   # no half copy that blocks the next try
            melde(f"  nicht angelegt: {e}")
    melde(f"Originalstrecken als Kopien: {len(neu)} neu angelegt, {len(da)} schon vorhanden")
    return neu


def kopien_fehlen():
    """stages 1-16 without a copy (cheap: folder names only, for the BOOST start)"""
    da = {int(f[6:8]) for f in os.listdir(LIB) if re.fullmatch(r"kopie_\d\d_.*", f)} if os.path.isdir(LIB) else set()
    return [st for st in range(1, 17) if st not in da]


def _export_eigener_prozess(track, ziel, melde=print):
    """one recipe in its own Python process (14.12.: in one process the build scripts' caches of game files,
    e.g. texmap.json, hid reads of later exports -> recipes listed too few files). None = saved, else the reason"""
    import subprocess
    cmd = ([sys.executable, "--run"] if getattr(sys, "frozen", False) else [sys.executable, "-u"]) + \
        [os.path.abspath(__file__), "export1", track, ziel]
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    grund = None
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=ROOT,
                             encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except OSError as e:
        return f"Fehler: {e}"
    letzte = []
    for zeile in p.stdout:
        zeile = zeile.rstrip("\n")
        if zeile.startswith("ABBRUCH: "):
            grund = zeile[9:]
            continue
        letzte = (letzte + [zeile])[-3:]
        melde(zeile)
    if p.wait() != 0 and grund is None:
        grund = "Fehler: " + (" / ".join(x for x in letzte if x.strip()) or "Rückgabewert %d" % p.returncode)
    return grund


def alle(ordner=None, melde=print):
    """recipes of every track on a menu slot (user 13.12.: "Sammelexport nur Strecken auf Menüplätzen")"""
    import zielplaetze
    ordner = ordner or os.path.join(ROOT, "bauanleitungen")
    os.makedirs(ordner, exist_ok=True)
    gesehen, ok, nein = set(), [], []
    plaetze = [(r, v, t, n) for r, v, t, n in zielplaetze.slots() if t and t not in gesehen and not gesehen.add(t)]
    for i, (r, v, t, n) in enumerate(plaetze, 1):
        melde(f"Bauanleitung {i}/{len(plaetze)} ({100 * (i - 1) // max(1, len(plaetze))} %): {r}-{v} {n} …")
        grund = _export_eigener_prozess(t, os.path.join(ordner, t + ".boost"), melde)
        if grund is None:
            ok.append((f"{r}-{v}", n))
        else:
            nein.append((f"{r}-{v}", n, grund))
            melde(f"NICHT GESPEICHERT {r}-{v} {n}: {grund}")
    melde("")
    melde(f"Ergebnis: {len(ok)} gespeichert, {len(nein)} nicht gespeichert")
    for p, n in ok:
        melde(f"  ✔ {p} {n}")
    for p, n, g in nein:
        melde(f"  ✘ {p} {n}: {g}")
    return ok, nein


# ------------------------------------------------------------------ check / import
SPIEL_FELDER = ("name", "name_en", "plattform", "ids", "ordner", "hinweis", "hinweis_en", "redump", "sha1", "mod", "allgemein")


def spiele_aus_manifest(manifest):
    """games of the recipe this BOOST does not know yet -> spiele.SPIELE (in memory only; they are recorded for
    good when the game is read in), so missing games are shown by name, disc ID / checksum"""
    for x in manifest.get("spiele", []):
        k = x.get("spiel")
        if k and k not in spiele.SPIELE and x.get("name"):
            spiele.SPIELE[k] = {f: x[f] for f in SPIEL_FELDER if f in x}
            spiele.SPIELE[k].setdefault("name_en", x["name"])
            spiele.SPIELE[k].setdefault("plattform", "?")
            spiele.SPIELE[k].setdefault("ordner", ["_" + k])
            spiele.SPIELE[k].setdefault("ids", [])


def neu_einlesen_text(keys, en=False):
    """1.0.1 (user 19.12.: „Den Hinweis zum neu einlesen brauchen wir.“): library parts with another version are
    often parts computed when a game is read (e.g. _p5r/mementos_* by build_mementos), left over from an older BOOST
    in an old project folder - reading the game alone again recomputes them (the multi-select skips games already
    read). keys: game keys of the files with another version -> one sentence, or "" when there are none"""
    keys = [k for k in dict.fromkeys(keys) if k]
    if not keys:
        return ""
    namen = [(spiele.SPIELE.get(k) or {}).get("name_en" if en else "name") or k for k in keys]
    riders = "riders" in keys
    andere = [n for k, n in zip(keys, namen) if k != "riders"]
    teile = []
    if andere:
        teile.append(("read %s again " + ("each on its own" if len(andere) > 1 else "on its own") +
                      " in the “Library” tab (not in a multi-selection)" if en else
                      "%s im Reiter „Bibliothek“ einzeln neu einlesen (nicht in der Mehrfachauswahl)") % ", ".join(andere))
    if riders:
        teile.append("convert Sonic Riders again (Choose ROM …)" if en else "Sonic Riders neu umwandeln (ROM wählen …)")
    if en:
        return ("Tip: " + " and ".join(teile) + ", then load the recipe again and rebuild. If the note stays, your "
                "copy of the game is a different version.")
    return ("Tipp: " + " und ".join(teile) + ", dann die Bauanleitung noch einmal laden und neu bauen. Bleibt der "
            "Hinweis, ist deine Fassung des Spiels eine andere.")


def kennung(k, en=False):
    """description of a needed game with what identifies the disc: ID, for mods the checksum"""
    s = spiele.SPIELE.get(k)
    if not s:
        return k
    t = spiele.beschreibung(k, en)
    if s.get("mod") and s.get("sha1"):
        t += (" – disc checksum %s…" if en else " – Disc-Prüfsumme %s…") % s["sha1"][:12]
    elif k not in spiele.FEST and s.get("ids"):
        t += (" – disc ID %s" if en else " – Disc-ID %s") % ", ".join(s["ids"])
    if s.get("hinweis_en" if en else "hinweis"):
        t += " (%s)" % s["hinweis_en" if en else "hinweis"]
    return t


# ------------------------------------------------------------------ safety (07.12., user: "Kann jemand so ein Virus
# verbreiten?"): a recipe is only data, but every path and name in it comes from the sender. Nothing may land
# outside the track folder / the own models, no program files, no ".." or drive letters.
import re  # noqa: E402

NAME_RX = re.compile(r"[A-Za-z0-9_-]{1,64}")
EIGENE_ENDUNGEN = (".json", ".npz", ".png", ".bin", ".jpg")
MODELL_ENDUNGEN = (".bin", ".json", ".png")
MODELL_ORDNER = ("_import/models/", "_import/textures/")


def sicherer_pfad(rel, endungen=None, praefix=None, was="Pfad"):
    """relative path below a folder: no absolute path, no drive, no "..", optionally only these endings / prefixes"""
    if not isinstance(rel, str) or not rel or len(rel) > 300 or any(ord(c) < 32 for c in rel):
        raise Abbruch(f"Unsichere Bauanleitung: ungültiger {was} {rel!r}")
    r = rel.replace("\\", "/")
    teile = r.split("/")
    if r.startswith("/") or ":" in r or any(t in ("", ".", "..") or t != t.strip() or t.endswith(".") for t in teile):
        raise Abbruch(f"Unsichere Bauanleitung: {was} {rel!r} zeigt aus dem erlaubten Ordner heraus")
    if endungen and not r.lower().endswith(endungen):
        raise Abbruch(f"Unsichere Bauanleitung: {was} {rel!r} hat keinen erlaubten Dateityp ({', '.join(endungen)})")
    if praefix and not r.startswith(praefix):
        raise Abbruch(f"Unsichere Bauanleitung: {was} {rel!r} liegt nicht unter {' / '.join(praefix)}")
    return r


def sicher_darin(basis, rel):
    """full path of rel below basis, checked once more after resolving (links, case)"""
    b = os.path.realpath(basis)
    p = os.path.realpath(os.path.join(b, rel))
    if os.path.commonpath([os.path.normcase(b), os.path.normcase(p)]) != os.path.normcase(b):
        raise Abbruch(f"Unsichere Bauanleitung: {rel!r} liegt außerhalb von {basis}")
    return p


def sicherer_name(name, was="Streckenname"):
    if not isinstance(name, str) or not NAME_RX.fullmatch(name):
        raise Abbruch(f"Unsichere Bauanleitung: {was} {name!r} - erlaubt sind nur Buchstaben, Ziffern, _ und -")
    return name


def manifest_pruefen(m):
    """every path and name of a recipe, before anything is read or written"""
    sicherer_name(m.get("strecke"))
    art = m.get("art", "baukasten")
    if art not in ("baukasten", "import", "kopie"):
        raise Abbruch(f"Bauanleitung der Art {art!r} - dieses BOOST kennt sie noch nicht")
    if art == "import":
        bw = m.get("bauweg") or {}
        if bw.get("skript") not in BAUWEGE:
            raise Abbruch(f"Unsichere Bauanleitung: unbekannter Bauweg {bw.get('skript')!r}")
        sicherer_name(bw.get("name"), "Bauweg-Name")
        for e in m.get("eigene_dateien", []):
            if e.get("pfad") not in EINGABEN:
                raise Abbruch(f"Unsichere Bauanleitung: Eingabe {e.get('pfad')!r} ist für diese Art nicht erlaubt")
        for k in m.get("ergebnis", {}):
            sicherer_pfad(k, was="Ergebnisdatei")
    if art == "kopie":
        if not (isinstance(m.get("stufe"), int) and 1 <= m["stufe"] <= 16):
            raise Abbruch("Unsichere Bauanleitung: ungültige Stufe")
        for e in m.get("eigene_dateien", []):
            if e.get("pfad") not in KOPIE_EINGABEN:
                raise Abbruch(f"Unsichere Bauanleitung: Eingabe {e.get('pfad')!r} ist für Kopien nicht erlaubt")
        for k in m.get("ergebnis", {}):
            if not re.fullmatch(r"\d{1,2}[MV]?", str(k)):
                raise Abbruch(f"Unsichere Bauanleitung: Archivname {k!r}")
    for e in m.get("eigene_dateien", []):
        sicherer_pfad(e.get("pfad"), EIGENE_ENDUNGEN, was="Datei")
    for e in m.get("eigene_bibliothek", []):
        sicherer_pfad(e.get("pfad"), MODELL_ENDUNGEN, MODELL_ORDNER, was="Modelldatei")
    for e in m.get("bibliothek", []) + m.get("rom", []):
        sicherer_pfad(e.get("pfad"), was="Spieldatei")
    for s in m.get("abgeleitet", []):
        sicherer_pfad(s.get("pfad"), (".png",), was="abgeleitetes Bild")
        sicherer_pfad(s.get("quelle"), was="Bildquelle")
        if s.get("art") not in abgeleitet.ARTEN:
            raise Abbruch(f"Unsichere Bauanleitung: unbekannter Rechenschritt {s.get('art')!r}")
    for f, q in (m.get("herkunft") or {}).items():
        sicherer_pfad(f, (".npz",), was="Datei")
        for k in q:
            sicherer_pfad(k, was="Quelle")
    for x in m.get("spiele", []):
        sicherer_name(x.get("spiel"), "Spiel-Schlüssel")
        for o in x.get("ordner", []):
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}\*?", str(o)):
                raise Abbruch(f"Unsichere Bauanleitung: Bibliotheksordner {o!r}")
    pl = m.get("platz")
    if pl and not (isinstance(pl, dict) and re.fullmatch(r"[1-8]-[1-5]", str(pl.get("platz", "")))):
        raise Abbruch("Unsichere Bauanleitung: ungültiger Menüplatz")
    import musik_rezept                                      # B4: only known music fields, no paths or audio
    try:
        musik_rezept.pruefen(m)
    except musik_rezept.Unsicher as e:
        raise Abbruch(f"Unsichere Bauanleitung: {e}")
    return m


def pruefen(datei):
    """-> manifest, [(art, path, status, game, found at)]; status vorhanden / gefunden (same content
    elsewhere in the library, copied there on import) / andere_version / fehlt"""
    with zipfile.ZipFile(datei) as z:
        manifest = json.loads(z.read(MANIFEST).decode("utf-8"))
    if manifest.get("format") != FORMAT:
        raise Abbruch("keine BOOST-Bauanleitung")
    if manifest.get("version", 0) > VERSION:
        raise Abbruch(f"Bauanleitung Version {manifest['version']} - dieses BOOST kennt nur bis {VERSION}")
    manifest_pruefen(manifest)
    spiele_aus_manifest(manifest)
    out = []
    for e, st, fund in spiele.pruefen(manifest["bibliothek"]):
        out.append(("bibliothek", e["pfad"], st, e.get("spiel") or spiele.spiel_von_pfad(e["pfad"]), fund))
    for e in manifest["rom"]:
        p = os.path.join(rom_files(), e["pfad"])
        st = "fehlt" if not os.path.exists(p) else ("vorhanden" if sha1_file(p) == e["sha1"] else "andere_version")
        out.append(("rom", e["pfad"], st, "riders", None))
    return manifest, out


def fremde_strecken(datei, mitgebracht=()):
    """tracks of the recipient's own project this recipe leans on (14.12., main: the Strecken-Editor offers the
    fences of other tracks): route "zaun_rand" "bild" = strecken/<track>/... -> [{strecke, pfad, vorhanden}].
    Only a hint - the export leaves such a fence out when the picture is missing. `mitgebracht`: tracks that come
    with the same import (several recipes at once) count as present."""
    try:
        with zipfile.ZipFile(datei) as z:
            route = json.loads(z.read("strecke/route.json").decode("utf-8"))
    except (KeyError, ValueError, OSError, zipfile.BadZipFile):
        return []
    out = []
    z = route.get("zaun_rand") or {}
    teile = str(z.get("bild") or "").replace("\\", "/").split("/")
    if len(teile) >= 3 and teile[0] == "strecken" and teile[1] and ".." not in teile:
        da = teile[1] in mitgebracht or os.path.exists(os.path.join(LIB, *teile[1:]))
        out.append({"strecke": teile[1], "pfad": "/".join(teile), "vorhanden": bool(da)})
    return out


def fremde_text(f, en=False):
    """warning line for a missing track of fremde_strecken"""
    return (f"The fence along the track edge uses a picture of the track “{f['strecke']}”, which is not in your project "
            f"- without it the track has no fence. Build or import “{f['strecke']}” too." if en else
            f"Der Zaun am Streckenrand nutzt ein Bild der Strecke „{f['strecke']}“, die in deinem Projekt fehlt "
            f"- ohne sie bleibt der Zaun weg. „{f['strecke']}“ ebenfalls bauen bzw. importieren.")


def fehlende_spiele(liste, en=False):
    """[(game, description, files)] of the games whose files are missing or different"""
    z = {}
    for _a, _p, st, k, _f in liste:
        if st in ("fehlt", "andere_version"):
            z[k or "?"] = z.get(k or "?", 0) + 1
    return [(k, kennung(k, en), n) for k, n in sorted(z.items())]


def eigene_modelle_auspacken(datei, manifest, melde=print):
    """self-made models of the recipe -> own library (_import); an own model with the same name but other
    content is not overwritten"""
    neu = []
    with zipfile.ZipFile(datei) as z:
        for e in manifest.get("eigene_bibliothek", []):
            data = z.read("bibliothek/" + e["pfad"])
            if hashlib.sha1(data).hexdigest() != e["sha1"]:
                raise Abbruch(f"{e['pfad']}: Prüfsumme stimmt nicht - Datei beschädigt")
            p = sicher_darin(LIB, sicherer_pfad(e["pfad"], MODELL_ENDUNGEN, MODELL_ORDNER, "Modelldatei"))
            if os.path.exists(p):
                if sha1_file(p) != e["sha1"]:
                    raise Abbruch(f"{e['pfad']}: du hast schon ein eigenes Modell mit diesem Namen, aber mit anderem "
                                  f"Inhalt - bitte dein Modell umbenennen")
                continue
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(data)
            neu.append(e["pfad"])
    if neu:
        import import_modell
        for mn in sorted({(p.split("/")[2] if p.split("/")[1] == "textures" else p.split("/")[2].split(".")[0]) for p in neu}):
            import_modell.herkunft_merken(mn, "selbst")
        try:
            import library_index
            library_index.main()
        except Exception as ex:                  # noqa: BLE001 - the index is only for the library viewer
            melde(f"Bibliotheksindex nicht erneuert: {ex}")
        melde(f"{len(neu)} Dateien eigener Modelle aus der Bauanleitung in die Bibliothek übernommen")


def importieren(datei, name=None, melde=print, ueberschreiben=False, nur_pruefen=False, mitgebracht=()):
    schritt = fortschritt.Schritte("Bauanleitung laden: " + os.path.basename(datei), 3, melde)
    with schritt("benötigte Spieldateien prüfen"):
        manifest, liste = pruefen(datei)
    fehlt = [p for a, p, s, _k, _f in liste if s == "fehlt"]
    anders = [p for a, p, s, _k, _f in liste if s == "andere_version"]
    anders_spiele = [k for _a, _p, s, k, _f in liste if s == "andere_version"]
    gef = sum(s == "gefunden" for _a, _p, s, _k, _f in liste)
    melde(f"benötigt {len(liste)}, vorhanden {sum(s == 'vorhanden' for _a, _p, s, _k, _f in liste)}, "
          f"an anderer Stelle gefunden {gef}, andere Version {len(anders)}, fehlt {len(fehlt)}")
    if fehlt:
        spiele_fehlen = [b for k, b, _n in fehlende_spiele([x for x in liste if x[2] == "fehlt"])]
        raise Abbruch("Für diese Strecke brauchst du noch: " + ", ".join(spiele_fehlen) +
                      " - in BOOST im Reiter „Bibliothek“ einlesen")
    if anders:
        melde("WARNUNG: andere Version bei " + ", ".join(anders[:12]) + " - die Strecke wird trotzdem gebaut, "
              "das Ergebnis kann abweichen (wird am Ende geprüft)")
        melde(neu_einlesen_text(anders_spiele))
    if gef:
        n = spiele.bereitstellen([(dict(pfad=p), s, f) for _a, p, s, _k, f in liste if s == "gefunden"])
        melde(f"{n} Dateien aus deiner Bibliothek an die erwartete Stelle kopiert")
    for f in fremde_strecken(datei, mitgebracht):
        if not f["vorhanden"]:
            melde("HINWEIS: " + fremde_text(f))
    eigene_modelle_auspacken(datei, manifest, melde)
    alt = manifest["strecke"]
    name = sicherer_name(name or alt)
    d = sicher_darin(LIB, name)
    if os.path.exists(d) and not ueberschreiben:
        raise Abbruch(f"Ordner {name} gibt es schon - anderen Namen wählen")
    if manifest.get("art") in ("import", "kopie"):
        with schritt("Strecke bauen"):
            abw = (_importieren_import if manifest["art"] == "import" else _importieren_kopie)(datei, manifest, name, d, melde)
        schritt("Menübild, Menüplatz und Musik").ende.set()
        ok = "level.bin" not in abw
        tex_ok = not [k for k in abw if k != "level.bin"]
        melde(f"Strecke {name} gebaut: level.bin {'gleich wie beim Absender' if ok else 'WEICHT AB'}, "
              f"übrige Dateien {'gleich' if tex_ok else 'WEICHEN AB: ' + ', '.join(abw[:8])}")
        return _import_abschluss(manifest, name, d, ok, tex_ok, anders, melde, nur_pruefen=nur_pruefen,
                                 anders_spiele=anders_spiele)
    tmp = os.path.join(LIB, name + "_import_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    try:
        with zipfile.ZipFile(datei) as z:
            for e in manifest["eigene_dateien"]:
                data = z.read("strecke/" + e["pfad"])
                if hashlib.sha1(data).hexdigest() != e["sha1"]:
                    raise Abbruch(f"{e['pfad']}: Prüfsumme stimmt nicht - Datei beschädigt")
                if e["pfad"].endswith(".json"):
                    data = _umbenennen(data.decode("utf-8"), alt, name).encode("utf-8")
                p = sicher_darin(tmp, sicherer_pfad(e["pfad"], EIGENE_ENDUNGEN, was="Datei"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(data)
        for s in manifest.get("abgeleitet", []):      # derived images from the own library
            sicher_darin(tmp, s["pfad"])
            sicher_darin(LIB, s["quelle"])
            abgeleitet.erzeugen(s, tmp)
        if manifest.get("abgeleitet"):
            abgeleitet.merken(tmp, manifest["abgeleitet"])
        # foreign triangles back from the own library
        for f in manifest.get("herkunft", {}):
            p = sicher_darin(tmp, f)
            dd = dict(np.load(p, allow_pickle=False))
            m, pos, uv, col = herkunft.rebuild(dd)
            dd["pos"][m], dd["uv"][m], dd["col"][m] = pos, uv, col
            np.savez_compressed(p, **dd)
        if os.path.exists(d):
            shutil.rmtree(d)
        os.replace(tmp, d)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with schritt("Strecke bauen (Backen + Nachschritte)"):
        rezept.abspielen(name)
    schritt("Menübild und prüfen").ende.set()
    try:                                         # menu picture: rendered from the rebuilt track
        import menu_preview
        menu_preview.render(name)
    except Exception as e:                       # noqa: BLE001 - the picture is optional
        melde(f"Menübild nicht erzeugt: {e}")
    ok = sha1_file(os.path.join(d, "level.bin")) == manifest["ergebnis"]["level.bin"]
    tex_ok = all(os.path.exists(os.path.join(d, k)) and
                 (spiele.inhalt(os.path.join(d, k)) if ":" in v else sha1_file(os.path.join(d, k))) == v
                 for k, v in manifest["ergebnis"].get("tex", {}).items())
    melde(f"Strecke {name} gebaut: level.bin {'gleich wie beim Absender' if ok else 'WEICHT AB'}, "
          f"Texturen {'gleich' if tex_ok else 'WEICHEN AB'}")
    return _import_abschluss(manifest, name, d, ok, tex_ok, anders, melde, bild=False, nur_pruefen=nur_pruefen,
                            anders_spiele=anders_spiele)


def _import_abschluss(manifest, name, d, ok, tex_ok, anders, melde, bild=True, nur_pruefen=False, anders_spiele=()):
    # anders_spiele: game keys with another file version (from importieren); was missing here 19.12.-24.12. -> NameError
    if bild:
        try:                                     # menu picture: rendered from the rebuilt track
            import menu_preview
            menu_preview.render(name)
        except Exception as e:                   # noqa: BLE001 - the picture is optional
            melde(f"Menübild nicht erzeugt: {e}")
    platz = None
    if ok and not nur_pruefen:                   # rebuild check: never a menu slot or music of the user
        platz = _platz_setzen(manifest.get("platz"), name, melde)
        pl = (manifest.get("platz") or {}).get("platz")
        import zielplaetze
        if pl and zielplaetze.load()["plaetze"].get(pl, {}).get("strecke") == name:   # only when the slot is really ours
            import musik_rezept
            musik_rezept.einspielen(manifest, pl, name, melde)
        elif manifest.get("musik"):
            melde("Musik aus der Bauanleitung nicht übernommen: die Strecke liegt nicht auf ihrem Platz")
    return {"ordner": name, "level_gleich": ok, "texturen_gleich": tex_ok, "andere_version": anders, "platz": platz,
            "andere_spiele": list(dict.fromkeys(k for k in anders_spiele if k))}


NACHBAU_DATEIEN = ("level.bin", "level.json", "route.json", "sky.png", "spuren/rot/level.bin", "spuren/gruen/level.bin",
                   "spuren/lila/level.bin", "basis.json")


def nachbau_pruefen(track, melde=print):
    """sender -> recipe -> receiver, all in hidden scratch folders of this process (user 13.12.: test rebuilds must
    never show up in his track list or touch a menu slot or the music): -> {file: equal?}"""
    name = EIGEN + "_nachbau"                     # "_" folders are hidden in BOOST; own per process
    datei = os.path.join(LIB, name + ".boost")
    d = os.path.join(LIB, name)
    try:
        exportieren(track, datei, melde)
        importieren(datei, name, melde, ueberschreiben=True, nur_pruefen=True)
        out = {}
        for f in NACHBAU_DATEIEN:
            a, b = os.path.join(LIB, track, f), os.path.join(d, f)
            if not os.path.exists(a):
                continue
            if not os.path.exists(b):
                out[f] = False
            elif f.endswith(".json"):                # names inside follow the folder name; compare the content, not the
                # spelling (Oasis 13.12.: "W\u00fcste" in the original, "Wüste" after the rebuild - same text)
                out[f] = json.load(open(a, encoding="utf-8")) == json.loads(_umbenennen(open(b, encoding="utf-8").read(), name, track))
            else:
                out[f] = sha1_file(a) == sha1_file(b)
        return out
    finally:
        for p in (d, d + "_import_tmp"):
            shutil.rmtree(p, ignore_errors=True)
        if os.path.exists(datei):
            os.remove(datei)


def mehrere(liste, melde=print):
    """several recipes in one job (user 13.12., laptop: "Mehrfachimport"): [{"datei", "ordner"?, "ersetzen"?}]
    -> one summary line per track at the end, so nobody has to read eight logs"""
    erg = []
    mit = set()
    for e in liste:                               # tracks of this batch: a fence picture from one of them is no gap
        try:
            with zipfile.ZipFile(e["datei"]) as z:
                mit.add(e.get("ordner") or json.loads(z.read(MANIFEST).decode("utf-8"))["strecke"])
        except Exception:                        # noqa: BLE001 - checked again when it is imported
            pass
    for i, e in enumerate(liste, 1):
        f = os.path.basename(e["datei"])
        melde(f"Bauanleitung {i}/{len(liste)} ({100 * (i - 1) // max(1, len(liste))} %): {f} …")
        try:
            r = importieren(e["datei"], e.get("ordner") or None, melde, bool(e.get("ersetzen")), mitgebracht=mit)
            pl = r.get("platz") or {}
            platz_text = (f" – Platz {pl['platz']} belegt ({pl['belegt']}), bitte selbst auf einen Platz ziehen"
                          if pl and not pl.get("gesetzt") else "")
            if r["level_gleich"] and r["texturen_gleich"] and not r["andere_version"]:
                erg.append(("≈" if platz_text else "✔", r["ordner"], "gleich wie beim Absender" + platz_text))
            else:
                teile = ([] if r["level_gleich"] else ["Strecke weicht vom Absender ab"]) + \
                        ([] if r["texturen_gleich"] else ["Texturen weichen ab"]) + \
                        (["andere Version: " + ", ".join(r["andere_version"][:3]) +
                          (f" und {len(r['andere_version']) - 3} weitere" if len(r["andere_version"]) > 3 else "")]
                         if r["andere_version"] else [])
                tipp = neu_einlesen_text(r.get("andere_spiele") or []) if r["andere_version"] else ""
                erg.append(("≈", r["ordner"], "gebaut, aber " + "; ".join(teile) + platz_text +
                            (" – " + tipp if tipp else "")))
        except zipfile.BadZipFile:
            erg.append(("✘", f, "keine Bauanleitung von BOOST (Datei beschädigt oder falsche Datei)"))
            melde(f"NICHT GELADEN {f}: keine Bauanleitung von BOOST")
        except Abbruch as x:
            erg.append(("✘", f, str(x)))
            melde(f"NICHT GELADEN {f}: {x}")
        except Exception as x:                      # noqa: BLE001 - one broken file must not stop the others
            erg.append(("✘", f, f"Fehler: {x}"))
            melde(f"NICHT GELADEN {f}: Fehler: {x}")
    melde("")
    melde(f"Ergebnis: {sum(z != '✘' for z, _n, _t in erg)} gebaut, davon {sum(z == '≈' for z, _n, _t in erg)} mit Hinweis, "
          f"{sum(z == '✘' for z, _n, _t in erg)} nicht geladen")
    for z, n, t in erg:
        melde(f"  {z} {n}: {t}")
    return erg


def main(a):
    if len(a) >= 2 and a[0] == "export":
        exportieren(a[1], a[2] if len(a) > 2 else None)
    elif len(a) >= 3 and a[0] == "export1":            # one recipe for alle(): reason in one line, exit 2
        try:
            exportieren(a[1], a[2], lambda x: print(x, flush=True))
        except Abbruch as e:
            print("ABBRUCH: %s" % str(e).replace("\n", " "), flush=True)
            sys.exit(2)
    elif len(a) >= 2 and a[0] == "import":
        ers = "--ersetzen" in a
        a = [x for x in a if x != "--ersetzen"]
        importieren(a[1], a[2] if len(a) > 2 else None, ueberschreiben=ers)
    elif len(a) >= 2 and a[0] == "nachbau":           # rebuild check, hidden: bauanleitung.py nachbau <strecke> ...
        schlecht = 0
        for t in a[1:]:
            try:
                r = nachbau_pruefen(t, melde=lambda x: None)
                schlecht += not all(r.values())
                print(("✔" if all(r.values()) else "✘"), t, ", ".join(f"{k} {'gleich' if v else 'ANDERS'}" for k, v in r.items()), flush=True)
            except Abbruch as e:
                schlecht += 1
                print("✘", t, e, flush=True)
        if schlecht:
            sys.exit(1)
    elif len(a) >= 2 and a[0] == "mehrere":            # list file from BOOST (job bauanleitung_import_mehrere)
        with open(a[1], encoding="utf-8") as f:
            erg = mehrere(json.load(f))
        if any(z == "✘" for z, _n, _t in erg):
            sys.exit(1)
    elif len(a) >= 2 and a[0] == "status":
        print(json.dumps(status(a[1]), ensure_ascii=False))
    elif a and a[0] == "kopien":
        originale_als_kopien()
    elif a and a[0] == "alle":
        _ok, nein = alle(a[1] if len(a) > 1 else None)
        if nein:
            sys.exit(1)
    elif len(a) >= 2 and a[0] == "pruefen":
        m, liste = pruefen(a[1])
        for art, p, s, k, f in liste:
            print(f"{s:15s} {art:10s} {k or '?':7s} {p}" + (f"  <- {f}" if f else ""))
        for k, b, n in fehlende_spiele(liste):
            print(f"FEHLT: {b} ({n} Dateien)")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except Abbruch as e:
        print("ABBRUCH:", e)
        sys.exit(1)
