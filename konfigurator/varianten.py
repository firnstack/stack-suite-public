#!/usr/bin/env python3
"""
Erzeugt den Variantensatz fuer den Konfigurator-Prototyp.

Bezug: DR-0014 14.3, Nachtrag 08.08.2026 (Konfigurator vorgezogen) ·
       DR-0015 15.1 (Filter mit gefuehrter Variation, kein Generator)

WARUM DIESER UMWEG: Auflage 4 des Nachtrags verlangt, dass keine zweite
Wahrheit entsteht. Wuerde die Oberflaeche selbst rechnen, gaebe es die
Mengenregel zweimal - einmal in Python, einmal in JavaScript - und sie
wuerden auseinanderlaufen. Stattdessen rechnet hier die VORHANDENE
Nachweisschicht, und der Browser blaettert nur im Ergebnis.

Das ist zugleich die ehrliche Umsetzung von 'Filter, kein Generator': Es
wird nicht gesucht, sondern ein diskreter Parameterraum aufgezaehlt.

Nutzung:
    python3 varianten.py --katalog ../../catalog-community --output varianten.json
"""

from __future__ import annotations

import argparse
import json
import sys
from itertools import product
from pathlib import Path

HIER = Path(__file__).resolve().parent

# Die Nachweisschicht liegt seit 20.08.2026 in stack-spec (Schicht 1, Apache 2.0)
# statt in stack-suite — s. DR-0003 Nachtrag. Erwartet wird die übliche
# Repo-Anordnung: stack-spec und stack-suite als Geschwister im selben Verzeichnis.
NACHWEIS = HIER.parent.parent / "stack-spec" / "nachweis"
if not NACHWEIS.is_dir():
    sys.exit(
        f"Nachweisschicht nicht gefunden unter {NACHWEIS}.\n"
        "Erwartet wird stack-spec als Geschwister-Repo von stack-suite. "
        "Andernfalls Pfad hier anpassen oder stack-spec als Paket installieren."
    )
sys.path.insert(0, str(NACHWEIS))

try:
    import yaml
except ImportError:
    sys.exit("Fehlt: pyyaml. Installieren mit: pip3 install pyyaml")

# Die Rechenlogik kommt aus der Nachweisschicht - nicht nachgebaut.
from materialpass import (  # noqa: E402
    menge_berechnen, zirkularitaetsindex, restwert_projektion,
    demontage_ampel, lade_yaml_verzeichnis,
)

# Diskreter Parameterraum. Bewusst klein: Der Prototyp soll zeigen, wie sich
# Entscheiden-statt-Zeichnen anfuehlt, nicht einen Loesungsraum ausschoepfen.
WANDLAENGEN_M = [4.0, 5.0, 6.0, 7.0, 8.0]
GESCHOSSHOEHEN_M = [2.60, 2.80, 3.00]


def baue(katalog: Path, k2: Path | None) -> dict:
    bauteiltypen = lade_yaml_verzeichnis(katalog / "bauteiltypen", "bauteiltyp_id")
    anschlusstypen = lade_yaml_verzeichnis(katalog / "anschlusstypen", "anschlusstyp_id")
    k2_daten = lade_yaml_verzeichnis(k2, "bauteiltyp_ref") if k2 else {}

    # Nur Typen mit diskretem Raster taugen fuer die Rasterfuellung
    kandidaten = {
        bid: bt for bid, bt in bauteiltypen.items()
        if any((s.get("rasterbezug") or {}).get("art") == "diskret"
               for s in (bt.get("schnittstellen") or []))
    }
    if not kandidaten:
        sys.exit("Kein Bauteiltyp mit diskretem Raster im Katalog.")

    varianten = []
    for bid, bt in kandidaten.items():
        geo = bt.get("geometrie") or {}
        rl, rh = geo.get("laenge_mm"), geo.get("lagenhoehe_mm") or geo.get("hoehe_mm")
        if not rl or not rh:
            continue
        ampel, ampel_begruendung = demontage_ampel(bt, anschlusstypen)
        k2e = k2_daten.get(bid)

        for laenge, hoehe in product(WANDLAENGEN_M, GESCHOSSHOEHEN_M):
            regel = {"art": "raster_fuellung", "raster_laenge_mm": rl, "raster_hoehe_mm": rh}
            masse = {"laenge_m": laenge, "hoehe_m": hoehe, "dicke_m": None,
                     "flaeche_qm": laenge * hoehe}
            menge, rechenweg, fehler = menge_berechnen(regel, masse)
            if menge is None:
                continue

            offen = {}
            instanz = {
                "bauteiltyp_ref": bid,
                "demontagefaehigkeit_status": ampel,
                "ruecknahmevereinbarung_besteht": (bt.get("ruecknahmevereinbarung") or {}).get("besteht"),
                "nicht_abgeleitet": offen,
            }
            instanzen = [dict(instanz) for _ in range(menge)]
            index, _ = zirkularitaetsindex(instanzen, bauteiltypen)

            restwert = None
            if k2e:
                proj, _ = restwert_projektion(k2e)
                restwert = [{"jahre": p["jahre"],
                             "gesamt": round(p["wert"] * menge, 2),
                             "waehrung": p["waehrung"]} for p in proj]

            spalten = int(laenge * 1000 // rl)
            lagen = int(hoehe * 1000 // rh)
            varianten.append({
                "id": f"{bid}|{laenge}|{hoehe}",
                "bauteiltyp_ref": bid,
                "parameter": {"wandlaenge_m": laenge, "geschosshoehe_m": hoehe},
                "raster": {"stein_laenge_mm": rl, "lagenhoehe_mm": rh,
                           "spalten": spalten, "lagen": lagen},
                "menge": menge,
                "rechenweg": rechenweg,
                "demontage": {"status": ampel, "begruendung": ampel_begruendung},
                "zirkularitaetsindex": index,
                "restwert": restwert,
                # Verschnitt: was vom Raster nicht abgedeckt wird
                "rest_mm": {"laenge": round(laenge * 1000 - spalten * rl, 1),
                            "hoehe": round(hoehe * 1000 - lagen * rh, 1)},
            })

    return {
        "schema_version": "varianten-v0",
        "erzeugt_von": "stack-suite/konfigurator/varianten.py",
        "hinweis": (
            "Diskreter Parameterraum, kein Suchergebnis. Gerechnet von der "
            "Nachweisschicht, damit keine zweite Wahrheit entsteht "
            "(DR-0014 14.3, Nachtrag, Auflage 4)."
        ),
        "parameterraum": {"wandlaenge_m": WANDLAENGEN_M,
                          "geschosshoehe_m": GESCHOSSHOEHEN_M},
        "datenklasse": "K2" if k2 else "K1",
        "varianten": varianten,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Variantensatz fuer den Konfigurator")
    p.add_argument("--katalog", required=True)
    p.add_argument("--katalog-k2")
    p.add_argument("--output", default="varianten.json")
    args = p.parse_args()

    d = baue(Path(args.katalog).resolve(),
             Path(args.katalog_k2).resolve() if args.katalog_k2 else None)
    Path(args.output).write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n",
                                 encoding="utf-8")
    print(f"{len(d['varianten'])} Variante(n) geschrieben: {args.output}")
    if d["datenklasse"] == "K2":
        print("Achtung: enthaelt Restwertangaben (K2) — nicht in ein oeffentliches Repo.")


if __name__ == "__main__":
    main()
