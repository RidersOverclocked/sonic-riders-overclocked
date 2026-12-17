# Getting started with BOOST

**[Deutsch → GETTING-STARTED.de.md](GETTING-STARTED.de.md)**

## 1. What you need

- Windows 10 or 11, about **25 GB free space** (games you read in, quick swap, finished ISO).
- **Sonic Riders, US version** (GameCube, game ID `GXEE8P`) as `.iso`, dumped from your own disc.
  Convert `.rvz` images in Dolphin first: *right-click the game → Convert → ISO*.
- Optional: **Sonic Riders Future 1.2.1** (Vol. 1 Ch. 2.1) as `.iso`, if you want your tracks there too. Version 1.2
  does not work – update it first with the official 1.2 → 1.2.1 patch (Riders Underground).
- **Dolphin** (current version) for testing. For a real GameCube e.g. Swiss.
- **Microsoft Edge** (comes with Windows) – the BOOST window opens in it.
- From source only: **Python 3.12+** with `numpy` and `Pillow` (`pip install numpy pillow`).

## 2. Install and start

**Option A – ready-made exe:** download `BOOST.exe` from *Releases* (one file, nothing to unzip). Put it into a
new, empty **local** folder, e.g. `C:\BOOST`, and double-click it. This folder becomes your project folder: on first start
BOOST unpacks its code next to itself (`boost\`, `tools\`) and keeps your tracks, library and ISOs there.
**Never start BOOST inside OneDrive or another cloud folder** – the project gets many GB big.

**Update to a new version:** close BOOST, replace `BOOST.exe` in the same folder with the new one
(the version is shown in the window, e.g. V1.0.0). Start it – it unpacks its new code by itself. Your project, library, tracks and recipes stay.

**Option B – from source:**
```powershell
git clone <repo-url> BOOST
cd BOOST
python boost/boost.py
```

The main window opens as an app window. **DE · EN** at the top right switches the language.
BOOST quits when you close the window and no job is running.

On first start BOOST looks for Dolphin and Edge by itself. If it can't find one, set the path under
**Library → Project & ROMs**. Settings are stored in `boost/config.json` (on your PC only).

## 3. Read in your ROM (once)

Tab **Library → Project & ROMs**:

1. **"Choose ROM …"** → your `Sonic Riders (USA).iso`. BOOST identifies it by game ID and checksum.
2. **"Convert US ROM"** → takes a few minutes (progress below under *Jobs*).
   Afterwards the 16 original tracks with models and textures are in your library.
3. Optionally the same with **"Convert Future ROM"**.

## 4. Your first track

1. Tab **Active tracks → "+ New track …"**: name, region, shape (oval, figure eight, section), length, width,
   ground, sky → **Create**. BOOST builds the track and puts it on the first free slot of the region.
2. The **track editor** opens. Main modes:
   - **Route** – racing line, width, laps. **Boundary** – drag edge points freely.
   - **Ramps** – place and turn; the arcs show the jump distance per level.
   - **Rails / path rides** – grind rails and paths that carry the rider.
     Tick **End open** on a rail that ends beyond the track edge: it opens the invisible side wall in the game where
     the rail ends. Takes effect with the next quick swap or ISO build; the overview then shows “· end open”.
   - **Objects** – rings, item boxes, dash panels, power objects (brush: single, row, arc).
   - **Areas** – draw missing floor or walls.
   - **⚙ Settings** – textures, sky, tint, barriers → *Save & rebuild*.
     Under **"Sky & fog"** you pick for every track the **sky** ("Slot default" or an original stage, with a
     preview picture), the **mood** (day, evening, night, storm, cyberspace) and **"Fog and light to match the
     sky"** – or fog and light separately. The sky belongs to the track, not to the slot in the course menu. On
     factory slots (region 3) the game draws no sky – only fog and light apply there. It takes effect after saving
     with the next quick swap or ISO build, no rebuild needed.
     Under **"Fence along the track edge"**, **"Fence on both edges"** puts a fence on both edges of the road in
     the game (look only). It is left out where there is no floor or the track jumps. Pick the texture from
     "Textures of this track" or "Fences of other tracks" – or a rail fence made from one of the track's wood
     textures – set the **height** and check the preview picture. This
     also takes effect after saving with the next quick swap or ISO build, no rebuild needed. "Sky & fog" and
     "Fence along the track edge" also work on tracks that have their own build script.
   - Tick **Collision** to see what the game sees (green floor, red wall, blue water, purple deadly).
   - **▶ Driver view** drives the line at race speed.
3. Save. The track is rebuilt.
4. **Tip: keep it lean.** The more scenery, models and objects are on screen at the same time, the more likely the
   game stutters on a real GameCube. The track editor warns you itself:
   - The check list then says e.g. *"GameCube: area … draws too much (up to … triangles in view) – will probably
     stutter (world parts)"*. Under **▦ World parts** you see the traffic light: green up to 35,000, yellow up to 45,000 triangles in view.
   - *"… collision triangles – the originals have 2,000–4,000; more costs computing time"* means the track has a
     lot of collision.
   - *"… objects – the game does not load more than 520 reliably"*: keep the number of objects below 520.
   - *"Track lies too far from the origin (largest coordinate …, limit 32,000) – world parts are not drawn in
     game"*: the game can only handle areas near the centre of the world, otherwise the track stays invisible.
     Fix: move the track closer to the origin, or switch world parts off or paint one "always visible" zone over
     the whole track.
   Take these messages seriously: split the scenery into areas with **World parts** so the game hides what is far
   away, or use less scenery and fewer objects.

## 5. Test in Dolphin

Tab **Active tracks**:

1. **"⚡ Quick swap US"** – rebuilds only what changed (no ISO needed).
   After moving tracks or changing music, run it once more, otherwise Dolphin still shows old names. BOOST reminds
   you below the buttons: *"⚠ Quick swap folder US is out of date (from …): slot assignment, music, menu pictures
   changed since – the game still shows old names, pictures or songs. Please run ⚡ Quick swap US."*
2. **"▶ Dolphin: quick swap US"** – starts the game. Or **"▶ r-v"** right on a slot: jumps straight into the race.
3. Optional **CPU test run**: tick tracks → *Start test run*. Computer riders drive every track; falls, hang-ups
   and crashes show up as a list, one click jumps to the spot in the editor.

## 6. Course menu

In the grid under **Active tracks** every region has five slots:
- **Slots 1 and 2:** the originals. Editable in the editor; **"Reset to original"** brings them back any time.
- **Slots 3–5:** your tracks. Drag them from the collection on the right onto a slot; occupied slots can be swapped.
  BOOST makes the preview picture and minimap.
- **Set 5 is yours:** in v1.0.0, slots 3 and 4 already hold the 16 included tracks, slot 5 of every region is
  left empty on purpose ("– free –" in the course menu). Put your own tracks there – once all 8 slots of set 5
  are filled, **Cup 5** becomes playable.

## 7. The finished ISO

Tab **Build & extras → Patch & test → "Build US ISO"** (or *Build Future ISO*).
The ISO gets its own game ID, so your original save data stays untouched.
**"Open output folder"** shows it. Play in Dolphin or on a GameCube.

**The built ISO contains game data – do not share it.**

## 8. Sharing tracks: recipes

- **Save:** tab **Track list → "Save recipe"**. You get `bauanleitungen/<track>.boost`.
  BOOST rebuilds it as a test and stops if any game data would end up in the file.
- **Load:** drop the `.boost` file onto the window or use **"Load recipe …"**. BOOST shows which parts you have and
  which are missing, e.g. *"For this track you need Sonic Adventure DX (GameCube)"*.
  If the fence along the track edge uses a picture from another track you don't have, BOOST warns: *"The fence
  along the track edge uses a picture of the track “…”, which is not in your project – without it the track has no
  fence. Build or import “…” too."* (When loading several recipes: *"Fence needs the track “…”"*.)
- **Other games** are read in under **Library → View & extend library → "Read disc image / ROM …"**.
  Any region works as long as the needed parts are the same.
- **Disc list from Redump (optional):** BOOST has a small built-in list of the original discs of the supported games.
  For the tracks that come with BOOST the disc list is not needed, but for community tracks from other games it is.
  Get it like this: on redump.org/downloads download the datfile of *Nintendo - GameCube*, then in BOOST go to
  **Library → Project & ROMs → "Load disc list …"** and choose the file (.zip or .dat). Without it, a GameCube disc
  BOOST does not know is read in as a *modified disc*, and the job log says so with the link.

## 9. Troubleshooting

| Message / problem | Fix |
|---|---|
| "Game ID … is not a supported game" | Sonic Riders must be the **US version** (not PAL/JP). |
| "compressed image" | Convert `.rvz`/`.gcz` to ISO in Dolphin. |
| "level.bin DIFFERS" when loading a recipe | One of your games is a different version. Open a *Track* issue with the log. |
| Dolphin doesn't start from BOOST | Check the path to `Dolphin.exe` under *Project & ROMs*. |
| Race jumps back to the title after ~1 min | Set a controller (standard controller) on port 1 in Dolphin. |
| Anything else | Open an issue and attach the log from *Jobs* (never attach game files!). |

## 10. Known limitations (v1.0.0)

- **Story mode, Tag mode and Survival are switched off**, and Free Race / Grand Prix allow **at most 2 players**.
  The new tracks are too demanding for four split screens on a real GameCube. Story and Survival will come back
  in an update; Tag mode and 3–4 players stay off.
- **Computer riders don't use grind rails on the new tracks.** For you as a player the rails work normally.
- **The story, tutorial and menu demo videos are replaced by short black placeholders.** The title intro stays
  the original one.
- **16 tracks come with BOOST:** slot 3 of every region holds 8 brand-new tracks, slot 4 holds 8 imported tracks
  from other games you own. (list in [README.md](README.md#tracks-in-v100)). **Slot 5 is free for your own tracks.**
- **On a real GameCube, Oasis Ruins can still run slower in places** – we're working on it. All other tracks run smoothly.
- **Your own tracks: go easy on scenery, models and objects.** The more is on screen at once, the more likely it stutters on a real GameCube. The track editor warns you in the check list and under "World parts" (see section 4).

### Planned for updates

- More imported tracks: DK Mountain, Rainbow Road, Bianco Hills, Delfino Plaza, City Escape, Sand Hill,
  City in the Sky and Rooftop Run
- Story mode and Survival back
- Computer riders that use grind rails
- Faster building by using several processor cores
- Support for tools for Unreal Engine games (for example Tartarus from Persona 3 Reload)
