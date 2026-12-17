"""Read and rewrite the relocation tables of a GameCube REL (_Main.rel).

Allows moving a relocation from one import module to another, e.g. turning a
call from _Main.rel into one of its own functions (module 1) into a call to
our code in main.dol (module 0). The relocation data lives behind fixSize,
so it may grow without changing the module's memory layout.
"""
import struct

R_NOP, R_SECTION, R_END = 201, 202, 203


def parse(rel):
    """-> {module: [(section, offset, type, addend), ...]} in file order"""
    impoff, impsize = struct.unpack_from(">II", rel, 0x28)
    out = {}
    for k in range(impsize // 8):
        mod, off = struct.unpack_from(">II", rel, impoff + 8 * k)
        p, pos, sec, lst = off, 0, None, []
        while True:
            delta, typ, s, addend = struct.unpack_from(">HBBI", rel, p)
            p += 8
            pos += delta
            if typ == R_END:
                break
            if typ == R_SECTION:
                sec, pos = s, 0
                continue
            if typ == R_NOP:
                continue
            lst.append((sec, pos, typ, s, addend))   # s = target section
        out[mod] = lst
    return out


def _encode(entries):
    out = bytearray()
    cur, pos = None, 0
    for sec, off, typ, tsec, addend in sorted(entries, key=lambda e: (e[0], e[1])):
        if sec != cur:
            out += struct.pack(">HBBI", 0, R_SECTION, sec, 0)
            cur, pos = sec, 0
        delta = off - pos
        while delta > 0xFFFF:
            out += struct.pack(">HBBI", 0xFFFF, R_NOP, 0, 0)
            delta -= 0xFFFF
        out += struct.pack(">HBBI", delta, typ, tsec, addend)
        pos = off
    out += struct.pack(">HBBI", 0, R_END, 0, 0)
    return bytes(out)


def rebuild(rel, tables):
    """Write new relocation tables (keeps everything before relOffset)."""
    rel = bytearray(rel)
    reloff, impoff, impsize = struct.unpack_from(">III", rel, 0x24)
    mods = [struct.unpack_from(">I", rel, impoff + 8 * k)[0] for k in range(impsize // 8)]
    for m in tables:
        if m not in mods:
            raise ValueError("new import modules are not supported")
    body = bytearray(rel[:reloff])
    for k, m in enumerate(mods):
        struct.pack_into(">I", body, impoff + 8 * k + 4, len(body))
        body += _encode(tables[m])
    return bytes(body)


def section_base(rel, sec, base=0x80800000):
    secinfo = struct.unpack_from(">I", rel, 0x10)[0]
    return base + (struct.unpack_from(">I", rel, secinfo + 8 * sec)[0] & ~1)


def move_to_dol(rel, site, new_target, expect_target=None, self_id=1, base=0x80800000):
    """Redirect the REL24 relocation at code address `site` (module self -> module 0)."""
    tables = parse(rel)
    for i, (sec, off, typ, tsec, addend) in enumerate(tables[self_id]):
        if section_base(rel, sec, base) + off == site:
            if typ != 10:
                raise ValueError("not a REL24 relocation at %08X" % site)
            if expect_target is not None and section_base(rel, tsec, base) + addend != expect_target:
                raise ValueError("relocation at %08X targets something else" % site)
            del tables[self_id][i]
            tables[0].append((sec, off, typ, 0, new_target))
            return rebuild(rel, tables)
    raise ValueError("no module-internal relocation at %08X" % site)
