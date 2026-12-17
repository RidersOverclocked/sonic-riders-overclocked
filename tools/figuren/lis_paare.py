"""Analyse-Karte: HA/LO-Paare im US-REL, bei denen ein geteiltes lis auf ein anderes Symbol zeigt als das addi/lwz (CodeWarrior).
Für das Verlegen wichtig: wird nur eine Seite verlegt, stimmt die obere Hälfte nicht mehr."""
import json, struct, sys, collections
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figuren_ort  # noqa: E402,F401
import rel as R
HA, LO = 6, 4   # R_PPC_ADDR16_HA, R_PPC_ADDR16_LO


def paare(us):
    hi = {}   # Adresse -> (ziel)
    lo = []
    for (w, t, m, sc, S) in us.relocs:
        if m != us.id:
            continue
        if t == HA:
            hi[w & ~3] = S
        elif t == LO:
            lo.append((w & ~3, S))
    mem = us.mem
    def ins(a):
        return struct.unpack_from(">I", mem, a - us.base)[0]
    erg = []
    for (p, S) in lo:
        rb = (ins(p) >> 16) & 31
        q = p - 4
        for _ in range(200):
            w = ins(q)
            op = w >> 26
            if q in hi and op == 15 and ((w >> 21) & 31) == rb:
                erg.append((p, S, q, hi[q]))
                break
            # Register überschrieben?
            if op in (14, 15, 32, 33, 34, 35, 40, 41, 42, 43) and ((w >> 21) & 31) == rb and q not in hi:
                break
            q -= 4
    return erg


if __name__ == "__main__":
    us = R.Rel(sys.argv[1], bss_base=0x81000000)
    tab = json.load(open("plaetze_us.json"))
    bereiche = [(us.addr[t["abschnitt"]] + t["us_abstand"], t["groesse"], t["name"]) for t in tab]
    def welche(S):
        for a, s, n in bereiche:
            if a <= S < a + s:
                return n
        return None
    schlecht = collections.Counter()
    for (p, S, q, H) in paare(us):
        a, b = welche(S), welche(H)
        if a != b:
            schlecht[(a, b)] += 1
    for k, v in schlecht.most_common():
        print(v, "LO in", k[0], "<- lis auf", k[1])
