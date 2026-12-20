#!/usr/bin/env bash
# Holt deck.gl hierher — egal, aus welchem Verzeichnis aufgerufen.
#   bash vendor/holen.sh          (aus kubatur/)
#   ./holen.sh                    (aus vendor/, wenn ausführbar)
#   bash holen.sh --neu           (vorhandene Datei ersetzen)
set -euo pipefail

VERSION="9.3.11"
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZIEL="$HIER/deck.gl.min.js"
URL="https://cdn.jsdelivr.net/npm/deck.gl@${VERSION}/dist.min.js"

if [ -s "$ZIEL" ] && [ "${1:-}" != "--neu" ]; then
  echo "Liegt bereits da: $ZIEL"
  echo "  $(wc -c < "$ZIEL" | tr -d ' ') Bytes. Ersetzen mit: bash $0 --neu"
  exit 0
fi

if ! command -v curl >/dev/null 2>&1; then
  echo "curl fehlt. Alternative mit npm:" >&2
  echo "  npm pack deck.gl@${VERSION} && tar xzf deck.gl-${VERSION}.tgz" >&2
  echo "  mv package/dist.min.js \"$ZIEL\" && rm -rf package deck.gl-${VERSION}.tgz" >&2
  exit 1
fi

echo "Lade deck.gl ${VERSION} von jsDelivr …"
if ! curl -fL --retry 2 --connect-timeout 15 -o "$ZIEL.teil" "$URL"; then
  rm -f "$ZIEL.teil"
  echo >&2
  echo "Download fehlgeschlagen. Mögliche Gründe:" >&2
  echo "  - kein Netz oder ein Proxy dazwischen" >&2
  echo "  - Version ${VERSION} nicht mehr verfügbar (dann VERSION oben anpassen)" >&2
  echo "Die Oberfläche läuft auch ohne: sie bindet dann das CDN ein und rechnet" >&2
  echo "die Kennzahlen in jedem Fall — nur die 3D-Ansicht bleibt ohne Netz leer." >&2
  exit 1
fi

GROESSE=$(wc -c < "$ZIEL.teil" | tr -d ' ')
if [ "$GROESSE" -lt 500000 ] || ! head -c 400 "$ZIEL.teil" | grep -q "deck"; then
  rm -f "$ZIEL.teil"
  echo "Die geladene Datei sieht nicht nach dem deck.gl-Bundle aus ($GROESSE Bytes)." >&2
  echo "Vermutlich eine Fehlerseite. Bitte die URL im Browser prüfen: $URL" >&2
  exit 1
fi

# Die Prüfsumme steht einmal, in deck.gl.sha256 (#214); voraussetzungen.py
# liest dieselbe Datei. Ein anderes Bundle unter derselben URL geht nicht still durch.
SOLL="$(cut -d' ' -f1 < "$HIER/deck.gl.sha256")"
IST="$(shasum -a 256 "$ZIEL.teil" 2>/dev/null | cut -d' ' -f1 || sha256sum "$ZIEL.teil" | cut -d' ' -f1)"
if [ "$IST" != "$SOLL" ]; then
  rm -f "$ZIEL.teil"
  echo "Prüfsumme weicht ab: $IST statt $SOLL (deck.gl.sha256)." >&2
  echo "Nichts abgelegt. Eine neue Version wird bewusst gehoben: VERSION und deck.gl.sha256 zusammen ändern." >&2
  exit 1
fi

mv "$ZIEL.teil" "$ZIEL"
echo "Fertig: $ZIEL ($GROESSE Bytes)"
echo "Die Oberfläche findet die Datei ab jetzt von allein — kubatur.html neu erzeugen:"
echo "  python3 oberflaeche.py --kontext beispiel/kontext.json --recht beispiel/planungsrecht.yaml \\"
echo "      --studie beispiel/kubatur.json --output beispiel/kubatur.html"
