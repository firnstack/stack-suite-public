#!/usr/bin/env python3
"""Bauvoranfrage vorbereiten — Vorhabenbeschreibung, Lageplan, Fragenkatalog.

Der eigentliche Zeitgewinn steckt nicht im Rechnen, sondern hier: **jeder rote
Befund ist genau eine Frage an die Behörde** — beziehungsweise ein
Befreiungsbedarf nach § 31 Abs. 2 BauGB oder eine Abweichung nach § 69 BauO
NRW. Dieses Modul leitet den Fragenkatalog aus den Befunden ab, statt ihn von
Hand zusammenzustellen.

    python3 voranfrage.py kennzahlen.json --variante B \\
        --vorhaben "Neubau eines Wohngebäudes in demontierbarer Bauweise" \\
        --antragsteller "OpenCircularity UG" --output voranfrage.html

Kein Formular und kein Ersatz für den Bauvorlageberechtigten: das Ergebnis ist
eine strukturierte Gesprächsgrundlage, die man einem Architekten oder der
Bauaufsicht vorlegt.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import math
import sys
from datetime import date
from pathlib import Path

import stil as ST
import beispielrechnung as BR
import entscheide
import _pfade  # noqa: F401
from sitecontext.belege import erfunden
from sitecontext import herkunft as HK

VERSION = "0.2"

# --------------------------------------------------------------------------
# Zwei Adressaten, zwei Dokumente
# --------------------------------------------------------------------------
# Die Auskunft beantwortet „was darf dieses Grundstueck kosten". Die
# Voranfrage fragt die Bauaufsicht, was gebaut werden darf. Das ist nicht
# dasselbe Dokument mit anderem Deckblatt: die Kalkulation geht die Behoerde
# nichts an, und was ein Erwerber zu zahlen bereit waere, gehoert nicht in
# eine Akte, die nach dem IFG NRW einsehbar sein kann. Ein Anhang, der den
# tragbaren Grundstueckspreis nennt, verhandelt gegen den eigenen Mandanten.
#
# Deshalb wird nicht gefiltert, was verdaechtig aussieht, sondern jede
# offene Annahme muss in genau einer der beiden Listen stehen. Eine neue,
# die in keiner steht, laesst die Pruefung scheitern — sie soll nicht still
# in einem Behoerdendokument landen und auch nicht still daraus verschwinden.
PLANUNGSRECHTLICH = {
    "rechtsfall", "geschosse", "bauhuelle", "grz_max", "gfz_max",
    "grz_ii_max", "vollgeschosse_max", "gh_max_m", "bezugspunkt_m_nhn",
    "gelaende_m_nhn", "bauweise", "baugrenzen", "erschliessung",
    "abstandsflaeche_faktor", "grundstueck_m2", "flurstueck",
    # Wasserrecht, aber oeffentlich-rechtliche Baubeschraenkung: die
    # Bauaufsicht muss die Wasserbehoerde ohnehin beteiligen, und eine
    # Voranfrage, die die Lage im Ueberschwemmungsgebiet verschweigt, fragt
    # an der entscheidenden Stelle vorbei.
    "ueberschwemmungsgebiet",
    # Ebenfalls Wasserrecht und ebenfalls eine oeffentlich-rechtliche
    # Baubeschraenkung: die Bauaufsicht beteiligt die Wasserbehoerde, und in
    # Zone I oder II entscheidet sich an ihr, ob das Vorhaben ueberhaupt
    # genehmigungsfaehig ist.
    "wasserschutzgebiet",
    # Die Lage in der Gefahrenkarte: § 78b Abs. 1 Nr. 1 WHG verlangt die
    # Beruecksichtigung in der Abwaegung, und die Bauaufsicht beteiligt die
    # Wasserbehoerde. Gehoert in den Anhang.
    "hochwassergefahr",
    # Laerm traegt kein Bauverbot, gehoert aber trotzdem hierher: die
    # Frage nach gesunden Wohnverhaeltnissen (§ 1 Abs. 6 Nr. 1 BauGB, im
    # unbeplanten Innenbereich § 34 Abs. 1 BauGB) entscheidet die
    # Bauaufsicht, nicht der Rechner. Eine Voranfrage, die die Lage in der
    # Laermkarte verschweigt, laesst genau die Frage weg, auf die der
    # Bescheid eine Auflage schreiben wird.
    "umgebungslaerm",
}
WIRTSCHAFTLICH = {
    "bodenrichtwert_eur_je_m2", "kg300_400_eur_je_m2_bgf",
    "kennwerte_je_gewerk", "wohnflaeche_je_bgf", "verkaufspreis_eur_je_m2_wfl",
    "vertriebskosten_anteil", "baunebenkosten_anteil", "wagnis_gewinn_anteil",
    "finanzierung_anteil", "kg100_200_eur_je_m2_grundstueck",
    "kg500_anteil_kg300_400", "kg600_eur", "notar_und_grundbuch", "makler",
    "stellplatzschluessel_je_we", "kosten_je_stellplatz_eur",
    "kalkulationsgrundlage",
}


def einordnen(namen) -> tuple[list[str], list[str]]:
    """Offene Annahmen trennen. Unbekanntes ist ein Fehler, keine Kategorie."""
    unbekannt = [n for n in namen
                 if n not in PLANUNGSRECHTLICH and n not in WIRTSCHAFTLICH]
    if unbekannt:
        raise SystemExit(
            "Die Annahme(n) " + ", ".join(sorted(unbekannt)) + " sind in "
            "voranfrage.py weder als planungsrechtlich noch als "
            "wirtschaftlich eingeordnet. Eine Voranfrage geht an eine "
            "Behoerde: was dort steht und was nicht, wird entschieden und "
            "nicht geraten. Bitte in PLANUNGSRECHTLICH oder WIRTSCHAFTLICH "
            "eintragen.")
    return ([n for n in namen if n in PLANUNGSRECHTLICH],
            [n for n in namen if n in WIRTSCHAFTLICH])


# --------------------------------------------------------------------------
# Fragenkatalog aus Befunden
# --------------------------------------------------------------------------
# E6 (#216, Chat 01 28.11.2026): Die Voranfrage nannte den angenommenen
# § 34 an zwei Stellen wie eine Tatsache — im Kopf „Rechtsrahmen § 34“ und in
# der Frage „Im unbeplanten Innenbereich …“. Ob ein Bebauungsplan gilt, hat
# die Auskunft nicht geprüft, solange die Herkunft von `rechtsfall` nicht
# belegt ist. Die Bauaufsicht bestimmt den Rechtsfall ohnehin selbst; der
# Fehler verschob nicht den Ausgang, aber den Eindruck beim Anwender.
# Wortlaut geht an das Bauamt: der Gründer liest ihn vor dem Deploy.
ANGENOMMEN = "(angenommen, nicht belegt)"


def rechtsfall_belegt(auskunft: dict | None) -> bool:
    """Ob die Herkunft von `rechtsfall` belegt ist (HK.BELEGT).

    Ohne Auskunft weiß dieses Blatt es nicht — dann gilt die sichere Seite:
    nicht belegt."""
    for a in ((auskunft or {}).get("annahmen") or {}).get("annahmen") or []:
        if a.get("name") == "rechtsfall":
            return a.get("herkunft") in HK.BELEGT
    return False


def rechtsrahmen_text(rechtsfall: str, belegt: bool) -> str:
    return rechtsfall if belegt else f"{rechtsfall} {ANGENOMMEN}"


def fragen_ableiten(variante: dict, regelwerk: dict, kontext: dict,
                    rechtsfall_belegt: bool = False) -> list[dict]:
    k = variante["kennzahlen"]
    fragen: list[dict] = []
    intern: list[dict] = []

    def frage(gruppe, text, grundlage, befund=None):
        fragen.append({"gruppe": gruppe, "text": text, "grundlage": grundlage, "befund": befund})

    for b in variante["befunde"]:
        regel, art = b.get("regel"), b["art"]
        if regel == "Grundstücksgrenze":
            intern.append({"text": "Der Baukörper liegt teilweise außerhalb des Grundstücks. "
                                   "Vor der Anfrage im Entwurf zu bereinigen.", "befund": b["text"]})
        elif regel == "Baugrenze" and art == "rot":
            frage("Befreiung", "Das Vorhaben überschreitet die festgesetzte Baugrenze. Wird eine "
                               "Befreiung nach § 31 Abs. 2 BauGB in Aussicht gestellt?",
                  "§ 31 Abs. 2 BauGB · Festsetzung überbaubare Grundstücksfläche", b["text"])
        elif regel == "Baugrenze":
            frage("Auslegung", "Für das Grundstück liegt uns keine Abgrenzung der überbaubaren "
                               "Grundstücksfläche vor. Können Sie die maßgeblichen Baugrenzen bestätigen?",
                  "§ 23 BauNVO", b["text"])
        elif regel == "BauNVO-Fassung":
            frage("Auslegung", "Wann wurde der Entwurf des Bebauungsplans öffentlich "
                               "ausgelegt? Davon hängt ab, nach welcher Fassung der BauNVO "
                               "er zu lesen ist.",
                  "§§ 25 bis 25g BauNVO · § 3 Abs. 2 BauGB", b["text"])
        elif regel == "Abstandsfläche":
            frage("Abweichung", "Die Abstandsfläche liegt nicht vollständig auf dem Baugrundstück. "
                                "Wird eine Abweichung nach § 69 BauO NRW in Aussicht gestellt, oder "
                                "ist eine Übernahme auf das Nachbargrundstück (Baulast) erforderlich?",
                  "§ 6 BauO NRW · § 69 BauO NRW", b["text"])
        elif regel in ("GRZ", "GRZ II", "GFZ", "Vollgeschosse", "Gebäudehöhe") and art == "rot":
            frage("Befreiung", f"Die Festsetzung zum Maß der baulichen Nutzung ({regel}) wird "
                               f"überschritten. Ist eine Befreiung nach § 31 Abs. 2 BauGB möglich, "
                               f"und welche Begründung hielten Sie für tragfähig?",
                  "§ 31 Abs. 2 BauGB · §§ 16 ff. BauNVO", b["text"])
        elif regel in ("GRZ", "GFZ") and art == "gelb" and rechtsfall_belegt:
            frage("Auslegung", f"Im unbeplanten Innenbereich lässt sich der maßgebliche Rahmen für "
                               f"{regel} aus unseren Unterlagen nicht bestimmen. Welchen Rahmen hält "
                               f"die Bauaufsicht für die nähere Umgebung für maßgeblich?",
                  "§ 34 Abs. 1 BauGB", b["text"])
        elif regel in ("GRZ", "GFZ") and art == "gelb":
            frage("Auslegung", f"Ob für das Grundstück ein Bebauungsplan gilt, haben wir nicht "
                               f"geprüft; angenommen ist der unbeplante Innenbereich nach § 34 BauGB. "
                               f"Falls ein Bebauungsplan gilt: Welche {regel} setzt er fest? Falls "
                               f"nicht: Welchen Rahmen für die {regel} hält die Bauaufsicht für die "
                               f"nähere Umgebung für maßgeblich?",
                  "§ 30 Abs. 1 BauGB · § 34 Abs. 1 BauGB", b["text"])
        elif regel == "Kontext":
            frage("Auslegung", "Das Vorhaben überragt die vorhandene Bebauung der näheren Umgebung. "
                               "Fügt es sich nach dem Maß der baulichen Nutzung noch ein?",
                  "§ 34 Abs. 1 BauGB", b["text"])

    herkunft = regelwerk.get("herkunft", {})
    if str(herkunft.get("bezugspunkt_m_nhn", "")).startswith("Platzhalter"):
        frage("Auslegung", "Für die Höhenlage liegt uns kein festgesetzter Bezugspunkt vor; gerechnet "
                           f"wurde ab {regelwerk['bezugspunkt_m_nhn']} m NHN (Gelände). Welcher "
                           "Bezugspunkt ist maßgeblich?",
              "Festsetzung Höhenlage · § 18 BauNVO")
    platzhalter = [f for f, h in herkunft.items() if str(h).startswith("Platzhalter")
                   and f not in ("bezugspunkt_m_nhn", "geschosshoehe_m", "bgf_je_geschossflaeche")]
    if platzhalter:
        frage("Auslegung", "Folgende Werte konnten wir keiner Festsetzung entnehmen und haben sie "
                           f"angenommen: {', '.join(platzhalter)}. Bitte um Bestätigung oder Korrektur.",
              "Auskunft zur Beschlusslage")

    # Immer zu stellen — unabhängig von den Befunden
    frage("Grundsatz", f"Ist die vorgesehene Nutzung ({regelwerk.get('art_der_nutzung') or 'siehe Vorhaben'}) "
                       "an diesem Standort planungsrechtlich zulässig?",
          "§ 30 / § 34 BauGB")
    frage("Grundsatz", "Gilt die Erschließung (Zufahrt, Wasser, Abwasser, Strom) als gesichert?",
          "§ 30 Abs. 1 BauGB")
    frage("Grundsatz", "Welcher Stellplatzschlüssel ist anzusetzen, und werden Stellplätze und "
                       "Zufahrten auf die GRZ angerechnet?",
          "§ 19 Abs. 4 BauNVO · kommunale Stellplatzsatzung")
    frage("Grundsatz", "Sind Altlasten, Kampfmittel, Denkmalschutz oder Baulasten bekannt, die dem "
                       "Vorhaben entgegenstehen?",
          "Auskunft der Fachämter")
    frage("Bauweise", "Das Vorhaben ist als demontierbare, trocken gefügte Konstruktion geplant, deren "
                      "Bauteile am Ende der Nutzung zurückgebaut und wiederverwendet werden sollen. "
                      "Bestehen dagegen aus bauordnungsrechtlicher Sicht grundsätzliche Bedenken, "
                      "insbesondere zu Standsicherheit, Brand- und Schallschutz?",
          "§ 3 BauO NRW · Nachweisführung im Bauantrag")
    return fragen, intern


# --------------------------------------------------------------------------
# Lageplan als SVG
# --------------------------------------------------------------------------
def lageplan_svg(kontext: dict, regelwerk: dict, variante: dict, breite_px: int = 720) -> str:
    punkte = []
    punkte += kontext["grundstueck"]["ring_lokal"]
    for n in kontext.get("nachbarbebauung", []):
        punkte += n["ring_lokal"]
    if regelwerk.get("baufenster_lokal"):
        punkte += regelwerk["baufenster_lokal"]
    for k in variante["baukoerper"]:
        punkte += k["ring_lokal"]
        for f in k.get("abstandsflaechen", []):
            punkte += f["polygon"]
    xs = [p[0] for p in punkte]
    ys = [p[1] for p in punkte]
    rand = 8.0
    x0, x1 = min(xs) - rand, max(xs) + rand
    y0, y1 = min(ys) - rand, max(ys) + rand
    spanne_x, spanne_y = x1 - x0, y1 - y0
    massstab = breite_px / spanne_x                      # Pixel je Meter
    hoehe_px = round(spanne_y * massstab)

    def pfad(ring):
        return " ".join(f"{(p[0]-x0)*massstab:.1f},{(y1-p[1])*massstab:.1f}" for p in ring)

    teile = [f'<svg viewBox="0 0 {breite_px} {hoehe_px}" width="100%" role="img" '
             f'aria-label="Lageplanskizze der Variante {html.escape(variante["name"])}">']
    for n in kontext.get("nachbarbebauung", []):
        teile.append(f'<polygon points="{pfad(n["ring_lokal"])}" fill="#e6e9ec" stroke="#8c959f" stroke-width="1"/>')
    teile.append(f'<polygon points="{pfad(kontext["grundstueck"]["ring_lokal"])}" fill="none" '
                 f'stroke="#1a7f37" stroke-width="2"/>')
    if regelwerk.get("baufenster_lokal"):
        teile.append(f'<polygon points="{pfad(regelwerk["baufenster_lokal"])}" fill="none" '
                     f'stroke="#8250df" stroke-width="1.5" stroke-dasharray="6 4"/>')
    for k in variante["baukoerper"]:
        for f in k.get("abstandsflaechen", []):
            farbe = "#8250df" if f.get("auf_grundstueck", True) else "#cf222e"
            teile.append(f'<polygon points="{pfad(f["polygon"])}" fill="{farbe}" fill-opacity="0.13" '
                         f'stroke="{farbe}" stroke-width="0.6" stroke-dasharray="3 3"/>')
    for k in variante["baukoerper"]:
        mx = sum(p[0] for p in k["ring_lokal"]) / len(k["ring_lokal"])
        my = sum(p[1] for p in k["ring_lokal"]) / len(k["ring_lokal"])
        teile.append(f'<polygon points="{pfad(k["ring_lokal"])}" fill="#0969da" fill-opacity="0.75" '
                     f'stroke="#0a3069" stroke-width="1.2"/>')
        teile.append(f'<text x="{(mx-x0)*massstab:.1f}" y="{(y1-my)*massstab:.1f}" fill="#fff" '
                     f'font-size="12" font-family="sans-serif" text-anchor="middle" '
                     f'dominant-baseline="middle">{html.escape(k["id"])} · {k["geschosse"]} G</text>')
    # Nordpfeil (lokales +y ist UTM-Nord) und Maszstabsbalken
    teile.append(f'<g transform="translate({breite_px-38},28)"><line x1="0" y1="16" x2="0" y2="-16" '
                 f'stroke="#1f2328" stroke-width="1.5"/><polygon points="0,-20 -4,-10 4,-10" fill="#1f2328"/>'
                 f'<text x="0" y="30" font-size="11" font-family="sans-serif" text-anchor="middle" '
                 f'fill="#1f2328">N</text></g>')
    for kandidat in (10, 20, 25, 50, 100):
        if kandidat * massstab <= breite_px * 0.3:
            balken = kandidat
    laenge = balken * massstab
    teile.append(f'<g transform="translate(14,{hoehe_px-18})">'
                 f'<line x1="0" y1="0" x2="{laenge:.1f}" y2="0" stroke="#1f2328" stroke-width="2"/>'
                 f'<line x1="0" y1="-4" x2="0" y2="4" stroke="#1f2328" stroke-width="2"/>'
                 f'<line x1="{laenge:.1f}" y1="-4" x2="{laenge:.1f}" y2="4" stroke="#1f2328" stroke-width="2"/>'
                 f'<text x="{laenge/2:.1f}" y="-7" font-size="11" font-family="sans-serif" '
                 f'text-anchor="middle" fill="#1f2328">{balken} m</text></g>')
    teile.append("</svg>")
    return "\n".join(teile)


# --------------------------------------------------------------------------
def fassung_zeile(f: dict | None) -> str:
    """BauNVO-Fassung im Rechtsrahmen (#127): nie still die geltende."""
    if not f or not f.get("relevant"):
        return ""
    e = html.escape
    if not f.get("fassung"):
        return ('  <dt>BauNVO-Fassung</dt><dd>nicht bestimmt — Datum der öffentlichen '
                'Auslegung fehlt (§§ 25 bis 25g BauNVO)</dd>')
    return (f'  <dt>BauNVO-Fassung</dt><dd>{e(f["fassung"])} · ausgelegt am '
            f'{e(f["ausgelegt_am"])}</dd>')


def abstand_vermerk(af: dict | None, variante: dict) -> str:
    """Faktor nach § 6 Abs. 5 mit Herleitung — und was diese Anfrage NICHT annimmt.

    Die Tabelle oben zeigt immer die strenge Tiefe: eine Annahme der Studie
    nach Satz 5 (`nutzer_gesetzt`) nimmt die Bauvoranfrage nicht an
    (DR-0020 Nachtrag II, Schutzregel; DR-0032 Auflage 4).
    """
    e = html.escape
    teile = []
    if af:
        teile.append(f'<p class="u">Faktor {af["wert"]}: {e(af["herleitung"])}.'
                     + (" " + " ".join(e(v) + "." for v in af["vermerk"]) if af["vermerk"] else "")
                     + "</p>")
        teile.append('<p class="u">Nicht gerechnet: ' + " ".join(e(t) + "." for t in af["nicht_gerechnet"])
                     + "</p>")
    if any(b.get("regel") == "Ihre Annahme" and b["art"] == "hinweis" for b in variante["befunde"]):
        teile.append('<p class="u">Die Studie rechnet zusätzlich mit einer eigenen Annahme nach '
                     '§ 6 Abs. 5 Satz 5 BauO NRW (3 m). Sie ist nicht Teil dieser Anfrage; '
                     'die Tabelle zeigt die Tiefe ohne sie.</p>')
    return "\n".join(teile)


def grz_ii_vermerk(g: dict | None) -> str:
    """Herleitung der GRZ-II-Grenze und was guenstiger sein kann — nie gerechnet."""
    if not g:
        return '<p class="u">GRZ II: keine Grenze nach § 19 Abs. 4 BauNVO im Regelwerk.</p>'
    e = html.escape
    return (f'<p class="u">GRZ II, Grenze {g["wert"]}: {e(g["herleitung"])}.</p>'
            f'<p class="u">Günstiger sein kann, geht aber nicht in die Rechnung: '
            f'{" ".join(e(t) for t in g["guenstiger"])}</p>')


def zeile(label, ist, zulaessig, ampel):
    farbe = {"gruen": "a-gruen", "gelb": "a-gelb", "rot": "a-rot", "": ""}[ampel]
    zeichen = {"gruen": "eingehalten", "gelb": "zu klären", "rot": "überschritten", "": "—"}[ampel]
    return (f"<tr><td>{label}</td><td class='z'>{ist}</td><td class='z'>{zulaessig}</td>"
            f"<td><span class='ampel {farbe}'>{zeichen}</span></td></tr>")


def grundlage_block(auskunft: dict | None, hash_auskunft: str) -> str:
    """Worauf diese Voranfrage steht — und was daran noch offen ist.

    Belegt wird die Auskunft selbst, nicht dieses Dokument: gehasht ist die
    `machbarkeit.json`, und dieses Blatt nennt den Hash. Dieselbe Auskunft
    ergibt damit denselben Beleg, egal in welcher Schrift sie gesetzt ist.
    """
    if not auskunft:
        return ""
    e = html.escape
    offen = (auskunft.get("annahmen") or {}).get("tragend_offen") or []
    planung, _wirtschaft = einordnen(offen)
    namen = {x["name"]: x for x in
             (auskunft.get("annahmen") or {}).get("annahmen") or []}
    zeilen = "".join(
        f"<li><strong>{e(n)}</strong> — "
        f"{e(namen.get(n, {}).get('begruendung') or 'noch nicht belegt')}</li>"
        for n in planung)
    liste = (f"<p>Planungsrechtlich noch nicht belegt und damit Gegenstand "
             f"der Fragen unten:</p><ul class='offen'>{zeilen}</ul>"
             if planung else
             "<p>Planungsrechtlich ist in der zugrunde liegenden Auskunft "
             "nichts mehr offen.</p>")
    return f"""<h2>Grundlage dieser Voranfrage</h2>
<p class="u">Maschinell erzeugte Machbarkeitsauskunft vom
   {e(str(auskunft.get('erzeugt_am') or '—'))}, Rechtsrahmen
   {e(rechtsrahmen_text(auskunft['rechtsfall'], rechtsfall_belegt(auskunft))
      if auskunft.get('rechtsfall') else '—')}. Belegt ist die Auskunft selbst:
   <code>{e(hash_auskunft[:23])}…</code>. Dieses Blatt ist eine Ansicht davon —
   wer denselben Beleg hat, hat dieselben Zahlen, unabhängig von Schrift und
   Satz.</p>
{liste}
<p class="u">Die wirtschaftliche Seite der Auskunft — Erlös, Kosten und der
   tragbare Grundstückspreis — steht bewusst nicht in diesem Dokument. Sie
   gehört dem Vorhabenträger und nicht in die Bauakte.</p>"""


def baue_html(kennzahlen: dict, kontext: dict, variante: dict, unterlagen: dict | None,
              vorhaben: str, antragsteller: str, adresse: str,
              auskunft: dict | None = None, hash_auskunft: str = "",
              vermerk: str | None = None) -> str:
    r = kennzahlen["regelwerk"]
    k = variante["kennzahlen"]
    belegt = rechtsfall_belegt(auskunft)
    fragen, intern = fragen_ableiten(variante, r, kontext, belegt)
    e = html.escape

    def ampel_fuer(regel):
        arten = [b["art"] for b in variante["befunde"] if b.get("regel") == regel]
        return "rot" if "rot" in arten else ("gelb" if "gelb" in arten else "gruen")

    zeilen = [
        zeile("Grundfläche (GR)", f"{k['grundflaeche_m2']:.0f} m²", "—", ""),
        zeile("GRZ", f"{k['grz']:.3f}", f"{r['grz_max'] if r['grz_max'] is not None else 'nicht bestimmt'}", ampel_fuer("GRZ")),
        zeile("GRZ II (§ 19 Abs. 4 BauNVO)", f"{k['grz_ii']:.3f}",
              f"{k['grz_ii_grenze']['wert']}" if k.get("grz_ii_grenze") else "—",
              ampel_fuer("GRZ II")),
        zeile("Geschossfläche (GF)", f"{k['geschossflaeche_m2']:.0f} m²", "—", ""),
        zeile("GFZ", f"{k['gfz']:.3f}", f"{r['gfz_max'] if r['gfz_max'] is not None else 'nicht bestimmt'}", ampel_fuer("GFZ")),
        zeile("Vollgeschosse", f"{max(b['geschosse'] for b in variante['baukoerper'])}",
              f"{r.get('vollgeschosse_max') or '—'}", ampel_fuer("Vollgeschosse")),
        zeile("Gebäudehöhe über Bezugspunkt", f"{k['gebaeudehoehe_max_m']:.2f} m",
              f"{r.get('gh_max_m') or '—'} m", ampel_fuer("Gebäudehöhe")),
        zeile("Brutto-Grundfläche (überschlägig)", f"{k['bgf_m2']:.0f} m²", "—", ""),
        zeile("Brutto-Rauminhalt", f"{k['brutto_rauminhalt_m3']:.0f} m³", "—", ""),
    ]

    af_zeilen = []
    af_nicht = list(dict.fromkeys(t for kb in variante["baukoerper"]
                                  for t in kb.get("abstandsflaeche_nicht_gerechnet", [])))
    for kb in variante["baukoerper"]:
        for f in kb.get("abstandsflaechen", []):
            af_zeilen.append(
                f"<tr><td>{e(kb['id'])} · Wand {f['wand']}</td><td class='z'>{f['laenge_m']:.2f} m</td>"
                f"<td class='z'>{f.get('h_m', 0):.2f} m</td>"
                f"<td>{e(f.get('grundlage', ''))}</td>"
                f"<td class='z'>{f.get('tiefe_streng_m', f['tiefe_m']):.2f} m</td><td>"
                f"<span class='ampel {'a-gruen' if f.get('auf_grundstueck_streng', f.get('auf_grundstueck')) else 'a-rot'}'>"
                f"{'auf dem Grundstück' if f.get('auf_grundstueck_streng', f.get('auf_grundstueck')) else 'ragt hinaus'}</span></td></tr>")

    gruppen: dict[str, list] = {}
    for f in fragen:
        gruppen.setdefault(f["gruppe"], []).append(f)
    reihenfolge = ["Befreiung", "Abweichung", "Auslegung", "Grundsatz", "Bauweise"]
    nummer = 0
    fragen_html = []
    for g in reihenfolge:
        if g not in gruppen:
            continue
        fragen_html.append(f"<h3>{e(g)}</h3>")
        for f in gruppen[g]:
            nummer += 1
            fragen_html.append(
                f"<div class='frage'><div class='nr'>{nummer}</div><div><p>{e(f['text'])}</p>"
                f"<p class='gl'>{e(f['grundlage'])}"
                + (f" · <em>Anlass: {e(f['befund'])}</em>" if f.get("befund") else "")
                + "</p></div></div>")

    anlagen = ""
    if unterlagen and unterlagen.get("eintraege"):
        reihen = "".join(
            f"<tr><td>{e(u['id'])}</td><td>{e(u['titel'])}</td><td>{e(u.get('typ',''))}</td>"
            f"<td>{e(str(u.get('stand') or '—'))}</td><td><code>{e(u['sha256'][:12])}</code></td>"
            f"<td>{e(u.get('datenklasse',''))}</td></tr>" for u in unterlagen["eintraege"])
        anlagen = (f"<h2>Anlagenverzeichnis</h2><table><thead><tr><th>Nr.</th><th>Unterlage</th>"
                   f"<th>Typ</th><th>Stand</th><th>SHA-256</th><th>Klasse</th></tr></thead>"
                   f"<tbody>{reihen}</tbody></table>")

    intern_html = ""
    if intern:
        intern_html = ("<div class='warn'><strong>Vor dem Versand zu bereinigen:</strong><ul>"
                       + "".join(f"<li>{e(i['text'])} <em>({e(i['befund'])})</em></li>" for i in intern)
                       + "</ul></div>")

    synthetisch = bool(erfunden(kontext))
    warnung = ("<div class='warn'><strong>Synthetischer Kontext.</strong> Diese Voranfrage beruht auf "
               "erfundenen Beispieldaten und ist nicht versandfähig.</div>") if synthetisch else ""
    # #128: Kennzahlen aus einem gespeicherten Lauf koennen von vor einem
    # Entscheid sein, der Abstandsflaeche, Gebaeudeklasse oder GRZ II
    # aendert. In eine Bauakte gehoert das nicht still.
    ueberholt = entscheide.saetze("kennzahlen", kennzahlen)
    if ueberholt:
        warnung += ("<div class='warn'><strong>Die Kennzahlen sind älter als geltende "
                    "Entscheide — vor dem Versand neu rechnen.</strong><ul>"
                    + "".join(f"<li>{e(x)}</li>" for x in ueberholt) + "</ul></div>")

    return f"""<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e((vermerk + " · ") if vermerk else "")}Bauvoranfrage — {e(kontext['grundstueck']['kennung'])}</title><style>
 *{{box-sizing:border-box}}
 body{{font:15px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
      margin:0 auto;padding:2.5rem 2rem 4rem;max-width:920px;color:#1f2328;background:#fff}}
 h1{{font-size:1.5rem;margin:0 0 .3rem}} h2{{font-size:1.05rem;margin:2.2rem 0 .7rem;
      padding-bottom:.3rem;border-bottom:1px solid #d8dee4}}
 h3{{font-size:.85rem;text-transform:uppercase;letter-spacing:.05em;color:#57606a;margin:1.6rem 0 .6rem}}
 .u{{color:#57606a;font-size:.9rem;margin:0 0 1.4rem}}
 .kopf{{display:grid;grid-template-columns:150px 1fr;gap:.3rem 1rem;font-size:.9rem;margin:1.2rem 0}}
 .kopf dt{{color:#57606a}} .kopf dd{{margin:0}}
 .warn{{background:#fff8c5;border-left:3px solid #d4a72c;padding:.7rem 1rem;margin:1.2rem 0;
      font-size:.88rem;border-radius:0 4px 4px 0}}
 .warn ul{{margin:.4rem 0 0;padding-left:1.1rem}}
 table{{border-collapse:collapse;width:100%;font-size:.88rem;margin:.6rem 0 1rem}}
 th,td{{text-align:left;padding:.4rem .6rem;border-bottom:1px solid #d8dee4;vertical-align:top}}
 th{{color:#57606a;font-size:.72rem;text-transform:uppercase;letter-spacing:.04em}}
 td.z{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
 .ampel{{display:inline-block;padding:.1rem .45rem;border-radius:99px;font-size:.72rem;font-weight:600}}
 .a-gruen{{background:#ddf4e4;color:#116329}} .a-gelb{{background:#fff8c5;color:#7d4e00}}
 .a-rot{{background:#ffebe9;color:#a40e26}}
 .frage{{display:grid;grid-template-columns:34px 1fr;gap:.2rem .6rem;padding:.7rem 0;
      border-bottom:1px solid #eaeef2}}
 .frage .nr{{font-weight:600;color:#57606a}} .frage p{{margin:0}}
 .frage .gl{{font-size:.78rem;color:#57606a;margin-top:.25rem}}
 .plan{{border:1px solid #d8dee4;border-radius:6px;padding:.8rem;background:#fff}}
 .legende{{display:flex;gap:1rem;flex-wrap:wrap;font-size:.75rem;color:#57606a;margin-top:.5rem}}
 .legende i{{display:inline-block;width:10px;height:10px;margin-right:.3rem;border-radius:2px}}
 code{{font:.8rem ui-monospace,Menlo,monospace;background:#eef1f4;padding:.05rem .3rem;border-radius:3px}}
 .fuss{{margin-top:2.5rem;padding-top:.9rem;border-top:1px solid #d8dee4;color:#57606a;font-size:.8rem}}
 ul.offen{{margin:.4rem 0 1.2rem;padding-left:1.1rem;font-size:.9rem}}
 ul.offen li{{margin:.25rem 0}}
 .drucken{{position:fixed;top:1rem;right:1rem;font:inherit;font-size:.85rem;
      padding:.4rem .9rem;border:1px solid #d8dee4;border-radius:6px;
      background:#fff;color:#1f2328;cursor:pointer}}
 .drucken:hover{{border-color:#57606a}}
 @media print{{
   body{{padding:0;max-width:none;font-size:10.5pt}}
   .drucken{{display:none}}
   h2{{page-break-after:avoid}}
   .frage,tr,li,.plan,.kopf{{page-break-inside:avoid}}
   .plan svg{{max-width:100%;height:auto}}
   a[href]::after{{content:""}}
   .warn{{border-left-width:2px}}
 }}
 @page{{size:A4;margin:18mm 16mm 20mm}}
{(ST.css(dunkel=False) + BR.STIL) if vermerk else ""}</style></head><body>
{BR.seitenkopf() if vermerk else ""}
<button class="drucken" onclick="window.print()">Als PDF sichern</button>
<h1>Bauvoranfrage — Gesprächsgrundlage</h1>
<p class="u">Erzeugt am {date.today().isoformat()} aus der Kubatur-Studie, Variante {e(variante['name'])} ·
   stack-suite/kubatur/voranfrage.py {VERSION}</p>
{warnung}{intern_html}
<dl class="kopf">
  <dt>Vorhaben</dt><dd>{e(vorhaben)}</dd>
  <dt>Antragsteller</dt><dd>{e(antragsteller)}</dd>
  <dt>Grundstück</dt><dd>{e(kontext['grundstueck']['kennung'])} ·
      {kontext['grundstueck']['flaeche_m2']:.0f} m²{(' · ' + e(adresse)) if adresse else ''}</dd>
  <dt>Lage</dt><dd>ETRS89/UTM32 {kontext['bezugspunkt']['utm32_e']:.0f} /
      {kontext['bezugspunkt']['utm32_n']:.0f} · Gelände {kontext['bezugspunkt']['gelaende_m_nhn']:.2f} m NHN</dd>
  <dt>Rechtsrahmen</dt><dd>{e(rechtsrahmen_text(r['rechtsfall'], belegt))} · {e(str(r['quelle'].get('dokument')))}
      {('· Stand ' + e(str(r['quelle'].get('stand')))) if r['quelle'].get('stand') else ''}</dd>
{fassung_zeile(r.get("baunvo_fassung"))}
  <dt>Höhenbezug</dt><dd>{r['bezugspunkt_m_nhn']:.2f} m NHN —
      {e(str(r.get('bezugspunkt_beschreibung') or r['herkunft'].get('bezugspunkt_m_nhn','')))}</dd>
</dl>

{grundlage_block(auskunft, hash_auskunft)}

<h2>Vorhabenbeschreibung</h2>
<table><thead><tr><th>Baukörper</th><th>Grundfläche</th><th>Geschosse</th><th>Höhe über Gelände</th>
  <th>GH über Bezugspunkt</th></tr></thead><tbody>
  {''.join(f"<tr><td>{e(b['id'])}</td><td class='z'>{b['grundflaeche_m2']:.0f} m²</td>"
           f"<td class='z'>{b['geschosse']}</td><td class='z'>{b['hoehe_m']:.2f} m</td>"
           f"<td class='z'>{b['gebaeudehoehe_ueber_bezug_m']:.2f} m</td></tr>"
           for b in variante['baukoerper'])}
</tbody></table>

<h2>Maß der baulichen Nutzung</h2>
<table><thead><tr><th>Kennwert</th><th>Vorhaben</th><th>zulässig</th><th>Beurteilung</th></tr></thead>
<tbody>{''.join(zeilen)}</tbody></table>

{grz_ii_vermerk(k.get("grz_ii_grenze"))}

<h2>Abstandsflächen</h2>
<p class="u">Vereinfachte Prüfung: je Wand senkrecht nach außen abgetragen, Tiefe
  {r['abstandsflaeche_faktor']} × H, mindestens {r['abstandsflaeche_min_m']} m
  ({e(r.get('abstandsflaeche_grundlage',''))}). H ist die Wandhöhe mit dem Dachzuschlag
  nach § 6 Abs. 4 Satz 7 BauO NRW. Vorbauten und Privilegierungen sind nicht berücksichtigt.</p>
<table><thead><tr><th>Wand</th><th>Länge</th><th>H</th><th>Grundlage</th><th>Tiefe</th><th>Lage</th></tr></thead>
<tbody>{''.join(af_zeilen)}</tbody></table>
<p class="u">Nicht gerechnet: {' '.join(e(t) for t in af_nicht)}</p>
{abstand_vermerk(r.get("abstandsflaeche"), variante)}

<h2>Lageplanskizze</h2>
<div class="plan">{lageplan_svg(kontext, r, variante)}</div>
<p class="legende"><span><i style="background:#0969da"></i>Vorhaben</span>
  <span><i style="background:#1a7f37"></i>Grundstücksgrenze</span>
  <span><i style="background:#8250df"></i>Baufenster / Abstandsflächen</span>
  <span><i style="background:#e6e9ec"></i>Bestand</span>
  <span>Norden oben · Kontext aus LoD2 und DGM1, Geobasis NRW</span></p>

<h2>Fragen an die Bauaufsicht</h2>
{''.join(fragen_html)}

{anlagen}

<div class="fuss">
<p><strong>Vorbehalt.</strong> Diese Zusammenstellung ist eine Studie, kein Bauantrag und keine
Bauvorlage. Die Kennzahlen sind überschlägig ermittelt: Brutto-Grundfläche ohne Abzüge nach
DIN 277, Abstandsflächen vereinfacht, Geländehöhen aus dem DGM1 ohne Interpolation. Maßgeblich
sind die Festsetzungen des Bebauungsplans und die Beurteilung durch die Bauaufsicht.</p>
<p>Kontextmodell: <code>{e(kennzahlen.get('kontext', {}).get('sha256', '—')[:16])}</code> ·
Rechtsrahmen: <code>{e(str(r['quelle'].get('sha256', '—'))[:16])}</code> ·
Rechnung: {e(kennzahlen.get('gerechnet_von', ''))}</p>
</div>
</body></html>
"""


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kennzahlen", help="kennzahlen.json aus kennzahlen.py")
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--unterlagen", default="unterlagen.json")
    p.add_argument("--auskunft", default="machbarkeit.json",
                   help="machbarkeit.json — belegt wird sie, nicht dieses Blatt")
    p.add_argument("--variante", required=True)
    p.add_argument("--vorhaben", default="Neubau in demontierbarer, trocken gefügter Bauweise")
    p.add_argument("--antragsteller", default="")
    p.add_argument("--adresse", default="")
    p.add_argument("--output", default="voranfrage.html")
    args = p.parse_args(argv)

    kennzahlen = json.loads(Path(args.kennzahlen).read_text())
    kontext = json.loads(Path(args.kontext).read_text())
    unterlagen = None
    if Path(args.unterlagen).exists():
        unterlagen = json.loads(Path(args.unterlagen).read_text())

    auskunft, hash_auskunft = None, ""
    weg = Path(args.auskunft)
    if weg.exists():
        auskunft = json.loads(weg.read_text())
        hash_auskunft = "sha256:" + hashlib.sha256(weg.read_bytes()).hexdigest()

    variante = next((v for v in kennzahlen["varianten"] if v["name"] == args.variante), None)
    if variante is None:
        raise SystemExit(f"Variante {args.variante!r} nicht in {args.kennzahlen}. "
                         f"Vorhanden: {', '.join(v['name'] for v in kennzahlen['varianten'])}")

    html_text = baue_html(kennzahlen, kontext, variante, unterlagen,
                          args.vorhaben, args.antragsteller, args.adresse,
                          auskunft, hash_auskunft)
    Path(args.output).write_text(html_text)
    fragen, intern = fragen_ableiten(variante, kennzahlen["regelwerk"], kontext,
                                     rechtsfall_belegt(auskunft))
    print(f"{args.output} geschrieben — Variante {args.variante}, {len(fragen)} Fragen")
    for g in ("Befreiung", "Abweichung", "Auslegung"):
        n = sum(1 for f in fragen if f["gruppe"] == g)
        if n:
            print(f"  {g}: {n}")
    if intern:
        print(f"  ACHTUNG: {len(intern)} Punkt(e) vor dem Versand im Entwurf zu bereinigen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
