"""Die Einführung auf der Startseite (#144): Entwicklungsstand und wie es geht.

Auflagen (Backlog #144, Chat 01, 27.10.2026):

* **Der Stand kommt aus dem Fassungsstempel** (`fassung.lies`, derselbe wie
  `/fassung`), nicht von Hand geschrieben. Sonst veraltet die Seite mit dem
  nächsten Deploy. Gibt es keinen Stempel, steht „unbekannt“ da.
* **Die Reiter kommen aus `fuehrung.REITER`.** Was ein Schritt tut, steht
  an einer Stelle; die Einführung schreibt es nicht ein zweites Mal.
* Keine Wertaussage, keine fremden Kennwerte (DR-0027), die Abdeckung nicht
  geschönt (DR-0026), die Außenwirkungs-Redline gilt. Chat 01 liest KANN und
  KANN_NICHT vor der Veröffentlichung. **Freigegeben 07.11.2026** mit drei
  Änderungen (Herkunftsstufe statt Aufzählung, keine Prüfzahl, eine Zeile zur
  Bestand-Seite; die Zeile zum Handy neu gefasst). Seit Stufe 1 (B1) steht der
  Text immer auf dem Startbildschirm; `--einfuehrung` ist ohne Wirkung.
"""
from __future__ import annotations

import html
from datetime import datetime

import fassung as FA
import fuehrung as FU

# Was das Werkzeug heute tut — Vorprüfung, keine Feststellung. Seit 15.11.2026
# ein Satz (Skizze „Texte und Angaben gut setzen“ T4; Wortlaut Chat 01, Gründer
# „Ja“). Er behält die Einschränkungen des freigegebenen Textes (#144):
# Vorprüfung, eigene Kennwerte, Spanne, Herkunft — ohne die Zustände
# aufzuzählen. Der Satz zur Bestand-Seite (mit dem Energieberater) geht darin
# auf; das ist gewollt (Chat 01).
KANN_SATZ = ("Das Werkzeug baut das Grundstück auf, prüft das Planungsrecht vor, sieht nach "
             "Überschwemmungs- und Wasserschutzgebiet, nennt Hochwasser und Lärm, prüft "
             "Besonnung und Solarpflicht für Neubauten vor, zeigt die Gebäude mit Maßen und "
             "Herkunft und rechnet aus Ihren eigenen Kennwerten den tragbaren Grundstückspreis "
             "mit Spanne, als Vorprüfung, jede Zahl mit ihrer Herkunft.")
KANN = (KANN_SATZ,)

# Was es nicht tut oder noch nicht kann.
KANN_NICHT = (
    "nur Nordrhein-Westfalen",
    "kein Gutachten, keine Rechtsberatung, keine Genehmigungsprognose",
    "Bebauungspläne nur als Hinweis, dass einer gilt; die Festsetzungen tragen Sie "
    "selbst ein",
    "keine Kennwerte mitgeliefert: ohne Ihre eigenen gibt es keinen Preis, nur die "
    "Vorführung rechnet mit erfundenen",
    # Sanierung UND Abbruch (Chat 01, 07.11.2026, Aenderung 3; Nachzug 08.11.)
    "Sanierung und Abbruch eines Bestands sind nicht gerechnet (Kosten, Solarpflicht im "
    "Bestand)",
    "die 3D-Seite ist für den Rechner gebaut und am Handy nicht bedienbar; Startseite, "
    "Auskunft und Bestand gehen auch am Handy",
)


def stand() -> str:
    """Ein Satz zum Stand, aus dem Fassungsstempel — oder „unbekannt“."""
    f = FA.lies()
    ss = (f.get("repos") or {}).get("stack-suite") or {}
    if not f.get("hochgeladen") or not ss.get("commit"):
        return "Stand der Fassung unbekannt — dieser Dienst trägt keinen Fassungsstempel."
    try:
        tag = datetime.fromisoformat(str(f["hochgeladen"]).replace("Z", "+00:00"))
        tag = tag.strftime("%d.%m.%Y")
    except ValueError:
        tag = str(f["hochgeladen"])[:10]
    # Keine Pruefzahl (Chat 01, 07.11.2026): sie sagt Besuchern nichts und
    # liest sich wie ein Guetesiegel.
    satz = f"Fassung {ss['commit']} vom {tag}"
    if ss.get("sauber") is False:
        satz += "; der Stand enthält Änderungen, die in keinem Commit stehen"
    return satz + "."


def block() -> str:
    """Der Abschnitt unter dem Adressfeld."""
    schritte = "".join(f"<li><strong>{i}. {html.escape(name)}</strong> — {html.escape(tut)}</li>"
                       for i, (_, name, _, tut) in enumerate(FU.REITER, 1))
    nicht = "".join(f"<li>{html.escape(x)}</li>" for x in KANN_NICHT)
    return (f'<section class="einfuehrung"><h2>So funktioniert es</h2>'
            f'<ul class="klar">{schritte}</ul>'
            f'<h2>Was es heute kann</h2><p>{html.escape(KANN_SATZ)}</p>'
            f'<h2>Was es nicht kann</h2><ul class="klar">{nicht}</ul>'
            f'<h2>Stand der Entwicklung</h2><p class="u">{html.escape(stand())} '
            f'Erprobungsfassung: Rechnung und Darstellung ändern sich laufend; '
            f'<a href="/fassung">/fassung</a> nennt den Stand maschinenlesbar.</p>'
            f'</section>')
