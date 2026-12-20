#!/usr/bin/env python3
"""
Regel-Engine v0 — Passungspruefung zwischen Bauteiltypen.

Spezifikation: stack-spec/docs/07-schnittstellen.md, Abschnitt 3
Bezug: DR-0015 15.1 (Filter, kein Generator) · DR-0015 15.3 (Schnittstellen
       statt Matrix) · DR-0014 14.3 (Baustein 3 der Bau-Reihenfolge)

Was dieses Skript tut:
    zwei Bauteiltypen aus dem Katalog  ->  passt / passt mit Auflage / passt nicht

WAS ES AUSDRUECKLICH NICHT TUT: bemessen. Ein Ergebnis 'passt' heisst
'lohnt die genaue Pruefung', nicht 'ist nachgewiesen'. Tragfaehigkeit bleibt
Rot-Zone; die Kapazitaetsklasse ist ein grober Vorfilter, kein Nachweis
(docs/07, 2.2). Wer eine Kombination baut, braucht weiterhin die Bemessung
eines Tragwerksplaners.

DETERMINISTISCH, nie ein LLM (Gruendungsdokument Paragraph 5.2).

Nutzung:
    python3 passung.py --katalog ../../catalog-community
    python3 passung.py --katalog ... --a sembla-... --b xlam-...
"""

from __future__ import annotations

import argparse
import math
import sys
from itertools import combinations
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("Fehlt: pyyaml. Installieren mit: pip3 install pyyaml")

# Reihenfolge der Klassen. Die aufnehmende Seite muss mindestens die Klasse
# der abtragenden erreichen (docs/07, Abschnitt 3, Bedingung 4).
KAPAZITAET = ["K-A", "K-B", "K-C", "K-D", "K-E"]

PASST = "passt"
AUFLAGE = "passt mit Auflage"
PASST_NICHT = "passt nicht"


def lade_bauteiltypen(katalog: Path) -> dict:
    d = katalog / "bauteiltypen"
    if not d.is_dir():
        sys.exit(f"Fehler: {d} nicht gefunden")
    eintraege = {}
    for f in sorted(d.glob("*.yaml")):
        y = yaml.safe_load(f.read_text(encoding="utf-8"))
        if y and y.get("bauteiltyp_id"):
            eintraege[y["bauteiltyp_id"]] = y
    return eintraege


def masse_passt(ra: dict, rb: dict) -> tuple[bool, str]:
    """Kontinuierlich passt sich an, diskret gibt vor (docs/07, 2.1).

    Die Asymmetrie ist der Kern: Ein zugeschnittenes Element bedient ein
    Rastermass, solange das geforderte Mass in seinen Grenzen liegt. Ein
    Rastersystem kann sich nicht an ein beliebiges Mass anpassen.
    """
    aa, ab = ra.get("art"), rb.get("art")

    if "kontinuierlich" in (aa, ab):
        kont, disk = (ra, rb) if aa == "kontinuierlich" else (rb, ra)
        if disk.get("art") == "kontinuierlich":
            return True, "beide kontinuierlich — jedes Mass abbildbar"
        modul = disk.get("modul_mm")
        if modul is None:
            return True, "kontinuierliche Seite passt sich an"
        lo, hi = kont.get("min_mm"), kont.get("max_mm")
        # Gibt es ein Vielfaches des Moduls im zulaessigen Bereich?
        if lo is not None and hi is not None:
            kleinstes = math.ceil(lo / modul) * modul
            if kleinstes > hi:
                return False, (f"kein Vielfaches von {modul:.0f} mm liegt zwischen "
                               f"{lo:.0f} und {hi:.0f} mm")
            return True, (f"kontinuierliche Seite passt sich an; {modul:.0f}-mm-Raster "
                          f"ab {kleinstes:.0f} mm bedienbar")
        return True, "kontinuierliche Seite passt sich an"

    if aa == "diskret" and ab == "diskret":
        ma, mb = ra.get("modul_mm"), rb.get("modul_mm")
        if not ma or not mb:
            return False, "Modulmass fehlt auf einer Seite"
        kgv = abs(ma * mb) // math.gcd(int(ma), int(mb))
        versatz = abs((ra.get("versatz_mm") or 0) - (rb.get("versatz_mm") or 0))
        tol = (ra.get("toleranz_mm") or 0) + (rb.get("toleranz_mm") or 0)
        if versatz > tol:
            return False, (f"Rasterversatz {versatz:.0f} mm ueberschreitet die "
                           f"Toleranzsumme {tol:.0f} mm")
        # kgV ist praktikabel, wenn es nicht ein Vielfaches der Bauteilmasse sprengt
        if kgv > 10 * max(ma, mb):
            return False, (f"gemeinsames Vielfaches {kgv:.0f} mm unpraktikabel "
                           f"(Module {ma:.0f} und {mb:.0f} mm)")
        return True, f"gemeinsames Vielfaches {kgv:.0f} mm"

    return True, "gemischter Rasterbezug — im Einzelfall zu pruefen"


def pruefe_schnittstellen(sa: dict, sb: dict) -> dict:
    """Eine Schnittstelle gegen eine andere. Reihenfolge der Bedingungen
    folgt docs/07, Abschnitt 3."""
    gruende, auflagen = [], []

    # 1 Rollen
    if sb["rolle"] not in sa.get("paart_mit", []) or sa["rolle"] not in sb.get("paart_mit", []):
        gruende.append(f"Rollen passen nicht: {sa['rolle']} und {sb['rolle']}")

    # 2 Masse
    ok, txt = masse_passt(sa.get("rasterbezug", {}), sb.get("rasterbezug", {}))
    if not ok:
        gruende.append("Masse: " + txt)
    masse_txt = txt

    # 3 Mechanik
    ma, mb = sa.get("mechanische_rolle"), sb.get("mechanische_rolle")
    tragend = {"traegt_ab", "nimmt_auf"}
    if ma in tragend and mb in tragend and ma == mb:
        gruende.append(f"beide Seiten '{ma}' — Last wird nicht uebergeben")

    # 4 Kapazitaet, nur wenn beide tragend sind.
    #
    # SEMANTIK (praezisiert 08.08.2026 beim ersten Lauf): kapazitaetsklasse
    # bedeutet, was eine Schnittstelle AUFNEHMEN kann - nicht, was sie
    # weitergibt. Die Kombination ist deshalb nicht unmoeglich, wenn die
    # Klassen abweichen; sie ist durch die KLEINERE begrenzt. Ob diese
    # Grenze reicht, entscheidet die Projektlast (Gebaeudetyp-Parametersatz,
    # Spannweiten) - die kennt der Katalog nicht.
    #
    # Die erste Fassung verglich 'nehmend >= gebend' und meldete deshalb
    # 'passt nicht'. Das war eine Fehlinterpretation, die erst am realen
    # Paar auffiel.
    if {ma, mb} == tragend:
        ka, kb = sa.get("kapazitaetsklasse"), sb.get("kapazitaetsklasse")
        if ka in KAPAZITAET and kb in KAPAZITAET:
            bindend = KAPAZITAET[min(KAPAZITAET.index(ka), KAPAZITAET.index(kb))]
            auflagen.append(
                f"tragfaehig bis Klasse {bindend} (kleinere von {ka} und {kb}) — "
                "ob das fuer die Projektlast genuegt, entscheidet der "
                "Tragwerksplaner, nicht dieser Filter")
        else:
            auflagen.append("Kapazitaetsklasse fehlt auf einer Seite — nicht geprueft")

    # 5 Toleranz
    ta = sa.get("toleranz_mm", 0) + sb.get("toleranz_mm", 0)
    fuge = sa.get("fugentoleranz_mm") or sb.get("fugentoleranz_mm")
    if fuge is None:
        auflagen.append(
            f"Toleranzsumme {ta:.0f} mm — Fugentoleranz der Verbindung nicht "
            "hinterlegt, muss geklaert werden")
    elif ta > fuge:
        gruende.append(f"Toleranzsumme {ta:.0f} mm ueber Fugentoleranz {fuge:.0f} mm")

    # 6 Demontage
    da = (sa.get("demontage") or {}).get("richtung")
    db = (sb.get("demontage") or {}).get("richtung")
    if da and db and da == db:
        auflagen.append(
            f"beide Seiten loesen nach '{da}' — Rueckbaureihenfolge im Projekt "
            "zu pruefen (Katalog kennt die Einbaureihenfolge nicht)")

    ergebnis = PASST_NICHT if gruende else (AUFLAGE if auflagen else PASST)
    return {
        "schnittstelle_a": sa["schnittstelle_id"],
        "schnittstelle_b": sb["schnittstelle_id"],
        "ergebnis": ergebnis,
        "gruende": gruende,
        "auflagen": auflagen,
        "masse": masse_txt,
    }


def pruefe_paar(a: dict, b: dict) -> dict:
    treffer = []
    for sa in (a.get("schnittstellen") or []):
        for sb in (b.get("schnittstellen") or []):
            treffer.append(pruefe_schnittstellen(sa, sb))

    brauchbar = [t for t in treffer if t["ergebnis"] != PASST_NICHT]
    if not (a.get("schnittstellen") and b.get("schnittstellen")):
        gesamt = "nicht pruefbar"
    elif not brauchbar:
        gesamt = PASST_NICHT
    elif any(t["ergebnis"] == PASST for t in brauchbar):
        gesamt = PASST
    else:
        gesamt = AUFLAGE

    return {
        "a": a["bauteiltyp_id"], "b": b["bauteiltyp_id"],
        "ergebnis": gesamt,
        "kombinationen": treffer,
        "quellenstatus": {a["bauteiltyp_id"]: a.get("quellenstatus"),
                          b["bauteiltyp_id"]: b.get("quellenstatus")},
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Passungspruefung (Regel-Engine v0)")
    p.add_argument("--katalog", required=True)
    p.add_argument("--a", help="Bauteiltyp-ID; ohne Angabe werden alle Paare geprueft")
    p.add_argument("--b")
    args = p.parse_args()

    typen = lade_bauteiltypen(Path(args.katalog).resolve())
    if args.a and args.b:
        paare = [(typen[args.a], typen[args.b])]
    else:
        paare = list(combinations(typen.values(), 2))

    if not paare:
        print("Weniger als zwei Bauteiltypen im Katalog — nichts zu pruefen.")
        return

    unsicher = False
    for a, b in paare:
        r = pruefe_paar(a, b)
        print(f"\n{r['a']}  gegen  {r['b']}")
        print(f"  Ergebnis: {r['ergebnis'].upper()}")
        for k in r["kombinationen"]:
            zeichen = {PASST: "+", AUFLAGE: "!", PASST_NICHT: "-"}[k["ergebnis"]]
            print(f"    [{zeichen}] {k['schnittstelle_a']} / {k['schnittstelle_b']}")
            for g in k["gruende"]:
                print(f"          Grund:   {g}")
            for au in k["auflagen"]:
                print(f"          Auflage: {au}")
        for t, qs in r["quellenstatus"].items():
            if qs == "ungeprueft_sekundaerquelle":
                unsicher = True
        if r["ergebnis"] in (PASST, AUFLAGE):
            print("    Hinweis: 'passt' heisst 'lohnt die genaue Pruefung',")
            print("             nicht 'ist nachgewiesen'. Bemessung bleibt Rot-Zone.")

    if unsicher:
        print("\nMindestens ein beteiligter Bauteiltyp hat quellenstatus "
              "'ungeprueft_sekundaerquelle'.\nDas Ergebnis ist damit ein "
              "Arbeitsstand, keine Aussage gegenueber Dritten.")


if __name__ == "__main__":
    main()
