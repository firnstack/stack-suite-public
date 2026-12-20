#!/usr/bin/env python3
"""Welche Fassung laeuft hier eigentlich?

Der Anlass ist eine Frage des Gruenders am 18.10.2026 — "ist die letzte
Fassung online?" — und die Tatsache, dass sie nicht zu beantworten war. Der
Dienst nannte seine Fassung nicht, und die Antwort musste aus Commit-Zeiten
und Dateizeitstempeln auf dem Arbeitsrechner rekonstruiert werden. Eine
rekonstruierte Antwort auf diese Frage ist keine.

**Warum ein Stempel und nicht git.** Auf dem Server gibt es kein git:
`hochladen.sh` ueberträgt mit rsync und schliesst `.git` aus. Der Dienst
koennte dort also gar nicht nachsehen. Er liest deshalb eine Datei, die beim
Hochladen geschrieben wird — und nur die. Ein zweiter Weg (hier git, dort
Datei) waere eine zweite Wahrheit (DR-0014 Auflage 4): lokal gruen, auf dem
Server etwas anderes, und niemand merkt es.

**Was der Stempel ausdruecklich mitfuehrt: ob der Arbeitsbaum sauber war.**
`hochladen.sh` ueberträgt das Arbeitsverzeichnis, nicht einen Commit. Push
und Deploy sind damit zwei unabhaengige Vorgaenge: ein Push aendert am
Server nichts, und ein Deploy kann Code mitnehmen, den es in keinem Commit
gibt. Ein Stempel, der nur den Commit nennt, wuerde in genau diesem Fall
etwas Falsches behaupten. `sauber: false` heisst: was hier laeuft, steht so
in keinem Repository.

**Datenklasse K1.** Der Stempel enthaelt Commit-Kurzhashes zweier
oeffentlicher Repositorien, einen Zeitpunkt und Zahlen. Keine Pfade — ein
Pfad kann eine Anschrift tragen (siehe `fehlerspur` in server.py) —, keine
Rechnernamen, keine Nutzernamen.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HIER = Path(__file__).resolve().parent
# FIRN_FASSUNG_STEMPEL nur fuer den Prueflauf (#214, Block 75): der Server im
# Test liest einen eigenen Stempel statt des einen auf dem Arbeitsrechner.
# Auflage Chat 01 (28.11.2026): „nur im Test“ muss bewacht sein — die
# Variable wirkt nur zusammen mit FIRN_PRUEFLAUF=1, und Block 75 prüft, dass
# die Dienstdatei keine der beiden setzt.
STEMPEL = Path(os.environ.get("FIRN_FASSUNG_STEMPEL")
               if os.environ.get("FIRN_PRUEFLAUF") == "1" and os.environ.get("FIRN_FASSUNG_STEMPEL")
               else HIER / "fassung.json")

# Die Repositorien, die zusammen den laufenden Dienst ausmachen. stack-spec
# steht bewusst NICHT dabei: hochladen.sh überträgt es nicht, und ein
# Stempel, der eine Fassung nennt, die drüben gar nicht liegt, ist schlimmer
# als keine Angabe.
REPOS = ("site-context", "stack-suite")


def _git(wurzel: Path, repo: str, *args: str) -> str | None:
    try:
        fertig = subprocess.run(("git", "-C", str(wurzel / repo), *args),
                                capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return fertig.stdout.strip() if fertig.returncode == 0 else None


def _utc(iso: str | None) -> str | None:
    if not iso:
        return None
    try:
        # git schreibt bei UTC ein "Z", das fromisoformat vor Python 3.11 nicht liest.
        return (datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
                .strftime("%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return None


def erhebe(wurzel: Path, pruefungen: dict | None = None) -> dict:
    """Den Stempel aus dem Arbeitsverzeichnis erheben (Arbeitsrechner)."""
    repos = {}
    for repo in REPOS:
        if not (wurzel / repo / ".git").exists():
            repos[repo] = {"commit": None, "sauber": None,
                           "warum": "kein git-Repository an dieser Stelle"}
            continue
        offen = _git(wurzel, repo, "status", "--porcelain")
        zweig = _git(wurzel, repo, "rev-parse", "--abbrev-ref", "HEAD")
        # "ungepusht" ist eine eigene Angabe: ein sauberer Arbeitsbaum sagt
        # nichts darueber, ob der Commit auch irgendwo anders liegt.
        # `@{u}` scheitert in manchen Arbeitskopien mit "Needed a single
        # revision", obwohl branch.<zweig>.remote gesetzt ist; dann wird der
        # Fernzweig beim Namen genannt. Schlaegt auch das fehl, bleibt die
        # Angabe None — geraten wird sie nicht.
        vor = _git(wurzel, repo, "rev-list", "--count", "@{u}..HEAD")
        if vor is None and zweig:
            vor = _git(wurzel, repo, "rev-list", "--count",
                       f"origin/{zweig}..HEAD")
        repos[repo] = {
            "commit": _git(wurzel, repo, "rev-parse", "--short", "HEAD"),
            # Commit-Zeit in UTC: der Ordnungsschluessel fuer #128 (entscheide.py).
            # Auf dem Server gibt es kein git, also muss sie im Stempel stehen.
            "zeit": _utc(_git(wurzel, repo, "show", "-s", "--format=%cI", "HEAD")),
            "zweig": zweig,
            "sauber": (offen == "") if offen is not None else None,
            "geaenderte_dateien": (len([z for z in offen.splitlines() if z])
                                   if offen else 0),
            "ungepusht": int(vor) if (vor or "").isdigit() else None,
        }
    stempel = {
        "format": "firn-fassung",
        "version": "1",
        "hochgeladen": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repos": repos,
    }
    if pruefungen:
        stempel["pruefungen"] = pruefungen
    return stempel


def lies() -> dict:
    """Den Stempel lesen — oder ehrlich sagen, dass es keinen gibt."""
    if not STEMPEL.exists():
        # Kein Raten. Ein Dienst aus dem Arbeitsverzeichnis heraus hat keine
        # hochgeladene Fassung, und das ist eine Tatsache und kein Fehler.
        return {"format": "firn-fassung", "version": "1",
                "hochgeladen": None, "repos": {},
                "warum": ("Kein Fassungsstempel vorhanden. Dieser Dienst ist "
                          "nicht ueber hochladen.sh auf diese Maschine "
                          "gekommen — vermutlich laeuft er aus einem "
                          "Arbeitsverzeichnis.")}
    try:
        return json.loads(STEMPEL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"format": "firn-fassung", "version": "1",
                "hochgeladen": None, "repos": {},
                "warum": "Der Fassungsstempel ist unlesbar."}


def erzeugt_mit(wurzel: Path | None = None) -> dict | None:
    """Mit welchem Code ein Artefakt gerade erzeugt wird (#128).

    Dieselbe Quelle wie /fassung, nur je nach Maschine: liegt ein
    git-Arbeitsbaum daneben (Arbeitsrechner), gilt er — ein lokaler Stempel
    kann von einem aelteren Hochladen stammen. Auf dem Server gibt es kein
    git, dort gilt der Stempel. None, wenn keins von beiden etwas weiss;
    entscheide.py sagt dann "moeglicherweise ueberholt".
    """
    w = wurzel or HIER.parent.parent
    if all((w / r / ".git").exists() for r in REPOS):
        repos = erhebe(w)["repos"]
    else:
        repos = lies().get("repos") or {}
    raus = {r: {"commit": e.get("commit"), "zeit": e.get("zeit"), "sauber": e.get("sauber")}
            for r, e in repos.items() if e.get("commit")}
    return raus or None


def satz(stempel: dict | None = None) -> str:
    """Eine Zeile fuer Menschen — die Antwort auf 'ist das online?'."""
    s = stempel if stempel is not None else lies()
    if not s.get("hochgeladen"):
        return s.get("warum", "Fassung unbekannt.")
    teile = []
    for repo, eintrag in sorted((s.get("repos") or {}).items()):
        stueck = f"{repo} {eintrag.get('commit') or '?'}"
        if eintrag.get("sauber") is False:
            stueck += (f" + {eintrag.get('geaenderte_dateien', 0)} "
                       "nicht eingecheckte Aenderung(en)")
        if eintrag.get("ungepusht"):
            stueck += f", {eintrag['ungepusht']} ungepusht"
        teile.append(stueck)
    return f"Hochgeladen {s['hochgeladen']}: " + " · ".join(teile)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description="Fassungsstempel schreiben oder anzeigen.")
    p.add_argument("--schreiben", metavar="WURZEL",
                   help="Arbeitsverzeichnis (…/firnstack); schreibt fassung.json")
    p.add_argument("--pruefungen", metavar="JSON",
                   help='z. B. \'{"stack-suite": 654}\'')
    a = p.parse_args(argv)
    if a.schreiben:
        zahlen = json.loads(a.pruefungen) if a.pruefungen else None
        stempel = erhebe(Path(a.schreiben).resolve(), zahlen)
        STEMPEL.write_text(json.dumps(stempel, ensure_ascii=False, indent=1),
                           encoding="utf-8")
        print(satz(stempel))
        return 0
    print(satz())
    return 0


if __name__ == "__main__":
    sys.exit(main())
