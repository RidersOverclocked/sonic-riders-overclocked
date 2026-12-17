"""Persona 5 Royal (PC, Steam) – Daten lesen. Eigener Leser, keine fremden Werkzeuge.

CPK: tools/cpk.py (CRI CPK + CRILAYLA). P5R-Besonderheit (gesichert, 2026-12-12, an allen
215 Mementos-Modellen geprüft): die GESPEICHERTEN Bytes 0x20..0x420 jeder Datei ab 0x820 Byte
sind mit den folgenden 0x400 Bytes per XOR verschlüsselt (data[i] ^= data[i+0x400]), aber nur wenn
  der TOC-UserString "CRI_CFATTR:ENCRYPT" lautet. Bei
komprimierten Dateien betrifft das den CRILAYLA-Block, also VOR dem Entpacken entschlüsseln.

Modelle: Atlus GFD (GFS0, Big-Endian, Version 0x01105100), siehe gfd_* unten.

Aufruf (Spielordner = steamapps/common/P5R, mit CPK/BASE.CPK; für list/extract/import aus der Umgebung P5R_DIR):
  python tools/p5r.py einlesen <spielordner>          was Mementos braucht -> strecken/_p5r/roh (BOOST „Weitere Spiele“)
  python tools/p5r.py list   <regex>                 Dateien in BASE.CPK auflisten
  python tools/p5r.py extract <regex> <zielordner>   Dateien entpacken (entschlüsselt)
  python tools/p5r.py info <datei.GFS|GMD>           Knoten/Meshes/Materialien zeigen
"""
import os
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpk  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ROH = os.path.join(os.environ.get("P5R_LIB") or os.path.join(ROOT, "strecken", "_p5r"), "roh")   # Spieldaten für Mementos; P5R_LIB = Testbibliothek

# Was tools/build_mementos.py aus P5R liest (Lesespur eines Probebaus 13.12.2026, 45 Dateien, 628 MB), mit SHA-1 der
# Steam-Fassung buildid 15515071. Sind die Dateien gleich, läuft der Bau bitgleich, auch bei anderer buildid.
MEMENTOS_DATEIEN = [
    ("MODEL/CHARACTER/ENEMY/SYMBOL/SYM900.GMD", "c82451432226aa34f033430985fe9977d48cffe7"),
    ("MODEL/FIELD_TEX/F091_206_0.GFS", "1cd275a691a5ef4ca5941535c5699eb3e4d9369c"),
    ("MODEL/FIELD_TEX/F091_209_0.GFS", "e6a2418d7b86bdff44aacce98c15db2e66794c4c"),
    ("MODEL/FIELD_TEX/F091_210_0.GFS", "16784f2d3a67414ea91db69e1075667fc5e517a0"),
    ("MODEL/FIELD_TEX/F091_220_0.GFS", "6fe9d465739b9e286ce258fc000381d68ccb765f"),
    ("MODEL/FIELD_TEX/F091_221_0.GFS", "042cb7ae826aa705cb71bcd22a881921b417c8da"),
    ("MODEL/FIELD_TEX/F091_230_0.GFS", "3a3729080473bed4e57888b4d249094caae56fce"),
    ("MODEL/FIELD_TEX/F091_241_0.GFS", "0822289d0dacef31d0f20160c29a5b53e3276e2e"),
    ("MODEL/FIELD_TEX/F093_206_0.GFS", "2a3eb6e76adfbe97f1afc07a92630756bfbb3614"),
    ("MODEL/FIELD_TEX/F093_209_0.GFS", "8a0f60cb861cf9a22bc1412e64357b53b1ce5d5a"),
    ("MODEL/FIELD_TEX/F093_210_0.GFS", "8691b0d9a1ee0d990a281f35d711d6b18e5837de"),
    ("MODEL/FIELD_TEX/F093_220_0.GFS", "6329380863f1258ec623963670afa758da4e7ce2"),
    ("MODEL/FIELD_TEX/F093_221_0.GFS", "f56176592812d8a1dc1a8e85389bf4a2637941fe"),
    ("MODEL/FIELD_TEX/F093_230_0.GFS", "0070f9f64fe39ce747dc618636fdb991f90572fe"),
    ("MODEL/FIELD_TEX/F093_241_0.GFS", "577e2bd5c8b2d7a02f10028d106e0482a7b39313"),
    ("MODEL/FIELD_TEX/F094_206_0.GFS", "527ab182468d22e540cce092e6e2eae1894568d9"),
    ("MODEL/FIELD_TEX/F094_209_0.GFS", "3137db1cb9ea2321c603311894abbbdb04ef0cf4"),
    ("MODEL/FIELD_TEX/F094_210_0.GFS", "33da5adca4ae0435805c85864e2f6af86f69b2ed"),
    ("MODEL/FIELD_TEX/F094_220_0.GFS", "20e0cbb4aa3c0462e34d96b6337ba3b84a62d402"),
    ("MODEL/FIELD_TEX/F094_221_0.GFS", "108550eb9f2e873e7d3455bf491c54dce0a358da"),
    ("MODEL/FIELD_TEX/F094_230_0.GFS", "dc685a08aa029b5751fd4427b30a4c1994ed902f"),
    ("MODEL/FIELD_TEX/F094_241_0.GFS", "e4ce969e2b999413676cc09c67d568dcf2791369"),
    ("MODEL/FIELD_TEX/OBJECT/M091_002.GMD", "5a00a3a8aa7fdd4f18145be076aa5d7926b96263"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX090_200_00_00.BIN", "c55059fa2414d48f011ecb9fe51d35f0a083593b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_206_00_00.BIN", "f18f40988b4488aa47acefb7d06a13334b2f1ba6"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_209_00_00.BIN", "4772f334be23f2a73bdcee1afc4680bb3b4ed918"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_210_00_00.BIN", "ead1281708d113f7e5a8311345f37715dfbbb290"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_220_00_00.BIN", "eaab51a990a41600336263e1e01386ebd306df1b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_221_00_00.BIN", "eaab51a990a41600336263e1e01386ebd306df1b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_230_00_00.BIN", "eaab51a990a41600336263e1e01386ebd306df1b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX091_241_00_00.BIN", "bdf1de30927bbea88ac72fa41d1659efab51d4f7"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_206_00_00.BIN", "338c2aadb8cb1097aee66695c78031865104db1b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_209_00_00.BIN", "62b0adb76ca3cc1665857c2be7b4996f27a866ee"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_210_00_00.BIN", "42f611dd816f6b5b078b8778a2ea87f86bdfee6b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_220_00_00.BIN", "42f611dd816f6b5b078b8778a2ea87f86bdfee6b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_221_00_00.BIN", "42f611dd816f6b5b078b8778a2ea87f86bdfee6b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_230_00_00.BIN", "3632533dc809422ee028ecb2d594fedb9f766c6c"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX093_241_00_00.BIN", "99f48dfbbe6f77f9762d72d6193370ff3e6fec0b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_206_00_00.BIN", "84552d6aa38e98d95ff326f5b59dc2892340976b"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_209_00_00.BIN", "bdce1e4f74d39ca93450816b033505a1b0db1bd9"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_210_00_00.BIN", "d9b8659d5db8ed71babf1128b33cd3fbd0c95306"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_220_00_00.BIN", "592d6b913c3bc71c879f7d58e9ae7be55cbb00c6"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_221_00_00.BIN", "592d6b913c3bc71c879f7d58e9ae7be55cbb00c6"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_230_00_00.BIN", "5f18c187f6f8ca2a61c5fab90efcb59cb14f2e65"),
    ("MODEL/FIELD_TEX/TEXTURES/TEX094_241_00_00.BIN", "e7304cd7abab552b8f67988c1e035a2b53d10538"),
]


def cpk_ordner(spielordner=None):
    """Spielordner (oder dessen CPK-Unterordner) -> Ordner mit BASE.CPK; ohne Angabe aus der Umgebung P5R_DIR"""
    d = spielordner or os.environ.get("P5R_DIR")
    if not d:
        raise SystemExit("Persona-5-Royal-Ordner fehlt: Spielordner angeben oder P5R_DIR setzen")
    for k in (os.path.join(d, "CPK"), d):
        if os.path.isfile(os.path.join(k, "BASE.CPK")):
            return k
    raise SystemExit("Keine BASE.CPK in %s gefunden (erwartet: Spielordner P5R mit CPK/BASE.CPK)" % d)


def p5r_decrypt(d):
    d = bytearray(d)
    if len(d) >= 0x820:
        for i in range(0x20, 0x420):
            d[i] ^= d[i + 0x400]
    return bytes(d)


class P5RCPK(cpk.CPK):
    """Nur Dateien mit TOC-UserString 'CRI_CFATTR:ENCRYPT' sind verschlüsselt (gesichert:
    GFS/GMD ja, Texturpakete TEX*.BIN und FBN nein)."""

    def __init__(self, path):
        super().__init__(path)
        self.f.seek(self.toc_off)
        tsize = struct.unpack_from("<Q", self.f.read(0x10), 8)[0]
        enc = set()
        for r in cpk.read_utf(self.f.read(tsize)):
            if "ENCRYPT" in (r.get("UserString") or ""):
                enc.add((r.get("DirName") or "") + "/" + r["FileName"] if r.get("DirName") else r["FileName"])
        for e in self.files:
            e["encrypt"] = e["name"] in enc

    def read(self, e):
        self.f.seek(e["offset"])
        d = self.f.read(e["size"])
        if e.get("encrypt"):
            d = p5r_decrypt(d)
        if d[:8] == b"CRILAYLA":
            d = cpk.crilayla(d)
        return d


def open_base(name="BASE.CPK", spielordner=None):
    return P5RCPK(os.path.join(cpk_ordner(spielordner), name))


def einlesen(spielordner, ziel=ROH):
    """Die Mementos-Dateien aus BASE.CPK nach ziel entpacken und per SHA-1 prüfen. Abbruch (Code 2), wenn eine
    Datei fehlt oder anders ist; schon vorhandene gleiche Dateien bleiben stehen."""
    import hashlib
    from fortschritt import Zaehler
    c = open_base(spielordner=spielordner)
    nach_name = {e["name"]: e for e in c.files}
    fehler = []
    z = Zaehler("Persona 5 Royal", len(MEMENTOS_DATEIEN), "Dateien")
    for name, sha in MEMENTOS_DATEIEN:
        p = os.path.join(ziel, *name.split("/"))
        if os.path.isfile(p) and hashlib.sha1(open(p, "rb").read()).hexdigest() == sha:
            z.weiter()
            continue
        e = nach_name.get(name)
        if e is None:
            fehler.append("%s fehlt in BASE.CPK" % name)
            z.weiter()
            continue
        d = c.read(e)
        if hashlib.sha1(d).hexdigest() != sha:
            fehler.append("%s ist anders als in der unterstützten Fassung" % name)
            z.weiter()
            continue
        os.makedirs(os.path.dirname(p), exist_ok=True)
        tmp = p + ".neu"
        open(tmp, "wb").write(d)
        os.replace(tmp, p)
        z.weiter()
    z.fertig()
    if fehler:
        for f in fehler:
            print("FEHLER: " + f, flush=True)
        print("Diese Persona-5-Royal-Fassung passt nicht zu Mementos (%d von %d Dateien). Unterstützt: Steam, "
              "buildid 15515071." % (len(fehler), len(MEMENTOS_DATEIEN)), flush=True)
        raise SystemExit(2)
    print("Persona 5 Royal: %d Dateien für Mementos in %s, alle geprüft" % (len(MEMENTOS_DATEIEN), ziel), flush=True)


# ---------------------------------------------------------------- GFD ----------------------
class R:
    def __init__(self, b, o=0):
        self.b, self.o = b, o

    def u8(self):
        self.o += 1
        return self.b[self.o - 1]

    def u16(self):
        self.o += 2
        return struct.unpack_from(">H", self.b, self.o - 2)[0]

    def u32(self):
        self.o += 4
        return struct.unpack_from(">I", self.b, self.o - 4)[0]

    def i32(self):
        self.o += 4
        return struct.unpack_from(">i", self.b, self.o - 4)[0]

    def f32(self, n=1):
        v = struct.unpack_from(">%df" % n, self.b, self.o)
        self.o += 4 * n
        return v if n > 1 else v[0]

    def s(self):
        n = self.u16()
        self.o += n
        return self.b[self.o - n:self.o].decode("latin-1")


def chunks(b, o, end):
    while o + 16 <= end:
        ver, cid, size, _ = struct.unpack_from(">IIII", b, o)
        if size < 16:
            break
        yield ver, cid, o + 16, o + size
        o += size


def rstr(r, ver=0x01105100):
    s = r.s()
    if ver > 0x01080000:
        r.u32()                       # Namens-Hash
    return s


def read_props(r):
    n = r.u32()
    props = {}
    for _ in range(n):
        typ = r.u32()
        name = rstr(r)
        size = r.u32()
        props[name] = (typ, r.b[r.o:r.o + size])
        r.o += size
    return props


VA_ORDER = [(0x2, 12, "pos"), (0x10, 12, "nrm"), (0x10000000, 12, "tan"), (0x20000000, 12, "bin"),
            (0x40, 4, "col0"), (0x100, 8, "uv0"), (0x200, 8, "uv1"), (0x400, 8, "uv2"), (0x800, 8, "uv3"),
            (0x1000, 4, "col1")]


class Unsupported(Exception):
    pass


def read_mesh(r):
    """Geometrie-Anhang. Gewichtete Netze (Flag 1, Figuren): Länge der Gewichtsdaten je Punkt wird unter
    mehreren Kandidaten so gewählt, dass danach Dreiecke und Materialname stimmig lesbar sind (12.12., P5R
    SYM900: gesichert nur über diese Prüfung)."""
    start = r.o
    flags = r.u32()
    va = r.u32()
    wcount = 4 if flags & 0x1 else 0   # SYM900: kein Zählfeld vor den Dreiecken (gesichert über Bytebild)
    kand = [0] if not flags & 0x1 else [20, 16, 24, 32, 8, 12, 36, 40]
    fehler = None
    for extra in kand:
        r.o = start + 8
        try:
            m = _mesh_rest(r, flags, va, extra)
            m["wcount"] = wcount
            m["gewicht_bytes"] = extra
            return m
        except (struct.error, Unsupported, UnicodeDecodeError, ValueError) as ex:
            fehler = ex
    raise Unsupported("Netz nicht lesbar (%s)" % fehler)


def _mesh_rest(r, flags, va, extra):
    m = {"flags": flags, "va": va}
    ntri = idxfmt = 0
    if flags & 0x4:
        ntri = r.u32()
        idxfmt = r.u16()
    nv = r.u32()
    if not 0 < nv < 500000 or ntri > 2000000:
        raise ValueError("Größen")
    m["unk"] = r.u32()
    known = sum(b for b, _, _ in VA_ORDER)
    if va & ~known & ~0x1:
        raise Unsupported("Vertex-Attribute %08x" % va)
    pos, uv, col, gew = [], [], [], []
    b = r.b
    for _ in range(nv):
        for bit, sz, nm in VA_ORDER:
            if not va & bit:
                continue
            if nm == "pos":
                pos.append(struct.unpack_from(">3f", b, r.o))
            elif nm == "uv0":
                uv.append(struct.unpack_from(">2f", b, r.o))
            elif nm == "col0":
                col.append(b[r.o:r.o + 4])
            r.o += sz
        if extra == 20:               # 4 Gewichte (f32) + 4 Knochen-Indizes (u8), Prüfung: Summe der Gewichte ~1
            # Indizes in umgekehrter Reihenfolge zu den Gewichten (gemessen SYM900: Abstand Punkt -> Gelenk des
            # Hauptknochens im Median 22 cm statt 96 cm)
            gew.append((struct.unpack_from(">4f", b, r.o), tuple(b[r.o + 16:r.o + 20])[::-1]))
        r.o += extra
    if flags & 0x40:                  # Morph-Ziele
        r.u32()
        for _ in range(r.u32()):
            r.u32()
            r.o += 12 * r.u32()
    tris = []
    if flags & 0x4:
        fmt, sz = (">%dH" % (ntri * 3), 2) if idxfmt == 1 else (">%dI" % (ntri * 3), 4)
        ix = struct.unpack_from(fmt, b, r.o)
        r.o += ntri * 3 * sz
        if ix and max(ix) >= nv:
            raise ValueError("Index")
        tris = [ix[i:i + 3] for i in range(0, len(ix), 3)]
    if flags & 0x2:
        m["material"] = rstr(r)
        if not m["material"] or len(m["material"]) > 80 or not m["material"].isprintable():
            raise ValueError("Material")
    if flags & 0x8:
        r.o += 24
    if flags & 0x10:
        r.o += 16
    if flags & 0x1000:
        r.o += 4                      # vermutet
    if any(not (abs(c) < 1e6) for p in pos[:50] for c in p):
        raise ValueError("Punkte")
    m.update(pos=pos, uv=uv, col=col, tris=tris)
    if gew:
        m["gewichte"] = gew
    return m


def read_node(r, out, parent_mtx, depth=0, parent=-1):
    name = rstr(r)
    t = r.f32(3)
    q = r.f32(4)
    s = r.f32(3)
    mtx = mat_mul(parent_mtx, trs(t, q, s))
    node = {"name": name, "t": t, "q": q, "s": s, "mtx": mtx, "meshes": [], "depth": depth, "parent": parent}
    for _ in range(r.u32()):
        typ = r.u32()
        if typ == 4:
            node["meshes"].append(read_mesh(r))
        elif typ == 5:                # Kamera: 4x4-Matrix + 5 Floats (gesichert)
            r.o += 64 + 20
        elif typ == 6:                # Licht: Flags, Typ, 3 Farben, dann typabhaengig (gemessen)
            lfl, lty = r.u32(), r.u32()
            r.o += 48
            if lty == 2:
                r.o += 20 if lfl & 2 else 24
            elif lty == 3:
                r.o += 40 if lfl & 2 else 44
            else:
                raise Unsupported("Lichttyp %d" % lty)
        else:
            raise Unsupported("Anhang-Typ %d an Knoten %s" % (typ, name))
    if r.u8():
        node["props"] = read_props(r)
    r.f32()                           # Deckkraft/Sichtbarkeit (1.0)
    out.append(node)
    me = len(out) - 1
    for _ in range(r.u32()):
        read_node(r, out, mtx, depth + 1, me)
    return node


def trs(t, q, s):
    x, y, z, w = q
    m = [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), t[0]],
         [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), t[1]],
         [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), t[2]],
         [0, 0, 0, 1]]
    for i in range(3):
        for j in range(3):
            m[i][j] *= s[j]
    return m


IDENT = [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def apply(m, p):
    return (m[0][0] * p[0] + m[0][1] * p[1] + m[0][2] * p[2] + m[0][3],
            m[1][0] * p[0] + m[1][1] * p[1] + m[1][2] * p[2] + m[1][3],
            m[2][0] * p[0] + m[2][1] * p[1] + m[2][2] * p[2] + m[2][3])


TEXMAP_BITS = [20, 21, 22, 23, 24, 25, 26, 27, 28]   # diffuse, normal, specular, reflection, highlight, glow, night, detail, shadow


def material_textures(b, a, end, names):
    """Materialname -> Liste (Map-Bit, Texturname). Sucht jeden Namen im Material-Block (heuristisch,
    Materialaufbau bis zur ersten Texturkarte: Name+Hash, Flags, 4 Farben, 2 Floats, 30 Byte)."""
    res = {}
    for nm in names:
        key = struct.pack(">H", len(nm)) + nm.encode("latin-1")
        o = b.find(key, a, end)
        while o >= 0:
            r = R(b, o)
            try:
                rstr(r)
                fl = r.u32()
                cols = r.f32(16)
                if all(-0.01 <= c <= 10000 for c in cols):
                    r.o += 8 + 30
                    maps = []
                    for bit in TEXMAP_BITS:
                        if fl & (1 << bit):
                            tn = rstr(r)
                            r.o += 8 + 64
                            maps.append((bit, tn))
                    res[nm] = maps
                    break
            except (struct.error, UnicodeDecodeError, IndexError):
                pass
            o = b.find(key, o + 1, end)
    return res


def read_textures(b, a, end):
    r = R(b, a)
    tex = {}
    for _ in range(r.u32()):
        name = r.s()
        r.u16()
        size = r.u32()
        tex[name] = b[r.o:r.o + size]
        r.o += size + 4
    return tex


def read_gfd(b):
    if b[:4] != b"GFS0":
        raise ValueError("kein GFD")
    res = {"tex": {}, "nodes": [], "matblock": None}
    for ver, cid, a, end in chunks(b, 0x10, len(b)):
        if cid == 0x100FC:
            res["tex"] = read_textures(b, a, end)
        elif cid == 0x100FB:
            res["matblock"] = (a, end)
        elif cid == 0x10003:
            r = R(b, a)
            fl = r.u32()
            if fl & 4:                    # Skelett: Anzahl, inverse Bindematrizen (4x4), Knochen->Knoten (u16)
                nb = r.u32()              # (Aufbau nach GFDLibrary, vermutet; Layout der Matrizen siehe pose)
                res["inv_bind"] = [struct.unpack_from(">16f", b, r.o + 64 * i) for i in range(nb)]
                r.o += 64 * nb
                res["knochen_knoten"] = list(struct.unpack_from(">%dH" % nb, b, r.o))
                r.o += 2 * nb
                res["knochen"] = nb
            if fl & 1:
                r.o += 24
            if fl & 2:
                r.o += 16
            read_node(r, res["nodes"], IDENT)
    names = {m["material"] for n in res["nodes"] for m in n["meshes"] if "material" in m}
    res["mat"] = material_textures(b, *res["matblock"], names) if res["matblock"] else {}
    return res


# ---------------------------------------------------------------- Texturpakete + Bibliothek ----
def read_texpack(b):
    """MODEL/FIELD_TEX/TEXTURES/TEX*.BIN = Atlus-BIN: je Eintrag 0x100 Kopf (Name 252 B, u32 LE Größe),
    Daten, auf 64 Byte ausgerichtet (gesichert, 2026-12-12). -> {name.lower(): DDS-Bytes}"""
    out, o = {}, 0
    while o + 0x100 <= len(b):
        name = b[o:o + 252].split(b"\0")[0].decode("latin-1")
        size = struct.unpack_from("<I", b, o + 252)[0]
        if not name or o + 0x100 + size > len(b):
            break
        out[name.lower()] = b[o + 0x100:o + 0x100 + size]
        o = (o + 0x100 + size + 63) // 64 * 64
    return out


def dds_image(dds, maxpx=256):
    import io
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(dds))
        im.load()
    except Exception:
        return None
    im = im.convert("RGBA")
    if max(im.size) > maxpx:
        f = maxpx / max(im.size)
        im = im.resize((max(1, round(im.width * f)), max(1, round(im.height * f))), Image.LANCZOS)
    return im


SKIP_NODES = ("effect_sph", "cam_hit", "senro_came", "camera", "omni", "fspot", "sky0")


def import_part(gfs_path, out_dir, texpacks=(), source=""):
    """Ein Mementos-Bauteil (GFS) -> Bibliotheksformat (export_level.write_level).
    Ebenen: 0 sichtbar, 1 Kollision (Knoten 'atari*', vermutet: atari = Kollisionshülle)."""
    import export_level
    g = read_gfd(open(gfs_path, "rb").read())
    tex = {}
    for tp in texpacks:
        tex.update(read_texpack(open(tp, "rb").read()))
    for n, d in g["tex"].items():            # eingebettete 8x8-Platzhalter nur als Notnagel
        tex.setdefault(n.lower(), d)
    tris, used = [], set()
    for n in g["nodes"]:
        low = n["name"].lower()
        if any(low.startswith(s) for s in SKIP_NODES):
            continue
        layer = 1 if low.startswith("atari") else 0
        for m in n["meshes"]:
            maps = g["mat"].get(m.get("material"), [])
            tn = next((t for bit, t in maps if bit == 20), "") if layer == 0 else "atari"
            key = os.path.splitext(tn)[0]
            if layer == 0:
                used.add(tn)
            P = [apply(n["mtx"], p) for p in m["pos"]]
            UV = m["uv"] or [(0.0, 0.0)] * len(P)
            C = [tuple(c) for c in m["col"]] if m["col"] else [(255, 255, 255, 255)] * len(P)
            for a, b_, c in m["tris"]:
                tris.append((key, layer, 0, tuple((P[i], UV[i], C[i]) for i in (a, b_, c))))
    images = []
    for tn in sorted(used):
        d = tex.get(tn.lower())
        if d and len(d) > 300:
            images.append((os.path.splitext(tn)[0], dds_image(d)))
    return export_level.write_level(tris, ["sichtbar", "kollision"], out_dir, images, source, units="p5r")


def main():
    cmd = sys.argv[1]
    if cmd == "einlesen":
        einlesen(sys.argv[2])
    elif cmd in ("list", "extract"):
        c = open_base()
        rx = re.compile(sys.argv[2])
        n = 0
        for e in c.files:
            if not rx.search(e["name"]):
                continue
            if cmd == "list":
                print("%10d %10d %s" % (e["size"], e["usize"], e["name"]))
            else:
                p = os.path.join(sys.argv[3], e["name"])
                os.makedirs(os.path.dirname(p), exist_ok=True)
                open(p, "wb").write(c.read(e))
            n += 1
        print(n, "Dateien")
    elif cmd == "import":                    # python tools/p5r.py import <F09x_nnn> ...
        import json
        lib = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "strecken", "_p5r")
        raw = os.path.join(ROH, "MODEL", "FIELD_TEX")
        ixp = os.path.join(lib, "index.json")
        os.makedirs(lib, exist_ok=True)
        ix = json.load(open(ixp)) if os.path.exists(ixp) else {}
        for part in sys.argv[2:]:
            tp = os.path.join(raw, "TEXTURES", "TEX%s_00_00.BIN" % part[1:])
            sid = "mementos_" + part.lower()
            meta = import_part(os.path.join(raw, part + "_0.GFS"), os.path.join(lib, sid),
                               [tp] if os.path.exists(tp) else [], "p5r:" + part)
            ix[sid] = {"id": sid, "triangles": meta["triangles"], "materials": len(meta["materials"]),
                       "gruppe": "Mementos " + part[:4]}
            print(sid, meta["triangles"], "Dreiecke,", len(meta["materials"]), "Materialien")
        json.dump(ix, open(ixp, "w"), indent=1)
    elif cmd == "info":
        g = read_gfd(open(sys.argv[2], "rb").read())
        print(len(g["tex"]), "Texturen,", len(g["nodes"]), "Knoten")
        for n in g["nodes"]:
            for m in n["meshes"]:
                print("  " * n["depth"] + n["name"], len(m["pos"]), "Punkte", len(m["tris"]), "Dreiecke",
                      m.get("material"), g["mat"].get(m.get("material")))


if __name__ == "__main__":
    main()
