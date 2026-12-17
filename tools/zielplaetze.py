"""Track slots: which track folder is built into which region / variant, and its name.

strecken/zielplaetze.json (written by Strecken-Editor.html):
  {"sets": 3,                                   # tracks per region (2 = original game)
   "plaetze": {"1-3": {"strecke": "meine_strecke", "name": "Meine Strecke"}, ...}}
Key "<region>-<variant>": region 1-8 (order of the course menu), variant 1..sets.
Variant 1 / 2 are the original stages <region> / <region + 8> (a track there replaces the
original), variant 3 is "<region>X", 4 "<region>Y", ... (archive suffix letters).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.environ.get("BOOST_ZIELPLAETZE") or os.path.join(ROOT, "strecken", "zielplaetze.json")   # env: test layouts
REGIONS = [("Stadt", "Metal City", "Night Chase"), ("Canyon", "Splash Canyon", "Red Canyon"),
           ("Fabrik", "Egg Factory", "Ice Factory"), ("Höhle", "Green Cave", "White Cave"),
           ("Wüste", "Sand Ruins", "Dark Desert"), ("Babylon Garden", "Babylon Garden", "Sky Road"),
           ("Digital", "Digital Dimension", "Babylon Guardian"), ("SEGA", "SEGA Carnival", "SEGA Illusion")]
SUFFIXES = "XYZW"               # variant 3, 4, 5, 6
GAME_MAX_SETS = 5               # entries of the patched course menu (2 originals + X, Y, Z; 3 rows, scrolling)


def load():
    if not os.path.exists(PATH):
        return {"sets": 3, "plaetze": {}}
    cfg = json.load(open(PATH, encoding="utf-8"))
    cfg.setdefault("sets", 3)
    cfg.setdefault("plaetze", {})
    return cfg


def stage_of(region, variant):
    """stage number whose code / course data the slot uses (region-specific behaviour)"""
    return region + 8 if variant == 2 else region


def archive_name(region, variant):
    """stage archive file on the disc: '1', '9', '1X', '1Y', ..."""
    if variant == 1:
        return str(region)
    if variant == 2:
        return str(region + 8)
    return "%d%s" % (region, SUFFIXES[variant - 3])


def slots(cfg=None):
    """[(region, variant, track folder, name)] of all used slots, sorted"""
    cfg = cfg or load()
    out = []
    for key, v in cfg["plaetze"].items():
        if not v.get("strecke"):
            continue
        region, variant = (int(x) for x in key.split("-"))
        out.append((region, variant, v["strecke"], v.get("name") or v["strecke"]))
    return sorted(out)


def name_of(region, variant, cfg=None):
    for r, v, _t, n in slots(cfg):
        if (r, v) == (region, variant):
            return n
    return None
