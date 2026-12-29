"""Menü-Korrektur (1.0.1, 21.12.): Original-Tippfehler „S-R Exterme Gear“ -> „S-R Extreme Gear“ im Hauptmenü.

Übernommen aus work/menue_grafik/extreme_gear_fix.py (Analyse-Karte, 21.12.), dort stehen Herleitung und Bildprobe.
Fundort: files/TSC (Riders-LZSS), Archivgruppe 0x9C4F, Datei 1 (GVR-Liste), Textur 0 „ad_bg_00“, 512x512, C4.
Behebung: in den Zeilen 364..376 werden die Pixelblöcke „e“ (x 418-423) und „r“ samt Lücke (x 424-428) vertauscht.
Palette, Größe und alle übrigen Pixel und Dateien bleiben gleich. Es werden keine Bilddaten mitgeliefert:
die Korrektur rechnet aus der TSC der eigenen Disc.

Bauschritt (build_overclocked.py): einbauen(files, root, ziel_ordner) -> TSC und die deutschen Grafik-Korrekturen
(GTSG, TSGMG, TSEXG aus tools/menue_deutsch.py). bauen(quelle, ziel) schreibt nur die korrigierte TSC.
    py tools/menue_korrektur.py [quelle] [ziel]   -> prüft und schreibt (Standard: extracted_us/files/TSC -> work/us/menue_korrektur/TSC)
"""
import os, struct, sys
HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HIER, ".."))
sys.path.insert(0, HIER)
import riders  # noqa: E402

GRUPPE, DATEI, TEXTUR = 0x9C4F, 1, 0
ZEILEN = range(364, 377)
E_BLOCK = (418, 424)      # x von..bis (ohne Ende): „e“
R_BLOCK = (424, 429)      # „r“ samt Abstand


def _gvrt(arch, i):
    o = struct.unpack_from(">I", arch, 4 + 4 * i)[0]
    j = arch.find(b"GVRT", o)
    fmt = arch[j + 0x0B]
    w, h = struct.unpack_from(">HH", arch, j + 0x0C)
    return j, fmt, w, h


def _index_lesen(body, w, h):
    px = [[0] * w for _ in range(h)]
    p = 0
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for y in range(8):
                for x in range(0, 8, 2):
                    b = body[p]; p += 1
                    px[ty + y][tx + x] = b >> 4
                    px[ty + y][tx + x + 1] = b & 15
    return px


def _index_schreiben(px, w, h):
    out = bytearray()
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for y in range(8):
                for x in range(0, 8, 2):
                    out.append((px[ty + y][tx + x] << 4) | px[ty + y][tx + x + 1])
    return bytes(out)


def textur_korrigieren(arch):
    """arch: GVR-Liste (Datei 1 der Gruppe 0x9C4F). Gibt die korrigierte Liste zurück (gleich lang)."""
    j, fmt, w, h = _gvrt(arch, TEXTUR)
    assert fmt == 8 and (w, h) == (512, 512), "unerwartete Textur %d %dx%d" % (fmt, w, h)
    start = j + 0x10 + 32                      # 16 Palettenfarben à 2 Bytes
    n = w * h // 2
    px = _index_lesen(arch[start:start + n], w, h)
    for y in ZEILEN:
        e = px[y][E_BLOCK[0]:E_BLOCK[1]]
        r = px[y][R_BLOCK[0]:R_BLOCK[1]]
        px[y][E_BLOCK[0]:R_BLOCK[1]] = r + e
    neu = bytearray(arch)
    neu[start:start + n] = _index_schreiben(px, w, h)
    return bytes(neu)


def tsc_korrigieren(daten):
    """daten: Inhalt von files/TSC (komprimiert oder nicht). Gibt die korrigierte Datei zurück, in derselben Form."""
    komp = riders.is_compressed(daten)
    d = riders.decompress(daten) if komp else daten
    gruppen = riders.read_archive(d)
    g = next(g for g in gruppen if g["id"] == GRUPPE)
    g["files"][DATEI] = textur_korrigieren(g["files"][DATEI])
    neu = riders.write_archive(gruppen)
    return riders.compress(neu) if komp else neu


def pruefen(alt, neu):
    """Gegenprobe: gleiche Länge entpackt, nur Gruppe 0x9C4F Datei 1 anders. Gibt eine Liste der Abweichungen zurück."""
    d0 = riders.decompress(alt) if riders.is_compressed(alt) else alt
    d1 = riders.decompress(neu) if riders.is_compressed(neu) else neu
    fehler = []
    g0 = {g["id"]: g["files"] for g in riders.read_archive(d0)}
    g1 = {g["id"]: g["files"] for g in riders.read_archive(d1)}
    if sorted(g0) != sorted(g1):
        fehler.append("Gruppen anders")
    for gid, fs in g1.items():
        for k, f in enumerate(fs):
            if (gid, k) != (GRUPPE, DATEI) and f != g0.get(gid, [None] * (k + 1))[k]:
                fehler.append("Gruppe %#x Datei %d anders" % (gid, k))
    if g1[GRUPPE][DATEI] == g0[GRUPPE][DATEI]:
        fehler.append("ad_bg_00 nicht geändert")
    elif len(g1[GRUPPE][DATEI]) != len(g0[GRUPPE][DATEI]):
        fehler.append("ad_bg_00 andere Länge")
    return fehler


def bauen(quelle, ziel):
    """Liest files/TSC der eigenen Disc, schreibt die korrigierte Fassung nach ziel (nur wenn neu nötig)."""
    alt = open(quelle, "rb").read()
    neu = tsc_korrigieren(alt)
    f = pruefen(alt, neu)
    if f:
        raise RuntimeError("Menü-Korrektur TSC: " + "; ".join(f))
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    if not (os.path.isfile(ziel) and open(ziel, "rb").read() == neu):
        open(ziel, "wb").write(neu)
    return ziel


DEUTSCH = ("GTSG", "TSGMG", "TSEXG")       # deutsche Grafik-Korrekturen (tools/menue_deutsch.py)


def einbauen(files, root, ziel_ordner):
    """Bauschritt (build_overclocked.py, nach Menü und Figuren): TSC und die deutschen Dateien korrigieren.
    files: {ISO-Name: Pfad relativ zu root}. Quelle ist die schon gebaute Fassung aus files (z. B. TSGMG aus
    menu_variant), sonst die Datei der eigenen Disc. Gibt {ISO-Name: neuer Pfad relativ zu root} zurück."""
    import menue_deutsch
    out = {}
    for name in ("TSC",) + DEUTSCH:
        quelle = os.path.join(root, files[name]) if name in files else os.path.join(root, "extracted_us", "files", name)
        ziel = os.path.join(ziel_ordner, name)
        alt = open(quelle, "rb").read()
        neu = tsc_korrigieren(alt) if name == "TSC" else menue_deutsch.datei_korrigieren(name, alt)
        if name == "TSC":
            f = pruefen(alt, neu)
            if f:
                raise RuntimeError("Menü-Korrektur TSC: " + "; ".join(f))
        elif neu == alt:
            raise RuntimeError("Menü-Korrektur %s: nichts geändert" % name)
        os.makedirs(ziel_ordner, exist_ok=True)
        if not (os.path.isfile(ziel) and open(ziel, "rb").read() == neu):
            open(ziel, "wb").write(neu)
        out[name] = os.path.relpath(ziel, root).replace("\\", "/")
    return out


if __name__ == "__main__":
    q = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "extracted_us", "files", "TSC")
    z = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "work", "us", "menue_korrektur", "TSC")
    bauen(q, z)
    print("TSC korrigiert:", os.path.getsize(q), "->", os.path.getsize(z), "Bytes, nur ad_bg_00 geändert ->", z)
