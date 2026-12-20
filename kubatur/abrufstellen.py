"""Welche fremden Dienste ein öffentlicher Lauf abruft — und was jeder erhält.

Einbauliste zur Lesefassung, Belege Nr. 7 bis 10 (B 3 der Rechtstexte).
Diese Liste ist die EINE Stelle, an der das steht. Block 104 des Prüflaufs
hält einen echten öffentlichen Lauf dagegen: jeder Host, den irgendein
Prozess der Kette auflöst, muss hier stehen, jeder Abruf muss die hier
genannten Angaben tragen und keine anderen.

Die Adressen der Dienste stehen NICHT hier, sondern in den Modulen, die sie
abrufen (Regel 5: eine Definition). `dienst` nennt Modul und Konstante; die
Adresse wird beim Lesen aufgelöst.

`wann` sagt, unter welcher Bedingung der Abruf vorkommt:
  je_anschrift    bei jeder Eingabe einer Anschrift
  je_lauf         in jedem Lauf, der ein Flurstück gefunden hat
  ballungsraum    nur wo der Lärm-Landesbestand nicht reicht (21 Ballungsräume)
  luftbild        nur mit `--luftbild` und wenn ein Besucher die
                  Luftbildansicht öffnet; am Dienst ist es aus
  nie_oeffentlich im öffentlichen Lauf nicht, weil der Landesbestand am
                  Dienst liegt; der Dienstweg ist nur der örtliche Rückfall

`b3` ist die Wendung, mit der B 3 der Datenschutzerklärung (B-Fassung) den
Dienst nennt. Wo B 3 ihn nicht nennt, steht in `b3_fehlt` warum.
"""
from __future__ import annotations

import importlib
import urllib.parse

# Höchstzahl der Abfragen an die Gebäudereferenz je Anschrift, wie sie in
# B 3 steht („bis zu 14 Anfragen je Anschrift“). Block 104 zählt sie mit
# einem Gegendienst nach, der den ungünstigsten Fall erzwingt. Bei einer
# Zeitüberschreitung wird eine Abfrage einmal wiederholt (adresse._holen);
# die Wiederholung zählt hier nicht mit, sie steht im Vermerk.
GEBREF_HOECHSTENS = 14

ABRUFSTELLEN: list[dict] = [
    {"name": "Gebäudereferenz", "dienst": "sitecontext.adresse:GEBREF",
     "wann": "je_anschrift",
     "angabe": "Straßenname (auch als Teilwort), Hausnummer, Ortsangabe — als Suchfilter",
     "parameter": {"f", "limit", "crs", "filter-lang", "filter"},
     "lizenz": "sitecontext.belege:LIZENZ",
     "b3": "Gebäudereferenz (Geobasis NRW)"},
    {"name": "Liegenschaftskataster (Flurstücke, lika)", "dienst": "sitecontext.adresse:LIKA",
     "wann": "je_lauf",
     "angabe": "Rechteck von 120 × 120 m um den Adresspunkt; bei Flurstückseingabe "
               "Gemarkung, Flur, Zähler, Nenner",
     "parameter": {"f", "limit", "bbox", "bbox-crs", "crs", "filter-lang", "filter"},
     "lizenz": "sitecontext.belege:LIZENZ",
     "b3": "Liegenschaftskataster (Geobasis NRW)"},
    {"name": "ALKIS vereinfacht (Flurstücke, Gebäude, Nutzung)", "dienst": "sitecontext.holen:WFS",
     "wann": "je_lauf",
     "angabe": "Rechteck um das Grundstück (rund 650 × 600 m), drei Abfragen",
     "parameter": {"service", "version", "request", "typeNames", "srsName", "bbox", "count"},
     "lizenz": "sitecontext.holen:LIZENZ",
     "b3": "eines Suchrechtecks um das Grundstück"},
    {"name": "3D-Gebäudemodelle LoD2 und Geländemodell DGM1 (Kacheln)",
     "dienst": "sitecontext.holen:BASIS",
     "wann": "je_lauf",
     "angabe": "Kachelnamen mit Kilometerwerten (1 × 1 km); ohne Abfrageparameter",
     "parameter": set(),
     "lizenz": "sitecontext.holen:LIZENZ",
     "b3": "Gebäudemodelle und Geländemodell"},
    {"name": "Umgebungslärm (Kartendienst)", "dienst": "sitecontext.umgebungslaerm:WMS",
     "wann": "ballungsraum",
     "angabe": "Rechteck von 6 × 6 m um den Punkt; dazu einmal die Selbstbeschreibung des Dienstes",
     "parameter": {"SERVICE", "VERSION", "REQUEST", "LAYERS", "QUERY_LAYERS", "SRS", "BBOX",
                   "WIDTH", "HEIGHT", "X", "Y", "FEATURE_COUNT", "INFO_FORMAT"},
     "lizenz": "sitecontext.umgebungslaerm:LIZENZ",
     "b3": "Umgebungslärm ("},
    {"name": "Luftbild (DOP)", "dienst": "luftbild:DIENST",
     "wann": "luftbild",
     "angabe": "feste Kachel von 250 × 250 m im UTM-Raster (nie das Rechteck um ein Grundstück); "
               "je Kachel ein Bild und einmal das Bildflugdatum",
     "parameter": {"SERVICE", "VERSION", "REQUEST", "STYLES", "CRS", "BBOX", "LAYERS", "WIDTH",
                   "HEIGHT", "FORMAT", "QUERY_LAYERS", "INFO_FORMAT", "I", "J", "FEATURE_COUNT"},
     "lizenz": "sitecontext.belege:LIZENZ",   # Geobasis NRW, wie luftbild.py im Kopf sagt
     "b3": "Luftbild (Geobasis NRW)"},   # B-Fassung v1.2, Wendung von Chat 01
    {"name": "Bodenrichtwerte (Kartendienst)", "dienst": "sitecontext.bodenrichtwert:WMS",
     "wann": "nie_oeffentlich", "angabe": "—", "parameter": None, "lizenz": None,
     "b3": "Bodenrichtwerte, Immobilienrichtwerte"},
    {"name": "Hochwassergefahrenkarte (Kartendienst)", "dienst": "sitecontext.hochwassergefahr:WMS",
     "wann": "nie_oeffentlich", "angabe": "—", "parameter": None, "lizenz": None,
     "b3": "Hochwassergefahrenkarten"},   # als Datei am Dienst; B 3 nennt sie seit v1.4
    {"name": "Überschwemmungsgebiete (Kartendienst)", "dienst": "sitecontext.ueberschwemmungsgebiet:WMS",
     "wann": "nie_oeffentlich", "angabe": "—", "parameter": None, "lizenz": None,
     "b3": "Überschwemmungsgebiete"},   # Wort, nicht Wortfolge (v1.4 berichtigt, Chat 01)
    {"name": "Wasserschutzgebiete (Kartendienst)", "dienst": "sitecontext.wasserschutzgebiet:WMS",
     "wann": "nie_oeffentlich", "angabe": "—", "parameter": None, "lizenz": None,
     "b3": "Wasserschutzgebiete"},   # nur die Datei (v1.4); der Kartendienst nie (Chat 01, 15.11.2026)
]


def _wert(verweis: str):
    modul, name = verweis.split(":")
    return getattr(importlib.import_module(modul), name)


def adresse(eintrag: dict) -> str:
    """Die Adresse des Dienstes, aufgelöst aus dem Modul, das ihn abruft."""
    return _wert(eintrag["dienst"])


def lizenz(eintrag: dict) -> str | None:
    return _wert(eintrag["lizenz"]) if eintrag.get("lizenz") else None


def zuordnen(url: str) -> dict | None:
    """Der Eintrag, dessen Adresse der Anfang dieser URL ist (der längste)."""
    ohne = url.split("?", 1)[0]
    passend = [e for e in ABRUFSTELLEN if ohne.startswith(adresse(e))]
    return max(passend, key=lambda e: len(adresse(e))) if passend else None


def host(eintrag: dict) -> str:
    return urllib.parse.urlsplit(adresse(eintrag)).hostname or ""


def tabelle() -> str:
    """Die Tabelle für Chat 01 (Markdown), aus dieser Liste, nicht von Hand."""
    z = ["| Dienst | Host | wann | was der Dienst erhält | Lizenz |", "|---|---|---|---|---|"]
    for e in ABRUFSTELLEN:
        z.append(f"| {e['name']} | `{host(e)}` | {e['wann']} | {e['angabe']} | {lizenz(e) or '—'} |")
    return "\n".join(z)


if __name__ == "__main__":
    print(tabelle())
