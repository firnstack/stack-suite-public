# Stufe 1 · D4 · Kontraste gemessen und Screenshots · 08.11.2026

Gemessen im Browser (Claude Browser, Chromium) am lokalen Dienst, Vorführlauf Musterweg (erfunden), auf der 3D-Seite.
Sie führt alle Tokens und die gemischten Ampelflächen. **Verfahren:** Jede Farbe wurde aus dem berechneten Stil
gelesen, über eine Leinwand in sRGB umgerechnet und als relative Leuchtdichte nach WCAG 2.x gegeneinander gestellt.
Schwelle für kleinen Text: 4,5 : 1.

| Paar | hell | dunkel |
|---|---:|---:|
| Text auf Grund | 19,68 | 16,52 |
| Text auf Karte (`--bg-alt`) | 18,05 | 15,30 |
| leise auf Grund | 7,46 | 7,69 |
| leise auf Karte | 6,84 | 7,12 |
| Akzent (Link) auf Grund | 4,93 | 7,72 |
| Knopftext auf Akzent | 4,93 | 7,72 |
| Hinweis (`--accent-hover`) auf Akzent-Tönung | 6,07 | 7,64 |
| gut auf Grund / auf Karte | 5,99 / 5,50 | 8,73 / 8,08 |
| offen auf Grund / auf Karte | 5,03 / 4,61 | 8,82 / 8,17 |
| fehlt auf Grund / auf Karte | 6,91 / 6,33 | 7,39 / 6,85 |
| Ampel grün (Tönung 15 %) | 4,77 | 7,17 |
| **Ampel gelb (Tönung 6 %)** | **4,63** | 8,25 |
| Ampel rot (Tönung 12 %) | 5,70 | 6,43 |
| Vermerk: Schrift auf Vermerkfläche | 6,54 | 6,54 |
| Vermerkschrift an Zahlen auf Grund | 6,54 | 8,40 |
| Vermerkschrift an Zahlen auf Karte | 6,00 | 7,78 |

**Einziger Fehlschlag, behoben:** Die gelbe Ampel lag mit einer Tönung von 15 % hell bei **4,08**. Die gelbe Tönung
(Ampel, Hinweiskästen, Kennzeichen „Vorschau“) ist jetzt 6 % und liegt bei **4,63**, am Element nachgemessen. Alle
übrigen Paare liegen über 4,5, dunkel mindestens bei 6,43.

**Nachtrag 14.11.2026 (#179, Block 107):** Die dunkle Zelle der gelben Ampel stand hier mit 7,26. Das war der Wert bei
15 % Tönung, vor der Korrektur; nachgemessen wurde damals nur hell. Am 14.11.2026 im Browser neu gemessen, dunkel,
am laufenden Dienst (3D-Seite der Vorführung): **8,25**. Block 107 rechnet seitdem alle Paare in Python nach und hält
sie gegen diese Tabelle (±0,02); dabei fiel die alte Zelle auf. Gemessen wurde auch, dass Chrome den ausdrücklich
geschriebenen Farbton eines grauen Grunds (`oklch(17% 0 0)`) beim Mischen mitnimmt.

**Vermerk dunkel:** Die Vermerkschrift `#b3261e` stünde auf fast schwarzem Grund bei rund 2,9 : 1 (gerechnet, nicht
gemessen). Deshalb ist `--vermerk-schrift` dunkel `#ff8a80`, gemessen 8,40.

**Nicht gemessen:**
- die Farben der Kartenebenen in der 3D-Ansicht (deck.gl). Sie sind eine eigene Palette, kommen mit Baustein A und sind
  in D5 als Ausnahme benannt;
- Fokusrahmen und Hover-Zustände;
- Schrift unter 12 px.

## Screenshots

Alle Seiten aus dem Vorführlauf Musterweg (erfunden), am Rechner etwa 800 Pixel breit, am Telefon 375 Pixel.

| Datei | Seite | Modus |
|---|---|---|
| `hell-start.jpg` | Startbildschirm | hell |
| `hell-lauf-neubau.jpg` | Laufseite, Neubau/Anbau | hell |
| `hell-lauf-bestand.jpg` | Laufseite, Bestand | hell |
| `hell-bestandseite.jpg` | Bestand-Seite | hell |
| `hell-auskunft.jpg` | Auskunft (Bericht) | hell |
| `hell-3d.jpg` | 3D-Seite | hell |
| `dunkel-start.jpg`, `dunkel-lauf-neubau.jpg`, `dunkel-bestandseite.jpg`, `dunkel-auskunft.jpg`, `dunkel-3d.jpg` | dieselben | dunkel |
| `mobil-start.jpg`, `mobil-lauf.jpg`, `mobil-bestandseite.jpg` | Startbildschirm, Laufseite, Bestand-Seite | hell, 375 px; kein seitlicher Überlauf (gemessen) |
| `vorher-start-oeffentlich.jpg` | Startbildschirm des öffentlichen Dienstes vor Stufe 1 (`523cdb0`) | hell |
