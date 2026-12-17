"""Analyse-Karte: Je Zugriff (addi rX,rY,tabelle@l) prüfen, wofür rX danach benutzt wird (CodeWarrior-Anker).
  anker   = Zugriffe off(rX) außerhalb der Tabelle (Konstanten dahinter)
  index   = Registerindex (add/…x mit rX) -> Figurenzugriff
Ausgabe je Zugriff; Werkzeug figurplaetze.py verlegt nur Zugriffe ohne Anker.
    py anker_pruefung.py [--json]"""
import json, struct, sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figuren_ort  # noqa: E402,F401
if __name__ == "__main__":                 # nur Analyse (PAL-Symbole); der Bau nutzt nur pruefe_mit
    import plfsym
    r, bn, ba = plfsym.load()
    name = plfsym.namer(ba)
LADEN = set(range(32, 56)) | {14}
def ins(a):
    return struct.unpack_from(">I", r.mem, a - r.base)[0]


def pruefe(p, S, a0, s):
    return pruefe_mit(ins, p, S, a0, s)


def pruefe_mit(ins, p, S, a0, s):
    """Vereinigung: Pfadverfolgung (neu) + lineare Suche (alt, Stand 16.12. früh)"""
    a = _pfade(ins, p, S, a0, s); b = _linear(ins, p, S, a0, s)
    return {"anker": sorted(set(a["anker"]) | set(b["anker"])), "index": a["index"] or b["index"], "index_ungewiss": False}


def _linear(ins, p, S, a0, s):
    w = ins(p)
    if w >> 26 != 14:
        off = S - a0
        return {"anker": [] if 0 <= off < s else [off], "index": False}
    rx = (w >> 21) & 31
    basis = S - a0
    anker, index = [], False
    q = p + 4
    for _ in range(400):
        w = ins(q)
        op = w >> 26
        ra, rd, rb = (w >> 16) & 31, (w >> 21) & 31, (w >> 11) & 31
        d = struct.unpack(">h", struct.pack(">H", w & 0xFFFF))[0]
        if op in LADEN and ra == rx:
            off = basis + d
            if off >= s or off < 0:
                anker.append(off)
        if op == 31 and (ra == rx or rb == rx):
            index = True
        if op in (14, 15, 32, 33, 34, 35, 40, 41, 42, 43, 46) and rd == rx:
            break
        if op == 31 and rd == rx and ((w >> 1) & 0x3FF) in (266, 23, 87, 279, 343, 444, 40, 235):
            break
        if w == 0x4E800020:
            break
        q += 4
    return {"anker": anker, "index": index}


def _pfade(ins, p, S, a0, s):
    w = ins(p)
    if w >> 26 != 14:                     # nicht addi (z. B. lwz sym@l(rY)) -> direkter Zugriff
        off = S - a0
        return {"anker": [] if 0 <= off < s else [off], "index": False, "index_ungewiss": False}
    rx = (w >> 21) & 31
    anker, index = [], False
    # Pfade verfolgen (16.12.: Rot_Value_Task nutzt den Anker erst hinter Verzweigungen):
    # beide Zweige, b-Ziele; Ende bei blr/bctr, Neudefinition, bl (flüchtiges Register)
    arbeit = [(p + 4, S - a0)]
    gesehen = set()
    schritte = 0
    while arbeit and schritte < 4000:
        q, basis = arbeit.pop()
        while schritte < 4000:
            schritte += 1
            if (q, basis) in gesehen:
                break
            gesehen.add((q, basis))
            w = ins(q)
            op = w >> 26
            ra, rd, rb = (w >> 16) & 31, (w >> 21) & 31, (w >> 11) & 31
            d = struct.unpack(">h", struct.pack(">H", w & 0xFFFF))[0]
            if op in LADEN and ra == rx and op != 14:
                off = basis + d
                if off >= s or off < 0:
                    anker.append(off)
            if op == 14 and ra == rx:                       # addi rD, rX, d (abgeleiteter Zeiger)
                off = basis + d
                if off >= s or off < 0:
                    anker.append(off)
                if rd == rx:
                    basis = off; q += 4; continue
            if op in (36, 37, 38, 39, 44, 45, 52, 53, 54, 55) and ra == rx:   # Speichern relativ
                off = basis + d
                if off >= s or off < 0:
                    anker.append(off)
            if op == 31 and (ra == rx or rb == rx):
                index = True
            if op in (14, 15, 32, 33, 34, 35, 40, 41, 42, 43, 46, 24, 25, 21) and rd == rx and not (op == 24 or op == 25 or op == 21):
                break
            if op in (21, 24, 25, 28) and ra == rx:          # rlwinm/ori/oris/andi. schreiben rA
                break
            if op == 31 and rd == rx and ((w >> 1) & 0x3FF) in (266, 23, 87, 279, 343, 444, 40, 235, 8, 104, 10):
                break
            if op == 31 and ra == rx and ((w >> 1) & 0x3FF) in (444, 28, 24, 536, 792, 824, 954, 922, 26):  # or/and/slw/srw/sraw/srawi/extsb/extsh/cntlzw -> rA
                break
            if op == 18:                                    # b / bl
                if w & 1:
                    if rx == 0 or 3 <= rx <= 12:
                        break
                    q += 4; continue
                off = w & 0x3FFFFFC; off = off - 0x4000000 if off & 0x2000000 else off
                q = q + off; continue
            if op == 16:                                    # bc
                off = w & 0xFFFC; off = off - 0x10000 if off & 0x8000 else off
                if w & 1:
                    if rx == 0 or 3 <= rx <= 12:
                        break
                else:
                    arbeit.append((q + off, basis))
                if (w >> 21) & 0x14 == 0x14:                # immer
                    break
                q += 4; continue
            if op == 19:                                    # blr/bctr(l)
                if w & 1 and not (rx == 0 or 3 <= rx <= 12):
                    q += 4; continue
                break
            q += 4
    return {"anker": sorted(set(anker)), "index": index, "index_ungewiss": False}


def alle(tab):
    ziele = {}
    for (w, t, m, sc, S) in r.relocs:
        if t == 4:
            ziele[w & ~3] = S
    erg = []
    for t in tab:
        a0, s = t["pal"], t["groesse"]
        for p, S in sorted(ziele.items()):
            if a0 <= S < a0 + s:
                e = pruefe(p, S, a0, s)
                erg.append({"tabelle": t["name"], "pal_tabelle": a0, "stelle": p, "funktion": name(p), **e})
    return erg


if __name__ == "__main__":
    tab = json.load(open("plaetze_us.json"))
    erg = alle(tab)
    for e in erg:
        if e["anker"]:
            print("%-26s %-40s Anker %-28s Index %s" % (e["tabelle"], e["funktion"], e["anker"][:3], e["index"]))
    print(len(erg), "Zugriffe,", sum(1 for e in erg if e["anker"]), "Anker")
    json.dump(erg, open("anker.json", "w"), indent=0)
