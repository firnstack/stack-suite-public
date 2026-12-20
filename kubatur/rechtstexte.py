#!/usr/bin/env python3
"""Impressum, Datenschutzerklärung und Nutzungsbedingungen des Dienstes.

Drei Texte, die ein öffentlich erreichbarer Dienst braucht — und die das
Werkzeug nicht erfinden darf. Die Angaben zum Betreiber stehen in einer
Datei neben dem Dienst, nicht im Code: wer diesen Dienst betreibt, ist keine
Eigenschaft der Software. Die Software ist quelloffen, also wird sie
irgendwann jemand anders betreiben, und dann sind es dessen Angaben.

**Solange eine Pflichtangabe fehlt, bleibt der Mangel sichtbar.** Ein
Impressum mit Lücken ist schlimmer als ein fehlendes: es sieht aus, als wäre
die Pflicht erfüllt. Deshalb zeigt die Seite genau, welche Felder fehlen, und
der rote Hinweis im Fuß verschwindet erst, wenn keines mehr fehlt.

**Das hier ist ein Entwurf und keine Rechtsberatung.** Die Texte beschreiben,
was der Dienst tatsächlich tut — das ist die Voraussetzung dafür, dass eine
Anwältin sie prüfen kann, und ersetzt die Prüfung nicht.

    python3 rechtstexte.py --vorlage > betreiber.yaml
    python3 rechtstexte.py --pruefe betreiber.yaml

Nur Standardbibliothek.
"""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

import recht
from sitecontext import bauleitplan as BP  # noqa: E402 — Pfad legt recht an

FORMAT = "firn-betreiber"

# § 5 DDG (bis 2024: § 5 TMG). Diese drei gelten für jeden.
PFLICHT = {
    "name": "Name des Anbieters (bei Gesellschaften: Firma und Rechtsform)",
    "anschrift": "Vollständige Anschrift — Postfach genügt nicht",
    "email": "E-Mail-Adresse",
}

# Bei einer eingetragenen Gesellschaft kommen zwei Pflichtangaben dazu. Wer
# das nicht unterscheidet, laesst den roten Mangelhinweis verschwinden,
# waehrend das Impressum noch unvollstaendig ist — und genau davor soll er
# schuetzen.
PFLICHT_GESELLSCHAFT = {
    "vertreten_durch": "Vertretungsberechtigte(r) — bei einer Gesellschaft "
                       "Pflicht nach § 5 Absatz 1 Nummer 1 DDG",
    "register": "Registergericht und Registernummer — bei Eintragung Pflicht "
                "nach § 5 Absatz 1 Nummer 4 DDG",
}

# Woran eine Rechtsform in der Firma zu erkennen ist. Ein Treffer zu viel ist
# harmlos: er verlangt eine Angabe mehr. Ein Treffer zu wenig laesst eine
# Pflichtangabe durchgehen.
RECHTSFORMEN = re.compile(
    r"\b(g?UG|g?GmbH|mbH|AG|KGaA|KG|OHG|GbR|PartG(mbB)?|eG|SE|Ltd\.?|"
    r"e\.\s?V\.?|e\.\s?K\.?)\b")

# § 5a Absatz 1 GmbHG: die Firma einer Unternehmergesellschaft fuehrt den
# Zusatz "(haftungsbeschraenkt)" — ausgeschrieben, nicht abgekuerzt. Der BGH
# laesst den Vertreter persoenlich haften, wenn der Zusatz fehlt. Das ist
# keine Formalie, deshalb steht es als Mangel und nicht als Hinweis.
UG_ZUSATZ = re.compile(r"haftungsbeschr(ä|ae)nkt", re.IGNORECASE)
FREIWILLIG = {
    "vertreten_durch": "Vertretungsberechtigte(r) — bei Gesellschaften Pflicht",
    "telefon": "Telefonnummer (§ 5 DDG verlangt eine schnelle elektronische "
               "Kontaktaufnahme; die E-Mail allein wird überwiegend als "
               "ausreichend angesehen, eine Telefonnummer ist die sichere Seite)",
    "register": "Registergericht und Registernummer — bei Eintragung Pflicht",
    "ust_id": "Umsatzsteuer-Identifikationsnummer — falls vorhanden Pflicht",
    "wirtschafts_id": "Wirtschafts-Identifikationsnummer (§ 139c AO) — falls "
                      "zugeteilt Pflicht; sie wird seit November 2024 "
                      "ausgerollt. Die Steuernummer gehoert nicht hierher: "
                      "§ 5 Absatz 1 Nummer 6 DDG nennt nur diese beiden.",
    "aufsichtsbehoerde": "Zuständige Aufsichtsbehörde — bei zulassungs"
                         "pflichtigen Tätigkeiten Pflicht",
    "verantwortlich_inhalt": "Verantwortlich für den Inhalt, falls abweichend",
    "datenschutz_kontakt": "Kontakt für Datenschutzanfragen, falls abweichend "
                           "von der E-Mail oben",
    "hoster": "Anbieter und Standort des Servers (Auftragsverarbeiter)",
    "aufsichtsbehoerde_datenschutz": "Zuständige Datenschutzaufsichtsbehörde",
}

VORLAGE = """format: firn-betreiber
# Angaben zum Betreiber dieses Dienstes. Sie erscheinen im Impressum und in
# der Datenschutzerklärung. Was hier fehlt, meldet der Dienst als Mangel —
# ein Impressum mit Lücken sieht aus, als wäre die Pflicht erfüllt.
#
#   python3 rechtstexte.py --pruefe betreiber.yaml
#
# Diese Datei ist K1: alles darin ist ohnehin öffentlich. Sie gehört neben
# den Dienst (/var/lib/firn/betreiber.yaml), nicht ins Repo — wer die
# Software betreibt, ist keine Eigenschaft der Software.

# --- Pflicht nach § 5 DDG ---------------------------------------------
name: ""                      # z. B. "Vorname Nachname" oder "Firma GmbH"
anschrift: ""                 # Straße Hausnummer, PLZ Ort — kein Postfach
email: ""

# --- je nach Rechtsform und Tätigkeit Pflicht --------------------------
vertreten_durch: ""           # bei Gesellschaften
telefon: ""
register: ""                  # "Amtsgericht Köln, HRB 12345"
ust_id: ""                    # "DE123456789"
wirtschafts_id: ""            # falls schon zugeteilt (§ 139c AO)
# Die Steuernummer gehoert NICHT ins Impressum. § 5 Absatz 1 Nummer 6 DDG
# nennt die Umsatzsteuer-Identifikationsnummer und die
# Wirtschafts-Identifikationsnummer — sonst nichts.
aufsichtsbehoerde: ""
verantwortlich_inhalt: ""

# --- für die Datenschutzerklärung -------------------------------------
datenschutz_kontakt: ""       # leer = die E-Mail oben
hoster: ""                    # "Hetzner Online GmbH, Rechenzentrum in Deutschland"
aufsichtsbehoerde_datenschutz: ""

# --- Rückmeldungen der Tester (#145 Stufe 1) ----------------------------
feedback: ""                  # Adresse für den mailto:-Link der Seitenführung;
                              # leer = die E-Mail oben. Gespeichert wird nichts.
"""


def lade(pfad) -> dict:
    """Betreiberangaben einlesen. Fehlt die Datei, sind alle Felder leer."""
    pfad = Path(pfad)
    if not pfad.exists():
        return {}
    try:
        roh = recht._lade_datei(pfad)
    except (OSError, SystemExit):
        return {}
    if roh.get("format") != FORMAT:
        raise SystemExit(f"{pfad}: erwartet format {FORMAT!r}, "
                         f"gefunden {roh.get('format')!r}")
    return {k: str(v).strip() for k, v in roh.items() if v is not None}


def pflichtfelder(b: dict) -> dict:
    """Welche Felder dieser Anbieter braucht — je nach Rechtsform."""
    noetig = dict(PFLICHT)
    if RECHTSFORMEN.search((b or {}).get("name") or ""):
        noetig.update(PFLICHT_GESELLSCHAFT)
    return noetig


def maengel(b: dict) -> list[str]:
    """Welche Pflichtangaben fehlen. Leer heißt: keine bekannten Lücken."""
    b = b or {}
    raus = [f"{name} — {was}" for name, was in pflichtfelder(b).items()
            if not b.get(name)]
    name = b.get("name") or ""
    if re.search(r"\bg?UG\b", name) and not UG_ZUSATZ.search(name):
        raus.append(
            "name — die Firma einer Unternehmergesellschaft führt den Zusatz "
            "„(haftungsbeschränkt)" + "\u201c" + ", ausgeschrieben (§ 5a Absatz 1 "
            "GmbHG). Fehlt er, haftet nach der Rechtsprechung des BGH der "
            "Vertreter persönlich — hier gehört die Firma hin, wie sie im "
            "Handelsregister steht.")
    return raus


def _e(x) -> str:
    return html.escape(str(x if x is not None else ""))


def _zeilen(b: dict, felder: list[tuple[str, str]]) -> str:
    z = [f"<p><strong>{_e(titel)}</strong><br>"
         + "<br>".join(_e(t) for t in b[name].splitlines()) + "</p>"
         for name, titel in felder if b.get(name)]
    return "".join(z)


# --- Texte eines bestimmten Betreibers: die B-Fassung --------------------
# Chat 01 hat am 13.11.2026 die Rechtstexte für OpenCircularity geschrieben
# (B-Fassung), seit 15.11.2026 die Lesefassung v1.4 (v1.3 plus Hochwassergefahrenkarten und Wasserschutzgebiete). Sie nennen Hetzner,
# Microsoft 365 und die Protokolle dieses Servers — Angaben eines Betreibers,
# keine Eigenschaft der Software. Deshalb gelten sie nur, wenn betreiber.yaml
# genau den Anbieter nennt, für den sie geschrieben sind; jeder andere
# Betreiber bekommt die allgemeine Vorlage unten. Der Text steht wörtlich in
# rechtstexte_b.md; Block 99 hält ihn gegen das Original in org.
TEXT_B = Path(__file__).with_name("rechtstexte_b.md")
# Einbau vor der Lesefassung: leer seit der Lesefassung v1.5 (Chat 01,
# 20.11.2026). Kommt wieder ein Wortlaut vor seiner Lesefassung in den Dienst,
# steht er hier als (alt, neu), und Block 99 wendet ihn auf das Original an.
# Seit 18.12.2026 (Design A1): Teil B 2 b) Browser-Speicher mit Merkschalter
# und B6, wörtlich aus der Lesefassung v1.7 (Steuern 18.12.2026, noch nicht
# in org). Liegt v1.7 in org, zeigt Block 99 darauf und diese Liste wird leer.
# Dazu seit 19.12.2026 B 2 c und NB § 6 aus der Lesefassung v1.8.
EINBAU_VOR_LESEFASSUNG = (
    ('Wir setzen kein weiteres Cookie und speichern nichts im lokalen Speicher Ihres Browsers (Local Storage, Session Storage). Es ist für den von Ihnen gewünschten Dienst unbedingt erforderlich (§ 25 Abs. 2 Nr. 2 TDDDG); eine Einwilligung ist deshalb nicht erforderlich.',
     'Wir setzen kein weiteres Cookie. Im lokalen Speicher Ihres Browsers (Local Storage) legen wir nur zwei Dinge ab, und nur auf Ihr ausdrückliches Zutun: Ihre Wahl zwischen heller und dunkler Darstellung, wenn Sie den Schalter benutzen, und die Liste „Auf diesem Gerät“, wenn Sie bei einer Prüfung „Diese Prüfung auf diesem Gerät merken“ einschalten. Die Liste enthält je Prüfung die von Ihnen eingegebene Adresse, die Kennung des Laufs, Ihre Wahl (Bestand, Erweitern oder Neubau) und die Zeit der Anlage. Diese Angaben bleiben auf Ihrem Gerät, wir erhalten sie nicht. Einträge älter als 24 Stunden werden beim nächsten Aufruf gelöscht; Sie können die Liste jederzeit mit dem Knopf „Liste auf diesem Gerät löschen“ leeren. Beides dient allein dem von Ihnen gewünschten Dienst und ist dafür erforderlich (§ 25 Abs. 2 Nr. 2 TDDDG); eine Einwilligung ist deshalb nicht erforderlich.'),
    ('(zum Beispiel auf govdata.de oder github.com im Seitenfuß)', '(zum Beispiel auf govdata.de im Seitenfuß)'),
    # 19.12.2026, ohne Bestand-Seite (DR-0029-Nachtrag org#24): B 2 c und
    # Nutzungsbedingungen § 1 und § 6 wörtlich aus der Lesefassung v1.8 (Steuern).
    ('**§ 1 Gegenstand.** Der Dienst berechnet auf Grundlage offener amtlicher Daten eine Vorprüfung für ein Grundstück: Bebauungspotenzial, Kennzahlen, Regelprüfung, Bodenrichtwert und eine Wirtschaftlichkeitsrechnung (Rückwärtsrechnung zum maximal tragbaren Grundstückspreis). Für vorhandene Gebäude zeigt er Bestandsdaten mit Maßen und Herkunft und gibt sie als Datei aus. Die Nutzung ist kostenlos und ohne Anmeldung möglich. Der Dienst wird derzeit erprobt und ist noch nicht freigegeben; Ergebnisse können fehlerhaft sein. Anbieter ist die OpenCircularity UG (haftungsbeschränkt), Köln (Anschrift siehe Impressum).',
     '**§ 1 Gegenstand.** Der Dienst berechnet auf Grundlage offener amtlicher Daten eine Vorprüfung für ein Grundstück: Bebauungspotenzial, Kennzahlen, Regelprüfung, Bodenrichtwert und eine Wirtschaftlichkeitsrechnung (Rückwärtsrechnung zum maximal tragbaren Grundstückspreis). Vorhandene Gebäude auf dem Grundstück berücksichtigt er mit ihren Maßen aus dem amtlichen Gebäudemodell. Die Nutzung ist kostenlos und ohne Anmeldung möglich. Der Dienst wird derzeit erprobt und ist noch nicht freigegeben; Ergebnisse können fehlerhaft sein. Anbieter ist die OpenCircularity UG (haftungsbeschränkt), Köln (Anschrift siehe Impressum).'),
    ('*c) Dateien, die Sie ausgeben.* Wenn Sie Bestandsdaten als Datei ausgeben (Maßblatt, 3D-Modell, Austauschdatei für Fachsoftware), erzeugt der Dienst die Datei für Sie und übergibt sie Ihrem Browser. Sie wird nicht auf dem Server abgelegt; sie entsteht im Arbeitsspeicher, für das 3D-Modell zusätzlich kurz in einem temporären Ordner, der sofort wieder gelöscht wird. Der Dateiname enthält weder Anschrift noch Flurstückskennzeichen noch Koordinaten, nur ein Kürzel Ihrer Laufkennung. Der Inhalt der Datei enthält dagegen Angaben zu Ihrem Grundstück, weil die Maße verortet sein sollen: die Anschrift (im sichtbaren Kopf des Maßblatts), das Flurstückskennzeichen und einen auf Zentimeter genauen Nullpunkt in UTM-Koordinaten (3D-Modell) sowie geografische Länge und Breite (Austauschdatei gbXML). Der Dienst weist Sie neben dem Export-Knopf darauf hin. Wenn Sie die Datei weitergeben, geben Sie diese Angaben mit weiter.',
     '*c) Dateien, die Sie ausgeben.* Wenn Sie das Renderpaket oder das 3D-Modell der Studie herunterladen, erzeugt der Dienst die Datei für Sie und übergibt sie Ihrem Browser. Sie wird nicht auf dem Server abgelegt; sie entsteht im Arbeitsspeicher, zusätzlich kurz in einem temporären Ordner, der sofort wieder gelöscht wird. Der Dateiname enthält keine Anschrift, nur ein Kürzel Ihrer Laufkennung. Der Inhalt der Datei enthält dagegen Angaben zu Ihrem Grundstück, weil die Geometrie verortet sein soll: das Flurstückskennzeichen (in der Kopfzeile der Modell- und Beschreibungsdateien) und die geografische Breite und Länge des Bezugspunkts. Eine Anschrift enthält das Paket nicht. Wenn Sie die Datei weitergeben, geben Sie diese Angaben mit weiter.'),
    ('**§ 6 Bestandsdaten und Datei-Ausgabe.** Die Maße vorhandener Gebäude stammen aus dem amtlichen Gebäudemodell (LoD2). Das Gebäudemodell ist kein Aufmaß. Volumen und Flächen sind geometrisch berechnet und nicht nach DIN 277 ermittelt. Die Datei ist als Ausgangsgeometrie für die Aufnahme durch eine Energieberaterin oder einen Energieberater gedacht, die oder der vor Ort prüft. Für sich allein ist sie keine Grundlage für Planung, Energienachweis oder Abrechnung. Der Dienst macht keine Aussage über Zustand, Sanierungsbedarf, Abbruch, Energiebedarf oder Eignung für bestimmte Maßnahmen und sagt nicht zu, dass eine bestimmte Software die Datei fehlerfrei einliest.',
     '**§ 6 Gebäudemaße.** Die Maße vorhandener Gebäude stammen aus dem amtlichen Gebäudemodell (LoD2). Das Gebäudemodell ist kein Aufmaß. Volumen und Flächen sind geometrisch berechnet und nicht nach DIN 277 ermittelt. Sie gehen als Annahme in die Vorprüfung ein und sind keine Grundlage für Planung, Energienachweis oder Abrechnung. Der Dienst macht keine Aussage über Zustand, Sanierungsbedarf, Abbruch, Energiebedarf oder Eignung für bestimmte Maßnahmen.'),
)
ABSCHNITT_B = {"impressum": "A", "datenschutz": "B", "nutzungsbedingungen": "C"}


def b_abschnitte(pfad=None) -> dict[str, list[str]]:
    """Abschnitte A bis C der B-Fassung als Absätze in Markdown, ohne die
    Titelzeile (die Seite trägt den Titel schon als Überschrift)."""
    try:
        text = Path(pfad or TEXT_B).read_text(encoding="utf-8")
    except OSError:
        return {}
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    teile = re.split(r"^## ([ABC]) · .*$", text, flags=re.M)
    raus = {}
    for buchstabe, inhalt in zip(teile[1::2], teile[2::2]):
        absaetze = [a.strip("\n") for a in re.split(r"\n[ \t]*\n", inhalt.strip())
                    if a.strip()]
        if absaetze and re.fullmatch(r"\*\*[^*]+\*\*", absaetze[0].strip()):
            absaetze = absaetze[1:]
        raus[buchstabe] = absaetze
    return raus


def anbieter_b(pfad=None) -> str:
    """Für wen die B-Fassung geschrieben ist: die Zeile unter „Anbieter“."""
    for absatz in b_abschnitte(pfad).get("A", []):
        zeilen = absatz.splitlines()
        if zeilen[0].strip() == "**Anbieter**" and len(zeilen) > 1:
            return zeilen[1].strip()
    return ""


def gilt_b(b: dict) -> bool:
    name = ((b or {}).get("name") or "").strip()
    return bool(name) and name == anbieter_b()


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*(?=\S)(.+?)(?<=\S)\*(?![*\w])", r"<em>\1</em>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def b_html(seite: str, pfad=None) -> str:
    """Ein Abschnitt der B-Fassung als HTML. Impressum: Angabe und Wert in
    einem Absatz; sonst eine fette Zeile allein als Überschrift, „- “ als
    Liste, jede andere Zeile ein Absatz."""
    buchstabe = ABSCHNITT_B[seite]
    raus = []
    for absatz in b_abschnitte(pfad).get(buchstabe, []):
        zeilen = [z.rstrip() for z in absatz.splitlines()]
        if buchstabe == "A":
            raus.append("<p>" + "<br>".join(_inline(z) for z in zeilen) + "</p>")
            continue
        liste = []
        for z in zeilen:
            if z.startswith("- "):
                liste.append(f"<li>{_inline(z[2:])}</li>")
                continue
            if liste:
                raus.append("<ul>" + "".join(liste) + "</ul>")
                liste = []
            if re.fullmatch(r"\*\*[^*]+\*\*", z.strip()):
                raus.append(f"<h2>{_inline(z.strip()[2:-2])}</h2>")
            else:
                raus.append(f"<p>{_inline(z)}</p>")
        if liste:
            raus.append("<ul>" + "".join(liste) + "</ul>")
    return "\n".join(raus)


def impressum(b: dict) -> str:
    fehlt = maengel(b)
    kopf = ""
    if fehlt:
        kopf = ('<div class="mangel"><strong>Dieses Impressum ist unvollständig.'
                '</strong><p>Es fehlen Angaben, die § 5 DDG verlangt. Der Dienst '
                'ist eine Vorschau und nicht für den Regelbetrieb freigegeben.</p>'
                '<ul>' + "".join(f"<li>{_e(m)}</li>" for m in fehlt) + '</ul></div>')
    if gilt_b(b):
        return kopf + b_html("impressum")
    return kopf + _zeilen(b, [
        ("name", "Anbieter"),
        ("anschrift", "Anschrift"),
        ("vertreten_durch", "Vertreten durch"),
        ("email", "E-Mail"),
        ("telefon", "Telefon"),
        ("register", "Registereintrag"),
        ("ust_id", "Umsatzsteuer-Identifikationsnummer"),
        ("wirtschafts_id", "Wirtschafts-Identifikationsnummer"),
        ("aufsichtsbehoerde", "Zuständige Aufsichtsbehörde"),
        ("verantwortlich_inhalt", "Verantwortlich für den Inhalt"),
    ]) + """
<h2>Haftung für Inhalte</h2>
<p>Dieser Dienst erteilt eine <strong>Machbarkeitsauskunft</strong>. Sie ist
keine Rechtsberatung, kein bauordnungsrechtlicher Nachweis, kein
Verkehrswertgutachten nach der ImmoWertV und keine Anlageberatung. Die
Bauhülle ist eine Annahme und keine Entwurfsleistung. Jede ausgegebene Zahl
trägt ihre Herkunft; maßgeblich ist die Liste der Eingangsgrößen und nicht
der Betrag.</p>
<p>Die Auskunft beruht auf offenen Daten des Landes Nordrhein-Westfalen und
auf Werten, die Nutzende selbst eintragen.</p>
<h2>Haftung für Links</h2>
<p>Dieser Dienst verweist auf Angebote Dritter — die Datenlizenz und die
amtlichen Fundstellen. Auf deren Inhalte hat der Anbieter
keinen Einfluss. Zum Zeitpunkt der Verlinkung waren keine Rechtsverstöße
erkennbar.</p>
<h2>Urheberrecht und Lizenzen</h2>
<p>Die Software ist für eine Veröffentlichung unter freien Lizenzen
vorgesehen (Apache-2.0 und EUPL-1.2); der Quelltext ist derzeit noch nicht
öffentlich. Die verarbeiteten Geobasisdaten, Bodenrichtwerte,
Immobilienrichtwerte und Grundstücksmarktdaten stammen von Geobasis NRW und
vom Oberen Gutachterausschuss für Grundstückswerte NRW und stehen unter der
Datenlizenz Deutschland Zero 2.0. """ + html.escape(BP.LIZENZ_BPLAN_SATZ) + "</p>"


def datenschutz(b: dict) -> str:
    if gilt_b(b):
        return b_html("datenschutz")
    kontakt = b.get("datenschutz_kontakt") or b.get("email") or ""
    wer = " ".join(x for x in (b.get("name"), b.get("anschrift")) if x)
    return f"""
<p class="u">Stand: {_e(date.today().isoformat())}</p>

<h2>Wer verarbeitet</h2>
<p>Verantwortlich im Sinne der DSGVO ist
{_e(wer) or "<em>— noch nicht angegeben, siehe Impressum —</em>"}.
Anfragen zum Datenschutz an
{_e(kontakt) or "<em>— noch nicht angegeben —</em>"}.</p>

<h2>Was dieser Dienst verarbeitet</h2>
<p><strong>Die Adresse, die Sie eingeben.</strong> Sie wird gebraucht, um das
Flurstück zu bestimmen und die amtlichen Daten dazu zu holen. Sie liegt
zusammen mit dem Ergebnis in einem Sitzungsordner auf dem Server.</p>
<p><strong>Kennwerte, die Sie eintragen.</strong> Wohnflächenanteil,
Verkaufspreis, Baukosten und die übrigen Ansätze. Sie liegen im selben
Ordner.</p>
<p><strong>Ein Sitzungsmerkmal.</strong> Beim ersten Aufruf wird ein Cookie
gesetzt (<code>firn_sitzung</code>, zufällige Zeichenfolge, HttpOnly,
SameSite=Lax, Secure). Es trennt Ihre Auskünfte von denen anderer und
enthält nichts über Sie. Es ist technisch erforderlich im Sinne des
§ 25 Absatz 2 Nummer 2 TDDDG — ohne es könnte jeder die Auskünfte jedes
anderen sehen. Eine Einwilligung ist dafür nicht erforderlich, und es gibt
deshalb auch kein Einwilligungsbanner.</p>
<p><strong>Speicher in Ihrem Browser.</strong> Wir setzen kein weiteres
Cookie. Im lokalen Speicher Ihres Browsers (Local Storage) legen wir nur
zwei Dinge ab, und nur auf Ihr ausdrückliches Zutun: Ihre Wahl zwischen heller und dunkler
Darstellung, wenn Sie den Schalter benutzen, und die Liste „Auf diesem
Gerät“, wenn Sie bei einer Prüfung „Diese Prüfung auf diesem Gerät merken“
einschalten. Die Liste enthält je Prüfung die von
Ihnen eingegebene Adresse, die Kennung des Laufs, Ihre Wahl (Bestand,
Erweitern oder Neubau) und die Zeit der Anlage. Diese Angaben bleiben auf
Ihrem Gerät, wir erhalten sie nicht. Einträge älter als 24 Stunden werden
beim nächsten Aufruf gelöscht; Sie können die Liste jederzeit mit dem Knopf
„Liste auf diesem Gerät löschen“ leeren. Beides dient allein dem von Ihnen
gewünschten Dienst und ist dafür erforderlich (§ 25 Absatz 2 Nummer 2
TDDDG); eine Einwilligung ist deshalb nicht erforderlich.</p>

<h2>Wie lange</h2>
<p><strong>24 Stunden.</strong> Danach wird der Sitzungsordner mitsamt
Eingaben, Zwischendateien und Ergebnis gelöscht. Es gibt keine Sicherung
dieser Ordner.</p>

<h2>Was ausdrücklich nicht passiert</h2>
<ul class="klar">
<li>Keine Anmeldung, keine Konten, keine Registrierung.</li>
<li>Keine Analysewerkzeuge, keine Reichweitenmessung, kein Tracking.</li>
<li>Keine Einbindung Dritter: keine Schriften, keine Karten, keine
Bibliotheken von fremden Servern. Die Seiten sind in sich geschlossen, auch
die 3D-Darstellung kommt von diesem Server.</li>
<li>Im Zugriffsprotokoll des Webservers werden <strong>weder Ihre
IP-Adresse noch die aufgerufenen Pfade</strong> festgehalten, sondern nur
Zeitpunkt, Methode, Statuscode, Größe und Dauer. Das Fehlerprotokoll
enthält bei Überlast IP-Adressen; es wird für die Abwehr von Missbrauch
gebraucht und regelmäßig gelöscht.</li>
<li>Ihre Daten werden nicht verkauft, nicht ausgewertet und nicht zu einem
Profil verbunden.</li>
</ul>

<h2>Abrufe bei Dritten</h2>
<p>Um die Auskunft zu erstellen, ruft <strong>der Server</strong> offene
Dienste des Landes Nordrhein-Westfalen ab (Geobasis NRW, Oberer
Gutachterausschuss für Grundstückswerte NRW). <strong>Ihr Browser tut das
nicht.</strong> Diese Stellen erfahren also die Adresse des Servers, nicht
Ihre. Sie erfahren allerdings, nach welchem Ausschnitt gefragt wurde.
Externe Verweise (zum Beispiel auf govdata.de im Seitenfuß) werden erst
durch Ihren Klick geöffnet.</p>

<h2>Wo</h2>
<p>Der Server steht bei
{_e(b.get("hoster")) or "<em>— noch nicht angegeben —</em>"}
als Auftragsverarbeiter. Es findet keine Verarbeitung außerhalb der
Europäischen Union statt.</p>

<h2>Rechtsgrundlage</h2>
<p>Artikel 6 Absatz 1 Buchstabe b DSGVO für die Erbringung der Auskunft, die
Sie angefordert haben, und Artikel 6 Absatz 1 Buchstabe f DSGVO für den
sicheren Betrieb des Dienstes. Für das Sitzungsmerkmal und den Speicher in
Ihrem Browser gilt § 25 Absatz 2 Nummer 2 TDDDG.</p>

<h2>Ihre Rechte</h2>
<p>Sie können Auskunft, Berichtigung, Löschung, Einschränkung der
Verarbeitung und Datenübertragbarkeit verlangen und der Verarbeitung
widersprechen (Artikel 15 bis 21 DSGVO). <strong>Praktisch:</strong> weil es
keine Konten gibt und alles nach 24 Stunden gelöscht wird, lässt sich eine
Sitzung nach Ablauf nicht mehr zuordnen — auch nicht auf Ihren Wunsch hin.
Wer vorher löschen möchte, schließt den Browser und meldet sich unter der
obigen Adresse mit der Laufkennung.</p>
<p>Sie können sich bei einer Datenschutzaufsichtsbehörde beschweren,
zuständig ist
{_e(b.get("aufsichtsbehoerde_datenschutz"))
 or "<em>— noch nicht angegeben —</em>"}.</p>"""


def nutzungsbedingungen(b: dict) -> str:
    if gilt_b(b):
        return b_html("nutzungsbedingungen")
    return """
<h2>Was dieser Dienst ist</h2>
<p>Eine <strong>Machbarkeitsauskunft</strong> für Grundstücke in
Nordrhein-Westfalen. Er verbindet offene amtliche Daten mit einem
nachvollziehbaren Regelwerk und weist zu jeder Zahl aus, worauf sie
beruht (ihre Herkunftsstufe), und kennzeichnet Platzhalter und nicht
Ableitbares ausdrücklich.</p>

<h2>Was er nicht ist</h2>
<p>Keine Rechtsberatung. Kein bauordnungsrechtlicher Nachweis. Keine
Genehmigungsprognose. Kein Verkehrswertgutachten nach der ImmoWertV. Keine
Anlageberatung. <strong>Solange die schwächste beteiligte Herkunft
„Platzhalter" ist, taugt das Ergebnis zum Vergleich zweier Grundstücke und
nicht als Grundlage einer Kaufentscheidung.</strong> Das steht unter jeder
Auskunft, und es ist ernst gemeint.</p>

<h2>Was Sie beitragen</h2>
<p>Die eingetragenen Kennwerte sind Ihre Angaben. Der Dienst prüft sie
nicht auf Plausibilität, sondern rechnet mit ihnen und weist aus, dass sie
von Ihnen stammen. Ob ein Wert belegt ist, entscheidet, ob Sie eine Quelle
dazu nennen — nicht der Dienst.</p>

<h2>Verfügbarkeit</h2>
<p>Der Dienst ist eine <strong>Vorschau</strong>. Es gibt keine Zusage zur
Verfügbarkeit, keine Wartungsfenster und keinen Anspruch darauf, dass eine
Auskunft morgen noch abrufbar ist — sie wird nach 24 Stunden gelöscht. Wer
ein Ergebnis behalten will, sichert es als PDF.</p>

<h2>Faire Nutzung</h2>
<p>Jeder Lauf lädt im ungünstigen Fall mehrere Megabyte Geobasisdaten von
offenen Diensten des Landes. Diese Dienste sind kostenlos und nicht auf
automatisierte Massenabfragen ausgelegt. Deshalb: keine Skripte, keine
Reihenabfragen ganzer Straßenzüge, keine Umgehung der Begrenzung. Der Dienst
weist zu häufige Anfragen ab; wer das umgeht, nutzt ihn nicht mehr
bestimmungsgemäß.</p>

<h2>Haftung</h2>
<p>Der Anbieter haftet nach den gesetzlichen Vorschriften für Vorsatz und
grobe Fahrlässigkeit sowie für Schäden aus der Verletzung des Lebens, des
Körpers oder der Gesundheit. Im Übrigen ist die Haftung ausgeschlossen,
soweit gesetzlich zulässig. Der Dienst wird unentgeltlich und ohne
Gewährleistung erbracht.</p>

<h2>Quelltext</h2>
<p>Der Quelltext ist derzeit nicht öffentlich; eine Veröffentlichung ist
vorgesehen. Wie eine Zahl entsteht, legt der Dienst bei jeder Zahl offen:
Herkunft, Fundstelle und Stand stehen auf der Seite.</p>"""


SEITEN = {
    "impressum": ("Impressum", impressum),
    "datenschutz": ("Datenschutzerklärung", datenschutz),
    "nutzungsbedingungen": ("Nutzungsbedingungen", nutzungsbedingungen),
}


def main(argv=None) -> int:
    import argparse
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--vorlage", action="store_true",
                   help="eine leere betreiber.yaml ausgeben")
    p.add_argument("--pruefe", metavar="DATEI",
                   help="nachsehen, welche Pflichtangaben fehlen")
    a = p.parse_args(argv)
    if a.vorlage:
        print(VORLAGE, end="")
        return 0
    if a.pruefe:
        b = lade(a.pruefe)
        fehlt = maengel(b)
        if not fehlt:
            print(f"{a.pruefe}: keine bekannten Luecken.")
            print("  Das ersetzt keine juristische Pruefung.")
            return 0
        print(f"{a.pruefe}: {len(fehlt)} Pflichtangabe(n) fehlen —")
        for m in fehlt:
            print(f"  - {m}")
        return 1
    p.error("--vorlage oder --pruefe angeben")


if __name__ == "__main__":
    raise SystemExit(main())
