"""GameCube REL loader / relocator for static analysis.

Loads _Main.rel at a chosen virtual base, applies relocations against itself
and the main DOL (module 0), and offers helpers to read memory and disassemble.
"""
import struct

R_PPC_ADDR32, R_PPC_ADDR24, R_PPC_ADDR16, R_PPC_ADDR16_LO, R_PPC_ADDR16_HI, R_PPC_ADDR16_HA = 1, 2, 3, 4, 5, 6
R_PPC_ADDR14, R_PPC_REL24, R_PPC_REL14 = 7, 10, 11
R_DOLPHIN_NOP, R_DOLPHIN_SECTION, R_DOLPHIN_END = 201, 202, 203


class Dol:
    def __init__(self, path):
        d = open(path, "rb").read()
        self.segs = []
        for k in range(18):
            off = struct.unpack_from(">I", d, k * 4)[0]
            addr = struct.unpack_from(">I", d, 0x48 + k * 4)[0]
            size = struct.unpack_from(">I", d, 0x90 + k * 4)[0]
            if size:
                self.segs.append((addr, d[off:off + size], k < 7))
        self.bss = struct.unpack_from(">II", d, 0xD8)
        self.entry = struct.unpack_from(">I", d, 0xE0)[0]


class Rel:
    def __init__(self, path, base=0x80800000, bss_base=None):
        self.raw = bytearray(path if isinstance(path, (bytes, bytearray)) else open(path, "rb").read())
        r = self.raw
        (self.id, _, _, self.nsec, self.secinfo, self.nameoff, self.namesize, self.version,
         self.bss_size, self.reloff, self.impoff, self.impsize) = struct.unpack_from(">12I", r, 0)
        self.prolog_sec, self.epilog_sec, self.unres_sec, self.bss_sec = r[0x30:0x34]
        self.prolog, self.epilog, self.unresolved = struct.unpack_from(">3I", r, 0x34)
        self.sections = []  # (file_off, size, exec)
        for i in range(self.nsec):
            off, size = struct.unpack_from(">II", r, self.secinfo + i * 8)
            self.sections.append((off & ~1, size, bool(off & 1)))
        # Virtual layout: keep sections at base + file offset (like an in-place load)
        self.base = base
        self.addr = {}
        for i, (off, size, ex) in enumerate(self.sections):
            if off:
                self.addr[i] = base + off
        # bss after the file
        if bss_base is None:
            bss_base = (base + len(r) + 0x1F) & ~0x1F
        for i, (off, size, ex) in enumerate(self.sections):
            if off == 0 and size:
                self.addr[i] = bss_base
        self.mem = bytearray(r)
        self._relocate()

    def _relocate(self):
        r = self.raw
        self.relocs = []  # (target_addr_of_patch, type, module, sec, addend)
        for k in range(self.impsize // 8):
            mod, off = struct.unpack_from(">II", r, self.impoff + k * 8)
            p = off
            cur_sec = None
            pos = 0
            while True:
                delta, typ, sec, addend = struct.unpack_from(">HBBI", r, p)
                p += 8
                pos += delta
                if typ == R_DOLPHIN_END:
                    break
                if typ == R_DOLPHIN_SECTION:
                    cur_sec = sec
                    pos = 0
                    continue
                if typ == R_DOLPHIN_NOP:
                    continue
                where_off = self.sections[cur_sec][0] + pos
                where = self.addr[cur_sec] + pos
                if mod == 0:
                    S = addend
                elif mod == self.id:
                    S = self.addr[sec] + addend
                else:                                   # other module: unresolvable placeholder address
                    S = 0x90000000 + (mod << 20) + addend
                self.relocs.append((where, typ, mod, sec, S))
                self._apply(where_off, where, typ, S)

    def _apply(self, o, P, typ, S):
        m = self.mem
        if typ == R_PPC_ADDR32:
            struct.pack_into(">I", m, o, S & 0xFFFFFFFF)
        elif typ == R_PPC_ADDR16_LO:
            struct.pack_into(">H", m, o, S & 0xFFFF)
        elif typ == R_PPC_ADDR16_HI:
            struct.pack_into(">H", m, o, (S >> 16) & 0xFFFF)
        elif typ == R_PPC_ADDR16_HA:
            struct.pack_into(">H", m, o, ((S + 0x8000) >> 16) & 0xFFFF)
        elif typ == R_PPC_ADDR16:
            struct.pack_into(">H", m, o, S & 0xFFFF)
        elif typ == R_PPC_REL24:
            ins = struct.unpack_from(">I", m, o)[0]
            d = (S - P) & 0x3FFFFFC
            struct.pack_into(">I", m, o, (ins & 0xFC000003) | d)
        elif typ == R_PPC_REL14:
            ins = struct.unpack_from(">I", m, o)[0]
            d = (S - P) & 0xFFFC
            struct.pack_into(">I", m, o, (ins & 0xFFFF0003) | d)
        elif typ == R_PPC_ADDR24:
            ins = struct.unpack_from(">I", m, o)[0]
            struct.pack_into(">I", m, o, (ins & 0xFC000003) | (S & 0x3FFFFFC))
        else:
            raise ValueError(f"reloc type {typ}")

    # ---- helpers
    def off_of(self, addr):
        a = addr - self.base
        return a if 0 <= a < len(self.mem) else None

    def read(self, addr, n):
        o = self.off_of(addr)
        return bytes(self.mem[o:o + n])

    def u32(self, addr):
        return struct.unpack(">I", self.read(addr, 4))[0]

    def cstr(self, addr):
        o = self.off_of(addr)
        if o is None:
            return None
        e = self.mem.index(b"\0", o)
        return self.mem[o:e].decode("latin-1")

    def find(self, needle):
        res, i = [], self.mem.find(needle)
        while i != -1:
            res.append(self.base + i)
            i = self.mem.find(needle, i + 1)
        return res

    def refs_to(self, target):
        """Relocations whose resolved symbol equals target (pointer or lis/addi pair)."""
        return [(w, t) for (w, t, m, s, S) in self.relocs if S == target]

    def text_section(self):
        return [(i, self.addr[i], s) for i, (o, s, ex) in enumerate(self.sections) if ex and o]

    def disasm(self, addr, count=40):
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
        out = []
        data = self.read(addr, count * 4)
        for k in range(0, len(data) - 3, 4):           # word by word: survives Gekko-only opcodes
            ins = next(md.disasm(data[k:k + 4], addr + k), None)
            out.append(f"{addr + k:08X}: {ins.mnemonic:8s} {ins.op_str}" if ins else
                       f"{addr + k:08X}: .word    0x{data[k:k + 4].hex()}")
        return "\n".join(out)

    def func_start(self, addr):
        """Walk back to the nearest 'stwu r1,-X(r1)' (function prologue)."""
        a = addr & ~3
        while a > self.base:
            ins = self.u32(a)
            if ins >> 16 == 0x9421:
                return a
            a -= 4
        return None
