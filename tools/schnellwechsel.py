"""Quick swap for Dolphin (user 2026-12-03: "Der Schnellwechsel ist ja eine großartige Idee").

Dolphin can boot an extracted GameCube disc (folder with sys/ and files/). Instead of writing a whole
ISO (1.6 GB, minutes) BOOST keeps such a folder per base game and only copies the files that changed:

    work/schnell/<us|future>/sys/{boot.bin, bi2.bin, apploader.img, main.dol}
                             files/...

    ensure_base(iso, folder)            extract the base ROM once
    apply(files, folder, game_id, name) copy the build results (dict disc path -> local file),
                                        only what differs; returns the number of copied files
    dolphin_target(folder)              what to pass to Dolphin (-e): <folder>/sys/main.dol
The ISO for the GameCube is still built the normal way.
"""
import filecmp
import os
import shutil
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcm  # noqa: E402


def _dol_size(d):
    end = 0x100
    for k in range(18):
        off, size = struct.unpack_from(">I", d, k * 4)[0], struct.unpack_from(">I", d, 0x90 + k * 4)[0]
        if size:
            end = max(end, off + size)
    return end


def ensure_base(iso, folder):
    """extract the whole ROM (system area + every file) into folder, once"""
    sysd, filesd = os.path.join(folder, "sys"), os.path.join(folder, "files")
    stamp = os.path.join(folder, "basis.txt")
    want = "%s %d %d" % (os.path.abspath(iso), os.path.getsize(iso), int(os.path.getmtime(iso)))
    if os.path.exists(stamp) and open(stamp, encoding="utf-8").read() == want:
        return False
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(sysd)
    os.makedirs(filesd)
    with open(iso, "rb") as f:
        head = f.read(0x2440)
        open(os.path.join(sysd, "boot.bin"), "wb").write(head[:0x440])
        open(os.path.join(sysd, "bi2.bin"), "wb").write(head[0x440:0x2440])
        f.seek(0x2440 + 0x14)
        size, trailer = struct.unpack(">II", f.read(8))
        f.seek(0x2440)
        open(os.path.join(sysd, "apploader.img"), "wb").write(f.read(0x20 + size + trailer))
        f.seek(0x420)
        dol_off = struct.unpack(">I", f.read(4))[0]
        f.seek(dol_off)
        dol = f.read(0x100)
        f.seek(dol_off)
        open(os.path.join(sysd, "main.dol"), "wb").write(f.read(_dol_size(dol)))
        entries = gcm.read_fst(f)
        for n, (path, off, size) in enumerate(entries, 1):
            dst = os.path.join(filesd, *path.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            f.seek(off)
            with open(dst, "wb") as g:
                left = size
                while left:
                    b = f.read(min(left, 1 << 22))
                    g.write(b)
                    left -= len(b)
            if n % 200 == 0 or n == len(entries):
                print("Schnellwechsel: Basis entpackt %d / %d" % (n, len(entries)), flush=True)
    open(stamp, "w", encoding="utf-8").write(want)
    return True


def apply(files, folder, game_id=None, game_name=None):
    """copy the replacements (disc path -> local file) into the folder, only changed ones"""
    copied = 0
    for disc, local in files.items():
        if not os.path.exists(local):
            print("Schnellwechsel: fehlt", local)
            continue
        dst = os.path.join(folder, *(disc.split("/") if disc.startswith("sys/") else ["files"] + disc.split("/")))
        if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(local) and filecmp.cmp(dst, local, shallow=False):
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(local, dst)
        copied += 1
    if game_id or game_name:                       # own game id: own saves, own HD textures in Dolphin
        bp = os.path.join(folder, "sys", "boot.bin")
        b = bytearray(open(bp, "rb").read())
        if game_id:
            b[0:6] = game_id
        if game_name:
            b[0x20:0x60] = game_name[:0x3F] + bytes(0x40 - len(game_name[:0x3F]))
        open(bp, "wb").write(b)
    print("Schnellwechsel: %d Datei(en) ausgetauscht -> %s" % (copied, folder), flush=True)
    return copied


def dolphin_target(folder):
    return os.path.join(folder, "sys", "main.dol")
