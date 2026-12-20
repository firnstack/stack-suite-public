#!/usr/bin/env python3
"""Residualwert — rückwärts vom Erlös über die Kosten zum Grundstückspreis.

Die Frage, die vor dem Notartermin beantwortet sein muss, lautet nicht „was
kostet das Gebäude", sondern „was darf das Grundstück kosten, damit die Rechnung
aufgeht". Das ist das Residualwertverfahren: vom erzielbaren Erlös alle Kosten
und den Gewinnanspruch abziehen; was übrig bleibt, ist der Betrag, den Grundstück
**und** Erwerbsnebenkosten zusammen verbrauchen dürfen.

Der Unterschied zu einer Tabellenkalkulation liegt an einer Stelle: die Kosten
der Kostengruppen 300/400 werden, soweit möglich, aus dem **Mengengerüst**
gerechnet — Stückzahl mal Einheitspreis — und nicht aus einem Euro-je-Quadratmeter
-Kennwert geschätzt. Das geht heute für den systemisch belegten Teil des Gebäudes
und für sonst nichts. Genau deshalb rechnet dieses Modul die Kennzahl
`kalkulationstiefe` mit: den Anteil der Kosten, der aus echten Mengen stammt.
Wer „echte Gewerke-Kalkulation statt Quadratmeter-Pauschale" sagt, muss diese
Zahl nennen können, sonst ist es eine Behauptung.

Drei Regeln, die nicht verhandelbar sind:

* **Keine zweite Wahrheit.** Mengen kommen aus `mengengeruest.json`, Flächen aus
  `kennzahlen.json`. Hier wird nichts nachgerechnet, was dort schon steht.
* **Jeder Kennwert trägt seine Herkunft** nach DR-0020. Die schwächste beteiligte
  Herkunft bestimmt die Herkunft des Ergebnisses — ein Kennwert wird nicht
  belastbar, weil daneben ein belegter Wert steht.
* **Preise sind K2** (DR-0012). Die Vorlage im Repo trägt `null`. Die ausgefüllte
  Datei heißt `*.k2.json`, ist per .gitignore ausgeschlossen und gehört nicht in
  ein öffentliches Repo.

Das Ergebnis ist eine Wirtschaftlichkeitsrechnung, keine Anlageberatung und kein
Verkehrswertgutachten nach ImmoWertV.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import beispielrechnung as BR
import fassung
import sys
from pathlib import Path

import gewerke as gewerke_modul
import recht
from sitecontext import herkunft as HK

FORMAT = "firn-kalkulation"
FORMAT_ERGEBNIS = "firn-residualwert"
HERKUENFTE = list(HK.ZUSTAENDE)       # Vokabular: sitecontext.herkunft (DR-0020)
RANG = HK.RANG


# ---------------------------------------------------------------- Eingabe ---

class Wert:
    """Ein Kennwert mit Herkunft. Ohne Herkunft gibt es den Wert nicht."""

    __slots__ = ("wert", "herkunft", "quelle", "pfad")

    def __init__(self, wert, herkunft: str, quelle: str, pfad: str):
        self.wert = wert
        self.herkunft = herkunft
        self.quelle = quelle
        self.pfad = pfad

    @property
    def fehlt(self) -> bool:
        return self.wert is None

    def __float__(self) -> float:
        return 0.0 if self.wert is None else float(self.wert)

    def als_dict(self) -> dict:
        d = {"wert": self.wert, "herkunft": self.herkunft}
        if self.quelle:
            d["quelle"] = self.quelle
        return d


def _wert(roh, pfad: str) -> Wert:
    if roh is None:
        return Wert(None, "nicht_ableitbar", "", pfad)
    if not isinstance(roh, dict):
        raise SystemExit(f"{pfad}: erwartet {{wert, herkunft}}, gefunden {roh!r} — "
                         f"ein Kennwert ohne Herkunft ist im Nachweis nicht verwendbar")
    h = roh.get("herkunft")
    if h not in HERKUENFTE:
        raise SystemExit(f"{pfad}: herkunft {h!r} unbekannt — erlaubt: " + ", ".join(HERKUENFTE))
    # DR-0020 Nachtrag IV, Konkretisierung 07.11.2026 II (#160): Eine
    # Kalkulation ist keine Plan-Datei. `festgesetzt` wird laut abgewiesen,
    # nicht still umgedeutet — sonst laese der Code ein altes Wort als Planwert.
    if h == HK.FESTGESETZT:
        raise SystemExit(
            f"{pfad}: herkunft 'festgesetzt' gibt es nur in der Plan-Datei (Festsetzung "
            f"eines Bebauungsplans). Ein Wert aus einer Rechtsnorm heißt 'amtlich' (mit "
            f"fundstelle: norm, fassung, abgerufen_am, quelle), eine eigene belegte Angabe "
            f"'nutzer_gesetzt' (mit quelle).")
    if h == HK.AMTLICH and not HK.amtlich_belegt(roh.get("fundstelle") or roh):
        raise SystemExit(
            f"{pfad}: 'amtlich' ohne Beleg ist ungültig — fundstelle mit "
            + ", ".join(HK.PFLICHTFELDER_RECHTSNORM) + " oder sha256 der amtlichen Datei.")
    if h == HK.NUTZER_GESETZT and not str(roh.get("quelle") or "").strip():
        raise SystemExit(f"{pfad}: 'nutzer_gesetzt' ohne quelle ist ungültig — die Quelle "
                         f"(Angebot, Vertrag, Gutachterausschuss mit Datum) ist die Fundstelle.")
    w = roh.get("wert")
    if w is not None:
        try:
            w = float(w)
        except (TypeError, ValueError):
            raise SystemExit(f"{pfad}: wert {w!r} ist keine Zahl")
    return Wert(w, h, str(roh.get("quelle") or ""), pfad)


def lade_kalkulation(pfad: Path) -> dict:
    """Kalkulationsgrundlage einlesen. Struktur prüfen, Werte nicht erfinden."""
    roh = recht._lade_datei(pfad)
    if roh.get("format") != FORMAT:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT!r}, gefunden {roh.get('format')!r}")

    def ast(name: str) -> dict:
        return roh.get(name) or {}

    k = {
        "datei": pfad.name,
        # Die Preisdatei selbst bleibt aussen vor (K2, DR-0012) — beweisbar ist
        # sie trotzdem: der Hash im Ergebnis zeigt, welche Preisbasis gerechnet
        # wurde, ohne die Preise irgendwo abzulegen.
        "sha256": "sha256:" + hashlib.sha256(pfad.read_bytes()).hexdigest(),
        "datenklasse": roh.get("datenklasse", "K2"),
        "waehrung": roh.get("waehrung", "EUR"),
        "stand": roh.get("stand"),
        "verwertung": roh.get("verwertung", "verkauf"),
        "wagnis_gewinn_bezug": roh.get("wagnis_gewinn_bezug", "kosten"),
        "erloes": {}, "einheitspreise": {}, "kennwerte_je_gewerk": {},
        "weitere_kosten": {}, "erwerbsnebenkosten": {}, "mengenbezug": {},
        "stellplaetze": {},
        "kg300_400_eur_je_m2_bgf": None,
    }
    # Ein Kennwert fuer alle Gewerke statt sieben. Wer anfaengt, hat diese eine
    # Zahl im Kopf und die sieben nicht — und sieben leere Felder sind kein
    # Werkzeug, sondern ein Formular. Die Gewerksaufteilung bleibt der Weg nach
    # oben: sie ist die Eintrittshuerde nicht wert.
    if roh.get("kg300_400_eur_je_m2_bgf") is not None:
        k["kg300_400_eur_je_m2_bgf"] = _wert(roh["kg300_400_eur_je_m2_bgf"],
                                             "kg300_400_eur_je_m2_bgf")
    if k["verwertung"] not in ("verkauf", "halten"):
        raise SystemExit(f"{pfad.name}: verwertung {k['verwertung']!r} unbekannt — "
                         f"erlaubt: verkauf, halten")
    if k["wagnis_gewinn_bezug"] not in ("kosten", "erloes"):
        raise SystemExit(f"{pfad.name}: wagnis_gewinn_bezug "
                         f"{k['wagnis_gewinn_bezug']!r} unbekannt — erlaubt: kosten, erloes")
    for feld in ("wohnflaeche_je_bgf", "verkaufspreis_eur_je_m2_wfl",
                 "vertriebskosten_anteil", "jahresrohertrag_eur_je_m2_wfl",
                 "rohertragsvervielfaeltiger", "bewirtschaftungskosten_anteil"):
        if feld in ast("erloes"):
            k["erloes"][feld] = _wert(ast("erloes")[feld], f"erloes.{feld}")
    for ref, preise in ast("einheitspreise").items():
        k["einheitspreise"][ref] = {
            f: _wert((preise or {}).get(f), f"einheitspreise.{ref}.{f}")
            for f in ("material_eur_je_stueck", "lohn_eur_je_stueck")}
    for g, v in ast("kennwerte_je_gewerk").items():
        if g not in gewerke_modul.GEWERKE:
            raise SystemExit(f"{pfad.name}: Gewerk {g!r} unbekannt — erlaubt: "
                             + ", ".join(gewerke_modul.GEWERKE))
        k["kennwerte_je_gewerk"][g] = _wert(v, f"kennwerte_je_gewerk.{g}")
    sammel = k["kg300_400_eur_je_m2_bgf"]
    if sammel is not None and not sammel.fehlt:
        belegte = [g for g, v in k["kennwerte_je_gewerk"].items() if not v.fehlt]
        if belegte:
            raise SystemExit(
                f"{pfad.name}: kg300_400_eur_je_m2_bgf und kennwerte_je_gewerk "
                f"({', '.join(belegte)}) sind gleichzeitig gesetzt. Das eine ersetzt "
                f"das andere — beides zusammen waere doppelt gerechnet. Entweder den "
                f"Sammelkennwert entfernen oder die Gewerkswerte.")
    for g, v in ast("mengenbezug").items():
        if g not in gewerke_modul.GEWERKE:
            raise SystemExit(f"{pfad.name}: mengenbezug: Gewerk {g!r} unbekannt")
        if v not in ("teilmenge", "ersetzt"):
            raise SystemExit(f"{pfad.name}: mengenbezug.{g} = {v!r} unbekannt — "
                             f"erlaubt: teilmenge (Standard), ersetzt")
        k["mengenbezug"][g] = v
    for feld, v in ast("weitere_kosten").items():
        k["weitere_kosten"][feld] = _wert(v, f"weitere_kosten.{feld}")
    for feld, v in ast("erwerbsnebenkosten").items():
        k["erwerbsnebenkosten"][feld] = _wert(v, f"erwerbsnebenkosten.{feld}")
    for feld, v in ast("stellplaetze").items():
        k["stellplaetze"][feld] = _wert(v, f"stellplaetze.{feld}")
    return k


def lade_immobilienrichtwert(pfad: Path | None) -> dict | None:
    """Ergebnis von site-context/immobilienrichtwert.py."""
    if pfad is None:
        return None
    roh = json.loads(pfad.read_text())
    if roh.get("format") != "firn-immobilienrichtwert":
        raise SystemExit(f"{pfad.name}: erwartet format 'firn-immobilienrichtwert', "
                         f"gefunden {roh.get('format')!r}")
    return roh


def erloeskennwert_ergaenzen(kalk: dict, irw: dict | None,
                             gmd: dict | None = None) -> list[str]:
    """Den Verkaufspreis besetzen — aus der Quelle, die zum Gegenstand passt.

    Es gibt dafuer zwei amtliche Quellen, und sie sind nicht austauschbar:

    * Der **Immobilienrichtwert** gilt fuer eine Zone, in der das Grundstueck
      liegt. Er ist deshalb `amtlich` — aber er beschreibt ein
      Standardobjekt aus der Kaufpreissammlung, also ueberwiegend Bestand.
      Fuer einen Neubau ist er in der Regel zu niedrig; das steht in seinem
      eigenen Vorbehalt.
    * Der **Neubaupreis der Grundstuecksmarktdaten** beschreibt genau den
      Gegenstand dieser Studie: tatsaechliche Neubau-Kauffaelle. Er gilt aber
      fuer die ganze Gemeinde und wird auf dieses Grundstueck nur uebertragen,
      ist also `abgeleitet`.

    Die Studie rechnet einen **Neubau**. Deshalb gewinnt der Neubaupreis, auch
    wenn er die schwaechere Herkunft traegt: eine belastbare Zahl ueber den
    falschen Gegenstand ist keine belastbare Zahl. Die Abdeckung sinkt dadurch
    sichtbar — das ist richtig so und wird gemeldet, samt beider Zahlen.

    Ueber beiden steht immer ein eigener, belegter Wert.
    """
    aus_gmd = None if not gmd else gmd.get("verkaufspreis_eur_je_m2_wfl")
    aus_irw = None if not irw else irw.get("verkaufspreis_eur_je_m2_wfl")
    if aus_gmd is None and aus_irw is None:
        return []

    beschriftung_irw = (irw or {}).get("beschriftung", "Immobilienrichtwert")
    vorhanden = kalk["erloes"].get("verkaufspreis_eur_je_m2_wfl")
    if vorhanden is not None and not vorhanden.fehlt:
        genannt = []
        if aus_gmd is not None:
            genannt.append(f"Neubaupreis {float(aus_gmd):,.0f} EUR/m2")
        if aus_irw is not None:
            genannt.append(f"Immobilienrichtwert {float(aus_irw):,.0f} EUR/m2")
        return [f"Die amtlichen Erloeswerte ({', '.join(genannt)}) wurden nicht "
                f"eingesetzt: die Kalkulationsgrundlage fuehrt einen eigenen "
                f"Verkaufspreis von {float(vorhanden):,.0f} EUR/m2. Der eigene "
                f"Wert gilt."]

    if aus_gmd is not None:
        t = (gmd.get("erloes") or {})
        faelle = t.get("faelle")
        quelle = (f"Grundstücksmarktdaten NRW, {gmd.get('gemeinde')} "
                  f"{gmd.get('berichtsjahr')}, Wohnungseigentum Neubau")
        kalk["erloes"]["verkaufspreis_eur_je_m2_wfl"] = Wert(
            float(aus_gmd), gmd.get("herkunft", "abgeleitet"), quelle,
            "erloes.verkaufspreis_eur_je_m2_wfl")
        meldung = [f"Verkaufspreis aus dem amtlichen Neubaupreis: {quelle}"
                   + (f", aus {faelle:.0f} Kauffaellen." if faelle else ".")]
        if aus_irw is not None:
            unterschied = float(aus_gmd) / float(aus_irw) if float(aus_irw) else 0
            meldung.append(
                f"**Der Immobilienrichtwert waere die belastbarere Herkunft, aber "
                f"nicht der passende Gegenstand.** Er liegt bei "
                f"{float(aus_irw):,.0f} EUR/m2 ({beschriftung_irw}) und damit "
                f"beim {unterschied:.2f}-fachen unter dem Neubaupreis — er "
                f"beschreibt ein Standardobjekt aus der Kaufpreissammlung, diese "
                f"Studie rechnet einen Neubau. Gerechnet wird deshalb mit dem "
                f"Neubaupreis, und die Herkunft faellt dafuer von amtlich auf "
                f"abgeleitet.")
        meldung.append(gmd.get("vorbehalt", ""))
        return [m for m in meldung if m]

    kalk["erloes"]["verkaufspreis_eur_je_m2_wfl"] = Wert(
        # Ohne Angabe platzhalter (Nachtrag II Ziff. 6), nie der staerkste
        # Zustand als Rueckfall (#160, F3).
        float(aus_irw), irw.get("herkunft") or HK.PLATZHALTER,
        f"Immobilienrichtwert NRW, {beschriftung_irw}",
        "erloes.verkaufspreis_eur_je_m2_wfl")
    return [f"Verkaufspreis aus dem amtlichen Immobilienrichtwert: "
            f"{beschriftung_irw}. " + irw.get("vorbehalt", "")]


def lade_bodenrichtwert(pfad: Path | None) -> dict | None:
    """Ergebnis von site-context/bodenrichtwert.py — offene Daten, K1."""
    if pfad is None:
        return None
    roh = json.loads(pfad.read_text())
    if roh.get("format") != "firn-bodenrichtwert":
        raise SystemExit(f"{pfad.name}: erwartet format 'firn-bodenrichtwert', "
                         f"gefunden {roh.get('format')!r}")
    return roh


# ---------------------------------------------------------------- Rechnung --

def _summiere(werte: list[Wert]) -> tuple[float, str]:
    """Summe und die schwächste beteiligte Herkunft."""
    beteiligt = [w for w in werte if w.wert is not None]
    if not beteiligt:
        return 0.0, "nicht_ableitbar"
    return (sum(float(w) for w in beteiligt),
            max((w.herkunft for w in beteiligt), key=lambda h: RANG[h]))


def lade_grundstuecksmarktdaten(pfad: Path | None) -> dict | None:
    """Ergebnis von site-context/grundstuecksmarktdaten.py."""
    if pfad is None:
        return None
    roh = json.loads(pfad.read_text())
    if roh.get("format") != "firn-grundstuecksmarktdaten":
        raise SystemExit(f"{pfad.name}: erwartet format "
                         f"'firn-grundstuecksmarktdaten', "
                         f"gefunden {roh.get('format')!r}")
    return roh


def vervielfaeltiger(zinssatz_prozent: float, restnutzungsdauer: float) -> float:
    """Barwertfaktor einer nachschuessigen Rente — der Vervielfaeltiger.

        V = (1 - (1 + p)^-n) / p

    Keine Modellwahl, sondern die Definition: der Barwert von n Jahren
    Reinertrag bei einem Zinssatz p. Beides kommt aus derselben amtlichen
    Zeile (Liegenschaftszinssatz und Restnutzungsdauer des Gutachterausschusses),
    damit hier nichts vermischt wird, was nicht zusammengehoert.
    """
    p = float(zinssatz_prozent) / 100.0
    n = float(restnutzungsdauer)
    if p <= 0 or n <= 0:
        raise ValueError("Zinssatz und Restnutzungsdauer muessen positiv sein")
    return (1 - (1 + p) ** -n) / p


def _gmd_zahl(block: dict | None, feld: str):
    """Ein Wert aus den Marktdaten — oder nichts. Ein Marker ist keine Null."""
    if not block:
        return None
    eintrag = block.get(feld)
    if isinstance(eintrag, dict):
        return eintrag.get("wert")
    return eintrag


def ertragsseite_ergaenzen(kalk: dict, gmd: dict | None) -> list[str]:
    """Miete, Bewirtschaftungskosten und Vervielfaeltiger fuer die Variante halten.

    Diese drei Felder waren bisher die Stelle, an der das Ertragswertverfahren
    im Werkzeug aufhoerte, bevor es anfing. Der Gutachterausschuss
    veroeffentlicht alle drei — den Vervielfaeltiger nicht als Zahl, aber als
    seine beiden Bestandteile.
    """
    if not gmd or kalk.get("verwertung") != "halten":
        return []
    t = (gmd.get("ertrag") or {})
    if not t.get("vorhanden"):
        return [f"Fuer {gmd.get('gemeinde')} fuehrt der Datensatz keine "
                f"Liegenschaftszinssaetze — die Ertragsseite bleibt offen."]
    quelle = (f"Grundstücksmarktdaten NRW, {gmd.get('gemeinde')} "
              f"{gmd.get('berichtsjahr')}, {t.get('bezeichnung', '')[:40]}")
    herkunft = "platzhalter" if t.get("statistisch_unsicher") else "abgeleitet"
    meldungen = []

    miete = _gmd_zahl(t, "miete_eur_je_m2_monat")
    vorhanden = kalk["erloes"].get("jahresrohertrag_eur_je_m2_wfl")
    if miete is not None and (vorhanden is None or vorhanden.fehlt):
        kalk["erloes"]["jahresrohertrag_eur_je_m2_wfl"] = Wert(
            round(float(miete) * 12, 2), herkunft, quelle + " (Miete mal zwoelf)",
            "erloes.jahresrohertrag_eur_je_m2_wfl")
        meldungen.append(f"Jahresrohertrag aus der amtlichen Miete: "
                         f"{float(miete):.2f} EUR/m2 im Monat.")

    bwk = _gmd_zahl(t, "bewirtschaftungskosten_prozent")
    vorhanden = kalk["erloes"].get("bewirtschaftungskosten_anteil")
    if bwk is not None and (vorhanden is None or vorhanden.fehlt):
        kalk["erloes"]["bewirtschaftungskosten_anteil"] = Wert(
            round(float(bwk) / 100.0, 4), herkunft, quelle,
            "erloes.bewirtschaftungskosten_anteil")
        meldungen.append(f"Bewirtschaftungskosten aus der amtlichen Quelle: "
                         f"{float(bwk):.1f} %.")

    zins = _gmd_zahl(t, "liegenschaftszinssatz_prozent")
    rnd = _gmd_zahl(t, "restnutzungsdauer_jahre")
    vorhanden = kalk["erloes"].get("rohertragsvervielfaeltiger")
    if zins and rnd and (vorhanden is None or vorhanden.fehlt):
        try:
            v = vervielfaeltiger(zins, rnd)
        except ValueError:
            v = None
        if v is not None:
            kalk["erloes"]["rohertragsvervielfaeltiger"] = Wert(
                round(v, 3), herkunft,
                f"{quelle} (Barwertfaktor aus {zins} % und {rnd:.0f} Jahren)",
                "erloes.rohertragsvervielfaeltiger")
            meldungen.append(
                f"Vervielfaeltiger {v:.2f} — gerechnet aus dem amtlichen "
                f"Liegenschaftszinssatz ({zins} %) und der amtlichen "
                f"Restnutzungsdauer ({rnd:.0f} Jahre), nicht geschaetzt.")
    if t.get("statistisch_unsicher") and meldungen:
        meldungen.append("Der Gutachterausschuss kennzeichnet diesen "
                         "Liegenschaftszinssatz selbst als statistisch unsicher — "
                         "die daraus abgeleiteten Werte tragen deshalb "
                         "platzhalter, nicht abgeleitet.")
    return meldungen


def stellplaetze_ergaenzen(kalk: dict, gmd: dict | None) -> list[str]:
    """Die mittlere Wohnungsgroesse — die Zahl, die aus Flaeche Wohnungen macht.

    Ein Stellplatzschluessel zaehlt Wohnungen; diese Rechnung kennt nur
    Quadratmeter. Dazwischen steht genau eine Zahl, und sie soll niemand
    schaetzen: die Grundstuecksmarktdaten NRW fuehren je Gemeinde die mittlere
    Wohnflaeche neu gebauter Eigentumswohnungen. Ein Gemeindedurchschnitt, auf
    dieses Grundstueck uebertragen — nach DR-0020 also abgeleitet und nicht
    festgesetzt, auch wenn er amtlich ist.

    Ein selbst eingetragener Wert wird nicht ueberschrieben.
    """
    stp = kalk.setdefault("stellplaetze", {})
    vorhanden = stp.get("mittlere_wohnungsgroesse_m2")
    if vorhanden is not None and not vorhanden.fehlt:
        return []
    groesse = _gmd_zahl((gmd or {}).get("erloes"), "mittlere_wohnflaeche_m2")
    if groesse is None or float(groesse) <= 0:
        # Kein eigener Hinweis: die Rechnung selbst meldet die fehlende
        # Stellplatzsumme samt Grund. Zwei Meldungen mit demselben Inhalt
        # sind keine doppelte Warnung, sondern eine halbe.
        return []
    stp["mittlere_wohnungsgroesse_m2"] = Wert(
        float(groesse), gmd.get("herkunft", "abgeleitet"),
        f"Grundstücksmarktdaten NRW, {gmd.get('gemeinde')} "
        f"{gmd.get('berichtsjahr')}, mittlere Wohnfläche Neubau",
        "stellplaetze.mittlere_wohnungsgroesse_m2")
    return []


def _stellplaetze(kalk: dict, wohnflaeche_m2: float) -> dict:
    """Aus Wohnflaeche, Schluessel und Wohnungsgroesse eine Kostensumme.

    Zwei Zahlen traegt der Anwender bei — Schluessel je Wohnung und Kosten je
    Stellplatz —, die dritte kommt amtlich. Was hier bewusst fehlt, ist die
    Bauart: eine Tiefgarage ist ein eigener Bauteil mit eigener Grundflaeche,
    eigener Bauzeit und Anrechnung auf die GRZ nach § 19 Absatz 4 BauNVO. Das
    ist Modellierung und keine Kostenzeile; bis dahin steht hier eine Summe
    neben dem Bauwerk, offen ausgewiesen statt still unterstellt.
    """
    stp = kalk.get("stellplaetze") or {}
    schluessel = stp.get("stellplatzschluessel_je_we")
    kosten_je = stp.get("kosten_je_stellplatz_eur")
    groesse = stp.get("mittlere_wohnungsgroesse_m2")
    fehlend = [n for n, v in (("Stellplatzschlüssel", schluessel),
                              ("Kosten je Stellplatz", kosten_je),
                              ("mittlere Wohnungsgröße", groesse))
               if v is None or v.fehlt]
    if not fehlend and float(groesse) <= 0:
        fehlend = ["mittlere Wohnungsgröße"]
    if fehlend:
        return {"gerechnet": False, "summe_eur": 0.0, "anzahl": None,
                "herkunft": None, "fehlt": fehlend,
                "herleitung": "nicht gerechnet — es fehlt: " + ", ".join(fehlend)}
    wohnungen = wohnflaeche_m2 / float(groesse)
    # Aufgerundet: eine Stellplatzpflicht kennt ganze Plaetze, und keine
    # Satzung erlaesst den halben.
    anzahl = math.ceil(wohnungen * float(schluessel))
    return {
        "gerechnet": True,
        "wohnungen": round(wohnungen, 1),
        "anzahl": anzahl,
        "summe_eur": round(anzahl * float(kosten_je), 2),
        "stellplatzschluessel_je_we": schluessel.als_dict(),
        "kosten_je_stellplatz_eur": kosten_je.als_dict(),
        "mittlere_wohnungsgroesse_m2": groesse.als_dict(),
        "herkunft": max([schluessel.herkunft, kosten_je.herkunft, groesse.herkunft],
                        key=lambda h: RANG[h]),
        "herleitung": (f"{wohnflaeche_m2:.0f} m2 WFl / {float(groesse):.0f} m2 = "
                       f"{wohnungen:.1f} Wohnungen x {float(schluessel):.2f} = "
                       f"{anzahl} Stellplaetze x {float(kosten_je):,.0f} EUR"),
        "nicht_modelliert": "Die Bauart der Stellplaetze. Eine Tiefgarage ist "
                            "ein eigener Bauteil: ihre Grundflaeche zaehlt nach "
                            "§ 19 Absatz 4 BauNVO auf die GRZ und kann die "
                            "Huelle einschraenken, ihre Bauzeit verschiebt die "
                            "Finanzierung. Hier steht nur eine Summe.",
    }


def lade_normalherstellungskosten(pfad: Path | None) -> dict | None:
    """Ergebnis von normalherstellungskosten.py."""
    if pfad is None:
        return None
    roh = json.loads(pfad.read_text())
    if roh.get("format") != "firn-normalherstellungskosten":
        raise SystemExit(f"{pfad.name}: erwartet format "
                         f"'firn-normalherstellungskosten', "
                         f"gefunden {roh.get('format')!r}")
    return roh


def baukennwert_ergaenzen(kalk: dict, nhk: dict | None) -> list[str]:
    """Den amtlichen Baukennwert einsetzen — aber nur, wo nichts steht.

    Dieselbe Regel wie beim Immobilienrichtwert: wer eigene Kosten eingetragen
    hat, kennt sein Vorhaben besser als ein Modellwert des Sachwertverfahrens.
    Der eigene Wert gewinnt; die NHK fuellen nur die Luecke. Gemeldet wird
    beides.

    Der Wert aus normalherstellungskosten.py ist bereits **netto und ohne
    Baunebenkosten** — die rechnet jenes Modul in ausgewiesenen Schritten
    heraus. `weitere_kosten.baunebenkosten_anteil` bleibt deshalb unberuehrt
    und wird hier nicht doppelt gezaehlt.
    """
    if not nhk or nhk.get("kg300_400_eur_je_m2_bgf") is None:
        return []
    beschriftung = (f"NHK 2010, Gebäudeart {nhk.get('gebaeudeart')} "
                    f"{nhk.get('bezeichnung')}, Standardstufe "
                    f"{nhk.get('standardstufe')}")
    vorhanden = kalk.get("kg300_400_eur_je_m2_bgf")
    if vorhanden is not None and not vorhanden.fehlt:
        return [f"Die amtlichen Normalherstellungskosten ({beschriftung}) wurden "
                f"nicht eingesetzt: die Kalkulationsgrundlage fuehrt einen eigenen "
                f"Sammelkennwert von {float(vorhanden):,.0f} EUR/m2 BGF. Der eigene "
                f"Wert gilt."]
    belegte = [g for g, v in kalk["kennwerte_je_gewerk"].items() if not v.fehlt]
    if belegte:
        return [f"Die amtlichen Normalherstellungskosten ({beschriftung}) wurden "
                f"nicht eingesetzt: die Kalkulationsgrundlage rechnet bereits mit "
                f"Gewerkswerten ({', '.join(belegte)}). Ein Sammelkennwert daneben "
                f"waere doppelt gerechnet."]
    kalk["kg300_400_eur_je_m2_bgf"] = Wert(
        float(nhk["kg300_400_eur_je_m2_bgf"]), nhk.get("herkunft", "platzhalter"),
        beschriftung, "kg300_400_eur_je_m2_bgf")
    return [f"Kosten der Kostengruppen 300/400 aus den amtlichen "
            f"Normalherstellungskosten: {beschriftung}. "
            + nhk.get("vorbehalt", "")]


def _sammelkosten(kennwert, bgf_m2: float, mengen: dict | None) -> dict:
    """KG 300/400 aus einem Kennwert fuer alle Gewerke.

    Der Einstieg fuer jemanden, der eine Zahl im Kopf hat und keine sieben. Er
    kostet genau das, was er spart: die Gewerke sind nicht unterschieden, die
    `kalkulationstiefe` bleibt 0 %, und welcher Teil der Kosten auf systemisch
    belegte Bauteile entfaellt, sagt dieser Wert nicht. Das steht als Luecke im
    Ergebnis — nicht im Kleingedruckten.
    """
    betrag = bgf_m2 * float(kennwert)
    luecken = ["Ein Sammelkennwert fuer KG 300/400: die Gewerke sind darin nicht "
               "unterschieden. Die Kalkulationstiefe bleibt damit 0 %, und ohne "
               "Gewerksaufteilung laesst sich nicht sagen, welcher Teil der Kosten "
               "auf systemisch belegte Bauteile entfaellt."]
    if mengen is not None:
        luecken.append(f"Ein Mengengeruest liegt vor ({mengen.get('summe_stueck')} Stueck "
                       f"{mengen.get('bauteiltyp_ref')}), bleibt aber ungenutzt: es kann "
                       f"nur ein Gewerk unterlegen, und Gewerke gibt es hier nicht.")
    return {
        "posten": [{"gewerk": "alle Gewerke", "art": "sammel",
                    "betrag_eur": round(betrag, 2), "unterlegt_eur": 0.0,
                    "eur_je_m2_bgf": kennwert.wert, "herkunft": kennwert.herkunft,
                    "quelle": kennwert.quelle,
                    "herleitung": f"{bgf_m2:.1f} m2 BGF x {float(kennwert):.2f} EUR/m2 "
                                  f"— ein Kennwert fuer alle Gewerke"}],
        "gerechnet_eur": 0.0,
        "geschaetzt_eur": round(betrag, 2),
        "unterlegt_eur": 0.0,
        "summe_eur": round(betrag, 2),
        "herkunft": kennwert.herkunft,
        "sammelkennwert": True,
        "luecken": luecken,
    }


def kosten_kg300_400(mengen: dict | None, schichtung: list[dict], kalk: dict,
                     bgf_m2: float) -> dict:
    """Die Kostengruppen 300/400 — und die Frage, was eine Menge hier wert ist.

    Die naheliegende Rechnung ist falsch. Ein Mengengerüst aus der Kubatur kennt
    heute die **Außenwände** des systemisch belegten Gewerks: keine Decken, keine
    Innenwände, keine Gründung. Wer damit den Kennwert für das ganze Gewerk
    ersetzt, rechnet das Gewerk nicht genauer, sondern kleiner — im Beispiel um
    den Faktor 15. Eine unvollständige Menge schlägt einen vollständigen
    Kennwert nicht.

    Deshalb gilt hier: der Kennwert trägt die Summe, die gerechnete Menge
    **unterlegt** ihn. Der unterlegte Anteil ist die `kalkulationstiefe` — die
    einzige ehrliche Fassung des Satzes „echte Gewerke-Kalkulation statt
    Quadratmeter-Pauschale". Wer den Kennwert wirklich ersetzen will, setzt
    `mengenbezug: ersetzt` in der Kalkulationsdatei und trägt die Begründung,
    dass die Menge das Gewerk vollständig abbildet.
    """
    sammel = kalk.get("kg300_400_eur_je_m2_bgf")
    if sammel is not None and not sammel.fehlt:
        return _sammelkosten(sammel, bgf_m2, mengen)

    posten, luecken = [], []
    gewerk_mengen = (mengen or {}).get("gewerk")

    for eintrag in schichtung:
        g = eintrag["gewerk"]
        kennwert = kalk["kennwerte_je_gewerk"].get(g)
        bezug = kalk["mengenbezug"].get(g, "teilmenge")

        # 1. Was die Menge hergibt — falls es eine für dieses Gewerk gibt.
        unterlegt, menge_dict = 0.0, None
        if mengen is not None and g == gewerk_mengen:
            ref = mengen["bauteiltyp_ref"]
            preise = kalk["einheitspreise"].get(ref)
            if preise and not preise["material_eur_je_stueck"].fehlt:
                stueck = mengen["summe_stueck"]
                mat, lohn = preise["material_eur_je_stueck"], preise["lohn_eur_je_stueck"]
                je = float(mat) + float(lohn)
                unterlegt = stueck * je
                menge_dict = {
                    "bauteiltyp_ref": ref, "menge_stueck": stueck,
                    "eur_je_stueck": round(je, 4), "betrag_eur": round(unterlegt, 2),
                    "herkunft": max([mat.herkunft] + ([lohn.herkunft] if not lohn.fehlt else []),
                                    key=lambda x: RANG[x]),
                    "umfang": mengen.get("umfang", "Aussenwaende der Kubatur — ohne Decken, "
                                                   "Innenwaende und Gruendung"),
                    "quelle": "mengengeruest.json (stueckliste.py)",
                    "herleitung": f"{stueck} Stueck x {je:.2f} EUR "
                                  f"(Material {float(mat):.2f} + Lohn {float(lohn):.2f})"}
                if lohn.fehlt:
                    luecken.append(f"{g}: Lohnanteil je Einheit fehlt — unterlegt ist nur das "
                                   f"Material. Die Tiefe ist damit zu niedrig ausgewiesen.")
            else:
                luecken.append(f"{g}: Mengengeruest liegt vor ({mengen['summe_stueck']} Stueck "
                               f"{ref}), aber kein Einheitspreis. Die Menge bleibt ungenutzt.")

        # 2. Was in die Summe geht.
        if bezug == "ersetzt" and menge_dict is not None:
            p = {"gewerk": g, "art": "gerechnet", "betrag_eur": menge_dict["betrag_eur"],
                 "unterlegt_eur": menge_dict["betrag_eur"], "herkunft": menge_dict["herkunft"],
                 "menge": menge_dict, "herleitung": menge_dict["herleitung"]}
            if kennwert is not None and not kennwert.fehlt:
                kennbetrag = bgf_m2 * float(kennwert)
                p["kennwert_vergleich_eur"] = round(kennbetrag, 2)
                if kennbetrag > 0 and menge_dict["betrag_eur"] < 0.5 * kennbetrag:
                    luecken.append(
                        f"**{g}: mengenbezug 'ersetzt', aber die Menge traegt nur "
                        f"{menge_dict['betrag_eur'] / kennbetrag * 100:.0f} % des Kennwerts.** "
                        f"Die Menge bildet {menge_dict['umfang']} ab. Entweder ist der "
                        f"Kennwert falsch oder die Menge unvollstaendig — die Gesamtkosten "
                        f"sind in diesem Fall zu niedrig, nicht genauer.")
        elif kennwert is None or kennwert.fehlt:
            p = {"gewerk": g, "art": "offen", "betrag_eur": 0.0, "unterlegt_eur": 0.0,
                 "herkunft": "nicht_ableitbar",
                 "herleitung": "kein Kennwert angegeben — zaehlt als 0"}
            if menge_dict is not None:
                p["menge"] = menge_dict
            luecken.append(f"{g}: kein Kennwert. Das Gewerk fehlt in der Kostensumme "
                           f"vollstaendig; die Gesamtkosten sind zu niedrig.")
        else:
            kennbetrag = bgf_m2 * float(kennwert)
            p = {"gewerk": g, "art": "unterlegt" if menge_dict else "geschaetzt",
                 "betrag_eur": round(kennbetrag, 2),
                 "unterlegt_eur": round(min(unterlegt, kennbetrag), 2),
                 "eur_je_m2_bgf": kennwert.wert, "herkunft": kennwert.herkunft,
                 "quelle": kennwert.quelle,
                 "herleitung": f"{bgf_m2:.1f} m2 BGF x {float(kennwert):.2f} EUR/m2"}
            if menge_dict is not None:
                p["menge"] = menge_dict
                anteil = menge_dict["betrag_eur"] / kennbetrag if kennbetrag else 0.0
                p["unterlegt_anteil"] = round(min(anteil, 1.0), 4)
                p["herleitung"] += (f", davon {menge_dict['betrag_eur']:,.0f} EUR "
                                    f"({anteil * 100:.0f} %) aus Mengen unterlegt")
                if anteil > 1.0:
                    luecken.append(
                        f"**{g}: die gerechnete Menge uebersteigt den Kennwert um "
                        f"{(anteil - 1) * 100:.0f} %.** Einer der beiden Werte stimmt nicht. "
                        f"Solange das nicht geklaert ist, traegt der Kennwert die Summe und "
                        f"die Tiefe wird bei 100 % gekappt.")
        posten.append(p)

    posten.sort(key=lambda p: gewerke_modul.GEWERKE.index(p["gewerk"]))
    s_ger = sum(p["betrag_eur"] for p in posten if p["art"] == "gerechnet")
    s_ges = sum(p["betrag_eur"] for p in posten if p["art"] != "gerechnet")
    beteiligt = [p["herkunft"] for p in posten if p["betrag_eur"] > 0]
    return {
        "posten": posten,
        "gerechnet_eur": round(s_ger, 2),
        "geschaetzt_eur": round(s_ges, 2),
        "unterlegt_eur": round(sum(p.get("unterlegt_eur", 0.0) for p in posten), 2),
        "summe_eur": round(s_ger + s_ges, 2),
        "herkunft": max(beteiligt, key=lambda h: RANG[h]) if beteiligt else "nicht_ableitbar",
        "luecken": luecken,
    }


def rechne(kennzahlen_variante: dict, mengen: dict | None, schichtung: list[dict],
           kalk: dict, brw: dict | None = None) -> dict:
    """Die Rückwärtsrechnung. Alles in Euro, alles mit Herkunft."""
    kz = kennzahlen_variante["kennzahlen"]
    bgf = float(kz["bgf_m2"])
    grundstueck_m2 = float(kz["grundstueck_m2"])
    e, wk, enk = kalk["erloes"], kalk["weitere_kosten"], kalk["erwerbsnebenkosten"]
    hinweise: list[str] = []

    def w(ast: dict, name: str, ersatz: float | None = None) -> Wert:
        if name in ast:
            return ast[name]
        return Wert(ersatz, "nicht_ableitbar" if ersatz is None else "platzhalter",
                    "nicht angegeben", name)

    # --- Erlös -------------------------------------------------------------
    faktor = w(e, "wohnflaeche_je_bgf")
    wfl = bgf * float(faktor)
    if faktor.fehlt:
        hinweise.append("**Kein Faktor BGF → Wohnfläche.** Ohne ihn ist die verkaufbare "
                        "Fläche unbekannt und der Erlös null. Der Faktor ist keine Konstante — "
                        "er hängt an Grundriss, Erschließungsanteil und DIN-277-Abgrenzung.")

    if kalk["verwertung"] == "verkauf":
        preis = w(e, "verkaufspreis_eur_je_m2_wfl")
        brutto = wfl * float(preis)
        erloesweg = {"art": "verkauf", "kennwert": preis.als_dict(),
                     "wohnflaeche_m2": round(wfl, 1),
                     "herleitung": f"{wfl:.1f} m2 WFl x {float(preis):.2f} EUR/m2"}
        erloes_herkunft = max([faktor.herkunft, preis.herkunft], key=lambda h: RANG[h])
    else:
        rohertrag = w(e, "jahresrohertrag_eur_je_m2_wfl")
        vervielf = w(e, "rohertragsvervielfaeltiger")
        bwk = w(e, "bewirtschaftungskosten_anteil", 0.0)
        jahr = wfl * float(rohertrag) * (1.0 - float(bwk))
        brutto = jahr * float(vervielf)
        erloesweg = {"art": "halten", "kennwert": rohertrag.als_dict(),
                     "vervielfaeltiger": vervielf.als_dict(),
                     "bewirtschaftungskosten_anteil": bwk.als_dict(),
                     "wohnflaeche_m2": round(wfl, 1),
                     "jahresreinertrag_eur": round(jahr, 2),
                     "herleitung": f"{wfl:.1f} m2 x {float(rohertrag):.2f} EUR/m2/a "
                                   f"x (1 - {float(bwk):.3f}) x {float(vervielf):.1f}"}
        erloes_herkunft = max([faktor.herkunft, rohertrag.herkunft, vervielf.herkunft],
                              key=lambda h: RANG[h])
        hinweise.append("**Haltefall gerechnet.** Der Ertragswert aus Kaltmiete ersetzt den "
                        "Verkaufserlös. Ein Vervielfältiger ist eine Marktmeinung, kein "
                        "Rechenwert — er gehört begründet, nicht gesetzt.")

    vertrieb_satz = w(e, "vertriebskosten_anteil", 0.0)
    vertrieb = brutto * float(vertrieb_satz)
    netto_erloes = brutto - vertrieb

    # --- Kosten ------------------------------------------------------------
    kg34 = kosten_kg300_400(mengen, schichtung, kalk, bgf)
    kg12 = grundstueck_m2 * float(w(wk, "kg100_200_eur_je_m2_grundstueck", 0.0))
    kg5 = kg34["summe_eur"] * float(w(wk, "kg500_anteil_kg300_400", 0.0))
    kg6 = float(w(wk, "kg600_eur", 0.0))
    # Stellplaetze zaehlen zum Bauwerk und tragen deshalb Baunebenkosten und
    # Finanzierung mit. Sie stehen neben KG 500 und nicht darin: die
    # Aussenanlagen fuehren sie seit diesem Stand nicht mehr, sonst waeren sie
    # zweimal in der Summe.
    stellplaetze = _stellplaetze(kalk, wfl)
    bauwerk = kg12 + kg34["summe_eur"] + kg5 + kg6 + stellplaetze["summe_eur"]
    kg7 = bauwerk * float(w(wk, "baunebenkosten_anteil", 0.0))
    herstellung = bauwerk + kg7
    finanzierung = herstellung * float(w(wk, "finanzierung_anteil", 0.0))
    kosten_ohne_gewinn = herstellung + finanzierung + vertrieb

    gewinn_satz = w(wk, "wagnis_gewinn_anteil", 0.0)
    bezug = kalk["wagnis_gewinn_bezug"]
    gewinn = (kosten_ohne_gewinn if bezug == "kosten" else brutto) * float(gewinn_satz)

    # --- Residuum ----------------------------------------------------------
    residuum = netto_erloes - (herstellung + finanzierung) - gewinn
    enk_satz, enk_herkunft = _summiere(list(enk.values()))
    if residuum > 0:
        grundstueck_max = residuum / (1.0 + enk_satz)
        nebenkosten = grundstueck_max * enk_satz
    else:
        # Ein negatives Residuum ist kein negativer Grundstueckspreis. Es heisst:
        # das Projekt traegt bei diesen Ansaetzen ueberhaupt kein Grundstueck.
        grundstueck_max, nebenkosten = 0.0, 0.0
        hinweise.append(
            f"**Das Projekt trägt bei diesen Ansätzen kein Grundstück.** Das Residuum liegt "
            f"bei {residuum:,.0f} {kalk['waehrung']} — die Kosten samt Gewinnanspruch "
            f"übersteigen den Erlös, bevor das Grundstück überhaupt bezahlt ist. Der "
            f"tragbare Preis ist 0, nicht negativ.")

    beteiligte = [erloes_herkunft, kg34["herkunft"], vertrieb_satz.herkunft,
                  gewinn_satz.herkunft] + [v.herkunft for v in wk.values()
                                           if isinstance(v, Wert) and not v.fehlt]
    if enk:
        beteiligte.append(enk_herkunft)
    if stellplaetze["gerechnet"]:
        beteiligte.append(stellplaetze["herkunft"])
    gesamt_herkunft = max(beteiligte, key=lambda h: RANG[h])

    # --- Die Zahl, die nicht gedruckt werden darf --------------------------
    # Ein Residualwert ist die Differenz zweier grosser Zahlen. Fehlt die
    # Kostenseite ganz, ist das Ergebnis nicht "vorsichtig geschaetzt", sondern
    # die groesstmoegliche Zahl, die dieses Werkzeug ueberhaupt ausgeben kann —
    # und sie steht dann fett auf der Seite, waehrend die Herkunft im
    # Kleingedruckten steht. Beobachtet am 26.09.2026: ohne Kostenkennwert
    # meldete derselbe Lauf 16,1 Mio. EUR, mit amtlichem Kostenkennwert
    # 10,7 Mio. Wer nur die erste Zahl liest, liest das Gegenteil einer
    # vorsichtigen Auskunft.
    #
    # Deshalb: keine Kostenseite, keine Zahl. Der Grund tritt an ihre Stelle.
    # Eine fehlende Stellplatzsumme ist keine Null, sondern eine Luecke — und
    # eine grosse. Ein Platz kostet zwischen ebenerdig und Tiefgarage eine
    # Groessenordnung, und die Summe traegt Baunebenkosten, Finanzierung und
    # Gewinnanspruch mit: am Beispiellauf sind 28 Plaetze zu 35.000 EUR nicht
    # 980.000 EUR, sondern 1,29 Mio. weniger tragbarer Grundstueckspreis — mehr
    # als die Haelfte der Zahl, die ohne sie dort steht. Deshalb steht der
    # Hinweis an jedem Lauf, der ueberhaupt eine Zahl druckt, und nicht nur an
    # dem, bei dem jemand schon angefangen hat, die Felder zu fuellen.
    ohne_kosten = kg34["summe_eur"] <= 0
    if not stellplaetze["gerechnet"] and not ohne_kosten:
        fehlt = stellplaetze.get("fehlt") or []
        weg = ("Die mittlere Wohnungsgröße führen die Grundstücksmarktdaten "
               "NRW je Gemeinde (`--grundstuecksmarktdaten`); "
               if "mittlere Wohnungsgröße" in fehlt else "")
        hinweise.append(
            "**Diese Rechnung enthält keine Stellplatzkosten.** Es fehlt: "
            + ", ".join(fehlt) + ". " + weg + "den Schlüssel nennt die "
            "Stellplatzsatzung der Gemeinde (§ 48 BauO NRW 2018), den Preis je "
            "Platz ein Angebot oder der Ablösebetrag derselben Satzung. "
            "Solange die Position fehlt, ist der tragbare Grundstückspreis "
            "insoweit zu hoch — und zwar nicht um die Bausumme, sondern um "
            "sie samt Baunebenkosten, Finanzierung und Gewinnanspruch.")
    if ohne_kosten:
        grundstueck_max, nebenkosten = None, 0.0
        gesamt_herkunft = "nicht_ableitbar"
        hinweise.insert(0,
            "**Kein tragbarer Grundstückspreis — die Kostenseite ist leer.** Für die "
            "Kostengruppen 300/400 liegt weder ein Kennwert noch ein Mengengerüst vor. "
            "Ein Residualwert ist die Differenz zweier großer Zahlen; ohne Kosten wäre "
            "das Ergebnis nicht vorsichtig, sondern das höchstmögliche — und damit die "
            "irreführendste Zahl, die dieses Werkzeug ausgeben kann. Sie wird deshalb "
            "nicht ausgegeben. Es fehlt: ein Sammelkennwert "
            "`kg300_400_eur_je_m2_bgf`, Kennwerte je Gewerk oder die amtlichen "
            "Normalherstellungskosten (`--normalherstellungskosten`).")

    # --- Abbruch (DR-0029 2.2, Nachtrag 19.10.2026, #130) -------------------
    # Ein eigener Posten, nur wenn ein Abbruch Teil des Szenarios ist — oder
    # die Wahl fehlt (dann die strengere Lesart). Beziffert wird er nicht: es
    # gibt keinen Kennwert (BKI-Altbaubaende fehlen, #90), und eine
    # erfundene Spanne waere eine Wertaussage ohne Grundlage (DR-0027
    # Auflage 4; Entscheid des Gruenders 24.10.2026). Wie bei den
    # Stellplaetzen ist der tragbare Preis dann insoweit zu hoch.
    bk = kz.get("bestand") or {}
    abbruch = None
    if bk.get("abbruch"):
        abbruch = {"betrag_eur": None, "herkunft": "nicht_ableitbar",
                   "grund": ("Ersatzneubau" if bk.get("umgang") == "ersatzneubau"
                             else "bestand_umgang nicht gewählt — strengere Lesart"),
                   "warum": "kein Kennwert für Abbruch (BKI-Altbaubände fehlen, #90)"}
        hinweise.append(
            "**Abbruchkosten sind nicht beziffert.** "
            + ("Die Variante ist ein Ersatzneubau; der Bestand wird abgebrochen. "
               if bk.get("umgang") == "ersatzneubau" else
               "Die Variante sagt nicht, was mit dem Bestand geschieht; gerechnet wird "
               "die strengere Lesart, und zu der gehört der Abbruch. ")
            + "Ein Kennwert fehlt — der tragbare Grundstückspreis ist insoweit zu hoch, "
              "um die Abbruchkosten samt Baunebenkosten, Finanzierung und "
              "Gewinnanspruch. Steckt der Abbruch schon im Kennwert für KG 100/200, "
              "steht er dort.")

    # --- Kalkulationstiefe -------------------------------------------------
    unterlegt = kg34["unterlegt_eur"]
    tiefe = {
        "unterlegt_eur": unterlegt,
        "anteil_an_kg300_400": round(unterlegt / kg34["summe_eur"], 4)
                               if kg34["summe_eur"] else 0.0,
        "anteil_an_gesamtkosten": round(unterlegt / kosten_ohne_gewinn, 4)
                                  if kosten_ohne_gewinn else 0.0,
        "bedeutung": "Anteil der Kostensumme, der durch Mengen mal Einheitspreis unterlegt "
                     "ist. Der Rest steht auf einem Kennwert je Quadratmeter — also auf "
                     "einer Pauschale. Das ist die pruefbare Fassung des Satzes "
                     "'echte Gewerke-Kalkulation statt Quadratmeter-Pauschale'.",
        "je_gewerk": {p["gewerk"]: p.get("unterlegt_anteil", 1.0 if p["art"] == "gerechnet"
                                         else 0.0) for p in kg34["posten"]},
    }

    ergebnis = {
        "format": FORMAT_ERGEBNIS,
        "version": "0.1",
        "datenklasse": kalk["datenklasse"],
        "waehrung": kalk["waehrung"],
        "variante": kennzahlen_variante["name"],
        "grundlage": {
            "bgf_m2": round(bgf, 1),
            "grundstueck_m2": round(grundstueck_m2, 1),
            "geschossflaeche_m2": kz.get("geschossflaeche_m2"),
            "kalkulation": {"datei": kalk["datei"], "stand": kalk["stand"],
                            "sha256": kalk["sha256"],
                            "datenklasse": kalk["datenklasse"]},
            "mengengeruest": ({"bauteiltyp_ref": mengen["bauteiltyp_ref"],
                               "gewerk": mengen["gewerk"],
                               "summe_stueck": mengen["summe_stueck"]} if mengen else None),
        },
        "erloes": {
            **erloesweg,
            "brutto_eur": round(brutto, 2),
            "vertriebskosten_eur": round(vertrieb, 2),
            "vertriebskosten_anteil": vertrieb_satz.als_dict(),
            "netto_eur": round(netto_erloes, 2),
            "herkunft": erloes_herkunft,
        },
        "kosten": {
            "kg100_200_eur": round(kg12, 2),
            "kg300_400": kg34,
            "kg500_eur": round(kg5, 2),
            "kg600_eur": round(kg6, 2),
            "stellplaetze": stellplaetze,
            "abbruch": abbruch,
            "kg700_baunebenkosten_eur": round(kg7, 2),
            "herstellungskosten_eur": round(herstellung, 2),
            "finanzierung_eur": round(finanzierung, 2),
            "summe_ohne_gewinn_eur": round(kosten_ohne_gewinn, 2),
        },
        "wagnis_und_gewinn": {"betrag_eur": round(gewinn, 2),
                             "anteil": gewinn_satz.als_dict(), "bezug": bezug},
        "residuum_eur": round(residuum, 2),
        "erwerbsnebenkosten": {"satz": round(enk_satz, 4), "herkunft": enk_herkunft,
                               "betrag_eur": round(nebenkosten, 2),
                               "posten": {k: v.als_dict() for k, v in enk.items()}},
        "grundstueck_max_eur": None if grundstueck_max is None
                               else round(grundstueck_max, 2),
        "grundstueck_max_eur_je_m2": (None if grundstueck_max is None or not grundstueck_m2
                                      else round(grundstueck_max / grundstueck_m2, 2)),
        "kalkulationstiefe": tiefe,
        "herkunft": gesamt_herkunft,
    }

    if brw and grundstueck_max is not None:
        ergebnis["bodenrichtwert"] = _vergleich(brw, grundstueck_m2, grundstueck_max)

    ergebnis["hinweise"] = hinweise + kg34["luecken"]
    ergebnis["vorbehalt"] = _vorbehalt(gesamt_herkunft, tiefe)
    return ergebnis


def _vergleich(brw: dict, grundstueck_m2: float, grundstueck_max: float) -> dict:
    """Was das Grundstück nach Bodenrichtwert kostet, gegen das, was es darf.

    Liegen mehrere Richtwertzonen am Punkt, ist der Maßstab **eine Spanne**.
    In BORIS überlappen Zonen nach wertrelevanter Geschossigkeit: dieselbe Lage
    trägt bei drei Geschossen einen höheren Bodenwert als bei zweien. Gerechnet
    wird gegen die Zone, die zur Studie passt — aber wer nur diese eine Zahl
    zeigt, verschweigt, dass dichteres Planen **beide** Seiten der Rechnung hebt
    und der Spielraum damit nicht monoton in der Dichte ist.
    """
    wert = brw.get("brw_eur_je_m2")
    if wert is None:
        return {"verfuegbar": False, "hinweis": "Bodenrichtwert ohne Wert"}
    kaufpreis = float(wert) * grundstueck_m2

    zonen = []
    for z in brw.get("zonen_am_punkt") or []:
        if z.get("brw_eur_je_m2") is None:
            continue
        preis = float(z["brw_eur_je_m2"]) * grundstueck_m2
        zonen.append({
            "zone": z.get("zone"), "brw_eur_je_m2": z["brw_eur_je_m2"],
            "geschosszahl": z.get("geschosszahl"),
            "geschossflaechenzahl": z.get("geschossflaechenzahl"),
            "grundstueck_eur": round(preis, 2),
            "spielraum_eur": round(grundstueck_max - preis, 2),
            "gewaehlt": str(z.get("zone")) == str(brw.get("zone")),
        })

    raus = {
        "verfuegbar": True,
        "brw_eur_je_m2": wert,
        "stichtag": brw.get("stichtag"),
        "zone": brw.get("zone"),
        "zonenwahl": brw.get("zonenwahl"),
        "herkunft": brw.get("herkunft"),
        "quelle": brw.get("quelle", {}).get("dienst") or brw.get("quelle", {}).get("datei"),
        "grundstueck_zum_brw_eur": round(kaufpreis, 2),
        "spielraum_eur": round(grundstueck_max - kaufpreis, 2),
        "spielraum_anteil": round((grundstueck_max - kaufpreis) / kaufpreis, 4)
                            if kaufpreis else None,
        "vorbehalt": "Der Bodenrichtwert ist ein Lagewert für ein Richtwertgrundstück, "
                     "kein Kaufpreis. Zuschnitt, Erschließungszustand, Altlasten und die "
                     "tatsächliche Ausnutzbarkeit weichen davon ab (§ 196 BauGB).",
    }
    if brw.get("veraenderung_anteil") is not None:
        raus["vorwert_eur_je_m2"] = brw.get("vorwert_eur_je_m2")
        raus["vorwert_stichtag"] = brw.get("vorwert_stichtag")
        raus["veraenderung_anteil"] = brw["veraenderung_anteil"]
    if len(zonen) > 1:
        raus["zonen"] = zonen
        raus["spielraum_spanne_eur"] = [min(z["spielraum_eur"] for z in zonen),
                                        max(z["spielraum_eur"] for z in zonen)]
    return raus


def _vorbehalt(herkunft: str, tiefe: dict) -> str:
    teile = []
    if HK.braucht_vorbehalt(herkunft):
        teile.append("Mindestens ein Kennwert dieser Rechnung ist nicht belegt "
                     f"(schwächste Herkunft: {herkunft}). Das Ergebnis taugt zum Vergleich "
                     "zweier Varianten, nicht als Zahl nach außen und nicht als Grundlage "
                     "einer Kaufentscheidung.")
    if tiefe["anteil_an_gesamtkosten"] < 0.2:
        teile.append(f"Durch echte Mengen unterlegt sind "
                     f"{tiefe['anteil_an_gesamtkosten'] * 100:.1f} % der Kosten. Der Rest steht "
                     f"auf Kennwerten je Quadratmeter — diese Rechnung ist überwiegend eine "
                     f"Pauschale, auch wenn ein Mengengerüst daneben liegt. Das ist kein "
                     f"Mangel dieses Moduls, sondern der Stand der Kette.")
    teile.append("Wirtschaftlichkeitsrechnung, kein Verkehrswertgutachten nach ImmoWertV "
                 "und keine Anlageberatung.")
    return " ".join(teile)


def vorschau_daten(kalk: dict, brw: dict | None = None,
                   schichtung: list[dict] | None = None) -> dict:
    """Die Kennwerte in der Form, die eine Browser-Vorschau lesen kann.

    Reine Zahlen statt `Wert`-Objekte, Herkunft je Wert daneben. Der
    Mengengerüst-Teil fehlt bewusst: beim Schieben der Regler gibt es kein
    Mengengerüst, und ein Wert, der aus einer veralteten Menge stammt, waere
    schlimmer als keiner. Die Vorschau rechnet deshalb den Kennwertpfad — genau
    das, was `residualwert.py` ohne `--mengengeruest` auch rechnet, damit die
    Kreuzprüfung nach DR-0021 Gleiches mit Gleichem vergleicht.
    """
    def paar(w):
        return None if w is None else {"wert": w.wert, "herkunft": w.herkunft,
                                       "quelle": w.quelle}

    return {
        "format": "firn-wirtschaft-vorschau", "version": "0.1",
        "datenklasse": kalk["datenklasse"],
        "kalkulation": {"datei": kalk["datei"], "sha256": kalk["sha256"],
                        "stand": kalk["stand"]},
        "verwertung": kalk["verwertung"],
        "wagnis_gewinn_bezug": kalk["wagnis_gewinn_bezug"],
        "erloes": {k: paar(v) for k, v in kalk["erloes"].items()},
        "kennwerte_je_gewerk": {k: paar(v) for k, v in kalk["kennwerte_je_gewerk"].items()},
        "weitere_kosten": {k: paar(v) for k, v in kalk["weitere_kosten"].items()},
        "erwerbsnebenkosten": {k: paar(v) for k, v in kalk["erwerbsnebenkosten"].items()},
        "gewerke": [{"gewerk": e["gewerk"], "zustand": e["zustand"]}
                    for e in (schichtung or [])],
        "bodenrichtwert": ({"brw_eur_je_m2": brw.get("brw_eur_je_m2"),
                            "zone": brw.get("zone"), "stichtag": brw.get("stichtag"),
                            "herkunft": brw.get("herkunft"),
                            "zonen_am_punkt": brw.get("zonen_am_punkt"),
                            "veraenderung_anteil": brw.get("veraenderung_anteil")}
                           if brw else None),
        "vorbehalt": "Vorschau ohne Mengengeruest — die Kalkulationstiefe steht erst "
                     "nach dem Export fest (stueckliste.py, dann residualwert.py).",
    }


# ----------------------------------------------------------------- Spanne ---

def spanne(kennzahlen_variante: dict, mengen: dict | None, schichtung: list[dict],
           kalk: dict, ausschlag: float = 0.10) -> list[dict]:
    """Eine Zahl ist hier eine Lüge. Erlös und Kosten je ±x % variieren.

    Der maximal tragbare Grundstückspreis ist die Differenz zweier großer Zahlen
    und reagiert deshalb um ein Vielfaches heftiger als die Eingaben. Wer das
    nicht zeigt, verkauft Scheingenauigkeit.
    """
    import copy
    raus = []
    for name, f_erloes, f_kosten in (
            ("ungünstig", 1.0 - ausschlag, 1.0 + ausschlag),
            ("Ansatz", 1.0, 1.0),
            ("günstig", 1.0 + ausschlag, 1.0 - ausschlag)):
        k = copy.deepcopy(kalk)
        for feld in ("verkaufspreis_eur_je_m2_wfl", "jahresrohertrag_eur_je_m2_wfl"):
            v = k["erloes"].get(feld)
            if v is not None and v.wert is not None:
                v.wert *= f_erloes
        for g, v in k["kennwerte_je_gewerk"].items():
            if v.wert is not None:
                v.wert *= f_kosten
        for ref, preise in k["einheitspreise"].items():
            for v in preise.values():
                if v.wert is not None:
                    v.wert *= f_kosten
        e = rechne(kennzahlen_variante, mengen, schichtung, k)
        raus.append({"fall": name, "faktor_erloes": round(f_erloes, 3),
                     "faktor_kosten": round(f_kosten, 3),
                     "grundstueck_max_eur": e["grundstueck_max_eur"],
                     "grundstueck_max_eur_je_m2": e["grundstueck_max_eur_je_m2"]})
    return raus


def bewerte_spanne(e: dict, spannen: list[dict]) -> list[str]:
    """Die eigentliche Antwort auf die Frage nach der Wirtschaftlichkeit steht in der Spanne.

    Wenn der Kaufpreis nach Bodenrichtwert innerhalb der Spanne liegt, ist die
    Frage nicht beantwortet — dann entscheidet nicht die Rechnung, sondern die
    Wahl der Kennwerte. Das zu sagen ist der ganze Sinn dieser Prüfung.
    """
    h = []
    unten = min(s["grundstueck_max_eur"] for s in spannen)
    oben = max(s["grundstueck_max_eur"] for s in spannen)
    ansatz = e["grundstueck_max_eur"]
    if ansatz > 0 and (oben - unten) / ansatz > 1.0:
        h.append(f"**Die Spanne ist breiter als das Ergebnis.** Zehn Prozent auf Erlös und "
                 f"Kosten verschieben den tragbaren Grundstückspreis von "
                 f"{_tsd(unten)} auf {_tsd(oben)} {e['waehrung']}. Der Ansatzwert ist ein "
                 f"Punkt in dieser Spanne, keine Prognose.")
    b = e.get("bodenrichtwert") or {}
    if b.get("zonen"):
        spanne_zonen = b["spielraum_spanne_eur"]
        if spanne_zonen[0] < 0 < spanne_zonen[1]:
            h.append(
                "**Die Wahl der Richtwertzone entscheidet über das Vorzeichen.** Am Punkt "
                "liegen mehrere Zonen, die sich in der zulässigen Dichte unterscheiden; "
                "gegen die eine trägt das Projekt das Grundstück, gegen die andere nicht. "
                "Dichter planen hebt beide Seiten der Rechnung — der Spielraum ist nicht "
                "monoton in der Dichte.")
    if b.get("veraenderung_anteil") is not None and b["veraenderung_anteil"] < -0.05:
        h.append(f"**Der Bodenwert dieser Lage ist gefallen**, um "
                 f"{abs(b['veraenderung_anteil']) * 100:.1f} % seit dem Vorwert "
                 f"({b.get('vorwert_stichtag')}). Wer mit steigenden Bodenwerten rechnet, "
                 f"rechnet hier gegen die amtliche Reihe.")
    if b.get("verfuegbar"):
        kaufpreis = b["grundstueck_zum_brw_eur"]
        if unten <= kaufpreis <= oben:
            h.append(f"**Die Frage \u201eLohnt sich das?\u201c ist hier nicht beantwortet.** Der "
                     f"Kaufpreis zum Bodenrichtwert ({_tsd(kaufpreis)} {e['waehrung']}) liegt "
                     f"innerhalb der Spanne. Über das Vorzeichen entscheidet damit nicht die "
                     f"Rechnung, sondern die Wahl der Kennwerte. Belastbar wird das erst, "
                     f"wenn Erlös- und Kostenkennwerte eine bessere Herkunft als "
                     f"\u201e{e['herkunft']}\u201c tragen.")
        elif kaufpreis < unten:
            h.append(f"**Das Projekt trägt den Bodenrichtwert in allen drei Fällen.** Auch im "
                     f"ungünstigen Fall bleibt der tragbare Preis über dem Kaufpreis zum "
                     f"Bodenrichtwert. Das ist ein belastbares Vorzeichen — sein Betrag ist "
                     f"es nicht.")
        else:
            h.append(f"**Das Projekt trägt den Bodenrichtwert in keinem der drei Fälle.** "
                     f"Selbst günstig gerechnet liegt der tragbare Preis unter dem Kaufpreis "
                     f"zum Bodenrichtwert. Das ist der Befund, der vor den Notartermin gehört.")
    return h


# ----------------------------------------------------------------- Bericht --

def _tsd(zahl: float | None, nachkomma: int = 0) -> str:
    # Keine Zahl ist keine Null. Ein Gedankenstrich sagt das, eine 0 nicht.
    if zahl is None:
        return "—"
    return f"{zahl:,.{nachkomma}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def bericht(e: dict, spannen: list[dict] | None = None) -> str:
    w = e["waehrung"]
    z = [f"Residualwert — Variante {e['variante']}", "=" * 64]
    g = e["grundlage"]
    z.append(f"  {_tsd(g['bgf_m2'], 1)} m2 BGF auf {_tsd(g['grundstueck_m2'], 1)} m2 Grundstueck"
             + (f", Mengengeruest {_tsd(g['mengengeruest']['summe_stueck'])} Stueck "
                f"{g['mengengeruest']['gewerk']}" if g["mengengeruest"] else
                ", ohne Mengengeruest"))
    er = e["erloes"]
    z += ["", f"  Erlös ({er['art']}) ueber {_tsd(er['wohnflaeche_m2'], 1)} m2 Wohnflaeche",
          f"    brutto                     {_tsd(er['brutto_eur']):>16} {w}",
          f"    ./. Vertrieb               {_tsd(-er['vertriebskosten_eur']):>16} {w}",
          f"    = netto                    {_tsd(er['netto_eur']):>16} {w}   "
          f"[{er['herkunft']}]"]
    k, kg = e["kosten"], e["kosten"]["kg300_400"]
    z += ["", "  Kosten                            Betrag   unterlegt  Herleitung"]
    for p in kg["posten"]:
        marke = {"gerechnet": "[x]", "unterlegt": "[+]", "geschaetzt": "[~]",
                 "offen": "[!]", "sammel": "[=]"}[p["art"]]
        tief = (f"{p['unterlegt_anteil'] * 100:3.0f} %" if "unterlegt_anteil" in p
                else ("100 %" if p["art"] == "gerechnet" else "   -"))
        z.append(f"    {marke} {p['gewerk']:<14}{_tsd(p['betrag_eur']):>13} {w}   "
                 f"{tief}   {p['herleitung'][:40]}")
    z += [f"        KG 300/400             {_tsd(kg['summe_eur']):>16} {w}   "
          f"[{kg['herkunft']}]",
          f"        KG 100/200             {_tsd(k['kg100_200_eur']):>16} {w}",
          f"        KG 500 / 600           {_tsd(k['kg500_eur'] + k['kg600_eur']):>16} {w}",
          (f"        Stellplaetze           "
           f"{_tsd(k['stellplaetze']['summe_eur']):>16} {w}   "
           f"{k['stellplaetze']['anzahl']} Stk  "
           f"[{k['stellplaetze']['herkunft']}]"
           if k.get("stellplaetze", {}).get("gerechnet") else
           f"        Stellplaetze           {'-':>16}       "
           f"{k.get('stellplaetze', {}).get('herleitung', '')[:52]}"),
          f"        KG 700 Baunebenkosten  {_tsd(k['kg700_baunebenkosten_eur']):>16} {w}",
          f"        Finanzierung           {_tsd(k['finanzierung_eur']):>16} {w}",
          f"    = Kosten ohne Gewinn       {_tsd(k['summe_ohne_gewinn_eur']):>16} {w}"]
    gw = e["wagnis_und_gewinn"]
    z += ["", f"    ./. Wagnis und Gewinn      {_tsd(-gw['betrag_eur']):>16} {w}   "
              f"({(gw['anteil']['wert'] or 0) * 100:.1f} % auf {gw['bezug']})",
          f"    = Residuum                 {_tsd(e['residuum_eur']):>16} {w}",
          f"    ./. Erwerbsnebenkosten     {_tsd(-e['erwerbsnebenkosten']['betrag_eur']):>16} {w}"
          f"   ({e['erwerbsnebenkosten']['satz'] * 100:.1f} %)",
          "", "  MAXIMAL TRAGBARER GRUNDSTUECKSPREIS",
          (f"    {_tsd(e['grundstueck_max_eur']):>18} {w}"
           + (f"   =  {_tsd(e['grundstueck_max_eur_je_m2'], 2)} {w}/m2"
              if e["grundstueck_max_eur_je_m2"] is not None else "")
           if e["grundstueck_max_eur"] is not None else
           "    keine Auskunft — die Kostenseite ist leer"),
          f"    Herkunft der Rechnung: {e['herkunft']}"]

    t = e["kalkulationstiefe"]
    z += ["", f"  Kalkulationstiefe: {t['anteil_an_kg300_400'] * 100:5.1f} % der KG 300/400 und "
              f"{t['anteil_an_gesamtkosten'] * 100:.1f} % der Gesamtkosten sind durch echte "
              f"Mengen unterlegt.", "    Der Rest steht auf Kennwerten je Quadratmeter."]

    if e.get("bodenrichtwert", {}).get("verfuegbar"):
        b = e["bodenrichtwert"]
        z += ["", f"  Bodenrichtwert {_tsd(b['brw_eur_je_m2'], 2)} {w}/m2 "
                  f"(Stichtag {b['stichtag']}, {b['herkunft']})"
                  + (f", Vorwert {_tsd(b['vorwert_eur_je_m2'], 2)} zum "
                     f"{b.get('vorwert_stichtag')} ({b['veraenderung_anteil'] * 100:+.1f} %)"
                     if b.get("veraenderung_anteil") is not None else ""),
              f"    Grundstueck zum BRW        {_tsd(b['grundstueck_zum_brw_eur']):>16} {w}",
              f"    Spielraum                  {_tsd(b['spielraum_eur']):>16} {w}"
              + (f"   ({b['spielraum_anteil'] * 100:+.1f} %)"
                 if b["spielraum_anteil"] is not None else "")]
        if b.get("zonen"):
            z.append(f"    {len(b['zonen'])} Zonen am Punkt — der Massstab ist eine Spanne:")
            for zn in b["zonen"]:
                marke = "->" if zn["gewaehlt"] else "  "
                dichte = " ".join(str(x) for x in
                                  (zn.get("geschosszahl"), zn.get("geschossflaechenzahl"))
                                  if x not in (None, ""))
                z.append(f"      {marke} Zone {zn['zone']:<8} {_tsd(zn['brw_eur_je_m2'], 2):>10} "
                         f"{w}/m2  Dichte {dichte:<8} Spielraum "
                         f"{_tsd(zn['spielraum_eur']):>14} {w}")

    if spannen:
        z += ["", "  Spanne (Erlös und Kosten je 10 %)"]
        for s in spannen:
            z.append(f"    {s['fall']:<10} {_tsd(s['grundstueck_max_eur']):>16} {w}"
                     + (f"   {_tsd(s['grundstueck_max_eur_je_m2'], 2):>10} {w}/m2"
                        if s["grundstueck_max_eur_je_m2"] is not None else ""))

    if e["hinweise"]:
        z += ["", "  Offene Punkte"]
        for h in e["hinweise"]:
            z.append("    - " + h.replace("**", ""))
    z += ["", "  " + e["vorbehalt"]]
    return "\n".join(z)


# -------------------------------------------------------------------- CLI ---

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kennzahlen", nargs="?", help="kennzahlen.json aus kennzahlen.py")
    p.add_argument("--variante", help="Name der Variante (Standard: erste)")
    p.add_argument("--kalkulation", default="kalkulation.k2.json",
                   help="Kennwerte und Preise — K2, nicht im Repo")
    p.add_argument("--mengengeruest", help="mengengeruest.json aus stueckliste.py")
    p.add_argument("--gewerke", default=None,
                   help="Gewerke-Schichtung (firn-gewerke). Ohne Angabe wird die\n"
                        "Datei neben der Kalkulationsgrundlage gesucht; fehlt sie "
                        "auch dort, gilt jedes Gewerk als offen.")
    p.add_argument("--bodenrichtwert", help="bodenrichtwert.json aus site-context")
    p.add_argument("--immobilienrichtwert", metavar="DATEI",
                   help="immobilienrichtwert.json aus site-context — fuellt den "
                        "Verkaufspreis je m2 Wohnflaeche, wenn die "
                        "Kalkulationsgrundlage dort nichts fuehrt")
    p.add_argument("--grundstuecksmarktdaten", metavar="DATEI",
                   help="grundstuecksmarktdaten.json aus site-context — amtlicher "
                        "Neubaupreis, Miete, Bewirtschaftungskosten, "
                        "Liegenschaftszinssatz")
    p.add_argument("--normalherstellungskosten", metavar="DATEI",
                   help="normalherstellungskosten.json aus "
                        "normalherstellungskosten.py — fuellt "
                        "kg300_400_eur_je_m2_bgf, wenn dort nichts steht")
    p.add_argument("--pruefe", metavar="STUDIE",
                   help="Browser-Vorschau (wirtschaft_vorschau in kubatur.json) "
                        "gegen diese Rechnung halten — DR-0021")
    p.add_argument("--spanne", type=float, metavar="ANTEIL", default=None,
                   help="Spannenrechnung mit diesem Ausschlag, z. B. 0.10")
    p.add_argument("--output", help="residualwert.json schreiben")
    p.add_argument("--vorlage", action="store_true",
                   help="Vorlage der Kalkulationsdatei ausgeben und beenden")
    args = p.parse_args(argv)

    if args.vorlage:
        print(VORLAGE)
        return 0
    if not args.kennzahlen:
        p.error("kennzahlen.json fehlt (oder --vorlage benutzen)")

    kzd = json.loads(Path(args.kennzahlen).read_text())
    if kzd.get("format") != "firn-kubatur-kennzahlen":
        raise SystemExit(f"{args.kennzahlen}: erwartet 'firn-kubatur-kennzahlen'")
    varianten = kzd["varianten"]
    v = (next((x for x in varianten if x["name"] == args.variante), None)
         if args.variante else varianten[0])
    if v is None:
        raise SystemExit(f"Variante {args.variante!r} nicht in {args.kennzahlen}")

    kalk = lade_kalkulation(Path(args.kalkulation))
    # Eine fehlende Schichtung ist kein Abbruchgrund. Frueher stand hier ein
    # relativer Vorgabewert ("gewerke.yaml"), der im Arbeitsverzeichnis des
    # Aufrufers gesucht wurde — und der ist bei einem Aufruf aus machbarkeit.py
    # ein anderer als gedacht. Wer die Datei nennt, bekommt sie geprueft; wer
    # nicht, bekommt "alles offen" und sieht das an der Systemabdeckung.
    if args.gewerke:
        schichtung = gewerke_modul.lade(Path(args.gewerke))
    else:
        neben = Path(args.kalkulation).resolve().parent / "gewerke.yaml"
        schichtung = (gewerke_modul.lade(neben) if neben.exists()
                      else gewerke_modul.alles_offen())
    mengen = json.loads(Path(args.mengengeruest).read_text()) if args.mengengeruest else None
    if mengen is not None and mengen.get("format") != "firn-mengengeruest":
        raise SystemExit(f"{args.mengengeruest}: erwartet 'firn-mengengeruest'")
    brw = lade_bodenrichtwert(Path(args.bodenrichtwert) if args.bodenrichtwert else None)
    irw = lade_immobilienrichtwert(
        Path(args.immobilienrichtwert) if args.immobilienrichtwert else None)
    gmd = lade_grundstuecksmarktdaten(
        Path(args.grundstuecksmarktdaten) if args.grundstuecksmarktdaten else None)
    aus_irw = erloeskennwert_ergaenzen(kalk, irw, gmd)
    aus_gmd = ertragsseite_ergaenzen(kalk, gmd)
    aus_gmd += stellplaetze_ergaenzen(kalk, gmd)
    nhk = lade_normalherstellungskosten(
        Path(args.normalherstellungskosten) if args.normalherstellungskosten else None)
    aus_nhk = baukennwert_ergaenzen(kalk, nhk)

    ergebnis = rechne(v, mengen, schichtung, kalk, brw)
    if aus_gmd:
        ergebnis["hinweise"] = aus_gmd + ergebnis["hinweise"]
    if gmd:
        ergebnis["grundstuecksmarktdaten"] = {
            "gemeinde": gmd.get("gemeinde"), "berichtsjahr": gmd.get("berichtsjahr"),
            "verkaufspreis_eur_je_m2_wfl": gmd.get("verkaufspreis_eur_je_m2_wfl"),
            "quelle": gmd.get("quelle"), "vorbehalt": gmd.get("vorbehalt")}
    if aus_nhk:
        ergebnis["hinweise"] = aus_nhk + ergebnis["hinweise"]
        ergebnis["normalherstellungskosten"] = {
            "eur_je_m2_bgf": nhk.get("kg300_400_eur_je_m2_bgf"),
            "gebaeudeart": nhk.get("gebaeudeart"),
            "standardstufe": nhk.get("standardstufe"),
            "quelle": nhk.get("quelle"), "vorbehalt": nhk.get("vorbehalt")}
    if aus_irw:
        # Die Meldungen der Erlösseite koennen aus beiden Quellen stammen —
        # der Block darunter beschreibt nur den Richtwert und gehoert deshalb
        # an dessen Vorhandensein, nicht an die Meldungen.
        ergebnis["hinweise"] = aus_irw + ergebnis["hinweise"]
    if irw:
        ergebnis["immobilienrichtwert"] = {
            "eur_je_m2_wfl": irw.get("verkaufspreis_eur_je_m2_wfl"),
            "beschriftung": irw.get("beschriftung"),
            "quelle": irw.get("quelle"), "vorbehalt": irw.get("vorbehalt")}

    if args.pruefe:
        return _kreuzpruefung(Path(args.pruefe), v["name"], ergebnis)

    spannen = (spanne(v, mengen, schichtung, kalk, args.spanne)
               if args.spanne is not None else None)
    if spannen:
        ergebnis["spanne"] = spannen
        ergebnis["befund"] = bewerte_spanne(ergebnis, spannen)
        ergebnis["hinweise"] = ergebnis["befund"] + ergebnis["hinweise"]
    print(bericht(ergebnis, spannen))

    if args.output:
        if kalk["datenklasse"] != "K1":
            print(f"\nHINWEIS: {args.output} traegt Datenklasse {kalk['datenklasse']} "
                  f"(Preise). Nicht in ein oeffentliches Repo (DR-0012).")
            print(f"Die Preisdatei selbst gehoert nicht in git — nur ihr Nachweis:")
            print(f"  python3 unterlagen.py --hinzufuegen {args.kalkulation} \\\n"
                  f"      --titel \"Kalkulationsgrundlage {kalk['stand'] or ''}\" "
                  f"--typ kalkulation \\\n"
                  f"      --datenklasse {kalk['datenklasse']} "
                  f"--aussage \"Einheitspreise und Kennwerte je Gewerk\"")
            print(f"  Im Ergebnis steht sie als {kalk['sha256'][:23]}… — damit ist "
                  f"belegbar,\n  auf welcher Preisbasis gerechnet wurde, ohne die Preise "
                  f"abzulegen.")
        ergebnis["erzeugt_mit"] = fassung.erzeugt_mit()   # #128
        # DR-0027 9.2: wer mit den erfundenen Demo-Kennwerten rechnet — auch
        # ohne machbarkeit.py, etwa fuer eine Folie —, bekommt den Vermerk.
        # Er haengt an der Datei, nicht am Schalter.
        if Path(args.kalkulation).resolve() == BR.KALKULATION.resolve():
            ergebnis["vermerk"] = BR.VERMERK
            print(f"  *** {BR.VERMERK} ***")
        Path(args.output).write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1))
        print(f"{args.output} geschrieben")
    return 0


FELDER_PRUEFUNG = (
    ("erloes.wohnflaeche_m2", lambda e: e["erloes"]["wohnflaeche_m2"]),
    ("erloes.brutto_eur", lambda e: e["erloes"]["brutto_eur"]),
    ("erloes.netto_eur", lambda e: e["erloes"]["netto_eur"]),
    ("kosten.kg300_400", lambda e: e["kosten"]["kg300_400"]["summe_eur"]),
    ("kosten.kg700", lambda e: e["kosten"]["kg700_baunebenkosten_eur"]),
    ("kosten.summe_ohne_gewinn", lambda e: e["kosten"]["summe_ohne_gewinn_eur"]),
    ("wagnis_und_gewinn", lambda e: e["wagnis_und_gewinn"]["betrag_eur"]),
    ("residuum_eur", lambda e: e["residuum_eur"]),
    ("grundstueck_max_eur", lambda e: e["grundstueck_max_eur"]),
    ("grundstueck_max_eur_je_m2", lambda e: e["grundstueck_max_eur_je_m2"]),
)


def _kreuzpruefung(studie_pfad: Path, variante: str, ergebnis: dict) -> int:
    """Was der Browser gerechnet hat, gegen das, was hier gerechnet wurde.

    DR-0021 erlaubt eine Berechnung im Browser, wenn ein deterministischer
    Prüfmodus sie nachrechnet. Für die Kennzahlen macht das `kennzahlen.py
    --pruefe`; für die Wirtschaftlichkeit macht es dies. Ohne diese Prüfung waere
    die Vorschau eine zweite Wahrheit — und zwar die, die jemand anschaut.
    """
    studie = json.loads(studie_pfad.read_text())
    v = next((x for x in studie["varianten"] if x["name"] == variante), None)
    if v is None:
        raise SystemExit(f"Variante {variante!r} nicht in {studie_pfad.name}")
    vorschau = v.get("wirtschaft_vorschau")
    if not vorschau:
        raise SystemExit(
            f"{studie_pfad.name}, Variante {variante}: keine wirtschaft_vorschau. "
            f"Die Studie stammt aus einer Oberflaeche ohne Wirtschaftlichkeitsteil — "
            f"dann gibt es nichts zu pruefen.")
    breite = max(len(n) for n, _ in FELDER_PRUEFUNG)
    fehler = 0
    print(f"Kreuzpruefung Wirtschaftlichkeit — Variante {variante}")
    print("=" * (breite + 44))
    for name, hol in FELDER_PRUEFUNG:
        soll, ist = hol(ergebnis), vorschau.get(name.replace(".", "_"))
        if soll is None and ist is None:
            continue
        if ist is None:
            print(f"  FEHLT {name:<{breite}}  in der Vorschau nicht enthalten")
            fehler += 1
            continue
        ab = abs(float(soll) - float(ist))
        grenze = max(abs(float(soll)) * 0.0005, 0.01)
        if ab <= grenze:
            print(f"  ok    {name:<{breite}}  {_tsd(soll, 2)}")
        else:
            print(f"  FEHL  {name:<{breite}}  Vorschau {_tsd(ist, 2)} statt {_tsd(soll, 2)} "
                  f"(Abweichung {_tsd(ab, 2)})")
            fehler += 1
    print("=" * (breite + 44))
    if fehler:
        print(f"{fehler} Abweichung(en). Die Vorschau rechnet anders als dieses Modul — "
              f"eine von beiden ist falsch, und verbindlich ist dieses Modul.")
        return 1
    print("Pruefung ok — die Vorschau rechnet dasselbe.")
    return 0


VORLAGE = """format: firn-kalkulation
version: "0.1"
# Sobald hier echte Preise stehen, ist die Datei K2 (DR-0012): Dateiname
# *.k2.json, per .gitignore ausgeschlossen, nicht in ein oeffentliches Repo.
datenklasse: K2
waehrung: EUR
stand: "JJJJ-MM-TT"
verwertung: verkauf          # verkauf | halten
wagnis_gewinn_bezug: kosten  # kosten | erloes — worauf sich der Gewinnanspruch bezieht

# Jeder Wert traegt seine Herkunft (DR-0020):
#   amtlich        — aus einer Rechtsnorm, mit fundstelle {norm, fassung,
#                    stand, abgerufen_am, quelle}; ohne belegten Stand abgeleitet
#   nutzer_gesetzt — eigene belegte Angabe (Vertrag, Angebot), quelle Pflicht
#   (festgesetzt gibt es hier nicht — nur in der Plan-Datei)
#   abgeleitet     — aus belegten Daten gerechnet, Quelle genannt
#   platzhalter    — plausibel gesetzt, nicht belegt
#   nicht_ableitbar— unbekannt
# Die schwaechste beteiligte Herkunft bestimmt die Herkunft des Ergebnisses.

erloes:
  wohnflaeche_je_bgf:
    wert: null
    herkunft: nicht_ableitbar
    quelle: "aus dem Grundriss, nicht aus der Faustformel"
  verkaufspreis_eur_je_m2_wfl:
    wert: null
    herkunft: nicht_ableitbar
    quelle: "Gutachterausschuss, Kaufpreissammlung, vergleichbare Objekte"
  vertriebskosten_anteil:
    wert: null
    herkunft: nicht_ableitbar
  # nur im Haltefall:
  # jahresrohertrag_eur_je_m2_wfl: { wert: null, herkunft: nicht_ableitbar }
  # rohertragsvervielfaeltiger:    { wert: null, herkunft: nicht_ableitbar }
  # bewirtschaftungskosten_anteil: { wert: null, herkunft: nicht_ableitbar }

# Gerechneter Teil: Preis je Einheit des Mengengeruests. Schluessel ist die
# bauteiltyp_ref aus mengengeruest.json.
einheitspreise:
  TODO-bauteiltyp-id:
    material_eur_je_stueck: { wert: null, herkunft: nicht_ableitbar, quelle: "Angebot" }
    lohn_eur_je_stueck:     { wert: null, herkunft: nicht_ableitbar, quelle: "Angebot" }

# Was eine Menge in der Summe bewirkt, je Gewerk:
#   teilmenge (Standard) — der Kennwert traegt die Summe, die Menge unterlegt ihn.
#                          Richtig, solange das Mengengeruest nur die Huelle kennt.
#   ersetzt              — die Menge ersetzt den Kennwert. Nur zulaessig, wenn die
#                          Menge das Gewerk vollstaendig abbildet. Wird geprueft.
mengenbezug:
  tragwerk: teilmenge

# Einstieg: EIN Kennwert fuer alle Gewerke, wenn die Aufteilung noch fehlt.
# Ist er gesetzt, wird 'kennwerte_je_gewerk' nicht benutzt (beides zusammen
# waere doppelt gerechnet und wird zurueckgewiesen). Die Kalkulationstiefe
# bleibt dann 0 % — das ist der Preis, und er steht im Ergebnis.
# kg300_400_eur_je_m2_bgf: { wert: null, herkunft: platzhalter, quelle: "eigene Erfahrung" }

# Geschaetzter Teil: Kennwert je m2 BGF fuer jedes Gewerk ohne Mengengeruest.
# Ein Gewerk ohne Kennwert zaehlt als 0 und fehlt in der Summe — das wird
# gemeldet, aber nicht geraten.
kennwerte_je_gewerk:
  gruendung:     { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  tragwerk:      { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  fassade:       { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  dach:          { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  innenausbau:   { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  tga:           { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }
  aussenanlagen: { wert: null, herkunft: nicht_ableitbar, quelle: "BKI, Fundstelle" }

weitere_kosten:
  kg100_200_eur_je_m2_grundstueck: { wert: null, herkunft: nicht_ableitbar }
  kg500_anteil_kg300_400:          { wert: null, herkunft: nicht_ableitbar }
  kg600_eur:                       { wert: null, herkunft: nicht_ableitbar }
  baunebenkosten_anteil:           { wert: null, herkunft: nicht_ableitbar }
  finanzierung_anteil:             { wert: null, herkunft: nicht_ableitbar }
  wagnis_gewinn_anteil:            { wert: null, herkunft: nicht_ableitbar }

# Stellplaetze. Die Zahl der Wohnungen wird aus der Wohnflaeche geteilt durch
# die mittlere Wohnungsgroesse hergeleitet; die kommt aus den
# Grundstuecksmarktdaten NRW, wenn sie nicht hier steht. Die Bauart ist nicht
# modelliert — eine Tiefgarage zaehlt nach § 19 Abs. 4 BauNVO auf die GRZ.
stellplaetze:
  stellplatzschluessel_je_we: { wert: null, herkunft: nicht_ableitbar,
                                quelle: "Stellplatzsatzung der Gemeinde, § 48 BauO NRW" }
  kosten_je_stellplatz_eur:   { wert: null, herkunft: nicht_ableitbar,
                                quelle: "Angebot oder Abloesesatzung" }
  # mittlere_wohnungsgroesse_m2: { wert: null, herkunft: nicht_ableitbar }

erwerbsnebenkosten:
  grunderwerbsteuer: { wert: 0.065, herkunft: abgeleitet,
                       quelle: "GrEStG i. V. m. Landesrecht NRW, 6,5 %",
                       fundstelle: { norm: "§ 11 Absatz 1 GrEStG, § 1 Absatz 1 des Landesgesetzes",
                                     fassung: "Landesgesetz vom 25.07.2011 (GV. NRW. S. 389), geändert durch Gesetz vom 18.12.2014 (GV. NRW. S. 954)",
                                     abgerufen_am: "2026-10-16",
                                     quelle: "recht.nrw.de, GV. NRW. 2014 S. 954" } }
  notar_und_grundbuch: { wert: null, herkunft: nicht_ableitbar }
  makler:              { wert: null, herkunft: nicht_ableitbar }
"""


if __name__ == "__main__":
    sys.exit(main())
