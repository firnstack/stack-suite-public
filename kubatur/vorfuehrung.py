"""Der Vorführlauf am Dienst: der erfundene Musterweg statt einer Adresse.

Anlass (Gründer, 27.10.2026): Die Beispielrechnung am Domkloster verwirrt.
Die Hülle füllt das 9.678 m² große Domgrundstück und ist rot, und der
Bodenrichtwert der Altstadt drückt den Spielraum auf minus 29 Mio. €.
Gewünscht ist ein Beispiel zwischen Gelb und Grün, an dem man sieht, wie die
Eingaben das Ergebnis drehen. Eine andere echte Adresse scheidet aus: Dann
bekäme ein echter Eigentümer vor Publikum ein Urteil über sein Grundstück
(DR-0027 Abschnitt 2.3; Regel „Öffentliche Beispiele“).

Der Lauf belegt einen Ordner mit dem Demo-Datensatz aus `demo/` (#134) und
erfundenen Landesdaten (Bodenrichtwert, Überschwemmungs- und
Wasserschutzgebiet, Hochwasser, Lärm). Danach läuft dieselbe Kette wie bei
jeder Adresse: Sie findet alles „vorhanden“ und holt nichts. Drei Sicherungen
halten das:

1. Die Marke `vorfuehrung.json` im Ordner. Jede Neuberechnung dort, auch nach
   „Übernehmen“ aus der 3D-Seite, bleibt Vorführung und Beispielrechnung.
2. `machbarkeit.rechne` ruft im Vorführlauf keinen Schritt auf, der Daten
   holt (`HOLT`). Fehlt eine Datei, bricht der Lauf ab, statt an der
   Koordinate echte Landesdaten zu ziehen und mit erfundenen zu mischen.
3. `kennzeichne` stellt nach dem Muster jeden Eintrag der Annahmen auf
   `platzhalter` mit der Quelle „erfunden“. Ausgenommen ist nur, was der
   Besucher selbst gestellt hat. Ohne das hieße es „Flurstück festgesetzt,
   Liegenschaftskataster“ und „BORIS, Zone …“.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext.belege import ERFUNDENER_ORT

HIER = Path(__file__).resolve().parent
DEMO = HIER / "demo"
MARKE = "vorfuehrung.json"
KENNUNG = "vorfuehrung-musterweg"
ADRESSE = "Musterweg 8, Beispielstadt (erfunden)"
QUELLE = "erfunden (Demo-Datensatz Musterweg)"
UEBERSPRUNGEN = "Vorführlauf — es rechnen nur der Datensatz und die erfundenen Kennwerte"
HINWEIS = ("Vorführlauf: Grundstück, Nachbarn, Bebauungsplan und Landesdaten sind "
           "erfunden (Demo-Datensatz Musterweg). Kein reales Grundstück.")

# Schritte der Kette, die Daten von außen holen oder an der Koordinate in
# Landesdaten nachsehen. Im Vorführlauf läuft keiner davon.
HOLT = ("1 ", "2 ", "3 ", "3b", "3c", "3d", "3e", "3f", "7 ", "7b", "7c", "7d")

_PUNKT = {"utm32_e": ERFUNDENER_ORT[0], "utm32_n": ERFUNDENER_ORT[1], "crs": "EPSG:25832"}
_HERAUSGEBER = "niemand — erfunden für den Demo-Datensatz Musterweg"

# Bodenrichtwert, erfunden: so gewählt, dass die Variante „Ergänzung“ mit
# den erfundenen Kennwerten knapp trägt (Spielraum im Ansatz positiv, in der
# ungünstigen Spanne negativ). Dann dreht eine Änderung am Baukörper oder am
# Regler die Antwort sichtbar. Block 71 hält das fest.
BRW_EUR_JE_M2 = 270.0

LANDESDATEN = {
    "bodenrichtwert.json": {
        "format": "firn-bodenrichtwert", "version": "0.1", "datenklasse": "K1",
        "erfunden": True, "erzeugt_am": "2026-10-27",
        "punkt": {"ostwert": _PUNKT["utm32_e"], "nordwert": _PUNKT["utm32_n"],
                  "crs": "EPSG:25832", "herleitung": "erfunden"},
        "brw_eur_je_m2": BRW_EUR_JE_M2, "stichtag": "2026-01-01", "zone": "0815",
        "zonenlage": "Am Musterweg (erfunden)", "entwicklungszustand": "B",
        "beitragszustand": "1", "nutzungsart": "WA", "geschossflaechenzahl": 1.0,
        "geschosszahl": "II-III", "ortsteil": "Beispielstadt", "gemeinde": "Beispielstadt",
        "gutachterausschuss": _HERAUSGEBER, "herkunft": "platzhalter",
        "zonenwahl": "erfunden", "quelle": {"art": "erfunden"},
        "lizenz": "keine — die Daten sind erfunden",
    },
    "ueberschwemmungsgebiet.json": {
        "format": "firn-ueberschwemmungsgebiet", "version": "0.1", "datenklasse": "K1",
        "erfunden": True, "punkt": _PUNKT, "bebaubarkeit": "gruen", "bauverbot": False,
        "treffer": [], "befunde": [], "geprueft": ["erfundene Ebene (Demo)"],
        "nicht_geprueft": {},
        "quelle": {"art": "erfunden", "belege": {}, "nur_im_dienst": [],
                   "herausgeber": _HERAUSGEBER, "abgefragt_am": "2026-10-27"},
        "herkunft": "platzhalter",
    },
    "wasserschutzgebiet.json": {
        "format": "firn-wasserschutzgebiet", "version": "0.1", "datenklasse": "K1",
        "erfunden": True, "punkt": _PUNKT, "bebaubarkeit": "gruen", "bauverbot": False,
        "treffer": [], "befunde": [], "geprueft": ["erfundene Ebene (Demo)"],
        "geprueft_wie": "keine Landesdaten (der Befund ist erfunden)",
        "quelle": {"art": "erfunden", "belege": {}, "herausgeber": _HERAUSGEBER,
                   "abgefragt_am": "2026-10-27"},
        "herkunft": "platzhalter",
    },
    "hochwassergefahr.json": {
        "format": "firn-hochwassergefahr", "version": "0.1", "datenklasse": "K1",
        "erfunden": True, "punkt": _PUNKT, "lage": "gruen", "szenarien": {},
        "befunde": [], "schutz_geprueft": False, "im_ueberschwemmungsgebiet": False,
        "geprueft": ["erfundene Ebene (Demo)"],
        "quelle": {"art": "erfunden", "belege": {}, "herausgeber": _HERAUSGEBER},
        "herkunft": "platzhalter",
    },
    "umgebungslaerm.json": {
        "format": "firn-umgebungslaerm", "version": "0.1", "datenklasse": "K1",
        "erfunden": True, "punkt": _PUNKT, "bebaubarkeit": "gruen", "bauverbot": False,
        "treffer": [], "befunde": [], "folgen": [], "geprueft": [],
        "quelle": {"art": "erfunden", "warum": "erfunden — keine Lärmkarte gelesen"},
        "herkunft": "platzhalter", "weg": "erfunden", "quelle_name": _HERAUSGEBER,
        "lizenz": "keine — die Daten sind erfunden",
    },
}


def ist_vorfuehrung(ordner: Path) -> bool:
    return (Path(ordner) / MARKE).exists()


def lege_an(ordner: Path) -> Path:
    """Belegt `ordner` mit dem Demo-Datensatz und den erfundenen Landesdaten.

    Ein vorhandener Ordner wird geleert: Ein Vorführlauf beginnt immer beim
    Datensatz und nie bei dem, was ein früherer Besucher gestellt hat.
    """
    ordner = Path(ordner)
    if ordner.exists():
        # Geleert wird nur ein früherer Vorführlauf oder ein leerer Ordner —
        # nie ein Lauf, der zufällig so heißt.
        if any(ordner.iterdir()) and not ist_vorfuehrung(ordner):
            raise SystemExit(f"{ordner} ist kein Vorführlauf und wird nicht geleert.")
        shutil.rmtree(ordner)
    ordner.mkdir(parents=True)
    kontext = json.loads((DEMO / "kontext.json").read_text())
    shutil.copy(DEMO / "kontext.json", ordner / "kontext.json")
    shutil.copy(DEMO / "planungsrecht.yaml", ordner / "planungsrecht.yaml")
    g = kontext["grundstueck"]
    grund = {
        "type": "FeatureCollection", "datenklasse": "K1", "erfunden": True,
        "hinweis": HINWEIS,
        "adresse": {"eingabe": ADRESSE, "amtlich": ADRESSE, "herkunft": "platzhalter"},
        "flurstueck": {"kennung": g["kennung"], "flaeche_amtlich_m2": g["flaeche_m2"]},
        "features": [{"type": "Feature", "properties": {"erfunden": True},
                      "geometry": {"type": "Polygon", "coordinates": [g["umring"]]}}]
        if g.get("umring") else [],
    }
    (ordner / "grundstueck.geojson").write_text(json.dumps(grund, ensure_ascii=False, indent=1))
    # Die Varianten des Datensatzes als Ausgangslage; machbarkeit erkennt sie
    # an `erzeugt_von` und nennt sie erfunden, nicht selbst gestellt.
    studie = json.loads((DEMO / "studie.json").read_text())
    (ordner / "kubatur.json").write_text(json.dumps(studie, ensure_ascii=False, indent=1))
    for name, inhalt in LANDESDATEN.items():
        (ordner / name).write_text(json.dumps(inhalt, ensure_ascii=False, indent=1))
    (ordner / MARKE).write_text(json.dumps(
        {"format": "firn-vorfuehrung", "hinweis": HINWEIS,
         "datensatz": "demo/ (#134)"}, ensure_ascii=False, indent=1))
    return ordner


def kennzeichne(satz, ausgenommen: set[str]) -> None:
    """Jeder Eintrag aus dem erfundenen Datensatz heißt erfunden.

    Nach dem Muster, nicht nach einer Liste von Namen: Ein Eintrag, der
    später dazukommt, ist ohne weitere Arbeit mit erfasst. Ausgenommen ist,
    was der Besucher selbst gestellt hat; das ist seine Entscheidung und
    nicht erfunden.
    """
    import annahmen as A
    for a in satz:
        if a.name in ausgenommen:
            continue
        if a.herkunft in A.BELEGT:
            a.herkunft = "platzhalter"
        # Auch die Begruendung: Bei den Planwerten ist sie das rohe
        # Herkunftswort der Plan-Datei, und „festgesetzt" neben einem
        # erfundenen Wert stand am 27.10.2026 so am Dienst.
        if (a.begruendung or "").split(" ", 1)[0].rstrip(",:;—") in A.BELEGT:
            a.begruendung = f"erfunden — im Datensatz als „{a.begruendung}“ geführt"
        if a.quelle:
            a.quelle = QUELLE
        # Was am Dienst fehlt, fehlt einer Vorfuehrung nicht.
        a.betreiber_muss = ""
