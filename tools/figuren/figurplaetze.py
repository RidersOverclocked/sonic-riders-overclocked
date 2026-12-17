"""Weg B (Analyse-Karte 16.12.): Figurentabellen im US-_Main.rel auf N Plätze (Standard 32) verlegen.

Vorgehen (eigener Code, nur auf Kopien in work/spielfunktionen anwenden):
  * neuer REL-Abschnitt 5 (Daten) direkt vor der Relocation-Liste (bleibt so im festen Teil, OSLinkFixed gibt ihn nicht frei)
  * darin je Tabelle N Einträge: 0..16 = Original, 17..N-1 = Kopie der Vorlagefigur (Standard Sonic = 0) oder aus einem Rezept
  * gleichinhaltliche Tabellen (4× saPlayerNodeData) teilen sich eine neue Tabelle
  * jede Relocation (eigenes Modul), deren Ziel in einer alten Tabelle liegt, zeigt danach auf Abschnitt 5 (+ gleicher Abstand)
  * Zeiger INNERHALB verlegter Tabellen (Relocations, deren Ort in der Tabelle liegt) werden mitkopiert
Am Spielcode ändert sich nichts; Grenzen (17) und Auswahlmenü sind ein eigener Schritt.

    py figurplaetze.py <in_rel> <out_rel> [--plaetze 32] [--vorlage 0] [--pruefen]
"""
import argparse, json, os, struct, sys
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import figuren_ort as ORT  # noqa: E402
WURZEL = ORT.ROOT
sys.path.insert(0, os.path.join(WURZEL, "tools"))
import rel as relmod  # noqa: E402

R_DOLPHIN_NOP, R_DOLPHIN_SECTION, R_DOLPHIN_END = 201, 202, 203
NEU_SEC = 5
ALT = 17


def relocs_lesen(raw):
    """-> header-Werte, {modul: [(patch_sec, patch_off, typ, ziel_sec, addend)]} in Dateireihenfolge"""
    h = struct.unpack_from(">12I", raw, 0)
    impoff, impsize = h[10], h[11]
    module = []
    for k in range(impsize // 8):
        mod, off = struct.unpack_from(">II", raw, impoff + 8 * k)
        liste, p, sec, pos = [], off, None, 0
        while True:
            d, typ, s, add = struct.unpack_from(">HBBI", raw, p)
            p += 8
            pos += d
            if typ == R_DOLPHIN_END:
                break
            if typ == R_DOLPHIN_SECTION:
                sec, pos = s, 0
                continue
            if typ == R_DOLPHIN_NOP:
                continue
            liste.append((sec, pos, typ, s, add))
        module.append((mod, liste))
    return module


def relocs_schreiben(liste):
    out = bytearray()
    for sec in sorted(set(x[0] for x in liste)):
        out += struct.pack(">HBBI", 0, R_DOLPHIN_SECTION, sec, 0)
        pos = 0
        for (_s, off, typ, ts, add) in sorted((x for x in liste if x[0] == sec), key=lambda x: x[1]):
            d = off - pos
            while d > 0xFFFF:
                out += struct.pack(">HBBI", 0xFFFF, R_DOLPHIN_NOP, 0, 0)
                d -= 0xFFFF
            out += struct.pack(">HBBI", d, typ, ts, add)
            pos = off
    out += struct.pack(">HBBI", 0, R_DOLPHIN_END, 0, 0)
    return out


def verlegen(raw, tabellen, plaetze=32, vorlage=0, rezepte=None, fuell=0, teilen=True, behalten=(), anhang=None):
    """behalten: Menge (patch_sec, patch_off) von Zugriffen, die NICHT verlegt werden (Anker, siehe anker_stellen)"""
    """tabellen: [{'name','abschnitt','us_abstand','groesse','element'}] -> neue REL-Bytes, Bericht"""
    raw = bytearray(raw)
    h = list(struct.unpack_from(">12I", raw, 0))
    rel_id, nsec, secinfo, reloff, impoff = h[0], h[3], h[4], h[9], h[10]
    secs = [struct.unpack_from(">II", raw, secinfo + 8 * i) for i in range(nsec)]
    assert secs[NEU_SEC] == (0, 0), "Abschnitt 5 ist schon belegt"
    module = relocs_lesen(raw)
    eigen = dict(module)[rel_id]

    # neue Tabellen anlegen (gleicher Inhalt -> eine Tabelle)
    neu = bytearray()
    lage = {}          # (sec, alt_off) -> (neu_off, groesse, element)
    inhalt_zu = {}
    innen_relocs = []  # Relocations mit Ort in einer alten Tabelle -> kopieren
    for t in tabellen:
        sec, off, s, el = t["abschnitt"], t["us_abstand"], t["groesse"], t["element"]
        fo = secs[sec][0] & ~1
        alt = bytes(raw[fo + off: fo + off + s])
        innen = tuple((po - off, typ, ts, add) for (ps, po, typ, ts, add) in eigen if ps == sec and off <= po < off + s)
        schl = (alt, innen)
        if teilen and schl in inhalt_zu:
            lage[(sec, off)] = (inhalt_zu[schl], s, el)
            continue
        while len(neu) % 32:
            neu += b"\0"
        no = len(neu)
        zeilen = [alt[i * el:(i + 1) * el] for i in range(ALT)]
        extra = []
        for k in range(ALT, plaetze):
            q = (rezepte or {}).get((t["name"], k))
            extra.append(q if q is not None else zeilen[vorlage])
        neu += alt + b"".join(extra)
        # Zeiger innerhalb der Tabelle: Originalzeilen 1:1, neue Zeilen wie Vorlagezeile
        for (ro, typ, ts, add) in innen:
            innen_relocs.append((NEU_SEC, no + ro, typ, ts, add))
            if ro // el == vorlage:
                for k in range(ALT, plaetze):
                    innen_relocs.append((NEU_SEC, no + k * el + ro % el, typ, ts, add))
        lage[(sec, off)] = (no, s, el)
        inhalt_zu[schl] = no
    while len(neu) % 32:
        neu += b"\0"

    neu += b"\0" * fuell                     # nur für Größentests
    # Anhang (Code/Daten in Abschnitt 5): {'bytes', 'relocs':[(ro,typ,modul,ts,add)], 'umleiten':[(ps,po,ro)], 'flicken':[(sec,off,wort)]}
    anhang_off = None
    if anhang:
        anhang_off = len(neu)
        neu += anhang["bytes"]
        while len(neu) % 32:
            neu += b"\0"
    # Ziele umbiegen
    def umbiegen(ts, add):
        for (sec, off), (no, s, el) in lage.items():
            if ts == sec and off <= add < off + s:
                return NEU_SEC, no + (add - off)
        return ts, add
    gezaehlt = 0
    neu_eigen = []
    behalten = set(behalten)
    for (ps, po, typ, ts, add) in eigen:
        nts, nadd = (ts, add) if (ps, po & ~3) in behalten else umbiegen(ts, add)
        gezaehlt += (nts, nadd) != (ts, add)
        neu_eigen.append((ps, po, typ, nts, nadd))
    # Relocations, die auf neue Zeilen in Abschnitt 5 zeigen könnten: alles über Adressen relativ zur Tabelle -> ok
    neu_eigen += innen_relocs
    neue_module = [(m, neu_eigen if m == rel_id else l) for m, l in module]
    # innen_relocs auf andere Module (Zeiger in die DOL) mitnehmen
    for m, l in module:
        if m == rel_id:
            continue
        for (sec, off), (no, s, el) in lage.items():
            pass
    andere_innen = []
    for m, l in module:
        if m == rel_id:
            continue
        zus = []
        for (ps, po, typ, ts, add) in l:
            for t in tabellen:
                if ps == t["abschnitt"] and t["us_abstand"] <= po < t["us_abstand"] + t["groesse"]:
                    no, s, el = lage[(t["abschnitt"], t["us_abstand"])]
                    ro = po - t["us_abstand"]
                    zus.append((NEU_SEC, no + ro, typ, ts, add))
                    if ro // el == vorlage:
                        zus += [(NEU_SEC, no + k * el + ro % el, typ, ts, add) for k in range(ALT, plaetze)]
        andere_innen.append((m, zus))
    neue_module = [(m, l + dict(andere_innen).get(m, [])) for m, l in neue_module]
    if anhang:
        umleit = {(ps, po): ro for (ps, po, ro) in anhang.get("umleiten", [])}
        ges = []
        for m, l in neue_module:
            alt_n = len(l)
            l = [x for x in l if (x[0], x[1]) not in umleit]
            ges.append((m, l))
        neue_module = ges
        zus = {}
        for (ps, po), ro in umleit.items():
            zus.setdefault(rel_id, []).append((ps, po, 10, NEU_SEC, anhang_off + ro))
        for (ro, typ, mo, ts, add) in anhang.get("relocs", []):
            if ts == "A":                      # Ziel im Anhang selbst
                mo, ts, add = rel_id, NEU_SEC, anhang_off + add
            zus.setdefault(mo, []).append((NEU_SEC, anhang_off + ro, typ, ts, add))
        bekannt = {m for m, _ in neue_module}
        neue_module = [(m, l + zus.get(m, [])) for m, l in neue_module] + [(m, l) for m, l in zus.items() if m not in bekannt]
        for (sec, off, wort) in anhang.get("flicken", []):
            fo = secs[sec][0] & ~1
            struct.pack_into(">I", raw, fo + off, wort)
    # Doppelte (geteilte Tabellen) entfernen
    neue_module = [(m, sorted(set(l))) for m, l in neue_module]

    # Datei neu zusammensetzen: [alt bis reloff) + neuer Abschnitt + imp + relocs
    kopf = bytearray(raw[:min(reloff, impoff)])
    while len(kopf) % 32:
        kopf += b"\0"
    neu_off = len(kopf)
    kopf += neu
    imp_neu = len(kopf)
    kopf += b"\0" * (8 * len(neue_module))
    rel_neu = len(kopf)
    for i, (m, l) in enumerate(neue_module):
        o = len(kopf)
        kopf += relocs_schreiben(l)
        struct.pack_into(">II", kopf, imp_neu + 8 * i, m, o)
    struct.pack_into(">II", kopf, secinfo + 8 * NEU_SEC, neu_off | (1 if anhang else 0), len(neu))
    struct.pack_into(">III", kopf, 0x24, rel_neu, imp_neu, 8 * len(neue_module))   # reloff, impoff, impsize
    if h[7] >= 3:
        struct.pack_into(">I", kopf, 0x48, rel_neu)                                    # fixSize (wie Original = reloff)
    # Original: reloff zeigte auf den Anfang von imp? (imp liegt vor den Relocations) -> wie Original anordnen
    bericht = {"tabellen": len(tabellen), "neue_tabellen": len(inhalt_zu), "abschnitt5": len(neu),
               "umgebogen": gezaehlt, "innen": len(innen_relocs), "plaetze": plaetze}
    return bytes(kopf), bericht


def anker_stellen(raw, tabellen):
    """Zugriffe, deren Register (CodeWarrior) als Anker für Daten HINTER der Tabelle dient, samt ihrem lis-Partner
    und allen weiteren Partnern desselben lis -> (patch_sec, patch_off) zum Behalten."""
    import anker_pruefung as ap
    import lis_paare
    us = relmod.Rel(bytes(raw), bss_base=0x81000000)
    paare = lis_paare.paare(us)                      # (lo, ziel, ha, ha_ziel)
    lo_zu_ha = {p: q for (p, S, q, H) in paare}
    ha_zu_lo = {}
    for (p, S, q, H) in paare:
        ha_zu_lo.setdefault(q, []).append(p)
    ziele = {w & ~3: S for (w, t, m, sc, S) in us.relocs if t == 4}
    def ins(a):
        return struct.unpack_from(">I", us.mem, a - us.base)[0]
    halte = set()
    for t in tabellen:
        a0 = us.addr[t["abschnitt"]] + t["us_abstand"]
        s = t["groesse"]
        for p, S in ziele.items():
            if a0 <= S < a0 + s:
                e = ap.pruefe_mit(ins, p, S, a0, s)
                if e["anker"] or e["index_ungewiss"]:
                    halte.add(p)
    # lis-Gruppen geschlossen halten
    neu = True
    while neu:
        neu = False
        for p in list(halte):
            q = lo_zu_ha.get(p)
            if q is not None:
                for p2 in ha_zu_lo[q] + [q]:
                    if p2 not in halte:
                        halte.add(p2); neu = True
    def sec_off(a):
        for i, ad in us.addr.items():
            so, ss, _ = us.sections[i]
            if so and ad <= a < ad + ss:
                return (i, a - ad)
    return {sec_off(a) for a in halte}


def pruefen(alt_raw, neu_raw, tabellen, plaetze):
    """Verlinkt beide Dateien (tools/rel.py) und vergleicht: jeder Zugriff liest im neuen REL dieselben Bytes."""
    A = relmod.Rel(alt_raw, bss_base=0x81000000)
    N = relmod.Rel(neu_raw, bss_base=0x81000000)
    assert len(A.sections) == len(N.sections)
    # Code und Daten außerhalb der Tabellen gleich bis auf Adressfelder
    fehler = 0
    zA = {(w, t): S for (w, t, m, sc, S) in A.relocs}
    zN = {(w, t): S for (w, t, m, sc, S) in N.relocs}
    for (w, t), S in zA.items():
        if (w, t) not in zN:
            fehler += 1
            continue
        S2 = zN[(w, t)]
        if S2 != S:
            # muss in Abschnitt 5 liegen und dieselben Bytes zeigen (Original-Zeilen)
            if not (N.addr[NEU_SEC] <= S2 < N.addr[NEU_SEC] + N.sections[NEU_SEC][1]):
                fehler += 1
                continue
            a = A.mem[S - A.base: S - A.base + 4] if S - A.base < len(A.mem) else None
            b = N.mem[S2 - N.base: S2 - N.base + 4]
            if a is not None and a != b:
                fehler += 1
    return {"relocs_alt": len(zA), "relocs_neu": len(zN), "fehler": fehler}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ein"); ap.add_argument("aus")
    ap.add_argument("--plaetze", type=int, default=32)
    ap.add_argument("--vorlage", type=int, default=0)
    ap.add_argument("--tabellen", default=os.path.join(HIER, "plaetze_us.json"))
    a = ap.parse_args()
    tab = [t for t in json.load(open(a.tabellen)) if t["us_abstand"] is not None]
    alt = open(a.ein, "rb").read()
    halte = anker_stellen(alt, tab)
    print("Anker-Zugriffe (bleiben):", len(halte))
    # Tabellen, auf die kein verlegbarer Zugriff mehr zeigt, weglassen (z. B. saPlayerNodeData = nur Anker)
    us = relmod.Rel(alt, bss_base=0x81000000)
    def frei(t):
        a0 = us.addr[t["abschnitt"]] + t["us_abstand"]
        for (w, typ, m, sc, S) in us.relocs:
            if m == us.id and a0 <= S < a0 + t["groesse"]:
                for i, ad in us.addr.items():
                    so, ss, _ = us.sections[i]
                    if so and ad <= w < ad + ss and (i, (w - ad) & ~3) not in halte:
                        return True
        return False
    weg = [t["name"] for t in tab if not frei(t)]
    tab = [t for t in tab if frei(t)]
    print("ohne verlegbaren Zugriff, bleiben liegen:", weg)
    neu, ber = verlegen(alt, tab, a.plaetze, a.vorlage, behalten=halte)
    open(a.aus, "wb").write(neu)
    print(ber)
    print(pruefen(alt, neu, tab, a.plaetze))


if __name__ == "__main__":
    main()
