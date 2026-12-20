#!/usr/bin/env python3
"""Lesen beide YAML-Leser dasselbe? — über alle Dateien des Arbeitsbereichs.

Der Stack soll ohne Zusatzpakete laufen. Ist PyYAML da, wird es benutzt; sonst
greift der eigene Leser in `recht.py`. Das ist nur so lange eine Zusicherung,
wie jemand sie prüft — sonst ist es eine Behauptung, die auf dem Rechner des
Nächsten auffliegt.

Genau das ist am 12.09.2026 passiert: In der Entwicklungsumgebung war PyYAML
installiert, alles grün. Auf einem Rechner ohne PyYAML brach die halbe Kette ab,
weil der Rückfall-Leser keine Listen kannte. Der Regressionslauf hatte eine
Umgebung geprüft und daraus auf beide geschlossen.

Dieser Lauf parst **jede** `.yaml` unter dem Arbeitsbereich zweimal und
vergleicht. Unterschiede in der Datumsbehandlung werden dabei angeglichen:
PyYAML macht aus `2026-09-07` ein `date`-Objekt, dieser Leser eine Zeichenkette
— und die Zeichenkette ist die richtige Antwort, weil das Schema sie verlangt
(siehe `config.py`, `_UNGESCHUETZT`).

    python3 pruefe_yaml.py [--kurz]
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recht                                                    # noqa: E402

REPOS = ("stack-suite", "stack-spec", "site-context", "agents", "catalog-community")


def angleichen(o):
    if isinstance(o, (datetime.date, datetime.datetime)):
        return o.isoformat()
    if isinstance(o, dict):
        return {str(k): angleichen(v) for k, v in o.items()}
    if isinstance(o, list):
        return [angleichen(v) for v in o]
    return o


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kurz", action="store_true", help="nur die Schlusszeile")
    p.add_argument("--wurzel", help="Arbeitsbereich (Standard: zwei Ebenen ueber hier)")
    args = p.parse_args(argv)

    try:
        import yaml
    except ImportError:
        print("PyYAML ist nicht installiert — ohne Vergleichsmassstab ist dieser "
              "Lauf sinnlos.\n  pip3 install pyyaml, dann erneut. Der Stack selbst "
              "braucht es weiterhin nicht.")
        return 0

    wurzel = Path(args.wurzel) if args.wurzel else Path(__file__).resolve().parents[2]
    dateien = sorted(d for repo in REPOS for d in (wurzel / repo).rglob("*.yaml")
                     if ".git" not in d.parts)
    if not dateien:
        print(f"Keine YAML-Dateien unter {wurzel} gefunden.")
        return 1

    gleich, abweichend = 0, []
    for datei in dateien:
        text = datei.read_text()
        try:
            soll = angleichen(yaml.safe_load(text))
        except Exception as e:                    # PyYAML selbst scheitert
            print(f"  uebersprungen {datei.relative_to(wurzel)}: PyYAML: {e}")
            continue
        try:
            ist = angleichen(recht._yaml_teilmenge(text))
        except SystemExit as e:
            abweichend.append((datei, f"eigener Leser bricht ab: {e}"))
            continue
        if ist == soll:
            gleich += 1
            if not args.kurz:
                print(f"  ok    {datei.relative_to(wurzel)}")
        else:
            a = json.dumps(soll, ensure_ascii=False, sort_keys=True, indent=0).splitlines()
            b = json.dumps(ist, ensure_ascii=False, sort_keys=True, indent=0).splitlines()
            erste = next((f"soll {x[:120]} / ist {y[:120]}"
                          for x, y in zip(a, b) if x != y), f"Laenge {len(a)} vs {len(b)}")
            abweichend.append((datei, erste))

    for datei, grund in abweichend:
        print(f"  FEHLT {datei.relative_to(wurzel)}\n          {grund}")
    print(f"{gleich} von {gleich + len(abweichend)} YAML-Dateien lesen beide Leser gleich.")
    return 1 if abweichend else 0


if __name__ == "__main__":
    sys.exit(main())
