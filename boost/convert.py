"""BOOST: ROM -> project assets.

    python boost/convert.py <rom.iso> [--nur-entpacken] [--stufen 1,2,...]

1. Extract every file of the ROM to rom/<us|future>/files (skipped if already there).
2. Import the 16 original race tracks into strecken/original_<nn>_<name> (map, textures,
   course line, layout objects, grind rails, sky) - the editor can open them.
3. Riders model + texture library (strecken/_riders): objects, gears, effects.
4. Rebuild the library catalogue (strecken/bibliothek_viewer.json) for the Bibliothek / Baukasten.
Everything stays local; nothing of it is meant for publishing.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)          # also right inside BOOST.exe: run as <project>/boost/convert.py
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, TOOLS)
import gcm  # noqa: E402

BASES = {"GXEE8P": "us", "FUTURE": "future"}


def step(title):
    print("\n=== %s ===" % title, flush=True)


def extract(rom, out):
    with open(rom, "rb") as f:
        entries = gcm.read_fst(f)
        todo = [e for e in entries if not (os.path.exists(os.path.join(out, *e[0].split("/")))
                                          and os.path.getsize(os.path.join(out, *e[0].split("/"))) == e[2])]
        if not todo:
            print("alle %d Dateien schon entpackt" % len(entries), flush=True)
            return
        import fortschritt
        z = fortschritt.Zaehler("Entpacken", sum(e[2] for e in todo) >> 20, "MB")
        mb = 0
        for n, (path, off, size) in enumerate(todo, 1):
            d = os.path.join(out, *path.split("/"))
            os.makedirs(os.path.dirname(d), exist_ok=True)
            f.seek(off)
            with open(d, "wb") as g:
                left = size
                while left:
                    b = f.read(min(left, 1 << 22))
                    g.write(b)
                    left -= len(b)
            mb += size
            z.weiter(auf=mb >> 20, zusatz="%d / %d Dateien" % (n, len(todo)))
        z.fertig("%d Dateien" % len(todo))


def extract_sys(rom, sysdir):
    """boot.bin, bi2.bin, main.dol (the ISO build patches the DOL)"""
    import struct
    os.makedirs(sysdir, exist_ok=True)
    with open(rom, "rb") as f:
        hdr = f.read(0x2440)
        open(os.path.join(sysdir, "boot.bin"), "wb").write(hdr[:0x440])
        open(os.path.join(sysdir, "bi2.bin"), "wb").write(hdr[0x440:0x2440])
        dol_off = struct.unpack_from(">I", hdr, 0x420)[0]
        f.seek(dol_off)
        dh = f.read(0x100)
        size = max(struct.unpack_from(">I", dh, k * 4)[0] + struct.unpack_from(">I", dh, 0x90 + k * 4)[0] for k in range(18))
        f.seek(dol_off)
        open(os.path.join(sysdir, "main.dol"), "wb").write(f.read(size))


def run(args, env):
    cmd = [sys.executable, "--run"] + args if getattr(sys, "frozen", False) else [sys.executable] + args
    import fortschritt                  # child lines go on, and silence > 15 s shows "läuft noch" (laptop test 13.12.)
    p = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace")
    for zeile in fortschritt.mit_lebenszeichen(p.stdout, p):
        print(zeile.rstrip("\n"), flush=True)
    if p.wait():
        raise SystemExit("Schritt fehlgeschlagen: %s" % " ".join(args))


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    rom = sys.argv[1]
    with open(rom, "rb") as f:
        gid = f.read(6).decode("latin-1", "replace")
    kind = BASES.get(gid)
    if not kind:
        raise SystemExit("%s: Spiel-ID %s wird nicht unterstützt (nur Sonic Riders US GXEE8P oder Future)." % (rom, gid))
    if kind == "us":                     # ID + checksum: a mod with the same ID (e.g. Riders DX) is no base
        import spiele
        _sha1, original = spiele.pruefung(rom, step)
        if not original and not spiele.redump_status()["da"]:
            raise SystemExit("%s: Diese Disc ist nicht die geprüfte Fassung „Sonic Riders (USA)“. Ist sie trotzdem ein unverändertes "
                             "Original (andere Pressung), erkennt BOOST das mit der Disc-Liste von Redump: auf %s das "
                             "GameCube-Datfile herunterladen und unter „Bibliothek“ mit „Disc-Liste laden …“ wählen. Mods wie "
                             "Riders DX gehen als Grundlage nicht." % (os.path.basename(rom), spiele.REDUMP_SEITE))
        if not original:
            raise SystemExit("%s: Spiel-ID %s, aber die Prüfsumme gehört zu keiner Original-Disc (Redump) - vermutlich "
                             "eine Mod wie Riders DX. Als Grundlage wird die unveränderte US-Disc gebraucht." % (rom, gid))
        step("Original-Disc erkannt: %s" % original)
    t0 = time.time()
    # US: extracted_us/ (files + sys) - the folder the ISO build and the track tools read
    out = os.path.join(ROOT, "extracted_us", "files") if kind == "us" else os.path.join(ROOT, "rom", kind, "files")
    step("1/4 ROM entpacken (%s) -> %s" % (gid, os.path.relpath(out, ROOT)))
    extract(rom, out)
    extract_sys(rom, os.path.join(os.path.dirname(out), "sys"))
    if "--nur-entpacken" in sys.argv:
        return
    env = dict(os.environ, BOOST_ROM_FILES=out, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    stages = []
    if "--stufen" in sys.argv:
        stages = sys.argv[sys.argv.index("--stufen") + 1].split(",")
    step("2/4 Originalstrecken importieren")
    run([os.path.join(TOOLS, "import_riders.py")] + stages, env)
    step("3/4 Riders-Bibliothek (Modelle, Texturen)")
    run([os.path.join(TOOLS, "model_library.py"), "riders"], env)
    step("4/4 Bibliothekskatalog")
    run([os.path.join(TOOLS, "library_index.py")], env)
    if kind == "us" and not stages:                 # plan 9 (13.12.): originals are edited as copies, made once
        step("Originalstrecken als bearbeitbare Kopien anlegen")
        run([os.path.join(TOOLS, "bauanleitung.py"), "kopien"], env)
    print("\nfertig in %.0f s" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    main()
