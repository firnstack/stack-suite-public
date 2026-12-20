# deck.gl hierher legen

Die Oberfläche nutzt **deck.gl 9.3.11** (Apache-2.0) für die 3D-Ansicht. Die
Datei ist bewusst nicht mitversioniert: 1,6 MB Fremdcode gehören nicht in ein
EUPL-Repo, und die Version soll bewusst gehoben werden, nicht beiläufig.

## Der einfache Weg

```bash
bash vendor/holen.sh
```

Funktioniert aus jedem Verzeichnis — das Skript legt die Datei immer neben sich
selbst ab, prüft Größe, Inhalt und **Prüfsumme** (`deck.gl.sha256`) und sagt,
was schiefging. `--neu` ersetzt eine vorhandene Datei.

**Der Prüflauf braucht die Datei** (#214): Fehlt sie oder weicht die Prüfsumme
ab, bricht `pruefe_alles.py` vor dem ersten Block mit „Voraussetzung fehlt“ ab.
Die Prüfsumme steht nur in `deck.gl.sha256`; `holen.sh` und
`voraussetzungen.py` lesen beide diese Datei. Eine neue Version heißt: `VERSION`
in `holen.sh` und `deck.gl.sha256` zusammen ändern. Wer von Hand lädt, prüft
mit `shasum -a 256 -c deck.gl.sha256` im Ordner `vendor/`.

## Von Hand

Ein Befehl, eine Zeile, **aus dem Ordner `kubatur/`**:

```bash
curl -fL -o vendor/deck.gl.min.js https://cdn.jsdelivr.net/npm/deck.gl@9.3.11/dist.min.js
```

Wenn Du im Ordner `vendor/` stehst (hier liegt diese Datei), dann ohne den
Ordnernamen davor:

```bash
curl -fL -o deck.gl.min.js https://cdn.jsdelivr.net/npm/deck.gl@9.3.11/dist.min.js
```

Ohne curl geht es über npm — ebenfalls aus `kubatur/`:

```bash
npm pack deck.gl@9.3.11
tar xzf deck.gl-9.3.11.tgz
mv package/dist.min.js vendor/deck.gl.min.js
rm -rf package deck.gl-9.3.11.tgz
```

**Achtung beim Kopieren aus einer Markdown-Vorschau:** Zeilen, die auf `\`
enden, gehören zusammen. Wird nur die erste kopiert, wartet die Shell auf den
Rest und zeigt ein `>` statt einer Fehlermeldung — mit Strg-C abbrechen. Die
Befehle oben sind deshalb alle einzeilig.

## Wenn die 3D-Ansicht trotzdem leer bleibt

Safari gibt bei lokalen Dateien nur das Verzeichnis des Dokuments und darunter
frei — ein Pfad mit `..` wird verweigert, ohne sichtbare Fehlermeldung. Deshalb
legt `oberflaeche.py` die Bibliothek als **Kopie neben die Seite**, statt sie
über `../vendor/` einzubinden. Chromium und Firefox stört der Aufwärtspfad
nicht; in Safari blieb die Ansicht leer.

Bleibt es trotzdem bei „deck.gl nicht geladen", back die Bibliothek in die
Seite — dann gibt es keinen zweiten Zugriff mehr, den ein Browser verweigern
könnte:

```bash
python3 oberflaeche.py --kontext beispiel/kontext.json --recht beispiel/planungsrecht.yaml --studie beispiel/kubatur.json --output beispiel/kubatur-lokal.html --deckgl inline
```

Ergebnis: eine einzige Datei von rund 1,7 MB, die jeder Browser öffnet. Sie ist
bewusst nicht mitversioniert.

## Danach

`oberflaeche.py` findet die Datei von allein (`--deckgl auto`, Standard) und
bindet sie relativ ein; das Werkzeug läuft dann ohne Netz. Die Seite muss
einmal neu erzeugt werden:

```bash
python3 oberflaeche.py --kontext beispiel/kontext.json --recht beispiel/planungsrecht.yaml --studie beispiel/kubatur.json --output beispiel/kubatur.html
```

Im Kopf der Ausgabe steht danach `../vendor/deck.gl.min.js` statt einer URL.

## Hinweise

**Nicht cdnjs.** deck.gl ist dort nicht gelistet (geprüft am 04.09.2026, 404).
jsDelivr liefert dasselbe UMD-Bundle, das den globalen Namen `deck` setzt.

Ohne die Datei wird das CDN eingebunden; der Rechner braucht dann beim Öffnen
Netz. Fehlt beides, rechnet die Oberfläche die Kennzahlen trotzdem — nur die
3D-Ansicht bleibt leer und sagt das auch.

**Lizenz:** deck.gl steht unter Apache-2.0 (vis.gl / OpenJS Foundation). Als
Abhängigkeit unproblematisch neben EUPL-1.2 — siehe README, Abschnitt Lizenz.
