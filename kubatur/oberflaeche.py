#!/usr/bin/env python3
"""Erzeugt kubatur.html — eine Datei, im Browser zu oeffnen.

Links die Baukoerper-Parameter, in der Mitte Kontext und Kubatur in 3D,
rechts die Kennzahlen, unten der Variantenvergleich. Export als kubatur.json.

Die Oberflaeche rechnet eine **Vorschau**. Verbindlich ist kennzahlen.py:

    python3 kennzahlen.py kubatur.json --pruefe

Der Export vermerkt den SHA-256 der Kontextdatei; kennzahlen.py verweigert
die Rechnung, wenn die Studie gegen einen anderen Kontext gezeichnet wurde.

3D-Bibliothek: deck.gl (Apache-2.0), nicht Eigenbau. Standardmaessig wird
`vendor/deck.gl.min.js` genutzt, wenn vorhanden, sonst das CDN (siehe
vendor/HOLEN.md — der Rechner braucht dafuer Netz).
"""
from __future__ import annotations

import stil as ST
import argparse
import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path

import beispielrechnung as BR
import kennzahlen
import lagechips as LC
import kurztexte as KT
from html import escape as html_escape
import luftbild as LB
import recht
import netz3d as N3
import _pfade  # noqa: F401  — legt site-context auf den Pfad
from sitecontext import ausrichtung as AR
from sitecontext import herkunft as HK
from sitecontext import obj as OBJ
from sitecontext.belege import erfunden, sha256
from sitecontext.geometrie import intervalle

DECKGL_VERSION = "9.3.11"
# jsDelivr, nicht cdnjs: deck.gl ist auf cdnjs nicht gelistet (geprueft 04.09.2026,
# die dortige URL lieferte 404). jsDelivr liefert das UMD-Bundle, das den globalen
# Namen `deck` setzt.
DECKGL_CDN = f"https://cdn.jsdelivr.net/npm/deck.gl@{DECKGL_VERSION}/dist.min.js"


def start_studie(kontext: dict, regeln: dict) -> dict:
    """Eine erste, absichtlich konservative Variante als Startpunkt."""
    flaeche_m2 = kontext["grundstueck"]["flaeche_m2"]
    # Im § 34 ohne Nachbar-Flurstücke ist keine GRZ bekannt. Dann wird die
    # Startvariante mit 0,3 bemessen — eine Annahme fürs erste Bild, keine
    # Aussage; die Ampel prüft sie ohnehin nicht gegen einen Höchstwert.
    grz = regeln.get("grz_max") or 0.3
    ziel = flaeche_m2 * grz * 0.8
    # An den Zuschnitt anpassen: ein schmales, tiefes Grundstueck vertraegt kein
    # quadratisches Startvolumen. 60 % der Bounding Box als Obergrenze.
    ring = kontext["grundstueck"]["ring_lokal"]

    def freie_spanne(achse: int) -> float:
        """Nutzbare Weite des Grundstücks durch den Schwerpunkt, in einer Achse.

        Die Bounding Box führt bei L- oder Bandformen in die Irre: ein
        L-förmiges Flurstück ist laut Box deutlich tiefer als sein bebaubarer Teil.
        """
        gedreht = ring if achse == 0 else [[p[1], p[0]] for p in ring]
        abschnitte = intervalle([gedreht], 0.0)        # Schnitt bei x = 0 (Schwerpunkt)
        passend = [(a, b) for a, b in abschnitte if a <= 0.0 <= b]
        return (passend[0][1] - passend[0][0]) if passend else (
            max(p[0] for p in gedreht) - min(p[0] for p in gedreht))

    frei_x, frei_y = freie_spanne(1), freie_spanne(0)
    breite = round(max(6.0, min(frei_x * 0.7, (ziel * 1.6) ** 0.5)), 1)
    tiefe = round(max(6.0, min(frei_y * 0.7, ziel / breite)), 1)
    return {
        "varianten": [
            {
                "name": "A",
                "baukoerper": [
                    {
                        "id": "K1",
                        "mitte": [0.0, 0.0],
                        "breite": breite,
                        "tiefe": tiefe,
                        "drehung_grad": 0.0,
                        "geschosse": 3,
                        "geschosshoehe_m": regeln["geschosshoehe_m"],
                    }
                ],
            }
        ]
    }


VORLAGE = r"""<!doctype html>
<html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<script>/* Leitstand (Beschluss 3): gespeicherte Wahl vor dem ersten Bild setzen. */
try{var t=localStorage.getItem("__THEMA_SCHLUESSEL__");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t;}catch(e){}</script>
<title>__TITELVORSATZ__Kubatur-Studie — __KENNUNG__</title><style>
__TOKENS__
 /* Gelbe Toenung nur 6 %: mit 15 % kam die gelbe Ampel hell auf 4,08 (D4, 08.11.2026). */
 *{box-sizing:border-box}
 body{font:15px/1.5 var(--font);
      margin:0;padding:1.5rem;color:var(--fg);background:var(--bg)}
 h1{font-size:1.35rem;margin:0 0 .2rem} .u{color:var(--muted);margin:0 0 1rem;font-size:.9rem}
 .warn{background:color-mix(in oklch, var(--status-offen) 6%, var(--bg));border-left:3px solid var(--status-offen);padding:.6rem .9rem;
       margin:0 0 1.2rem;font-size:.88rem;border-radius:0 4px 4px 0}
 .grid{display:grid;grid-template-columns:300px 1fr 240px;gap:1.2rem;align-items:start}
 .panel{border:1px solid var(--border);border-radius:8px;padding:1rem;background:var(--bg-alt)}
 .panel h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;
           color:var(--muted);margin:0 0 .8rem}
 label{display:block;font-size:.85rem;margin:.7rem 0 .2rem;color:var(--muted)}
 select,input[type=number]{width:100%;padding:.35rem;border:1px solid var(--rand-bedien);border-radius:5px;
        background:var(--bg);color:inherit;font:inherit;font-size:.88rem}
 input[type=range]{width:100%;margin:.1rem 0 0}
 .reihe{display:grid;grid-template-columns:1fr 74px;gap:.5rem;align-items:center}
 .stage{border:1px solid var(--border);border-radius:8px;background:var(--bg);position:relative;
        height:560px;overflow:hidden}
 .stage canvas{display:block}
 /* P4 (Gründer 20.11.2026: „zu viel hoch und runter scrollen“): ab 1100 px
    ist die Arbeitsfläche genau einen Bildschirm hoch. Werkzeug und Kennzahlen
    scrollen in sich, das 3D-Bild füllt die Mitte, die Leiste darunter.
    Darunter wie bisher untereinander. */
 @media (min-width:1100px){
   .grid.werkstatt{height:calc(100vh - 1.5rem - var(--kette-h, 0px));min-height:34rem;align-items:stretch;
     grid-template-columns:300px minmax(0,1fr) 260px}
   .grid.werkstatt>.panel{overflow:auto;min-height:0}
   .grid.werkstatt>.mitte{display:flex;flex-direction:column;min-height:0;min-width:0}
   .grid.werkstatt>.mitte>.stage{flex:1 1 auto;height:auto;min-height:16rem}
   .grid.werkstatt>.mitte>.leiste,.grid.werkstatt>.mitte>.legende{flex:none}
   .grid.werkstatt>.mitte>.legende{max-height:3.6rem;overflow:auto;margin-top:.4rem}
 }
 details.befunde>summary{cursor:pointer;font-size:.82rem;font-weight:600;margin:.6rem 0 .3rem}
 .koerper details.gruppe{border-top:1px solid var(--border);margin-top:.4rem;padding-top:.3rem}
 .koerper details.gruppe>summary{cursor:pointer;font-size:.82rem;font-weight:600;color:var(--fg)}
 .stage .hinweis{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
        text-align:center;padding:2rem;color:var(--muted);font-size:.9rem}
 details.daten{margin:-.35rem 0 .8rem}
 details.daten>summary{cursor:pointer;color:var(--accent);font-size:.82rem}
 details.daten>p{margin:.25rem 0 0}
 .bild-sichern{margin:.4rem 0 0;font-size:.78rem;color:var(--muted)}
 .bild-sichern button{font-size:.8rem;padding:.25rem .7rem}
 .legende{display:flex;gap:1.1rem;flex-wrap:wrap;margin:.6rem 0 0;font-size:.78rem;color:var(--muted)}
 .legende i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:.35rem}
 #legende-eintraege{display:contents}
 .legende i+i{margin-left:-.2rem}
 .kpi{margin-bottom:.9rem;position:relative}
 /* U4.2 (17.11.2026): Leiste unter dem 3D — dieselben Karten wie die Tafel
    (eine Funktion kpi()), nur kleiner. Eine offene Erklärung nimmt die ganze
    Breite der Leiste, statt in einer schmalen Spalte zu stehen. */
 /* Gründer 17.11.2026 (Sichtprüfung): responsiv und kompakter. Die Karten
    brechen nach der Breite um (auto-fit); bei 1280 px passen alle sechs in
    eine Reihe, schmaler werden es drei oder zwei. */
 .leiste{display:grid;grid-template-columns:repeat(auto-fit,minmax(5.6rem,1fr));gap:.35rem .6rem;
        margin:.5rem 0 0;padding:.45rem .6rem;border:1px solid var(--border);border-radius:8px;background:var(--bg-alt)}
 .leiste .kpi{margin:0}
 .leiste .kpi .z{font-size:.98rem}
 .leiste .kpi .l,.leiste .kpi .s{font-size:.68rem;line-height:1.25}
 .leiste .kpi.mit-erk{padding-right:1.2rem}
 .leiste .kpi details.erk.kurz>summary{width:1.05rem;height:1.05rem;line-height:.95rem;font-size:.7rem}
 .leiste .kpi:has(details[open]){grid-column:1/-1}
 .leiste a{color:var(--accent)}
 /* U5.9 (16.11.2026): ein Weg zu den Erklärungen — ein kleines „?“ an der
    Kennzahl, oben der Schalter für alle. Vorher stand unter jeder Kennzahl
    die ausgeschriebene Frage, sechsmal. */
 .kpi.mit-erk{padding-right:1.7rem}
 .kpi details.erk.kurz{margin-top:0}
 .kpi details.erk.kurz>summary{position:absolute;top:0;right:0;width:1.3rem;height:1.3rem;
        border:1px solid var(--rand-bedien);border-radius:50%;text-align:center;line-height:1.2rem;
        background:var(--bg);font-weight:600}
 .kpi details.erk.kurz>summary::before,.kpi details.erk.kurz[open]>summary::before{content:none}
 .kpi details.erk.kurz[open]>summary{border-color:var(--accent)}
 .kpi .z{font-size:1.5rem;font-weight:600;line-height:1.1;font-variant-numeric:tabular-nums;font-family:var(--font-mono)}
 .kpi .l{color:var(--muted);font-size:.78rem}
 .kpi .s{color:var(--muted);font-size:.75rem;margin-top:.15rem}
 .kpi details.erk{margin-top:.35rem}
 .kpi details.erk>summary{font-size:.72rem;color:var(--accent);cursor:pointer;list-style:none;
        display:inline-block}
 .kpi details.erk>summary::-webkit-details-marker{display:none}
 .kpi details.erk>summary::before{content:"? "}
 .kpi details.erk[open]>summary::before{content:"× "}
 .kpi details.erk .txt{font-size:.74rem;line-height:1.45;color:var(--muted);background:var(--bg);
        border:1px solid var(--border);border-radius:6px;padding:.5rem .6rem;margin-top:.35rem}
 .kpi details.erk .txt p{margin:0 0 .45rem} .kpi details.erk .txt p:last-child{margin:0}
 .kpi details.erk .txt b{display:block;color:var(--fg);font-weight:600;font-size:.68rem;
        text-transform:uppercase;letter-spacing:.04em}
 button.mini{font-size:.68rem;padding:.1rem .4rem;margin-left:.3rem;text-transform:none;
        letter-spacing:0;color:var(--accent)}
 .ampel{display:inline-block;padding:.15rem .5rem;border-radius:99px;font-size:.72rem;
        text-transform:uppercase;letter-spacing:.04em;font-weight:600}
 .a-gruen{background:color-mix(in oklch, var(--status-gut) 15%, var(--bg));color:var(--status-gut)} .a-gelb{background:color-mix(in oklch, var(--status-offen) 6%, var(--bg));color:var(--status-offen)}
 .a-rot{background:color-mix(in oklch, var(--status-fehlt) 12%, var(--bg));color:var(--status-fehlt)}
 .befund{font-size:.8rem;margin:.4rem 0 0;padding-left:.7rem;border-left:2px solid var(--border);color:var(--muted)}
 .befund.rot{border-left-color:var(--status-fehlt);color:var(--status-fehlt)} .befund.gelb{border-left-color:var(--status-offen);color:var(--status-offen)}
 /* U5.1: Grund der Ampel direkt darunter; Kennzahl mit eigenem Befund in dessen Farbe, mit Wort. */
 .ampel-traegt{margin:.2rem 0 .4rem;font-size:.8rem;color:var(--muted)}
 .ampel-grund{margin:.35rem 0 .8rem;font-size:.84rem} .ampel-grund a{color:inherit;white-space:nowrap}
 .kpi.kb-rot .z,.kpi.kb-rot .marke{color:var(--status-fehlt)} .kpi.kb-gelb .z,.kpi.kb-gelb .marke{color:var(--status-offen)}
 .koerper{border:1px solid var(--border);border-radius:6px;padding:.6rem .7rem;margin:.6rem 0 0;background:var(--bg)}
 .koerper .kopf{display:flex;justify-content:space-between;align-items:center;font-size:.85rem;font-weight:600}
 button{font:inherit;font-size:.82rem;padding:.3rem .6rem;border:1px solid var(--rand-bedien);border-radius:5px;
        background:var(--bg);color:inherit;cursor:pointer}
 button:hover{background:var(--accent-tint)} button.an{border-color:var(--accent);font-weight:600} button.weg{border-color:color-mix(in oklch, var(--status-fehlt) 35%, var(--bg));color:var(--status-fehlt)}
 .knopfreihe{display:flex;gap:.4rem;flex-wrap:wrap;margin-top:.8rem}
 code{font:.8rem ui-monospace,Menlo,monospace;background:var(--bg-alt);padding:.08rem .3rem;border-radius:3px}
 table{border-collapse:collapse;width:100%;font-size:.85rem;margin-top:1.4rem}
 th,td{text-align:right;padding:.35rem .5rem;border-bottom:1px solid var(--border);
       font-variant-numeric:tabular-nums}
 th:first-child,td:first-child{text-align:left}
 th{color:var(--muted);font-size:.72rem;text-transform:uppercase;letter-spacing:.03em}
 tr.aktiv{background:color-mix(in oklch, var(--status-gut) 15%, var(--bg))}
 .fuss{margin-top:1.8rem;color:var(--muted);font-size:.8rem;border-top:1px solid var(--border);padding-top:.8rem}
 .raster{font-size:.75rem;margin:.5rem 0 0;color:var(--muted)}
 .raster.unrund{color:var(--status-offen)} .raster button{font-size:.7rem;padding:.1rem .35rem;margin-left:.3rem}
 .pl{font-size:.65rem;text-transform:uppercase;letter-spacing:.04em;color:var(--status-offen);
      background:color-mix(in oklch, var(--status-offen) 6%, var(--bg));padding:.05rem .3rem;border-radius:3px}
 td.pl-t{color:var(--status-offen)}
 table.rr{width:auto;min-width:520px;margin:.5rem 0 1rem}
 table.rr td,table.rr th{text-align:left;padding:.25rem .8rem .25rem 0;font-size:.8rem}
 .vorschau{font-size:.7rem;text-transform:uppercase;letter-spacing:.05em;color:var(--status-offen);
       background:color-mix(in oklch, var(--status-offen) 6%, var(--bg));padding:.1rem .4rem;border-radius:3px;margin-left:.4rem}
 /* Wirtschaftlichkeit und Annahmen */
 .wgrid{display:grid;gap:1rem;grid-template-columns:minmax(20rem,1fr) minmax(22rem,1.3fr);
       margin-top:1rem}
 @media (max-width:900px){.wgrid{grid-template-columns:1fr}}
 /* Gründer 17.11.2026: responsiv. Unter 1000 px stehen Steuerung, Bild und
    Kennzahlen untereinander, statt die Mitte auf einen Streifen zu drücken
    (bei 800 px blieben der Leiste 174 px, sechs Reihen). */
 @media (max-width:1000px){.grid{grid-template-columns:1fr}}
 .antwort{margin:.4rem 0 .6rem}
 .antwort .gross{font-size:2rem;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
 table.wtab{width:100%;border-collapse:collapse;margin:.4rem 0 0}
 table.wtab td{padding:.28rem .5rem .28rem 0;border-bottom:1px solid var(--border);
       font-size:.82rem;vertical-align:top}
 .wgrid>*{min-width:0}
 table.wtab td{text-align:left}
 table.wtab td.z{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
 table.wtab td.t{min-width:8rem}
 table.wtab td.h{text-align:right;white-space:nowrap}
 table.wtab tr.kopf td{border-bottom:0;padding-bottom:0}
 table.wtab tr.quelle td{padding-top:.1rem;font-size:.76rem}
 table.wtab td.u{overflow-wrap:break-word}
 .woher,.warum,.ersatz{display:block} .warum{margin-top:.1rem;font-style:italic}
 .ersatz{margin-top:.1rem;opacity:.8}
 .balken{height:.4rem;background:var(--border);border-radius:.3rem;overflow:hidden;margin:.3rem 0}
 .balken>i{display:block;height:100%;background:var(--status-gut)}
 .gut{color:var(--status-gut)} .offen{color:var(--status-offen)} .schlecht{color:var(--status-fehlt)}
 .hk{white-space:nowrap;font-weight:600}
 .hk i{font-style:normal;margin-right:.25em}
 /* Leitstand Schritt 2 (12.12.2026): Ausnutzungsbalken. Die Grenze steht immer
    bei 83 % der Spur (20 % Luft darüber sichtbar), als 2-px-Strich in fg, der
    3 px über und unter die Spur ragt. Ab 120 % endet die Füllung am Spurende;
    den echten Wert trägt die Zahl. Die Füllung hat die Statusfarbe der Zeile,
    nie ohne das Wort daneben. */
 .aus{display:flex;align-items:center;gap:.4rem;margin:.3rem 0 .1rem}
 .aus .spur{position:relative;flex:1;height:.4rem;background:var(--border);border-radius:.2rem}
 .aus .fuell{position:absolute;left:0;top:0;bottom:0;border-radius:.2rem}
 .aus .grenze{position:absolute;left:83%;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:var(--fg)}
 .aus .wort{font-size:.68rem;font-weight:600}
 .aus.gut .fuell{background:var(--status-gut)} .aus.offen .fuell{background:var(--status-offen)}
 .aus.fehlt .fuell{background:var(--status-fehlt)} .aus.fehlt .wort{color:var(--status-fehlt)}
 .kpi .zr{display:flex;align-items:baseline;gap:.3em}
 .kpi .zr .hz{color:var(--muted);font-size:.85em}
 .traegt{font-size:.62rem;text-transform:uppercase;letter-spacing:.04em;color:var(--status-fehlt);
       border:1px solid currentColor;border-radius:.7rem;padding:0 .3rem;margin-left:.25rem}
 /* Leitstand Schritt 1 (11.12.2026): Kopfzeile mit Schalter, Prüfkette. Nur
    Tokens aus stil.py (HELL/DUNKEL), keine eigenen Farbwerte (Block 115). */
 button.thema{font-size:.78rem;padding:.2rem .7rem;border-radius:var(--radius-pill);margin-left:auto;flex:none}
 .pruefkette{position:sticky;top:0;z-index:5;background:var(--bg);margin:0 -1.5rem .8rem;
        padding:.45rem 1.5rem;border-bottom:1px solid var(--border);display:flex;align-items:center;gap:.6rem}
 .pruefkette ol{overflow-x:auto;min-width:0}
 .pruefkette ol{list-style:none;display:flex;gap:.3rem;margin:0;padding:0;white-space:nowrap}
 .pruefkette a{display:inline-block;padding:.2rem .65rem;border:1px solid var(--border);
        border-radius:var(--radius-pill);color:var(--fg);text-decoration:none;font-size:.8rem}
 .pruefkette a[href]:hover{background:var(--accent-tint)}
 .pruefkette a .nr{font-family:var(--font-mono);color:var(--muted);font-variant-numeric:tabular-nums}
 .pruefkette a[aria-current="step"]{border-color:var(--accent);color:var(--accent);font-weight:600}
 .pruefkette a[aria-current="step"] .nr{color:var(--accent)}
 .pruefkette a.leer{color:var(--muted);border-style:dashed}
 :root{--kette-h:2.6rem}
 /* Leitstand Telefon (Postfach 11.12.2026, Anlass Screenshot des Gründers):
    Karte zuerst, die Kennzahlen im Blatt darunter, nichts breiter als der
    Schirm. Kopf, Kette und Werkstatt bleiben oben; Ort, Recht und alles nach
    der Werkstatt rücken dahinter. Breite Tabellen scrollen in sich. */
 @media (max-width:700px){
   body{display:flex;flex-direction:column;padding-left:.75rem;padding-right:.75rem}
   body>.station,#werkstatt~*{order:1}
   .grid.werkstatt>.mitte{order:-1}
   .stage{height:62vh;min-height:18rem}
   .pruefkette{margin-left:-.75rem;margin-right:-.75rem;padding-left:.75rem;padding-right:.75rem}
   .pruefkette ol{flex:1 1 auto}
   table.rr,#vergleich,.wtab{display:block;overflow-x:auto;min-width:0;max-width:100%}
   .leiste{grid-template-columns:repeat(2,minmax(0,1fr))}
   h1{font-size:1.15rem}
 }
 .station{scroll-margin-top:3.2rem} #rechtsrahmen,#steuerung,#kennzahlen,#vergleich,#wirtschaft,
 #kennwerte-tafel,#annahmen,#stage,#leiste{scroll-margin-top:3.2rem}
__VERMERK_STIL__</style></head><body>__VERMERK_SEITE__
<h1>Kubatur-Studie — __KENNUNG__</h1>
__PRUEFKETTE__
<section class="station" id="st-ort" aria-label="01 Ort">
<!-- U5.6 (16.11.2026): Sichtbar bleiben Flurstück (Titel), Fläche und
     Rechtsrahmen; Zahl der Nachbargebäude und Datum in die Klappe. Der
     Kontext-Hash steht nur im Export (kubatur.json, kontext.sha256), wie bei
     der Auskunft (Chat 01, 16.11.2026). -->
<p class="u kopf">Grundstück <span data-zahl="__FLAECHE__">__FLAECHE__</span> m² ·
   Rechtsrahmen: <strong>__RECHTSFALL__</strong> · __RECHTSQUELLE__</p>
<details class="daten"><summary>Daten dieser Studie</summary>
  <p class="u"><span data-zahl="__NACHBARN__">__NACHBARN__</span> Nachbargebäude im Umkreis ·
     erzeugt am __DATUM__</p></details>
__WARNUNG__
</section>
<!-- Leitstand Schritt 2: 02 Recht steht auf der Seite an zweiter Stelle, wie
     in der Kette; vorher ganz unten, nach 06 (Sichtprüfung 1c34074). -->
<section class="station fuss" aria-label="02 Recht"><div id="rechtsrahmen"></div></section>
<div class="grid werkstatt" id="werkstatt">
  <div class="panel" id="steuerung"><h2>Variante &amp; Baukörper</h2></div>
  <div class="mitte">
    <div class="stage" id="stage"><div class="hinweis" id="hinweis">3D wird geladen …</div></div>
    <div class="leiste" id="leiste" aria-label="Kennzahlen dieser Variante"></div>
    <p class="legende"><span id="legende-eintraege"></span>
      <span>Maus: drehen · Rad: zoomen · Umschalt+Maus: verschieben</span>
      <span id="luftbild-quelle"></span>
    </p>
    __BILD_KNOPF__
  </div>
  <div class="panel" id="kennzahlen"><h2>Kennzahlen <span class="vorschau">Vorschau</span></h2></div>
</div>
<table id="vergleich"></table>
__WIRTSCHAFT_BLOCK__
<section class="station" id="st-voranfrage" aria-label="06 Voranfrage">
<p class="u" id="uebernahme"></p>
<div class="fuss">
  <p><strong>Diese Oberfläche rechnet nur eine Vorschau.</strong> Verbindlich ist
  <code>kennzahlen.py</code>. Nach dem Export:</p>
  <p><code>python3 kennzahlen.py kubatur.json --pruefe</code> — rechnet jede Variante neu und
  bricht ab, wenn Vorschau und Rechnung auseinandergehen.<br>
  <code>python3 config.py kubatur.json --variante A</code> — schreibt das
  Projekt-Config-Fragment (Bauhülle, Gebäudetyp, Erschließung) und prüft es gegen
  <code>config.schema.json</code> aus <code>stack-spec</code>.</p>
  <p>Erschließung wird gesetzt, nicht hergeleitet:
  <code>--erschliessung erschliessung.json</code> (oder GeoJSON in EPSG:25832).</p>
  </div>
</section>
<script src="__DECKGL__"></script>
<script>
const KONTEXT = __KONTEXT__;
const AMPEL_REGELN = __AMPEL_REGELN__;
const LAGE_THEMEN = __LAGE_THEMEN__;
const NETZ3D = __NETZ3D__;
const REGELN = __REGELN__;
const WIRTSCHAFT = __WIRTSCHAFT__;
const ZURUECK = __ZURUECK__;
const MODELL = __MODELL__;
const ANNAHMEN = __ANNAHMEN__;
const KONTEXT_SHA256 = "__SHA__";
const RECHT_DATEI = __RECHT_DATEI__;
const RASTER_MM = __RASTER_MM__;
// Konvergenz aus sitecontext.ausrichtung — Gitternord gegen geografisch Nord.
const KONVERGENZ = __KONVERGENZ__;
// R3 „Bild sichern“: Wortlaute des Vermerkbands (kurztexte, Chat 01 20.11.2026).
const BILD_VERMERK = __BILD_VERMERK__;
// Luftbild (Stufe 1, A3): 250-m-Kacheln vom eigenen Server, im Gitter (keine
// Drehung: Kacheln und Modell liegen beide in UTM). null ohne Server oder bei
// einem erfundenen Ort — siehe luftbild.py.
const LUFTBILD = __LUFTBILD__;
// Farben der 3D-Seite — aus stil.DREI_D, keine eigene Palette (U0.2, Block 115).
const FARBE = __DREI_D__;
// Leitstand: Grenze gestrichelt, Baufenster gepunktet (stil.DREI_D_MUSTER).
// Ohne die Erweiterung im Paket bleibt die Linie durchgezogen, nicht weg.
const MUSTER = __DREI_D_MUSTER__;
const muster = name => (deck.PathStyleExtension && MUSTER[name])
  ? {extensions: [new deck.PathStyleExtension({dash: true})], getDashArray: MUSTER[name], dashJustified: true}
  : {};
// Hinweis am Freitextfeld, wörtlich aus kurztexte.py (Rechtstexte D).
const KURZ_FREITEXT = __KURZ_FREITEXT__;
// Die drei Werte von bestand_umgang — aus kennzahlen.BESTAND_UMGANG, keine eigene Liste.
const BESTAND_UMGANG = __BESTAND_UMGANG__;
// Stellungen des Schalters (U3) — aus kennzahlen.STELLUNG, keine eigene Liste.
const STELLUNG_DATEN = __STELLUNG__;
const AUFENTHALT_DACHRAUM_M = __AUFENTHALT_DACHRAUM_M__;
const SOLAR_ORTSRECHT = __SOLAR_ORTSRECHT__;
// Pflichtfelder von nutzer_gesetzt — aus sitecontext.herkunft, keine eigene Liste.
const PFLICHT_NUTZER_GESETZT = __PFLICHT_NUTZER_GESETZT__;
const BEGRUENDUNG_MIN = __BEGRUENDUNG_MIN__, BEGRUENDUNG_MAX = __BEGRUENDUNG_MAX__;
const ABSTAND_SATZ5_M = __ABSTAND_SATZ5_M__;
const ABSTAND_SATZ5_KLASSEN = __ABSTAND_SATZ5_KLASSEN__;
// >>> ZAHL-JS ANFANG (Blöcke 122 und 133 führen diesen Teil mit node aus)
// U5.8 (16.11.2026): eine Formatfunktion für alle Zahlen der Seite.
// Dezimalkomma; Tausender ab vier Stellen mit schmalem geschütztem
// Leerzeichen wie im Maßblatt (Leerzeichen), nicht mit Punkt — so ist jeder
// Punkt zwischen Ziffern auf der Seite ein Fehler, und Block 133 findet ihn.
// `n` Nachkommastellen; ohne `n` der Wert, wie er ist (Grenzwerte aus der
// Plan-Datei: 0,4 bleibt 0,4). Ausnahmen, die einen Punkt brauchen, gehen
// nicht hier durch: Eingabefelder (HTML verlangt ihn) und CSS-Breiten.
const zahl = (v, n) => {
  if (v === null || v === undefined || v === "" || !isFinite(+v)) return "—";
  const x = +v;
  let s = n === undefined ? String(x) : x.toFixed(n);
  if (/e/i.test(s)) s = x.toFixed(6).replace(/0+$/, "").replace(/\.$/, "");
  if (/^-0(\.0*)?$/.test(s)) s = s.slice(1);
  let [g, d] = s.split(".");
  const minus = g.startsWith("-");
  if (minus) g = g.slice(1);
  if (g.length >= 4) g = g.replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f");
  return (minus ? "-" : "") + g + (d ? "," + d : "");
};
// <<< ZAHL-JS ENDE
function abstandsflaecheSatz5(a, hoeheOkff, geschosseMax) {
  if (!a) return {gilt:false, angegeben:false};
  let fehlt = a.herkunft === "nutzer_gesetzt"
    ? PFLICHT_NUTZER_GESETZT.filter(f => !String(a[f] || "").trim()) : ["herkunft nutzer_gesetzt"];
  let grund = null;
  if (fehlt.length) grund = "Annahme unvollständig (" + fehlt.join(", ") + ")";
  else if (ABSTAND_SATZ5_KLASSEN.indexOf(a.wert) < 0 || a.wohngebaeude !== true)
    grund = "Satz 5 gilt nur für Wohngebäude der Gebäudeklassen 1 und 2";
  else {
    // Beide Grenzen nennen, wenn beide reissen (wie recht.abstandsflaeche_satz5).
    const gruende = [];
    if (geschosseMax > 3) gruende.push(`${geschosseMax} Geschosse — Satz 5 erlaubt höchstens drei oberirdische`);
    if (hoeheOkff > 7.0 + 1e-9) gruende.push(`OKFF ${zahl(hoeheOkff,2)} m über Gelände — Gebäudeklasse 1 oder 2 ist über 7 m nicht möglich (§ 2 Abs. 3 BauO NRW)`);
    grund = gruende.join("; ") || null;
  }
  if (grund) return {gilt:false, angegeben:true, grund};
  return {gilt:true, angegeben:true, tiefe_m:ABSTAND_SATZ5_M,
          text:`Ihre Annahme: Wohngebäude ${a.wert} (${a.urheber}, ${a.datum}: ${a.begruendung}) — § 6 Abs. 5 Satz 5 BauO NRW, 3 m genügen. Nicht für Bauvoranfrage, Nachweis, Bank, Gutachter und Zertifizierung.`};
}
const ERSCHLIESSUNG = __ERSCHLIESSUNG__;
let VARIANTEN = __STUDIE__.varianten;
// >>> STELLUNG-JS ANFANG (Block 116 führt diesen Teil mit node aus)
// Die Stellung aus der Laufseite (#erweitern, #neubau) gibt Varianten ohne
// Wahl ihren Standard; eine schon gewählte Variante bleibt, wie sie ist (U3).
// Ohne Stellung gilt Neubau (Gründer 19.12.2026: „Bestand halten“ ist keine
// Stellung mehr, das gehört ins Energieberater-Werkzeug).
(function () {
  const h = STELLUNG_DATEN.stellung[location.hash.slice(1)] ? location.hash.slice(1) : "neubau";
  VARIANTEN.forEach(v => { if (!v.bestand_umgang) v.bestand_umgang = STELLUNG_DATEN.stellung[h][0]; });
})();
function stellungVon(w) {
  return Object.keys(STELLUNG_DATEN.stellung).find(s => STELLUNG_DATEN.stellung[s].includes(w)) || null;
}
function setzeUmgang(w) {
  const v = VARIANTEN[aktiv], name = STELLUNG_DATEN.name;
  if (v.bestand_umgang && v.bestand_umgang !== w
      && !confirm(`Variante ${v.name} ist als „${name[v.bestand_umgang]}“ gewählt. Auf „${name[w]}“ umstellen?`))
    return;
  v.bestand_umgang = w;
  history.replaceState(null, "", "#" + stellungVon(w));
  alles();
}
// Neubau? Die Wahl steht im Ergebnis unter kennzahlen.bestand (rechneVariante).
// Erste Fassung las ergebnis.bestand — das gibt es nicht, und der Bestand blieb
// massiv; gefunden in der Sichtprüfung 15.11.2026, nicht vom Quelltext-Test.
function istErsatz(ergebnis) {
  const b = (ergebnis && ergebnis.kennzahlen && ergebnis.kennzahlen.bestand) || {};
  return STELLUNG_DATEN.stellung.neubau.includes(b.umgang);
}
// <<< STELLUNG-JS ENDE
let aktiv = 0;
let naechsteId = 2;

/* ------------------------------------------------------------------ *
 * Geometrie und Kennzahlen — Spiegel von kennzahlen.py.
 * Bewusst redundant: die Oberflaeche muss beim Schieben rechnen koennen.
 * Die Redundanz wird nicht behauptet, sondern geprueft — kennzahlen.py
 * --pruefe stellt jede exportierte Vorschau gegen die Python-Rechnung.
 * ------------------------------------------------------------------ */
const flaeche = ring => {
  let s = 0;
  for (let i = 0; i < ring.length; i++) {
    const [x1, y1] = ring[i], [x2, y2] = ring[(i + 1) % ring.length];
    s += x1 * y2 - x2 * y1;
  }
  return Math.abs(s) / 2;
};
const rechteck = (mitte, breite, tiefe, drehung) => {
  const [cx, cy] = mitte, a = drehung * Math.PI / 180;
  const c = Math.cos(a), s = Math.sin(a);
  return [[-breite/2,-tiefe/2],[breite/2,-tiefe/2],[breite/2,tiefe/2],[-breite/2,tiefe/2]]
    .map(([dx,dy]) => [cx + dx*c - dy*s, cy + dx*s + dy*c]);
};
const punktInPolygon = ([x,y], ring) => {
  let drin = false;
  for (let i = 0; i < ring.length; i++) {
    const [x1,y1] = ring[i], [x2,y2] = ring[(i+1) % ring.length];
    if ((y1 > y) !== (y2 > y) && x < x1 + (y - y1) / (y2 - y1) * (x2 - x1)) drin = !drin;
  }
  return drin;
};
const abstandPunktSegment = (p, a, b) => {
  const dx = b[0]-a[0], dy = b[1]-a[1], l2 = dx*dx + dy*dy;
  if (l2 === 0) return Math.hypot(p[0]-a[0], p[1]-a[1]);
  const t = Math.max(0, Math.min(1, ((p[0]-a[0])*dx + (p[1]-a[1])*dy) / l2));
  return Math.hypot(p[0]-(a[0]+t*dx), p[1]-(a[1]+t*dy));
};
const abstandZuGrenze = (ring, grenze) => {
  let min = Infinity;
  for (const p of ring)
    for (let j = 0; j < grenze.length; j++)
      min = Math.min(min, abstandPunktSegment(p, grenze[j], grenze[(j+1) % grenze.length]));
  return min;
};
// Gespiegelt aus kennzahlen.rechtecke_ueberlappen (Review 30.11.2026, Fund 5):
// Trennachsentest je Dreieck aus dem Ohrenschnitt, nicht über den ganzen,
// womöglich nicht konvexen Ring. Block 186 hält beide gegen eine Rasterzählung.
const ueberlappen = (r1, r2) => {
  if (!r1 || !r2 || !r1.length || !r2.length) return false;
  const xs1 = r1.map(p => p[0]), ys1 = r1.map(p => p[1]), xs2 = r2.map(p => p[0]), ys2 = r2.map(p => p[1]);
  if (Math.max(...xs1) <= Math.min(...xs2) || Math.max(...xs2) <= Math.min(...xs1)
      || Math.max(...ys1) <= Math.min(...ys2) || Math.max(...ys2) <= Math.min(...ys1)) return false;
  const d1 = dreiecke(r1), d2 = dreiecke(r2);
  return d1.some(a => d2.some(b => satUeberlappen(a, b)));
};
const satUeberlappen = (r1, r2) => {
  for (const poly of [r1, r2])
    for (let i = 0; i < poly.length; i++) {
      const [x1,y1] = poly[i], [x2,y2] = poly[(i+1) % poly.length];
      let ax = -(y2-y1), ay = x2-x1;
      const l = Math.hypot(ax, ay); if (!l) continue;
      ax /= l; ay /= l;
      const p1 = r1.map(p => p[0]*ax + p[1]*ay), p2 = r2.map(p => p[0]*ax + p[1]*ay);
      if (Math.max(...p1) <= Math.min(...p2) + 1e-9 || Math.max(...p2) <= Math.min(...p1) + 1e-9)
        return false;
    }
  return true;
};
const kreuz2 = (o, a, b) => (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0]);
const dreiecke = ring => {
  let pkt = ring.map(p => [+p[0], +p[1]]);
  if (pkt.length > 1 && pkt[0][0] === pkt[pkt.length-1][0] && pkt[0][1] === pkt[pkt.length-1][1]) pkt.pop();
  const sauber = [];
  for (const p of pkt)
    if (!sauber.length || Math.hypot(p[0]-sauber[sauber.length-1][0], p[1]-sauber[sauber.length-1][1]) > 1e-9) sauber.push(p);
  pkt = sauber;
  const n = (i, m) => ((i % m) + m) % m;
  let i = 0;
  while (pkt.length > 3 && i < pkt.length) {
    if (Math.abs(kreuz2(pkt[n(i-1, pkt.length)], pkt[i], pkt[n(i+1, pkt.length)])) < 1e-12) { pkt.splice(i, 1); i = 0; }
    else i++;
  }
  if (pkt.length < 3) return [];
  let fl = 0;
  for (let k = 0; k < pkt.length; k++) fl += kreuz2([0,0], pkt[k], pkt[n(k+1, pkt.length)]);
  if (fl < 0) pkt.reverse();
  if (pkt.every((_, k) => kreuz2(pkt[n(k-1, pkt.length)], pkt[k], pkt[n(k+1, pkt.length)]) > 0)) return [pkt];
  const raus = [], rest = pkt.slice();
  while (rest.length > 3) {
    let ohr = -1;
    for (let k = 0; k < rest.length; k++) {
      const a = rest[n(k-1, rest.length)], b = rest[k], c = rest[n(k+1, rest.length)];
      if (kreuz2(a, b, c) <= 1e-12) continue;
      if (rest.some(q => q !== a && q !== b && q !== c
          && kreuz2(a, b, q) >= 0 && kreuz2(b, c, q) >= 0 && kreuz2(c, a, q) >= 0)) continue;
      ohr = k; raus.push([a, b, c]); break;
    }
    if (ohr < 0) { raus.push(rest); return raus; }
    rest.splice(ohr, 1);
  }
  raus.push(rest);
  return raus;
};
const segmenteSchneiden = (a1,a2,b1,b2) => {
  const rich = (p,q,r) => { const w=(q[1]-p[1])*(r[0]-q[0])-(q[0]-p[0])*(r[1]-q[1]);
    return Math.abs(w)<1e-12 ? 0 : (w>0?1:2); };
  const o1=rich(a1,a2,b1), o2=rich(a1,a2,b2), o3=rich(b1,b2,a1), o4=rich(b1,b2,a2);
  return o1!==o2 && o3!==o4;
};
const polygonInPolygon = (innen, aussen) => {
  if (!innen.every(p => punktInPolygon(p, aussen))) return false;
  for (let i=0;i<innen.length;i++)
    for (let j=0;j<aussen.length;j++)
      if (segmenteSchneiden(innen[i], innen[(i+1)%innen.length], aussen[j], aussen[(j+1)%aussen.length]))
        return false;
  return true;
};
const grundrissRing = k => {
  if (k.grundriss) { const r = k.grundriss.map(p => [p[0], p[1]]);
    if (r[0][0]===r[r.length-1][0] && r[0][1]===r[r.length-1][1]) r.pop(); return r; }
  return rechteck(k.mitte, +k.breite, +k.tiefe, +k.drehung_grad || 0);
};
const unionFlaeche = (polygone, schritt=0.05) => {
  if (!polygone.length) return 0;
  const xs = polygone.flat().map(p => p[0]);
  let x = Math.min(...xs) + schritt/2, xmax = Math.max(...xs), gesamt = 0;
  while (x < xmax) {
    const abschnitte = [];
    for (const poly of polygone) {
      const treffer = [];
      for (let i=0;i<poly.length;i++) {
        const [ax,ay]=poly[i], [bx,by]=poly[(i+1)%poly.length];
        if ((ax<=x && x<bx) || (bx<=x && x<ax)) treffer.push(ay + (x-ax)/(bx-ax)*(by-ay));
      }
      treffer.sort((a,b)=>a-b);
      for (let i=0;i+1<treffer.length;i+=2) abschnitte.push([treffer[i], treffer[i+1]]);
    }
    abschnitte.sort((a,b)=>a[0]-b[0]);
    let start=null, ende=null;
    for (const [a,b] of abschnitte) {
      if (ende === null || a > ende) { if (ende !== null) gesamt += (ende-start)*schritt; start=a; ende=b; }
      else ende = Math.max(ende, b);
    }
    if (ende !== null) gesamt += (ende-start)*schritt;
    x += schritt;
  }
  return gesamt;
};
const rasterpruefung = (k, rasterMm) => {
  if (k.grundriss || !rasterMm) return {geprueft:false};
  const rm = rasterMm/1000, rest = m => { const r = Math.round(((+m % rm) + rm) % rm * 1000);
    return r ? Math.min(r, Math.round(rasterMm - r)) : 0; };
  return {geprueft:true, raster_mm:rasterMm, rest_breite_mm:rest(k.breite), rest_tiefe_mm:rest(k.tiefe),
          rest_geschosshoehe_mm:rest(k.geschosshoehe_m ?? 3.0)};
};
// >>> AFTEXT-JS ANFANG
// Woraus die Tiefe einer Abstandsfläche besteht (#200; Gegenstück
// kennzahlen.af_tiefe_text, Block 122 hält beide gleich).
const afTiefeText = (f, faktor) => {
  const z = x => zahl(x, 2);
  const h = +f.h_m, dach = +(f.dachzuschlag_m || 0), hang = +(f.gelaende_zuschlag_m || 0);
  const teile = [`${z(h - dach - hang)} m Wandhöhe`];
  if (hang > 0) teile.push(`${z(hang)} m Zuschlag am Hang nach § 6 Abs. 4 Sätze 4 und 5`);
  if (dach > 0) teile.push(`${z(dach)} m Zuschlag für das Dach nach § 6 Abs. 4 Satz 7`);
  const fTxt = zahl(faktor);
  if (+f.tiefe_m > faktor * h + 0.005)
    return `Tiefe ${z(+f.tiefe_m)} m Mindesttiefe; ${fTxt} × H = ${z(faktor * h)} m; H = ` + teile.join(" + ");
  return `Tiefe ${z(+f.tiefe_m)} m = ${fTxt} × H; H = ` + teile.join(" + ");
};
// <<< AFTEXT-JS ENDE
const abstandsflaechen = (ring, hoehe, faktor, mindest, andere, wandH) => {
  const raus = [];
  for (let i=0;i<ring.length;i++) {
    const h = wandH ? wandH[i].h_m : hoehe, tiefe = Math.max(faktor*h, mindest);
    const a=ring[i], b=ring[(i+1)%ring.length];
    const dx=b[0]-a[0], dy=b[1]-a[1], l=Math.hypot(dx,dy);
    if (l<1e-9) continue;
    const nx=dy/l, ny=-dx/l;
    const pruef = [(a[0]+b[0])/2 + nx*0.02, (a[1]+b[1])/2 + ny*0.02];
    if (andere && andere.some(o => punktInPolygon(pruef, o))) continue;
    raus.push({wand:i+1, laenge_m:l, tiefe_m:tiefe, h_m:h,
      rolle:wandH ? wandH[i].rolle : undefined, dachzuschlag_m:wandH ? wandH[i].dachzuschlag_m : undefined,
      gelaende_zuschlag_m:wandH ? wandH[i].gelaende_zuschlag_m : undefined,
      polygon:[[a[0],a[1]],[b[0],b[1]],[b[0]+nx*tiefe,b[1]+ny*tiefe],[a[0]+nx*tiefe,a[1]+ny*tiefe]]});
  }
  return raus;
};
// Hoehenbezug je Koerper (#132), wie kennzahlen.hoehenbezug: hoechster
// Gelaendepunkt an den Ecken; je Wand der Zuschlag nach § 6 Abs. 4 Saetze 4/5.
const hoehenbezugJS = ring => {
  const punkte = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  if (!punkte.length) {
    const z = KONTEXT.bezugspunkt.gelaende_m_nhn;
    return {basis_m_nhn:z, ecken_m_nhn:ring.map(() => z), mittel_m_nhn:z};
  }
  const ecken = ring.map(p => gelaendeHoehe(p));
  return {basis_m_nhn:Math.max(...ecken), ecken_m_nhn:ecken,
          mittel_m_nhn:ecken.reduce((s, z) => s + z, 0) / ecken.length};
};
const wandGelaendeZuschlag = (hb, i) =>
  hb.basis_m_nhn - (hb.ecken_m_nhn[i] + hb.ecken_m_nhn[(i + 1) % hb.ecken_m_nhn.length]) / 2;
const gelaendeHoehe = punkt => {
  const punkte = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  if (!punkte.length) return KONTEXT.bezugspunkt.gelaende_m_nhn;
  let best = punkte[0], bestD = Infinity;
  for (const p of punkte) {
    const d = (p.x - punkt[0])**2 + (p.y - punkt[1])**2;
    if (d < bestD) { bestD = d; best = p; }
  }
  return best.z;
};

function gebaeudeklasseJS(hoeheOkff, neMax) {
  const klein = neMax != null && neMax <= 400;
  const bezug = `abgeleitet — OKFF höchstes Geschoss ${zahl(hoeheOkff,2)} m über Gelände, § 2 Abs. 3 BauO NRW`;
  if (hoeheOkff <= 7)
    return {klasse:"GK3", herkunft:bezug,
      besser:"GK1 (freistehend) oder GK2, wenn höchstens zwei Nutzungseinheiten mit zusammen nicht mehr als 400 m²"};
  if (hoeheOkff <= 13)
    return {klasse: klein ? "GK4" : "GK5", herkunft: bezug + (klein ? " · Nutzungseinheit ≤ 400 m² angegeben" : ""),
      besser: klein ? null : "GK4, wenn jede Nutzungseinheit nicht mehr als 400 m² hat (nutzungseinheit_max_m2 in der Studie setzen)"};
  return {klasse:"GK5", herkunft:`abgeleitet — OKFF höchstes Geschoss ${zahl(hoeheOkff,2)} m über Gelände (> 13 m), § 2 Abs. 3 BauO NRW`, besser:null};
}

// >>> DACH-JS ANFANG (pruefe_alles.py schneidet hier aus — Marker nicht entfernen)
// --- Dach ----------------------------------------------------------------
// Gespiegelt aus dach.py. Zwei Implementierungen derselben Rechnung sind eine
// Schuld (vierte Konfigurator-Auflage); sie wird hier getragen, weil die
// Vorschau ohne Python auskommen muss — und mit `pruefe_dach.js` gegen das
// Python-Modul gekreuzt, Fall fuer Fall. Wer hier etwas aendert, aendert es
// in dach.py mit, sonst faellt die Kreuzpruefung.
const DACH_FORMEN = ["flach", "pult", "sattel", "walm"];
const DACH_RICHTUNGEN = ["laengs", "quer"];
const DACH_NEIGUNG_MAX = 60;

function dachAzimut(dx, dy) {
  return ((Math.atan2(dx, dy) * 180 / Math.PI) % 360 + 360) % 360;
}

// Vom geografischen Nord wie dach._achsen: das Gitter dreht um KONVERGENZ.
function dachAchsen(drehung) {
  const r = drehung * Math.PI / 180;
  const breiteAz = (dachAzimut(Math.cos(r), Math.sin(r)) + KONVERGENZ + 360) % 360;
  return [breiteAz, (breiteAz + 90) % 360];
}

// Wie dach._herkunft (DR-0020 Nachtrag IV, Konkretisierung III Ziff. 4):
// Code-Vorschlag platzhalter, Nutzerangabe nur mit Begruendung nutzer_gesetzt.
function dachHerkunft(dach) {
  if (!dach || dach.neigung_vorschlag) return "platzhalter";
  if (String(dach.begruendung || "").length > BEGRUENDUNG_MAX)
    throw new Error("Begruendung laenger als " + BEGRUENDUNG_MAX + " Zeichen");
  // Mindestlaenge ohne Leerraum aus sitecontext.herkunft (eingesetzt).
  if (String(dach.begruendung || "").replace(/\s+/g, "").length < BEGRUENDUNG_MIN) return "platzhalter";
  // PFLICHT_NUTZER_GESETZT kommt aus sitecontext.herkunft (eingesetzt), keine eigene Liste.
  const fehlt = PFLICHT_NUTZER_GESETZT.filter(f => !String(dach[f] || "").trim());
  if (fehlt.length) throw new Error("Dachangabe mit Begruendung, aber ohne " + fehlt.join(", "));
  return "nutzer_gesetzt";
}

function dachPruefe(dach) {
  if (!dach) return {form:"flach", neigung_grad:0, firstrichtung:"laengs",
                     ueberstand_m:0, herkunft:"platzhalter"};
  const form = String(dach.form || "flach").toLowerCase();
  if (DACH_FORMEN.indexOf(form) < 0) throw new Error("Dachform nicht gefuehrt: " + form);
  const neigung = +dach.neigung_grad || 0;
  if (form === "flach" && neigung) throw new Error("Ein Flachdach hat keine Neigung.");
  if (form !== "flach" && !(neigung > 0 && neigung <= DACH_NEIGUNG_MAX))
    throw new Error("Dachneigung ausserhalb");
  const richtung = String(dach.firstrichtung || "laengs").toLowerCase();
  if (DACH_RICHTUNGEN.indexOf(richtung) < 0) throw new Error("Firstrichtung nicht gefuehrt");
  const ueberstand = +dach.ueberstand_m || 0;
  if (ueberstand < 0) throw new Error("Ueberstand nicht negativ");
  return {form, neigung_grad:neigung, firstrichtung:richtung,
          ueberstand_m:ueberstand, herkunft:dachHerkunft(dach)};
}

function dachFlaechen(breite, tiefe, drehung, d) {
  const b = breite + 2 * d.ueberstand_m, t = tiefe + 2 * d.ueberstand_m;
  const alpha = d.neigung_grad * Math.PI / 180;
  const [breiteAz, tiefeAz] = dachAchsen(drehung);
  const r2 = x => Math.round(x * 100) / 100;
  if (d.form === "flach")
    return [{art:"flach", azimut_grad:null, neigung_grad:0,
             flaeche_m2:r2(b*t), projiziert_m2:r2(b*t)}];
  const laengs = d.firstrichtung === "laengs";
  const fallAz = laengs ? tiefeAz : breiteAz;
  const spann = laengs ? t : b, laenge = laengs ? b : t;
  const streck = 1 / Math.cos(alpha);
  const r1 = x => Math.round(x * 10) / 10;
  if (d.form === "pult")
    return [{art:"pult", azimut_grad:r1(fallAz), neigung_grad:d.neigung_grad,
             flaeche_m2:r2(laenge*spann*streck), projiziert_m2:r2(laenge*spann)}];
  const halb = spann / 2;
  if (d.form === "sattel")
    return [0, 1].map(i => ({art:"sattel", azimut_grad:r1((fallAz + 180*i) % 360),
      neigung_grad:d.neigung_grad, flaeche_m2:r2(laenge*halb*streck),
      projiziert_m2:r2(laenge*halb)}));
  // Siehe dach.py: der First eines Walmdachs laeuft entlang der laengeren
  // Seite, sonst ueberlappen sich die vier Flaechen.
  let wLaenge = laenge, wSpann = spann, wFallAz = fallAz;
  if (wSpann > wLaenge) { const x = wLaenge; wLaenge = wSpann; wSpann = x;
                          wFallAz = (wFallAz + 90) % 360; }
  const wHalb = wSpann / 2;
  const firstLaenge = wLaenge - wSpann;
  const trapez = (firstLaenge + wLaenge) / 2 * wHalb * streck;
  const walm = wSpann / 2 * wHalb * streck;
  const raus = [0, 1].map(i => ({art:"walm-trapez", azimut_grad:r1((wFallAz + 180*i) % 360),
    neigung_grad:d.neigung_grad, flaeche_m2:r2(trapez),
    projiziert_m2:r2((firstLaenge + wLaenge) / 2 * wHalb)}));
  const querAz = (wFallAz + 90) % 360;
  for (const i of [0, 1])
    raus.push({art:"walm-dreieck", azimut_grad:r1((querAz + 180*i) % 360),
      neigung_grad:d.neigung_grad, flaeche_m2:r2(walm),
      projiziert_m2:r2(wSpann / 2 * wHalb)});
  return raus;
}

function dachHoehen(d, breite, tiefe, traufhoehe) {
  const r2 = x => Math.round(x * 100) / 100;
  if (d.form === "flach")
    return {traufhoehe_m:r2(traufhoehe), firsthoehe_m:r2(traufhoehe), dachaufbau_m:0};
  let spann = d.firstrichtung === "laengs" ? tiefe : breite;
  const laengsseite = d.firstrichtung === "laengs" ? breite : tiefe;
  // Beim Walm laeuft der First entlang der laengeren Seite (siehe
  // dachFlaechen). Bis zum 18.10.2026 stand die Firstrichtung hier aus der
  // Angabe, und dasselbe Haus um 90 Grad gedreht bekam eine um Meter
  // verschiedene Firsthoehe. Beide Fassungen rechneten einig dasselbe
  // Falsche — die Kreuzpruefung konnte es nicht sehen.
  if (d.form === "walm" && spann > laengsseite) spann = laengsseite;
  const anstieg = (d.form === "pult" ? spann : spann / 2)
    * Math.tan(d.neigung_grad * Math.PI / 180);
  return {traufhoehe_m:r2(traufhoehe), firsthoehe_m:r2(traufhoehe + anstieg),
          dachaufbau_m:r2(anstieg)};
}

// H je Wand nach § 6 Abs. 4 BauO NRW (siehe dach.wandhoehen). Bis zum
// 24.10.2026 ging nur die Traufhoehe ein — zugunsten des Entwurfs.
const DACHZUSCHLAG_VOLL_UEBER_GRAD = 70, DACHZUSCHLAG_DRITTEL_UEBER_GRAD = 45;
function dachWandhoehen(d, traufhoehe, dachaufbau, waende, rechteck) {
  const r2 = x => Math.round(x * 100) / 100;
  const a = +dachaufbau, n = d.neigung_grad;
  let dachAnteil = 0, dachGrund = "kein Zuschlag (Dach bis 45°)";
  if (n > DACHZUSCHLAG_VOLL_UEBER_GRAD) { dachAnteil = 1; dachGrund = "Satz 7 Nr. 1 Buchst. a (Dach über 70°, voll)"; }
  else if (n > DACHZUSCHLAG_DRITTEL_UEBER_GRAD) { dachAnteil = 1/3; dachGrund = "Satz 7 Nr. 2 Buchst. a (Dach über 45°, ein Drittel)"; }
  let giebelAnteil = 1/3, giebelGrund = "Satz 7 Nr. 2 Buchst. c (Giebelfläche, ein Drittel)";
  if (n > DACHZUSCHLAG_VOLL_UEBER_GRAD && d.form === "sattel") {
    giebelAnteil = 1; giebelGrund = "Satz 7 Nr. 1 Buchst. b (Giebel, beide Seiten über 70°, voll)"; }
  const rollen = {flach:[0, "Flachdach, kein Zuschlag"], traufe:[dachAnteil*a, dachGrund],
                  giebel:[giebelAnteil*a, giebelGrund],
                  hochseite:[a, "Satz 2 (Wand reicht bis zur Dachhaut)"]};
  const laengs = d.firstrichtung === "laengs";
  const folge = d.form === "flach" ? ["flach","flach","flach","flach"]
    : d.form === "walm" ? ["traufe","traufe","traufe","traufe"]
    : d.form === "sattel" ? (laengs ? ["traufe","giebel","traufe","giebel"] : ["giebel","traufe","giebel","traufe"])
    : (laengs ? ["traufe","giebel","hochseite","giebel"] : ["giebel","hochseite","giebel","traufe"]);
  const eintrag = (nr, rolle, zusatz) => {
    const [zuschlag, grund] = rollen[rolle];
    return {wand:nr, rolle, wandhoehe_m:r2(traufhoehe + (rolle === "hochseite" ? a : 0)),
            dachzuschlag_m:r2(rolle === "hochseite" ? 0 : zuschlag), h_m:r2(traufhoehe + zuschlag),
            grundlage:`§ 6 Abs. 4 ${grund} BauO NRW${zusatz}`};
  };
  if (rechteck && waende === 4) return folge.map((r, i) => eintrag(i + 1, r, ""));
  const streng = folge.reduce((m, r) => rollen[r][0] > rollen[m][0] ? r : m, folge[0]);
  return Array.from({length:waende}, (_, i) =>
    eintrag(i + 1, streng, "; freier Grundriss: strengster Wert an jeder Wand"));
}

function dachSumme(teile) {
  const r2 = x => Math.round(x * 100) / 100;
  return {brutto_geneigt_m2:r2(teile.reduce((s,f)=>s+f.flaeche_m2,0)),
          brutto_projiziert_m2:r2(teile.reduce((s,f)=>s+f.projiziert_m2,0)),
          teilflaechen:teile.length};
}

function dachSeite(ring, welche) {
  const w = ring.map(p => p[welche]);
  return Math.max(...w) - Math.min(...w);
}
// Die Eckpunkte der Dachflaechen in lokalen Metern mit Hoehe. Reine
// Darstellung: die Flaechenzahlen kommen aus dachFlaechen() und werden gegen
// dach.py gekreuzt (Pruefung 33); diese Punkte malen nur, was dort gerechnet
// wurde. Soll das Dach spaeter nach IFC, gehoert dieselbe Geometrie nach
// Python — dann mit eigener Kreuzpruefung.
function dachGeometrie(mitte, breite, tiefe, drehung, d, trauf, first) {
  if (d.form === "flach") return [];
  const ue = d.ueberstand_m;
  const r = drehung * Math.PI / 180, cos = Math.cos(r), sin = Math.sin(r);
  // u laeuft entlang der Breite, v entlang der Tiefe.
  const P = (du, dv, z) => [mitte[0] + du*cos - dv*sin, mitte[1] + du*sin + dv*cos, z];
  const laengs = d.firstrichtung === "laengs";
  // `a` laeuft entlang des Firsts, `q` quer dazu — damit laesst sich der
  // Laengs- und der Querfall in einer Form schreiben.
  const Q = (a, q, z) => laengs ? P(a, q, z) : P(q, a, z);
  const halbA = (laengs ? breite : tiefe) / 2 + ue;      // mit Ueberstand
  const halbQ = (laengs ? tiefe : breite) / 2;           // an der Wand
  const halbQu = halbQ + ue;                             // mit Ueberstand
  const tan = Math.tan(d.neigung_grad * Math.PI / 180);

  // Der Ueberstand hebt den First nicht und senkt die Traufe nicht: die
  // Dachebene ist durch Wandtraufe und First festgelegt, der Ueberstand
  // setzt sie nur fort — nach unten ueber die Traufe, nach oben ueber den
  // First hinaus. Wird die Hoehe stattdessen an der Ueberstandskante
  // angesetzt, ist die gezeichnete Flaeche kleiner als die gerechnete.
  const zPult = q => trauf + (q + halbQ) * tan;
  const zSattel = q => first - Math.abs(q) * tan;

  if (d.form === "pult")
    return [[Q(-halbA, -halbQu, zPult(-halbQu)), Q(halbA, -halbQu, zPult(-halbQu)),
             Q(halbA, halbQu, zPult(halbQu)), Q(-halbA, halbQu, zPult(halbQu))]];

  if (d.form === "sattel")
    return [0, 1].map(i => {
      const s = i ? 1 : -1;
      return [Q(-halbA, s*halbQu, zSattel(halbQu)), Q(halbA, s*halbQu, zSattel(halbQu)),
              Q(halbA, 0, first), Q(-halbA, 0, first)];
    });

  // Walm: der First laeuft entlang der laengeren Seite (siehe dachFlaechen).
  // Liegt die laengere Seite quer, tauschen a und q die Rollen.
  const dreh = halbQu > halbA;
  const R = dreh ? ((a, q, z) => Q(q, a, z)) : Q;
  const lA = dreh ? halbQu : halbA, lQ = dreh ? halbA : halbQu;
  const zT = first - lQ * tan;
  const firstHalb = Math.max(lA - lQ, 0);
  const raus = [0, 1].map(i => {
    const s = i ? 1 : -1;
    return [R(-lA, s*lQ, zT), R(lA, s*lQ, zT),
            R(firstHalb, 0, first), R(-firstHalb, 0, first)];
  });
  for (const i of [0, 1]) {
    const s = i ? 1 : -1;
    raus.push([R(s*lA, -lQ, zT), R(s*lA, lQ, zT), R(s*firstHalb, 0, first)]);
  }
  return raus;
}
// Giebel des Entwurfs (Handytest des Gründers, 29.11.2026): Die Seite zeichnet
// den Körper als Kasten bis zur Traufe und darauf die Dachflächen. Die Wand
// zwischen Traufe und Dach — Giebeldreieck, beim Pultdach dazu die
// hochgezogene Seite — wurde nie gezeichnet; man sah in den Kasten hinein.
// Die Meldung vom 22.11., die Entwurfsgiebel seien mit _full3d behoben, war
// falsch: es gab für sie gar keine Ebene. Hier liegen sie in der Wandebene
// (ohne Überstand), die Oberkante in der Dachebene von dachGeometrie.
// Walm- und Flachdach haben keine: das Dach läuft ringsum bis zur Traufe.
function dachGiebel(mitte, breite, tiefe, drehung, d, trauf, first) {
  if (d.form !== "sattel" && d.form !== "pult") return [];
  if (!(first - trauf > 1e-9)) return [];
  const r = drehung * Math.PI / 180, cos = Math.cos(r), sin = Math.sin(r);
  const P = (du, dv, z) => [mitte[0] + du*cos - dv*sin, mitte[1] + du*sin + dv*cos, z];
  const laengs = d.firstrichtung === "laengs";
  const Q = (a, q, z) => laengs ? P(a, q, z) : P(q, a, z);
  const halbA = (laengs ? breite : tiefe) / 2;           // an der Wand
  const halbQ = (laengs ? tiefe : breite) / 2;           // an der Wand
  const tan = Math.tan(d.neigung_grad * Math.PI / 180);
  if (d.form === "pult") {
    const hoch = trauf + 2 * halbQ * tan;                // wie zPult(halbQ)
    return [-1, 1].map(s => [Q(s*halbA, -halbQ, trauf), Q(s*halbA, halbQ, trauf), Q(s*halbA, halbQ, hoch)])
      .concat([[Q(-halbA, halbQ, trauf), Q(halbA, halbQ, trauf), Q(halbA, halbQ, hoch), Q(-halbA, halbQ, hoch)]]);
  }
  return [-1, 1].map(s => [Q(s*halbA, -halbQ, trauf), Q(s*halbA, halbQ, trauf), Q(s*halbA, 0, first)]);
}
// >>> NETZ3D-JS ANFANG
// _full3d (Handytest des Gründers, 22.11.2026): deck.gl zerlegt eine flache
// Fläche sonst in ihrer Grundrissprojektion; eine senkrechte Wand ist dort
// eine Linie und bekommt null Dreiecke — Wände und Giebel fehlten im Bild,
// am Desktop wie am Handy (Domkloster: 0 Ecken für 10 356 Wandflächen).
// Jede Ebene, die Flächen im Raum zeichnet, trägt deshalb _full3d: true.
// #202 G1 (21.11.2026): Wände und Dächer von Bestand und Nachbarn kommen aus
// dem Netz, das Python beim Bau der Seite rechnet (netz3d.py): Bestand wie
// OBJ, gbXML und Maßblatt, Nachbarn wie das Renderpaket. Bis dahin standen
// hier traufeVon und schuerzenVon — ein Prisma bis zur Traufe und Wände von
// jeder freien Dachkante bis zur Traufe, die alte Regel, nach der Export und
// Bild auseinanderliefen. Hier wird nichts gerechnet, nur gelesen. Ein
// Körper ohne Eintrag im Netz wird nicht gezeichnet: ein geratener Ersatz
// sähe aus wie ein gemessener.
// Eine flache Fläche beleuchtet deck.gl wie ein Dach (Normale nach oben) —
// Wände sähen alle gleich aus (Sichtprüfung 21.11.2026). Deshalb je Fläche
// eine Helligkeit aus ihrer eigenen Normale: Licht von Südwest und oben.
function lichtVon(q) {
  let nx = 0, ny = 0, nz = 0;
  for (let i = 0; i < q.length; i++) {
    const a = q[i], b = q[(i + 1) % q.length];
    nx += (a[1] - b[1]) * (a[2] + b[2]); ny += (a[2] - b[2]) * (a[0] + b[0]); nz += (a[0] - b[0]) * (a[1] + b[1]);
  }
  const l = Math.hypot(nx, ny, nz) || 1;
  // Ausrichtung des Umlaufs ist im Netz nicht verlässlich: Betrag der Neigung zum Licht.
  return 0.62 + 0.38 * Math.abs((-0.55 * nx - 0.65 * ny + 0.52 * nz) / l);
}
function getoent(farbe, licht) {
  return [farbe[0] * licht, farbe[1] * licht, farbe[2] * licht].concat(farbe.length > 3 ? [farbe[3]] : []);
}
function netzTeile(art, liste, teil) {
  const netz = NETZ3D[art] || {};
  return liste.flatMap(g => ((netz[g.id] || {})[teil] || []).map(punkte => ({punkte, koerper: g, licht: lichtVon(punkte)})));
}
function kantenPfad(d) { return d.punkte.concat([d.punkte[0]]); }
// <<< NETZ3D-JS ENDE
// --- Solarpflicht, Neubauweg ---------------------------------------------
// Gespiegelt aus solarpflicht.py, aus demselben Grund wie das Dach: die
// Vorschau muss ohne Python auskommen. Pruefung 35b kreuzt beide Seiten.
const SP_ANTEIL = 0.30;
const SP_UEBERSTAND_SPANNE = [0.0, 0.75];
const SP_NORDSEKTOREN = {eng:[303.75,56.25], peilung:[292.5,67.5], weit:[281.25,78.75]};

function spZeigtNachNorden(az, lesart) {
  if (az == null) return false;
  const [von, bis] = SP_NORDSEKTOREN[lesart || "peilung"];
  const a = ((az % 360) + 360) % 360;
  return a >= von || a <= bis;
}

function spFlaechen(teile, lesart) {
  let brutto = 0, nichtNord = 0;
  for (const f of teile) {
    brutto += f.flaeche_m2;
    if (!spZeigtNachNorden(f.azimut_grad, lesart)) nichtNord += f.flaeche_m2;
  }
  return [brutto, nichtNord];
}

function spVorpruefung(teileJeUeberstand, ueberstandHerkunft) {
  const gesetzt = ueberstandHerkunft !== "platzhalter";
  const stufen = Object.keys(teileJeUeberstand).map(Number).sort((a,b)=>a-b);
  const r2 = x => Math.round(x * 100) / 100;
  const erg = stufen.map(ue => {
    const jeLesart = {};
    for (const l of Object.keys(SP_NORDSEKTOREN)) {
      const [brutto, nichtNord] = spFlaechen(teileJeUeberstand[ue], l);
      jeLesart[l] = {bruttodachflaeche_m2:r2(brutto), nicht_nord_m2:r2(nichtNord),
                     pflicht_modulflaeche_m2:r2(SP_ANTEIL*brutto),
                     reicht: nichtNord + 1e-9 >= SP_ANTEIL*brutto};
    }
    const einig = new Set(Object.values(jeLesart).map(x=>x.reicht)).size === 1;
    return Object.assign({ueberstand_m:ue}, jeLesart.peilung,
                         {je_lesart:jeLesart, lesarten_einig:einig});
  });
  const massgeblich = erg[erg.length-1];
  const raus = {
    fall:"neubau", schwelle:SP_ANTEIL,
    mass:"geneigte Dachflaeche — Bezugsflaeche und Modulflaeche in derselben Projektion",
    herkunft:"abgeleitet", ist_feststellung:false,
    reicht: gesetzt ? massgeblich.reicht : erg.every(e=>e.reicht),
    bruttodachflaeche_m2: massgeblich.bruttodachflaeche_m2,
    nicht_nord_m2: massgeblich.nicht_nord_m2,
    pflicht_modulflaeche_m2: massgeblich.pflicht_modulflaeche_m2,
    stufen: erg, ueberstand_herkunft: ueberstandHerkunft
  };
  if (!gesetzt) raus.spanne = {
    ueberstand_m:[erg[0].ueberstand_m, massgeblich.ueberstand_m],
    pflicht_modulflaeche_m2:[erg[0].pflicht_modulflaeche_m2,
                             massgeblich.pflicht_modulflaeche_m2],
    herkunft:"platzhalter"};
  if (erg.some(e=>!e.lesarten_einig)) raus.nordsektor_strittig = true;
  return raus;
}
// --- Huelle, Volumen, A/V ------------------------------------------------
// Gespiegelt aus huelle.py; Pruefung 36b kreuzt beide Seiten.
function huDachvolumen(form, grundflaeche, aufbau, laenge, spann) {
  if (form === "flach" || aufbau <= 0) return 0;
  let aMitte;
  if (form === "pult" || form === "sattel") aMitte = laenge * spann / 2;
  else {
    const lang = Math.max(laenge, spann), kurz = Math.min(laenge, spann);
    aMitte = (lang + (lang - kurz)) / 2 * kurz / 2;
  }
  return aufbau / 6 * (grundflaeche + 4 * aMitte);
}

// #226: beim Pultdach auch die hochgezogene Seite (laenge × aufbau), wie
// huelle.giebelflaeche; vorher rechneten beide nur die zwei Dreiecke.
function huGiebel(form, aufbau, spann, laenge) {
  if (form === "flach" || form === "walm" || aufbau <= 0) return 0;
  if (form !== "pult") return spann * aufbau;
  if (!(laenge >= 0)) throw new Error("Pultdach: huGiebel braucht die Länge (hohe Seite)");
  return spann * aufbau + laenge * aufbau;
}

function huHuelle(grundflaeche, umfang, trauf, teile, d, aufbau, breite, tiefe) {
  const laengs = d.firstrichtung === "laengs";
  const laenge = laengs ? breite : tiefe, spann = laengs ? tiefe : breite;
  const geneigt = teile.reduce((s, f) => s + f.flaeche_m2, 0);
  const proj = teile.reduce((s, f) => s + f.projiziert_m2, 0);
  const anteil = proj > 0 ? grundflaeche / proj : 1;
  const dachHuelle = geneigt * Math.min(anteil, 1);
  const wand = umfang * trauf, giebel = huGiebel(d.form, aufbau, spann, laenge);
  const flaeche = grundflaeche + wand + giebel + dachHuelle;
  const volumen = grundflaeche * trauf
    + huDachvolumen(d.form, grundflaeche, aufbau, laenge, spann);
  const r2 = x => Math.round(x * 100) / 100;
  return {huellflaeche_m2: r2(flaeche),
          anteile_m2: {boden: r2(grundflaeche), wand: r2(wand),
                       giebel: r2(giebel), dach: r2(dachHuelle)},
          volumen_m3: r2(volumen),
          dachvolumen_m3: r2(huDachvolumen(d.form, grundflaeche, aufbau, laenge, spann)),
          a_v_je_m: volumen > 0 ? Math.round(flaeche / volumen * 10000) / 10000 : null,
          herkunft: "abgeleitet", ueberstand_in_huelle: false};
}
// --- Gelaende unter dem Baukoerper ---------------------------------------
// Gespiegelt aus kennzahlen.gelaende_unter; Pruefung 37b kreuzt beide Seiten.
function gelaendeUnter(ring) {
  const punkte = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  if (!punkte.length || ring.length < 3)
    return {gefaelle_m: null, punkte: 0, warum: "kein Gelaendemodell geladen"};
  let drunter = punkte.filter(p => punktInPolygon([p.x, p.y], ring));
  let genaehert = false;
  if (drunter.length < 2) {
    // Siehe kennzahlen.gelaende_unter: das Raster liegt nicht am Nullpunkt
    // ausgerichtet, ein fester Zuschlag trifft daneben.
    const mx = ring.reduce((s, p) => s + p[0], 0) / ring.length;
    const my = ring.reduce((s, p) => s + p[1], 0) / ring.length;
    const weit = Math.max(...ring.map(p => Math.hypot(p[0] - mx, p[1] - my)));
    const raster = +(KONTEXT.gelaende && KONTEXT.gelaende.raster_m) || 5;
    genaehert = true;
    for (const schritte of [1, 2, 3, 4]) {
      const grenze = weit + schritte * 2 * raster;
      drunter = punkte.filter(p => Math.hypot(p.x - mx, p.y - my) <= grenze);
      if (drunter.length >= 4) break;
    }
  }
  if (drunter.length < 2)
    return {gefaelle_m: null, punkte: drunter.length,
            warum: "zu wenige Gelaendepunkte unter dem Baukoerper"};
  const z = drunter.map(p => p.z);
  const r2 = x => Math.round(x * 100) / 100;
  return {gefaelle_m: r2(Math.max(...z) - Math.min(...z)),
          tiefster_m_nhn: r2(Math.min(...z)), hoechster_m_nhn: r2(Math.max(...z)),
          punkte: drunter.length, genaehert};
}
// <<< DACH-JS ENDE

function rechneVariante(variante) {
  // Am Anfang, nicht am Ende: der Bestand (#130) rundet schon mittendrin.
  const r2 = (v, n=1) => Math.round(v * 10**n) / 10**n;
  const grenze = KONTEXT.grundstueck.ring_lokal;
  const baufenster = REGELN.baufenster_lokal;
  const grundstueck = KONTEXT.grundstueck.flaeche_m2;
  const bezug = REGELN.bezugspunkt_m_nhn;
  const rahmen34 = (REGELN.rechtsfall || "").indexOf("34") >= 0;
  const wort = () => rahmen34 ? "über dem Rahmen der näheren Umgebung von" : "über dem Höchstwert";
  const befunde = [], koerper = [], ringe = [], alleFlaechen = [];
  // § 6 Abs. 5 Satz 5 (#126), wie recht.abstandsflaeche_satz5: nur mit
  // belegter Annahme; dann "Ihre Annahme" neben der strengen Zahl.
  // OKFF ueber der MITTLEREN Gelaendeoberflaeche, wie in kennzahlen (#132).
  // Wie kennzahlen.okff_ueber_gelaende: Dachraum zaehlt, sobald der
  // Dachaufbau 2,20 m erreicht (§ 2 Abs. 3 Satz 2, § 46 Abs. 1 BauO NRW).
  const dachraumJS = k => { const d = dachPruefe(k.dach); if (d.form === "flach") return false;
    const r = grundrissRing(k), gh = +k.geschosshoehe_m || REGELN.geschosshoehe_m;
    const b = +k.breite || dachSeite(r, 0), t = +k.tiefe || dachSeite(r, 1);
    return dachHoehen(d, b, t, k.geschosse * gh).dachaufbau_m >= AUFENTHALT_DACHRAUM_M - 1e-9; };
  const okffJS = k => { const hbk = hoehenbezugJS(grundrissRing(k));
    const gh = +k.geschosshoehe_m || REGELN.geschosshoehe_m;
    return (dachraumJS(k) ? k.geschosse : k.geschosse - 1) * gh + hbk.basis_m_nhn - hbk.mittel_m_nhn; };
  const satz5 = abstandsflaecheSatz5(variante.gebaeudeklasse_annahme,
    variante.baukoerper.reduce((m, k) => Math.max(m, okffJS(k)), 0),
    // Dachgeschoss mit moeglichem Aufenthaltsraum zaehlt mit, wie in kennzahlen (#141 m).
    variante.baukoerper.reduce((m, k) => Math.max(m, +k.geschosse + (dachraumJS(k) ? 1 : 0)), 0));
  if (satz5.gilt) befunde.push({art:"hinweis", regel:"Ihre Annahme", text:satz5.text});
  else if (satz5.angegeben) befunde.push({art:"gelb", regel:"Ihre Annahme", text:`gebaeudeklasse_annahme nicht angesetzt: ${satz5.grund}`});
  for (const k of variante.baukoerper) {
    const gh = +k.geschosshoehe_m || REGELN.geschosshoehe_m;
    const ring = grundrissRing(k);
    ringe.push([k.id, ring]);
    const gf = flaeche(ring), hoehe = k.geschosse * gh;
    const dd = dachPruefe(k.dach);
    const bK = +k.breite || dachSeite(ring, 0), tK = +k.tiefe || dachSeite(ring, 1);
    const dTeile = dachFlaechen(bK, tK, +k.drehung_grad || 0, dd);
    const dHoehen = dachHoehen(dd, bK, tK, hoehe);
    const ueGesetzt = !!(k.dach && k.dach.ueberstand_m) && dd.herkunft !== "platzhalter";
    const dUe = ueGesetzt ? {[dd.ueberstand_m]:dTeile}
      : Object.fromEntries([0, 0.3, 0.75].map(u =>
          [u, dachFlaechen(bK, tK, +k.drehung_grad || 0,
                           Object.assign({}, dd, {ueberstand_m:u}))]));
    const umfang = ring.reduce((su, p, i) => su + Math.hypot(
      ring[(i+1) % ring.length][0] - p[0], ring[(i+1) % ring.length][1] - p[1]), 0);
    const huelleK = huHuelle(gf, umfang, hoehe, dTeile, dd, dHoehen.dachaufbau_m, bK, tK);
    const gefaelleK = gelaendeUnter(ring);
    const solar = spVorpruefung(dUe, ueGesetzt ? dd.herkunft : "platzhalter");
    const mitte = k.mitte || [ring.reduce((s,p)=>s+p[0],0)/ring.length, ring.reduce((s,p)=>s+p[1],0)/ring.length];
    const hb = hoehenbezugJS(ring);
    const gelaende = hb.basis_m_nhn;                  // Fusspunkt des Koerpers (#132)
    const gebaeudehoehe = gelaende + hoehe - bezug;
    const abstand = abstandZuGrenze(ring, grenze);
    const wandH = dachWandhoehen(dd, hoehe, dHoehen.dachaufbau_m, ring.length, !k.grundriss);
    wandH.forEach((w, i) => {
      const z = Math.round(wandGelaendeZuschlag(hb, i) * 100) / 100;
      w.gelaende_zuschlag_m = z;
      if (z) { w.wandhoehe_m = Math.round((w.wandhoehe_m + z) * 100) / 100;
               w.h_m = Math.round((w.h_m + z) * 100) / 100;
               w.grundlage += "; Gelände: mittlere Wandhöhe nach § 6 Abs. 4 Sätze 4 und 5"; }
    });
    const erforderlich = Math.max(REGELN.abstandsflaeche_faktor * Math.max(...wandH.map(w => w.h_m)),
                                  REGELN.abstandsflaeche_min_m);
    const andere = variante.baukoerper.filter(o => o !== k).map(grundrissRing);
    let flaechen = abstandsflaechen(ring, hoehe, REGELN.abstandsflaeche_faktor, REGELN.abstandsflaeche_min_m, andere, wandH);
    flaechen.forEach(f => { f.auf_grundstueck = polygonInPolygon(f.polygon, grenze); f.koerper = k.id; });
    const erforderlichStreng = erforderlich;
    if (satz5.gilt) {
      const streng = Object.fromEntries(flaechen.map(f => [f.wand, f]));
      flaechen = abstandsflaechen(ring, hoehe, 0, satz5.tiefe_m, andere, wandH);
      flaechen.forEach(f => { f.auf_grundstueck = polygonInPolygon(f.polygon, grenze); f.koerper = k.id;
        f.tiefe_streng_m = streng[f.wand].tiefe_m; f.auf_grundstueck_streng = streng[f.wand].auf_grundstueck; });
    }
    alleFlaechen.push(...flaechen);
    const draussen = ring.filter(p => !punktInPolygon(p, grenze));
    const draussenBf = baufenster ? ring.filter(p => !punktInPolygon(p, baufenster)) : [];
    koerper.push({id:k.id, ring, grundflaeche_m2:gf, hoehe_m:hoehe, geschosse:k.geschosse,
      gebaeudehoehe_ueber_bezug_m:gebaeudehoehe,
      geschossflaeche_m2:gf*k.geschosse, bgf_m2:gf*k.geschosse*REGELN.bgf_je_geschossflaeche,
      volumen_m3:gf*hoehe, gelaende_m_nhn:gelaende, hoehenbezug:hb, abstand_grenze_m:abstand,
      abstandsflaeche_erforderlich_m:satz5.gilt ? satz5.tiefe_m : erforderlich,
      abstandsflaeche_erforderlich_streng_m:erforderlichStreng, abstandsflaechen:flaechen, raster:rasterpruefung(k, RASTER_MM),
      traufhoehe_m_nhn:Math.round((gelaende + dHoehen.traufhoehe_m)*100)/100,
      firsthoehe_m_nhn:Math.round((gelaende + dHoehen.firsthoehe_m)*100)/100,
      solarpflicht:solar, huelle:huelleK, gelaende_gefaelle:gefaelleK,
      dach:Object.assign({}, dd, dHoehen, dachSumme(dTeile), {teile:dTeile,
        geometrie:dachGeometrie(mitte, bK, tK, +k.drehung_grad || 0, dd,
                                dHoehen.traufhoehe_m, dHoehen.firsthoehe_m),
        giebel:dachGiebel(mitte, bK, tK, +k.drehung_grad || 0, dd,
                          dHoehen.traufhoehe_m, dHoehen.firsthoehe_m)})});
    if (draussen.length)
      befunde.push({art:"rot", regel:"Grundstücksgrenze", text:`${k.id}: ${draussen.length} Grundriss-Ecke(n) außerhalb der Grundstücksgrenze`});
    if (draussenBf.length && !draussen.length)
      befunde.push({art:"rot", regel:"Baugrenze", text:`${k.id}: ${draussenBf.length} Grundriss-Ecke(n) außerhalb des Baufensters`});
    const afDraussen = flaechen.filter(f => !f.auf_grundstueck);
    const nurMitAnnahme = flaechen.filter(f => f.auf_grundstueck && f.auf_grundstueck_streng === false);
    if (!draussen.length && !afDraussen.length && nurMitAnnahme.length)
      befunde.push({art:"gelb", regel:"Abstandsfläche", text:`${k.id}: Abstandsfläche von Wand ${nurMitAnnahme.map(f => f.wand).join(", ")} liegt nur mit Ihrer Annahme (§ 6 Abs. 5 Satz 5) auf dem Grundstück; streng (Tiefe ${nurMitAnnahme.map(f => zahl(f.tiefe_streng_m,2)).join(", ")} m) ragt sie hinaus`});
    if (!draussen.length && afDraussen.length)
      befunde.push({art:"rot", regel:"Abstandsfläche", text:`${k.id}: Abstandsfläche von Wand ${afDraussen.map(f => f.wand).join(", ")} liegt nicht vollständig auf dem Grundstück (${
        afDraussen.length === 1 ? afTiefeText(afDraussen[0], REGELN.abstandsflaeche_faktor)
          : afDraussen.map(f => `Wand ${f.wand}: ${afTiefeText(f, REGELN.abstandsflaeche_faktor)}`).join(" · ")})`});
    if (REGELN.vollgeschosse_max && k.geschosse > REGELN.vollgeschosse_max)
      befunde.push({art:"rot", regel:"Vollgeschosse", text:`${k.id}: ${k.geschosse} Geschosse, zulässig ${REGELN.vollgeschosse_max}`});
    if (REGELN.gh_max_m && gebaeudehoehe > REGELN.gh_max_m + 1e-9)
      befunde.push({art:"rot", regel:"Gebäudehöhe", text:`${k.id}: GH ${zahl(gebaeudehoehe,2)} m über Bezugspunkt, ${wort()} ${zahl(REGELN.gh_max_m)} m`});
  }
  const paare = [];
  for (let i = 0; i < ringe.length; i++)
    for (let j = i+1; j < ringe.length; j++)
      if (ueberlappen(ringe[i][1], ringe[j][1])) paare.push([i,j]);
  let flaechenmethode = "Einzelflächen (keine Überschneidung)";
  let grundflaecheGesamt, geschossflaecheGesamt;
  if (paare.length) {
    const gruppe = ringe.map((_,i)=>i);
    for (const [i,j] of paare) { const alt = gruppe[j], neu = gruppe[i];
      gruppe.forEach((w,x)=>{ if (w===alt) gruppe[x]=neu; }); }
    for (const g of new Set(gruppe)) {
      const mit = gruppe.map((w,i)=>w===g?i:-1).filter(i=>i>=0);
      if (mit.length < 2) continue;
      const namen = mit.map(i=>ringe[i][0]).join(", ");
      if (new Set(mit.map(i=>koerper[i].geschosse)).size > 1)
        befunde.push({art:"rot", regel:"Geometrie", text:`überlappende Baukörper (${namen}) mit unterschiedlicher Geschosszahl — Geschossfläche nicht eindeutig bestimmbar`});
      else
        befunde.push({art:"gelb", regel:"Geometrie", text:`Baukörper überlappen (${namen}) — Grundfläche vereinigt gerechnet, nicht summiert`});
    }
    flaechenmethode = "vereinigt (Streifenintegration, 5 cm)";
    grundflaecheGesamt = unionFlaeche(ringe.map(r=>r[1]));
    const maxG = Math.max(...koerper.map(k=>k.geschosse));
    geschossflaecheGesamt = 0;
    for (let stufe = 1; stufe <= maxG; stufe++)
      geschossflaecheGesamt += unionFlaeche(ringe.filter((_,i)=>koerper[i].geschosse>=stufe).map(r=>r[1]));
  }

  for (let i=0;i<alleFlaechen.length;i++)
    for (let j=i+1;j<alleFlaechen.length;j++) {
      const f1=alleFlaechen[i], f2=alleFlaechen[j];
      if (f1.koerper === f2.koerper && Math.abs(f1.wand - f2.wand) <= 1) continue;
      if (!ueberlappen(f1.polygon, f2.polygon)) continue;
      const ringVon = Object.fromEntries(ringe);
      const einGebaeude = f1.koerper === f2.koerper || ueberlappen(ringVon[f1.koerper], ringVon[f2.koerper]);
      befunde.push(einGebaeude
        ? {art:"gelb", regel:"Abstandsfläche", text:`Abstandsflächen überdecken sich an einer einspringenden Ecke (Wand ${f1.wand} und ${f2.wand}) — im Einzelfall gegen § 6 Abs. 3 BauO NRW zu prüfen`}
        : {art:"rot", regel:"Abstandsfläche", text:`Abstandsflächen zweier getrennter Baukörper überdecken sich (Wand ${f1.wand} und ${f2.wand}) — nach § 6 Abs. 3 BauO NRW unzulässig`});
    }

  const summe = f => koerper.reduce((s, k) => s + k[f], 0);
  if (grundflaecheGesamt === undefined) grundflaecheGesamt = summe("grundflaeche_m2");
  if (geschossflaecheGesamt === undefined) geschossflaecheGesamt = summe("geschossflaeche_m2");
  const bgfGesamt = geschossflaecheGesamt * REGELN.bgf_je_geschossflaeche;
  const anrechenbar = REGELN.anrechenbar_summe_m2 || 0;
  // Bestand auf dem Flurstueck (#130). Die Flaechen rechnet Python
  // (kennzahlen.bestand_flaechen) und gibt sie mit KONTEXT herein; hier nur
  // Lesart, Vereinigung und Summe. Grundflaeche, Geschossflaeche und BGF des
  // Entwurfs bleiben unberuehrt.
  const bf = KONTEXT.bestand_flaechen || {bebaut:null, warum:"keine Bestandsflaechen in der Seite"};
  const umgang = variante.bestand_umgang || null;
  if (umgang && BESTAND_UMGANG.indexOf(umgang) < 0)
    throw new Error("bestand_umgang nicht gefuehrt: " + umgang);
  const lesart = bf.bebaut === null || bf.bebaut === undefined ? "unbekannt"
    : !bf.bebaut ? "unbebaut" : (umgang === "ersatzneubau" ? "ohne" : "mit");
  const grMit = bf.bebaut && bf.ringe.length
    ? unionFlaeche(ringe.map(r => r[1]).concat(bf.ringe)) : grundflaecheGesamt;
  const gfMit = geschossflaecheGesamt + (bf.geschossflaeche_m2 || 0);
  const grRech = lesart === "mit" ? grMit : grundflaecheGesamt;
  const gfRech = lesart === "mit" ? gfMit : geschossflaecheGesamt;
  const grz = grRech / grundstueck;
  const grzII = (grRech + anrechenbar) / grundstueck;
  const gfz = gfRech / grundstueck;
  const bestandKz = {umgang, gewaehlt: !!umgang, lesart, bebaut: bf.bebaut,
                     abbruch: !!bf.bebaut && (umgang === null || umgang === "ersatzneubau")};
  if (bf.bebaut) {
    bestandKz.mit_bestand = {grz: r2(grMit / grundstueck, 3), gfz: r2(gfMit / grundstueck, 3)};
    bestandKz.ohne_bestand = {grz: r2(grundflaecheGesamt / grundstueck, 3),
                              gfz: r2(geschossflaecheGesamt / grundstueck, 3)};
  }
  if (lesart === "unbekannt")
    befunde.push({art:"gelb", regel:"Bestand", text:"Ob auf dem Grundstück schon etwas steht, ist unbekannt — GRZ und GFZ sind ohne Bestand gerechnet und insoweit zu günstig"});
  else if (bf.bebaut) {
    const m = bestandKz.mit_bestand, o = bestandKz.ohne_bestand;
    if (!umgang)
      befunde.push({art:"gelb", regel:"Bestand", text:`bestand_umgang nicht gewählt — gerechnet mit Bestand (strengere Lesart): GRZ ${zahl(m.grz,3)}, GFZ ${zahl(m.gfz,3)}. Als Ersatzneubau wären es GRZ ${zahl(o.grz,3)}, GFZ ${zahl(o.gfz,3)}, dazu Abbruchkosten`});
    else if (umgang === "ersatzneubau")
      befunde.push({art:"hinweis", regel:"Bestand", text:"Ersatzneubau: der Bestand entfällt, GRZ und GFZ ohne ihn — Abbruchkosten kommen hinzu und sind nicht beziffert; der tragbare Preis ist insoweit zu hoch"});
    else
      befunde.push({art:"hinweis", regel:"Bestand", text:`${umgang === "ergaenzung" ? "Ergänzung" : "Aufstockung"}: der Bestand zählt in GRZ und GFZ mit (${zahl(bf.grundflaeche_m2,0)} m² Grundfläche, ${zahl(bf.geschossflaeche_m2,0)} m² Geschossfläche geschätzt)`});
    if (lesart === "mit") {
      if (bf.geschossflaeche_abgerundet_m2 < bf.geschossflaeche_m2)
        befunde.push({art:"hinweis", regel:"Bestand", text:`Geschossfläche des Bestands geschätzt, Geschosse aufgerundet (${zahl(bf.geschossflaeche_m2,0)} m²); abgerundet wären es ${zahl(bf.geschossflaeche_abgerundet_m2,0)} m². Gemessen werden Vollgeschosse — die Bauakte ersetzt die Schätzung`});
      if (bf.ohne_hoehe)
        befunde.push({art:"gelb", regel:"Bestand", text:`${bf.ohne_hoehe} Bestandsgebäude ohne Höhe — ihre Geschossfläche fehlt in der GFZ, die damit nur eine Untergrenze ist`});
      if (umgang === "ergaenzung" && bf.ringe.length &&
          ringe.some(([_, r]) => bf.ringe.some(b => ueberlappen(r, b))))
        befunde.push({art:"gelb", regel:"Bestand", text:"Ergänzung, aber ein Baukörper überlappt den Bestand — Grundfläche vereinigt gerechnet; gemeint ist wohl Aufstockung"});
    }
  }
  const hoehe_max = koerper.reduce((m, k) => Math.max(m, k.hoehe_m), 0);
  // Die Umgebungswerte aus LoD2 sind Firsthoehen (measuredHeight). Gegen sie
  // gehoert die Firsthoehe des Entwurfs, nicht die Traufhoehe.
  const first_max = koerper.reduce((m, k) => Math.max(m, k.firsthoehe_m_nhn - k.gelaende_m_nhn), 0);
  const gh_max = koerper.reduce((m, k) => Math.max(m, k.gebaeudehoehe_ueber_bezug_m), 0);
  if (REGELN.grz_max == null)
    befunde.push({art:"gelb", regel:"GRZ", text:"GRZ im § 34 nicht geprüft — die überbaubare Dichte der näheren Umgebung lässt sich ohne Nachbar-Flurstücke nicht als Rahmen bestimmen"});
  else if (grz > REGELN.grz_max + 1e-9)
    befunde.push({art:"rot", regel:"GRZ", text:`GRZ ${zahl(grz,3)} ${wort()} ${zahl(REGELN.grz_max)}`});
  // Die Grenze nach § 19 Abs. 4 BauNVO rechnet recht.py (grz_ii_grenze) und
  // gibt sie mit REGELN herein. Hier wird sie nur gelesen, nie nachgerechnet.
  const grzIIG = REGELN.grz_ii_grenze;
  if (!grzIIG)
    befunde.push({art:"gelb", regel:"GRZ II", text:"GRZ II nicht geprüft — das Regelwerk trägt keine Grenze nach § 19 Abs. 4 BauNVO"});
  else {
    if (grzII > grzIIG.wert + 1e-9)
      befunde.push({art:"rot", regel:"GRZ II", text:`GRZ II ${zahl(grzII,3)} über ${zahl(grzIIG.wert)} — ${grzIIG.herleitung} (mit ${zahl(anrechenbar,0)} m² anrechenbaren Flächen)`});
    if (!grzIIG.vollstaendig)
      befunde.push({art:"gelb", regel:"GRZ II", text:`GRZ II nur gegen ${zahl(grzIIG.wert)} geprüft — ${grzIIG.herleitung}`});
  }
  // BauNVO-Fassung (#127): rechnet recht.baunvo_fassung, hier nur gelesen.
  if (REGELN.baunvo_fassung && REGELN.baunvo_fassung.befund)
    befunde.push({art:"gelb", regel:"BauNVO-Fassung", text:REGELN.baunvo_fassung.befund});
  if (!anrechenbar)
    befunde.push({art:"gelb", regel:"GRZ II", text:"keine anrechenbaren Flächen erfasst — Stellplätze, Zufahrten und Nebenanlagen fehlen in der GRZ II"});
  if (REGELN.gfz_max == null)
    befunde.push({art:"gelb", regel:"GFZ", text:"GFZ im § 34 nicht geprüft — siehe Hinweis zur GRZ"});
  else if (gfz > REGELN.gfz_max + 1e-9)
    befunde.push({art:"rot", regel:"GFZ", text:`GFZ ${zahl(gfz,3)} ${wort()} ${zahl(REGELN.gfz_max)}`});
  const unrund = koerper.filter(k => k.raster && k.raster.geprueft &&
      Math.max(k.raster.rest_breite_mm, k.raster.rest_tiefe_mm) > 1).map(k => k.id);
  if (unrund.length)
    befunde.push({art:"gelb", regel:"Systemraster", text:`${unrund.join(", ")}: Maße gehen im ${RASTER_MM}-mm-Raster nicht auf — beim Füllen mit gerasterten Bauteilen bleibt ein Rest`});
  const u = REGELN.umgebung || {};
  if (rahmen34) {
    if (u.grz_median && grz > u.grz_median + 1e-9)
      befunde.push({art:"gelb", regel:"GRZ", text:`GRZ ${zahl(grz,3)} über dem typischen Maß der näheren Umgebung (Median ${zahl(u.grz_median)}); der Rahmen reicht bis ${zahl(u.grz_rahmen)} (höchster Einzelwert ${zahl(u.grz_max)}) — das Einfügen ist zu begründen`});
    if (u.gfz_median && gfz > u.gfz_median + 1e-9)
      befunde.push({art:"gelb", regel:"GFZ", text:`GFZ ${zahl(gfz,3)} über dem typischen Maß der näheren Umgebung (Median ${zahl(u.gfz_median)}); der Rahmen reicht bis ${zahl(u.gfz_rahmen)} (höchster Einzelwert ${zahl(u.gfz_max)})`});
  }
  const st = KONTEXT.statistik || {};
  const kontextMax = st.hoehe_max_praegend_m || st.hoehe_max_m;
  if (kontextMax && first_max > kontextMax) {
    const womit = first_max > hoehe_max + 0.005 ? "Firsthöhe" : "Höhe";
    befunde.push({art:"gelb", regel:"Kontext", text:`${womit} ${zahl(first_max,1)} m überragt das höchste Gebäude der Umgebung (${zahl(kontextMax)} m)${st.hoehe_max_praegend_m ? ` (prägende Bebauung ab ${zahl(st.praegend_ab_m2)} m² Grundfläche)` : ""}; die Umgebungswerte sind Firsthöhen`});
  }
  for (const ke of koerper) {
    const gf_ = ke.gelaende_gefaelle;
    if (gf_.gefaelle_m == null)
      befunde.push({art:"gelb", koerper:ke.id, regel:"Gelände",
        text:`das Gefälle unter dem Baukörper ist nicht bestimmbar (${gf_.warum}) `
          + `— der Körper steht auf dem höchsten Geländepunkt an den Ecken`});
    else if (gf_.gefaelle_m >= 1.0)
      befunde.push({art:"gelb", koerper:ke.id, regel:"Gelände",
        text:`das Gelände fällt unter dem Baukörper um ${zahl(gf_.gefaelle_m,2)} m `
          + `(${zahl(gf_.tiefster_m_nhn,2)} bis ${zahl(gf_.hoechster_m_nhn,2)} m NHN). `
          + `Der Körper steht auf dem höchsten Geländepunkt an den Ecken, die Wandhöhen sind je Wand `
          + `gemittelt (§ 6 Abs. 4 Sätze 4 und 5). Einschnitt, Aufschüttung, Sockelgeschoss und `
          + `Erdmassen sind nicht enthalten; an der Talseite steht er auf einem Sockel, an der Bergseite nicht`});
    else if (gf_.gefaelle_m >= 0.5)
      befunde.push({art:"hinweis", koerper:ke.id, regel:"Gelände",
        text:`das Gelände fällt unter dem Baukörper um ${zahl(gf_.gefaelle_m,2)} m `
          + `— der Körper steht auf dem höchsten Geländepunkt an den Ecken`});
  }
  for (const ke of koerper) {
    const sp_ = ke.solarpflicht;
    if (!sp_.reicht)
      befunde.push({art:"gelb", koerper:ke.id, regel:"Solarpflicht",
        text:`die nicht nach Norden gerichtete Dachfläche (${zahl(sp_.nicht_nord_m2,0)} m²) `
          + `reicht rechnerisch nicht für die Pflichtbelegung von 30 % der Bruttodachfläche `
          + `(${zahl(sp_.pflicht_modulflaeche_m2,0)} m², geneigt gemessen) — Vorprüfung mit `
          + `Vorbehalt, keine Feststellung; über Ausnahmen nach § 5 SAN-VO entscheidet ein Mensch`});
    else if (sp_.spanne)
      befunde.push({art:"hinweis", koerper:ke.id, regel:"Solarpflicht",
        text:`rechnerisch erfüllbar — Pflichtbelegung ${zahl(sp_.spanne.pflicht_modulflaeche_m2[0],0)} `
          + `bis ${zahl(sp_.spanne.pflicht_modulflaeche_m2[1],0)} m² je nach Dachüberstand `
          + `(0 bis 0,75 m angenommen, nicht gesetzt); beurteilt wurde das obere Ende`});
    if (sp_.nordsektor_strittig)
      befunde.push({art:"gelb", koerper:ke.id, regel:"Solarpflicht",
        text:"Je nach Lesart des Nordsektors (§ 2 Abs. 4) fällt das Ergebnis unterschiedlich aus."});
  }
  if (!baufenster)
    befunde.push({art:"gelb", regel:"Baugrenze", text:"kein Baufenster hinterlegt — geprüft wurde nur gegen die Flurstücksgrenze"});

  const hoeheOkff = variante.baukoerper.reduce((m, k) => Math.max(m, okffJS(k)), 0);
  const gk = gebaeudeklasseJS(hoeheOkff, variante.nutzungseinheit_max_m2);
  if (variante.baukoerper.some(dachraumJS))
    gk.vorbehalt = (gk.vorbehalt ? gk.vorbehalt + "; " : "") + "Dachgeschoss als Aufenthaltsraum möglich angenommen (Dachaufbau ab 2,20 m, § 46 Abs. 1 BauO NRW) — die Höhe misst ab seinem Fußboden";
  befunde.push({art:"hinweis", regel:"Solarpflicht", text:SOLAR_ORTSRECHT, immer:true});

  const erschliessung = [];
  let erschGrundflaeche = 0, erschGeschossflaeche = 0;
  const ringVonKoerper = Object.fromEntries(koerper.map(k => [k.id, k.ring]));
  for (const e of ERSCHLIESSUNG) {
    let traeger = null;
    for (const k of koerper)
      if (polygonInPolygon(e.ring_lokal, ringVonKoerper[k.id])) { traeger = k; break; }
    const a = flaeche(e.ring_lokal);
    erschGrundflaeche += a;
    if (traeger === null)
      befunde.push({art:"gelb", regel:"Erschließung", text:`${e.id} (${e.art}) liegt nicht vollständig in einem Baukörper — Fläche nicht zugeordnet`});
    else
      erschGeschossflaeche += a * traeger.geschosse;
    erschliessung.push({...e, flaeche_m2: a, koerper: traeger ? traeger.id : null,
      geschosse: traeger ? traeger.geschosse : null,
      dach_m: traeger ? traeger.hoehe_m : null,
      gelaende_m_nhn: traeger ? traeger.gelaende_m_nhn : KONTEXT.bezugspunkt.gelaende_m_nhn});
  }
  if (!erschliessung.length && koerper.some(k => k.geschosse >= 2))
    befunde.push({art:"gelb", regel:"Erschließung", text:"keine Erschließung hinterlegt — Treppenhaus und Schachtzonen fehlen in der Flächenrechnung; die nutzbare Fläche ist damit zu hoch angesetzt (DR-0015 15.2: gesetzt, nicht hergeleitet)"});

  return {
    koerper, befunde, erschliessung, gebaeudeklasse: gk,
    ampel: ampelAus(befunde),
    kennzahlen: {
      grundstueck_m2: grundstueck,
      grundflaeche_m2: r2(grundflaecheGesamt),
      grz: r2(grz, 3),
      grz_ii: r2(grzII, 3),
      bestand: bestandKz,
      anrechenbare_flaechen_m2: anrechenbar,
      geschossflaeche_m2: r2(geschossflaecheGesamt),
      gfz: r2(gfz, 3),
      bgf_m2: r2(bgfGesamt),
      brutto_rauminhalt_m3: r2(summe("volumen_m3")),
      hoehe_max_m: r2(hoehe_max, 2),
      firsthoehe_max_m: r2(first_max, 2),
      huellflaeche_m2: r2(koerper.reduce((x,k)=>x+k.huelle.huellflaeche_m2,0), 1),
      umbautes_volumen_m3: r2(koerper.reduce((x,k)=>x+k.huelle.volumen_m3,0), 1),
      a_v_je_m: koerper.reduce((x,k)=>x+k.huelle.volumen_m3,0) > 0
        ? r2(koerper.reduce((x,k)=>x+k.huelle.huellflaeche_m2,0)
             / koerper.reduce((x,k)=>x+k.huelle.volumen_m3,0), 4) : null,
      dachflaeche_brutto_geneigt_m2: r2(koerper.reduce((x,k)=>x+k.dach.brutto_geneigt_m2,0), 1),
      dachflaeche_brutto_projiziert_m2: r2(koerper.reduce((x,k)=>x+k.dach.brutto_projiziert_m2,0), 1),
      gebaeudehoehe_max_m: r2(gh_max, 2),
      kontext_hoehe_median_m: st.hoehe_median_praegend_m ?? st.hoehe_median_m ?? null,
      kontext_hoehe_max_m: kontextMax ?? null,
      hoehe_zu_kontext: (st.hoehe_median_praegend_m ?? st.hoehe_median_m)
        ? r2(hoehe_max / (st.hoehe_median_praegend_m ?? st.hoehe_median_m), 2) : null,
      hoehe_okff_m: r2(hoeheOkff, 2),
      gebaeudeklasse: gk.klasse,
      erschliessungsflaeche_m2: r2(erschGrundflaeche),
      erschliessung_geschossflaeche_m2: r2(erschGeschossflaeche),
      erschliessung_anteil_gf: geschossflaecheGesamt ? r2(erschGeschossflaeche / geschossflaecheGesamt, 3) : null,
      flaechenmethode
    }
  };
}

/* ------------------------------------------------------------------ *
 * 3D
 * ------------------------------------------------------------------ */
const NULLHOEHE = KONTEXT.bezugspunkt.gelaende_m_nhn;

// >>> GELAENDE-JS ANFANG
// Gelände unter dem Luftbild (11.12.2026, Gründer: „die Gebäude fliegen über
// der Karte“). Bis dahin lag das Luftbild als flache Ebene auf z = 0, der Höhe
// des Bezugspunkts, und jeder Körper auf seinem eigenen Gelände: am Hang
// schwebten die Häuser bergauf und versanken bergab (Demo bis −4,7/+3,0 m).
// Jetzt liegt das Bild auf einem Netz aus dem DGM in KONTEXT.gelaende, und
// Grenze, Baufenster und Umrisse folgen ihm. Die Körper bleiben, wo sie sind:
// ihre Höhen sind Messwerte. Block 188 hält Fuß und Gelände zusammen.
const GELAENDE_GITTER = (() => {
  const punkte = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  const r = +((KONTEXT.gelaende && KONTEXT.gelaende.raster_m) || 0);
  if (!punkte.length || !(r > 0)) return null;
  const z = new Map();
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const p of punkte) {
    z.set(Math.round(p.x / r) + "," + Math.round(p.y / r), +p.z);
    x0 = Math.min(x0, p.x); y0 = Math.min(y0, p.y); x1 = Math.max(x1, p.x); y1 = Math.max(y1, p.y);
  }
  return {r, z, x0, y0, x1, y1};
})();
// Höhe über NN an (x, y): bilinear im DGM-Raster; außerhalb des Rasters die
// Randhöhe (eingeklemmt), in einer Lücke der nächste vorhandene Eckpunkt.
// Ohne DGM: null.
function gelaendeAn(x, y) {
  const g = GELAENDE_GITTER;
  if (!g) return null;
  const cx = Math.min(Math.max(x, g.x0), g.x1), cy = Math.min(Math.max(y, g.y0), g.y1);
  const i = Math.floor(cx / g.r + 1e-9), j = Math.floor(cy / g.r + 1e-9);
  const tx = cx / g.r - i, ty = cy / g.r - j;
  const ecke = (a, b) => g.z.get((i + a) + "," + (j + b));
  const w = [[ecke(0,0), (1-tx)*(1-ty)], [ecke(1,0), tx*(1-ty)], [ecke(0,1), (1-tx)*ty], [ecke(1,1), tx*ty]];
  const da = w.filter(([v]) => v !== undefined);
  if (!da.length) {
    let best = null, d = Infinity;
    for (const [k, v] of g.z) { const [a, b] = k.split(",").map(Number);
      const e = Math.hypot(a*g.r - cx, b*g.r - cy); if (e < d) { d = e; best = v; } }
    return best;
  }
  const summe = da.reduce((s, [, f]) => s + f, 0);
  return summe > 1e-12 ? da.reduce((s, [v, f]) => s + v*f, 0) / summe : da[0][0];
}
// z über dem Bezugspunkt am Boden, mit kleinem Abstand gegen Flimmern.
const amBoden = (x, y, ab) => {
  const h = gelaendeAn(x, y);
  return (h === null ? 0 : h - NULLHOEHE) + (ab || 0);
};
// Linienzug am Boden: verdichtet auf das halbe Raster, damit er über Kuppen
// nicht im Gelände verschwindet, und mit einem Punkt auf jeder Rasterlinie,
// die er kreuzt: dort knickt das Gelände (Böschung), und eine Sehne über den
// Knick lag darunter (Block 197, Gründer 13.12.2026).
function bodenPfad(punkte, ab) {
  const r = GELAENDE_GITTER ? GELAENDE_GITTER.r : Infinity, schritt = r / 2;
  const raus = [];
  for (let k = 0; k < punkte.length; k++) {
    const a = punkte[k], b = punkte[k + 1];
    raus.push([a[0], a[1], amBoden(a[0], a[1], ab)]);
    if (!b) break;
    const n = Math.min(200, Math.floor(Math.hypot(b[0]-a[0], b[1]-a[1]) / schritt));
    const ts = [];
    for (let t = 1; t <= n; t++) ts.push(t / (n + 1));
    if (isFinite(r)) for (const ax of [0, 1]) {
      const p0 = a[ax], p1 = b[ax];
      if (Math.abs(p1 - p0) < 1e-9) continue;
      const lo = Math.min(p0, p1), hi = Math.max(p0, p1);
      for (let m = Math.floor(lo / r) + 1, z = 0; m * r < hi && z < 200; m++, z++) ts.push((m * r - p0) / (p1 - p0));
    }
    ts.sort((u, v) => u - v);
    let vorher = 0;
    for (const t of ts) {
      if (t <= vorher + 1e-6 || t >= 1 - 1e-6) continue;
      vorher = t;
      const x = a[0] + (b[0]-a[0])*t, y = a[1] + (b[1]-a[1])*t;
      raus.push([x, y, amBoden(x, y, ab)]);
    }
  }
  return raus;
}
// Netz einer Luftbildkachel auf dem Gelände: Gitter im Rasterabstand über die
// Kachel, Texturkoordinate u von West nach Ost, v von Nord (0) nach Süd (1) —
// wie das Bild vom Dienst kommt (erste Zeile = Norden).
function gelaendeNetz(bounds, ab) {
  const [w, s, o, n] = bounds;
  // Knoten auf den Linien des DGM-Rasters (Gründer 13.12.2026, Handy: Linien
  // um den Neubau verschwinden im Hang). Vorher begann das Gitter an der
  // Kachelkante; seine Dreiecke schnitten die Rasterzellen schräg und lagen
  // am Hang höher als das Gelände, auf dem die Linien liegen.
  const r = GELAENDE_GITTER ? GELAENDE_GITTER.r : Infinity;
  const linien = (a, b) => {
    const raus = [a];
    if (isFinite(r)) for (let k = Math.floor(a / r + 1e-9) + 1; k * r < b - 1e-6; k++) raus.push(k * r);
    raus.push(b);
    return raus;
  };
  const xs = linien(w, o), ys = linien(s, n), nx = xs.length - 1, ny = ys.length - 1;
  const pos = new Float32Array((nx+1)*(ny+1)*3), uv = new Float32Array((nx+1)*(ny+1)*2);
  let k = 0;
  for (let j = 0; j <= ny; j++) for (let i = 0; i <= nx; i++, k++) {
    const x = xs[i], y = ys[j];
    pos[3*k] = x; pos[3*k+1] = y; pos[3*k+2] = amBoden(x, y, ab || 0);
    uv[2*k] = (x - w) / (o - w); uv[2*k+1] = 1 - (y - s) / (n - s);
  }
  const idx = new Uint32Array(nx*ny*6);
  let m = 0;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const a = j*(nx+1) + i, b = a + 1, c = a + nx + 1, d = c + 1;
    idx.set([a, b, d, a, d, c], m); m += 6;
  }
  return {positions: pos, texCoords: uv, indices: idx, nx, ny};
}
// Das Netz trägt absolute Koordinaten; die eine Instanz steht im Ursprung.
const NETZ_URSPRUNG = [0, 0, 0];
// <<< GELAENDE-JS ENDE

let karte = null;

// Saum unter einer Bodenlinie (U0.2): dieselbe Linie, breiter, weiß mit
// SAUM_DECKUNG. Auf dem Luftbild ist der Hintergrund dann bekannt.
function saum(id, data, getPath, breite, minPx) {
  return new deck.PathLayer({
    id: id + "-saum", data, coordinateSystem: deck.COORDINATE_SYSTEM.CARTESIAN,
    widthUnits: "meters", widthMinPixels: minPx + 3, getPath,
    getColor: FARBE.saum_rgba, getWidth: breite + 0.4
  });
}
// Ohne Tiefenprüfung (Gründer 13.12.2026, dritter Handy-Blick: „funzt immer
// noch nicht“ — nach Block 197 und 200 lagen Maßkette, Grenze und die
// Maßzahl „4,08 m“ weiter im Hang). Nicht mehr Ebene für Ebene flicken:
// JEDE Linie am Boden bekommt ihren blassen Geist (bodenGeist), und JEDE
// Beschriftung steht über allem (oben). Beide werden in
// baueLayer gesammelt und als letzte eingereiht (Block 201).
const OHNE_TIEFE = { depthCompare: "always", depthWriteEnabled: false, depthTest: false };
const GEIST_DECKUNG = 110;
function bodenGeist(id, data, getPath, breite, getColor, updateTriggers) {
  const blass = f => (Array.isArray(f) ? f : [0, 0, 0]).slice(0, 3).concat([GEIST_DECKUNG]);
  return new deck.PathLayer({
    id: id + "-durch", data, coordinateSystem: deck.COORDINATE_SYSTEM.CARTESIAN,
    widthUnits: "meters", widthMinPixels: 1, getPath, getWidth: breite, pickable: false,
    parameters: OHNE_TIEFE,
    getColor: typeof getColor === "function" ? (d => blass(getColor(d))) : blass(getColor),
    updateTriggers: updateTriggers ? { getColor: updateTriggers } : undefined
  });
}
// Kontur um Beschriftungen über dem Luftbild (U0.2).
// P3 (Gründer 20.11.2026: Beschriftung am echten Objekt unleserlich): Saum
// schmaler, und alle Beschriftungen in EINER Kollisionsgruppe — was eine
// höher gereihte verdecken würde, entfällt (Bestand vor Rahmengebäude vor
// Nachbarn). Gesehen am Domkloster: 85 Bestandskörper, eine weiße Wolke.
const KONTUR = { fontSettings: { sdf: true }, outlineWidth: 4, outlineColor: FARBE.saum_rgba };
// Maße und Koten des Entwurfs (Block 196) hinter Bestand und Rahmengebäude:
// die sind der Vergleichswert (U5.3) und stehen sonst nirgends; die Maße des
// Entwurfs stehen auch links in der Steuerung. Vor den übrigen Nachbarn.
const RANG_BESCHRIFTUNG = { bestand: 3, rahmen: 2, kote: 1.6, mass: 1.4, nachbar: 1 };
// Entzerren statt deck.CollisionFilterExtension: Der Filter blendete in der
// schrägen Orbit-Ansicht ALLE Etiketten aus (gesehen am Domkloster). Hier:
// jede Beschriftung mit derselben Kamera auf den Bildschirm projiziert, nach
// Rang sortiert, und was eine schon gesetzte überdecken würde, entfällt.
const BESCHRIFTUNG_PX = { zeichen: 6.6, hoehe: 15, rand: 4 };
const ANSICHT = new deck.OrbitView({ orbitAxis: "Z", fovy: 45 });
let SICHT = null, LETZTES_ERGEBNIS = null, NEU_GEPLANT = false;
function entzerre(gruppen) {
  const st = document.getElementById("stage");
  const w = st ? st.clientWidth : 0, h = st ? st.clientHeight : 0;
  if (!SICHT || !w || !h) return gruppen.map(g => g.daten);
  const vp = ANSICHT.makeViewport({ width: w, height: h, viewState: SICHT });
  const kandidaten = [];
  gruppen.forEach((g, gi) => g.daten.forEach(d => {
    const p = vp.project(g.pos(d)), text = String(g.text(d));
    const bw = text.length * BESCHRIFTUNG_PX.zeichen + 2 * BESCHRIFTUNG_PX.rand, bh = BESCHRIFTUNG_PX.hoehe;
    kandidaten.push({ gi, d, rang: typeof g.rang === "function" ? g.rang(d) : g.rang,
      x0: p[0] - bw / 2, x1: p[0] + bw / 2, y0: p[1] - bh / 2, y1: p[1] + bh / 2,
      draussen: !(p[0] >= 0 && p[1] >= 0 && p[0] <= w && p[1] <= h) });
  }));
  kandidaten.sort((a, b) => b.rang - a.rang);
  const gesetzt = [], raus = gruppen.map(() => []);
  for (const k of kandidaten) {
    if (k.draussen || gesetzt.some(f => k.x0 < f.x1 && k.x1 > f.x0 && k.y0 < f.y1 && k.y1 > f.y0)) continue;
    gesetzt.push(k);
    raus[k.gi].push(k.d);
  }
  return raus;
}
function neuBeschriften() {
  if (NEU_GEPLANT) return;
  NEU_GEPLANT = true;
  requestAnimationFrame(() => {
    NEU_GEPLANT = false;
    if (karte && LETZTES_ERGEBNIS) karte.setProps({ layers: baueLayer(LETZTES_ERGEBNIS) });
  });
}
// Zeichensatz aus den Daten (U5.2, 16.11.2026): ohne `characterSet` nimmt
// deck.gl nur ASCII, und aus „Wohngebäude“ wurde „Wohngeb ude“. Jede
// Textebene trägt SCHRIFT; Block 121 sucht nach einer ohne.
const SCHRIFT = { characterSet: "auto" };

// Geländepunkte nur ohne Luftbild (U5.4) — eine Stelle für Ebene und Legende.
const zeigeGelaendepunkte = () =>
  !LUFTBILD && !!((KONTEXT.gelaende && KONTEXT.gelaende.punkte) || []).length;
// Geländepunkte: hell oben, dunkler unten — eine Stelle für Bild und Legende.
const gelaendeFarbe = t => [166 - 46*t, 176 - 44*t, 184 - 40*t];
// >>> LEGENDE-JS ANFANG (Block 135 führt diesen Teil mit node aus)
// U5.5 (16.11.2026): Die Legende zeigt, was im Bild ist, in den Farben des
// Bildes. Vorher standen feste Farbwerte im HTML, eine zweite Palette neben
// stil.DREI_D: „Kubatur“ war blau, während der Baukörper bei Rot rot war.
// Jetzt aus FARBE und dem Ergebnis; ein Eintrag nur, wenn die Ebene da ist.
// Name „Treppenhaus, Kern, Schacht“: Chat 01, 16.11.2026.
function legendeEintraege(ergebnis) {
  const raus = [];
  const bestand = ((KONTEXT.bestand || {}).gebaeude) || [];
  raus.push({farben: [FARBE.nachbar], text: "Nachbarbebauung"});
  // Chat 01, 21.11.2026: Gebäude ohne Körper im Netz fehlen nicht still.
  const fehlen = (typeof NETZ3D !== "undefined" && NETZ3D.nicht_gezeichnet) || [];
  if (fehlen.length)
    raus.push({farben: [], text: `${fehlen.length} Gebäude nicht gezeichnet `
      + `(ohne Höhe oder Netz) — sie verschatten und verdecken im Bild nichts`});
  // Backlog 205, Chat 01 22.11.2026: das schwebende Dach wird gesagt, nicht geschlossen.
  const unterDach = (typeof NETZ3D !== "undefined" && NETZ3D.wand_unter_dach) || [];
  if (unterDach.length)
    raus.push({farben: [], text: `${unterDach.length} Gebäude: Wand endet unter dem Dach `
      + `(Daten passen nicht zusammen)`});
  const rahmen = typeof hoehenrahmenText === "function" ? hoehenrahmenText() : null;
  if (rahmen) raus.push({farben: [], text: rahmen});
  if (bestand.length)
    raus.push({farben: [FARBE.bestand], text: istErsatz(ergebnis) ? "Bestand (Neubau: durchsichtig)" : "Bestand"});
  raus.push(ergebnis.ampel === "rot"
    ? {farben: [FARBE.entwurf_rot], text: "Kubatur — rot: Befund, siehe rechts"}
    : {farben: [FARBE.entwurf], text: "Kubatur"});
  raus.push({farben: [FARBE.grenze], text: "Grundstück"});
  if (REGELN.baufenster_lokal) raus.push({farben: [FARBE.baufenster], text: "Baufenster"});
  const flaechen = (ergebnis.koerper || []).flatMap(k => k.abstandsflaechen || []);
  if (flaechen.some(f => f.auf_grundstueck)) raus.push({farben: [FARBE.abstand_auf], text: "Abstandsflächen"});
  if (flaechen.some(f => !f.auf_grundstueck))
    raus.push({farben: [FARBE.abstand_ueber], text: "Abstandsfläche ragt über das Grundstück"});
  const auf = (ergebnis.erschliessung || []).filter(e => e.dach_m != null);
  if (auf.length) {
    const farben = [];
    if (auf.some(e => e.art !== "schachtzone")) farben.push(FARBE.erschliessung);
    if (auf.some(e => e.art === "schachtzone")) farben.push(FARBE.schachtzone);
    raus.push({farben, text: "Treppenhaus, Kern, Schacht"});
  }
  const gelaende = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  if (gelaende.length) raus.push(zeigeGelaendepunkte()
    ? {farben: [gelaendeFarbe(0), gelaendeFarbe(1)], text: "Gelände (DGM)"}
    : {farben: [], text: "Gelände (DGM): geht als Höhe in die Rechnung ein, über dem Luftbild nicht gezeichnet"});
  return raus;
}
const farbeCss = c => `rgb(${c[0]},${c[1]},${c[2]})`;
function legendeHtml(ergebnis) {
  return legendeEintraege(ergebnis).map(e =>
    `<span>${e.farben.map(c => `<i style="background:${farbeCss(c)}"></i>`).join("")}${e.text}</span>`).join("");
}
// <<< LEGENDE-JS ENDE
// >>> NACHBAR-JS ANFANG (Block 137 führt diesen Teil mit node aus)
// U5.3 (16.11.2026): Bei realer Dichte standen Hunderte Höhenzahlen im Bild
// (alle prägenden Gebäude; am Lauf des Gründers 356). Beschriftet werden
// jetzt die direkten Nachbarn — Umriss höchstens NAH_M von der
// Grundstücksgrenze — und das Gebäude, das den Höhenrahmen setzt (höchstes
// prägendes, Wert aus KONTEXT.statistik, von Python gerechnet; hier keine
// zweite Rechnung dafür). Gemessen am Lauf des Gründers: 10 m ergibt 8
// direkte Nachbarn, 15 m 13, 3 m 3. Die übrigen Höhen beim Überfahren.
// NAH_M ist eine Größe der Darstellung, keine Rechtsgröße: sie hat mit der
// Abstandsfläche nichts zu tun und geht in keine Zahl ein (Chat 01, 16.11.2026).
const NAH_M = 10;
function nachbarAbstand(n) {
  const g = KONTEXT.grundstueck.ring_lokal;
  return Math.min(abstandZuGrenze(n.ring_lokal, g), abstandZuGrenze(g, n.ring_lokal));
}
function setztHoehenrahmen(n) {
  const st = KONTEXT.statistik || {};
  return st.hoehe_max_praegend_m != null && n.hoehe_m != null
    && (n.grundflaeche_m2 || 0) >= (st.praegend_ab_m2 || 0)
    && Math.abs(n.hoehe_m - st.hoehe_max_praegend_m) < 0.05;
}
function beschrifteteNachbarn() {
  return (KONTEXT.nachbarbebauung || []).filter(n => n.hoehe_m != null
    && (setztHoehenrahmen(n) || nachbarAbstand(n) <= NAH_M));
}
function nachbarTipp(info) {
  // P3: Bestand beim Überfahren mit Nutzung und Höhe (die Beschriftung trägt nur die Höhe).
  if (info && info.layer && info.object && (info.layer.id === "bestand" || info.layer.id === "bestandsdaecher")) {
    const b = info.object.koerper;
    return {text: `${b.funktion || b.nutzungsbezeichnung || "Bestand"} · `
                  + (b.hoehe_m == null ? "Höhe unbekannt" : `${zahl(b.hoehe_m, 1)} m`)};
  }
  const n = info && info.layer && info.object
    ? (info.layer.id === "nachbarn" || info.layer.id === "nachbardaecher" ? info.object.koerper : null)
    : null;
  if (!n) return null;
  return {text: n.hoehe_m == null ? "Nachbargebäude · Höhe unbekannt" : `Nachbargebäude · ${zahl(n.hoehe_m, 1)} m`};
}
function hoehenrahmenText() {
  const st = KONTEXT.statistik || {};
  if (!(KONTEXT.nachbarbebauung || []).length) return null;
  const rahmen = st.hoehe_max_praegend_m != null
    ? `Höhenrahmen bis ${zahl(st.hoehe_max_praegend_m, 1)} m (höchstes prägendes Gebäude ab ${zahl(st.praegend_ab_m2 || 0)} m² Grundfläche, beschriftet)`
    : "Höhenrahmen nicht bestimmt";
  return `Höhenzahlen an den Nachbarn bis ${zahl(NAH_M)} m Abstand; ${rahmen}; übrige Höhen beim Überfahren`;
}
// <<< NACHBAR-JS ENDE
// >>> MASSKETTE-JS ANFANG
// Maßketten und Koten am Körper (Postfach thema-kubatur-design an Bauen,
// 11.12.2026). Nur Darstellung: die Länge ist die Kante des Rings, den auch
// kennzahlen.py rechnet, die Kote ist traufhoehe_m_nhn/firsthoehe_m_nhn aus
// rechneVariante. Block 196 hält beides gegen die Eingabe (Breite, Tiefe,
// Geschosse) und gegen kennzahlen.py.
const MASS_ABSTAND_M = 1.5, MASS_STRICH_M = 0.5, MASS_MIN_M = 0.5;
function massketten(ring, abstand) {
  const d = abstand === undefined ? MASS_ABSTAND_M : abstand, n = ring.length;
  let a2 = 0;
  for (let i = 0; i < n; i++) { const p = ring[i], q = ring[(i+1) % n]; a2 += p[0]*q[1] - q[0]*p[1]; }
  const s = a2 >= 0 ? 1 : -1;            // gegen den Uhrzeigersinn: außen liegt rechts der Kante
  const raus = [];
  for (let i = 0; i < n; i++) {
    const p = ring[i], q = ring[(i+1) % n], dx = q[0]-p[0], dy = q[1]-p[1], l = Math.hypot(dx, dy);
    if (l < MASS_MIN_M) continue;
    const nx = s*dy/l, ny = -s*dx/l, v = (pt, t) => [pt[0] + nx*t, pt[1] + ny*t];
    raus.push({ kante: i, laenge_m: l, text: zahl(l, 2) + " m",
      linie: [v(p, d), v(q, d)],
      striche: [[v(p, d - MASS_STRICH_M), v(p, d + MASS_STRICH_M)], [v(q, d - MASS_STRICH_M), v(q, d + MASS_STRICH_M)]],
      pos: v([(p[0]+q[0])/2, (p[1]+q[1])/2], d) });
  }
  return raus;
}
function koten(k) {
  const c = k.ring.reduce((a, p) => [a[0] + p[0]/k.ring.length, a[1] + p[1]/k.ring.length], [0, 0]);
  const t = +k.traufhoehe_m_nhn, f = +k.firsthoehe_m_nhn, raus = [];
  // Kürzel wie im Plan: OK Oberkante (Flachdach), TH Traufhöhe, FH Firsthöhe, in m ü. NHN.
  if (isFinite(t)) raus.push({ art: f > t + 0.005 ? "traufe" : "oberkante", wert_m_nhn: t, punkt: k.ring[0],
    text: (f > t + 0.005 ? "TH " : "OK ") + zahl(t, 2) });
  if (isFinite(f) && f > t + 0.005)
    raus.push({ art: "first", wert_m_nhn: f, punkt: c, text: "FH " + zahl(f, 2) });
  return raus;
}
// <<< MASSKETTE-JS ENDE
// Bild ohne Entwurf (Gründer 11.12.2026): diese Ebenen gehören zum Entwurf.
// Grenze, Baufenster, Bestand und Nachbarn bleiben. Block 189 zählt die Ebenen
// einer echten Seite mit und ohne.
const ENTWURF_EBENEN = new Set(["kubatur", "dach", "dachkanten", "giebel", "giebelkanten",
  "abstandsflaechen", "abstandsrand", "abstandsrand-durch", "abstandsflaechen-durch", "erschliessung", "erschliessungslabel",
  "massketten", "massketten-durch", "masszahlen", "koten"]);
let OHNE_ENTWURF = false;
function baueLayer(ergebnis) {
  LETZTES_ERGEBNIS = ergebnis;
  const CS = deck.COORDINATE_SYSTEM.CARTESIAN;
  const geister = [];   // bodenGeist je Bodenlinie, ganz zum Schluss
  const oben = [];      // Beschriftungen des Entwurfs, nach den Geistern
  const gelaende = (KONTEXT.gelaende && KONTEXT.gelaende.punkte) || [];
  const zSpanne = gelaende.length
    ? [Math.min(...gelaende.map(p => p.z)), Math.max(...gelaende.map(p => p.z))] : [0, 1];
  const layer = [];
  // U5.4 (16.11.2026): Über dem Luftbild sahen die Geländepunkte aus wie
  // Staub. Mit Luftbild werden sie nicht gezeichnet; gerechnet wird mit dem
  // Gelände weiter (hoehenbezugJS, wandGelaendeZuschlag, gelaendeUnter lesen
  // KONTEXT.gelaende, nicht diese Ebene), und die Legende sagt es.
  if (zeigeGelaendepunkte()) layer.push(new deck.PointCloudLayer({
    id: "gelaende", data: gelaende, coordinateSystem: CS, pointSize: 1.8,
    getPosition: p => [p.x, p.y, p.z - NULLHOEHE],
    getColor: p => gelaendeFarbe((p.z - zSpanne[0]) / Math.max(zSpanne[1] - zSpanne[0], 0.01))
  }));
  // Ein Luftbild auf dem Gelände (oder flach ohne DGM), `ab` m darunter.
  const luftbildEbene = (id, bild, bounds, ab) => {
    if (!GELAENDE_GITTER) {
      const [w, s, o, n] = bounds;
      return new deck.BitmapLayer({id, image: bild, coordinateSystem: CS, opacity: 0.85,
        bounds: [[w, s, -ab], [w, n, -ab], [o, n, -ab], [o, s, -ab]]});
    }
    const netz = gelaendeNetz(bounds, -ab);
    return new deck.SimpleMeshLayer({
      id, data: [0], coordinateSystem: CS, opacity: 0.85, material: false,
      mesh: {attributes: {POSITION: {value: netz.positions, size: 3},
                          TEXCOORD_0: {value: netz.texCoords, size: 2}},
             indices: {value: netz.indices, size: 1}},
      texture: bild, getPosition: NETZ_URSPRUNG
    });
  };
  // Mehr Karte (Gründer 11.12.2026: „damit alle Gebäude auf einer Karte
  // stehen“): das Übersichtsbild des Anflugs (1 km, 1 m je Pixel, schon im
  // Gebietscache) liegt 15 cm unter den Detailkacheln und reicht über den
  // Umkreis der Nachbarn (250 m). Kein neuer Abruf, kein neuer Datenfluss.
  if (LUFTBILD && LUFTBILD.uebersicht)
    layer.push(luftbildEbene("luftbild-uebersicht", LUFTBILD.uebersicht.bild, LUFTBILD.uebersicht.bounds, 0.15));
  if (LUFTBILD) LUFTBILD.kacheln.forEach((k, i) => layer.push(luftbildEbene("luftbild-" + i, k.bild, k.bounds, 0)));
  layer.push(new deck.SolidPolygonLayer({
    id: "grundstueck", data: [KONTEXT.grundstueck], coordinateSystem: CS, extruded: false,
    getPolygon: d => d.ring_lokal.map(p => [p[0], p[1], amBoden(p[0], p[1], 0.12)]),
    getFillColor: FARBE.grundstueck_flaeche
  }));
  const grenzPfad = d => bodenPfad([...d.ring_lokal, d.ring_lokal[0]], 0.2);
  layer.push(saum("grenze", [KONTEXT.grundstueck], grenzPfad, 0.6, 2));
  layer.push(new deck.PathLayer({
    id: "grenze", data: [KONTEXT.grundstueck], coordinateSystem: CS, widthUnits: "meters", widthMinPixels: 2,
    getPath: grenzPfad,
    getColor: FARBE.grenze, getWidth: 0.6, ...muster("grenze")
  }));
  geister.push(bodenGeist("grenze", [KONTEXT.grundstueck], grenzPfad, 0.6, FARBE.grenze));
  if (REGELN.baufenster_lokal) {
    const fensterPfad = d => bodenPfad([...d, d[0]], 0.3);
    layer.push(saum("baufenster", [REGELN.baufenster_lokal], fensterPfad, 0.5, 2));
    layer.push(new deck.PathLayer({
      id: "baufenster", data: [REGELN.baufenster_lokal], coordinateSystem: CS,
      widthUnits: "meters", widthMinPixels: 2, getPath: fensterPfad,
      getColor: FARBE.baufenster, getWidth: 0.5, ...muster("baufenster")
    }));
    geister.push(bodenGeist("baufenster", [REGELN.baufenster_lokal], fensterPfad, 0.5, FARBE.baufenster));
  }
  if (ergebnis.erschliessung && ergebnis.erschliessung.length) {
    // Auf der Dachfläche eingezeichnet statt im Körper: innen wäre sie von der
    // Kubatur verdeckt. Sie fügt kein Volumen hinzu — die Höhe bleibt die des
    // Baukörpers.
    const auf = ergebnis.erschliessung.filter(e => e.dach_m != null);
    layer.push(new deck.SolidPolygonLayer({
      id: "erschliessung", data: auf, coordinateSystem: CS, extruded: false,
      getPolygon: d => d.ring_lokal.map(p => [p[0], p[1], d.gelaende_m_nhn - NULLHOEHE + d.dach_m + 0.06]),
      getFillColor: d => d.art === "schachtzone" ? FARBE.schachtzone : FARBE.erschliessung
    }));
    oben.push(new deck.TextLayer({
      id: "erschliessungslabel", parameters: OHNE_TIEFE, data: auf, coordinateSystem: CS,
      getPosition: d => {
        const c = d.ring_lokal.reduce((a, p) => [a[0]+p[0]/d.ring_lokal.length, a[1]+p[1]/d.ring_lokal.length], [0,0]);
        return [c[0], c[1], d.gelaende_m_nhn - NULLHOEHE + d.dach_m + 1.2];
      },
      getText: d => d.id, getSize: 10, getColor: FARBE.text_erschliessung, billboard: true, sizeUnits: "pixels",
      ...SCHRIFT
    }));
  }
  const nachbarwaende = netzTeile("nachbarn", KONTEXT.nachbarbebauung, "waende");
  const nachbardaecher = netzTeile("nachbarn", KONTEXT.nachbarbebauung, "daecher");
  layer.push(new deck.SolidPolygonLayer({
    id: "nachbarn", data: nachbarwaende, coordinateSystem: CS, extruded: false, _full3d: true,
    getPolygon: d => d.punkte, getFillColor: d => getoent(FARBE.nachbar, d.licht), material: true, pickable: true
  }));
  layer.push(new deck.PathLayer({
    id: "nachbarwandkanten", data: nachbarwaende, coordinateSystem: CS,
    getPath: kantenPfad, getColor: FARBE.nachbar_dachkante, getWidth: 0.05, widthMinPixels: 1
  }));
  if (nachbardaecher.length) {
    layer.push(new deck.SolidPolygonLayer({
      id: "nachbardaecher", data: nachbardaecher, coordinateSystem: CS, extruded: false, _full3d: true,
      getPolygon: d => d.punkte, getFillColor: FARBE.nachbar_dach, material: true, pickable: true
    }));
    layer.push(new deck.PathLayer({
      id: "nachbardachkanten", data: nachbardaecher, coordinateSystem: CS,
      getPath: kantenPfad, getColor: FARBE.nachbar_dachkante, getWidth: 0.08, widthMinPixels: 1
    }));
  }
  // --- Bestand auf dem eigenen Grundstueck -------------------------------
  // Eigene Ebene, nicht Nachbarschaft: Der Bestand gehoert nicht in den
  // Rahmen nach Paragraph 34, gegen den der Entwurf geprueft wird — aber er
  // muss zu sehen sein, denn an ihm haengt die Entscheidung anbauen,
  // zurueckbauen oder neu bauen. Warme Farbe, damit er weder mit der
  // Nachbarschaft (grau) noch mit dem Entwurf (Ampel) verwechselt wird.
  const bestand = ((KONTEXT.bestand || {}).gebaeude) || [];
  // LoD2 traegt die Hoehe, ALKIS die Funktion. Gepaart wurde in kontext.py
  // ueber die Flaeche; gezeichnet wird der Koerper, und ein ALKIS-Umriss nur
  // dann, wenn es zu ihm keinen Koerper gibt — sonst stuende jedes Haus
  // zweimal da.
  const bestandKoerper = bestand.filter(b => b.quelle === "lod2" && b.hoehe_m);
  const bestandOhneHoehe = bestand.filter(b => b.quelle === "alkis" && !b.lod2_id);
  // Neubau (U3): Der Bestand wird durchsichtig gezeichnet, mit Umriss am Boden
  // — nicht weg, damit sichtbar bleibt, was ersetzt würde.
  const ersatz = istErsatz(ergebnis);
  const bestandwaende = netzTeile("bestand", bestandKoerper, "waende");
  const bestandsdaecher = netzTeile("bestand", bestandKoerper, "daecher");
  if (bestandKoerper.length && ersatz) {
    layer.push(new deck.SolidPolygonLayer({
      id: "bestand", data: bestandwaende.concat(bestandsdaecher), coordinateSystem: CS, extruded: false, _full3d: true,
      getPolygon: d => d.punkte, getFillColor: d => getoent(FARBE.bestand_ersatz, d.licht), pickable: true
    }));
    const ersatzPfad = d => bodenPfad(d.ring_lokal.concat([d.ring_lokal[0]]), 0.3);
    layer.push(saum("bestandersatz", bestandKoerper, ersatzPfad, 0.3, 2));
    layer.push(new deck.PathLayer({
      id: "bestandersatz", data: bestandKoerper, coordinateSystem: CS, widthUnits: "meters",
      widthMinPixels: 2, getPath: ersatzPfad, getColor: FARBE.bestand_umriss, getWidth: 0.3
    }));
    geister.push(bodenGeist("bestandersatz", bestandKoerper, ersatzPfad, 0.3, FARBE.bestand_umriss));
  } else if (bestandKoerper.length) {
    layer.push(new deck.SolidPolygonLayer({
      id: "bestand", data: bestandwaende, coordinateSystem: CS, extruded: false, _full3d: true,
      getPolygon: d => d.punkte, getFillColor: d => getoent(FARBE.bestand, d.licht), material: true, pickable: true
    }));
    layer.push(new deck.PathLayer({
      id: "bestandwandkanten", data: bestandwaende, coordinateSystem: CS,
      getPath: kantenPfad, getColor: FARBE.bestand_dachkante, getWidth: 0.05, widthMinPixels: 1
    }));
    if (bestandsdaecher.length) {
      layer.push(new deck.SolidPolygonLayer({
        id: "bestandsdaecher", data: bestandsdaecher, coordinateSystem: CS, extruded: false, _full3d: true,
        getPolygon: d => d.punkte, getFillColor: FARBE.bestand_dach, material: true, pickable: true
      }));
      layer.push(new deck.PathLayer({
        id: "bestandsdachkanten", data: bestandsdaecher, coordinateSystem: CS,
        getPath: kantenPfad, getColor: FARBE.bestand_dachkante, getWidth: 0.08, widthMinPixels: 1
      }));
    }
  }
  if (bestandOhneHoehe.length) {
    // Ohne LoD2 gibt es nur den Umriss. Er wird flach gezeichnet und nicht
    // auf eine angenommene Hoehe hochgezogen: eine geratene Hoehe saehe aus
    // wie eine gemessene.
    const umrissPfad = d => bodenPfad(d.ring_lokal.concat([d.ring_lokal[0]]), 0.3);
    layer.push(saum("bestandumriss", bestandOhneHoehe, umrissPfad, 0.3, 2));
    layer.push(new deck.PathLayer({
      id: "bestandumriss", data: bestandOhneHoehe, coordinateSystem: CS,
      getPath: umrissPfad,
      getColor: FARBE.bestand_umriss, getWidth: 0.3, widthMinPixels: 2
    }));
    geister.push(bodenGeist("bestandumriss", bestandOhneHoehe, umrissPfad, 0.3, FARBE.bestand_umriss));
  }
  // P3: Bestand und Nachbarn in einem Zug entzerrt (entzerre), der Bestand
  // zuerst. Die Etikette trägt nur die Höhe; Nutzung beim Überfahren.
  const mitte = (d, hoehe) => {
    const c = d.ring_lokal.reduce((a, p) => [a[0]+p[0]/d.ring_lokal.length, a[1]+p[1]/d.ring_lokal.length], [0,0]);
    return [c[0], c[1], d.gelaende_m_nhn - NULLHOEHE + (hoehe || 0) + 1.5];
  };
  const bestandText = d => d.hoehe_m ? zahl(d.hoehe_m, 1) + " m" : "Höhe ?";
  const nachbarText = d => zahl(d.hoehe_m, 1) + " m";
  // U5.3: nur die direkten Nachbarn und das Gebäude, das den Höhenrahmen setzt.
  const masse = ergebnis.koerper.flatMap(k => massketten(k.ring));
  const kotenDaten = ergebnis.koerper.flatMap(koten);
  const masseOrt = d => [d.pos[0], d.pos[1], amBoden(d.pos[0], d.pos[1], 0.6)];
  const koteOrt = d => [d.punkt[0], d.punkt[1], d.wert_m_nhn - NULLHOEHE + 1.2];
  const koteText = d => "▼ " + d.text;
  const entwurfDa = !OHNE_ENTWURF;
  const [bestandBeschriftet, beschriftet, masseBeschriftet, kotenBeschriftet] = entzerre([
    { daten: bestandKoerper.concat(bestandOhneHoehe), pos: d => mitte(d, d.hoehe_m), text: bestandText,
      rang: RANG_BESCHRIFTUNG.bestand },
    { daten: beschrifteteNachbarn(), pos: d => mitte(d, d.hoehe_m), text: nachbarText,
      rang: d => setztHoehenrahmen(d) ? RANG_BESCHRIFTUNG.rahmen : RANG_BESCHRIFTUNG.nachbar },
    { daten: entwurfDa ? masse : [], pos: masseOrt, text: d => d.text, rang: RANG_BESCHRIFTUNG.mass },
    { daten: entwurfDa ? kotenDaten : [], pos: koteOrt, text: koteText, rang: RANG_BESCHRIFTUNG.kote },
  ]);
  if (bestandBeschriftet.length) {
    oben.push(new deck.TextLayer({
      id: "bestandlabel", parameters: OHNE_TIEFE, data: bestandBeschriftet, coordinateSystem: CS,
      getPosition: d => mitte(d, d.hoehe_m), getText: bestandText,
      getSize: 12, getColor: FARBE.text_bestand, billboard: true, sizeUnits: "pixels", ...KONTUR, ...SCHRIFT
    }));
  }
  oben.push(new deck.TextLayer({
    id: "nachbarhoehen", parameters: OHNE_TIEFE, data: beschriftet, coordinateSystem: CS,
    getPosition: d => mitte(d, d.hoehe_m), getText: nachbarText, getSize: 12, getColor: FARBE.text_nachbar,
    billboard: true, sizeUnits: "pixels", ...KONTUR, ...SCHRIFT
  }));
  const flaechen = ergebnis.koerper.flatMap(k => k.abstandsflaechen || []);
  if (flaechen.length) layer.push(new deck.SolidPolygonLayer({
    id: "abstandsflaechen", data: flaechen, coordinateSystem: CS, extruded: false,
    getPolygon: d => d.polygon.map(p => [p[0], p[1], amBoden(p[0], p[1], 0.2)]),   // über der Grundstücksfläche
    getFillColor: d => d.auf_grundstueck ? FARBE.abstand_auf_flaeche : FARBE.abstand_ueber_flaeche,
    updateTriggers: { getFillColor: [flaechen.map(f => f.auf_grundstueck).join()] }
  }));
  // Die Fläche liegt auf dem Boden und kann von Gelände oder Körpern davor
  // verdeckt werden (Gründer 13.12.2026, zweiter Handy-Blick: „der Hang
  // verdeckt Linien und Felder“): derselbe Trick wie beim Rand, blass und
  // ohne Tiefenprüfung als letzte Ebene.
  let flaecheDurch = null;
  if (flaechen.length) flaecheDurch = new deck.SolidPolygonLayer({
    id: "abstandsflaechen-durch", data: flaechen, coordinateSystem: CS, extruded: false, pickable: false,
    parameters: OHNE_TIEFE,
    getPolygon: d => d.polygon.map(p => [p[0], p[1], amBoden(p[0], p[1], 0.2)]),
    getFillColor: d => (d.auf_grundstueck ? FARBE.abstand_auf_flaeche : FARBE.abstand_ueber_flaeche)
      .slice(0, 3).concat([36]),
    updateTriggers: { getFillColor: [flaechen.map(f => f.auf_grundstueck).join()] }
  });
  // Rand der Abstandsflächen (U0.2): eine Tönung allein ist auf dem Luftbild
  // nicht zu sehen; der Rand mit Saum ist es.
  if (flaechen.length) {
    const randPfad = d => bodenPfad(d.polygon.concat([d.polygon[0]]), 0.25);
    // Der Rand liegt auf dem Boden; Bestand und Nachbarn davor verdecken ihn
    // (Gründer 13.12.2026, Handy: „Linien verschwinden“ — nach dem Fix am Hang
    // blieb das Verdecken durch Körper). Zweiter Strich ohne Tiefenprüfung,
    // blass, als LETZTE Ebene: der verdeckte Teil bleibt als Geist lesbar.
    geister.push(bodenGeist("abstandsrand", flaechen, randPfad, 0.25,
      d => d.auf_grundstueck ? FARBE.abstand_auf : FARBE.abstand_ueber,
      [flaechen.map(f => f.auf_grundstueck).join()]));
    layer.push(saum("abstandsrand", flaechen, randPfad, 0.25, 1));
    layer.push(new deck.PathLayer({
      id: "abstandsrand", data: flaechen, coordinateSystem: CS, widthUnits: "meters",
      widthMinPixels: 1, getPath: randPfad, getWidth: 0.25,
      getColor: d => d.auf_grundstueck ? FARBE.abstand_auf : FARBE.abstand_ueber,
      updateTriggers: { getColor: [flaechen.map(f => f.auf_grundstueck).join()] }
    }));
  }
  layer.push(new deck.SolidPolygonLayer({
    id: "kubatur", data: ergebnis.koerper, coordinateSystem: CS, extruded: true, wireframe: true,
    getPolygon: d => d.ring.map(p => [p[0], p[1], d.gelaende_m_nhn - NULLHOEHE]),
    getElevation: d => d.hoehe_m,
    getFillColor: () => ergebnis.ampel === "rot" ? FARBE.entwurf_rot : FARBE.entwurf,
    material: true, updateTriggers: { getFillColor: [ergebnis.ampel] }
  }));
  // Dachflaechen als eigene Ebene ueber dem Koerper. Die Kubatur bleibt ein
  // extrudierter Grundriss bis zur TRAUFE — das Dach sitzt darauf, statt den
  // Koerper hoeherzuziehen. So bleibt sichtbar, was Wand ist und was Dach,
  // und die Abstandsflaechen, die an der Wandhoehe haengen, stimmen mit dem
  // Bild ueberein.
  const dachflaechen = ergebnis.koerper.flatMap(k =>
    ((k.dach && k.dach.geometrie) || []).map((punkte, i) => ({
      punkte, koerper: k.id, nummer: i,
      basis: k.gelaende_m_nhn - NULLHOEHE,
      azimut: (k.dach.teile[i] || {}).azimut_grad
    })));
  // Giebel zwischen Traufe und Dach (dachGiebel), in der Farbe des Körpers.
  const giebelflaechen = ergebnis.koerper.flatMap(k =>
    ((k.dach && k.dach.giebel) || []).map(punkte => ({
      punkte, koerper: k.id, basis: k.gelaende_m_nhn - NULLHOEHE
    })));
  if (giebelflaechen.length) {
    layer.push(new deck.SolidPolygonLayer({
      id: "giebel", data: giebelflaechen, coordinateSystem: CS, extruded: false, _full3d: true,
      getPolygon: d => d.punkte.map(q => [q[0], q[1], d.basis + q[2]]),
      getFillColor: () => ergebnis.ampel === "rot" ? FARBE.entwurf_rot : FARBE.entwurf,
      material: true, updateTriggers: { getFillColor: [ergebnis.ampel] }
    }));
    layer.push(new deck.PathLayer({
      id: "giebelkanten", data: giebelflaechen, coordinateSystem: CS,
      getPath: d => d.punkte.concat([d.punkte[0]]).map(q => [q[0], q[1], d.basis + q[2]]),
      getColor: FARBE.dachkante, getWidth: 0.12, widthMinPixels: 1
    }));
  }
  if (dachflaechen.length) {
    layer.push(new deck.SolidPolygonLayer({
      id: "dach", data: dachflaechen, coordinateSystem: CS, extruded: false, _full3d: true,
      getPolygon: d => d.punkte.map(q => [q[0], q[1], d.basis + q[2]]),
      // Nach Sueden geneigte Flaechen waermer einfaerben: das ist die Seite,
      // auf der die Solarpflicht erfuellt wird. Reine Lesehilfe, keine Aussage
      // ueber Ertrag (DR-0028).
      // Nordflaechen zaehlen fuer die Solarpflicht nicht mit (§ 2 Abs. 4) —
      // sie sind kuehl und gedeckt. Die uebrigen werden zur Suedlage hin
      // waermer. Lesehilfe, keine Aussage ueber Ertrag (DR-0028).
      getFillColor: d => {
        if (d.azimut == null) return FARBE.dach_ohne_richtung;
        if (spZeigtNachNorden(d.azimut)) return FARBE.dach_nord;
        const abw = Math.abs(((d.azimut - 180) % 360 + 540) % 360 - 180);
        const n = Math.max(0, 1 - abw / 112.5);
        return [Math.round(150 + 85*n), Math.round(130 - 10*n), Math.round(100 - 60*n)];
      },
      material: true, wireframe: true,
      updateTriggers: { getFillColor: [ergebnis.ampel] }
    }));
    layer.push(new deck.PathLayer({
      id: "dachkanten", data: dachflaechen, coordinateSystem: CS,
      getPath: d => d.punkte.concat([d.punkte[0]]).map(q => [q[0], q[1], d.basis + q[2]]),
      getColor: FARBE.dachkante, getWidth: 0.12, widthMinPixels: 1
    }));
  }
  // Maßketten am Boden, außen vor jeder Kante; Koten an der Traufecke und
  // über dem First (MASSKETTE-JS).
  if (masse.length) {
    const strecken = masse.flatMap(m => [m.linie].concat(m.striche));
    // verdichtet wie Grenze und Abstandsrand (bodenPfad): zwei Punkte allein
    // spannten die Kette über den Hang, mittendrin lag sie im Gelände.
    const massPfad = d => bodenPfad(d, 0.3);
    // Saum wie am Abstandsrand: die Linie in fg allein verschwindet im Dunkeln.
    layer.push(saum("massketten", strecken, massPfad, 0.08, 1));
    layer.push(new deck.PathLayer({
      id: "massketten", data: strecken, coordinateSystem: CS, widthUnits: "meters", widthMinPixels: 1,
      getPath: massPfad, getWidth: 0.08, getColor: FARBE.grenze
    }));
    geister.push(bodenGeist("massketten", strecken, massPfad, 0.08, FARBE.grenze));
    oben.push(new deck.TextLayer({
      id: "masszahlen", parameters: OHNE_TIEFE, data: masseBeschriftet, coordinateSystem: CS,
      getPosition: masseOrt, getText: d => d.text,
      getSize: 11, getColor: FARBE.grenze, billboard: true, sizeUnits: "pixels", ...KONTUR, ...SCHRIFT
    }));
  }
  if (kotenDaten.length) oben.push(new deck.TextLayer({
    id: "koten", parameters: OHNE_TIEFE, data: kotenBeschriftet, coordinateSystem: CS,
    getPosition: koteOrt, getText: koteText,
    getSize: 11, getColor: FARBE.grenze, billboard: true, sizeUnits: "pixels", ...KONTUR, ...SCHRIFT
  }));
  if (flaecheDurch) layer.push(flaecheDurch);
  layer.push(...geister, ...oben);
  return OHNE_ENTWURF ? layer.filter(l => !ENTWURF_EBENEN.has(l.id.replace(/-saum$/, ""))) : layer;
}

// >>> BILD-JS ANFANG
// R3 (Chat 01, 20.11.2026, § 5): Das Bild entsteht HIER, im Browser, aus der
// Leinwand, die deck.gl schon gezeichnet hat — kein Abruf, kein Server.
// Darunter ein Band, Teil des Bildes: mindestens 12 px in der Ausgabegröße,
// am erfundenen Datensatz mindestens 2,5 % der Bildhöhe (DR-0027 Nachtrag II
// Ziff. 4), Schwarz auf Weiß aus stil.DRUCK (D4, 21 : 1). Dateiname ohne
// Anschrift, Flurstück und Lage, vom Server gesetzt (Tag der Auskunft,
// BEISPIEL_ am Demo). Derselbe Wortlaut steht im Textfeld der PNG (iTXt
// „Description“, UTF-8 — tEXt kann den Gedankenstrich nicht).
function bildVermerkZeilen() {
  const zeilen = [];
  if (BILD_VERMERK.demo) zeilen.push(BILD_VERMERK.demo);
  zeilen.push(BILD_VERMERK.zeile1);
  if (OHNE_ENTWURF) zeilen.push(BILD_VERMERK.ohne_entwurf);
  const lb = document.getElementById("luftbild-quelle");
  if (LUFTBILD && lb && lb.textContent.trim()) zeilen.push(lb.textContent.trim());
  zeilen.push(BILD_VERMERK.quellen);
  return zeilen;
}
function bildUmbrechen(ctx, text, breite) {
  const woerter = text.split(" "), raus = [];
  let z = "";
  for (const w of woerter) {
    const neu = z ? z + " " + w : w;
    if (z && ctx.measureText(neu).width > breite) { raus.push(z); z = w; } else z = neu;
  }
  if (z) raus.push(z);
  return raus;
}
function bildZusammensetzen(quelle, zeilen, dpr) {
  const stil = getComputedStyle(document.documentElement);
  // Das Band wie gedruckt (stil.DRUCK), unabhängig vom hellen oder dunklen Modus.
  const grund = BILD_VERMERK.grund, schrift = BILD_VERMERK.schrift;
  const px = Math.max(12, Math.round(13 * dpr), BILD_VERMERK.demo ? Math.ceil(0.025 * quelle.height) : 0), rand = Math.round(px * 0.8), zeile = Math.round(px * 1.35);
  const messen = document.createElement("canvas").getContext("2d");
  messen.font = px + "px " + (stil.getPropertyValue("--font").trim() || "sans-serif");
  const breit = quelle.width - 2 * rand;
  const gesetzt = zeilen.flatMap(t => bildUmbrechen(messen, t, breit));
  const band = 2 * rand + gesetzt.length * zeile;
  const bild = document.createElement("canvas");
  bild.width = quelle.width; bild.height = quelle.height + band;
  const ctx = bild.getContext("2d");
  ctx.fillStyle = grund; ctx.fillRect(0, 0, bild.width, bild.height);
  ctx.drawImage(quelle, 0, 0);
  ctx.fillStyle = BILD_VERMERK.linie; ctx.fillRect(0, quelle.height, bild.width, Math.max(1, Math.round(dpr)));
  ctx.fillStyle = schrift; ctx.font = messen.font; ctx.textBaseline = "top";
  gesetzt.forEach((t, i) => ctx.fillText(t, rand, quelle.height + rand + i * zeile));
  return {bild, px, band, zeilen: gesetzt};
}
let BILD_AUFTRAG = null;
function bildNachDemZeichnen() {
  if (!BILD_AUFTRAG) return;
  const auftrag = BILD_AUFTRAG; BILD_AUFTRAG = null;
  const leinwand = document.getElementById("szene");
  const dpr = window.devicePixelRatio || 1;
  const zeilen = bildVermerkZeilen();
  const fertig = bildZusammensetzen(leinwand, zeilen, dpr);
  fertig.text = zeilen.join("\n");
  const name = OHNE_ENTWURF ? BILD_VERMERK.datei_ohne_entwurf : BILD_VERMERK.datei;
  if (OHNE_ENTWURF) {
    // Nach dem Sichern zeigt die Seite wieder den Entwurf.
    OHNE_ENTWURF = false;
    if (karte && LETZTES_ERGEBNIS) karte.setProps({ layers: baueLayer(LETZTES_ERGEBNIS) });
  }
  auftrag(fertig, name);
}
// Ein iTXt-Block „Description“ hinter IHDR: Schlüssel, 0, Flagge 0, Verfahren 0,
// Sprache „de“, 0, übersetzter Schlüssel leer, 0, Text in UTF-8; CRC über Typ und Daten.
function bildMitText(blob, text) {
  return blob.arrayBuffer().then(puffer => {
    const png = new Uint8Array(puffer), enc = new TextEncoder();
    const daten = new Uint8Array([...enc.encode("Description"), 0, 0, 0, ...enc.encode("de"), 0, 0,
                                  ...enc.encode(text)]);
    const typ = enc.encode("iTXt");
    const tab = [];
    for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; tab[n] = c >>> 0; }
    let crc = 0xFFFFFFFF;
    for (const b of [...typ, ...daten]) crc = tab[(crc ^ b) & 0xFF] ^ (crc >>> 8);
    crc = (crc ^ 0xFFFFFFFF) >>> 0;
    const block = new Uint8Array(12 + daten.length), dv = new DataView(block.buffer);
    dv.setUint32(0, daten.length); block.set(typ, 4); block.set(daten, 8); dv.setUint32(8 + daten.length, crc);
    const nachIHDR = 8 + 12 + new DataView(puffer).getUint32(8);
    const raus = new Uint8Array(png.length + block.length);
    raus.set(png.subarray(0, nachIHDR), 0); raus.set(block, nachIHDR); raus.set(png.subarray(nachIHDR), nachIHDR + block.length);
    return new Blob([raus], {type: "image/png"});
  });
}
function bildSichern(auftrag, ohneEntwurf) {
  // Gelesen wird gleich nach dem nächsten Zeichnen (onAfterRender): dann ist
  // der Zeichenpuffer noch gültig, ohne ihn dauerhaft zu halten.
  BILD_AUFTRAG = auftrag || ((fertig, name) => fertig.bild.toBlob(roh => bildMitText(roh, fertig.text).then(blob => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }), "image/png"));
  OHNE_ENTWURF = !!ohneEntwurf;
  if (karte && OHNE_ENTWURF && LETZTES_ERGEBNIS) karte.setProps({ layers: baueLayer(LETZTES_ERGEBNIS) });
  if (karte) karte.redraw("bild");
}
// <<< BILD-JS ENDE

function start3d(ergebnis) {
  // Quellenhinweis mit Bildflugdatum vom Server; die Seite wartet nicht darauf.
  if (LUFTBILD && !start3d.quelle) {
    start3d.quelle = true;
    const q = document.getElementById("luftbild-quelle");
    if (q) {
      q.textContent = LUFTBILD.quelle;
      fetch(LUFTBILD.info).then(r => r.ok ? r.json() : null)
        .then(d => { if (d && d.hinweis) q.textContent = d.hinweis; }).catch(() => {});
    }
  }
  if (typeof deck === "undefined") {
    document.getElementById("hinweis").innerHTML =
      "<div><strong>deck.gl nicht geladen.</strong><br>Die Kennzahlen rechnen trotzdem — " +
      "für die 3D-Ansicht <code>vendor/deck.gl.min.js</code> ablegen (siehe vendor/HOLEN.md) " +
      "oder den Rechner ans Netz.</div>";
    return;
  }
  // P4: die Startansicht am Grundstück ausrichten (gut das Dreifache seiner
  // Ausdehnung, mindestens 80 m), nicht an der ganzen Nachbarschaft — am
  // Domkloster stand die Kamera sonst einen Kilometer weit weg.
  const gr = KONTEXT.grundstueck.ring_lokal;
  const spanne = Math.max(80, 3 * 2 * Math.max(...gr.map(p => Math.max(Math.abs(p[0]), Math.abs(p[1]))))) || 200;
  const stage = document.getElementById("stage");
  const canvas = document.createElement("canvas");
  canvas.id = "szene"; stage.appendChild(canvas);
  document.getElementById("hinweis").remove();
  let effekte = [];
  try {
    effekte = [new deck.LightingEffect({
      ambient: new deck.AmbientLight({ color: [255,255,255], intensity: 2.2 }),
      sonne: new deck.DirectionalLight({ color: [255,255,255], intensity: 1.3, direction: [-1.2, -0.8, -2.4] })
    })];
  } catch (e) { effekte = []; }
  SICHT = { target: [0, 0, 8], rotationX: 52, rotationOrbit: -28,
    zoom: Math.log2(Math.max(stage.clientWidth, 400) / spanne), minZoom: -4, maxZoom: 8 };
  karte = new deck.Deck({
    canvas, effects: effekte,
    views: [ANSICHT],
    initialViewState: SICHT,
    // P3: nach jeder Bewegung die Beschriftung neu entzerren (höchstens einmal je Bild).
    onViewStateChange: ({ viewState }) => { SICHT = viewState; neuBeschriften(); return viewState; },
    controller: true, layers: baueLayer(ergebnis), getTooltip: nachbarTipp,
    onAfterRender: bildNachDemZeichnen
  });
  const knopf = document.getElementById("bild-sichern");
  if (knopf) knopf.addEventListener("click", () => bildSichern());
  const ohne = document.getElementById("bild-ohne-entwurf");
  if (ohne) ohne.addEventListener("click", () => bildSichern(null, true));
}

/* ------------------------------------------------------------------ *
 * Oberflaeche
 * ------------------------------------------------------------------ */
const AMPEL_LABEL = { gruen: "grün", gelb: "gelb", rot: "rot" };
// >>> AMPELGRUND-JS ANFANG
// U5.1 (16.11.2026): Die Ampel nennt ihren Grund sofort, ohne Scrollen. Die
// Stufe kommt aus der Ampel selbst (sie ist der schwerste Befund) — keine
// eigene Rangfolge hier. Bei mehreren Befunden dieser Stufe „und N weitere“
// (DR-0032: die übrigen verschwinden nicht hinter dem einen).
// Wie kennzahlen.ampel_aus (Block 169 hält beide an einer Tabelle von Fällen).
function ampelAus(befunde) {
  return befunde.some(b => b.art === "rot") ? "rot" : (befunde.length ? "gelb" : "gruen");
}
function ampelGrund(e) {
  if (!e || e.ampel === "gruen") return null;
  const gleich = (e.befunde || []).filter(b => b.art === e.ampel);
  if (gleich.length) return {befund: gleich[0], weitere: gleich.length - 1};
  // #205 (d): gelb ohne gelben Befund — dann trägt ein Hinweis die Farbe, und
  // er wird genannt (sonst stand „gelb“ ohne Grund da).
  const hinweise = (e.befunde || []).filter(b => b.art === "hinweis");
  const h = hinweise.find(b => b.immer) || hinweise[0];
  return h ? {befund: h, weitere: hinweise.length - 1} : null;
}
// Grün ist nur erreichbar, wenn kein Befund bei jeder Variante kommt.
function gruenErreichbar(e) { return !((e && e.befunde) || []).some(b => b.immer); }
// #205 (d), Chat 01 21./22.11.2026, Lesart 1: was die Farbe trägt — aus dem
// Code erzeugt (Regeln aus kennzahlen.AMPEL_REGELN, Lagethemen aus
// lagechips.TITEL), sichtbar bei jeder Farbe.
function listeText(xs) {
  return xs.length < 2 ? xs.join("") : xs.slice(0, -1).join(", ") + " und " + xs[xs.length - 1];
}
function ampelSatz(e) {
  return `Die Farbe kommt aus diesen Prüfungen: ${AMPEL_REGELN.join(", ")}. `
    + `${listeText(LAGE_THEMEN)} stehen in den Lagehinweisen und sind hier nicht eingerechnet; `
    + `Denkmal und Altlasten sind nicht geprüft.`
    + (gruenErreichbar(e) ? "" : " Grün gibt es erst, wenn auch das Ortsrecht geprüft ist; das prüft der Dienst nicht.");
}
// Welche Kennzahl an welcher Regel hängt; die Regelnamen sind die der
// Befunde (Block 121 hält beide gegeneinander).
const KENNZAHL_REGEL = { grz: "GRZ", grz_ii: "GRZ II", gfz: "GFZ", gh: "Gebäudehöhe" };
// >>> AUSNUTZUNG-JS ANFANG
// Leitstand Schritt 2 (Postfach 11.12.2026, Maße der Designsession 12.12.):
// Balken gegen die Grenze. Die Grenze steht bei 83 % der Spur, die Füllung
// ist wert/grenze · 83 %, höchstens 100 % (ab 120 % am Spurende). Die Farbe
// folgt dem Befund der Zeile, das Wort steht immer daneben. Ohne Grenze kein
// Balken: dann sagt die Zeile darunter, warum (z. B. § 34).
const AUS_GRENZE_ANTEIL = 0.83;
// Welche Kennzahl gegen welche Grenze steht: dieselben Schlüssel wie die
// Karten (kpi) und KENNZAHL_REGEL, die Grenze aus dem Regelwerk.
const AUS_GRENZE = {
  grz: k => ({wert: k.grz, grenze: REGELN.grz_max}),
  gfz: k => ({wert: k.gfz, grenze: REGELN.gfz_max}),
  grz_ii: k => ({wert: k.grz_ii, grenze: REGELN.grz_ii_grenze ? REGELN.grz_ii_grenze.wert : null}),
  gh: k => ({wert: k.gebaeudehoehe_max_m, grenze: REGELN.gh_max_m}),
};
function ausnutzungBreite(wert, grenze) {
  return Math.max(0, Math.min(1, (+wert / +grenze) * AUS_GRENZE_ANTEIL));
}
function ausnutzungStatus(kb) {
  return !kb ? "gut" : kb.art === "rot" ? "fehlt" : "offen";
}
function ausnutzung(wert, grenze, kb, name) {
  if (grenze == null || !(+grenze > 0) || wert == null || !isFinite(+wert)) return "";
  const st = ausnutzungStatus(kb);
  const pz = Math.round(ausnutzungBreite(wert, grenze) * 1000) / 10;
  const roh = String(name).replace(/<[^>]*>/g, "");
  return `<div class="aus ${st}" role="img" aria-label="${roh} ${zahl(wert, 3)} gegen Grenze ${zahl(grenze, 3)}: ${st}">` +
    `<span class="spur"><span class="fuell" style="width:${pz}%"></span><span class="grenze"></span></span>` +
    `<span class="wort">${st}</span></div>`;
}
// <<< AUSNUTZUNG-JS ENDE
function kennzahlBefund(e, schluessel) {
  const regel = KENNZAHL_REGEL[schluessel];
  if (!regel) return null;
  const eigene = (e.befunde || []).filter(b => b.regel === regel && (b.art === "rot" || b.art === "gelb"));
  return eigene.find(b => b.art === "rot") || eigene[0] || null;
}
// <<< AMPELGRUND-JS ENDE
const r2 = (v, n=2) => Math.round(v * 10**n) / 10**n;

// >>> FELD-JS ANFANG
// U5.7 (16.11.2026, Regel Chat 01): Das Feld zeigt den Wert, mit dem gerechnet
// wird — kein gerundeter Anzeigewert. Der Schieber geht grob (`schritt`), das
// Tippfeld fein (`tipp`: 0,1 m, 1°). Eine Drehung außerhalb [0, 180) wird im
// Zustand selbst normiert (dasselbe Rechteck), damit der Schieber sie zeigen
// kann; vorher stand er bei −162,68° am Anschlag.
// Auf sechs Stellen gerundet: (−162,68 % 180 + 180) % 180 ist in Gleitkomma
// 17,319999…, und das stünde so im Feld (Block 127 hat es gefunden).
const normiereDrehung = g => Math.round((((+g % 180) + 180) % 180) * 1e6) / 1e6 % 180;
function feld(k, name, beschriftung, min, max, schritt, tipp = schritt) {
  if (name === "drehung_grad" && k.drehung_grad != null) {
    const n = normiereDrehung(k.drehung_grad);
    if (n !== +k.drehung_grad) {
      const echt = VARIANTEN[aktiv].baukoerper.find(b => b.id === k.id);
      if (echt) echt.drehung_grad = n;
      k = Object.assign({}, k, {drehung_grad: n});
    }
  }
  return `<label>${beschriftung}</label><div class="reihe">
    <input type="range" min="${min}" max="${max}" step="${schritt}" value="${k[name]}"
      oninput="setzeWert('${k.id}','${name}',this.value)">
    <input type="number" min="${min}" max="${max}" step="${tipp}" value="${k[name]}"
      onchange="setzeWert('${k.id}','${name}',this.value)"></div>`;
}
// <<< FELD-JS ENDE

function zeichneSteuerung() {
  const v = VARIANTEN[aktiv];
  const el = document.getElementById("steuerung");
  el.innerHTML = `<h2>Variante &amp; Baukörper</h2>
    <label>Variante</label>
    <select onchange="aktiv=+this.value;alles()">
      ${VARIANTEN.map((x,i) => `<option value="${i}" ${i===aktiv?"selected":""}>${x.name}</option>`).join("")}
    </select>
    <div class="knopfreihe">
      <button onclick="varianteKopieren()">Variante kopieren</button>
      ${VARIANTEN.length > 1 ? '<button class="weg" onclick="varianteLoeschen()">löschen</button>' : ""}
    </div>
    ${(KONTEXT.bestand_flaechen || {}).bebaut === false ? "" : `<label>Umgang mit dem Bestand</label>
    <div class="knopfreihe umgang">
      ${Object.values(STELLUNG_DATEN.stellung).flat().map(w =>
        `<button class="${v.bestand_umgang === w ? "an" : ""}" aria-pressed="${v.bestand_umgang === w}"
          onclick="setzeUmgang('${w}')">${STELLUNG_DATEN.name[w]}</button>`).join("")}
    </div>
    <p class="hinweis">${!v.bestand_umgang
      ? "nicht gewählt — gerechnet mit Bestand (strengere Lesart)"
      : STELLUNG_DATEN.stellung.neubau.includes(v.bestand_umgang) ? STELLUNG_DATEN.abbruch : ""}</p>`}
    ${v.baukoerper.map(k => `<div class="koerper">
      <div class="kopf"><span>${k.id}</span>
        ${v.baukoerper.length > 1 ? `<button class="weg" onclick="koerperLoeschen('${k.id}')">weg</button>` : ""}</div>
      ${gruppe(k, "masse", "Maße", `
        ${feld(k,"breite","Breite (m)",4,120,0.5,0.1)}
        ${feld(k,"tiefe","Tiefe (m)",4,120,0.5,0.1)}
        ${feld(k,"geschosse","Geschosse",1,20,1)}
        ${feld(k,"geschosshoehe_m","Geschosshöhe (m)",2.4,6,0.1)}
        ${rasterZeile(k)}`)}
      ${gruppe(k, "lage", "Lage", `
        ${feld({id:k.id,x:k.mitte[0]},"x","Lage Ost–West (m)",-120,120,0.5,0.1)}
        ${feld({id:k.id,y:k.mitte[1]},"y","Lage Nord–Süd (m)",-120,120,0.5,0.1)}
        ${feld(k,"drehung_grad","Drehung (°)",0,180,1,1)}`)}
      ${gruppe(k, "dach", "Dach", dachZeile(k))}
    </div>`).join("")}
    <div class="knopfreihe" id="renderpaket">
      <button onclick="koerperHinzu()">+ Baukörper</button>
      <button onclick="exportieren()">kubatur.json exportieren</button>
      ${ZURUECK ? '<button onclick="uebernehmen()">Übernehmen und neu rechnen</button>' : ""}
      ${MODELL ? '<button onclick="modellHolen(false)">Renderpaket holen</button>' : ""}
      ${MODELL && (((KONTEXT.bestand || {}).gebaeude) || []).length
        ? '<button onclick="modellHolen(true)" title="Der Bestand auf dem Grundstück wird nicht ausgegeben — der Fall Ersatzneubau.">Renderpaket ohne Bestand</button>' : ""}
    </div>`;
}

// Was die Seite zur Herkunft der Dachangabe sagt (#160, Konkretisierung III
// Ziff. 4; Stufe 1, B4). Mit Begruendung setzt setzeDach Urheber und Datum aus
// der Sitzung, dann ist die Angabe nutzer_gesetzt; ohne bleibt sie platzhalter.
function dachHerkunftHinweis(dach) {
  let h;
  try { h = dachHerkunft(dach); } catch (e) { return "Begründung unvollständig: " + e.message; }
  if (h === "nutzer_gesetzt") return "Herkunft: Ihre Annahme (nutzer_gesetzt), mit Begründung.";
  if (dach && dach.neigung_vorschlag)
    return "Herkunft: Platzhalter — die 35° hat das Werkzeug vorgeschlagen; die Neigung selbst setzen.";
  return "Herkunft: Platzhalter — ohne Begründung (mindestens " + BEGRUENDUNG_MIN +
         " Zeichen) zählt die Angabe als Annahme des Werkzeugs. Urheber ist dann „Nutzer dieser Sitzung“, keine Person.";
}

// P4: das Werkzeug je Körper in Klappen (Maße · Lage · Dach). Die Seite
// zeichnet die Steuerung bei jeder Eingabe neu; welche Klappe offen ist,
// merkt sich KLAPPE_OFFEN, sonst ginge sie bei jedem Zug am Regler zu.
const KLAPPE_OFFEN = {};
// Befund-Klappe (Chat 01, 20.11.2026, DR-0032): offen, solange ein roter
// Befund vorliegt, zu bei nur gelben; der Kopf nennt die Zahlen. Hat der
// Nutzer sie zugeklappt, öffnet ein NEUER roter Befund sie wieder.
let BEFUNDE_OFFEN = null;                 // null = nach Regel, sonst Wahl des Nutzers
let BEFUND_GEZEIGT = false;               // was die Seite zuletzt gezeigt hat
const ROTE_GESEHEN = new Set();
// >>> BEFUNDKLAPPE-JS ANFANG
function befundKlappe(befunde) {
  const rote = befunde.filter(b => b.art === "rot");
  let neu = false;
  for (const b of rote) {
    const s = (b.regel || "") + "|" + b.text;
    if (!ROTE_GESEHEN.has(s)) { ROTE_GESEHEN.add(s); neu = true; }
  }
  if (neu) BEFUNDE_OFFEN = null;
  const anzahl = {};
  for (const b of befunde) anzahl[b.art] = (anzahl[b.art] || 0) + 1;
  const teile = ["rot", "gelb"].filter(a => anzahl[a]).map(a => `${anzahl[a]} ${a}`)
    .concat(Object.keys(anzahl).filter(a => a !== "rot" && a !== "gelb").map(a => `${anzahl[a]} ${a}`));
  BEFUND_GEZEIGT = BEFUNDE_OFFEN === null ? rote.length > 0 : BEFUNDE_OFFEN;
  return { offen: BEFUND_GEZEIGT, kopf: "Befunde: " + (teile.length ? teile.join(", ") : "keine") };
}
// <<< BEFUNDKLAPPE-JS ENDE
function gruppe(k, name, titel, inhalt) {
  const schl = k.id + ":" + name;
  const offen = schl in KLAPPE_OFFEN ? KLAPPE_OFFEN[schl] : name === "masse";
  return `<details class="gruppe"${offen ? " open" : ""}
    ontoggle="KLAPPE_OFFEN['${schl}']=this.open"><summary>${titel}</summary>${inhalt}</details>`;
}

function dachZeile(k) {
  // Ohne Angabe flach — aber sichtbar als Platzhalter, nicht als Festsetzung.
  const d = k.dach || {form:"flach"};
  const ist = d.form || "flach";
  const namen = {flach:"Flachdach", pult:"Pultdach", sattel:"Satteldach", walm:"Walmdach"};
  const geneigt = ist !== "flach";
  const h = dachHoehen(dachPruefe(k.dach), +k.breite || 0, +k.tiefe || 0,
                       k.geschosse * (+k.geschosshoehe_m || REGELN.geschosshoehe_m));
  return `<label>Dach</label>
    <select onchange="setzeDach('${k.id}','form',this.value)">
      ${DACH_FORMEN.map(f => `<option value="${f}" ${f===ist?"selected":""}>${namen[f]}</option>`).join("")}
    </select>
    ${geneigt ? `
      <label>Dachneigung (°)</label><div class="reihe">
        <input type="range" min="1" max="60" step="0.5" value="${d.neigung_grad ?? 35}"
          oninput="setzeDach('${k.id}','neigung_grad',this.value)">
        <input type="number" min="1" max="60" step="0.5" value="${d.neigung_grad ?? 35}"
          onchange="setzeDach('${k.id}','neigung_grad',this.value)"></div>
      ${ist === "walm" ? "" : `<label>Firstrichtung</label>
      <select onchange="setzeDach('${k.id}','firstrichtung',this.value)">
        <option value="laengs" ${(d.firstrichtung||"laengs")==="laengs"?"selected":""}>längs zur Breite</option>
        <option value="quer" ${d.firstrichtung==="quer"?"selected":""}>quer zur Breite</option>
      </select>`}
      <p class="raster rund">First ${zahl(h.firsthoehe_m,1)} m über Gelände,
         Traufe ${zahl(h.traufhoehe_m,1)} m — das Dach baut ${zahl(h.dachaufbau_m,1)} m auf.</p>`
    : `<p class="raster">Flachdach — ohne eigene Angabe als Platzhalter gerechnet,
         nicht als Festsetzung.</p>`}
    ${k.dach ? `<label>Begründung der Dachangabe</label>
      <input type="text" value="${String(d.begruendung || "").replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;")}"
        placeholder="z. B. Entwurf, Gestaltungssatzung, Gespräch mit dem Bauamt"
        maxlength="${BEGRUENDUNG_MAX}"
        onchange="setzeDach('${k.id}','begruendung',this.value)">
      <p class="raster">${dachHerkunftHinweis(k.dach)}</p>
      <p class="raster">${KURZ_FREITEXT}</p>` : ""}`;
}

function rasterZeile(k) {
  const r = rasterpruefung(k, RASTER_MM);
  if (!r.geprueft) return '<p class="raster">freier Grundriss — nicht gegen das Raster geprüft</p>';
  const rest = Math.max(r.rest_breite_mm, r.rest_tiefe_mm, r.rest_geschosshoehe_mm);
  return `<p class="raster ${rest > 1 ? "unrund" : "rund"}">
    ${RASTER_MM}-mm-Raster: Rest ${r.rest_breite_mm}/${r.rest_tiefe_mm} mm (B/T),
    ${r.rest_geschosshoehe_mm} mm (Geschosshöhe)
    ${rest > 1 ? `<button onclick="einrasten('${k.id}')">einrasten</button>` : "· geht auf"}</p>`;
}

function einrasten(id) {
  const k = VARIANTEN[aktiv].baukoerper.find(b => b.id === id);
  const rm = RASTER_MM / 1000;
  ["breite","tiefe","geschosshoehe_m"].forEach(f => { k[f] = Math.round(k[f] / rm) * rm; });
  k.breite = +k.breite.toFixed(3); k.tiefe = +k.tiefe.toFixed(3); k.geschosshoehe_m = +k.geschosshoehe_m.toFixed(3);
  alles();
}

let ERK_OFFEN = false;
function erkAlle() { ERK_OFFEN = !ERK_OFFEN; alles(); }

// Erklärungen je Kennzahl: [Bedeutung, Rechnung in diesem Tool, Grundlage und Vorbehalt]
const KPI_ERK = {
  a_v: [
    "Verhältnis der Hüllfläche zum umbauten Volumen &mdash; die Kompaktheit. Je kleiner der Wert, desto weniger Außenfläche je Kubikmeter: weniger Wärmeverlust und weniger Fassade je Kubikmeter Gebäude. Der Wert sinkt mit der Größe und mit der Zahl der Geschosse: dieselbe Grundfläche als fünfgeschossiger Riegel ist deutlich kompakter als als dreigeschossiges Punkthaus. Vergleichswerte aus der Literatur stehen hier bewusst nicht &mdash; sie wären unbelegt; vergleichen Sie stattdessen Ihre eigenen Varianten miteinander.",
    "Hüllfläche ist Bodenfläche + Wandfläche (Umfang × Traufhöhe) + Giebelflächen + Dachfläche, die Dachfläche geneigt gemessen und <b>ohne Dachüberstand</b> &mdash; der überdeckt, er umschließt nicht. Das Volumen ist Grundfläche × Traufhöhe plus das Dachvolumen; dieses wird mit der Prismatoidformel gerechnet und im Regressionslauf gegen eine numerische Scheibenrechnung geprüft. Bei mehreren Baukörpern werden Flächen und Volumina summiert, nicht gemittelt.",
    "<b>Das ist nicht der A/V-Wert nach GModG (bis Juli 2026: GEG).</b> Dort zählt die wärmeübertragende Umfassungsfläche gegen das beheizte Gebäudevolumen; welche Bauteile dazugehören, hängt davon ab, was beheizt ist &mdash; unbeheizte Keller, nicht ausgebaute Dachräume, Durchfahrten. Das ist Bauphysik und gehört in die Fachplanung (DR-0001). Was hier steht, ist die geometrische Hülle des Baukörpers. Aneinandergebaute Baukörper werden einzeln gerechnet; gemeinsame Wände zählen dadurch doppelt."],
  solarpflicht: [
    "Nach der Solaranlagen-Verordnung NRW müssen Photovoltaikanlagen bei Neubauten mindestens 30 % der Bruttodachfläche bedecken (§ 4 Abs. 1). Bruttodachfläche ist die gesamte Dachfläche einschließlich Dachüberstand (§ 2 Abs. 3).",
    "Die nicht nach Norden gerichtete Dachfläche wird gegen 30 % der Bruttodachfläche gehalten &mdash; beides in der <b>geneigten</b> Dachfläche gemessen, weil ein Prozentsatz nur dann stimmt, wenn Zähler und Nenner dieselbe Projektion haben. Norden ist nach § 2 Abs. 4 der Bereich zwischen Ostnordost und Westnordwest; je nach Lesart ist er 112,5 oder 157,5 Grad breit, und beide werden gerechnet. Ist der Dachüberstand nicht gesetzt, rechnet das Werkzeug über eine angenommene Spanne von 0 bis 0,75 m und beurteilt das ungünstigste Ende.",
    "<b>Vorprüfung mit Vorbehalt, keine Feststellung.</b> Über die Ausnahmen nach § 5 der Verordnung &mdash; technische Unmöglichkeit, wirtschaftliche Unvertretbarkeit, Erfüllung durch Solarthermie oder Fassaden-PV, unbillige Härte &mdash; entscheidet ein Mensch. Dachaufbauten, Dachfenster und andere Dachnutzungen sind nicht berücksichtigt und verkleinern die nutzbare Fläche. Die Ausnahmen sind nicht abschließend aufgezählt (§ 42a Abs. 4 BauO NRW: &bdquo;insbesondere&ldquo;), und eine Befreiung wegen unbilliger Härte gibt es nur auf Antrag (§ 9 SAN-VO). Örtliche Bauvorschrift und Bebauungsplan gehen vor und sind eigens zu prüfen (§ 42a Abs. 1 Satz 3 BauO NRW). Bei Reihen- oder Doppelhäusern bestimmt die Zahl der Gebäude im Sinne der Verordnung die Bezugsfläche; das Werkzeug führt Baukörper, nicht Gebäude. Gilt für Wohngebäude bei Bauantrag nach dem 1. Januar 2025 &mdash; bei Genehmigungsfreistellung nach § 63 BauO NRW zählt stattdessen der Baubeginn. Diese Auskunft sagt nicht, wie viel Strom das Gebäude erzeugt."],
  grz: [
    "Anteil des Grundstücks, der von Gebäuden überdeckt werden darf. GRZ 0,4 heißt: 40 % der Grundstücksfläche.",
    "Grundfläche aller Baukörper geteilt durch die Grundstücksfläche. Überlappende Baukörper werden vereinigt gerechnet (Streifenintegration, 5 cm), nicht summiert.",
    "§ 19 Abs. 1 und 2 BauNVO. Im Fall § 34 gibt es keinen festgesetzten Höchstwert &mdash; verglichen wird dann mit dem Maß der näheren Umgebung (Median der Nachbarflurstücke). Die Herkunftsspalte im Rechtsrahmen zeigt, woher der angesetzte Wert stammt."],
  grz_ii: [
    "Zweite Stufe der GRZ: hier zählen auch Stellplätze, Zufahrten, Tiefgaragen und Nebenanlagen mit. Regelgrenze ist eine Überschreitung der GRZ um bis zu 50 %, höchstens 0,8.",
    "(Gebäudegrundfläche + anrechenbare Flächen) geteilt durch die Grundstücksfläche. Die anrechenbaren Flächen kommen als Summe aus dem Regelwerk (anrechenbar_summe_m2); sie werden nicht aus der Geometrie abgeleitet.",
    "§ 19 Abs. 4 BauNVO. Solange dort 0 m² steht, ist der Wert zu günstig &mdash; Erschließung und Stellplätze fehlen noch."],
  gfz: [
    "Verhältnis der Geschossfläche zur Grundstücksfläche &mdash; das Maß für die bauliche Dichte und damit für das erzielbare Bauvolumen.",
    "Summe der Geschossflächen (Grundfläche × Geschosse, bei Überlappung geschossweise vereinigt) geteilt durch die Grundstücksfläche.",
    "§ 20 Abs. 2 und 3 BauNVO. Was als Vollgeschoss zählt, richtet sich nach Landesrecht (BauO NRW); das Tool nimmt die eingegebene Geschosszahl unbesehen als Vollgeschosse an &mdash; Staffel- und Kellergeschosse sind gesondert zu beurteilen."],
  bgf: [
    "Brutto-Grundfläche &mdash; Summe aller Geschossflächen im Außenmaß. Bezugsgröße für Kosten und Erlöse, später auch für die Materialbilanz.",
    "Geschossfläche × Faktor bgf_je_geschossflaeche (Standard 1,0). Also Kubatur im Außenmaß, ohne Abzüge und ohne Unterteilung in die DIN-277-Bereiche a, b und c.",
    "DIN 277. Für eine belastbare Kostenschätzung im Entwurf zu grob, für den Variantenvergleich in dieser Phase brauchbar."],
  bri: [
    "Brutto-Rauminhalt &mdash; das umbaute Volumen. Bezugsgröße für Kostenkennwerte in Euro je m³ und für die Abschätzung der eingebauten Materialmenge.",
    "Je Baukörper Grundfläche × Gesamthöhe, anschließend summiert. Dachaufbauten, Attika, Rücksprünge und Untergeschosse sind nicht enthalten.",
    "DIN 277. Achtung: bei überlappenden Baukörpern wird das Volumen summiert und nicht vereinigt &mdash; der Wert ist dann zu hoch. Die Ampel weist auf die Überlappung hin."],
  gh: [
    "Die für die Prüfung gegen eine Festsetzung maßgebliche Höhe &mdash; gemessen ab dem festgesetzten Höhenbezugspunkt, nicht ab dem Gelände am Gebäude.",
    "Geländehöhe unter dem Schwerpunkt des Baukörpers (aus DGM1, ersatzweise Median der nächstgelegenen LoD2-Gebäude) + Bauwerkshöhe &minus; Bezugspunkt.",
    "§ 18 BauNVO in Verbindung mit der Festsetzung im Bebauungsplan bzw. der BauO NRW. Ohne festgesetzten Bezugspunkt ist der Wert ein Platzhalter und wird als solcher gekennzeichnet."],
  gk: [
    "Die Gebäudeklasse nach Landesbauordnung entscheidet über die Brandschutzanforderungen &mdash; und darüber, welche Bausysteme überhaupt zulässig sind. Sie ist die Größe, an der die Machbarkeitsstudie an die Systemauswahl übergibt.",
    "Aus der Fußbodenoberkante des höchsten Geschosses mit Aufenthaltsraum über dem Gelände, also (Geschosse &minus; 1) × Geschosshöhe. Solange Zahl und Größe der Nutzungseinheiten nicht feststehen, wird die strengere Klasse angesetzt und die erreichbare daneben genannt.",
    "§ 2 Abs. 3 BauO NRW: bis 7 m GK1 bis GK3, bis 13 m GK4 (wenn jede Nutzungseinheit höchstens 400 m² hat), darüber GK5. Der Erdgeschossfußboden steht auf dem höchsten Geländepunkt an den Ecken, gemessen wird über dem Mittel des natürlichen Geländes &mdash; setzt der Entwurf das Erdgeschoss höher (Sockel), liegt der Wert zu niedrig; eine festgesetzte Geländeoberfläche (§ 2 Abs. 4 BauO NRW) ist nicht berücksichtigt."],
  ersch: [
    "Anteil von Treppenhäusern, Kernen und Schachtzonen an der Geschossfläche &mdash; die Fläche, die das Gebäude braucht und niemand mietet.",
    "Grundfläche je Erschließungselement × Geschosse des Baukörpers, in dem es liegt, geteilt durch die Geschossfläche. Die Geometrien werden gesetzt, nicht hergeleitet: wo der Kern liegt, entscheidet die Planung (DR-0015 15.2).",
    "Ohne hinterlegte Erschließung ist die nutzbare Fläche zu hoch angesetzt; das Tool meldet das als gelben Befund. Ein Kern, der nicht vollständig in einem Baukörper liegt, wird nicht zugeordnet, sondern angezeigt."],
  hoehe: [
    "Die reine Bauwerkshöhe über dem Gelände &mdash; Eingangsgröße für die Abstandsflächen und für den Vergleich mit der Nachbarschaft.",
    "Geschosse × Geschosshöhe. Im Fall § 34 wird sie dem Median und dem Maximum der prägenden Umgebung gegenübergestellt (LoD2-Firsthöhen ab der mit --praegend-ab gesetzten Mindestgrundfläche).",
    "Abstandsflächen nach § 6 BauO NRW: erforderliche Tiefe 0,4 × H, mindestens 3 m, und sie muss auf dem eigenen Grundstück liegen."]
};

function solarKpi(e, kpi) {
  // Zusammengefasst ueber alle Baukoerper: reicht es ueberall?
  const alle = e.koerper.map(x => x.solarpflicht).filter(Boolean);
  if (!alle.length) return "";
  const brutto = alle.reduce((s, x) => s + x.bruttodachflaeche_m2, 0);
  const pflicht = alle.reduce((s, x) => s + x.pflicht_modulflaeche_m2, 0);
  const nutzbar = alle.reduce((s, x) => s + x.nicht_nord_m2, 0);
  const reicht = alle.every(x => x.reicht);
  const spanne = alle.some(x => x.spanne);
  const unten = spanne
    ? alle.reduce((s, x) => s + (x.spanne ? x.spanne.pflicht_modulflaeche_m2[0]
                                          : x.pflicht_modulflaeche_m2), 0) : null;
  const zeile = spanne
    ? `${zahl(unten,0)}–${zahl(pflicht,0)} m² Pflichtbelegung · ${zahl(nutzbar,0)} m² nicht nach Norden`
    : `${zahl(pflicht,0)} m² Pflichtbelegung · ${zahl(nutzbar,0)} m² nicht nach Norden`;
  return kpi(reicht ? "erfüllbar" : "knapp", "Solarpflicht (Vorprüfung)", zeile, "solarpflicht");
}

function zeichneKennzahlen(e) {
  const k = e.kennzahlen;
  const h = feld => REGELN.herkunft && REGELN.herkunft[feld] || "";
  const platzhalter = feld => h(feld).indexOf("Platzhalter") === 0 ? ' <span class="pl">Platzhalter</span>' : "";
  const auf = ERK_OFFEN ? " open" : "";
  const erk = (schluessel, name) => {
    const t = KPI_ERK[schluessel];
    if (!t) return "";
    const frage = `Was bedeutet ${String(name).replace(/<[^>]*>/g, "")}?`;
    return `<details class="erk kurz"${auf}><summary title="${frage}" aria-label="${frage}">?</summary><div class="txt">
      <p><b>Bedeutung</b>${t[0]}</p><p><b>Rechnung in diesem Tool</b>${t[1]}</p>
      <p><b>Grundlage und Vorbehalt</b>${t[2]}</p></div></details>`;
  };
  const kpi = (z, l, s="", schluessel="", hk=null) => {
    const grenze = AUS_GRENZE[schluessel] ? AUS_GRENZE[schluessel](k) : null;
    const kb = kennzahlBefund(e, schluessel);
    const ek = erk(schluessel, l);
    const hz = hk ? `<span class="hz" aria-hidden="true">${hkZeichen(hk)}</span>` : "";
    return `<div class="kpi${kb ? " kb-" + kb.art : ""}${ek ? " mit-erk" : ""}"><div class="zr">${hz}<div class="z">${z}</div></div><div class="l">${l}</div>
    ${grenze ? ausnutzung(grenze.wert, grenze.grenze, kb, l) : ""}${hk ? `<div class="s">Herkunft ${herkunftMarke(hk)}</div>` : ""}${s ? `<div class="s">${s}</div>` : ""}${kb ? `<div class="s marke">${AMPEL_LABEL[kb.art]}: Befund ${kb.regel}, siehe Liste</div>` : ""}${ek}</div>`;
  };
  const grund = ampelGrund(e);
  // U4.2: GRZ, GFZ und BGF stehen in der Leiste unter dem 3D, mit derselben
  // Karte (kpi), also mit Befundfarbe, Platzhaltermarke und „?“ wie bisher.
  // Wohnfläche, Kosten und tragbarer Preis aus derselben Rechnung wie das Feld
  // „Lohnt sich das?“ (rechneWirtschaft), ohne Ampel: eine gibt es dort nicht,
  // und die Leiste wertet nicht neu (Chat 01, 17.11.2026). Ihre Herkunft ist
  // die schwächste aller Eingänge des Feldes — die vorsichtige Seite.
  const leiste = document.getElementById("leiste");
  if (leiste) {
    const r = rechneWirtschaft(k);
    const woher = r ? `<a href="#wirtschaft">Rechnung ↓</a>` : "";
    // U4.4: jede Zahl mit eigener Herkunft. GRZ und GFZ teilen durch die
    // Grundstücksfläche, die BGF hängt allein an der Bauhülle.
    const hHuelle = eingangHerkunft("bauhuelle");
    const hMass = schwaechsteHK([hHuelle, eingangHerkunft("grundstueck_m2")]);
    leiste.innerHTML = [
      kpi(zahl(k.grz,3), "GRZ", REGELN.grz_max == null ? "kein prüfbarer Rahmen (§ 34)" : `zulässig ${zahl(REGELN.grz_max)}${platzhalter("grz_max")}`, "grz", hMass),
      kpi(zahl(k.gfz,3), "GFZ", REGELN.gfz_max == null ? "kein prüfbarer Rahmen (§ 34)" : `zulässig ${zahl(REGELN.gfz_max)}${platzhalter("gfz_max")}`, "gfz", hMass),
      kpi(zahl(k.bgf_m2,0) + " m²", "BGF", `Grundfläche ${zahl(k.grundflaeche_m2,0)} m²`, "bgf", hHuelle),
      r ? kpi(VZ(zahl(r.erloes_wohnflaeche_m2,0) + " m²"), "Wohnfläche", woher, "", r.herkunft_je.wohnflaeche) : "",
      r ? kpi(VZ(euro(r.kosten_summe_ohne_gewinn)), "Kosten ohne Gewinn", woher, "", r.herkunft_je.kosten) : "",
      r ? kpi(VZ(euro(r.grundstueck_max_eur)), "Grundstückspreis tragbar",
          (r.abbruch_nicht_beziffert ? "<strong>zu hoch: Abbruch nicht beziffert</strong> · " : "") + woher, "", r.herkunft_je.preis) : "",
    ].join("");
  }
  document.getElementById("kennzahlen").innerHTML = `
    <h2>Kennzahlen <span class="vorschau">Vorschau</span>
      <button class="mini" onclick="erkAlle()">${ERK_OFFEN ? "Erklärungen ausblenden" : "Erklärungen einblenden"}</button></h2>
    <p><span class="ampel a-${e.ampel}">${AMPEL_LABEL[e.ampel]}</span></p>
    <p class="ampel-traegt">${ampelSatz(e)}</p>
    ${grund ? `<p class="befund ${grund.befund.art} ampel-grund"><strong>${grund.befund.regel || ""}</strong> ${grund.befund.text}${
      grund.weitere ? ` <span class="weitere">und ${grund.weitere} weitere</span>` : ""} <a href="#befunde" onclick="document.getElementById('befunde').open=true">alle Befunde ↓</a></p>` : ""}
    <div class="kpi"><details class="erk"${auf}><summary>Wie ist die Ampel zu lesen?</summary><div class="txt">
      <p><b>grün</b>${gruenErreichbar(e) ? "Keine der oben genannten Regeln verletzt."
        : "derzeit nicht erreichbar: das Ortsrecht zur Solarpflicht prüft der Dienst nicht (siehe oben)."}</p>
      <p><b>gelb</b>Hinweis oder nicht abschließend prüfbar &mdash; Platzhalterwerte, überlappende Baukörper,
         einspringende Ecken, oder im Fall § 34 eine Überschreitung des Umgebungsmaßes.</p>
      <p><b>rot</b>Eine angesetzte Regel ist verletzt.</p>
      <p><b>Grenzen</b>Die Ampel bewertet nur, was im Regelwerk hinterlegt ist, und ist keine
         Genehmigungsprognose: über Befreiung (§ 31 Abs. 2 BauGB) und Abweichung (§ 69 BauO NRW)
         entscheidet die Behörde. Die Zahlen im Browser sind eine Vorschau &mdash; verbindlich ist der
         Python-Lauf (kennzahlen.py --pruefe).</p>
    </div></details></div>
    ${kpi(zahl(k.grz_ii,3), "GRZ II (§ 19 Abs. 4)",
        `zulässig ${REGELN.grz_ii_grenze ? zahl(REGELN.grz_ii_grenze.wert) : "—"} · ${zahl(k.anrechenbare_flaechen_m2,0)} m² anrechenbar`, "grz_ii")}
    ${kpi(zahl(k.brutto_rauminhalt_m3,0) + " m³", "Brutto-Rauminhalt", "", "bri")}
    ${k.a_v_je_m == null ? "" : kpi(zahl(k.a_v_je_m,3) + " 1/m", "A/V (Kompaktheit)",
        `${zahl(k.huellflaeche_m2,0)} m² Hülle · ${zahl(k.umbautes_volumen_m3,0)} m³ umbaut`, "a_v")}
    ${solarKpi(e, kpi)}
    ${kpi(k.erschliessung_anteil_gf == null ? "—" : zahl(k.erschliessung_anteil_gf*100, 1) + " %",
        "Erschließungsanteil an der GF",
        e.erschliessung.length
          ? `${zahl(k.erschliessung_geschossflaeche_m2,0)} m² aus ${e.erschliessung.length} Element(en)`
          : "keine Erschließung hinterlegt", "ersch")}
    ${kpi(zahl(k.gebaeudehoehe_max_m,2) + " m", "Gebäudehöhe über Bezugspunkt",
        `zulässig ${zahl(REGELN.gh_max_m)}${platzhalter("gh_max_m")} · Bezug ${zahl(REGELN.bezugspunkt_m_nhn,2)} m NHN${platzhalter("bezugspunkt_m_nhn")}`, "gh")}
    ${kpi(k.gebaeudeklasse, "Gebäudeklasse (§ 2 Abs. 3 BauO NRW)",
        `OKFF ${zahl(k.hoehe_okff_m,2)} m über Gelände${e.gebaeudeklasse.besser ? " · " + e.gebaeudeklasse.besser : ""}`, "gk")}
    ${kpi(zahl(k.hoehe_max_m,2) + " m", "Höhe über Gelände",
        k.kontext_hoehe_median_m ? `Umgebung: Median ${zahl(k.kontext_hoehe_median_m,1)} m, max ${zahl(k.kontext_hoehe_max_m,1)} m` : "", "hoehe")}
    <!-- P4: die Befunde als Klappe; die Ampel oben nennt den schwersten und
         „und N weitere“, der Link dort öffnet sie (DR-0032: nichts verschwindet). -->
    ${(() => { const bk = befundKlappe(e.befunde); return `<details id="befunde" class="befunde"${bk.offen ? " open" : ""}
      ontoggle="if(this.open!==BEFUND_GEZEIGT){BEFUNDE_OFFEN=this.open;BEFUND_GEZEIGT=this.open;}"><summary>${bk.kopf}</summary>`; })()}${e.befunde.length
      ? e.befunde.map(b => `<p class="befund ${b.art}"><strong>${b.regel||""}</strong> ${b.text}</p>`).join("")
      : '<p class="befund">keine Befunde</p>'}</details>
    <div class="kpi" style="margin-top:.9rem">
      <div class="s">Fläche: ${k.flaechenmethode}<br>
        Abstand zur Grenze: ${e.koerper.map(k2 => `${k2.id} ${zahl(k2.abstand_grenze_m,2)} m / ${zahl(k2.abstandsflaeche_erforderlich_m,2)} m`).join(" · ")}</div>
      <details class="erk"${auf}><summary>Wie sind diese beiden Zeilen zu lesen?</summary><div class="txt">
        <p><b>Fläche</b>Bei getrennten Baukörpern werden die Grundflächen summiert. Sobald sich zwei Körper
           überlappen, wird die tatsächlich überdeckte Fläche durch senkrechte Streifenintegration mit 5 cm
           Schrittweite bestimmt &mdash; sonst zählte die Überschneidung doppelt.</p>
        <p><b>Abstand zur Grenze</b>Vorhanden / erforderlich je Baukörper in Metern. Erforderlich ist
           0,4 × H, mindestens 3 m (§ 6 BauO NRW). Die Abstandsfläche muss vollständig auf dem eigenen
           Grundstück liegen und darf sich nicht mit der eines anderen Gebäudes überdecken; das Tool prüft
           beides und meldet es in den Befunden.</p>
      </div></details>
    </div>`;
}

/* Wirtschaftlichkeit — dieselbe Rechnung wie residualwert.py, Kennwertpfad.
   Bewusst ohne Mengengeruest: beim Schieben der Regler gibt es keins, und eine
   Zahl aus einer veralteten Menge waere schlimmer als keine. Geprueft wird sie
   nach dem Export mit `residualwert.py --pruefe kubatur.json` (DR-0021). */
function w(ast, name, ersatz) {
  const e = WIRTSCHAFT && WIRTSCHAFT[ast] && WIRTSCHAFT[ast][name];
  if (!e || e.wert === null || e.wert === undefined) return ersatz === undefined ? null : ersatz;
  return +e.wert;
}
function wHerkunft(ast, name) {
  const e = WIRTSCHAFT && WIRTSCHAFT[ast] && WIRTSCHAFT[ast][name];
  return e ? e.herkunft : HK_LETZTE;
}
/* Die Rangfolge kommt aus sitecontext.herkunft und wird hier eingesetzt,
   nicht wiederholt. Bis zum 18.10.2026 stand sie hier als eigenes Literal —
   die fuenfte Fassung derselben Tabelle und die einzige in einer anderen
   Sprache. Zwei Implementierungen sind keine zwei Quellen (Pruefleitlinie,
   Beleg: das Walmdach, das in Python und im Browser einig falsch war). */
const RANG = __RANG__;
const BELEGT = __BELEGT__;
// Leitstand Schritt 2: das Zeichen je Zustand kommt aus sitecontext.herkunft.
const HK_ZEICHEN = __HK_ZEICHEN__;
const hkZeichen = h => HK_ZEICHEN[h] || HK_ZEICHEN[HK_LETZTE];
/* U4.3/U4.4: eine Stelle für „schwächste Herkunft“, für die Farbe einer
   Herkunftsstufe und für die Marke (Punkt mit Wort). Stufen, Rangfolge und
   BELEGT kommen aus sitecontext.herkunft, hier steht keine eigene Aufzählung.
   Was RANG nicht kennt, zählt schwächer als alles Bekannte — die vorsichtige
   Seite (DR-0032). Die Farbe trägt nie allein die Bedeutung: das Wort steht
   immer daneben. */
const HK_LETZTE = Object.keys(RANG).reduce((a, b) => RANG[a] > RANG[b] ? a : b);
function hkRang(h) { return h in RANG ? RANG[h] : RANG[HK_LETZTE] + 1; }
function schwaechsteHK(liste) {
  return liste.length ? liste.reduce((a, b) => hkRang(a) >= hkRang(b) ? a : b) : HK_LETZTE;
}
function herkunftKlasse(h) {
  if (BELEGT.includes(h)) return "gut";
  return h in RANG && h !== HK_LETZTE ? "offen" : "schlecht";
}
function herkunftMarke(h) {
  return `<span class="hk ${herkunftKlasse(h)}"><i aria-hidden="true">${hkZeichen(h)}</i>${h}</span>`;
}
/* Herkunft eines Eingangs aus den Annahmen des Laufs (machbarkeit.json), wie
   ansicht._huelle: die Bauhülle ist platzhalter, bis die Baukörper selbst
   gestellt sind. Ohne Annahmen gilt platzhalter, nie ein stärkerer Zustand. */
function eingangHerkunft(name) {
  const a = ANNAHMEN && (ANNAHMEN.annahmen || []).find(x => x.name === name);
  return a && a.herkunft ? a.herkunft : "platzhalter";
}

function rechneWirtschaft(k) {
  if (!WIRTSCHAFT) return null;
  const bgf = +k.bgf_m2 || 0;
  const grundstueck = KONTEXT.grundstueck.flaeche_m2;
  const beteiligt = [];
  const nimm = (ast, name, ersatz) => {
    const v = w(ast, name, ersatz);
    if (v !== null) beteiligt.push(wHerkunft(ast, name));
    return v === null ? 0 : v;
  };

  const faktor = nimm("erloes", "wohnflaeche_je_bgf");
  const wfl = bgf * faktor;
  const preis = nimm("erloes", "verkaufspreis_eur_je_m2_wfl");
  const brutto = wfl * preis;
  const vertriebAnteil = nimm("erloes", "vertriebskosten_anteil", 0);
  const vertrieb = brutto * vertriebAnteil;
  const netto = brutto - vertrieb;

  let kg34 = 0;
  const jeGewerk = [];
  for (const g of Object.keys(WIRTSCHAFT.kennwerte_je_gewerk || {})) {
    const kw = w("kennwerte_je_gewerk", g);
    const betrag = kw === null ? 0 : bgf * kw;
    if (kw !== null) beteiligt.push(wHerkunft("kennwerte_je_gewerk", g));
    jeGewerk.push({gewerk: g, eur_je_m2: kw, betrag_eur: betrag,
                   herkunft: wHerkunft("kennwerte_je_gewerk", g)});
    kg34 += betrag;
  }
  const kg12 = grundstueck * nimm("weitere_kosten", "kg100_200_eur_je_m2_grundstueck", 0);
  const kg5 = kg34 * nimm("weitere_kosten", "kg500_anteil_kg300_400", 0);
  const kg6 = nimm("weitere_kosten", "kg600_eur", 0);
  const bauwerk = kg12 + kg34 + kg5 + kg6;
  const kg7 = bauwerk * nimm("weitere_kosten", "baunebenkosten_anteil", 0);
  const herstellung = bauwerk + kg7;
  const finanzierung = herstellung * nimm("weitere_kosten", "finanzierung_anteil", 0);
  const kostenOhneGewinn = herstellung + finanzierung + vertrieb;
  // Bis hier gingen alle Eingänge der Kosten ein (auch Erlös und Vertrieb,
  // weil der Vertrieb am Erlös hängt); danach nur noch Gewinn und Nebenkosten.
  const nKosten = beteiligt.length;
  const gewinnSatz = nimm("weitere_kosten", "wagnis_gewinn_anteil", 0);
  const gewinn = (WIRTSCHAFT.wagnis_gewinn_bezug === "erloes" ? brutto : kostenOhneGewinn)
                 * gewinnSatz;
  const residuum = netto - (herstellung + finanzierung) - gewinn;

  let enk = 0;
  for (const name of Object.keys(WIRTSCHAFT.erwerbsnebenkosten || {})) {
    enk += nimm("erwerbsnebenkosten", name, 0);
  }
  const max = residuum > 0 ? residuum / (1 + enk) : 0;
  // U4.4: jede Zahl trägt ihre eigene Herkunft, die schwächste ihrer Eingänge.
  // Die BGF hängt an der Bauhülle, die Kosten der Grundstücksfläche (KG 100/200)
  // auch am Grundstück. Ohne Kennwert gibt es keine Aussage.
  const hHuelle = eingangHerkunft("bauhuelle"), hGrund = eingangHerkunft("grundstueck_m2");
  const hFaktor = w("erloes", "wohnflaeche_je_bgf") === null
    ? HK_LETZTE : wHerkunft("erloes", "wohnflaeche_je_bgf");
  const herkunftJe = {
    wohnflaeche: schwaechsteHK([hHuelle, hFaktor]),
    kosten: nKosten ? schwaechsteHK([hHuelle, hGrund, ...beteiligt.slice(0, nKosten)]) : HK_LETZTE,
    preis: beteiligt.length ? schwaechsteHK([hHuelle, hGrund, ...beteiligt]) : HK_LETZTE,
  };

  const brw = WIRTSCHAFT.bodenrichtwert;
  const zumBrw = brw && brw.brw_eur_je_m2 ? brw.brw_eur_je_m2 * grundstueck : null;
  return {
    erloes_wohnflaeche_m2: r2(wfl), erloes_brutto_eur: r2(brutto),
    erloes_netto_eur: r2(netto), vertrieb_eur: r2(vertrieb),
    kosten_kg300_400: r2(kg34), kosten_kg700: r2(kg7),
    kosten_summe_ohne_gewinn: r2(kostenOhneGewinn),
    wagnis_und_gewinn: r2(gewinn), residuum_eur: r2(residuum),
    grundstueck_max_eur: r2(max),
    grundstueck_max_eur_je_m2: grundstueck ? r2(max / grundstueck) : null,
    je_gewerk: jeGewerk, erwerbsnebenkosten_satz: r2(enk),
    herkunft: herkunftJe.preis, herkunft_je: herkunftJe,
    grundstueck_zum_brw_eur: zumBrw === null ? null : r2(zumBrw),
    spielraum_eur: zumBrw === null ? null : r2(max - zumBrw),
    // Wie residualwert.py: nicht beziffert, aber nicht verschwiegen (#130).
    abbruch_nicht_beziffert: !!(k.bestand && k.bestand.abbruch),
  };
}

function euro(x, n) { return x === null || x === undefined ? "—" : zahl(x, n === undefined ? 0 : n) + " €"; }

// Demonstrationsmodus (DR-0027 9.2): steht in den Kennwerten ein Vermerk,
// traegt ihn JEDE Zahl dieses Feldes. Er kommt aus wirtschaft-vorschau.json,
// also aus beispielrechnung.py — hier wird er nicht formuliert.
function VZ(h) {
  return WIRTSCHAFT && WIRTSCHAFT.vermerk
    ? h + '<span class="vermerk-zahl">' + WIRTSCHAFT.vermerk + "</span>" : h;
}

function zeichneWirtschaft(e) {
  const ziel = document.getElementById("wirtschaft");
  if (!ziel) return;
  const r = rechneWirtschaft(e.kennzahlen);
  if (!r) { ziel.innerHTML = ""; return; }
  const spiel = r.spielraum_eur;
  const zeilen = [
    ["Erlös netto", euro(r.erloes_netto_eur), zahl(r.erloes_wohnflaeche_m2, 0) + " m² Wohnfläche"],
    ["Kosten ohne Gewinn", euro(-r.kosten_summe_ohne_gewinn), "KG 300/400 " + euro(r.kosten_kg300_400)],
    ["Wagnis und Gewinn", euro(-r.wagnis_und_gewinn), ""],
    ["Residuum", euro(r.residuum_eur), ""],
    ["Erwerbsnebenkosten", zahl(r.erwerbsnebenkosten_satz * 100, 1) + " %", ""],
  ].map(z => `<tr><td>${z[0]}</td><td class="z">${VZ(z[1])}</td><td class="u">${z[2]}</td></tr>`).join("");
  const brw = WIRTSCHAFT.bodenrichtwert;
  const brwZeile = brw && brw.brw_eur_je_m2
    ? `<p class="u">${VZ("")}Bodenrichtwert ${zahl(brw.brw_eur_je_m2, 2)} €/m² (Zone ${brw.zone},
       Stichtag ${brw.stichtag}) · Grundstück dazu ${euro(r.grundstueck_zum_brw_eur)} ·
       <strong class="${spiel >= 0 ? "gut" : "schlecht"}">Spielraum ${euro(spiel)}</strong></p>`
    : `<p class="u">Kein Bodenrichtwert geladen — ohne ihn fehlt der Vergleichsmaßstab.</p>`;
  ziel.innerHTML = `<h2>Lohnt sich das? <span class="vorschau">Vorschau</span></h2>
    <div class="antwort">
      <div class="gross">${VZ(euro(r.grundstueck_max_eur))}</div>
      <div class="u">maximal tragbarer Grundstückspreis ·
        ${r.grundstueck_max_eur_je_m2 === null ? "—" : zahl(r.grundstueck_max_eur_je_m2, 2)} €/m²
        · Herkunft <strong>${r.herkunft}</strong></div>
    </div>
    ${brwZeile}
    ${r.abbruch_nicht_beziffert ? `<p class="u"><strong>Abbruchkosten nicht beziffert</strong> —
      kein Kennwert; der tragbare Grundstückspreis ist insoweit zu hoch.</p>` : ""}
    <table class="wtab">${zeilen}</table>
    <p class="u">Ohne Mengengerüst gerechnet — die Kalkulationstiefe steht erst nach dem
    Export fest. Prüfen mit <code>residualwert.py --pruefe kubatur.json</code>.</p>`;
}

function zeichneAnnahmen() {
  const ziel = document.getElementById("annahmen");
  if (!ziel || !ANNAHMEN) return;
  const ab = ANNAHMEN.abdeckung;
  const zeilen = ANNAHMEN.annahmen.map(a => {
    // BELEGT kommt aus sitecontext.herkunft (#161); vorher stand hier eine
    // zweite Definition, und `nutzer_gesetzt` erschien wie nicht ableitbar.
    // U4.4: dieselbe Funktion wie die Marke in der Leiste (herkunftKlasse).
    const klasse = herkunftKlasse(a.herkunft);
    const traegt = a.traegt_ergebnis ? ' <span class="traegt">trägt</span>' : "";
    // Zahlen rechtsbündig ohne Umbruch, Text links und umbrechend — sonst
    // drückt ein Satz wie „in keiner der geprüften Ebenen“ die Tafel auf.
    const wert = a.wert === null ? "—" : typeof a.wert === "number" ? zahl(a.wert) : String(a.wert);
    const wklasse = /^[-+\d.,\/ \u202f]+$/.test(wert) ? "z" : "t";
    // Quelle, Begründung und Ersatz in einer eigenen Zeile über die volle
    // Breite: als vierte Spalte brach sie in der halben Tafel mitten im Wort.
    const unter = [
        a.quelle ? `<span class="woher">${a.quelle}</span>` : "",
        a.begruendung ? `<span class="warum">${a.begruendung}</span>` : "",
        a.ersetzbar_durch ? `<span class="ersatz">ersetzbar durch ${a.ersetzbar_durch}</span>` : "",
      ].join("");
    return `<tr class="${unter ? "kopf" : ""}"><td>${a.name}${traegt}</td><td class="${wklasse}">${wert}</td>
      <td class="h ${klasse}">${a.herkunft}</td></tr>`
      + (unter ? `<tr class="quelle"><td colspan="3" class="u">${unter}</td></tr>` : "");
  }).join("");
  ziel.innerHTML = `<h2>Woran die Antwort hängt</h2>
    <div class="balken"><i style="width:${r2(ab.anteil_belegt * 100, 1)}%"></i></div>
    <p class="u"><strong>${ab.belegt} von ${ab.eingangsgroessen}</strong> Eingangsgrößen sind
    belegt, davon tragend ${ab.tragende_belegt} von ${ab.tragende_groessen}.
    <strong>Die Bauhülle ist eine davon</strong> — sobald Du die Baukörper selbst stellst,
    ist sie keine Annahme mehr, sondern Deine Entscheidung.</p>
    <table class="wtab">${zeilen}</table>`;
}

function zeichneRechtsrahmen() {
  const r = REGELN, u = r.umgebung;
  const zeile = (label, wert, feld) => `<tr><td>${label}</td><td>${typeof wert === "number" ? zahl(wert) : (wert ?? "—")}</td>
    <td class="${(r.herkunft[feld]||"").indexOf("Platzhalter")===0 ? "pl-t" : ""}">${r.herkunft[feld] || "—"}</td></tr>`;
  document.getElementById("rechtsrahmen").innerHTML = `
    <p><strong>Rechtsrahmen ${r.rechtsfall}</strong> — ${r.quelle.dokument || "keine Quelle angegeben"}
       ${r.quelle.stand ? "· Stand " + r.quelle.stand : ""}
       ${r.quelle.sha256 ? '· <code>' + r.quelle.sha256.slice(0,12) + '</code>' : ""}</p>
    <table class="rr"><thead><tr><th>Wert</th><th>angesetzt</th><th>Herkunft</th></tr></thead><tbody>
      ${zeile("GRZ", r.grz_max, "grz_max")}
      ${zeile("GRZ II", r.grz_ii_grenze ? r.grz_ii_grenze.wert : null, "grz_ii_max")}
      ${zeile("GFZ", r.gfz_max, "gfz_max")}
      ${zeile("Vollgeschosse", r.vollgeschosse_max, "vollgeschosse_max")}
      ${zeile("Gebäudehöhe (m)", r.gh_max_m, "gh_max_m")}
      ${zeile("Höhenbezugspunkt (m NHN)", r.bezugspunkt_m_nhn, "bezugspunkt_m_nhn")}
      ${zeile("Abstandsfläche (× H)", r.abstandsflaeche_faktor, "abstandsflaeche_faktor")}
      ${zeile("Baufenster (m²)", r.baufenster_flaeche_m2, "baufenster")}
    </tbody></table>
    ${u ? `<p>Nähere Umgebung, Radius ${zahl(u.radius_m)} m, ${zahl(u.gebaeude)} Gebäude:
       Höhe Median ${zahl(u.hoehe_median_m)} m / max ${zahl(u.hoehe_max_m)} m ·
       Geschosse geschätzt Median ${zahl(u.vollgeschosse_median_geschaetzt)} / max ${zahl(u.vollgeschosse_max_geschaetzt)} ·
       Bebauungsdichte ${zahl(u.bebauungsdichte_umkreis)} · Geschossflächendichte ${zahl(u.geschossflaechendichte_umkreis)}.
       ${u.flurstuecke_bebaut ? `<br>${zahl(u.flurstuecke_bebaut)} bebaute Nachbargrundstücke
         (${zahl(u.splitterparzellen_uebergangen)} Splitter unter ${zahl(u.mindest_parzelle_m2)} m² übergangen):
         GRZ Median ${zahl(u.grz_median)} · Rahmen ${zahl(u.grz_rahmen)} · höchster Einzelwert ${zahl(u.grz_max)} &nbsp;|&nbsp;
         GFZ Median ${zahl(u.gfz_median)} · Rahmen ${zahl(u.gfz_rahmen)} · höchster Einzelwert ${zahl(u.gfz_max)}` : ""}
       <br><em>${u.vorbehalt}</em></p>` : ""}`;
}

function zeichneVergleich() {
  const zeilen = VARIANTEN.map((v,i) => {
    const e = rechneVariante(v), k = e.kennzahlen;
    return `<tr class="${i===aktiv?"aktiv":""}"><td>${v.name}</td>
      <td>${v.baukoerper.length}</td><td>${zahl(k.grundflaeche_m2,0)}</td><td>${zahl(k.grz,3)}</td>
      <td>${zahl(k.grz_ii,3)}</td>
      <td>${zahl(k.gfz,3)}</td><td>${zahl(k.bgf_m2,0)}</td><td>${zahl(k.brutto_rauminhalt_m3,0)}</td>
      <td>${zahl(k.gebaeudehoehe_max_m,2)}</td><td>${k.gebaeudeklasse}</td>
      <td><span class="ampel a-${e.ampel}">${AMPEL_LABEL[e.ampel]}</span></td></tr>`;
  }).join("");
  document.getElementById("vergleich").innerHTML = `<thead><tr>
    <th>Variante</th><th>Körper</th><th>Grundfläche m²</th><th>GRZ</th><th>GRZ II</th><th>GFZ</th>
    <th>BGF m²</th><th>BRI m³</th><th>GH m</th><th>GK</th><th>Ampel</th></tr></thead><tbody>${zeilen}</tbody>`;
}

function alles() {
  const e = rechneVariante(VARIANTEN[aktiv]);
  zeichneSteuerung(); zeichneKennzahlen(e); zeichneVergleich(); zeichneWirtschaft(e);
  const leg = document.getElementById("legende-eintraege");
  if (leg) leg.innerHTML = legendeHtml(e);
  if (karte) karte.setProps({ layers: baueLayer(e) });
  return e;
}

function setzeWert(id, name, wert) {
  const k = VARIANTEN[aktiv].baukoerper.find(b => b.id === id);
  const v = parseFloat(wert);
  if (name === "x") k.mitte[0] = v;
  else if (name === "y") k.mitte[1] = v;
  else if (name === "geschosse") k.geschosse = Math.round(v);
  else k[name] = v;
  alles();
}
function setzeDach(id, name, wert) {
  const k = VARIANTEN[aktiv].baukoerper.find(b => b.id === id);
  if (!k.dach) k.dach = {form:"flach"};
  if (name === "form") {
    k.dach.form = wert;
    if (wert === "flach") { delete k.dach.neigung_grad; delete k.dach.firstrichtung; }
    // Eine Neigung muss gesetzt sein, sobald das Dach geneigt ist — sonst
    // bricht dachPruefe ab. 35 Grad ist der uebliche Wohnungsbau; der Wert
    // ist sichtbar und sofort aenderbar, also keine stille Annahme.
    // Der Vorschlag ist ein Entwurfswert des Codes: platzhalter, bis der
    // Nutzer die Neigung selbst setzt (Konkretisierung III Ziff. 4 a).
    else if (k.dach.neigung_grad == null) { k.dach.neigung_grad = 35; k.dach.neigung_vorschlag = true; }
    if (wert === "flach") delete k.dach.neigung_vorschlag;
  } else if (name === "neigung_grad") {
    k.dach.neigung_grad = parseFloat(wert);
    delete k.dach.neigung_vorschlag;
  } else if (name === "begruendung") {
    // Urheber und Datum kommen aus der Sitzung (Konkretisierung III Ziff. 4 b).
    const text = String(wert || "").trim();
    if (text) {
      k.dach.begruendung = text;
      k.dach.urheber = "Nutzer dieser Sitzung";
      k.dach.datum = new Date().toISOString().slice(0, 10);
    } else {
      delete k.dach.begruendung; delete k.dach.urheber; delete k.dach.datum;
    }
  } else {
    k.dach[name] = wert;
  }
  alles();
}

function koerperHinzu() {
  VARIANTEN[aktiv].baukoerper.push({id:"K"+(naechsteId++), mitte:[14,14], breite:12, tiefe:10,
    drehung_grad:0, geschosse:2, geschosshoehe_m:REGELN.geschosshoehe_m});
  alles();
}
function koerperLoeschen(id) {
  VARIANTEN[aktiv].baukoerper = VARIANTEN[aktiv].baukoerper.filter(b => b.id !== id); alles();
}
function varianteKopieren() {
  const name = String.fromCharCode(65 + VARIANTEN.length);
  VARIANTEN.push(JSON.parse(JSON.stringify({...VARIANTEN[aktiv], name})));
  aktiv = VARIANTEN.length - 1; alles();
}
function varianteLoeschen() {
  VARIANTEN.splice(aktiv, 1); aktiv = Math.max(0, aktiv - 1); alles();
}

function baueStudie() {
  return {
    format: "firn-kubatur-studie", version: "0.1", datenklasse: "K1",
    erzeugt_am: new Date().toISOString().slice(0,10),
    erzeugt_von: "kubatur.html (Vorschau) — verbindlich ist kennzahlen.py",
    kontext: { datei: "kontext.json", sha256: KONTEXT_SHA256 },
    recht: { datei: RECHT_DATEI, sha256: REGELN.quelle && REGELN.quelle.sha256 || null },
    regeln: REGELN,
    systemraster_mm: RASTER_MM,
    erschliessung: ERSCHLIESSUNG,
    varianten: VARIANTEN.map(v => ({
      name: v.name,
      // bis 15.11.2026 fehlte das Feld im Export: jede Variante galt als
      // „nicht gewählt“ (U3)
      bestand_umgang: v.bestand_umgang || null,
      baukoerper: v.baukoerper.map(k => ({...k, mitte: [k.mitte[0], k.mitte[1]]})),
      kennzahlen_vorschau: rechneVariante(v).kennzahlen,
      wirtschaft_vorschau: rechneWirtschaft(rechneVariante(v).kennzahlen)
    })),
    // Kein exportierbares Ergebnis ohne den Vermerk (DR-0027 9.2).
    ...(WIRTSCHAFT && WIRTSCHAFT.vermerk ? { vermerk: WIRTSCHAFT.vermerk } : {})
  };
}

/* Das Modell schreibt der Server, nicht diese Seite. Die Geometrie liegt
   hier zwar vollstaendig vor, und ein OBJ-Schreiber in JavaScript waere
   kurz — aber es waere der dritte Schreiber fuer dieselbe Datei, und eine
   Datei, die jemand aus der Hand gibt, soll aus dem Code kommen, den die
   Pruefung nachmisst. Der Knopf erscheint deshalb nur, wenn ein Server da
   ist; ohne ihn bleibt der Weg ueber export3d.py auf der Kommandozeile.

   Geschickt wird der Stand vom Bildschirm, nicht der zuletzt gerechnete.
   Und zwar an diese Adresse und nicht an den Rueckweg: "Uebernehmen" rechnet
   die ganze Kette neu, was Minuten dauert und den Lauf aendert. Wer ein Bild
   will, will kein neues Ergebnis. */
async function modellHolen(ohneBestand) {
  const stelle = document.getElementById("uebernahme");
  if (stelle) stelle.textContent = "Modell wird geschrieben …";
  try {
    const antwort = await fetch(MODELL + "?variante=" + aktiv
                                + (ohneBestand ? "&ohne-bestand=1" : ""), {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(baueStudie())});
    if (!antwort.ok) throw new Error((await antwort.text()).slice(0, 200));
    const a = document.createElement("a");
    a.href = URL.createObjectURL(await antwort.blob());
    a.download = "renderpaket-" + (VARIANTEN[aktiv].name || aktiv)
                 + (ohneBestand ? "-ohne-bestand" : "") + ".zip";
    a.click();
    URL.revokeObjectURL(a.href);
    if (stelle) stelle.textContent =
      (ohneBestand
       ? "Renderpaket ohne Bestand geladen (Fall Ersatzneubau) — "
       : "Renderpaket geladen — ")
      + "Modell, Material, Beipackzettel, Sonnenstand, Kameras.";
  } catch (e) {
    if (stelle) stelle.textContent = "Modell fehlgeschlagen: " + e.message;
  }
}

function exportieren() {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([JSON.stringify(baueStudie(), null, 2)],
                                        {type:"application/json"}));
  a.download = "kubatur.json"; a.click(); URL.revokeObjectURL(a.href);
}

/* Der Rueckweg: die selbst gestellte Bauhuelle geht an den Server, der die
   ganze Kette neu rechnet. Dort hoert sie auf, eine Annahme zu sein — und die
   Abdeckung steigt sichtbar. Das ist der Sinn der Uebung, nicht das Speichern. */
async function uebernehmen() {
  const stelle = document.getElementById("uebernahme");
  stelle.textContent = "wird übernommen …";
  try {
    const antwort = await fetch(ZURUECK, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(baueStudie())
    });
    const d = await antwort.json();
    if (!antwort.ok || d.fehler) { stelle.textContent = "Fehler: " + (d.fehler || antwort.status); return; }
    stelle.innerHTML = `Übernommen — jetzt <strong>${d.belegt} von ${d.gesamt}</strong>
      Eingangsgrößen belegt. Die Bauhülle ist keine Annahme mehr.
      <a href="${d.weiter}">zur Auskunft</a> · <a href="">Seite neu laden</a>`;
  } catch (e) {
    stelle.textContent = "Fehler: " + e.message;
  }
}

// Leitstand Schritt 1 (11.12.2026), Beschluss 3: Hell und Dunkel
// gleichberechtigt, Schalter im Kopf. Ohne gespeicherte Wahl folgt die Seite
// dem System (stil.css: prefers-color-scheme), sonst Hell. Die Werte selbst
// stehen nur in stil.py; hier wird nur data-theme gesetzt.
const THEMA_SCHLUESSEL = "__THEMA_SCHLUESSEL__";
function themaJetzt() {
  const t = document.documentElement.dataset.theme;
  if (t === "light" || t === "dark") return t;
  return window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}
function themaZeigen() {
  const k = document.getElementById("thema");
  if (!k) return;
  const dunkel = themaJetzt() === "dark";
  k.textContent = dunkel ? "Dunkel" : "Hell";
  k.setAttribute("aria-pressed", dunkel ? "true" : "false");
  k.setAttribute("aria-label", "Ansicht: " + k.textContent + " (umschalten)");
}
function themaSetzen(t) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem(THEMA_SCHLUESSEL, t); } catch (e) { /* ohne Speicher gilt die Wahl bis zum Neuladen */ }
  themaZeigen();
}
(function () {
  const k = document.getElementById("thema");
  if (k) k.addEventListener("click", () => themaSetzen(themaJetzt() === "dark" ? "light" : "dark"));
  themaZeigen();
})();
// Die Prüfkette: Station ohne Tafel in dieser Studie gestrichelt (z. B. keine
// Wirtschaftlichkeit ohne Kalkulation); beim Scrollen trägt die Station, deren
// Tafel oben im Bild steht, aria-current.
(function () {
  const kette = document.getElementById("pruefkette");
  if (!kette) return;
  const stationen = [...kette.querySelectorAll("a[data-ziele]")].map(a => ({
    a, ziele: a.dataset.ziele.split(" ").map(id => document.getElementById(id)).filter(Boolean)}));
  for (const s of stationen) {
    if (!s.ziele.length) {
      s.a.classList.add("leer");
      s.a.removeAttribute("href");
      s.a.setAttribute("aria-disabled", "true");
      s.a.title = "In dieser Studie nicht gerechnet";
    } else {
      s.a.setAttribute("href", "#" + s.ziele[0].id);
    }
  }
  // Leitstand Schritt 2: Nach einem Klick gilt die gewählte Station, bis man
  // selbst scrollt. Vorher gewann die Nachbartafel auf gleicher Höhe (04 neben
  // 03) oder am Seitenende die letzte, die oben stehen konnte (Sichtprüfung
  // 1c34074).
  let gewaehlt = null;
  for (const s of stationen) s.a.addEventListener("click", () => { gewaehlt = s; setzen(s); });
  const loesen = () => { gewaehlt = null; };
  for (const ev of ["wheel", "touchstart", "keydown"]) window.addEventListener(ev, loesen, {passive: true});
  function setzen(aktiv) {
    for (const s of stationen) {
      if (s === aktiv) s.a.setAttribute("aria-current", "step"); else s.a.removeAttribute("aria-current");
    }
  }
  function markieren() {
    if (gewaehlt) return setzen(gewaehlt);
    const oben = kette.getBoundingClientRect().bottom + 8;
    let aktiv = null, best = Infinity;
    for (const s of stationen) for (const z of s.ziele) {
      const r = z.getBoundingClientRect();
      if (r.height === 0) continue;
      const d = r.top <= oben && r.bottom > oben ? 0 : Math.abs(r.top - oben);
      if (d < best) { best = d; aktiv = s; }
    }
    setzen(aktiv);
  }
  window.addEventListener("scroll", markieren, {passive: true});
  window.addEventListener("resize", markieren);
  setTimeout(markieren, 0);
})();
// Die Zahlen der Kopfzeile kommen aus Python als Rohwert; formatiert wird
// hier mit derselben zahl() (U5.8) — kein zweiter Formatweg in Python.
for (const el of document.querySelectorAll("[data-zahl]")) el.textContent = zahl(el.dataset.zahl, 0);
zeichneRechtsrahmen();
zeichneAnnahmen();
// P4: Am breiten Schirm die Werkstatt beim Laden einmal ganz ins Bild holen;
// Kopf und alles darunter bleiben mit dem Scrollen erreichbar.
const WERKSTATT_AB_PX = 1100;
if (window.matchMedia && matchMedia(`(min-width:${WERKSTATT_AB_PX}px)`).matches) {
  const w = document.getElementById("werkstatt");
  // Leitstand: die Prüfkette steht oben fest; die Werkstatt beginnt unter ihr.
  const kette = document.getElementById("pruefkette");
  const ueber = kette ? kette.getBoundingClientRect().height : 0;
  if (w) window.scrollTo(0, w.getBoundingClientRect().top + window.scrollY - 12 - ueber);
}
const ergebnis = alles();
start3d(ergebnis);
</script>
</body></html>
"""


def bild_vermerk(synthetisch: bool, kontext: dict | None = None) -> dict:
    """Wortlaute des Vermerkbands (R3).

    „Auskunft vom“ ist der Tag, an dem der Lauf die Daten geholt hat
    (`erzeugt_am`), nicht der Tag des Sicherns: das ist die ältere, also
    vorsichtigere Angabe (Chat 01, 21.11.2026). Fehlt er, sagt die Zeile das.
    Am erfundenen Datensatz trägt der Dateiname die Vorsilbe BEISPIEL_
    (DR-0027 Nachtrag 27.10.2026 (II) Ziff. 4 d).
    """
    tag = str((kontext or {}).get("erzeugt_am") or "")[:10]
    try:
        j, m, t = (int(x) for x in tag.split("-"))
        auskunft, iso = f"{t:02d}.{m:02d}.{j}", f"{j}-{m:02d}-{t:02d}"
    except ValueError:
        auskunft, iso = KT.BILD_AUSKUNFT_UNBEKANNT, "ohne-datum"
    return {"demo": KT.BILD_DEMO if synthetisch else "",
            "zeile1": KT.BILD_ZEILE1.format(dienst=ST.MARKE, auskunft=auskunft),
            "datei": (KT.BILD_VORSILBE_DEMO if synthetisch else "") + f"firn-bild-{iso}.png",
            "datei_ohne_entwurf": (KT.BILD_VORSILBE_DEMO if synthetisch else "") + f"firn-bild-ohne-entwurf-{iso}.png",
            "ohne_entwurf": KT.BILD_OHNE_ENTWURF,
            "quellen": KT.BILD_QUELLEN_DEMO if synthetisch else KT.BILD_QUELLEN,
            # Wie gedruckt: helles Papier, auch aus einem dunklen Browser (stil.DRUCK).
            "grund": ST.DRUCK["--bg"], "schrift": ST.DRUCK["--fg"], "linie": ST.DRUCK["--border"]}


# Leitstand Schritt 1 (Postfach thema-kubatur-design an Bauen, 11.12.2026,
# Beschlüsse 2 und 3): eine Prüfkette mit sechs Stationen statt der losen Folge
# von Tafeln. Die Seite behält ihre Reihenfolge (Modell in der Mitte); die Kette
# springt zu den Tafeln jeder Station und zeigt beim Scrollen, wo man steht.
# Jede Tafel der Seite gehört genau einer Station (Block 191 hält das gegen die
# erzeugte Seite). „Kennwerte“ (04) sind GRZ, GFZ und Höhen; die Baukosten-
# Kennwerte der Tafel `kennwerte-tafel` gehören zur Wirtschaftlichkeit (05).
PRUEFKETTE = (
    ("01", "Ort", ("st-ort",)),
    ("02", "Recht", ("rechtsrahmen",)),
    ("03", "Kubatur", ("steuerung", "stage")),
    ("04", "Kennwerte", ("kennzahlen", "leiste", "vergleich")),
    ("05", "Wirtschaftlichkeit", ("wirtschaft", "kennwerte-tafel", "annahmen")),
    ("06", "Voranfrage", ("st-voranfrage",)),
)
# Schlüssel im localStorage für die Wahl Hell/Dunkel (Beschluss 3).
THEMA_SCHLUESSEL = "firn-thema"


def pruefkette_html() -> str:
    """Die sechs Stationen als Sprungleiste; leere Stationen markiert das Skript."""
    teile = []
    for nr, name, ziele in PRUEFKETTE:
        teile.append(f'<li><a href="#{ziele[0]}" data-ziele="{" ".join(ziele)}">'
                     f'<span class="nr">{nr}</span> {html_escape(name)}</a></li>')
    # Der Schalter Hell/Dunkel steht rechts in derselben festen Leiste: so ist
    # er auch zu sehen, wenn die Werkstatt den Bildschirm füllt (P4).
    schalter = ('<button type="button" id="thema" class="thema" aria-pressed="false" '
                'title="Hell oder Dunkel. Die Wahl bleibt in diesem Browser gespeichert.">Hell</button>')
    return ('<nav class="pruefkette" id="pruefkette" aria-label="Prüfkette"><ol>'
            + "".join(teile) + "</ol>" + schalter + "</nav>")


def bild_knopf(synthetisch: bool) -> str:
    """Der Knopf; am echten Flurstück mit dem Hinweis wie am Export-Knopf."""
    hinweis = "" if synthetisch else f" {html_escape(KT.BILD_HINWEIS)}"
    return (f'<p class="bild-sichern"><button type="button" id="bild-sichern" class="leise">'
            f'{html_escape(KT.BILD_KNOPF)}</button> '
            f'<button type="button" id="bild-ohne-entwurf" class="leise">'
            f'{html_escape(KT.BILD_KNOPF_OHNE_ENTWURF)}</button>{hinweis}</p>')


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--kontext", default="kontext.json")
    p.add_argument("--recht", help="planungsrecht.yaml / .json (siehe recht.py --vorlage)")
    # Am öffentlichen Dienst (server.py setzt es): keine Pfade in die Seite,
    # nur Dateinamen. Ein Pfad des Servers trägt die Sitzungskennung
    # (Review 30.11.2026, Fund 1). Örtlich bleibt der Pfad, weil
    # kennzahlen.py die Datei ohne --recht aus der Studie liest.
    p.add_argument("--nur-dateinamen", action="store_true",
                   help="in der Seite nur Dateinamen statt Pfade (öffentlicher Dienst)")
    p.add_argument("--studie", help="bestehende kubatur.json als Startpunkt")
    p.add_argument("--output", default="kubatur.html")
    p.add_argument("--deckgl", default="auto",
                   help="auto | cdn | inline | Pfad zu dist.min.js. "
                        "inline backt die Bibliothek in die Seite — eine einzige Datei, "
                        "die jeder Browser lokal oeffnet")
    p.add_argument("--raster-mm", type=float, default=125.0,
                   help="Systemraster des Bausystems in mm (Standard 125, Pilotsystem)")
    p.add_argument("--wirtschaft", metavar="DATEI",
                   help="Kennwerte und Bodenrichtwert fuer den Wirtschaftlichkeitsteil "
                        "(residualwert.vorschau_daten / machbarkeit.py --interaktiv)")
    p.add_argument("--modell", metavar="PFAD",
                   help="Adresse, unter der der Server das OBJ-Modell "
                        "ausliefert (z. B. /modell/<lauf>). Ohne diese Angabe "
                        "erscheint der Knopf nicht — eine Seite ohne Server "
                        "kann das Modell nicht holen")
    p.add_argument("--kennwerte-weg", metavar="WEG",
                   help="Adresse des Kennwerte-Formulars am Server (/kennwerte/<lauf>); "
                        "ohne Angabe kein Formular (Seite ohne Server)")
    p.add_argument("--luftbild", metavar="PFAD",
                   help="Adresse, unter der der Server die Luftbildkacheln "
                        "ausliefert (z. B. /luftbild/<lauf>). Ohne diese Angabe "
                        "kein Luftbild: eine Seite ohne Server ruft keinen "
                        "Landesdienst direkt an")
    p.add_argument("--zurueck", metavar="PFAD",
                   help="Adresse, an die die gestellte Studie zurueckgeht "
                        "(server.py) — dann gibt es einen Uebernehmen-Knopf")
    p.add_argument("--annahmen", metavar="DATEI",
                   help="Annahmensatz aus machbarkeit.json — zeigt, woran die Antwort haengt")
    p.add_argument("--erschliessung", metavar="DATEI",
                   help="Kerne, Treppenhaeuser, Schachtzonen (GeoJSON in EPSG:25832 "
                        "oder JSON mit ring_lokal) — gesetzt, nicht hergeleitet")
    args = p.parse_args(argv)

    kontext_pfad = Path(args.kontext)
    kontext = json.loads(kontext_pfad.read_text())

    # Der Wirtschaftlichkeitsteil ist freiwillig: ohne Kennwerte gibt es keine
    # Zahl, und eine leere Tafel waere schlimmer als keine.
    wirtschaft = None
    if args.wirtschaft:
        wirtschaft = json.loads(Path(args.wirtschaft).read_text())
        if wirtschaft.get("format") != "firn-wirtschaft-vorschau":
            raise SystemExit(f"{args.wirtschaft}: erwartet 'firn-wirtschaft-vorschau'")
    annahmen_daten = annahmen_roh = None
    if args.annahmen:
        roh = json.loads(Path(args.annahmen).read_text())
        annahmen_roh = roh
        annahmen_daten = roh.get("annahmen", roh)
        # Diese Seite wird auch oeffentlich ausgeliefert, und die Annahmen
        # stehen als JSON im Quelltext. Was am Dienst fehlt, gehoert dort nicht
        # hinein — nicht sichtbar und auch nicht im Quelltext. Der Betreiber
        # liest es im Terminal und auf der Auskunftsseite.
        for eintrag in annahmen_daten.get("annahmen", []):
            eintrag.pop("betreiber_muss", None)
    vermerk = (wirtschaft or {}).get("vermerk")
    if vermerk and vermerk != BR.VERMERK:
        raise SystemExit("wirtschaft-vorschau.json traegt einen fremden Vermerk")
    bloecke = []
    if wirtschaft:
        bloecke.append('<div class="panel" id="wirtschaft"></div>')
    # Seit 21.11.2026 stehen die Kennwerte hier, neben der Zahl, die aus ihnen
    # entsteht (kennwerte.block, die eine Stelle; der Server ersetzt den Block
    # bei einem Formularfehler).
    if args.kennwerte_weg and annahmen_roh is not None:
        import kennwerte as KW
        lauf = args.kennwerte_weg.rstrip("/").rsplit("/", 1)[-1]
        hat = (kontext_pfad.parent / "kalkulation.k2.json").exists()
        bloecke.append(KW.block(lauf, annahmen_roh, hat, vermerk=BR.VERMERK))
    if annahmen_daten:
        bloecke.append('<div class="panel" id="annahmen"></div>')
    studie = None
    if args.studie:
        studie = json.loads(Path(args.studie).read_text())
    # Ausnutzungssuche (#164, A6): Kommt die Studie aus ausnutzung.py, steht
    # ihr Feld neben den Varianten, die sie geliefert hat.
    if (studie or {}).get("ausnutzungssuche"):
        import ausnutzung as AUS
        bloecke.insert(0, AUS.tafel_html(studie["ausnutzungssuche"]))
    wirtschaft_block = ('<div class="wgrid">' + "".join(bloecke) + "</div>"
                        if bloecke else "")
    rechtsdatei = args.recht or (studie or {}).get("recht", {}).get("datei")
    regeln = recht.lade(rechtsdatei, kontext, (studie or {}).get("regeln"))
    if studie is None:
        studie = start_studie(kontext, regeln)

    import kennzahlen
    erschliessung = (kennzahlen.lies_erschliessung(Path(args.erschliessung), kontext)
                     if args.erschliessung else studie.get("erschliessung") or [])

    kopiert = None
    einbetten = args.deckgl == "inline"
    if einbetten:
        args.deckgl = "auto"
    if args.deckgl == "auto":
        # Gesucht wird neben der Ausgabedatei, in deren vendor/ und im
        # Modulverzeichnis. Wird die Bibliothek anderswo gefunden, wandert eine
        # **Kopie neben die Seite**: Safari gibt bei file:// nur das Verzeichnis
        # des Dokuments und darunter frei, ein Pfad mit ".." wird verweigert —
        # und dann bleibt die 3D-Ansicht leer, obwohl die Datei da ist.
        ziel = Path(args.output).resolve()
        kandidaten = [ziel.parent / "deck.gl.min.js",
                      ziel.parent / "vendor" / "deck.gl.min.js",
                      Path(__file__).resolve().parent / "vendor" / "deck.gl.min.js"]
        gefunden = next((k for k in kandidaten if k.exists()), None)
        if gefunden is None:
            quelle = DECKGL_CDN
        elif gefunden.parent == ziel.parent:
            quelle = gefunden.name
        else:
            kopie = ziel.parent / "deck.gl.min.js"
            shutil.copy2(gefunden, kopie)
            kopiert = kopie
            quelle = kopie.name
    elif args.deckgl == "cdn":
        quelle = DECKGL_CDN
    else:
        quelle = args.deckgl

    synthetisch = bool(erfunden(kontext))
    warnung = ""
    if synthetisch:
        warnung = ('<p class="warn"><strong>Synthetischer Kontext.</strong> Nachbarbebauung, '
                   'Gelände und Grundstück sind erfunden — zum Ausprobieren der Bedienung. '
                   'Kein Nachweiswert. Echte Daten: siehe README, Abschnitt „Daten holen".</p>')

    luftbild = None
    if args.luftbild:
        try:
            bp = kontext["bezugspunkt"]
            luftbild = {"info": f"{args.luftbild}/info", "quelle": f"{LB.QUELLE}. {LB.NICHT_HEUTE}", "kacheln": [
                {"bild": f"{args.luftbild}/{LB.weg(nr)}",
                 "bounds": [e0 - bp["utm32_e"], n0 - bp["utm32_n"],
                            e0 + LB.KANTE_M - bp["utm32_e"], n0 + LB.KANTE_M - bp["utm32_n"]]}
                for nr, (e0, n0) in enumerate(LB.kacheln_fuer(kontext))]}
            # Mehr Karte (Gründer 11.12.2026): das Übersichtsbild unter den Kacheln.
            ue, un = LB.uebersicht_fuer(kontext)
            luftbild["uebersicht"] = {
                "bild": f"{args.luftbild}/{LB.UEBERSICHT_WEG}",
                "bounds": [ue - bp["utm32_e"], un - bp["utm32_n"],
                           ue + LB.UEBERSICHT_M - bp["utm32_e"], un + LB.UEBERSICHT_M - bp["utm32_n"]]}
        except LB.KeinLuftbild:
            luftbild = None

    sha = sha256(kontext_pfad)
    html = (
        VORLAGE
        .replace("__KONTEXT__", json.dumps(
            {**kontext, "bestand_flaechen": kennzahlen.bestand_flaechen(
                kontext, float(regeln["geschosshoehe_m"]),
                regeln["herkunft"].get("geschosshoehe_m"))}, ensure_ascii=False))
        .replace("__NETZ3D__", json.dumps(N3.fuer_3d(kontext), ensure_ascii=False, separators=(",", ":")))
        .replace("__REGELN__", json.dumps(regeln, ensure_ascii=False))
        .replace("__AMPEL_REGELN__", json.dumps(list(kennzahlen.AMPEL_REGELN), ensure_ascii=False))
        .replace("__LAGE_THEMEN__", json.dumps(list(LC.TITEL.values()), ensure_ascii=False))
        .replace("__BESTAND_UMGANG__", json.dumps(list(kennzahlen.BESTAND_UMGANG)))
        .replace("__STELLUNG__", json.dumps({
            "stellung": {s: list(w) for s, w in kennzahlen.STELLUNG.items()},
            "name": kennzahlen.STELLUNG_NAME, "abbruch": KT.ABBRUCH_NICHT_ENTHALTEN},
            ensure_ascii=False))
        .replace("__LUFTBILD__", json.dumps(luftbild, ensure_ascii=False))
        .replace("__DREI_D__", ST.drei_d_js())
        .replace("__DREI_D_MUSTER__", json.dumps(ST.DREI_D_MUSTER))
        .replace("__KURZ_FREITEXT__", json.dumps(KT.FREITEXT, ensure_ascii=False))
        .replace("__KONVERGENZ__", json.dumps(AR.fuer_kontext(kontext)["konvergenz_grad"]))
        .replace("__AUFENTHALT_DACHRAUM_M__", json.dumps(kennzahlen.AUFENTHALT_DACHRAUM_M))
        .replace("__SOLAR_ORTSRECHT__", json.dumps(kennzahlen.SOLAR_ORTSRECHT, ensure_ascii=False))
        .replace("__PFLICHT_NUTZER_GESETZT__", json.dumps(list(HK.PFLICHTFELDER_NUTZER_GESETZT)))
        .replace("__BEGRUENDUNG_MIN__", str(HK.BEGRUENDUNG_MIN_ZEICHEN))
        .replace("__BEGRUENDUNG_MAX__", str(HK.BEGRUENDUNG_MAX_ZEICHEN))
        .replace("__ABSTAND_SATZ5_M__", json.dumps(recht.ABSTAND_SATZ5_M))
        .replace("__ABSTAND_SATZ5_KLASSEN__", json.dumps(list(recht.ABSTAND_SATZ5_KLASSEN)))
        .replace("__STUDIE__", json.dumps(studie, ensure_ascii=False))
        .replace("__ERSCHLIESSUNG__", json.dumps(erschliessung, ensure_ascii=False))
        .replace("__DECKGL__", quelle)
        .replace("__WARNUNG__", warnung)
        .replace("__BILD_KNOPF__", bild_knopf(synthetisch))
        .replace("__PRUEFKETTE__", pruefkette_html())
        .replace("__THEMA_SCHLUESSEL__", THEMA_SCHLUESSEL)
        .replace("__BILD_VERMERK__", json.dumps(bild_vermerk(synthetisch, kontext), ensure_ascii=False))
        # Farben und Schrift aus stil.py (Stufe 1, D3): bis zum 08.11.2026 eine
        # eigene GitHub-Palette mit 62 festen Werten und ohne Dunkelmodus.
        .replace("__TOKENS__", ST.css())
        .replace("__RANG__", HK.fuer_javascript())
        .replace("__BELEGT__", json.dumps(list(HK.BELEGT)))
        .replace("__HK_ZEICHEN__", json.dumps(HK.ZEICHEN, ensure_ascii=False))
        .replace("__SHA__", sha)
        .replace("__TITELVORSATZ__", (BR.VERMERK + " · ") if vermerk else "")
        .replace("__VERMERK_STIL__", BR.STIL if vermerk else "")
        .replace("__VERMERK_SEITE__", BR.seitenkopf() if vermerk else "")
        .replace("__KENNUNG__", str(kontext["grundstueck"]["kennung"]))
        .replace("__FLAECHE__", f"{kontext['grundstueck']['flaeche_m2']:.0f}")
        .replace("__NACHBARN__", str(kontext["statistik"]["nachbarn"]))
        .replace("__DATUM__", date.today().isoformat())
        .replace("__RECHTSFALL__", str(regeln["rechtsfall"]))
        .replace("__RECHTSQUELLE__", str(regeln["quelle"].get("dokument") or "keine Quelle angegeben"))
        .replace("__RECHT_DATEI__", json.dumps(Path(rechtsdatei).name if (args.nur_dateinamen and rechtsdatei)
                                               else rechtsdatei))
        .replace("__RASTER_MM__", json.dumps(float(studie.get("systemraster_mm", args.raster_mm))))
        .replace("__WIRTSCHAFT__", json.dumps(wirtschaft, ensure_ascii=False))
        .replace("__ANNAHMEN__", json.dumps(annahmen_daten, ensure_ascii=False))
        .replace("__WIRTSCHAFT_BLOCK__", wirtschaft_block)
        .replace("__ZURUECK__", json.dumps(args.zurueck))
        .replace("__MODELL__", json.dumps(args.modell))
    )
    if einbetten:
        if quelle == DECKGL_CDN:
            raise SystemExit("--deckgl inline braucht die Datei lokal. Erst holen:\n"
                             "  bash vendor/holen.sh")
        bibliothek = (Path(args.output).resolve().parent / quelle).read_text(errors="replace")
        # Ein "</script" im Bibliothekstext wuerde das Skript-Element vorzeitig
        # schliessen — im Quelltext escapen, fuer den Parser identisch.
        bibliothek = bibliothek.replace("</script", "<\\/script")
        html = html.replace(f'<script src="{quelle}"></script>',
                            "<script>\n" + bibliothek + "\n</script>", 1)
        if kopiert and kopiert.exists():
            try:
                kopiert.unlink()      # die Kopie wird nicht mehr gebraucht
                kopiert = None
            except OSError:
                pass                  # in manchen Umgebungen ist Loeschen gesperrt

    Path(args.output).write_text(html)
    print(f"{args.output} geschrieben ({len(html)//1024} KB, deck.gl aus {quelle})")
    if einbetten:
        print("  deck.gl in die Seite eingebettet — eine einzige Datei, kein zweiter Zugriff")
    if kopiert:
        print(f"  deck.gl neben die Seite kopiert: {kopiert.name} "
              f"({kopiert.stat().st_size // 1024} KB) — Safari erlaubt bei lokalen Dateien "
              f"keinen Pfad oberhalb des Dokuments")
    print(f"  Rechtsrahmen: {regeln['rechtsfall']} — {regeln['quelle'].get('dokument')}")
    platzhalter = [f for f, h in regeln["herkunft"].items() if h.startswith("Platzhalter")]
    if platzhalter:
        print(f"  ACHTUNG: Platzhalter statt Festsetzung: {', '.join(platzhalter)}")
    if regeln.get("baufenster_lokal") is None:
        print("  HINWEIS: kein Baufenster — geprueft wird nur gegen die Flurstuecksgrenze")
    if synthetisch:
        print("  WARNUNG: synthetischer Kontext, kein Nachweiswert")
    return 0


if __name__ == "__main__":
    sys.exit(main())
