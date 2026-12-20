"""Suche nach K2-Ortsbegriffen und Flurstückskennzeichen in K1-Repos.

Eine Quelle für zwei Wege: Block 80 prüft den Stand jeder Datei, die git in
einem K1-Repo führt; `verlauf()` prüft jeden Dateistand und jede
Commit-Nachricht der ganzen Geschichte (Steuern 19.12.2026, Backlog #156:
stack-suite und site-context sind seit dem 19.12.2026 öffentlich, und ein
Fund, der nur noch im Verlauf steht, ist genauso veröffentlicht).

Die Begriffe stehen hier NICHT im Code, sonst wäre die Suche selbst der Fund.
Sie kommen zur Laufzeit aus projects/ (K2). Jede Meldung nennt Datei, Stand
und die Nummer des Begriffs, nie den Begriff. Läuft nur dort, wo projects/
liegen darf (Mac, EU-VM-Runner; DR-0012).

Aufruf für den Verlauf:
    python3 k2suche.py --projects ../../projects ../../stack-suite ../../site-context
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

GEMEINDEN = {"koeln", "köln", "stadt", "flur", "straße", "strasse"}
# Gemeinde(5-6)-Flur(3)-Nummer(4-5), mit - _ / oder Leerzeichen; und Prosa.
KZMUSTER = re.compile(r"\b(\d{5,6})[-_/ ](\d{3})[-_/ ](\d{4,5})\b")
KZPROSA = re.compile(r"flur\s*0*(\d{1,3})\D{1,25}?(?:flurst(?:ü|ue)ck|nr\.?)\s*0*(\d{1,5})\b")
KZNUMMER = re.compile(r"(?:flurst(?:ü|ue)ck\w*|kennung)\W{0,3}.{0,40}?(?<!\d)0*(\d{1,5})(?!\d)", re.S)


def stamm(t) -> str:
    t = re.sub(r"(?i)(stra(ss|ß)e|str\.?)$", "", (t or "").strip()).strip().lower()
    w = max(re.findall(r"[a-zäöüß]{5,}", t) or [""], key=len)
    return w[:-2] if w.endswith("er") and len(w) > 7 else w


def begriffe(grundstuecke) -> tuple[list[str], set[tuple[int, int]]]:
    """Ortsbegriffe und (Flur, Nummer) aus den grundstueck.geojson von projects/."""
    worte, kennz = set(), set()
    for f in grundstuecke:
        try:
            g = json.loads(Path(f).read_text())
        except (OSError, ValueError):
            continue
        ad = g.get("adresse") or {}
        fs = g.get("flurstueck") or {}
        if str(fs.get("flur") or "").isdigit() and str(fs.get("kennung") or "").isdigit():
            kennz.add((int(fs["flur"]), int(fs["kennung"])))
        ordner = Path(f).parent.name
        for t in (ad.get("strasse"), fs.get("gemarkung"), fs.get("lagebezeichnung"),
                  ordner.split("-", 1)[1] if "-" in ordner else ""):
            w = stamm(t)
            if len(w) >= 5 and w not in GEMEINDEN:
                worte.add(w)
    return sorted(worte), kennz


def grundstuecke(projects: Path) -> list[Path]:
    """Die versionierten projekt*/grundstueck.geojson (wie Block 80)."""
    r = subprocess.run(["git", "-C", str(projects), "ls-files", "-z", "--",
                        ":(glob)projekt*/grundstueck.geojson"], capture_output=True, text=True)
    if (projects / ".git").exists() and r.returncode == 0:
        return sorted(projects / n for n in r.stdout.split("\0") if n)
    return sorted(projects.glob("projekt*/grundstueck.geojson"))


def gruende(txt: str, worte, kennz) -> list[str]:
    """Was in einem Text steht, als Nummern: „Begriff i“, „Kennzeichen“, „Nummer“."""
    txt = txt.lower()
    raus = [f"Begriff {i}" for i, w in enumerate(worte, 1) if w in txt]
    paare = {(int(m.group(2)), int(m.group(3))) for m in KZMUSTER.finditer(txt)}
    paare |= {(int(m.group(1)), int(m.group(2))) for m in KZPROSA.finditer(txt)}
    if paare & kennz:
        raus.append("Kennzeichen")
    elif {int(m.group(1)) for m in KZNUMMER.finditer(txt)} & {k[1] for k in kennz}:
        raus.append("Nummer")
    return raus


def stand(repos, worte, kennz) -> tuple[list[str], list[str]]:
    """Jede Datei, die git führt, im Arbeitsbaum (Block 80)."""
    funde, binaer = [], []
    for repo in repos:
        ls = subprocess.run(["git", "-C", str(repo), "ls-files"], capture_output=True, text=True)
        for n in ls.stdout.splitlines():
            p = repo / n
            if not p.is_file():
                continue
            roh = p.read_bytes()
            if b"\0" in roh[:8192]:
                binaer.append(f"{repo.name}/{n}")
                continue
            for g in gruende(roh.decode("utf-8", errors="ignore"), worte, kennz):
                funde.append(f"{repo.name}/{n} ({g})")
    return funde, binaer


def verlauf(repo: Path, worte, kennz) -> tuple[list[str], int, int]:
    """Jeder Dateistand und jede Commit-Nachricht aller Refs des Repos.

    Sieht, was `rev-list --all` sieht: Zweige, Marken und jede andere Ref,
    die vorher geholt wurde (im Ausliefern-Lauf auch refs/pull/*/head,
    Review PR 22 A2). Dazu Autor- und Committer-Felder und die Nachrichten
    annotierter Marken. Nicht sichtbar: Objekte, die GitHub nach einem
    Force-Push noch per Hash ausliefert. Gibt Funde (Pfad @ Blob bzw.
    Commit, Grund), Zahl der geprüften Dateistände und Zahl der Commits
    zurück. Binäres wird übersprungen.
    """
    def git(*a, eingabe=None, text=True):
        return subprocess.run(["git", "-C", str(repo), *a], input=eingabe, capture_output=True,
                              text=text, check=True).stdout
    funde, pfade = [], {}
    for z in git("rev-list", "--all", "--objects").splitlines():
        sha, _, pfad = z.partition(" ")
        if pfad:
            pfade.setdefault(sha, pfad)
    # rev-list nennt jedes Objekt nur einmal; ein zweiter Name für denselben
    # Inhalt fehlt dort. Die Namen kommen deshalb aus dem Log aller Refs.
    alle_pfade = {p for p in git("log", "--all", "--name-only", "--format=").splitlines() if p}
    alle_pfade |= set(pfade.values())
    # Auch die Pfade selbst (Review PR 26 E): ein Dateiname kann den Begriff tragen.
    for pfad in sorted(alle_pfade):
        for g in gruende(pfad.replace("/", " "), worte, kennz):
            funde.append(f"{repo.name}/{pfad} ({g}, im Pfad)")
    arten = git("cat-file", "--batch-check", eingabe="\n".join(pfade))
    blobs = [z.split()[0] for z in arten.splitlines() if z.split()[1:2] == ["blob"]]
    # Ein Prozess für alle Blobs (Review PR 22 D): Kopfzeile „sha blob länge“, Inhalt, LF.
    roh = git("cat-file", "--batch", eingabe=("\n".join(blobs) + "\n").encode(), text=False)
    i = 0
    for sha in blobs:
        kopf_ende = roh.index(b"\n", i)
        laenge = int(roh[i:kopf_ende].split()[2])
        inhalt = roh[kopf_ende + 1:kopf_ende + 1 + laenge]
        i = kopf_ende + 1 + laenge + 1
        if b"\0" in inhalt[:8192]:
            continue
        for g in gruende(inhalt.decode("utf-8", errors="ignore"), worte, kennz):
            funde.append(f"{repo.name}/{pfade[sha]} @ {sha[:10]} ({g})")
    log = git("log", "--all", "--format=%H%x00%an %ae %cn %ce%n%B%x01")
    commits = [c for c in log.split("\x01") if c.strip()]
    for c in commits:
        sha, _, text = c.strip("\n").partition("\0")
        for g in gruende(text, worte, kennz):
            funde.append(f"{repo.name} Commit {sha[:10]} ({g})")
    for z in git("for-each-ref", "refs/tags", "--format=%(objecttype)%00%(refname:short)%00%(contents)%01").split("\x01"):
        art, _, rest = z.strip("\n").partition("\0")
        name, _, text = rest.partition("\0")
        if art == "tag":
            for g in gruende(text, worte, kennz):
                funde.append(f"{repo.name} Marke {name} ({g})")
    return funde, len(blobs), len(commits)


def main() -> int:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("--projects", type=Path, required=True)
    a.add_argument("repos", type=Path, nargs="+")
    a = a.parse_args()
    worte, kennz = begriffe(grundstuecke(a.projects))
    if not worte or not kennz:
        print("Keine Begriffe oder Kennzeichen aus projects/ gelesen: nichts geprüft.")
        return 2
    print(f"{len(worte)} Begriffe, {len(kennz)} Kennzeichen aus projects/ (Werte nicht ausgegeben).")
    alle = []
    for repo in a.repos:
        funde, n, c = verlauf(repo, worte, kennz)
        print(f"{repo.name}: {n} Dateistände, {c} Commits, {len(funde)} Funde")
        alle += funde
    for f in alle:
        print("  " + f)
    return 1 if alle else 0


if __name__ == "__main__":
    sys.exit(main())
