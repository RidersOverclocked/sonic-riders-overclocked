"""Future build only: Riders Future loads a second Gecko list at runtime from the disc file `codes`.
Its code no. 796 (C2 hook at US-REL 0x8083E2A8, stage loading) loads `CMN1` and `<region>CMN` on every race;
for our variant archives (`1X`, `4Y`, `7Z` ...) the region archive 1CMN/4CMN/7CMN breaks the start (speed inf,
pos NaN). This tool copies the list from the Future base ISO and appends an exception to code 796: if the second
character of the stage archive name is X, Y or Z, `<region>CMN` is not loaded (CMN1 still is). Future's own
tracks and all other codes stay as they are. The expected form of the code is checked; anything else stops the build.

    python tools/future_codes.py [base.iso] [out]
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gcm  # noqa: E402

HOOK = 0x00439FA8           # runtime address bits of code 796 (US-REL 0x8083E2A8)
OLD_LINES = 43              # 0x158 bytes of code in the original


def _walk(W):
    """offsets (word index) of every code in a Gecko list, header skipped"""
    i, out = 2, []
    while i < len(W) - 1:
        a, b = W[i], W[i + 1]
        t = a >> 24
        out.append(i)
        if a == 0xF0000000:
            break
        if t in (0xC2, 0xC3):
            i += 2 + 2 * b
        elif t in (0x06, 0x07):
            i += 2 + (b + 7) // 8 * 2
        elif t in (0x08, 0x09):
            i += 4
        else:
            i += 2
    return out


def patch(data):
    W = list(struct.unpack(">%dI" % (len(data) // 4), data))
    if W[:2] != [0x00D0C0DE, 0x00D0C0DE]:
        raise ValueError("Future-Codeliste: unbekannter Kopf")
    hits = [i for i in _walk(W) if W[i] >> 24 == 0xC2 and W[i] & 0x01FFFFFF == HOOK]
    if len(hits) != 1:
        raise ValueError("Future-Codeliste: Code für 0x8083E2A8 nicht genau einmal gefunden (%d)" % len(hits))
    at = hits[0]
    n = W[at + 1]
    asm = W[at + 2:at + 2 + 2 * n]
    if n != OLD_LINES or asm[0xE4 // 4] != 0x48000009 or asm[0x150 // 4] != 0x60000000 or asm[-1] != 0 \
            or asm[0x90 // 4] != 0x38610118:
        raise ValueError("Future-Codeliste: Code für 0x8083E2A8 hat eine andere Form als erwartet "
                         "(neue Future-Version?) - Ausnahme nicht eingebaut")

    def b(fr, to, link=0):
        return 0x48000000 | ((to - fr) & 0x03FFFFFC) | link
    T = 0x154
    tail = [0x88C10119,                      # lbz r6,0x119(r1)  second character of the archive name
            0x2C060058, None,                # cmpwi r6,'X' ; beq skip
            0x2C060059, None,                # 'Y'
            0x2C06005A, None,                # 'Z'
            b(T + 28, 0xEC, 1),              # bl  load <region>CMN (original routine)
            b(T + 32, 0x144)]                # b   epilogue
    skip = T + 4 * len(tail)
    for i in (2, 4, 6):
        tail[i] = 0x41820000 | ((skip - (T + 4 * i)) & 0xFFFC)
    tail.append(b(skip, 0x144))              # skip: b epilogue
    end = T + 4 * len(tail)
    new = asm[:0x150 // 4] + [b(0x150, end)] + tail + [0x60000000]
    new[0xE4 // 4] = b(0xE4, T)
    if len(new) % 2 == 0:
        new.append(0x60000000)
    new.append(0)
    W[at + 1] = len(new) // 2
    W[at + 2:at + 2 + 2 * n] = new
    return struct.pack(">%dI" % len(W), *W)


def build(base_iso, out):
    with open(base_iso, "rb") as f:
        ent = {p: (o, s) for p, o, s in gcm.read_fst(f)}
        if "codes" not in ent:
            raise ValueError("Future-Basis ohne Datei 'codes' - ist das wirklich Riders Future?")
        o, s = ent["codes"]
        f.seek(o)
        data = f.read(s)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as g:
        g.write(patch(data))
    return out


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    iso = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ROM_FUTURE")
    print(build(iso, sys.argv[2] if len(sys.argv) > 2 else os.path.join(root, "work", "future", "codes")))
