"""GameCube texture encoders (numpy).

CMPR (format 0x0E): 8x8 tiles, each 2x2 DXT1 sub-blocks of 4x4 pixels; sub-block = u16 BE colour0,
u16 BE colour1 (RGB565), 4 bytes indices (2 bits per pixel, MSB first, row by row).
colour0 > colour1: 4 colours (c0, c1, 2/3 c0 + 1/3 c1, 1/3 c0 + 2/3 c1);
colour0 <= colour1: 3 colours + transparent (index 3).

encode_cmpr_mips(img, max_size) -> (w, h, mips, data) with all levels down to 8x8.
"""
import numpy as np


def _pow2_le(n):
    p = 1
    while p * 2 <= n:
        p *= 2
    return p


def _rgb565(c):
    c = np.clip(np.rint(c), 0, 255).astype(np.int32)
    return ((c[..., 0] >> 3) << 11) | ((c[..., 1] >> 2) << 5) | (c[..., 2] >> 3)


def _from565(v):
    r = (v >> 11) & 31
    g = (v >> 5) & 63
    b = v & 31
    return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.float32)


def encode_cmpr(rgba):
    """rgba: (h, w, 4) uint8, h and w multiples of 8 -> bytes"""
    h, w = rgba.shape[:2]
    px = rgba.astype(np.float32)
    # blocks: (by, bx, 16, 4)
    blk = px.reshape(h // 4, 4, w // 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h // 4, w // 4, 16, 4)
    rgb, a = blk[..., :3], blk[..., 3]
    trans = (a < 128).any(-1)
    # endpoints: extremes along the main luminance-ish axis (fast PCA substitute)
    mean = rgb.mean(2, keepdims=True)
    d = rgb - mean
    axis = d.reshape(*d.shape[:2], -1, 3)
    cov = np.einsum("...ni,...nj->...ij", axis, axis)
    v = np.ones((*cov.shape[:2], 3), np.float32)
    for _ in range(4):                                   # power iteration
        v = np.einsum("...ij,...j->...i", cov, v)
        v /= np.linalg.norm(v, axis=-1, keepdims=True) + 1e-6
    proj = np.einsum("...ni,...i->...n", d, v)
    lo = np.take_along_axis(rgb, proj.argmin(-1)[..., None, None].repeat(3, -1), 2)[..., 0, :]
    hi = np.take_along_axis(rgb, proj.argmax(-1)[..., None, None].repeat(3, -1), 2)[..., 0, :]
    c0, c1 = _rgb565(hi), _rgb565(lo)
    # opaque blocks need c0 > c1, transparent ones c0 <= c1
    swap = np.where(trans, c0 > c1, c0 < c1)
    c0, c1 = np.where(swap, c1, c0), np.where(swap, c0, c1)
    eq = (c0 == c1) & ~trans                                 # flat block: force 4-colour mode
    c0 = np.where(eq & (c0 < 0xFFFF), c0 + 1, c0)
    c1 = np.where(eq & (c0 == 0xFFFF), c1 - 1, c1)
    p0, p1 = _from565(c0), _from565(c1)
    pal4 = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 2)
    pal3 = np.stack([p0, p1, (p0 + p1) / 2, np.zeros_like(p0)], 2)
    pal = np.where(trans[..., None, None], pal3, pal4)
    dist = ((rgb[:, :, :, None, :] - pal[:, :, None, :, :]) ** 2).sum(-1)    # (by,bx,16,4)
    dist[..., 3] = np.where(trans[..., None], np.inf, dist[..., 3])
    idx = dist.argmin(-1)
    idx = np.where(trans[..., None] & (a < 128), 3, idx)
    # pack indices: 4 rows of 4 pixels, 2 bits each, MSB first
    idx = idx.reshape(*idx.shape[:2], 4, 4).astype(np.uint32)
    rows = (idx[..., 0] << 6) | (idx[..., 1] << 4) | (idx[..., 2] << 2) | idx[..., 3]
    out = np.zeros((h // 4, w // 4, 8), np.uint8)
    out[..., 0], out[..., 1] = c0 >> 8, c0 & 0xFF
    out[..., 2], out[..., 3] = c1 >> 8, c1 & 0xFF
    out[..., 4:8] = rows.astype(np.uint8)
    # GameCube order: 8x8 tiles row by row, each tile = 4 sub-blocks (2x2) row by row
    t = out.reshape(h // 8, 2, w // 8, 2, 8).transpose(0, 2, 1, 3, 4)
    return t.tobytes()


def encode_cmpr_mips(img, max_size=128, max_px=None):
    """PIL image -> (w, h, mips, data). max_px: instead of the longest side, limit the pixel count
    (long atlas strips like Mario Kart's 256x1024 keep their width)"""
    from PIL import Image
    im = img.convert("RGBA")
    w, h = _pow2_le(max(8, im.size[0])), _pow2_le(max(8, im.size[1]))
    if max_px:
        while w * h > max_px or max(w, h) > 1024:
            if w >= h:
                w = max(8, w // 2)
            else:
                h = max(8, h // 2)
    else:
        while max(w, h) > max_size:
            w, h = max(8, w // 2), max(8, h // 2)
    im = im.resize((w, h), Image.LANCZOS)
    # full mip chain down to 1x1 like the game's own textures: the GPU picks small levels for
    # surfaces seen at a flat angle (floors) and reads garbage behind the data if they are missing
    data, mips, cw, ch = b"", 0, w, h
    while True:
        lvl = np.asarray(im if (cw, ch) == (w, h) else im.resize((cw, ch), Image.LANCZOS))
        if cw < 8 or ch < 8:            # CMPR stores at least one 8x8 tile: repeat the level
            lvl = np.tile(lvl, (-(-8 // ch), -(-8 // cw), 1))[:max(8, ch), :max(8, cw)]
        data += encode_cmpr(np.ascontiguousarray(lvl))
        mips += 1
        if cw == 1 and ch == 1:
            break
        cw, ch = max(1, cw // 2), max(1, ch // 2)
    return w, h, mips, data


if __name__ == "__main__":
    import sys
    from PIL import Image
    sys.path.insert(0, __import__("os").path.dirname(__file__))
    import gctex
    im = Image.open(sys.argv[1])
    w, h, mips, data = encode_cmpr_mips(im, 256)
    back = gctex.decode(0x0E, w, h, data)
    back.save(sys.argv[2])
    print(w, h, mips, len(data))
