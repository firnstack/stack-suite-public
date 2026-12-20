#!/usr/bin/env bash
# Baut den Stand eines Arbeitsrepos so, wie er in den öffentlichen Spiegel
# geht (SPIEGEL.md): jede versionierte Datei von HEAD außer .github/,
# SPIEGEL.md und CLAUDE.md (intern), ein Commit, neutraler Autor, Nachricht
# nur mit dem Kurzhash der Quelle. Gibt je Repo den vollen Quell-Hash, die
# Zahl der Dateien und den Baum-Hash aus; veröffentlicht wird nur ein Baum
# mit genau diesem Hash (Review PR 26 A, B, D).
#
#   bash spiegel-stand.sh <ziel> <repo> [<repo> ...]
set -euo pipefail
ziel=$1; shift
mkdir -p "$ziel"
AUSSEN=(':(exclude).github' ':(exclude)SPIEGEL.md' ':(exclude)CLAUDE.md' ':(exclude)**/CLAUDE.md')
for repo in "$@"; do
  name=$(basename "$repo")
  aus="$ziel/$name"
  rm -rf "$aus"; mkdir -p "$aus"
  quelle=$(git -C "$repo" rev-parse HEAD)
  soll=$(git -C "$repo" ls-files -- . "${AUSSEN[@]}" | wc -l)
  git -C "$repo" archive --format=tar HEAD -- . "${AUSSEN[@]}" | tar -x -C "$aus"
  git -C "$aus" init -q -b main
  # Ohne .gitignore und ohne globale Ausschlussdatei: sonst fehlen
  # versionierte, aber ignorierte Dateien, und der Baum hängt an der Maschine.
  git -C "$aus" -c core.excludesFile=/dev/null add -Af .
  ist=$(git -C "$aus" ls-files | wc -l)
  [ "$ist" = "$soll" ] || { echo "$name: $ist Dateien im Stand, $soll in der Quelle. Abbruch."; exit 1; }
  GIT_AUTHOR_NAME=OpenCircularity GIT_AUTHOR_EMAIL=info@opencircularity.de \
  GIT_COMMITTER_NAME=OpenCircularity GIT_COMMITTER_EMAIL=info@opencircularity.de \
    git -C "$aus" commit -q -m "Stand ${quelle:0:7}"
  echo "$name: Quelle $quelle, $ist Dateien, Baum $(git -C "$aus" rev-parse 'HEAD^{tree}'), $(git -C "$aus" log -1 --format='%an <%ae> | %cn <%ce> | %s')"
done
