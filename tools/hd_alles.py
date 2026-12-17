"""Every texture of our ISOs in HD (user 2026-12-03: "jede Textur ... eine HD-Textur").

Walks every file of the built ISOs (Sonic Riders Overclocked / Overclocked auf Riders Future), finds every
GVR texture (also inside compressed archives), computes its Dolphin name (dolphin_tex.py) and
checks whether an installed pack for our IDs already replaces it (all Load/Textures folders with
a SRXE8P.txt / SRXF8P.txt marker or named after the ID). Every texture left over is decoded,
upscaled x4 with Real-ESRGAN (hd_strecken.upscaled, cached by content) and written with its mip
chain to

    Load/Textures/0_Sonic Riders Overclocked/KI/

plus a report work/hd_alles.json (counts per file).

    python tools/hd_alles.py [iso ...]     (default: out_us / out_future of boost/config.json)
"""
import json
import os
import shutil
import struct
import subprocess
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
import dolphin_tex as dtx  # noqa: E402
import gcm  # noqa: E402
import gctex  # noqa: E402
import hd_strecken as hs  # noqa: E402
import hd_texturen as ht  # noqa: E402
import riders  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
import projconf  # noqa: E402
ISOS = [projconf.get("out_us", os.path.join(ROOT, "..", "Sonic Riders Overclocked.iso")),
        projconf.get("out_future", os.path.join(ROOT, "..", "Overclocked auf Riders Future.iso"))]
SKIP_EXT = (".adx", ".sfd", ".afs", ".bnr", ".dol", ".rel", ".thp", ".h4m")
MAX_SIDE = 2048


def gvr_chunks(b):
    """every GVRT chunk in a blob -> (fmt, w, h, texel data, palette, mips)"""
    p = b.find(b"GVRT")
    while p >= 0:
        try:
            size = struct.unpack_from("<I", b, p + 4)[0]
            fl, fmt = b[p + 0x0A], b[p + 0x0B]
            w, h = struct.unpack_from(">HH", b, p + 0x0C)
            if fmt in dtx.BLOCKS and 0 < w <= 1024 and 0 < h <= 1024 and 16 < size <= len(b) - p:
                body, pal = b[p + 0x10:p + 8 + size], None
                if fmt in (8, 9):
                    pn = 32 if fmt == 8 else 512
                    pal, body = body[:pn], body[pn:]
                if len(body) >= dtx.tex_size(fmt, w, h):
                    yield fmt, w, h, body, pal, bool(fl & 1), fl >> 4   # palette format: 0 IA8, 1 RGB565, 2 RGB5A3
        except struct.error:
            pass
        p = b.find(b"GVRT", p + 4)


def blobs(data):
    """the file itself (decompressed) and, if it is a Riders archive, every (decompressed) member"""
    if riders.is_compressed(data):
        try:
            data = riders.decompress(data)
        except Exception:
            return
    yield data
    try:
        for g in riders.read_archive(data):
            for f in g["files"]:
                if riders.is_compressed(f):
                    try:
                        yield riders.decompress(f)
                    except Exception:
                        pass
    except Exception:
        pass


def iso_textures(iso):
    """{dolphin name: (fmt, w, h, data, palette, mips, file, palette format)}"""
    out = {}
    with open(iso, "rb") as f:
        for path, off, size in gcm.read_fst(f):
            if path.lower().endswith(SKIP_EXT) or size < 64:
                continue
            f.seek(off)
            data = f.read(size)
            for b in blobs(data):
                if b"GVRT" not in b:
                    continue
                for fmt, w, h, body, pal, mips, pfmt in gvr_chunks(b):
                    try:
                        n = dtx.name(fmt, w, h, body, pal, mips).lower()
                    except Exception:
                        continue
                    out.setdefault(n, (fmt, w, h, body, pal, mips, path, pfmt))
    return out


def covered(tex_root, game_ids):
    """Dolphin names already replaced for our IDs by installed folders"""
    names = set()
    for d in os.listdir(tex_root):
        full = os.path.join(tex_root, d)
        if not os.path.isdir(full):
            continue
        applies = d.upper() in game_ids or d.upper() in {g[:3] for g in game_ids} or \
            any(os.path.exists(os.path.join(full, g + ".txt")) for g in game_ids)
        if applies:
            names.update(dtx.pack_names(full))
    return names


def _esrgan(todo, tmp_in, tmp_out):
    """one Real-ESRGAN run over the images in todo -> {key: RGB x4 image that matches its original}"""
    for d in (tmp_in, tmp_out):
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
    for key, im in todo:
        im.convert("RGB").save(os.path.join(tmp_in, key + ".png"))
    subprocess.run([hs.ESRGAN, "-i", tmp_in, "-o", tmp_out, "-n", "realesrgan-x4plus", "-s", "4", "-f", "png"],
                   capture_output=True, cwd=os.path.dirname(hs.ESRGAN))
    out = {}
    for key, im in todo:
        p = os.path.join(tmp_out, key + ".png")
        if os.path.exists(p):
            big = Image.open(p).convert("RGB")
            if matches(big, im):
                out[key] = big
    return out


CHUNK = 48     # one run over 5000 images gave mostly black / wrong results (2026-12-03): small batches


def upscale_batch(images):
    """[(key, RGBA image)] -> {key: path of the x4 image}: Real-ESRGAN in small batches, every result
    checked against its original; misses are run again one by one, then plain x4 (not cached)"""
    os.makedirs(hs.UPSCALE_CACHE, exist_ok=True)
    tmp_in, tmp_out = os.path.join(hs.UPSCALE_CACHE, "_batch_in"), os.path.join(hs.UPSCALE_CACHE, "_batch_out")
    plain_dir = os.path.join(hs.UPSCALE_CACHE, "_einfach")
    os.makedirs(plain_dir, exist_ok=True)
    result, todo, seen = {}, [], set()
    for key, im in images:
        if key in seen:
            continue
        seen.add(key)
        cache = os.path.join(hs.UPSCALE_CACHE, key + ".png")
        if os.path.exists(cache) and (not matches(cache, im) or is_plain(cache, im)):
            os.remove(cache)                       # broken (black) or only plainly enlarged earlier result
        if os.path.exists(cache):
            result[key] = cache
        elif min(im.size) >= 8:
            todo.append((key, im))
        else:                                      # tiny: plain x4
            im.resize((im.width * 4, im.height * 4), Image.LANCZOS).save(cache)
            result[key] = cache
    plain = 0
    if todo and os.path.exists(hs.ESRGAN):
        print("Real-ESRGAN: %d Texturen in Paketen zu %d ..." % (len(todo), CHUNK), flush=True)
        got = {}
        for i in range(0, len(todo), CHUNK):
            got.update(_esrgan(todo[i:i + CHUNK], tmp_in, tmp_out))
            if i // CHUNK % 10 == 0:
                print("  %d / %d" % (min(i + CHUNK, len(todo)), len(todo)), flush=True)
        miss = [t for t in todo if t[0] not in got]
        if miss:
            print("  %d einzeln nachgerechnet" % len(miss), flush=True)
            for t in miss:
                got.update(_esrgan([t], tmp_in, tmp_out))
        for key, im in todo:
            a = im.getchannel("A")
            big = got.get(key)
            if big is None:                         # still wrong: plain x4, NOT in the cache (next run tries again)
                big = im.convert("RGB").resize((im.width * 4, im.height * 4), Image.LANCZOS)
                path = os.path.join(plain_dir, key + ".png")
                plain += 1
            else:
                path = os.path.join(hs.UPSCALE_CACHE, key + ".png")
            if a.getextrema()[0] < 255:
                big.putalpha(a.resize(big.size, Image.LANCZOS))
            big.save(path)
            result[key] = path
    for d in (tmp_in, tmp_out):
        shutil.rmtree(d, ignore_errors=True)
    if plain:
        print("Real-ESRGAN: %d ohne passendes Ergebnis -> normal vergrößert" % plain)
    return result


def is_plain(big, im):
    """only LANCZOS-enlarged (fallback of an earlier run), not a real AI result"""
    import numpy as np
    if isinstance(big, str):
        big = Image.open(big)
    ref = im.convert("RGB").resize((im.width * 4, im.height * 4), Image.LANCZOS)
    if big.size != ref.size:
        return False
    return float(np.abs(np.asarray(big.convert("RGB"), float) - np.asarray(ref, float)).mean()) < 0.8


def matches(big, im, limit=30.0):
    """the upscaled image shrunk back must look like the original (2026-12-03: a run on a busy GPU
    wrote 1489 black menu textures -> black text in Dolphin)"""
    import numpy as np
    if isinstance(big, str):
        big = Image.open(big)
    small = np.asarray(big.convert("RGB").resize(im.size, Image.BOX), float)
    orig = np.asarray(im.convert("RGB"), float)
    d = np.abs(small - orig).mean(2)
    if float(d.mean()) > limit:
        return False
    # also where the texture is visible: a font sheet is mostly transparent black, black glyphs instead
    # of white ones hardly change the plain mean (2026-12-03: black text in Dolphin)
    w = np.asarray(im.getchannel("A"), float) / 255.0
    if w.sum() >= 16:
        return float((d * w).sum() / w.sum()) <= limit
    return True


def write(path_big, dname, w, h, mips, folder):
    im = Image.open(path_big).convert("RGBA")
    k = max(1, min(im.width // w, im.height // h, MAX_SIDE // max(w, h)))
    W, H = w * k, h * k
    if im.size != (W, H):
        im = im.resize((W, H), Image.LANCZOS)
    im.save(os.path.join(folder, dname + ".png"))
    if mips:
        lvl, mw, mh = 1, W, H
        while mw > 1 or mh > 1:
            mw, mh = max(1, mw // 2), max(1, mh // 2)
            im.resize((mw, mh), Image.LANCZOS).save(os.path.join(folder, "%s_mip%d.png" % (dname, lvl)))
            lvl += 1


def main(isos):
    import hashlib
    tex_root = ht.textures_dir()
    out_dir = os.path.join(tex_root, ht.OWN, "KI")
    shutil.rmtree(out_dir, ignore_errors=True)
    have = covered(tex_root, set(ht.IDS))
    print("bereits ersetzt (Pakete + eigene):", len(have), flush=True)
    allt = {}
    for iso in isos:
        t = iso_textures(iso)
        print(os.path.basename(iso), "Texturen:", len(t), flush=True)
        for k, v in t.items():
            allt.setdefault(k, v)
    import hd_umgestaltet                          # redesigns in foreign packs -> our original wins
    redo = hd_umgestaltet.redesigned(tex_root, set(ht.IDS), allt, ht.OWN)
    print("umgestaltet in Fremdpaketen (Original kommt in den eigenen Ordner):", len(redo), flush=True)
    have -= set(redo)
    missing = {k: v for k, v in allt.items() if k not in have}
    print("gesamt", len(allt), "davon ohne HD", len(missing), flush=True)
    images = []
    for dname, (fmt, w, h, body, pal, mips, path, pfmt) in missing.items():
        try:
            im = gctex.decode(fmt, w, h, body, pal, pfmt).convert("RGBA")
        except Exception:
            continue
        key = hashlib.md5(im.tobytes() + bytes(str(im.size), "ascii")).hexdigest()
        images.append((key, im, dname, w, h, mips, path))
    ups = upscale_batch([(k, im) for k, im, *_ in images])
    os.makedirs(out_dir, exist_ok=True)
    done, per_file = 0, {}
    for key, im, dname, w, h, mips, path in images:
        if key in ups:
            write(ups[key], dname, w, h, mips, out_dir)
            done += 1
            per_file[path] = per_file.get(path, 0) + 1
    report = {"gesamt": len(allt), "schon_hd": len(allt) - len(missing), "ki": done,
              "ohne_hd": len(missing) - done, "dateien": per_file}
    json.dump(report, open(os.path.join(ROOT, "work", "hd_alles.json"), "w"), indent=1)
    print("KI-HD geschrieben: %d, ohne HD bleiben: %d -> %s" % (done, len(missing) - done, out_dir))


if __name__ == "__main__":
    main(sys.argv[1:] or ISOS)
