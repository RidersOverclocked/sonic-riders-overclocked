# Import-Module für BOOST · Import modules for BOOST

*Deutsch zuerst, English below.*

---

## Deutsch

### Wozu?

BOOST kann Orte, Modelle, Texturen, Kollision und Kursdaten aus deinen **eigenen** Spielen in die
Bibliothek holen (`strecken/_<spiel>/`). Daraus baust du Strecken für Sonic Riders. Neben GameCube,
N64 und PC liest die **Import-Kette** (`tools/importkette.py`) auch:

| Konsole | Was du brauchst | Wie |
|---|---|---|
| Wii | Disc-Abbild `.iso`, `.wbfs`, `.rvz`, `.wia` | DolphinTool (liegt bei Dolphin) packt aus, BOOST braucht keine Schlüssel |
| 3DS | **entschlüsseltes** `.3ds` / `.cci` / `.cxi` | RomFS wird direkt gelesen |
| Wii U | **entschlüsselter** Spielordner mit `code/`, `content/`, `meta/` (wie in Cemu) | Dateien direkt |

Switch wird nicht unterstützt.

In BOOST: **Weitere Spiele → „Disc-Abbild / ROM einlesen …“** (GameCube, Wii, 3DS, N64) oder
**„Wii-U-Spielordner einlesen …“**. Von Hand:

```
python tools/importkette.py erkennen "<Abbild oder Ordner>"
python tools/importkette.py einlesen "<Abbild oder Ordner>" [--gc] [--nur <Pfadteil>] [--mod]
python tools/verkleinern.py <spiel-key> [--ziel 50000] [--kollision 12000] [--tex 256]
```

- `--nur Course/` liest nur Dateien, deren Pfad den Text enthält (schnell zum Testen). Ein Teillauf
  ergänzt die Bibliothek, ein voller Lauf baut den Spielordner neu auf.
- `--gc` legt zu großen Orten zusätzlich eine Fassung im **GameCube-Maß** an (`<ort>_gc`): rund 50 000
  Dreiecke, Texturen höchstens 256 px. Nahe der Fahrlinie bleibt das Netz fein, im Umland wird es
  gröber. Das Original bleibt erhalten.
- `--mod` kennzeichnet das Spiel als Mod. Wii-Mods (Ticket ohne Signatur) und 3DS-Mods erkennt BOOST
  selbst. Mods landen als `mod_<id>_<fingerabdruck>` getrennt vom Original.

### Was herauskommt

```
strecken/_<key>/
  <gruppe>_<modell>/level.bin+json    Ort (ganze Strecke / Karte) mit Texturen in tex/
  <gruppe>_<name>_kollision/          Kollision (Material = Flächenart)
  …_gc/                               verkleinerte Fassung (mit --gc)
  models/<gruppe>.bin+json            alle Modelle (Objekte, Figuren, Fahrzeuge …)
  textures/<gruppe>/*.png             alle Texturen
  kurse/*.json                        Kursdaten: start, fahrlinie (+_wege), items, checkpoints, objekte …
  index.json                          Ebenen mit gruppe / ort / haupt (größte Kollision) / gc_von
  bericht.json                        gelesen, unbekannte Formate, Fehler
```

Alles einer Datei des Spiels (z. B. `Course/Gctr_MarioCircuit.szs`) gehört zu einer **Gruppe**. Über
die Gruppe gehören Ort, Kollision und Kursdaten zusammen. Der Bibliotheks-Viewer zeigt die Fahrlinie
rot über dem Ort.

**Wichtig:** Die Bibliothek ist nur für dich. Gib keine Spieldaten weiter. Bauanleitungen von BOOST
enthalten nur Verweise, deine Mitspieler lesen ihre eigenen Spiele ein.

### Unbekannte Formate → eigenes Modul

`bericht.json` listet unter `unbekannt` jede Dateiart, die kein Modul lesen konnte (Endung + die ersten
4 Bytes, Anzahl, Bytes, ein Beispielpfad). Die größten Posten stehen oben. Für so ein Format schreibst
du ein Modul: eine `.py`-Datei in `tools/import_module/`. BOOST lädt alle Module dort von selbst.

```python
"""Mein Format (.xyz, Magie "XYZ0"): Modelle mit Texturen."""
import struct
import numpy as np
from PIL import Image

NAME = "Mein Spiel XYZ"      # steht im Bericht
PRIO = 50                    # klein = zuerst. Archive/Kompression 10-20, Kollision/Kursdaten 40, Modelle 50, Texturen 60


def erkenne(name, d):
    """name = Pfad im Spiel (in Archiven: Archiv/innen), d = Bytes. True, wenn dieses Modul liest."""
    return d[:4] == b"XYZ0"


def lesen(name, d, ctx):
    # 1) Archiv? Innere Dateien zurück in die Kette geben:
    #    ctx.datei(name + "/" + innen_name, innen_bytes)
    # 2) Texturen: PIL-Bild -> Schlüssel
    ctx.textur("stein", Image.new("RGBA", (64, 64), (128, 128, 128, 255)))
    # 3) Modell: Teile [(Textur-Schlüssel, P[n,3,3], UV[n,3,2], C[n,3,4] uint8)]
    P = np.array([[[0, 0, 0], [100, 0, 0], [0, 0, 100]]], np.float32)
    UV = np.array([[[0, 0], [1, 0], [0, 1]]], np.float32)
    C = np.full((1, 3, 4), 255, np.uint8)
    ctx.modell("boden", [(ctx.tex_schluessel("stein"), P, UV, C)], ort=True)   # ort=True: auch als Ort/Level
    # 4) Kollision: Dreiecke [n,3,3] + Flächenart [n]
    ctx.kollision("boden", P, np.zeros(1, np.int32))
    # 5) Kursdaten (beliebiges JSON; bekannte Felder siehe unten)
    ctx.kurs(name, {"format": "XYZ", "fahrlinie": [{"pos": [0, 0, 0]}, {"pos": [50, 0, 0]}]})
```

**Was `ctx` kann:**

| Aufruf | Wirkung |
|---|---|
| `ctx.datei(pfad, bytes)` | Datei (z. B. aus einem Archiv) durch die Kette schicken |
| `ctx.textur(name, bild)` | Bild als PNG ablegen, gibt den Schlüssel zurück |
| `ctx.tex_schluessel(name)` | Schlüssel für eine Textur, die ein Material benutzt. Wird am Ende spielweit aufgelöst, die Textur darf also auch aus einer anderen Datei kommen |
| `ctx.modell(name, teile, ort=False)` | Modell in die Bibliothek. Doppelte Geometrie wird übersprungen |
| `ctx.kollision(name, dreiecke, arten)` | Kollision als eigene Ebene |
| `ctx.kurs(name, daten)` | Kursdaten nach `kurse/` |
| `ctx.nachher(fn)` | `fn()` erst am Ende ausführen, z. B. wenn die Farbtextur erst später gelesen wird |
| `ctx.ist_grau(name)` | `True`/`False`: Textur graustufig (Maske, Lichtkarte); `None`: noch nicht gelesen |
| `ctx.gruppe` | aktuelle Gruppe (Datei des Spiels) |
| `ctx.bericht["fehler"].append(text)` | Hinweis in den Bericht schreiben |
| `ctx.melde(text)` | Zeile ins BOOST-Protokoll |

**Sehr große Behälter** (mehrere GB, z. B. CRI-CVM): `erkenne_pfad(rel, kopf)` und
`lesen_pfad(rel, pfad, ctx)` lesen direkt von der Platte, ohne alles zu laden. Mit
`ctx.unter_gruppe(innen_pfad, bytes)` wird jede innere Datei zu einer eigenen Gruppe. Beispiel:
`sega_riders.py`.

**Bekannte Felder in Kursdaten:** `start` [{pos, rot}], `fahrlinie` [{pos, breite}],
`fahrlinie_wege` [{start, anzahl, vor, nach}], `items`, `checkpoints`, `objekte` [{id, pos, rot, skal}],
`bereiche`, `runden`. `einheit` sagt, in welchen Einheiten die Werte stehen.

### Tipps

- **Ort oder Objekt?** Ein Modell ist ein Ort, wenn `ort=True`. Die mitgelieferten Module entscheiden
  das am Dateinamen (course, stage, map, field, bg, …). Gib bei einem eigenen Spiel lieber selbst an,
  was ein Ort ist.
- **Farbtextur wählen:** Materialien haben oft mehrere Ebenen (Schatten, Licht, Normalen). Nimm die
  erste, die keine Licht-, Normalen- oder Umgebungskarte ist. Beispiele: `brres.py`, `ctr.py`, `wiiu.py`.
- **Endian:** Wii / Wii U / GameCube = Big Endian, 3DS = Little Endian.
- **Schnell testen:** `--nur <Pfadteil>` und danach `bericht.json` ansehen.
- Ein Fehler in einer Datei bricht das Spiel nicht ab. Er steht in `bericht.json` unter `fehler`.

### Speicherplatz

Entpackte Discs sind nur ein Zwischenschritt. Nach dem Einlesen löscht BOOST sie wieder (`work/iso/<spiel>`, `work/<spiel>_one`). Was spätere Werkzeuge noch brauchen, wird vorher klein in der Bibliothek abgelegt (`tools/nachschlage.py`): Double-Dash-Kursdateien (`_mkdd/kurse_bol`), Texturreihenfolge von SA2B/SADX (`gvm_reihenfolge.json`) und Dolphin-Namen für HD-Pakete (`dolphin_namen.json`). Wer die Kopie behalten will (eigene Untersuchungen), hängt `--disc-behalten` an. Wird ein Leser später verbessert, das Spiel einfach neu einlesen.

### Mitgelieferte Module

| Datei | Liest |
|---|---|
| `archive.py` | Yaz0, LZ10/LZ11, zlib, U8, RARC, SARC, DARC, GARC |
| `sega_riders.py` | Sonic Riders Zero Gravity: CVM, OOCH, pack, GNO, GVR |
| `kcl_kmp.py` | KCL v1 (Wii BE, 3DS LE) und v2 (Wii U), KMP (RKMD/DMDC) |
| `byaml.py` | BYAML/BYML, Mario Kart 8 `course_muunt` → Kursdaten |
| `brres.py` | Wii BRRES: MDL0, TEX0, PLT0 |
| `ctr.py` | 3DS CGFX (CMDL, TXOB, alle PICA-Formate inkl. ETC1), CLIM |
| `grezzo.py` | 3DS-Zeldas von Grezzo (Ocarina of Time 3D, Majora's Mask 3D): LzS, ZAR/GAR, ZSI-Räume als Orte, CMB-Modelle, CTXB. Kollision (ZSI 0x03) noch nicht |
| `wiiu.py` | Wii U BFRES (FMDL, FTEX mit GX2-Entkachelung, BC1–5), BFLIM |
| `gx_texturen.py` | TPL, BTI |

---

## English

### What for?

BOOST pulls places, models, textures, collision and course data from **your own** games into the
library (`strecken/_<game>/`), so you can build Sonic Riders tracks from them. Besides GameCube, N64
and PC, the **import chain** (`tools/importkette.py`) reads:

| Console | What you need | How |
|---|---|---|
| Wii | disc image `.iso`, `.wbfs`, `.rvz`, `.wia` | DolphinTool (comes with Dolphin) unpacks it; BOOST needs no keys |
| 3DS | **decrypted** `.3ds` / `.cci` / `.cxi` | RomFS is read directly |
| Wii U | **decrypted** game folder with `code/`, `content/`, `meta/` (as used by Cemu) | files directly |

Switch is not supported.

In BOOST: **More games → "Read disc image / ROM …"** (GameCube, Wii, 3DS, N64) or **"Read Wii U game
folder …"**. By hand:

```
python tools/importkette.py erkennen "<image or folder>"
python tools/importkette.py einlesen "<image or folder>" [--gc] [--nur <path part>] [--mod]
python tools/verkleinern.py <game-key> [--ziel 50000] [--kollision 12000] [--tex 256]
```

- `--nur Course/` reads only files whose path contains the text (quick tests). A partial run adds to
  the library; a full run rebuilds the game folder.
- `--gc` also writes a copy of every big place at **GameCube size** (`<place>_gc`): about 50 000
  triangles, textures up to 256 px. The mesh stays fine near the driving line and gets coarser in the
  far landscape. The original is kept.
- `--mod` marks the game as a mod. BOOST detects Wii mods (unsigned ticket) and 3DS mods by itself.
  Mods are stored as `mod_<id>_<fingerprint>`, apart from the original.

### What you get

```
strecken/_<key>/
  <group>_<model>/level.bin+json      place (whole track / map) with textures in tex/
  <group>_<name>_kollision/           collision (material = surface type)
  …_gc/                               reduced copy (with --gc)
  models/<group>.bin+json             every model (objects, characters, vehicles …)
  textures/<group>/*.png              every texture
  kurse/*.json                        course data: start, fahrlinie (+_wege), items, checkpoints, objekte …
  index.json                          levels with gruppe / ort / haupt (biggest collision) / gc_von
  bericht.json                        read, unknown formats, errors
```

Everything from one file of the game (e.g. `Course/Gctr_MarioCircuit.szs`) belongs to one **group**.
The group ties a place, its collision and its course data together. The library viewer draws the
driving line in red over the place.

**Important:** the library is for you only. Never pass game data on. BOOST recipes hold references
only; other players read their own games.

### Unknown formats → your own module

`bericht.json` lists under `unbekannt` every kind of file no module could read (extension + first 4
bytes, count, bytes, an example path), biggest first. For such a format, write a module: one `.py`
file in `tools/import_module/`. BOOST loads every module there by itself. See the German example above.
The code is the same in both languages.

**`ctx` functions:**

| Call | Effect |
|---|---|
| `ctx.datei(path, bytes)` | send a file (e.g. from an archive) through the chain |
| `ctx.textur(name, image)` | store a PIL image as PNG, returns its key |
| `ctx.tex_schluessel(name)` | key for a texture a material uses; resolved game-wide at the end, so the texture may come from another file |
| `ctx.modell(name, parts, ort=False)` | model into the library; duplicate geometry is skipped |
| `ctx.kollision(name, triangles, types)` | collision as its own level |
| `ctx.kurs(name, data)` | course data into `kurse/` |
| `ctx.nachher(fn)` | run `fn()` at the end (e.g. when the colour texture is read later) |
| `ctx.ist_grau(name)` | `True`/`False`: texture is greyscale (mask, light map); `None`: not read yet |
| `ctx.gruppe` | current group (file of the game) |
| `ctx.bericht["fehler"].append(text)` | note in the report |
| `ctx.melde(text)` | line in the BOOST log |

Parts: `[(texture key, P[n,3,3] float, UV[n,3,2] float, C[n,3,4] uint8)]`.
`PRIO`: lower runs first: archives/compression 10–20, collision/course data 40, models 50, textures 60.

**Very big containers** (several GB, e.g. CRI CVM): `erkenne_pfad(rel, head)` and
`lesen_pfad(rel, path, ctx)` read straight from disk without loading everything. With
`ctx.unter_gruppe(inner_path, bytes)` every inner file becomes its own group. Example: `sega_riders.py`.

**Known course data fields:** `start` [{pos, rot}], `fahrlinie` (driving line) [{pos, breite}],
`fahrlinie_wege` [{start, anzahl, vor, nach}], `items`, `checkpoints`, `objekte` [{id, pos, rot, skal}],
`bereiche`, `runden` (laps). `einheit` names the units.

### Tips

- **Place or object?** A model is a place when `ort=True`. The bundled modules decide by file name
  (course, stage, map, field, bg, …). For your own game, better say yourself what is a place.
- **Pick the colour texture:** materials often have several layers (shadow, light, normal maps). Take
  the first that is not a light, normal or environment map. Examples: `brres.py`, `ctr.py`, `wiiu.py`.
- **Endianness:** Wii / Wii U / GameCube = big endian, 3DS = little endian.
- **Quick test:** `--nur <path part>`, then look at `bericht.json`.
- An error in one file does not stop the game. It is listed in `bericht.json` under `fehler`.

### Disk space

Unpacked discs are only an intermediate step. After reading a game in, BOOST deletes them again (`work/iso/<game>`, `work/<game>_one`). What later tools still need is saved first as small files in the library (`tools/nachschlage.py`): Double Dash course files (`_mkdd/kurse_bol`), SA2B/SADX texture order (`gvm_reihenfolge.json`) and Dolphin names for HD packs (`dolphin_namen.json`). To keep the copy (for your own research) add `--disc-behalten`. If a reader gets improved later, simply read the game in again.

### Bundled modules

| File | Reads |
|---|---|
| `archive.py` | Yaz0, LZ10/LZ11, zlib, U8, RARC, SARC, DARC, GARC |
| `sega_riders.py` | Sonic Riders Zero Gravity: CVM, OOCH, pack, GNO, GVR |
| `kcl_kmp.py` | KCL v1 (Wii BE, 3DS LE) and v2 (Wii U), KMP (RKMD/DMDC) |
| `byaml.py` | BYAML/BYML, Mario Kart 8 `course_muunt` → course data |
| `brres.py` | Wii BRRES: MDL0, TEX0, PLT0 |
| `ctr.py` | 3DS CGFX (CMDL, TXOB, every PICA format incl. ETC1), CLIM |
| `grezzo.py` | Grezzo's 3DS Zeldas (Ocarina of Time 3D, Majora's Mask 3D): LzS, ZAR/GAR, ZSI rooms as places, CMB models, CTXB. Collision (ZSI 0x03) not yet |
| `wiiu.py` | Wii U BFRES (FMDL, FTEX with GX2 de-tiling, BC1–5), BFLIM |
| `gx_texturen.py` | TPL, BTI |
