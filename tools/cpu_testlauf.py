"""CPU test run (BOOST part 2, user 2026-12-09): every chosen slot is raced once by CPU riders only, as fast as
Dolphin can, and every rider is watched for problems.

    python tools/cpu_testlauf.py --plaetze 2-3,8-5 [--runden 3] [--fahrer 8] [--future] [--max 360]
    python tools/cpu_testlauf.py --alle                # every occupied slot of strecken/zielplaetze.json

How (measured 2026-12-09 in the test Dolphin, US build):
- quick start like tools/schnellstart.py; right before the start (after the intro, which sets it itself - 2026-12-18:
  written too early only rider 1 drove) InGamePlayerCount (DOL 0x8021B8C0) = number of riders and the
  lap count in ruleSettings (bits 0-6, = scene pointer G - 4). The race start resets aiControl (+0xBC), so it is set
  to 1 for every rider right after loading. Rider 1 is NOT marked as finished.
- race end: gs8Game_GoalUserNum (riders + 0x9574) >= 1 = rider 1 crossed the goal (with all riders CPU, playerType
  +0xBD = 1 since 2026-12-18, it stays 0: rider 1's lap byte +0x102A > laps instead); then the next slot starts
  directly (the quick start also works from the results screen).
- Dolphin runs with unlimited speed (-C Dolphin.Core.EmulationSpeed=0, ~7x on the test PC) and an emulated
  controller on port 1 (without a controller the game resets to the title after ~65 s).
Times are race time in seconds (game frames / 60), positions Riders units (= route.json points / scale).

Checks per rider: absturz (game reset the rider, state Death), unter_boden (well below the lowest floor of the
track), haengt (hardly moving for 4 s), abseits (far from the course line for 3 s), runde_kurz / runde_lang (lap far
below / above the median of all laps), nicht_im_ziel (rider 1 not finished in --max seconds), and per run
eingefroren (game counter stops) / dolphin_absturz (process gone; Dolphin is restarted, the run goes on).

Writes strecken/<track>/testfahrten/<date_time>_cpu.json (shown by the Strecken-Editor under "Testfahrten",
rider 1 at top level like a normal test drive, all riders under "fahrer") and work/cpu_testlauf/letzter.json
(summary for BOOST). work/cpu_testlauf.stop ends the run after the current slot.
"""
import argparse
import datetime
import json
import os
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dolphin_steuerung as ds  # noqa: E402
import schnellstart as ss  # noqa: E402

ROOT = ds.ROOT
OUT = os.path.join(ROOT, "work", "cpu_testlauf")
STOP = os.path.join(ROOT, "work", "cpu_testlauf.stop")
PLAYER_COUNT = 0x8021B8C0
GAMECNT = 0x8021BB64
STRIDE = 0x1080
GOAL_USER = 0x9574
FPS = 60.0
DEATH, FALL, STARTLINE = 3, 7, 1
GETROFFEN = 22                   # rider state: hit by an attack (Windfall P52 14.12.: Wave in 21 next to Jet)
FIGUREN = ["Sonic", "Tails", "Knuckles", "Amy", "Jet", "Storm", "Wave", "Eggman"]

ART_TEXT = {"absturz": "Absturz (vom Spiel zurückgesetzt)", "unter_boden": "Unter dem Boden",
            "haengt": "Hängt fest", "abseits": "Weit weg von der Kurslinie", "runde_kurz": "Runde auffällig kurz",
            "runde_lang": "Runde auffällig lang", "nicht_im_ziel": "Nicht ins Ziel gekommen",
            "eingefroren": "Spiel eingefroren", "dolphin_absturz": "Dolphin abgestürzt",
            "laden": "Strecke lädt nicht"}


def log(*a):
    print(*a, flush=True)


# ------------------------------------------------------------------ track data (lowest floor, course line)
def streckendaten(ordner):
    """{'boden_min', 'linie' (N x 3 array)} in Riders units, missing parts None"""
    import numpy as np
    d = {"boden_min": None, "linie": None}
    if not ordner:
        return d
    base = os.path.join(ROOT, "strecken", ordner)
    try:
        r = json.load(open(os.path.join(base, "route.json"), encoding="utf-8"))
        sc = float(r["scale"])
        pts = [q["p"] for q in r.get("points", [])]
        if len(pts) >= 2:
            d["linie"] = np.array(pts, float) / sc
        import streckenpruefung as sp
        k = sp.Kol.__new__(sp.Kol)
        if os.path.isfile(os.path.join(base, "spielkollision.bin")):
            k.__init__(ordner, sc)
        else:
            k._aus_level(ordner, sc)
        if len(k.boden):
            d["boden_min"] = float(k.boden[:, :, 1].min())
    except Exception as e:
        log("  (Streckendaten unvollständig: %s)" % e)
    return d


def abstand_zur_linie(linie, p):
    """distance of p to the course polyline (closed)"""
    import numpy as np
    a = linie
    b = np.roll(linie, -1, axis=0)
    ab = b - a
    t = np.clip(((p - a) * ab).sum(1) / np.maximum((ab * ab).sum(1), 1e-9), 0, 1)
    q = a + ab * t[:, None]
    return float(np.sqrt(((q - p) ** 2).sum(1)).min())


# ------------------------------------------------------------------ one race
class Fahrer:
    def __init__(self, nr, figur):
        self.nr, self.figur = nr, figur
        self.punkte, self.ereignisse, self.runden = [], [], []
        self.lap, self.lap_t = None, None
        self.state = None
        self.unter = False
        self.halt_p, self.halt_t, self.haengt = None, None, False
        self.ab_t, self.abseits = None, False
        self.letzter_punkt = -1.0

    def ereignis(self, art, t, p, info=""):
        e = {"art": art, "t": round(t, 2), "p": [round(v, 1) for v in p], "fahrer": self.nr,
             "info": (FIGUREN[self.figur] if self.figur < len(FIGUREN) else "Fahrer %d" % (self.nr + 1))
             + (": " + info if info else "")}
        self.ereignisse.append(e)


def rennen(dme, A, platz, sd, n_fahrer, max_s, ist_laeuft, runden=None):
    """watch one race until rider 1 finishes; returns (riders, end reason, race seconds). With every rider a CPU
    (playerType 1, 2026-12-18) gs8Game_GoalUserNum stays 0 -> rider 1's lap byte above `runden` is the goal too."""
    R = A["riders"]
    for i in range(n_fahrer):
        dme.write_bytes(R + i * STRIDE + ss.AI_OFF, b"\x01")
        dme.write_bytes(R + i * STRIDE + ss.TYPE_OFF, b"\x01")    # CPU, not a human player (2026-12-18)
    import numpy as np
    linie = sd["linie"]
    boden_min = sd["boden_min"]
    fs = []
    for i in range(n_fahrer):
        fs.append(Fahrer(i, dme.read_bytes(R + i * STRIDE + 0xBA, 1)[0]))
    c0 = struct.unpack(">I", dme.read_bytes(GAMECNT, 4))[0]
    letzter_c, letzte_aenderung = c0, time.time()
    t = 0.0
    while True:
        if not ist_laeuft():
            return fs, "dolphin_absturz", t
        try:
            blk = dme.read_bytes(R, STRIDE * n_fahrer)
            c = struct.unpack(">I", dme.read_bytes(GAMECNT, 4))[0]
            goal = struct.unpack(">b", dme.read_bytes(R + GOAL_USER, 1))[0]
        except Exception:
            if not ist_laeuft():
                return fs, "dolphin_absturz", t
            raise
        if c != letzter_c:
            letzter_c, letzte_aenderung = c, time.time()
        elif time.time() - letzte_aenderung > 10:
            return fs, "eingefroren", t
        t = (c - c0) / FPS
        for f in fs:
            o = f.nr * STRIDE
            x, y, z = struct.unpack_from(">3f", blk, o + 0x1E4)
            sp = struct.unpack_from(">f", blk, o + 0xAAC)[0]
            st, lap = blk[o + 0x1034], blk[o + 0x102A]
            p = (x, y, z)
            if t - f.letzter_punkt >= 0.1:
                f.punkte.append([round(t, 2), round(x, 1), round(y, 1), round(z, 1), round(sp, 3), st, lap])
                f.letzter_punkt = t
            if st == DEATH and f.state != DEATH:
                f.ereignis("absturz", t, p)
            f.state = st
            if boden_min is not None:
                if y < boden_min - 60 and not f.unter:
                    f.unter = True
                    f.ereignis("unter_boden", t, p, "%d unter dem tiefsten Boden" % round(boden_min - y))
                elif y > boden_min:
                    f.unter = False
            if f.lap is None or (f.lap == 0 and lap == 1):          # start line crossed: lap 1 begins
                f.lap, f.lap_t = lap, t
            elif lap > f.lap:                                        # only a new highest lap counts (backwards
                if lap == f.lap + 1:                                 # over the line and back is no lap)
                    f.runden.append(round(t - f.lap_t, 2))
                f.lap, f.lap_t = lap, t
            if st == STARTLINE or t < 3 or st == GETROFFEN:     # 14.12.: hit by another rider's attack (state
                f.halt_p, f.halt_t = None, None                  # 22, attacker in 21) stands ~3-4 s: no track fault
                continue
            if f.halt_p is None or sum((a - b) ** 2 for a, b in zip(p, f.halt_p)) > 15 ** 2:
                f.halt_p, f.halt_t, f.haengt = p, t, False
            elif t - f.halt_t > 4 and not f.haengt:
                f.haengt = True
                f.ereignis("haengt", t, p, "%.0f s kaum bewegt" % (t - f.halt_t))
            if linie is not None:
                d = abstand_zur_linie(linie, np.array(p))
                if d > 150:
                    if f.ab_t is None:
                        f.ab_t = t
                    elif t - f.ab_t > 3 and not f.abseits:
                        f.abseits = True
                        f.ereignis("abseits", t, p, "%d von der Linie" % round(d))
                else:
                    f.ab_t, f.abseits = None, False
        if goal >= 1 or (runden and blk[0x102A] > runden):
            p1 = fs[0]
            if p1.lap_t is not None and len(p1.runden) < p1.lap and not (runden and len(p1.runden) >= runden):
                # the goal frame comes before the lap byte (with the lap byte as goal the last lap is counted)
                p1.runden.append(round(t - p1.lap_t, 2))
            return fs, "ziel", t
        if t > max_s:
            return fs, "nicht_im_ziel", t
        time.sleep(0.005)


def rundenpruefung(fs):
    """lap times far from the median of all riders' laps"""
    alle = sorted(r for f in fs for r in f.runden)
    if len(alle) < 3:
        return
    med = alle[len(alle) // 2]
    for f in fs:
        for i, r in enumerate(f.runden):
            if r < 0.6 * med or r > 1.7 * med:
                art = "runde_kurz" if r < med else "runde_lang"
                # position at the end of that lap: the point closest in time
                t_end = None
                laps = [q for q in f.punkte if q[6] == i + 2]
                q = laps[0] if laps else (f.punkte[-1] if f.punkte else [0, 0, 0, 0])
                t_end = q[0]
                f.ereignis(art, t_end, q[1:4], "Runde %d: %.1f s (Mittel %.1f s)" % (i + 1, r, med))


def gruppieren(alle_e, radius=80.0):
    """same kind of error at the same spot (any rider, repeated) = one entry with a count, for the BOOST list"""
    gruppen = []
    for e in alle_e:
        for g in gruppen:
            if g["art"] == e["art"] and sum((a - b) ** 2 for a, b in zip(g["p"], e["p"])) <= radius ** 2:
                g["anzahl"] += 1
                g["fahrer_set"].add(e["fahrer"])
                break
        else:
            gruppen.append(dict(e, anzahl=1, fahrer_set={e["fahrer"]}))
    out = []
    for g in gruppen:
        fs = g.pop("fahrer_set")
        if g["anzahl"] > 1:
            g["info"] = "%d× an dieser Stelle, %d Fahrer (zuerst %s)" % (g["anzahl"], len(fs), g["info"])
        out.append(g)
    return out


def speichern(ordner, platz, stage, variante, fs, ende, dauer, runden_soll):
    jetzt = datetime.datetime.now()
    stamp = jetzt.strftime("%Y-%m-%d_%H-%M-%S")
    p1 = fs[0]
    alle_e = sorted((e for f in fs for e in f.ereignisse), key=lambda e: e["t"])
    doc = {"version": 2, "art": "cpu", "strecke": ordner, "platz": platz, "stage": stage, "variante": variante,
           "start": jetzt.isoformat(timespec="seconds"), "einheit": "riders", "runden_soll": runden_soll, "ende": ende, "dauer": round(dauer, 2),
           "punkte": p1.punkte, "ereignisse": alle_e, "runden": p1.runden, "pausen": 0,
           "fahrer": [{"nr": f.nr, "figur": f.figur, "name": FIGUREN[f.figur] if f.figur < len(FIGUREN) else "",
                       "punkte": f.punkte, "runden": f.runden} for f in fs]}
    if ordner:
        d = os.path.join(ROOT, "strecken", ordner, "testfahrten")
    else:
        d = os.path.join(ROOT, "strecken", "testfahrten", "stage_%d" % stage)
    os.makedirs(d, exist_ok=True)
    f = os.path.join(d, stamp + "_cpu.json")
    json.dump(doc, open(f, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    return os.path.relpath(f, ROOT).replace("\\", "/"), alle_e


# ------------------------------------------------------------------ main
def fremde_dolphins():
    """PIDs of running Dolphin processes BOOST did not start itself (laptop 24.12.: the memory engine looks for the
    process by name only and may pick another Dolphin -> "not hooked")"""
    import csv
    import subprocess
    name = os.path.basename(ds.projconf.get("dolphin", "") or "") or "Dolphin.exe"
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq %s" % name, "/FO", "CSV", "/NH"], capture_output=True,
                             creationflags=0x08000000, timeout=15).stdout.decode("latin-1")   # console code page: only the PIDs matter
    except (OSError, subprocess.SubprocessError):
        return []
    eigen = ds._eigene_pid()
    pids = [int(z[1]) for z in csv.reader(out.splitlines()) if len(z) > 1 and z[1].isdigit()]
    return [p for p in pids if p != eigen]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plaetze", default="")
    ap.add_argument("--alle", action="store_true")
    ap.add_argument("--runden", type=int, default=3)
    ap.add_argument("--fahrer", type=int, default=8)
    ap.add_argument("--max", type=float, default=360.0)
    ap.add_argument("--future", action="store_true")
    a = ap.parse_args()
    import zielplaetze
    from testfahrt import track_of
    belegt = zielplaetze.load()["plaetze"]
    plaetze = [p for p in a.plaetze.split(",") if p]
    if a.alle:
        plaetze = sorted(k for k, v in belegt.items() if v.get("strecke"))
    if not plaetze:
        log("Keine Strecke gewählt.")
        return 1
    n_fahrer = max(1, min(8, a.fahrer))
    runden = max(1, min(9, a.runden))
    if os.path.exists(STOP):
        os.remove(STOP)
    os.makedirs(OUT, exist_ok=True)
    base = "future" if a.future else "us"
    dol = os.path.join(ROOT, "work", "schnell", base, "sys", "main.dol")
    if not os.path.isfile(dol):
        log("Fehler: Noch kein Schnellwechsel gebaut – erst „⚡ Schnellwechsel %s“." % base.upper())
        return 1
    extra = ("-C", "Dolphin.Core.SIDevice0=6", "-C", "Dolphin.Core.EmulationSpeed=0")
    import dolphin_memory_engine as dme

    def dolphin_neu():
        try:
            ds.stoppen()
        except ds.DolphinFehler:
            pass
        ds.starten(dol, extra=extra)
        try:
            dme.un_hook()
        except Exception:
            pass

    _jetzt = datetime.datetime.now()
    stamp = _jetzt.strftime("%Y-%m-%d_%H-%M-%S")       # file name only; "start" like testfahrt.py (ISO, 2026-12-09)
    gesamt = {"start": _jetzt.isoformat(timespec="seconds"), "basis": base, "runden": runden, "fahrer": n_fahrer, "plaetze": plaetze,
              "ergebnisse": [], "fertig": False}

    def sichern():
        for name in ("letzter.json", stamp + ".json"):
            json.dump(gesamt, open(os.path.join(OUT, name), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    log("CPU-Testlauf: %d Strecke(n), %d Fahrer, %d Runde(n), Tempo unbegrenzt" % (len(plaetze), n_fahrer, runden))
    fremd = fremde_dolphins()
    if fremd:
        log("Fehler: Es läuft schon ein anderes Dolphin (PID %s). Bitte dieses Dolphin schließen und den Testlauf neu "
            "starten – sonst findet der Testlauf das Spiel im Test-Dolphin nicht." % ", ".join(map(str, fremd)))
        return 1
    try:
        dolphin_neu()
    except ds.DolphinFehler as e:
        log("Fehler: %s" % e)
        return 1
    sichern()
    for nr, platz in enumerate(plaetze, 1):
        if os.path.exists(STOP):
            log("Abgebrochen.")
            break
        stage, variante = ss.stage_und_variante(platz)
        ordner, _ = track_of(stage, variante)
        name = (belegt.get(platz) or {}).get("name") or ordner or platz
        log("[%d/%d] %s – %s" % (nr, len(plaetze), platz, name))
        erg = {"platz": platz, "strecke": ordner, "name": name}
        t_start = time.time()
        try:
            if not ds.laeuft():
                dolphin_neu()
            A0 = None                                 # laptop 24.12. ("not hooked"): hook and game code first, then write
            for _ in range(90):                       # first start: wait until the game code is loaded
                if not dme.is_hooked():
                    dme.hook()
                A0 = ss.adressen(dme) if dme.is_hooked() else None
                if A0:
                    break
                time.sleep(1)
            if not A0:
                raise ss.SchnellstartFehler("Keine Verbindung zum Spiel im Test-Dolphin (90 s gewartet)." if not dme.is_hooked()
                                            else "Das Spiel ist nicht bereit.")
            dme.write_bytes(PLAYER_COUNT, struct.pack(">I", n_fahrer))
            rs = A0["G"] - 4
            v = struct.unpack(">I", dme.read_bytes(rs, 4))[0]
            dme.write_bytes(rs, struct.pack(">I", (v & ~0x7F) | runden | (1 << 21)))
            A = None
            for versuch in range(3):                  # right after booting, the intro can switch scenes in between
                try:
                    A = ss.starten(platz, dme=dme, warten=90, fahrer=n_fahrer, runden=runden)
                    break
                except ss.SchnellstartFehler as e:
                    if versuch == 2 or not ds.laeuft():
                        raise
                    log("  Start nicht übernommen, neuer Versuch …")
            sd = streckendaten(ordner)
            fs, ende, dauer = rennen(dme, A, platz, sd, n_fahrer, a.max, ds.laeuft, runden)
        except (ds.DolphinFehler, ss.SchnellstartFehler, RuntimeError, OSError) as e:
            laeuft = ds.laeuft()
            erg.update(ende="dolphin_absturz" if not laeuft else "laden", fehler={"dolphin_absturz" if not laeuft
                                                                                  else "laden": 1},
                       meldung=str(e), echt_s=round(time.time() - t_start, 1))
            log("  Fehler: %s" % e)
            gesamt["ergebnisse"].append(erg)
            sichern()
            try:
                dolphin_neu()
            except ds.DolphinFehler as e2:
                log("  Dolphin startet nicht neu: %s" % e2)
                break
            continue
        rundenpruefung(fs)
        if ende in ("nicht_im_ziel", "eingefroren", "dolphin_absturz"):
            p = fs[0].punkte[-1][1:4] if fs[0].punkte else [0, 0, 0]
            fs[0].ereignis(ende, dauer, p, "nach %.0f s Rennzeit" % dauer)
        datei, alle_e = speichern(ordner, platz, stage, variante, fs, ende, dauer, runden)
        gruppen = gruppieren(alle_e)
        zaehl = {}
        for e in gruppen:
            zaehl[e["art"]] = zaehl.get(e["art"], 0) + 1
        erg.update(ende=ende, dauer=round(dauer, 1), echt_s=round(time.time() - t_start, 1), runden_p1=fs[0].runden,
                   fehler=zaehl, datei=datei,
                   liste=[{k: e[k] for k in ("art", "t", "p", "fahrer", "info", "anzahl")} for e in gruppen][:200])
        gesamt["ergebnisse"].append(erg)
        sichern()
        log("  %s nach %.0f s Rennzeit (%.0f s echt) · %s" % (
            {"ziel": "Im Ziel", "nicht_im_ziel": "NICHT im Ziel", "eingefroren": "EINGEFROREN",
             "dolphin_absturz": "DOLPHIN ABGESTÜRZT"}.get(ende, ende), dauer, time.time() - t_start,
            ", ".join("%s %d" % (ART_TEXT.get(k, k), n) for k, n in sorted(zaehl.items())) or "keine Fehler"))
        if ende in ("eingefroren", "dolphin_absturz"):
            try:
                dolphin_neu()
            except ds.DolphinFehler as e2:
                log("  Dolphin startet nicht neu: %s" % e2)
                break
    gesamt["fertig"] = True
    sichern()
    try:
        log("Test-Dolphin: %s" % ds.stoppen())
    except ds.DolphinFehler as e:
        log("Test-Dolphin: %s" % e)
    log("Fertig. Ergebnis: work/cpu_testlauf/%s.json" % stamp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
