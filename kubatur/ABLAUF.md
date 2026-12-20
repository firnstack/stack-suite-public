# Ablauf einer echten Machbarkeitsstudie

Das Beispiel läuft in zwei Minuten. Bei einem realen Grundstück liegt die
Hälfte der Arbeit **vor** dem ersten Befehl. Diese Reihenfolge hat sich als die
sinnvolle erwiesen: erst klären, was gilt, dann rechnen — nicht umgekehrt.

Zeitangaben sind grobe Erfahrungswerte für das erste Grundstück; ab dem zweiten
halbiert sich fast alles außer den Behördenauskünften.

---

> **Wo gearbeitet wird:** in einem Projektordner im privaten Repo `projects`
> (ein Unterverzeichnis je Projekt, DR-0004 4.2) — nicht im Werkzeug-Repo. Alle
> Befehle unten laufen aus diesem Ordner heraus; die Skripte liegen in
> `stack-suite/kubatur`, die Beschaffung in `site-context`.

## Phase 0 · Was gilt hier überhaupt? (1–2 Tage, davon meist Wartezeit)

**Bevor irgendetwas gerechnet wird**, muss der Rechtsfall feststehen. Er
entscheidet, ob die Studie eine Prüfung gegen Festsetzungen ist oder eine
Argumentation über die Umgebung.

| Frage | Wo | Ergebnis |
|---|---|---|
| Flurstückskennzeichen, Fläche, Eigentümer | Grundbuch, Kaufunterlagen, TIM-online | Kennung fürs Projekt |
| Qualifizierter B-Plan vorhanden? | Bauamt, Ratsinformationssystem, kommunales Geoportal | **§ 30** oder **§ 34** — oder Außenbereich (§ 35), dann meist Ende |
| Liegt der Plan als **XPlanGML** vor? | dasselbe Geoportal | erspart das Nachzeichnen der Baugrenzen |
| **Wie groß werden die Nutzungseinheiten?** | eigenes Nutzungsprogramm, eine Überlegung von zehn Minuten | `nutzungseinheit_max_m2` in der Studie. Entscheidet zwischen **GK4 und GK5** und damit über Brandschutz und Systemeignung — ohne die Angabe setzt das Tool die strengere Klasse an |
| Baulasten eingetragen? | Baulastenverzeichnis der Bauaufsicht | kann die überbaubare Fläche zusätzlich einschränken |
| Altlasten, Kampfmittel, Denkmal | Fachämter | K.-o.-Kriterien, bevor man rechnet |
| Erschließung gesichert? | Tiefbauamt, Versorger | Voraussetzung nach § 30 Abs. 1 |

Jede eingehende Unterlage sofort registrieren — das ist später das
Anlagenverzeichnis der Voranfrage:

```bash
python3 ../../stack-suite/kubatur/unterlagen.py --hinzufuegen bplan-4711.pdf --titel "B-Plan Nr. 4711" \
  --typ bplan --stand 2019-05-14 --quelle "Stadt Köln, RIS" \
  --aussage "GRZ 0,35 · GFZ 0,9 · GH 11,5 m · Baugrenzen"
```

Grundbuch und Kaufunterlagen mit `--datenklasse K3` erfassen: Titel, Stand und
Hash kommen ins Register, die Datei selbst bleibt draußen.

## Phase 1 · Geodaten holen (1–2 Stunden, davon 20 Minuten Download)

Neu seit 12.09.2026: **die Kette beginnt bei der Adresse**, nicht bei einer
Flurstücksgeometrie, die jemand von Hand besorgt hat.

```bash
python3 ../../site-context/adresse.py "Domkloster 4, Köln" \
    --output projekt1/grundstueck.geojson
python3 ../../site-context/holen.py --flurstueck projekt1/grundstueck.geojson \
    --ziel projekt1 --umkreis 250 --boris --immobilienrichtwerte
```

Der erste Befehl löst die Adresse über die amtliche Gebäudereferenz auf und
sucht im Liegenschaftskataster das Flurstück, in dem der Punkt liegt — samt
Gemarkung, Flur, Nummer, Lagebezeichnung, tatsächlicher Nutzung und der
**amtlichen Fläche**. Der zweite lädt LoD2, DGM1, die ALKIS-Nachbarschaft und
mit `--boris` einmalig die landesweiten Bodenrichtwerte und mit
`--immobilienrichtwerte` die Immobilienrichtwerte — den Verkaufspreis je m²
Wohnfläche als Lagewert für ein Standardobjekt, für einen Neubau in der Regel
zu niedrig.

Damit sind zwei der drei Kennwerte amtlich belegt, die man sonst raten muss:
Boden (Bodenrichtwert) und Erlös (Immobilienrichtwert). Der dritte, die
**Baukosten**, kommt aus keiner Datei, sondern aus dem Verordnungstext selbst:
`normalherstellungskosten.py` führt die Kostenkennwerte der Anlage 4 ImmoWertV
(NHK 2010) und rechnet sie in den Kennwert um, den die Kalkulation braucht.

```bash
python3 normalherstellungskosten.py --liste
python3 normalherstellungskosten.py 4.2 --stufe 4 --wohnungsgroesse 75
```

Die NHK sind **nicht** dasselbe wie unser Feld `kg300_400_eur_je_m2_bgf`: sie
enthalten die Umsatzsteuer und die Baunebenkosten (KG 730/771) und stehen auf
dem Kostenstand 2010. Das Modul rechnet beides heraus und mit dem Baupreisindex
des Statistischen Bundesamtes auf den Stichtag hoch — jeder Schritt einzeln im
Ergebnis, damit die Zahl nachrechenbar bleibt. Was dabei eine Entscheidung
bleibt und keine Auskunft ist: die **Standardstufe**. Zwischen Stufe 3 und
Stufe 5 liegen je nach Gebäudeart 30 bis 90 Prozent — deshalb ist das Ergebnis
`platzhalter`, solange niemand die Stufe begründet hat.

Er rät nicht: passen mehrere Adressen, bricht er ab und listet sie. Findet er
gar keine, sagt er warum — die Straße gibt es in NRW, aber in einer anderen
Gemeinde; es gibt sie, aber nicht mit dieser Hausnummer; oder den Namen führt
die Gebäudereferenz nirgendwo. **Nur NRW**: außerhalb kennt das Werkzeug keine
einzige Adresse. Und er schreibt eine **K2-Datei** — konkrete Anschrift plus
Flurstückskennzeichen gehören ins private `projects`-Repo.

## Phase 1a · Was dabei sonst noch zu holen ist

Dateien in den Projektordner, Details im README von `site-context`: LoD2-Kachel, DGM1 als
**XYZ**, Flurstück als GeoJSON in **EPSG:25832** — dazu je nach Rechtsfall das
Baufenster (§ 30) oder die **Nachbar-Flurstücke** (§ 34).

**Das Baufenster ist der aufwendigste Handgriff.** Drei Wege, in dieser
Reihenfolge zu prüfen:

1. **XPlanGML** — der Plan liegt digital vor, die Baugrenzen sind darin als
   Geometrie enthalten. Sag Bescheid, wenn das so ist; der Import ist ein
   kleiner Zusatz und spart alles Weitere.
2. **Georeferenzieren** — Planzeichnung als PDF/Scan in QGIS über den
   Katasterhintergrund legen, an drei Passpunkten einpassen, Baugrenzen
   abdigitalisieren. Eine halbe bis eine Stunde.
3. **Konstruieren** — bei einfachen Plänen stehen die Baugrenzen als Maße im
   Plan (z. B. „5 m von der Straßenbegrenzungslinie"). Dann lässt sich das
   Fenster aus der Flurstücksgeometrie ableiten.

Ohne Baufenster läuft alles, aber die Prüfung erfolgt nur gegen die
Flurstücksgrenze — und die Studie überschätzt die Ausnutzbarkeit. Das Werkzeug
sagt das dann auch als gelben Befund.

## Phase 2 · Kontext bauen und **ansehen** (15 Minuten)

```bash
python3 ../../site-context/kontext.py --flurstueck grundstueck.geojson \
    --lod2 LoD2_32_355_5654_1_NW.gml \
    --dgm dgm1_32_355_5654_1_nw.xyz \
    --alkis-gebaeude alkis-gebaeude.geojson \
    --alkis-nutzung alkis-nutzung.geojson \
    --umkreis 250 --output kontext.json
```

Die Ausgabe nennt Grundstücksfläche, Zahl der Nachbargebäude und Höhenmedian.
**Drei Plausibilitätsprüfungen, die man wirklich machen muss:**

- Stimmt die Grundstücksfläche mit dem Grundbuchauszug überein? Weicht sie ab,
  ist die Geometrie falsch oder in der falschen Projektion.
- Passt die Zahl der Nachbargebäude zum Luftbild?
- Ist das Gelände plausibel (Höhen in m NHN, nicht 0)?

Erst wenn das stimmt, weiter.

**Im § 34 sind die Nachbar-Flurstücke der wichtigste Zusatz.** Erst mit ihnen
rechnet das Werkzeug GRZ und GFZ der näheren Umgebung je Grundstück statt sie
offenzulassen. Quelle ist das Liegenschaftskataster (ALKIS) über das
Geoportal der Kommune oder des Landes; notfalls lassen sich die Parzellen aus
dem Katasterhintergrund abdigitalisieren — für zehn bis zwanzig Grundstücke
eine knappe Stunde.

## Phase 3 · Rechtsrahmen erfassen (30–60 Minuten)

```bash
python3 ../../stack-suite/kubatur/recht.py --vorlage 30 --output planungsrecht.yaml   # oder 34
```

Die Vorlage ausfüllen — **jede Zeile aus dem Plan, nicht aus dem Gedächtnis**.
Was leer bleibt, erscheint später überall als „Platzhalter". Das ist Absicht:
eine Annahme, die als Festsetzung durchgeht, ist der teuerste Fehler in einer
Machbarkeitsstudie.

Besondere Sorgfalt beim **Höhenbezugspunkt**: GH, TH und FH werden von einem im
Plan definierten Punkt gemessen (oft Straßenmitte oder OK Gehweg). Ohne ihn
sind alle Höhenaussagen rechtlich wertlos, auch wenn sie genau aussehen.

Gegenlesen:

```bash
python3 ../../stack-suite/kubatur/recht.py --recht planungsrecht.yaml --kontext kontext.json
```

Im § 34 zeigt derselbe Aufruf die Umgebungskennwerte. Liegen die
Nachbar-Flurstücke vor, stehen dort GRZ und GFZ je Grundstück als Median und
Höchstwert: **der Höchstwert setzt den Rahmen, der Median ist das typische
Maß.** Ein Vorhaben zwischen beiden ist nicht unzulässig, aber begründungs-
bedürftig — das Werkzeug weist es als gelben Befund aus, und die Voranfrage
macht daraus eine Frage.

## Phase 4 · Varianten bauen (1–2 Stunden)

```bash
python3 ../../stack-suite/kubatur/oberflaeche.py --kontext kontext.json \
    --recht planungsrecht.yaml --output kubatur.html --deckgl inline
```

Wer ein Bild braucht — für ein Rendering, eine Visualisierung, ein
Gespräch —, exportiert dieselbe Geometrie als OBJ:

```bash
python3 ../../stack-suite/kubatur/export3d.py --kontext kontext.json \
    --studie kubatur.json --variante 0 --output modell.obj
```

Darin: Entwurf mit Dach, Bestand, Nachbarbebauung, Gelände und die
Grundstücksfläche, jeweils als eigene Gruppe mit eigenem Material. Die Achsen
stehen im Dateikopf und werden nicht stillschweigend gedreht — `--yup` für
Programme, die Y oben erwarten. Der Kopf nennt außerdem den Nullpunkt in UTM
und seine Höhe in NHN, damit sich jeder Punkt zurückrechnen lässt, und die
Datenklasse aus der `kontext.json`.

Nur den Kontext, ohne Entwurf — etwa für eine Energieberatung am Bestand:

```bash
python3 ../../site-context/obj.py --kontext kontext.json --output kontext.obj
```

Drei bis fünf Varianten, nicht zwanzig. Bewährt hat sich:

- **A — konservativ:** im Baufenster, unter allen Höchstwerten. Der Fall, der
  sicher genehmigungsfähig ist.
- **B — Zielvariante:** die wirtschaftlich interessante. Meist mit ein bis zwei
  roten Befunden, aus denen Befreiungsanträge werden.
- **C — Reizvariante:** bewusst darüber. Zeigt, wo die Grenze wirklich liegt,
  und liefert der Voranfrage die Frage „wie weit geht Ihre Bereitschaft?".

Beim Schieben auf die Ampel achten, aber nicht auf die Zahl fixieren — die
Vorschau ist Vorschau. Am Ende exportieren.

## Phase 5 · Verbindlich rechnen (5 Minuten)

```bash
python3 ../../stack-suite/kubatur/kennzahlen.py kubatur.json \
    --kontext kontext.json --recht planungsrecht.yaml --pruefe
```

Läuft das durch, decken sich Vorschau und Rechnung. Die Übergabe an die
Nachweiskette folgt in Phase 5a — sie ist der einzige Weg dorthin, es gibt
keinen zweiten Config-Erzeuger mehr.

## Phase 5a · An die Nachweiskette übergeben (10 Minuten)

Die Studie ist erst übergeben, wenn ihr Ergebnis im Format der Projekt-Config
vorliegt — nicht, wenn die Zahlen stimmen.

```bash
python3 ../../stack-suite/kubatur/config.py kubatur.json --variante A \
    --kontext kontext.json --recht planungsrecht.yaml \
    --quellen quellen.json --output-dir uebergabe
```

Die Gewerke-Schichtung gehört mit in die Übergabe — ohne sie weist die Studie
keine Systemabdeckung aus, und ein Materialpass daraus wäre als „zirkuläres
Gebäude" missverständlich:

```bash
python3 ../../stack-suite/kubatur/gewerke.py --vorlage > gewerke.yaml   # einmal ausfüllen
python3 ../../stack-suite/kubatur/config.py kubatur.json --variante A \
    --kontext kontext.json --recht planungsrecht.yaml \
    --gewerke gewerke.yaml --massenanteile gewerke-massenanteile.yaml \
    --output-dir uebergabe
```

| Prüfpunkt | Erwartet |
|---|---|
| Schema | „Schema ok: die Bloecke passen unveraendert in die Projekt-Config." |
| Systemabdeckung | zwei Zahlen, die massegewichtete mit ihrer Herkunft; bei Platzhaltern ein Vorbehalt |
| Gebäudeklasse | plausibel zur Geschosszahl — sie entscheidet über die Systemeignung |
| Erschließung | Kerne und Schachtzonen aufgeführt; fehlen sie, sagt der Lauf das |
| Platzhalter | im Kopf der YAML-Datei benannt, nicht nur im Terminal |

Was der Lauf **nicht** liefert: `modell_referenz` und `zuordnung`. Die entstehen
erst mit einem IFC-Modell. Bis dahin ist das Fragment genau das — ein Fragment,
und es sagt das selbst.

---

## Phase 5b · Mengengerüst rechnen (5 Minuten)

Erst wenn die Gewerke-Schichtung steht: die Hülle mit dem gewählten Bausystem
füllen und sehen, was an Bauteilen darin steckt.

```bash
python3 ../../stack-suite/kubatur/stueckliste.py kubatur.json --variante A \
    --kontext kontext.json --recht planungsrecht.yaml --gewerke gewerke.yaml
```

| Prüfpunkt | Erwartet |
|---|---|
| Kopfzeile | Systemabdeckung, Bausystem, Mengenregel mit Quellenangabe |
| Je Baukörper | Wände × Geschosse, Wandfläche, Stückzahl |
| Masse | eine Zahl **oder** die Ansage, dass sie im Katalog fehlt |
| Fragenliste | mindestens fünf Punkte — sie ist das eigentliche Ergebnis dieser Phase |

Die Zahl taugt für Materialbank und Δ-Rechnung, **nicht für eine Bestellung**.
Öffnungen sind nicht abgezogen, Innenwände und Decken fehlen, und die
Werkplanung (Verband, Randstücke, Verschnitt) gehört dem Hersteller.

## Phase 5c · Lohnt sich das? (20 Minuten, wenn die Kennwerte da sind)

Die Frage gehört **vor** den Notartermin, nicht danach. Gerechnet wird rückwärts:
vom erzielbaren Erlös über die Kosten zum maximal tragbaren Grundstückspreis.

```bash
# einmalig: amtliche Bodenrichtwerte holen (BORIS NRW, Open Data, ~220 MB)
#   https://www.opengeodata.nrw.de/produkte/infrastruktur_bauen_wohnen/boris/BRW/
python3 ../../site-context/bodenrichtwert.py --kontext kontext.json \
    --shape BRW_EPSG25832.shp --output bodenrichtwert.json

# Kennwerte einmal anlegen — und dann füllen, das ist die eigentliche Arbeit
python3 ../residualwert.py --vorlage > kalkulation.k2.json

python3 ../residualwert.py kennzahlen.json --variante B \
    --kalkulation kalkulation.k2.json --mengengeruest mengengeruest.json \
    --bodenrichtwert bodenrichtwert.json --spanne 0.10 --output residualwert.json
```

Was in dieser Phase wirklich Zeit kostet, ist nicht der Aufruf, sondern die
Herkunft der Kennwerte:

| Wert | Woher er kommen muss | Ohne ihn |
|---|---|---|
| Verkaufspreis je m² Wohnfläche | Gutachterausschuss, Kaufpreissammlung, vergleichbare Objekte | Erlös null, alles andere sinnlos |
| Faktor BGF → Wohnfläche | aus dem Grundriss, nicht aus der Faustformel | dito |
| Einheitspreise je Bauteil | Angebot des Herstellers | die gerechnete Menge bleibt ungenutzt |
| Kennwerte je Gewerk | BKI mit Fundstelle (Backlog #66) | das Gewerk zählt als 0 und fehlt in der Summe |
| Erwerbsnebenkosten | GrESt NRW 6,5 %, Notar/Grundbuch, ggf. Makler | Residuum zu hoch angesetzt |

Drei Dinge, die der Bericht von sich aus sagt und die man lesen muss:

* **Kalkulationstiefe** — welcher Anteil der Kosten durch echte Mengen unterlegt
  ist. Solange das einstellig ist, ist die Rechnung eine Pauschale mit einem
  Mengengerüst daneben.
* **Spanne** — ±10 % auf Erlös und Kosten. Ist sie breiter als das Ergebnis,
  ist das Ergebnis eine Richtung, keine Zahl.
* **Befund zum Bodenrichtwert** — liegt der Kaufpreis innerhalb der Spanne, ist
  die Frage nicht beantwortet. Dann fehlen Kennwerte, nicht Rechenschritte.

Preise sind **K2**: `kalkulation.k2.json` ist per `.gitignore` ausgeschlossen und
gehört in kein öffentliches Repo (DR-0012).

## Phase 6 · Voranfrage stellen (1 Stunde, dann Wartezeit)

```bash
python3 ../../stack-suite/kubatur/voranfrage.py kennzahlen.json --kontext kontext.json \
    --unterlagen unterlagen.json --variante B \
    --vorhaben "Neubau von … in demontierbarer, trocken gefügter Bauweise" \
    --antragsteller "…" --adresse "…" --output voranfrage.html
```

Der Fragenkatalog entsteht aus den Befunden. **Vor dem Versand durchgehen und
kürzen** — was Du selbst beantworten kannst, gehört nicht in die Anfrage; jede
überflüssige Frage kostet Wohlwollen. Die Datei ist eine Gesprächsgrundlage,
kein Formular: Ein Bauvorlageberechtigter reicht die Voranfrage ein, oder Du
nutzt sie für das Vorgespräch beim Bauamt.

Die Frage zur demontierbaren Bauweise steht bewusst im Katalog. Sie früh und
schriftlich zu stellen ist billiger als jede spätere Klärung.

## Phase 7 · Was diese Studie **nicht** beantwortet

Damit niemand sie für mehr hält, als sie ist:

- **Wirtschaftlichkeit.** Baukosten, Erlöse, Rendite, das Δ gegen die lineare
  Bauweise — das ist die Bewertungsseite (K2) und gehört nicht in diese
  Dateien. Die Studie liefert die Mengen, aus denen sie gerechnet wird.
- **Stellplätze und Erschließungskosten.** Der Schlüssel ist kommunal, die
  Kosten sind projektabhängig; beides geht über § 19 Abs. 4 in die GRZ II ein.
- **Verschattung, Belichtung, Schallschutz.** Bei Wohnnutzung oft
  entwurfsbestimmend, hier nicht enthalten.
- **Statik, Brandschutz, TGA-Grobkonzept.**
- **Nutzungsprogramm und Vermarktbarkeit.** Wie viele Wohnungen welcher Größe,
  und will die jemand.
- **Den Fachplanerblick.** Die Studie strukturiert die Vorprüfung; sie ersetzt
  keinen Architekten. Ihr Wert liegt darin, dass er nicht mit dem Sammeln von
  Randbedingungen anfangen muss.

## Reihenfolge in einem Satz

Rechtsfall klären → Unterlagen registrieren → Geodaten holen → Kontext prüfen →
Rechtsrahmen erfassen → Varianten bauen → verbindlich rechnen → übergeben →
Mengen rechnen → **lohnt sich das?** → Voranfrage — und alles, was dabei
ungeklärt bleibt, wird eine Frage statt einer Annahme.
