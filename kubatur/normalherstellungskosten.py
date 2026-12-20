#!/usr/bin/env python3
"""Normalherstellungskosten 2010 — amtliche Baukosten statt geratener Kennwert.

Die Kalkulationsgrundlage hat ein Feld, das jeder Anfaenger als erstes leer
laesst: `kg300_400_eur_je_m2_bgf`. Wer es nicht fuellen kann, bekommt eine
Studie ohne Kosten. Dieses Modul fuellt es aus einer amtlichen, frei
verfuegbaren Quelle: Anlage 4 der ImmoWertV, den Normalherstellungskosten 2010.

**Die NHK 2010 sind nicht dasselbe wie unser Feld.** Das ist der ganze Punkt
dieses Moduls, und es steht so im Verordnungstext (Anlage 4, I. Nr. 1 Abs. 3
und 4):

    „Die Normalherstellungskosten 2010 erfassen die Kostengruppen 300 und 400
    der DIN 276, die Umsatzsteuer und die ueblicherweise entstehenden
    Baunebenkosten (Kostengruppen 730 und 771 der DIN 276) [...]"

    „Die Kostenkennwerte [...] sind bezogen auf den im Jahresdurchschnitt
    bestehenden Kostenstand des Jahres 2010."

Unser Feld ist netto, ohne Baunebenkosten (die fuehrt die Kalkulation getrennt
unter `weitere_kosten.baunebenkosten_anteil`) und auf den Stichtag bezogen. Wer
den NHK-Wert ungerechnet einsetzt, zaehlt die Baunebenkosten zweimal, schleppt
die Umsatzsteuer mit und rechnet mit Preisen von 2010. Drei Fehler in einer
Zahl, die alle drei nach unten wie nach oben wirken und sich nicht aufheben.

Deshalb rechnet dieses Modul in drei ausgewiesenen Schritten zurueck:

    NHK(Stufe)  /  (1 + Baunebenkostenanteil)   -> ohne Baunebenkosten
                /  (1 + Umsatzsteuersatz 2010)  -> netto
                *  Index(Stichtag) / Index(2010) -> auf den Stichtag

Jeder Zwischenwert steht im Ergebnis. Wer das Ergebnis anzweifelt, kann jede
einzelne Division nachrechnen, ohne den Code zu lesen.

Herkunft nach DR-0020: der Tabellenwert stammt aus einer Verordnung im
Bundesgesetzblatt und waere damit `amtlich` (Nachtrag IV, Konkretisierung
07.11.2026 II) — **aber nur mit vollstaendiger Fundstelle**, und dem Eintrag
im Fundstellenregister fehlt das Abrufdatum (gesetze-im-internet.de sperrt
maschinelle Abrufe, die Uebertragung ist nicht gegengezeichnet). Bis dahin
`abgeleitet` (TABELLE_HERKUNFT; Block 85 haelt es gegen das Register). Die **Standardstufe** ist es nicht — die waehlt ein Mensch,
und solange sie niemand begruendet hat, ist sie `platzhalter`. Damit ist das
Ergebnis `platzhalter`, weil die schwaechste beteiligte Herkunft gewinnt. Das
ist kein Schoenheitsfehler, sondern die richtige Auskunft: ein amtlicher
Kostenkennwert fuer eine geratene Ausstattungsstufe ist eine geratene Zahl mit
amtlicher Herkunftsangabe.

Und ein Vorbehalt, der bleibt: die NHK 2010 sind ein **Modell fuer das
Sachwertverfahren**, keine Angebotskalkulation. Sie beschreiben, was ein
durchschnittliches Gebaeude dieser Art im Mittel gekostet hat — nicht, was ein
bestimmtes Bauvorhaben bei einem bestimmten Generalunternehmer kostet. Fuer die
erste Groessenordnung taugen sie; fuer die Ausschreibung nicht.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date

import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import herkunft as HK

FORMAT = "firn-normalherstellungskosten"

# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag immowertv-anlage-4-nhk
# (Kostengruppen: din-276-kostengruppen · Bezugsflaeche: din-277-grundflaechen)
QUELLE = ("Anlage 4 ImmoWertV (zu § 12 Absatz 5 Satz 3) — "
          "Normalherstellungskosten 2010 (NHK 2010), BGBl. I 2021, 2824-2855")
FUNDSTELLE = "https://www.gesetze-im-internet.de/immowertv_2022/anlage_4.html"
# `amtlich` erst, wenn der Registereintrag immowertv-anlage-4-nhk ein
# Abrufdatum traegt (ausgabe_geprueft.am); Block 85 haelt beides gegeneinander.
TABELLE_HERKUNFT = HK.ABGELEITET

# Anlage 4, I. Nr. 1 Abs. 3: die Kennwerte enthalten die Umsatzsteuer. Gemeint
# ist der Satz, der im Kostenstand 2010 gegolten hat — 19 % seit 2007. Das ist
# eine Eigenschaft der Tabelle, kein heutiger Steuersatz.
UMSATZSTEUERSATZ_2010 = 0.19

STUFEN = ("3", "4", "5")

# Vorgabe ohne Angabe der Studie (Entscheid des Gruenders 24.10.2026, #123).
# Bis dahin 3 — waehrend der eigene Vorbehalt unten sagt, ein Neubau nach
# heutigem Anforderungsniveau entspreche "eher 4 oder 5". Die Kosten lagen
# damit am unteren Rand und der tragbare Grundstueckspreis zu hoch. 4 ist die
# Lesart, die der Vorbehalt als realistisch nennt; der Vermerk beziffert 5.
STANDARDSTUFE_VORGABE = "4"


# --------------------------------------------------------------- Tabelle ---
# Kostenkennwerte in EUR je m2 Brutto-Grundflaeche, Kostenstand 2010,
# einschliesslich Umsatzsteuer und einschliesslich Baunebenkosten in Hoehe des
# je Gebaeudeart angegebenen Anteils (`bnk`, als Anteil an KG 300+400).
GEBAEUDEARTEN: dict[str, tuple[str, int, int, int, int]] = {
    "4.1":  ("Mehrfamilienhaeuser mit bis zu 6 WE",                   825,  985, 1190, 19),
    "4.2":  ("Mehrfamilienhaeuser mit 7 bis 20 WE",                   765,  915, 1105, 19),
    "4.3":  ("Mehrfamilienhaeuser mit mehr als 20 WE",                755,  900, 1090, 19),
    "5.1":  ("Wohnhaeuser mit Mischnutzung",                          860, 1085, 1375, 18),
    "5.2":  ("Banken und Geschaeftshaeuser mit Wohnungen",            890, 1375, 1720, 22),
    "5.3":  ("Banken und Geschaeftshaeuser ohne Wohnungen",           930, 1520, 1900, 22),
    "6.1":  ("Buerogebaeude, Massivbau",                             1040, 1685, 1900, 18),
    "6.2":  ("Buerogebaeude, Stahlbetonskelettbau",                  1175, 1840, 2090, 18),
    "7.1":  ("Gemeindezentren",                                      1130, 1425, 1905, 18),
    "7.2":  ("Saalbauten/Veranstaltungsgebaeude",                    1355, 1595, 2085, 18),
    "8.1":  ("Kindergaerten",                                        1300, 1495, 1900, 20),
    "8.2":  ("Allgemeinbildende Schulen, Berufsbildende Schulen",    1450, 1670, 2120, 21),
    "8.3":  ("Sonderschulen",                                        1585, 1820, 2315, 17),
    "9.1":  ("Wohnheime/Internate",                                  1000, 1225, 1425, 18),
    "9.2":  ("Alten-/Pflegeheime",                                   1170, 1435, 1665, 18),
    "10.1": ("Krankenhaeuser/Kliniken",                              1720, 2080, 2765, 21),
    "10.2": ("Tageskliniken/Aerztehaeuser",                          1585, 1945, 2255, 21),
    "11.1": ("Hotels",                                               1385, 1805, 2595, 21),
    "12.1": ("Sporthallen (Einfeldhallen)",                          1320, 1670, 1955, 17),
    "12.2": ("Sporthallen (Dreifeldhallen/Mehrzweckhallen)",         1490, 1775, 2070, 19),
    "12.3": ("Tennishallen",                                         1010, 1190, 1555, 17),
    "12.4": ("Freizeitbaeder/Heilbaeder",                            2450, 2985, 3840, 24),
    "13.1": ("Verbrauchermaerkte",                                    720,  870, 1020, 16),
    "13.2": ("Kauf-/Warenhaeuser",                                   1320, 1585, 1850, 22),
    "13.3": ("Autohaeuser ohne Werkstatt",                            940, 1240, 1480, 21),
    "14.1": ("Einzelgaragen/Mehrfachgaragen",                         245,  485,  780, 12),
    "14.2": ("Hochgaragen",                                           480,  655,  780, 15),
    "14.3": ("Tiefgaragen",                                           560,  715,  850, 15),
    "14.4": ("Nutzfahrzeuggaragen",                                   530,  680,  810, 13),
    "15.1": ("Betriebs-/Werkstaetten, eingeschossig",                 970, 1165, 1430, 19),
    "15.2": ("Betriebs-/Werkstaetten, mehrgeschossig ohne Hallenanteil",
                                                                      910, 1090, 1340, 19),
    "15.3": ("Betriebs-/Werkstaetten, mehrgeschossig, hoher Hallenanteil",
                                                                      620,  860, 1070, 19),
    "15.4": ("Industrielle Produktionsgebaeude, Massivbauweise",      950, 1155, 1440, 19),
    "15.5": ("Industrielle Produktionsgebaeude, ueberwiegend Skelettbauweise",
                                                                      700,  965, 1260, 18),
    "16.1": ("Lagergebaeude ohne Mischnutzung, Kaltlager",            350,  490,  640, 16),
    "16.2": ("Lagergebaeude mit bis zu 25 % Mischnutzung",            550,  690,  880, 17),
    "16.3": ("Lagergebaeude mit mehr als 25 % Mischnutzung",          890, 1095, 1340, 18),
    "17.1": ("Museen",                                               1880, 2295, 2670, 18),
    "17.2": ("Theater",                                              2070, 2625, 3680, 22),
    "17.3": ("Sakralbauten",                                         1510, 2060, 2335, 16),
    "17.4": ("Friedhofsgebaeude",                                    1320, 1490, 1720, 19),
}

# Was hier fehlt, fehlt nicht aus Nachlaessigkeit: die Gebaeudearten 1.x bis
# 3.x (freistehende Ein- und Zweifamilienhaeuser, Doppelhaeuser, Reihenhaeuser)
# sind in der amtlichen Fundstelle als **Grafik** veroeffentlicht und damit
# nicht maschinell lesbar. Sie abzutippen hiesse, eine Zahl in den Code zu
# schreiben, die niemand gegen die Quelle pruefen kann. Bis jemand sie aus dem
# Bundesgesetzblatt uebertraegt und die Uebertragung gegenzeichnet, gibt dieses
# Modul fuer Ein- und Zweifamilienhaeuser keine Auskunft.
NICHT_MASCHINENLESBAR = {
    "1": "freistehende Ein- und Zweifamilienhaeuser",
    "2": "Doppelhaeuser und Reihenendhaeuser",
    "3": "Reihenmittelhaeuser",
}

# Anlage 4, Fussnoten 4/5 zu den Gebaeudearten 4.1-4.3 und 7/8 zu 5.1.
KORREKTUR_WOHNUNGSGROESSE = {35: 1.10, 50: 1.00, 135: 0.85}
KORREKTUR_GRUNDRISSART = {"einspaenner": 1.05, "zweispaenner": 1.00,
                          "dreispaenner": 0.97, "vierspaenner": 0.95}
MIT_KORREKTUR = ("4.1", "4.2", "4.3", "5.1")


# ---------------------------------------------------------- Baupreisindex ---
# § 36 Absatz 2 Satz 4 ImmoWertV: „Zur Umrechnung auf den Wertermittlungs-
# stichtag ist der fuer den Wertermittlungsstichtag aktuelle und fuer die
# jeweilige Art der baulichen Anlage zutreffende Preisindex fuer die
# Bauwirtschaft des Statistischen Bundesamtes (Baupreisindex) zu verwenden."
#
# Quelle: Destatis GENESIS, Tabelle 61261-0002, „Bauleistungen am Bauwerk",
# Messzahlen ohne Umsatzsteuer, Basis 2021 = 100.
# Der Wert fuer 2010 ist das Mittel der vier veroeffentlichten Quartalswerte
# (Februar, Mai, August, November) — die NHK beziehen sich ausdruecklich auf
# den Jahresdurchschnitt 2010, und einen Jahreswert fuehrt diese Tabelle nicht.
# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag destatis-61261-0002 und immowertv-36-index
# Dort als offener Punkt gefuehrt: der Abgleich der Zahlen unten mit der
# Tabelle ist nicht belegt (#123, Fund 8).
INDEX_QUELLE = ("Statistisches Bundesamt, GENESIS-Tabelle 61261-0002, "
                "Bauleistungen am Bauwerk, Messzahlen ohne Umsatzsteuer, 2021 = 100")
INDEX_FUNDSTELLE = ("https://www-genesis.destatis.de/datenbank/online/"
                    "statistic/61261/table/61261-0002")
INDEX_STAND = "2026-05"
# Destatis gibt die Reihe vierteljaehrlich heraus, mit einigen Wochen Verzug.
# Nach rund vier Monaten lohnt sich das Nachsehen — und nach einem Jahr ist
# eine Fortschreibung auf einen veralteten Index keine Fortschreibung mehr,
# sondern eine stille Behauptung. Anders als die geladenen Bestaende steht
# diese Tabelle im Code: sie faellt niemandem auf, weil keine Datei altert.
INDEX_ZYKLUS_TAGE = 120
INDEX_DEUTLICH_ALT_TAGE = 365

INDEXREIHEN = {
    # Reihe: (Bezeichnung, Quartalswerte 2010, Wert zum INDEX_STAND)
    "wohngebaeude": ("Wohngebaeude", (70.2, 70.8, 71.0, 71.3), 140.3),
    "buerogebaeude": ("Buerogebaeude", (69.5, 70.1, 70.4, 70.6), 142.7),
    "betriebsgebaeude": ("Gewerbliche Betriebsgebaeude", (69.3, 69.9, 70.3, 70.6), 141.4),
}

# Welche Indexreihe zu welcher Gebaeudeart passt. Wohnnutzung und wohnaehnliche
# Nutzung folgen den Wohngebaeuden, Bueros ihrer eigenen Reihe, alles andere
# den gewerblichen Betriebsgebaeuden.
_REIHE_JE_GRUPPE = {
    "4": "wohngebaeude", "5": "wohngebaeude", "9": "wohngebaeude",
    "6": "buerogebaeude",
}


def index_faelligkeit(heute: date | None = None) -> dict:
    """Wie alt der eingebaute Baupreisindex ist — und ob das jemand wissen muss.

    Die geladenen Bestaende haben ein Manifest, das ihr Alter fuehrt. Diese
    Tabelle hat keines, weil sie keine Datei ist. Also fuehrt sie es selbst.
    """
    heute = heute or date.today()
    jahr, monat = (int(x) for x in INDEX_STAND.split("-"))
    alter = (heute - date(jahr, monat, 1)).days
    return {
        "stand": INDEX_STAND, "alter_tage": alter,
        "zyklus_tage": INDEX_ZYKLUS_TAGE,
        "nachsehen": alter >= INDEX_ZYKLUS_TAGE,
        "deutlich_alt": alter >= INDEX_DEUTLICH_ALT_TAGE,
        "quelle": INDEX_QUELLE, "fundstelle": INDEX_FUNDSTELLE,
    }


def indexreihe(art: str) -> str:
    return _REIHE_JE_GRUPPE.get(art.split(".")[0], "betriebsgebaeude")


def index_2010(reihe: str) -> float:
    werte = INDEXREIHEN[reihe][1]
    return sum(werte) / len(werte)


def index_stichtag(reihe: str) -> float:
    return INDEXREIHEN[reihe][2]


# --------------------------------------------------------------- Rechnung ---

class NHKFehler(Exception):
    """Die Auskunft ist nicht moeglich — mit Begruendung, nicht mit Traceback."""


def waehle(art: str) -> tuple[str, int, int, int, int]:
    """Eine Gebaeudeart nachschlagen. Unbekannte Eingaben antworten mit Hilfe."""
    art = str(art).strip()
    if art in GEBAEUDEARTEN:
        return GEBAEUDEARTEN[art]
    gruppe = art.split(".")[0]
    if gruppe in NICHT_MASCHINENLESBAR:
        raise NHKFehler(
            f"Gebaeudeart {art} ({NICHT_MASCHINENLESBAR[gruppe]}) ist in der "
            f"amtlichen Fundstelle als Grafik veroeffentlicht und liegt hier "
            f"nicht als Zahl vor. Fuer Ein- und Zweifamilien-, Doppel- und "
            f"Reihenhaeuser gibt dieses Modul deshalb keine Auskunft — siehe "
            f"{FUNDSTELLE}")
    nah = [k for k in GEBAEUDEARTEN if k.startswith(gruppe + ".")]
    if nah:
        raise NHKFehler(
            f"Gebaeudeart {art} gibt es nicht. In Gruppe {gruppe} gefuehrt werden: "
            + ", ".join(f"{k} ({GEBAEUDEARTEN[k][0]})" for k in nah))
    raise NHKFehler(
        f"Gebaeudeart {art} gibt es nicht. Bekannt sind "
        + ", ".join(sorted(GEBAEUDEARTEN, key=_rang)) + ".")


def _rang(k: str) -> tuple[int, int]:
    a, b = k.split(".")
    return int(a), int(b)


def kennwert_2010(art: str, stufe: str | int) -> float:
    """Der Tabellenwert selbst: brutto, mit Baunebenkosten, Kostenstand 2010."""
    stufe = str(stufe)
    if stufe not in STUFEN:
        raise NHKFehler(
            f"Standardstufe {stufe!r} gibt es in den NHK 2010 nicht. Die Anlage "
            f"fuehrt die Stufen 3 (durchschnittlich), 4 (gehoben) und 5 (stark "
            f"gehoben); die Stufen 1 und 2 sind nicht tabelliert.")
    eintrag = waehle(art)
    return float(eintrag[1 + STUFEN.index(stufe)])


def korrekturfaktor(art: str, wohnungsgroesse_m2: float | None = None,
                    grundrissart: str | None = None) -> tuple[float, list[str]]:
    """Fussnoten 4/5 bzw. 7/8 der Anlage 4 — nur fuer die Gebaeudearten, die sie fuehren."""
    faktor, notizen = 1.0, []
    if wohnungsgroesse_m2 is None and grundrissart is None:
        return faktor, notizen
    if art not in MIT_KORREKTUR:
        notizen.append(
            f"Korrekturfaktoren fuer Wohnungsgroesse und Grundrissart fuehrt die "
            f"Anlage 4 nur fuer die Gebaeudearten "
            f"{', '.join(MIT_KORREKTUR)} — fuer {art} wurden sie nicht angewendet.")
        return faktor, notizen
    if wohnungsgroesse_m2 is not None:
        f = _interpoliert(float(wohnungsgroesse_m2), KORREKTUR_WOHNUNGSGROESSE)
        faktor *= f
        notizen.append(f"Korrekturfaktor Wohnungsgroesse "
                       f"({wohnungsgroesse_m2:.0f} m2 WF/WE): {f:.3f}".replace(".", ","))
    if grundrissart is not None:
        schluessel = str(grundrissart).strip().lower()
        if schluessel not in KORREKTUR_GRUNDRISSART:
            raise NHKFehler(
                f"Grundrissart {grundrissart!r} unbekannt — erlaubt: "
                + ", ".join(KORREKTUR_GRUNDRISSART))
        f = KORREKTUR_GRUNDRISSART[schluessel]
        faktor *= f
        notizen.append(f"Korrekturfaktor Grundrissart ({schluessel}): {f:.2f}")
    return faktor, notizen


def _interpoliert(x: float, stuetzstellen: dict[int, float]) -> float:
    """Zwischen den drei genannten Wohnungsgroessen linear, ausserhalb gekappt.

    Die Anlage nennt drei Stuetzstellen und sagt nichts ueber die Werte
    dazwischen. Linear zu interpolieren ist die schwaechste Annahme, die noch
    eine Zahl liefert; ausserhalb wird nicht extrapoliert, sondern gekappt —
    sonst erfindet die Fortschreibung Faktoren, die die Verordnung nicht deckt.
    """
    punkte = sorted(stuetzstellen.items())
    if x <= punkte[0][0]:
        return punkte[0][1]
    if x >= punkte[-1][0]:
        return punkte[-1][1]
    for (x0, y0), (x1, y1) in zip(punkte, punkte[1:]):
        if x0 <= x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return 1.0


def ergebnis(art: str, stufe: str | int | None = None, *,
             wohnungsgroesse_m2: float | None = None,
             grundrissart: str | None = None,
             regionalfaktor: float | None = None,
             regionalfaktor_quelle: str | None = None,
             stufe_begruendet: bool = False,
             fortschreiben: bool = True) -> dict:
    """Vom Tabellenwert zum Kennwert, den die Kalkulation einsetzen kann.

    Jeder Schritt steht einzeln im Ergebnis. Wer die Zahl anzweifelt, soll sie
    nachrechnen koennen, ohne den Code zu lesen.
    """
    vorgabe = stufe is None
    stufe = STANDARDSTUFE_VORGABE if vorgabe else str(stufe)
    bezeichnung, _, _, _, bnk_prozent = waehle(art)
    roh = kennwert_2010(art, stufe)
    faktor, korrektur_notizen = korrekturfaktor(art, wohnungsgroesse_m2, grundrissart)
    notizen = list(korrektur_notizen)
    # Was die strengere Stufe kosten wuerde — beziffert, nicht nur genannt
    # (Richtungsregel: das Guenstigere rechnen wir nicht, das Strengere sagen
    # wir). Alle Schritte danach sind Faktoren, der Abstand bleibt derselbe.
    if not stufe_begruendet and stufe != "5":
        try:
            mehr = round((kennwert_2010(art, "5") / roh - 1.0) * 100)
            notizen.append(
                f"Standardstufe {stufe} {'als Vorgabe (keine Angabe)' if vorgabe else 'angegeben, nicht begründet'}: "
                f"ein Neubau nach heutigem Anforderungsniveau entspricht eher Stufe 4 oder 5. "
                f"Mit Stufe 5 läge der Kennwert um {mehr} % höher.")
        except (KeyError, ValueError, ZeroDivisionError):
            pass
    brutto = roh * faktor

    bnk_anteil = bnk_prozent / 100.0
    ohne_bnk = brutto / (1.0 + bnk_anteil)
    netto_2010 = ohne_bnk / (1.0 + UMSATZSTEUERSATZ_2010)

    reihe = indexreihe(art)
    i2010, izi = index_2010(reihe), index_stichtag(reihe)
    faellig = index_faelligkeit()
    if fortschreiben:
        index_faktor = izi / i2010
        stichtag = INDEX_STAND
        # Auf einen Index fortzuschreiben, der selbst nicht nachgefuehrt ist,
        # sieht wie eine Fortschreibung aus und ist keine. Wer die Zahl liest,
        # soll das lesen koennen — nicht nur, wer das Werkzeug betreibt.
        if faellig["deutlich_alt"]:
            notizen.append(
                f"Der Baupreisindex steht auf Stand {INDEX_STAND} und ist seit "
                f"{faellig['alter_tage'] // 30} Monaten nicht nachgefuehrt. Die "
                f"Fortschreibung endet damit faktisch bei {INDEX_STAND}; alles "
                f"danach fehlt.")
        elif faellig["nachsehen"]:
            notizen.append(
                f"Der Baupreisindex steht auf Stand {INDEX_STAND}. Destatis gibt "
                f"die Reihe vierteljaehrlich heraus — Nachsehen lohnt sich.")
    else:
        index_faktor, stichtag = 1.0, "2010 (nicht fortgeschrieben)"
    netto = netto_2010 * index_faktor

    # § 36 Absatz 3 ImmoWertV: der Regionalfaktor ist ein „vom oertlich
    # zustaendigen Gutachterausschuss festgelegter Modellparameter". Aus
    # offenen Daten ist er nicht abzuleiten. Wer keinen nennt, rechnet mit 1,0
    # — und das Ergebnis sagt, dass das eine Annahme ist.
    if regionalfaktor is None:
        rf, rf_herkunft = 1.0, "platzhalter"
        notizen.append(
            "Kein Regionalfaktor angegeben. Gerechnet wurde mit 1,0. Der "
            "Regionalfaktor wird vom oertlich zustaendigen Gutachterausschuss "
            "festgelegt (§ 36 Absatz 3 ImmoWertV) und ist aus offenen Daten "
            "nicht abzuleiten.")
    else:
        # Vom Nutzer eingetragen: nutzer_gesetzt mit Pflicht-Fundstelle
        # (Konkretisierung II Ziff. 2, III Ziff. 6). Ohne Quelle laut abweisen.
        if not str(regionalfaktor_quelle or "").strip():
            raise NHKFehler("Regionalfaktor ohne Quelle: Bitte den Gutachterausschuss und das "
                            "Datum nennen (--quelle). Ohne Quelle ist er nicht verwendbar "
                            "(DR-0020 Nachtrag IV, Konkretisierung III).")
        rf, rf_herkunft = float(regionalfaktor), HK.NUTZER_GESETZT
        notizen.append(f"Regionalfaktor {rf} laut: {regionalfaktor_quelle}")
    netto *= rf

    # DR-0020: die schwaechste beteiligte Herkunft gewinnt. Der Tabellenwert
    # hat TABELLE_HERKUNFT, die Standardstufe ist belegt nur, wenn jemand sie
    # begruendet hat, und der Regionalfaktor ist ohne Angabe ein Platzhalter.
    beteiligte = [TABELLE_HERKUNFT,
                  "abgeleitet" if stufe_begruendet else "platzhalter",
                  rf_herkunft]
    herkunft = HK.schwaechste(beteiligte)

    return {
        "format": FORMAT,
        "gebaeudeart": art,
        "bezeichnung": bezeichnung,
        "standardstufe": stufe,
        "quelle": QUELLE,
        "fundstelle": FUNDSTELLE,
        "schritte": [
            {"schritt": "Tabellenwert NHK 2010",
             "wert_eur_je_m2_bgf": round(roh, 2),
             "bemerkung": "einschliesslich Umsatzsteuer und Baunebenkosten, "
                          "Kostenstand Jahresdurchschnitt 2010"},
            {"schritt": "Korrekturfaktoren", "faktor": round(faktor, 4),
             "wert_eur_je_m2_bgf": round(brutto, 2),
             "bemerkung": "; ".join(korrektur_notizen) or "keine angewendet"},
            {"schritt": "Baunebenkosten herausgerechnet",
             "anteil": bnk_anteil, "wert_eur_je_m2_bgf": round(ohne_bnk, 2),
             "bemerkung": f"die Gebaeudeart {art} fuehrt {bnk_prozent} % "
                          f"Baunebenkosten (KG 730/771 DIN 276); die Kalkulation "
                          f"fuehrt sie getrennt unter "
                          f"weitere_kosten.baunebenkosten_anteil"},
            {"schritt": "Umsatzsteuer herausgerechnet",
             "satz": UMSATZSTEUERSATZ_2010, "wert_eur_je_m2_bgf": round(netto_2010, 2),
             "bemerkung": "unser Kennwert ist netto"},
            {"schritt": "Baupreisindex", "faktor": round(index_faktor, 4),
             "reihe": INDEXREIHEN[reihe][0], "index_2010": round(i2010, 3),
             "index_stichtag": izi, "stand": stichtag,
             "index_alter_tage": faellig["alter_tage"],
             "wert_eur_je_m2_bgf": round(netto_2010 * index_faktor, 2),
             "bemerkung": INDEX_QUELLE},
            {"schritt": "Regionalfaktor", "faktor": rf, "herkunft": rf_herkunft,
             "wert_eur_je_m2_bgf": round(netto, 2)},
        ],
        "kg300_400_eur_je_m2_bgf": round(netto, 2),
        "herkunft": herkunft,
        "index_faellig": bool(fortschreiben and faellig["nachsehen"]),
        "index_deutlich_alt": bool(fortschreiben and faellig["deutlich_alt"]),
        "index_stand": INDEX_STAND,
        "hinweise": notizen,
        "vorbehalt":
            "Die Normalherstellungskosten 2010 sind ein Modell des "
            "Sachwertverfahrens nach ImmoWertV, keine Angebotskalkulation. Sie "
            "beschreiben die durchschnittlichen Herstellungskosten eines "
            "Gebaeudes dieser Art und Standardstufe, nicht den Preis eines "
            "bestimmten Bauvorhabens. Die Standardstufe waehlt ein Mensch und "
            "bestimmt das Ergebnis stärker als jede Fortschreibung: zwischen "
            "Stufe 3 und Stufe 5 liegen je nach Gebaeudeart 30 bis 90 Prozent. "
            "Ein Neubau nach heutigem Anforderungsniveau (GModG, Brandschutz, "
            "Barrierefreiheit) entspricht regelmaessig nicht der Stufe 3, "
            "sondern eher 4 oder 5. "
            "Und eine Schwaeche des Verfahrens, die niemand wegrechnen kann: "
            "der Baupreisindex misst die Preisaenderung eines gleich "
            "bleibenden Warenkorbs, nicht den gestiegenen Standard. Der "
            "fortgeschriebene Wert liegt fuer einen Neubau deshalb eher am "
            "unteren Rand. Er taugt als belegbare Untergrenze und fuer die "
            "erste Groessenordnung, nicht als Planungsansatz.",
    }


# ----------------------------------------------------------------- Bericht ---

def _z(x: float, n: int = 2) -> str:
    """Deutsche Schreibweise. Einmal an einer Stelle, nicht am Ende per Suchen
    und Ersetzen ueber den ganzen Text — das hat schon Kommas in Saetzen
    getroffen, die keine Zahlen waren."""
    t = f"{x:,.{n}f}"
    return t.replace(",", "\u0000").replace(".", ",").replace("\u0000", ".")


def bericht(erg: dict) -> str:
    z = [f"Normalherstellungskosten 2010 — {erg['gebaeudeart']} "
         f"{erg['bezeichnung']}, Standardstufe {erg['standardstufe']}", ""]
    for s in erg["schritte"]:
        teile = [f"  {s['schritt']:<32}"]
        if "faktor" in s:
            teile.append(f"x {_z(s['faktor'], 4):>8}")
        elif "anteil" in s:
            teile.append(f"/ {_z(1 + s['anteil'], 4):>8}")
        elif "satz" in s:
            teile.append(f"/ {_z(1 + s['satz'], 4):>8}")
        else:
            teile.append(" " * 10)
        teile.append(f"= {_z(s['wert_eur_je_m2_bgf']):>10} EUR/m2 BGF")
        z.append("  ".join(teile))
        if s.get("bemerkung"):
            z.append(f"      {s['bemerkung']}")
    z += ["",
          f"  Kennwert KG 300+400, netto, je m2 BGF: "
          f"{_z(erg['kg300_400_eur_je_m2_bgf'])} EUR",
          f"  Herkunft: {erg['herkunft']}",
          f"  Quelle:   {erg['quelle']}"]
    # Die Hinweise wurden gesammelt und dann nicht ausgegeben — darunter der
    # Regionalfaktor-Vermerk und die Faelligkeit des Baupreisindex.
    if erg.get("hinweise"):
        z += ["", "  HINWEISE"] + [f"  - {h}" for h in erg["hinweise"]]
    z += ["", "  VORBEHALT", "  " + erg["vorbehalt"]]
    return "\n".join(z)


def liste() -> str:
    z = ["Gebaeudearten der NHK 2010 (Anlage 4 ImmoWertV)", "",
         f"  {'Nr.':<6}{'Bezeichnung':<58}{'Stufe 3':>9}{'Stufe 4':>9}"
         f"{'Stufe 5':>9}{'BNK':>6}"]
    for k in sorted(GEBAEUDEARTEN, key=_rang):
        b, s3, s4, s5, bnk = GEBAEUDEARTEN[k]
        z.append(f"  {k:<6}{b[:56]:<58}{s3:>9}{s4:>9}{s5:>9}{bnk:>5} %")
    z += ["", "  Nicht enthalten (in der Fundstelle als Grafik veroeffentlicht):"]
    for k, b in NICHT_MASCHINENLESBAR.items():
        z.append(f"    {k}.x  {b}")
    return "\n".join(z)


def standbericht() -> str:
    """Was hier eingebaut ist und wie alt es ist.

    Die geladenen Bestaende stehen im Manifest neben den Daten
    (site-context/holen.py --pruefe-stand). Diese beiden stehen im Code und
    tauchen dort nicht auf — deshalb sagen sie es hier selbst.
    """
    f = index_faelligkeit()
    marke = "[!]" if f["nachsehen"] else "[ok]"
    return "\n".join([
        "Eingebaute Bestaende (Tabellen im Code, nicht ladbar)",
        "=" * 60,
        "  [ok] NHK 2010                Anlage 4 ImmoWertV, Kostenstand 2010",
        "        Der Kostenstand 2010 ist gewollt und altert nicht — er aendert",
        "        sich nur mit einer Aenderung der Verordnung.",
        "",
        f"  {marke} Baupreisindex           Stand {f['stand']}, "
        f"{f['alter_tage']} Tage alt",
        f"        {f['quelle']}",
        f"        Zyklus vierteljaehrlich, Nachsehen ab {f['zyklus_tage']} Tagen",
        f"        {f['fundstelle']}",
        "",
        ("  Nachfuehren heisst: die Quartalswerte in INDEXREIHEN und INDEX_STAND "
         "in\n  dieser Datei anpassen. Ein Download hilft hier nicht."
         if f["nachsehen"] else
         "  Beide Bestaende sind innerhalb ihres Zyklus."),
    ])


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description="Normalherstellungskosten 2010 (Anlage 4 ImmoWertV) in einen "
                    "Netto-Kennwert KG 300+400 je m2 BGF umrechnen.")
    p.add_argument("gebaeudeart", nargs="?",
                   help="Nummer der Gebaeudeart, z. B. 4.2 fuer ein "
                        "Mehrfamilienhaus mit 7 bis 20 WE")
    p.add_argument("--stufe", default=None, choices=list(STUFEN),
                   help="Standardstufe 3 (durchschnittlich), 4 (gehoben) oder "
                        f"5 (stark gehoben); ohne Angabe {STANDARDSTUFE_VORGABE}")
    p.add_argument("--stufe-begruendet", action="store_true",
                   help="die Standardstufe ist belegt, nicht geraten — hebt die "
                        "Herkunft des Ergebnisses von platzhalter auf abgeleitet")
    p.add_argument("--wohnungsgroesse", type=float, metavar="M2",
                   help="Wohnflaeche je Wohneinheit, fuer den Korrekturfaktor")
    p.add_argument("--grundrissart", choices=sorted(KORREKTUR_GRUNDRISSART),
                   help="Einspaenner bis Vierspaenner, fuer den Korrekturfaktor")
    p.add_argument("--regionalfaktor", type=float, metavar="F",
                   help="Regionalfaktor des oertlichen Gutachterausschusses "
                        "(§ 36 Absatz 3 ImmoWertV); ohne Angabe 1,0 als Platzhalter")
    p.add_argument("--quelle", metavar="TEXT",
                   help="Quelle des Regionalfaktors: Gutachterausschuss und Datum "
                        "(Pflicht, wenn --regionalfaktor gesetzt ist)")
    p.add_argument("--ohne-fortschreibung", action="store_true",
                   help="beim Kostenstand 2010 bleiben, nicht auf den Stichtag "
                        "umrechnen")
    p.add_argument("--stand", action="store_true",
                   help="zeigen, wie alt der eingebaute Baupreisindex ist — "
                        "und beenden")
    p.add_argument("--liste", action="store_true",
                   help="alle Gebaeudearten mit Kennwerten ausgeben")
    p.add_argument("--output", metavar="DATEI", help="Ergebnis als JSON schreiben")
    a = p.parse_args(argv)

    if a.stand:
        print(standbericht())
        return 0
    if a.liste:
        print(liste())
        return 0
    if not a.gebaeudeart:
        p.error("Gebaeudeart fehlt — --liste zeigt die moeglichen Nummern.")

    try:
        erg = ergebnis(a.gebaeudeart, a.stufe,
                       wohnungsgroesse_m2=a.wohnungsgroesse,
                       grundrissart=a.grundrissart,
                       regionalfaktor=a.regionalfaktor,
                       regionalfaktor_quelle=a.quelle,
                       stufe_begruendet=a.stufe_begruendet,
                       fortschreiben=not a.ohne_fortschreibung)
    except NHKFehler as f:
        print(str(f), file=sys.stderr)
        return 2

    if a.output:
        from pathlib import Path
        Path(a.output).write_text(json.dumps(erg, ensure_ascii=False, indent=2))
    print(bericht(erg))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
