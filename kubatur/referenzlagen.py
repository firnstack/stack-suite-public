"""Referenzlagen — erfundene Körper, an denen Regeln geeicht werden (Prüfleitlinie B12).

Chat 01, 21.11.2026: eine Datei, Herkunft je Lage („erfunden“ oder
„Stichprobe“), und jede Änderung am Satz mit Vermerk und Grund. Der Satz
wird nicht so lange angepasst, bis eine Regel besteht. Beginn in #202 G1
mit den Dächern; G2 ergänzt Gebäudegruppen.

**Dächer.** Jeder Körper so, wie LoD2 ihn liefert: der Umriss aus ALKIS, die
Dachflächen einige Zentimeter daneben (hier 5 cm außen, gemessen 4 bis 6 cm),
z der Dachflächen über dem eigenen Gelände. `wand_hand` ist die Wandfläche
von Hand gerechnet, am Umriss (dort, wo die Wand steht), mit der Dachhöhe an
genau dieser Stelle — nicht aus einem Netz und nicht aus der Gegenprobe.

Vermerke (Änderungen am Satz):
- 21.11.2026 angelegt (acht Dächer).
- 21.11.2026 ergänzt: gefaltete Fläche (flach und steil in einem Vieleck), nach
  einem Körper am Domkloster, an dem die Gegenprobe zuerst 11 % zu wenig rechnete.
  Grund: die Lage kam im Satz nicht vor; keine bestehende Lage geändert.
- 21.11.2026 ergänzt: schmales Walmdach (flacher Grat), nach Körpern der
  Vorstadt-Stichprobe, an denen die Gegenprobe Wand zählte, wo ein Grat 5 cm
  über den Umriss hinausläuft (alte Gegenprobe +1,8 % an dieser Lage).
  Grund: am Walmdach des Satzes trifft der Grat unter 45° auf die Ecke, der
  Fehler blieb dort unter 0,1 %; keine bestehende Lage geändert.
- 22.11.2026 neue Liste GEDECKELT (Chat 01, siebtes Blatt § 2): Satteldach mit
  Gebäudehöhe 0,5 m unter dem First. Bis dahin nur in Block 163; dort fand sie
  den Deckelfehler im Netzbau (4,0 statt 0,51 m²). Eigene Liste, weil die
  Gegenprobe die Wand bis zum Dach rechnet, die gedeckelte Wand aber darunter
  endet — in DAECHER wäre der Handwert der Gegenprobe ein anderer.

Regel (Prüfleitlinie B12, 22.11.2026): Jede Klasse, die Maßblatt oder Dienst
benennt, hat hier mindestens eine Lage mit Handwert, bevor sie benannt wird.
"""
from __future__ import annotations

UEBER = 0.05          # Dachkante 5 cm außerhalb des Umrisses (LoD2-typisch)
GELAENDE = 100.0      # m NHN; Bezugspunkt gleich, also Fuß 0


def _koerper(kennung: str, ring: list, dach: list, hoehe: float) -> dict:
    return {"id": kennung, "quelle": "lod2", "ring_lokal": ring, "dachflaechen_lokal": dach,
            "hoehe_m": hoehe, "gelaende_m_nhn": GELAENDE}


def _satteldach(mit_knick_im_giebel: bool) -> dict:
    u = UEBER
    ring = [[0, 0], [10, 0], [10, 8], [0, 8]]
    if mit_knick_im_giebel:
        # ALKIS führt am Giebel einen Zwischenpunkt 7 cm neben der Firstlinie —
        # der Firstpunkt des Dachs liegt näher an ihm als an der Kante.
        ring = [[0, 0], [10, 0], [10, 3.93], [10, 8], [0, 8], [0, 3.93]]
    sued = [[-u, -u, 6], [10 + u, -u, 6], [10 + u, 4, 10], [-u, 4, 10]]
    nord = [[10 + u, 8 + u, 6], [-u, 8 + u, 6], [-u, 4, 10], [10 + u, 4, 10]]
    return _koerper("satteldach-knick" if mit_knick_im_giebel else "satteldach", ring, [sued, nord], 10.0)


def _sattel_hand() -> float:
    s = 4 / (4 + UEBER)                     # Steigung der Dachfläche
    z0 = 6 + UEBER * s                      # Dachhöhe am Umriss der Traufseite
    traufseiten = 2 * 10 * z0
    giebel = 2 * 2 * (4 * (z0 + 10) / 2)    # zwei Giebel, je zwei Hälften 0..4 m
    return traufseiten + giebel


def _turmhelm() -> dict:
    u = UEBER
    ring = [[0, 0], [6, 0], [6, 6], [0, 6]]
    b = [[-u, -u, 20], [6 + u, -u, 20], [6 + u, 6 + u, 20], [-u, 6 + u, 20]]
    spitze = [3, 3, 32]
    dach = [[b[i], b[(i + 1) % 4], spitze] for i in range(4)]
    return _koerper("turmhelm", ring, dach, 32.0)


def _turm_hand() -> float:
    z0 = 20 + UEBER * 12 / (3 + UEBER)
    return 4 * 6 * z0


def _walmdach() -> dict:
    u = UEBER
    ring = [[0, 0], [12, 0], [12, 8], [0, 8]]
    sued = [[-u, -u, 5], [12 + u, -u, 5], [8, 4, 8], [4, 4, 8]]
    nord = [[12 + u, 8 + u, 5], [-u, 8 + u, 5], [4, 4, 8], [8, 4, 8]]
    west = [[-u, 8 + u, 5], [-u, -u, 5], [4, 4, 8]]
    ost = [[12 + u, -u, 5], [12 + u, 8 + u, 5], [8, 4, 8]]
    return _koerper("walmdach", ring, [sued, nord, west, ost], 8.0)


def _walm_hand() -> float:
    return 40 * (5 + UEBER * 3 / (4 + UEBER))


def _pultdach() -> dict:
    u = UEBER
    ring = [[0, 0], [8, 0], [8, 6], [0, 6]]
    dach = [[[-u, -u, 4], [8 + u, -u, 4], [8 + u, 6 + u, 6], [-u, 6 + u, 6]]]
    return _koerper("pultdach", ring, dach, 6.0)


def _pult_hand() -> float:
    s = 2 / (6 + 2 * UEBER)
    z0, z6 = 4 + UEBER * s, 6 - UEBER * s
    return 8 * z0 + 8 * z6 + 2 * 6 * (z0 + z6) / 2


def _mansarde() -> dict:
    u = UEBER
    ring = [[0, 0], [10, 0], [10, 8], [0, 8]]
    su = [[-u, -u, 4], [10 + u, -u, 4], [10 + u, 1, 7], [-u, 1, 7]]
    so = [[-u, 1, 7], [10 + u, 1, 7], [10 + u, 4, 9], [-u, 4, 9]]
    no = [[10 + u, 7, 7], [-u, 7, 7], [-u, 4, 9], [10 + u, 4, 9]]
    nu = [[10 + u, 8 + u, 4], [-u, 8 + u, 4], [-u, 7, 7], [10 + u, 7, 7]]
    return _koerper("mansarde", ring, [su, so, no, nu], 9.0)


def _mansarde_hand() -> float:
    s = 3 / (1 + UEBER)
    z0 = 4 + UEBER * s
    traufseiten = 2 * 10 * z0
    unten = 4 + s * (0.5 + UEBER)            # ∫ von 0 bis 1 m über (4 + (y + UEBER)·s) dy
    oben = 3 * 7 + (2 / 3) * 4.5             # ∫ von 1 bis 4 m über (7 + (y − 1)·2/3) dy
    return traufseiten + 2 * 2 * (unten + oben)


def _versprung() -> dict:
    u = UEBER
    ring = [[0, 0], [10, 0], [10, 6], [0, 6]]
    west = [[-u, -u, 6], [5, -u, 6], [5, 6 + u, 6], [-u, 6 + u, 6]]
    ost = [[5, -u, 9], [10 + u, -u, 9], [10 + u, 6 + u, 9], [5, 6 + u, 9]]
    return _koerper("versprung", ring, [west, ost], 9.0)


def _versprung_hand() -> float:
    return 16 * 6 + 16 * 9 + 6 * 3


def _gaube() -> dict:
    u = UEBER
    ring = [[0, 0], [10, 0], [10, 8], [0, 8]]
    s = 4 / (4 + u)

    def z(y):                                 # Hauptdach Süd
        return 6 + (y + u) * s
    links = [[-u, -u, 6], [3, -u, 6], [3, 4, 10], [-u, 4, 10]]
    rechts = [[6, -u, 6], [10 + u, -u, 6], [10 + u, 4, 10], [6, 4, 10]]
    mitte_unten = [[3, -u, 6], [6, -u, 6], [6, 1.5, z(1.5)], [3, 1.5, z(1.5)]]
    gaube = [[3, 1.5, 8.3], [6, 1.5, 8.3], [6, 3, z(3)], [3, 3, z(3)]]
    mitte_oben = [[3, 3, z(3)], [6, 3, z(3)], [6, 4, 10], [3, 4, 10]]
    nord = [[10 + u, 8 + u, 6], [-u, 8 + u, 6], [-u, 4, 10], [10 + u, 4, 10]]
    return _koerper("gaube", ring, [links, rechts, mitte_unten, gaube, mitte_oben, nord], 10.0)


def _gaube_hand() -> float:
    s = 4 / (4 + UEBER)
    stufe = 8.3 - (6 + (1.5 + UEBER) * s)    # Stirnwand der Gaube
    wangen = 2 * 0.5 * 1.5 * stufe            # zwei Dreiecke
    return _sattel_hand() + 3 * stufe + wangen


def _gefaltet() -> dict:
    u = UEBER
    ring = [[0, 0], [3, 0], [3, 21], [0, 21]]
    dach = [[[-u, 3.6, 6], [-u, -u, 6], [3 + u, -u, 6], [3 + u, 3.6, 6], [3 + u, 21 + u, 28], [-u, 21 + u, 28]]]
    return _koerper("gefaltet", ring, dach, 28.0)


def _gefaltet_hand() -> float:
    s = 22 / (17.4 + UEBER)                 # Steigung des steilen Teils
    z21 = 6 + 17.4 * s                      # Dachhöhe am Umriss Nord
    seite = 3.6 * 6 + 17.4 * (6 + z21) / 2
    return 2 * seite + 3 * 6 + 3 * z21


def _walm_schmal() -> dict:
    u = UEBER
    ring = [[0, 0], [20, 0], [20, 2], [0, 2]]
    sued = [[-u, -u, 5], [20 + u, -u, 5], [14, 1, 6], [6, 1, 6]]
    nord = [[20 + u, 2 + u, 5], [-u, 2 + u, 5], [6, 1, 6], [14, 1, 6]]
    west = [[-u, 2 + u, 5], [-u, -u, 5], [6, 1, 6]]
    ost = [[20 + u, -u, 5], [20 + u, 2 + u, 5], [14, 1, 6]]
    return _koerper("walm-schmal", ring, [sued, nord, west, ost], 6.0)


def _walm_schmal_hand() -> float:
    z_lang = 5 + UEBER * 1 / (1 + UEBER)    # Traufseiten: Steigung 1 m auf 1,05 m
    z_end = 5 + UEBER * 1 / (6 + UEBER)     # Walmseiten: 1 m auf 6,05 m
    return 2 * 20 * z_lang + 2 * 2 * z_end


DAECHER = [
    {"name": "Satteldach", "herkunft": "erfunden", "koerper": _satteldach(False), "wand_hand": _sattel_hand()},
    {"name": "Satteldach, Zwischenpunkt am Giebel", "herkunft": "erfunden",
     "koerper": _satteldach(True), "wand_hand": _sattel_hand()},
    {"name": "Walmdach", "herkunft": "erfunden", "koerper": _walmdach(), "wand_hand": _walm_hand()},
    {"name": "Pultdach", "herkunft": "erfunden", "koerper": _pultdach(), "wand_hand": _pult_hand()},
    {"name": "Mansarddach", "herkunft": "erfunden", "koerper": _mansarde(), "wand_hand": _mansarde_hand()},
    {"name": "Turmhelm", "herkunft": "erfunden", "koerper": _turmhelm(), "wand_hand": _turm_hand()},
    {"name": "Versprung (zwei Flachdächer)", "herkunft": "erfunden", "koerper": _versprung(),
     "wand_hand": _versprung_hand()},
    {"name": "Gaube auf Satteldach", "herkunft": "erfunden", "koerper": _gaube(), "wand_hand": _gaube_hand()},
    {"name": "Gefaltete Fläche (flach und steil in einem Vieleck)", "herkunft": "erfunden",
     "koerper": _gefaltet(), "wand_hand": _gefaltet_hand()},
    {"name": "Walmdach, schmal (flacher Grat)", "herkunft": "erfunden",
     "koerper": _walm_schmal(), "wand_hand": _walm_schmal_hand()},
]


def kontext_mit(koerper: list[dict], basis: dict) -> dict:
    """Ein Kontext mit diesen Körpern als Bestand, sonst wie `basis` (erfundenes Beispiel)."""
    k = dict(basis)
    k["bezugspunkt"] = dict(basis["bezugspunkt"], gelaende_m_nhn=GELAENDE)
    k["bestand"] = dict(basis.get("bestand") or {}, gebaeude=[dict(g) for g in koerper], bebaut=True)
    return k


def _sattel_gedeckelt_fehlt() -> float:
    """Was über der Gebäudehöhe 9,5 m fehlt: zwei Giebelspitzen, je ½ · Basis · 0,5 m."""
    z0 = 6 + UEBER * 4 / (4 + UEBER)        # Dachhöhe am Umriss der Traufseite
    basis = 2 * 4 * 0.5 / (10 - z0)          # Breite der Spitze auf 9,5 m
    return 2 * 0.5 * basis * 0.5


# Körper, deren Wand bei der Gebäudehöhe endet, weil das Dach mehr als
# bestand_export.HOEHE_NAHE darüber liegt (Klasse „Wand bei gemessener Höhe“).
# `wand_hand`: die gedeckelte Wand; `fehlt_hand`: was der Deckel wegnimmt.
GEDECKELT = [
    {"name": "Satteldach, Gebäudehöhe 0,5 m unter dem First", "herkunft": "erfunden",
     "koerper": dict(_satteldach(False), id="satteldach-gedeckelt", hoehe_m=9.5),
     "wand_hand": _sattel_hand() - _sattel_gedeckelt_fehlt(), "fehlt_hand": _sattel_gedeckelt_fehlt()},
]
