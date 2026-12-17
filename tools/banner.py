"""GameCube BNR banner tool (96x32 RGB5A3 image + per-language texts).

Usage:
  python banner.py export <in.bnr> <out.png>
  python banner.py info   <in.bnr>
  python banner.py build  <in.bnr> <image.png> <out.bnr> [--short NAME] [--long NAME] [--desc TEXT]
"""
import struct
import sys

from PIL import Image

W, H = 96, 32
IMG_OFF, IMG_SIZE = 0x20, 0x1800
META_OFF, META_SIZE = 0x1820, 0x140
# meta: short name 0x20, short maker 0x20, long name 0x40, long maker 0x40, desc 0x80
FIELDS = [("short", 0x00, 0x20), ("maker", 0x20, 0x20), ("long", 0x40, 0x40),
          ("long_maker", 0x80, 0x40), ("desc", 0xC0, 0x80)]


def decode(bnr):
    img = Image.new("RGBA", (W, H))
    px = img.load()
    i = IMG_OFF
    for ty in range(0, H, 4):
        for tx in range(0, W, 4):
            for y in range(4):
                for x in range(4):
                    v = struct.unpack_from(">H", bnr, i)[0]
                    i += 2
                    if v & 0x8000:
                        r, g, b, a = ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31, 255
                    else:
                        a = ((v >> 12) & 7) * 255 // 7
                        r, g, b = ((v >> 8) & 15) * 17, ((v >> 4) & 15) * 17, (v & 15) * 17
                    px[tx + x, ty + y] = (r, g, b, a)
    return img


def encode(img):
    img = img.convert("RGBA").resize((W, H), Image.LANCZOS)
    px = img.load()
    out = bytearray()
    for ty in range(0, H, 4):
        for tx in range(0, W, 4):
            for y in range(4):
                for x in range(4):
                    r, g, b, a = px[tx + x, ty + y]
                    if a >= 0xE0:
                        v = 0x8000 | (r * 31 // 255) << 10 | (g * 31 // 255) << 5 | (b * 31 // 255)
                    else:
                        v = (a * 7 // 255) << 12 | (r >> 4) << 8 | (g >> 4) << 4 | (b >> 4)
                    out += struct.pack(">H", v)
    return bytes(out)


def langs(bnr):
    return (len(bnr) - META_OFF) // META_SIZE


def read_meta(bnr):
    res = []
    for l in range(langs(bnr)):
        base = META_OFF + l * META_SIZE
        res.append({k: bnr[base + o:base + o + n].split(b"\0")[0].decode("latin-1") for k, o, n in FIELDS})
    return res


def set_field(bnr, lang, key, text):
    _, o, n = next(f for f in FIELDS if f[0] == key)
    base = META_OFF + lang * META_SIZE + o
    raw = text.encode("latin-1")[:n - 1]
    bnr[base:base + n] = raw + b"\0" * (n - len(raw))


def main():
    cmd = sys.argv[1]
    bnr = bytearray(open(sys.argv[2], "rb").read())
    if cmd == "export":
        decode(bnr).save(sys.argv[3])
    elif cmd == "info":
        print(bnr[:4], "languages:", langs(bnr))
        for m in read_meta(bnr):
            print(m)
    elif cmd == "build":
        bnr[IMG_OFF:IMG_OFF + IMG_SIZE] = encode(Image.open(sys.argv[3]))
        args = sys.argv[5:]
        opts = {args[i][2:]: args[i + 1] for i in range(0, len(args), 2)}
        for l in range(langs(bnr)):
            for k, v in opts.items():
                set_field(bnr, l, k, v)
        open(sys.argv[4], "wb").write(bnr)


if __name__ == "__main__":
    main()
