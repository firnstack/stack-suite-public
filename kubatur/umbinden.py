#!/usr/bin/env python3
"""Eine Studie an ein erneuertes Kontextmodell binden — ohne sie neu zu zeichnen.

Das Kontextmodell wird erneuert, sobald sich eine Eingangsgröße bessert: eine
gemessene statt genäherte Geländehöhe, eine amtliche statt gerechnete
Grundstücksfläche, ein neuer ALKIS-Abzug. Dabei verschiebt sich regelmäßig auch
der **Bezugspunkt** — an einem Pilotgrundstück um einige Zentimeter. Und weil die Baukörper in
lokalen Koordinaten *ab diesem Punkt* liegen, würde ein bloßes Umschreiben des
Hashes das Gebäude um genau diesen Betrag über das Grundstück schieben.

Das ist die Falle, die DR-0021 mit der Hash-Bindung aufspannt: sie verhindert
richtigerweise, dass eine Studie gegen einen fremden Kontext gerechnet wird — und
lässt offen, was stattdessen zu tun ist. Zwei falsche Antworten liegen nahe: den
Hash von Hand überschreiben (verschiebt das Gebäude) oder die Studie neu zeichnen
(wirft die Entwurfsarbeit weg).

Die richtige ist eine **Koordinatentransformation**: Der Bezugspunkt bewegt sich,
das Gebäude nicht. Jede lokale Koordinate wird um die Differenz der beiden
Bezugspunkte gegenläufig verschoben, damit sie dieselbe Stelle der Erde
bezeichnet wie vorher.

    python3 umbinden.py kubatur.json --alt kontext.json --neu kontext-neu.json \\
        --output kubatur-neu.json

Umgebunden wird nur, wenn beide Kontexte **dasselbe Grundstück** beschreiben.
Weicht die Geometrie ab, ist das kein Umbinden mehr, sondern ein anderes
Grundstück — dann bricht der Lauf ab.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

FORMAT_KONTEXT = "firn-kubatur-kontext"
# Ein Flurstueck, zweimal abgerufen, weicht in den Stuetzpunkten um Rundung ab.
# Alles darueber ist eine andere Grenze, nicht dieselbe in anderer Schreibweise.
TOLERANZ_M = 0.05


def _lade_kontext(pfad: Path) -> dict:
    d = json.loads(pfad.read_text())
    if d.get("format") != FORMAT_KONTEXT:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT_KONTEXT!r}, "
                         f"gefunden {d.get('format')!r}")
    return d


def _utm(kontext: dict) -> list[tuple[float, float]]:
    """Grundstücksring in absoluten Koordinaten — die einzige vergleichbare Form."""
    bp = kontext["bezugspunkt"]
    return [(round(p[0] + bp["utm32_e"], 2), round(p[1] + bp["utm32_n"], 2))
            for p in kontext["grundstueck"]["ring_lokal"]]


def dasselbe_grundstueck(alt: dict, neu: dict) -> tuple[bool, str]:
    """Beschreiben beide Kontexte dieselbe Fläche? Reihenfolge egal, Lage nicht."""
    ka = alt["grundstueck"].get("kennung")
    kn = neu["grundstueck"].get("kennung")
    ua, ub = sorted(_utm(alt)), sorted(_utm(neu))
    if len(ua) != len(ub):
        return False, (f"Die Grenze hat {len(ua)} statt {len(ub)} Stützpunkte. Das ist "
                       f"keine neue Messung derselben Grenze, sondern eine andere.")
    weit = max(max(abs(a[0] - b[0]), abs(a[1] - b[1])) for a, b in zip(ua, ub))
    if weit > TOLERANZ_M:
        return False, (f"Die Stützpunkte weichen um bis zu {weit:.2f} m ab (zulässig "
                       f"{TOLERANZ_M:.2f} m). Das ist ein anderes Grundstück oder eine "
                       f"geänderte Grenze — dann ist die Studie neu zu zeichnen, nicht "
                       f"umzubinden.")
    if ka and kn and str(ka) != str(kn):
        return False, f"Kennung {ka!r} gegen {kn!r} — zwei verschiedene Flurstücke."
    return True, f"gleiche Grenze, größte Abweichung {weit * 100:.1f} cm"


def versatz(alt: dict, neu: dict) -> tuple[float, float]:
    a, b = alt["bezugspunkt"], neu["bezugspunkt"]
    return (b["utm32_e"] - a["utm32_e"], b["utm32_n"] - a["utm32_n"])


def verschiebe(wert, dx: float, dy: float, pfad: str, protokoll: list[str]):
    """Lokale Koordinaten gegenläufig verschieben — das Gebäude bleibt stehen."""
    if isinstance(wert, dict):
        return {k: verschiebe(v, dx, dy, f"{pfad}.{k}", protokoll) for k, v in wert.items()}
    if isinstance(wert, list):
        if (len(wert) == 2 and all(isinstance(x, (int, float)) for x in wert)
                and not isinstance(wert[0], bool)):
            protokoll.append(pfad)
            return [round(wert[0] - dx, 4), round(wert[1] - dy, 4)]
        return [verschiebe(v, dx, dy, f"{pfad}[{i}]", protokoll)
                for i, v in enumerate(wert)]
    return wert


# Felder, die lokale Koordinaten tragen. Bewusst eine Liste und keine Heuristik
# ueber alle Zahlenpaare: eine Groesse wie [breite, tiefe] ist auch ein Paar,
# darf aber nicht verschoben werden.
KOORDINATENFELDER = ("mitte", "ring_lokal", "punkte_lokal", "baufenster_lokal")


def umbinden(studie: dict, alt: dict, neu: dict, neu_datei: str,
             neu_hash: str) -> tuple[dict, list[str], tuple[float, float]]:
    dx, dy = versatz(alt, neu)
    protokoll: list[str] = []
    raus = json.loads(json.dumps(studie))          # tiefe Kopie

    def durchgehen(knoten, pfad: str):
        if isinstance(knoten, dict):
            for k, v in knoten.items():
                if k in KOORDINATENFELDER:
                    knoten[k] = verschiebe(v, dx, dy, f"{pfad}.{k}", protokoll)
                else:
                    durchgehen(v, f"{pfad}.{k}")
        elif isinstance(knoten, list):
            for i, v in enumerate(knoten):
                durchgehen(v, f"{pfad}[{i}]")

    durchgehen(raus, "")
    raus.setdefault("kontext", {})
    raus["kontext"] = {**raus["kontext"], "datei": neu_datei, "sha256": neu_hash}
    raus.setdefault("format", "firn-kubatur-studie")
    raus["umgebunden"] = {
        "von": alt["grundstueck"].get("kennung"),
        "versatz_bezugspunkt_m": [round(dx, 3), round(dy, 3)],
        "verschobene_felder": len(protokoll),
        "hinweis": "Lokale Koordinaten wurden gegenlaeufig zum Bezugspunkt verschoben. "
                   "Das Gebaeude steht an derselben Stelle der Erde wie vorher.",
    }
    return raus, protokoll, (dx, dy)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("studie", help="kubatur.json der bestehenden Studie")
    p.add_argument("--alt", required=True, help="Kontext, gegen den gezeichnet wurde")
    p.add_argument("--neu", required=True, help="erneuerter Kontext")
    p.add_argument("--output", help="umgebundene Studie schreiben")
    args = p.parse_args(argv)

    studie = json.loads(Path(args.studie).read_text())
    alt, neu = _lade_kontext(Path(args.alt)), _lade_kontext(Path(args.neu))

    vermerkt = (studie.get("kontext") or {}).get("sha256")
    tatsaechlich = hashlib.sha256(Path(args.alt).read_bytes()).hexdigest()
    if vermerkt and vermerkt != tatsaechlich:
        raise SystemExit(
            f"{Path(args.alt).name} ist nicht der Kontext, gegen den gezeichnet wurde.\n"
            f"  in der Studie vermerkt: {vermerkt}\n"
            f"  diese Datei           : {tatsaechlich}\n"
            f"  Ohne den urspruenglichen Kontext laesst sich der Versatz nicht bestimmen.")

    gleich, begruendung = dasselbe_grundstueck(alt, neu)
    print("Studie umbinden")
    print("=" * 62)
    print(f"  Grundstueck : {begruendung}")
    if not gleich:
        raise SystemExit(f"  ABBRUCH: {begruendung}")

    neu_hash = hashlib.sha256(Path(args.neu).read_bytes()).hexdigest()
    raus, protokoll, (dx, dy) = umbinden(studie, alt, neu, Path(args.neu).name, neu_hash)

    print(f"  Bezugspunkt : {dx:+.3f} / {dy:+.3f} m verschoben")
    print(f"  Verschoben  : {len(protokoll)} Koordinatenfeld(er)")
    for eintrag in protokoll[:8]:
        print(f"                {eintrag}")
    if len(protokoll) > 8:
        print(f"                … und {len(protokoll) - 8} weitere")
    a_f = alt["grundstueck"].get("flaeche_m2")
    n_f = neu["grundstueck"].get("flaeche_m2")
    if a_f != n_f:
        print(f"  Flaeche     : {a_f} -> {n_f} m2 "
              f"[{neu['grundstueck'].get('flaeche_herkunft', '?').split(' —')[0]}] — "
              f"alle Verhaeltniszahlen aendern sich entsprechend")
    a_g = alt["bezugspunkt"].get("gelaende_m_nhn")
    n_g = neu["bezugspunkt"].get("gelaende_m_nhn")
    if a_g != n_g:
        print(f"  Gelaende    : {a_g} -> {n_g} m NHN")

    if args.output:
        Path(args.output).write_text(json.dumps(raus, ensure_ascii=False, indent=1))
        print(f"\n{args.output} geschrieben.")
        print("Jetzt neu rechnen — die Kennzahlen sind noch die alten:")
        print(f"  python3 kennzahlen.py {args.output} --kontext {args.neu} "
              f"--recht <planungsrecht.yaml> --output kennzahlen.json")
    else:
        print("\n(nichts geschrieben — mit --output speichern)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
