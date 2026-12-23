# BOOST – Builder Of Original Stages & Tracks

*Custom tracks for Sonic Riders (GameCube) – US version and Sonic Riders Future*

**[Deutsche Fassung → README.de.md](README.de.md)**

BOOST is a Windows tool to build your own Sonic Riders tracks, put them on the course menu, test them in Dolphin
and finally produce a playable ISO. It works only with **your own copy** of the game – this repository contains
no game data.

> **Status:** first public release – just in time for Christmas. Please report bugs via *Issues* (templates: track,
> BOOST, music, question). **Questions and bug reports will be answered after December 26.**

**Videos:** [Trailer](https://youtu.be/hQb_WCRcSJo) · [Setup guide – from your disc to a playable ISO](https://youtu.be/0cnhtVkjNEY)

## What BOOST does

- **Project from your ROM:** detects Sonic Riders US (`GXEE8P`) and Sonic Riders Future, unpacks the disc and puts
  the 16 original tracks with their models and textures into your library.
- **Track editor:** racing line, width and free track borders, sections, ramps with live jump arcs, grind rails,
  path rides, rings/item boxes/dash panels, draw surfaces, sky and colours, collision view and rider view.
- **Kit & library:** assemble tracks from library parts, import your own models (OBJ, glTF/GLB, binary FBX).
- **Read in more games (optional):** parts from other games you own go into your library.
- **Course menu with five slots per region:** slots 1/2 = originals (editable, reset any time), slots 3–5 for your
  tracks, Grand Prix with a custom cup.
- **Music:** up to 5 songs per track (A + D-pad), picked at the start. The included music assignment points to
  55 songs from your own *Sonic Heroes*, *Sonic Adventure 2: Battle*, *Mario Kart: Double Dash!!* and *Majora's Mask
  3D* (for Termina Field) – any region; "Make all" creates them. All other song slots are free for your own music.
- **Test without an ISO:** quick swap rebuilds only what changed; quick start jumps straight into a track in
  Dolphin; a CPU test run lets computer riders drive every track and reports crashes, hang-ups and falls.
- **Build the ISO:** new ISO with its own game ID for US and Future; HD textures for Dolphin if you want them.
- **Recipes (`.boost`):** share tracks without game data. A recipe holds only your own work plus a checksum list of
  the parts it needs. Whoever loads it rebuilds the track from **their own** games – BOOST checks the result is
  bit-identical.

## Quick start

Details: **[GETTING-STARTED.md](GETTING-STARTED.md)**.

1. Get `BOOST.exe` from *Releases* (one file, start it in an empty local folder – not in OneDrive) **or** run `python boost/boost.py` with Python 3.12+ (`numpy`, `Pillow`).
   SHA-256 of `BOOST.exe` v1.0.0: `eb0fc229cd5f91165cf9aa4f4543b90beaa0fec64fd27e2db43c82ba6158fcdc`
2. "Choose ROM …" → your Sonic Riders US ISO → "Convert US ROM".
3. "+ New track …" or drop a `.boost` recipe onto the window. The 16 tracks of v1.0.0: `BOOST-recipes-v1.0.0.zip` from *Releases*
   (16 recipes + `Musikbelegung.json`).
4. Design in the editor → "⚡ Quick swap" → "▶ Dolphin".
5. Happy? "Build US ISO".

## Tracks in v1.0.0

Every track is built on your computer from games you own. **All tracks need Sonic Riders (GameCube, US version).**
The table shows which other games each track needs.

| Region | Slot 3 – new | Games needed | Slot 4 – imported | Games needed | Slot 5 |
|---|---|---|---|---|---|
| 1 | Sunset Heights | *Sonic X Shadow Generations* (PC) | Windfall Island | *The Wind Waker* (GameCube) | – free – |
| 2 | Moonlit Canyon | *Sonic Adventure DX* (GameCube) | Mushroom Bridge | *Mario Kart: Double Dash!!* (GameCube) | – free – |
| 3 | Toxic Factory | *Sonic Adventure 2: Battle*, *Shadow the Hedgehog* (GameCube) | Toad's Factory | *Mario Kart Wii* (Wii) | – free – |
| 4 | Mystic Jungle | *Sonic Heroes*, *Sonic Adventure 2: Battle* (GameCube) | Dino Dino Jungle | *Mario Kart: Double Dash!!* (GameCube) | – free – |
| 5 | Oasis Ruins | *Sonic Adventure 2: Battle* (GameCube) | Hyrule Field | *Ocarina of Time 3D* (3DS) | – free – |
| 6 | Storm Temple | – (Sonic Riders only) | Mushroom Gorge | *Mario Kart Wii* (Wii) | – free – |
| 7 | Data Highway | *Shadow the Hedgehog* (GameCube) | Mementos | *Persona 5 Royal* (PC) | – free – |
| 8 | SEGA Legends | *Sonic Heroes*, *Sonic Adventure 2: Battle*, *Sonic Adventure DX* (GameCube), *Sonic X Shadow Generations* (PC) | Termina Field | *Majora's Mask 3D* (3DS) | – free – |

**All games for all 16 tracks:** Sonic Riders (US), Sonic Heroes, Sonic Adventure 2: Battle, Sonic Adventure DX,
Shadow the Hedgehog, The Wind Waker, Mario Kart: Double Dash!! (all GameCube) · Mario Kart Wii (Wii) ·
Ocarina of Time 3D, Majora's Mask 3D (3DS) ·
Sonic X Shadow Generations, Persona 5 Royal (PC). You don't need all of them: every track you can build works on its own.

**Set 5 is yours.** Slot 5 of every region is left empty on purpose – the course menu shows "– free –" there.
Put a track on a slot with BOOST, and once all 8 slots of set 5 are filled, **Cup 5** becomes playable.
BOOST also tells you which games a track needs when you load its recipe.

## Known limitations (v1.0.0)

- **Story mode, Tag mode and Survival are switched off**, and Free Race / Grand Prix allow **at most 2 players**.
  The new tracks are too demanding for four split screens on a real GameCube. Story and Survival will come back
  in an update; Tag mode and 3–4 players stay off.
- **Computer riders don't use grind rails on the new tracks.** For you as a player the rails work normally.
- **The story, tutorial and menu demo videos are replaced by short black placeholders.** The title intro stays
  the original one.
- **16 tracks come with BOOST:** slot 3 of every region holds 8 brand-new tracks, slot 4 holds 8 imported tracks
  from other games you own. (see *Tracks in v1.0.0*). **Slot 5 is free for your own tracks.**
- **Your own tracks: go easy on scenery, models and objects.** The more is on screen at once, the more likely it stutters on a real GameCube. The track editor warns you about it – details in [GETTING-STARTED.md](GETTING-STARTED.md).

## Known issues (all fixed in v1.0.1)

A few rough edges made it into 1.0 – sorry about that! They're already on the list for the next update:

- **Sunset Heights:** the power shortcut needs a jump to get on, and further in you can fall through the floor.
- **Moonlit Canyon:** the power shortcut is closed in 1.0.
- **Toxic Factory:** the last dash ring of the first fly chain sends you straight into a wall.
- **Oasis Ruins:** some wall and ceiling pieces are missing visually, something pops in inside the tunnel,
  and on a real GameCube the track can stutter a little.
- **Hyrule Field:** a leftover piece of floor sits at the cliff edge.
- **Data Highway:** riders can get stuck at both pairs of pit stops.
- **SEGA Legends:** no lap time is shown – the track runs from A to B instead of in a loop.

## Roadmap

No dates – each update comes out when everything fits.

**1.0.1 – bug fixes** (coming soon)
Fixes for everything listed under *Known issues* above.

**1.1.0 – character update**
- **Create your own characters** and **import characters from other games** – as always only from discs you own,
  BOOST ships no game data. Ready-made build recipes for more than 20 new characters come with the update.
- **Fill the extra character slots freely:** drag a character onto a slot in BOOST. The original characters can't
  be changed, but they can be replaced – just like tracks.
- **Character editor:** type and second type, stats, weight, driving style, attack and more.
- **Rules and stats belong to the character, not to the slot** – a character keeps them on every slot.
- Every new character gets its own voice, HUD icons and its own name at the finish line.
- Mix attacks, items and moves from different characters, give characters their own super form, and let random
  CPU rivals come from all slots.
- **Smarter computer riders:** they grind on rails, take shortcuts that fit their type, get unstuck on their own
  and drive closer to the original game on the new tracks.
- **Choose how strong the computer riders are** in the settings menu.
- **BOOST for Mac.**

**1.2.0 – gear update**
- **Create and import your own Extreme Gears** (again only from your own discs).
- **Fill the gear slots freely.**
- **Set your own gear stats.**
- **Computer riders pick a gear by themselves.**

**Later**
- More imported tracks: DK Mountain, Rainbow Road, Bianco Hills, Delfino Plaza, City Escape, Sand Hill,
  City in the Sky and Rooftop Run
- Story mode and Survival back
- **Tracks that change from lap to lap:** day turns to night, a storm grows stronger, new decoration appears –
  set up in the editor on a new "Laps" tab. Showcase: Termina Field with the moon from Majora's Mask sinking lower
  every lap. (Mementos in V1.0.0 already gets more and more distorted every lap.) Later maybe even a different route per lap.
- Own abilities per character, own animations
- Ghost replays in time trial and a mission mode
- Halfpipes as a ramp type in the editor, and own intro camera flights for the tracks
- Faster building by using several processor cores
- Support for tools for Unreal Engine games (for example Tartarus from Persona 3 Reload)

## No game data – please keep it that way when sharing

- This repository contains **only our own code and documentation**: no ROMs, no extracted files, no textures,
  models, collision or music from games, no files from other people's mods.
- You need your **own, legally made copy** of Sonic Riders (and of any other game a recipe uses).
- Share tracks only as recipes (`.boost`) – never built ISOs or stage files.

## Compatibility

- **Sonic Riders US (`GXEE8P`):** the base, fully supported.
- **Sonic Riders Future:** BOOST puts your tracks onto your Future ISO ("Overclocked on Riders Future").
  Requires **Sonic Riders Future 1.2.1** (Vol. 1 Ch. 2.1); version 1.2 is refused – update it with the official
  1.2 → 1.2.1 patch from Riders Underground. Future is a separate project by another team.
- **Not compatible:** Sonic Riders Tournament Edition (completely rebuilt program), PAL/JP versions as a base.
- Dolphin (current version) and real GameCube (e.g. via Swiss).

## For tinkerers

- Technical docs: [`boost/docs/KNOWLEDGE.md`](boost/docs/KNOWLEDGE.md) (English),
  [`boost/docs/WISSEN.md`](boost/docs/WISSEN.md) (German) – archive format, GNO models, collision, course line,
  object layout, menus, patch technique, music.
- Single tools: `python tools/<tool>.py --help`.

## Credits

BOOST stands on the shoulders of the Riders community. Full list: **[CREDITS.md](CREDITS.md)**.

## License and legal

Code: MIT, see [LICENSE](LICENSE).
Sonic Riders, Sonic the Hedgehog and all related names are trademarks of SEGA. Other games mentioned belong to their
respective owners. This is a non-commercial fan project, not affiliated with SEGA or any other rights holder.
