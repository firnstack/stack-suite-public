#!/usr/bin/env python3
"""Kennzahlen einer Kubatur-Studie — deterministisch, in Python, verbindlich.

Die Oberfläche zeigt beim Schieben eine Vorschau. Verbindlich ist nur, was
hier gerechnet wird: `--pruefe` rechnet jede Variante neu und vergleicht sie
mit der Vorschau des Browsers. Weicht etwas ab, endet der Lauf mit Fehler.

Der planungsrechtliche Rahmen kommt aus `recht.py` (Datei, nicht Code) und
trägt je Wert seine Herkunft: festgesetzt, aus der Umgebung abgeleitet oder
Platzhalter. Im Bericht ist damit sichtbar, was Recht ist und was Annahme.

Datenklasse K1. Bewertung und Wirtschaftlichkeit gehören in eine getrennte
*.k2.json und werden hier nicht gelesen.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date
from pathlib import Path

import dach as dachmodul
import huelle as huellmodul
import _pfade
_pfade.pv_kern()
from pv_kern import solarpflicht as sp  # noqa: E402
import config
import fassung
import recht
from sitecontext import herkunft as HK
import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import ausrichtung as AR
from sitecontext.belege import sha256
from sitecontext.geometrie import flaeche, ring_ccw, schwerpunkt

FORMAT = "firn-kubatur-studie"
VERSION = "0.2"

# Rückwärtskompatibel: wird genutzt, wenn keine Rechtsdatei angegeben ist.
REGELN_STANDARD = dict(recht.PLATZHALTER)


# --------------------------------------------------------------------------
# Geometrie
# --------------------------------------------------------------------------
def rechteck(mitte: list[float], breite: float, tiefe: float, drehung_grad: float) -> list[list[float]]:
    cx, cy = mitte
    a = math.radians(drehung_grad)
    cos_a, sin_a = math.cos(a), math.sin(a)
    ecken = [(-breite / 2, -tiefe / 2), (breite / 2, -tiefe / 2), (breite / 2, tiefe / 2), (-breite / 2, tiefe / 2)]
    return [[cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a] for dx, dy in ecken]


# Maßketten und Koten (Rechenkern, Gründer 13.12.2026): bis dahin rechnete
# nur der Browser sie (oberflaeche.py, MASSKETTE-JS). Jetzt hier, damit
# Generator und KI-Chat denselben Weg nehmen; Block 198 hält den Browser
# dagegen. Gleiche Regeln: jede Kante ab 0,5 m, Kote OK beim Flachdach,
# sonst TH und FH, Werte in m ü. NHN.
MASS_MIN_M = 0.5


def massketten(ring: list[list[float]]) -> list[dict]:
    """Länge je Kante des Grundrisses, Stummelkanten unter 0,5 m fallen weg."""
    n = len(ring)
    raus = []
    for i in range(n):
        p, q = ring[i], ring[(i + 1) % n]
        laenge = math.hypot(q[0] - p[0], q[1] - p[1])
        if laenge >= MASS_MIN_M:
            raus.append({"kante": i, "laenge_m": round(laenge, 2)})
    return raus


def koten(traufe_m_nhn: float, first_m_nhn: float) -> list[dict]:
    """OK beim Flachdach, sonst TH und FH; Werte in m ü. NHN, auf cm."""
    if first_m_nhn > traufe_m_nhn + 0.005:
        return [{"art": "traufe", "kuerzel": "TH", "wert_m_nhn": round(traufe_m_nhn, 2)},
                {"art": "first", "kuerzel": "FH", "wert_m_nhn": round(first_m_nhn, 2)}]
    return [{"art": "oberkante", "kuerzel": "OK", "wert_m_nhn": round(traufe_m_nhn, 2)}]


def r2(wert: float, stellen: int = 1) -> float:
    """Kaufmaennisch runden — wie JavaScript, nicht wie Pythons Bankers Rounding.

    Sonst zeigt die Oberflaeche 0,235 und der Bericht 0,236, und niemand traut
    beiden mehr.
    """
    faktor = 10 ** stellen
    return math.floor(abs(wert) * faktor + 0.5) / faktor * (1 if wert >= 0 else -1)


def _seite(ring: list[list[float]], welche: int) -> float:
    """Ersatzmass fuer breite/tiefe bei freiem Grundriss: die Bounding-Box.

    Ein L- oder U-Grundriss hat kein "Breite mal Tiefe". Das Dach darueber
    waere eine eigene Konstruktion; bis die gebaut ist, liefert die Box eine
    Spannweite, mit der sich rechnen laesst — und die Dachangabe bleibt
    `platzhalter`, solange niemand eine gesetzt hat.
    """
    werte = [p[welche] for p in ring]
    return max(werte) - min(werte)


def grundriss_ring(k: dict) -> list[list[float]]:
    """Grundriss eines Baukörpers: freies Polygon, sonst gedrehtes Rechteck.

    `grundriss` erlaubt L- und U-Formen aus einer Fachplanung; die Oberfläche
    erzeugt weiterhin Rechtecke, weil sich die zuverlässig bedienen lassen.
    """
    if k.get("grundriss"):
        ring = [[float(p[0]), float(p[1])] for p in k["grundriss"]]
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        return ring
    return rechteck(k["mitte"], float(k["breite"]), float(k["tiefe"]), float(k.get("drehung_grad", 0)))


def union_flaeche(polygone: list[list[list[float]]], schritt: float = 0.05) -> float:
    """Vereinigte Grundfläche mehrerer Grundrisse — Streifenintegration.

    Nötig, sobald Baukörper aneinanderstoßen oder sich überlappen (L-Form aus
    zwei Rechtecken): die Summe der Einzelflächen zählt die Überschneidung
    doppelt. Bei 5-cm-Streifen liegt der Fehler im Bereich weniger Zehntel
    Quadratmeter; die Methode steht im Ergebnis, damit die Zahl einordbar ist.
    """
    if not polygone:
        return 0.0
    xs = [p[0] for poly in polygone for p in poly]
    x0, x1 = min(xs), max(xs)
    flaeche_gesamt = 0.0
    x = x0 + schritt / 2
    while x < x1:
        abschnitte = []
        for poly in polygone:
            treffer = []
            n = len(poly)
            for i in range(n):
                ax, ay = poly[i]
                bx, by = poly[(i + 1) % n]
                if (ax <= x < bx) or (bx <= x < ax):
                    treffer.append(ay + (x - ax) / (bx - ax) * (by - ay))
            treffer.sort()
            for i in range(0, len(treffer) - 1, 2):
                abschnitte.append((treffer[i], treffer[i + 1]))
        abschnitte.sort()
        ende = None
        for a, b in abschnitte:
            if ende is None or a > ende:
                if ende is not None:
                    flaeche_gesamt += (ende - start) * schritt
                start, ende = a, b
            else:
                ende = max(ende, b)
        if ende is not None:
            flaeche_gesamt += (ende - start) * schritt
        x += schritt
    return flaeche_gesamt


def punkt_in_polygon(punkt: list[float], ring: list[list[float]]) -> bool:
    x, y = punkt
    drin = False
    for i in range(len(ring)):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % len(ring)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) / (y2 - y1) * (x2 - x1):
            drin = not drin
    return drin


def abstand_punkt_segment(p: list[float], a: list[float], b: list[float]) -> float:
    px, py = p
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    laenge2 = dx * dx + dy * dy
    if laenge2 == 0:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / laenge2))
    return math.dist(p, (ax + t * dx, ay + t * dy))


def abstand_zu_grenze(ring: list[list[float]], grenze: list[list[float]]) -> float:
    kleinster = float("inf")
    for p in ring:
        for j in range(len(grenze)):
            kleinster = min(kleinster, abstand_punkt_segment(p, grenze[j], grenze[(j + 1) % len(grenze)]))
    return kleinster


def _sat_ueberlappen(r1: list[list[float]], r2: list[list[float]]) -> bool:
    """Trennachsentest — exakt nur für konvexe Polygone. Berühren zählt nicht."""
    for polygon in (r1, r2):
        for i in range(len(polygon)):
            x1, y1 = polygon[i]
            x2, y2 = polygon[(i + 1) % len(polygon)]
            achse = (-(y2 - y1), x2 - x1)
            laenge = math.hypot(*achse)
            if laenge == 0:
                continue
            achse = (achse[0] / laenge, achse[1] / laenge)
            p1 = [p[0] * achse[0] + p[1] * achse[1] for p in r1]
            p2 = [p[0] * achse[0] + p[1] * achse[1] for p in r2]
            if max(p1) <= min(p2) + 1e-9 or max(p2) <= min(p1) + 1e-9:
                return False
    return True


def _kreuz(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def dreiecke(ring: list[list[float]]) -> list[list[list[float]]]:
    """Ohrenschnitt eines einfachen Polygons in xy. Konvex: das Polygon selbst.

    Doppelte und kollineare Punkte fallen vorher weg. Findet der Schnitt kein
    Ohr (Ring nicht einfach), bleibt der Rest als ein Stück — dann gilt für
    ihn der Trennachsentest wie bis zum 11.12.2026, nie weniger.
    """
    pkt = [list(map(float, p[:2])) for p in ring]
    if len(pkt) > 1 and pkt[0] == pkt[-1]:
        pkt.pop()
    sauber = []
    for p in pkt:
        if not sauber or math.dist(p, sauber[-1]) > 1e-9:
            sauber.append(p)
    pkt = sauber
    i = 0
    while len(pkt) > 3 and i < len(pkt):
        if abs(_kreuz(pkt[i - 1], pkt[i], pkt[(i + 1) % len(pkt)])) < 1e-12:
            pkt.pop(i)
            i = 0
        else:
            i += 1
    if len(pkt) < 3:
        return []
    flaeche = sum(_kreuz((0.0, 0.0), pkt[i], pkt[(i + 1) % len(pkt)]) for i in range(len(pkt)))
    if flaeche < 0:
        pkt.reverse()
    if all(_kreuz(pkt[i - 1], pkt[i], pkt[(i + 1) % len(pkt)]) > 0 for i in range(len(pkt))):
        return [pkt]
    raus, rest = [], pkt[:]
    while len(rest) > 3:
        for i in range(len(rest)):
            a, b, c = rest[i - 1], rest[i], rest[(i + 1) % len(rest)]
            if _kreuz(a, b, c) <= 1e-12:
                continue
            if any(_kreuz(a, b, q) >= 0 and _kreuz(b, c, q) >= 0 and _kreuz(c, a, q) >= 0
                   for q in rest if q is not a and q is not b and q is not c):
                continue
            raus.append([a, b, c])
            rest.pop(i)
            break
        else:
            raus.append(rest)
            return raus
    raus.append(rest)
    return raus


def rechtecke_ueberlappen(r1: list[list[float]], r2: list[list[float]]) -> bool:
    """Überlappen zwei Grundrisse in der Fläche? Berühren zählt nicht.

    Bis zum 11.12.2026 ein Trennachsentest über die ganzen Ringe — der gilt
    nur für konvexe Grundrisse. Ein L-förmiger Körper und ein Quadrat in
    seiner Nische galten als „ein Gebäude“; aus Rot (§ 6 Abs. 3) wurde Gelb
    (Review 30.11.2026, Fund 5, zugunsten des Entwurfs). Jetzt je Dreieck aus
    dem Ohrenschnitt; Dreiecke sind konvex, der Test ist dort exakt.
    Gespiegelt in oberflaeche.py (`ueberlappen`), Block 186 hält beide gegen
    eine Rasterzählung als dritten Weg.
    """
    if not r1 or not r2:
        return False
    if (max(p[0] for p in r1) <= min(p[0] for p in r2) or max(p[0] for p in r2) <= min(p[0] for p in r1)
            or max(p[1] for p in r1) <= min(p[1] for p in r2) or max(p[1] for p in r2) <= min(p[1] for p in r1)):
        return False
    return any(_sat_ueberlappen(d1, d2) for d1 in dreiecke(r1) for d2 in dreiecke(r2))


def segmente_schneiden(a1, a2, b1, b2) -> bool:
    def rich(p, q, r):
        w = (q[1] - p[1]) * (r[0] - q[0]) - (q[0] - p[0]) * (r[1] - q[1])
        return 0 if abs(w) < 1e-12 else (1 if w > 0 else 2)
    o1, o2, o3, o4 = rich(a1, a2, b1), rich(a1, a2, b2), rich(b1, b2, a1), rich(b1, b2, a2)
    return o1 != o2 and o3 != o4


def polygon_in_polygon(innen: list[list[float]], aussen: list[list[float]]) -> bool:
    """Liegt `innen` vollständig in `aussen`? Ecken drin und keine Kante gekreuzt."""
    if not all(punkt_in_polygon(p, aussen) for p in innen):
        return False
    for i in range(len(innen)):
        a1, a2 = innen[i], innen[(i + 1) % len(innen)]
        for j in range(len(aussen)):
            if segmente_schneiden(a1, a2, aussen[j], aussen[(j + 1) % len(aussen)]):
                return False
    return True


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag
# bauo-nrw-6-5-abstandsflaeche — dort als unvollstaendig gefuehrt
def abstandsflaechen(ring: list[list[float]], hoehe: float, faktor: float, mindest: float,
                     andere: list[list[list[float]]] | None = None,
                     wand_h: list[dict] | None = None) -> list[dict]:
    """Je Wand eine Fläche, senkrecht nach außen abgetragen, Tiefe max(0,4·H; 3 m).

    `wand_h` ist H je Wand aus `dach.wandhoehen` (Wandhöhe plus Dachzuschlag
    nach § 6 Abs. 4 Satz 7). Fehlt es, gilt `hoehe` für jede Wand.

    Maßgeblich ist BauO NRW 2018 in der Fassung vom 1. September 2026
    (zuletzt geändert durch Artikel 1 des Gesetzes vom 21. Juli 2026,
    GV. NRW. S. 537), geprüft am 16.10.2026 an recht.nrw.de.

    Vereinfachung gegenüber § 6, bewusst und dokumentiert — und sie fällt
    **zugunsten des Entwurfs** aus, deshalb hier mit Größenordnung:

    * Die Tiefe bemisst sich nach der Gebäudehöhe insgesamt, nicht nach der
      Höhe der jeweiligen Wand über Gelände (§ 6 Abs. 4 Satz 3 und 4).
    * Der Dachzuschlag nach § 6 Abs. 4 Satz 7 steht seit dem 24.10.2026 in
      `dach.wandhoehen` (Giebelflächen ein Drittel, Dächer über 45 Grad ein
      Drittel, über 70 Grad voll). Gauben und Dachaufbauten (Nr. 2 Buchst. b)
      sind nicht modelliert und stehen als "nicht gerechnet" in der Ausgabe.
      Vorher stand hier "Satz 6" — falsch, und an zwei Stellen gleich falsch.
    * Der Faktor nach § 6 Abs. 5 kommt seit dem 24.10.2026 aus
      `recht.abstandsflaeche_faktor` (#126): abgesenkt nur bei festgesetztem
      GE/GI/MK und der Angabe, dass ringsum dasselbe Baugebiet liegt (Satz 4).
      Satz 5 (3 m fuer kleine Wohngebaeude) nur mit belegter Annahme.
    * Vorbauten (§ 6 Abs. 6), die Erleichterung für Wohngebäude der
      Gebäudeklassen 1 und 2 mit höchstens drei oberirdischen Geschossen
      (§ 6 Abs. 5) und die Übernahme auf Nachbargrundstücke (§ 6 Abs. 2)
      bleiben außen vor.

    Ein Schmalseitenprivileg (16-m-Regel) steht hier bewusst nicht mehr: § 6
    BauO NRW 2018 kennt keines. Es als weggelassene Erleichterung zu nennen,
    hatte das Werkzeug konservativer aussehen lassen, als es ist.

    Was hier grün ist, ist nicht genehmigt — was rot ist, ist aber sicher
    eine Frage.
    """
    ergebnis = []
    n = len(ring)
    for i in range(n):
        h = wand_h[i]["h_m"] if wand_h else hoehe
        tiefe = max(faktor * h, mindest)
        a, b = ring[i], ring[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        laenge = math.hypot(dx, dy)
        if laenge < 1e-9:
            continue
        nx, ny = dy / laenge, -dx / laenge          # Außennormale bei CCW-Ring
        pruefpunkt = [(a[0] + b[0]) / 2 + nx * 0.02, (a[1] + b[1]) / 2 + ny * 0.02]
        if andere and any(punkt_in_polygon(pruefpunkt, o) for o in andere):
            continue                                 # Innenwand einer zusammengesetzten Form
        ergebnis.append({
            "wand": i + 1,
            "laenge_m": round(laenge, 2),
            "tiefe_m": round(tiefe, 2),
            "h_m": round(h, 2),
            **({k: wand_h[i][k] for k in ("rolle", "dachzuschlag_m", "gelaende_zuschlag_m", "grundlage")
                if k in wand_h[i]}
               if wand_h else {}),
            "polygon": [list(a), list(b),
                        [b[0] + nx * tiefe, b[1] + ny * tiefe],
                        [a[0] + nx * tiefe, a[1] + ny * tiefe]],
        })
    return ergebnis


def gelaende_unter(kontext: dict, ring: list[list[float]]) -> dict:
    """Wie stark faellt das Gelaende unter diesem Grundriss?

    Der Baukoerper sitzt in der Rechnung auf EINER Hoehe — dem naechsten
    DGM-Punkt am Schwerpunkt. Auf einem ebenen Grundstueck ist das richtig;
    am Hang ist es eine stille Annahme, und sie traegt Folgen: Einschnitt
    oder Aufschuettung, Sockelgeschoss, Erdmassen, und eine Gebaeudehoehe
    ueber Bezugspunkt, die an der Bergseite eine andere ist als an der
    Talseite.

    Dieses Modul rechnet davon nichts. Es misst das Gefaelle und sagt es —
    damit aus der Annahme ein sichtbarer Vorbehalt wird.
    """
    punkte = (kontext.get("gelaende", {}) or {}).get("punkte") or []
    if not punkte or len(ring) < 3:
        return {"gefaelle_m": None, "punkte": 0,
                "warum": "kein Gelaendemodell geladen"}
    drunter = [p for p in punkte if punkt_in_polygon([p["x"], p["y"]], ring)]
    if len(drunter) < 2:
        # Ein kleiner Grundriss faellt durch ein grobes Raster — und das
        # Raster liegt nicht am Nullpunkt ausgerichtet: an einem Pilotgrundstueck
        # war der naechste DGM-Punkt 10 m vom Schwerpunkt entfernt, obwohl das Raster
        # 5 m ist. Ein fester Zuschlag von 5 m traf deshalb daneben. Der
        # Radius waechst jetzt in Rasterschritten, bis genug Punkte da sind.
        mx, my = schwerpunkt(ring)
        weiteste = max(math.dist((p[0], p[1]), (mx, my)) for p in ring)
        raster = float((kontext.get("gelaende", {}) or {}).get("raster_m") or 5.0)
        naeherung = True
        for schritte in (1, 2, 3, 4):
            grenze = weiteste + schritte * 2.0 * raster
            drunter = [p for p in punkte
                       if math.dist((p["x"], p["y"]), (mx, my)) <= grenze]
            if len(drunter) >= 4:
                break
    else:
        naeherung = False
    if len(drunter) < 2:
        return {"gefaelle_m": None, "punkte": len(drunter),
                "warum": "zu wenige Gelaendepunkte unter dem Baukoerper"}
    z = [p["z"] for p in drunter]
    return {
        "gefaelle_m": round(max(z) - min(z), 2),
        "tiefster_m_nhn": round(min(z), 2),
        "hoechster_m_nhn": round(max(z), 2),
        "punkte": len(drunter),
        "genaehert": naeherung,
        "warum": ("aus den DGM1-Punkten im Umkreis des Baukoerpers — der "
                  "Grundriss ist kleiner als das Gelaenderaster, gemessen "
                  "wird deshalb die naehere Umgebung" if naeherung
                  else "aus den DGM1-Punkten unter dem Grundriss"),
    }


def gelaende_hoehe(kontext: dict, punkt: list[float]) -> float:
    """Nächstgelegener DGM-Punkt. Keine Interpolation — bewusst (siehe README)."""
    punkte = kontext.get("gelaende", {}).get("punkte") or []
    if not punkte:
        return kontext["bezugspunkt"]["gelaende_m_nhn"]
    naechster = min(punkte, key=lambda p: (p["x"] - punkt[0]) ** 2 + (p["y"] - punkt[1]) ** 2)
    return naechster["z"]


# Worauf ein Körper steht, als Wort (#150, Paketvertrag): auf dem höchsten
# Geländepunkt an seinen Ecken, oder — ohne Geländemodell — auf dem Nullpunkt.
# Das Renderpaket gibt es als `entwurf_hoehenbezug` weiter.
HOEHENBEZUG_ART = ("hoechster_eckpunkt", "nullpunkt")


def af_tiefe_text(f: dict, faktor: float) -> str:
    """Woraus die Tiefe einer Abstandsfläche besteht — für den Befund (#200).

    Wortlaut Chat 01 vom 16.11.2026: H wird in seine Bestandteile zerlegt, und
    genannt wird nur, was größer als null ist. Vorher hieß es immer „H mit
    Dachzuschlag nach § 6 Abs. 4 Satz 7“, auch am Flachdach, wo der Zuschlag
    vom Hang kam. Gegenstück im Browser: `afTiefeText` in oberflaeche.py;
    Block 122 hält beide gleich.
    """
    def z(x: float) -> str:
        return f"{x:.2f}".replace(".", ",")
    h = float(f["h_m"])
    dach = float(f.get("dachzuschlag_m") or 0.0)
    hang = float(f.get("gelaende_zuschlag_m") or 0.0)
    teile = [f"{z(h - dach - hang)} m Wandhöhe"]
    if hang > 0:
        teile.append(f"{z(hang)} m Zuschlag am Hang nach § 6 Abs. 4 Sätze 4 und 5")
    if dach > 0:
        teile.append(f"{z(dach)} m Zuschlag für das Dach nach § 6 Abs. 4 Satz 7")
    f_txt = f"{faktor:g}".replace(".", ",")
    if float(f["tiefe_m"]) > faktor * h + 0.005:
        # Die Mindesttiefe greift; 0,4 × H allein wäre kleiner.
        return (f"Tiefe {z(float(f['tiefe_m']))} m Mindesttiefe; {f_txt} × H = {z(faktor * h)} m; "
                f"H = " + " + ".join(teile))
    return f"Tiefe {z(float(f['tiefe_m']))} m = {f_txt} × H; H = " + " + ".join(teile)


def hoehenbezug(kontext: dict, ring: list[list[float]]) -> dict:
    """Worauf der Baukoerper steht — fuer Rechnung UND Bild (#132).

    Bis zum 24.10.2026 stand er in der Rechnung auf dem DGM-Punkt am
    Schwerpunkt und im Renderpaket auf dem Bezugspunkt: zwei Setzungen, und
    am Hang steckte er im Bild bis 1,1 m im Boden. Jetzt eine Setzung: der
    **hoechste Gelaendepunkt an den Gebaeudeecken** (Entscheid des Gruenders
    24.10.2026). Das ist die strenge Lesart — keine Abgrabung angenommen, an
    der Talseite steht der Koerper auf einem Sockel, und die Wandhoehen dort
    sind die groesseren.

    Die Eckhoehen tragen auch § 6 Abs. 4 Saetze 4 und 5 BauO NRW: bei
    geneigter Gelaendeoberflaeche zaehlt die im Mittel gemessene Wandhoehe,
    aus den Wandhoehen an den Gebaeudekanten. Gelaende je Ecke ist der
    naechste DGM-Punkt, nicht interpoliert (wie `gelaende_hoehe`).
    """
    if not (kontext.get("gelaende", {}).get("punkte")):
        z = kontext["bezugspunkt"]["gelaende_m_nhn"]
        return {"basis_m_nhn": z, "ecken_m_nhn": [z] * len(ring), "mittel_m_nhn": z,
                "art": HOEHENBEZUG_ART[1],
                "herleitung": "kein Geländemodell — Höhe des Bezugspunkts"}
    ecken = [gelaende_hoehe(kontext, p) for p in ring]
    return {"basis_m_nhn": max(ecken), "ecken_m_nhn": ecken,
            "mittel_m_nhn": sum(ecken) / len(ecken), "art": HOEHENBEZUG_ART[0],
            "herleitung": "höchster Geländepunkt an den Gebäudeecken (nächster DGM-Punkt je "
                          "Ecke) — keine Abgrabung angenommen"}


def wand_gelaende_zuschlag(hb: dict, i: int) -> float:
    """§ 6 Abs. 4 Saetze 4 und 5: um wieviel die Wand i ueber ihrem Gelaende
    hoeher ist als ueber der Basis — Basis minus Mittel der beiden Eckhoehen."""
    e = hb["ecken_m_nhn"]
    return hb["basis_m_nhn"] - (e[i] + e[(i + 1) % len(e)]) / 2.0


# --------------------------------------------------------------------------
# Kennzahlen
# --------------------------------------------------------------------------
def _rahmen_text(regelwerk: dict, feld: str) -> str:
    """§ 30 kennt Höchstwerte, § 34 einen Rahmen. Der Bericht soll das sagen."""
    if regelwerk.get("rechtsfall", "").endswith("34"):
        return "überschreitet den Rahmen der näheren Umgebung"
    # .get statt [] : ein Regelwerk ohne Herkunftsspalte ist kein Grund
    # abzustuerzen, sondern einer, "angenommen" zu sagen. Gefunden an einem
    # von Hand gebauten Regelwerk — die echte Kette setzt die Spalte immer,
    # aber darauf soll sich diese Zeile nicht verlassen.
    return "über dem festgesetzten Höchstwert" \
        if (regelwerk.get("herkunft") or {}).get(feld) == recht.HERKUNFT_FEST \
        else "über dem angenommenen Höchstwert"


def rasterpruefung(k: dict, raster_mm: float) -> dict:
    """Passt das Maß ins Systemraster des Bausystems?

    Die Kubatur wird später mit gerasterten Bauteilen gefüllt. Wenn Breite und
    Tiefe nicht aufgehen, taucht der Rest erst auf, wenn die Kubatur längst
    verteidigt ist — deshalb steht die Frage hier am Anfang.
    """
    if k.get("grundriss") or not raster_mm:
        return {"geprueft": False, "grund": "freies Polygon oder kein Raster angegeben"}
    raster_m = raster_mm / 1000.0
    def rest(mass):
        r = round((float(mass) % raster_m) * 1000)
        return min(r, round(raster_mm - r)) if r else 0
    return {
        "geprueft": True,
        "raster_mm": raster_mm,
        "rest_breite_mm": rest(k["breite"]),
        "rest_tiefe_mm": rest(k["tiefe"]),
        "rest_geschosshoehe_mm": rest(k.get("geschosshoehe_m", 3.0)),
    }


ERSCHLIESSUNG_ARTEN = ("kern", "treppenhaus", "schachtzone")


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag
# bauo-nrw-2-3-gebaeudeklassen
# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag bauo-nrw-46-1-dachraum
AUFENTHALT_DACHRAUM_M = 2.20       # § 46 Abs. 1 Satz 2 BauO NRW, lichte Raumhoehe im Dachraum


def okff_ueber_gelaende(k: dict, gh: float, hb: dict) -> tuple[float, bool]:
    """Hoehe nach § 2 Abs. 3 Satz 2 BauO NRW: Fussbodenoberkante des
    hoechstgelegenen Geschosses, IN DEM EIN AUFENTHALTSRAUM MOEGLICH IST,
    ueber der Gelaendeoberflaeche im Mittel. Rueckgabe (Hoehe, Dachraum zaehlt).

    Bis zum 24.10.2026 zaehlte hier nur das oberste Vollgeschoss. Unter einem
    geneigten Dach ist ein Aufenthaltsraum moeglich, sobald er im Dachraum
    2,20 m lichte Hoehe ueber der Haelfte seiner Flaeche erreicht (§ 46 Abs. 1
    Satz 2) — dann misst die Hoehe ab dem Dachgeschossfussboden. Drei
    Geschosse mit Satteldach lagen damit in GK 3 statt GK 4 oder 5,
    zugunsten des Entwurfs (#123). Streng angenommen: moeglich, sobald der
    Dachaufbau selbst 2,20 m erreicht; Konstruktionshoehen zieht das
    Werkzeug nicht ab, es nimmt den Dachraum also eher zu frueh an.
    """
    geschosse = int(k["geschosse"])
    versatz = hb["basis_m_nhn"] - hb["mittel_m_nhn"]
    d = dachmodul.pruefe(k.get("dach"))
    if d["form"] != "flach":
        ring = grundriss_ring(k)
        b_ = float(k.get("breite", 0.0)) or _seite(ring, 0)
        t_ = float(k.get("tiefe", 0.0)) or _seite(ring, 1)
        if dachmodul.hoehen(d, b_, t_, geschosse * gh)["dachaufbau_m"] >= AUFENTHALT_DACHRAUM_M - 1e-9:
            return geschosse * gh + versatz, True
    return (geschosse - 1) * gh + versatz, False


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag bauo-nrw-2-4-gelaendeoberflaeche
GK_VORBEHALT_GELAENDE = ("Erdgeschossfußboden auf dem höchsten Geländepunkt an den Ecken "
                         "angenommen, gemessen über dem Mittel des natürlichen Geländes; "
                         "setzt der Entwurf das Erdgeschoss höher (Sockel), liegt der Wert "
                         "zu niedrig, und eine festgesetzte Geländeoberfläche (§ 2 Abs. 4 "
                         "BauO NRW) ist nicht berücksichtigt")


def gebaeudeklasse(hoehe_okff_m: float, nutzungseinheit_max_m2: float | None = None) -> dict:
    """Gebäudeklasse nach § 2 Abs. 3 BauO NRW — konservativ, mit Vorbehalt.

    Maßgeblich ist die Fußbodenoberkante des höchsten Geschosses, in dem ein
    Aufenthaltsraum möglich ist, über der mittleren Geländeoberfläche. Seit
    #132 steht der Erdgeschossfußboden auf dem höchsten Geländepunkt an den
    Ecken, und `okff_ueber_gelaende` misst über dem Mittel — am Hang also
    höher als "Erdgeschoss gleich Gelände", wie der Vorbehalt bis zum
    27.10.2026 sagte (#141 k, Stichprobe Chat 01). Zu niedrig bleibt der Wert,
    wenn der Entwurf das Erdgeschoss höher setzt (Sockel). Und gemessen wird
    über dem natürlichen Gelände, nicht über einer festgesetzten Höhenlage
    (§ 2 Abs. 4, #141 l).

    Zahl und Größe der Nutzungseinheiten stehen in dieser Phase nicht fest.
    Deshalb wird die **strengere** Klasse angesetzt und die erreichbare
    daneben genannt: welche gilt, entscheidet der Entwurf, nicht das Skript.
    Die Gebäudeklasse ist keine Kubatur-Randbedingung, sondern entscheidet
    über die Eignung der Bausysteme (Zulassung) — sie ist die Größe, an der
    die Machbarkeitsstudie an die Systemauswahl übergibt.
    """
    klein = nutzungseinheit_max_m2 is not None and nutzungseinheit_max_m2 <= 400.0
    if hoehe_okff_m <= 7.0:
        return {"klasse": "GK3",
                "herkunft": "abgeleitet — OKFF höchstes Geschoss "
                            f"{hoehe_okff_m:.2f} m über Gelände, § 2 Abs. 3 BauO NRW",
                "besser_moeglich": "GK1 (freistehend) oder GK2, wenn höchstens zwei "
                                   "Nutzungseinheiten mit zusammen nicht mehr als 400 m²",
                "vorbehalt": GK_VORBEHALT_GELAENDE + "; Zahl der Nutzungseinheiten nicht bekannt"}
    if hoehe_okff_m <= 13.0:
        return {"klasse": "GK4" if klein else "GK5",
                "herkunft": "abgeleitet — OKFF höchstes Geschoss "
                            f"{hoehe_okff_m:.2f} m über Gelände, § 2 Abs. 3 BauO NRW"
                            + (" · Nutzungseinheit ≤ 400 m² angegeben" if klein else ""),
                "besser_moeglich": None if klein else
                                   "GK4, wenn jede Nutzungseinheit in einem Geschoss nicht "
                                   "mehr als 400 m² hat "
                                   "(nutzungseinheit_max_m2 in der Studie setzen)",
                "vorbehalt": GK_VORBEHALT_GELAENDE
                             + ("" if klein else "; Größe der Nutzungseinheiten nicht bekannt, "
                                                 "deshalb die strengere Klasse angesetzt")}
    return {"klasse": "GK5",
            "herkunft": "abgeleitet — OKFF höchstes Geschoss "
                        f"{hoehe_okff_m:.2f} m über Gelände (> 13 m), § 2 Abs. 3 BauO NRW",
            "besser_moeglich": None,
            "vorbehalt": GK_VORBEHALT_GELAENDE}


def lies_erschliessung(pfad: Path, kontext: dict) -> list[dict]:
    """Erschließungskerne, Treppenhäuser und Schachtzonen einlesen.

    Zwei Formen: GeoJSON in EPSG:25832 (so exportiert QGIS) oder eine
    JSON-Datei mit `ring_lokal`. UTM wird über den Bezugspunkt in lokale
    Koordinaten gelegt — dieselbe Konvention wie im Kontextmodell.

    Diese Flächen werden nicht hergeleitet, sondern gesetzt (DR-0015 15.2):
    wo der Kern liegt, entscheidet die Planung. Das Tool prüft nur, ob er
    im Baukörper liegt, und rechnet seinen Anteil an der Geschossfläche.
    """
    daten = json.loads(pfad.read_text())
    bp = kontext["bezugspunkt"]
    raus: list[dict] = []

    def eintrag(nr, ring, eig):
        art = str(eig.get("art") or "kern").lower()
        if art not in ERSCHLIESSUNG_ARTEN:
            raise SystemExit(f"{pfad.name}: art {art!r} unbekannt — erlaubt: "
                             + ", ".join(ERSCHLIESSUNG_ARTEN))
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        return {"id": str(eig.get("id") or eig.get("kennung") or f"{art}-{nr:02d}"),
                "art": art,
                "begruendung": eig.get("begruendung") or "",
                "ring_lokal": ring_ccw([[round(x, 3), round(y, 3)] for x, y in ring]),
                "flaeche_m2": None}

    if daten.get("elemente"):
        for i, e in enumerate(daten["elemente"], 1):
            raus.append(eintrag(i, [[float(a), float(b)] for a, b in e["ring_lokal"]], e))
    else:
        merkmale = daten.get("features") or [daten]
        for i, f in enumerate(merkmale, 1):
            geom = f.get("geometry", f)
            eig = f.get("properties", {}) or {}
            formen = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
            for teil in formen:
                ring = [[float(pt[0]), float(pt[1])] for pt in teil[0]]
                if abs(ring[0][0]) <= 180 and abs(ring[0][1]) <= 90:
                    raise SystemExit(f"{pfad.name} liegt in WGS84 — bitte in EPSG:25832 exportieren.")
                raus.append(eintrag(i, [[x - bp["utm32_e"], y - bp["utm32_n"]] for x, y in ring], eig))

    for e in raus:
        e["flaeche_m2"] = round(flaeche(e["ring_lokal"]), 1)
    return raus


# #205 (d), Chat 01 21. und 22.11.2026: die Regeln, deren Befunde die Farbe
# der Gesamtampel setzen — jede Regel, die einen Befund schreibt (Lesart 1:
# auch Hinweise färben gelb). Der Satz unter der Ampel wird hieraus erzeugt;
# Block 169 hält die Liste in beide Richtungen gegen Python und Browser.
AMPEL_REGELN = ("GRZ", "GRZ II", "GFZ", "Vollgeschosse", "Gebäudehöhe", "Abstandsfläche",
                "Baugrenze", "Grundstücksgrenze", "Kontext", "Geometrie", "Gelände",
                "Erschließung", "Systemraster", "Solarpflicht", "Bestand", "BauNVO-Fassung",
                "Ihre Annahme")


def ampel_aus(befunde: list[dict]) -> str:
    """Rot, wenn ein Befund rot ist; gelb, wenn es überhaupt einen gibt; sonst grün."""
    return "rot" if any(b["art"] == "rot" for b in befunde) else ("gelb" if befunde else "gruen")


SOLAR_ORTSRECHT = ("Solarpflicht: Festlegungen durch örtliche Bauvorschrift oder "
                   "Bebauungsplan gehen vor (§ 42a Abs. 1 Satz 3 BauO NRW) und können "
                   "mehr verlangen — sie sind nicht geprüft")


# DR-0029 Nachtrag 19.10.2026, Backlog #130
BESTAND_UMGANG = ("ergaenzung", "aufstockung", "ersatzneubau")

# Die Stellungen des Schalters (U3, Backlog #163) auf die Werte von
# bestand_umgang — eine Stelle, in die 3D-Seite eingespeist (Block 116).
# „Bestand“ ist keine Variante: Die Stellung zeigt Bestandsdaten und rechnet
# nichts (der vierte Wert `erhalt` erst mit einer eigenen Rechnung, Chat 01
# 15.11.2026). Die erste Wahl je Stellung ist ihr Standard.
STELLUNG = {"erweitern": ("ergaenzung", "aufstockung"), "neubau": ("ersatzneubau",)}
STELLUNG_NAME = {"ergaenzung": "Anbau", "aufstockung": "Aufstockung", "ersatzneubau": "Neubau"}
assert all(w in BESTAND_UMGANG for ws in STELLUNG.values() for w in ws)


def _traufe_bestand(g: dict) -> float | None:
    """Traufhoehe ueber Gelaende: der tiefste Punkt der LoD2-Dachflaechen.

    measuredHeight (`hoehe_m`) ist die Firsthoehe; wer daraus Geschosse
    zaehlt, zaehlt das Dach mit. Gibt es keine Dachflaechen, bleibt nur sie —
    das ist die strengere Schaetzung.
    """
    zs = [pt[2] for f in (g.get("dachflaechen_lokal") or []) for pt in f
          if isinstance(pt, (list, tuple)) and len(pt) >= 3]
    if zs:
        return min(zs)
    return g.get("hoehe_m")


def bestand_flaechen(kontext: dict, geschosshoehe_m: float,
                     geschosshoehe_herkunft: str | None = None) -> dict:
    """Der Bestand auf dem Flurstueck, aufbereitet fuer GRZ und GFZ.

    Einmal hier gerechnet; die Vorschau bekommt das Ergebnis mit KONTEXT und
    rechnet nur noch Vereinigung und Summe. Grundflaeche aus ALKIS (amtlich),
    sonst aus LoD2. Die Geschossflaeche ist eine **Schaetzung**: ALKIS fuehrt
    hier keine Geschosszahl, also Traufhoehe durch Geschosshoehe der Studie,
    **aufgerundet** — eher ein Geschoss zu viel als eins zu wenig
    (Richtungsregel). Die abgerundete Zahl steht daneben, fuer den Vermerk.

    Herkunft der Schaetzung: die schwaechste beteiligte (DR-0020 Nachtrag II
    Ziff. 2) — die des Bestands aus dem Kontextmodell und die der
    Geschosshoehe, die `geschosshoehe_herkunft` als Klartext aus recht.py
    hereinreicht. Das Aufrunden sagt, wohin die Zahl irrt; die Herkunft, wie
    belegt sie ist. Beides steht in der Ausgabe.
    """
    b = kontext.get("bestand")
    if not b or b.get("bebaut") is None:
        return {"bebaut": None,
                "warum": (b or {}).get("warum") or "das Kontextmodell fuehrt keinen Bestand "
                         "(aelteres Format oder synthetisches Modell)"}
    if not b["bebaut"]:
        return {"bebaut": False, "ringe": [], "grundflaeche_m2": 0.0,
                "geschossflaeche_m2": 0.0, "geschossflaeche_abgerundet_m2": 0.0,
                "ohne_hoehe": 0, "warum": b.get("warum")}
    gebaeude = b.get("gebaeude") or []
    lod2 = {g["id"]: g for g in gebaeude if g.get("quelle") == "lod2"}
    alkis = [g for g in gebaeude if g.get("quelle") == "alkis"]
    massgeblich = alkis or list(lod2.values())
    ringe, gf, gf_ab, ohne = [], 0.0, 0.0, 0
    for g in massgeblich:
        if g.get("ring_lokal"):
            ringe.append(g["ring_lokal"])
        hoehe_von = g if g.get("quelle") == "lod2" else lod2.get(g.get("lod2_id"), {})
        traufe = _traufe_bestand(hoehe_von) if hoehe_von else None
        if not traufe or traufe <= 0:
            ohne += 1
            continue
        a = float(g["grundflaeche_m2"])
        gf += a * max(1, math.ceil(traufe / geschosshoehe_m - 1e-9))
        gf_ab += a * max(1, math.floor(traufe / geschosshoehe_m + 1e-9))
    gh_zustand = config._herkunft(geschosshoehe_herkunft or "")[0]
    return {"bebaut": True, "ringe": ringe,
            "geschossflaeche_herkunft": HK.schwaechste(
                [b.get("herkunft") or HK.PLATZHALTER, gh_zustand]),
            "grundflaeche_m2": round(sum(float(g["grundflaeche_m2"]) for g in massgeblich), 1),
            "geschossflaeche_m2": round(gf, 1),
            "geschossflaeche_abgerundet_m2": round(gf_ab, 1),
            "ohne_hoehe": ohne, "anzahl": len(massgeblich),
            "auf_der_grenze": bool(b.get("auf_der_grenze")),
            "herleitung": (f"Grundflaeche aus {'ALKIS' if alkis else 'LoD2'}; Geschossflaeche "
                           f"geschaetzt aus der Traufhoehe (LoD2) durch {geschosshoehe_m} m "
                           f"Geschosshoehe, aufgerundet")}


def bestand_lesart(umgang: str | None, bf: dict) -> str:
    """mit | ohne | unbebaut | unbekannt — wie der Bestand in GRZ und GFZ eingeht."""
    if umgang is not None and umgang not in BESTAND_UMGANG:
        raise SystemExit(f"bestand_umgang '{umgang}' ist nicht gefuehrt. "
                         f"Moeglich: {', '.join(BESTAND_UMGANG)}.")
    if bf["bebaut"] is None:
        return "unbekannt"
    if not bf["bebaut"]:
        return "unbebaut"
    # Fehlt die Wahl, die strengere Lesart (DR-0029 Nachtrag Ziff. 3).
    return "ohne" if umgang == "ersatzneubau" else "mit"


def _bestand_kennzahl(umgang, lesart, bf, gr_ohne, gf_ohne, gr_mit, gf_mit, a) -> dict:
    """Was mit dem Bestand gerechnet wurde, und was die andere Lesart ergaebe."""
    q = (lambda x: r2(x / a, 3)) if a else (lambda x: 0.0)
    raus = {"umgang": umgang, "gewaehlt": umgang is not None, "lesart": lesart,
            "bebaut": bf["bebaut"]}
    if bf["bebaut"]:
        raus.update({
            "grundflaeche_m2": bf["grundflaeche_m2"],
            "geschossflaeche_m2": bf["geschossflaeche_m2"],
            "geschossflaeche_abgerundet_m2": bf["geschossflaeche_abgerundet_m2"],
            "geschossflaeche_herkunft": bf["geschossflaeche_herkunft"],
            "ohne_hoehe": bf["ohne_hoehe"],
            "herleitung": bf["herleitung"],
            "mit_bestand": {"grz": q(gr_mit), "gfz": q(gf_mit)},
            "ohne_bestand": {"grz": q(gr_ohne), "gfz": q(gf_ohne)},
            # Abbruch nur, wo er Teil des Szenarios ist — oder die Wahl fehlt
            # (dann die strengere Lesart auch hier). Beziffert wird er nicht:
            # es gibt keinen Kennwert (DR-0029 Ch. 1, #90; Gruender 24.10.2026).
            "abbruch": (umgang in (None, "ersatzneubau")),
        })
    else:
        raus["warum"] = bf.get("warum")
        raus["abbruch"] = False
    return raus


def _bestand_befunde(bk: dict, bf: dict, ringe: list, umgang: str | None) -> list[dict]:
    out = []
    if bk["lesart"] == "unbekannt":
        out.append({"art": "gelb", "koerper": None, "regel": "Bestand",
                    "text": "Ob auf dem Grundstück schon etwas steht, ist unbekannt — GRZ und GFZ "
                            "sind ohne Bestand gerechnet und insoweit zu günstig"})
        return out
    if not bk["bebaut"]:
        return out
    m, o = bk["mit_bestand"], bk["ohne_bestand"]
    if not bk["gewaehlt"]:
        out.append({"art": "gelb", "koerper": None, "regel": "Bestand",
                    "text": f"bestand_umgang nicht gewählt — gerechnet mit Bestand (strengere Lesart): "
                            f"GRZ {m['grz']:.3f}, GFZ {m['gfz']:.3f}. Als Ersatzneubau wären es GRZ "
                            f"{o['grz']:.3f}, GFZ {o['gfz']:.3f}, dazu Abbruchkosten"})
    elif umgang == "ersatzneubau":
        out.append({"art": "hinweis", "koerper": None, "regel": "Bestand",
                    "text": "Ersatzneubau: der Bestand entfällt, GRZ und GFZ ohne ihn — "
                            "Abbruchkosten kommen hinzu und sind nicht beziffert; "
                            "der tragbare Preis ist insoweit zu hoch"})
    else:
        out.append({"art": "hinweis", "koerper": None, "regel": "Bestand",
                    "text": f"{'Ergänzung' if umgang == 'ergaenzung' else 'Aufstockung'}: "
                            f"der Bestand zählt in GRZ und GFZ mit ({bk['grundflaeche_m2']:.0f} m² "
                            f"Grundfläche, {bk['geschossflaeche_m2']:.0f} m² Geschossfläche geschätzt)"})
    if bk["lesart"] == "mit":
        if bk["geschossflaeche_abgerundet_m2"] < bk["geschossflaeche_m2"]:
            out.append({"art": "hinweis", "koerper": None, "regel": "Bestand",
                        "text": f"Geschossfläche des Bestands geschätzt, Geschosse aufgerundet "
                                f"({bk['geschossflaeche_m2']:.0f} m²); abgerundet wären es "
                                f"{bk['geschossflaeche_abgerundet_m2']:.0f} m². Gemessen werden "
                                f"Vollgeschosse — die Bauakte ersetzt die Schätzung"})
        if bk["ohne_hoehe"]:
            out.append({"art": "gelb", "koerper": None, "regel": "Bestand",
                        "text": f"{bk['ohne_hoehe']} Bestandsgebäude ohne Höhe — ihre Geschossfläche "
                                f"fehlt in der GFZ, die damit nur eine Untergrenze ist"})
        if umgang == "ergaenzung" and bf["ringe"] and any(
                rechtecke_ueberlappen(r, b) for _, r in ringe for b in bf["ringe"]):
            out.append({"art": "gelb", "koerper": None, "regel": "Bestand",
                        "text": "Ergänzung, aber ein Baukörper überlappt den Bestand — "
                                "Grundfläche vereinigt gerechnet; gemeint ist wohl Aufstockung"})
    return out


def rechne_variante(variante: dict, kontext: dict, regelwerk: dict, raster_mm: float = 125.0,
                    erschliessung: list[dict] | None = None) -> dict:
    grenze = kontext["grundstueck"]["ring_lokal"]
    grundstueck_m2 = kontext["grundstueck"]["flaeche_m2"]
    baufenster = regelwerk.get("baufenster_lokal")
    bezug = regelwerk["bezugspunkt_m_nhn"]
    befunde: list[dict] = []
    koerper_ergebnis = []
    ringe = []
    alle_flaechen: list[dict] = []
    # Ungerundete Werte für die Summen: wer gerundete Einzelwerte addiert,
    # bekommt eine andere Summe als wer erst addiert und dann rundet — genau
    # daran hing die letzte Abweichung zwischen Vorschau und Rechnung.
    roh: list[dict] = []

    # § 6 Abs. 5 Satz 5 (#126): nur mit belegter Annahme der Studie, und dann
    # als "Ihre Annahme" neben der strengen Zahl (DR-0032 Auflage 4).
    _gh = lambda k: float(k.get("geschosshoehe_m", regelwerk["geschosshoehe_m"]))  # noqa: E731
    # Hoehenbezug je Koerper vorab (#132): Satz 5 und die Gebaeudeklasse
    # messen die OKFF ueber der MITTLEREN Gelaendeoberflaeche.
    hbs = {k["id"]: hoehenbezug(kontext, grundriss_ring(k)) for k in variante["baukoerper"]}
    _okff = lambda k: okff_ueber_gelaende(k, _gh(k), hbs[k["id"]])[0]  # noqa: E731
    satz5 = recht.abstandsflaeche_satz5(
        variante.get("gebaeudeklasse_annahme"),
        max((_okff(k) for k in variante["baukoerper"]), default=0.0),
        # Ein Dachgeschoss, in dem ein Aufenthaltsraum möglich ist, ist ein
        # oberirdisches Geschoss (§ 2 Abs. 5 Satz 2 im Umkehrschluss; #141 m,
        # Stichprobe Chat 01 27.10.2026). Bis dahin zählten nur die Vollgeschosse.
        max((int(k["geschosse"]) + int(okff_ueber_gelaende(k, _gh(k), hbs[k["id"]])[1])
             for k in variante["baukoerper"]), default=0))
    if satz5["gilt"]:
        befunde.append({"art": "hinweis", "koerper": None, "regel": "Ihre Annahme",
                        "text": satz5["text"]})
    elif satz5["angegeben"]:
        befunde.append({"art": "gelb", "koerper": None, "regel": "Ihre Annahme",
                        "text": f"gebaeudeklasse_annahme nicht angesetzt: {satz5['grund']}"})

    for k in variante["baukoerper"]:
        gh_geschoss = float(k.get("geschosshoehe_m", regelwerk["geschosshoehe_m"]))
        geschosse = int(k["geschosse"])
        ring = grundriss_ring(k)
        ringe.append((k["id"], ring))
        grundflaeche = flaeche(ring)
        # `hoehe` ist und bleibt die Wandhoehe bis zur Traufe. Daran haengen
        # Abstandsflaechen und Gebaeudehoehe ueber Bezugspunkt; ob und wie ein
        # Dach dort anzurechnen ist, regelt § 6 BauO NRW und ist hier nicht
        # geprueft. Das Dach kommt als eigene Groesse dazu, nicht in die alte.
        hoehe = geschosse * gh_geschoss
        d = dachmodul.pruefe(k.get("dach"))
        breite_k = float(k.get("breite", 0.0)) or _seite(ring, 0)
        tiefe_k = float(k.get("tiefe", 0.0)) or _seite(ring, 1)
        gamma = AR.fuer_kontext(kontext)["konvergenz_grad"]
        dachteile = dachmodul.flaechen(breite_k, tiefe_k,
                                       float(k.get("drehung_grad", 0.0)), d,
                                       konvergenz_grad=gamma)
        dachhoehen = dachmodul.hoehen(d, breite_k, tiefe_k, hoehe)
        dachsumme = dachmodul.zusammenfassung(dachteile)
        # Solarpflicht-Vorpruefung, Neubauweg (DR-0028 Auflage 3). Ist der
        # Ueberstand nicht gesetzt, wird ueber die angenommene Spanne gerechnet
        # und am unguenstigsten Ende beurteilt (Auflage 7).
        if d["herkunft"] == "platzhalter" or not k.get("dach", {}).get("ueberstand_m"):
            stufen_ue = {u: dachmodul.flaechen(breite_k, tiefe_k,
                                               float(k.get("drehung_grad", 0.0)),
                                               {**d, "ueberstand_m": u},
                                               konvergenz_grad=gamma)
                         for u in (sp.UEBERSTAND_SPANNE_M[0], 0.3,
                                   sp.UEBERSTAND_SPANNE_M[1])}
            ue_herkunft = "platzhalter"
        else:
            stufen_ue = {d["ueberstand_m"]: dachteile}
            ue_herkunft = d["herkunft"]   # die der Dachangabe (#160, Konkretisierung III)
        solar = sp.vorpruefung(stufen_ue, ue_herkunft)
        umfang = sum(math.dist(ring[i], ring[(i + 1) % len(ring)])
                     for i in range(len(ring)))
        huelle_k = huellmodul.huelle(grundflaeche, umfang, hoehe, dachteile, d,
                                     dachhoehen["dachaufbau_m"], breite_k, tiefe_k)
        gefaelle = gelaende_unter(kontext, ring)
        hb = hbs[k["id"]]
        gelaende = hb["basis_m_nhn"]                      # Fusspunkt des Koerpers (#132)
        gebaeudehoehe = gelaende + hoehe - bezug          # GH über Bezugspunkt
        abstand = abstand_zu_grenze(ring, grenze)
        wand_h = dachmodul.wandhoehen(d, hoehe, dachhoehen["dachaufbau_m"],
                                      waende=len(ring), rechteck=not k.get("grundriss"))
        # Gelaende je Wand (§ 6 Abs. 4 Saetze 4 und 5): die Wand ist ueber
        # ihrem Gelaende um (Basis - Mittel ihrer Ecken) hoeher.
        for i_w, w in enumerate(wand_h):
            z_g = round(wand_gelaende_zuschlag(hb, i_w), 2)
            w["gelaende_zuschlag_m"] = z_g
            if z_g:
                w["wandhoehe_m"] = round(w["wandhoehe_m"] + z_g, 2)
                w["h_m"] = round(w["h_m"] + z_g, 2)
                w["grundlage"] += "; Gelände: mittlere Wandhöhe nach § 6 Abs. 4 Sätze 4 und 5"
        # Die strengste Wand. Sie steht in der Zusammenfassung; die Tiefe je
        # Wand steht an jeder Fläche.
        erforderlich = max(regelwerk["abstandsflaeche_faktor"] * w["h_m"] for w in wand_h)
        erforderlich = max(erforderlich, regelwerk["abstandsflaeche_min_m"])
        andere = [grundriss_ring(o) for o in variante["baukoerper"] if o is not k]
        flaechen = abstandsflaechen(ring, hoehe, regelwerk["abstandsflaeche_faktor"],
                                    regelwerk["abstandsflaeche_min_m"], andere, wand_h)
        for f in flaechen:
            f["auf_grundstueck"] = polygon_in_polygon(f["polygon"], grenze)
            f["koerper"] = k["id"]
        erforderlich_streng = erforderlich
        if satz5["gilt"]:
            # Mit der Annahme gerechnet; die strenge Flaeche reist je Wand mit,
            # weil die Bauvoranfrage nur sie annimmt.
            streng = {f["wand"]: f for f in flaechen}
            flaechen = abstandsflaechen(ring, hoehe, 0.0, satz5["tiefe_m"], andere, wand_h)
            for f in flaechen:
                f["auf_grundstueck"] = polygon_in_polygon(f["polygon"], grenze)
                f["koerper"] = k["id"]
                f["tiefe_streng_m"] = streng[f["wand"]]["tiefe_m"]
                f["auf_grundstueck_streng"] = streng[f["wand"]]["auf_grundstueck"]
                f["grundlage_tiefe"] = "Ihre Annahme: § 6 Abs. 5 Satz 5 BauO NRW"
            erforderlich = satz5["tiefe_m"]
        ausserhalb = [p for p in ring if not punkt_in_polygon(p, grenze)]
        ausserhalb_bf = [p for p in ring if not punkt_in_polygon(p, baufenster)] if baufenster else []

        roh.append({"grundflaeche": grundflaeche,
                    "geschossflaeche": grundflaeche * geschosse,
                    "volumen": grundflaeche * hoehe})
        koerper_ergebnis.append({
            "id": k["id"],
            "grundflaeche_m2": round(grundflaeche, 1),
            "geschosse": geschosse,
            "geschosshoehe_m": gh_geschoss,
            "hoehe_m": round(hoehe, 2),
            "gebaeudehoehe_ueber_bezug_m": round(gebaeudehoehe, 2),
            "geschossflaeche_m2": round(grundflaeche * geschosse, 1),
            "bgf_m2": round(grundflaeche * geschosse * regelwerk["bgf_je_geschossflaeche"], 1),
            "volumen_m3": round(grundflaeche * hoehe, 1),
            "gelaende_m_nhn": round(gelaende, 2),
            "hoehenbezug": {k_: (round(v_, 2) if isinstance(v_, float) else
                                 [round(x_, 2) for x_ in v_] if isinstance(v_, list) else v_)
                            for k_, v_ in hb.items()},
            # Hiess schon immer "firsthoehe", war aber die Traufhoehe. Beim
            # Flachdach dasselbe, bei jedem geneigten Dach nicht.
            "traufhoehe_m_nhn": round(gelaende + dachhoehen["traufhoehe_m"], 2),
            "firsthoehe_m_nhn": round(gelaende + dachhoehen["firsthoehe_m"], 2),
            "dach": {**d, **dachhoehen, **dachsumme, "teile": dachteile},
            "solarpflicht": solar,
            "huelle": huelle_k,
            "gelaende_gefaelle": gefaelle,
            "abstand_grenze_m": round(abstand, 2),
            "abstandsflaeche_erforderlich_m": round(erforderlich, 2),
            "abstandsflaeche_erforderlich_streng_m": round(erforderlich_streng, 2),
            "abstandsflaechen": flaechen,
            "abstandsflaeche_nicht_gerechnet": list(dachmodul.DACHZUSCHLAG_NICHT_GERECHNET),
            "raster": rasterpruefung(k, raster_mm),
            "ring_lokal": [[round(v, 2) for v in p] for p in ring],
            # Wohin jede Fassade schaut, vom geografischen Nord (Wunsch des
            # Gründers 06.11.2026); die Fläche bis zur Traufe, ohne Giebel.
            "fassaden": [dict(f, flaeche_bis_traufe_m2=round(f["laenge_m"] * dachhoehen["traufhoehe_m"], 2))
                         for f in AR.fassaden(ring, AR.fuer_kontext(kontext)["konvergenz_grad"])],
            "massketten": massketten(ring),
            "koten": koten(round(gelaende + dachhoehen["traufhoehe_m"], 2),
                           round(gelaende + dachhoehen["firsthoehe_m"], 2)),
        })
        alle_flaechen.extend(flaechen)
        if ausserhalb:
            befunde.append({"art": "rot", "koerper": k["id"], "regel": "Grundstücksgrenze",
                            "text": f"{len(ausserhalb)} Grundriss-Ecke(n) außerhalb der Grundstücksgrenze"})
        if ausserhalb_bf and not ausserhalb:
            befunde.append({"art": "rot", "koerper": k["id"], "regel": "Baugrenze",
                            "text": f"{len(ausserhalb_bf)} Grundriss-Ecke(n) außerhalb des Baufensters"})
        draussen = [f for f in flaechen if not f["auf_grundstueck"]]
        nur_mit_annahme = [f for f in flaechen
                           if f["auf_grundstueck"] and f.get("auf_grundstueck_streng") is False]
        if not ausserhalb and not draussen and nur_mit_annahme:
            waende_a = ", ".join(str(f["wand"]) for f in nur_mit_annahme)
            tiefen_a = ", ".join(f"{f['tiefe_streng_m']:.2f}" for f in nur_mit_annahme)
            befunde.append({"art": "gelb", "koerper": k["id"], "regel": "Abstandsfläche",
                            "text": f"Abstandsfläche von Wand {waende_a} liegt nur mit Ihrer "
                                    f"Annahme (§ 6 Abs. 5 Satz 5) auf dem Grundstück; streng "
                                    f"(Tiefe {tiefen_a} m) ragt sie hinaus"})
        if not ausserhalb and draussen:
            wandliste = ", ".join(str(f["wand"]) for f in draussen)
            fak = regelwerk["abstandsflaeche_faktor"]
            tiefen = (af_tiefe_text(draussen[0], fak) if len(draussen) == 1 else
                      " · ".join(f"Wand {f['wand']}: {af_tiefe_text(f, fak)}" for f in draussen))
            befunde.append({"art": "rot", "koerper": k["id"], "regel": "Abstandsfläche",
                            "text": f"Abstandsfläche von Wand {wandliste} liegt nicht "
                                    f"vollständig auf dem Grundstück ({tiefen})"})
        if regelwerk.get("vollgeschosse_max") and geschosse > regelwerk["vollgeschosse_max"]:
            befunde.append({"art": "rot", "koerper": k["id"], "regel": "Vollgeschosse",
                            "text": f"{geschosse} Geschosse, zulässig {regelwerk['vollgeschosse_max']}"})
        if regelwerk.get("gh_max_m") and gebaeudehoehe > regelwerk["gh_max_m"] + 1e-9:
            befunde.append({"art": "rot", "koerper": k["id"], "regel": "Gebäudehöhe",
                            "text": f"GH {gebaeudehoehe:.2f} m über Bezugspunkt, "
                                    f"{_rahmen_text(regelwerk, 'gh_max_m')} von {regelwerk['gh_max_m']} m"})

    ueberlappend = [(i, j) for i in range(len(ringe)) for j in range(i + 1, len(ringe))
                    if rechtecke_ueberlappen(ringe[i][1], ringe[j][1])]
    flaechenmethode = "Einzelflächen (keine Überschneidung)"
    if ueberlappend:
        gruppe = {i: i for i in range(len(ringe))}
        for i, j in ueberlappend:
            alt_g, neu_g = gruppe[j], gruppe[i]
            for schluessel, wert in gruppe.items():
                if wert == alt_g:
                    gruppe[schluessel] = neu_g
        for g in set(gruppe.values()):
            mitglieder = [i for i, wert in gruppe.items() if wert == g]
            if len(mitglieder) < 2:
                continue
            geschosse_gruppe = {koerper_ergebnis[i]["geschosse"] for i in mitglieder}
            namen = ", ".join(ringe[i][0] for i in mitglieder)
            if len(geschosse_gruppe) > 1:
                befunde.append({"art": "rot", "koerper": namen, "regel": "Geometrie",
                                "text": "überlappende Baukörper mit unterschiedlicher Geschosszahl — "
                                        "Geschossfläche nicht eindeutig bestimmbar"})
            else:
                befunde.append({"art": "gelb", "koerper": namen, "regel": "Geometrie",
                                "text": "Baukörper überlappen — Grundfläche vereinigt gerechnet, "
                                        "nicht summiert"})
        flaechenmethode = "vereinigt (Streifenintegration, 5 cm)"

    for i in range(len(alle_flaechen)):
        for j in range(i + 1, len(alle_flaechen)):
            f1, f2 = alle_flaechen[i], alle_flaechen[j]
            if f1["koerper"] == f2["koerper"] and abs(f1["wand"] - f2["wand"]) <= 1:
                continue                      # anstoßende Wände desselben Körpers
            if not rechtecke_ueberlappen(f1["polygon"], f2["polygon"]):
                continue
            ring_von = dict(ringe)
            ein_gebaeude = (f1["koerper"] == f2["koerper"]
                            or rechtecke_ueberlappen(ring_von[f1["koerper"]], ring_von[f2["koerper"]]))
            if ein_gebaeude:
                # Einspringende Ecke eines Baukörpers: hier überdecken sich die
                # Abstandsflächen zwangsläufig. Ob das zulässig ist, hängt vom
                # Winkel und von Ausnahmen ab — das entscheidet kein Skript.
                befunde.append({"art": "gelb", "koerper": f"{f1['koerper']}/{f2['koerper']}",
                                "regel": "Abstandsfläche",
                                "text": f"Abstandsflächen überdecken sich an einer einspringenden Ecke "
                                        f"(Wand {f1['wand']} und {f2['wand']}) — im Einzelfall gegen "
                                        f"§ 6 Abs. 3 BauO NRW zu prüfen"})
            else:
                befunde.append({"art": "rot", "koerper": f"{f1['koerper']}/{f2['koerper']}",
                                "regel": "Abstandsfläche",
                                "text": f"Abstandsflächen zweier getrennter Baukörper überdecken sich "
                                        f"(Wand {f1['wand']} und {f2['wand']}) — nach § 6 Abs. 3 "
                                        f"BauO NRW unzulässig"})

    if ueberlappend:
        grundflaeche_gesamt = union_flaeche([r for _, r in ringe])
        geschossflaeche_gesamt = sum(
            union_flaeche([r for (nid, r), ke in zip(ringe, koerper_ergebnis) if ke["geschosse"] >= stufe])
            for stufe in range(1, max((ke["geschosse"] for ke in koerper_ergebnis), default=0) + 1))
    else:
        grundflaeche_gesamt = sum(r["grundflaeche"] for r in roh)
        geschossflaeche_gesamt = sum(r["geschossflaeche"] for r in roh)
    anrechenbar = regelwerk.get("anrechenbar_summe_m2", 0.0)
    geschossflaeche = geschossflaeche_gesamt
    bgf = geschossflaeche * regelwerk["bgf_je_geschossflaeche"]
    volumen = sum(r["volumen"] for r in roh)
    # Bestand auf dem Flurstueck (#130). GRZ, GRZ II und GFZ zaehlen ihn nach
    # der Lesart mit; Grundflaeche, Geschossflaeche und BGF des Entwurfs
    # bleiben, was sie sind — an ihnen haengen Kosten und Erloes.
    umgang = variante.get("bestand_umgang")
    bf = bestand_flaechen(kontext, float(regelwerk["geschosshoehe_m"]),
                          (regelwerk.get("herkunft") or {}).get("geschosshoehe_m"))
    lesart = bestand_lesart(umgang, bf)
    gr_mit = (union_flaeche([r for _, r in ringe] + bf["ringe"])
              if bf.get("bebaut") and bf["ringe"] else grundflaeche_gesamt)
    gf_mit = geschossflaeche + (bf.get("geschossflaeche_m2") or 0.0)
    gr_rech, gf_rech = (gr_mit, gf_mit) if lesart == "mit" else (grundflaeche_gesamt, geschossflaeche)
    grz = gr_rech / grundstueck_m2 if grundstueck_m2 else 0.0
    grz_ii = (gr_rech + anrechenbar) / grundstueck_m2 if grundstueck_m2 else 0.0
    gfz = gf_rech / grundstueck_m2 if grundstueck_m2 else 0.0
    bestand_kz = _bestand_kennzahl(umgang, lesart, bf, grundflaeche_gesamt, geschossflaeche,
                                   gr_mit, gf_mit, grundstueck_m2)
    befunde.extend(_bestand_befunde(bestand_kz, bf, ringe, umgang))
    hoehe_max = max((k["hoehe_m"] for k in koerper_ergebnis), default=0.0)
    # Der Vergleich mit der Umgebung braucht die FIRSThoehe: die LoD2-Werte,
    # gegen die geprueft wird, sind Firsthoehen (measuredHeight, an fast allen
    # Gebaeuden eines Pilotgrundstuecks deckungsgleich mit First minus Gelaende).
    # Solange jeder Baukoerper ein Quader war, fiel das nicht auf; mit einem
    # geneigten Dach verglich das Werkzeug Traufe gegen First und liess den
    # Entwurf hoeher erscheinen, als er ist.
    first_max = max((k["firsthoehe_m_nhn"] - k["gelaende_m_nhn"]
                     for k in koerper_ergebnis), default=0.0)
    gh_max = max((k["gebaeudehoehe_ueber_bezug_m"] for k in koerper_ergebnis), default=0.0)

    if regelwerk["grz_max"] is None:
        befunde.append({"art": "gelb", "koerper": None, "regel": "GRZ",
                        "text": "GRZ im § 34 nicht geprüft — die überbaubare Dichte der näheren Umgebung "
                                "lässt sich ohne Nachbar-Flurstücke nicht als Rahmen bestimmen"})
    elif grz > regelwerk["grz_max"] + 1e-9:
        befunde.append({"art": "rot", "koerper": None, "regel": "GRZ",
                        "text": f"GRZ {grz:.3f} {_rahmen_text(regelwerk, 'grz_max')} von {regelwerk['grz_max']}"})
    # Die Grenze rechnet recht.lade; ein von Hand gebautes Regelwerk bekommt
    # sie aus derselben Funktion — es gibt nur eine.
    grz_ii_g = regelwerk.get("grz_ii_grenze") or recht.grz_ii_grenze(
        regelwerk.get("grz_max"), regelwerk.get("grz_ii_max"),
        (regelwerk.get("herkunft") or {}).get("grz_ii_max"))
    if grz_ii > grz_ii_g["wert"] + 1e-9:
        befunde.append({"art": "rot", "koerper": None, "regel": "GRZ II",
                        "text": f"GRZ II {grz_ii:.3f} über {grz_ii_g['wert']} — {grz_ii_g['herleitung']} "
                                f"(mit {anrechenbar:.0f} m² anrechenbaren Flächen)"})
    if not grz_ii_g["vollstaendig"]:
        befunde.append({"art": "gelb", "koerper": None, "regel": "GRZ II",
                        "text": f"GRZ II nur gegen {grz_ii_g['wert']} geprüft — {grz_ii_g['herleitung']}"})
    bf_fassung = (regelwerk.get("baunvo_fassung") or {}).get("befund")
    if bf_fassung:
        befunde.append({"art": "gelb", "koerper": None, "regel": "BauNVO-Fassung",
                        "text": bf_fassung})
    if anrechenbar == 0:
        befunde.append({"art": "gelb", "koerper": None, "regel": "GRZ II",
                        "text": "keine anrechenbaren Flächen erfasst — Stellplätze, Zufahrten und "
                                "Nebenanlagen fehlen in der GRZ II"})
    if regelwerk["gfz_max"] is None:
        befunde.append({"art": "gelb", "koerper": None, "regel": "GFZ",
                        "text": "GFZ im § 34 nicht geprüft — siehe Hinweis zur GRZ"})
    elif regelwerk["gfz_max"] is not None and gfz > regelwerk["gfz_max"] + 1e-9:
        befunde.append({"art": "rot", "koerper": None, "regel": "GFZ",
                        "text": f"GFZ {gfz:.3f} {_rahmen_text(regelwerk, 'gfz_max')} von {regelwerk['gfz_max']}"})

    unrund = [k["id"] for k in koerper_ergebnis
              if k["raster"].get("geprueft") and max(k["raster"]["rest_breite_mm"],
                                                     k["raster"]["rest_tiefe_mm"]) > 1]
    if unrund:
        befunde.append({"art": "gelb", "koerper": ", ".join(unrund), "regel": "Systemraster",
                        "text": f"Maße gehen im {raster_mm:.0f}-mm-Raster nicht auf — beim Füllen mit "
                                f"gerasterten Bauteilen bleibt ein Rest"})

    # § 34: Der Rahmen wird vom Höchstwert der Umgebung gesetzt — ein einzelner
    # Ausreißer weitet ihn also. Deshalb zusätzlich der Vergleich mit dem
    # typischen Maß: darüber ist das Einfügen zu begründen, nicht bloß zu behaupten.
    u = regelwerk.get("umgebung") or {}
    if regelwerk.get("rechtsfall", "").endswith("34"):
        if u.get("grz_median") and grz > u["grz_median"] + 1e-9:
            befunde.append({"art": "gelb", "koerper": None, "regel": "GRZ",
                            "text": f"GRZ {grz:.3f} über dem typischen Maß der näheren Umgebung "
                                    f"(Median {u['grz_median']}); der Rahmen reicht bis "
                                    f"{u.get('grz_rahmen')} (höchster Einzelwert "
                                    f"{u.get('grz_max')}) — das Einfügen ist zu begründen"})
        if u.get("gfz_median") and gfz > u["gfz_median"] + 1e-9:
            befunde.append({"art": "gelb", "koerper": None, "regel": "GFZ",
                            "text": f"GFZ {gfz:.3f} über dem typischen Maß der näheren Umgebung "
                                    f"(Median {u['gfz_median']}); der Rahmen reicht bis "
                                    f"{u.get('gfz_rahmen')} (höchster Einzelwert "
                                    f"{u.get('gfz_max')})"})

    st = kontext.get("statistik", {})
    kontext_max = st.get("hoehe_max_praegend_m") or st.get("hoehe_max_m")
    if kontext_max and first_max > kontext_max:
        zusatz = (f" (prägende Bebauung ab {st['praegend_ab_m2']:.0f} m² Grundfläche)"
                  if st.get("hoehe_max_praegend_m") else "")
        womit = ("Firsthöhe" if first_max > hoehe_max + 0.005 else "Höhe")
        befunde.append({"art": "gelb", "koerper": None, "regel": "Kontext",
                        "text": f"{womit} {first_max:.1f} m überragt das höchste Gebäude der Umgebung "
                                f"({kontext_max} m){zusatz}; die Umgebungswerte sind Firsthöhen"})
    # Ab hier wird aus der stillen Annahme ein Befund. Die Schwelle ist nicht
    # normativ: ab etwa einem halben Meter faengt an, was eine Gruendung
    # merkt, und ab einem Meter ist es keine Nebensache mehr.
    for ke in koerper_ergebnis:
        gf_ = ke["gelaende_gefaelle"]
        if gf_.get("gefaelle_m") is None:
            befunde.append({"art": "gelb", "koerper": ke["id"], "regel": "Gelände",
                            "text": (f"das Gefälle unter dem Baukörper ist nicht "
                                     f"bestimmbar ({gf_['warum']}) — der Körper steht auf "
                                     f"dem höchsten Geländepunkt an den Ecken")})
        elif gf_["gefaelle_m"] >= 1.0:
            befunde.append({
                "art": "gelb", "koerper": ke["id"], "regel": "Gelände",
                "text": (f"das Gelände fällt unter dem Baukörper um "
                         f"{gf_['gefaelle_m']:.2f} m ({gf_['tiefster_m_nhn']:.2f} bis "
                         f"{gf_['hoechster_m_nhn']:.2f} m NHN). Der Körper steht auf dem "
                         f"höchsten Geländepunkt an den Ecken, die Wandhöhen sind je Wand "
                         f"gemittelt (§ 6 Abs. 4 Sätze 4 und 5). Einschnitt, Aufschüttung, "
                         f"Sockelgeschoss und Erdmassen sind nicht enthalten; an der "
                         f"Talseite steht er auf einem Sockel, an der Bergseite nicht")})
        elif gf_["gefaelle_m"] >= 0.5:
            befunde.append({
                "art": "hinweis", "koerper": ke["id"], "regel": "Gelände",
                "text": (f"das Gelände fällt unter dem Baukörper um "
                         f"{gf_['gefaelle_m']:.2f} m — der Körper steht auf dem höchsten "
                         f"Geländepunkt an den Ecken")})

    for ke in koerper_ergebnis:
        s_ = ke["solarpflicht"]
        if not s_["reicht"]:
            befunde.append({
                "art": "gelb", "koerper": ke["id"], "regel": "Solarpflicht",
                "text": (f"die nicht nach Norden gerichtete Dachfläche "
                         f"({s_['nicht_nord_m2']:.0f} m²) reicht rechnerisch nicht "
                         f"für die Pflichtbelegung von 30 % der Bruttodachfläche "
                         f"({s_['pflicht_modulflaeche_m2']:.0f} m², geneigt gemessen) — "
                         f"Vorprüfung mit Vorbehalt, keine Feststellung; "
                         f"über Ausnahmen nach § 5 SAN-VO entscheidet ein Mensch")})
        elif s_.get("spanne"):
            befunde.append({
                "art": "hinweis", "koerper": ke["id"], "regel": "Solarpflicht",
                "text": (f"rechnerisch erfüllbar — Pflichtbelegung "
                         f"{s_['spanne']['pflicht_modulflaeche_m2'][0]:.0f} bis "
                         f"{s_['spanne']['pflicht_modulflaeche_m2'][1]:.0f} m² "
                         f"je nach Dachüberstand (0 bis 0,75 m angenommen, nicht "
                         f"gesetzt); beurteilt wurde das obere Ende")})
        if s_.get("nordsektor_strittig"):
            befunde.append({"art": "gelb", "koerper": ke["id"],
                            "regel": "Solarpflicht",
                            "text": s_["nordsektor_strittig"]})

    # § 42a Abs. 1 Satz 3 BauO NRW: Festlegungen durch oertliche Bauvorschrift
    # oder Bebauungsplan sind massgeblich. Sie koennen mehr verlangen — und das
    # Werkzeug kennt sie nicht. Bis zum 24.10.2026 sagte es das nicht (#123).
    # „immer“: dieser Hinweis kommt bei jeder Variante — daran hängt, dass
    # die Ampel nicht grün werden kann (#205 d, Lesart 1, Chat 01 22.11.2026).
    befunde.append({"art": "hinweis", "koerper": None, "regel": "Solarpflicht",
                    "text": SOLAR_ORTSRECHT, "immer": True})
    if not baufenster:
        befunde.append({"art": "gelb", "koerper": None, "regel": "Baugrenze",
                        "text": "kein Baufenster hinterlegt — geprüft wurde nur gegen die Flurstücksgrenze"})

    # Gebäudeklasse: die Größe, an der die Machbarkeit an die Systemauswahl
    # übergibt (Zulassung je Bausystem, DR-0015 15.2).
    hoehe_okff = max((_okff(k) for k in variante["baukoerper"]), default=0.0)
    gk = gebaeudeklasse(hoehe_okff, variante.get("nutzungseinheit_max_m2"))
    if any(okff_ueber_gelaende(k, _gh(k), hbs[k["id"]])[1] for k in variante["baukoerper"]):
        gk["vorbehalt"] += ("; Dachgeschoss als Aufenthaltsraum möglich angenommen (Dachaufbau "
                            "ab 2,20 m, § 46 Abs. 1 BauO NRW) — die Höhe misst ab seinem Fußboden")

    # Erschließung: gesetzt, nicht hergeleitet. Geprüft wird nur die Lage.
    erschliessung_ergebnis = []
    ersch_grundflaeche = 0.0
    ersch_geschossflaeche = 0.0
    ring_je_koerper = dict(ringe)
    for e in (erschliessung or []):
        traeger = None
        for ke in koerper_ergebnis:
            if polygon_in_polygon(e["ring_lokal"], ring_je_koerper[ke["id"]]):
                traeger = ke
                break
        a = flaeche(e["ring_lokal"])
        ersch_grundflaeche += a
        if traeger is None:
            befunde.append({"art": "gelb", "koerper": None, "regel": "Erschließung",
                            "text": f"{e['id']} ({e['art']}) liegt nicht vollständig in einem "
                                    f"Baukörper — Fläche nicht zugeordnet"})
        else:
            ersch_geschossflaeche += a * traeger["geschosse"]
        erschliessung_ergebnis.append({
            "id": e["id"], "art": e["art"], "begruendung": e.get("begruendung", ""),
            "flaeche_m2": round(a, 1),
            "koerper": traeger["id"] if traeger else None,
            "geschosse": traeger["geschosse"] if traeger else None,
            "geschossflaeche_m2": round(a * traeger["geschosse"], 1) if traeger else None,
            "ring_lokal": e["ring_lokal"],
        })
    if not erschliessung_ergebnis and any(ke["geschosse"] >= 2 for ke in koerper_ergebnis):
        befunde.append({"art": "gelb", "koerper": None, "regel": "Erschließung",
                        "text": "keine Erschließung hinterlegt — Treppenhaus und Schachtzonen "
                                "fehlen in der Flächenrechnung; die nutzbare Fläche ist damit "
                                "zu hoch angesetzt (DR-0015 15.2: gesetzt, nicht hergeleitet)"})

    return {
        "name": variante["name"],
        "baukoerper": koerper_ergebnis,
        "erschliessung": erschliessung_ergebnis,
        "kennzahlen": {
            "grundstueck_m2": grundstueck_m2,
            "grundflaeche_m2": r2(grundflaeche_gesamt, 1),
            "grz": r2(grz, 3),
            "grz_ii": r2(grz_ii, 3),
            "grz_ii_grenze": grz_ii_g,
            "bestand": bestand_kz,
            "anrechenbare_flaechen_m2": anrechenbar,
            "geschossflaeche_m2": r2(geschossflaeche, 1),
            "gfz": r2(gfz, 3),
            "bgf_m2": r2(bgf, 1),
            "brutto_rauminhalt_m3": r2(volumen, 1),
            "hoehe_max_m": r2(hoehe_max, 2),
            "firsthoehe_max_m": r2(first_max, 2),
            "gelaende_gefaelle_max_m": (
                max((k["gelaende_gefaelle"]["gefaelle_m"] for k in koerper_ergebnis
                     if k["gelaende_gefaelle"].get("gefaelle_m") is not None),
                    default=None)),
            # Summiert, nicht gemittelt: A/V der Gesamtanlage ist die Summe
            # der Huellflaechen durch die Summe der Volumina. Ein Mittel der
            # Einzelwerte waere eine andere Zahl und keine sinnvolle.
            "huellflaeche_m2": r2(sum(k["huelle"]["huellflaeche_m2"]
                                      for k in koerper_ergebnis), 1),
            "umbautes_volumen_m3": r2(sum(k["huelle"]["volumen_m3"]
                                          for k in koerper_ergebnis), 1),
            "a_v_je_m": (r2(sum(k["huelle"]["huellflaeche_m2"] for k in koerper_ergebnis)
                            / sum(k["huelle"]["volumen_m3"] for k in koerper_ergebnis), 4)
                         if sum(k["huelle"]["volumen_m3"] for k in koerper_ergebnis) > 0
                         else None),
            "dachflaeche_brutto_geneigt_m2": r2(sum(
                k["dach"]["brutto_geneigt_m2"] for k in koerper_ergebnis), 1),
            "dachflaeche_brutto_projiziert_m2": r2(sum(
                k["dach"]["brutto_projiziert_m2"] for k in koerper_ergebnis), 1),
            "gebaeudehoehe_max_m": r2(gh_max, 2),
            "kontext_hoehe_median_m": st.get("hoehe_median_praegend_m") or st.get("hoehe_median_m"),
            "kontext_hoehe_max_m": kontext_max,
            "hoehe_zu_kontext": (round(hoehe_max / (st.get("hoehe_median_praegend_m")
                                 or st["hoehe_median_m"]), 2) if st.get("hoehe_median_m") else None),
            "hoehe_okff_m": r2(hoehe_okff, 2),
            "gebaeudeklasse": gk["klasse"],
            "gebaeudeklasse_herkunft": gk["herkunft"],
            "gebaeudeklasse_besser_moeglich": gk["besser_moeglich"],
            "gebaeudeklasse_vorbehalt": gk["vorbehalt"],
            "erschliessungsflaeche_m2": r2(ersch_grundflaeche, 1),
            "erschliessung_geschossflaeche_m2": r2(ersch_geschossflaeche, 1),
            "erschliessung_anteil_gf": (r2(ersch_geschossflaeche / geschossflaeche, 3)
                                        if geschossflaeche else None),
            "flaechenmethode": flaechenmethode,
        },
        "befunde": befunde,
        "ampel": ampel_aus(befunde),
    }


def rechne(studie: dict, kontext: dict, regelwerk: dict, raster_mm: float = 125.0,
           erschliessung: list[dict] | None = None) -> dict:
    ergebnisse = [rechne_variante(v, kontext, regelwerk, raster_mm, erschliessung)
                  for v in studie["varianten"]]
    return {
        "format": "firn-kubatur-kennzahlen",
        "version": VERSION,
        "datenklasse": "K1",
        "gerechnet_am": date.today().isoformat(),
        "gerechnet_von": f"kennzahlen.py {VERSION}",
        "kontext": studie.get("kontext", {}),
        "regelwerk": regelwerk,
        "systemraster_mm": raster_mm,
        "nordrichtung": AR.fuer_kontext(kontext),
        "varianten": ergebnisse,
    }


# --------------------------------------------------------------------------
FELDER_PRUEFUNG = ["grundflaeche_m2", "grz", "grz_ii", "geschossflaeche_m2", "gfz",
                   "bgf_m2", "brutto_rauminhalt_m3", "hoehe_max_m", "gebaeudehoehe_max_m",
                   "hoehe_okff_m", "erschliessung_geschossflaeche_m2"]
# Nicht jede Kennzahl ist eine Zahl: die Gebäudeklasse muss zeichengleich sein.
FELDER_TEXT_PRUEFUNG = ["gebaeudeklasse"]


def pruefe(studie: dict, ergebnis: dict, toleranz: float) -> list[str]:
    abweichungen = []
    for variante, gerechnet in zip(studie["varianten"], ergebnis["varianten"]):
        vorschau = variante.get("kennzahlen_vorschau")
        if not vorschau:
            abweichungen.append(f"Variante {variante['name']}: keine Vorschau enthalten, nichts zu vergleichen")
            continue
        for feld in FELDER_PRUEFUNG:
            if feld not in vorschau or vorschau[feld] is None:
                continue
            a, b = float(vorschau[feld]), float(gerechnet["kennzahlen"][feld])
            if abs(a - b) > max(toleranz * max(abs(b), 1.0), 0.05):
                abweichungen.append(f"Variante {variante['name']}, {feld}: Vorschau {a} vs. gerechnet {b}")
        for feld in FELDER_TEXT_PRUEFUNG:
            if not vorschau.get(feld):
                continue
            if str(vorschau[feld]) != str(gerechnet["kennzahlen"][feld]):
                abweichungen.append(f"Variante {variante['name']}, {feld}: Vorschau "
                                    f"{vorschau[feld]!r} vs. gerechnet "
                                    f"{gerechnet['kennzahlen'][feld]!r}")
    return abweichungen


# --------------------------------------------------------------------------
def berechne(studie: dict, kontext: dict, recht_datei: str | None = None,
             erschliessung: list[dict] | None = None, raster_mm: float = 125.0) -> dict:
    """Der eine Einstieg (Rechenkern, Gründer 13.12.2026): Studie rein, alle
    Zahlen raus — Kennzahlen, Befunde, Ampel, Maßketten, Koten. Generator und
    KI-Chat rufen nur diese Funktion; die Kommandozeile unten auch. Ohne
    Dateien schreiben, ohne git: der Fassungsstempel gehört zum Artefakt,
    nicht zur Rechnung."""
    if studie.get("format") != FORMAT:
        raise ValueError(f"Unerwartetes Format: {studie.get('format')!r}, erwartet {FORMAT!r}")
    regelwerk = recht.lade(recht_datei or studie.get("recht", {}).get("datei"), kontext, studie.get("regeln"))
    raster = float(studie.get("systemraster_mm", raster_mm))
    return rechne(studie, kontext, regelwerk, raster, erschliessung or studie.get("erschliessung") or None)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("studie", help="kubatur.json aus der Oberflaeche (oder von Hand)")
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--recht", help="planungsrecht.yaml / .json (siehe recht.py --vorlage)")
    p.add_argument("--output", default="kennzahlen.json")
    p.add_argument("--pruefe", action="store_true", help="Vorschau des Browsers gegen die Rechnung stellen")
    p.add_argument("--toleranz", type=float, default=0.005)
    p.add_argument("--raster-mm", type=float, default=125.0,
                   help="Systemraster des Bausystems in mm (Standard 125, Pilotsystem)")
    p.add_argument("--erschliessung", metavar="DATEI",
                   help="Kerne, Treppenhaeuser, Schachtzonen (GeoJSON in EPSG:25832 "
                        "oder JSON mit ring_lokal) — gesetzt, nicht hergeleitet")
    args = p.parse_args(argv)

    studie = json.loads(Path(args.studie).read_text())
    kontext_pfad = Path(args.kontext)
    kontext = json.loads(kontext_pfad.read_text())

    if studie.get("format") != FORMAT:
        raise SystemExit(f"Unerwartetes Format: {studie.get('format')!r}, erwartet {FORMAT!r}")
    erwartet = studie.get("kontext", {}).get("sha256")
    tatsaechlich = sha256(kontext_pfad)
    if erwartet and erwartet != tatsaechlich:
        raise SystemExit(
            "Kontext passt nicht zur Studie.\n"
            f"  in der Studie vermerkt: {erwartet}\n"
            f"  tatsaechlich          : {tatsaechlich}\n"
            "Die Studie wurde gegen einen anderen Kontext gezeichnet."
        )
    studie.setdefault("kontext", {})["sha256"] = tatsaechlich

    rechtsdatei = args.recht or studie.get("recht", {}).get("datei")
    regelwerk = recht.lade(rechtsdatei, kontext, studie.get("regeln"))
    if rechtsdatei:
        erwartet_r = studie.get("recht", {}).get("sha256")
        if erwartet_r and erwartet_r != regelwerk["quelle"].get("sha256"):
            raise SystemExit("Rechtsrahmen hat sich geaendert, seit die Studie gezeichnet wurde "
                             "(SHA-256 weicht ab). Bitte Oberflaeche neu erzeugen.")

    raster_mm = float(studie.get("systemraster_mm", args.raster_mm))
    erschliessung = (lies_erschliessung(Path(args.erschliessung), kontext)
                     if args.erschliessung else studie.get("erschliessung") or None)
    ergebnis = rechne(studie, kontext, regelwerk, raster_mm, erschliessung)
    # #128: mit welchem Code — erst beim Schreiben, nicht in rechne(): die
    # Rechnung bleibt frei von git, das Artefakt sagt, woher es kommt.
    ergebnis["erzeugt_mit"] = fassung.erzeugt_mit()
    Path(args.output).write_text(json.dumps(ergebnis, indent=2, ensure_ascii=False) + "\n")
    print(f"{args.output} geschrieben — Rechtsfall {regelwerk['rechtsfall']}, "
          f"Quelle: {regelwerk['quelle'].get('dokument')}")
    platzhalter = [f for f, h in (regelwerk.get("herkunft") or {}).items()
                   if h.startswith("Platzhalter")]
    if platzhalter:
        print(f"  ACHTUNG: {len(platzhalter)} Wert(e) sind Platzhalter: {', '.join(platzhalter)}")
    for v in ergebnis["varianten"]:
        k = v["kennzahlen"]
        print(f"  [{v['ampel']:5}] {v['name']:<10} GRZ {k['grz']:.3f} / II {k['grz_ii']:.3f}  "
              f"GFZ {k['gfz']:.3f}  BGF {k['bgf_m2']:>8.1f} m2  GH {k['gebaeudehoehe_max_m']:>5.2f} m")
        for b in v["befunde"]:
            print(f"           - {b['art']:4} [{b.get('regel','')}] {b['text']}")

    code = 0
    if args.pruefe:
        abweichungen = pruefe(studie, ergebnis, args.toleranz)
        if abweichungen:
            print("\nPRUEFUNG FEHLGESCHLAGEN — Vorschau und Rechnung weichen ab:")
            for a in abweichungen:
                print(f"  - {a}")
            code = 1
        else:
            print("\nPruefung ok: Vorschau des Browsers deckt sich mit der Rechnung.")

    return code


if __name__ == "__main__":
    sys.exit(main())
