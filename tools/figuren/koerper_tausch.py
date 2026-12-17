"""Analyse-Karte 16.12.: Körper einer Riders-Figurendatei (z. B. Future P?18 = Super-Form, Future P?00 = neue Figur)
auf alle Gear-Dateien einer US-Vorlagefigur übertragen (Board/Bike/Skates der Vorlage bleiben).

Ablauf je Vorlagedatei P<v><gg>[M]:
  - Knotenbaum der Vorlage, Gelenkorte auf die Quelle umgelegt (Ruhedrehungen bleiben, inverse Bindung neu)
  - Gear-Teile der Vorlage (Netzsätze, deren Textur keine Körpertextur der Vorlage ist) mit der Gelenkverschiebung
  - Körper der Quelle: alle Netzsätze außer Board (Texturen bd_*, Netze am Board-Knoten 2); Hautgewichte und
    starre Matrizen über die Knotennummer auf die Matrizen der Vorlagedatei umgerechnet; Material der Quelle roh
Nur eigene Kopien, Ergebnis nur Rezept (keine Weitergabe von Modellen).
    py koerper_tausch.py <quelle-datei> <vorlagen-ordner> <vorlage-buchstabe> <ziel-ordner> <ziel-buchstabe>"""
import os, struct, sys
import numpy as np
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort  # noqa: E402,F401
import paths, gno, rundenwechsel
import mario_probe as mp, riders_figur as rf, fremdfigur as ff


def _knoten_info(b):
    kn, _ = rf.knoten(b)
    mtx_von = {k["nr"]: k["mtx"] for k in kn}
    knoten_von = {k["mtx"]: k["nr"] for k in kn if k["mtx"] >= 0}
    eltern = {k["nr"]: k["eltern"] for k in kn}
    welt = {k["nr"]: np.array(k["welt"][1]) for k in kn}
    return mtx_von, knoten_von, eltern, welt


def _ist_board(tex, s, knoten_von):
    return tex is None or tex.startswith("bd") or (not s["haut"] and knoten_von.get(s["mtx"]) == 2)


def quelle_lesen(pfad):
    g, _c = paths.load_stage(pfad)
    b = g[0]["files"][0]
    tex = mp.texturarchiv_lesen(g[0]["files"][1])
    namen = [n for n, _ in tex]
    mtx_von, knoten_von, eltern, welt = _knoten_info(b)
    saetze = []
    for s in ff.netzsaetze(b):
        tn = [namen[i] if i < len(namen) else None for i in s["texmaps"]]
        if not tn or _ist_board(tn[0], s, knoten_von):
            continue
        saetze.append(dict(s, texnamen=tn))
    D, h = mp.ngob_daten(b)
    return {"saetze": saetze, "tex": dict(tex), "knoten_von": knoten_von, "welt": welt, "eltern": eltern,
            "name": os.path.basename(pfad), "mtx_von": mtx_von, "knoten_roh": bytes(D[h[12]:h[12] + 0x80 * 71])}


def exg_board(datei, praefix="x"):
    """16.12.: Future-Boardmodell EXGxx (CSTM 0x20 + GNO mit NGTL + GCIX-Texturen) -> {'saetze', 'tex'} für baue(board=).
    Texturnamen bekommen ein Präfix, damit sie nicht mit gleichnamigen Vorlagetexturen (bd_ref) kollidieren."""
    import quellen_skelett as qs
    d = qs.hole("Overclocked auf Riders Future.iso", datei)
    i = d.find(b"GCIX")
    gnoteil = d[0x20:i]
    t0 = gnoteil.find(b"NGTL")
    hdr = struct.unpack_from(">I", gnoteil, t0 + 8)[0]
    n, ent = struct.unpack_from(">II", gnoteil, t0 + hdr)
    namen = []
    for k in range(n):
        pn = struct.unpack_from(">I", gnoteil, t0 + ent + 0x14 * k + 4)[0]
        e = gnoteil.index(b"\0", t0 + pn)
        nm = gnoteil[t0 + pn:e].decode("ascii", "replace").rsplit(".", 1)[0]
        namen.append("%s_%s" % (praefix, "".join(c if c.isalnum() else "_" for c in nm)[:24]))
    starts = [j for j in range(i, len(d)) if d[j:j + 4] == b"GCIX"]
    blobs = [d[a:(starts[k + 1] if k + 1 < len(starts) else len(d))] for k, a in enumerate(starts)]
    tex = dict(zip(namen, blobs))
    saetze = []
    for s in ff.netzsaetze(gnoteil):
        tn = [namen[j] if j < len(namen) else None for j in s["texmaps"]]
        if tn and tn[0]:
            saetze.append(dict(s, texnamen=tn))
    return {"saetze": saetze, "tex": tex, "datei": datei}


def koerpertexturen(b, namen):
    """Körpertexturen einer Vorlagedatei: Texturen der Hautnetze (+ starre Netze mit denselben Texturen)"""
    haut = set()
    for s in ff.netzsaetze(b):
        if s["haut"] and s["texmaps"] and s["texmaps"][0] < len(namen):
            haut.add(namen[s["texmaps"][0]])
    return haut


def baue(vorlage_pfad, ziel_pfad, Q, board=None):
    groups, comp = paths.load_stage(vorlage_pfad)
    b = groups[0]["files"][0]
    D, h = mp.ngob_daten(b)
    mtx_von, knoten_von, eltern, alt_t = _knoten_info(b)
    if Q.get("knoten_ganz") and Q["mtx_von"] == mtx_von:
        # 16.12.: gleiches Skelett (z. B. Super Sonic PP18 auf Sonic) -> ganzer Knotenblock der Quelle, sonst
        # stimmen die Ruhedrehungen der Stachelknochen nicht und die Stacheln zerfransen im Rennen
        knoten_bytes = Q["knoten_roh"]
    else:
        knoten_bytes = mp.knoten_umlegen(D, h, {i: p for i, p in Q["welt"].items()})
    neu_b = b[:0x20] + bytes(D[:h[12]]) + knoten_bytes + bytes(D[h[12] + len(knoten_bytes):])
    _m, _k, _e, neu_t = _knoten_info(neu_b)
    delta = {k: neu_t[k] - alt_t[k] for k in alt_t}
    tex_v = mp.texturarchiv_lesen(groups[0]["files"][1])
    namen_v = [n for n, _ in tex_v]
    roh = dict(tex_v)
    figtex = koerpertexturen(b, namen_v)
    neu_tex, neu_idx = [], {}

    def tex_nr(name):
        if name not in neu_idx:
            neu_idx[name] = len(neu_tex); neu_tex.append(name)
        return neu_idx[name]

    def ziel_mtx(kn):                      # Knoten ohne eigene Matrix in der Vorlage -> nächster Vorfahr mit Matrix
        while kn >= 0 and mtx_von.get(kn, -1) < 0:
            kn = eltern.get(kn, -1)
        return mtx_von.get(kn, 0) if kn >= 0 else 0

    def netz(s, namen, pos_fn, mtx_fn, quelle_tex):
        tms = bytearray(s["mat_roh"][0x5C:])
        for k, nm in enumerate(namen):
            if nm is None:
                continue
            if quelle_tex and nm not in roh_neu:
                roh_neu[nm] = quelle_tex[nm]
            struct.pack_into(">I", tms, 0x14 * k + 4, tex_nr(nm))
        tris = []
        for t3 in s["tris"]:
            neu3 = []
            for pos, nrm, uv, A, B, w in t3:
                p = pos_fn(pos, A, B, w, s)
                if s["haut"]:
                    neu3.append((p + (mtx_fn(A), mtx_fn(B) if w < 16384 else 0, w), nrm, uv))
                else:
                    neu3.append((p, nrm, uv))
            tris.append(tuple(neu3))
        return {"kind": "opaque", "mtype": s["typ"], "tex": tex_nr(namen[0]), "tris": tris,
                "mtx": s["mtx"] if not quelle_tex else (None if s["haut"] else ziel_mtx(Q["knoten_von"].get(s["mtx"], 0))),
                "skin": s["haut"], "desc_raw": s["mat_roh"][:0x5C], "texmap_raw": bytes(tms), "matbits": s["bits"]}

    roh_neu = {}
    meshes = []
    # Gear-Teile der Vorlage
    for s in ff.netzsaetze(b):
        namen = [namen_v[i] if i < len(namen_v) else None for i in s["texmaps"]]
        if not namen or namen[0] is None or namen[0] in figtex:
            continue
        if board and not s["haut"] and knoten_von.get(s["mtx"]) == 2:
            continue                                    # 16.12.: Vorlage-Board raus, Future-Board (EXG) rein
        def verschiebe(pos, A, B, w, s_):
            if s_["haut"]:
                f = w / 16384.0
                d = f * delta[knoten_von[A]] + (1 - f) * delta.get(knoten_von.get(B, -1), np.zeros(3))
            else:
                d = delta[knoten_von[s_["mtx"]]]
            return tuple(float(x) for x in np.array(pos) + d)
        meshes.append(netz(s, namen, verschiebe, lambda m: m, None))
    # Körper der Quelle
    for s in Q["saetze"]:
        meshes.append(netz(s, s["texnamen"], lambda pos, A, B, w, s_: tuple(float(x) for x in pos),
                           lambda m: ziel_mtx(Q["knoten_von"].get(m, 0)), Q["tex"]))
    if board:
        for s in board["saetze"]:
            m = netz(s, s["texnamen"], lambda pos, A, B, w, s_: tuple(float(x) for x in pos), lambda m_: m_, board["tex"])
            m["mtx"] = mtx_von.get(2, 0)
            meshes.append(m)
    for m in meshes:
        if m["mtx"] is None:
            m["mtx"] = -1
    pd = None
    for mi in range(h[4] - 1, -1, -1):
        bits, _ff, p_ = struct.unpack_from(">HHI", D, h[5] + 8 * mi)
        if bits == 3:
            pd = p_; break
    tpl = {"opaque": (bytes(D[pd:pd + 0x5C]), bytes(D[pd + 0x5C:pd + 0x70])), "knoten": knoten_bytes, "mtx": mtx_von}
    modell = bytearray(ff.schreiber()(meshes, tpl, letters="figur"))
    o = struct.unpack_from(">I", modell, 0x28)[0]
    struct.pack_into(">i", modell, 0x20 + o + 0x34, h[13])
    modell = rundenwechsel.mit_ngtl(bytes(modell), neu_tex)
    arch = gno.write_texture_archive([(n + ".gvr", roh[n] if n in roh and n not in roh_neu else roh_neu[n]) for n in neu_tex])
    groups[0]["files"][0] = modell
    groups[0]["files"][1] = arch
    paths.save_stage(ziel_pfad, groups, comp)
    return len(meshes), neu_tex


def alle(quelle_pfad, vorlagen, vb, ziel, zb, board=None, knoten_ganz=False):
    Q = quelle_lesen(quelle_pfad)
    Q["knoten_ganz"] = knoten_ganz
    os.makedirs(ziel, exist_ok=True)
    out = []
    for f in sorted(os.listdir(vorlagen)):
        if f.startswith("P" + vb) and f[2:4].isdigit() and len(f) in (4, 5):
            try:
                n, tex = baue(os.path.join(vorlagen, f), os.path.join(ziel, "P" + zb + f[2:]), Q,
                              board if f[2:4] == "00" else None)
            except AssertionError:
                # 16.12.: PA00 hat im Original ein anderes Netzformat -> nächste lesbare Datei derselben Figur als Vorlage
                ers = None
                for g2 in range(int(f[2:4]) + 1, 100):
                    k = os.path.join(vorlagen, "P" + vb + "%02d" % g2 + f[4:])
                    if os.path.exists(k):
                        try:
                            n, tex = baue(k, os.path.join(ziel, "P" + zb + f[2:]), Q,
                                          board if f[2:4] == "00" else None); ers = k; break
                        except AssertionError:
                            continue
                print("  Ersatzvorlage", f, "->", os.path.basename(ers) if ers else None, flush=True)
            out.append((f, n, tex))
    return out


if __name__ == "__main__":
    q, v, vb, z, zb = sys.argv[1:6]
    for f, n, tex in alle(q, v, vb, z, zb):
        print(f, n, tex)


def vorschau(pfad, ziel, winkel=(200, 150, 90, 0)):
    """gebaute Datei in vier Ansichten (vorschau.zeichne)"""
    import vorschau as vs, gctex
    from PIL import Image
    g, _c = paths.load_stage(pfad)
    tex = mp.texturarchiv_lesen(g[0]["files"][1])
    namen = [n for n, _ in tex]
    bilder = {}
    for n, roh_ in tex:
        j = roh_.find(b"GVRT")
        fmt, (w, hh) = roh_[j + 0xB], struct.unpack_from(">HH", roh_, j + 0xC)
        try:
            bilder[n] = gctex.decode(fmt, w, hh, roh_[j + 0x10:])
        except Exception:
            pass
    tris = []
    for s in ff.netzsaetze(g[0]["files"][0]):
        if not s["texmaps"] or s["texmaps"][0] >= len(namen):
            continue
        tn = namen[s["texmaps"][0]]
        tris += [(tn, tuple((e[0], e[2]) for e in t3)) for t3 in s["tris"]]
    out = Image.new("RGB", (600 * len(winkel), 700))
    for i, w in enumerate(winkel):
        out.paste(vs.zeichne(tris, bilder, w), (600 * i, 0))
    out.save(ziel)
