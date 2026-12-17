"""BYAML / BYML (Nintendo binary YAML, Wii U / 3DS / Switch: magic "BY" big endian, "YB" little endian,
versions 1-4). Generic reader -> Python dict/list. Mario Kart 8 course files (course_muunt.byaml) become
course data (driving line, lap path, item path, objects, start); every other BYAML is stored as JSON next
to the course data so a modder can look at it.

Nodes: 0xA0 string, 0xA1 path (v1 only), 0xC0 array (count, type bytes, values), 0xC1 dictionary (key
index u24, type u8, value), 0xC2 string table, 0xC3 path table, 0xD0 bool, 0xD1 int, 0xD2 float,
0xD3 uint, 0xD4 int64, 0xD5 uint64, 0xD6 double, 0xFF null."""
import os
import struct

NAME = "BYAML (Kursdaten/Tabellen)"
PRIO = 40


class _B:
    def __init__(self, d):
        self.d = d
        self.e = ">" if d[:2] == b"BY" else "<"
        self.ver = struct.unpack_from(self.e + "H", d, 2)[0]
        offs = struct.unpack_from(self.e + "4I", d, 4)
        self.keys = self._strtab(offs[0])
        self.strs = self._strtab(offs[1])
        root = offs[2]
        if self.ver == 1 and offs[2] and d[offs[2]] == 0xC3:   # MK8 style: path table before the root
            root = offs[3]
        self.root = root

    def u32(self, p):
        return struct.unpack_from(self.e + "I", self.d, p)[0]

    def u24(self, p):
        b = self.d[p:p + 3]
        return int.from_bytes(b, "big" if self.e == ">" else "little")

    def _strtab(self, o):
        if not o or o >= len(self.d) or self.d[o] != 0xC2:
            return []
        n = self.u24(o + 1)
        offs = [self.u32(o + 4 + 4 * i) for i in range(n + 1)]
        return [self.d[o + a:self.d.find(b"\0", o + a)].decode("utf-8", "replace") for a in offs[:n]]

    def wert(self, typ, v, tiefe=0):
        if tiefe > 64:
            return None
        if typ == 0xA0:
            return self.strs[v] if v < len(self.strs) else ""
        if typ in (0xC0, 0xC1):
            return self.knoten(v, tiefe + 1)
        if typ == 0xD0:
            return bool(v)
        if typ == 0xD1:
            return struct.unpack(self.e + "i", struct.pack(self.e + "I", v))[0]
        if typ == 0xD2:
            return round(struct.unpack(self.e + "f", struct.pack(self.e + "I", v))[0], 4)
        if typ in (0xD4, 0xD5, 0xD6):
            fmt = {0xD4: "q", 0xD5: "Q", 0xD6: "d"}[typ]
            return struct.unpack_from(self.e + fmt, self.d, v)[0]
        if typ == 0xFF:
            return None
        return v

    def knoten(self, o, tiefe=0):
        if not o or o >= len(self.d):
            return None
        t, n = self.d[o], self.u24(o + 1)
        if t == 0xC0:
            typen = self.d[o + 4:o + 4 + n]
            w = o + 4 + (n + 3) // 4 * 4
            return [self.wert(typen[i], self.u32(w + 4 * i), tiefe) for i in range(n)]
        if t == 0xC1:
            out = {}
            for i in range(n):
                p = o + 4 + 8 * i
                k = self.u24(p) if self.e == ">" else self.u24(p)
                out[self.keys[k] if k < len(self.keys) else str(k)] = self.wert(self.d[p + 3], self.u32(p + 4), tiefe)
            return out
        return None


def lesen_byaml(d):
    b = _B(d)
    return b.knoten(b.root)


def _xyz(v):
    if isinstance(v, dict):
        return [round(float(v.get(k, 0.0)), 3) for k in ("X", "Y", "Z")]
    return [0.0, 0.0, 0.0]


def _pfade(liste):
    """MK8 path list -> ([points], [groups with next links])"""
    pkt, gruppen = [], []
    for g in liste or []:
        if not isinstance(g, dict):
            continue
        pts = g.get("PathPt") or []
        start = len(pkt)
        for p in pts:
            pkt.append({"pos": _xyz(p.get("Translate")),
                        "breite": round(float((p.get("Scale") or {}).get("X", 1.0)), 3)})
        def ids(pt, key):
            return sorted({x["PathId"] for x in (pt or {}).get(key) or [] if isinstance(x, dict) and "PathId" in x})
        gruppen.append({"start": start, "anzahl": len(pts), "vor": ids(pts[0] if pts else None, "PrevPt"),
                        "nach": ids(pts[-1] if pts else None, "NextPt")})
    return pkt, gruppen


def mk8_kurs(r):
    out = {"format": "MK8 BYAML", "einheit": "Mario-Kart-8-Einheiten"}
    for key, ziel in (("EnemyPath", "fahrlinie"), ("ItemPath", "items"), ("LapPath", "checkpoints"),
                      ("GravityPath", "schwerkraft"), ("GlidePath", "gleiten")):
        if r.get(key):
            p, g = _pfade(r[key])
            out[ziel], out[ziel + "_wege"] = p, g
    if r.get("Obj"):
        out["objekte"] = [{"id": o.get("ObjId"), "pos": _xyz(o.get("Translate")), "rot": _xyz(o.get("Rotate")),
                           "skal": _xyz(o.get("Scale"))} for o in r["Obj"] if isinstance(o, dict)]
    if r.get("Area"):
        out["bereiche"] = [{"art": a.get("AreaType"), "form": a.get("AreaShape"), "pos": _xyz(a.get("Translate"))}
                           for a in r["Area"] if isinstance(a, dict)]
    lap = r.get("LapPath") or []
    if lap and isinstance(lap[0], dict) and lap[0].get("PathPt"):
        p0 = lap[0]["PathPt"][0]
        out["start"] = [{"pos": _xyz(p0.get("Translate")), "rot": _xyz(p0.get("Rotate")), "ersatz": True}]
    if "LapNumber" in r:
        out["runden"] = r["LapNumber"]
    return out


def erkenne(name, d):
    return len(d) > 0x10 and d[:2] in (b"BY", b"YB") and 1 <= struct.unpack_from(
        ">H" if d[:2] == b"BY" else "<H", d, 2)[0] <= 7


def lesen(name, d, ctx):
    r = lesen_byaml(d)
    if not isinstance(r, dict):
        return
    if any(k in r for k in ("EnemyPath", "LapPath", "Obj")) and ("EnemyPath" in r or "LapPath" in r):
        return ctx.kurs(name, mk8_kurs(r))
    if len(d) <= 512 * 1024:                       # other tables: keep small ones for modders to look at
        ctx.kurs(name, {"format": "BYAML", "daten": r})
