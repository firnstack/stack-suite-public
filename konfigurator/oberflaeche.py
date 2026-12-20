#!/usr/bin/env python3
"""
Erzeugt die Konfigurator-Oberflaeche als eine einzelne HTML-Datei.

Bezug: Gruendungsdokument Paragraph 5.3 B (Konfigurator: links Parameter,
       Mitte Live-Ansicht, rechts Live-Konsequenzen) · DR-0014 14.3, Nachtrag

WAS DIESE OBERFLAECHE NICHT TUT: rechnen. Sie blaettert in einem
Variantensatz, den varianten.py mit der Nachweisschicht erzeugt hat. Damit
gibt es die Mengenregel weiterhin genau einmal (Auflage 4 des Nachtrags).
Das ist zugleich die ehrliche Lesart von 'Filter, kein Generator': ein
diskreter, aufgezaehlter Parameterraum, kein Suchergebnis.

Die Mittelansicht zeigt bewusst die AUFGELOESTE Rasterfuellung, nicht eine
graue Wand. Bei einem Rastersystem ist genau das die interessante
Information - man sieht, wie die Kubatur in Bauteile zerfaellt, und wo das
Raster nicht aufgeht.

Kein 3D und kein IFC. Das ist der Projekt-Viewer, ein eigener Baustein.

Nutzung:
    python3 oberflaeche.py varianten.json --output konfigurator.html
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

VORLAGE = """<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<title>Konfigurator — Prototyp</title><style>
 *{box-sizing:border-box}
 body{font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;
      margin:0;padding:1.5rem;color:#1f2328;background:#fff}
 h1{font-size:1.35rem;margin:0 0 .2rem} .u{color:#57606a;margin:0 0 1rem;font-size:.9rem}
 .warn{background:#fff8c5;border-left:3px solid #d4a72c;padding:.6rem .9rem;
       margin:0 0 1.2rem;font-size:.88rem;border-radius:0 4px 4px 0}
 .grid{display:grid;grid-template-columns:220px 1fr 260px;gap:1.2rem;align-items:start}
 .panel{border:1px solid #d8dee4;border-radius:8px;padding:1rem;background:#f6f8fa}
 .panel h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.04em;
           color:#57606a;margin:0 0 .8rem}
 label{display:block;font-size:.85rem;margin:.9rem 0 .25rem;color:#57606a}
 select{width:100%;padding:.4rem;border:1px solid #d8dee4;border-radius:5px;
        background:#fff;font-size:.9rem}
 .stage{border:1px solid #d8dee4;border-radius:8px;padding:1rem;background:#fff;text-align:center}
 .kpi{margin-bottom:.9rem}
 .kpi .z{font-size:1.5rem;font-weight:600;line-height:1.1}
 .kpi .l{color:#57606a;font-size:.78rem}
 .kpi .s{color:#57606a;font-size:.75rem;margin-top:.15rem}
 code{font:.8rem ui-monospace,Menlo,monospace;background:#eef1f4;padding:.08rem .3rem;border-radius:3px}
 table{border-collapse:collapse;width:100%;font-size:.85rem;margin-top:1.4rem}
 th,td{text-align:right;padding:.35rem .5rem;border-bottom:1px solid #d8dee4}
 th:first-child,td:first-child{text-align:left}
 th{color:#57606a;font-size:.72rem;text-transform:uppercase;letter-spacing:.03em}
 tr.aktiv{background:#ddf4e4;font-weight:600}
 .fuss{margin-top:1.8rem;color:#57606a;font-size:.8rem;border-top:1px solid #d8dee4;padding-top:.8rem}
</style></head><body>
<h1>Konfigurator — Prototyp</h1>
<p class="u">Entscheiden statt Zeichnen: Parameter links, Wirkung rechts.</p>
<div class="warn"><strong>Prototyp zum Lernen.</strong> Diese Oberfläche rechnet
nicht — sie blättert in einem vorab erzeugten Variantensatz, damit die
Mengenregel nur an einer Stelle existiert. Kein 3D, kein IFC: Das ist der
Projekt-Viewer und ein eigener Baustein. Zweck ist herauszufinden, welche
Fragen sich beim Benutzen stellen.</div>

<div class="grid">
  <div class="panel">
    <h2>Parameter</h2>
    <label for="typ">Bauteiltyp</label><select id="typ"></select>
    <label for="laenge">Wandlänge</label><select id="laenge"></select>
    <label for="hoehe">Geschosshöhe</label><select id="hoehe"></select>
    <p class="u" style="margin-top:1.2rem;font-size:.78rem">Nur diskrete Werte —
    der Parameterraum wird aufgezählt, nicht durchsucht.</p>
  </div>

  <div class="stage">
    <div id="ansicht"></div>
    <p class="u" style="margin:.6rem 0 0;font-size:.8rem">Ansicht der Wand in
    Rasterauflösung — jedes Rechteck ist ein Bauteil im Materialpass.</p>
  </div>

  <div class="panel">
    <h2>Konsequenzen</h2>
    <div id="konsequenzen"></div>
  </div>
</div>

<table id="vergleich"><thead><tr>
  <th>Länge</th><th>Höhe</th><th>Bauteile</th><th>Index</th><th>Restwert J25</th><th>Verschnitt</th>
</tr></thead><tbody></tbody></table>

<p class="fuss" id="fuss"></p>

<script>
const DATEN = __DATEN__;
const V = DATEN.varianten;
const el = id => document.getElementById(id);
const einzig = f => [...new Set(V.map(f))].sort((a,b)=>String(a).localeCompare(String(b),'de',{numeric:true}));

function fuelle(sel, werte, fmt){
  sel.innerHTML = werte.map(w=>`<option value="${w}">${fmt?fmt(w):w}</option>`).join('');
}
fuelle(el('typ'), einzig(v=>v.bauteiltyp_ref));
fuelle(el('laenge'), einzig(v=>v.parameter.wandlaenge_m), w=>w+' m');
fuelle(el('hoehe'), einzig(v=>v.parameter.geschosshoehe_m), w=>w.toFixed(2)+' m');

function aktuell(){
  return V.find(v => v.bauteiltyp_ref===el('typ').value
    && String(v.parameter.wandlaenge_m)===el('laenge').value
    && String(v.parameter.geschosshoehe_m)===el('hoehe').value);
}

function zeichne(v){
  const {spalten, lagen} = v.raster;
  const B=460, H=260, mx=10;
  const bw=(B-2*mx)/spalten, bh=(H-2*mx)/lagen;
  let s=`<svg viewBox="0 0 ${B} ${H}" style="width:100%;max-width:${B}px;height:auto">`;
  s+=`<rect x="0" y="0" width="${B}" height="${H}" fill="#fff"/>`;
  for(let r=0;r<lagen;r++){
    // Versatz je Lage: halber Stein, wie im Mauerwerksverband ueblich
    const off=(r%2)*bw/2;
    for(let c=-1;c<=spalten;c++){
      const x=mx+c*bw+off, y=mx+(lagen-1-r)*bh;
      if(x+bw<mx-0.01||x>B-mx+0.01) continue;
      const x0=Math.max(x,mx), x1=Math.min(x+bw,B-mx);
      s+=`<rect x="${x0.toFixed(1)}" y="${y.toFixed(1)}" width="${(x1-x0).toFixed(1)}"
           height="${(bh-0.8).toFixed(1)}" fill="#dbe4ee" stroke="#8fa6bd" stroke-width="0.5"/>`;
    }
  }
  s+=`</svg>`;
  el('ansicht').innerHTML=s;
}

function konsequenzen(v){
  const idx=v.zirkularitaetsindex||{};
  const rw=(v.restwert||[]).find(r=>r.jahre===25);
  const amp={gruen:['#1a7f37','zerstörungsfrei lösbar'],gelb:['#9a6700','bedingt lösbar'],
             rot:['#cf222e','kritisch']}[v.demontage.status]||['#57606a','unbekannt'];
  let h='';
  h+=`<div class="kpi"><div class="z">${v.menge}</div><div class="l">Bauteile</div>
      <div class="s"><code>${v.raster.spalten} × ${v.raster.lagen}</code></div></div>`;
  h+=`<div class="kpi"><div class="z">${idx.wert!=null?idx.wert.toFixed(2):'—'}</div>
      <div class="l">Zirkularitätsindex</div>
      <div class="s">${idx.vergleichbar?'massegewichtet':'anzahlgewichtet — nicht vergleichbar'}</div></div>`;
  h+=`<div class="kpi"><div class="z" style="color:${amp[0]}">${amp[1]}</div>
      <div class="l">Demontage</div></div>`;
  if(rw) h+=`<div class="kpi"><div class="z">${rw.gesamt.toFixed(2)} ${rw.waehrung}</div>
      <div class="l">Restwert Jahr 25</div></div>`;
  const r=v.rest_mm;
  h+=`<div class="kpi"><div class="z">${r.laenge.toFixed(0)} / ${r.hoehe.toFixed(0)} mm</div>
      <div class="l">Rest im Raster (Länge / Höhe)</div>
      <div class="s">${(r.laenge||r.hoehe)?'Raster geht nicht auf — Passstücke nötig':'Raster geht auf'}</div></div>`;
  el('konsequenzen').innerHTML=h;
}

function tabelle(v){
  const rows=V.filter(x=>x.bauteiltyp_ref===v.bauteiltyp_ref)
    .sort((a,b)=>a.parameter.wandlaenge_m-b.parameter.wandlaenge_m
      || a.parameter.geschosshoehe_m-b.parameter.geschosshoehe_m);
  document.querySelector('#vergleich tbody').innerHTML = rows.map(x=>{
    const rw=(x.restwert||[]).find(r=>r.jahre===25);
    const rest=(x.rest_mm.laenge||x.rest_mm.hoehe)
      ? `${x.rest_mm.laenge.toFixed(0)}/${x.rest_mm.hoehe.toFixed(0)} mm` : '—';
    return `<tr class="${x.id===v.id?'aktiv':''}">
      <td>${x.parameter.wandlaenge_m} m</td><td>${x.parameter.geschosshoehe_m.toFixed(2)} m</td>
      <td>${x.menge}</td><td>${x.zirkularitaetsindex?.wert?.toFixed(2)??'—'}</td>
      <td>${rw?rw.gesamt.toFixed(2):'—'}</td><td>${rest}</td></tr>`;
  }).join('');
}

function aktualisiere(){
  const v=aktuell();
  if(!v){el('ansicht').innerHTML='<p class="u">Diese Kombination gibt es im Variantensatz nicht.</p>';
         el('konsequenzen').innerHTML='';return;}
  zeichne(v); konsequenzen(v); tabelle(v);
}
['typ','laenge','hoehe'].forEach(id=>el(id).addEventListener('change',aktualisiere));
el('fuss').textContent = `${V.length} Varianten · Datenklasse ${DATEN.datenklasse} · ${DATEN.hinweis}`;
aktualisiere();
</script></body></html>
"""


def main() -> None:
    p = argparse.ArgumentParser(description="Konfigurator-Oberflaeche erzeugen")
    p.add_argument("varianten", help="varianten.json aus varianten.py")
    p.add_argument("--output", default="konfigurator.html")
    args = p.parse_args()

    daten = json.loads(Path(args.varianten).read_text(encoding="utf-8"))
    html = VORLAGE.replace("__DATEN__", json.dumps(daten, ensure_ascii=False))
    Path(args.output).write_text(html, encoding="utf-8")
    print(f"Oberflaeche geschrieben: {args.output}")
    if daten.get("datenklasse") == "K2":
        print("Achtung: enthaelt Restwertangaben (K2) — nicht in ein oeffentliches Repo.")


if __name__ == "__main__":
    main()
