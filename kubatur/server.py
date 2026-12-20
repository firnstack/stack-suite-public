#!/usr/bin/env python3
"""Adressfeld statt Befehlszeile — ein kleiner Server auf dem eigenen Rechner.

Alles, was dieses Werkzeug kann, lag bisher hinter einem Befehl. Für die Arbeit
an einem Projekt ist das richtig; für die Frage am Anfang ist es eine Hürde, die
nichts mit der Sache zu tun hat. Ein Projektentwickler hat eine **Adresse**.

    python3 ~/…/stack-suite/kubatur/server.py --ordner ./auskuenfte --oeffnen

Von jedem Ordner aus aufrufbar: `--ordner` gilt relativ zum Arbeitsverzeichnis,
die Werkzeuge findet der Server bei sich selbst.

Drei Seiten, mehr braucht es nicht:

* **Start** — ein Adressfeld und die Liste dessen, was schon gerechnet wurde.
* **Lauf** — der Fortschritt Schritt für Schritt, danach die Auskunft.
* **Kubatur** — dieselbe 3D-Oberfläche wie immer, mit Wirtschaftlichkeit und
  Annahmen. Von dort geht die gestellte Bauhülle **zurück** an den Server, der
  neu rechnet: aus der Annahme wird eine Entscheidung, und die Abdeckung steigt.

**Zwei Betriebsarten, und der Unterschied ist sichtbar.**

Ohne Schalter läuft der Server *örtlich*: ein Ordner je Adresse, alle Läufe auf
der Startseite, nichts verfällt. Das ist für den eigenen Rechner richtig — der
Arbeitsordner ist dort ein Projektarchiv, und `auskuenfte/am-koenigsweg-8-koeln/`
ist ein Name, den man wiederfindet.

Mit `--oeffentlich` gilt das Gegenteil, weil dort mehrere Menschen denselben
Server benutzen:

* **Der Ordnername ist nicht mehr die Adresse.** Läufe bekommen eine zufällige
  Kennung. Eine Adresse steht danach noch in den Ergebnisdateien — sie muss
  dort stehen —, aber nicht mehr in einem Pfad, einem Link oder einem
  Protokolleintrag.
* **Jeder Besucher sieht nur seine eigenen Läufe.** Eine Sitzungskennung im
  Cookie trennt sie; wer eine fremde Kennung rät, bekommt 404 und keine
  Auskunft darüber, ob es sie gibt.
* **Nichts bleibt liegen.** `--verfall` löscht Sitzungen samt Ordner nach der
  angegebenen Zeit. Das ist keine Aufräumhilfe, sondern die Auflage: was ein
  öffentlicher Dienst nicht behält, kann er auch nicht verlieren.

Beides bindet nur auf `127.0.0.1`. Für den öffentlichen Betrieb gehört ein
Reverse Proxy mit TLS davor; dieser Server terminiert keine Verschlüsselung und
prüft keine Anmeldung.

Nur Standardbibliothek.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import queue
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
import urllib.parse
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import annahmen as A
import ausgang as AG
import beispielrechnung as BR
import bestand_export as BX
import ansicht as AN
import lagechips as LC
import karte as KA
import kurztexte as KT
import luftbild as LB
import stil as ST
import entscheide
import vorfuehrung as VF
import fuehrung as FU
import einfuehrung as EF
from sitecontext import bauleitplan as BP
from sitecontext import herkunft as HK
from sitecontext import adresse as AD
from sitecontext import umgebungslaerm as UL
import fassung as FA
import kontakt as KO
import kennwerte as KW
import rechtstexte as RT
import rahmen as RA
import geraet as GE
import machbarkeit as M

HIER = Path(__file__).resolve().parent
LAEUFE: dict[str, dict] = {}
SPERRE = threading.Lock()

# Ein Lauf parst LoD2-Kacheln von 5-8 MB; beim ersten Mal in einer Gegend
# dauert das Minuten. Ein Faden je Anfrage heisst deshalb nicht "zehn Besucher
# warten etwas laenger", sondern "zehn Besucher legen die Maschine lahm" —
# Arbeitsspeicher und Platte teilen sich die Faeden, und niemand wird fertig.
# Also feste Arbeiter und eine Schlange davor, mit angezeigtem Platz.
AUFTRAEGE: "queue.Queue[tuple]" = queue.Queue()
ZAEHLER = 0
# Betriebsart, einmal beim Start gesetzt. Die Seitenbausteine sind Funktionen
# ohne Griff-Bezug — sie brauchen die Auskunft, und ein Argument durch sechs
# Aufrufstellen zu reichen waere mehr Schaden als Nutzen.
OEFFENTLICH = False


class Ueberlastet(Exception):
    """Die Schlange ist voll. Eine ehrliche Absage ist besser als eine Aufnahme,
    die niemand mehr abarbeitet."""


SITZUNGSKEKS = "firn_sitzung"
SITZUNGSFORM = re.compile(r"[0-9a-f]{32}")
ORDNERFORM = re.compile(r"s-[0-9a-f]{32}")
# Öffentliche Laufkennung: `kennung(..., oeffentlich=True)` = token_hex(8).
LAUFFORM = re.compile(r"[0-9a-f]{16}")
# Marken gelöschter Sitzungen (#196): neben den s-Ordnern, beginnt nicht mit
# "s-", der Verfall fasst den Ordner also nie an; die Marken räumt der Wächter.
GELOESCHT = "_geloescht"
# Wie weit die Dateizeit einer Marke hinter time.time() liegen darf (_geloescht_seit).
MARKE_UHR_SPANNE_S = 0.05
# Anlagezeit je Lauf (Review 30.11.2026, Fund 4): leere Datei
# `<sitzung>/.angelegt/<lauf>`, ihre Änderungszeit ist die Anlage. Beginnt
# nicht mit Laufkennung oder „s-“, kein Lauf und keine Sitzung wird sie je
# für einen Ordner halten; sie liegt nicht im Laufordner und kommt deshalb in
# kein Paket und keine Ausgabe.
ANGELEGT = ".angelegt"

# Content-Security-Policy jeder HTML-Antwort (Block 111). Nur der eigene
# Ursprung; data: für das Symbol im Tab, blob: für Downloads aus der Seite
# und die Worker von deck.gl.
CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "font-src 'self'; connect-src 'self'; worker-src 'self' blob:; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; "
       "frame-ancestors 'none'")


def kennung(adresse: str, oeffentlich: bool = False) -> str:
    """Ein Ordnername für einen Lauf.

    Örtlich ist die Adresse der beste Name, den es gibt: der Arbeitsordner ist
    ein Archiv, und man sucht darin nach Adressen. Öffentlich ist sie der
    schlechteste — ein Ordnername wandert in die URL, in die Verweise zwischen
    den Seiten und in jedes Protokoll, das jemand mitschreibt. Dann ist der
    einzig richtige Name einer, der nichts verrät.
    """
    if oeffentlich:
        return secrets.token_hex(8)
    roh = adresse.lower()
    for alt, neu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        roh = roh.replace(alt, neu)
    roh = re.sub(r"[^a-z0-9]+", "-", roh).strip("-")[:60]
    return roh or "auskunft"


def fehlerspur(oeffentlich: bool | None = None) -> str:
    """Was von einer unerwarteten Ausnahme ins Dienstprotokoll darf.

    **Nicht die Meldung.** Die Adressfehler tragen die Eingabe im Text —
    Strasse, Hausnummer, Gemeinde, an einer Stelle sogar Koordinaten
    (site-context/sitecontext/adresse.py, Zeilen 292 und 482). Was hier mit
    `print` hinausgeht, landet ueber systemd im journald und damit auf der
    Platte; DR-0027 Auflage 2 verbietet dort Adressen,
    Flurstueckskennzeichen und Koordinaten.

    Der aeltere Kommentar an der Aufrufstelle wog ab, der Grund gehoere ins
    Protokoll und nicht auf die Seite, "er kann einen Dateipfad und damit
    eine Adresse enthalten" — richtig erkannt, aber gegen den Beschluss
    gehalten wurde es nicht.

    Typ und Ort genuegen zur Fehlersuche: `AdressFehler in adresse.py:482`
    sagt, wo nachzusehen ist. Die Meldung selbst geht nicht verloren — der
    gescheiterte Lauf traegt sie in seinem Zustand und zeigt sie dem
    Nutzer, dem sie gehoert.

    Oertlich (ohne `--oeffentlich`) bleibt die volle Zeile stehen: dort ist
    der Arbeitsordner ein Archiv und die Adresse die eigene.
    """
    art, _, spur = sys.exc_info()
    if art is None:
        return "ohne Ausnahme"
    verschweigen = OEFFENTLICH if oeffentlich is None else oeffentlich
    rahmen = traceback.extract_tb(spur)
    ort = (f"{Path(rahmen[-1].filename).name}:{rahmen[-1].lineno}"
           if rahmen else "ohne Spur")
    if verschweigen:
        return f"{art.__name__} in {ort}"
    letzte = traceback.format_exc().strip().splitlines()[-1]
    return f"{art.__name__} in {ort} — {letzte}"


def sitzung_neu() -> str:
    return secrets.token_hex(16)


def sitzung_aus_keksen(kopf: str | None) -> str | None:
    """Die Sitzungskennung aus dem Cookie-Kopf — oder nichts.

    Absichtlich ohne `http.cookies`: hier wird ein einziger Wert gesucht, der
    einer festen Form genügen muss. Was der Form nicht genügt, ist keine
    Sitzung — nicht eine, die man zurechtbiegt.
    """
    for teil in (kopf or "").split(";"):
        name, _, wert = teil.strip().partition("=")
        if name == SITZUNGSKEKS and SITZUNGSFORM.fullmatch(wert.strip()):
            return wert.strip()
    return None


def _anlage_merken(ordner: Path) -> None:
    """Die Anlage eines Laufordners festhalten, einmal (Review Fund 4).

    Nur in Sitzungsordnern; örtlich gibt es keinen Verfall. Ein zweiter Aufruf
    für denselben Lauf (Stufe 2 nach „Los“) ändert die Zeit nicht.
    """
    sitzung = Path(ordner).parent
    if not ORDNERFORM.fullmatch(sitzung.name):
        return
    (sitzung / ANGELEGT).mkdir(exist_ok=True)
    marke = sitzung / ANGELEGT / Path(ordner).name
    if not marke.exists():
        marke.touch()


def _eigene_zeiten(ordner: Path) -> list[float]:
    """Änderungszeiten, die dem Ordner allein gehören (ohne geteilte Kacheln)."""
    eigen = []
    for p in [ordner, *ordner.rglob("*")]:
        try:
            st = p.lstat()
        except OSError:
            continue
        if p.is_dir() or st.st_nlink == 1:
            eigen.append(st.st_mtime)
    return eigen


def verfallen(wurzel: Path, stunden: float) -> list[str]:
    """Läufe löschen, die vor mehr als `stunden` angelegt wurden; leere Sitzungen mit.

    Gelöscht wird nur, was wie ein Sitzungsordner heißt. Ein Server, der auf
    einen falschen Ordner gezeigt wird, soll dort nichts anrichten — die
    Auflage heißt „nichts zurückbehalten", nicht „alles löschen".

    **Je Lauf ab Anlage** (Review 30.11.2026, Fund 4): Bis zum 11.12.2026 galt
    die jüngste Änderung im ganzen Sitzungsordner. Ein alter Lauf lebte dann,
    solange in derselben Sitzung ein neuerer entstand — mit einem zweiten Lauf
    in Stunde 23,9 bis fast Stunde 48. Die Rechtstexte sagen 24 Stunden.
    Jetzt zählt für jeden Lauf seine Anlage (`.angelegt/<lauf>`). Ein Lauf ohne
    Anlagezeit (vor dieser Regel angelegt) zählt ab seiner ältesten eigenen
    Änderung — nie jünger, als er ist.

    Gezählt wird nur, was dem Lauf allein gehört. Die Gelände- und
    Gebäudekacheln sind harte Verweise auf den Gebietscache (kachelcache.py),
    und der Cache setzt bei jedem Treffer die Zeit der Kachel neu — ein harter
    Verweis teilt seine Zeit mit allen anderen (Fund 15.11.2026). Dateien mit
    mehr als einem Verweis zählen deshalb nicht.

    Zurück: die Namen der ganz gelöschten Sitzungen. Eine Sitzung fällt, wenn
    kein Lauf in ihr bleibt und ihr Übriges ebenfalls älter ist.
    """
    grenze = time.time() - stunden * 3600
    weg = []
    for ordner in wurzel.glob("s-*"):
        if not ordner.is_dir() or not ORDNERFORM.fullmatch(ordner.name):
            continue
        anlagen = ordner / ANGELEGT
        # Jeder Unterordner außer den Anlagezeiten ist ein Lauf — auch die
        # Vorführung („vorfuehrung-musterweg“), die keine Zufallskennung trägt.
        laeufe = [p for p in ordner.iterdir() if p.is_dir() and p.name != ANGELEGT]
        gefallen = 0
        for lauf in laeufe:
            marke = anlagen / lauf.name
            try:
                anlage = marke.stat().st_mtime
            except OSError:
                anlage = min(_eigene_zeiten(lauf), default=0.0)
            if anlage < grenze:
                shutil.rmtree(lauf, ignore_errors=True)
                marke.unlink(missing_ok=True)
                gefallen += 1
        bleiben = [p for p in ordner.iterdir() if p.is_dir() and p.name != ANGELEGT]
        rest = [p.lstat().st_mtime for p in ordner.iterdir() if not p.is_dir()]
        # Eine Sitzung ohne jeden Lauf (eben angelegt, der Lauf kommt gleich)
        # fällt erst, wenn auch ihr Ordner alt ist; das Löschen der Läufe eben
        # hat seine Zeit neu gesetzt und zählt deshalb nicht.
        if not bleiben and max(rest, default=0.0) < grenze \
                and (gefallen or ordner.stat().st_mtime < grenze):
            shutil.rmtree(ordner, ignore_errors=True)
            weg.append(ordner.name)
    return weg


def laeufe_ohne_ordner_entfernen() -> int:
    """Einträge aus LAEUFE nehmen, deren Ordner nicht mehr besteht (#196, 196.0).

    LAEUFE hält je Lauf die Adresse und das Ergebnis im Arbeitsspeicher. Der
    Verfall löschte bis zum 15.11.2026 nur die Ordner; die Einträge blieben
    bis zum Neustart des Dienstes — länger als die 24 Stunden, die die
    Rechtstexte zusagen (Fund Chat 08, 15.11.2026). Der Verfallswächter ruft
    dies nach jedem Durchgang; damit verfällt der Speicher mit dem Ordner,
    und ein Ordner, der von außen gelöscht wird, ist spätestens beim nächsten
    Durchgang auch im Speicher weg.

    Wartende und laufende Einträge bleiben: Ihr Arbeitsfaden räumt sie selbst
    ab, wenn er den Ordner nicht mehr findet (`_abarbeiten`). Der Schlüssel
    ist der aufgelöste Ordnerpfad (`_schluessel`), daran wird geprüft.
    Zurück kommt nur die Zahl — der Schlüssel trägt die Laufkennung.
    """
    with SPERRE:
        weg = [sch for sch, lauf in LAEUFE.items()
               if lauf.get("zustand") not in ("wartet", "laeuft")
               and not Path(sch).is_dir()]
        for sch in weg:
            del LAEUFE[sch]
    return len(weg)


# ------------------------------------------------- Löschen auf Wunsch (#196) ---
# Die Rechtstexte sagen: Wer vor Ablauf der 24 Stunden löschen möchte, meldet
# sich mit der Laufkennung (Datenschutzerklärung „Ihre Rechte“, B 7). Bis zum
# 15.11.2026 gab es dafür keinen Befehl, nur `rm` von Hand. Der Befehl läuft
# am Server als Dienstnutzer (org/infra/machbarkeit/loeschen.sh) und löscht
# die ganze Sitzung, nicht nur den einen Lauf: Die Sitzung ist die Einheit, die
# der Nutzer kennt (sein Browser), und sie kann weitere Läufe tragen.

def _marke(sitzung: Path) -> Path:
    """Die Marke einer gelöschten Sitzung: ihr Hash, nicht ihr Name.

    Der Name ist die Sitzungskennung aus dem Keks; nach dem Löschen soll auch
    sie nicht mehr auf der Platte stehen. Der Hash genügt zum Wiedererkennen.
    """
    return sitzung.parent / GELOESCHT / hashlib.sha256(sitzung.name.encode()).hexdigest()


def loesche_lauf(wurzel: Path, k: str) -> int:
    """Die Sitzung zu einer Laufkennung samt Ordner löschen. Zurück: wie viele.

    Vor dem Löschen kommt die Marke: Läuft der Lauf noch, legt die Kette
    Ordner neu an (machbarkeit.rechne, Unterschritte). Der Arbeitsfaden
    sieht die Marke am Ende und räumt weg, was er neu geschrieben hat
    (`_geloescht_seit`). Gelöscht wird nur, was wie ein Sitzungsordner heißt.
    """
    if not LAUFFORM.fullmatch(k or ""):
        raise ValueError("keine Laufkennung (16 Zeichen 0-9, a-f)")
    treffer = [s for s in sorted(wurzel.glob("s-*"))
               if s.is_dir() and ORDNERFORM.fullmatch(s.name) and (s / k).is_dir()]
    for s in treffer:
        marke = _marke(s)
        marke.parent.mkdir(exist_ok=True)
        marke.touch()
        shutil.rmtree(s)
    if any(s.exists() for s in treffer):
        raise OSError("Sitzungsordner besteht nach dem Löschen noch")
    return len(treffer)


def loesche_alle(wurzel: Path) -> int:
    """Alle Sitzungen löschen (Löschmodus von abschalten.sh). Zurück: wie viele übrig.

    Nur bei angehaltenem Dienst: Es gibt dann keinen Arbeitsfaden, der neu
    schreiben könnte, und keine Marke ist nötig. Übrig muss 0 sein.
    """
    for s in wurzel.glob("s-*"):
        if s.is_dir() and ORDNERFORM.fullmatch(s.name):
            shutil.rmtree(s, ignore_errors=True)
    return sum(1 for s in wurzel.glob("s-*") if s.is_dir() and ORDNERFORM.fullmatch(s.name))


def _geloescht_seit(ordner: Path, beginn: float) -> bool:
    """Wurde die Sitzung dieses Laufs gelöscht, nachdem er begonnen hat?

    Ein Lauf, der in derselben Sitzung (derselbe Keks) erst nach dem Löschen
    beginnt, ist ein neuer Lauf und bleibt.
    """
    sitzung = Path(ordner).parent
    if not ORDNERFORM.fullmatch(sitzung.name):
        return False                                # örtlich: keine Sitzungen
    # Linux stempelt Dateizeiten mit der groben Kernuhr, bis zu einem Takt
    # (4–10 ms) hinter time.time(). Eine Marke, die im selben Takt wie
    # `beginn` gesetzt wird, sah dort älter aus als der Lauf, und der
    # neu geschriebene Ordner samt Adresse blieb liegen. Gefunden vom ersten
    # Prüflauf auf Linux (Block 113, Cloud-Container 11.12.2026); der Dienst läuft auf Ubuntu.
    # Die Spanne geht in die sichere Richtung: im Zweifel wird gelöscht.
    try:
        return _marke(sitzung).stat().st_mtime >= beginn - MARKE_UHR_SPANNE_S
    except OSError:
        return False


def marken_aufraeumen(wurzel: Path, stunden: float) -> int:
    """Marken älter als `stunden` löschen; ein Lauf dauert höchstens Minuten."""
    grenze = time.time() - stunden * 3600
    n = 0
    for m in (wurzel / GELOESCHT).glob("*"):
        try:
            if m.is_file() and m.stat().st_mtime < grenze:
                m.unlink()
                n += 1
        except OSError:
            pass
    return n


def sicher(name: str) -> str:
    """Kein Pfad, keine Punkte, kein Ausbruch aus dem Arbeitsordner."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,79}", name or ""):
        raise ValueError("unzulaessige Kennung")
    return name


# ------------------------------------------------------------------- Lauf ---

def adressen_lesen(eingabe: str) -> list[str]:
    """Mehrere Adressen in einem Feld — durch Semikolon getrennt.

    Ein Baugrundstueck ist oft mehrere Flurstuecke ("Musterweg 8, 10").
    Ein zweites Eingabefeld waere eine Bedienfrage mehr; ein Semikolon ist
    keine. Die erste Adresse benennt den Lauf, alle zusammen bilden das
    Grundstueck.
    """
    return [t.strip() for t in eingabe.split(";") if t.strip()]


def _schluessel(wurzel: Path, k: str) -> str:
    """Der Schluessel im Laufverzeichnis ist der Ordner, nicht die Kennung.

    Sonst teilen sich zwei Sitzungen einen Eintrag, sobald sie dieselbe
    Kennung tragen — oertlich ist das der Normalfall, weil die Kennung die
    Adresse ist.
    """
    return str((wurzel / k).resolve())


def platz(sch: str) -> int:
    """Der wievielte in der Schlange? 0 heisst: laeuft schon oder ist fertig.

    Gezaehlt wird ueber die laufende Nummer, nicht ueber die Queue selbst —
    eine Queue sagt ihre Laenge, aber nicht, wo darin jemand steht.
    """
    with SPERRE:
        eigen = LAEUFE.get(sch)
        if not eigen or eigen.get("zustand") != "wartet":
            return 0
        return 1 + sum(1 for x in LAEUFE.values()
                       if x.get("zustand") == "wartet"
                       and x.get("nummer", 0) < eigen.get("nummer", 0))


def starte(wurzel: Path, adresse: str, kalkulation: Path | None,
           oeffentlich: bool = False, grenze: int = 0,
           cache: Path | None = None, zeitgrenze: float | None = None,
           stufe: str = "adresse") -> str:
    """Einen Lauf anstoßen. U2.1: zuerst nur Stufe „adresse“ (Adresse und
    Flurstück auflösen); die Seite zeigt dann „Das rechnen wir jetzt“, und
    erst „Los“ (`starte_rechnung`) rechnet — mit genau dieser Datei."""
    global ZAEHLER
    teile = adressen_lesen(adresse)
    adresse, dazu = teile[0], teile[1:]
    k = kennung(" und ".join(teile) if dazu else adresse, oeffentlich)
    sch = _schluessel(wurzel, k)
    with SPERRE:
        if LAEUFE.get(sch, {}).get("zustand") in ("wartet", "laeuft"):
            return k
        if grenze:
            offen = sum(1 for x in LAEUFE.values() if x.get("zustand") == "wartet")
            if offen >= grenze:
                # Wortlaut aus den Rechtstexten (D); 2 Minuten = Retry-After.
                raise Ueberlastet(KT.AUSGELASTET.format(n=2))
        ZAEHLER += 1
        LAEUFE[sch] = {"zustand": "wartet", "nummer": ZAEHLER,
                       "adresse": " + ".join(teile) if dazu else adresse,
                       "schritte": [],
                       "begonnen": datetime.now().strftime("%H:%M:%S"), "fehler": None}
    ordner = wurzel / k
    ordner.mkdir(parents=True, exist_ok=True)
    _anlage_merken(ordner)
    AUFTRAEGE.put((sch, k, ordner, adresse, dazu, kalkulation, cache, zeitgrenze, stufe))
    return k


def zusammenfassung_bereit(ordner: Path) -> bool:
    """Stufe 1 fertig, Stufe 2 noch nicht: Flurstück aufgelöst, noch kein Ergebnis."""
    return (ordner / "grundstueck.geojson").exists() and not (ordner / "machbarkeit.json").exists()


def stellung_aus_vorhaben(roh: bytes) -> str:
    """Die Wahl des Projektassistenten als Sprungmarke der Auskunft.

    „erweitern“ wird zu „#erweitern“; alles andere, auch ein fehlendes Feld,
    ist die Voreinstellung Neubau (Gründer 19.12.2026). Die Wahl wird nirgends
    gespeichert: sie ist nur die Stellung des Schalters, gerechnet wird für
    beide dasselbe.
    """
    try:
        w = (urllib.parse.parse_qs(roh.decode("utf-8")).get("vorhaben") or [""])[0]
    except UnicodeDecodeError:
        return "#neubau"
    return "#erweitern" if w == "erweitern" else "#neubau"


def starte_rechnung(wurzel: Path, k: str, kalkulation: Path | None,
                    grenze: int = 0, cache: Path | None = None,
                    zeitgrenze: float | None = None) -> str:
    """„Los“ (U2.1): der ganze Lauf mit dem Flurstück aus Stufe 1.

    Die Adresse kommt aus der Datei selbst (`adresse.eingabe`), nicht aus dem
    Speicher: Der Lauf gilt nur mit Ordner (196.0), und nach einem Neustart
    des Dienstes ist `LAEUFE` leer.
    """
    global ZAEHLER
    ordner = wurzel / k
    gd = json.loads((ordner / "grundstueck.geojson").read_text(encoding="utf-8"))
    adresse = (gd.get("adresse") or {}).get("eingabe") or (gd.get("flurstueck") or {}).get("kennung") or ""
    sch = _schluessel(wurzel, k)
    with SPERRE:
        if LAEUFE.get(sch, {}).get("zustand") in ("wartet", "laeuft"):
            return k
        if grenze:
            offen = sum(1 for x in LAEUFE.values() if x.get("zustand") == "wartet")
            if offen >= grenze:
                raise Ueberlastet(KT.AUSGELASTET.format(n=2))
        ZAEHLER += 1
        LAEUFE[sch] = {"zustand": "wartet", "nummer": ZAEHLER, "adresse": adresse,
                       "schritte": [], "fehler": None,
                       "begonnen": datetime.now().strftime("%H:%M:%S")}
    AUFTRAEGE.put((sch, k, ordner, adresse, [], kalkulation, cache, zeitgrenze, "rechnen"))
    return k


def starte_vorfuehrung(wurzel: Path) -> str:
    """Der Vorfuehrlauf: der erfundene Musterweg statt einer Adresse.

    Der Ordner wird mit dem Demo-Datensatz belegt (vorfuehrung.py); danach
    laeuft dieselbe Schlange wie fuer jede Adresse. Ein zweiter Klick
    beginnt wieder beim Datensatz.
    """
    global ZAEHLER
    k = VF.KENNUNG
    sch = _schluessel(wurzel, k)
    with SPERRE:
        if LAEUFE.get(sch, {}).get("zustand") in ("wartet", "laeuft"):
            return k
        ZAEHLER += 1
        LAEUFE[sch] = {"zustand": "wartet", "nummer": ZAEHLER, "adresse": VF.ADRESSE,
                       "schritte": [], "fehler": None,
                       "begonnen": datetime.now().strftime("%H:%M:%S")}
    ordner = VF.lege_an(wurzel / k)
    _anlage_merken(ordner)
    AUFTRAEGE.put((sch, k, ordner, VF.ADRESSE, [], None, None, None, "rechnen"))
    return k


def _abarbeiten(sch, k, ordner, adresse, dazu, kalkulation, cache, zeitgrenze,
                stufe: str = "rechnen") -> None:
    with SPERRE:
        if sch not in LAEUFE:
            return                                  # Sitzung verfallen, Auftrag hinfaellig
        if not Path(ordner).is_dir():               # Ordner gelöscht, solange er wartete
            del LAEUFE[sch]
            return
        beginn = time.time()
        LAEUFE[sch].update(zustand="laeuft",
                           begonnen=datetime.now().strftime("%H:%M:%S"))
    try:
        # U2.1: Stufe „adresse“ löst nur auf; Stufe „rechnen“ nimmt das
        # Flurstück aus Stufe 1 (dieselbe Datei, die die Zusammenfassung zeigte).
        grund = ordner / "grundstueck.geojson"
        if stufe == "rechnen" and grund.exists() and not VF.ist_vorfuehrung(ordner):
            e = M.rechne(adresse, ordner, {}, grund, False, kalkulation, None,
                         leise=True, cache=cache, zeitgrenze=zeitgrenze)
        else:
            e = M.rechne(adresse, ordner, {}, None, False, kalkulation, None,
                         leise=True, dazu=dazu, cache=cache, zeitgrenze=zeitgrenze,
                         bis_adresse=(stufe == "adresse"))
        if e.get("stufe") == "adresse":
            with SPERRE:
                if sch in LAEUFE:
                    LAEUFE[sch].update(zustand="bereit", schritte=e["schritte"])
            return
        (ordner / "machbarkeit.json").write_text(
            json.dumps(e, ensure_ascii=False, indent=1))
        (ordner / "machbarkeit.html").write_text(
            M.seite(e, oeffentlich=OEFFENTLICH))
        _oberflaeche(ordner, k)
        with SPERRE:
            if sch in LAEUFE:
                LAEUFE[sch].update(zustand="fertig", schritte=e["schritte"], ergebnis=e)
    except BaseException as fehler:                 # SystemExit zaehlt mit
        # Review 30.11.2026, Fund 3: `fehler` steht auf der Seite „gescheitert“.
        # Eine Ausnahme mit Dateinamen trägt den Sitzungsordner; also durch
        # die Ausgangsschranke (ausgang.py).
        text = AG.oeffentlich(str(fehler).strip()
                              or traceback.format_exc().splitlines()[-1])
        if isinstance(fehler, KeyError):
            text = (f"Im Ergebnis fehlt das Feld {fehler}. Das ist ein Fehler im "
                    f"Werkzeug, nicht an der Adresse — bitte melden.")
        with SPERRE:
            if sch in LAEUFE and not Path(ordner).is_dir():
                del LAEUFE[sch]                     # Ordner weg: nichts mehr zu melden
            elif sch in LAEUFE:
                LAEUFE[sch].update(zustand="gescheitert", fehler=text)
    # Während des Laufs gelöscht (#196, 196.2)? Dann hat die Kette den Ordner
    # womöglich neu angelegt und ein Ergebnis mit Adresse hineingeschrieben.
    # Weg damit, und mit ihm der Eintrag. Die Sitzung selbst nur, wenn leer:
    # ein neuer Lauf in derselben Sitzung nach dem Löschen bleibt.
    if _geloescht_seit(ordner, beginn):
        shutil.rmtree(ordner, ignore_errors=True)
        try:
            Path(ordner).parent.rmdir()
        except OSError:
            pass
        with SPERRE:
            LAEUFE.pop(sch, None)


def arbeiter_starten(anzahl: int) -> None:
    """Feste Arbeiter, die aus der Schlange nehmen — nicht ein Faden je Anfrage."""
    def runde():
        while True:
            auftrag = AUFTRAEGE.get()
            try:
                _abarbeiten(*auftrag)
            except BaseException:
                # Ein Arbeiter, der an einem Auftrag stirbt, nimmt alle
                # folgenden mit. Das ist kein Fehler, den man dem naechsten
                # Besucher zumuten darf.
                print("  Arbeiter: " + fehlerspur())
            finally:
                AUFTRAEGE.task_done()
    for _ in range(max(1, anzahl)):
        threading.Thread(target=runde, daemon=True).start()


def _oberflaeche(ordner: Path, k: str) -> None:
    """Die 3D-Seite erzeugen — mit Rueckweg an diesen Server."""
    befehl = [sys.executable, str(HIER / "oberflaeche.py"),
              "--kontext", str(ordner / "kontext.json"),
              "--recht", str(ordner / "planungsrecht.yaml"),
              "--studie", str(ordner / "kubatur.json"),
              "--annahmen", str(ordner / "machbarkeit.json"),
              "--zurueck", f"/uebernehmen/{k}",
              "--modell", f"/modell/{k}",
              "--kennwerte-weg", f"/kennwerte/{k}",
              "--output", str(ordner / "kubatur.html")]
    # Ueber den Server wird die Bibliothek unter /deck.gl.min.js ausgeliefert —
    # keine 1,6-MB-Kopie in jeden Auskunftsordner, und kein relativer Pfad, der
    # unter /kubatur/<lauf> woandershin zeigt. Fehlt sie, bleibt es bei "auto"
    # und damit beim CDN.
    if (HIER / "vendor" / "deck.gl.min.js").exists():
        befehl += ["--deckgl", "/deck.gl.min.js"]
    if Griff.luftbild:
        befehl += ["--luftbild", f"/luftbild/{k}"]
    wv = ordner / "wirtschaft-vorschau.json"
    if wv.exists():
        befehl += ["--wirtschaft", str(wv)]
    # Review 30.11.2026, Fund 1: Die Seite trug den absoluten Pfad der
    # Planungsrecht-Datei, und darin steht der Wert des Sitzungskekses
    # (s-<kennung>). Öffentlich steht in der Seite nur der Dateiname.
    if OEFFENTLICH:
        befehl += ["--nur-dateinamen"]
    subprocess.run(befehl, cwd=HIER, capture_output=True, text=True)


# ----------------------------------------------------------------- Seiten ---

KOPF = """<!doctype html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{titel}</title>__FAVICON__<style>
__TOKENS__
*{{box-sizing:border-box}}
body{{margin:0;background:var(--grund);color:var(--text);padding:0 0 4.5rem;
font:15px/1.55 var(--font);font-variant-numeric:tabular-nums}}
.blatt{{width:100%;max-width:1120px;margin:0 auto;padding:40px 40px 48px;box-sizing:border-box}}
@media (max-width:600px){{.blatt{{padding:24px 16px 32px}}}}
.eyebrow{{display:block;font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;
color:var(--accent-hover);margin:0 0 .6rem}}
h1{{font-size:clamp(28px,4vw,40px);line-height:1.1;margin:0 0 .5rem;letter-spacing:-.03em;font-weight:700}}
h2{{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--leise);
margin:2rem 0 .7rem}}
.u{{color:var(--leise);margin:0 0 1.6rem}}
form{{display:flex;gap:.6rem;flex-wrap:wrap;margin:1.4rem 0}}
input[type=text],input[type=email],textarea,select{{flex:1 1 22rem;min-height:48px;padding:.7rem 1.1rem;
font:inherit;font-size:16px;border-radius:var(--radius-dicht);border:1px solid var(--rand-bedien);
background:var(--bg);color:inherit}}
input[type=text]{{border-radius:var(--radius-pill);padding:0 1.3rem}}
button{{min-height:44px;padding:0 1.4rem;font:inherit;font-weight:600;border-radius:var(--radius-pill);
border:1px solid var(--akzent);background:var(--akzent);color:var(--bg);cursor:pointer}}
button:hover{{background:var(--accent-hover);border-color:var(--accent-hover)}}
button.leise{{background:transparent;color:var(--text);border-color:var(--rand-bedien);font-weight:500}}
a{{text-underline-offset:2px}}
:focus-visible{{outline:2px solid var(--accent);outline-offset:2px}}
ul{{list-style:none;padding:0;margin:0}}
li{{padding:.55rem 0;border-bottom:1px solid var(--linie);display:flex;gap:.6rem;
align-items:baseline;flex-wrap:wrap}}
a{{color:inherit}}
.pille{{font-size:.74rem;padding:.1rem .45rem;border-radius:.8rem;border:1px solid currentColor;
white-space:nowrap}}
.gut{{color:var(--gut)}} .offen{{color:var(--offen)}} .fehlt{{color:var(--fehlt)}}
.karte{{background:var(--bg);border:1px solid var(--linie);border-radius:12px;
padding:20px 24px;margin:.8rem 0}}
.gross{{font:600 clamp(30px,4vw,40px)/1.1 var(--font-mono);letter-spacing:-.02em;font-variant-numeric:tabular-nums}}
code{{font:13px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace}}
.fuss{{margin-top:2.5rem;padding-top:1rem;border-top:1px solid var(--linie);
color:var(--leise);font-size:.86rem}}
.zurueck{{margin:2.5rem 0 0;font-size:14px}}
table{{border-collapse:collapse;font-variant-numeric:tabular-nums}}
.blatt table{{width:100%;margin:.2rem 0 1rem}}
.blatt th,.blatt td{{padding:.55rem .7rem .55rem 0;border-bottom:1px solid var(--linie);text-align:left;vertical-align:top}}
.blatt thead th{{font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--leise)}}
.mangel{{border:1px solid var(--fehlt);border-radius:.4rem;padding:.7rem 1rem;
margin:0 0 1.2rem;color:var(--fehlt)}}
.mangel ul{{margin:.4rem 0 0}} .mangel li{{border:0;padding:.15rem 0;display:list-item}}
ul.klar li{{display:list-item;border:0;padding:.3rem 0 .3rem 1.1rem;
position:relative}}
ul.klar li::before{{content:"—";position:absolute;left:0;color:var(--leise)}}
</style></head><body><div class="blatt">"""
# Farben, Schrift und Marke aus stil.py, der einen Quelle (Stufe 1, D1).
KOPF = (KOPF.replace("__TOKENS__", ST.css().replace("{", "{{").replace("}", "}}"))
        .replace("__FAVICON__", ST.kopfzeilen()))
KOPF = KOPF.replace(
    "</style>", (KW.STIL + BR.STIL).replace("{", "{{").replace("}", "}}") + "</style>")
# Der Fuss ist nicht dieselbe Aussage in zwei Betriebsarten, sondern zwei
# verschiedene Aussagen. Oertlich erklaert er, warum dieser Server nirgendwo
# sonst stehen darf. Oeffentlich steht er auf einem Server, der genau dort
# steht — und muss dann sagen, was der Besucher wissen muss: woher die Daten
# kommen, was die Auskunft nicht ist, und was mit seiner Eingabe passiert.
#
# Beim ersten Start von pilot-kubatur stand der oertliche Text auf der
# oeffentlichen Seite: „Laeuft nur auf diesem Rechner (127.0.0.1)". Das Erste,
# was ein Besucher unten las, war ein Satz, der bestritt, dass es ihn geben
# darf.
# Design-Release A1: der Fuß steht unter dem Blatt in voller Breite auf
# --bg-alt (rahmen.py, Vorlagen der Leinwand); die Sätze bleiben dieselben.
FUSS_OERTLICH = """</div><footer class="rahmen-fuss"><div class="innen">
<p class="fuss">Läuft nur auf diesem Rechner (127.0.0.1), ohne Anmeldung.
Auskünfte sind K2 (DR-0012) und gehören nicht auf einen erreichbaren Server.</p>
</div></footer></body></html>"""

FUSS_OEFFENTLICH = """</div><footer class="rahmen-fuss"><div class="innen">
{rechtstexte}
<p class="fuss cookie">__COOKIE__</p>
<p class="fuss"><strong>Keine Rechtsberatung, kein Nachweis,
kein Verkehrswertgutachten nach ImmoWertV, keine Steuer- und keine Anlageberatung.</strong>
Die Bauhülle ist eine Annahme und keine Entwurfsleistung. Jede Zahl trägt ihre
Herkunft — maßgeblich ist die Liste, nicht der Betrag.</p>
<p class="fuss">__QUELLENVERMERK__ Das Werkzeug lädt
diese Daten von offenen Diensten des Landes; bitte fair benutzen.
<strong>Nur Nordrhein-Westfalen.</strong></p>
<p class="fuss">Ihre Eingaben liegen in einer Sitzung, die nach 24 Stunden samt
Ordner gelöscht wird. Keine Anmeldung, keine Konten, kein Nutzungsprofil.</p>
</div></footer></body></html>"""
# Quellen- und Lizenzvermerk: eine Funktion für Fuß und Quellenzeile (T3,
# 15.11.2026). Der lange Lizenzsatz der Bauleitpläne (#142) steht im
# Impressum; der Fuß sagt „Lizenz offen“ mit Abrufdatum.
QUELLENVERMERK = M.quellenvermerk(M.DATEN)
# Im Fuß verweisen die Lizenznamen auf den Lizenztext (Auflage 3); der
# Wortlaut bleibt derselbe.
LIZENZ_LINKS = {
    "Datenlizenz Deutschland – Zero – Version 2.0": "https://www.govdata.de/dl-de/zero-2-0",
    "Datenlizenz Deutschland – Namensnennung – Version 2.0": "https://www.govdata.de/dl-de/by-2-0",
}
_qv_html = __import__("html").escape(QUELLENVERMERK, quote=False)
for _name, _url in LIZENZ_LINKS.items():
    _qv_html = _qv_html.replace(_name, f'<a href="{_url}">{_name}</a>')
FUSS_OEFFENTLICH = (FUSS_OEFFENTLICH.replace("__QUELLENVERMERK__", _qv_html)
                    .replace("__COOKIE__", __import__("html").escape(KT.COOKIE, quote=False)))

# Platzhalter, solange Impressum, Datenschutzerklärung und
# Nutzungsbedingungen nicht stehen (Auflage 5). Bewusst sichtbar: ein
# oeffentlicher Dienst ohne Impressum ist ein Mangel, und ein Mangel, den man
# sieht, wird behoben.
RECHTSTEXTE_FEHLEN = """<p class="fuss" style="color:var(--fehlt)">Impressum,
Datenschutzerklärung und Nutzungsbedingungen stehen noch aus. Dieser Dienst ist
eine Vorschau.</p>"""

RECHTSTEXTE_DA = """<p class="fuss rechtslinks"><a href="/impressum">Impressum</a>
<a href="/datenschutz">Datenschutzerklärung</a>
<a href="/nutzungsbedingungen">Nutzungsbedingungen</a>
<a href="/kontakt">Kontakt</a></p>"""

RECHTSTEXTE_LUECKIG = """<p class="fuss" style="color:var(--fehlt)">
<a href="/impressum">Impressum</a> ·
<a href="/datenschutz">Datenschutzerklärung</a> ·
<a href="/nutzungsbedingungen">Nutzungsbedingungen</a> — dem Impressum fehlen
Pflichtangaben. Dieser Dienst ist eine Vorschau.</p>"""


def rechtsfuss() -> str:
    """Welcher der drei Fuesse gilt.

    Ein Impressum mit Luecken ist schlimmer als ein fehlendes: es sieht aus,
    als waere die Pflicht erfuellt. Der rote Hinweis verschwindet deshalb erst,
    wenn keine Pflichtangabe mehr fehlt — die Seiten selbst gibt es vorher
    schon, mit sichtbarer Mangelliste.
    """
    b = Griff.betreiber or {}
    if not b:
        return RECHTSTEXTE_FEHLEN
    return RECHTSTEXTE_LUECKIG if RT.maengel(b) else RECHTSTEXTE_DA


class Unbekannt(Exception):
    """Es gibt keine Auskunft — und die Antwort sagt nicht, warum nicht.

    Wer eine fremde Kennung raet, bekommt 404. Nicht 403: ein 403 waere die
    Auskunft, dass es die Kennung gibt.
    """


def _e(x) -> str:
    from html import escape
    return escape("" if x is None else str(x), quote=True)


def fuss(rechtstexte: str = "") -> str:
    if not OEFFENTLICH:
        return FUSS_OERTLICH
    return FUSS_OEFFENTLICH.format(rechtstexte=rechtstexte or rechtsfuss())


def erprobung_html() -> str:
    """Kennzeichnung als Erprobung (DR-0027 Nachtrag (V)); nur öffentlich."""
    if not OEFFENTLICH:
        return ""
    # Design-Release A1: als Leiste am unteren Fensterrand wie auf der
    # Startseite (Vorlagen der Leinwand); Gestalt in rahmen.STIL.
    return f'<p class="erprobung" role="note">{_e(KT.ERPROBUNG)}</p>'



KO_MELDUNG_ZU_LANG = "Die Nachricht ist zu lang."


def kontakt_email() -> str:
    return (Griff.betreiber or {}).get("email") or "die E-Mail-Adresse im Impressum"


def kontaktseite(meldung: str = "", werte: dict | None = None, gesendet: bool = False) -> str:
    """Die Seite /kontakt: Formular, Bestätigung — oder, ohne Formular, die E-Mail."""
    if gesendet:
        inhalt = f'<p class="erfolg" role="status">{_e(KT.KONTAKT_GESENDET)}</p>'
    elif Griff.kontakt:
        inhalt = KO.formular(Griff.marke.neu(), werte, meldung)
    else:
        inhalt = f"<p>{_e(KT.KONTAKT_AUS.format(email=kontakt_email()))}</p>"
    return (KOPF.format(titel="Kontakt") + KONTAKT_STIL + erprobung_html()
            + '<div class="kontakt-blatt"><span class="eyebrow">Rückmeldung und Fragen</span><h1>Kontakt</h1>'
            + inhalt + '</div>'
            + '<p class="zurueck"><a href="/">zurück zum Werkzeug</a></p>' + fuss())


KONTAKT_STIL = """<style>
.kontakt-blatt{max-width:40rem}
.kontakt-blatt form{flex-direction:column;align-items:stretch;gap:14px}
.kontakt-blatt label{display:flex;flex-direction:column;gap:6px;font-size:14px;font-weight:500}
.kontakt-blatt textarea{min-height:10rem}
.kontakt-blatt button{align-self:flex-start}
.erfolg{background:var(--accent-tint);border-radius:12px;padding:18px 22px}
</style>"""


def rechtsseite(name: str) -> str:
    titel, bauen = RT.SEITEN[name]
    inhalt = bauen(Griff.betreiber or {})
    # Seit T3 trägt der Fuß den langen Lizenzsatz der Bauleitpläne nicht
    # mehr, nur „Lizenz offen“ mit Abrufdatum; doppelt steht nichts.
    unten = fuss()
    # Design-Release A1, Vorlage „Rechtstext“: Lesebreite und Seitenliste;
    # der Wortlaut bleibt der aus rechtstexte.py.
    seiten = "".join(
        f'<a href="/{_e(n)}"{_AKTUELL if n == name else ""}>{_e(t)}</a>'
        for n, (t, _) in RT.SEITEN.items())
    return (KOPF.format(titel=titel) + RECHT_STIL + erprobung_html()
            + f'<div class="recht-raster"><nav class="recht-liste" aria-label="Rechtstexte">{seiten}</nav>'
            + f'<article class="recht-text"><span class="eyebrow">Rechtliches</span><h1>{_e(titel)}</h1>' + inhalt
            + '<p class="zurueck"><a href="/">zurück zum Werkzeug</a></p></article></div>' + unten)


_AKTUELL = ' aria-current="page"'   # außerhalb der f-Zeichenkette (Python 3.9)

RECHT_STIL = """<style>
.recht-raster{display:grid;grid-template-columns:220px minmax(0,46rem);gap:48px;align-items:start}
@media (max-width:860px){.recht-raster{grid-template-columns:1fr;gap:16px}}
.recht-liste{position:sticky;top:24px;display:flex;flex-direction:column;gap:4px;border-left:1px solid var(--border)}
@media (max-width:860px){.recht-liste{position:static;flex-direction:row;flex-wrap:wrap;border:0;gap:8px}}
.recht-liste a{padding:6px 14px;color:var(--muted);text-decoration:none;font-size:14px;margin-left:-1px;border-left:2px solid transparent}
.recht-liste a[aria-current=page]{color:var(--fg);font-weight:600;border-left-color:var(--accent)}
.recht-text{font-size:16px;line-height:1.65}
.recht-text h2{margin-top:2.2rem}
</style>"""


HAEKCHEN_FELD = "gelesen"


def haekchen_fehlt(oeffentlich: bool, roh: bytes) -> bool:
    """Öffentlich startet kein Lauf ohne „Nutzungsbedingungen gelesen“."""
    if not oeffentlich:
        return False
    felder = urllib.parse.parse_qs(roh.decode("utf-8", "replace"))
    return (felder.get(HAEKCHEN_FELD) or [""])[0] != "ja"


def eingabe_hinweis() -> str:
    """Was früher in der Klappe stand (P1): bei Abbruch und Auswahl unter der Meldung."""
    return (f'<p class="u eingabe-hinweis">'
            f'{_e(KT.EINGABE_HINWEIS.format(flurstueck=AD.BEISPIEL_FLURSTUECK))}</p>')


# P1 (Chat 01, 20.11.2026, § 3): öffentlich eine Startseite wie eine
# Suchmaske — ein Feld, das Häkchen mit den Links vor dem Knopf, eine Zeile
# zu NRW und 24 Stunden, zwei Links, eine kurze Fußzeile mit dem
# Cookie-Satz (das Cookie wird beim ersten Absenden gesetzt; der Satz steht
# davor im ersten Bildschirm) und der Erprobungssatz im vollen Wortlaut fest
# am unteren Fensterrand. Alles andere steht auf „So funktioniert es“.
# Block 155 misst den ersten Bildschirm im Browser (1280 × 800, 390 × 844).
START_STIL = """<style>
/* Design-Release A1: Vorlage „Start“ der Konzept-Leinwand. Der erste
   Bildschirm bleibt P1 (Block 155): Feld, Häkchen vor dem Knopf, Zeile,
   Link, Cookie-Satz, Erprobung fest unten. */
body.start .blatt{max-width:1120px;padding-top:56px}
.start-mitte{max-width:640px;margin:0 auto;text-align:center}
.start-mitte .eyebrow{margin-bottom:.8rem}
.start-mitte .nur-nrw{margin:0 0 1rem}
.start-mitte h1{font-size:clamp(34px,6vw,64px);line-height:1.05;letter-spacing:-.035em;margin:0 0 1rem}
.start-mitte .unter{font-size:18px;line-height:1.55;color:var(--muted);margin:0 auto 1.6rem;max-width:36rem}
.start-mitte form.eingabe{display:grid;grid-template-columns:1fr auto;gap:12px 10px;margin:0;text-align:left}
.start-mitte form.eingabe input[type=text]{grid-column:1;grid-row:1;min-height:52px;width:100%}
.start-mitte form.eingabe button{grid-column:2;grid-row:1;min-height:52px;padding:0 1.8rem;font-size:16px}
.start-mitte form.eingabe .haekchen{grid-column:1/-1;grid-row:2;margin:0;font-size:14px;color:var(--muted)}
.start-mitte .haekchen input{width:18px;height:18px;margin:0 .45rem 0 0;vertical-align:-3px;accent-color:var(--accent)}
.start-mitte .zeile{margin:1rem 0 0;font-size:13px}
.start-mitte .weiter{display:flex;gap:10px 18px;justify-content:center;align-items:center;flex-wrap:wrap;margin:1.1rem 0 0}
.start-mitte .weiter form{display:inline-flex;align-items:center;gap:8px;margin:0}
.start-mitte .klein{font-size:12px;color:var(--muted)}
.start-mitte .weiter a{font-size:14px}
.start-mitte .cookie{margin:.9rem 0 0;font-size:12px;color:var(--muted)}
.start-mitte .luecke{margin:.6rem 0 0;font-size:12px;color:var(--status-fehlt)}
.nur-nrw{display:inline-block;margin:0 0 .9rem;padding:.15rem .7rem;border:1px solid var(--accent);
  border-radius:100px;color:var(--accent);font-weight:600;font-size:.85rem}
.start-teil{max-width:1040px;margin:72px auto 0}
.start-teil h2{font-size:28px;line-height:1.25;letter-spacing:-.01em;text-transform:none;color:var(--fg);margin:0 0 20px;font-weight:700}
.schritte{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:20px}
.schritte li{display:block;border:1px solid var(--border);border-radius:12px;padding:20px 22px}
.schritte .nr,.stationen .nr{font-family:var(--font-mono);font-size:12px;color:var(--accent-hover)}
.schritte strong{display:block;font-size:18px;margin:.5rem 0 .3rem}
.schritte span.t{color:var(--muted);font-size:14px}
.stationen{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:0 40px}
.stationen li{display:flex;flex-wrap:nowrap;gap:20px;align-items:baseline;padding:14px 0;border-bottom:1px solid var(--border)}
.stationen strong{display:block}
.stationen span.t{color:var(--muted);font-size:14px}
.grenzen{background:var(--bg-alt);border:1px solid var(--border);border-radius:12px;padding:24px}
.grenzen h2{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:0 0 14px}
.grenzen .drei{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px 32px;font-size:14px;color:var(--muted)}
.grenzen .drei strong{color:var(--fg)}
.grenzen p.so{margin:16px 0 0;font-size:14px}
@media (max-width:600px){
  body.start .blatt{padding-top:24px}
  .start-mitte{text-align:left}
  .start-mitte .eyebrow{margin-bottom:.5rem}
  .start-mitte h1{font-size:32px;margin-bottom:.6rem}
  .start-mitte .unter{font-size:15px;margin-bottom:1rem}
  .start-mitte form.eingabe{grid-template-columns:1fr;gap:10px}
  .start-mitte form.eingabe input[type=text]{min-height:48px}
  .start-mitte form.eingabe .haekchen{grid-row:2;font-size:13px}
  .start-mitte form.eingabe button{grid-column:1;grid-row:3;min-height:48px}
  .start-mitte .zeile{margin-top:.7rem}
  .start-mitte .weiter{justify-content:flex-start;margin-top:.7rem}
  .start-mitte .cookie{margin-top:.6rem}
  .start-teil{margin-top:48px}
}
</style>"""


def startseite(wurzel: Path, fehler: str = "") -> str:
    if OEFFENTLICH:
        return startseite_oeffentlich(fehler)
    eintraege = []
    for ordner in sorted(p for p in wurzel.glob("*") if (p / "machbarkeit.json").exists()):
        try:
            d = json.loads((ordner / "machbarkeit.json").read_text())
        except ValueError:
            continue
        ab = d["annahmen"]["abdeckung"]
        preis = (d.get("antwort") or {}).get("grundstueck_max_eur")
        if not d.get("beantwortet", True):
            # Ein abgebrochener Lauf ist kein Ergebnis mit null Prozent Abdeckung.
            marke = '<span class="pille fehlt">abgebrochen</span>'
            zusatz = f'<span class="u" style="margin:0">{_e(d.get("grund"))}</span>'
        else:
            marke = (f'<span class="pille '
                     f'{"gut" if ab["anteil_belegt"] > .7 else "offen"}">'
                     f'{ab["belegt"]}/{ab["eingangsgroessen"]} belegt</span>')
            zusatz = (f'<span class="u" style="margin:0">'
                      f'{"—" if preis is None else M._tsd(preis) + " €"}</span>')
        eintraege.append(
            f'<li><a href="/lauf/{_e(ordner.name)}"><strong>{_e(d.get("adresse"))}</strong></a>'
            f'{marke}{zusatz}</li>')
    # Örtlich: die Liste der Läufe und der Betreiberhinweis; keine
    # Rechtstexte, kein Häkchen (es gibt keinen Dritten, der etwas erfährt).
    liste = "<h2>Schon gerechnet</h2><ul>" + "".join(eintraege) + "</ul>" if eintraege else ""
    warnung = f'<p class="fehlt">{_e(fehler)}</p>' if fehler else ""
    return (KOPF.format(titel="Machbarkeit") + f"""
<h1>{_e(KT.START_UEBERSCHRIFT)}</h1>
<p class="nur-nrw">{_e(KT.NUR_NRW)}</p>
{warnung}
<form method="post" action="/auskunft">
  <input type="text" name="adresse" required autofocus
         placeholder="{_e(KT.EINGABE_PLATZHALTER)}">
  <button type="submit">Rechnen</button>
</form>
{eingabe_hinweis()}
<p class="u">Beim ersten Lauf für eine Gegend werden Geobasisdaten geladen; das dauert.
Die Bodenrichtwerte holt einmalig <code>holen.py --boris</code>.</p>
<form method="post" action="/vorfuehrung" style="margin:.8rem 0">
  <button type="submit" class="leise">{_e(KT.BEISPIEL_ANSEHEN)} — erfundenes Grundstück am Musterweg</button>
</form>
<p><a href="/so-funktioniert-es">{_e(KT.SO_GEHT_ES)}</a></p>
{liste}""" + fuss())


def startseite_oeffentlich(fehler: str = "") -> str:
    warnung = f'<p class="fehlt" role="alert">{_e(fehler)}</p>' if fehler else ""
    # Häkchen vor dem ersten Lauf (DR-0027 Nachtrag (IX), Einbauliste Nr. 26),
    # vor jedem Abruf, mit den Links, VOR dem Knopf. Die Vorführung braucht
    # es nicht (U2.2, Chat 01 15.11.2026): keine Eingabe, kein Abruf bei
    # Dritten (Block 146); Bedingungen und Datenschutz stehen daneben.
    rechts = (Griff.betreiber or {}) and not RT.maengel(Griff.betreiber or {})
    rechtslinks = ('<a href="/impressum">Impressum</a><a href="/datenschutz">Datenschutz</a>'
                   '<a href="/nutzungsbedingungen">Nutzungsbedingungen</a><a href="/kontakt">Kontakt</a>')
    luecke = ("" if rechts else
              f'<p class="luecke">{"Dem Impressum fehlen Pflichtangaben." if Griff.betreiber else "Impressum, Datenschutzerklärung und Nutzungsbedingungen stehen noch aus."} '
              'Dieser Dienst ist eine Vorschau.</p>')
    schritte = "".join(f'<li><span class="nr">{i}</span><strong>{_e(t)}</strong><span class="t">{_e(u)}</span></li>'
                       for i, (t, u) in enumerate(KT.START_SCHRITTE, 1))
    stationen = "".join(f'<li><span class="nr">{nr}</span><span><strong>{_e(t)}</strong>'
                        f'<span class="t">{_e(u)}</span></span></li>' for nr, t, u in KT.START_STATIONEN)
    grenzen = "".join(f'<div><strong>{_e(t)}</strong><br>{_e(u)}</div>' for t, u in KT.START_GRENZEN)
    # Der Kopf steht schon in der Seite (nicht erst durch _sende), damit
    # Block 155 den ersten Bildschirm mit ihm misst.
    return RA.einkleiden(KOPF.format(titel="Machbarkeit").replace("<body>", '<body class="start">', 1)
            .replace('<div class="blatt">', RA.kopf() + '<div class="blatt">', 1)
            + START_STIL + f"""
<main class="start-mitte">
<span class="eyebrow">{_e(KT.START_EYEBROW)}</span>
<h1>{_e(KT.START_UEBERSCHRIFT)}</h1>
<p class="unter">{_e(KT.START_UNTERZEILE)}</p>
<p class="nur-nrw">{_e(KT.NUR_NRW)}</p>
{warnung}
<form method="post" action="/auskunft" class="eingabe">
  <input type="text" name="adresse" autofocus aria-label="Adresse oder Flurstück"
         placeholder="{_e(KT.EINGABE_PLATZHALTER)}">
  <p class="haekchen"><label><input type="checkbox" name="{HAEKCHEN_FELD}" value="ja" required>
  {KT.HAEKCHEN_HTML}</label> Siehe auch die <a href="/datenschutz">Datenschutzerklärung</a>.</p>
  <button type="submit">Rechnen</button>
</form>
<p class="u zeile">{_e(KT.START_ZEILE)}</p>
<div class="weiter">
<form method="post" action="/vorfuehrung"><button type="submit" class="leise"
  title="{_e(KT.VORFUEHRUNG_OHNE_HAEKCHEN)}">{_e(KT.BEISPIEL_ANSEHEN)}</button>
  <span class="klein">(<a href="/nutzungsbedingungen">Bedingungen</a> · <a href="/datenschutz">Datenschutz</a>)</span></form>
<a href="/so-funktioniert-es">{_e(KT.SO_GEHT_ES)}</a></div>
<p class="cookie">{_e(KT.COOKIE)}</p>
{luecke}
</main>
<div class="start-teil">{GE.liste_html()}</div>
<section class="start-teil" aria-labelledby="h-laeuft"><h2 id="h-laeuft">So läuft es</h2>
<ol class="schritte">{schritte}</ol></section>
<section class="start-teil" aria-labelledby="h-bekommen"><h2 id="h-bekommen">Was Sie bekommen</h2>
<ol class="stationen">{stationen}</ol></section>
<section class="start-teil grenzen" aria-labelledby="h-grenzen"><h2 id="h-grenzen">Wo dieses Modell an Grenzen stößt</h2>
<div class="drei">{grenzen}</div>
<p class="so"><a href="/so-funktioniert-es">{_e(KT.SO_GEHT_ES)}</a></p></section>
</div>
{RA.fuss(rechtslinks, [])}
<p class="erprobung-fest" role="note">{_e(KT.ERPROBUNG)}</p>
{GE.STIL}{GE.SKRIPT}
</body></html>""")


SO_STIL = """<style>
/* Design-Release A1: Vorlage „So funktioniert es“. Der Text bleibt der von
   Chat 01 freigegebene (einfuehrung.py, #144); neu sind Raster und Legende. */
.so-unter{font-size:17px;line-height:1.6;color:var(--muted);max-width:44rem;margin:0 0 2rem}
.so-raster{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:40px;align-items:start}
@media (max-width:860px){.so-raster{grid-template-columns:1fr;gap:24px}}
.einfuehrung h2{font-size:22px;line-height:1.25;text-transform:none;letter-spacing:-.01em;color:var(--fg);
  margin:2rem 0 .8rem;font-weight:700}
.einfuehrung h2:first-child{margin-top:0}
.einfuehrung p{font-size:16px;line-height:1.6;margin:0 0 .6rem}
.einfuehrung ul.klar li{padding:.55rem 0 .55rem 1.2rem;border-bottom:1px solid var(--border)}
.so-seite{display:flex;flex-direction:column;gap:20px}
.so-seite .karte{margin:0}
.so-seite h2{margin:0 0 .8rem}
.legende-hk{list-style:none;margin:0;padding:0}
.legende-hk li{display:grid;grid-template-columns:1.4rem 1fr;gap:2px 10px;padding:.45rem 0;border:0;align-items:baseline}
.legende-hk i{font-style:normal;color:var(--fg)}
.legende-hk code{grid-column:2;color:var(--muted);font-size:12px}
.so-seite .eingabe-hinweis,.so-seite .u{margin:0 0 .6rem;font-size:14px}
</style>"""


def so_funktioniert_es() -> str:
    """Was von der Startseite weggezogen ist (P1): Schritte, Können, Grenzen, Stand, Hinweise."""
    # Der Erprobungsbalken kommt mit der Leiste (_gefuehrt), nicht ein zweites Mal hier.
    # Die Legende der Herkunft: Zustände und Zeichen aus sitecontext.herkunft,
    # das Wort aus machbarkeit.MARKE — keine eigene Liste (Block 51).
    legende = "".join(
        f'<li><i aria-hidden="true">{_e(HK.ZEICHEN[z])}</i><span><strong>{_e(M.MARKE[z][0])}</strong></span>'
        f'<code>{_e(z)}</code></li>' for z in HK.ZUSTAENDE)
    return (KOPF.format(titel=KT.SO_GEHT_ES) + SO_STIL
            + '<span class="eyebrow">Hintergrund</span>'
            + f"<h1>{_e(KT.SO_GEHT_ES)}</h1>"
            + (f'<p class="so-unter">{_e(KT.START)} {_e(KT.COOKIE)} '
               f'Mehr: <a href="/datenschutz">Datenschutz</a>.</p>' if OEFFENTLICH else "")
            + '<div class="so-raster"><div>' + EF.block() + '</div>'
            + '<aside class="so-seite">'
            + f'<div class="karte"><h2>Woher eine Zahl kommt</h2><ul class="legende-hk">{legende}</ul>'
              '<p class="u" style="margin:.6rem 0 0">Gefüllt heißt belegt, offen heißt ohne Beleg. '
              'Das Zeichen steht vor der Zahl, das Wort daneben.</p></div>'
            + '<div class="karte"><h2>Eingabe</h2>' + eingabe_hinweis()
            + '<p class="u">Gerechnet wird dann mit dem vereinigten Umring und der Summe der '
              'amtlichen Flächen. Der erste Lauf für eine Gegend lädt Geobasisdaten und dauert '
              'ein paar Minuten; wurde die Gegend schon einmal angefragt, geht es sofort.</p></div>'
            + '</aside></div>'
            + '<p class="zurueck"><a href="/">zurück zum Werkzeug</a></p>' + fuss())


def _schritte_fuer_aussen(schritte: list[dict]) -> list[dict]:
    """#216: Was `/stand` ausliefert. Oeffentlich ohne `betrieb` (Befehl fuer
    den Betreiber) und ohne `ausgabe` (Rohmeldung eines Teilprozesses mit
    Pfaden des Servers); die Laufseite liest nur Schritt, Zustand und Text."""
    if not OEFFENTLICH:
        return schritte
    return [{k: v for k, v in x.items() if k not in ("betrieb", "ausgabe")}
            for x in schritte]


def _schritte(schritte: list[dict], zu: bool = False) -> str:
    """Die Kette als Liste — bei einem Abbruch das Wichtigste auf der Seite."""
    if not schritte:
        return ""
    zeilen = "".join(
        f'<li><span class="pille '
        f'{"fehlt" if x["zustand"] == "gescheitert" else "gut"}">{_e(M.zustandstext(x["zustand"]))}</span> '
        f'{_e(x["schritt"])} <span class="u" style="margin:0">{_e(x["text"])}'
        # #216: der Befehl fuer den Betreiber nur oertlich.
        f'{"" if OEFFENTLICH or not x.get("betrieb") else " · Betrieb: " + _e(x["betrieb"])}'
        f'</span></li>'
        for x in schritte)
    if zu:
        return (f'<details><summary class="u">Wie es gerechnet wurde '
                f'({len(schritte)} Schritte)</summary><ul>{zeilen}</ul></details>')
    return f"<h2>Wie weit es kam</h2><ul>{zeilen}</ul>"


# Der Reiter Bericht (U4.1): eine Sammelseite der Ausgaben. Nichts Neues wird
# hier erzeugt; jede Zeile führt auf den Weg, den es schon gab.
BERICHT_AUSGABEN = (
    ("/seite/{k}", "Auskunft als Seite",
     "Die ganze Auskunft auf einer Seite, zum Drucken oder als PDF."),
    ("/voranfrage/{k}", "Anhang für eine Bauvoranfrage",
     "Vorhaben, Lageplanskizze und die Fragen aus den roten Befunden. Ohne Kalkulation."),
    ("/renderpaket/{k}", "Modell für Bilder",
     "Die gewählte Variante mit Gelände und Nachbarn als Renderpaket."),
)


BERICHT_STIL = """<style>
ul.ausgaben{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:20px;margin:1.6rem 0 0}
ul.ausgaben li{display:flex;flex-direction:column;align-items:flex-start;gap:.5rem;border:1px solid var(--border);
  border-radius:12px;padding:22px 24px}
ul.ausgaben strong{font-size:20px;letter-spacing:-.01em}
ul.ausgaben .u{margin:0 0 .6rem;font-size:14px}
ul.ausgaben a{margin-top:auto;display:inline-flex;align-items:center;min-height:44px;padding:0 1.4rem;
  border:1px solid var(--rand-bedien);border-radius:100px;color:var(--fg);text-decoration:none;font-weight:600}
.bericht-unter{font-size:17px;color:var(--muted);max-width:40rem;margin:0}
</style>"""


def berichtseite(k: str) -> str:
    # Design-Release A1, Vorlage „Bericht“: vier Karten mit Knopf.
    zeilen = "".join(
        f'<li><strong>{_e(titel)}</strong><span class="u">{_e(text)}</span>'
        f'<a href="{_e(weg.format(k=k))}" aria-label="{_e(titel)}">'
        f'{"Herunterladen" if weg.startswith("/renderpaket") else "Öffnen"}</a></li>'
        for weg, titel, text in BERICHT_AUSGABEN)
    return (KOPF.format(titel="Bericht") + BERICHT_STIL
            + '<span class="eyebrow">Ergebnis mitnehmen</span><h1>Bericht</h1>'
            + '<p class="bericht-unter">Alles aus dieser Auskunft, in der Form, in der Sie es '
              'weitergeben können.</p>'
            + f'<ul class="ausgaben">{zeilen}</ul>'
            + f'<p class="zurueck"><a href="/lauf/{_e(k)}">Zurück zur Auskunft</a></p>' + fuss())


def voranfrageseite(ordner: Path) -> str:
    """Den Anhang einer Bauvoranfrage aus dem Lauf erzeugen.

    Nicht dasselbe Dokument wie die Auskunft: die Bauaufsicht bekommt die
    Vorhabenbeschreibung, den Lageplan und die Fragen, die aus den roten
    Befunden folgen — und nicht die Kalkulation. voranfrage.py entscheidet
    das und bricht ab, wenn eine offene Annahme dort in keiner der beiden
    Listen steht.
    """
    import voranfrage as VA
    kz_pfad, kx_pfad = ordner / "kennzahlen.json", ordner / "kontext.json"
    if not kz_pfad.exists() or not kx_pfad.exists():
        return (KOPF.format(titel="noch keine Voranfrage")
                + '<div class="blatt"><h1>Noch keine Voranfrage</h1>'
                  '<p>Dieser Lauf hat keine Kennzahlen — ohne Baukörper gibt '
                  'es keine Vorhabenbeschreibung und keine Lageplanskizze.</p>'
                  '</div></body></html>')
    kennzahlen = json.loads(kz_pfad.read_text())
    kontext = json.loads(kx_pfad.read_text())
    variante = kennzahlen["varianten"][0]
    auskunft, hash_auskunft = None, ""
    a_pfad = ordner / "machbarkeit.json"
    if a_pfad.exists():
        auskunft = json.loads(a_pfad.read_text())
        hash_auskunft = "sha256:" + hashlib.sha256(a_pfad.read_bytes()).hexdigest()
    u_pfad = ordner / "unterlagen.json"
    unterlagen = json.loads(u_pfad.read_text()) if u_pfad.exists() else None
    dokument = VA.baue_html(kennzahlen, kontext, variante, unterlagen,
                            vermerk=BR.VERMERK if _ist_beispiel(ordner) else None,
                            vorhaben="Neubau eines Wohngebäudes",
                            antragsteller="",
                            adresse=(auskunft or {}).get("adresse") or "",
                            auskunft=auskunft, hash_auskunft=hash_auskunft)
    return voranfrage_am_schirm(dokument)


# Die Voranfrage ist ein Dokument zum Drucken; voranfrage.py baut es, auch
# ohne Dienst. Der Dienst legt nur für den Bildschirm den Look der übrigen
# Seiten darüber (Leinwand-Vorlage „Voranfrage“, Design A1): Station 06 als
# Augenbraue, Überschriften und Linien aus den Tokens. Gedruckt bleibt alles
# wie aus voranfrage.py, Wortlaut und Reihenfolge ändern sich nicht.
VORANFRAGE_SCHIRM = """<style id="voranfrage-schirm">@media screen{
body{max-width:1040px;color:var(--fg);font-family:var(--font,inherit)}
.va-eyebrow{display:block;font-size:13px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;
color:var(--accent-hover);margin:0 0 .6rem}
.va-eyebrow b{font:inherit;font-family:ui-monospace,Menlo,monospace;margin-right:.4em}
h1{font-size:clamp(28px,4vw,40px);line-height:1.1;letter-spacing:-.03em;margin:0 0 .5rem}
h2{font-size:12px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);
border-bottom-color:var(--border);margin-top:2.6rem}
h3,.u,.kopf dt,th,.frage .gl,.legende,.fuss{color:var(--muted)}
th,td,.frage,.fuss{border-color:var(--border)}
.frage .nr{color:var(--accent-hover);font-family:ui-monospace,Menlo,monospace}
.plan{border-color:var(--border);border-radius:12px}
.drucken{position:static;float:right;margin:0 0 .6rem 1rem;border-radius:999px;border-color:var(--border);background:var(--bg);color:var(--fg);min-height:40px;padding:.4rem 1.1rem}
}
@media print{.va-eyebrow{display:none}}</style>"""
VORANFRAGE_EYEBROW = '<p class="va-eyebrow"><b>06</b>Voranfrage</p>'


def voranfrage_am_schirm(dokument: str) -> str:
    """Den Bildschirm-Look über das Dokument legen (siehe VORANFRAGE_SCHIRM)."""
    if 'id="voranfrage-schirm"' in dokument or "</head>" not in dokument:
        return dokument
    dokument = dokument.replace("</head>", VORANFRAGE_SCHIRM + "</head>", 1)
    i = dokument.find("<h1>")
    if i >= 0:
        dokument = dokument[:i] + VORANFRAGE_EYEBROW + dokument[i:]
    return dokument


def auskunft_fertig(ordner: Path) -> bool:
    """Gibt es zu diesem Lauf eine beantwortete Auskunft samt 3D-Seite?

    Die eine Stelle, an der die Seitenführung das fragt (#143). Abgebrochen
    heißt `beantwortet: false`; wartend oder laufend heißt: noch keine Datei.
    """
    m = Path(ordner) / "machbarkeit.json"
    if not m.exists() or not (Path(ordner) / "kubatur.html").exists():
        return False
    try:
        return json.loads(m.read_text()).get("beantwortet", True) is not False
    except ValueError:
        return False


def _ist_beispiel(ordner: Path) -> bool:
    """Ist dieser Lauf eine Beispielrechnung? Dann traegt jede Ausgabe den Vermerk."""
    try:
        return bool(json.loads((ordner / "machbarkeit.json").read_text()).get("beispielrechnung"))
    except (OSError, ValueError):
        return False


def nutzung_lesbar(text) -> str:
    """„Nutzungsart;Fläche“ aus ALKIS vereinfacht (`tntxt`) lesbar: „Nutzungsart (Fläche m²)“.

    Am Domkloster stand „Fläche besonderer funktionaler Prägung;9678“ — 9678 ist
    die Fläche dieser Nutzung in m² (gleich der Flurstücksfläche), kein Code.
    Mehrere Nutzungen trennt der Dienst mit „|“ (mehrere Flurstücke wir mit
    „ / “). Was nicht in diese Form passt, bleibt, wie es kam. Nur die
    Anzeige; die Daten bleiben unverändert.
    """
    if not text:
        return ""

    def teil(s: str) -> str:
        m = re.fullmatch(r"\s*(.*?\S)\s*;\s*(\d+(?:[.,]\d+)?)\s*", s)
        return f"{m.group(1)} ({M._tsd(float(m.group(2).replace(',', '.')))} m²)" if m else s.strip()
    return " / ".join(", ".join(teil(x) for x in block.split("|")) for block in str(text).split(" / "))


def zusammenfassung(ordner: Path, k: str) -> str:
    """„Das rechnen wir jetzt“ (U2.1): was Stufe 1 gefunden hat, vor „Los“.

    Alles aus `grundstueck.geojson` — derselben Datei, mit der „Los“ rechnet
    (Gegenprobe Block 145). Kein zweites Häkchen (Chat 01, 15.11.2026): es
    stand vor dem ersten Abruf. Die PLZ nur aus der Eingabe; fehlt sie, sagt
    die Seite es, statt eine zu erfinden (Lauf am Objekt 17.11.2026).
    """
    gd = json.loads((ordner / "grundstueck.geojson").read_text(encoding="utf-8"))
    ad, fs = gd.get("adresse") or {}, gd.get("flurstueck") or {}
    flaeche = fs.get("flaeche_amtlich_m2")
    plz = BX.plz_im_lauf(ordner)
    zeilen = [
        ("Eingabe", ad.get("eingabe")),
        ("Amtliche Adresse", ad.get("amtlich")),
        ("Flurstück", fs.get("kennung")),
        ("Gemarkung, Flur", f'{fs.get("gemarkung") or "—"}, Flur {fs.get("flur") or "—"}'),
        ("Fläche (amtlich)", "—" if flaeche is None else f"{M._tsd(flaeche)} m²"),
        ("Tatsächliche Nutzung", nutzung_lesbar(fs.get("tatsaechliche_nutzung"))),
        ("Postleitzahl", f"{plz} (aus Ihrer Eingabe)" if plz else KT.ZUSAMMENFASSUNG_OHNE_PLZ),
    ]
    tabelle = "".join(f'<tr><th>{_e(n)}</th><td>{_e(w) if w else "—"}</td></tr>' for n, w in zeilen)
    teile = fs.get("teile") or []
    mehrere = (f'<p class="u">{_e(KT.ZUSAMMENFASSUNG_MEHRERE.format(n=len(teile)))}</p>'
               if len(teile) > 1 else "")
    adresse = ad.get("amtlich") or ad.get("eingabe") or ""
    kennung = fs.get("kennung") or ""
    kurz = " · ".join(x for x in (kennung, "" if flaeche is None else f"{M._tsd(flaeche)} m²") if x)
    schritte = ""
    for i, (titel, unter) in enumerate(KT.ASSIST_SCHRITTE, 1):
        if i == 1:
            unter = " · ".join(x for x in (adresse, kennung) if x)
        art = "fertig" if i == 1 else "jetzt" if i == 2 else ""
        nr = "✓" if i == 1 else str(i)
        aktuell = ' aria-current="step"' if i == 2 else ""
        schritte += (f'<li class="{art}"{aktuell}><span class="nr" aria-hidden="true">{nr}</span>'
                     f'<span><b>{_e(titel)}</b><small>{_e(unter)}</small></span></li>')
    karten = ""
    for wert, titel, unter, was in KT.ASSIST_WAHL:
        vor = (f'<span class="vor">{_e(KT.ASSIST_VOREINSTELLUNG)}</span>' if wert == "neubau" else "")
        karten += (f'<label class="wahl-karte"><input type="radio" name="vorhaben" value="{wert}"'
                   f'{" checked" if wert == "neubau" else ""}>{vor}{ASSIST_BILD[wert]}'
                   f'<b>{_e(titel)}</b><span class="unter">{_e(unter)}</span>'
                   f'<span class="was">{_e(was)}</span></label>')

    def zelle(t: str) -> str:
        if t.endswith(", offen"):
            return f'{_e(t[:-len(", offen")])}, <span class="offen">offen</span>'
        return _e(t)
    kopfzeile = "".join(f"<th>{_e(t)}</th>" for _, t, _, _ in KT.ASSIST_WAHL)
    zeilen_w = "".join(f'<tr><th scope="row">{_e(z[0])}</th>' + "".join(
        f'<td data-wahl="{w[0]}">{zelle(t)}</td>' for w, t in zip(KT.ASSIST_WAHL, z[1:])) + "</tr>"
        for z in KT.ASSIST_TABELLE)
    return (KOPF.format(titel="Das rechnen wir jetzt") + ASSIST_STIL +
            f'<div class="assistent"><aside class="assist-seite">'
            f'<span class="eyebrow">{_e(KT.ASSIST_EYEBROW)}</span>'
            f'<ol class="assist-schritte">{schritte}</ol>{GE.liste_html("h2")}</aside>'
            f'<div class="assist-haupt">'
            f'<p class="assist-grundstueck"><span class="etikett">Grundstück</span> '
            f'<b>{_e(adresse) or "—"}</b> <code>{_e(kurz)}</code> <a href="/">ändern</a></p>'
            f'<h1>{_e(KT.ASSIST_FRAGE)}</h1><p class="unter">{_e(KT.ASSIST_UNTER)}</p>'
            f'<form method="post" action="/los/{_e(k)}"{GE.formular_merkmale(k, ad.get("eingabe") or adresse)}>'
            f'<fieldset class="wahl"><legend>Vorhaben</legend>{karten}</fieldset>'
            f'<div class="karte wahl-tabelle"><span class="etikett">{_e(KT.ASSIST_TABELLE_TITEL)}</span>'
            f'<div class="rollen"><table><thead><tr><th></th>{kopfzeile}</tr></thead>'
            f'<tbody>{zeilen_w}</tbody></table></div></div>'
            f'<div class="karte"><span class="etikett">Das rechnen wir jetzt</span>'
            f'<p class="u">{_e(KT.ZUSAMMENFASSUNG)}</p>'
            f'<table class="zusammenfassung">{tabelle}</table>{mehrere}'
            f'<p class="u">{_e(KT.ZUSAMMENFASSUNG_FALSCH)} <a href="/">Andere Eingabe</a></p></div>'
            + GE.merkschalter_html() +
            f'<div class="assist-aktion"><a href="/">{_e(KT.ASSIST_ZURUECK)}</a>'
            f'<span class="u">{_e(KT.ASSIST_FUSSZEILE)}</span>'
            f'<button type="submit">{_e(KT.ASSIST_KNOPF)}</button></div>'
            f'</form></div></div>' + ASSIST_SKRIPT + GE.STIL + GE.SKRIPT + GE.SCHREIBEN
            + fuss())


# Bilder der zwei Karten (Tafel „Projektassistent“): Bestand grau, Neues in Akzent.
_GRAU, _NEU = 'fill="var(--bg-alt)" stroke="var(--muted)" stroke-width="1.4"', \
    'fill="var(--accent-tint)" stroke="var(--accent)" stroke-width="1.6"'
ASSIST_BILD = {
    "erweitern": (f'<svg width="56" height="58" viewBox="0 0 76 80" aria-hidden="true">'
                  f'<path d="M14 40 L34 30 L54 40 L54 60 L34 70 L14 60 Z" {_GRAU}/>'
                  f'<path d="M14 40 L34 50 L54 40 M34 50 L34 70" fill="none" stroke="var(--muted)" stroke-width="1.4"/>'
                  f'<path d="M14 40 L34 30 L54 40 L54 26 L34 16 L14 26 Z" {_NEU}/>'
                  f'<path d="M14 26 L34 36 L54 26 M34 36 L34 50" fill="none" stroke="var(--accent)" stroke-width="1.6"/>'
                  f'<path d="M54 46 L70 38 L70 56 L54 64" {_NEU}/></svg>'),
    "neubau": (f'<svg width="56" height="58" viewBox="0 0 76 80" aria-hidden="true">'
               f'<path d="M14 40 L34 30 L54 40 L54 60 L34 70 L14 60 Z" fill="none" stroke="var(--muted)" '
               f'stroke-width="1.2" stroke-dasharray="3 3"/>'
               f'<path d="M20 30 L40 20 L62 30 L62 60 L40 70 L20 60 Z" {_NEU}/>'
               f'<path d="M20 30 L40 40 L62 30 M40 40 L40 70" fill="none" stroke="var(--accent)" stroke-width="1.6"/></svg>'),
}

ASSIST_STIL = """<style>
.assistent{display:grid;grid-template-columns:240px minmax(0,1fr);gap:40px;align-items:start;margin-top:.5rem}
@media (max-width:860px){.assistent{grid-template-columns:minmax(0,1fr);gap:20px}.assist-grundstueck code{white-space:normal}}
.assist-schritte{list-style:none;margin:0;padding:0;display:grid;gap:16px}
.assist-schritte li{display:flex;flex-wrap:nowrap;gap:12px;align-items:flex-start;color:var(--muted);border:0;padding:0}
.assist-schritte li>span:last-child{min-width:0}
.assist-schritte li b{display:block;font-weight:500;color:var(--fg)}
.assist-schritte li.jetzt b{font-weight:700}
.assist-schritte small{display:block;font-size:13px;line-height:1.5;overflow-wrap:anywhere}
.assist-schritte .nr{flex:none;width:30px;height:30px;border-radius:50%;border:1px solid var(--rand-bedien);
display:flex;align-items:center;justify-content:center;font-size:13px;color:var(--fg)}
.assist-schritte .fertig .nr{background:var(--accent-tint);border-color:var(--accent);color:var(--accent-hover)}
.assist-schritte .jetzt .nr{background:var(--accent);border-color:var(--accent);color:var(--bg);font-weight:700}
@media (max-width:860px){.assist-schritte{grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.assist-schritte small{display:none}.assist-schritte li{font-size:13px;gap:6px;align-items:center}
.assist-schritte .nr{width:24px;height:24px;font-size:12px}}
.assist-grundstueck{font-size:14px;margin:0 0 .8rem;overflow-wrap:anywhere}
.assist-grundstueck .etikett{display:inline;margin-right:.6rem}
.assist-grundstueck code{font:13px var(--font-mono);color:var(--muted);margin:0 .5rem}
.assist-haupt h1{margin-bottom:.4rem}
.assist-haupt .unter{font-size:17px;color:var(--muted);max-width:44rem;margin:0 0 1.4rem}
.etikett{display:block;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);margin:0 0 .6rem}
fieldset.wahl{border:0;margin:0 0 20px;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
fieldset.wahl legend{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}
@media (max-width:860px){fieldset.wahl{grid-template-columns:1fr;gap:10px}}
.wahl-karte{position:relative;display:flex;flex-direction:column;gap:2px;padding:18px 18px 16px;border:1px solid var(--rand-bedien);
border-radius:12px;background:var(--bg);cursor:pointer;min-height:44px}
.wahl-karte input{position:absolute;opacity:0;pointer-events:none}
.wahl-karte:has(input:checked){background:var(--accent-tint);box-shadow:inset 0 0 0 2px var(--accent)}
.wahl-karte:has(input:focus-visible){outline:2px solid var(--accent);outline-offset:2px}
.wahl-karte .vor{font-size:11px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--accent-hover);margin-bottom:6px}
.wahl-karte svg{margin:4px 0 8px}
.wahl-karte b{font-size:20px}
.wahl-karte .unter{color:var(--muted)}
.wahl-karte .was{border-top:1px solid var(--border);margin-top:12px;padding-top:12px;font-size:14px}
@media (max-width:860px){.wahl-karte svg{display:none}}
.wahl-tabelle{padding:16px 0 0;overflow:hidden}
.wahl-tabelle .etikett{padding:0 16px}
.wahl-tabelle .rollen{overflow-x:auto}
.wahl-tabelle table{min-width:560px;width:100%;font-size:14px}
.wahl-tabelle th,.wahl-tabelle td{padding:.7rem 1rem;text-align:left;vertical-align:top}
.wahl-tabelle thead th{text-transform:none;letter-spacing:0;font-size:14px;color:var(--fg)}
.wahl-tabelle td.an,.wahl-tabelle thead th.an{background:var(--accent-tint)}
.wahl-tabelle .offen{color:var(--status-offen);font-weight:600}
.assist-aktion{display:flex;align-items:center;gap:16px;flex-wrap:wrap;border-top:1px solid var(--border);padding-top:20px;margin-top:24px}
.assist-aktion .u{margin:0 0 0 auto;font-size:13px}
.assist-aktion button{min-height:48px;padding:0 1.6rem;font-size:16px}
</style>"""

# Die Spalte der gewählten Stellung hervorheben; ohne Skript bleibt die Tabelle gleichwertig.
ASSIST_SKRIPT = """<script>(function(){
var f=document.querySelector("fieldset.wahl");if(!f)return;
function an(){var w=(f.querySelector("input:checked")||{}).value,i=0;
document.querySelectorAll(".wahl-tabelle thead th").forEach(function(th,j){
th.classList.toggle("an",j>0&&""" + json.dumps([w[0] for w in KT.ASSIST_WAHL]) + """[j-1]===w);});
document.querySelectorAll(".wahl-tabelle td[data-wahl]").forEach(function(td){
td.classList.toggle("an",td.dataset.wahl===w);});}
f.addEventListener("change",an);an();})();</script>"""


# Design-Release A1, Vorlagen „Lauf“ und „Nicht beantwortet“.
ZUSTAND_STIL = """<style>
.etikett{display:block;font-size:12px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;color:var(--muted);margin:0 0 .6rem}
.etikett .seit{float:right;font:400 13px var(--font-mono);text-transform:none;letter-spacing:0}
.lauf-raster{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:20px;align-items:start;margin-top:1rem}
@media (max-width:760px){.lauf-raster{grid-template-columns:1fr}}
.lauf-raster .karte{margin:0}
.lauf-raster .karte .u + .etikett{margin-top:1.2rem}
.gross-zeile{font-size:20px;margin:0}
.balken{height:4px;border-radius:4px;background:var(--border);overflow:hidden;margin:.2rem 0 .8rem}
.balken span{display:block;height:100%;width:30%;background:var(--accent);border-radius:4px;animation:balken 1.6s ease-in-out infinite alternate}
@keyframes balken{from{margin-left:0}to{margin-left:70%}}
@media (prefers-reduced-motion:reduce){.balken span{animation:none;width:100%;opacity:.35}}
.schrittliste li,.abbruch-raster li{justify-content:flex-start}
.pille{font-size:11px;font-weight:600;letter-spacing:.04em;text-transform:uppercase;padding:.1rem .5rem}
.karte.grund{border-color:var(--status-fehlt);padding:22px 26px}
.karte.grund .u{margin:0 0 .3rem}
.karte.grund p.fehlt{font-size:19px;font-weight:600;margin:0}
.abbruch-raster{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:32px;align-items:start;margin-top:1.5rem}
@media (max-width:760px){.abbruch-raster{grid-template-columns:1fr}}
.abbruch-raster h2{font-size:20px;text-transform:none;letter-spacing:-.01em;color:var(--fg);margin:0 0 .8rem;font-weight:700}
.abbruch-aktionen{display:flex;gap:10px;flex-wrap:wrap;margin:1.6rem 0 0}
.abbruch-aktionen a{display:inline-flex;align-items:center;min-height:44px;padding:0 1.4rem;border-radius:100px;text-decoration:none;font-weight:600}
.abbruch-aktionen a.voll{background:var(--accent);color:var(--bg)}
.abbruch-aktionen a.leise{border:1px solid var(--rand-bedien);color:var(--fg)}
</style>"""


def _abbruch_raster(links: str, rechts: str) -> str:
    """Links: was hilft (Hinweis, Auswahl); rechts: wie weit es kam."""
    return (f'<div class="abbruch-raster"><div><h2>So klappt es</h2>{links}'
            f'<p class="abbruch-aktionen"><a class="voll" href="/">Neue Eingabe</a>'
            f'<a class="leise" href="{_e(FU.RUECKMELDUNG_WEG)}">Fehler melden</a></p></div>'
            f'<div>{rechts}</div></div>')


def laufseite(k: str, wurzel: Path, werte=None, maengel=None) -> str:
    with SPERRE:
        lauf = dict(LAEUFE.get(_schluessel(wurzel, k), {}))
    ordner = wurzel / k
    fertig = ordner / "machbarkeit.json"
    if lauf.get("zustand") == "wartet":
        n = platz(_schluessel(wurzel, k))
        return (KOPF.format(titel="in der Warteschlange") + ZUSTAND_STIL +
                f'<span class="eyebrow">Auskunft wird erstellt</span>'
                f'<h1>{_e(lauf.get("adresse"))}</h1>'
                f'<div class="lauf-raster"><div class="karte"><span class="etikett">Wartet</span>'
                f'<p class="gross-zeile">Platz <strong>{n}</strong> in der Warteschlange</p></div>'
                f'<div class="karte"><span class="etikett">Was gerade passiert</span>'
                f'<p class="u">Ein Lauf lädt beim ersten Mal in einer Gegend rund 16 MB '
                f'Geobasisdaten; solange arbeitet der Server an einer Anfrage nach '
                f'der anderen, statt an allen gleichzeitig und an keiner fertig.</p>'
                f'<span class="etikett">Sie müssen nichts tun</span><p class="u">{_e(KT.LAUF_NICHTS_TUN)}</p></div></div>'
                f'<script>setInterval(async()=>{{'
                f'const r=await fetch("/stand/{_e(k)}");const d=await r.json();'
                f'if(d.zustand!=="wartet")location.reload();}},2000);</script>' + fuss())
    if lauf.get("zustand") == "laeuft":
        return (KOPF.format(titel="läuft …") + ZUSTAND_STIL +
                f'<span class="eyebrow">Auskunft wird erstellt</span>'
                f'<h1>{_e(lauf.get("adresse"))}</h1>'
                f'<div class="lauf-raster"><div class="karte"><span class="etikett">Schritte '
                f'<span class="seit">läuft seit {_e(lauf.get("begonnen"))}</span></span>'
                f'<div class="balken" aria-hidden="true"><span></span></div>'
                f'<ul id="schritte" class="schrittliste"><li class="u">Adresse wird aufgelöst</li></ul></div>'
                f'<div class="karte"><span class="etikett">Was gerade passiert</span>'
                f'<p class="u">Der Dienst holt die amtlichen Daten und rechnet Schritt für Schritt. '
                f'Beim ersten Mal in einer Gegend werden rund 16 MB Geobasisdaten geladen; das dauert länger.</p>'
                f'<span class="etikett">Sie müssen nichts tun</span><p class="u">{_e(KT.LAUF_NICHTS_TUN)}</p></div></div>'
                f'<script>setInterval(async()=>{{'
                f'const r=await fetch("/stand/{_e(k)}");const d=await r.json();'
                f'document.getElementById("schritte").innerHTML=d.schritte.map(s=>'
                f'`<li><span class="pille ${{s.zustand==="gescheitert"?"fehlt":"gut"}}">'
                f'${{s.zustand}}</span> ${{s.schritt}} <span class="u" style="margin:0">'
                f'${{s.text||""}}</span></li>`).join("");'
                f'if(d.zustand!=="laeuft")location.reload();}},1000);</script>' + fuss())
    if lauf.get("zustand") in ("bereit", None, "fertig") and zusammenfassung_bereit(ordner) \
            and lauf.get("zustand") != "gescheitert":
        return zusammenfassung(ordner, k)
    if lauf.get("zustand") == "gescheitert":
        return (KOPF.format(titel="gescheitert") + ZUSTAND_STIL +
                f'<span class="eyebrow">Auskunft</span>'
                f'<h1>{_e(lauf.get("adresse"))}</h1>'
                f'<div class="karte grund"><span class="etikett">Nicht beantwortet</span>'
                f'<p class="u">Der Lauf ist abgebrochen.</p><p class="fehlt">'
                f'{_e(lauf.get("fehler"))}</p></div>'
                + _abbruch_raster(eingabe_hinweis(), _schritte(lauf.get("schritte") or []))
                + fuss())
    if not fertig.exists():
        return (KOPF.format(titel="unbekannt") +
                '<h1>Nichts gefunden</h1><p class="u">Zu dieser Kennung gibt es keine '
                'Auskunft.</p><p><a href="/">zurück</a></p>' + fuss())

    d = json.loads(fertig.read_text())
    # Ein Lauf kann fertig und trotzdem ohne Antwort sein — dann ist der Grund
    # das Ergebnis, und die Schritte zeigen, wie weit es kam.
    if not d.get("beantwortet", True):
        auswahl = ""
        if d.get("auswahl"):
            knoepfe = "".join(
                f'<form method="post" action="/auskunft" style="margin:.3rem 0">'
                f'<input type="hidden" name="adresse" value="{_e(k["eingabe"])}">'
                # Die Auswahl gehört zum Lauf, für den das Häkchen gesetzt war.
                f'<input type="hidden" name="{HAEKCHEN_FELD}" value="ja">'
                f'<button type="submit" class="leise">{_e(k["beschriftung"])}</button>'
                f'</form>' for k in d["auswahl"])
            auswahl = (f'<h2>Welche ist gemeint?</h2>{knoepfe}'
                       f'<p class="u">Der amtliche Bestand führt mehrere Adressen oder '
                       f'Flurstücke, die auf die Eingabe passen. Geraten wird hier nicht.</p>')
        return (KOPF.format(titel="nicht beantwortet") + ZUSTAND_STIL +
                f'<span class="eyebrow">Auskunft</span>'
                f'<h1>{_e(d.get("adresse") or lauf.get("adresse"))}</h1>'
                f'<div class="karte grund"><span class="etikett">Nicht beantwortet</span>'
                f'<p class="u">Der Lauf ist abgebrochen.</p><p class="fehlt">'
                f'{_e(d.get("grund"))}</p></div>'
                + _abbruch_raster(auswahl + eingabe_hinweis(), _schritte(d.get("schritte") or []))
                + fuss())
    a, ab = d.get("antwort") or {}, d["annahmen"]["abdeckung"]
    preis = a.get("grundstueck_max_eur")
    # Eine gespeicherte Studie kann einen spaeteren Entscheid nicht kennen
    # (#128, Art `machbarkeit` seit #160). Dann sagt die Seite es oben.
    ueberholt = "".join(f'<p class="fehlt" style="margin:.2rem 0">{_e(s)}</p>'
                        for s in entscheide.saetze("machbarkeit", d))
    if ueberholt:
        ueberholt = (f'<div class="karte">{ueberholt}<p class="u" style="margin:.2rem 0 0">'
                     f'Neu rechnen: die Adresse noch einmal eingeben.</p></div>')
    # Was am Dienst fehlt, geht den Besucher nichts an: er kann es nicht tun,
    # und der Hinweis nennt Befehle und Dateinamen dieses Servers.
    def _offen(x: dict) -> str:
        text = _e(x.get("ersetzbar_durch") or x.get("begruendung"))
        if not OEFFENTLICH and x.get("betreiber_muss"):
            text += f' · <em>Betrieb: {_e(x["betreiber_muss"])}</em>'
        return (f'<li>{_e(x["name"])} '
                f'<span class="u" style="margin:0">{text}</span></li>')

    offen = "".join(_offen(x) for x in d["annahmen"]["annahmen"]
                    if x["name"] in d["annahmen"]["tragend_offen"])
    demo = bool(d.get("beispielrechnung"))
    vz = BR.zahl if demo else (lambda x: x)
    titel = f"Machbarkeit · {d.get('adresse')}"
    return (KOPF.format(titel=_e(BR.titel(titel) if demo else titel))
            + (BR.seitenkopf(d.get("vorfuehrung", "")) if demo else "") + AUSKUNFT_STIL + f"""
<div class="auskunft-kopf"><div>
<span class="eyebrow">Auskunft · Vorprüfung</span>
<h1>{_e(d.get("adresse"))}</h1>
<p class="u">Flurstück {_e((d.get("kontext") or {{}}).get("flurstueck"))}</p></div>
<p class="auskunft-aktionen"><a class="knopf-leise" href="/bericht/{_e(k)}">Bericht</a>
<a class="knopf-leise" href="/seite/{_e(k)}">Drucken oder PDF</a></p></div>{ueberholt}
<div class="station-kopf"><h2><span class="nr">01</span> Ort</h2><span class="u">Was auf und um das Grundstück liegt</span></div>
""" + KA.buehne(KA.karte_html(ordner, k, Griff.luftbild), LC.steckbrief_html(ordner) + AN.schalter_html(ordner, k, f"""<div class="karte">
  <div class="gross">{"noch nicht beantwortet" if preis is None
                      else vz(M._tsd(preis) + " €")}</div>
  <p class="u" style="margin:.2rem 0 0">{vz("maximal tragbarer Grundstückspreis "
  + ("" if preis is None else "· " + M._tsd(a.get("grundstueck_max_eur_je_m2"), 2) + " €/m² ")
  + f"· {ab['belegt']} von {ab['eingangsgroessen']} Eingangsgrößen belegt")}</p>
</div>
<form method="get" action="/kubatur/{_e(k)}" style="margin:.6rem 0">
  <button type="submit">Kubatur anpassen und Wirtschaftlichkeit ansehen</button>
  <button type="button" class="leise"
          onclick="location.href='/seite/{_e(k)}'">Auskunft als Seite</button>
  <button type="button" class="leise"
          onclick="location.href='/voranfrage/{_e(k)}'">Anhang für eine
          Bauvoranfrage</button>
</form>
<p class="u" style="margin:.2rem 0 0">Der Anhang ist ein anderes Dokument als
die Auskunft: Vorhabenbeschreibung, Lageplanskizze und die Fragen, die aus den roten
Befunden folgen. Die Kalkulation steht nicht darin — sie geht die Bauaufsicht
nichts an.</p>
<h2>Was die Antwort trägt und noch offen ist</h2>
<ul>{offen or "<li class='u'>nichts</li>"}</ul>
<p class="u">Die Bauhülle ist darunter die wichtigste: sobald Du die Baukörper
selbst stellst und übernimmst, ist sie keine Annahme mehr.</p>"""
            + kennwerte_verweis(ordner, k)))
            + f'<div class="naechster"><p><strong>Nächster Schritt:</strong> Baukörper im 3D-Modell '
              f'stellen und gegen die Grenzen prüfen.</p>'
              f'<a class="knopf" href="/kubatur/{_e(k)}">03 Kubatur öffnen</a></div>'
            + _schritte(d.get("schritte") or [], zu=True) + fuss())


# Design-Release A1, Vorlage „Ergebnis“: Kopf mit Aktionen, Stationskopf,
# „Nächster Schritt“. Kein Preis als Erstes (Gründer 21.11.2026): der Preis
# bleibt in der Ansicht Erweitern/Neubau, wo er bisher stand.
AUSKUNFT_STIL = """<style>
.auskunft-kopf{display:flex;justify-content:space-between;align-items:flex-end;gap:16px 24px;flex-wrap:wrap;margin:0 0 8px}
.auskunft-kopf .u{margin:0}
.auskunft-aktionen{display:flex;gap:10px;flex-wrap:wrap;margin:0}
a.knopf,a.knopf-leise{display:inline-flex;align-items:center;min-height:44px;padding:0 1.4rem;border-radius:100px;
  text-decoration:none;font-weight:600;white-space:nowrap}
a.knopf{background:var(--accent);color:var(--bg)}
a.knopf-leise{border:1px solid var(--rand-bedien);color:var(--fg)}
.station-kopf{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;
  border-top:1px solid var(--border);margin:28px 0 16px;padding-top:20px}
.station-kopf h2{font-size:28px;line-height:1.2;text-transform:none;letter-spacing:-.01em;color:var(--fg);margin:0}
.station-kopf h2 .nr{font:400 14px var(--font-mono);color:var(--accent-hover);margin-right:8px}
.station-kopf .u{margin:0;font-size:14px}
.naechster{display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap;
  background:var(--accent-tint);border-radius:12px;padding:18px 22px;margin:28px 0 8px}
.naechster p{margin:0}
</style>"""


def kennwerte_verweis(ordner: Path, k: str) -> str:
    """Wo die Kennwerte jetzt stehen: auf der 3D-Seite, neben „Lohnt sich das?“."""
    d = json.loads((ordner / "machbarkeit.json").read_text())
    if d.get("vorfuehrung"):
        return ""
    hat = (ordner / "kalkulation.k2.json").exists()
    text = "Kennwerte ändern" if hat else "Kennwerte eintragen — dann kommt eine Zahl heraus"
    return (f'<p><a href="/kubatur/{_e(k)}#{KW.ANKER}">{_e(text)}</a> '
            f'<span class="u">auf der Seite Entwurf, wo der Grundstückspreis entsteht.</span></p>')


# ---------------------------------------------------------------- Handler ---

class Griff(BaseHTTPRequestHandler):
    wurzel = Path(".").resolve()
    kalkulation: Path | None = None
    oeffentlich = False
    verfall_stunden: float | None = None
    tls_davor = True
    warteschlange_max = 0
    cache: Path | None = None
    # Baustein A (Luftbild) erst im zweiten Veröffentlichungsschritt
    # (Gründer 08.11.2026; Rechtstexte v0.7 „[nur mit Baustein A]“). Aus,
    # solange --luftbild fehlt: keine Route, kein Bild in Karte und 3D-Seite.
    luftbild = False
    zeitgrenze: float | None = None
    betreiber: dict | None = None
    # #144: die Einführung auf der Startseite erst nach der Textprüfung durch
    # Chat 01 — bis dahin aus, auch wenn der Code schon auf dem Server liegt.
    einfuehrung = False
    # Kontaktformular (T8): an nur mit vollständiger Einrichtung (mail.yaml)
    # UND wenn die Datenschutzerklärung das Formular nennt (siehe main).
    kontakt: "KO.Versand | None" = None
    kontakt_grund = "nicht eingerichtet"
    marke = KO.Marke()
    grenze = KO.Grenze()
    server_version = "firn-machbarkeit"

    def log_message(self, format, *args):        # noqa: A002 — Signatur der Basis
        # Oeffentlich wird der Weg nicht mitgeschrieben. Die Laufkennungen sind
        # zwar zufaellig, aber ein Protokoll, das Wege enthaelt, ist eine
        # Datenhaltung, die niemand beschlossen hat — und die naechste Fassung
        # der Wege kann wieder sprechend sein.
        if self.oeffentlich:
            print(f"  {self.command} {args[1] if len(args) > 1 else ''}")
            return
        print(f"  {self.address_string()} {format % args}")

    # ------------------------------------------------------------ Sitzung ---

    def _sitzung(self) -> str | None:
        """Die Sitzung dieses Besuchers — oertlich immer dieselbe."""
        if not self.oeffentlich:
            return None
        return sitzung_aus_keksen(self.headers.get("Cookie"))

    def _wurzel(self, sitzung: str | None) -> Path:
        if not self.oeffentlich:
            return self.wurzel
        if sitzung is None:
            raise Unbekannt()
        return self.wurzel / f"s-{sitzung}"

    def _keks(self, sitzung: str) -> str:
        teile = [f"{SITZUNGSKEKS}={sitzung}", "Path=/", "HttpOnly", "SameSite=Lax"]
        if self.tls_davor:
            teile.append("Secure")
        dauer = int((self.verfall_stunden or 24) * 3600)
        teile.append(f"Max-Age={dauer}")
        return "; ".join(teile)

    def _muss_geben(self, wurzel: Path, k: str) -> None:
        """Gibt es diesen Lauf in dieser Sitzung? Sonst gibt es ihn nicht.

        Maßgeblich ist allein der Ordner (#196, 196.0). Bis zum 15.11.2026
        galt ein Lauf auch, solange sein Eintrag in LAEUFE stand — der Eintrag
        verfiel aber nie, und nach dem Verfall des Ordners blieb die Laufseite
        mit der Adresse aus dem Speicher abrufbar. Ein Rennen gibt es nicht:
        `starte` und `starte_vorfuehrung` legen den Ordner an, bevor sie die
        Kennung zurückgeben.
        """
        if not (wurzel / k).is_dir():
            raise Unbekannt()

    def _sende(self, inhalt: str | bytes, typ: str = "text/html; charset=utf-8",
               code: int = 200, keks: str | None = None,
               weitere: dict[str, str] | None = None) -> None:
        # Design-Release A1: jede Seite bekommt denselben Kopf (rahmen.py).
        if isinstance(inhalt, str) and typ.startswith("text/html"):
            inhalt = RA.einkleiden(inhalt)
        roh = inhalt.encode("utf-8") if isinstance(inhalt, str) else inhalt
        self.send_response(code)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(roh)))
        # Eine oertliche Auskunft gehoert in keinen fremden Rahmen und in keine
        # fremde Seite.
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        # Erprobungsbetrieb: nicht indexierbar (DR-0027 Nachtrag (V) Ziff. 4).
        # Öffentlich an jeder Antwort, nicht nur an Seiten.
        if self.oeffentlich:
            self.send_header("X-Robots-Tag", "noindex, nofollow")
        if keks:
            self.send_header("Set-Cookie", keks)
        # Zweite Sicherung (F 3, 15.11.2026): Dass der Browser nichts von
        # fremden Servern lädt, lag bis hierher allein am Code der Seiten.
        # Die Policy sagt es dem Browser selbst. 'unsafe-inline' bleibt nötig
        # (die Seiten tragen ihr Skript und ihre Stile in sich) — sie schützt
        # also vor fremden Hosts, nicht vor eingeschleustem Inline-Skript.
        if typ.startswith("text/html"):
            self.send_header("Content-Security-Policy", CSP)
        # Nichts aus einer Sitzung in einen Zwischenspeicher: Seiten, Stand,
        # Export und Renderpaket tragen Anschrift oder Lage. Wer ausdrücklich
        # cachen darf (Schrift, deck.gl, Luftbild-Kachel), sagt es selbst.
        weitere = dict(weitere or {})
        weitere.setdefault("Cache-Control", "no-store")
        for name, wert in weitere.items():
            self.send_header(name, wert)
        self.end_headers()
        self.wfile.write(roh)

    def _gefuehrt(self, inhalt: str, k: str | None, aktiv: str, wurzel: Path | None = None,
                  **rest) -> None:
        """Eine Seite des Ablaufs, mit Schrittleiste und Rückmeldeweg (#143, #145).

        Die eine Stelle, an der die Leiste in eine Seite kommt — für die vom
        Server gebauten genauso wie für die Dateien im Laufordner.
        """
        b = self.betreiber or {}
        fassung = ((FA.lies().get("repos") or {}).get("stack-suite") or {}).get("commit")
        rueck = FU.rueckmeldung(bool(self.kontakt) or bool(b.get("email")))
        bereit = k is None or (wurzel is not None and auskunft_fertig(wurzel / k))
        self._sende(FU.einhaengen(inhalt, erprobung_html() + FU.leiste(k, aktiv, rueck, bereit)),
                    **rest)

    def _kontakt(self, roh: bytes) -> None:
        """Eine Nachricht annehmen und in derselben Anfrage weiterleiten (T8).

        Nichts wird geschrieben: kein Ordner, kein Keks, keine Zeile mit
        Inhalt. Ins Protokoll geht nur Methode und Status (log_message) und
        im Fehlerfall die Art des Fehlers, nie Adresse, Name oder Text.
        """
        if not self.kontakt:
            self._sende(kontaktseite(), code=404)
            return
        if len(roh) > KO.KOERPER_HOECHSTENS:
            self._sende(kontaktseite(KO_MELDUNG_ZU_LANG), code=413)
            return
        felder = urllib.parse.parse_qs(roh.decode("utf-8", "replace"))
        werte = {n: (felder.get(n) or [""])[0] for n in ("anlass", "email", "name", "nachricht")}
        if (felder.get(KO.KOEDER) or [""])[0]:
            # Ein Programm hat das unsichtbare Feld gefüllt. Es bekommt
            # dieselbe Antwort wie ein Mensch, aber es wird nichts gesendet.
            self._sende(kontaktseite(gesendet=True))
            return
        if not self.marke.gilt((felder.get("marke") or [""])[0]):
            self._sende(kontaktseite(KT.KONTAKT_ABGELAUFEN, werte), code=400)
            return
        daten, meldung = KO.pruefen(felder)
        if daten is None:
            self._sende(kontaktseite(meldung, werte), code=400)
            return
        if not self.grenze.darf(self._besucher()):
            self._sende(kontaktseite(KT.KONTAKT_ZU_VIELE.format(email=kontakt_email()), werte),
                        code=429)
            return
        fassung = ((FA.lies().get("repos") or {}).get("stack-suite") or {}).get("commit")
        try:
            self.kontakt.senden(daten, fassung)
        except KO.KontaktFehler as fehler:
            # Die Meldungen von KontaktFehler sind fest und ohne Inhalt.
            print(f"  Kontakt: {fehler}")
            self._sende(kontaktseite(KT.KONTAKT_FEHLER.format(email=kontakt_email()), werte),
                        code=502)
            return
        self._sende(kontaktseite(gesendet=True))

    def _besucher(self) -> str:
        """Die Adresse des Besuchers für die Grenze — hinter nginx aus
        X-Real-IP, sonst die Gegenstelle. Sie wird nur gehasht gezählt."""
        if self.client_address[0] == "127.0.0.1" and self.headers.get("X-Real-IP"):
            return self.headers["X-Real-IP"]
        return self.client_address[0]

    def _datei(self, pfad: Path, typ: str = "text/html; charset=utf-8") -> None:
        if not pfad.exists():
            self._sende("<h1>nicht gefunden</h1>", code=404)
            return
        self._sende(pfad.read_bytes(), typ)

    def do_GET(self) -> None:                                    # noqa: N802
        weg = urllib.parse.urlparse(self.path).path
        sitzung = self._sitzung()
        try:
            if weg == "/":
                # Die Startseite kommt ohne Sitzung aus und gibt keine aus:
                # das Cookie entsteht erst beim ersten Absenden (Rechnen,
                # Vorführung), wenn jemand den Dienst wirklich wünscht
                # (Chat 01, 21.11.2026, § 3). Öffentlich braucht die Seite
                # keinen Ordner (startseite_oeffentlich).
                # P1: öffentlich ohne Reiterleiste und ohne Balken oben —
                # der Erprobungssatz steht fest am unteren Rand.
                if self.oeffentlich:
                    self._sende(startseite_oeffentlich())
                    return
                self._gefuehrt(startseite(self._wurzel(sitzung)), None, "adresse")
                return
            if weg == "/so-funktioniert-es":
                # Ohne Sitzung wie die Rechtstexte: nur Text, kein Keks.
                self._gefuehrt(so_funktioniert_es(), None, "adresse")
                return
            if weg in ("/deck.gl.min.js", "/kubatur/deck.gl.min.js"):
                # Die 3D-Seite liegt unter /kubatur/<lauf>, ein relativer
                # Skriptpfad landet also bei /kubatur/deck.gl.min.js — und dort
                # ist er keine gueltige Laufkennung. Die Bibliothek bekommt
                # deshalb einen eigenen, absoluten Weg. Der zweite Weg faengt
                # Seiten ab, die ausserhalb des Servers erzeugt wurden
                # (machbarkeit.py --interaktiv) und die Bibliothek relativ
                # laden. `nosniff` ist gesetzt, also muss der Typ stimmen,
                # sonst laedt der Browser sie nicht. Sie haengt vor der
                # Sitzungspruefung: eine Bibliothek ist keine Auskunft.
                # Ein Tag im Zwischenspeicher (öffentliche Bibliothek, kein
                # Bezug zu einer Sitzung); ohne Angabe gälte no-store aus
                # _sende, und jede 3D-Seite lüde 1,6 MB neu.
                pfad = HIER / "vendor" / "deck.gl.min.js"
                if not pfad.exists():
                    self._sende("<h1>nicht gefunden</h1>", code=404)
                    return
                self._sende(pfad.read_bytes(), "text/javascript; charset=utf-8",
                            weitere={"Cache-Control": "public, max-age=86400"})
                return
            if weg == ST.SCHRIFT_WEG:
                # Die Markenschrift vom eigenen Server (Stufe 1, D2; DR-0012:
                # kein Aufruf an Dritte). Vor der Sitzungspruefung: eine Schrift
                # ist keine Auskunft. Ein Jahr im Zwischenspeicher, sie aendert
                # sich nur mit einer neuen Datei.
                pfad = HIER / ST.SCHRIFT_DATEI
                if not pfad.exists():
                    self._sende("<h1>nicht gefunden</h1>", code=404)
                    return
                self._sende(pfad.read_bytes(), "font/woff2",
                            weitere={"Cache-Control": "public, max-age=31536000, immutable"})
                return
            if weg == "/robots.txt":
                # Erprobungsbetrieb: keine Suchmaschine (DR-0027 Nachtrag (V)).
                self._sende("User-agent: *\nDisallow: /\n", "text/plain; charset=utf-8")
                return
            if weg in ("/fassung", "/version"):
                # Welche Fassung laeuft hier? Vor der Sitzungspruefung und
                # ohne Keks: diese Frage stellt man, wenn man gerade NICHT
                # weiss, ob man an der richtigen Maschine steht — und dann
                # ist eine Weiterleitung auf die Startseite keine Antwort.
                # `/version` steht daneben, weil genau das jeder zuerst
                # eintippt. Der Inhalt ist K1 (Commit-Kurzhashes zweier
                # oeffentlicher Repositorien, ein Zeitpunkt, Zahlen) und
                # traegt ausdruecklich keine Pfade.
                self._sende(json.dumps(FA.lies(), ensure_ascii=False, indent=1),
                            "application/json; charset=utf-8")
                return
            if weg == "/kontakt":
                # Wie das Impressum vor der Sitzung: das Formular setzt keinen
                # Keks voraus und gibt keinen aus (T8, B 2 b).
                anlass = (urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                          .get("anlass") or ["frage"])[0]
                self._sende(kontaktseite(werte={"anlass": anlass}))
                return
            if weg.lstrip("/") in RT.SEITEN:
                # Vor der Sitzungspruefung: ein Impressum ist keine Auskunft
                # und darf keinen Keks voraussetzen.
                self._sende(rechtsseite(weg.lstrip("/")))
                return
            w = self._wurzel(sitzung)
            if weg.startswith("/kennwerte/"):
                # Seit 21.11.2026 kein eigener Schritt: die Kennwerte stehen auf
                # der 3D-Seite. Der alte Weg führt dorthin (kein toter Link).
                k = sicher(weg[11:])
                self._muss_geben(w, k)
                self.send_response(303)
                self.send_header("Location", f"/kubatur/{k}#{KW.ANKER}")
                self.end_headers()
            elif weg.startswith("/lauf/"):
                k = sicher(weg[6:])
                self._muss_geben(w, k)
                self._gefuehrt(laufseite(k, w), k, "auskunft", w)
            elif weg.startswith("/stand/"):
                k = sicher(weg[7:])
                self._muss_geben(w, k)
                with SPERRE:
                    lauf = LAEUFE.get(_schluessel(w, k),
                                      {"zustand": "unbekannt", "schritte": []})
                    stand = {"zustand": lauf["zustand"],
                             "schritte": _schritte_fuer_aussen(lauf.get("schritte", []))}
                stand["platz"] = platz(_schluessel(w, k))
                self._sende(json.dumps(stand, ensure_ascii=False),
                            "application/json; charset=utf-8")
            elif weg.split("/")[1] in ("kubatur", "renderpaket", "seite"):
                art, k = weg[1:].split("/", 1)
                k = sicher(k)
                datei = w / k / ("machbarkeit.html" if art == "seite" else "kubatur.html")
                if not datei.exists():
                    self._sende("<h1>nicht gefunden</h1>", code=404)
                    return
                self._gefuehrt(datei.read_text(encoding="utf-8"), k,
                               {"seite": "auskunft"}.get(art, art), w)
            elif weg.startswith("/voranfrage/"):
                k = sicher(weg[12:])
                self._muss_geben(w, k)
                self._gefuehrt(voranfrageseite(w / k), k, "voranfrage", w)
            elif weg.startswith("/bericht/"):
                k = sicher(weg[len("/bericht/"):])
                self._muss_geben(w, k)
                if not auskunft_fertig(w / k):
                    self._sende("<h1>nicht gefunden</h1>", code=404)
                    return
                self._gefuehrt(berichtseite(k), k, "bericht", w)
            elif weg.startswith("/luftbild/"):
                # Luftbild (Stufe 1, A2): nur Kacheln, die ein Lauf dieser
                # Sitzung braucht, nie für einen erfundenen Ort, nie ein
                # Ausschnitt (luftbild.py). Kein Durchreicher für Fremde.
                if not Griff.luftbild:
                    raise Unbekannt()
                k, _, rest = weg[len("/luftbild/"):].partition("/")
                k = sicher(k)
                self._muss_geben(w, k)
                try:
                    kontext = json.loads((w / k / "kontext.json").read_text(encoding="utf-8"))
                    erlaubt = LB.kacheln_fuer(kontext)
                    lb_cache = self.cache
                    if rest == "info":
                        metas = [LB.info(e0, n0, lb_cache) for e0, n0 in erlaubt]
                        self._sende(json.dumps({"hinweis": LB.hinweis(metas)}, ensure_ascii=False),
                                    "application/json; charset=utf-8")
                        return
                    # Nur eine Nummer dieses Laufs; die Lage kennt nur der
                    # Server (keine Koordinate im Pfad, also im Fehlerprotokoll).
                    if rest == LB.UEBERSICHT_WEG:
                        bild = LB.hole_uebersicht(*LB.uebersicht_fuer(kontext), lb_cache)
                    else:
                        bild, _ = LB.hole(*LB.aus_weg(erlaubt, rest), lb_cache)
                except (OSError, ValueError, LB.KeinLuftbild):
                    self._sende("<h1>nicht gefunden</h1>", code=404)
                    return
                self._sende(bild, "image/jpeg",
                            weitere={"Cache-Control": "private, max-age=86400"})
            else:
                self._sende("<h1>nicht gefunden</h1>", code=404)
        except Unbekannt:
            self._sende("<h1>nicht gefunden</h1>", code=404)
        except ValueError:
            self._sende("<h1>unzulaessige Kennung</h1>", code=400)
        except BaseException:
            # Ohne das hier laesst der Server die Verbindung fallen, und der
            # Browser zeigt nichts an — die unbrauchbarste aller Fehlermeldungen.
            # Ins Protokoll geht nur Typ und Ort: der Meldungstext kann einen
            # Dateipfad und damit eine Adresse enthalten (siehe `fehlerspur`).
            print("  Fehler: " + fehlerspur(self.oeffentlich))
            self._sende("<h1>Fehler im Werkzeug</h1><p>Die Anfrage konnte nicht "
                        "beantwortet werden. Der Grund steht im Protokoll des "
                        "Servers.</p>", code=500)

    def do_POST(self) -> None:                                   # noqa: N802
        weg = urllib.parse.urlparse(self.path).path
        laenge = int(self.headers.get("Content-Length") or 0)
        if laenge > 8 << 20:
            self._sende("<h1>zu gross</h1>", code=413)
            return
        roh = self.rfile.read(laenge)
        if weg == "/kontakt":
            # Vor der Sitzung: das Formular legt keine an (T8).
            self._kontakt(roh)
            return
        sitzung = self._sitzung()
        neuer_keks = None
        if self.oeffentlich and sitzung is None:
            # Wer ohne Sitzung abschickt, hat keine Cookies bekommen oder
            # keine angenommen. Eine neue anzulegen ist richtig; sie stumm zu
            # verschlucken waere ein Formular, das nichts tut.
            sitzung = sitzung_neu()
            neuer_keks = self._keks(sitzung)
        try:
            w = self._wurzel(sitzung)
            if weg == "/auskunft" and haekchen_fehlt(self.oeffentlich, roh):
                # Ohne Häkchen startet kein Lauf (DR-0027 (IX) Ziff. 1). Nichts
                # wird gemerkt, nichts protokolliert (Ziff. 3).
                self._sende(startseite(w, KT.HAEKCHEN_FEHLT), code=400, keks=neuer_keks)
                return
            if weg == "/auskunft":
                felder = urllib.parse.parse_qs(roh.decode("utf-8"))
                adresse = (felder.get("adresse") or [""])[0].strip()
                if not adresse:
                    self._sende(startseite(w, "Bitte eine Adresse eingeben."),
                                keks=neuer_keks)
                    return
                k = starte(w, adresse, self.kalkulation, self.oeffentlich,
                           self.warteschlange_max, self.cache, self.zeitgrenze)
                self.send_response(303)
                self.send_header("Location", f"/lauf/{k}")
                if neuer_keks:
                    self.send_header("Set-Cookie", neuer_keks)
                self.end_headers()
            elif weg.startswith("/los/"):
                # U2.1: Stufe 2. Kein zweites Häkchen; den Ordner gibt es nur,
                # wenn /auskunft das Häkchen gesehen hat (_muss_geben).
                k = sicher(weg[5:])
                self._muss_geben(w, k)
                if zusammenfassung_bereit(w / k):
                    starte_rechnung(w, k, self.kalkulation, self.warteschlange_max,
                                    self.cache, self.zeitgrenze)
                self.send_response(303)
                self.send_header("Location", f"/lauf/{k}" + stellung_aus_vorhaben(roh))
                if neuer_keks:
                    self.send_header("Set-Cookie", neuer_keks)
                self.end_headers()
            elif weg == "/vorfuehrung":
                k = starte_vorfuehrung(w)
                self.send_response(303)
                self.send_header("Location", f"/lauf/{k}")
                if neuer_keks:
                    self.send_header("Set-Cookie", neuer_keks)
                self.end_headers()
            elif weg.startswith("/uebernehmen/"):
                k = sicher(weg[13:])
                self._muss_geben(w, k)
                self._uebernehmen(w, k, roh)
            elif weg.startswith("/modell/"):
                k = sicher(weg[8:])
                self._muss_geben(w, k)
                self._modell(w, k, roh,
                             urllib.parse.parse_qs(
                                 urllib.parse.urlparse(self.path).query))
            elif weg.startswith("/kennwerte/"):
                k = sicher(weg[11:])
                self._muss_geben(w, k)
                self._kennwerte(w, k, roh, neuer_keks)
            elif weg.startswith("/beispielrechnung/"):
                k = sicher(weg[18:])
                self._muss_geben(w, k)
                self._beispielrechnung(w, k, neuer_keks)
            else:
                self._sende("<h1>nicht gefunden</h1>", code=404)
        except Ueberlastet as voll:
            # 503 mit Retry-After ist die richtige Antwort und nicht 500: der
            # Dienst ist in Ordnung, er ist nur gerade voll.
            self._sende(startseite(self._wurzel(sitzung), str(voll)),
                        code=503, keks=neuer_keks, weitere={"Retry-After": "120"})
        except Unbekannt:
            self._sende("<h1>nicht gefunden</h1>", code=404)
        except ValueError:
            self._sende("<h1>unzulaessige Kennung</h1>", code=400)
        except BaseException:
            # Ohne das hier laesst der Server die Verbindung fallen, und der
            # Browser zeigt nichts an — die unbrauchbarste aller Fehlermeldungen.
            # Ins Protokoll geht nur Typ und Ort: der Meldungstext kann einen
            # Dateipfad und damit eine Adresse enthalten (siehe `fehlerspur`).
            print("  Fehler: " + fehlerspur(self.oeffentlich))
            self._sende("<h1>Fehler im Werkzeug</h1><p>Die Anfrage konnte nicht "
                        "beantwortet werden. Der Grund steht im Protokoll des "
                        "Servers.</p>", code=500)

    def _kennwerte(self, wurzel: Path, k: str, roh: bytes, keks=None) -> None:
        """Die ausgefuellte Kalkulationsgrundlage — und der Lauf noch einmal.

        Nur Schritt 8 rechnet wirklich neu; alles davor liegt im Ordner und
        wird als vorhanden gemeldet. Deshalb ist das hier kein zweiter Lauf,
        sondern der letzte Schritt des ersten.
        """
        ordner = wurzel / k
        if not (ordner / "machbarkeit.json").exists():
            self._sende("<h1>nicht gefunden</h1>", code=404)
            return
        if VF.ist_vorfuehrung(ordner):
            self._sende(laufseite(k, wurzel), keks=keks, code=409)
            return
        felder = urllib.parse.parse_qs(roh.decode("utf-8"), keep_blank_values=True)
        grundlage, maengel = KW.aus_formular(felder)
        if maengel:
            # Zurueck ins Formular, mit den Eingaben und den Gruenden. Eine
            # Zahl aus einem Tippfehler waere schlimmer als keine.
            self._kennwerte_zurueck(wurzel, k, felder, maengel, 400, keks)
            return
        # K2: hier stehen Preise. Der Dateiname sagt es, der Ordner verfaellt
        # mit der Sitzung, und ins Repo kommt davon nichts (DR-0012).
        kalk = ordner / "kalkulation.k2.json"
        kalk.write_text(json.dumps(grundlage, ensure_ascii=False, indent=1))
        adresse = ((LAEUFE.get(_schluessel(wurzel, k)) or {}).get("adresse")
                   or json.loads((ordner / "machbarkeit.json").read_text()).get("adresse"))
        try:
            e = M.rechne(adresse, ordner, {}, ordner / "grundstueck.geojson", False,
                         kalk, None, leise=True,
                         cache=self.cache, zeitgrenze=self.zeitgrenze)
        except BaseException as fehler:
            print("  Fehler: " + fehlerspur(self.oeffentlich))
            self._kennwerte_zurueck(wurzel, k, felder,
                                    [f"Die Rechnung ist gescheitert: {AG.oeffentlich(str(fehler))}"], 500, keks)
            return
        (ordner / "machbarkeit.json").write_text(json.dumps(e, ensure_ascii=False, indent=1))
        (ordner / "machbarkeit.html").write_text(M.seite(e, oeffentlich=OEFFENTLICH))
        _oberflaeche(ordner, k)
        with SPERRE:
            sch = _schluessel(wurzel, k)
            if sch in LAEUFE:
                LAEUFE[sch].update(zustand="fertig", schritte=e["schritte"], ergebnis=e)
        self.send_response(303)
        self.send_header("Location", f"/kubatur/{k}#wirtschaft")
        if keks:
            self.send_header("Set-Cookie", keks)
        self.end_headers()

    def _kennwerte_zurueck(self, wurzel: Path, k: str, felder: dict, maengel: list,
                           code: int, keks=None) -> None:
        """Zurück ins Formular auf der 3D-Seite, mit den Eingaben und den Gründen.

        Eine Zahl aus einem Tippfehler wäre schlimmer als keine. Ersetzt wird
        nur der Kennwerte-Block (KW.ANFANG … KW.ENDE) der erzeugten Seite.
        """
        ordner = wurzel / k
        datei = ordner / "kubatur.html"
        d = json.loads((ordner / "machbarkeit.json").read_text())
        neu = KW.block(k, d, (ordner / "kalkulation.k2.json").exists(), felder, maengel, BR.VERMERK)
        seite = datei.read_text(encoding="utf-8") if datei.exists() else ""
        if KW.ANFANG in seite and KW.ENDE in seite:
            a, rest = seite.split(KW.ANFANG, 1)
            seite = a + neu + rest.split(KW.ENDE, 1)[1]
        else:
            seite = KOPF.format(titel="Kennwerte") + neu + fuss()
        self._gefuehrt(seite, k, "kubatur", wurzel, code=code, keks=keks)

    def _beispielrechnung(self, wurzel: Path, k: str, keks=None) -> None:
        """Der Demonstrationsmodus (DR-0027 9.2) — nur auf Knopfdruck.

        Wie `_kennwerte`, aber mit den erfundenen Kennwerten aus
        beispielrechnung.py und ohne eine Datei in den Ordner zu legen: ein
        spaeterer Lauf ohne Knopfdruck findet keine Kalkulation und rechnet
        wieder nach Weg A.
        """
        ordner = wurzel / k
        if not (ordner / "machbarkeit.json").exists():
            self._sende("<h1>nicht gefunden</h1>", code=404)
            return
        if (ordner / "kalkulation.k2.json").exists():
            # Eigene Kennwerte werden nicht stillschweigend durch erfundene ersetzt.
            self._sende(laufseite(k, wurzel), keks=keks, code=409)
            return
        adresse = ((LAEUFE.get(_schluessel(wurzel, k)) or {}).get("adresse")
                   or json.loads((ordner / "machbarkeit.json").read_text()).get("adresse"))
        try:
            e = M.rechne(adresse, ordner, {}, ordner / "grundstueck.geojson", False,
                         None, None, leise=True, cache=self.cache,
                         zeitgrenze=self.zeitgrenze, beispielrechnung=True)
        except BaseException:
            print("  Fehler: " + fehlerspur(self.oeffentlich))
            self._sende(laufseite(k, wurzel), keks=keks, code=500)
            return
        (ordner / "machbarkeit.json").write_text(json.dumps(e, ensure_ascii=False, indent=1))
        (ordner / "machbarkeit.html").write_text(M.seite(e, oeffentlich=OEFFENTLICH))
        _oberflaeche(ordner, k)
        with SPERRE:
            sch = _schluessel(wurzel, k)
            if sch in LAEUFE:
                LAEUFE[sch].update(zustand="fertig", schritte=e["schritte"], ergebnis=e)
        self.send_response(303)
        self.send_header("Location", f"/kubatur/{k}#wirtschaft")
        if keks:
            self.send_header("Set-Cookie", keks)
        self.end_headers()

    def _modell(self, wurzel: Path, k: str, roh: bytes, frage: dict) -> None:
        """Das 3D-Modell als OBJ, geschrieben aus dem Stand auf dem Bildschirm.

        Bewusst NICHT ueber `/uebernehmen`: das rechnet die ganze Kette neu,
        dauert Minuten und aendert den Lauf. Wer ein Bild will, will kein
        neues Ergebnis. Die geschickte Studie wird deshalb auch nicht
        gespeichert — sie dient nur dieser einen Datei.

        Geschrieben wird von `export3d`, demselben Code, den der Prueflauf
        nachmisst. Ein zweiter Schreiber im Browser waere kuerzer und waere
        der dritte fuer dieselbe Datei.
        """
        ordner = wurzel / k
        if not (ordner / "kontext.json").exists():
            self._sende("unbekannte Auskunft", "text/plain; charset=utf-8", 404)
            return
        try:
            studie = json.loads(roh.decode("utf-8"))
            if studie.get("format") != "firn-kubatur-studie":
                raise ValueError("kein Studienformat")
            varianten = studie.get("varianten") or []
            if not varianten:
                raise ValueError("keine Varianten")
            nummer = int((frage.get("variante") or ["0"])[0])
            if not 0 <= nummer < len(varianten):
                raise ValueError(f"Variante {nummer} gibt es nicht")
            # Bestand zeigen oder weglassen ist keine Rechen-, sondern eine
            # Darstellungsfrage: Ergaenzung und Aufstockung brauchen ihn im
            # Bild, der Ersatzneubau nicht. Welcher Fall gilt, entscheidet
            # der Entwurf (DR-0029), nicht dieses Werkzeug — es gibt beide
            # Dateien heraus und schreibt in den Kopf, welche man hat.
            ohne_bestand = (frage.get("ohne-bestand") or ["0"])[0] not in ("", "0")
        except (ValueError, TypeError) as fehler:
            self._sende(f"unlesbare Studie: {AG.oeffentlich(str(fehler))}",
                        "text/plain; charset=utf-8", 400)
            return

        with tempfile.TemporaryDirectory() as t:
            ablage = Path(t)
            (ablage / "studie.json").write_text(
                json.dumps(studie, ensure_ascii=False), encoding="utf-8")
            ziel = ablage / "renderpaket.zip"
            befehl = [sys.executable, str(HIER / "export3d.py"),
                      "--kontext", str(ordner / "kontext.json"),
                      "--studie", str(ablage / "studie.json"),
                      "--variante", str(nummer),
                      "--paket", str(ziel)]
            # #150: schwaechste_herkunft kommt aus der Studie dieses Laufs.
            if (ordner / "machbarkeit.json").exists():
                befehl += ["--auskunft", str(ordner / "machbarkeit.json")]
            # #210 (c): der Laufordner trägt die Marke des Vorführlaufs (oder nicht).
            befehl += ["--lauf", str(ordner)]
            if ohne_bestand:
                befehl.append("--ohne-bestand")
            # Der Rechtsrahmen gehoert in den Beipackzettel: er bestimmt die
            # Geometrie, und wer modelliert, soll nicht darueber hinauslaufen.
            if (ordner / "planungsrecht.yaml").exists():
                befehl += ["--recht", str(ordner / "planungsrecht.yaml")]
            lauf = subprocess.run(befehl, cwd=HIER, capture_output=True, text=True)
            if lauf.returncode != 0 or not ziel.exists():
                # Der Text des Werkzeugs kann einen Pfad enthalten, und ein
                # Pfad kann eine Adresse sein (siehe `fehlerspur`).
                print("  Modell gescheitert: " + fehlerspur(self.oeffentlich))
                self._sende("Das Modell konnte nicht geschrieben werden.",
                            "text/plain; charset=utf-8", 500)
                return
            name = (f"renderpaket-{k[:8]}"
                    + ("-ohne-bestand" if ohne_bestand else "") + ".zip")
            if _ist_beispiel(ordner):
                name = BR.dateiname(name)
            self._sende(ziel.read_bytes(), "application/zip", weitere={
                "Content-Disposition": f'attachment; filename="{name}"'})

    def _uebernehmen(self, wurzel: Path, k: str, roh: bytes) -> None:
        """Die gestellte Bauhuelle kommt zurueck — und wird zur Entscheidung."""
        ordner = wurzel / k
        if not (ordner / "kontext.json").exists():
            self._sende(json.dumps({"fehler": "unbekannte Auskunft"}),
                        "application/json; charset=utf-8", 404)
            return
        try:
            studie = json.loads(roh.decode("utf-8"))
            if studie.get("format") != "firn-kubatur-studie":
                raise ValueError("kein Studienformat")
        except ValueError as fehler:
            self._sende(json.dumps({"fehler": f"unlesbare Studie: {AG.oeffentlich(str(fehler))}"}),
                        "application/json; charset=utf-8", 400)
            return
        (ordner / "kubatur.json").write_text(json.dumps(studie, ensure_ascii=False, indent=1))
        adresse = (LAEUFE.get(_schluessel(wurzel, k)) or {}).get("adresse")
        try:
            e = M.rechne(adresse, ordner, {}, ordner / "grundstueck.geojson", False,
                         self.kalkulation, None, leise=True,
                         cache=self.cache, zeitgrenze=self.zeitgrenze)
        except BaseException as fehler:
            # Review 30.11.2026, Fund 3: vorher `str(fehler)` roh.
            self._sende(json.dumps({"fehler": AG.oeffentlich(str(fehler))}),
                        "application/json; charset=utf-8", 500)
            return
        (ordner / "machbarkeit.json").write_text(json.dumps(e, ensure_ascii=False, indent=1))
        (ordner / "machbarkeit.html").write_text(
            M.seite(e, oeffentlich=OEFFENTLICH))
        _oberflaeche(ordner, k)
        ab = e["annahmen"]["abdeckung"]
        self._sende(json.dumps({
            "ok": True, "belegt": ab["belegt"], "gesamt": ab["eingangsgroessen"],
            "anteil": ab["anteil_belegt"],
            "grundstueck_max_eur": (e.get("antwort") or {}).get("grundstueck_max_eur"),
            "weiter": f"/lauf/{k}"}, ensure_ascii=False),
            "application/json; charset=utf-8")


CACHE_WAECHTER_TAKT_S = 24 * 3600


def cache_waechter(cache: Path | None, zuletzt: dict, jetzt: float | None = None) -> list[str]:
    """Einmal am Tag: im Gebietscache alles älter als 180 Tage ab Anlage löschen.

    Chat 01, 20.11.2026: B 3, B 6 und das Verarbeitungsverzeichnis sagen
    „bis zu 180 Tage“; bis dahin löschte nur das Budget. Läuft im
    Verfallswächter mit, beim Start einmal sofort.
    """
    jetzt = time.time() if jetzt is None else jetzt
    if cache is None or jetzt - zuletzt.get("t", 0.0) < CACHE_WAECHTER_TAKT_S:
        return []
    zuletzt["t"] = jetzt
    from sitecontext import kachelcache as KC
    return KC.Cache(cache).veraltetes_loeschen()


def _verfallswaechter(wurzel: Path, stunden: float, takt: float = 900.0) -> None:
    """Ein Faden, der aufraeumt — und beim Start einmal sofort."""
    zuletzt: dict = {}

    def runde():
        while True:
            try:
                alt = cache_waechter(Griff.cache, zuletzt)
                if alt:
                    print(f"  Gebietscache: {len(alt)} Datei(en) älter als 180 Tage gelöscht")
                weg = verfallen(wurzel, stunden)
                if weg:
                    print(f"  {len(weg)} Sitzung(en) verfallen und geloescht")
                n = laeufe_ohne_ordner_entfernen()
                if n:
                    print(f"  {n} Lauf/Laeufe ohne Ordner aus dem Speicher genommen")
                marken_aufraeumen(wurzel, stunden)
            except OSError as fehler:
                print(f"  Verfall nicht moeglich: {fehler}")
            time.sleep(takt)
    threading.Thread(target=runde, daemon=True).start()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--ordner", default="./auskuenfte",
                   help="wo die Auskuenfte liegen (Standard: ./auskuenfte)")
    p.add_argument("--kalkulation", help="Kalkulationsgrundlage (K2) fuer alle Laeufe")
    p.add_argument("--port", type=int, default=8421)
    p.add_argument("--oeffnen", action="store_true",
                   help="den Browser gleich auf die Startseite schicken")
    p.add_argument("--oeffentlich", action="store_true",
                   help="Betrieb fuer mehrere Besucher: Sitzungstrennung, zufaellige "
                        "Laufkennungen, keine Adresse in Weg oder Protokoll. "
                        "Gehoert hinter einen Reverse Proxy mit TLS")
    p.add_argument("--verfall", type=float, metavar="STUNDEN", default=None,
                   help="Sitzungen samt Ordner nach dieser Zeit loeschen "
                        "(oeffentlich: Standard 24; oertlich: aus)")
    p.add_argument("--arbeiter", type=int, default=2, metavar="N",
                   help="wie viele Laeufe gleichzeitig rechnen (Standard 2). Mehr "
                        "hilft nicht: ein Lauf ist platten- und speichergebunden")
    p.add_argument("--warteschlange", type=int, default=20, metavar="N",
                   help="wie viele Anfragen hoechstens warten duerfen (Standard 20, "
                        "0 = unbegrenzt). Ist sie voll, sagt der Server 503 statt ein "
                        "Versprechen abzugeben, das er nicht haelt")
    p.add_argument("--zeitgrenze", type=float, default=None, metavar="SEKUNDEN",
                   help="Zeitgrenze je Schritt eines Laufs (oeffentlich: Standard 300; "
                        "oertlich: aus)")
    p.add_argument("--einfuehrung", action="store_true",
                   help="Einführung und Entwicklungsstand auf der Startseite zeigen (#144) — "
                        "erst nach der Textprüfung durch Chat 01")
    p.add_argument("--betreiber", metavar="DATEI",
                   help="Angaben fuer Impressum und Datenschutzerklaerung "
                        "(rechtstexte.py --vorlage)")
    p.add_argument("--cache", metavar="ORDNER",
                   help="Gebietscache fuer LoD2- und DGM-Kacheln. Ohne Angabe "
                        "<ordner>/_kacheln; --ohne-cache schaltet ihn ab")
    p.add_argument("--luftbild", action="store_true",
                   help="Baustein A: Luftbild in Karte und 3D-Seite (Abruf beim WMS "
                        "nw_dop über den Gebietscache). Ohne diese Angabe aus — erster "
                        "Veröffentlichungsschritt, Gründer 08.11.2026")
    p.add_argument("--kontakt", metavar="MAIL_YAML",
                   help="Kontaktformular (T8): Einrichtung für den Versand über "
                        "Microsoft Graph, z. B. /var/lib/firn/mail.yaml. Ohne sie, "
                        "unvollständig oder wenn die Datenschutzerklärung das "
                        "Formular nicht nennt: kein Formular, nur die E-Mail-Adresse")
    p.add_argument("--ohne-cache", action="store_true",
                   help="keinen Gebietscache benutzen — jeder Lauf laedt seine "
                        "Kacheln selbst")
    p.add_argument("--ohne-tls", action="store_true",
                   help="den Sitzungskeks ohne Secure setzen — nur zum Ausprobieren "
                        "auf dem eigenen Rechner, nie im Betrieb")
    p.add_argument("--loesche-lauf", metavar="KENNUNG",
                   help="die Sitzung zu dieser Laufkennung samt Ordner löschen und enden "
                        "(#196; am Server über org/infra/machbarkeit/loeschen.sh)")
    p.add_argument("--loesche-alle", action="store_true",
                   help="alle Sitzungen löschen und enden — nur bei angehaltenem Dienst "
                        "(abschalten.sh --loeschen)")
    args = p.parse_args(argv)

    if args.loesche_lauf is not None or args.loesche_alle:
        # Ein Befehl, kein Dienst. Die Ausgabe nennt nie eine Adresse.
        wurzel = Path(args.ordner)
        if args.loesche_alle:
            uebrig = loesche_alle(wurzel)
            print(f"{uebrig} Sitzungen übrig")
            return 0 if uebrig == 0 else 1
        try:
            n = loesche_lauf(wurzel, args.loesche_lauf.strip().lower())
        except ValueError as fehler:
            print(f"abgewiesen: {fehler}")
            return 2
        except OSError as fehler:
            print(f"FEHLER: {fehler} — bitte am Server nachsehen")
            return 1
        print("gelöscht" if n else "nicht gefunden (abgelaufen oder nie da)")
        return 0 if n else 3

    # Unter systemd geht die Ausgabe in eine Pipe, und Python puffert dann
    # blockweise: das Protokoll erschiene in 4-KB-Schueben statt zeilenweise.
    # Ein Dienstprotokoll, das man nicht mitlesen kann, ist keins.
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, OSError):
        pass

    global OEFFENTLICH
    OEFFENTLICH = args.oeffentlich
    Griff.oeffentlich = args.oeffentlich
    # Wer den Dienst betreibt, steht neben dem Dienst und nicht im Code: die
    # Software ist quelloffen, also betreibt sie irgendwann jemand anders.
    Griff.betreiber = RT.lade(args.betreiber) if args.betreiber else None
    Griff.einfuehrung = args.einfuehrung
    _ke, Griff.kontakt_grund = KO.lade(args.kontakt)
    if _ke and "Kontaktformular" not in RT.SEITEN["datenschutz"][1](Griff.betreiber or {}):
        # Ein Formular, das die Datenschutzerklärung nicht beschreibt, ginge
        # dem Rechtstext voraus — der Text kommt zuerst (Chat 01).
        _ke, Griff.kontakt_grund = None, "Datenschutzerklärung nennt das Kontaktformular nicht"
    Griff.kontakt = KO.Versand(_ke) if _ke else None
    Griff.tls_davor = args.oeffentlich and not args.ohne_tls
    Griff.verfall_stunden = (args.verfall if args.verfall is not None
                             else (24.0 if args.oeffentlich else None))
    if args.verfall is not None and not args.oeffentlich:
        # Oertlich ist der Arbeitsordner ein Archiv. Etwas darin nach Ablauf zu
        # loeschen waere kein Datenschutz, sondern Datenverlust.
        raise SystemExit("--verfall gilt nur mit --oeffentlich. Oertlich ist der "
                         "Arbeitsordner ein Archiv; dort wird nichts geloescht.")

    # Ohne die mitgelieferte Bibliothek faellt die Oberflaeche auf das CDN
    # zurueck (oberflaeche.py, DECKGL_CDN). Oertlich ist das bequem.
    # Oeffentlich waere es eine Uebermittlung der IP-Adresse jedes Besuchers
    # an einen Dritten — still, weil niemand es merkt, ausser er liest den
    # Quelltext der Seite. Die Datenschutzerklaerung sagt "nichts von fremden
    # Servern"; damit das eine Eigenschaft bleibt und keine Betriebsannahme,
    # startet der oeffentliche Dienst ohne sie gar nicht erst.
    if args.oeffentlich and not (HIER / "vendor" / "deck.gl.min.js").exists():
        raise SystemExit(
            f"--oeffentlich ohne {HIER / 'vendor' / 'deck.gl.min.js'}.\n"
            f"  Ohne diese Datei laedt der Browser jedes Besuchers deck.gl von\n"
            f"  cdn.jsdelivr.net — eine Uebermittlung an einen Dritten, die\n"
            f"  weder in der Datenschutzerklaerung steht noch stehen soll.\n"
            f"  Holen:  siehe {HIER / 'vendor' / 'HOLEN.md'}\n"
            f"  Oertlich (ohne --oeffentlich) ist der Rueckfall unbedenklich.")

    Griff.wurzel = Path(args.ordner).resolve()
    Griff.wurzel.mkdir(parents=True, exist_ok=True)
    Griff.warteschlange_max = max(0, args.warteschlange)
    Griff.zeitgrenze = (args.zeitgrenze if args.zeitgrenze is not None
                        else (300.0 if args.oeffentlich else None))
    # Der Cache liegt bewusst **neben** den Sitzungen und nicht darin: er ist
    # K1 und gebietsbezogen, die Sitzungen sind K2 und verfallen. Der Name
    # beginnt nicht mit "s-", der Verfall fasst ihn also nie an.
    Griff.luftbild = bool(args.luftbild)
    Griff.cache = None
    if not args.ohne_cache:
        Griff.cache = (Path(args.cache).resolve() if args.cache
                       else Griff.wurzel / "_kacheln")
        Griff.cache.mkdir(parents=True, exist_ok=True)
    # Lieber jetzt eine klare Ansage als bei jedem Lauf ein gescheiterter
    # Schritt 8, dessen Ursache drei Zeilen weiter unten steht.
    Griff.kalkulation = None
    if args.kalkulation:
        kalk = Path(args.kalkulation).resolve()
        if not kalk.exists():
            raise SystemExit(
                f"{kalk} gibt es nicht.\n"
                f"  Eine Vorlage anlegen:  python3 {HIER / 'residualwert.py'} --vorlage "
                f"> {kalk}\n"
                f"  Ohne Kalkulationsgrundlage laeuft alles bis zur maximalen Bebauung; "
                f"der Preis bleibt offen.")
        Griff.kalkulation = kalk.resolve()

    # Ausdruecklich nur die Rueckadresse: dieser Server hat keine Anmeldung,
    # und die Auskuenfte darin sind K2.
    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), Griff)
    except OSError as fehler:
        raise SystemExit(f"Port {args.port} laesst sich nicht belegen: {fehler}\n"
                         f"  Laeuft schon ein Server? Sonst --port 8422 nehmen.")
    adresse = f"http://127.0.0.1:{args.port}"
    print(f"Machbarkeit — {adresse}")
    print(f"  Auskuenfte in {Griff.wurzel.resolve()}")
    print(f"  Kalkulation : {Griff.kalkulation or 'keine — dann fehlt der Preis'}")
    if Griff.oeffentlich:
        print(f"  Betriebsart : oeffentlich — Sitzungstrennung, zufaellige Kennungen")
        print(f"  Verfall     : nach {Griff.verfall_stunden:g} Stunden, Ordner werden geloescht")
        if not Griff.tls_davor:
            print("  ACHTUNG     : Sitzungskeks ohne Secure (--ohne-tls). Nicht im Betrieb.")
        _verfallswaechter(Griff.wurzel, Griff.verfall_stunden)
    else:
        print("  Betriebsart : oertlich — ein Ordner je Adresse, nichts verfaellt")
    print(f"  Gebietscache: {Griff.cache or 'aus'}")
    print(f"  Luftbild    : {'an' if Griff.luftbild else 'aus (erster Veröffentlichungsschritt)'}")
    print(f"  Kontakt     : {'Formular an' if Griff.kontakt else 'aus — ' + Griff.kontakt_grund}")
    if Griff.oeffentlich:
        fehlt = RT.maengel(Griff.betreiber) if Griff.betreiber else ["alle"]
        print("  Rechtstexte : " + ("vollstaendig" if not fehlt else
              f"ACHTUNG — {len(fehlt)} Pflichtangabe(n) fehlen; der Fuss sagt "
              f"es auch dem Besucher (rechtstexte.py --pruefe)"))
    print(f"  Arbeiter    : {max(1, args.arbeiter)} gleichzeitig, Warteschlange "
          f"{Griff.warteschlange_max or 'unbegrenzt'}"
          + (f", Zeitgrenze {Griff.zeitgrenze:.0f} s je Schritt"
             if Griff.zeitgrenze else ""))
    # Die Bindeadresse ist 127.0.0.1 — auch im oeffentlichen Betrieb, dort
    # stellt nginx zu. "Nur auf diesem Rechner erreichbar" stimmt fuer den
    # Port und ist als Satz trotzdem falsch: der Dienst ist aus dem Netz
    # erreichbar, und wer das Protokoll liest, um genau das zu pruefen, liest
    # dort das Gegenteil. Derselbe Fehler stand vorher im Seitenfuss.
    if Griff.oeffentlich:
        print("  Lauscht auf 127.0.0.1; nach aussen stellt der Reverse Proxy "
              "zu. Beenden: systemctl stop machbarkeit.")
    else:
        print("  Nur auf diesem Rechner erreichbar. Beenden mit Strg-C.")
    arbeiter_starten(args.arbeiter)
    if args.oeffnen:
        import webbrowser
        threading.Timer(0.4, webbrowser.open, (adresse,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nbeendet")
    return 0


if __name__ == "__main__":
    sys.exit(main())
