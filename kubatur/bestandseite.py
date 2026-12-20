"""Die Bestandsfelder der Auskunft (Stufe 1, Baustein C).

Was auf dem Grundstück steht, mit Maßen, Herkunft und Datenstand. Die eigene
Seite /bestandsdaten/ und ihr Export (#151) sind am 19.12.2026 ins
Energieberater-Werkzeug gezogen (DR-0029-Nachtrag org#24); geblieben sind die
Felder unter dem Schalter der Auskunft. Öffentlich (Gründer 07.11.2026, DR-0029 Nachtrag dritter
Teil): **Bestandsdaten, keine Szenarien** — kein Abbruch, keine Sanierung, keine
Kosten, keine Wertaussage (DR-0029 Ziffern 6 und 7, DR-0027 Auflage 4).

**Keine Energiewörter.** Die öffentliche Bestand-Seite darf keine Rechnung oder
Eignung nahelegen (Chat 01, 07.11.2026). Block 87 sucht jedes Wort aus
ENERGIEWOERTER im Inhalt der Seite; ausgenommen sind nur die festen Sätze in
AUSNAHMEN. Die Liste ist ein Entwurf von Chat 08; Chat 01 liest gegen.

Die Felder kommen als Liste je Gruppe (`felder()`), damit Baustein B sie über
die Karte legen kann, ohne sie neu zu bauen.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import bestand_export as BX

# Entwurf (07.11.2026). Mindestumfang nach Chat 01, dazu von Chat 08 ergänzt.
# Klein geschrieben; gesucht wird ohne Rücksicht auf Groß- und Kleinschreibung,
# als Wortteil (Erdwärmesonde, Heizungstausch). Wortteil heißt auch: „ertrag“
# steckt in „Vertrag“ und „Kaufvertrag“ (berichtigt nach Chat 01, 08.11.) —
# harmlos, die Prüfung wird rot und nichts rutscht durch; ein harmloses Wort
# wird dann einzeln als Ausnahme eingetragen. Gegengelesen: Chat 01, 08.11.
ENERGIEWOERTER = (
    # Mindestumfang Chat 01
    "erdwärme", "wärmepumpe", "heizung", "heizlast", "heizwärmebedarf",
    "photovoltaik", "ertrag", "solarthermie", "sanierungsbedarf", "energiebedarf",
    "einsparung",
    # Ergänzung Chat 08
    "energieausweis", "energieeffizien", "effizienzhaus", "u-wert", "dämmung",
    "wärmedurchgang", "wärmeverlust", "kwh", "kwp", "co2", "sanierungsfahrplan",
    "isfp", "förderung", "fördermittel", "pv-", "solarpotenzial", "dachpotenzial",
    "eignung", "geeignet", "gmodg",
    # Stämme nach Chat 01 (08.11.2026)
    "energie", "wärme",
)

# Die drei festen Sätze, die ein Wort der Liste tragen dürfen (Chat 01, 07.11.):
# der Verwendungssatz nach #151, der Vorbehalt „LoD2 ist kein Aufmaß“ und —
# sobald B den Startbildschirm baut — der Satz zur Bestand-Seite aus #144.
AUSNAHMEN = (BX.VERWENDUNG, BX.VORBEHALT)   # BESTAND_SATZ entfiel 15.11.2026 (Startseite: ein Satz)

LAGE = (("ueberschwemmungsgebiet", "Überschwemmungsgebiet"),
        ("wasserschutzgebiet", "Wasserschutzgebiet"),
        ("hochwassergefahr", "Hochwassergefahr"),
        ("umgebungslaerm", "Umgebungslärm"))

ANFANG, ENDE = "<!-- bestand: anfang -->", "<!-- bestand: ende -->"


def _lies(pfad: Path) -> dict:
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# Die Körperrechnung kostet am großen Bestand Sekunden (Domkloster 4: 2,2 s
# für 85 Körper). Laufseite (Bestand-Feld) und Karte (Gebäudenummern, P2)
# brauchen dieselbe Rechnung; sie läuft je Stand von kontext.json einmal.
# Die eine Stelle, damit Nummer auf der Karte und Nummer im Feld nie
# auseinanderlaufen.
_MASSE: dict = {}


def masse_fuer(ordner: Path, kontext: dict | None = None) -> dict | None:
    pfad = ordner / "kontext.json"
    try:
        stand = pfad.stat().st_mtime_ns
    except OSError:
        return None
    schluessel = (str(pfad.resolve()), stand)
    if schluessel not in _MASSE:
        kontext = kontext if kontext is not None else _lies(pfad)
        if not kontext:
            return None
        if len(_MASSE) > 16:
            _MASSE.clear()
        _MASSE[schluessel] = BX.masse(kontext)
    return _MASSE[schluessel]


def felder(ordner: Path) -> dict:
    """Alles, was die Seite zeigt, als Daten — für die Seite und für B."""
    kontext = _lies(ordner / "kontext.json")
    studie = _lies(ordner / "machbarkeit.json")
    kz = _lies(ordner / "kennzahlen.json")
    m = masse_fuer(ordner, kontext) if kontext else None
    bestand = (kontext.get("bestand") or {}) if kontext else {}
    basis = bestand.get("herkunft") or "nicht_ableitbar"
    kzb = (((kz.get("varianten") or [{}])[0].get("kennzahlen") or {}).get("bestand")) or {}
    grund = (kontext.get("grundstueck") or {}).get("flaeche_m2") if kontext else None

    mass = []
    if kzb.get("grundflaeche_m2") is not None:
        mass.append(("Grundfläche des Bestands", kzb["grundflaeche_m2"], "m²", basis))
        if grund:
            mass.append(("GRZ des Bestands", round(kzb["grundflaeche_m2"] / grund, 2), "", basis))
    if kzb.get("geschossflaeche_m2") is not None:
        hk = kzb.get("geschossflaeche_herkunft") or "platzhalter"
        mass.append(("Geschossfläche des Bestands", kzb["geschossflaeche_m2"], "m²", hk))
        if grund:
            mass.append(("GFZ des Bestands", round(kzb["geschossflaeche_m2"] / grund, 2), "", hk))

    annahmen = {a["name"]: a for a in ((studie.get("annahmen") or {}).get("annahmen") or [])}
    lage = [(titel, annahmen[n].get("wert"), "", annahmen[n].get("herkunft") or "nicht_ableitbar")
            for n, titel in LAGE if n in annahmen]

    stand = []
    if bestand.get("stand_alkis"):
        stand.append(("Gebäude im Liegenschaftskataster", bestand["stand_alkis"]))
    if kontext.get("erzeugt_am"):
        stand.append(("Kontextmodell erzeugt", kontext["erzeugt_am"]))
    return {"masse": m, "mass": mass, "lage": lage, "stand": stand,
            "adresse": studie.get("adresse"), "hat_koerper": bool(m and m.get("koerper")),
            "beispiel": bool(studie.get("beispielrechnung")),
            "vorfuehrung": studie.get("vorfuehrung", "")}


# Die eigene Bestand-Seite (inhalt, Export-Formular, Zählzeile, Hinweis vor dem
# Klick) ist am 19.12.2026 entfallen: sie zieht mit dem Export ins
# Energieberater-Werkzeug (DR-0029-Nachtrag org#24, Gründer). Hier bleiben die
# Felder für die Auskunft und der Energiewort-Sucher.


def energiewoerter(seite: str) -> list[str]:
    """Welche Wörter der Liste im Inhalt stehen — ohne die festen Sätze."""
    if ANFANG in seite and ENDE in seite:
        seite = seite[seite.index(ANFANG):seite.index(ENDE)]
    for satz in AUSNAHMEN:
        seite = seite.replace(html.escape(satz), "").replace(satz, "")
    klein = seite.lower()
    return [w for w in ENERGIEWOERTER if w in klein]
