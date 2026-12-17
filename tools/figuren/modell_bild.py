"""Analyse-Karte 16.12.: kleiner Software-Renderer (numpy) für J3D-Dreiecke -> RGBA-Bild mit Umriss (Board-/Symbolbilder)."""
import math
import numpy as np
from PIL import Image, ImageFilter


def rendern(tris, tex, ZS=1, groesse=128, gier=35, neig=25, rand=10, licht=(0.4, 0.8, 0.5), vflip=False, uflip=False):
    P = np.array([[v[0] for v in t[1]] for t in tris], float)          # n,3,3
    UV = np.array([[v[1] for v in t[1]] for t in tris], float)
    g, n_ = math.radians(gier), math.radians(neig)
    Ry = np.array([[math.cos(g), 0, math.sin(g)], [0, 1, 0], [-math.sin(g), 0, math.cos(g)]])
    Rx = np.array([[1, 0, 0], [0, math.cos(n_), -math.sin(n_)], [0, math.sin(n_), math.cos(n_)]])
    Q = P @ (Rx @ Ry).T
    lo, hi = Q.reshape(-1, 3).min(0), Q.reshape(-1, 3).max(0)
    s = (groesse - 2 * rand) / max(hi[0] - lo[0], hi[1] - lo[1])
    mx, my = (lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2
    X = (Q[..., 0] - mx) * s + groesse / 2
    Y = groesse / 2 - (Q[..., 1] - my) * s
    Z = Q[..., 2] * ZS
    S = 4; W = groesse * S
    X *= S; Y *= S
    farbe = np.zeros((W, W, 4)); zb = np.full((W, W), -1e9)
    L = np.array(licht) / np.linalg.norm(licht)
    texa = {k: np.asarray(v.convert("RGBA"), float) / 255 for k, v in tex.items()}
    for i, t in enumerate(tris):
        x, y, z = X[i], Y[i], Z[i]
        nrm = np.cross(Q[i, 1] - Q[i, 0], Q[i, 2] - Q[i, 0]); ln = np.linalg.norm(nrm)
        hell = 0.55 + 0.45 * abs(nrm @ L) / ln if ln else 1
        x0, x1 = int(max(0, x.min())), int(min(W - 1, x.max() + 1))
        y0, y1 = int(max(0, y.min())), int(min(W - 1, y.max() + 1))
        if x1 < x0 or y1 < y0: continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
        d = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
        if abs(d) < 1e-9: continue
        a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / d
        b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / d
        c = 1 - a - b
        m = (a >= 0) & (b >= 0) & (c >= 0)
        zz = a * z[0] + b * z[1] + c * z[2]
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        m &= zz > sub
        if not m.any(): continue
        T = texa.get(t[0])
        if T is not None:
            u = a * UV[i, 0, 0] + b * UV[i, 1, 0] + c * UV[i, 2, 0]; u = u % 2; u = np.where(u > 1, 2 - u, u)
            v = a * UV[i, 0, 1] + b * UV[i, 1, 1] + c * UV[i, 2, 1]; v = v % 2; v = np.where(v > 1, 2 - v, v)
            v = 1 - v if vflip else v; u = 1 - u if uflip else u
            px = T[(v * T.shape[0]).astype(int).clip(0, T.shape[0] - 1), (u * T.shape[1]).astype(int).clip(0, T.shape[1] - 1)]
        else:
            px = np.ones(m.shape + (4,))
        rgb = px[..., :3] * hell
        f = farbe[y0:y1 + 1, x0:x1 + 1]
        f[m, :3] = rgb[m]; f[m, 3] = 1
        sub[m] = zz[m]
    im = Image.fromarray((farbe * 255).astype(np.uint8), "RGBA").resize((groesse, groesse), Image.LANCZOS)
    # Umriss
    a = im.getchannel("A").point(lambda v: 255 if v > 60 else 0).filter(ImageFilter.MaxFilter(5))
    out = Image.new("RGBA", im.size, (20, 20, 20, 0)); out.putalpha(a)
    out.alpha_composite(im)
    return out
