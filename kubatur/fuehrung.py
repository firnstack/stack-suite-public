"""Die Seitenführung am Dienst (#143) und der Rückmeldeweg (#145 Stufe 1).

Bis zum 27.10.2026 standen die Schritte als lose Knöpfe unter der Auskunft.
Wer auf der 3D-Seite war, sah nicht, dass danach Kennwerte, Voranfrage und
Renderpaket kommen. Wer von der Voranfrage zurückwollte, nahm den Knopf des
Browsers. Diese Leiste steht oben auf jeder Seite eines Laufs. Sie sagt, wo
man steht, was der Schritt tut und was als Nächstes kommt.

**Eine Stelle.** Schritte, Wege und Texte stehen nur hier. Der Server hängt
die Leiste beim Ausliefern ein (`einhaengen`); die Seiten selbst wissen
nichts von ihr. So bekommt auch die 3D-Seite sie, die als fertige Datei im
Laufordner liegt. Im Druck ist die Leiste unsichtbar: Auskunft und Voranfrage
sind Dokumente, die als PDF hinausgehen.

**Rückmeldung (#145 Stufe 1, DR-0027 Nachtrag 27.10.2026 Ziff. 4):** seit
T8 (14.11.2026) ein Link auf das Kontaktformular mit dem Anlass
„Rückmeldung“, nicht mehr `mailto:` — für Tester ohne Mailprogramm ging der
ins Leere (Entscheid des Gründers 08.11.2026). Der Link trägt nie die
Laufkennung, die Adresse oder das Flurstück; das Formular bittet, beides
nicht zu nennen.
"""
from __future__ import annotations

import stil as ST
import rahmen as RA
import html
import urllib.parse

# (Schlüssel, Beschriftung, Weg, was der Schritt tut). Der Weg bekommt die
# Laufkennung; ohne Lauf gibt es nur den ersten Schritt. Jeder Schritt hat
# einen eigenen Weg: Bis zum 27.10.2026 hießen Kennwerte und Renderpaket
# "/lauf/<k>#kennwerte" und "/kubatur/<k>#renderpaket". Den Teil hinter "#"
# sieht der Server nicht — die Leiste markierte dort den falschen Schritt,
# und "Weiter" führte zurück.
# Vier Reiter statt sechs Schritte (U4.1, 15.11.2026; Namen an Chat 01 gemeldet
# und gelesen). Adresse ist kein Reiter: Sie ist die Startseite. Voranfrage,
# Renderpaket und die Auskunft als PDF sind Ausgaben und liegen unter Bericht.
REITER = (
    ("grundstueck", "Grundstück", "/lauf/{k}",
     "Adresse oder Flurstück eingeben. Was auf dem Grundstück geht und woran die "
     "Antwort hängt."),
    # Seit 21.11.2026 mit den Kennwerten: kein eigener Reiter mehr, das Formular
    # steht hier neben „Lohnt sich das?“ (Gründer: „keine neuen Informationen“).
    ("entwurf", "Entwurf", "/kubatur/{k}",
     "Bestand erweitern oder neu bauen: Baukörper stellen, Ampel und Kennzahlen "
     "rechnen sofort mit; „Übernehmen“ macht die Hülle zur Entscheidung. Eigene "
     "Erlös- und Kostenkennwerte eintragen — erst dann kommt ein tragbarer Grundstückspreis heraus."),
    ("bericht", "Bericht", "/bericht/{k}",
     "Was hinausgeht: die Auskunft als PDF, der Anhang für eine Bauvoranfrage, das "
     "Modell für Bilder und die Bestandsdaten."),
)
REITER_SCHLUESSEL = tuple(r[0] for r in REITER)
# Jede Seite des Servers nennt ihren Schritt; hier steht, unter welchem Reiter
# sie liegt. Die Wege von früher bleiben erreichbar (kein toter Link).
ZU_REITER = {"adresse": None, "auskunft": "grundstueck", "kubatur": "entwurf",
             "voranfrage": "bericht", "renderpaket": "bericht",
             "bericht": "bericht"}
SCHLUESSEL = tuple(ZU_REITER)
# Schritte, die auf einer Seite eines anderen Schritts liegen: dorthin wird
# nach dem Laden gescrollt (das Element mit dieser id).
ANKER = {"renderpaket": "renderpaket"}

HINWEIS_RUECKMELDUNG = "Bitte keine Adresse und kein Flurstück nennen."

# Am Handy ist die 3D-Seite nicht bedienbar: ihr Raster aus drei Spalten
# (300 px, Ansicht, 270 px) ist rechts abgeschnitten (am Dienst gesehen
# 27.10.2026). Bis sie dafür gebaut ist, sagt es die Leiste auf jeder Seite
# (Gründer 27.10.2026). Die Schwelle liegt dort, wo das Raster nicht mehr passt.
HINWEIS_DESKTOP = ("Dieses Werkzeug ist für den Bildschirm am Rechner gebaut und "
                   "funktioniert am Handy nicht vollständig — vor allem die 3D-Seite "
                   "nicht. Bitte am Desktop öffnen.")
DESKTOP_AB_PX = 900

# Farben aus stil.py (Stufe 1, D1). Bis zum 07.11.2026 eine siebte Palette
# mit festen Werten; jetzt die Tokens, und wo eine Seite sie nicht fuehrt,
# bringt einhaengen() sie mit.
STIL = """
.fuehrung{font:14px/1.4 var(--font);
  margin:0 0 2rem;padding:0 0 .9rem;border:0;border-bottom:1px solid var(--border);border-radius:0;
  background:transparent;color:var(--fg)}
.fuehrung ol{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.3rem;align-items:center}
.fuehrung li{margin:0;padding:0;border:0;display:block}
.fuehrung a,.fuehrung span.zu{display:inline-flex;align-items:center;min-height:36px;padding:0 .9rem;border-radius:100px;
  text-decoration:none;color:var(--muted);border:1px solid transparent}
.fuehrung a:hover{border-color:var(--muted)}
.fuehrung [aria-current=step]{background:var(--accent-tint);color:var(--accent-hover);font-weight:600}
.fuehrung span.zu{color:var(--muted);opacity:.7}
.fuehrung .nr{font-family:var(--font-mono);font-size:12px;opacity:.85;margin-right:.45rem}
.fuehrung p{margin:.6rem .2rem 0;color:var(--muted);font-size:13px}
.fuehrung .weiter{font-weight:600;color:var(--accent-hover)}
.fuehrung li.neu a{border-color:var(--rand-bedien);color:var(--fg)}
/* Die Rückmeldung ist das letzte Element der Liste, nicht schwebend: als
   float schrumpfte sie die Liste am Handy auf 146 px, ein Schritt je Zeile. */
.fuehrung li.rueck{margin-left:auto;font-size:.86em}
/* Auf --accent-tint steht Text nur in --accent-hover (Kontrast, Markentokens). */
.fuehrung p.nur-desktop{display:none;margin:0 0 .5rem;padding:.4rem .6rem;
  border-radius:.35rem;background:var(--accent-tint);color:var(--accent-hover);font-weight:600}
@media (max-width:%dpx){.fuehrung p.nur-desktop{display:block}}
@media print{.fuehrung{display:none}}
""" % (DESKTOP_AB_PX - 1)


RUECKMELDUNG_WEG = "/kontakt?anlass=rueckmeldung"


def rueckmeldung(erreichbar: bool) -> str:
    """Der Link „Rückmeldung geben“ — auf das Formular (T8). Leer, wenn der
    Betreiber weder ein Formular noch eine E-Mail-Adresse eingerichtet hat:
    dann gäbe es keine Seite, die eine Rückmeldung annimmt."""
    if not erreichbar:
        return ""
    return (f'<a class="rueck" href="{html.escape(RUECKMELDUNG_WEG)}" '
            f'title="{html.escape(HINWEIS_RUECKMELDUNG)}">Rückmeldung geben</a>')


def leiste(k: str | None, aktiv: str, rueck: str = "", bereit: bool = True) -> str:
    """Die Reiterleiste für eine Seite. `aktiv` ist der Schritt der Seite (ZU_REITER).

    `bereit`: Gibt es zu diesem Lauf eine beantwortete Auskunft? Sonst — Lauf
    abgebrochen, wartend oder laufend — führen nur Adresse und Auskunft
    irgendwohin. Bis zum 27.10.2026 zeigte die Leiste auch dann alle Schritte
    und „Weiter: Kubatur“, und Kubatur und Renderpaket antworteten mit 404
    (am Dienst gesehen, als „Flurstück 344“ ohne Nenner abbrach).
    """
    if aktiv not in SCHLUESSEL:
        raise ValueError(f"unbekannter Schritt {aktiv!r}")
    reiter = ZU_REITER[aktiv]
    offen = (set() if k is None else
             set(REITER_SCHLUESSEL) if bereit else {"grundstueck"})
    teile, weiter = [], None
    if k is not None:
        teile.append('<li class="neu"><a href="/">neue Adresse</a></li>')
    for i, (schluessel, name, weg, _) in enumerate(REITER):
        marke = f'<span class="nr">{i + 1}</span>{html.escape(name)}'
        if schluessel == reiter:
            teile.append(f'<li><a href="{html.escape(weg.format(k=k or ""))}" '
                         f'aria-current="step">{marke}</a></li>')
        elif schluessel not in offen:
            teile.append(f'<li><span class="zu">{marke}</span></li>')
        else:
            teile.append(f'<li><a href="{html.escape(weg.format(k=k))}">{marke}</a></li>')
    if reiter is None:
        tut = "Adresse oder Flurstück eingeben, oder die Vorführung am erfundenen Musterweg ansehen."
    else:
        i = REITER_SCHLUESSEL.index(reiter)
        tut = REITER[i][3]
        if k is not None and i + 1 < len(REITER) and REITER[i + 1][0] in offen:
            weiter = REITER[i + 1]
    weiter_html = (f' <a class="weiter" href="{html.escape(weiter[2].format(k=k))}">'
                   f'Weiter: {html.escape(weiter[1])} →</a>' if weiter else "")
    sprung = (f'<script>addEventListener("DOMContentLoaded",()=>document.getElementById('
              f'"{ANKER[aktiv]}")?.scrollIntoView({{block:"start"}}))</script>'
              if aktiv in ANKER else "")
    if rueck:
        teile.append(f'<li class="rueck">{rueck}</li>')
    return (f'<nav class="fuehrung" aria-label="Ablauf">'
            f'<p class="nur-desktop">{html.escape(HINWEIS_DESKTOP)}</p>'
            f'<ol>{"".join(teile)}</ol>'
            f'<p>{html.escape(tut)}{weiter_html}</p></nav>{sprung}')


def einhaengen(seite: str, leiste_html: str) -> str:
    """Die Leiste an den Anfang des sichtbaren Inhalts, ihr Stil in den Kopf.

    Die Seiten kommen aus drei Quellen (Server, oberflaeche.py, machbarkeit.py
    und voranfrage.py) und haben nicht alle ein <body>. Steht der Stil nicht im
    Kopf, steht die Leiste ungestaltet da; steht sie nicht vorn, sieht man sie
    nicht.
    """
    # Seiten ohne dunkle Fassung (3D-Seite, Voranfrage) bekommen die helle
    # Leiste — sonst steht ein dunkler Kasten auf heller Seite. Abgelesen an
    # der Seite selbst, nicht in einer Liste von Seiten.
    hell = "prefers-color-scheme" not in seite
    if hell:
        leiste_html = leiste_html.replace('<nav class="fuehrung"', '<nav class="fuehrung hell"', 1)
    # Fuehrt die Seite die Tokens nicht (3D-Seite bis D3, Voranfrage), bringt
    # die Leiste sie mit — aus stil.py, ohne Dunkelwerte auf hellen Seiten.
    tokens = "" if "--bg:" in seite else ST.css(dunkel=not hell)
    stil = f"<style>{tokens}{STIL}</style>"
    if "</head>" in seite:
        seite = seite.replace("</head>", stil + "</head>", 1)
    else:
        leiste_html = stil + leiste_html
    # Design-Release A1: statt der Wortmarke als Absatz kommt der Kopf des
    # Rahmens (rahmen.kopf, mit der Marke darin). Er steht über dem Blatt in
    # voller Breite, unter dem Vermerk der Beispielrechnung, der nach
    # DR-0027 9.2 das Erste der Seite bleibt (Stufe 1, D1). Der Vermerk zieht
    # dafür mit vor das Blatt.
    kopf = "" if 'class="marke"' in seite else RA.kopf(hell_nur=hell)
    vermerk = ""
    if '<div class="vermerk-seite">' in seite:
        a = seite.index('<div class="vermerk-seite">')
        e = seite.index("</div>", a) + len("</div>")
        vermerk, seite = seite[a:e], seite[:a] + seite[e:]
        if '<div class="blatt">' not in seite:
            return seite[:a] + vermerk + kopf + leiste_html + seite[a:]
    if '<div class="blatt">' in seite:
        return seite.replace('<div class="blatt">', vermerk + kopf + '<div class="blatt">' + leiste_html, 1)
    if "<body>" in seite:
        return seite.replace("<body>", "<body>" + vermerk + kopf + leiste_html, 1)
    leiste_html = vermerk + kopf + leiste_html
    if "</style>" in seite:
        i = seite.index("</style>") + len("</style>")
        return seite[:i] + leiste_html + seite[i:]
    return leiste_html + seite
