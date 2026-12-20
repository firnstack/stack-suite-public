#!/usr/bin/env python3
"""Von der Adresse zur Antwort — die ganze Kette in einem Lauf.

Bis hierher war jeder Schritt ein eigener Befehl: Adresse auflösen, Kacheln
laden, Kontext bauen, Rechtsrahmen erfassen, Varianten zeichnen, rechnen,
übergeben, Bodenrichtwert holen, Residualwert rechnen. Das ist richtig für die
Arbeit an einem Projekt und falsch für die Frage, die am Anfang steht:

    Lohnt sich das? — und zwar vor dem Notartermin, nicht danach.

Dieses Modul beantwortet sie in einem Durchgang und in einer Datei. Es rechnet
nichts selbst nach: es ruft dieselben Programme auf, die ein Mensch aufruft, und
setzt ihre Ergebnisse zusammen. Wo etwas fehlt, wird es **angenommen, benannt und
gezählt** (`annahmen.py`) — die Antwort kommt, und daneben steht, worauf sie
steht.

    python3 machbarkeit.py "Domkloster 4, Köln" --arbeitsordner ./auskunft

**Rechnung und Darstellung sind getrennt.** `rechne()` liefert ein
`machbarkeit.json`, `seite()` rendert daraus die Seite. Eine Oberfläche mit
Adressfeld ruft später dieselben zwei Funktionen auf — sie ist eine andere
Verpackung, kein zweites Werkzeug.

**Wo die Grenze zu DR-0002 liegt.** Die Stellung des Baukörpers auf dem
Grundstück ist hier eine *Annahme*, kein Entwurf und keine Optimierung: ein
achsparalleles Rechteck, das die zulässige Grundfläche ausschöpft und die
Abstandsflächen einhält. Es trägt `herkunft: platzhalter` und den ausdrücklichen
Vermerk, dass es keine Entwurfsleistung ist. Ein Solver, der die beste Stellung
sucht, wäre etwas anderes — und der bleibt nach DR-0002 Spezifikation, bis der
Mitgründer da ist.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

import annahmen as A
import ausgang as AG
import beispielrechnung as BR
import entscheide
import fassung
import kennzahlen as K
import recht
import vorfuehrung as VF
import lagechips as LC
import kurztexte as KT
import stil as ST
from sitecontext import herkunft as HK  # Pfad steht nach `import recht`
from sitecontext import netzfehler as NF

HIER = Path(__file__).resolve().parent
SITE = HIER.parents[1] / "site-context"
DATEN = HIER.parents[1] / "daten"
FORMAT = "firn-machbarkeit"


# ------------------------------------------------------------------ Schritte

URSACHE_MAX = 400


def _ursache(zeilen: list[str]) -> str:
    """Die eine Zeile, die sagt, was los ist.

    Protokolle zeigen die erste Zeile. Bei einem Traceback ist die erste Zeile
    "Traceback (most recent call last):" — die nutzloseste Diagnose, die es
    gibt, und genau die stand am 13.09.2026 auf dem Bildschirm. Bei einem
    Traceback traegt die *letzte* Zeile die Ursache.
    """
    # Review 30.11.2026, Fund 2: die Zeile ging ungefiltert hinaus. Jetzt
    # ohne vorangestellte Python-Warnung und durch die Ausgangsschranke
    # (ausgang.py), *vor* dem Kürzen, damit kein halber Pfad stehen bleibt.
    zeilen = AG.ohne_warnungen(zeilen)
    if not zeilen:
        return "ohne Meldung"
    if zeilen[0].startswith("Traceback"):
        return f"Fehler im Werkzeug: {AG.oeffentlich(zeilen[-1])[:150]}"
    # Sichtprüfung am Dienst 29.11.2026 (#213, Eingabe „nicht gefunden“): die
    # Meldung aus #215 ist mit Rat rund 250 Zeichen lang und endete auf der
    # Seite nach „sechsstellige“ — mitten im Wort, der Rat abgeschnitten. Die
    # volle Meldung stand nur in `ausgabe`, und die liefert /stand öffentlich
    # seit #216 nicht mehr. Also: ganz bis URSACHE_MAX, sonst an einer
    # Wortgrenze mit „…“ — nie stumm mitten im Wort.
    z = AG.oeffentlich(zeilen[0])
    if len(z) <= URSACHE_MAX:
        return z
    return z[:URSACHE_MAX].rsplit(" ", 1)[0] + " …"


# #216: die oeffentliche Zeile, wenn ein Landesbestand fehlt. Sie sagt, dass
# hier nicht nachgesehen wurde — nicht, dass es dort nichts gibt (DR-0032).
NICHT_AUSGEWERTET = "hier nicht ausgewertet — der Landesbestand liegt nicht vor"


class Lauf:
    """Protokoll der Schritte — was lief, was übersprungen wurde, was fehlt."""

    def __init__(self, ordner: Path, neu: bool, leise: bool = False,
                 zeitgrenze: float | None = None):
        self.ordner = ordner
        self.neu = neu
        self.leise = leise
        # Eine Zeitgrenze je Schritt, nicht je Lauf: der Lauf besteht aus
        # Teilprozessen, und nur die lassen sich sauber abbrechen. Oertlich
        # gibt es keine — wer selbst wartet, entscheidet selbst, wie lange.
        self.zeitgrenze = zeitgrenze
        self.schritte: list[dict] = []
        # Vorfuehrlauf (vorfuehrung.py): kein Schritt, der Daten holt.
        self.vorfuehrung = False
        # #201: welcher Schritt einen Dienst des Landes nicht erreicht hat.
        self.nicht_erreichbar: str | None = None

    def melde(self, name: str, zustand: str, text: str = "",
              ausgabe: str = "", betrieb: str = "") -> None:
        # `text` ist die Zeile fuer den Bildschirm, `ausgabe` die vollstaendige
        # Meldung des Schrittes. Ohne sie ist ein gescheiterter Lauf nur aus der
        # Erinnerung zu diagnostizieren — und die reicht nicht.
        #
        # #216 (Chat 01, 28.11.2026): `text` ist oeffentlich — live auf der
        # Laufseite, auf der Abbruchseite, in der Auskunft. Dort stand
        # "kein Bauleitplan-GeoPackage — holen.py --bauleitplaene": ein Befehl,
        # den ein Besucher nicht ausfuehren kann, und ein Mangel, der unserer
        # ist. Was der Betreiber tun muss, steht in `betrieb`, wie
        # `betreiber_muss` in annahmen.py, und erscheint nur oertlich.
        # Review 30.11.2026, Fund 2: `text` ist öffentlich, also geht er hier
        # durch die Ausgangsschranke — an der einen Stelle, die jeder
        # Schritttext passiert, nicht an jeder Seite, die ihn zeigt.
        satz = {"schritt": name, "zustand": zustand, "text": AG.oeffentlich(text)}
        if ausgabe:
            satz["ausgabe"] = ausgabe[:4000]
        if betrieb:
            satz["betrieb"] = betrieb
        self.schritte.append(satz)
        if not self.leise:
            marke = {"gelaufen": "[x]", "vorhanden": "[=]", "uebersprungen": "[ ]",
                     "gescheitert": "[!]"}[zustand]
            print(f"  {marke} {name:<28} {text[:60]}"
                  + (f" — {betrieb}" if betrieb else ""))

    def ruf(self, name: str, befehl: list[str], ergebnis: Path,
            cwd: Path = HIER) -> bool:
        """Einen Schritt aufrufen — oder sein Ergebnis benutzen, wenn es da ist."""
        # Der Schritt laeuft mit `cwd=HIER`. Ein relativer Pfad waere dort ein
        # anderer als hier — und das faellt erst auf, wenn der Schritt schreiben
        # will. Also gar nicht erst zulassen.
        if not ergebnis.is_absolute():
            raise ValueError(
                f"Schritt {name!r} bekaeme den relativen Pfad {ergebnis} — "
                f"im Arbeitsverzeichnis des Schrittes zeigt der woandershin. "
                f"Pfade absolut machen, bevor sie in einen Schritt gehen.")
        if ergebnis.exists() and not self.neu:
            self.melde(name, "vorhanden", f"{ergebnis.name} liegt vor")
            return True
        if self.vorfuehrung and name.startswith(VF.HOLT):
            # Lieber kein Lauf als einer, der echte Landesdaten an der
            # Koordinate mit dem erfundenen Datensatz mischt.
            raise SystemExit(f"Vorführlauf: Schritt {name!r} würde Daten holen "
                             f"— {ergebnis.name} fehlt im Datensatz.")
        try:
            p = subprocess.run([sys.executable] + befehl, cwd=cwd,
                               capture_output=True, text=True,
                               timeout=self.zeitgrenze)
        except subprocess.TimeoutExpired:
            self.melde(name, "gescheitert",
                       f"Zeitgrenze von {self.zeitgrenze:g} s ueberschritten und "
                       f"abgebrochen")
            return False
        if p.returncode == 3:
            # Verabredeter Rueckgabewert: der Schritt lief, aber an diesem Punkt
            # gibt es den gesuchten Wert nicht. Das als "gescheitert" zu melden
            # liest sich wie eine Stoerung des Werkzeugs — es ist aber die
            # Auskunft. Beobachtet an Koeln-Chorweiler, wo es keinen
            # Immobilienrichtwert gibt.
            zeilen = [z for z in (p.stdout or p.stderr).strip().splitlines()
                      if z.strip()]
            self.melde(name, "uebersprungen", _ursache(zeilen))
            return False
        if p.returncode == NF.NICHT_ERREICHBAR:
            # #201: kein Befund, eine Störung beim Land. Die technische Zeile
            # bleibt in der Klappe des Schrittes, nicht in der Kachel.
            roh = (p.stderr or p.stdout).strip()
            self.melde(name, "gescheitert", KT.SCHRITT_NICHT_ERREICHBAR, roh)
            self.nicht_erreichbar = self.nicht_erreichbar or name
            return False
        if p.returncode != 0:
            roh = (p.stderr or p.stdout).strip()
            zeilen = [z for z in roh.splitlines() if z.strip()]
            self.melde(name, "gescheitert", _ursache(zeilen), roh)
            return False
        self.melde(name, "gelaufen", ergebnis.name)
        return True


# Unter dieser Seitenlaenge ist ein Rechteck kein Gebaeude mehr, sondern eine
# Mauer. Dann ist "geht nicht" die richtige Antwort, nicht eine kleinere Zahl.
MINDESTSEITE = 3.0


def abstandsformel(regelwerk: dict) -> str:
    """Wie die Abstandsflaeche zustande kommt — fuer Meldungen, nicht fuer die Rechnung."""
    return (f"{regelwerk.get('abstandsflaeche_faktor') or 0.4} H, mindestens "
            f"{regelwerk.get('abstandsflaeche_min_m') or 3.0} m")


def _schwerpunkt(ring: list) -> list[float]:
    """Flaechenschwerpunkt des Grundstuecks — nicht die Mitte seiner Bounding Box."""
    a = cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        f = x1 * y2 - x2 * y1
        a += f
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    if abs(a) < 1e-9:
        xs = [q[0] for q in ring]
        ys = [q[1] for q in ring]
        return [(min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2]
    a *= 0.5
    return [cx / (6 * a), cy / (6 * a)]


def _hauptrichtung(ring: list) -> float:
    """Die Richtung, in der das Grundstueck liegt — Grad, wie `drehung_grad`.

    Ein achsparalleles Rechteck ist auf einem diagonal geschnittenen Grundstueck
    sinnlos. Am Koelner Beispiel vom 13.09.2026: Bounding Box 1288 m2,
    Grundstueck 360 m2 — jedes achsparallele Rechteck haengt zur Haelfte beim
    Nachbarn. Gesucht wird deshalb das flaechenkleinste umschliessende Rechteck;
    dessen eine Seite liegt immer auf einer Kante, es genuegt also, die
    Kantenrichtungen durchzuprobieren.

    Das ist keine Entwurfsoptimierung (DR-0002), sondern das Ablesen einer
    Richtung, die im Grundstueck schon steckt — und wie jede Annahme hier im
    Kubatur-Werkzeug zu ersetzen.
    """
    bestes = None
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if math.hypot(x2 - x1, y2 - y1) < 1e-6:
            continue
        w = math.atan2(y2 - y1, x2 - x1)
        ca, sa = math.cos(w), math.sin(w)
        us = [q[0] * ca + q[1] * sa for q in ring]
        vs = [-q[0] * sa + q[1] * ca for q in ring]
        flaeche = (max(us) - min(us)) * (max(vs) - min(vs))
        if bestes is None or flaeche < bestes[0] - 1e-9:
            bestes = (flaeche, math.degrees(w))
    return round(bestes[1], 2) if bestes else 0.0


def _liegt_drauf(mitte: list[float], breite: float, tiefe: float, drehung: float,
                 ring: list, abstand: float = 0.0) -> bool:
    """Liegt der Grundriss samt Abstandsflaeche auf dem Grundstueck?

    Geprueft wird das um `abstand` aufgeweitete Rechteck — die Abstandsflaeche
    muss nach § 6 BauO NRW auf dem eigenen Grundstueck liegen. Der frueher
    benutzte Einzug aus der Bounding Box ist dafuer kein Nachweis: auf einem
    schraeg geschnittenen Grundstueck ist auch das gedrehte Rechteck nicht
    deckungsgleich mit dem Zuschnitt. Ecken und Kantenmitten genuegen fuer eine
    Annahme; den Nachweis fuehrt ohnehin kennzahlen.py, nicht diese Funktion.
    """
    ecken = K.rechteck(mitte, breite + 2 * abstand, tiefe + 2 * abstand, drehung)
    punkte = list(ecken)
    for i in range(4):
        x1, y1 = ecken[i]
        x2, y2 = ecken[(i + 1) % 4]
        punkte.append([(x1 + x2) / 2, (y1 + y2) / 2])
    return all(K.punkt_in_polygon(q, ring) for q in punkte)


def bauhuelle_annahme(kontext: dict, regelwerk: dict, geschosse: int,
                      geschosshoehe: float) -> dict:
    """Ein Rechteck, das die zulässige Grundfläche ausschöpft. **Kein Entwurf.**

    Bewusst das Einfachste, was verteidigbar ist: das Grundstück in seine eigene
    Hauptrichtung gedreht, um die Abstandsfläche eingerückt, dann so weit
    verkleinert, dass GRZ *und* GFZ eingehalten sind und Grundriss samt
    Abstandsfläche auf dem Grundstück liegen. Das findet nicht die beste
    Stellung und sucht auch nicht danach — es zeigt, welche Grundfläche
    überhaupt zulässig wäre, damit die Rechnung dahinter eine Zahl hat.

    Passt mit Abstandsfläche nichts, ist das ein Befund über das Grundstück und
    kein Grund abzubrechen: gezeigt wird dann, was ohne Abstandsfläche darauf
    passt — ausdrücklich als das, was es ist. Ob grenzständig gebaut werden
    darf, beantwortet das Bauamt, nicht dieses Werkzeug.

    Wer das für einen Entwurf hält, irrt sich: ein Baukörper, der nicht am
    Bestand, an der Erschließung, an der Belichtung und an einem Grundriss
    geprüft ist, ist eine Flächenangabe in Rechteckform.
    """
    ring = kontext["grundstueck"]["ring_lokal"]
    hoehe = geschosse * geschosshoehe
    abstand = max(regelwerk.get("abstandsflaeche_faktor") or 0.4, 0.0) * hoehe
    abstand = max(abstand, regelwerk.get("abstandsflaeche_min_m") or 3.0)

    # U5.7 (16.11.2026): Drehung in [0, 180). Ein Rechteck um 180° gedreht ist
    # dasselbe Rechteck; der Schieber der 3D-Seite reicht von 0 bis 180, und
    # bei −162,68° stand er am Anschlag. Gerundet wird nicht: runde
    # Startwerte änderten in der Messung Befunde und bis +7 % Fläche (Regel
    # Chat 01: dann bleibt der Startwert genau).
    # Auf die zwei Stellen von _hauptrichtung zurück: −162,68 % 180 ist in
    # Gleitkomma 17,319999…, und das stünde so im Feld.
    drehung = round(_hauptrichtung(ring) % 180.0, 2) % 180.0
    a = math.radians(drehung)
    ca, sa = math.cos(a), math.sin(a)
    us = [q[0] * ca + q[1] * sa for q in ring]
    vs = [-q[0] * sa + q[1] * ca for q in ring]
    mitte = [round(v, 3) for v in _schwerpunkt(ring)]

    def nein(grund: str) -> dict:
        return {"moeglich": False, "begruendung": grund}

    if not K.punkt_in_polygon(mitte, ring):
        return nein("Der Flaechenschwerpunkt liegt nicht auf dem Grundstueck "
                    "(einspringender Zuschnitt). Ein mittig gestelltes Rechteck ist "
                    "hier keine brauchbare Annahme — Baukoerper im Kubatur-Werkzeug "
                    "von Hand stellen.")

    # Zwei Grenzen, nicht eine. Die GRZ begrenzt die Grundflaeche, die GFZ die
    # Geschossflaeche — bei mehreren Geschossen ist meist die GFZ die engere.
    # Wer nur die GRZ einhaelt, legt eine Huelle vor, die die eigene Ampel auf
    # Rot stellt: genau das ist am 13.09.2026 passiert (GFZ 1,788 gegen 1,519).
    grundstueck = float(kontext["grundstueck"]["flaeche_m2"])
    grz = regelwerk.get("grz_rahmen") or regelwerk.get("grz_max")
    gfz = regelwerk.get("gfz_rahmen") or regelwerk.get("gfz_max")
    grenzen = {}
    if grz:
        grenzen["GRZ"] = grundstueck * float(grz)
    if gfz and geschosse > 0:
        grenzen["GFZ"] = grundstueck * float(gfz) / geschosse

    def af_nach_kennzahlen(b: float, t: float) -> bool:
        """Liegen alle Abstandsflächen auf dem Grundstück — nach der **einen**
        Rechnung der Kennzahlen (#200, 16.11.2026)?

        Bis dahin bemaß die Hülle den Abstand mit H = Geschosse ×
        Geschosshöhe. `kennzahlen.py` und die 3D-Seite rechnen H je Wand, mit
        Zuschlag am Hang (§ 6 Abs. 4 Sätze 4 und 5) und für das Dach (Satz 7).
        Am Hang war die Hülle deshalb zu groß, die Auskunft sagte
        „eingehalten“, die 3D-Seite Rot (Kölner Flurstück, Wand 3: 3,70 statt
        3,60 m). Keine zweite Formel hier: die Hülle fragt die Kennzahlen. Mit
        einer Annahme nach § 6 Abs. 5 Satz 5 zählt die strenge Fläche.
        """
        probe = {"name": "Hülle", "baukoerper": [{
            "id": "K1", "mitte": mitte, "breite": b, "tiefe": t, "drehung_grad": drehung,
            "geschosse": geschosse, "geschosshoehe_m": geschosshoehe}]}
        flaechen = K.rechne_variante(probe, kontext, regelwerk)["baukoerper"][0]["abstandsflaechen"]
        return all(f["auf_grundstueck"] and f.get("auf_grundstueck_streng") is not False
                   for f in flaechen)

    def mass_fuer(soll_abstand: float):
        """Groesstes Rechteck, das Grenzen, Zuschnitt und `soll_abstand` einhaelt."""
        b = (max(us) - min(us)) - 2 * soll_abstand
        t = (max(vs) - min(vs)) - 2 * soll_abstand
        if b <= 0 or t <= 0:
            return None
        grenze = min(grenzen.values()) if grenzen else b * t
        gebunden = b * t > grenze > 0
        if gebunden:
            f = (grenze / (b * t)) ** 0.5
            b, t = b * f, t * f
        for _ in range(80):
            # Unter der Mindestseite ist das Rechteck kein Gebaeude mehr — dann
            # ist "geht nicht" die richtige Antwort, nicht eine kleinere Zahl.
            if b < MINDESTSEITE or t < MINDESTSEITE:
                return None
            if _liegt_drauf(mitte, b, t, drehung, ring, soll_abstand) and (
                    soll_abstand == 0.0
                    or af_nach_kennzahlen(math.floor(b * 100) / 100, math.floor(t * 100) / 100)):
                return b, t, gebunden
            b, t = b * 0.96, t * 0.96
            gebunden = False        # jetzt bindet der Zuschnitt, nicht die Grenze
        return None

    mass = mass_fuer(abstand)
    ohne_abstandsflaeche = mass is None
    if mass is None:
        mass = mass_fuer(0.0)
    if mass is None:
        return nein(f"Auf diesem Zuschnitt bleibt in der Hauptrichtung des "
                    f"Grundstuecks kein Rechteck von {MINDESTSEITE:.0f} m Seitenlaenge "
                    f"uebrig — auch ohne Abstandsflaeche nicht. Baukoerper im "
                    f"Kubatur-Werkzeug von Hand stellen.")
    breite, tiefe, gebunden = mass

    # Abrunden, nicht kaufmaennisch runden: sonst steht die Flaeche nach dem
    # Runden einen Hauch ueber der Grenze, und die eigene Ampel springt auf Rot.
    breite = math.floor(breite * 100) / 100
    tiefe = math.floor(tiefe * 100) / 100
    bindend = (min(grenzen, key=lambda k: grenzen[k]) if gebunden and grenzen
               else "Grundstückszuschnitt")
    warnung = ("" if not ohne_abstandsflaeche else
               f" ACHTUNG: Mit {abstand:.1f} m Abstandsfläche passt hier nichts auf das "
               f"Grundstück. Gezeigt ist, was ohne Abstandsfläche darauf passt — "
               f"freistehend ist das nicht zulässig. Realistisch ist grenzständige "
               f"Bauweise; ob sie hier geht, beantwortet das Bauamt.")
    return {
        "moeglich": True,
        "abstandsflaeche_eingehalten": not ohne_abstandsflaeche,
        "baukoerper": [{"id": "K1", "mitte": mitte,
                        "breite": breite, "tiefe": tiefe,
                        "drehung_grad": drehung, "geschosse": geschosse,
                        "geschosshoehe_m": geschosshoehe}],
        "abstandsflaeche_m": round(abstand, 2),
        "zulaessige_grundflaeche_m2": round(min(grenzen.values()), 1) if grenzen else None,
        "bindende_grenze": bindend,
        "grenzen_m2": {k: round(v, 1) for k, v in grenzen.items()},
        "vermerk": f"Rechteck in der Hauptrichtung des Grundstücks ({drehung:.1f} Grad), "
                   f"Grundfläche auf das zulässige Maß verkleinert — bindend ist hier "
                   f"{bindend}. Keine Entwurfsleistung: weder Bestand noch "
                   f"Erschließung, Belichtung oder Grundriss sind geprüft.{warnung}",
    }


# ------------------------------------------------------------------ Rechnung

BPLAN_ERSATZ = ("mit Fundstelle aus der Planurkunde abschreiben "
                "(Textteil oder Planzeichnung, Nummer der Festsetzung)")


def _mass_hinweis(feld: str, nach_bplan: bool) -> str:
    """Woher ein Mass der baulichen Nutzung zu ersetzen waere.

    Im § 30 steht es in der Planurkunde. Im § 34 gibt es keine Festsetzung, auf
    die man verweisen koennte — das Mass kommt aus der naeheren Umgebung, und
    verbindlich wird es erst mit einer Bauvoranfrage.
    """
    if feld == "bezugspunkt_m_nhn":
        return "Auskunft Bauamt zum Höhenbezugspunkt"
    if nach_bplan:
        # Bis zum 27.10.2026 "Festsetzung aus dem B-Plan" — neben einem
        # Platzhalter (#140) las sich das wie die Behauptung, der Wert SEI
        # eine, gerade im Vorführlauf mit erfundenem Plan.
        return BPLAN_ERSATZ
    return "Bauvoranfrage — im § 34 gibt es keine Festsetzung, auf die man sich beruft"


def _schon_belegt(satz, name: str) -> bool:
    """Steht zu diesem Namen schon eine Auskunft im Satz?

    Die Schritte 7b und 7d belegen den Verkaufspreis amtlich. Fehlt danach die
    Kalkulationsgrundlage, darf Schritt 8 ihn nicht pauschal auf
    "nicht_ableitbar" zuruecksetzen — das loescht eine Auskunft, die vorliegt.
    """
    schon = next((x for x in satz if x.name == name), None)
    return schon is not None and schon.herkunft != "nicht_ableitbar"


# Was eine offene Annahme in einen naechsten Schritt uebersetzt: welche
# Unterlage, von welcher Stelle, und was sie am Ergebnis aendert. Gruppiert
# nach Unterlage und nicht nach Feld — wer zum Bauamt geht, klaert dort sechs
# Annahmen auf einmal, und eine Liste mit sechs Zeilen dafuer ist keine
# Arbeitsanweisung, sondern eine Tabelle.
# Der Zustand bleibt ein Bezeichner, seine Beschriftung ist Prosa.
ZUSTAND_UESG = {
    "rot": "im festgesetzten oder vorläufig gesicherten Gebiet",
    "gelb": "im ermittelten Gebiet",
    # Befund „hinweis“ unter dem Sammelwert „gruen“ (Block 160)
    # „kein Verbot“ wäre eine Rechtsaussage ohne Fundstelle (Chat 01, 21.11.2026)
    "hinweis": "in einer Rückhaltefläche oder einem früher überfluteten Gebiet; ob das "
               "für Ihr Vorhaben etwas ändert, ist nicht geprüft",
    "gruen": "in keiner der geprüften Ebenen",
    "unbekannt": "Ergebnis nicht lesbar — nicht beurteilbar",
}

ZUSTAND_WSG = {
    "rot": "in Zone I oder II eines Wasserschutzgebiets",
    "gelb": "in Zone III oder IV eines Wasserschutzgebiets",
    # beide unter dem Sammelwert „gelb“ (Block 160)
    "geplant_eng": "in Zone I oder II eines Gebiets in Ausweisung — die Verordnung "
                   "ist noch nicht in Kraft",
    "zone_unbekannt": "in einem Wasserschutzgebiet, Zone nicht lesbar — kann Zone I oder II sein",
    "gruen": "in keinem Wasserschutzgebiet",
    "unbekannt": "Ergebnis nicht lesbar — nicht beurteilbar",
}

ZUSTAND_LAERM = {
    # „Auslöse…“ entfällt: eine Empfehlung, kein Grenzwert (Chat 01, 21.11.2026)
    "gelb": "über dem kurzfristigen Umwelthandlungsziel des Umweltbundesamts — "
            "eine Empfehlung, kein Grenzwert",
    "hinweis": "in der Lärmkarte, unter dem kurzfristigen Umwelthandlungsziel des Umweltbundesamts",
    # beide unter Sammelwerten (Block 160)
    "pegel_unbekannt": "in der Lärmkarte, Pegelklasse nicht lesbar — kann über dem "
                       "Umwelthandlungsziel des Umweltbundesamts liegen",
    "abdeckung_offen": "ob der Landesbestand diese Gemeinde führt, ist nicht geprüft",
    "gruen": "in keiner Lärmkarte",
    "unbekannt": "Ergebnis nicht lesbar — nicht beurteilbar",
    # Nicht dasselbe wie „gruen". Der Landesbestand und der Kartendienst
    # führen die Ballungsräume nicht; dort sagt diese Kette nichts, statt
    # „leise" zu sagen (berichtigt am 05.10.2026).
    # #211 (b), Chat 01 22.11.2026: überall dieselbe Wendung.
    "nicht_kartiert": "außerhalb der vom Land kartierten Gebiete — "
                      "hier kartiert die Stadt selbst; für diese Lage nicht ausgewertet",
}

ZUSTAND_HWRM = {
    "rot": "im überfluteten Gebiet",
    "gelb": "im überfluteten Gebiet bei HQ100 oder hinter einer Schutzanlage",
    "hinweis": "nur beim Extremereignis betroffen",
    "gruen": "in keinem Szenario der Gefahrenkarte",
    # kein Szenario getroffen, aber die Flächen „ohne technischen
    # Hochwasserschutz“ führt nur der Kartendienst (Fund 20.11.2026)
    # Das Offene zuletzt, aber nicht beruhigend vorweg (Chat 01, 21.11.2026, § 2)
    "schutz_offen": "kein Treffer in den Szenarien der Datei — ob eine Schutzanlage "
                    "das Grundstück trocken hält, zeigt nur der Kartendienst; das ist "
                    "nicht geprüft",
}

SCHRITTGRUPPEN = [
    {"schluessel": "planungsrecht",
     "betrifft": ("rechtsfall", "grz_max", "gfz_max", "vollgeschosse_max",
                  "gh_max_m", "bezugspunkt_m_nhn"),
     "titel": "Planungsrechtliche Auskunft einholen",
     "bei": "Bauaufsicht der Gemeinde — Auskunft nach § 34 oder "
            "Bauvoranfrage; bei einem Bebauungsplan die Planurkunde mit "
            "Textteil und Begründung",
     "wirkt": "Legt das Maß der baulichen Nutzung fest. Solange es aus der "
              "näheren Umgebung genähert ist, steht die gesamte Bauhülle auf "
              "einer Schätzung — und mit ihr die BGF und jede Zahl darauf."},
    {"schluessel": "entwurf",
     "betrifft": ("bauhuelle", "geschosse"),
     "titel": "Baukörper stellen statt annehmen",
     "bei": "im Kubatur-Werkzeug selbst, oder mit einem Entwurfsverfasser",
     "wirkt": "Die angenommene Hülle ist ein Rechteck in der Hauptrichtung "
              "des Grundstücks. Ein gestellter Baukörper ersetzt sie — dann "
              "ist die BGF eine Entscheidung und keine Vermutung."},
    {"schluessel": "wohnflaeche",
     "betrifft": ("wohnflaeche_je_bgf",),
     "titel": "Wohnflächenanteil aus einem Grundriss belegen",
     "bei": "Entwurfsverfasser; ersatzweise BKI-Kennwerte für vergleichbare "
            "Gebäude",
     "wirkt": "Geht linear in den Erlös ein. Zwischen 55 und 75 Prozent "
              "liegt ein Drittel verkäufliche Fläche."},
    {"schluessel": "erloes",
     "betrifft": ("verkaufspreis_eur_je_m2_wfl",),
     "titel": "Verkaufspreis belegen",
     "bei": "Gutachterausschuss (Kaufpreissammlung, Grundstücksmarktbericht), "
            "Maklerauskunft, drei vergleichbare Objekte",
     "wirkt": "Die stärkste Einzelgröße der Rechnung. Gemeint ist der Preis "
              "zum Zeitpunkt der Fertigstellung."},
    {"schluessel": "kosten",
     "betrifft": ("kg300_400_eur_je_m2_bgf", "kennwerte_je_gewerk"),
     "titel": "Baukosten belegen",
     "bei": "Generalunternehmer-Richtpreisangebot, BKI-Baukostenkennwerte, "
            "eigene abgerechnete Projekte",
     "wirkt": "Der Modellwert aus den Normalherstellungskosten beschreibt ein "
              "Durchschnittsgebäude, nicht dieses Vorhaben — und liegt für "
              "einen Neubau nach heutigem Anforderungsniveau eher am unteren "
              "Rand."},
    {"schluessel": "baugrund",
     "betrifft": ("kg100_200_eur_je_m2_grundstueck",),
     "titel": "Baugrund, Altlasten und Kampfmittel klären",
     # Hier stand "Altlastenkataster und Kampfmittelauskunft der Gemeinde".
     # Beides ist falsch adressiert: das Kataster fuehrt die Untere
     # Bodenschutzbehoerde des Kreises oder der kreisfreien Stadt nach § 8
     # LBodSchG NRW, die Kampfmittelauskunft gibt der
     # Kampfmittelbeseitigungsdienst der Bezirksregierung. Wer an die
     # Gemeinde schreibt, wartet auf eine Antwort, die dort niemand geben
     # kann.
     "bei": "Vier Stellen, und keine davon antwortet online: "
            "Baugrundgutachter (Baugrunduntersuchung nach DIN 4020); "
            "Untere Bodenschutzbehörde des Kreises oder der kreisfreien "
            "Stadt für das Altlastenkataster (§ 8 LBodSchG NRW, Auskunft auf "
            "Antrag); Kampfmittelbeseitigungsdienst der Bezirksregierung für "
            "die Luftbildauswertung; die Gemeinde für Erschließungsbeiträge",
     "wirkt": "Die Position mit der größten Spannweite: auf einer Wiese nahe "
              "null, auf einem Gewerbegrundstück der Posten, der das Projekt "
              "kippt. Für keinen dieser vier Punkte gibt es einen offenen "
              "Datensatz, aus dem sich etwas ableiten ließe — deshalb bleibt "
              "dieser Wert in jeder Auskunft ein Platzhalter, bis jemand "
              "gefragt hat. Der Kampfmittelverdacht ist dabei der Posten, "
              "der am häufigsten vergessen wird: er kostet nichts, solange "
              "niemand sucht, und hält den Bau auf, sobald der Bagger steht."},
    {"schluessel": "ansaetze",
     "betrifft": ("vertriebskosten_anteil", "baunebenkosten_anteil",
                  "wagnis_gewinn_anteil", "finanzierung_anteil",
                  "kg500_anteil_kg300_400", "kg600_eur",
                  "notar_und_grundbuch", "makler", "kalkulationsgrundlage"),
     "titel": "Die eigenen Kalkulationsansätze belegen",
     "bei": "eigene abgerechnete Projekte, Angebote, Maklervertrag, "
            "Notariat, Bankauskunft zur Bauzeitfinanzierung",
     "wirkt": "Geschätzte Ansätze sind zulässig und werden als Platzhalter "
              "geführt — sie halten aber die Herkunft des gesamten Ergebnisses "
              "unten. Jeder belegte Ansatz hebt sie ein Stück."},
    {"schluessel": "wasserschutz",
     "betrifft": ("wasserschutzgebiet",),
     "titel": "Schutzgebietsverordnung lesen",
     "bei": KT.WASSERBEHOERDE + "; "
            "die Verordnung selbst steht im Amtsblatt der Bezirksregierung, "
            "die sie erlassen hat",
     "wirkt": "Anders als beim Hochwasser steht hier nicht im Gesetz, was "
              "verboten ist — § 52 WHG erlaubt der Verordnung nur, es zu "
              "regeln. Jedes Gebiet hat deshalb seine eigene. In Zone I und "
              "II ist die Errichtung baulicher Anlagen in aller Regel "
              "untersagt, in Zone III an Auflagen gebunden; welche, sagt nur "
              "die Urkunde. § 52 Absatz 1 Satz 2 WHG kennt Ausnahme und "
              "Befreiung."},
    {"schluessel": "hochwasser",
     "betrifft": ("ueberschwemmungsgebiet",),
     "titel": "Hochwasserrechtliche Lage klären",
     "bei": KT.WASSERBEHOERDE + "; die "
            "Festsetzungsverordnung steht im Amtsblatt der Bezirksregierung",
     "wirkt": "Vor allem anderen: in einem festgesetzten oder vorläufig "
              "gesicherten Überschwemmungsgebiet ist die Errichtung baulicher "
              "Anlagen nach § 78 Absatz 4 WHG untersagt. § 78 Absatz 5 lässt "
              "die Genehmigung im Einzelfall zu — ob sie hier in Betracht "
              "kommt, sagt nur die Behörde. Ohne diese Auskunft steht jede "
              "Zahl unter dem Vorbehalt, dass überhaupt gebaut werden darf."},
    {"schluessel": "stellplaetze",
     "betrifft": ("stellplatzschluessel_je_we", "kosten_je_stellplatz_eur"),
     "titel": "Stellplatzpflicht und Ablöse klären",
     "bei": "Stellplatzsatzung der Gemeinde — § 48 BauO NRW 2018 überlässt "
            "ihr die Zahl; die Ablösebeträge stehen in derselben Satzung. "
            "Für die Bauart: ein Angebot",
     "wirkt": "Der Schlüssel entscheidet über die Zahl der Plätze, die "
              "Bauart über ihren Preis — zwischen einem ebenerdigen Platz "
              "und einem in der Tiefgarage liegt eine Größenordnung. Nicht "
              "modelliert ist die Tiefgarage als Bauteil: ihre Grundfläche "
              "zählt nach § 19 Absatz 4 BauNVO auf die GRZ und kann die "
              "Hülle einschränken."},
    {"schluessel": "boden",
     "betrifft": ("bodenrichtwert_eur_je_m2",),
     "titel": "Bodenrichtwert amtlich beziehen",
     "bei": "Gutachterausschuss der Gemeinde — schriftliche Auskunft statt "
            "Kartendienst",
     "wirkt": "Der Vergleichsmaßstab, an dem sich der errechnete tragbare "
              "Preis messen lassen muss."},
]

# Ein roter Befund ist kein offener Wert, sondern ein Widerspruch — und
# gehoert deshalb als eigener Schritt vor alle anderen.
SCHRITT_HOCHWASSER = {
    "titel": "Hochwasserrechtliche Lage klären — vor allem anderen",
    "bei": KT.WASSERBEHOERDE + "; die "
           "Festsetzungsverordnung steht im Amtsblatt der Bezirksregierung",
    "wirkt": "In einem festgesetzten oder vorläufig gesicherten "
             "Überschwemmungsgebiet ist die Errichtung baulicher Anlagen nach "
             "§ 78 Absatz 4 WHG untersagt. § 78 Absatz 5 lässt die "
             "Genehmigung im Einzelfall zu, wenn die Hochwasserrückhaltung "
             "nicht beeinträchtigt wird und hochwasserangepasst gebaut wird. "
             "Ob das hier in Betracht kommt, sagt nur die Behörde — und bevor "
             "sie es gesagt hat, steht jede Zahl unter dem Vorbehalt, dass "
             "überhaupt gebaut werden darf.",
}

SCHRITT_REGELWIDRIG = {
    "titel": "Die Bauweise klären",
    "bei": "Bebauungsplan oder — im § 34 — die nähere Umgebung; im Zweifel "
           "die Bauaufsicht. Abstandsflächen nach § 6 BauO NRW 2018",
    "wirkt": "Die angenommene Hülle hält die Abstandsflächen nicht ein — "
             "gerechnet ist sie freistehend. In welche Richtung das die Zahl "
             "verschiebt, hängt an der Bauweise: darf oder muss an die Grenze "
             "gebaut werden (§ 6 Absatz 1 Satz 2 BauO NRW), entfällt die "
             "Abstandsfläche dort ganz und die Hülle wäre eher zu klein. Gilt "
             "offene Bauweise, wäre eine regelkonforme Hülle kleiner und jede "
             "Zahl darauf zu hoch. Solange das offen ist, taugt das Ergebnis "
             "zum Vergleich zweier Grundstücke, nicht als Grundlage einer "
             "Kaufentscheidung."}


def naechste_schritte(e: dict) -> list[dict]:
    """Aus den offenen tragenden Annahmen eine Arbeitsliste machen.

    Die Auskunft sagt, worauf sie steht. Das beantwortet die Frage „und was
    mache ich jetzt damit" nicht — dafuer muss jemand wissen, welche Unterlage
    welche Annahme aufloest und bei wem sie liegt.
    """
    offen = set(e.get("annahmen", {}).get("tragend_offen") or [])
    schritte = []
    # Ein Bauverbot ist kein offener Wert, sondern ein belegter Befund — es
    # taucht deshalb nie in `tragend_offen` auf und fiel aus der Arbeitsliste
    # heraus, obwohl es der erste Anruf des naechsten Tages ist.
    if (e.get("antwort") or {}).get("bauverbot_hochwasser") is True:
        schritte.append({**SCHRITT_HOCHWASSER,
                         "betrifft": ["ueberschwemmungsgebiet"]})
    if (e.get("antwort") or {}).get("huelle_regelkonform") is False:
        schritte.append({**SCHRITT_REGELWIDRIG, "betrifft": ["bauhuelle"]})
    vergeben = set()
    for gruppe in SCHRITTGRUPPEN:
        betroffen = [n for n in gruppe["betrifft"] if n in offen]
        if betroffen:
            vergeben.update(betroffen)
            schritte.append({"titel": gruppe["titel"], "bei": gruppe["bei"],
                             "wirkt": gruppe["wirkt"], "betrifft": betroffen})
    # Was keine Gruppe kennt, faellt nicht hinten herunter. Eine Liste, die
    # "naechste Schritte" heisst und einen offenen tragenden Punkt auslaesst,
    # macht das Fehlende zweimal unsichtbar — einmal als fehlenden Wert und
    # einmal als fehlende Arbeit. Lieber eine unspezifische Zeile als keine.
    rest = sorted(n for n in offen if n not in vergeben)
    if rest:
        schritte.append({
            "titel": "Die übrigen offenen Eingangsgrößen belegen",
            "bei": "je nach Größe: Fachplanung, Angebot, amtliche Auskunft",
            "wirkt": "Diese Punkte tragen das Ergebnis und sind noch offen. "
                     "Zu ihnen führt dieses Werkzeug keinen eigenen Weg — "
                     "das ist eine Lücke im Werkzeug, nicht in der Sache.",
            "betrifft": rest})
    return schritte


# Der Residualwert stellt Erlös und Kosten desselben Stichtags gegenueber.
# Ein Bauvorhaben dauert aber Jahre, und beide Seiten bewegen sich in dieser
# Zeit — nur nicht miteinander. Der Residualwert ist ihre Differenz und
# reagiert deshalb nicht auf die einzelne Steigerung, sondern auf die Schere
# zwischen beiden. Das ist keine fehlende Eingangsgroesse, sondern eine
# Eigenschaft des Verfahrens, und es waere unehrlich, sie nur im
# Eingabeformular zu erwaehnen.
ZEITACHSE_BEFUND = (
    "gelb: **Diese Rechnung kennt keine Zeit.** Erlös und Kosten stehen mit "
    "demselben Stichtag nebeneinander, obwohl zwischen Grundstückskauf und "
    "Verkauf der letzten Wohnung Jahre liegen. Beide Seiten bewegen sich in "
    "dieser Zeit — der Erlös mit dem Immobilienmarkt, die Kosten mit dem "
    "Baupreisindex —, und sie bewegen sich nicht miteinander. Weil der "
    "tragbare Grundstückspreis ihre Differenz ist, reagiert er nicht auf die "
    "einzelne Steigerung, sondern auf die Schere zwischen beiden: laufen die "
    "Kosten dem Erlös zwei Jahre lang um wenige Prozentpunkte davon, ist der "
    "Spielraum aufgebraucht. Wer den Verkaufspreis von heute einträgt, "
    "rechnet mit dem falschen; gemeint ist der zum Zeitpunkt der "
    "Fertigstellung.")


def _ausreisser_befund(umgebung: dict | None) -> str | None:
    """Ein Gebaeude, das voellig aus dem Rahmen faellt — benannt, nicht gewertet.

    Es aendert die Auskunft nicht mehr: der Rahmen steht auf dem Quantil. Es
    gehoert trotzdem genannt, damit wer die Umgebungswerte liest weiss, dass
    da etwas steht, das nach § 34 moeglicherweise gar nicht mitzaehlt — und
    dass diese Frage nicht hier entschieden wird.
    """
    aus = (umgebung or {}).get("ausreisser") or []
    if not aus:
        return None
    groesste, med = aus[0], (umgebung or {}).get("hoehe_median_m")
    eins = len(aus) == 1
    was = ("steht ein Gebäude, das aus dem Rahmen fällt" if eins else
           f"stehen {len(aus)} Gebäude, die aus dem Rahmen fallen")
    return (f"gelb: In der näheren Umgebung {was} — "
            + ("es ist " if eins else "das höchste ist ")
            + f"{_tsd(groesste['hoehe_m'], 1)} m hoch gegenüber einem Median "
            f"von {_tsd(med, 1)} m, also das "
            f"{_tsd(groesste['vielfaches_des_medians'], 1)}-fache. Ob so etwas "
            f"nach § 34 als Fremdkörper außer Betracht bleibt, entscheidet die "
            f"Bauaufsicht und nicht dieses Werkzeug — den Rahmen setzt hier "
            f"ohnehin das 90-%-Quantil und nicht der höchste Einzelwert.")


_STRIP = re.compile(r"<[^>]+>")
# T1: Hash auf der Seite weglassen (er steht im Ergebnis und im Export).
_HASH = re.compile(r",?\s*sha256:[0-9a-f]*…?")
# Die K.-o.-Zeilen, in denen die zuständige Stelle sichtbar bleibt (T1, Regel 2).
K_O_ZEILEN = ("ueberschwemmungsgebiet", "wasserschutzgebiet", "hochwassergefahr")

ZUSTAND_TEXT = {"gelaufen": "gelaufen", "vorhanden": "vorhanden",
                "uebersprungen": "übersprungen", "gescheitert": "gescheitert"}


def zustandstext(zustand: str) -> str:
    return ZUSTAND_TEXT.get(zustand, zustand)


def _ohne_klammer(text) -> str:
    """Amtliche Objektbezeichnungen tragen ihre Abgrenzung in einer Klammer mit.

    Für einen Befund ist der Klammerinhalt Ballast; ihn nach fester Zeichenzahl
    abzuschneiden zerlegt ihn mitten im Wort. Also fällt die Klammer ganz weg.
    """
    roh = (text or "").strip()
    return (roh.split(" (")[0] if " (" in roh else roh) or "diese Objektart"


def rechne(adresse: str | None, ordner: Path, vorgaben: dict,
           flurstueck: Path | None = None, neu: bool = False,
           kalkulation: Path | None = None, brw_shape: Path | None = None,
           leise: bool = False, dazu: list[str] | None = None,
           irw_shape: Path | None = None, teilmarkt: int | None = None,
           bplan_shape: Path | None = None,
           uesg_ordner: Path | None = None,
           wsg_ordner: Path | None = None,
           hwrm_ordner: Path | None = None,
           gebaeudeart: str | None = None,
           standardstufe: str | None = None,
           cache: Path | None = None,
           zeitgrenze: float | None = None,
           beispielrechnung: bool = False,
           bis_adresse: bool = False) -> dict:
    """Die ganze Kette. Liefert Daten, keine Darstellung.

    `beispielrechnung` ist der Demonstrationsmodus nach DR-0027 9.2: nur
    ausdruecklich, nie zusammen mit einer eigenen Kalkulation, nur mit den
    erfundenen Kennwerten aus beispielrechnung.py — und dann traegt das
    Ergebnis den Vermerk.
    """
    # Jeder Schritt laeuft als eigener Prozess mit `cwd` im Werkzeugordner —
    # ein relativer Pfad von aussen zeigt dort auf etwas anderes oder auf
    # nichts. Deshalb werden alle Pfade hier, an der einen Stelle, absolut
    # gemacht; weiter unten darf kein relativer mehr auftauchen.
    ordner = Path(ordner).resolve()
    flurstueck = Path(flurstueck).resolve() if flurstueck else None
    kalkulation = Path(kalkulation).resolve() if kalkulation else None
    brw_shape = Path(brw_shape).resolve() if brw_shape else None
    irw_shape = Path(irw_shape).resolve() if irw_shape else None
    bplan_shape = Path(bplan_shape).resolve() if bplan_shape else None
    uesg_ordner = Path(uesg_ordner).resolve() if uesg_ordner else None
    wsg_ordner = Path(wsg_ordner).resolve() if wsg_ordner else None
    hwrm_ordner = Path(hwrm_ordner).resolve() if hwrm_ordner else None
    cache = Path(cache).resolve() if cache else None
    ordner.mkdir(parents=True, exist_ok=True)
    # Der Vorfuehrlauf haengt an der Marke im Ordner, nicht an einem
    # Parameter: so bleibt auch eine Neuberechnung nach "Uebernehmen" eine
    # Vorfuehrung mit erfundenen Kennwerten (vorfuehrung.py).
    vorf = VF.ist_vorfuehrung(ordner)
    if vorf:
        adresse, flurstueck = VF.ADRESSE, ordner / "grundstueck.geojson"
        kalkulation, beispielrechnung, neu = None, True, False
        brw_shape = irw_shape = bplan_shape = None
        uesg_ordner = wsg_ordner = hwrm_ordner = None
    lauf = Lauf(ordner, neu, leise, zeitgrenze)
    lauf.vorfuehrung = vorf
    satz = A.Satz()
    befunde: list[str] = []

    # 1 ------------------------------------------------------- Adresse -----
    grund = flurstueck or (ordner / "grundstueck.geojson")
    if flurstueck is None:
        if adresse is None:
            raise SystemExit("Ohne Adresse und ohne --flurstueck gibt es keinen Anfang.")
        kandidaten_pfad = ordner / "adress-kandidaten.json"
        if kandidaten_pfad.exists():
            kandidaten_pfad.unlink()
        # Ein Baugrundstueck ist oft mehrere Flurstuecke. Jede weitere Adresse
        # nimmt ihres dazu; gerechnet wird dann mit dem Umring und der Summe der
        # amtlichen Flaechen.
        befehl1 = [str(SITE / "adresse.py"), adresse, "--output", str(grund),
                   "--kandidaten", str(kandidaten_pfad)]
        for weitere in (dazu or []):
            befehl1 += ["--dazu", weitere]
        lauf.ruf("1 Adresse auflösen", befehl1, grund)
    else:
        eigen = grund.parent.resolve() == ordner
        lauf.melde("1 Adresse auflösen",
                   "vorhanden" if eigen else "uebersprungen",
                   "aus dem ersten Lauf dieser Auskunft übernommen" if eigen
                   else f"Flurstück vorgegeben ({grund.name})")
    if not grund.exists():
        # Ist die Adresse mehrdeutig, ist das keine Sackgasse, sondern eine
        # Frage — und die Antwortmoeglichkeiten liegen als Daten bereit.
        auswahl = None
        kandidaten_pfad = ordner / "adress-kandidaten.json"
        if flurstueck is None and kandidaten_pfad.exists():
            auswahl = json.loads(kandidaten_pfad.read_text()).get("kandidaten")
        raus = _abbruch(lauf, satz,
                        "Die Eingabe ist nicht eindeutig — bitte eine auswählen."
                        if auswahl else _grund(lauf, "Ohne Flurstück gibt es keine Auskunft."),
                        None, adresse)
        if auswahl:
            raus["auswahl"] = auswahl
        return raus
    gd = json.loads(grund.read_text())
    if bis_adresse:
        # U2.1 (Stufe 1): nur auflösen, dann zeigt die Seite „Das rechnen wir
        # jetzt“. „Los“ ruft rechne() mit flurstueck=<diese Datei> — gerechnet
        # wird genau das, was gezeigt wurde (Schritt 1 „vorhanden“).
        return {"stufe": "adresse", "beantwortet": None, "adresse": adresse,
                "schritte": lauf.schritte}
    fs = gd.get("flurstueck") or {}
    # Registerwerte: amtlich, wenn der Katastersatz seinen Beleg traegt
    # (Pruefsumme, #160); ein Grundstueck von vor #160 hat keinen und wird
    # abgeleitet — schwaecher, nie still als Planwert gelesen.
    _kat = HK.amtlich_oder(gd.get("flurstueck_quelle"))
    satz.setze("flurstueck", fs.get("kennung") or "unbekannt",
               _kat if fs.get("kennung") else "nicht_ableitbar",
               quelle="Liegenschaftskataster", traegt_ergebnis=True,
               ersetzbar_durch="Adresse präzisieren")
    satz.setze("grundstueck_m2", fs.get("flaeche_amtlich_m2"),
               _kat if fs.get("flaeche_amtlich_m2") else "abgeleitet",
               quelle="Liegenschaftskataster", traegt_ergebnis=True)

    # 2 ------------------------------------------------------- Kontext -----
    kontext_pfad = ordner / "kontext.json"
    if not kontext_pfad.exists():
        befehl2 = [str(SITE / "holen.py"), "--flurstueck", str(grund),
                   "--ziel", str(ordner), "--umkreis", "250"]
        if cache is not None:
            befehl2 += ["--cache", str(cache)]
        lauf.ruf("2 Geodaten holen", befehl2, ordner / "quellen.json")
        gml = sorted(ordner.glob("*.gml"))
        tif = sorted(ordner.glob("*.tif"))
        # `holen.py` laedt die ALKIS-Gebaeude und die tatsaechliche Nutzung
        # laengst mit — gereicht wurden sie an kontext.py bis zum 18.10.2026
        # nicht. Der Bestand auf dem Grundstueck und die Frage, welche Seite
        # an einer Verkehrsflaeche liegt, blieben im Betrieb deshalb
        # unbeantwortet, obwohl beides gebaut und geprueft war. Gebaut ist
        # nicht angeschlossen.
        gebaeude = ordner / "alkis-gebaeude.geojson"
        nutzung = ordner / "alkis-nutzung.geojson"
        if gml:
            lauf.ruf("3 Kontext bauen",
                     [str(SITE / "kontext.py"), "--flurstueck", str(grund),
                      "--lod2", *[str(g) for g in gml],
                      *(["--dgm", *[str(t) for t in tif]] if tif else []),
                      *(["--alkis-gebaeude", str(gebaeude)] if gebaeude.exists() else []),
                      *(["--alkis-nutzung", str(nutzung)] if nutzung.exists() else []),
                      "--nachbar-flurstuecke", str(ordner / "nachbar-flurstuecke.geojson"),
                      *(["--erzeugt-mit", json.dumps(mit)] if (mit := fassung.erzeugt_mit()) else []),
                      "--umkreis", "250", "--output", str(kontext_pfad)], kontext_pfad)
        else:
            lauf.melde("3 Kontext bauen", "gescheitert", "keine LoD2-Kachel geladen")
    else:
        lauf.melde("2 Geodaten holen", "vorhanden", "Kacheln liegen vor")
        # #128: Ein vorhandenes Modell wird weiterverwendet. Hat ein Entscheid
        # es seither ueberholt, steht das im Lauf, nicht nur im Beipackzettel.
        alt = entscheide.saetze("kontext", json.loads(kontext_pfad.read_text())) \
            if kontext_pfad.exists() else []
        lauf.melde("3 Kontext bauen", "vorhanden",
                   kontext_pfad.name + "".join(" — " + x for x in alt))
    if not kontext_pfad.exists():
        return _abbruch(lauf, satz, _grund(lauf, "Ohne Kontextmodell keine Kennzahlen."), None, adresse)
    kontext = json.loads(kontext_pfad.read_text())
    satz.setze("umkreis_m", 250, "platzhalter",
               begruendung="was als nähere Umgebung gilt, ist eine Wertung",
               ersetzbar_durch="Ortsbesichtigung, Blockrand bestimmen")
    satz.setze("gelaende_m_nhn", kontext["bezugspunkt"]["gelaende_m_nhn"], "abgeleitet",
               quelle=kontext["bezugspunkt"].get("gelaende_herkunft", ""))

    # 3b ------------------------------------------------ Bauleitplanung ----
    # Ob ein Bebauungsplan gilt, war bisher in jedem Lauf dieselbe offene,
    # tragende Groesse. Der Landesdatensatz beantwortet die halbe Frage: ob ein
    # Geltungsbereich hier liegt und wo der Plan steht. Die Festsetzungen bleiben
    # in der Urkunde — deshalb wird der Rechtsfall dadurch nicht festgesetzt,
    # nur besser belegt.
    bplan = None
    bplan_pfad = ordner / "bauleitplan.json"
    bplan_datei_ = None if vorf else (bplan_shape or _finde_bplan())
    if bplan_pfad.exists() and not neu:
        lauf.melde("3b Bauleitplanung", "vorhanden", bplan_pfad.name)
    elif bplan_datei_ is None:
        lauf.melde("3b Bauleitplanung", "uebersprungen", VF.UEBERSPRUNGEN if vorf else
                   NICHT_AUSGEWERTET, betrieb="kein Bauleitplan-GeoPackage — "
                                               "holen.py --bauleitplaene")
    else:
        lauf.ruf("3b Bauleitplanung",
                 [str(SITE / "bauleitplan.py"), "--kontext", str(kontext_pfad),
                  "--gpkg", str(bplan_datei_), "--output", str(bplan_pfad)], bplan_pfad)
    if bplan_pfad.exists():
        bplan = json.loads(bplan_pfad.read_text())

    # 3c ------------------------------------------ Ueberschwemmungsgebiet --
    # Das erste K.-o.-Kriterium der Kette, und es steht bewusst vor der
    # Rechnung. Ein Werkzeug, das ausrechnet, was ein Grundstueck kosten darf,
    # ohne zu fragen, ob dort gebaut werden darf, rechnet unter Umstaenden den
    # Preis fuer etwas, das nicht gebaut werden kann.
    #
    # Die Zahl bleibt trotzdem stehen. § 78 Absatz 4 WHG untersagt die
    # Errichtung, aber Absatz 5 laesst die Genehmigung im Einzelfall zu — und
    # auf einem bebauten Grundstueck im Ueberschwemmungsgebiet ist eine
    # Erweiterung regelmaessig genehmigungsfaehig. Das Werkzeug benennt den
    # Befund und entscheidet ihn nicht; entschieden wird er von der Unteren
    # Wasserbehoerde.
    uesg = None
    uesg_pfad = ordner / "ueberschwemmungsgebiet.json"
    uesg_ordner = uesg_ordner or _finde_uesg()
    # Ein angegebener Ordner ohne Shapefiles ist kein Abbruch, sondern
    # derselbe Fall wie gar kein Bestand — und er muss so heissen. Sonst
    # haengt der Lauf daran, ob dieser Rechner die 98 MB schon geladen hat,
    # und eine Pruefung dazu ist gruen oder rot je nach Maschine.
    if uesg_ordner is not None and not any(Path(uesg_ordner).rglob("*.shp")):
        uesg_ordner = None
    if uesg_pfad.exists() and not neu:
        lauf.melde("3c Ueberschwemmungsgebiet", "vorhanden", uesg_pfad.name)
    elif uesg_ordner is None:
        lauf.melde("3c Ueberschwemmungsgebiet", "uebersprungen",
                   NICHT_AUSGEWERTET, betrieb="kein Datenbestand — "
                                               "holen.py --ueberschwemmungsgebiete")
    else:
        lauf.ruf("3c Ueberschwemmungsgebiet",
                 [str(SITE / "ueberschwemmungsgebiet.py"),
                  "--kontext", str(kontext_pfad), "--ordner", str(uesg_ordner),
                  "--output", str(uesg_pfad)], uesg_pfad)
    if uesg_pfad.exists():
        uesg = json.loads(uesg_pfad.read_text())
    if uesg:
        for b in uesg.get("befunde") or []:
            teile = [b["text"], b["rechtsfolge"] + "."]
            if b.get("ausnahme"):
                teile.append("Untersagt heißt nicht unmöglich: " + b["ausnahme"]
                             + ". Entschieden wird das von der zuständigen "
                               "Wasserbehörde, nicht hier.")
            if b.get("verordnung"):
                teile.append(f"Verordnung: {b['verordnung']}"
                             + (f", {b['stand']}" if b.get("stand") else "") + ".")
            art = {"hinweis": "gelb"}.get(b["art"], b["art"])
            befunde.append(f"{art}: " + " ".join(teile))
        # „belegt" ohne Beleg ist eine Behauptung. Auf der Seite stand
        # „Ministerium …, dateien" — der Herausgeber und das Wort für den
        # Weg, aber nichts, woran sich der Bestand nachprüfen ließe. Der
        # Dateiweg ist gehasht; dann gehört der Hash auch dorthin.
        belege = (uesg["quelle"].get("belege") or {})
        erste = next((b for b in belege.values() if b.get("sha256")), None)
        nur_dienst = uesg["quelle"].get("nur_im_dienst") or []
        satz.setze("ueberschwemmungsgebiet",
                   ZUSTAND_UESG[LC.uesg_zustand(uesg)],
                   uesg["herkunft"],
                   quelle=(f"{uesg['quelle']['herausgeber']} — "
                           + (f"{erste['datei']}, {erste['sha256'][:23]}…"
                              if erste else
                              f"Kartendienst, abgefragt am "
                              f"{uesg['quelle'].get('abgefragt_am', '')}")
                           + (f" · {st}" if erste and (st := _stand(("uesg",), uesg_ordner)) else "")),
                   traegt_ergebnis=uesg["bauverbot"],
                   # #198: Hinweis und sichtbare Stelle bei jedem Befund,
                   # der nicht Grün ist, nicht nur beim Bauverbot.
                   ersatz_bleibt=LC.uesg_zustand(uesg) != "gruen",
                   stelle_zeigen=LC.uesg_zustand(uesg) != "gruen",
                   begruendung="geprüft: " + ", ".join(uesg["geprueft"])
                               + (f". Nicht im Landesdatensatz enthalten und "
                                  f"deshalb nicht geprüft: "
                                  f"{', '.join(nur_dienst)} — beide tragen "
                                  f"kein Bauverbot" if nur_dienst else ""),
                   ersetzbar_durch="Auskunft der " + KT.WASSERBEHOERDE + " — dort "
                                   "ist auch zu erfragen, ob eine Genehmigung "
                                   "nach § 78 Absatz 5 WHG in Betracht kommt")
    else:
        # Eine Auskunft, die nicht nachgesehen hat, sagt das — und zwar dem
        # Anwender und nicht nur dem Betreiber. Ob hier ein Bauverbot gilt,
        # ist dann genauso offen wie der Verkaufspreis.
        satz.setze("ueberschwemmungsgebiet", None, "nicht_ableitbar",
                   begruendung="in dieser Auskunft nicht geprüft — der "
                               "Landesdatensatz liegt nicht vor",
                   traegt_ergebnis=True,
                   ersetzbar_durch="Auskunft der " + KT.WASSERBEHOERDE + " zur "
                                   "Lage im Überschwemmungsgebiet (§ 78 WHG)",
                   betreiber_muss="Landesdatensatz laden — holen.py "
                                  "--ueberschwemmungsgebiete")

    # 3d ------------------------------------------- Wasserschutzgebiet ----
    # Das zweite K.-o.-Kriterium, und es sagt etwas anderes als das erste:
    # bei den Ueberschwemmungsgebieten verbietet ein Gesetz, hier verbietet
    # eine Verordnung — fuer jedes Gebiet eine andere. Deshalb nennt der
    # Befund die Verordnung und ihr Datum, statt zu behaupten, was darin
    # steht.
    wsg = None
    wsg_pfad = ordner / "wasserschutzgebiet.json"
    # Seit 15.11.2026 ausgewertet (WSG_AUSWERTEN). Nur aus der Datei — der
    # Kartendienst hat eigene Bedingungen; der Aufruf unten gibt nie --wms.
    wsg_ordner = wsg_bestand(wsg_ordner)
    if wsg_ordner is not None and not any(Path(wsg_ordner).rglob("*.shp")):
        wsg_ordner = None
    if wsg_pfad.exists() and not neu:
        lauf.melde("3d Wasserschutzgebiet", "vorhanden", wsg_pfad.name)
    elif wsg_ordner is None:
        lauf.melde("3d Wasserschutzgebiet", "uebersprungen",
                   NICHT_AUSGEWERTET, betrieb="kein Datenbestand — "
                                               "holen.py --wasserschutzgebiete")
    else:
        lauf.ruf("3d Wasserschutzgebiet",
                 [str(SITE / "wasserschutzgebiet.py"),
                  "--kontext", str(kontext_pfad), "--ordner", str(wsg_ordner),
                  "--output", str(wsg_pfad)], wsg_pfad)
    if wsg_pfad.exists():
        wsg = json.loads(wsg_pfad.read_text())
    if wsg:
        for b in wsg.get("befunde") or []:
            teile = [b["text"], b["grundlage"] + ".",
                     "Verboten heißt auch hier nicht unmöglich: " + b["ausnahme"]]
            befunde.append(f"{b['art']}: " + " ".join(teile))
        satz.setze("wasserschutzgebiet",
                   ZUSTAND_WSG[LC.wsg_zustand(wsg)],
                   wsg["herkunft"],
                   # „Kartendienst" stand hier als Rueckfall, und genau das
                   # erschien im Betrieb, waehrend der Dateiweg lief und nur
                   # keine Datei zuordnen konnte. Ein Rueckfall, der den
                   # falschen Weg behauptet, ist schlimmer als keiner.
                   quelle=f"{wsg['quelle']['herausgeber']} — "
                          + (", ".join(
                              f"{v['datei']}, {v['sha256'][:23]}…"
                              for v in list(
                                  (wsg["quelle"].get("belege") or {}).values())[:1])
                             if wsg["quelle"]["art"] == "dateien"
                             else f"Kartendienst, abgefragt am "
                                  f"{wsg['quelle'].get('abgefragt_am', '')}")
                          + (f" · {st}" if wsg["quelle"]["art"] == "dateien"
                             and (st := _stand(("wsg",), wsg_ordner)) else ""),
                   traegt_ergebnis=wsg["bauverbot"],
                   ersatz_bleibt=LC.wsg_zustand(wsg) != "gruen",  # #198: Zone I bis IV
                   stelle_zeigen=LC.wsg_zustand(wsg) != "gruen",
                   begruendung="geprüft wurden " + wsg["geprueft_wie"]
                               + ": " + ", ".join(wsg["geprueft"]),
                   ersetzbar_durch="Schutzgebietsverordnung des Gebiets lesen "
                                   "und die " + KT.WASSERBEHOERDE + " fragen")
    else:
        satz.setze("wasserschutzgebiet", None, "nicht_ableitbar",
                   begruendung=KT.WSG_NICHT_GEPRUEFT,
                   traegt_ergebnis=True,
                   ersetzbar_durch="Auskunft der " + KT.WASSERBEHOERDE + " zur "
                                   "Lage im Wasserschutzgebiet (§§ 51, 52 WHG)",
                   betreiber_muss="Landesdatensatz laden — holen.py "
                                  "--wasserschutzgebiete")

    # 3e ------------------------------------- Hochwassergefahrenkarten ----
    # Schliesst die Luecke, die 3c offen laesst. Dort sagt der Vorbehalt
    # „ausserhalb festgesetzter Gebiete koennen Risikogebiete nach § 78b WHG
    # liegen" — ehrlich und nutzlos. Mit diesem Bestand wird daraus eine
    # Aussage, und zwar nur, weil beide Schritte zusammen laufen: § 78b gilt
    # **ausserhalb** festgesetzter Gebiete, also muss 3c gelaufen sein, um
    # ihn anwenden zu koennen.
    hwrm_pfad = ordner / "hochwassergefahr.json"
    hwrm_ordner = hwrm_ordner or _finde_hwrm()
    if hwrm_ordner is not None and not any(Path(hwrm_ordner).rglob("*.shp")):
        hwrm_ordner = None
    if hwrm_pfad.exists() and not neu:
        lauf.melde("3e Hochwassergefahrenkarte", "vorhanden", hwrm_pfad.name)
    elif hwrm_ordner is None:
        lauf.melde("3e Hochwassergefahrenkarte", "uebersprungen",
                   NICHT_AUSGEWERTET, betrieb="kein Datenbestand — "
                                               "holen.py --hochwassergefahrenkarten")
    else:
        befehl3e = [str(SITE / "hochwassergefahr.py"),
                    "--kontext", str(kontext_pfad), "--ordner", str(hwrm_ordner),
                    "--output", str(hwrm_pfad)]
        if uesg:
            befehl3e += ["--im-ueberschwemmungsgebiet",
                         "ja" if uesg.get("bauverbot") else "nein"]
        lauf.ruf("3e Hochwassergefahrenkarte", befehl3e, hwrm_pfad)
    hwrm = json.loads(hwrm_pfad.read_text()) if hwrm_pfad.exists() else None
    if hwrm:
        for b in hwrm.get("befunde") or []:
            art = {"hinweis": "gelb"}.get(b["art"], b["art"])
            befunde.append(f"{art}: {b['text']} {b['grundlage']}.")
        satz.setze("hochwassergefahr",
                   # Nicht hwrm["lage"]: „hinweis“ heißt dort auch „kein
                   # Szenario, Schutz nicht geprüft“, und die Tafel sagte am
                   # Domkloster „nur beim Extremereignis betroffen“ ohne
                   # Treffer (Fund 20.11.2026). Die eine Stelle: lagechips.
                   ZUSTAND_HWRM[LC.hochwasser_zustand(hwrm)],
                   hwrm["herkunft"],
                   quelle=f"{hwrm['quelle']['herausgeber']} — "
                          + ", ".join(hwrm["geprueft"][:2])
                          + (f" · {st}" if (st := _stand(
                              tuple(f"hwrm_{k}" for k in ("hq100", "hqextrem", "hqhaeufig")),
                              hwrm_ordner)) else ""),
                   begruendung="Szenarien nach § 74 Absatz 2 WHG: "
                               "HQ100 und Extremereignis",
                   # #198: kein K.-o.-Kriterium (traegt_ergebnis bleibt
                   # ungesetzt), aber bei Rot, Gelb und „nur beim
                   # Extremereignis“ Hinweis und sichtbare Stelle.
                   ersatz_bleibt=LC.hochwasser_zustand(hwrm) != "gruen",
                   stelle_zeigen=LC.hochwasser_zustand(hwrm) != "gruen",
                   ersetzbar_durch=KT.WASSERBEHOERDE + " — dort ist auch "
                                   "der Bemessungsfall der Schutzanlagen bekannt")
    else:
        satz.setze("hochwassergefahr", None, "nicht_ableitbar",
                   begruendung="in dieser Auskunft nicht geprüft — der "
                               "Landesdatensatz liegt nicht vor",
                   ersetzbar_durch="Hochwassergefahrenkarte der Unteren "
                                   "Wasserbehörde (§ 74 WHG)",
                   betreiber_muss="Landesdatensatz laden — holen.py "
                                  "--hochwassergefahrenkarten (370 MB)")

    # 3f ----------------------------------------------- Umgebungslaerm ----
    # Das erste Kriterium dieser Reihe ohne Bauverbot. Es traegt Kosten,
    # einen Grundriss und ab 70/60 dB die Frage nach gesunden
    # Wohnverhaeltnissen — nie ein Verbot. Deshalb geht aus diesem Schritt
    # auch nie ein `bauverbot` hervor.
    #
    # Zwei Wege, und welcher gilt, haengt am Ort: der Landesbestand fuehrt
    # 32 Kreise, aber keinen der 21 Ballungsraeume — die kartieren nach
    # § 47c BImSchG selbst. Wo die Datei reicht, ist die Herkunft
    # `festgesetzt`; sonst antwortet der Kartendienst, und sie ist
    # `abgeleitet`. Den Gemeindeschluessel, an dem das entschieden wird,
    # hat die Kette aus Schritt 1.
    laerm_pfad = ordner / "umgebungslaerm.json"
    laerm_ordner = _finde_laerm()
    if laerm_pfad.exists() and not neu:
        lauf.melde("3f Umgebungslärm", "vorhanden", laerm_pfad.name)
    else:
        befehl3f = [str(SITE / "umgebungslaerm.py"),
                    "--kontext", str(kontext_pfad),
                    "--output", str(laerm_pfad), "--wms"]
        if laerm_ordner is not None:
            befehl3f += ["--ordner", str(laerm_ordner)]
        ags3f = _gemeindeschluessel(grund)
        if ags3f:
            befehl3f += ["--ags", ags3f]
        lauf.ruf("3f Umgebungslärm", befehl3f, laerm_pfad)
    laerm = json.loads(laerm_pfad.read_text()) if laerm_pfad.exists() else None
    if laerm:
        for b in laerm.get("befunde") or []:
            art = {"hinweis": "gelb"}.get(b["art"], b["art"])
            befunde.append(f"{art}: {b['text']}")
        for f in laerm.get("folgen") or []:
            befunde.append(f"gelb: {f['text']}")
        satz.setze("umgebungslaerm",
                   ZUSTAND_LAERM[LC.laerm_zustand(laerm)],
                   laerm["herkunft"],
                   quelle=(f"{laerm['quelle_name']} — "
                           + ("Landesbestand" if laerm.get("weg") == "datei"
                              # „abgeleitet“ wie im Fuß (T3, Chat 01 15.11.2026)
                              else "aus dem Kartendienst abgeleitet")
                           # Namensnennung „Land NRW“ (Lizenz), Chat 01 13.11.2026.
                           + f" — {laerm.get('lizenz') or 'Lizenz nicht angegeben'}"
                           + (f" · {st}" if laerm.get("weg") == "datei" and (st := _stand(
                               ("laerm_strasse_den", "laerm_strasse_ngt", "laerm_schiene"),
                               laerm_ordner)) else "")),
                   begruendung=(laerm["quelle"].get("warum")
                                or "Lärmkarten der Runde 4 (2022)"),
                   ersetzbar_durch="schalltechnisches Gutachten nach RLS-19 "
                                   "beziehungsweise Schall 03 — erst daraus "
                                   "folgt der maßgebliche Außenlärmpegel",
                   # #216: der Befehl steht nicht mehr in `warum` (öffentlich).
                   betreiber_muss=("Landesbestand laden — holen.py --umgebungslaerm"
                                   if laerm_ordner is None else ""))
    else:
        satz.setze("umgebungslaerm", None, "nicht_ableitbar",
                   begruendung="in dieser Auskunft nicht geprüft",
                   ersetzbar_durch="schalltechnisches Gutachten oder die "
                                   "Lärmkarte der Gemeinde (§ 47c BImSchG)")

    # 4 --------------------------------------------------- Planungsrecht ---
    rechtsfall = vorgaben.get("rechtsfall", {}).get("wert", "§ 30" if vorf else "§ 34")
    if bplan and bplan.get("plaene"):
        namen = ", ".join(p["beschriftung"] for p in bplan["plaene"][:3])
        befunde.append(
            f"gelb: An diesem Punkt liegen {bplan['anzahl']} Geltungsbereiche: "
            f"{namen}. Damit ist § 34 keine tragfaehige Annahme mehr. Die "
            f"Festsetzungen stehen in der Planurkunde, nicht im Datensatz — sie "
            f"gehoeren in planungsrecht.yaml, dann sind sie festgesetzt.")
        satz.setze("rechtsfall", rechtsfall,
                   vorgaben.get("rechtsfall", {}).get("herkunft", "platzhalter"),
                   quelle=f"Bauleitplanung NRW: {namen}",
                   begruendung=f"{bplan['anzahl']} Geltungsbereiche am Punkt — "
                               f"welcher gilt und was er festsetzt, sagt die Urkunde",
                   traegt_ergebnis=True,
                   ersetzbar_durch="Planurkunde beim Bauamt einsehen und die "
                                   "Festsetzungen belegen",
                   betreiber_muss="Festsetzungen in planungsrecht.yaml eintragen")
    else:
        satz.setze("rechtsfall", rechtsfall,
                   vorgaben.get("rechtsfall", {}).get("herkunft", "platzhalter"),
                   quelle=("Bauleitplanung NRW: kein Geltungsbereich am Punkt"
                           if bplan else ""),
                   begruendung=("kein Geltungsbereich im Landesdatensatz — der "
                                "Datensatz ist lückenhaft (nicht jede Gemeinde liefert "
                                "ein); weder § 34 noch § 35 ist damit belegt"
                                if bplan else
                                # #216: ohne Bestand sagen, dass nicht
                                # nachgesehen wurde — nie „kein Bebauungsplan“
                                # (DR-0032, zweiter Teil).
                                "Bauleitpläne hier nicht ausgewertet — ob ein "
                                "qualifizierter B-Plan gilt, weiß nur das Bauamt"),
                   traegt_ergebnis=True,
                   ersetzbar_durch="Anfrage beim Bauamt oder im "
                                   "Ratsinformationssystem der Gemeinde",
                   betreiber_muss=("" if bplan else
                                   "Bauleitplan-GeoPackage laden "
                                   "(holen.py --bauleitplaene)"))
    if vorf and "rechtsfall" not in vorgaben:
        satz.setze("rechtsfall", rechtsfall, "platzhalter", quelle=VF.QUELLE,
                   begruendung="erfundener Bebauungsplan Nr. 0815 „Am Musterweg“",
                   traegt_ergebnis=True)
    recht_pfad = ordner / "planungsrecht.yaml"
    if not recht_pfad.exists():
        nummer = "30" if "30" in str(rechtsfall) else "34"
        lauf.ruf("4 Rechtsrahmen anlegen",
                 ["recht.py", "--vorlage", nummer, "--output", str(recht_pfad)],
                 recht_pfad)
    else:
        lauf.melde("4 Rechtsrahmen anlegen", "vorhanden", recht_pfad.name)
    regelwerk = recht.lade(str(recht_pfad), kontext, None)
    # Ein Gebaeude, das voellig aus dem Rahmen faellt, aendert die Auskunft
    # nicht mehr — der Rahmen steht auf dem Quantil. Es gehoert trotzdem
    # genannt: wer die Umgebungswerte liest, soll wissen, dass da etwas steht,
    # das nach § 34 moeglicherweise gar nicht mitzaehlt.
    befund_aus = _ausreisser_befund(regelwerk.get("umgebung"))
    if befund_aus:
        befunde.append(befund_aus)
    # Woher ein Mass zu ersetzen waere, haengt am Rechtsfall. Im § 30 steht es
    # in der Planurkunde. Im § 34 gibt es keine Festsetzung, auf die man
    # verweisen koennte — das Mass kommt aus der naeheren Umgebung, und
    # verbindlich wird es erst mit einer Bauvoranfrage. "Festsetzung aus dem
    # B-Plan" neben "rechtsfall: § 34" war ein Hinweis auf ein Dokument, das
    # es in diesem Fall nicht gibt.
    nach_bplan = "30" in str(rechtsfall)
    for feld in ("grz_max", "gfz_max", "vollgeschosse_max", "gh_max_m",
                 "bezugspunkt_m_nhn"):
        roh = regelwerk["herkunft"].get(feld)
        satz.setze(feld, regelwerk.get(feld), recht.herkunft_kanonisch(roh),
                   # Die Fundstelle ist der Beleg der Festsetzung (#140) —
                   # sie gehoert dorthin, wo der Wert steht.
                   quelle=recht.fundstelle_text((regelwerk.get("fundstellen") or {}).get(feld)),
                   begruendung=roh or "",
                   traegt_ergebnis=feld in ("grz_max", "gfz_max"),
                   ersetzbar_durch=_mass_hinweis(feld, nach_bplan))

    # 5 ---------------------------------------------------- Bauhuelle ------
    # Nicht das Maximum, sondern das Maß der näheren Umgebung. Im § 34 ist
    # das die Frage („fuegt sich ein"), und auf einem schmalen Grundstueck
    # macht die zulaessige Hoechstgeschosszahl die Abstandsflaechen so gross,
    # dass ein sinnloser Streifen uebrig bleibt. Dieselbe Wertung wie beim
    # 90-%-Quantil im Rahmen (Beschluss 8): ein Hoechstwert ist kein Entwurf.
    umgebung = regelwerk.get("umgebung") or {}
    aus_umgebung = umgebung.get("vollgeschosse_median_geschaetzt")
    geschosse = int(vorgaben.get("geschosse", {}).get("wert")
                    or aus_umgebung or regelwerk.get("vollgeschosse_max") or 3)
    # Der Umgebungsmedian ist eine Ableitung, der Hoechstwert eine Grenze. Wo ein
    # Vorbescheid oder eine Satzung zwei Vollgeschosse festsetzt, sind vier auch
    # dann keine Annahme, wenn die Nachbarn vier haben.
    hoechst = regelwerk.get("vollgeschosse_max")
    gedeckelt = bool(hoechst) and geschosse > int(hoechst)
    if gedeckelt:
        geschosse = int(hoechst)
    geschosshoehe = float(vorgaben.get("geschosshoehe_m", {}).get("wert")
                          or regelwerk.get("geschosshoehe_m") or 3.0)
    satz.setze("geschosse", geschosse,
               vorgaben.get("geschosse", {}).get("herkunft", "platzhalter"),
               begruendung=(f"auf das zulässige Höchstmaß ({hoechst}) gedeckelt; "
                            f"die nähere Umgebung hat im Median {aus_umgebung}"
                            if gedeckelt else
                            f"Median der näheren Umgebung ({aus_umgebung}), nicht das "
                            f"zulässige Höchstmaß ({hoechst})"
                            if aus_umgebung else "kein Nutzungsprogramm, kein Umgebungsmaß"),
               traegt_ergebnis=True, ersetzbar_durch="eigenes Nutzungsprogramm")
    # Hat jemand die Baukoerper selbst gestellt, ist die Bauhuelle keine Annahme
    # mehr. Genau das ist die Schleife, um die es geht: eine Vorgabe ersetzt eine
    # Vermutung, und die Abdeckung steigt.
    studie_pfad = ordner / "kubatur.json"
    gestellt = None
    # Im Vorfuehrlauf beginnt es mit den Varianten des Demo-Datensatzes —
    # erfunden, nicht selbst gestellt, und so heisst es auch.
    demo_studie = None
    if studie_pfad.exists() and not neu:
        vorhanden = json.loads(studie_pfad.read_text())
        if "kubatur.html" in str(vorhanden.get("erzeugt_von", "")):
            gestellt = vorhanden
        elif vorf and str(vorhanden.get("erzeugt_von", "")).startswith("demo/"):
            demo_studie = vorhanden

    if gestellt is not None or demo_studie is not None:
        v0 = next((v for v in (gestellt or demo_studie)["varianten"]
                   if v.get("baukoerper")), None)
        huelle = {"moeglich": True, "baukoerper": v0["baukoerper"],
                  "abstandsflaeche_m": None, "zulaessige_grundflaeche_m2": None,
                  "vermerk": ("Im Kubatur-Werkzeug gestellt — keine Annahme dieses Moduls."
                              if gestellt is not None else
                              f"Variante „{v0['name']}“ aus dem erfundenen Demo-Datensatz."),
                  "gestellt": True}
        geschosse = int(v0["baukoerper"][0].get("geschosse") or geschosse)
        if gestellt is not None:
            satz.setze("bauhuelle", f"{len(v0['baukoerper'])} Baukoerper, selbst gestellt",
                       "abgeleitet", traegt_ergebnis=True,
                       quelle=f"{studie_pfad.name} ({gestellt.get('erzeugt_am')})",
                       begruendung="im Kubatur-Werkzeug gestellt, nicht angenommen")
        else:
            satz.setze("bauhuelle", f"Variante „{v0['name']}“ des Demo-Datensatzes",
                       "platzhalter", traegt_ergebnis=True, quelle=VF.QUELLE,
                       begruendung="erfundene Variante, im Kubatur-Werkzeug zu ändern",
                       ersetzbar_durch="Baukörper im Kubatur-Werkzeug selbst stellen")
        lauf.melde("5 Bauhülle", "vorhanden",
                   f"{'selbst gestellt' if gestellt is not None else 'Demo-Variante ' + v0['name']}: "
                   f"{len(v0['baukoerper'])} Baukoerper, {geschosse} Geschosse")
    else:
        # Die Abstandsflaeche waechst mit der Hoehe. Auf einem schmalen
        # Grundstueck kann die Geschosszahl der Umgebung deshalb dazu fuehren,
        # dass freistehend gar nichts mehr bleibt — und dann bricht die ganze
        # Kette ab, statt zu zeigen, was ginge. Also: herunterzaehlen, bis etwas
        # steht, und die Abweichung als Befund benennen. Die Geschosszahl war
        # ohnehin eine Annahme; eine Annahme, die sich selbst unmoeglich macht,
        # ist die schlechteste von allen.
        angesetzt = geschosse
        huelle = bauhuelle_annahme(kontext, regelwerk, geschosse, geschosshoehe)
        # Erst herunterzaehlen, solange die Abstandsflaeche noch einzuhalten
        # waere. Passt sie bei keiner Geschosszahl, gilt wieder die Geschosszahl
        # der Umgebung — dann ist nicht die Hoehe das Problem, sondern der
        # Zuschnitt, und das sagt die Huelle selbst.
        probe, zahl = huelle, geschosse
        while not (probe["moeglich"] and probe.get("abstandsflaeche_eingehalten")) \
                and zahl > 1:
            zahl -= 1
            probe = bauhuelle_annahme(kontext, regelwerk, zahl, geschosshoehe)
        if probe["moeglich"] and probe.get("abstandsflaeche_eingehalten"):
            huelle, geschosse = probe, zahl
        if huelle["moeglich"] and geschosse < angesetzt:
            befunde.append(
                f"gelb: Freistehend mit {abstandsformel(regelwerk)} Abstandsfläche "
                f"bleibt bei {angesetzt} Geschossen nichts übrig — die Annahme steht "
                f"deshalb auf {geschosse} Geschossen. Die Umgebung baut hier dichter, "
                f"als freistehend möglich ist; grenzständige Bauweise ist die Frage, "
                f"die das Bauamt beantworten muss, nicht dieses Werkzeug.")
            satz.setze("geschosse", geschosse, "platzhalter", traegt_ergebnis=True,
                       begruendung=f"von {angesetzt} (Umgebungsmedian) heruntergesetzt, "
                                   f"weil freistehend sonst keine Flaeche bleibt",
                       ersetzbar_durch="eigenes Nutzungsprogramm / Bauweise klären")
        satz.setze("bauhuelle", "Rechteck in der Hauptrichtung des Grundstücks"
                   if huelle["moeglich"] else "nicht moeglich",
                   "platzhalter", traegt_ergebnis=True,
                   begruendung=huelle.get("vermerk", huelle.get("begruendung", "")),
                   ersetzbar_durch="Baukörper im Kubatur-Werkzeug selbst stellen")
    if not huelle["moeglich"]:
        befunde.append(huelle["begruendung"])
        return _abbruch(lauf, satz, huelle["begruendung"], kontext, adresse)
    bk = huelle["baukoerper"][0]
    if not huelle.get("gestellt"):
        lauf.melde("5 Bauhülle annehmen", "gelaufen",
                   f"{bk['breite']} x {bk['tiefe']} m, {geschosse} Geschosse, "
                   f"{huelle['abstandsflaeche_m']} m Abstandsfläche")
    if not huelle.get("gestellt") and bk["tiefe"] and bk["breite"] / max(bk["tiefe"], 0.01) > 6:
        befunde.append(
            f"gelb: Die angenommene Bauhülle ist ein Streifen von {bk['breite']:.1f} x "
            f"{bk['tiefe']:.1f} m. Bei {geschosse} Geschossen frisst die Abstandsflaeche "
            f"({huelle['abstandsflaeche_m']:.1f} m je Seite) das Grundstueck auf. Das ist "
            f"kein Entwurf, sondern ein Hinweis: hier ist entweder weniger Hoehe oder "
            f"eine Grenzbebauung zu pruefen.")

    if gestellt is None and demo_studie is None:
        studie = {"format": "firn-kubatur-studie", "version": "0.2",
                  "erzeugt_am": date.today().isoformat(),
                  "erzeugt_von": "machbarkeit.py — Bauhuelle ist eine Annahme",
                  "kontext": {"datei": kontext_pfad.name,
                              "sha256": __import__("hashlib").sha256(
                                  kontext_pfad.read_bytes()).hexdigest()},
                  "recht": {"datei": recht_pfad.name},
                  "systemraster_mm": 125.0,
                  "varianten": [{"name": "A", "baukoerper": huelle["baukoerper"]}]}
        studie_pfad.write_text(json.dumps(studie, ensure_ascii=False, indent=1))

    # 6 ----------------------------------------------------- Kennzahlen ----
    kz_pfad = ordner / "kennzahlen.json"
    if kz_pfad.exists():
        kz_pfad.unlink()
    lauf.ruf("6 Kennzahlen rechnen",
             ["kennzahlen.py", str(studie_pfad), "--kontext", str(kontext_pfad),
              "--recht", str(recht_pfad), "--output", str(kz_pfad)], kz_pfad)
    if not kz_pfad.exists():
        return _abbruch(lauf, satz, "Kennzahlen konnten nicht gerechnet werden.",
                        kontext, adresse)
    kennzahlen = json.loads(kz_pfad.read_text())
    variante = kennzahlen["varianten"][0]
    befunde += [f"{b['art']}: {b['text']}" for b in variante["befunde"]]
    # Ein roter Befund sagt bisher nur, welche Regel verletzt ist. Die Folge
    # steht nirgends: die BGF stammt aus einer Huelle, die so nicht gebaut
    # werden darf, und eine regelkonforme waere kleiner. Jede Zahl darauf ist
    # deshalb zu hoch — der tragbare Grundstueckspreis am staerksten, weil er
    # die Differenz zweier grosser Zahlen ist.
    if variante["ampel"] == "rot":
        verletzt = sorted({b.get("regel") or "Bauordnung"
                           for b in variante["befunde"] if b["art"] == "rot"})
        befunde.append(
            "rot: Die angenommene Bauhülle hält " + " und ".join(verletzt) +
            " nicht ein — gerechnet ist sie **freistehend**. Ob das ein "
            "Fehler ist, hängt an der Bauweise: darf oder muss nach dem "
            "Planungsrecht an die Grenze gebaut werden, ist dort keine "
            "Abstandsfläche erforderlich (§ 6 Absatz 1 Satz 2 BauO NRW 2018) "
            "— im geschlossenen Blockrand ist das der Normalfall, und die "
            "Hülle wäre dann eher zu klein. Gilt offene Bauweise, wäre eine "
            "regelkonforme Hülle kleiner und jede Zahl darauf zu hoch. "
            "**Welche der beiden Richtungen gilt, entscheidet dieses Werkzeug "
            "nicht.**")

    # 7 -------------------------------------------------- Bodenrichtwert ---
    brw = None
    brw_pfad = ordner / "bodenrichtwert.json"
    shape = brw_shape or _finde_brw()
    if brw_pfad.exists() and not neu:
        lauf.melde("7 Bodenrichtwert", "vorhanden", brw_pfad.name)
    elif shape is None:
        lauf.melde("7 Bodenrichtwert", "uebersprungen",
                   NICHT_AUSGEWERTET, betrieb="kein BORIS-Shapefile — holen.py --boris")
    else:
        lauf.ruf("7 Bodenrichtwert",
                 [str(SITE / "bodenrichtwert.py"), "--kontext", str(kontext_pfad),
                  "--shape", str(shape), "--geschosse", str(geschosse),
                  "--output", str(brw_pfad)], brw_pfad)
    if brw_pfad.exists():
        brw = json.loads(brw_pfad.read_text())
        satz.setze("bodenrichtwert_eur_je_m2", brw.get("brw_eur_je_m2"),
                   brw.get("herkunft", "nicht_ableitbar"),
                   quelle=f"BORIS, Zone {brw.get('zone')}, Stichtag {brw.get('stichtag')}",
                   traegt_ergebnis=True,
                   ersetzbar_durch="",
                   betreiber_muss=("" if brw.get("herkunft") == HK.AMTLICH else
                                   "aus dem amtlichen Shapefile holen statt aus dem "
                                   "Kartendienst — dann festgesetzt und gehasht"))
    else:
        satz.setze("bodenrichtwert_eur_je_m2", None, "nicht_ableitbar",
                   traegt_ergebnis=True,
                   betreiber_muss="amtliches BORIS-Shapefile laden "
                                  "(holen.py --boris)")

    # 7b ---------------------------------------------- Immobilienrichtwert -
    # Die Erlösseite aus derselben amtlichen Quelle wie die Bodenseite. Wo sie
    # traegt, ist der Verkaufspreis festgesetzt statt geraten — und das ist der
    # einzige Wert der Kalkulationsgrundlage, den es amtlich gibt.
    irw_pfad = ordner / "immobilienrichtwert.json"
    irw_shape = None if vorf else (irw_shape or _finde_irw())
    if irw_pfad.exists() and not neu:
        lauf.melde("7b Immobilienrichtwert", "vorhanden", irw_pfad.name)
    elif irw_shape is None:
        lauf.melde("7b Immobilienrichtwert", "uebersprungen", VF.UEBERSPRUNGEN if vorf else
                   NICHT_AUSGEWERTET, betrieb="kein IRW-Shapefile — "
                                               "holen.py --immobilienrichtwerte")
    else:
        befehl7b = [str(SITE / "immobilienrichtwert.py"), "--kontext", str(kontext_pfad),
                    "--shape", str(irw_shape), "--output", str(irw_pfad)]
        if teilmarkt is not None:
            befehl7b += ["--teilmarkt", str(teilmarkt)]
        lauf.ruf("7b Immobilienrichtwert", befehl7b, irw_pfad)
    if irw_pfad.exists():
        irw = json.loads(irw_pfad.read_text())
        satz.setze("verkaufspreis_eur_je_m2_wfl", irw.get("verkaufspreis_eur_je_m2_wfl"),
                   irw.get("herkunft", "nicht_ableitbar"),
                   quelle=f"Immobilienrichtwert NRW, {irw.get('beschriftung')}",
                   traegt_ergebnis=True,
                   begruendung="Lagewert fuer ein Standardobjekt aus der "
                               "Kaufpreissammlung — fuer einen Neubau in der Regel zu "
                               "niedrig",
                   ersetzbar_durch="eigener belegter Verkaufspreis (Vergleichsobjekte, "
                                   "Maklerauskunft)")

    # 7c ------------------------------------------ Normalherstellungskosten -
    # Die Kostenseite aus einer amtlichen Quelle: Anlage 4 ImmoWertV. Das ist
    # der letzte der drei Kennwerte, die bisher jeder selbst raten musste —
    # Boden, Erlös, Kosten. Er ist der schwaechste der drei, weil die
    # Standardstufe eine Entscheidung bleibt; aber ein amtlicher Modellwert mit
    # ausgewiesener Herkunft ist besser als ein leeres Feld.
    nhk_pfad = ordner / "normalherstellungskosten.json"
    # Im Vorfuehrlauf rechnen nur die erfundenen Kennwerte, kein Modellwert.
    art = None if vorf else (gebaeudeart or _gebaeudeart_aus_nutzung(kennzahlen, satz))
    # Ohne Angabe gilt die Vorgabe von normalherstellungskosten.py (seit
    # 24.10.2026 Stufe 4) — hier keine zweite Zahl.
    if art is None:
        lauf.melde("7c Normalherstellungskosten", "uebersprungen", VF.UEBERSPRUNGEN if vorf else
                   "Gebäudeart nicht aus der Nutzungsart ableitbar",
                   betrieb="--gebaeudeart setzen")
    elif nhk_pfad.exists() and not neu:
        lauf.melde("7c Normalherstellungskosten", "vorhanden", nhk_pfad.name)
    else:
        befehl7c = [str(HIER / "normalherstellungskosten.py"), art,
                    "--output", str(nhk_pfad)]
        if standardstufe is not None:
            befehl7c += ["--stufe", str(standardstufe), "--stufe-begruendet"]
        lauf.ruf("7c Normalherstellungskosten", befehl7c, nhk_pfad)
    if nhk_pfad.exists():
        nhk = json.loads(nhk_pfad.read_text())
        satz.setze("kg300_400_eur_je_m2_bgf", nhk.get("kg300_400_eur_je_m2_bgf"),
                   nhk.get("herkunft", "nicht_ableitbar"),
                   quelle=f"NHK 2010, Gebäudeart {nhk.get('gebaeudeart')}, "
                          f"Standardstufe {nhk.get('standardstufe')}",
                   traegt_ergebnis=True,
                   begruendung="Modellwert des Sachwertverfahrens, auf den "
                               "Stichtag fortgeschrieben; die Standardstufe ist "
                               "eine Annahme und wirkt stärker als jede "
                               "Fortschreibung",
                   ersetzbar_durch="eigene Kostenkennwerte je Gewerk oder ein "
                                   "belegter Sammelkennwert",
                   betreiber_muss=("Baupreisindex nachführen — Stand "
                                   f"{nhk.get('index_stand')} "
                                   "(normalherstellungskosten.py --stand)"
                                   if nhk.get("index_faellig") else ""))
        # Fuer den Betreiber reicht der Hinweis oben. Wer die Auskunft liest,
        # muss es erst erfahren, wenn die Fortschreibung faktisch aufgehoert
        # hat zu schreiben — dann steht eine Zahl da, die aelter ist, als sie
        # aussieht.
        if nhk.get("index_deutlich_alt"):
            befunde.append(
                f"gelb: Die Baukosten sind auf den Baupreisindex mit Stand "
                f"{nhk.get('index_stand')} fortgeschrieben; seitdem wurde er "
                f"nicht nachgeführt. Der Kostenkennwert beschreibt damit einen "
                f"älteren Stand, als das Datum dieser Auskunft vermuten lässt.")

    # 7d --------------------------------------- Grundstuecksmarktdaten ----
    # Der Immobilienrichtwert in Schritt 7b beschreibt ein Standardobjekt aus
    # der Kaufpreissammlung — sein eigener Vorbehalt sagt, dass er fuer einen
    # Neubau zu niedrig ist. Hier steht der Preis der tatsaechlichen
    # Neubau-Kauffaelle. Er gilt fuer die ganze Gemeinde und ist deshalb nur
    # abgeleitet; er beschreibt aber den Gegenstand dieser Studie.
    gmd_pfad = ordner / "grundstuecksmarktdaten.json"
    gmd_daten = DATEN if (DATEN / "schluessel.csv").exists() and not vorf else None
    if gmd_pfad.exists() and not neu:
        lauf.melde("7d Grundstücksmarktdaten", "vorhanden", gmd_pfad.name)
    elif gmd_daten is None:
        lauf.melde("7d Grundstücksmarktdaten", "uebersprungen", VF.UEBERSPRUNGEN if vorf else
                   NICHT_AUSGEWERTET, betrieb="keine Marktdaten — "
                                               "holen.py --grundstuecksmarktdaten")
    else:
        lauf.ruf("7d Grundstücksmarktdaten",
                 [str(SITE / "grundstuecksmarktdaten.py"),
                  "--daten", str(gmd_daten), "--grundstueck", str(grund),
                  "--output", str(gmd_pfad)], gmd_pfad)
    if gmd_pfad.exists():
        gmd = json.loads(gmd_pfad.read_text())
        preis = gmd.get("verkaufspreis_eur_je_m2_wfl")
        satz.setze("verkaufspreis_eur_je_m2_wfl", preis,
                   gmd.get("herkunft", "nicht_ableitbar"),
                   quelle=f"Grundstücksmarktdaten NRW, {gmd.get('gemeinde')} "
                          f"{gmd.get('berichtsjahr')}, Wohnungseigentum Neubau",
                   traegt_ergebnis=True,
                   begruendung="Preis der tatsächlichen Neubau-Kauffälle; gilt "
                               "für die Gemeinde und wird auf dieses Grundstück "
                               "nur übertragen",
                   ersetzbar_durch="eigener belegter Verkaufspreis "
                                   "(Vergleichsobjekte, Maklerauskunft)")
        t = gmd.get("ertrag") or {}
        if t.get("vorhanden") and (t.get("liegenschaftszinssatz_prozent") or {}).get("wert"):
            befunde.append(
                f"gelb: Der Gutachterausschuss {gmd.get('gemeinde')} weist für "
                f"{_ohne_klammer(t.get('bezeichnung'))} einen Liegenschaftszinssatz "
                f"von {t['liegenschaftszinssatz_prozent']['wert']} % aus"
                + (" und kennzeichnet ihn selbst als statistisch unsicher"
                   if t.get("statistisch_unsicher") else "")
                + ". Er trägt die Ertragsseite — gerechnet wird damit nur, wenn "
                  "die Kalkulationsgrundlage als Verwertung 'halten' angibt; "
                  "beim Verkauf bleibt er ungenutzt.")

    # 8 --------------------------------------------------- Residualwert ----
    residual = None
    if beispielrechnung:
        if kalkulation is not None:
            raise SystemExit("Beispielrechnung und eigene Kalkulation schließen sich aus.")
        maengel = BR.pruefe_kalkulation()
        if maengel:
            # DR-0027 9.2: verstoesst die Umsetzung gegen eine Bedingung,
            # gilt Weg A allein — also keine Zahl, statt einer ohne Grundlage.
            raise SystemExit("Beispielrechnung nicht zulässig (DR-0027 9.2), es gilt "
                             "Weg A: " + "; ".join(maengel))
        kalk = BR.KALKULATION
    else:
        kalk = kalkulation or _finde_kalkulation(ordner)
    if kalk is None:
        # Ein frueherer Lauf mit Kennwerten (oder eine Beispielrechnung) hat
        # beide Dateien hinterlassen. Ohne Kennwerte duerfen sie nicht in die
        # Oberflaeche wandern — dort stuenden sonst alte Zahlen.
        for alt in ("wirtschaft-vorschau.json", "residualwert.json"):
            if (ordner / alt).exists():
                (ordner / alt).unlink()
        lauf.melde("8 Residualwert", "uebersprungen",
                   "keine Kalkulationsgrundlage",
                   betrieb="residualwert.py --vorlage")
        for name in ("verkaufspreis_eur_je_m2_wfl", "wohnflaeche_je_bgf",
                     "kennwerte_je_gewerk"):
            # Den Verkaufspreis haben die Schritte 7b und 7d unter Umstaenden
            # schon amtlich belegt. Ihn hier pauschal auf "nicht_ableitbar" zu
            # setzen, loescht eine Auskunft, die vorliegt — und laesst das
            # Werkzeug weniger wissen aussehen, als es weiss.
            if _schon_belegt(satz, name):
                continue
            satz.setze(name, None, "nicht_ableitbar", traegt_ergebnis=True,
                       ersetzbar_durch="eigene Kennwerte eintragen — "
                                       "Verkaufspreis, Wohnflächenanteil, "
                                       "Baukosten, Gewinnanspruch",
                       betreiber_muss="Kalkulationsgrundlage bereitstellen "
                                      "(residualwert.py --vorlage)")
    else:
        r_pfad = ordner / "residualwert.json"
        if r_pfad.exists():
            r_pfad.unlink()
        # Die Variante, die oben gerechnet wurde — nicht fest "A": eine
        # selbst gestellte oder die des Demo-Datensatzes heisst anders.
        befehl = ["residualwert.py", str(kz_pfad), "--variante", variante["name"],
                  "--kalkulation", str(kalk), "--spanne", "0.10",
                  "--output", str(r_pfad)]
        if brw_pfad.exists():
            befehl += ["--bodenrichtwert", str(brw_pfad)]
        if irw_pfad.exists():
            befehl += ["--immobilienrichtwert", str(irw_pfad)]
        if nhk_pfad.exists():
            befehl += ["--normalherstellungskosten", str(nhk_pfad)]
        if gmd_pfad.exists():
            befehl += ["--grundstuecksmarktdaten", str(gmd_pfad)]
        gewerke = ordner / "gewerke.yaml"
        if gewerke.exists():
            befehl += ["--gewerke", str(gewerke)]
        lauf.ruf("8 Residualwert", befehl, r_pfad)
        # Die Kennwerte auch in der Form ablegen, die eine Oberflaeche lesen
        # kann — damit dieselben Zahlen am Regler haengen und nicht eine zweite
        # Fassung davon.
        try:
            import residualwert as R
            schichtung = None
            if gewerke.exists():
                import gewerke as G
                schichtung = G.lade(gewerke)
            vorschau = R.vorschau_daten(R.lade_kalkulation(kalk),
                                        json.loads(brw_pfad.read_text()) if brw_pfad.exists()
                                        else None, schichtung)
            if beispielrechnung:
                vorschau["vermerk"] = BR.VERMERK
            (ordner / "wirtschaft-vorschau.json").write_text(json.dumps(
                vorschau, ensure_ascii=False, indent=1))
        except SystemExit as fehler:
            lauf.melde("8b Kennwerte fuer die Oberflaeche", "gescheitert", str(fehler)[:120])
        if r_pfad.exists():
            residual = json.loads(r_pfad.read_text())
            if beispielrechnung:
                residual["vermerk"] = BR.VERMERK
                r_pfad.write_text(json.dumps(residual, ensure_ascii=False, indent=1))
            # Was jemand selbst eingetragen hat, gehoert in dieselbe Liste wie
            # alles andere. Vorher verschwand es hinter dem Hash der
            # Kalkulationsgrundlage: die Auskunft sagte, *welche Datei*
            # gerechnet wurde, aber nicht, *welche Zahl darin* die Antwort
            # traegt — und genau das ist die Frage, die dieses Werkzeug sonst
            # ueberall beantwortet.
            for name, ast in (("wohnflaeche_je_bgf", "erloes"),
                              ("verkaufspreis_eur_je_m2_wfl", "erloes"),
                              ("vertriebskosten_anteil", "erloes"),
                              ("baunebenkosten_anteil", "weitere_kosten"),
                              ("wagnis_gewinn_anteil", "weitere_kosten"),
                              ("stellplatzschluessel_je_we", "stellplaetze"),
                              ("kosten_je_stellplatz_eur", "stellplaetze")):
                w = _aus_kalkulation(kalk, ast, name)
                if w is not None:
                    satz.setze(name, w["wert"], w["herkunft"],
                               quelle=w["quelle"], traegt_ergebnis=True,
                               begruendung=f"aus der Kalkulationsgrundlage "
                                           f"{kalk.name}",
                               ersetzbar_durch="belegen statt schätzen — eine "
                                               "genannte Quelle hebt die Herkunft")
            eigen = _aus_kalkulation(kalk, None, "kg300_400_eur_je_m2_bgf")
            if eigen is not None:
                satz.setze("kg300_400_eur_je_m2_bgf", eigen["wert"],
                           eigen["herkunft"], quelle=eigen["quelle"],
                           traegt_ergebnis=True,
                           begruendung="eigener Sammelkennwert statt NHK 2010",
                           ersetzbar_durch="belegen statt schätzen — eine "
                                           "genannte Quelle hebt die Herkunft")
            # Die Kalkulationsgrundlage ist eine Datei des Nutzers, kein
            # Dokument einer Behoerde: `nutzer_gesetzt` mit der Pruefsumme als
            # Fundstelle (DR-0020 Nachtrag IV, Konkretisierung 07.11.2026 II,
            # #161). Bis zum 07.11.2026 hiess sie `festgesetzt`, sobald die
            # Werte darin belegt waren, und stand damit einen Rang UEBER dem,
            # was sie enthielt. Ist ein Wert darin schwaecher, gewinnt er.
            satz.setze("kalkulationsgrundlage", kalk.name,
                       HK.schwaechste([HK.NUTZER_GESETZT, residual["herkunft"]]),
                       quelle="Prüfsumme "
                              + residual["grundlage"]["kalkulation"]["sha256"][:23] + "…",
                       traegt_ergebnis=True,
                       begruendung=f"Datei des Nutzers; schwächste Herkunft darin: "
                                   f"{residual['herkunft']}",
                       ersetzbar_durch="Erlös- und Kostenkennwerte belegen "
                                       "(Gutachterausschuss, BKI, Herstellerangebot)")
            befunde += residual.get("befund") or []
            # Die groesste Ungenauigkeit der ganzen Kette steht in keiner
            # Eingangsgroesse, weil sie keine ist: das Verfahren kennt keine
            # Zeit. Sie gehoert genannt, sobald eine Zahl herauskommt — vorher
            # waere es Laerm, nachher ist es der entscheidende Vorbehalt.
            if residual.get("grundstueck_max_eur") is not None:
                befunde.append(ZEITACHSE_BEFUND)

    if vorf:
        VF.kennzeichne(satz, set(vorgaben) | ({"bauhuelle"} if gestellt is not None else set()))
    ersetzt = satz.uebernimm(vorgaben)
    e = _ergebnis(lauf, satz, kontext, regelwerk, kennzahlen, variante,
                  huelle, brw, residual, befunde, ersetzt, adresse, gd,
                  uesg)
    if beispielrechnung:
        e["beispielrechnung"] = BR.VERMERK
    if vorf:
        e["vorfuehrung"] = VF.HINWEIS
    return e


def _finde_brw() -> Path | None:
    if not DATEN.exists():
        return None
    treffer = sorted(DATEN.glob("BRW_*.shp"))
    return treffer[-1] if treffer else None


def _gemeindeschluessel(grundstueck: Path) -> str | None:
    """Der AGS aus dem grundstueck.geojson — oder nichts.

    Er entscheidet beim Laerm, welcher Weg gilt. Fehlt er, entscheidet
    der Kartendienst, und die Auskunft sagt das.
    """
    try:
        roh = json.loads(Path(grundstueck).read_text())
    except (OSError, json.JSONDecodeError):
        return None
    ags = str(((roh.get("adresse") or {}).get("gemeindeschluessel")
               or "")).strip()
    return ags if len(ags) == 8 and ags.isdigit() else None


def _finde_laerm() -> Path | None:
    """Der Ordner mit dem Laerm-Landesbestand, wenn er da ist.

    Er ist nicht Voraussetzung: fehlt er, antwortet der Kartendienst fuer
    ganz NRW. Wo er liegt, traegt die Auskunft in 32 Kreisen die staerkere
    Herkunft.
    """
    ordner = DATEN / "laerm"
    return ordner if ordner.exists() and any(ordner.rglob("*.shp")) else None


def _stand(produkte, ordner: Path | None) -> str:
    """Stand der Landesdatei(en) aus dem Manifest des Datenordners (T2, U4).

    Die Belege der Bestände tragen Datei und Hash, aber kein Datum; das Datum
    steht im Manifest (stand_beim_anbieter). Bei mehreren Dateien gilt die
    älteste — der Stand ist so alt wie sein ältester Teil. Kein Manifest oder
    kein Eintrag: leer, und die Zeile nennt keinen Stand, statt einen zu raten.
    """
    if ordner is None:
        return ""
    try:
        m = json.loads((Path(ordner).parent / "manifest.json").read_text(encoding="utf-8"))["bestaende"]
    except (OSError, ValueError, KeyError, TypeError):
        return ""
    staende = sorted(str((m.get(p) or {}).get("stand_beim_anbieter") or "")[:10] for p in produkte)
    staende = [x for x in staende if re.fullmatch(r"\d{4}-\d{2}-\d{2}", x)]
    if not staende:
        return ""
    j, mo, t = staende[0].split("-")
    return f"Stand der Datei {t}.{mo}.{j}"


def _finde_hwrm() -> Path | None:
    ordner = DATEN / "hwrm"
    return ordner if ordner.exists() and any(ordner.rglob("*.shp")) else None


# Wasserschutzgebiete: bis 15.11.2026 nicht von selbst gesucht (Lizenz
# ungeklärt, DR-0027 Nachtrag (VI) Ziff. 3). Seit 15.11.2026 True: Die
# Datensatzseite nennt für die Datei Zero 2.0, der Gründer will alle vier
# Dienste live (Rückmeldung Chat 01 vom 15.11.2026, H-b).
WSG_AUSWERTEN = True


def wsg_bestand(ausdruecklich: Path | None) -> Path | None:
    """Welcher WSG-Bestand läuft: nur ein ausdrücklich angegebener, solange
    WSG_AUSWERTEN aus ist. Der Server gibt nie einen an."""
    return ausdruecklich or (_finde_wsg() if WSG_AUSWERTEN else None)


def _finde_wsg() -> Path | None:
    """Der Ordner mit den Wasserschutzgebieten, wenn er da ist.

    Wo er liegt, laeuft der Schritt; wo nicht, wird er uebersprungen und
    sagt das (holen.py --fehlende holt ihn seit 15.11.2026 mit).
    """
    ordner = DATEN / "wsg"
    return ordner if ordner.exists() and any(ordner.rglob("*.shp")) else None


def _finde_uesg() -> Path | None:
    """Der Ordner mit den entpackten Ueberschwemmungsgebieten, wenn er da ist."""
    ordner = DATEN / "uesg"
    return ordner if ordner.exists() and any(ordner.rglob("*.shp")) else None


def _finde_bplan_in(daten: Path) -> Path | None:
    if not daten.exists():
        return None
    treffer = sorted(daten.glob("*.gpkg"))
    return treffer[-1] if treffer else None


def _finde_bplan() -> Path | None:
    return _finde_bplan_in(DATEN)


# Welche NHK-Gebaeudeart zu welcher Art der baulichen Nutzung passt. Die
# Zuordnung ist grob und soll es sein: zwischen 4.1, 4.2 und 4.3 liegen neun
# Prozent, zwischen Standardstufe 3 und 5 liegen fuenfzig. Wer hier feiner
# rechnet, poliert die falsche Stelle.
_ART_JE_NUTZUNG = {"WS": "4", "WR": "4", "WA": "4", "WB": "4",
                   "MD": "5.1", "MI": "5.1", "MU": "5.1", "MK": "5.3",
                   "GE": "15.4", "GI": "15.4"}


def _gebaeudeart_aus_nutzung(kz: dict | None, satz) -> str | None:
    """Die Gebaeudeart raten, aber die Annahme sichtbar lassen.

    Fuer Wohngebiete haengt die Nummer an der Zahl der Wohneinheiten, und die
    kennt dieses Werkzeug nicht: es modelliert Kubatur, keine Wohnungen.
    Ersatzweise entscheidet die BGF — mit Schwellen, die genannt werden.
    """
    if not kz:
        return None
    nutzung = (kz.get("regelwerk") or {}).get("art_der_nutzung")
    art = _ART_JE_NUTZUNG.get(str(nutzung).upper() if nutzung else "")
    if art is None:
        # Im Paragraf-34-Fall gibt es keine festgesetzte Art der baulichen
        # Nutzung — die steht nur im Bebauungsplan. Das ist der haeufigere
        # Fall, und ohne Ruckfall lief die NHK dort nie. Angenommen wird
        # Wohnungsbau; die Herkunft des Ergebnisses ist ohnehin platzhalter,
        # und --gebaeudeart ueberschreibt es.
        art = "4"
    if art != "4":
        return art
    bgf = 0.0
    for v in kz.get("varianten", []):
        bgf = max(bgf, sum(k.get("bgf_m2", 0.0) for k in v.get("baukoerper", [])))
    return "4.1" if bgf < 2000 else ("4.2" if bgf < 6000 else "4.3")


def _finde_irw() -> Path | None:
    if not DATEN.exists():
        return None
    treffer = sorted(DATEN.glob("IRW_*.shp"))
    return treffer[-1] if treffer else None


def _aus_kalkulation(pfad: Path, ast: str | None, name: str) -> dict | None:
    """Einen einzelnen Wert samt Herkunft aus der Kalkulationsgrundlage holen.

    Gelesen wird die Datei, nicht das Ergebnis: dort stehen Herkunft und
    Quelle so, wie sie eingetragen wurden.
    """
    try:
        import residualwert as R
        k = R.lade_kalkulation(pfad)
    except BaseException:
        return None
    w = (k.get(ast) or {}).get(name) if ast else k.get(name)
    if w is None:
        return None
    return {"wert": float(w), "herkunft": w.herkunft,
            "quelle": getattr(w, "quelle", "") or ""}


def _finde_kalkulation(ordner: Path) -> Path | None:
    for muster in ("*.k2.json", "kalkulation.yaml", "kalkulation.json"):
        treffer = sorted(ordner.glob(muster))
        if treffer:
            return treffer[0]
    return None


def _grund(lauf: Lauf, sonst: str) -> str:
    """Warum abgebrochen: die Störung beim Land, wenn es eine war (#201).

    Nur wenn ein Schritt eindeutig den Dienst nicht erreicht hat (Rückgabewert
    NF.NICHT_ERREICHBAR). Sonst der bisherige Satz — nie „nicht erreichbar“,
    wo der Dienst geantwortet hat.
    """
    if lauf.nicht_erreichbar:
        return KT.DIENST_NICHT_ERREICHBAR.format(
            gegenstand=KT.DIENST_GEGENSTAND.get(lauf.nicht_erreichbar, "die Daten"))
    return sonst


def _abbruch(lauf: Lauf, satz: A.Satz, grund: str, kontext: dict | None = None,
             adresse: str | None = None) -> dict:
    """Ein Abbruch ist auch ein Ergebnis — und muss dieselbe Form haben.

    Sonst scheitert die Darstellung an einem fehlenden Feld und meldet das
    statt des Grundes. Genau das ist am 12.09.2026 passiert: ein Lauf brach ab,
    und auf dem Schirm stand `KeyError: 'vorbehalt'`.
    """
    return {"format": FORMAT, "version": "0.1", "datenklasse": "K2",
            "erzeugt_am": date.today().isoformat(),
            "hinweis": "",
            "beantwortet": False, "grund": grund,
            "adresse": adresse,
            "rechtsfall": None,
            "bauhuelle": None,
            "antwort": {},
            "befunde": [],
            "ersetzte_annahmen": [],
            "schritte": lauf.schritte, "annahmen": satz.als_dict(),
            "kontext": _kontextkopf(kontext) if kontext else None,
            "vorbehalt": "Der Lauf ist abgebrochen — es gibt keine Auskunft, nur den "
                         "Grund und die Schritte bis dahin."}


def _kontextkopf(kontext: dict) -> dict:
    g = kontext["grundstueck"]
    return {"flurstueck": g.get("kennung"), "flaeche_m2": g.get("flaeche_m2"),
            "flaeche_herkunft": g.get("flaeche_herkunft"),
            "gemarkung": g.get("gemarkung"), "flur": g.get("flur"),
            "gelaende_m_nhn": kontext["bezugspunkt"].get("gelaende_m_nhn"),
            "nachbarn": kontext["statistik"].get("nachbarn")}


def _ergebnis(lauf, satz, kontext, regelwerk, kennzahlen, variante, huelle,
              brw, residual, befunde, ersetzt, adresse, grunddaten,
              uesg=None) -> dict:
    # Eine Auskunft ist so vertraulich wie ihr Grundstueck: synthetische
    # Beispieldaten erben keine Datenklasse, die sie nicht haben.
    klasse = grunddaten.get("datenklasse", "K2")
    k = variante["kennzahlen"]
    antwort = {
        "bgf_m2": k.get("bgf_m2"),
        "grundflaeche_m2": k.get("grundflaeche_m2"),
        "geschosse": huelle["baukoerper"][0]["geschosse"],
        "grz": k.get("grz"), "gfz": k.get("gfz"),
        "gebaeudeklasse": k.get("gebaeudeklasse"),
        "ampel": variante["ampel"],
        # Nicht dasselbe wie die Ampel: hier steht die eine Frage, die
        # entscheidet, ob die BGF ueberhaupt etwas tragen kann.
        "huelle_regelkonform": variante["ampel"] != "rot",
        # Ein Bauverbot nach § 78 WHG ist keine Eigenschaft der Huelle,
        # sondern des Ortes — und gehoert deshalb neben sie und nicht in sie.
        "bauverbot_hochwasser": bool((uesg or {}).get("bauverbot")),
        "hochwasserlage": LC.uesg_zustand(uesg) if uesg else None,
    }
    if brw:
        antwort["bodenrichtwert_eur_je_m2"] = brw.get("brw_eur_je_m2")
        antwort["grundstueck_zum_brw_eur"] = round(
            float(brw["brw_eur_je_m2"]) * float(kontext["grundstueck"]["flaeche_m2"]), 2) \
            if brw.get("brw_eur_je_m2") else None
        if brw.get("veraenderung_anteil") is not None:
            antwort["bodenwert_veraenderung"] = brw["veraenderung_anteil"]
    if residual:
        antwort["erloes_netto_eur"] = residual["erloes"]["netto_eur"]
        antwort["kosten_eur"] = residual["kosten"]["summe_ohne_gewinn_eur"]
        antwort["grundstueck_max_eur"] = residual["grundstueck_max_eur"]
        antwort["grundstueck_max_eur_je_m2"] = residual["grundstueck_max_eur_je_m2"]
        antwort["kalkulationstiefe"] = residual["kalkulationstiefe"]["anteil_an_kg300_400"]
        antwort["spanne"] = residual.get("spanne")

    return {
        "format": FORMAT, "version": "0.1", "datenklasse": klasse,
        "erzeugt_am": date.today().isoformat(),
        # Mit welchem Code (#128): ohne Stempel kann entscheide.py eine Studie
        # nur nach dem Datum einordnen. Seit #160 fuehrt es die Art
        # `machbarkeit` — die Studie traegt die Herkunft der Registerwerte.
        "erzeugt_mit": fassung.erzeugt_mit(),
        "hinweis": ("Enthält Anschrift und Flurstückskennzeichen — Projektdatum nach "
                    "DR-0012, gehört nicht in ein öffentliches Repo."
                    if klasse != "K1" else
                    "Synthetische Beispieldaten — keine reale Anschrift."),
        "beantwortet": True,
        "adresse": (grunddaten.get("adresse") or {}).get("amtlich") or adresse,
        "kontext": _kontextkopf(kontext),
        "rechtsfall": regelwerk.get("rechtsfall"),
        "bauhuelle": huelle,
        "antwort": antwort,
        "befunde": befunde,
        "annahmen": satz.als_dict(),
        "ersetzte_annahmen": ersetzt,
        "schritte": lauf.schritte,
        "vorbehalt":
            "Machbarkeitsauskunft, keine Genehmigungsprognose, kein "
            "Verkehrswertgutachten nach ImmoWertV, keine Steuer- und keine Anlageberatung. Die "
            "Bauhülle ist eine Annahme und keine Entwurfsleistung. Solange die "
            "schwächste Herkunft 'platzhalter' ist, taugt das Ergebnis zum Vergleich "
            "zweier Grundstücke, nicht als Grundlage einer Kaufentscheidung.",
    }


# ---------------------------------------------------------------- Darstellung

def _tsd(zahl, nachkomma: int = 0) -> str:
    if zahl is None:
        return "—"
    return (f"{zahl:,.{nachkomma}f}".replace(",", "\x00").replace(".", ",")
            .replace("\x00", "."))


# Farben und Schrift aus stil.py, der einen Quelle (Stufe 1, D1). Bis zum
# 07.11.2026 standen hier dieselben Farben ein zweites Mal wie in server.KOPF.
_STIL = ST.css() + """
body { background: var(--grund); color: var(--text); padding-block: 2.5rem;
  padding-left: 1rem; padding-right: 1rem; line-height: 1.55;
  font: 15px/1.55 var(--font); }
.blatt { max-width: 56rem; margin: 0 auto; }
h1 { font-size: 1.6rem; margin: 0 0 .2rem; letter-spacing: -.01em; }
h2 { font-size: 1.05rem; margin: 2.4rem 0 .6rem; letter-spacing: .02em;
  text-transform: uppercase; color: var(--leise); font-weight: 600; }
.unter { color: var(--leise); margin: 0 0 1.8rem; }
.kacheln { display: grid; gap: .8rem; grid-template-columns: repeat(auto-fit, minmax(13rem, 1fr)); }
.kachel { background: var(--feld); border: 1px solid var(--linie); border-radius: .5rem;
  padding: 1rem 1.1rem; }
.kachel.gross { grid-column: 1 / -1; }
.kachel .t { font-size: .8rem; text-transform: uppercase; letter-spacing: .04em;
  color: var(--leise); }
.kachel .w { font-size: 1.5rem; margin: .3rem 0 .1rem; font-variant-numeric: tabular-nums; }
.kachel.gross .w { font-size: 2.4rem; }
.kachel .z { color: var(--leise); font-size: .9rem; }
.balken { height: .45rem; background: var(--linie); border-radius: .3rem;
  overflow: hidden; margin: .5rem 0 .3rem; }
.balken > i { display: block; height: 100%; background: var(--gut); }
table { width: 100%; border-collapse: collapse; font-size: .92rem; }
/* Ohne feste Breiten verteilt der Browser nach Inhalt: die Wertspalte wird
   breit und bleibt leer, waehrend die Hinweisspalte — die laengsten Texte der
   Seite — auf 160 px zusammenfaellt und achtfach umbricht. Die Hinweise sind
   der Grund, warum es diese Tabelle gibt; sie bekommen die Haelfte. */
table.annahmen { table-layout: fixed; }
table.annahmen col.c-name { width: 22%; }
table.annahmen col.c-wert { width: 17%; }
table.annahmen col.c-herkunft { width: 11%; }
table.annahmen col.c-hinweis { width: 50%; }
table.annahmen td { overflow-wrap: anywhere; }
table.annahmen td.wert { white-space: normal; }
.wie-oben { color: var(--leise); font-size: .82rem; font-style: italic; }
td, th { padding: .42rem .5rem; border-bottom: 1px solid var(--linie);
  text-align: left; vertical-align: top; }
.wert { font-variant-numeric: tabular-nums; white-space: nowrap; }
.hinweis { color: var(--leise); font-size: .86rem; }
.woher, .warum, .ersatz, .betrieb { display: block; }
details.woher > summary { cursor: pointer; color: var(--akzent); font-size: .82rem; }
.zustaendig { display: block; font-size: .85rem; }
.warum { margin-top: .12rem; font-style: italic; }
.ersatz { margin-top: .12rem; color: var(--text); opacity: .75; }
.betrieb { margin-top: .15rem; font-size: .78rem; color: var(--fehlt); }
.tunliste { counter-reset: tun; list-style: none; padding: 0; margin: 0; }
li.tun { padding: .7rem 0 .7rem 2.1rem; border-bottom: 1px solid var(--linie);
         position: relative; }
.tunliste li.tun::before { counter-increment: tun; content: counter(tun);
  position: absolute; left: 0; top: .72rem; width: 1.5rem; height: 1.5rem;
  line-height: 1.45rem; text-align: center; border: 1px solid var(--linie);
  border-radius: 50%; font-size: .8rem; color: var(--leise); }
li.tun span { display: block; }
li.tun .bei { margin-top: .15rem; font-size: .88rem; }
li.tun .wirkt { margin-top: .25rem; color: var(--leise); font-size: .9rem; }
li.tun .betrifft { margin-top: .2rem; color: var(--leise); font-size: .78rem;
  font-variant: all-small-caps; letter-spacing: .03em; }
.drucken { margin-left: .6rem; font: inherit; font-size: .8rem;
  padding: .12rem .5rem; border: 1px solid var(--linie); border-radius: .35rem;
  background: transparent; color: var(--leise); cursor: pointer; }

/* Gedruckt ist die Auskunft ein Dokument, das jemand weitergibt oder
   abheftet — kein Abbild eines Bildschirms. Deshalb: helles Papier auch aus
   einem dunklen Browser, keine Bedienelemente, und kein Seitenumbruch mitten
   durch eine Annahme oder einen Arbeitsschritt. */
@page { margin: 18mm 15mm; }
@media print {
  body { background: var(--bg); color: var(--fg); padding: 0; font-size: 10.5pt; }
  .blatt { max-width: none; }
  .drucken { display: none; }
  .kacheln { break-inside: avoid; }
  tr, li, li.tun, .kachel { break-inside: avoid; }
  h2 { break-after: avoid; }
  .tabelle { overflow: visible; }
  a[href]::after { content: ""; }
}
.riegel { border: 1px solid var(--fehlt); border-left-width: 4px;
  border-radius: .4rem; padding: .8rem 1rem; margin: 0 0 1rem;
  color: var(--fehlt); line-height: 1.5; break-inside: avoid; }
.kachel.warnt { border-color: var(--fehlt); }
.kachel.warnt .t, .kachel.warnt .z strong { color: var(--fehlt); }
.pille { font-size: .76rem; padding: .1rem .45rem; border-radius: .8rem;
  border: 1px solid currentColor; white-space: nowrap; }
.pille.gut { color: var(--gut); } .pille.offen { color: var(--offen); }
.pille.fehlt { color: var(--fehlt); }
.schwer { font-size: .72rem; color: var(--fehlt); border: 1px solid currentColor;
  border-radius: .8rem; padding: 0 .35rem; margin-left: .3rem; }
ul { padding-left: 1.1rem; } li { margin: .25rem 0; }
li.rot { color: var(--fehlt); } li.gelb { color: var(--offen); }
.lauf { color: var(--leise); max-width: 42rem; }
.fuss { margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid var(--linie);
  color: var(--leise); font-size: .86rem; }
.tabelle { overflow-x: auto; }
/* Am Telefon ist eine vierspaltige Tabelle unlesbar. Jede Annahme wird dort
   zu einem eigenen Block — dieselbe Information, andere Anordnung. */
@media (max-width: 640px) {
  .annahmen, .annahmen tbody, .annahmen tr, .annahmen td { display: block; width: auto; }
  .annahmen tr { padding: .55rem 0; border-bottom: 1px solid var(--linie); }
  .annahmen td { border: 0; padding: 0; }
  .annahmen td.wert { font-size: 1.05rem; margin: .1rem 0 .25rem; white-space: normal; }
  .annahmen td:first-child { color: var(--leise); font-size: .84rem;
    text-transform: uppercase; letter-spacing: .03em; }
  .kachel.gross .w { font-size: 1.9rem; }
  .spanne td { padding-left: 0; }
}
"""


KLAPPE_LEER = AG.LEER


def klappe_oeffentlich(roh: str, eingabe: str | None = None) -> str:
    """Was die Klappe der Abbruchseite öffentlich zeigt (Chat 01, 29.11.2026).

    #201 will die technische Zeile in der Klappe, damit ein Besucher den
    Fehler melden kann; #216 will keine Pfade und keine Befehle in
    öffentlichen Texten. Beides zusammen: nur die **letzte** Zeile der
    Meldung, ohne Dateipfad, ohne Befehl und ohne Teile der Eingabe (Anschrift
    oder Flurstücksangabe). Bleibt nichts übrig, sagt die Klappe das. Die
    volle Rohmeldung gibt es nur örtlich.
    """
    zeilen = [z.strip() for z in (roh or "").splitlines() if z.strip()]
    z = zeilen[-1] if zeilen else ""
    return AG.oeffentlich(z, eingabe, KLAPPE_LEER) or KLAPPE_LEER


def _abbruchseite(e: dict, oeffentlich: bool = False) -> str:
    """Warum es nicht ging, und wie weit es kam — mehr gibt es nicht zu zeigen."""
    # Die volle Ausgabe des gescheiterten Schrittes gehoert auf die Seite, nicht
    # nur in die Datei: wer den Abbruch sieht, soll ihn melden koennen, ohne
    # vorher ein JSON zu oeffnen. Eingeklappt, damit sie nicht die Antwort ist.
    # Öffentlich nur die gefilterte letzte Zeile (klappe_oeffentlich, Chat 01
    # 29.11.2026, #201 mit #216), örtlich die volle Meldung.
    def zeile(x: dict) -> str:
        voll = x.get("ausgabe")
        if voll and oeffentlich:
            voll = klappe_oeffentlich(voll, e.get("adresse") or e.get("eingabe"))
        mehr = (f'<details><summary class="hinweis">vollständige Meldung</summary>'
                f'<pre style="white-space:pre-wrap;font-size:.8rem">{_text(voll)}</pre>'
                f'</details>') if voll else ""
        return (f'<li><span class="pille '
                f'{"fehlt" if x["zustand"] == "gescheitert" else "gut"}">'
                f'{_text(x["zustand"])}</span> {_text(x["schritt"])} '
                f'<span class="hinweis">{_text(x["text"])}</span>{mehr}</li>')

    schritte = "".join(zeile(x) for x in e.get("schritte") or [])
    return f"""<title>Machbarkeit · abgebrochen</title>
<meta name="viewport" content="width=device-width,initial-scale=1">{ST.kopfzeilen()}<style>{_STIL}</style>
<div class="blatt">
<h1>{_text(e.get("adresse") or "Auskunft")}</h1>
<p class="unter">Der Lauf ist abgebrochen — {_text(e.get("erzeugt_am"))}</p>
<div class="kachel gross"><div class="t">Nicht beantwortet</div>
<div class="w" style="font-size:1.2rem;line-height:1.4">{_text(e.get("grund"))}</div></div>
<h2>Wie weit es kam</h2>
<ul>{schritte or "<li>kein Schritt protokolliert</li>"}</ul>
<p class="fuss">{_text(e.get("vorbehalt") or "")}</p>
</div>
"""


# Eine Zeile je Zustand aus sitecontext.herkunft. Bis zum 07.11.2026 fehlte
# `nutzer_gesetzt`, und der Bericht brach ab, sobald ein solcher Wert in den
# Annahmen stand (#161, Block 84 haelt jede solche Abbildung vollstaendig).
MARKE = {"festgesetzt": ("belegt", "gut"), "amtlich": ("amtlich", "gut"),
         "abgeleitet": ("hergeleitet", "gut"),
         "nutzer_gesetzt": ("Ihre Annahme", "offen"),
         "platzhalter": ("angenommen", "offen"),
         "nicht_ableitbar": ("unbekannt", "fehlt")}


def _text(wert) -> str:
    """Jeder Wert geht escaped in die Seite — Adressen enthalten & und <."""
    from html import escape
    return escape("" if wert is None else str(wert), quote=True)


def _betont(roh: str) -> str:
    """Die Berichte markieren Wichtiges mit **…**. In der Seite ist das fett,
    nicht Sternchen — sonst liest der Empfaenger Auszeichnungszeichen."""
    teile = _text(roh).split("**")
    return "".join(t if i % 2 == 0 else f"<strong>{t}</strong>"
                   for i, t in enumerate(teile))


def bplan_abgerufen(daten: Path | None = None) -> str:
    """Wann der Landesdatensatz der Bauleitpläne geholt wurde, aus dem Manifest
    des Bestands (Quellenvermerk „Land NRW, abgerufen am“, Chat 01 13.11. und
    15.11.2026). Rückfall: es sagen, nicht raten."""
    try:
        b = json.loads(((daten or DATEN) / "manifest.json").read_text(encoding="utf-8"))["bestaende"]["bauleitplaene"]
        j, m, t = b["geholt_am"][:10].split("-")
        return f"abgerufen am {t}.{m}.{j}"
    except (OSError, ValueError, KeyError, TypeError):
        return "Abrufdatum hier nicht bekannt"


SCHRITT_BPLAN = "3b Bauleitplanung"


def bplan_ausgewertet(schritte: list | None) -> bool:
    """Ob Schritt 3b in diesem Lauf den Landesbestand ausgewertet hat."""
    for s in schritte or []:
        if s.get("schritt") == SCHRITT_BPLAN:
            return s.get("zustand") not in ("uebersprungen", "gescheitert")
    return False


def quellenvermerk(daten: Path | None = None, bauleitplaene: bool | None = None) -> str:
    """Der eine Quellen- und Lizenzvermerk für Fuß und Quellenzeile (T3,
    Wortlaut Chat 01 vom 15.11.2026, Gründer „Ja“). Vorher standen zwei
    Fassungen nebeneinander — im Fuß des Dienstes und unter der Auskunft —
    und sagten dasselbe in verschiedenen Worten (Fehlerklasse 5).

    E6 (#216, Chat 01 28.11.2026): Der Satz zu den Bauleitplänen nannte eine
    Quelle auch dann, wenn keine ausgewertet wurde. Sein Wortlaut bleibt;
    er steht nur noch, wenn sie benutzt wird — unter einer Auskunft, wenn
    Schritt 3b ausgewertet hat (`bauleitplaene`), im Fuß des Dienstes, wenn
    der Landesbestand am Dienst liegt (`None`: am Bestand entschieden)."""
    if bauleitplaene is None:
        bauleitplaene = _finde_bplan_in(daten or DATEN) is not None
    return ("Daten: Land NRW (Geobasis NRW, Gutachterausschüsse, Landesamt für Natur, "
            "Umwelt und Klima), Datenlizenz Deutschland – Zero – Version 2.0. "
            "Umgebungslärm: Land NRW, Datenlizenz Deutschland – Namensnennung – "
            "Version 2.0, aus dem Kartendienst abgeleitet. "
            + (f"Bauleitpläne nur als Hinweis, Lizenz offen: Land NRW, {bplan_abgerufen(daten)}. "
               if bauleitplaene else "")
            + "Woher jede Angabe kommt, steht an ihrer Zeile.")


def _quellenzeile(e: dict) -> str:
    """Woher die Daten dieser Auskunft stammen — im Vorfuehrlauf: von nirgends."""
    if e.get("vorfuehrung"):
        return ("Alle Daten dieser Auskunft sind erfunden (Demo-Datensatz Musterweg): "
                "keine Geobasisdaten, keine Bodenrichtwerte, keine Landesdaten.")
    return quellenvermerk(bauleitplaene=bplan_ausgewertet(e.get("schritte")))


def seite(e: dict, oeffentlich: bool = False) -> str:
    """Eine in sich geschlossene Seite über das Ergebnis — kein externes Nichts.

    `oeffentlich` entscheidet über eine Spalte, nicht über eine Zahl. Was am
    Dienst fehlt, ist für einen Besucher kein Hinweis, sondern ein Befehl, den
    er nicht ausführen kann — und ein Wegweiser in die Innereien des Servers.
    """
    if not e.get("beantwortet", True):
        return _abbruchseite(e, oeffentlich)
    a = e.get("antwort") or {}
    ab = e["annahmen"]["abdeckung"]
    kopf = e.get("adresse") or "Grundstueck"
    kx = e.get("kontext") or {}
    # Demonstrationsmodus (DR-0027 9.2): JEDE Zahl, jede Seite, der
    # Dateiname. Gesetzt wird der Vermerk hier an den Stellen, die Zahlen
    # tragen — Kacheln, Tabellenwerte, Spanne, Befunde, Schritte —, und
    # Block 70 sucht nach dem Muster, ob eine davon ohne ihn bleibt.
    demo = bool(e.get("beispielrechnung"))
    vz = BR.zahl if demo else (lambda x: x)

    def kachel(titel, wert, zusatz="", gross=False, warnt=False):
        return (f'<div class="kachel{" gross" if gross else ""}'
                f'{" warnt" if warnt else ""}">'
                f'<div class="t">{_text(titel)}</div><div class="w">{vz(wert)}</div>'
                f'<div class="z">{zusatz}</div></div>')

    # Eine Huelle, die die Bauordnung verletzt, traegt keine belastbare BGF —
    # und damit auch keinen belastbaren Preis. Das muss an der Zahl stehen,
    # nicht nur weiter unten in den Befunden.
    regelwidrig = a.get("huelle_regelkonform") is False
    bauverbot = a.get("bauverbot_hochwasser") is True
    kacheln = []
    if a.get("grundstueck_max_eur") is not None:
        zusatz = f'{_tsd(a.get("grundstueck_max_eur_je_m2"), 2)} €/m²'
        if bauverbot:
            zusatz += (' · <strong>in einem Überschwemmungsgebiet gerechnet — '
                       'die Errichtung ist untersagt</strong>')
        if regelwidrig:
            zusatz += (' · <strong>auf einer nicht regelkonformen Bauhülle '
                       'gerechnet — eher zu hoch</strong>')
        kacheln.append(kachel(
            "Maximal tragbarer Grundstückspreis",
            f'{_tsd(a["grundstueck_max_eur"])} €', zusatz,
            gross=True, warnt=regelwidrig or bauverbot))
    else:
        kacheln.append(kachel(
            "Maximal tragbarer Grundstückspreis", "noch nicht beantwortet",
            "es fehlen Erlös- und Kostenkennwerte", gross=True))
    if a.get("bodenrichtwert_eur_je_m2"):
        zusatz = f'Grundstück {_tsd(a.get("grundstueck_zum_brw_eur"))} €'
        if a.get("bodenwert_veraenderung") is not None:
            zusatz += f' · {a["bodenwert_veraenderung"] * 100:+.1f} % seit dem Vorwert'
        kacheln.append(kachel("Bodenrichtwert",
                              f'{_tsd(a["bodenrichtwert_eur_je_m2"], 2)} €/m²', zusatz))
    kacheln.append(kachel(
        "Angenommene Bebauung",
        f'{_tsd(a.get("bgf_m2"), 1)} m² BGF',
        f'{a.get("geschosse")} Geschosse · GRZ {a.get("grz")} · '
        f'GFZ {a.get("gfz")} · {a.get("gebaeudeklasse") or ""}'
        + ('<br><strong>Hülle nicht regelkonform — siehe Befunde</strong>'
           if regelwidrig else ''),
        warnt=regelwidrig))
    kacheln.append(kachel("Grundstück",
                          f'{_tsd(kx.get("flaeche_m2"), 1)} m²',
                          f'Flurstück {kx.get("flurstueck")}'
                          + (f' · {kx.get("gemarkung")}' if kx.get("gemarkung") else "")))

    zeilen = []
    vorheriger_hinweis = ""
    for x in e["annahmen"]["annahmen"]:
        wortlaut, klasse = MARKE[x["herkunft"]]
        schwer = ' <span class="schwer" title="trägt das Ergebnis">trägt</span>' \
                 if x.get("traegt_ergebnis") else ""
        # Drei verschiedene Fragen, drei Zeilen. Vorher stand hier nur die
        # erste nichtleere davon, und bei den Grundstuecksmarktdaten gewann
        # der Ersatzhinweis — die 6.490 EUR/m2 standen also ohne Quelle da,
        # obwohl sie ein Koelner Gemeindedurchschnitt sind.
        teile = []
        if x.get("quelle"):
            teile.append(f'<span class="woher">{_text(x["quelle"])}</span>')
        if x.get("begruendung"):
            teile.append(f'<span class="warum">{_text(x["begruendung"])}</span>')
        if x.get("ersetzbar_durch"):
            teile.append(f'<span class="ersatz">ersetzbar durch '
                         f'{_text(x["ersetzbar_durch"])}</span>')
        if not oeffentlich and x.get("betreiber_muss"):
            teile.append(f'<span class="betrieb">Betrieb: '
                         f'{_text(x["betreiber_muss"])}</span>')
        hinweis = "".join(teile)
        # Vier Zeilen hintereinander mit demselben Hinweis (grz_max, gfz_max,
        # vollgeschosse_max, gh_max_m teilen sich einen) sind keine
        # Information, sondern eine Wand. Der Hinweis steht einmal; darunter
        # steht, dass er weiter gilt.
        #
        # Aber nur bei langen. "Liegenschaftskataster" zweimal zu lesen kostet
        # nichts; "wie darueber" dafuer zu lesen kostet einen Blick nach oben
        # und liefert weniger. Zusammengefasst wird eine Wand, kein Wort.
        lang = len(_STRIP.sub("", hinweis)) > 60
        if lang and hinweis == vorheriger_hinweis:
            hinweis = '<span class="wie-oben">wie darüber</span>'
        else:
            vorheriger_hinweis = hinweis
        # T1 (Skizze „Texte und Angaben gut setzen“, Gründer „Ja“ 15.11.2026):
        # sichtbar Thema, Befund, Herkunft; alles Weitere in der Klappe
        # „woher“, gedruckt offen. Der Hash bleibt im Ergebnis und im Export,
        # auf der Seite nicht. In den K.-o.-Zeilen steht die zuständige Stelle
        # sichtbar, sobald die Zeile das Ergebnis trägt (Befund oder nicht
        # geprüft).
        hinweis = _HASH.sub("", hinweis)
        sichtbar = ""
        if x.get("ersetzbar_durch") and (
                x.get("stelle_zeigen")  # #198: Befund nicht Grün
                or (x.get("name") in K_O_ZEILEN
                    and (x.get("traegt_ergebnis") or x.get("herkunft") == "nicht_ableitbar"))):
            sichtbar = f'<span class="zustaendig">zuständig: {_text(x["ersetzbar_durch"])}</span>'
        klappe = (f'<details class="woher"><summary>woher</summary>{hinweis}</details>'
                  if _STRIP.sub("", hinweis).strip() else "")
        zeilen.append(
            f'<tr class="{klasse}"><td>{_text(x["name"])}{schwer}</td>'
            f'<td class="wert">{vz(_text(x["wert"]))}</td>'
            f'<td><span class="pille {klasse}">{wortlaut}</span></td>'
            f'<td class="hinweis">{sichtbar}{klappe}</td></tr>')

    spanne = ""
    if a.get("spanne"):
        s_zeilen = "".join(
            f'<tr><td>{_text(x["fall"])}</td><td class="wert">{vz(_tsd(x["grundstueck_max_eur"]) + " €")}</td>'
            f'<td class="wert">{vz(_tsd(x.get("grundstueck_max_eur_je_m2"), 2) + " €/m²")}</td></tr>'
            for x in a["spanne"])
        spanne = (f'<h2>Wie sicher ist das?</h2><p class="lauf">Zehn Prozent auf Erlös '
                  f'und Kosten — der tragbare Preis ist die Differenz zweier großer '
                  f'Zahlen und reagiert um ein Vielfaches heftiger als seine '
                  f'Eingaben.</p><table class="spanne">{s_zeilen}</table>')

    def _befund(x: str) -> str:
        art = x.split(":")[0] if x.split(":")[0] in ("rot", "gelb") else ""
        ohne = x.split(":", 1)[1].strip() if art else x
        return f'<li class="{art}">{vz(_betont(ohne))}</li>'

    befunde = "".join(_befund(x) for x in e.get("befunde") or [])
    schritte_offen = "".join(
        f'<li class="tun"><strong>{_text(x["titel"])}</strong>'
        f'<span class="bei">{_text(x["bei"])}</span>'
        f'<span class="wirkt">{_text(x["wirkt"])}</span>'
        f'<span class="betrifft">löst auf: {_text(", ".join(x["betrifft"]))}</span>'
        f'</li>' for x in naechste_schritte(e))
    schritte = "".join(
        f'<li><span class="pille {"gut" if x["zustand"] in ("gelaufen", "vorhanden") else "fehlt"}">'
        f'{_text(zustandstext(x["zustand"]))}</span> {_text(x["schritt"])} '
        f'<span class="hinweis">{vz(_text(x["text"]))}'
        # #216: was der Betreiber tun muss, nur oertlich.
        f'{"" if oeffentlich or not x.get("betrieb") else " · Betrieb: " + _text(x["betrieb"])}'
        f'</span></li>'
        for x in e.get("schritte") or [])

    # Ein K.-o.-Kriterium in einer Liste mit dem 125-mm-Raster ist keines.
    # Es steht deshalb vor der Zahl und nicht unter ihr — das war die
    # Entscheidung, und die erste Fassung hat sie nicht eingehalten.
    riegel = ""
    if bauverbot:
        rot_uesg = [x for x in (e.get("befunde") or [])
                    if x.startswith("rot:") and "Überschwemmungsgebiet" in x]
        riegel = ('<div class="riegel"><strong>Bevor die Zahl gelesen wird: '
                  'dieses Grundstück liegt in einem Überschwemmungsgebiet.'
                  '</strong> '
                  + " ".join(_betont(x.split(":", 1)[1].strip())
                             for x in rot_uesg)
                  + ' Die Rechnung darunter unterstellt, dass gebaut werden '
                    'darf. Ob das hier zutrifft, sagt die Untere '
                    'Wasserbehörde — nicht dieses Werkzeug.</div>')

    anteil = ab["anteil_belegt"]
    titel = f"Machbarkeit · {kopf}"
    return f"""<title>{_text(BR.titel(titel) if demo else titel)}</title>
<meta name="viewport" content="width=device-width,initial-scale=1">{ST.kopfzeilen()}<style>{_STIL}{BR.STIL if demo else ""}</style>
<div class="blatt">
{BR.seitenkopf(e.get("vorfuehrung", "")) if demo else ""}
<h1>{_text(kopf)}</h1>
<p class="unter">Machbarkeitsauskunft vom {_text(e["erzeugt_am"])} · Rechtsfall
{_text(e.get("rechtsfall") or "offen")}
<button type="button" class="drucken" onclick="window.print()">als PDF
sichern</button></p>

{riegel}
<div class="kacheln">{"".join(kacheln)}</div>

<h2>Worauf die Antwort steht</h2>
<div class="balken"><i style="width:{anteil * 100:.1f}%"></i></div>
<p class="lauf">{vz(f'<strong>{ab["belegt"]} von {ab["eingangsgroessen"]}</strong> '
f'Eingangsgrößen sind belegt ({anteil * 100:.0f} %), davon tragend '
f'{ab["tragende_belegt"]} von {ab["tragende_groessen"]}.')} Schwächste Herkunft:
<strong>{_text(ab["schwaechste_herkunft"])}</strong>. Die Zahl ist ungewichtet — ein
fehlender Verkaufspreis zählt darin so viel wie eine fehlende Bauweise.
Maßgeblich ist die Liste, nicht der Balken.</p>
<div class="tabelle"><table class="annahmen"><colgroup><col class="c-name">
<col class="c-wert"><col class="c-herkunft"><col class="c-hinweis"></colgroup>
{"".join(zeilen)}</table></div>

{spanne}

<h2>Was dabei aufgefallen ist</h2>
<ul>{befunde or "<li>nichts</li>"}</ul>

<h2>Nächste Schritte der Prüfung</h2>
<p class="lauf">In dieser Reihenfolge, weil die obersten Punkte die unteren
mitbestimmen: das Planungsrecht legt die Hülle fest, die Hülle die Fläche,
die Fläche den Erlös.</p>
<ol class="tunliste">{schritte_offen or
  "<li class='tun'><strong>Nichts Tragendes ist mehr offen.</strong>"
  "<span class='wirkt'>Jede Eingangsgröße, die das Ergebnis trägt, ist "
  "belegt. Was bleibt, ist die Prüfung der Belege selbst.</span></li>"}</ol>

<h2>Wie es gerechnet wurde</h2>
<ul>{schritte}</ul>

<p class="fuss">{_text(e["vorbehalt"])}</p>
<p class="fuss">{_text(e.get("hinweis") or "")}
{_quellenzeile(e)}</p>
</div>
<script>/* T1: Wer druckt, gibt die Herkunft mit — alle Klappen „woher“ offen. */
addEventListener("beforeprint", () => document.querySelectorAll("details.woher").forEach(d => d.open = true));</script>
"""


# -------------------------------------------------------------------- CLI ---

def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("adresse", nargs="?", help='z. B. "Domkloster 4, Köln"')
    p.add_argument("--flurstueck", help="statt einer Adresse eine fertige Geometrie")
    p.add_argument("--arbeitsordner", default=".",
                   help="wo Zwischenstaende liegen (Standard: hier)")
    p.add_argument("--annahmen", help="eigene Vorgaben (annahmen.py --vorlage)")
    p.add_argument("--dazu", metavar="ADRESSE", action="append", default=[],
                   help="weiteres Flurstueck ueber seine Adresse dazunehmen "
                        "(mehrfach moeglich)")
    p.add_argument("--kalkulation", help="Kalkulationsgrundlage (K2)")
    p.add_argument("--beispielrechnung", action="store_true",
                   help="Demonstrationsmodus (DR-0027 9.2): mit ERFUNDENEN Kennwerten "
                        "rechnen; jede Zahl traegt den Vermerk. Nie zusammen mit --kalkulation")
    p.add_argument("--hwrm-ordner", metavar="ORDNER",
                   help="Ordner mit den Hochwassergefahrenkarten "
                        "(Standard: daten/hwrm)")
    p.add_argument("--wsg-ordner", metavar="ORDNER",
                   help="Ordner mit den Wasserschutzgebieten "
                        "(Standard: daten/wsg)")
    p.add_argument("--uesg-ordner", metavar="ORDNER",
                   help="Ordner mit den Ueberschwemmungsgebieten "
                        "(Standard: daten/uesg)")
    p.add_argument("--bplan-gpkg", metavar="DATEI",
                   help="Bauleitplan-GeoPackage (holen.py --bauleitplaene)")
    p.add_argument("--irw-shape", metavar="DATEI",
                   help="Immobilienrichtwert-Shapefile (holen.py --immobilienrichtwerte)")
    p.add_argument("--teilmarkt", type=int,
                   help="Teilmarkt des Immobilienrichtwerts, wenn mehrere am Punkt liegen")
    p.add_argument("--gebaeudeart", metavar="NR",
                   help="NHK-Gebaeudeart, z. B. 4.2 (normalherstellungskosten.py "
                        "--liste); ohne Angabe aus der Art der baulichen Nutzung "
                        "abgeleitet")
    p.add_argument("--standardstufe", choices=["3", "4", "5"],
                   help="Standardstufe der NHK 2010: 3 durchschnittlich, 4 gehoben, "
                        "5 stark gehoben. Ohne Angabe 3 als Platzhalter")
    p.add_argument("--brw-shape", help="amtliches Bodenrichtwert-Shapefile")
    p.add_argument("--cache", metavar="ORDNER",
                   help="Gebietscache fuer LoD2- und DGM-Kacheln (holen.py --cache)")
    p.add_argument("--neu", action="store_true",
                   help="alles neu rechnen, auch was schon vorliegt")
    p.add_argument("--output", help="machbarkeit.json")
    p.add_argument("--seite", help="machbarkeit.html")
    p.add_argument("--interaktiv", action="store_true",
                   help="zusaetzlich die 3D-Oberflaeche erzeugen, in der die Bauhuelle "
                        "keine Annahme mehr ist, sondern Deine Entscheidung")
    args = p.parse_args(argv)

    ordner = Path(args.arbeitsordner).resolve()
    vorgaben = A.lade_vorgaben(Path(args.annahmen) if args.annahmen else None)
    print(f"Machbarkeit — {args.adresse or args.flurstueck}")
    print("=" * 72)
    e = rechne(args.adresse, ordner, vorgaben,
               Path(args.flurstueck) if args.flurstueck else None, args.neu,
               Path(args.kalkulation) if args.kalkulation else None,
               Path(args.brw_shape) if args.brw_shape else None,
               dazu=args.dazu,
               irw_shape=Path(args.irw_shape) if args.irw_shape else None,
               teilmarkt=args.teilmarkt,
               bplan_shape=Path(args.bplan_gpkg) if args.bplan_gpkg else None,
               uesg_ordner=Path(args.uesg_ordner) if args.uesg_ordner else None,
               wsg_ordner=Path(args.wsg_ordner) if args.wsg_ordner else None,
               hwrm_ordner=Path(args.hwrm_ordner) if args.hwrm_ordner else None,
               gebaeudeart=args.gebaeudeart, standardstufe=args.standardstufe,
               cache=Path(args.cache) if args.cache else None,
               beispielrechnung=args.beispielrechnung)

    print()
    if e.get("beispielrechnung"):
        print(f"  *** {e['beispielrechnung']} ***")
    if not e["beantwortet"]:
        print(f"Nicht beantwortet: {e['grund']}")
    else:
        a = e["antwort"]
        if a.get("grundstueck_max_eur") is not None:
            print(f"  Maximal tragbarer Grundstueckspreis: "
                  f"{_tsd(a['grundstueck_max_eur'])} EUR "
                  f"({_tsd(a.get('grundstueck_max_eur_je_m2'), 2)} EUR/m2)"
                  + (f" — {e['beispielrechnung']}" if e.get("beispielrechnung") else ""))
        else:
            print("  Maximal tragbarer Grundstueckspreis: noch nicht beantwortet "
                  "— es fehlen Erlös- und Kostenkennwerte")
        if a.get("bodenrichtwert_eur_je_m2"):
            print(f"  Bodenrichtwert                    : "
                  f"{_tsd(a['bodenrichtwert_eur_je_m2'], 2)} EUR/m2")
        print(f"  Angenommene Bebauung              : {_tsd(a.get('bgf_m2'), 1)} m2 BGF, "
              f"{a.get('geschosse')} Geschosse, Ampel {a.get('ampel')}")
        if a.get("huelle_regelkonform") is False:
            print("  ACHTUNG: die Huelle ist nicht regelkonform — jede Zahl "
                  "auf dieser BGF ist eher zu hoch.")
    ab = e["annahmen"]["abdeckung"]
    print(f"\n  {ab['belegt']} von {ab['eingangsgroessen']} Eingangsgroessen belegt "
          f"({ab['anteil_belegt'] * 100:.0f} %), schwächste Herkunft "
          f"{ab['schwaechste_herkunft']}")
    for name in e["annahmen"]["tragend_offen"]:
        eintrag = next(x for x in e["annahmen"]["annahmen"] if x["name"] == name)
        print(f"    offen und tragend: {name} — "
              f"{eintrag.get('ersetzbar_durch') or eintrag.get('begruendung', '')}")
        if eintrag.get("betreiber_muss"):
            print(f"      Betrieb: {eintrag['betreiber_muss']}")

    # Demonstrationsmodus: der Dateiname traegt es (DR-0027 9.2).
    vorsatz = BR.DATEIVORSATZ if e.get("beispielrechnung") else ""
    ziel_json = Path(args.output) if args.output else ordner / (vorsatz + "machbarkeit.json")
    ziel_json.write_text(json.dumps(e, ensure_ascii=False, indent=1))
    ziel_html = Path(args.seite) if args.seite else ordner / (vorsatz + "machbarkeit.html")
    ziel_html.write_text(seite(e))
    schluss = ("K2 — nicht ins oeffentliche Repo" if e.get("datenklasse") != "K1"
               else "K1 — Beispieldaten")
    print(f"\n{ziel_json} und {ziel_html} geschrieben ({schluss}).")

    if args.interaktiv and e["beantwortet"]:
        befehl = [sys.executable, str(HIER / "oberflaeche.py"),
                  "--kontext", str(ordner / "kontext.json"),
                  "--recht", str(ordner / "planungsrecht.yaml"),
                  "--studie", str(ordner / "kubatur.json"),
                  "--annahmen", str(ziel_json),
                  "--output", str(ordner / "kubatur.html")]
        wv = ordner / "wirtschaft-vorschau.json"
        if wv.exists():
            befehl += ["--wirtschaft", str(wv)]
        p2 = subprocess.run(befehl, cwd=HIER, capture_output=True, text=True)
        if p2.returncode == 0:
            print(f"{ordner / 'kubatur.html'} geschrieben — dort ist die Bauhuelle "
                  f"keine Annahme mehr.")
            print("  Danach: python3 kennzahlen.py kubatur.json --pruefe")
            print("      und python3 residualwert.py kennzahlen.json --variante A "
                  "--kalkulation <datei> --pruefe kubatur.json")
        else:
            zeilen = [z for z in (p2.stderr or p2.stdout).strip().splitlines() if z.strip()]
            print(f"Oberflaeche nicht erzeugt: {zeilen[0] if zeilen else 'ohne Meldung'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
