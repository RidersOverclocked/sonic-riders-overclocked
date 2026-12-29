"""Deutsche Grafik-Korrekturen (1.0.1, Nutzer-Freigabe 21.12.: „Ja, ändern wir sie.“).

Übernommen aus work/menue_grafik/deutsch_fix.py (Analyse-Karte 21.12.), Gegenprobe dort deutsch_probe.py.
Nur deutsche Dateien, alle anderen Sprachen und Texturen bleiben gleich:
  GTSG   Retire_G     „ZURÜCKTRETEN!“ -> „AUSGESCHIEDEN!“ („GESCHEITERT!“ bleibt)
  TSGMG  racesetting  Regel „Keine Luft“: „Zurücktreten“ -> „Ausfallen“, „Rennen“ -> „Laufen“
  TSGMG/TSEXG ex_shop „SOLD OUT“ -> „Ausverkauft“
  TSEXG  ex_audio_01  Theater „Mitte“ (Insert) -> „Filmeinlage“

Verfahren: Palettenbilder (GVR C4/C8, Palette RGB5A3). Die neuen Wörter entstehen aus Buchstaben, die schon im
Spiel in derselben Schrift stehen (A/D für AUSGESCHIEDEN aus der englischen „FAILED!“-Grafik in GTSE derselben
Disc). Jedes Pixel wird auf die nächste Farbe der Originalpalette gelegt, die Palette bleibt unverändert.
Es werden keine Bilddaten mitgeliefert: alles rechnet aus der eigenen Disc.

Bauschritt: datei_korrigieren(name, daten) -> neue Bytes für GTSG, TSGMG oder TSEXG (andere Namen: unverändert).
Eingebunden über tools/menue_korrektur.py (build_overclocked.py, Schritt „Menü“).
"""
import os, struct, sys
import numpy as np
from PIL import Image

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HIER, ".."))
sys.path.insert(0, HIER)
import riders  # noqa: E402
import gctex  # noqa: E402


# ---------------------------------------------------------------- Texturzugriff (C4/C8, Palette RGB5A3)
class Textur:
    def __init__(self, arch, i):
        self.arch = bytearray(arch)
        o = struct.unpack_from(">I", arch, 4 + 4 * i)[0]
        j = arch.find(b"GVRT", o)
        self.fl, self.fmt = arch[j + 0x0A], arch[j + 0x0B]
        assert self.fmt in (8, 9) and self.fl >> 4 == 2, (self.fmt, hex(self.fl))
        self.w, self.h = struct.unpack_from(">HH", arch, j + 0x0C)
        n = 16 if self.fmt == 8 else 256
        self.pal_o = j + 0x10
        self.pal = np.array([gctex._rgb5a3(struct.unpack_from(">H", arch, self.pal_o + 2 * k)[0]) for k in range(n)], int)
        self.dat_o = self.pal_o + 2 * n
        self.idx = self._lesen()

    def _kachel(self):
        return (8, 8) if self.fmt == 8 else (8, 4)

    def _lesen(self):
        tw, th = self._kachel()
        px = np.zeros((self.h, self.w), int)
        p = self.dat_o
        for ty in range(0, self.h, th):
            for tx in range(0, self.w, tw):
                for y in range(th):
                    for x in range(tw):
                        if self.fmt == 8:
                            b = self.arch[p + (y * tw + x) // 2]
                            v = b >> 4 if x % 2 == 0 else b & 15
                        else:
                            v = self.arch[p + y * tw + x]
                        px[ty + y, tx + x] = v
                p += tw * th // (2 if self.fmt == 8 else 1)
        return px

    def bytes(self):
        tw, th = self._kachel()
        out = bytearray()
        for ty in range(0, self.h, th):
            for tx in range(0, self.w, tw):
                for y in range(th):
                    for x in range(0, tw, 2 if self.fmt == 8 else 1):
                        if self.fmt == 8:
                            out.append((self.idx[ty + y, tx + x] << 4) | self.idx[ty + y, tx + x + 1])
                        else:
                            out.append(self.idx[ty + y, tx + x])
        neu = bytearray(self.arch)
        neu[self.dat_o:self.dat_o + len(out)] = out
        return bytes(neu)

    def rgba(self):
        return self.pal[self.idx].astype(np.uint8)

    def setzen(self, x0, y0, bild):
        """bild: RGBA-Array; jedes Pixel wird auf die nächste Palettenfarbe gelegt (Alpha zählt doppelt)."""
        h, w = bild.shape[:2]
        p = self.pal.astype(float)
        b = bild.reshape(-1, 4).astype(float)
        gew = np.array([1, 1, 1, 2.0])
        # durchsichtige Pixel -> durchsichtigster Palettenwert (Farbe egal)
        d = (((b[:, None, :] - p[None, :, :]) * gew) ** 2).sum(2)
        tr = b[:, 3] < 8
        d[tr] = np.where(p[None, :, 3] < 8, 0, 1e9)
        self.idx[y0:y0 + h, x0:x0 + w] = d.argmin(1).reshape(h, w)

    def leer_index(self):
        return int(np.argmin(self.pal[:, 3]))


# ---------------------------------------------------------------- Kursivschrift: gerade rücken, Buchstaben schneiden
SL = 0.25
RAND = 30


def gerade(a):
    h, w = a.shape[:2]
    out = np.zeros((h, w + 2 * RAND) + a.shape[2:], a.dtype)
    for y in range(h):
        s = int(round(SL * (y - h + 1))) + RAND
        out[y, s:s + w] = a[y]
    return out


def schraeg(a, w):
    h = a.shape[0]
    out = np.zeros((h, w) + a.shape[2:], a.dtype)
    for y in range(h):
        s = int(round(SL * (y - h + 1))) + RAND
        out[y] = a[y, s:s + w]
    return out


def buchstabe(zeile, x0, x1, rand=4):
    """Buchstabe aus einer geraden Zeile: roter Kern in Spalten x0..x1, Umriss bis rand Pixel drumherum."""
    a = zeile.astype(int)
    kern = (a[:, :, 3] > 128) & (a[:, :, 0] > 90) & (a[:, :, 0] > a[:, :, 1] + 30)
    m = np.zeros_like(kern)
    m[:, x0:x1 + 1] = kern[:, x0:x1 + 1]
    # Kern um rand Pixel ausdehnen (Umriss)
    mm = m.copy()
    for dy in range(-rand, rand + 1):
        for dx in range(-rand, rand + 1):
            if dx * dx + dy * dy <= rand * rand + 1:
                mm |= np.roll(np.roll(m, dy, 0), dx, 1)
    g = zeile.copy()
    g[~mm] = 0
    xs = np.where(mm.any(0))[0]
    return g[:, xs.min():xs.max() + 1], (x0 - xs.min(), x1 - xs.min())   # Bild, Kernspalten darin


def rechteck_buchstabe(rgba, ytop, x0, x1, hoehe=16, oben=3, rand=1):
    """Dünne Schrift: Buchstabe als Rechteck (Kernspalten x0..x1 plus rand), ohne Formmaske."""
    g = rgba[ytop - oben:ytop - oben + hoehe, x0 - rand:x1 + rand + 1].astype(np.uint8)
    return g, (rand, rand + x1 - x0)


def weiss_buchstabe(rgba, ytop, x0, x1, hoehe=20, oben=3, rand=2):
    """Gerade Schrift mit weißem Kern (Menüs): Kern in Spalten x0..x1, Zeilen ab ytop-oben, Umriss rand Pixel."""
    a = rgba[ytop - oben:ytop - oben + hoehe].astype(int)
    kern = (a[:, :, 3] > 150) & (a[:, :, 0] > 170)
    m = np.zeros_like(kern)
    m[:, x0:x1 + 1] = kern[:, x0:x1 + 1]
    mm = m.copy()
    for dy in range(-rand, rand + 1):
        for dx in range(-rand, rand + 1):
            mm |= np.roll(np.roll(m, dy, 0), dx, 1)
    g = a.copy()
    g[~mm] = 0
    xs = np.where(mm.any(0))[0]
    return g[:, xs.min():xs.max() + 1].astype(np.uint8), (x0 - xs.min(), x1 - xs.min())


def wort_ersetzen(tex, kasten, glyphen, luecke=2):
    """kasten = (x0, y0, x1, y1) des alten Worts (inklusive Umriss). Neues Wort links bündig, Höhe wie Quelle,
    bei Überbreite waagerecht gestaucht; Zeilen so gelegt, dass die Kernoberkante gleich bleibt."""
    x0, y0, x1, y1 = kasten
    org = tex.rgba()
    alt = org[y0:y1 + 1, x0:x1 + 1].astype(int)
    kern = (alt[:, :, 3] > 150) & (alt[:, :, 0] > 170)
    top_alt = y0 + int(np.where(kern.any(1))[0].min())
    wort = setze_zeile(glyphen, luecke)
    breit = x1 - x0 + 1
    if wort.shape[1] > breit:
        wort = breite_skalieren(wort, breit / wort.shape[1])
    tex.setzen(x0, y0, np.zeros((y1 - y0 + 1, breit, 4), np.uint8))
    ziel_y = top_alt - 3
    h = min(wort.shape[0], tex.h - ziel_y)
    feld = tex.rgba()[ziel_y:ziel_y + h, x0:x0 + wort.shape[1]].copy()
    im = Image.fromarray(feld, "RGBA"); im.alpha_composite(Image.fromarray(wort[:h].astype(np.uint8), "RGBA"))
    tex.setzen(x0, ziel_y, np.asarray(im))


def breite_skalieren(g, f):
    im = Image.fromarray(g.astype(np.uint8), "RGBA")
    w = max(1, int(round(im.width * f)))
    return np.asarray(im.resize((w, im.height), Image.LANCZOS))


def setze_zeile(glyphen, luecke):
    """glyphen: Liste (Bild, (k0,k1)); Kerne werden mit 'luecke' Pixel Abstand aneinandergereiht."""
    h = glyphen[0][0].shape[0]
    breite = sum(g.shape[1] for g, _ in glyphen) + 200
    can = Image.new("RGBA", (breite, h), (0, 0, 0, 0))
    x = 20
    for g, (k0, k1) in glyphen:
        links = x - k0
        can.alpha_composite(Image.fromarray(g.astype(np.uint8), "RGBA"), (links, 0))
        x = links + k1 + 1 + luecke
    a = np.asarray(can)
    xs = np.where(a[:, :, 3].max(0) > 0)[0]
    return a[:, xs.min():xs.max() + 1]


# ---------------------------------------------------------------- Korrekturen je Datei
def _textur_in(daten, gruppe, datei, name):
    from menu_variant import texture_names
    for g in daten:
        if g["id"] != gruppe:
            continue
        f = g["files"][datei]
        for i, n in enumerate(texture_names(f)):
            if n.split("\\")[-1] == name:
                return g, i
    raise KeyError(name)


def retire_g(tex, retire_e):
    """tex: Textur Retire_G (256x128, C4), retire_e: RGBA der englischen Retire_E."""
    org = tex.rgba()
    z1 = gerade(org[0:40])            # ZURÜCKTRETEN!
    z2 = gerade(org[41:81])           # GESCHEITERT!
    ze = gerade(retire_e[41:81])      # FAILED!
    # Kernspalten (gerade Zeile) aus der Spaltenzählung, siehe WISSEN-NACHTRAG
    G2 = dict(G=(30, 52), E=(53, 75), S=(77, 100), C=(101, 123), H=(124, 147), I=(171, 179))
    Z1 = dict(U=(51, 69), N=(246, 265), X=(266, 274))
    EN = dict(A=(72, 107), D=(218, 253))
    f_en = 23 / 35                    # englische Buchstaben sind breiter als die deutschen der Zeile 2
    def b2(k):
        return buchstabe(z2, *G2[k])
    def b1(k):
        return buchstabe(z1, *Z1[k])
    def be(k):
        g, (k0, k1) = buchstabe(ze, *EN[k])
        gs = breite_skalieren(g, f_en)
        return gs, (int(round(k0 * f_en)), int(round(k1 * f_en)))
    # Zeile 2 hat die Strichstärke der Zeile 1 nicht ganz; beide sind dieselbe Schrift. Für eine einheitliche
    # Zeile nehmen wir Zeile-2-Buchstaben (A/D englisch), U/N/! aus Zeile 1 auf Zeile-2-Breite gebracht.
    f_z1 = 23 / 19
    def b1s(k):
        g, (k0, k1) = b1(k)
        return breite_skalieren(g, f_z1), (int(round(k0 * f_z1)), int(round(k1 * f_z1)))
    teile = [be("A"), b1s("U"), b2("S"), b2("G"), b2("E"), b2("S"), b2("C"), b2("H"), b2("I"), b2("E"),
             be("D"), b2("E"), b1s("N"), b1("X")]
    zeile = setze_zeile(teile, 1)
    # auf die alte Zeilenbreite stauchen (gerade Zeile: Inhalt von Spalte 31-3 bis 274+3)
    ziel = (274 + 3) - (31 - 3) + 1
    zeile = breite_skalieren(zeile, ziel / zeile.shape[1])
    neu = np.zeros_like(z1)
    neu[:, 28:28 + zeile.shape[1]] = zeile[:, :neu.shape[1] - 28]
    bild = schraeg(neu, 256)
    leer = np.zeros((40, 256, 4), np.uint8)
    tex.setzen(0, 0, leer)
    tex.setzen(0, 0, bild)


def racesetting_g(tex):
    """TSGMG racesetting (512x128, C8): Regel „Keine Luft“: Zurücktreten -> Ausfallen, Rennen -> Laufen."""
    o = tex.rgba()
    R2, R1, R0 = 56, 31, 6          # Kernoberkante der Quellzeilen (Auswahl/Ankündigen, Level, Keine Luft)
    B = dict(A=(R2, 6, 19), u=(R2, 23, 32), s=(R2, 37, 46), a=(R2, 68, 77), f=(R0, 255, 262),
             l=(R1, 57, 58), e=(R1, 19, 29), n=(R2, 141, 149), L=(R0, 230, 241))
    def w(text):
        return [weiss_buchstabe(o, *B[c]) for c in text]
    wort_ersetzen(tex, (365, 78, 450, 98), w("Ausfallen"))
    wort_ersetzen(tex, (120, 103, 175, 122), w("Laufen"))


def shop_g(tex):
    """ex_shop (512x512, C8) in TSGMG und TSEXG: „SOLD OUT“ -> „Ausverkauft“. Großes V/K fehlen in der Schrift,
    darum gemischte Schreibung wie die Gear-Namen. Quellen: Access, Blue, Destroyer, Heavy, Hovercraft („ft“)."""
    o = tex.rgba()
    B = dict(A=(291, 33, 44), u=(3, 41, 49), s=(237, 174, 182), v=(219, 180, 189), e=(219, 160, 168),
             r=(237, 192, 197), k=(219, 222, 230), a=(219, 170, 178), ft=(453, 97, 110))
    teile = [weiss_buchstabe(o, *B[c]) for c in ("A", "u", "s", "v", "e", "r", "k", "a", "u", "ft")]
    wort_ersetzen(tex, (381, 106, 481, 128), teile, luecke=2)


def audio_g(tex, ex_audio):
    """TSEXG ex_audio_01 (128x32, C8; Teil 5 der Szene 4 = Rechteck 0,0,128,20): Theater-Eintrag „Mitte“ (Insert)
    -> „Filmeinlage“. Buchstaben aus ex_audio derselben Datei (Titelmelodie, Sonstige, High Flying, Catch)."""
    B = dict(F=(26, 372, 378), i=(303, 15, 15), l=(303, 32, 32), m=(303, 35, 44), e=(303, 23, 29),
             n=(363, 23, 29), a=(46, 347, 353), g=(363, 48, 54))
    teile = [rechteck_buchstabe(ex_audio, *B[c]) for c in "Filmeinlage"]
    wort_ersetzen(tex, (3, 1, 126, 19), teile, luecke=2)


def datei_korrigieren(name, daten):
    """name: Dateiname im ISO-Ordner files/ (GTSG, TSGMG, TSEXG). Gibt die korrigierte Datei zurück."""
    if name not in ("GTSG", "TSGMG", "TSEXG"):
        return daten
    komp = riders.is_compressed(daten)
    d = riders.decompress(daten) if komp else daten
    gr = riders.read_archive(d)
    if name == "GTSG":
        g, i = _textur_in(gr, 0x3EE, 1, "Retire_G")
        tex = Textur(g["files"][1], i)
        # englische Vorlage aus GTSE derselben Disc (gleiche Schrift)
        en = open(os.path.join(os.path.dirname(QUELLE_GTSE[0]), "GTSE"), "rb").read() if QUELLE_GTSE else None
        e = riders.decompress(en) if riders.is_compressed(en) else en
        ge, ie = _textur_in(riders.read_archive(e), 0x3EE, 1, "Retire_E")
        retire_g(tex, Textur(ge["files"][1], ie).rgba())
        g["files"][1] = tex.bytes()
    if name == "TSGMG":
        g, i = _textur_in(gr, 0x9C50, 3, "racesetting")
        tex = Textur(g["files"][3], i); racesetting_g(tex); g["files"][3] = tex.bytes()
        g, i = _textur_in(gr, 0x9C50, 11, "ex_shop")
        tex = Textur(g["files"][11], i); shop_g(tex); g["files"][11] = tex.bytes()
    if name == "TSEXG":
        g, i = _textur_in(gr, 0x9C51, 3, "ex_shop")
        tex = Textur(g["files"][3], i); shop_g(tex); g["files"][3] = tex.bytes()
        g, i = _textur_in(gr, 0x9C51, 5, "ex_audio_01")
        quelle = Textur(g["files"][5], _textur_in(gr, 0x9C51, 5, "ex_audio")[1]).rgba()
        tex = Textur(g["files"][5], i); audio_g(tex, quelle); g["files"][5] = tex.bytes()
    neu = riders.write_archive(gr)
    return riders.compress(neu) if komp else neu


QUELLE_GTSE = [os.path.join(ROOT, "extracted_us", "files", "GTSE")]
