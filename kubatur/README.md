# kubatur — Machbarkeitsstudie, Rechtsrahmen, Bauvoranfrage

**Status:** v0.2 (04.09.2026) · **Lizenz:** EUPL-1.2 wie die übrige Suite
**Datenklasse:** K1 · **Baustein:** eigenständig, der Nachweiskette **vorgelagert**

Vom Standort zur belastbaren Aussage: Kontext aus öffentlichen Geobasisdaten,
Kubaturen dagegen testen, planungsrechtlich prüfen, und als Gesprächsgrundlage
für eine Bauvoranfrage ausgeben. Erst danach wird die Kubatur mit
kreislauffähigen Bausystemen gefüllt — deshalb prüft das Werkzeug schon hier
gegen das Systemraster.

## Von der Adresse zur Studie

```bash
python3 ../../site-context/holen.py --flurstueck <gemeinde>-<flur>-<nummer> --ziel . --umkreis 250
```

Alles Geobasis NRW, Datenlizenz Deutschland – Zero 2.0, **kein Konto**:
LoD2-Kacheln und DGM1 über die Verzeichnisdateien von `opengeodata.nrw.de`,
Flurstücke, Gebäudegrundrisse und tatsächliche Nutzung über den offenen
ALKIS-WFS (`ave:Flurstueck`, `ave:GebaeudeBauwerk`, `ave:Nutzung`, nativ in
EPSG:25832). Welche 1-km-Kacheln nötig sind, folgt aus der
Grundstücksgeometrie plus Umkreis — auch über Kachelgrenzen hinweg.

`quellen.json` hält je Datei URL, amtlichen Stand, Größe und SHA-256 fest:
**der Download ist damit selbst ein Beleg**, kein Fund im Downloads-Ordner.
`--nur-anzeigen` zeigt die Abfragen, ohne etwas zu schreiben.

## Die Teile

| Datei | Aufgabe |
|---|---|
| `recht.py` | Planungsrechtlicher Rahmen als **Eingabedatei**: § 30 aus Festsetzungen, § 34 aus Umgebungskennwerten. Jeder Wert trägt seine Herkunft |
| `kennzahlen.py` | **Verbindliche** Rechnung: GRZ, GRZ II, GFZ, BGF, BRI, Höhen über Bezugspunkt, Abstandsflächen, Baufenster, Systemraster, Ampel |
| `oberflaeche.py` | Erzeugt `kubatur.html`: 3D-Kontext, Schieberegler, Varianten, Live-Vorschau, Erklärung je Kennzahl (Bedeutung · Rechenweg · Rechtsgrundlage) |
| `gewerke.py` | Gewerke-Schichtung und **Systemabdeckung**: wie viel des Gebäudes überhaupt systemisch belegt ist |
| `stueckliste.py` | **Mengengerüst**: füllt die Hülle mit dem gewählten Bausystem und sagt, wie viele Bauteile darin stecken — mit einer Liste dessen, was dabei auffiel |
| `server.py` | **Adressfeld statt Befehlszeile**: Start, Lauf mit Fortschritt, Kubatur — und der Rückweg, der aus der Annahme eine Entscheidung macht. Örtlich oder mit `--oeffentlich` für mehrere Besucher (Sitzungstrennung, Verfall) |
| `machbarkeit.py` | **Die ganze Kette in einem Lauf**: Adresse → Flurstück → Kontext → Recht → Bauhülle (Annahme) → Kennzahlen → Bodenrichtwert → Residualwert, als eine Seite |
| `annahmen.py` | Was die Auskunft nicht weiß — benannt, mit Herkunft, und mit dem Anteil, der belegt ist |
| `umbinden.py` | Studie an ein erneuertes Kontextmodell binden, ohne sie neu zu zeichnen |
| `residualwert.py` | **Rückwärtsrechnung**: vom Erlös über die Kosten zum maximal tragbaren Grundstückspreis — mit `kalkulationstiefe` und Spanne. Ohne Kostenseite gibt es **keine Zahl**, sondern den Grund |
| `normalherstellungskosten.py` | **Amtliche Baukosten**: Kostenkennwerte der Anlage 4 ImmoWertV (NHK 2010), zurückgerechnet auf netto ohne Baunebenkosten und mit dem Baupreisindex auf den Stichtag fortgeschrieben |
| `config.py` | **Übergabe an die Nachweiskette**: erzeugt das Projekt-Config-Fragment (Bauhülle mit Herkunftsstatus, Gebäudetyp, Erschließung) und prüft es gegen `stack-spec/nachweis/config.schema.json` |
| `voranfrage.py` | Vorhabenbeschreibung, Lageplan, **Fragenkatalog** — jeder rote Befund wird zur Frage an die Behörde |
| `unterlagen.py` | Unterlagenregister mit Stand und Hash — Anlagenverzeichnis der Voranfrage |
| `ausnutzung.py` | **Ausnutzungssuche** (#164, DR-0015 Nachtrag 07.11.2026, intern): sucht deterministisch Varianten aus ein bis drei Riegeln, die das Grundstück ausnutzen. Ob ein Kandidat zulässig ist, sagt allein `kennzahlen.rechne_variante`. Jede Variante nennt die Regel, an der sie endet, und die vollständige Liste des Nicht-Geprüften; das Ergebnis heißt „bestes gefundenes“. Mit `--kalkulation` kommt der Residualwert der Kandidaten als Spanne dazu, gerechnet von `residualwert.py`; eine Reihenfolge danach nur, wo sich die Spannen nicht überlappen, sonst „nicht unterscheidbar“ |

## Ablauf

> **Wenn die 3D-Ansicht leer bleibt** und „deck.gl nicht geladen" meldet:
> `--deckgl inline` erzeugt eine Einzeldatei, die jeder Browser öffnet.
> Hintergrund in `vendor/HOLEN.md`.

```bash
# 1 Kontext (Beispieldaten, ohne Downloads)
python3 ../../site-context/kontext.py --beispiel --output beispiel/kontext.json
cd beispiel

# 2 Rechtsrahmen anlegen und ausfüllen
python3 ../recht.py --vorlage 30 --output planungsrecht.yaml     # oder --vorlage 34
python3 ../recht.py --recht planungsrecht.yaml                   # aufgelöst anzeigen

# 3 Unterlagen registrieren
python3 ../unterlagen.py --hinzufuegen bplan.pdf --titel "B-Plan Nr. 4711" \
    --typ bplan --stand 2019-05-14 --quelle "Musterstadt" --aussage "GRZ 0,35 · GH 11,5 m"

# 4 Oberfläche erzeugen, Varianten bauen, kubatur.json exportieren
python3 ../oberflaeche.py --kontext kontext.json --recht planungsrecht.yaml

# 5 verbindlich rechnen und Vorschau gegenprüfen
python3 ../kennzahlen.py kubatur.json --recht planungsrecht.yaml --pruefe

# 6 Voranfrage und Project-Config-Entwurf
python3 ../voranfrage.py kennzahlen.json --variante B \
    --vorhaben "Neubau in demontierbarer Bauweise" --antragsteller "…"
python3 ../config.py kubatur.json --variante B --recht planungsrecht.yaml --output-dir uebergabe

# 7 lohnt sich das? (Preise sind K2 und liegen nicht im Repo)
python3 ../../site-context/bodenrichtwert.py --kontext kontext.json \
    --shape ~/geodaten/BRW_EPSG25832.shp --output bodenrichtwert.json
python3 ../residualwert.py kennzahlen.json --variante B \
    --kalkulation kalkulation.k2.json --mengengeruest mengengeruest.json \
    --bodenrichtwert bodenrichtwert.json --spanne 0.10
```

### Mit echten Daten

```bash
# 0 Adresse → Flurstück (amtliche Gebäudereferenz + Liegenschaftskataster)
python3 ../../site-context/adresse.py "Domkloster 4, Köln" \
    --output grundstueck.geojson

# 1 Geobasisdaten und Bodenrichtwerte laden
python3 ../../site-context/holen.py --flurstueck grundstueck.geojson \
    --boris --immobilienrichtwerte

python3 ../../site-context/kontext.py --flurstueck grundstueck.geojson \
    --lod2 LoD2_32_355_5654_1_NW.gml --dgm dgm1_32_355_5654_1_nw.xyz \
    --alkis-gebaeude alkis-gebaeude.geojson \
    --alkis-nutzung alkis-nutzung.geojson --umkreis 250
```

Alles Geobasis NRW (`opengeodata.nrw.de`), Datenlizenz Deutschland – Zero 2.0,
also K1. Flurstück und Baufenster **müssen in EPSG:25832** vorliegen — bei
WGS84 bricht das Einlesen ab, weil Flächen sonst falsch werden. Das DGM1 wird
als XYZ gelesen (kein GDAL nötig); der Umkreisfilter greift beim Lesen.

## Rechtsrahmen: § 30 und § 34

`recht.py --vorlage 30|34` schreibt eine kommentierte YAML-Vorlage. Jeder
aufgelöste Wert trägt eine **Herkunft**, und die steht in der Oberfläche wie im
Bericht:

- `festgesetzt` — aus dem Bebauungsplan, mit Dokument, Stand und Hash
- `aus Umgebung abgeleitet (Näherung)` — § 34: Höhe und Geschosszahl aus LoD2
- `Platzhalter — noch nicht belegt` — Annahme, fällt im Bericht auf
- `nicht ableitbar` — § 34 **ohne** Nachbar-Flurstücke: GRZ und GFZ der näheren
  Umgebung sind dann nicht bestimmbar. Es wird nicht geprüft, statt einen
  falschen Höchstwert zu behaupten; die Voranfrage fragt stattdessen danach.

**Mit** `--nachbar-flurstuecke` rechnet `recht.py` im § 34 GRZ und GFZ je
Nachbargrundstück: LoD2-Grundflächen werden mit der Flurstücksgeometrie
geschnitten (nicht über den Schwerpunkt zugeordnet — ein Reihenhaus liegt auf
mehreren Parzellen), unbebaute Parzellen bleiben außen vor. Der **Höchstwert**
setzt den Rahmen, der **Median** das typische Maß: Überschreitung des Medians
gibt einen gelben Hinweis, dass das Einfügen zu begründen ist. Ein einzelner
Ausreißer weitet den Rahmen — deshalb stehen beide Werte im Bericht.

Die Umkreisdichte, die `recht.py` für § 34 ausweist, ist eine Einordnung
(überbaute Fläche je Kreisfläche), **kein** GRZ-Ersatz.

## Wer rechnet — und warum das geprüft wird

Die Oberfläche rechnet beim Schieben eine **Vorschau**, sonst wäre sie nicht
bedienbar; verbindlich ist `kennzahlen.py`. Die Rechnung existiert damit
zweimal, und genau das wird geprüft statt behauptet:

```
python3 kennzahlen.py kubatur.json --pruefe
```

rechnet jede Variante neu, vergleicht sie mit der exportierten Vorschau und
endet mit Fehlercode bei Abweichung. Zusätzlich gehen der SHA-256 des Kontexts
**und** des Rechtsrahmens in den Export ein: wurde gegen andere Grundlagen
gezeichnet, verweigert `kennzahlen.py` die Rechnung.

## Was geprüft wird

- **Grundstücksgrenze und Baufenster** (Baugrenzen als eigene Geometrie)
- **GRZ und GRZ II** — § 19 Abs. 4 BauNVO, mit Stellplätzen, Zufahrten und
  Nebenanlagen aus der Rechtsdatei
- **GFZ, Vollgeschosse, Gebäudehöhe** — Höhe über dem **festgesetzten
  Bezugspunkt**, nicht über zufälligem Gelände
- **Abstandsflächen als Flächen** — je Außenwand senkrecht abgetragen, Tiefe
  0,4 × H (mindestens 3 m); geprüft wird, ob sie auf dem Grundstück liegen und
  ob sie sich überdecken. Innenwände zusammengesetzter Körper werfen keine
  Abstandsfläche; an einspringenden Ecken gibt es einen Hinweis statt eines
  Fehlers
- **Systemraster** — gehen Breite, Tiefe und Geschosshöhe im 125-mm-Raster des
  Bausystems auf? Mit „einrasten"-Knopf in der Oberfläche
- **Überlappende Baukörper** — Grundfläche wird **vereinigt** gerechnet
  (Streifenintegration), nicht summiert; L- und U-Formen aus Rechtecken sind
  damit möglich. Bei unterschiedlicher Geschosszahl im selben Verbund bleibt
  es ein Fehler, weil die Geschossfläche dann nicht eindeutig ist
- **Kontexthöhen** — Median und Maximum der Nachbarbebauung

## Datenklassen

`kontext.json`, `kubatur.json`, `kennzahlen.json`, `unterlagen.json` sind
**K1**. Bewertung und Wirtschaftlichkeit gehören in eine getrennte `*.k2.json`
(in `.gitignore`, von keinem Skript gelesen). Im Unterlagenregister werden
K2/K3-Dokumente nur mit Titel, Stand und Hash geführt — nie mit Inhalt, und
die Dateien selbst gehören nicht in dieses Verzeichnis (DR-0012).

## Grenzen von v0.2 — was es bewusst nicht leistet

- **Abstandsflächen sind vereinfacht.** Die Tiefe bemisst sich nach der
  Gebäudehöhe insgesamt, nicht nach der Höhe der jeweiligen Wand; Dachflächen,
  Vorbauten, das 16-m-Privileg und die Übernahme auf Nachbargrundstücke fehlen.
  Was hier grün ist, ist nicht genehmigt — was rot ist, ist aber sicher eine Frage.
- **Vollgeschoss ≠ Geschoss.** Gezählt werden Geschosse; Staffelgeschosse,
  Untergeschosse und die Vollgeschossdefinition der BauO bleiben außen vor.
- **BGF = Geschossfläche.** Keine Abzüge nach DIN 277.
- **Gelände: nächster DGM-Punkt, keine Interpolation.** Bei 5-m-Ausdünnung bis
  zu 3,5 m Lageversatz. Für die Höhenprüfung zählt ohnehin der Bezugspunkt.
- **Baukörper sind Rechtecke** (in der Oberfläche). Freie Grundrisse können in
  `kubatur.json` als `grundriss: [[x,y], …]` hinterlegt werden und werden
  gerechnet und gezeichnet — nur nicht interaktiv bearbeitet.
- **Keine Verschattung, keine Belichtung, keine Erschließungsplanung, kein
  Stellplatznachweis.** Der Sonnenstand im Renderer ist Beleuchtung.
- **§ 34: keine faktischen Baugrenzen.** Die Bauflucht der Umgebung wird nicht
  ermittelt; GRZ und GFZ dagegen schon, sobald die Nachbar-Flurstücke vorliegen.
  Die Geschosszahl der Nachbarn wird aus der Höhe geschätzt (Höhe / 3,0 m) —
  das ist die größte Unschärfe der Umgebungswerte.
- **Die Voranfrage ist keine Bauvorlage** und ersetzt keinen
  Bauvorlageberechtigten.

## Einordnung

Die Ausgabe ist **Studie**, nicht Nachweis: Der Project-Config-Entwurf trägt
`herkunft: abgeleitet`. Vor der Übernahme in die Nachweiskette muss eine
freigegebene Fachplanung ihn ersetzen. Im Schichtmodell gehören Kontext und
Kubatur zu **L0**.

Gebaut wird nur das Differenzierende: der Weg von geprüfter Kubatur zur
Project-Config und zum Fragenkatalog. Das Rendern übernimmt **deck.gl**
(Apache-2.0, siehe `vendor/HOLEN.md`), CityGML-Lesen und die
UTM-Rücktransformation sind Standardbibliothek — das Modul läuft ohne GDAL und
pyproj.

## Als nächstes

- Reale Kachel, sobald das Flurstück als GeoJSON vorliegt
- Verschattung über den Tagesverlauf
- Anschluss an `stack-spec/nachweis`: Kubatur → Bauteilmengen über die Mengenregel

## Kennzahlen erklären sich selbst

Jede Kennzahl in der rechten Spalte von `kubatur.html` trägt eine aufklappbare
Erklärung in drei Zeilen: **Bedeutung**, **Rechnung in diesem Tool** und
**Grundlage und Vorbehalt** (§ 19 BauNVO, § 20 BauNVO, § 18 BauNVO, DIN 277,
§ 6 BauO NRW). Der Knopf *Erklärungen einblenden* öffnet alle auf einmal — für
den Termin mit jemandem, der GRZ II nicht täglich rechnet. Die Texte stehen in
`KPI_ERK` in `oberflaeche.py` und sind reine Anzeige; sie gehen in keine
Rechnung ein.

Bewusst mit erklärt sind auch die Schwächen: dass die BGF ohne DIN-277-Abzüge
gerechnet wird, dass der BRI bei überlappenden Baukörpern zu hoch ist, dass
GRZ II ohne erfasste Stellplatzflächen zu günstig aussieht und dass die
Geschosszahl unbesehen als Vollgeschosszahl gilt.

## Die Grundstücksfläche kommt aus dem Kataster, nicht aus der Geometrie

Jede Verhältniszahl der Studie hängt an einer einzigen Zahl: der
Grundstücksfläche. GRZ, GRZ II, GFZ und der maximal tragbare Grundstückspreis je
Quadratmeter stehen alle darauf.

Bisher wurde sie **aus der Geometrie gerechnet** — also aus einer digitalisierten
Grenze. Das Liegenschaftskataster führt daneben eine *festgesetzte* Fläche, und
die beiden weichen regelmäßig leicht voneinander ab, an einem Pilotgrundstück
um knapp ein Prozent.

Liegt eine amtliche Fläche vor (`adresse.py` schreibt sie mit), rechnet
`kontext.py` mit ihr und vermerkt `flaeche_herkunft: festgesetzt`. Die gerechnete
bleibt als Kreuzprobe daneben stehen — nicht aus Ordnungsliebe: eine **große**
Abweichung heißt, dass Grenze und Buchwerk nicht zusammengehören, und das ist
ein Befund, den man vor jeder Kennzahl klären will, nicht danach. Ab 2 % sagt der
Lauf es ausdrücklich.

Ohne amtliche Angabe bleibt es bei der gerechneten Fläche, dann aber sichtbar
als `abgeleitet`.

## § 34: Rahmen aus dem 90-%-Quantil, nicht aus dem Maximum

Die Kennwerte der näheren Umgebung werden je Nachbargrundstück gerechnet
(Gebäude anteilig geschnitten). Dabei gilt seit v0.3:

* Flurstücke unter `umgebung.mindest_parzelle_m2` (Standard 100 m²) bleiben
  außen vor. Splitter- und Wegeparzellen von wenigen Quadratmetern, über die
  ein Nachbargebäude ragt, ergaben vorher GRZ über 1,0 und weiteten den Rahmen
  ins Sinnlose.
* Den Rahmen setzt das **90-%-Quantil** der bebauten Nachbargrundstücke
  (`grz_rahmen`, `gfz_rahmen`), nicht das Maximum. Das Maximum bleibt als
  `grz_max` / `gfz_max` sichtbar — ein einzelnes Grundstück prägt die nähere
  Umgebung nicht.
* Das **eigene** Flurstück wird aus dem ALKIS-Abzug der Nachbarschaft entfernt
  (Deckung über 80 %). Sonst prägt der abzureißende Bestand den Rahmen, gegen
  den er geprüft wird.

Alle drei Punkte sind Näherungen und stehen als Vorbehalt in der Ausgabe. Die
Abgrenzung der näheren Umgebung ist eine Wertung — das Tool liefert dafür
Zahlen, nicht die Entscheidung.

## Systemabdeckung — was zirkulär ist und was nicht

Beim Pilotsystem ist genau **ein** Gewerk mit einem katalogisierten Bausystem
belegt: der tragende Rohbau. Wer daraus einen Materialpass erzeugt und ihn „das
zirkuläre Gebäude" nennt, sagt die Unwahrheit. Auf fünf Systeme zu warten ist
die andere falsche Antwort — dann wird die Kette nie erprobt.

`gewerke.py` führt deshalb sieben Gewerke einzeln, jedes mit seinem Zustand
(`systemisch_belegt` · `konventionell` · `offen`), und rechnet zwei Maße:

```bash
python3 gewerke.py --vorlage > gewerke.yaml     # Vorlage für beide Dateien
python3 gewerke.py --gewerke gewerke.yaml --massenanteile gewerke-massenanteile.yaml
```

```
  [x] tragwerk       systemisch belegt  sembla-hohlblockstein-i2-125
  [ ] gruendung      konventionell      Ortbeton — kein zirkuläres System
  [?] fassade        offen              Zweitsystem-Onboarding läuft
  …
  Systemabdeckung (Gewerke):  14.3 %   (1 von 7 Gewerken)
  Systemabdeckung (Masse)  :  55.0 %   [platzhalter]
```

Der Abstand zwischen den beiden Zahlen ist die eigentliche Information: 14,3 %
braucht keine Annahme und ist unbestreitbar; 55 % ist massegewichtet und damit
nur so gut wie die **Massenanteile je Gewerk** — die stehen in einer eigenen
Datei, je Wert mit Herkunft nach DR-0020, und sind heute Platzhalter. Solange
das so ist, trägt das Ergebnis diese Herkunft, und das Werkzeug sagt es bei
jedem Lauf.

`offen` ist ein zulässiger Zustand, keine Lücke — genau wie `nicht_ableitbar`
beim Planungsrecht. Nicht genannte Gewerke gelten als offen und werden so
protokolliert: Schweigen ist keine Entscheidung.

Die Systemabdeckung ist die **Vorstufe** von `kreislauffaehige_masse_anteil`
im Zirkularitätsindex (`stack-spec/docs/04`), nicht eine zweite Zahl daneben:
dieselbe Frage, eine Phase früher. Sobald der Materialpass echte Massen
liefert, gilt die Messung. Spezifikation:
`stack-spec/docs/10-gewerke-systemabdeckung.md`.

Die **Eingabe** (Zustände je Gewerk) wandert über `config.py --gewerke` in die
Projekt-Config; das **Ergebnis** landet in `uebergabe/systemabdeckung.json` —
Ergebnisse gehören in den Bericht, nicht in die Eingabe.

## Das Mengengerüst — der erste Blick in die Materialbank

Die Machbarkeitsstudie sagt, wie groß das Gebäude werden darf. `stueckliste.py`
sagt, wie viele Bauteile darin stecken würden: aus dem Grundriss werden Wände,
aus Wand und Systemraster wird eine Stückzahl.

```bash
python3 stueckliste.py kubatur.json --variante A \
    --kontext kontext.json --recht planungsrecht.yaml --gewerke gewerke.yaml
```

```
  Systemabdeckung: 14.3 % der Gewerke
  Bausystem      : sembla-hohlblockstein-i2-125
  Mengenregel    : raster_fuellung 250 x 200 mm (stack-spec/nachweis/mengenregel.py)

  K1: 4 Wände x 3 Geschoss(e) = 12 Posten, 803 m² Wandfläche, 16.020 Stück
  Masse: nicht berechenbar — masse_kg_je_einheit fehlt im Katalog
```

**Die Stückzahl rechnet dieses Modul nicht selbst.** Sie kommt aus
`menge_berechnen` in `stack-spec/nachweis/mengenregel.py` — derselben Funktion,
die auch der Materialpass-Generator benutzt. Zwei Mengenrechnungen wären eine
zweite Wahrheit (DR-0014 Nachtrag, Auflage 4). Die Regeln liegen dort bewusst
ohne IFC-Abhängigkeit, damit sie jemand nachrechnen kann, der kein Modell hat.

**Was es nicht ist:** kein Generator (es füllt eine gesetzte Kubatur, es sucht
keine), keine Werkplanung (Verband, Randstücke, Verschnitt sind LP 5 und
gehören dem Hersteller) und **kein Materialpass** — der braucht ein IFC-Modell
mit gepinntem Hash und Instanz-Identitäten.

**Öffnungen werden gesetzt, nicht hergeleitet** — wie die Erschließung. Zwei
Wege, die sich ergänzen: ein **Öffnungsanteil je Baukörper** für die
Machbarkeitsphase, in der kein Fenster feststeht, und **explizite Öffnungen**
(Breite, Höhe, Anzahl je Wand), sobald die Fassade steht. Die verdrängte Menge
rechnet dieselbe Rasterregel wie die Wand selbst und ist damit rastergenau; die
Quote ist ein proportionaler Abzug und wird als solcher ausgewiesen. Liegt für
eine Wand beides vor, gewinnt die explizite Öffnung: was gesetzt ist, schlägt
die Quote. Eine Öffnung ohne `geschoss` gilt in jedem Geschoss.

```
  Brutto: 22.950 Stück auf 1.148 m² Wandfläche
  Öffnungen: 231,6 m² (anteil, explizit) — Abzug 4.516 Stück (19.7 %)
  Netto: 18.434 Stück
```

**Jeder Lauf endet mit einer Fragenliste**, nicht nur mit einer Zahl. Beim
ersten Lauf an einem Pilotgrundstück stand ganz oben: `masse_kg_je_einheit` fehlt im
Katalog — bewusst null, weil sich ein Hohlblockstein nicht aus Außenmaßen
hochrechnen lässt. Ohne diesen Wert gibt es kein Gewicht, ohne Gewicht keine
Materialbank-Zahl, keinen massegewichteten Zirkularitätsindex und keinen
Restwert. Das ist heute die teuerste offene Angabe der ganzen Kette.

## Adressfeld statt Befehlszeile

```bash
cd ~/firnstack
python3 stack-suite/kubatur/server.py --ordner ./auskuenfte --oeffnen
```

Der Server liegt bei den Werkzeugen und wird von dort aufgerufen; `--ordner` gilt
relativ zum Arbeitsverzeichnis. Der Arbeitsordner gehört **neben** die Repos, nicht
in eines hinein — er füllt sich mit Geobasisdaten und mit Auskünften, und beides
hat in einem Projektordner nichts verloren. `--oeffnen` schickt gleich den Browser
hin, sonst steht die Adresse in der ersten Zeile der Ausgabe.

Mit Preisen:

```bash
python3 stack-suite/kubatur/residualwert.py --vorlage > kalkulation.k2.json
# ausfüllen, dann:
python3 stack-suite/kubatur/server.py --ordner ./auskuenfte \
    --kalkulation ./kalkulation.k2.json --oeffnen
```

Fehlt die Datei, sagt der Server es beim Start statt bei jedem Lauf. Ohne sie
läuft alles bis zur maximalen Bebauung, und der Preis bleibt offen.

### Zwei Betriebsarten

Ohne Schalter läuft der Server **örtlich**: ein Ordner je Adresse, alle Läufe auf
der Startseite, nichts verfällt. Das ist auf dem eigenen Rechner richtig — der
Arbeitsordner ist dort ein Archiv, und `auskuenfte/am-koenigsweg-8-koeln/` ist ein
Name, den man wiederfindet.

```bash
python3 stack-suite/kubatur/server.py --ordner /var/lib/firn/sitzungen \
    --oeffentlich --verfall 24
```

Mit `--oeffentlich` gilt das Gegenteil, weil mehrere Menschen denselben Server
benutzen:

| | örtlich | öffentlich |
|---|---|---|
| Ordnername eines Laufs | die Adresse | zufällige Kennung |
| Startseite zeigt | alle Läufe | nur die der eigenen Sitzung |
| fremde Kennung | gibt es nicht | **404**, nicht 403 — ein 403 wäre die Auskunft, dass es sie gibt |
| Protokoll | Weg und Rückadresse | Verb und Status, kein Weg |
| Verfall | aus | Standard 24 h, Sitzung samt Ordner gelöscht |
| Sitzungskeks | dauerhaft, kein `Secure` | `HttpOnly`, `SameSite=Lax`, `Secure` |
| Zeitgrenze je Schritt | aus | 300 s |

Was in **beiden** Betriebsarten gilt, seit die Last ein Thema ist:

| | |
|---|---|
| `--arbeiter N` | feste Arbeiter statt ein Faden je Anfrage (Standard 2) |
| `--warteschlange N` | höchstens N wartende Anfragen (Standard 20, 0 = unbegrenzt); ist sie voll, antwortet der Server **503 mit `Retry-After`** statt ein Versprechen abzugeben, das er nicht hält |
| `--cache ORDNER` | Gebietscache für LoD2- und DGM-Kacheln, Standard `<ordner>/_kacheln`, `--ohne-cache` schaltet ihn ab |

Der Grund für die Warteschlange ist nicht Höflichkeit, sondern Arithmetik: ein
Lauf parst LoD2-Kacheln von 5–8 MB und ist platten- und speichergebunden. Zehn
gleichzeitige Fäden heißen nicht „alle warten etwas länger", sondern „alle warten
und keiner wird fertig". Wer wartet, sieht seinen Platz in der Schlange.

Der Cache liegt bewusst **neben** den Sitzungen und nicht darin: er ist K1 und
gebietsbezogen, die Sitzungen sind K2 und verfallen. Sein Name beginnt nicht mit
`s-`, der Verfall fasst ihn also nie an. Ab dem zweiten Besucher in einer Gegend
ist die öffentliche Fassung damit **schneller als die örtliche**.

Die Adresse steht danach immer noch in den Ergebnisdateien — sie **muss** dort
stehen. Sie steht nur nicht mehr in einem Pfad, einem Verweis oder einem
Protokolleintrag, und die Dateien verschwinden mit der Sitzung.

Gelöscht wird beim Verfall ausschließlich, was wie ein Sitzungsordner heißt
(`s-` plus 32 Hexstellen). Ein Server, der versehentlich auf den falschen Ordner
gezeigt wird, richtet dort nichts an: die Auflage heißt *nichts zurückbehalten*,
nicht *alles löschen*.

**Was dieser Server auch öffentlich nicht ist:** er bindet nur auf `127.0.0.1`,
terminiert kein TLS und prüft keine Anmeldung. Für den Betrieb gehört ein Reverse
Proxy mit TLS davor. `--ohne-tls` setzt den Keks ohne `Secure` — nur zum
Ausprobieren, nie im Betrieb; der Server sagt es beim Start.

Drei Seiten, mehr braucht es nicht:

1. **Start** — ein Adressfeld und die Liste dessen, was schon gerechnet wurde,
   je mit Abdeckung und Preis.
2. **Lauf** — der Fortschritt Schritt für Schritt (der Lauf blockiert nicht, die
   Seite fragt nach), danach die Antwort und die Liste dessen, was noch offen ist.
3. **Kubatur** — dieselbe 3D-Oberfläche wie immer, mit Wirtschaftlichkeit und
   Annahmen.

Und der Punkt, um den es geht: von der Kubatur führt ein **Rückweg**. Der Knopf
*Übernehmen und neu rechnen* schickt die selbst gestellte Bauhülle an den Server,
der die Kette neu rechnet und sofort antwortet, wie viel das gebracht hat —
im Beispiel *„jetzt 9 von 14 Eingangsgrößen belegt. Die Bauhülle ist keine
Annahme mehr."* Kein Herunterladen, kein Datei-Hantieren, keine zweite Ablage.

**Was dieser Server ausdrücklich nicht ist.** Er bindet nur auf `127.0.0.1`, hat
keine Anmeldung und keine Mandanten. Er gehört auf den eigenen Rechner und
nirgendwo sonst: die Auskünfte sind K2 (DR-0012), und eine gehostete Fassung wäre
ein Produktschritt mit Zugangsschutz, EU-Infrastruktur und Betrieb — nicht
dieselbe Datei mit einer anderen Adresse davor. Die Kennung im Pfad ist auf
`[a-z0-9-]` beschränkt, damit aus einer Adresse kein Dateipfad wird.

## Eine Adresse, eine Seite

Alles oben Beschriebene ist ein eigener Befehl — richtig für die Arbeit an einem
Projekt, falsch für die Frage, die am Anfang steht: **Lohnt sich das?**

```bash
python3 machbarkeit.py "Domkloster 4, Köln" --arbeitsordner ./auskunft
```

Ein Lauf, eine `machbarkeit.html`. Das Modul rechnet nichts selbst nach — es ruft
dieselben Programme auf, die ein Mensch aufruft, und setzt ihre Ergebnisse
zusammen. Was schon vorliegt, wird benutzt statt neu geholt; `--neu` erzwingt
alles.

### Der Unterschied zu „Adresse eingeben, Zahl bekommen"

Damit die Frage vor dem Notartermin beantwortet ist, muss etwas den Rechtsfall
annehmen, den Höhenbezugspunkt, die Geschosszahl, die Stellung des Baukörpers
und sämtliche Kennwerte. Ohne Annahmen gibt es keine Antwort — mit unsichtbaren
Annahmen gibt es eine Zahl, die aussieht wie Wissen.

Der dritte Weg: **annehmen, jede Annahme benennen, und die Abdeckung
mitführen.** Jeder Eingangswert trägt seine Herkunft nach DR-0020, und oben steht,
welcher Anteil belegt ist. Wer eine Annahme durch einen Beleg ersetzt
(`--annahmen`), sieht die Zahl steigen. Dieselbe Idee wie Systemabdeckung (über
welchen Teil des Gebäudes reden wir?) und Kalkulationstiefe (welcher Teil der
Kosten ist unterlegt?), eine Ebene höher: **über welchen Teil der Antwort reden
wir?**

Die Abdeckung ist **ungewichtet** — ein fehlender Verkaufspreis zählt darin so
viel wie eine fehlende Bauweise. Deshalb steht daneben immer die Liste, und die
schwerwiegenden Größen sind als *trägt* markiert.

### Die Bauhülle ist eine Annahme, kein Entwurf

Ein achsparalleles Rechteck, das die Abstandsflächen einhält und die zulässige
Grundfläche ausschöpft. Die Geschosszahl kommt aus dem **Median der näheren
Umgebung**, nicht aus dem zulässigen Höchstmaß — dieselbe Wertung wie beim
90-%-Quantil im § 34-Rahmen: ein Höchstwert ist kein Entwurf. Auf einem schmalen
Grundstück fräße die Abstandsfläche bei Höchstgeschossigkeit das Grundstück auf,
und der Lauf sagt das als Befund.

Was hier **nicht** gebaut ist: ein Solver, der die beste Stellung sucht. Der
bleibt nach DR-0002 Spezifikation, bis der Mitgründer da ist. Die Grenze liegt
zwischen *eine zulässige Fläche zeigen* und *die günstigste suchen*.

### Interaktiv: die Annahme ersetzen, statt sie zu lesen

```bash
python3 machbarkeit.py "Domkloster 4, Köln" --arbeitsordner ./auskunft --interaktiv
```

Erzeugt zusätzlich `kubatur.html` — dieselbe 3D-Oberfläche wie immer, aber mit
zwei neuen Tafeln: **Lohnt sich das?** und **Woran die Antwort hängt**. Wer einen
Regler bewegt, sieht nicht nur GRZ und BGF wandern, sondern auch den maximal
tragbaren Grundstückspreis und den Spielraum gegen den Bodenrichtwert.

Der eigentliche Punkt ist aber nicht die Anschaulichkeit. Die Annahme mit dem
größten Gewicht ist die **Bauhülle** — ein Rechteck, das das Werkzeug erfunden
hat. Sobald Du die Baukörper selbst stellst und exportierst, erkennt
`machbarkeit.py` das an `erzeugt_von` und führt die Bauhülle nicht mehr als
`platzhalter`, sondern als `abgeleitet` mit Quelle. Im Beispiel steigt die
Abdeckung dadurch von 8 auf 9 von 14 Eingangsgrößen. **Das ist die Schleife:**
eine Entscheidung ersetzt eine Vermutung, und die Kopfzahl sagt, wie viel das
gebracht hat.

### Zwei Rechnungen, eine Wahrheit (DR-0021)

Damit der Regler eine Wirkung hat, rechnet der Browser die Wirtschaftlichkeit
mit. Das ist eine **zweite Implementierung** neben `residualwert.py` — nach
DR-0021 nur zulässig, wenn ein deterministischer Prüfmodus sie nachrechnet:

```bash
python3 kennzahlen.py kubatur.json --pruefe
python3 residualwert.py kennzahlen.json --variante A \
    --kalkulation kalkulation.k2.json --pruefe kubatur.json
```

Der zweite Lauf vergleicht zehn Felder — von der Wohnfläche über die KG 300/400
bis zum tragbaren Preis je Quadratmeter — und bricht ab, wenn Vorschau und
Rechnung auseinandergehen. Verbindlich ist immer die Python-Rechnung.

Die Vorschau rechnet bewusst **ohne Mengengerüst**: beim Schieben der Regler gibt
es keins, und eine Zahl aus einer veralteten Menge wäre schlimmer als keine. Die
Kreuzprüfung vergleicht deshalb Gleiches mit Gleichem; die Kalkulationstiefe
steht erst nach dem Export fest.

### Rechnung und Darstellung sind getrennt

`rechne()` liefert `machbarkeit.json`, `seite()` rendert daraus die Seite. Eine
Oberfläche mit Adressfeld ruft später dieselben zwei Funktionen auf — sie ist
eine andere Verpackung, kein zweites Werkzeug. Die Seite ist in sich
geschlossen: keine externe Datei, kein CDN, hell und dunkel, und am Telefon
lesbar.

**Das Ergebnis ist K2**, sobald es eine reale Anschrift enthält — die Datei sagt
es selbst und trägt die Datenklasse ihrer Eingabe.

## Residualwert — was das Grundstück kosten darf

Die Frage, die ein Projektentwickler vor dem Notartermin beantwortet haben will,
lautet nicht „was kostet das Gebäude", sondern „was darf das Grundstück kosten,
damit die Rechnung aufgeht". Das ist das **Residualwertverfahren**: vom
erzielbaren Erlös alle Kosten und den Gewinnanspruch abziehen; was übrig bleibt,
verbrauchen Grundstück und Erwerbsnebenkosten zusammen.

```bash
python3 residualwert.py --vorlage > kalkulation.k2.json   # Vorlage, alles null
python3 residualwert.py beispiel/kennzahlen.json --variante A \
    --kalkulation beispiel/kalkulation.yaml \
    --mengengeruest beispiel/mengengeruest.json \
    --gewerke beispiel/gewerke.yaml \
    --bodenrichtwert beispiel/bodenrichtwert.json \
    --spanne 0.10 --output residualwert.json
```

Die gespeicherten Ausgaben in `beispiel/` (Kennzahlen, Mengengerüst,
Residualwert, Übergabe, 3D-Seite, Voranfrage) erzeugt `python3 beispiel_erneuern.py`
neu; Block 79 des Prüflaufs verlangt, dass sie dem heutigen Code entsprechen.

Die Rechnung steht auf drei Regeln.

**Keine zweite Wahrheit.** Flächen kommen aus `kennzahlen.json`, Mengen aus
`mengengeruest.json`. Hier wird nichts nachgerechnet, was dort schon steht.

**Jeder Kennwert trägt seine Herkunft** nach DR-0020, und die schwächste
beteiligte Herkunft bestimmt die des Ergebnisses. Ein Kennwert wird nicht
belastbar, weil daneben ein belegter Wert steht. Läuft die Rechnung ohne einen
einzigen Preis, sagt sie das — sie rät nicht.

**Preise sind K2** (DR-0012). Die Vorlage im Repo trägt `null`, die ausgefüllte
Datei heißt `*.k2.json` und ist per `.gitignore` ausgeschlossen. Die Datei
`beispiel/kalkulation.yaml` enthält **frei erfundene Zahlen** — sie steht da,
damit der Rechenweg ohne K2-Daten prüfbar ist, und aus keinem anderen Grund.

### Kalkulationstiefe — die prüfbare Fassung einer Behauptung

„Eine echte Gewerke-Kalkulation, keine Quadratmeter-Pauschale" ist ein Satz, den
niemand nachprüfen kann. `kalkulationstiefe` macht ihn prüfbar: der Anteil der
Kostensumme, der durch Mengen mal Einheitspreis unterlegt ist.

Der naheliegende Weg wäre, den Kennwert durch die gerechnete Menge zu **ersetzen**.
Das ist falsch. Das Mengengerüst kennt heute die Außenwände des systemisch
belegten Gewerks — keine Decken, keine Innenwände, keine Gründung. Wer damit den
Kennwert für das ganze Gewerk ersetzt, rechnet es nicht genauer, sondern
kleiner: im Beispiel um den Faktor 15. Deshalb trägt der Kennwert die Summe und
die Menge **unterlegt** ihn; `mengenbezug: ersetzt` gibt es, wird aber geprüft
und gemeldet, sobald die Menge weniger als die Hälfte des Kennwerts trägt.

Im Beispiel sind das 1,6 % der KG 300/400. Das ist eine unbequeme Zahl und
genau deshalb steht sie im Bericht.

### Die Spanne ist die eigentliche Antwort

Der tragbare Grundstückspreis ist die Differenz zweier großer Zahlen und
reagiert um ein Vielfaches heftiger als seine Eingaben. Zehn Prozent auf Erlös
und Kosten verschieben ihn im Beispiel von 68 auf 1.032 EUR/m². Liegt der
Kaufpreis nach Bodenrichtwert innerhalb dieser Spanne, sagt der Bericht es
ausdrücklich: dann entscheidet über das Vorzeichen nicht die Rechnung, sondern
die Wahl der Kennwerte.

Eine Zahl ohne Spanne wäre hier Scheingenauigkeit. `--spanne` ist deshalb kein
Zusatz, sondern der Normalfall.

### Was es nicht ist

Eine Wirtschaftlichkeitsrechnung — kein Verkehrswertgutachten nach ImmoWertV und
keine Anlageberatung. Der Vorbehalt steht in jeder Ausgabe und in jeder
`residualwert.json`.

Der Haltefall (`verwertung: halten`) rechnet statt des Verkaufserlöses einen
Ertragswert aus Kaltmiete und Vervielfältiger. Der Vervielfältiger ist eine
Marktmeinung, kein Rechenwert — auch das steht im Bericht.

Der **Restwert der Materialbank** ist hier bewusst **nicht** enthalten. Nach
DR-0013 zählt er entweder in der Abschreibungsroute oder im Zahlungsstrom, nie
in beiden. Wo er hingehört, entscheidet die Restwertmethodik (#65), nicht dieses
Modul. Und ohne `masse_kg_je_einheit` im Katalog gibt es ohnehin kein Gewicht,
auf das sich ein Restwert stützen ließe.

## Wo reale Projekte liegen

**Nicht hier.** Dieses Repo ist als öffentlich vorgesehen (DR-0004 4.2), reale
Projektdaten sind es nicht: Sie tragen Adressen, Katasterauszüge und damit ein
laufendes Vorhaben vor dem Ankauf. Ein Projektordner liegt deshalb im privaten
Repo `projects`, ein Unterverzeichnis je Projekt:

```
projects/projekt1/
    grundstueck.geojson  nachbar-flurstuecke.geojson  planungsrecht.yaml
    kontext.json  kubatur.json  quellen.json  uebergabe/
```

Die Werkzeuge werden aus dem Projektordner heraus aufgerufen; alle Beispiele in
diesem README lassen sich mit `--kontext`, `--recht` und `--output` auf einen
beliebigen Ordner richten. Hier im Repo liegt nur `beispiel/` — ein
synthetischer Standort ohne Nachweiswert, zum Ausprobieren der Bedienung.

**Was versioniert wird und was nicht:** Was sich identisch neu laden lässt
(LoD2-Kacheln, DGM1, die Bibliothek), bleibt aus dem Repo — die Herkunft steckt
in `quellen.json` mit URL, Stand und SHA-256. Was ein Zeitpunktabzug ist
(WFS-Ergebnisse, `kontext.json`), wird versioniert, weil es sich nicht
reproduzieren lässt. K2-Dokumente wie ein Katasterauszug werden im
Unterlagenregister nach Titel, Stand und Hash geführt, nicht als Datei abgelegt
(DR-0012).

## Zwei Repos, eine Kette

Beschaffung und Geometrie liegen **nicht mehr hier**, sondern im Nachbarrepo
[`site-context`](../../site-context) unter **Apache-2.0**:
`kontext.py` (Kontextmodell aus LoD2, DGM1, ALKIS), `holen.py` (Download von
den offenen NRW-Diensten), `geometrie.py` (Fläche, Ringorientierung,
Schwerpunkt, Streifenintegration, UTM32 → WGS84) und `belege.py` (SHA-256,
Lizenz).

Der Grund ist nicht Ordnungsliebe, sondern Lizenzlogik (DR-0003, DR-0015 15.5):
Die Beschaffung soll maximal barrierefrei verbreitet werden — sie ist der Teil,
den andere ohnehin liefern. Geschützt gehört das kuratierte Regelwerk mit seiner
Herkunftsführung, und das steckt in `recht.py` und den Kennzahlen. Eine
Flächenformel, die niemand nachrechnen kann, taugt ohnehin nicht als Grundlage
für einen Nachweis.

```bash
# einmalig, sauber:
pip install -e ../../site-context

# oder gar nichts tun — die Module finden das Schwesterrepo selbst,
# solange es neben stack-suite liegt (siehe _pfade.py)
```

Aufrufe der Beschaffung laufen ab jetzt über den Pfad:

```bash
python3 ../../site-context/holen.py --flurstueck <gemeinde>-<flur>-<nummer> --ziel projekt1
python3 ../../site-context/kontext.py --flurstueck grundstueck.geojson \
    --lod2 LoD2_*.gml --output kontext.json
```

## Die Fuge zur Nachweiskette

Eine Machbarkeitsstudie endet mit Zahlen. Weiter geht es erst, wenn ihr Ergebnis
in der Form vorliegt, die die Nachweiskette erwartet — als Randbedingungen der
Projekt-Config (`stack-spec/docs/05`). Genau dort bricht die Kette sonst: die
Studie sagt „GRZ 0,49", die Config verlangt `randbedingungen.bauhuelle` mit
Herkunftsstatus, einen Gebäudetyp-Parametersatz und die gesetzten
Erschließungsflächen.

```bash
python3 config.py kubatur.json --variante A \
    --kontext kontext.json --recht planungsrecht.yaml \
    --quellen quellen.json --output-dir uebergabe
```

Das schreibt drei Dateien und prüft sie:

* `bauhuelle.geojson` — die Kubatur in **echten Koordinaten** (EPSG:25832), je
  Baukörper mit Geschossen, Höhe und Geländehöhe. Lokale Koordinaten sind ein
  Rechenhilfsmittel; nach außen geht die Hülle prüfbar.
* `erschliessung.geojson` — Kerne, Treppenhäuser, Schachtzonen, sofern gesetzt.
* `projekt-config-fragment.yaml` — die Blöcke `projekt`, `standortkontext` und
  `randbedingungen`, geprüft gegen das Schema aus `stack-spec`. Zusätzlich wird
  die **geschriebene Datei zurückgelesen** und erneut geprüft: eine
  Flurstücksnummer, die YAML als Zahl liest, wäre sonst erst drei Schritte
  später aufgefallen.

Was fehlt, wird benannt statt verschwiegen: `modell_referenz` und `zuordnung`
entstehen erst, wenn ein IFC-Modell existiert (Phase 1 nach DR-0014 14.3 —
extern gezeichnet, hier per Hash gepinnt). Die Bauhülle verlässt das Tool als
`ungeprueft_abgeleitet`; den Status hebt der Bauvorlageberechtigte durch
Freigabe, nicht das Skript (DR-0015 15.2).

## Gebäudeklasse — die Größe, an der übergeben wird

Aus Geschosszahl und Geschosshöhe leitet das Tool die Fußbodenoberkante des
höchsten Aufenthaltsgeschosses ab und daraus die **Gebäudeklasse nach § 2 Abs. 3
BauO NRW**. Das ist keine Kubatur-Randbedingung, sondern die Größe, die über die
Eignung der Bausysteme entscheidet (`zulassung_anwendungsbereich` im
Katalog-Schema): ein System, das tragend nur bis GK4 zugelassen ist, fällt bei
GK5 aus — und das entscheidet sich in der Machbarkeitsstudie, nicht im Entwurf.

Solange Zahl und Größe der Nutzungseinheiten nicht feststehen, wird die
**strengere** Klasse angesetzt und die erreichbare daneben genannt. Mit
`nutzungseinheit_max_m2` in der Studie wird aus GK5 ein GK4, wenn jede
Nutzungseinheit höchstens 400 m² hat. Der Erdgeschossfußboden wird gleich der
Geländeoberfläche angenommen — bei Sockel oder Aufschüttung liegt der Wert zu
niedrig.

## Erschließung wird gesetzt, nicht hergeleitet

Kerne, Treppenhäuser und Schachtzonen kommen als eigene Eingabe
(`--erschliessung`), als GeoJSON in EPSG:25832 oder als JSON mit `ring_lokal`.
Das Tool prüft nur, ob ein Element vollständig in einem Baukörper liegt, und
rechnet seinen Anteil an der Geschossfläche — wo der Kern liegt, entscheidet die
Planung (DR-0015 15.2). Ist keine Erschließung hinterlegt, sagt die Ampel das:
ohne Treppenhaus ist die nutzbare Fläche zu hoch angesetzt.
