// BOOST language switch (Deutsch / English). The pages are written in German; with English chosen
// (localStorage "boost-lang" = "en", set in the BOOST main window) visible texts, tooltips and
// placeholders that have an entry here are replaced - also in parts added later (MutationObserver).
// Texts without an entry stay German.
(function () {
  const EN = {
    // BOOST main window
    "Herkunft": "Origin", "bitte wählen …": "please choose …", "Selbst erstellt": "Made by me", "Aus einem Spiel / einer Mod": "From a game / a mod",
    "Spiel oder Mod, z. B. Sonic Unleashed": "game or mod, e.g. Sonic Unleashed", "Eingelesene Spiele": "Games read in",
    "Nur selbst erstellte Modelle werden in Bauanleitungen mitgegeben. Bei Modellen aus Spielen oder Mods steht dort nur ein Verweis. Für die Angabe bist du selbst verantwortlich.":
      "Only self-made models are included in recipes. Models from games or mods are only referenced. You are responsible for this statement.",
    "für Sonic Riders (US & Future)": "for Sonic Riders (US & Future)", "Projekt": "Project",
    "Modelle und Texturen aller Quellen ansehen": "View models and textures of all sources", "Eigene Modelle importieren": "Import your own models",
    "OBJ, glTF/GLB, FBX (binär) mit Texturen → Bibliothek „Eigene Modelle“.": "OBJ, glTF/GLB, FBX (binary) with textures → library “Own models”.",
    "1 Einheit = 1 Riders-Einheit (≈ 1 m).": "1 unit = 1 Riders unit (≈ 1 m).", "Maßstab": "Scale", "Oben": "Up", "aus der Datei": "from the file",
    "je Objekt ein Modell": "one model per object",
    "Sonic Riders Overclocked (von BOOST gebaut)": "Sonic Riders Overclocked (built by BOOST)", "Overclocked auf Riders Future (von BOOST gebaut)": "Overclocked on Riders Future (built by BOOST)",
    "Strecken aus Bibliotheksteilen zusammensetzen": "Assemble tracks from library parts",
    "So funktioniert es": "How it works", "Lautstärke": "Volume", "■ Stopp": "■ Stop", "Stopp (Leertaste)": "Stop (space bar)",
    "Sonic Riders Overclocked – Musik-Editor": "Sonic Riders Overclocked – Music editor",
    "Kopiert die Lieder aus deiner SR-Future-ISO in die freien Plätze": "Copies the songs from your SR Future ISO onto the free slots",
    "Future-Musik übernehmen …": "Take over Future music …",
    "Kurslinie, Abkürzungen, Rampen, Schienen, Objekte, Zielplätze": "Course line, shortcuts, ramps, rails, objects, finish positions",
    "5 Lieder je Strecke (A und Steuerkreuz), Schnitt, Schleife, Lautstärke": "5 songs per track (A and D-pad), cut, loop, volume",
    "Streckenbilder mit Liedern, Minikarten, Pakete und KI-Vergrößerung": "Track pictures with songs, minimaps, packs and AI upscaling",
    "Noch kein Auftrag. Der erste Build dauert etwa 20–25 Minuten, spätere etwa 8–10 Minuten.": "No job yet. The first build takes about 20–25 minutes, later builds about 8–10 minutes.",
    "Charaktere": "Characters", "Figurenauswahl": "Character select", "Figuren zum Hineinziehen": "Characters to drag in",
    "Figur aus der Liste rechts auf einen Platz 17–31 ziehen · belegte Plätze lassen sich verschieben und tauschen · Klick auf einen Platz zeigt die Figurenkarte":
      "drag a character from the list on the right onto a slot 17–31 · occupied slots can be moved and swapped · click a slot to see its character card",
    "Aktive Strecken": "Active tracks", "Streckenliste": "Track list", "Bauen & Extras": "Build & extras", "Strecken zum Hineinziehen": "Tracks to drag in",
    "Strecke aus der Liste rechts auf einen Platz ziehen · belegte Plätze lassen sich verschieben und tauschen · dann ⚡ Schnellwechsel": "drag a track from the list on the right onto a slot · occupied slots can be moved and swapped · then ⚡ quick swap",
    "alle Strecken alphabetisch · im Editor öffnen, neu bauen, Bauanleitung speichern": "all tracks A–Z · open in the editor, rebuild, save recipe",
    "Alle Strecken (A–Z)": "All tracks (A–Z)", "Bibliothek ansehen & erweitern": "View & extend the library", "Aufträge": "Jobs",
    "Schnellwechsel, Bauen, Einlesen – Klick auf einen Auftrag zeigt sein Protokoll": "quick swap, building, reading games – click a job to see its log",
    "Für den GameCube unter „Bauen & Extras“ die ISO bauen.": "For the GameCube, build the ISO under “Build & extras”.", "Keine Strecke gefunden.": "No track found.",
    "Projekt & ROMs": "Project & ROMs", "Basis-Spiele und die von BOOST gebauten Fassungen": "base games and the versions built by BOOST",
    "ROM wählen …": "Choose ROM …", "Weitere Spiele": "More games", "Disc-Abbild einlesen …": "Read disc image …", "Disc-Abbild / ROM einlesen …": "Read disc image / ROM …",
    "Sonic X Shadow Generations einlesen …": "Read Sonic X Shadow Generations …",
    "Diese Strecke baut BOOST selbst: Bauplan speichern, dann im Strecken-Editor „Neu bauen“": "BOOST builds this track itself: save the plan, then “Rebuild” in the track editor",
    "PC-Spielordner einlesen …": "Read PC game folder …",
    "Sonic X Shadow Generations oder Persona 5 Royal (PC) – Steam: Rechtsklick auf das Spiel → Verwalten → Lokale Dateien durchsuchen":
      "Sonic X Shadow Generations or Persona 5 Royal (PC) – Steam: right-click the game → Manage → Browse local files",
    "Alle Bauanleitungen speichern": "Save all recipes",
    "Speichert eine Bauanleitung für jede Strecke auf einem Menüplatz, am Ende steht eine Liste: gespeichert, nicht gespeichert und warum":
      "Saves a recipe for every track on a menu slot; at the end a list shows: saved, not saved and why",
    "Wii-U-Spielordner einlesen …": "Read Wii U game folder …",
    "Aus der Bibliothek (Ort mit Fahrlinie)": "From the library (place with a driving line)", "Ort": "Place",
    "Aus einem Spiel (eigene Wegpunkte auf einer Karte)": "From a game (own waypoints on a map)",
    "Strecke aus einem Spiel": "Track from a game", "1. Ort": "1. Place", "2. Runde": "2. Lap", "3. Wegpunkte": "3. Waypoints", "4. Prüfen und anlegen": "4. Check and create",
    "Einen Ort aus deiner Bibliothek wählen, die Wegpunkte der Runde in die Draufsicht klicken, prüfen, anlegen. BOOST folgt dem Boden zwischen den Punkten und bringt die Runde auf Riders-Größe.":
      "Choose a place from your library, click the lap's waypoints into the top view, check, create. BOOST follows the floor between the points and scales the lap to Riders size.",
    "Suchen, z. B. Wind Waker Room11": "Search, e.g. Wind Waker Room11", "Name": "Name", "z. B. Windfall Island": "e.g. Windfall Island",
    "Region (Platz im Kursmenü)": "Region (slot in the course menu)", "Form": "Shape", "Rundkurs": "Circuit", "Abschnittsstrecke (von A nach B)": "Point-to-point (A to B)",
    "Länge einer Runde (Riders)": "Lap length (Riders units)", "Meer / See als befahrbares Wasser auf Höhe": "Sea / lake as rideable water at height",
    "Himmel": "Sky", "Tag": "Day", "Abend": "Evening", "Nacht": "Night", "Sturm": "Storm", "Cyberspace": "Cyberspace",
    "Klick: Punkt setzen · Klick auf die Linie: Punkt einfügen · Ziehen: verschieben · Rechtsklick: löschen · Doppelklick: Beschriftung · Mausrad: zoomen · Leertaste oder mittlere Taste + Ziehen: verschieben der Ansicht":
      "Click: set point · click on the line: insert point · drag: move · right click: delete · double click: label · wheel: zoom · space or middle button + drag: pan the view",
    "Rückgängig": "Undo", "Alle löschen": "Remove all", "Prüfen": "Check", "Anlegen": "Create", "Schließen": "Close",
    "Erst links einen Ort wählen.": "Choose a place on the left first.",
    "Orte eingelesener Wii-, 3DS- und Wii-U-Spiele mit eigener Fahrlinie. Fahrlinie, Kollision und Startpunkt kommen aus dem Spiel, Ringe, Itemboxen, Rampen und Schienen setzt BOOST.":
      "Places of Wii, 3DS and Wii U games you read in, with their own driving line. Driving line, collision and start come from the game; BOOST adds rings, item boxes, ramps and rails.",
    "GameCube (.iso), Wii (.iso/.wbfs/.rvz), 3DS (entschlüsselt: .3ds/.cci/.cxi), N64 (Ocarina of Time, Majora's Mask). Voll unterstützt: Sonic Heroes, Shadow, SA2 Battle, SADX, Super Mario Sunshine, Wind Waker, Twilight Princess, Mario Kart Double Dash, Mario Kart Wii, Mario Kart 7, Zero Gravity. Andere Spiele: Modelle, Texturen, Kollision und Kursdaten in Nintendo-Standardformaten. Große Orte bekommen zusätzlich eine Fassung im GameCube-Maß (_gc).":
      "GameCube (.iso), Wii (.iso/.wbfs/.rvz), 3DS (decrypted: .3ds/.cci/.cxi), N64 (Ocarina of Time, Majora's Mask). Fully supported: Sonic Heroes, Shadow, SA2 Battle, SADX, Super Mario Sunshine, Wind Waker, Twilight Princess, Mario Kart Double Dash, Mario Kart Wii, Mario Kart 7, Zero Gravity. Other games: models, textures, collision and course data in Nintendo standard formats. Big places also get a copy at GameCube size (_gc).",
    "Entschlüsselter Spielordner (wie in Cemu) mit code, content und meta. Getestet: Mario Kart 8. Große Orte bekommen zusätzlich eine Fassung im GameCube-Maß (_gc).":
      "Decrypted game folder (as used by Cemu) with code, content and meta. Tested: Mario Kart 8. Big places also get a copy at GameCube size (_gc).",
    "für Bauanleitungen: Teile anderer Strecken kommen aus deinen eigenen Spielen": "for recipes: parts of other tracks come from your own games", "US-ROM umwandeln": "Convert US ROM", "Future-ROM umwandeln": "Convert Future ROM",
    "Projektordner öffnen": "Open project folder", "Ausgabeordner öffnen": "Open output folder", "Strecken": "Tracks",
    "die dritten Strecken jeder Region · Vorschau, Minikarte, Prüfbericht": "the third track of every region · preview, minimap, check",
    "+ Neue Strecke …": "+ New track …", "Im Editor öffnen": "Open in editor", "Neu bauen": "Rebuild", "Werkzeuge": "Tools",
    "Strecken-Editor": "Track editor", "Musik-Editor": "Music editor", "Baukasten": "Construction kit", "Bibliothek": "Library",
    "Öffnen": "Open", "Ordner": "Folder", "Musik": "Music", "Patchen & Testen": "Patch & test", "US-ISO bauen": "Build US ISO",
    "Future-ISO bauen": "Build Future ISO", "ISO-Fingerabdruck": "ISO fingerprint",
    "HD-Texturen für Dolphin erzeugen": "Make HD textures for Dolphin",
    "Autor im Disc-Banner": "Disc banner author",
    "Steht als Autor im Disc-Banner (Dolphin-Spieleliste, GameCube-Menü). Höchstens 31 Zeichen, Latin-1. Leer = „BOOST“. Gilt ab dem nächsten ISO-Bau.":
      "Shown as the author in the disc banner (Dolphin game list, GameCube menu). At most 31 characters, Latin-1. Empty = “BOOST”. Applies from the next ISO build.",
    "Nur für Dolphin – auf dem GameCube werden HD-Texturen nicht benutzt. Kostet etwa 40 Minuten mehr je Bau. Gilt für ISO-Bau und Schnellwechsel.":
      "Dolphin only – the GameCube does not use HD textures. Takes about 40 minutes more per build. Applies to the ISO build and the quick swap.",
    "Musikbelegung speichern": "Save music assignment", "Musikbelegung laden …": "Load music assignment …",
    "Speichert, welches Lied auf welchem Platz liegt, als bauanleitungen/Musikbelegung.json – Lieder aus Spielen nur als Verweis, eigene nur mit Namen, keine Musikdaten":
      "Saves which song is on which slot as bauanleitungen/Musikbelegung.json – game songs only as a reference, own songs only by name, no music data",
    "Musikbelegung.json eines anderen PCs laden: die Lieder werden nur vorgemerkt und dann aus deinen eigenen Discs erzeugt – nichts wird überschrieben":
      "Load Musikbelegung.json from another PC: the songs are only noted and then made from your own discs – nothing is overwritten",
    "Erstellt neben der gebauten US-ISO eine Liste aller Dateien mit Prüfsummen (…fingerabdruck.json) – zum Vergleich mit einer auf einem anderen PC gebauten ISO":
      "Writes a list of all files with checksums next to the built US ISO (…fingerabdruck.json) – to compare with an ISO built on another PC",
    "Minikarten": "Minimaps", "▶ Dolphin: Overclocked": "▶ Dolphin: Overclocked", "▶ Dolphin: Overclocked auf Riders Future": "▶ Dolphin: Overclocked on Riders Future",
    "Riders Future ist ein eigenes Projekt eines anderen Teams – BOOST setzt nur die Overclocked-Strecken darauf.": "Riders Future is a separate project by another team – BOOST only puts the Overclocked tracks on top of it.",
    "Gebaut: Overclocked": "Built: Overclocked",
    "Diesen Platz direkt im Test-Dolphin starten – ohne Menüs (vorher den Schnellwechsel bauen)": "Start this slot directly in the test Dolphin – no menus (build the quick swap first)", "Schnellstart mit": "Quick start with", "CPU-Testlauf": "CPU test run",
    "Jede gewählte Strecke wird einmal komplett von CPU-Fahrern gefahren, so schnell wie der PC kann – Fehler landen in der Liste, Klick zeigt die Stelle im Strecken-Editor": "Every chosen track is raced once by CPU riders, as fast as the PC can – errors go to the list, a click shows the spot in the track editor",
    "▶ Testlauf starten": "▶ Start test run", "■ Testlauf abbrechen": "■ Stop test run",
    "Startet das Test-Dolphin und fährt die angehakten Strecken nacheinander (vorher den Schnellwechsel bauen)": "Starts the test Dolphin and races the ticked tracks one after another (build the quick swap first)",
    "Beendet den Testlauf nach der aktuellen Strecke": "Ends the test run after the current track", "Runden": "Laps", "Fahrer": "Riders",
    "Mehr Fahrer = mehr Linien und Figurentypen (Speed, Flug, Power)": "More riders = more lines and character types (speed, fly, power)",
    "Spiel: wie „Schnellstart mit“ oben": "Game: as “Quick start with” above", "alle": "all", "keine": "none",
    "Das Test-Dolphin ist gerade beschäftigt (Schnellstart oder CPU-Testlauf läuft).": "The test Dolphin is busy (quick start or CPU test run running).",
    "Keine Strecke gewählt": "No track chosen",
    "Unter dem Boden": "Below the floor", "Weit weg von der Kurslinie": "Far from the course line", "Runde auffällig kurz": "Lap suspiciously short",
    "Runde auffällig lang": "Lap suspiciously long", "Nicht ins Ziel gekommen": "Did not finish", "Spiel eingefroren": "Game froze", "Dolphin abgestürzt": "Dolphin crashed",
    "Es läuft kein Test-Dolphin von BOOST.": "No test Dolphin started by BOOST is running.", "Test-Dolphin beendet.": "Test Dolphin stopped.",
    "Test-Dolphin reagierte nicht und wurde hart beendet.": "Test Dolphin did not respond and was force-stopped.",
    "Dolphin reagiert nicht und ließ sich nicht beenden. Bitte im Task-Manager „Dolphin.exe“ beenden.": "Dolphin does not respond and could not be stopped. Please end “Dolphin.exe” in the Task Manager.",
    "Für die ▶-Knöpfe auf den Plätzen: welcher Schnellwechsel gestartet wird": "For the ▶ buttons on the slots: which quick swap is started",
    "■ Test-Dolphin beenden": "■ Stop test Dolphin", "Beendet nur das Test-Dolphin, das BOOST selbst gestartet hat – erst sanft, sonst hart": "Only stops the test Dolphin BOOST started itself – gently first, otherwise hard", "Gebaut: Overclocked auf Riders Future": "Built: Overclocked on Riders Future",
    "Overclocked auf Riders Future": "Overclocked on Riders Future", "Sonic Riders Overclocked (US)": "Sonic Riders Overclocked (US)",
    "HD-Texturen für Dolphin": "HD textures for Dolphin", "HD-Texturen": "HD textures", "Beenden": "Quit",
    "Eigene Modelle importieren": "Import own models", "Importieren …": "Import …", "Texturordner öffnen": "Open texture folder",
    "Liste: Externe Texturen": "List: external textures", "Alle Texturen in HD (nach dem Bauen)": "All textures in HD (after building)",
    "Streckenbilder & Strecken-HD": "Course images & track HD", "✓ Prüfung ohne Befund": "✓ check passed",
    "Neue Strecke": "New track", "Name": "Name", "Region (Platz im Kursmenü)": "Region (slot in the course menu)", "Form": "Shape",
    "Rundkurs – Oval": "Circuit – oval", "Rundkurs – Acht (mit Brücke)": "Circuit – figure eight (with bridge)",
    "Abschnittsstrecke (von A nach B)": "Section track (A to B)", "Länge (Riders-Einheiten)": "Length (Riders units)",
    "Fahrbahnbreite": "Road width", "Untergrund": "Ground", "Himmel": "Sky", "Abbrechen": "Cancel", "Anlegen": "Create",
    "Boden (Wiese)": "Ground (meadow)", "Wasser": "Water", "Abgrund (nichts)": "Abyss (nothing)", "Tag": "Day", "Abend": "Evening",
    "Nacht": "Night", "Sturm": "Storm", "Cyberspace": "Cyberspace",
    "Kursmenü": "Course menu", "Originalstrecken": "Original tracks", "Auf Original zurücksetzen": "Reset to original", "bearbeitet": "edited", "Original": "Original",
    "Platz 1 · Original": "Slot 1 · original", "Platz 2 · Original": "Slot 2 · original", "✓ unverändert wie im Spiel": "✓ unchanged, as in the game",
    "✎ bearbeitet – kommt so ins Spiel": "✎ edited – goes into the game like this", "Wird zurückgesetzt …": "Resetting …",
    "Originalstrecke – Klick öffnet sie im Strecken-Editor": "Original track – click opens it in the track editor",
    "Platz freigeben – das Original kommt zurück (die Strecke bleibt in der Sammlung)": "Free the slot – the original comes back (the track stays in the collection)",
    "Änderungen an Originalstrecken (Objekte, Schienen) kommen beim Bauen ins Spiel und ersetzen dort das Original. „Auf Original zurücksetzen“ holt den Stand aus dem Spiel zurück (der bearbeitete Stand bleibt als Sicherung erhalten).":
      "Changes to original tracks (objects, rails) go into the game when building and replace the original there. “Reset to original” brings back the game's state (the edited state is kept as a backup).", "Sammlung": "Collection", "⚡ Schnellwechsel US": "⚡ Quick swap US", "⚡ Schnellwechsel Future": "⚡ Quick swap Future",
    "▶ Dolphin: Schnellwechsel US": "▶ Dolphin: quick swap US", "▶ Dolphin: Schnellwechsel Future": "▶ Dolphin: quick swap Future",
    "Testfahrt aufzeichnen": "Record test drive", "■ Aufzeichnung beenden": "■ Stop recording",
    "Laufende Aufzeichnung speichern und beenden": "Save and stop the running recording",
    "Zeichnet jede Fahrt auf: Linie nach Tempo, Abstürze, Grinds, Sprünge. Start drücken = Markierung für die Fehlerliste. Anzeigen im Strecken-Editor unter „Testfahrten“.": "Records every drive: line by speed, crashes, grinds, jumps. Press Start = marker for the problem list. Shown in the track editor under “Test drives”.",
    "Für den GameCube weiter unter „Patchen & Testen“ die ISO bauen.": "For the GameCube, build the ISO under “Patch & test”.",
    "deine Sammlung · Strecke auf einen Platz im Kursmenü ziehen, dann Schnellwechsel": "your collection · drag a track onto a course menu slot, then quick swap",
    "Suchen …": "Search …", "Alle Regionen": "All regions", "alle Strecken": "all tracks", "ohne Platz": "without slot",
    "auf einem Platz": "on a slot", "Auf Platz legen …": "Put on slot …", "– frei –": "– free –",
    "Platz freigeben (die Strecke bleibt in der Sammlung)": "Free slot (the track stays in the collection)",
    "Bauanleitung laden …": "Load recipe …", "Lizenzen": "Licences", "Lizenz von BOOST (MIT) und Lizenzen der mitgelieferten Bibliotheken": "BOOST's licence (MIT) and the licences of the included libraries", "Schließen (Esc)": "Close (Esc)", "Bauanleitungen laden …": "Load recipes …", "Ordner laden …": "Load folder …",
    "Eine oder mehrere Bauanleitungen (*.boost) laden – oder die Dateien einfach hierher ziehen": "Load one or more recipes (*.boost) – or just drop the files here",
    "Alle Bauanleitungen (*.boost) eines Ordners laden, eine Musikbelegung darin wird mit angeboten": "Load every recipe (*.boost) of a folder; a music assignment in it is offered too", "Bauanleitungen": "Recipes", "Bauanleitung speichern": "Save recipe",
    "Bauanleitung (*.boost) einer anderen Person laden – oder die Datei einfach hierher ziehen": "Load someone's recipe (*.boost) – or just drop the file here",
    "Ordner mit gespeicherten Bauanleitungen öffnen": "Open the folder with saved recipes",
    "Speichert nur deine eigene Arbeit (Kurslinie, Bauplan, eigene Formen) und eine Liste der benötigten Spieldateien – ohne Spieldaten, zum Weitergeben": "Saves only your own work (course line, build plan, own shapes) and a list of the game files it needs – no game data, for sharing",
    "Strecke bauen": "Build track", "Fehlt in deiner Bibliothek/ROM": "Missing in your library/ROM",
    "Andere Version (Ergebnis kann abweichen)": "Other version (result may differ)",
    "⚠ Ohne diese Dateien kann die Strecke nicht gebaut werden – erst das passende Spiel in die Bibliothek übernehmen.": "⚠ The track cannot be built without these files – add the matching game to the library first.",
    // editor
    "┃ Auto-Wände": "┃ Auto walls", "Auto-Wände": "Auto walls",
    "Auto-Wände: unsichtbare Wände an Zäunen ohne Kollision und an Absturzkanten – vorschlagen lassen, einzeln ein- und ausschalten":
      "Auto walls: invisible walls at fences without collision and at drop edges – let them be proposed, switch each one on or off",
    "▦ Weltenteile": "▦ World parts", "Weltenteile": "World parts", "Bereiche": "Areas", "Automatisch": "Automatic", "Aus": "Off",
    "Werkzeug": "Tool", "Grenzen setzen / ziehen": "Set / drag borders", "Pinsel (Zonen)": "Brush (zones)", "Malt": "Paints", "Größe": "Size",
    "Weltenteile: Bereiche, die das Spiel einzeln ein- und ausblendet (Leistung auf dem GameCube)": "World parts: areas the game shows and hides one by one (GameCube performance)",
    "Grenzen gleichmäßig verteilen, Anzahl nach Streckenlänge": "Spread the borders evenly, number from the track length",
    "Wie vor den Weltenteilen: alles wird immer gezeichnet": "As before the world parts: everything is always drawn",
    "Speichern, Strecke neu bauen und die Leistungswerte neu berechnen": "Save, rebuild the track and recalculate the figures",
    "Das Spiel zeichnet nur den Bereich, in dem die Kamera gerade ist, und seine beiden Nachbarn. Die Farben zeigen die Bereiche, weiß = immer sichtbar (z. B. Kreuzungen). Die Zahlen sind die Dreiecke, die der GameCube im ungünstigsten Blick zeichnen muss (vom letzten Bau).":
      "The game only draws the area the camera is in and its two neighbours. The colours show the areas, white = always visible (e.g. crossings). The figures are the triangles the GameCube has to draw in the worst view (from the last build).",
    "Projekt neu laden": "Reload project", "👁 Ansehen": "👁 View", "〰 Route": "〰 Route", "⫶ Abschnitte": "⫶ Sections",
    "◢ Rampen": "◢ Ramps", "↝ Pfadfahrt": "↝ Path ride", "═ Schiene": "═ Rail", "◆ Objekte": "◆ Objects", "▱ Flächen": "▱ Areas", "⛶ Kollision": "⛶ Collision", "Kollision": "Collision",
    "Kollision der Kopie ansehen und ändern: Dreiecke entfernen, Flächen und Wände dazu": "View and change the collision of the copy: remove triangles, add surfaces and walls",
    "⚙ Einstellungen": "⚙ Settings", "Draufsicht": "Top view", "Route zeigen": "Show route", "▶ Fahrersicht": "▶ Driver view",
    "Texturen": "Textures", "Kollision": "Collision", "Spielkollision": "Game collision", "Wasser markieren": "Mark water", "Flugbahnen": "Flight paths", "Testfahrten": "Test drives", "Aufgezeichnete Testfahrten zeigen: Fahrlinien, Absturz- und Fehlermarken (welche Fahrten: Liste unter „Testfahrten“ rechts)": "Show recorded test drives: driving lines, crash and error marks (which drives: list under “Test drives” on the right)",
    "Objektmodelle": "Object models", "Auslöser": "Triggers", "Andere Spielmodi": "Other game modes", "Speichern": "Save", "▶ Testen …": "▶ Test …",
    "Platz freigeben": "Free slot", "Prüfung": "Check", "Jetzt prüfen": "Check now", "automatisch": "automatic", "Bedienung": "Controls",
    "Objekte": "Objects", "Gruppe": "Group", "Neues Objekt": "New object", "Pinsel": "Brush", "Einzeln": "Single", "Reihe": "Row",
    "Bogen": "Arc", "Abstand": "Spacing", "Bogenhöhe": "Arc height", "Bearbeiten": "Edit", "Platzieren": "Place",
    "Flächen": "Areas", "Neue Art": "New type", "Platte": "Plate", "Weg": "Path", "Wand": "Wall", "Art": "Type",
    "Decke": "Ceiling", "Kachel": "Tile", "Farbe": "Colour", "weiß": "white", "Riders-Einheiten je Texturwiederholung, leer = 8": "Riders units per texture repeat, empty = 8",
    "Eckenfarbe im Spiel: leer = weiß, „auto“ = Schattierung der Umgebung (sichtbar nach Neu bauen), sonst r, g, b oder r, g, b, a (0–255)": "Vertex colour in the game: empty = white, “auto” = shading of the surroundings (visible after Rebuild), otherwise r, g, b or r, g, b, a (0–255)",
    "auto: Schattierung der Umgebung, im 3D-Bild nach Neu bauen": "auto: shading of the surroundings, in the 3D view after Rebuild",
    "Schilder setzen": "Set signs", "Setzt vor jeder Abkürzung ein Typ-Schild (blau Speed, rot Power, gelb Fly) – aus den Abkürzungen der Strecke. Speichert vorher, lädt danach neu. Von Hand verschobene Auto-Schilder bleiben stehen.": "Places a type sign before every shortcut (blue Speed, red Power, yellow Fly) – from the track's shortcuts. Saves first, reloads afterwards. Auto signs you moved by hand stay where they are.",
    "Grind-Schienen (Speed) werden nie geschnitten – sie bleiben ganz, im Spiel und hier in der Vorschau.": "Grind rails (Speed) are never cut – they stay whole, in the game and here in the preview.",
    " Mit Kurbeln (füllt Luft auf)": " With cranking (refills air)", "Mit Kurbeln (füllt Luft auf)": "With cranking (refills air)",
    "An: wie die Original-Pfadfahrten – der Fahrer kurbelt am Hebel und füllt dabei seine Luft auf. Aus: die Fahrt läuft ohne Kurbeln und ohne Luft-Auffüllen durch.": "On: like the original path rides – the rider cranks the lever and refills air. Off: the ride runs through without cranking and without refilling air.",
    "Ohne Brücken an Punkten ": "No bridges at points ", "Ohne Brücken an Punkten": "No bridges at points", "z. B. 103-109": "e.g. 103-109",
    "Routenpunkte (Zählung ab 0), z. B. 103-109; mehrere Bereiche mit Komma trennen": "Route points (counted from 0), e.g. 103-109; separate several ranges with commas",
    "Hier überbrückt der Bau keine Senke und setzt keine Rampe – die Linie fährt auf dem Boden. Wirkt erst beim „Neu bauen“. ": "Here the build bridges no dip and places no ramp – the line rides on the ground. Takes effect on “Rebuild”. ",
    "Hier überbrückt der Bau keine Senke und setzt keine Rampe – die Linie fährt auf dem Boden. Wirkt erst beim „Neu bauen“.": "Here the build bridges no dip and places no ramp – the line rides on the ground. Takes effect on “Rebuild”.",
    "Hell": "Bright", "hell": "bright", "Nur bei Farbe „auto“: Faktor auf die Schattierung, z. B. 1.1 = etwas heller (leer = 1). Im Export werden alle Eckfarben noch ×1,9 angehoben, Obergrenze 255 – zu große Werte ergeben Weiß.": "Only with colour “auto”: factor on the shading, e.g. 1.1 = a little brighter (empty = 1). The export raises all vertex colours by ×1.9 on top, capped at 255 – values that are too high turn white.",
    "Breite links": "Width left", "rechts": "right", "auf alle Punkte": "to all points", "Punkt löschen": "Delete point", "Korridor am gewählten Punkt (Riders-Einheiten). Seine Ränder werden zu unsichtbaren Wänden.": "Corridor at the selected point (Riders units). Its edges become invisible walls.", "Breite auf alle Punkte übertragen": "Copy the width to all points",
    "Rand zurücksetzen": "Reset edge", "Frei gesetzte Randpunkte dieses Punkts wieder quer zur Fahrtrichtung stellen": "Put this point's free edge points back across the course direction",
    "Randpunkt mit": "Drag an edge point with",
    "Fahrbahnbegrenzung": "Road boundary", "▭ Begrenzung": "▭ Boundary", "Begrenzung": "Boundary",
    "Die gestrichelten Linien sind die unsichtbaren Wände. Jeder Routenpunkt hat links und rechts einen Randpunkt.": "The dashed lines are the invisible walls. Every route point has an edge point left and right.",
    "Die Linien zeigen die Wand genau so, wie sie im Spiel landet (geglättet). Kreuzt sich eine Wand in einer engen Kurve, endet sie am Schnittpunkt": "The lines show the wall exactly as it ends up in the game (smoothed). Where a wall crosses itself in a tight bend, it ends at the crossing point",
    "und läuft dort weiter, die Schleife dahinter fällt weg.": "and carries on from there; the loop behind it is dropped.",
    "Ungespeicherte Rampen und Ausschnitte verändern die Wand erst nach dem Speichern.": "Unsaved ramps and cut-outs change the wall only after saving.",
    "Randpunkt anklicken und ziehen: frei verschieben (türkis).": "Click and drag an edge point: move it freely (cyan).",
    ": Randpunkt löschen (rot), die Wand läuft dann gerade vom vorherigen zum nächsten Randpunkt. Wirkt nach": ": delete the edge point (red), the wall then runs straight from the previous to the next edge point. Takes effect after",
    "Neu bauen": "Rebuild", "Kein Randpunkt gewählt.": "No edge point chosen.", "Randpunkt zurücksetzen": "Reset edge point", "Randpunkt löschen": "Delete edge point",
    "Neue Rampe": "New ramp", "Art": "Kind", "Art, die ein Klick auf die Strecke setzt": "Kind that a click on the track places",
    "Rampenart: sichtbares Modell und Sprungfläche als ein Objekt": "Ramp kind: visible model and jump surface as one object",
    "Breite (Riders-Einheiten)": "Width (Riders units)", "Länge (Riders-Einheiten)": "Length (Riders units)", "Höhe (Riders-Einheiten)": "Height (Riders units)",
    "Neigung": "Slope", "quer": "across", "Boden folgen": "Follow the ground",
    "Runde": "Lap", "Haupt": "Main",
    "Strecke mit Rundenwechsel: zeigt das Aussehen der gewählten Runde. Kollision, Treffer und Platzieren bleiben bei der Hauptstrecke – im Spiel gilt deren Kollision in allen Runden.": "Track that changes each lap: shows the look of the chosen lap. Collision, hits and placing stay with the main track – in the game its collision applies in every lap.",
    "Neigung in Fahrtrichtung: positiv = das hintere Ende liegt höher (Rampe auf einem Hang). Die Flugbahn ändert sich dadurch nicht, nur der Absprungpunkt.":
      "Slope in driving direction: positive = the back end is higher (ramp on a hillside). The flight path does not change, only the take-off point.",
    "Neigung quer zur Fahrtrichtung: positiv = die rechte Seite liegt höher (Hang seitlich)": "Slope across the driving direction: positive = the right side is higher (sideways hillside)",
    "Misst den Boden unter der Rampe und legt sie darauf: Höhe vorn, Neigung längs und quer. Boden weit unter einer Klippe zählt nicht.":
      "Measures the ground under the ramp and lays it on it: height at the front, slope along and across. Ground far below a cliff does not count.",
    "Alle Randpunkte zurücksetzen": "Reset all edge points", "ziehen: frei verschieben statt quer zur Fahrtrichtung (türkis). Eine getippte Breite oder „Rand zurücksetzen“ stellt ihn wieder normal.": "to move it freely instead of across the course direction (cyan). A typed width or “Reset edge” puts it back to normal.",
    "Dicke": "Thickness", "Breite": "Width", "Textur": "Texture", "Fertig": "Done", "Fläche löschen": "Delete area",
    "Ende offen": "End open",
    "Öffnet im Spiel die unsichtbare Seitenwand dort, wo die Schiene endet – für Schienen, die über den Streckenrand hinaus enden. Wirkt beim nächsten Schnellwechsel bzw. ISO-Bau.": "Opens the invisible side wall in the game where the rail ends – for rails that end beyond the track edge. Takes effect with the next quick swap or ISO build.",
    "Zaun am Streckenrand": "Fence along the track edge", "Zaun an beiden Rändern": "Fence on both edges",
    "Stellt im Spiel einen Zaun an beide Ränder der Fahrbahn (nur Optik). Wo kein Boden liegt oder die Strecke springt, bleibt er weg.": "Puts a fence on both edges of the road in the game (look only). It is left out where there is no floor or the track jumps.",
    "Himmel & Nebel": "Sky & fog", "Stimmung": "Mood", "Nebel und Licht passend zum Himmel": "Fog and light to match the sky", "Nebel": "Fog", "Licht": "Light",
    "Welcher Himmel im Spiel hinter der Strecke steht. Er gehört zur Strecke, nicht zum Platz im Kursmenü.": "Which sky stands behind the track in the game. It belongs to the track, not to the slot in the course menu.",
    "Färbt den gewählten Himmel ein": "Tints the chosen sky",
    "Wirkt nach dem Speichern beim nächsten Schnellwechsel bzw. ISO-Bau, Neu bauen ist nicht nötig.": "Takes effect after saving with the next quick swap or ISO build, no rebuild needed.",
    "Strecken-Einstellungen": "Track settings", "Fahrbahn": "Road", "Leitplanke": "Guard rail", "Boden": "Ground",
    "Einfärbung": "Tint", "Stärke": "Strength", "Leitplanken-Höhe": "Guard rail height", "Dichte": "Density",
    "Ringe & Items automatisch verteilen": "Place rings & items automatically", "Speichern & neu bauen": "Save & rebuild",
    "Strecke testen": "Test track", "Bauen": "Build", "Schließen": "Close", "Dolphin starten": "Start Dolphin",
    "Schließen (Esc)": "Close (Esc)", "Strecken-Editor – Hilfe": "Track editor – help", "Duplizieren": "Duplicate",
    "Kamera hierher": "Camera here", "Löschen": "Delete", "Boden / befahrbar": "Ground / drivable", "Wand / Hindernis": "Wall / obstacle",
    "Wasser (befahrbar)": "Water (drivable)", "Tödlich": "Deadly", "Keine (nur Deko)": "None (decoration)", "Keine": "None",
    "Ring": "Ring", "Item-Box": "Item box", "Dash-Panel": "Dash panel", "Strecke": "Track", "Maßstab 1 :": "Scale 1 :",
    // Paket 5 (moving / turning)
    "🧲 Einrasten": "🧲 Snap", "⤓ Fallen lassen": "⤓ Drop", "Raster": "Grid", "aus": "off", "📏 Lineal": "📏 Ruler", "◧ Ebenen": "◧ Layers",
    "Einrasten an/aus (N): an = beim Ziehen auf der Fläche unter der Maus, aus = auf der eigenen Höhe gleiten": "Snap on/off (N): on = dragging puts it on the surface under the mouse, off = glides at its own height",
    "Auswahl auf den Boden fallen lassen (Ende)": "Drop the selection onto the ground (End)", "Schritte beim Ziehen an den Achsenpfeilen (Riders-Einheiten)": "Steps when dragging the axis arrows (Riders units)",
    "Lineal: zwei Punkte anklicken (M), Esc beendet": "Ruler: click two points (M), Esc ends", "Ebenen ein-/ausblenden und sperren": "Show / hide and lock layers",
    "Liste der letzten Schritte – Klick springt dorthin zurück": "List of the last steps – a click goes back there",
    "Verschieben und Drehen: Pfeile X/Y/Z und Ringe an der Auswahl": "Move and turn: arrows X/Y/Z and rings on the selection",
    "Position & Drehung": "Position & rotation", "Nichts gewählt. Punkt oder Objekt anklicken – dann erscheinen die Pfeile X/Y/Z und die Drehringe.": "Nothing selected. Click a point or object – the arrows X/Y/Z and the rotation rings appear.",
    "Koordinaten": "Coordinates", "Welt": "World", "Entlang": "Along", "Seite (links +)": "Side (left +)", "Höhe zur Linie": "Height to the line",
    "Entlang der Strecke schieben – die Richtung dreht mit": "Slide along the track – the direction turns with it", "Höhe über Boden": "Height above ground",
    "Richtung °": "Direction °", "Neigung °": "Pitch °", "Rollen °": "Roll °", "In Fahrtrichtung ausrichten": "Align to driving direction",
    "Richtung = Fahrtrichtung der Strecke an dieser Stelle": "Direction = driving direction of the track here", "Auf Boden fallen lassen": "Drop to ground",
    "Auf den Boden darunter setzen (Ende)": "Put it onto the ground below (End)", "Hinsehen": "Look at it", "Kamera zur Auswahl (Leertaste oder Doppelklick)": "Camera to the selection (Space or double click)",
    "Entlang der Strecke duplizieren": "Duplicate along the track", "Anzahl": "Count", "Seitenversatz": "Side offset", "mit der Strecke drehen": "turn with the track",
    "Spiegelkopie": "Mirror copy", "Kopie auf der anderen Seite der Kurslinie, gespiegelt": "Copy on the other side of the course line, mirrored",
    "Mehrfachauswahl": "Multiple selection", "Höhe angleichen": "Match height", "Richtung angleichen": "Match direction", "Abstände angleichen": "Even spacing",
    "Alle auf die Höhe über Boden des ersten": "All to the height above ground of the first", "Alle in die Richtung des ersten": "All in the direction of the first",
    "Gleiche Abstände entlang der Strecke zwischen dem ersten und letzten": "Equal spacing along the track between the first and the last",
    "Punkt einfügen": "Insert point", "Glätten": "Smooth", "Gleichmäßig verteilen": "Spread evenly", "Bogen erzeugen": "Create arc", "▶ Mitfahren": "▶ Ride along",
    "Neuer Punkt in der Mitte zwischen dem gewählten und dem nächsten": "New point halfway between the selected and the next one",
    "Knicke ausgleichen (Start und Ende bleiben)": "Even out kinks (start and end stay)", "Punkte in gleichen Abständen auf dem Pfad verteilen": "Spread the points evenly along the path",
    "Bogen vom gewählten Punkt (sonst vom letzten) zum Punkt davor, Höhe über deren Verbindungslinie; frühere Bögen bleiben. Umschalt + Klick: ein Bogen über die ganze Fahrt": "Arc from the selected point (else the last one) to the point before it, height above their connecting line; earlier arcs stay. Shift + click: one arc over the whole ride",
    "Kamera fährt die Pfadfahrt ab (Esc beendet)": "The camera rides the path (Esc ends)", "Dem Boden folgen": "Follow the ground", "Höhe": "Height",
    "Verteilt die Punkte alle 12 Einheiten neu und legt jeden in dieser Höhe über den Boden": "Places points every 12 units, each at this height above the ground",
    "Mit der Maus über ein Modell fahren: es erscheint hier. Ziehen dreht, Mausrad zoomt, Doppelklick stellt zurück.": "Move the mouse over a model: it appears here. Drag turns it, the wheel zooms, a double click resets.",
    "nur Favoriten": "favourites only", "★ Favoriten": "★ Favourites", "🕘 Zuletzt benutzt": "🕘 Recently used",
    "Findet Originalnamen und Spitznamen": "Finds original names and nicknames",
    "Nur Modelle zeigen, die im Bibliothek-Viewer oder hier mit Stern markiert sind": "Only show models marked with a star in the library viewer or here",
    "Mit Stern markierte Modelle aus allen Spielen": "Starred models from all games",
    "Keine Favoriten in diesem Spiel. In der Vorschau unten oder im Bibliothek-Viewer den Stern ☆ anklicken.": "No favourites in this game. Click the star ☆ in the preview below or in the library viewer.",
    "Noch keine Favoriten. Ein Modell wählen und in der Vorschau rechts den Stern ☆ anklicken.": "No favourites yet. Choose a model and click the star ☆ in the preview on the right.",
    // music editor: song library
    "Ausgewählte löschen": "Delete selected",
    "Auswahl aufheben": "Clear selection",
    "Alle Lieder mit Häkchen aus der Bibliothek löschen": "Delete every ticked song from the library",
    "Liederbibliothek": "Song library",
    "Jedes umgewandelte Lied liegt hier einmal und lässt sich auf beliebig viele Plätze legen („Lied wählen …“ → „Aus der Bibliothek“). Ein geleerter Platz löscht das Lied nicht aus der Bibliothek.": "Every converted song is stored here once and can go on any number of slots (“Choose song …” → “From the library”). Clearing a slot does not delete the song from the library.",
    "Ordner importieren …": "Import folder …",
    "Spiel importieren …": "Import game …",
    "Alle Audiodateien eines Ordners auf einmal umwandeln (MP3, WAV, FLAC, OGG, M4A), jedes Lied mit automatischer Schleife": "Convert every audio file of a folder at once (MP3, WAV, FLAC, OGG, M4A), each song with an automatic loop",
    "Den Soundtrack eines Spiels von deiner eigenen Disc in die Bibliothek holen (GameCube, Wii, 3DS, Wii U). Umgewandelt wird ein Lied erst, wenn du es auf einen Platz legst. Die Lieder bleiben nur auf deinem PC.": "Bring the soundtrack of a game from your own disc into the library (GameCube, Wii, 3DS, Wii U). A song is converted when you put it on a slot. The songs stay on your PC only.",
    "Alle Gruppen": "All groups",
    "Nur Lieder mit Stern zeigen": "Only show starred songs",
    "Aus der Bibliothek": "From the library",
    "– ein Klick legt das Lied auf den Platz": "– one click puts the song on the slot",
    "Lied suchen …": "Search song …",
    "Spiel importieren": "Import game",
    "Spiele mit Musik aus deinen Spiele-Ordnern (GameCube, Wii, 3DS, Wii U). Spiele, die du in BOOST einliest, kommen automatisch in die Bibliothek. Die Lieder bleiben nur auf deinem PC – sie kommen nie in Bauanleitungen oder Veröffentlichungen.": "Games with music from your game folders (GameCube, Wii, 3DS, Wii U). Games you read in with BOOST go into the library automatically. The songs stay on your PC only – they never go into recipes or releases.",
    "Importieren": "Import",
    // music editor: 5 slots per region
    "Jede Region hat fünf Strecken-Plätze (1-1 bis 8-5), jeder mit eigenen Liedern. Auch für einen Platz ohne Strecke kannst du schon Musik vorbereiten.": "Every region has five track slots (1-1 to 8-5), each with its own songs. You can prepare music even for a slot without a track.",
    "Stadt": "City", "Fabrik": "Factory", "Höhle": "Cave", "Wüste": "Desert", "Battle-Stages": "Battle stages",
    // library viewer (Bibliothek-Viewer.html)
    "Asset-Bibliothek": "Asset library",
    "Nur Spiele dieser Konsole zeigen": "Only show games of this console",
    "Alle Konsolen": "All consoles",
    "Levels": "Levels",
    "Modelle": "Models",
    "Nur Modelle zeigen, die mit Stern markiert sind": "Only show models marked with a star",
    "Als Favorit markieren": "Mark as favourite",
    "Spitzname …": "Nickname …",
    "Eigener Name für dieses Modell. Die Datei behält ihren Namen, Bauanleitungen bleiben gültig.": "Your own name for this model. The file keeps its name, recipes stay valid.",
    "Nichts geladen": "Nothing loaded",
    "Links ein Level oder Modell wählen.": "Choose a level or model on the left.",
    "Vertexfarben": "Vertex colours",
    "Schattierung": "Shading",
    "Alpha-Ausschnitt": "Alpha cut-out",
    "Boden-Raster": "Floor grid",
    "Fahrlinie aus den Kursdaten des Spiels (rot), falls vorhanden": "Driving line from the game's course data (red), if there is one",
    "Fahrlinie": "Driving line",
    "Rückseiten ausblenden": "Hide back faces",
    "Ziehen: drehen · Rechts/Shift-Ziehen: verschieben · Rad: zoomen · WASD/QE: fliegen · F: einpassen": "Drag: turn · right/shift drag: pan · wheel: zoom · WASD/QE: fly · F: fit",
    "Lädt …": "Loading …",
    "Rückgängig": "Undo", "Wiederholen": "Redo", "Weiter": "Next", "Zurück": "Back", "Los geht's": "Let's go", "Einführung": "Introduction",
  };
  // alive reports for the automatic end of the BOOST server (boost.py auto_end_watch): every page
  // reports every 15 s and says goodbye when it closes
  // The main window (boost/ui/index.html) reports with haupt=1: closing it ends BOOST (user 2026-12-09).
  // Editors report unsaved changes (window.BoostUngespeichert) so the main window asks before closing,
  // and show a notice when BOOST is gone.
  if (location.protocol.startsWith("http")) {
    const pid = Math.random().toString(36).slice(2, 12), haupt = /\/boost\/ui\/(index\.html)?$/.test(location.pathname);
    const dirty = () => { try { return !!(window.BoostUngespeichert && window.BoostUngespeichert()); } catch (e) { return false; } };
    let fehl = 0, letzt = false;
    const ping = () => {
      letzt = dirty();
      fetch("/api/lebenszeichen?id=" + pid + (haupt ? "&haupt=1" : "") + (letzt ? "&ungespeichert=1" : ""), { method: "POST", body: "{}" })
        .then(r => { if (r.ok) { fehl = 0; weg(false); } }).catch(() => { if (++fehl >= 2 && !haupt) weg(true); });
    };
    let note = null;
    const weg = an => {                                    // BOOST was closed: this editor can no longer load or save
      if (!an) { if (note) { note.remove(); note = null; } return; }
      if (note || !document.body) return;
      note = document.createElement("div");
      note.style.cssText = "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:99999;background:#b3261e;color:#fff;padding:10px 16px;border-radius:8px;font:14px system-ui;box-shadow:0 4px 16px #0006";
      note.textContent = (localStorage.getItem("boost-lang") === "en")
        ? "BOOST has been closed – this window can no longer load or save. Start BOOST again or close this window."
        : "BOOST wurde beendet – dieses Fenster kann nichts mehr laden oder speichern. BOOST neu starten oder Fenster schließen.";
      document.body.appendChild(note);
    };
    // „Beenden“ (main window or small window, user 24.12.): BOOST tells every page to close itself; after that no
    // "leave page?" question any more (capture listener runs before the editors' own beforeunload handlers)
    let beendet = false;
    addEventListener("beforeunload", e => { if (beendet) e.stopImmediatePropagation(); }, true);
    window.BoostSchliessen = () => {
      if (beendet) return;
      beendet = true;
      try { window.close(); } catch (e) {}
      setTimeout(() => { if (!haupt) weg(true); }, 300);   // the browser refused to close: at least say so
    };
    setInterval(() => { if (!beendet) fetch("/api/beendet").then(r => r.json()).then(d => { if (d.beendet) window.BoostSchliessen(); }).catch(() => {}); }, 1000);
    ping(); setInterval(ping, 15000);
    setInterval(() => { if (dirty() !== letzt) ping(); }, 2000);           // unsaved state changed: report at once
    document.addEventListener("visibilitychange", () => { if (!document.hidden) ping(); });
    addEventListener("pagehide", () => navigator.sendBeacon("/api/lebenszeichen?weg=1&id=" + pid + (haupt ? "&haupt=1" : ""), "{}"));
    if (haupt) {                                           // ask before closing while a job runs / an editor is open (it would lose BOOST)
      let offen = { auftraege: [], ungespeichert: 0 };
      const hole = () => fetch("/api/offen").then(r => r.json()).then(d => { offen = d; })
        .catch(() => { offen = { auftraege: [], ungespeichert: 0 }; });   // BOOST gone: nothing left to protect (24.12.)
      hole(); setInterval(hole, 3000);
      addEventListener("beforeunload", e => { if ((offen.auftraege || []).length || offen.ungespeichert || offen.editoren) { e.preventDefault(); e.returnValue = ""; } });
      window.BoostOffen = () => offen;
    }
  }
  const lang = () => localStorage.getItem("boost-lang") || "de";
  window.BoostLang = { get: lang, set: l => { localStorage.setItem("boost-lang", l); location.reload(); }, t: s => (lang() === "en" && EN[s]) || s };
  if (lang() !== "en") return;
  document.documentElement.lang = "en";
  function tr(root) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      const s = n.nodeValue.trim();
      if (s && EN[s]) n.nodeValue = n.nodeValue.replace(s, EN[s]);
    }
    (root.querySelectorAll ? root.querySelectorAll("[title],[placeholder]") : []).forEach(el => {
      for (const a of ["title", "placeholder"]) { const v = el.getAttribute(a); if (v && EN[v]) el.setAttribute(a, EN[v]); }
    });
  }
  const run = () => {
    tr(document.body);
    new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => { if (n.nodeType === 1) tr(n); else if (n.nodeType === 3 && EN[n.nodeValue.trim()]) n.nodeValue = EN[n.nodeValue.trim()]; })))
      .observe(document.body, { childList: true, subtree: true });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run); else run();
})();
