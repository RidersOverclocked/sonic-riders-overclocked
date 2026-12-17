"""Weg B (Analyse-Karte 16.12.): Figurenauswahl mit bis zu 32 Plätzen.
Raster 4 Reihen x 8: A = 0..7, B = 8..16 ohne 11 (Super Sonic), C = 17..24, D = 25..31.
Links/Rechts innerhalb der Reihe (wie Original), Hoch/Runter = nächste Reihe mit wählbarer Figur (reihum).
Wählbar = vorhanden (Tabelle VORH) und nicht belegt. Belegungsliste wandert von Arbeit+0x20 (17 B) nach +0x50 (32 B).
Freischaltung ab 17 = VORH. Anzeigeposition ab 17 = Figur-17 (Seite 2 auf denselben Feldern)."""
import struct
from ppc_mini import Asm, emuliere

REIHEN = [list(range(0, 8)), [8, 9, 10, 12, 13, 14, 15, 16], list(range(17, 25)), list(range(25, 32))]
BELEG_ALT, BELEG_NEU = 0x20, 0x50


def tabellen(vorhanden):
    pos = [0xFF] * 32; fig = [0xFF] * 32
    for z, reihe in enumerate(REIHEN):
        for s, f in enumerate(reihe):
            pos[f] = z * 8 + s; fig[z * 8 + s] = f
    vorh = [1 if (f < 17 and f != 11) or f in vorhanden else 0 for f in range(32)]
    return bytes(pos) + bytes(fig) + bytes(vorh)       # +0 POS, +0x20 FIG, +0x40 VORH


def code(tab_off, save_ziel):
    """tab_off: Lage der Tabellen im Anhang (Reloc-Ziel ("A", tab_off)); save_ziel: ("ext", modul, sec, add) = gsSaveData+0x6E0"""
    a = Asm()
    TAB = ("A", tab_off)
    # ---------- SEM(r3 Spieler, r4 Art 0=vor 1=zurück 2=Reihe, r5 Belegung) ----------
    # Durchgehend (Nutzerwahl 16.12.): vor/zurück = nächster Platz in Listenreihenfolge über alle Seiten (reihum),
    # hoch/runter = vorige/nächste Reihe mit wählbarer Figur, gleiche Spalte, sonst nächste links, dann rechts.
    # Richtung aus dem Pad (Spieler+0 -> Pad, +0xC & 0x1010 = hoch).
    def pruef(fehl):          # Platz in r6 (Achtung: addi/lbz mit rA=r0 lesen 0, nicht r0!)
        a.addi("r6", "r6", 0x20); a.lbzx("r0", "r12", "r6")          # Figur an Platz
        a.cmplwi("r0", 0xFF); a.beq(fehl)
        a.add("r6", "r0", "r12"); a.lbz("r6", 0x40, "r6"); a.cmplwi("r6", 0); a.beq(fehl)
        a.lbzx("r6", "r5", "r0"); a.cmplwi("r6", 0); a.bne(fehl)
        a.stb("r0", 0xBA, "r3"); a.blr()
    a.marke("SEM")
    a.lis_rel("r12", TAB); a.addi_rel("r12", "r12", TAB)
    a.lbz("r6", 0xBA, "r3")
    a.cmplwi("r6", 31); a.ble("S_ok")
    a.li("r7", 31); a.cmpwi("r4", 0); a.beq("S_p"); a.li("r7", 0); a.b("S_p")
    a.marke("S_ok")
    a.lbzx("r7", "r12", "r6")
    a.cmplwi("r7", 0xFF); a.bne("S_p"); a.li("r7", 0)
    a.marke("S_p")
    a.cmpwi("r4", 2); a.beq("ROW")
    a.li("r8", 1); a.cmpwi("r4", 0); a.beq("H0"); a.li("r8", -1)
    a.marke("H0"); a.li("r11", 32)
    a.marke("HL")
    a.add("r7", "r7", "r8"); a.andi_("r7", "r7", 31)
    a.mr("r6", "r7"); pruef("HN")
    a.marke("HN"); a.addi("r11", "r11", -1); a.cmpwi("r11", 0); a.bgt("HL"); a.blr()
    a.marke("ROW")
    a.li("r8", 8)
    a.lwz("r9", 0, "r3"); a.cmplwi("r9", 0); a.beq("R_d")
    a.lwz("r10", 0xC, "r9"); a.andi_("r10", "r10", 0x1010); a.beq("R_d"); a.li("r8", -8)
    a.marke("R_d")
    a.andi_("r9", "r7", 7); a.andi_("r10", "r7", 0x18)
    a.li("r11", 3)
    a.marke("RL")
    a.add("r10", "r10", "r8"); a.andi_("r10", "r10", 0x18)
    a.mr("r4", "r9")
    a.marke("LL")
    a.or_("r6", "r10", "r4"); pruef("LN")
    a.marke("LN"); a.addi("r4", "r4", -1); a.cmpwi("r4", 0); a.bge("LL")
    a.addi("r4", "r9", 1)
    a.marke("RR")
    a.cmpwi("r4", 8); a.bge("NR")
    a.or_("r6", "r10", "r4"); pruef("RN")
    a.marke("RN"); a.addi("r4", "r4", 1); a.b("RR")
    a.marke("NR"); a.addi("r11", "r11", -1); a.cmpwi("r11", 0); a.bgt("RL"); a.blr()
    # ---------- IDX(r3 Figur) -> r0 Anzeigeposition ----------
    a.marke("IDX")
    a.mr("r0", "r3"); a.cmplwi("r3", 11); a.blelr()
    a.addi("r0", "r3", -1); a.cmplwi("r3", 17); a.bltlr()
    a.addi("r0", "r3", -17); a.blr()
    # ---------- UNL(r3 = Spielstand+0x6E0+Figur) -> r0 freigeschaltet; r3 danach frei ----------
    a.marke("UNL")
    s17 = save_ziel[:-1] + (save_ziel[-1] + 17,)
    a.lis_hi_rel("r0", s17); a.ori_rel("r0", "r0", s17)
    a.subf("r0", "r0", "r3"); a.cmpwi("r0", 0); a.bge("U_neu")
    a.lbz("r0", 0x3A0, "r3"); a.blr()
    a.marke("U_neu")
    V17 = ("A", tab_off + 0x40 + 17)
    a.lis_rel("r3", V17); a.addi_rel("r3", "r3", V17); a.lbzx("r0", "r3", "r0"); a.blr()
    # ---------- UNL4(r4 = Spielstand+0x6E0+Figur) -> r0; r3 bleibt, r4/r12 danach frei (16.12.) ----------
    a.marke("UNL4")
    a.lis_hi_rel("r12", s17); a.ori_rel("r12", "r12", s17)
    a.subf("r0", "r12", "r4"); a.cmpwi("r0", 0); a.bge("U4_neu")
    a.lbz("r0", 0x3A0, "r4"); a.blr()
    a.marke("U4_neu")
    a.lis_rel("r4", V17); a.addi_rel("r4", "r4", V17); a.lbzx("r0", "r4", "r0"); a.blr()
    return a


def symbol_code(a, spieler_ziel, rec_ziel, n_rec):
    """Haken vor Sys2d_DrawObject in TM2D_CharaIcon (r31 = Objekt): Seite 2 (Spieler 0 Figur 17..31) ->
    16.12. mittags: Teileinträge der 16 Symbolteile aus REL-Sätzen KOPIEREN (je 44 B: u32 Abstand in der Teiletabelle,
    20 B Original, 20 B Seite 2) – spart 16 Szenenteile (Grenze 255). Merker: Teiletabelle +4. Ende: mr r3,r31; blr"""
    a.marke("SYM")
    a.lis_rel("r12", spieler_ziel); a.addi_rel("r12", "r12", spieler_ziel)
    a.lbz("r11", 0xBA, "r12")
    a.li("r10", 0)
    a.cmplwi("r11", 31); a.bgt("Y_w"); a.cmplwi("r11", 17); a.blt("Y_w"); a.li("r10", 1)
    a.marke("Y_w")
    a.lwz("r9", 0x40, "r31"); a.lwz("r9", 0xC, "r9")
    a.lwz("r8", 4, "r9"); a.cmpw("r8", "r10"); a.beq("Y_e")
    a.stw("r10", 4, "r9")
    a.lis_rel("r12", rec_ziel); a.addi_rel("r12", "r12", rec_ziel)
    a.mulli("r5", "r10", 20); a.addi("r5", "r5", 4)
    a.li("r11", n_rec)
    a.marke("Y_l")
    a.lwz("r4", 0, "r12"); a.add("r4", "r4", "r9")
    a.add("r6", "r12", "r5")
    for j in range(5):
        a.lwz("r7", 4 * j, "r6"); a.stw("r7", 4 * j, "r4")
    a.addi("r12", "r12", 44); a.addi("r11", "r11", -1); a.cmpwi("r11", 0); a.bgt("Y_l")
    a.marke("Y_e")
    a.mr("r3", "r31"); a.blr()


def board_code(a, n32_ziel, gb_ziel, gn_ziel):
    """16.12. Board-Feld (Funktion bei US 0x80940770): Anker r28 auf alte 17er-Tabellen.
    BNAM: lbzx r10,r4,r7 -> r10 = Namensteil[Figur] aus eigener 32er-Tabelle.
    BBLD/BBNM: lbzx r12/r4,..,r28 -> bei r28 >= 0x39 (Standardboard Figur >= 17) eigene Tabelle (Adresse - 0x39)."""
    a.marke("BNAM")
    a.lis_rel("r10", n32_ziel); a.addi_rel("r10", "r10", n32_ziel); a.lbzx("r10", "r10", "r7"); a.blr()
    for lab, rg, ziel in (("BBLD", "r12", gb_ziel), ("BBNM", "r4", gn_ziel)):
        a.marke(lab)
        a.cmplwi("r28", 0x39); a.bge(lab + "_n")
        a.lbzx(rg, rg, "r28"); a.blr()
        a.marke(lab + "_n")
        a.lis_rel(rg, ziel); a.addi_rel(rg, rg, ziel); a.lbzx(rg, rg, "r28"); a.blr()


def super_code(a, plaetze):
    """16.12. abends: Fahrtyp (Spieler +0xBD0) bei 0x808F2470 'or r6,r9,r6' -> Super-Plätze (Bitmaske, Figur = Player+0xBA)
    bekommen zusätzlich Speed|Fly|Power (7). r9/r10 sind danach frei (bis blr geprüft)."""
    m = 0
    for p in plaetze: m |= 1 << p
    a.marke("SUPT")
    a.or_("r6", "r9", "r6")
    a.lbz("r9", 0xBA, "r3"); a.li("r10", 1); a.slw("r10", "r10", "r9")
    a.lis("r9", (m >> 16) & 0xFFFF); a.ori("r9", "r9", m & 0xFFFF); a.and_("r10", "r10", "r9"); a.beq("SUPT_Z")
    a.ori("r6", "r6", 7)
    # 16.12. mittags: b statt bl – die Funktion sichert LR nicht (Blattfunktion), bl lief ins doppelte Epilog -> Absturz
    a.marke("SUPT_Z"); a.b("SUPT_Z")          # Platzhalter, REL24-Reloc springt nach 0x808F2474 zurück


# ---------------- Prüfung gegen Python-Vorbild ----------------
def vorbild(f, art, beleg, vorh, hoch=False):
    posf = {x: z * 8 + s for z, r in enumerate(REIHEN) for s, x in enumerate(r)}
    figp = {v: k for k, v in posf.items()}
    ok = lambda p: p in figp and vorh[figp[p]] and not beleg[figp[p]]
    if f >= 32:
        p = 31 if art == 0 else 0
    else:
        p = posf.get(f, 0)
    if art in (0, 1):
        d = 1 if art == 0 else -1
        for k in range(1, 33):
            q = (p + d * k) % 32
            if ok(q): return figp[q]
        return f
    z, s = p // 8, p % 8
    d = -1 if hoch else 1
    for zz in range(1, 4):
        r = (z + d * zz) % 4
        for c in list(range(s, -1, -1)) + list(range(s + 1, 8)):
            if ok(r * 8 + c): return figp[r * 8 + c]
    return f


def pruefen(n=3000):
    import random
    rnd = random.Random(1)
    TABO = 0x200; BASIS = 0x81000000
    for lauf in range(n):
        vorhanden = set(rnd.sample(range(17, 32), rnd.randint(0, 15)))
        tab = tabellen(vorhanden)
        a = code(TABO, ("ext", 0, 0, 0x80500000)); c = a.bauen()
        relw = {}
        for (o, t, z) in a.relocs:
            v = BASIS + z[1] if z[0] == "A" else z[3]
            relw[o] = (t, v)
        mem = {BASIS + TABO + i: b for i, b in enumerate(tab)}
        beleg = [1 if rnd.random() < 0.2 else 0 for _ in range(32)]
        OCC, SP = 0x80100000, 0x80200000
        for i, b in enumerate(beleg): mem[OCC + i] = b
        moegl = [x for x in range(32) if x != 11 and (x < 17 or x in vorhanden)]
        f = rnd.choice(moegl + [0xFF]); art = rnd.randint(0, 2)
        mem[SP + 0xBA] = f
        PAD = 0x80300000; hoch = rnd.random() < 0.5
        for i, v in enumerate(struct.pack(">I", PAD)): mem[SP + i] = v
        for i, v in enumerate(struct.pack(">I", 0x1010 if hoch else 0x2020)): mem[PAD + 0xC + i] = v
        r, m = emuliere(c, BASIS, {3: SP, 4: art, 5: OCC}, mem, relw)
        erw = vorbild(f, art, beleg, tab[0x40:0x60], hoch)
        if m[SP + 0xBA] != erw:
            raise AssertionError((f, art, sorted(vorhanden), beleg, m[SP + 0xBA], erw))
    # IDX
    a = code(TABO, ("ext", 0, 0, 0x80500000)); c = a.bauen()
    for f in range(32):
        if f == 11: continue
        r, _ = emuliere(c[a.marken["IDX"]:], 0, {3: f}, {}, {})
        assert r[0] == ({x: s + 8 * (z % 2) for z, rr in enumerate(REIHEN) for s, x in enumerate(rr)}[f]), f
    # UNL
    S = 0x80500000
    for f in range(32):
        vorhanden = {18, 25}
        tab = tabellen(vorhanden); mem = {BASIS + TABO + i: b for i, b in enumerate(tab)}
        for i in range(17): mem[S + 0x3A0 + i] = 1 if i < 7 else 0
        relw = {o: (t, BASIS + z[1] if z[0] == "A" else z[3]) for (o, t, z) in a.relocs}
        u = a.marken["UNL"]
        r, _ = emuliere(c[u:], 0, {3: S + f}, mem, {o - u: v for o, v in relw.items() if o >= u})
        erw = (1 if f < 7 else 0) if f < 17 else tab[0x40 + f]
        assert r[0] == erw, (f, r[0], erw)
    return True


if __name__ == "__main__":
    print("Prüfung:", pruefen())


# ---------------- Stellen im US-REL ----------------
def stellen(us, cs, groesse=9200):
    """US-CharaSelect_Task ab cs: Liste der Eingriffe"""
    w = lambda a: struct.unpack_from(">I", us.mem, a - us.base)[0]
    dec = lambda x: (x >> 26, (x >> 21) & 31, (x >> 16) & 31, (x >> 11) & 31, (x >> 1) & 0x3FF, struct.unpack(">h", struct.pack(">H", x & 0xFFFF))[0])
    st = {"beleg": [], "memset": [], "zufall": [], "idx": [], "unl": [], "unl4": []}
    for a in range(cs, cs + groesse, 4):
        x = w(a); op, d, ra, rb, xo, si = dec(x)
        if x == 0x4E800020 and a > cs + 0x2000:
            break
        if op == 14 and si == BELEG_ALT and ra != 0:
            # Belegung: Basis r19 direkt, oder Index für lbzx/stbx rX,r19,rD in den nächsten 2 Befehlen
            n1, n2 = w(a + 4), w(a + 8)
            idx_folgt = any((y >> 26) == 31 and ((y >> 1) & 0x3FF) in (87, 215) and ((y >> 16) & 31) == 19 and ((y >> 11) & 31) == d for y in (n1, n2))
            if ra == 19 or idx_folgt:
                st["beleg"].append(a)
                if ra == 19 and d == 3:
                    for k in range(1, 8):
                        y = w(a + 4 * k)
                        if y == 0x38A00011: st["memset"].append(a + 4 * k); break
                        if y >> 26 == 18: break
        if x == 0x38600011:            # li r3,0x11
            n = w(a + 4)
            if n >> 26 == 18 and n & 1 and w(a + 8) == 0x7C741B78:     # bl Zufall; mr r20,r3
                st["zufall"].append(a)
        if op == 10 and ra == 3 and (x & 0xFFFF) == 0xB and (w(a - 4) & 0xFFFF0000) >> 16 == (34 << 10 | 3 << 5) >> 0 or False:
            pass
        if x == 0x2803000B:            # cmplwi r3,0xb
            v, n1, n2, n3 = w(a - 4), w(a + 4), w(a + 8), w(a + 12)
            if v >> 26 == 34 and (v >> 21) & 31 == 3 and v & 0xFFFF == 0x3C and n1 >> 26 == 16 and n2 == 0x3803FFFF and n3 >> 26 == 38 and n3 & 0xFFFF == 0x3C:
                st["idx"].append(a)
        if x == 0x880303A0:            # lbz r0,0x3a0(r3)
            st["unl"].append(a)
    # 16.12.: weitere Freischalt-Abfragen hinter CharaSelect_Task (Zufallswahl, Cursoranzeige, Spielerfeld);
    # TM2D_CharaIcon ausgenommen (Index = Symbolplatz, nicht Figur)
    import funk_us
    ic = funk_us.finde("TM2D_CharaIcon"); se = funk_us.finde("TM2D_CharaSelEntry")
    for a in range(cs, se + 0x400, 4):
        if a in st["unl"] or ic <= a < ic + 0x200: continue
        x = w(a)
        if x == 0x880303A0: st["unl"].append(a)
        elif x == 0x880403A0: st["unl4"].append(a)
    return st


def anhang_teile(raw, us, b1, rel_id, basis, vorhanden, funk_us, bilder=None):
    import figurplaetze as fp
    cs = funk_us.finde("CharaSelect_Task")
    sem_alt = funk_us.finde("SetEmptyModel")
    st = stellen(us, cs)
    # gsSaveData+0x6E0: Reloc des addi vor der ersten Freischalt-Stelle
    rel_an = {}
    for m, l in fp.relocs_lesen(raw):
        for (ps, po, typ, ts, add) in l:
            if ps == 1: rel_an[po] = (m, typ, ts, add)
    save = None
    for k in range(1, 10):
        q = st["unl"][0] - 4 * k - b1
        if (q + 2) in rel_an and rel_an[q + 2][1] == 4:
            m, typ, ts, add = rel_an[q + 2]; save = ("ext", m, ts, add); break
    assert save, "gsSaveData nicht gefunden"
    spieler = None
    if bilder:
        q = funk_us.stelle("CharaSelect_Task", 0x8093E1C8) - b1      # addi r0,r3,gsPlayer@l
        m, typ, ts, add = rel_an[q + 2]; assert typ == 4
        spieler = ("ext", m, ts, add)
        import auswahl_bilder as AB
        recs = b"".join(struct.pack(">I", 8 + 20 * dst) + bytes.fromhex(alt) + bytes.fromhex(neu)
                        for dst, alt, neu in bilder["symbol"])
        assert len(recs) == 16 * 44
        NAME_ORIG = [72, 73, 74, 75, 76, 78, 77, 79, 80, 81, 82, 72, 85, 83, 84, 87, 86]
        n32 = bytes(NAME_ORIG + [bilder["name"].get(f, 72) for f in range(17, 32)])
        gb = bytes(bilder["board_bild"].get(f, 0) for f in range(17, 32)) + b"\0"
        gnm = bytes(bilder["board_name"].get(f, 0) for f in range(17, 32)) + b"\0"
    def zusammen(tab_off, paar_off):
        a = code(basis + tab_off, save)
        if bilder:
            symbol_code(a, spieler, ("A", basis + paar_off + 0x80), 16)
            board_code(a, ("A", basis + paar_off + 0x40), ("A", basis + paar_off + 0x60 - 0x39), ("A", basis + paar_off + 0x70 - 0x39))
            if bilder.get("super"):
                super_code(a, bilder["super"])
        return a
    a = zusammen(0, 0); c = a.bauen()
    tab_off = (len(c) + 31) & ~31
    paar_off = tab_off + 0x60
    a = zusammen(tab_off, paar_off); c = a.bauen()
    daten = c + b"\0" * (tab_off - len(c)) + tabellen(vorhanden)
    if bilder:
        daten += b"\0" * 0x40 + n32 + gb + gnm + recs
    relocs = []
    for (o, typ, z) in a.relocs:
        if z[0] == "A": relocs.append((basis + o, typ, None, "A", z[1]))
        else: relocs.append((basis + o, typ, z[1], z[2], z[3]))
    flicken, umleiten = [], []
    def wort(adr): return struct.unpack_from(">I", us.mem, adr - us.base)[0]
    for adr in st["beleg"]:
        flicken.append((1, adr - b1, (wort(adr) & 0xFFFF0000) | BELEG_NEU))
    for adr in st["memset"]:
        flicken.append((1, adr - b1, 0x38A00020))
    for adr in st["zufall"]:
        flicken.append((1, adr - b1, 0x38600020))
    for adr in st["idx"]:
        flicken += [(1, adr - b1, 0x48000001), (1, adr + 4 - b1, 0x60000000), (1, adr + 8 - b1, 0x60000000)]
        umleiten.append((1, adr - b1, basis + a.marken["IDX"]))
    for adr in st["unl"]:
        flicken.append((1, adr - b1, 0x48000001)); umleiten.append((1, adr - b1, basis + a.marken["UNL"]))
    for adr in st["unl4"]:
        flicken.append((1, adr - b1, 0x48000001)); umleiten.append((1, adr - b1, basis + a.marken["UNL4"]))
    flicken.append((1, sem_alt - b1, 0x48000000)); umleiten.append((1, sem_alt - b1, basis + a.marken["SEM"]))
    if bilder:
        h = funk_us.finde("TM2D_CharaIcon") + 0xC0
        assert wort(h) == 0x7FE3FB78 and wort(h + 4) >> 26 == 18, hex(wort(h))       # mr r3,r31 ; bl Sys2d_DrawObject
        flicken.append((1, h - b1, 0x48000001)); umleiten.append((1, h - b1, basis + a.marken["SYM"]))
        g = funk_us.finde("TM2D_CharaSelEntry") - 0x80940AFC + 0x80940770 if False else None
        for us_adr, alt, lab in ((0x80940854, 0x7D4438AE, "BNAM"), (0x80940890, 0x7D8CE0AE, "BBLD"), (0x80940894, 0x7C84E0AE, "BBNM")):
            assert wort(us_adr) == alt, (hex(us_adr), hex(wort(us_adr)))
            flicken.append((1, us_adr - b1, 0x48000001)); umleiten.append((1, us_adr - b1, basis + a.marken[lab]))
        if bilder.get("super"):
            assert wort(0x808F2470) == 0x7D263378, hex(wort(0x808F2470))
            flicken.append((1, 0x808F2470 - b1, 0x48000000)); umleiten.append((1, 0x808F2470 - b1, basis + a.marken["SUPT"]))
            relocs.append((basis + a.marken["SUPT_Z"], 10, rel_id, 1, 0x808F2474 - b1))
    bericht = {k: len(v) for k, v in st.items()}
    return daten, relocs, umleiten, flicken, bericht
