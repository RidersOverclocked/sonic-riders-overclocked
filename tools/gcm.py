"""Minimal GameCube ISO (GCM) file system tool.

Usage:
  python gcm.py list    <iso>
  python gcm.py extract <iso> <outdir>
"""
import os
import struct
import sys


def read_fst(f):
    f.seek(0x424)
    fst_off, fst_size = struct.unpack(">II", f.read(8))
    f.seek(fst_off)
    fst = f.read(fst_size)
    n = struct.unpack_from(">I", fst, 8)[0]
    str_base = n * 12

    def name(off):
        end = fst.index(b"\0", str_base + off)
        return fst[str_base + off:end].decode("shift_jis", "replace")

    entries = []  # (path, offset, size)
    stack = [("", n)]  # (dir path, end index)
    i = 1
    while i < n:
        while stack and i >= stack[-1][1]:
            stack.pop()
        flags_name, a, b = struct.unpack_from(">III", fst, i * 12)
        is_dir = flags_name >> 24
        nm = name(flags_name & 0xFFFFFF)
        path = stack[-1][0] + "/" + nm if stack[-1][0] else nm
        if is_dir:
            stack.append((path, b))
        else:
            entries.append((path, a, b))
        i += 1
    return entries


def patch(iso_in, iso_out, replacements, align=0x8000):
    """Copy iso_in to iso_out and replace files (dict iso_path -> local file).

    A file is written in place if it fits before the next file; otherwise it is
    moved into the largest free gap of the disc and the FST entry is updated.
    """
    import shutil
    if os.path.abspath(iso_in) != os.path.abspath(iso_out):
        shutil.copyfile(iso_in, iso_out)
    with open(iso_out, "r+b") as f:
        f.seek(0x424)
        fst_off, fst_size = struct.unpack(">II", f.read(8))
        f.seek(fst_off)
        fst = bytearray(f.read(fst_size))
        entries = read_fst(f)
        f.seek(0, 2)
        disc_end = f.tell()
        # map path -> fst index
        n = struct.unpack_from(">I", fst, 8)[0]
        idx_by_off = {}
        for i in range(1, n):
            fl, a, b = struct.unpack_from(">III", fst, i * 12)
            if not (fl >> 24):
                idx_by_off.setdefault((a, b), i)
        by_path = {p.lower(): (o, s) for p, o, s in entries}
        # occupancy: one interval per file / system area, updated with every write; free space is
        # always computed from it. (2026-12-02: the old separate gap list + "next original file"
        # check let files be written over newly placed ones - 10 songs overlapped, "Changing
        # Seasons" hung after ~30 s.)
        occ = {("orig", p.lower()): (o, o + s) for p, o, s in entries}
        occ[("sys",)] = (0, fst_off + fst_size)
        f.seek(0x420)
        dol0 = struct.unpack(">I", f.read(4))[0]
        f.seek(dol0)
        dh = f.read(0x100)                             # DOL header: 18 section offsets, 18 sizes
        offs, sizes = struct.unpack_from(">18I", dh, 0), struct.unpack_from(">18I", dh, 0x90)
        occ[("dol",)] = (dol0, dol0 + max(max(o + s for o, s in zip(offs, sizes) if s), 0x100))

        def free_gaps():
            out, cur = [], 0
            for a, b in sorted(v for v in occ.values() if v[1] > v[0]):
                if a > cur:
                    out.append((cur, a))
                cur = max(cur, b)
            out.append((cur, max(disc_end, cur)))
            return out

        def next_start(o, key):
            return min([v[0] for k, v in occ.items() if k != key and v[0] > o] + [disc_end])

        def allocate(size, key):
            nonlocal disc_end
            occ.pop(key, None)
            best = None
            for a, b in free_gaps():
                start = (a + align - 1) // align * align
                if start + size <= b and (best is None or b - a > best[1]):
                    best = (start, b - a)
            if best is not None:
                start = best[0]
            else:
                # No gap big enough: append past the end of the disc
                # (oversized ISOs work in Dolphin and on Swiss).
                start = (max([disc_end] + [v[1] for v in occ.values()]) + align - 1) // align * align
                disc_end = max(disc_end, start + size)
            occ[key] = (start, start + size)
            return start

        new_files = []  # (name, offset, size)

        def grow(path):                 # replaced file is smaller than the original: first
            p = path.lower()
            return 0 if p in by_path and os.path.getsize(replacements[path]) <= by_path[p][1] else 1
        for iso_path in sorted(replacements, key=grow):
            local = replacements[iso_path]
            data = open(local, "rb").read()
            if iso_path == "sys/main.dol":
                f.seek(0x420)
                dol_off = struct.unpack(">I", f.read(4))[0]
                room = next_start(dol_off, ("dol",)) if dol_off >= fst_off + fst_size else fst_off
                if dol_off + len(data) <= room:
                    new_off = dol_off
                    occ[("dol",)] = (dol_off, dol_off + len(data))
                else:
                    new_off = allocate(len(data), ("dol",))
                f.seek(new_off)
                f.write(data)
                f.seek(0x420)
                f.write(struct.pack(">I", new_off))
                print(f"main.dol: {len(data)} bytes @ 0x{new_off:X}" + (" (moved)" if new_off != dol_off else ""))
                continue
            if iso_path.lower() not in by_path:
                if "/" in iso_path:
                    raise SystemExit(f"adding files in subfolders is not supported: {iso_path}")
                new_off = allocate(len(data), ("new", iso_path.lower()))
                f.seek(new_off)
                f.write(data)
                new_files.append((iso_path, new_off, len(data)))
                print(f"{iso_path}: new file, {len(data)} bytes @ 0x{new_off:X}")
                continue
            o, s = by_path[iso_path.lower()]
            key = ("orig", iso_path.lower())
            nxt = next_start(o, key)                       # next file actually placed after it
            fi = idx_by_off[(o, s)]
            if len(data) <= nxt - o:
                new_off = o
                occ[key] = (o, o + len(data))              # the rest of the old place is free now
            else:
                new_off = allocate(len(data), key)         # old place is free now
            f.seek(new_off)
            f.write(data)
            struct.pack_into(">II", fst, fi * 12 + 4, new_off, len(data))
            print(f"{iso_path}: {s} -> {len(data)} bytes @ 0x{new_off:X}"
                  + (" (moved)" if new_off != o else ""))

        if new_files:
            fst_old = fst
            fst = _rebuild_fst_with_new_root_files(fst_old, new_files)
            occ[("sys",)] = (0, fst_off)                   # header part; the FST gets its own interval
            room = next_start(fst_off, ("fst",)) - fst_off
            if len(fst) > room:
                # keep the FST at its place (2026-12-14, Future: an FST appended as the last bytes of the
                # file was not read by Dolphin / cubeboot): move the small files right behind it elsewhere
                occ[("fst",)] = (fst_off, fst_off + len(fst))
                moved, plan = 0, []
                def next_other():                           # next placed file, planned ones not counted
                    return min([v[0] for k, v in occ.items() if k != ("fst",) and k[0] != "platz" and v[0] > fst_off]
                               + [disc_end])
                while next_other() - fst_off < len(fst):
                    nxt = next_other()
                    key = next((k for k, v in occ.items() if k != ("fst",) and k[0] != "platz" and v[0] == nxt), None)
                    a, b = occ[key] if key else (0, 0)
                    if not key or key[0] != "orig" or moved + (b - a) > 0x100000:
                        plan = None
                        break
                    moved += b - a
                    plan.append(key)
                    occ.pop(key)
                    occ[("platz", key)] = (a, b)             # keep the old place reserved until all are planned
                if plan:
                    n_old = struct.unpack_from(">I", fst_old, 8)[0]
                    for key in plan:
                        a, b = occ.pop(("platz", key))
                        f.seek(a)
                        data = f.read(b - a)
                        new_off = allocate(len(data), key)
                        f.seek(new_off)
                        f.write(data)
                        fi = next(i for i in range(1, n_old) if not fst_old[i * 12]
                                  and struct.unpack_from(">I", fst_old, i * 12 + 4)[0] == a)
                        struct.pack_into(">I", fst_old, fi * 12 + 4, new_off)
                        print(f"{key[1]}: {b - a} bytes @ 0x{a:X} -> 0x{new_off:X} (Platz für die FST)")
                    fst = _rebuild_fst_with_new_root_files(fst_old, new_files)
                else:                                       # emergency: append (padded below)
                    for k in [k for k in occ if k[0] == "platz"]:
                        occ[k[1]] = occ.pop(k)
                    occ.pop(("fst",))
                    fst_off = allocate(len(fst), ("fst",))
            else:
                occ[("fst",)] = (fst_off, fst_off + len(fst))
            new_max = max(len(fst), fst_max(f))
            f.seek(0x424)
            f.write(struct.pack(">III", fst_off, len(fst), new_max))
            print(f"FST rebuilt: {len(fst)} bytes @ 0x{fst_off:X}")
        f.seek(fst_off)
        f.write(fst)
        f.seek(0, 2)                                   # whole 0x8000 blocks: reads are rounded up (Dolphin
        end = f.tell()                                 # aborts a read past the end of the file)
        f.write(b"\0" * ((-end) % 0x8000))


def fst_max(f):
    f.seek(0x42C)
    return struct.unpack(">I", f.read(4))[0]


def _rebuild_fst_with_new_root_files(fst, new_files):
    n = struct.unpack_from(">I", fst, 8)[0]
    str_base = n * 12
    if any(fst[i * 12] for i in range(1, n)):
        # FST with directories (e.g. SR Future): keep every entry and the string table as they are and
        # append the new files after the last entry - every directory ends at or before the old count,
        # so entries behind it belong to the root (whose count is the total)
        strings = bytearray(fst[str_base:])
        out = bytearray(fst[:str_base])
        for name, o, s in new_files:
            out += struct.pack(">III", len(strings), o, s)
            strings += name.encode("shift_jis") + bytes(1)
        struct.pack_into(">I", out, 8, n + len(new_files))
        return bytes(out + strings)
    names, entries = [], []
    for i in range(1, n):
        fl, a, b = struct.unpack_from(">III", fst, i * 12)
        off = fl & 0xFFFFFF
        names.append(fst[str_base + off:fst.index(b"\0", str_base + off)])
        entries.append((a, b))
    for name, o, s in new_files:
        names.append(name.encode("shift_jis"))
        entries.append((o, s))
    total = len(entries) + 1
    out = bytearray(struct.pack(">III", 0x01000000, 0, total))
    strings = bytearray()
    for name, (a, b) in zip(names, entries):
        out += struct.pack(">III", len(strings), a, b)
        strings += name + b"\0"
    return bytes(out + strings)


def main():
    cmd, iso = sys.argv[1], sys.argv[2]
    if cmd == "patch":
        # python gcm.py patch <iso_in> <iso_out> name=localfile ...
        reps = dict(a.split("=", 1) for a in sys.argv[4:])
        patch(iso, sys.argv[3], reps)
        return
    with open(iso, "rb") as f:
        entries = read_fst(f)
        if cmd == "list":
            for p, o, s in entries:
                print(f"{o:10X} {s:10d}  {p}")
        elif cmd == "extract":
            out = sys.argv[3]
            for p, o, s in entries:
                dst = os.path.join(out, "files", *p.split("/"))
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                f.seek(o)
                with open(dst, "wb") as g:
                    remaining = s
                    while remaining:
                        chunk = f.read(min(remaining, 1 << 20))
                        g.write(chunk)
                        remaining -= len(chunk)
            # system files
            sysdir = os.path.join(out, "sys")
            os.makedirs(sysdir, exist_ok=True)
            f.seek(0)
            hdr = f.read(0x2440)
            open(os.path.join(sysdir, "boot.bin"), "wb").write(hdr[:0x440])
            open(os.path.join(sysdir, "bi2.bin"), "wb").write(hdr[0x440:0x2440])
            dol_off = struct.unpack_from(">I", hdr, 0x420)[0]
            f.seek(dol_off)
            dh = f.read(0x100)
            dol_size = 0
            for k in range(18):
                off = struct.unpack_from(">I", dh, k * 4)[0]
                sz = struct.unpack_from(">I", dh, 0x90 + k * 4)[0]
                dol_size = max(dol_size, off + sz)
            f.seek(dol_off)
            open(os.path.join(sysdir, "main.dol"), "wb").write(f.read(dol_size))
            print(f"extracted {len(entries)} files to {out}")


if __name__ == "__main__":
    main()
