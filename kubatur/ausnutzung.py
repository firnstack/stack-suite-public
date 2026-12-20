#!/usr/bin/env python3
"""Ausnutzungssuche: Varianten, die das Grundstück ausnutzen (#164).

Grundlage ist DR-0015, Nachtrag 07.11.2026 (zu 15.1), mit der Aufwandsmeldung
von Chat 08 und der Liste des Nicht-Geprüften von Chat 01 vom selben Tag
(`org/governance/…Ausnutzungssuche_164_2026-11-07.md`). Gebaut ab 19.12.2026,
nachdem der Gründer machbarkeit auf Projektentwickler zugeschnitten hat
(Neubau oder Erweiterung; die Sanierung geht zu energieberatung).

**Arbeitsteilung (Ziffer 3).** Diese Datei *sucht*, sie *prüft* nicht. Ob ein
Kandidat zulässig ist, sagt allein `kennzahlen.rechne_variante`, dieselbe
Rechnung wie für den Menschen an der 3D-Seite. Zulässig heißt: kein roter
Befund. Gelb bleibt zulässig und wird genannt. Hier steht kein Vergleich mit
GRZ, GFZ, Höhe oder Abstandsfläche; der Prüflauf sucht danach (Block 208).

**Deterministisch.** Kein Zufall, keine Uhr in der Reihenfolge. Dieselbe
Eingabe ergibt dieselben Varianten, solange der Zeitrahmen nicht greift.
Greift er, sagt die Ausgabe, wie weit gesucht wurde.

**Was gesucht wird.** Ein bis drei parallele Riegel gleicher Größe (Zeilenbau)
in einer Richtung des Grundstücks: Lage, Drehung, Länge, Gebäudetiefe,
Abstand der Riegel, Geschosse. Die Gebäudetiefe liegt in einer Spanne, die
eine **Annahme** ist (`TIEFE_SPANNE_M`, platzhalter): Eine Suche, die die Tiefe
frei wählt, findet sonst Körper ohne Grundriss (Liste des Nicht-Geprüften,
„Nutzbarkeit“).

**Was herauskommt, heißt „bestes gefundenes“**, nie „Maximum“ (Chat 01,
07.11.2026). Es ist eine Potenzialstudie und Vorprüfung (Ziffer 4), kein
Entwurf. Jede Variante nennt die Regel, an der sie endet (Ziffer 5), und die
vollständige Liste dessen, was nicht geprüft ist.

**Residualwert (A4), nur mit `--kalkulation`.** Für die ausgegebenen
Kandidaten rechnet `residualwert.py` den tragbaren Grundstückspreis als Spanne
(±10 % auf Erlös und Kosten, DR-0025 Ziffer 4). Eine Reihenfolge danach gibt
es nur, wo sich die Spannen nicht überlappen; sonst steht dort „nicht
unterscheidbar“, und es gibt keinen ersten Platz (Aufwandsmeldung § 2). Die
Reihenfolge der Varianten selbst bleibt die nach Geschossfläche.

Noch nicht hier (Aufwandsmeldung A5): Aufstockung auf Bestandskörpern. Eine KI
als Vorschlagsgeber ist nicht Teil des ersten Baus.

    python3 ausnutzung.py beispiel/kontext.json --recht beispiel/planungsrecht.yaml
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import date
from pathlib import Path

import _pfade  # noqa: F401  (macht site-context importierbar)
import kennzahlen as K
import recht
from sitecontext import herkunft as HK

FORMAT = "firn-ausnutzungssuche"
VERSION = "0.1"
TITEL = "Potenzialstudie, Vorprüfung"
ERGEBNIS_WORT = "bestes gefundenes"

# Gebäudetiefe je Riegel. Eine Annahme für Wohnungsbau mit Zweispännern, nicht
# gemessen und nicht geprüft, ob ein Grundriss hineinpasst (DR-0020: platzhalter).
TIEFE_SPANNE_M = (10.0, 14.0)
TIEFE_HERKUNFT = HK.PLATZHALTER
# Kürzeste Seite eines Körpers, wie `machbarkeit.MINDESTSEITE`: darunter ist
# ein Rechteck kein Gebäude mehr. Zugleich der kleinste Abstand zweier Riegel,
# den die Suche überhaupt erzeugt; ob er reicht, sagt die Regelprüfung.
MINDESTSEITE_M = 3.0
RIEGEL_MAX = 3
# Ohne Höchstzahl im Regelwerk wird bis hierhin gesucht. Eine Grenze des
# Suchraums, keine Rechtsgröße: Was darüber rot wird, sagt die Prüfung.
GESCHOSSE_OBERGRENZE = 8
ZEITRAHMEN_S = 60.0          # bestätigt von Chat 01, 07.11.2026
VARIANTEN_AUSGABE = 5
# Ausschlag der Residualwert-Spanne, derselbe Vorgabewert wie
# residualwert.spanne (DR-0025 Ziffer 4). Eine Setzung, kein Messwert.
RW_AUSSCHLAG = 0.10

# --------------------------------------------------------------------------
# Liste des Nicht-Geprüften (Chat 01, 07.11.2026, § 2). EINE Konstante, in
# jeder Ausgabe vollständig, auch in der Datei. Nie gekürzt auf „und weitere“.
# --------------------------------------------------------------------------
NICHT_GEPRUEFT = (
    ("Planungsrecht", (
        "Art der baulichen Nutzung (Gebietsart nach BauNVO); Außenbereich (§ 35 BauGB).",
        "Bauweise und Baulinien (§ 22, § 23 BauNVO). Baugrenzen nur, soweit das Regelwerk "
        "ein Baufenster führt.",
        "Einfügen nach § 34 BauGB über GRZ und Höhe hinaus (Bauweise, überbaubare "
        "Grundstücksfläche, Eigenart der Umgebung).",
        "Weitere Festsetzungen des Bebauungsplans, die nicht als Zahl im Regelwerk stehen: "
        "Dachform und Dachneigung, Begrünung, Erhaltungs- und Pflanzgebote, Geh-, Fahr- und "
        "Leitungsrechte.",
        "Gestaltungssatzung; Denkmalschutz; Erhaltungssatzung (Milieuschutz).",
        "Veränderungssperre und Plan im Verfahren (§ 33 BauGB, Vorwirkung).",
    )),
    ("Grundstück", (
        "Stellplätze und Fahrradabstellplätze auf dem Grundstück (heute nur als Kosten); "
        "Spielflächen.",
        "Baulasten (auch zugunsten Dritter); Baumschutz.",
        "Gewässerabstand, Überschwemmungsgebiet, Naturschutz, Altlasten, Kampfmittel.",
        "Gesicherte Erschließung: Zufahrt, Rettungsweg, Leitungen.",
        "Privatrechtliche Beschränkungen (Grunddienstbarkeiten, Nachbarrecht).",
    )),
    ("Gebäude", (
        "Brandschutz: Feuerwehrzufahrt, Brandwände und Abstände über die Abstandsfläche "
        "hinaus, Rettungswege je Gebäudeklasse.",
        "Belichtung und Besonnung (als Schwelle, nicht nur Abstand).",
        "Schallschutz und Immissionen.",
        "Barrierefreiheit (Aufzugspflicht, barrierefreie Wohnungen).",
        "Wärmeschutz und Anforderungen des GModG (bis Juli 2026: GEG; der Nachweis bleibt "
        "außerhalb, DR-0028).",
    )),
    ("Nutzbarkeit", (
        "Ob sich in der gefundenen Gebäudetiefe Wohnungen mit Grundriss, Treppenhaus und "
        "Erschließungskern schneiden lassen. Eine Suche, die Tiefe frei wählt, findet sonst "
        "Körper ohne Grundriss.",
        "Die Geschosshöhe ist eine Annahme (geschosshoehe_m aus dem Regelwerk), nicht gemessen.",
    )),
    ("Zahlen, die in das Ziel (Residualwert) eingehen", (
        "Baukosten (NHK: abgeleitet, #175), Verkaufs- und Mietpreise, Grundstückspreis, "
        "Finanzierung. Jede Annahme trägt ihre Herkunft; nutzer_gesetzt nur mit Begründung "
        "(DR-0020 Konkretisierung III). Ein Residualwert ist kein Wert im Sinn eines "
        "Gutachtens und geht in kein Nachweis-, Bank- oder Gutachter-Tor (Schutzregel DR-0020).",
    )),
)

# Die geprüften Regeln sind die Befundarten der einen Regelprüfung, aus
# kennzahlen.py gelesen und nicht hier abgeschrieben. Block 208 hält fest, dass
# jede Regel, die rechne_variante meldet, dort steht.
GEPRUEFT = tuple(K.AMPEL_REGELN)


def _komma(x: float, stellen: int) -> str:
    return f"{x:.{stellen}f}".replace(".", ",")


def _eur(x: float | None) -> str:
    if x is None:
        return "—"
    if abs(x) >= 1e6:
        return f"{_komma(x / 1e6, 2)} Mio. €"
    return f"{x / 1e3:,.0f} Tsd. €".replace(",", ".")


def tafel_html(daten: dict) -> str:
    """Das Feld „Potenzialstudie, Vorprüfung“ für die 3D-Seite (A6).

    Serverseitig gesetzt, wie die Kennwerte-Tafel: kein zweites Rechnen im
    Browser. Der Wortlaut steht vollständig da, die Liste des Nicht-Geprüften
    in einer Klappe, aber ungekürzt (Chat 01, 07.11.2026: nie „und weitere“).
    """
    from html import escape as e
    su = daten["suche"]
    rwerte = daten.get("residualwert")
    kopf = (f"{ERGEBNIS_WORT.capitalize()}, {su['bewertungen']} Kandidaten in {_komma(su['dauer_s'], 1)} s"
            + (f" — nach {su['zeitrahmen_s']:g} s abgebrochen ({su['stand_bei_abbruch']})"
               if su["abgebrochen"] else ""))
    zeilen = []
    for v in daten["varianten"]:
        kz, sp = v["kennzahlen"], v["suchparameter"]
        # Kurz in der Zelle (Schritt → Regel), der volle Satz im Tooltip.
        grenze = "; ".join(f"{x['schritt']} → {', '.join(x['anschlag'])}"
                           for x in v["anschlag"] if x["anschlag"]) or "an der Schrittweite der Suche"
        voll = "; ".join(f"{x['schritt']}: {x['text']}" for x in v["anschlag"])
        rwz = ""
        if rwerte:
            x = v.get("residualwert") or {}
            rwz = (f"<td style=\"white-space:nowrap\" title=\"{e(' '.join(x.get('befund') or []).replace('**', ''))}\">"
                   f"{_eur(x['spanne_eur'][0])} bis {_eur(x['spanne_eur'][1])}"
                   + (" (nicht unterscheidbar von " + e(", ".join(x["nicht_unterscheidbar_von"])) + ")"
                      if x.get("nicht_unterscheidbar_von") else "") + "</td>"
                   if x.get("spanne_eur") else f"<td title=\"{e(x.get('grund', ''))}\">nicht bezifferbar</td>")
        zeilen.append(
            f"<tr><td>{e(v['name'])}</td><td style=\"white-space:nowrap\">{sp['riegel']} × "
            f"{_komma(sp['breite_m'], 2)} × {_komma(sp['tiefe_m'], 2)} m, {sp['geschosse']} G</td>"
            f"<td style=\"white-space:nowrap\">{kz['geschossflaeche_m2']:.0f} m²</td>"
            f"<td>{_komma(kz['grz'], 3)}</td><td>{_komma(kz['gfz'], 3)}</td>{rwz}<td>{e(v['herkunft'])}</td><td class=\"s\" style=\"text-align:left\" title=\"{e(voll)}\">{e(grenze)}</td></tr>")
    liste = "".join(f"<li><b>{e(g['gruppe'])}:</b> {e(' '.join(g['punkte']))}</li>"
                    for g in daten["nicht_geprueft"])
    annahmen = "; ".join(
        f"{e(a['name'])} {('%g bis %g m' % tuple(a['spanne_m'])) if 'spanne_m' in a else ('%g m' % a['wert_m'])}"
        f" ({e(a['herkunft'])})" for a in daten["annahmen"])
    return (f'<div class="panel" id="ausnutzungssuche" style="grid-column:1/-1"><h2>{e(daten["titel"])} '
            f'<span class="vorschau">intern</span></h2>'
            f'<p class="s">{e(kopf)}. Annahmen: {annahmen}.</p>'
            f'<table><thead><tr><th>Variante</th><th>Riegel</th><th>GF</th><th>GRZ</th><th>GFZ</th>'
            + ('<th>Residualwert (Spanne)</th>' if rwerte else '')
            + f'<th>Herkunft</th><th>Grenze</th></tr></thead><tbody>{"".join(zeilen)}</tbody></table>'
            + (f'<p class="s"><b>{e(rwerte["vergleich"]["satz"])}</b> Spanne: Erlös und Kosten je '
               f'±{rwerte["ausschlag"]["wert"] * 100:g} % ({e(rwerte["ausschlag"]["herkunft"])}), ohne '
               f'Mengengerüst, Kalkulation {e(rwerte["kalkulation"]["datei"])}. {e(rwerte["vorbehalt"])}'
               + (f' <b>{e(rwerte["vermerk"])}</b>' if rwerte.get("vermerk") else "") + '</p>' if rwerte else '')
            + f'<p class="s">{e(daten["hinweis"].split(" Sie prüft nicht:")[0])}</p>'
            f'<details><summary>Was diese Suche nicht prüft (vollständig)</summary><ul>{liste}</ul>'
            f'<p class="s">Das Ergebnis ist eine Potenzialstudie und Vorprüfung, keine Aussage zur '
            f'Genehmigungsfähigkeit und kein Ersatz für Bauvoranfrage oder Planung.</p></details></div>')


def wortlaut() -> str:
    """Der Satz für jede Ausgabe (Liste des Nicht-Geprüften § 1), vollständig."""
    nicht = " ".join(f"{gruppe}: {' '.join(punkte)}" for gruppe, punkte in NICHT_GEPRUEFT)
    return ("Diese Suche prüft nicht alles. Sie sucht unter den Regeln, die dieses Werkzeug "
            f"prüft: {', '.join(GEPRUEFT)}. Sie prüft nicht: {nicht} Das Ergebnis ist eine "
            "Potenzialstudie und Vorprüfung, keine Aussage zur Genehmigungsfähigkeit und kein "
            "Ersatz für Bauvoranfrage oder Planung.")


# --------------------------------------------------------------------------
# Kandidaten (A1)
# --------------------------------------------------------------------------
# Ein Kandidat ist ein Tupel, damit er sich als Schlüssel merken lässt:
# (drehung_grad, u, v, breite, tiefe, abstand, riegel, geschosse).
# u entlang der Drehung, v quer dazu, im lokalen System des Grundstücks.
D, U, V, B, T, A, N, G = range(8)


def _norm(p: tuple) -> tuple:
    """Auf die Stellen, die auch ausgegeben werden. Was geprüft wird, ist genau
    das, was in der Datei steht (Regel aus U5.7: Anzeige und Rechnung tragen
    denselben Wert). Maße abgerundet, nicht gerundet."""
    return (round(p[D] % 180.0, 2), round(p[U], 2), round(p[V], 2),
            math.floor(p[B] * 100 + 1e-9) / 100, math.floor(p[T] * 100 + 1e-9) / 100,
            math.floor(p[A] * 100 + 1e-9) / 100, int(p[N]), int(p[G]))


def koerper(p: tuple, geschosshoehe_m: float) -> list[dict]:
    """Die Baukörper eines Kandidaten im Format der Studie (wie die 3D-Seite)."""
    a = math.radians(p[D])
    ex, ey = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    out = []
    for i in range(p[N]):
        vc = p[V] + (i - (p[N] - 1) / 2) * (p[T] + p[A])
        out.append({"id": f"K{i + 1}",
                    "mitte": [round(p[U] * ex[0] + vc * ey[0], 3),
                              round(p[U] * ex[1] + vc * ey[1], 3)],
                    "breite": p[B], "tiefe": p[T], "drehung_grad": p[D],
                    "geschosse": p[G], "geschosshoehe_m": geschosshoehe_m})
    return out


def richtungen(ring: list) -> list[float]:
    """Kandidaten für die Drehung: die zwei Kantenrichtungen mit der größten
    Kantenlänge, je mit der Senkrechten dazu. Die Richtung des Grundstücks
    ablesen, nicht erfinden (wie machbarkeit._hauptrichtung)."""
    summe: dict[float, float] = {}
    for i in range(len(ring)):
        (x1, y1), (x2, y2) = ring[i], ring[(i + 1) % len(ring)]
        lang = math.hypot(x2 - x1, y2 - y1)
        if lang < 1e-6:
            continue
        w = round(math.degrees(math.atan2(y2 - y1, x2 - x1)) % 180.0, 1) % 180.0
        treffer = next((k for k in summe if min(abs(k - w), 180 - abs(k - w)) < 2.0), None)
        summe[treffer if treffer is not None else w] = summe.get(treffer, 0.0) + lang
    beste = sorted(summe, key=lambda k: (-summe[k], k))[:2]
    out: list[float] = []
    for w in beste:
        for d in (w, (w + 90.0) % 180.0):
            if all(min(abs(d - o), 180 - abs(d - o)) >= 2.0 for o in out):
                out.append(round(d, 2))
    return out or [0.0]


def _projektion(ring: list, d: float) -> tuple[list[float], list[float]]:
    a = math.radians(d)
    ca, sa = math.cos(a), math.sin(a)
    return [q[0] * ca + q[1] * sa for q in ring], [-q[0] * sa + q[1] * ca for q in ring]


# --------------------------------------------------------------------------
# Suche (A2)
# --------------------------------------------------------------------------
class Zeitrahmen(Exception):
    pass


class Suche:
    """Eine Suche über einem Grundstück. Fragt für jeden Kandidaten die
    Regelprüfung und merkt sich die Antwort."""

    def __init__(self, kontext: dict, regelwerk: dict, umgang: str | None = None,
                 tiefe_spanne: tuple[float, float] = TIEFE_SPANNE_M,
                 riegel_max: int = RIEGEL_MAX, zeitrahmen_s: float = ZEITRAHMEN_S,
                 raster_mm: float = 125.0):
        self.kontext, self.regelwerk, self.umgang = kontext, regelwerk, umgang
        self.tiefe_spanne = (float(tiefe_spanne[0]), float(tiefe_spanne[1]))
        self.riegel_max = int(riegel_max)
        self.zeitrahmen_s = float(zeitrahmen_s)
        self.raster_mm = raster_mm
        self.gh = float(regelwerk["geschosshoehe_m"])
        self.ring = kontext["grundstueck"]["ring_lokal"]
        self.gemerkt: dict[tuple, dict] = {}
        self.start = None
        self.abgebrochen = False
        self.stand = ""

    # -- die eine Frage an die Regelprüfung --------------------------------
    def variante(self, p: tuple, name: str = "Suche") -> dict:
        v = {"name": name, "baukoerper": koerper(p, self.gh)}
        if self.umgang is not None:
            v["bestand_umgang"] = self.umgang
        return v

    def pruefe(self, p: tuple) -> dict:
        p = _norm(p)
        if p in self.gemerkt:
            return self.gemerkt[p]
        if self.start is not None and time.monotonic() - self.start > self.zeitrahmen_s:
            raise Zeitrahmen()
        if p[B] < MINDESTSEITE_M or p[T] < MINDESTSEITE_M or p[G] < 1 or p[N] < 1:
            r = {"p": p, "zulaessig": False, "gf": 0.0, "rot": ("Suchraum",), "erg": None}
        else:
            e = K.rechne_variante(self.variante(p), self.kontext, self.regelwerk, self.raster_mm)
            rot = tuple(sorted({b["regel"] for b in e["befunde"] if b["art"] == "rot"}))
            r = {"p": p, "zulaessig": not rot, "gf": e["kennzahlen"]["geschossflaeche_m2"],
                 "rot": rot, "erg": e}
        self.gemerkt[p] = r
        return r

    @staticmethod
    def _rang(r: dict) -> tuple:
        # Mehr Geschossfläche zuerst, auf den Quadratmeter: Ein Zehntel mehr
        # ist kein Grund für einen dritten Riegel (Beispiel 19.12.2026: 3 × 10 m
        # mit 3668,4 m² vor 2 × 14 m mit 3668,3 m²). Bei Gleichstand weniger
        # Riegel, weniger Geschosse, dann die Parameter — die Ordnung ist total.
        return (-round(r["gf"]), r["p"][N], r["p"][G], -r["gf"], r["p"])

    # -- Länge zu gegebener Lage maximieren --------------------------------
    def laengste(self, p: tuple, bis: float, aufloesung: float) -> dict | None:
        """Die größte Länge (breite), die bei sonst gleichem Kandidaten
        zulässig ist, durch Halbieren. Halbieren setzt voraus, dass ein
        längerer Körper nicht zulässiger wird; wo das nicht gilt, findet die
        Suche weniger, sie findet nichts Unzulässiges."""
        lo = self.pruefe(p[:B] + (MINDESTSEITE_M,) + p[B + 1:])
        if not lo["zulaessig"]:
            return None
        a, b = MINDESTSEITE_M, max(bis, MINDESTSEITE_M)
        hi = self.pruefe(p[:B] + (b,) + p[B + 1:])
        if hi["zulaessig"]:
            return hi
        best = lo
        while b - a > aufloesung:
            m = (a + b) / 2
            r = self.pruefe(p[:B] + (m,) + p[B + 1:])
            if r["zulaessig"]:
                a, best = m, r
            else:
                b = m
        return best

    def tiefste(self, p: tuple, aufloesung: float) -> dict | None:
        """Wie `laengste`, für die Tiefe innerhalb der angenommenen Spanne."""
        t_lo, t_hi = self.tiefe_spanne
        lo = self.pruefe(p[:T] + (t_lo,) + p[T + 1:])
        if not lo["zulaessig"]:
            return None
        hi = self.pruefe(p[:T] + (t_hi,) + p[T + 1:])
        if hi["zulaessig"]:
            return hi
        a, b, best = t_lo, t_hi, lo
        while b - a > aufloesung:
            m = (a + b) / 2
            r = self.pruefe(p[:T] + (m,) + p[T + 1:])
            if r["zulaessig"]:
                a, best = m, r
            else:
                b = m
        return best

    def ausdehnen(self, p: tuple, aufloesung: float) -> dict | None:
        """Nach einem Schritt in Lage, Drehung oder Abstand: erst die Tiefe, dann
        die Länge so groß wie zulässig, zweimal im Wechsel. Ohne das bleibt die
        Mustersuche auf einer Ebene stehen, auf der ein Schritt allein keine
        Fläche bringt (Handfall 30 × 20 m, 19.12.2026: 53 % statt 98 %)."""
        q = list(p)
        q[B] = MINDESTSEITE_M
        best = None
        for _ in range(2):
            r = self.tiefste(tuple(q), aufloesung)
            if r is None:
                return best
            q = list(r["p"])
            us, _ = _projektion(self.ring, q[D])
            r = self.laengste(tuple(q), max(us) - min(us), aufloesung)
            if r is None:
                return best
            q, best = list(r["p"]), r
            q[T] = self.tiefe_spanne[0]
        return best

    # -- Grob: Raster über Richtung, Riegel, Geschosse, Lage ---------------
    def grob(self) -> list[dict]:
        rw = self.regelwerk
        g_max = int(rw.get("vollgeschosse_max") or GESCHOSSE_OBERGRENZE)
        # Grob mit der kleinsten Tiefe: Mit der mittleren fiel am Handfall
        # 30 × 20 m keine Rastermitte in den schmalen Streifen, in dem der
        # Riegel liegen kann, und die beste Richtung fehlte ganz. Die
        # Verfeinerung dehnt die Tiefe danach aus.
        t0 = self.tiefe_spanne[0]
        funde: list[dict] = []
        for d in richtungen(self.ring):
            us, vs = _projektion(self.ring, d)
            u_lo, u_hi, v_lo, v_hi = min(us), max(us), min(vs), max(vs)
            schritt = max(MINDESTSEITE_M, min(u_hi - u_lo, v_hi - v_lo) / 5)
            # Die Mitte des umschreibenden Rechtecks immer dabei, dann das Raster.
            mitten = [(round((u_lo + u_hi) / 2, 2), round((v_lo + v_hi) / 2, 2))]
            nu = max(1, int((u_hi - u_lo) / schritt))
            nv = max(1, int((v_hi - v_lo) / schritt))
            for i in range(nu + 1):
                for j in range(nv + 1):
                    u = u_lo + (u_hi - u_lo) * (i + 0.5) / (nu + 1)
                    v = v_lo + (v_hi - v_lo) * (j + 0.5) / (nv + 1)
                    a = math.radians(d)
                    xy = [u * math.cos(a) - v * math.sin(a), u * math.sin(a) + v * math.cos(a)]
                    if K.punkt_in_polygon(xy, self.ring) and (round(u, 2), round(v, 2)) not in mitten:
                        mitten.append((round(u, 2), round(v, 2)))
            for n in range(1, self.riegel_max + 1):
                for g in range(1, g_max + 1):
                    # Erster Abstand zweier Riegel: die Wandhöhe, mindestens
                    # zweimal die Mindestseite. Ein Startwert der Suche, kein
                    # Maß der Abstandsfläche; ob er reicht, sagt die Prüfung,
                    # und die Verfeinerung verschiebt ihn. Mit der doppelten
                    # Wandhöhe fehlte am Handfall 60 × 40 m die beste Richtung
                    # (95 % statt 98 %).
                    abstand = max(2 * MINDESTSEITE_M, g * self.gh) if n > 1 else 0.0
                    self.stand = f"Raster: Richtung {d:.1f}°, {n} Riegel, {g} Geschosse"
                    beste_hier = None
                    for (u, v) in mitten:
                        r = self.laengste((d, u, v, MINDESTSEITE_M, t0, abstand, n, g),
                                          u_hi - u_lo, 1.0)
                        if r and (beste_hier is None or self._rang(r) < self._rang(beste_hier)):
                            beste_hier = r
                    if beste_hier is None and n == 1:
                        break          # ein Riegel: mehr Geschosse machen es nicht zulässiger
                    if beste_hier is not None:
                        funde.append(beste_hier)
        return sorted(funde, key=self._rang)

    # -- Fein: Mustersuche um die besten Startpunkte -----------------------
    def fein(self, start: dict) -> dict:
        best = start
        schritte = {U: 2.0, V: 2.0, A: 2.0, D: 2.0}
        while max(schritte.values()) > 0.05:
            besser = False
            for idx in (U, V, A, D):
                s = schritte[idx]
                if s <= 0.05 or (idx == A and best["p"][N] == 1):
                    continue
                for richtung in (1, -1):
                    q = list(best["p"])
                    q[idx] += richtung * s
                    if idx == A and q[A] < MINDESTSEITE_M:
                        continue
                    if idx == D and min(abs(q[D] - start["p"][D]) % 180,
                                        180 - abs(q[D] - start["p"][D]) % 180) > 10.0:
                        continue
                    r = self.ausdehnen(tuple(q), 0.05)
                    if r and r["gf"] > best["gf"] + 0.05:
                        best, besser = r, True
                        break
            if not besser:
                for idx in schritte:
                    schritte[idx] /= 2
        return best

    # -- der ganze Lauf ----------------------------------------------------
    def lauf(self, saat: int = 6) -> list[dict]:
        self.start = time.monotonic()
        beste: list[dict] = []
        try:
            grob = self.grob()
            beste = list(grob)
            gesehen = set()
            for r in grob:
                schluessel = (r["p"][D], r["p"][N], r["p"][G])
                if schluessel in gesehen:
                    continue
                gesehen.add(schluessel)
                if len(gesehen) > saat:
                    break
                self.stand = (f"Verfeinerung: Richtung {r['p'][D]:.1f}°, {r['p'][N]} Riegel, "
                              f"{r['p'][G]} Geschosse")
                f = self.fein(r)
                # Zum Schluss die Länge auf den Zentimeter (die Stelle der Ausgabe).
                us, _ = _projektion(self.ring, f["p"][D])
                beste.append(self.laengste(f["p"], max(us) - min(us), 0.01) or f)
        except Zeitrahmen:
            self.abgebrochen = True
            beste.extend(r for r in self.gemerkt.values() if r["zulaessig"])
        eindeutig: dict[tuple, dict] = {}
        for r in beste:
            eindeutig[r["p"]] = r
        return sorted(eindeutig.values(), key=self._rang)


# --------------------------------------------------------------------------
# Anschlagende Regel (A3, Ziffer 5)
# --------------------------------------------------------------------------
def anschlag(suche: Suche, r: dict) -> list[dict]:
    """Jeden Parameter einen Schritt weiter: welche Regel wird dann rot?
    Aus derselben Prüfung gerechnet, nicht geschätzt. Die Zeitgrenze gilt hier
    nicht: Ein Ergebnis ohne seine Grenze wäre keins."""
    alt, suche.start = suche.start, None
    p = r["p"]
    proben = [("länger", B, 0.1), ("tiefer", T, 0.1), ("ein Geschoss mehr", G, 1)]
    if p[N] < suche.riegel_max:
        proben.append(("ein Riegel mehr", N, 1))
    if p[N] > 1:
        proben.append(("Riegel näher zusammen", A, -0.1))
    out = []
    for name, idx, delta in proben:
        q = list(p)
        q[idx] += delta
        eintrag = {"schritt": name}
        if idx == A and q[A] < MINDESTSEITE_M:
            eintrag["anschlag"] = ["Suchraum"]
            eintrag["text"] = f"Kleinster Abstand der Riegel in der Suche ({MINDESTSEITE_M:g} m)."
        else:
            probe = suche.pruefe(tuple(q))
            neu = [x for x in probe["rot"] if x not in r["rot"]]
            eintrag["anschlag"] = neu
            eintrag["text"] = ("rot: " + ", ".join(neu)) if neu else (
                "keine Regel wird rot — hier endet die Suche an ihrer Schrittweite, nicht an einer Regel")
            # Am Rand der angenommenen Tiefe: die Annahme nennen, und trotzdem
            # sagen, ob dort auch eine Regel anschlägt.
            if idx == T and q[T] > suche.tiefe_spanne[1] + 1e-9:
                eintrag["anschlag"] = neu + ["Annahme Gebäudetiefe"]
                eintrag["text"] = (("rot: " + ", ".join(neu) + "; zugleich " if neu else "")
                                   + f"Rand der angenommenen Tiefe ({suche.tiefe_spanne[0]:g} bis "
                                   f"{suche.tiefe_spanne[1]:g} m, {TIEFE_HERKUNFT}), eine Annahme, "
                                   "keine Regel")
        out.append(eintrag)
    suche.start = alt
    return out


# --------------------------------------------------------------------------
# Residualwert der Kandidaten (A4)
# --------------------------------------------------------------------------
def _ueberlappt(a: list[float], b: list[float]) -> bool:
    # Berühren zählt als Überlappen: Wer an der Kante gleich ist, ist nicht besser.
    return a[0] <= b[1] and b[0] <= a[1]


def vergleiche(je: list[dict]) -> dict:
    """Reihung nach Residualwert, nur wo sich die Spannen nicht überlappen.

    Varianten, deren Spannen sich (auch über eine dritte) berühren, bilden eine
    Stufe und sind untereinander „nicht unterscheidbar“. Einen ersten Platz
    gibt es nur, wenn die oberste Stufe eine einzige Variante hat.
    """
    mit = [x for x in je if x.get("spanne_eur")]
    ohne = [x["name"] for x in je if not x.get("spanne_eur")]
    gruppe = {x["name"]: i for i, x in enumerate(mit)}
    for i, a in enumerate(mit):            # Zusammenhangskomponenten, n ist klein
        for b in mit[i + 1:]:
            if _ueberlappt(a["spanne_eur"], b["spanne_eur"]):
                alt, neu_ = gruppe[b["name"]], gruppe[a["name"]]
                for k, g in gruppe.items():
                    if g == alt:
                        gruppe[k] = neu_
    stufen: dict[int, list[dict]] = {}
    for x in mit:
        stufen.setdefault(gruppe[x["name"]], []).append(x)
    geordnet = sorted(stufen.values(), key=lambda g: -max(x["spanne_eur"][1] for x in g))
    liste = [{"stufe": i + 1, "varianten": [x["name"] for x in g],
              "nicht_unterscheidbar": len(g) > 1} for i, g in enumerate(geordnet)]
    for x in mit:
        x["nicht_unterscheidbar_von"] = [y["name"] for y in mit if y is not x
                                         and _ueberlappt(x["spanne_eur"], y["spanne_eur"])]
    erster = liste[0]["varianten"][0] if liste and len(liste[0]["varianten"]) == 1 else None
    if not mit:
        satz = "Kein Residualwert: für keine Variante ist der tragbare Grundstückspreis bezifferbar."
    elif len(mit) == 1:
        satz = f"Nur {mit[0]['name']} hat einen bezifferbaren Residualwert; ein Vergleich entfällt."
        erster = None
    elif erster:
        satz = (f"Erster Platz nach Residualwert: {erster}. Ihre Spanne überlappt mit keiner "
                f"anderen.")
    else:
        satz = (f"Kein erster Platz: {', '.join(liste[0]['varianten'])} sind nach Residualwert "
                f"nicht unterscheidbar, ihre Spannen überlappen.")
    if ohne:
        satz += f" Ohne bezifferbaren Residualwert: {', '.join(ohne)}."
    return {"erster_platz": erster, "stufen": liste, "satz": satz}


def residualwerte(gerechnet: list[dict], kalk: dict, schichtung: list[dict],
                  brw: dict | None = None, ausschlag: float = RW_AUSSCHLAG) -> dict:
    """Tragbarer Grundstückspreis je Kandidat, als Spanne (A4).

    Gerechnet wird allein von `residualwert.py`, mit den vollständigen
    Kennzahlen aus `rechne_variante`, ohne Mengengerüst: Die Kalkulationstiefe
    ist 0 %, und eben deshalb zählt die Spanne und nicht der Ansatz. Erlös und
    Kosten schwanken für alle Kandidaten gemeinsam; dass sich Spannen dann
    überlappen, ist die vorsichtige Lesart (Aufwandsmeldung § 2).
    """
    import residualwert as RW
    je = []
    for v in gerechnet:
        e = RW.rechne(v, None, schichtung, kalk, brw)
        sp = RW.spanne(v, None, schichtung, kalk, ausschlag)
        werte = [s["grundstueck_max_eur"] for s in sp]
        x = {"name": v["name"],
             "herkunft": HK.schwaechste([e["herkunft"], HK.PLATZHALTER]),
             "kalkulationstiefe": e["kalkulationstiefe"]["anteil_an_gesamtkosten"]}
        if e["grundstueck_max_eur"] is None or None in werte:
            x.update(ansatz_eur=None, spanne_eur=None,
                     grund=(e["hinweise"] or ["nicht bezifferbar"])[0])
        else:
            x.update(ansatz_eur=e["grundstueck_max_eur"],
                     ansatz_eur_je_m2=e["grundstueck_max_eur_je_m2"],
                     spanne_eur=[min(werte), max(werte)],
                     befund=RW.bewerte_spanne(e, sp),
                     hinweise=e["hinweise"])
        x["vorbehalt"] = e["vorbehalt"]
        je.append(x)
    return {"kalkulation": {"datei": kalk["datei"], "stand": kalk["stand"],
                            "sha256": kalk["sha256"]},
            "datenklasse": kalk["datenklasse"], "waehrung": kalk["waehrung"],
            "ausschlag": {"wert": ausschlag, "herkunft": HK.PLATZHALTER,
                          "bedeutung": "Erlös und Kosten je ± dieser Anteil, gemeinsam für "
                                       "alle Kandidaten (DR-0025 Ziffer 4)"},
            "je_variante": je, "vergleich": vergleiche(je),
            "vorbehalt": ("Wirtschaftlichkeitsrechnung, kein Verkehrswertgutachten nach "
                          "ImmoWertV. Intern; nicht für Nachweis, Bank oder Gutachter.")}


# --------------------------------------------------------------------------
# Ausgabe
# --------------------------------------------------------------------------
def suche(kontext: dict, regelwerk: dict, umgang: str | None = None,
          tiefe_spanne: tuple[float, float] = TIEFE_SPANNE_M,
          riegel_max: int = RIEGEL_MAX, zeitrahmen_s: float = ZEITRAHMEN_S,
          anzahl: int = VARIANTEN_AUSGABE, kalkulation: dict | None = None,
          schichtung: list[dict] | None = None, brw: dict | None = None) -> dict:
    """Der eine Einstieg: Kontext und Regelwerk rein, Varianten raus.

    Mit `kalkulation` (aus `residualwert.lade_kalkulation`) kommt der
    Residualwert der ausgegebenen Kandidaten dazu (A4).
    """
    s = Suche(kontext, regelwerk, umgang, tiefe_spanne, riegel_max, zeitrahmen_s)
    t = time.monotonic()
    gefunden = s.lauf()
    dauer = time.monotonic() - t
    varianten, voll = [], []
    for i, r in enumerate(gefunden[:anzahl]):
        name = f"S{i + 1}"
        e = r["erg"]
        varianten.append({
            "name": name,
            "baukoerper": koerper(r["p"], s.gh),
            **({"bestand_umgang": umgang} if umgang is not None else {}),
            "suchparameter": {"drehung_grad": r["p"][D], "riegel": r["p"][N],
                              "geschosse": r["p"][G], "breite_m": r["p"][B],
                              "tiefe_m": r["p"][T],
                              "abstand_riegel_m": r["p"][A] if r["p"][N] > 1 else None},
            "kennzahlen": {k: e["kennzahlen"].get(k) for k in (
                "grundflaeche_m2", "grz", "geschossflaeche_m2", "gfz", "gebaeudehoehe_max_m",
                "gebaeudeklasse")},
            "ampel": e["ampel"],
            "befunde_gelb": [b for b in e["befunde"] if b["art"] == "gelb"],
            # Die schwächste beteiligte Herkunft gewinnt (Ziffer 4): Lage und
            # Tiefe sind Annahmen der Suche.
            "herkunft": HK.PLATZHALTER,
            "anschlag": anschlag(s, r),
        })
        voll.append({"name": name, "kennzahlen": e["kennzahlen"]})
    rwerte = None
    if kalkulation is not None:
        import gewerke as GW
        rwerte = residualwerte(voll, kalkulation, schichtung or GW.alles_offen(), brw)
        for v, x in zip(varianten, rwerte["je_variante"]):
            v["residualwert"] = x
    erg = {
        "format": FORMAT, "version": VERSION, "datenklasse": "K1",
        "titel": TITEL, "gerechnet_am": date.today().isoformat(),
        "gerechnet_von": f"ausnutzung.py {VERSION}",
        "hinweis": wortlaut(),
        "geprueft": list(GEPRUEFT),
        "nicht_geprueft": [{"gruppe": g, "punkte": list(p)} for g, p in NICHT_GEPRUEFT],
        "annahmen": [{"name": "Gebäudetiefe je Riegel", "spanne_m": list(s.tiefe_spanne),
                      "herkunft": TIEFE_HERKUNFT,
                      "begruendung": "Wohnungsbau mit Zweispännern; ob ein Grundriss passt, "
                                     "ist nicht geprüft"},
                     {"name": "Geschosshöhe", "wert_m": s.gh,
                      "herkunft": recht.herkunft_kanonisch(
                          (regelwerk.get("herkunft") or {}).get("geschosshoehe_m"))}],
        "suche": {"ergebnis": ERGEBNIS_WORT, "bewertungen": len(s.gemerkt),
                  "dauer_s": round(dauer, 1), "zeitrahmen_s": s.zeitrahmen_s,
                  "abgebrochen": s.abgebrochen,
                  "stand_bei_abbruch": s.stand if s.abgebrochen else None,
                  "formen": f"1 bis {s.riegel_max} parallele Riegel gleicher Größe",
                  "bestand_umgang": umgang},
        "varianten": varianten,
    }
    if rwerte:
        # Preise sind K2 (DR-0012): das Ergebnis trägt die Klasse der Kalkulation.
        erg["datenklasse"] = rwerte["datenklasse"]
        erg["residualwert"] = {k: v for k, v in rwerte.items() if k != "je_variante"}
    return erg


def studie(erg: dict, kontext_pfad: Path, recht_pfad: str | None) -> dict:
    """Die Varianten als Studie für die 3D-Seite (A6): `oberflaeche.py --studie`.

    Die Kandidaten werden Varianten wie jede andere: Der Mensch kann sie dort
    weiterschieben, und die Vorschau und `kennzahlen.py` rechnen sie wie von
    Hand gesetzte. Das Feld `ausnutzungssuche` trägt Titel, Wortlaut, Liste
    und Grenze je Variante, damit die Seite sie neben die Varianten stellt.
    """
    from sitecontext.belege import sha256
    st = {"format": K.FORMAT, "version": K.VERSION, "datenklasse": erg["datenklasse"],
          "kontext": {"datei": kontext_pfad.name, "sha256": sha256(kontext_pfad)},
          "varianten": [{k: v[k] for k in ("name", "baukoerper", "bestand_umgang") if k in v}
                        for v in erg["varianten"]],
          "ausnutzungssuche": {k: erg[k] for k in (
              "titel", "hinweis", "geprueft", "nicht_geprueft", "annahmen", "suche",
              "residualwert") if k in erg}}
    st["ausnutzungssuche"]["varianten"] = [
        {k: v[k] for k in ("name", "kennzahlen", "suchparameter", "herkunft", "anschlag",
                           "residualwert") if k in v} for v in erg["varianten"]]
    if recht_pfad:
        st["recht"] = {"datei": Path(recht_pfad).name, "sha256": sha256(Path(recht_pfad))}
    return st


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kontext", help="kontext.json aus site-context")
    ap.add_argument("--recht", help="planungsrecht.yaml (ohne: Platzhalterwerte)")
    ap.add_argument("--umgang", choices=K.BESTAND_UMGANG,
                    help="Umgang mit dem Bestand; ohne Wahl die strengere Lesart (mit Bestand)")
    ap.add_argument("--tiefe", nargs=2, type=float, default=TIEFE_SPANNE_M, metavar=("MIN", "MAX"))
    ap.add_argument("--riegel", type=int, default=RIEGEL_MAX)
    ap.add_argument("--zeit", type=float, default=ZEITRAHMEN_S, help="Zeitrahmen in Sekunden")
    ap.add_argument("--output", help="Ergebnis als JSON")
    ap.add_argument("--studie", metavar="DATEI",
                    help="Varianten als Studie für oberflaeche.py --studie (3D-Seite)")
    ap.add_argument("--kalkulation", metavar="DATEI",
                    help="Kalkulation (firn-kalkulation) — dann Residualwert der Kandidaten (A4)")
    ap.add_argument("--gewerke", metavar="DATEI",
                    help="Gewerke-Schichtung (Standard: gewerke.yaml neben der Kalkulation)")
    ap.add_argument("--bodenrichtwert", metavar="DATEI", help="bodenrichtwert.json aus site-context")
    a = ap.parse_args(argv)
    kontext = json.loads(Path(a.kontext).read_text(encoding="utf-8"))
    regelwerk = recht.lade(a.recht, kontext)
    kalk = schichtung = brw = None
    if a.kalkulation:
        import beispielrechnung as BR
        import gewerke as GW
        import residualwert as RW
        kalk = RW.lade_kalkulation(Path(a.kalkulation))
        neben = Path(a.kalkulation).resolve().parent / "gewerke.yaml"
        schichtung = (GW.lade(Path(a.gewerke)) if a.gewerke
                      else GW.lade(neben) if neben.exists() else GW.alles_offen())
        brw = RW.lade_bodenrichtwert(Path(a.bodenrichtwert) if a.bodenrichtwert else None)
    erg = suche(kontext, regelwerk, a.umgang, tuple(a.tiefe), a.riegel, a.zeit,
                kalkulation=kalk, schichtung=schichtung, brw=brw)
    if kalk and Path(a.kalkulation).resolve() == BR.KALKULATION.resolve():
        erg["residualwert"]["vermerk"] = BR.VERMERK      # DR-0027 9.2
    if a.output:
        Path(a.output).write_text(json.dumps(erg, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.studie:
        Path(a.studie).write_text(json.dumps(studie(erg, Path(a.kontext), a.recht),
                                             ensure_ascii=False, indent=1), encoding="utf-8")
    su = erg["suche"]
    print(f"{TITEL} — {ERGEBNIS_WORT}, {su['bewertungen']} Kandidaten geprüft in {su['dauer_s']} s"
          + (f", ABGEBROCHEN nach {su['zeitrahmen_s']:g} s ({su['stand_bei_abbruch']})"
             if su["abgebrochen"] else ""))
    for v in erg["varianten"]:
        kz, sp = v["kennzahlen"], v["suchparameter"]
        print(f"  {v['name']}: {sp['riegel']} × {sp['breite_m']:.2f} × {sp['tiefe_m']:.2f} m, "
              f"{sp['geschosse']} G, {sp['drehung_grad']:.1f}° — GF {kz['geschossflaeche_m2']:.1f} m², "
              f"GRZ {kz['grz']:.3f}, GFZ {kz['gfz']:.3f}, Ampel {v['ampel']}")
        for x in v["anschlag"]:
            print(f"      {x['schritt']}: {x['text']}")
        x = v.get("residualwert")
        if x:
            print("      Residualwert: " + (
                f"{_eur(x['spanne_eur'][0])} bis {_eur(x['spanne_eur'][1])}, Ansatz "
                f"{_eur(x['ansatz_eur'])} ({x['herkunft']})" if x["spanne_eur"]
                else f"nicht bezifferbar — {x['grund']}"))
    if erg.get("residualwert"):
        rwerte = erg["residualwert"]
        print()
        print(rwerte["vergleich"]["satz"])
        if rwerte.get("vermerk"):
            print(f"*** {rwerte['vermerk']} ***")
        if rwerte["datenklasse"] != "K1":
            print(f"HINWEIS: Das Ergebnis trägt Datenklasse {rwerte['datenklasse']} (Preise, DR-0012).")
    print()
    print(erg["hinweis"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
