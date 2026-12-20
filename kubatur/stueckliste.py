#!/usr/bin/env python3
"""Mengengerüst aus der Kubatur — der erste Blick in die Materialbank.

Die Machbarkeitsstudie sagt, wie groß das Gebäude werden darf. Dieses Modul
sagt, **wie viele Bauteile** darin stecken würden, wenn man die Hülle mit dem
gewählten Bausystem füllt: aus dem Grundriss werden Wände, aus Wand und
Systemraster wird eine Stückzahl.

Drei Dinge, die es ausdrücklich **nicht** ist:

* **Kein Generator.** Es füllt eine vom Menschen gesetzte Kubatur, es sucht
  keine Kubatur (DR-0015 15.1, DR-0014 Nachtrag Auflage 2).
* **Keine Werkplanung.** Verband, Randstücke, Verschnitt, Vorspannstränge —
  das ist LP 5 und gehört dem Hersteller (DR-0016 G3). Die Zahl hier taugt für
  Materialbank und Δ-Rechnung, nicht für eine Bestellung.
* **Kein Materialpass.** Der braucht ein IFC-Modell mit gepinntem Hash und
  Instanz-Identitäten (DR-0014 14.3, DR-0017 17.4). Solange keins existiert,
  ist das hier ein Mengengerüst mit Herkunft — und sagt das auch.

Die Stückzahl rechnet **nicht dieses Modul**, sondern `menge_berechnen` aus
`stack-spec/nachweis/mengenregel.py` — dieselbe Funktion, die der
Materialpass-Generator benutzt. Zwei Mengenrechnungen wären eine zweite
Wahrheit (DR-0014 Nachtrag, Auflage 4).

Datenklasse K1.
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context auf den Pfad
import gewerke as gewerke_modul
import kennzahlen
import recht
from sitecontext.geometrie import flaeche

_pfade.nachweisschicht()
from mengenregel import menge_berechnen  # noqa: E402

FORMAT = "firn-mengengeruest"
VERSION = "0.1"


def katalogeintrag(bauteiltyp_id: str, verzeichnis: Path) -> dict:
    pfad = verzeichnis / f"{bauteiltyp_id}.yaml"
    if not pfad.exists():
        raise SystemExit(f"Bauteiltyp {bauteiltyp_id!r} nicht im Katalog: {pfad}")
    eintrag = recht._lade_datei(pfad)
    if not (eintrag.get("geometrie") or {}).get("laenge_mm"):
        raise SystemExit(f"{pfad.name}: geometrie.laenge_mm fehlt — ohne Steinmass "
                         f"keine Mengenregel")
    return eintrag


FORMAT_OEFFNUNGEN = "firn-kubatur-oeffnungen"


def lies_oeffnungen(pfad: Path) -> dict:
    """Fenster und Türen — gesetzt, nicht hergeleitet.

    Zwei Wege, die sich ergänzen:

    * **Anteil je Baukörper.** In der Machbarkeitsphase steht kein Fenster
      fest, ein Öffnungsanteil aber sehr wohl. Er wird proportional auf die
      Stückzahl angewendet — eine Näherung, die das Werkzeug als solche
      ausweist.
    * **Explizite Öffnungen.** Breite, Höhe, Anzahl je Wand. Die verdrängte
      Menge wird mit derselben Rasterregel gerechnet wie die Wand selbst und
      ist damit rastergenau.

    Liegt für eine Wand beides vor, gewinnt die explizite Öffnung: was gesetzt
    ist, schlägt die Quote.
    """
    roh = recht._lade_datei(pfad)
    if roh.get("format") != FORMAT_OEFFNUNGEN:
        raise SystemExit(f"{pfad.name}: erwartet format {FORMAT_OEFFNUNGEN!r}, "
                         f"gefunden {roh.get('format')!r}")
    anteil = {str(k): float(v) for k, v in (roh.get("anteil") or {}).items()}
    for k, v in anteil.items():
        if not 0.0 <= v < 1.0:
            raise SystemExit(f"{pfad.name}: Öffnungsanteil {v} für {k} liegt nicht zwischen "
                             f"0 und 1")
    liste = []
    for o in roh.get("oeffnungen") or []:
        for feld in ("koerper", "wand", "breite_m", "hoehe_m"):
            if o.get(feld) is None:
                raise SystemExit(f"{pfad.name}: Öffnung ohne {feld}")
        liste.append({"koerper": str(o["koerper"]), "wand": int(o["wand"]),
                      "geschoss": int(o["geschoss"]) if o.get("geschoss") else None,
                      "breite_m": float(o["breite_m"]), "hoehe_m": float(o["hoehe_m"]),
                      "anzahl": int(o.get("anzahl", 1)),
                      "art": str(o.get("art", "fenster"))})
    return {"anteil": anteil, "oeffnungen": liste}


def waende(koerper: dict, geschosshoehe: float, geschosse: int) -> list[dict]:
    """Aus dem Grundriss werden Wände: je Ringabschnitt und Geschoss eine.

    Der Ring ist die **äußere** Kontur. An jeder Ecke zählt die Länge damit um
    die Wandstärke doppelt; bei 125 mm und vier Ecken sind das 0,5 m Umfang.
    Das ist bewusst nicht wegkorrigiert: die Korrektur hängt am Verband, und
    der ist Werkplanung.
    """
    ring = koerper["ring"]
    raus = []
    for i in range(len(ring)):
        a, b = ring[i], ring[(i + 1) % len(ring)]
        laenge = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
        for g in range(1, geschosse + 1):
            raus.append({"koerper": koerper["id"], "wand": i + 1, "geschoss": g,
                         "laenge_m": round(laenge, 3), "hoehe_m": round(geschosshoehe, 3)})
    return raus


def rechne(ergebnis_variante: dict, variante: dict, bauteiltyp: dict,
           bauteiltyp_id: str, oeffnungen: dict | None = None) -> dict:
    geo = bauteiltyp["geometrie"]
    regel = {"art": "raster_fuellung",
             "raster_laenge_mm": geo["laenge_mm"],
             "raster_hoehe_mm": geo["hoehe_mm"]}
    posten, fehler = [], []
    for ke in ergebnis_variante["baukoerper"]:
        eingabe = next(b for b in variante["baukoerper"] if b["id"] == ke["id"])
        ring = kennzahlen.grundriss_ring(eingabe)
        for w in waende({"id": ke["id"], "ring": ring}, ke["geschosshoehe_m"], ke["geschosse"]):
            menge, herleitung, f = menge_berechnen(
                regel, {"laenge_m": w["laenge_m"], "hoehe_m": w["hoehe_m"],
                        "dicke_m": geo.get("tiefe_mm", 0) / 1000.0 or None,
                        "flaeche_qm": None})
            fehler += f
            eintrag = {**w, "bauteiltyp_ref": bauteiltyp_id, "stueck_brutto": menge,
                       "wandflaeche_m2": round(w["laenge_m"] * w["hoehe_m"], 2),
                       "herleitung": herleitung}
            abzug, oeffnungsflaeche, art = 0, 0.0, None
            passend = [o for o in (oeffnungen or {}).get("oeffnungen", [])
                       if o["koerper"] == w["koerper"] and o["wand"] == w["wand"]
                       and o["geschoss"] in (None, w["geschoss"])]
            if passend:
                art = "explizit"
                for o in passend:
                    n, _, of = menge_berechnen(
                        regel, {"laenge_m": o["breite_m"], "hoehe_m": o["hoehe_m"],
                                "dicke_m": None, "flaeche_qm": None})
                    fehler += of
                    abzug += (n or 0) * o["anzahl"]
                    oeffnungsflaeche += o["breite_m"] * o["hoehe_m"] * o["anzahl"]
            elif (oeffnungen or {}).get("anteil", {}).get(w["koerper"]):
                art = "anteil"
                quote = oeffnungen["anteil"][w["koerper"]]
                abzug = int(round((menge or 0) * quote))
                oeffnungsflaeche = eintrag["wandflaeche_m2"] * quote
            if art:
                eintrag.update({"oeffnungsart": art, "abzug_stueck": abzug,
                                "oeffnungsflaeche_m2": round(oeffnungsflaeche, 2)})
            eintrag["stueck"] = max((menge or 0) - abzug, 0) if menge is not None else None
            posten.append(eintrag)
    stueck = sum(p["stueck"] or 0 for p in posten)
    brutto = sum(p["stueck_brutto"] or 0 for p in posten)
    wandflaeche = sum(p["wandflaeche_m2"] for p in posten)
    oeffnungsflaeche = sum(p.get("oeffnungsflaeche_m2", 0.0) for p in posten)
    masse_je = bauteiltyp.get("masse_kg_je_einheit")
    return {
        "format": FORMAT, "version": VERSION, "datenklasse": "K1",
        "erzeugt_am": date.today().isoformat(),
        "bauteiltyp_ref": bauteiltyp_id,
        "mengenregel": {**regel, "quelle": "stack-spec/nachweis/mengenregel.py"},
        "posten": posten,
        "summe_stueck": stueck,
        "summe_stueck_brutto": brutto,
        "summe_oeffnungsflaeche_m2": round(oeffnungsflaeche, 1),
        "oeffnungen_erfasst": bool(oeffnungen and (oeffnungen.get("oeffnungen")
                                                   or oeffnungen.get("anteil"))),
        "oeffnungsarten": sorted({p["oeffnungsart"] for p in posten if p.get("oeffnungsart")}),
        "summe_wandflaeche_m2": round(wandflaeche, 1),
        "masse_kg_je_einheit": masse_je,
        "summe_masse_kg": round(stueck * masse_je, 1) if masse_je else None,
        "fehler": fehler,
    }


def fragen(mengen: dict, abdeckung: dict, erschliessung: list[dict] | None,
           flaechenmethode: str = "") -> list[str]:
    """Was der Lauf aufgedeckt hat — Auflage 3 des DR-0014-Nachtrags."""
    f = []
    if mengen["masse_kg_je_einheit"] is None:
        f.append(f"**Masse je Einheit fehlt im Katalog** ({mengen['bauteiltyp_ref']}, bewusst "
                 f"null). Damit hat dieses Mengengerüst kein Gewicht — und ohne Gewicht gibt "
                 f"es keine Materialbank-Zahl, keinen massegewichteten Zirkularitätsindex und "
                 f"keinen Restwert. Das ist die teuerste offene Angabe der ganzen Kette. "
                 f"Herstelleranfrage.")
    if not mengen.get("oeffnungen_erfasst"):
        f.append("**Öffnungen sind nicht abgezogen.** Fenster und Türen fehlen, die Stückzahl "
                 "ist damit eine Obergrenze. Bei 20 % Öffnungsanteil liegt sie rund ein "
                 "Fünftel zu hoch — mit --oeffnungen wird daraus eine Netto-Menge.")
    elif "anteil" in mengen.get("oeffnungsarten", []):
        f.append("**Öffnungen als Quote.** Für mindestens eine Wand liegt nur ein "
                 "Öffnungsanteil vor, kein konkretes Fenster. Der Abzug ist dann "
                 "proportional und nicht rastergenau — sobald die Fassade steht, sind "
                 "explizite Öffnungen die bessere Eingabe.")
    f.append("**Nur die Hülle.** Innenwände, Decken und Gründung sind nicht enthalten — die "
             "Kubatur kennt sie nicht. Für die Decken braucht es ein zweites Bausystem, für "
             "die Innenwände eine Grundrissidee.")
    if erschliessung:
        f.append(f"**Erschließung nicht gefüllt.** {len(erschliessung)} Kern(e) bzw. "
                 f"Schachtzone(n) sind gesetzt, ihre Wände zählen hier aber nicht mit.")
    if flaechenmethode.startswith("vereinigt"):
        f.append("**Überlappende Baukörper.** Die Kennzahlen rechnen die Grundfläche vereinigt, "
                 "dieses Mengengerüst summiert die Wände beider Körper — die gemeinsame Wand "
                 "steckt doppelt darin. Wo zwei Körper aneinanderstoßen, ist die Zahl zu hoch.")
    f.append("**Ecken zählen doppelt.** Der Grundriss ist die Außenkontur; an jeder Ecke "
             "überlappen zwei Wände um die Wandstärke. Die Korrektur hängt am Verband und "
             "damit an der Werkplanung (LP 5, DR-0016 G3).")
    if abdeckung and abdeckung["systemabdeckung_gewerke"] < 1.0:
        f.append(f"**Es geht um {abdeckung['systemabdeckung_gewerke']*100:.0f} % der Gewerke.** "
                 f"Was hier gerechnet wird, ist der systemisch belegte Teil des Gebäudes, "
                 f"nicht das Gebäude.")
    return f


def _tsd(zahl: float, nachkomma: int = 0) -> str:
    """Tausenderpunkt und Dezimalkomma — nur auf Zahlen, nicht auf den Satz."""
    return f"{zahl:,.{nachkomma}f}".replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def bericht(mengen: dict, abdeckung: dict | None, fragenliste: list[str]) -> str:
    z = ["Mengengerüst aus der Kubatur", "=" * 62]
    if abdeckung:
        z.append(f"  Systemabdeckung: {abdeckung['systemabdeckung_gewerke']*100:.1f} % der "
                 f"Gewerke" + (f", {abdeckung['systemabdeckung_masse']*100:.1f} % der Masse "
                               f"[{abdeckung['systemabdeckung_masse_herkunft']}]"
                               if "systemabdeckung_masse" in abdeckung else ""))
    r = mengen["mengenregel"]
    z += [f"  Bausystem      : {mengen['bauteiltyp_ref']}",
          f"  Mengenregel    : raster_fuellung {r['raster_laenge_mm']} x "
          f"{r['raster_hoehe_mm']} mm ({r['quelle']})", ""]
    je_koerper: dict[str, list] = {}
    for p in mengen["posten"]:
        je_koerper.setdefault(p["koerper"], []).append(p)
    for kid, posten in je_koerper.items():
        stueck = sum(p["stueck"] or 0 for p in posten)
        flaeche_k = sum(p["wandflaeche_m2"] for p in posten)
        wände = len({p["wand"] for p in posten})
        geschosse = len({p["geschoss"] for p in posten})
        z.append(f"  {kid}: {wände} Wände x {geschosse} Geschoss(e) = {len(posten)} Posten, "
                 f"{_tsd(flaeche_k)} m² Wandfläche, {_tsd(stueck)} Stück")
    z += [""]
    if mengen.get("oeffnungen_erfasst"):
        abzug = mengen["summe_stueck_brutto"] - mengen["summe_stueck"]
        anteil = abzug / mengen["summe_stueck_brutto"] if mengen["summe_stueck_brutto"] else 0
        z += [f"  Brutto: {_tsd(mengen['summe_stueck_brutto'])} Stück auf "
              f"{_tsd(mengen['summe_wandflaeche_m2'])} m² Wandfläche",
              f"  Öffnungen: {_tsd(mengen['summe_oeffnungsflaeche_m2'], 1)} m² "
              f"({', '.join(mengen['oeffnungsarten'])}) — Abzug {_tsd(abzug)} Stück "
              f"({anteil*100:.1f} %)",
              f"  Netto: {_tsd(mengen['summe_stueck'])} Stück"]
    else:
        z += [f"  Summe: {_tsd(mengen['summe_stueck'])} Stück auf "
              f"{_tsd(mengen['summe_wandflaeche_m2'])} m² Wandfläche (ohne Öffnungsabzug)"]
    z.append("  Masse: " + (f"{_tsd(mengen['summe_masse_kg']/1000, 1)} t"
                            if mengen["summe_masse_kg"]
                            else "nicht berechenbar — masse_kg_je_einheit fehlt im Katalog"))
    if mengen["fehler"]:
        z += ["", "  FEHLER aus der Mengenregel:"] + [f"    - {f}" for f in set(mengen["fehler"])]
    z += ["", "Was dieser Lauf aufgedeckt hat", "-" * 62]
    for i, f in enumerate(fragenliste, 1):
        z.append(f"  {i}. " + f.replace("**", ""))
    return "\n".join(z)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("studie", help="kubatur.json")
    p.add_argument("--variante", required=True)
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--recht")
    p.add_argument("--gewerke", default="gewerke.yaml")
    p.add_argument("--massenanteile")
    p.add_argument("--erschliessung")
    p.add_argument("--oeffnungen", metavar="DATEI",
                   help="Fenster und Tueren: Anteil je Baukoerper und/oder explizite "
                        "Oeffnungen (gesetzt, nicht hergeleitet)")
    p.add_argument("--katalog", help="Verzeichnis der Bauteiltypen "
                                     "(Standard: ../../catalog-community/bauteiltypen)")
    p.add_argument("--gewerk", default="tragwerk", help="welches Gewerk gefuellt wird")
    p.add_argument("--output", default="mengengeruest.json")
    args = p.parse_args(argv)

    studie = json.loads(Path(args.studie).read_text())
    kontext = json.loads(Path(args.kontext).read_text())
    rechtsdatei = args.recht or (studie.get("recht") or {}).get("datei")
    regelwerk = recht.lade(rechtsdatei, kontext, studie.get("regeln"))
    erschliessung = (kennzahlen.lies_erschliessung(Path(args.erschliessung), kontext)
                     if args.erschliessung else studie.get("erschliessung") or None)
    ergebnis = kennzahlen.rechne(studie, kontext, regelwerk,
                                 float(studie.get("systemraster_mm", 125.0)), erschliessung)
    ev = next((v for v in ergebnis["varianten"] if v["name"] == args.variante), None)
    if ev is None:
        raise SystemExit(f"Variante {args.variante!r} nicht in der Studie.")
    variante = next(v for v in studie["varianten"] if v["name"] == args.variante)

    schichtung = gewerke_modul.lade(Path(args.gewerke))
    eintrag = next((e for e in schichtung if e["gewerk"] == args.gewerk), None)
    if eintrag is None or eintrag["zustand"] != "systemisch_belegt":
        raise SystemExit(f"Gewerk {args.gewerk!r} ist nicht systemisch belegt — es gibt nichts "
                         f"zu fuellen. Zustand: {eintrag['zustand'] if eintrag else 'fehlt'}")
    anteile, _ = gewerke_modul.lade_anteile(
        Path(args.massenanteile) if args.massenanteile else None)
    abdeckung = gewerke_modul.rechne(schichtung, anteile)

    verzeichnis = Path(args.katalog) if args.katalog else (
        Path(__file__).resolve().parents[2] / "catalog-community" / "bauteiltypen")
    bauteiltyp = katalogeintrag(eintrag["bausystem_ref"], verzeichnis)
    oeffnungen = lies_oeffnungen(Path(args.oeffnungen)) if args.oeffnungen else None
    mengen = rechne(ev, variante, bauteiltyp, eintrag["bausystem_ref"], oeffnungen)
    fragenliste = fragen(mengen, abdeckung, erschliessung,
                         ev["kennzahlen"].get("flaechenmethode", ""))

    print(bericht(mengen, abdeckung, fragenliste))
    Path(args.output).write_text(json.dumps(
        {**mengen, "variante": args.variante, "gewerk": args.gewerk,
         "systemabdeckung": {k: v for k, v in abdeckung.items() if k != "massenanteile"},
         "offene_fragen": fragenliste}, ensure_ascii=False, indent=1))
    print(f"\n{args.output} geschrieben")
    return 0


if __name__ == "__main__":
    sys.exit(main())
