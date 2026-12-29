"""Analyse-Karte 16.12.: gemeinsamer Bau-Einstieg für neue Figurenplätze (17–31), für Schnellwechsel US und ISO-Bau US.

Liest <projekt>/figuren/plaetze.json (Format „figurenplaetze“ v1, Notiz figuren-neu-1512.md Abschnitt 20).
Ohne belegte Plätze, mit Schalter aus oder ohne Datei ändert nichts etwas: rel() gibt die Bytes unverändert zurück,
dateien() liefert {}. Damit bleibt der Bau bitgleich (Nachweis: py figuren_bau.py <projekt> --pruefen).

Schalter zum Abschalten (Rückfall Release):  Umgebung OC_FIGUREN=0   oder   "aus": true im Kopf von plaetze.json.

Einbindung in build_overclocked.py (nur US, nicht Future) – macht die BOOST-Karte/Hauptkarte:
    import figuren_bau as FB                        # sys.path: work/spielfunktionen/figuren
    # in build_code(), NACH apply_rel_patches (so live geprüft: Figuren auf dem Overclocked-REL):
    rel = patches_us.apply_rel_patches(open(r(REL_SRC), "rb").read(), rel_p)
    rel = FB.rel(ROOT, rel, r("extracted_us/files"))
    # nach menu_variant.build(...) (files enthält dann die TSGM-Einträge):
    files.update(FB.dateien(ROOT, r("extracted_us/files"), menue={k: r(v) for k, v in files.items() if k.startswith("TSGM")}))

Quellspiele: Future-Figuren aus projconf rom_future (Basis-ISO Future) bzw. eigener Kopie, Mario aus Mario Kart DD
(projconf rom_dd bzw. eigene Kopie). Fehlt ein Spiel, entfallen dessen Plätze mit Meldung; der Bau läuft weiter.
Abgeleitete Dateien (Modelle, Bilder, Menü) liegen nur lokal in <projekt>/figuren/_gebaut/ (nicht weitergeben).
"""
import os, sys, json, shutil, hashlib, struct

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import figuren_ort as ORT  # noqa: E402
WURZEL = ORT.ROOT

VERSION = 11  # 17.12. 11: Haken Menü-Hüfthöhe (Körper-Vorlage), Angriff Lv1–3 (+0x1074), Mehrspieler-/Abstandskarte (+0x1075); 16.12. 10: Typ wie Future (FUTURE_TYP/typ_fest); 9: Verhalten/Bewegungen aus Future (verhalten_von); 8: eigene Stimmen (10*.DAT aus Future); 7: Ergebnis-Namen/Gesichter (GTS* 7. Textur); 6: Kartensymbole (GTS*); 5: Gewichtsformat Typ 8 in fremdfigur
ORIG_BUCHST = "STKAJMWECRDP012ZO"          # gcosCharaParamTable Byte 3, US (gelesen)
SPRACHEN = "EFGIJS"
TEILE_START = 206                          # Teilezahl der Auswahlszene (Original und menu_variant geprüft)

# Rezepte je Figur-id: (Spiel, Quelldatei, Vorlage-Buchstabe für Körperanpassung, Bild-Schlüssel)
REZEPT = {
    "mario":           ("dd", None, "S", ("mario", None)),
    "supersonic_neu":  ("us", "PP18", "S", ("super", 18)),
    "super_tails":     ("future", "PT18", "T", ("super", 19)),
    "super_knuckles":  ("future", "PK18", "K", ("super", 20)),
    "super_amy":       ("future", "PA18", "A", ("super", 21)),
    "super_shadow":    ("future", "PD18", "D", ("super", 22)),
    "neo_metal_sonic": ("future", "PF18", "S", ("super", 23)),
    "blaze":           ("future", "PB00", "W", ("future", 24)),
    "metal_sonic":     ("future", "PF00", "S", ("future", 25)),
    "chaos":           ("future", "PH00", "S", ("future", 26)),
    "cosmo":           ("future", "PL00", "C", ("future", 27)),
    "silver":          ("future", "PU00", "D", ("future", 28)),
    "vector":          ("future", "PV00", "K", ("future", 29)),
}
# 16.12.: eigenes Standard-Board aus Future (Board-Modelle EXGxx, gleicher Raum wie Knoten 2) – nur Gear 00
BOARD_EXG = {"blaze": "EXGF2", "metal_sonic": "EXGF1", "neo_metal_sonic": "EXGF1", "chaos": "EXGF5",
             "cosmo": "EXGFF", "silver": "EXGF3", "vector": "EXGF7", "super_shadow": "EXGEA"}
# 16.12. abends (freigegeben): Verhalten + Bewegungen nach Futures Bauvorlage (gleicher Aufbau der Bewegungssätze, gezählt).
# id -> (verhalten_von 0–16, Future-Bewegungsbuchstabe oder None = US-Dateien der Bauvorlage). Werte/Typ/Stimme/Farbe bleiben werte_von.
VERHALTEN = {"metal_sonic": (10, "F"), "neo_metal_sonic": (10, "F"), "blaze": (4, "B"), "chaos": (2, "H"),
             "cosmo": (6, "L"), "vector": (5, "V"), "silver": (12, "U"),
             "super_amy": (3, "A"), "super_shadow": (10, "D"), "super_knuckles": (2, "K")}
# 16.12. abends: Typ wie in Future (Futures Figurenzeilen, main.dol Datei-Offset 0xEC540, Byte 0). Feld "typ_fest"
# (Speed/Fly/Power) im Eintrag geht vor. Ohne Eintrag: Typ der Werte-Figur (werte_von).
FUTURE_TYP = {"metal_sonic": "Speed", "neo_metal_sonic": "Speed", "blaze": "Speed", "silver": "Fly",
              "chaos": "Power", "vector": "Power"}
TYP_NR = {"Speed": 0, "Fly": 1, "Power": 2}


def _typ(e):
    t = e.get("typ_fest") or FUTURE_TYP.get(e["id"])
    return TYP_NR.get(t)


# 18.12. (1.0.1 Punkt 11): Angriffsart (gpActionAttack-Index) – Super Sonic wie das Original 11 (leer = greift nicht an)
ANGRIFF = {"supersonic_neu": 11}
BEWEGUNG = {}   # 16.12. 13:20: "supersonic_neu": "P" verworfen – PP-Bewegungen stürzen auf dem Motorrad ab (0x8045AF68); Sonic-Bewegungen + PP18-Modell laufen
SPIEL_DATEI = {"future": "Overclocked auf Riders Future.iso", "dd": "Mario Kart Double Dash.iso"}
FUT_TSGM_GRUPPE = 0x9C50


def _log(*a):
    print("[Figuren]", *a, flush=True)


# ---------------------------------------------------------------- Belegung
def belegung(projekt):
    """-> (liste der belegten Einträge >=17, grund_wenn_aus)"""
    if os.environ.get("OC_FIGUREN", "1") == "0":
        return [], "Schalter OC_FIGUREN=0"
    p = os.path.join(projekt, "figuren", "plaetze.json")
    if not os.path.exists(p):                     # 1.0.1 (22.12., Nutzer „Alles leer in 1.0.1“): ohne eigene Belegung keine neuen Figuren;
        return [], "keine eigene Belegung (figuren/plaetze.json)"   # die Nutzer belegen 17–31 selbst (früher F4: Standardbelegung)
    else:
        d = json.load(open(p, encoding="utf-8"))
    if d.get("aus"):
        return [], "plaetze.json: aus"
    if d.get("format") != "figurenplaetze" or d.get("version") != 1:
        raise ValueError("figuren/plaetze.json: Format/Version unbekannt")
    out = [e for e in d.get("plaetze", []) if isinstance(e.get("platz"), int) and 17 <= e["platz"] <= 31 and e.get("id")]
    return out, None if out else "keine Plätze belegt"


def standard_belegung():
    """Standardbelegung der Plätze 17–31 aus dem Code (figuren_plaetze/super_bauen): nur Rezeptfelder, keine Spieldaten."""
    import figuren_plaetze as FP
    d = FP.main(bilder=False, schreiben=False)
    d.update({"format": "figurenplaetze", "version": 1, "art": "standard"})
    return d


def aktiv(projekt):
    return bool(belegung(projekt)[0])


# ---------------------------------------------------------------- Quellspiele
def _spiel_pfad(spiel):
    try:
        import projconf
        k = {"future": "rom_future", "dd": "rom_dd"}[spiel]
        p = projconf.get(k)
        if p and os.path.exists(p):
            return p
    except Exception:
        pass
    p = os.path.join(WURZEL, "work", "spielfunktionen", "isos", SPIEL_DATEI[spiel])
    if os.path.exists(p):
        return p
    return _dd_gefunden() if spiel == "dd" else None


DD_IDS = (b"GM4E01", b"GM4P01", b"GM4J01")
_DD_SUCHE = []      # Ergebnis je Prozess merken (die Suche öffnet Discs)


def _dd_gefunden():
    """1.0.1 (22.12., Nutzer „Ja, in 1.0.1“): rom_dd fehlt (z. B. Double Dash vor dem 16.12. eingelesen) -> eine früher
    eingelesene Disc (config musik_abbilder) oder eine im ROM-Ordner nehmen. Nur lesen, config bleibt unverändert.
    Nur echte GameCube-Abbilder (.iso/.gcm) mit GM4E01/P01/J01, deren MRAM.arc Mario enthält."""
    if _DD_SUCHE:
        return _DD_SUCHE[0]
    gefunden = None
    try:
        import musik_spiele as MS
        kandidaten = list(MS.abbilder_gemerkt())
        try:
            kandidaten += list(MS._kandidaten(MS.ordner_standard()))
        except Exception:
            pass
        # Originaldisc vor Mods (z. B. „Double Dash Extended“, gleiche ID, größer): volle GC-Disc = 1 459 978 240 Byte zuerst,
        # sonst Reihenfolge behalten (gemerkte vor ROM-Ordner). Mario-Dateien waren am 22.12. in Original und 2 Mods bytegleich.
        def _rang(p):
            try:
                return 0 if os.path.getsize(p) == 1459978240 else 1
            except OSError:
                return 2
        for p in sorted(dict.fromkeys(kandidaten), key=_rang):
            if _ist_dd(p):
                gefunden = p
                break
    except Exception as e:
        _log("DD-Suche:", e)
    _DD_SUCHE.append(gefunden)
    if gefunden:
        _log("Mario-Quelle (ohne rom_dd gefunden):", gefunden)
    return gefunden


def _ist_dd(p):
    try:
        if not p.lower().endswith((".iso", ".gcm")) or not os.path.isfile(p):
            return False
        import gcm, gc_nintendo as gn
        with open(p, "rb") as f:
            if f.read(6) not in DD_IDS:
                return False
            for n, o, s in gcm.read_fst(f):
                if n == "MRAM.arc":
                    f.seek(o)
                    return "driver/mario/driver.bmd" in gn.rarc(f.read(s))
        return False
    except Exception:
        return False


def _quellen_einrichten():
    """quellen_skelett.hole(<iso-name>, datei) auf die gefundenen Spielpfade lenken"""
    import quellen_skelett as qs, gcm
    pfade = {SPIEL_DATEI[s]: _spiel_pfad(s) for s in SPIEL_DATEI}

    def hole(iso, name):
        p = pfade.get(iso) or os.path.join(qs.ISOS, iso)
        with open(p, "rb") as f:
            for n, o, s in gcm.read_fst(f):
                if n == name:
                    f.seek(o); return f.read(s)
        raise KeyError(name)
    qs.hole = hole
    return pfade


def pruefe_eintraege(eintraege):
    """Buchstaben/Rezepte/Spiele prüfen -> (gültige, meldungen)"""
    ok, meld, gesehen = [], [], {}
    for e in sorted(eintraege, key=lambda x: x["platz"]):
        r = REZEPT.get(e["id"])
        b = e.get("buchstabe")
        if not r:
            meld.append("Platz %d (%s): kein Bau-Rezept, entfällt" % (e["platz"], e["id"])); continue
        if r[0] in SPIEL_DATEI and not _spiel_pfad(r[0]):
            meld.append("Platz %d (%s): Spiel %s fehlt, entfällt" % (e["platz"], e["id"], r[0])); continue
        if not b or len(b) != 1 or b in ORIG_BUCHST or b in gesehen:
            meld.append("Platz %d (%s): Buchstabe %r ungültig/doppelt, entfällt" % (e["platz"], e["id"], b)); continue
        w = e.get("werte_von", 0)
        if not isinstance(w, int) or not 0 <= w <= 16:
            meld.append("Platz %d: werte_von %r ungültig -> 0" % (e["platz"], w)); e = dict(e, werte_von=0)
        gesehen[b] = e["platz"]
        ok.append(e)
    return ok, meld


def _stimmen(ok, us_files=None):
    """16.12.: eigene Stimmen je Platz (stimmen.py); Tondateien + Sätze aus dem Future-Abbild des Nutzers.
    -> (info, neue VOICE_E.AFS-Bytes oder None)"""
    import stimmen as SM, quellen_skelett as qs
    _quellen_einrichten()
    info = SM.plan(ok, qs.hole)
    us = us_files or os.path.join(ORT.ROOT, "extracted_us", "files")
    afs = SM.afs_bauen(info, open(os.path.join(us, SM.AFS), "rb").read(), qs.hole)
    return info, afs


def _ist_super(e):
    return bool(e.get("super")) or e.get("typ_bits") == 7


# ---------------------------------------------------------------- Bilder (Rechenschritt)
def _cache(projekt, *teile):
    p = os.path.join(projekt, "figuren", "_gebaut", *teile)
    os.makedirs(p, exist_ok=True)
    return p


def _texturen_png(tsgm_pfad, ordner, mit_nummer):
    import riders, gctex, dolphin_tex as dt
    d = open(tsgm_pfad, "rb").read()
    if riders.is_compressed(d): d = riders.decompress(d)
    arch = [g for g in riders.read_archive(d) if g["id"] == FUT_TSGM_GRUPPE][0]["files"][5]
    n0 = struct.unpack_from(">H", arch, 0)[0]
    offs = struct.unpack_from(">%dI" % n0, arch, 4)
    for i, (nm, fmt, w, h, body, tlut, _m) in enumerate(dt.gvr_textures(arch)):
        g = arch[offs[i]:]; j = g.find(b"GVRT"); pf = g[j + 0xA] >> 4
        nm = nm.replace("\\", "/").rsplit("/", 1)[-1].rsplit(".gvr", 1)[0]
        name = "%02d_%s" % (i, nm) if mit_nummer else nm
        gctex.decode(fmt, w, h, body, tlut, pf).save(os.path.join(ordner, name + ".png"))


def bilder_vorbereiten(projekt, us_files):
    """US- und Future-Menübilder als PNG in _gebaut/bilder_us, _gebaut/bilder_future (nur wenn fehlend)"""
    import auswahl_bilder as AB, quellen_skelett as qs, tempfile
    bu = _cache(projekt, "bilder_us")
    if not os.path.exists(os.path.join(bu, "01_ce_icon.png")):
        _texturen_png(os.path.join(us_files, "TSGMG"), bu, True)
    AB.BILD = bu
    AB.QUELLE = us_files
    if _spiel_pfad("future"):
        bf = _cache(projekt, "bilder_future")
        if not os.path.exists(os.path.join(bf, "newicons.png")):
            t = os.path.join(tempfile.gettempdir(), "fb_TSGME")
            open(t, "wb").write(qs.hole(SPIEL_DATEI["future"], "TSGME"))
            _texturen_png(t, bf, False)
        AB.FUT = bf


def figuren_bilder(eintraege):
    import auswahl_bilder as AB
    figs, ers = {}, {}
    for e in eintraege:
        art, k = REZEPT[e["id"]][3]
        b = AB.mario_bilder() if art == "mario" else AB.super_bilder(k) if art == "super" else AB.future_bilder(k)
        if e.get("name") and e["name"].upper() != b["name"]:          # in BOOST umbenannt -> Namenszug neu zeichnen
            b = dict(b, name=e["name"].upper()); b.pop("name_bild", None); b.setdefault("farbe", (255, 255, 255))
        figs[e["platz"]] = b
        ers[e["platz"]] = e.get("werte_von", 0)
    return figs, ers


# ---------------------------------------------------------------- REL
def rel(projekt, rel_bytes, us_files):
    """_Main.rel (nach patches_us) -> mit Figurenplätzen. Unverändert, wenn nichts belegt/aus."""
    ein, grund = belegung(projekt)
    if not ein:
        _log("aus (%s) – REL unverändert" % grund)
        return rel_bytes
    _quellen_einrichten()
    ok, meld = pruefe_eintraege(ein)
    for m in meld: _log(m)
    if not ok:
        _log("keine baubaren Plätze – REL unverändert")
        return rel_bytes
    import auswahl_bilder as AB, ersatzfigur as EF
    bilder_vorbereiten(projekt, us_files)
    figs, ers = figuren_bilder(ok)
    teile = AB.dateien(us_files, figs, schreiben=False, ersatz=ers)
    if teile["n_alt"] != TEILE_START:
        raise ValueError("Auswahlszene hat %d Teile statt %d" % (teile["n_alt"], TEILE_START))
    teile["super"] = {e["platz"] for e in ok if _ist_super(e)}
    neu, ber = EF.rel_bauen(bytes(rel_bytes), {e["platz"]: e["werte_von"] for e in ok},
                            {e["platz"]: e["buchstabe"] for e in ok}, {e["platz"] for e in ok}, teile,
                            bewegung_map={e["platz"]: ORIG_BUCHST.index(BEWEGUNG[e["id"]]) for e in ok if e["id"] in BEWEGUNG},
                            karten={e["platz"] for e in ok}, ergebnis={e["platz"] for e in ok},
                            stimmen=_stimmen(ok, us_files)[0],
                            verhalten_map={e["platz"]: _verhalten(e)[0] for e in ok},
                            typ_map={e["platz"]: _typ(e) for e in ok if _typ(e) is not None},
                            koerper_map={e["platz"]: ORIG_BUCHST.index(REZEPT[e["id"]][2]) for e in ok},
                            angriff_map={e["platz"]: ANGRIFF[e["id"]] for e in ok if e["id"] in ANGRIFF})
    json.dump({"teile": {k: (sorted(v) if isinstance(v, set) else v) for k, v in teile.items()},
               "plaetze": [e["platz"] for e in ok]}, open(os.path.join(_cache(projekt), "teile.json"), "w"), default=str)
    _log("REL: Plätze %s, Super %s, %s" % ([e["platz"] for e in ok], sorted(teile["super"]), ber))
    return neu


# ---------------------------------------------------------------- Dateien
def _modelle(projekt, e, us_files):
    """P<b><gg>[M] + Bewegungen P<b>{B,O,P,S} -> {iso_name: pfad}"""
    import koerper_tausch as kt, quellen_skelett as qs, tempfile
    spiel, qn, vb, _b = REZEPT[e["id"]]
    zb = e["buchstabe"]
    z = _cache(projekt, "modelle", "%s_%s" % (e["id"], zb))
    marke = os.path.join(z, "_fertig_v%d" % VERSION)
    if not os.path.exists(marke):
        for f in os.listdir(z): os.remove(os.path.join(z, f))
        if e["id"] == "mario":
            import fremdfigur as ff
            fremd = ff.mario()
            for f in sorted(os.listdir(us_files)):
                if f.startswith("P" + vb) and f[2:4].isdigit() and len(f) in (4, 5):
                    ff.baue_datei(os.path.join(us_files, f), os.path.join(z, "P" + zb + f[2:]), ff.FIGUR_TEX[vb], fremd)
        else:
            if spiel == "us":
                q = os.path.join(us_files, qn)
            else:
                q = os.path.join(tempfile.gettempdir(), "fb_" + qn)
                open(q, "wb").write(qs.hole(SPIEL_DATEI[spiel], qn))
            bd = kt.exg_board(BOARD_EXG[e["id"]]) if e["id"] in BOARD_EXG else None
            kt.alle(q, us_files, vb, z, zb, bd, knoten_ganz=(e["id"] == "supersonic_neu"))   # 16.12.: gleiches Skelett -> ganzer Knotenblock
        if e["id"] == "supersonic_neu":
            # 16.12.: Körpertausch zerfranst die Stacheln (Rennen); PP18 hat dasselbe Skelett und schon Blue Star ->
            # Standard-Board-Datei unverändert aus dem Original (andere Gears bleiben Körpertausch, Prüfung offen)
            shutil.copyfile(os.path.join(us_files, "PP18"), os.path.join(z, "P" + zb + "00"))
        open(marke, "w").write(e["id"])
        _log("Modelle gebaut:", e["id"], zb, len(os.listdir(z)) - 1, "Dateien")
    out = {f: os.path.join(z, f) for f in os.listdir(z) if f.startswith("P" + zb)}
    vv, fb = _verhalten(e)
    if fb:                                       # 16.12. abends: Futures eigene Bewegungen (nur Rezept: aus dem Abbild des Nutzers)
        import quellen_skelett as qs
        zm = _cache(projekt, "bewegungen", "%s_%s" % (e["id"], zb))
        for s in "BOPS":
            pf = os.path.join(zm, "P" + zb + s)
            if not os.path.exists(pf):
                try:
                    open(pf, "wb").write(qs.hole(SPIEL_DATEI["future"], "P" + fb + s))
                except KeyError:
                    continue
            out["P" + zb + s] = pf
        if all("P" + zb + s in out for s in "BOPS"):
            return out
        _log("Platz %d: Future-Bewegungen P%s* unvollständig – Bewegungen der Bauvorlage" % (e["platz"], fb))
    wb = BEWEGUNG.get(e["id"], ORIG_BUCHST[vv])   # Bewegungen der Verhaltensfigur
    for s in "BOPS":
        q = os.path.join(us_files, "P" + wb + s)
        if os.path.exists(q):
            out["P" + zb + s] = q
    for s, (spender, bew, sg) in BEWEGUNG_TAUSCH.get(e["id"], {}).items():
        if e["id"] not in BEWEGUNG and "P" + zb + s in out:
            pf = _bewegung_tauschen(projekt, e, out["P" + zb + s], os.path.join(us_files, "P" + ORIG_BUCHST[spender] + sg),
                                    vv, spender, s, bew, us_files, sg)
            if pf:
                out["P" + zb + s] = pf
    return out


# 23.12. (1.0.1, Nutzer: „während des Boosts fliegt er aber nicht, sondern spielt die Animation eines Angriffs ab“):
# Angriffsart 11 lässt beim Boost Bewegung 0x22 spielen. Die Bewegungsdatei kommt aber von der Verhaltensfigur (Sonic),
# dort ist 0x22 ein Angriffsteil. Darum in P<zb><Gear> den Eintrag für 0x22 aus Super Sonics Datei (Figur 11) einsetzen.
# id -> {Gear-Buchstabe: (Spender-Figur, Bewegung, Spender-Gear)}. Super Sonic hat keine Schuh-/Motorrad-Listen, darum
# kommt der Eintrag für alle drei Gear-Arten aus PPO (Board, Eintrag 27); Ziel: O 27, S 4, B 5 (Sonics Listen).
# Schuhe/Motorrad 23.12. abends, Nutzer: „Ja, bitte einbauen und eine neue ISO erstellen.“ (live geprüft, Analyse-Karte)
BEWEGUNG_TAUSCH = {"supersonic_neu": {"O": (11, 0x22, "O"), "S": (11, 0x22, "O"), "B": (11, 0x22, "O")}}
GEAR_SPALTE = {"O": 0, "S": 1, "B": 2}            # Spalten von copau8ExclusiveMotion (Board, Schuhe, Motorrad)


def _bewegungsliste(us_files, figur, gear):
    """Bewegungsnummern je Archiv-Eintrag aus copau8ExclusiveMotion (Original-_Main.rel, 0xFF = Ende) -> list|None"""
    import funk_us
    raw = open(os.path.join(us_files, "_Main.rel"), "rb").read()
    us = funk_us._relmod().Rel(raw, bss_base=0x81000000)
    tab = json.load(open(os.path.join(HIER, "plaetze_us.json"), encoding="utf-8"))
    tab = tab if isinstance(tab, list) else tab.get("tabellen", tab)
    q = [x for x in tab if isinstance(x, dict) and x.get("name") == "copau8ExclusiveMotion"][0]
    o = us.addr[q["abschnitt"]] + q["us_abstand"] - us.base + q["element"] * figur + 4 * GEAR_SPALTE[gear]
    p = struct.unpack_from(">I", us.mem, o)[0]
    if not p:
        return None
    d = bytes(us.mem[p - us.base:p - us.base + 256])
    return list(d[:d.index(0xFF)])


def _bewegung_tauschen(projekt, e, quelle, spender_datei, figur, spender, gear, bew, us_files, spender_gear=None):
    """Kopie von quelle, Eintrag von bew durch den Eintrag aus spender_datei ersetzt -> Pfad (None = nicht möglich)"""
    import riders
    spender_gear = spender_gear or gear
    lq, ls = _bewegungsliste(us_files, figur, gear), _bewegungsliste(us_files, spender, spender_gear)
    if not lq or not ls or bew not in lq or bew not in ls or not os.path.exists(spender_datei):
        _log("Platz %d: Bewegung 0x%X (%s) nicht tauschbar – Datei bleibt" % (e["platz"], bew, gear))
        return None
    iq, i_s = lq.index(bew), ls.index(bew)
    roh = riders.decompress(open(quelle, "rb").read())
    qa = riders.read_archive(roh)
    sa = riders.read_archive(riders.decompress(open(spender_datei, "rb").read()))
    if riders.write_archive(qa) != roh:
        raise ValueError("Bewegungsarchiv %s: Rundweg ungleich" % os.path.basename(quelle))
    qa[0]["files"][iq] = sa[0]["files"][i_s]
    pf = os.path.join(_cache(projekt, "bewegungen", "%s_%s" % (e["id"], e["buchstabe"])), "P" + e["buchstabe"] + gear)
    open(pf, "wb").write(riders.compress(riders.write_archive(qa)))
    _log("Platz %d: P%s%s Bewegung 0x%X Eintrag %d <- P%s%s Eintrag %d" % (e["platz"], e["buchstabe"], gear, bew, iq,
                                                                         ORIG_BUCHST[spender], spender_gear, i_s))
    return pf


def _verhalten(e):
    """-> (verhalten_von, Future-Bewegungsbuchstabe|None). Feld verhalten_von im Eintrag geht vor (dann US-Bewegungen)."""
    v = e.get("verhalten_von")
    if isinstance(v, int) and 0 <= v <= 16:
        return v, None
    nur = os.environ.get("OC_VERHALTEN_NUR")       # Test: nur diese ids (Komma-Liste)
    if e["id"] in VERHALTEN and os.environ.get("OC_VERHALTEN", "1") != "0" and (not nur or e["id"] in nur.split(",")):
        return VERHALTEN[e["id"]]
    return e.get("werte_von", 0), None


def dateien(projekt, us_files, menue=None):
    """{iso_name: lokaler_pfad} für Modelle, Bewegungen und Menü (TSGM*). {} wenn aus/leer.
    menue: {"TSGMx": pfad} der vom Bau schon ersetzten Menüdateien (menu_variant); sonst Originale aus us_files."""
    ein, grund = belegung(projekt)
    if not ein:
        _log("aus (%s) – keine Dateien" % grund)
        return {}
    _quellen_einrichten()
    ok, meld = pruefe_eintraege(ein)
    if not ok:
        return {}
    import auswahl_bilder as AB, riders
    bilder_vorbereiten(projekt, us_files)
    out = {}
    for e in ok:
        out.update(_modelle(projekt, e, us_files))
    figs, ers = figuren_bilder(ok)
    soll = json.load(open(os.path.join(_cache(projekt), "teile.json")))["teile"] if os.path.exists(os.path.join(_cache(projekt), "teile.json")) else None
    zm = _cache(projekt, "menue")
    for s in SPRACHEN:
        name = "TSGM" + s
        q = (menue or {}).get(name) or os.path.join(us_files, name)
        d = open(q, "rb").read()
        komp = riders.is_compressed(d)
        if komp: d = riders.decompress(d)
        gr = riders.read_archive(d)
        g = [x for x in gr if x["id"] == FUT_TSGM_GRUPPE][0]
        f = list(g["files"])
        f[4], f[5], erg = AB.szene_aendern(f[4], f[5], figs, ers)
        if soll and {k: {str(a): b for a, b in v.items()} if isinstance(v, dict) else v for k, v in erg.items()} != \
                {k: v for k, v in soll.items() if k != "super"}:
            raise ValueError("%s: Bildteile weichen vom REL ab (Menüdatei geändert?)" % name)
        g["files"] = f
        neu = riders.write_archive(gr)
        if komp: neu = riders.compress(neu)
        p = os.path.join(zm, name); open(p, "wb").write(neu)
        out[name] = p
    # 16.12. nachmittags: Minikarten-Symbole (GTS*, Textur Game2D_00) – passend zu karten= im REL
    import kartensymbole as KS
    kb = {p: KS.bild(b.get("symbol_bild") or AB.symbol(b)) for p, b in figs.items()}
    out.update(KS.dateien(us_files, kb, _cache(projekt, "gts")))
    import ergebnisbild as EB                    # 16.12.: Ergebnis-Namen/Gesichter als 7. Textur (auf die Kartensymbol-GTS)
    out.update(EB.dateien(_cache(projekt, "gts"), figs, lambda b: b.get("symbol_bild") or AB.symbol(b), _cache(projekt, "gts")))
    zs = _cache(projekt, "stimmen")              # 16.12.: Tondateien der eigenen Stimmen (neue Dateinamen)
    info, afs = _stimmen(ok, us_files)
    for i in info.values():
        for n, d in i.get("dateien", {}).items():
            pf = os.path.join(zs, n); open(pf, "wb").write(d); out[n] = pf
    if afs:                                      # VOICE_E.AFS = Original + 3 Sätze je Future-Figur
        pf = os.path.join(zs, "VOICE_E.AFS"); open(pf, "wb").write(afs); out["VOICE_E.AFS"] = pf
    _log("Dateien:", len(out), "(Modelle/Bewegungen/Menü/Spielgrafik/Stimmen)")
    return out


# ---------------------------------------------------------------- Katalog für BOOST
def katalog(projekt, us_files=None, bilder=True):
    """<projekt>/figuren/katalog.json (Struktur wie plaetze.json v1) + Vorschaubilder in figuren/_gebaut/vorschau/
    (Rechenschritt aus den eigenen Spielen; vorschau-Pfade relativ zum Katalog). Figuren ohne Spiel: "fehlt": "<spiel>"."""
    import figuren_plaetze as FP
    us_files = us_files or os.path.join(projekt, "extracted_us", "files")
    vorlage = FP.main(bilder=False, schreiben=False)                       # Felder/Plätze (ohne Bilder)
    eintraege = [e for e in vorlage["plaetze"] if e.get("id")]
    if bilder:
        _quellen_einrichten()
        bilder_vorbereiten(projekt, us_files)
    vz = _cache(projekt, "vorschau")
    for e in eintraege:
        if e["platz"] < 17:
            continue
        r = REZEPT.get(e["id"])
        if not r:
            continue
        if r[0] in SPIEL_DATEI and not _spiel_pfad(r[0]):
            e["fehlt"] = r[0]; e.pop("vorschau", None); continue
        if bilder:
            import auswahl_bilder as AB
            figs, _e = figuren_bilder([e])
            b = figs[e["platz"]]
            (b.get("symbol_bild") or AB.symbol(b)).save(os.path.join(vz, "%s_symbol.png" % e["id"]))
            pb = b.get("portraet_bild"); (pb.resize((128, 128)) if pb else AB.portraet(b)).save(os.path.join(vz, "%s_portraet.png" % e["id"]))
            (b.get("name_bild") or AB.namenszug(b)).crop((0, 0, 162, 32)).save(os.path.join(vz, "%s_name.png" % e["id"]))
            e["vorschau"] = {k: "_gebaut/vorschau/%s_%s.png" % (e["id"], k) for k in ("symbol", "portraet", "name")}
    vorlage["format"], vorlage["version"] = "figurenplaetze", 1
    vorlage["art"] = "katalog"
    vorlage["plaetze"] = eintraege
    os.makedirs(os.path.join(projekt, "figuren"), exist_ok=True)
    json.dump(vorlage, open(os.path.join(projekt, "figuren", "katalog.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return vorlage


# ---------------------------------------------------------------- Prüfung
def _sha(b): return hashlib.sha1(b).hexdigest()[:16]


def pruefen(projekt):
    """Nachweis: ohne Belegung / mit Schalter aus bleibt alles bitgleich."""
    src = os.path.join(projekt, "extracted_us", "files")
    alt = open(os.path.join(src, "_Main.rel"), "rb").read()
    erg = []
    alt_env = os.environ.get("OC_FIGUREN")
    os.environ["OC_FIGUREN"] = "0"
    r0 = rel(projekt, alt, src); d0 = dateien(projekt, src)
    erg.append(("Schalter OC_FIGUREN=0", _sha(r0) == _sha(alt) and r0 is alt, d0 == {}))
    if alt_env is None: os.environ.pop("OC_FIGUREN")
    else: os.environ["OC_FIGUREN"] = alt_env
    ein, grund = belegung(projekt)
    if not ein:
        r1 = rel(projekt, alt, src); d1 = dateien(projekt, src)
        erg.append(("ohne Belegung (%s)" % grund, r1 is alt, d1 == {}))
    for name, a, b in erg:
        print("%-40s REL bitgleich: %s  keine Dateien: %s" % (name, a, b))
    return all(a and b for _n, a, b in erg)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Figurenplätze bauen (Analyse-Karte)")
    ap.add_argument("projekt")
    ap.add_argument("ziel", nargs="?", help="Testordner <disc>/files: REL + Dateien dort einspielen (nur Testkopie!)")
    ap.add_argument("--pruefen", action="store_true", help="Nachweis bitgleich ohne Belegung/Schalter aus")
    ap.add_argument("--katalog", action="store_true", help="figuren/katalog.json + Vorschaubilder schreiben")
    a = ap.parse_args()
    if a.katalog:
        k = katalog(a.projekt); print(len(k["plaetze"]), "Einträge im Katalog"); sys.exit(0)
    if a.pruefen:
        sys.exit(0 if pruefen(a.projekt) else 1)
    src = os.path.join(a.projekt, "extracted_us", "files")
    neu = rel(a.projekt, open(os.path.join(src, "_Main.rel"), "rb").read(), src)
    dat = dateien(a.projekt, src)
    if a.ziel:
        open(os.path.join(a.ziel, "_Main.rel"), "wb").write(neu)
        for k, v in dat.items():
            shutil.copyfile(v, os.path.join(a.ziel, k))
        _log("eingespielt in", a.ziel, len(dat), "Dateien + _Main.rel")
