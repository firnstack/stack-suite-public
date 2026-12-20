#!/usr/bin/env python3
"""Der Demo-Datensatz „Musterweg“ (Backlog #134) — erfunden, gebaut wie echt.

Entscheid des Gründers 26.10.2026: Weg A der Vorlage
`org/governance/08-stack-architektur/Vorlage_134_Demo-Datensatz_2026-10-25.md`.
Kein reales Grundstück, keine Werte aus Projekt 1 oder BKI (DR-0027
Abschnitt 2.3 und 9.2).

**Warum Eingabedateien statt eines fertigen Kontexts.** Das alte Beispiel
(`beispiel/kontext.json`) baut `kontext.py --beispiel` direkt als Python-
Struktur. Dieser Zweig kennt weder Bestand noch Horizont noch Besonnung —
eine Vorfuehrung daran zeigt, was der Betrieb gerade NICHT tut. Hier werden
die Eingaben in den Formaten der Landesdienste geschrieben (Flurstueck und
Nachbarflurstuecke als GeoJSON, LoD2 als CityGML mit Dachflaechen, ALKIS-
Gebaeude und -Nutzung, DGM als XYZ) und durch den ECHTEN Zweig von
`kontext.py` geschickt. `--erfunden` kennzeichnet danach jede Quelle,
das Gelaende, die Hoehen und den Bestand als erfunden.

**Was der Datensatz absichtlich ausloest:**

* Bestand auf dem Grundstueck (#130): ein Wohnhaus mit Satteldach —
  Ergaenzung gegen Ersatzneubau, Abbruchposten, Besonnung mit Bestand;
* Hang mit rund 3,6 m Fall ueber das Grundstueck (#132): Sockel an der
  Talseite, Wandhoehe je Wand;
* Nachbarn mit Flach-, Pult-, Sattel- und Walmdach; ein fuenfgeschossiger
  Bau im Sueden, der die Wintersonne sichtbar nimmt;
* ein erfundener Bebauungsplan, gegen den die Variante „Ersatzneubau“
  (fuenf Geschosse) rot wird.

**Der Ort.** Die Koordinate liegt auf einer Wasserflaeche (ALKIS: Flurstueck
zu 98 % stehendes Gewaesser, geprueft am 26.10.2026), damit unter dem
erfundenen Grundstueck kein reales liegt. Sie dient dem Sonnenstand
(Breite 51,49 Grad) und sonst nichts. Der Ort heisst „Beispielstadt“.

Aufruf (schreibt demo/kontext.json, demo/planungsrecht.yaml, demo/studie.json):

    python3 demo/erzeuge_demo.py

Deterministisch: kein Zufall, festes Datum. Block 69 erzeugt den Datensatz
neu und verlangt Gleichheit bis auf `erzeugt_mit` (die Fassung des Codes).
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
SITE = HIER.parents[2] / "site-context"
sys.path.insert(0, str(SITE))
sys.path.insert(0, str(HIER.parent))

import fassung  # noqa: E402

from sitecontext.belege import ERFUNDENER_ORT, sha256  # noqa: E402

E0, N0 = ERFUNDENER_ORT                # Wasserflaeche, siehe oben
DATUM = "2026-10-26"
UMKREIS = 150.0

# Grundstueck 32 x 45 m, Strasse im Sueden.
GRUNDSTUECK = [(-16.0, -22.0), (16.0, -22.0), (16.0, 23.0), (-16.0, 23.0)]
STRASSE = [(-140.0, -34.0), (140.0, -34.0), (140.0, -22.0), (-140.0, -22.0)]


def gelaende(x: float, y: float) -> float:
    """Hang: steigt nach Norden um 8 %, nach Osten um 1 %."""
    return round(118.0 + 0.08 * y + 0.01 * x, 2)


# (Kennung, Mitte x, y, Breite (x), Tiefe (y), Traufe, First, AdV-Dachform, Art)
# Dachformen nach AdV-Katalog: 1000 Flach, 2100 Pult, 3100 Sattel, 3200 Walm.
BESTAND = ("bestand-01", -7.0, 12.0, 10.0, 12.0, 6.2, 10.4, "3100", "Wohnhaus")
NACHBARN = (
    ("nachbar-01", -5.0, -48.0, 30.0, 14.0, 16.5, 16.5, "1000", "Mehrfamilienhaus"),
    ("nachbar-02", -30.0, 5.0, 10.0, 12.0, 6.0, 10.0, "3100", "Einfamilienhaus"),
    ("nachbar-03", 30.0, 0.0, 16.0, 11.0, 6.5, 10.5, "3200", "Doppelhaus"),
    ("nachbar-04", 0.0, 42.0, 28.0, 10.0, 6.0, 10.0, "3100", "Reihenhauszeile"),
    ("nachbar-05", 26.0, 30.0, 7.0, 6.0, 2.8, 2.8, "1000", "Garage"),
    ("nachbar-06", -45.0, -48.0, 18.0, 14.0, 11.0, 11.0, "1000", "Buerogebaeude"),
    ("nachbar-07", 35.0, -48.0, 20.0, 14.0, 9.5, 13.5, "3200", "Mehrfamilienhaus"),
    ("nachbar-08", -32.0, 40.0, 10.0, 9.0, 5.0, 7.5, "2100", "Einfamilienhaus"),
)
RAND_M = 6.0                            # Nachbarflurstueck = Haus + Rand


def _utm(punkte):
    return [[round(E0 + x, 2), round(N0 + y, 2)] for x, y in punkte]


def _rechteck(cx, cy, b, t):
    return [(cx - b / 2, cy - t / 2), (cx + b / 2, cy - t / 2),
            (cx + b / 2, cy + t / 2), (cx - b / 2, cy + t / 2)]


def dachflaechen(cx, cy, b, t, z_traufe, z_first, form):
    """Dachflaechen als 3D-Ringe (lokal). First laengs der laengeren Seite."""
    x0, x1, y0, y1 = cx - b / 2, cx + b / 2, cy - t / 2, cy + t / 2
    if form == "1000":
        return [[(x0, y0, z_first), (x1, y0, z_first), (x1, y1, z_first), (x0, y1, z_first)]]
    if form == "2100":                  # Pult: hoch im Norden
        return [[(x0, y0, z_traufe), (x1, y0, z_traufe), (x1, y1, z_first), (x0, y1, z_first)]]
    laengs_x = b >= t
    if form == "3100":
        if laengs_x:
            return [[(x0, y0, z_traufe), (x1, y0, z_traufe), (x1, cy, z_first), (x0, cy, z_first)],
                    [(x1, y1, z_traufe), (x0, y1, z_traufe), (x0, cy, z_first), (x1, cy, z_first)]]
        return [[(x0, y0, z_traufe), (cx, y0, z_first), (cx, y1, z_first), (x0, y1, z_traufe)],
                [(x1, y1, z_traufe), (cx, y1, z_first), (cx, y0, z_first), (x1, y0, z_traufe)]]
    # 3200 Walm: First um die halbe kurze Seite eingerueckt
    if laengs_x:
        e = t / 2
        return [[(x0, y0, z_traufe), (x1, y0, z_traufe), (x1 - e, cy, z_first), (x0 + e, cy, z_first)],
                [(x1, y1, z_traufe), (x0, y1, z_traufe), (x0 + e, cy, z_first), (x1 - e, cy, z_first)],
                [(x0, y1, z_traufe), (x0, y0, z_traufe), (x0 + e, cy, z_first)],
                [(x1, y0, z_traufe), (x1, y1, z_traufe), (x1 - e, cy, z_first)]]
    e = b / 2
    return [[(x0, y0, z_traufe), (cx, y0 + e, z_first), (cx, y1 - e, z_first), (x0, y1, z_traufe)],
            [(x1, y1, z_traufe), (cx, y1 - e, z_first), (cx, y0 + e, z_first), (x1, y0, z_traufe)],
            [(x1, y0, z_traufe), (cx, y0 + e, z_first), (x0, y0, z_traufe)],
            [(x0, y1, z_traufe), (cx, y1 - e, z_first), (x1, y1, z_traufe)]]


def _posliste(ring3d):
    pkt = list(ring3d) + [ring3d[0]]
    return " ".join(f"{E0 + x:.2f} {N0 + y:.2f} {z:.2f}" for x, y, z in pkt)


def _flaeche_gml(art, ring3d):
    return (f"<bldg:boundedBy><bldg:{art}><bldg:lod2MultiSurface><gml:MultiSurface>"
            f"<gml:surfaceMember><gml:Polygon><gml:exterior><gml:LinearRing>"
            f"<gml:posList srsDimension=\"3\">{_posliste(ring3d)}</gml:posList>"
            f"</gml:LinearRing></gml:exterior></gml:Polygon></gml:surfaceMember>"
            f"</gml:MultiSurface></bldg:lod2MultiSurface></bldg:{art}></bldg:boundedBy>")


def lod2_gml(gebaeude) -> str:
    teile = []
    for gid, cx, cy, b, t, h_t, h_f, form, _art in gebaeude:
        z0 = gelaende(cx, cy)
        grund = [(x, y, z0) for x, y in _rechteck(cx, cy, b, t)]
        daecher = dachflaechen(cx, cy, b, t, z0 + h_t, z0 + h_f, form)
        teile.append(
            f"<core:cityObjectMember><bldg:Building gml:id=\"{gid}\">"
            f"<bldg:roofType>{form}</bldg:roofType>"
            f"<bldg:measuredHeight uom=\"m\">{h_f}</bldg:measuredHeight>"
            + "".join(_flaeche_gml("RoofSurface", d) for d in daecher)
            + _flaeche_gml("GroundSurface", grund)
            + "</bldg:Building></core:cityObjectMember>")
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<!-- ERFUNDEN: Demo-Datensatz #134, kein Landesbestand -->\n"
            "<core:CityModel xmlns:core=\"http://www.opengis.net/citygml/2.0\" "
            "xmlns:bldg=\"http://www.opengis.net/citygml/building/2.0\" "
            "xmlns:gml=\"http://www.opengis.net/gml\">\n"
            + "\n".join(teile) + "\n</core:CityModel>\n")


def _feature(ring, eigenschaften):
    r = _utm(ring)
    return {"type": "Feature", "properties": eigenschaften,
            "geometry": {"type": "Polygon", "coordinates": [r + [r[0]]]}}


def _sammlung(features):
    return {"type": "FeatureCollection", "features": features}


def eingaben(ziel: Path) -> dict[str, Path]:
    """Die erfundenen Eingabedateien in den Formaten der Landesdienste."""
    pfade = {n: ziel / n for n in ("flurstueck.geojson", "nachbar-flurstuecke.geojson",
                                   "lod2.gml", "alkis-gebaeude.geojson",
                                   "alkis-nutzung.geojson", "dgm.xyz")}
    pfade["flurstueck.geojson"].write_text(json.dumps(_sammlung([_feature(
        GRUNDSTUECK, {"flurstueckskennzeichen": "demo-musterweg"})])))
    pfade["nachbar-flurstuecke.geojson"].write_text(json.dumps(_sammlung([
        _feature(_rechteck(cx, cy, b + 2 * RAND_M, t + 2 * RAND_M),
                 {"flurstueckskennzeichen": f"demo-{gid}"})
        for gid, cx, cy, b, t, *_ in NACHBARN])))
    pfade["lod2.gml"].write_text(lod2_gml((BESTAND,) + NACHBARN))
    pfade["alkis-gebaeude.geojson"].write_text(json.dumps(_sammlung([
        _feature(_rechteck(cx, cy, b, t),
                 {"oid": f"alkis-{gid}", "funktion": "1010" if "haus" in art.lower() else "2000",
                  "gebnutzbez": art, "aktualit": "2026-01-15"})
        for gid, cx, cy, b, t, _ht, _hf, _f, art in (BESTAND,) + NACHBARN])))
    pfade["alkis-nutzung.geojson"].write_text(json.dumps(_sammlung([
        _feature(STRASSE, {"oid": "nutzung-musterweg", "nutzart": "Straßenverkehr",
                           "bez": "Musterweg"})])))
    zeilen = [f"{E0 + x:.1f} {N0 + y:.1f} {gelaende(x, y):.2f}"
              for x in range(-int(UMKREIS), int(UMKREIS) + 1, 5)
              for y in range(-int(UMKREIS), int(UMKREIS) + 1, 5)]
    pfade["dgm.xyz"].write_text("\n".join(zeilen) + "\n")
    return pfade


PLANUNGSRECHT = """\
# ERFUNDEN — Demo-Datensatz #134. Bebauungsplan, Gemeinde und Daten gibt es
# nicht. Gegen diesen Plan wird die Variante "Ersatzneubau" absichtlich rot.
format: firn-planungsrecht
version: '0.1'
rechtsfall: '30'
quelle:
  dokument: Bebauungsplan Nr. 0815 „Am Musterweg“, Beispielstadt (erfunden)
  stand: '2016-06-01'
  ausgelegt_am: '2015-11-02'
  fundstelle: erfunden — Demo-Datensatz, kein Plan
art_der_nutzung: WA
bauweise: offen
mass:
  grz_max: 0.4
  grz_ii_max: 0.6
  gfz_max: 1.0
  vollgeschosse_max: 3
hoehe:
  bezugspunkt_m_nhn: 116.3
  bezugspunkt_beschreibung: OK Gehweg Musterweg, Mitte Grundstücksgrenze (erfunden)
  gh_max_m: 12.0
  th_max_m: null
  fh_max_m: null
abstandsflaechen:
  faktor: 0.4
  mindestmass_m: 3.0
  grundlage: BauO NRW § 6
baufenster: null
anrechenbare_flaechen_m2:
  stellplaetze_und_zufahrten: 90
  nebenanlagen: 20
  tiefgarage_ausserhalb: 0
geschosshoehe_m: 3.0
"""

VARIANTEN = [
    {"name": "Ergänzung", "bestand_umgang": "ergaenzung",
     "baukoerper": [{"id": "K1", "mitte": [1.0, -10.0], "breite": 18.0, "tiefe": 11.0,
                     "drehung_grad": 0, "geschosse": 3, "geschosshoehe_m": 3.0,
                     "dach": {"form": "sattel", "neigung_grad": 35.0, "firstrichtung": "laengs"}}]},
    {"name": "Ersatzneubau", "bestand_umgang": "ersatzneubau",
     "baukoerper": [{"id": "K1", "mitte": [0.0, 0.0], "breite": 22.0, "tiefe": 28.0,
                     "drehung_grad": 0, "geschosse": 5, "geschosshoehe_m": 3.0}]},
]


def kalkulation() -> str:
    """Die Kennwerte der Demo: die erfundenen des Beispiels, ALLE platzhalter.

    DR-0027 Abschnitt 9 Ziff. 2: "Herkunft aller Demo-Werte bleibt
    platzhalter". Das Beispiel fuehrt drei Werte als festgesetzt — die
    Grunderwerbsteuer (eine Rechtsgroesse), "kein Makler" und "KG 600 = 0"
    (beides Setzungen, keine Festsetzungen). Fuer die Demo gilt die strenge
    Lesart: alles platzhalter, auch was stimmt. Abgeleitet aus der einen
    Datei, nicht abgeschrieben.
    """
    text = (HIER.parent / "beispiel" / "kalkulation.yaml").read_text(encoding="utf-8")
    kopf = ("# ERFUNDEN — Kennwerte des Demo-Datensatzes #134, erzeugt aus\n"
            "# beispiel/kalkulation.yaml; jede Herkunft platzhalter (DR-0027 9.2).\n")
    for alt in ("herkunft: festgesetzt", "herkunft: abgeleitet", "herkunft: nutzer_gesetzt"):
        text = text.replace(alt, "herkunft: platzhalter")
    return kopf + text


def erzeuge(ziel: Path) -> None:
    ziel.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        p = eingaben(Path(t))
        lauf = subprocess.run(
            [sys.executable, str(SITE / "kontext.py"), "--erfunden",
             "--flurstueck", str(p["flurstueck.geojson"]),
             "--nachbar-flurstuecke", str(p["nachbar-flurstuecke.geojson"]),
             "--lod2", str(p["lod2.gml"]), "--dgm", str(p["dgm.xyz"]),
             "--alkis-gebaeude", str(p["alkis-gebaeude.geojson"]),
             "--alkis-nutzung", str(p["alkis-nutzung.geojson"]),
             "--umkreis", str(UMKREIS), "--erzeugt-am", DATUM,
             # #128: mit welchem Code — sonst hiesse die Demo nach jedem
             # Entscheid "moeglicherweise ueberholt". Block 69 vergleicht
             # deshalb alles ausser diesem Feld byteweise.
             *(["--erzeugt-mit", json.dumps(mit)] if (mit := fassung.erzeugt_mit()) else []),
             "--output", str(ziel / "kontext.json")],
            capture_output=True, text=True)
        if lauf.returncode != 0:
            raise SystemExit("kontext.py ist gescheitert:\n" + lauf.stderr[-2000:])
    (ziel / "planungsrecht.yaml").write_text(PLANUNGSRECHT, encoding="utf-8")
    (ziel / "kalkulation.yaml").write_text(kalkulation(), encoding="utf-8")
    studie = {
        "format": "firn-kubatur-studie", "version": "0.1", "datenklasse": "K1",
        "erzeugt_am": DATUM, "erzeugt_von": "demo/erzeuge_demo.py (erfunden, #134)",
        "kontext": {"datei": "kontext.json", "sha256": sha256(ziel / "kontext.json")},
        "recht": {"datei": "planungsrecht.yaml", "sha256": sha256(ziel / "planungsrecht.yaml")},
        "varianten": VARIANTEN,
    }
    (ziel / "studie.json").write_text(json.dumps(studie, ensure_ascii=False, indent=1) + "\n",
                                      encoding="utf-8")


if __name__ == "__main__":
    erzeuge(Path(sys.argv[1]) if len(sys.argv) > 1 else HIER)
    print(f"Demo-Datensatz geschrieben: {HIER if len(sys.argv) == 1 else sys.argv[1]}")
