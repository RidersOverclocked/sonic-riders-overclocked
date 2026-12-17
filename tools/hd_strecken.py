"""HD textures for our own tracks (Dolphin) + list of all textures from other games.

The stage export (export_seaside.build_textures) shrinks every texture to at most 128 px (most
end up 64 px); the library holds them at full size (Generations / Shadow Generations 512 px,
Heroes / Shadow / SA2B 128-256 px). For every texture in the built stage archives
(work/us/stages/<n>X) this computes Dolphin's name (dolphin_tex.py) and writes the library image
in full size (an exact integer multiple of the in-game size, with its own mip chain
name_mip1.png ...) to

    Load/Textures/0_Sonic Riders Overclocked/Strecken/<track>/

and writes the list "Externe Texturen.md": every texture by source game, the tracks using it,
size in the game and of the HD image.

    python tools/hd_strecken.py
"""
import collections
import hashlib
import json
import os
import shutil
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
import dolphin_tex as dtx  # noqa: E402
import nachschlage  # noqa: E402
import riders  # noqa: E402

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
LIB = os.path.join(ROOT, "strecken")
STAGES = os.path.join(ROOT, "work", "us", "stages")
PACK = {}
MAX_HD = 1024                                  # largest HD side (keeps the pack small)
GAMES = [                                      # library folder prefix -> source game
    ("_gens/", "Sonic Generations"), ("_shadowgens/", "Sonic X Shadow Generations"),
    ("_heroes/", "Sonic Heroes"), ("seaside_hill/", "Sonic Heroes"), ("_sa2b/", "Sonic Adventure 2: Battle"),
    ("_sadx_dc/", "Sonic Adventure DX (Dreamcast Conversion)"), ("_sadx/", "Sonic Adventure DX"),
    ("_shadow/", "Shadow the Hedgehog"), ("_slw/", "Sonic Lost World"),
    ("_riders/", "Sonic Riders"), ("original_", "Sonic Riders"),
]
AREAS = {"_sa2b/stg03": "Green Forest", "_sa2b/stg13": "City Escape", "_sa2b/stg18": "Dry Lagoon",
         "_sa2b/stg21": "Sand Ocean", "_sa2b/stg28": "Pyramid Cave", "_heroes/stg10": "Lost Jungle",
         "seaside_hill": "Seaside Hill", "_shadow/stg0200": "Digital Circuit", "_shadow/stg0403": "Mad Matrix",
         "_sadx_dc/stg02_windy_0200": "Windy Valley", "original_02": "Splash Canyon", "original_03": "Egg Factory",
         "original_05": "Sand Ruins", "original_06": "Babylon Garden", "original_01": "Metal City"}


def game_of(url):
    for pre, g in GAMES:
        if url.startswith(pre):
            area = next((a for k, a in AREAS.items() if url.startswith(k)), "")
            return g, area
    return "Eigene Textur", ""


NAME_RULES = [                                 # textures without a library url (models, renamed copies)
    ("heroes_", "Sonic Heroes", "Modell"), ("kiki_objtex_stg28", "Sonic Adventure 2: Battle", "Pyramid Cave (Modell)"),
    ("sa2b_objtex_stg03", "Sonic Adventure 2: Battle", "Green Forest (Modell)"),
    ("sa2b_objtex_stg18", "Sonic Adventure 2: Battle", "Dry Lagoon (Modell)"), ("euc_", "Sonic Generations", "Rooftop Run"),
    ("st0", "Sonic Riders", ""), ("gl_", "Eigene Textur", "aufgehellt aus Sonic Heroes, Lost Jungle"),
]


def game_by_name(tname):
    for pre, g, area in NAME_RULES:
        if tname.lower().startswith(pre):
            return g, area
    return "Eigene Textur", ""


def gvm_raw(b):
    """GVM -> [(name, fmt, w, h, texel data, palette, mips)] (raw, as tools/gvm.read_gvm walks it)"""
    import struct
    hsize = struct.unpack_from("<I", b, 4)[0]
    flags, n = struct.unpack_from(">HH", b, 8)
    esize = 2 + 28 + (2 if flags & 8 else 0) + (2 if flags & 4 else 0) + (4 if flags & 3 else 0)
    names = [b[0x0C + esize * i + 2:0x0C + esize * i + 30].split(bytes(1))[0].decode("latin-1") for i in range(n)]
    p, out = 8 + hsize, []
    for i in range(n):
        while p < len(b) and b[p:p + 4] not in (b"GBIX", b"GCIX", b"GVRT"):
            p += 4
        if b[p:p + 4] in (b"GBIX", b"GCIX"):
            p += 8 + struct.unpack_from("<I", b, p + 4)[0]
        if b[p:p + 4] != b"GVRT":
            break
        size = struct.unpack_from("<I", b, p + 4)[0]
        fl, fmt = b[p + 0x0A], b[p + 0x0B]
        w, h = struct.unpack_from(">HH", b, p + 0x0C)
        body, pal = b[p + 0x10:p + 8 + size], None
        if fmt in (8, 9) and fl & 0x08:
            pn = 32 if fmt == 8 else 512
            pal, body = body[:pn], body[pn:]
        out.append((names[i] if i < len(names) else "tex%d" % i, fmt, w, h, body, pal, bool(fl & 1)))
        p += 8 + size
    return out


def safe_name(t):
    """Dolphin name of a TXD texture dict, "" for broken / empty entries"""
    try:
        return dtx.name(t["fmt"], t["w"], t["h"], t["data"], t["palette"], t["mips"] > 1).lower()
    except Exception:
        return ""


def pack_sources(tex_root):
    """HD images from installed Dolphin packs for library textures: {lower texture name: file}.
    Heroes pack (G9S*): Dolphin names of every Heroes GC texture (work/heroes_iso/textures/*.txd);
    Riders pack (GXE*): textures of the 16 original stage archives. Restylings of other people
    (folders "... by ...", "Custom", "Removed") are skipped: they would change the look."""
    import glob
    import gctex
    out = {}

    def packs(prefix):
        return [os.path.join(tex_root, d) for d in sorted(os.listdir(tex_root)) if d.upper().startswith(prefix)]

    def usable(path):
        low = path.lower()
        return not any(k in low for k in (" by ", "custom", "removed"))

    heroes = {}
    for pk_dir in packs("G9S"):
        heroes.update(dtx.pack_names(pk_dir))
    gespeichert = nachschlage.laden("heroes", "dolphin_namen.json") if heroes else None
    for nm, d in gespeichert or []:                  # Dolphin names saved at import (tools/nachschlage.py)
        hit = heroes.get(d)
        if hit and usable(hit):
            out.setdefault(nm, hit)
    if heroes and gespeichert is None:
        for f in sorted(glob.glob(os.path.join(ROOT, "work", "heroes_iso", "textures", "*.txd"))):
            try:
                texs = gctex.read_txd_raw(f)
            except Exception:
                continue
            for t in texs:
                if t["fmt"] in dtx.BLOCKS:
                    hit = heroes.get(safe_name(t))
                    if hit and usable(hit):
                        out.setdefault(t["name"].lower(), hit)
    shadow = {}                                      # Shadow the Hedgehog pack (GUP*): TXDs of the extracted ONE archives
    for pk_dir in packs("GUP"):
        shadow.update(dtx.pack_names(pk_dir))
    gespeichert = nachschlage.laden("shadow", "dolphin_namen.json") if shadow else None
    for nm, d in gespeichert or []:
        hit = shadow.get(d)
        if hit and usable(hit):
            out.setdefault(nm, hit)
    if shadow and gespeichert is None:
        for f in sorted(glob.glob(os.path.join(ROOT, "work", "shadow_one", "**", "*.TXD"), recursive=True)):
            try:
                texs = gctex.read_txd_raw(f)
            except Exception:
                continue
            for t in texs:
                if t["fmt"] in dtx.BLOCKS:
                    hit = shadow.get(safe_name(t))
                    if hit and usable(hit):
                        out.setdefault(t["name"].lower(), hit)
    sa2 = {}                                         # SA2 Battle pack (GSN*): GVMs (PRS) of the disc
    for pk_dir in packs("GSN"):
        sa2.update(dtx.pack_names(pk_dir))
    gespeichert = nachschlage.laden("sa2b", "dolphin_namen.json") if sa2 else None
    for nm, fi, d in gespeichert or []:
        hit = sa2.get(d)
        if hit and usable(hit):
            out.setdefault(nm, hit)
            out.setdefault(fi, hit)                  # model textures: <file>_<index>
    if sa2 and gespeichert is None:
        import prs
        files = os.path.join(ROOT, "work", "iso", "sa2b", "files")
        for f in sorted(os.listdir(files)) if os.path.isdir(files) else []:
            low = f.lower()
            if not low.endswith((".prs", ".gvm")):
                continue
            try:
                b = open(os.path.join(files, f), "rb").read()
                if low.endswith(".prs"):
                    b = prs.prs_decompress(b)
                if b[:4] != b"GVMH":
                    continue
                for i, (nm, fmt, w, h, body, pal, mips) in enumerate(gvm_raw(b)):
                    try:
                        hit = sa2.get(dtx.name(fmt, w, h, body, pal, mips).lower())
                    except Exception:
                        continue
                    if hit and usable(hit):
                        out.setdefault(nm.lower(), hit)
                        out.setdefault("%s_%d" % (os.path.splitext(low)[0], i), hit)   # model textures: <file>_<index>
            except Exception:
                continue
    rid = {}
    for pk_dir in packs("GXE")[:1]:
        rid.update(dtx.pack_names(pk_dir))
    if rid:
        for st in range(1, 17):
            a = os.path.join(ROOT, "extracted_us", "files", str(st))
            if os.path.exists(a):
                for tname, (dname, _w, _h, _m) in archive_textures(a).items():
                    hit = rid.get(dname.lower())
                    if hit and usable(hit):
                        out.setdefault(tname.lower(), hit)
    return out


def apply_tint(im, tint, name):
    """same colour grading as baukasten.bake (tint colour x 1.6, amount)"""
    import numpy as np
    amt = tint.get("amount", 0)
    if amt <= 0 or name in tint.get("skip", ()):
        return im
    tc = np.array([int(tint["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)])
    a = np.asarray(im.convert("RGBA"), np.float32).copy()
    a[..., :3] = np.clip(a[..., :3] * (1 - amt) + a[..., :3] * tc * 1.6 * amt, 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA")


def same_after_tint(lib, copy, tint, name):
    import numpy as np
    a, b = Image.open(lib).convert("RGBA"), Image.open(copy).convert("RGBA")
    if a.size != b.size:
        return False
    d = np.abs(np.asarray(apply_tint(a, tint, name), np.float32) - np.asarray(b, np.float32))
    return float(d[..., :3].mean()) < 2.0


def url_map(track):
    """material name -> library url (bauplan.json: every dict with name + url)"""
    out = {}

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("name"), str) and isinstance(x.get("url"), str):
                out.setdefault(x["name"], x["url"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    p = os.path.join(LIB, track, "bauplan.json")
    if os.path.exists(p):
        walk(json.load(open(p, encoding="utf-8")))
    return out


def img_key(path):
    im = Image.open(path).convert("RGBA")
    return hashlib.md5(im.tobytes() + bytes(str(im.size), "ascii")).hexdigest()


def archive_textures(path):
    d = open(path, "rb").read()
    if riders.is_compressed(d):
        d = riders.decompress(d)
    out = {}
    for g in riders.read_archive(d):
        for f in g["files"]:
            if len(f) < 16 or b"GVRT" not in f:
                continue
            try:
                texs = dtx.gvr_textures(f)
            except Exception:
                continue
            for nm, fmt, w, h, body, tlut, mips in texs:
                if fmt in dtx.BLOCKS:
                    short = nm.replace("\\", "/").rsplit("/", 1)[-1]
                    out.setdefault(short, (dtx.name(fmt, w, h, body, tlut, mips), w, h, mips))
    return out


import projconf  # noqa: E402


def _loeschen(folder):
    """shutil.rmtree, but also for read-only entries (OneDrive marks its folders read-only;
    Windows refuses to delete those: WinError 5, seen on sunset_neu_bau 2026-12-10)."""
    import stat

    def _schreibbar(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    shutil.rmtree(folder, onerror=_schreibbar)
ESRGAN = projconf.get("realesrgan", os.path.join(ROOT, "extern", "realesrgan", "realesrgan-ncnn-vulkan.exe"))   # optional (AI upscaling)
UPSCALE_CACHE = os.path.join(ROOT, "work", "hd_upscale")


def upscaled(src):
    """AI upscale x4 (Real-ESRGAN ncnn, user 2026-12-03) of a texture whose source is no larger than
    in the game; cached by image content in work/hd_upscale. Alpha is scaled separately (LANCZOS)
    so punch-through edges stay. -> path or None (tool missing / failed)"""
    import subprocess
    if not os.path.exists(ESRGAN):
        return None
    os.makedirs(UPSCALE_CACHE, exist_ok=True)
    out = os.path.join(UPSCALE_CACHE, img_key(src) + ".png")
    if os.path.exists(out):
        return out
    im = Image.open(src).convert("RGBA")
    if min(im.size) < 8:
        return None
    tmp_in = os.path.join(UPSCALE_CACHE, "_in.png")
    tmp_out = os.path.join(UPSCALE_CACHE, "_out.png")
    im.convert("RGB").save(tmp_in)
    r = subprocess.run([ESRGAN, "-i", tmp_in, "-o", tmp_out, "-n", "realesrgan-x4plus", "-s", "4"],
                       capture_output=True, cwd=os.path.dirname(ESRGAN))
    if r.returncode or not os.path.exists(tmp_out):
        return None
    big = Image.open(tmp_out).convert("RGB")
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] < 255:
        big.putalpha(alpha.resize(big.size, Image.LANCZOS))
    big.save(out)
    os.remove(tmp_out)
    return out


def write_hd(src, dname, w, h, mips, folder):
    """library image -> HD replacement (integer multiple of w x h) + mip chain; -> HD size or None"""
    im = Image.open(src).convert("RGBA")
    k = min(im.width // w, im.height // h, MAX_HD // max(w, h))
    if k < 2:
        return None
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
    return W, H


def build(own_dir):
    import zielplaetze
    import hashlib
    base = os.path.join(own_dir, "Strecken")
    rows = collections.OrderedDict()          # texture name -> info
    written, done, packs_used, ai_count = 0, {}, [0], [0]
    global PACK
    PACK = None                               # loaded on the first track that changed
    wanted = set()
    for r, v, track, name in sorted(zielplaetze.slots()):
        if v < 3:
            continue
        arch = os.path.join(STAGES, zielplaetze.archive_name(r, v))
        tdir = os.path.join(LIB, track, "tex")
        if not os.path.exists(arch) or not os.path.isdir(tdir):
            continue
        wanted.add(track)
        # unchanged since the last run (archive, textures, tint plan, this script): keep the folder
        # (BOOST quick swap: only edited tracks cost time)
        hk = hashlib.sha1(name.encode())
        plan = os.path.join(LIB, track, "bauplan.json")
        for f in [arch, plan, os.path.abspath(__file__)] + [os.path.join(tdir, x) for x in sorted(os.listdir(tdir))]:
            if os.path.exists(f):
                st_ = os.stat(f)
                hk.update(("%s|%d|%d;" % (os.path.basename(f), st_.st_size, int(st_.st_mtime))).encode())
        folder = os.path.join(base, track)
        cache = os.path.join(folder, "_boost.json")
        if os.path.exists(cache):
            c = json.load(open(cache, encoding="utf-8"))
            if c.get("key") == hk.hexdigest():
                for game, tname, row in c["rows"]:
                    row["src"], row["game_size"] = tuple(row["src"]), tuple(row["game_size"])
                    row["hd"] = tuple(row["hd"]) if row["hd"] else row["hd"]
                    old = rows.setdefault((game, tname), dict(row, tracks=[]))
                    old["tracks"] += row["tracks"]
                for dn, hd in c["done"].items():
                    done.setdefault(dn, tuple(hd) if hd else hd)
                written += c["written"]
                packs_used[0] += c["packs"]
                ai_count[0] += c["ai"]
                print("  unverändert:", track)
                continue
        if os.path.isdir(folder):
            _loeschen(folder)
        if PACK is None:
            PACK = pack_sources(os.path.dirname(own_dir))
        track_rows, track_done, before = {}, set(), (written, packs_used[0], ai_count[0])
        urls = url_map(track)
        plan = os.path.join(LIB, track, "bauplan.json")
        tint = json.load(open(plan, encoding="utf-8")).get("tint", {}) if os.path.exists(plan) else {}
        by_img = {}
        for mname, url in urls.items():
            p = os.path.join(LIB, url)
            if os.path.exists(p):
                by_img.setdefault(img_key(p), url)
        folder = os.path.join(base, track)
        os.makedirs(folder, exist_ok=True)
        for tname, (dname, w, h, mips) in sorted(archive_textures(arch).items()):
            src = os.path.join(tdir, tname + ".png")
            if not os.path.exists(src):
                cand = [f for f in os.listdir(tdir) if f[:-4][:31] == tname]
                if not cand:
                    continue
                src = os.path.join(tdir, cand[0])
            url = urls.get(tname) or by_img.get(img_key(src)) or ""
            game, area = game_of(url) if url else game_by_name(tname)
            key = os.path.splitext(os.path.basename(url))[0] if url else tname
            key = key.lower()[7:] if key.lower().startswith("heroes_") else key.lower()
            hd_src = PACK.get(key) or (PACK.get(key.split("_", 1)[1]) if key.startswith(("sa2b_", "kiki_")) else None)
            lib = os.path.join(LIB, url) if url else ""
            if hd_src and lib and os.path.exists(lib) and img_key(lib) != img_key(src):
                # our copy is the track's tinted version (baukasten tint): tint the pack image the
                # same way - unless the copy was edited otherwise (then keep our copy)
                if same_after_tint(lib, src, tint, tname):
                    hd_src = ("tint", hd_src)
                else:
                    hd_src = None
            if hd_src:
                try:
                    path = hd_src[1] if isinstance(hd_src, tuple) else hd_src
                    im = Image.open(path)
                    if im.size[0] > Image.open(src).size[0]:
                        if isinstance(hd_src, tuple):
                            tmp = os.path.join(folder, "_tmp_" + tname + ".png")
                            apply_tint(im.convert("RGBA"), tint, tname).save(tmp)
                            src = hd_src = tmp
                        else:
                            src = hd_src
                        packs_used[0] += 1
                except Exception:
                    hd_src = None
            src_size = Image.open(src).size
            ai = False
            if min(src_size[0] // w, src_size[1] // h) < 2 and dname not in done:   # no larger source: AI upscale
                up = upscaled(src)
                if up:
                    src, ai = up, True
                    ai_count[0] += 1
            tmp_src = src if os.path.basename(src).startswith("_tmp_") else None
            if dname in done:                    # same texture in two tracks / under two names: one file is enough
                hd = done[dname]
            else:
                hd = done[dname] = write_hd(src, dname, w, h, mips, folder)
                written += bool(hd)
            if tmp_src:
                os.remove(tmp_src)
            info = {"game": game, "area": area, "tracks": [], "src": src_size, "game_size": (w, h), "hd": hd,
                    "pack": src == hd_src, "ai": ai}
            row = rows.setdefault((game, tname), dict(info))
            row["tracks"].append(name)
            track_rows.setdefault((game, tname), dict(info, tracks=[name]))
            track_done.add(dname)
        json.dump({"key": hk.hexdigest(), "rows": [[g, t, r_] for (g, t), r_ in track_rows.items()],
                   "done": {d: done[d] for d in track_done}, "written": written - before[0],
                   "packs": packs_used[0] - before[1], "ai": ai_count[0] - before[2]},
                  open(cache, "w", encoding="utf-8"))
    if os.path.isdir(base):                   # tracks no longer on a slot
        for f in os.listdir(base):
            if f not in wanted and os.path.isdir(os.path.join(base, f)):
                _loeschen(os.path.join(base, f))
    write_list(rows)
    print("Strecken-HD: %d Texturen in %s (aus HD-Paketen: %d, KI-vergrößert: %d), Liste: work/listen/Externe Texturen.md" % (written, base, packs_used[0], ai_count[0]))
    return written


def write_list(rows):
    by_game = collections.defaultdict(list)
    for (game, tname), r in rows.items():
        by_game[game].append((tname, r))
    order = [g for _p, g in GAMES] + ["Eigene Textur"]
    lines = ["# Externe Texturen", "",
             "Alle Texturen der acht neuen Strecken, nach Herkunftsspiel. Erzeugt von `tools/hd_strecken.py`.", "",
             "- **Im Spiel:** Größe in der ISO (der Export verkleinert auf höchstens 128 px).",
             "- **HD:** Größe, die Dolphin stattdessen lädt (aus der Bibliothek, mit eigenen Mipmaps); „–“ = Quelle nicht größer.", ""]
    summary = []
    for g in dict.fromkeys(order):
        if g not in by_game:
            continue
        items = sorted(by_game[g])
        nhd = sum(1 for _t, r in items if r["hd"])
        summary.append("| %s | %d | %d |" % (g, len(items), nhd))
    lines += ["## Übersicht", "", "| Spiel | Texturen | davon HD |", "|---|---|---|"] + summary + [""]
    for g in dict.fromkeys(order):
        if g not in by_game:
            continue
        lines += ["## " + g, "", "| Textur | Bereich | Strecken | Quelle | Im Spiel | HD |", "|---|---|---|---|---|---|"]
        for tname, r in sorted(by_game[g]):
            hd = ("%d×%d" % r["hd"] + (" (HD-Paket)" if r.get("pack") else " (KI)" if r.get("ai") else "")) if r["hd"] else "–"
            lines.append("| `%s` | %s | %s | %d×%d | %d×%d | %s |" % (
                tname, r["area"], ", ".join(dict.fromkeys(r["tracks"])), *r["src"], *r["game_size"], hd))
        lines.append("")
    os.makedirs(os.path.join(ROOT, "work", "listen"), exist_ok=True)
    open(os.path.join(ROOT, "work", "listen", "Externe Texturen.md"), "w", encoding="utf-8").write("\n".join(lines))
    # what still lacks HD, by game and area: the user looks for texture packs of these
    # (user 2026-12-03: "Wenn noch irgendwas fehlen sollte notierst du mir es")
    miss = ["# Fehlende HD-Texturen", "",
            "Texturen der neuen Strecken ohne HD-Fassung, weil unsere Quelle nicht größer ist als im Spiel.",
            "Gesucht: HD-Texturpakete dieser Spiele bzw. Bereiche. Ein Paket für Dolphin unter `Load/Textures` ablegen,",
            "danach baut `python tools/hd_texturen.py` die HD-Bilder neu (die Einfärbung der Strecken wird übertragen).", ""]
    for g in dict.fromkeys(order):
        if g == "Eigene Textur" or g not in by_game:
            continue
        items = [(t, r) for t, r in sorted(by_game[g]) if not r["hd"]]
        if not items:
            continue
        areas = collections.defaultdict(list)
        for t, r in items:
            areas[r["area"] or "ohne Bereich"].append((t, r))
        miss += ["## %s (%d)" % (g, len(items)), ""]
        for area, lst in sorted(areas.items()):
            miss.append("- **%s** (%d): %s" % (area, len(lst), ", ".join("`%s` %d×%d" % (t, *r["src"]) for t, r in lst)))
        miss.append("")
    if not any(x.startswith("## ") for x in miss):
        miss.append("**Keine.** Jede Textur der neuen Strecken hat eine HD-Fassung (Bibliothek, HD-Paket oder KI-vergrößert).")
    open(os.path.join(ROOT, "work", "listen", "Fehlende HD-Texturen.md"), "w", encoding="utf-8").write("\n".join(miss))


if __name__ == "__main__":
    import hd_texturen
    own = os.path.join(hd_texturen.textures_dir(), hd_texturen.OWN)
    build(own)
