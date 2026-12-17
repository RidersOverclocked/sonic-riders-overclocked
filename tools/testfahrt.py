"""Test drive recorder (BOOST Phase 4, user 2026-12-06: "um leichter Probleme in Strecken erkennen zu können").

  python tools/testfahrt.py                  # record every race in the running Dolphin until Ctrl+C
  python tools/testfahrt.py --strecke NAME   # force the track folder (otherwise found from stage + variant)
  python tools/testfahrt.py --messen         # measurement drive: raw values as CSV (work/testfahrt_messung.csv)

Reads rider 1 twenty times a second with dolphin-memory-engine and writes one file per race to
strecken/<track>/testfahrten/<date_time>.json (unknown track: testfahrten/stage_<n>/):
  {"version": 1, "strecke", "platz", "stage", "variante", "start", "einheit": "riders",
   "punkte": [[t, x, y, z, speed, state, lap], ...]      t = seconds of race time (pauses removed)
   "ereignisse": [{"art", "t", "p": [x, y, z], "info"}],
   "runden": [seconds per lap], "pausen": n}
Event kinds: absturz (state Death), fall_lang (falling > 2.5 s), grind_start/grind_ende, absprung,
landung, flug_start/flug_ende, anprall (speed lost > 45 % in 0.2 s), haengt (stuck > 3 s),
teleport (position jump), pause (Start pressed = marker for the error list), runde (lap done).
Coordinates are Riders units: the Strecken-Editor multiplies by route.scale.

Memory (USA, from the TE decomp include/riders/player.hpp, asm/sbss.s, asm/_Main/bss.s; checked
2026-12-06 against our own hooks): rider stride 0x1080, x/y/z +0x1E4, speed f32 +0xAAC, air +0x984,
rings +0xB98, lap u8 +0x102A, gimmick +0x1032, state u8 +0x1034 (PlayerState), previous +0x1035;
gu32GameCnt 0x8021BB64, gu32Game_PauseFlag 0x8021BB88; CurrentStage = players + 0x9568 (REL bss),
gu32Game_IsUraStage + 0x956C. Mod: VAR_VARIANT (patches_us) 0 = original, 1/2/3 = nX/nY/nZ.
"""
import argparse
import datetime
import glob
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(__file__))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MEM1, MEM1_SIZE = 0x80000000, 0x01800000
STRIDE = 0x1080
GAMECNT, PAUSE = 0x8021BB64, 0x8021BB88
STAGE_OFF, URA_OFF = 0x9568, 0x956C
HZ = 20

# PlayerState (TE decomp)
DEATH, RETIRE, CRUISE, JUMP, FALL = 3, 4, 5, 6, 7
RAMPS = (8, 9, 0xA, 0xB, 0xC)
TURB = (0xD, 0xE, 0x10)
GRIND, FLY, RUN, STARTLINE, SHOCK = 0x12, 0x13, 0x19, 1, 0x1A
AIRBORNE = (JUMP, FALL) + RAMPS + (0xD, 0xE)
STATE_NAMES = {0: "QTE", 1: "Startlinie", 2: "?", 3: "Tod", 4: "Aufgabe", 5: "Fahren", 6: "Sprung", 7: "Fallen",
               8: "Rampe vorwärts", 9: "Rampe rückwärts", 0xA: "Trick?", 0xB: "Halfpipe", 0xC: "Rampe manuell",
               0xD: "Turbulenz-Trick", 0xE: "Turbulenz-Trick 2", 0xF: "Zusammenstoß", 0x10: "Turbulenz",
               0x11: "QTE2", 0x12: "Grind", 0x13: "Flug", 0x15: "Angriff", 0x16: "Angegriffen", 0x17: "Betäubt",
               0x19: "Rennen zu Fuß", 0x1A: "Startschock", 0x1B: "?"}


def _variant_addr():
    try:
        import patches_us
        return patches_us.VAR_VARIANT
    except Exception:
        return None


def track_of(stage, variant):
    """(track folder or None, slot key) for CurrentStage + VAR_VARIANT"""
    import zielplaetze
    if not 1 <= stage <= 16:
        return None, None
    region = stage if stage <= 8 else stage - 8
    var = (2 if stage > 8 else 1) if not variant else 2 + variant
    key = "%d-%d" % (region, var)
    p = zielplaetze.load()["plaetze"].get(key) or {}
    if p.get("strecke"):
        return p["strecke"], key
    if var <= 2:
        hit = glob.glob(os.path.join(ROOT, "strecken", "original_%02d_*" % stage))
        if hit:
            return os.path.basename(hit[0]), key
    return None, key


class Game:
    def __init__(self, dme):
        self.dme = dme
        self.players = None
        self.var_addr = _variant_addr()

    def hook(self):
        if not self.dme.is_hooked():
            self.dme.hook()
        return self.dme.is_hooked()

    def find(self):
        from dolphin_cheat_air import find_players
        try:
            self.players = find_players(self.dme.read_bytes(MEM1, MEM1_SIZE))
        except Exception:
            self.players = None
        return self.players

    def u32(self, a):
        return struct.unpack(">I", self.dme.read_bytes(a, 4))[0]

    def sample(self):
        """dict of rider 1 or None"""
        p = self.players
        if p is None:
            return None
        b = self.dme.read_bytes(p, STRIDE)
        g = self.dme.read_bytes(GAMECNT, 0x28)
        st = self.dme.read_bytes(p + STAGE_OFF, 8)
        var = self.u32(self.var_addr) if self.var_addr else 0
        x, y, z = struct.unpack_from(">3f", b, 0x1E4)
        return {
            "x": x, "y": y, "z": z,
            "speed": struct.unpack_from(">f", b, 0xAAC)[0],
            "air": struct.unpack_from(">i", b, 0x984)[0],
            "rings": struct.unpack_from(">I", b, 0xB98)[0],
            "lap": b[0x102A], "gimmick": b[0x1032], "state": b[0x1034], "prev": b[0x1035],
            "cnt": struct.unpack_from(">I", g, 0)[0], "pause": struct.unpack_from(">I", g, PAUSE - GAMECNT)[0],
            "stage": struct.unpack_from(">I", st, 0)[0], "ura": struct.unpack_from(">I", st, 4)[0],
            "variant": var if var < 8 else 0,
        }


class Run:
    """one race: samples -> points, events, lap times"""

    def __init__(self, s, strecke=None):
        self.stage, self.variant = s["stage"], s["variant"]
        self.strecke, self.platz = (strecke, None) if strecke else track_of(self.stage, self.variant)
        self.start = datetime.datetime.now()
        self.points, self.events, self.laps = [], [], []
        self.t = 0.0                   # race seconds without pauses
        self.last = None
        self.lap_t0 = None
        self.pauses = 0
        self.fall_t0 = None
        self.slow_t0 = None
        self.hist = []                 # (t, speed) of the last 0.3 s
        self.takeoff = None            # (t, event) of the last take-off
        self.dirty = False

    def ev(self, art, s, info=None):
        e = {"art": art, "t": round(self.t, 2), "p": [round(s["x"], 2), round(s["y"], 2), round(s["z"], 2)]}
        if info is not None:
            e["info"] = info
        self.events.append(e)
        self.dirty = True
        print("  %7.2f s  %-12s %s" % (self.t, art, "" if info is None else info), flush=True)

    def add(self, s):
        last = self.last
        if s["pause"]:
            if last and not last["pause"]:
                self.pauses += 1
                self.ev("pause", s, "Markierung %d" % self.pauses)
            self.last = s
            return
        if last is not None and not last["pause"]:
            d = (s["cnt"] - last["cnt"]) / 60.0
            self.t += d if 0 <= d < 2 else 1.0 / HZ
        st, ps = s["state"], (last["state"] if last else s["state"])
        if last is not None and st != ps:
            if st == DEATH:
                self.ev("absturz", s, STATE_NAMES.get(ps, ps))
            if st == GRIND:
                self.ev("grind_start", s)
            if ps == GRIND:
                self.ev("grind_ende", s)
            if st == FLY:
                self.ev("flug_start", s)
            if ps == FLY:
                self.ev("flug_ende", s)
            if st in (JUMP,) + RAMPS and ps not in AIRBORNE:
                self.ev("absprung", s, STATE_NAMES.get(st, st))
                self.takeoff = (self.t, self.events[-1])
            if st in (CRUISE, RUN) and ps in AIRBORNE:
                air = self.t - self.takeoff[0] if self.takeoff else 0.0
                self.ev("landung", s, "%.1f s Luft" % air)
                self.events[-1]["luft"] = round(air, 2)
                if self.takeoff:                         # editor: short hops are hidden
                    self.takeoff[1]["luft"] = round(air, 2)
                self.takeoff = None
        # falling for long
        if st == FALL:
            if self.fall_t0 is None:
                self.fall_t0 = (self.t, s)
            elif self.fall_t0[0] >= 0 and self.t - self.fall_t0[0] > 2.5:
                self.ev("fall_lang", self.fall_t0[1], "%.1f s" % (self.t - self.fall_t0[0]))
                self.fall_t0 = (-1.0, s)
        else:
            self.fall_t0 = None
        # wall hit: big speed loss within 0.2 s while driving
        self.hist = [(t, v) for t, v in self.hist if self.t - t <= 0.2] + [(self.t, s["speed"])]
        top = max(v for _t, v in self.hist)
        if st == CRUISE and top > 0.3 and s["speed"] < 0.55 * top and not any(
                e["art"] == "anprall" and self.t - e["t"] < 1.0 for e in self.events[-3:]):
            self.ev("anprall", s, "%.0f %%" % (100 * (1 - s["speed"] / top)))
            self.hist = []
        # stuck
        if st in (CRUISE, RUN) and s["speed"] < 0.05 and s["lap"] >= 1:
            if self.slow_t0 is None:
                self.slow_t0 = (self.t, s)
            elif self.slow_t0[0] >= 0 and self.t - self.slow_t0[0] > 3:
                self.ev("haengt", self.slow_t0[1], "%.0f s" % (self.t - self.slow_t0[0]))
                self.slow_t0 = (-1.0, s)
        else:
            self.slow_t0 = None
        # teleport (not in rides / gimmicks)
        if last is not None and not s["gimmick"] and st != DEATH and ps != DEATH:
            jump = ((s["x"] - last["x"]) ** 2 + (s["y"] - last["y"]) ** 2 + (s["z"] - last["z"]) ** 2) ** 0.5
            if jump > 60:
                self.ev("teleport", s, "%.0f" % jump)
        # laps
        if last is not None and s["lap"] != last["lap"]:
            if self.lap_t0 is not None and s["lap"] > last["lap"]:
                self.laps.append(round(self.t - self.lap_t0, 2))
                self.ev("runde", s, "Runde %d: %.2f s" % (last["lap"], self.laps[-1]))
            elif s["lap"] > last["lap"] and last["lap"] >= 1:
                self.ev("runde", s, "Runde %d (Teilrunde, nicht gezählt)" % last["lap"])
            self.lap_t0 = self.t if s["lap"] > last["lap"] else None
        # a recording that starts in the middle of a lap does not time that lap (lap_t0 stays None)
        self.points.append([round(self.t, 2), round(s["x"], 2), round(s["y"], 2), round(s["z"], 2),
                            round(s["speed"], 4), st, s["lap"]])
        self.dirty = True
        self.last = s

    def path(self):
        stamp = self.start.strftime("%Y-%m-%d_%H-%M-%S")
        if self.strecke and os.path.isdir(os.path.join(ROOT, "strecken", self.strecke)):
            d = os.path.join(ROOT, "strecken", self.strecke, "testfahrten")
        else:
            d = os.path.join(ROOT, "testfahrten", "stage_%d%s" % (self.stage, "" if not self.variant else "XYZ"[self.variant - 1]))
        return os.path.join(d, stamp + ".json")

    def save(self, final=False):
        if not self.dirty or len(self.points) < HZ * 2:
            return None
        p = self.path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        data = {"version": 1, "strecke": self.strecke, "platz": self.platz, "stage": self.stage,
                "variante": self.variant, "start": self.start.isoformat(timespec="seconds"), "einheit": "riders",
                "fertig": final, "runden": self.laps, "pausen": self.pauses, "dauer": round(self.t, 2),
                "ereignisse": self.events, "punkte": self.points}
        tmp = p + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, separators=(",", ":"))
        os.replace(tmp, p)
        self.dirty = False
        return p


STOP_FILE = os.path.join(ROOT, "work", "testfahrt.stop")    # BOOST: "Aufzeichnung beenden"
CURRENT = {"run": None}


def record(game, strecke=None):
    if os.path.exists(STOP_FILE):
        os.remove(STOP_FILE)
    run, idle_since, last_cnt, last_find, last_save, gone = None, None, None, 0.0, time.time(), None
    print("Warte auf ein Rennen in Dolphin … (Strg+C beendet)", flush=True)
    while True:
        time.sleep(1.0 / HZ)
        CURRENT["run"] = run
        if os.path.exists(STOP_FILE):
            os.remove(STOP_FILE)
            raise KeyboardInterrupt
        if not game.hook():
            if run is not None:                              # Dolphin closed during a race
                fin(run)
                run, game.players = None, None
            gone = gone or time.time()
            if time.time() - gone > 120:                     # no Dolphin for 2 minutes -> end (BOOST job)
                print("Dolphin nicht mehr gefunden – Aufzeichnung beendet.", flush=True)
                return
            time.sleep(1)
            continue
        gone = None
        if game.players is None:
            if time.time() - last_find > 2:
                last_find = time.time()
                if game.find():
                    print("Rennen gefunden (Fahrerdaten @ %08X)" % game.players, flush=True)
            continue
        try:
            s = game.sample()
        except Exception:
            game.players = None
            continue
        if s is None:
            continue
        active = s["state"] not in (0, STARTLINE) or s["lap"] >= 1
        new = run is None or s["stage"] != run.stage or s["variant"] != run.variant or (
            run.last is not None and s["state"] == STARTLINE and run.last["state"] != STARTLINE)
        if new and run is not None:
            fin(run)
            run = None
        if run is None:
            if not active or not 1 <= s["stage"] <= 16:
                continue
            run = Run(s, strecke)
            print("Aufzeichnung: Stage %d%s -> %s" % (run.stage, "" if not run.variant else "XYZ"[run.variant - 1],
                                                    run.strecke or "(unbekannte Strecke)"), flush=True)
        # race standing still (menu, results) for 10 s without pause -> end of the run
        if s["cnt"] == last_cnt and not s["pause"]:
            idle_since = idle_since or time.time()
            if time.time() - idle_since > 10:
                fin(run)
                run, game.players = None, None
                continue
        else:
            idle_since = None
        last_cnt = s["cnt"]
        if s["cnt"] == (run.last or {}).get("cnt") and not s["pause"]:
            continue
        run.add(s)
        if time.time() - last_save > 5:
            run.save()
            last_save = time.time()


def fin(run):
    p = run.save(final=True)
    if p:
        print("Gespeichert: %s (%d Punkte, %d Ereignisse, Runden %s)" % (
            os.path.relpath(p, ROOT), len(run.points), len(run.events), run.laps), flush=True)


def measure(game):
    """raw values for checking the offsets; prints every state / lap / pause change"""
    out = os.path.join(ROOT, "work", "testfahrt_messung.csv")
    keys = ["zeit", "cnt", "pause", "stage", "ura", "variant", "state", "prev", "lap", "gimmick", "speed", "air", "rings", "x", "y", "z"]
    last = None
    print("Messfahrt: schreibe %s (Strg+C beendet)" % out, flush=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(";".join(keys) + "\n")
        t0 = time.time()
        while True:
            time.sleep(1.0 / HZ)
            if not game.hook():
                continue
            if game.players is None:
                if game.find():
                    print("Fahrerdaten @ %08X" % game.players, flush=True)
                else:
                    time.sleep(1)
                continue
            s = game.sample()
            s["zeit"] = round(time.time() - t0, 2)
            f.write(";".join(str(round(s[k], 3) if isinstance(s[k], float) else s[k]) for k in keys) + "\n")
            f.flush()
            if last is None or any(s[k] != last[k] for k in ("state", "lap", "pause", "stage", "variant", "gimmick")):
                print("%7.2f  Zustand %02X %-16s Runde %d  Pause %d  Stage %d/%d Var %d  Gimmick %d  Tempo %.3f  cnt %d" % (
                    s["zeit"], s["state"], STATE_NAMES.get(s["state"], "?"), s["lap"], s["pause"], s["stage"], s["ura"],
                    s["variant"], s["gimmick"], s["speed"], s["cnt"]), flush=True)
            last = s


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--strecke")
    ap.add_argument("--messen", action="store_true")
    a = ap.parse_args()
    try:
        import dolphin_memory_engine as dme
    except ImportError:
        sys.exit("dolphin-memory-engine fehlt: pip install dolphin-memory-engine")
    game = Game(dme)
    try:
        measure(game) if a.messen else record(game, a.strecke)
    except KeyboardInterrupt:
        if CURRENT["run"] is not None:
            fin(CURRENT["run"])
        print("Beendet.", flush=True)


if __name__ == "__main__":
    main()
