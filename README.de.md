# BOOST – Builder Of Original Stages & Tracks

*Eigene Strecken für Sonic Riders (GameCube) – US-Fassung und Sonic Riders Future*

**[English (main version) → README.md](README.md)**

BOOST ist ein Windows-Programm, mit dem du eigene Strecken für Sonic Riders baust, ins Kursmenü legst,
in Dolphin testest und am Ende eine spielbare ISO erzeugst. Es arbeitet ausschließlich mit **deiner eigenen
Kopie** des Spiels – dieses Repository enthält keine Spieldaten.

> **Stand:** erste öffentliche Fassung – pünktlich zu Weihnachten. Fehler bitte über *Issues* melden (Vorlagen:
> Strecke, BOOST, Musik, Frage). **Fragen und Fehlermeldungen beantworten wir nach dem 26. Dezember.**

**Videos:** [Trailer](https://youtu.be/hQb_WCRcSJo) · [Einrichtung – von der eigenen Disc zur spielbaren ISO](https://youtu.be/0cnhtVkjNEY) (englisch)

## Was BOOST kann

- **Projekt aus deiner ROM:** erkennt Sonic Riders US (`GXEE8P`) und Sonic Riders Future, entpackt die Disc und
  legt die 16 Originalstrecken mit Modellen und Texturen in deiner Bibliothek an.
- **Strecken-Editor:** Kurslinie, Breite und Fahrbahnbegrenzung, Abschnitte, Rampen mit Flugbahn-Vorschau,
  Grind-Schienen, Pfadfahrten, Ringe/Itemboxen/Dash-Panels, Flächen zeichnen, Himmel und Farben,
  Kollisionsansicht und Fahrersicht.
- **Baukasten & Bibliothek:** Strecken aus Bibliotheksteilen zusammensetzen, eigene Modelle importieren
  (OBJ, glTF/GLB, FBX binär).
- **Weitere Spiele einlesen (optional):** Teile aus anderen Spielen, die du besitzt, landen in deiner Bibliothek.
- **Kursmenü mit fünf Plätzen je Region:** Platz 1/2 = Originale (bearbeitbar, jederzeit zurücksetzbar),
  Plätze 3–5 für eigene Strecken, Grand Prix mit eigenem Cup.
- **Musik:** bis zu 5 Lieder je Strecke (A + Steuerkreuz), Auswahl beim Start. Die mitgelieferte Musikbelegung
  verweist auf 55 Lieder aus deinen eigenen Spielen *Sonic Heroes*, *Sonic Adventure 2: Battle*, *Mario Kart:
  Double Dash!!* und *Majora's Mask 3D* (für Termina Field) – jede Region; „Make all“ erzeugt sie. Alle anderen Liedplätze sind frei für deine eigene Musik.
- **Testen ohne ISO:** Schnellwechsel baut nur das Geänderte; Schnellstart springt in Dolphin direkt in eine
  Strecke; ein CPU-Testlauf lässt Computerfahrer jede Strecke abfahren und meldet Abstürze, Hänger und Stürze.
- **ISO bauen:** neue ISO mit eigener Spiel-ID für US und Future; HD-Texturen für Dolphin auf Wunsch.
- **Bauanleitungen (`.boost`):** Strecken ohne Spieldaten weitergeben. Eine Bauanleitung enthält nur deine
  eigene Arbeit und die Liste der benötigten Teile mit Prüfsumme. Wer sie lädt, baut die Strecke aus den
  **eigenen** Spielen nach – BOOST prüft, ob das Ergebnis bitgleich ist.

## Schnellstart

Ausführlich: **[GETTING-STARTED.de.md](GETTING-STARTED.de.md)**.

1. `BOOST.exe` aus den *Releases* laden (eine Datei, in einem leeren lokalen Ordner starten – nicht in OneDrive) **oder** mit Python 3.12+ (`numpy`, `Pillow`) `python boost/boost.py` starten.
   SHA-256 von `BOOST.exe` v1.0.0: `eb0fc229cd5f91165cf9aa4f4543b90beaa0fec64fd27e2db43c82ba6158fcdc`
2. „ROM wählen …“ → deine Sonic-Riders-US-ISO → „US-ROM umwandeln“.
3. „+ Neue Strecke …“ oder eine `.boost`-Bauanleitung ins Fenster ziehen. Die 16 Strecken von v1.0.0: `BOOST-recipes-v1.0.0.zip` unter *Releases*
   (16 Bauanleitungen + `Musikbelegung.json`).
4. Im Editor gestalten → „⚡ Schnellwechsel“ → „▶ Dolphin“.
5. Zufrieden? „US-ISO bauen“.

## Strecken in v1.0.0

Jede Strecke wird auf deinem Rechner aus Spielen gebaut, die du besitzt. **Alle Strecken brauchen Sonic Riders (GameCube, US-Fassung).**
Die Tabelle zeigt, welche Spiele jede Strecke zusätzlich braucht.

| Region | Platz 3 – neu | Nötige Spiele | Platz 4 – übernommen | Nötige Spiele | Platz 5 |
|---|---|---|---|---|---|
| 1 | Sunset Heights | *Sonic X Shadow Generations* (PC) | Windfall Island | *The Wind Waker* (GameCube) | – frei – |
| 2 | Moonlit Canyon | *Sonic Adventure DX* (GameCube) | Mushroom Bridge | *Mario Kart: Double Dash!!* (GameCube) | – frei – |
| 3 | Toxic Factory | *Sonic Adventure 2: Battle*, *Shadow the Hedgehog* (GameCube) | Toad's Factory | *Mario Kart Wii* (Wii) | – frei – |
| 4 | Mystic Jungle | *Sonic Heroes*, *Sonic Adventure 2: Battle* (GameCube) | Dino Dino Jungle | *Mario Kart: Double Dash!!* (GameCube) | – frei – |
| 5 | Oasis Ruins | *Sonic Adventure 2: Battle* (GameCube) | Hyrule Field | *Ocarina of Time 3D* (3DS) | – frei – |
| 6 | Storm Temple | – (nur Sonic Riders) | Mushroom Gorge | *Mario Kart Wii* (Wii) | – frei – |
| 7 | Data Highway | *Shadow the Hedgehog* (GameCube) | Mementos | *Persona 5 Royal* (PC) | – frei – |
| 8 | SEGA Legends | *Sonic Heroes*, *Sonic Adventure 2: Battle*, *Sonic Adventure DX* (GameCube), *Sonic X Shadow Generations* (PC) | Termina Field | *Majora's Mask 3D* (3DS) | – frei – |

**Alle Spiele für alle 16 Strecken:** Sonic Riders (US), Sonic Heroes, Sonic Adventure 2: Battle, Sonic Adventure DX,
Shadow the Hedgehog, The Wind Waker, Mario Kart: Double Dash!! (alle GameCube) · Mario Kart Wii (Wii) ·
Ocarina of Time 3D, Majora's Mask 3D (3DS) ·
Sonic X Shadow Generations, Persona 5 Royal (PC). Du brauchst nicht alle: Jede Strecke, die du bauen kannst, funktioniert für sich.

**Set 5 gehört dir.** Platz 5 jeder Region bleibt mit Absicht leer – im Kursmenü steht dort „– frei –“.
Leg mit BOOST eine Strecke auf einen Platz; sobald alle 8 Plätze von Set 5 belegt sind, wird **Cup 5** spielbar.
BOOST zeigt dir beim Laden einer Bauanleitung auch, welche Spiele sie braucht.

## Bekannte Einschränkungen (v1.0.0)

- **Story-Modus, Tag-Modus und Survival sind abgeschaltet**, und bei Freiem Rennen und Grand Prix fahren
  **höchstens 2 Spieler**. Die neuen Strecken sind für vier geteilte Bildschirme auf einem echten GameCube zu
  aufwendig. Story und Survival kommen mit einem Update zurück; Tag-Modus und 3–4 Spieler bleiben aus.
- **Computerfahrer nutzen auf den neuen Strecken keine Grind-Schienen.** Für dich als Spieler funktionieren die
  Schienen ganz normal.
- **Die Story-, Tutorial- und Menü-Demovideos sind durch kurze schwarze Platzhalter ersetzt.** Das Titel-Intro
  bleibt das Original.
- **16 Strecken sind dabei:** Platz 3 jeder Region hat 8 ganz neue Strecken, Platz 4 hat 8 Strecken, die aus
  anderen Spielen übernommen werden, die du selbst besitzt. (siehe *Strecken in v1.0.0*). **Platz 5 ist frei für deine eigenen Strecken.**
- **Eigene Strecken: lieber sparsam mit Kulisse, Modellen und Objekten.** Je mehr gleichzeitig im Bild ist, desto eher ruckelt es auf einem echten GameCube. Der Strecken-Editor warnt dich dabei selbst – Details in [GETTING-STARTED.de.md](GETTING-STARTED.de.md).

## Bekannte Fehler (alle behoben in v1.0.1)

Ein paar Ecken sind in 1.0 noch nicht ganz rund – sorry dafür! Sie stehen schon auf der Liste fürs nächste Update:

- **Sunset Heights:** Auf die Power-Abkürzung kommst du nur mit einem Sprung, und weiter hinten kannst du durch den Boden fallen.
- **Moonlit Canyon:** Die Power-Abkürzung ist in 1.0 geschlossen.
- **Toxic Factory:** Der letzte Dash-Ring der ersten Flugkette schickt dich direkt gegen eine Wand.
- **Oasis Ruins:** Einige Wand- und Deckenteile fehlen optisch, im Tunnel ploppt etwas auf,
  und auf einem echten GameCube kann die Strecke leicht ruckeln.
- **Hyrule Field:** An der Klippenkante liegt noch ein übrig gebliebenes Bodenstück.
- **Data Highway:** Fahrer können an beiden Boxenstopp-Paaren hängen bleiben.
- **SEGA Legends:** Es wird keine Rundenzeit angezeigt – die Strecke führt von A nach B statt im Kreis.

## Fahrplan

Ohne Termine – jedes Update erscheint, wenn alles passt.

**1.0.1 – Fehlerbehebungen** (kommt bald)
Behebt alles, was oben unter *Bekannte Fehler* steht.

**1.1.0 – Charakter-Update**
- **Eigene Charaktere erstellen** und **Charaktere aus anderen Spielen importieren** – wie immer nur von Discs,
  die du besitzt; BOOST liefert keine Spieldaten mit. Fertige Bauanleitungen für über 20 neue Figuren kommen mit.
- **Die zusätzlichen Figurenplätze frei belegen:** Figur in BOOST einfach auf einen Platz ziehen. Die Originalfiguren
  lassen sich nicht ändern, aber ersetzen – genau wie Strecken.
- **Charakter-Editor:** Typ und Zweittyp, Werte, Gewicht, Fahrverhalten, Angriff und mehr.
- **Regeln und Werte gehören zur Figur, nicht zum Platz** – eine Figur behält sie auf jedem Platz.
- Jede neue Figur bekommt eine eigene Stimme, eigene HUD-Symbole und ihren eigenen Namen beim Zieleinlauf.
- Angriffe, Gegenstände und Bewegungen verschiedener Figuren kombinieren, eigene Super-Formen, und zufällige
  CPU-Gegner aus allen Plätzen.
- **Klügere Computerfahrer:** Sie grinden auf Schienen, nehmen die Abkürzungen ihres Typs, befreien sich selbst,
  wenn sie festhängen, und fahren auf den neuen Strecken näher am Originalspiel.
- **Stärke der Computerfahrer im Einstellungsmenü wählbar.**
- **BOOST für den Mac.**

**1.2.0 – Gear-Update**
- **Eigene Extreme Gears erstellen und importieren** (auch hier nur von deinen eigenen Discs).
- **Gear-Plätze frei belegen.**
- **Eigene Gear-Werte festlegen.**
- **Computerfahrer wählen selbst ein Gear.**

**Später**
- Weitere übernommene Strecken: DK Mountain, Rainbow Road, Bianco Hills, Delfino Plaza, City Escape, Sand Hill,
  City in the Sky und Rooftop Run
- Story-Modus und Survival kommen zurück
- **Strecken, die sich von Runde zu Runde ändern:** Tag wird zu Nacht, ein Unwetter wird stärker, Deko kommt dazu –
  eingestellt im Editor über einen neuen Reiter „Runden“. Vorzeigebeispiel: Termina Field mit dem Mond aus Majora's Mask,
  der jede Runde tiefer steht. (Mementos wird schon in V1.0.0 jede Runde verzerrter.) Später vielleicht sogar ein anderer
  Streckenverlauf je Runde.
- Eigene Fähigkeiten je Figur, eigene Animationen
- Geister-Fahrten im Zeitfahren und ein Missionsmodus
- Halfpipes als Rampenart im Editor und eigene Intro-Kameraflüge für die Strecken
- Schnellerer Bau über mehrere Prozessorkerne
- Anbindung an Werkzeuge für Unreal-Engine-Spiele (zum Beispiel Tartarus aus Persona 3 Reload)

## Keine Spieldaten – bitte auch beim Teilen

- Dieses Repository enthält **nur eigenen Code und Dokumentation**: keine ROMs, keine entpackten Dateien,
  keine Texturen, Modelle, Kollisionen oder Musik aus Spielen, keine Dateien fremder Mods.
- Du brauchst deine **eigene, legal erstellte Kopie** von Sonic Riders (und ggf. der anderen Spiele).
- Teile Strecken nur als Bauanleitung (`.boost`) – niemals gebaute ISOs oder Stage-Dateien.

## Kompatibilität

- **Sonic Riders US (`GXEE8P`):** Grundlage, voll unterstützt.
- **Sonic Riders Future:** BOOST setzt die eigenen Strecken auf deine Future-ISO
  („Overclocked on Riders Future“). Nötig ist **Sonic Riders Future 1.2.1** (Vol. 1 Ch. 2.1); Fassung 1.2 wird
  abgelehnt – mit dem offiziellen Patch 1.2 → 1.2.1 von Riders Underground aktualisieren. Future ist ein eigenständiges
  Projekt eines anderen Teams.
- **Nicht kompatibel:** Sonic Riders Tournament Edition (komplett umgebautes Programm), PAL- und JP-Fassung als Grundlage.
- Dolphin (aktuelle Fassung) und echter GameCube (z. B. über Swiss).

## Für Bastler

- Technische Doku: [`boost/docs/WISSEN.md`](boost/docs/WISSEN.md) (Deutsch),
  [`boost/docs/KNOWLEDGE.md`](boost/docs/KNOWLEDGE.md) (English) – Archivformat, GNO-Modelle, Kollision,
  Kurslinie, Objekt-Layout, Menüs, Patch-Technik, Musik.
- Werkzeuge einzeln: `python tools/<werkzeug>.py --help`.

## Danksagungen

Ohne die Vorarbeit der Riders-Community gäbe es BOOST nicht. Liste: **[CREDITS.de.md](CREDITS.de.md)**.

## Lizenz und Rechtliches

Code: MIT, siehe [LICENSE](LICENSE).
Sonic Riders, Sonic the Hedgehog und alle zugehörigen Namen sind Marken von SEGA. Weitere genannte Spiele gehören
ihren jeweiligen Rechteinhabern. Dieses Projekt ist ein Fan-Projekt ohne Verbindung zu SEGA oder anderen
Rechteinhabern und wird nicht verkauft.
