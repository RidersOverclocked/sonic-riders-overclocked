# Sonic Riders (GameCube) – Technisches Wissen

Hier steht, was wir beim Bau von BOOST („Builder Of Original Stages & Tracks“) über das Innenleben von *Sonic Riders* auf dem GameCube herausgefunden haben. Das Dokument richtet sich an Modder, die mit Hex und PowerPC-Grundlagen umgehen können.

**Konventionen**

- Wenn nicht anders angegeben, gelten alle Adressen für die **US-Fassung (GXEE8P)**. REL-Adressen sind **statisch**, also so, als läge `_Main.rel` bei `0x80800000` (siehe Abschnitt 13). PAL-Adressen stehen nur dort, wo unsere Notizen sie haben, und sind mit *PAL* markiert.
- Mehrbyte-Werte sind Big-Endian, sofern nicht anders vermerkt.
- „Einheiten“ heißt Riders-Welteinheiten (Einheit von Kurslinie, Layout und Kollision).
- Alles steht so da, wie wir es vorgefunden haben. Was nicht im Spiel bestätigt oder nur erschlossen ist, ist als **nicht geprüft** gekennzeichnet.

---

## Inhalt

1. Überblick
2. Disc und Dateien
3. Archivformat und Kompression
4. Stage-Archive: die Gruppen
5. Modelle (GNO) und Texturen
6. Kollision und Oberflächentypen
7. Kurslinie, Runden, Abschnitte, Start/Ziel
8. Objekte und gemessene Spielmechanik
9. Grind-Schienen und Pfadfahrten
10. Menüs: Kursmenü, dritte Zeile, Grand Prix, Hauptmenü
11. Musiksystem
12. Minikarte und Streckennamen-Bilder
13. Code-Patch-Technik
14. Dolphin-HD-Texturen
15. Kompatibilität mit SR Future
16. Bauanleitungen: Strecken ohne Spieldaten weitergeben
17. Offene Fragen / noch nicht geprüft
18. Danksagungen und externe Quellen

---

## 1. Überblick

| Punkt | Wert |
|---|---|
| Basisfassung | US, Spiel-ID `GXEE8P`. Alle bekannten Community-Mods (DX, TE, Future) und die Decomps bauen auf US auf. |
| Hauptprogramm | `main.dol` (OS, GX, ADX/Sofdec-Middleware, Task-System) |
| Spielcode | `_Main.rel`, ein verschiebbares Modul; statische Basis `0x80800000`, zur Laufzeit woanders geladen |
| PAL | `GXEP8P`. Die PAL-Datei `_Main.plf` enthält noch alle Original-Symbolnamen. Viele REL-Adressen sind in PAL und US gleich (z. B. der Minikarten-Code), aber nicht alle (der Hauptmenü-Code weicht ab). |
| Bildrate | US läuft mit 60 fps; PAL skaliert Geschwindigkeiten mit 50/60 (sichtbar in den Rampentabellen). |

**Speicheraufteilung des US-DOL** (aus unseren Patch-Notizen):

| Bereich | Inhalt |
|---|---|
| `0x80125E00`–`0x8021CFA4` | bss |
| `0x8021CFA4`–`0x8022CFA8` | Haupt-Stack (der unbenutzte Teil wird zur Laufzeit gelöscht) |
| `0x8022CFA8`–`0x8022EFA8` | Debug-Stack |
| `0x8022EFC0` (oder `0x8022CFC0`) | ursprünglicher Arena-Anfang (`__ArenaLo` / `_stack_addr`) |

**Spiel-ID einer veränderten Disc:** eine eigene ID verwenden. Unter der Original-ID ließen Dolphin-Cheats für das Original den Start abstürzen. Behält man den Herstellercode `8P`, bleibt das Namensschema der Speicherstände wie im Original (sonst ändern sich die Spielstände). Dolphin zeigt den Hersteller aus dem Banner an, nicht aus der ID.

**Name der gebauten Fassung (seit 2026-12-09):** Die von BOOST gebaute Fassung heißt **Sonic Riders Overclocked** (vorher „Sonic Riders Extended“), die Fassung auf Basis von SR Future heißt **Overclocked auf Riders Future**. Riders Future ist ein eigenes Projekt eines anderen Teams, BOOST setzt nur die Overclocked-Strecken darauf. Die Spiel-IDs `SRXE8P` / `SRXF8P` bleiben unverändert, denn Spielstände, Dolphin-Einstellungen und HD-Texturen hängen an der ID, nicht am Namen. Beim ersten Start benennt BOOST die alten Standard-ISOs (`Sonic Riders Extended.iso`, `Riders Future Extended.iso`) und den Dolphin-HD-Ordner `0_Sonic Riders Extended` einmal um. Selbst gewählte ISO-Namen bleiben. Das Bauprogramm heißt jetzt `tools/build_overclocked.py`. Den Banner-Schriftzug zeichnet `tools/banner_schriftzug.py` im Stil des Riders-Logos.

**Sprache (US vs. PAL):** PAL stellt die Spielsprache beim Start aus dem SRAM der Konsole ein (*PAL* `main.dol` `0x8000635C`); die US-Fassung hat diesen Block entfernt und startet immer auf Englisch. Im US-DOL liegt der SRAM-Zwischenspeicher (`OSSram`) bei `0x801B31A0`, das Sprachbyte bei `+0x12`; die Spielsprache steht in `r13-0x7FE0` (`0x8021B8E0`), ein Index in `"JEFGSI"`. SRAM-Sprache 0 EN, 1 DE, 2 FR, 3 ES, 4 IT, 5 NL wird zu Spielsprache 1, 3, 2, 4, 5, 1. Ein Haken bei US `0x80006370` (Original `addi r0,r31,0x18`) stellt das PAL-Verhalten wieder her. Die Sprache eines geladenen Spielstands hat Vorrang.

---

## 2. Disc und Dateien

### Stage-Dateien

Zu Stage *n* (1–19) gehören mehrere Archive im Wurzelverzeichnis:

| Datei | Inhalt |
|---|---|
| `n` | vollständiges Stage-Archiv für 1 Spieler |
| `nM` | vollständiges Stage-Archiv für 2 Spieler |
| `nV` | vollständiges Stage-Archiv für 3–4 Spieler (abgespeckt) |
| `nTE` / `nTJ` | ~8 KB: Minikarte + Streckennamen-Bild (westlich / japanisch), Gruppe `0x3ED` (Abschnitt 12) |

- Layout (`0x131`), Grind-Schienen (`0xCA`) und Kurslinie (`0xD2`) sind in `n`, `nM` und `nV` **byte-gleich** (geprüft bei Metal City und SEGA Carnival): eine Änderung muss in alle drei.
- Manche Mehrspieler-Archive haben keine eigene Karte (z. B. Metal City `1M`/`1V`).
- Der Archivname entsteht in `LoadArchiveBinaryInGame` per `sprintf(buf, "%d", stageNo)` (US/PAL `0x8083E280`); danach wird für 2 bzw. 3–4 Spieler `M` bzw. `V` angehängt. Minikarten-Dateien nutzen `"%dT%c"` (`bl` bei `0x8083E33C`), Missions-Stages `"M%d"` (`bl` bei `0x8083E2A4`).
- Missionsdaten liegen in eigenen Dateien (z. B. `0501.DAT`); nicht weiter untersucht.

**Stage-Nummern:** 1–8 = Helden-Stages, 9–16 = Babylon-Stages (Region *r* 0–7 → Stages *r*+1 und *r*+9), 17–19 = Kampf-Stages. Reihenfolge der Regionen im Kursmenü: Stadt, Canyon, Fabrik, Höhle, Wüste, Babylon Garden, Digital, SEGA.

| Nr. | Stage | Nr. | Stage |
|---|---|---|---|
| 1 | Metal City | 9 | Night Chase |
| 2 | Splash Canyon | 10 | Red Canyon |
| 3 | Egg Factory | 11 | Ice Factory |
| 4 | Green Cave | 12 | White Cave |
| 5 | Sand Ruins | 13 | Dark Desert |
| 6 | Babylon Garden | 14 | Sky Road |
| 7 | Digital Dimension | 15 | Babylon Guardian |
| 8 | SEGA Carnival | 16 | SEGA Illusion |

Unser Varianten-Schema für zusätzliche Strecken: an die Stage-Nummer ein `X` hängen (`1X`, `1XM`, `1XV`, `1XTE`). Das Spiel selbst kennt solche Dateien nicht; siehe Abschnitte 10 und 13.

### Menüs, Ton, Video

- `TSGM<Sprache>` (`E`, `F`, `G`, `I`, `J`, `S`): Szenen von Kurs- und Grand-Prix-Menü (Abschnitt 10). SR Future liefert nur `TSGME` mit.
- Musik: ADX-Dateien (~294 MB auf der US-Disc). `V_CHAO_E.AFS` ~76 MB.
- Videos: Sofdec `*.SFD`, zusammen 515 MB (OPENING 104, TUTO_G_E 89, ENDING 73, TITLE_G 72, STORY 68, MENU01–06 je ~18 MB). TITLE_G ist das Anime-Intro, MENU01–06 sind die Spielszenen-Demos im Titelbild.

### SFD-Format (an allen SFDs der US-Disc geprüft)

MPEG-1-Programmstrom in 2048-Byte-Sektoren, **nur Video** (der Ton kommt aus eigenen ADX-Dateien).

- Sektoren 0–2: Pack + Systemkopf + Füllung mit dem Kopf `SofdecStream`, Private Stream 2 (`0xBF`) mit demselben Kopf und `CRITAGS`. Unverändert übernehmen.
- Jeder weitere Sektor: Pack-Kopf (12 Byte, SCR) + ein Video-PES (`0xE0`, Länge `0x7EE`): 9 × `0xFF` Füllbytes, STD-Puffer `0x602E`, `0x0F` (kein PTS), 2018 Byte Nutzlast. Das erste Video-PES trägt statt der Füllung PTS = DTS = 0; PES-Pakete, in denen ein Bild beginnt, tragen PTS/DTS.
- Ende: Endcode `0xB9` in einem eigenen Sektor, `0xFF` bis zum Sektorende.
- Original-Kodierung: 640×480, GOP 15, IBBP, VBV-Puffer 1.966.080 Bit. Die Bildrate unterscheidet sich je Video: **TITLE_G hat 24 fps**, die anderen 29,97 fps – beim Neukodieren aus dem Sequenzkopf übernehmen.
- Neu verpacken ergibt bis auf SCR/PTS-Rundung byte-gleiche Dateien. Videos durch 1 Sekunde Schwarzbild zu ersetzen funktioniert in unseren Builds; **verkleinerte Videos sind im Spiel noch nicht getestet**.

### Disc-Größe

Eine normale Disc fasst 1.459.978.240 Byte; das Original belegt etwa 1.400 MB, frei sind also nur ~60 MB. Übergroße Abbilder (Dateien hinter dem regulären Disc-Ende) laufen in Dolphin und auf echter Hardware über einen Loader (Swiss), sind aber keine Standard-Disc.

ISO-Neubau (unser `gcm.py`): eine Datei an Ort und Stelle schreiben, wenn sie vor die nächste passt, sonst in die größte freie Lücke, sonst hinter das Ende. Den freien Platz immer aus einer einzigen Belegungsliste aller Dateien berechnen (eine getrennte Lückenliste ließ einmal neue Dateien überlappen). FSTs mit Ordnern (SR Future hat `temp/…`) lassen sich erweitern, indem man Einträge hinter dem letzten anhängt: jeder Ordner endet bei oder vor der alten Anzahl, neue Einträge gehören also zur Wurzel.

---

## 3. Archivformat und Kompression

Grundlage ist Sewer56.SonicRiders (das wiederum romhacks `sonic_riders_lzss` portiert); unsere Umsetzung ist `riders.py`.

### Kompression

- Kopf: `u32 0x80000001`, `u32` entpackte Größe, mit Nullen bis `0x20` aufgefüllt.
- Bitstrom ab `0x20`, höchstwertiges Bit zuerst. Flag-Bit `1` → `u8` Rückwärts-Abstand, `u8` Länge (Kopie aus der Ausgabe, darf überlappen); Flag-Bit `0` → ein Literal-Byte (Bits sind nicht auf Bytegrenzen ausgerichtet).
- Fenster und Höchstlänge betragen je 255 Byte. Ein gieriger LZ77-Kodierer wird vom Spiel akzeptiert.

### Archiv

```
u32  Gruppenanzahl G
u8   Dateianzahl je Gruppe [G], auf 4 aufgefüllt
u16  Index der ersten Datei der Gruppe in der Offset-Tabelle [G]
u16  Gruppen-ID [G]
u32  Datei-Offsets [Dateien gesamt]   (0 = leere Datei)
...  Dateidaten, auf 0x20 ausgerichtet
```

Eine Datei endet am nächsten Offset ungleich 0 (oder am Archivende). Die Gruppen-IDs sind die Schlüssel, die unten überall verwendet werden (`0x131`, `0xA7`, …). Die Felder „erster Index“ müssen neu berechnet werden, wenn Gruppen dazukommen oder wegfallen.

### Texturarchive (GVR-Listen)

```
u16 Anzahl n, u8 0, u8 hatFlags
u32 Offset[n]
u8  Flags[n]          (nur wenn hatFlags)
char Namen[n]         (nullterminiert)
...  Texturen, jeweils "GCIX" + u32le 8 + 8 Byte + "GVRT" + u32le Länge
     + u16 0, u8 Flags (1 = hat Mipmaps), u8 Format, u16 Breite, u16 Höhe, Texeldaten
```

In Kartentexturarchiven kann der `GVRT`-Block mehr als `0x400` Byte hinter dem Eintrags-Offset liegen – danach suchen.

---

## 4. Stage-Archive: die Gruppen

| Gruppe | Inhalt |
|---|---|
| `0x64`–`0x69` | Karte als **ein großes Modell** (Kartenformat b, siehe 5.2) mit Texturarchiv |
| `0x71` | Kollision; Datei 0 = Streckenkollision, weitere Dateien = Gimmick-Kollision (Abschnitt 6) |
| `0x72` | Kamerakollision |
| `0x78`, `0x79` | Karten-Portale (zwei Sätze; `0x78` → `gpsMapPortal`) |
| `0x82` | Himmel: Datei 0 = Kuppelmodell, Datei 1 = 512×256-CMPR-Panorama |
| `0xA5`–`0xA7` | Karte in **Teilen** (Kartenformat a): Plätze aus je drei Dateien (Modell `NGOB`, Bewegung `NGMO`, Materialanimation `NGMA`), letzte Datei von `0xA7` = Texturarchiv |
| `0xC8` | besondere Spielerpfade (`gpsPath[0]`: Röhren, mehrspurige Abfahrten) |
| `0xC9` | Objektpfade (`gpsPath[1]`: Tausendfüßler-Fahrt, unsere Pfadfahrten) |
| `0xCA` | Grind-Schienen (`gpsPath[2]`) |
| `0xCB`, `0xCC` | weitere Pfadgruppen, Zweck **unbekannt** |
| `0xD2` | Kurslinie |
| `0xDC` | KI-Linie (gleiches Format) |
| `0x12D` | Portalboxen für Objekte (Sichtbarkeitsbuchstaben der Layout-Objekte) |
| `0x131` | Objekt-Layout (48-Byte-Einträge) |
| *Objekt-ID* | Objektmodelle: die Gruppe mit derselben ID wie der Objekttyp (z. B. `0x824`), Paare aus Modell und Texturarchiv |
| `0x3ED` | nur in `nTE`/`nTJ`: Minikarte und Namensgrafik |

Regeln, die wir auf die harte Tour gelernt haben:

- **Jeder Modellplatz von `0xA7` muss ein Modell enthalten**: `GetSet_Map` liest ihn ohne Prüfung. Unbenutzte Plätze bekommen ein winziges Platzhaltermodell.
- **Pfadgruppen dürfen nicht leer sein**: Code (z. B. die KI) liest Pfad 0, ohne die Anzahl zu prüfen; eine leere Gruppe liefert Nullzeiger. Einen Platzhalterpfad weit unter der Strecke anlegen.
- **Karten-Portale lassen sich nicht entfernen**: Metal City ruft `GetPortal` ohne Nullprüfung auf (Absturz / Müll-Buchstaben).
- Digital Dimension (Stage 7) hat **drei `0xCA`-Gruppen**: ein Schienensatz je Spur des Drei-Spuren-Abschnitts (`gpsPath_Skill[0..2]`). Der Stufencode schaltet die Spur bei jeder Runde weiter, siehe „Rundenwechsel (Digital Dimension)“ (Code gelesen 12.12.2026, live nicht geprüft).

### Rundenwechsel (Digital Dimension) – Code gelesen 12.12.2026, live nicht geprüft

- **Laden:** Gruppe `0x6C` (zwei Zusatzkarten) → `GetSet_Map` in `gsStObj` (+0x50, +0x5C, +0x68, +0x74, +0x80; je 0x6C-Gruppe ein Platz weiter). `0xCA`-Gruppen → `gpsPath_Skill[gs8Path_SkillNum++]`, die erste auch nach `gpsPath[2]`. In Missionen wählt `InitMissionPlayer` den Satz über Missionsbyte +0x17.
- **Auslöser:** Kollisionstyp **12** (u16 Typ @+0x14, Sub @+0x16; Sprungtabelle der Spieler-Flächenroutine, Eintrag 12). Sub 0 bedeutet „Spieler i in der Zone“ (`gsStObj+0x98[i]=1`). Sub ≠ 0 bedeutet „Zone verlassen“: der Platz wird gelöscht, und ist der Spieler der Vorderste (`player+0x102C` gleich dem Kleinsten der Fahrer, die noch nicht im Ziel sind; vermutet: Platzierung), wird `gsStObj+0x94 = 1` gesetzt. In den Modi 200, 300 und 400 ist das aus.
- **Umschalten** (Stufen-Task Region 6 = Digital Dimension / Babylon Guardian, Zustand 3): Ist +0x94 gesetzt und niemand mehr in der Zone, dann:
  - Spur `gsStObj+0x90` geht 1 → 2 → 3 → 1.
  - `gpsPath[2] = gpsPath_Skill[Spur-1]`.
  - In der ersten 0x6C-Karte bekommen die Knotenstatus +0x180, +0x200 und +0x280 (Knoten 3, 4, 5) das Bit 0x10 (unsichtbar), ausgenommen die aktive Spur.
  - Start ist Spur 1 (gesichert: `li r7,1` bei 0x0010D31C). In Digital Dimension liegt die Zone bei 2032–2654 von 7213 Einheiten Kurslänge, also vor dem Spurabschnitt (4740–6493). Runde 1 fährt dort also Spur 2, Runde 2 Spur 3 und Runde 3 Spur 1.
- **Kollision je Spur:** Typ 39–41: ist `Spur-1 == Typ-39`, wird die Fläche übergangen, sonst wirkt sie als Wand. Für 42–44 und 50–52 wird dasselbe Muster vermutet. Typ 65–68 vergleicht mit `gsStObj+0x54` (Babylon Guardian).
- **Nutzen für eigene Strecken** (vermutet, ungeprüft): Das geht auf jedem Platz der Menü-Region 7 (Digital). Nötig sind eine 0x6C-Karte mit Knoten 3/4/5 als Varianten, drei `0xCA`-Gruppen, eine Typ-12-Zone (Sub 0, dahinter Sub 1) und Wände Typ 39/40/41. Kurs- und KI-Linie wechseln nicht mit.

### Ergebnis 12.12. nachmittags: DrawMap07 und der Data-Highway-Fix (US-REL gelesen, `work/mementos/drawmap07_us.txt`)
- **[gesichert]** Der Spurwechsel-Code ist **Teil der Zeichenroutine der Region 7** und kein eigener Stufentask.
  - Die Tabelle cotsArrayMapTask (Abschnitt 2 + 0x2D08) zeigt für Region 7 auf US 0x8090D1FC = PAL `DrawMap07_15_Task` (PAL 0x10D188, Größe 0x8F4; US = PAL + 0x74 in diesem Bereich).
  - Das Muster `addi r0,r3,1 / cmpwi r0,3 / stw r0,0x90(r5)` liegt bei US 0x8090D828, also in dieser Funktion.
  - Das TE-Label lbl_0010D1FC ist dieselbe Funktion (Index 6 = Region 7).
- **Folge [gesichert]:** Der `_mapfix` (patches_us `MAP_REGION_SWAP {7: 8}`) setzt bei Varianten DrawMap08_16 ein. Damit **schaltet bei Varianten keine Spur um**. Für 7-5 muss DrawMap07_15 bleiben.
- **[gesichert] Was DrawMap07 zeichnet:**
  - `OnlyDrawMotionMatMotMap07` (US 0x8090DCE8) und `MultiDrawMotionMatMotMap07` (US 0x8090DAF0) lesen in gsStObj (0x80A7D3E8) je Kartenindex i die Felder +0x4C+4i (Modell, davon +0x28 = Absturzstelle von Data Highway), +0x58+4i, +0x64+4i, +0x70+4i und +0x7C+4i.
  - Den Index i liefert das Byte gsStObj+0x88(+k). Die Multi-Fassung geht mehrere Karten durch.
  - Die 0x6C-Gruppen landen über `GetSet_Map` in genau diesen Feldern (+0x50/+0x5C/+0x68/+0x74/+0x80 = i 1).
- **[vermutet]** Index 0 (+0x4C) ist die Hauptkarte aus Gruppe 0x67, ebenfalls über GetSet_Map geladen.
  - Unser Exporter ersetzt die Einzelkarte 0x64–0x67 durch die gestückelte Gruppe 0xA7. Damit bleibt +0x4C leer, und das Lesen von 0x28 stürzt ab.
- **Folge für Mementos (Aufgabe Strecken-Karte, abgesprochen 12.12.):**
  1. MAP_REGION_SWAP je Platz abschaltbar machen: 7-5 behält DrawMap07_15.
  2. Die Mementos-Ausgabe bringt eine Hauptkarte als Gruppe 0x67 (GetSet_Map-Format wie DD 00_0067_00..03) statt 0xA7.
  3. Dazu kommen 0x6C-Gruppen mit den Hüllen. Nach DD-Vorbild trägt die erste 0x6C-Karte Knoten 3/4/5 für die Spuren.
  - Offen: Was GetSet_Map aus den 4 Dateien je Gruppe (gno, bin, gno, gno) in welches Feld legt. Am schnellsten klärt das ein Dolphin-Lesetest mit DD (gsStObj+0x4C..0x88 anzeigen).

- Night Chase hat **drei `0x824`-Gruppen** (ein Modell je Variante plus Trümmer). Beim Kopieren eines Objekttyps in eine andere Stage *alle* Gruppen dieser ID in ihrer Reihenfolge übernehmen.
- Splash Canyon hat keine `0xC9`-Gruppe; sie lässt sich ergänzen.

### Karten-Portale (`0x78`/`0x79`, `0x12D`) – live geprüft

```
u8 0x80, u8 Boxanzahl, u8 erster Buchstabe, u8 letzter Buchstabe, u32 0
je Box (28 Byte): s16 min[3], s16 max[3], u8 Buchstabe, u8 0xFF (achsparallel), u16 0, s32 rot[3]
```

`GetPortal` nimmt die erste Box, die Kamera/Spieler enthält. Kartenteile tragen Buchstaben (`'A'` + Teilindex); gezeichnet werden nur die Teile des aktuellen Buchstabens und seiner Nachbarn (Buchstabe ±1, mit Umlauf zwischen erstem und letztem). Layout-Objekte tragen ebenfalls einen Buchstaben (Byte 3 des `0x131`-Eintrags) und werden nach derselben Regel mit den Boxen aus `0x12D` angezeigt. Eine einzige Box um die ganze Welt mit Buchstabe `'B'` und Bereich `A`–`C` zeichnet ständig die Teile A, B und C.

Knoten-Clipping (DOL `0x8006A6EC`): Bounding-Box, wenn Knoten-Flag `0x00200000` gesetzt ist, sonst Kugel mit Mittelpunkt bei Knoten `+0x60` und Radius bei `+0x6C` (Radius 0 = wird nie weggeschnitten).

#### Weltenteile im Detail (Spielcode gelesen, an allen 16 Originalstrecken geprüft, 2026-12-04)

- **Buchstabe sitzt im Knoten, nicht im Modell:** Jeder GNO-Knoten (0x80 Byte) hat bei `+0x70` ein Sichtbarkeitswort. Byte `+0x73` = Buchstabe (`0` = immer sichtbar), Byte `+0x72` = Buchstabe des zweiten Kastensatzes (dann zählt nur dieser, ohne Nachbarn). `+0x74` = halbe Kantenlängen des Clip-Kastens. Ein Modell kann viele Knoten mit verschiedenen Buchstaben haben (Originale: bis 84 Knoten).
- **Karte:** Position der **Kamera** gegen `0x79` Datei 0 (SEGA Carnival: `0x78`). Datei 1 = zweiter Satz. Ohne Portaldatei wird alles gezeichnet.
- **Objekte:** Position des **Fahrers** gegen `0x12D`. Aktiv: aktueller und nächster Buchstabe (vorheriger nur in einem Sonderzustand des Fahrers); `'?'` = immer aktiv; sonst aus.
- **Kollision** kennt keine Portale (nur Kugeln je Kollisionsnetz).
- Kein Kasten getroffen → der letzte Buchstabe bleibt. Höchstens 255 Kästen (Anzahl = 1 Byte).
- **Messwerte:** Originale zeichnen im ungünstigsten Blick meist 13.000–25.000 Dreiecke (Metal City 16.000 von 48.000, 9 Bereiche). Sie haben 6–17 Kartenbereiche und nur 2.000–4.000 Kollisionsdreiecke.

**Umsetzung in BOOST** (`tools/weltenteile.py`, Editor-Modus „▦ Weltenteile“): Die Strecke wird entlang der Kurslinie in 6–16 Bereiche geteilt (ca. 450 Einheiten je Bereich). Jedes Dreieck bekommt den Bereich des nächsten Kurspunkts. Nahe an Kreuzungen (unter 110 Einheiten zu einem Nicht-Nachbarbereich) wird es „immer sichtbar“. Jeder Bereich wird in Kacheln von 220 Einheiten zerlegt, jede Kachel ist ein eigener Knoten mit Clip-Kasten. Kamerakästen liegen alle 150 Einheiten entlang der Strecke, an Kreuzungen schmaler und vorrangig. Strecken ohne Runden bekommen einen leeren letzten Buchstaben, damit Start und Ende keine Nachbarn sind. Im Editor: Grenzen ziehen, Anzahl, Pinsel-Zonen (Bereich / immer sichtbar), Ampel je Bereich (grün bis 20.000, gelb bis 25.000 Dreiecke im Blick – Startwerte, werden mit `tools/leistungstest.py` auf dem GameCube verfeinert). Sparstufen bei Rot: 1 Kulisse nur bis 600, 2 ferne Kulisse vergröbert, 3 gröbere Unterteilung an der Strecke (noch im Test).

---

## 5. Modelle (GNO) und Texturen

### 5.1 GNO-Container

GameCube-Format von SEGA NN („Ninja“): Chunks `NGIF` (Kopf), optional `NGTL` (Texturliste), `NGOB` (Objekt), `NOF0` (Offsets aller Zeiger ungleich null), `NEND`. Zeiger sind relativ zu `0x20` (also inklusive eines `NGTL` vor dem `NGOB`).

- `NGIF +8` = **Anzahl der Datenblöcke** (2 bei `NGTL`+`NGOB`, 1 bei nur `NGOB`). Ein falscher Wert ließ Objektmodelle mit `NGTL` nicht laden (Dolphin „Invalid read from 0x34“ in `GetSet_GnoTex2`; danach fehlte die Startsequenz).
- Objektkopf: als `>4f13i` lesen; der Kopf endet bündig mit dem Ende von `NGOB`.
- Vertexpositionen liegen **im Modellraum** – beim Lesen keine Knotenmatrizen anwenden.
- Festkomma-Vertexformate: Format 4 = s16/16, Format 5 = s16/64. UVs sind s16/256 (also höchstens ±128 Wiederholungen; lange Streifen müssen je Dreieck um ganze Wiederholungen verschoben werden).
- Display-Listen: GX-Zeichenbefehle `0x91` (Dreiecke) und `0x99` (Dreiecksstreifen), also Vertexformat 1, mit u16-Indizes je Attribut (Position, Farbe, UV).
- An ein Originalmodell lassen sich Teilnetze anhängen, ohne die Originaldaten anzufassen: neue Vertex-/DL-/Materialdaten hinter `NGOB`, Kopien der vier Zeigerarrays (Vertexlisten 8 B, Primitivlisten 8 B, Materialien 8 B, Teilnetzsätze 20 B) mit neuen Einträgen, neu gezählter Objektkopf, neue `NGOB`-Größe und neues `NOF0`. Alte Indizes bleiben gültig, `NGMO`/`NGMA` funktionieren also weiter.

### 5.2 Zwei Kartenformate

| Format | Stages | Aufbau |
|---|---|---|
| a | 1–3, 8–11, 16 (+ `5M`, `13M`) | viele Teile in `0xA5`–`0xA7`; Texturindizes sind **globale** Indizes ins Texturarchiv (letzte Datei von `0xA7`), kein `NGTL` |
| b | 4–7, 12–15, 17–19 | **ein** großes Modell mit `NGTL` vor dem `NGOB` in `0x64`–`0x67`, Texturarchiv daneben; `NGTL`-Einträge 0x14 Byte, Namenszeiger bei `+4`, Namen = Archivreihenfolge mit `.gvr`, `(Anzahl, Zeiger)` bei `NGTL+8` |

Eine Stage im Format b verträgt auch eine Karte in Teilen: Gruppe `0xA7` anstelle von `0x64`–`0x69` einsetzen.

### 5.3 Materialien

Materialbeschreibung (`0x5C` Byte) + Texmap-Block (`0x14` Byte):

- Wort 0 der Beschreibung: Flags. `0x2` = **kein Backface-Culling** (funktioniert). `0x0002xxxx` bei Leuchtschildern/Effekten gesehen.
- Danach 7 Farb-Floats.
- `+0x34/+0x38/+0x3C`: GX-Blending (Modus, Quelle, Ziel): deckend/normal `1/4/5` (SRCALPHA/INVSRCALPHA), additiv `1/4/1` (Leuchtzeichen der Schienen in Metal City, Lichter), Effekt `1/1/1`.
- Erstes Wort des Texmap-Blocks (`Material + 0x5C`): Bit `0x40000000` ist bei Materialien mit Texturanimation **gelöscht** (Wasserfall in Splash Canyon `0x000C0101`; alle festen Texturen `0x400C0101`). Ist es gesetzt, bewirkt die `NGMA`-Texturverschiebung nichts.

### 5.4 Materialanimation (`NGMA`, Kartenplatz 3)

Aus den Wasserfällen von Splash Canyon entschlüsselt:

```
NGIF-Kopf wie bei GNO (letztes Byte 00 00 00 01)
NGMA-Chunk: +8 Offset des Bewegungskopfs (relativ zum Chunkanfang, NICHT in NOF0)
Kopf (0x20):     u32 0x10040010, f32 Start 0, f32 Ende (300), u32 Anzahl Teile, Zeiger Teile,
                 f32 30 (fps), 0, 0
Teil (0x28):     u32 Typ (0x01000001 = Texturverschiebung, 0x0000E001 = Materialfarbe),
                 u32 0x00020002 (Farbe: 0x00020004), u16 Material, u16 Komponente (0 = U, 1 = V),
                 f32 0, f32 Ende, f32 0, f32 Ende, u32 Schlüsselanzahl (2; Farbe 1),
                 u32 Schlüsselgröße (8; Farbe 0x10), Zeiger Schlüssel
Schlüssel:       f32 Bild, f32 Wert   (Farbe: f32 Bild + 3 f32)
```

Splash Canyon verschiebt V in 300 Bildern von 0 auf −10, in Schleife.

### 5.5 Himmel (`0x82`)

Datei 0 = Kuppelmodell (Wurzelknoten + Geometrieknoten), Radius etwa 2765, sitzt im Ursprung; Datei 1 = ein 512×256-CMPR-Panorama. Das Spiel ignoriert die Knotenskalierung beim Himmel. Die Kuppel-Vertices ×1,7 zu skalieren ließ sie verschwinden (hinter der Far-Plane) – nur verschieben. Stages ohne Himmel (Egg Factory liegt drinnen) können die `0x82`-Gruppe einer anderen Stage bekommen.

### 5.6 Texturen

GX-Formate wie üblich (I4, I8, IA4, IA8, RGB565, RGB5A3, RGBA8, C4, C8, C14X2, CMPR). Stage-Karten nutzen meist CMPR mit Mipmaps; Minikarte und Namensbilder C4 mit RGB5A3-Paletten; Kursbilder im Menü C8 + Palette.

**CMPR (Format `0x0E`):** 8×8-Kacheln zeilenweise, jede Kachel = 2×2 DXT1-Unterblöcke zu 4×4 Pixeln. Unterblock = `u16` Farbe0, `u16` Farbe1 (RGB565, Big-Endian), 4 Byte Indizes (2 Bit pro Pixel, höchstwertige zuerst, zeilenweise). Farbe0 > Farbe1: 4 Farben; Farbe0 ≤ Farbe1: 3 Farben + transparent (Index 3).

**Die volle Mipmap-Kette bis 1×1 mitliefern**, wie bei den Spieltexturen: die GPU greift bei flach gesehenen Flächen (Böden) zu kleinen Stufen und liest Müll hinter den Daten, wenn sie fehlen.

### 5.7 Grenzen

- **Texturplätze je Stage:** eine Karte darf höchstens so viele Texturen nutzen, wie das `0xA7`-Texturarchiv der Original-Stage enthält (Metal City: 70, SEGA Carnival: 217). Texturen darüber hinaus werden stillschweigend nicht gezeichnet – ganze Teilnetze verschwinden.
- **Große Dreiecke verschwinden** (live geprüft): Dreiecke, deren Ecken weit außerhalb der Sicht liegen (z. B. 343 Einheiten lange Bodenstreifen), werden verworfen → gestreifte/fehlende Böden. Unterteilen (wir teilen, solange eine Kante länger als max(40, 0,5 × Abstand zur Strecke) ist).
- Das größte Original-Stage-Archiv ist entpackt 5,56 MB groß; unsere Archive mit ~6,0 MB luden problemlos.

---

## 6. Kollision und Oberflächentypen

Gruppen `0x71` (Strecke; Datei 0 Hauptkollision, weitere Dateien Gimmick-Kollision) und `0x72` (Kamera). Kein räumliches Raster – nur Hüllkugeln je Teilnetz.

```
u16 0x0101, u16 1, u16 Anzahl Teilnetze, u16 0
Teilnetz-Eintrag (0x30):
  +0x00 Mittelpunkt der Hüllkugel xyz (f32), +0x0C Radius QUADRIERT (f32)
  +0x10 Offset der Streifentabelle
  +0x14 u32 Oberflächenattribut = (Typ << 16) | Untertyp
  +0x18 u32 0
  +0x1C Offset der Vertices (f32 xyz, nicht indiziert, Streifen hintereinander)
  +0x20 Offset der Normalen (ein f32 xyz pro Dreieck)
  +0x24 u8 Streifenanzahl, +0x25 u8 Art (kind), Rest 0
Streifentabelle: u16 Typ (1 = Dreiecksstreifen, 0 = Dreiecksliste), u16 Dreiecksanzahl
```

In den Originalen stehen nie mehr als 32 Dreiecke in einer Liste und bis zu 522 Dreiecke in einem Teilnetz.

| Typ | Bedeutung |
|---|---|
| 0 | Fahrbahn |
| 1 | Wand |
| 2 | Todesebene |
| 3 | Offroad |
| 4 | Boost |
| 5 | Rampe FF (Sprung nach vorn, flach: ny ≈ 0,96–0,97) |
| 6 | Rampe BF (Sprung nach oben, steil: ny 0,53–0,86) |
| 8 | Halfpipe |
| 9 | optionale Absprungfläche (siehe 8.5); **nicht** die Fliegerampe (Korrektur 15.12.) |
| `0x11` | **Fliegerampe** (gesichert 15.12. aus den Original-Kollisionen: attr 0x110000, kind 2, Untertyp 0; kleine flache Platten ny 0,96–0,996, Fläche 16–285, meist allein an Kanten/Lücken; Green Cave ~24×25 bei ~3 Höhenunterschied, Splash Canyon Einzelplatten ~7×6 bei ~1) |
| `0x23` | Eis |

- **Alle wirksamen Rampenflächen der Originale haben `kind` (`+0x25`) = 2.** Über unsere Rampen mit kind 0 konnte man nur drüberfahren, kein Trick – kind 2 als Ursache ist **wahrscheinlich, aber nicht bestätigt**.
- Zusätzlich gibt es senkrechte Typ-6-Paare (ny 0, Untertyp 0/1, kind 0, z. B. 33×51 Fläche); Bedeutung **unbekannt** (Auslöser?).
- Gemessene Rampengrößen: erste Rampe in Metal City (Typ 5) 10 breit × 19 lang × 5,2 hoch; Splash Canyon 20×18×3; Typ-6-Rampen 10–33 breit, 6–8 lang; Splash Canyon Typ-9-Fläche 30×30, 9 hoch, ny 0,95 (optionale Absprungfläche, früher irrtümlich als Fliegerampe geführt); die eigentlichen Fliegerampen sind Typ 0x11 (siehe Tabelle). Sichtbare Platte Green Cave `st04_fly01` (128×128, UV 0–1 über die ganze Platte, ~27×28, 4 hoch).
- Riders-Rampen speichern **keinen Landepunkt**. Der Sprung ist feste Physik aus den Kicker-Tabellen `cosKickerParam_*` in `_Main.rel` (in PAL und US gleich): drei Rampenarten (FF, BF, BF_00), je 5 Stufen, je Stufe 8 Werte: `fwd1, fwdAcc1, fwd2, fwdAcc2, rise, gravity1, gravity2, frames(int)`. Phase 1: Vorwärtstempo `fwd1` (+`fwdAcc1` pro Bild), Steigtempo `rise` minus `gravity1` pro Bild; sobald das Steigtempo 0 erreicht, gilt in Phase 2 `fwd2/fwdAcc2/gravity2`. Einheiten pro Bild bei 60 fps. Welche Stufe greift, hängt von Aufladen/Trick-Eingabe an der Rampenkante ab. Neues Rampenverhalten bräuchte neue Tabelleneinträge (nicht gemacht).

---

## 7. Kurslinie, Runden, Abschnitte, Start/Ziel

### 7.1 Kurslinie `0xD2` / KI-Linie `0xDC`

```
Kopf (0x30):
  +0x00 "GC" 00 00, +0x04 u32 0xBF
  +0x08 Offset Punkte, +0x0C Offset Segmente, +0x10 Offset Endpunkt-Tabelle
  +0x14 f32 = Parameter (+0x1C) des letzten Hauptlinien-Segments (endet an der Startlinie)
  +0x18 f32 Gesamtlänge der Hauptlinie
  +0x1C u16 0, u16 Punktanzahl, u16 0, u16 Segmentanzahl
  +0x24 u16 Linienanzahl (Haupt + Abzweige), Rest 0
Punkte: f32 xyz
Segment (0x30):
  u16 p0, u16 p1, u32 Flags, f32 halbe Breite, f32 0, 4 × f32 0,
  +0x1C f32 10 × Index auf seiner Linie (Abzweige: interpoliert)
  +0x20 f32 Länge
  +0x24 f32 Abstand von der Startlinie
  +0x28 u32 (Linie << 16) | Index auf der Linie
  +0x2C u8 100, u8 100, u8 0x3F, u8 0
Endpunkt-Tabelle: u32 Segment, das an Punkt 0 endet, dann (u16 Punkt, u16 Segment) für jedes
  Segment, das an einem Punkt > 0 endet, nach Punkt sortiert, dann (0, 0)
```

- **Kopf `+0x14` muss dem Parameter des letzten Hauptsegments entsprechen (10 × (n−1)), sonst wird die Startlinie nie erkannt.** `ChackStartGoal` vergleicht damit.
- Eine Strecke von A nach B geht mit einer geschlossenen Linie, deren Rückweg vom Ziel weit unter der Strecke zurück unter das Startfeld führt – so wird nie ein Fahrer diesem Teil zugeordnet.
- Die Fahrer stellen sich etwa 43 Einheiten hinter dem Starttor auf; Boden, Wände und Kurslinie müssen hinter den ersten Punkt reichen.

### 7.2 Start, Fahrerplätze

- Layout-Typ `0x7D0` = Starttor; es legt das Startfeld fest.
- Layout-Einträge vom Typ `0` (8 Stück) sind Fahrerplätze: jeder ruft `InitPlayer` auf. Fehlen sie, bleiben die Fahrer uninitialisiert (Nullzeiger bei Spieler `+0xA40`, Dolphin „Invalid read 0x2“ in `InitPlayerPosition`, kein Laufstart).

### 7.3 Abschnittsstrecken (mehrere „Runden“ pro echter Runde)

`ChackStartGoal(cpath r3, Spieler r4, altes Segment r5)` läuft nach jeder Segmentsuche (neues Segment = Spieler `+0x5E6`). Die beiden Aufrufstellen (COM `0x8089F6BC`, Benutzer `0x808A67D0`, beide in Sektion 1 von `_Main.rel`; Funktion bei `0x8089F92C`) lassen sich auf einen Stub umleiten, der `LandColliReaction_Goal` (`0x808A06DC`) aufruft, wenn eine Abschnittsgrenze (Segment `+0x24`) vorwärts überquert wurde, und danach das Original anspringt. Rundenzeiten, Ansage, letzte Runde und Zieleinlauf funktionieren dann wie gewohnt. Im Spiel bestätigt.

- Nur in Rennmodi zählen: `geGame_Mode` ∈ {100, 600, 700, 800}. `geGame_Mode` liegt im bss des Moduls; die Adresse wird zur Laufzeit aus dem relozierten `lis/lwz`-Paar bei `0x8089F9D8` gelesen.
- Sprünge über ~300 Einheiten (Respawn, Warps) ignorieren.

---

## 8. Objekte und gemessene Spielmechanik

### 8.1 Layout `0x131`

```
u16 0x8000, u16 n, u32 46n+8
n × 48-Byte-Eintrag:
  +0x00 u16 Typ
  +0x02 u8  (2 oder 4)
  +0x03 u8  Portalbuchstabe (z. B. 'A')
  +0x04 u16 0, +0x06 u16 Flags
  +0x08 u32 Variante
  +0x0C f32 Position xyz
  +0x18 f32 Drehung xyz in Grad (Pitch, Yaw, Roll; im Editor: Pitch negativ = vorne hoch)
  +0x24 f32 Parameter[3]
n × u16 Endwert (einer je Eintrag)
Auffüllen auf 0x20
```

Das Modell eines Objekts ist die Archivgruppe mit **derselben ID wie der Typ**, in sich geschlossen (Paare aus Modell und Texturarchiv). Fehlt einer Stage ein Modell (Metal City hat kein `0x824`), die Gruppen aus einer anderen Stage kopieren (z. B. Night Chase, Stage 9). Neue Einträge am besten als Kopie eines Original-Eintrags desselben Typs anlegen und nur Position/Drehung/Parameter ändern.

### 8.2 Objekttypen

Aus dem `InitObj`-Switch (*PAL*-REL), Sewer56s `ObjectId`-Aufzählung und eigener Beobachtung:

| Typ | Objekt | Hinweise |
|---|---|---|
| `0x0000` | Fahrer-Startplatz | 8 je Stage, siehe 7.2 |
| `0x07D0` | Starttor | legt das Startfeld fest |
| `0x07DA` | Itembox | Inhalt = Variante `+0x08` (8.3) |
| `0x0802` | Typ-Tor / Typ-Schild | Variante 0 Speed, 1 Fly, 2 Power (live noch nicht bestätigt) |
| `0x080C` | Signal | |
| `0x0820`, `0x0822`, `0x0824` | zerstörbare „Put-Break“-Objekte (Power) | Varianten mit verschiedenen Modellen, siehe 8.6 |
| `0x0834` | Ring | |
| `0x083E` | Dash-Panel | par0 = Tempo (~200) |
| `0x0848` | Dash-Ring (Flugring) | Drehung Pitch/Yaw, par0 Tempo 160–240, par1 ~0,2–1 |
| `0x0853` | bewegter Boden | |
| `0x085C` | Laufwand | |
| `0x0870` | Put-Break-Trümmer | |
| `0x139C` | Seilbahn-Sockel | |
| `0x1CE8` | Kran | |
| `0x1F40` | Spinnennetz (Green/White Cave) | `GimmickCobweb_Task`; Parameter wirken wie Winkel + 0,4/0,5/30 |
| `0x1F4A` | Tausendfüßler-Nest (Green/White Cave) | Auslösezone; Modelle `0x1F4A`–`0x1F4D` |
| `0x2EFE` | Leitkegel | nur am gerenderten Modell erkannt |
| `0x2F30` | Crazy-Taxi-Auto | nur am gerenderten Modell erkannt |
| `0x3110`–`0x3115` | Morolianer | nur an den gerenderten Modellen erkannt |

### 8.3 Inhalt der Itembox (Variante bei `+0x08`)

Aus Sewer56.SonicRiders (`ItemBoxAttribute`):

| Wert | Inhalt | Wert | Inhalt |
|---|---|---|---|
| 0 | 10 Ringe | 7 | Magnet |
| 1 | 20 Ringe | 8 | Unverwundbarkeit |
| 2 | 30 Ringe | 9 | Bombe |
| 3 | 30 Luft | 10 | Kugel mit Kette |
| 4 | 50 Luft | 11 | Zufall (der übliche Wert) |
| 5 | 100 Luft | 12 | 100 Ringe (die versteckte Box; sofort Stufe 3) |
| 6 | Speed-Schuhe | 13 | Luft voll |

Beim Testen beobachtet: Sammelt man zwei Itemboxen kurz hintereinander, kann die spätere verloren gehen (eine 100-Ringe-Box direkt hinter einer Luft-Box wurde „verschluckt“). Ursache nicht untersucht.

### 8.4 Grenzen

- **Kollisionsvorrat für Objekte:** `InitObjColli` legt 599 Einträge an (`0x257` × `0x170` Byte); `CreateColli` nimmt aus der Freiliste. Liegen alle Objekte im selben Sichtbarkeitsbuchstaben, werden alle auf einmal angelegt – 643 Objekte stürzten ab („Invalid write“ in `CreateColli+0xAC`), 398 liefen. Bei durchgehend sichtbaren Objekten **≤ ~520 Objekte** pro Stage halten.
- **Anzahl je Typ:** 244 Itemboxen (Original: 34) stürzten in `GXLoadPosMtxImm` ab, sobald viele sichtbar waren. Anzahlen je Typ nahe an den Originalen halten (Überlauf eines Zeichenpuffers vermutet, **nicht geprüft**).

### 8.5 Rampen (in Dolphin gemessen, Splash Canyon, Höhen relativ zur Rampenmitte)

| Rampe | Eingabe | Ergebnis |
|---|---|---|
| Typ 5 (nach vorn) | drüberfahren | Scheitel +11, Landung ~135 weiter auf dem Hauptweg |
| | aufladen + zurück | Scheitel +31, Landung ~140 weiter auf dem Hauptweg |
| | aufladen + vor | Scheitel +46 bei ~85, Landung ~140 weiter auf einer oberen Ebene 20 über dem Hauptweg |
| Typ 6 (nach oben) | drüberfahren | Scheitel +23 bei ~27 |
| | aufgeladen | Scheitel +51…+53 schon 25–30 nach der Rampe |
| Typ 9 geneigt (vermutet: hier wurde die benachbarte 0x11-Platte mitgemessen) | beliebig | kein Trick. Speed-Figuren bekommen nur kleine Hubbel; Flug-Figuren (oder wer ein Flug-Board fährt) steigen über ~120 Strecke um ~40 und beginnen zu fliegen |
| Typ 9 flach (optionaler Absprung, ny 1,0, an einer Stufenkante) | drüberfahren | fällt 7 tiefer auf den Hauptweg |
| | Sprung ohne Aufladen | Scheitel +13, Landung ~50 auf dem Hauptweg |
| | voll aufgeladen | Scheitel +14 bei 32, Landung ~50 auf einem Alternativweg 11 höher |

Faustregel aus Guide und Messung: Stick nach vorn = mehr Weite, zurück = mehr Höhe. Nur der stärkste Sprung erreicht einen Trick-Weg.

**Flug-Abkürzungen:** Die Dash-Ring-Kette muss **geradeaus** in Rampenrichtung beginnen (Splash Canyon: erste Ringe 29/46/59 Einheiten hinter der Rampe, ~12 hoch, Neigung ~−10, par `[170, 0.8, 0]`); erst danach darf sie abbiegen. Mit schräg beginnender Kette startete der Flug nicht.

### 8.6 Power-Objekte

- Night Chase `0x824`: drei Modellgruppen (Variante 1 kleiner Block 3,2×3,7, Variante 2 Barriere 8×2,7×4,5, Variante 3 Glastank nur ~2,5 breit).
- Ice Factory `0x824`: breite Wände – Variante 2 ≈ 31 breit (par `[1,6,2]`), Variante 3 ≈ 21, Modell `_4` ≈ 45; Variante 0 = Kiste ~3 breit (in Dreierreihen mit Abstand 5 aufgestellt).
- Splash Canyon `0x822` (`oPutBreak02`): Fässer, Variante 0 par `[0,1,0]`, ~2,6 breit, in dichten Gruppen; Varianten 1–3 (par `[0/−1,2,1]`) andere Formen.
- Babylon Guardian: 141 zerstörbare Blöcke (`0x824` Variante 0) am Rand der Hauptstrecke, Gruppen zu 5–12 etwa alle 40 Einheiten.
- Durchbrochene Power-Hindernisse kommen wieder; andere können hinter einem Power-Fahrer folgen. Jedes zerstörte Objekt füllt Luft auf.

### 8.7 Dichten und Höhen in den Originalen

Je 1000 Einheiten Rundenlänge:

| Stage | Ringe | Itemboxen | Dash-Panels (gesamt) | Dash-Ringe (gesamt) |
|---|---|---|---|---|
| Splash Canyon | 62,6 | 13,2 | 4 | 19 |
| Metal City | 76,6 | 12,4 | 48 | 6 |
| SEGA Carnival | 75,3 | 9,7 | 33 | 38 |

Trick-Rampen (Typ 5/6): nur 3–4 je Stage. Höhe über Boden: Ringe/Itemboxen 0 (Egg Factory), ~1,5 (Night Chase), 2–3 (Metal City); Dash-Panels ~0,3; Schienenpfade in Metal City im Mittel 3,7.

Mechanik laut Guide (siehe Danksagungen): je 30 Ringe eine Stufe (höchstens 3), jede Stufe bringt mehr Luft und Tempo; mit Tricks auf der Turbulenz des Führenden kommt man auf eine höhere Abkürzungsebene; die meisten Strecken haben einen automatischen Abschnitt, in dem Stick-Drehen Luft auffüllt (unsere Pfadfahrten ahmen das nach).

---

## 9. Grind-Schienen und Pfadfahrten

### 9.1 Pfad-Container (`0xC8`–`0xCC`)

```
Magic 01 02 47 43 ("\x01\x02GC"), u32 0, u32 Anzahl, u32 Offset[Anzahl] (relativ zur Datei)
Pfadkopf (0x30):
  +0x00 Offset Segmente       ((Anzahl−1) × 28 Byte: p0 xyz, p1 xyz, f32 Parameter)
  +0x04 Offset Punkte         (Anzahl × 3 f32, B-Spline-Kontrollpunkte)
  +0x08 Offset Oben-Vektoren  (Anzahl × 3 f32, Ausrichtung des Fahrers)
  +0x0C Hüllkugel-Mittelpunkt xyz, +0x18 Radius
  +0x1C u16 Punktanzahl, Rest = Endblock
```

### 9.2 Grind-Schienen (`0xCA`)

- Live geprüft: Der Fahrer folgt beim Grinden diesen Pfaden. Normale Rennen nutzen Datei 0 (Splash Canyon 4 Schienen, Metal City 3); Missionen bringen weitere `0xCA`-Dateien mit.
- Endblock des Pfads: `u16 0`, `u16` Grind-Tempo (170 / 200 / 240), Rest 0.
- **Wände werfen grindende Fahrer nicht ab** (gemessen: eine unsichtbare Testschiene durch Wände und Straßen in Kopfhöhe wurde dreimal komplett gegrindet). Nur die Schiene selbst darf nicht durch Geometrie laufen.
- Einstiegshöhe über Boden in den Originalen: 0,2 (Metal City), 0,9 (Ice Factory), 2,8 (Egg Factory); höher beginnende Schienen erreicht man über Rampen.
- Ein Schienenpfad allein ist unsichtbar; die sichtbare Schiene ist Teil des Kartenmodells. Schiene in Metal City: Leistentextur `st01_rail02`, Kastenprofil 0,36 × 0,16, Oberkante = Grind-Pfad, u = 0,101 × Bogenlänge; Leuchtzeichen `st01_rail00` (blau, Anfang) und `st01_rail01` (rot, Ende) als drei sich kreuzende 4,4 × 4,4 große Quadrate, additiv.

### 9.3 Pfadfahrten (`0xC9`, ActionPathMove)

Die Tausendfüßler-Fahrt in Green Cave bewegt den Spieler mit `ActionPathMove_Task` (US `0x808E328C`, *PAL* `0x808E32D4`); gestartet wird sie nur aus `WaitRide_Centipede` nach `PathInit_Object(Zustand, gpsPath[1], Pfadnummer)`. Pfadnummer des Tausendfüßlers = Nest-Index + 6; Stage 4 hat 12 Pfade in `0xC9`. Die Kamera kommt aus `CameraOnPathTableForObjPath` (je Stage ein u32 aus Nibbles für Pfadnummern < 8; `0xF` = keine, ungefährlich).

Die Fahrt lässt sich ohne Tausendfüßler starten (im Spiel bestätigt):

```
PathInit_Object(Spieler + 0x5EC, gpsPath[1], Pfad, 1)     ; US 0x80865FF4
task = TaskCreate(ActionPathMove_Task, 0x3A98, 1)           ; TaskCreate US 0x800E2724 (DOL)
work +0 = Spieler, +0x10 = Pfadnummer                       ; neue Tasks starten in Zustand 2
```

Nur starten, wenn der Spieler in keinem anderen Gimmick steckt (Spieler `+0x1032 == 0`). Der Task richtet den Fahrer ein, folgt dem B-Spline und gibt den Spieler am Ende mit dem Austrittstempo des Spiels in der Luft frei. `gpsPath` liegt im bss des Moduls; die Adresse aus dem relozierten `lis/addi`-Paar bei `0x808E2C90` (`WaitRide_Centipede`) lesen.

---

## 10. Menüs: Kursmenü, dritte Zeile, Grand Prix, Hauptmenü

### 10.1 Menüszenen (`TSGM<Sprache>`, Gruppe `0x9C50`)

Datei 2 = 2D-Szene der Kursmenüs, Datei 3 = ihr Texturarchiv.

```
Kopf:     u16 640, u16 480, u16, u16, u32 0x10 (Basis der Offsets),
          +0x0C u32 Teiletabelle (absolut), +0x10 u32 Objektanzahl (50), u32 ?,
          Objekt-Offsets ab 0x18 (relativ zu 0x10)
Teiletabelle: u32 Anzahl, u32 0, dann Anzahl × {u32 Textur, f32 u, v, w, h}
Objekt:   u32 Elementanzahl, u32 Größe, Element-Offsets (relativ zum Objekt)
Element:  u16 Schlüssel+1, u16 0x2C, u32 Animationsanzahl, u32 Typ<<24 | Teil, u32, u32, u32,
          s16 x, s16 y (+0x18), u32, 4 × RGBA-Ecken,
          dann ein Schlüssel je Animation, höchste zuerst:
          (u16 Art, u16 Anim, u16 Flags, u16 Wörter) + Daten
            leer         (2, a, 0, 2)
            Farbe        (3, a, 1, 7) + 0x00180010 + 4 × RGBA
            Teil         (2, a, 1, 4) + 0 + 0x04000000 | Teil
            Teil+Farbe   (3, a, 2, 9) + 4 + 0x00180010 + Teil + 4 × RGBA
```

Das u16 bei `+4` von Element 0 = Anzahl der Animationen (wie das u32 bei `+4` des Objekts). Zur Laufzeit steht in Objekt `+0x50` die Animationsnummer (`0x10000` = Zeile 1, `0x20000` = Grundzustand = Zeile 2); der Grundzustand gilt für Animationen ohne eigenen Schlüssel.

- Objekt 0 = Kursliste (2 Zeilen): Namen Teil `0x6F` (15,30) / `0x77` (15,68), Schilder `0x22` (15,28)/(15,67), Bild `0x19` (Schlüssel → `0x11`) bei (186,20), Rahmen `0x21`. Teilegrößen: Rahmen 402×122, Schild 160×30, Name 160×24, Bild 194×84.
- Teilenummern: Kursbilder 17–32, Namen 111–126 (aus dem Atlas `stagename`).
- Objekt 2 = Cup-Liste des Grand Prix mit drei Zeilen bei y 16/49/82 – Vorlage für eine dreizeilige Kursliste.
- **Teile-Tausch:** Objekt `+0x88..` 6 × s16 „nach“, `+0x94..` 6 × s16 „von“ (negativ = frei). Der Sys2d-Zeichencode (REL `0x808F84F8`) tauscht die Einträge der Teiletabelle (je 20 Byte) für die Dauer des Zeichnens. Im Kursmenü sind die Plätze 5/6 (`+0x90/+0x9C`, `+0x92/+0x9E`) frei.
- Menütexte sind Textnummern, die in Sys2d-Objekt `+0x6A` geschrieben werden (Strecken `0x270`–`0x27F`, Cups `0x280`/`0x281`; Tabellen US `0x809F35F8` Strecken, `0x809F35E0` Cups). Wo der Text selbst liegt, ist **unbekannt** (kein Klartext, nicht in `TSGM`/`TSMS`/`GTS`/`MT` gefunden).

### 10.2 Kursmenü (Helden / Babylon) und eine dritte Zeile

`CourseSelect_Task` schaltet das Auswahlbyte `work+0x1A` mit `xori r0,r0,1` um und leitet daraus die Stage ab (Region+1, Babylon Region+9). `TM2D_CourseTypeSelect` zeichnet das Feld: Teile `+0x88/+0x8A` = Bilder, `+0x8C/+0x8E` = Namen, Hervorhebung aus `work+0x1A`.

Unsere Hakenstellen (US, statisch):

| Stelle | Original | Zweck |
|---|---|---|
| `0x80939668` | `li r0,0x14` | hier stehen die Tasten noch in `r5` (Hoch = `0x1010`) |
| `0x80939684` | `xori r0,r0,1` | Umlauf 0..1 → 0..2 mit Wrap-around |
| `0x80939768` | `lbz r0,0x1A(r29)` | Eintrag 2 gewählt → Varianten-Archiv laden |
| `0x8093AB28` | `lbz r0,0x1A(r31)` | Feld: Teile-Tausch-Plätze 5/6 auf Name/Bild der dritten Strecke setzen |
| `0x8093AB34` | `lis r0,2` | Feld-Animation: Eintrag 2 → Animation 3 |

Objekt 0 der Szene braucht dann eine dritte Zeile und Animation 3 (Animationen 1/2/3 = Eintrag 0/1/2; Animation 0 blendet wie im Original die Zeilen 2/3 aus). Im Spiel bestätigt. Drei Schilder passen bei y 10/47/84 (wir nutzen 16/49/82).

### 10.3 Grand Prix

Original: 2 Cups × 5 Rennen (die letzten drei Helden-Stages werden erst im Storymodus freigespielt und fehlen im Original-Cup).

| Punkt | US (statisch) |
|---|---|
| `WorldGP_Task` | `0x8094B44C`; Stage = `Tabelle[Cup*5 + Rennen]` (`mulli 5` bei `0x8094B4AC`, `lbzx` bei `0x8094B4D8`) |
| Cup-Tabelle (1-basiert) | `0x809D3B50`; Punkte `0x809D3B5C` |
| Rennzähler | `0x809F3DF0` (−1 … 4) |
| `gu8WorldGPCupNo` | `0x80B00FB4` |
| Punkte je Platz | 10/8/6/4/3/2/1/0, in Spieler `+0xC0` (u8) |
| Pokale | ≥ 48 Gold, ≥ 40 Silber, ≥ 30 Bronze (von 50); Vergleiche bei `0x8094B700`, `0x8094B718`, `0x8094B73C` |
| Spielstand | Pokal bei `0x80B21CC0 + 0x14 + gu32Game_IsUraStage` (US `0x80A8B96C`), Bestpunkte `+0x16 + IsUra`; nur für zwei Cups ist Platz |
| Abfragen „letztes Rennen“ | `cmpwi r0,4` bei `0x80837028`, `0x8083B430`, `0x809298DC`, `0x8092D00C`, `0x8092DAEC`, `0x8092DD10`, `0x809508FC` + Pokalblock `cmpwi r3,4` bei `0x8094B6AC` |
| StageNo | `0x80A8B968` |
| Cup-Liste | `CourseSelect_Task`, Cursor `work+0xD` (0..2); A bei `0x80939490` (`lwz r3,4(r3)` = gedrückte Tasten); Zeile 2 = Regeln (`cmpwi r8,2` bei `0x809394A0`); Cup = Cursor ≠ 0 (`neg/or/srwi` bei `0x809394E4`–`0x809394EC`) |
| `TM2D_CupSelect` | ~`0x80939CF8`: Animation = (Cursor+2)<<16, wenn der Babylon-Cup offen ist (sonst 0/1). Ein dritter Cup braucht Animation 4 in Objekt 2. |
| Ergebnisfeld | mehrere TM2D-Funktionen (`0x80939EA4`, `0x80939FE4`, `0x8093A12C`, `0x8093A244`, `0x8093A394`) blenden es bei Cursor 2 aus (`cmpwi 2`) |
| Hilfetext-Tabelle | `0x809F35E0` (Eintrag 3 = −1) |

*PAL*-Symbole: `tcoau8WorldGPStageTbl` `0x809D45D0` (10 Byte), `gu8WorldGPCupNo` `0x80AFF9D4`, `s32WGPSelectInfoMessageNoTbl` `0x809F24E0`, `s32StageSelectInfoMessageNoTbl` `0x809F24F8`, `TM2D_CupSelect` `0x80939DE4`, `TM2D_SelectCourseWGP` `0x8093A624`.

Was wir geändert haben (gebaut; Start des dritten Cups bestätigt, komplette 8-Rennen-Läufe **nicht geprüft**): 3 Cups × 8 Rennen (Tabelle 24 Byte, `mulli 5` → `8`), „letztes Rennen“ überall 4 → 7, Pokalgrenzen auf 80 Punkte umgerechnet (77/64/48), dritte Zeile = dritter Cup, Regeln auf Z (roher SI-Zustand), Ergebnis des dritten Cups wird nicht gespeichert. Der Bildstreifen zeigt weiter 5 Bilder (Objekt 4, 18 Animationen = 3 × 6) – offen.

**5 Cups (2026-12-05, gebaut, im Spiel nicht geprüft):** Cup 0 Helden, 1 Babylon, 2–4 = Platz-Sets 3/4/5 („Custom-Cup“, „Custom-Cup 2“, „Custom-Cup 3“). Tabelle 5 × 8 (`GP_TABLE` Mod +0x39C0), Code bei Mod +0x3800. Die Stage-Stelle setzt `VAR_MENU` = Cup − 1 für die Cups 2–4.

| Stelle (US statisch) | Original | Neu |
|---|---|---|
| `0x809393E4` (hoch, vor dem ersten) | `li r0,2` | `li r0,4` |
| `0x80939444` (runter, nach dem letzten) | `cmpwi r0,2` | `cmpwi r0,4` |
| `0x809393BC` Hilfetext (Tabelle `0x809F35E0`: 0x280, 0x281, −1, dann Texte anderer Menüs) | `lwzx r5,r7,r0` | Haken: Cursor ≥ 2 → −1 |
| Ergebnisfeld `0x80939EAC`, `0x80939FEC`, `0x8093A134`, `0x8093A24C`, `0x8093A39C` | `beq` nach `cmpwi rX,2` | `bge` (Pokal/Bestpunkte nur bei Cup 0/1) |
| A-Haken `0x80939490` | – | A auf einem Cup, dessen Set nicht alle 8 Strecken hat (`VAR_MASKS` Bits 1–8), wird geschluckt |

`gu8WorldGPCupNo` liest nur `WorldGP_Task`. Die Szene (Objekt 2) hat jetzt 7 Animationen (Cursor + 2). Jede setzt pro Zeile den Namen (Teil + Farbe), die Platten, das Cup-Bild und den Bildstreifen. Rollen: oberste Zeile = max(0, Cursor − 2), höchstens 2 (`menu_variant.gp_five`). Der Bildstreifen ist eine 1024 × 512-Textur mit 5 Zeilen.

### 10.3a Spielstand und „alles frei“

`gsSaveData` liegt statisch bei US `0x80B21CC0` (PAL `0x80B206E0`) = bss der `_Main.rel` (Abschnitt 4) + `0xADC80`. Größe 0x7F0. Die Daten liegen unverpackt in der GCI ab 0x40 + 0x1460. Zur Laufzeit liegt das bss woanders: Adresse über die Modulliste `0x800030C8`, Abschnittstabelle +0x10, Eintrag 4.

| Versatz | Bedeutung | Neuer Spielstand (InitSaveData) |
|---|---|---|
| `+0x04..+0x13` | Stage offen (16) | nur 4..8 |
| `+0x14/+0x15`, `+0x16/+0x17` | Pokal Helden/Babylon (3 = Gold), Bestpunkte | 0 |
| `+0x18` | Babylon-Cup offen | 0 |
| `+0x19/+0x1A`, `+0x398..+0x39C`, `+0x3B4..+0x3B6` | von der Story gesetzt | teils 0 |
| `+0x347` Bits 0–2 | Mission u. a. | 0 |
| `+0x348 + Board` Bit 0 | Board nutzbar (`SetUsableGear`; Boards 0x00–0x18, 0x28–0x31, 0x46–0x4B laut `tcoau8GearListNoToNo`) | nur Board 0 |
| `+0x3A0 + Figur` | Figur frei (0..16) | 0..6 |

**Ergebnisse der Custom-Cups (Nacht 05./06.12., gebaut, im Spiel nicht geprüft):** `+0x700..+0x70B`. Alle 298 Code-Verweise auf `gsSaveData` nutzen die Basis; das höchste gelesene Feld ist `+0x6E8`, selbst im vollen Spielstand ist der Bereich null. Cup c (2..4): Pokal `+0x14 + idx`, Bestpunkte `+0x16 + idx` mit idx = 0x6E4 + 4c (Pokale +0x700/+0x704/+0x708, Punkte +0x702/+0x706/+0x70A).

| Stelle (US) | Original | Neu |
|---|---|---|
| `0x8094B6AC` | `cmpwi r3,4` | `cmpwi r3,7` für alle Cups |
| `0x8094B6F0` | `clrlwi r0,r7,24` | Haken: Cup 2–4 → r6 = idx statt IsUra |
| `0x80939ED8`, `0x8093A018`, `0x8093A3BC` | `extsb` (Cursor) | Haken: Index für Zehner, Einer, Pokal-Symbol |
| `0x80939EAC`, `0x80939FEC`, `0x8093A134`, `0x8093A39C` | `beq` (Cursor 2) | `nop`: Feld bei allen Cups sichtbar |
| `0x8093A24C` | `beq` | `bge` (Feld aus +0x1B nur bei Cup 0/1) |
| `0x8093A3C8/E4`, `0x8093A400` | `cmplwi r0,48/40/30` | 77/64/48 (Pokal-Symbol bei 80 Punkten) |

**Chaos Emerald (nur analysiert):** Board 0x12, Figurenmaske `gsGearParam`+0 (US `0x809EA240` + Board·0x1D0) = 0x801 (Sonic + Super Sonic). `CharaSelect_Task` (PAL `0x8093F634`) setzt bei Board 0x12 jede Figur auf 0x0B Super Sonic; `iLoadModelData` (PAL `0x8093FAC0`) lädt dann immer das Super-Sonic-Modell (Buchstabe P). Maske öffnen heißt also: jede Figur wird Super Sonic.

**Alles frei (2026-12-05, gebaut, im Spiel nicht geprüft):** `_unlock_code` (Mod +0x3A00) setzt in jedem Bild des Titel-/Hauptmenüs (Stelle `0x80913C50`, im Hauptmenü-Sperrcode mit aufgerufen) alle diese Bytes. Pokale und Bestzeiten bleiben, wie sie sind. Ohne Speicherkarte, mit neuem und mit altem Spielstand ist damit alles offen.

### 10.4 Hauptmenü (Modusauswahl) und Spielerbegrenzung

- 6 Einträge: 0 Rennen, 1 Story, 2 Mission, 3 Tag, 4 Survival, 5 Shop. Anzahl der Untermenü-Einträge (`tcoau8ModeSelectSubNumList`): `0F 0E 0A 01 0E 03`.
- `TitleSequence_Task` US `0x809130B8`; `r27 = 0x809D2738` (Anzahlen bei `+0xC8`: `06 04 04 00 0F 0E 0A 01 0E 03`, Auswahlfunktionen bei `+0xEC`). Menü-ID `work+0x39` (0 = Hauptmenü, **in manchen Untermenüs aber ebenfalls 0**), Cursor `work+0xD`.
- Eingabe (US): normal `0x80913C50`, hoch `0x80913CA8`, runter `0x80913D04` (Anzahl in `r25`, Spielstand-Bit in `r29`; *PAL* weicht ab: `r26`/`r25`, hoch `0x80913E3C`, runter `0x80913E94`). Mission wird übersprungen, solange sie gesperrt ist (Spielstand `+0x347` Bit 0).
- `ModeSelect` US `0x8091638C` liest `0xD` bei `0x809163C0`; Rückkehr aus Untermenüs über `work+0xE`.
- `TM2D_ModeSelect` US `0x809179CC`; Eintragsnummer `lbz r3,0x37(r30)` bei `0x809179F4`; Punkt vor dem Zeichnen `0x80917B3C` (`mr r3,r30`).
- Menüobjekte (zur Laufzeit im Abstand `0xC0`): `+0x36` = `0xB4` bei Hauptmenü-Objekten (Untermenüs `0x7F`; Extras/Optionen ebenfalls `0xB4`, aber andere Menü-ID), `+0x37` Eintragsnummer, Bit 3 von `+0x57` **blendet den Eintrag aus** (graut ihn nicht aus), `+0x61` Positionsplatz (steuert Y in `+0xA4` = 100 + 38 × Platz), `+0x88` Beschriftungsteil (Modus + 5).
- `TM2D_SelectCursorEffect` setzt die Position des Lichteffekts `obj+0x61` aus dem Cursor; US-Hakenstelle `0x80916F70`. Wer dort Objekte außerhalb des Hauptmenüs anfasst, stürzt in einer Sys2d-Animation ab (statisch `0x808F5A60`) – auf `+0x36 == 0xB4` prüfen.
- **Spielerbegrenzung:** `CharaSelect_Task` setzt die Zahl der beitretbaren Spieler (`work+0x4A`) aus `work+0x48`: 1 → 1, 2 (Grand Prix) → 2, sonst 4. US `0x8093D5E0` `li r0,4`. Mit 2 bekommt der Controller, der als zweiter beitritt, das zweite Feld.

*PAL*-Symbole: `ModeSelect` `0x80916544`, `TM2D_ModeSelect` `0x80917B84`, `tasModeSelect` `0x809F0D74`, `tasStoryModeSelect` `0x809F0EA4`, `Story_Task` `0x8093BA04`, `CharaSelect_Task` `0x8093D564`, `TM2D_CharaSelEntry` `0x80940C54`, `AutoEntryPad` `0x8093B970`.


### 10.5 Einstellungsmenü im Spiel (2026-12-06)

Eigenes Menü nach dem Vorbild von Riders TE, aber mit eigenem Code (`tools/einstellungen.py`, `patches_us._settings_code`). Der ausgeblendete Story-Platz im Hauptmenü wird zum 4. Eintrag „Einstellungen“ (Hauptmenü `0, 2, 5, 1`). Nur US-Fassung; SR Future hat ein eigenes Hauptmenü.

- **Beschriftung:** Teil 6 der Hauptmenü-Szene (`TSGM<Sprache>`, Gruppe `0x9C50`, Datei 0 = Szene, Datei 1 = Texturen; Beschriftungsatlas `ms_so_txt_00`, Teile 5–10 = Modi 0–5) zeigt auf eine neue Textur `x_einstellungen`. Das Wort wird aus dem Atlas des Spiels geschnitten („Audio-Einstellungen“ → „Einstellungen“; E: „Setting“ + „s“, F/S/I: erstes Wort ihres Audio-Eintrags).
- **Schrift:** `RenderText` (DOL `0x80007300`: x, y, RGBA, Breite, Zeilenabstand, Text-Nr., Texttabelle, Textur, f1 = Tiefe) mit der Menüschrift, die im Hauptmenü geladen ist: Unterschrift 0 = Gruppe `0xA08C` von `TSGM<Sprache>` (`gasSubFont` DOL `0x801AFC9C`, je `0xC`; Texturen `gpasTexList_SubFont` `0x801AFC60`, je 4). Textdatei: `u16 Breite, u16 Höhe, Glyphe, u8 Zellbreite 18, u8 0, u32 Anzahl`, dann Zeiger auf Zeichenketten. Glyphe = 2 Bytes `(0x40 | Breite, Zelle)`; `80 02` Leerzeichen, `80 01` neue Zeile, `80 00` Ende. Textur 1024 × 64, Zellen 18 × 18, 56 je Zeile. **Jede Sprache hat nur ihre eigenen Zeichen in eigener Reihenfolge** → Zuordnung über Pixelvergleich mit der deutschen Schrift (`GERMAN_CELLS`). Die japanische Schrift hat fast keine lateinischen Buchstaben.
- **Haken (US):** Eingabe `0x80913C50` (r28 = Eingaben: `+0` gehalten, `+4` gedrückt, `+0xC` Wiederholung; nach unserer Auswertung genullt, damit das Spiel nichts sieht), Hilfetext `0x80913C78` (`lwzx r0,r5,r4`, CR0 lebt → CR7), Liste zeichnen `0x80917B58` (nach `Sys2d_DrawObject` des Eintrags 0), Einträge/Licht ausblenden über die vorhandenen „grey“/„effect“-Haken, Menüton REL `0x80915F50` (r3 = `0xA9000000` bewegen, `0xA9000200` zurück; über die Rücksprungadresse relativ angesprungen).
- **Speicherort:** Bitfeld im Spielstand `+0x70C` (vom Spiel ungenutzt, hinter dem Cup-Speicher), jede Hauptmenü-Runde nach `VAR_OPTS` (Mod `+0x4E00`) gespiegelt. Bits: 0 Rennmusik aus, 1 unendlich Luft, 2 unendlich Ringe, 3 Anzeigen aus, 4 Nebel aus, 5 Autopilot, 6 Angriffe aus.
- **Wirkung:** Musik: die Stage-Musik-Haken starten kein Lied. Luft/Ringe/Autopilot: im Abschnitts-Stub für jeden Fahrer (Luft `+0x984` = `+0x8F8 + Stufe·0x38`, Stufe `+0x102E`; Ringe `+0xB98` = 100; Ring-Gear = Bit `0x400` in `+0x9D4`; Autopilot: Mensch (`+0xBD` = 0) mit Z gehalten + Steuerkreuz unten → `+0xBC` (KI fährt) umschalten; Controller-Zeiger `+0`, gehalten `+8`, gedrückt `+0xC`). Anzeigen: DOL `0x800659C0` (2D-Element zeichnen) kehrt sofort zurück, solange ein Rennen läuft (Fahrer-Stempel `gu32GameCnt` `0x8021BB64` höchstens 2 Bilder alt). Nebel: `0x8084A0C4` setzt Nebelanfang/-ende 0/0 (wie TE). Angriffe: Angriffsprüfung `0x80898154` springt mit r3 = 0 zum Ende `0x808985C8`.
- Mod-Bereich dafür auf `0x6000` vergrößert (Arena `0x80235000`); Hauptmenü-Code liegt jetzt bei `+0x4A00`.
- **„Alle Typen“ / „All types“ (Bit 8 = `OPT_TYPES` 0x100, 15.12.; Nutzer „Für das Einstellungsmenü wäre das super!“, „Noch vorher“ = vor dem 24.12.):**
  - Bit 7 war schon die Leistungsanzeige, darum Bit 8. Der Spielstand-Wert ist ein u32 an `+0x70C`, Bit 8 liegt im Byte `+0x70E`. Das Spiel nutzt es nicht.
  - Wirkung im Abschnitts-Stub (jeder Fahrer, jedes Bild): Ist das Bit gesetzt und ist der Fahrer menschlich (`+0xBD` = 0), schreibt der Stub `typeAttributes` `+0xBD3` = 7.
  - Die Bits sind Speed 1, Flug 2, Power 4 (TE `gear.hpp`). Das Spiel bildet den Wert einmal in InitGearData aus `1 << Figurtyp | Board.extraTypeAttributes` und setzt ihn auf 0, wenn Bit 13 der Board-specialFlags gesetzt ist (TE `vanilla_initgeardata.cpp`).
  - Weil der Stub jedes Bild schreibt, wirkt es auch, falls das Spiel den Wert später neu setzt.
  - CPU-Fahrer und Board-Werte bleiben unverändert: Luft-/Ringverbrauch, Luftgewinn und `+0xF8` specialFlags.
  - Wirkt auf allen Strecken, auch den Originalen.
  - **Gesichert (Dolphin 15.12.):** Super Sonic mit Chaos Emerald hat vom Spiel selbst Typ 7, Sonic mit Standard-Board Typ 1.
  - **Gesichert:** `+0xBA` vor dem Rennen umschreiben ändert nur das Modell. Der Typ blieb 1 (Tails).
  - **Noch nicht gesichert:** Testbau und Dolphin-Prüfung des Menüpunkts stehen aus.

---

### 10.6 Testfahrten aufzeichnen (Phase 4, 2026-12-06)

Ziel: Fehler in Strecken schneller finden. `tools/testfahrt.py` liest während der Fahrt in Dolphin 20-mal pro Sekunde
über dolphin-memory-engine mit (nur lesen) und schreibt je Rennen `strecken/<Strecke>/testfahrten/<Datum_Zeit>.json`
(unbekannte Strecke: `testfahrten/stage_<n>/`). `--messen` schreibt Rohwerte nach `work/testfahrt_messung.csv`.

Speicher (USA, TE-Decomp `include/riders/player.hpp`, `asm/sbss.s`, `asm/_Main/bss.s`, live geprüft 2026-12-06):
Fahrer-Abstand 0x1080, x/y/z +0x1E4, Tempo f32 +0xAAC (Rennen ~0,7–1,2), Luft +0x984, Ringe +0xB98, Runde u8 +0x102A
(0 vor der Startlinie), Gimmick +0x1032 (≠0 z. B. Kanone/Pfadfahrt, Zustand dann 0), Zustand u8 +0x1034
(3 Tod, 5 Fahren, 6 Sprung, 7 Fallen, 8/9/0xC Rampen, 0x10 Turbulenz, 0x12 Grind, 0x13 Flug, 0x1A Startschock),
gu32GameCnt 0x8021BB64 (60/s), gu32Game_PauseFlag 0x8021BB88, CurrentStage = Fahrerdaten + 0x9568 (1–16),
Strecke über `VAR_VARIANT` (1/2/3 = X/Y/Z) und `zielplaetze.json`.

Ereignisse: absturz, fall_lang (> 2,5 s Fallen), grind_start/-ende, absprung (+ Flugzeit „luft“), landung, flug_start/-ende,
anprall (> 45 % Tempo in 0,2 s weg), haengt (> 3 s stehen), teleport (Sprung > 60 Einheiten ohne Gimmick),
pause (Start = Markierung), runde. Zeit = Rennzeit ohne Pausen; eine angefangene Runde wird nicht gezählt.
Koordinaten in Riders-Einheiten, der Editor rechnet mit `route.scale` um.

BOOST: Haken „Testfahrt aufzeichnen“ beim Dolphin-Start mit Schnellwechsel (Auftrag `testfahrt`, `/api/open
{aufzeichnen, strecke}`), „■ Aufzeichnung beenden“ (`testfahrt_stop` → `work/testfahrt.stop`). Der Rekorder endet
selbst, wenn Dolphin 2 Minuten fehlt. Schnellwechsel-Aufträge werden abgelehnt, solange Dolphin läuft.
Strecken-Editor: Feld „Testfahrten“ (Linie nach Tempo oder je Fahrt, mehrere übereinander, Symbole anklickbar,
Rundenzeiten), Pausen/Abstürze/Fälle/Hänger erscheinen in der Prüfliste. „▶ Testen“ baut jetzt Strecke +
Schnellwechsel (ganze ISO wählbar).

- **Anzeige (09.12. abends):** Haken „Testfahrten“ in der oberen Leiste schaltet Fahrlinien und Marken ein/aus (gemerkt im Browser, `localStorage` „srx-testfahrten“). Gezeigt wird nur der **neueste** Test; ältere lassen sich in der Liste unter „Testfahrten“ dazuschalten. Eine neue Aufzeichnung ersetzt beim Aktualisieren die angezeigten statt sie zu ergänzen. Sortiert wird nach Dateiname (`<Datum>_<Zeit>[_cpu].json`), weil „start“ in zwei Schreibweisen vorkommt (`_` und `T`) – vorher galt in Toxic der älteste CPU-Lauf als neuester.

### 10.7 Schnellstart einzelner Strecken und Test-Dolphin (2026-12-09)

**Bedienung:** Jeder belegte Platz im Kursmenü hat unten rechts einen Knopf „▶ 2-3“. Ein Klick startet ein eigenes
Test-Dolphin mit dem Schnellwechsel-Ordner (US oder Future, Auswahl „Schnellstart mit“) und springt ohne Menüs direkt
ins Freie Rennen auf diesem Platz. „■ Test-Dolphin beenden“ schließt nur dieses Dolphin. Vorher muss der Schnellwechsel
gebaut sein. Keine Savestates.

**Test-Dolphin (gesichert, getestet):** `tools/dolphin_steuerung.py`. Eigener Benutzerordner `work/dolphin_test`
(Kopie der Einstellungen, Controller-Profile und Riders-Spielstände des Nutzers; erzwungen: Stopp ohne Rückfrage,
keine Fehlerfenster, keine Updates, kein Vollbild). Start mit `-u <Ordner> -b -e <main.dol>`. BOOST merkt sich
Prozessnummer **und** Startzeit in `boost_pid.json` und beendet nie ein anderes Dolphin. Beenden: erst Fenster schließen
(8 s), sonst hart. Fehler kommen als verständlicher Satz.

**Wie der Sprung ins Rennen geht (gesichert, US-REL, statische Adressen):** Das Spiel wechselt Szenen über einen Zeiger G
(`0x809D937C`, +4/+8 Argumente). `0x80837A38` setzt ihn, der Umschalter `0x808375B4` startet im nächsten Bild Aufgabe G
und löscht den Zeiger. Das Freie Rennen aus dem Menü macht: `CurrentGameMode = 700`, dann G = `0x8083D4C0`.
`tools/schnellstart.py` schreibt per dolphin-memory-engine `CurrentStage` (Fahrer + `0x9568`), die Variante
(`VAR_VARIANT`/`VAR_MENU`, 0 = Original, 1–3 = X/Y/Z), `CurrentGameMode` (Fahrer + `0x9560`) und zuletzt G.
Laufzeitadressen: REL-Verschiebung über ein 16-Byte-Muster bei `0x80837A4C`, G aus dessen lis/addi, Fahrer über
`find_players`. Platz `r-1`/`r-2` = Original Stage r bzw. r+8, `r-3..5` = Stage r mit Variante 1–3.

**Stolperstein (gesichert):** Ohne angeschlossenen Controller setzt das Spiel nach ~65 s auf den Titel zurück
(Reset-Handler REL `0x8084D1C0`). Der Knopf in BOOST nutzt den
GC-Adapter des Nutzers, Spieler 1 fährt man selbst – der Adapter muss also eingesteckt sein. Automatische Läufe ohne
Controller (`schnellstart.py --boost … --nachgebildet`, später der CPU-Testlauf) starten mit nachgebildetem Controller
an Anschluss 1 (`-C Dolphin.Core.SIDevice0=6`, nur für diesen Start) und lassen Spieler 1 von der CPU fahren.

**Nur einzelne Plätze neu exportieren (2026-12-09):** `python tools/build_overclocked.py --schnell --nur 3-3` (mehrere: `--nur 3-3,2-5`). Nur diese Plätze werden neu exportiert; alle anderen Plätze übernehmen ihren letzten Export unverändert, auch wenn sich der Exporter geändert hat. Gedacht zum Testen einer einzelnen Strecke, ohne die übrigen mit neuem Exporter-Stand zu bauen. Achtung: Die anderen Plätze sind dann absichtlich veraltet; ein späterer Bau ohne `--nur` exportiert sie neu.

### 10.8 CPU-Testlauf (2026-12-09)

**Bedienung:** BOOST, Reiter „Aktive Strecken“, Bereich „CPU-Testlauf“. Strecken anhaken (vorausgewählt: alle belegten
Plätze), Runden (1–3) und Fahrer (4 oder 8) wählen, „▶ Testlauf starten“. Gespielt wird der Schnellwechsel, der oben
unter „Schnellstart mit“ steht. Jede Strecke wird einmal komplett nur von CPU-Fahrern gefahren, Dolphin läuft dabei so
schnell wie der PC kann (Testrechner etwa 7-fach: 3 Runden Moonlit Canyon in 47 s). Danach gibt es je Strecke eine
Zeile (im Ziel / Fehler, Renn- und Rundenzeiten). Ein Klick auf die Zeile klappt die Fehler auf, ein Klick auf einen
Fehler öffnet den Strecken-Editor genau an der Stelle, mit dieser Fahrt eingeblendet. „■ Testlauf abbrechen“ endet
nach der aktuellen Strecke.

**Erkannte Fehler (je Fahrer):** Absturz (das Spiel setzt den Fahrer zurück), unter dem Boden (> 60 Einheiten unter dem
tiefsten Boden der Strecke), hängt fest (4 s kaum bewegt), weit weg von der Kurslinie (> 150 Einheiten für 3 s),
Runde auffällig kurz/lang (unter 60 % / über 170 % des Mittels aller Runden), nicht ins Ziel (Spieler 1 nach 6 Minuten
Rennzeit), Spiel eingefroren (Bildzähler steht 10 s), Dolphin abgestürzt (wird neu gestartet, der Lauf geht weiter).
Die Grenzwerte sind erste Schätzungen und werden an echten Läufen nachgestellt.

**Dateien:** je Strecke `strecken/<ordner>/testfahrten/<Datum>_cpu.json` (Version 2: Spieler 1 wie eine normale
Testfahrt, alle Fahrer unter `fahrer`), Zusammenfassung `work/cpu_testlauf/letzter.json`. Der Strecken-Editor zeigt
unter „Testfahrten“ die Linie von Spieler 1 und die anderen Fahrer als dünne farbige Linien.

**Wie es geht (gesichert, gemessen):** `tools/cpu_testlauf.py`. Vor dem Start `InGamePlayerCount` (DOL `0x8021B8C0`)
= Fahrerzahl und die Runden in `ruleSettings` (Bits 0–6, Zeiger G − 4, Standard `0x02A8FF03`). Der Rennstart setzt den
CPU-Schalter (+`0xBC`) zurück, darum wird er gleich nach dem Laden für alle auf 1 gesetzt; Spieler 1 wird nicht
künstlich ins Ziel gesetzt. Rennende: `gs8Game_GoalUserNum` (Fahrer + `0x9574`) ≥ 1, ModeDetail wird `0x2C0`. Danach
startet die nächste Strecke direkt aus der Siegerehrung. Tempo: `-C Dolphin.Core.EmulationSpeed=0`. Figuren 0–7 =
Sonic, Tails, Knuckles, Amy, Jet, Storm, Wave, Eggman.

### 10.9 Fahrbahnbegrenzung frei setzen (2026-12-09)

Die gestrichelten Linien im Strecken-Editor sind die unsichtbaren Wände (Korridor). Normal liegen sie je Routenpunkt quer zur Fahrtrichtung, im Abstand „Breite links / rechts“.

- **Modus „▭ Begrenzung“:** zeigt alle Randpunkte (links und rechts je Routenpunkt). Anklicken und Ziehen verschiebt einen Randpunkt frei (türkis). `Entf` löscht ihn (rot): Die Wand läuft dann gerade vom vorherigen zum nächsten verbliebenen Randpunkt, es entsteht kein Loch. Knöpfe: Randpunkt zurücksetzen, Randpunkt löschen, alle zurücksetzen. Im Modus Route geht freies Ziehen mit `Alt`.
- **Gespeichert** in `route.json` am Routenpunkt: `kl` / `kr` = Versatz `[dx, dz]` des freien Randpunkts vom Punkt (Level-Einheiten), `ol` / `or` = Randpunkt gelöscht. Ohne diese Felder gilt die Breite wie bisher.
- Wird ein Randpunkt weiter nach außen gezogen als die Breite, wird die Breite mitgehoben: Der Exporter behält Boden nur bis zur Breite.
- **Exporter** (`export_seaside._free_edges`): Auf jedem Abschnitt neben einem freien oder gelöschten Randpunkt läuft die Wandkante gerade zwischen den verbliebenen Randpunkten; das Heranziehen an die Bodenkante entfällt dort.
- Anlass: In engen Kehren (Toxic Factory, Punkte 189–196) stehen die Innenwände beider Schenkel quer über dem anderen Schenkel, alle Fahrer blieben im Keil hängen.
- **Gesichert:** Editor (Klicken, Ziehen, Löschen, Rückgängig) und Export an einer Kopie. **Offen:** Spieltest.
- **Zäune folgen der Begrenzung (09.12. abends):** `build_set2.rand_frei` nutzt für die Zaunlinie dieselbe Regel wie `_free_edges`: freier Randpunkt = Punkt + Versatz, gelöschter wird übersprungen und die Nachbarn werden gerade verbunden. Gilt für Set-2-Strecken mit Zaun (Hyrule, Termina, Delfino, Bianco), wenn die Linie aus dem Editor stammt. Beim Neubacken bleiben `kl/kr/ol/or` sowie `ausschnitte` und `models` in `route.json` erhalten (`build_set2`/`build_set3`); vorher gingen die Randpunkte verloren. Geprüft an Termina: Zaun genau auf allen 7 freien Randpunkten (Abstand 0,0). **Offen:** Spieltest; Termina hat schon vorher (auch ohne diese Änderung) eine Wand quer über die Fahrbahn bei Punkt 145→146 (x −104…56, z 427…388 Riders), vermutlich aus den Randpunkten am Rundenende (Punkt 0 gelöscht, Verbindung über den Startvorlauf `pre`).
- **Rundenende behoben (09.12. spät):** Ursache war der Startvorlauf `pre` (43 Einheiten hinter Punkt 0 in Startrichtung). Seine Wand stand quer über dem ankommenden Schenkel, wenn die Runde am Start eine Kehre macht. `_free_edges` sucht bei Rundenstrecken (`corr.loop`) den vorigen und den nächsten verbliebenen Randpunkt jetzt über das Rundenende (letzter Punkt → Punkt 0). Die Proben des Vorlaufs werden rückwärts auf das Rundenende gelegt, aber nur, wenn Punkt 0 oder der letzte Punkt bearbeitet ist. Gegenprobe: DK Mountain und Toxic (Kehre 189–196) exportieren byte-gleich; Termina ohne Querwand (streckenpruefung). Dino Dino Jungle ändert sich nur in den Wänden des Vorlaufs (Randpunkt rechts an Punkt 0 und am letzten Punkt), ebenfalls ohne Querwand. Bei Termina bleibt links am Start eine Öffnung zur Kehre, weil der Nutzer den Randpunkt dort gelöscht hat. Sicherung `work/umbenennung_sicherung/export_seaside_vor_rundenende.py`, Testskript `work/fe_test.py`. **Offen:** Spieltest.

### 10.10 Auswahl im Strecken-Editor: Darüberfahren und großzügig anklicken (2026-12-09)

Was in „Begrenzung“ gut klappte, gilt jetzt in allen Modi:

- **Trefferfläche 16 px** um jeden Punkt (Routen-, Rand-, Schienen-, Pfadfahrt-, Flächenpunkte, Testfahrt-Zeichen, Spielobjekte ohne Modell). Liegen mehrere in Reichweite, gewinnt der nächste zum Mauszeiger.
- **Darüberfahren zeigt, was ein Klick nimmt:** Hand-Zeiger, gelber Ring bzw. gelber Rahmen (Objekte, Bibliotheksmodelle, mindestens 20 px groß) und eine kurze Beschriftung, z. B. „Rampe R3 FF“, „Schiene 2 · Punkt 4“, „Abschnitt 2 · ziehen“. Darüberfahren und Klick benutzen dieselbe Suche (`pickAt` / `hoverAt`), es wird also genau das Hervorgehobene genommen.
- **Rampen:** Dreieck, Pfeil und Beschriftung greifen die Rampe (ziehen = verschieben, rechts öffnet sie zum Bearbeiten), die Pfeilspitze dreht sie.
- **Abschnitts- und Weltgrenzen:** der ganze Balken samt Beschriftung ist greifbar, nicht nur der Fußpunkt.
- **Objekte/Modelle:** Liegt die Maus mitten in einem größeren Modell, gewinnt das vorderste; sonst das nächste zum Mauszeiger (Ringe in einer Reihe nehmen nicht mehr den Nachbarn). Das Rechtsklickmenü wählt genauso.
- Klick daneben wirkt wie bisher (neuer Punkt, neues Objekt, Rahmenauswahl, Kamera). Neue Punkte direkt neben vorhandene setzen: näher heranfahren.
- **Versatz behoben:** Der Nutzer musste den Zeiger rechts unterhalb eines Objekts halten. Ursache (vermutet, nicht nachgestellt): Die Zeichenflächen wurden nur bei Fensteränderung neu vermessen; änderte sich die Ansicht anders (Seitenleiste, umbrechende Werkzeugleiste, anderer Bildschirm/Skalierung), passten Zeichnung und Mausposition nicht mehr zusammen. Jetzt prüft jedes Bild die Größe, ein Beobachter meldet jede Größenänderung der Ansicht, und die Umrechnung Maus ↔ Bild nutzt die angezeigte Größe.
- Testschnittstelle: `__ed.pick` (`project`, `at`, `hoverAt`, `hover`, `focus`, `sel`, `objPos`, `distPos`, `setMode`).
- **Gesichert** (Test-BOOST, echte Maus, 10–15 px neben dem Ziel): Rampe, Routenpunkt, Randpunkt, Schienenpunkt, Pfadfahrtpunkt, Flächenpunkt, Spielobjekt, Abschnittsgrenze, Weltgrenze – Hervorhebung, Auswahl, Ziehen, Rückgängig; Ansicht schmaler ohne Fensteränderung = Zeichenfläche passt sich an. **Nicht mit der Maus geprüft:** Bibliotheksmodelle (keine Strecke hat welche; gleicher Code wie Objekte). **Offen:** Bestätigung des Versatz-Fehlers beim Nutzer.

- **Achsenpfeile (09.12. nachgebessert):** Die Pfeile X/Y/Z waren nur 5 px neben dem Schaft und erst ab 30 % seiner Länge greifbar, das Objekt selbst dagegen 16 px – nahe am Objekt griff man deshalb immer das freie Verschieben. Jetzt: Pfeilspitze im gleichen 16-px-Fang, Schaft 9 px ab 15 % der Länge, der nächste Pfeil gewinnt, Pfeile vor Ringen und vor dem Objekt. Nur 8 px um den Objektpunkt bleiben für freies Verschieben auf dem Boden. Beim Darüberfahren wird der Pfeil/Ring gelb verdickt mit Hinweis („nur hoch / runter (Y)“, „drehen“ …). Geprüft mit echter Maus an Ring und Rampe.

### 10.11 Rampen als ein Objekt je Art (2026-12-09)

Eine Rampe im Strecken-Editor ist jetzt ein Objekt aus sichtbarem Keil und Sprungfläche.

- **Rampenarten** (volle Breite × Länge × Höhe, Riders-Einheiten): Weit (wie Original) 18×14×4,5 · Weit schmal (Metal City) 10×19×5,2 · Weit flach (Splash Canyon) 20×18×3 · Hoch 20×7×6 (Höhe geschätzt aus der Neigung, nicht gemessen) · Flieger groß (Splash Canyon) 30×30×9 · Flieger klein (Green Cave) 13,5×13,5×4 (Höhe geschätzt). Quelle der Maße: Abschnitt 6 und 8.5.
- **Seitenleiste Rampen:** „Neue Rampe“ wählt die Art, die ein Klick setzt. Bei gewählter Rampe: „Art“ wechseln, B/L/H fein ändern (passt keine Art mehr: „eigene Maße“).
- **Gespeichert** in `route.ramps[]`: `type`, `fly` (nur Fliegerampe; wird beim Wechsel auf FF/BF jetzt gelöscht – vorher blieb es stehen und der Exporter baute trotzdem eine Fliegerampe), `half_width`, `length`, `height`, `art`.
- **Anzeige:** Der Editor zeichnet den Keil selbst aus diesen Werten (wie `export_seaside.ramp_kickers`), er wandert beim Verschieben/Drehen mit, der Keil ist direkt anklickbar. Der Keil ist ein fester Körper im 3D-Bild mit Tiefe (Boden, Zäune und Wände verdecken ihn – man sieht, ob er im Boden steckt); die gewählte Rampe bekommt zusätzlich einen blau gestrichelten Umriss. **Eine Rampe = ein Objekt (09.12.):** Das sichtbare Modell entsteht beim Export aus genau dem Eintrag in `route.ramps` (`export_seaside.rampen_keile`, gleiche Ecken wie `ramp_kickers`); alte eingebackene Rampenteile (Texturen `x_rampe_*`, Baukasten-Teile „Weit-/Hoch-/Fliege-/Trick-Rampe“) wirft der Export heraus (`alte_rampen_maske`). Die Bauwege bauen keine eigenen Rampen mehr, und `tools/rampen_alt_entfernen.py` hat die alten Teile aus allen level.bin gelöscht. Der Editor fragt BOOST (`/api/rampen_alt?strecke=…`) nach übrig gebliebenen alten Rampendreiecken und lässt dieselben weg wie der Export (ohne BOOST nur die `x_rampe_*`-Keile) – Editor und Spiel zeigen also dieselbe eine Rampe.
- **Bau (umgesetzt 09.12. abends, Streckenkarte):** Der Exporter (`export_seaside.level_daten`) wirft beim Export alle alten Rampenmodelle aus der Strecke (Texturen `x_rampe_*` und die Baukasten-Teile Weit-Rampe/Hoch-Rampe/Fliegerampe/Trick-Rampe, Dreieck für Dreieck erkannt) und baut je Eintrag in `route.ramps` einen Keil mit genau den Ecken der Sprungfläche (nur Optik, die Sprungfläche bleibt `ramp_kickers`). Das gilt für jede Strecke beim nächsten Schnellwechsel/ISO, ohne dass die Strecke neu gebaut werden muss. Die Bauwege setzen keine eigenen Rampenmodelle mehr; die Bauskripte der Baukasten-Strecken übernehmen vorhandene Rampen aus `route.json` 1:1 und erzeugen nur bei leerer Liste neue. `tools/rampen_alt_entfernen.py <ordner>` löscht die alten Rampen auch aus `level.bin` und `bauplan.json` (Sicherung `<ordner>/.vor_rampenobjekt/`), damit der Editor sie nicht mehr zeigt; angewendet auf alle eigenen Strecken außer Toxic, Rooftop, Delfino, Hyrule und Music Park (dort zeigt der Editor die alten Rampen noch, bis der Nutzer fertig ist; im Spiel sind sie schon weg).
- **Gesichert** (Test-BOOST, DK Mountain, nichts gespeichert): Keil sichtbar, alter ausgeblendet, Keil greifen + ziehen, Art wechseln (FF → Flieger), neue kleine Fliegerampe setzen, Rückgängig. **Offen:** Exporter-Teil, Spieltest, Höhe von „Hoch“ und „Flieger klein“ in Dolphin messen.

### 10.12 BOOST beenden und Neustart (2026-12-09)

Nutzerwunsch: Schließt man das BOOST-Fenster, ist BOOST ganz beendet.
- **BOOST.exe** (PyInstaller, eine Datei) enthält nur Python; Start, Fenster und Beenden kommen aus `boost/boost.py` auf der Platte – Änderungen brauchen keine neue EXE. Eine Ein-Datei-EXE läuft immer als zwei Prozesse (Entpacker + Python); „zwei BOOST.exe“ sind also ein BOOST.
- **Lebenszeichen** (`ui/i18n.js`): Jede BOOST-Seite meldet sich alle 15 s bei `/api/lebenszeichen`, das Hauptfenster (`/boost/ui/index.html`) mit `haupt=1`, Editoren mit `ungespeichert=1`, wenn sie ungespeicherte Änderungen haben (`window.BoostUngespeichert`, Strecken-Editor und Baukasten; eine Änderung wird nach höchstens 2 s gemeldet).
- **Hauptfenster schließen:** Seine Abmeldung startet 3 s Wartezeit (Neu laden meldet sich darin wieder), dann beendet sich BOOST – auch wenn noch Editor-Fenster offen sind. Läuft ein Auftrag (Bau, CPU-Testlauf …), läuft er zu Ende und BOOST endet danach. Test-Dolphin ist ein eigenes Programm und bleibt offen.
- **Nachfrage:** Das Hauptfenster fragt alle 3 s `/api/offen` (laufende Aufträge, Zahl ungespeicherter Editor-Fenster, Code-Stand) und lässt beim Schließen den Browser nachfragen, wenn etwas läuft oder ungespeichert ist.
- **Editoren ohne BOOST** zeigen nach zwei fehlgeschlagenen Lebenszeichen einen roten Hinweis „BOOST wurde beendet …“.
- **Ohne Hauptfenster** gilt das alte Verhalten: Keine Seite mehr offen und kein Auftrag → Ende nach 20 s (Seite ohne Abmeldung zählt nach 90 s als geschlossen).
- **Neustart bei belegtem Port 8766:** `_alten_abloesen()` fragt den laufenden Server (`/api/status`, `/api/offen`). Ist es ein BOOST mit älterem Code (oder zu alt für `/api/offen`) und ohne laufenden Auftrag, wird er über `/api/quit` beendet und der neue Start übernimmt den Port. Mit laufendem Auftrag bleibt er (Hinweisfenster), gleicher Code = nur ein weiteres Fenster.
- **Test-BOOST** (`--kein-fenster`): beendet sich nie selbst (meldet es nur), nimmt den Port aus der Umgebungsvariable `PORT` (Vorschau weicht auf 8800 aus); `ui/boostfs.js` lässt Dateizugriff auf 8766/8799/8800 zu.
- Geprüft im Test-BOOST 8800: Neu laden ≠ Schließen, Wegnavigieren = Schließen, ungespeicherte Editor-Änderung kommt im Hauptfenster an, Ablösen eines Servers mit älterem Code, Editor-Hinweis nach dem Ende. Nicht geprüft: Schließen mit laufendem Auftrag, der Nachfrage-Dialog selbst, die echte BOOST.exe.

- Nachtrag 09.12. (Nutzerentscheidung „Nachfragen beim Schließen“): Das Hauptfenster fragt auch dann vor dem Schließen, wenn noch ein Editor offen ist. Sonst würde BOOST enden und der Editor könnte nichts mehr laden oder speichern. `/api/offen` liefert dazu `editoren` (Seiten ohne `haupt=1`, gemerkt in `HAUPT_IDS`). Die Abfrage ist der allgemeine Browser-Dialog und kommt auch beim Neuladen des Hauptfensters. Ein Editor, der ohne Abmeldung verschwindet, zählt noch bis zu 90 s mit.

### 10.13 Ausschnitte: Teile der Karte herausschneiden (2026-12-09)
- Zweck: Durchfahrten durch Gebäude, Tore in Wände, ganze Gebäude entfernen (z. B. Delfino Plaza). Im Strecken-Editor unter **Flächen → Ausschnitte**.
- **Kasten** (Hauptform): klicken setzt ihn quer zur Fahrtrichtung, so breit wie die Fahrbahn + 8. Verschieben/Drehen mit den Pfeilen und dem Ring, Länge/Breite/Höhe an den weißen Griffen oder in den Feldern. **Umriss**: Punkte klicken, Höhe unten/oben in Riders-Einheiten, `Esc` fertig.
- Gespeichert in route.json `ausschnitte` (Kasten: `p` Bodenmitte in Level-Einheiten, `heading`, `laenge`/`breite`/`hoehe` in Riders-Einheiten; Umriss: `punkte`, `unten`, `oben` in Level-Einheiten; dazu `modus` schneiden|ganz, `wasser`, `auskleiden`, `boden`, `textur`). level.bin bleibt unverändert.
- **Schneiden** (Standard): Dreiecke werden exakt an den Kastenflächen geteilt, Texturkoordinaten und Farben werden mitgerechnet. **Nur ganze Teile**: nur Dreiecke, die ganz drin liegen, fallen weg. Optik und Kollision werden gemeinsam geschnitten, Wasser nur mit Haken. Bibliotheksmodelle werden nie geschnitten. Alte Rampenmodelle sind ausgenommen (fallen ohnehin weg).
- **Durchfahrt auskleiden** (nur Kasten): Seitenwände entlang der Fahrtrichtung (Wand-Kollision) + Decke, mit Haken auch Boden; vorn und hinten bleibt offen. Material `x_aus_<name>_<hash>`, Bild aus `textur` (Pfad unter strecken/), 20 Riders-Einheiten je Kachel. Bei `kollision_original` (Delfino usw.) liegt die Auskleidung in der Optik ohne Kollision und als Kopie in der Kollisionsebene (Material kol_boden).
- Eine Rechnung für alles: `tools/ausschnitt.py` (`anwenden`, `auskleidung`, `level_anwenden` für den Export, `vorschau` für den Editor). BOOST liefert die Vorschau über `POST /api/ausschnitt` {strecke, ausschnitte, scale}; der Editor klappt die entfernten Dreiecke zusammen und zeichnet Schnittstücke + Auskleidung als eigenes Netz. Ohne BOOST nur der rote Umriss.
- Prüfung: „Fahrbahn breiter als die Durchfahrt“ und „Decke niedriger als 12 über der Fahrbahn“ (Routenpunkte im Kasten). Knopf **Fahrbahn an Durchfahrt anpassen** setzt wl/wr der Punkte im Kasten passend.
- Anschluss im Exporter (09.12. eingebaut): `export_seaside.level_daten` wendet nach dem Entfernen der alten Rampen und vor den Rampenkeilen `ausschnitt.level_anwenden` an; `_rampen_bild` liefert für `x_aus_*` das Bild über `ausschnitt.textur_datei`. Ohne `ausschnitte` bleibt level_daten byte-gleich (geprüft an Windfall und DK Mountain).

### 10.14 Bibliotheksmodelle: Größe und Einbau (2026-12-09)
- Fehler: Eine Mario-Kart-Blume in Dino Dino kam rund 7-mal zu groß heraus. `RIDERS_PER_UNIT` kannte nur Sonic-Spiele, alle anderen bekamen 1/7. Jetzt `libUnit(spiel)`: Stammt das Modell aus demselben Spiel wie die Strecke (`route.quelle.spiel` bzw. `route.units`), ist `unit` = 1, weil die Karte dieselben Einheiten hat. Sonst gilt ein typischer Wert je Spiel aus den gebauten Strecken (mkdd 1/55, MKWii/MK8 1/62, MK7 1/6, Sunshine und Mods davon 1/18, TP 1/18, TWW 1/4, OoT 1/8, MM 1/7).
- Einbau ins Spiel: `streckenbau.add_editor_models(route)` (trocken geprüft, richtig an Ort und Größe, mit Textur). **Offen:** `build_mkdd.py`, `build_set2.py` und `build_set3.py` rufen ihn nicht auf, also kommen Bibliotheksmodelle auf den Nintendo-Strecken nicht ins Spiel. `build_mkdd.py` behält außerdem `models` und `ausschnitte` beim Neubau nicht (Zeile 928, anders als set2/set3).
- **Behoben (09.12. Nacht):** `build_mkdd.py`, `build_set2.py` und `build_set3.py` rufen nach dem Schreiben der `route.json` `streckenbau.add_editor_models(route)` auf (`streckenbau.DIR` = Streckenordner). Beim Neubacken bleiben `models`, `ausschnitte` und die Randpunkte `kl/kr/ol/or` erhalten, jetzt auch in `build_mkdd`. Trocken geprüft mit einer Kopie von Termina in `work/randtest/termina_models` (Blume aus `Course_Award` an Punkt 10): 17 Dreiecke, Flag 0 = Bodenkollision, Modelle, Ausschnitte und 6 Randpunkte erhalten. **Offen:** Spieltest. Flächen aus dem Editor (`add_flaechen`) rufen diese drei Bauwege weiterhin nicht auf.
- Vorschau im Modell-Browser: Die Bilder entstehen eins nach dem anderen und brauchen einige Sekunden; bis dahin sind die Kacheln dunkel.

### 10.15 Modell-Vorschau (09.12.)

Wunsch des Nutzers: zusätzlich eine Vorschau, nicht nur die Suchliste. Umgesetzt im Strecken-Editor:
- Großes, drehbares Vorschaubild (ziehen dreht, Mausrad zoomt, Doppelklick stellt zurück). Es steht unter der Suchliste in der Seitenleiste und rechts im Modell-Browser. Fährt man mit der Maus über einen Eintrag oder eine Kachel, erscheint das Modell sofort; verlässt man die Liste, kehrt die Vorschau zum gewählten Modell zurück.
- Unter dem Bild stehen Name, Spiel, Bereich und Dreiecke sowie die Größe in Riders-Einheiten (bbox × libUnit / Maßstab), so wie das Modell auf dieser Strecke gesetzt würde, und die mittlere Fahrbahnbreite zum Vergleich.
- Die Seitenliste hat jetzt Bildchen aus demselben dauerhaften Zwischenspeicher wie die Kacheln.
- Schnelleres Laden: Mehrere Bilder entstehen pro Bild-Takt (30 ms Zeitbudget), die nächsten Modelldateien werden parallel vorgeladen, und Texturen und Archive werden nur einmal geladen (Promise-Zwischenspeicher).
- Läuft BOOST nicht, steht dort „BOOST läuft nicht“ statt dunkler Kacheln.
- Code: modelPicture(M, size, yaw, pitch, zoom) zeichnet Kacheln und Vorschau; pvShow / pvInit / pvInfo.
- Mit der Maus im Test-BOOST geprüft (MKDD-Pokal, TP-Modell).

### 10.16 KI-Linie aus der echten Fahrbahn (2026-12-10)

Anlass: Bei Dino Dino fuhren die CPUs in der Kehre an Punkt 128 und bei den Punkten 13–15 gegen Zäune. Die KI-Linie 0xDC war bisher eine Kopie der Kurslinie 0xD2, mit der Halbbreite `max(wl, wr)` auf beiden Seiten. Freie oder gelöschte Randpunkte und die Wände gingen nicht ein, deshalb zielten die CPUs auf Fläche hinter dem Zaun.

**Gesichert:**
- Die Originalstrecken haben eine eigene KI-Linie 0xDC mit anderen Punkten, anderer Länge und mehr Zweigen als 0xD2. Halbbreiten in 0xDC (Stufen 1–16): meist 15, oft 10, höchstens 40; in 0xD2 meist 15 oder 30. Getrennte Linien sind also das normale Format.
- `export_seaside.build_ai_line` (Endstand Regel 3): Je Kurspunkt nimmt sie die fertigen Wandkanten links und rechts aus `build_collision` (nach `_edge_widths`, `_free_edges` und `_unfold`, also mit Breite, Bodenkante und `kl/kr/ol/or`). Eine Seite zählt nur, wenn innerhalb von Kursbreite + 5 eine echte Wand steht (Strahltest gegen die Wanddreiecke). Dann wird der KI-Punkt nur so weit verschoben und schmaler gemacht, dass zur Wand `AI_MARGIN` = 5 bleibt, mindestens `AI_MIN` = 4. Sonst bleiben Punkt und Breite wie in der Kurslinie.
- Drei Varianten im CPU-Test verglichen (10.12.): (1) Mitte der Fahrbahn, höchstens 30 breit: Dino und DK deutlich besser, aber Mushroom Gorge und City in the Sky kamen nicht mehr ins Ziel. (2) So wenig wie nötig, auch an offenen Bodenkanten: Mushroom Gorge wieder im Ziel, City in the Sky nicht. (3) Nur an echten Wänden: Dino fehlerfrei bis auf 2 Abstürze, Mushroom Gorge gut. City Escape, Mushroom Bridge und City in the Sky liefen mit jeder Variante schlechter als mit der alten Linie, deshalb standen sie in `KI_LINIE_ALT` (Kurslinie als KI-Linie wie bisher). Seit 11.12. nur noch Mushroom Bridge und City in the Sky; City Escape läuft nach der Linienkorrektur mit Regel 3 besser (10.17).
- Ein Punkt bleibt auf der Kurslinie, wenn die Mitte zweifelhaft ist: Kanten verkehrt (gefaltet), schmaler als 8, weiter weg als die Kursbreite, oder eine Wand steht zwischen Kurspunkt und Mitte. Ein KI-Stück, das durch eine Wand schneidet, die das Kursstück nicht hat, setzt beide Enden zurück.
- Die Kurslinie 0xD2 (Start, Rundenzählung) bleibt unverändert. Bei Rundenstrecken gilt dieselbe Punktzahl samt dem Weglassen am Rundenende, bei Punkt-zu-Punkt-Strecken derselbe Rücklauf unter dem Level. `KI_LINIE_AUS=1` als Umgebungsvariable schreibt wie früher die Kurslinie auch nach 0xDC.
- Offline an Dino geprüft (`work/fe_test/ki_dino_kehre.png`, `ki_dino_p14.png`): Die alte KI-Fläche ragte in der Kehre und bei Punkt 14 über die innere Wand, die neue bleibt mindestens 5 innerhalb. 118 von 145 Punkten wurden verschoben, 21 blieben auf der Kurslinie.

**Vermutet / offen:** Warum die drei Ausnahmestrecken mit der alten Linie besser laufen, ist nicht geklärt. Vermutung: Bei ihnen stehen Wände dicht an Abhängen oder Sprüngen, und eine schmalere Linie lässt die CPUs dort zu stark lenken. Abzweige (mehrere Linien wie in den Originalen) baut BOOST noch nicht.

### 10.17 City Escape: Linie nachgemessen und korrigiert (2026-12-10)

**Gesichert:**
- Messung je Punkt (`work/cityescape/messen.py`, Ergebnis `messung_vorher.json` / `messung_nachher.json`): Höhe der Linie über der Straße und seitlicher Abstand zur Straßenmitte. Straße = Materialien `scity256_5`, `scity128_1`, `miu64_ce001`.
- Vorher schwebte der Start 50–70 Einheiten über der Straße. Ursache: Die flache Startplattform war 110 Einheiten lang und danach waren höchstens 0,8 Gefälle erlaubt, die Straße fällt aber mit 0,68 ab. Seitlich lag die Linie bei den Punkten 52–72, 87, 120, 142–180 und 276–340 auf Dächern oder dem Gehweg neben der Straße.
- Korrektur (`work/cityescape/korrigieren2.py`): Je Punkt wird die höchste Straßenebene bis 80 unter der Linie gesucht und der Punkt auf deren Mitte geschoben. Lücken bis 4 Punkte werden interpoliert, danach Median 5 und Gauß σ 2,5. Am Start kamen 8 Punkte auf der flachen SA2-Startfläche dazu (jetzt 369 Punkte). `build_set3`: neuer Schlüssel `start_flach` (Standard 110, City Escape 40).
- Ergebnis: Punkte mehr als 3 über dem Boden 99 → 36, mehr als 10 über dem Boden 72 → 20. Der Start liegt auf der Straße. Bild: `work/cityescape/start_laengsschnitt.png`.
- Fehler und Lehre: Die Glättung hat zwei gewollte Abstürze verwischt. Beim Schlussstück (Punkte 346–352) schob sie die Kurve nach dem Absturz seitlich über die Leere, und die Höhe wurde zu einer schrägen Rampe. Im CPU-Test entstand eine Absturzschleife (80-mal, alle Fahrer), keiner kam ins Ziel. Lösung (`work/cityescape/spruenge_zurueck.py`): An den Sprungstellen werden Lage und Höhe der alten Linie übernommen, mit Übergang über 340–342. **Regel: Bei Linienkorrekturen nie über Punkte ohne Boden glätten. Sprungstellen (Höhenschritt größer als 60) bleiben, wie sie sind.**
- `fahrprofil` überbrückt einen Absturz von mehr als 60 Einheiten bewusst linear (Punkte 242–245). Das war auch vor der Korrektur so.
- Sicherungen: `work/umbenennung_sicherung/sa2_city_escape_vor_linienkorrektur/` und `..._nach_linienkorrektur_v1/`.

- CPU-Tests nur 1-5 (3 Runden, 8 Fahrer): vor der Korrektur 300 s und 18 Abstürze (Gesamtlauf 7). Mit verwischtem Schlussabsturz nicht im Ziel (A alte KI-Linie, B Regel 3). Nach der Reparatur C mit Regel 3: 259 s, 18 Abstürze (`2026-12-11_00-08-57.json`); D mit alter KI-Linie: 268 s, 23 Abstürze (`2026-12-11_00-50-27.json`). Deshalb steht City Escape nicht mehr auf `KI_LINIE_ALT`.

**Vermutet / offen:** Die Linie schneidet bei 244–256 eine S-Kurve über die Leere (Lückenband) und bei 94–104 eine Ecke. Ob dort die Straße gemeint ist, entscheidet der Nutzer.

### 10.18 Favoriten und Spitznamen für Bibliotheksmodelle (11.12.)

Wunsch des Nutzers: Modelle als Favorit markieren und ihnen einen Spitznamen geben, ohne Dateien umzubenennen, weil die Bauanleitungen sonst nicht mehr passen.
- Eigene Datei `strecken/modell_namen.json`: `{"<Archivpfad>|<Original-Modellname>": {"fav": true, "name": "…"}}`. Leere Einträge verschwinden. Bibliothek, `bibliothek_viewer.json`, Bauanleitungen und `route.models` bleiben unverändert; der Editor speichert weiter nur die echte Kennung.
- Geschrieben wird nur über BOOST: `POST /api/modellnamen {key, fav?, name?}`. Der Server führt die Änderung unter einer Sperre in die Datei ein, legt die alte Fassung in `strecken/.versionen` ab und gibt alle Namen zurück. Viewer und Editor können also gleichzeitig offen sein.
- Gemeinsamer Baustein: `boost/ui/modellnamen.js` (`window.ModellNamen`). Er lädt neu, wenn ein Fenster wieder sichtbar wird.
- Bibliothek-Viewer: Stern je Zeile und für das gewählte Modell, Feld „Spitzname …“ (Enter speichert), Schalter „nur Favoriten“. Die Suche findet auch Spitznamen. Angezeigt wird der Spitzname groß und das Original klein darunter.
- Strecken-Editor: Die Suche findet Spitznamen, es gibt „nur Favoriten“ unter der Suche und im Modell-Browser den Ordner „★ Favoriten“ (über alle Spiele). Den Stern kann man auch in der Vorschau setzen.
- Der Baukasten zeigt keine Bibliotheksmodelle (er schneidet Teile aus Levels und baut Grundformen), daher gibt es dort nichts zu ändern.
- `library_index.py` kennt die Datei nicht und schreibt sie nie.
- Mit der Maus im Test-BOOST geprüft. Der Testeintrag ist wieder gelöscht, die Datei des Nutzers existierte vorher nicht.

- Nachtrag 11.12.: Der Bibliothek-Viewer hängt jetzt am BOOST-Sprachschalter (lädt `boost/ui/i18n.js`). Feste Texte stehen als Einträge in i18n.js. Im Viewer selbst erzeugte Texte (Angaben über dem Bild, Listenhinweise, Spieleliste, Fehlermeldungen) laufen über `TX(de, en)`; der Name `T` ist im Viewer schon vergeben. Zahlen werden je nach Sprache formatiert (58.097 bzw. 58,097). Im Test-BOOST auf Deutsch und Englisch geprüft.


### 10.19 Testen bei Originalstrecken (12.12.)
„▶ Testen …“ und „Speichern & neu bauen“ meldeten bei Originalstrecken „Für diese Strecke gibt es kein Bauskript.“: Der Auftrag `rebuild` sucht über `track_script()` ein Bauskript, und für `original_NN_*` gibt es keins. Originale brauchen auch keinen Neubau, denn `build_overclocked.edited_originals()` schreibt bearbeitete Objekte und Schienen beim Schnellwechsel bzw. ISO-Bau selbst zurück. Der Strecken-Editor (`isOriginalTrack`) überspringt darum bei `original_\d\d_*` den Neubau: Testen geht direkt zu Schnellwechsel oder ISO-Bau („1/1“), mit dem Hinweis „Originalstrecke: kein Neubau nötig …“ im Protokoll (DE/EN). „Speichern & neu bauen“ speichert nur und zeigt denselben Hinweis. Der Server ist unverändert. Im Test-BOOST bis vor den Schnellwechsel geprüft (Aufträge im Fenster abgefangen): Metal City 1-1 → nur `schnell_us`, ISO/Future → nur `build_future`, kein `rebuild`.
### 10.20 Originalstrecke als eigene Strecke kopieren („Weg 2“, ab 12.12.)

Nutzerentscheidung 12.12.: Originale sollen sich wie eigene Strecken frei ändern lassen. `export_original` übernimmt nur Objekte und Schienen. Gewählt ist Modus B „Original als Basis“: Die Original-Archive bleiben byte-gleich, neu gebaut oder angehängt wird nur, was sich geändert hat. Plan in Schritten 0–7 (Notizordner der Sitzungen, `plan_original_als_eigene_strecke.md`): 0 Probe, 1 Kopierfunktion, 2 Kollision ins Editorformat, 3 Flächen/Modelle, 4 Begrenzung und Rampen, 5 Ausschnitte, 6 Kurslinie, 7 andere Plätze. Vorerst ersetzt eine Kopie nur ihr eigenes Original auf dessen Stammplatz.

**Gesichert:**
- `tools/build_original_kopie.py`: `anlegen <stufe> [--frisch] [--ordner]` legt `kopie_<nn>_<name>` an. Darin liegen Aussehen und Route aus `original_<nn>_*` (`--frisch`: Route aus dem Spiel), `route.json` mit `basis_original` statt `original`, und `basis.json` (Spiel-ID GXEE8P, Stufe, Größe und SHA-1 von n/nM/nV). `<ordner> [<archiv>]` baut. `pruefen` vergleicht Datei und Inhalt je Gruppe mit dem Original.
- Rundlauf: Entpackt sind alle geprüften Stufenarchive (1, 1M, 1V, 4, 8, 12) nach `riders.read_archive`/`write_archive` byte-gleich. Gepackt sind sie es nicht, weil unser Packer anders packt als das Original (Metal City 2.597.560 → 2.601.949 Byte). Deshalb kopiert `bauen` bei einer unveränderten Kopie die Original-Dateien unverändert.
- Probe 12.12. (`work/kopie_probe`): Die unveränderte Kopie von Metal City ist bei 1/1M/1V byte-gleich mit dem Original. Die Kopie vom Ordner des Nutzers (geänderte Schiene) ist byte-gleich mit dessen gebautem Original `work/us/stages/1` (Unterschiede zum Spiel nur 0xA6/0xA7/0xCA).

**Vermutet / offen:** Einen CPU-Test der unveränderten Kopie braucht es nicht, sie ist byte-gleich. Er ergibt erst nach der ersten Landschaftsänderung Sinn (Schritt 3).

### 10.21 KI-Linie nach Originalvorbild, zuschaltbar (12.12.)

Gesichert: Die Umgebungsvariable `KI_LINIE_NEU="breite=..,innen=.."` schaltet beim Bau einen Zusatzschritt in `build_ai_line` (`tools/export_seaside.py`, `_ki_ideallinie`) ein. Ohne die Variable bleibt alles wie in 10.16. Ablauf: Die Halbbreite wird auf `breite` begrenzt. In Kurven (ab 3°, Richtung aus ±2 Punkten) wird die Linie um `innen` × freier Platz × min(1, Winkel/30°) zur Innenseite verschoben. Geglättet wird mit [1,2,3,2,1], aber nur über Punkte mit messbarer Wandmitte, nie über Lücken oder Abstürze. Über eine Wand hinweg wird nicht verschoben.

CPU-Test (je ein Lauf, `cpu_testlauf.py --plaetze 1-5,6-4,7-4`, Logs in `work/ki_neu/`):

| Strecke | Regel | Rennzeit | abseits | Absturz | unter Boden | hängt | im Ziel |
|---|---|---|---|---|---|---|---|
| City Escape (1-5) | vorher (10.16) | 263 s | 21 | 19 | 16 | 0 | ja |
| | breite 20, innen 0,5 | 271 s | 18 | 20 | 15 | 1 | ja |
| | breite 15, innen 0,7 | **206 s** | **13** | **13** | **11** | 1 | ja |
| Bianco (6-4) | vorher | 298 s | 6 | 9 | 7 | 2 | ja |
| | 20 / 0,5 | 279 s | 2 | 5 | 5 | 2 | ja |
| | 15 / 0,7 | **273 s** | 3 | 5 | 4 | 2 | ja |
| Regenbogen (7-4) | vorher | 276 s | 2 | 3 | 4 | 2 | ja |
| | 20 / 0,5 | 279 s | 5 | 6 | 6 | 2 | ja |
| | 15 / 0,7 | 279 s | 3 | 4 | 3 | 2 | ja |

Vermutet: Die Einstellung 15 / 0,7 hilft bei kurvigen Strecken mit viel Breite (City Escape −57 s, Bianco −25 s). Auf dem Regenbogen wurden nur 1–2 Punkte verschoben, die Unterschiede dort sind Zufall. Jede Zahl stammt aus einem einzigen Lauf, deshalb vor einer allgemeinen Einführung wiederholen. Endstand des Baus: Regel aus (Normalbau 14:45).

### 10.22 Kopie einer Originalstrecke im Bau (Weg 2, Schritt 1, 12.12.)

Gesichert (Test mit umgeleiteten Plätzen, `work/kopie_probe/schritt1_test.py`): `build_overclocked` erkennt Ordner `strecken/kopie_*` mit `basis_original` in der route.json. `built_slots` lässt eine Kopie bisher nur auf ihren Stammplatz (Region-1 oder Region-2 ihrer Stufe). Steht sie auf einem anderen Platz, wird sie mit einem Hinweis übersprungen (Plan Schritt 7). `build_rides` baut sie mit `build_original_kopie.bauen` ins Archiv des Platzes. Eintrag in zielplaetze.json wie bei jeder Strecke: `"1-1": {"strecke": "kopie_01_metal_city"}`. Ergebnis: Die Kopie mit dem Nutzerstand auf 1-1 ergibt 1/1M/1V byte-gleich mit dem Nutzerbau.

Rezept ohne Spieldaten: nur route.json + basis.json. Beim Empfänger prüft `python tools/build_original_kopie.py aussehen <ordner>` die Disc (Größe + SHA-1) und holt level.bin, level.json, Bilder und tex/ aus seinem eigenen Original-Ordner. Probe: Der Ordner ist danach gleich dem angelegten.

Vorsicht bei Tests mit erfundener Platzliste: Fehlt Platz 1-3, schreibt der alte Metal-City-Fahrten-Test (`RIDES`) nach 1X. Im Test deshalb `RIDES = {}` setzen. (Ist am 12.12. einmal passiert, 1X wurde neu gebaut und ist byte-gleich mit dem Schnellordner.)

### 10.23 Kollision einer Kopie: anzeigen und ändern (Weg 2, Schritt 2, 12.12.)

Gesichert (offline, `tools/kollision_kopie.py`):
- **Anzeigen:** `anlegen` und `aussehen` schreiben die Original-Kollision zusätzlich als Ebene im Editorformat nach `<kopie>/kollision/` (level.bin + level.json wie eine Karte). Je Oberflächentyp gibt es eine Ebene und ein Material mit fester Farbe (Fahrbahn grau, Wand rot, Todesebene schwarz, Offroad braun, Boost hellblau, Rampe FF gelb, Rampe BF orange, Halfpipe lila, Fliegerampe grün, Eis weißblau, Kamera blau). `kollision/index.json` nennt je Dreieck in level.bin-Reihenfolge die Herkunft [Datei, Mesh, Dreieck], dazu attr, kind und Untertyp. Dateien: „71/0“ Strecke, „71/1..“ Gimmicks, „72/0“ Kamera. Metal City: 3734 Dreiecke, alle Indizes geprüft. Die Anzeige im Strecken-Editor fehlt noch (BOOST-Karte).
- **Ändern:** route.json der Kopie, Feld `"kollision_weg": [["71/0", mesh, dreieck], …]` (IDs aus index.json) und Feld `"kollision_neu": [{"typ", "untertyp", "kind", "datei", "tris": [[[x,y,z]×3], …]}]`. Neue Dreiecke werden als eigene kleine Meshes angehängt (Raster 120 Einheiten, höchstens 240 Dreiecke). `bauen` wendet beides auf n/nM/nV an. Kollisionsdateien ohne Änderung behalten ihre Original-Bytes.
- **Probe:** 5 Fahrbahn-Dreiecke entfernt, eine Wand (2 Dreiecke, Typ 1) angehängt. Ergebnis 3268 → 3265 Dreiecke. Der Inhalt ist gleich dem Soll (alle übrigen Dreiecke mit attr/kind erhalten), 71/1, 72/0 und alle anderen Gruppen sind unverändert.

**Spieltest (12.12., `work/kopie_probe/spieltest/lauf.py`):** Platz 1-1 nur im Schnellordner kurz mit Testarchiven belegt, je 1 CPU-Runde mit 8 Fahrern, danach Nutzerdateien zurück und alle Archive byte-gleich geprüft. Unveränderte Kopie: im Ziel nach 57 s. Kopie mit 94 entfernten Fahrbahn-Dreiecken bei Punkt 12: nicht im Ziel, 813 Abstürze aller Fahrer genau am Loch. Die geänderte Kollision wirkt also im Spiel. Typen 0x11, 0x14, 0x16, 0x1F in Metal City sind unbenannt (eigene Ebene „typ_xx“).

### 10.24 BOOST: Original als eigene Strecke kopieren (Weg 2, Oberfläche, 12.12.)

- **Streckenliste:** An jeder Originalkarte gibt es den Knopf „Als eigene Strecke kopieren …“. Er klappt die Auswahl auf: „mit meinen Änderungen“ (Route aus `original_*`) oder „frisch aus dem Spiel“ (`--frisch`), dazu der Hinweis auf den Stammplatz. Danach steht „Kopie anlegen“. Der Auftrag `original_kopie` {track, name, frisch} startet `tools/build_original_kopie.py anlegen <stufe> --ordner kopie_<nn>_<name>`. Gibt es den Ordner schon, wird `_2`, `_3` … angehängt. Die Originalkarte zeigt vorhandene Kopien (`originals()` → `kopien`).
- **Kopien in der Liste:** `kopie_*`-Ordner sind normale Einträge der Sammlung mit `kopie: {stufe, stammplatz}`. Region = die des Originals. Kein „Neu bauen“ (`track_script` → None, `build_overclocked` baut sie). Die Warnung „> 520 Objekte“ entfällt, weil die Kopie die Objektliste des Spiels behält. Im Platz-Menü steht nur der Stammplatz.
- **Stammplatz:** Stufe 1–8 → `<stufe>-1`, Stufe 9–16 → `<stufe−8>-2`. `set_slot` lehnt andere Plätze mit einer klaren Meldung ab. Die Oberfläche prüft das schon vorher (`kopieFalsch`, auch beim Ziehen und Tauschen). Im Strecken-Editor bietet „Strecke zuweisen“ eine Kopie nur auf ihrem Stammplatz an.
- **Strecken-Editor:** `origSt()` = `route.original || route.basis_original`. Eine Kopie verhält sich darum wie ein Original: Modelle der Stufe, keine Bibliotheksmodelle, keine Ausschnitte, Missionsobjekte ausblendbar. Das bleibt so, bis spätere Schritte von Weg 2 mehr bauen. Bei „Testen“ und „Speichern & neu bauen“ gibt es keinen Neubau, sondern den Hinweis „Kopie einer Originalstrecke: … nur, solange sie auf Platz r-v liegt“ (DE/EN). Liegt sie auf keinem Platz, nennt die Meldung den Stammplatz.
- **Geprüft im Test-BOOST** (12.12.): Metal City kopiert mit Klick und Änderungen, Ordner und Liste richtig, nur 1-1 wählbar. Bei 2-1 meldet die Oberfläche die Sperre und schickt nichts. `set_slot` lehnt 1-3 und 2-1 ab und nimmt 1-1 an (geprüft gegen eine Kopie der zielplaetze.json). Im Editor kein Auftrag, Hinweise richtig. Die Testkopie ist wieder gelöscht. Ungeprüft: Kopie wirklich auf 1-1 legen und Schnellwechsel (zielplaetze.json des Nutzers, Bau).

### 10.26 Flächen und Bibliotheksmodelle in einer Kopie (Weg 2, Schritt 3, 12.12.)

Gesichert (`tools/flaechen_kopie.py`, angeschlossen in `build_original_kopie.bauen`): Eine Kopie nutzt dieselben route-Felder wie eigene Strecken, `models` (Bibliotheksmodelle) und `flaechen` (platte / weg / wand). Die Einheiten sind Riders, scale 1.
- **Optik:** Die Dreiecke werden mit gno_append an die Original-Kartenmodelle angehängt (Originaldaten bleiben byte-gleich), jeweils an das Kartenstück mit der meisten Geometrie im 40er-Raster ringsum, wie bei den Schienen. Texturen: PNG → CMPR mit Mipmaps, hinten ans Texturarchiv der Stufe angehängt. Name „k_<name>“; ab 31 Zeichen gekürzt plus 8 Zeichen SHA-1, damit Namen eindeutig bleiben. Material: der Schienenblock aus Metal City (deckend, 0x101), bei durchsichtigen Pixeln ein Alpha-Test-Block (0x104) aus Metal City. Archive ohne eigene Karte (Metal City 1M/1V) bekommen nur die Kollision.
- **Kollision:** als neue Meshes über kollision_kopie (boden → Typ 0, hindernis → 1, toedlich → 2, wasser → 0, ohne → keine).
- **Offline-Probe:** 1 Modell (152 Dreiecke, hindernis) + Platte + Wand bei Punkt 20 ergeben 166 Dreiecke in 5 Kartenstücken. Die alten Meshes jedes Stücks bleiben unverändert, es gibt 2 neue Texturen (70 → 72). Kollision neu: 156 × Typ 1, 10 × Typ 0. 1M/1V: nur 0x71 anders.
- **Spieltest (CPU, 1 Runde, 8 Fahrer):** Die Karte lädt und läuft, Ergebnis im Ziel nach 59 s (Original 57 s). Ein Hänger beim Start, weit weg von den neuen Teilen. Alle Archive danach byte-gleich.

Offen: Wie die neuen Teile im Spiel aussehen (Textur, Sichtbarkeit je Kartenstück), habe ich nicht mit eigenen Augen geprüft. Ebenso offen: die Grenze der Texturzahl je Stufe. `kollision_neu` ist nur für unsichtbare Kollision gedacht. Sichtbare Flächen gehören in `flaechen`.

### 10.25 Strecken-Editor: Kollision einer Kopie (Weg 2, Schritt 2, Editor-Teil, 12.12.)

Nur bei Kopien (`route.basis_original`) gibt es das Werkzeug „⛶ Kollision“. Es lädt `kollision/level.json`, `level.bin` und `index.json` als zweite, halbdurchsichtige Karte. Farben wie in `kollision_kopie.py`, ohne Nebel. Beim Original und bei eigenen Strecken ist der Knopf verborgen.
- **Ebenen:** Je `kol_<typ>` ein Häkchen mit Farbe, Name und Zahl, dazu „alle“ und „keine“. Die Wahl liegt in localStorage `boost-kol-aus`. „Strecke ausblenden“ zeigt nur die Kollision.
- **Wählen:** Ein Klick wählt ein Dreieck, ein Doppelklick die ganze zusammenhängende Fläche (gleiche Datei + Mesh, gemeinsame Ecken), Umschalt fügt hinzu. Strahltest über ein eigenes Raster (`raycast(…, {L})`). Gewählt werden kann nur auf sichtbaren Ebenen. Die Anzeige nennt Typ, Untertyp, Art, Datei/Mesh/Dreieck.
- **Entfernen:** Mit dem Knopf oder Entf kommen die IDs `[datei, mesh, dreieck]` nach `route.kollision_weg`. „Entfernte zeigen“ zeigt sie rot; sind nur entfernte gewählt, wird der Knopf zu „Wiederherstellen“. Dazu gibt es „Alle wiederherstellen“. Kamera (72/*) lässt sich nur ansehen.
- **Neue Flächen:**
  - „+ Fläche“: Punkte klicken, Esc beendet. Das Vieleck wird in x/z in Dreiecke zerlegt (Ohrenschnitt), die Normale zeigt nach oben.
  - „+ Wand“: Linie aus Punkten plus Höhe (Riders-Einheiten, Standard 30). Wände sind beidseitig (`KOL_ZWEISEITIG`).
  - Punkte landen auf der Kollision unter der Maus, sonst auf der Karte.
  - Eintrag in `route.kollision_neu`: `{typ, untertyp, kind, datei: "71/0", tris}` und dazu die Editor-Felder `form`, `punkte`, `hoehe`, die der Bau nicht beachtet.
  - Untertyp und Art = der häufigste Wert dieses Typs in der Original-Kollision der Stufe, sonst 0.
  - Typen zum Zeichnen: Fahrbahn, Wand, Todesebene, Offroad, Boost, Eis. Rampen mit Richtung kommen später.
  - Punkte lassen sich ziehen, +/− ändert die Höhe, Entf löscht einen Punkt.
- **Rückgängig** wie überall. Texte DE/EN, Hinweiszeile `HINTS.kol`.
- **Geprüft im Test-BOOST** (12.12., Testkopie Metal City, danach gelöscht):
  - 14 Ebenen mit den Zahlen aus index.json; Doppelklick wählt 12 Wand-Dreiecke, Entfernen und Rückgängig gehen.
  - Fläche (4 Punkte → 2 Dreiecke, Normale oben) und Wand (2 Punkte → 4 Dreiecke) gezeichnet und gespeichert.
  - `kollision_kopie.anwenden` hat die gespeicherte route.json im Speicher angenommen: 71/0 −12 / +6.
  - Englisch geprüft; beim Original ist der Knopf verborgen.
  - Bilder: `work/berichte/kollision_kopie_*.jpg`.
- **Nachtrag (Antwort der Strecken-Karte, 12.12.):**
  - Rampen (Typ 5, 6, 9) bekommen fest Art 2 / Untertyp 0 (`kolStd`). Böden mit Normale +y und beidseitige Wände bestätigt.
  - Sichtbare Platten, Wege und Wände gehören in „▱ Flächen“ (`route.flaechen`), Modelle in `route.models`: `build_original_kopie` baut daraus Optik und Kollision (Schritt 3, `flaechen_kopie.py`). Darum sind Bibliotheksmodelle in Kopien jetzt erlaubt (gesperrt nur bei `route.original`).
  - `kollision_neu` ist nur für unsichtbare Kollision da; der Kasten sagt das.
  - Ausschnitte bleiben bei Kopien gesperrt. Einheiten der Kopie: Riders, Maßstab 1.
- **Offen:** Spieltest.

### 10.27 Begrenzung und Rampen in einer Kopie, Sichtprüfung (Weg 2, Schritt 4, 12.12.)

Gesichert:
- **Begrenzung** (`tools/rand_kopie.py`): dieselben Punktfelder wie bei eigenen Strecken, `kl`/`kr` = [dx, dz] (freier Randpunkt) und `ol`/`or` (Randpunkt gelöscht). Eine Kopie behält ihre Original-Wände und bekommt nur an Stücken neben bearbeiteten Punkten NEUE unsichtbare Wände: Typ 1, beidseitig, 15 unter bis 40 über den Punkten, vom vorigen bis zum nächsten verbliebenen Randpunkt (über das Rundenende hinweg). Normaler Randpunkt = Punkt ± wl/wr quer zur Fahrtrichtung (links = (−tz, 0, tx) wie export_seaside). Alte Wände, die im Weg stehen, entfernt man mit `kollision_weg`. Probe: kl an 3 Punkten + or an 1 Punkt → 5 Wandstücke (20 Dreiecke).
- **Rampen:** `route.ramps` wie bei eigenen Strecken. Sichtbarer Keil aus `export_seaside.rampen_keile` (Texturen x_rampe_*), Kollision aus `ramp_kickers` (FF → Typ 5, BF → 6, FLY → 9, immer kind 2). Probe: FF + BF → je 2 Dreiecke Typ 5/6 mit kind 2.
- **Spieltests:** Randwände: Ein 600 Einheiten großes Testmodell (falsche Einheit) hat Sonic bei Punkt 8 blockiert. Die Kollision wirkt also, der Fehler lag im Testaufbau. **Sichtprüfung:** Testteile vor die Startlinie gelegt (`work/kopie_probe/kopie_01_sicht`), Schnellstart 1-1, Fahrer 1 steht, Bildschirmfotos per F9 (`work/kopie_probe/spieltest/sicht.py`, Bilder in `…/sicht/`). Rampe, Platte, Wand und Modell sind im Spiel sichtbar und liegen an ihrer Stelle.
- **Bildschirmfoto aus einem Skript:** F9 per `keybd_event` braucht den Scancode (0x43), ohne Scancode kommt bei Dolphin nichts an. Das Dolphin-Fenster muss vorne sein. Die Bilder landen in `work/dolphin_test/ScreenShots/SRXE8P/`. Der CPU-Testlauf in normalem Tempo hakt unzuverlässig ein (2 von 3 Läufen „not hooked“/Lesefehler beim Laden). Für Sichtprüfungen ist deshalb der Schnellstart mit Teilen vor dem Start besser.

Offen: Die Texturen der neuen Teile wirken aus der Entfernung körnig. Ob das am Bild selbst oder an den Mipmaps (CMPR) liegt, ist ungeklärt.

### 10.28 Rundenwechsel für eigene Strecken (Mementos, Platz 7-5, 12.12.)

Gesichert (US-REL gelesen und in Dolphin geprüft):
- **Kartenfelder:** DrawMap07_15 (US 0x8090D1FC, Region 7) liest je Kartenindex i aus gsStObj (statisch 0x80A7D3E8, zur Laufzeit 0x8060C4A8) folgende Felder:
  - +0x4C+4i Modell
  - +0x58+4i Knotenbewegung (NGMO)
  - +0x64+4i Modellkopie
  - +0x70+4i Materialbewegung (NGMA)
  - +0x7C+4i Texturliste
- **Herkunft:** GetSet_Map füllt i = 0 aus Gruppe 0x67 und i = 1/2 aus den beiden 0x6C-Gruppen (Lesetest Digital Dimension, `work/mementos_strecke/lesetest.json`). Jede dieser Gruppen hat 4 Dateien: Modell, Texturarchiv, NGMO, NGMA.
- **Eine Karte je Kamera:** Gezeichnet wird je Kamera **nur eine** Karte, nämlich die mit dem Index im Byte gsStObj+0x88+k.
  - Beim Start ist es 0. In Digital Dimension setzt eine Gimmick-Aufgabe es um (US 0x8090E68C/0x8090E8A4).
  - Der Spurwechsel verändert die Knoten 3/4/5 von **Karte 1** (Modell +0x50, Knoten ab Modell+0x30 im Abstand 0x80; Bit 0x10 = verborgen, +0x70 |= 0x80000000).
  - Er schreibt außerdem zwei Floats in die Knoten 1/2 (+0x94/+0x114).
  - Beim Rennstart ist Spur 1 sichtbar, die anderen sind verborgen.
- **Modellformat dieser Karten:**
  - NGIF mit 2 Datenblöcken: NGTL (Texturnamen „name.gvr“, Eintrag 0x14) vor NGOB, NGIF+0x1C = 1. Ohne NGTL lädt das Rennen nicht: Das Spiel hängt nach dem Laden und liest ungültige Zeiger.
  - Das Texturarchiv hat Byte 3 = 0 und keine Flag-Bytes (unsere Stückkarten 0xA7 haben 1 + Flag-Bytes).
  - Knoten wie Digital Dimension: Wurzel 0x1C6, Teile 0xA001C6 mit **Portalbuchstaben**. Mit Buchstabe 0 wird nichts gezeichnet, unsere Teile tragen ‚B‘ wie der eine Portalkasten (`portal_all`).
- **Umsetzung:**
  - `tools/rundenwechsel.py` (Haken in `export_seaside.export`, nur mit `route.rundenwechsel` und Basis Digital Dimension): 0x67 bekommt ein Mini-Modell (`hauptkarte_ohne`).
  - Die erste 0x6C bekommt ein Modell aus den drei Hüllen `spuren/<thema>` als Knoten 3/4/5 (Spur 1/2/3), dazu unsichtbare Knoten 1/2. Die zweite 0x6C bekommt ein Mini-Modell.
  - NGMO wird aus Digital Dimension kopiert („pulsewave“: Knoten 0 um je 180° um x, y und z = keine Änderung). NGMA ist eine Nullbewegung.
  - 0x71 Datei 1 bekommt die Tore Typ 12 Sub 0/Sub 1 (beidseitig, 20 unter bis 60 über dem Punkt, Breite wl/wr + 20) an den Punkten `zone.sub0`/`zone.sub1`.
- **Code** (`patches_us`):
  - Der Kartentausch je Platz ist abschaltbar (`_mapfix_code(keep)`, `build_overclocked.map_keep()` = Variantenplätze in `MAP_REGION_SWAP`, deren Strecke `rundenwechsel` hat). Sie behalten DrawMap07.
  - `MAPIDX`: Die Initialisierung `stw r0,0x88(r5)` (REL 0x8090D700) ruft eine Höhle auf, die bei geladener Variante 0x01010101 schreibt. Alle Kameras zeichnen damit Karte 1. Der Code ist nur aktiv, wenn `map_keep` nicht leer ist.
  - Schalter `build_overclocked.RUNDENWECHSEL_BEREIT`.
- **Spieltest 7-5** (CPU, Testkopien im Schnellordner, danach byte-gleich zurück):
  - Die Strecke lädt, beim Countdown ist die lila Hülle zu sehen.
  - Nachdem der Führende das Tor verlassen hat, springt die Spur 1 → 2, und die rote Hülle erscheint.
  - Bilder: `work/mementos_strecke/bilder_lauf3/`.
- **Eingrenzung**, falls wieder etwas nicht lädt: Testarchive, in denen nur eine Gruppe ausgetauscht ist (`work/mementos_strecke/bisekt*`). Ergebnis hier: Digital Dimension selbst auf 7-5 mit DrawMap07 läuft.

Offen:
- ~~Wechsel 2 → 3 → 1 nicht gesehen~~ Nachtest 16:06 (Kursstelle von der Mementos-Karte behoben): Alle Wechsel kommen, 1 → 2 in Runde 1, 2 → 3 in Runde 2, 3 → 1 in Runde 3. Die CPU ist nach 215 s im Ziel, ohne Fehler, Hüllen 40k/20k/20k. Bilder: `work/mementos_strecke/bilder_lauf6/`. Der Wechsel wartet, bis kein Fahrer mehr in der Zone ist; Nachzügler verzögern ihn (in Runde 3 erst bei etwa (893, −21, 314)).
- **Zone an der Verzerrung** (13.12., Nutzer: Wechsel kam erst nach der Verzerrung): Sub 0 = Punkt 117, Sub 1 = Punkt 118. Punkt 118 liegt direkt vor dem Verzerrungsring (Ring z 3056–3344, Punkt z 3362). Die Zone ist nur noch ~500 cm lang, statt der ganzen Zelle 115–122. Damit soll der Wechsel beim Hineinfahren kommen, wie in Digital Dimension (vermutet, Spielprobe offen).
  - Probe 13.12. (gesichert): Der Wechsel kommt am Ring, wartet aber auf den letzten Fahrer. +0x98[i] heißt „noch nicht durch“: Init und Wechsel schreiben 0x01010101 (US 0x8090D32C), Sub 1 löscht das eigene Byte (PAL 0x808589A8), Sub 0 setzt es. Ohne Sub 0 bleibt es gleich. Vorschlag Patch FARBWECHSEL: US 0x8090D80C (cmplwi r3,0) in eine Höhle umleiten, die bei Varianten r3 = 0 setzt. Dann wechselt die Spur, sobald der Führende Sub 1 passiert; Digital Dimension bleibt unverändert.
  - Eingebaut (patches_us FARB_CODE) und live gesichert: Wechsel beim Führenden am Ring, je Runde genau ein Schritt, Digital Dimension 7-1 unverändert. Siehe 10.38.
- In der grünen Runde standen große schwarze Zacken im Gang (Bild 16-07-15): f093_light_glow. Die Mementos-Karte hat alle Hüllen ohne Glow- und Schatten-Texturen neu gebaut (rot 19.919, grün 19.853, lila 39.989). Spieltest damit steht aus, kommt mit dem nächsten Bau.
- Beim Countdown sind rote und schwarze Flächen zwischen der lila Hülle zu sehen. Ob sie zur Hülle gehören, ist ungeklärt.
- Die Hauptkarte mit eigener Optik (`hauptkarte_ohne` = false) ist nicht umgesetzt.

### 10.29 Kopie einer Originalstrecke: Ausschnitte, Kurslinie, andere Plätze (Weg 2, Schritte 5–7, 12.12.)

**Schritt 5 – Ausschnitte** (`tools/gno_cut.py`, `tools/ausschnitt_kopie.py`, angeschlossen in `build_original_kopie.bauen` und `flaechen_kopie.dreiecke`)

Gesichert (offline und im Spiel):
- route.json der Kopie, Feld `"ausschnitte"`, gleiches Format wie bei eigenen Strecken (Kasten/Zylinder, `modus` „entfernen“ oder „schneiden“, `auskleiden`, `boden`, `textur`). Kopien rechnen in Riders-Einheiten (Maßstab 1).
- **Karte:** Die Dreiecke der Kartenmodelle im Ausschnitt werden entfernt. `gno_cut.entfernen` hängt je geänderter Display-Liste eine neue Liste hinter die NGOB-Daten an. Unberührte Primitive bleiben roh, geänderte werden zu einer Dreiecksliste (0x90) mit den Original-Vertexbytes. Danach werden pp+4/pp+8, die NGOB-Größe und der NGIF-Kopf neu gesetzt, die NOF0-Bytes bleiben. Primitivlisten, die mehrere Vertexlisten teilen, werden nicht geschnitten.
- Bei „schneiden“ werden die Reststücke mit dem Originalmaterial wieder angehängt (gno_append). Untexturierte Materialien werden ausgelassen.
- **Kollision:** 0x71/0x72-Dreiecke im Ausschnitt gehen nach `kollision_weg`, Reststücke nach `kollision_neu` (gleicher Typ/Untertyp/kind).
- **Auskleidung:** als Fläche (Boden → Fahrbahn, sonst Hindernis).
- **Probe:** Kasten-Durchgang durch die Wand von Metal City bei z ≈ −80. Karte 48266 → 48309 (−122, +157 Reststücke, +8 Auskleidung), Kollision −6 +17.
- **Gegenprobe:** Eine Kopie ohne Änderungen ist byte-gleich mit 1/1M/1V.
- **Spiel (1-1, Testarchiv):** Strecke lädt, die Auskleidung ist im Durchgang sichtbar. CPU-Runde im Ziel nach 58 s mit 1 Absturz an der bekannten Stelle (−47, −88, −264), die auch bei der unveränderten Kopie auftritt.

**Schritt 6 – Kurslinie und KI-Linie** (`tools/kurslinie_kopie.py`, angeschlossen in `build_original_kopie.bauen`)

Gesichert (offline und im Spiel):
- **Unverändert:** Die route.points der Kopie gleichen `import_riders.course_route(Original-0xD2)` (alle 40 Einheiten, Halbbreite). Dann bleiben 0xD2 und 0xDC byte-gleich.
- **Geändert:** Geänderte Stücke werden mit difflib bestimmt, die unveränderten Nachbarn sind Anker. Die Originallinien werden **verbogen, nicht neu gebaut**:
  - Jeder Linienpunkt (Kurslinie mit Abzweigen, KI-Linie mit Ideallinie und Abzweigen), dessen nächste Routenstelle im Stück liegt, wandert mit.
  - Er behält den gleichen Bogenlängen-Anteil auf der neuen Route und den gleichen Seiten- und Höhenversatz, gedreht mit der Richtung.
  - Punkt- und Abschnittszahl, Flags, Parameter, Abzweige und die End-Tabelle bleiben.
  - Neu geschrieben werden nur Koordinaten, Länge (+0x20), Distanz (+0x24), Kopf-Gesamtlänge (+0x18) und auf 0xD2 die Halbbreite (+0x08, alt + Änderung der Routenbreite).
- **Regeln aus den Originalen** (Stufen 1, 4, 9, je 0xD2/0xDC ohne Ausnahme):
  - Länge = Abstand der Punkte.
  - dist = dist + Länge des vorigen Abschnitts derselben Linie.
  - Hauptlinie beginnt bei 0.
  - Kopf +0x18 = Summe der Hauptlinie.
  - Ein Abzweig beginnt mit der Distanz seines Startpunkts.
- **Erste Fassung verworfen:** Sie hat das Stück durch die Routenpunkte ersetzt. Damit war die KI-Ideallinie weg, die CPU-Runden lagen bei 67–134 s statt etwa 50 s.
- **Spiel (1-1, 2 Runden, drei Änderungen):** fünf Punkte um 8 seitlich, ein Punkt eingefügt, eine Breite geändert. Alle im Ziel, Runden 44–60 s, Abstürze nur an der bekannten Originalstelle.
- **Nicht möglich:** Änderung am ersten Routenpunkt (Startlinie). Der Bau bricht dann mit Meldung ab.

**Schritt 7 – andere Plätze** (`build_overclocked.built_slots`, Schalter `KOPIE_FREMDE_STUFE`)

Gesichert:
- Plätze X/Y/Z nutzen den Stufencode der Region (`zielplaetze.stage_of` = Region). Portale und Sichtbarkeit stehen in den Archivdaten, nicht im Code je Platz.
- **Spiel:** Unveränderte Metal-City-Kopie auf Platz 2-1, also unter dem Stufencode von Splash Canyon. CPU-Runde 52 s wie das Original, Absturz nur an der bekannten Stelle. Start, Himmel und Objekte wie Metal City. Die Minikarte war im Test noch die von Splash Canyon; auf X/Y/Z wird sie aus route.json gezeichnet.
- **Regel:** Eine Kopie darf auf ihren Stammplatz und auf X/Y/Z jeder Region, nicht auf Platz 1/2 einer fremden Stufe.

Vermutet / offen:
- Getestet ist nur die Paarung Metal City unter Splash-Canyon-Code. Stufen mit eigenem Sondercode (z. B. Region 7 mit DrawMap07_15) können anders reagieren.
- Musik und Nebel einer fremden Region wurden nicht einzeln geprüft.

### 10.30 BOOST und Editor: Ausschnitte, Kurslinie und Plätze einer Kopie (Weg 2, Schritte 5–7, Oberfläche, 12.12.)
Gegenstück zum Bau in 10.29 (Schnittstelle der Strecken-Karte).
- **Ausschnitte:** Der Kasten „Ausschnitte“ unter „▱ Flächen“ geht jetzt auch in `kopie_*` (gesperrt nur bei `route.original`). Die Vorschau `/api/ausschnitt` rechnet auf level.bin der Kopie, Maßstab 1.
- **Kurslinie:** Routenpunkte lassen sich normal ziehen, einfügen, löschen und in der Breite ändern. Der erste und der letzte Punkt (Startlinie) sind bei Kopien gesperrt (`startGesperrt`): kein Ziehen, Löschen, keine Breite oder Randpunkte, auch nicht über „auf alle Punkte“. Neue Punkte nur zwischen zwei Punkten (Strg+Klick oder Punkt davor wählen), nicht hinter dem letzten.
- **Plätze:** Eine Kopie darf auf ihren Stammplatz und auf jeden Platz 3–5 jeder Region. Platz 1/2 anderer Stufen lehnt `set_slot` ab, die Oberfläche (`kopieFalsch`, Auswahlliste der Karte) und der Editor bieten sie nicht an.
- **Geprüft im Test-BOOST:** Platzregel gegen eine Kopie der Platzdatei und in der Oberfläche mit abgefangenen Anfragen; Startpunkt ziehen/löschen blockiert, mittlerer Punkt beweglich; Ausschnitt per Klick gesetzt, Vorschau schneidet 361 Dreiecke. Spieltest offen.
- **Nachtrag:** Bei Kopien sagen der Flächen-Kasten (`#areaBau`) und die Hinweiszeile, dass Änderungen mit dem Schnellwechsel bzw. ISO-Bau ins Spiel kommen, nicht beim „Neu bauen“ (`updateHint`).
- **Fehler behoben (12.12. abends):** Nach dem Umbau für Platz A rief `dirInfo` sich selbst auf statt `DIRS` zu durchsuchen (endlose Schleife, „Maximum call stack size exceeded“). Dadurch ließen sich belegte Plätze nicht mehr ersetzen oder leeren; freie Plätze gingen, weil ihr Weg `dirInfo` erst nach dem Belegen braucht. Daten in musik.json waren nicht betroffen. Gefunden über `work/protokoll/<Datum>.jsonl` (Einträge „fehler“).

### 10.31 Externe Werkzeuge: finden oder auswählen, nie mitliefern (12.12.)
Nutzerentscheidung: „Das soll entweder automatisch erkannt werden, oder der Nutzer soll das externe Werkzeug auswählen. Da es ein externes Tool ist, werden wir es nicht mit einbauen.“ Grundlage: `work/veroeffentlichung/EINE-DATEI.md` 4a.
- **`boost/werkzeuge.py`:** Dolphin, DolphinTool, ffmpeg, Real-ESRGAN, Edge (Node.js ist seit dem Nachtrag nicht mehr nötig).
  - Suchreihenfolge wie im Bericht: config → PATH → übliche Ordner (WinGet-Pakete, scoop, chocolatey, Programme, `extern\realesrgan`) → Startmenü-Verknüpfungen → Registrierung.
  - Ergebnis in `boost/config.json` unter dem Werkzeugnamen (`dolphintool`, `ffmpeg` neu). Ein gewählter Pfad, den es noch gibt, bleibt.
  - BOOST lädt nichts herunter.
- **Aufträge:** `start_job` setzt die Ordner der gefundenen Werkzeuge vor PATH. Darum finden Werkzeuge, die „ffmpeg“ per Name aufrufen, sie auch ohne Eintrag in PATH. `projconf.get("dolphintool"/"ffmpeg")` geht zusätzlich über die Umgebung.
- **Prüfung vorher** (`werkzeuge_fuer`, `werkzeug_fehler`), Meldung DE/EN statt Absturz (`error` + `error_en`; `api()` im Hauptfenster zeigt die passende Sprache):
  - Dolphin: Schnellstart, CPU-Testlauf, Testfahrt, ▶ Dolphin.
  - ffmpeg: seit dem Nachtrag freiwillig, keine Vorprüfung mehr. Ohne ffmpeg baut `build_videos` ein schwarzes Platzhalter-Titelvideo (`tools/sfd.py` `stub` mit `tools/sfd_schwarz.m1v`, Strecken-Karte 12.12.). Wird ffmpeg später gefunden, holt der nächste Bau das echte Video nach. `sfd.ffmpeg_pfad()` und `werkzeuge.finden("ffmpeg")` finden auf diesem PC denselben Pfad.
  - DolphinTool: `musik_spiele` liest zuerst config `dolphintool`, sonst `importkette.dolphin_tool()`; die Meldung zeigt auf den Auswahlknopf.
  - Real-ESRGAN und Edge sind freiwillig: Ohne Real-ESRGAN wird ohne KI vergrößert, ohne Edge öffnet sich der Standardbrowser (`open_app`).
- **Nachtrag 14.12. – ffmpeg nicht mehr in der Liste:** Der ISO-Bau braucht kein ffmpeg. Er wurde am 13.12. ohne ffmpeg auf PATH bestätigt (Exit 0, `TITLE_G.SFD` bytegleich zum Original). `TITLE_G.SFD` bleibt das Original, die übrigen Videos sind Platzhalter aus `tools/sfd_schwarz.m1v`. Darum ist ffmpeg aus `WERKZEUGE`, aus der Suche und aus `env()` entfernt. BOOST zeigt es nicht mehr an und sucht nicht mehr danach. Ein vorhandener Eintrag `ffmpeg` in `boost/config.json` stört nicht und bleibt. `sfd.ffmpeg_pfad()` gibt es weiter, nur für das handbetriebene `sfd.py shrink`. Sicherung `work/umbenennung_sicherung/*_vor_ohne_ffmpeg.*`.
- **Oberfläche:** Bibliothek → Projekt & ROMs → „Externe Werkzeuge“: je Werkzeug ✔/✘, Pfad oder Meldung, „Werkzeug auswählen …“ (`POST /api/werkzeug {name}`, tkinter, nur der exe-Name des Werkzeugs wird angenommen) und „Erneut suchen“ (`{name, suchen:true}`). Status kommt mit `/api/status` (`werkzeuge`).
- **Exe/Repo:** `werkzeuge` steht in `build_exe.py` bei den eigenen Modulen, `boost/werkzeuge.py` in `repo_sync.py`.
- **Node.js entfällt (Nachtrag):** Die Strecken-Karte hat die Rampen-Rechnung aus `strecke.js` nach `tools/export_seaside.py` (`rampen_zu_fahrten`) übertragen, mit gleichem Ergebnis für alle 102 Rampen. BOOST sucht und prüft Node nicht mehr; `tools/ramps_to_rides.js` ist ungenutzt.
- **Geprüft:** Suche auf diesem PC (alle 6 gefunden; ohne config 4, Dolphin liegt hier an einem eigenen Ort), fehlende Werkzeuge simuliert → Meldungen DE/EN für jeden Dolphin-Auftrag, Zeile in beiden Sprachen, „Erneut suchen“. Die config.json des Nutzers ist nach dem Test wiederhergestellt (die neuen Schlüssel trägt sein BOOST beim nächsten Start selbst ein).

### 10.32 KI-Abzweige/Zieltempo, Zäune/Pfosten der Zelda-Strecken, Zusatz-Kollision (12.12.)

**KI-Abzweige und Zieltempo** (tools/export_seaside.py, `_ki_abzweige`, Schalter `KI_ABZWEIGE=1`, im Normalbau AUS):
- Baut die KI-Linie mit Teillinien aus route.rail_paths (Typ 1), fly_paths (Typ 2) und shortcuts. Anschluss am nächsten Linienpunkt ±1, Vorrang 100, Gewicht Abzweig 40 / Hauptlinie 60. Abzweige weiter als 60 von der Linie oder hinter einer Wand fallen weg.
- Zieltempo (+0x0C) vor Abzweigen/Rampen (150), in engen Kurven ab 45° (120), auf Schienen (170).
- Gemessen 12.12. an 1-5, 6-4, 7-4 (zusammen mit Stufe 2): **deutlich schlechter.** Bianco und Rainbow nicht im Ziel; in Bianco kreisen die Fahrer im Abzweig 8→23 (93 Durchfahrten, `work/ki_neu/abzweig_nutzung.py`). In City Escape nimmt keiner mehr die Schiene, eine Runde zu kurz. Rainbow 27 Abstürze.
- Vermutung (nicht geprüft): Ein Abzweig nahe am Rundenende/Start verwirrt die Rundenzählung. Das Zieltempo bremst die Fahrer dort, wo sie Schwung brauchen. Nächste Versuche: keine Abzweige an den ersten/letzten Punkten, Zieltempo nur in Kurven.

**Stufe 2 der KI-Linie** (`KI_LINIE_NEU="breite=15,innen=0.7"`): Ein zweiter Lauf wiederholte den Vorteil des ersten nicht (City Escape 206 s/13 Abstürze → 268 s/25, ohne: 263 s/19). Das liegt im Streubereich. **Nutzer 12.12.: „Ja, Stufe 2 vorerst weglassen.“** Die ISO wird ohne Schalter gebaut.

**Export-Cache:** Der Schlüssel enthält jetzt die Schalter KI_LINIE_NEU, KI_ABZWEIGE und KI_LINIE_AUS (`build_overclocked.cached_export`).

**Zäune und Pfosten der Zelda-Strecken** (Nutzer 12.12.: „auf den Ebenen von Hyrule und Termina noch die originalen Zäune entfernen, daran hängen die Fahrer noch“; Pfosten: „Die sollen gleich mit rein.“). Das ist ein Filter im Bau; die Streckenordner bleiben unverändert (`zaun_maske`, `pfosten_maske` in `level_daten`):
- Zaun-Optik nach Material: Hyrule `z_saku_*` (274 Dreiecke), Termina `z_tl_saku_*`, `z_keikoku_saku_*` (177).
- Zaun-Kollision: Wanddreiecke (|Normale y| < 0,5), deren drei Ecken in Draufsicht ≤ 4 Einheiten vom Zaun und in seinem Höhenband ±2 liegen. Hyrule 375, Termina 195. Böschungen unter dem Zaun bleiben.
- Pfosten nach Form, nicht nach Material (z_tl_yuka_* ist auch Boden): zusammenhängendes Kollisionsstück ≤ 6 breit, ≥ 0,8 hoch, Mitte ≤ 40 von der Linie, dazu die Optik ganz in seiner Box über dem Fuß. Termina: 5 Säulen 5,6 × 45 × 5,6 (224 Dreiecke). Hyrule: keine.
- Offline an alten Hängestellen: Hyrule (−521, 793) von 32 auf 2 Wände über Fahrerhöhe, Termina (−90, 346) von 48 auf 0. Draufsichten in `work/zaeune/`.

**Zusatz-Kollision** `route.kollision_zusatz` (allgemein, z. B. Offroad): Liste von `{typ, untertyp, kind, tris}`. Die Dreiecke sind in Level-Einheiten wie die Karte (v/sc, ohne LIFT); attr = typ<<16 | untertyp. Eingebaut für Mementos; dort wird sie nicht mehr gebraucht, weil die Schatten Roboter-Objekte sind.

### 10.33 Rampen ohne Node, dolphintool aus der config, ISO 12.12. (Strecken-Karte)
- **Rampen → Pfadfahrten in Python:** `export_seaside.rampen_zu_fahrten(src, alle=False)` ersetzt den Aufruf von `node tools/ramps_to_rides.js`. Übertragen sind `rideFromRamp`, `obstacleAfter`, `groundAt` (senkrechter Strahl, Möller-Trumbore gegen alle Level-Dreiecke, numpy), `routeCumul`, `routeAt` und `projectOnRoute` aus `strecke.js`. Gebraucht wird das nur bei Strecken ohne `route.ramp_kickers` (zurzeit keine).
  - Geprüft: Auf 26 Strecken stimmen alle 102 Rampen (auch die optionalen) im JSON exakt mit node überein, auch die Rundung (`Math.round` nachgebildet: floor(x·10 + 0,5)/10).
  - Stolperstein: cross((0, −1, 0), e2) = (−e2z, 0, e2x). Mit vertauschtem Vorzeichen findet der Bodenstrahl nichts, und jede Rampe wird zum Pflichtsprung.
  - Node.js braucht damit kein Bauschritt mehr. `ramps_to_rides.js`/`strecke.js` bleiben für den Editor liegen.
- **DolphinTool:** `importkette.dolphin_tool()` nimmt zuerst config/Umgebung `dolphintool`, wenn die Datei existiert. Danach wie bisher: neben Dolphin.exe, Programme, PATH.
- **ffmpeg-Platzhalter:** siehe 10.31. Die Platzhalter aus `tools/sfd_schwarz.m1v` sind byte-gleich mit den bisher mit ffmpeg erzeugten; die Datei muss ins Paket.
- **ISO 12.12., 23:35:** `Sonic Riders Overclocked.iso` (SRXE8P), Normalbau ohne KI-Schalter, mit Zaun-/Pfostenfilter (10.32) und Mementos auf 7-5 ohne Schatten. Die drei Änderungen oben kamen erst danach; für die ISO ändern sie nichts.
- **Vorsicht:** `build_overclocked.py` kennt kein `--help`. Jeder Aufruf außer `--future`/`--schnell`/`--nur` startet den vollen ISO-Bau.

### 10.34 BOOST.exe als eine Datei, frühe Form (13.12.)
Für den ersten Laptop-Test (`work/veroeffentlichung/LAPTOP-TEST.md`) gibt es noch keine echte Trennung von Code und Daten (EINE-DATEI.md 2a–e). Die frühe Form bringt den Code in der exe mit:
- **`build_exe.py`:**
  - `code_zip()` packt die Positivliste aus `repo_sync.py` (`FILES` und `tools/<TOOLS>.py`, nur eigener Code, nie Spieldaten oder `config.json`) mit einem Stempel `STAND` nach `work/exe_build/code.zip`.
  - Die Datei kommt per `--add-data` in die exe.
- **`exe_entry.py`:** Beim Start (nicht bei `--run`) wird `code.zip` aus `sys._MEIPASS` neben die exe entpackt:
  - Ordner ohne `boost/boost.py` → alles entpacken, Marke `boost/.aus_exe` mit dem Stand.
  - Marke älter als der Stand der exe → erneut entpacken. Nur die Code-Dateien werden ersetzt, eigene Daten bleiben.
  - BOOST-Code ohne Marke (Projekt des Entwicklers) → nie anfassen.
  - Danach läuft alles wie bisher aus `boost/` und `tools/` neben der exe; die 65 ROOT-Stellen bleiben unberührt.
- **Nachteil:** Die Dateien liegen sichtbar neben der exe. Eigene Änderungen daran in einem entpackten Ordner überschreibt die nächste exe-Fassung.
- **Geprüft** mit nachgestelltem `_MEIPASS`: neuer Ordner (158 Dateien), ältere Marke (erneuert), gleicher Stand (unberührt), Entwicklerordner ohne Marke (unberührt). Im Paket keine Spiel- oder Audiodateien, 1,3 MB. Den exe-Bau selbst macht die Community-Karte.

### 10.35 Prüfwerkzeug „befahrbar ohne Kollision“, CPU-Gesamttest 13.12. (Strecken-Karte)
- Anlass: Dino Dino Jungle, breite Brücke – im level.bin mit Boden, im Spiel ohne: `export_seaside.build_collision` behält Boden nur im Korridor um die Kurslinie (seitlich ≤ Breite + 3, Höhe ±40; bei `kollision_original` die ganze Dreieckshöhe). Boden abseits der Linie fällt heraus, außer entlang `shortcuts`/`forks`/Ringketten. Wer über eine Wandlücke dorthin kommt, fällt durch.
- `tools/kollision_luecken.py [platz|ordner …]` (ohne Angabe: alle belegten Plätze, ~1,5 min, rein offline, liest nur): vergleicht level.bin mit `spielkollision.bin` (schreibt jeder Export). Kandidaten: Kollisionsboden (Flag 2/4/16 nicht gesetzt, ny ≥ 0,25) und bei `kollision_original` flache Optik (ny ≥ 0,85, Dreieck ≤ 2500 E²). Fehlend = an ≥ 3 von 4 Proben kein Spielboden ±3 (Optik ±10, auch nicht im eigenen Kollisionsboden); Flächen unter der Linie, über denen Spielboden bis 30 höher liegt, gelten als verdeckt (Baukasten-Straßen schweben ~5 über der Grundebene).
- Erreichbar = höchstens 40 neben dem Korridorrand, 25 unter bis 6 über der Linie, und der gerade Weg von der Linie (1,5 / 4 über der Fahrbahn) schneidet keine Spielwand; innerhalb der Fahrbahn nur auf Fahrbahnhöhe (±3). Erreichbares breitet sich über gemeinsame Ecken auf angrenzenden fehlenden Kollisionsboden aus (Fenster −60…+30 zur Linie, bis 150 neben dem Korridor – Brücken, Rampen); Optik nur im engen Fenster.
- Ausgabe `work/kollision_luecken/`: `<ordner>.png` (Optik grau, Spielboden grün, Wände blau, Linie rot mit Punktnummern, rot = erreichbar, orange = fehlt, aber nicht erreichbar), `<ordner>.json` (Stellen L1… mit Kurspunkt, Mitte, Fläche, Art), `liste.md`, `gesamt.json`.
- Echte Öffnungen ohne Wand (Abzweig einer Abkürzung, `luecken_fahrten` bei Bianco/Termina) erscheinen zu Recht: Gelände dahinter hat keine Kollision.
- Gesamttest 13.12. (Normalbau, alle 24 Plätze): nicht im Ziel Delfino 3-4 (Treppenstufen als Wände an P61, siehe `work/gesamttest_1213/delfino_befund.md`) und Rooftop 8-5. Fehlerliste mit Kurspunkten, Bildern und Spalte „befahrbar ohne Kollision“: `work/gesamttest_1213/Fehlerliste.md` (Skript `fehlerliste.py` daneben).

### 10.36 ISO-Fingerabdruck-Knopf und Musikbelegung (Laptop-Test, 13.12.)
- **„ISO-Fingerabdruck“** unter Bauen & Extras → Patchen & Testen:
  - Auftrag `iso_fingerabdruck`. Er ruft `tools/iso_fingerabdruck.py liste <out_us> -o <ISO-Name>.fingerabdruck.json` auf; die Liste liegt neben der ISO.
  - Ohne gebaute ISO kommt eine Meldung in DE/EN.
  - Geprüft: 1937 Dateien gelistet. Die Testliste wurde wieder gelöscht.
- **Musikbelegung** (Nutzer: „Ja, soll sie.“), im Musik-Editor oben „Musikbelegung speichern“ / „Musikbelegung laden …“:
  - `musik_rezept.belegung()` erzeugt alle Plätze aus musik.json, mit denselben Regeln wie B4: Spiel-Lieder als Verweis mit Schnitt, eigene und SR-Future-Lieder nur als Name.
  - Format `boost-musikbelegung` Version 1, mit `plaetze {schlüssel: [einträge]}` und `musik_spiele`.
  - Gespeichert wird nach `bauanleitungen/Musikbelegung.json`, damit die Datei mit den Bauanleitungen auf den Laptop wandert. Danach läuft `scan`; gibt es einen Fund, wird die Datei gelöscht.
  - Laden: `belegung_pruefen` (Positivliste) → `belegung_einspielen` schreibt nur in `rezept_offen.json` (`herkunft: "belegung"`). Plätze, die schon dasselbe Lied haben, werden übersprungen. musik.json wird nie geschrieben.
  - Abfragen: `POST /api/musik/belegung/export` und `/import`, mit `musikordner` für Testkopien.
  - Geprüft mit Kopien: 193 Lieder auf 43 Plätzen gespeichert, `scan` sauber. In einen leeren Musikordner geladen: 193 vorgemerkt, 63 davon direkt aus eigenen Discs erzeugbar. In eine Kopie der echten Belegung geladen: 0 vorgemerkt. Fremde und kaputte Dateien werden abgelehnt. Alles in DE und EN. musik.json und lieder.json des Nutzers sind unverändert.

### 10.37 Roboter 0x1CFC auf Stufe 7: Felder umgelegt (Mementos-Karte/Strecken-Karte, 13.12.)
- Die Roboter (0x1CFC ColdEggRobo) legen Modell- und Texturzeiger in festen Feldern von gsStObj ab (+0x9C..+0xB0). Auf Stufe 7 (Digital Dimension) schreibt DrawMap07_15_Task einen Zähler nach +0x9C, die Gruppe 0x2B05 schreibt +0xA0..+0xB4. Der Roboter liest dann einen Zähler als Modellzeiger, und das Rennen hängt beim Laden.
- `patches_us.COLDROBO_WORDS`: 12 Wortpatches in _Main.rel (statische Adressen, ohne Relokation, alte Wörter werden geprüft). SetArchiveBinary, ObjectColdEggRobo_Task, iOnlyViewDraw… und iMutiViewDraw… lesen bzw. schreiben jetzt +0x124/128/12C/130/16C/170. Diese Felder benutzen sonst nur die Gruppen 0x3117/0x3124, die keine Rennstufen sind. Der Patch gilt immer (`rel["coldrobo"]`).
- Probe 13.12. (Schnellordner, danach byte-gleich zurück, `work/roboter_patch_1213/probe.log`): Die Mementos-Testkopie mit 6 × 0x1CFC lädt und kommt ins Ziel. Oasis 5-3 und Ice Factory 3-2 laufen weiter.


### 10.38 Bauanleitung-Bauweg, Dino-Abzweige, Prüfwerkzeug B2/B3, Bauzeit/HD (Strecken-Karte, 13.12.)
- **Bauweg** (`tools/bauweg.py`): `build_mkdd`, `build_set2`, `build_set3`, `build_import` und `karte_aus_spiel` haben `bauen(name, ziel_ordner=None, eingaben_ordner=None)` und auf der Kommandozeile `--ziel`/`--eingaben` (nur mit genau einem Namen). Verlaufslinien liegen jetzt im Streckenordner (`verlauf_linie.json`/`verlauf.json`, Vorrang vor `work/verlauf_vorschlaege`). Probe: `work/rezept_import/bauweg_probe.py` (bitgleich bei DK, Termina, Windfall, Rainbow).
- **Editor-Felder beim Neubau**: `editor_schutz.BEHALTEN` (`boden_flicken`, `ausschnitte`, `auto_waende`, `kollision_aus_optik`, `forks`) wird aus der alten route.json übernommen. Die Schlüsselreihenfolge der alten Datei bleibt erhalten, ein Neubau ohne Änderung schreibt dieselbe Datei. Vorher ging `boden_flicken` bei jedem Neubau verloren.
- **Angleichen** (`work/rezept_import/angleichen_import.py`, prüft Dreieck für Dreieck ohne Keile, Sicherung `work/umbenennung_sicherung/angleichen_import_1213`): Mushroom Bridge, Rainbow, Wolkenstadt, Sand Hill sowie Gerudo (−24), Hyrule (−36) und Rooftop (−6 alte Rampenkeile). Pilzschlucht ist offen: Der heutige Neubau gibt 2005 Kollisionsbodendreiecke anders aus als am 09.12.
- **Neubau**: Toad's und City Escape übernommen. Bianco ist zurückgesetzt, weil der Neubau die Linie an P108–110 um bis zu 60 absenkt (erst klären).
- **Abzweige mit `"offen": "enden"`** (route.forks, export_seaside): Die Korridorwand öffnet sich nur an den ersten und letzten zwei Stücken des Abzweigs, nicht dort, wo er neben der Linie herläuft. Ohne den Schlüssel bleibt alles wie bisher. Dino Dino Jungle hat drei Abzweige: breite Brücke P54→P69, breiter Bogen P50→P59, Brückenfuß P50→P55 (Mittellinien aus der Kollision, `work/dino_bruecke/abzweig3.py`, `bogen2.py`). Ergebnis: Prüfwerkzeug 4-4 von 11 Stellen/32694 E² auf 3/1358. CPU-Probe auf Testkopie: im Ziel, 1× hängt (Gesamttest vorher: 5 Fehler).
- Wichtig für Proben: Strecken mit Runden mit `export(..., loop=True)` exportieren wie `build_overclocked.build_rides`. Ohne loop entsteht ein Abschnittskurs, und die Fahrer stehen am Start.
- **Prüfwerkzeug B2** (`tools/kollision_luecken.py`, Spalten in `liste.md`, Schlüssel `zaeune`/`kanten`/`unter_modell` in `<ordner>.json`):
  - orange = sichtbares senkrechtes Teil (0,8–15 hoch, Fuß ±6 zur Linienhöhe, ab 2 innerhalb des Randes bis Breite + 40, keine Pflanzen) ohne Spielwand im Umkreis von 3;
  - gelb = Absturzkante (Spielboden endet, dahinter bis 10 tiefer nichts, keine Wand dazwischen);
  - violett = sichtbarer Boden mehr als 1,5 über dem Spielboden (mindestens 3 von 9 Proben quer).
  - Fehlender, aber nicht erreichbarer Boden ist jetzt hellrosa.
- **B3 `route.auto_waende`**: `python tools/kollision_luecken.py --setzen <ordner>`. Ein Eintrag ist `{"id", "art": "zaun"|"absturz", "a", "b" (Routen-Einheiten), "unten", "oben" (Riders), "punkt", "aus"}`. Frei bleiben Abzweige/Abkürzungen, Rampen (25), Stellen, die die Linie kreuzen, und Stellen mit schon vorhandener Wand (2). Innerhalb des Korridors nur als Hinweis (`aus: true`, `hinweis`). Vom Nutzer abgeschaltete Einträge bleiben beim erneuten Setzen. Hyrule und Termina sind gesperrt, bis die Liste abgestimmt ist. Der Export hängt die Wände unsichtbar und beidseitig als Wandkollision an.
- **build_original_kopie** mit `--ziel <dir>` (bauen/pruefen) und absoluten Ordnern. Lauf über alle 16 Stufen (`work/kopie_16/`): frisch angelegt ist jede Kopie byte-gleich mit dem Original. Aus dem Editor-Stand baut Metal City neu (Schienen), die übrigen 15 bleiben unverändert.
- **Bauzeit/HD**: Die Minikarten brauchen ohne HD 0,6 s je Platz, die 8×-HD-Bilder 101 s je Platz (vorher zusammen 2297 s = 38 min von ~61 min). `build_overclocked.py --hd` erzeugt HD-Texturen und 8×-Minikarten (BOOST-Kästchen `hd_texturen`). Ohne den Schalter steht im Log „HD-Texturen nicht erzeugt“. Zwischenspeicher `work/us/minimap/cache` (Schlüssel aus Linie, Breiten, Original-TE und minimap.py). Am Ende druckt der Bau „Bauzeit: … | gesamt N s“.
- **ISO-Ziel umleiten**: Umgebungsvariable `OC_OUT_ISO` (nur US), z. B. für die 2×-Bauprobe, ohne die ISO des Nutzers zu überschreiben.
- **MKDD-Quelle**: Die vier MKDD-Strecken und alle 31 MKDD-Musikverweise sind byte-gleich mit der normalen Disc „Mario Kart Double Dash.iso“ (GM4P01, 323 Dateien). Der Mod „Double Dash Extended“ ergänzt nur Cours0–2, Musik und Menüs; Course/ ist unverändert.


- **B4 Stadt in den Wolken** (`build_set3`, Schlüssel `boden_unverkleinert`): Es fehlt keine Kollisionsebene. Die Kollision entspricht genau der unverkleinerten Optik. Die Optikverkleinerung (Eckpunkte zusammengefasst, Ziel 70.000 Dreiecke) hatte aber Boden, Moos und Torecken zu schrägen Flächen bis 6 über dem Spielboden verschmolzen (P7–9, P91–97). Jetzt bleibt alles im Korridor (Breite + 40, 20 unter bis 15 über der Linie, Höhen aus der letzten route.json) unverkleinert, verschmolzene Bodenstücke dort fallen weg. Violette Stellen 17 → 9; die übrigen sind echte obere Flächen mit Kollision. CPU 6-5: im Ziel 277 s statt 310 s, weniger Abstürze. Übernommen, Sicherung `work/umbenennung_sicherung/b4_wolken_1213`.
- **B5** `python tools/kollision_luecken.py --linie <ordner> [--probe]`: hebt Linienpunkte auf eine sichtbare Fläche mit Spielkollision (1,5–8 über dem bisherigen Boden, Mitte und ≥ 3 von 5 Proben). Nur anheben; Rampen (25), Fahrten/Schienen (8), Sprünge und Hänge (keine größere Stufe zum Nachbarn) bleiben. Stadt in den Wolken: P2 +1,9, P47 +4,1, P60 +2,5, P143 +4,0.
- **Falle bei Proben**: Der Export erkennt Strecken aus `KI_LINIE_ALT` am Ordnernamen. Eine Probe in einem Ordner mit anderem Namen bekommt eine andere KI-Linie (Stadt in den Wolken: alle Fahrer hingen an P132). Probeordner immer wie den Streckenordner benennen.
- Einzelläufe von `kollision_luecken.py <platz>` aktualisieren nur ihre Zeilen in `liste.md`/`gesamt.json`.
- **Unabhängig vom Ordnernamen** (13.12.): `route.ki_linie = "kurslinie"` ersetzt die Namensliste `KI_LINIE_ALT` (gesetzt bei Mushroom Bridge und Stadt in den Wolken). `route.zaeune_entfernen = [Materialpräfixe]` ersetzt `ZAUN_MATERIAL` für Zäune und Pfosten und sperrt B3. Beide Felder hält `editor_schutz.BEHALTEN` über Neubauten. Die Namenslisten bleiben nur als Rückfall. Probe: Stadt in den Wolken aus einem anders benannten Ordner exportiert byte-gleich.
- `kollision_luecken.py` rechnet Wände aus `route.auto_waende`, die der Export schon in `spielkollision.bin` geschrieben hat, nicht als „Wand vorhanden“. Vorher lieferte ein erneutes Vorschlagen nur 12 statt 27 Wände; das lag nicht am Ordnernamen.
- Dino P48 (Nutzerlinie) von y 142 auf 165,4 (Bodenhöhe) gehoben, Freigabe durch den Nutzer: CPU 4-4 mit 27 Auto-Wänden im Ziel nach 229 s ohne Fehler.

- **B3 für die übrigen Strecken** (13.12., `work/b3_rest/`): Auto-Wände gesetzt in Sunset neu, Moonlit, Mystic, Storm, Data Highway, SEGA-Mix, DK, Mushroom Bridge, Rainbow, City Escape, Windfall, Toad's und Wolkenstadt; Sicherung `work/umbenennung_sicherung/b3_rest_1213`. Nicht gesetzt: Oasis (alle 74 „Zäune“ sind Startbereich-Deko), Bianco (alter Stand), Toxic/Rooftop/Delfino (Nutzer, nur Liste), Mementos (Mementos-Karte, nur Liste), Hyrule/Termina (0 Wände). CPU je 1 Runde: 11 Plätze wie vorher. City Escape und SEGA-Mix waren im Lauf falsch mit `loop=True` exportiert (Abschnittsstrecken!) und müssen neu gefahren werden.
- **Falle**: Strecken mit `route.abschnitte` ohne `loop` exportieren (wie `build_overclocked`), sonst stehen die Fahrer am Start fest.
- **Hyrule/Termina** haben jetzt `zaeune_entfernen` in der route.json (Freigabe Nutzer). Der Export aus anders benannten Ordnern ist byte-gleich zum Rückfall über den Namen.
- **Mementos-Schatten** (Probe 13.12.): Die Objekte entstehen und haben ein Modell, bleiben aber mit Rundenwechsel unsichtbar. `gsaObjPortalType` = „CBA“, die Objekte haben 'A'. Mit `gpsObjPortal = 0` (live) erscheinen Objekte, Ringe und Boxen; es liegt also an der Portalprüfung.
- **Portalbuchstabe bei Rundenwechsel** (13.12.): `build_layout(..., letter=)` setzt bei `route.rundenwechsel` alle Objekte auf 'B' (`rundenwechsel.BUCHSTABE`). Mit 'A' bleiben dort alle Objekte unsichtbar, weil die Portaltypen „CBA“ sind. Andere Strecken sind byte-gleich (geprüft an Dino).
  - Im Spiel gesichert (13.12., Mementos 7-5, 2 Runden): Schatten (0x1B6C), Ringe, Dash-Ring und Item-Boxen sind sichtbar. Ringe werden eingesammelt, alle 6 Roboter-Tasks haben Portal 0x42 und bewegen sich. Ein Schattentreffer ist noch nicht nachgewiesen.
  - **Roboter-Treffer im Code (13.12., gesichert):**
    - CheckPlayerObjColli löst den Treffer aus, nicht der Roboter-Task. Für 0x1B6C folgt DirectDamage, SetPlayerMotionToSlideA, Fahrer+0xB90 = 0x19, Tempo +0xAAC mal Strafrate. Der Roboter geht in Zustand 7, dann 8; im Power-Angriff wird er zerstört (0xB).
    - Die Trefferkugel kommt aus tsColliInfo$1581 (PAL 0x809FA8C8, gemeinsam für 0x1B6C/0x1CFC): Kugel mit Radius 1,4. CreateColli kopiert sie nach colli+0x50.., der Radius liegt in colli+0x58 (gelesen von Check_SphereSphere/Check_SphereCapsule).
    - Deshalb gab es auf Mementos keinen Treffer: Der Fahrer kam nur bis 7,3 heran.
    - Vorschlag Patch ROBOKUGEL: nach CreateColli (US 0x809A60A4) auf Stufe 7 mit Variante Radius 3,5. gs32Game_StageNo = bss + 0x17928 (PAL gesichert, US vermutet). Notiz mementos_roboter_patch.md.
    - Eingebaut (patches_us ROBO_CODE) und live gesichert: Versatz stimmt auch für US (0x8061AA28 = 7), Radius 3,5, Schatten treffen (Zustand 8, Tempoabfall des Fahrers). Siehe 10.38.
- **Mushroom Gorge (13.12.)**: P50–63 rechte Bodenkante neben der Trickrampe P55 offen. 14 Handwände in `route.auto_waende` (`work/b3_rest/kantenwand.py`, Sicherung `pilzschlucht_route_vor_kantenwand.json`) beheben alle 17 Abstürze dort. Bei P92–P119 hat der Spielboden viele schmale Risse; Flicken (`risse_raster.py` + `risse_flicken.py` → `boden_flicken`) schließen sie offline, brachten im CPU-Lauf aber nichts. Die restlichen Abstürze: Fahrer sinken bei P91 (seitlich −16…−18) direkt nach Turbulenz (0x10 → 7) durch festen Boden. Ursache offen. Toad's P78 hängt ebenfalls in Turbulenz (0x10, Tempo 0).
- **City Escape / SEGA-Mix mit B3-Wänden** (richtig ohne `loop` exportiert): im Ziel. City Escape nicht schlechter als vorher (Brennpunkt P273: 17 statt 29), SEGA-Mix fehlerfrei bis auf „Runde kurz“ (Abschnittsende).
- **Mementos mit 'B'**: Schatten, Ringe und Boxen sind sichtbar, die Tasks haben Portal 0x42.

- **ROBOKUGEL** (13.12., `tools/patches_us.py`, Sicherung `patches_us_vor_robokugel.py`): Die Trefferkugel der Roboter (0x1B6C/0x1CFC, colli+0x58) hat Radius 1,4, die Fahrer treffen sie praktisch nie. Eine Höhle bei `MOD_SECTION + 0x3E80` (22 Wörter, Aufruf statt `stw r3,0x24(r29)` bei US 0x809A60A4) setzt auf Stufe-7-Varianten den Radius 3,5 (`gs32Game_StageNo` = bss + 0x17928, live 0x8061AA28 = 7). Bei Originalen (VAR_VARIANT 0) und anderen Stufen bleibt 1,4. Live geprüft auf 7-5, nur gelesen: alle 6 Roboter mit 3,5, zwei Treffer (Roboterzustand 8, danach 9, Fahrertempo 0,65 → 0,45). Fahrer +0xB90 zeigte nie 0x19. Bei Originalen nicht live geprüft. Ist immer an, wie EGGROBO.

- **FARBWECHSEL** (13.12., `tools/patches_us.py`, Sicherung `patches_us_vor_farbwechsel.py`): DrawMap07_15 schaltet die Spur (gsStObj+0x90 +1) erst, wenn +0x94 gesetzt ist (der Führende hat Sub 1 passiert) UND alle +0x98[i] = 0 sind (alle Fahrer durch). Sub 0 setzt das Byte des Fahrers auf 1, Sub 1 auf 0, Init und Wechsel setzen alle auf 1. Eine Höhle bei `MOD_SECTION + 0x3EE0` (7 Wörter, statt `cmplwi r3,0` bei US 0x8090D80C) setzt auf Varianten r3 = 0, damit schaltet die Spur beim Führenden. Live geprüft, Patch nur vorübergehend in work/schnell: Mementos 7-5 wechselt in beiden Runden in dem Moment, in dem der Führende z 168 passiert (Runde 2 trotz eines Nachzüglers 150 zurück), genau ein Schritt je Runde (1 → 2 → 3). Gegenprobe Digital Dimension 7-1 mit Patch: wartet weiter auf den Letzten (+0x94 bei 10,4 s, Wechsel bei 16,0 s).

- **P5R in spiele.py** (13.12., Sicherung `spiele_vor_p5r.py`): Eintrag `p5r` (PC, Steam, Ordner `_p5r`). erkennen(): Spielordner mit `CPK/BASE.CPK` und `P5R.exe`. Fassung: buildid aus `steamapps/appmanifest_1687950.acf` (zwei Ebenen über dem Spielordner), geprüft 15515071. Abweichung oder fehlendes Manifest ergibt nur eine Warnung; entscheidend ist die SHA-1-Prüfung in `p5r.py einlesen`. einlesen(): `p5r.py einlesen <quelle>`, danach der Bibliothekskatalog.
- **Bauweg-Prüfung über alle 16** (13.12. abends, `work/rezept_import/bauweg_alle.sh`, Log `bauweg_alle.log`, Unterschiede mit `bauweg_diff.py`): Alle 16 Import-Strecken bauen über `bauen(name, ziel)` in einen fremden Ordner, der Streckenordner bleibt jedes Mal unberührt. Bitgleich (level.bin, level.json, route.json): DK, Mushroom Bridge, Rainbow, Hyrule, Termina, City Escape, Rooftop, Gerudo, Windfall, Toad's. Abweichend wegen Inhaltsstand, nicht wegen des Aufrufs: Dino und Bianco (Neubau offen), Stadt in den Wolken (B5-Punkte, der Bau setzt Auto-Rampen/-Objekte neu), Sand Hill und Pilzschlucht (nur Auto-Rampen in route.json; Pilzschlucht dazu level.json-Bereiche), Delfino (nur level.json-Materialien, Nutzerstrecke).
- **P5R Ende-zu-Ende** (13.12.): `spiele.py einlesen <P5R-Ordner>` = 1/2 `p5r.py einlesen`, 2/2 `build_mementos.py --bibliothek`, danach Katalog; 427 s in eine leere Bibliothek (`strecken/_p5r` vorher weggesichert, danach byte-gleich zurück, Katalog neu). Ergebnis 114 Dateien, 113 bitgleich mit dem bisherigen Stand, `index.json` anders. Nicht mehr erzeugt werden die alten Teile `mementos_f090_*/f091_*`, `schatten_kurz` und 38 ungenutzte Texturen in `mementos_kurs_*/tex` (in keiner level.json genannt).

- **nachschritte.json doppelt** (13.12., Meldung Mementos-Karte): build_mkdd/build_set2/build_set3 rufen kein `bake()` auf und setzten die Liste nie zurück. Jeder Neubau hängte `add_editor_models`/`sky_png` erneut an (Mementos 20×, viele Set-2/3-Strecken 9–10× sky_png). Jetzt `rezept.neu(out)` direkt nach `write_level_np`. Probe Sand Hill: genau 1× add_editor_models + 1× sky_png, level.bin unverändert. Sicherung `work/umbenennung_sicherung/nachschritte_doppelt_1213`. Bestehende Dateien in den Streckenordnern werden erst beim nächsten Neubau sauber.
- **export_original mit Ziel** (13.12., Meldung BOOST-Karte, Sicherungen `export_original_vor_ziel.py`, `build_original_kopie_vor_ziel.py`): `export_original.export(src, archive, stage, ziel=None)` schreibt die Archive nach `ziel` (Standard weiter work/us/stages). `build_original_kopie.bauen` reicht `ziel` jetzt auch bei geänderten Kopien durch (vorher schrieb eine geänderte Kopie fest nach work/us/stages). Probe: Testkopie Metal City (Schienen geändert) → 1/1M/1V im Zielordner, work/us/stages unberührt. Falle: `kollision_kopie.ebene` druckt `os.path.relpath(…, ROOT)` und bricht ab, wenn der Testordner auf einem anderen Laufwerk liegt; Testordner deshalb auf E: anlegen.
- **Neubau 13.12. abends** (Sicherungen `work/umbenennung_sicherung/neubau_1213_*`, CPU-Vergleich `work/neubau_1213/cpu.log` gegen `cpu_alt.log`, je 2 Runden):
  - Dino Dino Jungle 4-4 neu gebaut und übernommen: neu 156 s, keine Fehler (alt 157 s, keine Fehler). Nur P48 −6 und Objekthöhen. Der Bauweg ist jetzt bitgleich.
  - Mushroom Gorge 4-5 nicht übernommen: Der Neubau fährt schlechter (182 s, 4 Abstürze, 3 unter dem Boden; alt 161 s, 1/1). Offen bleibt der Kollisionsboden, der heute anders entsteht als am 09.12.
  - Stadt in den Wolken 6-5 übernommen und wieder zurückgelegt: Der Neubau senkt P49–52 um bis zu 900 Routen-Einheiten (≈ 50 Riders) und nimmt die B5-Anhebung an P47 zurück. Ein zweiter Bau weicht erneut ab, es gibt also keinen festen Punkt: `boden_unverkleinert` schützt den Korridor mit den Höhen der letzten route.json (`y_schutz`), und die neuen Höhen entstehen aus diesem Korridor. Erst lösen, dann neu bauen.
- **Stadt in den Wolken, Versuch „Editor-Höhen behalten“** (13.12., verworfen, Datei `build_set3_eigene_hoehen_verworfen.py`): Bei `eigen("points")` überschreibt build_set3 die Höhen trotzdem aus `fahrprofil`/`runden` (Zeile ~886). Werden stattdessen die Editor-Höhen behalten, erreicht der Bau sofort einen festen Punkt, aber: Wolken kommt im CPU-Lauf nicht ins Ziel (14× weit weg, 11 Abstürze), und City Escape (auch `eigen`) ist nicht mehr bitgleich. Die Linienhöhen müssen also zur gebauten Geometrie passen. Den Fixpunkt nicht über die Höhen erzwingen, sondern über `y_schutz` (Korridor mit festen Höhen statt der jeweils letzten). Prüfskript `work/rezept_import/fixpunkt.py`.
- **Fortschritt beim ISO-Bau** (13.12., Laptop-Befund 5, Sicherungen `build_overclocked_vor_fortschritt.py`, `minimap_vor_fortschritt.py`): `build_overclocked.py` meldet nummerierte Schritte über `fortschritt.Schritte`, z. B. „ISO bauen – Schritt 3/7 (28 %): Strecken exportieren …“. Die Schritte sind Minikarten, Banner und Musik, Strecken exportieren, Spielcode, Videos, Menü, ISO schreiben bzw. „Dateien in den Schnellordner“, mit `--hd` als 8. Schritt HD-Texturen. Am Ende steht „ISO bauen – fertig (100 %)“. In langen Schritten kommt alle 15 s „… <Schritt> läuft noch (2:30 min)“. Innerhalb der Schritte zählen „Strecken exportieren: 5 / 24 Plätze (20 %) · noch etwa … · jetzt 3-4 Delfino“ und „Minikarten: n / 24 Plätze“ mit (bei `--hd` jede Zeile, sonst höchstens alle 3 s). Die Ausgaben „built …“, „schnell …“ und „Bauzeit: …“ sind unverändert. Geprüft mit einem Trockenlauf aller drei Arten (ISO, `--schnell`, `--hd`), bei dem jeder schwere Schritt durch einen Platzhalter ersetzt war, sowie mit `minimap.build()` ohne HD. Kein echter ISO-Bau.

- **P5R aus der Xbox-App / dem Microsoft Store** (13.12., Sicherung `spiele_vor_p5r_xbox.py`): `spiele._p5r_ordner()` erkennt den Spielordner (P5R.exe + CPK/BASE.CPK), auch eine Ebene höher (`…\XboxGames\Persona 5 Royal` → `Content`). Hinweis und Plattform („PC, Steam/Xbox-App“) sind DE/EN ergänzt. Ohne Steam-Manifest kommt nur ein Hinweis. Probe mit `P5R_LIB=<Testordner>` aus `D:\XboxGames\Persona 5 Royal`: 45 Dateien geprüft, 113 Bibliotheksdateien, davon 112 bitgleich mit `strecken/_p5r`, nur `index.json` anders.

- **Brückenband ohne Keilspalten** (13.12. abends, `tools/build_mkdd.py` `bruecken_band`, Sicherung `build_mkdd_vor_bandkeile.py`): Das unsichtbare Band über Strecken ohne Boden bekam je Abschnitt eine eigene Querrichtung. An der Außenseite von Kurven klafften dadurch Keilspalten bis 5 Einheiten. Die Fahrer kamen nach der Turbulenz (0x10 → 7) 0,5–2,5 unter dem Boden an und fielen hindurch. Das war die Ursache der „Risse“ und des „Durchsinkens nach Turbulenz“ bei Mushroom Gorge P92–P119. Jetzt gilt die Querrichtung je Punkt (Mittel der beiden Nachbarabschnitte), benachbarte Abschnitte teilen sich die Kante. Gorge-Bodenproben ohne Boden bei P92–P120: 255 von 4592 → 0. CPU Gorge 2 Runden: 158 s und 154 s ohne Absturz (vorher 160–187 s mit 1–4 Abstürzen). Das Band nutzen DK (6 Punkte), Gorge (32), Rainbow (2) und Toad's (9). Gorge und Toad's sind neu gebaut und übernommen (Sicherungen `pilzschlucht_vor_band_1213`, `toads_fabrik_vor_band_1213`), Bauweg bitgleich. DK und Rainbow sind bis nach dem Release zurückgestellt und deshalb gerade nicht bitgleich zum Bauweg. Verworfen (nur auf Kopien): Kurslinie anheben, Auffangboden unter dem Boden (`work/b3_rest/auffangboden.py`), Kantenwände.
- **Gorge-Neubau stabil** (13.12.): Der Bau setzte automatische Rampen und Objekte jedes Mal neu (Flugrampe P40 rückte um ~3). `route.auto_stempel` ramps/objects = „eigen“, seitdem gleicher Neubau. Sicherung `pilzschlucht_vor_neubau_1213`.
- **Zaun-Wände quer zur Straße** (13.12., `build_mkdd.zaun_waende`, Sicherung `build_mkdd_vor_zaun_quer.py`): Toad's P78: Die senkrechte Fläche einer Bodenstufe (oben 21,5, unten 16) wurde zur Zaunwand von 3 unter bis 5 über ihr, quer über die ganze Straße; die Fahrer hingen daran. Jetzt fallen Flächen weg, die quer zur Fahrtrichtung (|cos| < 0,5) innerhalb von 0,8 × Halbbreite neben der Linie stehen. Betrifft Bridge (180 Dreiecke weniger), Dino (396), Toad's (140), Gorge (310). CPU-Vergleich über 3 Runden läuft, übernommen wird nur, was mindestens gleich gut fährt.
- **CPU und Grind-Schienen** (13.12., Toxic-Frage): In 316 CPU-Läufen seit dem 09.12. grindete die CPU (Zustand 0x12) nur auf Kopien von Metal City, nur Speed-Typen (Jet, Amy), auf keiner eigenen Strecke. In den Originalen (Stufen 1, 2, 3, 5 gelesen) führt zu jeder Schiene ein eigener Abzweig der KI-Linie 0xDC über den Schienenanfang und an der Schiene entlang. Seine Segmente haben Typ 1 im oberen Wort der Flags (0x10000, auf der Schiene 0x10001/0x10004/0x10104); 0x2xxxx und 0x4xxxx sind andere Abzweigarten. Unser Export schreibt nur die Hauptlinie (Flags 0x80). Vermutet: Ein Typ-1-Abzweig über den Schienenanfang ist die Bedingung. Noch nicht einzeln probiert (KI_ABZWEIGE vom 12.12. mischte Flug-/Abkürzungs-/Pfadfahrt-Abzweige).
- **Toxic: Kurvenschneiden** (13.12.): Mittlerer Versatz zur Kurveninnenseite gegenüber der Kurslinie: 09.12. vormittags +9 (Kurslinie als KI-Linie), seit 09.12. abends +3,8 … +5,4, unverändert bis 13.12. (Originallinien liegen 3–7 innen). `build_ai_line` ist seit 10.12. vormittags gleich, alles Spätere ist Schalter (aus).
- **Toxic: Neubau löscht Editor-Ränder** (13.12. 17:00): „Neu bauen“ ruft `build_toxic.py`, das `route.json` ohne Editor-Schutz neu schreibt. Dabei gingen die Randpunkte des Nutzers verloren (P88–90 ol/kl, P189–194 kl/ol). Die Korridorwand faltete bei P193/194 quer über die Straße, im CPU-Lauf (3 Runden) kreisten alle 8 Fahrer dort. Vorlage zum Zurückholen: `.versionen/20261213-164354_route.json`. Entscheidung beim Nutzer (Nutzerstrecke).
- **TITLE_G.SFD unverändert** (13.12., Nutzer: „Da die ISO größer sein darf, müssen wir das doch nicht kürzen oder?“, Sicherung `build_overclocked_vor_title_original.py`): `VIDEOS["TITLE_G.SFD"] = ("original",)`, `build_videos` nimmt `extracted_us/files/TITLE_G.SFD` direkt. Der ISO-Bau ruft weder ffmpeg noch `sfd.shrink` auf (geprüft mit Attrappe). Die übrigen Videos bleiben Platzhalter aus `sfd.stub` (ohne ffmpeg).
- **cpu_testlauf legt Testfahrten in strecken/<ordner>/testfahrten ab**, auch bei Proben auf Kopien (Ordnername). Bei Nutzerstrecken die Probefahrt danach herausnehmen (Toxic 13.12. → `work/umbenennung_sicherung/toxic_probe_testfahrt_1213`).

- **Baukasten-Bauskripte schützen route.json** (13.12., `tools/editor_schutz.py` `baukasten_vorher`/`baukasten_nachher`, Aufruf in `design_tracks.write_track` und vor dem `json.dump` von build_data/moonlit/mystic/oasis/sega/storm/sunset_neu/toxic, Sicherungen `work/umbenennung_sicherung/baukasten_schutz_1213/`): Eine vorhandene route.json gewinnt beim „Neu bauen“. Neu geschrieben werden nur Skriptwerte (`scale`, `units`, `entwurf`, `ramp_kickers`, `uv_scroll`) und neue Schlüssel. Absichtlich neu erzeugen: `auto_stempel[feld] = "neu"` oder `BAU_NEU=feld,feld`. Vor jedem Bau eine Kopie nach `work/bau_sicherung/<ordner>/`. Geprüft mit Toxic-Daten (17:00 + 16:43 → 16:43) und build_mystic (Editor-Änderungen bleiben, level.bin mit/ohne Schutz gleich).
- **Update-Punkt nach dem Release: CPU auf Grind-Schienen** (Nutzer 13.12.: „Erst nach dem Release, das ist kein Fehler.“): je Schiene ein Typ-1-Abzweig in der KI-Linie 0xDC (siehe „CPU und Grind-Schienen“).

- **Tankstelle in enger Kurve fängt CPU** (13.12., Toxic P88): Eine Tankstelle (0x82A) innen in einer Haarnadel, 16 neben der Linie, hielt in allen 10 CPU-Läufen seit 09.12. je einen Fahrer bis zu 100 s fest (Zustand 0, Position steht, keine Wand). Tankstellen nur an Geraden setzen; build_toxic legt sie bei 12/45/70 % der Runde ohne Kurvenprüfung (Update-Punkt). Toxic selbst: Lösung liegt beim Nutzer (Objekt verschieben/löschen).

- **Zaun-Stufenregel nur gezielt** (13.12., `build_mkdd.zaun_waende(stufen=)`, route-Feld `zaun_stufen`, in `editor_schutz.BEHALTEN`): Eine senkrechte Fläche quer zur Straße mit Boden auf Höhe ihrer Oberkante auf der einen und ihrer Unterkante auf der anderen Seite ist eine Stufe, keine Zaunwand. Allgemein angewandt änderte das 4 Release-Strecken, und 2×3 CPU-Runden je Fassung zeigten mehr Streuung als Wirkung (Gorge P26 neue Hänger). Darum nur an Kurspunkten aus `zaun_stufen`; gesetzt nur bei Toad's [78, 79] (6 Dreiecke weg, P78-Hänger weg).

- **Windfall abwärts ohne Treppenfläche** (13.12.): `glatt` nur [[8,9]] (aufwärts). Über der abwärts führenden Treppe [13,14] schwebte die Fläche oben 1–2 über der steileren Original-Kollision, Fahrer rollten darunter und fielen durch (Stufen darunter entfernt). Weicher Einlauf am Flächenanfang probiert: schlechter, verworfen. Ohne Fläche P110–125 in 0/2 Läufen.
- **Mushroom Bridge: `rampen_aus` und `kollision_weg`** (13.12., `set2_extras.ausstatten(rampen_aus=)`, `build_mkdd`, beide in `editor_schutz.BEHALTEN`): `rampen_aus: ["trick2"]` lässt eine automatische Rampe weg (trick2 bei P91 lag in einer langen Kurve, Landung außerhalb des Zauns, Sackgasse P99 in 9/9 Läufen → 0/4). `kollision_weg: [{"punkte": [[x,z],…], "unten", "oben" (Level-Einheiten), "nur_oben", "waende_weg"}]` entfernt Quell-Kollisionsdreiecke mit allen Ecken im Umriss; `nur_oben` nur Lagen > 0,6 über dem Boden darunter, `waende_weg` die fertigen Wände im Umriss. P66–71: unsichtbarer hohler Kasten (Lagen +1,2/+4, Seitenwände) → 0/2. Gleiche Doppelböden noch bei P5–17, P30–66, P114, P142 (P49/50 gelegentlich). Fehlerraten je Stelle: `python work/b3_rest/fehlerrate.py <ordner> [ab]`.

- **CPU-Fehlerstellen Dino, Gorge, Toad's, Bridge** (13.12., je 3–4 Läufe zu 3 Runden danach): Dino P125–137: Rinne zwischen oberer und unterer Fahrbahn der Haarnadel, CPU fiel hinein und kam nicht heraus → Ostwand der Rinne weg (`kollision_weg` mit `nur_waende`: nur fertige Wände, keine Quellkollision), Rinne wird zum Ausgang. Eine Wand an der Rinnenmündung half nur teilweise, eine zweite an der Westkante verschlimmerte (CPU klebte daran). Gorge P44: Zaun innen in der Kurve 35 rechts, CPU-Band (max(wl,wr)=84) reichte darüber → `wr` bei P38–48 auf Zaunabstand −3 (Punkte gelten dann als Editor-Arbeit). Schmaler bei P49–51 schob die CPU nach links in den bekannten Absturz P52–54 → dort alte Breite. Gorge P26: Querwände aus der Zaun-Erkennung (Stufenkanten `mk_hasi` links der Straße) → `kollision_weg` mit `waende_weg` und neuem `normale: [x,z]` (nur Wände mit dieser Ausrichtung ±30°, Längsgeländer bleiben). Toad's P92–95: `trick2` schießt auf eine obere Ebene 17 über der Straße → `rampen_aus`. Bridge P49/50: zweiter Streifen +1/+4 links P29–50 → zweiter `kollision_weg`-Eintrag (Höhenbereich muss das Gefälle 122→77 abdecken).

### 10.39a Original-Rampen/Panels, Himmel-Stufe, Toxic-Tankstelle, Bridge-Mittelstreifen (Strecken-Karte, 13.12. abends)

- **Original-Rampen (gesichert):** `import_quelle.json` `"original": ["panels","rampen"]`, `"sky_stage": n` (build_import reicht durch). `build_mkdd.original_teile` liest die KCL-Flags (Typ `&0x1F`: 0x07 Boost-Rampe, Bit 0x2000 trickbar → Rampe; 0x06 → Boost-Panel). `orig_rampen_fertig`: Kicker = letzte 12 Einheiten vor der Absprungkante, `"original": true` → kein sichtbarer Keil (`export_seaside.rampen_keile` überspringt, `set2_extras` misst nicht nach). Panels werden nach `schutz.abschliessen` angehängt und neu gestempelt (sonst würde `objects` beim nächsten Bau „eigen“).
- **Auslösen (gesichert, CPU-Messung):** Zustand 7 = nur Fall von der Kante, **8 = FF-Rampensprung**, **9 = BF-Rampensprung**. Kicker bündig auf der Schräge (height 0, lift 0,15 oder 1,0) löst nur teilweise oder gar nicht aus; mit unsichtbarem Keil height 2,5 Toad's orig1 58/62, orig2 69/69. Die trickbare Fläche Toad's P113–116 löst nicht aus (Boden geht eben weiter). Werkzeug `work/b3_rest/rampen_sprung.py`.
- **Himmel:** build_mkdd setzt `route.sky_stage` aus import_quelle, `sky_png` nutzt diese Stufe. Toad's (Region 3 = Egg Factory ohne Himmel → rot) hat jetzt Stufe 2 (Taghimmel).
- **Toxic-Tankstelle:** Es wurde nur `route.json` geändert (Objekt 130 nach P84,5). `rezept.abspielen` allein lässt die nachschritte weg; für Objekt-Verschiebungen ist kein Neubau nötig.
- **Bridge-Mittelstreifen (gesichert):** Der „hohle Kasten“ P70 und der Streifen P29–50 sind der sichtbare Randstein-Mittelstreifen (mk_mh_akakame_brock, 1,3–2 hoch, Wände seitl −6/−11). `kollision_weg` mit `waende_weg` machte ihn durchfahrbar (Nutzer: „NPC fahren durch Zäune“). Versuche: Wände 9 hoch mit geschlossenen Lücken → Hänger P70/71; Bordwände 1,4 → überfahrbar; 3 hoch mit Kappen → Hänger P65/66 4/4; 2,5 ohne Kappen → P66 1/4, P17 2/4; wl schmal → Hänger P64 bzw. P58/59, weil links eine eigene Fahrspur liegt. Entscheidung offen.
- Neue Felder in kollision_weg: `nur_waende`, `normale` [x,z].

- **Nachtrag 13./14.12. (gesichert):** Bridge v4 + zweite unsichtbare Wand P5–19 übernommen (Boost-Fahrer rutschten bei +0,3 durch die Originalwand). Toad's: `optik_aus_kollision` macht Kollisionsböden ohne Optik (MKWii-Fließbänder 0x15, Pressen 0x0C) sichtbar, übernommen. `himmel_kuppel` (Kuppel als Teil der Map) hilft in Region 3 nicht: der Nebel färbt alles Ferne braun, nur nahe Kuppelteile sind blau. Unsichtbare Wände halten keine Fahrer in der Luft (Fanghilfe orig4 gescheitert); orig4 bleibt ohne Auslösung.

### 10.39 HD-Kästchen und Editor-Ebene „Auto-Wände“ (BOOST-Karte, 13.12.)
- **HD-Kästchen**: Unter Bauen & Extras → Patchen & Testen steht „HD-Texturen für Dolphin erzeugen“ (Standard aus, Hinweis DE/EN: nur Dolphin, ~40 min mehr je Bau). Der Zustand liegt in `boost/config.json` als `hd_texturen`, gesetzt über `POST /api/hd {an}`. `start_job` hängt bei `build_us`, `build_future`, `schnell_us` und `schnell_future` `--hd` an und schreibt „+ HD“ in den Auftragstitel. Andere Aufträge bleiben unverändert.
- **Editor-Reiter „┃ Auto-Wände“** (Strecken-Editor, Ebene `autowaende` unter ◧ Ebenen):
  - zeichnet `route.auto_waende` als senkrechte Fläche von a nach b, Höhe `oben` × Maßstab: orange = Zaun, gelb = Absturzkante, grau gestrichelt = aus, violett gepunktet = Hinweis im Korridor (wird nie gebaut).
  - Ein Klick auf die Wand (Fuß- oder Oberkante, 10 px) schaltet `aus` um und markiert die Strecke als geändert (Speichern, Strg+Z). Die Maus hebt die Wand hervor und zeigt Zustand, Art und Kurspunkt. Hinweise lassen sich nicht umschalten.
  - Der Knopf „Neu vorschlagen“ speichert zuerst und startet dann den Auftrag `auto_waende` (`tools/kollision_luecken.py --setzen <ordner>`). Danach wird die Strecke neu geladen. Abgeschaltete Wände bleiben aus.
  - Hyrule und Termina lehnt das Werkzeug ab. Der Editor zeigt dann „für diese Strecke noch gesperrt …“. Für Originalstrecken und ohne BOOST ist der Knopf aus.
  - Wirkung erst nach „Neu bauen“, weil der Export die Wände anhängt.
- Geprüft an einer Kopie von Dino Dino Jungle: 27 an / 15 Hinweise angezeigt, Klick aus/an, ausgeschaltete Wand nach „Neu vorschlagen“ weiter aus, EN-Texte, Hyrule-Sperre, unbekannte Strecke → Fehler. Die Kopie und die Einstellungen sind zurückgesetzt.
- Auffällig bei der Probe: `--setzen` auf der Kopie (`test_autowaende_dino`) lieferte 12 statt 27 Vorschläge (0 Zaun). Ursache (Strecken-Karte): Das Werkzeug zählte die schon exportierten Auto-Wände in spielkollision.bin als vorhandene Wand. Behoben mit `_ohne_auto_waende`. Neue route-Felder `ki_linie` und `zaeune_entfernen` speichert der Editor unverändert mit, ebenso die Bauanleitung; er lässt nur Schlüssel mit „_“ am Anfang weg.
- **Fortschritt bei „ROM umwandeln“** (Laptop-Test, Durchgang 1): `tools/import_riders.py` meldet „Strecke n/16: Name …“ und die Teilschritte Spieldateien, Modelle, Gelände/Texturen, Kurslinie/Objekte/Schienen, Himmel und Vorschaubild, alles mit flush. Hier dauert eine Strecke ~2 s und das Vorschaubild ~2,4 s; auf dem Laptop ist es deutlich langsamer. Andere Aufrufer (`build_original_kopie`, `dc_sa1`) zeigen „Strecke: Name …“.

### 10.40 Projekt nie in OneDrive & Co. (BOOST-Karte, Laptop-Test 13.12.)
- Anlass: Die BOOST.exe wurde direkt im OneDrive-Ordner gestartet. BOOST nahm ihn als Projekt und schrieb die entpackte ISO dorthin. Danach wären noch ~16 GB Bibliothek dazugekommen.
- **`boost/cloud_ordner.py`** (neu):
  - `pruefen(pfad)` erkennt:
    - OneDrive über die Umgebungsvariablen `OneDrive`, `OneDriveConsumer` und `OneDriveCommercial` sowie jeden Pfadteil mit „onedrive“,
    - Dropbox über `~\Dropbox`, `info.json` unter APPDATA/LOCALAPPDATA und den Pfadteil „Dropbox“,
    - Google Drive über die Pfadteile „Google Drive“, „My Drive“, „Meine Ablage“ und den Laufwerksnamen „Google Drive“,
    - iCloud über `~\iCloudDrive` und „iCloud Drive“.
  - Den lokalen Projektordner merkt sich BOOST je PC in `%LOCALAPPDATA%\BOOST\projektordner.txt`. Ein gemerkter Cloud-Pfad wird verworfen.
  - Wählt man einen vollen fremden Ordner (z. B. Dokumente), legt BOOST darin den Unterordner „BOOST Riders“ an.
- **exe** (`exe_entry.py`): Liegt die exe in einem Cloud-Ordner, nimmt sie den gemerkten lokalen Ordner. Sonst öffnet sie einen Dialog (DE/EN, rot):
  - Text: „hier entstehen Spieldaten, die nicht synchronisiert oder weitergegeben werden dürfen“, dazu ggf. „Ordner von einem früheren Start … bitte löschen“.
  - Feld mit dem Standard `%USERPROFILE%\BOOST Riders`.
  - Knöpfe „Hier anlegen“, „Anderen Ordner wählen …“ (ein Cloud-Ordner wird abgelehnt) und „Beenden“ (es wird nichts geschrieben).
  - Im Cloud-Ordner weiterarbeiten geht nicht, wie von der Hauptsitzung vorgeschlagen.
  - Der Code wird in den lokalen Ordner entpackt, nicht neben die exe. Die Umgebungsvariable `BOOST_PROJEKT` gibt den Ordner an boost.py und an jeden Auftrag (`--run`) weiter.
- **boost.py**:
  - Als exe gilt `ROOT = BOOST_PROJEKT`.
  - `CLOUD = cloud_ordner.pruefen(ROOT)`; /api/status liefert `cloud`.
  - index.html zeigt dann eine rote Leiste (DE/EN), die zum Verschieben auffordert.
  - Der Auftrag `convert` („ROM umwandeln“) wird in dem Fall mit DE/EN-Meldung abgelehnt (das trifft z. B. den Start über Python).
- build_exe: `--paths boost`, versteckte Importe `cloud_ordner` und `tkinter.messagebox`. repo_sync.FILES: `boost/cloud_ordner.py`.
- Geprüft:
  - Erkennung an echten und Beispielpfaden.
  - exe-Start simuliert (frozen, gefälschter OneDrive-Ordner, eigener code.zip, Server-Start abgefangen):
    - Dialog kommt, Cloud-Wahl wird abgelehnt, entpackt wird in den lokalen Ordner, im Cloud-Ordner entsteht nichts;
    - zweiter Start ohne Dialog;
    - ein Auftrag übernimmt `BOOST_PROJEKT`;
    - „Beenden“ schreibt nichts.
  - Dialogbild bei 150 % Skalierung (dafür DPI-bewusst).
  - Leiste im Test-BOOST.
- Nachtrag (Probe-exe der Community-Karte, 13.12.): Erster Start, zweiter Start und Start außerhalb der Cloud bestanden. Ein `--run` von Hand aus dem Cloud-Ordner wechselt jetzt in den lokalen Projektordner (`os.chdir(ROOT)`), damit relative Ausgabepfade nicht in der Cloud landen. Ein anderes Arbeitsverzeichnis bleibt unverändert.
- Nicht im Lauf geprüft: die Ablehnung von `convert` (der Test hätte sonst eine echte Umwandlung gestartet) und eine echt gebaute exe (die baut die Community-Karte).

### 10.41 Fenster zu und zweiter Start aus anderem Ordner (BOOST-Karte, Laptop-Test 13.12.)
- Laptop-Fall:
  - BOOST lief aus dem OneDrive-Ordner. Das Fenster wurde geschlossen; wahrscheinlich lief da noch „ROM umwandeln“, und dann beendet sich der Server erst nach dem Auftrag.
  - Der Start aus dem Desktop-Ordner fand den Port 8766 belegt und landete in `_alten_abloesen`. Bei laufendem Auftrag öffnete er nur das Fenster des alten Servers.
  - Den Hinweis dazu zeigte `_hinweis` in einem Daemon-Thread. Der verschwand, als der kurze Start endete, und war deshalb nie zu sehen.
  - Der Projektordner wurde gar nicht verglichen.
- **Neu in boost.py**:
  - `_alten_abloesen` vergleicht `status.project` mit dem eigenen ROOT.
    - Anderer Ordner: blockierende Ja/Nein-Frage (DE/EN, oben) „BOOST läuft bereits aus einem anderen Ordner: … Dort beenden und BOOST hier starten?“, bei laufendem Auftrag mit „das wird abgebrochen“.
    - Ja: alten Server beenden und den Port übernehmen. Klappt das nicht, kommt ein Hinweis „im Task-Manager beenden“ und dieser Start endet; er öffnet nie das alte Fenster.
    - Nein: dieser Start endet ohne Wirkung.
    - Gleicher Ordner mit Auftrag: blockierender Hinweis, dann öffnet sich sein Fenster wie bisher.
    - Gleicher Ordner, älterer Code: ohne Frage ablösen wie bisher.
  - **Fenster geschlossen bei laufendem Auftrag**: Ja/Nein-Frage „Ja = Auftrag abbrechen und BOOST beenden, Nein = fertig laufen lassen, danach endet BOOST“. Ohne Auftrag endet BOOST wie bisher nach 3 s. Der Test-BOOST (`--kein-fenster`) fragt nie.
  - **Aufträge wirklich abbrechen**: `PROCS[jid]` hält den Prozess, `auftraege_abbrechen()` beendet ihn per `taskkill /T /F` mit allen Kindern (Zustand „abgebrochen“). `/api/quit` („Beenden“, und beim Ablösen) bricht so ab. Vorher liefen Kindprozesse nach `os._exit` weiter, obwohl der Knopf „Laufende Aufträge werden abgebrochen“ sagt.
- Geprüft in einem Python-Lauf mit Schein-Server (eigene Ports 8791–8794, Fragen abgefangen): Nein → Ende, Ja mit Auftrag → übernommen, gleicher Ordner mit Auftrag → Hinweis ohne Frage, älterer Code → abgelöst; Warte-Auftrag mit Kindprozess → beide beendet; Fenster zu Ja → abgebrochen und beendet, Nein → läuft fertig. Der Test-BOOST startet normal.
- Grenze: Ein BOOST aus Durchgang 1 kennt `auftraege_abbrechen` noch nicht. Wird es abgelöst, laufen seine Auftragsprozesse weiter. Für den Laptop deshalb einmal alle BOOST.exe im Task-Manager beenden. Die echte exe prüft die Community-Karte.

### 10.42 exe: Ausgabe ohne Konsole, halb gelöschter Ordner, Testport (BOOST-Karte, Laptop-Test 13.12.)
- Befund 3: Die Hauptsitzung hatte boost/ und tools/ eines laufenden BOOST in den Papierkorb gelegt. Danach scheiterte `--run` am fehlenden Skript, und die Fehlerbehandlung ebenfalls: `sys.stderr` ist in der Fenster-exe `None`. Ergebnis war der PyInstaller-Dialog „'NoneType' object has no attribute 'flush'“.
- **exe_entry.py**:
  - `_ausgabe_sichern()`: Fehlt stdout/stderr, gehen sie zeilengepuffert nach `%LOCALAPPDATA%\BOOST\boost_exe.log` (über 1 MB wird neu begonnen), notfalls nach os.devnull.
  - `code_auspacken(nur_fehlende)`: In einem von der exe entpackten Ordner (Marke `.aus_exe`) werden fehlende Code-Dateien aus boost/ und tools/ immer nachgepackt; Vorhandenes bleibt. Ein Update (älterer Stand) gibt es nur beim normalen Start, nie bei `--run`. Ein Entwicklerordner ohne Marke wird nie angefasst.
  - `--run` mit fehlendem Skript: Meldung DE/EN auf stderr mit Projektordner, Exit 2, kein Traceback.
  - Fehlt boost.py beim normalen Start: Meldung mit Ordner (DE/EN).
  - ROOT wird mit `abspath` vereinheitlicht. Vorher scheiterte das Entpacken stumm an der Pfadprüfung, wenn `BOOST_PROJEKT` mit „/“ kam.
- **boost.py**: `BOOST_TESTPORT=<port>` gilt auch ohne `--kein-fenster`. Proben mit Fenster und Ablösung fassen dann nur diesen Port an, nie 8766.
- Geprüft per Simulation (frozen, eigener code.zip, Meldungsfenster abgefangen):
  - Erststart entpackt alles.
  - Eine gelöschte Datei, dann tools/ ganz gelöscht → nachgepackt, Skript läuft.
  - Unbekanntes Skript → Exit 2 mit Meldung.
  - Ohne stdout/stderr → Traceback im Log, kein Dialog.
  - Eigene Änderung bleibt.
  - Älterer Stand: bei `--run` nur Fehlendes, beim Start Update.
  - Entwicklerordner unberührt.
- **Nachtrag: Port gehört genau einem BOOST** (Probe der Community-Karte): `http.server` setzt `allow_reuse_address`. Unter Windows erlaubt SO_REUSEADDR mehrere Prozesse auf demselben Port. Der zweite Start bekam deshalb nie OSError, `_alten_abloesen` lief nie, und Anfragen landeten zufällig bei einem der Server (wohl auch Laptop-Befund 4). Neu ist die Klasse `Server(ThreadingHTTPServer)` mit `allow_reuse_address = False` und `SO_EXCLUSIVEADDRUSE`, genutzt in `main` und `_abloesen`.
  - Geprüft: Zweiter Start → WinError 10048, auch neben einem alten BOOST ohne Exklusivbindung. Neustart direkt nach dem Beenden bindet sofort. Der Test-BOOST läuft.
- Nebenbefund: `/api/sammlung` (`collection`, `originals`) und die HD-Paketliste vertragen einen fehlenden Ordner `strecken/` bzw. Dolphin-Texturordner (frisch entpackte exe). Geprüft: 0 Strecken statt FileNotFoundError, echtes Projekt unverändert 25 + 16.
- BOOST_TESTPORT ist nicht im Lauf geprüft; die Community-Karte prüft ihn mit der Probe-exe.

### 10.43 Fortschritt und Lebenszeichen bei langen Aufträgen (BOOST-Karte, Laptop-Befunde 5 und 6, 13.12.)

Auf dem Laptop stand „ROM umwandeln“ Schritt 3/4 (Riders-Bibliothek) über zehn Minuten ohne eine Zeile da. Das sah aus wie ein Absturz.

- **`tools/fortschritt.py`** (neu, im Paket): `Zaehler(titel, gesamt, einheit)` schreibt höchstens alle 3 s eine Zeile wie `Bibliothek: 307 / 1593 Dateien (19 %) · noch etwa 8:45 min · P114M · 3822 Modelle, 2037 Texturen`, die 100-%-Zeile genau einmal, am Ende `fertig, … in …`. `mit_lebenszeichen(zeilen, prozess)` reicht die Zeilen eines Kindprozesses durch und meldet nach 15 s Stille `… läuft noch (2:30 min)`.
- **Eingebaut:** `boost/convert.py` (Entpacken in MB, Kindschritte mit Lebenszeichen), `tools/model_library.py riders` (Dateien, auch mitten in großen Archiven), `tools/import_riders.py` (Strecke n/16 mit Prozent), `tools/library_index.py` (Spiele), `tools/spiele.py` (Prüfsumme und Entpacken in MB, Archive, Kindschritte mit Lebenszeichen).
- **Gemessen:** Bibliothek der US-ROM auf dem Entwicklungs-PC rund 6–9 min für 1593 Dateien. Die Restzeit-Schätzung pendelt sich nach etwa 100 Dateien ein.
- **Auftragsliste in BOOST:** Neben jedem laufenden Auftrag steht `arbeitet · CPU 23 % · letzte Ausgabe vor 4 s`. Die CPU-Last zählt den ganzen Prozessbaum (convert → import_riders …) über die Windows-API (Toolhelp-Schnappschuss + `GetProcessTimes`, kein psutil nötig), alle 2 s, umgerechnet auf alle Kerne wie im Task-Manager. Ein voll ausgelasteter Kern auf einem 8-Kern-PC zeigt also etwa 12 %. Unter 1 % und über 60 s still heißt es „keine Rechenlast“.
- **Tote Aufträge:** Ist der Auftragsprozess beendet, aber ein Kind hält die Ausgabe offen, wird der Auftrag nach 10 s als „abgebrochen“ geführt statt endlos „läuft“.
- **Task-Manager „Apps“:** BOOST.exe erscheint dort nicht, weil es kein eigenes Fenster hat. Edge zählt als eigene App, weil Edge seine Fenster an den schon laufenden Edge-Prozess übergibt und nicht Kind von BOOST bleibt. Abhilfe wäre ein kleines eigenes BOOST-Fenster (siehe Vorschlag im Bericht); nicht umgesetzt.
- **Nachtrag (vor Durchgang 2):** Die CPU-Angabe heißt jetzt „CPU x % (aller Kerne)“. Endet ein Auftrag, der Strecken oder Plätze ändert (convert, original_*, kopie_*, bauanleitung_import, spiel_*, import, rebuild_*), lädt die Seite Streckenliste und Plätze von selbst neu, nach spiel_* auch die Spieleliste. Vorher zeigte ein schon offenes Fenster die Originale auf X-1/X-2 erst nach dem Neuladen der Seite.

### 10.44 Persona 5 Royal einlesen, Mementos als Bauweg (Mementos-Karte, 13.12.)

- **Einlesen** (`tools/p5r.py einlesen <P5R-Spielordner>`):
  - Kein fester Steam-Pfad mehr. `list`/`extract`/`import` nehmen den Ordner aus `P5R_DIR`.
  - Entpackt werden genau die 45 Dateien, die Mementos liest (`MEMENTOS_DATEIEN`, 628 MB). Ermittelt per Lesespur eines Probebaus.
  - Ziel ist `strecken/_p5r/roh/<CPK-Pfad>`. Jede Datei wird per SHA-1 gegen die Steam-Fassung buildid 15515071 geprüft.
  - Fehlt eine Datei oder ist sie anders: FEHLER-Zeilen und Exit 2. Schon vorhandene gleiche Dateien bleiben stehen.
  - Dauer: 2:48 min in einen leeren Ordner, danach ~1 s.
  - Gesichert: frisch entpackt = alter Rohordner, byte-gleich.
- **spiele.py** (Strecken-Karte): Eintrag „p5r“, erkennt CPK/BASE.CPK + P5R.exe. Eine abweichende buildid oder ein fehlendes Manifest gibt nur eine Warnung (Nutzer). Danach laufen `p5r.py einlesen` und `build_mementos.py --bibliothek`. Ende-zu-Ende 427 s bestanden.
- **Bibliothek** (`build_mementos.py --bibliothek`):
  - Baut aus `roh/` die Teile `mementos_kurs_{rot,gruen,lila}` (+`_kollision`) und `schatten_sym900`.
  - Die Bezugskollision (rot) wird jetzt vor den Gleisen geschrieben. Vorher brach der Bau mit leerer Bibliothek ab.
  - Probe aus leerer Bibliothek: 67 Dateien bitgleich.
- **Strecke** (`build_mementos.py [mementos] --ziel <ordner> [--eingaben <ordner>]`, `bauen()` wie `tools/bauweg.py`):
  - Liest nur `strecken/_p5r`, schreibt nur ins Ziel. `kurs_linie.json`/`kurs.json` sind Zwischenergebnisse im Streckenordner (früher `work/mementos`).
  - Fehlende Bibliotheksteile führen zum Abbruch mit Hinweis.
  - Zweimal ohne Eingaben gebaut: alle 78 Dateien gleich. level.bin 73e0dea2… und die drei Hüllen sind gleich dem Projektstand (gesichert).
- **Microsoft-Store-Fassung** (Hauptsitzung, 13.12., gesichert): `D:/XboxGames/Persona 5 Royal/Content` hat P5R.exe + CPK/BASE.CPK. BASE.CPK ist 512 B größer, es gibt kein appmanifest. `p5r.py einlesen` meldet 45/45 geprüft in 2:53 min, alle SHA-1 gleich mit Steam. Mementos lässt sich also auch aus der Store-Fassung bauen. Beim fehlenden Manifest warnt spiele.py nur.
- **Testbibliothek:** Umgebungsvariable `P5R_LIB` statt `strecken/_p5r`, für beide Werkzeuge.
- **Befund:** Ein Bau über `build_set3.bauen` mit vorhandener `nachschritte.json` hängt die Schritte erneut an (Mementos: 20×). An die Strecken-Karte gemeldet.
- **route.json** von Mementos hat jetzt die 6 Schatten und `model_swaps`. Vorher fehlten sie, der letzte Bau lief ohne Schatten.

### 10.45 Bauanleitungen für Spiel-Import-Strecken, VERSION 4 (BOOST-Karte, 13.12.)

Plan: Notizordner `plan_bauanleitung_import.md`. Bauweg der Strecken-Karte: 10.38 (`tools/bauweg.py`).

- **Arten:** `art` im Manifest. Baukasten-Strecken bleiben VERSION 3 ohne `art` (ältere BOOSTs lesen sie weiter). Neu ist `art: "import"` mit VERSION 4 und `bauweg: {"skript", "name"}`. Ältere BOOSTs lehnen VERSION 4 sauber ab („kennt nur bis 3“).
- **Feste Liste** `BAUWEGE`: build_mkdd, build_set2, build_set3, build_import, karte_aus_spiel, build_mementos. `bauweg_von(track)` findet das Skript selbst: Mementos, `import_quelle.json` → build_import, `spiel_quelle.json` → karte_aus_spiel, sonst der Eintrag mit diesem `ordner` in `KURSE`/`STRECKEN` (bei zwei Einträgen der erste, Rooftop = `rooftop`). Alle 17 Import-Strecken werden erkannt.
- **Eingaben** (`EINGABEN`, nur diese dürfen ins Rezept): route.json, verlauf.json, verlauf_linie.json, import_quelle.json, spiel_quelle.json. Der Probebau bekommt nur diese Dateien als Eingabe-Ordner, nicht den ganzen Streckenordner. So können keine Abkömmlinge von Spieldaten (level.bin, tex, sky.png) als eigene Datei durchrutschen.
- **Probebau zweimal** nach `strecken/_bauanleitung_probe1/<strecke>` und `…probe2/<strecke>`, also mit demselben Ordnernamen. Verglichen werden level.bin, level.json, sky.png und alle Dateien unter `tex/` und `spuren/` (PNG nach Pixeln): beide Probebauten miteinander und mit dem gespeicherten Stand. Weicht etwas ab, gibt es keine Bauanleitung, mit Grund („seit dem letzten Bau geändert, erst neu bauen“ bzw. „nicht gleichbleibend“). Dateien des Absenders, die der Bau nicht erzeugt, nennt das Protokoll nur als Hinweis.
- **route.json des Absenders gewinnt:** Schreibt der Bau sie anders (Mementos: Rundenwechsel, Schatten-Objekte), bekommt der Empfänger trotzdem die route.json des Absenders.
- **Lesezugriffe** (`_lesungen`):
  - Eingabe-Ordner → eigene Datei.
  - `strecken/_<spiel>/` und `strecken/original_*` → Verweis mit SHA-1. Die Originale entstehen beim Empfänger aus seiner eigenen ROM; `spiele.py` zählt sie zu Sonic Riders. Der Bau liest zum Beispiel die Schienentextur `original_01_metal_city/tex/st01_rail02.png`.
  - Zu jeder gelesenen `level.json` eines Bibliotheksteils kommt dessen `level.bin` als Verweis dazu. Grund: Teile wie `_p5r/schatten_sym900` werden erst beim ISO-Export eingesetzt.
  - ROM → ROM-Verweis.
  - Abbruch mit Pfad bei: dem echten Streckenordner, einer anderen eigenen Strecke, `work/` oder anderen Projektdateien. Ausgenommen sind `tools/`, `boost/` und Python-Dateien.
- **Empfänger:** Er baut mit seiner Bibliothek nach `strecken/_bauanleitung_probe_neu/<name>`, legt die route.json des Absenders darüber, vergleicht mit `ergebnis` und verschiebt nach `strecken/<name>`. Danach folgen Menübild, Menüplatz (nur wenn frei) und Musik wie bisher.
- **Status ohne Probebau:** `bauanleitung.status(track)` bzw. `GET /api/bauanleitung/status?track=` → ok, Art, Grund DE/EN. Die Streckenliste bekommt ihn je Strecke (`rezept` in /api/sammlung, alle 25 Strecken in 0,35 s). Ein Knopf, der nicht geht, ist ausgegraut und nennt den Grund als Tooltip. Bei Originalen steht „stammt aus dem Spiel selbst“, Kopien von Originalen folgen als Nächstes.
- **Abbruchgrund als Meldung:** Endet ein bauanleitung-Auftrag mit `ABBRUCH:`, zeigt BOOST die Zeile als Meldung.
- **Sammelexport:** Knopf „Alle Bauanleitungen speichern“ (Auftrag `bauanleitung_alle`, `bauanleitung.py alle <ordner>`). Er nimmt nur Strecken auf Menüplätzen und schreibt am Ende eine Liste mit ✔ gespeichert / ✘ nicht gespeichert und Grund.
- **Knopf „PC-Spielordner einlesen …“:** statt „Sonic X Shadow Generations einlesen“, für Shadow Generations und Persona 5 Royal; `spiele.erkennen` unterscheidet die beiden.
- **Geprüft:**
  - DK Mountain, Termina und Mementos sind zweimal bitgleich, die Streckenordner unberührt. Die Bauanleitungen sind 10–15 KB groß und enthalten nur route.json.
  - DK aus der Bauanleitung unter anderem Ordnernamen nachgebaut: level.bin, level.json, route.json und sky.png sind byte-gleich mit dem Original. Der Platz 1-4 war belegt und wurde nicht verändert.
  - Bianco bricht mit Grund ab (alter Stand), die Meldung erscheint.
- **Art „kopie“ (Kopie einer Originalstrecke):** Ins Rezept kommen nur route.json und basis.json. Probebau zweimal: Aussehen über `build_original_kopie.aussehen()` aus der eigenen Disc, dann `bauen(…, ziel)`. Verglichen werden die Archive n/nM/nV mit dem Bau aus dem ganzen Ordner des Absenders. `unveraendert: true`, wenn sie gleich den Original-Archiven sind (dann nur ein Verweis). Der Empfänger prüft basis.json gegen seine Disc. Geprüft: Splash Canyon, frisch aus dem Spiel angelegt, hin und zurück bitgleich.
- **Sperre:** Bei Kopien mit geänderten Objekten oder Schienen schreibt `export_original.export` fest nach `work/us/stages/<archiv>`. Das ist beim Test mit Metal City passiert, die Dateien sind gelöscht. Die Sperre bleibt als Schutz eingebaut: Ohne den Parameter `ziel` lehnt bauanleitung.py solche Kopien mit Grund ab. Seit 13.12. abends hat `export_original.export` den Parameter (Strecken-Karte). Geprüft: Metal City mit den Schienen des Nutzers, geändert, hin und zurück bitgleich, `work/us/stages` unberührt.
- **Originale als Kopien (Plan 9):** `bauanleitung.originale_als_kopien()` (Aufruf `bauanleitung.py kopien`) legt für jede Stufe 1–16 ohne Kopie einmal `kopie_<nn>_<name>` an, mit der route.json des Originalordners, also mit den Änderungen des Nutzers. Eine Stufe mit Kopie (basis.json „stufe“ oder route „basis_original“) bekommt keine. Es wird nichts überschrieben. Gibt es einen Ordner gleichen Namens ohne Basis, bekommt die Kopie den Zusatz `_2`. Halbe Ordner nach einem Fehler werden entfernt. Getestet in einem Testordner: 16 Kopien in 13 s, 104 MB, ein zweiter Lauf legt nichts an.
  - **Wann:** Als letzter Schritt von „ROM umwandeln“ (nur US, ganze ROM). Bei schon umgewandelten Projekten startet BOOST ihn als Auftrag 2 s nach dem Start, wenn Kopien fehlen (`kopien_fehlen()`, nur Ordnernamen). Nicht im Test-BOOST.
  - **Streckenliste:** Ein Original mit Kopie wird nicht mehr gezeigt, bearbeitet wird die Kopie. Originale ohne Kopie bleiben sichtbar. Platz 1/2 im Spiel bleibt das echte Original, bis der Nutzer eine Kopie dorthin zieht.
- **Alle Eingaben der Liste gehen mit:** Die Bauskripte kopieren ihre Eingaben mit `shutil.copytree`, das unter Windows ohne `open()` kopiert. Die Leseaufzeichnung sieht das nicht. Deshalb fehlten zuerst `spiel_quelle.json` (Windfall) und `import_quelle.json` (Toad's). Jetzt kommt jede vorhandene Datei aus `EINGABEN` ins Rezept. Dateien direkt in `strecken/` (z. B. `weitere_spiele.json`) zählen nicht als Streckendaten.
- **Nachbau geprüft** (Bauanleitung → anderer Ordnername → Vergleich): DK Mountain, Windfall, Toad's Factory und Mementos. level.bin, level.json, route.json, sky.png und die Mementos-Hüllen sind byte-gleich.
- **Sammelexport 13.12. abends** (24 Strecken auf Menüplätzen, in einen Testordner): 18 gehen, nämlich die 8 Baukasten-Strecken, DK, City Escape, Mushroom Bridge, Toad's, Hyrule, Sand Hill, Rainbow, Mementos, Termina und Windfall (nach der Korrektur). Nicht gespeichert, alles bei der Strecken-Karte:
  - Dino, Mushroom Gorge, Bianco, Stadt in den Wolken: Der Probebau weicht vom gespeicherten Stand ab, erst neu bauen.
  - Delfino: zwei Probebauten verschieden, der Bau ist nicht gleichbleibend.
  - Rooftop: liest noch `work/verlauf_vorschlaege/s3_rooftoprunde3d_verlauf_linie.json`, die Datei gehört in den Streckenordner.
- **Eigene Probeordner je Lauf:** `strecken/_bauanleitung_probe_<Prozessnummer>_…`. Im Sammelexport schwankte Delfino zwischen den zwei Probebauten. Wahrscheinlicher Grund: Ein zweiter Export lief gleichzeitig (Probe der Community-Karte), und mit den festen Ordnernamen räumte er die Probe weg. Einzeln laufen beide Delfino-Probebauten gleich, abweichend ist nur `level.json` (Materialliste) gegenüber dem gespeicherten Stand. Geprüft: Data Highway (Baukasten) und DK (Import) gleichzeitig, beide in Ordnung.
- **Schrittzeilen (Befund 5, Laptop):** Speichern und Laden zeigen nummerierte Schritte über `fortschritt.Schritte`, z. B. „Bauanleitung mk_dk_mountain – Schritt 2/4 (25 %): Probebau 2 von 2 …“ und „Bauanleitung laden: … – Schritt 2/3 (33 %): Strecke bauen …“. Dauert ein Schritt länger als 15 s, kommt alle 15 s „… Strecke bauen läuft noch (0:45 min)“ (`fortschritt.Lebenszeichen`, gleicher Prozess). Zeiten am PC: DK speichern 14 s, laden 4 s; Data Highway 12 s bzw. 4 s; Kopie 6 s.
- **Mehrfachimport (Laptop-Wunsch 13.12.):** In der Streckenliste lassen sich mehrere .boost wählen oder hineinziehen, über „Ordner laden …“ auch ein ganzer Ordner. Zuerst kommt eine Übersicht: je Datei Strecke, ob alle Spieldateien da sind, und ein Haken. Gibt es die Strecke schon, steht die Wahl standardmäßig auf „als <name>_2“; „vorhandene ersetzen“ nur bewusst. Liegt eine Musikbelegung.json dabei, wird sie per Haken mit übernommen (nur Verweise). Danach läuft ein einziger Auftrag `bauanleitung_import_mehrere` → `bauanleitung.py mehrere <liste.json>` (Liste in bauanleitungen/eingang) mit „Bauanleitung 3/8 (25 %): …“ und den Schrittzeilen. Am Ende steht im Kasten eine Zeile je Strecke: ✔ gleich wie beim Absender, ≈ gebaut mit Abweichung (welche), ✘ nicht geladen (Grund). Eine einzelne .boost geht weiter den alten Weg. Geprüft: DK, Windfall, Data Highway und eine kaputte Datei in einem Auftrag, 3 ✔ und 1 ✘ mit Grund.
- **Dialoge (Laptop-Befund 7):** „Neue Strecke“ hat ein ✕ oben rechts. Esc und ein Klick auf den dunklen Hintergrund schließen ihn, ein Klick ins Formular nicht. Er ist höchstens 90 % der Fensterhöhe groß und scrollt, sodass „Abbrechen“/„Anlegen“ immer erreichbar sind (geprüft bei 1366×560). Der Bauanleitungs-Kasten bekommt automatisch ein ✕ und schließt mit Esc. Die Kopie-Auswahl ist ein Kasten in der Karte mit „Abbrechen“, kein Dialog.
- **Menüplatz beim Mehrfachimport (Nutzerwunsch 13.12.):** In der Übersicht steht je Bauanleitung „kommt auf Platz 7-3“ oder „⚠ Platz 7-3 belegt (Data Highway) – nach dem Bauen selbst auf einen Platz ziehen“. Wird eine gleichnamige Strecke als `_2` gebaut, gilt ihr Platz als belegt; bei „vorhandene ersetzen“ nicht. Die Anzeige folgt der Auswahl (`platz_info` in boost.py: platz, belegt, selbe). `_platz_setzen` gibt jetzt das Ergebnis zurück, `importieren` liefert es als `platz`. In der Zusammenfassung steht „≈ <ordner>: … – Platz 1-4 belegt (DK Mountain), bitte selbst auf einen Platz ziehen“ mit dem Knopf „Platz wählen …“: Er öffnet „Aktive Strecken“ und filtert die Liste zum Hineinziehen auf diese Strecke. Kopfzeile: „Ergebnis: n gebaut, davon m mit Hinweis, k nicht geladen“.
- **Keine rohen Pfade (Laptop-Befund 8):** Gibt es in einem frischen Projekt noch keine `musik/musik.json`, zeigt die Musik-Karte „Noch keine Musik zugeordnet – im Musik-Editor festlegen“ statt `[Errno 2] …`. Fehlt nur titel.json, zählen die Plätze als ohne Titel, ohne Fehler. `send_json` schickt jede Meldung `error`/`error_en` durch `ohne_eigene_pfade`. Das erkennt jetzt auch die doppelte Backslash-Form aus Python-Fehlermeldungen (`'C:\\Users\\…'` → `'~\\…'`).
- **Herkunft der Lieder im Musik-Editor (Laptop-Wunsch 13.12.):** Unter „Alle N aus deinen Discs erzeugen“ steht, aus welchen Spielen die Lieder kommen, z. B. „Mario Kart: Double Dash!! (nicht eingelesen, im ROM-Ordner gefunden): 31 · Sonic Heroes: 12“. `/api/musik/finden` liefert dazu `eingelesen`: wahr, wenn ein Spiel mit dieser Disc-ID in der Bibliothek ist (`spiele.status()`) oder das Abbild beim Musik-Import gemerkt wurde. Geprüft am PC: MKDD (GM4P01) gefunden und eingelesen.
- **Lizenzen in der exe (Community 13.12.):** `build_exe.code_zip()` legt `LICENSE` und `THIRD-PARTY-NOTICES.md` aus `work/veroeffentlichung/repo` als `boost/lizenzen/LICENSE.txt` und `boost/lizenzen/THIRD-PARTY-NOTICES.md` ins code.zip; `exe_entry` entpackt nur boost/ und tools/. Der Link „Lizenzen“ in der Kopfzeile öffnet `/api/lizenzen`: beide Texte als reiner Text, im Entwicklerprojekt aus den Repo-Texten. Die Texte erzeugt die Community-Karte mit `notices_bauen.py`, bei geänderten Paketversionen neu laufen lassen.
- **Disc-Liste von Redump wird nicht mitgeliefert (Nutzer 13.12.):** Unter „Bibliothek“ steht der Zustand der Liste. Fehlt sie, gibt es einen Hinweis: wozu sie dient, was ohne sie passiert, den Link http://redump.org/downloads/ und den Knopf „Disc-Liste laden …“. Der Knopf nimmt das GameCube-Datfile als .zip oder .dat (XML) und schreibt `tools/gc_redump.json` über `spiele.redump_laden()`. Andere Listen (z. B. Wii) und kaputte Dateien werden mit Grund abgelehnt. `spiele.redump_status()`, in BOOST `redump_status()` in /api/status, Hochladen über POST /api/redump/laden.
  - **Ohne Liste heute:** `convert.py` lehnt die Riders-Disc ab, jetzt mit dem Hinweis. `spiele.erkennen` macht aus jeder GameCube-Disc `mod_<id>_<sha>`, beim Einlesen mit dem Hinweis. Das war der Stand vor Variante A.
  - **Variante A (vom Nutzer freigegeben 13.12.):** `spiele.EIGENE_DISCS` enthält die SHA-1 der Original-Discs der mitgelieferten Strecken, selbst gemessen und mit eigenen Namen. Das sind Riders US, Heroes, SA2B, Shadow, SADX, Sunshine, Double Dash, Wind Waker und Twilight Princess, alle europäische Fassungen außer Riders. `pruefung()` prüft zuerst diese Liste, danach die geladene Redump-Liste. Text nach dem Nutzer: „Für die mitgelieferten Strecken wird die Disc-Liste nicht benötigt, für Community-Strecken aus weiteren Spielen aber schon.“ Geprüft ohne Liste: Riders US → riders, Heroes → heroes (_heroes), MKDD → mkdd, Sunshine/TP richtig; Riders DX, Double Dash Extended und Mario Eclipse bleiben Mods. Luigi's Mansion ist ohne Liste eine Mod, mit Liste `gc_glmp01`.
  - Geprüft: nachgebautes Datfile als zip/dat → 2019 Einträge, gleich der bisherigen Liste; Wii-Datfile und kaputte Datei abgelehnt; Anzeige vorhanden/fehlt; die echte Liste blieb unverändert.
- **Kleines BOOST-Fenster (Laptop-Befund 6 Teil 2, freigegeben 13.12.):** `kleines_fenster()` in boost.py ist ein tkinter-Fenster „BOOST“ mit BOOST-Symbol, „BOOST läuft · Oberfläche öffnen · Beenden“. Es startet minimiert in einem eigenen Faden und steht damit in der Taskleiste und im Task-Manager unter „Apps“. Die Größe ergibt sich aus dem Inhalt, weil feste 300×120 px bei 150 % Skalierung den Text abschnitten. Schließen oder „Beenden“ ohne Auftrag beendet BOOST sofort. Mit laufendem Auftrag kommt eine Rückfrage: Ja bricht ab und beendet, Nein lässt alles weiterlaufen. Scheitert das Fenster, läuft BOOST weiter (Meldung im Protokoll). Bei `--kein-fenster` gibt es kein Fenster. Die Sprache meldet die Oberfläche beim Laden über POST /api/sprache, sie steht in config „sprache“, und das Fenster prüft sie jede Sekunde. Geprüft per Testskript mit Windows-API: gefunden, minimiert, kein Werkzeugfenster, Rückfrage Nein/Ja, ohne Auftrag sofort; ein zweites Tk in einem anderen Faden (wie bei den Dateidialogen) stört nicht; Bild DE/EN.
- **Nachbau-Prüfung versteckt (Nutzer 13.12.):** Test-Nachbauten unter Testnamen (`test_rel_*`) tauchten in der Streckenliste des Nutzers auf. Sie sind entfernt. Neu ist `bauanleitung.nachbau_pruefen(track)`, aufrufbar mit `bauanleitung.py nachbau <strecke> …`. Es speichert die Bauanleitung und baut sie in `strecken/_bauanleitung_probe_<pid>_nachbau` wieder auf. Ordner mit „_“ zeigt BOOST nicht an. `importieren(…, nur_pruefen=True)` setzt keinen Menüplatz und keine Musik. Verglichen werden level.bin, level.json, route.json, sky.png, die Mementos-Hüllen und basis.json; Namen in JSON werden zurückübersetzt. JSON-Dateien werden nach Inhalt verglichen, nicht nach Schreibweise: Bei Oasis stand „W\u00fcste“ statt „Wüste“, inhaltlich gleich. Danach wird alles gelöscht. Lauf 13.12. 17:05 über alle 16 Release-Strecken: 16/16 ✔ (Toxic nach Neubau, Gorge nach Neubau, Mementos mit den drei Hüllen). Nachbau byte-gleich bisher: DK, Windfall, Toad's, Mementos, Data Highway (alter Weg), Dino, Mushroom Bridge, Hyrule, Termina.
- **Baukasten-Editor zeigte Toxic schwarz (Nutzer 13.12.), drei Fehler, alle gesichert:** (1) Der Web-Baukasten kannte nur ausgeschnittene Level-Teile und Grundformen. Die Release-Strecken bestehen aber aus Teilen der Python-Bauwerkzeuge: „raw“ (<strecke>/*.npz) und „model“ (gf_* aus `_sa2b/models`). `ensurePiece` rief `loadLevel(undefined)` auf, das Laden brach ab („„undefined“ nicht gefunden“), die Ansicht blieb leer. Fix: GET `/api/baukasten/teil?strecke=&id=` liefert die Form über `baukasten.piece_parts` (u32 Kopflänge, JSON {n, mats, draws}, pos f32, uv f32, col u8), der Editor lädt sie per `serverPiece`. (2) Der Teile-Speicher wurde beim Streckenwechsel nicht geleert; gleiche Teilnamen (gelaende, deko) zeigten die Form der vorigen Strecke. Fix: `pieceGeo` wird in `loadTrack` geleert. (3) Die Materialnummer der Quell-Level wurde bei v*26 statt v*24+2n gelesen (Python: n*74). Dadurch war „Quelle“ eine graue Fläche ohne Texturen. Fix: richtige Stelle. „Backen“ ist für Strecken mit raw/model-Teilen gesperrt (Hinweis DE/EN), weil das Backen im Browser das von BOOST gebaute Level samt Bauschritten überschreiben würde. Geprüft im Test-BOOST: alle 8 Baukasten-Strecken laden ohne Fehler, jedes gesetzte Teil hat eine Form, Toxic 13 Teile / 84 gesetzt mit Texturen, Quelle Heroes s01 mit 45/46 Texturen. An den Strecken wurde nichts geschrieben.
- **Laptop-Befunde Durchgang 1 (13.12.):** (2) **Auftragsprotokolle als Dateien:** `%LOCALAPPDATA%\BOOST\auftraege\<JJJJ-MM-TT_hhmmss>_<auftrag>_<id>.log` (Test-BOOST: `auftraege_test`). Erste Zeile `# BOOST {json}` mit Auftrag, Titel, Zustand, Start/Ende, danach das Protokoll ohne eigene Pfade. Geschrieben beim Start, alle 30 s und am Ende; die neuesten 20 bleiben. Beim Start lädt BOOST sie in die Auftragsliste („vor dem Neustart“); ein Auftrag, der beim Beenden noch lief, heißt „unterbrochen“, seine Dauer reicht bis zum letzten Speichern. (3) **Beenden nachvollziehbar:** `ende_vermerken(grund)` schreibt „[Zeit] BOOST endet: <Grund>“ (in der exe ins boost_exe.log) und speichert alle Auftragsdateien – bei Selbstbeenden, „Beenden“ in der Oberfläche und im kleinen Fenster. (4) **Kleines Fenster hält BOOST am Leben:** Solange es offen ist, beendet sich BOOST nicht selbst (auch nicht, wenn das Browserfenster zu ist oder keine Seite sich meldet), nur über „Beenden“ oder das Schließen des kleinen Fensters. Geprüft per Testskript (Datei, Pfade verborgen, 20 behalten, Neuladen mit „unterbrochen“, neue Nummern ohne Überschneidung, Selbstbeenden mit/ohne Fenster) und im Test-BOOST (Kasten DE, Auftragsliste nach Neustart, 3365 s).
- **Prüfliste im Strecken-Editor zweisprachig (Community-Befund 13.12.):** Die 13 Meldungen in `runCheck` waren nur deutsch. Sie laufen jetzt über `E(de, en)`, Zahlen nach Sprache formatiert. Ebenso übersetzt: „Keine Probleme gefunden.“, „bei … (… lang)“ und die Testfahrt-Ereignisse in der Liste (`DRV_EV_EN`, `drvName`). Die Objekt-Warnung „einfrieren“ war schon zweisprachig. Nicht übersetzt sind Zusatzangaben aus dem CPU-Testlauf in Klammern (z. B. „4 s kaum bewegt“), sie kommen aus tools/cpu_testlauf.py. **Nach dem Release (kleiner Punkt):** diese Zusatzangaben in cpu_testlauf.py zweisprachig ausgeben (z. B. Kennung + Zahl liefern und im Editor übersetzen); vor dem Release bewusst nicht, Testfahrten zeichnet vor allem das Team selbst auf. Geprüft: Toxic auf Englisch im Test-BOOST, alle 13 Meldungen DE/EN per Prüfskript mit der echten Funktion.

**Nachtrag 14.12. – Prüfliste: Strecke zu weit vom Ursprung.** Die Weltenteil-Kästen stehen in der Datei als s16 und werden auf ±32 760 gekappt (Befund der Strecken-Karte an Windfall, z ≈ −50 000: Kamera nie in einem Kasten, Karte unsichtbar). runCheck im Strecken-Editor warnt deshalb, wenn die größte |x|/|z| der Level-Geometrie in Spieleinheiten (bbox / Maßstab) über 32 000 liegt. Text DE/EN: „Strecke liegt zu weit vom Ursprung (größte Koordinate …, Grenze 32.000) – Weltenteile werden im Spiel nicht gezeichnet“. Die Warnung schweigt bei `weltenteile.aus` und bei einer Zone „immer“, die das ganze Level abdeckt. Gemessen 14.12.: nur Windfall (50 724); alle anderen Release-Strecken liegen unter 8 000.

**Nachtrag 14.12. – Himmel & Nebel je Strecke (Strecken-Editor).** Nutzer: „Der Himmel soll immer in der Strecke und nicht auf dem Slot gespeichert sein.“ Unter ⚙ Einstellungen gibt es den Abschnitt „Himmel & Nebel“. Er gilt für alle Strecken, auch für die mit eigenem Bauskript.
- Himmel: „Standard des Platzes“ oder Stufe 1–16 (ohne 3 und 11, die haben keine Himmelsgruppe 0x82), mit Vorschaubild.
- Stimmung: Tag/Abend/Nacht/Sturm/Cyberspace.
- Häkchen „Nebel und Licht passend zum Himmel“, sonst Nebel und Licht einzeln.
- Hinweis auf Region-3-Plätzen: Dort zeichnet das Spiel keinen Himmel, Teil A folgt erst nach dem Release.

Geschrieben wird nur route.json: `sky_stage` + `sky_replace: true`, `sky` (Stimmung, Tag = Feld weg; bei Baukasten-Strecken zusätzlich `einstellungen.himmel`), `nebel_stufe`, `licht_stufe`, dazu die Marke `himmel_eigen: true`. „Standard“ entfernt die Felder. Der Export liest sie direkt, für das Spiel ist also kein Neubau nötig. Dass die Bauskripte die Felder bei `himmel_eigen` unverändert lassen, regelt editor_schutz (Strecken-Karte).
Vorschau: GET /api/himmel_bild?stufe=n&stimmung=… liefert das Himmelsbild der Stufe als PNG. Es ist dasselbe Bild wie sky.png, kommt aber aus dem Speicher und zeichnet keinen Bauschritt auf (sky_png.sky_png ist ein Rezeptschritt).

**Nachtrag 14.12. – Häkchen „Ende offen“ je Grindschiene (Strecken-Editor, Nutzer: „3 ja“).** Im Schienen-Werkzeug hat jede Schiene in der Detailansicht ein Häkchen „Ende offen“. In der Übersicht steht dann „· Ende offen“. Es schreibt `route.schienen_enden_offen` als sortierte Liste der Schienennummern (0-basiert, Reihenfolge von `route.rails` = `route.rail_paths`). Eine leere Liste entfernt das Feld. War der Wert `true` (alle), wird er beim Abwählen in die Liste aller übrigen umgewandelt. Beim Löschen einer Schiene rücken die Nummern dahinter nach. Wirkung: `tools/export_seaside.schienen_enden` öffnet die unsichtbare Korridorwand am Schienenende (Strecken-Karte). Das Feld steht in `editor_schutz.BEHALTEN`, Neu bauen behält es also. Sicherung `work/umbenennung_sicherung/*_vor_ende_offen.*`.

**Nachtrag 14.12. – Zaun am Streckenrand (Strecken-Editor, Nutzer: „2 ja“).** Unter ⚙ Einstellungen gibt es den Abschnitt „Zaun am Streckenrand“ für alle Strecken: Häkchen „Zaun an beiden Rändern“, Auswahl der Textur, Höhe und Vorschau. Er schreibt `route.zaun_rand` = {`textur`, `hoehe` (Riders), `kachel_rel`, optional `bild`}. Die Auswahl hat zwei Gruppen:
- „Texturen dieser Strecke“ (tex/, Zaun-/fence-Namen zuerst) → nur `textur`
- „Zäune anderer Strecken“ (alle tex/*zaun*|*fence* anderer Ordner) → `bild` = Pfad ab Projektordner, `textur` = Dateiname. So übersteht der Zaun Neubauten, die tex/ erneuern (export_seaside._rampen_bild liest `bild`).

`kachel_rel` ist das Seitenverhältnis des Bildes. Bei gleichem Bild bleibt ein vorhandener Wert. Abwählen entfernt das Feld. Fehlt eine eigene Textur in tex/, zeigt der Abschnitt einen Hinweis. Wirkung: tools/export_seaside.zaun_rand baut den Zaun an wl/wr (nur Optik). editor_schutz.BEHALTEN enthält zaun_rand. Sicherung `work/umbenennung_sicherung/*_vor_zaun_rand.*`.

**Nachtrag 14.12. – Lattenzaun aus eigener Holztextur.** Die Hauptkarte will, dass jede Strecke nur ihre eigene Quelle braucht. Darum hat die Auswahl im Abschnitt „Zaun am Streckenrand“ eine dritte Gruppe: „Lattenzaun aus einer Textur dieser Strecke“, Holznamen zuerst. Sie schreibt `zaun_rand` = {`textur`: "z_latten", `latten_aus`: <Textur aus tex/>, `hoehe`, `kachel_rel`}. Der Export rechnet daraus das Zaunbild: zwei Bretter und ein Pfosten, dazwischen durchsichtig (tools/export_seaside.latten_bild). Vorschau: GET /api/latten_bild?strecke=&textur= (boost.py latten_bild, nur lesen). Sicherung `*_vor_latten.*`.

**Nachtrag 14.12. – Import warnt vor Zäunen aus fremden Strecken.** Hauptkarte: Der Editor bietet Zäune anderer Strecken an, also muss der Import diese Abhängigkeit melden. `bauanleitung.fremde_strecken(datei, mitgebracht)` liest `strecke/route.json` der Bauanleitung. Zeigt `zaun_rand.bild` auf `strecken/<x>/…` und fehlt das beim Empfänger, wird gewarnt (`fremde_text`, DE/EN). Strecken aus demselben Mehrfach-Import zählen als vorhanden.
- Anzeige in der Prüfliste beim Laden einer Bauanleitung: `/api/bauanleitung/hochladen` → `fremde_strecken` / `fremde_texte`.
- In der Übersicht bei mehreren Bauanleitungen: „Zaun braucht die Strecke …“.
- Im Import-Protokoll steht eine Zeile „HINWEIS: …“.

Die Warnung ändert keine Daten und bricht nichts ab: Der Export lässt einen Zaun ohne Bild weg (Strecken-Karte). Sicherung `*_vor_zaunwarnung.*`.

**Nachtrag 14.12. – Hinweis „Schnellordner veraltet“ (Nutzer: „Ja, bitte einbauen.“).** Anlass: Windfall lud im Spiel unter dem Namen „DK Mountain“, weil seit dem Platztausch kein ganzer Schnellwechsel gelaufen war.

`boost.schnell_stand()` (in `/api/status` als `schnell`) vergleicht je Schnellordner (us/future) den letzten ganzen Schnellwechsel mit drei Quellen. Als Zeitpunkt dient `work/schnell/<base>/sys/boot.bin`: `schnellwechsel.apply` schreibt die Datei bei jedem Lauf neu (Spielkennung). Andere Dateien kopiert es nur bei geändertem Inhalt, und ein Einzeltest erneuert nur ein Stufenarchiv. Die drei Quellen:
- `strecken/zielplaetze.json`
- `musik/musik.json`
- die `menu_preview.png` der Strecken auf einem Platz

Ist eine Quelle neuer, zeigt „Aktive Strecken“ unter den Schnellwechsel-Knöpfen (`#schnellAlt`, `renderSchnellAlt`) DE/EN: „⚠ Schnellordner US veraltet (Stand …): Platzbelegung, Musik, Menübilder seitdem geändert – … Bitte ⚡ Schnellwechsel US.“ Es ist nur eine Anzeige. BOOST startet nichts selbst, weil das Test-Dolphin laufen könnte. Ein noch nie gebauter Schnellordner zeigt keinen Hinweis. Sicherung `*_vor_schnell_veraltet.*`.

**Nachtrag 14.12. – Kandidat 8 (Nutzer: „Ja, Kandidat 8 so bauen.“).**
- **Verbund in Bauanleitungen** (Referenzbau D2: Windfall „fehlt 2“): karte_aus_spiel baut aus mehreren Optikteilen eines Orts einen `<ort>_verbund`. Lag er beim Export schon in der Bibliothek, wurde er gelesen und als Spieldatei gelistet; seine Einzelteile prüft das Skript nur per `exists()`, sie fehlten in der Liste. Der Empfänger hat den Verbund nie.
  Lösung in `exportieren_import`: `_verbund_beiseite()` legt alle `_*/*_verbund` für die Probebauten in einen versteckten Ordner, sodass Probebau 1 sie selbst baut und die Einzelteile liest. Was Probebau 1 schrieb, zählt bei Probebau 2 nicht als Bedarf. `_verbund_zurueck()` vergleicht den neu gebauten Verbund mit dem Original (sonst Abbruch) und legt das Original zurück. Windfall: 47 Spieldateien + ROM = 48, gleich der Handfassung.
- **Ausgabepuffer der exe:** PyInstaller ignoriert PYTHONUNBUFFERED. `exe_entry.py` stellt im `--run`-Zweig stdout/stderr auf `line_buffering`, sonst blieb das Protokoll beim Spiel-Einlesen minutenlang „…“.
- **Mario Kart Wii neu eingelesen** (kcl_kmp liest seit 14.12. „einst“): 573 s, Gorge und Toad's danach bitgleich, alte Fassung in `work/umbenennung_sicherung/_wii_rmcp01_vor_neu_1412`.
- **Mehrere Exporte in einem Prozess** listen zu wenig: Spieldateien, die ein früherer Export schon in einen Zwischenspeicher eines Bauskripts geladen hat (z. B. `texmap.json`), liest der spätere nicht mehr. Bei K8 ist deshalb jede Bauanleitung in einem eigenen Prozess exportiert. Offen nach D2: `bauanleitung.alle` (Knopf „alle speichern“) genauso je Strecke in einem eigenen Prozess.
- **Leerprobe:** `work/leerprobe/<strecke>` – Code, Kopie des entpackten Riders-ROMs, nur die gelisteten Bibliotheksdateien; Import mit `bauanleitung.py import`. Grenze: Dateien, die das Einlesen erzeugt und die Bauskripte nur per `exists()`/`listdir` finden (Mementos-Kollisionen aus `build_mementos --bibliothek`), fehlen dort. Das ist kein Fehler der Bauanleitung.

**Nachtrag 15.12. – Kandidat 9 (Startsignal der Hauptsitzung, Nutzer: „Ja, gib ihr das Startsignal.“).**
- **Versionsnummer an einer Stelle:**
  - Die Nummer steht in boost/version.py (VERSION = "1.0.0").
  - Daraus lesen: der Kopf der Oberfläche („v1.0.0“), /api/status „version“, iso_fingerabdruck „boost_version“, das Bauanleitungs-Manifest „erstellt_mit“ („BOOST 1.0.0“) und die Windows-Versionsressource von BOOST.exe (build_exe.versions_datei, --version-file).
  - Die exe heißt weiter BOOST.exe.
- **Datei-Dialoge nativ (Befund 7):**
  - Statt tkinter laufen die Dialoge über boost/dialoge.py (GetOpenFileNameW / SHBrowseForFolderW). Besitzer ist das Fenster im Vordergrund, also die BOOST-Seite im Browser. Der Dialog öffnet sich davor und nicht mehr hinter Edge in der Taskleistengruppe des kleinen Fensters.
  - Betroffen: ROM wählen, Spiel einlesen (Datei/Ordner), Musik-Spieleordner, 3D-Modelle (Mehrfachauswahl), externe Werkzeuge.
  - Außerhalb von Windows oder bei Fehler greift der alte tkinter-Dialog.
  - Per Skript geprüft: Besitzer = Vordergrundfenster, Einzel- und Mehrfachauswahl, Abbruch, Ordnerdialog.
- **Alle Bauanleitungen speichern:** bauanleitung.alle startet jede Strecke in einem eigenen Prozess (`bauanleitung.py export1 <strecke> <ziel>`; der Grund kommt als Zeile „ABBRUCH: …“). Damit gibt es den Cache-Fehler aus Kandidat 8 nicht mehr.
- **Banner-Autor:** In „Bauen & Extras“ gibt es das Feld „Autor im Disc-Banner“. Es schreibt config „banner_maker“ (höchstens 31 Zeichen, Latin-1, leer = „BOOST“) über /api/banner_autor. build_overclocked liest den Wert wie bisher.
- **Beschreibung im Kursmenü:**
  - Jede eigene Strecke hat in der Streckenliste ein Feld. Es schreibt route.json „beschreibung“ über /api/beschreibung, die alte Fassung kommt nach .versionen.
  - Der Text gehört zur Strecke, wandert mit jedem Platz und kommt mit Bauanleitungen mit, weil route.json ganz drinsteckt.
  - Vorläufige Regel bis zum Patch der Strecken-Karte: ASCII, höchstens 120 Zeichen.
  - Der Strecken-Editor übernimmt beim Speichern immer den Text vom Datenträger.
  - Offen bei der Strecken-Karte: „beschreibung“ in editor_schutz.BEHALTEN, damit Neubauten mit Bauskript ihn nicht verlieren.
- **Strecken-Editor, Kollisionsansicht:**
  - 0x11 = Fliegerampe (grün), 9 = Optionale Sprungfläche (rosa). Die Namen waren vertauscht (GameCube-Test 15.12.).
  - Den Typ einer Ebene liest der Editor aus ihren Dreiecken. Ältere Kopien nennen die Typ-9-Ebene „kol_fliegerampe“.
- **Original-Fliegerampen in Kopien:** Zusammenhängende Dreiecke vom Typ 0x11 gelten als eine Rampe (Splash Canyon 2, Green Cave 1, Metal City 1). Sie stehen in der Rampenliste als „O1 · Fliegerampe (Original)“ (nur Anzeige, Klick = hinsehen) und werden in der Ansicht umrandet und beschriftet.
- **Hochrampen (BF) in der Vorschau gewölbt** (Viertelkreis: flach am Anfang, steil vorn). Nur Editor; die Optik im Export macht die Strecken-Karte.
- **Weltenteile:**
  - Leere grenzen/zonen zählen beim Vergleich nicht mehr. Ein Klick zeigt nicht mehr „Einstellungen geändert“.
  - Die Bereichscodes des Baus werden auch genommen, wenn der Export Dreiecke anhängt: die ersten ntri; bei Toxic sind es 57 604 Codes für 57 586 Dreiecke.
  - Schreibt der Export künftig „dreieck_bereich_quelle“ (Codes in level.bin-Reihenfolge, 255 = entfernt), nimmt der Editor dieses Feld zuerst, denn entfernte Dreiecke verschieben sonst die Reihenfolge.
  - Die Zonenliste ist einklappbar und ab 20 Zonen anfangs zu.
- **Kleinigkeit:** Kommentar boost.py („repr() form with doubled backslashes“), damit paket_pruefen keinen festen Pfad mehr meldet.

### 10.46 Mementos nach dem GameCube-Test: Wirbel, Grabsteine, Knochen, Schweben (Mementos-Karte, 15.12.)

Auftrag des Nutzers: „Die Wirbel raus, außer der vor dem Farbwechsel, die Grabsteine bei gelb und Lila und die Knochen nur bei Lila.“ Alles in `tools/build_mementos.py`, offline geprüft (Draufsicht, Nahansicht, Bodenvergleich). Der Spieltest steht noch aus.
- **Wirbel** = hochgewundene Schienen (Gleis-Textur, nicht flach).
  - Gesichert per Seitenansicht: In F091/F093/209 heißen sie オブジェクト02/03, in F094/209 senro08, オブジェクト04 und シェイプ01. Die F094-Wirbel standen in jeder lila Geraden; das war der „zusätzliche Wirbel in Runde 3“.
  - Bisher kamen die Wirbel auch in die Stichgänge.
  - Jetzt: kein Wirbel in Kacheln und Stichgängen, nur an `PORTAL_ZELLE`, also vor dem Farbwechsel.
- **Knochen** = aufrechte Rippen `obj_bone_base*` (nur F094, Kacheln 230/241) mit eigenem Budget `RIPPEN_ZIEL` 6000.
  - Grund: Im Gesamtbudget blieben von 12 600 Dreiecken nur 156.
  - Die bisherigen „Knochenbögen“ (`_bogen`) waren die シェイプ01-Wirbel und entfallen.
- **Grabsteine** = `tomb_cage35` aus F094/209 (Textur f092_tomb01, 9 Käfige à ~516 Dreiecke), nur in Grün/Gelb und Lila.
  - Verteilung: jede zweite Gerade 209, je Seite ein Käfig. Budget `GRAB_ZIEL` 5200, die Käfige bleiben dabei ganz.
  - Lila: P5R-Lage am Rand (|x| 590–810). Grün: um 90° gedreht längs an die Wandschräge (|x| 645, +95 cm), denn F093 steigt ab |x| 600 an.
  - Reine Optik ohne Kollision. Die Spielkollision endet bei |x| 600, die Käfige liegen also hinter oder an der Kollisionswand.
- **Schweben (Ursache gesichert):** Der allgemeine Streckenbau (`build_set2.fahrprofil`) überbrückt Senken bis `SENKE_MAX` (140 Riders) flach mit einem Band.
  - In der Kreuzung 241 (Zelle 4,4, 2,5 m tiefe Senke) entstand so eine unsichtbare Brücke, denn die Hauptkarte wird beim Rundenwechsel nicht gezeichnet.
  - Gemessen lag die Kollision in allen Runden bis 254 cm über dem sichtbaren Boden, auf 115 von 160 Proben.
  - Fix: `strecke_bauen` setzt `s2.SENKE_MAX = 0` nur während des eigenen Baus; build_set2 selbst bleibt unverändert.
  - Probebau: „Rampen/Brücken: 0“. Die Routenpunkte folgen der Senke (−583 statt −332), und der Boden in Zelle 4,4 stimmt in allen Runden.
- **„Falsche Kollision in Runde 1/2“:** Die Kollision kommt für alle Runden aus F091 (rot). Prüfung „Spielkollision ohne sichtbare Fläche ≤ 1 m“:
  - Außer der Brücke gibt es keine Knochen- oder Sheriruth-Kollision.
  - Übrig sind in Grün an der Kreuzung Wand-Ecken etwa 2,5 m neben der sichtbaren grünen Wand (vermutet harmlos, abseits der Fahrlinie) sowie Wandstücke 4 m über dem Boden.
- **Budgets:** Grün 35 200, Lila 43 000, Rot 30 000 Dreiecke je Hülle. Wie sich Lila auf die Bildrate auswirkt, ist ungeprüft.
- **Gefunden:** Ein Neubau über build_set3 schreibt `beschreibung` nicht in route.json zurück. In BOOST gilt die route.json des Absenders.

- **Ergänzung 15.12. (Format von der Strecken-Karte):**
  - **Rampenart „Optionale Sprungfläche“ (A3)** im Strecken-Editor: `ramps[]` mit `"type": "OPT"` und `"form"` „kante“ oder „rampe“, Maße wie im Export (export_seaside OPT_KANTE / OPT_RAMPE).
    - Kante: halbe Breite 15, Länge 5, flach, 0,1 über dem Boden; nur Kollision, im Editor als flache rosa Fläche gezeichnet.
    - Kleine Rampe: halbe Breite 10, Länge 10, Höhe 2,9, als Keil gezeichnet.
    - Beide Formen sind unter „Art“ wählbar, dazu Typ „OPT“ in der Typenliste. Der Editor rechnet keine Flugbahnen und hat keine Landeprüfung. Die Liste zeigt „Stunt möglich, kein Pflichtsprung“.
    - `fly: true` bleibt die Fliegerampe (0x11).
  - **Beschreibung:**
    - Regel aus tools/patches_us.py: ASCII; ab 40 Zeichen bricht das Spiel in eine zweite Zeile um, mehr als zwei Zeilen gibt es nicht; leer = kein Hilfekasten.
    - BOOST zählt im Feld mit („57/80“, über 80 rot); die harte Grenze bleibt bei 120.
    - Z. Termina Field hat 86 Zeichen.
  - **Dash-Ringe** im Editor haben schon par [200, 1, 0] als Standard, wie die Strecken-Karte verlangt.

**Nachtrag 15.12. – Rampen neigen (Editor):** Rampenfelder „Neigung“ und „quer“ in Grad, gespeichert als `neigung` / `quer` = tan(Grad) (Anstieg je Einheit längs bzw. nach rechts, Seite +1). Beim ersten Setzen wird `lift` ausdrücklich geschrieben (mit `neigung` im Eintrag sinkt der Export-Standard von 0,4 auf 0,15), dazu `neigung_fest: true` (Neubau soll sie nicht überschreiben). Knopf „Boden folgen“ misst mit der Editor-Kollision längs bei 0/¼/½/¾/1 der Länge (je Schritt nur ±4 um den vorigen Boden, eine Klippe zieht nicht mit) und quer an Vorder- und Hinterkante (Ränder, sonst ½ oder ¼ der Breite) und setzt `p.y`, `neigung`, `quer`, `lift` (0,15, Kante 0,1). **Spiel:** Die Neigung ändert die Flugbahn nicht (feste Kicker-Tabellen), nur den Absprungpunkt. **Absprung = Oberkante:** In 1023 Testfahrt-Absprüngen (FF/BF) beginnt der Rampenzustand 8/9 zwischen 0,8 und 1,16 der Rampenlänge; die Editor-Vorschau nutzt dafür `STRECKE.rampStart` (strecke.js, Streckenkarte 15.12.); `quer` exportiert export_seaside.

### 10.47 Mementos: Wirbel-Kollision raus, mehr Grabsteine (Mementos-Karte, 15.12. abends)

Anlass: Video vom 15.12. (Schnellwechsel, Eggman). Der Nutzer berichtete, er sei in jeder Runde an denselben Stellen abgehoben oder gegen unsichtbare Wände geprallt.
- **Ursache (gesichert):** Die P5R-Kachel F091_209 hat zwei Kollisionsknoten: `atari_floor` (flach) und `atari_rail`.
  - `atari_rail` ist die Kollision der Wirbel-Schienen: 180 Dreiecke, |x| ≤ 600, z −1600..0, steigt von 0 auf 2,8 m.
  - build_mementos übernahm alle `atari*`-Knoten. Seit 10.46 fehlt die Wirbel-Optik, die Kollision war aber noch da.
  - Folge in allen neun 209-Zellen und in jeder Runde: 2–4 m neben der Mitte bogenförmige, unsichtbare Rampen bis 2,3 m mit senkrechtem Abbruch.
  - Videostelle 0:37,7/1:39,7 in Zelle (1,5) und die erhöhten Bodenstücke an den Fliegerampen fly0 (6,1) und fly1 (0,4) gehören dazu.
- **Fix:** `KOLL_WEG = ("atari_rail",)` gilt in `thema_bauen` (Kollision und Optik) und in `boden_gitter` (Höhenangleich Grün/Lila). Auch am Portal hat der Wirbel keine Kollision; der Rundenwechsel braucht keine, er nutzt die Typ-12-Tore aus route.rundenwechsel.zone.
- **Ergebnis:**
  - Rote Kollision 15 678 → 14 058 Dreiecke, in der Strecke 16 042 → 14 422, im Export Boden 10 875 → 9 255. Die Wände (8 186) sind unverändert; die Breite bleibt auf Rot abgestimmt (Nutzer).
  - Längsprüfung auf fünf Linien (0, ±2 m, ±4 m) gegen die rote Optik: über 40 cm Abweichung vorher ~400 Proben, nachher nur noch die beiden Fliegerampenkeile.
  - Übrig sind Stufen von 16–22 cm an Kachelnähten 4 m neben der Mitte (vermutet harmlos).
- **Grabsteine neu:** Vorher waren es 10 Käfige je Runde, 2 m hoch, dunkel beleuchtet, teils abgeschnitten. Der Nutzer sah keinen.
  - Jetzt `grab_meshes`: nur die Grabplatte des Käfigs `tomb_cage35`, 60 Dreiecke, ×1,5 (1,9 × 3 m), voll hell.
  - Aufstellung: alle 8 m abwechselnd links/rechts bei 6,1 m neben der Mitte, auf dem flachen Boden der Runde.
  - Ohne Portal-Zelle, Kreuzungen und Stellen ohne Boden. Ergebnis: Grün 83, Lila 85 Platten. Die Original-Käfige sind raus.
- **Korrektur zur Annahme „Runde 3 ist Runde 1 umgefärbt“ (gesichert, Rohdaten):** Rot = F091, Grün = F093, Lila = F094 sind eigene Modelle auf demselben Kachelplan.
  - Gerade 210: F091 eckig, Wand ±7 m; F094 ovale Röhre ±10 m. Auch die P5R-eigene F094-Kollision endet bei ±5–6 m.
  - Mit einer Kollision für alle Runden hat Lila deshalb etwas Luft nach außen (vom Nutzer so gewollt).
- **Leitbild Mementos (Nutzer, 15.12.):** Die Runden werden stufenweise bedrohlicher.
  - Runde 1 (rot): noch U-Bahn-Stil, keine Grabsteine.
  - Runde 2 (grün/gelb): Grabsteine kommen dazu.
  - Runde 3 (lila): Knochen aus der Strecke, die Welt ist total verzerrt.
  - Sinngemäß: Je tiefer man ins kollektive Unterbewusstsein reist, desto gruseliger wird es. Neue Deko für Mementos folgt dieser Steigerung, Rot bleibt also bewusst schlicht.

### 10.48 Digital Dimension: Spielbares je Runde (Kollision, Objekte, Schienen, KI) – Analyse 15.12.

Nur gesicherte Fakten: Code im PAL-REL gelesen (`tools/plfsym.py`) und DD-Daten (`extracted_us/files/7`) gemessen, nicht live geprüft. Skripte: `work/dd_runden/`. Plan und Vermutungen: Notiz `plan-rundenwechsel-dd-1512.md` im Notizordner.

**Ein Zähler steuert alles:** Die Spur `gsStObj+0x90` (siehe 10.28) gilt für Optik, Kollision, Objekte, Schienen und KI. Sie ist **global**, nicht je Fahrer.

**DD-Spurabschnitt:** x 218–436, z 165–225, Bahnen bei z 175/195/215. Je Spur liegen dort Power-Brücke, Fliegerampe und Grindschiene an anderen Bahnen:

| Spur | Brücke | Fliegerampe | Schiene |
|---|---|---|---|
| 1 | z 195 | z 175 | z ≈ 216 |
| 2 | z 175 | z 215 | z ≈ 200 |
| 3 | z 215 | z 195 | z ≈ 175 |

**Kollision je Spur:** `PlayerLandColiReAction_Ground` (PAL 0x8085FD80, Sprungtabelle `@7339`, Typ = Spieler+0x6C0).
- Ist `Spur-1 == Typ-Basis`, wirkt die Fläche wie der Basistyp. Sonst `LandColliReaction_ThroughGround` (PAL 0x8085B7A4): man fällt durch.
  - 39–41 → Typ 0 Fahrbahn
  - 42–44 → Typ 1 Wand
  - 45–47 → Typ 0x11 Fliegerampe (sonst `LandColliReaction_ThroughKicker`)
  - 50–52 → Typ 31 Power-Hindernis
- Dieselben Vergleiche stehen in den Routinen `_Air`, `_Trick`, `_Turbulence` und in ThroughKicker. Die Wandroutinen prüfen keine Spur.
- **Korrektur** zur früheren Angabe „39–41 wirkt als Wand außer auf der aktiven Spur“: 39–41 ist **Boden nur in Spur n**.
- `SetColliPowerFlag` (PAL 0x80846CE0) zählt die Untertypen von 31 und 50–52 als Power-Nummern.
- DD-Daten (0x71 Datei 0): 39/40/41 je 2 Dreiecke (Brückenfläche), 42–44 je 88, 45–47 je 8, 50–52 je 3 Netze mit den Untertypen 3/12/21, 6/15/24 und 9/18/27.

**Objekte je Spur:** `InitObj` schreibt Layout-par[2] (+0x2C) als Ganzzahl in ein Spurfeld; 0 = immer.
- Dash-Panel 0x83E (+0x44), Dash-Ring 0x848 (+0x50), Pit 0x82A/0x82B (+0x48): Ist die Spur ungleich, ist die Kollision aus (colli+0x88 Bit 0); bei passender Spur kommt sie wieder.
- Typ-Tor 0x802 (+0x18): Variante = (par[2] − Spur) mod 3.
- DD-Power-Blöcke 0x823: par[0] = Power-Nummer der Fläche 50–52 (gleicher Untertyp).

**Schienen:** Die 0xCA-Gruppen werden ohne Stufenprüfung nach `gpsPath_Skill[n]` geladen (`SetArchiveBinary`, PAL 0x808423DC). DD hat 3 Sätze zu je 6 Pfaden, davon ist 1 die Spurschiene.

**Optik:** Karte 1 (erste 0x6C) hat ihre Wurzel bei z 61,4.
- Knoten 1 = Brücke, Knoten 2 = Fliegerampen-Platte. DrawMap07 schreibt je Spur deren Verschiebung z (Knoten +0x14) aus `@1390`+0x2C..0x40 (PAL 0x809D13F4):
  - Spur 1: 133,5/113,6
  - Spur 2: 113,5/153,6
  - Spur 3: 153,5/133,6
- Knoten 3/4/5 = die drei Schienen-Optiken (ein/aus).
- `MapNodePortalBlockClip` (PAL/US 0x808494E0) setzt bzw. löscht Bit 0x10 (verborgen) jedes Kartenknotens nach Portalbuchstabe. Knoten mit **Bit 31 in +0x70** überspringt es; so sperrt DrawMap07 seine Spurknoten.
  - Aufrufer: alle allgemeinen Kartenzeichner (Only/Multi DrawMap, MatMot, Motion, MotionMatMot) und die DD-Fassungen, **nicht** die `_Div`-Zeichner.
  - `InitMapFunction` (PAL 0x8084A5B4) wird von allen 11 DrawMap-Aufgaben gerufen.

**KI:** Ein 0xDC-Segment mit Flag 0x400 ist bedingt: +0x14 Art, +0x18 Wert.
- Art 2 = Spur (`gsStObj+0x90 == Wert`), Art 1 = Buntglas (DD) bzw. Lavawand (Egg Factory).
- Geprüft wird nur bei `gs32Game_StageNo == 7` (Art 2) bzw. 3. Die Stellen: PAL 0x8089E128 (US 0x8089E0BC), 0x8089E33C, 0x8089E50C. Auf allen anderen Stufen gilt jeder Abzweig.
- DD-Daten: 117 Segmente mit 0x400. Ab (487, −1, 158) gibt es 15 Abzweige mit Art 2 = 1/2/3, je Spur mehrere Linien nach Figurentyp.
- Die Kurslinie 0xD2 hat keine bedingten Segmente (7 Linien, unbedingt).

**Weitere DD-Mechanismen:**
- **Through-Typ 31** Sub 0–5 (PAL 0x808591D0): Fahrerzustand gsStObj+0x8C+i. `ChangeMapWithNoise_St07_Task` (PAL 0x8090E748) blendet mit Rauschen auf Karte 0/2/1 (+0x88+Kamera) um. So teilt DD die Strecke in drei Kartenbereiche.
- **Buntglas** (`FuncStainedGlassCtrl`, PAL 0x80912178): 12 Scheiben, ein Zufallsmuster, sobald kein Fahrer mehr im Objektportal ‚F‘ ist. Kein Rundenbezug.
- `ChangePulseWaveGimmick_St07` hat keinen Aufrufer.

**gsStObj je Stufe anders belegt:** `ObjectBreakFan_Task` liest +0x8C/+0x90, `Object_St16Rocket_Task` liest +0x90/+0x94/+0x98 als eigene Felder (vgl. 10.37).

### 10.49 KI-Abzweige: Warum sie am 12.12. scheiterten, und die Regel aus dem Spielcode (Analyse-Karte, 15.12.)

**Gesichert (Code, PAL-REL):**
- `NextAILineSerarch` (PAL `0x8089E4A0`) sammelt die Nachfolger eines KI-Punkts p. Die Suche läuft von hinten durch die Abschnittsliste von `0xDC`. Sie nimmt jeden Abschnitt mit `p0 == p` und **bricht ab, sobald ein Abschnitt mit `p0 < p` kommt** (oder bei 8 Treffern). Die Abschnitte müssen deshalb **aufsteigend nach p0 sortiert** sein. Alle 16 Originale sind so sortiert. DD Punkt 47 hat 13 Nachfolger, davon findet das Spiel nur 8 (Absicht oder Grenze von SEGA).
- `CourseSearchAIPath` (PAL `0x8089DF98`) nutzt dieselbe sortierte Suche ab p1 des aktuellen Abschnitts, sobald ein Fahrer dessen Ende erreicht. Sonst prüft sie alle Abschnitte geometrisch (höchstens 8 Treffer). Die Kandidaten liegen bei Spieler `+0x824..+0x833`, ihre Anzahl bei `+0x834`, der aktuelle Abschnitt bei `+0x836`.
- `ComPathForecast` (PAL `0x808A5F6C`) plant 5 Abschnitte voraus (Spieler `+0x83A..+0x842`). An jeder Gabel gilt:
  1. Ein Abschnitt mit Typzahl t ≠ 0 (obere Hälfte der Flags) zählt nur, wenn die Typmaske der Figur Bit t−1 hat (Spieler `+0xBD3`: 1 Speed, 2 Fly, 4 Power).
  2. Hat der Abschnitt Flag `0x8` und ist Spieler `+0x84B` ≥ 1, wird er sofort genommen.
  3. Sonst gewinnt der kleinste Vorrang `+0x2C`.
  4. Bei Gleichstand wird zufällig gewählt, gewichtet nach `+0x2D` (alle Gewichte 0: gleichverteilt).
  5. Ist nichts erlaubt, nimmt das Spiel den ersten Kandidaten.
- Findet die Suche gar keinen Nachfolger, übernimmt `ComPathForecast` einen nicht gesetzten Wert vom Stapel als nächsten Abschnitt.
- Muster der Originale: echte Abkürzungen haben Vorrang 100 wie die Hauptlinie, die Wahl läuft über das Gewicht. Teillinien mit Vorrang 110–150 oder Gewicht 0 wählt die KI an der Gabel nie. Sie fangen nur Fahrer auf, die dort landen. Typzahl 4 (Bit 3) hat keine Figur.

**Gesichert (Daten):** `export_seaside._ki_abzweige` hängt die Abzweige ans Ende der Liste und sortiert nicht. In den Probe-Archiven vom 12.12. (`work/ki_neu/probe`) findet das Spiel deshalb keine Nachfolger an:
- Bianco: 165 von 186 Punkten (alles hinter dem ersten Abzweig bei P8),
- City Escape: 262 Punkten,
- Rainbow: 127 Punkten.

Daher kamen das Kreisen und die falsche Rundenzählung. Nach stabilem Sortieren nach p0 findet die Suche überall alle Nachfolger. Prüfwerkzeug: `work/spielfunktionen/ki_suche_sim.py <Archiv>`. Im heutigen Bau haben alle eigenen Plätze nur eine Linie, dort gibt es den Fehler also nicht.

**Gesichert (live, eigene ExGL-Dolphin, Disc aus der ISO vom 15.12. 20:06, 8 CPU-Fahrer, 3 Runden, `work/spielfunktionen/ki_test/`):**

| Dino Dino Jungle 4-4 | Rennzeit | Abstürze | im Ziel |
|---|---|---|---|
| A ohne Abzweige (2 Läufe) | 230 / 225 s | 3 / 1 | ja |
| B Abzweige unsortiert (wie 12.12.) | – | 6, 12× hängt | **nein** (Fahrer kreisen bis 50×) |
| C sortiert, Schiene + 3 Nebenwege (2 Läufe) | 270 / 274 s | 38 / 38 | ja |
| C1 sortiert, nur Schiene (2 Läufe) | 228 / 229 s | **0 / 0** | ja |
| C2 sortiert, Schiene + „breite Brücke“ (2 Läufe) | 236 / 248 s | 2 / 9 | ja |

- Die Schiene (Typ 1) nehmen nur Speed-Figuren, nämlich Sonic, Jet und manchmal Amy (Gewicht 40 %).
- Die Dino-Nebenwege `route.forks` sind aus der KI-Linie heraus nicht befahrbar. Die Fahrer hängen vor der Brückenkante (y 182, Brückenpunkt y 201) oder fallen beim Bogen und beim Brückenfuß ab. Diese Forks wurden am 13.12. angelegt, um Korridorwände zu öffnen, nicht als Fahrwege.
- Pilzschlucht 6-4 mit 2 Schienen: A 231/228 s und C 228/233 s, jeweils 0 Abstürze.

**Ringketten (Typ 2, live 15.12. 22:30, Mystic Jungle 4-3, ISO 22:13; Ketten aus den Dash-Ringen 0x848 im Layout, Start einen Linienpunkt vor dem ersten Ring):**

| Variante | Läufe | Rennzeit | Abstürze | hängt | Fly-Runden |
|---|---|---|---|---|---|
| A ohne Abzweige | 2 | 229 / 230 s | 2 / 2 | **11 / 11** | Tails bis 181 s, Wave 95–112 s |
| C sortiert, 2 Ringketten | 2 | 228 / 228 s | 1 / 0 | **0 / 0** | 72–91 s |

Nur Tails und Wave nehmen die zweite Kette (3–4 Durchfahrten). Ohne Kette in der KI-Linie bleiben Fly-Figuren an den Ringen hängen, mit Kette nicht.

**Wegprüfung offline** (`work/spielfunktionen/ki_test/wege_pruefen.py <strecke> <Platzdatei>`, Bodenstrahl gegen `spielkollision.bin` alle 2 Einheiten). Für Dino Dino Jungle sagt sie die Live-Fehler voraus:
- „breite Brücke“: Stufe +26 bei s = 21, dort hingen die Fahrer bei y 182.
- „Bogen“ und „Brückenfuß“: Lücken ohne Boden ab s = 22, dort stürzten die Fahrer ab.

**Folgerung:** Abzweige gehen, wenn die Liste sortiert ist und jeder Abzweig wirklich befahrbar ist. Zieltempo wurde nicht neu getestet und bleibt aus. Hinweis aus der Gear-Analyse (vermutet, nicht live geprüft): CPU-Fahrer bekommen bei aiControl 1 feste Tempowerte (162 km/h, Boost 230). Das wäre der Hebel für mehr Herausforderung.

### 10.50 Figuren: Dateien, Einheitsskelett, Tausch (Analyse-Karte, 15.12.)

- 17 Figuren (0–16). `gcosCharaParamTable` (PAL 0x809C3BB8, 32 Byte je Figur): +0 Typ, +1 Wertestufe, +2 gespiegelt, +3 **Modellbuchstabe**. Buchstaben: S T K A J M W E C R D P 0 1 2 Z O (Reihenfolge der Figurennummern).
- Dateien je Buchstabe x:
  - `Px<gg>`: Modell mit dem Board von Gear gg; Gruppe 0 = GNO + Texturen, Gruppe 9 = Zusatzmodell.
  - `Px<gg>M`: Mehrspieler-Modell.
  - `PxO/PxS/PxB/PxP`: Bewegungen (NGMO) je Fahrzeugart.
- **Alle Figuren außer Eggman haben ein Skelett mit 71 Knoten** (Eggman 46). Die 6 Future-Figuren haben es auch: B Blaze, F Metal Sonic, H Chaos, L Cosmo, U Silver, V Vector (an den Texturnamen erkannt).
- Live bestätigt (eigene Disc-Kopie, Platz 6-4, 8 CPU, zweimal): Modelldateien getauscht (Sonic ← Shadow, Tails ← Future-Blaze, Knuckles ← Future-Vector), Bewegungen unverändert. Ergebnis: ins Ziel, 0 Abstürze, die fremden Texturen stehen im Speicher. Ein Bild fehlt noch.
- Etwa 35 REL-Tabellen haben 17 Einträge. Wer echte Zusatzplätze will, muss sie alle verlängern. Die Liste steht in der Notiz `figuren-neu-1512.md` der Analyse-Karte.
- TE (`work/te`, GPL-3) erweitert die Liste auf 23 Figuren und lädt das Board getrennt. Die Grenze liegt bei 32 Figuren (Gear-Bitmaske).

**Reiter „Charaktere“ (16.12.):** Raster mit 32 Figurenplätzen (Reihen A–D wie die Figurenauswahl im Spiel). 0–16 sind Originale (nur Ansicht), 17–31 belegt man per Ziehen aus der Liste „Figuren zum Hineinziehen“ (Fremdfiguren, Super-Formen, Future als Mod gekennzeichnet); verschieben/tauschen, ✕ gibt frei. Figurenkarte: Name, Typ (Speed/Fly/Power/Super = alle drei), „Werte von“ (Originalfigur für Werte, Stimme, Tricks, Farbe). Gespeichert in figuren/plaetze.json (Format „figurenplaetze“ v1 des Figuren-Werkzeugs, Sicherungen in figuren/.versionen); ohne eigene Datei sind die Plätze 17–31 leer (1.0.1), die Nutzer belegen sie selbst. Vorschaubilder sind aus der eigenen Spielkopie berechnet und werden nie weitergegeben. Neue Figuren vorerst nur für US-Overclocked. Server: GET /api/figuren, /api/figur_bild; POST /api/figurplatz {platz, id | von}, /api/figur {platz, name, typ, werte_von}.
- **Nachtrag 16.12. – Querwand-Flossen (Trailer-Video):**
  - Trotz des atari_rail-Fixes prallte man nach Schiene 2 und neben fly1 ab, in allen Runden.
  - Ursache (gesichert): `atari_floor` der T-Kachel 209 hat 5 m hohe Querwände (lokal z 0 bei |x| 227–600, z 773 bei |x| < 227). Der Fahrraum-Filter nahm sie dreieckweise heraus. Übrig blieb je Viereck ein Dreieck: eine unsichtbare Flosse bis 2,27 m an die Mitte. Das waren 72 Dreiecke in der Spielkollision, 8 je 209-Zelle.
  - Fix: `innenwand()` / `INNEN_X = 590`, nur für `INNEN_KACHELN = ("209",)`. Auf allen Kacheln würden echte Kurven- und Kreuzungswände (220/221/230/241) fallen.
  - Ergebnis: Wände 8186 → 8114, keine senkrechte Fläche mehr unter 4,5 m Abstand zur Mitte.
  - **Im Spiel bestätigt (16.12., Test-Dolphin, stumm, Fenster außerhalb des Bildschirms):** `work/mementos_strecke/kollfahrt.py`. Fahrer 1 wird vor die Stelle gesetzt und fährt 2,4 s geradeaus.
    - Alter Stand (Trailer-ISO): Stelle A (Ende Schiene 2) bei 4,6 und 3,8 m prallt er an x 188 (= Flosse 3761) ab; Stelle B (fly1) bei x −23 an z 641 (= Flosse 12800).
    - Neuer Stand: Alle 8 Spuren laufen durch.
    - Belege: `kollfahrt_alt.json/.log`, `kollfahrt_neu.json/.log`.

**Figuren im Release (16.12. abends):** Das Figuren-Werkzeug liegt in tools/figuren/ (eigener Code und drei Zahlentabellen: Adressen, Abstände, Prüfsummen; keine PAL-Dateien mehr nötig) und kommt so in Paket und exe. Der Bau lädt es von dort, sonst vom alten Arbeitsort. Ohne figuren/plaetze.json baut er keine neuen Figuren (1.0.1: Plätze 17–31 starten leer; früher Standardbelegung 17–29). Quellspiele: US-Riders (Pflicht), Sonic Riders Future = „Basis Future“ (11 Figuren), Mario Kart: Double Dash!! für Mario (neues Feld rom_dd, „Quelle Mario: Double Dash“; „ROM wählen“ erkennt GM4xxx, und das Einlesen unter „Weitere Spiele“ trägt es ein, wenn noch keins gesetzt ist). Fehlt ein Spiel, fallen nur dessen Figuren weg; der Reiter zeigt sie mit ⚠. Im frischen Projekt berechnet BOOST beim ersten Öffnen des Reiters die Figuren-Vorschau als Auftrag „Figuren-Vorschau berechnen“ (figuren_bau --katalog → figuren/katalog.json, Bilder in figuren/_gebaut/, nie weitergeben); Knopf „Vorschau neu berechnen“ (POST /api/figuren_katalog), z. B. nachdem Future oder Double Dash gewählt wurde. Der Typ im Reiter ist der, den der Bau nimmt: Super, sonst ein selbst gesetzter Typ (Feld typ_fest), sonst der Future-Typ, sonst der Typ der Werte-Figur. Abschalten: OC_FIGUREN=0 oder "aus": true in figuren/plaetze.json.

## Fly-Ringe ohne Autokorrektur (17.12. Nacht)

Nutzer: „Wenn man eine Sache baut, soll die auch exakt so im Spiel landen.“
- Der Export verändert Ringe nicht mehr. `flugkorrektur.ringe_korrigieren` wird nicht mehr aufgerufen, die unsichtbaren Auto-Ketten (`flugringe_auto`) und `tools/flugkorrektur_zurueck.py` sind entfernt. Was im Editor steht, kommt ins Spiel. Es bleiben nur `RING_PAR_MIN` (Ring-Stärke) und `objekte_auf_boden`.
- Die Ringe aller Release-Strecken wurden einmal so zurückgeschrieben, wie der alte Export sie ins Spiel gab (`fest`/`fest_dreh`). Die gebaute ISO ist danach SHA1-gleich mit dem Stand davor.
- Neues Route-Feld `flugwege`: die Korridor-Öffnungen entlang der Fly-Ketten (Kollision und KI), wie sie vorher berechnet wurden. Fehlt das Feld, rechnet der Export sie aus den Ringen. Wer Ringe einer Strecke mit `flugwege` verschiebt, löscht das Feld, damit der Korridor mitwandert.
- `tools/flugkorrektur.py` bleibt als Prüfwerkzeug (`streckenpruefung.py --ringe`). Die Abschnitte oben zur Ringkorrektur im Export und zum Rückschreiben sind damit überholt.

## Flugwege im Editor, Warnung bei altem Code (18.12., 1.0.1)

- **Flugwege im Export:** Gespeicherte `flugwege` gelten wie bisher. Neu: Eine Ringkette, deren nächster Ring weiter als `FLUGWEG_NAH` = 30 von jedem Punkt aller gespeicherten Flugwege liegt (also eine später im Editor gesetzte Kette), bekommt ihre Lücke wie früher aus den Ringen berechnet. Vorher bekam sie gar keine. Bei allen 13 Strecken mit `flugwege` ist das Ergebnis unverändert (nächster Ring höchstens 12 entfernt).
- **Flugwege im Editor (Modus Objekte):** Ein Kasten „Flugwege“ zeigt je gespeichertem Flugweg, wie viele Ringe seiner Kette außerhalb der Lücke liegen (Abstand zur Linie größer als `half_width`, 18). Diese Ringe bekommen auf der Karte einen roten Kreis, die gespeicherten Lücken sind gestrichelt.
  - „neu berechnen“ entfernt den gespeicherten Eintrag, beim nächsten Bau rechnet der Export ihn aus den Ringen, wie sie dann stehen. „alle neu berechnen“ löscht das Feld.
  - Beim ersten Verschieben eines Dash-Rings auf so einer Strecke erscheint ein Hinweis.
  - Schon im Release-Stand liegen bei mehreren Strecken Ringe bis etwa 150 außerhalb ihrer Lücke, weil die Lücken noch aus den Ringen vor der alten Korrektur stammen (Toxic: 4 und 9 Ringe).
- **Alter Code:** Startet ein Auftrag (`BOOST.exe --run …`, auch `work/tutorial/tutorial_start.py`) in einem Ordner, dessen entpackter Code (`boost/.aus_exe`) älter ist als der Code der exe, schreibt `exe_entry.py` eine Warnung ins Protokoll und setzt `BOOST_CODE_ALT`. Läuft so der BOOST-Server, zeigt die Startseite einen braunen Balken (`/api/status` → `code_alt`). Auffrischen tut weiterhin nur ein normaler Start.

## Mehrere Spiele auf einmal einlesen (18.12., 1.0.1)

Nutzer: „dann kann ich nachher alle ISO auf einmal starten.“ (Befund 6 vom 14.12.)
- „Disc-Abbild / ROM einlesen …“ öffnet den Dateidialog mit Mehrfachauswahl (Strg/Umschalt). Eine Datei: wie bisher (liest auch ein schon eingelesenes Spiel erneut).
- Mehrere Dateien: ein Auftrag `spiel_mehrere` (`spiele.py mehrere <liste>`). BOOST erkennt jede Datei vorher; die Liste steht sofort unter den Knöpfen (→ neu, • schon eingelesen und übersprungen, ✘ nicht erkannt oder Sonic Riders). Danach liest der Auftrag nacheinander ein, Fortschritt „Spiel i/n (x %)“; schlägt eines fehl, laufen die übrigen weiter. Am Ende steht eine Zusammenfassung ✔/•/✘.
- Ziehen ins Fenster geht für Disc-Abbilder nicht: Der Browser gibt keine Dateipfade heraus, nur den Inhalt (bei 1,4 GB je Disc keine Option).

## Dreieckswarnung an den Originalen geeicht (18.12., 1.0.1)

Laptop-Befund: Kopien der Originale warnten „zu viele Dreiecke“, obwohl sie laufen. Ursache: `boost.check_track` verglich die GANZE Strecke mit festen 60 000, und Digital Dimension, Green Cave, Ice Factory, SEGA Carnival und Red Canyon liegen darüber. Nutzer: „Können wir die Originalstrecken auf Dreiecke pro Weltenteil prüfen und darauf basierend die Warnung umbauen?“
- Messung `work/veroeffentlichung/dreiecke_originale.py` (Tabelle `.md`): je Weltenteil (Knotenbuchstabe +0x73 bzw. 0xA7-Stück), je Blick (Bereich ± 1 + immer, Zweitsatz als immer = obere Schranke), ganze Strecke.
- Grenzen in `tools/weltenteile.py` `ORIGINALE` (Editor: `WELT_ORIGINALE`, gleiche Zahlen):
  - Blick: gelb über 37 717 (95 % der Original-Blicke), rot über 49 978 (Digital Dimension).
  - Weltenteil: Hinweis über 30 744 (SEGA Carnival).
  - Ganze Strecke: über 76 700 (Digital Dimension).
  - Die Texte nennen den Vergleich mit dem Original.
- Kopien und Originale (`basis_original` / `original`) warnen nicht mehr zur ganzen Strecke.
- Der Editor wendet die Grenzen auch auf ältere `weltenteile.json` an (`weltEichen`).
- Das Bauziel `weltenteile.BUDGET` (35 000 / 45 000) bleibt, damit Bauten bitgleich bleiben.

## Hinweis „Spiel einzeln neu einlesen“ bei anderer Version (19.12., 1.0.1)

Laptop-Befund: Mementos meldete „andere Version“ bei 6 P5R-Teilen. Ursache war ein alter Projektordner mit einer Bibliothek vom 15.12.: build_mementos wurde am 16.12. geändert, die Teile werden beim Einlesen berechnet. Die Mehrfachauswahl überspringt schon eingelesene Spiele, die Bibliothek bleibt dann alt.
- Nutzer: „Den Hinweis zum neu einlesen brauchen wir.“ Keine Automatik.
- `bauanleitung.neu_einlesen_text(keys, en)` nennt die Spiele der Dateien mit anderer Version: „Tipp: X im Reiter „Bibliothek“ einzeln neu einlesen (nicht in der Mehrfachauswahl), dann die Bauanleitung noch einmal laden und neu bauen. Bleibt der Hinweis, ist deine Fassung des Spiels eine andere.“ Für Sonic Riders: „neu umwandeln (ROM wählen …)“.
- Der Hinweis steht an drei Stellen:
  - im Protokoll des Imports, nach der WARNUNG;
  - in der Ergebniszeile „≈ … gebaut, aber …“;
  - in der Prüfansicht vor dem Bau, als `neu_einlesen` in /api/bauanleitung/hochladen, einzeln und in der Tabelle für mehrere Rezepte.
- Englisch: Die API liefert den Text englisch, die Protokollzeilen übersetzt LOG_EN.
- Der Bau mit MUSIK_JSON liest die ADX aus dem Ordner dieser JSON (`build_overclocked.musik_ordner`, Strecken-Karte 19.12.).

## Begrenzung im Editor = Begrenzung im Spiel (19.12., 1.0.1)

Nutzer 19.12.: „Der Streckeneditor soll immer genau das anzeigen, was im Spiel landet.“ Anlass war Data Highway, Kp 168: In einer S-Kurve überkreuzte sich die innere Begrenzung, dort blieben CPUs hängen.

- **Eine Rechnung für beide:** `tools/begrenzung.py` → `kanten(route, src)` liefert die Wandkanten genau so, wie der Export sie baut: geglättete Linie (alle 9 Riders-Einheiten ein Punkt), Wandabstand, Kantenwand am Boden, freie und gelöschte Randpunkte (`kl/kr/ol/or`) und den Schnitt. Kreuzt sich eine Wand, endet sie am Schnittpunkt und läuft dort weiter; die Schleife dahinter fällt weg, der Schnittpunkt ist ein eigener Punkt.
- **Editor:** zeichnet die Wände über `POST /api/begrenzung {strecke, route}` aus dieser Rechnung, auch für den ungespeicherten Stand. Jeder Schnittpunkt ist eine orange Raute. Während neu gerechnet wird, bleibt die alte Linie blass stehen. Ohne BOOST zeichnet der Editor wie früher je Routenpunkt.
- **Einschränkung:** Den Boden nimmt die Rechnung aus dem gespeicherten Level. Ungespeicherte Rampen und Ausschnitte verändern die Wand erst nach dem Speichern.
- **Zeit:** Randpunkte ziehen etwa 0,8 s (Boden zwischengespeichert), Breiten, Routenpunkte und Ringe etwa 6 s (Boden neu).
- **Prüfschritt:** Jeder Export schreibt `strecken/<o>/begrenzung.json`. `work/release_1712/v101/begrenzung/editor_gleich_export.py [--port 8799]` vergleicht Rechnung, Antwort an den Editor und Export. Stand 19.12.: alle 16 Strecken gleich, die Stufenarchive byte-gleich zum Stand vor dem Umbau.

## 11. Musiksystem

Die Stage-Musik startet in `InitGame` über `ADXT_StartFname(handle, name)` (DOL `0x8009A564`). Die Aufrufe sind REL-Relocations und lassen sich umleiten:

| Stelle (US statisch) | Situation |
|---|---|
| `0x8083CEE0` | Renn-Stages 1–16 (`r20` = Stage, `r14` = BGM-Index; `0x18` = Hang-On) |
| `0x8083CF10` | Kampf-Stages 17–19 |
| `0x8083CF3C` | andere Modi |
| `0x808F2790`, `0x808F27B8` | Stage-Musik läuft nach dem Unverwundbarkeits-Lied weiter |

Unsere Auswahl (wie bei DX/TE): A gehalten = Original, Steuerkreuz = dieser Platz, nichts (oder leerer Platz) = Zufallslied aus dem Pool der Stage. Nachschlagetabelle im Mod-Abschnitt, ein 24-Byte-Eintrag je Schlüssel 0–27 (Schlüssel = Stage 1–19, 19 + Region für Varianten): `+0` Name Rechts, `+4` Links, `+8` Unten, `+12` Oben (0 = leer), `+16` Zeiger auf den Pool, `+20` Pool-Größe; Pool-Einträge = Namenszeiger oder 1 = Original. Die Hang-On-Musik bleibt unberührt.

Der TE-Decomp (`custom_music.cpp`) nutzt den Dateiindex (Stage−1)×4 + Richtung mit Rechts/Links/Unten/Oben = 0/1/2/3. Liedtitel stehen nicht im Spielcode – anzeigen lassen sie sich auf den Kursbildern (`courseimg_01`–`16`, in US und SR Future byte-gleich).

### 11.1 Spielmusik von eigenen Discs (Teil B, B1: 2026-12-09)

Lieder anderer Spiele sollen im Musik-Editor als Quelle dienen. Die Musik wird nie kopiert oder weitergegeben: Das Projekt merkt sich nur einen **Verweis** (Spiel-ID, Pfad in der Disc, Dateigröße), gelesen wird jedes Mal von der Disc des Nutzers.

- **`tools/musik_spiele.py`** (Python): findet GameCube-Abbilder (`.iso`/`.gcm`) in den Musik-Ordnern (`boost/config.json` → `musik_ordner`, sonst Ordner von `rom_us` und dessen Elternordner), listet ADX/AST/AFC-Dateien über das Dateisystem der Disc (`gcm.read_fst`) und liest eine Datei direkt heraus – nichts wird entpackt. Zwischenspeicher `work/musik_spiele.json`. Jedes Abbild wird einzeln gelistet, weil Mods oft die Spiel-ID behalten (Double Dash Extended = GM4P01). `finden(verweis)` sucht ein Abbild mit gleicher ID, in dem die Datei mit gleicher Größe liegt.
- **`tools/musik_formate.js`** (Browser + Node, Objekt `MUSIK`): `detect`/`decode` → `{rate, channels: [Float32Array], samples, loop, loopStart, loopEnd, format}`.
  - **AST** (`STRM`, Twilight Princess, Mario Kart Double Dash): Kopf 0x40 (+8 Kodierung 0 = ADPCM / 1 = PCM16, +0xC Kanäle, +0xE Schleife 0xFFFF, +0x10 Rate, +0x14 Samples, +0x18/+0x1C Schleife, +0x20 Blockgröße), dann Blöcke `BLCK` (Größe je Kanal, 0x20 Kopf, Kanäle nacheinander).
  - **AFC** (Wind Waker, Sunshine): Kopf 0x20 (+0 Datengröße, +4 Samples, +8 Rate, +0xA Bits 4, +0xC 16 Samples je Rahmen, +0x10 Schleife, +0x14 Schleifenstart), Rahmen 9 Byte (Byte 0: oben Skalen-Exponent, unten Vorhersage-Index in eine feste 16er-Tabelle), 2 Kanäle Rahmen um Rahmen.
  - **ADX** über das vorhandene `tools/adx.js`.
- **Gesichert** an echten Dateien (MKDD AST PCM, TP AST ADPCM, TWW AFC, Sunshine AFC, Riders ADX): Längen = Kopf, keine Übersteuerung, glatter Klangverlauf, keine Sprünge an AST-Blockgrenzen; 215 s AFC in 77 ms. Musik auf den Discs des Nutzers: TWW 76 AFC, TP 127 AST, MKDD 38 AST, Sunshine 1 AFC, Sonic-Spiele ADX. Metroid Prime hat 149 `.dsp` (noch nicht unterstützt).
- **Nächste Schritte:** B2 BRSTM/BCSTM/BFSTM und Zero Gravity (ADX in CVM), B3 Reiter „Aus Spiel“ im Musik-Editor, B4 `musik.json` nur Verweis + Hinweis, wenn das Spiel fehlt, B5 Notenmusik-Abspieler (JAudio).

---

- Nachtrag 12.12. (Musik-Editor, 5 Plätze): Je Region gibt es fünf Zeilen 1-1 … 8-5. r-1 ist die Hero-Stage (Schlüssel „01“), r-2 die Babylon-Stage („09“), r-3/4/5 sind „<r>X/Y/Z“ (Spiel-Schlüssel 20–43, `patches_us.music_keys`; der Build übernimmt alle Schlüssel aus musik.json). Neben der Platznummer steht der Name der Strecke auf dem Platz aus `strecken/zielplaetze.json`, bei 1/2 das Original oder „ersetzt …“. Schlüssel und Dateinamen (M01XR.ADX …) sind unverändert, musik.json bleibt gültig. Die Battle-Zeilen bleiben. Im Test-BOOST angesehen (40 Plätze + 3 Battle). Lieder auf Platz 4/5 sind im Spiel noch nicht gehört (vermutet, nicht gesichert).
- Nachtrag 12.12. (Liederbibliothek): Jedes umgewandelte Lied liegt einmal in `musik/lieder/<id>.ADX`, die Liste in `musik/lieder.json` (`{version, lieder:{id:{name, spitzname?, fav?, gruppe, seconds, loop, bytes, source, quelle?, schnitt?, herkunft?}}}`). Ein Platz bekommt weiterhin eine Kopie `M<key><R/L/D/U>.ADX` (die liest der Build) und merkt sich das Lied in `slot.lied`. Beim ersten Öffnen werden alle bisherigen Platz-Lieder einmal in die Bibliothek kopiert (Fortschrittsanzeige; gleiche Lieder nur einmal). Platz leeren lässt das Lied in der Bibliothek, löschen aus der Bibliothek ist eigener Knopf ✕ (belegte Plätze behalten ihre Kopie). Quelldateien in `quellen/` werden nur gelöscht, wenn kein Platz und kein Bibliothekslied sie mehr nutzt. Spitzname und Favorit (Stern) je Lied wie bei den Modellen: Spitzname groß, Originalname klein darunter, Suche findet beides, Favoriten stehen oben, Filter „nur Favoriten“; der Platz zeigt den Spitznamen. Gespeichert direkt in lieder.json (nur der Musik-Editor schreibt dort, darum kein Server-Abgleich nötig). Im Lied-Fenster: Abschnitt „Aus der Bibliothek“ mit Suche, Gruppe, Abspielen, „Übernehmen“. „Ordner importieren …“: alle MP3/WAV/FLAC/OGG/M4A eines Ordners, automatisch 48 kHz, Schleife über LOOPFIND (Güte ≥ 0,75, sonst ohne Schleife mit 2 s Ausblenden), Pegel −1 dB; Originale in `quellen/lied_<id>_<datei>`; Gruppe = Ordnername; schon vorhandene werden übersprungen; abbrechbar. „Spiel importieren …“: BOOST listet GameCube-Abbilder mit Musik (`GET /api/musik/spiele`, `/api/musik/dateien?pfad=`, `/api/musik/datei?pfad=&datei=`; nur Abbilder aus `musik_spiele.spiele()`), Knopf „Ordner mit Spielen hinzufügen …“ (`POST /api/musik/ordner`, speichert `musik_ordner` in config.json). Auswahl mit Filter/alle/keine; die Schleife des Spiels wird übernommen, sonst LOOPFIND. Spiel-Lieder speichern nur einen Verweis `herkunft {id, datei, groesse}` und keine Quelldatei; sie bleiben auf dem PC und kommen nie in Rezepte. Test: `Musik-Editor.html?musikordner=<name>` arbeitet auf `musik/<name>` statt dem echten Ordner. Am 12.12. mit Testkopie geprüft: Übernahme von 6 Liedern, Stern, Spitzname, Übernehmen auf einen Platz (Datei identisch), Platz leeren, Spiel-Import S2/S3 aus Sonic Riders (USA) mit Spiel-Schleife, Ordner-Import 2 MP3 mit gefundener Schleife. Offen: Ein Lied auf mehreren Plätzen liegt mehrfach in der ISO (Build-Entdopplung wäre Sache von build_overclocked.py).
- Nachtrag 12.12. (B2: Wii, 3DS, Wii U): `tools/musik_formate.js` liest jetzt auch BRSTM (Wii, „RSTM“, BE), BCSTM (3DS, „CSTM“, LE), BFSTM (Wii U, „FSTM“) und GameCube-.dsp (Metroid Prime; …L.dsp + …R.dsp = ein Stereo-Lied). Alle DSP-ADPCM (8-Byte-Rahmen, 14 Samples, 8 Koeffizientenpaare je Kanal) oder PCM16/PCM8, Blöcke je Kanal verschachtelt, Schleife aus dem Kopf; mehr als 2 Kanäle → die ersten zwei. Getestet: MM3D Field, MKWii n_casino_n, MK8 BGM_MENU_WIFI, MP crash-ship-3 (Werte plausibel, Glätte 0,03–0,17). `tools/musik_spiele.py` findet: GameCube .iso/.gcm (FST), Wii .iso/.wbfs/.rvz/.wia/.gcz/.ciso (DolphinTool `header -j`, `extract -l -g` listet, `extract -g -s <datei>` holt eine Datei in einen Wegwerf-Ordner unter work/), 3DS .3ds/.cci/.cxi entschlüsselt (importkette.RomFS, .cia geht nicht), Wii-U-Spielordner (content/**, auch eine Ebene unter dem gewählten Ordner). CRI-.cvm auf Wii-Discs (Zero Gravity, Image2.cvm 1,3 GB) wird einmal entpackt, nur die Musik (101 ADX, 443 MB) bleibt in `work/musik_cache/<ID>/<cvm>/`, Datei heißt dann „Image2.cvm/B01A.ADX“. Cache work/musik_spiele.json mit Versionsfeld v=2. OoT 3D hat nur 1 BCSTM, die übrige Musik sind 119 Notenlieder (CSEQ in QueenSound.bcsar) → wie N64 nur mit eigenem Abspieler (später, B5). Spiel-Lieder kommen nur als Verweis in die Bibliothek (`offen: true`, `herkunft {id, datei, groesse, pfad, paar?}`); Anhören dekodiert direkt aus dem Spiel, umgewandelt (autoConvert, Spiel-Schleife) wird erst beim Belegen eines Platzes. „Spiel importieren …“ legt nur Verweise an. BOOST-Kopplung: `/api/spiel/einlesen` ruft `musik_spiele.merken(pfad)` → config.json `musik_abbilder`; der Editor gleicht beim Öffnen jedes gemerkte Spiel einmal ab (`LIB.abgeglichen[pfad]`) und trägt dessen Lieder als Verweise ein; gelöschte Spiel-Lieder stehen in `LIB.entfernt` und kommen nicht zurück. Früher eingelesene Spiele hat BOOST nicht gemerkt → einmal über „Spiel importieren …“ holen. `MUSIK_LOCK` in boost.py: immer nur eine Musik-Abfrage gleichzeitig. Test 12.12. mit Testkopie und vorübergehend gemerkten Spielen (config.json danach zurück): 4 Spiele → 440 Verweise, Anhören Wii/3DS/Wii U/DSP-Paar, MM3D-Lied auf Platz 1-2 (umgewandelt mit Schleife 4,03 s), Löschen bleibt nach Neuladen bestehen. Der Knopf „Disc-Abbild / ROM einlesen“ selbst wurde nicht durchgeklickt (Dateidialog), merken() per Befehl geprüft. Offen: 3DS-Titel aus SMDH nimmt bei importkette Sprache 2 = Französisch (Deutsch wäre 3); die Musikliste zeigt darum den Dateinamen.
- Nachtrag 12.12. (Platz A + Mehrfachauswahl): Platz A ist im Musik-Editor frei belegbar (Nutzer: eigene Strecken passen nicht zwingend zur Originalmusik). Schlüssel `<key>A` in musik.json, Datei `M<key>A.ADX`; leer = Original, ✕ stellt das Original wieder her, „▶ Original“ bleibt anhörbar. Gedacht: Ein A-Lied ersetzt das Original auch bei der Zufallswahl ohne Taste. Im Spiel wirkt A erst, wenn die Streckensitzung patches_us angepasst hat (Tabelleneintrag 28 statt 24 Bytes, +16 = A-Name, A-Zweig mit leerem Namen → Original; Auftrag am 12.12. geschickt). Bis dahin wies die Hilfe darauf hin; seit 12.12. ist A laut Streckensitzung in patches_us drin und im Spiel geprüft (Hinweis entfernt). Varianten X/Y/Z: im Pool steht das A-Lied der Variante statt des Originals, A-Lieder von Hero/Babylon nicht (Entscheidung Nutzer 12.12.: „Nein, sollen sie nicht.“). Liederbibliothek: Häkchen je Lied, Umschalt+Klick wählt alle sichtbaren Lieder dazwischen, „Ausgewählte löschen (n)“ mit Rückfrage (Namen, Zahl belegter Plätze; Plätze behalten ihre Kopie), ab 20 Liedern mit Fortschritt. Es gibt bewusst keinen Knopf „alle auswählen“ (Nutzerwunsch: einzelne Lieder, nicht ein ganzes Spiel). Die Leiste ist immer sichtbar, damit die Liste beim ersten Häkchen nicht springt. Beides am 12.12. im Test-BOOST mit Testkopie und Maus geprüft.

- Nachtrag 12.12. (Build, gleiche Lieder nur einmal): `build_overclocked.music_slots` vergleicht die Platzdateien über Größe und SHA-1. Plätze mit gleichen Bytes bekommen alle den Dateinamen des ersten Platzes, nur diese eine Datei kommt auf die Disc bzw. in den Schnellordner. Entscheidend sind die Bytes, nicht `slot.lied`: Dasselbe Lied mit anderem Schnitt ist eine andere Datei, eine kopierte Datei ohne `slot.lied` zählt als gleich. **Gesichert (offline):** Die Nachschlagetabelle hat je Schlüssel und Richtung einen eigenen Namenszeiger, gleiche Namen stehen nur einmal im Namensblock (`_music_data`, `names`-Dict). Mit `01R = 02R = 01XR = M01R.ADX` zeigen alle drei Einträge auf dieselbe Adresse, und der Name steht einmal im Block. `ADXT_StartFname` bekommt nur den Namen, also dürfen mehrere Schlüssel dieselbe Datei nennen. Im Pool der Varianten steht ein geteiltes Lied weiterhin mehrfach, das gewichtet die Zufallsauswahl wie vorher bei getrennten Kopien. Gilt für US und Future (gleiche Funktion), ISO und Schnellwechsel. `musik.json` und `musik/` bleiben unverändert. Stand 12.12.: 76 Plätze, 76 verschiedene Dateien, Einsparung 0 (noch kein Lied doppelt belegt). **Vermutet:** Im Spiel spielt ein geteiltes Lied auf beiden Plätzen. Das ist nicht gehört, weil musik.json noch kein doppeltes Lied hat. Die FST-Überlappungsprüfung gilt nur für den ISO-Bau, sie steht beim nächsten ISO an. Weniger Dateien heißt nur weniger Platzierungen. Sicherung `work/umbenennung_sicherung/build_overclocked_vor_lieder_einmal.py`.

- Nachtrag 12.12. (Platz A frei belegbar, `patches_us`): Tabelleneintrag jetzt 28 Byte, `+16` Name A (0 = Original), `+20` Pool-Zeiger, `+24` Pool-Anzahl; `DIR_ORDER = "RLDUA"`. A gehalten → A-Lied, bei leerem A → Original (eigener Zweig `slot_a`, kein Zufall). Zufallspool: Stages 01–19 = eigene R/L/D/U + A. Varianten X/Y/Z = R/L/D/U von Hero und Babylon + eigene R/L/D/U der Variante + **A der Variante statt Original** (A-Lieder von Hero/Babylon kommen nicht in den Variantenpool). Code 95 Wörter (bis 0x8022F2FC, Grenze 0x8022F5F0), Daten bis 0x8023050C (Grenze 0x80231000). **Gesichert im Spiel (12.12., Test-Dolphin, `work/musik_a_test/a_test.py`, Testbelegung über `MUSIK_JSON`):** VAR_SELECTED nach dem Laden gelesen, A über PAD_HELD gehalten: Stage 1 mit A-Lied → A gehalten = A-Lied (2×), ohne Taste = Zufallslied; Stage 2 ohne A → A gehalten = Original (2×), ohne Taste = Steuerkreuz-Lied; Stage 3 nur A → ohne Taste und mit A = A-Lied. Das Hören selbst ist nicht geprüft (nur die Auswahl, die Wiedergabe nutzt denselben Aufruf wie jedes Lied). Entdopplung im Testbau: 2 Plätze teilen eine Datei, 17,2 MB gespart. `MUSIK_JSON=<datei>` = andere Belegung zum Testen (Dateien weiter aus `musik/`). Sicherung `patches_us_vor_platz_a.py`.

### 11.2 Musik in Bauanleitungen (Teil B, B4, 12.12.)
Nutzerentscheidung: „Möglichkeit 1, nur der Name als Hinweis.“ Die Musik hängt am **Menüplatz**. Ein Rezept nimmt die Musik des Platzes seiner Strecke mit, so wie sie **beim Export** zugeordnet ist; tauscht der Nutzer Lieder, gilt beim nächsten Export der neue Stand.
- **`tools/musik_rezept.py`** (BOOST-Karte):
  - `ausfuhr(platz)` → Manifestfelder `musik` + `musik_spiele`.
  - `pruefen(m)` ist eine Positivliste: Richtung R/L/D/U/A, Art spiel/eigen, Name, Spiel-Verweis, Schnitt. Alles andere wird abgelehnt.
  - `scan(zip)` meldet ADX-, MP3-, OGG-, FLAC-, WAV- und BRSTM-Köpfe sowie die Pfade „musik/“, „quellen/“, „lieder/“ und Laufwerkspfade.
  - `einspielen(manifest, platz, strecke)` schreibt **musik/rezept_offen.json**.
- **Spiel-Lied:** `{id, datei, groesse[, paar]}` + Schnitt (inkl. loop) + Name. Gilt nur für echte Discs; **SR Future (id FUTURE) ist eine Mod und geht nur als Name mit.**
- **Eigene Datei:** nur der Name, ohne Endung und Pfad, höchstens 80 Zeichen. Keine Datei, kein Hash, kein source/quelle.
- **Empfänger:** Der Import schreibt nur `rezept_offen.json`, nie musik.json (ein offener Musik-Editor würde sie überschreiben). Der Build liest die Datei nicht, darum läuft bis zur Zuordnung die Originalmusik.
- **Musik-Editor** (`offenLaden`, `offenCell`, `offenErzeugen`):
  - Spiel-Einträge prüft er über `/api/musik/finden` (`musik_spiele.finden`). Ist die Disc da: „Erzeugen“ bzw. „Alle … aus deinen Discs erzeugen“, sonst „fehlt – Spiel … nicht gefunden“.
  - Eigene Einträge zeigt er als „fehlt – eigene Datei zuordnen“. Jede Zuordnung oder ✕ löscht den Eintrag; ist keiner mehr offen, verschwindet die Datei.
  - Liegt auf dem Platz schon ein Lied, bleibt es; das Rezept erscheint nur als Hinweis.
- **Byte-gleich:** Erzeugt wird wie in der Bibliothek, mit der exakten Spielschleife. Den Schnitt aus dem Rezept nutzt der Editor nur, wenn er abweicht, weil er auf 0,1 ms gerundet ist.
- **paket_pruefen.py:** verbietet Audio-Endungen, Audio-Köpfe und Dateien aus musik/ und work/. Teil 3 prüft jede `bauanleitungen/*.boost` mit scan + pruefen.
- **Offen:** die drei Aufrufe in `bauanleitung.py` (Strecken-Karte):
  - exportieren: Felder musik/musik_spiele + scan;
  - manifest_pruefen: pruefen;
  - importieren: einspielen nach `_platz_setzen`.
- **Geprüft:** Ausfuhr aller 40 Plätze des Nutzers besteht `pruefen` (63 Spiel-Verweise, 118 nur Name). Gefälschte Rezepte mit ADX/ID3/Pfaden werden erkannt. Import in eine Kopie, dann „Alle erzeugen“: 3 SA2B/Heroes-Lieder **byte-gleich** mit dem Original des Absenders; eigene Datei zugeordnet, Hinweis verworfen, DE/EN.

- **Nachtrag 12.12. (eingebaut):** Die drei Aufrufe stehen jetzt in `tools/bauanleitung.py`, nach der Freigabe der Strecken-Karte; Sicherung `work/umbenennung_sicherung/bauanleitung_vor_b4.py`, VERSION bleibt 3. Export `sunset_neu_bau` in eine Testdatei: Probebau bitgleich, 5 Lieder im Rezept (Verweise auf Heroes und SA2B), `manifest_pruefen` besteht. Ein Musikpfad im Rezept wird abgelehnt. Import-Zweig mit Test-Musikordner: Liegt die Strecke auf ihrem Platz, werden die Lieder vorgemerkt, sonst kommt nur der Hinweis. Die 8 vorhandenen Bauanleitungen bestehen die Prüfung weiter. zielplaetze.json und musik.json des Nutzers sind unverändert.

## 12. Minikarte und Streckennamen-Bilder

- Datei `<Stage>T<Sprache>` (`E` = westlich, `J` = japanisch), Gruppe `0x3ED`, Texturarchiv mit zwei Bildern: `St<nn>_Map` 128×256 C4 (Minikarte) und `St<nn>_Name_E`/`_J` 256×64 C4 (Streckenname beim Rennstart); Paletten RGB5A3.
- `CourseMap_Task` (US = *PAL* `0x80818A58`) zeichnet die Spieler mit einer Tabelle von 19 × 28 Byte bei `gcoau32CharaColor + 0x16F8 + 0x104`; `r27 = Basis + 0x1C × (Stage−1)` per `add r27,r27,r0` bei `0x808195CC` (**dort ist CR0 noch in Gebrauch** – das folgende `bne` wertet es aus).
- Eintrag: f32 A, B, C, D, dann 3 × 0. Ein Spieler bei Welt-(x, z) sitzt auf Texel `((A − x) · 128 / B, (C − z) · 256 / D)`. Gegen St01/St03 geprüft (wenige Texel Abweichung).
- Original-Kartenstil (Palette von `St01_Map`): Fläche grau (68,68,68, Alpha 145), weißer Rand, cyanfarbene Startlinie; Straße etwa 7 Texel breit.
- Eigene Minikarten für Varianten: das `"%dT%c"`-sprintf umhüllen (`"1TE"` → `"1XTE"`), im Missions-sprintf das Varianten-Flag löschen und `r27` auf eine eigene Tabelle zeigen lassen. Gebaut, **Test im Spiel steht aus**.

---

## 13. Code-Patch-Technik

### 13.1 Mod-Abschnitt in einem freien DOL-Textplatz

Neuer Code und neue Daten liegen in einem **zusätzlichen DOL-Textabschnitt** dort, wo früher die Arena begann (`0x8022F000`, derzeit `0x3400` Byte; erster freier Textplatz, auf einer Future-Disc T3). `OSInit` wird so gepatcht, dass die Arena dahinter beginnt:

| US-Adresse | Original | Patch |
|---|---|---|
| `0x80009B80` | `bne` (nimm `BootInfo->arenaLo`, falls gesetzt) | `nop` (immer unsere) |
| `0x80009B84` | `lis/addi __ArenaLo` (`0x8022EFC0`) | Ende des Mod-Abschnitts |
| `0x80009BBC` | `lis/addi _stack_addr` (`0x8022CFA8`, gilt ohne Debugger) | Ende des Mod-Abschnitts |

Der Arena-Anfang muss auf 32 Byte ausgerichtet sein (und in der unteren Hälfte darf Bit 15 nicht gesetzt sein, damit ein einfaches `lis/addi` reicht). Mit `0x3400` Byte beginnt die Arena bei `0x80232400`.

Gescheiterte Alternativen:

- Überschreiben von „unbenutztem“ Sofdec-Code bei `0x800B6DC0` machte das Intro-Video kaputt (wird über einen berechneten Zeiger erreicht).
- Code im Stack-Bereich (`0x8021D000`) wird gelöscht, bevor `main` läuft.

Aufteilung unseres Mod-Abschnitts (zur Orientierung):

| Offset | Inhalt |
|---|---|
| `+0x000` | Systemsprache |
| `+0x080` | sprintf-Hülle für Stage-Varianten |
| `+0x180` | Musikauswahl |
| `+0x300` | Abschnitts-Stub (+ Aufruf der Pfadfahrten) |
| `+0x5F0`–`+0x5FC` | Variablen (Varianten-Flag, gewähltes Lied, Abschnittsliste, Fahrtenliste) |
| `+0x600` | Abschnittsgrenzen |
| `+0x800` | Musiktabellen und Namen |
| `+0x2000` / `+0x2400` | Pfadfahrt-Code / Auslöserlisten (x, y, z, Radius², Pfadnummer = 20 Byte) |
| `+0x2C00` | Kursmenü-Code, `+0x2D00` Grand-Prix-Code, `+0x2DD0` GP-Tabelle, `+0x2E00` Hauptmenü-Code, `+0x2FF0` Menü-Flag |
| `+0x3000` / `+0x3100` | Minikarten-Code / -Tabelle |

### 13.2 `_Main.rel` patchen

`_Main.rel` wird zur Laufzeit verschoben (US: unterhalb von `0x80800000` geladen, z. B. Modulbasis `0x80400D40` → Laufzeit = statisch − `0x3FF2C0` in einer Sitzung). **Im Mod-Code nie absolute REL-Adressen verwenden.** Techniken:

1. **Bestehende Relocation umbiegen:** ein `bl` zu einer DOL-Funktion (Modul 0, `R_PPC_REL24`, Typ 10) – Ziel der Relocation auf unseren DOL-Code setzen. Genutzt für `sprintf` und `ADXT_StartFname`.
2. **„add“:** ein modulinternes `bl` (ohne Relocation) bekommt eine neue Modul-0-REL24-Relocation in den DOL.
3. **„replace“:** ein beliebiger Befehl wird zu `bl` (`0x48000001`) plus neue REL24-Relocation in den DOL; der Haken führt den ersetzten Befehl selbst aus. Die Stelle darf noch keine Relocation tragen.
4. **„word“:** einfacher Befehlstausch ohne Relocation (z. B. `li r0,4` → `li r0,2`).

Die Relocation-Tabellen liegen je importiertem Modul vor; die Modul-0-Tabelle muss neu aufgebaut werden, wenn Einträge dazukommen (Opcodes 201 Nop, 202 Sektion, 203 Ende).

Innerhalb der Haken:

- **Ladeversatz aus LR:** `mflr r12` minus statische Adresse der Aufrufstelle + 4 ergibt den Modulversatz; diesen zu statischen REL-Adressen addieren.
- **bss-Variablen** des Moduls (`geGame_Mode`, `gpsPath`) findet man, indem man zur Laufzeit das relozierte `lis/lwz`- bzw. `lis/addi`-Paar eines bekannten Befehls dekodiert.
- **Register/CR beachten:** alle Register erhalten, auf die der folgende Originalcode baut (z. B. `r5` = Tasten bei `0x80939668`). Ist CR0 an der Hakenstelle noch in Gebrauch (Minikarte: `cmpwi` davor, `bne` danach), in CR7 vergleichen (`cmpwi cr7,…` / `beqlr cr7`). `addi rD,r0,imm` bedeutet `0 + imm`. Ein „replace“-Haken muss den überschriebenen Befehl auf dem Weg zurück in den Originalcode nachbilden.

### 13.3 Fehlersuche

- REL-Stellen über Befehlsmuster im US-REL finden (z. B. `lbz rX,0x347(r3)` + `lbz r0,0xD(r31)`; für den Laufzeitversatz nach `8BA30347` und dem Folgewort suchen).
- Modulbasis anzeigen: einmal von (Modulbasis − `0x80000000`) lesen; Dolphins „Invalid read from 0x00XXXXXX“ zeigt dann die Basis. statisch = PC − Basis + `0x80800000`.
- `dolphin-memory-engine` (Python) liest und schreibt ein laufendes Dolphin. Spielerdaten (Laufzeit): Spielerabstand `0x1080`, Position `+0xE8`, Luft `+0x984`, maximale Luft `+0x904 + Stufe × 0x38`, Stufenbyte `+0x102E`. Weitere Spielerfelder, die wir nutzen: `+0x1E4` Position (im Pfadfahrt-Code), `+0x5E6` aktuelles Kurssegment, `+0x5EC` Pfadzustand, `+0x1032` Gimmick-Zustand, `+0xA40` von `InitPlayer` gesetzt, `+0xC0` GP-Punkte. US-Laufzeit: `gpsMapPortal` lag bei `0x80608318` (REL so geladen, dass `MapNodePortalBlockClip` bei `0x8044A220` lag).
- Bildschirmaufnahme von Dolphin: den Desktop aufnehmen; das Direct3D-Fenster direkt aufzunehmen lieferte ein veraltetes Bild.
- Die PAL-Symbole aus `_Main.plf` helfen beim Finden von Funktionen; nach US übertragen, indem man denselben Code sucht.

---

## 14. Dolphin-HD-Texturen

Dolphin lädt Ersatzbilder aus `Load/Textures/<GameID>/` (Unterordner beliebig) anhand des Namens:

```
tex1_<w>x<h>[_m]_<Hash>[_<TLUT-Hash>]_<Format>.png / .dds
```

- `<Hash>` = XXH64 (Seed 0) der **rohen Texeldaten der Basisstufe**, so wie das Spiel sie lädt (gekacheltes GC-Layout, auf ganze Blöcke aufgefüllt).
- `_m`, wenn die Textur Mipmaps hat.
- Palettenformate (C4 = 8, C8 = 9, C14X2 = 10): zusätzlich XXH64 des **tatsächlich benutzten Palettenbereichs** (Einträge vom kleinsten bis zum größten benutzten Index, je 2 Byte).
- `<Format>` = GX-Formatnummer (z. B. `14` für CMPR).
- Die Berechnung lässt sich offline nachbauen: gegen ein vorhandenes Paket geprüft (Menü 48/56 Treffer, auch CMPR mit Mipmaps in Stage-Archiven). So lassen sich HD-Bilder für eigene Texturen erstellen, ohne sie vorher in Dolphin zu dumpen.
- Pakete werden über die Spiel-ID zugeordnet: eine Mod mit eigener ID braucht einen Ordner für diese ID oder eine Markerdatei `<GameID>.txt` in einem vorhandenen Paketordner (wir nutzen Letzteres).
- Welcher Ordner gewinnt, wenn mehrere Pakete denselben Namen enthalten, ist **nicht geprüft** (wir nehmen an: sortierte Reihenfolge, der erste gewinnt).

---

## 15. Kompatibilität mit SR Future

Wie SR Future (und DX) technisch funktionieren, soweit es fürs Zusammenleben wichtig ist:

- `_Main.rel` ist in DX 2.1 und Future 1.2 **byte-gleich mit der US-Fassung**. Ihre Änderungen werden zur Laufzeit von einem **Gecko-Codehandler** im DOL eingespielt: Handler im Datenbereich (`0x801066C0`), Codeliste im DOL-Textabschnitt T2 (`0x8021CFE0`, Abschnitt `0x8021CFA0`–`0x8022B300`), Einsprung bei `0x80006CCC`; die Stack-Grenze bei `0x80010008` ist auf `0x8022B300` verlegt. Die Codes sind überwiegend 32-Bit-Schreibbefehle und eingefügter Assembler.
- Die DOLs von Future und DX sind fast gleich (Future baut auf DX auf). TE 2.3 ist komplett umgebaut (DOL 4 MB) – mit diesem Ansatz **nicht kompatibel**.
- Future ersetzt alle Stage-Dateien, bringt Charakterdateien mit und entfernt Story-/Event-Daten; es liefert nur `TSGME` (englische Menüs), hat eine eigene Spiel-ID und eine FST mit Ordnern.

So vertragen sich unsere Patches damit:

- Unser Mod-Abschnitt (`0x8022F000`–`0x80232400`) überschneidet T2 nicht; er landet im nächsten freien Textplatz (T3).
- Keine unserer DOL-Stellen kollidiert mit Futures Bereichen; kein Future-Code liegt näher als ±`0x600` an einer unserer REL-Stellen, keiner in unserem Daten-/Mod-Bereich.
- Weil die REL unverändert ist, lassen sich unsere REL-Relocation-Patches unverändert auf Futures REL anwenden.
- Unterschiede beim Future-Build: keine Spracherkennung (nur `TSGME`), keine Hauptmenü-Änderungen, Menügrafik aus Futures `TSGME`, kein Videotausch.
- Stand: ein kombinierter Build startet und enthält Futures Charaktere; der vollständige Test im Spiel **steht aus**.

---

## 16. Bauanleitungen: Strecken ohne Spieldaten weitergeben

Ein Streckenordner enthält zwei Arten von Dateien:
- **Eigene Arbeit:** `route.json` (Kurslinie, Objekte, Abkürzungen), `bauplan.json` (welche Teile wo liegen), `nachschritte.json` und die selbst erzeugten Formen (`*.npz`).
- **Aus Spieldaten gemacht:** `level.bin`, `tex/`, `sky.png`, `menu_preview.png`, `spielkollision.*`, `weltenteile.json`.

Eine **Bauanleitung** (`*.boost`, ein Zip) enthält nur die eigene Arbeit und eine Liste der benötigten Bibliotheks- und ROM-Dateien mit SHA1-Prüfsumme. Wer sie lädt, baut die Strecke aus der eigenen Bibliothek nach.

In BOOST:
- **Speichern:** Knopf „Bauanleitung speichern“ an jeder Strecke. Die Datei landet unter `bauanleitungen/<ordner>.boost`.
- **Laden:** die `.boost`-Datei auf den Bereich „Strecken“ ziehen, oder „Bauanleitung laden …“ wählen. BOOST zeigt dann, was benötigt wird, was vorhanden ist, was in anderer Version vorliegt und was fehlt.

Kommandozeile: `python tools/bauanleitung.py export|import|pruefen …`.

### 16.1 Schritte nach dem Backen (`tools/rezept.py`)

`baukasten.bake()` macht aus dem Bauplan `level.bin` und `tex/`. Danach bearbeiten die Bauskripte die gebackene Strecke weiter: Kollisions- und Wassermarken, Schienen, Modelle und Flächen aus dem Strecken-Editor und das Himmelsbild.

Jede dieser Funktionen schreibt ihren Aufruf in `nachschritte.json`, und `bake()` beginnt die Liste neu. Argumente, die einem Eintrag in `route.json` gleichen, werden als Verweis gespeichert (`{"$route": "rail_paths"}`).

`rezept.abspielen(<ordner>)` führt „Backen + alle Schritte“ erneut aus. Bei Moonlit Canyon ergibt das eine bitgleiche `level.bin`.

**Achtung:** Bauskripte erzeugen heute teils andere Strecken als beim letzten Bau, weil der Code weiterentwickelt wurde. Für ältere Strecken darum nicht einfach neu bauen, sondern die Nachschritte nachtragen.

### 16.2 Fremde Dreiecke (`tools/herkunft.py`)

Einige Bauskripte kopieren Dreiecke aus Spiel-Levels in eigene Formen:
- Sturmkugel von Babylon Garden
- Teile der Egg Factory
- Kolosseum von Sand Ruins
- Eggman-Statue (SA2B)
- Schrein des Master Emeralds (SADX)

Jedes solche Dreieck trägt in der `.npz` drei Angaben:
- `herkunft_platz`: Nummer der Platzierung, -1 = eigenes Dreieck
- `herkunft_index`: Nummer des Dreiecks in der Quelle
- `herkunft_json`: je Platzierung die Quelle, eine 3×4-Matrix und die Regeln für uv und Farbe

Die Matrix wird beim Speichern per Ausgleichsrechnung bestimmt und geprüft (`fehler` = größte Eckabweichung).

In der Bauanleitung sind diese Dreiecke geleert. Beim Laden werden sie aus der Bibliothek des Empfängers wiederhergestellt. `python tools/herkunft.py [strecke]` prüft alle Formdateien.

### 16.3 Prüfungen

**Beim Speichern** läuft ein Probebau in `strecken/_bauanleitung_probe`. Dabei wird jeder gelesene Dateipfad mitgeschrieben, so entsteht die Liste der benötigten Dateien automatisch. Abbruch, wenn
- der Probebau keine bitgleiche `level.bin` ergibt,
- eine eigene Datei byte-gleich mit einer Bibliotheks- oder ROM-Datei ist,
- eine Pflichtdatei fehlt.

**Beim Laden** wird jede Datei geprüft:
- **fehlt:** Abbruch.
- **andere Version** (andere Prüfsumme): Warnung, die Strecke wird trotzdem gebaut.
- **Ergebnis:** Am Ende werden `level.bin` und Texturen mit den Prüfsummen des Absenders verglichen.

`spielkollision.*` und `weltenteile.json` entstehen wie immer beim ISO-Bau. `menu_preview.png` wird beim Laden neu gerendert.

Test Moonlit 2026-12-05: Export 105 KB. Import bitgleich, auch unter neuem Ordnernamen. Die daraus exportierten Stage-Dateien 2X/2XM/2XV sind SHA1-gleich mit denen des Originals.

### 16.4 Andere Spiele einlesen (`tools/spiele.py`)

Die Teile einer Strecke stammen oft aus anderen Spielen. Der Empfänger liest **seine eigenen** Spiele ein, im Bereich „Weitere Spiele“ oder per `python tools/spiele.py einlesen <iso | ordner>`:

| Spiel | Quelle | Bibliothek |
|---|---|---|
| Sonic Riders | US-ROM („US-ROM umwandeln“, `boost/convert.py`) | `original_*`, `_riders` |
| Sonic Heroes | GameCube-Abbild G9S?8P | `_heroes` (auch Teile von `seaside_hill`) |
| Shadow the Hedgehog | GameCube-Abbild GUP?8P | `_shadow` |
| Sonic Adventure 2 Battle | GameCube-Abbild GSN?8P | `_sa2b` |
| Sonic Adventure DX | GameCube-Abbild GXS?8P | `_sadx` |
| Sonic X Shadow Generations | Steam-Spielordner | `_gens`, `_shadowgens` |

Ablauf je GameCube-Spiel: Disc nach `work/iso/<spiel>/files` entpacken, `.one`-Archive (Heroes, Shadow) nach `work/<spiel>_one`, dann die Leser für Stufen, Modelle und Texturen, danach Katalog und Inhaltsverzeichnis. Die US-ROM landet in `extracted_us/` (files + sys), denn dort lesen ISO-Bau und Streckenwerkzeuge.

**Vergleich nach Inhalt:** Jede benötigte Datei steht in der Bauanleitung mit SHA1 **und** Inhaltsprüfsumme (`inhalt`):
- PNG: die Pixel (RGBA), unabhängig davon, wie Pillow/zlib die Datei schreiben.
- JSON: ohne Rechnerpfade (`source`).
- Sonst: die Bytes.

So reicht jede Region eines Spiels, solange die benötigten Teile gleich sind. Liegt eine Datei mit gleichem Inhalt an anderer Stelle der Bibliothek (`work/inhalt_index.json`), kopiert der Import sie an den erwarteten Ort, zum Beispiel `seaside_hill/tex/k1_umi02.png` aus `_heroes/s01/tex/`.

Fehlt etwas, nennt BOOST das Spiel: „Für diese Strecke brauchst du Sonic Adventure DX (GameCube)“. Die Bauanleitung enthält dazu die Liste `spiele` und den Menüplatz `platz`. Der Platz wird beim Import belegt, wenn er frei ist. Eine vorhandene Strecke kann beim Laden durch die neue Fassung ersetzt werden.

**Restabweichung:** `herkunft_rest` (float64) speichert je fremdem Dreieck „gespeichert minus wiederhergestellt“. Das sind Rundungsreste der Matrix, höchstens 0,05 Einheiten und keine Spieldaten. Erst damit ist der Wiederaufbau bitgleich; der Export bricht ab, wenn er es nicht ist.

**Fan-Mods:** Bauanleitungen verweisen nur auf Originalspiele. Moonlit Canyon nahm vier Texturen aus der SADX-Mod „Dreamcast Conversion“; sie kommen jetzt aus SADX GameCube (`_sadx/textures/WINDY01`).

### 16.5 Abgeleitete Bilder (`tools/abgeleitet.py`)

Manche eigenen Streckentexturen sind aus Spieltexturen berechnet: die Leuchtpflanzen in Mystic Jungle (`gl_*.png`,
aufgehellt und gesättigt aus Heroes stg10) und die Fackelflamme in Oasis Ruins (`flamme.png`, Alpha aus der
Helligkeit von Sand-Ruins `st05b_t_25`). Sie enthalten Spielpixel und kommen deshalb **nicht** in die Bauanleitung.
Die Build-Skripte tragen jeden Rechenschritt in `abgeleitet.json` im Streckenordner ein (Datei, Art, Quelle, Parameter).
Beim Export wird jedes Bild aus der Quelle neu berechnet und mit dem Original verglichen (Pixel gleich, sonst Abbruch).
Danach kommt nur der Schritt ins Manifest (`"abgeleitet"`), die Quelle in die Bibliotheksliste.
Beim Import berechnet BOOST die Bilder aus der eigenen Bibliothek. Bauanleitungs-Version 2.
Bestätigt (2026-12-05): Mystic und Oasis im leeren Probeprojekt bitgleich nachgebaut.
Rein prozedurale Bilder (`augen*.png`, `dh_*.png`, `blitz.png`, `sg_wolken.png`, `master_emerald_eigen.png`)
sind eigene Arbeit und bleiben als Datei in der Bauanleitung.

### 16.6 Zelda 64 einlesen (`tools/zelda64.py`)

Ocarina of Time und Majora's Mask (N64-ROM, jede Byte-Reihenfolge: .z64, .n64, .v64) nutzen dieselbe Engine.
BOOST erkennt sie am Spielcode im ROM-Kopf (`NZL?` und `CZL?` = OoT, `NZS?` = MM).
Alle Formate sind durch die zeldaret-Decompile-Projekte dokumentiert.

- **Dateitabelle:** dmadata, gefunden am ersten Eintrag (0, 0x1060, 0, 0). romEnd 0 bedeutet ungepackt, sonst Yaz0.
- **Szenen- und Objekttabelle:** liegen in der Datei „code“. BOOST findet sie am Inhalt: die längste Folge von
  (vromStart, vromEnd)-Paaren, die Dateien sind. Schrittweite 20 = OoT-Szenen, 16 = MM-Szenen, 8 = Objekte.
  Leere Einträge und bis zu 2 fremde Einträge in Folge sind erlaubt.
  - Fallstricke: In OoT ist jeder Szeneneintrag zugleich zwei Dateipaare (Szene und Titelkarte). In MM wird eine 8er-Tabelle mit Schritt 16 gelesen ebenfalls als gültig erkannt; diese Fehltreffer werden ausgeschlossen.
  - Die Objekttabelle beginnt mit dem leeren Eintrag 0; danach folgen gameplay_keep, field_keep und dangeon_keep.
- **Szenen:** Kopfbefehle 0x03 (Kollision), 0x04 (Räume), 0x07 (Keep-Objekt). Raumbefehl 0x0A ist das Raumnetz (Typ 0 und 2; Typ 1 = vorgerendert, übersprungen).
  - Segmente: 2 = Szene, 3 = Raum, 4 = gameplay_keep, 5 = field_keep oder dangeon_keep, 6 = Objekt.
- **Displaylisten (F3DEX2):** VTX, TRI1, TRI2, QUAD, DL, ENDDL, Texturbefehle, MTX.
  - G_BRANCH_Z (0x04, Ziel aus RDPHALF_1): Detailstufen; BOOST nimmt die nahe, detaillierte Stufe. Ohne das fehlte Termina Field zu zwei Dritteln.
- **Texturen:** RGBA16, RGBA32, CI4 und CI8 (Palette RGBA16), IA4, IA8, IA16, I4, I8; linear gespeichert, nicht in Kacheln wie beim GameCube.
  - Segment 8 und höher (animierte Texturen, Augen) ist nicht lesbar; diese Flächen bleiben ohne Textur.
- **Modelle:** je Objektdatei
  - Skelette: Gliedertabelle mit Kind und Geschwister, Gelenkposition und Displayliste.
  - Grundhaltung: aus Bild 0 der ersten passenden Animation in derselben Datei. Bild 0 liest bei statischen wie animierten Werten frameData[index]. Gelenkmatrix = T · Rz · Ry · Rx.
  - Flex-Skelette: G_MTX 0x0D000000 + 0x40·k = k-tes Glied mit Displayliste.
  - Einzelne Displaylisten: gültige Befehlsfolgen bis ENDDL, die nirgends aufgerufen werden.
  - Link selbst hat seine Animationen in einer eigenen Datei und liegt deshalb ohne Pose.
- **Namen:** Szenen und Objekte heißen wie in den Decompile-Tabellen (zeldaret `object_table.h`, `scene_table.h`), gespeichert in `tools/zelda64_namen.json`, z. B. `szene_51_hyrule_field`, `objekt_014_link_boy`. Die Zahl der Einträge passt genau zu den ROMs (OoT 402 Objekte und 110 Szenen, MM 643 und 113). MM-Szenen tragen die internen Namen (Termina Field = `00keikoku`). Die OoT-Testszenen 0x65 bis 0x6D fehlen in der PAL-GC-Fassung.
- **Ausgabe:**
  - Orte: `strecken/_oot` und `_mm/szene_XX[_name]` (Optik) und `…_kollision` (Kollision).
  - Modelle: `models/objekt_XXX`, Texturen: `textures/objekt_XXX/`.

Bestätigt (2026-12-05, Draufsicht): Hyrule Field (OoT 0x51) und Termina Field (MM 0x2D).
Bestätigt (Ansicht): Figuren in Grundhaltung, z. B. Skulltula, Stalfos, große Fee.

### 16.7 GameCube-Discs mit Nintendo-Standardformaten (`tools/gc_nintendo.py`)

BOOST nimmt jetzt **jede GameCube-ISO** an.

- **Festes Spiel:** Super Mario Sunshine (`sms`), Wind Waker (`tww`), Twilight Princess (`tp`) und Mario Kart Double Dash (`mkdd`) haben feste Einträge, aber nur mit der Original-ID (Hersteller 01).
  - Gleicher Spielcode mit anderem Hersteller, z. B. GMSE04 = Super Mario Eclipse: Das ist eine Mod. Sie wird als eigene Quelle `mod_<id>` eingelesen, mit dem Titel „… (Mod von …)“, und nie mit dem Original vermischt. Mods sind die Arbeit anderer: nur lokal nutzen, nichts davon veröffentlichen. Eine Bauanleitung mit Mod-Teilen braucht beim Empfänger dieselbe Mod.
  - Mods mit unveränderter ID (z. B. Double Dash Extended) erkennt BOOST nicht.
- **Andere Discs:** Sie bekommen den Schlüssel `gc_<id>` und den Titel aus dem Disc-Kopf. Eingetragen werden sie in `strecken/weitere_spiele.json`.
- **Ablauf:** Disc entpacken → alle Dateien durchgehen.
  - Yaz0 (auch mehrfach) und RARC (auch verschachtelt, Twilight Princess) werden geöffnet.
  - Texturen: BTI, TPL und TEX1 in J3D-Modellen. Der GX-Dekoder ist mit numpy umgesetzt (I4, I8, IA4, IA8, RGB565, RGB5A3, RGBA8, C4, C8, C14X2, CMPR).
  - Modelle: J3D (BMD/BDL)
    - INF1: Baum aus Gelenken, Materialien und Formen.
    - JNT1: Ruhehaltung, Matrix = T · Rz · Ry · Rx · S.
    - DRW1: Zeichenmatrix = Gelenk; bei Hüllen (EVP1) liegen die Punkte schon im Modellraum.
    - SHP1: Pakete mit Matrixtabelle, PNMTXIDX / 3 = Platz.
    - VTX1: Positionen, Farbe 0, UV 0.
    - MAT3: Eintrag 0x14C Byte, Textur-Index bei +0x84, Materialfarbe bei +0x08.
- **Orte:** Stufenmodelle werden zusätzlich als Ort geschrieben: Sunshine `map/map/map.bmd`, Wind Waker `bdl/model*.bdl`, Twilight Princess `bmdr/room.bmd`, Mario Kart `*_course.bmd`.
- **Namen:** Texturnamen tragen Archiv und Modell als Vorsilbe, damit sie im Spiel eindeutig sind.
- **Grenzen:**
  - Spiele mit eigenen Engines (Mario Party, Metroid Prime, Melee, Luigi's Mansion …) liefern nur das, was in diesen Formaten vorliegt, oft nur wenig.
  - Kollision: siehe 16.9.

Bestätigt (2026-12-05, Draufsicht): Sunshine Delfino-Platz, Bianco Hills, Ricco Harbor; Wind Waker Insel Präludien (sea Room44); Twilight Princess Hylianische Steppe (F_SP121); Mario Kart Luigi Circuit.

| Spiel | Orte | Texturen | Dauer |
|---|---|---|---|
| Sunshine | 108 | ~24.000 | 3,5 min |
| Wind Waker | 647 | ~13.500 | 2 min |
| Twilight Princess | Raummodelle `bmd?/model*.bmd` in `Stage/*/R*.arc` | ~16.500 | 3,5 min |
| Mario Kart DD | 48 | ~5.400 | 40 s |

### 16.8 Original oder Mod: Spiel-ID plus Prüfsumme

- **Prüfung:** Jede GameCube-Disc wird beim Einlesen über ihre SHA-1 (ganze ISO) mit der Redump-Liste verglichen (`tools/gc_redump.json`).
  - Die Liste stammt aus „Nintendo - GameCube - Datfile (2019)“ von redump.org und enthält nur Namen und Prüfsummen, keine Spieldaten.
  - Die Prüfsumme wird je Pfad, Größe und Datum in `work/pruefsummen.json` gemerkt; die erste Berechnung dauert ein paar Sekunden.
- **Treffer = Original:** Ein bekanntes Spiel wird mit seinem festen Schlüssel eingelesen, jedes andere als `gc_<id>`.
- **Kein Treffer = Mod oder veränderte Disc:** Sie wird als eigene Quelle `mod_<id>_<sha1[:8]>` eingelesen, mit dem Titel „… (Mod von …)“ oder „… (veränderte Disc)“. Mods sind erlaubt; sie werden nie mit dem Original vermischt.
  - Mods mit derselben ID trennt die Prüfsumme sicher: Riders DX und Riders US, Double Dash Extended und Mario Kart DD, Eclipse und Eclipse Co-op.
- **Riders-Grundlage** („ROM wählen“): Sie muss die unveränderte US-Disc sein. GXEE8P mit fremder Prüfsumme (z. B. Riders DX) wird abgewiesen.
- **Vorsicht:** Eine schlechte Sicherung oder ein gekürztes Abbild gilt ebenfalls als „verändert“.

Getestet (2026-12-05): Originale Riders US, Sunshine, Mario Kart DD, Luigi's Mansion, Heroes, Wind Waker und Twilight Princess wurden erkannt. Riders DX, SR-Future, Double Dash Extended (zwei Fassungen), Eclipse und Eclipse Co-op wurden als Mod erkannt.

### 16.9 Kollision aus GameCube-Spielen

Jede Kollisionsdatei wird zusätzlich als Ort `<name>_kollision` geschrieben. Jedes Dreieck bekommt als Material die Oberflächenart `kol_xxxx`; die Farbe wird daraus abgeleitet.

| Spiel | Datei | Aufbau |
|---|---|---|
| Mario Kart DD | `.bco` (Kennung „0003“) | Kopf +0x20/+0x24/+0x28: Dreiecke, Punkte, Ende. Dreieck 0x24 Byte: u32 a, b, c; Oberfläche bei +0x18, Variante bei +0x19 |
| Sunshine | `map/map.col` | u32 Punkte, Punkt-Offset, Gruppen, Gruppen-Offset. Gruppe 0x18 Byte (u16 Oberfläche, u16 Anzahl, …, u32 Index-Offset); Dreiecke u16×3 |
| Wind Waker | `dzb/room.dzb` | u32 Punkte und Offset, Dreiecke und Offset. Dreieck 10 Byte (u16 a, b, c, Eigenschaft, Gruppe) |
| Twilight Princess | `kcl/room.kcl` | KCL-Prismen 0x10 Byte (Höhe, Punkt, Flächen- und drei Kantennormalen, Art). Ecken: A = Kante1 × Fläche, B = Kante2 × Fläche; v2 = p + B·h/(B·Kante3), v3 = p + A·h/(A·Kante3) |

Bestätigt (Draufsicht): Dino Dino Jungle, DK Mountain, Pilz-Brücke und Regenbogen-Boulevard. Die Streckenform ist klar erkennbar.

### 16.10 Zweites Strecken-Set: Befahrbarkeit und Luft (Nacht 05./06.12.2026)

**Start und Rundenzähler.** Der Board-Sprung beim Start ist derselbe Mechanismus wie der Rundenzähler. `Action_Start` (PAL `0x80872A6C`) lässt den Fahrer in Zustand 2 laufen, bis Spieler+0x102A ≠ 0 ist. Das setzt nur `ChackStartGoal` (PAL `0x8089F998`). Es feuert beim Wechsel vom letzten Segment (Parameter = Kopf+0x14) auf Segment 0. Ein letztes Segment der Länge 0 (letzter Routenpunkt = Startpunkt) ergibt also: kein Board und keine gezählte Runde. `schliessen()` verteilt die Punkte jetzt in gleichen Schritten. Ein schräges Startfeld lässt die Fahrer vor GO über die Linie rutschen (Board + Torschock `Action_StGateDamage`). `flacher_start()` verschiebt deshalb den Start, bis 25/50 hinter der Linie höchstens 0,3 und 75 dahinter höchstens 1,5 höher liegen.

**Wände.** MKDD-`.bco` hat keine senkrechten Dreiecke. Wände sind Kanten ohne Nachbardreieck plus steile Hänge (ny 0,25–0,5). `wand_dreiecke()` macht daraus Wandstreifen (40 hoch, 6 tief). Exporter-Flag 16 = Wand unabhängig von der Neigung. Riesendreiecke (Kanten bis 1351) werden auf höchstens 40 Einheiten geteilt (`teilen`). Wo die Strecke über sich selbst läuft (Spirale), begrenzt `wo` je Routenpunkt die Wandhöhe.

**Höhenprofil statt Sprungfahrten (Sunshine/Zelda).** `fahrprofil()` sucht alle 3 Einheiten den Boden auf der aktuellen Ebene. Kurze Senken (≤ 140, ≥ 4 tief) werden überbrückt, vor Stufen liegen Rampen mit Steigung ≤ 0,53. Ein sichtbares Band nutzt die Straßentextur.

**Luft (`tools/set2_extras.py`).** Die Karten behalten ihre Geometrie, darum gibt es keine neuen Straßen. Alles liegt auf oder neben dem Kurs:

| Element | Anzahl je Strecke | Umsetzung |
|---|---|---|
| Trickrampen | bis 4, abwechselnd weit/hoch | Routenfeld `ramps` + `ramp_kickers`, sichtbarer Keil (orange) |
| Fliegerampen | bis 2 | Typ 0x11 (flache Platte, Korrektur 15.12.) am Rand, Dash-Ringe 29/46/59 geradeaus (12 hoch), dann alle 40 entlang des Kurses |
| Grind-Schienen | bis 2, je 340 lang | Pfadgruppe 0xCA am Rand, Metal-City-Stange 1,2 über dem Boden; nur bei Steigung ≤ 0,5 und ≤ 8 über der Mitte |
| Power | 60–85 Fässer | 0x822 v0 aus Splash Canyon (`src 2`), Reihen à 5 am Rand alle 160 |
| Schilder | 0x802 | 0 Speed, 1 Fly, 2 Power, vor den Elementen |

Im Spiel noch nicht geprüft.

### 16.11 Strecke aus einem Spiel: eigene Wegpunkte auf einer Karte (`tools/karte_aus_spiel.py`, 2026-12-09)

**Wozu.** Jeder Ort der Bibliothek kann die Grundlage einer Strecke sein, auch ohne eigene Fahrlinie (Wind Waker, Sunshine, Zelda). Im BOOST-Dialog „Neue Strecke“ heißt das „Aus einem Spiel (eigene Wegpunkte auf einer Karte)“. Es öffnet das Fenster `Karte-aus-Spiel.html`.

**Ablauf.**
1. Ort suchen. Die Liste zeigt alle Orte der Bibliothek, gruppiert nach Name, mit Dreieckszahl.
2. BOOST erstellt eine Draufsicht, Farbe = Höhe.
3. Wegpunkte klicken (einfügen, ziehen, löschen, beschriften).
4. „Prüfen“ folgt dem Boden zwischen den Punkten. Es liefert Länge, Maßstab für die Wunschlänge (Standard 3600 Riders), Höhenunterschied, Lücken, Kanten, sehr steile Stellen und Wasserabschnitte, dazu ein Prüfbild mit Höhenprofil.
5. „Anlegen“ schreibt `strecken/<ordner>/spiel_quelle.json`, `verlauf.json` und `verlauf_linie.json`, nimmt einen freien Platz und baut. Danach öffnet sich der Strecken-Editor.

**Bauen.** `konfig()` erzeugt eine Bau-Einstellung für `tools/build_set3.py` (Optik, Kollision, Wasserebene, Lückenband, Rampen und Luft wie beim dritten Set). „Neu bauen“ in BOOST erkennt `spiel_quelle.json` und ruft `karte_aus_spiel.py <ordner>` auf. Die Bauanleitung enthält nur Spiel und Ortsname, keine Spieldaten.

**Gesichert.**
- Höhenwahl: Je Schritt (Länge/1500) wird der Boden genommen, der der vorigen Höhe am nächsten liegt (innerhalb 4 % der Länge). Wasser zählt nur, wo kein Land darüber liegt. Kein Boden: Lücke. Sprung größer als ein Schritt: Kante.
- Wind Waker: Die Kollisionsdateien nummerieren ihre Materialien nur durch (`kol_0000` …). Die Wasser/Boden-Trennung über `kol_01`/`kol_06` gilt dort nicht, deshalb wird die Kollision roh übernommen (`kol_roh`). Riesige Meeresboden-Dreiecke (> 20000) fallen weg.
- Wind Waker, Meer-Räume: Die Modelle liegen im Raum-Koordinatensystem, die Kollision in Weltkoordinaten. Raum n liegt bei `((n-1) % 7 - 3, (n-1) // 7 - 3) × 100000` (x, z). Geprüft an Windfall (Raum 11, z −200000) und Outset (Raum 44). `versatz()` verschiebt die Optik. Andere Spiele: Verschiebung nur, wenn die Mittelpunkte von Optik und Kollision weit auseinander liegen.
- Das Meer zeichnet in Wind Waker ein eigener Renderer, es steckt in keinem Raummodell. BOOST legt eine flache Wasserfläche (`wasser_ebene`) mit der Wellentextur aus `res_Object_Title` an. Graue Texturen werden blau eingefärbt.

- Treppen (`"glatt": [[a, b]]` im Verlauf, Wegpunktpaare): `build_set3` legt die obere Hülle des Bodenprofils plus 1 als befahrbare Fläche über die Stufen und nimmt die Stufendreiecke darunter aus der Kollision. Die Fläche steigt höchstens 0,45 (beginnt dafür früher); entfernt wird nur Kollision unter der wirklich liegenden Fläche (zwischen ihren Enden, nach dem Zerteilen), dazu steile Stücke bis 15 über ihr. Im Spiel geprüft: Windfall kommt am 09.12. ins Ziel (Runden 85/90/92 s); oben an der Treppe fielen Fahrer noch seitlich ab. Ursache: Am Knick der Linie klappte das Band auf der Kurveninnenseite über (zwei Bandstücke 1–3 übereinander, Fahrer gerieten unter das obere). Seit 09.12. abends dreht die Seitenrichtung des Bands bei Treppen-Strecken weich (`build_set2.rampen(weich=True)`: Richtung glätten, bis die Innenkante überall vorwärts läuft). CPU-Test danach: Runden 83/81/84 s, an der Treppe kein Absturz mehr (vorher 89 Rücksetzer), 8 Rücksetzer bleiben an der Westklippe (Punkt 112/113).

**Vermutet / offen.** Treppen werden noch nicht zu Rampen geglättet, Objektbrücken (z. B. Hängebrücke Outset) fehlen in der Kollision und werden nur vom Lückenband überbrückt. Windmühlenflügel und andere Objekte fehlen. Im Spiel noch nicht geprüft.

**Nachtrag CPU-Testläufe 09.12.2026 (Exporter, gesichert durch Testläufe):**
- Seitenwände (`KANTEN_WAND`, `_edge_widths`): Die Korridorwand steht dort, wo der Boden seitlich abbricht, statt fest bei `wl`/`wr` (Mindestabstand 7). Vorher fielen Fahrer zwischen Fahrbahnkante und Wand (Mushroom Gorge, Rooftop).
- Wiedereinsetzen vor der ersten Runde geschieht auf Höhe des Starttors (0x7D0). `build_layout` hebt das Tor auf die höchste Fahrbahn im Startanlauf (+0,5). Bianco: Tor 2,2 unter der Fahrbahn, Endlosschleife.
- Rundenkurs: Letzte Kurspunkte neben oder vor dem Start werden weggelassen. Der Schlussabschnitt muss von hinten auf die Linie führen, sonst gibt es kein Board.
- Die Kurslinie anzuheben ändert das Wiedereinsetzen nicht und zieht die Linie auf höhere Stockwerke (City in the Sky, Oasis). Deshalb ist das abgeschaltet.

## Persona 5 Royal (PC) als Quelle – 12.12.2026

- Werkzeug `tools/p5r.py` (eigener Code): `list`, `extract`, `info`, `import`.
- **CPK:** Die Dateien in `D:\Steam\steamapps\common\P5R\CPK\BASE.CPK` liest `tools/cpk.py`.
- **Verschlüsselung (gesichert):** Verschlüsselt sind nur Dateien, deren TOC-`UserString` `CRI_CFATTR:ENCRYPT` lautet. Das sind 13.333 Dateien, vor allem GMD, GFS, EPL, BIN und DDS. Die gespeicherten Bytes 0x20–0x420 sind per XOR mit den 0x400 Bytes dahinter verknüpft. Sie werden vor dem CRILAYLA-Entpacken entschlüsselt.
- **Modelle:** Atlus GFD, siehe Kopfkommentar in `p5r.py`. 207 von 215 Mementos-Dateien lesen sich vollständig.
- **Texturen:** In den GFS-Dateien stecken nur 8×8-Platzhalter. Die echten Texturen liegen in `MODEL/FIELD_TEX/TEXTURES/TEX<feld>_00_00.BIN` (Atlus-BIN: 0x100-Kopf mit Name + u32-LE-Größe, 64-Byte-Ausrichtung; DDS DXT1/5).
- **Mementos:** Felder F090 (gemeinsam) und F091–F095 (5 Themen). Bauteile 200–241 sind Gang-Kacheln auf einem Raster von 3200 Einheiten (cm). Knoten `atari*` sind die Kollisionshüllen (vermutet).
- **Bibliothek:** Teile liegen in `strecken/_p5r/mementos_<feld>`. Plan: `work/mementos/Plan_Mementos.md`.
- **Kacheln (gemessen 12.12.):** Zellen 3200×3200 um den Ursprung. Öffnungen mittig, 1200 breit, Boden auf 0 oder 300.
  - Gerade 206/209 (N0 S0), Rampe 210 (N0 S300), Kurve 220 (N0 W300), Kurve 221 (N300 W0). Kurven wechseln also immer die Höhe.
  - T-Stücke 230–232 und Kreuzungen 240/241 haben gemischte Höhen. Dazu kommen die Hallen 205/213 und der Ruheraum 160.
  - **206 und 204 sind Sackgassen:** Am S-Ende steht eine Abschlusswand, sichtbar und in der Kollision. 204 hat zusätzlich ein Objekt im Gang. `build_mementos.versperrt()` entfernt solche Flächen vor benutzten Öffnungen.
  - Materialien ohne Textur: `black` (schwarze Hülle) und `code` (die schrägen Leuchtadern an den Wänden).
- **Strecke:** `tools/build_mementos.py`. Das Skript setzt die Kacheln (Liste KURS) zu einem Rundkurs zusammen, löst Drehung und Höhe und färbt je Thema über Punktfarben. Daraus entstehen Optik, Kollision und Mittellinie. Danach ruft es `build_set3.bauen()` mit eigenem Streckenwörterbuch auf; build_set3 selbst bleibt unverändert. Maßstab 1/14,3: Gang 1200 cm = Korridor 2×42.
- **Spieltest 12.12. (Strecken-Karte, 7-5 mit Rundenwechsel):** Wechsel Spur 1 → 2 gesichert. Danach drei Korrekturen:
  - **CPU-Steckstelle bei Riders (895, −21, 275) = p5r (12786, −300, 3929), Zelle (4,1), Kachel 209:** Ursache ist ein Deko-Objekt („オブジェ“) mitten im Gang samt Kollisionskeil (0 → 500 cm hoch). Lösung: `im_fahrraum()` entfernt steile Flächen nahe der Fahrlinie (< 420 cm waagrecht, Linie + 60 … + 320 cm), für alle befahrbaren Zellen inklusive Gabelung. Danach ist im Fahrraum keine steile Kollision mehr (geprüft offline, im Spiel noch nicht).
  - **Schwarze Flächen:** Schatten-Decals `f090_shadow_*` (im Original multipliziert) und Leuchtkarten `light_glow` (additiv) erscheinen in Riders deckend. Beide fallen weg.
  - **Lila Hülle zersplittert:** Die ungedeckelten Knochenbögen nahmen 26k von 30k. Jetzt bekommen die Bögen 12k (eigenes Teilbudget), die ganze lila Hülle 40k, rot und grün je 20k. Das geht, weil je Kamera nur eine Karte gezeichnet wird und die Hauptkarte leer ist. Rote Flecken in Lila sind Original (f090_blood_vessel).
  - Je Kamera zeichnet das Spiel nur EINE Karte. Alles Sichtbare muss deshalb in jeder Hülle stecken (Strecken-Karte, WISSEN 10.28).
- **Roboter auf Stufe 7, Ursache im Code (13.12., gesichert):** Die Roboter lesen ihren Modellzeiger aus festen gsStObj-Feldern, die SetArchiveBinary füllt.
  - 0x1B6C nutzt +0x64/+0x68. Dort liegen die Rundenwechsel-Karten (GetSet_Map +0x50/5C/68/74/80 + 4·i).
  - 0x1CFC nutzt +0x9C..+0xB0. DrawMap07_15_Task schreibt jedes Bild +0x98/+0x9C, und die DD-Gruppe 0x2B05 schreibt +0xA0..+0xB4.
  - Patch (12 Wörter): 0x1CFC auf die freien Felder +0x124/128/12C/130/16C/170 umleiten. Tabelle in der Notiz mementos_roboter_patch.md (Notizordner der Hauptsitzung).
  - Einbau in patches_us.py durch die Strecken-Karte steht aus.
  - Patch eingebaut (Strecken-Karte, patches_us COLDROBO_WORDS, 13.12.). Die Testkopie lädt auf 7-5 und fährt ins Ziel. Gegenproben: Oasis 5-3 und Ice Factory laufen (gesichert).
  - Die Schatten sind wieder im Hauptstand (0x1CFC, Standard an, abschalten mit MEMENTOS_SCHATTEN=0). Wie sie aussehen und wie Treffer wirken, ist im Spiel noch nicht geprüft.
  - 0x1CFC lädt mit Patch, bleibt aber unsichtbar (gesichert, Lauf der Strecken-Karte). Ursache laut Code (vermutet): Gezeichnet wird über ein Vertex-Animations-Arbeitsobjekt aus Original-Modell + GNV, das angehängte Modell fehlt darin.
  - Daher Patch 2 EGGROBO (5 Wörter): 0x1B6C von +0x64/+0x68 auf +0x144/+0x148 umleiten. Tabelle in mementos_roboter_patch.md.
  - Mementos nutzt wieder 0x1B6C. Der Hauptstand bleibt ohne Schatten (MEMENTOS_SCHATTEN=0), bis der Patch drin ist.
  - Werkzeug: Die PAL-_Main.rel wurde aus der PAL-ISO nach extracted/files gezogen, damit tools/plfsym.py wieder läuft.
  - 0x1B6C mit EGGROBO lädt, bleibt auf 7-5 aber unsichtbar (13.12.). Speicherlesung der Strecken-Karte (gesichert):
    - Es gibt 6 Tasks mit Portal 0x41, die Lagen stimmen, gsStObj+0x144/+0x148 sind gesetzt.
    - Auf 5-3 sind die Geister sichtbar und kommen aus +0x144.
  - Archivvergleich 5X/7Z (gesichert): Modellkopf, Mesh-Sätze, Materialien und DL-Format sind gleich. Vertexfarben 255, Texturen deckend. iOnly/iMutiViewDrawObjEggRoboT fragt die Stufe nicht ab.
  - Gegenprobe offen: test_geist_7_5 (Geistermodell auf 7-5) und test_schatten_kurz (kurze Texturnamen, Höhe 4, mittig).
  - Gegenproben (gesichert): Auch das Geistermodell ist auf 7-5 mit Rundenwechsel unsichtbar. Ohne Rundenwechsel sind Schatten, Ringe und Items sichtbar (die Karte bleibt dann schwarz). Ursache: Stufe 7 + Rundenwechsel, nicht das Modell.
  - Vermutet: Die Objekt-Portalprüfung fällt durch, mit Rundenwechsel fehlen auch Ringe/Items. Live-Probe angefragt (Task+0x18 = 0x3F bzw. gpsObjPortal = 0).
  - Portalprobe (gesichert): Mit Rundenwechsel ist gsaObjPortalType = C,B,A (gpsObjPortal = Karten-Portaldatei mit 'B'-Box). Objekte mit 'A' bleiben unsichtbar, auch Ringe und Item-Boxen. Mit gpsObjPortal = 0 sind alle sichtbar. Lösung: Objekt-Buchstabe 'B' bei Rundenwechsel (Export, angefragt).
- **7-5 lädt nicht mit Roboter-Schatten (12.12. 21:50, Gegenproben der Strecken-Karte):**
  - Mit den 6 Objekten 0x1B6C lädt das Rennen nicht, auch ohne Modelltausch (Original-Robotermodell). Ohne sie lädt es (gesichert).
  - Die Dateigröße ist nicht die Ursache: look1 (4,51 MB) lädt, der Roboterstand (4,36 MB) nicht (gesichert).
  - Vermutet: Der Roboter beißt sich mit dem Rundenwechsel-Aufbau (0x67/0x6C statt 0xA7-Karte) oder ihm fehlt auf Stufe 7 etwas.
  - Diagnosekopie ohne Rundenwechsel: work/mementos_strecke/test_roboter_ohnezone.
  - Spur (vermutet): 0x1B6C hat das untere Byte 0x6C, wie die Kartengruppen 0x6C des Rundenwechsels. Oasis hat keine 0x6C-Gruppe.
  - Gegenmittel: Ice-Factory-Roboter 0x1CFC (src 11, Variante 20, par [25, 55, 3] wie das Oasis-E-1000). build_mementos nutzt ihn jetzt.
  - Testkopie: work/mementos_strecke/test_roboter_1cfc (mit Rundenwechsel). Probe-Export offline ok, 4,37 MB.
  - Ladetest 0x1CFC (12.12. ~22:10): lädt ebenfalls nicht (gesichert). Die 0x6C-Vermutung ist damit wohl falsch.
  - Neue Vermutung: Eine kopierte Robotergruppe verträgt sich nicht mit dem Rundenwechsel-Aufbau, oder Kopien gehen auf Stufe 7 generell schief.
  - Nächster Schritt: Diagnosekopie test_roboter_ohnezone laden.
  - Der Hauptstand ohne Schatten lädt als Schnellwechsel 7-5 und geht in die ISO.
  - Bis zur Klärung baut build_mementos die Schatten nur mit MEMENTOS_SCHATTEN=1 ein.
- **Schatten als Roboter-Hindernisse (12.12. abends, Nutzer über die Hauptsitzung: „Roboter-Logik wie in 5-3 für die Geister“):** In route.json stehen jetzt 6 Objekte 0x1B6C (SetTask_EggRoboT), src 3 (Gruppe aus Egg Factory), Variante 10, par [15, 10, 3] wie die Oasis-Geister, markiert mit `mementos_schatten`. Dazu kommt ein `model_swaps`-Eintrag mit `kind` „level“ und der Quelle `_p5r/schatten_sym900`: das hängende SYM900-Modell, 1995 Dreiecke, 3 Texturen, Höhe 9 Riders (1,8 m), `centre` false (Füße am Ursprung).
  - Yaw = atan2(−t) gegen die Fahrtrichtung; ob das Robotermodell nach +z blickt, ist ungeprüft.
  - Bremsflächen (`kollision_zusatz`) und die Schatten in den Hüllen sind entfallen.
  - Offline: object_swap.place/swap auf die Stufe-3-Gruppe klappt (1 Gruppe 0x1B6C).
- **Lauf look2 (12.12. 18:32), Befund und Behebung:**
  - Ein Schatten ist auf 18-33-01 zu sehen, aber durchlöchert: Der Alphakanal der Figurentexturen ist keine Transparenz. Die Texturen sind jetzt deckend.
  - Schwarz unter den Fahrern in Lila: Nach dem Verkleinern fehlte der Hülle der Boden in Zelle (6,1) und an der Startgeraden. Die Bibliothek hatte ihn noch; geprüft per Punkt-in-Dreieck je 150 cm der Linie gegen den Kollisionsboden.
  - Lösung: Boden in Gangnähe (flach, ±40 cm am Kollisionsboden, < 700 cm von der Linie) bekommt ein eigenes Teilbudget (Rot 5k, Grün 5k, Lila 7k). Danach keine Lücke mehr in allen drei Hüllen.
- **Schatten mit hängenden Armen + Bremse (12.12. spät, Nutzer):**
  - **Skelett SYM900, gesichert gemessen:** Je Punkt 4 Gewichte (f32, Summe 1), dann 4 Indizes (u8) in umgekehrter Reihenfolge. Damit liegen die Punkte im Median 22 cm vom Gelenk des Hauptknochens, in der Lesereihenfolge 96 cm. Knochen werden über die Gelenklage den Knoten zugeordnet: inverse Bindungsmatrix (Zeilenform) invertiert, (x, z, -y), trifft die Knoten auf 0,0 cm. Die u16-Knotennummern der Datei zählen anders als unsere Knotenliste.
  - **Haltung:** Oberarme samt Nachfahren um die Schulter gedreht, sodass der Arm 72° nach unten zeigt (Rodrigues). Danach je Schatten auf 1200 Dreiecke verkleinert, 6 Stück.
  - **Bremse:** In route.json steht der Block `kollision_zusatz` mit Typ 3 (Offroad), 500 × 320 cm unter jedem Schatten, 2 cm über dem Kollisionsboden. Koordinaten wie die Hüllen (P5R-cm, ohne LIFT). Der Exporter (export_seaside, Strecken-Karte) muss den Block noch übernehmen.
- **Schatten = Modell SYM900 (12.12. spät, Nutzer mit Bild: „keine Wolken“):** `MODEL/CHARACTER/ENEMY/SYMBOL/SYM900.GMD` ist der Feld-Schatten in Mementos: Körper haikai_mementos, Masken, Mittelmaske lasdan_kamen mit türkisen Augen. SYM901 ist die Royal-Fassung mit Tentakeln; SYM5xx/6xx sind Palast-Schatten, SYM100 ein Klecks, SYM200 der Schnitter.
  - p5r.py liest jetzt gewichtete Netze. **Gesichert über das Bytebild:** Vor den Dreiecken steht kein Zählfeld; je Punkt folgen nach den Attributen 20 Byte Gewichtsdaten (Kandidaten werden geprüft). Gewichtete Punkte liegen im Bindungsraum mit Z oben, daher (x, z, -y); starre Teile laufen über die Knotenmatrix. Ergebnis: T-Pose, 208 cm hoch.
  - **In der Strecke:** 6 Stück, je auf 900 Dreiecke verkleinert, auf den Gleisen, Blick gegen die Fahrtrichtung, ohne Kollision. Ohne Leuchthüllen und Augen-Lichtkegel.
- **Look nach Nutzer-Videos (12.12. spät):** Vertexfarben werden aus den Videos gemessen (Median der Standbilder für Wand, Decke und Boden, geteilt durch die mittlere Texturhelligkeit). Grün ist damit gelb-oliv. Grüne Leuchtlinien sind jetzt rot.
  - **Eigene Gleise:** Zwei Gleise, Schienen bei ±220/±420 cm, Schwellen alle 150 cm; Höhe aus der Kollision in Gangmitte. Die Originalgleise am Boden sind raus, denn das Verkleinern machte sie zu Klumpen, und in Lila fehlten deshalb die Knochen.
  - **Schatten:** 25 magenta Partikelwolken, je drei gekreuzte Flächen, ohne Kollision.
  - **Weg sind:** Wurzel-Decals flach am Boden (schwarzes Band in Rot), fremde Requisiten und Blutgefäße in Lila.
  - **Hüllen:** Rot 30k, Grün 30k, Lila 40k Dreiecke.
  - Die P5R-ENV-Werte (ENV029x) passen bei Lila nicht zum Video und sind deshalb nicht verwendet.
- **Umbau 12.12. abends (Nutzer: Maßstab, Sackgassen als Verzerrung, Verzerrung vor dem Ziel, schiefer Start):**
  - Maßstab 20 cm je Riders statt 14,3: Der Gang hat jetzt 60 statt 84 Riders, Richtwert, im Spiel prüfen (`MEMENTOS_CM`).
  - Neuer Verlauf mit 22 Zellen, Runde 3299 Riders: Gabelung, Kreuzung 241 mit zwei Stichgängen.
  - Start und Ziel liegen auf flacher Geraden (2,0)/(1,0). **Gesichert:** Vorher lag der Start in einer Kurve, und jede Kurve steigt 300 cm, deshalb standen die Fahrer schief.
  - **Verzerrung:** Objekt `OBJECT/M091_002.GMD` (Knoten Cylinder01/02 + wall mit Material shadow_tonnel; Textur f091_tonnel01, Wurzelmuster nur im Alpha; outer_red = red_zone mit Verlauf f091_dk aus TEX090_200). Eigene Bilder: Wurzeln schwarz auf dunklem Rot, Rand leuchtend rot. Sie steht am Ende jedes Stichgangs (206 mit Endwand, Kollision bleibt), dazu die verwirbelten Schienen aus 209 (Knoten オブジェクト02/03, bis 12 m hoch). Diese Schienen sind aus den normalen Gängen raus.
  - **Verzerrung vor dem Ziel** in Zelle (0,1), mitten in der Zelle, ohne Kollision, wird durchfahren. Die Typ-12-Zone liegt an Ein- und Ausgang der Zelle (Routenpunkte 115/122). Neue Belegung: Spur 1 = Rot (Countdown + Runde 1), 2 = Grün, 3 = Lila.
  - Verzerrungsteile werden nie verkleinert oder freigeräumt. Hüllen: Rot 23k, Grün 23k, Lila 40k.
  - Weitere Kandidaten in OBJECT: M091_004 (outer_white), M091_100/M092_100/M093_100 (break_wall mit atari = Sperrwand), M090_004/M092_020 (lange Blutgefäß-Linien). Figuren C0100 und C5101 haben ein Skelett; p5r.py liest den Skelettblock jetzt, bricht aber noch an Anhang-Typ 7 bzw. einer Größe ab (offen).
- **Lauf licht2 (12.12.):** Grün ist jetzt dunkel und passt zu Rot. Lila: Boden sichtbar, Fahrer fahren darauf.
  - Rest: An der Kreuzung (Zelle 2,3) steckte Sonic halb in einer schrägen Platte. Ursache: Das Verkleinern verschmilzt Punkte, dabei entstanden aus Rohr- und Knochenteilen große Dreiecke von −93 bis +147 cm über dem Boden.
  - Lösung: `schneidet_fahrhoehe()` beim Kachelbau und `fahrband_frei()` nach dem Verkleinern entfernen Dreiecke nahe der Linie, die vom Boden (< +60) in die Fahrhöhe (> +100) reichen. Gemessen wird am Kollisionsboden (Gitter 100 cm).
  - Ergebnis: 6–18 Dreiecke je Hülle entfernt, offline keine mehr übrig. Im Spiel noch nicht geprüft.
- **Licht-Lauf 12.12. (bilder_licht1):** Rot passt (oben dunkel, Boden rot). Grün war zu hell und gleichmäßig, weil reines Grün viel heller wirkt → Licht (35, 165, 60).
  - **Gesichert:** In Lila fuhren die Fahrer unter dem Boden. F094 hat an T-Stücken und Kreuzungen einen Buckel (230: bis 245 cm, 241: 151 cm in der Mitte), wo F091 flach ist. Sonst liegt F094 durchweg etwa 20 cm höher.
  - Weil die Kollision aus dem roten Satz kommt, gilt die Lösung `boden_angleich()`: Die Optik der anderen Themen wird auf die Bodenhöhe des Bezugssatzes gezogen. Der Versatz kommt aus dem Bodengitter der atari-Flächen (100 cm), voll bis Boden + 300, ausgeblendet bis + 800.
  - Prüfung offline: In Lila liegen keine Bodenflächen mehr über Fahrerhöhe (34, gleich viele wie in Rot: Kanten und Podeste). Die Röhre F094 liegt unter dem Steinweg 650–700 cm tiefer; das ist Original.
  - **Nachtest 12.12. (Strecken-Karte):** Alle Wechsel klappen (1 → 2, 2 → 3, 3 → 1). Die CPU ist nach 215 s ohne Fehler im Ziel. Die Hüllen mit 40k/20k/20k laden in Dolphin, das Archiv hat 4,2 MB. Echte Hardware ist ungeprüft.
    - Die schwarzen Zacken in Grün waren `f093_light_glow`: Grün war vor dem Glow-Filter gebaut worden. Nachgebaut, keine Glow- oder Schatten-Texturen mehr in den Hüllen.
    - Der Wechsel wartet, bis die Zone leer ist; Nachzügler verzögern ihn (Spielverhalten wie DD).
- **Verlauf 2 (12.12., Nutzer „etwas langweilig“):** Der Löser setzt jetzt auch T-Stücke (230–232) und Kreuzungen (240/241). Er sucht mit Rücksprung, bis alle Öffnungen in Höhe und Lage passen. Unbenutzte Abzweige verschließt er mit Stichgängen („sack“ = 206 mit Endwand).
  - Neu im Kurs: eine Gabelung oben (zwei Wege, die Linie nimmt den unteren mit Rampe), ein Knick in der Mitte, die Kreuzung 241 mit Senke und zwei Stichgängen, und ein Anstieg über drei Rampen links.
  - Runde 3302 Riders, 21 Zellen + 2 Stichgänge. Editor-Prüfung ohne Befund.
  - Messung: 241 hat N/S auf 300, und die Mitte senkt sich auf 0 (eine Senke, keine Überführung).
- **Hüllen je Runde (12.12.):** `build_mementos.py --spuren` → `strecken/mementos/spuren/<thema>`.
  - Größen: rot 15k, grün 16k, lila 30k Dreiecke; zusammen 43 Texturen.
  - Requisiten fallen weg (d_misc-Dosen/Fässer, Zaun f092_misc001, Grabkäfige f092_tomb01).
  - Die Knochenbögen von F094 (Knoten „シェイプ01“; GFD-Namen sind UTF-8) bleiben unverkleinert. Bei reiner Clusterverkleinerung zerfielen sie (Test 12.12.).


## 16b. Schienen, Power-Modelle, Pfadkamera, Flugringe (15.12.2026)

- **Schienen als Abkürzung** (export_seaside.schienen_wege, gesichert im Export-Log):
  - Jede rail_path bekommt in coll_short Boden entlang der Schiene plus etwa 40 Auslauf.
  - Der Auslauf biegt zur Kurslinie (höchstens 24 seitlich).
  - Die Kantenwand öffnet sich nur dort, wo Schiene oder Auslauf sie wirklich kreuzen (Segment-Schnitt in der Draufsicht, Höhenfenster).
  - Originale bleiben bitgleich (eigener Exportweg).
- **Power-Slot zeigt je Basis-Stufe ein anderes Modell** (gesichert, Dolphin-Fotos work/fotos_1512):
  - Green Cave (Stufe 4): v0 = Trauben, v1 = Holz-Pfeilschild.
  - Das Schild steht mit dem Fuß am Boden (Original-Median −0,13), die Trauben bei +2.
  - Der Exporter setzt Modelle aus STEH_MODELL {(Stufe, Typ, Variante): Fußhöhe} auf den Boden.
  - streckenpruefung prüft diese Objekte je Modell („Power-Modell (Schild) nicht auf dem Boden“).
- **Pfadfahrt-Kamera** (gesichert):
  - ActionPathMove_Task (PAL 0x808E32D4) liest CameraOnPathTableForObjPath nur für Pfadnummer < 8 (`cmplwi r6,8`).
  - ~~Eigene Fahrten liegen bei ≥ 12~~ **falsch (Korrektur 15.12. abends, gesichert):** Der Export leert 0xC9 auf einen Platzhalterpfad (`empty_paths`), `rides.add_rides` hängt die Fahrten dahinter. Die erste eigene Fahrt hat also **Pfadnummer 1**.
  - CameraOnPathTableForObjPath (PAL 0x809C3EBC, u32 je `gs32Game_StageNo`, Nibble je Pfadnummer, 0xF = keine): Stufe 3 Pfade 3/4 → Kamera 6/7; Stufe 4 und 12 Pfade 0–5 → Kamera 6–11. Alle anderen Stufen 0xF.
  - Mystic 4-3 (Basis Green Cave, Fahrt = Pfad 1) bekommt daher die feste Green-Cave-Kamera 7 (`SetPathCameraMotion` beim Start der Fahrt). Das passt zur Beobachtung des Nutzers: „Kamera springt beim Betreten nach unten, bevor sich die Figur bewegt“.
  - Rooftop/Sunset u. a. liegen auf Stufen mit 0xF und haben die Verfolgerkamera. Toxic 3-3 (eine Fahrt = Pfad 1) ist frei; ab der 3. Fahrt wäre sie betroffen.
  - Abhilfe ohne Code-Patch: eigene Fahrten ab Pfadnummer 8 (7 Platzhalter vorweg), Vorschlag an die Hauptsitzung, Freigabe offen.
- **Flugringe** (export_seaside.flugringe_auto, 15.12.):
  - Messung an 37 Original-Ketten (work/fassfix_test/ringe_original.py): Ringabstand Median 46,5, Höhe je Ring Median −2,2.
  - Der Editor simuliert für Fliegerampen keine Bahn (strecke.js KICKERS.FLY ohne Stufen).
  - Für jede FLY-Rampe ohne Ring in 150 Einheiten voraus (±50°) erzeugt der Exporter eine Kette (route.json bleibt unverändert):
    - zwei Startringe wie sunset_extras.FLY_START_RINGS,
    - dann eine Bézier-Kurve, die in die Kursrichtung dreht und über der Kurslinie endet, wo der Kurs 60 Einheiten lang < 15° dreht,
    - Höhe fällt 2,2 je Ring plus einen quadratischen Anteil, nie steigend, mindestens 7 über der Linie.
  - `streckenpruefung.py --ringe` listet je Kette den Fall je Ring, den Ausgangswinkel zur Kursrichtung (Warnung > 30°) und „steigt“.

## 16c. Kursmenü-Beschreibungen, Ruckel-Messung (15.12.2026)

### Kursmenü-Beschreibung eigener Strecken

- Feld `"beschreibung"` (Englisch) in `strecken/<ordner>/route.json`. Der Text gehört zur Strecke: `build_overclocked.kurstexte()` liest je belegtem Platz 3–5 aus zielplaetze.json die route.json der Strecke dort. Ohne Text gibt es keinen eigenen Text, und der Kasten bleibt leer.
- Patch `patches_us` „kurstext“ (MOD_SECTION +0x6000, MOD_SECTION_SIZE 0x6000 → 0x7000):
  - Haken C (US-REL 0x80939654 `stw r3,0(r6)`): Kursmenü schreibt die Hilfetextnummer nach gsInfoMessage (0x809F1D20).
    - Für Eintrag ≥ 2 (work+0x1A, 0-basiert) mit Text: 0x1000 + Platzindex ((Eintrag−2)·8 + Region, Region = work[0x10 + (s8)work[0xD]]).
    - Sonst −1. −1 heißt: kein Kasten, kein Text.
  - Haken A (0x80916D24, vor CenterText) und B (0x80916D84, vor RenderText) in TM2D_Info_Message: Schriftstruktur auf eigene {Kopf des Spiels, [Puffer], 0}, Nummer 0.
  - A wandelt den ASCII-Text mit der Zeichentabelle der aktuellen Sprache (einstellungen.char_map, 128 × u16) in Glyphen.
  - Japanisch → kein eigener Text.
- Zeilenumbruch beim Bau: über 40 Zeichen am Leerzeichen nächst der Mitte (`kurstext_umbruch`).
- Fehlende Zeichen: Spanisch ohne `'`, Italienisch ohne `j`. Sie werden ausgelassen.
- **Gesichert in Dolphin (US, Sprache Deutsch, Region 1):**
  - Eintrag 1/2 zeigen den Originaltext (0x271).
  - Eintrag 3 zeigt 0x1000 „Race through the city as the sun sets over the skyline.“ (zwei Zeilen).
  - Eintrag 4 zeigt 0x1008 (Windfall).
  - Eintrag 5 („– frei –“) zeigt −1, also keinen Kasten.
- Prüfwerkzeuge: work/fassfix_test/code_test.py (nur Code in eine Hardlink-Kopie), menue_fotos.py / menue_debug.py.
  - Tastenweg: START w3 A A A A w3 A w2 A w4 A w4 A w3 A (Variantenliste) DOWN …
  - Nächste Region: B RIGHT A.

### Ruckeln (Messung work/ruckeln_1512/ergebnis.md)

- Dolphin-Statistik je Bild (OverlayStats).
- Ruckelstellen = viele Zeichenaufrufe:
  - Toxic-Startgerade 440–625 Draw calls, nach der Kurve 238,
  - Oasis-Start 240, danach 110–150,
  - SEGA-Start 220 und 57 k Primitive.
- Portal-Buchstabe am Start = letzter Bereich (Toxic J, Oasis K). Damit sind der Vorgänger und der letzte Bereich im Blick.
- Original 5-1 ohne Chunk-Gruppen 0xA5/0xA7 (gesichert).
- Originale zeigen in der Einblendung nur Teilbilder. Ein Vergleich ist so nicht möglich.

### Startbereich A und Netze zusammenlegen (Testexport 15.12., Hebel gegen das Ruckeln)

- `weltenteile.py`: Rundkurse bekommen auf den letzten `START_BACK` = 80 Einheiten vor der Ziellinie (Startaufstellung) Kästen mit **A**.
  - A-Kästen kommen in der Reihenfolge zuerst (`_order`).
  - Abkürzungskästen, die am Start den letzten Buchstaben bekämen, werden ebenfalls A, wenn sie näher als 80 an der Ziellinie liegen (Kursstelle oder nächster Kurspunkt).
  - Geprüft mit `work/ruckeln_1512/portal_buchstabe.py`: Toxic −200…+300 um die Ziellinie A (vorher J), Oasis A (vorher K), SEGA am Start A (wie vorher).
- `export_seaside.py`: `NETZE_ZUSAMMEN` = True. Je Weltenteil ein Netz je Textur (statt je Zelle), über 18 000 Dreiecke geteilt (`NETZ_MAX_TRIS`). Nicht bei `zellen` in der Weltenteile-Einstellung.
  - Toxic schlimmster Blick 513 → 218 Netze.
- Dolphin-Messung nachher (work/ruckeln_1512/ergebnis.md, „Nachher“): Toxic-Startgerade 440–625 → 259–310 Draw calls, Oasis-Start 240 → 146–198, SEGA-Start 220 → 80 (SEGA mit gekürztem City Escape, nicht 1:1).

### Leistungsanzeige (Einstellung „Leistungsanzeige“, Bit 7 `OPT_PERF`, Testbau `OC_LEISTUNG=1`)

- Nur im Rennen (Stempel `PV_RACE` aus dem Abschnitts-Stub, nicht älter als 2 Bilder).
- Ein/aus auch im Rennen: Z halten + Steuerkreuz hoch (im Code, in Dolphin noch nicht ausprobiert).
- Messung in `patches_us` (Mod +0x7000 Variablen, Code +0x7300):
  - Bildstart REL 0x809BC590 (`bl 0x80006778` umgelenkt), Bildende 0x809BC5B4 (`bl 0x8000610C`).
  - GXDrawDone-Aufruf DOL 0x80006228 umgelenkt, um die GPU-Wartezeit zu messen.
- Gezeichnet werden nur **Kästchen**, kein Text.
  - Grund: Die Menüschrift ist im Rennen freigegeben, ihr Zeiger zeigt auf wiederverwendeten Speicher.
  - Folgen: Future stürzte in GX_GetTexObjAll ab, auf 3-3 kam Müll, auf 1-1 ging es zufällig.
  - Der Text liegt trotzdem fertig als ASCII bei Mod +0x7060 (mit dem Speicherleser auslesbar).
- **Kästchenformat (für den Videoleser):**
  - Bild 640 × 480, schwarzer Hintergrund x 292–620, y 20–84.
  - 3 Zeilen × 16 Zellen, Zelle 20 × 20 Pixel. Zelle (Zeile r, Spalte c) bei x = 296 + 20·c, y = 24 + 20·r. Weiß = 1, Schwarz = 0.
  - Spalte 0–1 = Sync: Zeile 1 `10`, Zeile 2 `01`, Zeile 3 `11`.
  - Spalte 2–14 = 13 Datenbits, höchstes Bit zuerst.
  - Spalte 15 = Parität: Anzahl Einsen in Spalte 2–15 ist gerade (Sync zählt nicht mit).
  - Zeile 1: Bildzähler 8 Bit (läuft um) | späte Bilder 5 Bit (Summe, läuft um; spät = Abstand > 1 Retrace bei 60 Hz bzw. > 2 bei 30 Hz).
  - Zeile 2: Retraces seit dem letzten Bild 3 Bit (höchstens 7) | Portal-Buchstabe 5 Bit (1 = A) | Runde 2 Bit | CPU-Stufe 3 Bit (CPU-Zeit in Achteln von 1/60 s, 7 = voll).
  - Zeile 3: Kurs-Segment 10 Bit | GPU-Stufe 3 Bit (Wartezeit auf GXDrawDone, Achtel).
  - Beispiel-Leser: `work/fassfix_test/kaestchen_lesen.py <bild>` liest Dolphin-Fotos jeder Größe (4:3 ohne Rand).
  - Geprüft an Fotos von 1-1 und 3-3 (US) sowie 3-3 (Future): Sync und Parität stimmen. Gelesen wurden Bildzähler, Portal A bzw. J, Segment 81 bzw. 195.
- **Gesichert (Dolphin, MMU an):**
  - US 1-1 und 3-3 ein/aus/ein/aus ohne Absturz, ebenso Future 3-3.
  - Aus = keine Kästchen.
  - Die GP-Zähler (GXSetGPMetric, TRI/VTX/…) liefern in Dolphin 0. Auf echter Hardware ist das ungeprüft.
- Seit dem Neubau 15.12. ist der Code im normalen Bau immer drin (`OC_LEISTUNG=0` schaltet ihn ab), die Einstellung steht auf aus. In der ISO geprüft: Boot, 3-3 und 6-3 ohne Absturz, Startbuchstabe A.
- Offen: Die Zeile im Einstellungsmenü ist nicht fotografiert. Das Menü öffnete sich im Test mit gesendeten Tasten nicht (A auf „Einstellungen“ ohne Wirkung).

## 17. Offene Fragen / noch nicht geprüft

- Rampen-`kind` = 2 als Grund, warum auf unseren Rampen keine Tricks gingen (Korrektur gebaut, nicht bestätigt).
- Senkrechte Typ-6-Kollisionspaare (ny 0) – Zweck unbekannt.
- Kollisionstyp 7 und weitere nicht gelistete Typen/Untertypen – unbekannt.
- Pfadgruppen `0xCB` / `0xCC` – Zweck unbekannt.
- Rundenwechsel Digital Dimension: live in Dolphin bestätigen (Code ist gelesen, siehe oben); gilt er auch auf den Plätzen 7X/7Y/7Z?
- Verlust einer Itembox beim schnellen Einsammeln zweier Boxen – Ursache unbekannt.
- Absturz bei 244 Itemboxen: Überlauf eines Zeichenpuffers vermutet.
- Speicherformat der Menütexte (Textnummern `0x270`…) – nicht gefunden.
- Grand Prix: 8-Rennen-Cups ganz durchgespielt; Bildstreifen zeigt weiter 5 Bilder; Ergebnis/Pokal eines dritten Cups hat keinen Platz im Spielstand.
- Eigene Minikarten für Varianten-Strecken – Test im Spiel steht aus.
- Verkleinerte SFD-Videos – Test im Spiel steht aus.
- Spieler-Positionsoffsets: `+0xE8` (Live-Werkzeug) und `+0x1E4` (Pfadfahrt-Code) sind beide notiert – zu welcher Struktur welcher gehört, ist nicht dokumentiert.
- Lichteffekt-Haken im Hauptmenü – gebaut, Test steht aus.
- Dolphin: welcher HD-Paketordner bei gleichen Namen gewinnt.
- Übergroße Disc-Abbilder auf echter Hardware außer über Swiss – nicht getestet.
- Varianten des Typ-Tors, Drehrichtung der Dash-Ringe, Objekthöhen allgemein – live zu bestätigen.

---

## 18. Danksagungen und externe Quellen

- **Sewer56.SonicRiders** (github.com/Sewer56/Sewer56.SonicRiders) – Archivformat, LZ-Kompression, Objekt-Layout, Objekt-IDs, Itembox-Attribute. Der Kompressionscode dort portiert romhacks `sonic_riders_lzss`.
- **doldecomp/sonicriders** (github.com/doldecomp/sonicriders) – Decompilation der US-Fassung (in Arbeit).
- **Sonic Riders Tournament Edition Decomp** (github.com/RidersBoulevard/sonicriderste) – C++-Decomp von TE (US-Basis); `src/handlers/music/custom_music.cpp` zeigt die Musikauswahl im DX-Stil.
- **sega-nn-gno-exporter** (github.com/Sonic-Riders-Tournament-Edition/sega-nn-gno-exporter) – GNO-Exporter für Blender.
- **SonicRidersStageTools** (github.com/KidWizardOfTheWeb/SonicRidersStageTools) – Blender-Skripte für Stage-Pfade / GNO-Vertexdaten.
- **RenderWareFile** (github.com/igorseabra4/RenderWareFile) – GameCube-Texturbehandlung, an der sich unsere GX-Dekodierer orientieren.
- **Sonic-Riders-Mechanik-Guide** (spiderpit.neocities.org/resources/riders) – Rampen, Ringe, Turbulenz, Luft.
- **dolphin-memory-engine** (Python-Paket) – Live-Speicherzugriff auf Dolphin.
- **Dolphin Emulator** – Fehlersuche, Laden von HD-Texturen.
- Verwandte/kompatible Projekte: Sonic Riders DX, Sonic Riders Tournament Edition, SR Future.

BOOST enthält nur eigenen Code und liefert keine Spieldaten mit: Alle Spieldateien werden aus der eigenen Kopie des Spiels gelesen.

- **Nebel/Licht je Strecke und V4-Tausch** (14.12., `export_seaside.nebel_licht`):
  - route-Felder `nebel_stufe` (Nebelkopf + Eintrag 0 der Stufe), `licht_stufe` (ganze Lichtdatei der Stufe), `nebel` {farbe, beginn, ende | aus}, `hintergrund` "RRGGBB".
  - Durchgereicht über build_import, build_mkdd, karte_aus_spiel, build_set3 (aus import_quelle bzw. spiel_quelle); in editor_schutz.BEHALTEN.
  - `sky_stage` = eigene Basisstufe lässt die 0x82-Gruppe an ihrem Platz (Export bitgleich).
  - Windfall (Region 1) und Gorge (Region 6) tragen Himmel/Nebel/Licht ihrer alten Regionen 2 bzw. 4: am neuen Platz inhaltsgleich, am alten bitgleich (`work/b3_rest/export_vergleich.py`).
- **Feste Objektmodelle aus KMP** (14.12., Toad's Factory, `build_mkdd.kmp_objekte`):
  - import_quelle `objekt_modelle` {archiv, texmap, ids: {"<GOBJ-id>": {modell, kollision, boden_bis}}}.
  - Die Modelle stehen in Ruhelage (Rotation Rz·Ry·Rx, Grad).
  - Nur nach oben zeigende Dreiecke der eigenen Kollision (unter `boden_bis` lokal) werden Fahrbahn, Wände nicht.
  - MKWii-Namen stehen in Common.szs/ObjFlow.bin (u16 n, Sätze 0x74: id, Name 0x20, Ressourcen 0x40).
  - Toad's: Crane 507 (Plattform = Boden unter P46–49/P61–64), BeltEasy 602 / BeltCrossing 603 / BeltCurveA 604 (decken alle 94 Bandflächen 0x15 → `optik_aus_kollision` nur noch Typ 12), Piston 348, Press 413, bulldozer 504/505 nur Optik.
  - CPU 3 Runden: 2/4 fehlerfrei, P122 (bekannt) und P32 je 1×.
- **Weltenteile-Falle** (14.12., gesichert):
  - Über 35 000 Dreiecken teilt der Export die Karte in Bereichsstücke.
  - Bei Toad's (3-4) fehlte danach im Spiel fast die ganze Karte. Abhilfe dort: route `weltenteile: {"sichtweite": 1000000}` (alles immer sichtbar, wie vorher).
  - Windfall (1-4 und 2-4) zeigt im Spiel gar keine Karte, auch mit Nebel aus und immer sichtbar → eigener, offener Fehler.
- **Fotos an Kurspunkten:** `work/b3_rest/fotos_stellen.py <route.json> <präfix> P1,P2,… [runden]` neben einem CPU-Lauf. Die Aufnahme über `work/b3_rest/fensterbild.py` (PrintWindow) gelingt auch bei verdecktem Dolphin.
- **Portal-Kästen sind s16** (14.12., gesichert): Die Kästen (0x79/0x12D) speichern Koordinaten als s16 und werden in `weltenteile._boxes` auf ±32 760 gekappt. Liegt eine Strecke weiter draußen (Windfall z ≈ −50 000 durch den TWW-Raumversatz), ist die Kamera nie in einem Kasten und die Bereichsstücke (0xA7) werden nie gezeichnet. Abhilfe: Zone „immer“ über alles oder die Strecke beim Bau zum Ursprung verschieben.
- **optik_aus_kollision nur Böden** (14.12.): Es werden nur Kollisionsflächen gefüllt, die nach oben zeigen (n_y > 0.7). Vorher wurde `abs` genommen, deshalb bekam bei Toad's die Tunneldecke (Typ 0x0C, 125 Flächen nach unten) die Fahrbahntextur. Die KCL-Wicklung ist eindeutig: Alle Fahrbahnen zeigen nach oben.
- **Editor-Meldung „Lücke – keine Fläche unter der Route“** sucht nur 300 Level-Einheiten nach oben und 1 200 nach unten. Läuft die Kurslinie gerade unter einer Rampenkuppe durch (Toad's P105/P135), meldet der Editor eine Lücke, obwohl Boden da ist.
- **Zäune aus level.bin** (14.12., build_set2): `zaeune_entfernen` wird schon beim Bau auf level.bin angewendet (Optik plus Wandkollision, gleiche Maske wie im Export, `export_seaside.zaun_maske`). Damit gilt Editor = Spiel.
- **Zaun-Schleifen** (14.12., tools/rand_schleifen.py): Kreuzt sich die Zaunlinie innerhalb von 12 Punkten selbst (gerade Verbindung über gelöschte Randpunkte, Innenkante enger Kurven), wird die Schleife am Kreuzungspunkt abgeschnitten. Gilt für alle Zaun-Strecken aus build_set2 (zaun_teile). Die Wände bekommen dasselbe über `export_seaside._unfold`.
- **Typ-Schilder** (Objekt 2050, set2_extras.schild) erscheinen in Hyrule als schwarze Keile neben der Strecke. Sie werden absichtlich gesetzt und sind keine Reste.
- **Verschiebung zum Ursprung** (14.12.): spiel_quelle.json `"verschiebung": [dx, dy, dz]` (Level-Einheiten). build_set3 verschiebt Optik, Kollision, Wasser und die Verlaufsdateien beim Laden; die Verlaufsdateien selbst bleiben in Spielkoordinaten. Windfall: [0, 0, 200000] (TWW-Raum 11).
  - Danach fehlte nur Bereich A (Hafen am Start, P0–P17); die Ursache ist unbekannt (vermutet: erstes Bereichsstück). Abhilfe: route `weltenteile.zonen` „immer“ um P150–P18. Das Feld übersteht den Neubau.
- **fotos_stellen.py:** Vor dem Start steht der Fahrer auf (0,0,0). Liegt die Karte am Ursprung, sah das wie ein Kurspunkt aus und eine Runde wurde zu früh gezählt; Nullpositionen werden jetzt übersprungen. cpu_testlauf misst „weit weg“ gegen die route.json in strecken/, nicht gegen eine Probekopie.
- **Termina T1 (14.12., gesichert):** Das hohe Gras `z_tl_kusa_01` (Büschel) bekommt keinen Boden mehr: build_set2 `boden_optik`-Regex für Termina um `|kusa_01` erweitert. `kusa_02` ist die Wiese und bleibt Boden. CPU: neu 2 Läufe mit je 1 Sturz bei P4, alt 1 Sturz + 1 Hänger. Der Sturz bei P4 bestand also schon vorher und ist nicht neu.
- **Hyrule-Himmel (14.12.):** route `sky_stage: 2`, `sky_replace: true`, `nebel_stufe: 2`, `licht_stufe: 2` ergeben den blauen Taghimmel (Foto geprüft). build_set2 `sky_png` nimmt `route.sky_stage` vor der Region. editor_schutz: `sky_stage` und `sky_replace` stehen in BEHALTEN und überstehen den Neubau.
- **Gorge-Pilze G2 (14.12., gesichert):**
  - kcl_kmp liest die 8 GOBJ-Einstellungen (`einst`, u16 ab +42). Bei den Pilzen gilt einst[0] 0 = rot, 1 = grün.
  - build_mkdd `objekt_modelle` kennt `varianten` je einst[0], `modell` als Liste (Hut + Stiel `kinoko_kuki`) und `archiv` je Eintrag (kinokoT1 liegt im Kursarchiv).
  - Pilz-Kollision als Objektboden: Fahrer stürzten durch (bei P31 5×, P98–P116 viele). Ursache: Der Hut ist eine Kuppel, die Linie rutschte auf andere Höhen. Deshalb sind die Pilze **nur Optik**.
  - Getragen werden die Fahrer vom Brückenband. Neu ist import_quelle `"band_linie": true`: Das Band folgt der Linienhöhe je Punkt statt einer Geraden zwischen den Bodenenden. Die Linie lag schon auf Hut-Höhe (Abweichung |Hut − Linie| ≤ 3 Riders bei allen Pilzen auf der Linie).
  - Ergebnis: CPU 3 Runden 1/1 fehlerfrei; Fotos zeigen die Fahrer auf den grünen Hüten.
- **Gorge-Wände G1 (14.12., gesichert):** Wände mitten auf der Fahrbahn bei P23–24 (Holzbrücke), P31–32 und P111 (Treppe, Stiel-Kante). Gefunden mit work/b3_rest/innenwaende.py (Wanddreiecke mit Mitte innerhalb 0,6 × Halbbreite, Umriss als `kollision_weg` mit `nur_waende` + `waende_weg`). Die Umrisse enthalten keine Randwand. Entfernt wurden 166 + 54 + 3 + 324 Dreiecke. Danach misst das Werkzeug nur noch 2 Restdreiecke bei P31 (seitlich +27). CPU 3 Runden 1/1 fehlerfrei.
- **Mushroom Bridge B1/B3 (14.12., gesichert):**
  - Die vier „schwarzen Wolkenwände“ sind die MKDD-Morgennebel-Flächen `mk_mh_asamoya` (6 Vierecke, 12 Dreiecke). Im Original sind sie durchsichtig (Helligkeit = Alpha), bei uns wurde die Textur deckend grau gezeichnet.
  - build_mkdd hat jetzt das Kursfeld `optik_weg` (Regex auf den Texturnamen; diese Optik wird weggelassen), für nokonoko gesetzt auf `"asamoya"`. Der Neubau ist bis auf diese 12 Dreiecke bitgleich.
  - B3: Rot war die Netzzahl, nicht die Dreiecke: 452 Netze, Grenze 450. Danach sind es 441 Netze (gelb) und 27 460 Dreiecke (grün, Grenze 35 000).
  - CPU (3 Runden): neu 1/7 fehlerfrei, Basis 5/8. Die Spielkollision ist bitgleich, der Export unterscheidet sich nur im Modell. Die Hänger liegen meist bei P11–19; bei P11 hängt auch die Basis (1/8). Vermutet: Streuung bzw. eine vorhandene Schwachstelle bei P11.
  - Der Neubau legt tex/x_rampe_*.png nicht an; der Export erzeugt sie selbst (`_rampen_bild`). tex/ wurde nicht übernommen.
- **Dino D1 Schienenende (14.12., gesichert):** Die Grindschiene des Nutzers (rail_paths[1], P9→P22) läuft außen an der linken Begrenzung entlang (Randpunkte kl P16–P22); ihr Ende liegt ~4 Riders außerhalb der Wandlinie. Dahinter ist durchgehend Boden auf Linienhöhe (170).
  - Neues route-Feld `schienen_enden_offen`: `true` (alle) oder Liste von rail_path-Indizes. Der Export (`export_seaside.schienen_enden`) legt dann einen Öffner entlang der letzten Schienenstrecke (10 zurück, 40 voraus, halbe Breite 8, `SCHIENE_AUSLAUF`); die Korridorwand öffnet sich, wo er sie kreuzt.
  - Ohne das Feld ändert sich nichts. editor_schutz BEHALTEN enthält das Feld. Die Randpunkte des Nutzers bleiben unberührt.
  - Dino: `[1]` entfernt 18 Wanddreiecke links bei P21–P24. CPU 3 Runden 2/2 fehlerfrei; kein CPU-Fahrer nahm die Schiene, das Abfahren selbst ist also nur geometrisch geprüft.
- **Messwerkzeuge 14.12.** (work/b3_rest, Ergebnisse in work/b3_rest/messungen):
  - `innenwaende.py`: Wände mitten auf der Fahrbahn → `kollision_weg`-Umrisse.
  - `platzkante.py`: freie Breite bis Stufe > 0,8 / Wand / kein Boden. Auf Windfall ist das ganze Gelände zusammenhängend (115–150 frei), deshalb taugt es dort nicht als Platzkante.
  - `strassenkante.py`: Ausdehnung der Fahrbahntextur. Auf Bridge ist der Gehweg in der Kollision bündig; Kante = Wechsel road*/renga → iwakabe/akakame.
- **Hyrule Typ-Schilder (14.12.):** Nutzer: „Die schwarzen Klötze können weg.“ set2_extras.ausstatten hat jetzt `schilder=True|False`; build_set2 reicht das Kursfeld `"schilder"` durch (Hyrule: False). Objekte 169→166, sonst bitgleich. Andere Strecken unverändert.
- **Himmel-Auswahl, Werkzeugteil (14.12.):** editor_schutz `HIMMEL` = sky_stage, sky_replace, sky, nebel_stufe, licht_stufe; Marke `himmel_eigen`.
  - Steht die Marke in der alten route, übernimmt `Schutz.abschliessen` (build_mkdd/build_import/build_set2/build_set3) die 5 Felder genau aus der alten route, auch ihr Fehlen. Die Werte der Quelle gelten dann nicht. Die Marke bleibt.
  - Baukasten (`baukasten_nachher`): Mit Marke bleiben dort fehlende Himmelfelder weg. strecke_bauen erzeugt sky.png mit Marke aus der alten route (sky_stage sonst Region, sky).
  - sky.png entsteht in allen Bauskripten nach abschliessen aus route.sky_stage bzw. Region. `route["sky"]` → `route.get("sky")`.
  - Ohne Marke bitgleich (Probe Hyrule, Dino, Toad's: level, route, sky.png gleich).
- **Bridge B1 zurückgenommen (14.12.):** Die Gegenprobe im selben Durchgang ergab alt 2/4, B1 0/4 fehlerfrei; insgesamt alt 7/12 gegen B1 3/14. Spielkollision, route, Objekte und KI-Linie waren bitgleich, nur das Modell unterschied sich (−12 Dreiecke, −1 Textur). Die Ursache ist unbekannt (vermutet: Laufzeit-/Speicherwirkung des Modells). Hänger bei P11–15 gibt es auch alt.
  - Stand wiederhergestellt aus mk_mushroom_bridge_vor_nebel_1412. B1-Dateien liegen in work/aufgeraeumt_1412/bridge_b1.
  - Das Feld `optik_weg` in build_mkdd bleibt als Möglichkeit, ist für nokonoko aber nicht mehr gesetzt. Neubau bitgleich mit strecken.
  - B2 (Breite = Straßenkante, Kopie work/bridge_b2, auf B1-Stand) 2/3 gegen 2/3, nicht entschieden.
- **Neue Routen-/Kursfelder 14.12. (im Test, noch nicht in strecken):**
  - `fass_rand` (build_set2-Kurs, Standard 4): Abstand der Power-Fassreihe von der Korridorwand. Termina 10. Ursache des P4-Sturzes (gesichert): CPUs an der Wand prallen frontal auf die Fassreihe, drehen um und werden vom Spiel zurückgesetzt.
  - `kollision_weg` wird jetzt auch von build_set2 ausgewertet (nur Einträge mit `waende_weg`). Neu dazu: `max_hoehe` (Riders, nur niedrigere Wände) und `mitte` (Mittelpunkt statt aller drei Ecken im Umriss). Termina: Streifen P126–142, max_hoehe 6 → 28 Graskanten-Wände der MM-Kollision weg (Nutzer: „prallen am hohen Gras ab“).
  - `additiv_textur` (route, Regex): Der Export zeichnet diese Texturen additiv wie die Schienenmarken. Bridge: `asamoya` als Ersatz für das Entfernen, Netze bleiben gleich.
  - `zaun_rand` (route) {"textur": Name in tex/, "hoehe", "kachel_rel"}: Der Export (level_daten) setzt Zaunflächen (beidseitig, nur Optik) an wl/wr wie build_set2.zaun_teile, auch für Strecken außerhalb build_set2. Ausgelassen wird, wo kein Boden nahe der Linienhöhe ist und über Lücken über 3× Punktabstand. Windfall W3 mit Hyrule-z_zaun.png.
  - BEHALTEN (editor_schutz) um additiv_textur und zaun_rand erweitert.
- **14.12. übernommen: Termina-Paket und Windfall W1–W3.**
  - Termina: fass_rand 10 + Graswände weg (kollision_weg P126–142, max_hoehe 6, mitte) + Tor-Engstelle (wl P59–68, wr P64–68 vor die Torpfosten bei P66/67 und das Hindernis P61 links).
    - Zweite Sturzursache (gesichert): CPUs an der Wand prallen auf die Torpfosten (die ab 20,5 in den 30 breiten Korridor ragen), drehen um und werden bei P59 als Falschfahrer zurückgesetzt.
    - CPU: Tor-Paket 2/4 fehlerfrei ohne Sturz. Nur Gras 0/3 (P59). Basis 1/6 mit 4 Stürzen. Übrig sind Hänger bei P0 (in allen Fassungen).
    - Sicherung: z_termina_field_vor_torgras_1412.
  - Windfall W1 (wl P6–11 bis 16 vor die Hauswand), W2 (P148–14 und P53–68 bis Messkante −4, max 110, Auslauf über 2 Punkte), W3 (zaun_rand mit Hyrule-z_zaun.png, 1184 Dreiecke). CPU 3/3 gegen Basis 3/3; P58/P73 ohne Hänger. Sicherung: tww_windfall_island_vor_w123_1412.
  - Bridge: B2 0/4 verworfen. Additiv (asamoya) 1/4 gegen alt 2/4, nicht übernommen (alt gesamt 9/16).
- **Termina-Start verlegt (14.12., Nutzer „1 ja“).**
  - „Hänger P0“ ist kein Hängen (gesichert): Einzelne CPUs bekommen am Start Zustand 26 (Startstrafe, ~3,5 s Stillstand). Das kam auf Termina in 14/21 Läufen vor, auf Bridge, Toad's, Gorge und Windfall in 0 von über 250.
  - Ursache (vermutet): Die Kurslinie knickte am Startpunkt um ~113° (Ankunft von Norden, P0→P1 nach Osten). Die Startaufstellung lag damit für das Spiel jenseits des ankommenden Linienstücks.
  - Fix: route.points um 2 rotiert, der Start liegt auf der Geraden. Probe: neu 3/3 fehlerfrei, Basis 0/2.
  - Sicherung: z_termina_field_vor_start_1412.
  - Regel: Der Startpunkt soll auf einem geraden Stück liegen, und die Linie soll in Richtung P0→P1 ankommen.
- **Bridge Straßenmitte (14.12., Kopie work/bridge_mitte, im Test):** Die Linie P33–71 lag 46–60 neben der Straßenmitte, auf dem Ziegel-Gehweg. Werkzeug work/b3_rest/strassenmitte.py misst je Punkt das Straßenstück (Optiktextur road*). work/b3_rest/optik_korridor.py zeichnet die Draufsicht nach Textur mit Korridor.
- **zaun_rand.latten_aus (14.12.):** Der Export errechnet ein Lattenzaun-Bild (export_seaside.latten_bild) aus einer eigenen Holztextur der Strecke, damit jede Strecke nur ihre eigene Quelle braucht. Fehlt das Bild, entfällt der Zaun.
- **Bridge 14.12. (übernommen):**
  - Linie P31–75 auf der Straßenmitte (CPU 2/4 gegen alt 4/4, Hänger nur P12–17).
  - Dann Breiten P141–P16 an der Straßenkante. Vorher bis 110; die Auto-Schiene 2 lag deshalb auf der inneren Ziegelmauer und lockte die CPUs dorthin (Befund des Nutzers). Mit den Breiten setzt der Neubau sie selbst auf den Straßenrand.
  - Dazu additiv_textur "asamoya": Rauchwände durchsichtig.
  - Sicherungen …_vor_mitte/_vor_additiv/_vor_startbreite_1412.
  - Regel (gesichert): Auto-Schienen richten sich nach wl/wr. Zu breite Begrenzung setzt Schienen auf Mauern außerhalb der Fahrbahn.
- **Windfall-Zaun eigen (14.12.):** zaun_rand.latten_aus = "x___wood06", kein Hyrule-Bild mehr. Sicherung tww_windfall_island_vor_latten_1412.
- **Bau auf einer Kopie:** karte_aus_spiel/bauweg mit nur --ziel kopiert die Eingaben aus strecken/ und überschreibt die Kopie. Für Änderungen auf der Kopie zusätzlich --eingaben <kopie> angeben.
- **Fahrerzustand 21/22 (14.12., gesichert):** 21 = greift an, 22 = getroffen. Ein getroffener Fahrer steht ~3–4 s still.
  - Der Windfall-„Hänger“ bei P52 war so ein Treffer (Wave in 21 neben Jet), kein Streckenfehler.
  - tools/cpu_testlauf.py zählt Stillstand im Zustand 22 nicht mehr als „haengt“ (Sicherung cpu_testlauf_vor_angriff_1412.py).
  - Die Bridge-Hänger P12–17 waren dagegen echte (Zustand 5).
- **Future-Startfehler (14.12., gesichert):** Overclocked auf Future hing beim Start dauerhaft auf „Now Loading“, im Schnellordner wie in der ISO.
  - **Ursache:** der Arena-Patch in OSInit (Arena-Anfang 0x8022EFC0 → hinter den Mod-Abschnitt). Die _Main.rel wird aus der Arena geladen: bei Future an 0x803FBD00, mit Patch 0x8040 später.
  - Future patcht die REL zur Laufzeit per Gecko an festen Adressen (~1030 Codes auf 0x804…/0x805…). Verschiebt sich die REL, treffen sie falsche Stellen.
  - **Proben** (Dateitausch im Schnellordner):
    - Original-DOL + Arena-Patch → hängt.
    - Unser DOL ohne Arena-Patch → Menü.
    - Unsere REL mit Original-DOL → Menü.
  - **Regel:** Bei Future darf sich die Ladeadresse der REL nicht ändern. Arena-Anfang nicht verschieben, Mod-Code anders unterbringen (Vorschlag: oberes Speicherende / ArenaHi).
  - Werkzeuge: work/future_diag2.py (Start + Fotos), future_diag3.py (REL-Basis messen).
- **Future-Start-Fix (14.12., umgesetzt, gesichert):**
  - patches_us.FUTURE_LAYOUT (bei `--future`): Der Mod-Abschnitt läuft bei 0x8177A000 (Ende 0x81780000). Er wird wie bisher bei 0x8022F000 geladen; ein Kopier-Stub (MOD_STUB, aus OSInit 0x80009BDC per bl) kopiert ihn hoch, leert die Caches und setzt ArenaHi = 0x8177A000.
  - Der Arena-Anfang bleibt unverändert, die REL also an Futures Adresse.
  - Ein DOL-Abschnitt direkt so hoch lädt der Apploader nicht (Dolphin startet dann gar nicht).
  - US bitgleich (DOL 694f8867…, REL 562bb3bc…).
  - schnellstart.py: Futures Mode Select hat CurrentGameMode 0 → bei Future zugelassen (nach 10 s stabil).
- **Future-Rauchtest danach:** 10/16. Die Regionen 1, 4 und 7 (beide Strecken) fallen beim Start unter den Boden. Vermutet: Futures Gecko-Codes für diese Stufen; offen.
- **Future, Regionen 1/4/7 fallen beim Start (14.12., Ursache gesichert): Speicher.**
  - Future nutzt fast den ganzen Heap. Mit ArenaHi 1 MB tiefer hängt Future schon beim Start.
  - Der Mod-Abschnitt bei 0x8177A000 kostete ~510 KB. Auf großen Strecken bekamen die Fahrer dann Tempo inf und Position NaN.
  - Probe mit 0x817EA000 (~62 KB Verlust): 1-3/4-3/7-3/2-3 im Ziel, alle Future-Codes aktiv.
  - Die Halbierung über Futures Codes war widersprüchlich: Speicherrauschen, keine Code-Ursache.
  - Vorschlag D (wartet auf OK): MOD_SECTION Future = 0x817EA000 + Bauprüfung gegen bi2/FST (bi2 0x817F7820).

### Future 1.2.1: Startfehler Regionen 1/4/7 – echte Ursache (14.12., abends)
- **Gesichert:** Future lädt zur Laufzeit eine zweite Gecko-Liste aus `files/codes` (1.2.1: 40 424 B, 800 Codes + F0; liegt bei 0x817CA000). Bisektion darüber: **Code Nr. 796** (C2, Hook US-REL 0x8083E2A8 im Stufenladen) lädt bei jedem Rennen `CMN1` (bzw. `CMN4` wenn [0x8021B8C4]==3) und `<Region>CMN` (Name aus dem Stufenarchiv-Namen bei r1+0x118). Für unsere Archive `1X/4Y/7Z…` lädt er so Futures 1CMN/4CMN/7CMN → Fahrer starten mit speed inf / pos NaN. 2/3/5/6/8CMN stören nicht.
- **Widerlegt:** Speichermangel. Heap im Rennen (gsHeapInfo bei 0x8021C318 = r13 0x802238C0 − 0x75A8): 5–6 MB frei, auch mit Mod bei 0x8177A000. Das „gute“ Ergebnis von MOD 0x817EA000 auf 1.2 war Rauschen.
- **Lösung A (Probe work/future_bisekt2/code796.py):** Ausnahme hinten an Code 796 – zweites Zeichen des Archivnamens X/Y/Z → `<Region>CMN` nicht laden (CMN1 bleibt). Probe: 1-3, 4-4, 7-4, 1-1, 2-3 starten sauber.
- 1.2.1 gegenüber 1.2: _Main.rel gleich; DOL-Codeliste 1046 statt 1043 (gleicher Ort); OSInit-Stelle gleich; FST 0x5813 (Basis).
- **Wirkung Code 796 im normalen Future (gesichert, Bilder work/fotos_1412c/vergleich_1-1/4-1/7-1.png):** Future hat die gemeinsamen Teile der Regionen in eigene Archive `<Region>CMN` ausgelagert (Himmel, Tore, Effekte, Objektmodelle, Gruppen 113/114/130/1003/2000 …); Futures Stufenarchive `1`, `4`, `7` enthalten nur 9 / 2 / 7 Gruppen. Ohne Code 796 lädt 1-1/4-1/7-1 nicht („Now Loading“ bleibt stehen). Unsere Archive `nX/nY` (aus US-Basis) enthalten diese Gruppen schon selbst – doppelt geladen. Nur 1CMN/4CMN/7CMN enthalten Gruppe 113 (vermutet: die störende Gruppe).
- **Umgesetzt (14.12., freigegeben):** `tools/future_codes.py` (liest `codes` aus der Future-Basis-ISO, prüft die Form von Code 796 – bei anderer Form Abbruch, z. B. Future 1.2 –, hängt die X/Y/Z-Ausnahme an, schreibt work/future/codes); build_overclocked.py nimmt sie bei `--future` als Ersatz für `codes` (Sicherung build_overclocked_vor_code796_1412.py). Fix D bleibt.
- **Ergebnis 14.12. 20:43:** Rauchtest 16/16 im Ziel ohne Fehler (work/cpu_testlauf/2026-12-14_19-59-47.json); 3 Runden auf 2-4, 8-4, 4-4, 1-4, 7-4 alle ohne Fehler. Future-ISO auf 1.2.1: ‹ISO-Ordner›\Overclocked auf Riders Future.iso, 2 780 424 135 B, SHA-1 13c63a02f4eaf064dd6acbfd71d3dcd465458a17 (FST 0x67C7, Platz über Mod-Code 30 752 B). US bitgleich (DOL 694f8867…, REL 562bb3bc…).
- **Sicherungen:** work/umbenennung_sicherung/patches_us_vor_fixD_1412.py, build_overclocked_vor_fixD_1412.py, build_overclocked_vor_code796_1412.py, config_vor_future121_1412.json; Future-1.2-Basisdateien in work/future_basis_1.2; originale 1.2.1-Codeliste work/future_diag_sich/codes_121.bin.

### Future: Absturz bei „Normal Race“ (14.12., abends) – gesichert
- Menüweg in Dolphin per echter Tasteneingabe (work/future_menue/tasten.py, SendInput nur bei Dolphin vorne; Belegung work/dolphin_test GCPad1: X=A, Z=B, RETURN=Start, Pfeile). Speicher-Eingabe in GameControllers (0x801AF9F0) wirkt im Menü NICHT.
- Ursache: unsere TSGME (Future) entpackt +2,4 MB (24 Vorschauen RGB5A3 256×128, 24 Namen, Cup-Bilder). Futures Normal-Race-Bildschirm braucht ~3,06 MB aus dem oberen Heap (Video MENU01.SFD). Frei im Hauptmenü: Original 3,65 MB, mit unserer TSGME 1,16 MB → Überlauf, Hänger. Code-Patches unschuldig (alle Gruppen weggelassen: hängt weiter; Original-TSGME: läuft).
- Heap-Messung: gsHeapInfo bei 0x8021C318 (freeBytes, hiUsed, loFree, loStart, hiFree, hiStart).
- Nebenbefund: Future-ISO bootet in Dolphin nicht (FST bei 0xA5B98000 am ISO-Ende wird nicht gelesen → FST leer, _Main.rel not found); GC/Swiss liest sie.
- **Fixes umgesetzt (14.12. spät, freigegeben):** menu_variant.py Future-Zweig (patches_us.FUTURE_LAYOUT): Vorschauen/Cup-Bilder CMPR 128×64, Namen IA4 256×16, Cup-Streifen CMPR 512×256; Bauprüfung Reserve = 522 KB − Zuwachs entpackte Menüdatei, Abbruch unter 150 KB (aktuell +286 KB → 235 KB; gemessen 233 KB). Menüweg Normal Race → Free Race → Track Select → Kursliste (5 Einträge) → Player Entry → Rennen Sunset Heights in Dolphin geprüft (Schnellordner). US-Menüdateien bitgleich.
- gcm.py patch(): (A) Ende mit Nullen auf Vielfaches von 0x8000 (nur wenn nicht ausgerichtet), (B) passt die FST nicht an ihren Platz, werden kleine Dateien dahinter (≤ 1 MB) umgesetzt; Anhängen nur als Notweg. US-Patch alt/neu: bytegleich bis altes Ende. Sicherungen: work/umbenennung_sicherung/gcm_vor_fstfix_1412.py, menu_variant_vor_futuremenue_1412.py.
- Future-ISO 22:51: ‹ISO-Ordner›\Overclocked auf Riders Future.iso, 2 780 004 352 B, SHA-1 cb4d9394b103cc65aae08d2082259427d337968b; FST vorn bei 0x152300 (Datei „0“ umgesetzt). Prüfung der ISO in Dolphin noch offen (Dolphin an Nutzer abgegeben).

### Absturz beim Zerstören von Power-Objekten (GC-Test 14.12., Analyse Nacht 14./15.12.)
- **Absturzstelle (gesichert):** US-Mod-Laufzeit 0x804D70B8 = REL statisch 0x808D3378 (Laufzeit + 0x3FC2C0; Future: + 0x404300), TE-Decomp text.s 0xD3378: `lfs f1, 8(r4)` mit r4 = Bewegungstabelle `lbl_10009AE8[obj+0x67]` = 0. Code: Objektzustand `+0x64 == 2` (Fass mit Bewegung) liest beim Zerstören die Bewegung seines Slots.
- **Objekt-Init (gesichert, text.s 0xBD60):** `+0x64` (Art) kommt vom Objekttyp: 0x820→0, 0x821→1, **0x822→2**, 0x823→3, 0x824→4 (0x825→3). `+0x67` (Slot) = Layoutfeld +8 = „variant“, **direkt als Index**.
- **Slots (gesichert, Lader text.s 0x3F4D8ff.):** Jede Power-Gruppe 0x820–0x825 im Stufenarchiv belegt in Archivreihenfolge den nächsten Slot (gemeinsamer Zähler). Nur 0x822/0x823 füllen die Bewegungstabelle; 0x820/0x821/0x824/0x825 nur Modell (+ Trümmermodell).
- **Ursache (gesichert):** export_seaside kopiert für Fässer 0x822 die Splash-Canyon-Gruppe ans Ende der Region-Gruppen, die Fässer behalten variant 0 → Slot 0 = erste Gruppe der Region (0x825/0x824, ohne Bewegung) → Nullzeiger beim Zerstören. Ohne MMU liest Dolphin nur „Invalid read“ und läuft weiter, die GC friert ein.
- **Betroffen (Prüfung aller 16 Plätze gegen die gebauten Archive):** 1-4 Windfall (Slot 0 = 825), 3-4 Toad's (824), 5-4 Hyrule (824), 6-4 Mushroom Gorge (824), **7-4 Mementos (825, im GC-Test noch nicht gefahren)**. Nicht betroffen: 2-4, 4-4 (0x822 ist dort Slot 0), 8-4 (Fässer werden beim Export zu 0x820 v4). Gleiche Archive auch in Future.
- **Nebenbefund (vermutet):** 7-3 Data Highway nutzt 0x824 v0 → Slot 0 = 0x825 (kein Absturz, Art 4 braucht keine Bewegung, aber evtl. falsches Modell).
- **Lösungsvorschlag:** Im Exporter beim Kopieren einer Power-Gruppe die variant der Objekte dieses Typs um die Zahl der davor liegenden Power-Gruppen (0x820–0x825) erhöhen (1Y +1, 3Y +2, 5Y +3, 6Y +4, 7Y +2). route.json bleibt unverändert. Danach die fünf Strecken neu exportieren, Prüfung „Fass-Slot hat Bewegung“ in streckenpruefung aufnehmen; CPU-Tests mit MMU=True.

### Fass-Korrektur umgesetzt (15.12., Freigabe Nutzer „Ja“)
- **export_seaside.py** (Sicherung work/umbenennung_sicherung/export_seaside_vor_fassfix_1512.py): `POWER_SHIFT` / `power_shift(groups, objects)`. Kopiert der Export eine Fass-Gruppe 0x822/0x823 aus einer anderen Stufe, bekommen die Objekte dieses Typs im Layout (+8) die Zahl der Power-Gruppen 0x820–0x825 davor dazu (in der Reihenfolge der Kopierschleife; jede kopierte Power-Gruppe zählt mit). Andere Power-Typen behalten ihre variant (Sunset 1-3: Night-Chase-Autos 0x824 v3 sind schon auf den Slot hinter Metal Citys 0x825 geschrieben). route.json unverändert. Log-Zeile „power slots: 0x822 +n“.
- **Betroffen (gesichert, alle 16 Plätze geprüft):** 1-4 +1, 3-4 +2, 5-4 +3, 6-4 +4, 7-4 +2; alle anderen ohne Versatz.
- **Testexport** work/fassfix_test/<arc>{,M,V}: gegenüber work/us/stages nur Gruppe 0x131, darin nur die variant-Bytes geändert (gesichert).
- **Gesichert in Dolphin (MMU an, Testordner mit Hardlinks work/_fassfix_dolphin, Werkzeug work/fassfix_test/fass_dolphin.py):** Bewegungstabelle lbl_10009AE8 zur Laufzeit gelesen (Adresse aus lis/addi bei REL 0x808D3358/68): alt 1Y Slot 0 = 0 → Fahrer (Typ alle, 0xBD3 = 7, CPU 0xBC = 1) fährt ins Fass → „Unhandled Exception 2“. Neu: Fass-Slot gefüllt, je 4 Fässer durchfahren auf 1-4/3-4/5-4/6-4/7-4 ohne Absturz. Nebenbei: vorher zeigten die Fässer das Modell der Slot-0-Gruppe (auf 1-4 Metal-City-Säulen), jetzt das Fass.
- **Originale (gesichert):** Die Slot-Regel stimmt; andere Typen auf fremdem Slot sind normal (Digital Dimension 63× 0x824 v0 auf 0x825), 7-3 Data Highway ist also in Ordnung. Auffällig: White Cave (12) hat 24× 0x822 v1 ohne zweite Fass-Gruppe, Night Chase 5× 0x824 v3 ohne Slot (vermutet: Tabelle wird zwischen Rennen nicht geleert oder Objekte nur in anderen Modi).
- **streckenpruefung.py:** `fass_slots(archiv)` (Fehler „Fass-Slot ohne Bewegung“ / „Fass-Slot fehlt“, Hinweis bei fehlendem Slot anderer Typen), prüft je Platz das gebaute Archiv in work/us/stages (`--archive <ordner>` für andere).
- **dolphin_steuerung.py:** ERZWUNGEN enthält jetzt `[Core] MMU = True` (Sicherung dolphin_steuerung_vor_fassfix_1512.py).

### Rampen versenken (15.12., Freigabe Nutzer „Ja, mach das zusammen mit der Fass-Korrektur“)
- **Befund GC:** Vorderkante der Keile schwebte knapp über der Straße (Standard-lift 0,4 bzw. 0,15 über dem Rampenpunkt, Straße liegt oft tiefer), Figur fährt unter der Sprungfläche durch.
- **export_seaside.rampen_vorn(src, route):** misst je route.ramps-Eintrag den Boden aus level.bin (Kollisionsdreiecke, flags &6 = 0, |ny| > 0,5, alte Rampenmodelle ausgenommen) unter der Vorderkante: Ecken, halbe Breite, Mitte, dazu 1,5 davor; Treffer 4 unter bis 2 über dem Rampenpunkt, je Stelle die oberste Fläche. Vorderkante neu = min(alt, tiefster Boden − `RAMPE_VERSENKT` 0,5). Die obere Kante bleibt. Keil (rampen_keile) und Sprungfläche (ramp_kickers) nutzen dieselbe Vorderkante. route.json unverändert. Log „Rampen versenkt: n von m“.
- **Feld `hoehe_fest: true`** an einer Rampe in route.ramps: Höhe bleibt wie bisher (kein Versenken). Den Editor-Haken baut die BOOST-Karte (K9). `original: true` wird ohnehin nicht angefasst.
- **streckenpruefung:** Fehler „Rampen-Vorderkante schwebt“ (so wie der Exporter sie schreibt), Hinweis „Rampe ohne Boden unter der Vorderkante“; `python tools/streckenpruefung.py --rampen` listet alle Ordner in strecken/ mit route.ramps vorher/nachher.
- flaechen_kopie.py ruft rampen_keile/ramp_kickers ohne Messung auf (unverändert wie bisher).

### Mementos 7-4: Objekte, Rampen, Schienen sichtbar (15.12.)
- **Ursache unsichtbare Objekte (gesichert, live gelesen):** Bei Rundenwechsel-Strecken nahm das Spiel `gpsObjPortal` aus Gruppe 0x12D. Der Exporter schrieb dort eine Box mit Buchstabe 'A', also `gsaObjPortalType` = A,A,A. Alle Objekte tragen aber 'B' (rundenwechsel.BUCHSTABE). Darum waren Ringe, Itemboxen, Dash-Ringe und Schatten unsichtbar. Fix: export_seaside schreibt bei `rundenwechsel` `portal_all()` (Box 'B', A..C) auch nach 0x12D. Live danach C,B,A, alles sichtbar.
- **Rampen:** Die Rundenwechsel-Karte besteht nur aus den Spurhüllen, die Keile aus route.ramps fehlten. Fix: `rundenwechsel.karten(..., keile=)` hängt die Keile (gleiche Vorderkante wie rampen_vorn) an jede Spur.
- **Schienen:** Es gab kein sichtbares Modell. Fix: `karten(..., schienen=)` hängt den Metal-City-Balken (st01_rail02, ohne Leuchtmarken) an jede Spur.
- **route.json:** 65 Fässer 0x822 entfernt. 13 Schatten 0x1B6C eingesetzt (je Fassgruppe aus 5 Fässern einer, Boden aus der Spielkollision, Kennung `aus_fass`), insgesamt jetzt 19. Sicherung: work/umbenennung_sicherung/mementos_route_vor_fassfix_1512.json.
- **Dolphin (MMU, Testordner):**
  - Ringe, Itemboxen, Dash-Ringe und die Schiene sind sichtbar.
  - Die Trickrampe gibt Luft (+43, Rang S).
  - Bei ring2 wurde der Zustand Flug erreicht.
  - Schatten 0 ist vom Start aus sichtbar (work/fassfix_test/schatten/neu_02.png).
  - Kein Absturz.
- **Offen:**
  - Grind: Die CPU springt nicht auf die Schiene, kein Zustand 0x12 gesehen.
  - Ob das Zerstören eines Schattens Luft gibt, ist ungeprüft.
  - Die Schatten bei Teleport-Fotos waren nicht im Bild (vermutet: Blickrichtung/Abstand).
- **Rampen versenken, Spielkollision:** Die Vorderkante liegt auf 1-3…8-3, 2-4 und 7-4 0,33–1,37 unter dem Spielboden. Sunset 1-3 und SEGA-Mix 8-3 wurden in Dolphin über die Rampen gefahren, Zustand Rampe, Luft +20, Kante bündig.

### A1/A2/A4 Fliegerampe, Power-Objekte je Region, Schienen (15.12., Auftrag Nutzer „A1, A4 und A2 kannst du schonmal umsetzen.“)
**A1 Fliegerampe (gesichert aus den Originalen, Korrektur der Tabelle in Abschnitt 6):** Die Fliegerampe ist Kollisionstyp **0x11** (attr 0x110000, kind 2), nicht Typ 9. Typ 9 ist die optionale Absprungfläche. Original-Platten sind klein und flach (Green Cave ~24×25, ~2,5–3 Anstieg, ny 0,97; Splash Canyon Einzelplatten ~7×6). Hinter der Green-Cave-Platte fällt der Boden ~4 ab.
- **Exporter (export_seaside):** FLY wird als flache Platte gebaut: `FLY_HALB` 12, `FLY_LANG` 24, `FLY_HOCH` 2,5 (Werte aus route.ramps nur als Obergrenze, route.json bleibt unverändert, `_rampen_mass`).
  - Die Oberfläche ist ganz Typ 0x11.
  - Optik: Bild `st04_fly01` aus dem Green-Cave-Import des Nutzers (`FLY_BILD`, Textur `x_rampe_flugplatte`, UV 0–1 über die Platte). Ohne Import gibt es die erzeugte gelb/schwarze.
  - Rückwärtsrampe `FLY_RUECK` (Standard 12, normale Fahrbahn kind 0; Umgebungsvariable OC_FLY_RUECK=0 schaltet ab).
  - rundenwechsel zeichnet die Platte ebenfalls.
**A2 Power-Objekte je Region (gesichert, work/fassfix_test/power_liste.py):** Typ = Verhalten, Layout +8 = Slot = Modell aus der Power-Gruppenliste des Archivs (Archivreihenfolge, ein Zähler über 0x820–0x825).
| Stufe | Slots (Archivreihenfolge) | häufigstes Original-Objekt |
|---|---|---|
| 1 Metal City | 0x825 | 0x824 Slot 0 (1×) |
| 2 Splash Canyon | 0x822, 0x823, 0x823, 0x823 | 0x822 Slot 0 (Fass, 67×) |
| 3 Egg Factory | 0x824, 0x824 | 0x824 Slot 0 (24×) |
| 4 Green Cave | 0x822, 0x822 | 0x822 Slot 0 (61×) |
| 5 Sand Ruins | 0x824 ×3 | 0x824 Slot 1 (59×) |
| 6 Babylon Garden | 0x824 ×4 | 0x824 Slot 2 (74×) |
| 7 Digital Dimension | 0x825, 0x824 | 0x824 Slot 0 (63×); Original nutzt auch Slot 2, den es nicht gibt (25×) |
| 8 SEGA Carnival | 0x824 ×3, 0x820 ×3 | 0x824 Slot 2 (59×), 0x820 Slot 3/4/5 (54×) |
| 9 Night Chase | 0x824 ×3 | 0x824 Slot 3 (5×, Slot fehlt im Original!) |
| 10–16 | siehe power_liste.py | |
- **Regel im Export (`power_objects_for_base`, `POWER_STANDARD`):**
  - Bleibt: (Typ, Slot) wie im Original der Basisstufe, oder ein Nicht-Fass-Typ, dessen Gruppe hinten angehängt wird (Sunset: Night-Chase-Autos).
  - Alles andere wird das Standardobjekt der Region (Typ, Slot, par) und steht wie im Original über dem Boden (Medianhöhe, `power_hoehe.py`; Boden aus der Streckenkollision).
  - Feld `power_slot` (Platzhalter für den Editor, später BOOST-Karte): Slot der Region, auf vorhandene geklemmt.
- **Betroffen:** 1-4 Windfall → 0x824 Slot 0; 3-4 Toad's → 0x824 Slot 0; 5-4 Hyrule → 0x824 Slot 1; 6-4 Pilzschlucht → 0x824 Slot 2; 8-3 SEGA-Mix (Laternen 0x824 Slot 3 auf 0x820-Slot = Absturz) und 8-4 Termina → 0x820 Slot 4. Unverändert: 1-3, 2-3, 2-4, 3-3, 4-3, 4-4, 5-3, 6-3, 7-3.
**A4 Schienen (umgesetzt):** Maßgeblich ist die Editor-Rechnung `railCurve` = `streckenbau.rail_spline(points/scale, 4)` (zentripetales Catmull-Rom, ~alle 4 Riders-Einheiten).
- Der Export rechnet `rail_paths` aus `route.rails` neu (`schienen_frisch`). Liegen die Kontrollpunkte auf der alten Linie (≤ 0,5), bleibt die alte Linie, sonst wird neu gerechnet.
- Neu gerechnete Schienen bekommen neue sichtbare Balken (`schienen_balken`): alte Dreiecke entfernt, Stil aus den Texturen erkannt.
- **Abgleich aller Strecken (work/fassfix_test/schienen_abgleich.py):** Nur `mk_dino_dino_jungle` Schiene 1 weicht ab (107,5). Alle anderen liegen auf ihren Kontrollpunkten.
  - Alte Bauskripte schrieben `rails = rail_paths[::8]`, daher laufen die gespeicherten Linien 2–15 über den letzten Kontrollpunkt hinaus (Sunset 15, Mystic 11, Data 9). Die Editor-Kurve weicht bis 3,3 ab.
  - kopie_/original_ haben rails ohne rail_paths (eigener Weg, unberührt).
- **Empfehlung BOOST-Karte:** beim Speichern `rail_paths = rail_spline(points/scale, 4)` schreiben oder sich auf den Export verlassen.
- **Fahrtrichtung des Fahrers (gesichert 15.12., work/fassfix_test/richtung_probe.py):** f32 +0x1F4, +0x2F0, +0x434, +0x4F4 = Fahrtrichtung im Bogenmaß atan2(dx, dz). Schreiben beim Teleport dreht den Fahrer mit (`flug_test.py` FLUG_RICHTUNG=1); ohne das behält er die alte Richtung („falsche Richtung“-Schild, Rampen werden verfehlt).
- **Dolphin 15.12. (MMU an, Hardlink-Testordner work/_a1a2a4_dolphin, nur Testexporte, kein Neubau):**
  - **Toxic 3-3 Flugplatte:** Allzweck-Typ (0xBD3 = 7) erreicht Flug 0x13 an beiden Platten (Ringe 0/1 bzw. 10/11), früher auf Typ 9 nie.
    - Speed-Typ (0xBD3 = 1) ohne Rückwärtsrampe: an Platte 2 ein kleiner Hüpfer, Tempo min 0,51 (daneben 0,80).
    - Speed-Typ mit Rückwärtsrampe 12: min 0,75/0,77, kein Sturz.
  - **Pilzbrücke 2-4:** fly0 Flug 0x13; Speed-Typ ohne Verlust (0,86).
    - **Erste Kette nicht erreichbar:** Ringe 0–2 liegen 31/48/60 voraus und 12 über der Rampe, der Flug geht nur ~3,5 über die Rampe (Toxic 5,6). Getroffen wurden nur die bodennahen Ringe 6–8. Ketten nicht geändert, das ist Teil von A3.
    - fly1 (14 breit, 18 neben der Kurslinie): der Testfahrer steuert vor der Platte zur Linie und verfehlt sie, also nicht geprüft.
  - **Power-Objekte:** Windfall 1-4 (0x824 Slot 0 auf Metal Citys 0x825-Gruppe, keine Fremdgruppe mehr kopiert) und SEGA-Mix 8-3 (0x820 Slot 4): je 4 Objekte getroffen, kein Absturz.
  - **Dino 4-4 Schiene 1 (neu berechnet):** Die CPU springt auf keine Schiene (auch nicht auf die unveränderte 0), Grind damit nicht im Spiel bestätigt. Der Schienenanfang liegt im hohlen Baumstamm.
  - Original Green Cave 4-1 als Vergleich: Allzweck-Typ fliegt an der 0x11-Platte (0x13).

### A3 Flugringe / A5 Rampendrehung / Rampenart OPT (15.12., Freigaben Nutzer „Ja, gib beides weiter.“, „Ja, das kann automatisch korrigiert werden …“, Rückschreiben „Variante 2 finde ich einfacher.“)
**Dash-Ring im Spiel (gesichert, Dolphin, flug_test.py FLUG_SPUR):**
- Ein getroffener Ring setzt die Flugrichtung auf seine Drehung (Yaw/Pitch) und das Tempo (par0 200 ≈ Tempo 0,89–0,92 an +0xAAC). Danach sinkt der Flieger ~7–9 über 40.
- **par1 ist die Treffergröße (vermutet, aber klar gemessen):** Mit `[170, 0,8]` (alte Bauskripte) wurde der Ring auch bei genauem Durchflug (0,2 daneben) NICHT ausgelöst. Mit `[200, 1,0]` wie in den Originalen (180–260 / 1,0–1,1) schon bei 3,5 Abstand.
  - Der Export hebt jetzt jeden Ring auf mindestens `[200, 1,0]` (`flugkorrektur.RING_PAR_MIN`, route.json behält ihr par).
- Original-Ringe zeigen im Median 1,9° höher als die Gerade zum nächsten Ring (222 Ringe, Gierwinkel ±1,7°).
- Freier Flug von unserer Platte (24 lang, 2,5 hoch, Tempo 1,0): voraus/Höhe über der Vorderkante (9; 1,4) (17; 2,9) (31; 3,4–6,2) (44; ~7) (50; fällt). Green Cave Original: Ring 1 liegt 36 voraus / 12,8 hoch, der Ring zieht bis +46.
- Eine steilere Platte (10 lang = 14° wie das Original-ny 0,97) fliegt höher (5,1), aber Speed-Figuren hüpfen und verlieren Tempo (0,52). Darum bleibt sie flach.
- **Fahrtrichtung beim Teleport:** +0x1F4/+0x2F0/+0x434/+0x4F4 (siehe oben). Die CPU dreht im Flug ~8–10° über die Ringrichtung hinaus.

**Regeln (tools/flugkorrektur.py), im Export und beim Rückschreiben gleich:**
- Ring 1 nach einer Fliegerampe: 30 voraus, +6,0 über der Vorderkante (`RING1_FLY`, auf der gemessenen Bahn). Nach einer optionalen Sprungfläche: 36 / +9 (`RING1_OPT`, nicht in Dolphin geprüft).
- Abstand 40–65, gleichmäßig entlang der alten Kette neu verteilt.
- Ring 2 höchstens +5 über Ring 1 (Original-Median +3,9; +25 war im Spiel unerreichbar), danach −10…+0,5 je Ring.
- Drehung höchstens 30° je Ring: Regel ≤ 50°, Original-Median 29°, die CPU verfehlt bei 38° den nächsten Ring.
- Letzter Ring höchstens 15° zur Kursrichtung an der Landestelle (40 hinter dem letzten Ring).
- Keine Wand zwischen den Ringen und bis zur Landung. Sonst biegen die letzten m Abschnitte zur Kurslinie; Varianten über m und Abstand 41/46/52/60, die beste nach Regelprüfung.
- Ring mindestens 4 über dem Boden. Steigt das Gelände, entstehen Höhenstufen, gemeldet als „Höhenstufe“: Windfall Kette 0 (Gelände +60), Mystic 2, Oasis, Pilzschlucht, Mementos 1, SEGA-Mix, Bianco.
- Ringdrehung = Richtung zum nächsten Ring plus 4° nach oben (`PITCH_HUB`; 8° war zu viel). Letzter Ring = Kursrichtung.

**Dolphin Toxic 3-3 Kette 2 (Endwerte):** Ring 1 und Ring 2 lösen aus (Tempo-Sprung), Flug bis 121 voraus statt 85 (vorher wurde kein Ring getroffen). Ring 3 verfehlt die CPU seitlich (Übersteuern).

**Windfall „riesiger Abstand“:** kein Einheitenfehler. Export = route, ~40 Riders-Einheiten wie im Original (~52). Die 3–10 waren Leveleinheiten (Maßstab 4,07). Der Eindruck kam vermutlich daher, dass keine Ringe auslösten (par1 0,8).

**A5 Rampen:** strecke.js simulateJump nachgebaut (`flugkorrektur.sprung`, alle 5 Stufen der Kicker-Tabelle, Start ramp.p + 8 Leveleinheiten), Kollision = Spielkollision.
- Wand = erster Treffer ist Typ 1; Winkel = Rampenrichtung gegen die Kursrichtung an der Landestelle.
- Drehung um den Fußpunkt in 2,5°-Schritten bis ±30°, bis keine Stufe eine Wand trifft und der Winkel ≤ 15° ist.
- Ausgenommen: FLY, OPT, `original`.
- Dolphin Hyrule trick1 (−27,2° → −37,2°): ungeladener Sprung landet gerade (1,2 seitlich), keine Wand. Vorher 3 seitlich, danach starkes Nachlenken.
- `python tools/streckenpruefung.py --rampenlandung` listet alle Rampen.

**Rampenart OPT (optionale Sprungfläche, Kollision Typ 9 kind 2):** `ramps[].type = "OPT"`, `"form": "kante"|"rampe"`.
- kante: flacher Streifen 30×5, 0,1 über dem Boden, ohne Körper (`OPT_KANTE`).
- rampe: Keil 20×10×2,9 mit Trick-Textur (`OPT_RAMPE`).
- half_width/length/height aus der route gelten.
- Nicht in Dolphin geprüft (keine Strecke hat eine).

**Rückschreiben:** `python tools/flugkorrektur_zurueck.py [--schreiben] [strecke …]`.
- Ohne `--schreiben` nur ein Probelauf.
- Sicherung `work/korrektur_sicherung/<strecke>_<zeit>.json`, Protokoll `protokoll_<zeit>.md`.
- Ändert nur Ring pos/yaw/pitch und Rampen-heading. Das JSON-Format wird erkannt, sonst wird nicht geschrieben.
- **Noch nicht ausgeführt:** wartet, bis BOOST die Strecken nicht offen hat.
- `streckenpruefung --ringe` prüft die neuen Regeln (route und Export), `--ringe-alt` die alte Liste.
- **Bekannt:** fly_paths (Kollisionsboden/KI entlang der Kette) entsteht im Export vor der Ringkorrektur. Nach dem Rückschreiben passt es, bei Auto-Ketten nicht genau.

## Ringketten- und Fahrtregeln (15.12., tools/flugkorrektur.py, Export)
- **Auslösepunkt (gesichert):** Ein Dash-Ring löst etwa 5,5 vor seiner Mitte aus, die neue Richtung gilt ab dort. Darum zielt die Drehung jedes Rings vom Auslösepunkt (R[i] − e·5) auf den nächsten Ring (FK_AUSLOESE 5). Ringe seitlich zu verschieben (FK_QUER) hilft nicht, der Weg wandert mit; die Regel steht auf 0.
- **Gleitflug nach dem letzten Ring (gesichert):** etwa −3,5 je 12 voraus, geradeaus. Das Kettenende liegt höchstens 22 über dem Boden (FK_ENDE). Endet der Gleitweg nach mehr als 60 noch nicht, wird das Ende weiter gesenkt (GLEIT_MAX 50 +10 in der Prüfung).
- **Linie über Gelände:** Die Linie zwischen zwei Ringen bleibt mindestens 8 über dem Boden (LINIE_MIN; Windfall-Wurzel).
- **Decke:** Über die Optik (auch Flag 2, z. B. das Dino-Tunneldach) bleiben Ringe 8 unter einer Decke (DECKE_MIN).
- **Rampe am Hang:** Ring 1 geht mit dem Hang mit (Fußhöhe + 28 × Hang × 0,62; Hyrule fly1, gesichert).
- **Kette vor einer Pfadfahrt (Storm K1):** Endet eine Kette nahe einem Fahrtbeginn (130), fallen die Ringe hinter dem Auslöser weg. Die Kette sinkt bis 24 vor den Fahrtbeginn und 7 darüber (FAHRT_*, Abstieg bis −30 je Ring).
- **Gefälle steiler als der Gleitflug (Storm K2):** Gleitet man sonst ins Leere, kommen die letzten 3 Ringe auf die Kurslinie (≤ 8 seitlich, 5 darüber). Ein Gleitweg, der höchstens 15 über dem Hang bleibt, gilt als gut (am_hang).
- **Einzelring auf einer Kette** (näher als 45 an der Kettenlinie) ist ein Rest und entfällt (Sunset).
- **Schienenende auf einer Pfadfahrt (Sunset Speed 1):** Läuft die Schiene auf dem Fahrtweg aus, aber am Auslöser vorbei, bekommt die Fahrt einen zweiten Auslöser am Schienenende (Radius 20, Fahrt ab dem Punkt dort).
- **Schienen-Auslauf:** route „schienen_auslauf“ {"<Index>": Länge} verlängert den Boden-Korridor hinter einem offenen Schienenende (Dino Schiene 0: 180). Die Optikrampe zurück zum Kurs lag 100–155 neben der Linie und verlor ihren Boden.
- **Itembox ohne „variant“ → 11 (Zufall).** Sonst erbt sie die erste Box der Basisstufe (Stufe 7: Ring100, 8: AirMax).
- **Hohe Rampe (Vorschlag):** Typ BF springt kurz und hoch (vorn 0,46–0,69 statt 1,9–2,2). Ist bei FF eine Wand im Sprung, landet BF oft davor (Data Highway trick0, 10 weitere).
- Werkzeuge: work/fassfix_test/a3_gleit.py (Trockenlauf aller Ketten), testbau.py (Testordner, nimmt Testkopien aus work/fassfix_test/src).

### Rampen: Querneigung, Absprung an der Oberkante, feste Neigung (15.12.)
- `quer` (Anstieg je Einheit nach rechts, rechts = n = (−f.z, 0, f.x)): export_seaside setzt jede Ecke um `quer·w·g` höher, in ramp_kickers, rampen_keile (auch Fuß, FLY-Rücken) und rampen_vorn. rampen_vorn rechnet die Bodentreffer an den Ecken auf die Mitte um, damit die tiefste Ecke 0,5 unter dem Boden liegt. Ohne `quer` ist der Export byte-gleich (27 von 28 Strecken mit Kickern geprüft, die 28. ist Hyrule mit quer).
- Absprung: strecke.js `rampStart` und flugkorrektur `rampen_start` = Mitte der Oberkante (p + f·L, y + neigung·L + H + lift). Vorher galt p + 8 Level-Einheiten. Gemessen an 1023 Absprüngen: Rampenzustand ab 0,8–1,16 der Länge. solveCustom nutzt die echten Rampenmaße.
- `neigung_fest: true` (Editorfelder Neigung/quer, „Boden folgen“): set2_extras misst p.y/neigung nicht neu. editor_schutz wertet ramps als „eigen“, weil neigung/quer nicht im Stempel stehen.
- OPT (optionale Sprungflächen) werden bei Wand-/Landeprüfung und automatischer Drehung nicht geprüft (Nutzer 15.12.: „Geprüft werden müssen nur die Rampen, die von selbst auslösen“). War in rampen_drehen/--rampenlandung schon so.

## Kursbilder: Schienen weglassen, feste Kamera (15.12.)
- Die „gelbe Linie mit blauem Punkt“ in den Kursbildern von Windfall und Termina war kein Editor-Hilfsbild. Es waren die Grind-Schienen (Balken st01_rail00–02 aus add_rail_bars) im Automatikbild von tools/menu_preview.py. Bei Menügröße sehen sie wie Kurslinie und Markierung aus.
- menu_preview lässt st01_rail* jetzt weg, wie die unsichtbaren kol_*-Schichten. Gilt für jedes künftige Kursbild.
- render(..., kamera={auge, ziel, sicht_grad}) in Level-Einheiten. Ohne Argument gilt route.json „vorschau_kamera“, falls vorhanden, auch wenn ein Bauskript feste Werte übergibt.
  - Das Feld bleibt bei Neubauten erhalten (build_set2/set3/mkdd, editor_schutz.BEHALTEN).
  - Grundlage für den geplanten Editor-Knopf „Kursbild von hier“.
- Ohne Kamera ist das Automatikbild byte-gleich wie vorher (geprüft an Mystic).
