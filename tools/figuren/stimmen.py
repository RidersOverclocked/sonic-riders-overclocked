# -*- coding: utf-8 -*-
"""Eigene Stimmen für die Figurenplätze 17–31 (16.12.).

Wissen (gesichert, Analyse-Karte 16.12.):
- Jede Figur hat eine Tondatei 10<NAME>.DAT (gcax DTPK; J-Fassung 10J<NAME>.DAT). Kopf +0x10 = Kopfgröße,
  +0x18 = Datengröße, +0x278 = 0xA9GG (GG = Tongruppe, Sonic 0x02 … Ulala 0x20).
- SfLocdEventSe (0x808B830C) lädt je Fahrer die Zeile Figur aus gasSfFileData_EvChara(_E) (28 B: Name[16], Kopf, Größe, 0),
  aber nur für Figur < 17 (cmplwi r0,0x11 @0x808B8370). -> Haken: Plätze >= 17 laden, wenn ihre Zeile einen Namen hat.
- Töne im Rennen sind Gruppen-IDs: gas32TrickJampVoice = 0xA9GG0000, gas32DamageVoice = 0xA9GG0400,
  gas32AfterTrickSe = (0xA9GG0100, 0xA9GG0200). gas8PlayerVoiceNo (9 B) [6..8] = Sätze in VOICE_E.AFS, 0xFF = keiner.
- Riders Future (Mod, Abbild des Nutzers) hat Tondateien für Blaze (0x31), Metal (0x30), Silver (0x32), Vector (0x36),
  Cosmo (0x3E). Ihre Sätze in VOICE_E.AFS (Einträge 49–63) sind nicht sicher zugeordnet -> Sätze vorerst keine (0xFF).

Weitergabe: nur Rezept. Die Tondateien werden beim Bau aus dem Future-Abbild des Nutzers gelesen (wie die Modelle).
"""
import struct

STELLE = 0x808B8370               # cmplwi r0,0x11
W_STELLE = 0x28000011
WEITER, AUSLASSEN = 0x808B837C, 0x808B8440
FUTURE_ISO = "Overclocked auf Riders Future.iso"

# Platz-ID -> Stimmquelle: int = Originalfigur 0–16, str = Future-Datei (10<str>.DAT)
QUELLE = {"supersonic_neu": 11, "blaze": "BLAZE", "metal_sonic": "METAL", "neo_metal_sonic": "METAL",
          "silver": "SILVR", "vector": "VECTR", "cosmo": "COSMO"}
# Sätze in VOICE_E.AFS: Future hängt 15 Sätze an (49–63), je Figur 3 in Tongruppen-Reihenfolge.
# Zuordnung 16.12. (vermutet, Hörtest offen): Dreiergruppen per Klangvergleich bestätigt; 58–60 tiefste Stimme = Vector,
# 61–63 hoch = Cosmo; Metal/Blaze/Silver nach Gruppen-Reihenfolge 0x30/0x31/0x32.
SATZ = {"METAL": 49, "BLAZE": 52, "SILVR": 55, "VECTR": 58, "COSMO": 61}
AFS = "VOICE_E.AFS"
J_NAME = {"BLAZE": "10JBLAZE.dat", "SILVR": "10JSILVR.DAT", "VECTR": "10JVECTR.DAT", "COSMO": "10JCOSMO.DAT"}

TABELLEN = ("gasSfFileData_EvChara", "gasSfFileData_EvChara_E", "gas32DamageVoice", "gas32TrickJampVoice",
            "gas32AfterTrickSe", "gas8PlayerVoiceNo")


def kopf(dat):
    """DTPK-Bytes -> (kopf, groesse, gruppe)"""
    assert dat[:8] == b"gcaxDTPK", dat[:8]
    k, g = struct.unpack_from(">I", dat, 0x10)[0], struct.unpack_from(">I", dat, 0x18)[0]
    assert struct.unpack_from(">H", dat, 0x278)[0] >> 8 == 0xA9
    return k, g, dat[0x279]


def _zeile(name, k, g):
    n = name.encode()
    assert len(n) < 16
    return n + b"\0" * (16 - len(n)) + struct.pack(">III", k, g, 0)


def plan(eintraege, hole):
    """eintraege [{platz,id,…}], hole(iso, datei)->bytes. -> {platz: info}; info = {"figur": k} oder
    {"e": (name,k,g), "j": (name,k,g), "gruppe": GG, "dateien": {iso_name: bytes}}"""
    out = {}
    for e in eintraege:
        q = e.get("stimme_von", QUELLE.get(e["id"]))
        if isinstance(q, int) and 0 <= q <= 16:
            out[e["platz"]] = {"figur": q}
        elif isinstance(q, str):
            ne = "10%s.DAT" % q
            try:
                de = hole(FUTURE_ISO, ne)
            except Exception as x:
                print("[Stimmen] Platz %d: %s fehlt (%s) – Ersatzstimme" % (e["platz"], ne, x)); continue
            ke, ge, gr = kopf(de)
            dat = {ne: de}
            nj = J_NAME.get(q)
            try:
                dj = hole(FUTURE_ISO, nj) if nj else None
            except Exception:
                dj = None
            if dj:
                kj, gj, grj = kopf(dj); assert grj == gr; dat[nj.upper()] = dj; j = (nj.upper(), kj, gj)
            else:
                j = (ne, ke, ge)
            out[e["platz"]] = {"e": (ne, ke, ge), "j": j, "gruppe": gr, "dateien": dat, "satz": SATZ.get(q), "quelle": q}
    return out


def rezepte(info, tabelle):
    """info aus plan(); tabelle(name) -> Bytes der Originaltabelle. -> {(name, platz): zeile}"""
    r = {}
    for p, i in info.items():
        if "figur" in i:
            k = i["figur"]
            for nm in TABELLEN:
                t = tabelle(nm); el = len(t) // 17
                r[(nm, p)] = t[el * k: el * k + el]
            continue
        g = i["gruppe"] << 16 | 0xA9000000
        r[("gasSfFileData_EvChara_E", p)] = _zeile(*i["e"])
        r[("gasSfFileData_EvChara", p)] = _zeile(*i["j"])
        r[("gas32DamageVoice", p)] = struct.pack(">I", g | 0x400)
        r[("gas32TrickJampVoice", p)] = struct.pack(">I", g)
        r[("gas32AfterTrickSe", p)] = struct.pack(">II", g | 0x100, g | 0x200)
        a = i.get("satz_neu")                      # von afs_bauen gesetzt (Index im neuen Archiv)
        r[("gas8PlayerVoiceNo", p)] = b"\xff" * 6 + (bytes([a, a + 1, a + 2]) if a is not None else b"\xff" * 3)
    return r


def _afs_lesen(d):
    assert d[:4] == b"AFS\0"
    n = struct.unpack_from("<I", d, 4)[0]
    e = [struct.unpack_from("<II", d, 8 + 8 * i) for i in range(n)]
    do, ds = struct.unpack_from("<II", d, 8 + 8 * n)
    namen = [d[do + 48 * i: do + 48 * i + 48] for i in range(n)] if do else [b"\0" * 48] * n
    return [d[o:o + s] for o, s in e], namen


def afs_bauen(info, us_afs, hole):
    """US-VOICE_E.AFS + je Future-Figur 3 Sätze aus dem Future-Archiv -> neue Bytes oder None.
    Setzt info[p]["satz_neu"] (gleiche Quelle -> gleiche Sätze)."""
    brauch = sorted({i["quelle"] for i in info.values() if i.get("satz") is not None})
    if not brauch:
        return None
    try:
        fut, _ = _afs_lesen(hole(FUTURE_ISO, AFS))
    except Exception as x:
        print("[Stimmen] Future-%s fehlt (%s) – keine Sätze" % (AFS, x)); return None
    daten, namen = _afs_lesen(us_afs)
    vorlage = namen[0][32:]
    start = {}
    for q in brauch:
        a = SATZ[q]; start[q] = len(daten)
        for k in range(3):
            daten.append(fut[a + k])
            nm = ("%s_%02d_E.adx" % (q.lower(), 5 + k)).encode()
            namen.append(nm + b"\0" * (32 - len(nm)) + vorlage)
    for i in info.values():
        if i.get("quelle") in start:
            i["satz_neu"] = start[i["quelle"]]
    assert len(daten) + 3 < 255
    n = len(daten)
    al = lambda x: (x + 0x7FF) & ~0x7FF
    kopf = al(8 + 8 * n + 8)
    out = bytearray(kopf); struct.pack_into("<4sI", out, 0, b"AFS\0", n)
    for k, d in enumerate(daten):
        o = len(out); out += d + b"\0" * (al(len(d)) - len(d))
        struct.pack_into("<II", out, 8 + 8 * k, o, len(d))
    verz = b"".join(namen)
    struct.pack_into("<II", out, 8 + 8 * n, len(out), len(verz))
    out += verz + b"\0" * (al(len(verz)) - len(verz))
    return bytes(out)


def leer_rezepte(plaetze):
    """Plätze ohne eigene Stimme: Dateizeile leer -> Haken lädt nichts (wie bisher)"""
    z = b"\0" * 28
    return {(nm, p): z for p in plaetze for nm in ("gasSfFileData_EvChara", "gasSfFileData_EvChara_E")}


def _ins(*w): return b"".join(struct.pack(">I", x & 0xFFFFFFFF) for x in w)


def anhang(us, b1, rel_id, start):
    """Haken @0x808B8370: Figur<17 wie bisher; 17..31 nur laden, wenn Zeile (r31 + Figur*28) einen Namen hat."""
    ist = struct.unpack_from(">I", us.mem, STELLE - us.base)[0]
    assert ist == W_STELLE, ("Stimmen-Stelle geändert", hex(ist))
    c = _ins(0x28000011,            # 0  cmplwi r0,17
             0x41800020,            # 4  blt  +0x20 -> 36 (laden)
             0x28000020,            # 8  cmplwi r0,32
             0x40800020,            # 12 bge  +0x20 -> 44 (auslassen)
             0x1C60001C,            # 16 mulli r3,r0,28
             0x7C7F18AE,            # 20 lbzx r3,r31,r3
             0x2C030000,            # 24 cmpwi r3,0
             0x41820010,            # 28 beq  +0x10 -> 44
             0x60000000,            # 32 nop
             0x48000000,            # 36 b WEITER-4 (mulli r0,r0,0x1C steht an 0x808B8378)
             0x00000000,            # 40 (Füller)
             0x48000000)            # 44 b AUSLASSEN
    rl = [(start + 36, 10, rel_id, 1, (WEITER - 4) - b1), (start + 44, 10, rel_id, 1, AUSLASSEN - b1)]
    fl = [(1, STELLE - b1, 0x48000000)]
    um = [(1, STELLE - b1, start)]
    return c, rl, um, fl
