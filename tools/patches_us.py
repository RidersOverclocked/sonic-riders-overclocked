"""Code patches for the US (GXEE8P) version of Sonic Riders Overclocked.

DOL patches are (address, [instruction words], [expected words] or None).
REL patches redirect existing `bl` relocations in _Main.rel to our code.

Mod section
-----------
All new code and data lives in an extra DOL text section placed where the OS
heap (arena) used to start; OSInit is patched so the arena starts behind it.
Memory map of the US DOL:
  bss ......... 0x80125E00 - 0x8021CFA4
  main stack .. 0x8021CFA4 - 0x8022CFA8 (unused part gets cleared at runtime!)
  debug stack . 0x8022CFA8 - 0x8022EFA8
  arena ....... 0x8022EFC0 (or 0x8022CFC0)  ->  now ARENA_LO
Lessons learned: do NOT reuse "unreferenced" functions as caves (0x800B6DC0
is Sofdec code reached through a computed pointer, broke the intro video) and
do NOT put code into the stack area (it is zeroed before main runs).

Layout of the mod section:
  +0x000  system language (code)
  +0x080  stage variant: sprintf wrapper (code)
  +0x180  music selection (code)
  +0x300  section stub (+ path ride hook)
  +0x5F0  variables
  +0x600  section boundaries
  +0x800  music tables + names (generated from musik/musik.json)
  +0x2000 path ride trigger code, +0x2400 ride trigger lists
  +0x2D00 Grand Prix, +0x2E00 main menu lock, +0x2FF0 VAR_MENU
  +0x3000 minimap code, +0x3100 minimap table (24 entries)
  +0x3400 course menu with scrolling (5 entries, 3 rows), +0x3700 VAR_SCROLL, +0x3704 VAR_MASKS
  +0x3720 map draw task fix (up to +0x3800)
  +0x3800 Grand Prix (5 cups x 8 races), +0x39C0 its stage table, +0x3A00 unlock everything
Track slots per region (2026-12-03, user: "3 lassen und scrollen"): entry 0 / 1 = the original
stages, entries 2 / 3 / 4 = the variant archives "<n>X" / "<n>Y" / "<n>Z" (variant m = 1 / 2 / 3).
"""
import os
import struct
import sys

# Future build (SR Future 1.2 base, 2026-12-14): Future patches _Main.rel at run time with ~1000 Gecko
# codes at FIXED addresses, so the REL must stay where Future loads it (0x803FBD00). Moving the arena
# start (US layout below) shifts the REL by 0x8040 and Future hangs on "Now Loading". So for Future the
# mod section goes to the top of MEM1 instead: arena start untouched, arenaHi lowered to the section
# (BootInfo arenaHi / FST measured at 0x817F9820, bi2 0x817F7820; margin ~0x77000 for FST growth).
FUTURE_LAYOUT = "--future" in sys.argv or os.environ.get("OC_FUTURE") == "1"
MOD_SECTION_SIZE = 0x8000                     # 0x7000 until 2026-12-15 evening (performance display), 0x6000 until 2026-12-15 (course menu texts), 0x4000 until 2026-12-06, 0x3800 until 2026-12-05
# The apploader does not load a DOL section that high (Dolphin did not even start the game, 14.12.), so the
# section is LOADED at MOD_STAGE as before and copied up by a small stub called from OSInit (arenaHi patch)
# before the arena is used. All code is built for its run-time address MOD_SECTION.
if FUTURE_LAYOUT:
    # 0x8177A000 first (14.12.): cost ~510 KB heap and Future is short of memory - riders on the big stages
    # (regions 1/4/7) got NaN start data. Now right below bi2/FST (check: future_fst_check), ~62 KB heap lost.
    MOD_SECTION = 0x817F0000 - MOD_SECTION_SIZE   # 0x817EA000, ArenaHi = MOD_SECTION
    MOD_STAGE = 0x8022F000                        # load address of the section in the DOL
    MOD_STUB = MOD_STAGE + MOD_SECTION_SIZE       # copy stub right behind the staged section
    ARENA_LO = None                               # arena start stays as Future has it
else:
    MOD_SECTION = 0x8022F000
    ARENA_LO = MOD_SECTION + MOD_SECTION_SIZE     # 0x80235000

SPRINTF = 0x8003A700
ADXT_START_FNAME = 0x8009A564
# Controller 1 as the game sees it (GameControllers, US 0x801AF9F0, 4 x 0x30, TE decomp controller.hpp):
# +8 held buttons. NOT the SI register 0xCC006404 any more: on a real GameCube reading the SI input
# buffer clears its "new data" flag, the game then misses its pad data (user 2026-12-03, GameCube:
# cup select hangs, no input in the race; Dolphin does not emulate that).
PAD_HELD = 0x801AF9F8
BTN_A, BTN_Z = 0x0001, 0x0800    # game button bits (andi.)
BTN_LEFT, BTN_RIGHT, BTN_DOWN, BTN_UP = 0x0040, 0x0080, 0x0020, 0x0010

LANG_CAVE = MOD_SECTION + 0x000
VARIANT_CAVE = MOD_SECTION + 0x080
MUSIC_CODE = MOD_SECTION + 0x180
SECTION_CODE = MOD_SECTION + 0x300
VAR_VARIANT = MOD_SECTION + 0x5F0      # variant of the loaded stage: 0 none, 1 "nX", 2 "nY", 3 "nZ"
VAR_SELECTED = MOD_SECTION + 0x5F4     # name of the chosen custom song, 0 = original
VAR_SECT = MOD_SECTION + 0x5F8         # section boundary list of the loaded stage, 0 = normal laps
SECTION_DATA = MOD_SECTION + 0x600     # 25 pointers (slot index 0-24) + boundary lists
VAR_RIDES = MOD_SECTION + 0x5FC        # ride trigger list of the loaded stage, 0 = none
MUSIC_DATA = MOD_SECTION + 0x800
RIDE_CODE = MOD_SECTION + 0x2000       # path rides ("Pfadfahrt")
VAR_MENU = MOD_SECTION + 0x2FF0        # variant chosen in the menu: 0 original, 1-3 = entry 2-4
RIDE_DATA = MOD_SECTION + 0x2400       # 25 pointers (slot index 0-24) + trigger lists
MAP_CODE = MOD_SECTION + 0x3000        # course minimap of the third tracks (2026-12-03)
MAP_TABLE = MOD_SECTION + 0x3100       # 24 x 28 bytes (slot index 1-24), like the game's own map table
MENU_CODE = MOD_SECTION + 0x3400       # course type menu: 5 entries in 3 scrolling rows
VAR_SCROLL = MOD_SECTION + 0x3700      # first entry shown in the top row
VAR_MASKS = MOD_SECTION + 0x3704       # 3 words: stages (bit n) with an "nX" / "nY" / "nZ" archive
VAR_MAPSAVE = MOD_SECTION + 0x3710     # 2 x 2 words: original map draw tasks of the swapped regions (task, parameter)
MAPFIX_CODE = MOD_SECTION + 0x3720     # map draw task swap for region-7 variants (up to +0x3800)
# The game draws each region's map with its own task, table cotsArrayMapTask$3226 in _Main.rel section 2
# (+0x2D08, 8 x (task, parameter)). Region 7 (Digital Dimension) uses DrawMap07_15_Task, which expects the
# original stage's animated "motion map" (OnlyDrawMotionMatMotMap07 reads a node list our exported maps do
# not have -> read from 0x28, crash on the GameCube: "The disc could not be read", user 2026-12-03,
# Data Highway). For the variants of region 7 the table entry gets region 8's task (DrawMap08_16_Task, works
# with our exports - SEGA Legends); every other stage load puts the original back.
# Region 3 (Egg Factory, DrawMap03_11_Task, 1960 bytes) likewise: GameCube test 2026-12-04, Moonlit copy in
# slot 3-4: the map was hardly drawn and Egg Factory's reactor stood in the level. Region 8's task there
# CRASHES while loading (Dolphin 2026-12-04: invalid read from 0x30, PC 0x80510980) - other Egg Factory
# code needs DrawMap03_11_Task, so region 3 keeps its own task (cause of the missing map still open).
# Kill height of the own tracks (2026-12-09, CPU test run): the game resets a rider below a per-stage height,
# table 0x809C75F4 in _Main.rel (20 floats: -500 for almost every stage, stage 1 Metal City -120, 17 -1000,
# 19 -50), read at 0x808162C0 (lfsx f0, r3, r0; r3 = table, r0 = CurrentStage * 4; then fcmpo with rider y +0x1E8
# and SetPlayerActionType Death). Our variants on stage 1 (slots 1-3 .. 1-5) inherited -120: City Escape riders
# died on the road. The hook keeps the original value for the originals (VAR_VARIANT 0) and reads the own
# track's height from KILL_TABLE (stage 1-8 x variant X/Y/Z).
KILL_SITE = 0x808162C0
LFSX_F0_R3_R0 = 0x7C03042E
KILL_CODE = MOD_SECTION + 0x3F00
# Robot hit sphere (2026-12-13, Mementos card, measured live): the EggRoboT / ColdRoboT hit sphere (tsColliInfo$1581,
# shared by 0x1B6C and 0x1CFC) has radius 1.4 at colli+0x58 - riders practically never touch it. On stage 7 variants
# the cave enlarges it to 3.5 (live test 7-5: robot state 8, rider tempo 0.65 -> 0.45). Site = stw r3,0x24(r29) right
# after CreateColli in the robot init (US static 0x809A60A4). Originals (VAR_VARIANT 0) and other stages keep 1.4.
# gs32Game_StageNo = _Main.rel bss + 0x17928 (runtime 0x8061AA28 = 7 on 7-5, checked live).
ROBO_SITE = 0x809A60A4
STW_R3_24_R29 = 0x907D0024
ROBO_CODE = MOD_SECTION + 0x3E80        # up to FARB_CODE
ROBO_STAGE_BSS = 0x17928
ROBO_RADIUS = 0x40600000                # 3.5f
# Lane / colour switch at the leader (2026-12-13, Mementos card): DrawMap07_15 switches the lane (gsStObj+0x90 += 1)
# only when +0x94 is set (leader passed sub 1) AND every rider's byte +0x98[i] is 0 (all riders passed) - the loop ORs
# the bytes into r3, then cmplwi r3,0 / bne at 0x8090D80C. On variants the cave clears r3, so the switch comes as soon
# as the leader passes the gate (measured before: 0.4-1.4 s later with the last rider). Originals (Digital
# Dimension, VAR_VARIANT 0) unchanged; tracks without a type-12 zone never set +0x94.
FARB_SITE = 0x8090D80C
CMPLWI_R3_0 = 0x28030000
# Map node toggles of DrawMap08_16 (17.12., Strecken-Karte, live in Dolphin): SEGA Carnival's draw task switches fixed
# nodes of the divided map (gpsObject_DivMap): set A chunk 7 nodes 1<->2 + chunks 3/4 nodes 2<->3, set B chunks 3/6/10
# nodes 1<->2. Our chunks are root + one node per area -> chunk 7 (area G) vanished on Data Highway 7-3 (region 7 uses
# DrawMap08_16 via MAP_REGION_SWAP) and SEGA Legends 8-3, and nodes 2/3 lay behind the node array (foreign memory).
# On variants the cave skips the whole toggle block (site cmplwi r0,0 -> continue at the join point +0x1A4).
DIVMAP_SITE = 0x8090F514                 # cmplwi r0, 0 in DrawMap08_16 (static, module at 0x80800000)
DIVMAP_JOIN = 0x8090F6B8                 # lbz r3, 0x14(r31): first instruction after both toggle sets
CMPLWI_R0_0 = 0x28000000
DIVMAP_CODE = MOD_SECTION + 0x3E40       # up to ROBO_CODE (16 words)
FARB_CODE = MOD_SECTION + 0x3EE0        # 7 words, up to KILL_CODE
KILL_TABLE = MOD_SECTION + 0x3F80       # 24 floats: (stage - 1) * 3 + (variant - 1), up to +0x3FE0
# crowd ambience (16.12.): the race start plays SNDF_SeqIdPlay(0x3C) for stage 5 (Sand Ruins colosseum) and 13;
# our variant tracks on stage 5 that are no colosseum (Hyrule 5-4) skip it. Code up to +0x4000.
CROWD_CODE = MOD_SECTION + 0x3FE0
CROWD_SITE = 0x8083CF90                 # bl SNDF_SeqIdPlay, stage-5 branch of the race start (REL)
SNDF_SEQIDPLAY = 0x80088E9C
KILL_DEFAULT = -500.0
MAP_TABLE_SEC2 = 0x2D08
MAP_REGION_SWAP = {7: 8}                # at most 2 regions (VAR_MAPSAVE holds 4 words)
SLOT_INDEX_MAX = 24                    # slot index = stage + 8 * (variant - 1): X 1-8, Y 9-16, Z 17-24
VARIANT_LETTERS = "XYZ"


# ------------------------------------------------------------ tiny assembler
def _d(op, rt, ra, imm):
    return (op << 26) | (rt << 21) | (ra << 16) | (imm & 0xFFFF)


def _x(rt, ra, rb, xo, rc=0):
    return (31 << 26) | (rt << 21) | (ra << 16) | (rb << 11) | (xo << 1) | rc


def ha(v): return ((v + 0x8000) >> 16) & 0xFFFF
def lo(v): return v & 0xFFFF


def lis(rt, imm): return _d(15, rt, 0, imm)
def ori(ra, rs, imm): return _d(24, rs, ra, imm)
def addi(rt, ra, imm): return _d(14, rt, ra, imm)
def addis(rt, ra, imm): return _d(15, rt, ra, imm)
def li(rt, imm): return addi(rt, 0, imm)
def mulli(rt, ra, imm): return _d(7, rt, ra, imm)
def lbz(rt, d, ra): return _d(34, rt, ra, d)
def lwz(rt, d, ra): return _d(32, rt, ra, d)
def stw(rs, d, ra): return _d(36, rs, ra, d)
def stb(rs, d, ra): return _d(38, rs, ra, d)
def stwu(rs, d, ra): return _d(37, rs, ra, d)
def cmplwi(ra, imm): return _d(10, 0, ra, imm)
def cmpwi(ra, imm): return _d(11, 0, ra, imm)
def andis_(ra, rs, imm): return _d(29, rs, ra, imm)
def andi_(ra, rs, imm): return _d(28, rs, ra, imm)
def slwi(ra, rs, n): return (21 << 26) | (rs << 21) | (ra << 16) | (n << 11) | ((31 - n) << 1)
def clrlwi(ra, rs, n): return (21 << 26) | (rs << 21) | (ra << 16) | (n << 6) | (31 << 1)
def srw(ra, rs, rb): return _x(rs, ra, rb, 536)
def add(rt, ra, rb): return _x(rt, ra, rb, 266)
def subf(rt, ra, rb): return _x(rt, ra, rb, 40)          # rt = rb - ra
def mullw(rt, ra, rb): return _x(rt, ra, rb, 235)
def divwu(rt, ra, rb): return _x(rt, ra, rb, 459)
def lwzx(rt, ra, rb): return _x(rt, ra, rb, 23)
def mr(ra, rs): return _x(rs, ra, rs, 444)               # or ra, rs, rs
def lhz(rt, d, ra): return _d(40, rt, ra, d)
def lfs(ft, d, ra): return _d(48, ft, ra, d)
def stfs(fs, d, ra): return _d(52, fs, ra, d)
def fcmpu(fa, fb): return (63 << 26) | (fa << 16) | (fb << 11)          # cr0
def fsubs(ft, fa, fb): return (59 << 26) | (ft << 21) | (fa << 16) | (fb << 11) | (20 << 1)
def fmuls(ft, fa, fc): return (59 << 26) | (ft << 21) | (fa << 16) | (fc << 6) | (25 << 1)
def fmadds(ft, fa, fc, fb): return (59 << 26) | (ft << 21) | (fa << 16) | (fb << 11) | (fc << 6) | (29 << 1)  # fa*fc+fb
def extsh(ra, rs): return _x(rs, ra, 0, 922)
def extsb_(ra, rs): return _x(rs, ra, 0, 954)
def mtctr(rs): return (31 << 26) | (rs << 21) | (0x120 << 11) | (467 << 1)
def bctr(): return 0x4E800420
def bctrl(): return 0x4E800421
def mflr(rt): return (31 << 26) | (rt << 21) | (0x100 << 11) | (339 << 1)
def mtlr(rs): return (31 << 26) | (rs << 21) | (0x100 << 11) | (467 << 1)
def mftb(rt): return (31 << 26) | (rt << 21) | (0x188 << 11) | (371 << 1)
def blr(): return 0x4E800020
def bl(src, dst): return (18 << 26) | ((dst - src) & 0x03FFFFFC) | 1
def b_(src, dst): return (18 << 26) | ((dst - src) & 0x03FFFFFC)
def _bc(bo, bi, src, dst):
    if not -0x8000 <= dst - src < 0x8000:             # 16-bit field: a far target silently jumped elsewhere (2026-12-15)
        raise ValueError("bedingter Sprung zu weit: %#x -> %#x" % (src, dst))
    return (16 << 26) | (bo << 21) | (bi << 16) | ((dst - src) & 0xFFFC)
def ble(src, dst): return _bc(4, 1, src, dst)
def blt(src, dst): return _bc(12, 0, src, dst)
def bge(src, dst): return _bc(4, 0, src, dst)
def bgt(src, dst): return _bc(12, 1, src, dst)
def beq(src, dst): return _bc(12, 2, src, dst)
def bne(src, dst): return _bc(4, 2, src, dst)


NOP = 0x60000000


class Asm:
    """Assembles a list of words / labels / ('branch', fn, label) at a fixed address."""

    def __init__(self, base):
        self.base, self.items, self.labels = base, [], {}

    def __call__(self, *words):
        self.items.extend(words)
        return self

    def label(self, name):
        self.labels[name] = self.base + 4 * len(self.items)
        return self

    def br(self, fn, target):
        self.items.append((fn, target))
        return self

    def words(self):
        out = []
        for i, w in enumerate(self.items):
            pc = self.base + 4 * i
            if isinstance(w, tuple):
                fn, target = w
                dst = self.labels[target] if isinstance(target, str) else target
                w = fn(pc, dst)
            out.append(w)
        return out


# ------------------------------------------------ system language detection
# The PAL release sets the game language from the console's SRAM language at
# boot (main.dol 0x8000635C). The US release dropped that block and always
# starts in English. This restores the PAL behaviour.
# SRAM cache (OSSram) in the US DOL: 0x801B31A0, language byte at +0x12.
# Game language variable: r13-0x7FE0 (0x8021B8E0), index into "JEFGSI".
# SRAM language: 0 EN, 1 DE, 2 FR, 3 ES, 4 IT, 5 NL -> game 1,3,2,4,5,1.
LANG_HOOK = 0x80006370      # original: addi r0, r31, 0x18
LANG_MAP = 0x00154231       # nibble i = game language for SRAM language i


def _lang_cave():
    a = Asm(LANG_CAVE)
    a(lis(4, 0x801B), lbz(3, 0x31B2, 4), cmplwi(3, 5)).br(ble, "ok")
    a(li(3, 0)).label("ok")
    a(lis(4, LANG_MAP >> 16), ori(4, 4, LANG_MAP & 0xFFFF), slwi(3, 3, 2), srw(4, 4, 3), clrlwi(3, 4, 28))
    a(stw(3, -0x7FE0, 13), addi(0, 31, 0x18), blr())
    return a.words()


# --------------------------------------------------------- stage variants
# LoadArchiveBinaryInGame (_Main.rel) builds the stage archive name with
# sprintf(buf, "%d", stageNo) and then appends 'M'/'V' for 2/3-4 players.
# That sprintf call is redirected to this wrapper: if Z is held on controller
# 1 and the stage has a variant (bit in VARIANT_MASK), it appends 'X'
# -> "1X", "1XM", "1XV" and sets VAR_VARIANT for the music selection.
# All region-specific code keeps working because the stage number itself is
# unchanged.
def _variant_cave():
    a = Asm(VARIANT_CAVE)
    a(stwu(1, -0x20, 1), mflr(0), stw(0, 0x24, 1), stw(3, 0x08, 1), stw(5, 0x0C, 1))
    if DEBUG_REL_BASE:   # read from (module base - 0x80000000); LR = static 0x8083E284 + offset
        a(lis(6, ha(DEBUG_FLAG)), lwz(7, lo(DEBUG_FLAG), 6), cmpwi(7, 0)).br(bne, "nodebug")
        a(li(7, 1), stw(7, lo(DEBUG_FLAG), 6), mr(12, 0))
        d = (-0x8003E284) & 0xFFFFFFFF
        a(addis(12, 12, ha(d)), addi(12, 12, lo(d) - 0x10000 if lo(d) & 0x8000 else lo(d)), lwz(7, 0, 12))
        a.label("nodebug")
        a(lwz(3, 0x08, 1), lwz(5, 0x0C, 1))
    a.br(bl, SPRINTF)                                   # r3 = length
    a(lis(6, ha(VAR_VARIANT)), li(0, 0), stw(0, lo(VAR_VARIANT), 6), stw(0, lo(VAR_SECT), 6), stw(0, lo(VAR_RIDES), 6))
    a(lis(4, ha(VAR_MENU)), lwz(4, lo(VAR_MENU), 4), cmpwi(4, 0)).br(bne, "chosen")   # menu entry 2-4
    a(lis(4, ha(PAD_HELD)), lwz(4, lo(PAD_HELD), 4), andi_(4, 4, BTN_Z)).br(beq, "done")
    a(li(4, 1))                                         # Z held while loading: "nX"
    a.label("chosen")                                   # r4 = variant 1-3
    a(cmplwi(4, 3)).br(bgt, "done")
    a(lwz(7, 0x0C, 1), slwi(8, 4, 2), lis(9, ha(VAR_MASKS - 4)), addi(9, 9, lo(VAR_MASKS - 4)), lwzx(8, 9, 8))
    a(srw(8, 8, 7), andi_(8, 8, 1)).br(beq, "done")
    a(stw(4, lo(VAR_VARIANT), 6), addi(11, 4, ord("X") - 1))         # r11 = suffix letter
    # section boundaries / path rides of this slot (0 = ordinary laps / none); index = stage + 8 * (variant - 1)
    a(addi(10, 4, -1), slwi(10, 10, 3), add(10, 10, 7), cmplwi(10, SLOT_INDEX_MAX)).br(bgt, "nosect")
    a(slwi(8, 10, 2), lis(9, ha(SECTION_DATA)), addi(9, 9, lo(SECTION_DATA)), lwzx(8, 9, 8), stw(8, lo(VAR_SECT), 6))
    a(slwi(8, 10, 2), lis(9, ha(RIDE_DATA)), addi(9, 9, lo(RIDE_DATA)), lwzx(8, 9, 8), stw(8, lo(VAR_RIDES), 6))
    a.label("nosect")
    a(lwz(4, 0x08, 1), add(4, 4, 3), stb(11, 0, 4), li(0, 0), stb(0, 1, 4), addi(3, 3, 1))
    a.label("done")
    a(stw(3, 0x10, 1), lwz(3, 0x0C, 1)).br(bl, MAPFIX_CODE)      # r3 = stage number
    a(lwz(3, 0x10, 1))
    a(lwz(0, 0x24, 1), mtlr(0), addi(1, 1, 0x20), blr())
    words = a.words()
    if VARIANT_CAVE + 4 * len(words) > MUSIC_CODE:
        raise ValueError("variant code too large")
    return words


def _mapfix_code(keep=()):
    """r3 = stage number of the archive being loaded; uses r9-r12 only. keep: {(region, variant 1-3)} that keep
    their own region's draw task (Mementos 7-5 needs DrawMap07_15: the lane switch of Digital Dimension sits in it,
    WISSEN "Rundenwechsel", 2026-12-12)"""
    a = Asm(MAPFIX_CODE)
    a(lis(10, 0x8000), lwz(10, 0x30C8, 10), cmpwi(10, 0)).br(beq, "ret")      # first module = _Main.rel
    a(lwz(10, 0x10, 10), lwz(10, 0x10, 10), addi(10, 10, MAP_TABLE_SEC2))     # section 2 + table offset
    a(lis(9, ha(VAR_MAPSAVE)), addi(9, 9, lo(VAR_MAPSAVE)))
    swaps = sorted(MAP_REGION_SWAP.items())
    assert len(swaps) <= 2
    a(lwz(11, 0, 9), cmpwi(11, 0)).br(bne, "saved")
    for k, (r, _t) in enumerate(swaps):                                        # keep the own entries once
        o = 8 * (r - 1)
        a(lwz(11, o, 10), stw(11, 8 * k, 9), lwz(11, o + 4, 10), stw(11, 8 * k + 4, 9))
    a.label("saved")
    for k, (r, _t) in enumerate(swaps):                                        # originals back
        o = 8 * (r - 1)
        a(lwz(11, 8 * k, 9), stw(11, o, 10), lwz(11, 8 * k + 4, 9), stw(11, o + 4, 10))
    a(lis(11, ha(VAR_VARIANT)), lwz(11, lo(VAR_VARIANT), 11), cmpwi(11, 0)).br(beq, "ret")
    for k, (r, t) in enumerate(swaps):                                         # variant: other region's task
        o, ot = 8 * (r - 1), 8 * (t - 1)
        a(cmpwi(3, r)).br(bne, "next%d" % k)
        for v in sorted(v for rr, v in keep if rr == r):                       # r11 = VAR_VARIANT
            a(cmpwi(11, v)).br(beq, "ret")
        a(lwz(11, ot, 10), stw(11, o, 10), lwz(11, ot + 4, 10), stw(11, o + 4, 10), blr())
        a.label("next%d" % k)
    a.label("ret")
    a(blr())
    words = a.words()
    if MAPFIX_CODE + 4 * len(words) > MAPIDX_CODE:
        raise ValueError("map fix code too large")
    return words


# Rundenwechsel (WISSEN 10.28): DrawMap07_15 draws per camera only the map whose index is in gsStObj+0x88+k
# (0 = group 0x67, 1/2 = the 0x6C groups; Digital Dimension's gimmicks set it). The lane switch hides nodes
# 3/4/5 of map 1, so our kept variants draw map 1 from the start: the init `stw r0,0x88(r5)` (r0 = 0) calls
# this code, which stores 0x01010101 instead while a variant is loaded (only kept variants reach DrawMap07).
MAPIDX_CODE = MAPFIX_CODE + 0xC0         # 8 words up to MOD_SECTION + 0x3800
MAPIDX_SITE = 0x8090D700                 # REL: DrawMap07_15 init, stw r0,0x88(r5)


def _mapidx_code():
    a = Asm(MAPIDX_CODE)
    a(lis(12, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 12), cmpwi(12, 0)).br(beq, "st")
    a(lis(0, 0x0101), ori(0, 0, 0x0101))
    a.label("st")
    a(stw(0, 0x88, 5), blr())
    words = a.words()
    if MAPIDX_CODE + 4 * len(words) > MOD_SECTION + 0x3800:
        raise ValueError("map index code too large")
    return words


# --------------------------------------------------------- section tracks
# Mario Kart style "sections": a stage whose race counts a lap at fixed course
# distances (CPath segment +0x24 = distance from the start line) instead of
# only at the start/goal line. The game's own goal routine is called at each
# boundary, so lap times, announcer, final lap and the finish work as usual.
#
# ChackStartGoal(cpath r3, player r4, old segment r5) runs after every segment
# search (new segment = player+0x5E6). Both calls (COM 0x8089F6BC, user
# 0x808A67D0, both inside _Main.rel section 1) get a new REL24 relocation to a
# stub here. The stub derives the module's load offset from LR and calls
# LandColliReaction_Goal (as ChackStartGoal does for race modes) when a
# boundary was crossed forwards, then tail-calls the original ChackStartGoal.
# geGame_Mode lives in the module's bss, so its address is decoded from the
# relocated `lis/lwz` pair inside ChackStartGoal at runtime.
CHACK_START_GOAL = 0x8089F92C          # static addresses (module loaded at 0x80800000)
LAND_COLLI_GOAL = 0x808A06DC
MODE_INSN = 0x8089F9D8                 # lis r3, geGame_Mode@ha / lwz r7, @l(r3)
SECTION_SITES = (0x8089F6BC, 0x808A67D0)
RACE_MODES = (100, 600, 700, 800)
MAX_STEP = 300.0                       # bigger jumps (respawn, warps) never count


# Lap time (1.0.1, 2026-12-18): ChackStartGoal records the lap time itself BEFORE it calls
# LandColliReaction_Goal (US 0x8089FB60-0x8089FCB8): player+0xBF0+4*lap = race time (minus +0xD80 from lap 2
# on; with gsGame+3 set the player's own timer +0xFF8), +0xD80 = race time, timer +0xFF8 = 0, +0x102B = lap.
# A goal call from the section stub skipped that -> no lap times on section tracks ("Rekord" stays 0,
# SEGA Legends). The stub now does the same before each goal call. gsGame and gs32Game_StageNo live in the
# module's bss -> decoded from relocated lis/addi pairs inside ChackStartGoal.
GSGAME_INSN = 0x8089F980               # lis r3, gsGame@ha ; (+8) addi r30, r3, gsGame@l
STAGENO_INSN = 0x8089FBA4              # lis r4, gs32Game_StageNo@ha ; (+4) addi r4, r4, @l
GUARDIAN_STAGE = 15                    # Babylon Guardian: no lap times in race modes (as the game)
GUARDIAN_MODES = (100, 200, 600, 700)


def _pair_addr(a, insn, second, reg, tmp):
    """reg = address decoded from the relocated lis (insn) / addi|lwz (insn+second) pair; r12 = load offset"""
    a(lis(reg, ha(insn)), addi(reg, reg, lo(insn)), add(reg, reg, 12))
    a(lwz(tmp, second, reg), lwz(reg, 0, reg), slwi(reg, reg, 16), extsh(tmp, tmp), add(reg, reg, tmp))


def _lap_time_record(a):
    """player in 0x0C(r1), load offset in 0x14(r1); uses r0, r3-r5, r7-r9, r11, r12"""
    a(lwz(4, 0x0C, 1), lwz(12, 0x14, 1))
    _pair_addr(a, MODE_INSN, 4, 8, 9)                    # r8 = &geGame_Mode (detail at +4)
    a(lwz(9, 0, 8), lwz(11, 4, 8), subf(11, 9, 11), cmpwi(11, 4)).br(bge, "lt_skip")
    a(lbz(3, 0x102A, 4), lbz(5, 0x102B, 4), cmpw(3, 5)).br(ble, "lt_skip")
    _pair_addr(a, STAGENO_INSN, 4, 8, 11)
    a(lwz(8, 0, 8), cmpwi(8, GUARDIAN_STAGE)).br(bne, "lt_ok")
    for m in GUARDIAN_MODES:
        a(cmpwi(9, m)).br(beq, "lt_skip")
    a.label("lt_ok")
    _pair_addr(a, GSGAME_INSN, 8, 8, 11)                 # r8 = &gsGame (race time: +0 1/100 s, +1 s, +2 min)
    a(lbz(9, 1, 8), mulli(9, 9, 100), lbz(11, 2, 8), mulli(11, 11, 6000), add(9, 9, 11), lbz(11, 0, 8), add(9, 9, 11))
    a(slwi(5, 3, 2), add(5, 5, 4))                       # r5 = player + 4 * lap
    a(lbz(11, 3, 8), cmpwi(11, 0)).br(bne, "lt_own")
    a(stw(9, 0xBF0, 5), cmpwi(3, 1)).br(ble, "lt_after")
    a(lwz(11, 0xD80, 4), subf(0, 11, 9), stw(0, 0xBF0, 5)).br(b_, "lt_after")
    a.label("lt_own")
    a(lbz(11, 0xFF9, 4), mulli(11, 11, 100), lbz(0, 0xFFA, 4), mulli(0, 0, 6000), add(11, 11, 0))
    a(lbz(0, 0xFF8, 4), add(11, 11, 0), stw(11, 0xBF0, 5))
    a.label("lt_after")
    a(stw(9, 0xD80, 4), li(0, 0), stw(0, 0xFF8, 4), stb(3, 0x102B, 4))
    a.label("lt_skip")


def _section_code(sites, maxstep_addr, settings=False):
    a = Asm(SECTION_CODE)
    for i, site in enumerate(sites):
        a.label("stub%d" % i)
        a(mflr(12), lis(11, ha(site + 4)), addi(11, 11, lo(site + 4)), subf(12, 11, 12))   # r12 = load offset
        a.br(b_, "common")
    a.label("common")
    a(stwu(1, -0x40, 1), mflr(0), stw(0, 0x44, 1))
    a(stw(3, 0x08, 1), stw(4, 0x0C, 1), stw(5, 0x10, 1), stw(12, 0x14, 1))
    a.br(bl, RIDE_CODE)                                  # path ride triggers (r4 player, r12 offset)
    a(lwz(3, 0x08, 1), lwz(4, 0x0C, 1), lwz(5, 0x10, 1), lwz(12, 0x14, 1))
    if settings:                                         # settings menu: air / rings / autopilot (r4 player)
        a.br(bl, settings)
        a(lwz(3, 0x08, 1), lwz(4, 0x0C, 1), lwz(5, 0x10, 1), lwz(12, 0x14, 1))
    a(lis(6, ha(VAR_SECT)), lwz(6, lo(VAR_SECT), 6), cmpwi(6, 0)).br(beq, "orig")
    # game mode: decode the relocated lis/lwz pair
    a(lis(7, ha(MODE_INSN)), addi(7, 7, lo(MODE_INSN)), add(7, 7, 12))
    a(lwz(8, 0, 7), lwz(9, 4, 7), slwi(8, 8, 16), extsh(9, 9), add(8, 8, 9), lwz(8, 0, 8))
    for m in RACE_MODES:
        a(cmpwi(8, m)).br(beq, "race")
    a.br(b_, "orig")
    a.label("race")
    a(lwz(7, 0x0C, 3))                                   # segment table
    a(mulli(8, 5, 0x30), add(8, 7, 8), lfs(1, 0x24, 8))  # f1 = distance of old segment
    a(lhz(9, 0x5E6, 4), mulli(9, 9, 0x30), add(9, 7, 9), lfs(2, 0x24, 9))   # f2 = new
    a(fsubs(4, 2, 1), lis(9, ha(maxstep_addr)), lfs(5, lo(maxstep_addr), 9), fcmpu(4, 5)).br(bge, "orig")
    a(stfs(1, 0x18, 1), stfs(2, 0x1C, 1))
    a(lwz(10, 0, 6), addi(6, 6, 4))                      # count, first boundary
    a.label("loop")
    a(cmpwi(10, 0)).br(beq, "orig")
    a(lfs(1, 0x18, 1), lfs(2, 0x1C, 1), lfs(3, 0, 6))
    a(fcmpu(1, 3)).br(bge, "next")                       # old >= boundary
    a(fcmpu(2, 3)).br(blt, "next")                       # new <  boundary
    a(stw(6, 0x20, 1), stw(10, 0x24, 1))
    _lap_time_record(a)
    a(lwz(3, 0x08, 1), lwz(4, 0x0C, 1), lwz(12, 0x14, 1))
    a(lis(11, ha(LAND_COLLI_GOAL)), addi(11, 11, lo(LAND_COLLI_GOAL)), add(11, 11, 12), mtctr(11), bctrl())
    a(lwz(6, 0x20, 1), lwz(10, 0x24, 1))
    a.label("next")
    a(addi(6, 6, 4), addi(10, 10, -1)).br(b_, "loop")
    a.label("orig")
    a(lwz(3, 0x08, 1), lwz(4, 0x0C, 1), lwz(5, 0x10, 1), lwz(12, 0x14, 1))
    a(lis(11, ha(CHACK_START_GOAL)), addi(11, 11, lo(CHACK_START_GOAL)), add(11, 11, 12))
    a(lwz(0, 0x44, 1), mtlr(0), addi(1, 1, 0x40), mtctr(11), bctr())
    words = a.words()
    if SECTION_CODE + 4 * len(words) > VAR_VARIANT:
        raise ValueError("section code too large")
    return words, [a.labels["stub%d" % i] for i in range(len(sites))]


def _section_data(sections):
    """sections: {slot index: [boundary distance, ...]} -> words at SECTION_DATA, address of MAX_STEP"""
    n = SLOT_INDEX_MAX + 1
    words = [0] * n
    lists = []
    p = SECTION_DATA + 4 * n
    for st in range(n):
        b = sections.get(st)
        if b:
            words[st] = p
            lists += [len(b)] + [struct.unpack(">I", struct.pack(">f", x))[0] for x in b]
            p += 4 * (1 + len(b))
    maxstep = p
    words += lists + [struct.unpack(">I", struct.pack(">f", MAX_STEP))[0]]
    if SECTION_DATA + 4 * len(words) > MUSIC_DATA:
        raise ValueError("section data too large")
    return words, maxstep


# ---------------------------------------------------------- path rides
# "Pfadfahrt": the player is moved along an object path (archive group 0xC9) by
# the game's own ActionPathMove_Task - the routine behind the Green Cave
# centipede ride, without the centipede. Called from the section stub for every
# player after the course segment search. A ride starts when the player is
# inside a trigger sphere and not in a gimmick (player+0x1032 == 0):
#   PathInit_Object(player+0x5EC, gpsPath[1], path, 1)
#   task = TaskCreate(ActionPathMove_Task, 0x3A98, 1)   (new tasks start in state 2)
#   work: +0 player, +0x10 path id
# The task sets the rider up, follows the B-spline, and at the end hands the
# player back in the air with the game's exit speed.
# gpsPath lives in the module's bss -> decoded from the relocated lis/addi pair
# in WaitRide_Centipede. Static US addresses (module at 0x80800000):
PATH_INIT_OBJECT = 0x80865FF4
ACTION_PATH_MOVE = 0x808E328C
GPSPATH_INSN = 0x808E2C90              # lis r3, gpsPath@ha ; +8: addi r4, r3, gpsPath@l
TASK_CREATE = 0x800E2724               # main.dol
POS = 0x1E4                            # player position
RIDE_ENTRY = 20                        # x, y, z, radius^2 (f32), path id (u32)
# Debug aid: once per boot, read from (module base - 0x80000000). Dolphin then shows
# "Invalid read from 0x00XXXXXX" -> the module is loaded at 0x80XXXXXX.
DEBUG_REL_BASE = False
DEBUG_FLAG = MOD_SECTION + 0x23F0


def _ride_code(stamp=False):
    a = Asm(RIDE_CODE)
    if stamp:                                            # performance display: "race running" (gu32GameCnt)
        a(lis(11, ha(GAME_CNT)), lwz(0, lo(GAME_CNT), 11), lis(11, ha(PV + PV_RACE)), stw(0, lo(PV + PV_RACE), 11))
    a(lis(6, ha(VAR_RIDES)), lwz(6, lo(VAR_RIDES), 6), cmpwi(6, 0)).br(beq, "ret")
    a(lbz(0, 0x1032, 4), cmpwi(0, 0)).br(bne, "ret")
    a(stwu(1, -0x40, 1), mflr(0), stw(0, 0x44, 1), stw(31, 0x3C, 1), stw(30, 0x38, 1), stw(29, 0x34, 1))
    a(mr(31, 4), mr(30, 12), lwz(10, 0, 6), addi(6, 6, 4))
    a.label("loop")
    a(cmpwi(10, 0)).br(beq, "done")
    a(lfs(1, 0, 6), lfs(0, POS, 31), fsubs(1, 1, 0), fmuls(1, 1, 1))
    a(lfs(2, 4, 6), lfs(0, POS + 4, 31), fsubs(2, 2, 0), fmadds(1, 2, 2, 1))
    a(lfs(2, 8, 6), lfs(0, POS + 8, 31), fsubs(2, 2, 0), fmadds(1, 2, 2, 1))
    a(lfs(2, 12, 6), fcmpu(1, 2)).br(blt, "hit")
    a(addi(6, 6, RIDE_ENTRY), addi(10, 10, -1)).br(b_, "loop")
    a.label("hit")
    a(lwz(29, 16, 6), li(0, 3), stb(0, 0x1032, 31))
    a(lis(7, ha(GPSPATH_INSN)), addi(7, 7, lo(GPSPATH_INSN)), add(7, 7, 30))
    a(lwz(8, 0, 7), lwz(9, 8, 7), slwi(8, 8, 16), extsh(9, 9), add(8, 8, 9), lwz(4, 4, 8))
    a(addi(3, 31, 0x5EC), mr(5, 29), li(6, 1))
    a(lis(11, ha(PATH_INIT_OBJECT)), addi(11, 11, lo(PATH_INIT_OBJECT)), add(11, 11, 30), mtctr(11), bctrl())
    a(lis(3, ha(ACTION_PATH_MOVE)), addi(3, 3, lo(ACTION_PATH_MOVE)), add(3, 3, 30), li(4, 0x3A98), li(5, 1))
    a.br(bl, TASK_CREATE)
    a(lwz(3, 0x10, 3), li(0, 0))
    a(*[stw(0, k, 3) for k in range(0, 0x18, 4)])
    a(stw(31, 0, 3), stw(29, 0x10, 3))
    a.label("done")
    a(lwz(29, 0x34, 1), lwz(30, 0x38, 1), lwz(31, 0x3C, 1), lwz(0, 0x44, 1), mtlr(0), addi(1, 1, 0x40))
    a.label("ret")
    a(blr())
    words = a.words()
    if RIDE_CODE + 4 * len(words) > RIDE_DATA:
        raise ValueError("ride code too large")
    return words


def _ride_data(rides):
    """rides: {slot index: [(x, y, z, radius, path id), ...]} (Riders units) -> words at RIDE_DATA"""
    f = lambda x: struct.unpack(">I", struct.pack(">f", x))[0]
    n = SLOT_INDEX_MAX + 1
    words, lists, p = [0] * n, [], RIDE_DATA + 4 * n
    for st in range(n):
        r = rides.get(st)
        if r:
            words[st] = p
            lists.append(len(r))
            for x, y, z, rad, pid in r:
                lists += [f(x), f(y), f(z), f(rad * rad), pid]
            p += 4 * (1 + RIDE_ENTRY // 4 * len(r))
    words += lists
    if RIDE_DATA + 4 * len(words) > GP_CODE:
        raise ValueError("ride data too large")
    return words


# ---------------------------------------------------------- course type menu
# CourseSelect_Task (stage choice of a region: hero / babylon) toggles the
# selection byte work+0x1A with `xori r0,r0,1` and derives the stage number
# (region+1, babylon region+9). TM2D_CourseTypeSelect draws the panel. Its object has six
# part swap slots: replacement part at +0x88 + 2i, source part at +0x94 + 2i (state 0 of the
# game: 0x11 -> hero image, 0x19 -> babylon image, 0x6F -> hero name, 0x77 -> babylon name;
# tcoau8CourseImageTexNo = 0x11 + region, tcoau8CourseNameTexNo2 = 0x6F + region, babylon + 8).
#
# Scrolling list (2026-12-03, user: "Wir können auch 3 lassen und scrollen"): MENU_ENTRIES entries
# (2 originals + variants X, Y, Z) in the scene's three rows. VAR_SCROLL = entry in the top row,
# kept so that the cursor stays visible. The scene object (tools/menu_variant.three_rows) draws
# the rows with their own placeholder parts ROW_PARTS (3 names + 1 image), which never appear as
# a replacement, so the six slots map them every frame:
#   row k name  -> name of entry VAR_SCROLL + k,  image -> image of the chosen entry
#   animation (obj+0x50) = row of the cursor + 1 (highlight)
# REL sites (`bl` into the mod section, new REL24 relocations):
#   keys     before the cursor moves: r12 = last entry (| 0x100 for Up)
#   cycle    next / previous entry with wrap-around
#   stage    VAR_MENU = variant of the entry (0 for the originals) -> the variant hook loads nX/nY/nZ
#   abtn     A on an entry without archive ("– frei –") is swallowed
#   panel    slots + scroll position (state 2 of the panel, every frame)
#   anim     the highlight animation
MENU_SITE_CYCLE = 0x80939684          # xori r0, r0, 1
MENU_SITE_KEYS = 0x80939668           # li r0, 0x14  (r5 = pad buttons still valid here)
MENU_SITE_STAGE = 0x80939768          # lbz r0, 0x1A(r29)
MENU_SITE_ABTN = 0x8093969C           # clrlwi. r0, r5, 31  (A pressed?)
MENU_SITE_PANEL = 0x8093AB28          # lbz r0, 0x1A(r31)
MENU_SITE_ANIM = 0x8093AB34           # lis r0, 2  (panel animation of entry 1)
MENU_PART_IMG, MENU_PART_NAME = 140, 141   # variant m (1-3), region r: image 124 + 16 m + 2 r, name + 1
CUP_PART_IMG = MENU_PART_IMG + 48          # Custom-Cup image / name (tools/menu_variant.gp_custom)
ROW_PARTS = (CUP_PART_IMG + 2, CUP_PART_IMG + 3, CUP_PART_IMG + 4, CUP_PART_IMG + 5)   # row names 0-2, image
STRIP_PART0 = ROW_PARTS[3] + 1               # Grand Prix strip pictures of cups 0-4 (menu_variant.gp_five)
CUP45_PART0 = STRIP_PART0 + 5               # image / name of cups 3 and 4 ("Custom-Cup 2 / 3"): +0/+1, +2/+3
MENU_ENTRIES = 5
XORI_R0_1 = 0x68000001
LBZ_R0_1A_R29 = 0x881D001A
LBZ_R0_1A_R31 = 0x881F001A
CLRLWI_R0_R5_31 = 0x54A007FF
LIS_R0_2 = 0x3C000002
LI_R0_14 = 0x38000014


def sth(rs, d, ra): return _d(44, rs, ra, d)


def menu_part(variant, region, name=False):
    """part number of a variant entry's art (variant 1-3 = X/Y/Z, region 0-7)"""
    return MENU_PART_IMG + 16 * (variant - 1) + 2 * region + (1 if name else 0)


def _menu_code(menu_mask, entries=MENU_ENTRIES):
    a = Asm(MENU_CODE)
    last = entries - 1
    a.label("keys")                                     # r5 = buttons, r29 = work; replaces li r0, 0x14
    a(andi_(0, 5, 0x1010), li(12, 1)).br(beq, "k_dn")
    a(li(12, 0x101))
    a.label("k_dn")
    a(lbz(11, 0xD, 29), extsb_(11, 11), add(11, 29, 11), lbz(11, 0x10, 11), addi(11, 11, 1))
    a(lis(0, menu_mask >> 16), ori(0, 0, menu_mask & 0xFFFF), srw(0, 0, 11), andi_(0, 0, 1)).br(beq, "k_ret")
    a(addi(12, 12, last - 1))
    a.label("k_ret")
    a(li(0, 0x14), blr())
    a.label("cycle")                                    # r0 = current entry, r12 from "keys"
    a(mr(11, 0), andi_(0, 12, 0x100), clrlwi(12, 12, 24)).br(bne, "c_up")
    a(addi(0, 11, 1), cmpw(0, 12)).br(ble, "c_done")    # down: next, after the last -> first
    a(li(0, 0)).br(b_, "c_done")
    a.label("c_up")
    a(cmpwi(11, 0)).br(beq, "c_last")                   # up: previous, before the first -> last
    a(addi(0, 11, -1)).br(b_, "c_done")
    a.label("c_last")
    a(mr(0, 12))
    a.label("c_done")
    a(blr())
    a.label("stage")                                    # r0 stays the entry (>= 2 -> hero stage number)
    a(lbz(0, 0x1A, 29), li(12, 0), cmpwi(0, 2)).br(blt, "s_store")
    a(mr(12, 0), addi(12, 12, -1))                     # (addi rD, r0 would mean 0 + imm)
    a.label("s_store")
    a(lis(11, ha(VAR_MENU)), stw(12, lo(VAR_MENU), 11), blr())
    a.label("abtn")                                     # replaces clrlwi. r0, r5, 31 (CR0 = A pressed)
    a(0x54A007FF, 0x4D820020)                           # clrlwi. r0, r5, 31 ; beqlr
    a(lbz(12, 0x1A, 29), cmpwi(12, 2)).br(blt, "b_ok")
    a(lbz(11, 0xD, 29), extsb_(11, 11), add(11, 29, 11), lbz(11, 0x10, 11), addi(11, 11, 1))   # stage
    a(slwi(12, 12, 2), lis(10, ha(VAR_MASKS - 8)), addi(10, 10, lo(VAR_MASKS - 8)), lwzx(12, 10, 12))
    a(srw(12, 12, 11), andi_(12, 12, 1)).br(bne, "b_ok")
    a(li(0, 0), cmpwi(0, 0), blr())                     # empty slot: as if A was not pressed
    a.label("b_ok")
    a(0x54A007FF, blr())                                # clrlwi. r0, r5, 31
    # part of entry r4 (kind r5: 0 image, 1 name) of region r10 -> r3
    a.label("part")
    a(cmpwi(4, 2)).br(bge, "pt_var")
    a(slwi(3, 4, 3), add(3, 3, 10), cmpwi(5, 0)).br(beq, "pt_img")
    a(addi(3, 3, 0x6F), blr())
    a.label("pt_img")
    a(addi(3, 3, 0x11), blr())
    a.label("pt_var")                                   # 124 + 16 * (entry - 1) + 2 * region + kind
    a(slwi(3, 4, 4), addi(3, 3, MENU_PART_IMG - 32), add(3, 3, 10), add(3, 3, 10), add(3, 3, 5), blr())
    a.label("panel")                                    # r30 = panel object, r31 = work
    a(stwu(1, -0x20, 1), mflr(0), stw(0, 0x24, 1))
    a(lbz(10, 0xD, 31), extsb_(10, 10), add(10, 31, 10), lbz(10, 0x10, 10))     # region 0-7
    a(lbz(9, 0x1A, 31), lis(8, ha(VAR_SCROLL)), lwz(7, lo(VAR_SCROLL), 8))
    a(cmpw(9, 7)).br(bge, "p_lo")
    a(mr(7, 9))                                         # cursor above the top row
    a.label("p_lo")
    a(addi(6, 7, 2), cmpw(9, 6)).br(ble, "p_hi")
    a(addi(7, 9, -2))                                   # cursor below the bottom row
    a.label("p_hi")
    a(stw(7, lo(VAR_SCROLL), 8), stw(9, 0x08, 1), stw(7, 0x0C, 1))
    for k in range(3):                                  # names of the three rows: slots 2, 3, 4
        a(lwz(4, 0x0C, 1), addi(4, 4, k), li(5, 1)).br(bl, "part")
        a(sth(3, 0x8C + 2 * k, 30), li(0, ROW_PARTS[k]), sth(0, 0x98 + 2 * k, 30))
    a(lwz(4, 0x08, 1), li(5, 0)).br(bl, "part")         # image of the chosen entry: slot 5
    a(sth(3, 0x92, 30), li(0, ROW_PARTS[3]), sth(0, 0x9E, 30))
    a(lwz(0, 0x24, 1), mtlr(0), addi(1, 1, 0x20), li(0, 1), blr())   # r0 = 1: always the "lis r0, 2" path
    a.label("anim")                                     # replaces `lis r0, 2`: animation = row of the cursor + 1
    a(lbz(12, 0x1A, 31), lis(11, ha(VAR_SCROLL)), lwz(11, lo(VAR_SCROLL), 11), subf(12, 11, 12), addi(12, 12, 1))
    a(slwi(0, 12, 16), blr())
    words = a.words()
    if MENU_CODE + 4 * len(words) > VAR_SCROLL:
        raise ValueError("menu code too large")
    return words, {k: a.labels[k] for k in ("keys", "cycle", "stage", "abtn", "panel", "anim")}


# ---------------------------------------------------------- human player limit
# CharaSelect_Task sets the number of joinable players (work+0x4A) from the selection type
# (work+0x48): 1 -> 1, 2 (World Grand Prix) -> 2, otherwise 4. Like the Grand Prix, every mode
# is limited to 2 human players (3-4 players run on the reduced "V" stage archives).
# US 0x8093D5E0 li r0,4 (found 2026-12-02; the second panel goes to whichever pad joins second).
MAX_PLAYERS_SITE = 0x8093D5E0


# ---------------------------------------------------------- main menu: locked modes
# Main menu (mode select) entries: 0 race, 1 story, 2 mission, 3 tag, 4 survival, 5 shop.
# The game already greys out and skips "mission" while it is locked (save data +0x347 bit 0):
# TitleSequence_Task moves the cursor (work+0xD, count in r25, menu id work+0x39 = 0) and
# then steps once more over entry 2; TM2D_ModeSelect clears bit 3 of obj+0x57 (grey).
# Same treatment for every entry in LOCKED_MODES (US addresses, found 2026-12-02):
#   norm  0x80913C50 lbz r0,0xD(r31)   every frame before the info message: cursor off locked
#   up    0x80913CA8 lbz r0,0x1F(r31)  after "cursor - 1": step on over locked entries
#   down  0x80913D04 lbz r0,0x1F(r31)  after "cursor + 1"
#   grey  0x80917B3C mr r3,r30          TM2D_ModeSelect before drawing (entry no. obj+0x37)
# up / down return r0 = 1 (skips the original mission check, our mask includes it).
# Compact menu (user 2026-12-02: only race, mission, shop): the cursor keeps the ORIGINAL mode
# numbers (so ModeSelect, the info message and the return from sub menus via work+0xE stay
# correct); only the display is re-ordered: object slot s (obj+0x37) shows mode MAIN_MENU[s]
#   slot  0x809179F4 lbz r3,0x37(r30)   TM2D_ModeSelect: entry no. -> mode no. (label image,
#                                        highlight compare with the cursor, mission lock)
# and the slots behind the kept modes are hidden (bit 3 of obj+0x57 hides the entry); the
# position comes from obj+0x61 (the game itself lowers it by one behind a locked mission), set
# to the slot number every frame in the grey hook.
MAIN_MENU = (0, 2, 5)
LOCKED_MODES = tuple(m for m in range(6) if m not in MAIN_MENU)
MODE_LOCK_CODE = MOD_SECTION + 0x4A00   # 0x2E00 until 2026-12-06 (grew with the settings menu)


# ---------------------------------------------------------- Grand Prix: 3 cups x 8 races (2026-12-02)
# User: every cup gets 8 races (Helden-Cup = stages 1-8 incl. the three normally unlocked in the story,
# Babylon-Cup = 9-16, Custom-Cup = the third tracks nX 1-8); the cup list's third row ("Regel-Einstell.")
# becomes the Custom-Cup, the rules open with Z. US addresses (REL static):
#   WorldGP_Task 0x8094B44C: stage = table[cup * 5 + race] (lbzx at 0x8094B4D8, mulli 5 at 0x8094B4AC),
#     race counter 0x809F3DF0 (-1 .. 4), points 10/8/6/4/3/2/1/0 per place into player +0xC0 (u8),
#     after the last race trophies: >= 48 gold, >= 40 silver, >= 30 bronze -> save +0x14 + IsUra, best
#     points +0x16 + IsUra (only two cups have room: the Custom-Cup result is not saved).
#   "last race" = race counter 4 at eight places (cmpwi rX, 4) -> 7.
#   CourseSelect_Task cup list (cursor work+0xD 0..2): A at 0x80939490 (lwz r3, 4(r3) = pressed buttons),
#     cursor 2 -> rules (cmpwi r8, 2 at 0x809394A0), else cup = cursor != 0 (neg/or/srwi at 0x809394E4).
# 5 cups (user 2026-12-05: "Custom Cup 4 und 5"): cup 0 Helden, 1 Babylon, 2-4 = the slot sets X / Y / Z
# (zielplaetze variants 3 / 4 / 5). The list keeps its three rows and scrolls (scene: menu_variant.gp_five,
# animation = cursor + 2 as the game sets it, rows / highlight / image / strip per animation). Code:
#   cursor wraps at 4 instead of 2 (up 0x809393E4 li r0, 2; down 0x80939444 cmpwi r0, 2)
#   help text 0x809393BC lwzx r5, r7, r0 (table 0x809F35E0: entry 2 = -1, 3 / 4 = other menus' texts)
#     -> cursor >= 2: no text
#   result field (trophy / best points from save +0x14 / +0x16 + cursor) hidden for cursor >= 2: five
#     `cmpwi rX, 2; beq hide` -> bge (0x80939EAC, 0x80939FEC, 0x8093A134, 0x8093A24C, 0x8093A39C)
#   A on a cup whose set has not all 8 tracks is swallowed (VAR_MASKS bits 1-8)
#   gu8WorldGPCupNo = cursor (only WorldGP_Task reads it); stage hook: VAR_MENU = cup - 1 for cups 2-4
GP_CUPS = 5
GP_CODE = MOD_SECTION + 0x3800
GP_TABLE = MOD_SECTION + 0x39C0          # 40 bytes: cups 0-4 x 8 stage numbers
GP_STAGES = list(range(1, 9)) + list(range(9, 17)) + list(range(1, 9)) * 3
GP_SITE_KEYS = 0x80939490                # lwz r3, 4(r3)
GP_SITE_RULES = 0x809394A0               # cmpwi r8, 2
GP_SITE_CUP = (0x809394E4, 0x809394E8, 0x809394EC)   # neg r5, r6 / or r5, r5, r6 / srwi r5, r5, 31
GP_SITE_MUL = 0x8094B4AC                 # mulli r4, r0, 5
GP_SITE_STAGE = 0x8094B4D8               # lbzx r7, r7, r8
GP_SITE_END = 0x8094B6AC                 # cmpwi r3, 4 (trophy block)
GP_SITES_LAST = (0x80837028, 0x8083B430, 0x809298DC, 0x8092D00C, 0x8092DAEC, 0x8092DD10, 0x809508FC)   # cmpwi r0, 4
GP_SITES_TROPHY = ((0x8094B700, 0x30, 77), (0x8094B718, 0x28, 64), (0x8094B73C, 0x1E, 48))   # of 80 points
GP_SITE_INFO = 0x809393BC                # lwzx r5, r7, r0
LWZX_R5_R7_R0 = 0x7CA7002E
GP_SITES_WRAP = ((0x809393E4, 0x38000002, 0x38000000 | (GP_CUPS - 1)),     # li r0, 2 (up, before the first)
                 (0x80939444, 0x2C000002, 0x2C000000 | (GP_CUPS - 1)))     # cmpwi r0, 2 (down, after the last)
GP_SITES_FIELD = (0x80939EAC, 0x80939FEC, 0x8093A134, 0x8093A24C, 0x8093A39C)   # beq (cmpwi rX, 2) -> bge
# results of cups 2-4 (user 2026-12-05 night: "Speicherdaten für die Cups"): gsSaveData +0x700..+0x70B, never
# touched by any code (all 298 references use the struct base; highest field read +0x6E8, zero even in a
# full save). Trophy cup c at +0x14 + idx, best points at +0x16 + idx, idx = 0x6E4 + 4 * c (c = 2..4).
GP_SAVE_IDX = 0x6EC                      # idx of cup 2 (= VAR_MENU 1)
GP_SITE_SAVE = 0x8094B6F0                # clrlwi r0, r7, 24 (after r6 = IsUra, before the trophy compares)
CLRLWI_R0_R7_24 = 0x54E0063E
GP_SITES_IDX = ((0x80939ED8, 3, 4), (0x8093A018, 4, 4), (0x8093A3BC, 0, 0))   # extsb rd, rs: tens / ones / trophy
GP_IDX_EXTSB = {3: 0x7C830774, 4: 0x7C840774, 0: 0x7C000774}
GP_SITES_SHOW = (0x80939EAC, 0x80939FEC, 0x8093A134, 0x8093A39C)   # beq hide (cursor 2): shown for every cup
GP_SITES_ICON = ((0x8093A3C8, 0x30, 77), (0x8093A3E4, 0x28, 64), (0x8093A400, 0x1E, 48))   # trophy icon of 80
GP_FIELD_WORDS = {0x80939EAC: 0x41820068, 0x80939FEC: 0x41820070, 0x8093A134: 0x41820018,
                  0x8093A24C: 0x41820088, 0x8093A39C: 0x41820090}
FULL_SET = 0x1FE                         # VAR_MASKS bits of regions 1-8


def lbzx(rt, ra, rb): return _x(rt, ra, rb, 87)
def addic(rt, ra, imm): return _d(12, rt, ra, imm)
def srwi(ra, rs, n): return (21 << 26) | (rs << 21) | (ra << 16) | ((32 - n) << 11) | (n << 6) | (31 << 1)
def clear_bit0(ra, rs): return (21 << 26) | (rs << 21) | (ra << 16) | (0 << 6) | (30 << 1)   # rlwinm ra, rs, 0, 0, 30


def _beq_to_bge(w): return (w & 0xFC00FFFF) | (4 << 21)


def _gp_code():
    a = Asm(GP_CODE)
    a.label("keys")                                      # replaces lwz r3, 4(r3): Z held -> rules
    a(lwz(3, 4, 3), lis(12, ha(PAD_HELD)), lwz(12, lo(PAD_HELD), 12), andi_(12, 12, BTN_Z)).br(beq, "k_cup")
    a(li(3, 1), li(8, 0x63), blr())                      # behave like A on "row 0x63" = rules
    a.label("k_cup")                                     # A on a cup of a set without all 8 tracks: ignored
    a(lbz(12, 0xD, 29), extsb_(12, 12), cmpwi(12, 2)).br(blt, "k_ret")
    a(slwi(12, 12, 2), lis(11, ha(VAR_MASKS - 8)), addi(11, 11, lo(VAR_MASKS - 8)), lwzx(12, 11, 12))
    a(andi_(12, 12, FULL_SET), cmpwi(12, FULL_SET)).br(beq, "k_ret")
    a(clear_bit0(3, 3))
    a.label("k_ret")
    a(blr())
    a.label("stage")                                     # replaces lbzx r7, r7, r8; r3 = old table, r7 = r3 + cup * 8
    a(subf(12, 3, 7), add(12, 12, 8), lis(11, ha(GP_TABLE)), addi(11, 11, lo(GP_TABLE)), lbzx(7, 11, 12))
    a(srwi(11, 12, 3), addi(11, 11, -1), cmpwi(11, 0)).br(bge, "s_store")   # cup 2-4 -> variant 1-3
    a(li(11, 0))
    a.label("s_store")
    a(lis(12, ha(VAR_MENU)), stw(11, lo(VAR_MENU), 12), blr())
    a.label("end")                                       # replaces cmpwi r3, 4 before the trophy block
    a(cmpwi(3, 7), blr())                                # every cup saves (cups 2-4: own bytes, "save" below)
    a.label("save")                                      # replaces clrlwi r0, r7, 24; r6 = IsUra (save index)
    a(CLRLWI_R0_R7_24, lis(12, ha(VAR_MENU)), lwz(12, lo(VAR_MENU), 12), cmpwi(12, 0), 0x4D820020)   # beqlr
    a(slwi(12, 12, 2), addi(6, 12, GP_SAVE_IDX - 4), blr())   # cup 2-4: trophy +0x700/4/8, best +0x702/6/A
    for rd in (3, 4, 0):                                 # cup list: index of the result bytes (cursor)
        a.label("idx%d" % rd)                            # replaces extsb rd, rs (rs = cursor)
        a(GP_IDX_EXTSB[rd], cmpwi(rd, 2), 0x4D800020)    # bltlr
        a(mulli(rd, rd, 4), addic(rd, rd, GP_SAVE_IDX - 8), blr())
    a.label("info")                                      # replaces lwzx r5, r7, r0 (r0 = cursor * 4)
    a(LWZX_R5_R7_R0, cmpwi(0, 8), 0x4D800020)            # bltlr
    a(li(5, -1), blr())
    words = a.words()
    if GP_CODE + 4 * len(words) > GP_TABLE:
        raise ValueError("GP code too large")
    n = 8 * GP_CUPS
    table = [int.from_bytes(bytes(GP_STAGES[i:i + 4]), "big") for i in range(0, n, 4)]
    if GP_TABLE + n > UNLOCK_CODE:
        raise ValueError("GP table too large")
    return words, table, {k: a.labels[k] for k in ("keys", "stage", "end", "info", "save", "idx3", "idx4", "idx0")}


# ---------------------------------------------------------- everything unlocked (2026-12-05)
# User: with an empty save the Babylon tracks were locked ("das Spiel wird bei niemandem außer mir
# funktionieren") -> like DX / Future everything is open without a save. Save data gsSaveData (US static
# 0x80B21CC0 = _Main.rel bss (section 4) + 0xADC80; at runtime the REL's bss lies elsewhere -> address from
# the module list 0x800030C8, section table +0x10, entry 4). Bytes (found 2026-12-05, see WISSEN.md):
#   +0x04..+0x13 stage open, +0x18 Babylon cup, +0x19/+0x1A (story), +0x347 bits 0-2 (mission ...),
#   +0x348 + gear bit 0 = gear usable (gears 0x00-0x18, 0x28-0x31, 0x46-0x4B), +0x398..+0x39C (story),
#   +0x3A0..+0x3B0 characters 0-16, +0x3B4..+0x3B6 (story). Trophies / best times stay untouched.
# Called every frame of the title / main menu (site "norm" 0x80913C50 lbz r0, 0xD(r31), or from the main
# menu lock code which already sits there). Uses r0, r11, r12 and CTR only.
UNLOCK_CODE = MOD_SECTION + 0x3A00
SAVE_BSS_OFFSET = 0xADC80
UNLOCK_SET = ((0x04, 16), (0x18, 3), (0x398, 5), (0x3A0, 17), (0x3B4, 3))     # bytes = 1
UNLOCK_OR = ((0x347, 1, 7), (0x348, 25, 1), (0x370, 10, 1), (0x38E, 6, 1))   # bytes |= value
UNLOCK_SITE = 0x80913C50
LBZ_R0_D_R31 = 0x881F000D


def _unlock_code():
    a = Asm(UNLOCK_CODE)
    a.label("unlock")                                   # leaf: r11 = save data
    a(lis(11, 0x8000), lwz(11, 0x30C8, 11), cmpwi(11, 0)).br(beq, "u_ret")   # first module = _Main.rel
    a(lwz(11, 0x10, 11), lwz(11, 0x20, 11), cmpwi(11, 0)).br(beq, "u_ret")   # section 4 (bss) address
    a(addis(11, 11, ha(SAVE_BSS_OFFSET)), addi(11, 11, lo(SAVE_BSS_OFFSET)))
    k = 0
    for off, n in UNLOCK_SET:
        a(addi(12, 11, off - 1), li(0, n), mtctr(0), li(0, 1))
        a.label("set%d" % k)
        a(stbu(0, 1, 12)).br(bdnz, "set%d" % k)
        k += 1
    for off, n, v in UNLOCK_OR:
        a(addi(12, 11, off - 1), li(0, n), mtctr(0))
        a.label("or%d" % k)
        a(lbzu(0, 1, 12), ori(0, 0, v), stb(0, 0, 12)).br(bdnz, "or%d" % k)
        k += 1
    a.label("u_ret")
    a(blr())
    a.label("site")                                     # stand-alone hook (no main menu lock): unlock + original
    a(mflr(12), stwu(1, -0x10, 1), stw(12, 0x14, 1)).br(bl, "unlock")
    a(lwz(12, 0x14, 1), mtlr(12), addi(1, 1, 0x10), LBZ_R0_D_R31, blr())
    words = a.words()
    if UNLOCK_CODE + 4 * len(words) > ROBO_CODE:
        raise ValueError("unlock code too large")
    return words, {k: a.labels[k] for k in ("unlock", "site")}


def stbu(rs, d, ra): return _d(39, rs, ra, d)
def lbzu(rt, d, ra): return _d(35, rt, ra, d)
def bdnz(src, dst): return _bc(16, 0, src, dst)


MODE_SITES = {"norm": (0x80913C50, 0x881F000D), "up": (0x80913CA8, 0x881F001F),
              "down": (0x80913D04, 0x881F001F), "grey": (0x80917B3C, 0x7FC3F378),
              "slot": (0x809179F4, 0x887E0037), "effect": (0x80916F70, 0x7FC3F378)}
# effect: TM2D_SelectCursorEffect (blue light behind the chosen entry) sets its position obj+0x61
# from the cursor (= mode number); in the main menu (work+0x39 == 0) -> slot of that mode.


def cmpw(ra, rb): return (31 << 26) | (ra << 16) | (rb << 11)


def _mode_lock_code(keep=MAIN_MENU, unlock=True, settings=False):
    locked = [m for m in range(6) if m not in keep]
    order = list(keep) + locked                         # slot -> mode
    table = sum(m << (4 * s) for s, m in enumerate(order))
    hidden = sum(1 << s for s in range(len(keep), 6))  # slots behind the kept modes
    mask = 0
    for m in locked:
        mask |= 1 << m
    a = Asm(MODE_LOCK_CODE)

    def mask_to_r12(a, name):                           # + mission while locked (as the game)
        lab = name + "_mask"
        a(li(12, mask), lbz(11, 0x1F, 31), cmplwi(11, 0)).br(bne, lab)
        a(clrlwi(0, 29, 31), cmplwi(0, 0)).br(bne, lab)    # r29 = save data +0x347 (main menu)
        a(ori(12, 12, 4))
        a.label(lab)

    def step(a, name, delta):                           # while cursor on a locked entry: move on
        a.label(name + "_loop")
        a(lbz(11, 0xD, 31), extsb_(11, 11), srw(0, 12, 11), andi_(0, 0, 1)).br(beq, name + "_ok")
        a(addi(11, 11, delta))
        if delta > 0:
            a(cmpw(11, 25)).br(blt, name + "_st")
            a(li(11, 0))
        else:
            a(cmpwi(11, 0)).br(bge, name + "_st")
            a(addi(11, 25, -1))
        a.label(name + "_st")
        a(stb(11, 0xD, 31)).br(b_, name + "_loop")
        a.label(name + "_ok")

    a.label("norm")
    if unlock or settings:                              # everything unlocked / settings menu (share this site)
        a(mflr(12), stwu(1, -0x10, 1), stw(12, 0x14, 1))
        if unlock:
            a.br(bl, UNLOCK_CODE)
        if settings:                                    # r12 = return address into the REL (sound call)
            a(lwz(12, 0x14, 1)).br(bl, SET_CODE)
        a(lwz(12, 0x14, 1), mtlr(12), addi(1, 1, 0x10))
    a(lbz(12, 0x39, 31), cmpwi(12, 0)).br(bne, "norm_end")
    mask_to_r12(a, "norm")
    step(a, "norm", 1)
    a.label("norm_end")
    a(lbz(0, 0xD, 31), blr())
    inverse = sum(s << (4 * m) for s, m in enumerate(order))   # mode -> slot
    n_keep = len(keep)
    for name, delta in (("up", -1), ("down", 1)):
        # the game has already moved the cursor (= mode number) by delta, wrapping in [0, r25).
        # User test 2026-12-06: with the re-ordered display (0, 2, 5, 1) the cursor jumped around ->
        # take back the game's step and move by delta in DISPLAY order (slot), skipping locked modes.
        a.label(name)
        a(lbz(12, 0x39, 31), cmpwi(12, 0)).br(beq, name + "_main")
        a(lbz(0, 0x1F, 31), blr())                      # other menus: original instruction
        a.label(name + "_main")
        a(stwu(1, -0x10, 1), stw(3, 8, 1))
        mask_to_r12(a, name)
        a(lbz(11, 0xD, 31), extsb_(11, 11), addi(11, 11, -delta))     # mode before the game's step
        if delta > 0:
            a(cmpwi(11, 0)).br(bge, name + "_old")
            a(add(11, 11, 25))
        else:
            a(cmpw(11, 25)).br(blt, name + "_old")
            a(li(11, 0))
        a.label(name + "_old")
        a(lis(0, inverse >> 16), ori(0, 0, inverse & 0xFFFF), slwi(3, 11, 2), srw(0, 0, 3), andi_(11, 0, 0xF))   # slot
        a.label(name + "_loop")
        a(addi(11, 11, delta))
        if delta > 0:
            a(cmpwi(11, n_keep)).br(blt, name + "_in")
            a(li(11, 0))
        else:
            a(cmpwi(11, 0)).br(bge, name + "_in")
            a(li(11, n_keep - 1))
        a.label(name + "_in")
        a(lis(0, table >> 16), ori(0, 0, table & 0xFFFF), slwi(3, 11, 2), srw(0, 0, 3), andi_(3, 0, 0xF))   # mode
        a(srw(0, 12, 3), andi_(0, 0, 1)).br(bne, name + "_loop")     # locked (mission without save bit)
        a(stb(3, 0xD, 31), lwz(3, 8, 1), addi(1, 1, 0x10), li(0, 1), blr())
    a.label("effect")
    a(lbz(12, 0x39, 31), cmpwi(12, 0)).br(bne, "effect_end")
    a(lbz(12, 0x36, 30), cmplwi(12, 0xB4)).br(bne, "effect_end")   # 0xB4 = main menu object
    # (sub menus 0x7F: same function, work+0x39 is 0 there too -> crash 2026-12-02 without this)
    a(lbz(11, 0xD, 31), lis(12, inverse >> 16), ori(12, 12, inverse & 0xFFFF), slwi(11, 11, 2), srw(12, 12, 11))
    a(andi_(12, 12, 0xF), stb(12, 0x61, 30))
    if settings:                                        # settings menu open: hide the light, show it again after
        a(lis(11, ha(VAR_SET_OPEN)), lwz(12, lo(VAR_SET_OPEN), 11), cmpwi(12, 0)).br(beq, "effect_show")
        a(lbz(12, 0x57, 30), andi_(12, 12, 0xF7), stb(12, 0x57, 30), li(12, 1), stw(12, lo(VAR_EFFECT_HID), 11))
        a.br(b_, "effect_end")
        a.label("effect_show")
        a(lwz(12, lo(VAR_EFFECT_HID), 11), cmpwi(12, 0)).br(beq, "effect_end")
        a(lbz(12, 0x57, 30), ori(12, 12, 8), stb(12, 0x57, 30), li(12, 0), stw(12, lo(VAR_EFFECT_HID), 11))
    a.label("effect_end")
    a(mr(3, 30), blr())
    a.label("slot")                                     # r3 = mode shown in this slot
    a(lbz(11, 0x37, 30), lis(12, table >> 16), ori(12, 12, table & 0xFFFF), slwi(11, 11, 2), srw(12, 12, 11))
    a(andi_(3, 12, 0xF), blr())
    a.label("grey")
    if settings:                                        # settings menu open: every entry hidden (the game shows
        a(lis(12, ha(VAR_SET_OPEN)), lwz(12, lo(VAR_SET_OPEN), 12), cmpwi(12, 0)).br(bne, "grey_hide")   # them again)
    a(lbz(11, 0x37, 30), li(12, hidden), srw(12, 12, 11), andi_(12, 12, 1)).br(beq, "grey_show")
    a.label("grey_hide")
    a(lbz(12, 0x57, 30), andi_(12, 12, 0xF7), stb(12, 0x57, 30)).br(b_, "grey_end")
    a.label("grey_show")                                # position = slot: obj+0x61 drives the Y
    a(stb(11, 0x61, 30))                                # position (+0xA4; checked live 2026-12-02)
    a.label("grey_end")
    a(mr(3, 30), blr())
    words = a.words()
    if MODE_LOCK_CODE + 4 * len(words) > VAR_OPTS:
        raise ValueError("mode lock code too large")
    return words, {k: a.labels[k] for k in MODE_SITES}


# ---------------------------------------------------------- music selection
# Stage music is started in InitGame with ADXT_StartFname(handle, name).
# Those calls (REL relocations) are redirected here:
#   0x8083CEE0  race stages 1-16  (r20 = stage, r14 = BGM index; 0x18 = Hang-On)
#   0x8083CF10  battle stages     (r20 = stage 17-19)
#   0x8083CF3C  other modes       (original music)
#   0x808F2790 / 0x808F27B8  stage music resumes after the invincibility song
# Selection: A = slot A (empty: original), D-pad = that slot, nothing (or an empty
# D-pad slot) = random song from the stage's pool. Variants ("nX") use the pool of
# the whole region (hero + babylon D-pad songs + variant songs + the variant's A
# song, or the original song when its A slot is empty).
# Slot A (user 2026-12-12: "die Custom Tracks [passen] nicht zwangsweise zur
# Originalmusik"): its own song in place of the original; stages 01-19 take it into
# their pool as well.
# Table entry (28 bytes) per key 0-43 (key = stage 1-19, 19+region(+8 per letter) for variants):
#   +0 name R, +4 name L, +8 name D, +12 name U (0 = empty), +16 name A (0 = original),
#   +20 pool ptr, +24 pool count
#   pool entries: name pointer, or 1 = original song
DIR_ORDER = "RLDUA"
ENTRY = 28
KEYS = 44


def music_keys():
    """music slot keys: "01".."19" = stages, "01X".."08X" = 20-27, "01Y".. = 28-35, "01Z".. = 36-43"""
    keys = {}
    for st in range(1, 20):
        keys["%02d" % st] = st
    for m, letter in enumerate(VARIANT_LETTERS):
        for r in range(1, 9):
            keys["%02d%s" % (r, letter)] = 19 + 8 * m + r
    return keys


def _music_code(table):
    a = Asm(MUSIC_CODE)
    # --- entry: race stages (InitGame)
    def mute(a):                                            # settings: race music off -> no song at all
        a(lis(6, ha(VAR_OPTS)), lwz(6, lo(VAR_OPTS), 6), andi_(6, 6, OPT_MUSIC), BNELR)
    a.label("race")
    mute(a)
    a(cmpwi(14, 0x18)).br(beq, "orig")                      # Hang-On music stays
    a.br(b_, "select")
    # --- entry: battle stages
    a.label("battle")
    mute(a)
    a.br(b_, "select")
    # --- entry: other modes -> original, forget selection
    a.label("other")
    mute(a)
    a.br(b_, "orig")
    # --- entry: resume after invincibility
    a.label("resume")
    mute(a)
    a(lis(6, ha(VAR_SELECTED)), lwz(5, lo(VAR_SELECTED), 6), cmpwi(5, 0)).br(beq, "resume_orig")
    a(mr(4, 5))
    a.label("resume_orig")
    a.br(b_, ADXT_START_FNAME)
    # --- common selection (r3 handle, r4 original name, r20 stage)
    a.label("select")
    a(mr(11, 3), mr(12, 4), mr(5, 20))
    a(cmpwi(5, 0)).br(beq, "orig")
    a(cmplwi(5, 19)).br(bgt, "orig")
    a(lis(6, ha(VAR_VARIANT)), lwz(7, lo(VAR_VARIANT), 6), cmpwi(7, 0)).br(beq, "key")
    a(cmplwi(5, 8)).br(bgt, "key")
    a(addi(7, 7, -1), slwi(7, 7, 3), add(5, 5, 7), addi(5, 5, 19))      # key = stage + 19 + 8 * (variant - 1)
    a.label("key")
    a(mulli(6, 5, ENTRY), lis(7, ha(table)), addi(7, 7, lo(table)), add(7, 7, 6))
    a(lis(8, ha(PAD_HELD)), lwz(8, lo(PAD_HELD), 8))
    a(li(10, 16), andi_(9, 8, BTN_A)).br(bne, "slot_a")
    a(li(10, 0), andi_(9, 8, BTN_RIGHT)).br(bne, "slot")
    a(li(10, 4), andi_(9, 8, BTN_LEFT)).br(bne, "slot")
    a(li(10, 8), andi_(9, 8, BTN_DOWN)).br(bne, "slot")
    a(li(10, 12), andi_(9, 8, BTN_UP)).br(bne, "slot")
    a.br(b_, "random")
    a.label("slot_a")                                       # A: own song, empty -> original
    a(lwzx(4, 7, 10), cmpwi(4, 0)).br(bne, "play")
    a.br(b_, "orig")
    a.label("slot")
    a(lwzx(4, 7, 10), cmpwi(4, 0)).br(bne, "play")
    a.label("random")
    a(lwz(9, 24, 7), cmpwi(9, 0)).br(beq, "orig")
    a(lwz(8, 20, 7), mftb(6), divwu(10, 6, 9), mullw(10, 10, 9), subf(10, 10, 6), slwi(10, 10, 2))
    a(lwzx(4, 8, 10), cmpwi(4, 1)).br(beq, "orig")
    a.label("play")
    a(lis(6, ha(VAR_SELECTED)), stw(4, lo(VAR_SELECTED), 6), mr(3, 11))
    a.br(b_, ADXT_START_FNAME)
    a.label("orig")
    a(lis(6, ha(VAR_SELECTED)), li(0, 0), stw(0, lo(VAR_SELECTED), 6))
    a(mr(3, 11), mr(4, 12))
    a.br(b_, ADXT_START_FNAME)
    words = a.words()
    if MUSIC_CODE + 4 * len(words) > VAR_VARIANT:
        raise ValueError("music code too large")
    return words, {k: a.labels[k] for k in ("race", "battle", "other", "resume")}


def _music_data(slots):
    """slots: {'01R': 'M01R.ADX', ...} -> (bytes at MUSIC_DATA, table address)"""
    keys = music_keys()
    table = MUSIC_DATA
    pools_at = table + KEYS * ENTRY
    pools, names = {}, {}
    for key in keys:
        own = [slots.get(key + d) for d in DIR_ORDER]
        if key[-1] in VARIANT_LETTERS:
            r = int(key[:2])
            pool = [s for k in ("%02d" % r, "%02d" % (r + 8), key) for d in "RLDU" if (s := slots.get(k + d))]
            pool.append(slots.get(key + "A") or 1)            # the variant's A song, else the original song
        else:
            pool = [s for s in own if s]                      # D-pad songs + the A song
        pools[key] = (own, pool)
        for s in own + pool:
            if isinstance(s, str):
                names[s] = None
    # layout: table, pools, names
    pool_addr, p = {}, pools_at
    for key in keys:
        pool_addr[key] = p
        p += 4 * len(pools[key][1])
    name_at = (p + 3) & ~3
    for n in sorted(names):
        names[n] = name_at
        name_at += (len(n) + 1 + 3) & ~3
    end = name_at
    if end > RIDE_CODE:
        raise ValueError("music tables do not fit into the mod section")
    data = bytearray(end - MUSIC_DATA)
    ref = lambda s: 1 if s == 1 else names[s] if s else 0
    for key, idx in keys.items():
        own, pool = pools[key]
        struct.pack_into(">7I", data, table - MUSIC_DATA + idx * ENTRY,
                         *[ref(s) for s in own], pool_addr[key], len(pool))
        for i, s in enumerate(pool):
            struct.pack_into(">I", data, pool_addr[key] - MUSIC_DATA + 4 * i, ref(s))
    for n, at in names.items():
        data[at - MUSIC_DATA:at - MUSIC_DATA + len(n)] = n.encode("ascii")
    words = list(struct.unpack(">%dI" % (len(data) // 4), bytes(data)))
    return words, table


# ---------------------------------------------------------- settings menu (2026-12-06)
# User: own settings menu in the game (like the one of Riders TE, but our own code; for trailer shots and
# the test drives of phase 4). The hidden story entry of the main menu becomes "Einstellungen" (label from
# tools/einstellungen.py); A on it opens a list drawn with the game's RenderText over the hidden entries.
# Up / down choose, A / left / right toggle, B closes. The choice is a bit field in the save data +0x70C
# (unused by the game, behind the cup save +0x700..+0x70B) and mirrored to VAR_OPTS every main menu frame.
# Sites (US, REL static unless noted; found with the TE decomp's disassembly of the US REL, 2026-12-06):
#   norm   0x80913C50  main menu input (r28 = inputs: +0 held, +4 pressed, +0xC repeat; r31 = work)
#   info   0x80913C78  lwzx r0,r5,r4: help text of the entry -> none for the settings entry (CR0 live!)
#   draw   0x80917B58  TM2D_ModeSelect after Sys2d_DrawObject: the list (slot 0 object, r30)
#   grey / effect      hide the entries / the cursor light while the list is open
#   player (section stub, every rider every frame): air / rings / autopilot, "race running" stamp
#   hud    main.dol 0x800659C0 (2D element draw, TE hooks it for its HUD option): skipped while racing
#   fog    0x8084A0C4  lwz r29,0xc(r30): fog start / end of the stage -> 0 / 0 (as TE's "Disable fog")
#   attack 0x80898154  lbz r4,0x1034(r26) in the attack check (r26 attacker): return 0 = no attack
#   music  the stage music hooks (_music_code) start no song
SET_CODE = MOD_SECTION + 0x4000
VAR_OPTS = MOD_SECTION + 0x4E00          # bit field (OPT_*), = save +0x70C
VAR_SET_OPEN = MOD_SECTION + 0x4E04      # list open
VAR_SET_ROW = MOD_SECTION + 0x4E08       # chosen row
VAR_RACE_CNT = MOD_SECTION + 0x4E0C      # gu32GameCnt of the last rider update (race running)
VAR_EFFECT_HID = MOD_SECTION + 0x4E10    # cursor light hidden by us
VAR_HUD_CNT = MOD_SECTION + 0x4E14       # retrace count of the last GameCtrl lookup (HUD option)
VAR_HUD_STATE = MOD_SECTION + 0x4E18     # GameCtrl task state found then (0 = none)
PAUSE_FLAG = 0x8021BB88                  # gu32Game_PauseFlag (main.dol sbss)
OBJ_START = 0x8021C30C                   # StartOfObjectsPointer: ObjectNode array (0x20 each, +0xE group, +0x14 state)
OBJ_COUNT = 0x8021C310                   # CurrentObjectAmount (u16)
SET_VALS = MOD_SECTION + 0x4E20          # per row: value text id with bit clear / set
SET_TABLES = MOD_SECTION + 0x4E40        # text tables (einstellungen.build_tables), up to the section end
SAVE_OPTS = 0x70C
OPT_MUSIC, OPT_AIR, OPT_RINGS, OPT_HUD, OPT_FOG, OPT_AUTO, OPT_ATTACK, OPT_PERF, OPT_TYPES = (1 << k for k in range(9))
# OPT_TYPES (2026-12-15, user via main session "Für das Einstellungsmenü wäre das super!"): the human rider gets
# typeAttributes (+0xBD3, bits 1 speed / 2 fly / 4 power, built once by InitGearData from character type | gear
# extraTypeAttributes) = 7 every frame in the rider stub, so every character can take every shortcut. CPU riders
# and the gear (air / ring use, air gain) stay as they are.
RENDER_TEXT = 0x80007300                 # main.dol
GAS_SUBFONT = 0x801AFC9C                 # main.dol bss: subfont k = +0xC * k (header pointer first)
TEXLIST_SUBFONT = 0x801AFC60             # main.dol bss: glyph texture of subfont k = +4 * k
MSG_LANG = 0x8021B8E0                    # geMessageLanguage (0-5 = J E F G S I)
GAME_CNT = 0x8021BB64                    # gu32GameCnt
SND_MENU = 0x80915F50                    # REL: menu sound (r3 = 0xA90000xx)
SET_SITE_NORM = 0x80913C50
SET_SITES = {"info": (0x80913C78, 0x7C05202E), "draw": (0x80917B58, 0x80010014),
             "fog": (0x8084A0C4, 0x83BE000C), "attack": (0x80898154, 0x889A1034)}
ATTACK_END = 0x808985C8                  # epilogue of the attack check (r3 = result)
HUD_SITE = 0x800659C0                    # main.dol: stwu r1, -0x30(r1)
BEQLR, BNELR = 0x4D820020, 0x4C820020
SET_X, SET_VAL_X, SET_Y, SET_PITCH = 100, 430, 100, 26
SET_COLORS = (0xFFFFFFFF, 0xFFD020FF, 0xB4B4B4FF)   # row, chosen row, hint


def cmpwi7(ra, imm): return _d(11, 7 << 2, ra, imm)
def beq7(src, dst): return _bc(12, 30, src, dst)
def bne7(src, dst): return _bc(4, 30, src, dst)
def slw(ra, rs, rb): return _x(rs, ra, rb, 24)
def xor(ra, rs, rb): return _x(rs, ra, rb, 316)
def xori(ra, rs, imm): return _d(26, rs, ra, imm)
def lbzx(rt, ra, rb): return _x(rt, ra, rb, 87)
def stmw(rs, d, ra): return _d(47, rs, ra, d)
def lmw(rt, d, ra): return _d(46, rt, ra, d)
def cmplw(ra, rb): return (31 << 26) | (ra << 16) | (rb << 11) | (32 << 1)


def _settings_code(n_rows, hint_id):
    if ha(VAR_OPTS) != ha(VAR_EFFECT_HID):
        raise ValueError("settings variables must share their upper half")
    V = lambda addr: lo(addr)
    a = Asm(SET_CODE)
    # --- main menu input (called from the mode lock "norm" code, r12 = return address into the REL)
    a.label("norm")
    a(stwu(1, -0x20, 1), mflr(0), stw(0, 0x24, 1), stw(4, 0x08, 1), stw(29, 0x0C, 1), stw(30, 0x10, 1))
    a(addis(30, 12, ha(SND_MENU - (SET_SITE_NORM + 4))), addi(30, 30, lo(SND_MENU - (SET_SITE_NORM + 4))))
    a(li(29, 0)).br(bl, "save")
    a(cmpwi(11, 0)).br(beq, "n_end")
    a(lwz(10, SAVE_OPTS, 11), lis(8, ha(VAR_OPTS)), stw(10, V(VAR_OPTS), 8), lwz(7, V(VAR_SET_OPEN), 8))
    a(lbz(6, 0x39, 31), cmpwi(6, 0)).br(beq, "n_main")
    a(li(0, 0), stw(0, V(VAR_SET_OPEN), 8)).br(b_, "n_end")          # other title menus: closed
    a.label("n_main")
    a(cmpwi(7, 0)).br(bne, "n_open")
    a(lbz(6, 0xD, 31), extsb_(6, 6), cmpwi(6, 1)).br(bne, "n_end")    # cursor on the settings entry
    a(lwz(6, 4, 28), andi_(6, 6, 1)).br(beq, "n_end")                 # + A
    a(li(0, 1), stw(0, V(VAR_SET_OPEN), 8), li(0, 0), stw(0, V(VAR_SET_ROW), 8), lis(29, 0xA900)).br(b_, "n_zero")
    a.label("n_open")
    a(lwz(6, 4, 28), lwz(5, 0xC, 28), andi_(0, 6, 2)).br(beq, "n_nb")
    a(li(0, 0), stw(0, V(VAR_SET_OPEN), 8), lis(29, 0xA900), addi(29, 29, 0x200)).br(b_, "n_zero")   # B: close
    a.label("n_nb")
    a(lwz(7, V(VAR_SET_ROW), 8), andi_(0, 5, 0x1010)).br(beq, "n_nu")
    a(addi(7, 7, -1), cmpwi(7, 0)).br(bge, "n_mv")
    a(li(7, n_rows - 1)).br(b_, "n_mv")
    a.label("n_nu")
    a(andi_(0, 5, 0x2020)).br(beq, "n_nd")
    a(addi(7, 7, 1), cmpwi(7, n_rows)).br(blt, "n_mv")
    a(li(7, 0))
    a.label("n_mv")
    a(stw(7, V(VAR_SET_ROW), 8), lis(29, 0xA900)).br(b_, "n_zero")
    a.label("n_nd")
    a(andi_(0, 6, 0xC0C1)).br(beq, "n_zero")                          # A, left, right: toggle
    a(li(0, 1), slw(0, 0, 7), xor(10, 10, 0), stw(10, SAVE_OPTS, 11), stw(10, V(VAR_OPTS), 8), lis(29, 0xA900))
    a.label("n_zero")                                                   # the game sees no input
    a(li(0, 0), stw(0, 0, 28), stw(0, 4, 28), stw(0, 0xC, 28))
    a.label("n_end")
    a(cmpwi(29, 0)).br(beq, "n_ret")
    a(mr(3, 29), mtctr(30), bctrl())
    a.label("n_ret")
    a(lwz(4, 0x08, 1), lwz(29, 0x0C, 1), lwz(30, 0x10, 1), lwz(0, 0x24, 1), mtlr(0), addi(1, 1, 0x20), blr())
    # --- save data address -> r11 (0 if the REL is not there), leaf
    a.label("save")
    a(lis(11, 0x8000), lwz(11, 0x30C8, 11), cmpwi(11, 0), BEQLR)
    a(lwz(11, 0x10, 11), lwz(11, 0x20, 11), cmpwi(11, 0), BEQLR)
    a(addis(11, 11, ha(SAVE_BSS_OFFSET)), addi(11, 11, lo(SAVE_BSS_OFFSET)), blr())
    # --- help text: none for the settings entry (CR0 is live here -> CR7)
    a.label("info")
    a(lwzx(0, 5, 4), lbz(12, 0x39, 31), cmpwi7(12, 0), 0x4C9E0020)    # bnelr cr7
    a(lbz(12, 0xD, 31), cmpwi7(12, 1), 0x4C9E0020, li(0, -1), blr())
    # --- the list (after the slot-0 entry was drawn)
    a.label("draw")
    a(lis(12, ha(VAR_SET_OPEN)), lwz(12, V(VAR_SET_OPEN), 12), cmpwi(12, 0)).br(beq, "d_out")
    a(lbz(12, 0x36, 30), cmplwi(12, 0xB4)).br(bne, "d_out")
    a(lbz(12, 0x37, 30), cmpwi(12, 0)).br(bne, "d_out")
    a(stwu(1, -0x40, 1), mflr(0), stw(0, 0x44, 1), stmw(25, 0x1C, 1))
    a(lfs(0, 0xA8, 30), stfs(0, 0x10, 1))
    a(lis(12, ha(MSG_LANG)), lwz(12, lo(MSG_LANG), 12), cmplwi(12, 5)).br(ble, "d_lang")
    a(li(12, 1))
    a.label("d_lang")
    a(slwi(12, 12, 2), lis(11, ha(SET_TABLES)), addi(11, 11, lo(SET_TABLES)), lwzx(29, 11, 12))
    a(lis(11, ha(GAS_SUBFONT)), lwz(11, lo(GAS_SUBFONT), 11), cmpwi(11, 0)).br(beq, "d_done")
    a(stw(11, 0, 29))                                                   # header of the loaded menu font
    a(lis(12, ha(VAR_OPTS)), lwz(26, V(VAR_OPTS), 12), lwz(25, V(VAR_SET_ROW), 12), li(28, 0), li(27, SET_Y))

    def text(a, x, width, tid_reg=None, tid=None, color_reg=31, y_reg=27, y_add=0):
        a(li(3, x))
        a(addi(4, y_reg, y_add) if y_add else mr(4, y_reg))
        if color_reg is None:
            c = SET_COLORS[2]
            a(lis(5, c >> 16), ori(5, 5, c & 0xFFFF))
        else:
            a(mr(5, color_reg))
        a(li(6, width), li(7, 0))
        a(li(8, tid) if tid is not None else mr(8, tid_reg))
        a(mr(9, 29), lis(10, ha(TEXLIST_SUBFONT)), lwz(10, lo(TEXLIST_SUBFONT), 10), lfs(1, 0x10, 1))
        a.br(bl, RENDER_TEXT)

    a.label("d_loop")
    c0, c1 = SET_COLORS[0], SET_COLORS[1]
    a(lis(31, c0 >> 16), ori(31, 31, c0 & 0xFFFF), cmpw(28, 25)).br(bne, "d_col")
    a(lis(31, c1 >> 16), ori(31, 31, c1 & 0xFFFF))
    a.label("d_col")
    text(a, SET_X, SET_VAL_X - SET_X - 10, tid_reg=28)
    a(srw(0, 26, 28), andi_(0, 0, 1), slwi(12, 28, 1), add(12, 12, 0))
    a(lis(11, ha(SET_VALS)), addi(11, 11, lo(SET_VALS)), lbzx(30, 11, 12))   # r30 free here (saved)
    text(a, SET_VAL_X, 160, tid_reg=30)
    a(addi(27, 27, SET_PITCH), addi(28, 28, 1), cmpwi(28, n_rows)).br(blt, "d_loop")
    text(a, SET_X, 600 - SET_X, tid=hint_id, color_reg=None, y_add=12)
    a.label("d_done")
    a(lmw(25, 0x1C, 1), lwz(0, 0x44, 1), mtlr(0), addi(1, 1, 0x40))
    a.label("d_out")
    a(lwz(0, 0x14, 1), blr())
    # --- every rider, every frame (section stub; r4 = rider)
    def maxair(a):                                      # air = maximum of the level
        a(lbz(10, 0x102E, 4), mulli(10, 10, 0x38), add(10, 10, 4), lwz(10, 0x8F8, 10), stw(10, 0x984, 4))

    a.label("player")                                   # leaf (called from the section stub)
    a(lis(12, ha(GAME_CNT)), lwz(11, lo(GAME_CNT), 12), lis(12, ha(VAR_OPTS)), stw(11, V(VAR_RACE_CNT), 12))
    a(lwz(11, V(VAR_OPTS), 12), andi_(0, 11, OPT_AIR)).br(beq, "p_ring")
    a(lwz(0, 0x9D4, 4), andi_(0, 0, 0x400)).br(bne, "p_ring")         # ring gear: air = rings
    maxair(a)
    a.label("p_ring")
    a(andi_(0, 11, OPT_RINGS)).br(beq, "p_auto")
    a(lwz(0, 0x9D4, 4), andi_(0, 0, 0x400)).br(beq, "p_100")
    maxair(a)
    a.br(b_, "p_auto")
    a.label("p_100")
    a(li(0, 100), stw(0, 0xB98, 4))
    a.label("p_auto")
    a(andi_(0, 11, OPT_TYPES)).br(beq, "p_auto2")
    a(lbz(0, 0xBD, 4), cmpwi(0, 0)).br(bne, "p_auto2")                  # human riders only
    a(li(0, 7), stb(0, 0xBD3, 4))                                       # all types
    a.label("p_auto2")
    a(andi_(0, 11, OPT_AUTO), BEQLR)
    a(lbz(0, 0xBD, 4), cmpwi(0, 0), BNELR)                             # human riders only
    a(lwz(10, 0, 4), cmpwi(10, 0), BEQLR)
    a(lwz(9, 0xC, 10), andi_(9, 9, 0x20), BEQLR)                       # D-pad down pressed
    a(lwz(9, 8, 10), andi_(9, 9, 0x800), BEQLR)                        # + Z held
    a(lbz(0, 0xBC, 4), xori(0, 0, 1), stb(0, 0xBC, 4), blr())         # computer drives / gives back
    # --- 2D elements (main.dol): nothing while a race runs and the display is off
    a.label("hud")
    a(lis(12, ha(PV + PV_DRAW)), lwz(11, lo(PV + PV_DRAW), 12), cmpwi(11, 0)).br(bne, "h_orig")   # performance display
    a(lis(12, ha(VAR_OPTS)), lwz(11, V(VAR_OPTS), 12), andi_(0, 11, OPT_HUD)).br(beq, "h_orig")
    # 2026-12-16 (user, GameCube shoot: pause menu / retry-quit-replay were hidden too): hide only while the
    # GameCtrl task (object list, group 1) is in race state 6 / 7 and the game is not paused, like TE's
    # DebugMenuHandler_DisableHUD (partial). The object list is searched once per retrace (cached).
    a(lis(11, ha(PAUSE_FLAG)), lwz(0, lo(PAUSE_FLAG), 11), cmpwi(0, 0)).br(bne, "h_orig")
    a(lis(11, ha(RETRACE_CNT)), lwz(0, lo(RETRACE_CNT), 11), lwz(11, V(VAR_HUD_CNT), 12), cmpw(0, 11)).br(beq, "h_cached")
    a(stw(0, V(VAR_HUD_CNT), 12), lis(11, ha(OBJ_START)), lhz(0, lo(OBJ_COUNT), 11), lwz(11, lo(OBJ_START), 11))
    a(cmpwi(0, 0)).br(beq, "h_none")
    a(mtctr(0))
    a.label("h_loop")
    a(lhz(0, 0xE, 11), cmpwi(0, 1)).br(beq, "h_found")
    a(addi(11, 11, 0x20)).br(bdnz, "h_loop")
    a.label("h_none")
    a(li(0, 0)).br(b_, "h_store")
    a.label("h_found")
    a(lbz(0, 0x14, 11))
    a.label("h_store")
    a(stw(0, V(VAR_HUD_STATE), 12))
    a.label("h_cached")
    a(lwz(0, V(VAR_HUD_STATE), 12), cmpwi(0, 6)).br(beq, "h_hide")
    a(cmpwi(0, 7)).br(bne, "h_orig")
    a.label("h_hide")
    a(blr())
    a.label("h_orig")
    a(stwu(1, -0x30, 1)).br(b_, HUD_SITE + 4)
    # --- fog (REL)
    a.label("fog")
    a(lwz(29, 0xC, 30), lis(12, ha(VAR_OPTS)), lwz(12, V(VAR_OPTS), 12), andi_(12, 12, OPT_FOG), BEQLR)
    a(li(12, 0), stw(12, 0, 29), stw(12, 4, 29), blr())
    # --- attack check (REL): no attacks
    a.label("attack")
    a(lis(12, ha(VAR_OPTS)), lwz(12, V(VAR_OPTS), 12), rlwinm(12, 12, 0, 25, 25), cmpwi7(12, 0)).br(bne7, "a_off")
    a(lbz(4, 0x1034, 26), blr())
    a.label("a_off")
    d = ATTACK_END - (SET_SITES["attack"][0] + 4)
    a(mflr(12), addis(12, 12, ha(d)), addi(12, 12, lo(d)), li(3, 0), mtctr(12), bctr())
    words = a.words()
    if SET_CODE + 4 * len(words) > MODE_LOCK_CODE:
        raise ValueError("settings code too large")
    return words, a.labels


def rlwinm(ra, rs, sh, mb, me): return (21 << 26) | (rs << 21) | (ra << 16) | (sh << 11) | (mb << 6) | (me << 1)


# ------------------------------------------------------------------ patches
# --------------------------------------------------------- ColdEggRobo (0x1CFC) on free gsStObj fields
# Mementos-Karte 2026-12-13 (notes mementos_roboter_patch.md): the robots keep model / texture pointers in fixed
# gsStObj fields (+0x9C..+0xB0); on stage 7 (Digital Dimension) DrawMap07_15_Task writes a counter to +0x9C and
# group 0x2B05 writes +0xA0..+0xB4 -> the robot reads a counter as model pointer, the race hangs while loading.
# Patch: SetArchiveBinary stores, ObjectColdEggRobo_Task and both draw functions read +0x124/128/12C/130/16C/170
# instead (only used by groups 0x3117/0x3124, no race stage). Global; Ice Factory / Oasis 5-3 use the new fields
# the same way. Static REL addresses (module at 0x80800000), no relocations there; old words checked.
COLDROBO_WORDS = [
    (0x80844D54, 0x80A10068, 0x80A10054),   # SetArchiveBinary: lwz r5,0x68(r1)  -> 0x54 (model -> +0x124)
    (0x80844D5C, 0x80C101D8, 0x80C10050),   #                   lwz r6           -> +0x128
    (0x80844D60, 0x80E101DC, 0x80E10058),   #                   lwz r7           -> +0x12C
    (0x80844D68, 0x810101E0, 0x810100E4),   #                   lwz r8           -> +0x130
    (0x80844D6C, 0x812101E4, 0x812100AC),   #                   lwz r9           -> +0x16C
    (0x80844D70, 0x814101E8, 0x814100B0),   #                   lwz r10          -> +0x170
    (0x809A7C8C, 0x8383009C, 0x83830124),   # ObjectColdEggRobo_Task lwz r28,0x9c(r3) -> 0x124
    (0x809A7C94, 0x836300B0, 0x83630170),   #                        lwz r27,0xb0(r3) -> 0x170
    (0x809A94B0, 0x83E500A0, 0x83E50128),   # iOnlyViewDrawObjColdEggRobo lwz r31,0xa0(r5) -> 0x128
    (0x809A94B8, 0x832500AC, 0x8325016C),   #                             lwz r25,0xac(r5) -> 0x16C
    (0x809A916C, 0x81DF00A0, 0x81DF0128),   # iMutiViewDrawObjColdEggRobo lwz r14,0xa0(r31) -> 0x128
    (0x809A9174, 0x83BF00AC, 0x83BF016C),   #                             lwz r29,0xac(r31) -> 0x16C
]


# EggRoboT 0x1B6C (Mementos card 2026-12-13, notes mementos_roboter_patch.md "Nachtrag"): 0x1CFC draws through a
# GNV vertex-animation work object, a swapped-in model stays invisible; 0x1B6C draws its model directly
# (GetSet_GnoTex2). Its fields +0x64/+0x68 collide with the lap-switch map groups 0x67/0x6C on 7-5 -> moved to
# +0x144/+0x148 (owned only by 0x311a, read only by GFire code). Static addresses, no relocations, old words checked.
EGGROBO_WORDS = [
    (0x80844820, 0x80A1021C, 0x80A100BC),   # SetArchiveBinary case 0x1B6C: model -> +0x144 (stack slot 0xbc)
    (0x80844828, 0x80C10220, 0x80C100C0),   # textures -> +0x148 (stack slot 0xc0)
    (0x809A5F90, 0x83830064, 0x83830144),   # ObjectEggRoboT_Task
    (0x809A7BCC, 0x83640068, 0x83640148),   # iOnlyViewDrawObjEggRoboT
    (0x809A7928, 0x82110068, 0x82110148),   # iMutiViewDrawObjEggRoboT
]


# ------------------------------------------------------------------ course menu texts (2026-12-15)
# Own tracks show their own English description in the course menu instead of the original stage's help text
# (user via main session: the text belongs to the track, from strecken/<track>/route.json "beschreibung").
# The game draws the help text in TM2D_Info_Message (US 0x80916BC8) from gsInfoMessage (0x809F1D20: +0 text
# number, -1 = no box and no text; +0xC font number) with CenterText / RenderText and gasSubFont[font] = {header,
# string pointer array, 0}. Hook C (course menu, every frame) writes 0x1000 + slot index for entries 2-4 with a
# text, -1 without; hooks A/B (before CenterText / RenderText) point the font struct to ours (header copied from
# the game's, array = [KT_BUF]) and the number to 0. Hook A converts the ASCII text into glyphs with the table
# of the current language (einstellungen.char_map). Slot index = (entry - 2) * 8 + region (0-7).
KT_CODE = MOD_SECTION + 0x6000
KT_STRUCT = MOD_SECTION + 0x6200        # {header, KT_ARRAY, 0}
KT_ARRAY = MOD_SECTION + 0x620C         # [KT_BUF]
KT_LANGOK = MOD_SECTION + 0x6210        # 6 bytes: language has a character table
KT_TEXT = MOD_SECTION + 0x6220          # 24 pointers to ASCII strings (0 = none)
KT_BUF = MOD_SECTION + 0x6280           # glyph string, up to 127 characters
KT_MAP = MOD_SECTION + 0x6380           # 6 x 128 u16: glyph per ASCII code (0 = missing)
KT_STR = MOD_SECTION + 0x6980           # the strings, up to the section end
KT_SITE_C = 0x80939654                  # stw r3, 0(r6)   (course menu: help text number -> gsInfoMessage)
KT_SITE_A = 0x80916D24                  # add r6, r0, r6  (TM2D_Info_Message: font struct for CenterText)
KT_SITE_B = 0x80916D84                  # add r9, r9, r11 (TM2D_Info_Message: font struct for RenderText)
KT_LINE = 40                            # wrap into two lines above this many characters
BGELR = 0x4C800020


def lhzx(rt, ra, rb): return _x(rt, ra, rb, 279)
def sthu(rs, d, ra): return _d(45, rs, ra, d)
def cmplwi7(ra, imm): return _d(10, 7 << 2, ra, imm)
def blt7(src, dst): return _bc(12, 28, src, dst)
def bgt7(src, dst): return _bc(12, 29, src, dst)


def _kurstext_code():
    a = Asm(KT_CODE)
    a.label("c")                                        # r29 = work, r6 = &gsInfoMessage, r3 = text number; CR0 live
    a(lbz(12, 0x1A, 29), cmpwi7(12, 2)).br(blt7, "c_store")
    a(lbz(11, 0xD, 29), extsb_(11, 11), add(11, 29, 11), lbz(11, 0x10, 11))      # region 0-7
    a(addi(12, 12, -2), slwi(12, 12, 3), add(11, 11, 12), li(3, -1))             # slot index
    a(lis(10, ha(MSG_LANG)), lwz(10, lo(MSG_LANG), 10), cmplwi7(10, 5)).br(bgt7, "c_store")
    a(lis(9, ha(KT_LANGOK)), addi(9, 9, lo(KT_LANGOK)), lbzx(9, 9, 10), cmpwi7(9, 0)).br(beq7, "c_store")
    a(slwi(9, 11, 2), lis(10, ha(KT_TEXT)), addi(10, 10, lo(KT_TEXT)), lwzx(9, 10, 9), cmpwi7(9, 0)).br(beq7, "c_store")
    a(addi(3, 11, 0x1000))
    a.label("c_store")
    a(stw(3, 0, 6), blr())
    a.label("a")                                        # r30 = number, r31 = &gsInfoMessage; free r0, r7-r12
    a(add(6, 0, 6), addi(7, 30, -0x1000), cmplwi(7, 24), BGELR)
    a(lbz(8, 0xC, 31), cmpwi(8, 0), BNELR)
    a(lis(9, ha(KT_STRUCT)), addi(9, 9, lo(KT_STRUCT)), lwz(10, 0, 6), stw(10, 0, 9), mr(6, 9), li(5, 0))
    a(slwi(7, 7, 2), lis(10, ha(KT_TEXT)), addi(10, 10, lo(KT_TEXT)), lwzx(7, 10, 7), addi(7, 7, -1))
    a(lis(10, ha(MSG_LANG)), lwz(10, lo(MSG_LANG), 10), slwi(10, 10, 8))
    a(lis(11, ha(KT_MAP)), addi(11, 11, lo(KT_MAP)), add(11, 11, 10))
    a(lis(12, ha(KT_BUF - 2)), addi(12, 12, lo(KT_BUF - 2)), li(9, 127), mtctr(9))
    a.label("a_loop")
    a(lbzu(8, 1, 7), cmpwi(8, 0)).br(beq, "a_end")
    a(andi_(8, 8, 0x7F), slwi(8, 8, 1), lhzx(8, 11, 8), cmpwi(8, 0)).br(beq, "a_next")
    a(sthu(8, 2, 12))
    a.label("a_next")
    a.br(bdnz, "a_loop")
    a.label("a_end")
    a(lis(8, 0), ori(8, 8, 0x8000), sthu(8, 2, 12), blr())
    a.label("b")                                        # r30 = number, r26 = font no.; free r0, r7, r11, r12
    a(add(9, 9, 11), addi(11, 30, -0x1000), cmplwi(11, 24), BGELR)
    a(cmpwi(26, 0), BNELR)
    a(lis(9, ha(KT_STRUCT)), addi(9, 9, lo(KT_STRUCT)), li(8, 0), blr())
    words = a.words()
    if KT_CODE + 4 * len(words) > KT_STRUCT:
        raise ValueError("course text code too large")
    return words, {k: a.labels[k] for k in ("a", "b", "c")}


def kurstext_umbruch(t, n=KT_LINE):
    """two lines (\n at the space nearest the middle) when longer than n characters"""
    if len(t) <= n or " " not in t:
        return t
    mitte = len(t) / 2
    k = min((i for i, c in enumerate(t) if c == " "), key=lambda i: abs(i - mitte))
    return t[:k] + "\n" + t[k + 1:]


def _kurstext_data(texte, font_dir, langs):
    """texte: {slot index 0-23: ASCII text}; font_dir: folder with TSGM<lang>; -> list of (addr, words)"""
    import einstellungen
    ref = os.path.join(font_dir, "TSGMG")
    if not os.path.exists(ref):
        ref = os.path.join(os.path.dirname(__file__), "..", "extracted_us", "files", "TSGMG")
    maps, ok = bytearray(6 * 256), bytearray(8)
    for k, lang in enumerate(einstellungen.LANG_ORDER):
        if lang not in langs or lang == "J":                # Japanese font: hardly any latin letters
            continue
        cmap = einstellungen.char_map(os.path.join(font_dir, "TSGM" + lang), ref)
        if not cmap:
            continue
        ok[k] = 1
        for c in range(128):
            ch = chr(c)
            if ch == " ":
                g = 0x8002
            elif ch == "\n":
                g = 0x8001
            elif ch in cmap:
                i, w = cmap[ch]
                g = ((0x40 | w) << 8) | i
            else:
                g = 0
            struct.pack_into(">H", maps, k * 256 + 2 * c, g)
        fehlt = sorted({ch for t in texte.values() for ch in t if ch not in cmap and ch not in " \n"})
        if fehlt:
            print("Kurstexte: Schrift %s ohne %s" % (lang, "".join(fehlt)))
    ptrs, blob = [0] * 24, bytearray()
    for idx, t in sorted(texte.items()):
        t = kurstext_umbruch(t)
        if len(t) > 126:
            raise ValueError("Kurstext zu lang (Platz %d): %s" % (idx, t))
        ptrs[idx] = KT_STR + len(blob)
        blob += t.encode("ascii", "replace") + b"\0"
    blob += bytes(-len(blob) % 4)
    if KT_STR + len(blob) > KC_DATA:
        raise ValueError("course texts do not fit into the mod section")
    w = lambda b: list(struct.unpack(">%dI" % (len(b) // 4), bytes(b)))
    return [(KT_STRUCT, [0, KT_ARRAY, 0, KT_BUF], None), (KT_LANGOK, w(ok), None), (KT_TEXT, ptrs, None),
            (KT_MAP, w(maps), None), (KT_STR, w(blob), None)]


# ------------------------------------------------------------------ path ride camera (2026-12-15, test only)
# During our own path rides (ActionPathMove_Task, player+0x1032 == 2 while the stage has our ride triggers,
# VAR_RIDES != 0 - the original Green Cave centipede ride has none) the game uses camera preset 0x60, which stays
# far outside, often inside hills (Mystic spiral). Hook in UpdateCamera (US-REL 0x808028C4 `stw r0,4(r16)`, after
# the camera position is final, before it is copied; r23 = player, r16 = NNS camera, +0x14 position): the camera is
# pulled to at most KC_DIST from the player and KC_HIGH higher, blended in/out over 15 frames.
KC_DATA = MOD_SECTION + 0x6E00          # 0.5, 1.5, dist, dist^2, high, step, 0, 1, blend
KC_CODE = MOD_SECTION + 0x6E40
KC_SITE = 0x808028C4
KC_DIST, KC_HIGH = float(os.environ.get("OC_KC_DIST", 8.0)), float(os.environ.get("OC_KC_HIGH", 3.0))


def fadds(ft, fa, fb): return (59 << 26) | (ft << 21) | (fa << 16) | (fb << 11) | (21 << 1)
def fmr(ft, fb): return (63 << 26) | (ft << 21) | (fb << 11) | (72 << 1)
def frsqrte(ft, fb): return (63 << 26) | (ft << 21) | (fb << 11) | (26 << 1)


def _pfadkamera():
    d = Asm(KC_CODE)
    HALF, ONEHALF, DIST, DIST2, HIGH, STEP, ZERO, ONE, BV = range(0, 36, 4)
    d.label("cam")
    d(stw(0, 4, 16), lis(12, ha(KC_DATA)), addi(12, 12, lo(KC_DATA)), lfs(6, BV, 12), lfs(7, STEP, 12))
    d(lis(11, ha(VAR_RIDES)), lwz(11, lo(VAR_RIDES), 11), cmpwi(11, 0)).br(beq, "down")
    d(lbz(11, 0x1032, 23), cmpwi(11, 2)).br(bne, "down")
    d(fadds(6, 6, 7), lfs(7, ONE, 12), fcmpu(6, 7)).br(ble, "store")
    d(fmr(6, 7)).br(b_, "store")
    d.label("down")
    d(fsubs(6, 6, 7), lfs(7, ZERO, 12), fcmpu(6, 7)).br(bge, "store")
    d(fmr(6, 7))
    d.label("store")
    d(stfs(6, BV, 12), lfs(7, ZERO, 12), fcmpu(6, 7), BEQLR)
    d(lfs(0, 0x14, 16), lfs(1, POS, 23), fsubs(0, 0, 1))
    d(lfs(2, 0x18, 16), lfs(3, POS + 4, 23), fsubs(2, 2, 3))
    d(lfs(4, 0x1C, 16), lfs(5, POS + 8, 23), fsubs(4, 4, 5))
    d(fmuls(8, 0, 0), fmadds(8, 2, 2, 8), fmadds(8, 4, 4, 8), lfs(9, DIST2, 12), fcmpu(8, 9)).br(ble, "near")
    d(frsqrte(9, 8), fmuls(10, 8, 9), fmuls(10, 10, 9), lfs(11, HALF, 12), fmuls(10, 10, 11))
    d(lfs(11, ONEHALF, 12), fsubs(10, 11, 10), fmuls(9, 9, 10), lfs(10, DIST, 12), fmuls(9, 9, 10)).br(b_, "have")
    d.label("near")
    d(lfs(9, ONE, 12))
    d.label("have")
    d(lfs(10, ONE, 12), fsubs(10, 10, 6), fmadds(9, 6, 9, 10))
    d(fmadds(0, 0, 9, 1), stfs(0, 0x14, 16))
    d(fmadds(2, 2, 9, 3), lfs(10, HIGH, 12), fmadds(2, 6, 10, 2), stfs(2, 0x18, 16))
    d(fmadds(4, 4, 9, 5), stfs(4, 0x1C, 16), blr())
    words = d.words()
    if KC_CODE + 4 * len(words) > MOD_SECTION + MOD_SECTION_SIZE:
        raise ValueError("path camera code too large")
    data = list(struct.unpack(">9I", struct.pack(">9f", 0.5, 1.5, KC_DIST, KC_DIST ** 2, KC_HIGH, 1 / 15.0, 0.0, 1.0, 0.0)))
    return [(KC_DATA, data, None), (KC_CODE, words, None)], d.labels["cam"]


# ------------------------------------------------------------------ performance display (2026-12-15)
# User (via main session): "Leistungsanzeige" in the settings menu (OPT_PERF, save +0x70C bit 7; Future has no
# settings menu: Z held + D-pad up in a race toggles it, also in US). Only while a race runs (stamp from the ride
# code, every rider every frame). Measures per game frame, draws at the top right: 3 rows x 16 black/white boxes
# (machine readable, format in WISSEN 16c) and 3 text lines (RenderText, menu font, glyphs via KT_MAP).
# Hooks: main loop REL 0x809BC590 (bl 0x80006778, frame start: mftb) and 0x809BC5B4 (bl 0x8000610C, frame end:
# draw before the copy, retrace bookkeeping after it), DOL 0x80006228 (bl GXDrawDone: time waiting for the GPU).
# Off: ~15 instructions per frame, no drawing.
PV = MOD_SECTION + 0x7000                 # variables
(PV_RACE, PV_DRAW, PV_T0, PV_CPU, PV_GPU, PV_RLAST, PV_RDELTA, PV_LATE, PV_FRAME, PV_WIN0, PV_WINF, PV_FPS,
 PV_M0, PV_M1, PV_MSET, PV_SET) = range(0, 64, 4)
PV_Z = 0x40                               # f32 z of the text (patched live while testing)
PV_TMP = 0x48                             # 12 bytes: the three box rows
PV_NUM = 0x54                             # 12 bytes digit scratch
PERF_ASCII = MOD_SECTION + 0x7060         # ASCII text (3 lines), 0xA0 bytes
PERF_STRUCT = MOD_SECTION + 0x7100        # {font header, PERF_ARRAY, 0}
PERF_ARRAY = MOD_SECTION + 0x710C         # [PERF_GLYPH]
PERF_GLYPH = MOD_SECTION + 0x7110         # glyph string, 0x140 bytes
PERF_CONST = MOD_SECTION + 0x7250         # constant strings
PERF_CODE = MOD_SECTION + 0x7300
PERF_START_SITE, PERF_START_FN = 0x809BC590, 0x80006778
PERF_END_SITE, PERF_END_FN = 0x809BC5B4, 0x8000610C
PERF_DD_SITE, GX_DRAW_DONE = 0x80006228, 0x80030464
GX_SET_GP_METRIC, GX_CLEAR_GP_METRIC = 0x800346E4, 0x80034F2C
DRAW2D = 0x8000833C
RETRACE_CNT = 0x8021BDEC
HALF_RATE = 0x8021BB7C                    # != 0: the game shows every 2nd loop (30 fps mode) -> 2 retraces expected
BUS_CLOCK = 0x800000F8
REL_MODULE_LIST = 0x800030C8              # first module -> +0x10 section table -> +0x20 bss (section 4)
BSS_PLAYERS, BSS_STAGE, BSS_PORTAL_P1 = 0xE3C0, 0x17928, 0x17B49
VAR_VARIANT = MOD_SECTION + 0x5F0         # 0 original, 1-3 = X/Y/Z
PERF_BX, PERF_BY, PERF_CELL = 296, 24, 20 # boxes: 16 x 3 cells of 20 px, top right
PERF_TX, PERF_TY = 296, 92                # text below the boxes
PERF_TEXT = False                         # RenderText in races: unsafe (see draw), off
PERF_SETS = ((12, 16, "TRI", "VTX"), (2, 1, "XFW", "TXI"), (13, 8, "CUL", "TCM"))   # GXPerf0 / GXPerf1 + names


def or_(ra, rs, rb): return _x(rs, ra, rb, 444)
def stbx(rs, ra, rb): return _x(rs, ra, rb, 215)
def srwi(ra, rs, n): return rlwinm(ra, rs, 32 - n, n, 31)


def _leistung_code():
    consts = ["CPU ", " GPU ", "fps\n", "late ", "k\n", "Stg ", " seg ", " lap ", "-XYZ"] + [n for st in PERF_SETS for n in st[2:]]
    blob, caddr = bytearray(), {}
    for t in consts:
        caddr[t] = PERF_CONST + len(blob)
        blob += t.encode("ascii") + b"\0"
    blob += bytes(-len(blob) % 4)
    if PERF_CONST + len(blob) > PERF_CODE:
        raise ValueError("performance display strings too long")
    a = Asm(PERF_CODE)

    def addr(r, v):
        a(lis(r, ha(v)), addi(r, r, lo(v)))

    # --- frame start (REL bl 0x80006778, tail call)
    a.label("fs")
    a(lis(12, ha(VAR_OPTS)), lwz(11, lo(VAR_OPTS), 12), andi_(0, 11, OPT_PERF)).br(beq, "fs_go")
    a(mftb(11), lis(12, ha(PV + PV_T0)), stw(11, lo(PV + PV_T0), 12))
    a.label("fs_go")
    a.br(b_, PERF_START_FN)
    # --- GXDrawDone with timing (DOL bl)
    a.label("dd")
    a(stwu(1, -0x10, 1), mflr(0), stw(0, 0x14, 1), stw(31, 0xC, 1), mftb(31)).br(bl, GX_DRAW_DONE)
    a(mftb(3), subf(3, 31, 3), lis(12, ha(PV + PV_GPU)), stw(3, lo(PV + PV_GPU), 12))
    a(lwz(31, 0xC, 1), lwz(0, 0x14, 1), mtlr(0), addi(1, 1, 0x10), blr())
    # --- frame end (REL bl 0x8000610C)
    a.label("fe")
    a(stwu(1, -0x50, 1), mflr(0), stw(0, 0x54, 1), stmw(24, 0x20, 1), mftb(24))
    addr(31, PV)
    a(lis(12, ha(GAME_CNT)), lwz(11, lo(GAME_CNT), 12), lwz(10, PV_RACE, 31), li(30, 0), cmpwi(10, 0)).br(beq, "fe_p")
    a(subf(10, 10, 11), cmplwi(10, 2)).br(bgt, "fe_p")
    a(li(30, 1))
    a.label("fe_p")
    a(li(29, 0), li(28, 0), cmpwi(30, 0)).br(beq, "fe_on")
    a(lis(12, 0x8000), lwz(12, REL_MODULE_LIST & 0xFFFF, 12), cmpwi(12, 0)).br(beq, "fe_on")
    a(lwz(12, 0x10, 12), lwz(28, 0x20, 12), cmpwi(28, 0)).br(beq, "fe_on")
    a(addis(29, 28, ha(BSS_PLAYERS)), addi(29, 29, lo(BSS_PLAYERS)))
    a(lwz(11, 0, 29), cmpwi(11, 0)).br(beq, "fe_on")                                  # combo Z + D-pad up
    a(lwz(10, 8, 11), andi_(10, 10, 0x800)).br(beq, "fe_on")
    a(lwz(10, 0xC, 11), andi_(10, 10, 0x10)).br(beq, "fe_on")
    a(lis(12, ha(VAR_OPTS)), lwz(10, lo(VAR_OPTS), 12), xori(10, 10, OPT_PERF), stw(10, lo(VAR_OPTS), 12))
    a.label("fe_on")
    a(lis(12, ha(VAR_OPTS)), lwz(10, lo(VAR_OPTS), 12), andi_(10, 10, OPT_PERF)).br(beq, "fe_call")
    a(cmpwi(29, 0)).br(beq, "fe_call")
    a(lwz(11, PV_T0, 31), subf(11, 11, 24), stw(11, PV_CPU, 31))
    # GP metrics (real hardware; Dolphin keeps them 0): read, every 64 frames the next pair, clear
    a(lis(12, 0xCC00), lhz(10, 0x40, 12), lhz(11, 0x42, 12), slwi(11, 11, 16), or_(10, 10, 11), stw(10, PV_M0, 31))
    a(lhz(10, 0x44, 12), lhz(11, 0x46, 12), slwi(11, 11, 16), or_(10, 10, 11), stw(10, PV_M1, 31))
    a(lwz(10, PV_SET, 31), stw(10, PV_MSET, 31), lwz(11, PV_FRAME, 31), andi_(11, 11, 63)).br(bne, "fe_clr")
    a(addi(10, 10, 1), cmpwi(10, len(PERF_SETS))).br(blt, "fe_set")
    a(li(10, 0))
    a.label("fe_set")
    a(stw(10, PV_SET, 31), mulli(10, 10, 2))
    a(lis(11, ha(MOD_SECTION + 0x72F0)), addi(11, 11, lo(MOD_SECTION + 0x72F0)), lbzx(3, 11, 10), addi(10, 10, 1), lbzx(4, 11, 10))
    a.br(bl, GX_SET_GP_METRIC)
    a.label("fe_clr")
    a.br(bl, GX_CLEAR_GP_METRIC)
    a(li(0, 1), stw(0, PV_DRAW, 31)).br(bl, "draw")
    a(li(0, 0), stw(0, PV_DRAW, 31))
    a.label("fe_call")
    a.br(bl, PERF_END_FN)
    # after the frame: retraces since the last shown frame, late frames, fps
    a(lis(12, ha(RETRACE_CNT)), lwz(11, lo(RETRACE_CNT), 12), lwz(10, PV_RLAST, 31), stw(11, PV_RLAST, 31), subf(10, 10, 11))
    a(stw(10, PV_RDELTA, 31), cmpwi(30, 0)).br(beq, "fe_out")
    a(lis(12, ha(HALF_RATE)), lwz(9, lo(HALF_RATE), 12), li(8, 1), cmpwi(9, 0)).br(beq, "fe_e1")
    a(li(8, 2))
    a.label("fe_e1")
    a(cmplw(10, 8)).br(ble, "fe_ok")
    a(cmplwi(10, 30)).br(bgt, "fe_ok")                 # loading pauses do not count
    a(lwz(9, PV_LATE, 31), addi(9, 9, 1), stw(9, PV_LATE, 31))
    a.label("fe_ok")
    a(lwz(9, PV_FRAME, 31), addi(9, 9, 1), stw(9, PV_FRAME, 31))
    a(lwz(9, PV_WIN0, 31), subf(7, 9, 11), cmplwi(7, 60)).br(blt, "fe_w")
    a(stw(11, PV_WIN0, 31), lwz(9, PV_WINF, 31), stw(9, PV_FPS, 31), li(9, 0), stw(9, PV_WINF, 31))
    a.label("fe_w")
    a(lwz(9, PV_WINF, 31), addi(9, 9, 1), stw(9, PV_WINF, 31))
    a.label("fe_out")
    a(lmw(24, 0x20, 1), lwz(0, 0x54, 1), mtlr(0), addi(1, 1, 0x50), blr())

    # --- draw (r31 vars, r29 player 1, r28 bss; r24-r27 free)
    a.label("draw")
    a(stwu(1, -0x20, 1), mflr(0), stw(0, 0x24, 1))
    # tick divisors: r27 = ticks per 1/8 frame (bus / 1920), r26 = ticks per 0.1 ms (bus / 40000)
    a(lis(12, 0x8000), lwz(12, BUS_CLOCK & 0xFFFF, 12), li(11, 1920), divwu(27, 12, 11))
    a(lis(11, 0), ori(11, 11, 40000), divwu(26, 12, 11))
    # row 1: sync 10, frame 8 bit, late 5 bit, parity
    a(lwz(3, PV_FRAME, 31), andi_(3, 3, 0xFF), slwi(3, 3, 5), lwz(4, PV_LATE, 31), andi_(4, 4, 0x1F), or_(3, 3, 4))
    a(lis(25, 0), ori(25, 25, 0x8000)).br(bl, "row")
    a(mr(24, 3))
    # row 2: sync 01, retraces 3 bit, portal letter 5 bit, lap 2 bit, CPU level 3 bit
    a(lwz(3, PV_RDELTA, 31), cmplwi(3, 7)).br(ble, "d_r7")
    a(li(3, 7))
    a.label("d_r7")
    a(slwi(3, 3, 10), addis(12, 28, ha(BSS_PORTAL_P1)), addi(12, 12, lo(BSS_PORTAL_P1)), lbz(4, 0, 12), andi_(4, 4, 0x1F), slwi(4, 4, 5), or_(3, 3, 4))
    a(lbz(4, 0x102A, 29), andi_(4, 4, 3), slwi(4, 4, 3), or_(3, 3, 4))
    a(lwz(4, PV_CPU, 31), divwu(4, 4, 27), cmplwi(4, 7)).br(ble, "d_c7")
    a(li(4, 7))
    a.label("d_c7")
    a(or_(3, 3, 4), li(25, 0x4000)).br(bl, "row")
    a(mr(25, 3))
    # row 3: sync 11, course segment 10 bit, GPU wait level 3 bit
    a(lhz(3, 0x5E6, 29), andi_(3, 3, 0x3FF), slwi(3, 3, 3), lwz(4, PV_GPU, 31), divwu(4, 4, 27), cmplwi(4, 7)).br(ble, "d_g7")
    a(li(4, 7))
    a.label("d_g7")
    a(or_(3, 3, 4), lis(6, 0), ori(6, 6, 0xC000))
    a(mr(7, 25), mr(25, 6)).br(bl, "row")
    a(mr(6, 3), mr(3, 24), mr(4, 7), mr(5, 6))       # r3 row1, r4 row2, r5 row3
    a(stw(3, PV_TMP, 31), stw(4, PV_TMP + 4, 31), stw(5, PV_TMP + 8, 31))
    # background, then the white cells
    C, BX, BY = PERF_CELL, PERF_BX, PERF_BY
    a(li(3, BX - 4), li(4, BY - 4), li(5, BX + 16 * C + 4), li(6, BY + 3 * C + 4), li(7, 0xFF), li(8, 0), li(9, 0), li(10, 2)).br(bl, DRAW2D)
    a(li(27, 0))                                     # row index
    a.label("d_row")
    a(slwi(12, 27, 2), addi(12, 12, PV_TMP), lwzx(25, 31, 12), li(24, 0))
    a.label("d_col")
    a(li(12, 15), subf(12, 24, 12), srw(12, 25, 12), andi_(12, 12, 1)).br(beq, "d_next")
    a(mulli(3, 24, C), addi(3, 3, BX + 1), mulli(4, 27, C), addi(4, 4, BY + 1), addi(5, 3, C - 2), addi(6, 4, C - 2))
    a(li(7, -1), li(8, 0), li(9, 0), li(10, 2)).br(bl, DRAW2D)
    a.label("d_next")
    a(addi(24, 24, 1), cmpwi(24, 16)).br(blt, "d_col")
    a(addi(27, 27, 1), cmpwi(27, 3)).br(blt, "d_row")
    # text: ASCII into PERF_ASCII
    addr(4, PERF_ASCII)
    def s(t):
        addr(3, caddr[t]); a.br(bl, "str")
    def n(load):
        load(); a.br(bl, "num")
    def tenths(load):
        load(); a(lis(12, 0x8000), lwz(12, BUS_CLOCK & 0xFFFF, 12), lis(11, 0), ori(11, 11, 40000), divwu(12, 12, 11), divwu(3, 3, 12))
        a(li(11, 10), divwu(25, 3, 11), mullw(12, 25, 11), subf(26, 12, 3), mr(3, 25)).br(bl, "num")
        a(li(12, 0x2E), stb(12, 0, 4), addi(4, 4, 1), addi(3, 26, 0x30), stb(3, 0, 4), addi(4, 4, 1))
    s("CPU "); tenths(lambda: a(lwz(3, PV_CPU, 31)))
    s(" GPU "); tenths(lambda: a(lwz(3, PV_GPU, 31)))
    a(li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1)); n(lambda: a(lwz(3, PV_FPS, 31))); s("fps\n")
    s("late "); n(lambda: a(lwz(3, PV_LATE, 31)))
    # metric names of the set that was read
    a(li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1), lwz(25, PV_MSET, 31), mulli(25, 25, 8))
    addr(3, caddr["TRI"]); a(add(3, 3, 25)).br(bl, "str")
    a(li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1)); n(lambda: a(lwz(3, PV_M0, 31), li(12, 1000), divwu(3, 3, 12)))
    a(li(12, 0x6B), stb(12, 0, 4), addi(4, 4, 1), li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1))
    addr(3, caddr["TRI"] + 4); a(add(3, 3, 25)).br(bl, "str")
    a(li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1)); n(lambda: a(lwz(3, PV_M1, 31), li(12, 1000), divwu(3, 3, 12))); s("k\n")
    s("Stg "); n(lambda: a(addis(12, 28, ha(BSS_STAGE)), addi(12, 12, lo(BSS_STAGE)), lwz(3, 0, 12)))
    a(li(12, 0x20), stb(12, 0, 4), addi(4, 4, 1), lis(12, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 12), andi_(12, 12, 3))
    addr(3, caddr["-XYZ"]); a(lbzx(12, 3, 12), stb(12, 0, 4), li(12, 0x20), stb(12, 1, 4), addi(4, 4, 2))
    a(addis(12, 28, ha(BSS_PORTAL_P1)), addi(12, 12, lo(BSS_PORTAL_P1)), lbz(12, 0, 12), cmplwi(12, 0x41)).br(bge, "d_let")
    a(li(12, 0x3F))
    a.label("d_let")
    a(stb(12, 0, 4), addi(4, 4, 1))
    s(" seg "); n(lambda: a(lhz(3, 0x5E6, 29)))
    s(" lap "); n(lambda: a(lbz(3, 0x102A, 29)))
    a(li(12, 0), stb(12, 0, 4))
    # glyphs of the current language (KT_MAP; Japanese / missing -> English table, if any)
    if not PERF_TEXT:                     # the menu font is freed in races (pointer stale, memory reused: Future crashed,
        a.br(b_, "d_end")                 # 3-3 showed garbage, 2026-12-15) -> boxes only, the text stays in PERF_ASCII
    a(lis(10, ha(MSG_LANG)), lwz(10, lo(MSG_LANG), 10), cmplwi(10, 5)).br(ble, "d_l1")
    a(li(10, 1))
    a.label("d_l1")
    addr(9, KT_LANGOK); a(lbzx(8, 9, 10), cmpwi(8, 0)).br(bne, "d_l2")
    a(li(10, 1), lbzx(8, 9, 10), cmpwi(8, 0)).br(beq, "d_end")
    a.label("d_l2")
    a(lis(11, ha(GAS_SUBFONT)), lwz(11, lo(GAS_SUBFONT), 11), cmpwi(11, 0)).br(beq, "d_end")
    addr(9, PERF_STRUCT); a(stw(11, 0, 9))
    a(slwi(10, 10, 8)); addr(11, KT_MAP); a(add(11, 11, 10))
    addr(7, PERF_ASCII - 1); addr(12, PERF_GLYPH - 2); a(li(9, 150), mtctr(9))
    a.label("d_cv")
    a(lbzu(8, 1, 7), cmpwi(8, 0)).br(beq, "d_cve")
    a(andi_(8, 8, 0x7F), slwi(8, 8, 1), lhzx(8, 11, 8), cmpwi(8, 0)).br(beq, "d_cvn")
    a(sthu(8, 2, 12))
    a.label("d_cvn")
    a.br(bdnz, "d_cv")
    a.label("d_cve")
    a(lis(8, 0), ori(8, 8, 0x8000), sthu(8, 2, 12))
    a(li(3, PERF_TX), li(4, PERF_TY), li(5, -1), li(6, 640 - PERF_TX - 8), li(7, 0), li(8, 0))
    addr(9, PERF_STRUCT); a(lis(10, ha(TEXLIST_SUBFONT)), lwz(10, lo(TEXLIST_SUBFONT), 10), lfs(1, PV_Z, 31)).br(bl, RENDER_TEXT)
    a.label("d_end")
    a(lwz(0, 0x24, 1), mtlr(0), addi(1, 1, 0x20), blr())
    # --- row(r3 = 13 data bits, r25 = sync bits << 14) -> r3 = 16-bit row with even parity (leaf; r3-r6, r12)
    a.label("row")
    a(slwi(3, 3, 1), mr(5, 3), li(6, 0), li(12, 16), mtctr(12))
    a.label("row_l")
    a(andi_(12, 5, 1), xor(6, 6, 12), srwi(5, 5, 1)).br(bdnz, "row_l")
    a(or_(3, 3, 6), or_(3, 3, 25), blr())
    # --- str(r3 source, r4 dest) -> r4 after the copy (leaf)
    a.label("str")
    a(lbz(12, 0, 3), cmpwi(12, 0), BEQLR)
    a(stb(12, 0, 4), addi(3, 3, 1), addi(4, 4, 1)).br(b_, "str")
    # --- num(r3 value, r4 dest) decimal -> r4 after (leaf; r5-r9, r12)
    a.label("num")
    a(li(5, 0), li(6, 10), addi(9, 31, PV_NUM))
    a.label("num_l")
    a(divwu(7, 3, 6), mullw(8, 7, 6), subf(8, 8, 3), addi(8, 8, 0x30), stbx(8, 9, 5), addi(5, 5, 1), mr(3, 7), cmpwi(3, 0)).br(bne, "num_l")
    a.label("num_c")
    a(addi(5, 5, -1), lbzx(8, 9, 5), stb(8, 0, 4), addi(4, 4, 1), cmpwi(5, 0)).br(bgt, "num_c")
    a(blr())
    words = a.words()
    if PERF_CODE + 4 * len(words) > MOD_SECTION + MOD_SECTION_SIZE:
        raise ValueError("performance display code too large (%d words)" % len(words))
    sets = bytes(v for st in PERF_SETS for v in st[:2])
    tab = sets + bytes(-len(sets) % 4)
    w = lambda b: list(struct.unpack(">%dI" % (len(b) // 4), bytes(b)))
    z = struct.unpack(">I", struct.pack(">f", float(os.environ.get("OC_PERF_Z", "-1.0"))))[0]
    data = [(PV, [0] * 16 + [z] + [0] * 7, None), (PERF_STRUCT, [0, PERF_ARRAY, 0, PERF_GLYPH], None),
            (PERF_CONST, w(blob), None), (MOD_SECTION + 0x72F0, w(tab), None), (PERF_CODE, words, None)]
    return data, {k: a.labels[k] for k in ("fs", "fe", "dd")}


def build_patches(music_slots=None, variant_stages=(1,), sections=None, rides=None, menu_stages=(),
                  main_menu=MAIN_MENU, max_players=2, gp8=True, lang=True, minimaps=None, menu_entries=MENU_ENTRIES,
                  unlock=True, settings=None, kill_heights=None, map_keep=(), kurstexte=None, pfadkamera=False, leistung=False, publikum_aus=()):
    """settings: (folder with the base game's TSGM<lang> files, languages) -> settings menu (needs main_menu).
    music_slots: {'01R': 'M01R.ADX', ...}; variant_stages: stages with an nX archive, or
    {1: [...], 2: [...], 3: [...]} per variant (X, Y, Z); sections / rides / minimaps keyed by
    slot index (stage + 8 * (variant - 1))."""
    if not isinstance(variant_stages, dict):
        variant_stages = {1: variant_stages}
    masks = []
    for m in (1, 2, 3):
        mask = 0
        for st in variant_stages.get(m, ()):
            mask |= 1 << st
        masks.append(mask)
    dol = {
        # OSInit: always start the arena behind the mod section.
        #   0x80009B80  bne -> use BootInfo->arenaLo if set   => nop (always ours)
        #   0x80009B84  lis/addi __ArenaLo (0x8022EFC0)       => ARENA_LO
        #   0x80009BBC  lis/addi _stack_addr (0x8022CFA8), used when no debugger
        #               is present (rounded up to 32)         => ARENA_LO
        "arena": [
            (0x80009B80, [NOP, lis(3, ha(ARENA_LO)), addi(3, 3, lo(ARENA_LO))],
             [0x40820010, lis(3, 0x8023), addi(3, 3, -0x1040)]),
            (0x80009BBC, [lis(3, ha(ARENA_LO)), addi(3, 3, lo(ARENA_LO))],
             [lis(3, 0x8023), addi(3, 3, -0x3058)]),
        ] if not FUTURE_LAYOUT else [
            # Future: OSInit arenaHi: 0x80009BDC bne -> use BootInfo->arenaHi => nop (always ours),
            #   0x80009BE0 lis/addi __ArenaHi (0x81700000) => MOD_SECTION (section sits right above)
            #   => bl copy stub (copies the section up, returns r3 = MOD_SECTION), then on to OSSetArenaHi
            (0x80009BDC, [bl(0x80009BDC, MOD_STUB), NOP, NOP],
             [0x40820010, lis(3, 0x8170), addi(3, 3, 0)]),
        ],
        "system_language": [
            (LANG_HOOK, [bl(LANG_HOOK, LANG_CAVE)], [addi(0, 31, 0x18)]),
            (LANG_CAVE, _lang_cave(), None),
        ],
        "stage_variant": [(VARIANT_CAVE, _variant_cave(), None), (VAR_MASKS, masks, None), (VAR_SCROLL, [0], None),
                          (VAR_MAPSAVE, [0, 0, 0, 0], None), (MAPFIX_CODE, _mapfix_code(map_keep), None)],
    }
    if not lang:                                       # SR Future: English only (other menu files removed)
        del dol["system_language"]
    rel = {"stage_variant": [(0x8083E280, SPRINTF, VARIANT_CAVE)]}   # bl sprintf (stage name)
    if map_keep:                                       # Rundenwechsel: kept variants draw map 1 (lanes)
        dol["stage_variant"].append((MAPIDX_CODE, _mapidx_code(), None))
        rel["stage_variant"].append((MAPIDX_SITE, stw(0, 0x88, 5), MAPIDX_CODE, "replace"))

    data, table = _music_data(music_slots or {})
    code, entry = _music_code(table)
    dol["music"] = [(MUSIC_CODE, code, None), (VAR_VARIANT, [0, 0, 0], None), (MUSIC_DATA, data, None)]
    rel["music"] = [
        (0x8083CEE0, ADXT_START_FNAME, entry["race"]),
        (0x8083CF10, ADXT_START_FNAME, entry["battle"]),
        (0x8083CF3C, ADXT_START_FNAME, entry["other"]),
        (0x808F2790, ADXT_START_FNAME, entry["resume"]),
        (0x808F27B8, ADXT_START_FNAME, entry["resume"]),
    ]

    sdata, maxstep = _section_data(sections or {})
    set_ent = None
    if settings and main_menu:                          # settings menu: story slot -> "Einstellungen"
        import einstellungen
        if 1 not in main_menu:
            main_menu = tuple(main_menu) + (1,)
        tables, _ptrs = einstellungen.build_tables(settings[0], settings[1], SET_TABLES)
        if SET_TABLES + len(tables) > KT_CODE:
            raise ValueError("settings texts do not fit into the mod section")
        set_code, set_ent = _settings_code(einstellungen.N_ROWS, einstellungen.HINT_ID)
        vals = einstellungen.value_ids()
        vals += bytes(-len(vals) % 4)
        dol["settings"] = [
            (SET_CODE, set_code, None),
            (VAR_OPTS, [0] * 8, None),
            (SET_VALS, list(struct.unpack(">%dI" % (len(vals) // 4), vals)), None),
            (SET_TABLES, list(struct.unpack(">%dI" % (len(tables) // 4), tables)), None),
            (HUD_SITE, [b_(HUD_SITE, set_ent["hud"])], [stwu(1, -0x30, 1)]),
        ]
        rel["settings"] = [(site, orig, set_ent[k], "replace") for k, (site, orig) in SET_SITES.items()]
    scode, stubs = _section_code(SECTION_SITES, maxstep, set_ent["player"] if set_ent else False)
    dol["sections"] = [(SECTION_CODE, scode, None), (SECTION_DATA, sdata, None)]
    # new relocations: (site, expected current bl target, new DOL target)
    rel["sections"] = [(site, CHACK_START_GOAL, stub, "add") for site, stub in zip(SECTION_SITES, stubs)]
    dol["rides"] = [(RIDE_CODE, _ride_code(stamp=leistung), None), (RIDE_DATA, _ride_data(rides or {}), None)]
    if menu_stages:
        mmask = 0
        for st in menu_stages:
            mmask |= 1 << st
        mcode, ment = _menu_code(mmask, menu_entries)
        dol["menu"] = [(MENU_CODE, mcode, None), (VAR_MENU, [0], None)]
        rel["menu"] = [(MENU_SITE_KEYS, LI_R0_14, ment["keys"], "replace"),
                       (MENU_SITE_CYCLE, XORI_R0_1, ment["cycle"], "replace"),
                       (MENU_SITE_STAGE, LBZ_R0_1A_R29, ment["stage"], "replace"),
                       (MENU_SITE_ABTN, CLRLWI_R0_R5_31, ment["abtn"], "replace"),
                       (MENU_SITE_PANEL, LBZ_R0_1A_R31, ment["panel"], "replace"),
                       (MENU_SITE_ANIM, LIS_R0_2, ment["anim"], "replace")]
    if gp8:                                             # Grand Prix: 5 cups x 8 races, Custom-Cups, rules on Z
        gcode, gtable, gent = _gp_code()
        dol["gp"] = [(GP_CODE, gcode, None), (GP_TABLE, gtable, None)]
        rel["gp"] = ([(GP_SITE_KEYS, lwz(3, 4, 3), gent["keys"], "replace"),
                      (GP_SITE_INFO, LWZX_R5_R7_R0, gent["info"], "replace")]
                     + [(st, old, new, "word") for st, old, new in GP_SITES_WRAP]
                     + [(st, GP_FIELD_WORDS[st], 0x60000000 if st in GP_SITES_SHOW else _beq_to_bge(GP_FIELD_WORDS[st]),
                         "word") for st in GP_SITES_FIELD]
                     + [(st, GP_IDX_EXTSB[rd], gent["idx%d" % rd], "replace") for st, rd, _rs in GP_SITES_IDX]
                     + [(GP_SITE_SAVE, CLRLWI_R0_R7_24, gent["save"], "replace")]
                     + [(st, cmplwi(0, old), cmplwi(0, new), "word") for st, old, new in GP_SITES_ICON]
                     + [
                      (GP_SITE_RULES, cmpwi(8, 2), cmpwi(8, 0x63), "word"),
                      (GP_SITE_CUP[0], 0x7CA600D0, mr(5, 6), "word"),
                      (GP_SITE_CUP[1], 0x7CA53378, 0x60000000, "word"),
                      (GP_SITE_CUP[2], 0x54A50FFE, 0x60000000, "word"),
                      (GP_SITE_MUL, 0x1C800005, 0x1C800008, "word"),
                      (GP_SITE_STAGE, 0x7CE740AE, gent["stage"], "replace"),
                      (GP_SITE_END, cmpwi(3, 4), gent["end"], "replace")]
                     + [(st, cmpwi(0, 4), cmpwi(0, 7), "word") for st in GP_SITES_LAST]
                     + [(st, cmplwi(0, old), cmplwi(0, new), "word") for st, old, new in GP_SITES_TROPHY])
    if max_players != 4:                                # character select: human player limit
        rel["max_players"] = [(MAX_PLAYERS_SITE, li(0, 4), li(0, max_players), "word")]
    if unlock:                                          # everything unlocked without a save
        ucode, uent = _unlock_code()
        dol["unlock"] = [(UNLOCK_CODE, ucode, None)]
        if not main_menu:                               # else the main menu lock calls it from the same site
            rel["unlock"] = [(UNLOCK_SITE, LBZ_R0_D_R31, uent["site"], "replace")]
    if main_menu:                                       # main menu: only these modes, compacted
        lcode, lent = _mode_lock_code(main_menu, unlock, bool(set_ent))
        dol["mode_lock"] = [(MODE_LOCK_CODE, lcode, None)]
        rel["mode_lock"] = [(site, orig, lent[k], "replace") for k, (site, orig) in MODE_SITES.items()]
    if minimaps:                                        # own minimap for the third tracks
        mcode, ment = _minimap_code()
        dol["minimap"] = [(MAP_CODE, mcode, None), (MAP_TABLE, _minimap_table(minimaps), None)]
        rel["minimap"] = [(MAP_SITE_TE, SPRINTF, ment["te"]),
                          (MAP_SITE_MISSION, SPRINTF, ment["mission"]),
                          (MAP_SITE_TABLE, 0x7F7B0214, ment["table"], "replace")]
    if kill_heights is not None:                       # own kill height per variant track
        dol["kill"] = [(KILL_CODE, _kill_code(), None), (KILL_TABLE, _kill_table(kill_heights), None)]
        rel["kill"] = [(KILL_SITE, LFSX_F0_R3_R0, KILL_CODE, "replace")]
    if publikum_aus:                                   # crowd ambience off on these stage-5 variants (16.12.)
        dol["publikum"] = [(CROWD_CODE, _crowd_code(publikum_aus), None)]
        rel["publikum"] = [(CROWD_SITE, SNDF_SEQIDPLAY, CROWD_CODE)]
    rel["coldrobo"] = [(st, old, new, "word") for st, old, new in COLDROBO_WORDS]
    rel["eggrobo"] = [(st, old, new, "word") for st, old, new in EGGROBO_WORDS]   # robots on stage 7 (Mementos)
    dol["robokugel"] = [(ROBO_CODE, _robo_code(), None)]
    rel["robokugel"] = [(ROBO_SITE, STW_R3_24_R29, ROBO_CODE, "replace")]
    dol["farbwechsel"] = [(FARB_CODE, _farb_code(), None)]
    rel["farbwechsel"] = [(FARB_SITE, CMPLWI_R3_0, FARB_CODE, "replace")]
    dol["divmap08"] = [(DIVMAP_CODE, _divmap_code(), None)]
    rel["divmap08"] = [(DIVMAP_SITE, CMPLWI_R0_0, DIVMAP_CODE, "replace")]
    if kurstexte and (kurstexte[0] or leistung):        # course menu texts: ({slot index: text}, font folder, languages)
        kcode, kent = _kurstext_code()
        dol["kurstext"] = [(KT_CODE, kcode, None)] + _kurstext_data(*kurstexte)
        rel["kurstext"] = [(KT_SITE_C, stw(3, 0, 6), kent["c"], "replace"),
                           (KT_SITE_A, add(6, 0, 6), kent["a"], "replace"),
                           (KT_SITE_B, add(9, 9, 11), kent["b"], "replace")]
    if leistung:                                       # performance display (needs the KT_MAP glyph tables)
        if not (kurstexte and "kurstext" in dol):
            raise ValueError("Leistungsanzeige braucht die Kurstext-Schrifttabellen (kurstexte)")
        lw, le = _leistung_code()
        dol["leistung"] = lw + [(PERF_DD_SITE, [bl(PERF_DD_SITE, le["dd"])], [bl(PERF_DD_SITE, GX_DRAW_DONE)])]
        rel["leistung"] = [(PERF_START_SITE, PERF_START_FN, le["fs"]), (PERF_END_SITE, PERF_END_FN, le["fe"])]
    if pfadkamera:                                     # path ride camera (test only until released)
        kd, ke = _pfadkamera()
        dol["pfadkamera"] = kd
        rel["pfadkamera"] = [(KC_SITE, stw(0, 4, 16), ke, "replace")]
    return dol, rel


def _robo_code():
    a = Asm(ROBO_CODE)
    a(STW_R3_24_R29)                                    # the original store (r3 = new colli, r29 = robot work)
    a(cmpwi(3, 0)).br(beq, "ret")
    a(lis(11, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 11), cmpwi(12, 0)).br(beq, "ret")
    a(lis(11, 0x8000), lwz(11, 0x30C8, 11), cmpwi(11, 0)).br(beq, "ret")     # first module = _Main.rel
    a(lwz(11, 0x10, 11), lwz(11, 0x20, 11), cmpwi(11, 0)).br(beq, "ret")     # section 4 (bss) address
    a(addis(11, 11, ha(ROBO_STAGE_BSS)), lwz(12, lo(ROBO_STAGE_BSS), 11), cmpwi(12, 7)).br(bne, "ret")
    a(lis(12, ROBO_RADIUS >> 16), stw(12, 0x58, 3))
    a.label("ret")(blr())
    words = a.words()
    if ROBO_CODE + 4 * len(words) > FARB_CODE:
        raise ValueError("robot sphere code too big")
    return words


def _divmap_code():
    """DrawMap08_16: variants skip the SEGA-Carnival node toggles (17.12.); originals run them unchanged"""
    a = Asm(DIVMAP_CODE)
    a(lis(12, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 12), cmpwi(12, 0)).br(beq, "orig")
    a(mflr(12), addi(12, 12, DIVMAP_JOIN - (DIVMAP_SITE + 4)), mtlr(12), blr())   # return to the join point
    a.label("orig")(CMPLWI_R0_0, blr())                 # the original compare, cr0 for the bne after the site
    words = a.words()
    if DIVMAP_CODE + 4 * len(words) > ROBO_CODE:
        raise ValueError("divmap code too big")
    return words


def _farb_code():
    a = Asm(FARB_CODE)
    a(lis(12, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 12), cmpwi(12, 0)).br(beq, "orig")
    a(li(3, 0))                                         # variant: nobody counts as "still in the zone"
    a.label("orig")(CMPLWI_R3_0, blr())                 # the original compare, cr0 for the bne after the site
    words = a.words()
    if FARB_CODE + 4 * len(words) > KILL_CODE:
        raise ValueError("lane switch code too big")
    return words


def _crowd_code(variants):
    """stage 5 race start: no crowd sequence for the given variants (1-3 = X/Y/Z)"""
    a = Asm(CROWD_CODE)
    a(lis(11, ha(VAR_VARIANT)), lwz(0, lo(VAR_VARIANT), 11))
    for v in variants:
        a(cmpwi(0, v), 0x4D820020)                     # beqlr: skip the sound
    words = a.words()
    words.append(b_(CROWD_CODE + 4 * len(words), SNDF_SEQIDPLAY))
    if CROWD_CODE + 4 * len(words) > MOD_SECTION + 0x4000:
        raise ValueError("crowd code too big")
    return words


def _kill_code():
    a = Asm(KILL_CODE)
    a(LFSX_F0_R3_R0)                                    # the original load (r3 = table, r0 = stage * 4)
    a(lis(11, ha(VAR_VARIANT)), lwz(12, lo(VAR_VARIANT), 11), cmpwi(12, 0)).br(beq, "ret")
    a(cmplwi(12, 3)).br(bgt, "ret")
    a(cmplwi(0, 4)).br(blt, "ret")
    a(cmplwi(0, 32)).br(bgt, "ret")
    a(mulli(11, 0, 3), slwi(12, 12, 2), add(11, 11, 12))           # 12 * stage + 4 * variant
    a(lis(12, ha(KILL_TABLE - 16)), addi(12, 12, lo(KILL_TABLE - 16)), add(11, 11, 12), lfs(0, 0, 11))
    a.label("ret")(blr())
    words = a.words()
    if KILL_CODE + 4 * len(words) > KILL_TABLE:
        raise ValueError("kill height code too big")
    return words


def _kill_table(heights):
    """heights {(stage 1-8, variant 1-3): float} -> 24 words"""
    out = []
    for st in range(1, 9):
        for v in range(1, 4):
            out.append(struct.unpack(">I", struct.pack(">f", float(heights.get((st, v), KILL_DEFAULT))))[0])
    return out


# --------------------------------------------------------- course minimap
# CourseMap_Task (_Main.rel, US = PAL 0x80818A58) draws the players on the minimap with a per-stage
# entry of 28 bytes (static table, entry = stage - 1): f32 A, B, C, D, int 128, int 256, int rotation
# (0; stage 12 uses 3) - with 0 in the ints every icon sits at one spot (found 2026-12-06). A player at world
# (x, z) (Riders units) sits at texel ((A - x) * 128 / B, (C - z) * 256 / D) of the 128 x 256 map
# texture "St<nn>_Map" in file "<stage>T<lang>" (LoadArchiveBinaryInGame: sprintf "%dT%c").
# Fitted against the original maps 2026-12-03 (St01, St03 match to a few texels).
# For variants ("nX"):
#   MAP_SITE_TE     bl sprintf of "%dT%c" -> wrapper: "1TE" becomes "1XTE" while VAR_VARIANT is set
#   MAP_SITE_TABLE  "add r27, r27, r0" (r27 = table + 0x1C * (stage - 1)) -> our table instead.
#                   CR0 is still live there (cmpwi before) -> compare in CR7; r3 is free.
MAP_SITE_TE = 0x8083E33C
MAP_SITE_TABLE = 0x808195CC
MAP_SITE_MISSION = 0x8083E2A4      # bl sprintf of "M%d" (mission stage archive, no variant wrapper)
MAP_ENTRY = 0x1C


def _minimap_code():
    a = Asm(MAP_CODE)
    a.label("te")
    a(stwu(1, -0x20, 1), mflr(0), stw(0, 0x24, 1), stw(3, 0x08, 1))
    a.br(bl, SPRINTF)                                   # r3 = length of "<n>T<lang>"
    a(lis(4, ha(VAR_VARIANT)), lwz(4, lo(VAR_VARIANT), 4), cmpwi(4, 0)).br(beq, "te_done")
    a(addi(6, 4, ord("X") - 1))                         # r6 = suffix letter of the variant
    a(lwz(4, 0x08, 1), add(4, 4, 3), lbz(5, -1, 4))      # r4 = end, r5 = language letter
    a(li(0, 0), stb(0, 1, 4), stb(5, 0, 4), li(0, ord("T")), stb(0, -1, 4), stb(6, -2, 4))
    a(addi(3, 3, 1))
    a.label("te_done")
    a(lwz(0, 0x24, 1), mtlr(0), addi(1, 1, 0x20), blr())
    a.label("mission")                                  # "M%d" (mission stage): no variant -> clear the flag
    a(lis(12, ha(VAR_VARIANT)), li(0, 0), stw(0, lo(VAR_VARIANT), 12))
    a.br(b_, SPRINTF)
    a.label("table")
    a(0x7F7B0214)                                       # add r27, r27, r0 (original)
    a(lis(3, ha(VAR_VARIANT)), lwz(3, lo(VAR_VARIANT), 3), 0x2F830000)   # cmpwi cr7, r3, 0
    a(0x4D9E0020)                                       # beqlr cr7
    a(subf(27, 31, 27), addi(27, 27, -0x104))          # r27 = 0x1C * (stage - 1)
    a(addi(3, 3, -1), mulli(3, 3, 8 * MAP_ENTRY), add(27, 27, 3))        # + 8 entries per variant
    a(lis(3, ha(MAP_TABLE)), addi(3, 3, lo(MAP_TABLE)), add(27, 27, 3), blr())
    words = a.words()
    if MAP_CODE + 4 * len(words) > MAP_TABLE:
        raise ValueError("minimap code too large")
    return words, {k: a.labels[k] for k in ("te", "table", "mission")}


def _minimap_table(minimaps):
    """{slot index: (A, B, C, D)} -> words of 24 entries (slot index = stage + 8 * (variant - 1))"""
    out = []
    for st in range(1, SLOT_INDEX_MAX + 1):
        v = minimaps.get(st, (0.0, 1000.0, 0.0, 2000.0))
        # +0x10/+0x14 = map texture size in texels (int, original table 128/256), +0x18 = rotation (0)
        out += [struct.unpack(">I", struct.pack(">f", float(x)))[0] for x in v] + [128, 256, 0]
    return out


# ------------------------------------------------------------------ applying
def dol_offset(dol, addr):
    if FUTURE_LAYOUT and MOD_SECTION <= addr < MOD_SECTION + MOD_SECTION_SIZE:
        addr = MOD_STAGE + addr - MOD_SECTION         # Future: section is staged low, copied up at boot
    for k in range(18):
        off = struct.unpack_from(">I", dol, k * 4)[0]
        start = struct.unpack_from(">I", dol, 0x48 + k * 4)[0]
        size = struct.unpack_from(">I", dol, 0x90 + k * 4)[0]
        if size and start <= addr < start + size:
            return off + addr - start
    raise ValueError(f"address {addr:08X} not in DOL")


def add_mod_section(dol: bytearray):
    """Append an empty text section at MOD_SECTION (first free text slot)."""
    for k in range(7):
        if struct.unpack_from(">I", dol, 0x90 + k * 4)[0] == 0:
            break
    else:
        raise ValueError("no free text section slot")
    for j in range(18):  # must not overlap anything already loaded
        a = struct.unpack_from(">I", dol, 0x48 + j * 4)[0]
        s = struct.unpack_from(">I", dol, 0x90 + j * 4)[0]
        if s and a < MOD_SECTION + MOD_SECTION_SIZE and MOD_SECTION < a + s:
            raise ValueError("mod section overlaps DOL section %d" % j)
    if FUTURE_LAYOUT:
        if MOD_SECTION & 0x1F or MOD_SECTION + MOD_SECTION_SIZE > 0x817F7820 or MOD_STAGE < 0x8022EFC0:
            raise ValueError("Future mod section must lie below bi2/FST at the top of MEM1")
    elif MOD_SECTION < 0x8022EFC0 or ARENA_LO & 0x1F or lo(ARENA_LO) & 0x8000:
        raise ValueError("mod section must lie behind the debug stack")
    while len(dol) % 0x20:
        dol.append(0)
    off = len(dol)
    if FUTURE_LAYOUT:
        dol += bytes(MOD_SECTION_SIZE) + b"".join(struct.pack(">I", w) for w in future_copy_stub())
        while len(dol) % 0x20:
            dol.append(0)
        struct.pack_into(">I", dol, k * 4, off)
        struct.pack_into(">I", dol, 0x48 + k * 4, MOD_STAGE)
        struct.pack_into(">I", dol, 0x90 + k * 4, len(dol) - off)
        return dol
    dol += bytes(MOD_SECTION_SIZE)
    struct.pack_into(">I", dol, k * 4, off)
    struct.pack_into(">I", dol, 0x48 + k * 4, MOD_SECTION)
    struct.pack_into(">I", dol, 0x90 + k * 4, MOD_SECTION_SIZE)
    return dol


def future_fst_check(fst_size):
    """Future: the apploader puts the FST at the top of MEM1 and bi2 (0x2000) right below it; both must stay above
    the mod section (it is copied up in OSInit, after the apploader). Returns the free bytes, raises if too tight."""
    bi2 = 0x81800000 - ((fst_size + 0x1F) & ~0x1F) - 0x2000
    frei = bi2 - (MOD_SECTION + MOD_SECTION_SIZE)
    if frei < 0:
        raise ValueError("Future: FST (0x%X Bytes) reicht in den Mod-Code (bi2 0x%08X < 0x%08X) - MOD_SECTION tiefer legen"
                         % (fst_size, bi2, MOD_SECTION + MOD_SECTION_SIZE))
    return frei


def future_copy_stub():
    """Runs at MOD_STUB from OSInit: copies MOD_STAGE.. up to MOD_SECTION (with cache flush), r3 = MOD_SECTION."""
    DCBST_R3, ICBI_R3, SYNC, ISYNC = 0x7C00186C, 0x7C001FAC, 0x7C0004AC, 0x4C00012C
    w = [lis(3, ha(MOD_SECTION)), addi(3, 3, lo(MOD_SECTION)),
         lis(4, ha(MOD_STAGE)), addi(4, 4, lo(MOD_STAGE)),
         li(5, MOD_SECTION_SIZE // 4), mtctr(5)]
    loop = MOD_STUB + 4 * len(w)
    w += [lwz(0, 0, 4), stw(0, 0, 3), DCBST_R3, SYNC, ICBI_R3, addi(3, 3, 4), addi(4, 4, 4)]
    w += [bdnz(MOD_STUB + 4 * len(w), loop), SYNC, ISYNC,
          lis(3, ha(MOD_SECTION)), addi(3, 3, lo(MOD_SECTION)), blr()]
    return w


def apply_dol_patches(dol, patches):
    """Adds the mod section and applies all patches. Returns the new DOL."""
    dol = add_mod_section(bytearray(dol))
    for name, plist in patches.items():
        for addr, words, expect in plist:
            o = dol_offset(dol, addr)
            if expect is not None:
                cur = list(struct.unpack_from(">%dI" % len(expect), dol, o))
                if cur != expect:
                    raise ValueError(f"{name}: unexpected code at {addr:08X}")
            if MOD_SECTION <= addr and addr + 4 * len(words) > MOD_SECTION + MOD_SECTION_SIZE:
                raise ValueError(f"{name}: does not fit into the mod section")
            struct.pack_into(">%dI" % len(words), dol, o, *words)
    return dol


def rel_reloc_offsets(rel, base=0x80800000):
    """{patched address: file offset of its relocation entry} for module-0 (DOL) REL24 relocs."""
    nsec, secinfo = struct.unpack_from(">II", rel, 0x0C)
    impoff, impsize = struct.unpack_from(">II", rel, 0x28)
    secoff = [struct.unpack_from(">I", rel, secinfo + i * 8)[0] & ~1 for i in range(nsec)]
    out = {}
    for k in range(impsize // 8):
        mod, off = struct.unpack_from(">II", rel, impoff + k * 8)
        p, pos, cur = off, 0, None
        while True:
            delta, typ, sec, addend = struct.unpack_from(">HBBI", rel, p)
            pos += delta
            if typ == 203:
                break
            if typ == 202:
                cur, pos = sec, 0
            elif typ != 201 and mod == 0 and cur is not None:
                out[base + secoff[cur] + pos] = (p, typ, addend)
            p += 8
    return out


def apply_rel_patches(rel, patches, base=0x80800000):
    """Patch entries: (site, old target, new target) redirects an existing module-0
    REL24 relocation; (site, current bl target, new target, 'add') adds a new
    module-0 REL24 relocation to a plain intra-module `bl`."""
    import relfile
    rel = bytearray(rel)
    tables = relfile.parse(bytes(rel))
    sbase = lambda s: relfile.section_base(rel, s, base)
    for name, plist in patches.items():
        for p in plist:
            site, old, new = p[:3]
            if len(p) > 3 and p[3] == "replace":            # any instruction -> bl into the DOL
                sec = next(s for s in range(1, 4) if sbase(s) <= site < sbase(s) + 0x200000)
                off = site - sbase(sec)
                foff = (struct.unpack_from(">I", rel, struct.unpack_from(">I", rel, 0x10)[0] + 8 * sec)[0] & ~1) + off
                if struct.unpack_from(">I", rel, foff)[0] != old:
                    raise ValueError(f"{name}: unexpected instruction at {site:08X}")
                if any(sbase(s) + o == site for m in tables for (s, o, *_r) in tables[m]):
                    raise ValueError(f"{name}: {site:08X} already has a relocation")
                struct.pack_into(">I", rel, foff, 0x48000001)
                tables[0].append((sec, off, 10, 0, new))
                continue
            if len(p) > 3 and p[3] == "word":               # plain instruction swap, no relocation
                sec = next(s for s in range(1, 4) if sbase(s) <= site < sbase(s) + 0x200000)
                off = site - sbase(sec)
                foff = (struct.unpack_from(">I", rel, struct.unpack_from(">I", rel, 0x10)[0] + 8 * sec)[0] & ~1) + off
                if struct.unpack_from(">I", rel, foff)[0] != old:
                    raise ValueError(f"{name}: unexpected instruction at {site:08X}")
                if any(sbase(s) + o == site for m in tables for (s, o, *_r) in tables[m]):
                    raise ValueError(f"{name}: {site:08X} has a relocation")
                struct.pack_into(">I", rel, foff, new)
                continue
            if len(p) > 3 and p[3] == "add":
                sec = next(s for s in range(1, 4) if sbase(s) <= site < sbase(s) + 0x200000)
                off = site - sbase(sec)
                foff = (struct.unpack_from(">I", rel, struct.unpack_from(">I", rel, 0x10)[0] + 8 * sec)[0] & ~1) + off
                ins = struct.unpack_from(">I", rel, foff)[0]
                li = ins & 0x03FFFFFC
                li = li - 0x04000000 if li & 0x02000000 else li
                if ins >> 26 != 18 or ins & 3 != 1 or site + li != old:
                    raise ValueError(f"{name}: expected bl {old:08X} at {site:08X}")
                if any(sbase(s) + o == site for m in tables for (s, o, *_r) in tables[m]):
                    raise ValueError(f"{name}: {site:08X} already has a relocation")
                tables[0].append((sec, off, 10, 0, new))
                continue
            hit = [i for i, (s, o, typ, ts, add) in enumerate(tables[0]) if sbase(s) + o == site]
            if not hit:
                raise ValueError(f"{name}: no relocation at {site:08X}")
            s, o, typ, ts, add = tables[0][hit[0]]
            if typ != 10 or add != old:
                raise ValueError(f"{name}: unexpected relocation at {site:08X}")
            tables[0][hit[0]] = (s, o, typ, ts, new)
    return relfile.rebuild(bytes(rel), tables)
