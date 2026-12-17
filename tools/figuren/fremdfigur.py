"""Fremdfigur für alle Gear-Dateien einer Riders-Figur bauen (Analyse-Karte, 15.12.).

Für jede Vorlagedatei P<x><gg> / P<x><gg>M (Board, Bike, Skates, Mehrspieler):
  - Knotenbaum der Vorlage, Gelenke auf die Fremdfigur umgelegt (nur T, Ruhedrehungen bleiben)
  - Körper der Fremdfigur: Hautnetz (jede Ecke folgt ihrem Gelenk), Hände starr auf den 6 Handform-Knoten
  - Gear-Teile der Vorlage (alle Netzsätze, deren Textur keine Figurentextur ist) roh übernommen:
    Ecken um die Gelenkverschiebung mitbewegt (Skates an den Füßen), Material samt aller Texturplätze
  - Texturarchiv: Gear-Texturen der Vorlage (roh) + Texturen der Fremdfigur
Gruppe 9 (kleines Zusatzmodell) bleibt unverändert.
    py fremdfigur.py mario <vorlagen-ordner> <ziel-ordner> [S]
Nur eigene Kopien."""
import inspect, os, struct, sys
import numpy as np
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort  # noqa: E402,F401
import paths, gno, gno_read, rundenwechsel
import mario_probe as mp, riders_figur as rf

FIGUR_TEX = {"S": {"snc", "snc_b", "snc_Multi"}}


# ---------------------------------------------------------------- lesen
def netzsaetze(b):
    """alle Netzsätze: [{'typ','mtx','bits','mat_roh','texmaps':[idx..],'tris':[[(pos,nrm,uv,A,B,w)]*3]}]"""
    D, h = mp.ngob_daten(b)
    nMat, pMat, nVL, pVL, nPL, pPL = h[4:10]
    mats = []
    for m in range(nMat):
        bits, _ff, pd = struct.unpack_from(">HHI", D, pMat + 8 * m)
        n_tm = (1 if bits & 2 else 0) + (1 if bits & 4 else 0)
        roh = bytes(D[pd:pd + 0x5C + 0x14 * n_tm])
        tms = [struct.unpack_from(">I", roh, 0x5C + 0x14 * k + 4)[0] for k in range(n_tm)]
        mats.append((bits, roh, tms))
    vls = []
    for i in range(nVL):
        _t, p = struct.unpack_from(">II", D, pVL + 8 * i)
        sl = [struct.unpack_from(">HHI", D, p + 8 * k) for k in range(7)]
        v = {}
        if sl[0][2]:
            v["pos"] = np.frombuffer(D[sl[0][2]:sl[0][2] + 12 * sl[0][1]], ">f4").reshape(-1, 3)
        if sl[1][2]:
            if sl[1][0] == 1:                       # 16.12.: Typ 1 = float32 (Future-Boards EXG) -> wie s8 (x64)
                v["nrm"] = (np.frombuffer(D[sl[1][2]:sl[1][2] + 12 * sl[1][1]], ">f4").reshape(-1, 3) * 64).round().clip(-127, 127).astype(np.int8)
            else:
                v["nrm"] = np.frombuffer(D[sl[1][2]:sl[1][2] + 3 * sl[1][1]], np.int8).reshape(-1, 3)
        if sl[3][2]:
            # 16.12.: Typkennung: 1 = float32, 2 = s16/256 (Riders US), 3 = s16/1024 (Riders Future)
            if sl[3][0] == 1:
                v["uv"] = np.frombuffer(D[sl[3][2]:sl[3][2] + 8 * sl[3][1]], ">f4").reshape(-1, 2); v["uv_teiler"] = 1.0
            else:
                v["uv"] = np.frombuffer(D[sl[3][2]:sl[3][2] + 4 * sl[3][1]], ">i2").reshape(-1, 2)
                v["uv_teiler"] = 1024.0 if sl[3][0] == 3 else 256.0
        if sl[5][2]:
            if sl[5][0] == 8 and sl[6][2]:
                # 16.12.: Typ 8 = Gewichtsliste (u16 Matrix, u16 Gewicht), Liste 6 je Ecke (u16 Anzahl, u16 Start);
                # bis zu 3 Knochen (Super-Sonic-Stacheln) -> die zwei stärksten, Gewicht neu verteilt
                E = [struct.unpack_from(">HH", D, sl[5][2] + 4 * k) for k in range(sl[5][1])]
                v["w"] = []
                for k in range(sl[6][1]):
                    n, st = struct.unpack_from(">HH", D, sl[6][2] + 4 * k)
                    g = sorted(E[st:st + n], key=lambda e: -e[1])
                    if len(g) == 1 or g[1][1] == 0:
                        v["w"].append((g[0][0], 0, 16384))
                    else:
                        v["w"].append((g[0][0], g[1][0], int(round(16384 * g[0][1] / (g[0][1] + g[1][1])))))
            else:
                v["w"] = [struct.unpack_from(">BBH", D, sl[5][2] + 4 * k) for k in range(sl[5][1])]
        vls.append(v)
    out = []
    for i in range(h[14]):
        typ, nms, pms = struct.unpack_from(">3I", D, h[15] + 0x14 * i)
        for k in range(nms):
            nd, mx, ma, vl, pl = struct.unpack_from(">5i", D, pms + 0x24 * k + 0x10)
            _t, pp = struct.unpack_from(">II", D, pPL + 8 * pl)
            fl, dl, ds, _z = struct.unpack_from(">4I", D, pp)
            # DL-Kopf: VCD lo/hi -> Attribute und Indexgrößen
            assert D[dl] == 0x08 and D[dl + 6] == 0x08, "unbekannter DL-Kopf"
            lo = struct.unpack_from(">I", D, dl + 2)[0]
            hi = struct.unpack_from(">I", D, dl + 8)[0]
            attr = [(n, (lo >> s) & 3) for n, s in (("mtx", 0), ("pos", 9), ("nrm", 11), ("clr", 13), ("clr1", 15))] + \
                   [("uv", hi & 3), ("uv1", (hi >> 2) & 3), ("uv2", (hi >> 4) & 3)]   # 16.12.: 2./3. UV-Satz nur überlesen
            attr = [(n, a) for n, a in attr if (a if n != "mtx" else (lo & 1))]
            o = dl + 21
            V = vls[vl]
            tris = []
            while o < dl + ds and D[o] in (0x90, 0x91, 0x98, 0x99):
                op, n = D[o], struct.unpack_from(">H", D, o + 1)[0]
                o += 3
                ecken = []
                for _ in range(n):
                    e = {}
                    for nm, a in attr:
                        if nm == "mtx":
                            e[nm] = D[o]; o += 1
                        elif a == 3:
                            e[nm] = struct.unpack_from(">H", D, o)[0]; o += 2
                        elif a == 2:
                            e[nm] = D[o]; o += 1
                        else:
                            raise ValueError("direkte Attribute nicht unterstützt")
                    ecken.append(e)
                if op & 0xF8 == 0x90:
                    fo = [ecken[j:j + 3] for j in range(0, n - 2, 3)]
                else:
                    fo = [(ecken[j], ecken[j + 1], ecken[j + 2]) if j % 2 == 0 else (ecken[j + 1], ecken[j], ecken[j + 2])
                          for j in range(n - 2)]
                for tri in fo:
                    t3 = []
                    for e in tri:
                        pi = e["pos"]
                        pos = tuple(float(x) for x in V["pos"][pi])
                        nrm = tuple(int(x) for x in V["nrm"][e.get("nrm", pi)]) if "nrm" in V and "nrm" in e else (0, 64, 0)
                        uv = tuple(float(x) / V["uv_teiler"] for x in V["uv"][e["uv"]]) if "uv" in V and "uv" in e else (0.0, 0.0)
                        A, B, w = V["w"][pi] if "w" in V else (mx, 0, 16384)
                        t3.append((pos, nrm, uv, A, B, w))
                    tris.append(t3)
            bits, roh, tms = mats[ma]
            out.append({"typ": typ, "mtx": mx, "bits": bits, "mat_roh": roh, "texmaps": tms, "tris": tris,
                        "haut": "w" in V})
    return out


# ---------------------------------------------------------------- schreiben
def schreiber():
    """mario_probe-Schreiber + Gewichte (A, B, w) je Ecke, Material mit eigenen Bits/Texturplätzen, Matrix je Netz"""
    src = inspect.getsource(mp.figur_schreiber)
    ers = [("B.put('BBH', int(q[3]), 0, 16384)", "B.put('BBH', int(q[3]), int(q[4]), int(q[5]))"),
           ("-1 if m.get('skin') else tpl['mtx'][m['rnode']]", "-1 if m.get('skin') else m['mtx']"),
           ("    ]\n    for a, b in ers:",
            "        (\"        desc_at.append(o)\", \"        desc_at.append((o, m.get('matbits', 3)))\"),\n"
            "        (\"    for o in desc_at:\\n        e = B.put(\\\"HHI\\\", 0x0003, 0xFFFF, 0)\", "
            "\"    for o, mb in desc_at:\\n        e = B.put(\\\"HHI\\\", mb, 0xFFFF, 0)\"),\n    ]\n    for a, b in ers:")]
    for x, y in ers:
        assert x in src, x
        src = src.replace(x, y)
    ns = dict(vars(mp))
    exec(src.replace("def figur_schreiber", "def _fs2"), ns)
    return ns["_fs2"]()


def baue_datei(vorlage_pfad, ziel_pfad, figtex, fremd):
    groups, comp = paths.load_stage(vorlage_pfad)
    b = groups[0]["files"][0]
    D, h = mp.ngob_daten(b)
    kn, _ = rf.knoten(b)
    mtx_von = {k["nr"]: k["mtx"] for k in kn}
    knoten_von = {k["mtx"]: k["nr"] for k in kn if k["mtx"] >= 0}
    alt_t = {k["nr"]: np.array(k["welt"][1]) for k in kn}
    knoten_bytes = mp.knoten_umlegen(D, h, fremd["ziel_pos"])
    neu_kn, _ = rf.knoten(b[:0x20] + bytes(D[:h[12]]) + knoten_bytes + bytes(D[h[12] + len(knoten_bytes):]))
    delta = {k["nr"]: np.array(k["welt"][1]) - alt_t[k["nr"]] for k in neu_kn}
    tex_alt = [n for n, _ in mp.texturarchiv_lesen(groups[0]["files"][1])]
    tex_roh = dict(mp.texturarchiv_lesen(groups[0]["files"][1]))
    # Gear-Teile übernehmen
    neu_tex, neu_idx = [], {}
    def tex_nr(name):
        if name not in neu_idx:
            neu_idx[name] = len(neu_tex)
            neu_tex.append(name)
        return neu_idx[name]
    eigen = fremd.get("board") and os.path.basename(ziel_pfad)[2:4] == "00" and mtx_von.get(2, -1) >= 0
    meshes = []
    for s in netzsaetze(b):
        if eigen and not s["haut"] and s["mtx"] == mtx_von[2]:
            continue
        namen = [tex_alt[i] if i < len(tex_alt) else None for i in s["texmaps"]]
        if not namen or namen[0] is None or namen[0] in figtex:
            continue
        tms = bytearray(s["mat_roh"][0x5C:])
        for k, nm in enumerate(namen):
            struct.pack_into(">I", tms, 0x14 * k + 4, tex_nr(nm))
        tris = []
        for t3 in s["tris"]:
            neu3 = []
            for pos, nrm, uv, A, B, w in t3:
                if s["haut"]:
                    f = w / 16384.0
                    d = f * delta[knoten_von[A]] + (1 - f) * delta.get(knoten_von.get(B, -1), np.zeros(3))
                else:
                    d = delta[knoten_von[s["mtx"]]]
                p = tuple(float(x) for x in np.array(pos) + d)
                neu3.append(((p + (A, B, w)) if s["haut"] else p, nrm, uv))
            tris.append(tuple(neu3))
        meshes.append({"kind": "opaque", "mtype": s["typ"], "tex": tex_nr(namen[0]), "tris": tris, "mtx": s["mtx"],
                       "skin": s["haut"], "desc_raw": s["mat_roh"][:0x5C], "texmap_raw": bytes(tms), "matbits": s["bits"]})
    # eigenes Standardboard (nur Datei gg = 00): Board-Netze der Vorlage (Matrix des Knotens 2) ersetzen
    if eigen:
        for tn, tr in fremd["board"]["netze"].items():
            meshes.append({"kind": "opaque", "tex_name": tn, "tris": tr, "rnode": 2})
    # Fremdfigur-Körper
    koerper, fremd_tex = fremd["netze"](mtx_von)
    if eigen:
        fremd_tex = dict(fremd_tex, **fremd["board"]["tex"])
        koerper = [m for m in meshes if "tex_name" in m] + koerper
        meshes = [m for m in meshes if "tex_name" not in m]
    for m in koerper:
        m["tex"] = tex_nr(m["tex_name"])
        if not m.get("skin"):
            m["mtx"] = mtx_von[m["rnode"]]
    meshes += koerper
    D_t = {k: v for k, v in tex_roh.items()}
    tpl = {"opaque": (bytes(D[fremd["mat_pd"](D, h):fremd["mat_pd"](D, h) + 0x5C]),
                      bytes(D[fremd["mat_pd"](D, h) + 0x5C:fremd["mat_pd"](D, h) + 0x70])),
           "knoten": knoten_bytes, "mtx": mtx_von}
    n_mtx = h[13]
    modell = schreiber()(meshes, tpl, letters="figur")
    # Matrixzahl der Vorlage (Board 36 / Skates 34 / Mehrspieler 35) eintragen
    modell = bytearray(modell)
    o = struct.unpack_from(">I", modell, 0x28)[0]       # NGOB +8 = Objekt-Offset (relativ 0x20)
    struct.pack_into(">i", modell, 0x20 + o + 0x34, n_mtx)
    modell = rundenwechsel.mit_ngtl(bytes(modell), neu_tex)
    arch = gno.write_texture_archive([(n + ".gvr", D_t[n] if n in D_t else fremd_tex[n]) for n in neu_tex])
    groups[0]["files"][0] = modell
    groups[0]["files"][1] = arch
    paths.save_stage(ziel_pfad, groups, comp)
    return len(meshes), neu_tex


# ---------------------------------------------------------------- Mario
def mario():
    import gc_nintendo as gn, quellen_skelett as qs
    d = gn.entpacke(gn.rarc(qs.hole("Mario Kart Double Dash.iso", "MRAM.arc"))["driver/mario/driver.bmd"])
    gel, _ = qs.j3d_skelett(d)
    tris, texturen = mp.j3d_mit_gelenk()(d)
    W = {g["name"]: np.array(g["welt"], float) * mp.SKALA for g in gel}
    becken = W["skl_root"]
    sy, z = W["arm_l1"][1], becken[2]
    ziel = {4: becken, 5: becken, 6: becken + [0, 0.03, 0], 7: W["spin"], 8: [0, sy, z], 9: [0, sy + 0.04, z],
            30: [0.03, sy, z], 31: W["arm_l1"], 32: W["arm_l2"], 33: W["wrist_l1"],
            40: [-0.03, sy, z], 41: W["arm_r1"], 42: W["arm_r2"], 43: W["wrist_r1"],
            60: (becken + W["leg_l1"]) / 2, 61: W["leg_l1"], 62: W["leg_l2"], 63: W["ankle_l1"],
            65: (becken + W["leg_r1"]) / 2, 66: W["leg_r1"], 67: W["leg_r2"], 68: W["ankle_r1"]}
    for i in mp.HAENDE_L:
        ziel[i] = W["wrist_l1"]
    for i in mp.HAENDE_R:
        ziel[i] = W["wrist_r1"]
    alle = [tuple((tuple(float(x) * mp.SKALA for x in p), uv) for p, uv, c, _j in ecken) for _t, ecken in tris]
    nrm = mp.normalen([tuple(p for p, _uv in t) for t in alle])
    texnamen = sorted({t for t, _ in tris if t})
    kurz = {t: "mario_%s" % t.rsplit(".", 1)[0][:18] for t in texnamen}
    fremd_tex = {kurz[t]: mp.textur(texturen[t]) for t in texnamen}
    HAND = {"wrist_l1": 32, "hand_l_pos": 32, "wrist_r1": 42, "hand_r_pos": 42}

    def gname(j):
        return gel[j]["name"] if 0 <= j < len(gel) else "mario_all_root"

    def netze(mtx_von):
        starr, haut = {}, {}
        for (tname, ecken), tri in zip(tris, alle):
            namen = [gname(e[3]) for e in ecken]
            tn = kurz.get(tname, kurz[texnamen[0]])
            if all(n in HAND for n in namen):
                neu = tuple((p, nrm[tuple(round(x, 4) for x in p)], uv) for p, uv in tri)
                for rn in mp.NETZ[namen[0]]:
                    starr.setdefault((rn, tn), []).append(neu)
            else:
                neu = tuple((p + (mtx_von[HAND.get(n, mp.NETZ.get(n, [5])[0])], 0, 16384), nrm[tuple(round(x, 4) for x in p)], uv)
                            for (p, uv), n in zip(tri, namen))
                haut.setdefault(tn, []).append(neu)
        ms = [{"kind": "opaque", "tex_name": t, "tris": tr, "skin": True, "mtype": 0x201} for t, tr in sorted(haut.items())]
        ms += [{"kind": "opaque", "tex_name": t, "tris": tr, "rnode": rn} for (rn, t), tr in sorted(starr.items())]
        return ms, fremd_tex

    # Standardboard: grüner Koopa-Panzer (item/item_koura_green.bmd), Nutzerwunsch 15.12. (Panzer-Surfen wie SM64).
    # Ausrichtung nach den Flächen, nicht nach den Modellachsen (das DD-Modell liegt schräg):
    # Bauchseite (gelb, Ebene per Hauptachsen) nach unten, grüne Kuppel nach oben, Löcher (dunkel) nach vorn (+z).
    # Danach 0,8 breit, Kuppel-Oberkante bei y = 0 (Sohlen stehen auf der Kuppel).
    k_tris, k_tex = gn.j3d(gn.entpacke(gn.rarc(qs.hole("Mario Kart Double Dash.iso", "MRAM.arc"))["item/item_koura_green.bmd"]))
    _im = k_tex["shell_green_all2"].convert("RGB")
    def _spiegel(x):                                                   # DD-Wiederholung gespiegelt (Periode 2)
        x = x % 2.0
        return 2.0 - x if x > 1.0 else x
    def _farbe(uvm):
        return _im.getpixel((int(_spiegel(uvm[0]) * (_im.size[0] - 1)), int(_spiegel(uvm[1]) * (_im.size[1] - 1))))
    gruen, bauch, loch = [], [], []
    for _t, t3 in k_tris:
        uvm = np.mean([e[1] for e in t3], 0)
        c = _farbe(uvm)
        P3 = [np.array(e[0]) for e in t3]
        (loch if sum(c) < 150 else gruen if c[1] > c[0] + 20 else bauch).extend(P3)
    # Kuppelrichtung = Summe der Außennormalen der grünen Flächen (GX: Außen = -Kreuzprodukt) -> nach +y.
    oben = np.zeros(3)
    for _t, t3 in k_tris:
        uvm = np.mean([e[1] for e in t3], 0)
        c = _farbe(uvm)
        if c[1] > c[0] + 20 and sum(c) >= 150:
            P3 = [np.array(e[0]) for e in t3]
            oben -= np.cross(P3[1] - P3[0], P3[2] - P3[0])
    def dreh(a_, b_):                                                  # Drehmatrix, die a_ auf b_ bringt
        a_, b_ = a_ / np.linalg.norm(a_), b_ / np.linalg.norm(b_)
        v, c_ = np.cross(a_, b_), np.dot(a_, b_)
        K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
        return np.eye(3) + K + K @ K * (1 / (1 + c_))
    # Gerade legen: Kante der grünen Kuppel (Ecken, die grüne und nicht grüne Dreiecke teilen) ist ein flacher Ring.
    _g, _n = set(), set()
    for _t, t3 in k_tris:
        uvm = np.mean([e[1] for e in t3], 0)
        c = _farbe(uvm)
        (_g if (c[1] > c[0] + 20 and sum(c) >= 150) else _n).update(tuple(round(x, 3) for x in e[0]) for e in t3)
    ring = np.array(sorted(_g & _n), float)
    print("Panzer-Ring", len(ring), "Ecken")
    if len(ring) >= 6:
        rn = np.linalg.svd(ring - ring.mean(0), full_matrices=False)[2][2]
        _hin = np.mean(gruen, 0) - np.mean(np.array([e[0] for _t, t3 in k_tris for e in t3], float), 0)
        oben = rn if np.dot(rn, _hin) > 0 else -rn          # zur grünen Kuppel hin
    else:
        oben = -oben
    R1 = dreh(oben, np.array([0.0, 1.0, 0.0]))   # J3D-Dreiecke laufen andersherum als GX-Riders (Vorschau geprüft)
    # Nachkippen: Unterkante des weißen Randes (tiefste weiße Ecke je 30°-Sektor) waagerecht legen.
    _w = []
    for _t, t3 in k_tris:
        uvm = np.mean([e[1] for e in t3], 0)
        c = _farbe(uvm)
        if c[0] > 150 and c[2] > 100:
            _w.extend(R1 @ np.array(e[0], float) for e in t3)
    if len(_w) >= 12:
        _w = np.array(_w); _m = _w.mean(0)
        _sek = np.floor((np.degrees(np.arctan2(_w[:, 2] - _m[2], _w[:, 0] - _m[0])) + 180) / 30).astype(int)
        _u = np.array([_w[_sek == s][np.argmin(_w[_sek == s][:, 1])] for s in set(_sek.tolist())])
        if len(_u) >= 4:
            _A = np.c_[_u[:, 0], _u[:, 2], np.ones(len(_u))]
            ka, kb_, _c = np.linalg.lstsq(_A, _u[:, 1], rcond=None)[0]
            print("Panzer-Rand Neigung x %.1f° z %.1f° (%d Sektoren)" % (np.degrees(np.arctan(ka)), np.degrees(np.arctan(kb_)), len(_u)))
            R1 = dreh(np.array([-ka, 1.0, -kb_]), np.array([0.0, 1.0, 0.0])) @ R1
    k_alle = np.array([e[0] for _t, t3 in k_tris for e in t3], float)
    vorn = R1 @ (np.mean(loch, 0) - k_alle.mean(0))                    # Löcher -> nach vorn (+z)
    wy = np.arctan2(vorn[0], vorn[2])
    Ry_ = np.array([[np.cos(wy), 0, -np.sin(wy)], [0, 1, 0], [np.sin(wy), 0, np.cos(wy)]])
    R = Ry_ @ R1
    Q = np.array([R @ e[0] for _t, t3 in k_tris for e in t3])
    lo, hi = Q.min(0), Q.max(0)
    s = 0.7 / (hi[0] - lo[0])
    sk = np.array([s, 0.45 / (hi[1] - lo[1]), s])          # 0,7 breit, 0,45 hoch (sonst steckt er im Boden)
    mitte = np.array([(lo[0] + hi[0]) / 2, hi[1], (lo[2] + hi[2]) / 2])
    kb = [tuple((tuple(float(x) for x in (R @ np.array(e[0]) - mitte) * sk), e[1]) for e in t3) for _t, t3 in k_tris]
    # DD wiederholt diese Textur gespiegelt (TEX1 wrapS/T = 2), Riders nur einfach: Spiegelung in eine 2x2-Kachel
    # einbacken (Periode 2) und die UVs halbieren -> gleiches Bild bei einfacher Wiederholung.
    from PIL import Image as _I, ImageOps as _O
    for tn in list(k_tex):
        b0 = k_tex[tn].convert("RGBA")
        w0, h0 = b0.size
        k4 = _I.new("RGBA", (w0 * 2, h0 * 2))
        k4.paste(b0, (0, 0)); k4.paste(_O.mirror(b0), (w0, 0)); k4.paste(_O.flip(b0), (0, h0)); k4.paste(_O.flip(_O.mirror(b0)), (w0, h0))
        k_tex[tn] = k4
    kb = [tuple((p, (uv[0] / 2, uv[1] / 2)) for p, uv in t3) for t3 in kb]
    k_nrm = mp.normalen([tuple(p for p, _uv in t) for t in kb])
    board = {"netze": {}, "tex": {}, "bilder": {}}
    for (tn, _t3), t3 in zip(k_tris, kb):
        kn_ = "mario_k_%s" % tn.rsplit(".", 1)[0][:16]
        if kn_ not in board["tex"]:
            board["tex"][kn_] = mp.textur(k_tex[tn])
            board["bilder"][kn_] = k_tex[tn]
        board["netze"].setdefault(kn_, []).append(tuple((p, k_nrm[tuple(round(x, 4) for x in p)], uv) for p, uv in t3))

    def mat_pd(D, h):                       # Körpermaterial der Vorlage: erstes mit genau einer Textur, nicht Board
        for m in range(h[4] - 1, -1, -1):
            bits, _ff, pd = struct.unpack_from(">HHI", D, h[5] + 8 * m)
            if bits == 3:
                return pd
        raise ValueError("kein Körpermaterial")
    return {"ziel_pos": ziel, "netze": netze, "mat_pd": mat_pd, "board": board}


if __name__ == "__main__":
    name, quelle, ziel = sys.argv[1:4]
    buchst = sys.argv[4] if len(sys.argv) > 4 else "S"
    fremd = {"mario": mario}[name]()
    os.makedirs(ziel, exist_ok=True)
    dateien = sorted(f for f in os.listdir(quelle) if f.startswith("P" + buchst) and f[2:4].isdigit())
    for f in dateien:
        n, tex = baue_datei(os.path.join(quelle, f), os.path.join(ziel, f), FIGUR_TEX[buchst], fremd)
        print(f, n, "Netze", tex)
