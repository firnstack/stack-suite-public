#!/usr/bin/env python3
"""Gewerke-Schichtung und Systemabdeckung — wie viel des Gebäudes ist belegt?

Beim Pilotsystem ist genau ein Gewerk mit einem katalogisierten Bausystem
belegt: der tragende Rohbau. Wer daraus einen Materialpass erzeugt und ihn „das
zirkuläre Gebäude" nennt, sagt die Unwahrheit — zirkulär ist der Rohbau. Dieses
Modul führt die Gewerke deshalb einzeln, jedes mit seinem Zustand, und rechnet
daraus zwei Kennzahlen:

* `systemabdeckung_gewerke` — Anteil der systemisch belegten Gewerke. Braucht
  keine Annahmen und ist damit unbestreitbar, aber grob.
* `systemabdeckung_masse` — massegewichtet über Anteile je Gewerk. Belastbarer
  in der Aussage, aber nur so gut wie die Anteile, und die tragen ihre Herkunft
  nach DR-0020 mit.

Die Systemabdeckung ist die **Vorstufe** von `kreislauffaehige_masse_anteil`
im Zirkularitätsindex (stack-spec/docs/04), keine Konkurrenz dazu: dieselbe
Frage, eine Phase früher, mit Schätzung statt Messung. Sobald der Materialpass
echte Massen liefert, gilt die Messung.

Spezifikation: stack-spec/docs/10-gewerke-systemabdeckung.md. Datenklasse K1.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import recht
from sitecontext import herkunft as HK

GEWERKE = ["gruendung", "tragwerk", "fassade", "dach", "innenausbau", "tga", "aussenanlagen"]
ZUSTAENDE = ["systemisch_belegt", "konventionell", "offen"]
HERKUENFTE = list(HK.ZUSTAENDE)       # Vokabular: sitecontext.herkunft (DR-0020)
FORMAT = "firn-gewerke"
FORMAT_ANTEILE = "firn-gewerke-massenanteile"

# Bewusst kein Erfahrungswissen im Code: ohne Anteilsdatei wird nur das
# ungewichtete Mass gerechnet.
LABEL = {"systemisch_belegt": "systemisch belegt", "konventionell": "konventionell",
         "offen": "offen"}


def alles_offen() -> list[dict]:
    """Die Schichtung, wenn keine geführt wird: jedes Gewerk offen.

    Kein Sonderfall und keine Notlösung — genau die Lesart, die `lade` auch für
    ein nicht genanntes Gewerk anwendet: Schweigen ist keine Entscheidung. So
    steht der Systemabdeckung ohne Schichtungsdatei eine ehrliche Null
    gegenüber, statt dass der Lauf abbricht.
    """
    return [{"gewerk": g, "zustand": "offen",
             "begruendung": "keine Gewerke-Schichtung geführt — gilt als offen"}
            for g in GEWERKE]


def lade(pfad: Path) -> list[dict]:
    """Gewerke-Schichtung einlesen und gegen die Spezifikation prüfen."""
    roh = recht._lade_datei(pfad)
    if roh.get("format") != FORMAT:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT!r}, gefunden {roh.get('format')!r}")
    raus, gesehen = [], set()
    for e in roh.get("gewerke") or []:
        g, z = e.get("gewerk"), e.get("zustand")
        if g not in GEWERKE:
            raise SystemExit(f"{pfad.name}: Gewerk {g!r} unbekannt — erlaubt: " + ", ".join(GEWERKE))
        if z not in ZUSTAENDE:
            raise SystemExit(f"{pfad.name}: Zustand {z!r} unbekannt — erlaubt: " + ", ".join(ZUSTAENDE))
        if g in gesehen:
            raise SystemExit(f"{pfad.name}: Gewerk {g!r} doppelt gefuehrt")
        if z == "systemisch_belegt" and not e.get("bausystem_ref"):
            raise SystemExit(f"{pfad.name}: {g} ist systemisch_belegt, nennt aber kein "
                             f"bausystem_ref — wer belegt, benennt das System (docs/10)")
        gesehen.add(g)
        eintrag = {"gewerk": g, "zustand": z}
        if e.get("bausystem_ref"):
            eintrag["bausystem_ref"] = str(e["bausystem_ref"])
        if e.get("begruendung"):
            eintrag["begruendung"] = str(e["begruendung"])
        raus.append(eintrag)
    if not raus:
        raise SystemExit(f"{pfad.name}: keine Gewerke gefuehrt")
    # Nicht genannte Gewerke sind offen — Schweigen ist keine Entscheidung.
    for g in GEWERKE:
        if g not in gesehen:
            raus.append({"gewerk": g, "zustand": "offen",
                         "begruendung": "nicht in der Schichtung genannt — gilt als offen"})
    return sorted(raus, key=lambda e: GEWERKE.index(e["gewerk"]))


def lade_anteile(pfad: Path | None) -> tuple[dict, list[str]]:
    """Massenanteile je Gewerk — Eingabe mit Herkunft, kein Code-Wissen."""
    if pfad is None:
        return {}, ["keine Massenanteile angegeben — nur das ungewichtete Mass gerechnet"]
    roh = recht._lade_datei(pfad)
    if roh.get("format") != FORMAT_ANTEILE:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT_ANTEILE!r}, "
                         f"gefunden {roh.get('format')!r}")
    anteile, hinweise = {}, []
    summe = 0.0
    for g, e in (roh.get("anteile") or {}).items():
        if g not in GEWERKE:
            raise SystemExit(f"{pfad.name}: Gewerk {g!r} unbekannt")
        h = (e or {}).get("herkunft")
        if h not in HERKUENFTE:
            raise SystemExit(f"{pfad.name}: {g}: herkunft {h!r} unbekannt — erlaubt: "
                             + ", ".join(HERKUENFTE))
        anteil = float(e["anteil"])
        anteile[g] = {"anteil": anteil, "herkunft": h}
        summe += anteil
    if abs(summe - 1.0) > 0.005:
        hinweise.append(f"Massenanteile summieren auf {summe:.3f} statt 1,0 — "
                        f"die Abdeckung ist entsprechend verzerrt")
    fehlen = [g for g in GEWERKE if g not in anteile]
    if fehlen:
        hinweise.append("ohne Massenanteil (zaehlen als 0): " + ", ".join(fehlen))
    return anteile, hinweise


def rechne(gewerke: list[dict], anteile: dict) -> dict:
    """Beide Masse rechnen. Die schwaechere Herkunft bestimmt das Ergebnis."""
    belegt = [e for e in gewerke if e["zustand"] == "systemisch_belegt"]
    ergebnis = {
        "format": "firn-systemabdeckung",
        "version": "0.1",
        "gefuehrte_gewerke": len(gewerke),
        "je_zustand": {z: sum(1 for e in gewerke if e["zustand"] == z) for z in ZUSTAENDE},
        "systemabdeckung_gewerke": round(len(belegt) / len(gewerke), 3),
        "systemabdeckung_gewerke_herkunft": "gerechnet — braucht keine Annahmen",
        "systemisch_belegt": [{"gewerk": e["gewerk"], "bausystem_ref": e.get("bausystem_ref")}
                              for e in belegt],
        "vorstufe_von": "kreislauffaehige_masse_anteil (stack-spec/docs/04, w1) — "
                        "sobald der Materialpass echte Massen liefert, gilt die Messung",
    }
    if anteile:
        masse = sum(anteile.get(e["gewerk"], {}).get("anteil", 0.0) for e in belegt)
        genutzte = [anteile[e["gewerk"]]["herkunft"] for e in belegt if e["gewerk"] in anteile]
        # Die schwaechste beteiligte Herkunft schlaegt durch: eine Schaetzung
        # wird nicht belastbar, weil daneben ein belegter Wert steht.
        schwaechste = HK.schwaechste(genutzte)
        ergebnis["systemabdeckung_masse"] = round(masse, 3)
        ergebnis["systemabdeckung_masse_herkunft"] = schwaechste
        ergebnis["massenanteile"] = anteile
        if HK.braucht_vorbehalt(schwaechste):
            ergebnis["vorbehalt"] = (
                "Die Massenanteile sind nicht belegt. Dieser Wert taugt zum Vergleich "
                "zweier Varianten, nicht fuer eine Aussage nach aussen (docs/10, 4.2).")
    return ergebnis


def bericht(gewerke: list[dict], abdeckung: dict, hinweise: list[str]) -> str:
    z = ["Gewerke-Schichtung", "=" * 54]
    for e in gewerke:
        marke = {"systemisch_belegt": "[x]", "konventionell": "[ ]", "offen": "[?]"}[e["zustand"]]
        zusatz = e.get("bausystem_ref") or e.get("begruendung", "")
        z.append(f"  {marke} {e['gewerk']:<14} {LABEL[e['zustand']]:<18} {zusatz[:40]}")
    z += ["", f"  Systemabdeckung (Gewerke): {abdeckung['systemabdeckung_gewerke']*100:5.1f} %"
              f"   ({abdeckung['je_zustand']['systemisch_belegt']} von "
              f"{abdeckung['gefuehrte_gewerke']} Gewerken)"]
    if "systemabdeckung_masse" in abdeckung:
        z.append(f"  Systemabdeckung (Masse)  : {abdeckung['systemabdeckung_masse']*100:5.1f} %"
                 f"   [{abdeckung['systemabdeckung_masse_herkunft']}]")
    if abdeckung.get("vorbehalt"):
        z += ["", "  " + abdeckung["vorbehalt"]]
    for h in hinweise:
        z.append(f"  HINWEIS: {h}")
    return "\n".join(z)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--gewerke", default="gewerke.yaml", help="Schichtung je Gewerk")
    p.add_argument("--massenanteile", help="Anteile je Gewerk, mit Herkunft je Wert")
    p.add_argument("--output", help="systemabdeckung.json schreiben")
    p.add_argument("--vorlage", action="store_true",
                   help="Vorlagen fuer beide Dateien ausgeben und beenden")
    args = p.parse_args(argv)

    if args.vorlage:
        print(VORLAGE_GEWERKE)
        print("# --- gewerke-massenanteile.yaml " + "-" * 40)
        print(VORLAGE_ANTEILE)
        return 0

    gewerke = lade(Path(args.gewerke))
    anteile, hinweise = lade_anteile(Path(args.massenanteile) if args.massenanteile else None)
    abdeckung = rechne(gewerke, anteile)
    print(bericht(gewerke, abdeckung, hinweise))
    if args.output:
        Path(args.output).write_text(json.dumps(
            {**abdeckung, "gewerke": gewerke}, ensure_ascii=False, indent=1))
        print(f"\n{args.output} geschrieben")
    return 0


VORLAGE_GEWERKE = """format: firn-gewerke
# Ein Eintrag je Gewerk. Nicht genannte Gewerke gelten als offen —
# Schweigen ist keine Entscheidung, aber es wird als solche protokolliert.
# zustand: systemisch_belegt | konventionell | offen
gewerke:
  - gewerk: tragwerk
    zustand: systemisch_belegt
    bausystem_ref: "TODO-bauteiltyp-id"
    begruendung: "Pilotsystem, tragende Anwendung"
  - gewerk: fassade
    zustand: offen
  - gewerk: dach
    zustand: offen
  - gewerk: gruendung
    zustand: konventionell
    begruendung: "Ortbeton, kein zirkulaeres System verfuegbar"
  - gewerk: innenausbau
    zustand: offen
  - gewerk: tga
    zustand: offen
  - gewerk: aussenanlagen
    zustand: offen
"""

VORLAGE_ANTEILE = """format: firn-gewerke-massenanteile
quelle: "noch zu belegen — eigene Massenbilanz oder Literatur mit Fundstelle"
# ACHTUNG: Platzhalter. Plausibel gereiht, aber nicht belegt. Solange hier
# platzhalter steht, traegt das Ergebnis diese Herkunft und gehoert in keine
# Aussendarstellung (docs/10, 4.2).
anteile:
  tragwerk:      { anteil: 0.55, herkunft: platzhalter }
  gruendung:     { anteil: 0.15, herkunft: platzhalter }
  fassade:       { anteil: 0.12, herkunft: platzhalter }
  innenausbau:   { anteil: 0.08, herkunft: platzhalter }
  dach:          { anteil: 0.06, herkunft: platzhalter }
  tga:           { anteil: 0.02, herkunft: platzhalter }
  aussenanlagen: { anteil: 0.02, herkunft: platzhalter }
"""


if __name__ == "__main__":
    sys.exit(main())
