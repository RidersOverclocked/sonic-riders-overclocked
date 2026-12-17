"""Modellvorschau einer Fremdfigur (Analyse-Karte): kleiner Software-Renderer mit Tiefenpuffer und
Texturierung je Pixel (Wiederholung wie im Spiel), vier Ansichten nebeneinander.
    py vorschau.py mario <ausgabe.png>"""
import os, sys
import numpy as np
from PIL import Image
HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER); import figuren_ort  # noqa: E402,F401


def zeichne(tris, bilder, winkel, hoehe_grad=15, W=600, H=700, skala=300, mitte_y=0.35):
    """tris: [(texname, ((pos, uv) x3))] -> PIL-Bild"""
    farbe = np.zeros((H, W, 3), np.float32) + np.array([38, 52, 64], np.float32)
    tiefe = np.full((H, W), np.inf, np.float32)
    a, b = np.radians(winkel), np.radians(hoehe_grad)
    Ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    R = Rx @ Ry
    licht = np.array([0.4, 0.8, -0.5]); licht /= np.linalg.norm(licht)
    tex = {k: np.asarray(v.convert("RGB"), np.float32) for k, v in bilder.items()}
    for tn, t3 in tris:
        P = np.array([R @ np.array(e[0][:3]) for e in t3])
        n = np.cross(P[1] - P[0], P[2] - P[0])
        L = np.linalg.norm(n)
        if L < 1e-12:
            continue
        hell = 0.45 + 0.55 * abs(np.dot(-n / L, licht))
        sx = W / 2 + P[:, 0] * skala
        sy = H * 0.72 - P[:, 1] * skala
        z = P[:, 2]
        x0, x1 = int(max(0, np.floor(sx.min()))), int(min(W - 1, np.ceil(sx.max())))
        y0, y1 = int(max(0, np.floor(sy.min()))), int(min(H - 1, np.ceil(sy.max())))
        if x0 > x1 or y0 > y1:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (sy[1] - sy[2]) * (sx[0] - sx[2]) + (sx[2] - sx[1]) * (sy[0] - sy[2])
        if abs(d) < 1e-9:
            continue
        l0 = ((sy[1] - sy[2]) * (xs - sx[2]) + (sx[2] - sx[1]) * (ys - sy[2])) / d
        l1 = ((sy[2] - sy[0]) * (xs - sx[2]) + (sx[0] - sx[2]) * (ys - sy[2])) / d
        l2 = 1 - l0 - l1
        drin = (l0 >= -1e-4) & (l1 >= -1e-4) & (l2 >= -1e-4)
        if not drin.any():
            continue
        zz = l0 * z[0] + l1 * z[1] + l2 * z[2]
        yy, xx = np.nonzero(drin)
        yy_, xx_ = yy + y0, xx + x0
        zv = zz[yy, xx]
        vorn = zv < tiefe[yy_, xx_]
        if not vorn.any():
            continue
        yy, xx, yy_, xx_, zv = yy[vorn], xx[vorn], yy_[vorn], xx_[vorn], zv[vorn]
        uv = np.array([e[1] for e in t3])
        u = l0[yy, xx] * uv[0, 0] + l1[yy, xx] * uv[1, 0] + l2[yy, xx] * uv[2, 0]
        v = l0[yy, xx] * uv[0, 1] + l1[yy, xx] * uv[1, 1] + l2[yy, xx] * uv[2, 1]
        T = tex[tn]
        tu = (np.mod(u, 1.0) * T.shape[1]).astype(int) % T.shape[1]
        tv = (np.mod(v, 1.0) * T.shape[0]).astype(int) % T.shape[0]
        farbe[yy_, xx_] = T[tv, tu] * hell
        tiefe[yy_, xx_] = zv
    return Image.fromarray(np.clip(farbe, 0, 255).astype(np.uint8))


def mario_vorschau(ziel):
    import fremdfigur as ff, gc_nintendo as gn, quellen_skelett as qs
    a = gn.rarc(qs.hole("Mario Kart Double Dash.iso", "MRAM.arc"))
    _t, mtex = gn.j3d(gn.entpacke(a["driver/mario/driver.bmd"]))
    F = ff.mario()
    bilder = {"mario_" + k.rsplit(".", 1)[0][:18]: v for k, v in mtex.items()}
    bilder.update(F["board"]["bilder"])
    ms, _ = F["netze"]({i: 0 for i in range(71)})
    tris = [(m["tex_name"], tuple((e[0], e[2]) for e in t)) for m in ms for t in m["tris"]]
    tris += [(k, tuple((e[0], e[2]) for e in t)) for k, v in F["board"]["netze"].items() for t in v]
    ansichten = [zeichne(tris, bilder, w) for w in (200, 150, 90, 0)]
    out = Image.new("RGB", (600 * 4, 700))
    for i, im in enumerate(ansichten):
        out.paste(im, (600 * i, 0))
    out.save(ziel)


if __name__ == "__main__":
    {"mario": mario_vorschau}[sys.argv[1]](sys.argv[2])
