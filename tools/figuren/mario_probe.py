"""Machbarkeitsprobe Stufe B (Analyse-Karte, 15.12.): Mario aus Mario Kart Double Dash als Riders-Figur.

Ablauf:
  1. DD driver/mario/driver.bmd lesen (starr gebunden: jede Ecke gehört zu genau einem Gelenk).
  2. Sonics Knotenbaum (71 Knoten, 36 Matrizen) übernehmen, aber die Gelenke dorthin legen, wo Marios
     Gelenke sind: nur die Verschiebung T der Knoten ändert sich, die Ruhedrehungen bleiben -> die
     Riders-Bewegungen (reine Drehungen) passen weiter, Knochenlängen kommen aus dem Modell.
     Inverse Bindmatrizen (+0x30) neu.
  3. Mario-Ecken bleiben, wo sie sind (Bindungsraum = Welt); jedes Teil bekommt die Matrix seines Knotens.
     Hände je einmal auf die 6 Handform-Knoten (das Spiel schaltet sie über Skalierung).
  4. Normalen (s8, 64 = 1) aus der Geometrie, Ecken-Format wie Sonic: Position f32, Normale s8, UV s16.
  5. Board: Sonics Board-Netz (Knoten 2, Matrix 0) samt Textur bd_snc übernommen.
    py mario_probe.py <ziel-archiv> <vorlage-PS00>
Nur eigene Kopien; schreibt nie in strecken/ oder den Bau."""
import inspect, os, struct, sys
import numpy as np
HIER = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HIER)
import figuren_ort as ORT  # noqa: E402
ROOT = ORT.ROOT
import gc_nintendo as gn, gno, gno_read, paths, gcenc, rundenwechsel, menu_variant
import riders_figur as rf, quellen_skelett as qs

SKALA = 0.0105                      # Mario 91 hoch -> etwa Sonic
HAENDE_L, HAENDE_R = range(34, 40), range(44, 50)
# DD-Gelenk -> Riders-Knoten, an den das Netz gebunden wird
NETZ = {"skl_root": [5], "mario_all_root": [5], "spin": [7], "face_1": [9],
        "arm_l1": [31], "arm_l2": [32], "wrist_l1": list(HAENDE_L), "hand_l_pos": list(HAENDE_L),
        "arm_r1": [41], "arm_r2": [42], "wrist_r1": list(HAENDE_R), "hand_r_pos": list(HAENDE_R),
        "leg_l1": [61], "leg_l2": [62], "ankle_l1": [63], "foot_l_pos": [63],
        "leg_r1": [66], "leg_r2": [67], "ankle_r1": [68], "foot_r_pos": [68]}


def j3d_mit_gelenk():
    """gc_nintendo.j3d, aber jede Ecke trägt zusätzlich ihr Gelenk (nur starre Bindung)"""
    src = inspect.getsource(gn.j3d)
    ers = [
        ("    drw_mat = [", "    drw_jnt = [(-1 if gewichtet[i] else drw[i]) for i in range(nd)]\n    drw_mat = ["),
        ("        mats_slots = [np.eye(4)] * 10\n", "        mats_slots = [np.eye(4)] * 10\n        jnt_slots = [-1] * 10\n"),
        ("                    mats_slots = mats_slots[:sl] + [drw_mat[di]] + mats_slots[sl + 1:]\n",
         "                    mats_slots = mats_slots[:sl] + [drw_mat[di]] + mats_slots[sl + 1:]\n                    jnt_slots[sl] = drw_jnt[di]\n"),
        ("                        m = mats_slots[v.get(0, 0) // 3] if 0 in v else mats_slots[0]\n",
         "                        m = mats_slots[v.get(0, 0) // 3] if 0 in v else mats_slots[0]\n                        jn = jnt_slots[v.get(0, 0) // 3] if 0 in v else jnt_slots[0]\n"),
        ("(float(uv[0]), float(uv[1])), c))", "(float(uv[0]), float(uv[1])), c, jn))"),
    ]
    for a, b in ers:
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(vars(gn))
    exec(src, ns)
    return ns["j3d"]


def figur_schreiber():
    """gno.write_model mit Figuren-Knotenbaum und Ecken-Format Position/Normale/UV wie Sonic"""
    src = inspect.getsource(gno.write_model)
    ers = [
        ("    if letters is None:\n        node = bytearray(tpl[\"node\"])",
         "    if letters == 'figur':\n        B.b += tpl['knoten']\n        n_node, n_mtx, depth = 71, 36, 12\n"
         "        node_of = [(70, -1 if m.get('skin') else tpl['mtx'][m['rnode']]) for m in meshes]\n    elif letters is None:\n        node = bytearray(tpl[\"node\"])"),
        ("            B.put(\"4B\", *c)", "            B.put(\"3b\", *c)"),
        # gewichtete Netze (Sonics Unternetz 0x201): Position trägt als 4. Wert ihre Matrix; Ecken-Platz 5 =
        # je Ecke u8 Matrix A, u8 Matrix B, u16 Gewicht A (16384 = 1.0)
        ("            B.put(\"3f\", *p)\n", "            B.put(\"3f\", *p[:3])\n"),
        ("            B.put(\"2h\", *t)\n", "            B.put(\"2h\", *t)\n        wo = 0\n        if m.get('skin'):\n            B.align(4)\n            wo = B.tell()\n            for q in pos:\n                B.put('BBH', int(q[3]), 0, 16384)\n"),
        ("        allp = [p for p in pos]", "        allp = [p[:3] for p in pos]"),
        ("        vls.append((po, len(pos), co, len(col), uo, len(uv)))", "        vls.append((po, len(pos), co, len(col), uo, len(uv), wo))"),
        ("        pls.append((dl, dsize))", "        pls.append((dl, dsize, 0x1085000A if m.get('skin') else PRIM_FLAGS))"),
        ("    for po, npos, co, ncol, uo, nuv in vls:", "    for po, npos, co, ncol, uo, nuv, wo in vls:"),
        ("((1, npos, po), (0, 0, 0), (1, ncol, co), (2, nuv, uo), (0, 0, 0), (0, 0, 0), (0, 0, 0))",
         "((1, npos, po), (3, ncol, co), (0, 0, 0), (2, nuv, uo), (0, 0, 0), (1, npos, wo) if wo else (0, 0, 0), (0, 0, 0))"),
        ("    for dl, ds in pls:\n        o = B.put(\"4I\", PRIM_FLAGS, 0, ds, 0)", "    for dl, ds, pf in pls:\n        o = B.put(\"4I\", pf, 0, ds, 0)"),
        ("            B.put(\"4f5I\", *c, r,", "            B.put(\"4f2i3I\", *c, r,"),
        ("struct.pack_into(\">I\", desc, 0, struct.unpack_from(\">I\", desc, 0)[0] | 0x2)   # no backface culling", "pass"),
    ]
    for a, b in ers:
        assert a in src, a
        src = src.replace(a, b)
    ns = dict(vars(gno))
    ns["DL_HEAD"] = bytes.fromhex("085000001e00" "086000000003" "100000100800000014")   # POS+NRM idx16, TEX0 idx16
    ns["PRIM_FLAGS"] = 0x00C9002A
    exec(src, ns)
    return ns["write_model"]


def textur(img):
    from PIL import Image
    im = img.convert("RGBA")
    if np.asarray(im)[..., 3].min() < 250:
        w = h = 8
        while w * 2 <= min(im.size[0], 128): w *= 2
        while h * 2 <= min(im.size[1], 128): h *= 2
        im = im.resize((w, h), Image.LANCZOS)
        return gno.gvr(5, w, h, menu_variant.encode_rgb5a3(im), 1)
    w, h, mips, data = gcenc.encode_cmpr_mips(im, max_size=128)
    return gno.gvr(14, w, h, data, mips)


def texturarchiv_lesen(t):
    n = struct.unpack_from(">H", t, 0)[0]
    offs = list(struct.unpack_from(">%dI" % n, t, 4)) + [len(t)]
    p = 4 + 4 * n + (n if t[3] == 1 else 0)          # Flag-Bytes nur, wenn Kopfbyte 3 = 1
    namen = []
    for _ in range(n):
        e = t.index(b"\0", p)
        namen.append(t[p:e].decode())
        p = e + 1
    return [(namen[i], t[offs[i]:offs[i + 1]]) for i in range(n)]


def ngob_daten(b):
    ngob = [o for t, o, s in gno_read._chunks(b) if t == b"NGOB"][0]
    D = b[0x20:]
    objoff = struct.unpack_from(">I", b, ngob + 8)[0]
    return D, struct.unpack_from(">4f15i", D, objoff)


def board_dreiecke(b):
    """Sonics Board: Netzsatz an Knoten 2 / Matrix 0 -> [((pos, nrm, uv) x3)]"""
    D, h = ngob_daten(b)
    pSub = h[15]
    typ, nms, pms = struct.unpack_from(">3I", D, pSub)
    nd, mx, ma, vl, pl = struct.unpack_from(">5i", D, pms + 0x10)
    assert mx == 0, "erster Netzsatz ist nicht das Board"
    _t, pv = struct.unpack_from(">II", D, h[7] + 8 * vl)
    sl = [struct.unpack_from(">HHI", D, pv + 8 * k) for k in range(4)]
    pos = np.frombuffer(D[sl[0][2]:sl[0][2] + 12 * sl[0][1]], ">f4").reshape(-1, 3)
    nrm = np.frombuffer(D[sl[1][2]:sl[1][2] + 3 * sl[1][1]], np.int8).reshape(-1, 3)
    uv = np.frombuffer(D[sl[3][2]:sl[3][2] + 4 * sl[3][1]], ">i2").reshape(-1, 2)
    _t, pp = struct.unpack_from(">II", D, h[9] + 8 * pl)
    fl, dl, ds, _z = struct.unpack_from(">4I", D, pp)
    o, ende = dl + 21, dl + ds
    tris = []
    while o < ende and D[o] in (0x90, 0x91, 0x98, 0x99):
        op, n = D[o], struct.unpack_from(">H", D, o + 1)[0]
        v = [struct.unpack_from(">3H", D, o + 3 + 6 * i) for i in range(n)]
        o += 3 + 6 * n
        if op & 0xF8 == 0x90:
            fo = [(v[i], v[i + 1], v[i + 2]) for i in range(0, n - 2, 3)]
        else:
            fo = [(v[i], v[i + 1], v[i + 2]) if i % 2 == 0 else (v[i + 1], v[i], v[i + 2]) for i in range(n - 2)]
        for tri in fo:
            tris.append(tuple((tuple(float(x) for x in pos[a]), tuple(int(x) for x in nrm[c]),
                               (uv[t][0] / 256, uv[t][1] / 256)) for a, c, t in tri))
    return tris


def normalen(punkte_tris):
    """glatte Normalen je Position (Flächen gemittelt) -> {pos: s8-Tupel}"""
    summe = {}
    for tri in punkte_tris:
        p = [np.array(e) for e in tri]
        n = -np.cross(p[1] - p[0], p[2] - p[0])         # GX: Vorderseite im Uhrzeigersinn -> umdrehen
        for e in tri:
            k = tuple(round(x, 4) for x in e)
            summe[k] = summe.get(k, 0) + n
    out = {}
    for k, n in summe.items():
        L = np.linalg.norm(n)
        n = n / L if L > 1e-12 else np.array([0.0, 1.0, 0.0])
        out[k] = tuple(int(max(-127, min(127, round(x * 64)))) for x in n)
    return out


def knoten_umlegen(D, h, ziel):
    """Knotenbaum-Bytes mit neuen Gelenkorten. ziel: {knoten: welt-pos}. Ruhedrehungen bleiben."""
    pNode = h[12]
    roh = bytearray(D[pNode:pNode + 0x80 * 71])
    eltern = [struct.unpack_from(">h", roh, 0x80 * i + 6)[0] for i in range(71)]
    welt_A, welt_t = [], []
    for i in range(71):
        A, t = gno_read._inv34(struct.unpack_from(">12f", roh, 0x80 * i + 0x30))
        welt_A.append(np.array(A)); welt_t.append(np.array(t))
    neu_t = list(welt_t)
    for i in range(71):                       # Eltern stehen vor den Kindern
        p = eltern[i]
        if i in ziel:
            neu_t[i] = np.array(ziel[i], float)
        elif p >= 0:
            neu_t[i] = neu_t[p] + (welt_t[i] - welt_t[p])      # ohne Ziel: wandert mit dem Elternknoten
    for i in range(71):
        p = eltern[i]
        o = 0x80 * i
        if p >= 0:
            T = np.linalg.solve(welt_A[p], neu_t[i] - neu_t[p])  # in Elternlage, Skalierung 1
            struct.pack_into(">3f", roh, o + 0xC, *T)
        M = np.linalg.inv(np.vstack([np.hstack([welt_A[i], neu_t[i][:, None]]), [0, 0, 0, 1]]))
        struct.pack_into(">12f", roh, o + 0x30, *M[:3, :4].reshape(-1))
        c = np.array(struct.unpack_from(">3f", roh, o + 0x60))
        struct.pack_into(">3f", roh, o + 0x60, *(c + neu_t[i] - welt_t[i]))
    return bytes(roh)


def main(ziel, vorlage):
    d = gn.entpacke(gn.rarc(qs.hole("Mario Kart Double Dash.iso", "MRAM.arc"))["driver/mario/driver.bmd"])
    gel, _ = qs.j3d_skelett(d)
    tris, texturen = j3d_mit_gelenk()(d)
    W = {g["name"]: np.array(g["welt"], float) * SKALA for g in gel}
    groups, comp = paths.load_stage(vorlage)
    b = groups[0]["files"][0]
    D, h = ngob_daten(b)
    kn, _ = rf.knoten(b)
    mtx_von = {k["nr"]: k["mtx"] for k in kn}
    becken = W["skl_root"]
    sy, z = W["arm_l1"][1], becken[2]
    ziel_pos = {4: becken, 5: becken, 6: becken + [0, 0.03, 0], 7: W["spin"], 8: [0, sy, z], 9: [0, sy + 0.04, z],
                30: [0.03, sy, z], 31: W["arm_l1"], 32: W["arm_l2"], 33: W["wrist_l1"],
                40: [-0.03, sy, z], 41: W["arm_r1"], 42: W["arm_r2"], 43: W["wrist_r1"],
                60: (becken + W["leg_l1"]) / 2, 61: W["leg_l1"], 62: W["leg_l2"], 63: W["ankle_l1"],
                65: (becken + W["leg_r1"]) / 2, 66: W["leg_r1"], 67: W["leg_r2"], 68: W["ankle_r1"]}
    for i in HAENDE_L:
        ziel_pos[i] = W["wrist_l1"]
    for i in HAENDE_R:
        ziel_pos[i] = W["wrist_r1"]
    knoten_bytes = knoten_umlegen(D, h, ziel_pos)
    # Mario-Netze: Ecken bleiben in Welt (= Bindungsraum)
    alle = [tuple((tuple(float(x) * SKALA for x in p), uv) for p, uv, c, _j in ecken) for _t, ecken in tris]
    nrm = normalen([tuple(p for p, _uv in t) for t in alle])
    texnamen = sorted({t for t, _ in tris if t})
    tex_idx = {t: i + 1 for i, t in enumerate(texnamen)}           # 0 = Board-Textur
    # Hände (alle Ecken an Hand-Gelenken): starr, je Kopie auf die 6 Handform-Knoten.
    # Alles andere: ein gewichtetes Netz je Textur, jede Ecke folgt der Matrix ihres eigenen Gelenks
    # (Dreiecke über Gelenkgrenzen dehnen sich statt abzureißen).
    HAND = {"wrist_l1": 32, "hand_l_pos": 32, "wrist_r1": 42, "hand_r_pos": 42}
    def gname(j):
        return gel[j]["name"] if 0 <= j < len(gel) else "mario_all_root"
    starr, haut = {}, {}
    for (tname, ecken), tri in zip(tris, alle):
        namen = [gname(e[3]) for e in ecken]
        if all(n in HAND for n in namen):
            neu = tuple((p, nrm[tuple(round(x, 4) for x in p)], uv) for p, uv in tri)
            for rn in NETZ[namen[0]]:
                starr.setdefault((rn, tname), []).append(neu)
        else:
            neu = tuple((p + (mtx_von[HAND.get(n, NETZ.get(n, [5])[0])],), nrm[tuple(round(x, 4) for x in p)], uv)
                        for (p, uv), n in zip(tri, namen))
            haut.setdefault(tname, []).append(neu)
    meshes = [{"kind": "opaque", "tex": tex_idx.get(t, 1), "tris": tr, "rnode": 5, "skin": True, "mtype": 0x201}
              for t, tr in sorted(haut.items())]
    meshes += [{"kind": "opaque", "tex": tex_idx.get(t, 1), "tris": tr, "rnode": rn} for (rn, t), tr in sorted(starr.items())]
    meshes.insert(0, {"kind": "opaque", "tex": 0, "tris": board_dreiecke(b), "rnode": 2})
    print(len(tris), "Mario-Dreiecke,", len(meshes), "Teile (mit Board),", len(texnamen), "Mario-Texturen")
    pd = struct.unpack_from(">I", D, h[5] + 8 * 2 + 4)[0]          # Material 2 = Sonics Körper
    tpl = {"opaque": (bytes(D[pd:pd + 0x5C]), bytes(D[pd + 0x5C:pd + 0x70])), "knoten": knoten_bytes, "mtx": mtx_von}
    modell = figur_schreiber()(meshes, tpl, letters="figur")
    sonic_tex = dict(texturarchiv_lesen(groups[0]["files"][1]))
    namen = ["bd_snc"] + ["mario_%s" % t.rsplit(".", 1)[0][:18] for t in texnamen]
    modell = rundenwechsel.mit_ngtl(modell, namen)
    arch = gno.write_texture_archive([("bd_snc.gvr", sonic_tex["bd_snc"])] +
                                     [(n + ".gvr", textur(texturen[t])) for n, t in zip(namen[1:], texnamen)])
    groups[0]["files"][0] = modell
    groups[0]["files"][1] = arch
    paths.save_stage(ziel, groups, comp)
    print("geschrieben:", ziel, len(modell), "+", len(arch), "Bytes")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
