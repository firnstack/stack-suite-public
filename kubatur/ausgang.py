"""Ausgangsschranke: was von einer Meldung öffentlich gezeigt werden darf.

Review 30.11.2026, Funde 2 und 3 (Blatt 08 → 01 „Review-Funde …“):

- Fund 2: `machbarkeit._ursache()` gab die erste Meldezeile ungefiltert als
  Schritttext aus. Der Schritttext steht öffentlich in der Schrittliste, in
  `/stand` und auf der Abbruchseite. Ein Pfad in dieser Zeile trägt den
  Sitzungsordner `s-<Wert des Sitzungskekses>`.
- Fund 3: `server.py` gab an drei Stellen `str(fehler)` an den Besucher.

Vorher filterte nur die Klappe (`klappe_oeffentlich`), jede andere Stelle
für sich oder gar nicht. Jetzt geht jeder Text, der eine Rohmeldung tragen
kann, durch `oeffentlich()`. Die volle Rohmeldung bleibt in `ausgabe`, und
die zeigt nur der örtliche Dienst (#216).

Was herausfällt: Dateipfade (absolut, auch Windows), Sitzungskennungen,
Befehle (`*.py`, `--schalter`, `bash`). Die Eingabe des Besuchers bleibt
stehen, außer der Aufrufer nennt sie (die Klappe tut das): Im Satz
„nicht gefunden“ gehört sie zur Auskunft.
"""

from __future__ import annotations

import re

LEER = "Technische Zeile nicht verfügbar"

# Absoluter Pfad mit mindestens einem Ordner. Nicht nach Wortzeichen, Punkt
# oder Doppelpunkt, damit „18/221“, „km/h“ oder eine URL nicht fallen.
PFAD = re.compile(r"(?<![\w:/.])/(?:[\w.\-]+/)+[\w.\-]*|\b[A-Za-z]:\\\S*")
# Der Ordnername ist der Wert des Sitzungskekses (server.py, `s-{sitzung}`).
# Auch ohne Pfad drumherum heraus, etwa in „Ordner s-… fehlt“.
SITZUNG = re.compile(r"\bs-[0-9a-f]{16,}\b")
BEFEHL = re.compile(r"\S*\.py\b|(?<![\w-])--\w[\w-]*|\bbash\b")
# Python-Warnung: „/pfad/modul.py:12: RuntimeWarning: …“, danach die
# eingerückte Quellzeile. Sie geht einer Fehlermeldung oft voraus und ist
# dann die erste Zeile — die, die `_ursache` zeigt (Fund 2, zweiter Weg).
WARNUNG = re.compile(r"^\s*\S+:\d+: \w*Warning: ")


def ohne_warnungen(zeilen: list[str]) -> list[str]:
    """Zeilen ohne Python-Warnungen samt ihrer eingerückten Quellzeile."""
    raus, nach_warnung = [], False
    for z in zeilen:
        if WARNUNG.match(z):
            nach_warnung = True
            continue
        if nach_warnung and z[:1].isspace():
            nach_warnung = False
            continue
        nach_warnung = False
        raus.append(z)
    return raus


def oeffentlich(text: str | None, eingabe: str | None = None,
                leer: str = LEER) -> str:
    """Der Text ohne Pfade, Sitzungskennungen und Befehle.

    `eingabe`: Teile davon (an Komma und Semikolon getrennt, ab drei Zeichen)
    fallen mit heraus. Bleiben weniger als drei Buchstaben oder Ziffern,
    kommt `leer` zurück. Ein leerer Text bleibt leer.
    """
    if not text or not text.strip():
        return ""
    z = PFAD.sub(" ", text)
    z = SITZUNG.sub(" ", z)
    z = BEFEHL.sub(" ", z)
    for teil in [t.strip() for t in re.split(r"[,;]", eingabe or "")
                 if len(t.strip()) >= 3]:
        z = re.sub(re.escape(teil), " ", z, flags=re.I)
    z = re.sub(r'"\s*"|\'\s*\'', "", z)
    z = re.sub(r"\s+", " ", z).strip(" ,;:—-")
    return z if sum(c.isalnum() for c in z) >= 3 else leer
