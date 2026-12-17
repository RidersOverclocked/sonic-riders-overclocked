"""Course-line drafts of the remaining third-variant tracks (user 2026-12-02: "die restlichen
Strecken entwerfen; jeder Streckenverlauf sollte zum Thema der Strecke passen").

Each track is a sketch of waypoints (x, z, height in Riders units) like a course drawn on paper; a
closed centripetal Catmull-Rom curve runs through them. Theme building blocks:
  * corner radius r on a waypoint: two extra points r before / after it -> tight right angles
    (factory, temple) instead of the spline's wide sweep;
  * helix {"helix": (cx, cz, radius, turns, rise)}: spiral (cooling tower, tornado, jungle trunk).
The shapes follow strecken/DESIGNS.md: canyon = meander along the water + tunnel + dam, factory =
right angles + catwalk zigzag + cooling-tower spiral, jungle = undulating canopy, trunk spiral down,
winding swamp, temple corridor, root ramp; desert = dune waves, arc round the lake, palace stairs,
wall jump; storm temple = island hops, tornado helix up, axial temple, altar ramp; data highway =
figure eight with an overpass.

The road is a chain of Baukasten arc pieces from sample to sample (each arc ends exactly on the next
sample), road texture = the largest floor texture of the Heroes source level. Shortcut drafts are
chords between two course fractions, bowed up for rail / fly, checked to be shorter.

Writes strecken/<name>_bau/{bauplan.json, route.json, baked level} and the overview sheet
strecken/entwuerfe_verlauf.png (plan view, parts, shortcuts, crossings, height profile).
Existing route.json files are kept (editor work) unless --neu.

    python tools/design_tracks.py [--neu] [name ...]
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baukasten as bk  # noqa: E402

LIB = bk.LIB
SCALE = 7                           # level units per Riders unit (as Sunset Heights)
ROAD_W, RAIL, LIFT = 420, 35, 15
STEP = 160                          # road piece length (level units)
CLEAR_H = 650                       # min. height between crossing roads (level units)
LAP_MIN, LAP_MAX = 2700, 3800       # Riders units (DESIGNS.md)
CHORD_MAX = 260                     # Riders units, longest shortcut chord in plan view
SAVE_MAX = 200                      # Riders units a shortcut may save at most (~6 % of a lap)
LAP_TARGET = 3300                   # sketches are scaled in plan view to this lap length


def W(x, z, y, part, r=0):
    return {"x": x, "z": z, "y": y, "part": part, "r": r}


def HX(cx, cz, rad, turns, rise, part, start_deg=None):
    return {"helix": (cx, cz, rad, turns, rise), "part": part, "start": start_deg}


# waypoints in Riders units; heights in Riders units (start height first)
TRACKS = {
    "moonlit_canyon": dict(
        title="Moonlit Canyon", region="Canyon", source="_sadx_dc/stg02_windy_0200", tint="#6f8cff",
        parts=["Wasserfälle", "Stege", "Damm"],          # Windy Valley (Dreamcast) + Splash Canyon, water (user 2026-12-02)
        pts=[W(0, 0, 170, 0), W(0, 250, 170, 0), W(40, 450, 105, 0),          # off the rock terrace down to the water
             W(190, 600, 100, 0), W(110, 790, 100, 0), W(270, 960, 100, 0),    # meander between rock needles
             W(180, 1130, 100, 0), W(330, 1290, 100, 0),
             W(540, 1360, 98, 1), W(720, 1240, 95, 1),                         # whirlpool bend
             W(770, 1000, 97, 1), W(778, 790, 97, 1),                          # walkway straight (trick ramp: weak jumps land here)
             W(830, 765, 97, 1), W(960, 752, 97, 1), W(1020, 690, 97, 1),      # tight drift hairpin round a big rock
             W(960, 625, 97, 1), W(830, 618, 97, 1), W(778, 560, 97, 1),       # (the special path goes straight over to here)
             W(765, 470, 96, 1),
             W(752, 400, 90.5, 2), W(738, 330, 90.5, 2),                       # down into the water, on the water to the dam
             W(715, 255, 150, 2), W(650, 140, 230, 2),                         # path ride up the waterfall on the dam face
             W(470, 40, 232, 2), W(290, -30, 230, 2),                          # along the crest
             W(150, -170, 185, 2), W(40, -230, 172, 2), W(0, -130, 170, 2)],   # spillway jump back to the start
        shortcuts=[("speed", 0.05, 0.32, 12), ("fly", 0.70, 1.0, 50), ("power", 0.28, 0.45, 0)]),
    # user concept 2026-12-02: an old abandoned Eggman factory on an abandoned island, overgrown; poison
    # seeps out of the factory. Egg Factory (tinted green, overgrown) -> Prison Island (Shadow, the open
    # zones) -> Green Forest (SA2B) outside -> back through a big drain pipe (path ride) into the hall.
    "toxic_factory": dict(
        title="Toxic Factory", region="Fabrik", source="original_03_egg_factory", tint="#60d060", lap=4500, arc_shortcuts=True,
        parts=["Fabrikhalle", "Inselanlage", "Inselwald"],
        pts=[W(0, 0, 100, 0), W(0, 170, 100, 0), W(90, 300, 100, 0), W(270, 330, 100, 0),     # factory hall, out of the gate
             W(450, 330, 100, 1), W(600, 440, 102, 1), W(760, 330, 104, 1), W(900, 430, 100, 1),   # island yards (open)
             W(1100, 400, 100, 1), W(1190, 560, 106, 1),                                  # along the poison canal to the bridge
                                                                                          # (Fly cuts straight across the canal)
             W(1040, 760, 140, 2), W(1160, 900, 160, 2, 45), W(1010, 1000, 150, 2, 45),   # up the cliff, drift bend
             W(830, 980, 130, 2), W(650, 1100, 112, 2), W(450, 1010, 92, 2),              # forest, giant trees
             W(300, 1110, 76, 2), W(140, 960, 68, 2),                                     # down to the poison river
             W(-90, 800, 60, 0), W(-150, 520, 76, 0), W(-120, 260, 92, 0),                # drain pipe (path ride up)
             W(-60, -110, 100, 0)],                                                       # back into the hall
        # user 2026-12-02: at least 2-3 shortcuts per type ("dann bekommen wir weniger Probleme mit der Luft")
        shortcuts=[("speed", 0.17, 0.27, 15), ("fly", 0.27, 0.40, 35, 400), ("power", 0.40, 0.50, 0),
                   ("speed", 0.50, 0.60, 15), ("fly", 0.60, 0.72, 35, 400), ("power", 0.90, 0.995, 0)],
        forks=[[W(810, 1000, 130, 2), W(750, 1120, 126, 2), W(630, 1130, 112, 2)]],       # round a giant tree
        open=[(420, 320, 940, 440, 300)],
        obstacles=[(600, 360, 40, "ruin"), (720, 450, 45, "dune"), (520, 420, 30, "ruin")]),
    # user concept 2026-12-02: night jungle with glowing plants, animal eyes glowing in the background
    # ("leicht bedrohlich zum Schönen"), Kiki in the canopy, crocodile + own snakes in the swamp.
    # Start at the temple ruin, a path ride spirals up a giant trunk into the canopy (branches, fork),
    # down into the swamp (drivable, open), through the ruin (two halls) back to the start.
    "mystic_jungle": dict(
        title="Mystic Jungle", region="Höhle", source="original_04_green_cave", tint="#40e0c0", lap=4500, arc_shortcuts=True,
        parts=["Blätterdach", "Sumpf", "Tempelruine"],
        pts=[W(0, 0, 120, 0), W(0, 160, 120, 0),                                   # ruin forecourt, to the giant tree
             HX(-5, 310, 70, 1.0, 164, 0),                                       # path ride: spiral up the trunk
             W(170, 370, 276, 0), W(320, 420, 234, 0), W(470, 360, 206, 0, 45),  # along the branches
             W(600, 470, 196, 0, 45), W(740, 600, 182, 0), W(840, 760, 150, 0),  # drift bend, branch down
             W(920, 900, 112, 1), W(960, 1040, 90.5, 1), W(820, 1160, 90.5, 1),  # into the swamp (drivable)
             W(620, 1200, 90.5, 1), W(430, 1110, 92, 1),                          # open swamp, crocodile
             W(290, 980, 108, 2), W(160, 840, 118, 2, 40), W(-30, 760, 122, 2),   # temple ruin
             W(-240, 690, 121, 2), W(-110, 560, 120, 2, 35), W(-250, 420, 120, 2, 35),   # zigzag through the halls
             W(-215, 280, 120, 2), W(-150, 60, 120, 2), W(-50, -150, 120, 2), W(0, -60, 120, 2)],   # straight into the start (grid on the road)
        # per type one real shortcut + one air way (user 2026-12-02)
        shortcuts=[("speed", 0.20, 0.31, 15), ("power", 0.31, 0.42, 0), ("fly", 0.42, 0.56, 35, 400),
                   ("fly", 0.56, 0.68, 35, 400), ("speed", 0.70, 0.84, 15, None, "kurz"), ("power", 0.84, 0.98, 0)],
        forks=[[W(300, 420, 205, 0), W(400, 470, 210, 0), W(520, 450, 202, 0)],          # second branch
               [W(160, 840, 118, 2), W(90, 900, 120, 2), W(-40, 840, 122, 2)]],          # second temple hall
        open=[(820, 1160, 430, 1110, 260)]),
    "oasis_ruins": dict(
        title="Oasis Ruins", region="Wüste", source="original_05_sand_ruins", tint="#ffc060", lap=5000,
        parts=["Kolosseum und Wüste", "Oase", "Unterirdische Ruine"],
        pts=[W(0, 0, 100, 0), W(0, 140, 100, 0), W(-15, 250, 102, 0),                                 # colosseum, north gate
             W(-110, 380, 104, 0), W(30, 480, 108, 0), W(-50, 600, 110, 0),     # big open sand field (weaving ideal line)
             W(110, 750, 115, 0),
             W(220, 920, 150, 0), W(380, 1000, 125, 0, 45), W(470, 890, 120, 0, 45),   # tight drift bend round a temple ruin
             W(600, 950, 118, 0), W(700, 1100, 135, 0), W(760, 1350, 120, 0),  # open field with ruins as obstacles
             W(880, 1520, 100, 1), W(980, 1600, 90.5, 1), W(1070, 1580, 90.5, 1),   # down to the oasis, on the water
             HX(1190, 1500, 90, 0.5, -140, 1),                                  # whirlpool: path ride down
             # underground: sweeping Pyramid Cave curves (user 2026-12-02: "sehr geschwungen und gerundet")
             W(1000, 1330, -50, 2), W(1060, 1110, -47, 2), W(930, 880, -42, 2), W(690, 990, -38, 2),
             W(540, 800, -40, 2), W(640, 580, -36, 2), W(470, 430, -32, 2), W(300, 300, -24, 2),
             W(250, 60, 6, 2), W(170, -180, 45, 2), W(70, -400, 80, 2),        # rising under the desert
             # out of the ruin, level and straight at the colosseum entrance: the arrow launcher (0x2423)
             W(0, -340, 97, 2), W(0, -280, 100, 2), W(0, -185, 100, 2)],
        shortcuts=[("speed", 0.15, 0.24, 15), ("fly", 0.20, 0.36, 35, 400), ("power", 0.62, 0.85, 0)],
        # user 2026-12-02: the desert open, "links um diese Düne herum oder rechts rum?" - the ruin
        # underground stays linear. Each fork = other side of a dune, about as long as the main way.
        forks=[[W(620, 970, 118, 0), W(720, 1015, 128, 0), W(825, 1210, 122, 0), W(850, 1470, 105, 0)]],   # G2 east through the ruin field
        # user 2026-12-02: "ein offener Abschnitt wie in Sand Ruins nachdem man das Kolosseum verlässt" -
        # a wide sand plaza after the north gate (free driving, a few ruin pillars), then into G1
        # user 2026-12-02: "deutlich größer, man muss gezwungen sein, von der Straße abzuweichen" -
        # a large sand field without road from the north gate to the dune waves (G1 merged into it);
        # dune hills / ruins on the straight lines, the ideal line weaves between them
        open=[(0, 150, 110, 750, 380)],
        obstacles=[(70, 330, 55, "dune"), (-150, 520, 45, "dune"), (110, 600, 50, "dune"),
                   (-30, 430, 24, "ruin"), (-60, 260, 18, "ruin"), (40, 700, 20, "ruin"), (-120, 680, 22, "ruin")]),

    "storm_temple": dict(
        # Babylon Garden's floating palace fortress in the storm, with its big ring; inside, the temple
        # shows it is an ancient spaceship (Astral Babylon). Lap = lying 8 (user 2026-12-02: "wie eine
        # Fliege"): left loop = outer ring, knot = temple (upper pass throne room, lower pass engine
        # room), right loop = tornado up to the minarets, palace gardens back.
        title="Storm Temple", region="Babylon Garden", source="original_06_babylon_garden", tint="#8090c0", lap=4500,
        arc_shortcuts=True,
        parts=["Außenring", "Windhose", "Tempel"],
        pts=[W(-230, -170, 500, 2), W(0, 0, 500, 2), W(230, 170, 500, 2),            # throne room (upper pass)
             W(470, 360, 455, 1), W(700, 400, 425, 1),
             HX(860, 200, 105, 1.25, 165, 1),                                       # tornado up to the minarets
             W(900, -200, 585, 1), W(760, -420, 560, 1), W(500, -430, 490, 1),      # palace gardens down
             W(240, -170, 400, 2), W(0, 0, 400, 2), W(-240, 170, 400, 2),           # engine room (lower pass)
             W(-480, 390, 405, 0), W(-760, 420, 415, 0), W(-940, 160, 425, 0),      # outer ring
             W(-880, -230, 440, 0), W(-560, -400, 470, 0)],
        # balance over a Grand Prix of all third tracks (user 2026-12-02: no type may be far ahead at
        # the end): fly already leads (Moonlit/Toxic/Mystic/Oasis best ways: fly 527, power 402, speed 372)
        # -> here fly small, speed and power longer
        shortcuts=[("fly", 0.08, 0.24, 35, 650, "kurz"), ("fly", 0.40, 0.49, 35, 400), ("speed", 0.49, 0.58, 15),
                   ("power", 0.58, 0.72, 0), ("speed", 0.70, 0.88, 15, 650, "kurz"), ("power", 0.82, 0.99, 0, 650, "kurz")],
        open=[(-760, 420, -940, 160, 240)]),
    # user 2026-12-03: SEGA mix (slot 8-3, replaces Seaside Hill): famous Sonic stage sections one after
    # the other, joined by path rides - City Escape (SA2, the board start downhill) -> jump to Seaside
    # Hill (Heroes) -> spring up to Green Hill (Generations) -> up to Speed Highway (Generations) ->
    # up to Sky Sanctuary (Generations) -> back to the start. ride_ends: sketch points between which
    # a path ride carries the riders (no road there)
    "sega_mix": dict(
        # user 2026-12-03: "ich hätte gerne eine extralange Abschnittsstrecke" - an open route (start and
        # goal apart), three sections like Seaside Hill: 1 City Escape + Seaside Hill, 2 Green Hill +
        # Speed Highway, 3 Sky Sanctuary (goal in the sky)
        title="SEGA Legends", region="SEGA", source="original_08_sega_carnival", tint="#ffffff", open_route=True,
        arc_shortcuts=True,
        parts=["City Escape", "Seaside Hill", "Green Hill", "Speed Highway", "Sky Sanctuary"],
        pts=[W(0, 0, 520, 0), W(0, 250, 505, 0), W(200, 450, 485, 0, 40), W(200, 700, 460, 0, 40),     # downhill streets
             W(-50, 900, 440, 0, 40), W(-50, 1150, 420, 0, 40), W(200, 1350, 400, 0), W(200, 1600, 385, 0),
             W(100, 1800, 370, 0),
             W(150, 2000, 300, 1),                                                   # jump down to the sea
             W(250, 2200, 110, 1), W(500, 2350, 105, 1), W(800, 2300, 104, 1), W(1000, 2450, 105, 1, 40),
             W(900, 2700, 104, 1, 40), W(1050, 2900, 106, 1), W(1300, 2950, 108, 1),
             W(1450, 3000, 180, 2),                                                  # spring up (section 2)
             W(1600, 3100, 220, 2), W(1800, 3250, 240, 2), W(1750, 3500, 215, 2), W(1950, 3650, 245, 2),
             W(2150, 3600, 225, 2), W(2300, 3750, 250, 2), W(2250, 4000, 230, 2), W(2400, 4150, 240, 2),
             W(2550, 4250, 320, 3),                                                  # up to the highway
             W(2700, 4300, 380, 3), W(2950, 4350, 360, 3, 40), W(3050, 4600, 335, 3, 40), W(2850, 4750, 315, 3, 40),
             W(3000, 4950, 300, 3), W(3200, 5000, 290, 3),
             W(3350, 5050, 380, 4),                                                  # up into the sky (section 3)
             W(3500, 5150, 460, 4), W(3750, 5250, 470, 4), W(3850, 5500, 455, 4, 40), W(3650, 5650, 445, 4, 40),
             W(3800, 5900, 465, 4), W(4050, 5950, 480, 4), W(4200, 6150, 470, 4, 40), W(4050, 6350, 455, 4, 40),
             W(4250, 6550, 460, 4), W(4300, 6800, 470, 4), W(4300, 7000, 470, 4)],
        ride_ends=[((100, 1800), (250, 2200)), ((1300, 2950), (1600, 3100)), ((2400, 4150), (2700, 4300)), ((3200, 5000), (3500, 5150))],
        section_at=[(1300, 2950), (3200, 5000)],
        # power windows behind the path rides (user 2026-12-03: "die Pfadfahrt führt daran vorbei" - both
        # power shortcuts began inside a ride: 0.233 in ride 0.196-0.246, 0.604 in ride 0.577-0.615)
        shortcuts=[("speed", 0.02, 0.14, 15, 650, "kurz", "max130"), ("power", 0.265, 0.37, 0, 650, "kurz", "max60"),
                   ("fly", 0.40, 0.52, 35, 400, "kurz", "max65"), ("power", 0.635, 0.715, 0, 650, "kurz", "max70"),
                   ("speed", 0.80, 0.95, 15, 650, "kurz", "max70")],
        open=[(1600, 3100, 1800, 3250, 220)]),
    # user 2026-12-03: Sunset Heights rebuilt ("du bist inzwischen so viel besser darin"), a mix of the
    # real Sunset Heights (Forces, from Shadow Generations w04: skyscrapers, red highway bridge) and
    # Rooftop Run (Unleashed, Generations euc: tiled roofs, the clock tower). Rooftops at sunset ->
    # spiral up the clock tower (path ride) -> highway bridge into the skyscrapers, under a leaning
    # tower -> down into the street canyon, open plaza -> ramp back up onto the roofs.
    "sunset_neu": dict(
        title="Sunset Heights", region="Metal City", source="original_01_metal_city", tint="#ff9050", lap=4500,
        arc_shortcuts=True,
        parts=["Dächer", "Hochhäuser", "Straßenschlucht"],
        pts=[W(0, 0, 200, 0), W(0, 200, 200, 0),                                    # rooftop straight
             W(150, 380, 205, 0, 40), W(380, 420, 208, 0, 40),                      # over the roofs, gable corners
             W(560, 300, 210, 0),                                                   # to the clock tower
             HX(720, 260, 90, 1.5, 175, 0),                                         # spiral up the clock tower
             W(940, 380, 372, 1), W(1080, 620, 330, 1),                             # red highway bridge
             W(1250, 820, 285, 1, 40), W(1150, 1050, 255, 1, 40),                   # skyscraper corner
             W(900, 1150, 235, 1), W(650, 1100, 225, 1),                            # under the leaning tower
             W(450, 1150, 215, 1, 35), W(300, 980, 175, 2),                         # down into the street
             W(250, 760, 125, 2, 30), W(-50, 760, 112, 2, 30),                      # street canyon, right angles
             W(-250, 600, 106, 2, 30), W(-250, 400, 105, 2), W(-250, 150, 106, 2),  # open plaza
             W(-200, 0, 112, 2), W(-150, -200, 150, 2),                              # ramp back up to the roofs:
             W(-140, -290, 172, 2), W(-80, -345, 184, 2), W(-15, -295, 193, 2),       # round U-turn (2026-12-03: one sharp
                                                                                       # corner had radius 7, the road lay over itself)
             W(0, -150, 200, 2)],
        shortcuts=[("speed", 0.70, 0.86, 15, 650, "kurz", "max140"), ("speed", 0.04, 0.16, 15), ("power", 0.50, 0.66, 0, 650, "kurz", "max110"),
                   ("fly", 0.38, 0.50, 35, 400, "kurz", "max70"), ("power", 0.86, 0.98, 0, 650, "max60")],
        open=[(-250, 400, -250, 150, 220)]),
    # user 2026-12-03: concept "Platine" - circuit traces with 45° corners, a processor core in the middle
    # with a spiral up (path ride), a data tube down (path ride), an open memory field; Shadow's Digital
    # Circuit + Mad Matrix as material. Balance: speed slightly favoured (long grinds on data cables),
    # fly short (Grand Prix sum so far fly 582 / speed 486 / power 505)
    "data_highway": dict(
        title="Data Highway", region="Digital", source="original_07_digital_dimension", tint="#40c8ff", lap=4500,
        arc_shortcuts=True,
        parts=["Leiterbahnen", "Prozessorkern", "Datenstrom"],
        pts=[W(0, 0, 150, 0), W(0, 200, 150, 0),                                    # start straight north
             W(0, 330, 150, 0, 30), W(270, 330, 151, 0, 30), W(270, 470, 152, 0, 30),  # meander trace (PCB length
             W(40, 470, 153, 0, 30), W(40, 610, 154, 0, 30),                           # tuning): speed rail cuts it
             W(260, 810, 156, 0, 40), W(600, 810, 158, 0, 40),                      # 45° trace, east
             W(800, 610, 160, 0, 40), W(800, 380, 160, 0, 35),                      # SE diagonal, south
             W(880, 200, 162, 1),                                                   # to the processor
             HX(1110, 280, 115, 1.25, 170, 1),                                      # spiral up round the core
             W(1400, 20, 330, 2), W(1340, -290, 270, 2),                            # data tube down (path ride)
             W(1070, -470, 190, 2), W(720, -500, 165, 2),                           # open memory field
             W(420, -570, 158, 2, 30), W(570, -380, 156, 2, 30),                    # firewall hairpin (drift)
             W(260, -320, 152, 2, 35), W(0, -200, 150, 2, 35), W(0, -80, 150, 2)],   # straight into the start
        shortcuts=[("speed", 0.02, 0.22, 15, 650, "kurz", "max140"), ("speed", 0.22, 0.36, 15), ("power", 0.30, 0.44, 0),
                   ("fly", 0.62, 0.76, 35, 400, "kurz", "max75"), ("power", 0.80, 0.97, 0, 650, "kurz", "max110")],
        open=[(1070, -470, 720, -500, 260)]),
}


def eight_points(a=820, b=470, y_low=120, y_high=330):
    """figure eight (lemniscate of Gerono, lying): two lobes, crossing at the origin twice, once low
    once high (overpass); start on the low pass. parts: lobe 1 = Auffahrt, crossing / lobe 2 =
    Knotenpunkt, last stretch = Firewall."""
    out = []
    N = 24
    for k in range(N):
        t = 2 * math.pi * k / N - 0.45
        x, z = a * math.sin(t), b * math.sin(2 * t)
        y = y_low + (y_high - y_low) * (1 - math.cos(t)) / 2
        part = 0 if k < N * 0.35 else 1 if k < N * 0.75 else 2
        out.append(W(z, x, y, part))
    return out


def expand(pts):
    """corners and helices -> plain control points (Riders units)"""
    out = []
    n = len(pts)
    for i, w in enumerate(pts):
        if "helix" in w:
            cx, cz, rad, turns, rise = w["helix"]
            prev, prev2 = out[-1], out[-2]
            a0 = math.atan2(prev["x"] - cx, prev["z"] - cz)         # start on the circle next to the approach
            dx, dz = prev["x"] - prev2["x"], prev["z"] - prev2["z"]
            sg = 1 if math.cos(a0) * dx - math.sin(a0) * dz >= 0 else -1   # turn the way the approach goes
            m = max(6, int(turns * 12))
            for k in range(m + 1):
                a = a0 + sg * 2 * math.pi * turns * k / m
                out.append({"x": cx + rad * math.sin(a), "z": cz + rad * math.cos(a), "y": prev["y"] + rise * k / m, "part": w["part"]})
            continue
        if w.get("r"):
            a, b = pts[i - 1], pts[(i + 1) % n]
            for o, sgn in ((a, 1), (b, -1)):
                if "helix" in o:
                    continue
            for o in (a, None, b):
                if o is None:
                    out.append(dict(w))
                    continue
                if "helix" in o:
                    continue
                d = math.hypot(o["x"] - w["x"], o["z"] - w["z"])
                f = min(0.45, w["r"] / max(1e-6, d))
                out.append({"x": w["x"] + (o["x"] - w["x"]) * f, "z": w["z"] + (o["z"] - w["z"]) * f, "y": w["y"] + (o["y"] - w["y"]) * f,
                            "part": w["part"] if o is b else a["part"]})
            continue
        out.append(dict(w))
    return out


def closed_spline(C, step, closed=True):
    """centripetal Catmull-Rom through closed control points (level units) -> dense points, parts.
    closed=False: an open route (section track, start and goal apart)"""
    P = np.array([[c["x"], c["y"], c["z"]] for c in C], float) * SCALE
    parts = [c["part"] for c in C]
    n = len(P)
    if not closed:
        P = np.vstack([P, [2 * P[-1] - P[-2]]])
    pts, prt = [], []
    for i in range(n if closed else n - 1):
        p0 = P[i - 1] if (closed or i > 0) else 2 * P[0] - P[1]
        p1, p2, p3 = P[i], P[(i + 1) % len(P)], P[(i + 2) % len(P)]
        t01 = math.sqrt(np.linalg.norm(p1 - p0) or 1e-3)
        t12 = math.sqrt(np.linalg.norm(p2 - p1) or 1e-3)
        t23 = math.sqrt(np.linalg.norm(p3 - p2) or 1e-3)
        m1 = ((p1 - p0) / t01 - (p2 - p0) / (t01 + t12) + (p2 - p1) / t12) * t12
        m2 = ((p2 - p1) / t12 - (p3 - p1) / (t12 + t23) + (p3 - p2) / t23) * t12
        k = max(4, int(np.linalg.norm(p2 - p1) / 20))
        for j in range(k):
            t = j / k
            h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
            pts.append(h00 * p1 + h10 * m1 + h01 * p2 + h11 * m2)
            prt.append(parts[i])
    if not closed:
        pts.append(P[n - 1])
        prt.append(parts[-1])
    pts = np.array(pts)
    if not closed:                                   # resample evenly, keep both ends
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        m = max(2, int(round(cum[-1] / step)))
        ds = np.linspace(0, cum[-1], m + 1)
        out = np.array([[np.interp(d, cum, pts[:, c]) for c in range(3)] for d in ds])
        idx = np.clip(np.searchsorted(cum, ds, "right") - 1, 0, len(prt) - 1)
        return out, [prt[i] for i in idx]
    # resample evenly
    seg = np.linalg.norm(np.diff(np.vstack([pts, pts[:1]]), axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    total = cum[-1]
    m = int(round(total / step))
    out, op = [], []
    closed = np.vstack([pts, pts[:1]])
    for k in range(m):
        d = total * k / m
        i = min(int(np.searchsorted(cum, d, "right") - 1), len(pts) - 1)
        t = (d - cum[i]) / max(1e-9, seg[i])
        out.append(closed[i] + (closed[i + 1] - closed[i]) * t)
        op.append(prt[i])
    return np.array(out), op


def open_spline(P, step):
    """Catmull-Rom through open control points (level units) -> evenly spaced points"""
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    pts = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        k = max(4, int(np.linalg.norm(p2 - p1) / 20))
        for j in range(k):
            t = j / k
            pts.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
    pts.append(P[-2])
    pts = np.array(pts)
    cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
    m = max(2, int(round(cum[-1] / step)))
    return np.array([[np.interp(d, cum, pts[:, c]) for c in range(3)] for d in np.linspace(0, cum[-1], m + 1)])


def make_forks(P, forks, f):
    """forks = [[W(...), ...], ...] (sketch units, scaled like the course): an alternative road round
    a dune / ruin. It branches off the main course at the point nearest its first waypoint and joins
    again nearest its last one -> [{"pts", "ia", "ib", "len", "main"}] (Riders units for len)"""
    out = []
    for wl in forks:
        C = np.array([[w["x"] * f, w["y"], w["z"] * f] for w in wl]) * [SCALE, SCALE, SCALE]
        ia = int(np.argmin(np.hypot(P[:, 0] - C[0, 0], P[:, 2] - C[0, 2])))
        ib = int(np.argmin(np.hypot(P[:, 0] - C[-1, 0], P[:, 2] - C[-1, 2])))
        ctrl = np.vstack([P[max(ia - 1, 0)], P[ia], C[1:-1], P[ib], P[min(ib + 1, len(P) - 1)]])
        Q = open_spline(ctrl, STEP)[1:-1]
        ln = float(np.linalg.norm(np.diff(Q, axis=0), axis=1).sum()) / SCALE
        main = float(np.linalg.norm(np.diff(P[ia:ib + 1], axis=0), axis=1).sum()) / SCALE
        out.append({"pts": [[round(float(v), 1) for v in q] for q in Q], "ia": ia, "ib": ib, "len": round(ln), "main": round(main)})
    return out


def make_open(P, areas, f):
    """open areas: (x0, z0, x1, z1, width) -> [{"ia", "ib", "width", "half": per point}] - the road
    widens smoothly (sine) from the normal width to `width` Riders units between the two points"""
    out = []
    for x0, z0, x1, z1, wd in areas:
        ia = int(np.argmin(np.hypot(P[:, 0] - x0 * f * SCALE, P[:, 2] - z0 * f * SCALE)))
        ib = int(np.argmin(np.hypot(P[:, 0] - x1 * f * SCALE, P[:, 2] - z1 * f * SCALE)))
        m = ib - ia
        half = [round(ROAD_W / 2 + (wd * SCALE / 2 - ROAD_W / 2) * math.sin(math.pi * k / m), 1) for k in range(m + 1)]
        out.append({"ia": ia, "ib": ib, "width": wd, "half": half})
    return out


def road_texture(src):
    """material with the largest upward-facing area of the source level -> {"name", "url"}"""
    L = bk.load_level(src)
    P = L["pos"]
    n = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    up = n[:, 1] / np.maximum(1e-9, 2 * area) > 0.85
    mats = L["meta"]["materials"]
    tot = np.bincount(L["mat"][up], weights=area[up], minlength=len(mats))
    for mi in np.argsort(-tot):
        m = mats[mi]
        if m.get("file"):
            return {"name": m["texture"], "url": os.path.join(src, m["file"]).replace("\\", "/")}
    return {}


def arcs(P):
    """closed sample chain -> Baukasten arc pieces that end exactly on the next sample"""
    n = len(P)
    head = []
    for i in range(n):
        d = P[(i + 1) % n] - P[i]
        head.append(math.atan2(d[0], d[2]))
    out = []
    for i in range(n):
        a, b = P[i], P[(i + 1) % n]
        c = math.hypot(b[0] - a[0], b[2] - a[2])
        h_prev, h_next = head[i - 1], head[(i + 1) % n]
        turn = (h_next - h_prev + math.pi) % (2 * math.pi) - math.pi
        dth = turn / 2                                   # turning within this piece
        yaw0 = head[i] - dth / 2                         # chord heading minus half the turn
        rise = float(b[1] - a[1])
        if abs(dth) < 1e-3:
            out.append(("road", {"length": round(c, 2), "rise": round(rise, 2)}, a, yaw0))
        else:
            R = c / (2 * math.sin(abs(dth) / 2))
            ang = math.degrees(dth)                      # positive prim angle = heading grows (checked)
            out.append(("curve", {"radius": round(R, 2), "angle": round(ang, 3), "rise": round(rise, 2)}, a, yaw0))
    return out


def road_band(P, mats, closed=True, half=ROAD_W / 2, rail=RAIL, skip=None, rail_skip=None):
    """continuous road strip along the points (level units) -> npz arrays: one shared edge pair
    per point (tangent = average of the neighbouring chords), so curves have no gaps (user
    2026-12-02: "in manchen Kurven fehlen Stücke" - the separate arc pieces left wedges).
    mats: material index per point; skip: bool per point (segment i..i+1 left out when set at i);
    rail > 0: side walls of that height; rail_skip: per point (left, right) bools - no wall there
    (openings where a shortcut road branches off, user 2026-12-02)."""
    P = np.asarray(P, float)
    n = len(P)
    nxt = lambda i: (i + 1) % n if closed else min(i + 1, n - 1)
    prv = lambda i: (i - 1) % n if closed else max(i - 1, 0)
    L, R = [], []
    for i in range(n):
        t = P[nxt(i)] - P[prv(i)]
        t[1] = 0
        t /= np.linalg.norm(t) + 1e-9
        nrm = np.array([t[2], 0, -t[0]])                  # left of the driving direction
        hw = float(half[i]) if np.ndim(half) else half          # per point: flared joins (shortcut_band)
        L.append(P[i] + nrm * hw)
        R.append(P[i] - nrm * hw)
    # inner edge of tight curves (radius < half width): it would run backwards and fold the band over
    # itself - "die Straße ist zackig", riders slipped through (user 2026-12-03, every track). Every loop
    # an edge makes (a segment crossing a later one, also over several segments - Storm Temple's spiral
    # entry, user 2026-12-03: "da ist ein Versatz drin") is pulled together into the crossing point.
    def _cross(p1, p2, p3, p4):
        d1, d2 = p2 - p1, p4 - p3
        den = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(den) < 1e-9:
            return None
        t = ((p3[0] - p1[0]) * d2[1] - (p3[1] - p1[1]) * d2[0]) / den
        u = ((p3[0] - p1[0]) * d1[1] - (p3[1] - p1[1]) * d1[0]) / den
        return t if 0 <= t <= 1 and 0 <= u <= 1 else None

    segs = n if closed else n - 1
    for E in (L, R):
        for _ in range(4):
            changed = False
            i = 0
            while i < segs:
                a0, a1 = E[i][[0, 2]], E[nxt(i)][[0, 2]]
                hit = None
                for k in range(2, 16):                      # later segments within a short window
                    j = (i + k) % n if closed else i + k
                    if (not closed and j >= segs) or j == i:
                        break
                    tt = _cross(a0, a1, E[j][[0, 2]], E[nxt(j)][[0, 2]])
                    if tt is not None:
                        hit = (j, tt)
                if hit:
                    j, tt = hit
                    piv = E[i] + (E[nxt(i)] - E[i]) * tt
                    k = nxt(i)
                    while True:
                        E[k] = piv.copy()
                        if k == j:
                            break
                        k = nxt(k)
                    changed = True
                    i = j
                i += 1
            # plain backward steps (radius just under the half width)
            for i in range(segs):
                if np.dot((E[nxt(i)] - E[i])[[0, 2]], (P[nxt(i)] - P[i])[[0, 2]]) < -1e-6:
                    m = (E[i] + E[nxt(i)]) / 2
                    E[i], E[nxt(i)] = m.copy(), m.copy()
                    changed = True
            if not changed:
                break
    pos, uv, col, mat = [], [], [], []
    seg = np.linalg.norm(np.diff(np.vstack([P, P[:1]]) if closed else P, axis=0), axis=1)
    cum = np.concatenate([[0], np.cumsum(seg)])
    W = 2 * (float(np.max(half)) if np.ndim(half) else half)

    def quad(a, b, c, d, ua, ub, uc, ud, m):
        for tri, tuv in (((a, b, c), (ua, ub, uc)), ((a, c, d), (ua, uc, ud))):
            q = np.array(tuv, float)
            q -= np.floor(q.min(0))
            pos.append(np.array(tri))
            uv.append(q)
            col.append(np.full((3, 4), 255, np.uint8))
            mat.append(m)
    for i in range(n if closed else n - 1):
        if skip is not None and skip[i]:
            continue
        j = nxt(i)
        v0, v1 = cum[i] / W, cum[i + 1] / W
        m = mats[i]
        # floor (counter-clockwise seen from above: L_i, L_j, R_j, R_i gives an upward normal)
        quad(L[i], R[i], R[j], L[j], (0, v0), (1, v0), (1, v1), (0, v1), m)
        if rail > 0:
            for E, side in ((L, 1), (R, -1)):
                if rail_skip is not None and rail_skip[i][0 if side == 1 else 1]:
                    continue
                a, b = E[i], E[j]
                a2, b2 = a + [0, rail, 0], b + [0, rail, 0]
                r = rail / W
                if side == 1:
                    quad(a, b, b2, a2, (v0, 0), (v1, 0), (v1, r), (v0, r), m)
                else:
                    quad(b, a, a2, b2, (v1, 0), (v0, 0), (v0, r), (v1, r), m)
    out = {"pos": np.array(pos, np.float32), "uv": np.array(uv, np.float32), "col": np.array(col, np.uint8),
           "mat": np.array(mat, np.int32)}
    # floors must face up (baked level / collision expect upward road normals)
    if len(out["pos"]):
        T = out["pos"]
        nrm = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
        flip = (nrm[:, 1] < 0) & (np.abs(nrm[:, 1]) > 0.5 * np.linalg.norm(nrm, axis=1))
        T[flip] = T[flip][:, [0, 2, 1]]
        out["uv"][flip] = out["uv"][flip][:, [0, 2, 1]]
    return out


def shortcut_band(seg, P, road_half, sc=SCALE, blend=14.0, flare=12.0, flare_len=26.0, **kw):
    """road band of a side road (power shortcut, fork; Riders units) that joins the course without a
    step (user 2026-12-03, Storm Temple: "da ist ein Versatz drin ... bitte schön geschwungen machen"):
      * seg (modified in place) takes the course's height where it touches the road, blended over
        `blend` units beside the road edge (smoothstep) - objects placed on seg later follow it;
      * band triangles over the course road itself are left out (the course road carries the rider,
        two floors a few units apart let riders slip under the upper one)."""
    P = np.asarray(P, float)
    n_ = len(seg)
    near_end = np.zeros(n_, bool)        # only the stretches from each end until the side road has left
    for order in (range(n_), range(n_ - 1, -1, -1)):   # the course road (a road passing above or below in
        for i in order:                                   # the middle is no join - Mystic Jungle 2026-12-03)
            d = np.hypot(P[:, 0] - seg[i][0], P[:, 2] - seg[i][2])
            j = int(np.argmin(d + np.abs(P[:, 1] - seg[i][1]) * 2))
            if d[j] > road_half + blend + 4 or abs(P[j, 1] - seg[i][1]) > 12:
                break
            near_end[i] = True
    for i in np.nonzero(near_end)[0]:
        d = np.hypot(P[:, 0] - seg[i][0], P[:, 2] - seg[i][2])
        j = int(np.argmin(d + np.abs(P[:, 1] - seg[i][1]) * 2))
        t = min(1.0, max(0.0, (road_half + blend - d[j]) / blend))
        w = t * t * (3 - 2 * t)
        seg[i][1] = (1 - w) * seg[i][1] + w * (P[j, 1] - 0.05)
    # rounded joins (user 2026-12-03: "das mit dem Abrunden"): the side road widens towards the course
    # road like an exit - `flare` units extra at the road edge, a smooth curve back over `flare_len`
    half = np.full(len(seg), float(kw.pop("half", ROAD_W / 2)))
    for i in np.nonzero(near_end)[0]:
        d = float(np.min(np.hypot(P[:, 0] - seg[i][0], P[:, 2] - seg[i][2])))
        t = min(1.0, max(0.0, (road_half + flare_len - d) / flare_len))
        half[i] += flare * sc * t * t
    band = road_band(np.asarray(seg, float) * sc, [0] * len(seg), closed=False, half=half, **kw)
    keep = []
    ends = np.asarray(seg, float)[near_end]
    for T in band["pos"]:
        c = T.mean(0) / sc
        if not len(ends) or np.min(np.hypot(ends[:, 0] - c[0], ends[:, 2] - c[2])) > 12:
            keep.append(True)                              # middle of the side road: always drawn
            continue
        d = np.hypot(P[:, 0] - c[0], P[:, 2] - c[2])
        j = int(np.argmin(d + np.abs(P[:, 1] - c[1]) * 2))
        keep.append(not (d[j] < road_half - 1.0 and abs(P[j, 1] - c[1]) < 6.0))
    keep = np.array(keep, bool) if len(keep) else np.zeros(0, bool)
    return {k: v[keep] for k, v in band.items()}


def crossings(P, part_len):
    n = len(P)
    bad = []
    for i in range(0, n, 2):
        d2 = np.hypot(P[:, 0] - P[i, 0], P[:, 2] - P[i, 2])
        sep = np.minimum(abs(np.arange(n) - i), n - abs(np.arange(n) - i)) * part_len
        m = (sep > 4 * ROAD_W) & (d2 < ROAD_W * 1.2)
        for j in np.nonzero(m)[0]:
            if j > i:
                bad.append((float(d2[j]), float(abs(P[j, 1] - P[i, 1])), i, int(j)))
    return bad


def arc_shortcut(P, typ, lo, hi, h, chord_max=None):
    """Speed / Fly as a long BOW into the bend instead of the straight chord (user sketch 2026-12-02: the
    pink bow saves less than the yellow chord but one grinds / flies longer -> more air). Among windows
    inside [lo, hi]: the longest quadratic bow (bulging to the side the course goes round) that is still
    not longer than the main way and keeps clear of the road (apart from its two ends) and of the rest
    of the course -> points, saved (Riders units)"""
    n = len(P)
    cmax = (chord_max or CHORD_MAX) * SCALE
    best = None
    seg = np.linalg.norm(np.diff(np.vstack([P, P[:1]]), axis=0), axis=1)
    for ia in range(int(lo * n), int(hi * n)):
        for ib in range(ia + int(0.04 * n), min(int(hi * n), ia + int(0.15 * n), n - 1) + 1):
            A, B = P[ia], P[ib]
            chord = math.hypot(B[0] - A[0], B[2] - A[2])
            if chord > cmax or chord < 40 * SCALE:
                continue
            main = float(seg[ia:ib].sum())
            u = np.array([B[0] - A[0], 0, B[2] - A[2]]) / chord
            d = np.array([u[2], 0, -u[0]])
            M = P[(ia + ib) // 2]
            side = 1.0 if (M - A) @ d >= 0 else -1.0
            others = np.vstack([P[:max(0, ia - 3)], P[min(n, ib + 4):]])
            own = P[ia + 3:ib - 2]
            for bulge in (0.8, 0.6, 0.45, 0.3, 0.15):
                C = (A + B) / 2 + d * side * bulge * chord
                q = []
                for t in np.linspace(0, 1, 32):
                    p = (1 - t) ** 2 * A + 2 * (1 - t) * t * C + t * t * B
                    p[1] = A[1] + (B[1] - A[1]) * t + h * SCALE * math.sin(math.pi * t)
                    q.append(p)
                q = np.array(q)
                L = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
                if L > main or (best is not None and L <= best[2]):
                    continue
                inner = q[4:-4]
                ok = True
                for p in inner:
                    if len(own) and np.min(np.hypot(own[:, 0] - p[0], own[:, 2] - p[2])) < ROAD_W * 0.75:
                        ok = False                       # stays off its own road between the ends
                        break
                    dd = np.hypot(others[:, 0] - p[0], others[:, 2] - p[2])
                    if ((dd < ROAD_W) & (np.abs(others[:, 1] - p[1]) < CLEAR_H)).any():
                        ok = False
                        break
                if ok:
                    best = (q, (main - L) / SCALE, L)
                    break
    if best is None:
        return best_shortcut(P, typ, lo, hi, h, chord_max)
    return best[0], best[1]


def best_shortcut(P, typ, lo, hi, h, chord_max=None, _relaxing=False):
    global SAVE_MAX
    """window inside [lo, hi] (course fractions) whose chord saves most; the chord must keep clear
    of the rest of the course (plan distance or height) -> points, saved (Riders units)"""
    n = len(P)
    best = None
    for ia in range(int(lo * n), int(hi * n)):
        for ib in range(ia + int(0.04 * n), min(int(hi * n), ia + int(0.12 * n), n - 1) + 1):
            q, saved = shortcut(P, typ, ia, ib, h)
            if best is not None and saved <= best[1]:
                continue
            if saved > SAVE_MAX:                         # a shortcut, not a way round half the lap
                continue
            run = math.hypot(P[ib, 0] - P[ia, 0], P[ib, 2] - P[ia, 2])
            if run > (chord_max or CHORD_MAX) * SCALE:                  # cuts a bend off, not across the infield
                continue
            if abs(P[ib, 1] - P[ia, 1]) > math.tan(math.radians(25)) * run:
                continue
            other = np.ones(n, bool)
            other[max(0, ia - 3):min(n, ib + 4)] = False
            Q = P[other]
            own = P[ia + 3:ib - 2] if typ == "power" else P[:0]     # rails / ring chains may pass over their road
            ok = True
            for p in q[2:-2]:
                d = np.hypot(Q[:, 0] - p[0], Q[:, 2] - p[2])
                if ((d < ROAD_W) & (abs(Q[:, 1] - p[1]) < CLEAR_H)).any():
                    ok = False
                    break
                # nor under / over its own road between the ends (user 2026-12-03, Sunset Heights: the
                # power side street ran 6 units under the bridge - not reachable)
                if len(own):
                    do = np.hypot(own[:, 0] - p[0], own[:, 2] - p[2])
                    if ((do < ROAD_W * 0.75) & (abs(own[:, 1] - p[1]) < CLEAR_H)).any():
                        ok = False
                        break
            if ok:
                best = (q, saved)
    if best:
        return best
    if not _relaxing:          # nothing clear inside the window: allow a little more saving, then a wider window
        keep = SAVE_MAX
        for cap, l2, h2 in ((keep * 1.6, lo, hi), (keep * 1.6, max(0.0, lo - 0.05), min(0.99, hi + 0.05)),
                            (max(keep, 200), max(0.0, lo - 0.08), min(0.99, hi + 0.08))):
            SAVE_MAX = cap
            try:
                r = best_shortcut(P, typ, l2, h2, h, chord_max, _relaxing=True)
            finally:
                SAVE_MAX = keep
            if r is not None:
                print("   Abkürzung %s %.2f-%.2f: im Fenster nichts frei, genommen %.2f-%.2f bis %d gespart" % (typ, lo, hi, l2, h2, cap))
                return r
        print("   WARNUNG: Abkürzung %s %.2f-%.2f ohne freien Weg - gerade Linie (prüfen!)" % (typ, lo, hi))
        return shortcut(P, typ, int(lo * n), int(min(hi, lo + 0.1) * n), h)
    return None


def shortcut(P, typ, ia, ib, h):
    n = len(P)
    A, B = P[ia], P[ib]
    q = []
    for t in np.linspace(0, 1, 24):
        p = A + (B - A) * t
        p[1] += h * SCALE * math.sin(math.pi * t)
        q.append(p)
    q = np.array(q)
    own = float(np.linalg.norm(np.diff(q, axis=0), axis=1).sum())
    main = float(np.linalg.norm(np.diff(P[ia:ib + 1], axis=0), axis=1).sum())
    return q, (main - own) / SCALE


def scaled(pts, f):
    out = []
    for w in pts:
        w = dict(w)
        if "helix" in w:
            cx, cz, rad, turns, rise = w["helix"]
            w["helix"] = (cx * f, cz * f, max(90, rad * f), turns, rise)
        else:
            w["x"], w["z"], w["r"] = w["x"] * f, w["z"] * f, w.get("r", 0) * f
        out.append(w)
    return out


def write_track(name, spec, fresh):
    raw = eight_points() if spec.get("eight") else spec["pts"]
    f = 1.0
    openr = bool(spec.get("open_route"))
    for _ in range(1 if openr else 4):               # plan view scaled to LAP_TARGET (heights stay); open routes as drawn
        C = expand(scaled(raw, f))
        P, parts = closed_spline(C, STEP, closed=not openr)
        f_used = f
        f *= spec.get("lap", LAP_TARGET) / (len(P) * STEP / SCALE)
    lap = len(P) * STEP / SCALE
    cross = crossings(P, STEP)
    low = [c for c in cross if c[1] < CLEAR_H]
    grade = np.degrees(np.arctan2(np.abs(np.diff(np.vstack([P, P[:1]])[:, 1])), STEP))
    sc = []
    for typ, lo, hi, h, *cm in spec["shortcuts"]:
        real = "kurz" in cm                                       # the type's real shortcut: shortest way
        cap = next((int(c[3:]) for c in cm if isinstance(c, str) and c.startswith("max")), None)   # "max140": saves at most
        cm = [c for c in cm if not isinstance(c, str)]
        finder = arc_shortcut if (spec.get("arc_shortcuts") and typ in ("speed", "fly") and not real) else best_shortcut
        global SAVE_MAX
        keep_max = SAVE_MAX
        SAVE_MAX = cap or SAVE_MAX
        q, saved = finder(P, typ, lo, hi, h, *cm)
        SAVE_MAX = keep_max
        sc.append({"type": typ, "pts": [[round(float(v), 1) for v in p] for p in q], "half_width": 18, "saved": round(saved),
                   "length": round(float(np.linalg.norm(np.diff(np.asarray(q), axis=0), axis=1).sum()) / SCALE)})
    forks = make_forks(P, spec.get("forks", []), f_used)
    opens = make_open(P, spec.get("open", []), f_used)
    d = os.path.join(LIB, name + "_bau")
    os.makedirs(d, exist_ok=True)
    tex = road_texture(spec["source"])
    # the road: ONE continuous band (no gaps in curves), texture per part
    texs = spec["road_tex"] if spec.get("road_tex") else [tex] * (max(parts) + 1)
    skip = spec["road_skip"](P, parts) if spec.get("road_skip") else None
    band = road_band(P, list(parts), skip=skip, closed=not openr)
    np.savez_compressed(os.path.join(d, "fahrbahn.npz"), **band)
    pieces = {"fahrbahn": {"kind": "raw", "name": "Fahrbahn (durchgehend)", "file": name + "_bau/fahrbahn.npz", "textures": texs}}
    placed = [{"piece": "fahrbahn", "pos": [0, 0, 0], "yaw": 0, "pitch": 0, "roll": 0, "scale": 1}]
    plan = {"version": 1, "name": name + "_bau", "style": "heroes", "scale": SCALE, "pieces": pieces, "placed": placed,
            "tint": {"color": spec["tint"], "amount": 0.18}}
    json.dump(plan, open(os.path.join(d, "bauplan.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    pts = [{"p": [round(float(q[0]), 2), round(float(q[1] + LIFT), 2), round(float(q[2]), 2)], "wl": 27, "wr": 27} for q in P]
    starts = [round(i * STEP / SCALE) for i in range(len(parts)) if i == 0 or parts[i] != parts[i - 1]]
    route = {"scale": SCALE, "units": "heroes", "name": spec["title"], "points": pts, "sections": [], "ramps": [], "rides": [],
             "rails": [], "shortcuts": sc, "forks": forks, "open": opens, "sky": "abend", "entwurf": {"teile": spec["parts"], "teil_ab": starts}}
    if openr:
        route["abschnitte"] = True                   # section track: exported without a lap, goal calls per section
    rp = os.path.join(d, "route.json")
    if not fresh:                                    # 2026-12-13: the build script's final dump merges it back
        import editor_schutz
        editor_schutz.baukasten_vorher(d)
    if os.path.exists(rp) and not fresh:
        old = json.load(open(rp))
        for k in ("rails", "ramps", "rides", "objects", "objects_auto", "models", "sections"):
            if k in old:
                route[k] = old[k]
    json.dump(route, open(rp, "w"), indent=1)
    meta = bk.bake(name + "_bau")
    print(f"{spec['title']:15s} Runde {lap:5.0f} (Ziel {LAP_MIN}-{LAP_MAX}), Höhen {P[:, 1].min() / SCALE:.0f}..{P[:, 1].max() / SCALE:.0f}, "
          f"steilste {grade.max():.0f}°, Kreuzungen {len(cross)} (zu flach {len(low)}), "
          f"Abkürzungen {', '.join('%s %+d (lang %d)' % (s['type'], s['saved'], s['length']) for s in sc)}, {meta['triangles']} Dreiecke")
    for k, fk in enumerate(forks):
        print(f"   Gabelung {k + 1}: Hauptweg {fk['main']}, anderer Weg {fk['len']}")
    # start grid: the riders line up 48 straight behind the start line - that spot must be on the road
    # (user test 2026-12-02: Mystic Jungle came into the start round a corner, the grid lay on a hill
    # beside the road, the riders never boarded and the lap did not count)
    d0 = P[1] - P[0]
    d0[1] = 0
    d0 /= np.linalg.norm(d0)
    grid = P[0] - d0 * 48 * SCALE
    off = float(np.min(np.hypot(P[1:, 0] - grid[0], P[1:, 2] - grid[2]))) / SCALE
    print(f"   Startgitter: {off:.1f} neben der Straße" + ("  <-- ZU WEIT (max. 10)" if off > 10 else " (ok)"))
    return {"name": name, "start_off": off, "spec": spec, "P": P, "parts": parts, "lap": lap, "short": sc, "low": low, "forks": forks, "open": opens}


TYPE_COL = {"speed": (60, 130, 255), "fly": (250, 200, 40), "power": (235, 60, 50)}   # Riders type colours
PART_COL = [(120, 220, 140), (190, 140, 255), (255, 160, 90), (90, 200, 240), (240, 230, 120)]


def sheet(results, out):
    from PIL import Image, ImageDraw, ImageFont
    Wd, Hh, PH = 620, 520, 150
    img = Image.new("RGB", (Wd * 3, (Hh + PH + 40) * 2), (22, 24, 30))
    try:
        font = ImageFont.truetype("segoeui.ttf", 18)
        small = ImageFont.truetype("segoeui.ttf", 13)
    except Exception:
        font = small = ImageFont.load_default()
    g = ImageDraw.Draw(img)
    for k, r in enumerate(results):
        ox, oy = (k % 3) * Wd, (k // 3) * (Hh + PH + 40)
        P, parts = r["P"], r["parts"]
        allp = np.concatenate([P] + [np.array(s["pts"]) for s in r["short"] + r.get("forks", [])])
        lo, hi = allp[:, [0, 2]].min(0), allp[:, [0, 2]].max(0)
        s = min((Wd - 60) / max(1, hi[0] - lo[0]), (Hh - 90) / max(1, hi[1] - lo[1]))

        def xy(q):
            return (ox + 30 + (q[0] - lo[0]) * s, oy + 50 + (hi[1] - q[2]) * s)
        g.text((ox + 14, oy + 10), f"{r['spec']['title']}  ({r['spec']['region']})  Runde {r['lap']:.0f}", fill=(235, 238, 245), font=font)
        n = len(P)
        order = sorted(range(n), key=lambda i: P[i, 1] + P[(i + 1) % n, 1])     # low first: overpasses on top
        for i in order:
            if r["spec"].get("open_route") and i == n - 1:
                continue
            g.line([xy(P[i]), xy(P[(i + 1) % n])], fill=PART_COL[parts[i]], width=8)
        for op in r.get("open", []):                       # open areas: wide sand-coloured plaza
            Lp, Rp = [], []
            for k, i in enumerate(range(op["ia"], op["ib"] + 1)):
                t = P[min(i + 1, n - 1), [0, 2]] - P[max(i - 1, 0), [0, 2]]
                t = t / (np.linalg.norm(t) + 1e-9)
                nr = np.array([t[1], -t[0]]) * op["half"][k]
                Lp.append(xy((P[i, 0] + nr[0], 0, P[i, 2] + nr[1])))
                Rp.append(xy((P[i, 0] - nr[0], 0, P[i, 2] - nr[1])))
            g.polygon(Lp + Rp[::-1], fill=(95, 110, 80))
            m = xy(P[(op["ia"] + op["ib"]) // 2])
            g.text((m[0] + op["width"] * s * SCALE / 2 + 6, m[1] - 8), "offen", fill=(235, 238, 245), font=small)
        for fk in r.get("forks", []):
            Q = fk["pts"]
            col = PART_COL[parts[fk["ia"]]]
            g.line([xy(q) for q in Q], fill=tuple(int(c * 0.75) for c in col), width=8)
            m = xy(Q[len(Q) // 2])
            g.text((m[0] + 8, m[1] - 8), f"G{r['forks'].index(fk) + 1}", fill=(235, 238, 245), font=small)
        for sh in r["short"]:
            g.line([xy(q) for q in sh["pts"]], fill=TYPE_COL[sh["type"]], width=3)
        a, b = xy(P[0]), xy(P[3])
        g.rectangle([a[0] - 6, a[1] - 6, a[0] + 6, a[1] + 6], fill=(255, 255, 255))
        g.line([a, (a[0] + (b[0] - a[0]) * 2, a[1] + (b[1] - a[1]) * 2)], fill=(255, 255, 255), width=3)
        for c in r["low"][:6]:
            q = xy(P[c[2]])
            g.ellipse([q[0] - 10, q[1] - 10, q[0] + 10, q[1] + 10], outline=(255, 40, 40), width=3)
        ly = oy + Hh - 16
        for i, nm in enumerate(r["spec"]["parts"]):
            g.rectangle([ox + 14 + i * 165, ly, ox + 28 + i * 165, ly + 10], fill=PART_COL[i])
            g.text((ox + 34 + i * 165, ly - 4), nm, fill=(200, 205, 215), font=small)
        py = oy + Hh + 10
        y = P[:, 1] / SCALE
        ylo, yhi = y.min() - 20, y.max() + 20
        g.rectangle([ox + 30, py, ox + Wd - 30, py + PH], outline=(70, 75, 90))
        pk = [(ox + 30 + i / n * (Wd - 60), py + PH - (yy - ylo) / (yhi - ylo) * PH) for i, yy in enumerate(y)]
        for i in range(n - 1):
            g.line([pk[i], pk[i + 1]], fill=PART_COL[parts[i]], width=3)
        g.text((ox + 34, py + 2), f"Höhenprofil, {y.max() - y.min():.0f} Höhenunterschied", fill=(160, 165, 180), font=small)
        txt = "   ".join(f"{dict(speed='Speed', fly='Flug', power='Power')[sh['type']]} spart {sh['saved']}" for sh in r["short"])
        g.text((ox + 34, py + PH + 6), txt, fill=(200, 205, 215), font=small)
    img.save(out)
    print("Übersicht ->", out)


def main():
    fresh = "--neu" in sys.argv
    names = [a for a in sys.argv[1:] if not a.startswith("--")] or list(TRACKS)
    res = [write_track(n, TRACKS[n], fresh) for n in names]
    if len(res) == len(TRACKS):
        sheet(res, os.path.join(LIB, "entwuerfe_verlauf.png"))


if __name__ == "__main__":
    main()
