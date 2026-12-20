"""Der Demonstrationsmodus nach DR-0027 Abschnitt 9 Ziffer 2 (Weg C).

Die oeffentliche Fassung liefert keine Kennwerte mit (Weg A). Damit die
volle Kette trotzdem einmal sichtbar wird, darf sie mit **offen erfundenen**
Kennwerten rechnen — aber nur unter diesen Bedingungen, und verstoesst die
Umsetzung gegen eine davon, gilt Weg A allein:

1. ausdruecklich zu waehlen, nie Vorgabewert und nie Voreinstellung;
2. jede ausgegebene Zahl, jede Seite und der Dateiname tragen VERMERK;
3. die Kennwerte stammen nicht aus BKI und nicht aus Projekt 1;
4. jede Herkunft bleibt `platzhalter`, Abdeckung und Ampel werden nicht
   geschoent;
5. kein exportierbares Ergebnis ohne den Vermerk.

Dieses Modul ist die eine Stelle fuer Vermerk, Kennwertdatei und Pruefung.
Die Kennwerte sind die des Demo-Datensatzes (demo/kalkulation.yaml, #134):
die erfundenen des Beispiels, jede Herkunft platzhalter. Eine andere Datei
nimmt der Modus nicht an — sonst liefe eine echte Kalkulation unter dem
Etikett "erfunden" oder eine erfundene ohne es.
"""
from __future__ import annotations

import html
from pathlib import Path

HIER = Path(__file__).resolve().parent

# Wortlaut aus DR-0027 Abschnitt 9 Ziff. 2 — nicht umformulieren.
VERMERK = "Beispielrechnung – erfundene Kennwerte, keine Aussage zu Ihrem Grundstück"
KALKULATION = HIER / "demo" / "kalkulation.yaml"
DATEIVORSATZ = "beispielrechnung-"

STIL = """
.vermerk-seite { background: var(--vermerk); color: var(--vermerk-auf); font-weight: 700;
  padding: .45rem .8rem; margin: 0 0 .8rem; border-radius: 4px; }
.vermerk-zahl { display: block; font-size: .68rem; font-weight: 600;
  color: var(--vermerk-schrift); letter-spacing: .01em; white-space: normal; }
@media print {
  .vermerk-seite { position: fixed; top: 0; left: 0; right: 0; margin: 0;
    border-radius: 0; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  body { padding-top: 2.4rem; }
}
"""


def pruefe_kalkulation(pfad: Path = KALKULATION) -> list[str]:
    """Bedingung 3 und 4: Gibt Maengel zurueck; leer heisst zulaessig.

    Zulaessig ist nur DIE Demo-Datei, und jeder Wert darin traegt
    `platzhalter`. Ein Wert ohne Herkunft zaehlt als Mangel: er waere in
    der Auskunft nicht als erfunden zu erkennen.
    """
    import recht
    maengel = []
    if Path(pfad).resolve() != KALKULATION.resolve():
        maengel.append(f"nur {KALKULATION.name} aus demo/ ist zulässig, nicht {Path(pfad).name}")
    if not Path(pfad).exists():
        return maengel + [f"{Path(pfad).name} fehlt"]
    roh = recht._lade_datei(Path(pfad))

    def durch(o, wo=""):
        if isinstance(o, dict):
            if "wert" in o and o.get("herkunft") != "platzhalter":
                maengel.append(f"{wo or 'Wurzel'}: Herkunft {o.get('herkunft')!r} statt platzhalter")
            for k, v in o.items():
                durch(v, f"{wo}.{k}" if wo else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                durch(v, f"{wo}[{i}]")
    durch(roh)
    return maengel


def zahl(inhalt_html: str) -> str:
    """Eine Zahl mit dem Vermerk darunter (Bedingung 2: JEDE Zahl)."""
    return f'{inhalt_html}<span class="vermerk-zahl">{html.escape(VERMERK)}</span>'


def seitenkopf(zusatz: str = "") -> str:
    """Der Vermerk oben auf jeder Seite; im Druck auf jeder PDF-Seite.

    `zusatz` steht klein darunter — im Vorfuehrlauf, dass auch das
    Grundstueck erfunden ist (vorfuehrung.py).
    """
    unter = (f'<br><span style="font-weight:400;font-size:.85em">{html.escape(zusatz)}</span>'
             if zusatz else "")
    return f'<div class="vermerk-seite">{html.escape(VERMERK)}{unter}</div>'


def titel(t: str) -> str:
    """Der Seitentitel ist der vorgeschlagene Dateiname beim Sichern als PDF."""
    return f"{VERMERK} · {t}"


def dateiname(name: str) -> str:
    return DATEIVORSATZ + name
