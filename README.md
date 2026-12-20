# stack-suite

**Sichtbarkeit:** privat bis zum ersten Release, dann öffentlich
**Lizenz:** **EUPL-1.2** (siehe LICENSE) — entschieden 18.08.2026, DR-0003
Nachtrag. `LICENSE` enthält den amtlichen Text der EU-Kommission.

**Bibliothekskompatibilität geprüft (18.08.2026):** IfcOpenShell steht unter
LGPL, Speckle unter Apache 2.0. LGPL v2.1 und v3 stehen im Anhang der EUPL
ausdrücklich auf der Liste der kompatiblen Lizenzen; Apache 2.0 ist permissiv
und lässt sich in ein EUPL-Werk einbinden. Backlog #56 damit erledigt.
*Hinweis für später:* Apache 2.0 steht **nicht** im EUPL-Kompatibilitätsanhang —
ein EUPL-Werk lässt sich also nicht nachträglich unter Apache stellen. Für
eigenen Code ist das unerheblich, weil ihr die Rechte haltet; bei fremden
EUPL-Beiträgen wäre es eine Einbahnstraße.

> ✅ **Umzug erledigt (20.08.2026):** Die Nachweisschicht (`nachweis/`) liegt
> jetzt in **`stack-spec`** unter Apache 2.0 — sie ist inhaltlich Schicht 1 und
> das Deliverable des Zukunft-Bau-Antrags. Der Konfigurator greift über
> `../../stack-spec/nachweis` darauf zu und setzt voraus, dass beide Repos als
> Geschwister im selben Verzeichnis liegen. **Funktionstest steht aus.**

Konstruktions-Suite auf Basis des offenen Standards in `stack-spec`.
Schützt vor SaaS-Ausbeutung — wer die Suite als Dienst anbietet, gibt
Verbesserungen zurück.

## Bestandteile und Bau-Reihenfolge

Die Reihenfolge folgt der Risikoliste des Gründungsdokuments (§7), nicht der
technischen Aufbaulogik — Beschluss in DR-0014 14.3.

| | Baustein | Zweck | Status |
|---|---|---|---|
| **1** | **Nachweisschicht** (jetzt `stack-spec/nachweis/`) | Materialpass-Erzeugung, Δ-Rechner, Zirkularitätsindex — auf bestehenden IFC-Modellen aus beliebigem CAD | **in Arbeit**, seit 20.08. in `stack-spec` |
| **2** | **Freigabe-Flow** | „CI-Pipeline des Bauens": Konsequenzen-Diff, Prüfbericht, visueller 3D-Diff, kein Merge bei Rot, Projekt-Timeline als Beweiskette | **teilweise** — `diff.py` vergleicht zwei Materialpass-Stände; 3D-Diff und Merge-Sperre offen |
| **3** | Regel-Engine | deterministische Prüfung gegen die Systemgrammatik (Raster, Kapazität, Toleranz, Demontage) — nie ein LLM | **teilweise** — `regeln/passung.py` prüft Bauteiltypen paarweise |
| **4** | Konfigurator / Solver | Filter mit geführter Variation, kein Generator (DR-0015 15.1) | **Prototyp** — `konfigurator/`, vorgezogen laut DR-0014 14.3 Nachtrag |
| **5** | Onboarding-Portal | Hersteller-Self-Service, erzeugt Bot-PRs gegen den Katalog (DR-0014 14.2) | Phase 2 |
| **–** | **Kubatur-Studie** (`kubatur/`) | Kontextmodell aus NRW-Geobasisdaten, Kubaturen testen, Entwurf einer Project-Config — Schritt 1 der Kette, vorgelagert | **Prototyp** seit 04.09.2026 |

**Warum die Nachweisschicht zuerst:** Risiko #1 ist „Die Bilanz-Wette platzt".
Was eine Bank prüfen will, ist der Materialpass mit belastbarer Restwertlogik
und eine nachvollziehbare Beweiskette — kein Konfigurator. Der Solver ist das
Beeindruckendste, der Materialpass mit Beweiskette das Existenzielle.

## `nachweis/` — umgezogen nach `stack-spec`

Die Nachweisschicht liegt seit 20.08.2026 in **`stack-spec/nachweis`** (Apache 2.0,
Schicht 1). Aufrufe, Mengenregel, Freigabe-Flow, Datenklassen-Grenze und die Liste
dessen, was v0 bewusst nicht leistet, sind dort dokumentiert.

**Warum der Umzug:** DR-0003 ordnet die Δ-Rechner-Logik von Anfang an Schicht 1 zu;
die Implementierung lag aber in der Suite. Da sie zugleich das Deliverable des
Zukunft-Bau-Antrags ist — mit der Zusage, dass es kein Lizenz-, Betriebs- oder
Vermarktungsmodell gibt — wäre die Schutzlizenz der Suite dort ein Widerspruch
gewesen.

Der Konfigurator unten nutzt die Rechenlogik weiterhin, jetzt über den Pfad
`../../stack-spec/nachweis`.

## `konfigurator/` — Prototyp

```bash
cd konfigurator
python3 varianten.py --katalog ../../catalog-community --output varianten.json
python3 oberflaeche.py varianten.json --output konfigurator.html
```

Eine Datei, im Browser zu öffnen. Links Parameter, Mitte die Wand in
**Rasterauflösung**, rechts die Konsequenzen — Bauteilzahl,
Zirkularitätsindex, Restwert, Rest im Raster. Darunter der
Variantenvergleich.

**Die Oberfläche rechnet nicht.** `varianten.py` erzeugt den Variantensatz
mit der vorhandenen Nachweisschicht; das HTML blättert nur darin. Damit
existiert die Mengenregel weiterhin genau einmal — Auflage 4 des Nachtrags
zu DR-0014 14.3. Und es ist die ehrliche Lesart von „Filter, kein
Generator": ein aufgezählter Parameterraum, kein Suchergebnis.

Die Mittelansicht zeigt bewusst die aufgelöste Rasterfüllung statt einer
grauen Wand. Bei einem Rastersystem ist genau das die Information — man
sieht, wie die Kubatur in Bauteile zerfällt und wo das Raster nicht aufgeht.

Kein 3D, kein IFC. Das ist der Projekt-Viewer und ein eigener Baustein.

## `kubatur/` — Prototyp

```bash
cd kubatur
python3 kontext.py --beispiel --output beispiel/kontext.json
cd beispiel && python3 ../oberflaeche.py --kontext kontext.json   # kubatur.html
```

Kontextmodell aus oeffentlichen Geobasisdaten (LoD2, DGM1, Flurstueck), Kubaturen
im Browser testen, Kennzahlen und Ampel, Export als `kubatur.json`. Verbindlich
gerechnet wird in `kennzahlen.py`; `--pruefe` stellt die Browser-Vorschau gegen
die Rechnung und bricht bei Abweichung ab. 3D über deck.gl (Apache-2.0), nicht
Eigenbau. Einordnung, Datenklassen und die Grenzen von v0: `kubatur/README.md`.

Steht ausserhalb der Bau-Reihenfolge oben, weil es der Kette **vorgelagert** ist:
es erzeugt Randbedingungen, keine Nachweise.

## Bezug

Standard und Datenformate: `stack-spec`. Entscheidungen: `org`-Repo,
insbesondere DR-0001 (MVP-Schnitt), DR-0003 (Lizenz), DR-0014
(Architektur/Datenfluss), DR-0015 (Planungsparadigma).
