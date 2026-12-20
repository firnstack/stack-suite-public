#!/usr/bin/env python3
"""Unterlagenregister — welches Dokument lag vor, mit welchem Stand.

Eine Machbarkeitsstudie ist nur so belastbar wie die Unterlagen, auf denen sie
beruht. Das Register hält je Dokument fest: Titel, Typ, Stand, SHA-256, welche
Aussage es stützt und woher es kommt. Damit ist in drei Monaten noch
nachvollziehbar, warum eine Zahl so ist — und die Voranfrage hat ein
Anlagenverzeichnis, das stimmt.

Datenklassen: Das **Register** ist K1 und darf ins Repo. Die **Dokumente**
können K2 oder K3 sein (Grundbuch, Kaufvertrag, Bankunterlagen). Für die wird
nur Name, Stand und Hash erfasst, nie der Inhalt — und die Datei selbst gehört
dann nicht in dieses Verzeichnis.

    python3 unterlagen.py --hinzufuegen bplan-4711.pdf --titel "B-Plan Nr. 4711" \\
        --typ bplan --stand 2019-05-14 --quelle "Stadt Köln, Ratsinformationssystem" \\
        --aussage "GRZ 0,35 · GFZ 0,9 · GH 11,5 m · Baugrenzen"
    python3 unterlagen.py --liste
    python3 unterlagen.py --nachpruefen
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext.belege import sha256

FORMAT = "firn-unterlagenregister"
VERSION = "0.1"

TYPEN = ["bplan", "flaechennutzungsplan", "baulast", "grundbuch", "altlasten", "gutachten",
         "vermessung", "denkmal", "erschliessung", "auskunft", "foto", "sonstiges"]


def lade(pfad: Path) -> dict:
    if pfad.exists():
        return json.loads(pfad.read_text())
    return {"format": FORMAT, "version": VERSION, "datenklasse": "K1 (Register)",
            "hinweis": "Dokumente der Klassen K2/K3 sind hier nur referenziert, nicht abgelegt.",
            "eintraege": []}


def speichern(register: dict, pfad: Path) -> None:
    pfad.write_text(json.dumps(register, indent=2, ensure_ascii=False) + "\n")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--register", default="unterlagen.json")
    p.add_argument("--hinzufuegen", metavar="DATEI")
    p.add_argument("--titel")
    p.add_argument("--typ", choices=TYPEN, default="sonstiges")
    p.add_argument("--stand", help="Stand des Dokuments, JJJJ-MM-TT")
    p.add_argument("--quelle", help="woher es stammt")
    p.add_argument("--aussage", help="welche Festsetzung oder Angabe es stuetzt")
    p.add_argument("--datenklasse", choices=["K1", "K2", "K3"], default="K1")
    p.add_argument("--liste", action="store_true")
    p.add_argument("--nachpruefen", action="store_true", help="Hashes neu bilden und vergleichen")
    args = p.parse_args(argv)

    pfad = Path(args.register)
    register = lade(pfad)

    if args.hinzufuegen:
        datei = Path(args.hinzufuegen)
        if not datei.exists():
            raise SystemExit(f"{datei} nicht gefunden.")
        if not args.titel:
            raise SystemExit("--titel ist erforderlich.")
        eintrag = {
            "id": f"U{len(register['eintraege']) + 1:02d}",
            "titel": args.titel,
            "typ": args.typ,
            "datei": datei.name,
            "groesse_bytes": datei.stat().st_size,
            "sha256": sha256(datei),
            "stand": args.stand,
            "quelle": args.quelle,
            "aussage": args.aussage,
            "datenklasse": args.datenklasse,
            "erfasst_am": date.today().isoformat(),
        }
        register["eintraege"].append(eintrag)
        speichern(register, pfad)
        print(f"{eintrag['id']} aufgenommen: {eintrag['titel']} ({eintrag['sha256'][:12]})")
        if args.datenklasse in ("K2", "K3"):
            print(f"  HINWEIS: als {args.datenklasse} eingestuft — die Datei selbst gehoert nicht "
                  f"ins oeffentliche Repo, nur dieser Eintrag.")
        return 0

    if args.nachpruefen:
        abweichungen = 0
        for e in register["eintraege"]:
            datei = pfad.parent / e["datei"]
            if not datei.exists():
                print(f"  {e['id']} {e['titel']}: Datei nicht am Ablageort ({e['datei']})")
                continue
            jetzt = sha256(datei)
            if jetzt != e["sha256"]:
                print(f"  {e['id']} {e['titel']}: GEAENDERT seit Erfassung")
                print(f"      erfasst {e['sha256'][:16]} / jetzt {jetzt[:16]}")
                abweichungen += 1
            else:
                print(f"  {e['id']} {e['titel']}: unveraendert")
        return 1 if abweichungen else 0

    print(f"{pfad} — {len(register['eintraege'])} Eintraege")
    for e in register["eintraege"]:
        print(f"  {e['id']} [{e['datenklasse']}] {e['typ']:<16} {e['titel']}")
        print(f"      Stand {e.get('stand') or '—'} · {e.get('quelle') or 'Quelle offen'} · {e['sha256'][:12]}")
        if e.get("aussage"):
            print(f"      stuetzt: {e['aussage']}")
    if not register["eintraege"]:
        print("  (leer — mit --hinzufuegen befuellen)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
