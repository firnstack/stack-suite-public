"""Was der Prüflauf braucht, das nicht in diesem Repo liegt (#214).

Vorfall (22.11.2026, #210 (g)): „1091 · 599 grün“ galt nur für den
Arbeitsbaum eines Rechners. Auf einem frischen Klon kam der Prüfserver ohne
`vendor/deck.gl.min.js` nicht hoch, und der Lauf brach mit einem Traceback
ab, ohne Grund. Mit der Datei waren es dann 28 rote Prüfungen, keine wegen
des Codes: Geschwister-Repos, das private `org`, der Ordner `daten/`.
Ein rotes Ergebnis, das niemand versteht, wird irgendwann übergangen.

Deshalb steht hier jede Voraussetzung **einmal**, mit Art und Abhilfe:

- **pflicht:** Ohne sie läuft die Kette nicht. Der Lauf bricht **vor dem
  ersten Block** ab: „Voraussetzung fehlt: …“, mit Abhilfe.
- **wahl:** Nur einzelne Blöcke brauchen sie. Diese Blöcke melden „nicht
  ausgeführt, weil …“, nie still grün und nie ohne Grund rot. Der Lauf endet
  dann mit Code 3 („unvollständig“), nicht mit 0. `hochladen.sh` verlangt 0
  und deployt also nur nach einem vollständigen Lauf.

Netz: Die meisten Blöcke laufen ohne (Block 29, 04.10.2026: „Ein Prüflauf,
der am Netz der Maschine hängt, prüft nicht den Code“). Die Blöcke 104 und
105 rechnen aber einen echten Lauf mit Abrufen bei den Landesdiensten. Das
stand hier bis zum 28.11.2026 falsch („Netz braucht der Prüflauf nicht“);
gefunden hat es ein Lauf ohne Netz (sandbox-exec, Auflage Chat 01), in dem
Teile von 104 auf leeren Daten grün blieben.

Nicht mehr Voraussetzung: der Fassungsstempel `fassung.json`. Block 75 schreibt
seit #214 seinen eigenen.
"""
from __future__ import annotations

import hashlib
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent
WURZEL = HIER.parents[1]
CHROME_MAC = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def deckgl_soll() -> str:
    """Die Prüfsumme der geholten deck.gl-Datei — eine Stelle, auch für holen.sh."""
    return (HIER / "vendor" / "deck.gl.sha256").read_text().split()[0]


def _deckgl(wurzel: Path) -> str | None:
    pfad = wurzel / "stack-suite" / "kubatur" / "vendor" / "deck.gl.min.js"
    if not pfad.exists():
        return "vendor/deck.gl.min.js fehlt"
    if hashlib.sha256(pfad.read_bytes()).hexdigest() != deckgl_soll():
        return "vendor/deck.gl.min.js ist nicht die geprüfte Fassung (Prüfsumme weicht ab)"
    return None


def _repo(name: str):
    def pruefe(wurzel: Path) -> str | None:
        return None if (wurzel / name).is_dir() else f"{name}/ liegt nicht neben stack-suite"
    return pruefe


def _modul(name: str, paket: str):
    def pruefe(_: Path) -> str | None:
        return None if importlib.util.find_spec(name) else f"Python-Modul {name} fehlt ({paket})"
    return pruefe


def _programm(*namen: str):
    def pruefe(_: Path) -> str | None:
        return None if any(shutil.which(n) for n in namen) else f"Programm {namen[0]} nicht gefunden"
    return pruefe


def _da(pfad: str) -> bool:
    """Gibt es die Datei und ist sie lesbar? Unlesbar zählt als nicht da
    (unter einer Sandbox wirft Path.exists in Python 3.9 PermissionError)."""
    try:
        return Path(pfad).exists()
    except OSError:
        return False


def chrome() -> str | None:
    """Der Pfad zu Chrome oder Chromium, sonst None (Blöcke 155, 156)."""
    for c in (CHROME_MAC, shutil.which("google-chrome") or "", shutil.which("chromium") or ""):
        if c and _da(c):
            return c
    return None


NETZ_PROBE = "https://ogc-api.nrw.de/"   # der Host, den die Läufe in 104 und 105 rufen


def _netz(_: Path) -> str | None:
    """Auf demselben Weg wie die Blöcke (urlopen, also auch über einen Proxy
    aus der Umgebung). Jede HTTP-Antwort heißt: erreichbar."""
    import urllib.error
    import urllib.request
    try:
        urllib.request.urlopen(NETZ_PROBE, timeout=8).close()
        return None
    except urllib.error.HTTPError:
        return None
    except (OSError, ValueError):
        return "keine Verbindung zu ogc-api.nrw.de (Landesdienste)"


def _chrome(_: Path) -> str | None:
    return None if chrome() else "Chrome oder Chromium nicht gefunden"


def _schema(wurzel: Path) -> str | None:
    if not (wurzel / "org" / "extern" / "gbxml" / "gbxml-7.03.xsd").exists():
        return "das gbXML-Schema liegt nur im privaten org (Lizenz ungeklärt)"
    return None if shutil.which("xmllint") else "Programm xmllint nicht gefunden"


def _geschichte(wurzel: Path) -> str | None:
    """Volle git-Geschichte in stack-suite und site-context (Block 67 prüft
    Entscheide gegen ihre Commits). In einem flachen Klon fehlen die alten
    Commits; Block 67 war dort rot, obwohl nichts kaputt war (Cloud-Umgebung
    des Arbeitsplatzes Bauen, bis 13.12.2026). Jetzt: nicht ausgeführt, mit Grund."""
    flach = []
    for name in ("stack-suite", "site-context"):
        if not (wurzel / name / ".git").exists():
            continue
        r = subprocess.run(["git", "-C", str(wurzel / name), "rev-parse", "--is-shallow-repository"],
                           capture_output=True, text=True)
        if r.stdout.strip() == "true":
            flach.append(name)
    return f"flacher git-Klon ({', '.join(flach)}): ältere Commits fehlen" if flach else None


def _python(_: Path) -> str | None:
    return None if sys.version_info >= (3, 9) else f"Python {sys.version.split()[0]}, gebraucht ab 3.9"


# Schlüssel, Art, Prüfung, Abhilfe, wer es braucht.
VORAUSSETZUNGEN = [
    ("python", "pflicht", _python, "Python 3.9 oder neuer", "alles"),
    ("pyyaml", "pflicht", _modul("yaml", "PyYAML"), "pip3 install pyyaml", "Rechtsrahmen, Kalkulation"),
    ("jsonschema", "pflicht", _modul("jsonschema", "jsonschema"), "pip3 install jsonschema",
     "Projekt-Config, Block 52"),
    ("node", "pflicht", _programm("node", "nodejs"), "Node.js installieren",
     "jedes erzeugte JavaScript (node --check), Kreuzprüfungen Browser gegen Python"),
    ("git", "pflicht", _programm("git"), "git installieren", "Fassungsstempel, Blöcke 67, 80, 95, 167"),
    ("site-context", "pflicht", _repo("site-context"), "git clone …/site-context neben stack-suite",
     "Kontextmodell, Block 9"),
    ("pv-kern", "pflicht", _repo("pv-kern"), "git clone …/pv-kern neben stack-suite",
     "Solarpflicht-Vorprüfung (pv_kern.solarpflicht, nur Standardbibliothek)"),
    ("stack-spec", "pflicht", _repo("stack-spec"), "git clone …/stack-spec neben stack-suite",
     "Schema, Fundstellen, Nachweisschicht"),
    ("catalog-community", "pflicht", _repo("catalog-community"),
     "git clone …/catalog-community neben stack-suite", "Bauteilkatalog: Mengengerüst, Residualwert"),
    ("deckgl", "pflicht", _deckgl, "bash vendor/holen.sh (deck.gl 9.3.11, Apache-2.0)",
     "Prüfserver, 3D-Seite"),
    ("org", "wahl", _repo("org"), "nur intern: org ist privat",
     "Infra-Skripte und Rechtstexte (Blöcke 48, 93, 95, 97, 99, 100, 104, 109, 113)"),
    ("gbxml-schema", "wahl", _schema, "nur intern: org/extern/gbxml und xmllint",
     "Schemaprüfung gbXML (Blöcke 131, 132, 141, 144)"),
    ("website", "wahl", _repo("website"), "git clone …/website neben stack-suite", "Gestaltung (Block 86)"),
    ("daten", "wahl", _repo("daten"), "holen.py lädt die Landesbestände nach daten/",
     "echter Lauf mit Landesbeständen (Block 29), Kreisnamen in site-context"),
    ("projects", "wahl", _repo("projects"), "nur auf dem Rechner des Gründers: projects/ ist K2",
     "keine Werte, Orte und Kennzeichen aus Projekt 1 in K1 (Blöcke 69, 79, 80, 81, 82)"),
    ("netz", "wahl", _netz, "Netzverbindung zu den Landesdiensten",
     "echter Lauf mit Abrufen (Blöcke 104, 105)"),
    ("geschichte", "wahl", _geschichte, "git fetch --unshallow in stack-suite und site-context",
     "Entscheide gegen git (Block 67)"),
    ("chrome", "wahl", _chrome, "Google Chrome oder Chromium installieren",
     "Messung im Browser (Blöcke 155, 156)"),
]
ARTEN = ("pflicht", "wahl")


def pruefe(wurzel: Path = WURZEL) -> dict[str, dict]:
    """Je fehlender Voraussetzung: Art, Grund, Abhilfe, wer sie braucht."""
    raus = {}
    for schluessel, art, probe, abhilfe, wer in VORAUSSETZUNGEN:
        grund = probe(wurzel)
        if grund:
            raus[schluessel] = {"art": art, "grund": grund, "abhilfe": abhilfe, "wer": wer}
    return raus


def abbruchtext(fehlt: dict[str, dict]) -> str:
    """Der Text vor dem ersten Block, wenn eine Pflicht fehlt — sonst leer."""
    zeilen = [f"Voraussetzung fehlt: {v['grund']}.\n    Abhilfe: {v['abhilfe']}\n    gebraucht für: {v['wer']}"
              for v in fehlt.values() if v["art"] == "pflicht"]
    if not zeilen:
        return ""
    return ("\n".join(zeilen) + "\nKein Block ist gelaufen. Liste aller Voraussetzungen: "
            "stack-suite/kubatur/voraussetzungen.py\n")


if __name__ == "__main__":
    f = pruefe()
    for schluessel, art, _, abhilfe, wer in VORAUSSETZUNGEN:
        zustand = f"FEHLT: {f[schluessel]['grund']}" if schluessel in f else "da"
        print(f"  {art:8} {schluessel:18} {zustand}")
    sys.exit(1 if abbruchtext(f) else 0)
