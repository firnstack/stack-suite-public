#!/usr/bin/env python3
"""Huellflaeche, Volumen und A/V eines Baukoerpers mit Dach.

A/V ist das Verhaeltnis der Huellflaeche zum umbauten Volumen — die
Kompaktheit. Ein kompakter Koerper verliert weniger Waerme je Kubikmeter, und
er kostet weniger Huelle je Kubikmeter. Fuer einen Projektentwickler ist das
die Zahl, an der sich Energiebedarf und Fassadenkosten zugleich entscheiden.

**Was das hier NICHT ist: der A/V-Wert nach GModG (bis Juli 2026: GEG).** Dort zaehlt die
waermeuebertragende Umfassungsflaeche gegen das beheizte Gebaeudevolumen; welche
Bauteile dazugehoeren, haengt davon ab, was beheizt ist — unbeheizte Keller,
nicht ausgebaute Dachraeume, Durchfahrten. Das weiss die Kubatur nicht. Was
hier steht, ist die **geometrische Huelle des Baukoerpers**, und sie ist als
solche gekennzeichnet (DR-0001: der Solver rechnet keine Bauphysik).

Der Dachueberstand gehoert nicht zur Huelle. Er ueberdeckt, er umschliesst
nicht.
"""
from __future__ import annotations

import math

import dach as dachmodul


def dachvolumen(form: str, grundflaeche_m2: float, dachaufbau_m: float,
                laenge_m: float, spann_m: float) -> float:
    """Volumen zwischen Traufebene und Dachhaut.

    Gerechnet mit der Prismatoidformel V = h/6 * (A_unten + 4*A_mitte +
    A_oben). Sie gilt fuer alle vier Formen, weil jede von ihnen ein
    Prismatoid ist; die Formen unterscheiden sich nur in A_mitte und A_oben.
    """
    if form == "flach" or dachaufbau_m <= 0:
        return 0.0
    h = dachaufbau_m
    a_unten = grundflaeche_m2
    if form == "pult":
        # Keilfoermig: oben eine Linie der Laenge `laenge`, Mitte das halbe
        # Rechteck.
        a_mitte, a_oben = laenge_m * spann_m / 2.0, 0.0
    elif form == "sattel":
        a_mitte, a_oben = laenge_m * spann_m / 2.0, 0.0
    else:   # walm
        # Der First ist um die Walmtiefe (halbe Spannweite je Seite) kuerzer;
        # auf halber Hoehe liegt ein Rechteck aus Mittelwerten.
        lang, kurz = max(laenge_m, spann_m), min(laenge_m, spann_m)
        first = lang - kurz
        a_mitte, a_oben = (lang + first) / 2.0 * kurz / 2.0, 0.0
    return h / 6.0 * (a_unten + 4.0 * a_mitte + a_oben)


def giebelflaeche(form: str, dachaufbau_m: float, spann_m: float,
                  laenge_m: float | None = None) -> float:
    """Die Wandflaeche oberhalb der Traufe, ueber alle Seiten zusammen.

    Satteldach: zwei Dreiecke an den Giebelseiten. Pultdach: ein Dreieck auf
    jeder der beiden Seiten quer zum Gefaelle plus die hochgezogene Seite
    (Laenge × Dachaufbau). Walmdach: keine, das Dach laeuft ringsum bis zur
    Traufe.

    #226 (Fund 4, 29.11.2026): Bis dahin lieferte das Pultdach nur die beiden
    Dreiecke — der Docstring versprach die hohe Seite, die Formel nicht, und
    huGiebel() im Browser rechnete dasselbe Falsche. Hülle und A/V zu klein,
    zugunsten des Entwurfs (DR-0032). Gefunden an den gezeichneten Giebeln
    (dachGiebel), gehalten gegen die Flächen des OBJ (Block 176).
    """
    if form in ("flach", "walm") or dachaufbau_m <= 0:
        return 0.0
    # Satteldach: 2 * (1/2 * spann * h) = spann * h.
    if form != "pult":
        return spann_m * dachaufbau_m
    # Pultdach: zwei rechtwinklige Dreiecke je 1/2 * spann * h = spann * h,
    # dazu die hohe Seite laenge * h. Ohne Laenge keine stille Haelfte.
    if laenge_m is None:
        raise ValueError("Pultdach: giebelflaeche braucht laenge_m (hohe Seite)")
    return spann_m * dachaufbau_m + laenge_m * dachaufbau_m


def huelle(grundflaeche_m2: float, umfang_m: float, traufhoehe_m: float,
           dachteile: list[dict], dachangabe: dict, dachaufbau_m: float,
           breite_m: float, tiefe_m: float) -> dict:
    """Huellflaeche, Volumen und A/V eines Baukoerpers."""
    form = dachangabe["form"]
    ue = dachangabe["ueberstand_m"]
    laengs = dachangabe["firstrichtung"] == "laengs"
    laenge = breite_m if laengs else tiefe_m
    spann = tiefe_m if laengs else breite_m

    # Die Dachflaeche der Huelle ist die OHNE Ueberstand: er ueberdeckt, er
    # umschliesst nicht. Das Verhaeltnis geneigt/projiziert ist dasselbe, also
    # laesst sich die Ueberstandsflaeche herausrechnen.
    dach_geneigt = sum(f["flaeche_m2"] for f in dachteile)
    dach_projiziert = sum(f["projiziert_m2"] for f in dachteile)
    anteil = (grundflaeche_m2 / dach_projiziert) if dach_projiziert > 0 else 1.0
    dach_huelle = dach_geneigt * min(anteil, 1.0)

    wand = umfang_m * traufhoehe_m
    giebel = giebelflaeche(form, dachaufbau_m, spann, laenge)
    boden = grundflaeche_m2
    flaeche = boden + wand + giebel + dach_huelle

    volumen = grundflaeche_m2 * traufhoehe_m + dachvolumen(
        form, grundflaeche_m2, dachaufbau_m, laenge, spann)

    return {
        "huellflaeche_m2": round(flaeche, 2),
        "anteile_m2": {
            "boden": round(boden, 2),
            "wand": round(wand, 2),
            "giebel": round(giebel, 2),
            "dach": round(dach_huelle, 2),
        },
        "volumen_m3": round(volumen, 2),
        "dachvolumen_m3": round(dachvolumen(form, grundflaeche_m2, dachaufbau_m,
                                            laenge, spann), 2),
        "a_v_je_m": round(flaeche / volumen, 4) if volumen > 0 else None,
        "herkunft": "abgeleitet",
        "ueberstand_in_huelle": False,
        "vorbehalt": (
            "Geometrische Huelle des Baukoerpers, nicht die "
            "waermeuebertragende Umfassungsflaeche nach "
            "GModG (bis Juli 2026 GEG): welche Bauteile "
            "dort zaehlen, haengt davon ab, was beheizt ist (Keller, "
            "Dachraum, Durchfahrten). Das ist Bauphysik und gehoert in die "
            "Fachplanung."),
    }
