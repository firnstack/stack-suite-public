#!/usr/bin/env python3
"""Dach am Baukoerper: Form, Neigung, Firstrichtung — und was daraus folgt.

Bis hierher war jeder Baukoerper ein Quader. Fuer BGF und Abstandsflaechen
genuegt das; fuer alles, was mit Sonne, Huelle oder Solarpflicht zu tun hat,
nicht. Dieses Modul haengt dem Quader ein Dach an und rechnet daraus die
Teilflaechen mit Azimut und Neigung.

Was hier bewusst NICHT passiert: kein Ertrag, keine Einstrahlung, keine
Verschattung. Das Modul liefert Geometrie — Flaeche, Richtung, Neigung —
und sonst nichts (DR-0028).

Azimut: 0 Grad Nord (geografisch), 90 Ost, 180 Sued, 270 West. Die Kubatur
rechnet in lokalen Metern mit x nach Osten und y nach Gitternord (UTM 32); `drehung_grad` dreht
mathematisch positiv, also von Ost nach Nord.
"""
from __future__ import annotations

import math

import _pfade  # noqa: F401 — findet site-context
from sitecontext import herkunft as HK

# Firstrichtung relativ zum Baukoerper statt als freier Winkel: ein freier
# Winkel passt nicht zwangslaeufig zum Rechteck, und ein First schraeg ueber
# einem Rechteck ist keine der vier Formen, die wir fuehren.
FORMEN = ("flach", "pult", "sattel", "walm")
RICHTUNGEN = ("laengs", "quer")          # laengs = First parallel zur Breite

NEIGUNG_MAX_GRAD = 60.0


def _azimut(dx: float, dy: float) -> float:
    """Richtung eines lokalen Vektors als Azimut (0 Nord, im Uhrzeigersinn)."""
    return math.degrees(math.atan2(dx, dy)) % 360.0


def _achsen(drehung_grad: float, konvergenz_grad: float = 0.0) -> tuple[float, float]:
    """Azimut der Breiten- und der Tiefenachse des Baukoerpers, vom geografischen Nord."""
    d = drehung_grad
    # Breitenachse zeigt bei Drehung d in Richtung (cos d, sin d) — im
    # Gitter; die Konvergenz dreht nach geografisch Nord.
    breite_az = (_azimut(math.cos(math.radians(d)), math.sin(math.radians(d)))
                 + konvergenz_grad) % 360.0
    tiefe_az = (breite_az + 90.0) % 360.0
    return breite_az, tiefe_az


def _herkunft(dach: dict) -> str:
    """Herkunft einer Dachangabe (DR-0020 Nachtrag IV, Konkretisierung III Ziff. 4).

    Vom Code vorgeschlagen (die 35 Grad, `neigung_vorschlag`): platzhalter.
    Vom Nutzer gesetzt: nutzer_gesetzt **nur mit Begruendung**; Urheber und
    Datum kommen aus der Sitzung. Fehlen sie bei einer Begruendung, ist die
    Angabe ungueltig — nicht still herabgestuft (Nachtrag 12.10.2026 Ziff. 2).
    Ohne Begruendung: platzhalter. Bis zum Nachzug (07.11.2026) hiess jede
    Angabe nutzer_gesetzt.
    """
    if not dach or dach.get("neigung_vorschlag"):
        return HK.PLATZHALTER
    if len(str(dach.get("begruendung") or "")) > HK.BEGRUENDUNG_MAX_ZEICHEN:
        raise SystemExit(f"Begruendung der Dachangabe laenger als "
                         f"{HK.BEGRUENDUNG_MAX_ZEICHEN} Zeichen.")
    if not HK.begruendung_zaehlt(dach.get("begruendung")):
        return HK.PLATZHALTER
    fehlt = HK.nutzer_gesetzt_vollstaendig({**dach, "herkunft": HK.NUTZER_GESETZT})
    if fehlt:
        raise SystemExit(f"Dachangabe mit Begruendung, aber ohne {', '.join(fehlt)}: "
                         f"nutzer_gesetzt ist dann ungueltig (DR-0020 Nachtrag 12.10.2026 Ziff. 2).")
    return HK.NUTZER_GESETZT


def pruefe(dach: dict) -> dict:
    """Dachangaben eines Baukoerpers lesen und pruefen. Ohne Angabe: flach."""
    if not dach:
        return {"form": "flach", "neigung_grad": 0.0, "firstrichtung": "laengs",
                "ueberstand_m": 0.0, "herkunft": "platzhalter",
                "warum": "kein Dach angegeben — als Flachdach gerechnet"}
    form = str(dach.get("form", "flach")).lower()
    if form not in FORMEN:
        raise SystemExit(f"Dachform '{form}' ist nicht gefuehrt. "
                         f"Moeglich: {', '.join(FORMEN)}.")
    neigung = float(dach.get("neigung_grad", 0.0))
    if form == "flach" and neigung:
        raise SystemExit("Ein Flachdach hat keine Neigung. Fuer ein flach "
                         "geneigtes Dach 'pult' mit kleiner Neigung nehmen.")
    if form != "flach" and not 0 < neigung <= NEIGUNG_MAX_GRAD:
        raise SystemExit(f"Dachneigung {neigung} Grad liegt ausserhalb "
                         f"(0 bis {NEIGUNG_MAX_GRAD:.0f} Grad).")
    richtung = str(dach.get("firstrichtung", "laengs")).lower()
    if richtung not in RICHTUNGEN:
        raise SystemExit(f"Firstrichtung '{richtung}' ist nicht gefuehrt. "
                         f"Moeglich: {', '.join(RICHTUNGEN)}.")
    ueberstand = float(dach.get("ueberstand_m", 0.0))
    if ueberstand < 0:
        raise SystemExit("Ein Dachueberstand kann nicht negativ sein.")
    return {"form": form, "neigung_grad": neigung, "firstrichtung": richtung,
            "ueberstand_m": ueberstand,
            "herkunft": _herkunft(dach),
            "warum": "aus der Baukoerper-Angabe"}


def flaechen(breite: float, tiefe: float, drehung_grad: float, dach: dict,
             konvergenz_grad: float = 0.0) -> list[dict]:
    """Teilflaechen des Dachs mit Azimut, Neigung und Flaeche.

    `flaeche_m2` ist die geneigte, wirkliche Dachflaeche; `projiziert_m2` die
    Grundrissprojektion. Beide werden gefuehrt, weil die
    Solaranlagen-Verordnung NRW von der "gesamten Dachflaeche, die ein Gebaeude
    ueberdeckt" spricht und damit nicht eindeutig sagt, welche der beiden
    gemeint ist. Welche die Vorpruefung nimmt, entscheidet nicht dieses Modul.

    Azimute zaehlen vom geografischen Nord: `konvergenz_grad` aus
    sitecontext.ausrichtung. Bis zum 06.11.2026 zaehlten sie vom Gitternord,
    und die Solarpflicht verglich sie mit einem geografisch gemeinten
    Nordsektor. Der Vorgabewert 0 ist fuer Pruefungen; jeder Aufruf im
    Betrieb gibt den Winkel an (Block 83 sucht danach).
    """
    b = breite + 2 * dach["ueberstand_m"]
    t = tiefe + 2 * dach["ueberstand_m"]
    form, alpha = dach["form"], math.radians(dach["neigung_grad"])
    breite_az, tiefe_az = _achsen(drehung_grad, konvergenz_grad)

    if form == "flach":
        return [{"art": "flach", "azimut_grad": None, "neigung_grad": 0.0,
                 "flaeche_m2": round(b * t, 2), "projiziert_m2": round(b * t, 2)}]

    # Die Flaechen fallen senkrecht zum First. Liegt der First laengs (parallel
    # zur Breite), fallen sie in Richtung der Tiefenachse.
    fall_az = tiefe_az if dach["firstrichtung"] == "laengs" else breite_az
    # Spannweite = die Seite, ueber die das Dach ansteigt.
    spann = t if dach["firstrichtung"] == "laengs" else b
    laengs = b if dach["firstrichtung"] == "laengs" else t
    streck = 1.0 / math.cos(alpha)

    if form == "pult":
        return [{"art": "pult", "azimut_grad": round(fall_az, 1),
                 "neigung_grad": dach["neigung_grad"],
                 "flaeche_m2": round(laengs * spann * streck, 2),
                 "projiziert_m2": round(laengs * spann, 2)}]

    if form == "sattel":
        halb = spann / 2.0
        return [{"art": "sattel", "azimut_grad": round((fall_az + 180.0 * i) % 360.0, 1),
                 "neigung_grad": dach["neigung_grad"],
                 "flaeche_m2": round(laengs * halb * streck, 2),
                 "projiziert_m2": round(laengs * halb, 2)} for i in (0, 1)]

    # Walmdach: zwei Trapeze ueber den Laengsseiten, zwei Dreiecke (Walme) an
    # den Giebelseiten. Der First ist um die Walmtiefe kuerzer als das Gebaeude;
    # bei 45 Grad Grundrissneigung des Walms ist die Walmtiefe = halbe
    # Spannweite, das ist die uebliche Ausfuehrung und die Annahme hier.
    #
    # Der First eines Walmdachs laeuft zwangslaeufig entlang der LAENGEREN
    # Seite: waere die Spannweite groesser als die Laenge, muesste der First
    # kuerzer als null werden, und die vier Flaechen ueberlappten sich. Genau
    # das ist passiert — bei 12 x 30 m kamen 630 statt 360 m2 heraus, weil die
    # Firstlaenge bei null abgeschnitten wurde, die Walmdreiecke aber weiter
    # mit der vollen Spannweite rechneten. Die Firstrichtung wird deshalb beim
    # Walm nicht aus der Angabe genommen, sondern aus den Massen.
    if spann > laengs:
        laengs, spann = spann, laengs
        fall_az = (fall_az + 90.0) % 360.0
    halb = spann / 2.0
    first_laenge = laengs - spann
    trapez = (first_laenge + laengs) / 2.0 * halb * streck
    walm = spann / 2.0 * halb * streck
    raus = []
    for i in (0, 1):
        raus.append({"art": "walm-trapez",
                     "azimut_grad": round((fall_az + 180.0 * i) % 360.0, 1),
                     "neigung_grad": dach["neigung_grad"],
                     "flaeche_m2": round(trapez, 2),
                     "projiziert_m2": round((first_laenge + laengs) / 2.0 * halb, 2)})
    quer_az = (fall_az + 90.0) % 360.0
    for i in (0, 1):
        raus.append({"art": "walm-dreieck",
                     "azimut_grad": round((quer_az + 180.0 * i) % 360.0, 1),
                     "neigung_grad": dach["neigung_grad"],
                     "flaeche_m2": round(walm, 2),
                     "projiziert_m2": round(spann / 2.0 * halb, 2)})
    return raus


def geometrie(mitte: tuple[float, float], breite: float, tiefe: float,
              drehung_grad: float, dach: dict, traufhoehe: float,
              firsthoehe: float) -> list[list[list[float]]]:
    """Die Dachflaechen als Polygone in lokalen Koordinaten.

    Gespiegelt aus `dachGeometrie` in oberflaeche.py — das Dach wurde dort
    zuerst gebraucht, weil die Vorschau ohne Python auskommen muss. Fuer den
    Export braucht es die Punkte auch hier, und damit ist es die zweite
    Parallelimplementierung in diesem Modul. Pruefung 33 haelt beide Seiten
    Punkt fuer Punkt gegeneinander, und zusaetzlich die Flaechen aus diesen
    Polygonen gegen `flaechen()` — zwei unabhaengige Wege zur selben Zahl.
    Der Walmfehler (630 statt 360 m2) waere an dieser zweiten Probe
    aufgefallen, bevor ihn jemand im Bild gesehen hat.

    Rueckgabe: je Teilflaeche eine Liste von Punkten [x, y, z]; z ueber
    demselben Nullpunkt wie `traufhoehe` und `firsthoehe`. Beim Flachdach
    eine leere Liste — es gibt keine geneigte Flaeche zu zeichnen.
    """
    if dach["form"] == "flach":
        return []
    ue = dach["ueberstand_m"]
    r = math.radians(drehung_grad)
    cos_r, sin_r = math.cos(r), math.sin(r)

    def P(du, dv, z):
        return [mitte[0] + du * cos_r - dv * sin_r,
                mitte[1] + du * sin_r + dv * cos_r, z]

    laengsrichtung = dach["firstrichtung"] == "laengs"

    def Q(a, q, z):
        return P(a, q, z) if laengsrichtung else P(q, a, z)

    halb_a = (breite if laengsrichtung else tiefe) / 2.0 + ue
    halb_q = (tiefe if laengsrichtung else breite) / 2.0
    halb_qu = halb_q + ue
    tan = math.tan(math.radians(dach["neigung_grad"]))

    # Der Ueberstand hebt den First nicht und senkt die Traufe nicht: die
    # Dachebene ist durch Wandtraufe und First festgelegt, der Ueberstand
    # setzt sie nur fort.
    def z_pult(q):
        return traufhoehe + (q + halb_q) * tan

    def z_sattel(q):
        return firsthoehe - abs(q) * tan

    if dach["form"] == "pult":
        return [[Q(-halb_a, -halb_qu, z_pult(-halb_qu)),
                 Q(halb_a, -halb_qu, z_pult(-halb_qu)),
                 Q(halb_a, halb_qu, z_pult(halb_qu)),
                 Q(-halb_a, halb_qu, z_pult(halb_qu))]]

    if dach["form"] == "sattel":
        raus = []
        for i in (0, 1):
            s = 1.0 if i else -1.0
            raus.append([Q(-halb_a, s * halb_qu, z_sattel(halb_qu)),
                         Q(halb_a, s * halb_qu, z_sattel(halb_qu)),
                         Q(halb_a, 0.0, firsthoehe),
                         Q(-halb_a, 0.0, firsthoehe)])
        return raus

    # Walm: der First laeuft entlang der laengeren Seite (siehe flaechen()).
    # Liegt die laengere Seite quer, tauschen a und q die Rollen.
    dreh = halb_qu > halb_a
    R = (lambda a, q, z: Q(q, a, z)) if dreh else Q
    l_a = halb_qu if dreh else halb_a
    l_q = halb_a if dreh else halb_qu
    z_traufe = firsthoehe - l_q * tan
    first_halb = max(l_a - l_q, 0.0)
    raus = []
    for i in (0, 1):
        s = 1.0 if i else -1.0
        raus.append([R(-l_a, s * l_q, z_traufe), R(l_a, s * l_q, z_traufe),
                     R(first_halb, 0.0, firsthoehe), R(-first_halb, 0.0, firsthoehe)])
    for i in (0, 1):
        s = 1.0 if i else -1.0
        raus.append([R(s * l_a, -l_q, z_traufe), R(s * l_a, l_q, z_traufe),
                     R(s * first_halb, 0.0, firsthoehe)])
    return raus


def polygonflaeche(punkte: list[list[float]]) -> float:
    """Flaeche eines ebenen Polygons im Raum, ueber das Kreuzprodukt.

    Unabhaengig von `flaechen()`: die rechnet aus Massen und Winkeln, die
    hier aus den Eckpunkten. Zwei Wege, dieselbe Zahl — oder ein Fund.
    """
    if len(punkte) < 3:
        return 0.0
    sx = sy = sz = 0.0
    for i, a in enumerate(punkte):
        b = punkte[(i + 1) % len(punkte)]
        sx += a[1] * b[2] - a[2] * b[1]
        sy += a[2] * b[0] - a[0] * b[2]
        sz += a[0] * b[1] - a[1] * b[0]
    return math.sqrt(sx * sx + sy * sy + sz * sz) / 2.0


def hoehen(dach: dict, breite: float, tiefe: float, traufhoehe_m: float) -> dict:
    """Trauf- und Firsthoehe. Bisher war die Gebaeudehoehe beides zugleich."""
    if dach["form"] == "flach":
        return {"traufhoehe_m": round(traufhoehe_m, 2),
                "firsthoehe_m": round(traufhoehe_m, 2), "dachaufbau_m": 0.0}
    spann = tiefe if dach["firstrichtung"] == "laengs" else breite
    laengsseite = breite if dach["firstrichtung"] == "laengs" else tiefe
    # Beim Walmdach laeuft der First zwangslaeufig entlang der LAENGEREN
    # Seite — sonst muesste er kuerzer als null werden. `flaechen()` nimmt
    # die Firstrichtung deshalb aus den Massen und nicht aus der Angabe;
    # hier stand sie bis zum 18.10.2026 noch aus der Angabe. Dasselbe Haus
    # um 90 Grad gedreht hatte damit dieselbe Dachflaeche, aber eine um 6,30 m
    # verschiedene Firsthoehe (12 x 30 m, 35 Grad: 19,50 statt 13,20 m).
    #
    # Das war kein Schoenheitsfehler: An der Firsthoehe haengt der Vergleich
    # mit der Nachbarschaft nach Paragraph 34 und die Pruefung gegen die
    # zulaessige Gebaeudehoehe, am Dachaufbau der Brutto-Rauminhalt und das
    # A/V-Verhaeltnis. Gefunden wurde es nicht von einer der beiden
    # Implementierungen — die rechneten einig dasselbe Falsche —, sondern
    # beim Vergleich des ausgegebenen Koerpers mit huelle.py.
    if dach["form"] == "walm" and spann > laengsseite:
        spann = laengsseite
    anstieg = (spann if dach["form"] == "pult" else spann / 2.0) \
        * math.tan(math.radians(dach["neigung_grad"]))
    return {"traufhoehe_m": round(traufhoehe_m, 2),
            "firsthoehe_m": round(traufhoehe_m + anstieg, 2),
            "dachaufbau_m": round(anstieg, 2)}


# Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintraege
# bauo-nrw-6-4-dachzuschlag-voll und bauo-nrw-6-4-dachzuschlag-drittel
DACHZUSCHLAG_VOLL_UEBER_GRAD = 70.0
DACHZUSCHLAG_DRITTEL_UEBER_GRAD = 45.0

# § 2 Abs. 4 BauO NRW: Geländeoberfläche ist die aus der Baugenehmigung oder
# den Festsetzungen des Bebauungsplans, im Übrigen die natürliche. Das Werkzeug
# kennt nur die natürliche (DGM). Gilt für Wandhöhen und Gebäudeklasse.
GELAENDEOBERFLAECHE_NICHT_GERECHNET = (
    "Geländeoberfläche (§ 2 Abs. 4 BauO NRW): maßgeblich ist die Fläche, die sich aus "
    "der Baugenehmigung oder den Festsetzungen des Bebauungsplans ergibt, im Übrigen die "
    "natürliche. Gerechnet wird mit dem natürlichen Gelände aus dem Geländemodell; eine "
    "festgesetzte Höhenlage, Aufschüttung oder Abgrabung ist nicht berücksichtigt, und ob "
    "die Zahl dadurch zu hoch oder zu niedrig liegt, ist offen")

# Was § 6 Abs. 4 BauO NRW verlangt und dieses Modul nicht abbildet. Steht in
# der Ausgabe als "nicht gerechnet", nicht als stillschweigende Null.
DACHZUSCHLAG_NICHT_GERECHNET = (
    "Dachgauben und Dachaufbauten (§ 6 Abs. 4 Satz 7 Nr. 2 Buchst. b BauO NRW): "
    "werden nicht modelliert. Ist ihre Gesamtlänge je Dachfläche größer als die "
    "halbe Wand darunter, kommt ein Drittel der Dachhöhe hinzu — auch unter 45 Grad.",
    "Geneigtes Gelände (§ 6 Abs. 4 Sätze 4 und 5): gerechnet je Wand aus den "
    "Geländehöhen an ihren Ecken (nächster DGM-Punkt, nicht interpoliert); "
    "Abgrabungen nach Satz 6 sind nicht modelliert.",
    # Fundstelle: stack-spec/nachweis/fundstellen.yaml, Eintrag
    # bauo-nrw-2-4-gelaendeoberflaeche (#141 l, Stichprobe Chat 01 27.10.2026).
    # Richtung offen: eine festgesetzte Höhenlage kann höher oder tiefer
    # liegen als das natürliche Gelände — deshalb gesagt, nicht verschwiegen.
    GELAENDEOBERFLAECHE_NICHT_GERECHNET,
)


def wandhoehen(dach: dict, traufhoehe_m: float, dachaufbau_m: float,
               waende: int = 4, rechteck: bool = True) -> list[dict]:
    """H je Wand nach § 6 Abs. 4 BauO NRW: Wandhoehe plus Dachzuschlag.

    Bis zum 24.10.2026 ging in die Abstandsflaeche nur die Traufhoehe ein.
    Das rechnete zugunsten des Entwurfs, an zwei Stellen:

    * Satz 7 Nr. 2 Buchst. c rechnet Giebelflaechen zu einem Drittel hinzu,
      **unabhaengig von der Neigung** — ein Satteldach mit 30 Grad vergroessert
      die Abstandsflaeche vor beiden Giebelwaenden. Ueber 45 Grad kommt nach
      Buchst. a ein Drittel der Dachhoehe auch vor den Traufwaenden dazu,
      ueber 70 Grad nach Nr. 1 die volle.
    * Beim Pultdach reicht die hohe Wand bis zur Dachhaut (Satz 2). Ihre
      Wandhoehe ist Trauf- plus Dachhoehe; das ist kein Zuschlag, sondern
      die Wand selbst.

    Wandfolge wie `kennzahlen.rechteck`: Wand 1 und 3 laufen parallel zur
    Breite, Wand 2 und 4 parallel zur Tiefe. "laengs" heisst First parallel
    zur Breite; die hohe Seite des Pultdachs liegt wie in `geometrie()` auf
    der positiven Seite der Spannrichtung.

    Bei freiem Grundriss (`rechteck=False`) laesst sich keiner Wand eine Rolle
    zuordnen. Dann traegt jede Wand den hoechsten Wert, den irgendeine Wand
    dieses Dachs tragen koennte — das ist die sichere Seite, und es steht
    dabei.
    """
    a = float(dachaufbau_m)
    neigung = dach["neigung_grad"]
    if neigung > DACHZUSCHLAG_VOLL_UEBER_GRAD:
        dach_anteil, dach_grund = 1.0, "Satz 7 Nr. 1 Buchst. a (Dach über 70°, voll)"
    elif neigung > DACHZUSCHLAG_DRITTEL_UEBER_GRAD:
        dach_anteil, dach_grund = 1.0 / 3.0, "Satz 7 Nr. 2 Buchst. a (Dach über 45°, ein Drittel)"
    else:
        dach_anteil, dach_grund = 0.0, "kein Zuschlag (Dach bis 45°)"
    # Nr. 1 Buchst. b nur, wenn BEIDE Seiten ueber 70 Grad haben; ein Pultdach
    # hat nur eine, ein Satteldach hier immer zwei gleiche.
    if neigung > DACHZUSCHLAG_VOLL_UEBER_GRAD and dach["form"] == "sattel":
        giebel_anteil, giebel_grund = 1.0, "Satz 7 Nr. 1 Buchst. b (Giebel, beide Seiten über 70°, voll)"
    else:
        giebel_anteil, giebel_grund = 1.0 / 3.0, "Satz 7 Nr. 2 Buchst. c (Giebelfläche, ein Drittel)"

    rollen = {
        "flach": ("flach", 0.0, "Flachdach, kein Zuschlag"),
        "traufe": ("traufe", dach_anteil * a, dach_grund),
        "giebel": ("giebel", giebel_anteil * a, giebel_grund),
        "hochseite": ("hochseite", a, "Satz 2 (Wand reicht bis zur Dachhaut)"),
    }
    form = dach["form"]
    if form == "flach":
        folge = ["flach"] * 4
    elif form == "walm":
        folge = ["traufe"] * 4
    elif form == "sattel":
        folge = (["traufe", "giebel"] * 2 if dach["firstrichtung"] == "laengs"
                 else ["giebel", "traufe"] * 2)
    else:                                   # pult
        folge = (["traufe", "giebel", "hochseite", "giebel"]
                 if dach["firstrichtung"] == "laengs"
                 else ["giebel", "hochseite", "giebel", "traufe"])

    def eintrag(nr: int, rolle: str, zusatz: str = "") -> dict:
        art, zuschlag, grund = rollen[rolle]
        return {"wand": nr, "rolle": art,
                "wandhoehe_m": round(traufhoehe_m + (a if art == "hochseite" else 0.0), 2),
                "dachzuschlag_m": round(0.0 if art == "hochseite" else zuschlag, 2),
                "h_m": round(traufhoehe_m + zuschlag, 2),
                "grundlage": f"§ 6 Abs. 4 {grund} BauO NRW{zusatz}"}

    if rechteck and waende == 4:
        return [eintrag(i + 1, r) for i, r in enumerate(folge)]
    # Bei Gleichstand die erste in Wandfolge — wie im Browser. Mit max(set())
    # hing die Wahl an der Hash-Reihenfolge und wechselte von Lauf zu Lauf.
    streng = max(folge, key=lambda r: rollen[r][1])
    return [eintrag(i + 1, streng, "; freier Grundriss: strengster Wert an jeder Wand")
            for i in range(waende)]


def zusammenfassung(teile: list[dict]) -> dict:
    """Die Groessen, die weiterverwendet werden — ohne Wertung."""
    return {
        "brutto_geneigt_m2": round(sum(f["flaeche_m2"] for f in teile), 2),
        "brutto_projiziert_m2": round(sum(f["projiziert_m2"] for f in teile), 2),
        "teilflaechen": len(teile),
        "hinweis": ("Die Solaranlagen-Verordnung NRW nennt als Bezugsflaeche "
                    "die 'gesamte Dachflaeche, die ein Gebaeude ueberdeckt'. "
                    "Ob damit die geneigte oder die projizierte Flaeche gemeint "
                    "ist, entscheidet dieses Modul nicht."),
    }
