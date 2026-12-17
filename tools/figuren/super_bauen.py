"""Analyse-Karte 16.12.: Super-Formen + Future-Figuren auf alle Boards der Vorlage bauen (nur Test-Disc-Kopie)."""
import os, sys, tempfile, json
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER)
import quellen_skelett as qs, koerper_tausch as kt
FUT = "Overclocked auf Riders Future.iso"
# platz: (name, buchstabe, ersatzfigur, vorlage-buchstabe, quelle)
BELEGUNG = {
    18: ("Super Sonic", "I", 0, "S", ("disc", "PP18")),
    19: ("Super Tails", "N", 1, "T", ("fut", "PT18")),
    20: ("Super Knuckles", "Q", 2, "K", ("fut", "PK18")),
    21: ("Super Amy", "Y", 3, "A", ("fut", "PA18")),
    22: ("Super Shadow", "3", 10, "D", ("fut", "PD18")),
    23: ("Neo Metal Sonic", "4", 0, "S", ("fut", "PF18")),
    24: ("Blaze", "G", 6, "W", ("fut", "PB00")),
    25: ("Metal Sonic", "F", 0, "S", ("fut", "PF00")),
    26: ("Chaos", "H", 0, "S", ("fut", "PH00")),
    27: ("Cosmo", "L", 8, "C", ("fut", "PL00")),
    28: ("Silver", "U", 10, "D", ("fut", "PU00")),
    29: ("Vector", "V", 2, "K", ("fut", "PV00")),
}
SUPER = {18, 19, 20, 21, 22, 23}

if __name__ == "__main__":
    disc = sys.argv[1]
    nur = [int(x) for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else sorted(BELEGUNG)
    for p in nur:
        name, zb, ers, vb, (art, qn) = BELEGUNG[p]
        if art == "fut":
            q = os.path.join(tempfile.gettempdir(), "fut_" + qn); open(q, "wb").write(qs.hole(FUT, qn))
        else:
            q = os.path.join(disc, qn)
        r = kt.alle(q, disc, vb, disc, zb)
        print(p, name, zb, len(r), "Dateien", r[0][2] if r else "-", flush=True)
