"""Der Schalter Neubau · Erweitern und seine Felder (Stufe 1, B2; U3).

Gründer 19.12.2026 (Karte, Trennung in Projektentwickler- und
Energieberater-Werkzeug): zwei Stellungen, Standard **Neubau**; „Bestand
halten“ und Sanierung gehören ins Energieberater-Werkzeug (DR-0029 wird von
Steuern nachgetragen). Erweitern steht nur da, wo ein Bestand bekannt ist.
Beide zeigen dieselbe Vorprüfung mit je einem Satz zur Lesart; bei Neubau
steht die Abbruchzeile. Die Stellung wandert im Adress-Fragment zur 3D-Seite
(`/kubatur/<lauf>#neubau`), dort setzt sie `bestand_umgang` der Variante.

Zielbild #163: über der Karte halbdurchsichtige Felder, ein Schalter wechselt
sie. Bis die Karte kommt (Baustein A), stehen die Felder auf der Laufseite.

Drei Festlegungen aus der Aufwandsmeldung (Chat 01 bestätigt, 07.11.2026):

* **Der Schalter ist ein Zustand der Ansicht, nicht der Daten.** Er steht in
  der Adresse (`#neubau`, `#erweitern`), nie in `kontext.json` oder der Studie.
  Ohne JavaScript stehen beide Lesarten untereinander.
* **Felder als Liste je Seite** (`NEUBAU`, `BESTAND`), nicht als fester Code:
  Ein Modul (#164, #165) hängt später ein Feld an, statt die Seite umzubauen;
  die Freischaltung (#166) filtert die Liste.
* **Keine neue Rechnung.** Alles kommt aus `machbarkeit.json`,
  `kennzahlen.json` und dem Bestandsexport. Jede Zahl trägt ihre
  Herkunftsstufe als Wort; die Farbe trägt nie allein die Bedeutung.
"""
from __future__ import annotations

import html
import json
from pathlib import Path

import bestandseite as BS
import kurztexte as KT
from sitecontext import herkunft as HK


def _lies(pfad: Path) -> dict:
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _zahl(w) -> str:
    if isinstance(w, bool) or w is None:
        return "—" if w is None else ("ja" if w else "nein")
    if isinstance(w, float):
        return f"{w:,.2f}".replace(",", " ").replace(".", ",")
    return str(w)


def _annahmen(d: dict) -> dict:
    return {a["name"]: a for a in ((d.get("annahmen") or {}).get("annahmen") or [])}


def _aus_annahme(ann: dict, name: str, titel: str, einheit: str = "") -> tuple | None:
    a = ann.get(name)
    if not a:
        return None
    return (titel, a.get("wert"), einheit, a.get("herkunft") or "nicht_ableitbar")


# ---------------------------------------------------------------- Neubau ---

def _grundstueck(d, kz, ordner):
    ann = _annahmen(d)
    return [z for z in (_aus_annahme(ann, "flurstueck", "Flurstück"),
                        _aus_annahme(ann, "grundstueck_m2", "Fläche", "m²")) if z]


def _rahmen(d, kz, ordner):
    ann = _annahmen(d)
    return [z for z in (_aus_annahme(ann, "rechtsfall", "Rechtsfall"),
                        _aus_annahme(ann, "grz_max", "GRZ höchstens"),
                        _aus_annahme(ann, "gfz_max", "GFZ höchstens"),
                        _aus_annahme(ann, "vollgeschosse_max", "Vollgeschosse höchstens"),
                        _aus_annahme(ann, "gh_max_m", "Gebäudehöhe höchstens", "m")) if z]


def _huelle(d, kz, ordner):
    v = (kz.get("varianten") or [{}])[0]
    k = v.get("kennzahlen") or {}
    if not k:
        return []
    hk = (_annahmen(d).get("bauhuelle") or {}).get("herkunft") or "platzhalter"
    return [("BGF", k.get("bgf_m2"), "m²", hk), ("GRZ", k.get("grz"), "", hk),
            ("GFZ", k.get("gfz"), "", hk), ("Gebäudeklasse", k.get("gebaeudeklasse"), "", hk),
            ("Ampel", v.get("ampel"), "", hk)]


def _lage(d, kz, ordner):
    ann = _annahmen(d)
    return [z for z in (_aus_annahme(ann, n, t) for n, t in BS.LAGE) if z]


def _solarpflicht(d, kz, ordner):
    """Je Körper: reicht rechnerisch oder nicht — Vorprüfung, Herkunft die schwächste."""
    v = (kz.get("varianten") or [{}])[0]
    raus = []
    for k in v.get("baukoerper") or []:
        s = k.get("solarpflicht") or {}
        if "reicht" not in s:
            continue
        hk = HK.schwaechste([s.get("herkunft") or "nicht_ableitbar",
                             s.get("ueberstand_herkunft") or "platzhalter"])
        raus.append((f"{k.get('id')}: Vorprüfung",
                     "reicht rechnerisch" if s["reicht"] else "reicht rechnerisch nicht", "", hk))
    return raus


NEUBAU = (("Grundstück", _grundstueck), ("Rahmen", _rahmen), ("Hülle", _huelle),
          ("Lage", _lage), ("Solarpflicht", _solarpflicht))


# --------------------------------------------------------------- Bestand ---

def _bestand_mass(d, kz, ordner):
    return BS.felder(ordner)["mass"]


def _bestand_gebaeude(d, kz, ordner):
    m = BS.felder(ordner)["masse"]
    raus = []
    for k in (m or {}).get("koerper") or []:
        for schl, titel in (("grundflaeche_m2", "Grundfläche"), ("traufhoehe_m", "Traufhöhe"),
                            ("firsthoehe_m", "Firsthöhe"), ("volumen_m3", "Volumen")):
            w = k.get(schl) or {}
            if w:
                raus.append((f"{k['id']}: {titel}", w.get("wert"), w.get("einheit", ""),
                             w.get("herkunft") or "nicht_ableitbar"))
    return raus


def _bestand_lage(d, kz, ordner):
    return BS.felder(ordner)["lage"]


BESTAND = (("Bestand im Maß", _bestand_mass), ("Gebäude", _bestand_gebaeude),
           ("Lage", _bestand_lage))


# ---------------------------------------------------------------- Ausgabe ---

def felder(ordner: Path, liste) -> list[dict]:
    d = _lies(ordner / "machbarkeit.json")
    kz = _lies(ordner / "kennzahlen.json")
    raus = []
    for titel, quelle in liste:
        zeilen = quelle(d, kz, ordner)
        if zeilen:
            raus.append({"titel": titel, "zeilen": zeilen})
    return raus


def feld_html(feld: dict) -> str:
    e = html.escape
    zeilen = "".join(
        f"<tr><td>{e(t)}</td><td class='wert{' zahl' if isinstance(w, (int, float)) and not isinstance(w, bool) else ''}'>"
        f"{e(_zahl(w))} {e(ein)}</td>"
        f"<td class='herkunft'>{e(str(h))}</td></tr>" for t, w, ein, h in feld["zeilen"])
    return (f'<div class="feld"><h3>{e(feld["titel"])}</h3>'
            f'<table>{zeilen}</table></div>')


STIL = """
.schalter{display:flex;gap:.3rem;margin:1.2rem 0 .8rem;border-bottom:1px solid var(--border)}
.schalter a{padding:.5rem .9rem;text-decoration:none;color:var(--muted);
  border-bottom:2px solid transparent;margin-bottom:-1px}
.schalter a[aria-selected=true]{color:var(--fg);border-bottom-color:var(--accent);font-weight:600}
.felder{display:grid;gap:.7rem;grid-template-columns:repeat(auto-fit,minmax(17rem,1fr));margin:.6rem 0}
.feld{background:color-mix(in oklch, var(--bg-alt) 88%, transparent);border:1px solid var(--border);
  border-radius:var(--radius-dicht);padding:.7rem .9rem;backdrop-filter:blur(6px)}
.feld h3{font-size:.8rem;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:0 0 .4rem}
.feld table{width:100%;border-collapse:collapse;font-size:.9rem}
.feld td{padding:.2rem 0;vertical-align:top}
.feld td.wert{padding-left:.5rem;overflow-wrap:anywhere}
.feld td.wert.zahl{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.feld td.herkunft{color:var(--muted);font-size:.78rem;padding-left:.5rem;white-space:nowrap}
.bestand-titel{font-size:1rem;margin:1.2rem 0 .2rem}
.lesart{margin:.4rem 0 .2rem;color:var(--muted)}
html.js #entwurf[data-modus=erweitern] .lesart.neubau,
html.js #entwurf[data-modus=neubau] .lesart.erweitern{display:none}
"""

SKRIPT = """<script>
document.documentElement.classList.add("js");
(function(){
  // Stellung aus dem Adress-Fragment: #neubau, #erweitern. Standard Neubau
  // (Gründer 19.12.2026); Erweitern nur, wenn der Schalter es anbietet, also
  // ein Bestand bekannt ist. Eine Sprungmarke in der Seite (#kennwerte) lässt
  // die Stellung, wie sie ist.
  var modus = "neubau";
  function zeige(){
    var h = location.hash.slice(1);
    if (h === "neubau" || (h === "erweitern" && document.querySelector('.schalter a[href="#erweitern"]')))
      modus = h;
    var e = document.getElementById("entwurf");
    if (e) e.setAttribute("data-modus", modus);
    document.querySelectorAll(".schalter a").forEach(function(a){
      a.setAttribute("aria-selected", a.getAttribute("href") === "#" + modus);});
    // Die Stellung geht mit zur 3D-Seite.
    document.querySelectorAll('form[action^="/kubatur/"]').forEach(function(f){
      f.setAttribute("action", f.getAttribute("action").split("#")[0] + "#" + modus);});
  }
  window.addEventListener("hashchange", zeige); zeige();
})();
</script>"""


def schalter_html(ordner: Path, k: str, neubau_rest: str = "") -> str:
    """Schalter Neubau · Erweitern über einer Seite mit ihren Feldern.

    Gründer 19.12.2026 (Karte): „Bestand halten“ ist keine Stellung mehr, das
    gehört ins Energieberater-Werkzeug. Neubau ist Standard; Erweitern steht
    nur da, wo ein Bestand bekannt ist. Die Bestandsdaten bleiben unter den
    Feldern, weil beide Stellungen sie brauchen (Abbruch bzw. Anbau). Die
    eigene Bestand-Seite mit Export ist ins Energieberater-Werkzeug gezogen
    (DR-0029-Nachtrag org#24).
    `neubau_rest` hängt unter die Felder.
    """
    e = html.escape
    nb = "".join(feld_html(f) for f in felder(ordner, NEUBAU))
    bs_felder = felder(ordner, BESTAND)
    if bs_felder:
        bestand = (f'{BS.ANFANG}<h2 class="bestand-titel">{e(KT.BESTAND_TITEL)}</h2>'
                   f'<div class="felder">{"".join(feld_html(f) for f in bs_felder)}</div>{BS.ENDE}')
        reiter = ('<a href="#neubau" role="tab" aria-selected="true">Neubau</a>'
                  '<a href="#erweitern" role="tab" aria-selected="false">Erweitern</a>')
    else:
        bestand = f'{BS.ANFANG}<p class="u">{e(KT.BESTAND_KEINER)}</p>{BS.ENDE}'
        reiter = '<a href="#neubau" role="tab" aria-selected="true">Neubau</a>'
    lesart = (f'<p class="lesart neubau">{e(KT.LESART_NEUBAU)} '
              f'<strong>{e(KT.ABBRUCH_NICHT_ENTHALTEN)}</strong></p>'
              f'<p class="lesart erweitern">{e(KT.LESART_ERWEITERN)}</p>')
    return (f"<style>{STIL}</style>"
            f'<nav class="schalter" role="tablist">{reiter}</nav>'
            f'<section id="entwurf" class="ansicht aktiv" data-modus="neubau">{lesart}'
            f'<div class="felder">{nb}</div>{neubau_rest}{bestand}</section>' + SKRIPT)
