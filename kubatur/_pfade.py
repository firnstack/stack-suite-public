"""Findet die Nachbar-Repos, falls sie nicht installiert sind.

Beschaffung und Geometrie liegen seit dem Repo-Schnitt in einem eigenen Repo
unter Apache-2.0 (site-context). Sauber ist `pip install -e ../../site-context`;
damit dieses Werkzeug auch ohne Installation läuft, wird das Schwesterrepo hier
im Dateisystem gesucht. Findet sich nichts, bricht der Import mit einer Ansage
ab statt mit einem ImportError.
"""
from __future__ import annotations

import sys
from pathlib import Path

_HIER = Path(__file__).resolve().parent
_KANDIDATEN = [
    _HIER.parents[1] / "site-context",          # ~/firnstack/site-context
    _HIER.parents[2] / "site-context",
    _HIER / "site-context",
]


def sicherstellen() -> None:
    try:
        import sitecontext  # noqa: F401
        return
    except ImportError:
        pass
    for k in _KANDIDATEN:
        if (k / "sitecontext" / "__init__.py").exists():
            sys.path.insert(0, str(k))
            return
    raise SystemExit(
        "site-context nicht gefunden. Das Repo liefert Geometrie und "
        "Geodatenbeschaffung (Apache-2.0) und liegt normalerweise neben "
        "stack-suite:\n"
        "    ~/Documents/firnstack/site-context\n"
        "Entweder dorthin klonen oder installieren:\n"
        "    pip install -e ../../site-context")


sicherstellen()


_PV_KERN = [_HIER.parents[1] / "pv-kern", _HIER.parents[2] / "pv-kern", _HIER / "pv-kern"]


def pv_kern() -> None:
    """Legt pv-kern auf den Pfad. Von dort kommt die Solarpflicht-Vorpruefung.

    `solarpflicht.py` ist am 19.12.2026 nach pv-kern umgezogen (Apache-2.0),
    damit energieberatung sie importieren kann statt sie zu kopieren.
    Gebraucht wird nur `pv_kern.solarpflicht`, das mit der Standardbibliothek
    auskommt; `import pv_kern` laedt pvlib erst, wenn jemand einen Ertrag
    rechnet. Am Dienst muss pvlib deshalb nicht liegen.

    Bewusst nicht beim Import dieses Moduls: energieberatung bringt
    `_pfade.py` fuer die Bestandsgeometrie mit und braucht pv-kern nicht.
    """
    try:
        import pv_kern as _pk  # noqa: F401
        return
    except ImportError:
        pass
    for k in _PV_KERN:
        if (k / "pv_kern" / "__init__.py").exists():
            if str(k) not in sys.path:
                sys.path.append(str(k))
            return
    raise SystemExit(
        "pv-kern nicht gefunden. Das Repo liefert die Solarpflicht-Vorpruefung "
        "(Apache-2.0) und liegt normalerweise neben stack-suite:\n"
        "    ~/Documents/firnstack/pv-kern")


_SPEC = [_HIER.parents[1] / "stack-spec", _HIER.parents[2] / "stack-spec"]


def nachweisschicht() -> None:
    """Legt stack-spec/nachweis auf den Pfad — dort liegen die Mengenregeln.

    Die Machbarkeitsphase rechnet Stueckzahlen nicht selbst nach: sie ruft
    dieselbe Funktion auf, die auch der Materialpass-Generator benutzt. Eine
    zweite Mengenrechnung waere eine zweite Wahrheit (DR-0014 Nachtrag,
    Auflage 4).
    """
    for k in _SPEC:
        pfad = k / "nachweis"
        if (pfad / "mengenregel.py").exists():
            if str(pfad) not in sys.path:
                sys.path.insert(0, str(pfad))
            return
    raise SystemExit(
        "stack-spec/nachweis/mengenregel.py nicht gefunden. Das Repo stack-spec "
        "liegt normalerweise neben stack-suite:\n    ~/Documents/firnstack/stack-spec")
