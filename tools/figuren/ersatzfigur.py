"""Weg B (Analyse-Karte 16.12.): Ersatzfigur für Anker-Tabellen.
Anker-Tabellen (Konstanten dahinter) bleiben 17 Zeilen groß. Ihre 17 Index-Lesestellen `lbz rX,0xBA(rP)` lesen
stattdessen Spieler+0x1074 = Ersatzfigur. Gesetzt in InitPlayer (Haken am Aufruf bei +0x80) über eine 32-Byte-Tabelle
in Abschnitt 5 (0..16 = selbst, ab 17 = Ursprungsfigur aus Rezept, sonst Vorlage).
    py ersatzfigur.py <in.rel> <out.rel> [--plaetze 32] [--ersatz 17=0,18=3]"""
import argparse, json, os, struct, sys
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import figurplaetze as fp, funk_us  # noqa: E402

ERSATZ_BYTE = 0x1074
HAKEN = ("InitPlayer", 0x80)          # bl (Zufallszahl) – r29 = Spieler, r11/r12 frei


WERTE_BYTE = 0x1075                     # 16.12. abends: Figur für Farbe/Symbol (werte_von); Code liest +0x1070–0x107F sonst nicht
WERTE_TABELLEN = {"gcoau32CharaColor", "gtsTexSrc_Icon"}


def lese_stellen(nur_werte=False):
    e = json.load(open(os.path.join(HIER, "anker_index.json")))
    st = set()
    for x in e:
        for (use, o, src) in x.get("indizes", []):
            if src.startswith("lbz 0xBA") and (not nur_werte or x.get("tabelle") in WERTE_TABELLEN):
                f, off = src.split("@")[1].split("+")
                st.add((f, int(off, 16)))
    return sorted(st)


BOARD_STELLEN = [("SetUsableGear", 0x809418CC - 0x80941718, 28),
                 ("SearchUpUsableGear", 0, 3),
                 ("SearchPlanGearNo", 0x808BD888 - 0x808BD868, 3)]
VERHALTEN_TABELLEN = {"copau8ExclusiveMotion", "pasTrickName_Chara", "as8TrickNameNum_Chara"}   # folgen verhalten_von
MODELL_STELLEN = [0x80845624, 0x80845640]     # US-Adressen (Analyse), Funktion 0x808455C4
# 18.12. (1.0.1 Punkt 11, Nutzer: „Angriff von Super Sonic, der ist ja schon im Spiel“): Angriffsbyte 1 der
# gsAttackObjReadManager-Zeile (Index in gpActionAttack) ab Platz 17 aus eigener Tabelle (tab_off+160) statt der
# Bewegungs-Figur. Original-Super-Sonic hat 11 -> gpActionAttack[11] = 0 -> greift nie an (live belegt, auch mit
# Sonics und Byte 11 kein Absturz). Byte 0 (Bewegungszeile) bleibt bei der Bewegungs-Figur.
ANGRIFF_BYTE_STELLE = 0x80845654              # stb r3,0x1(r14) (Normalzweig, Gear != Opa Opa)
FIG_STELLEN = [0x80810904, 0x80813708, 0x8086F3D0, 0x8086F438, 0x808A7DC8,    # Renn-Funktionen (US-Analyse)
               0x808E4BE8, 0x808E4C60, 0x808E501C, 0x808E5094, 0x808E543C, 0x808E54B4]
# 17.12. (freigegeben, ANALYSE-17ER-TABELLEN.md): weitere Lesestellen ohne Tabellen-Erweiterung
ANGRIFF_STELLEN = [0x808E4A6C, 0x808E4AE4, 0x808E4EA0, 0x808E4F18, 0x808E52D0, 0x808E5348]   # Action_AttackCommonLv1–3 -> +0x1074
WERTE_STELLEN = [0x8082EA80, 0x809489B8]       # iMultiDrawPlayerNo, DrawDistMapSvl2D (Bildausschnitte) -> +0x1075 (Werte-Figur)
MENUE_HOEHE_STELLE = 0x80941398                # DrawCharaModel: Hüfthöhe 0x809D386C (17 Floats) -> Körper-Vorlage über Tabelle


def anhang_bauen(raw, ersatz, auswahl=None, bilder=None, m_ersatz=None, karten=None, ergebnis=None, stimmen=None, w_ersatz=None, k_ersatz=None, a_ersatz=None):
    us = funk_us._us if funk_us._us else None
    funk_us._lade()
    us = funk_us._us
    b1 = us.addr[1]
    flicken = []
    ws = set(lese_stellen(True)) if w_ersatz else set()
    for f, off in lese_stellen():
        pal = funk_us._bn[f][0] + off
        u = funk_us.stelle(f, pal)
        w = struct.unpack_from(">I", us.mem, u - us.base)[0]
        assert w >> 26 == 34 and w & 0xFFFF == 0xBA, (f, hex(w))
        flicken.append((1, u - b1, (w & 0xFFFF0000) | (WERTE_BYTE if (f, off) in ws else ERSATZ_BYTE)))
    # Haken
    f, off = HAKEN
    u = funk_us.stelle(f, funk_us._bn[f][0] + off)
    po = u - b1
    w = struct.unpack_from(">I", us.mem, u - us.base)[0]
    assert w >> 26 == 18 and w & 3 == 1, hex(w)
    rel_id = struct.unpack_from(">I", raw, 0)[0]
    alt = [(m, x) for m, l in fp.relocs_lesen(raw) for x in l if x[0] == 1 and x[1] == po]
    assert len(alt) == 1 and alt[0][1][2] == 10, alt
    mo, (_, _, _, ts, add) = alt[0]
    code = [
        (34 << 26) | (12 << 21) | (29 << 16) | 0xBA,            # lbz  r12,0xBA(r29)
        (15 << 26) | (11 << 21),                                # lis  r11,tab@ha
        (14 << 26) | (11 << 21) | (11 << 16),                   # addi r11,r11,tab@l
        (31 << 26) | (12 << 21) | (11 << 16) | (12 << 11) | (87 << 1),   # lbzx r12,r11,r12
        (38 << 26) | (12 << 21) | (29 << 16) | ERSATZ_BYTE,     # stb  r12,0x1074(r29)
        (34 << 26) | (12 << 21) | (29 << 16) | 0xBA,            # lbz  r12,0xBA(r29)
        (14 << 26) | (11 << 21) | (11 << 16) | 96,              # addi r11,r11,96  (Werte-Tabelle)
        (31 << 26) | (12 << 21) | (11 << 16) | (12 << 11) | (87 << 1),   # lbzx r12,r11,r12
        (38 << 26) | (12 << 21) | (29 << 16) | WERTE_BYTE,      # stb  r12,0x1075(r29)
        (18 << 26),                                             # b    ursprüngliches Ziel
    ]
    tab_off = 0x40
    bytes_ = b"".join(struct.pack(">I", c) for c in code)
    # 16.12. mittags: Board-Freigabe mit eigener Tabelle – Shadow (10) darf Gear 0 nicht -> Plätze mit werte_von 10 wie Sonic
    b_ersatz = [e if k < 17 or e != 10 else 0 for k, e in enumerate(w_ersatz or ersatz)]   # Board-Freigabe nach werte_von
    m_ersatz = m_ersatz or ersatz                # 16.12.: Figur der Bewegungsdateien (Super Sonic -> 11) für MODELL_STELLEN
    a_ersatz = a_ersatz or m_ersatz              # 18.12.: Angriffsart (Byte 1), Standard wie bisher = Bewegungs-Figur
    bytes_ += b"\0" * (tab_off - len(bytes_)) + bytes(ersatz) + bytes(b_ersatz) + bytes(m_ersatz) + bytes(w_ersatz or ersatz) + bytes(k_ersatz or ersatz) + bytes(a_ersatz)
    relocs = [(6, 6, None, "A", tab_off), (10, 4, None, "A", tab_off), (36, 10, mo, ts, add)]
    umleiten = [(1, po, 0)]
    # Board-Freigabe (gsGearParam+0 = Bitfeld 1<<Figur): Figur >=17 hat kein Bit -> Endlosschleife in
    # SetUsableGear. Lesestelle "lbz r0,0xBA(rB)" -> bl Höhle: r0 = Figur, ab 17 = Ersatz[Figur].
    for f, off_pal, rb in BOARD_STELLEN:
        u = funk_us.stelle(f, funk_us._bn[f][0] + off_pal)
        w = struct.unpack_from(">I", us.mem, u - us.base)[0]
        assert w == (34 << 26) | (0 << 21) | (rb << 16) | 0xBA, (f, hex(w))
        h = (len(bytes_) + 3) & ~3
        bytes_ += b"\0" * (h - len(bytes_))
        hc = [(34 << 26) | (rb << 16) | 0xBA,                    # lbz   r0,0xBA(rB)
              (10 << 26) | 17,                                   # cmplwi r0,17
              0x41800010,                                        # blt   +0x10 (zurück)
              (15 << 26) | (12 << 21),                           # lis   r12,tab@ha
              (14 << 26) | (12 << 21) | (12 << 16),              # addi  r12,r12,tab@l
              (31 << 26) | (0 << 21) | (12 << 16) | (0 << 11) | (87 << 1),   # lbzx r0,r12,r0
              (18 << 26)]                                        # b     Stelle+4
        # b statt bl: SearchUp/SearchPlan sind Blattfunktionen ohne gesichertes LR
        bytes_ += b"".join(struct.pack(">I", c) for c in hc)
        relocs += [(h + 14, 6, None, "A", tab_off + 32), (h + 18, 4, None, "A", tab_off + 32),
                   (h + 24, 10, rel_id, 1, u + 4 - b1)]
        flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 16.12. mittags: Modell-Vorbereitung 0x808455C4 rechnet Figur*5+Variante in Zeigertabelle 0x80A02860
    # (17*5) und Figur in 0x809CF1E0 – nicht erkannt (Schritt 5). Ab Platz 19 Unsinnszeiger -> Absturz
    # beim Laden (GCIX-Suche 0x8007D6C0). Ersatzbyte +0x1074 ist hier noch 0 -> direkt über Ersatztabelle.
    for u in MODELL_STELLEN:
        w = struct.unpack_from(">I", us.mem, u - us.base)[0]
        assert w == 0x887500BA, (hex(u), hex(w))                  # lbz r3,0xBA(r21)
        h = (len(bytes_) + 3) & ~3
        bytes_ += b"\0" * (h - len(bytes_))
        hc = [0x887500BA,                                         # lbz   r3,0xBA(r21)
              (10 << 26) | (3 << 16) | 17,                       # cmplwi r3,17
              0x41800010,                                        # blt   +0x10 (zurück)
              (15 << 26) | (12 << 21),                           # lis   r12,tab@ha
              (14 << 26) | (12 << 21) | (12 << 16),              # addi  r12,r12,tab@l
              (31 << 26) | (3 << 21) | (12 << 16) | (3 << 11) | (87 << 1),   # lbzx r3,r12,r3
              (18 << 26)]                                        # b     Stelle+4
        bytes_ += b"".join(struct.pack(">I", c) for c in hc)
        relocs += [(h + 14, 6, None, "A", tab_off + 64), (h + 18, 4, None, "A", tab_off + 64),
                   (h + 24, 10, rel_id, 1, u + 4 - b1)]
        flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 18.12.: Angriffsbyte 1 ab Platz 17 aus Tabelle tab_off+160. r0 ist frei (Byte 0 eben gespeichert), r3 wird
    # danach neu geladen (lis r3 bei +4).
    u = ANGRIFF_BYTE_STELLE
    w = struct.unpack_from(">I", us.mem, u - us.base)[0]
    assert w == 0x986E0001, (hex(u), hex(w))                    # stb r3,0x1(r14)
    assert struct.unpack_from(">I", us.mem, u - 0x14 - us.base)[0] == 0x887500BA   # Normalzweig liest +0xBA (r21)
    h = (len(bytes_) + 3) & ~3
    bytes_ += b"\0" * (h - len(bytes_))
    hc = [(34 << 26) | (0 << 21) | (21 << 16) | 0xBA,            # lbz   r0,0xBA(r21)
          (10 << 26) | (0 << 16) | 17,                           # cmplwi r0,17
          0x41800010,                                            # blt   +0x10 (stb)
          (15 << 26) | (12 << 21),                               # lis   r12,tab@ha
          (14 << 26) | (12 << 21) | (12 << 16),                  # addi  r12,r12,tab@l
          (31 << 26) | (3 << 21) | (12 << 16) | (0 << 11) | (87 << 1),   # lbzx r3,r12,r0
          w,                                                     # stb   r3,0x1(r14)
          (18 << 26)]                                            # b     Stelle+4
    bytes_ += b"".join(struct.pack(">I", c) for c in hc)
    relocs += [(h + 14, 6, None, "A", tab_off + 160), (h + 18, 4, None, "A", tab_off + 160),
               (h + 28, 10, rel_id, 1, u + 4 - b1)]
    flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 16.12. mittags: Renn-Stellen mit Figur-Tabellen (16-B-Zeilen, Float-Tabellen, Zeigerlisten), die Schritt 5
    # nicht erkannt hat (Zugriff erst >12 Befehle später / über add+lwz). Gefunden mit scratchpad figscan.py nach
    # Absturz PC 0x80813C10. Höhle ohne Hilfsregister: Figur <17 bleibt, sonst Ersatzbyte +0x1074 (im Rennen gesetzt).
    for u, byte in [(u, ERSATZ_BYTE) for u in FIG_STELLEN + ANGRIFF_STELLEN] + [(u, WERTE_BYTE) for u in WERTE_STELLEN]:
        w = struct.unpack_from(">I", us.mem, u - us.base)[0]
        assert w >> 26 == 34 and w & 0xFFFF == 0xBA, (hex(u), hex(w))
        rd, ra = (w >> 21) & 31, (w >> 16) & 31
        h = (len(bytes_) + 3) & ~3
        bytes_ += b"\0" * (h - len(bytes_))
        hc = [w,                                                  # lbz   rD,0xBA(rA)
              (10 << 26) | (rd << 16) | 17,                      # cmplwi rD,17
              0x41800008,                                        # blt   +8 (zurück)
              (34 << 26) | (rd << 21) | (ra << 16) | byte,       # lbz rD,0x1074/0x1075(rA)
              (18 << 26)]                                        # b     Stelle+4
        bytes_ += b"".join(struct.pack(">I", c) for c in hc)
        relocs.append((h + 16, 10, rel_id, 1, u + 4 - b1))
        flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 17.12. (freigegeben): Menüvorschau – Hüfthöhe je Figur (17 Floats, über Grundzeiger+292 gelesen, nicht erweitert).
    # Ab Platz 17 Wert der Körper-Vorlage (Tabelle tab_off+128). r12 ist frei (bl direkt davor).
    u = MENUE_HOEHE_STELLE
    w = struct.unpack_from(">I", us.mem, u - us.base)[0]
    assert w >> 26 == 34 and w & 0xFFFF == 0xBA, (hex(u), hex(w))
    rd, ra = (w >> 21) & 31, (w >> 16) & 31
    assert struct.unpack_from(">I", us.mem, u - 4 - us.base)[0] >> 26 == 18, "kein bl vor der Höhen-Stelle"
    h = (len(bytes_) + 3) & ~3
    bytes_ += b"\0" * (h - len(bytes_))
    hc = [w,                                                      # lbz   rD,0xBA(rA)
          (10 << 26) | (rd << 16) | 17,                          # cmplwi rD,17
          0x41800010,                                            # blt   +0x10 (zurück)
          (15 << 26) | (12 << 21),                               # lis   r12,tab@ha
          (14 << 26) | (12 << 21) | (12 << 16),                  # addi  r12,r12,tab@l
          (31 << 26) | (rd << 21) | (12 << 16) | (rd << 11) | (87 << 1),   # lbzx rD,r12,rD
          (18 << 26)]                                            # b     Stelle+4
    bytes_ += b"".join(struct.pack(">I", c) for c in hc)
    relocs += [(h + 14, 6, None, "A", tab_off + 128), (h + 18, 4, None, "A", tab_off + 128),
               (h + 24, 10, rel_id, 1, u + 4 - b1)]
    flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 16.12. nachmittags: Minikarten-Symbol ab Platz 17 (kartensymbole.py) – Zeile über eigene Tabelle
    if karten:
        import kartensymbole as KS
        kt = (len(bytes_) + 31) & ~31
        bytes_ += b"\0" * (kt - len(bytes_)) + KS.karte_tabelle(w_ersatz or ersatz, karten)
        for u in KS.STELLEN:
            w = struct.unpack_from(">I", us.mem, u - us.base)[0]
            assert w >> 26 == 34 and w & 0xFFFF == 0xBA and (w >> 16) & 31 == 19, (hex(u), hex(w))
            h = (len(bytes_) + 3) & ~3
            bytes_ += b"\0" * (h - len(bytes_))
            hc, rl = KS.haken(w, kt)
            bytes_ += b"".join(struct.pack(">I", c) for c in hc)
            relocs += [(h + o, t, None, "A", z) for (o, t, z) in rl]
            relocs.append((h + 16, 10, rel_id, 1, u + 4 - b1))
            flicken.append((1, u - b1, 0x48000000)); umleiten.append((1, u - b1, h))
    # 16.12. nachmittags: Ergebnisbildschirm Name + Gesicht ab Platz 17 (ergebnisbild.py, Textur in GTS*)
    if ergebnis:
        import ergebnisbild as EB
        st = (len(bytes_) + 31) & ~31
        bytes_ += b"\0" * (st - len(bytes_))
        teil, rl, um, fl = EB.anhang(us, b1, rel_id, st, ergebnis)
        bytes_ += teil; relocs += rl; umleiten += um; flicken += fl
    if stimmen is not None:                    # 16.12.: Stimmendatei auch für Plätze >= 17 laden (stimmen.py)
        import stimmen as SM
        st = (len(bytes_) + 31) & ~31
        bytes_ += b"\0" * (st - len(bytes_))
        teil, rl, um, fl = SM.anhang(us, b1, rel_id, st)
        bytes_ += teil; relocs += rl; umleiten += um; flicken += fl
    if auswahl is not None:                    # Figurenauswahl mit Seite 2 (auswahl_seite2.py)
        import auswahl_seite2 as A2
        basis = (len(bytes_) + 31) & ~31
        bytes_ += b"\0" * (basis - len(bytes_))
        daten, rl, um, fl, ber = A2.anhang_teile(raw, us, b1, rel_id, basis, auswahl, funk_us, bilder)
        print("Auswahl-Stellen:", ber)
        bytes_ += daten; relocs += rl; umleiten += um; flicken += fl
    return {"bytes": bytes_, "relocs": relocs, "umleiten": umleiten, "flicken": flicken}


def rel_bauen(alt, ersatz_map, buchstaben, auswahl=None, bilder=None, plaetze=32, bewegung_map=None, karten=None, ergebnis=None, stimmen=None, verhalten_map=None, typ_map=None, koerper_map=None, angriff_map=None):
    """16.12. spät (für figuren_bau.py): REL-Bytes -> REL-Bytes. ersatz_map {platz: figur 0–16}, buchstaben {platz: 'X'},
    auswahl {plätze} oder None, bilder = Ergebnis von auswahl_bilder.dateien (+ 'super': {plätze})."""
    ersatz = list(range(17)) + [0] * 15
    for k, v in ersatz_map.items():
        ersatz[k] = v
    funk_us.setze_us(alt)                        # Stellen/Anker immer im übergebenen REL suchen
    tab = json.load(open(os.path.join(HIER, "plaetze_us.json")))
    halte = fp.anker_stellen(alt, tab)
    import rel as relmod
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
    tab = [t for t in tab if frei(t)]
    # 16.12. abends: Verhalten (Ersatzbyte +0x1074, Bewegungs-Tabellen) getrennt von Werten (übrige Tabellen)
    v_ersatz = list(ersatz)
    for k, v in (verhalten_map or {}).items():
        v_ersatz[k] = v
    m_ersatz = list(v_ersatz)
    for k, v in (bewegung_map or {}).items():
        m_ersatz[k] = v
    k_ersatz = list(ersatz)
    for k, v in (koerper_map or {}).items():
        k_ersatz[k] = v
    a_ersatz = list(m_ersatz)                    # 18.12.: Angriffsart (gpActionAttack-Index), z. B. Super Sonic -> 11
    for k, v in (angriff_map or {}).items():
        a_ersatz[k] = v
    anh = anhang_bauen(alt, v_ersatz, auswahl, bilder, m_ersatz, karten, ergebnis, stimmen, w_ersatz=ersatz, k_ersatz=k_ersatz,
                       a_ersatz=a_ersatz)
    print("Lesestellen umgestellt:", len(anh["flicken"]))
    rezepte = {}
    for k, v in buchstaben.items():
        q = [x for x in tab if x["name"] == "gcosCharaParamTable"][0]
        o = us.addr[q["abschnitt"]] + q["us_abstand"] - us.base
        zeile = bytearray(us.mem[o + 32 * ersatz[k]: o + 32 * ersatz[k] + 32]); zeile[3] = ord(v)
        if (typ_map or {}).get(k) in (0, 1, 2):  # 16.12. abends: Typ (Byte 0) + Wertestufe (Byte 1) getrennt von werte_von
            zeile[0] = zeile[1] = typ_map[k]
        rezepte[("gcosCharaParamTable", k)] = bytes(zeile)
    if karten:                                   # 16.12.: eigene Kartensymbol-Rechtecke ab Zeile 170
        import kartensymbole as KS
        q = [x for x in tab if x["name"] == KS.TAB][0]
        o = us.addr[q["abschnitt"]] + q["us_abstand"] - us.base
        rezepte.update(KS.rezepte(bytes(us.mem[o:o + q["groesse"]]), karten))
    if stimmen is not None:                      # 16.12.: eigene Stimmen; ohne Eintrag -> Dateizeile leer (nichts laden)
        import stimmen as SM
        def tabelle(nm):
            q = [x for x in tab if x["name"] == nm][0]
            o = us.addr[q["abschnitt"]] + q["us_abstand"] - us.base
            return bytes(us.mem[o:o + q["groesse"]])
        rezepte.update(SM.leer_rezepte([k for k in range(17, plaetze) if k not in stimmen]))
        rezepte.update(SM.rezepte(stimmen, tabelle))
    # 16.12. abends: alle übrigen 17er-Tabellen -> Zeile der Ersatzfigur (statt Figur 0)
    for q in tab:
        if q.get("groesse", 0) % 17:
            continue
        el = q["groesse"] // 17
        o = us.addr[q["abschnitt"]] + q["us_abstand"] - us.base
        quelle = v_ersatz if q["name"] in VERHALTEN_TABELLEN else ersatz
        for k in range(17, 32):
            if quelle[k] and (q["name"], k) not in rezepte:
                rezepte[(q["name"], k)] = bytes(us.mem[o + el * quelle[k]: o + el * quelle[k] + el])
    if bilder:
        for k, v in bilder["bild"].items(): rezepte[("tcoau8CharaImageTexNo", k)] = bytes([v])
        for k, v in bilder["name"].items(): rezepte[("tcoau8CharaNameTexNo", k)] = bytes([v])
    neu, ber = fp.verlegen(alt, tab, plaetze, 0, rezepte=rezepte, behalten=halte, anhang=anh)
    return neu, ber


def main():
    a = argparse.ArgumentParser()
    a.add_argument("ein"); a.add_argument("aus")
    a.add_argument("--plaetze", type=int, default=32)
    a.add_argument("--ersatz", default="")
    a.add_argument("--buchstabe", default="", help="Dateibuchstabe je neuem Platz, z. B. 17=X (Zeile sonst wie Figur 0)")
    a.add_argument("--bilder", default=None, help="Ordner disc/files: Bildteile für Seite 2 (TSGM) einrechnen, z. B. 17=mario")
    a.add_argument("--alle", default=None, help="Ordner disc/files: alle Plätze aus super_bauen.BELEGUNG + Mario (16.12. abends)")
    a.add_argument("--auswahl", default=None, help="vorhandene neue Plätze, z. B. 17,18,19 (leer = Auswahl unverändert)")
    a = a.parse_args()
    ersatz, buchst, bilder = {}, {}, None
    if a.alle:
        import super_bauen as SB, auswahl_bilder as AB
        ersatz = {p: v[2] for p, v in SB.BELEGUNG.items()}
        buchst = {17: "X"}; buchst.update({p: v[1] for p, v in SB.BELEGUNG.items()})
        a.auswahl = ",".join(str(p) for p in [17] + sorted(SB.BELEGUNG))
        figuren, ers_b = AB.alle_figuren()
        bilder = AB.dateien(a.alle, figuren, schreiben=False, ersatz=ers_b)
        bilder["super"] = set(SB.SUPER)
    else:
        for kv in filter(None, a.ersatz.split(",")):
            k, v = map(int, kv.split("=")); ersatz[k] = v
        for kv in filter(None, a.buchstabe.split(",")):
            k, v = kv.split("="); buchst[int(k)] = v
        if a.bilder:
            import auswahl_bilder as AB
            ordner, *figs = a.bilder.split(",")
            figuren = {int(x.split("=")[0]): {"mario": AB.mario_bilder}[x.split("=")[1]]() for x in figs}
            bilder = AB.dateien(ordner, figuren, schreiben=False)
    auswahl = None if a.auswahl is None else {int(x) for x in a.auswahl.split(",") if x}
    alt = open(a.ein, "rb").read()
    neu, ber = rel_bauen(alt, ersatz, buchst, auswahl, bilder, a.plaetze)
    print(ber)
    open(a.aus, "wb").write(neu)
    import figurplaetze as fp_
    tab = json.load(open(os.path.join(HIER, "plaetze_us.json")))
    print(fp_.pruefen(alt, neu, tab, a.plaetze))


if __name__ == "__main__":
    main()
