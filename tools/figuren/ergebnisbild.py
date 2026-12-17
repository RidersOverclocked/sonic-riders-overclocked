"""Analyse-Karte 16.12.: Ergebnisbildschirm (Name + Gesicht) für Figurenplätze ab 17.

Befund (gesichert, US-REL, live gesehen 16.12.): DrawRaceResultItem (0x8092A97C)
- Name: Texturliste *0x81008418 (GTS Gruppe 0 Datei 1: GoalResult_01=0 …), Index 0, Rechteck gtsTexSrc_Icon-Nachbar
  0x809F2DD0 + Figur*16 (Anker, nicht verlegt) -> ab 17 Rangziffern („7.“). Lesen: `add r4,r26,r5` @0x8092AB50.
- Gesicht: am Funktionsende @0x8092C854: Texturliste *0x81008414 Index 5 (Icon_Eff), Rechteck aus der verlegten
  gtsTexSrc_Icon (Zeile der Ersatzfigur) -> zeigt die Ersatzfigur.
Lösung:
- In GTS*: Gruppe 0, Datei 1 (Archiv mit 6 Texturen) bekommt eine 7. Textur „ce_ergebnis“ (C8 256x256): Namen
  128x20 und Gesichter 38x30 für die Plätze 17..31. Das Spiel lädt sie selbst in die Liste *0x81008418 (Index 6).
- H0 @0x8092AB30: Figur>=17 -> Liste/Index 6 setzen + laden (0x80066178, 0x80009098(3); nur Merken reicht nicht).
- H1 @0x8092AB50: Rechteck aus eigener Tabelle. H2 @0x8092AC64: Index 0 setzen + laden (übrige Teile GoalResult_01).
- Haken H3 @0x8092C878 (Gesicht): Figur>=17 -> Liste *0x81008418, Index 6, Rechteck aus eigener Tabelle.
Bilder sind Rechenschritte (Namen mit Systemschrift, Gesichter aus den Auswahlsymbolen).
"""
import os, struct, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort  # noqa: E402,F401

SPRACHEN = "EFGIJS"
TEX_NAME = "ce_ergebnis"
INDEX = 6                                  # 7. Textur im Archiv GTS Gruppe 0 Datei 1
H0, H1, H2, H3 = 0x8092AB30, 0x8092AB50, 0x8092AC64, 0x8092C878
# COM-Marken über den Fahrern (iDrawPlayerNo): Icon_Eff-Zeilen Figur+5 (Gesicht) / Figur+0x16 (Umriss), Tabelle nicht umgelegt
M_GESICHT, M_UMRISS, M_LADEN, M_ZURUECK = 0x80834564, 0x80834574, 0x80834644, 0x8083493C
W_MG, W_MU, W_ML, W_MZ = 0x7DFA2A14, 0x7E9A2214, 0xFC20F890, 0x3BFF0001
LISTE_SPIEL = 0x81008414                   # Texturliste GTS Gruppe 0 Datei 0 (Icon_Eff = 5)
W_H0 = 0x88BE00BA                          # lbz r5,0xBA(r30)
W_H1, W_H2, W_H3 = 0x7C9A2A14, 0x2C000320, 0x38800005     # add r4,r26,r5 / cmpwi r0,0x320 / li r4,5
LISTE_ERGEBNIS = 0x81008418                # Texturliste GoalResult (bss)
VAR_INDEX = -0x7708                        # r13: aktueller Texturindex (0x80066178 schreibt r3->-0x7704, r4->-0x7708)
BSS_RENNEN = 0x81017920                    # Original-Ziel von lis r3 @0x8092AC5C (in H2 nachgebildet)


def name_slot(p):
    i = p - 17
    return (128 * (i % 2), 20 * (i // 2), 128, 20)


def silhouette_slot(p):
    """Umriss für COM-Marken (halbe Größe, wird gestreckt gezeichnet): Reihe y=144, Rest rechts neben den Gesichtern"""
    i = p - 17
    return (20 * i, 144, 19, 15) if i < 12 else (232, 160 + 16 * (i - 12), 19, 15)


def silhouette_bild(gesicht):
    """38x30 Gesicht -> 19x15 weißer, weicher Umriss (wie die Original-Umrisse in Icon_Eff)"""
    a = gesicht.split()[3].filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(1))
    w = Image.new("RGBA", gesicht.size, (255, 255, 255, 0)); w.putalpha(a)
    return w.resize((19, 15), Image.LANCZOS)


def gesicht_slot(p):
    i = p - 17
    return (38 * (i % 6), 160 + 30 * (i // 6), 38, 30)


def _schrift(gr):
    for f in ("C:/Windows/Fonts/ariblk.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/segoeuib.ttf"):
        try:
            return ImageFont.truetype(f, gr)
        except OSError:
            pass
    return ImageFont.load_default()


def name_bild(name):
    """128x20: weiße, leicht kursive Großbuchstaben mit dunklem Rand (wie die Namen in GoalResult_01)"""
    gr = 15
    f = _schrift(gr)
    c = Image.new("RGBA", (400, 40), (0, 0, 0, 0))
    ImageDraw.Draw(c).text((6, 6), name.upper(), font=f, fill=(245, 245, 250, 255), stroke_width=2,
                           stroke_fill=(30, 30, 40, 255))
    c = c.transform(c.size, Image.AFFINE, (1, 0.22, -4, 0, 1, 0), Image.BICUBIC)       # kursiv
    bb = c.getbbox() or (0, 0, 1, 1)
    c = c.crop(bb)
    if c.width > 124:
        c = c.resize((124, c.height), Image.LANCZOS)
    if c.height > 20:
        c = c.resize((c.width, 20), Image.LANCZOS)
    o = Image.new("RGBA", (128, 20), (0, 0, 0, 0))
    o.alpha_composite(c, ((128 - c.width) // 2, (20 - c.height) // 2))
    return o


def gesicht_bild(symbol):
    """Auswahlsymbol (54x30) -> 38x30 Gesicht mit hellem Rand (wie Icon_Eff)"""
    s = symbol.convert("RGBA")
    a = np.array(s)[..., 3] > 100
    ys, xs = np.nonzero(a)
    m = min(s.height, s.width)
    cx = int(xs.mean()) if len(xs) else s.width // 2
    x0 = min(max(0, cx - m // 2), s.width - m)
    t = s.crop((x0, 0, x0 + m, m)).resize((28, 28), Image.LANCZOS)
    A = np.array(t); A[..., 3] = np.where(A[..., 3] > 100, 255, 0)
    z = Image.new("RGBA", (38, 30)); z.alpha_composite(Image.fromarray(A), (5, 1))
    al = np.array(z)[..., 3] > 0
    rand = np.array(Image.fromarray((al * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(3))) > 0
    B = np.array(z); B[rand & ~al] = (240, 240, 245, 255)
    return Image.fromarray(B)


def atlas(figs, symbol_von):
    """figs {platz: b (name, …)}, symbol_von(b) -> 54x30 -> 256x256 RGBA"""
    at = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    for p, b in sorted(figs.items()):
        x, y, _, _ = name_slot(p); at.alpha_composite(name_bild(b["name"]), (x, y))
        g = gesicht_bild(symbol_von(b))
        x, y, _, _ = gesicht_slot(p); at.alpha_composite(g, (x, y))
        x, y, _, _ = silhouette_slot(p); at.alpha_composite(silhouette_bild(g), (x, y))
    return at


def c8_blob(img):
    """RGBA 256x256 -> GCIX/GVRT-Blob (C8, Palette RGB5A3, Flags 0x28 wie die Spieltexturen)"""
    w, h = img.size
    A = np.array(img.convert("RGBA"))
    deck = A[..., 3] >= 128
    rgb = Image.fromarray(A[..., :3])
    q = rgb.quantize(colors=255, method=Image.Quantize.MEDIANCUT)
    qi = np.array(q).astype(np.int32) + 1
    qi[~deck] = 0
    pal = q.getpalette()[:255 * 3]
    pw = [0x0000]                                              # 0 = durchsichtig
    for i in range(255):
        r, g, b = (pal[3 * i:3 * i + 3] + [0, 0, 0])[:3]
        pw.append(0x8000 | ((r >> 3) << 10) | ((g >> 3) << 5) | (b >> 3))
    palb = b"".join(struct.pack(">H", v) for v in pw)
    data = bytearray()
    for by in range(0, h, 4):
        for bx in range(0, w, 8):
            data += bytes(qi[by:by + 4, bx:bx + 8].astype(np.uint8).ravel())
    body = struct.pack(">HBBHH", 0, 0x28, 9, w, h) + palb + bytes(data)
    out = b"GCIX" + struct.pack("<I", 8) + bytes(8) + b"GVRT" + struct.pack("<I", len(body)) + body
    return out + bytes(-len(out) % 0x40)


def archiv_anhaengen(t, name, blob):
    """GTS-Texturarchiv (u16 n, u8, u8 flagbytes; u32 offs[n]; [flags n]; Namen\\0; Blobs) um eine Textur erweitern"""
    import mario_probe as mp
    alt = mp.texturarchiv_lesen(t)
    assert name not in [n for n, _ in alt], "schon vorhanden"
    n = len(alt)
    mitflags = t[3] == 1
    flags = list(t[4 + 4 * n:4 + 5 * n]) if mitflags else []
    eintraege = [(nm, b) for nm, b in alt] + [(name, blob)]
    flags += [0] if mitflags else []
    k = len(eintraege)
    kopf = bytearray(struct.pack(">HBB", k, t[2], t[3]))
    kopf += bytes(4 * k) + bytes(flags)
    for nm, _ in eintraege: kopf += nm.encode() + b"\0"
    kopf += bytes(-len(kopf) % 0x40 or 0)
    if len(kopf) < struct.unpack_from(">I", t, 4)[0]:          # Original beginnt bei 0x80 -> gleich halten
        kopf += bytes(struct.unpack_from(">I", t, 4)[0] - len(kopf))
    out = bytearray(kopf)
    offs = []
    for nm, b in eintraege:
        out += bytes(-len(out) % 0x40)
        offs.append(len(out)); out += b
    for i, o in enumerate(offs): struct.pack_into(">I", out, 4 + 4 * i, o)
    return bytes(out)


def gts_aendern(d, blob):
    import riders
    komp = riders.is_compressed(d)
    if komp: d = riders.decompress(d)
    gr = riders.read_archive(d)
    f = list(gr[0]["files"])
    f[1] = archiv_anhaengen(f[1], TEX_NAME, blob)
    gr[0]["files"] = f
    neu = riders.write_archive(gr)
    return riders.compress(neu) if komp else neu


def cmpr_blob(img):
    """16.12.: Speicher! C8 (+66 KB) ließ die Strecke nicht mehr laden (unsichtbar, Durchfallen). CMPR = 32 KB."""
    import gcenc
    w, h = img.size
    body = struct.pack(">HBBHH", 0, 0, 0x0E, w, h) + gcenc.encode_cmpr(np.asarray(img.convert("RGBA")))
    out = b"GCIX" + struct.pack("<I", 8) + bytes(8) + b"GVRT" + struct.pack("<I", len(body)) + body
    return out + bytes(-len(out) % 0x40)


def dateien(quelle, figs, symbol_von, ziel):
    """GTS* aus quelle (Originale oder schon mit Kartensymbolen) -> ziel. {iso_name: pfad}"""
    blob = cmpr_blob(atlas(figs, symbol_von))
    os.makedirs(ziel, exist_ok=True)
    out = {}
    for s in SPRACHEN:
        n = "GTS" + s
        d = open(os.path.join(quelle, n), "rb").read()
        neu = gts_aendern(d, blob)
        p = os.path.join(ziel, n); open(p, "wb").write(neu); out[n] = p
    return out


# ------------------------------------------------------------------ REL-Haken
def _ins(*w): return b"".join(struct.pack(">I", x & 0xFFFFFFFF) for x in w)


def anhang(us, b1, rel_id, start, plaetze):
    """Anhangteil ab Offset start (32-ausgerichtet): Tabellen + Höhlen. -> (bytes, relocs, umleiten, flicken)"""
    for a, w in ((H0, W_H0), (H1, W_H1), (H2, W_H2), (H3, W_H3), (M_GESICHT, W_MG), (M_UMRISS, W_MU), (M_LADEN, W_ML), (M_ZURUECK, W_MZ)):
        ist = struct.unpack_from(">I", us.mem, a - us.base)[0]
        assert ist == w, ("Ergebnis-Stelle geändert", hex(a), hex(ist))
    teil = bytearray()
    tn = 0                                   # Namen-Rechtecke 32 Zeilen
    tg = 512                                 # Gesicht-Rechtecke 32 Zeilen
    zn = bytearray(512); zg = bytearray(512)
    for p in plaetze:
        struct.pack_into(">4i", zn, 16 * p, *name_slot(p))
        struct.pack_into(">4i", zg, 16 * p, *gesicht_slot(p))
    zs = bytearray(512)
    for p in plaetze:
        struct.pack_into(">4i", zs, 16 * p, *silhouette_slot(p))
    ts = 1024                                # Umriss-Rechtecke 32 Zeilen
    teil += zn + zg + zs
    rl, um, fl = [], [], []
    def hoehle(code, relocs_rel, stelle):
        h = len(teil)
        teil.extend(code)
        for (o, typ, mod, sec, add) in relocs_rel:
            rl.append((start + h + o, typ, mod, sec, add))
        rl.append((start + h + len(code) - 4 + 0, 10, rel_id, 1, stelle + 4 - b1))
        fl.append((1, stelle - b1, 0x48000000)); um.append((1, stelle - b1, start + h))
    def dol(o, adr): return (o, 10, 0, 0, adr)
    LO = LISTE_ERGEBNIS - 0x81000000
    # H0 @0x8092AB30 (lbz r5,0xBA(r30); davor bl -> flüchtige Register frei): Figur>=17 -> Liste GoalResult,
    # Index 6 setzen UND laden (0x80066178 merkt nur, 0x80009098(3) -> 0x80065D0C lädt die Textur)
    c = _ins(W_H0,
             0x7CA50774,                              # extsb r5,r5
             0x2C050011,                              # cmpwi r5,17
             0x4180001C,                              # blt  +0x1C -> lbz/b
             0x3C600000,                              # lis  r3,liste@ha
             0x80630000,                              # lwz  r3,liste@l(r3)
             0x38800000 | INDEX,                      # li   r4,6
             0x48000001,                              # bl   0x80066178
             0x38600003,                              # li   r3,3
             0x48000001,                              # bl   0x80009098
             W_H0,                                    # lbz  r5,0xBA(r30)
             0x48000000)                              # b    Stelle+4
    hoehle(c, [(18, 6, rel_id, 4, LO), (22, 4, rel_id, 4, LO), dol(28, 0x80066178), dol(36, 0x80009098)], H0)
    # H1 @0x8092AB50: add r4,r26,r5 ; Figur>=17 -> r4 = eigene Zeile
    c = _ins(W_H1,
             0x2C050000 | (17 * 16),                  # cmpwi r5,0x110
             0x41800010,                              # blt  +0x10 -> b zurück
             0x3C800000,                              # lis  r4,tab@ha
             0x38840000,                              # addi r4,r4,tab@l
             0x7C842A14,                              # add  r4,r4,r5
             0x48000000)                              # b    Stelle+4
    hoehle(c, [(14, 6, None, "A", start + tn), (18, 4, None, "A", start + tn)], H1)
    # H2 @0x8092AC64 (nach dem Namen): Figur>=17 -> Index 0 setzen und laden; dann r0 neu lesen, cmpwi r0,0x320
    c = _ins(0x881E00BA,                              # lbz  r0,0xBA(r30)
             0x7C000774,                              # extsb r0,r0
             0x2C000011,                              # cmpwi r0,17
             0x4180001C,                              # blt  +0x1C
             0x3C600000,                              # lis  r3,liste@ha
             0x80630000,                              # lwz  r3,liste@l(r3)
             0x38800000,                              # li   r4,0
             0x48000001,                              # bl   0x80066178
             0x38600003,                              # li   r3,3
             0x48000001,                              # bl   0x80009098
             0x3C600000,                              # lis  r3,0x81017920@ha
             0x80030000,                              # lwz  r0,0x81017920@l(r3)
             W_H2,                                    # cmpwi r0,0x320
             0x48000000)
    hoehle(c, [(18, 6, rel_id, 4, LO), (22, 4, rel_id, 4, LO), dol(28, 0x80066178), dol(36, 0x80009098),
               (42, 6, rel_id, 4, BSS_RENNEN - 0x81000000), (46, 4, rel_id, 4, BSS_RENNEN - 0x81000000)], H2)
    # H3: li r4,5 ; Figur>=17 (r5 = Figur*16) -> Liste GoalResult, Index 6, r15 = eigene Zeile
    c = _ins(W_H3,
             0x2C050000 | (17 * 16),                  # cmpwi r5,0x110
             0x4180001C,                              # blt  +0x1C -> b zurück
             0x3DE00000,                              # lis  r15,tab@ha
             0x39EF0000,                              # addi r15,r15,tab@l
             0x7DEF2A14,                              # add  r15,r15,r5
             0x3C600000,                              # lis  r3,liste@ha
             0x80630000,                              # lwz  r3,liste@l(r3)
             0x38800000 | INDEX,                      # li   r4,6
             0x48000000)
    hoehle(c, [(14, 6, None, "A", start + tg), (18, 4, None, "A", start + tg),
               (26, 6, rel_id, 4, LISTE_ERGEBNIS - 0x81000000), (30, 4, rel_id, 4, LISTE_ERGEBNIS - 0x81000000)], H3)
    # COM-Marken: Zeilenzeiger (r5=(Figur+5)*16 -> r15, r4=(Figur+0x16)*16 -> r20)
    c = _ins(W_MG, 0x2C050000 | (22 * 16), 0x41800010, 0x3DE00000, 0x39EF0000, 0x7DEF2A14, 0x48000000)
    hoehle(c, [(14, 6, None, "A", start + tg - 5 * 16), (18, 4, None, "A", start + tg - 5 * 16)], M_GESICHT)
    c = _ins(W_MU, 0x2C040000 | (39 * 16), 0x41800010, 0x3E800000, 0x3A940000, 0x7E942214, 0x48000000)
    hoehle(c, [(14, 6, None, "A", start + ts - 22 * 16), (18, 4, None, "A", start + ts - 22 * 16)], M_UMRISS)
    # vor dem Zeichnen: Figur>=17 -> ce_ergebnis laden; am Schleifenende wieder Icon_Eff
    for stelle, w_alt, liste, idx in ((M_LADEN, W_ML, LISTE_ERGEBNIS, INDEX), (M_ZURUECK, W_MZ, LISTE_SPIEL, 5)):
        c = _ins(0x887E00BA,                          # lbz  r3,0xBA(r30)
                 0x7C630774,                          # extsb r3,r3
                 0x2C030011,                          # cmpwi r3,17
                 0x4180001C,                          # blt  +0x1C
                 0x3C600000, 0x80630000,              # r3 = *liste
                 0x38800000 | idx,                    # li   r4,idx
                 0x48000001,                          # bl   0x80066178
                 0x38600003,                          # li   r3,3
                 0x48000001,                          # bl   0x80009098
                 w_alt,
                 0x48000000)
        hoehle(c, [(18, 6, rel_id, 4, liste - 0x81000000), (22, 4, rel_id, 4, liste - 0x81000000),
                   dol(28, 0x80066178), dol(36, 0x80009098)], stelle)
    return bytes(teil), rl, um, fl
