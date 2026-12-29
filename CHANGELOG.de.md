# Änderungen

## v1.0.1 – Fehlerbehebungen

Behebt alles aus *Bekannte Fehler* von v1.0.0 und verbessert BOOST und den Strecken-Editor.
Für die reparierten Strecken die neuen Bauanleitungen laden (`BOOST-recipes-v1.0.1.zip`); eigene Strecken bleiben unverändert.

### Strecken
- **Sunset Heights:** Die Power-Abkürzung ist ohne Sprung erreichbar, man fällt nicht mehr durch den Boden.
- **Moonlit Canyon:** Der lange Power-Steg ist offen; die Fly-Kette liegt so, dass die Runde immer zählt.
- **Toxic Factory:** Der letzte Dash-Ring der ersten Fly-Kette schickt einen nicht mehr in die Wand.
- **Mystic Jungle:** Der Kanalboden ist glatt – kein Einsinken, keine zackigen Kanten mehr.
- **Oasis Ruins:** Fehlende Wand- und Deckenteile sind wieder da, kein Aufploppen mehr im Tunnel.
- **Hyrule Field:** Der Bodenrest an der Klippenkante ist weg; Brücken korrigiert.
- **Data Highway:** Fahrer bleiben nicht mehr an den Boxenstopps hängen; Fly-Rampe hinter der Pfadfahrt korrigiert.
- **SEGA Legends:** Rundenzeiten werden angezeigt und gespeichert.
- Glattere Dash-Ring-Ketten (Moonlit Canyon, Mystic Jungle, Toxic Factory), Flugkorridore auf 9 Strecken angepasst.
- Speed-/Power-/Fly-Schilder auf allen neuen Strecken.

### Spiel
- Rundenzeiten funktionieren jetzt auch auf Strecken von A nach B (Abschnittsstrecken).
- Hauptmenü: Original-Tippfehler „S-R Exterme Gear“ zu „Extreme Gear“ korrigiert.
- Deutsche Menütexte korrigiert (z. B. „AUSGESCHIEDEN!“ statt „ZURÜCKTRETEN!“, „Ausverkauft“ statt „SOLD OUT“).
- Super Sonic auf einem zusätzlichen Figurenplatz rammt Gegner wie im Original (Angriffsart 11 = Rammen, im Spiel gemessen).
- Die zusätzlichen Figurenplätze 17–31 starten leer; du belegst sie selbst.

### BOOST und Strecken-Editor
- „Disc-Abbild / ROM einlesen …“ nimmt mehrere Dateien auf einmal.
- Braucht eine Bauanleitung eine Spieldatei in anderer Version, sagt BOOST, welches Spiel neu einzulesen ist.
- Warnung, wenn ein Auftrag älteren entpackten Code ausführt als deine BOOST.exe.
- Dash-Ringe bleiben genau dort, wo du sie setzt (keine automatische Korrektur mehr); der Editor zeigt die gespeicherten Flugwege.
- Streckenbegrenzung: Der Editor zeigt sie genau so, wie sie im Spiel landet.
- Neuer Knopf „Schilder setzen“: setzt Speed-/Power-/Fly-Schilder automatisch.
- Dreieckswarnung je Weltenteil, gemessen an den Originalstrecken – Kopien der Originale warnen nicht mehr.
- Streckenprüfung: warnt bei zu dicht stehenden Itemboxen und fehlendem Landeplatz hinter Rampen.
- Ausschnitte: schneiden die ganze Fläche zuverlässig, auch über benachbarte Ausschnitte hinweg; Grind-Schienen werden nie geschnitten.

### Export
- Böden aus Flächen behalten ihre genaue Höhe.
- Niedrigere Sparstufen vereinfachen befahrbare Wege nicht mehr – keine zackigen Wände oder Lücken.
