"""Die Kartenansicht von oben auf der Laufseite (Stufe 1, Baustein A1/A3).

Eine Zeichnung in SVG, kein 3D-Werkzeug: Sie braucht keine Bibliothek, läuft
am Telefon (Zoomen mit zwei Fingern macht der Browser) und druckt. Die
Aufwandsmeldung sah deck.gl in orthografischer Sicht vor; SVG ist kleiner, und
die Laufseite lädt damit keine 1,6 MB Bibliothek mehr, nur um von oben zu
schauen.

**Oben ist geografisch Nord**, nicht Gitternord: Die Zeichnung ist um die
Meridiankonvergenz gedreht (`sitecontext.ausrichtung`, die eine Stelle
dafür; ein geografischer Azimut ist der Gitterazimut plus γ). Der Nordpfeil
zeigt nach oben, der Maßstab gilt in Metern.

**Farben nur aus der Tokenquelle** (Block 89): Grundstück im Akzent, Bestand
gefüllt, Nachbarn leise. Das Luftbild liegt darunter; ohne Luftbild (erfundener
Ort, Dienst nicht erreichbar) steht die Zeichnung auf dem Grund der Seite und
sagt, warum kein Bild da ist.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import bestandseite as BS
import kurztexte as KT
import lagechips as LC
import luftbild as LB
import _pfade  # noqa: F401
from sitecontext import ausrichtung as AR
from sitecontext.belege import erfunden

STIL = """
.kartenbuehne{position:relative;margin:.8rem 0;border:1px solid var(--border);
  border-radius:var(--radius-dicht);overflow:hidden;background:var(--bg-alt)}
.kartenbuehne svg{display:block;width:100%;height:auto;max-height:70vh;touch-action:pinch-zoom}
.kartenbuehne polygon{vector-effect:non-scaling-stroke;stroke-linejoin:round}
.kartenbuehne .halo{fill:none;stroke:var(--bg);stroke-width:5;stroke-opacity:.85}
.kartenbuehne .halo.duenn{stroke-width:3}
.kartenbuehne .kasten{fill:var(--bg);fill-opacity:.9;stroke:none}
.kartenbuehne .gs{fill:color-mix(in oklch, var(--accent) 12%, transparent);stroke:var(--accent);
  stroke-width:3.5}
.kartenbuehne .nf{fill:none;stroke:var(--fg);stroke-width:1;stroke-dasharray:3 3;stroke-opacity:.6}
.kartenbuehne .nb{fill:none;stroke:var(--fg);stroke-width:1.2;stroke-opacity:.75}
.kartenbuehne .bs{fill:none;stroke:var(--fg);stroke-width:2;stroke-dasharray:6 3}
/* Gebäudenummern (P2): Schrift mit Saum wie Nordpfeil und Maßstab (.zeichen) */
.kartenbuehne .nr{font-weight:600;text-anchor:middle;dominant-baseline:middle}
.kartenbuehne .zeichen{fill:var(--fg);stroke:var(--bg);stroke-width:.4;paint-order:stroke}
.kartenbuehne figcaption{font-size:.78rem;color:var(--muted);padding:.35rem .6rem;
  background:color-mix(in oklch, var(--bg) 85%, transparent)}
.kartenbuehne .legende{display:flex;flex-wrap:wrap;gap:.2rem .9rem}
.kartenbuehne .legende i{display:inline-block;width:.8rem;height:.6rem;margin-right:.3rem;
  vertical-align:middle}
/* U1.4 Ebenen-Tafel: ohne JavaScript, über :has. Die Legende zeigt nur, was
   eingeschaltet ist, mit Quelle und Stand. */
.kartenbuehne .ebenen{display:flex;flex-wrap:wrap;gap:.2rem 1rem;margin:0 0 .3rem;padding:0;border:0}
.kartenbuehne .ebenen .gruppe{font-weight:600;margin-right:.2rem}
.kartenbuehne .ebenen label{white-space:nowrap;cursor:pointer}
.kartenbuehne .legende .q{color:var(--muted)}
.kartenbuehne:has(#eb-flurstuecke:not(:checked)) [data-ebene=flurstuecke],
.kartenbuehne:has(#eb-nachbarn:not(:checked)) [data-ebene=nachbarn],
.kartenbuehne:has(#eb-bestand:not(:checked)) [data-ebene=bestand],
.kartenbuehne:has(#eb-luftbild:not(:checked)) [data-ebene=luftbild]{display:none}
"""


# U1.1 Kartenbühne (Aufwandsmeldung 15.11.2026, Zielbild #163): Am Desktop
# füllt die Karte die Bühne in voller Höhe, Steckbrief und Felder schweben als
# Tafel rechts darüber und scrollen in sich (Gründer 08.11.2026: „nicht immer
# hoch und runter scrollen“). Das Skript legt das Flurstück in den freien Teil
# links der Tafel. Unter 1100 px untereinander wie bisher.
BUEHNE_STIL = """
@media (min-width:1100px){
  .blatt:has(.buehne.mit-karte){max-width:110rem}
  .buehne.mit-karte{position:relative;margin-top:.8rem}
  .buehne.mit-karte>.kartenbuehne{margin:0!important;height:calc(100vh - 1.5rem);min-height:34rem;
    display:flex;flex-direction:column}
  .buehne.mit-karte .kartenbuehne svg{flex:1 1 auto;min-height:0;height:100%;max-height:none}
  .buehne.mit-karte>.buehne-rechts{position:absolute;top:.8rem;right:.8rem;bottom:4.2rem;
    width:min(30rem,40%);overflow:auto;padding:.2rem 1rem .8rem;
    border:1px solid var(--rand-bedien);border-radius:10px;background:var(--bg)}
  .buehne.mit-karte .felder{grid-template-columns:minmax(0,1fr)}
}
"""


def buehne(karte: str, rechts: str) -> str:
    """Karte links, Felder rechts; ohne Karte nur die Felder."""
    if not karte:
        return rechts
    return (f'<style>{BUEHNE_STIL}</style><div class="buehne mit-karte">{karte}'
            f'<div class="buehne-rechts">{rechts}</div></div>')


def _punkte(ring) -> str:
    # Gitter (x Ost, y Nord) → Zeichnung (y nach unten).
    return " ".join(f"{p[0]:.2f},{-p[1]:.2f}" for p in ring)


def _ebene(name: str, inhalt: str) -> str:
    return f'<g data-ebene="{name}">{inhalt}</g>' if inhalt else ""


def _ringe(liste, klasse, halo: str = "halo") -> str:
    # Auf einem Luftbild trägt keine Linienfarbe allein: über dunklem Grund
    # verschwindet eine dunkle Linie, über hellem eine helle. Deshalb liegt
    # unter JEDEM Ring ein Saum in der Grundfarbe (#179, 14.11.2026: ohne Saum
    # 1,05 : 1 über dunklem Foto). Nachbarn und Flurstücke mit schmalem Saum,
    # damit die Grundstücksgrenze das Auffälligste bleibt (Gründer).
    return "".join(f'<polygon class="{halo}" points="{_punkte(r)}"/>'
                   + f'<polygon class="{klasse}" points="{_punkte(r)}"/>'
                   for r in (x.get("ring_lokal") for x in liste or []) if r)


def _nummern(ordner: Path, kontext: dict, s: float) -> str:
    """Die Nummern der Bestandskörper (P2, R1): dieselben wie im Bestand-Feld und im Maßblatt.

    Die größeren Körper kommen zuerst. Eine Nummer, die eine schon gesetzte
    überdecken würde, sucht eine andere Stelle in ihrem eigenen Körper. Passt
    so nicht jede, setzt die Karte alle kleiner (eine Schriftgröße je Karte);
    es gilt die Größe, bei der mehr stehen. Nur was dann noch keinen Platz
    hat, entfällt (Gründer 21.11.2026: bei wenigen Körpern darf keine Nummer fehlen; der
    Dom ist der Grenzfall, nicht das Vorbild). Die Bestand-Seite führt alle.
    Die Prüfung rechnet in Zeichnungseinheiten; das Skript ändert nur den
    Ausschnitt, nicht das Verhältnis Schrift zu Karte.
    """
    m = BS.masse_fuer(ordner, kontext) or {}
    gross = s * 0.028
    kandidaten = []
    for k in m.get("koerper") or []:
        ecken = (k.get("umriss") or {}).get("ecken_lokal") or []
        if len(ecken) < 3:
            continue
        flaeche = abs(_flaeche2(ecken)) / 2
        kandidaten.append((flaeche, ecken, str(k.get("id", "")).rsplit("-", 1)[-1]))
    reihe = sorted(kandidaten, key=lambda c: -c[0])
    beste = None
    for groesse in (gross, gross * NUMMER_KLEIN):
        teile = _setzen(reihe, groesse)
        if beste is None or len(teile) > len(beste[1]):
            beste = (groesse, teile)
        if len(teile) == len(reihe):
            break
    groesse, teile = beste
    return f'<g class="zeichen" font-size="{groesse:.1f}">{"".join(teile)}</g>' if teile else ""


def _setzen(reihe: list, groesse: float) -> list:
    """Setzt die Nummern in einer Schriftgröße; jede an der ersten freien Stelle
    ihres Körpers, eine ohne freie Stelle entfällt."""
    gesetzt, teile = [], []
    for _, ecken, nr in reihe:
        # Luft rundum, damit zwei Nummern nicht wie eine lesen („73“ „76“ ≠ „7376“).
        b = NUMMER_BREITE * groesse * len(nr) / 2 + NUMMER_LUFT * groesse
        h = groesse / 2 + NUMMER_LUFT * groesse
        for x, y in _stellen(ecken):
            if not any(abs(x - gx) < b + gb and abs(y - gy) < h + gh for gx, gy, gb, gh in gesetzt):
                gesetzt.append((x, y, b, h))
                teile.append(f'<text class="nr" x="{x:.2f}" y="{-y:.2f}">{html.escape(nr)}</text>')
                break
    return teile


def _flaeche2(ecken: list) -> float:
    """Doppelte vorzeichenbehaftete Fläche (Gaußsche Trapezformel)."""
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ecken, ecken[1:] + ecken[:1]))


def _innen(x: float, y: float, ecken: list) -> bool:
    """Liegt der Punkt im Umriss? (Strahlverfahren)"""
    drin = False
    for (x1, y1), (x2, y2) in zip(ecken, ecken[1:] + ecken[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            drin = not drin
    return drin


def _stellen(ecken: list) -> list:
    """Stellen für die Nummer, die beste zuerst: der Flächenschwerpunkt, wenn er
    im Körper liegt, dann ein Raster im Körper nach Nähe zu ihm."""
    a2 = _flaeche2(ecken)
    if abs(a2) < 1e-9:
        mx = sum(p[0] for p in ecken) / len(ecken)
        my = sum(p[1] for p in ecken) / len(ecken)
    else:
        mx = sum((a[0] + b[0]) * (a[0] * b[1] - b[0] * a[1])
                 for a, b in zip(ecken, ecken[1:] + ecken[:1])) / (3 * a2)
        my = sum((a[1] + b[1]) * (a[0] * b[1] - b[0] * a[1])
                 for a, b in zip(ecken, ecken[1:] + ecken[:1])) / (3 * a2)
    xs, ys = [p[0] for p in ecken], [p[1] for p in ecken]
    n = NUMMER_RASTER
    raster = [(min(xs) + (max(xs) - min(xs)) * (i + .5) / n, min(ys) + (max(ys) - min(ys)) * (j + .5) / n)
              for i in range(n) for j in range(n)]
    raster = [p for p in raster if _innen(p[0], p[1], ecken)]
    raster.sort(key=lambda p: (p[0] - mx) ** 2 + (p[1] - my) ** 2)
    return ([(mx, my)] if _innen(mx, my, ecken) else []) + raster or [(mx, my)]


# Kleinere Schrift für alle Nummern, wenn in voller Größe nicht jede passt.
NUMMER_KLEIN = 0.65
# Luft je Seite zwischen zwei Nummern, in Schriftgrößen.
NUMMER_LUFT = 0.15
# Raster der Ausweichstellen je Körper (n × n über dem umschreibenden Rechteck).
NUMMER_RASTER = 8


# Breite einer Ziffer in Schriftgrößen (Inter, halbfett ≈ 0,62) plus Luft.
NUMMER_BREITE = 0.7


def karte_html(ordner: Path, k: str, luftbild: bool = True) -> str:
    """Die Draufsicht; `luftbild=False` zeichnet nur die eigenen Daten (erster Schritt)."""
    try:
        kontext = json.loads((ordner / "kontext.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    ring = (kontext.get("grundstueck") or {}).get("ring_lokal") or []
    bp = kontext.get("bezugspunkt") or {}
    if not ring or "lat" not in bp:
        return ""
    e = html.escape
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    r = LB.RAND_M
    mx, my = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    halb = max(max(xs) - min(xs), max(ys) - min(ys)) / 2 + r
    box = f"{mx - halb:.1f} {-my - halb:.1f} {2 * halb:.1f} {2 * halb:.1f}"
    gamma = AR.fuer_kontext(kontext)["konvergenz_grad"]

    bilder, grund, start = "", "", ""
    try:
        if not luftbild:
            # Erster Veröffentlichungsschritt (Gründer 08.11.2026): die Karte
            # zeigt nur Daten, die der Dienst ohnehin hat; kein Abruf beim Land.
            raise LB.KeinLuftbild("aus")
        # U1.2: das Übersichtsbild der Gegend zuerst (darunter), von ihm aus
        # fliegt die Ansicht auf das Flurstück.
        ue, un = LB.uebersicht_fuer(kontext)
        ux, uy, us = ue - bp["utm32_e"], -(un + LB.UEBERSICHT_M - bp["utm32_n"]), LB.UEBERSICHT_M
        bilder += (f'<image class="uebersicht" onerror="luftbildFehlt(this)" href="/luftbild/{e(k)}/{LB.UEBERSICHT_WEG}" '
                   f'x="{ux:.2f}" y="{uy:.2f}" width="{us}" height="{us}" preserveAspectRatio="none"/>')
        start = f"{ux:.1f} {uy:.1f} {us} {us}"
        for nr, (e0, n0) in enumerate(LB.kacheln_fuer(kontext)):
            x0 = e0 - bp["utm32_e"]
            y0 = -(n0 + LB.KANTE_M - bp["utm32_n"])
            bilder += (f'<image onerror="luftbildFehlt(this)" href="/luftbild/{e(k)}/{LB.weg(nr)}" x="{x0:.2f}" '
                       f'y="{y0:.2f}" width="{LB.KANTE_M}" height="{LB.KANTE_M}" '
                       f'preserveAspectRatio="none"/>')
        quelle = (f'<span id="luftbild-quelle" data-ebene="luftbild" data-weg="/luftbild/{e(k)}/info">'
                  f'{e(LB.QUELLE)}. {e(LB.NICHT_HEUTE)}</span>'
                  f'<span id="luftbild-luecke" class="fehlt" hidden>{e(KT.LUFTBILD_LUECKE)}</span>')
    except LB.KeinLuftbild as grund_:
        grund = str(grund_)
        quelle = ("" if grund == "aus" else f'<span>Kein Luftbild: {e(grund)}'
                  + (" — ein Bild hier zeigte einen echten Ort unter einem erfundenen "
                     "Grundstück." if grund == "erfundener Ort" else "") + '</span>')

    # Nordpfeil und Maßstab stehen außerhalb der Drehung, in der Ecke.
    s = 2 * halb
    stab = 10 if s < 120 else 20 if s < 240 else 50
    ox, oy = mx - halb + s * 0.04, -my + halb - s * 0.05
    # Nordpfeil und Maßstab stehen auf einem Kästchen in der Grundfarbe:
    # Text braucht 4,5 : 1, und das Luftbild darunter kann alles sein.
    nx, ny = mx + halb - s * .06, -my - halb + s * .04
    kaesten = (f'<rect class="kasten" x="{nx - s * .04:.1f}" y="{ny - s * .015:.1f}" '
               f'width="{s * .08:.1f}" height="{s * .145:.1f}" rx="{s * .01:.1f}"/>'
               f'<rect class="kasten" x="{ox - s * .015:.1f}" y="{oy - s * .06:.1f}" '
               f'width="{max(stab, s * .1) + s * .03:.1f}" height="{s * .08:.1f}" rx="{s * .01:.1f}"/>')
    zeichen = (kaesten + f'<g class="zeichen" font-size="{s * 0.035:.1f}">'
               f'<path d="M{mx + halb - s * .06:.1f},{-my - halb + s * .04:.1f} '
               f'l{s * .02:.1f},{s * .06:.1f} l{-s * .04:.1f},0 z"/>'
               f'<text x="{mx + halb - s * .06:.1f}" y="{-my - halb + s * .14:.1f}" '
               f'text-anchor="middle">N</text>'
               f'<rect x="{ox:.1f}" y="{oy:.1f}" width="{stab}" height="{s * .008:.2f}"/>'
               f'<text x="{ox:.1f}" y="{oy - s * .012:.1f}">{stab} m</text></g>')
    ebenen = {
        "luftbild": _ebene("luftbild", bilder),
        "flurstuecke": _ebene("flurstuecke", _ringe(kontext.get("nachbar_flurstuecke"), "nf", "halo duenn")),
        "nachbarn": _ebene("nachbarn", _ringe(kontext.get("nachbarbebauung"), "nb", "halo duenn")),
        "bestand": _ebene("bestand", _ringe((kontext.get("bestand") or {}).get("gebaeude"), "bs")
                          + _nummern(ordner, kontext, s)),
    }
    # Die Grenze zuletzt und immer: Sie ist die Frage, der Bestand liegt in ihr.
    inhalt = "".join(ebenen.values()) + _ringe([{"ring_lokal": ring}], "gs")
    return (f'<style>{STIL}</style>' + (LUECKE_SKRIPT if bilder else "")
            + f'<figure class="kartenbuehne" style="margin:.8rem 0">'
            # P2: die Lage-Chips oben links (am erfundenen Ort keine: dort
            # gibt es keine Landesdatei, die etwas über den Ort sagt)
            + ("" if erfunden(kontext) else f"<style>{LC.STIL}</style>" + LC.chips_html(ordner))
            + f'<svg viewBox="{box}" data-ziel="{box}" data-start="{start}" role="img" '
            f'aria-label="Grundstück von oben, Norden oben">'
            f'<g transform="rotate({gamma:.4f} {mx:.2f} {-my:.2f})">{inhalt}</g>{zeichen}</svg>'
            f'<figcaption>{tafel_und_legende(kontext, ebenen)}{quelle}</figcaption></figure>'
            + SKRIPT)


# Fehlende Luftbildkachel (Chat 01, 20.11.2026): einmal neu anfordern, dann
# den Satz unter der Karte zeigen — sichtbar nur bei einem Fehler, ohne
# Ursache (onerror kennt sie nicht). Steht VOR den Bildern, damit der
# Rückruf schon da ist, wenn eine Kachel fehlschlägt.
LUECKE_SKRIPT = """<script>function luftbildFehlt(b){
  if(!b.dataset.wieder){b.dataset.wieder="1";var h=b.getAttribute("href");
    b.setAttribute("href",h+(h.indexOf("?")<0?"?":"&")+"wieder=1");return;}
  var s=document.getElementById("luftbild-luecke"); if(s) s.hidden=false;
}</script>"""


# U1.4: Gruppen der Ebenen-Tafel. „Planungsrecht“ und „Risiken“ haben auf
# dieser Karte noch keine Ebene (Risiken als Kartenbild: U1.3, ruht); eine
# leere Gruppe steht nicht da. Die Grenze des Grundstücks ist nicht schaltbar.
EBENEN = (
    # (Gruppe, Name, Beschriftung, Muster der Legende)
    ("Grundlagen", "flurstuecke", "Flurstücke", "border:1px dashed var(--fg)"),
    ("Grundlagen", "bestand", "Bestand", "border:2px dashed var(--fg)"),
    ("Grundlagen", "nachbarn", "Nachbarbebauung", "border:1px solid var(--fg)"),
    ("Bild", "luftbild", "Luftbild", "background:var(--muted)"),
)


def _quelle_stand(kontext: dict, name: str) -> str:
    """Quelle und Stand je Ebene, aus dem Kontext; fehlt der Stand, steht nur die Quelle."""
    if erfunden(kontext):
        # Block 71: am erfundenen Ort kein echter Quellname.
        return "erfunden (Demo-Datensatz)"
    b = kontext.get("bestand") or {}
    g = kontext.get("grundstueck") or {}
    if name in ("grundstueck", "flurstuecke"):
        st = str(g.get("kataster_stand") or g.get("stand") or "")[:10]
        return "ALKIS (Liegenschaftskataster)" + (f", Stand {st}" if st else "")
    if name == "bestand":
        st = str(b.get("stand_alkis") or "")[:10]
        return "ALKIS und 3D-Gebäudemodell LoD2" + (f", Stand {st}" if st else "")
    if name == "nachbarn":
        return "3D-Gebäudemodell LoD2"
    if name == "luftbild":
        return LB.QUELLE
    return ""


def tafel_und_legende(kontext: dict, ebenen: dict) -> str:
    """Die Ebenen-Tafel (Schalter je vorhandener Ebene) und die Legende dazu."""
    e = html.escape
    da = [x for x in EBENEN if ebenen.get(x[1])]
    gruppen = []
    for gruppe in dict.fromkeys(x[0] for x in da):
        gruppen.append(f'<span><span class="gruppe">{e(gruppe)}</span>' + "".join(
            f'<label><input type="checkbox" id="eb-{n}" checked> {e(b)}</label> '
            for g_, n, b, _ in da if g_ == gruppe) + "</span>")
    tafel = (f'<fieldset class="ebenen" aria-label="Ebenen der Karte">{"".join(gruppen)}</fieldset>'
             if gruppen else "")
    eintraege = ['<span><i style="border:2px solid var(--accent)"></i>Grundstück '
                 f'<span class="q">· {e(_quelle_stand(kontext, "grundstueck"))}</span></span>']
    eintraege += [f'<span data-ebene="{n}"><i style="{m}"></i>{e(b)} '
                  f'<span class="q">· {e(_quelle_stand(kontext, n))}</span></span>'
                  for _, n, b, m in da if n != "luftbild"]
    return tafel + '<span class="legende">' + "".join(eintraege) + "</span>"


# Den Quellenhinweis mit dem Bildflugdatum nachladen; die Seite wartet nicht
# auf den Landesdienst. Ohne JavaScript bleibt „Luftbild: Geobasis NRW“ stehen.
#
# U1.1/U1.2: Das Skript legt den Ausschnitt (data-ziel) in den Teil der Karte,
# den die schwebende Tafel frei lässt, und fliegt beim Laden vom Übersichts-
# bild (data-start) dorthin. Wer reduzierte Bewegung eingestellt hat, sieht
# gleich das Ziel. Ohne JavaScript bleibt der feste Ausschnitt.
SKRIPT = """<script>(function(){
  var q=document.getElementById("luftbild-quelle");
  if(q&&window.fetch) fetch(q.dataset.weg).then(function(r){return r.ok?r.json():null;})
   .then(function(d){ if(d&&d.hinweis) q.textContent=d.hinweis; }).catch(function(){});
  var svg=document.querySelector(".kartenbuehne svg"); if(!svg) return;
  var zahl=function(t){return (t||"").split(" ").map(Number);};
  var ziel=zahl(svg.dataset.ziel), start=svg.dataset.start?zahl(svg.dataset.start):null;
  function frei(){
    var r=svg.getBoundingClientRect(), t=document.querySelector(".buehne.mit-karte>.buehne-rechts");
    var links=r.width;
    if(t&&getComputedStyle(t).position==="absolute"){
      var tr=t.getBoundingClientRect(); links=Math.max(r.width*0.4, tr.left-r.left-12);}
    return {w:r.width,h:r.height,frei:links};
  }
  function box(b,m){ // b = [x,y,s]: s passt in den freien Teil, Rest der Karte drumherum
    var s=Math.max(b[2]/m.frei, b[2]/m.h), vw=m.w*s, vh=m.h*s;
    return [b[0]-(m.frei*s-b[2])/2, b[1]-(vh-b[2])/2, vw, vh];
  }
  function setze(v){svg.setAttribute("viewBox",v.map(function(x){return x.toFixed(2);}).join(" "));}
  function einpassen(){var m=frei(); if(m.w&&m.h) setze(box([ziel[0],ziel[1],ziel[2]],m));}
  var ruhig=window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches;
  var m=frei();
  if(start&&!ruhig&&m.w&&m.h){
    var a=box([start[0],start[1],start[2]],m), z=box([ziel[0],ziel[1],ziel[2]],m), t0=null, D=1400;
    var flug=function(t){ if(t0===null) t0=t; var u=Math.min(1,(t-t0)/D), k=u<.5?2*u*u:1-Math.pow(-2*u+2,2)/2;
      setze(a.map(function(x,i){return x+(z[i]-x)*k;})); if(u<1) requestAnimationFrame(flug); };
    setze(a); requestAnimationFrame(flug);
  } else einpassen();
  window.addEventListener("resize", einpassen);
})();</script>"""
