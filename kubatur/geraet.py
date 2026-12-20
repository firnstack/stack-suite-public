"""Die Liste „Auf diesem Gerät“: Prüfungen der letzten 24 Stunden im Browser.

Tafel „Projektassistent“ (Gründer 13.12.2026). Steuern hat sie am 13.12.2026
unter vier Bedingungen freigegeben (Postfach steuern-an-bauen,
Browser-Speicher-Liste-Wortlaut); fällt eine weg, geht sie zurück an Steuern:

1. Geschrieben wird erst, wenn jemand eine Prüfung startet, nie beim
   bloßen Aufruf einer Seite.
2. Ein sichtbarer Knopf leert die Liste; Einträge älter als 24 Stunden
   werden bei jedem Aufruf gelöscht (dieselbe Frist wie der Lauf am Dienst).
3. Nichts davon geht an den Server: kein Cookie, kein Abruf, kein Formularfeld.
4. Der Datenschutztext nennt genau die Schlüssel in `SCHLUESSEL_IM_BROWSER`.

Block 206 hält alle vier fest. Kein Konto, keine Synchronisation: wer das
Gerät wechselt, hat eine leere Liste.
"""
import html

import kurztexte as KT

LISTE_SCHLUESSEL = "firn-liste"
# Alles, was der Dienst im Browser ablegt (Bedingung 4). Der Schalter
# Hell/Dunkel ist der zweite; ein dritter Schlüssel braucht einen neuen
# Satz in der Datenschutzerklärung und färbt Block 206 bis dahin rot.
SCHLUESSEL_IM_BROWSER = ("firn-thema", LISTE_SCHLUESSEL)
FRIST_MS = 24 * 3600 * 1000

STIL = """<style id="geraet-stil">
.geraet[hidden]{display:none}
.geraet h2{margin-top:0}
.geraet ul{list-style:none;margin:0 0 .6rem;padding:0;display:grid;gap:8px}
.geraet li{display:flex;flex-wrap:nowrap;justify-content:space-between;align-items:center;gap:12px;border:1px solid var(--border);
border-radius:12px;padding:10px 14px;background:var(--bg)}
.geraet li b{display:block;font-weight:600;overflow-wrap:anywhere}
.geraet li small{color:var(--muted);font-size:13px}
.geraet li>span{min-width:0}
.geraet li a{flex:none}
.assist-seite .geraet{margin-top:24px;border-top:1px solid var(--border);padding-top:20px}
p.merken{margin:20px 0 0;font-size:14px}
p.merken label{display:inline-flex;gap:8px;align-items:center;font-weight:600}
p.merken input{width:18px;height:18px;margin:0}
p.merken .klein{display:block;color:var(--muted);font-size:13px;margin:4px 0 0 26px}
.geraet .hinweis{font-size:13px;color:var(--muted);margin:.4rem 0}
.geraet button.leeren{min-height:36px;padding:0 1rem;font-size:13px;background:var(--bg);color:var(--fg);
border:1px solid var(--rand-bedien)}
</style>"""


def liste_html(titelstufe: str = "h2") -> str:
    """Der leere Rahmen; das Skript füllt ihn und zeigt ihn nur mit Einträgen."""
    e = html.escape
    return (f'<section class="geraet" hidden aria-labelledby="h-geraet">'
            f'<{titelstufe} id="h-geraet" class="etikett-geraet">{e(KT.GERAET_TITEL)}</{titelstufe}>'
            f'<ul></ul><p class="hinweis">{e(KT.GERAET_HINWEIS)}</p>'
            f'<button type="button" class="leeren">{e(KT.GERAET_LEEREN)}</button></section>')


# Lesen, Verfall, Anzeigen, Leeren. Schreibt nur beim Leeren und Verfall
# (beides löscht); nie beim Aufruf etwas Neues (Bedingung 1).
SKRIPT = """<script>(function(){
var K=__K__,FRIST=__FRIST__,TEXT=__TEXT__;
function lies(){try{var l=JSON.parse(localStorage.getItem(K)||"[]");return Array.isArray(l)?l:[]}catch(e){return[]}}
function schreib(l){try{if(l.length)localStorage.setItem(K,JSON.stringify(l));else localStorage.removeItem(K)}catch(e){}}
var jetzt=Date.now(),alle=lies(),l=alle.filter(function(x){return x&&typeof x.zeit==="number"&&jetzt-x.zeit<FRIST});
if(l.length!==alle.length)schreib(l);
var s=document.querySelector("section.geraet");if(!s||!l.length)return;
var ul=s.querySelector("ul");
l.slice().reverse().forEach(function(x){
  var li=document.createElement("li"),d=document.createElement("span"),b=document.createElement("b"),sm=document.createElement("small"),a=document.createElement("a");
  b.textContent=String(x.adresse||"").slice(0,120);
  var h=Math.max(1,Math.ceil((FRIST-(jetzt-x.zeit))/3600000));
  sm.textContent=(TEXT.wahl[x.wahl]||TEXT.wahl.neubau)+" · "+TEXT.noch.replace("{h}",h);
  a.href="/lauf/"+encodeURIComponent(String(x.k||""))+"#"+(x.wahl==="erweitern"?"erweitern":"neubau");
  a.textContent=TEXT.oeffnen;d.appendChild(b);d.appendChild(sm);li.appendChild(d);li.appendChild(a);ul.appendChild(li);});
s.hidden=false;
s.querySelector("button.leeren").addEventListener("click",function(){try{localStorage.removeItem(K)}catch(e){}ul.textContent="";s.hidden=true;});
})();</script>"""

# Schreiben: nur beim Absenden des Formulars „Prüfung starten“ UND nur, wenn
# „Diese Prüfung auf diesem Gerät merken“ eingeschaltet ist (Bedingung 1;
# Merkschalter nach Steuern 18.12.2026, Standard aus).
SCHREIBEN = """<script>(function(){
var K=__K__,FRIST=__FRIST__,f=document.querySelector("form[data-geraet]");if(!f)return;
f.addEventListener("submit",function(){
  var m=document.getElementById("geraet-merken");if(!m||!m.checked)return;
  try{var w=(f.querySelector("input[name=vorhaben]:checked")||{}).value||"neubau",jetzt=Date.now();
  var l=JSON.parse(localStorage.getItem(K)||"[]");if(!Array.isArray(l))l=[];
  l=l.filter(function(x){return x&&x.k!==f.dataset.k&&jetzt-x.zeit<FRIST});
  l.push({k:f.dataset.k,adresse:f.dataset.adresse,wahl:w,zeit:jetzt});
  localStorage.setItem(K,JSON.stringify(l.slice(-20)));}catch(e){}
});})();</script>"""


# Verfall auf JEDER Seite (Review PR 14, Fund B: der Text sagt „beim
# nächsten Aufruf“, gelöscht wurde aber nur auf Start- und Assistentenseite).
# rahmen.SKRIPT_FRUEH trägt es in den Kopf jeder eingekleideten Seite. Legt
# nie etwas an: ohne Liste kein Schreiben (Bedingung 1).
VERFALL = """try{(function(){var K=__K__,F=__FRIST__,r=localStorage.getItem(K);if(r===null)return;
var a=[];try{a=JSON.parse(r)}catch(e){}if(!Array.isArray(a))a=[];var n=Date.now();
var l=a.filter(function(x){return x&&typeof x.zeit==="number"&&n-x.zeit<F});
if(!l.length)localStorage.removeItem(K);else if(l.length!==a.length)localStorage.setItem(K,JSON.stringify(l));})()}catch(e){}"""


def _js(wert) -> str:
    import json
    return json.dumps(wert, ensure_ascii=False).replace("</", "<\\/")


# Die Wahlen aus dem Projektassistenten (kurztexte.ASSIST_WAHL), keine eigene Liste.
_TEXT = {"wahl": {w[0]: w[1] for w in KT.ASSIST_WAHL},
         "noch": KT.GERAET_NOCH, "oeffnen": KT.GERAET_OEFFNEN}
SKRIPT = (SKRIPT.replace("__K__", _js(LISTE_SCHLUESSEL)).replace("__FRIST__", str(FRIST_MS))
          .replace("__TEXT__", _js(_TEXT)))
SCHREIBEN = SCHREIBEN.replace("__K__", _js(LISTE_SCHLUESSEL)).replace("__FRIST__", str(FRIST_MS))
VERFALL = VERFALL.replace("__K__", _js(LISTE_SCHLUESSEL)).replace("__FRIST__", str(FRIST_MS))


def merkschalter_html() -> str:
    """Der Merkschalter, Standard aus. Ohne `name`: er geht nicht an den Server."""
    e = html.escape
    return (f'<p class="merken"><label><input type="checkbox" id="geraet-merken"> '
            f'{e(KT.GERAET_MERKEN)}</label> <span class="klein">{e(KT.GERAET_MERKEN_KLEIN)} '
            f'<a href="/datenschutz">Datenschutzerklärung</a>.</span></p>')


def formular_merkmale(k: str, adresse: str) -> str:
    """Attribute für das Formular „Prüfung starten“: was die Liste je Eintrag ablegt.

    Nur Daten-Attribute, kein Formularfeld: der Server bekommt sie nicht
    (Bedingung 3)."""
    e = html.escape
    return f' data-geraet data-k="{e(k)}" data-adresse="{e(adresse)}"'
