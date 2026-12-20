# render · was das Renderpaket verbraucht

Hier liegt die andere Seite des Renderpakets. `export3d.py` und
`renderpaket.py` **erzeugen** es; was hier liegt, **liest** es.

| Datei | Was sie tut | Herkunft |
|---|---|---|
| `firn_render_setup.py` | Blender-Skript: setzt Sonne (Sun Position) und Kameras, prüft die 16 Sonnenstände des Pakets gegen Blender, schreibt einen Bericht | Render-Chat, Fassung 4, in Blender 5.2 LTS gelaufen; Chat 16, Fassung 5 (22.11.2026): Bildausgabe mit Vermerk, Hinweiszeile, Abbruchregel und Render-Protokoll, in Blender 5.2.2 am Musterweg-Testpaket gelaufen; Konvergenz vorbereitet, Vorzeichen gemessen, an einem Paket mit γ noch nicht gelaufen |
| `sichtbarkeit_pruefen.py` | Misst ohne Blender, welcher Anteil des Entwurfs je Kamera frei einsehbar ist (Strahlenrechnung gegen die OBJ-Dreiecke) | Render-Chat, gegen beide Paketfassungen getestet |
| `vertrag.py` | Prüft ein entpacktes Paket darauf, dass alle Felder da sind, die die beiden Skripte lesen | Chat 08 |

## Warum das hier liegt und nicht irgendwo

`firn_render_setup.py` **reist in jedem Paket mit** (`export3d.py` legt es
ins Archiv). Diese Fassung hier ist die Quelle dafür. Wer sie ändert, ändert
sie für jedes künftige Paket — und nur für künftige: Ein Paket, das jemand
vor Wochen heruntergeladen hat, trägt die Fassung von damals, und das ist
richtig so, weil es zu seiner eigenen `sonne.json` passt.

## Der Vertrag

Die Skripte hängen an den Feldnamen von `sonne.json`, `kameras.json`,
`paket.json` und an zwei Namen in der OBJ. Eine Umbenennung dort bricht sie,
ohne dass das Werkzeug es merkt — es prüft sonst nur, was es selbst schreibt.

`paket.json` (seit 24.10.2026, DR-0029 Nachtrag) sagt, welchen Fall das
Paket zeigt: `bestand_umgang` der Variante und ob der Bestand wirklich im
Modell steht (`bestand_dargestellt`). Widersprechen sich beide, wurde von
Hand übersteuert, und das gehört in den Bildhinweis.

Seit #150 (08.11.2026) dazu die zwei Felder für die Hinweiszeile unter dem
Bildvermerk: `schwaechste_herkunft` (aus der Studie gelesen, ohne Studie
`nicht_ableitbar`) und `entwurf_hoehenbezug` (`hoechster_eckpunkt` oder
`nullpunkt`, sobald ein Körper darauf steht). **Ohne beide entsteht kein
Bild.** Bei einem erfundenen Ort steht der UTM-Nullpunkt in keiner Datei
des Pakets; `sonne.json` trägt Breite und Länge für den Sonnenstand.

**Die Felderliste steht in `vertrag.py` und nirgends sonst**, mit einer
Begründung je Feld, wofür der Verbraucher es braucht. Block 50 des
Prüflaufs hält ein wirklich geschriebenes Paket dagegen.

Von Hand auf ein entpacktes Paket:

```bash
python3 vertrag.py /pfad/zum/entpackten/paket
```

## Was hier nicht geprüft wird

Ob die Zahlen stimmen. Dafür gibt es Block 47 (Sonnenstand gegen
Äquinoktien und Sonnenwenden aus dem Jahrbuch) und die Messung in Blender.
Der Vertrag prüft die **Form**. Eine richtige Zahl im falschen Feld ist für
den Verbraucher dasselbe wie keine.

## Grenzen

* `firn_render_setup.py` ist auf **einem** Rechner getestet: M1, 8 GB,
  Blender 5.2 LTS. Die Feldnamen von Sun Position stammen aus dieser
  Version; ändert die Erweiterung sie, meldet das Skript „Fehler beim
  Setzen" mit dem Feldnamen.
* `sichtbarkeit_pruefen.py` braucht `numpy` und rechnet mit Raster 0,5 m —
  ein Näherungswert, kein Bild. Es ist **nicht** Teil des Prüflaufs; dass es
  einer werden sollte, steht als Kandidat bei Chat 01.
* Beide Skripte kamen aus dem Render-Chat und sind hier übernommen, nicht
  neu geschrieben. Was sie können, steht in der Übergabe vom 18.10.2026.
