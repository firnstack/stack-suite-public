#!/usr/bin/env python3
"""Annahmen — was die Auskunft nicht weiß, und wie sichtbar es bleibt.

Die Frage „Lohnt sich das?" vor dem Notartermin zu beantworten heißt, sie mit
unvollständigem Wissen zu beantworten. Der Rechtsfall steht nicht fest, bis das
Bauamt antwortet. Der Höhenbezugspunkt auch nicht. Die Größe der
Nutzungseinheiten kennt nur ein Nutzungsprogramm, das es noch nicht gibt. Die
Stellung des Baukörpers ist Entwurf. Und die Erlös- und Kostenkennwerte liegen
gar nicht vor.

Ein Werkzeug hat hier zwei Möglichkeiten, und beide sind in Reinform falsch:

* **Nichts annehmen.** Dann ist es ehrlich und nutzlos — vor dem Notartermin
  bekommt niemand eine Antwort.
* **Annehmen und schweigen.** Dann liefert es eine Zahl, die aussieht wie
  Wissen, und niemand kann sagen, worauf sie steht. Das ist der Normalfall am
  Markt.

Der dritte Weg: **annehmen, jede Annahme benennen, und die Abdeckung mitführen.**
Jeder Wert trägt seine Herkunft nach DR-0020, und eine Kopfzahl sagt, welcher
Anteil der Eingangsgrößen belegt ist und welcher auf Annahmen steht. Wer eine
Annahme durch einen Beleg ersetzt, sieht die Zahl steigen.

Das ist dieselbe Idee wie die Systemabdeckung (über welchen Teil des Gebäudes
reden wir?) und die Kalkulationstiefe (welcher Teil der Kosten ist unterlegt?),
eine Ebene höher: über welchen Teil der *Antwort* reden wir?

**Die Abdeckung ist ungewichtet.** Sie zählt Eingangsgrößen, nicht ihren
Einfluss. Ein fehlender Verkaufspreis wiegt darin genauso viel wie eine fehlende
Bauweise, obwohl er die Antwort umwirft und sie nicht. Eine Gewichtung wäre
selbst eine Annahme — deshalb steht daneben immer die Liste, welche Größen
offen sind, und die schwerwiegenden sind darin als `traegt_ergebnis` markiert.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import recht
from sitecontext import herkunft as HK

FORMAT = "firn-annahmen"
# Das Vokabular steht in sitecontext.herkunft und sonst nirgends (DR-0020).
# Bis zum 18.10.2026 fuehrte dieses Modul eine eigene Liste und eine eigene
# Rangtabelle; vier weitere Module taten dasselbe, eine davon in JavaScript.
# Die Namen bleiben hier stehen, damit die Aufrufer unveraendert lesen.
HERKUENFTE = list(HK.ZUSTAENDE)
RANG = HK.RANG
BELEGT = HK.BELEGT
# Belegt heisst nicht unersetzbar. Ein festgesetzter Wert steht so in einem
# Dokument — da ist nichts zu ersetzen. Ein abgeleiteter ist gerechnet oder
# genaehert, und gerade der laesst sich durch eine Auskunft ersetzen: eine
# GRZ, die aus den Nachbargebaeuden genaehert wurde, wird durch eine
# Bauvoranfrage zur Festsetzung.
OHNE_ERSATZ = HK.UEBERNOMMEN
# Kurzmarke je Zustand fuer die Konsolenausgabe. Stand bis zum 07.11.2026
# zweimal in diesem Modul, beide Male ohne `nutzer_gesetzt` (#161).
MARKE_KURZ = {"festgesetzt": "[x]", "amtlich": "[a]", "abgeleitet": "[+]",
              "nutzer_gesetzt": "[n]",
              "platzhalter": "[~]", "nicht_ableitbar": "[!]"}


class Annahme:
    """Ein benannter Eingangswert mit Herkunft, Begründung und Gewicht."""

    __slots__ = ("name", "wert", "herkunft", "begruendung", "quelle",
                 "traegt_ergebnis", "ersetzbar_durch", "betreiber_muss",
                 "stelle_zeigen")

    def __init__(self, name: str, wert, herkunft: str, begruendung: str = "",
                 quelle: str = "", traegt_ergebnis: bool = False,
                 ersetzbar_durch: str = "", betreiber_muss: str = "",
                 stelle_zeigen: bool = False):
        if herkunft not in HERKUENFTE:
            raise SystemExit(f"{name}: herkunft {herkunft!r} unbekannt — erlaubt: "
                             + ", ".join(HERKUENFTE))
        self.name = name
        self.wert = wert
        self.herkunft = herkunft
        self.begruendung = begruendung
        self.quelle = quelle
        # Traegt diese Groesse das Ergebnis? Ohne sie gibt es keine Antwort,
        # oder sie verschiebt sie um Groessenordnungen.
        self.traegt_ergebnis = traegt_ergebnis
        # Womit sich der Platzhalter ersetzen laesst — der eigentliche Nutzen
        # der Liste: sie ist eine Arbeitsanweisung, keine Fehlermeldung.
        #
        # Zwei verschiedene Adressaten, zwei Felder. `ersetzbar_durch` sagt,
        # was **der Anwender** beisteuern kann: ein Nutzungsprogramm, eine
        # Bauamtsauskunft, ein belegter Verkaufspreis. `betreiber_muss` sagt,
        # was **am Dienst** fehlt: ein Datensatz, der nachzuladen ist.
        #
        # Die Unterscheidung fiel am 26.09.2026 auf der oeffentlichen Fassung
        # auf. Dort stand bei jeder zweiten Zeile "holen.py --bauleitplaene"
        # oder "residualwert.py --vorlage" — Befehle, die ein Besucher weder
        # ausfuehren kann noch ausfuehren koennen soll. Schlimmer: sie schoben
        # ihm einen Mangel zu, der unserer ist.
        self.ersetzbar_durch = ersetzbar_durch
        self.betreiber_muss = betreiber_muss
        # Zeigt die Zeile die zuständige Stelle sichtbar (#198, Chat 01
        # 16.11.2026)? Eigenes Merkmal, nicht `traegt_ergebnis`: Die
        # Hochwasserzeile ist kein K.-o.-Kriterium, zeigt die Stelle bei Rot
        # und Gelb aber trotzdem (Skizze Regel 2).
        self.stelle_zeigen = stelle_zeigen

    @property
    def belegt(self) -> bool:
        return self.herkunft in BELEGT

    def als_dict(self) -> dict:
        d = {"name": self.name, "wert": self.wert, "herkunft": self.herkunft}
        for feld in ("begruendung", "quelle", "ersetzbar_durch", "betreiber_muss"):
            if getattr(self, feld):
                d[feld] = getattr(self, feld)
        if self.traegt_ergebnis:
            d["traegt_ergebnis"] = True
        if self.stelle_zeigen:
            d["stelle_zeigen"] = True
        return d


class Satz:
    """Alle Annahmen eines Laufs, in der Reihenfolge, in der sie entstehen."""

    def __init__(self):
        self._liste: list[Annahme] = []

    def setze(self, name: str, wert, herkunft: str, **rest) -> Annahme:
        # Ein festgesetzter Wert braucht keinen Ersetzungshinweis. "flurstueck
        # — festgesetzt — Adresse praezisieren" ist keine Arbeitsanweisung,
        # sondern eine Verunsicherung: da ist nichts zu ersetzen.
        #
        # Ausnahme, ausdrücklich je Aufruf (T5 und #198, 16.11.2026): Ein
        # amtlicher Befund, der nicht Grün ist, ist keine Verunsicherung, und
        # die Stelle, die über eine Ausnahme entscheidet (§ 78 Abs. 5 WHG,
        # Schutzgebietsverordnung, Untere Wasserbehörde), ist dann die
        # wichtigste Angabe der Zeile. Bis dahin fiel sie hier weg und kam nie
        # auf die Seite — bei Rot (ÜSG-Bauverbot) wie bei Gelb.
        bleibt = rest.pop("ersatz_bleibt", False)
        if herkunft in OHNE_ERSATZ and not bleibt:
            rest.pop("ersetzbar_durch", None)
        a = Annahme(name, wert, herkunft, **rest)
        self._liste = [x for x in self._liste if x.name != name] + [a]
        return a

    def uebernimm(self, vorgaben: dict) -> list[str]:
        """Vorgegebene Werte setzen sich durch — und melden, was sie ersetzen."""
        ersetzt = []
        for a in self._liste:
            if a.name in vorgaben:
                neu = vorgaben[a.name]
                ersetzt.append(f"{a.name}: {a.wert!r} [{a.herkunft}] -> "
                               f"{neu['wert']!r} [{neu['herkunft']}]")
                a.wert, a.herkunft = neu["wert"], neu["herkunft"]
                a.begruendung = neu.get("begruendung", a.begruendung)
                a.quelle = neu.get("quelle", a.quelle)
        return ersetzt

    def __iter__(self):
        return iter(self._liste)

    def __len__(self) -> int:
        return len(self._liste)

    def offen(self) -> list[Annahme]:
        return [a for a in self._liste if not a.belegt]

    def tragend_offen(self) -> list[Annahme]:
        return [a for a in self.offen() if a.traegt_ergebnis]

    def schwaechste(self) -> str:
        if not self._liste:
            return "nicht_ableitbar"
        return max((a.herkunft for a in self._liste), key=lambda h: RANG[h])

    def abdeckung(self) -> dict:
        gesamt = len(self._liste)
        belegt = sum(1 for a in self._liste if a.belegt)
        tragend = [a for a in self._liste if a.traegt_ergebnis]
        tragend_belegt = sum(1 for a in tragend if a.belegt)
        return {
            "eingangsgroessen": gesamt,
            "belegt": belegt,
            "anteil_belegt": round(belegt / gesamt, 4) if gesamt else 0.0,
            "tragende_groessen": len(tragend),
            "tragende_belegt": tragend_belegt,
            "anteil_tragende_belegt": round(tragend_belegt / len(tragend), 4)
                                      if tragend else 0.0,
            "schwaechste_herkunft": self.schwaechste(),
            "je_herkunft": {h: sum(1 for a in self._liste if a.herkunft == h)
                            for h in HERKUENFTE},
            "bedeutung": "Anteil der benannten Eingangsgrößen, die belegt sind. "
                         "Ungewichtet — ein fehlender Verkaufspreis zählt so viel wie "
                         "eine fehlende Bauweise. Maßgeblich ist deshalb die Liste der "
                         "offenen Größen, nicht die Zahl allein.",
        }

    def als_dict(self) -> dict:
        return {"format": FORMAT, "version": "0.1",
                "abdeckung": self.abdeckung(),
                "annahmen": [a.als_dict() for a in self._liste],
                "offen": [a.als_dict() for a in self.offen()],
                "tragend_offen": [a.name for a in self.tragend_offen()]}


def lade_vorgaben(pfad: Path | None) -> dict:
    """Vorgaben des Nutzers: was er weiß, ersetzt was das Werkzeug annimmt."""
    if pfad is None:
        return {}
    roh = recht._lade_datei(pfad)
    if roh.get("format") != FORMAT:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT!r}, "
                         f"gefunden {roh.get('format')!r}")
    raus = {}
    for name, e in (roh.get("annahmen") or {}).items():
        if not isinstance(e, dict) or "wert" not in e:
            raise SystemExit(f"{pfad.name}: {name}: erwartet {{wert, herkunft}}")
        # Ohne Angabe platzhalter (DR-0020 Nachtrag II Ziff. 6). Bis zum
        # 07.11.2026 war der Rueckfall `festgesetzt` — der staerkste Zustand
        # fuer eine Zeile, die nichts belegt (#160, F1).
        h = e.get("herkunft") or HK.PLATZHALTER
        if h not in HERKUENFTE:
            raise SystemExit(f"{pfad.name}: {name}: herkunft {h!r} unbekannt")
        # Vorgaben sind keine Plan-Datei und kein Register: festgesetzt und
        # amtlich vergibt hier niemand von Hand (Konkretisierung II Ziff. 3, 6).
        if h in (HK.FESTGESETZT, HK.AMTLICH):
            raise SystemExit(
                f"{pfad.name}: {name}: herkunft {h!r} ist in Vorgaben nicht eintragbar. "
                f"Eine Festsetzung gehört in die Plan-Datei; eine Auskunft des Bauamts "
                f"oder ein eigener belegter Wert ist 'nutzer_gesetzt' mit "
                + ", ".join(HK.PFLICHTFELDER_NUTZER_GESETZT) + " und quelle.")
        fehlt = HK.nutzer_gesetzt_vollstaendig(e)
        if fehlt:
            raise SystemExit(f"{pfad.name}: {name}: nutzer_gesetzt ohne {', '.join(fehlt)} "
                             f"ist ungültig (DR-0020 Nachtrag II Ziff. 6).")
        if h == "platzhalter":
            raise SystemExit(
                f"{pfad.name}: {name} traegt herkunft 'platzhalter'"
                + (" (ohne Angabe gilt platzhalter, DR-0020 Nachtrag II Ziff. 6)"
                   if not e.get("herkunft") else "")
                + ". Eine Vorgabe ersetzt eine Annahme durch etwas Belegtes — sonst ist "
                f"sie keine Vorgabe, sondern eine andere Annahme. Eine eigene belegte "
                f"Angabe ist 'nutzer_gesetzt' mit "
                + ", ".join(HK.PFLICHTFELDER_NUTZER_GESETZT) + " und quelle.")
        raus[name] = {**e, "herkunft": h}
    return raus


def bericht(satz: Satz) -> str:
    a = satz.abdeckung()
    z = ["Woran diese Auskunft haengt", "=" * 68,
         f"  {a['belegt']} von {a['eingangsgroessen']} Eingangsgroessen sind belegt "
         f"({a['anteil_belegt'] * 100:.0f} %)",
         f"  davon tragend: {a['tragende_belegt']} von {a['tragende_groessen']} "
         f"({a['anteil_tragende_belegt'] * 100:.0f} %)",
         f"  schwächste Herkunft: {a['schwaechste_herkunft']}", ""]
    for eintrag in satz:
        marke = MARKE_KURZ[eintrag.herkunft]
        schwer = " *" if eintrag.traegt_ergebnis else "  "
        z.append(f"  {marke}{schwer} {eintrag.name:<34} {str(eintrag.wert)[:26]}")
    offen = satz.tragend_offen()
    if offen:
        z += ["", "  Was die Antwort traegt und noch offen ist:"]
        for eintrag in offen:
            z.append(f"    - {eintrag.name}: "
                     f"{eintrag.ersetzbar_durch or eintrag.begruendung}")
            if eintrag.betreiber_muss:
                z.append(f"      Betrieb: {eintrag.betreiber_muss}")
    z += ["", "  * = traegt das Ergebnis. " + a["bedeutung"]]
    return "\n".join(z)


VORLAGE = """format: firn-annahmen
# Was Du weisst, ersetzt was das Werkzeug annimmt. Nur die Zeilen angeben, die
# Du belegen kannst — alles andere bleibt Annahme und wird als solche gefuehrt.
# herkunft: nutzer_gesetzt (Deine Angabe, mit urheber, datum, begruendung und
# quelle) | abgeleitet (gerechnet, Quelle genannt). Ohne herkunft: platzhalter.
# 'festgesetzt' gehoert in die Plan-Datei, 'amtlich' vergibt das Werkzeug —
# beide sind hier nicht eintragbar (DR-0020 Nachtrag IV, Konkretisierung II).
annahmen:
  rechtsfall:
    wert: "§ 34"
    herkunft: nutzer_gesetzt
    urheber: "Name"
    datum: "JJJJ-MM-TT"
    begruendung: "Auskunft des Bauamts"
    quelle: "Auskunft Bauamt vom TT.MM.JJJJ, Aktenzeichen"
  geschosse:
    wert: 3
    herkunft: nutzer_gesetzt
    urheber: "Name"
    datum: "JJJJ-MM-TT"
    begruendung: "Nutzungsprogramm"
    quelle: "Nutzungsprogramm vom TT.MM.JJJJ"
  nutzungseinheit_max_m2:
    wert: 400
    herkunft: nutzer_gesetzt
    urheber: "Name"
    datum: "JJJJ-MM-TT"
    begruendung: "Nutzungsprogramm — entscheidet zwischen GK4 und GK5"
    quelle: "Nutzungsprogramm vom TT.MM.JJJJ"
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("datei", nargs="?", help="machbarkeit.json — zeigt dessen Annahmen")
    p.add_argument("--vorlage", action="store_true",
                   help="Vorlage fuer eigene Vorgaben ausgeben und beenden")
    args = p.parse_args(argv)
    if args.vorlage or not args.datei:
        print(VORLAGE)
        return 0
    d = json.loads(Path(args.datei).read_text())
    a = d.get("annahmen") or d
    print(f"{a['abdeckung']['belegt']} von {a['abdeckung']['eingangsgroessen']} "
          f"Eingangsgroessen belegt "
          f"({a['abdeckung']['anteil_belegt'] * 100:.0f} %)")
    for eintrag in a["annahmen"]:
        marke = MARKE_KURZ[eintrag["herkunft"]]
        print(f"  {marke} {eintrag['name']:<34} {str(eintrag['wert'])[:30]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
