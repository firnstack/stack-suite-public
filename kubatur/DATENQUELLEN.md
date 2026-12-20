# Datenquellen des Machbarkeits-Werkzeugs

Welche amtlichen Bestände die Kette trägt, in welcher Reihenfolge sie
hinzugekommen sind und was noch fehlt. Bis zum 27.09.2026 stand dieser Plan
nur im Gesprächsverlauf — eine Roadmap, die nur ein Chat kennt, ist beim
nächsten Kontextverlust weg.

Alles unten ist K1: offene Daten des Landes NRW unter der Datenlizenz
Deutschland Zero 2.0 oder Bundesrecht. Geladen wird mit
`site-context/holen.py`, der Stand steht im Manifest neben den Daten
(`holen.py --pruefe-stand`).

## Welle 1 — die Kette bis zum tragbaren Grundstückspreis

Die Frage: *Was kann dieses Grundstück kosten, damit sich das Vorhaben
trägt?* Jede Quelle hier beantwortet einen Teil der Residualwertrechnung.

| Bestand | Was er trägt | Stand |
|---|---|---|
| ALKIS (Flurstück, Gebäude, Nutzung), WFS | Grundstücksumring, amtliche Fläche, Nachbarbebauung | läuft |
| 3D-Gebäudemodell LoD2 | Maß der näheren Umgebung (§ 34) | läuft |
| DGM1 | Geländehöhe, Bezugspunkt | läuft |
| BORIS Bodenrichtwerte | Vergleichsmaßstab der Bodenseite | läuft, `festgesetzt` |
| Bauleitpläne (GeoPackage, landesweit) | macht aus „wahrscheinlich § 34" eine Auskunft | läuft |
| Immobilienrichtwerte | Erlösseite, Standardobjekt aus der Kaufpreissammlung | läuft |
| Grundstücksmarktdaten (CSV, landesweit) | Erlösseite Neubau **und** Ertragsseite (Liegenschaftszinssatz, Miete, Bewirtschaftung, Restnutzungsdauer) | läuft |
| NHK 2010, Anlage 4 ImmoWertV | Kostenseite als Modellwert | eingebaut (Tabelle im Code) |
| Baupreisindex, Destatis 61261-0002 | Fortschreibung der NHK auf den Stichtag | eingebaut, führt seinen Stand selbst |

Nicht als Datenquelle, aber zur Welle gehörend und erledigt: die
Kennwerte-Eingabe im Browser (`kennwerte.py`), die Arbeitsliste „Nächste
Schritte der Prüfung" und der Druckstil der Auskunft.

**Eingebaute Bestände** sind Tabellen im Code, keine Dateien. Sie tauchen im
Manifest nicht auf und altern deshalb unbemerkt; `normalherstellungskosten.py
--stand` nennt ihren Stand, und ab einem Jahr ohne Nachführung sagt die
Auskunft es selbst.

## Welle 2 — die Standortfaktoren

Die Frage: *Was spricht an diesem Ort gegen das Vorhaben, unabhängig von der
Rechnung?* Nichts davon ist gebaut.

| Bestand | Warum | Stand |
|---|---|---|
| Überschwemmungsgebiete NRW | § 78 WHG — das Verbot steht im Gesetz | **läuft**, Schritt 3c, im Betrieb gegen den Dienst verifiziert |
| Trinkwasser- und Heilquellenschutzgebiete NRW | §§ 51, 52 WHG — das Verbot steht in der Verordnung | **läuft**, Schritt 3d, **Lizenz offen** (siehe unten) |
| Geologie, Baugrund, Altlasten | die Position mit der größten Spannweite in KG 100/200 | **kein offener Bestand** — stattdessen Arbeitsliste geschärft (siehe unten) |
| Hochwassergefahren- und -risikokarten (HWRM-RL) | Tiefe und Häufigkeit, wo kein Gebiet festgesetzt ist; beantwortet § 78b WHG konkret | **läuft**, Schritt 3e. Zero 2.0. Attribute nachgesehen (siehe unten) |
| Umgebungslärm | Schallschutz treibt die Fassadenkosten und begrenzt Grundrisse | **läuft**, Schritt 3f — Datei in 32 Kreisen, Dienst in den Ballungsräumen (siehe unten) |
| Energieatlas (Solarpotenzial, Fernwärme) | Erfüllung des GModG (bis Juli 2026 GEG) und Betriebskosten | offen |
| ÖKOBAUDAT + BBSR-Nutzungsdauern | Umweltwirkungen je Material — die Brücke zur Materialbank | offen, braucht erst ein Mengengerüst |

### Baugrund und Altlasten — warum hier nichts gebaut wurde

Geprüft am 03.10.2026. Was NRW offen führt und was nicht:

| | offen? |
|---|---|
| Bohrungen in NRW (GeoPackage, 50 MB) | ja |
| Bodenkarte BK 50 | ja, aber 1:50.000 — 1 mm = 50 m |
| Ingenieurgeologische Karte 1:25.000 | nur **gescannt**, nur Ballungsräume; die digitale Fassung kostet |
| **Altlastenkataster** (§ 8 LBodSchG NRW) | **nein** — Untere Bodenschutzbehörde, Auskunft auf Antrag |
| **Kampfmittel** | **nein** — Kampfmittelbeseitigungsdienst der Bezirksregierung |

Genau die beiden Posten, die KG 100/200 kippen lassen, sind nicht offen. Und
eine Bohrung 200 m weiter sagt, was dort im Untergrund liegt — nicht, was der
Aushub hier kostet. Sie hebt **keine** Eingangsgröße von `platzhalter` auf
`belegt`; die Abdeckung bewegt sich nicht. Aus Bohrungen eine Kostenzahl
abzuleiten wäre derselbe Fehler, den das Werkzeug sonst vermeidet.

Stattdessen wurde der Schritt in der Arbeitsliste geschärft — er schickte an
die falsche Behörde („Altlastenkataster und Kampfmittelauskunft der
Gemeinde"). Jetzt stehen vier Stellen mit Rechtsgrundlage da, und der Satz,
der dazugehört: für keinen dieser Punkte gibt es einen offenen Datensatz,
deshalb bleibt KG 100/200 ein Platzhalter, bis jemand gefragt hat.

### Hochwassergefahrenkarten — „geschützt" ist nicht „überflutet"

Die Abgabe führt je Szenario eine Datei mit zwei Attributfeldern:

```
szenario    „mittlere Wahrscheinlichkeit" | „niedrige Wahrscheinlichkeit"
ueberflutu  „ueberflutet (blau)"          | „geschuetzt (gelb)"
```

`geschuetzt (gelb)` heißt: die Fläche **wäre** überflutet, eine technische
Hochwasserschutzanlage verhindert es. Bei HQ100 tragen **31.701 von 41.630
Flächen** diesen Wert — drei Viertel. Das ist keine Randgröße, das ist der
Regelfall am Rhein, an der Lippe und überall hinter einem Deich.

Bis zum 04.10.2026 las das Modul dieses Feld nicht. Es ordnete jede Fläche
ihrer Datei zu und jede Datei einer Ebene — und meldete damit für drei Viertel
der HQ100-Flächen „liegt im überfluteten Gebiet" samt § 78b. Genau an der
Stelle falsch, an der dieser Schritt seinen einzigen eigenen Wert hat: der
Unterschied zwischen *liegt tief* und *hängt an einem Bauwerk* ist die
Auskunft, die man sonst nirgends bekommt — und der Grund, warum die
Düsseldorfer Altstadt in keinem festgesetzten Überschwemmungsgebiet liegt.

Gefunden hat das der Landesdurchgang (`pruefe_landesweit.py`), beim ersten
Einsatz. Nicht `pruefe.py`: dessen Vorlagen trugen dieselbe Annahme wie der
Code.

### Umgebungslärm — was die Karten nicht hergeben

Die Zeile oben sagte: „Schallschutz treibt die Fassadenkosten." Das stimmt.
Nur lässt sich diese Kostenkette aus den offenen Daten **nicht rechnen**, und
das ist der eigentliche Befund dieser Recherche.

Die Kette wäre: Außenlärmpegel → Lärmpegelbereich nach DIN 4109-1 → erforder-
liches Schalldämm-Maß der Außenbauteile → Preis je Quadratmeter Fassade. Sie
bricht gleich am ersten Glied. Die DIN 4109-2 rechnet mit dem **Beurteilungs-
pegel tags**; die Umgebungslärmkartierung veröffentlicht **LDEN und LNight** —
einen gewichteten 24-Stunden-Index und einen Nachtindex. Einen Tageswert gibt
es in diesen Karten nicht. Dazu kommen: Bezugshöhe 4 m über Gelände statt
Geschosshöhe, das Rechenverfahren der Umgebungslärmrichtlinie statt RLS-19 und
DIN 18005, und außerhalb der Ballungsräume nur Hauptverkehrsstraßen ab rund
8.200 Fahrzeugen am Tag. Wer aus LDEN einen Lärmpegelbereich macht, bemisst
eine Fassade mit einer Zahl, die etwas anderes misst.

Was bleibt, ist trotzdem Geld wert: **laut oder leise, und woher.** Das
entscheidet, ob ein schalltechnisches Gutachten in die Kostenplanung gehört,
bevor jemand eines bezahlt hat — und ob der Grundriss von vornherein
Schlafräume auf die lärmabgewandte Seite legen muss. Gemessen wird deshalb an
Schwellen, die **auf LDEN und LNight selbst definiert sind**: den WHO-
Empfehlungen von 2018 (Straße 53/45, Schiene 54/44, Flug 45/40 dB; für
Industrielärm gibt die WHO keine ab), dem Auslösekriterium 65/55 der
Lärmaktionsplanung und der Schwelle 70/60, ab der Minderungsmaßnahmen zu
entwickeln sind.

Lärm ist das erste Kriterium dieser Reihe ohne Bauverbot. `bauverbot` bleibt
`False`, auch bei 75 dB — die Ampel steht dann auf gelb, und ab 70/60 wird die
Frage nach gesunden Wohnverhältnissen (§ 1 Abs. 6 Nr. 1 BauGB, im unbeplanten
Innenbereich § 34 Abs. 1 BauGB) benannt, nicht beantwortet.

**Zwei Wege, und der Ort entscheidet.** Der Landesbestand führt 32 Kreise und
eine kreisfreie Stadt. Die anderen 21 fehlen — Düsseldorf, Köln, Dortmund,
Essen und die übrigen Ballungsräume, die nach § 47c BImSchG selbst kartieren.
Der Kartendienst führt sie mit; er trägt außerdem Industrie- und Fluglärm, den
es laut Richtlinie 2002/49/EG außerhalb der Ballungsräume gar nicht gibt.

Also entscheidet der amtliche Gemeindeschlüssel, den Schritt 1 ohnehin
ermittelt: Liegt der Punkt in einem Kreis des Bestandes, antwortet die Datei
mit Herkunft `festgesetzt` und SHA-256. Sonst der Dienst mit `abgeleitet`.
Welcher Weg es war und warum, steht in der Auskunft.

Beide Antwortformen sind nachgesehen, nicht vermutet. Der Dienst schickt eine
ESRI-Rasterauskunft mit Klassennummer und Pixelwert; „NoData" ist dort der
Normalfall und „Klasse 0" kein Treffer. Die Datei führt ein Feld `category`
mit Werten wie `Lden6064`, das Index und beide Klassengrenzen selbst trägt.

Lizenz: Datenlizenz Deutschland – Namensnennung – 2.0 (Land NRW), so im
Dienst angegeben. Anders als bei den Wasserschutzgebieten keine offene Frage.
Die Archive gehören trotzdem nicht zu den Beständen, die automatisch auf einen
Dienst wandern: 361 MB Straßen-Tagpegel und 275 MB Nachtpegel sind keine
Beilage.

### Überschwemmungsgebiete — was beim Bauen anders war als gedacht

Die Zeile oben sagte „Shapefile, rund 98 MB, § 78 WHG: grundsätzlich keine
Bebauung". Drei Dinge daran waren zu grob:

**Es ist nicht ein Datensatz, sondern sechs Ebenen mit drei Rechtsfolgen.**
Festgesetzt (§ 76 Abs. 2 WHG, mindestens HQ100) und vorläufig gesichert
(§ 76 Abs. 3) tragen dasselbe Verbot — § 78 Abs. 8 stellt sie gleich. Ermittelt
trägt keines; dort greifen § 78b Abs. 1 Nr. 2 WHG (angepasste Bauweise) und
§ 78 Abs. 3 (Abwägung). Rückhalteflächen (§ 77) und überflutete Gebiete sind
Kontext. Die preußische Aufnahme wird nicht ausgewertet: eine historische
Kartierung ohne Rechtsfolge, und ein Befund, der keiner ist, richtet mehr
Schaden an als eine Leerstelle.

**„Grundsätzlich keine Bebauung" ist zu stark.** § 78 Abs. 4 untersagt die
Errichtung, aber Abs. 5 lässt die Genehmigung im Einzelfall zu, wenn die
Hochwasserrückhaltung nicht beeinträchtigt wird und hochwasserangepasst gebaut
wird. Entschieden wird das von der Unteren Wasserbehörde. Deshalb bleibt die
Zahl stehen und der Befund tritt davor — dieselbe Linie wie bei der
Ausreißerregel: das Werkzeug benennt, es entscheidet nicht.

**Die ermittelte Fläche kann größer sein als die festgesetzte.** Am Rhein bei
Köln führt der Datensatz „Rhein HQ200 (ermittelt durch StEB Köln); Stand 2020"
— das Land setzt HQ100 fest. Ermittelt heißt also nicht „noch nicht so weit",
sondern „jemand hat gerechnet, möglicherweise weiter".

Zwei Wege, wie bei BORIS: `--ordner` liest die Dateien (hashbar, `festgesetzt`,
ohne Netz, und ohne Spur beim Land darüber, nach welchem Grundstück gefragt
wurde — dasselbe Argument wie beim ALKIS-Cache) und `--wms` fragt den Dienst
(`abgeleitet`, tagesaktuell).

**Am echten Bestand nachgesehen (27.09.2026):**

| Datei | Sätze | Felder |
|---|---|---|
| `festgesetzte_Ueberschwemmungsgebiete` | 761 | GEWKZ NAME UESG_PDF DATUM BR |
| `vorlaeufig_gesicherte_Ueberschwemmungsgebiete` | 126 | GEWKZ NAME BR |
| `ermittelte_Ueberschwemmungsgebiete` | 7 | GEWKZ NAME DATUM BR |
| `Ueberschwemmungsgebiete_preussische_Aufnahme` | — | nicht ausgewertet |

Zwei Dinge, die erst der echte Bestand gezeigt hat:

**Die Ebenen führen nicht dieselben Felder.** Eine vorläufige Sicherung hat
weder Verordnung noch Datum — sie ist keine. Ein Modul, das `UESG_PDF` überall
erwartet, meldet dort eine Lücke, wo eine Rechtslage steht.

**Rückhalteflächen und überflutete Gebiete liegen nicht im Archiv**, nur im
Kartendienst. Das ist keine Lücke im Bestand des Anwenders, sondern eine im
Bestand des Landes, und die Auskunft sagt das getrennt: „nur über `--wms`
erreichbar" statt „nicht geprüft".

**Gegenprobe:** `pruefe_dienste.py` fragt denselben Punkt über Datei *und*
Dienst ab und vergleicht. Weichen sie ab, ist entweder der Leser falsch oder
der Bestand alt — beides will man wissen, bevor jemand eine Auskunft darauf
stellt. Probepunkt `356900,5643800` (Rhein, linksrheinisch in Köln,
Verordnung Amt_11_2015_Rhein.pdf).

### Wasserschutzgebiete — gebaut, aber mit offener Lizenz

`Wasserschutzgebiete-NRW_EPSG25832_Shape.zip`, 15 MB, EPSG:25832. Vier Ebenen:
Trinkwasser und Heilquellen, je festgesetzt und geplant.

Anders als beim Hochwasser steht das Verbot **nicht im Gesetz**. § 52 WHG
erlaubt der Schutzgebietsverordnung nur, Handlungen zu verbieten; was genau,
steht in der Urkunde, und jedes Gebiet hat seine eigene. Der Befund nennt
deshalb die Verordnung — Datum und erlassende Behörde stehen im Datensatz.
Das ist die Auskunft; alles andere wäre eine Behauptung über einen Text, den
das Werkzeug nicht gelesen hat.

| Zone | | |
|---|---|---|
| I | Fassungsbereich | rot |
| II | engere Schutzzone (50-Tage-Linie) | rot |
| III, III A/B/C | weitere Schutzzone | gelb |
| IV | quantitative Zone bei Heilquellen | gelb |

Die zuständige Stelle steht als amtlicher Schlüssel da: `BR<n>` ist die
Bezirksregierung mit dem Regierungsbezirksschlüssel `05<n>` (1 Düsseldorf,
3 Köln, 5 Münster, 7 Detmold, 9 Arnsberg — am Dienst belegt, nicht
hergeleitet), `KR<nnn>` ein Kreis mit dem Kreisschlüssel `05<nnn>` und damit
die Untere Wasserbehörde. Nicht jedes Gebiet liegt bei einer
Bezirksregierung.

> **OFFEN — Lizenz (zurückgestellt am 03.10.2026).** Der Datensatz nennt
> keine Lizenz, weder in der Metadatei noch im Verzeichnis, und die
> Nutzungsbedingungen des Kartendienstes sagen: *„Kommerzielle Verwendungen
> sind kostenpflichtig und erfordern die Genehmigung des Herausgebers."* Zum
> Vergleich: die Überschwemmungsgebiete stehen ausdrücklich unter
> *Datenlizenz Deutschland – Zero – 2.0*.
>
> Bewusst zurückgestellt: zum Entwickeln und Testen gebraucht, vor dem
> Ausliefern zu klären. Bis dahin steht der Bestand in
> `NUR_AUF_ANFORDERUNG` und **nicht** in `LANDESWEITE_BESTAENDE` — er wandert
> also nicht über `holen.py --fehlende` automatisch auf einen öffentlich
> erreichbaren Dienst, sondern nur mit
> `hochladen.sh --wasserschutzgebiete`. Der Vorbehalt steht in jeder
> Auskunft, nicht nur hier.
>
> Zu klären beim LANUK (Landesamt für Natur, Umwelt und Verbraucherschutz
> NRW): unter welcher Lizenz steht die Shapefile-Abgabe über
> opengeodata.nrw.de, und gilt die Beschränkung des Kartendienstes auch für
> sie?

### Reihenfolge innerhalb von Welle 2

**Erst die K.-o.-Kriterien, dann die Bewertung.** Ein Werkzeug, das einen
tragbaren Grundstückspreis ausrechnet und nicht fragt, ob am Ort überhaupt
gebaut werden darf, rechnet unter Umständen den Preis für etwas, das nicht
gebaut werden kann.

**ÖKOBAUDAT braucht ein Mengengerüst.** Umweltwirkungen je Kilogramm ergeben
ohne Massen nichts. Heute steht dort ein Rechteck und eine BGF;
`kennwerte_je_gewerk` ist in der Regel unbekannt. ÖKOBAUDAT vorzuziehen hieße,
eine CO₂e-Zahl auf dieselbe Grundlage zu stellen, auf der schon der
Grundstückspreis wackelt — derselbe Fehler in einer anderen Einheit.

## Was bewusst nicht dazugehört

* **ALKIS wird nicht landesweit vorgehalten**, sondern je Anfrage abgefragt.
  Ein Gebietscache über Flurstücksgrenzen wäre eine dauerhafte Aufzeichnung
  darüber, wer nach welchem Grundstück gefragt hat (offene Auflage aus dem
  DR-Kandidaten zur öffentlichen Fassung).
* **Keine Zeitachse.** Die Residualwertrechnung stellt Erlös und Kosten
  desselben Stichtags gegenüber. Bei mehrjähriger Projektdauer ist das die
  größte Ungenauigkeit der ganzen Kette — größer als jeder einzelne Kennwert.
