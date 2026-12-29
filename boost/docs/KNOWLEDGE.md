# Sonic Riders (GameCube) – Technical Knowledge

This document collects what we have found out about the inner workings of *Sonic Riders* on the GameCube while building BOOST ("Builder Of Original Stages & Tracks"). It is written for modders who know hex and basic PowerPC.

**Conventions**

- Unless stated otherwise, addresses are for the **US release (GXEE8P)**. REL addresses are **static**, i.e. as if `_Main.rel` were loaded at `0x80800000` (see section 13). PAL addresses are only given where our notes have them and are marked *PAL*.
- All multi-byte values are big-endian unless noted.
- "Units" means Riders world units (the unit of the course line, layout and collision).
- Everything is as found. Anything not confirmed in the game or only inferred is marked **unverified**.

---

## Contents

1. Overview
2. Disc and files
3. Archive format and compression
4. Stage archives: the groups
5. Models (GNO) and textures
6. Collision and surface types
7. Course line, laps, sections, start/goal
8. Objects and measured gameplay facts
9. Grind rails and path rides
10. Menus: course menu, third row, Grand Prix, main menu
11. Music system
12. Minimap and stage name images
13. Code patching technique
14. Dolphin HD textures
15. Compatibility with SR Future
16. Recipes: sharing tracks without game data
17. Open questions / not yet verified
18. Credits and external resources

---

## 1. Overview

| Item | Value |
|---|---|
| Base version | US, game ID `GXEE8P`. All known community mods (DX, TE, Future) and the decomps are US-based. |
| Main executable | `main.dol` (OS, GX, ADX/Sofdec middleware, task system) |
| Game code | `_Main.rel`, a relocatable module; static base `0x80800000`, loaded somewhere else at runtime |
| PAL | `GXEP8P`. The PAL `_Main.plf` still contains the full original symbol names. Many REL addresses are identical in PAL and US (e.g. the minimap code), but not all (the main menu code differs). |
| Frame rate | US runs at 60 fps; PAL scales speeds by 50/60 (seen in the ramp tables). |

**US DOL memory map** (from our patching notes):

| Range | Content |
|---|---|
| `0x80125E00`–`0x8021CFA4` | bss |
| `0x8021CFA4`–`0x8022CFA8` | main stack (its unused part is cleared at runtime) |
| `0x8022CFA8`–`0x8022EFA8` | debug stack |
| `0x8022EFC0` (or `0x8022CFC0`) | original arena start (`__ArenaLo` / `_stack_addr`) |

**Game ID of a modified disc:** use your own ID. Booting a modified disc under the original ID made Dolphin cheats meant for the original crash the boot. Keeping the maker code `8P` keeps the save file name scheme of the original (otherwise the saves change). Dolphin shows the maker from the banner, not from the ID.

**Name of the built version (since 2026-12-09):** The version BOOST builds is called **Sonic Riders Overclocked** (formerly "Sonic Riders Extended"); the one based on SR Future is called **Overclocked on Riders Future**. Riders Future is a separate project by another team; BOOST only puts the Overclocked tracks on top of it. The game IDs `SRXE8P` / `SRXF8P` stay unchanged, because save files, Dolphin settings and HD textures depend on the ID, not the name. On its first start BOOST renames the old default ISOs (`Sonic Riders Extended.iso`, `Riders Future Extended.iso`) and the Dolphin HD folder `0_Sonic Riders Extended` once. ISO names you chose yourself are kept. The build script is now `tools/build_overclocked.py`. `tools/banner_schriftzug.py` draws the banner lettering in the style of the Riders logo.

**Language (US vs. PAL):** PAL sets the game language from the console's SRAM at boot (*PAL* `main.dol` `0x8000635C`); the US release dropped that block and always starts in English. In the US DOL the SRAM cache (`OSSram`) is at `0x801B31A0`, language byte at `+0x12`; the game language variable is `r13-0x7FE0` (`0x8021B8E0`), an index into `"JEFGSI"`. SRAM language 0 EN, 1 DE, 2 FR, 3 ES, 4 IT, 5 NL maps to game language 1, 3, 2, 4, 5, 1. A hook at US `0x80006370` (original `addi r0,r31,0x18`) restores the PAL behaviour. A loaded save's language overrides it.

---

## 2. Disc and files

### Stage files

Stage *n* (1–19) has several archives in the disc root:

| File | Content |
|---|---|
| `n` | full stage archive for 1 player |
| `nM` | full stage archive for 2 players |
| `nV` | full stage archive for 3–4 players (reduced) |
| `nTE` / `nTJ` | ~8 KB: minimap + stage name image (western / Japanese), group `0x3ED` (section 12) |

- Layout (`0x131`), grind rails (`0xCA`) and course line (`0xD2`) are **byte-identical** in `n`, `nM` and `nV` (checked for Metal City and SEGA Carnival): one change has to go into all three.
- Some multiplayer archives have no own map (e.g. Metal City `1M`/`1V`).
- The archive name is built in `LoadArchiveBinaryInGame` with `sprintf(buf, "%d", stageNo)` (US/PAL `0x8083E280`), then `M` / `V` is appended for 2 / 3–4 players. Minimap files use `"%dT%c"` (`bl` at `0x8083E33C`), mission stages `"M%d"` (`bl` at `0x8083E2A4`).
- Mission data lies in separate files (e.g. `0501.DAT`); not analysed further.

**Stage numbers:** 1–8 = hero stages, 9–16 = Babylon stages (region *r* 0–7 → stages *r*+1 and *r*+9), 17–19 = battle stages. Region order in the course menu: city, canyon, factory, cave, desert, Babylon Garden, digital, SEGA.

| # | Stage | # | Stage |
|---|---|---|---|
| 1 | Metal City | 9 | Night Chase |
| 2 | Splash Canyon | 10 | Red Canyon |
| 3 | Egg Factory | 11 | Ice Factory |
| 4 | Green Cave | 12 | White Cave |
| 5 | Sand Ruins | 13 | Dark Desert |
| 6 | Babylon Garden | 14 | Sky Road |
| 7 | Digital Dimension | 15 | Babylon Guardian |
| 8 | SEGA Carnival | 16 | SEGA Illusion |

Our variant scheme for additional tracks: append `X` to the stage number (`1X`, `1XM`, `1XV`, `1XTE`). The game itself has no such files; see sections 10 and 13.

### Menus, sound, video

- `TSGM<lang>` (`E`, `F`, `G`, `I`, `J`, `S`): course/Grand Prix menu scenes (section 10). SR Future only ships `TSGME`.
- Music: ADX files (~294 MB on the US disc). `V_CHAO_E.AFS` ~76 MB.
- Videos: Sofdec `*.SFD`, 515 MB in total (OPENING 104, TUTO_G_E 89, ENDING 73, TITLE_G 72, STORY 68, MENU01–06 ~18 MB each). TITLE_G is the anime intro, MENU01–06 are the gameplay demos on the title screen.

### SFD format (checked on all SFDs of the US disc)

MPEG-1 program stream in 2048-byte sectors, **video only** (sound comes from separate ADX files).

- Sectors 0–2: pack + system header + padding with the `SofdecStream` header, private stream 2 (`0xBF`) with the same header and `CRITAGS`. Copy unchanged.
- Every following sector: pack header (12 bytes, SCR) + one video PES (`0xE0`, length `0x7EE`): 9 × `0xFF` stuffing, STD buffer `0x602E`, `0x0F` (no PTS), 2018 bytes payload. The first video PES carries PTS = DTS = 0 instead of the stuffing; PES packets where a picture starts carry PTS/DTS.
- End: `0xB9` end code in its own sector, `0xFF` up to the sector end.
- Original encoding: 640×480, GOP 15, IBBP, VBV buffer 1,966,080 bits. Frame rate differs per video: **TITLE_G is 24 fps**, the others 29.97 fps – take it from the sequence header when re-encoding.
- Re-packing round-trips byte-identically except for SCR/PTS rounding. Replacing videos with 1-second black stubs works in our builds; **shrunk videos not yet tested in game**.

### Disc size

The standard disc holds 1,459,978,240 bytes; the original uses about 1,400 MB, so only ~60 MB are free. Oversized images (files placed past the regular disc end) work in Dolphin and on real hardware via a loader (Swiss), but are not a standard disc.

ISO rebuilding (our `gcm.py`): write a file in place if it fits before the next file, otherwise into the largest free gap, else past the end; free space must be computed from one occupancy map of all files (a separate gap list once let new files overlap). FSTs with directories (SR Future has `temp/…`) can be extended by appending entries behind the last one: every directory ends at or before the old count, so new entries belong to the root.

---

## 3. Archive format and compression

Based on Sewer56.SonicRiders (which ports romhack's `sonic_riders_lzss`); our implementation is `riders.py`.

### Compression

- Header: `u32 0x80000001`, `u32` decompressed size, zero-padded to `0x20`.
- Bitstream from `0x20`, MSB first. Flag bit `1` → `u8` back offset, `u8` length (copy from output, may overlap); flag bit `0` → one literal byte (bits are not byte-aligned).
- Window and maximum length are 255 bytes each. A greedy LZ77 encoder is accepted by the game.

### Archive

```
u32  group count G
u8   file count per group [G], padded to 4
u16  index of the group's first file in the offset table [G]
u16  group id [G]
u32  file offsets [total files]   (0 = empty file)
...  file data, aligned to 0x20
```

A file ends at the next non-zero offset (or the end). Group ids are the keys used everywhere below (`0x131`, `0xA7`, …). The "first index" fields must be recomputed when groups are added or removed.

### Texture archives (GVR lists)

```
u16 count n, u8 0, u8 hasFlags
u32 offset[n]
u8  flags[n]          (only if hasFlags)
char names[n]         (zero-terminated)
...  textures, each "GCIX" + u32le 8 + 8 bytes + "GVRT" + u32le length
     + u16 0, u8 flags (1 = has mips), u8 format, u16 width, u16 height, texel data
```

In map texture archives the `GVRT` block can lie more than `0x400` bytes after the entry offset – search for it.

---

## 4. Stage archives: the groups

| Group | Content |
|---|---|
| `0x64`–`0x69` | map as **one big model** (map format b, see 5.2) with texture archive |
| `0x71` | collision; file 0 = course collision, further files = gimmick collision (section 6) |
| `0x72` | camera collision |
| `0x78`, `0x79` | map portals (two sets; `0x78` → `gpsMapPortal`) |
| `0x82` | sky: file 0 = dome model, file 1 = 512×256 CMPR panorama |
| `0xA5`–`0xA7` | map as **chunks** (map format a): slots of three files (model `NGOB`, motion `NGMO`, material motion `NGMA`), last file of `0xA7` = texture archive |
| `0xC8` | special player paths (`gpsPath[0]`: tubes, multi-lane drops) |
| `0xC9` | object paths (`gpsPath[1]`: centipede ride, our path rides) |
| `0xCA` | grind rails (`gpsPath[2]`) |
| `0xCB`, `0xCC` | further path groups, purpose **unknown** |
| `0xD2` | course line |
| `0xDC` | AI line (same format) |
| `0x12D` | object portal boxes (visibility letters for layout objects) |
| `0x131` | object layout (48-byte entries) |
| *object id* | object models: the group with the same id as the object type (e.g. `0x824`), model + texture archive pairs |
| `0x3ED` | only in `nTE`/`nTJ`: minimap and name textures |

Rules found the hard way:

- **Every model slot of `0xA7` must contain a model**: `GetSet_Map` reads it unconditionally. Unused slots get a tiny dummy model.
- **Path groups must not be empty**: code (e.g. the AI) reads path 0 without checking the count; an empty group yields null pointers. Use one dummy path far below the level.
- **Map portals cannot be removed**: Metal City calls `GetPortal` without a null check (crash / garbage letters).
- Digital Dimension (stage 7) has **three `0xCA` groups**: one rail set per lane of the three-lane section (`gpsPath_Skill[0..2]`). The stage code advances the lane every lap, see "Lap switching (Digital Dimension)" (code read 2026-12-12, not verified live).

### Lap switching (Digital Dimension) – code read 2026-12-12, not verified live

- **Loading:** group `0x6C` (two extra maps) → `GetSet_Map` into `gsStObj` (+0x50, +0x5C, +0x68, +0x74, +0x80; one slot per 0x6C group). `0xCA` groups → `gpsPath_Skill[gs8Path_SkillNum++]`; the first one also goes to `gpsPath[2]`. In missions, `InitMissionPlayer` picks the set by mission byte +0x17.
- **Trigger:** collision type **12** (u16 type @+0x14, sub @+0x16; player surface routine jump table, entry 12). Sub 0 means "player i is in the zone" (`gsStObj+0x98[i]=1`). Sub ≠ 0 means "left the zone": the slot is cleared, and if that player is the leader (`player+0x102C` equals the smallest value among riders who have not finished; probably the race position), `gsStObj+0x94 = 1` is set. Disabled in modes 200, 300 and 400.
- **Switch** (region 6 stage task = Digital Dimension / Babylon Guardian, state 3): when +0x94 is set and nobody is in the zone any more:
  - The lane `gsStObj+0x90` cycles 1 → 2 → 3 → 1.
  - `gpsPath[2] = gpsPath_Skill[lane-1]`.
  - In the first 0x6C map, node stats +0x180, +0x200 and +0x280 (nodes 3, 4, 5) get bit 0x10 (hidden), except the node of the active lane.
  - The race starts in lane 1 (verified: `li r7,1` at 0x0010D31C). In Digital Dimension the zone is at 2032–2654 of the 7213-unit course, before the lane section (4740–6493), so lap 1 actually uses lane 2, lap 2 lane 3 and lap 3 lane 1.
- **Per-lane collision:** types 39–41: if `lane-1 == type-39` the surface is skipped, otherwise it acts as a wall. 42–44 and 50–52 probably follow the same pattern. Types 65–68 compare against `gsStObj+0x54` (Babylon Guardian).
- **Use for custom tracks** (assumed, untested): works on any slot of menu region 7 (Digital). Needs a 0x6C map with nodes 3/4/5 as the variants, three `0xCA` groups, a type-12 zone (sub 0, then sub 1) and walls of types 39/40/41. The course line and AI line do not switch.

### Result 2026-12-12 afternoon: DrawMap07 and the Data Highway fix (US REL read, `work/mementos/drawmap07_us.txt`)
- **[verified]** The lane-switch code is **part of region 7's map draw routine**, not a separate stage task.
  - The cotsArrayMapTask table (section 2 + 0x2D08) points region 7 at US 0x8090D1FC = PAL `DrawMap07_15_Task` (PAL 0x10D188, size 0x8F4; US = PAL + 0x74 in this area).
  - The pattern `addi r0,r3,1 / cmpwi r0,3 / stw r0,0x90(r5)` sits at US 0x8090D828, inside this function.
  - The TE label lbl_0010D1FC is the same function (index 6 = region 7).
- **Consequence [verified]:** the `_mapfix` (patches_us `MAP_REGION_SWAP {7: 8}`) installs DrawMap08_16 for variants, so **no lane switch happens on variants**. Slot 7-5 has to keep DrawMap07_15.
- **[verified] What DrawMap07 draws:**
  - `OnlyDrawMotionMatMotMap07` (US 0x8090DCE8) and `MultiDrawMotionMatMotMap07` (US 0x8090DAF0) read, for each map index i, the gsStObj (0x80A7D3E8) fields +0x4C+4i (model; its +0x28 is where Data Highway crashed), +0x58+4i, +0x64+4i, +0x70+4i and +0x7C+4i.
  - The index i comes from the byte gsStObj+0x88(+k). The Multi version walks several maps.
  - The 0x6C groups land in exactly these fields via `GetSet_Map` (+0x50/+0x5C/+0x68/+0x74/+0x80 = i 1).
- **[assumed]** Index 0 (+0x4C) is the main map from group 0x67, also loaded via GetSet_Map.
  - Our exporter replaces the single map 0x64–0x67 with the chunked group 0xA7. That leaves +0x4C empty, and reading 0x28 crashes.
- **Consequence for Mementos (Strecken-Karte's task, agreed 2026-12-12):**
  1. Make MAP_REGION_SWAP switchable per slot: 7-5 keeps DrawMap07_15.
  2. The Mementos output brings a main map as group 0x67 (GetSet_Map format like DD 00_0067_00..03) instead of 0xA7.
  3. Add 0x6C groups with the hulls. Following DD, the first 0x6C map carries nodes 3/4/5 for the lanes.
  - Open: what GetSet_Map puts into which field from the 4 files of each group (gno, bin, gno, gno). A Dolphin read test with DD (show gsStObj+0x4C..0x88) settles this fastest.

- Night Chase has **three `0x824` groups** (one model per variant plus debris). When copying an object type to another stage, copy *all* groups with that id in their order.
- Splash Canyon has no `0xC9` group; it can be added.

### Map portals (`0x78`/`0x79`, `0x12D`) – verified live

```
u8 0x80, u8 box count, u8 first letter, u8 last letter, u32 0
per box (28 bytes): s16 min[3], s16 max[3], u8 letter, u8 0xFF (axis aligned), u16 0, s32 rot[3]
```

`GetPortal` takes the first box containing the camera/player. Map chunks carry letters (`'A'` + chunk index); only the chunks of the current letter and its neighbours (letter ±1, wrapping between first and last) are drawn. Layout objects carry a letter too (`0x131` entry byte 3) and are shown by the same rule with the boxes of `0x12D`. A single box covering the whole world with letter `'B'` and range `A`–`C` draws chunks A, B and C at all times.

Node culling (DOL `0x8006A6EC`): bounding box if node flag `0x00200000` is set, otherwise a sphere with centre at node `+0x60` and radius at `+0x6C` (radius 0 = never culled).

#### World parts in detail (game code read, checked on all 16 original stages, 2026-12-04)

- **The letter sits in the node, not the model:** every GNO node (0x80 bytes) has a visibility word at `+0x70`. Byte `+0x73` = letter (`0` = always drawn), byte `+0x72` = letter of the second box set (then only that one counts, no neighbours). `+0x74` = half extents of the clip box. One model can hold many nodes with different letters (originals: up to 84 nodes).
- **Map:** position of the **camera** against `0x79` file 0 (SEGA Carnival: `0x78`). File 1 = second set. Without a portal file everything is drawn.
- **Objects:** position of the **rider** against `0x12D`. Active: current and next letter (previous only in a special rider state); `'?'` = always active; otherwise off.
- **Collision** knows no portals (only spheres per collision mesh).
- No box hit → the last letter stays. At most 255 boxes (count = 1 byte).
- **Figures:** originals draw 13,000–25,000 triangles in their worst view (Metal City 16,000 of 48,000, 9 areas). They have 6–17 map areas and only 2,000–4,000 collision triangles.

**In BOOST** (`tools/weltenteile.py`, editor mode “▦ World parts”): the track is cut along the course line into 6–16 areas (about 450 units each). Every triangle gets the area of the nearest course point; near crossings (under 110 units to a non-neighbouring area) it becomes “always visible”. Every area is cut into 220-unit tiles, each its own node with a clip box. Camera boxes every 150 units along the course, narrower and first at crossings. Tracks without laps get an empty last letter so start and end are no neighbours. In the editor: drag borders, number of areas, brush zones (area / always visible), traffic light per area (green up to 20,000, yellow up to 25,000 triangles in view – start values, refined on the GameCube with `tools/leistungstest.py`). Savings steps when red: 1 scenery only up to 600, 2 far scenery coarser, 3 coarser splitting near the course (still being tested).

---

## 5. Models (GNO) and textures

### 5.1 GNO container

SEGA NN "Ninja" GameCube format: chunks `NGIF` (header), optional `NGTL` (texture list), `NGOB` (object), `NOF0` (offsets of all non-null pointers), `NEND`. Pointers are relative to `0x20` (i.e. including an `NGTL` that precedes `NGOB`).

- `NGIF +8` = **number of data chunks** (2 with `NGTL`+`NGOB`, 1 with only `NGOB`). Writing a wrong value made object models with `NGTL` fail to load (Dolphin "Invalid read from 0x34" in `GetSet_GnoTex2`; afterwards the start sequence was missing).
- Object header: read `>4f13i`; the header ends flush with the end of `NGOB`.
- Vertex positions are stored **in model space** – do not apply node matrices when reading.
- Fixed-point vertex formats: format 4 = s16/16, format 5 = s16/64. UVs are s16/256 (so at most ±128 repeats; long strips must be shifted by whole repeats per triangle).
- Display lists: GX draw commands `0x91` (triangles) and `0x99` (triangle strip), i.e. vertex format 1, with u16 indices per attribute (position, colour, UV).
- Appending meshes to an original model without touching the original data is possible: new vertex/DL/material data behind `NGOB`, copies of the four pointer arrays (vertex lists 8 B, primitive lists 8 B, materials 8 B, mesh sets 20 B) with new entries, recounted object header, new `NGOB` size and `NOF0`. Old indices stay valid, so `NGMO`/`NGMA` keep working.

### 5.2 Two map formats

| Format | Stages | Layout |
|---|---|---|
| a | 1–3, 8–11, 16 (+ `5M`, `13M`) | many chunks in `0xA5`–`0xA7`; texture indices are **global** indices into the texture archive (last file of `0xA7`), no `NGTL` |
| b | 4–7, 12–15, 17–19 | **one** big model with `NGTL` before `NGOB` in `0x64`–`0x67`, texture archive next to it; `NGTL` entries are 0x14 bytes, name pointer at `+4`, names = archive order with `.gvr`, `(count, pointer)` at `NGTL+8` |

A format-b stage can take a chunked map: put a group `0xA7` in place of `0x64`–`0x69`.

### 5.3 Materials

Material descriptor (`0x5C` bytes) + texmap block (`0x14` bytes):

- Descriptor word 0: flags. `0x2` = **no backface culling** (works). `0x0002xxxx` seen on glowing signs/effects.
- 7 colour floats follow.
- `+0x34/+0x38/+0x3C`: GX blend (mode, source, destination): opaque/normal `1/4/5` (SRCALPHA/INVSRCALPHA), additive `1/4/1` (Metal City rail glow markers, lights), effect `1/1/1`.
- Texmap first word (`material + 0x5C`): bit `0x40000000` is **cleared** on materials with texture animation (Splash Canyon waterfall `0x000C0101`; all static textures `0x400C0101`). If it is set, `NGMA` texture scrolling has no effect.

### 5.4 Material animation (`NGMA`, map slot 3)

Decoded from Splash Canyon's waterfalls:

```
NGIF header as in GNO (last byte 00 00 00 01)
NGMA chunk: +8 offset of the motion header (relative to the chunk start, NOT in NOF0)
header (0x20): u32 0x10040010, f32 start 0, f32 end (300), u32 sub count, ptr subs, f32 30 (fps), 0, 0
sub (0x28):    u32 type (0x01000001 = texture offset, 0x0000E001 = material colour),
               u32 0x00020002 (colour: 0x00020004), u16 material, u16 component (0 = U, 1 = V),
               f32 0, f32 end, f32 0, f32 end, u32 key count (2; colour 1),
               u32 key size (8; colour 0x10), ptr keys
key:           f32 frame, f32 value   (colour: f32 frame + 3 f32)
```

Splash Canyon scrolls V from 0 to −10 in 300 frames, looping.

### 5.5 Sky (`0x82`)

File 0 = dome model (root node + geometry node), radius about 2765, sitting at the origin; file 1 = one 512×256 CMPR panorama. The game ignores node scale for the sky. Scaling the dome vertices by 1.7 made it vanish (beyond the far plane) – only move it. Stages without a sky (Egg Factory is indoors) can receive another stage's `0x82` group.

### 5.6 Textures

GX formats as usual (I4, I8, IA4, IA8, RGB565, RGB5A3, RGBA8, C4, C8, C14X2, CMPR). Stage maps mostly use CMPR with mipmaps; minimap/name images use C4 with RGB5A3 palettes; course menu images C8 + palette.

**CMPR (format `0x0E`):** 8×8 tiles in row order, each tile = 2×2 DXT1 sub-blocks of 4×4 pixels. Sub-block = `u16` colour0, `u16` colour1 (RGB565, big-endian), 4 bytes indices (2 bits per pixel, MSB first, row by row). colour0 > colour1: 4 colours; colour0 ≤ colour1: 3 colours + transparent (index 3).

**Supply the full mip chain down to 1×1** like the game's own textures: the GPU picks small levels for surfaces seen at a flat angle (floors) and reads garbage behind the data if they are missing.

### 5.7 Limits

- **Texture slots per stage:** a map may use at most as many textures as the original stage's `0xA7` texture archive holds (Metal City: 70, SEGA Carnival: 217). Textures beyond that are silently not drawn – whole meshes vanish.
- **Large triangles vanish** (verified live): triangles whose corners lie far outside the view (e.g. 343-unit ground strips) are dropped → striped/missing floors. Subdivide (we split while an edge is longer than max(40, 0.5 × distance to the course)).
- The largest original stage archive is 5.56 MB decompressed; our ~6.0 MB archives loaded fine.

---

## 6. Collision and surface types

Groups `0x71` (course; file 0 main, further files gimmick collision) and `0x72` (camera). No spatial grid – only bounding spheres per mesh.

```
u16 0x0101, u16 1, u16 mesh count, u16 0
mesh record (0x30):
  +0x00 bounding sphere centre xyz (f32), +0x0C radius SQUARED (f32)
  +0x10 offset of strip table
  +0x14 u32 surface attribute = (type << 16) | sub
  +0x18 u32 0
  +0x1C offset of vertices (f32 xyz, non-indexed, strips stored one after another)
  +0x20 offset of normals (one f32 xyz per triangle)
  +0x24 u8 strip count, +0x25 u8 kind, rest 0
strip table entry: u16 type (1 = triangle strip, 0 = triangle list), u16 triangle count
```

Originals never have more than 32 triangles in one list and up to 522 triangles per mesh.

| Type | Meaning |
|---|---|
| 0 | road |
| 1 | wall |
| 2 | death plane |
| 3 | off-road |
| 4 | boost |
| 5 | ramp FF (jump forward, flat: ny ≈ 0.96–0.97) |
| 6 | ramp BF (jump up, steep: ny 0.53–0.86) |
| 8 | half-pipe |
| 9 | fly ramp / optional jump surface (see 8.5) |
| `0x23` | ice |

- **All effective ramp surfaces in the originals have `kind` (`+0x25`) = 2.** Our ramps with kind 0 could only be driven over, no trick possible – kind 2 as the cause is **likely but not confirmed**.
- Additional vertical type-6 pairs (ny 0, sub 0/1, kind 0, e.g. 33×51 area) exist; meaning **unknown** (trigger?).
- Measured ramp sizes: Metal City first ramp (type 5) 10 wide × 19 long × 5.2 high; Splash Canyon 20×18×3; type 6 ramps 10–33 wide, 6–8 long; Splash Canyon fly ramp (type 9) 30×30, 9 high, ny 0.95; Green Cave fly ramp 13.5×13.5.
- Riders ramps store **no landing point**. The jump is deterministic physics from the kicker tables `cosKickerParam_*` in `_Main.rel` (identical in PAL and US): three ramp kinds (FF, BF, BF_00), 5 levels each, 8 values per level: `fwd1, fwdAcc1, fwd2, fwdAcc2, rise, gravity1, gravity2, frames(int)`. Phase 1: forward speed `fwd1` (+`fwdAcc1` per frame), vertical speed `rise` minus `gravity1` per frame; once vertical speed reaches 0, phase 2 uses `fwd2/fwdAcc2/gravity2`. Units per frame at 60 fps. The level depends on the charge/trick input at the ramp edge. New ramp behaviours would need new table entries (not done).

---

## 7. Course line, laps, sections, start/goal

### 7.1 Course line `0xD2` / AI line `0xDC`

```
header (0x30):
  +0x00 "GC" 00 00, +0x04 u32 0xBF
  +0x08 offset points, +0x0C offset segments, +0x10 offset end-point table
  +0x14 f32 = param (+0x1C) of the last main-line segment (the one ending at the start line)
  +0x18 f32 total length of the main line
  +0x1C u16 0, u16 point count, u16 0, u16 segment count
  +0x24 u16 line count (main + branches), rest 0
points: f32 xyz
segment (0x30):
  u16 p0, u16 p1, u32 flags, f32 half width, f32 0, 4 × f32 0,
  +0x1C f32 10 × index on its line (branches: interpolated)
  +0x20 f32 length
  +0x24 f32 distance from the start line
  +0x28 u32 (line << 16) | index on line
  +0x2C u8 100, u8 100, u8 0x3F, u8 0
end-point table: u32 segment ending at point 0, then (u16 point, u16 segment) for every
  segment ending at a point > 0, sorted by point, then (0, 0)
```

- **Header `+0x14` must equal the param of the last main segment (10 × (n−1)), otherwise the start line is never detected.** `ChackStartGoal` compares against it.
- A point-to-point course is possible with a closed line whose return part leads from the goal far below the level back under the start grid, so no rider is ever matched to it.
- Riders line up about 43 units behind the start gate; floor, walls and the course line must reach behind the first point.

### 7.2 Start, rider slots

- Layout type `0x7D0` = start gate; it defines the start grid.
- Layout type `0` entries (8 of them) are rider slots: each calls `InitPlayer`. Without them riders stay uninitialised (null pointer at player `+0xA40`, Dolphin "Invalid read 0x2" in `InitPlayerPosition`, no running start).

### 7.3 Section tracks (several "laps" per physical lap)

`ChackStartGoal(cpath r3, player r4, old segment r5)` runs after every course segment search (new segment = player `+0x5E6`). Its two call sites (COM `0x8089F6BC`, user `0x808A67D0`, both in `_Main.rel` section 1; function at `0x8089F92C`) can be redirected to a stub that calls `LandColliReaction_Goal` (`0x808A06DC`) when a boundary distance (segment `+0x24`) was crossed forwards, then tail-calls the original. Lap times, announcer, final lap and finish then work as usual. Confirmed working in game.

- Only count in race modes: `geGame_Mode` ∈ {100, 600, 700, 800}. `geGame_Mode` is in the module's bss; its address is decoded at runtime from the relocated `lis/lwz` pair at `0x8089F9D8`.
- Ignore steps larger than ~300 units (respawn, warps).

---

## 8. Objects and measured gameplay facts

### 8.1 Layout `0x131`

```
u16 0x8000, u16 n, u32 46n+8
n × 48-byte entry:
  +0x00 u16 type
  +0x02 u8  (2 or 4)
  +0x03 u8  portal letter (e.g. 'A')
  +0x04 u16 0, +0x06 u16 flags
  +0x08 u32 variant
  +0x0C f32 pos xyz
  +0x18 f32 rotation xyz in degrees (pitch, yaw, roll; editor convention: negative pitch = front up)
  +0x24 f32 par[3]
n × u16 tail value (one per entry)
padding to 0x20
```

The object's model is the stage archive group with the **same id as the type**, self-contained (model + texture archive pairs). If a stage lacks a model (Metal City has no `0x824`), copy the groups from another stage (e.g. Night Chase, stage 9). When creating new entries, copy an original entry of that type and change position/rotation/params.

### 8.2 Object types

From the `InitObj` switch (*PAL* REL), Sewer56's `ObjectId` enum, and our own observation:

| Type | Object | Notes |
|---|---|---|
| `0x0000` | rider start slot | 8 per stage, see 7.2 |
| `0x07D0` | start gate | sets the start grid |
| `0x07DA` | item box | content = variant `+0x08` (8.3) |
| `0x0802` | type gate / type sign | variant 0 Speed, 1 Fly, 2 Power (not yet confirmed live) |
| `0x080C` | signal | |
| `0x0820`, `0x0822`, `0x0824` | breakable "put break" objects (Power) | variants with different models, see 8.6 |
| `0x0834` | ring | |
| `0x083E` | dash panel | par0 = speed (~200) |
| `0x0848` | dash ring (fly hoop) | rotation pitch/yaw, par0 speed 160–240, par1 ~0.2–1 |
| `0x0853` | moving floor | |
| `0x085C` | run wall | |
| `0x0870` | put-break debris | |
| `0x139C` | ropeway base | |
| `0x1CE8` | crane | |
| `0x1F40` | cobweb (Green/White Cave) | `GimmickCobweb_Task`; params look like angles + 0.4/0.5/30 |
| `0x1F4A` | centipede nest (Green/White Cave) | trigger zone; models `0x1F4A`–`0x1F4D` |
| `0x2EFE` | traffic cone | identified from the rendered model only |
| `0x2F30` | Crazy Taxi car | identified from the rendered model only |
| `0x3110`–`0x3115` | Morolians | identified from the rendered models only |

### 8.3 Item box contents (variant at `+0x08`)

From Sewer56.SonicRiders (`ItemBoxAttribute`):

| Value | Content | Value | Content |
|---|---|---|---|
| 0 | 10 rings | 7 | magnet |
| 1 | 20 rings | 8 | invincibility |
| 2 | 30 rings | 9 | bomb |
| 3 | 30 air | 10 | ball and chain |
| 4 | 50 air | 11 | random (the usual value) |
| 5 | 100 air | 12 | 100 rings (the hidden box; instantly level 3) |
| 6 | speed shoes | 13 | max air |

Observed in testing: when two item boxes are collected in quick succession, the later one can be lost (a 100-ring box right behind an air box was "eaten"). Cause not analysed.

### 8.4 Limits

- **Object collision pool:** `InitObjColli` allocates 599 entries (`0x257` × `0x170` bytes); `CreateColli` takes from the free list. With all objects in one visibility letter all are created at once – 643 objects crashed ("Invalid write" in `CreateColli+0xAC`), 398 were fine. Keep **≤ ~520 objects** per stage when everything is visible at once.
- **Per-type counts:** 244 item boxes (original: 34) crashed in `GXLoadPosMtxImm` as soon as many were visible. Keep per-type counts near the originals (suspected draw buffer overflow, **unverified**).

### 8.5 Ramps (measured in Dolphin, Splash Canyon, heights relative to the ramp centre)

| Ramp | Input | Result |
|---|---|---|
| Type 5 (forward) | ride over | apex +11, lands ~135 further on the main path |
| | charge + pull back | apex +31, lands ~140 further on the main path |
| | charge + push forward | apex +46 at ~85, lands ~140 further on an upper level 20 above the main path |
| Type 6 (up) | ride over | apex +23 at ~27 |
| | charged | apex +51…+53 already 25–30 after the ramp |
| Type 9 inclined (fly ramp) | any | no trick. Speed characters only get small bumps; fly characters (or anyone on a fly board) gain ~40 height over ~120 distance and start flying |
| Type 9 flat (optional jump, ny 1.0, at a step edge) | ride over | drops 7 onto the main path |
| | jump without charge | apex +13, lands ~50 on the main path |
| | fully charged | apex +14 at 32, lands ~50 on an alternative path 11 above |

Rule of thumb from the guide and the measurements: holding forward = more distance, pulling back = more height. Only the strongest jump reaches a trick route.

**Fly routes:** the dash ring chain must start **straight ahead** in the ramp direction (Splash Canyon: first rings 29/46/59 units behind the ramp, ~12 high, pitch ~−10, par `[170, 0.8, 0]`); only then may it turn. With a chain that started at an angle, the flight did not start.

### 8.6 Power objects

- Night Chase `0x824`: three model groups (variant 1 small block 3.2×3.7, variant 2 barrier 8×2.7×4.5, variant 3 glass tank only ~2.5 wide).
- Ice Factory `0x824`: wide walls – variant 2 ≈ 31 wide (par `[1,6,2]`), variant 3 ≈ 21, model `_4` ≈ 45; variant 0 = crate ~3 wide (placed in rows of 3, spacing 5).
- Splash Canyon `0x822` (`oPutBreak02`): barrels, variant 0 par `[0,1,0]`, ~2.6 wide, placed in dense groups; variants 1–3 (par `[0/−1,2,1]`) other shapes.
- Babylon Guardian: 141 breakable blocks (`0x824` variant 0) along the edges of the main course, in groups of 5–12 every ~40 units.
- Broken power obstacles come back; others can follow behind a power rider. Every destroyed object refills air.

### 8.7 Densities and heights in the originals

Per 1000 units of lap length:

| Stage | Rings | Item boxes | Dash panels (total) | Dash rings (total) |
|---|---|---|---|---|
| Splash Canyon | 62.6 | 13.2 | 4 | 19 |
| Metal City | 76.6 | 12.4 | 48 | 6 |
| SEGA Carnival | 75.3 | 9.7 | 33 | 38 |

Trick ramps (types 5/6): only 3–4 per stage. Heights above the ground: rings/item boxes 0 (Egg Factory), ~1.5 (Night Chase), 2–3 (Metal City); dash panels ~0.3; Metal City rail paths on average 3.7.

Mechanics from the guide (see credits): 30 rings per level (max 3), each level gives more air and speed; the leader's turbulence can carry tricks to a shortcut level above; most stages have an automatic section where turning the stick refills air (our path rides imitate this).

---

## 9. Grind rails and path rides

### 9.1 Path container (`0xC8`–`0xCC`)

```
magic 01 02 47 43 ("\x01\x02GC"), u32 0, u32 count, u32 offset[count] (file-relative)
path header (0x30):
  +0x00 offset of segments    ((count−1) × 28 bytes: p0 xyz, p1 xyz, f32 param)
  +0x04 offset of points      (count × 3 f32, B-spline control points)
  +0x08 offset of up vectors  (count × 3 f32, rider orientation)
  +0x0C bounding sphere centre xyz, +0x18 radius
  +0x1C u16 point count, rest = tail
```

### 9.2 Grind rails (`0xCA`)

- Verified live: the rider follows these paths while grinding. Normal races use file 0 (Splash Canyon 4 rails, Metal City 3); missions add more `0xCA` files.
- Path tail: `u16 0`, `u16` grind speed (170 / 200 / 240), rest 0.
- **Walls do not throw grinding riders off** (measured: an invisible test rail through walls and roads at head height was grinded completely three times). Only the rail itself must not run through geometry.
- Entry heights from the ground in the originals: 0.2 (Metal City), 0.9 (Ice Factory), 2.8 (Egg Factory); rails starting higher are reached via ramps.
- A rail path alone is invisible; the visible rail is part of the map model. Metal City's rail: bar texture `st01_rail02`, box profile 0.36 × 0.16, top edge = grind path, u = 0.101 × arc length; glow markers `st01_rail00` (blue, start) and `st01_rail01` (red, end) as three crossing 4.4 × 4.4 quads, additive.

### 9.3 Path rides (`0xC9`, ActionPathMove)

The Green Cave centipede ride moves the player with `ActionPathMove_Task` (US `0x808E328C`, *PAL* `0x808E32D4`), started only from `WaitRide_Centipede` after `PathInit_Object(state, gpsPath[1], path id)`. Centipede path id = nest index + 6; stage 4 has 12 paths in `0xC9`. The camera comes from `CameraOnPathTableForObjPath` (per stage a u32 of nibbles for path ids < 8; `0xF` = none, safe).

The ride can be started without the centipede (confirmed working in game):

```
PathInit_Object(player + 0x5EC, gpsPath[1], path, 1)     ; US 0x80865FF4
task = TaskCreate(ActionPathMove_Task, 0x3A98, 1)          ; TaskCreate US 0x800E2724 (DOL)
work +0 = player, +0x10 = path id                          ; new tasks start in state 2
```

Start it only when the player is not in another gimmick (player `+0x1032 == 0`). The task sets up the rider, follows the B-spline, and releases the player in the air with the game's exit speed. `gpsPath` lies in the module's bss; decode its address from the relocated `lis/addi` pair at `0x808E2C90` (`WaitRide_Centipede`).

---

## 10. Menus: course menu, third row, Grand Prix, main menu

### 10.1 Menu scene files (`TSGM<lang>`, group `0x9C50`)

File 2 = 2D scene of the course menus, file 3 = its texture archive.

```
header: u16 640, u16 480, u16, u16, u32 0x10 (base of the offsets),
        +0x0C u32 part table (absolute), +0x10 u32 object count (50), u32 ?,
        object offsets from 0x18 (relative to 0x10)
part table: u32 count, u32 0, then count × {u32 texture, f32 u, v, w, h}
object:  u32 element count, u32 size, element offsets (relative to the object)
element: u16 keys+1, u16 0x2C, u32 animation count, u32 type<<24 | part, u32, u32, u32,
         s16 x, s16 y (+0x18), u32, 4 × RGBA corners,
         then one key per animation, highest first:
         (u16 kind, u16 anim, u16 flags, u16 words) + data
           empty      (2, a, 0, 2)
           colour     (3, a, 1, 7) + 0x00180010 + 4 × RGBA
           part       (2, a, 1, 4) + 0 + 0x04000000 | part
           part+col.  (3, a, 2, 9) + 4 + 0x00180010 + part + 4 × RGBA
```

Element 0's u16 at `+4` = number of animations (same as header u32 `+4` of the object). Object `+0x50` at runtime = animation number (`0x10000` = row 1, `0x20000` = base state = row 2); the base state applies to animations without their own key.

- Object 0 = course list (2 rows): names part `0x6F` (15,30) / `0x77` (15,68), plates `0x22` (15,28)/(15,67), image `0x19` (keys → `0x11`) at (186,20), frame `0x21`. Part sizes: frame 402×122, plate 160×30, name 160×24, image 194×84.
- Part numbers: course images 17–32, names 111–126 (from the `stagename` atlas).
- Object 2 = Grand Prix cup list with three rows at y 16/49/82 – template for a three-row course list.
- **Part swap:** object `+0x88..` 6 × s16 "to", `+0x94..` 6 × s16 "from" (negative = free). The Sys2d draw code (REL `0x808F84F8`) swaps the part table entries (20 bytes) for the duration of drawing. Slots 5/6 (`+0x90/+0x9C`, `+0x92/+0x9E`) are free in the course menu.
- Menu texts are text numbers written to Sys2d object `+0x6A` (stages `0x270`–`0x27F`, cups `0x280`/`0x281`; tables US `0x809F35F8` stages, `0x809F35E0` cups). Where the text itself is stored is **unknown** (not plain text, not found in `TSGM`/`TSMS`/`GTS`/`MT`).

### 10.2 Course menu (hero / Babylon) and a third row

`CourseSelect_Task` toggles the selection byte `work+0x1A` with `xori r0,r0,1` and derives the stage (region+1, Babylon region+9). `TM2D_CourseTypeSelect` draws the panel: parts `+0x88/+0x8A` = images, `+0x8C/+0x8E` = names, highlight from `work+0x1A`.

Hook sites we use (US, static):

| Site | Original | Purpose |
|---|---|---|
| `0x80939668` | `li r0,0x14` | pad buttons still in `r5` here (Up = `0x1010`) |
| `0x80939684` | `xori r0,r0,1` | cycle 0..1 → 0..2 with wrap-around |
| `0x80939768` | `lbz r0,0x1A(r29)` | entry 2 chosen → load the variant archive |
| `0x8093AB28` | `lbz r0,0x1A(r31)` | panel: set part swap slots 5/6 to the third track's name/image |
| `0x8093AB34` | `lis r0,2` | panel animation: entry 2 → animation 3 |

The scene's object 0 then needs a third row and animation 3 (animations 1/2/3 = entry 0/1/2; animation 0 hides rows 2/3 as in the original). Confirmed working in game. Three plates fit at y 10/47/84 (we use 16/49/82).

### 10.3 Grand Prix

Original: 2 cups × 5 races (the last three hero stages are unlocked through story mode and missing in the original cup).

| Item | US (static) |
|---|---|
| `WorldGP_Task` | `0x8094B44C`; stage = `table[cup*5 + race]` (`mulli 5` at `0x8094B4AC`, `lbzx` at `0x8094B4D8`) |
| cup table (1-based) | `0x809D3B50`; points `0x809D3B5C` |
| race counter | `0x809F3DF0` (−1 … 4) |
| `gu8WorldGPCupNo` | `0x80B00FB4` |
| points per place | 10/8/6/4/3/2/1/0, into player `+0xC0` (u8) |
| trophies | ≥ 48 gold, ≥ 40 silver, ≥ 30 bronze (of 50); compare sites `0x8094B700`, `0x8094B718`, `0x8094B73C` |
| save | trophy at `0x80B21CC0 + 0x14 + gu32Game_IsUraStage` (US `0x80A8B96C`), best points `+0x16 + IsUra`; only two cups have room |
| "last race" checks | `cmpwi r0,4` at `0x80837028`, `0x8083B430`, `0x809298DC`, `0x8092D00C`, `0x8092DAEC`, `0x8092DD10`, `0x809508FC` + trophy block `cmpwi r3,4` at `0x8094B6AC` |
| StageNo | `0x80A8B968` |
| cup list | `CourseSelect_Task`, cursor `work+0xD` (0..2); A at `0x80939490` (`lwz r3,4(r3)` = pressed buttons); row 2 = rules (`cmpwi r8,2` at `0x809394A0`); cup = cursor ≠ 0 (`neg/or/srwi` at `0x809394E4`–`0x809394EC`) |
| `TM2D_CupSelect` | ~`0x80939CF8`: animation = (cursor+2)<<16 when the Babylon cup is open (else 0/1). A third cup needs animation 4 in object 2. |
| result panel | several TM2D functions (`0x80939EA4`, `0x80939FE4`, `0x8093A12C`, `0x8093A244`, `0x8093A394`) hide it at cursor 2 (`cmpwi 2`) |
| help text table | `0x809F35E0` (entry 3 = −1) |

*PAL* symbols: `tcoau8WorldGPStageTbl` `0x809D45D0` (10 bytes), `gu8WorldGPCupNo` `0x80AFF9D4`, `s32WGPSelectInfoMessageNoTbl` `0x809F24E0`, `s32StageSelectInfoMessageNoTbl` `0x809F24F8`, `TM2D_CupSelect` `0x80939DE4`, `TM2D_SelectCourseWGP` `0x8093A624`.

What we changed (built; Custom cup confirmed to start, full 8-race runs **unverified**): 3 cups × 8 races (table 24 bytes, `mulli 5` → `8`), "last race" 4 → 7 everywhere, trophy limits scaled to 80 points (77/64/48), third row = third cup, rules on Z (raw SI state), third cup result not saved. The picture strip still shows 5 images (object 4, 18 animations = 3 × 6) – open.

**5 cups (2026-12-05, built, not tested in game):** cup 0 Heroes, 1 Babylon, 2–4 = slot sets 3/4/5. Table 5 × 8 at mod +0x39C0, code at mod +0x3800. Cursor wrap `0x809393E4` `li r0,2` → 4 and `0x80939444` `cmpwi r0,2` → 4. Help text `0x809393BC` (cursor ≥ 2 → −1). Result field `beq` → `bge` at `0x80939EAC`, `0x80939FEC`, `0x8093A134`, `0x8093A24C`, `0x8093A39C`. A on a cup whose set lacks a track is ignored. Scene object 2 has 7 animations (cursor + 2) with scrolling rows (`menu_variant.gp_five`).

### 10.3a Save data and "everything unlocked"

`gsSaveData`: US static `0x80B21CC0` = `_Main.rel` bss (section 4) + `0xADC80`, size 0x7F0, stored uncompressed in the GCI at 0x40 + 0x1460. At runtime the address comes from the module list `0x800030C8` (+0x10 section table, entry 4).

| Offset | Meaning |
|---|---|
| `+0x04..+0x13` | stage open (16) |
| `+0x14/+0x15`, `+0x16/+0x17` | trophy (3 = gold), best points |
| `+0x18` | Babylon cup open |
| `+0x347` bits 0–2 | mission etc. |
| `+0x348 + gear` bit 0 | gear usable (gears 0x00–0x18, 0x28–0x31, 0x46–0x4B) |
| `+0x3A0 + character` | character unlocked (0..16) |

**Custom-cup results (night of 2026-12-05, built, not verified in game):** stored at `+0x700..+0x70B`. All 298 code references use the struct base. The highest field read is `+0x6E8`, and this area is zero even in a full save. For cup c (2..4), the trophy is at `+0x14 + idx` and the best points at `+0x16 + idx`, with idx = 0x6E4 + 4c.

Patched sites:
- `0x8094B6AC`: `cmpwi r3,7` for every cup.
- `0x8094B6F0`: hook sets r6 = idx.
- `0x80939ED8`, `0x8093A018`, `0x8093A3BC`: index hooks.
- Result fields are shown for every cup, except the +0x1B field.
- Trophy icon thresholds changed to 77/64/48.

**Chaos Emerald (analysed only):** it is gear 0x12, with a character mask of 0x801 at `gsGearParam`+0 (US `0x809EA240` + gear·0x1D0). `CharaSelect_Task` (PAL `0x8093F634`) turns every character on gear 0x12 into Super Sonic (0x0B), and `iLoadModelData` always loads the Super Sonic model.

`_unlock_code` (mod +0x3A00) sets all of these every frame of the title/main menu (site `0x80913C50`). Trophies and best times are left alone.

### 10.4 Main menu (mode select) and player limit

- 6 entries: 0 race, 1 story, 2 mission, 3 tag, 4 survival, 5 shop. Sub-menu entry counts (`tcoau8ModeSelectSubNumList`): `0F 0E 0A 01 0E 03`.
- `TitleSequence_Task` US `0x809130B8`; `r27 = 0x809D2738` (counts at `+0xC8`: `06 04 04 00 0F 0E 0A 01 0E 03`, select functions at `+0xEC`). Menu id `work+0x39` (0 = main menu, **also 0 in some sub-menus**), cursor `work+0xD`.
- Input (US): normal `0x80913C50`, up `0x80913CA8`, down `0x80913D04` (count in `r25`, save bit in `r29`; *PAL* differs: `r26`/`r25`, up `0x80913E3C`, down `0x80913E94`). Mission is skipped while locked (save `+0x347` bit 0).
- `ModeSelect` US `0x8091638C` reads `0xD` at `0x809163C0`; sub-menus return via `work+0xE`.
- `TM2D_ModeSelect` US `0x809179CC`; entry number `lbz r3,0x37(r30)` at `0x809179F4`; point before drawing `0x80917B3C` (`mr r3,r30`).
- Menu objects (stride `0xC0` at runtime): `+0x36` = `0xB4` for main-menu objects (sub-menus `0x7F`; extras/options also `0xB4` but other menu id), `+0x37` entry number, `+0x57` bit 3 **hides** the entry (does not grey it), `+0x61` position slot (drives Y at `+0xA4` = 100 + 38 × slot), `+0x88` label part (mode + 5).
- `TM2D_SelectCursorEffect` sets the highlight position `obj+0x61` from the cursor; US hook point `0x80916F70`. Touching non-main-menu objects there crashed in a Sys2d animation (static `0x808F5A60`) – check `+0x36 == 0xB4`.
- **Player limit:** `CharaSelect_Task` sets the joinable players (`work+0x4A`) from `work+0x48`: 1 → 1, 2 (Grand Prix) → 2, else 4. US `0x8093D5E0` `li r0,4`. With 2, the second panel goes to whichever pad joins second.

*PAL* symbols: `ModeSelect` `0x80916544`, `TM2D_ModeSelect` `0x80917B84`, `tasModeSelect` `0x809F0D74`, `tasStoryModeSelect` `0x809F0EA4`, `Story_Task` `0x8093BA04`, `CharaSelect_Task` `0x8093D564`, `TM2D_CharaSelEntry` `0x80940C54`, `AutoEntryPad` `0x8093B970`.


### 10.5 In-game settings menu (2026-12-06)

Our own menu modelled on Riders TE's, with our own code (`tools/einstellungen.py`, `patches_us._settings_code`). The hidden story slot of the main menu becomes the 4th entry "Einstellungen" (main menu `0, 2, 5, 1`). US build only; SR Future has its own main menu.

- **Label:** part 6 of the main menu scene (`TSGM<lang>`, group `0x9C50`, file 0 = scene, file 1 = textures; label atlas `ms_so_txt_00`, parts 5-10 = modes 0-5) points to a new texture `x_einstellungen`, cut from the game's own atlas ("Audio-Einstellungen" -> "Einstellungen"; E: "Setting" + "s", F/S/I: first word of their audio entry).
- **Font:** `RenderText` (DOL `0x80007300`: x, y, RGBA, width, line spacing, text no., text table, texture, f1 = depth) with the font the main menu already has loaded: subfont 0 = group `0xA08C` of `TSGM<lang>` (`gasSubFont` DOL `0x801AFC9C`, `0xC` each; textures `gpasTexList_SubFont` `0x801AFC60`, 4 each). Text file: `u16 width, u16 height, glyph, u8 cell 18, u8 0, u32 count`, then string pointers. Glyph = 2 bytes `(0x40 | width, cell)`; `80 02` space, `80 01` new line, `80 00` end. Texture 1024 x 64, 18 x 18 cells, 56 per row. **Every language only holds its own characters in its own order** -> mapped by comparing pixels with the German font (`GERMAN_CELLS`). The Japanese font has almost no Latin letters.
- **Hooks (US):** input `0x80913C50` (r28 = inputs: `+0` held, `+4` pressed, `+0xC` repeat; zeroed after we read them so the game sees nothing), help text `0x80913C78` (`lwzx r0,r5,r4`, CR0 is live -> CR7), draw the list `0x80917B58` (after `Sys2d_DrawObject` of entry 0), hide entries / cursor light through the existing "grey" / "effect" hooks, menu sound REL `0x80915F50` (r3 = `0xA9000000` move, `0xA9000200` back; called relative to the return address).
- **Storage:** bit field in the save data `+0x70C` (unused by the game, behind the cup save), mirrored to `VAR_OPTS` (mod `+0x4E00`) every main menu frame. Bits: 0 race music off, 1 infinite air, 2 infinite rings, 3 display off, 4 fog off, 5 autopilot, 6 attacks off.
- **Effects:** music: the stage music hooks start no song. Air/rings/autopilot: in the section stub for every rider (air `+0x984` = `+0x8F8 + level·0x38`, level `+0x102E`; rings `+0xB98` = 100; ring gear = bit `0x400` of `+0x9D4`; autopilot: a human (`+0xBD` = 0) holding Z + pressing D-pad down toggles `+0xBC` (AI drives); controller pointer `+0`, held `+8`, pressed `+0xC`). Display: DOL `0x800659C0` (draw 2D element) returns at once while a race runs (rider stamp `gu32GameCnt` `0x8021BB64` at most 2 frames old). Fog: `0x8084A0C4` sets fog start/end 0/0 (as TE). Attacks: the attack check `0x80898154` jumps to its end `0x808985C8` with r3 = 0.
- Mod section grown to `0x6000` for this (arena `0x80235000`); the main menu code now sits at `+0x4A00`.

---

### 10.6 Recording test drives (Phase 4, 2026-12-06)

Goal: find track problems faster. `tools/testfahrt.py` reads along 20 times a second while driving in Dolphin
(dolphin-memory-engine, read only) and writes one file per race to `strecken/<track>/testfahrten/<date_time>.json`
(unknown track: `testfahrten/stage_<n>/`). `--messen` writes raw values to `work/testfahrt_messung.csv`.

Memory (USA, TE decomp `include/riders/player.hpp`, `asm/sbss.s`, `asm/_Main/bss.s`, checked live 2026-12-06):
rider stride 0x1080, x/y/z +0x1E4, speed f32 +0xAAC (racing ~0.7–1.2), air +0x984, rings +0xB98, lap u8 +0x102A
(0 before the start line), gimmick +0x1032 (≠0 e.g. cannon/path ride, state is 0 then), state u8 +0x1034
(3 death, 5 cruise, 6 jump, 7 fall, 8/9/0xC ramps, 0x10 turbulence, 0x12 grind, 0x13 fly, 0x1A start shock),
gu32GameCnt 0x8021BB64 (60/s), gu32Game_PauseFlag 0x8021BB88, CurrentStage = rider data + 0x9568 (1–16),
track from `VAR_VARIANT` (1/2/3 = X/Y/Z) and `zielplaetze.json`.

Events: absturz (crash), fall_lang (> 2.5 s falling), grind_start/_ende, absprung (take-off + air time "luft"), landung,
flug_start/_ende, anprall (> 45 % speed lost in 0.2 s), haengt (stuck > 3 s), teleport (jump > 60 units without a
gimmick), pause (Start = marker), runde (lap). Time = race time without pauses; a lap the recording started in is not timed.
Coordinates in Riders units, the editor multiplies by `route.scale`.

BOOST: "Record test drive" box when starting Dolphin with the quick swap (job `testfahrt`, `/api/open
{aufzeichnen, strecke}`), "■ Stop recording" (`testfahrt_stop` → `work/testfahrt.stop`). The recorder ends by itself
when Dolphin is gone for 2 minutes. Quick swap jobs are refused while Dolphin runs.
Track editor: panel "Testfahrten" (line by speed or per run, several overlaid, clickable symbols, lap times);
pauses/crashes/falls/stuck spots appear in the check list. "▶ Test" now builds track + quick swap (whole ISO selectable).

- **Display (2026-12-09 evening):** the "Test drives" box in the top bar switches driving lines and marks on/off (remembered in the browser, `localStorage` "srx-testfahrten"). Only the **newest** test is shown; older ones can be ticked in the list under "Test drives". A new recording replaces the shown ones on refresh instead of adding to them. Sorted by file name (`<date>_<time>[_cpu].json`) because "start" is written in two forms (`_` and `T`) – before, the oldest CPU run in Toxic counted as the newest.

### 10.7 Quick start of single tracks and test Dolphin (2026-12-09)

**Use:** every occupied slot in the course menu has a "▶ 2-3" button at the bottom right. A click starts a separate
test Dolphin with the quick swap folder (US or Future, "Quick start with") and jumps straight into a free race on that
slot, no menus. "■ Stop test Dolphin" closes only that Dolphin. Build the quick swap first. No savestates.

**Test Dolphin (confirmed, tested):** `tools/dolphin_steuerung.py`. Own user folder `work/dolphin_test` (copy of the
user's settings, controller profiles and Riders saves; forced: stop without confirmation, no panic dialogs, no updates,
no fullscreen). Started with `-u <folder> -b -e <main.dol>`. BOOST stores process id **and** start time in
`boost_pid.json` and never stops another Dolphin. Stopping: close the window first (8 s), otherwise hard. Errors come
as plain sentences.

**How the jump into the race works (confirmed, US REL, static addresses):** the game changes scenes through a pointer G
(`0x809D937C`, +4/+8 arguments). `0x80837A38` sets it, the switcher `0x808375B4` starts task G on the next frame and
clears it. Free race from the menu does: `CurrentGameMode = 700`, then G = `0x8083D4C0`. `tools/schnellstart.py`
writes via dolphin-memory-engine `CurrentStage` (riders + `0x9568`), the variant (`VAR_VARIANT`/`VAR_MENU`, 0 =
original, 1–3 = X/Y/Z), `CurrentGameMode` (riders + `0x9560`) and finally G. Runtime addresses: REL offset from a
16-byte pattern at `0x80837A4C`, G from its lis/addi, riders via `find_players`. Slot `r-1`/`r-2` = original stage r /
r+8, `r-3..5` = stage r with variant 1–3.

**Pitfall (confirmed):** without a connected controller the game resets to the title after ~65 s (reset handler REL
`0x8084D1C0`). The BOOST button uses the user's GC adapter
and rider 1 is driven by the player – so the adapter must be plugged in. Automatic runs without a controller
(`schnellstart.py --boost … --nachgebildet`, later the CPU test run) start with an emulated controller on port 1
(`-C Dolphin.Core.SIDevice0=6`, that run only) and let the CPU drive rider 1.

**Re-export single slots only (2026-12-09):** `python tools/build_overclocked.py --schnell --nur 3-3` (several: `--nur 3-3,2-5`). Only these slots are exported again; every other slot keeps its last export as it is, even when the exporter changed. Meant for testing one track without building the others with a new exporter state. Note: the other slots are then outdated on purpose; a later build without `--nur` exports them again.

### 10.8 CPU test run (2026-12-09)

**Use:** BOOST, tab "Active tracks", area "CPU test run". Tick tracks (default: all occupied slots), choose laps (1–3)
and riders (4 or 8), "▶ Start test run". It plays the quick swap chosen above under "Quick start with". Every track is
raced once by CPU riders only, Dolphin runs as fast as the PC can (test PC about 7x: 3 laps of Moonlit Canyon in 47 s).
Afterwards there is one line per track (finished / errors, race and lap times). A click on the line opens its errors,
a click on an error opens the track editor exactly at that spot with this run shown. "■ Stop test run" ends after
the current track.

**Detected errors (per rider):** crash (the game resets the rider), below the floor (> 60 units below the lowest floor
of the track), stuck (hardly moving for 4 s), far from the course line (> 150 units for 3 s), lap suspiciously short /
long (below 60 % / above 170 % of the median of all laps), did not finish (rider 1 after 6 minutes race time), game
froze (frame counter stops for 10 s), Dolphin crashed (restarted, the run goes on). The limits are first estimates and
will be tuned on real runs.

**Files:** per track `strecken/<folder>/testfahrten/<date>_cpu.json` (version 2: rider 1 like a normal test drive,
all riders under `fahrer`), summary `work/cpu_testlauf/letzter.json`. The track editor shows rider 1's line under
"Testfahrten" and the other riders as thin coloured lines.

**How (confirmed, measured):** `tools/cpu_testlauf.py`. Before the start `InGamePlayerCount` (DOL `0x8021B8C0`) = rider
count and the laps in `ruleSettings` (bits 0–6, pointer G − 4, default `0x02A8FF03`). The race start resets the CPU
switch (+`0xBC`), so it is set to 1 for everyone right after loading; rider 1 is not marked as finished artificially.
Race end: `gs8Game_GoalUserNum` (riders + `0x9574`) ≥ 1, ModeDetail becomes `0x2C0`. The next track then starts
directly from the results screen. Speed: `-C Dolphin.Core.EmulationSpeed=0`. Characters 0–7 = Sonic, Tails, Knuckles,
Amy, Jet, Storm, Wave, Eggman.

### 10.9 Setting the road boundary freely (2026-12-09)

The dashed lines in the track editor are the invisible walls (corridor). Normally they sit across the course direction at every route point, at "width left / right".

- **Mode "▭ Boundary":** shows every edge point (left and right of each route point). Click and drag moves an edge point freely (cyan). `Del` deletes it (red): the wall then runs straight from the previous to the next remaining edge point, no hole. Buttons: reset edge point, delete edge point, reset all. In route mode, free dragging works with `Alt`.
- **Stored** in `route.json` at the route point: `kl` / `kr` = offset `[dx, dz]` of the free edge point from the point (level units), `ol` / `or` = edge point deleted. Without these fields the width applies as before.
- Dragging an edge point further out than the width raises the width too: the exporter keeps floor only up to the width.
- **Exporter** (`export_seaside._free_edges`): on every course piece next to a free or deleted edge point the wall edge runs straight between the remaining edge points; pulling it to the floor edge is skipped there.
- Reason: in tight hairpins (Toxic Factory, points 189–196) the inner walls of both legs stand across the other leg; every rider got stuck in the wedge.
- **Verified:** editor (click, drag, delete, undo) and export on a copy. **Open:** in-game test.
- **Fences follow the boundary (2026-12-09 evening):** `build_set2.rand_frei` uses the same rule as `_free_edges` for the fence line: free edge point = point + offset, a deleted one is skipped and its neighbours are joined straight. Applies to set-2 tracks with fences (Hyrule, Termina, Delfino, Bianco) when the line comes from the editor. Rebaking now keeps `kl/kr/ol/or` plus `ausschnitte` and `models` in `route.json` (`build_set2`/`build_set3`); before, the edge points were lost. Checked on Termina: fence exactly on all 7 free edge points (distance 0.0). **Open:** in-game test; Termina already had (also without this change) a wall across the road at point 145→146 (x −104…56, z 427…388 Riders), probably from the edge points at the lap end (point 0 deleted, joined via the start run-up `pre`).
- **Lap end fixed (2026-12-09 late):** the cause was the start run-up `pre` (43 units behind point 0 in start direction); its wall stood across the arriving leg when the lap makes a hairpin at the start. On lap tracks (`corr.loop`), `_free_edges` now searches the previous / next remaining edge point over the lap end (last point → point 0), and the run-up samples are laid backwards onto the lap end, but only when point 0 or the last point is edited. Cross-check: DK Mountain and Toxic (hairpin 189–196) export byte-identical; Termina has no cross wall (streckenpruefung). Dino Dino Jungle changes only in the run-up walls (right edge points at point 0 and the last point), also without a cross wall. Termina keeps an opening on the left at the start toward the hairpin, because the user deleted that edge point. Backup `work/umbenennung_sicherung/export_seaside_vor_rundenende.py`, test script `work/fe_test.py`. **Open:** in-game test.

### 10.10 Selection in the track editor: hover and generous clicking (2026-12-09)

What worked well in "Boundary" now applies to every mode:

- **Hit area 16 px** around every point (route, edge, rail, path ride, area points, test drive marks, game objects without a model). With several in reach, the one nearest to the mouse wins.
- **Hover shows what a click takes:** hand cursor, yellow ring or yellow frame (objects, library models, at least 20 px) and a short label, e.g. "ramp R3 FF", "rail 2 · point 4", "section 2 · drag". Hover and click use the same search (`pickAt` / `hoverAt`), so exactly the highlighted thing is taken.
- **Ramps:** triangle, arrow and label grab the ramp (drag = move, the side bar opens it for editing), the arrow tip turns it.
- **Section and world boundaries:** the whole bar and its label can be grabbed, not just the foot.
- **Objects/models:** with the mouse inside a larger model the front one wins; otherwise the one nearest to the mouse (rings in a row no longer take the neighbour). The right-click menu picks the same way.
- A click next to nothing works as before (new point, new object, box selection, camera). To set new points right next to existing ones: move closer.
- **Offset fixed:** the user had to hold the pointer right below an object. Cause (assumed, not reproduced): the drawing canvases were only re-measured on a window resize; when the view changed otherwise (side bar, wrapping toolbar, other monitor/scaling) drawing and mouse position no longer matched. Now every frame checks the size, an observer reports every size change of the view, and mouse ↔ picture conversion uses the shown size.
- Test interface: `__ed.pick` (`project`, `at`, `hoverAt`, `hover`, `focus`, `sel`, `objPos`, `distPos`, `setMode`).
- **Verified** (test BOOST, real mouse, 10–15 px next to the target): ramp, route point, edge point, rail point, path ride point, area point, game object, section boundary, world boundary – highlight, selection, drag, undo; view narrowed without a window resize = canvas follows. **Not checked with the mouse:** library models (no track has any; same code as objects). **Open:** user confirmation of the offset bug.

- **Axis arrows (fixed 2026-12-09):** the X/Y/Z arrows only took 5 px beside the shaft and only from 30 % of its length, the object itself 16 px – so near the object you always got the free move. Now: arrow tip in the same 16 px catch, shaft 9 px from 15 % of its length, the nearest arrow wins, arrows before rings and before the object. Only 8 px around the object's point stay for free moving on the ground. On hover the arrow/ring is drawn thick yellow with a hint ("up / down only (Y)", "turn" …). Checked with a real mouse on a ring and a ramp.

### 10.11 Ramps as one object per kind (2026-12-09)

A ramp in the track editor is now one object made of a visible wedge and the jump surface.

- **Ramp kinds** (full width × length × height, Riders units): Far (like the originals) 18×14×4.5 · Far narrow (Metal City) 10×19×5.2 · Far flat (Splash Canyon) 20×18×3 · High 20×7×6 (height estimated from the slope, not measured) · Fly big (Splash Canyon) 30×30×9 · Fly small (Green Cave) 13.5×13.5×4 (height estimated). Source of the sizes: sections 6 and 8.5.
- **Ramps side bar:** "New ramp" picks the kind a click places. With a ramp chosen: switch "Kind", fine-tune W/L/H (when no kind matches: "own sizes").
- **Stored** in `route.ramps[]`: `type`, `fly` (fly ramp only; now removed when switching to FF/BF – before it stayed and the exporter still built a fly ramp), `half_width`, `length`, `height`, `art`.
- **Display:** the editor draws the wedge itself from these values (like `export_seaside.ramp_kickers`); it moves/turns with the ramp and can be clicked directly. The wedge is a solid in the 3D view with depth (ground, fences and walls hide it – you can see whether it sits in the ground); the selected ramp also gets a dashed blue outline. **One ramp = one object (2026-12-09):** the visible model is made at export from exactly the entry in `route.ramps` (`export_seaside.rampen_keile`, same corners as `ramp_kickers`); old baked ramp pieces (textures `x_rampe_*`, Baukasten pieces "Weit-/Hoch-/Fliege-/Trick-Rampe") are dropped by the export (`alte_rampen_maske`). The build scripts no longer make ramps of their own, and `tools/rampen_alt_entfernen.py` removed the old pieces from every level.bin. The editor asks BOOST (`/api/rampen_alt?strecke=…`) for any old ramp triangles left and leaves out the same ones as the export (without BOOST only the `x_rampe_*` wedges) – so editor and game show the same single ramp.
- **Build (done 2026-12-09 evening, track card):** the exporter (`export_seaside.level_daten`) drops every old ramp model at export (textures `x_rampe_*` and the Baukasten pieces Weit-Rampe/Hoch-Rampe/Fliegerampe/Trick-Rampe, matched triangle by triangle) and builds one wedge per entry in `route.ramps` with exactly the corners of the jump surface (look only, the jump surface stays `ramp_kickers`). This applies to every track at the next quick swap/ISO without rebuilding the track. The build paths no longer place their own ramp models; the Baukasten build scripts keep existing ramps from `route.json` 1:1 and only generate new ones for an empty list. `tools/rampen_alt_entfernen.py <folder>` also deletes the old ramps from `level.bin` and `bauplan.json` (backup `<folder>/.vor_rampenobjekt/`) so the editor no longer shows them; applied to all own tracks except Toxic, Rooftop, Delfino, Hyrule and Music Park (there the editor still shows the old ramps until the user is done; in the game they are already gone).
- **Verified** (test BOOST, DK Mountain, nothing saved): wedge visible, old one hidden, grab + drag the wedge, switch kind (FF → fly), place a new small fly ramp, undo. **Open:** exporter part, in-game test, measure the height of "High" and "Fly small" in Dolphin.

### 10.12 Closing BOOST and restarting (2026-12-09)

User wish: closing the BOOST window ends BOOST completely.
- **BOOST.exe** (PyInstaller, one file) only holds Python; start, window and ending come from `boost/boost.py` on disk – changes need no new exe. A one-file exe always runs as two processes (unpacker + Python), so "two BOOST.exe" are one BOOST.
- **Alive reports** (`ui/i18n.js`): every BOOST page reports to `/api/lebenszeichen` every 15 s, the main window (`/boost/ui/index.html`) with `haupt=1`, editors with `ungespeichert=1` when they have unsaved changes (`window.BoostUngespeichert`, track editor and Baukasten; a change is reported within 2 s).
- **Closing the main window:** its goodbye starts a 3 s wait (a reload reports again within it), then BOOST ends – even with editor windows still open. A running job (build, CPU test run …) finishes first, then BOOST ends. Test Dolphin is a program of its own and stays open.
- **Asking first:** the main window polls `/api/offen` every 3 s (running jobs, number of editor windows with unsaved changes, code version) and lets the browser ask on closing when something runs or is unsaved.
- **Editors without BOOST** show a red notice "BOOST has been closed …" after two failed alive reports.
- **Without a main window** the old behaviour applies: no page left and no job → end after 20 s (a page without goodbye counts as closed after 90 s).
- **Restart with port 8766 taken:** `_alten_abloesen()` asks the running server (`/api/status`, `/api/offen`). If it is a BOOST with older code (or too old for `/api/offen`) and no job running, it is ended via `/api/quit` and the new start takes the port. With a job running it stays (message box); same code = just another window.
- **Test BOOST** (`--kein-fenster`): never ends itself (only reports it), takes the port from the environment variable `PORT` (the preview moves to 8800); `ui/boostfs.js` allows file access on 8766/8799/8800.
- Checked in test BOOST 8800: reload ≠ closing, navigating away = closing, an unsaved editor change reaches the main window, replacing a server with older code, editor notice after the end. Not checked: closing with a running job, the ask dialog itself, the real BOOST.exe.

- Addendum 2026-12-09 (user decision "ask when closing"): the main window also asks before closing while an editor is open (otherwise BOOST would end and the editor could no longer load or save). `/api/offen` returns `editoren` (pages without `haupt=1`, kept in `HAUPT_IDS`). It is the browser's generic dialog and also comes on a reload of the main window; an editor that vanishes without saying goodbye still counts for up to 90 s.

### 10.13 Cut-outs: removing parts of the map (2026-12-09)
- Purpose: ways through buildings, gates in walls, removing whole buildings (e.g. Delfino Plaza). Track editor **Areas → Cut-outs**.
- **Box** (main form): a click places it across the driving direction, as wide as the road + 8. Move/turn with the arrows and ring, length/width/height with the white handles or the fields. **Outline**: click points, height bottom/top in Riders units, `Esc` ends.
- Stored in route.json `ausschnitte` (box: `p` floor centre in level units, `heading`, `laenge`/`breite`/`hoehe` in Riders units; outline: `punkte`, `unten`, `oben` in level units; plus `modus` schneiden|ganz, `wasser`, `auskleiden`, `boden`, `textur`). level.bin stays unchanged.
- **Cut** (default): triangles are split exactly at the box faces, UVs and colours interpolated. **Whole parts only**: only triangles completely inside go. Look and collision are cut together, water only when ticked. Library models are never cut. Old ramp models are excluded (they go anyway).
- **Line the way through** (box only): side walls along the heading (wall collision) + ceiling, optionally floor; front and back stay open. Material `x_aus_<name>_<hash>`, image from `textur` (path under strecken/), 20 Riders units per tile. With `kollision_original` (Delfino etc.) the lining is look without collision plus a copy in the collision layer (material kol_boden).
- One computation for everything: `tools/ausschnitt.py` (`anwenden`, `auskleidung`, `level_anwenden` for the export, `vorschau` for the editor). BOOST serves the preview via `POST /api/ausschnitt` {strecke, ausschnitte, scale}; the editor collapses the removed triangles and draws cut pieces + lining as its own mesh. Without BOOST only the red outline.
- Check: "road wider than the way through" and "ceiling lower than 12 above the road" (route points in the box). Button **Fit road to the way through** sets wl/wr of the points in the box.
- Exporter hook (added 2026-12-09): `export_seaside.level_daten` applies `ausschnitt.level_anwenden` after dropping the old ramps and before the ramp wedges; `_rampen_bild` serves `x_aus_*` images via `ausschnitt.textur_datei`. Without `ausschnitte` level_daten stays byte-identical (checked on Windfall and DK Mountain).

### 10.14 Library models: size and baking (2026-12-09)
- Bug: a Mario Kart flower in Dino Dino came out ~7x too big. `RIDERS_PER_UNIT` only knew the Sonic games, all others got 1/7. Now `libUnit(game)`: a model from the game the track comes from (`route.quelle.spiel` / `route.units`) gets `unit` = 1 (same units as the map); else a typical value per game from the built tracks (mkdd 1/55, MKWii/MK8 1/62, MK7 1/6, Sunshine and its mods 1/18, TP 1/18, TWW 1/4, OoT 1/8, MM 1/7).
- Baking: `streckenbau.add_editor_models(route)` (checked dry: right place and size, with texture). **Open:** `build_mkdd.py`, `build_set2.py` and `build_set3.py` do not call it, so library models on the Nintendo tracks do not reach the game; `build_mkdd.py` also drops `models` and `ausschnitte` on a rebuild (line 928, unlike set2/set3).
- **Fixed (2026-12-09 night):** `build_mkdd.py`, `build_set2.py` and `build_set3.py` call `streckenbau.add_editor_models(route)` after writing `route.json` (`streckenbau.DIR` = track folder). Rebaking keeps `models`, `ausschnitte` and the edge points `kl/kr/ol/or`, now also in `build_mkdd`. Checked dry on a copy of Termina in `work/randtest/termina_models` (flower from `Course_Award` at point 10): 17 triangles, flag 0 = floor collision, models, cut-outs and 6 edge points kept. **Open:** in-game test. Editor areas (`add_flaechen`) are still not called by these three build paths.
- Model browser previews are rendered one after another and take a few seconds; the tiles stay dark until then.

### 10.15 Model preview (2026-12-09)

The user wanted a preview in addition to the search list. In the track editor:
- A big, turnable preview (drag turns, wheel zooms, double click resets) sits under the side list and on the right of the model browser. Hovering an entry or tile shows the model at once; leaving the list goes back to the chosen model.
- Below the picture: name, game, area, triangles, the size in Riders units as placed on this track (bbox × libUnit / scale), and the median road width for comparison.
- The side list now has thumbnails from the same persistent cache as the tiles.
- Faster loading: several thumbnails per frame (30 ms budget), parallel prefetch of the next model files, and promise caches so textures and archives load only once.
- A "BOOST not running" hint replaces dark tiles.
- Code: modelPicture(), pvShow / pvInit / pvInfo.
- Mouse-tested in the test BOOST.

### 10.16 AI line from the real road (2026-12-10)

Reason: on Dino Dino the CPUs drove into fences in the hairpin at point 128 and at points 13–15. The AI line 0xDC used to be a copy of the course line 0xD2, with half width `max(wl, wr)` on both sides. Free or deleted edge points and the walls were not taken into account, so the CPUs aimed at ground behind the fence.

**Verified:**
- The original stages have their own AI line 0xDC with other points, another length and more branches than 0xD2. Half widths in 0xDC (stages 1–16): mostly 15, often 10, at most 40; in 0xD2 mostly 15 or 30. Separate lines are therefore the normal format.
- `export_seaside.build_ai_line` (final rule 3): for each course point it takes the final left and right wall edges from `build_collision` (after `_edge_widths`, `_free_edges` and `_unfold`, so including width, floor edge and `kl/kr/ol/or`). A side only counts when a real wall stands within course width + 5 (ray test against the wall triangles). Then the AI point is moved and narrowed only as far as needed to keep `AI_MARGIN` = 5 from the wall, at least `AI_MIN` = 4. Otherwise point and width stay as in the course line.
- Three variants compared in CPU tests (2026-12-10): (1) middle of the road, at most 30 wide: Dino and DK clearly better, but Mushroom Gorge and City in the Sky stopped finishing. (2) as little as needed, also at open floor edges: Mushroom Gorge finished again, City in the Sky did not. (3) only at real walls: Dino clean except 2 falls, Mushroom Gorge good. City Escape, Mushroom Bridge and City in the Sky ran worse than with the old line in every variant, so they were listed in `KI_LINIE_ALT` (course line as AI line, as before). Since 2026-12-11 only Mushroom Bridge and City in the Sky; after its line fix City Escape runs better with rule 3 (10.17).
- A point stays on the course line when the middle is doubtful: edges reversed (folded), narrower than 8, further away than the course width, or a wall between the course point and the middle. An AI piece that cuts through a wall the course piece does not have resets both of its ends.
- The course line 0xD2 (start, lap count) is unchanged. Lap tracks use the same point count including the lap-end drop; point-to-point tracks use the same return line under the level. The environment variable `KI_LINIE_AUS=1` writes the course line to 0xDC as before.
- Checked offline on Dino (`work/fe_test/ki_dino_kehre.png`, `ki_dino_p14.png`): the old AI area reached over the inner wall in the hairpin and at point 14; the new one stays at least 5 inside. 118 of 145 points moved, 21 stayed on the course line.

**Assumed / open:** why the three exception tracks run better with the old line is not known. Guess: walls stand close to drops or jumps there, and a narrower line makes the CPUs steer too hard. BOOST does not build branches yet (several lines, as in the originals).

### 10.17 City Escape: line measured and corrected (2026-12-10)

**Confirmed:**
- Per-point measurement (`work/cityescape/messen.py`): height of the line above the road and side offset to the road centre. Road = materials `scity256_5`, `scity128_1`, `miu64_ce001`.
- Before, the start floated 50–70 units above the road: the flat start platform was 110 units long, followed by a drop of at most 0.8, while the road falls at 0.68. Sideways, points 52–72, 87, 120, 142–180 and 276–340 sat on roofs or the pavement.
- Correction (`work/cityescape/korrigieren2.py`): for each point, find the highest road level up to 80 below and move the point to its centre; gaps up to 4 points are interpolated; then median 5 and Gauss sigma 2.5. 8 points were added on the flat SA2 start (now 369). `build_set3`: new key `start_flach` (default 110, City Escape 40).
- Result: points more than 3 above the floor 99 → 36, more than 10 above 72 → 20.
- Mistake and lesson: smoothing blurred two intended drops. At the final drop (points 346–352) it moved the curve after the drop over the void and turned the height into a slope. In the CPU test this caused a fall loop (80 times, all riders), nobody finished. Fix (`spruenge_zurueck.py`): old line position and height at the drop points, blended over 340–342. **Rule: never smooth across points without a floor; jumps (height step greater than 60) stay unchanged.**
- `fahrprofil` bridges drops larger than 60 linearly on purpose (points 242–245); this was already the case before.

- CPU tests 1-5 only: before 300 s / 18 falls (full run 7); with the blurred final drop nobody finished (A old AI line, B rule 3); after the fix C rule 3: 259 s / 18 falls, D old AI line: 268 s / 23 falls. City Escape is therefore no longer on `KI_LINIE_ALT`.

**Assumed / open:** the line cuts an S-bend over the void at 244–256 and a corner at 94–104; the user decides whether the road is meant there.

### 10.18 Favourites and nicknames for library models (2026-12-11)

The user wanted to mark models as favourites and give them nicknames without renaming files, since recipes would break otherwise.
- Own file `strecken/modell_namen.json`: `{"<archive path>|<original model name>": {"fav": true, "name": "…"}}`. Empty entries are dropped. The library, `bibliothek_viewer.json`, recipes and `route.models` stay unchanged; the editor still stores the real id.
- Written only through BOOST: `POST /api/modellnamen {key, fav?, name?}`. The server merges under a lock, keeps the old version in `strecken/.versionen` and returns all names, so viewer and editor can be open at once.
- Shared helper: `boost/ui/modellnamen.js` (`window.ModellNamen`), which reloads when a window becomes visible again.
- Library viewer: a star per row and for the chosen model, a "Spitzname …" field (Enter saves) and a "favourites only" switch. Search also finds nicknames; the nickname is shown big with the original below.
- Track editor: search finds nicknames; there is "favourites only" under the search and a "★ Favourites" folder in the model browser (all games). The star can also be set in the preview.
- The Baukasten shows no library models (it cuts pieces from levels and builds primitives), so nothing changes there.
- `library_index.py` never touches the file.
- Mouse-tested in the test BOOST; the test entry was removed afterwards (the user had no such file before).

- Addendum 2026-12-11: the library viewer now follows the BOOST language switch (loads `boost/ui/i18n.js`). Fixed texts are entries in i18n.js; texts the viewer builds itself (the info above the picture, list hints, game list, errors) go through `TX(de, en)`, because `T` is already taken in the viewer. Numbers are formatted per language. Tested in the test BOOST in German and English.


### 10.19 Testing original tracks (2026-12-12)
"▶ Test …" and "Save & rebuild" reported "Für diese Strecke gibt es kein Bauskript." for original tracks: the `rebuild` job looks for a build script via `track_script()`, and `original_NN_*` has none. Originals need no rebuild either, because `build_overclocked.edited_originals()` writes edited objects and rails back during the quick swap / ISO build itself. So the track editor (`isOriginalTrack`) skips the rebuild for `original_\d\d_*`: Test goes straight to the quick swap or ISO build ("1/1"), with the note "Original track: no rebuild needed …" in the log (DE/EN). "Save & rebuild" only saves and shows the same note. The server is unchanged. Checked in the test BOOST up to the quick swap (jobs intercepted in the window): Metal City 1-1 -> only `schnell_us`, ISO/Future -> only `build_future`, no `rebuild`.
### 10.20 Copy an original track as an own track ("Weg 2", from 2026-12-12)

User decision 2026-12-12: originals should be freely changeable like own tracks; `export_original` only takes objects and rails. Chosen: mode B "original as base" (original archives byte-exact, only changes rebuilt/appended). Steps 0–7: probe, copy function, collision into the editor format, faces/models, boundaries + ramps, cut-outs, course line, other slots. For now a copy only replaces its own original on its home slot.

**Confirmed:**
- `tools/build_original_kopie.py`: `anlegen <stage> [--frisch] [--ordner]` creates `kopie_<nn>_<name>` (look + route of `original_<nn>_*`, or the game's route with `--frisch`; `route.json` has `basis_original` instead of `original`; `basis.json` = game id GXEE8P, stage, size + SHA-1 of n/nM/nV). `<folder> [<archive>]` builds; `pruefen` compares file and contents per group with the original.
- Round trip: unpacked, all tested stage archives (1, 1M, 1V, 4, 8, 12) are byte-identical after `riders.read_archive`/`write_archive`; packed they are not (our compressor packs differently). So `bauen` copies the original files for an unchanged copy.
- Probe 2026-12-12 (`work/kopie_probe`): unchanged Metal City copy byte-identical with the original (1/1M/1V); a copy of the user's folder (changed rail) byte-identical with the user's built original `work/us/stages/1`.

**Assumed / open:** no CPU test needed for the unchanged copy (byte-identical); it makes sense after the first scenery change (step 3).

### 10.21 AI line after the original model, optional (2026-12-12)

Verified: the environment variable `KI_LINIE_NEU="breite=..,innen=.."` turns on an extra step in `build_ai_line` (`tools/export_seaside.py`, `_ki_ideallinie`) at build time. Without it everything stays as in 10.16. Steps: the half width is capped at `breite`. In curves (from 3°, direction from ±2 points) the line moves to the inside by `innen` × free space × min(1, angle/30°). Smoothing [1,2,3,2,1] runs only over points with a measured wall centre, never across gaps or drops. Nothing is moved across a wall.

CPU test (one run each, `cpu_testlauf.py --plaetze 1-5,6-4,7-4`, logs in `work/ki_neu/`):

| Track | Rule | Race time | off line | fell | below ground | stuck | finished |
|---|---|---|---|---|---|---|---|
| City Escape (1-5) | before (10.16) | 263 s | 21 | 19 | 16 | 0 | yes |
| | width 20, inside 0.5 | 271 s | 18 | 20 | 15 | 1 | yes |
| | width 15, inside 0.7 | **206 s** | **13** | **13** | **11** | 1 | yes |
| Bianco (6-4) | before | 298 s | 6 | 9 | 7 | 2 | yes |
| | 20 / 0.5 | 279 s | 2 | 5 | 5 | 2 | yes |
| | 15 / 0.7 | **273 s** | 3 | 5 | 4 | 2 | yes |
| Rainbow (7-4) | before | 276 s | 2 | 3 | 4 | 2 | yes |
| | 20 / 0.5 | 279 s | 5 | 6 | 6 | 2 | yes |
| | 15 / 0.7 | 279 s | 3 | 4 | 3 | 2 | yes |

Assumed: 15 / 0.7 helps on curvy, wide tracks (City Escape −57 s, Bianco −25 s). On Rainbow only 1–2 points moved, so the differences there are noise. Each number comes from a single run; repeat before making it the default. Final build state: rule off (normal build 14:45).

### 10.22 Copy of an original track in the build (Weg 2, step 1, 2026-12-12)

Verified (test with redirected slots, `work/kopie_probe/schritt1_test.py`): `build_overclocked` recognises `strecken/kopie_*` folders with `basis_original` in route.json. `built_slots` allows a copy only on its home slot so far (region-1 or region-2 of its stage); on any other slot it is skipped with a note (plan step 7). `build_rides` builds it with `build_original_kopie.bauen` into the slot's archive. Entry in zielplaetze.json as for any track: `"1-1": {"strecke": "kopie_01_metal_city"}`. Result: the copy with the user's edits on 1-1 gives 1/1M/1V byte-identical to the user's build.

Recipe without game data: route.json + basis.json only. On the receiver's machine `python tools/build_original_kopie.py aussehen <folder>` checks the disc (size + SHA-1) and copies level.bin, level.json, pictures and tex/ from his own original folder. Test: the folder then equals the created one.

Careful with tests using a made-up slot list: without slot 1-3 the old Metal City ride test (`RIDES`) writes 1X. Set `RIDES = {}` in tests. (Happened once on 2026-12-12; 1X was rebuilt and is byte-identical to the quick folder.)

### 10.23 Collision of a copy: showing and changing (Weg 2, step 2, 2026-12-12)

Verified (offline, `tools/kollision_kopie.py`):
- **Showing:** `anlegen` and `aussehen` also write the original collision as a level in editor format to `<copy>/kollision/` (level.bin + level.json like a map). There is one layer and one fixed-colour material per surface type (road grey, wall red, death plane black, offroad brown, boost light blue, ramp FF yellow, ramp BF orange, halfpipe purple, flyer ramp green, ice white-blue, camera blue). `kollision/index.json` gives, per triangle in level.bin order, its origin [file, mesh, triangle] plus attr, kind and subtype. Files: "71/0" track, "71/1.." gimmicks, "72/0" camera. Metal City: 3734 triangles, all indices checked. Showing it in the track editor is still missing (BOOST card).
- **Changing:** route.json of the copy, field `"kollision_weg": [["71/0", mesh, tri], …]` (ids from index.json) and field `"kollision_neu": [{"typ", "untertyp", "kind", "datei", "tris": [[[x,y,z]×3], …]}]`. New triangles are appended as their own small meshes (120-unit grid, at most 240 triangles). `bauen` applies both to n/nM/nV. Collision files without changes keep their original bytes.
- **Test:** 5 road triangles removed, a wall (2 triangles, type 1) added. Result 3268 → 3265 triangles. The content equals the expected one (all other triangles kept with attr/kind); 71/1, 72/0 and all other groups unchanged.

**In-game test (2026-12-12, `work/kopie_probe/spieltest/lauf.py`):** slot 1-1 only in the quick folder briefly holding test archives, 1 CPU lap each with 8 riders, then the user's files back and all archives checked byte-identical. Unchanged copy: finished after 57 s. Copy with 94 road triangles removed at point 12: not finished, 813 falls of all riders exactly at the hole. So the changed collision works in the game. Types 0x11, 0x14, 0x16, 0x1F in Metal City are unnamed (own layer "typ_xx").

### 10.24 BOOST: copy an original as an own track (Weg 2, interface, 2026-12-12)

- **Track list:** every original card has the button "Copy as own track …". It opens the choice: "with my changes" (route from `original_*`) or "fresh from the game" (`--frisch`), plus a note on the home slot. Then comes "Create copy". The job `original_kopie` {track, name, frisch} runs `tools/build_original_kopie.py anlegen <stage> --ordner kopie_<nn>_<name>`. If the folder exists, `_2`, `_3` … is appended. The original card lists existing copies (`originals()` → `kopien`).
- **Copies in the list:** `kopie_*` folders are normal collection entries with `kopie: {stufe, stammplatz}`. Region = the original's. No "Rebuild" (`track_script` → None, `build_overclocked` builds them). The "> 520 objects" warning is dropped, because the copy keeps the game's object list. The slot menu offers only the home slot.
- **Home slot:** stage 1–8 → `<stage>-1`, stage 9–16 → `<stage−8>-2`. `set_slot` refuses other slots with a clear message. The interface checks this beforehand (`kopieFalsch`, also when dragging and swapping). In the track editor "Assign track" offers a copy only on its home slot.
- **Track editor:** `origSt()` = `route.original || route.basis_original`. So a copy behaves like an original: models of its stage, no library models, no cut-outs, mission objects can be hidden. This stays until later steps of Weg 2 build more. "Test" and "Save & rebuild" do no rebuild and show the note "Copy of an original track: … only while it is on slot r-v" (DE/EN). If it is on no slot, the message names the home slot.
- **Checked in the test BOOST** (2026-12-12): Metal City copied by click with changes, folder and list correct, only 1-1 selectable. For 2-1 the interface reports the lock and sends nothing. `set_slot` refuses 1-3 and 2-1 and accepts 1-1 (checked against a copy of zielplaetze.json). In the editor no job, notes correct. The test copy was deleted again. Not checked: actually putting the copy on 1-1 and the quick swap (user's zielplaetze.json, build).

### 10.26 Areas and library models in a copy (Weg 2, step 3, 2026-12-12)

Verified (`tools/flaechen_kopie.py`, hooked into `build_original_kopie.bauen`): a copy uses the same route fields as our own tracks, `models` (library models) and `flaechen` (platte / weg / wand). Units are Riders, scale 1.
- **Look:** the triangles are appended to the original map models with gno_append (original data stays byte-exact), each to the map piece with the most geometry in the 40-unit grid around it, as for rails. Textures: PNG → CMPR with mip maps, appended to the stage's texture archive. Name "k_<name>"; from 31 characters it is shortened and gets 8 characters of SHA-1, so names stay unique. Material: the Metal City rail block (opaque, 0x101), or an alpha-test block (0x104) from Metal City for transparent pixels. Archives without their own map (Metal City 1M/1V) only get the collision.
- **Collision:** as new meshes via kollision_kopie (boden → type 0, hindernis → 1, toedlich → 2, wasser → 0, ohne → none).
- **Offline test:** 1 model (152 triangles, hindernis) + plate + wall at point 20 give 166 triangles in 5 map pieces. The old meshes of every piece stay unchanged; there are 2 new textures (70 → 72). New collision: 156 × type 1, 10 × type 0. 1M/1V: only 0x71 differs.
- **In-game test (CPU, 1 lap, 8 riders):** the map loads and runs; result: finished after 59 s (original 57 s). One rider stuck at the start, far from the new parts. All archives byte-identical afterwards.

Open: how the new parts look in the game (texture, visibility per map piece) was not checked by eye. Also open: the texture count limit per stage. `kollision_neu` is for invisible collision only; visible areas belong in `flaechen`.

### 10.25 Track editor: collision of a copy (Weg 2, step 2, editor part, 2026-12-12)

Only copies (`route.basis_original`) get the tool "⛶ Collision". It loads `kollision/level.json`, `level.bin` and `index.json` as a second, see-through map. Colours as in `kollision_kopie.py`, without fog. For the original and for own tracks the button is hidden.
- **Layers:** one tick per `kol_<type>` with colour, name and count, plus "all" / "none". The choice is stored in localStorage `boost-kol-aus`. "Hide track" shows only the collision.
- **Select:** a click selects a triangle, a double-click the whole connected surface (same file + mesh, shared corners), Shift adds. Ray test over its own grid (`raycast(…, {L})`). Only visible layers can be picked. The panel shows type, sub-type, kind, file/mesh/triangle.
- **Remove:** the button or Del puts the ids `[file, mesh, tri]` into `route.kollision_weg`. "Show removed" draws them red; with only removed ones selected the button becomes "Restore". There is also "Restore all". Camera (72/*) can only be viewed.
- **New surfaces:**
  - "+ Surface": click points, Esc ends. The polygon is split into triangles in x/z (ear clipping), the normal points up.
  - "+ Wall": line of points plus a height (Riders units, default 30). Walls are double-sided (`KOL_ZWEISEITIG`).
  - Points land on the collision under the mouse, else on the map.
  - Entry in `route.kollision_neu`: `{typ, untertyp, kind, datei: "71/0", tris}`, plus the editor fields `form`, `punkte`, `hoehe`, which the build ignores.
  - Sub-type and kind = the most common value of that type in the stage's original collision, else 0.
  - Drawable types: road, wall, death plane, off-road, boost, ice. Ramps with direction come later.
  - Points can be dragged, +/− changes the height, Del deletes a point.
- **Undo** as everywhere. Texts DE/EN, hint line `HINTS.kol`.
- **Checked in the test BOOST** (2026-12-12, test copy Metal City, deleted afterwards):
  - 14 layers with the counts from index.json; a double-click selects 12 wall triangles, remove and undo work.
  - Surface (4 points → 2 triangles, normal up) and wall (2 points → 4 triangles) drawn and saved.
  - `kollision_kopie.anwenden` accepted the saved route.json in memory: 71/0 −12 / +6.
  - English checked; for the original the button is hidden.
  - Pictures: `work/berichte/kollision_kopie_*.jpg`.
- **Addendum (track session's answer, 2026-12-12):**
  - Ramps (types 5, 6, 9) get a fixed kind 2 / sub-type 0 (`kolStd`). Floors with normal +y and double-sided walls confirmed.
  - Visible plates, paths and walls belong in "▱ Areas" (`route.flaechen`), models in `route.models`: `build_original_kopie` builds look and collision from them (step 3, `flaechen_kopie.py`). So library models are now allowed in copies (locked only for `route.original`).
  - `kollision_neu` is for invisible collision only; the panel says so.
  - Cut-outs stay locked for copies. Units of a copy: Riders, scale 1.
- **Open:** game test.

### 10.27 Boundary and ramps in a copy, visual check (Weg 2, step 4, 2026-12-12)

Verified:
- **Boundary** (`tools/rand_kopie.py`): the same point fields as our own tracks, `kl`/`kr` = [dx, dz] (free edge point) and `ol`/`or` (edge point deleted). A copy keeps its original walls and only gets NEW invisible walls on pieces next to edited points: type 1, both sides, 15 below to 40 above the points, from the previous to the next remaining edge point (across the lap end). Normal edge point = point ± wl/wr across the course (left = (−tz, 0, tx) as in export_seaside). Old walls in the way are removed with `kollision_weg`. Test: kl at 3 points + or at 1 point → 5 wall pieces (20 triangles).
- **Ramps:** `route.ramps` as for our own tracks. Visible wedge from `export_seaside.rampen_keile` (textures x_rampe_*), collision from `ramp_kickers` (FF → type 5, BF → 6, FLY → 9, always kind 2). Test: FF + BF → 2 triangles each of type 5/6 with kind 2.
- **In-game tests:** boundary walls: a 600-unit test model (wrong unit) blocked Sonic at point 8. So the collision works; the error was in the test setup. **Visual check:** test parts placed in front of the start line (`work/kopie_probe/kopie_01_sicht`), quick start 1-1, rider 1 stands, screenshots via F9 (`work/kopie_probe/spieltest/sicht.py`, images in `…/sicht/`). Ramp, plate, wall and model are visible in the game and sit where they belong.
- **Screenshot from a script:** F9 via `keybd_event` needs the scan code (0x43); without it Dolphin gets nothing. The Dolphin window must be in front. Images go to `work/dolphin_test/ScreenShots/SRXE8P/`. The CPU test run at normal speed hooks unreliably (2 of 3 runs "not hooked"/read error while loading), so for visual checks the quick start with parts in front of the start is better.

Open: the textures of the new parts look grainy at a distance. Whether that is the picture itself or the mip maps (CMPR) is unclear.

### 10.28 Lap change for own tracks (Mementos, slot 7-5, 2026-12-12)

Verified (US REL read, checked in Dolphin):
- **Map fields:** DrawMap07_15 (US 0x8090D1FC, region 7) reads, per map index i, these fields of gsStObj (static 0x80A7D3E8, runtime 0x8060C4A8):
  - +0x4C+4i model
  - +0x58+4i node motion (NGMO)
  - +0x64+4i model copy
  - +0x70+4i material motion (NGMA)
  - +0x7C+4i texture list
- **Source:** GetSet_Map fills i = 0 from group 0x67 and i = 1/2 from the two 0x6C groups (read test on Digital Dimension, `work/mementos_strecke/lesetest.json`). Each of these groups has 4 files: model, texture archive, NGMO, NGMA.
- **One map per camera:** Each camera draws **only one** map: the one whose index is in byte gsStObj+0x88+k.
  - It is 0 at the start. In Digital Dimension a gimmick task changes it (US 0x8090E68C/0x8090E8A4).
  - The lane switch changes nodes 3/4/5 of **map 1** (model +0x50, nodes from model+0x30 in steps of 0x80; bit 0x10 = hidden, +0x70 |= 0x80000000).
  - It also writes two floats into nodes 1/2 (+0x94/+0x114).
  - At the race start lane 1 is visible and the others are hidden.
- **Model format of these maps:**
  - NGIF with 2 data chunks: NGTL (texture names "name.gvr", entry 0x14) before NGOB, NGIF+0x1C = 1. Without NGTL the race does not load: the game hangs after loading and reads invalid pointers.
  - The texture archive has byte 3 = 0 and no flag bytes (our 0xA7 chunk maps have 1 + flag bytes).
  - Nodes as in Digital Dimension: root 0x1C6, parts 0xA001C6 with **portal letters**. With letter 0 nothing is drawn; our parts carry 'B', like the single portal box (`portal_all`).
- **Portal letter with lap switch** (13.12.): `build_layout(..., letter=)` sets all objects to 'B' when `route.rundenwechsel` is on; with 'A' every object stays invisible (portal types are "CBA"). Other tracks byte-identical (checked on Dino). Verified in-game on Mementos 7-5: Shadows (0x1B6C), rings, dash ring and item boxes visible, rings collected, all 6 robot tasks portal 0x42 and moving. A Shadow hit is not yet proven.
  - **Robot hits in code (13.12., verified):**
    - CheckPlayerObjColli triggers the hit, not the robot task. For 0x1B6C: DirectDamage, SetPlayerMotionToSlideA, rider+0xB90 = 0x19, speed +0xAAC times penalty rate. The robot goes to state 7, then 8; during a power attack it is destroyed (0xB).
    - The hit sphere comes from tsColliInfo$1581 (PAL 0x809FA8C8, shared by 0x1B6C/0x1CFC): radius 1.4. CreateColli copies it to colli+0x50.., radius at colli+0x58.
    - That is why Mementos gave no hit: the rider only came within 7.3.
    - Proposed patch ROBOKUGEL: after CreateColli (US 0x809A60A4), on stage 7 with a variant, radius 3.5. gs32Game_StageNo = bss + 0x17928 (PAL verified, US assumed).
    - Built in (patches_us ROBO_CODE) and verified live: offset also right for US (0x8061AA28 = 7), radius 3.5, Shadows hit (state 8, rider speed drop).
- **Implementation:**
  - `tools/rundenwechsel.py` (hook in `export_seaside.export`, only with `route.rundenwechsel` and Digital Dimension as base): 0x67 gets a tiny model (`hauptkarte_ohne`).
  - The first 0x6C gets one model made from the three hulls `spuren/<theme>` as nodes 3/4/5 (lane 1/2/3), plus hidden nodes 1/2. The second 0x6C gets a tiny model.
  - NGMO is copied from Digital Dimension ("pulsewave": node 0 rotated by 180° about x, y and z = no change). NGMA is a zero motion.
  - 0x71 file 1 gets the gates type 12 sub 0/sub 1 (two-sided, 20 below to 60 above the point, width wl/wr + 20) at points `zone.sub0`/`zone.sub1`.
- **Code** (`patches_us`):
  - The map swap can be switched off per slot (`_mapfix_code(keep)`, `build_overclocked.map_keep()` = variant slots in `MAP_REGION_SWAP` whose track has `rundenwechsel`). These slots keep DrawMap07.
  - `MAPIDX`: the init `stw r0,0x88(r5)` (REL 0x8090D700) calls a cave that writes 0x01010101 while a variant is loaded, so every camera draws map 1. The code is only active when `map_keep` is not empty.
  - Switch `build_overclocked.RUNDENWECHSEL_BEREIT`.
- **Play test 7-5** (CPU, test copies in the quick-swap folder, put back byte-identical afterwards):
  - The track loads, and the purple hull is visible during the countdown.
  - After the leader leaves the gate, the lane switches 1 → 2 and the red hull appears.
  - Pictures: `work/mementos_strecke/bilder_lauf3/`.
- **Narrowing down**, if something fails to load again: test archives with only one group replaced (`work/mementos_strecke/bisekt*`). Result here: Digital Dimension itself runs on 7-5 with DrawMap07.

Open:
- ~~Switches 2 → 3 → 1 not seen~~ Retest 16:06 (course spot fixed by the Mementos card): all switches happen, 1 → 2 in lap 1, 2 → 3 in lap 2, 3 → 1 in lap 3. The CPU finishes after 215 s without errors, hulls 40k/20k/20k. Pictures: `work/mementos_strecke/bilder_lauf6/`. The switch waits until no rider is in the zone; stragglers delay it (in lap 3 only at about (893, −21, 314)).
- **Zone at the distortion** (13.12., user: switch came only after the distortion): sub 0 = point 117, sub 1 = point 118. Point 118 is right in front of the distortion ring (ring z 3056–3344, point z 3362). The zone is now only ~500 cm long, instead of the whole cell 115–122. The switch should then come on entering the distortion, as in Digital Dimension (assumed, in-game test open).
  - Test 13.12. (verified): the switch comes at the ring but waits for the last rider. +0x98[i] means "not yet through": init and switch write 0x01010101 (US 0x8090D32C), sub 1 clears the own byte (PAL 0x808589A8), sub 0 sets it. Without sub 0 nothing changes. Proposed patch FARBWECHSEL: redirect US 0x8090D80C (cmplwi r3,0) to a cave that sets r3 = 0 on variants. The lane then switches as soon as the leader passes sub 1; Digital Dimension stays unchanged.
  - Built in (patches_us FARB_CODE) and verified live: switch at the leader at the ring, exactly one step per lap, Digital Dimension 7-1 unchanged.
- In the green lap large black spikes stood in the tunnel (picture 16-07-15): f093_light_glow. The Mementos card rebuilt all hulls without glow and shadow textures (red 19,919, green 19,853, purple 39,989). Play test with them pending, comes with the next build.
- Red and black surfaces show between the purple hull during the countdown. Whether they belong to the hull is unclear.
- A main map with its own look (`hauptkarte_ohne` = false) is not implemented.

### 10.29 Copy of an original track: cut-outs, course line, other slots ("Weg 2", steps 5–7, 2026-12-12)

**Step 5 – cut-outs** (`tools/gno_cut.py`, `tools/ausschnitt_kopie.py`, hooked into `build_original_kopie.bauen` and `flaechen_kopie.dreiecke`)

Confirmed (offline and in game):
- route.json of the copy, field `"ausschnitte"`, same format as for own tracks (box/cylinder, `modus` "entfernen" or "schneiden", `auskleiden`, `boden`, `textur`). Copies use Riders units (scale 1).
- **Map:** Map model triangles inside the cut-out are removed. `gno_cut.entfernen` appends one new display list per changed list behind the NGOB data. Untouched primitives stay raw; changed ones become a triangle list (0x90) with the original vertex bytes. Afterwards pp+4/pp+8, the NGOB size and the NGIF header are set again; the NOF0 bytes stay. Primitive lists shared by several vertex lists are not cut.
- With "schneiden", the remaining pieces are appended again with the original material (gno_append). Untextured materials are skipped.
- **Collision:** 0x71/0x72 triangles inside go to `kollision_weg`, the remaining pieces to `kollision_neu` (same type/subtype/kind).
- **Lining:** added as an area (floor → road, otherwise obstacle).
- **Probe:** box passage through the Metal City wall at z ≈ −80. Map 48266 → 48309 (−122, +157 pieces, +8 lining), collision −6 +17.
- **Cross-check:** A copy without changes is byte-identical to 1/1M/1V.
- **Game (1-1, test archive):** The track loads and the lining is visible in the passage. CPU lap finished after 58 s with 1 crash at the known spot (−47, −88, −264), which also happens with the unchanged copy.

**Step 6 – course line and AI line** (`tools/kurslinie_kopie.py`, hooked into `build_original_kopie.bauen`)

Confirmed (offline and in game):
- **Unchanged:** The copy's route.points equal `import_riders.course_route(original 0xD2)` (every 40 units, half width). Then 0xD2 and 0xDC stay byte-identical.
- **Changed:** Changed stretches are found with difflib; the unchanged neighbours are anchors. The original lines are **warped, not rebuilt**:
  - Every line point (course line with branches, AI line with ideal line and branches) whose nearest route position lies in the stretch moves with it.
  - It keeps the same arc-length fraction on the new route and the same sideways/height offset, turned with the direction.
  - Point and segment counts, flags, params, branches and the end table stay.
  - Only coordinates, length (+0x20), distance (+0x24), header total (+0x18) and, on 0xD2, the half width (+0x08, old + change of the route width) are rewritten.
- **Rules from the originals** (stages 1, 4, 9, each 0xD2/0xDC, no exception):
  - length = point distance.
  - dist = dist + length of the previous segment of the same line.
  - The main line starts at 0.
  - Header +0x18 = sum of the main line.
  - A branch starts with the distance of its start point.
- **First version dropped:** It replaced the stretch by the route points. That removed the AI ideal line; CPU laps took 67–134 s instead of ~50 s.
- **Game (1-1, 2 laps, three changes):** five points moved 8 sideways, one point inserted, one width changed. All finished, laps 44–60 s, crashes only at the known original spot.
- **Not possible:** a change at the first route point (start line). The build stops with a message.

**Step 7 – other slots** (`build_overclocked.built_slots`, switch `KOPIE_FREMDE_STUFE`)

Confirmed:
- Slots X/Y/Z use the stage code of their region (`zielplaetze.stage_of` = region). Portals and visibility are in the archive data, not in per-slot code.
- **Game:** Unchanged Metal City copy on slot 2-1, i.e. under the Splash Canyon stage code. CPU lap 52 s like the original, crash only at the known spot. Start, sky and objects as in Metal City. The minimap in the test was still Splash Canyon's; on X/Y/Z it is drawn from route.json.
- **Rule:** A copy may go on its home slot and on X/Y/Z of any region, not on slot 1/2 of another stage.

Assumed / open:
- Only the pairing Metal City under Splash Canyon code was tested. Stages with their own special code (e.g. region 7 with DrawMap07_15) may behave differently.
- Music and fog of another region were not checked one by one.

### 10.30 BOOST and editor: cut-outs, course line and slots of a copy ("Weg 2", steps 5–7, interface, 2026-12-12)
Counterpart of the build in 10.29 (track session's interface).
- **Cut-outs:** the "Cut-outs" box under "▱ Areas" now works in `kopie_*` too (locked only for `route.original`). The preview `/api/ausschnitt` works on the copy's level.bin, scale 1.
- **Course line:** route points can be dragged, inserted, deleted and widened as usual. The first and the last point (start line) are locked in copies (`startGesperrt`): no dragging, deleting, width or edge points, also not via "to all points". New points only between two points (Ctrl+click or select the point before), not after the last one.
- **Slots:** a copy may go on its home slot and on any slot 3–5 of any region. Slots 1/2 of other stages are refused by `set_slot` and not offered by the interface (`kopieFalsch`, the card's list) or the editor.
- **Checked in the test BOOST:** slot rule against a copy of the slot file and in the interface with intercepted requests; dragging/deleting the start point blocked, a middle point movable; cut-out placed by click, preview cuts 361 triangles. Game test open.
- **Addendum:** in copies the Areas box (`#areaBau`) and the hint bar say that changes come into the game with the quick swap / ISO build, not on "Rebuild" (`updateHint`).
- **Bug fixed (2026-12-12 evening):** after the slot-A change, `dirInfo` called itself instead of searching `DIRS` (endless recursion, "Maximum call stack size exceeded"). So filled slots could no longer be replaced or cleared; free slots worked. The data in musik.json was not affected. Found via `work/protokoll/<date>.jsonl` ("fehler" entries).

### 10.31 External tools: found or chosen, never shipped (2026-12-12)
User decision: "found automatically, or the user chooses the external tool – it is an external tool, we will not build it in." Basis: `work/veroeffentlichung/EINE-DATEI.md` 4a.
- **`boost/werkzeuge.py`:** Dolphin, DolphinTool, ffmpeg, Real-ESRGAN, Edge (Node.js no longer needed since the addendum).
  - Search order as in the report: config → PATH → usual folders (WinGet packages, scoop, chocolatey, Program Files, `extern\realesrgan`) → start menu shortcuts → registry.
  - The result goes into `boost/config.json` under the tool name (`dolphintool`, `ffmpeg` new). A chosen path that still exists stays.
  - BOOST downloads nothing.
- **Jobs:** `start_job` puts the folders of the found tools in front of PATH. So tools that call "ffmpeg" by name find them even when they are not on PATH. `projconf.get("dolphintool"/"ffmpeg")` also works through the environment.
- **Check beforehand** (`werkzeuge_fuer`, `werkzeug_fehler`), message DE/EN instead of a crash (`error` + `error_en`; `api()` in the main window shows the right language):
  - Dolphin: quick start, CPU test run, test drive, ▶ Dolphin.
  - ffmpeg: optional since the addendum, no check beforehand. Without ffmpeg `build_videos` makes a black placeholder title video (`tools/sfd.py` `stub` with `tools/sfd_schwarz.m1v`, track session 2026-12-12). When ffmpeg is found later, the next build adds the real video. `sfd.ffmpeg_pfad()` and `werkzeuge.finden("ffmpeg")` find the same path on this PC.
  - DolphinTool: `musik_spiele` reads config `dolphintool` first, else `importkette.dolphin_tool()`; the message points to the choose button.
  - Real-ESRGAN and Edge are optional: without Real-ESRGAN upscaling runs without AI, without Edge the default browser opens (`open_app`).
- **Addendum 2026-12-14 – ffmpeg no longer listed:** the ISO build needs no ffmpeg. It was confirmed on 13.12. without ffmpeg on PATH (exit 0, `TITLE_G.SFD` byte-identical to the original). `TITLE_G.SFD` stays the original, the other videos are placeholders from `tools/sfd_schwarz.m1v`. So ffmpeg is removed from `WERKZEUGE`, from the search and from `env()`. BOOST no longer shows or searches for it. An existing `ffmpeg` entry in `boost/config.json` does no harm and stays. `sfd.ffmpeg_pfad()` still exists, only for the manual `sfd.py shrink`. Backup `work/umbenennung_sicherung/*_vor_ohne_ffmpeg.*`.
- **Interface:** Library → Project & ROMs → "External tools": per tool ✔/✘, path or message, "Choose tool …" (`POST /api/werkzeug {name}`, tkinter, only the tool's own exe name is accepted) and "Search again" (`{name, suchen:true}`). The status comes with `/api/status` (`werkzeuge`).
- **Exe/repo:** `werkzeuge` is among the own modules in `build_exe.py`, `boost/werkzeuge.py` is in `repo_sync.py`.
- **Node.js dropped (addendum):** The track session ported the ramp computation from `strecke.js` to `tools/export_seaside.py` (`rampen_zu_fahrten`), with identical results for all 102 ramps. BOOST no longer searches or checks for Node; `tools/ramps_to_rides.js` is unused.
- **Checked:** search on this PC (all 6 found; without config 4, Dolphin is in its own folder here), missing tools simulated → DE/EN messages for every Dolphin job, the row in both languages, "Search again". The user's config.json was restored after the test (his BOOST adds the new keys itself at its next start).

### 10.32 AI branches/target speed, Zelda fences/posts, extra collision (2026-12-12)

**AI branches and target speed** (tools/export_seaside.py, `_ki_abzweige`, switch `KI_ABZWEIGE=1`, OFF in the normal build):
- Builds the AI line with sub-lines from route.rail_paths (type 1), fly_paths (type 2) and shortcuts. Joined at the nearest line point ±1, priority 100, weight branch 40 / main 60. Branches farther than 60 from the line or behind a wall are dropped.
- Target speed (+0x0C) before branches/ramps (150), in tight turns from 45° (120), on rails (170).
- Measured 2026-12-12 on 1-5, 6-4, 7-4 (together with stage 2): **clearly worse.** Bianco and Rainbow did not finish; in Bianco the riders circle in branch 8→23 (93 passes, `work/ki_neu/abzweig_nutzung.py`). In City Escape nobody takes the rail any more, one lap too short. Rainbow 27 falls.
- Assumption (not verified): a branch near the lap end/start confuses lap counting; the target speed slows riders where they need momentum. Next tries: no branches at the first/last points, target speed only in turns.

**Stage 2 of the AI line** (`KI_LINIE_NEU="breite=15,innen=0.7"`): a second run did not repeat the first run's gain (City Escape 206 s/13 falls → 268 s/25, without: 263 s/19), within scatter. **User 2026-12-12: leave stage 2 out for now.** The ISO is built without switches.

**Export cache:** the key now includes the switches KI_LINIE_NEU, KI_ABZWEIGE, KI_LINIE_AUS (`build_overclocked.cached_export`).

**Zelda fences and posts** (user 2026-12-12: remove the original fences on Hyrule and Termina fields, riders get stuck; the posts too). A filter in the build, the track folders stay unchanged (`zaun_maske`, `pfosten_maske` in `level_daten`):
- Fence look by material: Hyrule `z_saku_*` (274 triangles), Termina `z_tl_saku_*`, `z_keikoku_saku_*` (177).
- Fence collision: wall triangles (|normal y| < 0.5) whose three corners lie ≤ 4 units (top view) from the fence and inside its height band ±2. Hyrule 375, Termina 195. Banks under a fence stay.
- Posts by shape, not material (z_tl_yuka_* is floor too): connected collision piece ≤ 6 wide, ≥ 0.8 high, centre ≤ 40 from the line, plus the look triangles fully inside its box above its foot. Termina: 5 pillars 5.6 × 45 × 5.6 (224 triangles). Hyrule: none.
- Offline at old stuck spots: Hyrule (−521, 793) from 32 to 2 walls above rider height, Termina (−90, 346) from 48 to 0. Top views in `work/zaeune/`.

**Extra collision** `route.kollision_zusatz` (general, e.g. offroad): list of `{typ, untertyp, kind, tris}`. The triangles are in level units like the map (v/sc, no LIFT); attr = typ<<16 | untertyp. Built for Mementos; not needed there any more, because the shadows are robot objects.

### 10.33 Ramps without Node, dolphintool from the config, ISO 2026-12-12 (track card)
- **Ramps → path rides in Python:** `export_seaside.rampen_zu_fahrten(src, alle=False)` replaces calling `node tools/ramps_to_rides.js`. Ported from `strecke.js`: `rideFromRamp`, `obstacleAfter`, `groundAt` (vertical ray, Möller–Trumbore against all level triangles, numpy), `routeCumul`, `routeAt`, `projectOnRoute`. Only used for tracks without `route.ramp_kickers` (none at the moment).
  - Checked: on 26 tracks all 102 ramps (optional ones too) give exactly the same JSON as node, rounding included (`Math.round` rebuilt as floor(x·10 + 0.5)/10).
  - Pitfall: cross((0, −1, 0), e2) = (−e2z, 0, e2x). With the sign flipped the ground ray finds nothing and every ramp becomes a forced jump.
  - No build step needs Node.js any more. `ramps_to_rides.js`/`strecke.js` stay for the editor.
- **DolphinTool:** `importkette.dolphin_tool()` first takes config/environment `dolphintool` if the file exists. Then as before: next to Dolphin.exe, Program Files, PATH.
- **ffmpeg placeholder:** see 10.31. The placeholders from `tools/sfd_schwarz.m1v` are byte-identical to the ones made with ffmpeg before; the file must go into the package.
- **ISO 2026-12-12, 23:35:** `Sonic Riders Overclocked.iso` (SRXE8P), normal build without AI switches, with the fence/post filter (10.32) and Mementos on 7-5 without shadows. The three changes above came afterwards; they change nothing for the ISO.
- **Careful:** `build_overclocked.py` has no `--help`. Any call other than `--future`/`--schnell`/`--nur` starts the full ISO build.

### 10.34 BOOST.exe as one file, early form (2026-12-13)
For the first laptop test (`work/veroeffentlichung/LAPTOP-TEST.md`) there is no real code/data split yet (EINE-DATEI.md 2a–e). The early form carries the code inside the exe:
- **`build_exe.py`:**
  - `code_zip()` packs the positive list of `repo_sync.py` (`FILES` and `tools/<TOOLS>.py`, own code only, never game data or `config.json`) with a stamp `STAND` into `work/exe_build/code.zip`.
  - The file goes into the exe via `--add-data`.
- **`exe_entry.py`:** At start (not with `--run`), `code.zip` is unpacked from `sys._MEIPASS` next to the exe:
  - Folder without `boost/boost.py` → unpack everything, mark `boost/.aus_exe` with the stamp.
  - Mark older than the exe's stamp → unpack again. Only the code files are replaced, own data stays.
  - BOOST code without a mark (the developer's project) → never touched.
  - After that everything runs as before from `boost/` and `tools/` next to the exe; the 65 ROOT places stay unchanged.
- **Drawback:** The files lie visibly next to the exe. Own changes to them in an unpacked folder are overwritten by the next exe version.
- **Checked** with a simulated `_MEIPASS`: new folder (158 files), older mark (renewed), same stamp (untouched), developer folder without mark (untouched). No game or audio files in the package, 1.3 MB. The community session builds the exe itself.

### 10.35 Check tool "drivable without collision", CPU full test 2026-12-13 (track card)
- Cause: Dino Dino Jungle's wide bridge had floor in level.bin but none in the game: `export_seaside.build_collision` keeps floor only in the corridor around the course line (sideways ≤ width + 3, height ±40; with `kollision_original` the whole triangle height). Floor away from the line is dropped unless it lies along `shortcuts`/`forks`/ring chains; whoever gets there through a wall gap falls through.
- `tools/kollision_luecken.py [slot|folder …]` (no argument: every used slot, ~1.5 min, offline, read-only): compares level.bin with `spielkollision.bin` (written by every export). Candidates: collision floor (flags 2/4/16 clear, ny ≥ 0.25) and, with `kollision_original`, flat look (ny ≥ 0.85, triangle ≤ 2500 u²). Missing = no game floor within ±3 at ≥ 3 of 4 samples (look ±10, and not in the level's own collision floor either); surfaces below the line with game floor up to 30 above count as covered (Baukasten roads float ~5 over their ground plane).
- Reachable = at most 40 beside the corridor edge, 25 below to 6 above the line, and the straight way from the line (1.5 / 4 above the road) crosses no game wall; inside the road only at road height (±3). Reachable spreads over shared corners to adjacent missing collision floor (window −60…+30 to the line, up to 150 beside the corridor – bridges, ramps); look only in the narrow window.
- Output `work/kollision_luecken/`: `<folder>.png` (look grey, game floor green, walls blue, line red with point numbers, red = reachable, orange = missing but out of reach), `<folder>.json` (spots L1… with course point, centre, area, kind), `liste.md`, `gesamt.json`.
- Real openings without a wall (a shortcut's branch-off, `luecken_fahrten` on Bianco/Termina) show up rightly: the terrain behind them has no collision.
- Full test 2026-12-13 (normal build, all 24 slots): not finished Delfino 3-4 (stair risers made walls at P61, see `work/gesamttest_1213/delfino_befund.md`) and Rooftop 8-5. Error list with course points, images and column "drivable without collision": `work/gesamttest_1213/Fehlerliste.md` (script `fehlerliste.py` next to it).

### 10.36 ISO fingerprint button and music assignment (laptop test, 2026-12-13)
- **"ISO fingerprint"** under Build & extras → Patch & test:
  - Job `iso_fingerabdruck`. It runs `tools/iso_fingerabdruck.py liste <out_us> -o <ISO name>.fingerabdruck.json`; the list lies next to the ISO.
  - Without a built ISO a DE/EN message appears.
  - Checked: 1937 files listed. The test list was deleted again.
- **Music assignment** (user: "Ja, soll sie."), in the Music editor at the top "Save music assignment" / "Load music assignment …":
  - `musik_rezept.belegung()` makes every slot of musik.json, with the same rules as B4: game songs as a reference with the cut, own and SR Future songs by name only.
  - Format `boost-musikbelegung` version 1, with `plaetze {key: [entries]}` and `musik_spiele`.
  - It is saved to `bauanleitungen/Musikbelegung.json`, so the file travels to the laptop with the recipes. Then `scan` runs; on a finding the file is deleted.
  - Loading: `belegung_pruefen` (positive list) → `belegung_einspielen` writes only to `rezept_offen.json` (`herkunft: "belegung"`). Slots that already have the same song are skipped. musik.json is never written.
  - Endpoints: `POST /api/musik/belegung/export` and `/import`, with `musikordner` for test copies.
  - Checked with copies: 193 songs on 43 slots saved, `scan` clean. Loaded into an empty music folder: 193 noted, 63 of them can be made from own discs at once. Loaded into a copy of the real assignment: 0 noted. Foreign and broken files are refused. All in DE and EN. The user's musik.json and lieder.json are unchanged.

### 10.37 Robots 0x1CFC on stage 7: fields moved (Mementos card/track card, 2026-12-13)
- The robots (0x1CFC ColdEggRobo) keep model / texture pointers in fixed gsStObj fields (+0x9C..+0xB0). On stage 7 (Digital Dimension) DrawMap07_15_Task writes a counter to +0x9C and group 0x2B05 writes +0xA0..+0xB4. The robot then reads a counter as a model pointer and the race hangs while loading.
- `patches_us.COLDROBO_WORDS`: 12 word patches in _Main.rel (static addresses, no relocations, old words checked). SetArchiveBinary, ObjectColdEggRobo_Task, iOnlyViewDraw… and iMutiViewDraw… now use +0x124/128/12C/130/16C/170. Otherwise only groups 0x3117/0x3124 use these fields, and they are not race stages. Always on (`rel["coldrobo"]`).
- Test 2026-12-13 (quick-swap folder, restored byte-identical afterwards, `work/roboter_patch_1213/probe.log`): the Mementos test copy with 6 × 0x1CFC loads and finishes. Oasis 5-3 and Ice Factory 3-2 still run.


### 10.38 Recipe build path, Dino forks, check tool B2/B3, build time/HD (track card, 2026-12-13)
- **Build path** (`tools/bauweg.py`): `build_mkdd`, `build_set2`, `build_set3`, `build_import` and `karte_aus_spiel` have `bauen(name, ziel_ordner=None, eingaben_ordner=None)` and on the command line `--ziel`/`--eingaben` (only with exactly one name). Course outline files now live in the track folder (`verlauf_linie.json`/`verlauf.json`, they take precedence over `work/verlauf_vorschlaege`). Test: `work/rezept_import/bauweg_probe.py` (bit-identical for DK, Termina, Windfall, Rainbow).
- **Editor fields on rebuild**: `editor_schutz.BEHALTEN` (`boden_flicken`, `ausschnitte`, `auto_waende`, `kollision_aus_optik`, `forks`) is carried over from the old route.json. The key order of the old file is kept, so a rebuild without changes writes the same file. Before this, `boden_flicken` was lost on every rebuild.
- **Aligning** (`work/rezept_import/angleichen_import.py`, compares triangle by triangle ignoring wedges, backup `work/umbenennung_sicherung/angleichen_import_1213`): Mushroom Bridge, Rainbow, Cloud City, Sand Hill, plus Gerudo (−24), Hyrule (−36) and Rooftop (−6 old ramp wedges). Mushroom Gorge is still open: today's rebuild writes 2005 collision floor triangles differently than on 2026-12-09.
- **Rebuild**: Toad's and City Escape taken over. Bianco reset, because the rebuild lowers the line at P108–110 by up to 60 (to be clarified first).
- **Forks with `"offen": "enden"`** (route.forks, export_seaside): the corridor wall opens only at the first and last two segments of the fork, not where it runs beside the line. Without the key nothing changes. Dino Dino Jungle has three forks: wide bridge P54→P69, wide arc P50→P59, bridge foot P50→P55 (centre lines taken from the collision, `work/dino_bruecke/abzweig3.py`, `bogen2.py`). Result: check tool 4-4 down from 11 spots/32694 u² to 3/1358. CPU test on a test copy: finished, 1× stuck (full test before: 5 errors).
- Note for tests: lap tracks must be exported with `export(..., loop=True)` like `build_overclocked.build_rides`. Without loop you get a section course, and the riders stand still at the start.
- **Check tool B2** (`tools/kollision_luecken.py`, columns in `liste.md`, keys `zaeune`/`kanten`/`unter_modell` in `<ordner>.json`):
  - orange = visible upright part (0.8–15 high, foot within ±6 of the line height, from 2 inside the edge up to width + 40, no plants) with no game wall within 3;
  - yellow = drop edge (game floor ends, nothing within 10 below beyond it, no wall in between);
  - violet = visible floor more than 1.5 above the game floor (at least 3 of 9 samples across).
  - Missing floor that cannot be reached is now light pink.
- **B3 `route.auto_waende`**: `python tools/kollision_luecken.py --setzen <ordner>`. An entry is `{"id", "art": "zaun"|"absturz", "a", "b" (route units), "unten", "oben" (Riders), "punkt", "aus"}`. Left open: forks/shortcuts, ramps (25), spots that would cross the line, and spots that already have a wall (2). Inside the corridor only as a hint (`aus: true`, `hinweis`). Entries the user switched off are kept when proposals are set again. Hyrule and Termina are blocked until the list is agreed. The export adds the walls as invisible, double-sided wall collision.
- **build_original_kopie** with `--ziel <dir>` (bauen/pruefen) and absolute folders. Run over all 16 stages (`work/kopie_16/`): every copy created fresh is byte-identical to the original. From the editor state Metal City is rebuilt (rails), the other 15 stay unchanged.
- **Build time/HD**: minimaps take 0.6 s per slot without HD, the 8× HD images 101 s per slot (before, together 2297 s = 38 min of ~61 min). `build_overclocked.py --hd` creates HD textures and 8× minimaps (BOOST checkbox `hd_texturen`). Without the switch the log says „HD-Texturen nicht erzeugt“. Cache `work/us/minimap/cache` (key from line, widths, original TE and minimap.py). At the end the build prints „Bauzeit: … | gesamt N s“.
- **Redirecting the ISO output**: environment variable `OC_OUT_ISO` (US only), e.g. for the 2× build check, so the user's ISO is not overwritten.
- **MKDD source**: the four MKDD tracks and all 31 MKDD music references are byte-identical to the plain disc „Mario Kart Double Dash.iso“ (GM4P01, 323 files). The mod „Double Dash Extended“ only adds Cours0–2, music and menus; Course/ is unchanged.


- **B4 City in the Sky** (`build_set3`, key `boden_unverkleinert`): no collision layer is missing. The collision is exactly the unreduced look. The look reduction (vertex clustering, target 70,000 triangles) had merged floor, moss and gate corners into sloped faces up to 6 above the game floor (P7–9, P91–97). Now everything in the corridor (width + 40, 20 below to 15 above the line, heights from the last route.json) stays unreduced, and merged floor pieces there are dropped. Violet spots 17 → 9; the rest are real upper surfaces with collision. CPU 6-5: finished in 277 s instead of 310 s, fewer falls. Taken over, backup `work/umbenennung_sicherung/b4_wolken_1213`.
- **B5** `python tools/kollision_luecken.py --linie <ordner> [--probe]`: lifts line points on to a visible surface with game collision (1.5–8 above the current floor, at the centre and ≥ 3 of 5 samples). Raise only; ramps (25), rides/rails (8), jumps and slopes (no bigger step to a neighbour) are left alone. City in the Sky: P2 +1.9, P47 +4.1, P60 +2.5, P143 +4.0.
- **Trap in tests**: the export recognises tracks in `KI_LINIE_ALT` by folder name. A test in a folder with another name gets a different AI line (City in the Sky: all riders stuck at P132). Always name test folders like the track folder.
- Single runs of `kollision_luecken.py <platz>` only update their rows in `liste.md`/`gesamt.json`.
- **Independent of the folder name** (2026-12-13): `route.ki_linie = "kurslinie"` replaces the name list `KI_LINIE_ALT` (set on Mushroom Bridge and City in the Sky). `route.zaeune_entfernen = [material prefixes]` replaces `ZAUN_MATERIAL` for fences and posts and blocks B3. `editor_schutz.BEHALTEN` keeps both fields through rebuilds. The name lists stay only as a fallback. Test: City in the Sky exported from a folder with another name is byte-identical.
- `kollision_luecken.py` does not count walls from `route.auto_waende` that the export already wrote into `spielkollision.bin` as "wall present". Before, proposing again gave only 12 instead of 27 walls; that was not caused by the folder name.
- Dino P48 (user line) raised from y 142 to 165.4 (floor height), approved by the user: CPU 4-4 with 27 auto walls finished in 229 s without errors.

- **B3 for the other tracks** (2026-12-13, `work/b3_rest/`): auto walls set in Sunset new, Moonlit, Mystic, Storm, Data Highway, SEGA mix, DK, Mushroom Bridge, Rainbow, City Escape, Windfall, Toad's and Cloud City; backup `work/umbenennung_sicherung/b3_rest_1213`. Not set: Oasis (all 74 "fences" are start-area decoration), Bianco (old state), Toxic/Rooftop/Delfino (user, list only), Mementos (Mementos card, list only), Hyrule/Termina (0 walls). CPU 1 lap each: 11 slots as before. City Escape and SEGA mix were wrongly exported with `loop=True` in that run (section tracks!) and must be run again.
- **Trap**: export tracks with `route.abschnitte` without `loop` (like `build_overclocked`), otherwise the riders get stuck at the start.
- **Hyrule/Termina** now have `zaeune_entfernen` in route.json (user approval). Export from renamed folders is byte-identical to the name fallback.
- **Mementos shadows** (test 2026-12-13): the objects are created and have a model but stay invisible with the lap switch. `gsaObjPortalType` = "CBA", the objects have 'A'. With `gpsObjPortal = 0` (live) objects, rings and boxes appear, so the portal check is the cause.
- **Portal letter with lap switch** (2026-12-13): `build_layout(..., letter=)` sets every object to 'B' (`rundenwechsel.BUCHSTABE`) when `route.rundenwechsel` is set. With 'A' all objects stay invisible there, because the portal types are "CBA". Other tracks are byte-identical (checked with Dino).
- **Mushroom Gorge (2026-12-13)**: P50–63 right floor edge next to trick ramp P55 open. 14 hand walls in `route.auto_waende` (`work/b3_rest/kantenwand.py`, backup `pilzschlucht_route_vor_kantenwand.json`) fix all 17 crashes there. At P92–P119 the game floor has many thin cracks; patches (`risse_raster.py` + `risse_flicken.py` → `boden_flicken`) close them offline but brought no gain in the CPU run. Remaining crashes: riders sink through solid floor at P91 (lateral −16…−18) right after turbulence (0x10 → 7). Cause open. Toad's P78 also hangs in turbulence (0x10, speed 0).
- **City Escape / SEGA mix with B3 walls** (correctly exported without `loop`): finished. City Escape no worse than before (hotspot P273: 17 instead of 29), SEGA mix error-free except "lap short" (section end).
- **Mementos with 'B'**: shadows, rings and boxes are visible, the tasks have portal 0x42.

- **ROBOKUGEL** (2026-12-13, `tools/patches_us.py`, backup `patches_us_vor_robokugel.py`): the robots' hit sphere (0x1B6C/0x1CFC, colli+0x58) has radius 1.4, riders practically never touch it. A cave at `MOD_SECTION + 0x3E80` (22 words, call instead of `stw r3,0x24(r29)` at US 0x809A60A4) sets radius 3.5 on stage 7 variants (`gs32Game_StageNo` = bss + 0x17928, live 0x8061AA28 = 7). Originals (VAR_VARIANT 0) and other stages keep 1.4. Live check on 7-5, read only: all 6 robots at 3.5, two hits (robot state 8, then 9, rider speed 0.65 → 0.45). Rider +0xB90 never showed 0x19. Not checked live on originals. Always on, like EGGROBO.

- **FARBWECHSEL** (2026-12-13, `tools/patches_us.py`, backup `patches_us_vor_farbwechsel.py`): DrawMap07_15 switches the lane (gsStObj+0x90 +1) only when +0x94 is set (leader passed sub 1) AND every +0x98[i] = 0 (all riders through). Sub 0 sets the rider's byte to 1, sub 1 to 0, init and switch set all to 1. A cave at `MOD_SECTION + 0x3EE0` (7 words, instead of `cmplwi r3,0` at US 0x8090D80C) sets r3 = 0 on variants, so the lane switches at the leader. Checked live, patch only temporarily in work/schnell: Mementos 7-5 switches in both laps the moment the leader passes z 168 (lap 2 despite a straggler 150 behind), exactly one step per lap (1 → 2 → 3). Counter-check Digital Dimension 7-1 with the patch: still waits for the last rider (+0x94 at 10.4 s, switch at 16.0 s).

- **P5R in spiele.py** (2026-12-13, backup `spiele_vor_p5r.py`): entry `p5r` (PC, Steam, folder `_p5r`). erkennen(): game folder with `CPK/BASE.CPK` and `P5R.exe`. Version: buildid from `steamapps/appmanifest_1687950.acf` (two levels above the game folder), tested 15515071. A mismatch or a missing manifest only warns; the SHA-1 check in `p5r.py einlesen` decides. einlesen(): `p5r.py einlesen <quelle>`, then the library catalogue.
- **Build-call check over all 16** (2026-12-13 evening, `work/rezept_import/bauweg_alle.sh`, log `bauweg_alle.log`, differences via `bauweg_diff.py`): all 16 import tracks build via `bauen(name, ziel)` into a foreign folder, the track folder stays untouched every time. Bit-identical (level.bin, level.json, route.json): DK, Mushroom Bridge, Rainbow, Hyrule, Termina, City Escape, Rooftop, Gerudo, Windfall, Toad's. Different because of content state, not the call: Dino and Bianco (rebuild pending), City in the Sky (B5 points; the build re-places auto ramps/objects), Sand Hill and Pilzschlucht (only auto ramps in route.json; Pilzschlucht also level.json ranges), Delfino (only level.json materials, user track).
- **P5R end to end** (2026-12-13): `spiele.py einlesen <P5R folder>` = 1/2 `p5r.py einlesen`, 2/2 `build_mementos.py --bibliothek`, then the catalogue; 427 s into an empty library (`strecken/_p5r` moved away first, restored byte-identical, catalogue rebuilt). Result 114 files, 113 bit-identical with the previous state, `index.json` differs. No longer produced: the old parts `mementos_f090_*/f091_*`, `schatten_kurz` and 38 unused textures in `mementos_kurs_*/tex` (not named in any level.json).

- **nachschritte.json duplicated** (2026-12-13, reported by the Mementos card): build_mkdd/build_set2/build_set3 never call `bake()` and never reset the list. Every rebuild appended `add_editor_models`/`sky_png` again (Mementos 20×, many set 2/3 tracks 9–10× sky_png). Now `rezept.neu(out)` right after `write_level_np`. Probe Sand Hill: exactly 1× add_editor_models + 1× sky_png, level.bin unchanged. Backup `work/umbenennung_sicherung/nachschritte_doppelt_1213`. Existing files in the track folders become clean on the next rebuild.
- **export_original with a target** (2026-12-13, reported by the BOOST card, backups `export_original_vor_ziel.py`, `build_original_kopie_vor_ziel.py`): `export_original.export(src, archive, stage, ziel=None)` writes the archives to `ziel` (default still work/us/stages). `build_original_kopie.bauen` now passes `ziel` on for edited copies too (before, an edited copy always wrote to work/us/stages). Probe: test copy of Metal City (rails changed) → 1/1M/1V in the target folder, work/us/stages untouched. Trap: `kollision_kopie.ebene` prints `os.path.relpath(…, ROOT)` and fails when the test folder is on another drive; so create test folders on E:.
- **Rebuild 2026-12-13 evening** (backups `work/umbenennung_sicherung/neubau_1213_*`, CPU comparison `work/neubau_1213/cpu.log` vs `cpu_alt.log`, 2 laps each):
  - Dino Dino Jungle 4-4 rebuilt and adopted: new 156 s, no errors (old 157 s, no errors). Only P48 −6 and object heights. The build call is now bit-identical.
  - Mushroom Gorge 4-5 not adopted: the rebuild drives worse (182 s, 4 falls, 3 below the floor; old 161 s, 1/1). Still open: the collision floor comes out differently today than on 12-09.
  - City in the Sky 6-5 adopted and put back again: the rebuild lowers P49–52 by up to 900 route units (≈ 50 Riders) and undoes the B5 lift at P47. A second build differs again, so there is no fixed point: `boden_unverkleinert` protects the corridor with the heights of the last route.json (`y_schutz`), and the new heights come from that corridor. Solve this first, then rebuild.
- **City in the Sky, attempt "keep editor heights"** (2026-12-13, discarded, file `build_set3_eigene_hoehen_verworfen.py`): with `eigen("points")` build_set3 still overwrites the heights from `fahrprofil`/`runden` (line ~886). Keeping the editor heights instead gives a fixed point at once, but: Wolken does not finish in the CPU run (14× far off, 11 falls), and City Escape (also `eigen`) is no longer bit-identical. So the line heights must match the built geometry. Do not force the fixed point via the heights but via `y_schutz` (a corridor with fixed heights instead of the last ones). Check script `work/rezept_import/fixpunkt.py`.
- **Progress during the ISO build** (2026-12-13, laptop finding 5, backups `build_overclocked_vor_fortschritt.py`, `minimap_vor_fortschritt.py`): `build_overclocked.py` reports numbered steps via `fortschritt.Schritte`, e.g. "ISO bauen – Schritt 3/7 (28 %): Strecken exportieren …". The steps are minimaps, banner and music, export tracks, game code, videos, menu, write ISO or "files into the quick folder", with `--hd` an 8th step HD textures. At the end it prints "ISO bauen – fertig (100 %)". Long steps print "… <step> läuft noch (2:30 min)" every 15 s. Inside the steps, "Strecken exportieren: 5 / 24 Plätze (20 %) · noch etwa … · jetzt 3-4 Delfino" and "Minikarten: n / 24 Plätze" count along (every line with `--hd`, otherwise at most every 3 s). The outputs "built …", "schnell …" and "Bauzeit: …" are unchanged. Checked with a dry run of all three kinds (ISO, `--schnell`, `--hd`) in which every heavy step was replaced by a stand-in, and with `minimap.build()` without HD. No real ISO build.

- **P5R from the Xbox app / Microsoft Store** (2026-12-13, backup `spiele_vor_p5r_xbox.py`): `spiele._p5r_ordner()` finds the game folder (P5R.exe + CPK/BASE.CPK), also one level higher (`…\XboxGames\Persona 5 Royal` → `Content`). Hint and platform ("PC, Steam/Xbox-App") extended in DE/EN. Without a Steam manifest there is only a note. Probe with `P5R_LIB=<test folder>` from `D:\XboxGames\Persona 5 Royal`: 45 files checked, 113 library files, 112 of them bit-identical with `strecken/_p5r`, only `index.json` differs.

- **Bridge band without wedge gaps** (2026-12-13 evening, `tools/build_mkdd.py` `bruecken_band`, backup `build_mkdd_vor_bandkeile.py`): the invisible band over floorless stretches had one across direction per segment, leaving wedge gaps up to 5 units on the outside of curves. Riders arrived 0.5–2.5 below the floor after turbulence (0x10 → 7) and fell through: the cause of the "cracks" and of the "sinking after turbulence" at Mushroom Gorge P92–P119. Now the across direction is per point (mean of both neighbouring segments), neighbours share their edge. Gorge floorless samples P92–P120: 255 of 4592 → 0. CPU Gorge 2 laps: 158 s and 154 s without falls (before 160–187 s with 1–4 falls). The band is used by DK (6 points), Gorge (32), Rainbow (2), Toad's (9). Gorge and Toad's rebuilt and adopted (backups `pilzschlucht_vor_band_1213`, `toads_fabrik_vor_band_1213`), build call bit-identical. DK and Rainbow are postponed until after the release and therefore currently not bit-identical. Discarded (copies only): raising the course line, a catch floor below the floor (`work/b3_rest/auffangboden.py`), edge walls.
- **Gorge rebuild stable** (2026-12-13): the build re-placed automatic ramps and objects every time (fly ramp P40 moved ~3). `route.auto_stempel` ramps/objects = "eigen"; the rebuild is the same since. Backup `pilzschlucht_vor_neubau_1213`.
- **Fence walls across the road** (2026-12-13, `build_mkdd.zaun_waende`, backup `build_mkdd_vor_zaun_quer.py`): Toad's P78: the upright face of a floor step (top 21.5, bottom 16) became a fence wall from 3 below to 5 above it, right across the road; riders hung on it. Faces across the driving direction (|cos| < 0.5) within 0.8 × half width of the line are now skipped. Affects Bridge (180 triangles fewer), Dino (396), Toad's (140), Gorge (310). 3-lap CPU comparison running; only adopted where it drives at least as well.
- **CPU and grind rails** (2026-12-13, Toxic question): in 316 CPU runs since 2026-12-09 the CPU grinded (state 0x12) only on copies of Metal City, only speed types (Jet, Amy), never on an own track. In the originals (stages 1, 2, 3, 5 read) every rail has its own branch of the AI line 0xDC over the rail start and along the rail, with type 1 in the upper word of the flags (0x10000, on the rail 0x10001/0x10004/0x10104); 0x2xxxx and 0x4xxxx are other branch kinds. Our export writes only the main line (flags 0x80). Assumed: a type-1 branch over the rail start is the condition. Not tried on its own yet (KI_ABZWEIGE of 2026-12-12 mixed fly/shortcut/path-ride branches).
- **Toxic: corner cutting** (2026-12-13): mean offset towards the inside of bends against the course line: 2026-12-09 morning +9 (course line as AI line), since 2026-12-09 evening +3.8 … +5.4, unchanged until 2026-12-13 (original lines lie 3–7 inside). `build_ai_line` has been the same since 2026-12-10 morning; everything later is switches (off).
- **Toxic: rebuild drops editor edges** (2026-12-13 17:00): "Neu bauen" runs `build_toxic.py`, which rewrites `route.json` without editor protection. The user's edge points were lost (P88–90 ol/kl, P189–194 kl/ol); the corridor wall folded across the road at P193/194 and all 8 riders circled there in the CPU run (3 laps). Source to restore: `.versionen/20261213-164354_route.json`. Decision with the user (user track).
- **TITLE_G.SFD unchanged** (2026-12-13, user: an oversized ISO is fine, backup `build_overclocked_vor_title_original.py`): `VIDEOS["TITLE_G.SFD"] = ("original",)`, `build_videos` takes `extracted_us/files/TITLE_G.SFD` directly. The ISO build calls neither ffmpeg nor `sfd.shrink` (checked with a stub). The other videos stay `sfd.stub` placeholders (no ffmpeg).
- **cpu_testlauf stores test drives in strecken/<folder>/testfahrten**, also for probes on copies (folder name). For user tracks take the probe drive out afterwards (Toxic 2026-12-13 → `work/umbenennung_sicherung/toxic_probe_testfahrt_1213`).

- **Baukasten build scripts protect route.json** (2026-12-13, `tools/editor_schutz.py` `baukasten_vorher`/`baukasten_nachher`, called in `design_tracks.write_track` and before the `json.dump` of build_data/moonlit/mystic/oasis/sega/storm/sunset_neu/toxic, backups `work/umbenennung_sicherung/baukasten_schutz_1213/`): an existing route.json wins on "Neu bauen". Only script values (`scale`, `units`, `entwurf`, `ramp_kickers`, `uv_scroll`) and new keys are written. Regenerate on purpose: `auto_stempel[field] = "neu"` or `BAU_NEU=field,field`. A copy goes to `work/bau_sicherung/<folder>/` before every build. Checked with Toxic data (17:00 + 16:43 → 16:43) and build_mystic (editor changes kept, level.bin equal with/without protection).
- **Update item after the release: CPU on grind rails** (user 2026-12-13: not an error, after the release): one type-1 branch per rail in the AI line 0xDC (see "CPU and grind rails").

- **Air station in a tight bend traps the CPU** (2026-12-13, Toxic P88): an air station (0x82A) on the inside of a hairpin, 16 beside the line, held one rider for up to 100 s in all 10 CPU runs since 2026-12-09 (state 0, position fixed, no wall). Put air stations on straights only; build_toxic places them at 12/45/70 % of the lap without a bend check (update item). Toxic itself: the fix is the user's (move/delete the object).

- **Fence step rule only where listed** (2026-12-13, `build_mkdd.zaun_waende(stufen=)`, route field `zaun_stufen`, in `editor_schutz.BEHALTEN`): an upright face across the road with floor at its top on one side and at its bottom on the other is a step, not a fence wall. Applied everywhere it changed 4 release tracks, and 2×3 CPU laps per version showed more scatter than effect (Gorge P26 new hangs). So only at course points in `zaun_stufen`; set only for Toad's [78, 79] (6 triangles removed, P78 hang gone).

- **Windfall downhill without stair surface** (2026-12-13): `glatt` only [[8,9]] (uphill). Over the downhill stairs [13,14] the surface hovered 1–2 above the steeper original collision at the top; riders rolled under it and fell through (steps below removed). Soft run-in at the surface start tried: worse, dropped. Without the surface P110–125 in 0/2 runs.
- **Mushroom Bridge: `rampen_aus` and `kollision_weg`** (2026-12-13, `set2_extras.ausstatten(rampen_aus=)`, `build_mkdd`, both in `editor_schutz.BEHALTEN`): `rampen_aus: ["trick2"]` leaves out one generated ramp (trick2 at P91 sat in a long bend, landing outside the fence, dead end P99 in 9/9 runs → 0/4). `kollision_weg: [{"punkte": [[x,z],…], "unten", "oben" (level units), "nur_oben", "waende_weg"}]` removes source collision triangles with all corners in the outline; `nur_oben` only layers > 0.6 above the floor below, `waende_weg` the finished walls in the outline. P66–71: invisible hollow box (layers +1.2/+4, side walls) → 0/2. Same double floors at P5–17, P30–66, P114, P142 (P49/50 occasional). Error rate per spot: `python work/b3_rest/fehlerrate.py <folder> [from]`.

- **CPU problem spots Dino, Gorge, Toad's, Bridge** (2026-12-13, 3–4 runs of 3 laps after each): Dino P125–137: gully between the upper and lower lane of the hairpin, CPUs fell in and could not get out → east wall of the gully removed (`kollision_weg` with `nur_waende`: only finished walls, no source collision), the gully becomes an exit. A wall at the gully mouth helped only partly, a second one at the west edge made it worse (CPUs stuck to it). Gorge P44: fence on the inside of the bend 35 to the right, the CPU band (max(wl,wr)=84) reached past it → `wr` at P38–48 set to fence distance −3 (points then count as editor work). Narrower at P49–51 pushed the CPUs left into the known drop P52–54 → old width there. Gorge P26: cross walls from fence detection (step edges `mk_hasi` left of the road) → `kollision_weg` with `waende_weg` and new `normale: [x,z]` (only walls facing that way ±30°, side rails stay). Toad's P92–95: `trick2` launches onto an upper level 17 above the road → `rampen_aus`. Bridge P49/50: second strip +1/+4 left of P29–50 → second `kollision_weg` entry (height range must cover the 122→77 descent).

### 10.39a Original ramps/panels, sky stage, Toxic station, Bridge median (track card, 2026-12-13 evening)

- **Original ramps (confirmed):** `import_quelle.json` `"original": ["panels","rampen"]`, `"sky_stage": n` (passed on by build_import). `build_mkdd.original_teile` reads the KCL flags (type `&0x1F`: 0x07 boost ramp, bit 0x2000 trickable → ramp; 0x06 → boost panel). `orig_rampen_fertig`: kicker = the last 12 units before the take-off edge, `"original": true` → no visible wedge (`export_seaside.rampen_keile` skips it, `set2_extras` does not re-measure). Panels are appended after `schutz.abschliessen` and restamped (otherwise `objects` would turn "eigen" on the next build).
- **Triggering (confirmed by CPU measurement):** state 7 = plain fall off the edge, **8 = FF ramp jump**, **9 = BF ramp jump**. A kicker flush on the slope (height 0, lift 0.15 or 1.0) triggers only partly or not at all; with an invisible wedge of height 2.5: Toad's orig1 58/62, orig2 69/69. The trickable area Toad's P113–116 does not trigger (the floor continues flat). Tool `work/b3_rest/rampen_sprung.py`.
- **Sky:** build_mkdd sets `route.sky_stage` from import_quelle, and `sky_png` uses that stage. Toad's (region 3 = Egg Factory without a sky → red) now uses stage 2 (day sky).
- **Toxic station:** only `route.json` was changed (object 130 moved to P84.5). `rezept.abspielen` alone drops the nachschritte; moving an object needs no rebuild.
- **Bridge median (confirmed):** the "hollow box" at P70 and the strip P29–50 are the visible curb median (mk_mh_akakame_brock, 1.3–2 high, walls at lateral −6/−11). `kollision_weg` with `waende_weg` made it drive-through (user: NPCs drive through fences). Attempts: walls 9 high with gaps sealed → hangs P70/71; curb walls 1.4 → riders drive over; 3 high with caps → hangs P65/66 4/4; 2.5 without caps → P66 1/4, P17 2/4; narrow wl → hangs P64 or P58/59, because a separate lane lies to the left. Decision open.
- New kollision_weg fields: `nur_waende`, `normale` [x,z].

- **Addendum 13/14 Dec (confirmed):** Bridge v4 + second invisible wall P5–19 adopted (boosting riders slipped through the original wall at +0.3). Toad's: `optik_aus_kollision` makes collision floors without visuals (MKWii conveyors 0x15, presses 0x0C) visible, adopted. `himmel_kuppel` (sky dome as part of the map) does not help in region 3: the fog paints everything far away brown, only near dome parts are blue. Invisible walls do not stop airborne riders (orig4 catch wall failed); orig4 stays without trigger.

### 10.39 HD box and editor layer "Auto walls" (BOOST card, 2026-12-13)
- **HD box**: Build & Extras → Patch & Test has "Make HD textures for Dolphin" (default off, hint DE/EN: Dolphin only, ~40 min more per build). The state is stored in `boost/config.json` as `hd_texturen`, set via `POST /api/hd {an}`. `start_job` appends `--hd` to `build_us`, `build_future`, `schnell_us` and `schnell_future`, and adds "+ HD" to the job title. Other jobs are unchanged.
- **Editor tab "┃ Auto walls"** (track editor, layer `autowaende` under ◧ Layers):
  - draws `route.auto_waende` as a vertical face from a to b, height `oben` × scale: orange = fence, yellow = drop edge, grey dashed = off, violet dotted = hint inside the corridor (never built).
  - A click on the wall (foot or top edge, 10 px) toggles `aus` and marks the track as changed (save, Ctrl+Z). Hovering highlights the wall and shows its state, kind and course point. Hints cannot be toggled.
  - The "Propose again" button saves first, then runs the job `auto_waende` (`tools/kollision_luecken.py --setzen <folder>`) and reloads the track. Switched-off walls stay off.
  - The tool refuses Hyrule and Termina, and the editor then shows "not yet for this track …". The button is disabled for original tracks and outside BOOST.
  - It only takes effect after "Rebuild", because the export adds the walls.
- Tested on a copy of Dino Dino Jungle: 27 on / 15 hints shown, click off/on, a switched-off wall stayed off after "Propose again", EN texts, Hyrule lock, unknown track → error. The copy and the config are reset.
- Noticed during the test: `--setzen` on the copy (`test_autowaende_dino`) gave 12 instead of 27 proposals (0 fence). Cause (track card): the tool counted the already exported auto walls in spielkollision.bin as existing walls. Fixed with `_ohne_auto_waende`. The new route fields `ki_linie` and `zaeune_entfernen` are kept unchanged by the editor's save and by recipes; only keys starting with "_" are dropped.
- **Progress during "Convert ROM"** (laptop test, run 1): `tools/import_riders.py` prints "Strecke n/16: name …" and the sub-steps game files, models, terrain/textures, course line/objects/rails, sky and preview picture, all flushed. Here a track takes ~2 s and the preview ~2.4 s; the laptop is much slower. Other callers (`build_original_kopie`, `dc_sa1`) show "Strecke: name …".

### 10.40 Project never in OneDrive & co. (BOOST card, laptop test 2026-12-13)
- Reason: BOOST.exe was started directly in the OneDrive folder. BOOST took it as the project and wrote the unpacked ISO there. About 16 GB of library would have followed.
- **`boost/cloud_ordner.py`** (new):
  - `pruefen(path)` detects:
    - OneDrive via the env vars `OneDrive`, `OneDriveConsumer` and `OneDriveCommercial`, plus any path part containing "onedrive",
    - Dropbox via `~\Dropbox`, `info.json` under APPDATA/LOCALAPPDATA and the path part "Dropbox",
    - Google Drive via the path parts "Google Drive", "My Drive", "Meine Ablage" and the volume label "Google Drive",
    - iCloud via `~\iCloudDrive` and "iCloud Drive".
  - BOOST remembers the local project folder per PC in `%LOCALAPPDATA%\BOOST\projektordner.txt`. A remembered cloud path is ignored.
  - If you pick a full foreign folder (e.g. Documents), BOOST creates a subfolder "BOOST Riders" in it.
- **exe** (`exe_entry.py`): when the exe lies in a cloud folder, it uses the remembered local folder. Otherwise it opens a dialog (DE/EN, red):
  - Text: game data must not be synced or shared; if needed also "folders from an earlier start … please delete".
  - A field with the default `%USERPROFILE%\BOOST Riders`.
  - Buttons "Create here", "Choose …" (a cloud folder is refused) and "Quit" (nothing is written).
  - Continuing inside the cloud folder is not possible, as the main session proposed.
  - The code is unpacked into the local folder, not next to the exe. The env var `BOOST_PROJEKT` passes the folder to boost.py and to every job (`--run`).
- **boost.py**:
  - As the exe, `ROOT = BOOST_PROJEKT`.
  - `CLOUD = cloud_ordner.pruefen(ROOT)`; /api/status returns `cloud`.
  - index.html then shows a red bar (DE/EN) asking to move the project.
  - The `convert` job is refused in that case with a DE/EN message (this covers e.g. a start via Python).
- build_exe: `--paths boost`, hidden imports `cloud_ordner` and `tkinter.messagebox`. repo_sync.FILES: `boost/cloud_ordner.py`.
- Tested:
  - Detection on real and example paths.
  - Exe start simulated (frozen, fake OneDrive folder, own code.zip, server start intercepted):
    - the dialog appears, a cloud choice is refused, the code is unpacked into the local folder, nothing appears in the cloud folder;
    - a second start comes without a dialog;
    - a job takes over `BOOST_PROJEKT`;
    - "Quit" writes nothing.
  - Dialog picture at 150 % scaling (made DPI-aware for that).
  - The bar in the test BOOST.
- Addendum (Community card's probe exe, 2026-12-13): first start, second start and a start outside the cloud passed. A manual `--run` from the cloud folder now changes into the local project folder (`os.chdir(ROOT)`), so relative output paths do not land in the cloud. Any other working directory is left alone.
- Not tested in a run: the refusal of `convert` (the test would otherwise have started a real conversion) and a really built exe (the Community card builds it).

### 10.41 Window closed and a second start from another folder (BOOST card, laptop test 2026-12-13)
- Laptop case:
  - BOOST ran from the OneDrive folder. The window was closed; probably "Convert ROM" was still running, and then the server only ends after the job.
  - The start from the desktop folder found port 8766 taken and went into `_alten_abloesen`. With a job running it only opened the old server's window.
  - The hint about that was shown by `_hinweis` in a daemon thread. It vanished when the short start ended, so it was never seen.
  - The project folder was not compared at all.
- **New in boost.py**:
  - `_alten_abloesen` compares `status.project` with its own ROOT.
    - Other folder: a blocking Yes/No question (DE/EN, on top) "BOOST is already running from another folder … Quit it and start here?", with "it will be cancelled" if a job runs.
    - Yes: quit the old server and take over the port. If that fails, a "end it in the Task Manager" hint appears and this start ends; it never opens the old window.
    - No: this start ends without effect.
    - Same folder with a job: a blocking hint, then its window opens as before.
    - Same folder, older code: replaced without a question as before.
  - **Window closed while a job runs**: Yes/No question "Yes = cancel the job and quit BOOST, No = let it finish, then BOOST quits". Without a job BOOST still ends after 3 s. The test BOOST (`--kein-fenster`) never asks.
  - **Jobs really cancelled**: `PROCS[jid]` keeps the process, and `auftraege_abbrechen()` ends it with `taskkill /T /F` including its children (state "abgebrochen"). `/api/quit` ("Quit", and when replaced) cancels this way. Before, child processes kept running after `os._exit`, although the button says running jobs are cancelled.
- Tested in a Python run with a fake server (own ports 8791–8794, questions intercepted): No → end, Yes with a job → taken over, same folder with a job → hint without a question, older code → replaced; a waiting job with a child process → both ended; window closed Yes → cancelled and quit, No → it finishes. The test BOOST starts normally.
- Limit: a BOOST from run 1 does not know `auftraege_abbrechen` yet. When it is replaced, its job processes keep running. So on the laptop, end every BOOST.exe in the Task Manager once. The Community card tests the real exe.

### 10.42 exe: output without a console, half-deleted folder, test port (BOOST card, laptop test 2026-12-13)
- Finding 3: the main session had put boost/ and tools/ of a running BOOST into the recycle bin. After that `--run` failed on the missing script, and so did the error handling: in the windowed exe `sys.stderr` is `None`. The result was the PyInstaller dialog "'NoneType' object has no attribute 'flush'".
- **exe_entry.py**:
  - `_ausgabe_sichern()`: if stdout/stderr are missing, they go line-buffered to `%LOCALAPPDATA%\BOOST\boost_exe.log` (restarted above 1 MB), else to os.devnull.
  - `code_auspacken(nur_fehlende)`: in a folder unpacked by the exe (mark `.aus_exe`), missing code files of boost/ and tools/ are always unpacked again; existing files stay. An update (older stamp) only happens on a normal start, never with `--run`. A developer folder without the mark is never touched.
  - `--run` with a missing script: a DE/EN message on stderr with the project folder, exit 2, no traceback.
  - If boost.py is missing on a normal start: a message with the folder (DE/EN).
  - ROOT is normalised with `abspath`. Before, unpacking silently failed the path check when `BOOST_PROJEKT` came with "/".
- **boost.py**: `BOOST_TESTPORT=<port>` also applies without `--kein-fenster`. Probes with a window and a takeover then only touch that port, never 8766.
- Tested by simulation (frozen, own code.zip, message boxes intercepted):
  - The first start unpacks everything.
  - One deleted file, then tools/ deleted entirely → unpacked again, the script runs.
  - Unknown script → exit 2 with a message.
  - Without stdout/stderr → traceback in the log, no dialog.
  - Own changes stay.
  - Older stamp: only missing files with `--run`, an update on a normal start.
  - Developer folder untouched.
- **Addendum: the port belongs to exactly one BOOST** (Community card probe): `http.server` sets `allow_reuse_address`. On Windows SO_REUSEADDR lets several processes use the same port. A second start therefore never got OSError, `_alten_abloesen` never ran, and requests landed at random at one of the servers (probably laptop finding 4 as well). New: the class `Server(ThreadingHTTPServer)` with `allow_reuse_address = False` and `SO_EXCLUSIVEADDRUSE`, used in `main` and `_abloesen`.
  - Tested: a second start → WinError 10048, also next to an old BOOST without exclusive binding. A restart right after quitting binds at once. The test BOOST runs.
- Side finding: `/api/sammlung` (`collection`, `originals`) and the HD pack list handle a missing `strecken/` folder or Dolphin texture folder (freshly unpacked exe). Tested: 0 tracks instead of FileNotFoundError, the real project unchanged at 25 + 16.
- BOOST_TESTPORT is not tested in a run; the Community card checks it with the probe exe.

### 10.43 Progress and signs of life for long jobs (BOOST card, laptop findings 5 and 6, 2026-12-13)

On the laptop "convert ROM" step 3/4 (Riders library) sat for more than ten minutes without a line. It looked like a crash.

- **`tools/fortschritt.py`** (new, in the package): `Zaehler(title, total, unit)` prints at most every 3 s a line like `Bibliothek: 307 / 1593 Dateien (19 %) · noch etwa 8:45 min · P114M · 3822 Modelle, 2037 Texturen`, the 100 % line exactly once, and `fertig, … in …` at the end. `mit_lebenszeichen(lines, process)` passes a child process's lines through and reports `… läuft noch (2:30 min)` after 15 s of silence.
- **Built in:** `boost/convert.py` (extraction in MB, child steps with sign of life), `tools/model_library.py riders` (files, also inside big archives), `tools/import_riders.py` (track n/16 with percent), `tools/library_index.py` (games), `tools/spiele.py` (checksum and extraction in MB, archives, child steps with sign of life).
- **Measured:** US ROM library on the development PC about 6–9 min for 1593 files. The remaining-time estimate settles after about 100 files.
- **Job list in BOOST:** next to each running job: `working · CPU 23 % · last output 4 s ago`. The CPU load counts the whole process tree (convert → import_riders …) via the Windows API (Toolhelp snapshot + `GetProcessTimes`, no psutil needed), every 2 s, scaled to all cores like Task Manager. One fully busy core on an 8-core PC therefore shows about 12 %. Below 1 % and silent for over 60 s it says "no CPU load".
- **Dead jobs:** when the job process has ended but a child keeps the output open, the job is shown as "cancelled" after 10 s instead of "running" forever.
- **Task Manager "Apps":** BOOST.exe does not appear there because it has no window of its own. Edge counts as its own app because Edge hands its windows to the already running Edge process and does not stay a child of BOOST. A small own BOOST window would fix it (see proposal in the report); not built.
- **Addendum (before pass 2):** the CPU figure now reads "CPU x % (all cores)". When a job that changes tracks or slots ends (convert, original_*, kopie_*, bauanleitung_import, spiel_*, import, rebuild_*), the page reloads the track list and slots by itself, after spiel_* also the game list. Before, an already open window showed the originals on X-1/X-2 only after a page reload.

### 10.44 Reading Persona 5 Royal, Mementos as a build path (Mementos card, 2026-12-13)

- **Reading** (`tools/p5r.py einlesen <P5R game folder>`):
  - No fixed Steam path any more. `list`/`extract`/`import` take the folder from `P5R_DIR`.
  - Exactly the 45 files Mementos reads are extracted (`MEMENTOS_DATEIEN`, 628 MB). Found by a read trace of a test build.
  - Target is `strecken/_p5r/roh/<CPK path>`. Each file is checked by SHA-1 against the Steam build 15515071.
  - A missing or different file gives FEHLER lines and exit 2. Existing identical files are kept.
  - Time: 2:48 min into an empty folder, ~1 s after that.
  - Verified: freshly extracted = old raw folder, byte-identical.
- **spiele.py** (Strecken card): entry "p5r", detects CPK/BASE.CPK + P5R.exe. A different buildid or a missing manifest only warns (user decision). Then `p5r.py einlesen` and `build_mementos.py --bibliothek` run. End-to-end run passed (427 s).
- **Library** (`build_mementos.py --bibliothek`):
  - Builds `mementos_kurs_{rot,gruen,lila}` (+`_kollision`) and `schatten_sym900` from `roh/`.
  - The reference collision (red) is now written before the rails. Before, a build with an empty library aborted.
  - Test from an empty library: 67 files bit-identical.
- **Track** (`build_mementos.py [mementos] --ziel <folder> [--eingaben <folder>]`, `bauen()` as in `tools/bauweg.py`):
  - Reads only `strecken/_p5r`, writes only into the target. `kurs_linie.json`/`kurs.json` are intermediate results in the track folder (formerly `work/mementos`).
  - Missing library parts abort the build with a hint.
  - Built twice without inputs: all 78 files equal. level.bin 73e0dea2… and the three hulls equal the project state (verified).
- **Microsoft Store version** (main session, 2026-12-13, verified): `D:/XboxGames/Persona 5 Royal/Content` has P5R.exe + CPK/BASE.CPK. BASE.CPK is 512 B larger, and there is no appmanifest. `p5r.py einlesen` reports 45/45 checked in 2:53 min, all SHA-1 equal to Steam. So Mementos can be built from the Store version too. With the manifest missing, spiele.py only warns.
- **Test library:** environment variable `P5R_LIB` instead of `strecken/_p5r`, for both tools.
- **Finding:** a build via `build_set3.bauen` with an existing `nachschritte.json` appends the steps again (Mementos: 20×). Reported to the Strecken card.
- **Mementos route.json** now has the 6 Shadows and `model_swaps`. Before they were missing; the last build ran without Shadows.

### 10.45 Recipes for game-import tracks, VERSION 4 (BOOST card, 2026-12-13)

Plan: notes folder `plan_bauanleitung_import.md`. Build path of the track card: 10.38 (`tools/bauweg.py`).

- **Kinds:** `art` in the manifest. Construction-kit tracks stay VERSION 3 without `art` (older BOOSTs still read them). New is `art: "import"` with VERSION 4 and `bauweg: {"skript", "name"}`. Older BOOSTs reject VERSION 4 cleanly ("only knows up to 3").
- **Fixed list** `BAUWEGE`: build_mkdd, build_set2, build_set3, build_import, karte_aus_spiel, build_mementos. `bauweg_von(track)` finds the script itself: Mementos, `import_quelle.json` → build_import, `spiel_quelle.json` → karte_aus_spiel, otherwise the entry with this `ordner` in `KURSE`/`STRECKEN` (with two entries the first one, Rooftop = `rooftop`). All 17 import tracks are recognised.
- **Inputs** (`EINGABEN`, only these may go into the recipe): route.json, verlauf.json, verlauf_linie.json, import_quelle.json, spiel_quelle.json. The test build gets only these files as its input folder, not the whole track folder. So nothing derived from game data (level.bin, tex, sky.png) can slip through as an own file.
- **Test build twice** into `strecken/_bauanleitung_probe1/<track>` and `…probe2/<track>`, i.e. with the same folder name. Compared are level.bin, level.json, sky.png and every file under `tex/` and `spuren/` (PNG by pixels): both test builds with each other and with the saved state. If anything differs there is no recipe, with a reason ("changed since the last build, rebuild first" or "not repeatable"). Files of the sender that the build does not make are only listed as a note in the log.
- **The sender's route.json wins:** if the build writes it differently (Mementos: lap change, shadow objects), the receiver still gets the sender's route.json.
- **Reads** (`_lesungen`):
  - Input folder → own file.
  - `strecken/_<game>/` and `strecken/original_*` → reference with SHA-1. The originals are made at the receiver from his own ROM; `spiele.py` counts them as Sonic Riders. The build reads for example the rail texture `original_01_metal_city/tex/st01_rail02.png`.
  - For every `level.json` of a library part that was read, its `level.bin` is added as a reference. Reason: parts like `_p5r/schatten_sym900` are only inserted at ISO export.
  - ROM → ROM reference.
  - Stop with the path for: the real track folder, another own track, `work/` or other project files. Exempt are `tools/`, `boost/` and Python files.
- **Receiver:** builds with his library into `strecken/_bauanleitung_probe_neu/<name>`, lays the sender's route.json over it, compares with `ergebnis` and moves it to `strecken/<name>`. Then menu picture, menu slot (only if free) and music as before.
- **Status without a test build:** `bauanleitung.status(track)` or `GET /api/bauanleitung/status?track=` → ok, kind, reason DE/EN. The track list gets it per track (`rezept` in /api/sammlung, all 25 tracks in 0.35 s). A button that cannot work is greyed out and gives the reason as a tooltip. Originals say "comes from the game itself"; copies of originals come next.
- **Reason for a stop as a message:** when a recipe job ends with `ABBRUCH:`, BOOST shows that line as a message.
- **Save all:** button "Save all recipes" (job `bauanleitung_alle`, `bauanleitung.py alle <folder>`). It takes only tracks on menu slots and ends with a list: ✔ saved / ✘ not saved with the reason.
- **Button "Read PC game folder …":** instead of "Read Sonic X Shadow Generations", for Shadow Generations and Persona 5 Royal; `spiele.erkennen` tells them apart.
- **Checked:**
  - DK Mountain, Termina and Mementos are bit-identical twice, the track folders untouched. The recipes are 10–15 KB and contain only route.json.
  - DK rebuilt from the recipe under another folder name: level.bin, level.json, route.json and sky.png are byte-identical with the original. Slot 1-4 was taken and was not changed.
  - Bianco stops with a reason (old state), and the message appears.
- **Kind "kopie" (copy of an original track):** only route.json and basis.json go into the recipe. Test build twice: look via `build_original_kopie.aussehen()` from the own disc, then `bauen(…, ziel)`. The archives n/nM/nV are compared with the build from the sender's whole folder. `unveraendert: true` when they equal the original archives (then only a reference). The receiver checks basis.json against his disc. Checked: Splash Canyon, created fresh from the game, there and back bit-identical.
- **Block:** for copies with changed objects or rails, `export_original.export` writes fixed to `work/us/stages/<archive>`. That happened in the test with Metal City; the files are deleted. The block stays as a safeguard: without the `ziel` parameter bauanleitung.py refuses such copies with a reason. Since the evening of 2026-12-13 `export_original.export` has the parameter (track card). Checked: Metal City with the user's rails, changed, there and back bit-identical, `work/us/stages` untouched.
- **Originals as copies (plan 9):** `bauanleitung.originale_als_kopien()` (call `bauanleitung.py kopien`) creates `kopie_<nn>_<name>` once for every stage 1–16 without a copy, with the route.json of the original folder, i.e. with the user's changes. A stage with a copy (basis.json "stufe" or route "basis_original") gets none. Nothing is overwritten. If a folder of the same name without a basis exists, the copy gets the suffix `_2`. Half folders after an error are removed. Tested in a test folder: 16 copies in 13 s, 104 MB, a second run creates nothing.
  - **When:** as the last step of "convert ROM" (US only, whole ROM). For projects converted earlier, BOOST starts it as a job 2 s after the start when copies are missing (`kopien_fehlen()`, folder names only). Not in the test BOOST.
  - **Track list:** an original with a copy is no longer shown; the copy is edited instead. Originals without a copy stay visible. Slot 1/2 in the game stays the real original until the user drags a copy there.
- **Every input of the list goes along:** the build scripts copy their inputs with `shutil.copytree`, which on Windows copies without `open()`. The read recording does not see that. So `spiel_quelle.json` (Windfall) and `import_quelle.json` (Toad's) were missing at first. Now every existing file from `EINGABEN` goes into the recipe. Files directly in `strecken/` (e.g. `weitere_spiele.json`) do not count as track data.
- **Rebuild checked** (recipe → other folder name → compare): DK Mountain, Windfall, Toad's Factory and Mementos. level.bin, level.json, route.json, sky.png and the Mementos hulls are byte-identical.
- **Save-all run, evening of 2026-12-13** (24 tracks on menu slots, into a test folder): 18 work, namely the 8 construction-kit tracks, DK, City Escape, Mushroom Bridge, Toad's, Hyrule, Sand Hill, Rainbow, Mementos, Termina and Windfall (after the fix). Not saved, all with the track card:
  - Dino, Mushroom Gorge, Bianco, City in the Sky: the test build differs from the saved state, rebuild first.
  - Delfino: two test builds differ, the build is not repeatable.
  - Rooftop: still reads `work/verlauf_vorschlaege/s3_rooftoprunde3d_verlauf_linie.json`; the file belongs in the track folder.
- **Own test folders per run:** `strecken/_bauanleitung_probe_<process id>_…`. In the save-all run Delfino differed between the two test builds. Likely reason: a second export ran at the same time (test of the Community card) and, with the fixed folder names, cleared the test build away. Alone, both Delfino test builds are equal; only `level.json` (material list) differs from the saved state. Checked: Data Highway (construction kit) and DK (import) at the same time, both fine.
- **Step lines (finding 5, laptop):** saving and loading show numbered steps via `fortschritt.Schritte`, e.g. "Bauanleitung mk_dk_mountain – Schritt 2/4 (25 %): Probebau 2 von 2 …" and "Bauanleitung laden: … – Schritt 2/3 (33 %): Strecke bauen …". If a step takes longer than 15 s, "… Strecke bauen läuft noch (0:45 min)" follows every 15 s (`fortschritt.Lebenszeichen`, same process). Times on the PC: DK save 14 s, load 4 s; Data Highway 12 s and 4 s; copy 6 s.
- **Multi import (laptop wish 2026-12-13):** in the track list several .boost files can be chosen or dropped, a whole folder via "Ordner laden …". First comes an overview: per file the track, whether all game files are there, and a tick box. If the track exists, the choice defaults to "as <name>_2"; "replace existing" only on purpose. A Musikbelegung.json among them is offered with a tick box (references only). Then a single job `bauanleitung_import_mehrere` → `bauanleitung.py mehrere <liste.json>` (list in bauanleitungen/eingang) runs with "Bauanleitung 3/8 (25 %): …" and the step lines. At the end the box shows one line per track: ✔ same as the sender, ≈ built with a difference (which), ✘ not loaded (reason). A single .boost still takes the old way. Checked: DK, Windfall, Data Highway and a broken file in one job, 3 ✔ and 1 ✘ with reason.
- **Dialogs (laptop finding 7):** "Neue Strecke" has a ✕ at the top right. Esc and a click on the dark background close it; a click into the form does not. It is at most 90 % of the window height and scrolls, so "Abbrechen"/"Anlegen" are always reachable (checked at 1366×560). The recipe box gets a ✕ automatically and closes with Esc. The copy choice is a box in the card with "Abbrechen", not a dialog.
- **Menu slot in the multi import (user wish 2026-12-13):** the overview shows per recipe "kommt auf Platz 7-3" or "⚠ Platz 7-3 belegt (Data Highway) – drag it onto a slot yourself after building". If a track of the same name is built as `_2`, its slot counts as taken; with "replace existing" it does not. The display follows the choice (`platz_info` in boost.py: platz, belegt, selbe). `_platz_setzen` now returns the result, `importieren` passes it on as `platz`. The summary shows "≈ <folder>: … – Platz 1-4 belegt (DK Mountain), bitte selbst auf einen Platz ziehen" with the button "Platz wählen …": it opens "Aktive Strecken" and filters the drag list to this track. Header: "Ergebnis: n gebaut, davon m mit Hinweis, k nicht geladen".
- **No raw paths (laptop finding 8):** if a fresh project has no `musik/musik.json` yet, the music card shows "No music assigned yet – set it in the music editor" instead of `[Errno 2] …`. If only titel.json is missing, the slots count as without title, no error. `send_json` passes every `error`/`error_en` message through `ohne_eigene_pfade`, which now also catches the doubled-backslash form of Python error messages (`'C:\\Users\\…'` → `'~\\…'`).
- **Origin of the songs in the music editor (laptop wish 2026-12-13):** below "Make all N from your discs" the editor shows which games the songs come from, e.g. "Mario Kart: Double Dash!! (not read in, found in the ROM folder): 31 · Sonic Heroes: 12". `/api/musik/finden` returns `eingelesen` for it: true if a game with this disc ID is in the library (`spiele.status()`) or the image was remembered by the music import. Checked on the PC: MKDD (GM4P01) found and read in.
- **Licences in the exe (Community 2026-12-13):** `build_exe.code_zip()` puts `LICENSE` and `THIRD-PARTY-NOTICES.md` from `work/veroeffentlichung/repo` into code.zip as `boost/lizenzen/LICENSE.txt` and `boost/lizenzen/THIRD-PARTY-NOTICES.md`; `exe_entry` only unpacks boost/ and tools/. The "Lizenzen" link in the header opens `/api/lizenzen`: both texts as plain text, in the developer project from the repo texts. The Community card generates the texts with `notices_bauen.py`; run it again when package versions change.
- **The Redump disc list is not shipped (user 2026-12-13):** the "Bibliothek" tab shows the list's state. If it is missing, a hint explains what it is for, what happens without it, gives the link http://redump.org/downloads/ and the button "Disc-Liste laden …". The button takes the GameCube datfile as .zip or .dat (XML) and writes `tools/gc_redump.json` via `spiele.redump_laden()`. Other lists (e.g. Wii) and broken files are refused with a reason. `spiele.redump_status()`, in BOOST `redump_status()` in /api/status, upload via POST /api/redump/laden.
  - **Without the list today:** `convert.py` refuses the Riders disc, now with the hint. `spiele.erkennen` turns every GameCube disc into `mod_<id>_<sha>`, with the hint when reading in. That was the state before variant A.
  - **Variant A (approved by the user 2026-12-13):** `spiele.EIGENE_DISCS` holds the SHA-1 of the original discs of the included tracks, measured by us and with our own names. These are Riders US, Heroes, SA2B, Shadow, SADX, Sunshine, Double Dash, Wind Waker and Twilight Princess, all European versions except Riders. `pruefung()` checks this list first, then the loaded Redump list. Text after the user: "The disc list is not needed for the included tracks, but it is required for community tracks based on other games." Checked without the list: Riders US → riders, Heroes → heroes (_heroes), MKDD → mkdd, Sunshine/TP correct; Riders DX, Double Dash Extended and Mario Eclipse stay mods. Luigi's Mansion is a mod without the list, `gc_glmp01` with it.
  - Checked: rebuilt datfile as zip/dat → 2019 entries, equal to the previous list; Wii datfile and broken file refused; display present/missing; the real list stayed unchanged.
- **Small BOOST window (laptop finding 6 part 2, approved 2026-12-13):** `kleines_fenster()` in boost.py is a tkinter window "BOOST" with the BOOST icon, "BOOST läuft · Oberfläche öffnen · Beenden". It starts minimised in its own thread and so shows up in the taskbar and under "Apps" in the Task Manager. Its size comes from the content, because fixed 300×120 px cut the text at 150 % scaling. Close or "Quit" without a job ends BOOST at once. With a running job a question comes: Yes cancels and quits, No keeps everything running. If the window fails, BOOST runs on (message in the log). With `--kein-fenster` there is no window. The page reports its language on load via POST /api/sprache, it is stored in config "sprache", and the window checks it every second. Checked with a test script via the Windows API: found, minimised, no tool window, question No/Yes, at once without a job; a second Tk in another thread (like the file dialogs) does no harm; picture DE/EN.
- **Rebuild check hidden (user 2026-12-13):** test rebuilds under test names (`test_rel_*`) showed up in the user's track list. They are removed. New is `bauanleitung.nachbau_pruefen(track)`, callable as `bauanleitung.py nachbau <track> …`. It saves the recipe and builds it again in `strecken/_bauanleitung_probe_<pid>_nachbau`. BOOST does not show folders starting with "_". `importieren(…, nur_pruefen=True)` sets no menu slot and no music. Compared are level.bin, level.json, route.json, sky.png, the Mementos hulls and basis.json; names inside JSON are translated back. JSON files are compared by content, not by spelling: Oasis had "W\u00fcste" instead of "Wüste", same content. Everything is deleted afterwards. Run 2026-12-13 17:05 over all 16 release tracks: 16/16 ✔ (Toxic and Gorge after their rebuild, Mementos with its three hulls). Rebuild byte-identical so far: DK, Windfall, Toad's, Mementos, Data Highway (old way), Dino, Mushroom Bridge, Hyrule, Termina.
- **Construction kit showed Toxic black (user 2026-12-13), three bugs, all confirmed:** (1) The web kit only knew cut level pieces and primitives. The release tracks are made of pieces from the Python build tools: "raw" (<track>/*.npz) and "model" (gf_* from `_sa2b/models`). `ensurePiece` called `loadLevel(undefined)`, loading stopped ("„undefined“ nicht gefunden"), the view stayed empty. Fix: GET `/api/baukasten/teil?strecke=&id=` returns the shape via `baukasten.piece_parts` (u32 header length, JSON {n, mats, draws}, pos f32, uv f32, col u8); the editor loads it with `serverPiece`. (2) The piece cache was not cleared on a track change; equal piece names (gelaende, deko) showed the previous track's shape. Fix: `pieceGeo` is cleared in `loadTrack`. (3) The source level's material numbers were read at v*26 instead of v*24+2n (Python: n*74), so "Quelle" was a grey surface without textures. Fix: correct offset. "Backen" is locked for tracks with raw/model pieces (hint DE/EN), because baking in the browser would overwrite the level BOOST built, including its build steps. Checked in the test BOOST: all 8 kit tracks load without errors, every placed piece has a shape, Toxic 13 pieces / 84 placed with textures, source Heroes s01 with 45/46 textures. Nothing was written to the tracks.
- **Laptop findings round 1 (2026-12-13):** (2) **Job logs as files:** `%LOCALAPPDATA%\BOOST\auftraege\<YYYY-MM-DD_hhmmss>_<job>_<id>.log` (test BOOST: `auftraege_test`). First line `# BOOST {json}` with job, title, state, start/end, then the log without own paths. Written at the start, every 30 s and at the end; the newest 20 are kept. At start BOOST loads them into the job list ("before the restart"); a job still running when BOOST ended is "interrupted", its duration lasts until its last save. (3) **Quitting traceable:** `ende_vermerken(grund)` writes "[time] BOOST endet: <reason>" (in the exe into boost_exe.log) and saves all job files – on self-quit, "Quit" in the page and in the small window. (4) **The small window keeps BOOST alive:** while it is open BOOST never ends by itself (not even with the browser window closed or no page reporting), only via "Quit" or closing the small window. Checked with a test script (file, paths hidden, 20 kept, reload with "interrupted", new ids without overlap, self-quit with/without window) and in the test BOOST (box DE, job list after restart, 3365 s).
- **Track editor check list in two languages (Community finding 2026-12-13):** the 13 messages in `runCheck` were German only. They now go through `E(de, en)`, numbers formatted per language. Also translated: "Keine Probleme gefunden.", "bei … (… lang)" and the test-drive events in the list (`DRV_EV_EN`, `drvName`). The object warning "einfrieren" was already in both languages. Not translated: extra details from the CPU test run in brackets (e.g. "4 s kaum bewegt"), they come from tools/cpu_testlauf.py. **After the release (small item):** give these details in cpu_testlauf.py in both languages (e.g. deliver a key + number and translate it in the editor); deliberately not before the release, test drives are mostly recorded by the team itself. Checked: Toxic in English in the test BOOST, all 13 messages DE/EN with a test script using the real function.

**Addendum 14.12. – check list: track too far from the origin.** World-part boxes are stored as s16 and clamped to ±32,760 (found by the track card on Windfall, z ≈ −50,000: the camera is never inside a box, the map is invisible). runCheck in the Strecken-Editor therefore warns when the largest |x|/|z| of the level geometry in game units (bbox / scale) exceeds 32,000. Text DE/EN: "Track lies too far from the origin (largest coordinate …, limit 32,000) – world parts are not drawn in game". Silent with `weltenteile.aus` and with an "immer" zone covering the whole level. Measured 14.12.: only Windfall (50,724); every other release track lies below 8,000.

**Addendum 14.12. – sky & fog per track (Strecken-Editor).** User: the sky belongs to the track, not to the slot. Under ⚙ Settings there is a section "Sky & fog". It applies to every track, also those with their own build script.
- Sky: "Slot default" or stage 1–16 (without 3 and 11, which have no sky group 0x82), with a preview.
- Mood: day/evening/night/storm/cyberspace.
- Checkbox "Fog and light to match the sky", otherwise fog and light separately.
- Note on region-3 slots: the game draws no sky there; part A follows only after the release.

Only route.json is written: `sky_stage` + `sky_replace: true`, `sky` (mood, day = field removed; kit tracks also `einstellungen.himmel`), `nebel_stufe`, `licht_stufe`, plus the marker `himmel_eigen: true`. "Default" removes the fields. The export reads them directly, so the game needs no rebuild. That build scripts keep the fields when `himmel_eigen` is set is handled by editor_schutz (track card).
Preview: GET /api/himmel_bild?stufe=n&stimmung=… returns the stage's sky picture as PNG. It is the same picture as sky.png, but from memory and without recording a build step (sky_png.sky_png is a recipe step).

**Addendum 2026-12-14 – checkbox "End open" per grind rail (Strecken-Editor, user: "3 ja").** In the rail tool every rail has a checkbox "End open" in its detail view. The overview then shows "· end open". It writes `route.schienen_enden_offen` as a sorted list of rail numbers (0-based, order of `route.rails` = `route.rail_paths`). An empty list removes the field. A value of `true` (all) turns into the list of all others when one is unticked. Deleting a rail shifts the numbers behind it. Effect: `tools/export_seaside.schienen_enden` opens the invisible corridor wall at the rail end (track session). The field is in `editor_schutz.BEHALTEN`, so a rebuild keeps it. Backup `work/umbenennung_sicherung/*_vor_ende_offen.*`.

**Addendum 2026-12-14 – fence along the track edge (Strecken-Editor, user: "2 ja").** Under ⚙ Settings there is a section "Fence along the track edge" for every track: checkbox "Fence on both edges", texture choice, height and preview. It writes `route.zaun_rand` = {`textur`, `hoehe` (Riders), `kachel_rel`, optional `bild`}. The choice has two groups:
- "Textures of this track" (tex/, fence names first) → only `textur`
- "Fences of other tracks" (every tex/*zaun*|*fence* in other folders) → `bild` = path from the project folder, `textur` = file name. So the fence survives rebuilds that renew tex/ (export_seaside._rampen_bild reads `bild`).

`kachel_rel` is the picture's aspect ratio; an existing value stays for the same picture. Unticking removes the field. A note shows when an own texture is missing from tex/. Effect: tools/export_seaside.zaun_rand builds the fence at wl/wr (look only). editor_schutz.BEHALTEN contains zaun_rand. Backup `work/umbenennung_sicherung/*_vor_zaun_rand.*`.

**Addendum 2026-12-14 – rail fence from an own wood texture.** The main session wants every track to need only its own source. So the choice in "Fence along the track edge" has a third group: "Rail fence from a texture of this track", wood names first. It writes `zaun_rand` = {`textur`: "z_latten", `latten_aus`: <texture in tex/>, `hoehe`, `kachel_rel`}. The export computes the fence picture from it: two boards and a post, transparent in between (tools/export_seaside.latten_bild). Preview: GET /api/latten_bild?strecke=&textur= (boost.py latten_bild, read only). Backup `*_vor_latten.*`.

**Addendum 2026-12-14 – import warns about fences from other tracks.** Main session: the editor offers fences of other tracks, so the import must report that dependency. `bauanleitung.fremde_strecken(datei, mitgebracht)` reads the recipe's `strecke/route.json`. When `zaun_rand.bild` points to `strecken/<x>/…` that the recipient lacks, it warns (`fremde_text`, DE/EN). Tracks of the same multi-import count as present.
- Shown in the check list when loading a recipe: `/api/bauanleitung/hochladen` → `fremde_strecken` / `fremde_texte`.
- In the overview of several recipes: "Fence needs the track …".
- In the import log there is a line "HINWEIS: …".

The warning changes no data and stops nothing: the export leaves a fence without its picture out (track session). Backup `*_vor_zaunwarnung.*`.

**Addendum 2026-12-14 – hint "quick swap folder out of date" (user: "Ja, bitte einbauen.").** Cause: Windfall loaded in game under the name "DK Mountain", because no full quick swap had run since the slot swap.

`boost.schnell_stand()` (in `/api/status` as `schnell`) compares, per quick swap folder (us/future), the last full quick swap with three sources. The time comes from `work/schnell/<base>/sys/boot.bin`: `schnellwechsel.apply` rewrites it on every run (game id). It copies other files only when their content changed, and a single-track test only renews one stage archive. The three sources:
- `strecken/zielplaetze.json`
- `musik/musik.json`
- the `menu_preview.png` of the tracks on a slot

When a source is newer, "Active tracks" shows below the quick swap buttons (`#schnellAlt`, `renderSchnellAlt`), DE/EN: "⚠ Quick swap folder US is out of date (from …): slot assignment, music, menu pictures changed since – … Please run ⚡ Quick swap US." It is a hint only. BOOST starts nothing by itself, because the test Dolphin may be running. A folder that was never built shows no hint. Backup `*_vor_schnell_veraltet.*`.

**Addendum 2026-12-14 – candidate 8 (user: "Ja, Kandidat 8 so bauen.").**
- **Compounds in recipes** (reference build D2: Windfall "fehlt 2"): karte_aus_spiel builds a `<place>_verbund` from several look parts of a place. If it already lay in the library at export, it was read and listed as a game file. The script checks its parts only with `exists()`, so they were missing from the list. The receiver never has the compound.
  Fix in `exportieren_import`: `_verbund_beiseite()` moves every `_*/*_verbund` into a hidden folder for the test builds, so build 1 makes them itself and reads the parts. What build 1 wrote does not count as a need in build 2. `_verbund_zurueck()` compares the rebuilt compound with the original (else abort) and puts the original back. Windfall: 47 game files + ROM = 48, equal to the hand-made version.
- **Output buffer of the exe:** PyInstaller ignores PYTHONUNBUFFERED. `exe_entry.py` sets stdout/stderr to `line_buffering` in the `--run` branch; before, the log stayed "…" for minutes while a game was read.
- **Mario Kart Wii read again** (kcl_kmp reads "einst" since 14.12.): 573 s, Gorge and Toad's bit-identical afterwards, old version in `work/umbenennung_sicherung/_wii_rmcp01_vor_neu_1412`.
- **Several exports in one process** list too little: game files that an earlier export already loaded into a build script's cache (e.g. `texmap.json`) are not read again by the later one. For K8 every recipe was therefore exported in its own process. Open after D2: `bauanleitung.alle` (button "save all") should likewise run each track in its own process.
- **Empty-project probe:** `work/leerprobe/<track>` – code, a copy of the extracted Riders ROM, only the listed library files; import with `bauanleitung.py import`. Limit: files that reading a game creates and that the build scripts only find with `exists()`/`listdir` (Mementos collisions from `build_mementos --bibliothek`) are missing there. That is not a recipe error.

**Addendum 2026-12-15 – candidate 9 (start signal from the main session, user: "Ja, gib ihr das Startsignal.").**
- **Version number in one place:**
  - The number is in boost/version.py (VERSION = "1.0.0").
  - Read by the UI header ("v1.0.0"), /api/status "version", iso_fingerabdruck "boost_version", the recipe manifest "erstellt_mit" ("BOOST 1.0.0") and the Windows version resource of BOOST.exe (build_exe.versions_datei, --version-file).
  - The exe is still called BOOST.exe.
- **Native file dialogs (finding 7):**
  - boost/dialoge.py (GetOpenFileNameW / SHBrowseForFolderW) replaces tkinter. The owner is the foreground window, i.e. the BOOST page in the browser. The dialog opens in front of it, no longer behind Edge in the taskbar group of the small window.
  - Used for: choose ROM, read game (file/folder), music games folder, 3D models (multi-select), external tools.
  - Elsewhere than Windows, or on an error, the old tkinter dialog is used.
  - Checked by script: owner = foreground window, single and multi-select, cancel, folder dialog.
- **Save all recipes:** bauanleitung.alle runs every track in its own process (`bauanleitung.py export1 <track> <target>`; the reason comes as a line "ABBRUCH: ..."). This removes the cache bug of candidate 8.
- **Banner author:** "Build & extras" has the field "Disc banner author". It writes config "banner_maker" (at most 31 characters, Latin-1, empty = "BOOST") via /api/banner_autor. build_overclocked reads it as before.
- **Course menu description:**
  - Every own track has a field in the track list. It writes route.json "beschreibung" via /api/beschreibung, and the old state goes to .versionen.
  - The text belongs to the track, moves with it to any slot and travels in recipes, because route.json is in them whole.
  - Preliminary rule until the track session's patch: ASCII, at most 120 characters.
  - The track editor always keeps the text on disk when it saves.
  - Open at the track session: "beschreibung" in editor_schutz.BEHALTEN, so rebuilds by build script keep it.
- **Track editor, collision view:**
  - 0x11 = fly ramp (green), 9 = optional jump surface (pink). The names were swapped (GameCube test 2026-12-15).
  - The editor reads a layer's type from its triangles. Older copies call the type-9 layer "kol_fliegerampe".
- **Original fly ramps in copies:** connected type-0x11 triangles count as one ramp (Splash Canyon 2, Green Cave 1, Metal City 1). They are listed in the ramp list as "O1 · Fly ramp (original)" (view only, click = look there) and outlined and labelled in the view.
- **High ramps (BF) curved in the preview** (quarter circle: flat at the start, steep at the front). Editor only; the exporter's look is done by the track session.
- **Weltenteile:**
  - Empty grenzen/zonen no longer count when comparing. A click no longer shows "settings changed".
  - The build's area codes are also used when the export appends triangles: the first ntri; Toxic has 57,604 codes for 57,586 triangles.
  - If the export writes "dreieck_bereich_quelle" (codes in level.bin order, 255 = removed), the editor takes that field first, because removed triangles shift the order otherwise.
  - The zone list folds away and starts closed from 20 zones.
- **Small fix:** comment in boost.py ("repr() form with doubled backslashes"), so paket_pruefen no longer reports a fixed path.

### 10.46 Mementos after the GameCube test: twisters, gravestones, bones, floating (Mementos card, 2026-12-15)

User's order: "Die Wirbel raus, außer der vor dem Farbwechsel, die Grabsteine bei gelb und Lila und die Knochen nur bei Lila." All in `tools/build_mementos.py`, checked offline (top view, close view, floor comparison). The play test is still to come.
- **Twisters** = rails winding upwards (rail texture, not flat).
  - Verified by side view: in F091/F093/209 they are called オブジェクト02/03, in F094/209 senro08, オブジェクト04 and シェイプ01. The F094 twisters stood in every purple straight; this was the "extra twister in lap 3".
  - Until now the twisters also went into the dead ends.
  - Now: no twister in tiles or dead ends, only at `PORTAL_ZELLE`, i.e. in front of the colour switch.
- **Bones** = upright ribs `obj_bone_base*` (F094 only, tiles 230/241) with their own budget `RIPPEN_ZIEL` 6000.
  - Reason: in the overall budget only 156 of 12 600 triangles were left.
  - The former "bone arches" (`_bogen`) were the シェイプ01 twisters and are gone.
- **Gravestones** = `tomb_cage35` from F094/209 (texture f092_tomb01, 9 cages of ~516 triangles), in green/yellow and purple only.
  - Spread: every second straight 209, one cage per side. Budget `GRAB_ZIEL` 5200, so the cages stay whole.
  - Purple: P5R position at the edge (|x| 590–810). Green: turned 90° lengthwise against the wall slope (|x| 645, +95 cm), because F093 rises from |x| 600.
  - Look only, no collision. The game collision ends at |x| 600, so the cages sit at or behind the collision wall.
- **Floating (cause verified):** the general track build (`build_set2.fahrprofil`) bridges dips up to `SENKE_MAX` (140 Riders) flat with a band.
  - In the crossing 241 (cell 4,4, 2.5 m deep dip) this made an invisible bridge, because the main map is not drawn with the lap switch.
  - Measured: the collision was up to 254 cm above the visible floor in all laps, on 115 of 160 samples.
  - Fix: `strecke_bauen` sets `s2.SENKE_MAX = 0` only during its own build; build_set2 itself is unchanged.
  - Test build: "Rampen/Brücken: 0". The route points follow the dip (−583 instead of −332), and the floor in cell 4,4 matches in all laps.
- **"Wrong collision in laps 1/2":** the collision comes from F091 (red) for all laps. Check "game collision without a visible surface ≤ 1 m":
  - Apart from the bridge there is no bone or Sheriruth collision.
  - What remains in green at the crossing: wall corners about 2.5 m from the visible green wall (presumed harmless, away from the line) and wall pieces 4 m above the floor.
- **Budgets:** green 35 200, purple 43 000, red 30 000 triangles per hull. The effect of purple on the frame rate is untested.
- **Found:** a rebuild via build_set3 does not write `beschreibung` back into route.json. In BOOST the sender's route.json wins.

- **Addition 2026-12-15 (format from the track session):**
  - **Ramp kind "optional jump surface" (A3)** in the track editor: `ramps[]` with `"type": "OPT"` and `"form"` "kante" or "rampe", sizes as in the export (export_seaside OPT_KANTE / OPT_RAMPE).
    - Edge: half width 15, length 5, flat, 0.1 above the floor; collision only, drawn in the editor as a flat pink surface.
    - Small ramp: half width 10, length 10, height 2.9, drawn as a wedge.
    - Both forms can be chosen under "Art", plus type "OPT" in the type list. The editor computes no jump arcs and has no landing check. The list shows "stunt possible, not required".
    - `fly: true` stays the fly ramp (0x11).
  - **Description:**
    - Rule from tools/patches_us.py: ASCII; from 40 characters the game wraps to a second line, there are no more than two lines; empty = no help box.
    - BOOST counts in the field ("57/80", red above 80); the hard limit stays 120.
    - Z. Termina Field has 86 characters.
  - **Dash rings** in the editor already default to par [200, 1, 0], as the track session asks.

**Addendum 15.12. – tilting ramps (editor):** ramp fields "slope" and "across" in degrees, stored as `neigung` / `quer` = tan(deg) (rise per unit along / to the right, side +1). The first change writes `lift` explicitly (with `neigung` in the entry the exporter's default drops from 0.4 to 0.15) plus `neigung_fest: true` (a rebuild should keep it). Button "Follow the ground" measures with the editor's collision along at 0/¼/½/¾/1 of the length (each step only ±4 around the floor before, a cliff does not pull) and across at the front and back edge (edges, else ½ or ¼ of the width) and sets `p.y`, `neigung`, `quer`, `lift` (0.15, edge 0.1). **Game:** the slope does not change the flight path (fixed kicker tables), only the take-off point. **Take-off = top edge:** in 1023 recorded take-offs (FF/BF) the ramp state 8/9 starts between 0.8 and 1.16 of the ramp length; the editor preview uses `STRECKE.rampStart` for it (strecke.js, track session 15.12.); export_seaside exports `quer`.

### 10.47 Mementos: twister collision removed, more gravestones (Mementos card, 2026-12-15 evening)

Cause of "lifting off / hitting invisible walls at the same places every lap" (video 2026-12-15).
- **Cause (confirmed):** P5R tile F091_209 has two collision nodes: `atari_floor` (flat) and `atari_rail`.
  - `atari_rail` is the collision of the twister rails: 180 triangles, |x| ≤ 600, z −1600..0, rising from 0 to 2.8 m.
  - build_mementos took all `atari*` nodes. Since 10.46 the twister visuals were gone, but their collision stayed.
  - Result in all nine 209 cells and every lap: invisible arc-shaped ramps up to 2.3 m, 2–4 m beside the centre, with a vertical drop.
  - The video spot in cell (1,5) and the raised floor pieces at fly ramps fly0/fly1 are part of this.
- **Fix:** `KOLL_WEG = ("atari_rail",)` applies in `thema_bauen` and in `boden_gitter`. The portal twister has no collision either; the lap switch uses the type-12 gates.
- **Result:**
  - Red collision 15,678 → 14,058; in the track 16,042 → 14,422; exported floor 10,875 → 9,255. Walls are unchanged (width stays matched to red, user's choice).
  - Deviations over 40 cm against the red visuals: only the two fly-ramp wedges remain. Steps of 16–22 cm at tile seams 4 m out remain (probably harmless).
- **Gravestones:** new `grab_meshes`.
  - Only the 60-triangle stone slab of `tomb_cage35`, scaled ×1.5 and fully lit.
  - Placed every 8 m, alternating sides, 6.1 m from the centre, on the lap's flat floor. Green 83, purple 85; the original cages were removed.
- **Laps are different models (confirmed from raw data):** red F091, green F093, purple F094 share the tile layout but not the geometry. The purple tube is wider (±10 m vs ±7 m); even P5R's own F094 collision ends at ±5–6 m.
- **Mementos design principle (user, 2026-12-15):** the laps get gradually more threatening.
  - Lap 1 (red): still subway style, no gravestones.
  - Lap 2 (green): gravestones are added.
  - Lap 3 (purple): bones from the track, the whole world distorted.
  - The deeper into the collective unconscious, the creepier. New Mementos decoration follows this; red stays plain on purpose.

**Tab “Charaktere” (Dec 16):** grid of 32 character slots (rows A–D like the in-game character select). 0–16 are the originals (view only); 17–31 are filled by dragging from “Characters to drag in” (guest characters, super forms, Future marked as a mod); move/swap, ✕ frees. Character card: name, type (Speed/Fly/Power/Super = all three), “Stats from” (original character for stats, voice, tricks, colour). Saved in figuren/plaetze.json (format “figurenplaetze” v1 of the character tool, backups in figuren/.versionen); without an own file slots 17–31 are empty (1.0.1); users fill them themselves. Preview images are computed from your own game copy and never handed on. New characters for US Overclocked only for now. Server: GET /api/figuren, /api/figur_bild; POST /api/figurplatz {platz, id | von}, /api/figur {platz, name, typ, werte_von}.
- **Addendum 2026-12-16 – cross-wall fins (trailer video):**
  - `atari_floor` of T tile 209 has 5 m cross walls. The driving-space filter removed them per triangle, leaving one triangle per quad as an invisible fin reaching 2.27 m from the centre: 72 triangles, 8 per 209 cell.
  - Fix: `innenwand()` / `INNEN_X = 590`, only for tile 209; applied to all tiles it would also delete real curve/crossing walls.
  - Walls 8186 → 8114, no steep face within 4.5 m of the centre.
  - **Confirmed in game (2026-12-16, muted off-screen test Dolphin, `work/mementos_strecke/kollfahrt.py`):** the old build bounces at both spots (A at 4.6/3.8 m at x 188, B at x −23 at z 641). The new build passes all 8 lanes.

**Characters in the release (Dec 16 evening):** the character tool lives in tools/figuren/ (own code and three number tables: addresses, offsets, checksums; no PAL files needed any more) and goes into the package and the exe that way. The build loads it from there, otherwise from the old working location. Without figuren/plaetze.json it builds no new characters (1.0.1: slots 17–31 start empty; formerly the standard assignment 17–29). Source games: US Riders (required), Sonic Riders Future = “base Future” (11 characters), Mario Kart: Double Dash!! for Mario (new field rom_dd, “Mario source: Double Dash”; “Choose ROM” detects GM4xxx, and reading it under “More games” sets it when none is set yet). If a game is missing, only its characters drop out; the tab marks them with ⚠. In a fresh project BOOST computes the character previews as the job “Figuren-Vorschau berechnen” the first time the tab opens (figuren_bau --katalog → figuren/katalog.json, images in figuren/_gebaut/, never hand them on); button “Compute previews again” (POST /api/figuren_katalog), e.g. after choosing Future or Double Dash. The type shown is the one the build uses: Super, else a type set by hand (field typ_fest), else Future's type, else the type of the stats donor. Switch off: OC_FIGUREN=0 or "aus": true in figuren/plaetze.json.

## Fly rings without auto correction (17 Dec, night)

User: "What you build should land in the game exactly like that."
- The export no longer changes rings. `flugkorrektur.ringe_korrigieren` is not called any more; the invisible auto chains (`flugringe_auto`) and `tools/flugkorrektur_zurueck.py` are removed. What the editor shows goes into the game. Only `RING_PAR_MIN` (ring strength) and `objekte_auf_boden` remain.
- The rings of all release tracks were written back once as the old export put them into the game (`fest`/`fest_dreh`). The built ISO is SHA1-identical to the state before.
- New route field `flugwege`: the corridor openings along fly chains (collision and AI) as they were computed before. Without the field the export derives them from the rings. If you move rings of a track that has `flugwege`, delete the field so the corridor follows.
- `tools/flugkorrektur.py` stays as a check tool (`streckenpruefung.py --ringe`). The sections above about the ring correction in the export and the write-back are outdated.

## Fly paths in the editor, warning about old code (18 Dec, 1.0.1)

- **Fly paths in the export:** Stored `flugwege` apply as before. New: a ring chain whose closest ring is farther than `FLUGWEG_NAH` = 30 from every point of all stored paths (a chain added later in the editor) gets its gap computed from the rings as before. Previously it got none. For all 13 tracks with `flugwege` the result is unchanged (closest ring at most 12 away).
- **Fly paths in the editor (Objects mode):** A "Fly paths" box shows, per stored path, how many rings of its chain lie outside the gap (distance to the line larger than `half_width`, 18). Those rings get a red circle on the map; the stored gaps are drawn dashed.
  - "recalculate" removes the stored entry; at the next build the export computes it from the rings as they are then. "recalculate all" deletes the field.
  - The first time a dash ring is moved on such a track, a hint appears.
  - Already in the release state, several tracks have rings up to about 150 outside their gap, because the gaps still come from the rings before the old correction (Toxic: 4 and 9 rings).
- **Old code:** When a job (`BOOST.exe --run …`, also `work/tutorial/tutorial_start.py`) starts in a folder whose unpacked code (`boost/.aus_exe`) is older than the exe's code, `exe_entry.py` writes a warning into the log and sets `BOOST_CODE_ALT`. If that job is the BOOST server, the main page shows a brown bar (`/api/status` → `code_alt`). Only a normal start updates the code, as before.

## Reading several games at once (18 Dec, 1.0.1)

User: “then I can start all ISOs at once.” (finding 6 of 14 Dec)
- “Read disc image / ROM …” opens the file dialog with multi-select (Ctrl/Shift). One file: as before (also reads an already read game again).
- Several files: one job `spiel_mehrere` (`spiele.py mehrere <list>`). BOOST recognises each file first; the list shows at once below the buttons (→ new, • already read and skipped, ✘ not recognised or Sonic Riders). The job then reads them one after another, progress “Spiel i/n (x %)”; if one fails, the others go on. A ✔/•/✘ summary ends the job.
- Dropping disc images onto the window does not work: the browser hands over file contents, not paths (not an option at 1.4 GB per disc).

## Triangle warning calibrated on the originals (18 Dec, 1.0.1)

Laptop finding: copies of the originals warned "too many triangles" although they run. Cause: `boost.check_track` compared the WHOLE track with a fixed 60,000, and Digital Dimension, Green Cave, Ice Factory, SEGA Carnival and Red Canyon are above it. User: "Can we check the original tracks for triangles per world part and rebuild the warning on that basis?"
- Measurement `work/veroeffentlichung/dreiecke_originale.py` (table `.md`): per world part (node letter +0x73 or 0xA7 chunk), per view (area ± 1 + always, second set counted as always = upper bound), whole track.
- Limits in `tools/weltenteile.py` `ORIGINALE` (editor: `WELT_ORIGINALE`, same numbers):
  - View: yellow above 37,717 (95 % of the original views), red above 49,978 (Digital Dimension).
  - World part: note above 30,744 (SEGA Carnival).
  - Whole track: above 76,700 (Digital Dimension).
  - The texts name the comparison with the original.
- Copies and originals (`basis_original` / `original`) no longer warn about the whole track.
- The editor applies the limits to older `weltenteile.json` too (`weltEichen`).
- The build target `weltenteile.BUDGET` (35,000 / 45,000) stays, so builds stay bit-identical.

## Hint "read the game again on its own" for another version (19 Dec, 1.0.1)

Laptop finding: Mementos reported "other version" for 6 P5R parts. Cause: an old project folder with a library from 15 Dec. build_mementos changed on 16 Dec, and the parts are computed when the game is read. The multi-selection skips games already read, so the library stays old.
- User: "We need the hint to read it again." No automatic rebuild.
- `bauanleitung.neu_einlesen_text(keys, en)` names the games of the files with another version: "Tip: read X again on its own in the "Library" tab (not in a multi-selection), then load the recipe again and rebuild. If the note stays, your copy of the game is a different version." For Sonic Riders: "convert again (Choose ROM …)".
- The hint appears in three places:
  - in the import log, after the WARNUNG;
  - in the result line "≈ … built, but …";
  - in the check view before building, as `neu_einlesen` in /api/bauanleitung/hochladen, for a single recipe and in the table for several recipes.
- English: the API returns the English text, and LOG_EN translates the log lines.
- A build with MUSIK_JSON reads the ADX from the folder of that JSON (`build_overclocked.musik_ordner`, track card 19 Dec).

## Boundary in the editor = boundary in the game (19 Dec, 1.0.1)

User, 19 Dec: the track editor must always show exactly what ends up in the game. Cause: Data Highway, cp 168, where the inner boundary of an S-bend crossed itself and CPUs got stuck.

- **One calculation for both:** `tools/begrenzung.py` → `kanten(route, src)` returns the wall edges exactly as the export builds them: smoothed line (one point every 9 Riders units), wall distance, edge wall at the floor, free and deleted edge points (`kl/kr/ol/or`) and the cut. Where a wall crosses itself it ends at the crossing point and carries on from there; the loop behind it is dropped, the crossing point is a point of its own.
- **Editor:** draws the walls via `POST /api/begrenzung {strecke, route}` from this calculation, also for the unsaved state. Each crossing point is an orange diamond. While it recalculates, the old line stays faint. Without BOOST the editor draws per route point as before.
- **Limit:** the floor comes from the saved level. Unsaved ramps and cut-outs change the wall only after saving.
- **Time:** dragging edge points about 0.8 s (floor cached), widths, route points and rings about 6 s (floor recalculated).
- **Check:** every export writes `strecken/<o>/begrenzung.json`. `work/release_1712/v101/begrenzung/editor_gleich_export.py [--port 8799]` compares the calculation, the answer to the editor and the export. As of 19 Dec: all 16 tracks equal, the stage archives byte-identical to before.

## 11. Music system

Stage music is started in `InitGame` with `ADXT_StartFname(handle, name)` (DOL `0x8009A564`). The calls are REL relocations and can be redirected:

| Site (US static) | Situation |
|---|---|
| `0x8083CEE0` | race stages 1–16 (`r20` = stage, `r14` = BGM index; `0x18` = Hang-On) |
| `0x8083CF10` | battle stages 17–19 |
| `0x8083CF3C` | other modes |
| `0x808F2790`, `0x808F27B8` | stage music resumes after the invincibility song |

Our selection (as in DX/TE): A held = original, D-pad = that slot, nothing (or an empty slot) = random song from the stage's pool. Lookup table in the mod section, one 24-byte entry per key 0–27 (key = stage 1–19, 19 + region for variants): `+0` name Right, `+4` Left, `+8` Down, `+12` Up (0 = empty), `+16` pool pointer, `+20` pool count; pool entries = name pointer or 1 = original. The Hang-On BGM stays untouched.

The TE decomp (`custom_music.cpp`) uses file index (stage−1)×4 + direction with Right/Left/Down/Up = 0/1/2/3. Song **names** are not in the game code – the course images (`courseimg_01`–`16`) are the place to show them (they are byte-identical in US and SR Future).

### 11.1 Game music from the user's own discs (part B, B1: 2026-12-09)

Songs of other games are to serve as sources in the music editor. The music is never copied or passed on: the project only keeps a **reference** (game ID, path inside the disc, file size); it is read from the user's disc every time.

- **`tools/musik_spiele.py`** (Python): finds GameCube images (`.iso`/`.gcm`) in the music folders (`boost/config.json` → `musik_ordner`, else the folder of `rom_us` and its parent), lists ADX/AST/AFC files through the disc's file system (`gcm.read_fst`) and reads one file straight out – nothing is unpacked. Cache `work/musik_spiele.json`. Every image is listed on its own because mods often keep the game ID (Double Dash Extended = GM4P01). `finden(verweis)` looks for an image with the same ID that holds the file with the same size.
- **`tools/musik_formate.js`** (browser + Node, object `MUSIK`): `detect`/`decode` → `{rate, channels: [Float32Array], samples, loop, loopStart, loopEnd, format}`.
  - **AST** (`STRM`, Twilight Princess, Mario Kart Double Dash): header 0x40 (+8 coding 0 = ADPCM / 1 = PCM16, +0xC channels, +0xE loop 0xFFFF, +0x10 rate, +0x14 samples, +0x18/+0x1C loop, +0x20 block size), then `BLCK` blocks (size per channel, 0x20 header, channels one after another).
  - **AFC** (Wind Waker, Sunshine): header 0x20 (+0 data size, +4 samples, +8 rate, +0xA bits 4, +0xC 16 samples per frame, +0x10 loop, +0x14 loop start), 9-byte frames (byte 0: high = scale exponent, low = predictor index into a fixed table of 16), 2 channels frame by frame.
  - **ADX** through the existing `tools/adx.js`.
- **Verified** on real files (MKDD AST PCM, TP AST ADPCM, TWW AFC, Sunshine AFC, Riders ADX): lengths = header, no clipping, smooth signal, no jumps at AST block borders; 215 s of AFC in 77 ms. Music on the user's discs: TWW 76 AFC, TP 127 AST, MKDD 38 AST, Sunshine 1 AFC, Sonic games ADX. Metroid Prime has 149 `.dsp` (not supported yet).
- **Next steps:** B2 BRSTM/BCSTM/BFSTM and Zero Gravity (ADX in CVM), B3 tab "From a game" in the music editor, B4 `musik.json` reference only + notice when the game is missing, B5 sequenced music player (JAudio).

---

- Addendum 2026-12-12 (music editor, 5 slots): five rows per region, 1-1 … 8-5. r-1 = hero stage (key "01"), r-2 = Babylon stage ("09"), r-3/4/5 = "<r>X/Y/Z" (game keys 20–43, `patches_us.music_keys`; the build takes every key from musik.json). Next to the slot number is the name of the track on the slot from `strecken/zielplaetze.json` (for 1/2 the original or "replaces …"). Keys and file names (M01XR.ADX …) are unchanged, so musik.json stays valid; battle rows stay. Viewed in the test BOOST (40 slots + 3 battle). Songs on slots 4/5 not yet heard in the game (assumed, not confirmed).
- Addendum 2026-12-12 (song library): every converted song is stored once in `musik/lieder/<id>.ADX`, listed in `musik/lieder.json` (`{version, lieder:{id:{name, spitzname?, fav?, gruppe, seconds, loop, bytes, source, quelle?, schnitt?, herkunft?}}}`). A slot still gets a copy `M<key><R/L/D/U>.ADX` (what the build reads) and remembers the song in `slot.lied`. On first open all existing slot songs are copied into the library once (progress bar, identical songs once). Clearing a slot keeps the library song; deleting from the library is its own ✕ button (slots keep their copy). Source files in `quellen/` are only deleted when no slot and no library song uses them. Nickname and favourite (star) per song like the models: nickname big, original name small below, search finds both, favourites first, filter "only favourites"; the slot shows the nickname. Stored directly in lieder.json (only the music editor writes it, so no server merge needed). Song dialog: section "From the library" with search, group, play, "Use". "Import folder …": every MP3/WAV/FLAC/OGG/M4A of a folder, 48 kHz, loop via LOOPFIND (quality ≥ 0.75, else no loop with 2 s fade-out), level −1 dB; originals in `quellen/lied_<id>_<file>`; group = folder name; existing ones skipped; can be stopped. "Import game …": BOOST lists GameCube images with music (`GET /api/musik/spiele`, `/api/musik/dateien?pfad=`, `/api/musik/datei?pfad=&datei=`; only images from `musik_spiele.spiele()`), button "Add a folder with games …" (`POST /api/musik/ordner`, stores `musik_ordner` in config.json). Choice with filter/all/none; the game's own loop is used, else LOOPFIND. Game songs keep only a reference `herkunft {id, datei, groesse}` and no source file; they stay on the PC and never go into recipes. Test: `Musik-Editor.html?musikordner=<name>` works on `musik/<name>` instead of the real folder. Checked 2026-12-12 with a test copy: migration of 6 songs, star, nickname, use on a slot (file identical), clear slot, game import S2/S3 from Sonic Riders (USA) with game loop, folder import of 2 MP3 with found loop. Open: a song on several slots is stored several times in the ISO (deduplication would belong in build_overclocked.py).
- Addendum 2026-12-12 (B2: Wii, 3DS, Wii U): `tools/musik_formate.js` now also reads BRSTM (Wii, "RSTM", BE), BCSTM (3DS, "CSTM", LE), BFSTM (Wii U, "FSTM") and GameCube .dsp (Metroid Prime; ...L.dsp + ...R.dsp = one stereo song). All DSP ADPCM (8-byte frames, 14 samples, 8 coefficient pairs per channel) or PCM16/PCM8, blocks interleaved per channel, loop from the header; more than 2 channels -> the first two. Tested: MM3D Field, MKWii n_casino_n, MK8 BGM_MENU_WIFI, MP crash-ship-3. `tools/musik_spiele.py` finds: GameCube .iso/.gcm (FST), Wii .iso/.wbfs/.rvz/.wia/.gcz/.ciso (DolphinTool `header -j`, `extract -l -g` lists, `extract -g -s <file>` fetches one file into a throwaway folder in work/), 3DS .3ds/.cci/.cxi decrypted (importkette.RomFS; .cia does not work), Wii U game folders (content/**, also one level below the chosen folder). CRI .cvm on Wii discs (Zero Gravity, Image2.cvm 1.3 GB) is unpacked once, only the music (101 ADX, 443 MB) stays in `work/musik_cache/<ID>/<cvm>/`, file names like "Image2.cvm/B01A.ADX". Cache work/musik_spiele.json with version field v=2. OoT 3D has only 1 BCSTM, the rest are 119 sequenced songs (CSEQ in QueenSound.bcsar) -> like N64 only with an own player (later, B5). Game songs go into the library as references only (`offen: true`, `herkunft {id, datei, groesse, pfad, paar?}`); playing decodes straight from the game, conversion (autoConvert, game loop) happens when a slot is filled. "Import game ..." only adds references. BOOST link: `/api/spiel/einlesen` calls `musik_spiele.merken(pfad)` -> config.json `musik_abbilder`; on open the editor syncs every remembered game once (`LIB.abgeglichen[pfad]`) and adds its songs as references; deleted game songs are kept in `LIB.entfernt` and do not come back. Games read in earlier were not remembered -> add them once via "Import game ...". `MUSIK_LOCK` in boost.py: one music request at a time. Tested 2026-12-12 with a test copy and temporarily remembered games (config.json restored): 4 games -> 440 references, playing Wii/3DS/Wii U/DSP pair, MM3D song on slot 1-2 (converted with loop 4.03 s), deletion persists after reload. The "Disc-Abbild / ROM einlesen" button itself was not clicked through (file dialog); merken() checked from the command line. Open: importkette takes SMDH language 2 = French for 3DS titles (German would be 3); the music list shows the file name instead.
- Addendum 2026-12-12 (slot A + multi-select): slot A can be filled freely in the music editor (user: own tracks need not match the original music). Key `<key>A` in musik.json, file `M<key>A.ADX`; empty = original, ✕ brings the original back, "▶ Original" can still be played. Intended: an A song also replaces the original in the random choice without a button. In the game A only works once the strecken-tests session has changed patches_us (table entry 28 instead of 24 bytes, +16 = A name, A branch with an empty name -> original; request sent 2026-12-12). Until then the help text said so; since 2026-12-12 slot A is in patches_us and checked in game according to the track session (note removed). Variants X/Y/Z: the pool holds the variant's A song instead of the original, not the A songs of Hero/Babylon (user decision 2026-12-12: keep it that way). Song library: a tick per song, Shift+click ticks every visible song in between, "Delete selected (n)" with a question (names, number of used slots; slots keep their copy), progress from 20 songs. Deliberately no "select all" button (user: single songs, not a whole game). The bar is always visible so the list does not jump at the first tick. Both checked 2026-12-12 in the test BOOST with a test copy and the mouse.

- Addendum 2026-12-12 (build, same song only once): `build_overclocked.music_slots` compares the slot files by size + SHA-1. Slots with identical bytes all get the file name of the first slot, so only that one file goes onto the disc or into the quick-swap folder. Bytes decide, not `slot.lied`: the same song with another cut is another file. **Confirmed (offline):** the lookup table has its own name pointer per key and direction, and equal names are stored once (`_music_data`). With `01R = 02R = 01XR = M01R.ADX` all three entries point to the same address; `ADXT_StartFname` only takes a name. Variant pools still list a shared song several times (same random weighting as separate copies before). Applies to US and Future, ISO and quick swap. `musik.json` / `musik/` are not touched. State 2026-12-12: 76 slots, 76 distinct files, nothing saved yet. **Assumed:** a shared song plays on both slots in the game (not heard, no duplicate in musik.json yet). The FST overlap check applies to ISO builds only and is due at the next ISO.

- Addendum 2026-12-12 (slot A freely assignable, `patches_us`): table entry 28 bytes, `+16` name A (0 = original), `+20` pool pointer, `+24` pool count; `DIR_ORDER = "RLDUA"`. A held → A song, empty A → original (own branch, no random). Random pool: stages 01–19 = own R/L/D/U + A; variants = hero + babylon R/L/D/U + variant R/L/D/U + the variant's A instead of the original. **Confirmed in game (test Dolphin, `work/musik_a_test/a_test.py`, test assignment via `MUSIK_JSON`):** VAR_SELECTED after loading, A held via PAD_HELD: stage with A song → A song; stage without A → original; stage with only A → A song with and without A. Playback itself not listened to. Deduplication in the test build: 2 slots share a file, 17.2 MB saved.

### 11.2 Music in recipes (part B, B4, 2026-12-12)
User decision: "option 1, only the name as a hint". Music belongs to the **course-menu slot**. A recipe carries the music of its track's slot as it is assigned **at export**; if the user swaps songs, the next export takes the new state.
- **`tools/musik_rezept.py`** (BOOST session):
  - `ausfuhr(platz)` → manifest fields `musik` + `musik_spiele`.
  - `pruefen(m)` is a positive list: direction R/L/D/U/A, kind spiel/eigen, name, game reference, cut. Anything else is refused.
  - `scan(zip)` reports ADX, MP3, OGG, FLAC, WAV and BRSTM headers as well as the paths "musik/", "quellen/", "lieder/" and drive paths.
  - `einspielen(manifest, platz, strecke)` writes **musik/rezept_offen.json**.
- **Game song:** `{id, datei, groesse[, paar]}` + cut (incl. loop) + name. Only for real discs; **SR Future (id FUTURE) is a mod and goes as a name only.**
- **Own file:** only the name, without file ending and path, at most 80 characters. No file, no hash, no source/quelle.
- **Receiver:** the import writes only `rezept_offen.json`, never musik.json (an open Musik-Editor would overwrite it). The build does not read that file, so the original music plays until a song is assigned.
- **Musik-Editor** (`offenLaden`, `offenCell`, `offenErzeugen`):
  - It checks game entries via `/api/musik/finden` (`musik_spiele.finden`). If the disc is there: "Make it" or "Make all … from your discs", otherwise "missing – game … not found".
  - It shows own entries as "missing – assign your own file". Each assignment or ✕ removes the entry; when none is left open, the file goes away.
  - A song already on the slot stays; the recipe only shows as a hint.
- **Byte-identical:** songs are made as in the library, with the game's exact loop. The editor uses the recipe's cut only when it differs, because the cut is rounded to 0.1 ms.
- **paket_pruefen.py:** forbids audio file endings, audio headers and files from musik/ and work/. Part 3 checks every `bauanleitungen/*.boost` with scan + pruefen.
- **Open:** the three calls in `bauanleitung.py` (track session):
  - exportieren: fields musik/musik_spiele + scan;
  - manifest_pruefen: pruefen;
  - importieren: einspielen after `_platz_setzen`.
- **Checked:** the export of all 40 of the user's slots passes `pruefen` (63 game references, 118 name only). Fake recipes with ADX/ID3/paths are caught. Import into a copy, then "Make all": 3 SA2B/Heroes songs **byte-identical** with the sender's original; own file assigned, hint dropped, DE/EN.

- **Addendum 2026-12-12 (built in):** The three calls are now in `tools/bauanleitung.py`, after the track session released it; backup `work/umbenennung_sicherung/bauanleitung_vor_b4.py`, VERSION stays 3. Export of `sunset_neu_bau` to a test file: test build bit-identical, 5 songs in the recipe (references to Heroes and SA2B), `manifest_pruefen` passes. A music path in a recipe is refused. Import branch with a test music folder: if the track is on its slot the songs are noted, otherwise only the hint. The 8 existing recipes still pass. The user's zielplaetze.json and musik.json are unchanged.

## 12. Minimap and stage name images

- File `<stage>T<lang>` (`E` = western, `J` = Japanese), group `0x3ED`, texture archive with two images: `St<nn>_Map` 128×256 C4 (minimap) and `St<nn>_Name_E`/`_J` 256×64 C4 (stage name at race start); palettes RGB5A3.
- `CourseMap_Task` (US = *PAL* `0x80818A58`) draws the players with a per-stage table of 19 × 28 bytes at `gcoau32CharaColor + 0x16F8 + 0x104`; `r27 = base + 0x1C × (stage−1)` via `add r27,r27,r0` at `0x808195CC` (**CR0 is still live there** – the following `bne` uses it).
- Entry: f32 A, B, C, D, then 3 × 0. A player at world (x, z) sits at texel `((A − x) · 128 / B, (C − z) · 256 / D)`. Checked against St01/St03 (a few texels).
- Original map style (palette of `St01_Map`): area grey (68,68,68, alpha 145), white edge, cyan start line; road about 7 texels wide.
- Own minimaps for variants: wrap the `"%dT%c"` sprintf (`"1TE"` → `"1XTE"`), clear the variant flag in the mission sprintf, and point `r27` at an own table. Built, **in-game test pending**.

---

## 13. Code patching technique

### 13.1 Mod section in a free DOL text slot

New code and data go into an **extra DOL text section** placed where the arena used to start (`0x8022F000`, currently `0x3400` bytes; first free text slot, T3 on a Future disc). `OSInit` is patched so the arena starts behind it:

| US address | Original | Patch |
|---|---|---|
| `0x80009B80` | `bne` (use `BootInfo->arenaLo` if set) | `nop` (always ours) |
| `0x80009B84` | `lis/addi __ArenaLo` (`0x8022EFC0`) | mod section end |
| `0x80009BBC` | `lis/addi _stack_addr` (`0x8022CFA8`, used when no debugger is present) | mod section end |

The arena start must be 32-byte aligned (and its low half must not have bit 15 set, for a simple `lis/addi`). With `0x3400` bytes the arena starts at `0x80232400`.

Failed alternatives:

- Overwriting "unreferenced" Sofdec code at `0x800B6DC0` broke the intro video (reached through a computed pointer).
- Code in the stack area (`0x8021D000`) is zeroed before `main` runs.

Our mod section layout (for reference):

| Offset | Content |
|---|---|
| `+0x000` | system language |
| `+0x080` | stage variant sprintf wrapper |
| `+0x180` | music selection |
| `+0x300` | section stub (+ path ride call) |
| `+0x5F0`–`+0x5FC` | variables (variant flag, selected song, section list, ride list) |
| `+0x600` | section boundaries |
| `+0x800` | music tables and names |
| `+0x2000` / `+0x2400` | path ride code / trigger lists (x, y, z, radius², path id = 20 bytes) |
| `+0x2C00` | course menu code, `+0x2D00` Grand Prix code, `+0x2DD0` GP table, `+0x2E00` main menu code, `+0x2FF0` menu flag |
| `+0x3000` / `+0x3100` | minimap code / table |

### 13.2 Patching `_Main.rel`

`_Main.rel` is relocated at runtime (US: loaded below `0x80800000`, e.g. module base `0x80400D40` → runtime = static − `0x3FF2C0` in one session). **Never use absolute REL addresses in mod code.** Techniques:

1. **Retarget an existing relocation:** a `bl` to a DOL function (module 0, `R_PPC_REL24`, type 10) – change the relocation's target to our DOL code. Used for `sprintf`, `ADXT_StartFname`.
2. **"add":** an intra-module `bl` (no relocation) gets a new module-0 REL24 relocation pointing into the DOL.
3. **"replace":** any instruction becomes `bl` (`0x48000001`) plus a new REL24 relocation into the DOL; the hook executes the replaced instruction itself. The site must not already carry a relocation.
4. **"word":** a plain instruction swap without relocation (e.g. `li r0,4` → `li r0,2`).

Relocation tables are parsed per imported module; the module-0 table needs rebuilding when entries are added (opcodes 201 nop, 202 section, 203 end).

Inside hooks:

- **Load offset from LR:** `mflr r12` minus the static address of the call site + 4 gives the module offset; add it to static REL addresses.
- **bss variables** of the module (`geGame_Mode`, `gpsPath`) are found by decoding the relocated `lis/lwz` or `lis/addi` pair of a known instruction at runtime.
- **Register/CR caveats:** keep every register the following original code relies on (e.g. `r5` = buttons at `0x80939668`). If CR0 is live at the hook (minimap: `cmpwi` before, `bne` after), compare in CR7 (`cmpwi cr7,…` / `beqlr cr7`). `addi rD,r0,imm` means `0 + imm`. A "replace" hook must reproduce the overwritten instruction on the path that returns to the original code.

### 13.3 Debugging

- Find REL sites by instruction patterns in the US REL (e.g. `lbz rX,0x347(r3)` + `lbz r0,0xD(r31)`; for the runtime offset search `8BA30347` and the next word).
- Show the module base: read once from (module base − `0x80000000`); Dolphin's "Invalid read from 0x00XXXXXX" then shows the base. static = PC − base + `0x80800000`.
- `dolphin-memory-engine` (Python) reads/writes a running Dolphin. Player data (runtime): player stride `0x1080`, position `+0xE8`, air `+0x984`, max air `+0x904 + level × 0x38`, level byte `+0x102E`. Other player fields we use: `+0x1E4` position (in the ride code), `+0x5E6` current course segment, `+0x5EC` path state, `+0x1032` gimmick state, `+0xA40` set by `InitPlayer`, `+0xC0` GP points. US runtime `gpsMapPortal` was at `0x80608318` (REL loaded so that `MapNodePortalBlockClip` sat at `0x8044A220`).
- Screen capture of Dolphin: record the desktop; capturing the Direct3D window itself delivered a stale image.
- PAL `_Main.plf` symbols help find functions; translate to US by searching the same code.

---

## 14. Dolphin HD textures

Dolphin loads replacements from `Load/Textures/<GameID>/` (any sub-folders) by name:

```
tex1_<w>x<h>[_m]_<hash>[_<tlut hash>]_<format>.png / .dds
```

- `<hash>` = XXH64 (seed 0) of the **base level's raw texel data** as the game loads it (tiled GC layout, padded to whole blocks).
- `_m` if the texture has mipmaps.
- Palette formats (C4 = 8, C8 = 9, C14X2 = 10): plus XXH64 of the palette **range the texels actually use** (entries min..max index, 2 bytes each).
- `<format>` = GX format number (e.g. `14` for CMPR).
- Recomputing this offline works: checked against an existing pack (menu 48/56 hits, also CMPR with mipmaps in stage archives). This allows HD images for own textures without dumping them in Dolphin first.
- Packs are matched per game ID: a mod with its own ID needs a folder for that ID, or a marker file `<GameID>.txt` inside an existing pack folder (we use the latter).
- Which folder wins when several packs contain the same name is **unverified** (we assume sorted order, first wins).

---

## 15. Compatibility with SR Future

How SR Future (and DX) work technically, as far as it matters for coexistence:

- `_Main.rel` is **byte-identical to the US version** in DX 2.1 and Future 1.2. Their changes are applied at runtime by a **Gecko code handler** inside the DOL: handler in the data area (`0x801066C0`), code list in DOL text section T2 (`0x8021CFE0`, section `0x8021CFA0`–`0x8022B300`), hook at `0x80006CCC`; the stack limit constant at `0x80010008` is moved to `0x8022B300`. The codes are mostly 32-bit writes and inserted-ASM codes.
- Future/DX DOLs are nearly identical (Future builds on DX). TE 2.3 is completely rebuilt (4 MB DOL) – **not compatible** with this approach.
- Future replaces all stage files, adds character files and removes story/event data; it only ships `TSGME` (English menus), has its own game ID, and an FST with directories.

How our patches coexist:

- Our mod section (`0x8022F000`–`0x80232400`) does not overlap T2; it goes into the next free text slot (T3).
- None of our DOL sites collide with Future's areas; no Future code lies within ±`0x600` of any of our REL sites, and none in our data/mod area.
- Because the REL is unchanged, our REL relocation patches apply to Future's REL unchanged.
- Differences for a Future build: no language detection (only `TSGME`), no main-menu changes, menu art built from Future's `TSGME`, no video replacement.
- Status: a combined build boots and contains Future's characters; full in-game testing is **pending**.

---

## 16. Recipes: sharing tracks without game data

A track folder holds two kinds of files:
- **Own work:** `route.json` (course line, objects, shortcuts), `bauplan.json` (which pieces lie where), `nachschritte.json` and the generated meshes (`*.npz`).
- **Made from game data:** `level.bin`, `tex/`, `sky.png`, `menu_preview.png`, `spielkollision.*`, `weltenteile.json`.

A **recipe** (`*.boost`, a zip) holds only the own work and a list of the library and ROM files it needs, each with its SHA1. Whoever loads it rebuilds the track from their own library.

In BOOST:
- **Save:** the "Save recipe" button on every track. The file goes to `bauanleitungen/<folder>.boost`.
- **Load:** drop the `.boost` file onto the "Tracks" section, or choose "Load recipe …". BOOST then shows what is needed, what is present, what is in another version and what is missing.

Command line: `python tools/bauanleitung.py export|import|pruefen …`.

### 16.1 Steps after baking (`tools/rezept.py`)

`baukasten.bake()` turns the build plan into `level.bin` and `tex/`. The build scripts then keep editing the baked track: collision and water marks, rails, models and areas from the track editor, and the sky picture.

Each of these functions writes its call to `nachschritte.json`, and `bake()` starts the list anew. Arguments equal to an entry of `route.json` are stored as a reference (`{"$route": "rail_paths"}`).

`rezept.abspielen(<folder>)` redoes bake plus all steps. For Moonlit Canyon this gives a bit-identical `level.bin`.

**Note:** build scripts partly create different tracks today than at the last build, because the code has moved on. So do not simply rebuild older tracks; add the steps afterwards instead.

### 16.2 Foreign triangles (`tools/herkunft.py`)

Some build scripts copy triangles of game levels into their own meshes:
- Babylon Garden's storm sphere
- Egg Factory pieces
- the Sand Ruins colosseum
- the Eggman statue (SA2B)
- the Master Emerald shrine (SADX)

Every such triangle carries three entries in the `.npz`:
- `herkunft_platz`: placement number, -1 = own triangle
- `herkunft_index`: triangle number in the source
- `herkunft_json`: per placement the source, a 3×4 matrix and the uv and colour rules

The matrix is fitted by least squares when saving and checked (`fehler` = largest vertex deviation).

In the recipe these triangles are emptied. When loading, they are rebuilt from the receiver's library. `python tools/herkunft.py [track]` checks all mesh files.

### 16.3 Checks

**When saving**, a test build runs in `strecken/_bauanleitung_probe`. Every file path read is recorded, so the list of needed files is made automatically. The export stops if
- the test build does not give a bit-identical `level.bin`,
- an own file is byte-identical to a library or ROM file,
- a required file is missing.

**When loading**, every file is checked:
- **missing:** stop.
- **other version** (different checksum): warning, the track is still built.
- **result:** at the end `level.bin` and the textures are compared with the sender's checksums.

`spielkollision.*` and `weltenteile.json` are made by the ISO build as always. `menu_preview.png` is rendered anew on load.

Test Moonlit 2026-12-05: export 105 KB. Import bit-identical, also under a new folder name. The stage files 2X/2XM/2XV exported from it are SHA1-identical to the original's.

### 16.4 Reading other games (`tools/spiele.py`)

Parts of a track often come from other games. The receiver reads **their own** games, in the “More games” area or with `python tools/spiele.py einlesen <iso | folder>`:

| Game | Source | Library |
|---|---|---|
| Sonic Riders | US ROM (“Convert US ROM”, `boost/convert.py`) | `original_*`, `_riders` |
| Sonic Heroes | GameCube image G9S?8P | `_heroes` (also parts of `seaside_hill`) |
| Shadow the Hedgehog | GameCube image GUP?8P | `_shadow` |
| Sonic Adventure 2 Battle | GameCube image GSN?8P | `_sa2b` |
| Sonic Adventure DX | GameCube image GXS?8P | `_sadx` |
| Sonic X Shadow Generations | Steam game folder | `_gens`, `_shadowgens` |

Per GameCube game: extract the disc to `work/iso/<game>/files`, `.one` archives (Heroes, Shadow) to `work/<game>_one`, then the readers for stages, models and textures, then catalogue and content index. The US ROM goes to `extracted_us/` (files + sys), where the ISO build and the track tools read it.

**Comparing by content:** every needed file is listed with SHA1 **and** a content hash (`inhalt`):
- PNG: the pixels (RGBA), independent of how Pillow/zlib write the file.
- JSON: without machine paths (`source`).
- Anything else: the bytes.

So any region of a game works as long as the needed parts are the same. If a file with the same content lies elsewhere in the library (`work/inhalt_index.json`), the import copies it to the expected place, e.g. `seaside_hill/tex/k1_umi02.png` from `_heroes/s01/tex/`.

If something is missing, BOOST names the game: “This track needs Sonic Adventure DX (GameCube)”. For this the recipe carries the list `spiele` and the menu slot `platz`. The slot is taken on import if it is free. An existing track can be replaced by the new version when loading.

**Residual:** `herkunft_rest` (float64) stores “stored minus rebuilt” for each foreign triangle. These are rounding rests of the matrix, at most 0.05 units and no game data. Only with them is the rebuild bit-identical; the export stops if it is not.

**Fan mods:** recipes only refer to original games. Moonlit Canyon took four textures from the SADX mod “Dreamcast Conversion”; they now come from SADX GameCube (`_sadx/textures/WINDY01`).

### 16.5 Derived images (`tools/abgeleitet.py`)

Some own track textures are computed from game textures: the glowing plants in Mystic Jungle (`gl_*.png`, brightened
and saturated from Heroes stg10) and the torch flame in Oasis Ruins (`flamme.png`, alpha from the brightness of Sand
Ruins `st05b_t_25`). They contain game pixels, so they do **not** go into a recipe. The build scripts record every
step in `abgeleitet.json` in the track folder (file, kind, source, parameters). On export, each image is recomputed
from its source and compared with the original (pixels must match, otherwise the export stops). Only the step goes
into the manifest (`"abgeleitet"`), and the source goes into the library list. On import, BOOST computes the images
from the receiver's own library. Recipe version 2.
Confirmed (2026-12-05): Mystic and Oasis rebuilt bit-identically in an empty probe project.
Purely procedural images (`augen*.png`, `dh_*.png`, `blitz.png`, `sg_wolken.png`, `master_emerald_eigen.png`) are
own work and stay in the recipe as files.

### 16.6 Reading Zelda 64 (`tools/zelda64.py`)

Ocarina of Time and Majora's Mask (N64 ROM, any byte order: .z64, .n64, .v64) share one engine.
BOOST recognizes them by the game code in the ROM header (`NZL?` and `CZL?` = OoT, `NZS?` = MM).
All formats are documented by the zeldaret decompilation projects.

- **File table:** dmadata, found by its first entry (0, 0x1060, 0, 0). romEnd 0 means uncompressed, otherwise Yaz0.
- **Scene and object tables:** they live in the "code" file. BOOST finds them by content: the longest run of
  (vromStart, vromEnd) pairs that are files. Stride 20 = OoT scenes, 16 = MM scenes, 8 = objects.
  Empty entries and up to 2 foreign entries in a row are allowed.
  - Pitfalls: in OoT every scene entry is also two file pairs (scene and title card). In MM an 8-byte table read with stride 16 also looks valid; these false matches are excluded.
  - The object table starts with empty entry 0, followed by gameplay_keep, field_keep and dangeon_keep.
- **Scenes:** header commands 0x03 (collision), 0x04 (rooms), 0x07 (keep object). Room command 0x0A is the room mesh (types 0 and 2; type 1 = prerendered, skipped).
  - Segments: 2 = scene, 3 = room, 4 = gameplay_keep, 5 = field_keep or dangeon_keep, 6 = object.
- **Display lists (F3DEX2):** VTX, TRI1, TRI2, QUAD, DL, ENDDL, texture commands, MTX.
  - G_BRANCH_Z (0x04, target from RDPHALF_1): levels of detail; BOOST takes the near, detailed level. Without this, two thirds of Termina Field were missing.
- **Textures:** RGBA16, RGBA32, CI4 and CI8 (RGBA16 palette), IA4, IA8, IA16, I4, I8; stored linearly, not in tiles as on the GameCube.
  - Segment 8 and higher (animated textures, eyes) cannot be read; those surfaces stay untextured.
- **Models:** per object file
  - Skeletons: limb table with child and sibling, joint position and display list.
  - Rest pose: from frame 0 of the first fitting animation in the same file. Frame 0 reads frameData[index] for static and animated values alike. Joint matrix = T · Rz · Ry · Rx.
  - Flex skeletons: G_MTX 0x0D000000 + 0x40·k = the k-th limb that has a display list.
  - Standalone display lists: valid command runs up to ENDDL that are not called from anywhere.
  - Link himself keeps his animations in a separate file, so he has no pose.
- **Names:** scenes and objects are named as in the decompilation tables (zeldaret `object_table.h`, `scene_table.h`), stored in `tools/zelda64_namen.json`, e.g. `szene_51_hyrule_field`, `objekt_014_link_boy`. The entry counts match the ROMs exactly (OoT 402 objects and 110 scenes, MM 643 and 113). MM scenes carry their internal names (Termina Field = `00keikoku`). The OoT test scenes 0x65 to 0x6D are missing in the PAL GameCube version.
- **Output:**
  - Places: `strecken/_oot` and `_mm/szene_XX[_name]` (visual) and `…_kollision` (collision).
  - Models: `models/objekt_XXX`; textures: `textures/objekt_XXX/`.

Confirmed (2026-12-05, top view): Hyrule Field (OoT 0x51) and Termina Field (MM 0x2D).
Confirmed (viewed): characters in rest pose, e.g. Skulltula, Stalfos, Great Fairy.

### 16.7 GameCube discs in Nintendo standard formats (`tools/gc_nintendo.py`)

BOOST now accepts **any GameCube ISO**.

- **Fixed games:** Super Mario Sunshine (`sms`), Wind Waker (`tww`), Twilight Princess (`tp`) and Mario Kart Double Dash (`mkdd`) have fixed entries, but only with their original ID (maker 01).
  - The same game code with a different maker, e.g. GMSE04 = Super Mario Eclipse: this is a mod. It is read as its own source `mod_<id>`, titled "… (mod of …)", and never mixed with the original. Mods are other people's work: use them locally only and publish nothing from them. A recipe that uses mod parts needs the same mod on the receiver's side.
  - Mods that keep the original ID (e.g. Double Dash Extended) are not detected.
- **Other discs:** they get the key `gc_<id>` and the title from the disc header. They are recorded in `strecken/weitere_spiele.json`.
- **Process:** unpack the disc → walk every file.
  - Yaz0 (also repeated) and RARC (also nested, Twilight Princess) are opened.
  - Textures: BTI, TPL and TEX1 inside J3D models. The GX decoder is written with numpy (I4, I8, IA4, IA8, RGB565, RGB5A3, RGBA8, C4, C8, C14X2, CMPR).
  - Models: J3D (BMD/BDL)
    - INF1: tree of joints, materials and shapes.
    - JNT1: rest pose, matrix = T · Rz · Ry · Rx · S.
    - DRW1: draw matrix = joint; for envelopes (EVP1) the vertices are already in model space.
    - SHP1: packets with a matrix table, PNMTXIDX / 3 = slot.
    - VTX1: positions, colour 0, UV 0.
    - MAT3: entries of 0x14C bytes, texture index at +0x84, material colour at +0x08.
- **Places:** stage models are also written as places: Sunshine `map/map/map.bmd`, Wind Waker `bdl/model*.bdl`, Twilight Princess `bmdr/room.bmd`, Mario Kart `*_course.bmd`.
- **Names:** texture names carry the archive and model as a prefix, so they are unique within the game.
- **Limits:**
  - Games with their own engines (Mario Party, Metroid Prime, Melee, Luigi's Mansion …) only yield what exists in these formats, often very little.
  - Collision: see 16.9.

Confirmed (2026-12-05, top view): Sunshine Delfino Plaza, Bianco Hills, Ricco Harbor; Wind Waker Outset Island (sea Room44); Twilight Princess Hyrule Field (F_SP121); Mario Kart Luigi Circuit.

| Game | Places | Textures | Time |
|---|---|---|---|
| Sunshine | 108 | ~24,000 | 3.5 min |
| Wind Waker | 647 | ~13,500 | 2 min |
| Twilight Princess | room models `bmd?/model*.bmd` in `Stage/*/R*.arc` | ~16,500 | 3.5 min |
| Mario Kart DD | 48 | ~5,400 | 40 s |

### 16.8 Original or mod: game ID plus checksum

- **Check:** when a GameCube disc is read, its SHA-1 (whole ISO) is compared with the Redump list (`tools/gc_redump.json`).
  - The list comes from "Nintendo - GameCube - Datfile (2019)" on redump.org and holds only names and checksums, no game data.
  - The checksum is remembered per path, size and date in `work/pruefsummen.json`; the first calculation takes a few seconds.
- **Match = original:** a known game is read under its fixed key, any other game as `gc_<id>`.
- **No match = mod or modified disc:** it is read as its own source `mod_<id>_<sha1[:8]>`, titled "… (mod of …)" or "… (modified disc)". Mods are allowed; they are never mixed with the original.
  - The checksum reliably separates mods that share an ID: Riders DX and Riders US, Double Dash Extended and Mario Kart DD, Eclipse and Eclipse Co-op.
- **Riders base** ("Choose ROM"): it must be the unmodified US disc. GXEE8P with a foreign checksum (e.g. Riders DX) is refused.
- **Caution:** a bad dump or a trimmed image also counts as "modified".

Tested (2026-12-05): the originals Riders US, Sunshine, Mario Kart DD, Luigi's Mansion, Heroes, Wind Waker and Twilight Princess were recognized. Riders DX, SR-Future, Double Dash Extended (two versions), Eclipse and Eclipse Co-op were recognized as mods.

### 16.9 Collision from GameCube games

Every collision file is also written as a place `<name>_kollision`. Each triangle gets its surface type `kol_xxxx` as its material; the colour is derived from it.

| Game | File | Layout |
|---|---|---|
| Mario Kart DD | `.bco` (tag "0003") | header +0x20/+0x24/+0x28: triangles, vertices, end. Triangle 0x24 bytes: u32 a, b, c; surface at +0x18, variant at +0x19 |
| Sunshine | `map/map.col` | u32 vertex count, vertex offset, group count, group offset. Group 0x18 bytes (u16 surface, u16 count, …, u32 index offset); triangles u16×3 |
| Wind Waker | `dzb/room.dzb` | u32 vertex count and offset, triangle count and offset. Triangle 10 bytes (u16 a, b, c, property, group) |
| Twilight Princess | `kcl/room.kcl` | KCL prisms of 0x10 bytes (height, position, face normal and three edge normals, type). Corners: A = edge1 × face, B = edge2 × face; v2 = p + B·h/(B·edge3), v3 = p + A·h/(A·edge3) |

Confirmed (top view): Dino Dino Jungle, DK Mountain, Mushroom Bridge and Rainbow Road. The track shape is clearly recognizable.

### 16.10 Second track set: drivability and air (night of 2026-12-05)

**Start and lap counter.** The board jump at the start uses the same mechanism as the lap counter. `Action_Start` (PAL `0x80872A6C`) keeps the rider walking until player+0x102A ≠ 0. Only `ChackStartGoal` (PAL `0x8089F998`) sets that byte, when the rider moves from the last segment onto segment 0. A zero-length last segment therefore means no board and no counted lap. `schliessen()` now spaces the route points evenly. `flacher_start()` moves the start until the field behind the line is level, so riders no longer slide over the line before GO (which caused the board and the gate shock).

**Walls.** MKDD `.bco` files have no vertical triangles. Walls there are open edges plus steep slopes, and `wand_dreiecke()` turns them into wall strips. Exporter flag 16 means wall whatever the slope. Huge triangles are split to at most 40 units. Per-point `wo` limits the wall height where the course passes over itself.

**Air (`tools/set2_extras.py`).** Each track gets:
- up to 4 trick ramps (with a visible wedge),
- up to 2 fly ramps with dash-ring chains,
- up to 2 grind rails (path group 0xCA, 340 long, at the edge),
- 60–85 breakable barrels (0x822 from Splash Canyon),
- type signs (0x802).

Not yet verified in game.

### 16.11 Track from a game: own waypoints on a map (`tools/karte_aus_spiel.py`, 2026-12-09)

**What for.** Any library place can be the base of a track, also without its own driving line (Wind Waker, Sunshine, Zelda). In BOOST's "New track" dialog this is "From a game (own waypoints on a map)", which opens the window `Karte-aus-Spiel.html`.

**Steps.**
1. Search a place. The list shows every library place, grouped by name, with its triangle count.
2. BOOST makes a top view coloured by height.
3. Click waypoints (insert, drag, delete, label).
4. "Check" follows the floor between the points. It reports length, the scale for the wanted lap (default 3600 Riders units), height difference, gaps, edges, very steep parts and water, plus a check picture with a height profile.
5. "Create" writes `strecken/<folder>/spiel_quelle.json`, `verlauf.json` and `verlauf_linie.json`, takes a free slot and builds. The track editor opens afterwards.

**Building.** `konfig()` makes a build setting for `tools/build_set3.py` (look, collision, water plane, gap band, ramps and air as in the third set). "Rebuild" in BOOST sees `spiel_quelle.json` and runs `karte_aus_spiel.py <folder>`. The recipe only holds the game and place name, no game data.

**Verified.**
- Height choice: per step (length/1500) the floor closest to the previous height is taken (within 4 % of the length). Water counts only where no land lies above it. No floor: gap. A jump larger than one step: edge.
- Wind Waker collision files only number their materials (`kol_0000` …). The water/ground split by `kol_01`/`kol_06` does not apply there, so the collision is taken raw (`kol_roh`). Huge sea-floor triangles (> 20000) are dropped.
- Wind Waker sea rooms: models are in room space, the collision in world space. Room n sits at `((n-1) % 7 - 3, (n-1) // 7 - 3) × 100000` (x, z). Checked on Windfall (room 11, z −200000) and Outset (room 44). `versatz()` moves the look. Other games: moved only when the centres of look and collision lie far apart.
- Wind Waker draws its sea with its own renderer; it is in no room model. BOOST adds a flat water plane (`wasser_ebene`) with the wave texture from `res_Object_Title`. Grey textures are tinted blue.

- Stairs (`"glatt": [[a, b]]` in the course draft, waypoint pairs): `build_set3` lays the upper hull of the floor profile plus 1 as a rideable surface over the steps and removes the step triangles below it from the collision. The surface rises at most 0.45 (it starts earlier instead); only collision under the surface actually laid (between its ends, after splitting) is removed, plus steep pieces up to 15 above it. Verified in game: Windfall finishes on 2026-12-09 (laps 85/90/92 s); at the top of the stairs riders still fell off the side. Cause: at a kink of the line the band folded over on the inner side of the bend (two band pieces 1–3 apart, riders got under the upper one). Since the evening of 2026-12-09 the band's side direction turns gradually on stair tracks (`build_set2.rampen(weich=True)`: smooth the direction until the inner edge moves forwards everywhere). CPU test afterwards: laps 83/81/84 s, no more falls at the stairs (89 resets before), 8 resets remain at the west cliff (points 112/113).

**Assumed / open.** Stairs are not yet smoothed into ramps. Object bridges (e.g. Outset's rope bridge) are missing from the collision and are only bridged by the gap band. Windmill blades and other objects are missing. Not yet verified in game.

**Addendum CPU test runs 2026-12-09 (exporter, verified by test runs):**
- Side walls (`KANTEN_WAND`, `_edge_widths`): the corridor wall stands where the floor drops off beside the road instead of fixed at `wl`/`wr` (at least 7 away). Before, riders fell between the road edge and the wall (Mushroom Gorge, Rooftop).
- Before the first lap the game puts fallen riders back at the start gate's height (0x7D0). `build_layout` lifts the gate to the highest road of the run-up (+0.5). Bianco: gate 2.2 below the road, endless fall.
- Lap course: last course points beside or ahead of the start are left out. The closing segment must reach the line from behind, otherwise riders get no board.
- Lifting the course line does not change the respawn and pulls the line onto upper floors (City in the Sky, Oasis), so it is off.

## Persona 5 Royal (PC) as a source – 2026-12-12

- Tool `tools/p5r.py` (own code): `list`, `extract`, `info`, `import`.
- **CPK:** `tools/cpk.py` reads the files in `D:\Steam\steamapps\common\P5R\CPK\BASE.CPK`.
- **Encryption (verified):** only files whose TOC `UserString` is `CRI_CFATTR:ENCRYPT` are encrypted. That is 13,333 files, mostly GMD, GFS, EPL, BIN and DDS. The stored bytes 0x20–0x420 are XORed with the 0x400 bytes after them. They are decrypted before CRILAYLA decompression.
- **Models:** Atlus GFD, see the header comment in `p5r.py`. 207 of the 215 Mementos files parse completely.
- **Textures:** the GFS files only contain 8×8 placeholders. The real textures are in `MODEL/FIELD_TEX/TEXTURES/TEX<field>_00_00.BIN` (Atlus BIN: 0x100 header with name + u32 LE size, 64-byte alignment; DDS DXT1/5).
- **Mementos:** fields F090 (shared) and F091–F095 (5 themes). Parts 200–241 are corridor tiles on a 3200-unit grid (cm). Nodes `atari*` are the collision hulls (assumed).
- **Library:** the parts are in `strecken/_p5r/mementos_<field>`. Plan: `work/mementos/Plan_Mementos.md`.
- **Tiles (measured 2026-12-12):** cells are 3200×3200 around the origin. Openings are centred, 1200 wide, with the floor at 0 or 300.
  - Straight 206/209 (N0 S0), ramp 210 (N0 S300), corner 220 (N0 W300), corner 221 (N300 W0). Corners therefore always change height.
  - T pieces 230–232 and crossings 240/241 have mixed heights. There are also the halls 205/213 and the safe room 160.
  - **206 and 204 are dead ends:** an end wall stands at the S end, both visible and in the collision. 204 also has an object in the corridor. `build_mementos.versperrt()` removes such faces in front of used openings.
  - Untextured materials: `black` (black shell) and `code` (the diagonal glowing veins on the walls).
- **Track:** `tools/build_mementos.py`. The script assembles the tiles (list KURS) into a lap, solves rotation and height, and tints each theme via vertex colours. This produces the look, the collision and the centre line. It then calls `build_set3.bauen()` with its own track dict; build_set3 itself stays unchanged. Scale 1/14.3: corridor 1200 cm = corridor 2×42.
- **Play test 2026-12-12 (Strecken-Karte, 7-5 with lap switching):** lane switch 1 → 2 verified. Three fixes followed:
  - **CPU stuck spot at Riders (895, −21, 275) = p5r (12786, −300, 3929), cell (4,1), tile 209:** the cause is a deco object ("オブジェ") in the middle of the corridor with a collision wedge (0 → 500 cm high). Fix: `im_fahrraum()` removes steep faces near the driving line (< 420 cm horizontally, line + 60 … + 320 cm) for every drivable cell, the fork included. Afterwards there is no steep collision left in the driving room (checked offline, not yet in game).
  - **Black surfaces:** shadow decals `f090_shadow_*` (multiplied in the original) and glow cards `light_glow` (additive) show up opaque in Riders. Both are dropped.
  - **Purple hull shattered:** the uncapped bone arches took 26k of 30k. Now the arches get 12k (their own sub-budget), the whole purple hull 40k, red and green 20k each. This works because each camera draws only one map and the main map is empty. Red patches in purple are original (f090_blood_vessel).
  - Each camera draws only ONE map, so everything visible has to be in every hull (Strecken-Karte, WISSEN 10.28).
- **Robots on stage 7, cause in the code (2026-12-13, verified):** the robots read their model pointer from fixed gsStObj fields filled by SetArchiveBinary.
  - 0x1B6C uses +0x64/+0x68. The lap-switch maps live there (GetSet_Map +0x50/5C/68/74/80 + 4·i).
  - 0x1CFC uses +0x9C..+0xB0. DrawMap07_15_Task writes +0x98/+0x9C every frame, and the DD group 0x2B05 writes +0xA0..+0xB4.
  - Patch (12 words): redirect 0x1CFC to the free fields +0x124/128/12C/130/16C/170. Table in the note mementos_roboter_patch.md (main session's notes folder).
  - The Strecken-Karte still has to add it to patches_us.py.
  - Patch added (Strecken-Karte, patches_us COLDROBO_WORDS, 2026-12-13). The test copy loads on 7-5 and finishes the race. Counter-tests: Oasis 5-3 and Ice Factory run (verified).
  - The Shadows are back in the main state (0x1CFC, on by default, off with MEMENTOS_SCHATTEN=0). Their look and hit behaviour are not yet checked in game.
  - 0x1CFC loads with the patch but stays invisible (verified, Strecken-Karte run). Cause per the code (assumed): it is drawn through a vertex-animation work object built from the original model + GNV, and the appended model is missing from it.
  - Hence patch 2 EGGROBO (5 words): redirect 0x1B6C from +0x64/+0x68 to +0x144/+0x148. Table in mementos_roboter_patch.md.
  - Mementos is back on 0x1B6C. The main state stays without Shadows (MEMENTOS_SCHATTEN=0) until the patch is in.
  - Tooling: the PAL _Main.rel was extracted from the PAL ISO to extracted/files, so tools/plfsym.py works again.
  - 0x1B6C with EGGROBO loads but stays invisible on 7-5 (2026-12-13). Memory reading by the Strecken-Karte (verified):
    - There are 6 tasks with portal 0x41, the positions are right, and gsStObj+0x144/+0x148 are set.
    - On 5-3 the ghosts are visible and come from +0x144.
  - Archive comparison 5X/7Z (verified): model header, mesh sets, materials and DL format are the same. Vertex colours are 255 and the textures are opaque. iOnly/iMutiViewDrawObjEggRoboT do not check the stage.
  - Counter-test open: test_geist_7_5 (ghost model on 7-5) and test_schatten_kurz (short texture names, height 4, centred).
  - Counter-tests (verified): the ghost model is also invisible on 7-5 with the lap switch. Without the lap switch, Shadows, rings and items are visible (the map stays black then). Cause: stage 7 + lap switch, not the model.
  - Assumed: the object portal check fails; with the lap switch, rings/items are missing too. Live test requested (task+0x18 = 0x3F or gpsObjPortal = 0).
  - Portal test (verified): with the lap switch, gsaObjPortalType = C,B,A (gpsObjPortal = the map portal file with a 'B' box). Objects with 'A' stay invisible, rings and item boxes too. With gpsObjPortal = 0 all are visible. Fix: object letter 'B' when the lap switch is on (in the export, requested).
- **7-5 does not load with robot Shadows (2026-12-12 21:50, counter-tests by the Strecken-Karte):**
  - With the 6 objects 0x1B6C the race does not load, even without the model swap (original robot model). Without them it loads (verified).
  - File size is not the cause: look1 (4.51 MB) loads, the robot state (4.36 MB) does not (verified).
  - Assumed: the robot clashes with the lap-switch setup (0x67/0x6C instead of the 0xA7 map) or lacks something on stage 7.
  - Diagnostic copy without lap switch: work/mementos_strecke/test_roboter_ohnezone.
  - Lead (assumed): 0x1B6C has the low byte 0x6C, like the lap switch's map groups 0x6C. Oasis has no 0x6C group.
  - Remedy: Ice Factory robot 0x1CFC (src 11, variant 20, par [25, 55, 3] like the Oasis E-1000). build_mementos now uses it.
  - Test copy: work/mementos_strecke/test_roboter_1cfc (with lap switch). Probe export offline ok, 4.37 MB.
  - Load test 0x1CFC (2026-12-12 ~22:10): does not load either (verified). So the 0x6C lead is probably wrong.
  - New assumption: a copied robot group clashes with the lap-switch setup, or copies fail on stage 7 in general.
  - Next step: load the diagnostic copy test_roboter_ohnezone.
  - The main state without Shadows loads as quick swap 7-5 and goes into the ISO.
  - Until this is resolved, build_mementos only adds the Shadows with MEMENTOS_SCHATTEN=1.
- **Shadows as robot obstacles (2026-12-12 evening, user via the main session: "robot logic as in 5-3 for the ghosts"):** route.json now has 6 objects 0x1B6C (SetTask_EggRoboT), src 3 (group from Egg Factory), variant 10, par [15, 10, 3] like the Oasis ghosts, marked with `mementos_schatten`. A `model_swaps` entry is added with `kind` "level" and source `_p5r/schatten_sym900`: the hanging-arm SYM900 model, 1995 triangles, 3 textures, height 9 Riders (1.8 m), `centre` false (feet at the origin).
  - Yaw = atan2(−t) against the driving direction; whether the robot model faces +z is unverified.
  - The braking surfaces (`kollision_zusatz`) and the Shadows in the hulls are gone.
  - Offline: object_swap.place/swap on the stage-3 group works (1 group 0x1B6C).
- **Run look2 (2026-12-12 18:32), findings and fix:**
  - One Shadow is visible in 18-33-01, but full of holes: the alpha channel of the figure textures is not transparency. The textures are now opaque.
  - Black under the riders in purple: after reduction the hull had lost the floor in cell (6,1) and on the start straight. The library still had it; checked point-in-triangle every 150 cm along the line against the collision floor.
  - Fix: floor near the corridor (flat, ±40 cm from the collision floor, < 700 cm from the line) gets its own partial budget (red 5k, green 5k, purple 7k). After that, no gaps in any of the three hulls.
- **Shadows with hanging arms + braking (2026-12-12 late, user):**
  - **Skeleton of SYM900, verified by measurement:** each vertex has 4 weights (f32, summing to 1), then 4 indices (u8) in reverse order. With that, vertices sit a median 22 cm from their main bone's joint; in read order it is 96 cm. Bones are matched to nodes by joint position: inverse bind matrix (row form) inverted, (x, z, -y), hits the nodes at 0.0 cm. The file's u16 node numbers count differently from our node list.
  - **Pose:** upper arms and their descendants are rotated about the shoulder so the arm points 72° downward (Rodrigues). Then each Shadow is reduced to 1200 triangles, 6 of them.
  - **Braking:** route.json has a `kollision_zusatz` block with type 3 (offroad), 500 × 320 cm under each Shadow, 2 cm above the collision floor. Coordinates as in the hulls (P5R cm, without LIFT). The exporter (export_seaside, Strecken-Karte) still has to take the block over.
- **Shadows = model SYM900 (2026-12-12 late, user with picture: "not clouds"):** `MODEL/CHARACTER/ENEMY/SYMBOL/SYM900.GMD` is the field Shadow in Mementos: body haikai_mementos, masks, centre mask lasdan_kamen with cyan eyes. SYM901 is the Royal version with tentacles; SYM5xx/6xx are Palace Shadows, SYM100 a blob, SYM200 the Reaper.
  - p5r.py now reads weighted meshes. **Verified from the byte layout:** there is no count field before the triangles; after the attributes each vertex has 20 bytes of weight data (candidates are tested). Weighted vertices sit in bind space with Z up, hence (x, z, -y); rigid parts go through the node matrix. Result: T-pose, 208 cm tall.
  - **In the track:** 6 of them, each reduced to 900 triangles, standing on the rails, facing against the driving direction, no collision. Glow hulls and eye light cones are left out.
- **Look from the user's videos (2026-12-12 late):** vertex colours are measured from the videos (median of stills for wall, ceiling and floor, divided by the mean texture brightness). Green is now yellow-olive. Green glow lines are now red.
  - **Own rails:** two tracks, rails at ±220/±420 cm, sleepers every 150 cm; height from the collision at the corridor centre. The original floor rails are removed: reduction turned them into blobs, which is why the bones were missing in purple.
  - **Shadows:** 25 magenta particle clouds, three crossed quads each, no collision.
  - **Removed:** root decals lying flat on the floor (black band in red), foreign props and blood vessels in purple.
  - **Hulls:** red 30k, green 30k, purple 40k triangles.
  - The P5R ENV values (ENV029x) do not match the video for purple, so they are not used.
- **Rebuild 2026-12-12 evening (user: scale, dead ends as distortions, distortion before the finish, crooked start):**
  - Scale is 20 cm per Riders unit instead of 14.3: the corridor is now 60 instead of 84 Riders. A guide value, to be checked in game (`MEMENTOS_CM`).
  - New layout with 22 cells, lap 3299 Riders: fork, crossing 241 with two stubs.
  - Start and finish sit on a flat straight (2,0)/(1,0). **Verified:** the start used to lie in a corner, and every corner climbs 300 cm, so riders stood crooked.
  - **Distortion:** object `OBJECT/M091_002.GMD` (nodes Cylinder01/02 + wall with material shadow_tonnel; texture f091_tonnel01 holds the root pattern only in alpha; outer_red = red_zone with gradient f091_dk from TEX090_200). Own images: black roots on dark red, glowing red rim. One sits at the end of every stub (206 with end wall, collision kept), together with the twisted rails from 209 (nodes オブジェクト02/03, up to 12 m high). These rails are removed from the normal corridors.
  - **Distortion before the finish** in cell (0,1), centred in the cell, no collision, driven through. The type-12 zone sits at the cell's entry and exit (route points 115/122). New mapping: lane 1 = red (countdown + lap 1), 2 = green, 3 = purple.
  - Distortion parts are never reduced or cleared. Hulls: red 23k, green 23k, purple 40k.
  - Other candidates in OBJECT: M091_004 (outer_white), M091_100/M092_100/M093_100 (break_wall with atari = barrier wall), M090_004/M092_020 (long blood-vessel lines). Figures C0100 and C5101 have a skeleton; p5r.py now reads the skeleton block but still stops at attachment type 7 or a size error (open).
- **Run licht2 (2026-12-12):** green is now dark and matches red. Purple: the floor is visible and riders drive on it.
  - Remaining issue: at the crossing (cell 2,3) Sonic sat half inside a slanted slab. Cause: reduction merges vertices, which turned pipe and bone parts into big triangles from −93 to +147 cm above the floor.
  - Fix: `schneidet_fahrhoehe()` during the tile build and `fahrband_frei()` after reduction remove triangles near the line that reach from the floor (< +60) into rider height (> +100). Heights are measured against the collision floor (100 cm grid).
  - Result: 6–18 triangles removed per hull, none left offline. Not yet checked in game.
- **Lighting run 2026-12-12 (bilder_licht1):** red works (dark at the top, red floor). Green was too bright and even, because pure green reads much brighter → light (35, 165, 60).
  - **Verified:** in purple the riders drove under the floor. F094 has a hump at T pieces and crossings (230: up to 245 cm, 241: 151 cm in the centre) where F091 is flat. Elsewhere F094 sits about 20 cm higher throughout.
  - Because the collision comes from the red set, the fix is `boden_angleich()`: the other themes' visuals are pulled to the reference set's floor height. The offset comes from the floor grid of the atari faces (100 cm), full up to floor + 300, faded out by + 800.
  - Checked offline: purple has no floor faces above rider height any more (34, as many as red: edges and platforms). The F094 tube runs 650–700 cm below the stone walkway; that is original.
  - **Re-test 2026-12-12 (Strecken-Karte):** all switches work (1 → 2, 2 → 3, 3 → 1). The CPU finishes after 215 s without errors. Hulls at 40k/20k/20k load in Dolphin; the archive is 4.2 MB. Real hardware is untested.
    - The black spikes in green were `f093_light_glow`: green had been built before the glow filter existed. Rebuilt; no glow or shadow textures left in the hulls.
    - The switch waits until the zone is empty, so stragglers delay it (same behaviour as DD).
- **Layout 2 (2026-12-12, user: "a bit boring"):** the solver now also places T pieces (230–232) and crossings (240/241). It searches with backtracking until every opening matches in height and position. Unused branches are closed with dead-end stubs ("sack" = 206 with its end wall).
  - New in the course: a fork at the top (two ways; the line takes the lower one with a ramp), a kink in the middle, crossing 241 with a dip and two stubs, and a climb over three ramps on the left.
  - Lap 3302 Riders, 21 cells + 2 stubs. Editor check found nothing.
  - Measured: 241 has N/S at 300 and its centre dips to 0 (a dip, not an overpass).
- **Per-lap hulls (2026-12-12):** `build_mementos.py --spuren` → `strecken/mementos/spuren/<theme>`.
  - Sizes: red 15k, green 16k, purple 30k triangles; 43 textures in total.
  - Props are dropped (d_misc cans/barrels, fence f092_misc001, tomb cages f092_tomb01).
  - F094's bone arches (node "シェイプ01"; GFD names are UTF-8) stay unreduced. Plain cluster reduction broke them apart (test 2026-12-12).


## 17. Open questions / not yet verified

- Ramp `kind` = 2 as the reason why our ramps allowed no tricks (fix built, not confirmed).
- Vertical type-6 collision pairs (ny 0) – purpose unknown.
- Collision type 7 and other unlisted types/sub values – unknown.
- Path groups `0xCB` / `0xCC` – purpose unknown.
- Digital Dimension lap switching: confirm live in Dolphin (code has been read, see above); does it also apply on slots 7X/7Y/7Z?
- Item box loss when collecting two boxes in quick succession – cause unknown.
- Crash with 244 item boxes: draw buffer overflow suspected.
- Menu text storage format (text numbers `0x270`…) – not found.
- Grand Prix: 8-race cups fully played through; picture strip still 5 images; result/trophy for a third cup has no save space.
- Own minimaps for variant tracks – in-game test pending.
- Shrunk SFD videos – in-game test pending.
- Player position offsets: `+0xE8` (live tool) and `+0x1E4` (ride code) both noted – which structure each belongs to is not documented.
- Light effect hook in the main menu – built, test pending.
- Dolphin: which HD pack folder wins for duplicate names.
- Oversized disc images on real hardware beyond Swiss – not tested.
- Type gate variants, dash ring rotation direction, object heights in general – to be confirmed live.

---

## 18. Credits and external resources

- **Sewer56.SonicRiders** (github.com/Sewer56/Sewer56.SonicRiders) – archive format, LZ compression, object layout, object ids, item box attributes. Its compression code ports romhack's `sonic_riders_lzss`.
- **doldecomp/sonicriders** (github.com/doldecomp/sonicriders) – WIP decompilation of the US version.
- **Sonic Riders Tournament Edition decomp** (github.com/RidersBoulevard/sonicriderste) – C++ decomp of TE (US-based); `src/handlers/music/custom_music.cpp` shows the DX-style music selection.
- **sega-nn-gno-exporter** (github.com/Sonic-Riders-Tournament-Edition/sega-nn-gno-exporter) – Blender GNO exporter.
- **SonicRidersStageTools** (github.com/KidWizardOfTheWeb/SonicRidersStageTools) – Blender scripts for stage pathfinding / GNO vertex data.
- **RenderWareFile** (github.com/igorseabra4/RenderWareFile) – GameCube texture handling we followed for the GX decoders.
- **Sonic Riders mechanics guide** (spiderpit.neocities.org/resources/riders) – ramps, rings, turbulence, air.
- **dolphin-memory-engine** (Python package) – live memory access to Dolphin.
- **Dolphin Emulator** – debugging, HD texture loading.
- Related/compatible projects: Sonic Riders DX, Sonic Riders Tournament Edition, SR Future.

BOOST contains only its own code. It ships no game data: all game files are read from your own copy of the game.

- **Fog/light per track and the V4 swap** (14.12., `export_seaside.nebel_licht`):
  - route fields `nebel_stufe`, `licht_stufe` (whole light file), `nebel`, `hintergrund`; passed through build_import / build_mkdd / karte_aus_spiel / build_set3; kept by editor_schutz.
  - `sky_stage` equal to the base stage keeps group 0x82 in place (bit-identical).
  - Windfall (region 1) and Gorge (region 6) keep the sky/fog/light of their old regions 2 / 4.
- **Fixed KMP object models** (14.12., Toad's Factory, `build_mkdd.kmp_objekte`):
  - import_quelle `objekt_modelle` {archiv, texmap, ids: {id: {modell, kollision, boden_bis}}}.
  - Models are placed at rest pose; only the upward floor triangles of an object's own collision become road.
  - MKWii object names come from Common.szs/ObjFlow.bin (records of 0x74 bytes).
  - Toad's: crane platforms under P46–49 / P61–64, conveyor belts (replace the 0x15 fill), pistons, presses and bulldozers are visual only.
- **World parts trap** (14.12.):
  - Above 35 000 triangles the export splits the map into area chunks. On Toad's (3-4) most of the map then vanished in game.
  - Fix used there: route `weltenteile: {"sichtweite": 1000000}`.
  - Windfall shows no map at all in game (1-4 and 2-4, also without fog / all visible) → separate open bug.
- **Portal boxes are s16** (14.12.): Box coordinates are clamped to ±32 760. Windfall lies at z ≈ −50 000 (TWW room offset), so the camera is never inside a box and the area chunks (0xA7) are never drawn. Fix: an "immer" zone over everything, or move the track to the origin at build time.
- **optik_aus_kollision floors only** (14.12.): Only upward collision faces (n_y > 0.7) get a visible copy. Before, `abs` was used, so the Toad's tunnel ceiling got the road texture.
- **Editor check "Gap – no surface under the route"** only searches 300 level units up. A course line running straight under a ramp hump (Toad's P105/P135) is reported as a gap even though there is floor.
- **Fences out of level.bin** (14.12., build_set2): `zaeune_entfernen` is applied at build time (look + wall collision, the same mask as the exporter), so editor = game.
- **Fence loops** (tools/rand_schleifen.py): A fence line crossing itself within 12 points is cut at the crossing (zaun_teile, all build_set2 fence tracks). Walls get the same via `export_seaside._unfold`.
- **Shift to the origin** (14.12.): spiel_quelle.json `"verschiebung"` (level units). build_set3 moves look, collision, water and the line files on load. Windfall [0, 0, 200000]. Area A (start harbour) then still stayed undrawn (cause unknown), fixed with a weltenteile "immer" zone.
- **Termina T1** (14.12.): tall grass `z_tl_kusa_01` gets no floor (build_set2 `boden_optik` regex + `|kusa_01`); `kusa_02` is the lawn and stays. The fall at P4 already existed before.
- **Hyrule sky** (14.12.): route `sky_stage: 2`, `sky_replace: true`, `nebel_stufe: 2`, `licht_stufe: 2` = blue day sky. build_set2 `sky_png` prefers `route.sky_stage`; editor_schutz keeps `sky_stage`/`sky_replace`.
- **Gorge mushrooms G2** (14.12.): kcl_kmp reads the 8 GOBJ settings (`einst`); mushrooms einst[0] 0 red / 1 green. build_mkdd `objekt_modelle` supports `varianten`, `modell` lists and per-entry `archiv`. Mushroom collision made riders fall (domed caps), so the mushrooms are look-only; the bridge band carries the riders. New import_quelle `"band_linie": true` makes the band follow the line height per point instead of a straight slope. CPU 3 laps 1/1 clean.
- **Gorge walls G1** (14.12.): walls in the middle of the road at P23–24, P31–32 and P111, found with work/b3_rest/innenwaende.py and removed via `kollision_weg` outlines (`nur_waende` + `waende_weg`). CPU 3 laps 1/1 clean.
- **Mushroom Bridge B1/B3** (14.12.): the four "black cloud walls" are MKDD's morning mist planes `mk_mh_asamoya` (see-through in MKDD, opaque grey here). New build_mkdd course field `optik_weg` (regex on texture names, look left out), nokonoko = "asamoya". B3 red was the mesh count (452 > 450), now 441 (yellow). CPU: new 1/7 clean vs base 5/8 with bit-identical game collision; hangs mostly P11–19, base also hangs at P11 (1/8). Suspected noise / existing weak spot.
- **Dino D1 rail end** (14.12.): the user's grind rail (rail_paths[1]) runs just outside the left boundary and ends ~4 Riders beyond the wall line. New route field `schienen_enden_offen` (true or list of rail_path indices): export_seaside.schienen_enden adds an opener along the rail's last stretch (10 back, 40 ahead, half width 8) so the corridor wall opens there. Off without the field; kept by editor_schutz. Dino [1]: 18 wall triangles at P21–P24 removed, CPU 2/2 clean (no CPU took the rail).
- **Sky picker, tool part** (14.12.): editor_schutz HIMMEL fields + mark `himmel_eigen`. With the mark in the old route every builder takes sky_stage/sky_replace/sky/nebel_stufe/licht_stufe exactly from the old route (absence included) instead of the source; sky.png follows the route. Baukasten: missing sky fields stay missing, strecke_bauen sky.png from the old route. Without the mark bit-identical (checked Hyrule, Dino, Toad's).
- **Hyrule type signs** (14.12.): build_set2 course field `"schilder": False` → set2_extras sets no type signs (user: the black blocks can go).
