"""Find redesigned textures in foreign HD packs (user 2026-12-03, SRDX title screen:
"Die Hauptmenü Grafik müssen wir abändern" / "Da sind noch mehr Grafiken dabei").

Installed packs for our IDs (e.g. the Sonic Riders DX pack GXEE8P) do not only sharpen textures,
some replace them with other content (DX logo, "YOU ARE NOT PLAYING SONIC RIDERS DX", Discord,
Mute City instead of Metal City ...). For every pack texture this shrinks the HD image to the
original size and compares it with the original texture of our ISO. Too different = redesign:
hd_alles then does not count it as covered and writes the upscaled original into our own folder
(0_Sonic Riders Overclocked sorts before the pack, Dolphin keeps the first file of a name).

    redesigned(tex_root, game_ids, iso_tex) -> {dolphin name: difference}
    python tools/hd_umgestaltet.py           list with values (work/hd_umgestaltet.json)
Results are cached per pack file (size + mtime).
"""
import json
import os
import sys

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, os.path.dirname(__file__))
import dolphin_tex as dtx  # noqa: E402
import gctex  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
CACHE = os.path.join(ROOT, "work", "hd_umgestaltet.json")
LIMIT = 28.0          # mean difference (0..255) above which a pack texture counts as redesigned


def _flat(im):
    """RGBA -> RGB on grey, so transparent parts compare equal whatever their colour"""
    im = im.convert("RGBA")
    bg = Image.new("RGBA", im.size, (128, 128, 128, 255))
    return Image.alpha_composite(bg, im).convert("RGB")


def difference(pack_file, original):
    big = Image.open(pack_file)
    small = big.convert("RGBA").resize(original.size, Image.BOX)
    d = ImageChops.difference(_flat(small), _flat(original))
    # only where something is drawn (logos and credits are mostly transparent, a plain mean hides them)
    mask = ImageChops.lighter(small.getchannel("A"), original.convert("RGBA").getchannel("A")).point(lambda a: 255 if a > 16 else 0)
    if not mask.getbbox():
        return 0.0
    return sum(ImageStat.Stat(d, mask).mean) / 3


def foreign_packs(tex_root, game_ids, own):
    out = []
    for d in sorted(os.listdir(tex_root)):
        full = os.path.join(tex_root, d)
        if d == own or not os.path.isdir(full):
            continue
        if d.upper() in game_ids or d.upper() in {g[:3] for g in game_ids} or \
                any(os.path.exists(os.path.join(full, g + ".txt")) for g in game_ids):
            out.append(full)
    return out


def redesigned(tex_root, game_ids, iso_tex, own="0_Sonic Riders Overclocked"):
    try:
        cache = json.load(open(CACHE, encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    new, found = {}, {}
    for pack in foreign_packs(tex_root, game_ids, own):
        for name, path in dtx.pack_names(pack).items():
            v = iso_tex.get(name)
            if not v:
                continue
            st = os.stat(path)
            key = "%s|%d|%d" % (path, st.st_size, int(st.st_mtime))
            if key in cache:
                diff = cache[key]
            else:
                fmt, w, h, body, pal, _mips, _p, pfmt = v[:8]
                try:
                    diff = difference(path, gctex.decode(fmt, w, h, body, pal, pfmt).convert("RGBA"))
                except Exception:
                    diff = -1
            new[key] = diff
            if diff > LIMIT:
                found[name] = (diff, path)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    json.dump(new, open(CACHE, "w", encoding="utf-8"), indent=0)
    return found


if __name__ == "__main__":
    import hd_alles as ha
    import hd_texturen as ht
    t = {}
    for iso in ha.ISOS:
        t.update(ha.iso_textures(iso))
    r = redesigned(ht.textures_dir(), set(ht.IDS), t)
    for n, (d, p) in sorted(r.items(), key=lambda x: -x[1][0]):
        print("%5.1f  %s" % (d, os.path.relpath(p, ht.textures_dir())))
    print("umgestaltet:", len(r))
