"""Funktionen des Spiels im US-REL finden (Figuren-Bau).

Beim Bau (auch beim Community-Nutzer) gilt: keine PAL-Dateien. Die eigene Zahlentabelle figuren_adressen.json enthält
je Funktion nur Zahlen:
  - PAL-Startadresse und Größe (aus unserer Analyse; nur zum Umrechnen der Stellen-Angaben im Code),
  - den Abstand im US-Code-Abschnitt (Hinweis, wo sie liegt),
  - Prüfsummen (SHA-1, gekürzt) über die ersten KOPF Befehlswörter und über die ganze Funktion, Relocation-Felder
    jeweils ausgeblendet.
finde() prüft die Prüfsumme am Hinweis-Abstand des übergebenen REL. Weicht sie ab (anderer Overclocked-Stand), sucht es
die eine Stelle mit gleicher Prüfsumme im ganzen Code-Abschnitt (bei mehreren entscheidet die ganze Funktion);
keine oder mehrere -> Fehler (Bau ohne Figuren).

Bei uns (Analyse) wird die Tabelle aus PAL-Symbolen + PAL-REL per Mustersuche neu erzeugt:
    py funk_us.py --tabelle <US-REL>          (braucht work/plf_symbols.json und extracted/files/_Main.rel)
    py funk_us.py <name> ...                  -> US-Adressen im Original-US-REL des Projekts"""
import hashlib, json, os, struct, sys
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
TABELLE = os.path.join(HIER, "figuren_adressen.json")
KOPF = 12
MASKE = {1: 0, 2: 0xFFFF0000, 3: 0xFFFF0000, 4: 0xFFFF0000, 5: 0xFFFF0000, 6: 0xFFFF0000, 10: 0xFC000003, 11: 0xFFFF0003, 13: 0xFC000003}

_us = _usmask = None
_bn = {}          # name -> (PAL-Start, Größe, Abschnitt); aus der Tabelle (oder PAL-Symbolen bei --tabelle)
_tab = None
_cache = {}


def _relmod():
    import figuren_ort  # noqa: F401 (tools/ in sys.path)
    import rel as relmod
    return relmod


def _maske(R):
    m = {}
    for (w, t, mo, sc, S) in R.relocs:
        m[w & ~3] = MASKE.get(t, 0)
    return m


def _woerter(R, mk, a, n):
    return [struct.unpack_from(">I", R.mem, a + 4 * i - R.base)[0] & mk.get(a + 4 * i, 0xFFFFFFFF) for i in range(n)]


def _pruef(ws):
    return hashlib.sha1(b"".join(struct.pack(">I", x) for x in ws)).hexdigest()[:16]


def _tabelle():
    global _tab
    if _tab is None:
        if not os.path.isfile(TABELLE):
            raise RuntimeError("figuren_adressen.json fehlt (Figuren-Werkzeug unvollständig)")
        d = json.load(open(TABELLE, encoding="utf-8"))
        if d.get("format") != "figuren_adressen" or d.get("version") != 1:
            raise RuntimeError("figuren_adressen.json: Format/Version unbekannt")
        _tab = d
        for n, e in d["funktionen"].items():
            _bn.setdefault(n, (e["pal"], e["groesse"], 1))
    return _tab


def setze_us(raw):
    """Suche auf das tatsächlich gebaute REL (Bytes) stellen."""
    global _us, _usmask
    _us = _relmod().Rel(raw, bss_base=0x81000000)
    _usmask = _maske(_us)
    _cache.clear()
    _tabelle()


def _lade():
    """Kompatibel zum alten Aufruf: ohne setze_us das Original-US-REL des Projekts (nur Analyse/Kommandozeile)."""
    if _us is None:
        p = os.environ.get("FIGUREN_US_REL") or os.path.join(__import__("figuren_ort").ROOT, "extracted_us", "files", "_Main.rel")
        setze_us(open(p, "rb").read())
    _tabelle()


def finde(name):
    _lade()
    if name in _cache:
        return _cache[name]
    e = _tabelle()["funktionen"].get(name)
    if not e:
        raise KeyError("Funktion %s nicht in figuren_adressen.json" % name)
    so, ss, _x = _us.sections[1]
    b = _us.addr[1]
    a = b + e["us_abstand"]
    if a + 4 * KOPF <= b + ss and _pruef(_woerter(_us, _usmask, a, KOPF)) == e["kopf"]:
        _cache[name] = a
        return a
    alle = _woerter(_us, _usmask, b, ss // 4)            # anderer Stand: eindeutige Stelle mit gleicher Prüfsumme suchen
    roh = b"".join(struct.pack(">I", x) for x in alle)
    treffer = [b + 4 * i for i in range(len(alle) - KOPF)
               if hashlib.sha1(roh[4 * i:4 * i + 4 * KOPF]).hexdigest()[:16] == e["kopf"]]
    if len(treffer) > 1:                                 # gleicher Anfang mehrfach: ganze Funktion vergleichen
        n = e["groesse"] // 4
        treffer = [t for t in treffer if t + 4 * n <= b + ss and _pruef(_woerter(_us, _usmask, t, n)) == e["voll"]]
    if len(treffer) != 1:
        raise ValueError("%s: %d Treffer im US-REL (erwartet 1)" % (name, len(treffer)))
    _cache[name] = treffer[0]
    return treffer[0]


def stelle(name, pal_adr):
    """PAL-Adresse in einer Funktion -> US-Adresse (gleiche Verschiebung innerhalb der Funktion)."""
    a = _tabelle()["funktionen"][name]
    if not a["pal"] <= pal_adr < a["pal"] + a["groesse"]:
        raise ValueError("%s: Stelle %08X außerhalb der Funktion" % (name, pal_adr))
    return finde(name) + (pal_adr - a["pal"])


# ---------------------------------------------------------------- nur Analyse: Tabelle aus PAL neu erzeugen
def _pal_finde(pal, palmask, bn, us, usmask, name):
    a, s, _ = bn[name]
    n = s // 4
    muster = _woerter(pal, palmask, a, n)
    so, ss, _x = us.sections[1]
    b = us.addr[1]
    us_alle = _woerter(us, usmask, b, ss // 4)
    k = min(n, KOPF)
    treffer = []
    for i in range(len(us_alle) - k):
        if us_alle[i:i + k] == muster[:k]:
            gleich = sum(1 for x, y in zip(us_alle[i:i + n], muster) if x == y)
            treffer.append((gleich / n, b + 4 * i))
    treffer.sort(reverse=True)
    if not treffer or (len(treffer) > 1 and treffer[1][0] > 0.9 * treffer[0][0]):
        raise ValueError("%s: Treffer %s" % (name, [(round(g, 2), hex(q)) for g, q in treffer[:3]]))
    return treffer[0][1], muster


def benoetigte():
    """(Funktion, PAL-Stelle oder None) – alle Stellen, die der Figuren-Bau braucht (Quelle: Code + anker_index.json)."""
    import ersatzfigur as EF
    st = [(f, off) for f, off in EF.lese_stellen()] + [EF.HAKEN] + [(f, o) for f, o, _rb in EF.BOARD_STELLEN]
    st += [("CharaSelect_Task", None), ("SetEmptyModel", None), ("TM2D_CharaIcon", None), ("TM2D_CharaSelEntry", None)]
    return st


def tabelle_schreiben(us_rel_pfad):
    import figuren_ort  # noqa: F401
    import plfsym
    relmod = _relmod()
    pal, bn, _ = plfsym.load()
    us = relmod.Rel(open(us_rel_pfad, "rb").read(), bss_base=0x81000000)
    palmask, usmask = _maske(pal), _maske(us)
    namen = sorted({f for f, _o in benoetigte()})
    out = {}
    for n in namen:
        a, muster = _pal_finde(pal, palmask, bn, us, usmask, n)
        k = min(len(muster), KOPF)
        assert k == KOPF, n
        out[n] = {"pal": bn[n][0], "groesse": bn[n][1], "us_abstand": a - us.addr[1],
                  "kopf": _pruef(_woerter(us, usmask, a, KOPF)),
                  "voll": _pruef(_woerter(us, usmask, a, bn[n][1] // 4))}
    for f, off in benoetigte():                          # Stellen wie früher prüfen: Befehl PAL == US (ohne Reloc-Feld)
        if off is None: continue
        pa = bn[f][0] + off
        ua = us.addr[1] + out[f]["us_abstand"] + off
        w1 = _woerter(pal, palmask, pa, 1)[0]; w2 = _woerter(us, usmask, ua, 1)[0]
        if w1 != w2: raise ValueError("%s+%X: Befehl abweichend %08X/%08X" % (f, off, w1, w2))
    d = {"format": "figuren_adressen", "version": 1, "kopf_woerter": KOPF,
         "hinweis": "eigene Analyse: nur Adressen/Abstände und Prüfsummen, keine Spieldaten (funk_us.py --tabelle)",
         "funktionen": out}
    json.dump(d, open(TABELLE, "w", encoding="utf-8"), indent=1)
    return d


if __name__ == "__main__":
    if sys.argv[1:2] == ["--tabelle"]:
        d = tabelle_schreiben(sys.argv[2])
        print(len(d["funktionen"]), "Funktionen ->", TABELLE)
    else:
        for n in sys.argv[1:]:
            print(n, hex(finde(n)))
