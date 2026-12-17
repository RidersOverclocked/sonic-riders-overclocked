"""Analyse-Karte 16.12. abends: Figurenplatz-Beschreibung 0–31 für BOOST (Reiter „Charaktere“).
Schreibt bibliothek/plaetze.json (Format v1, siehe Notiz figuren-neu-1512.md Abschnitt 20) und
lokale Vorschaubilder bibliothek/vorschau/pNN_{symbol,portraet,name}.png (abgeleitet = Rechenschritt, nicht weitergeben).
Aufruf: TSGM_QUELLE=<orig. TSGM-Ordner> py figuren_plaetze.py"""
import os, sys, json
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER)
import super_bauen as SB
AUS = os.path.join(HIER, "bibliothek")
ORIG = ["Sonic", "Tails", "Knuckles", "Amy", "Jet", "Storm", "Wave", "Eggman", "Cream", "Rouge", "Shadow",
        "Super Sonic", "NiGHTS", "AiAi", "Ulala", "E-10000G", "E-10000R"]
ORIG_ID = ["sonic", "tails", "knuckles", "amy", "jet", "storm", "wave", "eggman", "cream", "rouge", "shadow",
           "supersonic", "nights", "aiai", "ulala", "e10000g", "e10000r"]
BUCHST = "STKAJMWECRDP012ZO"  # Dateibuchstabe je Originalfigur, aus gcosCharaParamTable Byte 3 (US) gelesen
FUT_ID = {"PP18": "supersonic_neu", "PT18": "super_tails", "PK18": "super_knuckles", "PA18": "super_amy", "PD18": "super_shadow",
          "PF18": "neo_metal_sonic", "PB00": "blaze", "PF00": "metal_sonic", "PH00": "chaos", "PL00": "cosmo", "PU00": "silver", "PV00": "vector"}


def typen():
    try:
        f = json.load(open(os.path.join(AUS, "figuren.json"), encoding="utf-8"))["figuren"]
        return {x["nr"]: x["werte"]["typ"] for x in f if x.get("quelle") == "riders_us" and isinstance(x.get("nr"), int)}
    except Exception:
        return {}


def _future_typ():
    """16.12.: Typ der neuen Figuren wie im Bau (figuren_bau.FUTURE_TYP), damit BOOST denselben Typ zeigt"""
    try:
        import figuren_bau
        return figuren_bau.FUTURE_TYP
    except Exception:                                    # noqa: BLE001
        return {}


def main(bilder=True, schreiben=True):
    import auswahl_bilder as AB
    ty = typen()
    plaetze = []
    for p in range(17):
        plaetze.append({"platz": p, "id": ORIG_ID[p], "name": ORIG[p], "art": "original", "buchstabe": BUCHST[p],
                        "werte_von": p, "typ": ty.get(p), "super": p == 11, "standard_gear": {"bild": AB.GB_ORIG[p], "name": AB.GN_ORIG[p]},
                        "modell": {"quelle": "riders_us", "datei": "P%s<gg>" % BUCHST[p]}, "bilder": "original"})
    if bilder:                                           # 16.12.: Vorschau der Originale (Symbol, Porträt, Name aus dem US-Menü)
        from PIL import Image
        v = os.path.join(AUS, "vorschau"); os.makedirs(v, exist_ok=True)
        PORTR = ["snc", "tail", "nuc", "amy", "jet", "storm", "wave", "egg", "crm", "rou", "shw", "snc", "ngt", "aiai", "ula", "com2", "com1"]
        NAME_ORIG = [72, 73, 74, 75, 76, 78, 77, 79, 80, 81, 82, 72, 85, 83, 84, 87, 86]
        SYM = {0: 59, 1: 58, 2: 62, 3: 56, 4: 60, 5: 61, 6: 55, 7: 57, 8: 64, 9: 63, 10: 65, 11: 59, 12: 70, 13: 69, 14: 71, 15: 66, 16: 67}
        namen = Image.open(os.path.join(AB.BILD, "02_ce_name_00.png")).convert("RGBA")
        dat = {f.split("_", 1)[1]: f for f in os.listdir(AB.BILD) if f[:2].isdigit()}
        for p in range(17):
            AB._us_symbol(SYM[p]).save(os.path.join(v, "p%02d_symbol.png" % p))
            Image.open(os.path.join(AB.BILD, dat["player_%s.png" % PORTR[p]])).convert("RGBA").resize((128, 128)).save(os.path.join(v, "p%02d_portraet.png" % p))
            k = NAME_ORIG[p] - 72; W, H = namen.size
            namen.crop((0, round(k * 0.0625 * H), round(0.6328125 * W), round((k + 1) * 0.0625 * H))).save(os.path.join(v, "p%02d_name.png" % p))
            plaetze[p]["vorschau"] = {x: "vorschau/p%02d_%s.png" % (p, x) for x in ("symbol", "portraet", "name")}
    figs, ers = AB.alle_figuren() if bilder else ({}, {})
    neu = {17: ("Mario", "X", 0, "S", ("dd", "mario_alle"))}
    neu.update(SB.BELEGUNG)
    for p in range(17, 32):
        if p not in neu:
            plaetze.append({"platz": p, "id": None, "art": "frei", "hinweis": "im Spiel nicht wählbar"}); continue
        name, zb, e, vb, (art, qn) = neu[p]
        sup = p in SB.SUPER
        plaetze.append({
            "platz": p, "id": "mario" if p == 17 else FUT_ID[qn], "name": name,
            "art": {"dd": "fremdfigur", "disc": "riders_us", "fut": "future_mod"}[art], "buchstabe": zb,
            "werte_von": e, "typ": "Super" if sup else (_future_typ().get("mario" if p == 17 else FUT_ID[qn]) or ty.get(e)), "typ_bits": 7 if sup else None, "super": sup,
            "standard_gear": {"bild": 224 if p == 17 else AB.GB_ORIG[e], "name": 225 if p == 17 else AB.GN_ORIG[e]},
            "eigenes_board": "Koopa Shell" if p == 17 else None,
            "modell": {"quelle": {"dd": "mkdd", "disc": "riders_us", "fut": "riders_future_mod"}[art], "datei": qn,
                       "vorlage_buchstabe": vb, "werkzeug": "fremdfigur.py (mario_alle)" if p == 17 else "koerper_tausch.alle",
                       "dateien": "P%s00..P%s75(+M), alle Gear-Dateien der Vorlage" % (zb, zb)},
            "bilder": {"werkzeug": "auswahl_bilder.alle_figuren",
                       "herkunft": "dd menu.arc" if p == 17 else ("US-Bild umgefärbt" if sup and p != 23 else "Future TSGME newchar/newicons/newnames")},
            "weitergabe": "nur Rezept" if art != "disc" else "Rezept",
        })
        if bilder and p in figs:
            v = os.path.join(AUS, "vorschau"); os.makedirs(v, exist_ok=True)
            b = figs[p]
            (b.get("symbol_bild") or AB.symbol(b)).save(os.path.join(v, "p%02d_symbol.png" % p))
            pb = b.get("portraet_bild"); (pb.resize((128, 128)) if pb else AB.portraet(b)).save(os.path.join(v, "p%02d_portraet.png" % p))
            (b.get("name_bild") or AB.namenszug(b)).crop((0, 0, 162, 32)).save(os.path.join(v, "p%02d_name.png" % p))
            plaetze[-1]["vorschau"] = {k: "vorschau/p%02d_%s.png" % (p, k) for k in ("symbol", "portraet", "name")}
    out = {"format": "figurenplaetze", "version": 1, "stand": "2026-12-16", "plaetze_gesamt": 32,
           "hinweis": "nur Verweise; Modelle/Bilder werden als Rechenschritt gebaut (super_bauen.py, ersatzfigur.py --alle)",
           "bau": {"modelle": "py super_bauen.py <disc/files> [plaetze]",
                   "rel_und_bilder": "TSGM_QUELLE=<orig TSGM> py ersatzfigur.py <Main_orig.rel> <aus.rel> --alle <disc/files>",
                   "tsgm_schreiben": "auswahl_bilder.dateien(disc, *alle_figuren(), schreiben=True)"},
           "plaetze": plaetze}
    if schreiben: json.dump(out, open(os.path.join(AUS, "plaetze.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


if __name__ == "__main__":
    o = main()
    print(len(o["plaetze"]), [x.get("id") for x in o["plaetze"][17:]])
