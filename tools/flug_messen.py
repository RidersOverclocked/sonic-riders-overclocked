"""Measures the real flight over the fly ramps in a running Dolphin (user 2026-12-03: "Man sollte den ersten
Ring durch Fahren über die Rampe mittig erreichen").

    python tools/flug_messen.py <strecke> <seconds>

Records rider 1 (position player + 0x1E4, 20 times a second) while the user drives over the track's fly
ramps - a few times WITHOUT jumping. Every pass over a FLY ramp of strecken/<strecke>/route.json becomes
a height profile (distance ahead of the ramp -> height above the ramp foot). The lowest passes (no jump)
are averaged and written to strecken/flugbahn.json {"ohne_sprung": [[x, h], ...], "alle": [...]};
sunset_extras.fly_start_rings() then puts the first rings on it (rebuild the tracks).
"""
import json
import math
import os
import struct
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
POS = 0x1E4


def record(seconds):
    import dolphin_memory_engine as dme
    from dolphin_cheat_air import MEM1, MEM1_SIZE, find_players
    dme.hook()
    if not dme.is_hooked():
        sys.exit("Dolphin nicht gefunden")
    base = None
    rows, t0 = [], time.time()
    while time.time() - t0 < seconds:
        if base is None:
            base = find_players(dme.read_bytes(MEM1, MEM1_SIZE))
            if base is None:
                time.sleep(0.5)
                continue
            print("Aufzeichnung läuft – jetzt über die Flugrampen fahren (ohne Sprung)", flush=True)
        rows.append(struct.unpack(">3f", dme.read_bytes(base + POS, 12)))
        time.sleep(0.05)
    return np.array(rows)


def profiles(track_pos, route):
    sc = route.get("scale", 7)
    out = []
    for r in route.get("ramps", []):
        if r.get("type") != "FLY":
            continue
        p = np.array(r["p"], float) / sc
        h = math.radians(r["heading"])
        f = np.array([math.sin(h), 0.0, math.cos(h)])
        s = np.array([f[2], 0.0, -f[0]])
        rel = track_pos - p
        along, side = rel @ f, rel @ s
        k = 0
        while k < len(track_pos):
            if abs(along[k]) < 4 and abs(side[k]) < 10:            # rider at the ramp
                j = k
                prof = []
                while j < len(track_pos) and -5 <= along[j] <= 90 and abs(side[j]) < 30:
                    prof.append((float(along[j]), float(rel[j][1])))
                    j += 1
                if len(prof) > 8 and prof[-1][0] > 50:
                    out.append(prof)
                k = j + 1
            else:
                k += 1
    return out


def main(track, seconds):
    route = json.load(open(os.path.join(ROOT, "strecken", track, "route.json")))
    pos = record(seconds)
    profs = profiles(pos, route)
    if not profs:
        sys.exit("keine Rampenüberfahrt erkannt")
    xs = np.arange(0, 71, 2.0)
    curves = [np.interp(xs, [q[0] for q in pr], [q[1] for q in pr]) for pr in profs]
    peaks = [c.max() for c in curves]
    for i, (c, pk) in enumerate(zip(curves, peaks)):
        print("Überfahrt %d: Höhe bei 29/46/60 = %.1f / %.1f / %.1f, Gipfel %.1f" % (i + 1, *np.interp([29, 46, 60], xs, c), pk))
    low = [c for c, pk in zip(curves, peaks) if pk <= min(peaks) + 3]      # the passes without a jump
    mean = np.mean(low, axis=0)
    out = os.path.join(ROOT, "strecken", "flugbahn.json")
    json.dump({"ohne_sprung": [[float(x), round(float(h), 2)] for x, h in zip(xs, mean)],
               "alle": [[[float(x), round(float(h), 2)] for x, h in zip(xs, c)] for c in curves],
               "strecke": track}, open(out, "w", encoding="utf-8"), indent=0)
    print("ohne Sprung (%d Überfahrten): Ringe bei 29/46/60 auf %.1f / %.1f / %.1f -> %s"
          % (len(low), *np.interp([29, 46, 60], xs, mean), out))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 90)
