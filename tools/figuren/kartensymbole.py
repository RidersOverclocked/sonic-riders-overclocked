"""Analyse-Karte 16.12.: Minikarten-Symbol für Figurenplätze ab 17.

Befund (gesichert, US-REL): CourseMap_Task liest das Kartensymbol aus gsTexSrc_Game2D_00 (Textur Game2D_00, 512x512 C8)
an Zeile Figur+0x58 (Rechtecke 18x18, Zeilen 88..104). Ab Figur 17 landen die Zeilen 105.. in Effektbildern.
Lesestellen: `lbz r0,0xBA(r19)` @0x80819380 und `lbz r3,0xBA(r19)` @0x80819BE4 (danach extsb, +0x58, *16).

Lösung:
- 13 eigene 18x18-Bilder in freie Zellen von Game2D_00 (alle Sprachen GTS*, außerhalb aller Tabellen-Rechtecke,
  Farben auf die vorhandene 256er-Palette abgebildet).
- Tabelle: neue Zeilen 170.. (Elemente 17/18 der verlegten Tabelle, 160 B = 10 Zeilen) über Rezepte.
- Haken an beiden Lesestellen: Zeile-0x58 = KARTE[Figur] (32-Byte-Tabelle im Anhang; 0..16 = selbst,
  Plätze mit Bild = 82+i, sonst Ersatzfigur). Bilder sind Rechenschritte aus den Auswahlsymbolen.
"""
import os, struct, sys
import numpy as np
from PIL import Image, ImageFilter
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort  # noqa: E402,F401

SPRACHEN = "EFGIJS"
TAB = "gsTexSrc_Game2D_00"
ZEILE0 = 170                       # erste eigene Zeile (= Element 17 der verlegten Tabelle)
VERSATZ = 0x58                     # Kartensymbol-Zeile = Figur + 0x58
STELLEN = [0x80819380, 0x80819BE4]  # US-Analyse (Main_orig), lbz rD,0xBA(r19)
# freie 18x18-Zellen (alle Sprachen geprüft, außerhalb aller 170 Rechtecke) für Plätze 17..31
ZELLEN = [(311, 251), (311, 271), (311, 291), (311, 311), (331, 279), (331, 299), (351, 317), (371, 317),
          (363, 337), (363, 357), (363, 377), (363, 397), (363, 417), (363, 437), (363, 457)]


def bild(symbol):
    """Auswahlsymbol (54x30 RGBA) -> 18x18 Kartensymbol mit hellem Rand (wie die Originale)"""
    s = symbol.convert("RGBA")
    a = np.array(s)[..., 3] > 100
    ys, xs = np.nonzero(a)
    m = min(s.height, s.width)
    cx = int(xs.mean()) if len(xs) else s.width // 2
    x0 = min(max(0, cx - m // 2), s.width - m)
    t = s.crop((x0, 0, x0 + m, m)).resize((16, 16), Image.LANCZOS)
    A = np.array(t); A[..., 3] = np.where(A[..., 3] > 100, 255, 0)
    z = Image.new("RGBA", (18, 18)); z.alpha_composite(Image.fromarray(A), (1, 1))
    al = np.array(z)[..., 3] > 0
    rand = np.array(Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    B = np.array(z); B[rand & ~al] = (225, 225, 235, 255)
    return Image.fromarray(B)


def _rgb5a3(v):
    if v & 0x8000:
        return (((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255)
    a = ((v >> 12) & 7) * 255 // 7
    return (((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17, a)


def textur_aendern(gvrt, bilder):
    """GVRT (C8 512x512, Palette RGB5A3) -> neue Bytes. bilder {platz: 18x18 RGBA}. Prüft freie Zellen."""
    g = bytearray(gvrt)
    assert g[:4] == b"GVRT" and g[0xB] == 9 and struct.unpack_from(">HH", g, 0xC) == (512, 512), g[:16].hex()
    pal = [_rgb5a3(struct.unpack_from(">H", g, 0x10 + 2 * i)[0]) for i in range(256)]
    body = 0x10 + 512
    P = np.array(pal, float)
    deck = [i for i, p in enumerate(pal) if p[3] == 255]
    leer = [i for i, p in enumerate(pal) if p[3] == 0]
    assert leer, "keine durchsichtige Farbe"
    def ofs(x, y):                                     # C8: Blöcke 8x4, 32 Bytes
        return body + ((y // 4) * 64 + x // 8) * 32 + (y % 4) * 8 + x % 8
    for platz, im in sorted(bilder.items()):
        x0, y0 = ZELLEN[platz - 17]
        A = np.array(im.convert("RGBA"))
        for yy in range(-1, 19):                       # Zelle samt Rand muss leer sein
            for xx in range(-1, 19):
                assert pal[g[ofs(x0 + xx, y0 + yy)]][3] == 0, ("Zelle belegt", platz, x0, y0)
        for yy in range(18):
            for xx in range(18):
                r, gg, b, a = A[yy, xx]
                if a < 128:
                    i = leer[0]
                else:
                    d = ((P[deck, :3] - (r, gg, b)) ** 2).sum(1)
                    i = deck[int(d.argmin())]
                g[ofs(x0 + xx, y0 + yy)] = i
    return bytes(g)


def gts_aendern(d, bilder):
    """GTS-Datei (gepackt oder nicht) -> neue Bytes; ändert Game2D_00_* in Gruppe 0, Datei 0."""
    import riders, mario_probe as mp
    komp = riders.is_compressed(d)
    if komp: d = riders.decompress(d)
    gr = riders.read_archive(d)
    f = list(gr[0]["files"])
    t = bytearray(f[0])
    tex = mp.texturarchiv_lesen(bytes(t))
    n = struct.unpack_from(">H", t, 0)[0]
    offs = list(struct.unpack_from(">%dI" % n, t, 4))
    k = [i for i, (nm, _) in enumerate(tex) if nm.startswith("Game2D_00")][0]
    j = offs[k] + tex[k][1].find(b"GVRT")
    groesse = 0x10 + 512 + 512 * 512
    t[j:j + groesse] = textur_aendern(bytes(t[j:j + groesse]), bilder)
    f[0] = bytes(t); gr[0]["files"] = f
    neu = riders.write_archive(gr)
    return riders.compress(neu) if komp else neu


def rezepte(tabelle_bytes, plaetze):
    """Originaltabelle (2720 B) -> {(TAB, 17): 160 B, (TAB, 18): 160 B} mit eigenen Rechtecken ab Zeile 170.
    Restliche Zeilen der Elemente = Zeilen 0..9 (wie Vorlage)."""
    zeilen = [tabelle_bytes[16 * (i % 10):16 * (i % 10) + 16] for i in range(20)]
    for p in plaetze:
        x, y = ZELLEN[p - 17]
        zeilen[p - 17] = struct.pack(">4i", x, y, 18, 18)
    return {(TAB, 17): b"".join(zeilen[:10]), (TAB, 18): b"".join(zeilen[10:20])}


def karte_tabelle(ersatz, plaetze):
    """32 Bytes: Zeile-0x58 je Figur"""
    t = []
    for k in range(32):
        if k < 17: t.append(k)
        elif k in plaetze: t.append(ZEILE0 - VERSATZ + (k - 17))
        else: t.append(ersatz[k])
    return bytes(t)


def haken(w, rel_off):
    """Höhle für `lbz rD,0xBA(rA)` an einer Kartenstelle. Liefert (Wörter, relocs relativ zum Höhlenanfang).
    rel_off = Anhang-Offset der Kartentabelle."""
    rd, ra = (w >> 21) & 31, (w >> 16) & 31
    if rd == 0:          # @0x80819380: Ziel r0, Hilfsregister r3 (erst danach mit extsb r3,r0 beschrieben)
        c = [w,
             (15 << 26) | (3 << 21),                                     # lis  r3,tab@ha
             (14 << 26) | (3 << 21) | (3 << 16),                         # addi r3,r3,tab@l
             (31 << 26) | (0 << 21) | (3 << 16) | (0 << 11) | (87 << 1),  # lbzx r0,r3,r0
             (18 << 26)]                                                 # b    Stelle+4
        rl = [(6, 6, rel_off), (10, 4, rel_off)]
    else:                # @0x80819BE4: Ziel r3, Hilfsregister r0 (danach lwz r0,0x18(r27))
        c = [w,
             (15 << 26) | (0 << 21),                                     # lis  r0,tab@ha
             (14 << 26) | (rd << 21) | (rd << 16),                       # addi rD,rD,tab@l
             (31 << 26) | (rd << 21) | (rd << 16) | (0 << 11) | (87 << 1),  # lbzx rD,rD,r0
             (18 << 26)]
        rl = [(6, 6, rel_off), (10, 4, rel_off)]
    return c, rl


def dateien(us_files, bilder, ziel):
    """GTS* aus us_files ändern und nach ziel schreiben. -> {iso_name: pfad}"""
    out = {}
    os.makedirs(ziel, exist_ok=True)
    for s in SPRACHEN:
        n = "GTS" + s
        neu = gts_aendern(open(os.path.join(us_files, n), "rb").read(), bilder)
        p = os.path.join(ziel, n); open(p, "wb").write(neu); out[n] = p
    return out
