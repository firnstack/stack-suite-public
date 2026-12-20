#!/usr/bin/env python3
"""Die gespeicherten Ausgaben des Prüfbeispiels neu erzeugen (#141 i).

`beispiel/kennzahlen.json`, `residualwert.json`, `mengengeruest.json`,
`systemabdeckung.json`, `uebergabe/`, `kubatur.html` und `voranfrage.html` stammten vom
12.09.2026 und waren mit dem Code von damals gerechnet (unter anderem
Gebäudeklasse 3). Kein Test las sie, also fiel es niemandem auf. Der README
nutzt sie als Eingang für den Residualwert.

Dieses Skript ist die eine Stelle, an der die Kette des Beispiels steht —
mit denselben Aufrufen wie die Schritte 3 bis 8 des Prüflaufs. Block 79
erzeugt alles in ein leeres Verzeichnis und verlangt Gleichheit mit dem
Eingecheckten bis auf Datum und Fassung. Wer am Rechenkern etwas ändert,
lässt das Skript laufen und checkt die Ausgaben mit ein.

Aufruf:

    python3 beispiel_erneuern.py            # schreibt nach beispiel/
    python3 beispiel_erneuern.py ZIEL       # schreibt nach ZIEL/
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
B = HIER / "beispiel"
VARIANTE = "A"

# Datum und Fassung ändern sich bei jedem Lauf; alles andere muss gleich sein.
FLUECHTIG = ("gerechnet_am", "erzeugt_mit", "erzeugt_am", "stand_abruf")


def kette(ziel: Path) -> list[tuple[str, list[str]]]:
    """Die Aufrufe in Reihenfolge, je mit Namen für die Meldung."""
    return [
        ("Kennzahlen", ["kennzahlen.py", str(B / "kubatur-vorschau.json"),
                        "--kontext", str(B / "kontext.json"), "--recht", str(B / "planungsrecht.yaml"),
                        "--erschliessung", str(B / "erschliessung.json"),
                        "--output", str(ziel / "kennzahlen.json")]),
        ("Übergabe", ["config.py", str(B / "kubatur-vorschau.json"), "--variante", VARIANTE,
                      "--kontext", str(B / "kontext.json"), "--recht", str(B / "planungsrecht.yaml"),
                      "--erschliessung", str(B / "erschliessung.json"),
                      "--gewerke", str(B / "gewerke.yaml"),
                      "--massenanteile", str(B / "gewerke-massenanteile.yaml"),
                      "--output-dir", str(ziel / "uebergabe")]),
        ("Systemabdeckung", ["gewerke.py", "--gewerke", str(B / "gewerke.yaml"),
                             "--massenanteile", str(B / "gewerke-massenanteile.yaml"),
                             "--output", str(ziel / "systemabdeckung.json")]),
        ("Mengengerüst", ["stueckliste.py", str(B / "kubatur-vorschau.json"),
                          "--variante", VARIANTE, "--kontext", str(B / "kontext.json"),
                          "--recht", str(B / "planungsrecht.yaml"), "--gewerke", str(B / "gewerke.yaml"),
                          "--oeffnungen", str(B / "oeffnungen.yaml"),
                          "--output", str(ziel / "mengengeruest.json")]),
        ("Residualwert", ["residualwert.py", str(ziel / "kennzahlen.json"), "--variante", VARIANTE,
                          "--kalkulation", str(B / "kalkulation.yaml"),
                          "--mengengeruest", str(ziel / "mengengeruest.json"),
                          "--gewerke", str(B / "gewerke.yaml"),
                          "--bodenrichtwert", str(B / "bodenrichtwert.json"),
                          "--spanne", "0.10", "--output", str(ziel / "residualwert.json")]),
        # deck.gl liegt nicht im Repo (vendor/HOLEN.md); die Seite verweist
        # auf die Datei daneben, wie die bisher eingecheckte.
        # Rechtsdatei relativ (cwd = kubatur/): die Seite schreibt den Pfad in
        # die Studie, und ein absoluter trug den Benutzerpfad des Rechners ins
        # öffentliche Repo — und machte Block 79 auf jedem anderen Checkout rot
        # (Chat 16, 22.11.2026; Block 167).
        ("3D-Seite", ["oberflaeche.py", "--kontext", str(B / "kontext.json"),
                      "--recht", "beispiel/planungsrecht.yaml", "--studie", str(B / "kubatur.json"),
                      "--deckgl", "deck.gl.min.js", "--output", str(ziel / "kubatur.html")]),
        ("Voranfrage", ["voranfrage.py", str(ziel / "kennzahlen.json"),
                        "--kontext", str(B / "kontext.json"), "--variante", VARIANTE,
                        "--output", str(ziel / "voranfrage.html")]),
    ]


def erneuere(ziel: Path) -> int:
    ziel.mkdir(parents=True, exist_ok=True)
    for name, aufruf in kette(ziel):
        r = subprocess.run([sys.executable, *aufruf], cwd=HIER, capture_output=True, text=True)
        if r.returncode != 0:
            print(f"{name}: Abbruch\n{r.stderr.strip()[-600:]}", file=sys.stderr)
            return 1
        print(f"  {name:<16}: geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(erneuere(Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else B))
