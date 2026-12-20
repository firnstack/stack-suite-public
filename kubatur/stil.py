"""Eine Quelle für Farben, Schrift und Marke des Werkzeugs (Stufe 1, D1 und D2).

Vorfall (Übergabe Chat 12 vom 07.11.2026): Das Werkzeug hatte sechs
Stilquellen. `server.KOPF` und `machbarkeit._STIL` definierten dieselben
Farben zweimal, die 3D-Seite eine dritte Palette; wer vom Startbildschirm in
die 3D-Seite wechselte, sah zwei Produkte. Die Schrift war ein Serifenstapel,
den niemand beschlossen hatte.

Hier stehen die Markentokens **einmal**. Ihre Werte kommen aus
`website/static/css/firn-tokens.css` (Markensteckbrief v0.1); Block 86 hält
beide gleich, damit Website und Werkzeug nicht auseinanderlaufen. Die alten
Namen des Werkzeugs (`--grund`, `--feld`, …) bleiben und zeigen auf die
Markentokens — so bleiben alle Seiten, die sie benutzen, ohne Änderung
richtig (Adapter aus der Übergabe, Abschnitt 2).

Die Dunkelwerte sind Vorschlag v0.1 (Chat 12). Beschlossen sind sie erst, wenn
die Kontraste im Browser gemessen sind (Chat 01, Rückmeldung 07.11.2026, D4).

Die Schrift liefert der Dienst selbst (`/fonts/…`, DR-0012: kein Aufruf an
Dritte). Eine Seite, die als Datei geöffnet wird (Auskunft gespeichert), fällt
ohne Server auf die Systemschrift zurück; das ist gewollt.
"""
from __future__ import annotations

MARKE = "Firn Stack"            # Wortmarke v1, typografisch; nie „Firn“ allein

SCHRIFT_DATEI = "fonts/inter-latin-wght.woff2"     # relativ zu kubatur/
SCHRIFT_WEG = "/fonts/inter-latin-wght.woff2"       # absolut: auch erzeugte Seiten

# Markentokens, Werte wie in firn-tokens.css (Block 86 vergleicht).
HELL = {
    "--bg": "oklch(100% 0 0)",
    "--bg-alt": "oklch(97% 0 0)",
    "--border": "oklch(90% 0 0)",
    "--fg": "oklch(15% 0 0)",
    "--muted": "oklch(45% 0 0)",
    "--accent": "oklch(55% 0.18 255)",
    "--accent-hover": "oklch(45% 0.18 255)",
    "--accent-tint": "oklch(93% 0.04 255)",
    "--status-gut": "#2f6f4e",
    "--status-offen": "#94661c",
    "--status-fehlt": "#9a3b2f",
}
DUNKEL = {
    "--bg": "oklch(17% 0 0)",
    "--bg-alt": "oklch(21% 0 0)",
    "--border": "oklch(32% 0 0)",
    "--fg": "oklch(95% 0 0)",
    "--muted": "oklch(72% 0 0)",
    "--accent": "oklch(72% 0.15 255)",
    "--accent-hover": "oklch(80% 0.13 255)",
    "--accent-tint": "oklch(28% 0.05 255)",
    "--status-gut": "#7bbd96",
    "--status-offen": "#d6a955",
    "--status-fehlt": "#e08a7c",
}
FORM = {
    "--radius-pill": "100px",
    "--radius-dicht": "8px",
    "--font": ('"Inter", -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, '
               'Arial, sans-serif'),
    "--font-mono": "ui-monospace, SFMono-Regular, Menlo, monospace",
}
# Eigene Tokens des Werkzeugs, nicht der Website (kein Vergleich in Block 86):
# der Vermerk der Beispielrechnung (DR-0027 9.2) ist ein Warnsignal, keine
# Markenfarbe und kein Status (Chat 01, 08.11.2026). Fläche und Schrift darauf
# bleiben in beiden Modi; die Vermerkschrift an Zahlen steht auf dem Seitengrund
# und wird dunkel heller. Gemessen in D4.
# Rand der Bedienelemente (U0.1, 15.11.2026): Felder und Knöpfe ohne Füllung
# erkennt man nur an ihrem Rand, dafür verlangt WCAG 1.4.11 mindestens 3 : 1.
# Das Markentoken --border (Trennlinien) lag bei 1,35 : 1 und bleibt, wie die
# Website es führt (Block 86); Bedienelemente bekommen dieses eigene Token.
# Gerechnet in Block 107 (hell 3,95 / 3,62, dunkel 4,10 / 3,80 auf Grund / Karte).
WERKZEUG_HELL = {"--vermerk": "#b3261e", "--vermerk-auf": "#ffffff", "--vermerk-schrift": "#b3261e",
                 "--rand-bedien": "oklch(60% 0 0)"}
WERKZEUG_DUNKEL = {"--vermerk": "#b3261e", "--vermerk-auf": "#ffffff", "--vermerk-schrift": "#ff8a80",
                   "--rand-bedien": "oklch(56% 0 0)"}

# Farben der 3D-Seite (deck.gl, RGB 0–255), eine Stelle (U0.2, 15.11.2026).
# Vorfall: rund zwanzig Farbwerte standen als Zahlen im JavaScript der 3D-Seite,
# und Linien und Beschriftungen am Boden lagen ohne Saum auf dem Luftbild. Auf
# einem Foto gibt es keinen festen Hintergrund; bei Mitteltönen fällt jeder
# Kontrast auf rund 1 : 1. Deshalb liegt unter jeder Bodenlinie ein weißer Saum
# und um jede Beschriftung eine weiße Kontur mit SAUM_DECKUNG — dann ist der
# Hintergrund bekannt, und gerechnet wird gegen Saum über Schwarz und über Weiß
# (Block 115): Linien ≥ 3 : 1, Schrift ≥ 4,5 : 1. 85 % wie auf der Karte von oben
# reichte für den Bestandsumriss nicht (2,96), deshalb 90 %.
DREI_D = {
    # am Boden, über dem Luftbild: mit Saum
    # Leitstand (Postfach 11.12.2026, Baustein 3D): Grenze in fg (HELL --fg,
    # oklch(15% 0 0)) gestrichelt statt grün, Baufenster in accent (HELL
    # --accent, oklch(55% 0.18 255)) gepunktet, Entwurf in accent halbtransparent.
    # Das Muster (Strich, Punkt) trägt den Unterschied, nicht die Farbe allein.
    "grenze": [11, 11, 11],
    "grundstueck_flaeche": [11, 11, 11, 20],
    "baufenster": [2, 111, 215],
    "bestand_umriss": [150, 118, 86],
    "abstand_auf": [130, 80, 223],
    "abstand_ueber": [207, 34, 46],
    "abstand_auf_flaeche": [130, 80, 223, 46],
    "abstand_ueber_flaeche": [207, 34, 46, 92],
    # Beschriftungen in der Luft, Hintergrund Foto oder Gebäude: mit Kontur
    "text_bestand": [104, 80, 56],
    "text_nachbar": [87, 96, 106],
    "text_erschliessung": [188, 76, 0],
    # Körper (beleuchtet, eigener Hintergrund)
    "nachbar": [140, 149, 159],
    "nachbar_dach": [122, 130, 140],
    "nachbar_dachkante": [96, 104, 112],
    "bestand": [150, 118, 86],
    "bestand_dach": [132, 102, 72],
    "bestand_dachkante": [104, 80, 56],
    "bestand_ersatz": [150, 118, 86, 60],   # Neubau: der Bestand durchsichtig (U3)
    "entwurf": [2, 111, 215, 170],
    "entwurf_rot": [207, 34, 46],
    "dach_ohne_richtung": [196, 164, 92],
    "dach_nord": [118, 130, 146],
    "dachkante": [60, 66, 74],
    "schachtzone": [212, 167, 44],
    "erschliessung": [188, 76, 0],
    # Saum und Kontur
    "saum": [255, 255, 255],
}
SAUM_DECKUNG = 0.9
# Strichmuster der Bodenlinien in Linienbreiten (deck.gl PathStyleExtension):
# Grenze gestrichelt, Baufenster gepunktet.
DREI_D_MUSTER = {"grenze": [6, 4], "baufenster": [1, 2.5]}
# Bodenlinien und Beschriftungen, die einen Saum brauchen (Block 115 prüft
# genau diese gegen Schwarz und Weiß und sucht in der Seite ihren Saum).
DREI_D_BODENLINIEN = ("grenze", "baufenster", "bestand_umriss", "abstand_auf", "abstand_ueber")
DREI_D_SCHRIFT = ("text_bestand", "text_nachbar")


def drei_d_js() -> str:
    """Die Palette als JavaScript-Objekt, mit dem Saum als RGBA."""
    import json
    farben = dict(DREI_D)
    farben["saum_rgba"] = DREI_D["saum"] + [round(255 * SAUM_DECKUNG)]
    return json.dumps(farben)


# Die Namen des Werkzeugs zeigen auf die Markentokens (Übergabe Chat 12 § 2).
ADAPTER = {
    "--grund": "var(--bg)",
    "--feld": "var(--bg-alt)",
    "--linie": "var(--border)",
    "--text": "var(--fg)",
    "--leise": "var(--muted)",
    "--gut": "var(--status-gut)",
    "--offen": "var(--status-offen)",
    "--fehlt": "var(--status-fehlt)",
    "--akzent": "var(--accent)",
}
# Gedruckt ist eine Auskunft helles Papier, auch aus einem dunklen Browser.
DRUCK = {
    "--bg": "#fff", "--bg-alt": "#fff", "--border": "#c9c4ba", "--fg": "#000",
    "--muted": "#4a463f", "--status-gut": "#1f5137", "--status-offen": "#6d4a12",
    "--status-fehlt": "#7a2b21",
}

FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    '<rect width="64" height="64" rx="14" fill="#026fd7"/>'
    '<rect x="10" y="19.2" width="31.68" height="6.4" rx="3.2" fill="#edf4ff"/>'
    '<rect x="10" y="30.4" width="24.64" height="6.4" rx="3.2" fill="#edf4ff" opacity="0.85"/>'
    '<rect x="10" y="41.6" width="17.6" height="6.4" rx="3.2" fill="#edf4ff" opacity="0.7"/>'
    "</svg>")


def _block(werte: dict) -> str:
    return " ".join(f"{k}: {v};" for k, v in werte.items())


def css(dunkel: bool = True, schrift: bool = True) -> str:
    """Tokens hell und dunkel, Druck, Schrift — als ein CSS-Text.

    `dunkel=False` fuer Seiten, die es nur hell gibt (3D-Seite bis D3,
    Voranfrage): dort darf ein eingehaengter Teil nicht dunkel werden.
    `schrift=False` fuer Dateien, die ohne Server geoeffnet werden (Maßblatt
    im Bestandsexport, #199 Nr. 6): kein Abruf von SCHRIFT_WEG, die
    Schriftliste in --font faellt auf die Systemschriften zurueck.
    """
    d = f"{_block(DUNKEL)} {_block(WERKZEUG_DUNKEL)}"
    dunkle = ("@media (prefers-color-scheme: dark) {\n"
              f"  :root:not([data-theme=\"light\"]) {{ {d} }}\n"
              "}\n"
              f":root[data-theme=\"dark\"] {{ {d} }}\n") if dunkel else ""
    schriftteil = ("@font-face { font-family: \"Inter\"; font-style: normal; font-weight: 400 700; "
                   f"font-display: swap; src: url(\"{SCHRIFT_WEG}\") format(\"woff2\"); }}\n") if schrift else ""
    return (
        schriftteil +
        f":root {{ {_block(HELL)} {_block(WERKZEUG_HELL)} {_block(FORM)} {_block(ADAPTER)} }}\n"
        + dunkle +
        f"@media print {{ :root {{ {_block(DRUCK)} }} }}\n"
        ".marke { font-family: var(--font); font-weight: 700; letter-spacing: -.01em; "
        "font-size: 1.05rem; margin: 0 0 1.4rem; }\n"
        ".marke a { color: var(--fg); text-decoration: none; }\n")


def kopfzeilen() -> str:
    """Favicon für <head> — eingebettet, kein Abruf."""
    import urllib.parse
    return ('<link rel="icon" type="image/svg+xml" href="data:image/svg+xml,'
            + urllib.parse.quote(FAVICON_SVG) + '">')


def marke_html(ziel: str = "/") -> str:
    """Die Wortmarke über dem Inhalt einer Seite."""
    return f'<p class="marke"><a href="{ziel}">{MARKE}</a></p>'
