"""Cheat for a running Dolphin: infinite air (dolphin-memory-engine).

  python tools/dolphin_cheat_air.py          # rider 1 (the human player)
  python tools/dolphin_cheat_air.py --all    # all riders

Keeps the current air (player + 0x984) at the maximum of the current level
(player + 0x8F8 + level * 0x38, level = byte player + 0x102E). Riders are 0x1080 bytes apart.
The address of gsPlayer is found in the running game code (AirGauge_Task), so it works
whatever address the game module was loaded to. Ctrl+C stops it.
"""
import struct
import sys
import time

import dolphin_memory_engine as dme

MEM1, MEM1_SIZE = 0x80000000, 0x01800000
STRIDE, AIR, MAX_AIR, LEVEL = 0x1080, 0x984, 0x8F8, 0x102E
# AirGauge_Task: addi r26,r1,0x10 / lis r3,0x1062 / addi r6,r1,0x20 / mr r5,r26 / addi r4,r3,0x4dd3 / lwz r3,0x968(r7)
PATTERN = bytes.fromhex("3B410010 3C601062 38C10020 7F45D378 38834DD3 80670968".replace(" ", ""))


def find_players(ram):
    o = ram.find(PATTERN)
    if o < 0:
        return None
    hi = lo = None
    for back in range(4, 0x60, 4):                   # lis r5,hi ... addi r5,r5,lo before the pattern
        w = struct.unpack_from(">I", ram, o - back)[0]
        if w >> 16 == 0x38A5 and lo is None:
            lo = w & 0xFFFF
        if w >> 16 == 0x3CA0 and hi is None:
            hi = w & 0xFFFF
    if hi is None or lo is None:
        return None
    return ((hi << 16) + (lo - 0x10000 if lo >= 0x8000 else lo)) & 0xFFFFFFFF


def main():
    dme.hook()
    if not dme.is_hooked():
        sys.exit("Dolphin nicht gefunden: Spiel starten, dann erneut ausführen.")
    base = find_players(dme.read_bytes(MEM1, MEM1_SIZE))
    if base is None:
        sys.exit("Spielercode nicht gefunden (Rennen schon geladen?)")
    riders = range(8) if "--all" in sys.argv else range(1)
    print(f"gsPlayer @ {base:08X}; unendlich Luft für {'alle Fahrer' if len(riders) > 1 else 'Fahrer 1'} (Strg+C beendet)")
    shown = 0
    try:
        while True:
            for r in riders:
                p = base + STRIDE * r
                lvl = dme.read_byte(p + LEVEL)
                if lvl > 2:
                    continue
                mx = dme.read_word(p + MAX_AIR + lvl * 0x38)
                if 0 < mx < 10_000_000:
                    cur = dme.read_word(p + AIR)
                    if cur != mx:
                        dme.write_word(p + AIR, mx)
                    if r == 0 and time.time() - shown > 2:
                        print(f"Fahrer 1: Stufe {lvl + 1}, Luft {cur} -> {mx}", flush=True)
                        shown = time.time()
            time.sleep(0.01)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
