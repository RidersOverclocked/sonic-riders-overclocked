"""One call for every import build script (plan "jede Strecke als Bauanleitung", 2026-12-13):

    bauen(name, ziel_ordner=None, eingaben_ordner=None)        in build_mkdd / build_set2 / build_set3 /
    python tools/<skript>.py <name> --ziel <ordner> [--eingaben <ordner>]      build_import / karte_aus_spiel

ziel_ordner: the script writes only there (level.bin/json, route.json, textures ...); default = the track
folder as before. eingaben_ordner: the track's own inputs (route.json with the editor's changes, nachschritte,
import_quelle.json, verlauf_linie.json ...); default = the track folder. If both differ, the inputs are copied
into the target first, then the script builds there. Library parts are read from strecken/_<spiel>/ only.
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")
OHNE = shutil.ignore_patterns("testfahrten", "spuren", ".vor_*")


def ziel_vorbereiten(ordner, ziel_ordner=None, eingaben_ordner=None):
    """-> absolute target folder (inputs copied in). ordner = the track's folder name in strecken/"""
    quelle = os.path.abspath(eingaben_ordner or os.path.join(LIB, ordner))
    ziel = os.path.abspath(ziel_ordner or quelle)
    if os.path.normcase(ziel) != os.path.normcase(quelle):
        if not os.path.isdir(quelle):
            raise FileNotFoundError(quelle)
        shutil.copytree(quelle, ziel, ignore=OHNE, dirs_exist_ok=True)
    return ziel


def mit_tabelle(tab, key, bauen, ziel_ordner=None, eingaben_ordner=None):
    """scripts with a table {key: {"ordner": ...}} (build_mkdd KURSE, build_set2/3 STRECKEN)"""
    if not ziel_ordner and not eingaben_ordner:
        return bauen(key)
    k = tab[key]
    alt = k["ordner"]
    ziel = ziel_vorbereiten(alt, ziel_ordner, eingaben_ordner)
    k["ordner"] = ziel                           # os.path.join(LIB, absolute) = absolute
    try:
        return bauen(key)
    finally:
        k["ordner"] = alt


def cli(argv):
    """argv -> (names, ziel, eingaben); --ziel/--eingaben only with exactly one name"""
    a = list(argv)
    ziel = eingaben = None
    if "--ziel" in a:
        i = a.index("--ziel")
        ziel = a[i + 1]
        del a[i:i + 2]
    if "--eingaben" in a:
        i = a.index("--eingaben")
        eingaben = a[i + 1]
        del a[i:i + 2]
    if (ziel or eingaben) and len(a) != 1:
        raise SystemExit("--ziel/--eingaben gelten für genau eine Strecke")
    return a, ziel, eingaben


def verlauf_pfad(out, standard):
    """course line drafts: the copy in the track folder (verlauf_linie.json / verlauf.json) wins over
    work/verlauf_vorschlaege (own work belongs into the track folder, so a recipe carries it)"""
    eigen = os.path.join(out, "verlauf_linie.json" if standard.endswith("_verlauf_linie.json") else "verlauf.json")
    return eigen if os.path.exists(eigen) else standard
