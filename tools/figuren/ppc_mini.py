"""Analyse-Karte: winziger PowerPC-Assembler (+ Emulator für Tests) für die eigenen REL-Haken."""
import struct
R = {"r%d" % i: i for i in range(32)}


def _s16(v):
    assert -0x8000 <= v < 0x10000, v
    return v & 0xFFFF


class Asm:
    def __init__(self):
        self.ins = []          # (art, args)
        self.marken = {}
        self.relocs = []       # (offset, typ, ziel) ziel z. B. ("A", n) / ("ext", modul, sec, add)

    def marke(self, n): self.marken[n] = 4 * len(self.ins)
    def __getattr__(self, op):
        return lambda *a: self.ins.append((op, a))

    def bauen(self):
        out = []
        for i, (op, a) in enumerate(self.ins):
            pc = 4 * i
            w = self._kodiere(op, a, pc)
            out.append(w)
        return b"".join(struct.pack(">I", w) for w in out)

    def _ziel(self, n, pc):
        return self.marken[n] - pc

    def _kodiere(self, op, a, pc):
        g = lambda x: R[x]
        if op == "li": return (14 << 26) | (g(a[0]) << 21) | _s16(a[1])
        if op == "addi": return (14 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16) | _s16(a[2])
        if op == "lis_rel":    # lis rD, ha(ziel)  -> Reloc
            self.relocs.append((pc + 2, 6, a[1])); return (15 << 26) | (g(a[0]) << 21)
        if op == "addi_rel":   # addi rD, rA, lo(ziel)
            self.relocs.append((pc + 2, 4, a[2])); return (14 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16)
        if op == "lis_hi_rel":  # lis rD, hi(ziel) (Typ 5, zu ori)
            self.relocs.append((pc + 2, 5, a[1])); return (15 << 26) | (g(a[0]) << 21)
        if op == "ori_rel":     # ori rA, rS, lo(ziel)
            self.relocs.append((pc + 2, 4, a[2])); return (24 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16)
        if op == "lhz": return (40 << 26) | (g(a[0]) << 21) | (g(a[2]) << 16) | _s16(a[1])
        if op == "stw": return (36 << 26) | (g(a[0]) << 21) | (g(a[2]) << 16) | _s16(a[1])
        if op == "mulli": return (7 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16) | _s16(a[2])
        if op == "cmpw": return (31 << 26) | (g(a[0]) << 16) | (g(a[1]) << 11)
        if op == "lwz": return (32 << 26) | (g(a[0]) << 21) | (g(a[2]) << 16) | _s16(a[1])
        if op == "lbz": return (34 << 26) | (g(a[0]) << 21) | (g(a[2]) << 16) | _s16(a[1])
        if op == "stb": return (38 << 26) | (g(a[0]) << 21) | (g(a[2]) << 16) | _s16(a[1])
        if op == "lbzx": return (31 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16) | (g(a[2]) << 11) | (87 << 1)
        if op == "add": return (31 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16) | (g(a[2]) << 11) | (266 << 1)
        if op == "subf": return (31 << 26) | (g(a[0]) << 21) | (g(a[1]) << 16) | (g(a[2]) << 11) | (40 << 1)
        if op == "or_": return (31 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (g(a[2]) << 11) | (444 << 1)
        if op == "mr": return (31 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (g(a[1]) << 11) | (444 << 1)
        if op == "lis": return (15 << 26) | (g(a[0]) << 21) | (a[1] & 0xFFFF)
        if op == "slw": return (31 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (g(a[2]) << 11) | (24 << 1)
        if op == "and_": return (31 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (g(a[2]) << 11) | (28 << 1) | 1
        if op == "ori": return (24 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (a[2] & 0xFFFF)
        if op == "andi_": return (28 << 26) | (g(a[1]) << 21) | (g(a[0]) << 16) | (a[2] & 0xFFFF)
        if op == "cmpwi": return (11 << 26) | (g(a[0]) << 16) | _s16(a[1])
        if op == "cmplwi": return (10 << 26) | (g(a[0]) << 16) | (a[1] & 0xFFFF)
        if op == "blr": return 0x4E800020
        if op == "b": return (18 << 26) | (self._ziel(a[0], pc) & 0x3FFFFFC)
        BC = {"beq": (12, 2), "bne": (4, 2), "blt": (12, 0), "bge": (4, 0), "bgt": (12, 1), "ble": (4, 1)}
        if op in BC:
            bo, bi = BC[op]; return (16 << 26) | (bo << 21) | (bi << 16) | (self._ziel(a[0], pc) & 0xFFFC)
        BCLR = {"beqlr": (12, 2), "bltlr": (12, 0), "blelr": (4, 1), "bgelr": (4, 0), "bgtlr": (12, 1)}
        if op in BCLR:
            bo, bi = BCLR[op]; return (19 << 26) | (bo << 21) | (bi << 16) | (16 << 1)
        raise ValueError(op)


def emuliere(code, basis, regs, mem, relwerte, max_schritte=5000):
    """führt code (Bytes ab basis) aus bis blr; relwerte: {offset: wert} für lis/addi-Relocs (voller Zielwert)"""
    r = [0] * 32
    for k, v in regs.items(): r[k] = v
    cr = 0; pc = 0
    s32 = lambda v: v - (1 << 32) if v & 0x80000000 else v
    for _ in range(max_schritte):
        w = struct.unpack_from(">I", code, pc)[0]; op = w >> 26
        d_, a_, b_ = (w >> 21) & 31, (w >> 16) & 31, (w >> 11) & 31
        si = struct.unpack(">h", struct.pack(">H", w & 0xFFFF))[0]; ui = w & 0xFFFF
        npc = pc + 4
        if op == 14:
            if (pc + 2) in relwerte:
                v = relwerte[pc + 2][1]; si = struct.unpack(">h", struct.pack(">H", v & 0xFFFF))[0]
            r[d_] = ((r[a_] if a_ else 0) + si) & 0xFFFFFFFF
        elif op == 15:
            typ, v = relwerte[pc + 2]
            hi = ((v + 0x8000) >> 16) & 0xFFFF if typ == 6 else (v >> 16) & 0xFFFF
            r[d_] = ((r[a_] if a_ else 0) + (hi << 16)) & 0xFFFFFFFF
        elif op == 24:
            v = relwerte[pc + 2][1] & 0xFFFF if (pc + 2) in relwerte else ui
            r[a_] = r[d_] | v
        elif op == 34: r[d_] = mem.get((r[a_] + si) & 0xFFFFFFFF, 0)
        elif op == 32:
            ad = (r[a_] + si) & 0xFFFFFFFF
            r[d_] = (mem.get(ad, 0) << 24) | (mem.get(ad + 1, 0) << 16) | (mem.get(ad + 2, 0) << 8) | mem.get(ad + 3, 0)
        elif op == 38: mem[(r[a_] + si) & 0xFFFFFFFF] = r[d_] & 0xFF
        elif op == 28:
            r[a_] = r[d_] & ui; v = s32(r[a_]); cr = 8 if v < 0 else 4 if v > 0 else 2
        elif op in (10, 11):
            x = r[a_]
            if op == 11: x, y = s32(x), si
            else: y = ui
            cr = 8 if x < y else 4 if x > y else 2
        elif op == 31:
            xo = (w >> 1) & 0x3FF
            if xo == 87: r[d_] = mem.get((r[a_] + r[b_]) & 0xFFFFFFFF, 0)
            elif xo == 266: r[d_] = (r[a_] + r[b_]) & 0xFFFFFFFF
            elif xo == 40: r[d_] = (r[b_] - r[a_]) & 0xFFFFFFFF
            elif xo == 444: r[a_] = r[d_] | r[b_]
            else: raise ValueError(hex(w))
        elif op == 18:
            off = w & 0x3FFFFFC; off = off - 0x4000000 if off & 0x2000000 else off; npc = pc + off
        elif op in (16, 19):
            bo, bi = (w >> 21) & 31, (w >> 16) & 31
            bit = (cr >> (3 - bi)) & 1
            nimm = (bo & 0x10) != 0
            ok = nimm or (bit == ((bo >> 3) & 1))
            if op == 16:
                if ok:
                    off = w & 0xFFFC; off = off - 0x10000 if off & 0x8000 else off; npc = pc + off
            else:
                if ok: return r, mem
        else:
            raise ValueError("unbekannt %08X" % w)
        pc = npc
    raise RuntimeError("Endlosschleife")
