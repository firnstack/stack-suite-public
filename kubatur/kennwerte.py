"""Die Kalkulationsgrundlage im Browser ausfüllen.

Ohne Kennwerte gibt es keinen tragbaren Grundstückspreis — der Dienst sagt
das seit dem ersten Tag ehrlich („noch nicht beantwortet, es fehlen Erlös-
und Kostenkennwerte"), aber er ließ keinen Weg, es zu ändern. Wer die Zahlen
hat, musste eine YAML-Datei neben den Dienst legen. Das können genau die
Leute nicht, für die das Werkzeug gebaut ist.

Drei Entscheidungen stecken in diesem Modul:

**Leere Felder, keine Vorschläge — auch kein Platzhaltertext.** Ein
vorbelegtes Feld wird übernommen, nicht geprüft, und trägt danach die
Autorität einer Zahl, die niemand gesetzt hat. Das gilt auch für ein
graues „z. B. 78" im Feld: es ist ein Vorschlag, und es wird abgeschrieben.
Kein Feld dieses Formulars trägt eine Beispielzahl. Wo ein Wert schon
amtlich belegt ist (Verkaufspreis aus den Grundstücksmarktdaten, Baukosten
aus den NHK), steht er als *Hinweis* daneben und nicht *im* Feld: dann ist
das Eintragen eine Entscheidung gegen eine belegte Zahl und sieht auch so
aus.

**Eine Größenordnung nur mit ihrer Quelle.** Ein Werkzeug, dessen
Verkaufsargument Herkunftsführung heißt, darf nicht nebenbei „üblich sind
3 bis 6 %" behaupten und die Frage offen lassen, wer das sagt. Wo es eine
belegbare Spanne gibt, steht sie mit der Fundstelle da (Wohnflächenanteil:
BKI; Baunebenkosten: Anlage 4 ImmoWertV). Wo es keine gibt, steht
stattdessen, welche Unterlage die Frage beantwortet — ein
Baugrundgutachten, ein Maklervertrag, ein Notariat.

**Die Herkunft hebt sich durch einen Beleg, nicht durch ein Häkchen.** Jedes
Feld hat ein zweites, kleines: die Quelle. Wer keine nennt, hat geschätzt —
der Wert ist `platzhalter` und die Auskunft sagt das. Wer eine nennt, hat
etwas in der Hand; dann ist der Wert `nutzer_gesetzt` — die eigene, belegte
Angabe, mit der Quelle als Fundstelle (DR-0020 Nachtrag IV, Konkretisierung
07.11.2026 II Ziff. 2). Bis zum 07.11.2026 hieß er `festgesetzt`; das Wort
gehört dem Bebauungsplan.

**Alle Anteile in Prozent.** „0,15" und „15" meinen dasselbe, und ein
Werkzeug, das rät welches, rät beim Gewinnanspruch. Also steht überall
Prozent, und die Umrechnung passiert hier.

Nur Standardbibliothek.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date

import _pfade  # noqa: F401 — findet site-context
from sitecontext import herkunft as HK

TAUSENDER = re.compile(r"^\d{1,3}(\.\d{3})+$")

FORMAT = "firn-kalkulation"

# art:    "prozent" — Eingabe in %, gespeichert als Anteil
#         "eur"     — Euro, wie eingegeben
#         "zahl"    — eine Stueckzahl, wie eingegeben
# ziel:   Pfad in der Kalkulationsgrundlage
# pflicht: ohne diesen Wert kommt keine Zahl heraus
FELDER = [
    {"name": "wohnflaeche_je_bgf", "ziel": ("erloes", "wohnflaeche_je_bgf"),
     "titel": "Wohnfläche", "einheit": "% der BGF", "art": "prozent",
     "pflicht": True,
     "woher": "Aus dem Grundriss. Solange keiner vorliegt: das BKI hat über "
              "220 gebaute Mehrfamilienhäuser ausgewertet und kommt auf einen "
              "Planungsfaktor BGF/WFl von rund 1,87 — die Wohnfläche liegt "
              "also bei etwa 53 bis 56 % der BGF; über 60 % ist die Ausnahme. "
              "Die BGF enthält Konstruktion, Erschließung, Technik und "
              "Keller. Dieser Wert geht unmittelbar in den Erlös ein: wer "
              "hier 75 statt 55 einträgt, rechnet mit einem Drittel mehr "
              "verkäuflicher Fläche."},
    {"name": "verkaufspreis_eur_je_m2_wfl",
     "ziel": ("erloes", "verkaufspreis_eur_je_m2_wfl"),
     "titel": "Verkaufspreis", "einheit": "€/m² Wohnfläche", "art": "eur",
     "beleg": "verkaufspreis_eur_je_m2_wfl",
     "woher": "Gutachterausschuss, Kaufpreissammlung, vergleichbare Objekte, "
              "Maklerauskunft. Gemeint ist der Preis zum Zeitpunkt der "
              "Fertigstellung, nicht der heutige — bei mehrjähriger Bauzeit "
              "ist das nicht dieselbe Zahl. Diese Rechnung kennt keine "
              "Zeitachse; sie stellt Erlös und Kosten desselben Stichtags "
              "gegenüber."},
    {"name": "vertriebskosten_anteil", "ziel": ("erloes", "vertriebskosten_anteil"),
     "titel": "Vertriebskosten", "einheit": "% vom Erlös", "art": "prozent",
     "woher": "Alles, was zwischen fertiger Wohnung und Kaufvertrag liegt: "
              "Maklercourtage, Exposé und Vermarktung, Musterwohnung, "
              "Bemusterung. Wer selbst vertreibt, zahlt keine Courtage und "
              "hat dafür eigene Kosten — die dann hier stehen."},

    {"name": "kg300_400_eur_je_m2_bgf", "ziel": ("kg300_400_eur_je_m2_bgf",),
     "titel": "Baukosten KG 300+400", "einheit": "€/m² BGF, netto", "art": "eur",
     "beleg": "kg300_400_eur_je_m2_bgf",
     "woher": "Bauwerk — Baukonstruktion und Technische Anlagen nach "
              "DIN 276. Ein eigener Sammelkennwert aus BKI, einem Angebot "
              "oder eigener Erfahrung. Ohne Umsatzsteuer und ohne "
              "Baunebenkosten: die stehen unten getrennt, sonst sind sie "
              "doppelt drin. Bezugsgröße ist die BGF nach DIN 277, nicht die "
              "Wohnfläche."},
    {"name": "baunebenkosten_anteil",
     "ziel": ("weitere_kosten", "baunebenkosten_anteil"),
     "titel": "Baunebenkosten", "einheit": "% von KG 300+400", "art": "prozent",
     "pflicht": True,
     "woher": "Planung, Genehmigung, Gutachten, Projektsteuerung (KG 730 und "
              "771 nach DIN 276). Anlage 4 der ImmoWertV führt je Gebäudeart "
              "einen eigenen Satz zwischen 12 und 24 % — für "
              "Mehrfamilienhäuser 19 %. Das ist der einzige Wert in diesem "
              "Formular, für den es eine amtliche Größenordnung gibt."},
    {"name": "kg100_200_eur_je_m2_grundstueck",
     "ziel": ("weitere_kosten", "kg100_200_eur_je_m2_grundstueck"),
     "titel": "Herrichten und Erschließen", "einheit": "€/m² Grundstück",
     "art": "eur",
     "woher": "KG 100 und 200 — Abbruch, Entsorgung, Altlasten, Kampfmittel, "
              "Baugrund, Hausanschlüsse, Erschließungsbeiträge. Eine "
              "Größenordnung nennt hier niemand seriös: auf einer Wiese nahe "
              "null, auf einem Gewerbegrundstück mit Altlasten der Posten, "
              "der das Projekt kippt. Vier Auskünfte beantworten die Frage, "
              "und keine davon steht online: der Baugrundgutachter, die "
              "Untere Bodenschutzbehörde des Kreises für das "
              "Altlastenkataster (§ 8 LBodSchG NRW), der "
              "Kampfmittelbeseitigungsdienst der Bezirksregierung und die "
              "Gemeinde für die Erschließungsbeiträge. Eine Faustformel "
              "beantwortet sie nicht."},
    {"name": "kg500_anteil_kg300_400",
     "ziel": ("weitere_kosten", "kg500_anteil_kg300_400"),
     "titel": "Außenanlagen", "einheit": "% von KG 300+400", "art": "prozent",
     "woher": "KG 500 — Wege, Begrünung, Einfriedung, Spielplatz. Hängt "
              "stark daran, wie viel Grundstück neben dem Gebäude übrig "
              "bleibt. Die Stellplätze stehen unten in einem eigenen Feld "
              "und gehören nicht noch einmal hierher: sonst sind sie "
              "doppelt gerechnet."},
    {"name": "stellplatzschluessel_je_we",
     "ziel": ("stellplaetze", "stellplatzschluessel_je_we"),
     "titel": "Stellplatzschlüssel", "einheit": "Stellplätze je Wohnung",
     "art": "zahl",
     "woher": "Die Stellplatzsatzung der Gemeinde. § 48 BauO NRW 2018 "
              "verpflichtet zu notwendigen Stellplätzen und überlässt die "
              "Zahl dem Ortsrecht — sie steht dort, nicht in einer "
              "Faustformel. Ein Innenstadtgrundstück am Stadtbahnhalt trägt "
              "regelmäßig einen anderen Schlüssel als eine Randlage, und "
              "manche Satzung staffelt zusätzlich nach Wohnungsgröße. Wer "
              "die Satzung nicht zur Hand hat, fragt die Bauaufsicht; das "
              "ist eine Auskunft von einem Satz."},
    {"name": "kosten_je_stellplatz_eur",
     "ziel": ("stellplaetze", "kosten_je_stellplatz_eur"),
     "titel": "Kosten je Stellplatz", "einheit": "€ je Stellplatz, netto",
     "art": "eur",
     "woher": "Was ein Platz kostet, hängt daran, wo er liegt: ebenerdig auf "
              "dem Grundstück, in einer Tiefgarage — oder gar nicht, sondern "
              "abgelöst gegen einen Betrag, den dieselbe Satzung nennt. "
              "Zwischen diesen drei Fällen liegt je Platz eine Größenordnung. "
              "Ein Angebot oder die Ablösesatzung der Gemeinde beantwortet "
              "das; dieses Werkzeug unterstellt keine Bauart. Gerechnet wird "
              "die Zahl als Summe neben dem Bauwerk: eine Tiefgarage als "
              "eigener Bauteil — mit eigener Grundfläche, eigener Bauzeit und "
              "Anrechnung auf die GRZ nach § 19 Absatz 4 BauNVO — ist hier "
              "ausdrücklich nicht modelliert."},
    {"name": "kg600_eur", "ziel": ("weitere_kosten", "kg600_eur"),
     "titel": "Ausstattung und Kunst", "einheit": "€ insgesamt", "art": "eur",
     "woher": "KG 600. Im Wohnungsbau regelmäßig 0 — dann das Feld leer "
              "lassen, das ist dasselbe."},
    {"name": "finanzierung_anteil",
     "ziel": ("weitere_kosten", "finanzierung_anteil"),
     "titel": "Finanzierung", "einheit": "% der Kosten", "art": "prozent",
     "woher": "Bauzeitzinsen und Bereitstellungsprovision. Die Größenordnung "
              "folgt aus drei Zahlen, die Du kennst: Zinssatz mal Bauzeit in "
              "Jahren mal etwa 0,5 — weil das Geld nicht am ersten Tag "
              "vollständig abgerufen wird, sondern über die Bauzeit "
              "anwächst. Die Bank rechnet es genauer."},
    {"name": "wagnis_gewinn_anteil",
     "ziel": ("weitere_kosten", "wagnis_gewinn_anteil"),
     "titel": "Wagnis und Gewinn", "einheit": "%", "art": "prozent",
     "pflicht": True,
     "woher": "Der Gewinnanspruch, den das Vorhaben tragen soll. Keine "
              "Marktgröße, sondern Deine Entscheidung — und nach dem "
              "Verkaufspreis die Zahl mit dem größten Hebel auf das Ergebnis. "
              "Achte auf den Bezug oben: dieselbe Prozentzahl auf die Kosten "
              "bezogen ist ein anderer Betrag als auf den Erlös."},

    {"name": "notar_und_grundbuch",
     "ziel": ("erwerbsnebenkosten", "notar_und_grundbuch"),
     "titel": "Notar und Grundbuch", "einheit": "% vom Kaufpreis",
     "art": "prozent",
     "woher": "Notargebühren und Grundbuchkosten richten sich nach dem "
              "GNotKG und damit nach dem Kaufpreis; in der Größenordnung "
              "1,5 %. Ein Notariat nennt den Betrag für einen konkreten "
              "Kaufpreis genau."},
    {"name": "makler", "ziel": ("erwerbsnebenkosten", "makler"),
     "titel": "Makler beim Ankauf", "einheit": "% vom Kaufpreis",
     "art": "prozent",
     "woher": "Nur wenn der Ankauf über einen Makler läuft — dann steht die "
              "Courtage im Maklervertrag und ist keine Schätzung. Sonst leer "
              "lassen."},
]

AUSWAHL = [
    {"name": "verwertung", "titel": "Verwertung",
     "werte": [("verkauf", "verkaufen"), ("halten", "halten und vermieten")],
     "standard": "verkauf",
     "woher": "Beim Halten rechnet das Werkzeug die Ertragsseite — dann "
              "tragen Miete, Bewirtschaftungskosten und Liegenschaftszinssatz "
              "des Gutachterausschusses."},
    {"name": "wagnis_gewinn_bezug", "titel": "Gewinnanspruch bezogen auf",
     "werte": [("kosten", "die Kosten"), ("erloes", "den Erlös")],
     "standard": "kosten",
     "woher": "Dieselbe Prozentzahl bedeutet je nach Bezug etwas anderes. "
              "Auf die Kosten bezogen ist der verbreitetere Ansatz."},
]

# Die Grunderwerbsteuer ist kein Eingabefeld: sie steht im Gesetz.
# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag grestg-nrw-steuersatz
GRUNDERWERBSTEUER_NRW = 0.065
GRESTG_FUNDSTELLE = ("§ 11 Absatz 1 GrEStG in Verbindung mit § 1 Absatz 1 des "
                     "Gesetzes über die Festsetzung des Steuersatzes für die "
                     "Grunderwerbsteuer (NRW) vom 25. Juli 2011 (GV. NRW. S. 389), "
                     "geändert durch Gesetz vom 18. Dezember 2014 "
                     "(GV. NRW. S. 954): 6,5 % für Erwerbsvorgänge ab dem "
                     "1. Januar 2015 · geprüft am 16.10.2026 an GV. NRW. 2014 S. 954")
# Der Beleg fuer `amtlich` (Rechtsnorm, #160): Norm, Fassung, Abrufdatum,
# Quelle. Dieselben Angaben wie im Fundstellenregister; Block 85 haelt sie
# gegen den Eintrag, damit sie nicht auseinanderlaufen.
GRESTG_BELEG = {
    "eintrag": "grestg-nrw-steuersatz",
    "norm": "§ 11 Absatz 1 GrEStG, § 1 Absatz 1 des Landesgesetzes",
    "fassung": ("Landesgesetz vom 25.07.2011 (GV. NRW. S. 389), geändert durch "
                "Gesetz vom 18.12.2014 (GV. NRW. S. 954)"),
    "abgerufen_am": "2026-10-16",
    "quelle": "recht.nrw.de, GV. NRW. 2014 S. 954",
    # Der geltende Stand (Klarstellung 08.11.2026), von Chat 01 an recht.nrw.de
    # belegt (Pruefung_Grunderwerbsteuer-NRW-Stand_2026-11-08.md); gleich
    # stand_geprueft.nachweis im Register (Block 85).
    "stand": "Fassung gültig ab 01.01.2015 (Gesamtausgabe recht.nrw.de), Änderungshistorie: nur Gesetz vom 18.12.2014 (GV. NRW. S. 954); abgerufen 08.11.2026",
}
# amtlich nur mit vollstaendigem Beleg, sonst abgeleitet — aus dem Beleg
# gerechnet, nicht daneben geschrieben.
GRESTG_HERKUNFT = HK.amtlich_oder(GRESTG_BELEG)


class Mangel(Exception):
    """Eine Eingabe, die sich nicht in eine Zahl übersetzen lässt."""


def _zahl(roh: str, titel: str) -> float | None:
    """Deutsche Schreibweise lesen. Leer heisst leer, nicht null."""
    t = (roh or "").strip().replace("%", "").replace("€", "").strip()
    if not t:
        return None
    # Deutsch und englisch geschriebene Zahlen sind im Punkt nicht zu
    # unterscheiden — "2.400" heisst hier zweitausendvierhundert und anderswo
    # zwei Komma vier. Raten waere bei Baukosten je m2 ein Faktor 1000.
    #
    # Die Regel: ein Punkt ist nur dann ein Tausenderpunkt, wenn die ganze
    # Zahl dem deutschen Muster folgt — ein bis drei Ziffern, dann Gruppen zu
    # genau drei. "2.400" ist es, "2.4" nicht, "1234.56" auch nicht.
    if TAUSENDER.match(t.split(",")[0]):
        t = t.replace(".", "")
    t = t.replace(",", ".")
    try:
        wert = float(t)
    except ValueError:
        raise Mangel(f"{titel}: {roh!r} ist keine Zahl.")
    if wert < 0:
        raise Mangel(f"{titel}: negative Werte gibt es hier nicht.")
    return wert


def _umrechnen(feld: dict, roh: str) -> float | None:
    wert = _zahl(roh, feld["titel"])
    if wert is None:
        return None
    if feld["art"] == "zahl":
        return wert
    if feld["art"] == "prozent":
        if wert > 100:
            raise Mangel(f"{feld['titel']}: {roh} % — mehr als 100 % ist hier "
                         f"kein Anteil mehr. Die Eingabe ist in Prozent, nicht "
                         f"als Anteil (15 statt 0,15).")
        return wert / 100.0
    return wert


def aus_formular(daten: dict) -> tuple[dict, list[str]]:
    """Formularfelder in eine Kalkulationsgrundlage übersetzen.

    Liefert (Grundlage, Mängel). Sind Mängel da, ist die Grundlage unbrauchbar
    — dann bekommt der Anwender sein Formular mit den Gründen zurück und nicht
    eine Zahl, die aus einem Tippfehler entstanden ist.
    """
    def erste(name: str) -> str:
        wert = daten.get(name)
        if isinstance(wert, list):
            return wert[0] if wert else ""
        return wert or ""

    maengel: list[str] = []
    k: dict = {"format": FORMAT, "version": "0.1", "datenklasse": "K2",
               "waehrung": "EUR", "stand": date.today().isoformat(),
               "erloes": {}, "kennwerte_je_gewerk": {}, "weitere_kosten": {},
               "erwerbsnebenkosten": {
                   "grunderwerbsteuer": {"wert": GRUNDERWERBSTEUER_NRW,
                                         "herkunft": GRESTG_HERKUNFT,
                                         "quelle": GRESTG_FUNDSTELLE,
                                         "fundstelle": dict(GRESTG_BELEG)}}}
    for a in AUSWAHL:
        gewaehlt = erste(a["name"]) or a["standard"]
        if gewaehlt not in [w for w, _ in a["werte"]]:
            maengel.append(f"{a['titel']}: {gewaehlt!r} ist keine der Auswahlmöglichkeiten.")
            gewaehlt = a["standard"]
        k[a["name"]] = gewaehlt

    for feld in FELDER:
        try:
            wert = _umrechnen(feld, erste(feld["name"]))
        except Mangel as m:
            maengel.append(str(m))
            continue
        if wert is None:
            if feld.get("pflicht"):
                maengel.append(f"{feld['titel']}: ohne diesen Wert kommt keine "
                               f"Zahl heraus.")
            continue
        quelle = erste(feld["name"] + "__quelle").strip()
        eintrag = {"wert": wert,
                   "herkunft": "nutzer_gesetzt" if quelle else "platzhalter",
                   "quelle": quelle or "im Formular eingetragen, ohne Beleg"}
        if quelle:
            eintrag["datum"] = date.today().isoformat()
        ziel = feld["ziel"]
        if len(ziel) == 1:
            k[ziel[0]] = eintrag
        else:
            k.setdefault(ziel[0], {})[ziel[1]] = eintrag
    return k, maengel


def _deutsch(zahl) -> str:
    """6490.0 ist keine Zahl, die jemand schreibt. 6.490 schon."""
    try:
        wert = float(zahl)
    except (TypeError, ValueError):
        return str(zahl)
    nachkomma = 0 if abs(wert - round(wert)) < 0.005 else 2
    return f"{wert:,.{nachkomma}f}".replace(",", "@").replace(".", ",").replace("@", ".")


def _e(x) -> str:
    return html.escape(str(x if x is not None else ""))


def formular(k: str, bekannt: dict | None = None, werte: dict | None = None,
             maengel: list[str] | None = None) -> str:
    """Das Formular als HTML-Block.

    `bekannt` bildet Feldnamen auf einen Satz ab, der bereits belegt ist
    ({"wert": ..., "quelle": ...}) — der steht dann als Hinweis neben dem
    leeren Feld, nicht darin.
    """
    bekannt, werte = bekannt or {}, werte or {}

    def zurueck(name: str) -> str:
        w = werte.get(name)
        return _e(w[0] if isinstance(w, list) else (w or ""))

    z = [f'<form method="post" action="/kennwerte/{_e(k)}" class="kennwerte">']
    if maengel:
        z.append('<div class="maengel"><strong>So kommt keine Zahl heraus:</strong>'
                 '<ul>' + "".join(f"<li>{_e(m)}</li>" for m in maengel) + '</ul></div>')
    for a in AUSWAHL:
        gewaehlt = zurueck(a["name"]) or a["standard"]
        knoepfe = "".join(
            f'<label class="wahl"><input type="radio" name="{_e(a["name"])}" '
            f'value="{_e(w)}"{" checked" if w == gewaehlt else ""}> {_e(t)}</label>'
            for w, t in a["werte"])
        z.append(f'<div class="feld"><span class="beschriftung">{_e(a["titel"])}'
                 f'</span><div class="wahlen">{knoepfe}</div>'
                 f'<p class="woher">{_e(a["woher"])}</p></div>')
    for feld in FELDER:
        kennung = "kw_" + feld["name"]
        stern = ' <span class="pflicht" title="ohne diesen Wert kommt keine Zahl heraus">nötig</span>' \
                if feld.get("pflicht") else ""
        schon = bekannt.get(feld.get("beleg") or "")
        hinweis = ""
        if schon and schon.get("wert") is not None:
            hinweis = (f'<p class="schon">Bereits belegt: <strong>'
                       f'{_e(_deutsch(schon["wert"]))}</strong> — '
                       f'{_e(schon.get("quelle") or "")}. '
                       f'Hier nur eintragen, wenn Du es besser weißt; ein '
                       f'eigener Wert ersetzt den belegten.</p>')
        z.append(
            f'<div class="feld">'
            f'<label for="{kennung}">{_e(feld["titel"])} '
            f'<span class="einheit">{_e(feld["einheit"])}</span>{stern}</label>'
            f'<input id="{kennung}" name="{_e(feld["name"])}" type="text" '
            f'inputmode="decimal" autocomplete="off" '
            f'placeholder="" '
            f'value="{zurueck(feld["name"])}">'
            f'<input class="quelle" name="{_e(feld["name"])}__quelle" type="text" '
            f'autocomplete="off" placeholder="Quelle — nennst Du eine, gilt der '
            f'Wert als belegt" value="{zurueck(feld["name"] + "__quelle")}">'
            f'{hinweis}'
            f'<p class="woher">{_e(feld["woher"])}</p>'
            f'</div>')
    z.append('<div class="feld fest"><span class="beschriftung">Zahl der Wohnungen'
             '</span>'
             '<p class="woher">Kein Eingabefeld: sie wird aus der Wohnfläche '
             'geteilt durch die mittlere Wohnungsgröße hergeleitet. Die '
             'Grundstücksmarktdaten NRW führen die mittlere Wohnfläche neu '
             'gebauter Eigentumswohnungen je Gemeinde — sie ist ein '
             'Gemeindedurchschnitt und damit abgeleitet, nicht festgesetzt. '
             'Ohne diese Zahl bleibt der Stellplatzschlüssel ohne Wirkung, '
             'und die Auskunft sagt das.</p></div>')
    z.append(f'<div class="feld fest"><span class="beschriftung">Grunderwerbsteuer '
             f'<span class="einheit">6,5 %</span></span>'
             f'<p class="woher">Kein Eingabefeld: {_e(GRESTG_FUNDSTELLE)}. '
             f'Sie steht im Gesetz, nicht zur Wahl.</p></div>')
    z.append('<button type="submit">Rechnen</button>')
    z.append('<p class="woher">Die Eingaben liegen in dieser Sitzung und werden '
             'mit ihr gelöscht. Was Du hier einträgst, erscheint in der Auskunft '
             'als Annahme mit der Herkunft, die es verdient — mit Quelle '
             'belegt, ohne Quelle Platzhalter.</p>')
    z.append('</form>')
    return "\n".join(z)


STIL = """
form.kennwerte { margin: .6rem 0 0; }
form.kennwerte .feld { padding: .7rem 0; border-top: 1px solid var(--linie); }
form.kennwerte label, form.kennwerte .beschriftung {
  display: block; font-weight: 600; margin-bottom: .3rem; }
form.kennwerte .einheit { font-weight: 400; color: var(--leise); }
form.kennwerte .pflicht { font-size: .72rem; font-weight: 400;
  border: 1px solid currentColor; border-radius: .6rem; padding: 0 .35rem;
  color: var(--fehlt); }
form.kennwerte input[type=text] { width: 100%; box-sizing: border-box;
  padding: .45rem .55rem; font: inherit; background: var(--grund);
  color: var(--text); border: 1px solid var(--rand-bedien); border-radius: .35rem; }
form.kennwerte input.quelle { margin-top: .3rem; font-size: .86rem;
  color: var(--leise); }
form.kennwerte .woher { margin: .35rem 0 0; color: var(--leise);
  font-size: .88rem; }
form.kennwerte .schon { margin: .35rem 0 0; font-size: .88rem; }
form.kennwerte .wahlen { display: flex; gap: 1rem; flex-wrap: wrap; }
form.kennwerte .wahl { font-weight: 400; display: inline-flex; gap: .3rem;
  align-items: center; }
form.kennwerte .maengel { border: 1px solid var(--fehlt); border-radius: .4rem;
  padding: .6rem .8rem; margin-bottom: .6rem; color: var(--fehlt); }
form.kennwerte button { margin-top: .9rem; }
"""


def main(argv=None) -> int:
    """Die Vorlage als JSON ausgeben — zum Nachsehen, was das Formular erzeugt."""
    import argparse
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--felder", action="store_true",
                   help="die Felder mit Einheit und Herkunftshinweis auflisten")
    a = p.parse_args(argv)
    if a.felder:
        for f in FELDER:
            print(f"  {f['titel']:<28} {f['einheit']:<22}"
                  f"{'nötig' if f.get('pflicht') else ''}")
            print(f"      {f['woher']}")
        return 0
    leer, maengel = aus_formular({})
    print(json.dumps(leer, ensure_ascii=False, indent=1))
    print("\nFehlende Pflichtangaben:", "; ".join(maengel) or "keine")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# --------------------------------------------------------------- Ort ---
# Seit 21.11.2026 (Gründer: „welchen Mehrwert hat Schritt drei?“): kein
# eigener Reiter mehr. Das Formular steht auf der 3D-Seite neben „Lohnt sich
# das?“, wo die Zahl entsteht. Die eine Stelle für Formularblock und das, was
# die Auskunft schon belegt hat — Server und Oberfläche nutzen sie beide.
ANKER = "kennwerte"
KOPF = f'<h2 id="{ANKER}">Kennwerte</h2>'
ANFANG, ENDE = "<!-- kennwerte: anfang -->", "<!-- kennwerte: ende -->"
VORFUEHRUNG = ("Vorführlauf: Es rechnen die erfundenen Kennwerte des Demo-Datensatzes. "
               "Ändern lässt sich die Rechnung hier am Baukörper und an den Reglern. Eigene "
               "Kennwerte gehören zu einer echten Adresse.")


def bekannt(annahmen: dict | None) -> dict:
    """Welche Kennwerte die Auskunft schon belegt hat — neben das Feld, nicht hinein:
    ein vorbelegtes Feld wird übernommen, nicht geprüft."""
    raus = {}
    for x in (annahmen or {}).get("annahmen", []):
        if x["name"] in ("verkaufspreis_eur_je_m2_wfl", "kg300_400_eur_je_m2_bgf") \
                and x.get("wert") is not None and x["herkunft"] in HK.BELEGT:
            raus[x["name"]] = {"wert": x["wert"], "quelle": x.get("quelle")}
    return raus


def block(k: str, d: dict, hat: bool, werte=None, maengel=None, vermerk: str = "") -> str:
    """Der Kennwerte-Block der 3D-Seite, zwischen ANFANG und ENDE (der Server
    ersetzt ihn bei einem Formularfehler samt Eingaben und Gründen).

    Ohne Kalkulationsgrundlage offen — dann fehlt genau das, was die Antwort
    noch verhindert. Liegt eine vor, zugeklappt: eine Änderung, keine
    Aufforderung. `vermerk` ist der Vermerk der Beispielrechnung.
    """
    e = html.escape
    if d.get("vorfuehrung"):
        inhalt = f'<p class="u">{e(VORFUEHRUNG)}</p>'
    else:
        offen = (not hat) or bool(maengel)
        titel = "Kennwerte ändern" if hat else "Kennwerte eintragen — dann kommt eine Zahl heraus"
        inhalt = (f'<details{" open" if offen else ""}><summary>{e(titel)}</summary>'
                  f'{formular(k, bekannt(d.get("annahmen")), werte, maengel)}</details>')
        # Demonstrationsmodus (DR-0027 9.2): ein eigener Knopf, nie Vorgabe,
        # nie vorausgewählt; nicht angeboten, wenn eigene Kennwerte vorliegen.
        if d.get("beispielrechnung"):
            inhalt += ('<p class="u"><strong>Diese Auskunft ist eine Beispielrechnung mit '
                       'erfundenen Kennwerten.</strong> Eigene Kennwerte eintragen ersetzt sie.</p>')
        elif not hat:
            inhalt += (f'<form method="post" action="/beispielrechnung/{e(k)}" '
                       f'style="margin:.6rem 0"><button type="submit" class="leise">'
                       f'Beispielrechnung mit erfundenen Kennwerten zeigen</button>'
                       f'<span class="u" style="margin-left:.5rem">Rechenprobe, keine '
                       f'Aussage zu diesem Grundstück — jede Zahl trägt den Vermerk '
                       f'„{e(vermerk)}“.</span></form>')
    # Der Stil reist mit: auf der Laufseite stand er im Kopf, die 3D-Seite hat ihn nicht.
    return (f'{ANFANG}<style>{STIL}</style><div class="panel" id="kennwerte-tafel">{KOPF}{inhalt}'
            f'</div>{ENDE}')
