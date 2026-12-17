"""Menu preview images (strecken/<track>/menu_preview.png, 2.3 : 1) rendered from a baked track:
a small software rasteriser (z-buffer, textures with alpha cut-out, vertex colours, fog) - no
browser needed.

    python tools/menu_preview.py <track folder> [course fraction] [height] [look ahead]
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "strecken")
W, H = 920, 400                     # 2.3 : 1, downscaled later


def load(track):
    d = os.path.join(LIB, track)
    m = json.load(open(os.path.join(d, "level.json")))
    n = m["triangles"]
    raw = open(os.path.join(d, "level.bin"), "rb").read()
    P = np.frombuffer(raw, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(raw, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(raw, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    M = np.frombuffer(raw, np.uint16, n, n * 74)
    tex = []
    for mt in m["materials"]:
        f = mt.get("file")
        img = None
        if f:
            p = os.path.join(d, f)
            if os.path.exists(p):
                im_ = Image.open(p).convert("RGBA")
                # sky domes / panoramas keep their resolution (a 64 px dome image is a blur)
                img = np.array(im_ if "himmel" in (mt.get("texture") or "") else im_.resize((64, 64)))
        tex.append(img)
    # invisible collision layers (kol_* without an image) are not drawn in the game: leave them out
    unsichtbar = [i for i, mt in enumerate(m["materials"]) if tex[i] is None and (mt.get("texture") or "").startswith("kol_")]
    # grind rail bars (st01_rail00-02, add_rail_bars): at menu size a thin yellow line with a blue end cap that reads
    # like the editor's course line and marker (user 15.12., Windfall / Termina) -> left out of the picture
    unsichtbar += [i for i, mt in enumerate(m["materials"]) if (mt.get("texture") or "").startswith("st01_rail")]
    if unsichtbar:
        keep = ~np.isin(M, unsichtbar)
        P, C, UV, M = P[keep], C[keep], UV[keep], M[keep]
    return P, C, UV, M, tex


def render(track, frac=0.1, up=45.0, ahead=160.0, side=0.0, out=None, folgen=False, kamera=None):
    """kamera (15.12.): {"auge": [x, y, z], "ziel": [x, y, z], "sicht_grad": n} in level units (the editor view).
    Without it, route.json "vorschau_kamera" wins over the fixed course-relative values of the build scripts, so a
    chosen view holds in every build, rebuild and recipe import."""
    P, C, UV, M, tex = load(track)
    route = json.load(open(os.path.join(LIB, track, "route.json"), encoding="utf-8"))
    sc = route.get("scale", 7)
    kamera = kamera or route.get("vorschau_kamera")
    if kamera:
        eye, target = np.array(kamera["auge"], float), np.array(kamera["ziel"], float)
        return _zeichnen(P, C, UV, M, tex, route, sc, eye, target, float(kamera.get("sicht_grad", 70)), out, track)
    R = np.array([q["p"] for q in route["points"]], float)
    k = int(frac * len(R)) % len(R)
    a, b = R[k], R[(k + int(ahead * sc / 160) + 1) % len(R)]
    fwd = b - a
    fwd[1] = 0
    fwd /= np.linalg.norm(fwd) + 1e-9
    sidev = np.array([fwd[2], 0, -fwd[0]])
    eye = a - fwd * 60 * sc + np.array([0, up * sc, 0]) + sidev * side * sc
    target = a + fwd * ahead * sc
    if folgen:
        # steep downhill tracks (City Escape, Sand Hill): look along the slope at the course ahead, from
        # above the course behind (the level look stared at the sky / at walls)
        hinter = R[(k - max(1, int(60 * sc / max(np.linalg.norm(R[(k + 1) % len(R)] - R[k]), 1e-6)))) % len(R)]
        eye = np.array([eye[0], hinter[1] + up * sc, eye[2]])
        target = np.array([target[0], b[1], target[2]])
    return _zeichnen(P, C, UV, M, tex, route, sc, eye, target, 70.0, out, track)


def _zeichnen(P, C, UV, M, tex, route, sc, eye, target, sicht_grad, out, track):
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    fov = math.radians(sicht_grad)
    fl = (W / 2) / math.tan(fov / 2)
    V = P.reshape(-1, 3) - eye
    x, y, z = V @ r, V @ u, V @ f
    z = z.reshape(-1, 3)
    sx = (W / 2 + fl * x.reshape(-1, 3) / np.maximum(z, 1e-3))
    sy = (H / 2 - fl * y.reshape(-1, 3) / np.maximum(z, 1e-3))
    img = np.zeros((H, W, 3), np.float32)
    sky = np.array({"nacht": [18, 28, 62], "sturm": [52, 50, 72], "daten": [6, 40, 56]}.get(route.get("sky"), [150, 190, 235]), np.float32)
    img[:] = sky
    zb = np.full((H, W), np.inf, np.float32)
    keep = (z.min(1) > 2) & (z.max(1) < 9000 * sc / 7)
    keep &= (sx.max(1) >= 0) & (sx.min(1) < W) & (sy.max(1) >= 0) & (sy.min(1) < H)
    for t in np.nonzero(keep)[0]:
        x0, x1 = int(max(0, math.floor(sx[t].min()))), int(min(W - 1, math.ceil(sx[t].max())))
        y0, y1 = int(max(0, math.floor(sy[t].min()))), int(min(H - 1, math.ceil(sy[t].max())))
        if x1 < x0 or y1 < y0 or (x1 - x0) * (y1 - y0) > W * H:
            continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        (ax, bx, cx), (ay, by, cy) = sx[t], sy[t]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        l1 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den
        l2 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
        if not inside.any():
            continue
        iz = l1 / z[t, 0] + l2 / z[t, 1] + l3 / z[t, 2]
        depth = 1 / np.maximum(iz, 1e-9)
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        vis = inside & (depth < sub)
        if not vis.any():
            continue
        tx = tex[M[t]]
        w1, w2, w3 = l1 / z[t, 0] * depth, l2 / z[t, 1] * depth, l3 / z[t, 2] * depth
        col = (C[t, 0, :3] * w1[..., None] + C[t, 1, :3] * w2[..., None] + C[t, 2, :3] * w3[..., None]) / 255.0
        if tx is not None:
            uu = UV[t, 0, 0] * w1 + UV[t, 1, 0] * w2 + UV[t, 2, 0] * w3
            vv = UV[t, 0, 1] * w1 + UV[t, 1, 1] * w2 + UV[t, 2, 1] * w3
            px = tx[(np.mod(vv, 1) * 63).astype(int), (np.mod(uu, 1) * 63).astype(int)]
            vis &= px[..., 3] > 100
            rgb = px[..., :3] * col
        else:
            rgb = 200 * col
        fog = np.clip((depth - 900 * sc / 7) / (9000 * sc / 7), 0, 0.5)[..., None]
        rgb = rgb * (1 - fog) + sky * fog
        sub[vis] = depth[vis]
        img[y0:y1 + 1, x0:x1 + 1][vis] = rgb[vis]
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    out = out or os.path.join(LIB, track, "menu_preview.png")
    im.save(out)
    print("Vorschau ->", out)
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    render(a[0], *(float(v) for v in a[1:5]), folgen="--folgen" in a)
