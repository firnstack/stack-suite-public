# Importtest C (#199) — zwei Testdateien, Fragen je Datei

**Erfundene Testobjekte**, keine echten Gebäude. Nur die PLZ 50667 (öffentliches Beispiel Domkloster 4) steht darin,
weil das Schema sie verlangt; keine Koordinaten.

**C1** `erfundenes-testobjekt-C1.xml`: Haus 10 × 8 m mit EG und OG (je 3 m), Anbau 4 × 8 m (EG) an der Ostseite.
Gedreht: die Fassaden zeigen nach **64° · 154° · 244° · 334°**, `CADModelAzimuth` 358,26 (−1,74°).
Die Wand zwischen Haus-EG und Anbau ist als **Innenwand** geschrieben, die Decke EG/OG als Innendecke.

**C2** `erfundenes-testobjekt-C2.xml`: Haus 10 × 8 m (beheizt), Garage 3 × 6 m mit 2,8 m Abstand (**unbeheizt**
gekennzeichnet), dazwischen eine **Überdachung** (als Schatten, 2,8 × 6 m in 2,5 m Höhe).

Bitte je Frage die Antwort, die EVEBI zeigt:

| Datei | Frage | Antwort |
|---|---|---|
| C1 | Ausrichtung der Ostfassade des Hauses: 64°, 62,26° oder 65,74° (oder etwas anderes)? | |
| C1 | Kommt die Wand Haus/Anbau als Innenwand an (nicht als Außenwand)? | |
| C1 | Kommt die Decke EG/OG als Innendecke an? | |
| C1 | Werden zwei Geschosse erkannt, mit Geschosshöhe 3 m? | |
| C2 | Wird die Garage als unbeheizt gelesen? | |
| C2 | Kommt die Überdachung an (als Verschattung) — oder bricht der Import ab? | |
| C1 | Was zeigt EVEBI bei den Bauteilen: leer, „nicht angegeben“ oder einen Standardaufbau mit Werten? | |
