"""Analyse-Karte 16.12.: Bilder der Figurenauswahl für neue Plätze (TSGM<Sprache>, Gruppe 0x9C50, Datei 4 = Szene, 5 = Texturen).
Hängt an: Textur "ce_icon2" (Symbole Seite 2, 4x4-Raster wie ce_icon), je neuer Figur Porträt "player_<name>" (128x128)
und Namenszug "ce_name_<name>" (256x32). Teile: 16 Symbolteile Seite 2 (Platz d = Rasterposition), dann je Figur Porträt, Name.
Rückgabe: Teilenummern für den Haken (auswahl_seite2.py) und die Rezepte (tcoau8CharaImageTexNo / NameTexNo).
Bildquellen nur als Rechenschritt aus eigenen Kopien (z. B. Double Dash menu.arc)."""
import os, struct, sys
from PIL import Image, ImageDraw, ImageFont
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort as ORT  # noqa: E402
import riders, gno, menu_variant as mv

SPRACHEN = "EFGIJS"
QUELLE = os.environ.get("TSGM_QUELLE")      # Ordner mit unveränderten TSGM-Dateien (sonst disc selbst)
# Symbolteil je Rasterposition d (0..15) im Original (Objekte 9..15 = d0..6, Objekte nach Platz 0..8 = d7..15)
SYMBOL_TEIL = [59, 58, 62, 56, 60, 61, 55, 57, 64, 63, 65, 70, 69, 71, 66, 67]
ZELLE = (54, 30)                     # Symbolgröße im Atlas (0.211 x 0.234 von 256 x 128)


def figur_d(fig):
    return fig - 17 if 17 <= fig <= 24 else fig - 25 + 8 if 25 <= fig <= 31 else None


def mario_bilder():
    import gc_nintendo as gn, quellen_skelett as qs
    a = gn.rarc(qs.hole("Mario Kart Double Dash.iso", "SceneData/English/menu.arc"))
    gesicht = gn.bti(a["timg/mario.bti"]).convert("RGBA")
    import modell_bild as mb
    d = qs.hole("Mario Kart Double Dash.iso", "MRAM.arc")
    try: m = gn.rarc(gn.entpacke(d))
    except Exception: m = gn.rarc(d)
    tris, tex = gn.j3d(m["item/item_koura_green.bmd"])
    board = mb.rendern(tris, tex, ZS=1, neig=30, groesse=128, rand=12)
    return {"name": "MARIO", "farbe": (235, 40, 40), "gesicht": gesicht, "board": board, "boardname": "Koopa Shell"}


def boardname(b):
    c = Image.new("RGBA", (96, 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    f = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 13)
    w = d.textlength(b["boardname"], font=f)
    d.text(((96 - w) / 2, 0), b["boardname"], font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(30, 40, 60, 255))
    return c


def symbol(b):
    g = b["gesicht"]
    bbox = g.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox() or (0, 0) + g.size
    g = g.crop(bbox)
    s = min(ZELLE[0] / g.width, ZELLE[1] / g.height)
    g = g.resize((max(1, int(g.width * s)), max(1, int(g.height * s))), Image.LANCZOS)
    c = Image.new("RGBA", ZELLE, (0, 0, 0, 0))
    c.alpha_composite(g, ((ZELLE[0] - g.width) // 2, ZELLE[1] - g.height))
    return c


def portraet(b):
    g = b["gesicht"]
    bbox = g.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox() or (0, 0) + g.size
    g = g.crop(bbox)
    s = min(120 / g.width, 120 / g.height)
    g = g.resize((int(g.width * s), int(g.height * s)), Image.LANCZOS)
    c = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
    c.alpha_composite(g, ((128 - g.width) // 2, 128 - g.height - 2))
    return c


def namenszug(b):
    c = Image.new("RGBA", (256, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    try:
        f = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", 20)
    except OSError:
        f = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
    d.text((4, 2), b["name"], font=f, fill=b["farbe"] + (255,), stroke_width=2, stroke_fill=(20, 20, 20, 255))
    return c


def bauen(figuren):
    """figuren: {platz: bilder-dict} -> (Symbol-Atlas, [(platz, porträt, name)])"""
    atlas = Image.new("RGBA", (256, 128), (0, 0, 0, 0))
    lage = {}
    for k, (platz, b) in enumerate(sorted(figuren.items())):
        x, y = (k % 4) * 64 + 1, (k // 4) * 32 + 1
        atlas.alpha_composite(symbol(b), (x, y)); lage[platz] = (x, y)
    return atlas, lage


# Standardboard je Originalfigur (Teilenummern aus den alten 17er-Tabellen, Index 0x28 + Figur)
GB_ORIG = [134, 135, 136, 137, 138, 139, 140, 140, 142, 141, 140, 140, 166, 167, 170, 168, 169]
GN_ORIG = [0, 1, 2, 3, 4, 5, 6, 6, 8, 7, 6, 6, 32, 33, 36, 34, 35]
BILD = os.path.join(HIER, "auswahl_bilder"); FUT = os.path.join(HIER, "future_bilder")


def _symbol_aus(img):
    """beliebiges Gesichts-/Symbolbild -> 54x30 Zelle (unten bündig, mittig)"""
    bb = img.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox() or (0, 0) + img.size
    g = img.crop(bb)
    s_ = min(ZELLE[0] / g.width, ZELLE[1] / g.height, 1.0 if g.height <= ZELLE[1] else 9)
    g = g.resize((max(1, int(g.width * s_)), max(1, int(g.height * s_))), Image.LANCZOS)
    c = Image.new("RGBA", ZELLE, (0, 0, 0, 0)); c.alpha_composite(g, ((ZELLE[0] - g.width) // 2, ZELLE[1] - g.height))
    return c


def _us_symbol(teil):
    """Originalsymbol (Teil 55..71) aus ce_icon"""
    import riders
    a = Image.open(os.path.join(BILD, "01_ce_icon.png")).convert("RGBA")
    r = _us_teile()[teil]
    return a.crop((round(r[0] * 256), round(r[1] * 128), round((r[0] + r[2]) * 256), round((r[1] + r[3]) * 128)))


def _us_teile():
    import riders
    d = open(os.path.join(QUELLE or "", "TSGMG") if QUELLE else os.path.join(ORT.ROOT, "extracted_us", "files", "TSGMG"), "rb").read()
    if riders.is_compressed(d): d = riders.decompress(d)
    sc = [g for g in riders.read_archive(d) if g["id"] == 0x9C50][0]["files"][4]
    po = struct.unpack_from(">I", sc, 0x0C)[0]
    return {k: struct.unpack_from(">I4f", sc, po + 8 + 20 * k)[1:] for k in range(55, 72)}


def umfaerben(img, regel):
    """Rechenschritt: Farbton-Bereich -> Zielfarbton (Super-Formen)"""
    import numpy as np
    a = np.asarray(img.convert("RGBA")).astype(float) / 255
    import colorsys
    rgb = a[..., :3]
    mx, mn = rgb.max(-1), rgb.min(-1)
    v = mx; s_ = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    d = np.maximum(mx - mn, 1e-6)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.where(mx == r, (g - b) / d % 6, np.where(mx == g, (b - r) / d + 2, (r - g) / d + 4)) * 60
    m = regel["maske"](h, s_, v) & (a[..., 3] > 0.05)
    h2 = np.where(m, regel["ton"], h); s2 = np.where(m, np.clip(regel.get("satt", lambda x: x)(s_), 0, 1), s_)
    v2 = np.where(m, np.clip(regel.get("hell", lambda x: x)(v), 0, 1), v)
    c = v2 * s2; x = c * (1 - np.abs((h2 / 60) % 2 - 1)); m0 = v2 - c
    k = (h2 // 60).astype(int) % 6
    R = np.choose(k, [c, x, 0 * c, 0 * c, x, c]); G = np.choose(k, [x, c, c, x, 0 * c, 0 * c]); B = np.choose(k, [0 * c, 0 * c, x, c, c, x])
    out = np.dstack([R + m0, G + m0, B + m0, a[..., 3]])
    return Image.fromarray((np.clip(out, 0, 1) * 255).astype("uint8"), "RGBA")


SUPER_REGEL = {
    "Sonic": {"maske": lambda h, s, v: (h > 185) & (h < 260) & (s > 0.25), "ton": 50, "satt": lambda s: s * 0 + 0.75, "hell": lambda v: v * 0.45 + 0.58},
    "Tails": {"maske": lambda h, s, v: (h > 12) & (h < 48) & (s > 0.3), "ton": 55, "satt": lambda s: s * 0.45, "hell": lambda v: v * 0.5 + 0.5},
    "Knuckles": {"maske": lambda h, s, v: ((h > 335) | (h < 14)) & (s > 0.35) & (v > 0.25), "ton": 335, "satt": lambda s: s * 0.55, "hell": lambda v: v * 0.5 + 0.5},
    "Amy": {"maske": lambda h, s, v: (h > 290) & (h < 352) & (s > 0.2), "ton": 350, "satt": lambda s: s * 0.8, "hell": lambda v: v * 0.7 + 0.3},
    "Shadow": {"maske": lambda h, s, v: (v > 0.05) & (v < 0.62) & ~(((h < 25) | (h > 335)) & (s > 0.45)), "ton": 50, "satt": lambda s: s * 0 + 0.4, "hell": lambda v: v * 0.6 + 0.5},
    "Metal": {"maske": lambda h, s, v: (h > 190) & (h < 260) & (s > 0.25), "ton": 238, "satt": lambda s: s * 0.9, "hell": lambda v: v * 0.55},
}


def namenszug(b):
    c = Image.new("RGBA", (256, 32), (0, 0, 0, 0))
    d = ImageDraw.Draw(c)
    gr = 20 if len(b["name"]) <= 12 else 15
    try:
        f = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", gr)
    except OSError:
        f = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", gr)
    d.text((4, 2 + (20 - gr) // 2), b["name"], font=f, fill=b["farbe"] + (255,), stroke_width=2, stroke_fill=(20, 20, 20, 255))
    bb = c.getbbox()
    if bb and bb[2] > 160:                           # auf 162 px Breite des Namensteils stauchen
        z = c.crop((0, 0, bb[2] + 1, 32)).resize((160, 32), Image.LANCZOS)
        c = Image.new("RGBA", (256, 32), (0, 0, 0, 0)); c.alpha_composite(z, (0, 0))
    return c


def future_bilder(platz):
    """Rechenschritt aus der eigenen Future-Kopie (TSGME Gruppe 0x9C50: newchar*, newicons, newnames)"""
    nm, nc, ic, nr = {24: ("BLAZE", 2, (0, 1), 1), 25: ("METAL SONIC", 1, (0, 0), 0), 26: ("CHAOS", 5, (1, 0), 4),
                      27: ("COSMO", 15, (3, 2), 14), 28: ("SILVER", 3, (0, 2), 2), 29: ("VECTOR", 7, (1, 2), 6)}[platz]
    icons = Image.open(os.path.join(FUT, "newicons.png")).convert("RGBA")
    namen = Image.open(os.path.join(FUT, "newnames.png")).convert("RGBA")
    p = Image.open(os.path.join(FUT, "newchar%d.png" % nc)).convert("RGBA")
    sym = icons.crop((ic[1] * 64, ic[0] * 32, ic[1] * 64 + 64, ic[0] * 32 + 32))
    zug = Image.new("RGBA", (256, 32), (0, 0, 0, 0)); zug.alpha_composite(namen.crop((0, nr * 32, 256, nr * 32 + 32)), (0, 0))
    # 16.12.: eigenes Standard-Board aus Future (newgear<N> = Figur N); Name selbst gezeichnet (gearnametext hat ungleiche Spalten)
    gear_nr, gname = {24: (2, "Flame Lance"), 25: (1, "Metal Star"), 26: (5, "Mystic Ruin"), 27: (15, "Primrose"),
                      28: (3, "Psychic Wave"), 29: (7, "Hard Boiled")}[platz]
    bd = Image.open(os.path.join(FUT, "newgear%d.png" % gear_nr)).convert("RGBA").resize((128, 128), Image.LANCZOS)
    bn = boardname({"boardname": gname})
    return {"name": nm, "portraet_bild": p, "symbol_bild": _symbol_aus(sym), "name_bild": zug, "board": bd, "boardname_bild": bn}


SUPER_BASIS = {18: ("SUPER SONIC", "Sonic", "72_player_snc", 59), 19: ("SUPER TAILS", "Tails", "74_player_tail", 58),
               20: ("SUPER KNUCKLES", "Knuckles", "69_player_nuc", 62), 21: ("SUPER AMY", "Amy", "62_player_amy", 56),
               22: ("SUPER SHADOW", "Shadow", "71_player_shw", 65), 23: ("NEO METAL SONIC", "Metal", None, None)}


def board_aus_exg(datei):
    """16.12.: Future-Boardmodell (EXGxx: CSTM-Kopf, GNO, GCIX/GVRT) rendern – z. B. EXGEA = Black Shot (Rechenschritt)"""
    import quellen_skelett as qs, gctex, fremdfigur as ff, modell_bild as mb
    d = qs.hole("Overclocked auf Riders Future.iso", datei)
    i = d.find(b"GCIX"); g = d[d.find(b"GVRT", i):]
    fmt, w, h = g[0x0B], *struct.unpack_from(">HH", g, 0xC)
    body, tl = g[0x10:], None
    if fmt in (8, 9):
        n_ = 32 if fmt == 8 else 512; tl, body = body[:n_], body[n_:]
    tex = gctex.decode(fmt, w, h, body, tl, g[0xA] >> 4).convert("RGBA")
    tris = [("t", [(v[0], v[2]) for v in tr]) for x in ff.netzsaetze(d[0x20:i]) if x["texmaps"] for tr in x["tris"]]
    return mb.rendern(tris, {"t": tex}, ZS=1, neig=30, rand=12).convert("RGBA")


def super_bilder(platz):
    nm, basis, bild, teil = SUPER_BASIS[platz]
    R = SUPER_REGEL[basis]
    if bild:
        p = Image.open(os.path.join(BILD, bild + ".png")).convert("RGBA")
        sym = _us_symbol(teil)
    else:                                            # Neo Metal aus Future-Metal
        f = future_bilder(25); p = f["portraet_bild"]; sym = f["symbol_bild"]
    out = {"name": nm, "farbe": (255, 205, 40) if basis != "Metal" else (90, 110, 220),
           "portraet_bild": umfaerben(p, R), "symbol_bild": _symbol_aus(umfaerben(sym, R))}
    if basis == "Metal":                             # Neo Metal: Board wie Metal Sonic (Metal Star)
        f = future_bilder(25); out["board"], out["boardname_bild"] = f["board"], f["boardname_bild"]
    if basis == "Shadow":                            # wie Shadow im Original beim Start
        # Nutzer 16.12.: Black Shot wie Shadow in Future (Modell EXGEA gerendert)
        out["board"] = board_aus_exg("EXGEA")
        out["boardname_bild"] = boardname({"boardname": "Black Shot"})
    return out


def szene_aendern(scene, arch, figuren, ersatz=None):
    """16.12. abends: je Figur eine eigene 256x256-Textur (Porträt 0,0; eigenes Board 128,0; Name 0,128; Boardname 0,160),
    Symbole Seite 2 in einer 256x128-Textur (Zellen 64x32). Teile: 16 Symbole, je Figur Porträt+Name (+Board+Boardname)."""
    ersatz = ersatz or {}
    atlas = Image.new("RGBA", (256, 128), (0, 0, 0, 0))
    lage = {}
    for platz, b in sorted(figuren.items()):
        d = figur_d(platz)
        x, y = (d % 4) * 64 + 1, (d // 4) * 32 + 1
        atlas.alpha_composite(b.get("symbol_bild") or symbol(b), (x, y)); lage[platz] = (x, y)
    arch, t_sym = mv.append_texture(arch, "ce_icon2", gno.gvr(0x05, 256, 128, mv.encode_rgb5a3(atlas), 1))
    po = struct.unpack_from(">I", scene, 0x0C)[0]
    n = struct.unpack_from(">I", scene, po)[0]
    teile = []
    # 16.12. mittags: Symbole nicht mehr als Szenenteile, sondern als REL-Sätze (alt/neu), siehe auswahl_seite2.symbol_code
    sym = []
    for d in range(16):
        fig = 17 + d if d < 8 else 25 + d - 8
        if fig in lage and d != 15:
            x, y = lage[fig]
            neu = struct.pack(">I4f", t_sym, x / 256, y / 128, ZELLE[0] / 256, ZELLE[1] / 128)
        else:
            neu = struct.pack(">I4f", t_sym, 0.0, 0.0, 1 / 256, 1 / 128)
        dst = SYMBOL_TEIL[d]
        sym.append([dst, scene[po + 8 + 20 * dst: po + 28 + 20 * dst].hex(), neu.hex()])
    erg = {"n_alt": n, "symbol": sym, "bild": {}, "name": {}, "board_bild": {}, "board_name": {}}
    # 16.12. spät: Speicher! 13 RGB5A3-Texturen (+1,8 MB) liefen über (Absturz beim Menü). Jetzt CMPR (4 bit),
    # zwei Figuren je 256x256 (Porträts 0,0 / 128,0; Namen 0,128 / 0,160; Boardnamen 0,192 / 0,208), Board-Bilder je 128x128.
    import numpy as np, gcenc
    def cmpr(img):
        return gno.gvr(0x0E, img.width, img.height, gcenc.encode_cmpr(np.asarray(img.convert("RGBA"))), 1)
    liste = sorted(figuren.items())
    for k in range(0, len(liste), 2):
        paar = liste[k:k + 2]
        tx = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
        for j, (platz, b) in enumerate(paar):
            tx.alpha_composite(b.get("portraet_bild") and b["portraet_bild"].resize((128, 128), Image.LANCZOS) or portraet(b), (128 * j, 0))
            tx.alpha_composite((b.get("name_bild") or namenszug(b)).crop((0, 0, 256, 32)), (0, 128 + 32 * j))
            if b.get("board") is not None:
                tx.alpha_composite(b.get("boardname_bild") or boardname(b), (0, 192 + 16 * j))
        arch, tn = mv.append_texture(arch, "ce_fig%02d" % paar[0][0], cmpr(tx))
        for j, (platz, b) in enumerate(paar):
            erg["bild"][platz] = n + len(teile); teile.append((tn, (0.5 * j, 0.0, 0.5, 0.5)))
            erg["name"][platz] = n + len(teile); teile.append((tn, (0.0, (128 + 32 * j) / 256, 162 / 256, 32 / 256)))
            if b.get("board") is not None:
                bt = Image.new("RGBA", (128, 128), (0, 0, 0, 0)); bt.alpha_composite(b["board"], (0, 0))
                arch, tb = mv.append_texture(arch, "ce_brd%02d" % platz, cmpr(bt))
                erg["board_bild"][platz] = n + len(teile); teile.append((tb, (0.0, 0.0, 1.0, 1.0)))
                erg["board_name"][platz] = n + len(teile); teile.append((tn, (0.0, (192 + 16 * j) / 256, 94 / 256, 15 / 256)))
            else:
                e_ = ersatz.get(platz, 0)
                erg["board_bild"][platz], erg["board_name"][platz] = b.get("board_teil") or (GB_ORIG[e_], GN_ORIG[e_])
    assert n + len(teile) <= 255, n + len(teile)
    out = bytearray(scene[:po + 8 + 20 * n])
    for tex, rect in teile:
        out += struct.pack(">I4f", tex, *rect)
    struct.pack_into(">I", out, po, n + len(teile))
    out += scene[po + 8 + 20 * n:]
    out += bytes(-len(out) % 0x20)
    return bytes(out), arch, erg


def alle_figuren():
    """Platz -> Bilder (Mario, Super-Formen, Future-Figuren) und Platz -> Ersatzfigur"""
    import super_bauen as SB
    figs = {17: mario_bilder()}
    for p in SB.BELEGUNG:
        figs[p] = super_bilder(p) if p in SB.SUPER else future_bilder(p)
    ers = {p: v[2] for p, v in SB.BELEGUNG.items()}
    ers[17] = 0
    return figs, ers


def dateien(disc_files, figuren, schreiben=True, ersatz=None):
    erg = None
    for s in SPRACHEN:
        p = os.path.join(disc_files, "TSGM" + s)
        q = os.path.join(QUELLE, "TSGM" + s) if QUELLE else p
        d = open(q, "rb").read()
        komp = riders.is_compressed(d)
        if komp: d = riders.decompress(d)
        gr = riders.read_archive(d)
        g = [x for x in gr if x["id"] == 0x9C50][0]
        f = list(g["files"])
        f[4], f[5], e = szene_aendern(f[4], f[5], figuren, ersatz)
        assert erg is None or e == erg
        erg = e
        g["files"] = f
        neu = riders.write_archive(gr)
        if komp: neu = riders.compress(neu)
        if schreiben: open(p, "wb").write(neu)
    return erg


if __name__ == "__main__":
    figs = {17: mario_bilder()}
    atlas, lage = bauen(figs)
    atlas.save(os.path.join(HIER, "auswahl_bilder", "neu_ce_icon2.png"))
    portraet(figs[17]).save(os.path.join(HIER, "auswahl_bilder", "neu_player_mario.png"))
    namenszug(figs[17]).save(os.path.join(HIER, "auswahl_bilder", "neu_name_mario.png"))
    print("Vorschau gespeichert")
