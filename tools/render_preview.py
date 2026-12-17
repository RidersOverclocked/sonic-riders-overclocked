"""Quick software preview of Baukasten pieces (painter's algorithm, flat shaded with the mean
texture colour per material, vertex colours and the track tint).

python tools/render_preview.py <track folder> <out.png>
"""
import json
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.join(os.path.dirname(__file__), "..")
LIB = os.path.join(ROOT, "strecken")


def load_level(path):
    m = json.load(open(os.path.join(LIB, path, "level.json")))
    n = m["triangles"]
    b = open(os.path.join(LIB, path, "level.bin"), "rb").read()
    P = np.frombuffer(b, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(b, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    L = np.frombuffer(b, np.uint8, n, n * 72)
    M = np.frombuffer(b, np.uint16, n, n * 74)
    cols = []
    for mat in m["materials"]:
        c = np.array([180, 180, 190], float)
        if mat.get("file"):
            try:
                im = Image.open(os.path.join(LIB, path, mat["file"])).convert("RGBA").resize((8, 8))
                a = np.asarray(im, float)
                w = a[..., 3:] / 255
                c = (a[..., :3] * w).sum((0, 1)) / max(w.sum(), 1e-3)
            except Exception:
                pass
        cols.append(c)
    return m, P, C, L, M, np.array(cols)


def render(tris, rgb, size=(900, 600), yaw=0.75, pitch=0.5, title=""):
    """tris (n,3,3), rgb (n,3) floats -> PIL image"""
    W, H = size
    c = np.percentile(tris.reshape(-1, 3), 50, axis=0)
    ext = np.percentile(tris.reshape(-1, 3), 98, axis=0) - np.percentile(tris.reshape(-1, 3), 2, axis=0)
    dist = max(ext) * 1.25 + 1
    eye = c + dist * np.array([math.cos(pitch) * math.sin(yaw), math.sin(pitch), math.cos(pitch) * math.cos(yaw)])
    f = c - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    V = tris - eye
    x, y, z = V @ r, V @ u, V @ f
    keep = (z > dist * 0.02).all(1)
    foc = 0.9 * W
    sx = W / 2 + foc * x / np.maximum(z, 1e-3)
    sy = H / 2 - foc * y / np.maximum(z, 1e-3)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    light = np.array([0.35, 0.8, 0.45])
    shade = 0.45 + 0.55 * np.abs(nrm @ (light / np.linalg.norm(light)))
    col = np.clip(rgb * shade[:, None], 0, 255).astype(int)
    S = 2
    im = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(im)
    for yy in range(H * S):                     # sunset sky gradient
        t = yy / (H * S)
        d.line([(0, yy), (W * S, yy)], fill=(int(60 + 190 * t), int(40 + 90 * t), int(110 - 40 * t)))
    order = np.argsort(-z.mean(1))
    for i in order:
        if not keep[i]:
            continue
        pts = [(sx[i, k] * S, sy[i, k] * S) for k in range(3)]
        if max(abs(p[0]) for p in pts) > 1e5 or max(abs(p[1]) for p in pts) > 1e5:
            continue
        d.polygon(pts, fill=tuple(col[i]))
    im = im.resize((W, H), Image.LANCZOS)
    if title:
        d2 = ImageDraw.Draw(im)
        try:
            fnt = ImageFont.truetype("segoeui.ttf", 20)
        except Exception:
            fnt = None
        d2.rectangle([0, 0, W, 30], fill=(0, 0, 0))
        d2.text((10, 3), title, fill=(255, 230, 200), font=fnt)
    return im


def pieces(track, out):
    plan = json.load(open(os.path.join(LIB, track, "bauplan.json"), encoding="utf-8"))
    tint = plan.get("tint", {"color": "#ffffff", "amount": 0})
    tc = np.array([int(tint["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
    amt = tint["amount"]
    imgs = []
    cache = {}
    for pid, pc in plan["pieces"].items():
        if pc.get("kind") != "cut":
            continue
        src = pc["source"]
        if src not in cache:
            cache[src] = load_level(src)
        m, P, C, L, M, mc = cache[src]
        cen = P.mean(1)
        b = pc["box"]
        sel = ((cen[:, 0] >= b[0]) & (cen[:, 0] <= b[3]) & (cen[:, 1] >= b[1]) & (cen[:, 1] <= b[4]) &
               (cen[:, 2] >= b[2]) & (cen[:, 2] <= b[5]) & np.isin(L, pc.get("layers", list(range(256)))))
        T = P[sel]
        rgb = mc[M[sel]] * (C[sel][:, :, :3].mean(1) / 255 * 1.6)
        rgb = rgb * (1 - amt) + rgb * tc * 1.6 * amt
        imgs.append(render(T, rgb, title=pc["name"] + "  (" + f"{int(sel.sum()):,}".replace(",", ".") + " Dreiecke)"))
    cols = 2
    W, H = imgs[0].size
    sheet = Image.new("RGB", (W * cols, H * ((len(imgs) + cols - 1) // cols)), (20, 20, 24))
    for i, im in enumerate(imgs):
        sheet.paste(im, ((i % cols) * W, (i // cols) * H))
    sheet.save(out)
    print(out, len(imgs), "Teile")


if __name__ == "__main__":
    pieces(sys.argv[1], sys.argv[2])


def render_cam(tris, rgb, eye, target, size=(900, 560), fov=1.15, title="", clip=60.0):
    W, H = size
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    V = tris - eye
    x, y, z = V @ r, V @ u, V @ f
    keep = (z > clip).all(1)
    foc = (W / 2) / math.tan(fov / 2)
    sx = W / 2 + foc * x / np.maximum(z, 1e-3)
    sy = H / 2 - foc * y / np.maximum(z, 1e-3)
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    shade = 0.45 + 0.55 * np.abs(nrm @ (np.array([0.35, 0.8, 0.45]) / np.linalg.norm([0.35, 0.8, 0.45])))
    col = np.clip(rgb * shade[:, None], 0, 255).astype(int)
    S = 2
    im = Image.new("RGB", (W * S, H * S))
    d = ImageDraw.Draw(im)
    for yy in range(H * S):
        t = yy / (H * S)
        d.line([(0, yy), (W * S, yy)], fill=(int(70 + 180 * t), int(45 + 95 * t), int(115 - 45 * t)))
    vis = np.where(keep & (np.abs(sx) < 4 * W).all(1) & (np.abs(sy) < 4 * H).all(1))[0]
    for i in vis[np.argsort(-z[vis].mean(1))]:
        d.polygon([(sx[i, k] * S, sy[i, k] * S) for k in range(3)], fill=tuple(col[i]))
    im = im.resize((W, H), Image.LANCZOS)
    if title:
        d2 = ImageDraw.Draw(im)
        try:
            fnt = ImageFont.truetype("segoeui.ttf", 20)
        except Exception:
            fnt = None
        d2.rectangle([0, 0, W, 30], fill=(0, 0, 0))
        d2.text((10, 3), title, fill=(255, 230, 200), font=fnt)
    return im


def track_views(track, out):
    m, P, C, L, M, mc = load_level(track)
    rgb = mc[M] * np.clip(C[:, :, :3].mean(1) / 255 * 1.4, 0.3, 1.5)
    route = json.load(open(os.path.join(LIB, track, "route.json")))
    R = np.array([p["p"] for p in route["points"]], float)
    shots = []
    # overview from high above the loop
    c = R.mean(0)
    ext = np.ptp(R[:, [0, 2]], axis=0).max()
    shots.append(render_cam(P, rgb, c + np.array([ext * 0.55, ext * 0.75, ext * 0.55]), c, title="Übersicht", clip=10))
    names = {0: "Start auf der Hochstraße über den Dächern", 18: "S-Kurve zwischen den Türmen",
             27: "Einfahrt in die Bürohalle", 45: "Wendel durch das Parkhaus",
             62: "Straßenschlucht", 95: "Lange Rampe zurück zum Ziel"}
    for k, name in names.items():
        k = min(k, len(R) - 4)
        eye = R[k] + np.array([0, 90, 0]) - (R[k + 3] - R[k]) * 0.6
        shots.append(render_cam(P, rgb, eye, R[k + 3] + np.array([0, 40, 0]), title=name))
    W, H = shots[0].size
    sheet = Image.new("RGB", (W * 2, H * 4), (20, 20, 24))
    for i, im in enumerate(shots):
        sheet.paste(im, ((i % 2) * W, (i // 2) * H))
    sheet.save(out)
    print(out)


def load_level_tex(path, maxsize=128):
    m = json.load(open(os.path.join(LIB, path, "level.json")))
    n = m["triangles"]
    b = open(os.path.join(LIB, path, "level.bin"), "rb").read()
    P = np.frombuffer(b, np.float32, n * 9).reshape(n, 3, 3)
    C = np.frombuffer(b, np.uint8, n * 12, n * 36).reshape(n, 3, 4)
    UV = np.frombuffer(b, np.float32, n * 6, n * 48).reshape(n, 3, 2)
    M = np.frombuffer(b, np.uint16, n, n * 74)
    texs = []
    for mat in m["materials"]:
        t = None
        if not mat.get("file") and str(mat.get("texture", "")).startswith("kol_"):
            t = False                  # invisible collision layer (floor / walls under the look): not drawn in game
        elif mat.get("file"):
            try:
                im = Image.open(os.path.join(LIB, path, mat["file"])).convert("RGBA")
                if max(im.size) > maxsize:
                    f = maxsize / max(im.size)
                    im = im.resize((max(1, int(im.size[0] * f)), max(1, int(im.size[1] * f))))
                t = np.asarray(im, np.float32)
            except Exception:
                t = None
        texs.append(t)
    return P, UV, C, M, texs


def raster(P, UV, C, M, texs, eye, target, size=(800, 500), fov=1.15, title="", near=30.0, transparent=False):
    """z-buffered, perspective correct, textured (nearest) software rendering. alpha=True: RGBA image,
    transparent where nothing was drawn (backdrop walls: the sky shows through)"""
    W, H = size
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    V = P - eye
    x, y, z = V @ r, V @ u, V @ f
    foc = (W / 2) / math.tan(fov / 2)
    ok = (z > near).all(1)
    sx = W / 2 + foc * x / np.where(z > near, z, 1)
    sy = H / 2 - foc * y / np.where(z > near, z, 1)
    ok &= (sx.max(1) >= 0) & (sx.min(1) < W) & (sy.max(1) >= 0) & (sy.min(1) < H)
    nrm = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    shade = 0.5 + 0.5 * np.abs(nrm @ (np.array([0.35, 0.8, 0.45]) / np.linalg.norm([0.35, 0.8, 0.45])))
    img = np.zeros((H, W, 3), np.float32)
    t = np.linspace(0, 1, H)[:, None]
    img[:] = np.stack([70 + 180 * t, 45 + 95 * t, 115 - 45 * t], -1)
    zb = np.full((H, W), np.inf, np.float32)
    unsichtbar = np.array([t is False for t in texs] + [False])
    ok &= ~unsichtbar[np.minimum(M.astype(np.int64), len(texs))]
    for i in np.where(ok)[0]:
        X, Y, Z = sx[i], sy[i], z[i]
        x0, x1 = max(0, int(X.min())), min(W - 1, int(X.max()) + 1)
        y0, y1 = max(0, int(Y.min())), min(H - 1, int(Y.max()) + 1)
        if x1 < x0 or y1 < y0:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (Y[1] - Y[2]) * (X[0] - X[2]) + (X[2] - X[1]) * (Y[0] - Y[2])
        if abs(d) < 1e-9:
            continue
        w0 = ((Y[1] - Y[2]) * (gx - X[2]) + (X[2] - X[1]) * (gy - Y[2])) / d
        w1 = ((Y[2] - Y[0]) * (gx - X[2]) + (X[0] - X[2]) * (gy - Y[2])) / d
        w2 = 1 - w0 - w1
        inside = (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)
        if not inside.any():
            continue
        iz = w0 / Z[0] + w1 / Z[1] + w2 / Z[2]
        depth = 1 / iz
        sub = zb[y0:y1 + 1, x0:x1 + 1]
        draw = inside & (depth < sub)
        if not draw.any():
            continue
        vc = (C[i, :, :3].astype(np.float32) / 255)
        col_v = (w0[..., None] * vc[0] / Z[0] + w1[..., None] * vc[1] / Z[1] + w2[..., None] * vc[2] / Z[2]) / iz[..., None]
        tex = texs[M[i]]
        if tex is not None:
            uu = (w0 * UV[i, 0, 0] / Z[0] + w1 * UV[i, 1, 0] / Z[1] + w2 * UV[i, 2, 0] / Z[2]) / iz
            vv = (w0 * UV[i, 0, 1] / Z[0] + w1 * UV[i, 1, 1] / Z[1] + w2 * UV[i, 2, 1] / Z[2]) / iz
            th, tw = tex.shape[:2]
            tx = (np.floor(uu * tw).astype(np.int64) % tw)
            ty = (np.floor(vv * th).astype(np.int64) % th)
            s = tex[ty, tx]
            draw &= s[..., 3] > 20
            rgb = s[..., :3]
            alpha = s[..., 3:] / 255.0
        else:
            rgb = np.full(gx.shape + (3,), 190, np.float32)
            alpha = None
        out = rgb * np.clip(col_v * 1.4, 0.25, 1.6) * shade[i]
        reg = img[y0:y1 + 1, x0:x1 + 1]
        if alpha is not None and (alpha[draw] < 0.95).any():        # semi-transparent (clouds, glass, light): blend
            av = np.minimum(alpha, C[i, :, 3].mean() / 255.0)
            out = out * av + reg * (1 - av)
            reg[draw] = out[draw]
            sub[draw & (av[..., 0] > 0.8)] = depth[draw & (av[..., 0] > 0.8)]
        else:
            reg[draw] = out[draw]
            sub[draw] = depth[draw]
    if transparent:
        a = np.where(np.isinf(zb), 0, 255).astype(np.uint8)
        return Image.fromarray(np.dstack([np.clip(img, 0, 255).astype(np.uint8), a]), "RGBA")
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    if title:
        d2 = ImageDraw.Draw(im)
        try:
            fnt = ImageFont.truetype("segoeui.ttf", 18)
        except Exception:
            fnt = None
        d2.rectangle([0, 0, W, 26], fill=(0, 0, 0))
        d2.text((8, 2), title, fill=(255, 230, 200), font=fnt)
    return im


def track_views_tex(track, out):
    P, UV, C, M, texs = load_level_tex(track)
    route = json.load(open(os.path.join(LIB, track, "route.json")))
    R = np.array([p["p"] for p in route["points"]], float)
    shots = []
    c = R.mean(0)
    ext = np.ptp(R[:, [0, 2]], axis=0).max()
    shots.append(raster(P, UV, C, M, texs, c + np.array([ext * 0.55, ext * 0.7, ext * 0.55]), c, title="Übersicht", near=10))
    names = [(1, "Start auf der Hochstraße über den Dächern"), (16, "S-Kurve zwischen den Türmen"),
             (27, "Abfahrt zur Bürohalle"), (40, "Wendel durch das Parkhaus"),
             (60, "Straßenschlucht"), (98, "Lange Rampe zurück zum Ziel")]
    for k, name in names:
        k = min(k, len(R) - 4)
        eye = R[k] + np.array([0, 110, 0]) - (R[k + 2] - R[k]) * 0.8
        shots.append(raster(P, UV, C, M, texs, eye, R[k + 3] + np.array([0, 50, 0]), title=name))
    W, H = shots[0].size
    sheet = Image.new("RGB", (W * 2, H * 4), (20, 20, 24))
    for i, im in enumerate(shots):
        sheet.paste(im, ((i % 2) * W, (i // 2) * H))
    sheet.save(out)
    print(out)
