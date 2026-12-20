"""EVEBI-Importtest C (#199): zwei Testdateien an erfundenen Häusern.

Nach Test A/B (16.11.2026: Flächen, Ausrichtung, Neigung und Zone kommen mit
RectangularGeometry an; PLZ, Straße und Lage nicht) sind vier Fragen offen,
ohne die Innenwand und Schatten Raten wären (Chat 01, 16.11.2026):

* **C1** — Haus mit zwei Geschossen (EG, OG) und Anbau, **gedreht**: Die
  Fassaden zeigen nach 64°, 154°, 244° und 334° (so steht es in
  `RectangularGeometry/Azimuth`), und `CADModelAzimuth` ist 358,26 wie im
  echten Export. Fragen: Zeigt EVEBI 64° — oder rechnet es die 1,74° noch
  einmal ein? Kommt die gemeinsame Wand Haus/Anbau als Innenwand an
  (`surfaceType="InteriorWall"`, zwei `AdjacentSpaceId`)? Kommen Geschosse
  und Geschosshöhe an (`BuildingStorey`, `buildingStoreyIdRef`)?
* **C2** — Haus mit Garage (eigener Raum, `conditionType="Unconditioned"`)
  und Überdachung als `surfaceType="Shade"`. Fragen: Liest EVEBI die Garage
  als unbeheizt? Kommt der Schatten an, oder bricht der Import?

Element- und Attributnamen aus dem offiziellen Schema gbXML 7.03 (gbxml.org,
sha256 74d29fcd…), nicht aus dem Gedächtnis: `InteriorWall` und `Shade` sind
Werte von `surfaceType`, keine Elemente; `constructionIdRef` ist Pflicht an
jeder Fläche, `ZipcodeOrPostalCode` Pflicht in `Location`. Beide Dateien
sind gegen das Schema gültig (Block 131, wenn das Schema lokal liegt).

Erfunden, Name und Inhalt sagen es; keine Koordinaten, nur die PLZ des
öffentlichen Beispiels Domkloster 4, die das Schema verlangt.

    python3 evebi_test_c.py            # schreibt evebi-test/ neu (C1, C2, Zettel)
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import bestand_export as BX
import evebi_test as EV

ZIEL = EV.ZIEL
WARNUNG = ("ERFUNDENES TESTOBJEKT — kein echtes Gebäude, nur für den Importtest C (#199); "
           "PLZ des öffentlichen Beispiels Domkloster 4, 50667 Köln")
PLZ = EV.PLZ
KONVERGENZ = -1.74                 # CADModelAzimuth 358,26 wie im echten Export
AZIMUT_OST = 64.0                  # geografisch; die übrigen Fassaden +90°
GESCHOSS = 3.0
KONSTRUKTION = "konstruktion-nicht-angegeben"

# Gitter = geografisch − Konvergenz. Die Ostfassade (Normale +x) soll
# geografisch 64° zeigen, im Gitter also 65,74°; gedreht wird gegen den
# Uhrzeigersinn um 90° − 65,74°.
_DREH = math.radians(90.0 - (AZIMUT_OST - KONVERGENZ))


def _gitter(x: float, y: float, z: float, drehen: bool) -> list[float]:
    if not drehen:
        return [round(x, 4), round(y, 4), round(z, 4)]
    c, s = math.cos(_DREH), math.sin(_DREH)
    return [round(x * c - y * s, 4), round(x * s + y * c, 4), round(z, 4)]


def _quader(x0, x1, y0, y1, z0, z1):
    """Die sechs Flächen eines Quaders, Außennormale nach außen (Umlauf)."""
    return {
        "sued": [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
        "ost": [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
        "nord": [(x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)],
        "west": [(x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)],
        "dach": [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
        "boden": [(x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)],
    }


def _flaeche(fid, art, raeume, poly, drehen, konv) -> str:
    pkt = [_gitter(*p, drehen) for p in poly]
    rg = EV.rechteck_geometrie(pkt, konv)
    nach = "".join(f"<AdjacentSpaceId spaceIdRef={quoteattr(r)}/>" for r in raeume)
    sonne = "false" if art in ("SlabOnGrade", "InteriorWall", "InteriorFloor") else "true"
    return (f'<Surface id={quoteattr(fid)} surfaceType="{art}" constructionIdRef="{KONSTRUKTION}" '
            f'exposedToSun="{sonne}">{nach}{EV._rg_xml(rg)}'
            f'<PlanarGeometry><PolyLoop>{"".join(BX._koord(p) for p in pkt)}</PolyLoop></PlanarGeometry>'
            f"</Surface>")


def _raum(rid, name, flaeche, volumen, extra="") -> str:
    return (f'<Space id={quoteattr(rid)}{extra}><Name>{escape(name)}</Name>'
            f"<Area>{flaeche:.2f}</Area><Volume>{volumen:.2f}</Volume></Space>")


def _datei(titel, raeume, flaechen, geschosse, konv) -> str:
    kommentar = f"<!-- {escape(titel)} · {escape(WARNUNG)} -->"
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n{kommentar}\n'
            f'<gbXML xmlns="{BX.GBXML_NS}" version="{BX.GBXML_VERSION}" useSIUnitsForResults="true" '
            f'temperatureUnit="C" lengthUnit="Meters" areaUnit="SquareMeters" volumeUnit="CubicMeters">'
            f'<Campus id="campus"><Location><ZipcodeOrPostalCode>{PLZ}</ZipcodeOrPostalCode>'
            f"<CADModelAzimuth>{konv % 360:.2f}</CADModelAzimuth><Name>{escape(titel)}</Name></Location>"
            f'<Building id="gebaeude" buildingType="Unknown"><Name>{escape(titel)}</Name>'
            f"<Area>{sum(r[1] for r in raeume):.2f}</Area>{''.join(r[0] for r in raeume)}{geschosse}</Building>"
            f'{"".join(flaechen)}</Campus>'
            f'<Construction id="{KONSTRUKTION}"><Name>nicht angegeben (erfundenes Testobjekt)</Name></Construction>'
            f"</gbXML>\n")


def datei_c1() -> str:
    """Haus 10 × 8 m mit EG und OG (je 3 m), Anbau 4 × 8 m im Osten (EG), gedreht."""
    h = _quader(-5, 5, -4, 4, 0, GESCHOSS)
    o = _quader(-5, 5, -4, 4, GESCHOSS, 2 * GESCHOSS)
    a = _quader(5, 9, -4, 4, 0, GESCHOSS)
    eg, og, an = "raum-haus-eg", "raum-haus-og", "raum-anbau"
    F = []
    for seite in ("sued", "nord", "west"):
        F.append(_flaeche(f"haus-eg-{seite}", "ExteriorWall", [eg], h[seite], True, KONVERGENZ))
        F.append(_flaeche(f"haus-og-{seite}", "ExteriorWall", [og], o[seite], True, KONVERGENZ))
    F.append(_flaeche("haus-og-ost", "ExteriorWall", [og], o["ost"], True, KONVERGENZ))
    # Die gemeinsame Wand Haus-EG / Anbau: eine Fläche, zwei Räume.
    F.append(_flaeche("innenwand-haus-anbau", "InteriorWall", [eg, an], h["ost"], True, KONVERGENZ))
    F.append(_flaeche("decke-eg-og", "InteriorFloor", [og, eg], o["boden"], True, KONVERGENZ))
    F.append(_flaeche("haus-boden", "SlabOnGrade", [eg], h["boden"], True, KONVERGENZ))
    F.append(_flaeche("haus-dach", "Roof", [og], o["dach"], True, KONVERGENZ))
    for seite in ("sued", "ost", "nord"):
        F.append(_flaeche(f"anbau-{seite}", "ExteriorWall", [an], a[seite], True, KONVERGENZ))
    F.append(_flaeche("anbau-boden", "SlabOnGrade", [an], a["boden"], True, KONVERGENZ))
    F.append(_flaeche("anbau-dach", "Roof", [an], a["dach"], True, KONVERGENZ))
    raeume = [(_raum(eg, "Haus EG (erfundenes Testobjekt)", 80, 240, ' buildingStoreyIdRef="geschoss-eg"'), 80),
              (_raum(og, "Haus OG (erfundenes Testobjekt)", 80, 240, ' buildingStoreyIdRef="geschoss-og"'), 80),
              (_raum(an, "Anbau (erfundenes Testobjekt)", 32, 96, ' buildingStoreyIdRef="geschoss-eg"'), 32)]
    geschosse = ('<BuildingStorey id="geschoss-eg"><Name>EG</Name><Level>0</Level></BuildingStorey>'
                 f'<BuildingStorey id="geschoss-og"><Name>OG</Name><Level>{GESCHOSS:g}</Level></BuildingStorey>')
    return _datei("Erfundenes Testobjekt C1", raeume, F, geschosse, KONVERGENZ)


def datei_c2() -> str:
    """Haus 10 × 8 m (beheizt), Garage 3 × 6 m mit 2,8 m Abstand (unbeheizt), Überdachung als Schatten."""
    h = _quader(-5, 5, -4, 4, 0, GESCHOSS)
    g = _quader(7.8, 10.8, -3, 3, 0, 2.5)
    hr, gr = "raum-haus", "raum-garage"
    F = [_flaeche(f"haus-{s}", "ExteriorWall", [hr], h[s], False, 0.0) for s in ("sued", "ost", "nord", "west")]
    F += [_flaeche("haus-boden", "SlabOnGrade", [hr], h["boden"], False, 0.0),
          _flaeche("haus-dach", "Roof", [hr], h["dach"], False, 0.0)]
    F += [_flaeche(f"garage-{s}", "ExteriorWall", [gr], g[s], False, 0.0) for s in ("sued", "ost", "nord", "west")]
    F += [_flaeche("garage-boden", "SlabOnGrade", [gr], g["boden"], False, 0.0),
          _flaeche("garage-dach", "Roof", [gr], g["dach"], False, 0.0)]
    # Überdachung zwischen Haus und Garage: eine waagerechte Fläche ohne Raum.
    F.append(_flaeche("ueberdachung", "Shade", [],
                      [(5.0, -3.0, 2.5), (7.8, -3.0, 2.5), (7.8, 3.0, 2.5), (5.0, 3.0, 2.5)], False, 0.0))
    raeume = [(_raum(hr, "Haus (erfundenes Testobjekt)", 80, 240, ' conditionType="Heated"'), 80),
              (_raum(gr, "Garage (erfundenes Testobjekt)", 18, 45, ' conditionType="Unconditioned"'), 18)]
    return _datei("Erfundenes Testobjekt C2", raeume, F, "", 0.0)


def kontext_c3() -> dict:
    """Erfundenes Grundstück für C3 (#199 Nr. 8, Absicherung; Chat 01 17.11.2026).

    Wie Block 144: Satteldach (Probe einig), Flachdach 40 cm über der Wand
    (Probe klein daneben, Raumname mit Zusatz) und ein Dach über dem halben
    Umriss (Probe weit daneben, nicht im gbXML). Erzeugt über den echten
    Export, nicht von Hand geschrieben.
    """
    k = EV.kontext_testobjekt()
    k["grundstueck"] = {"kennung": "erfundenes-testobjekt"}

    def lod(i, x0, x1, h, dach):
        k["bestand"]["gebaeude"].append({"quelle": "lod2", "id": i, "ring_lokal": [[x0, -2], [x1, -2], [x1, 2], [x0, 2]],
            "hoehe_m": h, "gelaende_m_nhn": 0.0, "dachform": "1000", "hoehe_quelle": "erfunden", "alkis_id": None,
            "dachflaechen_lokal": dach})
    lod("flach", 8, 12, 6.0, [[[8, -2, 6.4], [12, -2, 6.4], [12, 2, 6.4], [8, 2, 6.4]]])
    lod("halb", -12, -8, 3.0, [[[-12, -2, 3.0], [-10, -2, 3.0], [-10, 2, 3.0], [-12, 2, 3.0]]])
    return k


def datei_c3() -> str:
    """Eine Zone ohne Temperatur, Raumnamen mit Probe — über bestand_export.gbxml(zone=True)."""
    k = kontext_c3()
    return BX.gbxml(k, BX.masse(k, PLZ), "Erfundenes Testobjekt C3", zone=True)


ZETTEL_C3 = f"""# Importtest C3 (#199 Nr. 8) — eine Zone ohne Temperatur

**Erfundenes Testobjekt**, kein echtes Gebäude. Nur die PLZ {PLZ} (öffentliches Beispiel Domkloster 4) steht darin.

`erfundenes-testobjekt-C3.xml`, erzeugt über den echten Bestandsexport:
- **bestand-01** Haus 10 × 8 m, Satteldach (die Probe stimmt);
- **bestand-02** Flachbau 4 × 4 m, das Dach liegt 40 cm über der Wand (mehr, als angeglichen wird). Die Probe weicht ab, und der Raumname trägt
  den Zusatz „(Probe: Volumen −4,2 %)“;
- ein dritter Körper fehlt absichtlich: Seine Probe weicht um mehr als 10 % ab.

Alle Räume liegen in **einer Zone** „{BX.ZONE_NAME}“, **ohne** Beheizungsart und **ohne** Temperatur.

Bitte je Frage die Antwort, die EVEBI zeigt:

| Frage | Antwort |
|---|---|
| Wird die Zone angelegt, und hängen beide Räume daran? | |
| Welche Temperatur setzt EVEBI für die Zone, welche für die Räume? | |
| Bildet EVEBI ein Ve des Gebäudes (nicht 0) und zeigt es ein A/V? Welches? | |
| Meldet die Bilanzprüfung noch „Es sind keine Zonen vorhanden“ oder „Ohne äußeres Volumen …“? | |
| Steht der Zusatz „(Probe: Volumen −4,2 %)“ sichtbar am Raum bestand-02? | |
| Fehlt bestand-03 (richtig so)? | |

Hinweis: In Test B (16.11.) gab es schon eine Zone, und Ve blieb trotzdem 0. Falls Ve auch hier 0 bleibt, bitte
nachsehen, was EVEBI dafür verlangt (Geschosse? Hüllfläche? ein Knopf „berechnen“?).
"""


ZETTEL_C = f"""# Importtest C (#199) — zwei Testdateien, Fragen je Datei

**Erfundene Testobjekte**, keine echten Gebäude. Nur die PLZ {PLZ} (öffentliches Beispiel Domkloster 4) steht darin,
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
"""


def schreibe(ziel: Path = ZIEL) -> list[Path]:
    ziel.mkdir(parents=True, exist_ok=True)
    dateien = {"erfundenes-testobjekt-C1.xml": datei_c1(), "erfundenes-testobjekt-C2.xml": datei_c2(),
               "ZETTEL-C.md": ZETTEL_C,
               "erfundenes-testobjekt-C3.xml": datei_c3(), "ZETTEL-C3.md": ZETTEL_C3}
    for name, inhalt in dateien.items():
        (ziel / name).write_text(inhalt, encoding="utf-8")
    return [ziel / n for n in dateien]


if __name__ == "__main__":
    for d in schreibe():
        print(f"  {d.name}")
    sys.exit(0)
