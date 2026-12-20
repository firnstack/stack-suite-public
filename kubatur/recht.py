#!/usr/bin/env python3
"""Planungsrechtlicher Rahmen — als Eingabe, nicht als Platzhalter im Code.

Zwei Fälle, gleichwertig behandelt:

* **§ 30** — qualifizierter Bebauungsplan. Die Festsetzungen stehen in
  `planungsrecht.yaml`; Baufenster als eigene Geometrie. Abweichung heißt
  Befreiungsantrag nach § 31 Abs. 2 BauGB.
* **§ 34** — unbeplanter Innenbereich. Maßstab ist die nähere Umgebung. Die
  Kennwerte dafür werden aus dem Kontextmodell gerechnet (LoD2-Fußabdrücke und
  -Höhen) und als *Näherung* gekennzeichnet, nicht als Festsetzung.

Jeder Wert trägt seine **Herkunft**: festgesetzt · aus Umgebung abgeleitet ·
Platzhalter. Damit ist in jedem Bericht sichtbar, was Recht ist und was
Annahme — die Verwechslung der beiden ist der häufigste Fehler in
Machbarkeitsstudien.

Rechtlicher Vorbehalt: Dieses Modul rechnet Kennzahlen, es ersetzt keine
bauordnungsrechtliche Prüfung. Die Abstandsflächenregeln sind vereinfacht
(siehe README, „Grenzen").
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import herkunft as HK
from sitecontext.belege import sha256
from sitecontext.obj import _traufe as traufe_ueber_gelaende
from sitecontext.geometrie import (flaeche, ring_ccw, schnitt_flaeche, schwerpunkt,
                                    utm32_zu_wgs84)

FORMAT = "firn-planungsrecht"
VERSION = "0.1"

# Ab wann ein Gebaeude "qualitativ voellig aus dem Rahmen" faellt (messbarer
# Teil des BVerwG-Tests). Das Dreifache ist eine Setzung: darunter ist ein
# hohes Haus, darueber ist es etwas anderes. Der Anteil bildet das Merkmal
# "singulaer" ab — was ein Viertel der Umgebung tut, ist kein Ausreisser.
AUSREISSER_FAKTOR = 3.0
AUSREISSER_ANTEIL = 0.10

# Sentinel: "kein Wert mitgegeben" ist etwas anderes als "Wert ist None".
_OHNE = object()

HERKUNFT_FEST = "festgesetzt"
HERKUNFT_UMGEBUNG = "aus der Umgebung genähert — den Rahmen setzt das Bauamt"
HERKUNFT_PLATZHALTER = "Platzhalter — noch nicht belegt"
HERKUNFT_UNPRUEFBAR = "nicht ableitbar — Nachbar-Flurstücke oder Auskunft erforderlich"
# DR-0020 Nachtrag III (25.10.2026, Backlog #140): festgesetzt heisst nur die
# abgeschriebene Festsetzung eines Bebauungsplans nach § 30 MIT Fundstelle.
# Jeder andere Wert aus der Plan-Datei ist ein Platzhalter — mit eigenem Text,
# nicht HERKUNFT_PLATZHALTER: grz_ii_grenze und abstandsflaeche_faktor
# verwerfen HERKUNFT_PLATZHALTER als Vorgabewert, eine strengere Angabe aus
# der Datei muss aber weiter wirken (DR-0032).
HERKUNFT_OHNE_FUNDSTELLE = "Platzhalter — aus der Plan-Datei, nicht als Festsetzung belegt"
HERKUNFT_NUTZER = "vom Nutzer gesetzt — Urheber, Datum und Begründung in der Plan-Datei"
# Fundstelle je Wert (Ziff. 3): Blatt oder Textteil und Nummer der
# Festsetzung. Plan und Datum stehen einmal unter `quelle`.
FUNDSTELLE_JE_WERT = ("ort", "nummer")
FUNDSTELLE_DATUM = ("ausgelegt_am", "satzungsbeschluss_am")

# Nur wirksam, wenn nichts anderes vorliegt. Alles hier ist als Platzhalter
# gekennzeichnet und erscheint im Bericht auch so.
# Fundstellen: stack-spec/nachweis/fundstellen.yaml —
# bauo-nrw-6-5-abstandsflaeche (Faktor und Mindestmass),
# baunvo-19-4-grz-ii (grz_ii_max). Alles andere hier ist eine Annahme
# dieser Studie und traegt bewusst keinen Paragraphen.
PLATZHALTER = {
    "grz_max": 0.4,
    # Nur die obere Kappung nach § 19 Abs. 4 Satz 2 Halbsatz 2 BauNVO. Die
    # Grenze, gegen die geprueft wird, rechnet grz_ii_grenze() aus der GRZ;
    # dieser Wert geht dort als Platzhalter gar nicht ein.
    "grz_ii_max": 0.8,
    "gfz_max": 1.2,
    "vollgeschosse_max": 3,
    "gh_max_m": 12.0,
    "abstandsflaeche_faktor": 0.4,
    "abstandsflaeche_min_m": 3.0,
    "geschosshoehe_m": 3.0,
    "bgf_je_geschossflaeche": 1.0,
}

# Dieses Modul ist aelter als DR-0020 und beschreibt die Herkunft in Prosa —
# das ist im Bericht lesbarer, taugt aber nicht als Schluessel. Die Zuordnung
# auf die vier Zustaende steht deshalb hier, an der Quelle, statt in jedem
# Modul, das sie braucht. Die Ausgabe bleibt unveraendert: sonst wechselten
# alle Hashes, die an einem Regelwerk haengen.
HERKUNFT_KANONISCH = {
    "festgesetzt": "festgesetzt",
    # Gemessen ist die Hoehe, gerechnet die Geschosszahl — aber der Schritt
    # "dieser Wert bildet den Rahmen der naeheren Umgebung" ist nach § 34 eine
    # Wertung, die die Bauaufsicht trifft. Wer sie aus Nachbargebaeuden
    # naehert, hat eine begruendete Annahme und keinen Beleg. Bis zum
    # 27.09.2026 galt sie hier als "abgeleitet" und zaehlte damit in der
    # Abdeckung als belegt.
    "aus der Umgebung genähert — den Rahmen setzt das Bauamt": "platzhalter",
    "aus der Studie übernommen": "platzhalter",
    # Die beiden Prosa-Konstanten dieses Moduls standen bis zum 18.10.2026
    # NICHT in dieser Liste — nur ihre kanonischen Namen. HERKUNFT_PLATZHALTER
    # kam ueber den Rueckfall trotzdem richtig heraus, HERKUNFT_UNPRUEFBAR
    # nicht: "nicht ableitbar" wurde zu `platzhalter` und damit im Pruefbericht
    # zu einer Annahme, wo es gar keinen Wert gibt. Der Rueckfall hat den
    # einen Fall gerettet und den anderen verdeckt.
    HERKUNFT_PLATZHALTER: "platzhalter",
    HERKUNFT_UNPRUEFBAR: "nicht_ableitbar",
    HERKUNFT_OHNE_FUNDSTELLE: "platzhalter",
    HERKUNFT_NUTZER: HK.NUTZER_GESETZT,
    "platzhalter": "platzhalter",
    "nicht_ableitbar": "nicht_ableitbar",
}


def herkunft_kanonisch(text: str | None, wert=_OHNE) -> str:
    """Prosa-Herkunft auf einen der Zustaende aus DR-0020 abbilden.

    Unbekanntes wird `platzhalter`, nicht `abgeleitet`: wer die Herkunft nicht
    zuordnen kann, hat keinen Beleg, sondern eine Annahme.

    **Die leere Herkunft haengt am Wert, nicht am Text** (DR-0020 Nachtrag II,
    Ziff. 6). Bis zum 19.10.2026 gab diese Funktion ohne Text
    `nicht_ableitbar` zurueck und `config._herkunft` `platzhalter` — beide
    ohne den Wert zu sehen, und beide konnten nicht gleichzeitig recht haben.
    Jetzt entscheidet, ob ein Wert da ist: Ein Wert ohne Herkunftsangabe ist
    eine Annahme, kein Wert ist keine Aussage.

    `wert` nicht mitzugeben ist weiter erlaubt und bedeutet "kein Wert" — das
    ist das alte Verhalten fuer Aufrufer, die nur einen Text haben.
    """
    if text:
        return HERKUNFT_KANONISCH.get(text, HK.PLATZHALTER)
    return HK.aus_wert({"wert": None if wert is _OHNE else wert})


VORLAGEN = {
    "30": """# Planungsrechtlicher Rahmen — § 30 (qualifizierter Bebauungsplan)
# Jede Zeile hier ersetzt eine Annahme im Code. Was leer bleibt, wird als
# Platzhalter gekennzeichnet und faellt im Bericht auf.
#
# FESTGESETZT heisst ein Wert nur mit Fundstelle (DR-0020 Nachtrag III):
#   grz_max:
#     wert: 0.4
#     herkunft: festgesetzt
#     fundstelle: {ort: "Textteil", nummer: "1.2"}   # Blatt/Textteil, Nr.
# dazu unter quelle: dokument und ausgelegt_am oder satzungsbeschluss_am.
# Ein blosser Wert (grz_max: 0.4) ist ein Platzhalter. Eigene Werte:
#   {wert: 0.4, herkunft: nutzer_gesetzt, urheber: ..., datum: ..., begruendung: ...}
format: firn-planungsrecht
version: "0.1"
rechtsfall: "30"

quelle:
  dokument: "Bebauungsplan Nr. ___"
  stand: "JJJJ-MM-TT"          # Stand der Unterlage, die Du vor Dir hast
  ausgelegt_am: null           # "JJJJ-MM-TT": oeffentliche Auslegung des
                               # Planentwurfs (§ 3 Abs. 2 BauGB). Bestimmt die
                               # BauNVO-Fassung (§§ 25 bis 25g BauNVO) — NICHT
                               # der Satzungsbeschluss.
  satzungsbeschluss_am: null   # "JJJJ-MM-TT" — eines der beiden Daten ist
                               # Teil der Fundstelle jeder Festsetzung
  fundstelle: "z. B. Ratsinformationssystem, Bekanntmachung der Auslegung"

art_der_nutzung: WA          # WR WA MI MU GE GI SO — seit #126 normativ:
                             # GE/GI/MK senken den Abstandsflaechenfaktor
bauweise: offen              # offen | geschlossen | abweichend

mass:
  grz_max: 0.4
  grz_ii_max: null           # Leer lassen: das Werkzeug rechnet die Grenze
                             # nach § 19 Abs. 4 Satz 2 BauNVO aus der GRZ
                             # (1,5 x GRZ, hoechstens 0,8). Nur eintragen,
                             # wenn der Bebauungsplan nach Satz 3 abweichend
                             # festsetzt. Bei aelteren Plaenen gilt die
                             # BauNVO-Fassung des Plans (#127).
  gfz_max: 1.2
  vollgeschosse_max: 3

hoehe:
  bezugspunkt_m_nhn: null    # null = aus DGM am Grundstuecksschwerpunkt (Platzhalter!)
  bezugspunkt_beschreibung: "z. B. OK Gehweg Mitte Grundstueckszufahrt, B-Plan Ziff. __"
  gh_max_m: 12.0             # Gebaeudehoehe ueber Bezugspunkt
  th_max_m: null             # Traufhoehe — v0 nicht geprueft, siehe README
  fh_max_m: null             # Firsthoehe  — v0 nicht geprueft

abstandsflaechen:
  faktor: null               # leer lassen: das Werkzeug rechnet ihn nach § 6
                             # Abs. 5 aus art_der_nutzung. Nur eintragen, wenn
                             # eine Satzung (Satz 6) ihn festlegt.
  angrenzend_gleiches_baugebiet: false   # true nur, wenn ringsum dasselbe
                             # Baugebiet festgesetzt ist (Satz 4) — sonst gilt
                             # an der Grenze die groessere Tiefe
  mindestmass_m: 3.0
  grundlage: "BauO NRW 2018 § 6"

baufenster: baufenster.geojson   # Baugrenzen als Polygon in EPSG:25832, null wenn keins

# Auf die GRZ anrechenbare Flaechen nach § 19 Abs. 4 BauNVO
anrechenbare_flaechen_m2:
  stellplaetze_und_zufahrten: 0
  nebenanlagen: 0
  tiefgarage_ausserhalb: 0

geschosshoehe_m: 3.0         # Annahme fuer die Studie, keine Festsetzung
""",
    "34": """# Planungsrechtlicher Rahmen — § 34 (unbeplanter Innenbereich)
# Maszstab ist die naehere Umgebung. Die Kennwerte rechnet recht.py aus dem
# Kontextmodell; hier stehen nur Radius und das, was du selbst weiszt.
# Im Fall § 34 gibt es keine Festsetzung (DR-0020 Nachtrag III Ziff. 4):
# eigene Werte als {wert, herkunft: nutzer_gesetzt, urheber, datum,
# begruendung}, sonst bleiben sie Platzhalter.
format: firn-planungsrecht
version: "0.1"
rechtsfall: "34"

quelle:
  dokument: "keine Satzung — § 34 BauGB"
  stand: "JJJJ-MM-TT"
  fundstelle: "Auskunft Bauamt / eigene Erhebung"

art_der_nutzung: "faktisch — aus der Umgebung zu bestimmen"
umgebung:
  radius_m: 120              # was als 'naehere Umgebung' herangezogen wird
  mindest_parzelle_m2: 100   # kleinere Flurstuecke sind Splitter, nicht praegend
  begruendung: "Blockrand beidseits der Strasse, siehe Lageplan"

mass:                        # null = aus der Umgebung ableiten
  grz_max: null
  grz_ii_max: null
  gfz_max: null
  vollgeschosse_max: null

hoehe:
  bezugspunkt_m_nhn: null
  bezugspunkt_beschreibung: "OK Gelaende Grundstuecksmitte (mangels Festsetzung)"
  gh_max_m: null             # null = hoechstes Gebaeude der naeheren Umgebung
  th_max_m: null
  fh_max_m: null

abstandsflaechen:
  faktor: null               # leer lassen: das Werkzeug rechnet ihn nach § 6 Abs. 5
  mindestmass_m: 3.0
  grundlage: "BauO NRW 2018 § 6"

baufenster: null             # faktische Bauflucht — v0 nicht automatisch ermittelt

anrechenbare_flaechen_m2:
  stellplaetze_und_zufahrten: 0
  nebenanlagen: 0
  tiefgarage_ausserhalb: 0

geschosshoehe_m: 3.0
""",
}


# --------------------------------------------------------------------------
def _yaml_ohne_kommentar(zeile: str) -> str:
    """Kommentar abschneiden — aber nicht innerhalb von Anführungszeichen."""
    quote = None
    for i, z in enumerate(zeile):
        if quote:
            if z == quote:
                quote = None
        elif z in "\"'":
            quote = z
        elif z == "#" and (i == 0 or zeile[i - 1] in " \t"):
            return zeile[:i].rstrip()
    return zeile.rstrip()


def _yaml_skalar(roh: str):
    roh = roh.strip()
    if not roh or roh in ("null", "~", "Null", "NULL"):
        return None
    if len(roh) >= 2 and roh[0] == roh[-1] and roh[0] in "\"'":
        return roh[1:-1]
    if roh in ("true", "True", "yes"):
        return True
    if roh in ("false", "False", "no"):
        return False
    try:
        return int(roh)
    except ValueError:
        pass
    try:
        return float(roh)
    except ValueError:
        pass
    return roh


def _yaml_fluss(roh: str, nr: int):
    """Einzeilige Sammlungen: {a: 1, b: 2} und [1, 2]. Auch verschachtelt."""
    stelle = 0

    def fehler(text: str):
        return SystemExit(f"Zeile {nr}: {text} — gelesen bis Spalte {stelle}: {roh!r}")

    def ueberspringen():
        nonlocal stelle
        while stelle < len(roh) and roh[stelle] in " \t":
            stelle += 1

    def wert():
        nonlocal stelle
        ueberspringen()
        if stelle >= len(roh):
            raise fehler("Wert erwartet, Zeile zu Ende")
        if roh[stelle] == "{":
            return zuordnung()
        if roh[stelle] == "[":
            return folge()
        return _yaml_skalar(rohstueck())

    def rohstueck() -> str:
        """Bis zum nächsten Trenner lesen, Anführungszeichen achtend."""
        nonlocal stelle
        anfang, quote = stelle, None
        while stelle < len(roh):
            z = roh[stelle]
            if quote:
                if z == quote:
                    quote = None
            elif z in "\"'":
                quote = z
            elif z in ",}]":
                break
            stelle += 1
        return roh[anfang:stelle].strip()

    def schluessel() -> str:
        nonlocal stelle
        anfang, quote = stelle, None
        while stelle < len(roh):
            z = roh[stelle]
            if quote:
                if z == quote:
                    quote = None
            elif z in "\"'":
                quote = z
            elif z == ":":
                break
            elif z in ",}]":
                raise fehler("Doppelpunkt fehlt in der Zuordnung")
            stelle += 1
        return roh[anfang:stelle].strip().strip("\"'")

    def zuordnung() -> dict:
        nonlocal stelle
        stelle += 1                                   # '{'
        raus = {}
        ueberspringen()
        if stelle < len(roh) and roh[stelle] == "}":
            stelle += 1
            return raus
        while True:
            ueberspringen()
            k = schluessel()
            if stelle >= len(roh) or roh[stelle] != ":":
                raise fehler("Doppelpunkt erwartet")
            stelle += 1
            raus[k] = wert()
            ueberspringen()
            if stelle < len(roh) and roh[stelle] == ",":
                stelle += 1
                continue
            if stelle < len(roh) and roh[stelle] == "}":
                stelle += 1
                return raus
            raise fehler("',' oder '}' erwartet")

    def folge() -> list:
        nonlocal stelle
        stelle += 1                                   # '['
        raus = []
        ueberspringen()
        if stelle < len(roh) and roh[stelle] == "]":
            stelle += 1
            return raus
        while True:
            raus.append(wert())
            ueberspringen()
            if stelle < len(roh) and roh[stelle] == ",":
                stelle += 1
                continue
            if stelle < len(roh) and roh[stelle] == "]":
                stelle += 1
                return raus
            raise fehler("',' oder ']' erwartet")

    ergebnis = wert()
    ueberspringen()
    if stelle != len(roh):
        raise fehler("unerwarteter Rest nach der Sammlung")
    return ergebnis


def _yaml_blockskalar(roh_zeilen: list[str], i: int, einzug: int, art: str,
                      chomp: str) -> tuple[str, int]:
    """Mehrzeiliger Wert nach `|` oder `>`. Kommentarzeichen bleiben Text."""
    koerper, j = [], i
    while j < len(roh_zeilen):
        zeile = roh_zeilen[j].rstrip("\n")
        if zeile.strip() == "":
            koerper.append("")
            j += 1
            continue
        tiefe = len(zeile) - len(zeile.lstrip(" "))
        if tiefe <= einzug:
            break
        koerper.append(zeile)
        j += 1
    while koerper and koerper[-1] == "":
        koerper.pop()
    if not koerper:
        return "", j
    rand = min(len(z) - len(z.lstrip(" ")) for z in koerper if z.strip())
    koerper = [z[rand:] if z.strip() else "" for z in koerper]
    if art == "|":
        wert = "\n".join(koerper)
    else:
        # gefaltet: Zeilen eines Absatzes werden mit Leerzeichen verbunden,
        # eine Leerzeile trennt Absaetze.
        absaetze, laufend = [], []
        for z in koerper:
            if z == "":
                absaetze.append(" ".join(laufend))
                laufend = []
            else:
                laufend.append(z)
        absaetze.append(" ".join(laufend))
        wert = "\n".join(absaetze)
    if chomp == "-":
        return wert, j
    if chomp == "+":
        return wert + "\n", j
    return wert + "\n", j


def _yaml_teilmenge(text: str):
    """YAML-Leser für die Teilmenge, die dieser Stack benutzt — ohne Zusatzpaket.

    Unterstützt: verschachtelte Zuordnungen über Einrückung, **Blocklisten**
    (auch Listen von Zuordnungen), **einzeilige Sammlungen** (`{a: 1}`, `[1, 2]`),
    Kommentare (auch am Zeilenende, mit Rücksicht auf Anführungszeichen),
    Skalare (Zahl, true/false, null/~, Text, einfach oder doppelt gequotet).

    **Nicht** unterstützt: Blockskalare (`|`, `>`), Anker, mehrere Dokumente,
    Schlüssel ohne Wert in einer Liste. Darauf läuft keine Datei dieses Stacks,
    und beim Versuch bricht der Leser mit Zeilennummer ab, statt still etwas
    Falsches zu lesen.

    Warum kein PyYAML: Der Stack soll ohne Zusatzpakete laufen. Ist PyYAML
    vorhanden, wird es bevorzugt (siehe `_lade_datei`) — dieser Leser ist der
    Rückfall, kein Ersatz. Dass beide **dasselbe** lesen, prüft der
    Regressionslauf über alle YAML-Dateien des Repos; vorher ist eine
    Rückfallimplementierung nur eine Behauptung.
    """
    import re

    _KEIN = object()
    roh_zeilen = text.splitlines()
    # (Zeilennummer, Einzug, Inhalt, fertiger Wert oder _KEIN)
    zeilen: list[list] = []
    block_marke = re.compile(r"^(?P<vor>.*?)(?P<art>[|>])(?P<chomp>[-+]?)\d*$")
    i = 0
    while i < len(roh_zeilen):
        nr = i + 1
        ohne = _yaml_ohne_kommentar(roh_zeilen[i])
        if "\t" in ohne:
            raise SystemExit(f"Zeile {nr}: Tabulator in der Einrückung — bitte Leerzeichen.")
        if not ohne.strip() or ohne.strip() in ("---", "..."):
            i += 1
            continue
        einzug = len(ohne) - len(ohne.lstrip(" "))
        inhalt = ohne.strip()

        m = block_marke.match(inhalt)
        if m and (m.group("vor").rstrip().endswith(":") or m.group("vor").strip() == "-"):
            wert, i = _yaml_blockskalar(roh_zeilen, i + 1, einzug,
                                        m.group("art"), m.group("chomp"))
            zeilen.append([nr, einzug, m.group("vor").rstrip(), wert])
            continue

        # Sammlung oder Zeichenkette, die erst in einer spaeteren Zeile schliesst.
        # Fortgesetzte Zeilen werden mit einem Leerzeichen verbunden — so faltet
        # YAML sie auch.
        while _yaml_offen(inhalt) and i + 1 < len(roh_zeilen):
            i += 1
            weiter = (roh_zeilen[i] if _yaml_in_zeichenkette(inhalt)
                      else _yaml_ohne_kommentar(roh_zeilen[i])).strip()
            if weiter:
                inhalt += " " + weiter
        if _yaml_offen(inhalt):
            raise SystemExit(f"Zeile {nr}: Klammer oder Anführungszeichen wird nicht "
                             f"geschlossen.")

        if inhalt.startswith(("|", ">")):
            raise SystemExit(f"Zeile {nr}: mehrzeiliger Wert ohne Schlüssel davor.")
        zeilen.append([nr, einzug, inhalt, _KEIN])
        i += 1

    if not zeilen:
        return {}

    def block(i: int, einzug: int):
        if zeilen[i][2].startswith("- ") or zeilen[i][2] == "-":
            return folge(i, einzug)
        if zeilen[i][3] is _KEIN and zeilen[i][2][:1] in "{[":
            return _yaml_fluss(zeilen[i][2], zeilen[i][0]), i + 1
        return zuordnung(i, einzug)

    def folge(i: int, einzug: int):
        raus: list = []
        while i < len(zeilen) and zeilen[i][1] == einzug and (
                zeilen[i][2].startswith("- ") or zeilen[i][2] == "-"):
            nr, _, inhalt, fertig = zeilen[i]
            if fertig is not _KEIN and inhalt.strip() == "-":
                raus.append(fertig)                       # "- |" mit Blockskalar
                i += 1
                continue
            rest = inhalt[1:].lstrip()
            if not rest:
                # Der Wert steht eingerückt darunter.
                if i + 1 < len(zeilen) and zeilen[i + 1][1] > einzug:
                    wert, i = block(i + 1, zeilen[i + 1][1])
                else:
                    wert, i = None, i + 1
                raus.append(wert)
                continue
            if rest[0] in "{[":
                raus.append(_yaml_fluss(rest, nr))
                i += 1
                continue
            if _teilt_schluessel(rest):
                # "- gewerk: tragwerk" — eine Zuordnung, deren erste Zeile hier
                # steht. Als eigene Zeile mit virtuellem Einzug nachreichen.
                virtuell = einzug + (len(inhalt) - len(rest))
                zeilen[i] = [nr, virtuell, rest, _KEIN]
                wert, i = zuordnung(i, virtuell)
                raus.append(wert)
                continue
            raus.append(_yaml_skalar(rest))
            i += 1
        return raus, i

    def zuordnung(i: int, einzug: int):
        raus: dict = {}
        while i < len(zeilen) and zeilen[i][1] == einzug:
            nr, _, inhalt, fertig = zeilen[i]
            if inhalt.startswith("- ") or inhalt == "-":
                break
            if not _teilt_schluessel(inhalt):
                raise SystemExit(f"Zeile {nr}: erwartet 'schluessel: wert' — "
                                 f"gefunden: {inhalt!r}")
            schluessel, _, rest = inhalt.partition(":")
            schluessel = schluessel.strip().strip("\"'")
            rest = rest.strip()
            if fertig is not _KEIN:
                raus[schluessel] = fertig                 # Blockskalar
                i += 1
                continue
            if rest:
                raus[schluessel] = (_yaml_fluss(rest, nr) if rest[0] in "{["
                                    else _yaml_skalar(rest))
                i += 1
                continue
            # Wert steht darunter: eingerückt, oder als Liste auf gleicher Höhe.
            if i + 1 < len(zeilen) and zeilen[i + 1][1] > einzug:
                raus[schluessel], i = block(i + 1, zeilen[i + 1][1])
            elif i + 1 < len(zeilen) and zeilen[i + 1][1] == einzug and (
                    zeilen[i + 1][2].startswith("- ") or zeilen[i + 1][2] == "-"):
                raus[schluessel], i = folge(i + 1, einzug)
            else:
                raus[schluessel], i = None, i + 1
        return raus, i

    wert, i = block(0, zeilen[0][1])
    if i != len(zeilen):
        nr = zeilen[i][0]
        raise SystemExit(f"Zeile {nr}: Einrückung passt zu keiner übergeordneten Ebene "
                         f"({zeilen[i][2]!r}).")
    return wert


def _yaml_offen(inhalt: str) -> bool:
    """Bleibt in dieser Zeile eine Klammer oder ein Anführungszeichen offen?

    Beides wird in YAML über Zeilenumbrüche hinweg fortgesetzt, und beides
    kommt in diesem Stack vor: Sammlungen in `kalkulation.yaml`, umbrochene
    Zeichenketten in den Agenten-Manifesten. Wer nur die Klammern prüft,
    liest die Hälfte der Dateien falsch — und merkt es nicht.
    """
    tiefe, quote = 0, None
    for z in inhalt:
        if quote:
            if z == quote:
                quote = None
        elif z in "\"'":
            quote = z
        elif z in "{[":
            tiefe += 1
        elif z in "}]":
            tiefe -= 1
    return tiefe > 0 or quote is not None


def _yaml_in_zeichenkette(inhalt: str) -> bool:
    """Endet die Zeile innerhalb einer offenen Zeichenkette? Dann ist ein
    Doppelkreuz in der Fortsetzung Text, kein Kommentar."""
    quote = None
    for z in inhalt:
        if quote:
            if z == quote:
                quote = None
        elif z in "\"'":
            quote = z
    return quote is not None


def _teilt_schluessel(inhalt: str) -> bool:
    """Steht in dieser Zeile ein 'schluessel:' außerhalb von Anführungszeichen?"""
    quote = None
    for i, z in enumerate(inhalt):
        if quote:
            if z == quote:
                quote = None
        elif z in "\"'":
            quote = z
        elif z == "{" or z == "[":
            return False
        elif z == ":" and (i + 1 == len(inhalt) or inhalt[i + 1] in " \t"):
            return True
    return False


def _lade_datei(pfad: Path) -> dict:
    text = pfad.read_text()
    if pfad.suffix.lower() in (".yaml", ".yml"):
        try:
            import yaml
        except ImportError:
            return _yaml_teilmenge(text)      # Rückfall ohne Zusatzpaket
        return yaml.safe_load(text)
    return json.loads(text)


def _geojson_ring(pfad: Path) -> list[list[float]]:
    if not pfad.exists():
        raise SystemExit(
            f"{pfad.name} fehlt — die Rechtsdatei nennt es als Baufenster.\n"
            f"  Entweder die Baugrenzen als Polygon in EPSG:25832 dort ablegen, oder in "
            f"der Rechtsdatei 'baufenster: null' setzen. Dann wird nur gegen die "
            f"Flurstuecksgrenze geprueft, und das steht als Befund im Bericht.")
    daten = json.loads(pfad.read_text())
    if daten.get("type") == "FeatureCollection":
        geom = daten["features"][0]["geometry"]
    elif daten.get("type") == "Feature":
        geom = daten["geometry"]
    else:
        geom = daten
    koordinaten = geom["coordinates"]
    while isinstance(koordinaten[0][0], list):
        koordinaten = koordinaten[0]
    ring = [[float(p[0]), float(p[1])] for p in koordinaten]
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    if abs(ring[0][0]) <= 180 and abs(ring[0][1]) <= 90:
        raise SystemExit(f"{pfad.name} liegt in WGS84 — bitte in EPSG:25832 exportieren.")
    return ring_ccw(ring)


MINDEST_PARZELLE_M2 = 100.0   # kleinere Flurstuecke sind Splitter/Wegeparzellen


def geschosse_geschaetzt(n: dict) -> int:
    """Geschosszahl eines Nachbarn aus seiner Traufhöhe / 3,0 m, mindestens 1.

    Bis zum 11.12.2026 aus `hoehe_m`, der LoD2-Höhe bis zum First: Der Dachraum
    zählte als Geschoss mit, Rahmen und GFZ der Umgebung stiegen und mit ihnen
    der tragbare Grundstückspreis (Review 30.11.2026, Fund 6, zugunsten des
    Entwurfs, DR-0032). Jetzt die Traufe wie im Netz (`obj._traufe`: tiefster
    Punkt der Dachflächen über dem eigenen Gelände); ohne Dachflächen bleibt
    nur die Gesamthöhe, beim Flachdach ist sie die Traufe.
    """
    return max(1, round(traufe_ueber_gelaende(n) / 3.0))


def umgebungskennwerte(kontext: dict, radius_m: float = 120.0,
                       mindest_parzelle_m2: float = MINDEST_PARZELLE_M2) -> dict:
    """Kennwerte der näheren Umgebung aus dem Kontextmodell.

    Das ist eine **Näherung**: ohne Nachbar-Flurstücke lässt sich keine echte
    GRZ je Grundstück rechnen. Ersatzweise die überbaute Fläche im Umkreis
    bezogen auf die Umkreisfläche — als Dichtemaß brauchbar, als
    Rechtsbegriff nicht. Höhen und Grundflächen dagegen sind echte Messwerte
    aus dem LoD2-Modell.
    """
    im_umkreis = []
    for n in kontext.get("nachbarbebauung", []):
        cx, cy = schwerpunkt(n["ring_lokal"])
        if math.hypot(cx, cy) <= radius_m:
            im_umkreis.append(n)
    if not im_umkreis:
        return {"radius_m": radius_m, "gebaeude": 0, "hinweis": "keine Nachbarbebauung im Radius"}

    schwelle = float((kontext.get("statistik") or {}).get("praegend_ab_m2") or 0)
    praegend = [n for n in im_umkreis
                if (n.get("grundflaeche_m2") or flaeche(n["ring_lokal"])) >= schwelle] or im_umkreis
    hoehen = [n["hoehe_m"] for n in praegend]
    flaechen = [n.get("grundflaeche_m2") or flaeche(n["ring_lokal"]) for n in praegend]
    geschosse = [geschosse_geschaetzt(n) for n in praegend]
    ueberbaut = sum(flaechen)
    kreis = math.pi * radius_m**2

    # Echte GRZ und GFZ je Nachbargrundstück — nur möglich, wenn die
    # Flurstücke vorliegen. Gebäude werden anteilig geschnitten, nicht über
    # den Schwerpunkt zugeordnet: ein Reihenhaus liegt auf mehreren Parzellen.
    je_grundstueck = []
    splitter = 0
    for f in kontext.get("nachbar_flurstuecke") or []:
        ring = f["ring_lokal"]
        parzelle = f.get("flaeche_m2") or flaeche(ring)
        if parzelle <= 0:
            continue
        if parzelle < mindest_parzelle_m2:
            # Ein Gebaeude, das ueber eine 2-m2-Wegeparzelle ragt, ergibt GRZ 1,0
            # und mehr. Solche Splitter sind kein Mass der naeheren Umgebung.
            splitter += 1
            continue
        ueberbaut_hier = 0.0
        geschossflaeche_hier = 0.0
        for n in im_umkreis:
            anteil = schnitt_flaeche([n["ring_lokal"]], [ring])
            if anteil <= 0.05:
                continue
            ueberbaut_hier += anteil
            geschossflaeche_hier += anteil * geschosse_geschaetzt(n)
        if ueberbaut_hier <= 0.5:
            continue                       # unbebaute Parzellen verzerren den Rahmen
        je_grundstueck.append({
            "kennung": f.get("kennung"),
            "flaeche_m2": round(parzelle, 1),
            "ueberbaut_m2": round(ueberbaut_hier, 1),
            "grz": round(ueberbaut_hier / parzelle, 3),
            "gfz": round(geschossflaeche_hier / parzelle, 3),
        })

    def median(werte):
        w = sorted(werte)
        return w[len(w) // 2] if w else None

    def quantil(werte, q):
        """Robuste obere Schranke: das q-Quantil, nicht das Maximum.

        Ein einzelnes Grundstueck praegt die naehere Umgebung nicht. Das
        Maximum bleibt als Information erhalten, den Rahmen setzt aber das
        90-%-Quantil der bebauten Nachbargrundstuecke.
        """
        w = sorted(werte)
        if not w:
            return None
        i = min(len(w) - 1, max(0, int(round(q * (len(w) - 1)))))
        return w[i]

    # Ausreisser benennen, nicht aussortieren.
    #
    # Das BVerwG (15.02.1990 — 4 C 23.86) laesst ein Gebaeude bei der Bildung
    # des Rahmens ausser Betracht, wenn es drei Dinge zugleich ist: qualitativ
    # voellig aus dem Rahmen fallend, eine singulaere Anlage in auffaelligem
    # Kontrast, und isoliert im Strassenbild. Nur das erste davon ist messbar.
    # Die beiden anderen sieht ein Mensch vor Ort — und nur er.
    #
    # Also nennt dieses Werkzeug Kandidaten und entscheidet nicht. Der Rahmen
    # steht ohnehin auf dem Quantil und nicht auf dem Maximum; ein Ausreisser
    # setzt ihn also auch dann nicht, wenn niemand ueber ihn urteilt.
    ausreisser = []
    m_hoehe = median(hoehen)
    if len(praegend) >= 5 and m_hoehe:
        kandidaten = [n for n, h in zip(praegend, hoehen)
                      if h >= AUSREISSER_FAKTOR * m_hoehe]
        if kandidaten and len(kandidaten) <= max(1, len(praegend) * AUSREISSER_ANTEIL):
            ausreisser = [
                {"hoehe_m": round(n["hoehe_m"], 1),
                 "grundflaeche_m2": round(n.get("grundflaeche_m2")
                                          or flaeche(n["ring_lokal"]), 1),
                 "vielfaches_des_medians": round(n["hoehe_m"] / m_hoehe, 1)}
                for n in sorted(kandidaten, key=lambda x: -x["hoehe_m"])]

    ergebnis = {
        "radius_m": radius_m,
        "gebaeude": len(im_umkreis),
        "ausreisser": ausreisser,
        "ausreisser_regel": (
            f"Hoehe mindestens das {AUSREISSER_FAKTOR:g}-fache des Medians der "
            f"praegenden Bebauung, und hoechstens "
            f"{AUSREISSER_ANTEIL * 100:.0f} % der praegenden Gebaeude"
            if ausreisser else ""),
        "gebaeude_praegend": len(praegend),
        "praegend_ab_m2": schwelle,
        "hoehe_median_m": round(median(hoehen), 2),
        "hoehe_rahmen_m": round(quantil(hoehen, 0.9), 2),
        "hoehe_max_m": round(max(hoehen), 2),
        "grundflaeche_median_m2": round(median(flaechen), 1),
        "grundflaeche_max_m2": round(max(flaechen), 1),
        "vollgeschosse_median_geschaetzt": median(geschosse),
        "vollgeschosse_rahmen_geschaetzt": quantil(geschosse, 0.9),
        "vollgeschosse_max_geschaetzt": max(geschosse),
        "bebauungsdichte_umkreis": round(ueberbaut / kreis, 3),
        "geschossflaechendichte_umkreis": round(
            sum(f * g for f, g in zip(flaechen, geschosse)) / kreis, 3),
        "vorbehalt": "Dichtewerte sind ein Umkreisbezug (überbaute Fläche je Kreisfläche), "
                     "keine GRZ/GFZ je Grundstück — sie taugen zur Einordnung, nicht als Höchstwert. "
                     "Geschosszahl aus Traufhöhe / 3,0 m geschätzt (Dachraum zählt nicht; ohne Dachflächen "
                     "aus der Gesamthöhe). Höhen dagegen sind Messwerte aus LoD2.",
    }

    if je_grundstueck:
        grz_werte = [g["grz"] for g in je_grundstueck]
        gfz_werte = [g["gfz"] for g in je_grundstueck]
        ergebnis.update({
            "flurstuecke_bebaut": len(je_grundstueck),
            "mindest_parzelle_m2": mindest_parzelle_m2,
            "splitterparzellen_uebergangen": splitter,
            "grz_median": median(grz_werte),
            "grz_rahmen": quantil(grz_werte, 0.9),
            "grz_max": max(grz_werte),
            "gfz_median": median(gfz_werte),
            "gfz_rahmen": quantil(gfz_werte, 0.9),
            "gfz_max": max(gfz_werte),
            "je_grundstueck": je_grundstueck,
            "vorbehalt": "GRZ und GFZ je Nachbargrundstück aus LoD2-Grundflächen und "
                         "Flurstücksgeometrie gerechnet; Gebäude anteilig geschnitten. "
                         "Geschosszahl aus Traufhöhe / 3,0 m geschätzt — das ist die größte "
                         "Unschärfe. Unbebaute Parzellen und Flurstücke unter "
                         f"{mindest_parzelle_m2:.0f} m² ({splitter} Stück) bleiben außen vor. "
                         "Als Rahmen wird das 90-%-Quantil der bebauten Nachbargrundstücke "
                         "angesetzt, nicht das Maximum — ein einzelnes Grundstück prägt die "
                         "nähere Umgebung nicht. Faktische Baugrenzen (Bauflucht) werden "
                         "nicht ermittelt.",
        })
    return ergebnis


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag baunvo-19-4-grz-ii
GRZ_II_UEBERSCHREITUNG = 0.5
GRZ_II_KAPPUNG = 0.8

# Was nach § 19 BauNVO guenstiger sein KANN. Geht nie in die Rechnung, nur in
# den Vermerk (Richtungsregel, DR-0032). Ohne Zahlen (Pruefleitlinie A5).
GRZ_II_GUENSTIGER = (
    "§ 19 Abs. 4 Satz 2 Halbsatz 3 BauNVO: weitere Überschreitungen in "
    "geringfügigem Ausmaß können zugelassen werden.",
    "§ 19 Abs. 4 Satz 3 BauNVO: Der Bebauungsplan kann abweichende Bestimmungen treffen.",
    "§ 19 Abs. 4 Satz 4 BauNVO: Im Einzelfall kann von der Grenze abgesehen werden, "
    "bei geringfügigen Auswirkungen auf die natürlichen Funktionen des Bodens oder "
    "wenn die Einhaltung die zweckentsprechende Grundstücksnutzung wesentlich erschwert.",
    "§ 19 Abs. 5 BauNVO: In Gewerbe-, Industrie- und sonstigen Sondergebieten dürfen "
    "Anlagen für Solar- und Windenergie die zulässige Grundfläche überschreiten.",
)


def grz_ii_grenze(grz_max: float | None, angabe: float | None,
                  angabe_herkunft: str | None = None) -> dict:
    """Die Grenze fuer die GRZ II nach § 19 Abs. 4 Satz 2 BauNVO.

    Bis zum 24.10.2026 wurde nur gegen die Kappung 0,8 geprueft. Die
    Vorschrift erlaubt aber nur "bis zu 50 vom Hundert" Ueberschreitung der
    zulaessigen Grundflaeche — bei GRZ 0,4 also 0,6. Das rechnete zugunsten
    des Entwurfs (#123 Fund 2, #124).

    Die Kappung senkt die festgesetzte GRZ nicht: Liegt sie schon bei 0,8
    oder darueber (Kerngebiet), ist die Grenze die GRZ selbst, nicht 0,8.
    Deshalb max(GRZ; min(1,5 x GRZ; 0,8)) und nicht min(1,5 x GRZ; 0,8).

    Eine Angabe in der Plan-Datei geht nur ein, wenn sie strenger ist. Ist sie
    laxer, kann das eine abweichende Festsetzung nach Satz 3 sein — oder die
    0,8 aus der alten Vorlage. Das Werkzeug kann es nicht unterscheiden; es
    rechnet die gesetzliche Grenze und nennt die Angabe im Vermerk.
    """
    if angabe_herkunft == HERKUNFT_PLATZHALTER:
        angabe = None
    if grz_max is None:
        # Ohne GRZ keine 50-Prozent-Grenze. Dann bleibt die Kappung, und das
        # Werkzeug sagt, dass es die strengere Grenze nicht kennt.
        wert = min(angabe, GRZ_II_KAPPUNG) if angabe is not None else GRZ_II_KAPPUNG
        return {"wert": round(wert, 4), "vollstaendig": False,
                "herleitung": (f"nur die Kappung {GRZ_II_KAPPUNG} (§ 19 Abs. 4 Satz 2 Halbsatz 2 "
                               "BauNVO) — die Grenze von 50 % über der zulässigen Grundfläche "
                               "braucht eine GRZ, und die ist hier nicht bestimmt"),
                "angabe": angabe, "guenstiger": list(GRZ_II_GUENSTIGER)}
    gesetzlich = max(grz_max, min(grz_max * (1 + GRZ_II_UEBERSCHREITUNG), GRZ_II_KAPPUNG))
    herleitung = (f"GRZ {grz_max} zuzüglich 50 %, höchstens {GRZ_II_KAPPUNG} "
                  f"(§ 19 Abs. 4 Satz 2 BauNVO)" if grz_max < GRZ_II_KAPPUNG else
                  f"GRZ {grz_max} liegt schon auf oder über der Kappung "
                  f"{GRZ_II_KAPPUNG}: keine Überschreitung nach Satz 2")
    wert = gesetzlich
    if angabe is not None and angabe < gesetzlich - 1e-9:
        wert = angabe
        herleitung = (f"{angabe} aus der Plan-Datei, strenger als § 19 Abs. 4 Satz 2 BauNVO "
                      f"({round(gesetzlich, 4)})")
    elif angabe is not None and angabe > gesetzlich + 1e-9:
        herleitung += (f"; die Plan-Datei nennt {angabe} — das gilt nur, wenn der "
                       f"Bebauungsplan nach § 19 Abs. 4 Satz 3 abweichend festsetzt, "
                       f"und geht deshalb nicht in die Rechnung")
    return {"wert": round(wert, 4), "vollstaendig": True, "herleitung": herleitung,
            "angabe": angabe, "guenstiger": list(GRZ_II_GUENSTIGER)}


# Fundstellen: stack-spec/nachweis/fundstellen.yaml, Eintraege
# bauo-nrw-6-5-faktor-regel, bauo-nrw-6-5-faktor-abgesenkt, bauo-nrw-6-5-satz-5
ABSTAND_FAKTOR_REGEL = 0.4
ABSTAND_FAKTOR_ABGESENKT = {"GE": 0.2, "GI": 0.2, "MK": 0.25}
ABSTAND_SATZ5_M = 3.0
ABSTAND_SATZ5_KLASSEN = ("GK1", "GK2")      # Gebaeudeklassen nach Satz 5


def abstandsflaeche_faktor(rechtsfall: str, art_der_nutzung: str | None,
                           angrenzend_gleiches_baugebiet, angabe: float | None,
                           angabe_herkunft: str | None = None) -> dict:
    """Der Faktor der Abstandsflaeche nach § 6 Abs. 5 BauO NRW (#126).

    Satz 1: 0,4 H. Satz 2: 0,2 H in Gewerbe- und Industriegebieten, 0,25 H in
    Kerngebieten. Satz 4: zu angrenzenden ANDEREN Baugebieten gilt die
    jeweils groessere Tiefe. Bis zum 24.10.2026 ging ein Faktor aus der
    Plan-Datei ungeprueft in die Rechnung — auch 0,2 ohne festgesetztes
    Baugebiet, also zugunsten des Entwurfs.

    Abgesenkt wird jetzt nur, wenn (a) ein Bebauungsplan das Baugebiet
    festsetzt (Rechtsfall § 30) und (b) die Plan-Datei angibt, dass ringsum
    dasselbe Baugebiet liegt. Ohne (b) kennt das Werkzeug die Nachbargebiete
    nicht, und Satz 4 koennte die groessere Tiefe verlangen (Entscheid des
    Gruenders 24.10.2026). Eine Angabe der Plan-Datei gilt nur, wenn sie
    strenger ist — eine laxere kann eine Satzung nach Satz 6 sein, das
    Werkzeug sieht es nicht; sie steht im Vermerk.
    """
    art = str(art_der_nutzung or "").strip().upper()
    festgesetzt = str(rechtsfall).lstrip("§ ") == "30" and art in ABSTAND_FAKTOR_ABGESENKT
    vermerk: list[str] = []
    wert, herleitung = ABSTAND_FAKTOR_REGEL, "§ 6 Abs. 5 Satz 1 BauO NRW: 0,4 H, mindestens 3 m"
    if art in ABSTAND_FAKTOR_ABGESENKT:
        abgesenkt = ABSTAND_FAKTOR_ABGESENKT[art]
        if not festgesetzt:
            vermerk.append(f"§ 6 Abs. 5 Satz 2: im {art} genügten {abgesenkt} H — nur bei "
                           f"festgesetztem Baugebiet (Bebauungsplan, § 30); hier nicht angesetzt")
        elif angrenzend_gleiches_baugebiet is not True:
            vermerk.append(f"§ 6 Abs. 5 Satz 2: im festgesetzten {art} genügten {abgesenkt} H. "
                           f"Satz 4 verlangt zu angrenzenden anderen Baugebieten die größere "
                           f"Tiefe; welche Gebiete angrenzen, ist nicht angegeben "
                           f"(angrenzend_gleiches_baugebiet) — deshalb nicht angesetzt")
        else:
            wert = abgesenkt
            herleitung = (f"§ 6 Abs. 5 Satz 2 BauO NRW: festgesetztes {art}, {abgesenkt} H, "
                          f"mindestens 3 m; ringsum gleiches Baugebiet laut Plan-Datei (Satz 4)")
    if angabe_herkunft == HERKUNFT_PLATZHALTER:
        angabe = None
    if angabe is not None and angabe > wert + 1e-9:
        wert = angabe
        herleitung = f"{angabe} H aus der Plan-Datei, strenger als § 6 Abs. 5"
    elif angabe is not None and angabe < wert - 1e-9:
        vermerk.append(f"die Plan-Datei nennt {angabe} H — das gilt nur, wenn eine Satzung "
                       f"(§ 6 Abs. 5 Satz 6) es festlegt, und geht deshalb nicht in die Rechnung")
    return {"wert": wert, "herleitung": herleitung, "vermerk": vermerk,
            "nicht_gerechnet": [
                "§ 6 Abs. 5 Satz 3 BauO NRW: zu öffentlichen Verkehrs-, Grün- und "
                "Wasserflächen in Kern- und urbanen Gebieten 0,2 H — Lage zu öffentlichen "
                "Flächen nicht modelliert",
                "§ 6 Abs. 2 BauO NRW: Abstandsflächen auf öffentlichen Verkehrsflächen bis "
                "zur Mitte — nicht modelliert, die Fläche muss auf dem Grundstück liegen"]}


def abstandsflaeche_satz5(annahme: dict | None, hoehe_okff_m: float,
                          geschosse_max: int) -> dict:
    """§ 6 Abs. 5 Satz 5: Wohngebaeude GK 1 und 2, hoechstens drei
    oberirdische Geschosse — 3 m genuegen.

    Gerechnet nur mit einer belegten Annahme der Studie
    (`gebaeudeklasse_annahme`, Herkunft `nutzer_gesetzt` mit Urheber, Datum,
    Begruendung; Entscheid des Gruenders 24.10.2026). Die Klasse schaetzt das
    Werkzeug selbst nur streng (GK 3 bis 7 m OKFF), weil es die
    Nutzungseinheiten nicht kennt. Nach DR-0032 Auflage 4 steht die Annahme
    dann auf eigener Zeile, die strenge Zahl daneben, und die Bauvoranfrage
    nimmt sie nicht an (DR-0020 Nachtrag II, Schutzregel).
    """
    if not annahme:
        return {"gilt": False, "angegeben": False}
    fehlt = HK.nutzer_gesetzt_vollstaendig(annahme)
    if annahme.get("herkunft") != HK.NUTZER_GESETZT:
        fehlt = ["herkunft nutzer_gesetzt"]
    grund = None
    if fehlt:
        grund = "Annahme unvollständig (" + ", ".join(fehlt) + ")"
    elif annahme.get("wert") not in ABSTAND_SATZ5_KLASSEN or annahme.get("wohngebaeude") is not True:
        grund = "Satz 5 gilt nur für Wohngebäude der Gebäudeklassen 1 und 2"
    else:
        # Beide Grenzen nennen, wenn beide reissen: seit #141 m zaehlt das
        # Dachgeschoss mit, und ein Steildach ueber drei Geschossen verletzt
        # dann beide — der eine Grund verdeckte bis dahin den anderen.
        gruende = []
        if geschosse_max > 3:
            gruende.append(f"{geschosse_max} Geschosse — Satz 5 erlaubt höchstens drei oberirdische")
        if hoehe_okff_m > 7.0 + 1e-9:
            gruende.append(f"OKFF {hoehe_okff_m:.2f} m über Gelände — Gebäudeklasse 1 oder 2 ist "
                           f"über 7 m nicht möglich (§ 2 Abs. 3 BauO NRW)")
        grund = "; ".join(gruende) or None
    if grund:
        return {"gilt": False, "angegeben": True, "grund": grund}
    return {"gilt": True, "angegeben": True, "tiefe_m": ABSTAND_SATZ5_M,
            "text": (f"Ihre Annahme: Wohngebäude {annahme['wert']} ({annahme['urheber']}, "
                     f"{annahme['datum']}: {annahme['begruendung']}) — § 6 Abs. 5 Satz 5 "
                     f"BauO NRW, 3 m genügen. Nicht für Bauvoranfrage, Nachweis, Bank, "
                     f"Gutachter und Zertifizierung.")}


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag baunvo-25c-25g-stichtage.
# Je Stichtag die Fassung, die fuer Plaene gilt, deren Entwurf AB diesem Tag
# oeffentlich ausgelegt wurde (§§ 25c bis 25g BauNVO knuepfen alle an die
# Auslegung nach § 3 Abs. 2 BauGB an, nicht an den Satzungsbeschluss).
BAUNVO_STICHTAGE = {
    "1990-01-27": "BauNVO 1990 (§ 25c)",
    "2013-09-20": "BauNVO 2013 (§ 25d; Neufassung 2017 ohne eigene Überleitung)",
    "2021-06-23": "BauNVO 2021 (§ 25e, Baulandmobilisierungsgesetz)",
    "2023-01-01": "BauNVO 2023 (§ 25f, erneuerbare Energien)",
    "2023-07-07": "BauNVO 2023 (§ 25g, geltende Fassung)",
}


def baunvo_fassung(rechtsfall: str, ausgelegt_am) -> dict:
    """Nach welcher BauNVO-Fassung der Bebauungsplan zu lesen ist (#127, Stufe 1).

    Maßgeblich ist die oeffentliche Auslegung des Planentwurfs (§§ 25 bis
    25g BauNVO). Bis zum 24.10.2026 nahm das Werkzeug stillschweigend die
    geltende Fassung an, und die Vorlage nannte als Stand den
    Satzungsbeschluss. Stufe 1 rechnet weiter nach der geltenden Fassung —
    aber sie sagt es: ohne Datum ist die Fassung nicht ableitbar (DR-0032
    Ziff. 6), bei einem aelteren Plan nennt sie die Fassung, und die
    Unterschiede sind nicht abgebildet. Vor 1990 nennen §§ 25 bis 25b kein
    Datum im Text; welche der fruehen Fassungen gilt, bestimmt das Werkzeug
    deshalb nicht.
    """
    if str(rechtsfall).lstrip("§ ") != "30":
        return {"relevant": False}
    if ausgelegt_am in (None, ""):
        return {"relevant": True, "fassung": None, "herkunft": "nicht_ableitbar",
                "befund": ("BauNVO-Fassung nicht bestimmt: das Datum der öffentlichen "
                           "Auslegung fehlt (quelle.ausgelegt_am; §§ 25 bis 25g BauNVO). "
                           "Gerechnet ist nach der geltenden Fassung — bei einem älteren "
                           "Plan unter Vorbehalt")}
    tag = str(ausgelegt_am)[:10]
    try:
        from datetime import date as _d
        _d.fromisoformat(tag)
    except ValueError:
        raise SystemExit(f"quelle.ausgelegt_am '{ausgelegt_am}' ist kein Datum (JJJJ-MM-TT).")
    stichtage = sorted(BAUNVO_STICHTAGE)
    gueltig = [s_ for s_ in stichtage if s_ <= tag]
    if not gueltig:
        return {"relevant": True, "fassung": "eine Fassung vor 1990 (§§ 25 bis 25b) — welche, "
                                              "bestimmt das Werkzeug nicht",
                "ausgelegt_am": tag, "herkunft": "abgeleitet",
                "befund": (f"Plan am {tag} ausgelegt: es gilt eine BauNVO vor 1990. Gerechnet "
                           f"ist nach der geltenden Fassung; die Unterschiede sind nicht "
                           f"abgebildet (zum Beispiel zählen Nebenanlagen erst seit 1990 "
                           f"zur Grundfläche)")}
    fassung = BAUNVO_STICHTAGE[gueltig[-1]]
    if gueltig[-1] == stichtage[-1]:
        return {"relevant": True, "fassung": fassung, "ausgelegt_am": tag,
                "herkunft": "abgeleitet", "befund": None}
    return {"relevant": True, "fassung": fassung, "ausgelegt_am": tag, "herkunft": "abgeleitet",
            "befund": (f"Plan am {tag} ausgelegt: maßgeblich ist {fassung}. Gerechnet ist "
                       f"nach der geltenden Fassung; die Unterschiede sind nicht abgebildet")}


def _ist_datum(v) -> bool:
    return bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(v or "").strip()))


def fundstelle_fehlt(quelle: dict, eintrag: dict) -> list[str]:
    """Was einer Festsetzung zur Fundstelle fehlt (DR-0020 Nachtrag III Ziff. 3).

    Plan (Name oder Nummer) und Datum der Auslegung oder des
    Satzungsbeschlusses stehen unter `quelle`, Blatt oder Textteil und Nummer
    der Festsetzung am Wert. Leere Liste heisst: vollstaendig.
    """
    fehlt = []
    dok = str((quelle or {}).get("dokument") or "").strip()
    if not dok or "___" in dok:
        fehlt.append("quelle.dokument (Plan, Name oder Nummer)")
    if not any(_ist_datum((quelle or {}).get(k)) for k in FUNDSTELLE_DATUM):
        fehlt.append("quelle.ausgelegt_am oder quelle.satzungsbeschluss_am (JJJJ-MM-TT)")
    fs = (eintrag or {}).get("fundstelle")
    fs = fs if isinstance(fs, dict) else {}
    fehlt += [f"fundstelle.{f}" for f in FUNDSTELLE_JE_WERT if not str(fs.get(f) or "").strip()]
    return fehlt


def fundstelle_text(fs: dict | None) -> str:
    """Die Fundstelle einer Festsetzung als eine Zeile — fuer jede Ausgabe dieselbe."""
    if not fs:
        return ""
    datum = (f"ausgelegt {fs['ausgelegt_am']}" if fs.get("ausgelegt_am")
             else f"Satzungsbeschluss {fs.get('satzungsbeschluss_am')}")
    return f"{fs['plan']}, {fs['ort']}, Nr. {fs['nummer']} ({datum})"


def planwert(name: str, eintrag, fall: str, quelle: dict, annahme: bool = False):
    """Ein Wert der Plan-Datei: (Wert, Herkunft als Text, Fundstelle oder None).

    DR-0020 Nachtrag III: Ein Wert heisst nur `festgesetzt`, wenn er als
    solcher erklaert ist, der Fall § 30 vorliegt und die Fundstelle
    vollstaendig ist. Eine Erklaerung ohne Fundstelle ist **ungueltig**
    (Ziff. 5) und wird zurueckgewiesen, nicht still herabgestuft. Ein blosser
    Wert ohne Erklaerung ist ein Platzhalter (Ziff. 6): So kommen die
    bestehenden Dateien weiter durch, ohne dass einer ihrer Werte als
    Festsetzung auftritt. Im Fall § 34 gibt es keine Festsetzung (Ziff. 4).

    Zulaessig ist ein Wert oder ein Eintrag
    `{wert, herkunft: festgesetzt, fundstelle: {ort, nummer}}`,
    `{wert, herkunft: nutzer_gesetzt, urheber, datum, begruendung}` oder
    `{wert, herkunft: platzhalter}`.
    """
    if not isinstance(eintrag, dict):
        if eintrag is None:
            return None, None, None
        return eintrag, (HERKUNFT_PLATZHALTER if annahme else HERKUNFT_OHNE_FUNDSTELLE), None
    wert = eintrag.get("wert")
    if wert is None:
        return None, None, None
    erklaert = str(eintrag.get("herkunft") or "").strip()
    if not erklaert or erklaert == HK.PLATZHALTER:
        return wert, (HERKUNFT_PLATZHALTER if annahme else HERKUNFT_OHNE_FUNDSTELLE), None
    if erklaert == HK.NUTZER_GESETZT:
        fehlt = HK.nutzer_gesetzt_vollstaendig(eintrag)
        if fehlt:
            raise SystemExit(f"Plan-Datei, {name}: nutzer_gesetzt ohne {', '.join(fehlt)} "
                             f"ist ungültig (DR-0020 Nachtrag II Ziff. 6).")
        return wert, HERKUNFT_NUTZER, None
    if erklaert == HERKUNFT_FEST:
        if annahme:
            raise SystemExit(f"Plan-Datei, {name}: eine Annahme der Studie ist keine "
                             f"Festsetzung (DR-0020 Nachtrag III).")
        if fall != "30":
            raise SystemExit(f"Plan-Datei, {name}: festgesetzt gibt es nur im Fall § 30 BauGB, "
                             f"hier § {fall} (DR-0020 Nachtrag III Ziff. 4).")
        fehlt = fundstelle_fehlt(quelle, eintrag)
        if fehlt:
            raise SystemExit(f"Plan-Datei, {name}: festgesetzt ohne Fundstelle ist ungültig "
                             f"(DR-0020 Nachtrag III Ziff. 5) — es fehlt: {', '.join(fehlt)}.")
        fs = eintrag["fundstelle"]
        return wert, HERKUNFT_FEST, {
            "plan": str(quelle.get("dokument")),
            **{k: str(quelle[k]) for k in FUNDSTELLE_DATUM if _ist_datum(quelle.get(k))},
            "ort": str(fs["ort"]), "nummer": str(fs["nummer"])}
    raise SystemExit(f"Plan-Datei, {name}: Herkunft {erklaert!r} ist von Hand nicht "
                     f"eintragbar — festgesetzt (mit Fundstelle), nutzer_gesetzt oder "
                     f"platzhalter.")


def lade(pfad: str | None, kontext: dict, studie_regeln: dict | None = None) -> dict:
    """Regelwerk auflösen. Reihenfolge: Datei > Studie > Platzhalter."""
    roh: dict = {}
    quelle_datei = None
    if pfad:
        p = Path(pfad)
        roh = _lade_datei(p) or {}
        if roh.get("format") != FORMAT:
            raise SystemExit(f"{p.name}: erwartet format {FORMAT!r}, gefunden {roh.get('format')!r}")
        # Daten als Text: PyYAML liest ein unquotiertes Datum als date, und
        # das ginge spaeter nicht durch json.dumps.
        quelle_datei = {"datei": p.name, "sha256": sha256(p),
                        **{k: (str(v) if hasattr(v, "isoformat") else v)
                           for k, v in (roh.get("quelle") or {}).items()}}

    fall = str(roh.get("rechtsfall", "30")).lstrip("§ ")
    mass = roh.get("mass") or {}
    hoehe = roh.get("hoehe") or {}
    absf = roh.get("abstandsflaechen") or {}
    studie_regeln = studie_regeln or {}

    umgebung = None
    if fall == "34":
        u_roh = roh.get("umgebung") or {}
        radius = float(u_roh.get("radius_m", 120.0))
        mindest = float(u_roh.get("mindest_parzelle_m2") or MINDEST_PARZELLE_M2)
        umgebung = umgebungskennwerte(kontext, radius, mindest)

    herkunft: dict[str, str] = {}
    fundstellen: dict[str, dict] = {}
    quelle_roh = roh.get("quelle") or {}

    def hole(name, eintrag, aus_umgebung=None, none_bei_34=False, annahme=False):
        # Bis zum 24.10.2026 hiess hier jeder Wert der Plan-Datei
        # "festgesetzt", bis zum 27.10.2026 jeder ausser zwei Annahmen —
        # auch die Vorgabewerte der Vorlage und Werte in einem § 34-Fall.
        # Jetzt entscheidet der Eintrag (planwert, #140).
        aus_datei, text, fs = planwert(name, eintrag, fall, quelle_roh, annahme)
        if aus_datei is not None:
            herkunft[name] = text
            if fs:
                fundstellen[name] = fs
            return aus_datei
        if aus_umgebung is not None:
            herkunft[name] = HERKUNFT_UMGEBUNG
            return aus_umgebung
        if none_bei_34 and fall == "34":
            # Ehrlicher als ein falscher Hoechstwert: die Umkreisdichte ist keine
            # GRZ — die Kreisflaeche enthaelt Strassen und Freiflaechen. Ohne
            # Nachbar-Flurstuecke gibt es hier keinen pruefbaren Rahmen.
            herkunft[name] = HERKUNFT_UNPRUEFBAR
            return None
        if name in studie_regeln:
            herkunft[name] = "aus der Studie übernommen"
            return studie_regeln[name]
        herkunft[name] = HERKUNFT_PLATZHALTER
        return PLATZHALTER[name]

    # Die Art der Nutzung senkt den Abstandsflaechenfaktor (§ 6 Abs. 5 Satz 2)
    # nur als Festsetzung mit Fundstelle — sonst irrte die Absenkung
    # zugunsten des Entwurfs.
    art_wert, art_text, art_fs = planwert("art_der_nutzung", roh.get("art_der_nutzung"),
                                          fall, quelle_roh)
    if art_wert is not None:
        herkunft["art_der_nutzung"] = art_text
        if art_fs:
            fundstellen["art_der_nutzung"] = art_fs

    u = umgebung or {}
    regelwerk = {
        "format": "firn-planungsrecht-aufgeloest",
        "rechtsfall": f"§ {fall}",
        "quelle": quelle_datei or {"dokument": "keine Datei angegeben"},
        "art_der_nutzung": art_wert,
        "bauweise": roh.get("bauweise"),
        "grz_max": hole("grz_max", mass.get("grz_max"), u.get("grz_rahmen"), none_bei_34=True),
        "grz_ii_max": hole("grz_ii_max", mass.get("grz_ii_max")),
        "gfz_max": hole("gfz_max", mass.get("gfz_max"), u.get("gfz_rahmen"), none_bei_34=True),
        # Nicht das Maximum: ein einzelnes Gebaeude praegt die naehere Umgebung
        # nicht. Fuer GRZ und GFZ galt das schon, fuer Hoehe und Geschosszahl
        # nicht — und genau durch diese Tuer kamen am Domkloster 54
        # Vollgeschosse und 161 m Gebaeudehoehe herein.
        "vollgeschosse_max": hole("vollgeschosse_max", mass.get("vollgeschosse_max"),
                                  u.get("vollgeschosse_rahmen_geschaetzt")),
        "gh_max_m": hole("gh_max_m", hoehe.get("gh_max_m"), u.get("hoehe_rahmen_m")),
        "th_max_m": planwert("th_max_m", hoehe.get("th_max_m"), fall, quelle_roh)[0],
        "fh_max_m": planwert("fh_max_m", hoehe.get("fh_max_m"), fall, quelle_roh)[0],
        "abstandsflaeche_faktor": hole("abstandsflaeche_faktor", absf.get("faktor")),
        "abstandsflaeche_min_m": hole("abstandsflaeche_min_m", absf.get("mindestmass_m")),
        "abstandsflaeche_grundlage": absf.get("grundlage", "BauO NRW 2018 § 6"),
        # Modell- und DIN-Parameter, kein Planungsrecht (config.RECHTSWERTE)
        "geschosshoehe_m": hole("geschosshoehe_m", roh.get("geschosshoehe_m"), annahme=True),
        "bgf_je_geschossflaeche": hole("bgf_je_geschossflaeche", roh.get("bgf_je_geschossflaeche"),
                                       annahme=True),
        "umgebung": umgebung,
        "herkunft": herkunft,
        "fundstellen": fundstellen,
    }

    # Höhenbezugspunkt
    bezug, text, fs = planwert("bezugspunkt_m_nhn", hoehe.get("bezugspunkt_m_nhn"),
                               fall, quelle_roh)
    if bezug is None:
        bezug = kontext["bezugspunkt"]["gelaende_m_nhn"]
        regelwerk["herkunft"]["bezugspunkt_m_nhn"] = (
            "Platzhalter — Gelände am Grundstücksschwerpunkt, kein festgesetzter Bezugspunkt")
    else:
        regelwerk["herkunft"]["bezugspunkt_m_nhn"] = text
        if fs:
            fundstellen["bezugspunkt_m_nhn"] = fs
    regelwerk["bezugspunkt_m_nhn"] = float(bezug)
    regelwerk["bezugspunkt_beschreibung"] = hoehe.get("bezugspunkt_beschreibung")

    # Baufenster
    regelwerk["baufenster_lokal"] = None
    regelwerk["baufenster_flaeche_m2"] = None
    bf = roh.get("baufenster")
    if bf:
        bf_pfad = Path(pfad).parent / bf if pfad else Path(bf)
        ring_utm = _geojson_ring(bf_pfad)
        bp = kontext["bezugspunkt"]
        regelwerk["baufenster_lokal"] = [
            [round(p[0] - bp["utm32_e"], 2), round(p[1] - bp["utm32_n"], 2)] for p in ring_utm]
        regelwerk["baufenster_wgs84"] = [
            [round(v, 7) for v in utm32_zu_wgs84(p[0], p[1])] for p in ring_utm]
        regelwerk["baufenster_flaeche_m2"] = round(flaeche(regelwerk["baufenster_lokal"]), 1)
        regelwerk["baufenster_quelle"] = {"datei": bf_pfad.name, "sha256": sha256(bf_pfad)}

    anrechenbar = roh.get("anrechenbare_flaechen_m2") or {}
    regelwerk["anrechenbare_flaechen_m2"] = {k: float(v) for k, v in anrechenbar.items()}
    regelwerk["anrechenbar_summe_m2"] = round(sum(regelwerk["anrechenbare_flaechen_m2"].values()), 1)
    # Der Faktor nach § 6 Abs. 5 (#126), einmal hier; alle lesen
    # abstandsflaeche_faktor wie bisher und bekommen den strengen Wert.
    af = abstandsflaeche_faktor(fall if art_text == HERKUNFT_FEST else "ohne Festsetzung",
                                art_wert,
                                absf.get("angrenzend_gleiches_baugebiet"),
                                regelwerk["abstandsflaeche_faktor"],
                                herkunft.get("abstandsflaeche_faktor"))
    if af["wert"] != regelwerk["abstandsflaeche_faktor"]:
        herkunft["abstandsflaeche_faktor"] = (HERKUNFT_FEST if af["wert"] < ABSTAND_FAKTOR_REGEL
                                              else HERKUNFT_PLATZHALTER)
    regelwerk["abstandsflaeche_faktor"] = af["wert"]
    regelwerk["abstandsflaeche"] = af
    regelwerk["baunvo_fassung"] = baunvo_fassung(
        fall, (quelle_datei or {}).get("ausgelegt_am"))
    # Einmal hier gerechnet; kennzahlen.py und die Vorschau lesen dasselbe.
    regelwerk["grz_ii_grenze"] = grz_ii_grenze(regelwerk["grz_max"], regelwerk["grz_ii_max"],
                                               herkunft.get("grz_ii_max"))
    return regelwerk


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--vorlage", choices=["30", "34"], help="Vorlage schreiben und beenden")
    p.add_argument("--output", default="planungsrecht.yaml")
    p.add_argument("--recht", help="vorhandene Datei aufloesen und anzeigen")
    p.add_argument("--kontext", default="kontext.json")
    args = p.parse_args(argv)

    if args.vorlage:
        ziel = Path(args.output)
        if ziel.exists():
            raise SystemExit(f"{ziel} existiert bereits — nicht ueberschrieben.")
        ziel.write_text(VORLAGEN[args.vorlage])
        print(f"{ziel} geschrieben (Vorlage § {args.vorlage}). Jetzt ausfuellen.")
        return 0

    kontext = json.loads(Path(args.kontext).read_text())
    regelwerk = lade(args.recht, kontext)
    print(f"Rechtsfall {regelwerk['rechtsfall']} — Quelle: {regelwerk['quelle'].get('dokument')}")
    for feld in ("grz_max", "grz_ii_max", "gfz_max", "vollgeschosse_max", "gh_max_m",
                 "bezugspunkt_m_nhn", "abstandsflaeche_faktor"):
        print(f"  {feld:<24} {str(regelwerk[feld]):<10} [{regelwerk['herkunft'].get(feld, '-')}]")
    if regelwerk["baufenster_lokal"]:
        print(f"  baufenster               {regelwerk['baufenster_flaeche_m2']} m2")
    else:
        print("  baufenster               keins — geprueft wird gegen die Flurstuecksgrenze")
    if regelwerk["umgebung"]:
        u = regelwerk["umgebung"]
        print(f"\nNaehere Umgebung ({u['radius_m']} m, {u['gebaeude']} Gebaeude):")
        for k in ("hoehe_median_m", "hoehe_max_m", "vollgeschosse_median_geschaetzt",
                  "flurstuecke_bebaut", "splitterparzellen_uebergangen",
                  "grz_median", "grz_rahmen", "grz_max",
                  "gfz_median", "gfz_rahmen", "gfz_max",
                  "bebauungsdichte_umkreis", "geschossflaechendichte_umkreis"):
            print(f"  {k:<34} {u.get(k)}")
        print(f"  {u['vorbehalt']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
