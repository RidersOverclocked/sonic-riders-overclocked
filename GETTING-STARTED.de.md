# Erste Schritte mit BOOST

**[English (main version) → GETTING-STARTED.md](GETTING-STARTED.md)**

## 1. Was du brauchst

- Windows 10 oder 11, etwa **25 GB freien Platz** (eingelesene Spiele, Schnellwechsel, fertige ISO).
- **Sonic Riders, US-Fassung** (GameCube, Spiel-ID `GXEE8P`) als `.iso`, aus deiner eigenen Disc erstellt.
  Abbilder im Format `.rvz` vorher in Dolphin umwandeln: *Rechtsklick auf das Spiel → Konvertieren → ISO*.
- Optional: **Sonic Riders Future 1.2.1** (Vol. 1 Ch. 2.1) als `.iso`, wenn du deine Strecken auch dort fahren willst.
  Fassung 1.2 geht nicht – vorher mit dem offiziellen Patch 1.2 → 1.2.1 (Riders Underground) aktualisieren.
- **Dolphin** (aktuelle Fassung) zum Testen. Für echte GameCubes z. B. Swiss.
- **Microsoft Edge** (bei Windows dabei) – darin öffnet sich das BOOST-Fenster.
- Nur aus dem Quellcode: **Python 3.12+** mit `numpy` und `Pillow` (`pip install numpy pillow`).

## 2. Installieren und starten

**Variante A – fertige exe:** `BOOST.exe` aus den *Releases* laden (eine Datei, nichts zu entpacken). In einen
neuen, leeren **lokalen** Ordner legen, z. B. `C:\BOOST`, und doppelklicken. Dieser Ordner ist dein Projektordner: Beim
ersten Start packt BOOST seinen Code daneben aus (`boost\`, `tools\`) und legt dort Strecken, Bibliothek und ISOs ab.
**BOOST nie in OneDrive oder einem anderen Cloud-Ordner starten** – das Projekt wird viele GB groß.

**Auf eine neue Version wechseln:** BOOST schließen, `BOOST.exe` im selben Ordner durch die neue ersetzen
(die Version steht im Fenster, z. B. V1.0.0). Starten – sie packt ihren neuen Code selbst aus. Projekt, Bibliothek, Strecken und Bauanleitungen bleiben.

**Variante B – aus dem Quellcode:**
```powershell
git clone <repo-adresse> BOOST
cd BOOST
python boost/boost.py
```

Das Hauptfenster öffnet sich als App-Fenster. Oben rechts schaltet **DE · EN** die Sprache um.
BOOST beendet sich, wenn du das Fenster schließt und kein Auftrag mehr läuft.

Beim ersten Start sucht BOOST Dolphin und Edge selbst. Findet es etwas nicht, trägst du den Pfad im Reiter
**Bibliothek → Projekt & ROMs** ein. Die Einstellungen liegen in `boost/config.json` (nur auf deinem PC).

## 3. Deine ROM einlesen (einmalig)

Reiter **Bibliothek → Projekt & ROMs**:

1. **„ROM wählen …“** → deine `Sonic Riders (USA).iso`. BOOST erkennt die Fassung an Spiel-ID und Prüfsumme.
2. **„US-ROM umwandeln“** → dauert einige Minuten (Fortschritt unten unter *Aufträge*).
   Danach liegen die 16 Originalstrecken mit Modellen und Texturen in deiner Bibliothek.
3. Optional dasselbe mit **„Future-ROM umwandeln“**.

## 4. Die erste eigene Strecke

1. Reiter **Aktive Strecken → „+ Neue Strecke …“**: Name, Region, Form (Oval, Acht, Abschnitt), Länge, Breite,
   Untergrund, Himmel → **Anlegen**. BOOST baut die Strecke und legt sie auf den ersten freien Platz der Region.
2. Der **Strecken-Editor** öffnet sich. Die wichtigsten Modi:
   - **Route** – Kurslinie, Breite, Runden. **Begrenzung** – Randpunkte frei ziehen.
   - **Rampen** – setzen und drehen, die Bögen zeigen die Flugweite je Stufe.
   - **Schienen / Pfadfahrten** – Grind-Schienen und Pfade, die den Fahrer tragen.
     Das Häkchen **Ende offen** ist für Schienen, die über den Streckenrand hinaus enden: Es öffnet im Spiel die
     unsichtbare Seitenwand dort, wo die Schiene endet. Wirkt beim nächsten Schnellwechsel bzw. ISO-Bau; die Übersicht
     zeigt dann „· Ende offen“.
   - **Objekte** – Ringe, Itemboxen, Dash-Panels, Power-Objekte (Pinsel: einzeln, Reihe, Bogen).
   - **Flächen** – fehlenden Boden oder Wände zeichnen.
   - **⚙ Einstellungen** – Texturen, Himmel, Einfärbung, Leitplanken → *Speichern & neu bauen*.
     Unter **„Himmel & Nebel“** wählst du für jede Strecke den **Himmel** („Standard des Platzes“ oder eine
     Originalstufe, mit Vorschaubild), die **Stimmung** (Tag, Abend, Nacht, Sturm, Cyberspace) und **„Nebel und
     Licht passend zum Himmel“** – oder Nebel und Licht einzeln. Der Himmel gehört zur Strecke, nicht zum Platz im
     Kursmenü. Auf den Fabrik-Plätzen (Region 3) zeichnet das Spiel keinen Himmel, dort wirken nur Nebel und Licht.
     Das wirkt nach dem Speichern beim nächsten Schnellwechsel bzw. ISO-Bau, neu bauen ist nicht nötig.
     Unter **„Zaun am Streckenrand“** stellt **„Zaun an beiden Rändern“** im Spiel einen Zaun an beide Ränder der
     Fahrbahn (nur Optik). Wo kein Boden liegt oder die Strecke springt, bleibt er weg. Die Textur wählst du aus
     „Texturen dieser Strecke“ oder „Zäune anderer Strecken“ – oder ein Lattenzaun aus einer Holztextur der
     Strecke –, dazu die **Höhe**, mit Vorschaubild. Auch das wirkt
     nach dem Speichern beim nächsten Schnellwechsel bzw. ISO-Bau, neu bauen ist nicht nötig. „Himmel & Nebel“ und
     „Zaun am Streckenrand“ wirken auch bei Strecken mit eigenem Bauskript.
   - Haken **Kollision** zeigt, was das Spiel sieht (grün Boden, rot Wand, blau Wasser, lila tödlich).
   - **▶ Fahrersicht** fährt die Linie im Renntempo ab.
3. Speichern. Die Strecke wird neu gebaut.
4. **Tipp: lieber sparsam bauen.** Je mehr Kulisse, Modelle und Objekte gleichzeitig im Bild sind, desto eher
   ruckelt es auf einem echten GameCube. Der Strecken-Editor warnt dich selbst:
   - In der Prüfliste steht dann z. B. *„GameCube: Bereich … zeichnet zu viel (bis … Dreiecke im Blick) – ruckelt
     wahrscheinlich“*. Unter **▦ Weltenteile** siehst du die Ampel: grün bis 35.000, gelb bis 45.000 Dreiecke im Blick.
   - *„… Kollisionsdreiecke – die Originale haben 2.000–4.000“* heißt: die Strecke hat sehr viel Kollision.
   - *„… Objekte – mehr als 520 lädt das Spiel nicht zuverlässig“*: bleib bei den Objekten unter 520.
   - *„Strecke liegt zu weit vom Ursprung (größte Koordinate …, Grenze 32.000) – Weltenteile werden im Spiel nicht
     gezeichnet“*: Das Spiel kann die Bereiche nur nahe der Mitte der Welt verwalten, sonst bleibt die Strecke
     unsichtbar. Abhilfe: die Strecke näher an den Ursprung schieben, oder Weltenteile ausschalten bzw. eine Zone
     „immer sichtbar“ über die ganze Strecke legen.
   Nimm solche Meldungen ernst: Kulisse über **Weltenteile** in Bereiche aufteilen, damit das Spiel Fernes
   ausblendet, oder Kulisse und Objekte reduzieren.

## 5. Testen in Dolphin

Reiter **Aktive Strecken**:

1. **„⚡ Schnellwechsel US“** – baut nur, was sich geändert hat (kein ISO nötig).
   Nach dem Verschieben von Strecken oder dem Ändern der Musik einmal neu ausführen, sonst zeigt Dolphin alte Namen.
   BOOST erinnert unter den Knöpfen daran: *„⚠ Schnellordner US veraltet (Stand …): Platzbelegung, Musik, Menübilder
   seitdem geändert – im Spiel stehen noch alte Namen, Bilder oder Lieder. Bitte ⚡ Schnellwechsel US.“*
2. **„▶ Dolphin: Schnellwechsel US“** – startet das Spiel. Oder **„▶ r-v“** direkt am Platz: springt sofort ins Rennen.
3. Optional **CPU-Testlauf**: Strecken anhaken → *Testlauf starten*. Computerfahrer fahren jede Strecke;
   Stürze, Hänger und Abstürze erscheinen als Liste, ein Klick springt im Editor an die Stelle.

## 6. Kursmenü einrichten

Im Raster unter **Aktive Strecken** hat jede Region fünf Plätze:
- **Platz 1 und 2:** die Originale. Im Editor bearbeitbar, mit **„Auf Original zurücksetzen“** jederzeit wieder wie vorher.
- **Plätze 3–5:** eigene Strecken. Aus der Sammlung rechts auf einen Platz ziehen; belegte Plätze lassen sich tauschen.
  Vorschaubild und Minikarte erzeugt BOOST selbst.
- **Set 5 gehört dir:** In v1.0.0 belegen die 16 mitgelieferten Strecken die Plätze 3 und 4, Platz 5 jeder Region
  bleibt mit Absicht leer (im Kursmenü „– frei –“). Leg dort deine eigenen Strecken ab – sobald alle 8 Plätze von
  Set 5 belegt sind, wird **Cup 5** spielbar.

## 7. Die fertige ISO

Reiter **Bauen & Extras → Patchen & Testen → „US-ISO bauen“** (bzw. *Future-ISO bauen*).
Die ISO bekommt eine eigene Spiel-ID, deine Original-Spielstände bleiben unberührt.
**„Ausgabeordner öffnen“** zeigt sie dir. Spielen in Dolphin oder auf dem GameCube.

**Die gebaute ISO enthält Spieldaten – gib sie nicht weiter.**

## 8. Strecken teilen: Bauanleitungen

- **Speichern:** Reiter **Streckenliste → „Bauanleitung speichern“**. Es entsteht `bauanleitungen/<strecke>.boost`.
  BOOST baut dabei probeweise nach und bricht ab, falls Spieldaten in der Datei landen würden.
- **Laden:** `.boost`-Datei ins Fenster ziehen oder **„Bauanleitung laden …“**. BOOST zeigt, welche Teile
  vorhanden sind und welche fehlen, z. B. *„Für diese Strecke brauchst du Sonic Adventure DX (GameCube)“*.
  Nutzt der Zaun am Streckenrand ein Bild aus einer Strecke, die dir fehlt, warnt BOOST: *„Der Zaun am Streckenrand
  nutzt ein Bild der Strecke „…“, die in deinem Projekt fehlt – ohne sie bleibt der Zaun weg. „…“ ebenfalls bauen
  bzw. importieren.“* (Beim Laden mehrerer Bauanleitungen: *„Zaun braucht die Strecke „…““*.)
- **Andere Spiele** liest du unter **Bibliothek → Bibliothek ansehen & erweitern → „Disc-Abbild / ROM einlesen …“** ein.
  Jede Region funktioniert, solange die benötigten Teile gleich sind.
- **Disc-Liste von Redump (optional):** BOOST hat eine kleine eingebaute Liste der Originaldiscs der unterstützten Spiele.
  Für die mitgelieferten Strecken wird die Disc-Liste nicht benötigt, für Community-Strecken aus weiteren Spielen aber
  schon. So geht es: auf redump.org/downloads das Datfile von *Nintendo - GameCube* herunterladen, dann in BOOST
  **Bibliothek → Projekt & ROMs → „Disc-Liste laden …“** und die Datei (.zip oder .dat) wählen. Ohne sie wird eine
  GameCube-Disc, die BOOST nicht kennt, als *veränderte Disc* eingelesen; das Protokoll des Auftrags sagt das mit Link.

## 9. Wenn etwas nicht klappt

| Meldung / Problem | Lösung |
|---|---|
| „Spiel-ID … ist keins der unterstützten Spiele“ | Für Sonic Riders wird die **US-Fassung** gebraucht (nicht PAL/JP). |
| „komprimiertes Abbild“ | `.rvz`/`.gcz` in Dolphin nach ISO konvertieren. |
| „level.bin WEICHT AB“ beim Laden einer Bauanleitung | Ein Spiel liegt in anderer Fassung vor. Issue *Strecke* mit Protokoll öffnen. |
| Dolphin startet nicht aus BOOST | Pfad zu `Dolphin.exe` unter *Projekt & ROMs* prüfen. |
| Rennen springt nach ~1 min zum Titel | In Dolphin einen Controller (Standard-Controller) an Port 1 einstellen. |
| Sonstiges | Issue öffnen, Protokoll aus *Aufträge* anhängen (keine Spieldateien anhängen!). |

## 10. Bekannte Einschränkungen (v1.0.0)

- **Story-Modus, Tag-Modus und Survival sind abgeschaltet**, und bei Freiem Rennen und Grand Prix fahren
  **höchstens 2 Spieler**. Die neuen Strecken sind für vier geteilte Bildschirme auf einem echten GameCube zu
  aufwendig. Story und Survival kommen mit einem Update zurück; Tag-Modus und 3–4 Spieler bleiben aus.
- **Computerfahrer nutzen auf den neuen Strecken keine Grind-Schienen.** Für dich als Spieler funktionieren die
  Schienen ganz normal.
- **Die Story-, Tutorial- und Menü-Demovideos sind durch kurze schwarze Platzhalter ersetzt.** Das Titel-Intro
  bleibt das Original.
- **16 Strecken sind dabei:** Platz 3 jeder Region hat 8 ganz neue Strecken, Platz 4 hat 8 Strecken, die aus
  anderen Spielen übernommen werden, die du selbst besitzt. (Liste in [README.de.md](README.de.md#strecken-in-v100)). **Platz 5 ist frei für deine eigenen Strecken.**
- **Auf einem echten GameCube kann Oasis Ruins stellenweise noch langsamer laufen** – daran arbeiten wir. Alle anderen Strecken laufen flüssig.
- **Eigene Strecken: lieber sparsam mit Kulisse, Modellen und Objekten.** Je mehr gleichzeitig im Bild ist, desto eher ruckelt es auf einem echten GameCube. Der Strecken-Editor warnt in der Prüfliste und unter „Weltenteile“ (siehe Abschnitt 4).

### Geplant für Updates

- Weitere übernommene Strecken: DK Mountain, Rainbow Road, Bianco Hills, Delfino Plaza, City Escape, Sand Hill,
  City in the Sky und Rooftop Run
- Story-Modus und Survival kommen zurück
- Computerfahrer nutzen Grind-Schienen
- Schnellerer Bau über mehrere Prozessorkerne
- Anbindung an Werkzeuge für Unreal-Engine-Spiele (zum Beispiel Tartarus aus Persona 3 Reload)
