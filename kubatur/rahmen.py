"""Der Seitenrahmen des Dienstes: Kopf, Fuß und Erprobungsleiste (Design-Release A1).

Vorfall (Sichtprüfung 13.12.2026, Seitenkarte der Konzept-Leinwand): Jede
Seite des Dienstes sah anders aus. Die Startseite hatte keinen Kopf, die
Auskunft eine Wortmarke als Absatz, die 3D-Seite einen eigenen Schalter
Hell/Dunkel, Kontakt und Rechtstexte gar keinen. Die Vorlagen der Leinwand
(Start, Lauf, Ergebnis, Kontakt, Rechtstext …) haben alle denselben Rahmen:
oben ein Kopf auf `--bg-alt` mit Wortmarke, „So funktioniert es“, „Kontakt“
und dem Schalter Hell/Dunkel; unten ein Fuß mit den Rechtslinks und dem
Cookie-Satz; ganz unten die Erprobungsleiste.

**Eine Stelle.** Den Kopf setzt `einkleiden()` in jede HTML-Seite, die der
Server ausliefert (`server._sende`); die Seiten selbst wissen nichts von ihm.
Steht der Vermerk der Beispielrechnung auf der Seite, bleibt er das Erste
(DR-0027 9.2), der Kopf kommt darunter.

**Der Schalter ist derselbe wie auf der 3D-Seite**: er setzt `data-theme` am
Wurzelelement und merkt sich die Wahl unter `THEMA_SCHLUESSEL` in diesem
Browser. Ohne Wahl folgt die Seite dem System. Farben stehen nur in stil.py.
Seiten, die es nur hell gibt (Voranfrage), führen keine Dunkelwerte; dort
schaltet der Schalter nichts um, und er sagt es.
"""
from __future__ import annotations

import html

import stil as ST
import geraet as GE

# Derselbe Schlüssel wie oberflaeche.THEMA_SCHLUESSEL (Block 204 hält beide gleich).
THEMA_SCHLUESSEL = "firn-thema"
WERKZEUG = "Machbarkeit"
AKTUELL = ' aria-current="page"'   # außerhalb der f-Zeichenkette (Python 3.9)
NAVIGATION = (("/so-funktioniert-es", "So funktioniert es"), ("/kontakt", "Kontakt"))
MERKMAL = 'class="rahmen-kopf"'
STIL_MERKMAL = 'id="rahmen-stil"'

_SONNE = ('<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
          'stroke-width="1.6" aria-hidden="true"><circle cx="8" cy="8" r="3"/>'
          '<path d="M8 1v2M8 13v2M1 8h2M13 8h2M3 3l1.4 1.4M11.6 11.6L13 13M3 13l1.4-1.4M11.6 4.4L13 3"/></svg>')
_MOND = ('<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
         'stroke-width="1.6" aria-hidden="true"><path d="M13.5 10A6 6 0 0 1 6 2.5a6 6 0 1 0 7.5 7.5z"/></svg>')

# Nur Tokens aus stil.py (--bg, --bg-alt, --border, --fg, --muted, --accent …),
# keine eigenen Farbwerte.
STIL = """
html{scroll-padding-top:1rem}
body.gerahmt{padding-top:0;padding-bottom:4.5rem;min-height:100vh;overflow-x:clip}
/* Kopf und Vermerk über die ganze Breite, auch wenn die Seite selbst einen
   Rand hat (3D-Seite 1,5rem, Voranfrage 920 px mittig). */
body.gerahmt>.rahmen-kopf,body.gerahmt>.vermerk-seite{margin-left:calc(50% - 50vw);margin-right:calc(50% - 50vw)}
body.gerahmt>.rahmen-kopf{margin-bottom:1.2rem}
body.gerahmt>.vermerk-seite{margin-top:0;margin-bottom:0}
body.gerahmt>.blatt{flex:1 0 auto}
/* Die 3D-Seite hat ihren Schalter in der Prüfkette; mit dem Rahmen gilt der im Kopf. */
body.gerahmt #thema{display:none}
body.gerahmt .drucken{top:88px}
.rahmen-kopf{display:flex;align-items:center;gap:20px;min-height:64px;padding:6px 24px;
  background:var(--bg-alt);border-bottom:1px solid var(--border);flex-wrap:wrap;box-sizing:border-box;
  font:15px/1.5 var(--font)}
.rahmen-kopf .marke{display:flex;align-items:baseline;gap:10px;margin:0;font-size:20px}
.rahmen-kopf .marke a{color:var(--fg);text-decoration:none;font-weight:700;letter-spacing:-.01em}
.rahmen-kopf .werkzeug{color:var(--muted);font-size:13px;font-weight:400;letter-spacing:0}
.rahmen-kopf nav{margin-left:auto;display:flex;align-items:center;gap:20px;flex-wrap:wrap}
.rahmen-kopf nav a{color:var(--muted);text-decoration:none;font-size:14px;font-weight:500}
.rahmen-kopf nav a[aria-current=page]{color:var(--fg)}
.rahmen-kopf nav a[aria-current=page]{box-shadow:inset 0 -2px 0 var(--accent)}
.thema-wahl{display:flex;gap:2px;border:1px solid var(--rand-bedien);border-radius:100px;padding:2px}
.thema-wahl button{width:32px;height:28px;min-height:0;padding:0;border:0;border-radius:100px;
  background:transparent;color:var(--muted);display:flex;align-items:center;justify-content:center;cursor:pointer}
.thema-wahl button[aria-checked=true]{background:var(--accent-tint);color:var(--accent-hover)}
.rahmen-fuss{margin-top:2rem;border-top:1px solid var(--border);background:var(--bg-alt);
  padding:18px 24px;color:var(--muted);font:12px/1.55 var(--font)}
.rahmen-fuss .innen{max-width:1120px;display:flex;flex-direction:column;gap:6px}
.rahmen-fuss p{margin:0;padding:0;border:0;font-size:12px;color:var(--muted)}
.rahmen-fuss a{color:var(--muted)}
.rahmen-fuss .rechtslinks{display:flex;gap:6px 18px;flex-wrap:wrap}
.rahmen-fuss .rechtslinks a{text-decoration:none}
.rahmen-fuss .mangel-fuss{color:var(--status-fehlt)}
.erprobung,.erprobung-fest{position:fixed;left:0;right:0;bottom:0;z-index:20;margin:0;padding:8px 24px;
  font:12px/1.45 var(--font);text-align:center;color:var(--fg);background:var(--accent-tint);
  border:0;border-top:2px solid var(--accent)}
@media (max-width:600px){body.gerahmt table{display:block;max-width:100%;overflow-x:auto}.rahmen-kopf{padding:8px 16px;gap:10px}.rahmen-kopf nav{gap:12px}
  .rahmen-kopf .werkzeug,.rahmen-kopf nav a{display:none}.erprobung,.erprobung-fest{padding:8px 16px;text-align:left}}
@media print{.rahmen-kopf,.rahmen-fuss .rechtslinks,.erprobung,.erprobung-fest{display:none}
  body.gerahmt{padding:0}}
"""

# Vor dem ersten Zeichnen: die gemerkte Wahl setzen (sonst blitzt die Seite
# in der Systemfarbe auf). Danach der Schalter.
# Dazu der Verfall der Liste „Auf diesem Gerät“ (geraet.VERFALL), damit
# Einträge älter als 24 Stunden auf jeder Seite verschwinden.
SKRIPT_FRUEH = ("<script>try{var t=localStorage.getItem(%s);"
                "if(t==='light'||t==='dark')document.documentElement.dataset.theme=t}catch(e){}"
                % ('"' + THEMA_SCHLUESSEL + '"')) + GE.VERFALL + "</script>"
SKRIPT = """<script>(function(){
var K="__K__",w=document.querySelector(".thema-wahl");if(!w)return;
function jetzt(){var t=document.documentElement.dataset.theme;if(t==="light"||t==="dark")return t;
return window.matchMedia&&matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light"}
function zeigen(){var j=jetzt();w.querySelectorAll("button").forEach(function(b){
b.setAttribute("aria-checked",b.dataset.thema===j?"true":"false")});
var k=document.getElementById("thema");if(k){k.textContent=j==="dark"?"Dunkel":"Hell";
k.setAttribute("aria-pressed",j==="dark"?"true":"false")}}
w.querySelectorAll("button").forEach(function(b){b.addEventListener("click",function(){
document.documentElement.dataset.theme=b.dataset.thema;try{localStorage.setItem(K,b.dataset.thema)}catch(e){}
zeigen()})});
var k=document.getElementById("thema");if(k)k.addEventListener("click",function(){setTimeout(zeigen,0)});
zeigen()})();</script>""".replace("__K__", THEMA_SCHLUESSEL)


def schalter(hell_nur: bool = False) -> str:
    titel = (' title="Diese Seite gibt es nur hell (Dokument zum Drucken)."' if hell_nur else "")
    return (f'<div class="thema-wahl" role="radiogroup" aria-label="Darstellung"{titel}>'
            f'<button type="button" role="radio" aria-checked="true" aria-label="Hell" data-thema="light">{_SONNE}</button>'
            f'<button type="button" role="radio" aria-checked="false" aria-label="Dunkel" data-thema="dark">{_MOND}</button>'
            '</div>')


def kopf(aktiv: str = "", hell_nur: bool = False) -> str:
    """Der Kopf jeder Seite. `aktiv` ist der Weg der Seite (für aria-current).
    Seiten, die es nur hell gibt (Dokumente zum Drucken), zeigen keinen
    Schalter: er hätte dort „Dunkel“ angezeigt und nichts geändert."""
    links = "".join(
        f'<a href="{weg}"{AKTUELL if weg == aktiv else ""}>{html.escape(name)}</a>'
        for weg, name in NAVIGATION)
    return (f'<header {MERKMAL}><p class="marke"><a href="/">{html.escape(ST.MARKE)}</a>'
            f'<span class="werkzeug">{WERKZEUG}</span></p>'
            f'<nav aria-label="Hauptnavigation">{links}{"" if hell_nur else schalter()}</nav></header>')


def fuss(rechtslinks: str, saetze: list[str]) -> str:
    """Der Fuß: Rechtslinks in einer Zeile, darunter die Sätze (HTML, schon geschützt)."""
    teile = "".join(f"<p>{s}</p>" for s in saetze if s)
    return (f'<footer class="rahmen-fuss"><div class="innen">'
            f'<p class="rechtslinks">{rechtslinks}</p>{teile}</div></footer>')


def _weg_aus_seite(seite: str) -> str:
    for weg, name in NAVIGATION:
        if f"<title>{html.escape(name)}" in seite or f"<title>{name}" in seite:
            return weg
    if "<title>Kontakt</title>" in seite:
        return "/kontakt"
    return ""


def einkleiden(seite: str) -> str:
    """Kopf, Stil und Schalter in eine fertige Seite. Unverändert, wenn sie
    schon eingekleidet ist oder kein Dokument mit <head> ist (kurze Fehlerseiten)."""
    if "</head>" not in seite or STIL_MERKMAL in seite:
        return seite
    hell_nur = "prefers-color-scheme" not in seite
    seite = seite.replace("</head>", f'<style id="rahmen-stil">{STIL}</style>{SKRIPT_FRUEH}</head>', 1)
    k = "" if MERKMAL in seite else kopf(_weg_aus_seite(seite), hell_nur)
    if not k:
        pass
    elif '<div class="vermerk-seite">' in seite:
        i = seite.index("</div>", seite.index('<div class="vermerk-seite">')) + len("</div>")
        seite = seite[:i] + k + seite[i:]
    else:
        i = seite.find("<body")
        if i < 0:
            return seite
        j = seite.index(">", i) + 1
        seite = seite[:j] + k + seite[j:]
    # Die Klasse am <body> trägt Abstand und Fußlage.
    i = seite.find("<body")
    tag = seite[i:seite.index(">", i) + 1]
    if 'class="' in tag:
        neu = tag.replace('class="', 'class="gerahmt ', 1)
    else:
        neu = tag[:-1] + ' class="gerahmt">'
    seite = seite[:i] + neu + seite[i + len(tag):]
    if "</body>" in seite:
        seite = seite.replace("</body>", SKRIPT + "</body>", 1)
    else:
        seite += SKRIPT
    return seite
