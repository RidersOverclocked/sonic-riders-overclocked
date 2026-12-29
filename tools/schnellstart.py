"""Quick start of a single track in the test Dolphin (user 2026-12-09, part 1b): no menus, no savestates.

How (found 2026-12-09 in the US _Main.rel, static addresses; tried live with Moonlit Canyon):
- the game changes scenes through a pointer G (static 0x809D937C, +4 / +8 arguments): 0x80837A38(func, a, b,
  c) stores it, the switcher 0x808375B4 sees G != 0 on the next frame, re-inits the whole task system
  (0x800E2844), starts task G and clears it.
- Free race from the menu (TitleSequence 0x80915158): CurrentGameMode = 700, then 0x80837A38(0x8083D4C0, 0,
  0, 0); 0x8083D4C0 starts the race task of the current mode on CurrentStage.
So BOOST writes CurrentStage, the variant (VAR_VARIANT / VAR_MENU of patches_us: 0 = original, 1-3 =
nX/nY/nZ), CurrentGameMode = 700 and finally G = 0x8083D4C0 (runtime address) with dolphin-memory-engine.

Runtime addresses differ per build: the REL text offset is found from a 16-byte code pattern of 0x80837A38,
G from its own lis/addi pair, the riders from tools/dolphin_cheat_air.find_players (CurrentGameMode /
ModeDetail / CurrentStage = riders + 0x9560 / 0x9564 / 0x9568, TE decomp order).

    python tools/schnellstart.py 2-3          # start slot 2-3 in the running test Dolphin
"""
import struct
import sys
import time
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

MEM1, MEM1_SIZE = 0x80000000, 0x01800000
S_SETNEXT = 0x80837A38            # static REL addresses (US)
S_PATTERN = 0x80837A4C            # 16 bytes without relocations
S_GLOAD = 0x80837A40              # lis r7 / (addi r8 at +8) -> G
S_RACESTART = 0x8083D4C0
FREE_RACE = 700
MODE_OFF, DETAIL_OFF, STAGE_OFF = 0x9560, 0x9564, 0x9568
AI_OFF, TYPE_OFF, STRIDE = 0xBC, 0xBD, 0x1080
# InGamePlayerCount (DOL bss). The intro sets it itself (2026-12-18: a CPU test written right after loading the
# code got 1 rider - riders 2-8 stayed at (0,0,0)), so it is written right before the race start below.
PLAYER_COUNT = 0x8021B8C0


class SchnellstartFehler(Exception):
    pass


def _u32(dme, a):
    return struct.unpack(">I", dme.read_bytes(a, 4))[0]


def _w32(dme, a, v):
    dme.write_bytes(a, struct.pack(">I", v & 0xFFFFFFFF))


def adressen(dme):
    """runtime addresses {delta, G, start, riders} or None while the game is not ready"""
    import rel
    from dolphin_cheat_air import find_players
    R = rel.Rel(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "extracted_us", "files", "_Main.rel"))
    ram = dme.read_bytes(MEM1, MEM1_SIZE)
    i = ram.find(bytes(R.read(S_PATTERN, 16)))
    if i < 0:
        return None
    delta = MEM1 + i - S_PATTERN
    a = S_GLOAD + delta
    hi = (_u32(dme, a) & 0xFFFF) << 16
    lo = _u32(dme, a + 8) & 0xFFFF
    g = (hi + (lo - 0x10000 if lo & 0x8000 else lo)) & 0xFFFFFFFF
    riders = find_players(ram)
    if not riders:
        return None
    return {"delta": delta, "G": g, "start": S_RACESTART + delta, "riders": riders}


def stage_und_variante(platz):
    """'2-3' -> (CurrentStage, variant): variant 1 = stage n, 2 = stage n+8, 3.. = nX/nY/nZ (zielplaetze)"""
    region, var = (int(x) for x in platz.split("-"))
    if not (1 <= region <= 8 and 1 <= var <= 5):
        raise SchnellstartFehler("Unbekannter Platz %s (Region 1–8, Variante 1–5)." % platz)
    if var <= 2:
        return region + 8 * (var - 1), 0
    return region, var - 2


def starten(platz, dme=None, warten=60.0, mensch=False, fahrer=None, runden=None):
    """switch the running test Dolphin to slot `platz` (free race). Waits until the game is far enough
    (code loaded, intro or title running). mensch=True: rider 1 is driven by the player, otherwise the
    CPU drives it (like in the intro demo). fahrer: number of riders (InGamePlayerCount), runden: lap count -
    both written right before the start, after the intro had its turn. With fahrer every CPU rider also gets
    playerType +0xBD = 1 after loading (else slots 1-4 count as human players, 2026-12-16 Metal City)."""
    import patches_us
    if dme is None:
        import dolphin_memory_engine as dme
    stage, variante = stage_und_variante(platz)
    t0 = time.time()
    A = None
    # Future (2026-12-14): its own Mode Select keeps CurrentGameMode at 0 -> accept 0 there, but only once the
    # game code has been found for 10 s in a row (0 is also the value while booting)
    modi = (0, 1, 2000, FREE_RACE) if getattr(patches_us, "FUTURE_LAYOUT", False) else (1, 2000, FREE_RACE)
    seit = None
    while time.time() - t0 < warten:
        if not dme.is_hooked():
            dme.hook()
        if dme.is_hooked():
            try:
                A = adressen(dme)
            except Exception:
                A = None
            seit = (seit or time.time()) if A else None
            if A and _u32(dme, A["G"]) == 0:
                m = _u32(dme, A["riders"] + MODE_OFF)
                if m in modi and (m != 0 or time.time() - seit >= 10):
                    break
        A = None
        time.sleep(1.0)
    if not A:
        raise SchnellstartFehler("Das Spiel ist nicht bereit (Dolphin läuft nicht oder das Spiel ist noch nicht "
                                 "geladen).")
    R = A["riders"]
    if fahrer:
        _w32(dme, PLAYER_COUNT, fahrer)
    if runden:
        rs = A["G"] - 4                     # ruleSettings: laps in bits 0-6, bit 21 as the menu sets it
        _w32(dme, rs, (_u32(dme, rs) & ~0x7F) | runden | (1 << 21))
    _w32(dme, patches_us.VAR_VARIANT, variante)
    _w32(dme, patches_us.VAR_MENU, variante)
    _w32(dme, R + STAGE_OFF, stage)
    _w32(dme, R + MODE_OFF, FREE_RACE)
    _w32(dme, A["G"] + 4, 0)
    _w32(dme, A["G"] + 8, 0)
    _w32(dme, A["G"], A["start"])
    # wait for the race to be set up, then hand rider 1 to the player if wanted
    t1 = time.time()
    while time.time() - t1 < 30:
        time.sleep(0.5)
        if _u32(dme, A["G"]) == 0 and FREE_RACE + 2 <= _u32(dme, R + DETAIL_OFF) <= FREE_RACE + 3:   # 0x2C0 = finished
            if mensch:
                dme.write_bytes(R + AI_OFF, b"\x00")
            for i in range(fahrer or 0):
                if not (mensch and i == 0):
                    dme.write_bytes(R + i * STRIDE + TYPE_OFF, b"\x01")
            return A
    raise SchnellstartFehler("Das Rennen wurde nicht geladen (nach 30 Sekunden noch nicht bereit).")


def boost_auftrag(platz, base="us", nachgebildet=False):
    """BOOST job: start the test Dolphin with the quick swap folder and switch it to `platz`. Prints plain
    German lines for the job log; returns the exit code."""
    import dolphin_steuerung as ds
    ziel = os.path.join(ds.ROOT, "work", "schnell", base, "sys", "main.dol")
    extra = ("-C", "Dolphin.Core.SIDevice0=6") if nachgebildet else ()
    try:
        stage_und_variante(platz)
        print("Test-Dolphin startet …")
        ds.starten(ziel, extra=extra)
        print("Warte, bis das Spiel geladen ist …")
        starten(platz, mensch=not nachgebildet, warten=90)
        print("Platz %s läuft." % platz)
        return 0
    except (ds.DolphinFehler, SchnellstartFehler) as e:
        print("Fehler: %s" % e)
        return 1


if __name__ == "__main__":
    if "--boost" in sys.argv:                        # BOOST job: python tools/schnellstart.py --boost 2-3 [--future]
        platz = sys.argv[sys.argv.index("--boost") + 1]
        sys.exit(boost_auftrag(platz, "future" if "--future" in sys.argv else "us", "--nachgebildet" in sys.argv))
    A = starten(sys.argv[1], mensch="--mensch" in sys.argv)
    print("gestartet:", {k: hex(v) for k, v in A.items()})
