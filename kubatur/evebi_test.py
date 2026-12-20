"""EVEBI-Importtest (#199 b): zwei Testdateien an einem erfundenen Haus.

Hintergrund (Beleg vom 15.11.2026, Chat 01 am 16.11.2026): Beim Import des
Bestandsexports in eine Energieberater-Software kamen nur die Räume an; alle
Flächen hatten die Maße 0 und standen auf Ost. Vermutet, nicht geprüft: Die
Software liest `RectangularGeometry` und nicht `PlanarGeometry`. Bevor am
gbXML weitergebaut wird, liest der Gründer zwei kleine Dateien ein und meldet
je Punkt zurück:

* **Datei A** — der heutige Export, dazu je Fläche `RectangularGeometry`
  (Azimut, Neigung, Breite, Höhe; bei Dreiecken flächengleich).
* **Datei B** — wie A, dazu eine `Zone` mit Bezug auf den Raum und Adresse
  samt Postleitzahl.

Das Haus ist **erfunden** (ein Quader mit Satteldach), die Adresse ist das
zugelassene öffentliche Beispiel Domkloster 4, 50667 Köln. Koordinaten
schreibt die Datei nicht: ein erfundenes Haus bekommt keine reale Lage
(DR-0027 Nachtrag 27.10.2026 Ziff. 2); Adresse und Postleitzahl genügen für
den Test. Seit #199 Punkt 1 (16.11.2026) schreibt der Export selbst
`RectangularGeometry`; Datei A ist seitdem der Export, wie er ist.

    python3 evebi_test.py            # schreibt evebi-test/ neu
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

import bestand_export as BX
from sitecontext import belege as BL

HIER = Path(__file__).resolve().parent
ZIEL = HIER / "evebi-test"

WARNUNG = ("ERFUNDENES TESTOBJEKT — kein echtes Gebäude, nur für den Importtest (#199); "
           "Adresse ist das öffentliche Beispiel Domkloster 4, 50667 Köln")
STRASSE = "Domkloster 4"
PLZ = "50667"
ORT = "Köln"

# Das Haus: 10 × 8 m, Traufe 6,0 m, Satteldach 35°, First in Ost-West-Richtung.
BREITE, TIEFE, TRAUFE, NEIGUNG = 10.0, 8.0, 6.0, 35.0
FIRST = TRAUFE + TIEFE / 2 * math.tan(math.radians(NEIGUNG))


def kontext_testobjekt() -> dict:
    """Ein Kontext mit genau einem erfundenen Bestandshaus."""
    b, t = BREITE / 2, TIEFE / 2
    ring = [[-b, -t], [b, -t], [b, t], [-b, t]]
    daecher = [[[-b, -t, TRAUFE], [b, -t, TRAUFE], [b, 0.0, FIRST], [-b, 0.0, FIRST]],
               [[b, t, TRAUFE], [-b, t, TRAUFE], [-b, 0.0, FIRST], [b, 0.0, FIRST]]]
    return {
        "datenklasse": "K1",
        "quellen": [{"typ": "synthetisch", "warnung": WARNUNG}],
        # Der erfundene Ort steht nur in belege.py (Block 79); die Datei
        # schreibt daraus keine Lage.
        "bezugspunkt": {"utm32_e": BL.ERFUNDENER_ORT[0], "utm32_n": BL.ERFUNDENER_ORT[1],
                        "lon": 0.0, "lat": 0.0, "gelaende_m_nhn": 0.0},
        "bestand": {"herkunft": "platzhalter", "gebaeude": [{
            "quelle": "lod2", "id": "testobjekt-1", "ring_lokal": ring,
            "hoehe_m": round(FIRST, 3), "gelaende_m_nhn": 0.0, "dachform": "3100",
            "nutzungsbezeichnung": "erfundenes Testobjekt", "hoehe_quelle": "erfunden",
            "dachflaechen_lokal": daecher}]},
    }


# Die Rechnung lebt seit #199 Punkt 1 (16.11.2026) im Export — eine Stelle.
rechteck_geometrie = BX.rechteck_geometrie
_rg_xml = BX.rechteck_xml


def datei_a(kontext: dict) -> str:
    """Der Export, wie er heute ist: seit #199 Punkt 1 mit `RectangularGeometry`
    je Fläche und dem Platzhalter für den Bauteilaufbau. Ohne PLZ."""
    return BX.gbxml(kontext, BX.masse(kontext), "Erfundenes Testobjekt A")


def datei_b(kontext: dict) -> str:
    """Wie A, dazu `Zone` mit Bezug auf jeden Raum, Adresse und Postleitzahl."""
    xml = BX.gbxml(kontext, BX.masse(kontext, PLZ), "Erfundenes Testobjekt B")
    xml = re.sub(r'<Space id="([^"]+)">', r'<Space id="\1" zoneIdRef="zone-1">', xml)
    xml = xml.replace('<Building id="bestand" buildingType="Unknown"><Name>Bestand</Name>',
                      '<Building id="bestand" buildingType="Unknown"><Name>Bestand</Name>'
                      f"<StreetAddress>{escape(STRASSE)}, {PLZ} {escape(ORT)}</StreetAddress>", 1)
    return xml.replace("</Campus>", '</Campus><Zone id="zone-1"><Name>Zone 1 (erfundenes '
                                    'Testobjekt, beheizt angenommen)</Name></Zone>', 1)


_ZETTEL_ROH = f"""# Importtest #199 — zwei Testdateien, fünf Fragen

**Erfundenes Testobjekt**, kein echtes Gebäude: ein Quader {BREITE:g} × {TIEFE:g} m, Traufe {TRAUFE:g} m,
Satteldach {NEIGUNG:g}°, First in Ost-West-Richtung. Adresse (nur in Datei B): {STRASSE}, {PLZ} {ORT}.

Soll: Wände Nord und Süd je {BREITE:g} × {TRAUFE:g} m = {BREITE * TRAUFE:g} m², Ost und West je {TIEFE:g} × {TRAUFE:g} m
= {TIEFE * TRAUFE:g} m² plus Giebeldreieck {TIEFE * (FIRST - TRAUFE) / 2:.2f} m²; Dachflächen Nord und Süd je
{BREITE * TIEFE / 2 / math.cos(math.radians(NEIGUNG)):.2f} m², Neigung {NEIGUNG:g}°; Boden {BREITE * TIEFE:g} m².

Die Datei hat 9 Flächen: 2 Wände Nord/Süd, je 2 Stücke der Giebelwände Ost und West (der Export teilt den Giebel
an der Firstlinie), 2 Dachflächen, 1 Boden.

Bitte je Datei eine Zeile, je Frage „ja“, „nein“ oder was ankam:

| Datei | 1 Flächen (Maße nicht 0) | 2 Ausrichtung (N, O, S, W) | 3 Neigung (Wand 90°, Dach {NEIGUNG:g}°) | 4 Zone | 5 Standort (Adresse, PLZ) |
|---|---|---|---|---|---|
| A `erfundenes-testobjekt-A.xml` | | | | (keine erwartet) | (keiner erwartet) |
| B `erfundenes-testobjekt-B.xml` | | | | | |
"""
ZETTEL = re.sub(r"(?<=\d)\.(?=\d)", ",", _ZETTEL_ROH)   # Dezimalkomma (U5.8)


def schreibe(ziel: Path = ZIEL) -> list[Path]:
    ziel.mkdir(parents=True, exist_ok=True)
    k = kontext_testobjekt()
    dateien = {"erfundenes-testobjekt-A.xml": datei_a(k), "erfundenes-testobjekt-B.xml": datei_b(k),
               "ZETTEL.md": ZETTEL}
    for name, inhalt in dateien.items():
        (ziel / name).write_text(inhalt, encoding="utf-8")
    return [ziel / n for n in dateien]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ziel", default=str(ZIEL))
    a = p.parse_args(argv)
    for d in schreibe(Path(a.ziel)):
        print(f"  {d.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
