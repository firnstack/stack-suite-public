#!/usr/bin/env python3
"""Übergabe der Machbarkeitsstudie an die Projekt-Config — schema-geprüft.

Die Kubatur-Studie endet mit Zahlen. Weiter geht es erst, wenn ihr Ergebnis
in der Form vorliegt, die die Nachweiskette erwartet: als Randbedingungen der
Projekt-Config (`stack-spec/docs/05`, Schema `nachweis/config.schema.json`).
Genau an dieser Fuge bricht die Kette sonst — die Studie sagt „GRZ 0,49", die
Config will `randbedingungen.bauhuelle` mit Herkunftsstatus, einen
Gebäudetyp-Parametersatz und die gesetzten Erschließungsflächen.

Dieses Modul erzeugt deshalb **kein** eigenes Format, sondern ein Fragment der
Projekt-Config und prüft es gegen das Schema aus `stack-spec`. Was fehlt, um
daraus eine vollständige Config zu machen, wird benannt statt verschwiegen:
`modell_referenz` und `zuordnung` entstehen erst, wenn ein IFC-Modell
existiert (Phase 1 nach DR-0014 14.3: extern gezeichnet, hier gepinnt).

Die Bauhülle verlässt das Tool als `ungeprueft_abgeleitet`. Den Status hebt
niemand automatisch: das tut der Bauvorlageberechtigte, indem er sie freigibt
(DR-0015 15.2). Datenklasse K1.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

import fassung
import gewerke as gewerke_modul
import kennzahlen
import recht
import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import herkunft as HK
from sitecontext.belege import sha256

FORMAT_SCHEMA = "config.schema.json"

# Geobasis-Produkt -> Art im Schema (enum: alkis | dgm | lod2 | xplangml)
ART_JE_QUELLE = {
    "lod2": "lod2", "lod2_citygml": "lod2",
    "dgm": "dgm", "dgm1": "dgm", "dgm1_xyz": "dgm", "dgm_xyz": "dgm",
    "flurstueck_geojson": "alkis", "nachbar_flurstuecke_geojson": "alkis",
    "flurstuecke": "alkis", "gebaeude": "alkis", "nutzung": "alkis",
    "alkis": "alkis", "baufenster_geojson": "xplangml", "xplangml": "xplangml",
}


# Regellast fuer Aufenthaltsraeume Wohnen, Kategorie A2. Bis zur
# Bestandsaufnahme #123 stand die Zahl ohne Namen mitten im Code — ein
# Normwert, den kein Register greifen konnte. Fundstelle:
# stack-spec/nachweis/fundstellen.yaml, Eintrag din-en-1991-1-1-na-nutzlast.
NUTZLAST_REGELWERT_KN_QM = 1.5

# Werte des Rechtsrahmens, die in die Projekt-Config gehoeren. Bewusst NICHT
# dabei: geschosshoehe_m und bgf_je_geschossflaeche — das sind Modell- und
# DIN-Parameter, kein Planungsrecht.
RECHTSWERTE = [
    ("grz_max", None), ("grz_ii_max", None), ("gfz_max", None),
    ("vollgeschosse_max", None), ("gh_max_m", "m"), ("th_max_m", "m"),
    ("fh_max_m", "m"), ("bezugspunkt_m_nhn", "m NHN"),
    ("abstandsflaeche_faktor", "× H"), ("abstandsflaeche_min_m", "m"),
]

# Sentinel: "kein Wert mitgegeben" ist etwas anderes als "Wert ist None".
_OHNE = object()

# Die Zustaende aus DR-0020, abgebildet auf die Klartexte aus recht.py.
#
# **Hier stand bis zum 18.10.2026 ein Eintrag zu viel:** "aus Umgebung
# abgeleitet" -> `abgeleitet`. Das war der Klartext, den recht.py bis zum
# 27.09.2026 fuer die Werte nach Paragraph 34 geschrieben hat. An diesem Tag
# wurde dort entschieden, dass der Rahmen der naeheren Umgebung eine Wertung
# der Bauaufsicht ist und kein Beleg — seitdem lautet der Text anders und
# gilt als `platzhalter`. In diesem Modul blieb die alte Zuordnung stehen.
#
# Folgenlos war das nur, weil der neue Text hier auf keinen Eintrag passt und
# der Rueckfall unten ebenfalls `platzhalter` liefert. Die beiden Module waren
# sich also aus Versehen einig. Mit dem Eintrag haette ein aelterer Datensatz
# — und jedes Wiedereinspielen eines Regelwerks von vor dem 27.09. — die
# Werte nach Paragraph 34 als `abgeleitet` gefuehrt, und damit als belegt:
# `absorbierte_platzhalter` im Validator sieht nur `platzhalter`, eine
# freigegebene Bauhuelle haette sie also nie benennen muessen. Genau das soll
# die Regel verhindern.
#
# `abgeleitet` kommt in diesem Block deshalb heute gar nicht vor, und das ist
# kein Versehen: im Rechtsrahmen gibt es nichts, was gemessen waere.
HERKUNFT_JE_TEXT = {
    "festgesetzt": "festgesetzt",
    "Platzhalter": "platzhalter",
    "nicht ableitbar": "nicht_ableitbar",
    "aus der Studie": "platzhalter",
}


def _herkunft(text: str, wert=_OHNE) -> tuple[str, str]:
    """Klartext aus recht.py -> (Zustand nach DR-0020, Begruendung).

    Was der Zustand schon sagt, wird nicht als Begruendung wiederholt: aus
    „aus Umgebung abgeleitet (Naeherung)" wird `abgeleitet` ohne Zusatz, nicht
    `abgeleitet` mit der Begruendung „(Naeherung)".
    """
    text = (text or "").strip()
    for anfang, zustand in HERKUNFT_JE_TEXT.items():
        if text.startswith(anfang):
            rest = text[len(anfang):].strip(" —-–:()")
            return zustand, "" if rest.lower() in ("", "näherung", "naeherung") else rest
    if text:
        # Ein Text, den niemand zuordnen kann, ist keine Festsetzung und kein
        # Messwert: eine Annahme. Der Text selbst wird zur Begruendung.
        return HK.PLATZHALTER, text
    # Ohne Text entscheidet der WERT, nicht die Textform (DR-0020 Nachtrag II,
    # Ziff. 6): ein Wert ohne Herkunftsangabe ist eine Annahme, kein Wert ist
    # keine Aussage. Bis zum 19.10.2026 stand hier pauschal `platzhalter`,
    # waehrend `recht.herkunft_kanonisch` pauschal `nicht_ableitbar` sagte.
    return (HK.aus_wert({"wert": None if wert is _OHNE else wert}),
            "Herkunft nicht angegeben")


def planungsrecht(regelwerk: dict) -> dict:
    """Rechtsrahmen als Block der Projekt-Config — je Wert mit Herkunft.

    Ohne diesen Block ist die Bauhuelle eine Behauptung: man sieht die Zahl,
    aber nicht, ob sie festgesetzt oder angenommen ist (docs/05, 5.1a).
    """
    q = regelwerk.get("quelle") or {}
    quelle = {"dokument": q.get("dokument") or "keine Quelle angegeben",
              "stand": str(q.get("stand") or "unbekannt")}
    if q.get("fundstelle"):
        quelle["fundstelle"] = q["fundstelle"]
    if q.get("sha256"):
        quelle["hash"] = "sha256:" + q["sha256"]
    werte = {}
    herkuenfte = regelwerk.get("herkunft") or {}
    for feld, einheit in RECHTSWERTE:
        if feld not in regelwerk:
            continue
        # Ein Wert, der weder gesetzt ist noch eine Herkunft traegt, ist nicht
        # Teil des Rahmens — er wurde nie angesetzt. Ein `null` MIT Herkunft
        # dagegen ist eine Aussage: im Paragraph 34 heisst das nicht_ableitbar.
        if regelwerk[feld] is None and feld not in herkuenfte:
            continue
        zustand, begruendung = _herkunft(
            (regelwerk.get("herkunft") or {}).get(feld, ""), regelwerk[feld])
        eintrag = {"wert": regelwerk[feld], "herkunft": zustand}
        if einheit:
            eintrag["einheit"] = einheit
        if begruendung:
            eintrag["begruendung"] = begruendung
        werte[feld] = eintrag
    if regelwerk.get("umgebung"):
        u = regelwerk["umgebung"]
        for feld, quell in (("grz_max", "grz_rahmen"), ("gfz_max", "gfz_rahmen")):
            if feld in werte and werte[feld]["herkunft"] == "abgeleitet" and u.get(quell):
                werte[feld]["begruendung"] = (
                    f"90-%-Quantil der bebauten Nachbargrundstuecke "
                    f"({u.get('flurstuecke_bebaut')} Parzellen, Median "
                    f"{u.get(quell.replace('rahmen', 'median'))}, hoechster Einzelwert "
                    f"{u.get(feld)})")
    return {"rechtsfall": regelwerk["rechtsfall"], "quelle": quelle, "werte": werte}


def _art(bezeichner: str) -> str | None:
    b = (bezeichner or "").lower()
    if b in ART_JE_QUELLE:
        return ART_JE_QUELLE[b]
    for schluessel, art in ART_JE_QUELLE.items():
        if schluessel in b:
            return art
    return None


_UNGESCHUETZT = re.compile(r"^(?:[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|0[xob][0-9a-fA-F_]+|"
                           r"true|false|yes|no|on|off|null|~|"
                           r"\d{4}-\d{2}-\d{2}(?:[T ].*)?)$", re.IGNORECASE)


def _yaml(wert) -> str:
    """YAML-Skalare, die beim Zuruecklesen dasselbe ergeben — ohne Zusatzpaket.

    Der Fallstrick sind Zeichenketten, die wie etwas anderes aussehen: eine
    Flurstuecksnummer (etwa 123) wird sonst als Zahl gelesen, ein Datum
    (2026-09-07) als Datum — und das Schema verlangt an beiden Stellen eine
    Zeichenkette. Deshalb wird alles in Anfuehrungszeichen gesetzt, was YAML
    nicht als String zurueckgibt.
    """
    if wert is None:
        return "null"
    if isinstance(wert, bool):
        return "true" if wert else "false"
    if isinstance(wert, (int, float)):
        return repr(wert)
    text = str(wert)
    heikel = (not text or text.strip() != text
              or any(z in text for z in ':#{}[],&*?|<>=!%@`"\'\n')
              or bool(_UNGESCHUETZT.match(text)))
    return '"' + text.replace('\\', '\\\\').replace('"', '\\"') + '"' if heikel else text


def bauhuelle_geojson(variante: dict, ergebnis_variante: dict, kontext: dict) -> dict:
    """Bauhülle als GeoJSON in EPSG:25832 — lesbar für QGIS und CAD.

    Lokale Koordinaten sind ein Rechenhilfsmittel des Tools; nach außen geht
    die Hülle in echten Koordinaten, sonst ist sie nicht überprüfbar.
    """
    bp = kontext["bezugspunkt"]
    merkmale = []
    for kb in ergebnis_variante["baukoerper"]:
        ring = [[round(x + bp["utm32_e"], 3), round(y + bp["utm32_n"], 3)] for x, y in kb["ring"]] \
            if "ring" in kb else \
            [[round(x + bp["utm32_e"], 3), round(y + bp["utm32_n"], 3)]
             for x, y in kennzahlen.grundriss_ring(
                 next(b for b in variante["baukoerper"] if b["id"] == kb["id"]))]
        merkmale.append({
            "type": "Feature",
            "properties": {
                "id": kb["id"],
                "geschosse": kb["geschosse"],
                "geschosshoehe_m": kb["geschosshoehe_m"],
                "hoehe_m": kb["hoehe_m"],
                "gebaeudehoehe_ueber_bezug_m": kb["gebaeudehoehe_ueber_bezug_m"],
                "grundflaeche_m2": kb["grundflaeche_m2"],
                "gelaende_m_nhn": kb["gelaende_m_nhn"],
                "herkunft": "Kubatur-Studie, nicht freigegeben",
            },
            "geometry": {"type": "Polygon", "coordinates": [ring + [ring[0]]]},
        })
    return {"type": "FeatureCollection",
            "name": "bauhuelle",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25832"}},
            "features": merkmale}


def erschliessung_geojson(erschliessung: list[dict], kontext: dict) -> dict:
    bp = kontext["bezugspunkt"]
    merkmale = []
    for e in erschliessung:
        ring = [[round(x + bp["utm32_e"], 3), round(y + bp["utm32_n"], 3)] for x, y in e["ring_lokal"]]
        merkmale.append({
            "type": "Feature",
            "properties": {"id": e["id"], "art": e["art"],
                           "begruendung": e.get("begruendung", ""),
                           "flaeche_m2": e.get("flaeche_m2")},
            "geometry": {"type": "Polygon", "coordinates": [ring + [ring[0]]]},
        })
    return {"type": "FeatureCollection", "name": "erschliessung",
            "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25832"}},
            "features": merkmale}


def standortkontext(kontext: dict, belege: dict | None) -> tuple[list[dict], list[str]]:
    """Quellen des Kontextmodells in die Form des Schemas bringen.

    Ein Eintrag ohne Art, Lizenz oder Abrufdatum wird nicht geraten, sondern
    gemeldet — versionierte Artefakte statt Live-Abruf (DR-0015 15.5) sind nur
    dann ein Nachweis, wenn Herkunft und Stand mitlaufen.
    """
    je_datei = {}
    for b in (belege or {}).get("belege", []):
        je_datei[b.get("datei") or b.get("name")] = b
    raus, hinweise = [], []
    for q in kontext.get("quellen", []):
        typ = q.get("typ") or q.get("produkt") or ""
        if typ == "synthetisch":
            hinweise.append("synthetischer Kontext — kein Standortkontext-Eintrag erzeugt")
            continue
        art = _art(typ) or _art(q.get("datei", ""))
        if art is None:
            hinweise.append(f"Quelle {typ!r} lässt sich keiner Art des Schemas zuordnen "
                            f"(alkis | dgm | lod2 | xplangml) — Eintrag übersprungen")
            continue
        b = je_datei.get(q.get("datei"), {})
        abruf = (b.get("geladen_am") or b.get("stand") or kontext.get("erzeugt_am") or "")[:10]
        if not b:
            hinweise.append(f"{q.get('datei')}: kein Beleg in quellen.json — Abrufdatum aus "
                            f"dem Kontextmodell übernommen ({abruf}), Quelle ist der Dateiname")
        eintrag = {"art": art,
                   "quelle": b.get("url") or q.get("datei") or typ,
                   "lizenz": q.get("lizenz") or b.get("lizenz") or "unbekannt",
                   "abrufdatum": abruf}
        if q.get("sha256"):
            eintrag["hash"] = "sha256:" + q["sha256"]
        raus.append(eintrag)
    return raus, hinweise


def fragment(studie: dict, kontext: dict, ergebnis: dict, variante_name: str,
             belege: dict | None, gebaeudetyp: dict,
             gewerke: list[dict] | None = None) -> tuple[dict, list[str]]:
    ev = next((v for v in ergebnis["varianten"] if v["name"] == variante_name), None)
    if ev is None:
        raise SystemExit(f"Variante {variante_name!r} nicht im Ergebnis.")
    r = ergebnis["regelwerk"]
    kontexte, hinweise = standortkontext(kontext, belege)

    herkunft = " · ".join(filter(None, [
        f"Kubatur-Studie Variante {variante_name}",
        f"kontext.json sha256:{(ergebnis.get('kontext') or {}).get('sha256', '')[:12]}",
        f"Rechtsfall {r['rechtsfall']}",
        (f"{r['quelle'].get('dokument')}" if r["quelle"].get("dokument") else None),
        (f"planungsrecht sha256:{r['quelle']['sha256'][:12]}" if r["quelle"].get("sha256") else None),
    ]))
    platzhalter = [f for f, h in (r.get("herkunft") or {}).items() if str(h).startswith("Platzhalter")]
    if platzhalter:
        hinweise.append("Rahmen enthält Platzhalter: " + ", ".join(sorted(platzhalter))
                        + " — die Hülle steht insoweit auf Annahmen. Wird sie freigegeben, "
                        "muss die Freigabe sie in bauhuelle.absorbierte_platzhalter "
                        "benennen (docs/05, 5.1)")

    frag = {
        "projekt": {"id": str(kontext["grundstueck"]["kennung"]),
                    "bezeichnung": gebaeudetyp["projekt_bezeichnung"]},
        "standortkontext": kontexte,
        "randbedingungen": {
            "bauhuelle": {"geometrie": "bauhuelle.geojson",
                          "herkunftsstatus": "ungeprueft_abgeleitet",
                          "abgeleitet_aus": herkunft,
                          "stand": date.today().isoformat()},
            "planungsrecht": planungsrecht(r),
            "gebaeudetyp": {"bezeichnung": gebaeudetyp["bezeichnung"],
                            "nutzlast_kn_qm": gebaeudetyp["nutzlast_kn_qm"],
                            "geschosshoehe_m": max(kb["geschosshoehe_m"] for kb in ev["baukoerper"]),
                            "gebaeudeklasse": ev["kennzahlen"]["gebaeudeklasse"]},
        },
    }
    if gewerke:
        frag["gewerke"] = gewerke
        offen = [e["gewerk"] for e in gewerke if e["zustand"] == "offen"]
        if offen:
            hinweise.append("Gewerke noch offen: " + ", ".join(offen)
                            + " — die Systemabdeckung ist insoweit eine Untergrenze")
    else:
        hinweise.append("keine Gewerke-Schichtung angegeben — ohne sie weist die Studie "
                        "keine Systemabdeckung aus und ein Materialpass daraus waere als "
                        "'zirkulaeres Gebaeude' missverstaendlich (docs/10)")
    if gebaeudetyp.get("mindest_spannweite_m"):
        frag["randbedingungen"]["gebaeudetyp"]["mindest_spannweite_m"] = gebaeudetyp["mindest_spannweite_m"]
    if ev.get("erschliessung"):
        frag["randbedingungen"]["erschliessung"] = [
            {"art": e["art"], "geometrie": f"erschliessung.geojson#{e['id']}",
             "begruendung": e.get("begruendung") or f"{e['art']} aus der Kubatur-Studie"}
            for e in ev["erschliessung"]]
    else:
        hinweise.append("keine Erschließung gesetzt — Kerne, Treppenhäuser und Schachtzonen "
                        "fehlen in der Config (DR-0015 15.2: gesetzt, nicht hergeleitet)")
    return frag, hinweise


def als_yaml(frag: dict, ergebnis: dict, variante_name: str, hinweise: list[str],
             fehlt: list[str], gebaeudetyp: dict) -> str:
    ev = next(v for v in ergebnis["varianten"] if v["name"] == variante_name)
    k = ev["kennzahlen"]
    z = ["# Projekt-Config-FRAGMENT aus der Kubatur-Studie — nicht unterschriftsreif.",
         f"# Erzeugt von stack-suite/kubatur/config.py, {date.today().isoformat()}.",
         "# Geprueft gegen stack-spec/nachweis/config.schema.json (Teilschema).",
         "#",
         f"# Variante {variante_name}: GRZ {k['grz']} · GFZ {k['gfz']} · BGF {k['bgf_m2']} m2 ·",
         f"# GH ueber Bezugspunkt {k['gebaeudehoehe_max_m']} m · Gebaeudeklasse {k['gebaeudeklasse']}.",
         "# Die Bauhuelle ist eine Studie. Den Herkunftsstatus hebt der",
         "# Bauvorlageberechtigte durch Freigabe, nicht dieses Skript (DR-0015 15.2).",
         ""]
    z += ["projekt:"]
    for schluessel, wert in frag["projekt"].items():
        z.append(f"  {schluessel}: {_yaml(wert)}")
    z += ["", "standortkontext:            # versionierte Artefakte, kein Live-Abruf"]
    for e in frag["standortkontext"]:
        z.append(f"  - art: {_yaml(e['art'])}")
        for schluessel in ("quelle", "lizenz", "abrufdatum", "hash"):
            if schluessel in e:
                z.append(f"    {schluessel}: {_yaml(e[schluessel])}")
    if not frag["standortkontext"]:
        z.append("  []                        # keine zuordenbare Quelle — siehe Hinweise unten")
    rb = frag["randbedingungen"]
    z += ["", "randbedingungen:", "  bauhuelle:"]
    for schluessel in ("geometrie", "herkunftsstatus", "abgeleitet_aus", "stand"):
        z.append(f"    {schluessel}: {_yaml(rb['bauhuelle'][schluessel])}")
    if rb["bauhuelle"].get("erzeugt_mit"):
        # JSON ist gueltiges YAML (Flussform); so bleibt es eine Zeile.
        z.append("    erzeugt_mit: " + json.dumps(rb["bauhuelle"]["erzeugt_mit"],
                                                   ensure_ascii=False))
    pr = rb["planungsrecht"]
    z += ["  planungsrecht:            # der Rahmen, auf dem die Huelle steht",
          f"    rechtsfall: {_yaml(pr['rechtsfall'])}",
          "    quelle:"]
    for schluessel in ("dokument", "stand", "fundstelle", "hash"):
        if schluessel in pr["quelle"]:
            z.append(f"      {schluessel}: {_yaml(pr['quelle'][schluessel])}")
    z += ["    werte:                  # herkunft: festgesetzt | abgeleitet | "
          "platzhalter | nicht_ableitbar"]
    for feld, e in pr["werte"].items():
        z.append(f"      {feld}:")
        z.append(f"        wert: {_yaml(e['wert'])}")
        if e.get("einheit"):
            z.append(f"        einheit: {_yaml(e['einheit'])}")
        z.append(f"        herkunft: {_yaml(e['herkunft'])}")
        if e.get("begruendung"):
            z.append(f"        begruendung: {_yaml(e['begruendung'])}")
    z += ["  gebaeudetyp:"]
    for schluessel, wert in rb["gebaeudetyp"].items():
        kommentar = ""
        if schluessel == "nutzlast_kn_qm" and gebaeudetyp["nutzlast_herkunft"] == "regelwert":
            kommentar = ("   # Regellast Aufenthaltsraeume Wohnen, Kategorie A2 nach "
                         "DIN EN 1991-1-1/NA:2010-12 mit /A1:2015-05 (nur zusammen "
                         "mit DIN EN 1991-1-1:2010-12) — Ausgabe am 16.10.2026 "
                         "gegen das Verlagsverzeichnis geprueft, der Zahlenwert "
                         "nicht am Normtext; Bestaetigung Tragwerksplaner ausstehend")
        if schluessel == "gebaeudeklasse":
            kommentar = f"   # {k['gebaeudeklasse_herkunft']}"
        z.append(f"    {schluessel}: {_yaml(wert)}{kommentar}")
    if k.get("gebaeudeklasse_besser_moeglich"):
        z.append(f"    # erreichbar: {k['gebaeudeklasse_besser_moeglich']}")
    if rb.get("erschliessung"):
        z += ["  erschliessung:            # gesetzt, nicht hergeleitet"]
        for e in rb["erschliessung"]:
            z.append(f"    - art: {_yaml(e['art'])}")
            z.append(f"      geometrie: {_yaml(e['geometrie'])}")
            z.append(f"      begruendung: {_yaml(e['begruendung'])}")
    if frag.get("gewerke"):
        z += ["", "gewerke:                    # grobe Vorstufe von zuordnung[] (docs/10)"]
        for e in frag["gewerke"]:
            z.append(f"  - gewerk: {_yaml(e['gewerk'])}")
            z.append(f"    zustand: {_yaml(e['zustand'])}")
            if e.get("bausystem_ref"):
                z.append(f"    bausystem_ref: {_yaml(e['bausystem_ref'])}")
            if e.get("begruendung"):
                z.append(f"    begruendung: {_yaml(e['begruendung'])}")
    z += ["", "# Fehlt fuer eine vollstaendige Projekt-Config (entsteht erst mit dem Modell):"]
    for f in fehlt:
        z.append(f"#   {f}")
    if hinweise:
        z += ["#", "# Hinweise aus der Erzeugung:"]
        for h in hinweise:
            z.append(f"#   - {h}")
    return "\n".join(z) + "\n"


def pruefe_schema(frag: dict, schema_pfad: Path) -> list[str]:
    """Fragment gegen das Teilschema der ausgefuellten Bloecke pruefen."""
    schema = json.loads(schema_pfad.read_text())
    teil = {"type": "object", "additionalProperties": False,
            "properties": {s: schema["properties"][s] for s in frag},
            "required": sorted(frag)}
    try:
        import jsonschema
    except ImportError:
        return ["jsonschema fehlt — Schemapruefung uebersprungen (pip install jsonschema)"]
    return [f"{'/'.join(str(t) for t in f.absolute_path) or '(Wurzel)'}: {f.message}"
            for f in sorted(jsonschema.Draft7Validator(teil).iter_errors(frag),
                            key=lambda f: list(f.absolute_path))]


def fehlende_bloecke(frag: dict, schema_pfad: Path) -> list[str]:
    schema = json.loads(schema_pfad.read_text())
    return [s for s in schema.get("required", []) if s not in frag]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("studie", help="kubatur.json aus der Oberflaeche")
    p.add_argument("--variante", required=True)
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--recht")
    p.add_argument("--erschliessung", metavar="DATEI")
    p.add_argument("--quellen", metavar="DATEI", help="quellen.json von holen.py (Abrufdatum, URL)")
    p.add_argument("--gewerke", metavar="DATEI",
                   help="Gewerke-Schichtung (gewerke.yaml / .json, siehe gewerke.py --vorlage)")
    p.add_argument("--massenanteile", metavar="DATEI",
                   help="Massenanteile je Gewerk fuer die gewichtete Systemabdeckung")
    p.add_argument("--schema", help="Pfad zu config.schema.json aus stack-spec "
                                    "(Standard: ../../stack-spec/nachweis/config.schema.json)")
    p.add_argument("--bezeichnung", help="Projektbezeichnung fuer die Config")
    p.add_argument("--gebaeudetyp", default="Wohngebäude")
    p.add_argument("--nutzlast", type=float,
                   help="kN/m2; ohne Angabe der Regelwert fuer Aufenthaltsraeume Wohnen "
                        f"(Kategorie A2 nach DIN EN 1991-1-1/NA:2010-12 mit /A1:2015-05, "
                        f"{NUTZLAST_REGELWERT_KN_QM}) "
                        "— kein Platzhalter, "
                        "aber vom Tragwerksplaner zu bestaetigen. Treppen und Podeste "
                        "tragen mehr; dafuer fehlt im Schema noch ein Feld")
    p.add_argument("--mindest-spannweite", type=float)
    p.add_argument("--raster-mm", type=float, default=125.0)
    p.add_argument("--output-dir", default=".")
    args = p.parse_args(argv)

    studie = json.loads(Path(args.studie).read_text())
    kontext_pfad = Path(args.kontext)
    kontext = json.loads(kontext_pfad.read_text())
    erwartet = (studie.get("kontext") or {}).get("sha256")
    if erwartet and erwartet != sha256(kontext_pfad):
        raise SystemExit("Die Studie wurde gegen einen anderen Kontextstand gezeichnet — "
                         "Hash weicht ab. Erst neu rechnen, dann uebergeben.")

    rechtsdatei = args.recht or (studie.get("recht") or {}).get("datei")
    regelwerk = recht.lade(rechtsdatei, kontext, studie.get("regeln"))
    erschliessung = (kennzahlen.lies_erschliessung(Path(args.erschliessung), kontext)
                     if args.erschliessung else studie.get("erschliessung") or None)
    raster_mm = float(studie.get("systemraster_mm", args.raster_mm))
    ergebnis = kennzahlen.rechne(studie, kontext, regelwerk, raster_mm, erschliessung)

    belege = json.loads(Path(args.quellen).read_text()) if args.quellen else None
    gebaeudetyp = {
        "bezeichnung": args.gebaeudetyp,
        "projekt_bezeichnung": args.bezeichnung or f"Flurstueck {kontext['grundstueck']['kennung']}",
        "nutzlast_kn_qm": args.nutzlast or NUTZLAST_REGELWERT_KN_QM,
        "nutzlast_herkunft": "gesetzt" if args.nutzlast else "regelwert",
        "mindest_spannweite_m": args.mindest_spannweite,
    }
    gewerke = gewerke_modul.lade(Path(args.gewerke)) if args.gewerke else None
    frag, hinweise = fragment(studie, kontext, ergebnis, args.variante, belege, gebaeudetyp,
                              gewerke)
    # #128: mit welchem Code die Huelle abgeleitet ist. Neben "stand", weil
    # ein Datum allein nicht sagt, ob der Code schon einen Entscheid kannte.
    mit = fassung.erzeugt_mit()
    if mit:
        frag["randbedingungen"]["bauhuelle"]["erzeugt_mit"] = mit

    schema_pfad = Path(args.schema) if args.schema else (
        Path(__file__).resolve().parents[2] / "stack-spec" / "nachweis" / FORMAT_SCHEMA)
    if not schema_pfad.exists():
        raise SystemExit(f"Schema nicht gefunden: {schema_pfad} — mit --schema angeben.")
    fehler = pruefe_schema(frag, schema_pfad)
    fehlt = fehlende_bloecke(frag, schema_pfad)

    ziel = Path(args.output_dir)
    ziel.mkdir(parents=True, exist_ok=True)
    ev = next(v for v in ergebnis["varianten"] if v["name"] == args.variante)
    variante = next(v for v in studie["varianten"] if v["name"] == args.variante)
    (ziel / "bauhuelle.geojson").write_text(
        json.dumps(bauhuelle_geojson(variante, ev, kontext), ensure_ascii=False, indent=1))
    if ev.get("erschliessung"):
        (ziel / "erschliessung.geojson").write_text(
            json.dumps(erschliessung_geojson(erschliessung or [], kontext),
                       ensure_ascii=False, indent=1))
    (ziel / "projekt-config-fragment.yaml").write_text(
        als_yaml(frag, ergebnis, args.variante, hinweise, fehlt, gebaeudetyp))
    (ziel / "projekt-config-fragment.json").write_text(
        json.dumps(frag, ensure_ascii=False, indent=1))

    print(f"{ziel}/projekt-config-fragment.yaml geschrieben (Variante {args.variante})")
    print(f"  Bauhuelle   : bauhuelle.geojson, {len(ev['baukoerper'])} Baukoerper, EPSG:25832")
    print(f"  Gebaeudeklasse {ev['kennzahlen']['gebaeudeklasse']} "
          f"(OKFF {ev['kennzahlen']['hoehe_okff_m']} m)")
    print(f"  Standortkontext: {len(frag['standortkontext'])} Eintraege")
    if ev.get("erschliessung"):
        print(f"  Erschliessung: {len(ev['erschliessung'])} Element(e), "
              f"{ev['kennzahlen']['erschliessung_geschossflaeche_m2']} m2 Geschossflaeche")
    # Rueckprüfung: nicht der Datenstruktur im Speicher glauben, sondern der
    # Datei, die auf der Platte liegt. Genau dort entstehen die Fehler
    # (Flurstuecksnummer als Zahl, Datum als Datum).
    try:
        import yaml
        zurueck = yaml.safe_load((ziel / "projekt-config-fragment.yaml").read_text())
        fehler += [f"[Rueckprüfung YAML] {f}" for f in pruefe_schema(zurueck, schema_pfad)]
    except ImportError:
        print("HINWEIS: PyYAML fehlt — die geschriebene Datei wurde nicht zurueckgelesen. "
              "Geprueft ist nur die Datenstruktur, nicht die Datei (pip install pyyaml).")

    if gewerke:
        anteile, anteil_hinweise = gewerke_modul.lade_anteile(
            Path(args.massenanteile) if args.massenanteile else None)
        abdeckung = gewerke_modul.rechne(gewerke, anteile)
        (ziel / "systemabdeckung.json").write_text(json.dumps(
            {**abdeckung, "gewerke": gewerke}, ensure_ascii=False, indent=1))
        print(f"  Systemabdeckung: {abdeckung['systemabdeckung_gewerke']*100:.1f} % der Gewerke"
              + (f", {abdeckung['systemabdeckung_masse']*100:.1f} % der Masse "
                 f"[{abdeckung['systemabdeckung_masse_herkunft']}]"
                 if "systemabdeckung_masse" in abdeckung else ""))
        hinweise += anteil_hinweise
        if abdeckung.get("vorbehalt"):
            hinweise.append(abdeckung["vorbehalt"])

    if fehler:
        print("\nSCHEMA-FEHLER — das Fragment passt nicht in die Projekt-Config:")
        for f in fehler:
            print(f"  - {f}")
    else:
        print("\nSchema ok: die Bloecke passen unveraendert in die Projekt-Config.")
    if fehlt:
        print("Fuer eine vollstaendige Config fehlt noch: " + ", ".join(fehlt)
              + " — entsteht erst mit dem IFC-Modell (DR-0014 14.3).")
    for h in hinweise:
        print(f"HINWEIS: {h}")
    return 1 if fehler else 0


if __name__ == "__main__":
    sys.exit(main())
