#!/usr/bin/env python3
"""Entwurf und Kontext als eine OBJ-Datei — fuer Renderings.

Was ein Projektentwickler fuer ein Bild braucht, ist nicht die Rechnung,
sondern die Geometrie: der Entwurf, der Bestand, die Nachbarschaft und das
Gelaende, in einer Datei, die Blender, SketchUp oder Twinmotion liest.

Die Kontextseite macht `sitecontext.obj` — sie gehoert dorthin, weil sie
ohne dieses Werkzeug Sinn ergibt (eine Energieberatung braucht dieselbe
Geometrie und nicht die Kubatur-Rechnung). Hier kommt nur der Entwurf dazu.

**Der Dachkoerper wird nicht neu gerechnet.** Die Punkte kommen aus
`dach.geometrie()`, also aus demselben Modul, das die Flaechen rechnet, und
Pruefung 33 haelt sie gegen die JavaScript-Fassung der Oberflaeche und die
Flaeche aus den Eckpunkten gegen die Flaeche aus den Massen. Ein Export, der
seine eigene Geometrie erfindet, zeigt irgendwann ein anderes Haus als die
Zahlen daneben.

Aufruf:

    python3 export3d.py --kontext kontext.json --studie kubatur.json \\
        --variante 0 --output modell.obj
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import _pfade  # noqa: F401  — legt site-context und stack-spec auf den Pfad
from sitecontext import obj as OBJ

import dach as dachmodul
import fassung
import kennzahlen
import recht as rechtmodul
import renderpaket
from sitecontext import herkunft as HK
from vorfuehrung import MARKE as VF_MARKE

# Das Blender-Skript aus dem Render-Chat, das in jedes Paket mitgeht.
SKRIPT = Path(__file__).resolve().parent / "render" / "firn_render_setup.py"


def entwurf_ins_netz(netz: "OBJ.Netz", variante: dict, null_m_nhn: float,
                     kontext: dict) -> dict:
    """Jeden Baukoerper der Variante als Koerper mit Dach ergaenzen.

    Jeder Koerper steht auf seinem Fusspunkt aus kennzahlen.hoehenbezug —
    derselbe wie in der Rechnung (#132). Bis zum 24.10.2026 stand er auf
    dem Bezugspunkt und steckte am Hang bis 1,1 m im Boden.
    """
    gezaehlt, mit_dach, arten = 0, 0, []
    for k in variante.get("baukoerper", []):
        ring = kennzahlen.grundriss_ring(k)
        hb = kennzahlen.hoehenbezug(kontext, ring)
        arten.append(hb["art"])
        fuss = hb["basis_m_nhn"] - null_m_nhn
        wand = float(k.get("geschosse", 1)) * float(k.get("geschosshoehe_m", 3.0))
        d = dachmodul.pruefe(k.get("dach"))
        breite, tiefe = float(k.get("breite", 0.0)), float(k.get("tiefe", 0.0))
        hoehen = dachmodul.hoehen(d, breite, tiefe, wand)
        flaechen = []
        if d["form"] != "flach" and breite and tiefe:
            # **Ohne Dachueberstand**, und das ist eine Entscheidung.
            # Mit Ueberstand steht das Dach ueber der Wand, und unter der
            # Traufe bliebe ein offener Spalt — ein Loch, durch das ein
            # Renderer ins Haus sieht. Die Alternative waere, die Untersicht
            # zu schliessen; das ist eine Ringflaeche mit Loch, und fuer ein
            # Massenmodell steht ihr Aufwand in keinem Verhaeltnis. Ein
            # sauber abgeschnittenes Dach ist eine sichtbare Vereinfachung,
            # ein Loch ist ein Fehler. Der Ueberstand steht im Beipackzettel.
            flaechen = dachmodul.geometrie(
                k.get("mitte") or [0.0, 0.0], breite, tiefe,
                float(k.get("drehung_grad", 0.0)), dict(d, ueberstand_m=0.0),
                hoehen["traufhoehe_m"], hoehen["firsthoehe_m"])
        dachflaechen = [[[q[0], q[1], fuss + q[2]] for q in f] for f in flaechen]
        mitte = (sum(p[0] for p in ring) / len(ring),
                 sum(p[1] for p in ring) / len(ring), fuss + wand / 2.0)
        if dachflaechen:
            # Dieselbe Behandlung wie beim Bestand: die Wand folgt dem Dach,
            # sonst klafft an jedem Giebel ein Dreieck.
            OBJ._wand_bis_dach(netz, ring, fuss, fuss + wand, dachflaechen,
                               "entwurf", "entwurf")
            for f in dachflaechen:
                netz.flaeche(OBJ.nach_aussen(f, mitte), "entwurf", "entwurfdach")
        else:
            netz.prisma(ring, fuss, fuss + wand, "entwurf", "entwurf")
        netz.flaeche(OBJ.nach_aussen([[p[0], p[1], fuss] for p in ring], mitte),
                     "entwurf", "entwurf")
        gezaehlt += 1
        mit_dach += 1 if flaechen else 0
    return {"koerper": gezaehlt, "mit_dach": mit_dach, "hoehenbezug_arten": arten}


def entwurf_hoehenbezug(arten: list[str]) -> str:
    """Ein Wert für alle Körper (#150; Vorschlag Chat 01, 06.11.2026).

    `nullpunkt`, sobald ein einziger Körper darauf steht — die vorsichtigere
    Aussage: der Bildhinweis sagt dann nicht „steht auf dem Gelände“ für
    einen Körper, der es nicht tut. Ohne Körper ebenfalls `nullpunkt`.
    """
    hoch, null = kennzahlen.HOEHENBEZUG_ART
    return hoch if arten and all(a == hoch for a in arten) else null


def schwaechste_herkunft(auskunft: dict | None) -> str:
    """Aus der Studie gelesen, nicht neu gerechnet (#150, Chat 01 06.11.2026).

    Ohne Auskunft sagt das Paket, dass es den Wert nicht kennt
    (`nicht_ableitbar`), statt einen zu erfinden — jeder Fall, der hier
    ankommt, verdient diese Antwort (Prüfleitlinie, Rückfall).
    """
    w = (((auskunft or {}).get("annahmen") or {}).get("abdeckung") or {}).get("schwaechste_herkunft")
    if w is None:
        return HK.NICHT_ABLEITBAR
    if w not in HK.ZUSTAENDE:
        raise SystemExit(f"machbarkeit.json: schwaechste_herkunft {w!r} ist kein Herkunftszustand.")
    return w


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--studie", default="kubatur.json")
    p.add_argument("--variante", type=int, default=0)
    p.add_argument("--output", default="modell.obj")
    p.add_argument("--yup", action="store_true",
                   help="Achsen fuer Programme drehen, die Y oben erwarten")
    p.add_argument("--ohne-gelaende", action="store_true")
    p.add_argument("--ohne-kontext", action="store_true",
                   help="nur den Entwurf ausgeben")
    # Ob der Bestand ins Bild gehoert, sagt bestand_umgang der Variante
    # (DR-0029 Nachtrag, #130). Die Schalter sind die Uebersteuerung von Hand
    # und stehen dann in der Kopfzeile.
    uebersteuern = p.add_mutually_exclusive_group()
    uebersteuern.add_argument("--ohne-bestand", action="store_true",
                              help="den Bestand weglassen, auch wenn die Variante "
                                   "ihn behaelt (Uebersteuerung, wird vermerkt)")
    uebersteuern.add_argument("--mit-bestand", action="store_true",
                              help="den Bestand zeigen, auch beim Ersatzneubau "
                                   "(Uebersteuerung, wird vermerkt)")
    p.add_argument("--paket", metavar="ZIP",
                   help="statt einer losen OBJ-Datei ein Archiv mit Modell, "
                        "Material, Beipackzettel, Sonnenstand und "
                        "Kamerastandpunkten")
    p.add_argument("--auskunft", metavar="JSON",
                   help="machbarkeit.json der Studie: liefert schwaechste_herkunft "
                        "fuer paket.json (#150). Ohne Angabe: nicht_ableitbar")
    p.add_argument("--lauf", metavar="ORDNER",
                   help="Laufordner: trägt er die Marke des Vorführlaufs, steht im Paket "
                        "erfunden = ja (#210). Ohne Angabe: nein")
    p.add_argument("--recht", metavar="YAML",
                   help="Regelwerk fuer den Beipackzettel (planungsrecht.yaml)")
    a = p.parse_args(argv)

    kpfad = Path(a.kontext)
    kontext = json.loads(kpfad.read_text(encoding="utf-8"))
    null = kontext["bezugspunkt"]["gelaende_m_nhn"]

    studie = json.loads(Path(a.studie).read_text(encoding="utf-8"))
    varianten = studie.get("varianten") or []
    if not varianten:
        raise SystemExit(f"{a.studie} fuehrt keine Varianten.")
    if not 0 <= a.variante < len(varianten):
        raise SystemExit(f"Variante {a.variante} gibt es nicht — "
                         f"{len(varianten)} vorhanden (0 bis {len(varianten) - 1}).")
    variante = varianten[a.variante]
    darstellung = renderpaket.bestand_darstellung(
        variante, "ohne" if a.ohne_bestand else ("mit" if a.mit_bestand else None))

    if a.ohne_kontext:
        netz, zaehlung = OBJ.Netz(), {}
    else:
        # #208 (Chat 01, 22.11.2026): der Bestand geheftet, wie Export und
        # 3D-Seite (bestand_export.koerper) — ein Netz an allen drei Stellen.
        # ALKIS-Häuser ohne LoD2 bleiben, wie sie waren (meist ohne Höhe).
        import bestand_export as BX
        netz, zaehlung = OBJ.aus_kontext(kontext, mit_gelaende=not a.ohne_gelaende,
                                         mit_bestand=darstellung["mit_bestand"],
                                         bestand=BX.koerper(kontext) + BX.ohne_koerper(kontext))
    # Jeder Koerper steht auf dem hoechsten Gelaendepunkt an seinen Ecken —
    # dieselbe Setzung wie in Rechnung und Vorschau (#132). Sie steht im Kopf.
    zaehlung.update(entwurf_ins_netz(netz, variante, null, kontext))

    kopf = OBJ.kopfzeilen(kontext, a.yup, kpfad.name)
    kopf.insert(1, f"Variante: {variante.get('name') or a.variante}")
    # Gezaehlt wird, was wirklich im Netz steht — nicht das Feld
    # `bestand.anzahl` aus der kontext.json. Eine aeltere Datei fuehrt das
    # Feld nicht, und dann stand die Zeile nicht da, obwohl der Bestand in
    # der Datei lag (gefunden am 18.10.2026 ueber Pruefung 41).
    if not a.ohne_kontext:
        kopf.append(renderpaket.bestand_kopfzeile(darstellung, zaehlung.get("bestand", 0)))
    kopf.append("Der Entwurf steht auf dem hoechsten Gelaendepunkt an seinen Ecken "
                "(wie in der Rechnung) — am Hang auf einem Sockel an der Talseite.")
    ueberstaende = {float((k.get("dach") or {}).get("ueberstand_m") or 0.0)
                    for k in variante.get("baukoerper", [])}
    if ueberstaende - {0.0}:
        kopf.append("Das Dach ist ohne Dachueberstand dargestellt (gesetzt: "
                    + ", ".join(f"{u:.2f} m" for u in sorted(ueberstaende))
                    + ") — sonst bliebe unter der Traufe ein offener Spalt.")

    if a.paket:
        ziel = Path(a.paket)
        with tempfile.TemporaryDirectory() as ablage:
            obj = Path(ablage) / "modell.obj"
            zahlen = OBJ.schreibe(netz, obj, kopf, a.yup)
            sonne = renderpaket.sonne(kontext)
            kameras = renderpaket.kameras(kontext, variante)
            regelwerk = None
            if a.recht:
                try:
                    regelwerk = rechtmodul.lade(a.recht, kontext,
                                                studie.get("regeln"))
                except BaseException:
                    # Ein fehlendes Regelwerk darf kein Bild verhindern. Der
                    # Beipackzettel laesst den Abschnitt dann weg, statt
                    # etwas hineinzuschreiben, das nicht geprueft ist.
                    regelwerk = None
            blatt = renderpaket.beipackzettel(kontext, variante, regelwerk,
                                              sonne, kameras, kopf, zahlen)
            with zipfile.ZipFile(ziel, "w", zipfile.ZIP_DEFLATED) as archiv:
                archiv.write(obj, "modell.obj")
                archiv.write(obj.with_suffix(".mtl"), "modell.mtl")
                archiv.writestr("rendern.md", blatt)
                archiv.writestr("sonne.json",
                                json.dumps(sonne, ensure_ascii=False, indent=1))
                archiv.writestr("kameras.json",
                                json.dumps(kameras, ensure_ascii=False, indent=1))
                # Was das Paket zeigt, maschinenlesbar (DR-0029 Nachtrag
                # Ziff. 5). Das Blender-Skript braucht es fuer den Bildhinweis;
                # eine Uebersteuerung erkennt es daran, dass beide Felder sich
                # widersprechen. Felder: render/vertrag.py.
                archiv.writestr("paket.json", json.dumps({
                    "bestand_umgang": darstellung["umgang"],
                    "bestand_dargestellt": bool(zaehlung.get("bestand", 0)),
                    # #150: Felder für die Hinweiszeile unter dem Bildvermerk.
                    "schwaechste_herkunft": schwaechste_herkunft(
                        json.loads(Path(a.auskunft).read_text(encoding="utf-8"))
                        if a.auskunft else None),
                    "entwurf_hoehenbezug": entwurf_hoehenbezug(
                        zaehlung.get("hoehenbezug_arten") or []),
                    # #128: kein Vertragsfeld — das Blender-Skript liest es
                    # nicht; es sagt nur, mit welchem Code das Paket entstand.
                    "erzeugt_mit": fassung.erzeugt_mit(),
                    # #210 (c): aus der Marke des Vorführlaufs im Laufordner.
                    "erfunden": "ja" if a.lauf and (Path(a.lauf) / VF_MARKE).exists() else "nein",
                }, ensure_ascii=False, indent=1))
                # Das Blender-Skript reist mit. Es will ohnehin neben
                # sonne.json liegen, und es haengt an den Feldnamen dieses
                # Pakets (render/README.md, Abschnitt Vertrag). Liegt es woanders, laufen
                # Paket und Skript auseinander, ohne dass es jemand merkt —
                # genau das hat der Render-Chat am 18.10.2026 als Risiko
                # genannt. Fehlt es, faellt das Paket nicht aus: ein Bild
                # entsteht auch von Hand.
                if SKRIPT.exists():
                    archiv.write(SKRIPT, SKRIPT.name)
        teile = ["modell.obj", "modell.mtl", "rendern.md", "sonne.json",
                 "kameras.json", "paket.json"]
        if SKRIPT.exists():
            teile.append(SKRIPT.name)
        print(f"{a.paket} geschrieben ({ziel.stat().st_size // 1024} KB) — "
              + ", ".join(teile))
        print(f"  Entwurf    : {zaehlung.get('koerper', 0)} Baukoerper, "
              f"{zaehlung.get('mit_dach', 0)} mit Dachflaechen "
              f"(Variante {variante.get('name') or a.variante})")
        if not a.ohne_kontext:
            print(f"  Bestand    : {zaehlung.get('bestand', 0)} Gebaeude")
            print(f"  Nachbarn   : {zaehlung.get('nachbarn', 0)} Gebaeude")
            print(f"  Gelaende   : {zaehlung.get('gelaende_maschen', 0)} Maschen")
        print("  Achsen     : " + ("Y oben (gedreht)" if a.yup else "Z oben (ungedreht)"))
        return 0

    zahlen = OBJ.schreibe(netz, Path(a.output), kopf, a.yup)

    print(f"{a.output} geschrieben ({zahlen['bytes'] // 1024} KB, "
          f"{zahlen['punkte']} Punkte, {zahlen['flaechen']} Flaechen)")
    print(f"  Material   : {zahlen['mtl']}")
    print(f"  Entwurf    : {zaehlung.get('koerper', 0)} Baukoerper, "
          f"{zaehlung.get('mit_dach', 0)} mit Dachflaechen "
          f"(Variante {variante.get('name') or a.variante})")
    if not a.ohne_kontext:
        print(f"  Bestand    : {zaehlung.get('bestand', 0)} Gebaeude")
        print(f"  Nachbarn   : {zaehlung.get('nachbarn', 0)} Gebaeude")
        print(f"  Gelaende   : {zaehlung.get('gelaende_maschen', 0)} Maschen")
    print("  Achsen     : " + ("Y oben (gedreht)" if a.yup else "Z oben (ungedreht)"))
    print("  Gruppen    : grundstueck, gelaende, nachbarn, bestand, entwurf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
