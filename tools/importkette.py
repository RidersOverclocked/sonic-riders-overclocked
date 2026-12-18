"""Import chain for other consoles (BOOST, 2026-12-06): Wii, Nintendo 3DS, Wii U -> library.

A game is opened as a stream of files (platform container), every file goes through the modules in
tools/import_module/ (archives, compression, models, textures, collision, course data). A module that
recognises a file reads it and hands back what it found: inner files (go through the chain again),
models, textures, collision, course data. Files no module knows are counted in a report
(strecken/_<key>/bericht.json) - so a modder sees which formats a game still needs.

Writing a module (see tools/import_module/LIESMICH.md):
    NAME = "my format"            shown in the report
    PRIO = 50                     lower runs first (archives 10, models 50)
    def erkenne(name, d): ...     -> True if this module reads the file (name = path inside the game)
    def lesen(name, d, ctx): ...  ctx.datei / ctx.modell / ctx.textur / ctx.kollision / ctx.kurs

Platforms:
    Wii       disc image (.iso .wbfs .rvz .wia .gcz .ciso): DolphinTool (comes with Dolphin) unpacks it,
              BOOST holds no keys
    3DS       decrypted .3ds / .cci / .cxi (NCSD / NCCH with the NoCrypto flag), RomFS read directly
    Wii U     decrypted game folder (code/ content/ meta/, as Cemu uses it)

    python tools/importkette.py erkennen <image | folder>
    python tools/importkette.py einlesen <image | folder> [--mod] [--nur <path part>] [--gc] [--tex-max 1024] [--disc-behalten]
        --gc: also write reduced copies (tools/verkleinern.py); --tex-max: longest texture side (0 = keep)
        --disc-behalten: keep the unpacked Wii disc in work/iso (normally removed after a full run)
"""
import importlib.util
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "strecken")
TEX_MAX = 1024                       # longest texture side in the library (--tex-max 0 = keep)
MODDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "import_module")
TIEFE = 8                                    # archives inside archives inside ...
SKIP_ENDUNG = (".thp", ".brstm", ".bcstm", ".bfstm", ".bfwav", ".bcwav", ".adx", ".sfd", ".h264", ".mp4", ".moflex",
               ".bars", ".bcsar", ".brsar", ".bfsar", ".mobiclip", ".mods", ".bnsf", ".ogg", ".wav", ".btsnd", ".rpl",
               ".rpx", ".rso", ".rel", ".dol", ".cro", ".crs", ".bmg", ".msbt", ".msbf", ".umsbt", ".txt", ".csv")


def kurz(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", s)[:80]


# ------------------------------------------------------------------ modules
_MODULE = None


def module():
    global _MODULE
    if _MODULE is None:
        ms = []
        for f in sorted(os.listdir(MODDIR)):
            if not f.endswith(".py") or f.startswith("_"):
                continue
            spec = importlib.util.spec_from_file_location("import_module_" + f[:-3], os.path.join(MODDIR, f))
            m = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(m)
            except Exception as ex:          # noqa: BLE001 - a broken modder module must not stop BOOST
                print("Modul %s nicht geladen: %s" % (f, ex))
                continue
            if hasattr(m, "erkenne") and hasattr(m, "lesen"):
                ms.append(m)
        ms.sort(key=lambda m: getattr(m, "PRIO", 50))
        _MODULE = ms
    return _MODULE


# ------------------------------------------------------------------ writers (numpy parts)
def _teile_np(parts):
    """parts [(tex, P[n,3,3], UV[n,3,2], C[n,3,4])] -> cleaned list (finite, non-empty)"""
    out = []
    for t, P, UV, C in parts:
        P = np.asarray(P, np.float32).reshape(-1, 3, 3)
        if not len(P):
            continue
        UV = np.asarray(UV, np.float32).reshape(-1, 3, 2) if UV is not None else np.zeros((len(P), 3, 2), np.float32)
        C = np.asarray(C, np.uint8).reshape(-1, 3, 4) if C is not None else np.full((len(P), 3, 4), 255, np.uint8)
        ok = np.isfinite(P).all((1, 2)) & np.isfinite(UV).all((1, 2))
        if not ok.all():
            P, UV, C = P[ok], UV[ok], C[ok]
        if len(P):
            out.append((t or "", P, UV, C))
    return out


def modelle_schreiben(out_base, modelle):
    """[(name, parts)] -> out_base.bin/.json (format of model_library.write_archive_models)"""
    vt = np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("c", "u1", 4)])
    tri_parts, mat_parts, index, count = [], [], [], 0
    for name, parts in modelle:
        parts = _teile_np(parts)
        if not parts:
            continue
        mats = sorted({p[0] for p in parts})
        mi = {m: i for i, m in enumerate(mats)}
        first = count
        lo, hi = np.full(3, 1e30), np.full(3, -1e30)
        for t, P, UV, C in parts:
            a = np.zeros((len(P), 3), vt)
            a["p"], a["uv"], a["c"] = P, UV, C
            tri_parts.append(a.tobytes())
            mat_parts.append(np.full(len(P), mi[t], "<u2").tobytes())
            count += len(P)
            lo, hi = np.minimum(lo, P.reshape(-1, 3).min(0)), np.maximum(hi, P.reshape(-1, 3).max(0))
        index.append({"name": name, "first": first, "count": count - first,
                      "bbox": [round(float(v), 2) for v in list(lo) + list(hi)], "materials": mats})
    if not index:
        return 0
    tb = b"".join(tri_parts)
    with open(out_base + ".bin", "wb") as f:
        f.write(tb)
        f.write(b"".join(mat_parts))
    json.dump({"triangles": count, "tri_material": len(tb), "models": index}, open(out_base + ".json", "w"))
    return len(index)


# ------------------------------------------------------------------ context
# a place, its collision and its course data often lie in separate files of one folder (Mario Kart 8:
# course_model.szs, course.kcl, course_muunt.byaml). The "verbund" drops such generic file names from the
# group so they belong together; archives holding everything (Mario Kart Wii course.szs) keep their name.
GENERISCH = re.compile(r"(_(course|stage|map|field|model|muunt|kcl|bg|data))+(_\d+)?$", re.I)


def verbund(g):
    v = GENERISCH.sub("", g or "")
    return v or g


def haupt_setzen(index):
    """per verbund: the biggest collision (not a reduced copy) is the main one"""
    groesste = {}
    for k, e in index.items():
        e.pop("haupt", None) if k.endswith("_kollision") else None
        if k.endswith("_kollision") and e.get("gruppe") and not e.get("gc_von"):
            v = e.get("verbund") or e["gruppe"]
            if e["triangles"] > groesste.get(v, ("", -1))[1]:
                groesste[v] = (k, e["triangles"])
    for k, _n in groesste.values():
        index[k]["haupt"] = True
    for k, e in index.items():                 # reduced copies follow their original
        if k.endswith("_kollision_gc") and e.get("gc_von") in index:
            e["haupt"] = index[e["gc_von"]].get("haupt", False)

class Kontext:
    """collects what the modules find for one game"""

    def __init__(self, key, melde=print, nur=None):
        self.key, self.melde, self.nur = key, melde, nur
        self.out = os.path.join(LIB, "_" + key)
        if not nur and os.path.isdir(self.out) and os.path.basename(self.out).startswith("_"):
            import shutil                     # full run: start clean (folder holds only generated data)
            shutil.rmtree(self.out, ignore_errors=True)
        elif nur and os.path.isfile(os.path.join(self.out, "index.json")):
            self.index = json.load(open(os.path.join(self.out, "index.json")))   # partial run: keep the rest
        self.tdir = os.path.join(self.out, "textures")
        self.mdir = os.path.join(self.out, "models")
        os.makedirs(self.tdir, exist_ok=True)
        os.makedirs(self.mdir, exist_ok=True)
        self.gruppe = "disc"
        self.modelle = {}                    # gruppe -> [(name, parts)]
        self.orte = []                       # (name, parts, gruppe, source)
        self.tex = {}                        # texture key (lower) -> png path
        self.tex_bare = {}                   # bare texture name (lower) -> key (first seen)
        self.bericht = {"unbekannt": {}, "gelesen": {}, "fehler": []}
        self.n = {"modelle": 0, "orte": 0, "kollision": 0, "texturen": 0, "kurse": 0, "dateien": 0}
        self.index = getattr(self, "index", {})   # 17.12.: a --nur run keeps the index loaded above (was reset here)
        self._tiefe = 0
        self._modul = None
        self._gesehen, self._ort_gesehen = set(), set()
        self._geschrieben = set()
        self.grau = {}                       # bare texture name (lower) -> True if grey (mask / light map)
        self._nachher = []

    # ---- called by the platform container
    def oberste(self, pfad, d):
        """a file of the game itself (top level): becomes the group of everything inside it"""
        if self.nur and self.nur.lower() not in pfad.lower():
            return
        alt = self.gruppe
        self.gruppe = kurz(re.sub(r"\.[A-Za-z0-9]{1,6}$", "", pfad))
        try:
            self.datei(pfad, d)
        finally:
            self.gruppe = alt
        self.gruppe_fertig()

    def oberste_pfad(self, rel, pfad):
        """a file of the game on disk: modules with erkenne_pfad / lesen_pfad read big containers without
        loading them (e.g. CRI CVM images of several GB); everything else is read and goes through the chain"""
        with open(pfad, "rb") as f:
            kopf = f.read(0x800)
        for m in module():
            if hasattr(m, "erkenne_pfad") and m.erkenne_pfad(rel, kopf):
                alt = self.gruppe
                self.gruppe = kurz(re.sub(r"\.[A-Za-z0-9]{1,6}$", "", rel))
                try:
                    m.lesen_pfad(rel, pfad, self)
                except Exception as ex:           # noqa: BLE001
                    self.bericht["fehler"].append("%s: %s (%s)" % (rel, ex.__class__.__name__, ex))
                    self.melde("  %s: übersprungen (%s)" % (rel, ex))
                finally:
                    self.gruppe = alt
                self.gruppe_fertig()
                return
        if self.nur and self.nur.lower() not in rel.lower():
            return
        if os.path.getsize(pfad) > 1 << 30:
            self.bericht["fehler"].append("%s: größer als 1 GB, übersprungen" % rel)
            return
        self.oberste(rel, open(pfad, "rb").read())

    def unter_gruppe(self, pfad, d):
        """a file inside a container that should be its own group (e.g. every file of a CVM image)"""
        if self.nur and self.nur.lower() not in pfad.lower():
            return
        alt = self.gruppe
        self.gruppe = kurz(re.sub(r"\.[A-Za-z0-9]{1,6}$", "", pfad))
        try:
            self.datei(pfad, d)
        finally:
            self.gruppe = alt
        self.gruppe_fertig()

    # ---- called by modules
    def datei(self, pfad, d):
        """a file (or a file inside an archive): through the chain"""
        if not d or self._tiefe > TIEFE:
            return
        self.n["dateien"] += 1
        if pfad.lower().endswith(SKIP_ENDUNG):
            return
        for m in module():
            try:
                ok = m.erkenne(pfad, d)
            except Exception:                 # noqa: BLE001
                ok = False
            if not ok:
                continue
            self._tiefe += 1
            vorher = self._modul
            self._modul = m
            try:
                m.lesen(pfad, d, self)
                n = getattr(m, "NAME", m.__name__)
                self.bericht["gelesen"][n] = self.bericht["gelesen"].get(n, 0) + 1
            except Exception as ex:           # noqa: BLE001 - one broken file must not stop the game
                self.bericht["fehler"].append("%s: %s (%s)" % (pfad, ex.__class__.__name__, ex))
                if len(self.bericht["fehler"]) < 30:
                    self.melde("  %s: übersprungen (%s)" % (pfad, ex))
            finally:
                self._tiefe -= 1
                self._modul = vorher
            return
        kopf = d[:4]
        art = kopf.decode("latin-1") if all(32 <= b < 127 for b in kopf) else kopf.hex()
        end = os.path.splitext(pfad)[1].lower() or "-"
        k = "%s %s" % (end, art)
        e = self.bericht["unbekannt"].setdefault(k, [0, 0, pfad])
        e[0] += 1
        e[1] += len(d)

    def textur(self, name, img, gruppe=None):
        """image -> textures/<gruppe>/<name>.png; returns the texture key"""
        if img is None:
            return None
        g = gruppe or self.gruppe
        key = kurz("%s__%s" % (g, name))
        if key.lower() in self.tex:
            return key
        d = os.path.join(self.tdir, g)
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, key + ".png")
        if TEX_MAX and max(img.size) > TEX_MAX:      # library cap (a Riders build uses 256 px at most)
            from PIL import Image
            f = TEX_MAX / max(img.size)
            img = img.resize((max(1, round(img.size[0] * f)), max(1, round(img.size[1] * f))), Image.LANCZOS)
        img.save(p)
        try:
            a = np.asarray(img.convert("RGB"), np.int16)[::4, ::4]
            self.grau.setdefault(kurz(name).lower(), bool(np.abs(a[..., 0] - a[..., 1]).max() < 8 and
                                                          np.abs(a[..., 1] - a[..., 2]).max() < 8))
        except Exception:                     # noqa: BLE001
            pass
        self.tex[key.lower()] = p
        self.tex_bare.setdefault(kurz(name).lower(), key)
        self.n["texturen"] += 1
        return key

    def nachher(self, fn):
        """run fn() at the end, when every file of the game is read (e.g. a model whose textures are in
        files read later); the group stays the same"""
        self._nachher.append((self.gruppe, fn))

    def ist_grau(self, name):
        """True / False if the texture is known (grey = mask or light map), None if not read yet"""
        return self.grau.get(kurz(name).lower())

    def tex_schluessel(self, name, gruppe=None):
        """texture key a material uses (resolved at the end against every texture of the game)"""
        return kurz("%s__%s" % (gruppe or self.gruppe, name)) if name else ""

    def modell(self, name, parts, ort=None, gruppe=None):
        """parts: [(texture key, P[n,3,3], UV[n,3,2], C[n,3,4])]; ort True: also a level (place)"""
        g = gruppe or self.gruppe
        parts = _teile_np(parts)
        if not parts:
            return
        import hashlib
        h = hashlib.sha1()
        for t, P, _UV, _C in parts:
            h.update(t.split("__", 1)[-1].encode())
            h.update(P.tobytes())
        h = h.hexdigest()
        if h in self._gesehen:                # the same model again (shared objects of many files)
            if ort and h not in self._ort_gesehen:
                self._ort_gesehen.add(h)
                self.orte.append(((g + "_" + kurz(name))[:90], parts, g, "%s:%s" % (self.key, name)))
            return
        self._gesehen.add(h)
        if ort:
            self._ort_gesehen.add(h)
        nm = kurz(name)
        self.modelle.setdefault(g, []).append((nm, parts))
        if ort:
            self.orte.append(((g + "_" + nm)[:90], parts, g, "%s:%s" % (self.key, name)))

    def kollision(self, name, tri, attr, gruppe=None):
        g = gruppe or self.gruppe
        import gc_nintendo
        tri = np.asarray(tri, np.float32)
        if not len(tri):
            return
        lv = (g + "_" + kurz(name))[:90]
        meta = gc_nintendo.kol_schreiben(self.out, lv, tri, np.asarray(attr), "%s:%s" % (self.key, name), self.key)
        self.index[lv + "_kollision"] = {"id": lv + "_kollision", "triangles": meta["triangles"], "gruppe": g,
                                         "verbund": verbund(g)}
        self.n["kollision"] += 1

    def kurs(self, name, daten, gruppe=None):
        """course data (start, driving line, item points, objects ...) -> kurse/<gruppe>.json"""
        g = gruppe or self.gruppe
        d = os.path.join(self.out, "kurse")
        os.makedirs(d, exist_ok=True)
        daten = dict(daten, quelle="%s:%s" % (self.key, name), gruppe=g, verbund=verbund(g))
        json.dump(daten, open(os.path.join(d, kurz(g + "_" + os.path.basename(name)) + ".json"), "w"), indent=0)
        self.n["kurse"] += 1

    # ---- writing
    def _aufloesen(self, t):
        if not t or t.lower() in self.tex:
            return t
        bare = t.split("__", 1)[-1].lower()
        return self.tex_bare.get(bare, t)

    def gruppe_fertig(self):
        g = self.gruppe if self.gruppe in self.modelle else None
        for gg in list(self.modelle):
            if g is None or gg == g:
                ms = self.modelle.pop(gg)
                self._offen = getattr(self, "_offen", [])
                self._offen.append((gg, ms))
        if sum(len(ms) for _, ms in getattr(self, "_offen", [])) > 400:
            self._offen_schreiben()

    def _offen_schreiben(self):
        for gg, ms in getattr(self, "_offen", []):
            alt = os.path.join(self.mdir, gg + ".json")
            if os.path.exists(alt) and alt in self._geschrieben:   # same group again (several files): append
                ms = _alte_modelle(os.path.join(self.mdir, gg)) + ms
            self.n["modelle"] += modelle_schreiben(os.path.join(self.mdir, gg), ms)
            self._geschrieben.add(alt)
        self._offen = []

    def _verweise_aufloesen(self):
        """material texture keys -> the texture as found anywhere in the game (textures of later files too)"""
        for j in self._geschrieben:
            if not os.path.exists(j):
                continue
            m = json.load(open(j))
            neu = False
            for e in m["models"]:
                r = [self._aufloesen(t) for t in e["materials"]]
                if r != e["materials"]:
                    e["materials"], neu = r, True
            if neu:
                json.dump(m, open(j, "w"))

    def fertig(self):
        import export_level
        self.gruppe_fertig()
        warte, self._nachher = self._nachher, []
        for g, fn in warte:
            alt, self.gruppe = self.gruppe, g
            try:
                fn()
            except Exception as ex:           # noqa: BLE001
                self.bericht["fehler"].append("%s (später): %s" % (g, ex))
            finally:
                self.gruppe = alt
            self.gruppe_fertig()
        self._offen_schreiben()
        self._verweise_aufloesen()
        for lv, parts, g, quelle in self.orte:
            parts = [(self._aufloesen(t), P, UV, C) for t, P, UV, C in parts]
            bilder = []
            for t in sorted({p[0] for p in parts}):
                p = self.tex.get(t.lower()) if t else None
                if p:
                    from PIL import Image
                    bilder.append((t, Image.open(p)))
            meta = export_level.write_level_np([(t, 0, P, UV, C) for t, P, UV, C in parts], ["visible"],
                                               os.path.join(self.out, lv), bilder, quelle, self.key)
            self.index[lv] = {"id": lv, "triangles": meta["triangles"], "gruppe": g, "verbund": verbund(g), "ort": True}
            self.n["orte"] += 1
        haupt_setzen(self.index)
        json.dump(self.index, open(os.path.join(self.out, "index.json"), "w"), indent=1)
        unb = sorted(self.bericht["unbekannt"].items(), key=lambda kv: -kv[1][1])
        self.bericht["unbekannt"] = {k: {"anzahl": v[0], "bytes": v[1], "beispiel": v[2]} for k, v in unb}
        self.bericht["zahlen"] = self.n
        json.dump(self.bericht, open(os.path.join(self.out, "bericht.json"), "w", encoding="utf-8"), indent=1,
                  ensure_ascii=False)
        self.melde("  %(orte)d Orte, %(kollision)d Kollisionen, %(modelle)d Modelle, %(texturen)d Texturen, "
                   "%(kurse)d Kursdaten aus %(dateien)d Dateien" % self.n)
        if unb:
            self.melde("  Unbekannte Formate (Bericht: strecken/_%s/bericht.json): %s" % (
                self.key, ", ".join("%s ×%d" % (k, v[0]) for k, v in unb[:8])))


def _alte_modelle(base):
    """models already written for a group -> [(name, parts)] (to append)"""
    j = json.load(open(base + ".json"))
    raw = open(base + ".bin", "rb").read()
    vt = np.dtype([("p", "<f4", 3), ("uv", "<f4", 2), ("c", "u1", 4)])
    tris = np.frombuffer(raw[:j["tri_material"]], vt).reshape(-1, 3)
    mats = np.frombuffer(raw[j["tri_material"]:], "<u2")
    out = []
    for m in j["models"]:
        s = slice(m["first"], m["first"] + m["count"])
        t, mm = tris[s], mats[s]
        parts = []
        for i, name in enumerate(m["materials"]):
            sel = mm == i
            if sel.any():
                parts.append((name, t["p"][sel], t["uv"][sel], t["c"][sel]))
        out.append((m["name"], parts))
    return out


# ------------------------------------------------------------------ platforms
def dolphin_tool():
    """EINE-DATEI.md 4a: 1. config "dolphintool", 2. next to the configured Dolphin.exe, 3. Programme, 4. PATH"""
    import projconf
    eigen = projconf.get("dolphintool", "")
    if eigen and os.path.isfile(eigen):
        return eigen
    d = projconf.get("dolphin", "")
    for p in ([os.path.join(os.path.dirname(d), "DolphinTool.exe"), os.path.join(os.path.dirname(d), "dolphin-tool")]
              if d else []) + [
            r"C:\Program Files\Dolphin\DolphinTool.exe", r"C:\Program Files\Dolphin-x64\DolphinTool.exe"]:
        if os.path.exists(p):
            return p
    import shutil
    return shutil.which("DolphinTool.exe") or shutil.which("dolphin-tool")


def _ctr_kopf(pfad):
    """-> (offset of the NCCH, header 0x200) or None"""
    with open(pfad, "rb") as f:
        h = f.read(0x200)
        base = 0
        if h[0x100:0x104] == b"NCSD":
            base = struct.unpack_from("<I", h, 0x120)[0] * 0x200
            f.seek(base)
            h = f.read(0x200)
        if h[0x100:0x104] != b"NCCH":
            return None
        return base, h


def erkennen(quelle):
    """-> {"plattform", "key", "name", "mod"} or raise ValueError"""
    if os.path.isdir(quelle):
        meta = os.path.join(quelle, "meta", "meta.xml")
        if os.path.isdir(os.path.join(quelle, "content")) and os.path.exists(meta):
            x = open(meta, encoding="utf-8", errors="replace").read()

            def tag(n):
                m = re.search(r"<%s[^>]*>([^<]*)</%s>" % (n, n), x)
                return m.group(1).strip() if m else ""
            code = tag("product_code").replace("WUP-P-", "") or tag("title_id")[-8:]
            name = tag("longname_de") or tag("longname_en") or os.path.basename(quelle)
            return {"plattform": "Wii U", "key": "wiiu_" + code.lower(), "name": name.replace("\n", " "),
                    "id": code, "mod": False}
        raise ValueError("Ordner nicht erkannt - erwartet: Wii-U-Spielordner mit code/, content/, meta/")
    k = _ctr_kopf(quelle)
    if k:
        base, h = k
        if not h[0x18F] & 4:
            raise ValueError("%s: verschlüsseltes 3DS-Abbild - bitte ein entschlüsseltes (z. B. mit GodMode9 "
                             "„decrypt“) wählen" % os.path.basename(quelle))
        code = h[0x150:0x160].split(b"\0")[0].decode("latin-1")
        name = _smdh_name(quelle, base, h) or code
        mod = h[:0x100] == bytes(0x100)
        return {"plattform": "3DS", "key": "3ds_" + code.split("-")[-1].lower(),
                "name": name, "id": code, "mod": mod}
    t = dolphin_tool()
    with open(quelle, "rb") as f:
        kopf = f.read(0x60)
    wii = kopf[0x18:0x1C] == bytes.fromhex("5d1c9ea3") or kopf[:4] in (b"WBFS", b"RVZ\x01", b"WIA\x01") or \
        quelle.lower().endswith((".wbfs", ".rvz", ".wia", ".ciso", ".gcz"))
    if not wii:
        raise ValueError("%s: kein Wii-, 3DS- oder Wii-U-Abbild" % os.path.basename(quelle))
    if not t:
        raise ValueError("Für Wii-Discs wird DolphinTool gebraucht (kommt mit Dolphin). Bitte in BOOST den "
                         "Dolphin-Ordner angeben.")
    r = subprocess.run([t, "header", "-i", quelle, "-j"], capture_output=True, text=True, errors="replace")
    try:
        j = json.loads(r.stdout)
    except ValueError:
        raise ValueError("DolphinTool kann %s nicht lesen: %s" % (os.path.basename(quelle), r.stderr.strip()[:200]))
    gid = j.get("game_id") or j.get("gameID") or ""
    if not gid:
        m = re.search(r'"[^"]*[Ii][Dd][^"]*"\s*:\s*"([A-Z0-9]{6})"', r.stdout)
        gid = m.group(1) if m else "UNBEKANNT"
    name = j.get("internal_name") or j.get("internalName") or gid
    gc = kopf[0x1C:0x20] == bytes.fromhex("c2339f3d") or (
        kopf[0x18:0x1C] != bytes.fromhex("5d1c9ea3") and "title_id" not in j)   # only Wii discs have a title id
    if gc:
        raise ValueError("%s: GameCube-Disc - als .iso über „Disc-Abbild / ROM einlesen“ wählen (komprimierte "
                         "Abbilder vorher in Dolphin: Rechtsklick → Konvertieren → ISO)" % os.path.basename(quelle))
    return {"plattform": "Wii", "key": "wii_" + gid.lower(), "name": name, "id": gid, "mod": None}


def _smdh_name(pfad, base, h):
    """English/German short title from the icon (ExeFS "icon")"""
    try:
        eo = base + struct.unpack_from("<I", h, 0x1A0)[0] * 0x200
        with open(pfad, "rb") as f:
            f.seek(eo)
            hd = f.read(0x200)
            for i in range(10):
                n = hd[i * 16:i * 16 + 8].split(b"\0")[0]
                off, size = struct.unpack_from("<II", hd, i * 16 + 8)
                if n == b"icon":
                    f.seek(eo + 0x200 + off)
                    s = f.read(size)
                    if s[:4] != b"SMDH":
                        return None
                    for lang in (2, 1):          # German, English
                        t = s[8 + lang * 0x200:8 + lang * 0x200 + 0x80].decode("utf-16le").split("\0")[0]
                        if t:
                            return t
    except (OSError, struct.error, UnicodeDecodeError):
        return None
    return None


def _wii_dateien(quelle, info, melde, nur):
    """DolphinTool unpacks the DATA partition -> work/iso/<key>/ ; yields (path, bytes)"""
    t = dolphin_tool()
    out = os.path.join(ROOT, "work", "iso", info["key"])
    info["entpackt"] = out
    files = os.path.join(out, "DATA", "files")
    if not os.path.isdir(files):
        melde("  Disc entpacken (DolphinTool) -> work/iso/%s" % info["key"])
        r = subprocess.run([t, "extract", "-i", quelle, "-o", out, "-g", "-q"], capture_output=True, text=True,
                           errors="replace")
        if not os.path.isdir(files):
            raise RuntimeError("DolphinTool konnte die Disc nicht entpacken: %s" % (r.stderr or r.stdout)[-300:])
    tik = os.path.join(out, "DATA", "ticket.bin")
    if info.get("mod") is None:
        info["mod"] = os.path.exists(tik) and open(tik, "rb").read(0x104)[4:0x104] == bytes(0x100)
    for dp, _dn, fs in os.walk(files):
        for f in sorted(fs):
            p = os.path.join(dp, f)
            yield os.path.relpath(p, files).replace("\\", "/"), p


class RomFS:
    """3DS RomFS (level 3 of the IVFC tree) inside an NCCH; files read on demand"""

    def __init__(self, pfad):
        base, h = _ctr_kopf(pfad)
        self.f = open(pfad, "rb")
        ro = base + struct.unpack_from("<I", h, 0x1B0)[0] * 0x200
        self.f.seek(ro)
        iv = self.f.read(0x60)
        if iv[:4] != b"IVFC":
            raise ValueError("keine RomFS")
        mhs = struct.unpack_from("<I", iv, 0x08)[0]
        bs = 1 << struct.unpack_from("<I", iv, 0x4C)[0]
        self.l3 = ro + ((0x60 + mhs + bs - 1) // bs) * bs
        self.f.seek(self.l3)
        hd = struct.unpack("<10I", self.f.read(40))
        self.f.seek(self.l3 + hd[3])
        self.dm = self.f.read(hd[4])
        self.f.seek(self.l3 + hd[7])
        self.fm = self.f.read(hd[8])
        self.fdo = hd[9]
        self.files = {}
        self._walk(0, "")

    def _walk(self, o, path):
        _par, _sib, child, ff, _nx, nl = struct.unpack_from("<6I", self.dm, o)
        p = path + "/" + self.dm[o + 24:o + 24 + nl].decode("utf-16le") if o else ""
        fo = ff
        while fo != 0xFFFFFFFF:
            _pr, sb, off, size, _nx2, nl2 = struct.unpack_from("<IIQQII", self.fm, fo)
            self.files[(p + "/" + self.fm[fo + 32:fo + 32 + nl2].decode("utf-16le")).lstrip("/")] = (off, size)
            fo = sb
        c = child
        while c != 0xFFFFFFFF:
            self._walk(c, p)
            c = struct.unpack_from("<I", self.dm, c + 4)[0]

    def read(self, name):
        off, size = self.files[name]
        self.f.seek(self.l3 + self.fdo + off)
        return self.f.read(size)


def _fingerabdruck(quelle):
    """short content mark so two mods with the same game id stay apart (size + start + end of the file)"""
    import hashlib
    h = hashlib.sha1()
    if os.path.isdir(quelle):
        for r, _d, fs in sorted(os.walk(quelle)):
            for f in sorted(fs)[:50]:
                h.update(("%s%d" % (f, os.path.getsize(os.path.join(r, f)))).encode())
        return h.hexdigest()[:8]
    n = os.path.getsize(quelle)
    with open(quelle, "rb") as f:
        h.update(str(n).encode())
        h.update(f.read(1 << 20))
        f.seek(max(0, n - (1 << 20)))
        h.update(f.read(1 << 20))
    return h.hexdigest()[:8]


def _als_mod(info, quelle):
    if not info["key"].startswith("mod_"):
        info["key"] = "mod_%s_%s" % (info["key"], _fingerabdruck(quelle))
    info["mod"] = True


def einlesen(quelle, melde=print, mod=False, nur=None, gc=False, disc_behalten=False):
    info = erkennen(quelle)
    if mod or info.get("mod"):
        _als_mod(info, quelle)
    t0 = time.time()
    if info["plattform"] == "Wii":
        liste = list(_wii_dateien(quelle, info, melde, nur))
        if info.get("mod"):
            _als_mod(info, quelle)
    melde("Spiel erkannt: %s (%s%s)" % (info["name"], info["plattform"], ", Mod" if info.get("mod") else ""))
    ctx = Kontext(info["key"], melde, nur)
    ctx.plattform = info["plattform"]
    if info["plattform"] == "Wii":
        for i, (rel, p) in enumerate(liste, 1):
            ctx.oberste_pfad(rel, p)
            if i % 200 == 0:
                melde("  %d / %d Dateien" % (i, len(liste)))
    elif info["plattform"] == "3DS":
        r = RomFS(quelle)
        namen = sorted(r.files)
        melde("  RomFS: %d Dateien" % len(namen))
        for i, n in enumerate(namen, 1):
            if nur and nur.lower() not in n.lower():
                continue
            ctx.oberste(n, r.read(n))
            if i % 500 == 0:
                melde("  %d / %d Dateien" % (i, len(namen)))
    else:
        c = os.path.join(quelle, "content")
        alle = []
        for dp, _dn, fs in os.walk(c):
            for f in sorted(fs):
                alle.append(os.path.join(dp, f))
        melde("  content: %d Dateien" % len(alle))
        for i, p in enumerate(alle, 1):
            rel = os.path.relpath(p, c).replace("\\", "/")
            if nur and nur.lower() not in rel.lower():
                continue
            ctx.oberste_pfad(rel, p)
            if i % 200 == 0:
                melde("  %d / %d Dateien" % (i, len(alle)))
    ctx.fertig()
    if gc:                                    # reduced copies at GameCube size (originals stay)
        import verkleinern
        verkleinern.spiel_verkleinern(info["key"], nur=None, melde=melde)
    if info.get("entpackt") and not nur and not disc_behalten:   # unpacked Wii disc is only an intermediate
        shutil.rmtree(info.pop("entpackt"), ignore_errors=True)
        melde("  entpackte Disc entfernt (work/iso)")
    info.pop("entpackt", None)
    _spiel_merken(info)
    melde("%s eingelesen in %.0f s" % (info["name"], time.time() - t0))
    return info


def _spiel_merken(info):
    """strecken/weitere_spiele.json: the game appears in BOOST's list and in the library index"""
    w = os.path.join(LIB, "weitere_spiele.json")
    alt = json.load(open(w, encoding="utf-8")) if os.path.exists(w) else {}
    zusatz = ", Mod" if info.get("mod") or info["key"].startswith("mod_") else ""
    alt[info["key"]] = {"name": info["name"], "name_en": info["name"], "plattform": info["plattform"] + zusatz,
                        "ids": [info.get("id", "")], "ordner": ["_" + info["key"]], "allgemein": True,
                        "konsole": info["plattform"], **({"mod": True} if zusatz else {})}
    json.dump(alt, open(w, "w", encoding="utf-8"), indent=1, ensure_ascii=False)


def main(a):
    mod = "--mod" in a
    gc = "--gc" in a
    global TEX_MAX
    if "--tex-max" in a:
        TEX_MAX = int(a[a.index("--tex-max") + 1])
    nur = a[a.index("--nur") + 1] if "--nur" in a else None
    a = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or a[i - 1] not in ("--nur", "--tex-max"))]
    if len(a) >= 2 and a[0] == "erkennen":
        print(json.dumps(erkennen(a[1]), ensure_ascii=False))
    elif len(a) >= 2 and a[0] == "einlesen":
        try:
            einlesen(a[1], mod=mod, nur=nur, gc=gc, disc_behalten="--disc-behalten" in sys.argv)
        except (ValueError, RuntimeError) as e:
            print("ABBRUCH:", e)
            sys.exit(1)
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
