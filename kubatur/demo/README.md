# Demo-Datensatz „Musterweg“ (#134)

**Erfunden.** Kein reales Grundstück, keine Werte aus Projekt 1 oder BKI. Gezeigt werden darf nur,
was an diesem Datensatz entstanden ist (DR-0027 Abschnitt 2.3 und Nachtrag Ziff. 7).

| Datei | Inhalt |
|---|---|
| `erzeuge_demo.py` | der Erzeuger — schreibt erfundene Eingabedateien in den Formaten der Landesdienste und schickt sie durch `kontext.py --erfunden` |
| `kontext.json` | das Kontextmodell: Grundstück 32 × 45 m, Bestand (Wohnhaus, Satteldach), Hang mit 3,5 m Fall, acht Nachbarn mit Flach-, Pult-, Sattel- und Walmdach, Horizont und Besonnung |
| `planungsrecht.yaml` | erfundener Bebauungsplan Nr. 0815 „Am Musterweg“, Beispielstadt |
| `studie.json` | zwei Varianten: **Ergänzung** (gelb) und **Ersatzneubau** (fünf Geschosse, rot) |
| `kalkulation.yaml` | die erfundenen Kennwerte des Beispiels, jede Herkunft `platzhalter` (DR-0027 9.2) |

Neu erzeugen (deterministisch; Block 69 vergleicht mit dem eingecheckten Stand):

```bash
python3 demo/erzeuge_demo.py
```

Die Kette darauf:

```bash
python3 kennzahlen.py demo/studie.json --kontext demo/kontext.json --recht demo/planungsrecht.yaml --output /tmp/kz.json
python3 residualwert.py /tmp/kz.json --variante Ergänzung --kalkulation demo/kalkulation.yaml --output /tmp/rw.json
python3 export3d.py --kontext demo/kontext.json --studie demo/studie.json --variante 0 --recht demo/planungsrecht.yaml --paket /tmp/paket.zip
```

**Für Bilder taugt dieser Weg nicht** (#210 e, 22.11.2026): Ohne `--auskunft` kennt das Paket
die Herkunft der Studie nicht und schreibt `schwaechste_herkunft: nicht_ableitbar` — daraus macht
das Render-Skript kein Bild (#150), und das ist richtig so. **Das Paket für ein Bild am Musterweg
kommt aus dem Vorführlauf:** am Dienst „Beispiel ansehen“, dann auf der 3D-Seite „Renderpaket
holen“. Der Dienst übergibt dabei `--auskunft machbarkeit.json` des Laufs; die erfundenen Daten
ergeben `schwaechste_herkunft: platzhalter`, gemessen am Dienst am 22.11.2026.

**Demonstrationsmodus** (DR-0027 9.2, `beispielrechnung.py`): Wer mit `demo/kalkulation.yaml`
rechnet, bekommt den Vermerk „Beispielrechnung – erfundene Kennwerte, keine Aussage zu Ihrem
Grundstück“ — `residualwert.py` schreibt ihn ins Ergebnis, `machbarkeit.py --beispielrechnung` an
jede Zahl, auf jede Seite und in den Dateinamen. Am Dienst ist es ein eigener Knopf unter der
Auskunft. Mit Adresse oder Flurstück läuft `machbarkeit.py` bewusst nicht auf diesem Datensatz: Es
zöge an der Koordinate echte Landesdaten (Bodenrichtwert, Hochwasser, Lärm) und mischte sie mit
erfundenen. Dafür gibt es den Vorführlauf (unten).

**Vorführlauf am Dienst** (`vorfuehrung.py`, seit 27.10.2026): Der Knopf „Vorführung ansehen“ auf
der Startseite legt einen Lauf mit diesem Datensatz an. Dazu kommen erfundene Landesdaten
(Bodenrichtwert 270 €/m², keine Überschwemmungs-, Wasserschutz-, Hochwasser- oder Lärmlage). Der Lauf
geht durch dieselbe Kette wie jede Adresse, holt aber nichts: Ein Schritt, der holen müsste, bricht
ab. Jede Annahme heißt `platzhalter` mit der Quelle „erfunden“, und jede Zahl trägt den Vermerk. Die
Ausgangslage sind die beiden Varianten: Die *Ergänzung* trägt knapp (Ampel gelb, Spielraum im Ansatz
positiv, ungünstig negativ), der *Ersatzneubau* ist rot. In der 3D-Seite dreht jede Änderung am
Baukörper oder an den Reglern die Antwort; „Übernehmen“ bleibt Vorführung. Block 71 hält das fest.

Die Koordinate liegt auf einer Wasserfläche (ALKIS: Flurstück zu 98 % stehendes Gewässer), damit
unter dem erfundenen Grundstück kein reales liegt. Sie dient nur dem Sonnenstand.
