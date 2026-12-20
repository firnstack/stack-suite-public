# Testprotokoll v0.2 — bitte durchgehen und danebenschreiben

**Zweck:** Damit aus „irgendwas war komisch" ein reproduzierbarer Befund wird.
Erwartete Werte stammen aus dem Beispielkontext (synthetisch, 4.076 m²,
sieben Nachbargebäude) mit `planungsrecht.yaml` (GRZ 0,35 · GFZ 0,9 ·
GH 11,5 m · 3 Vollgeschosse · Bezugspunkt 38,40 m NHN · Baufenster 2.741 m²).

## Vorbereitung (einmalig, im eigenen Terminal)

```bash
cd ~/Documents/firnstack/stack-suite
rm -f .git/HEAD.lock .git/index.lock
find .git/objects -name 'tmp_obj_*' -delete          # Reste aus der Sandbox

cd kubatur
curl -L -o vendor/deck.gl.min.js \
  https://cdn.jsdelivr.net/npm/deck.gl@9.3.11/dist.min.js   # optional, macht es offlinefähig
python3 oberflaeche.py --kontext beispiel/kontext.json \
  --recht beispiel/planungsrecht.yaml --studie beispiel/kubatur.json \
  --output beispiel/kubatur.html                             # nur nötig, wenn du gerade gecurlt hast
open beispiel/kubatur.html
```

## 1 · Erster Eindruck (30 Sekunden)

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| 3D-Ansicht da? | Nachbargebäude grau mit Höhenlabels, Grundstück grün, Baufenster violett, Kubatur blau | |
| Gelber Warnbalken oben | „Synthetischer Kontext … kein Nachweiswert" | |
| Rechtsrahmen unten | Tabelle mit acht Zeilen, Spalte „Herkunft" durchgehend „festgesetzt" | |

## 2 · Variante A — der grüne Fall

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| Ampel | grün, „keine Befunde" | |
| GRZ / GRZ II | 0,236 / 0,325 | |
| GFZ · BGF | 0,706 · 2.880 m² | |
| Gebäudehöhe über Bezugspunkt | 8,60 m (Höhe über Gelände 9,00 m — der Unterschied ist der Bezugspunkt) | |
| Regler „Geschosse" auf 4 | wird rot: Vollgeschosse **und** Gebäudehöhe überschritten | |
| wieder auf 3 | wieder grün | |

## 3 · Variante C — der Fall, der alles reißt

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| Ampel | rot, sechs rote Befunde plus ein gelber | |
| Welche | Baugrenze · Abstandsfläche · Vollgeschosse · Gebäudehöhe · GRZ · GFZ · (gelb) Kontexthöhe | |
| Abstandsflächen im 3D | eine Fläche ragt über die Grundstücksgrenze und ist rot eingefärbt | |

## 4 · Variante D — L-Form aus zwei Rechtecken

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| Grundfläche | **497 m²**, nicht 560 — die Überschneidung wird nicht doppelt gezählt | |
| Zeile unter den Befunden | „Fläche: vereinigt (Streifenintegration, 5 cm)" | |
| Befunde | zwei gelbe: Überlappung vereinigt · Abstandsflächen an einspringender Ecke | |

## 5 · Systemraster

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| Variante A, Breite auf 24,06 | Zeile unter den Reglern wird ockerfarben: Rest 60 mm | |
| Knopf „einrasten" | Breite springt auf ein glattes Vielfaches von 125 mm, Zeile wird wieder neutral | |

## 6 · Der ganze Kreis (das ist der eigentliche Test)

```bash
# in der Oberfläche: „kubatur.json exportieren" → landet in ~/Downloads
mv ~/Downloads/kubatur.json beispiel/kubatur.json
python3 kennzahlen.py beispiel/kubatur.json --kontext beispiel/kontext.json \
    --recht beispiel/planungsrecht.yaml --pruefe
```

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| letzte Zeile | „Pruefung ok: Vorschau des Browsers deckt sich mit der Rechnung." | |
| Voranfrage erzeugen | `python3 voranfrage.py beispiel/kennzahlen.json --variante C --output beispiel/voranfrage.html` → zwölf Fragen, davon fünf Befreiungen | |
| Lageplan darin | Norden oben, Maßstabsbalken, rote Abstandsfläche sichtbar | |

## 7 · Neu seit v0.3 — Erklärungen, Gebäudeklasse, Übergabe

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| Knopf „Erklärungen einblenden" | öffnet alle Erklärungen; je Kennzahl Bedeutung, Rechenweg, Grundlage | |
| Kennzahl Gebäudeklasse | Variante A **GK3** (OKFF 6,00 m), Variante C **GK5** (OKFF 16,00 m) | |
| Zeile „erreichbar" unter GK5 | nennt GK4 samt Bedingung (Nutzungseinheiten je ≤ 400 m²) | |
| Erschließungsanteil | mit `--erschliessung beispiel/erschliessung.json`: **3,0 %** bei Variante A, 87 m² | |
| ohne `--erschliessung` | gelber Befund „keine Erschließung hinterlegt" | |
| Erschließung im 3D | orange Fläche auf dem Dach, Beschriftung `kern-01` | |
| Variante D | gelber Befund: `schacht-01` liegt **nicht** in einem Baukörper (stimmt — D ist kleiner) | |
| Vergleichstabelle | neue Spalte **GK** | |
| `config.py --variante A` | „Schema ok", Hinweis auf fehlende `modell_referenz`/`zuordnung` | |
| `kennzahlen.py --pruefe` | „Pruefung ok" — auch für Gebäudeklasse und Erschließungsfläche | |

## 8 · Gewerke-Schichtung (neu)

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| `gewerke.py --gewerke beispiel/gewerke.yaml` | Tabelle mit sieben Gewerken, **14,3 %** Systemabdeckung (Gewerke) | |
| dazu `--massenanteile beispiel/gewerke-massenanteile.yaml` | zusätzlich **55,0 %** (Masse), Herkunft `platzhalter`, mit Vorbehalt | |
| ein Gewerk doppelt geführt | Abbruch mit Namen des Gewerks | |
| `zustand: systemisch_belegt` ohne `bausystem_ref` | Abbruch: „wer belegt, benennt das System" | |
| ein Gewerk weggelassen | erscheint als `offen` mit dem Vermerk „nicht in der Schichtung genannt" | |
| `config.py --gewerke …` | Block `gewerke` im Fragment, „Schema ok", `uebergabe/systemabdeckung.json` | |

## 9 · Mengengerüst (neu)

| Prüfpunkt | Erwartet | Befund |
|---|---|---|
| `stueckliste.py … --variante A` (Beispiel) | 1.148 m² Wandfläche, **22.950 Stück** | |
| Variante D (L-Form, zwei Körper) | 24.480 Stück **und** der Hinweis, dass die gemeinsame Wand doppelt steckt | |
| Masse | „nicht berechenbar — masse_kg_je_einheit fehlt im Katalog" | |
| Fragenliste | Öffnungen, nur Hülle, Erschließung, Ecken, Anteil der Gewerke | |
| Gewerk nicht systemisch belegt | Abbruch: „es gibt nichts zu fuellen" | |
| Rechenweg | Herleitung je Posten in `mengengeruest.json` (Spalten × Lagen) | |
| mit `--oeffnungen` | Brutto 22.950 → Abzug 4.516 (19,7 %) → **Netto 18.434** | |
| Öffnung ohne `geschoss` | gilt in jedem Geschoss | |
| Wand mit expliziter Öffnung **und** Quote | die explizite gewinnt | |
| `pruefe_alles.py` | 43 von 43 Prüfungen bestanden (inkl. site-context und dem Lauf ohne PyYAML) | |

## 10 · Residualwert und Bodenrichtwert

Alle Zahlen auf **frei erfundenen** Beispielkennwerten — geprüft wird der
Rechenweg, nicht das Ergebnis.

| Schritt | Erwartung | Befund |
|---|---|---|
| Shapefile-Leser, Punkt in der Zone | findet die Zone, liest BRW/Stichtag/Name | |
| Punkt im Loch der Zone | findet nichts (gerade-ungerade über alle Ringe) | |
| überlappende Richtwertzonen | Abbruch mit Ansage statt „erster gewinnt" | |
| Bodenrichtwert aus Datei vs. aus WMS | Herkunft `festgesetzt` vs. `abgeleitet` | |
| `residualwert.py` Beispiel | maximal tragbar **550,05 EUR/m²** | |
| Kalkulationstiefe | **1,6 %** der KG 300/400 durch Mengen unterlegt | |
| Menge ersetzt Kennwert nicht | Tragwerk: Kennwert trägt, Menge unterlegt zu 6,8 % | |
| `mengenbezug: ersetzt` bei Teilmenge | Meldung „Menge trägt nur x % des Kennwerts" | |
| Spanne ±10 % | 68 → 1.032 EUR/m², Befund „Frage nicht beantwortet" | |
| Lauf ohne einen einzigen Preis | läuft durch, 0 EUR, `nicht_ableitbar`, 7 Lücken benannt | |
| Vorbehalt | nennt ImmoWertV und Anlageberatung in jeder Ausgabe | |

## 11 · Ohne PyYAML (gefunden auf einem fremden Rechner, 12.09.2026)

Der erste Lauf auf einem anderen Mac hat sechs von neunzehn Prüfungen
gerissen: „Listen versteht dieser Leser nicht". In der Entwicklungsumgebung war
PyYAML installiert und alles grün — der Rückfall-Leser, der die Zusicherung
„läuft ohne Zusatzpakete" tragen soll, kannte weder Listen noch einzeilige
Sammlungen, Blockskalare oder umbrochene Zeichenketten.

Das ist der lehrreichere Teil: der Regressionslauf hatte **eine** Umgebung
geprüft und daraus auf beide geschlossen.

| Schritt | Erwartung | Befund |
|---|---|---|
| `pruefe_yaml.py` | alle YAML-Dateien des Arbeitsbereichs lesen beide Leser gleich (31/31) | |
| `pruefe_alles.py` Abschnitt 10 | Übergabe, Systemabdeckung, Mengengerüst und Residualwert liefern **byteweise dasselbe** mit gesperrtem PyYAML | |
| `config.py` ohne PyYAML | schreibt die Datei und sagt, dass sie **nicht zurückgelesen** wurde — geprüft ist nur die Datenstruktur | |
| Module, die PyYAML wirklich brauchen | `materialpass.py`, `validate_config.py`, `validate_manifest.py` u. a. sagen es beim Start mit Installationshinweis | |

## 12 · Amtliche Fläche statt gerechneter (Pilotgrundstück, 12.09.2026)

Die amtliche Fläche lag knapp ein Prozent unter der gerechneten. GRZ, GRZ II
und GFZ stiegen dadurch leicht; Ampel und Befunde blieben unverändert.

Bei gleichem Umkreis (250 m) ändern sich genau diese drei Zahlen und sonst
nichts. Der Effekt ist klein, aber er ist die Bezugsgröße: er wirkt auf jede
Verhältniszahl und auf jeden Preis je Quadratmeter.

## 13 · Von der Adresse zur Antwort (12.09.2026)

| Schritt | Erwartung | Befund |
|---|---|---|
| `machbarkeit.py "<Adresse>"` | ein Lauf, eine Seite, acht Schritte protokolliert | |
| Abdeckungsgrad | „8 von 14 Eingangsgrößen belegt" plus Liste mit *trägt*-Markierung | |
| Bauhülle als Annahme | Rechteck, Abstandsflächen eingehalten, GRZ nicht überschritten | |
| Geschosszahl | Median der Umgebung, **nicht** das Höchstmaß | |
| schmales Grundstück | Befund statt Streifen: „hier ist weniger Höhe oder Grenzbebauung zu prüfen" | |
| `--interaktiv` | `kubatur.html` mit den Tafeln „Lohnt sich das?" und „Woran die Antwort hängt" | |
| Regler bewegen | tragbarer Grundstückspreis und Spielraum wandern mit | |
| **Baukörper selbst stellen, exportieren, neu laufen lassen** | Bauhülle wechselt von `platzhalter` auf `abgeleitet`, Abdeckung 8 → 9 | |
| `residualwert.py --pruefe kubatur.json` | zehn Felder gleich, „Prüfung ok" | |
| manipulierte Vorschau | `FEHL` und Abbruch | |
| Seite ohne Kennwerte | keine leere Tafel, sondern gar keine | |

## 14 · Der lokale Server (12.09.2026)

```bash
python3 server.py --ordner ./auskuenfte --kalkulation ./kalkulation.k2.json
```

| Schritt | Erwartung | Befund |
|---|---|---|
| Startseite | Adressfeld, darunter die bisherigen Auskünfte mit Abdeckung und Preis | |
| Adresse abschicken | Lauf startet, Seite blockiert nicht, Schritte erscheinen einzeln | |
| Ergebnisseite | Preis groß, darunter „x von y Eingangsgrößen belegt" und die offenen | |
| „Kubatur anpassen" | 3D-Oberfläche mit Wirtschaftlichkeit und Annahmen | |
| Regler bewegen | tragbarer Preis und Spielraum wandern mit | |
| **„Übernehmen und neu rechnen"** | Antwort im Browser: „jetzt 9 von 14 belegt, die Bauhülle ist keine Annahme mehr" | |
| Kennung mit `/`, `..`, Großbuchstaben | HTTP 400, kein Dateizugriff | |
| unlesbare Studie an den Rückweg | HTTP 400, nichts überschrieben | |
| Erreichbarkeit von außen | nur 127.0.0.1 — von einem anderen Rechner im Netz **nicht** erreichbar | |

## Was mich am meisten interessiert

1. **Wo hakt die Bedienung** — welcher Regler fehlt, welcher stört?
2. **Welche Zahl ist unplausibel** — auch wenn Du nicht sagen kannst, warum.
3. **Der Fragenkatalog:** Welche Frage würdest Du einer Bauaufsicht so nie
   stellen? Welche fehlt, die Du immer stellst?
4. **Was fehlt Dir für eine echte Machbarkeitsstudie**, das nicht auf der
   Grenzen-Liste im README steht?
