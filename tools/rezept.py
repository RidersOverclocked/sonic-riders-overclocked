"""Steps after baking (BOOST package 2 "Bauanleitung statt Spieldateien", 2026-12-05).

baukasten.bake() turns bauplan.json into level.bin/tex/, then the build scripts edit the baked level
(no-collision / water / kill flags, rail bars, models and areas placed in the Strecken-Editor, the
sky picture). These steps are not in the bauplan. So every such function is wrapped here: each
call is appended to <track>/nachschritte.json (bake() starts the list anew), and abspielen() redoes
bake + all steps, so a receiver rebuilds level.bin/tex/ from his own library.

Arguments are stored as JSON: numpy -> lists, the track folder -> "$dir", the route dict -> "$route"
(read from route.json when played back).
"""
import functools
import json
import os

import numpy as np

DATEI = "nachschritte.json"
_TIEFE = [0]
_FUNKTIONEN = {}


def _json(v, d):
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, (np.floating, np.integer)):
        return v.item()
    if isinstance(v, dict):
        if "points" in v and ("objects" in v or "scale" in v):
            return {"$route": True}
        return {k: _json(x, d) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_json(x, d) for x in v]
    if isinstance(v, str) and d and os.path.normcase(os.path.abspath(v)) == os.path.normcase(os.path.abspath(d)):
        return "$dir"
    return v


def neu(track_dir):
    with open(os.path.join(track_dir, DATEI), "w", encoding="utf-8") as f:
        json.dump({"version": 1, "schritte": []}, f)


def _merke(track_dir, name, args, kw):
    p = os.path.join(track_dir, DATEI)
    try:
        info = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError):
        info = {"version": 1, "schritte": []}
    info["schritte"].append({"schritt": name, "args": _json(list(args), track_dir), "kw": _json(kw, track_dir)})
    with open(p, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)


def schritt(name, dir_of):
    """decorator: records the call (outermost recorded call only); dir_of(args) -> track folder"""
    def deco(fn):
        @functools.wraps(fn)
        def wrap(*args, **kw):
            top = _TIEFE[0] == 0
            _TIEFE[0] += 1
            try:
                res = fn(*args, **kw)
            finally:
                _TIEFE[0] -= 1
            d = dir_of(args)
            if top and d:
                _merke(d, name, args, kw)
            return res
        _FUNKTIONEN[name] = wrap
        return wrap
    return deco


def _gleich(a, b):
    if type(a) is not type(b):
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            return abs(a - b) < 1e-6
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_gleich(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_gleich(x, y) for x, y in zip(a, b))
    if isinstance(a, float):
        return abs(a - b) < 1e-6
    return a == b


def verweise(track_dir, route_path=None):
    """arguments equal to a route.json entry -> {"$route": key} (the rails of a build are
    route["rail_paths"]): the steps then fit the stored route, also when the build script would
    compute it a little differently today"""
    p = os.path.join(track_dir, DATEI)
    info = json.load(open(p, encoding="utf-8"))
    route = json.load(open(route_path or os.path.join(track_dir, "route.json"), encoding="utf-8"))
    n = 0

    def ref(v):
        nonlocal n
        if isinstance(v, (list, dict)) and v and not (isinstance(v, dict) and "$route" in v):
            for k, rv in route.items():
                if isinstance(rv, (list, dict)) and _gleich(v, rv):
                    n += 1
                    return {"$route": k}
        return v
    for s in info["schritte"]:
        s["args"] = [ref(a) for a in s["args"]]
        s["kw"] = {k: ref(v) for k, v in s["kw"].items()}
    with open(p, "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    return n


def _zurueck(v, d, route):
    if isinstance(v, dict):
        if v.get("$route") is True:
            return route
        if isinstance(v.get("$route"), str):
            return route[v["$route"]]
        return {k: _zurueck(x, d, route) for k, x in v.items()}
    if isinstance(v, list):
        return [_zurueck(x, d, route) for x in v]
    if v == "$dir":
        return d
    if isinstance(v, str) and ("/" in v or "\\" in v or ":" in v or v.strip() in (".", "..")):
        # 07.12. (safety): a path in a step may only be a library path below strecken/ - no absolute path,
        # no drive, no ".." (a recipe from someone else must not reach other folders)
        r = v.replace("\\", "/")
        if r.startswith("/") or ":" in r or any(t in ("", ".", "..") for t in r.split("/")):
            raise ValueError("Unsicherer Pfad in einem Bauschritt: %r" % v)
    return v


def abspielen(track):
    """bake + all recorded steps -> level.bin/json, tex/, sky.png in strecken/<track>"""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import baukasten as bk
    import build_moonlit as bm           # noqa: F401  (registers mark_flags)
    import streckenbau as sb             # noqa: F401
    import sky_png                       # noqa: F401
    import sega_ce_kuerzen               # noqa: F401  (registers its step, SEGA Legends 15.12.)
    d = os.path.join(bk.LIB, track)
    info = json.load(open(os.path.join(d, DATEI), encoding="utf-8"))
    route = json.load(open(os.path.join(d, "route.json"), encoding="utf-8"))
    meta = bk.bake(track)                # starts nachschritte.json anew - the steps below write it again
    for s in info["schritte"]:
        if s.get("schritt") not in _FUNKTIONEN:
            raise ValueError("Unbekannter Bauschritt: %r" % s.get("schritt"))
        fn = _FUNKTIONEN[s["schritt"]]
        bm.DIR = sb.DIR = d
        args = [_zurueck(a, d, route) for a in s["args"]]
        kw = {k: _zurueck(v, d, route) for k, v in s["kw"].items()}
        fn(*args, **kw)
    with open(os.path.join(d, DATEI), "w", encoding="utf-8") as f:     # keep the stored list (route references)
        json.dump(info, f, indent=1)
    return meta
