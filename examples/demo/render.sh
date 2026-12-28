#!/bin/sh
# Renders the demo with Bloodshot. finiteTimeline calls it as:
#   render.sh preview|film FIRST END OUT
#
# It looks for Bloodshot in ~/bloodshot. Set BLOODSHOT if yours is somewhere else.
# It copies this folder to src/examples/studies/finitetimeline_demo inside Bloodshot.
set -e
BLOODSHOT="${BLOODSHOT:-$HOME/bloodshot}"
HERE="$(cd "$(dirname "$0")" && pwd)"
if [ ! -x "$BLOODSHOT/scripts/bloodshot" ]; then
  echo "Bloodshot was not found in $BLOODSHOT. Set BLOODSHOT to its folder and start the page again."
  exit 1
fi

COPY="$BLOODSHOT/src/examples/studies/finitetimeline_demo"
mkdir -p "$COPY"
# Bloodshot stops if a file changes while it builds, so copy only what is different.
put() { cmp -s "$1" "$2" || cp "$1" "$2"; }
for f in "$HERE"/*.blood; do put "$f" "$COPY/$(basename "$f")"; done
CAPTIONS="$(mktemp)"
sed 's/bloodshot.your_film/bloodshot.finitetimeline_demo/' "$HERE/../captions.blood" > "$CAPTIONS"
put "$CAPTIONS" "$COPY/captions.blood"
rm "$CAPTIONS"

cd "$BLOODSHOT"
./scripts/bloodshot build finitetimeline_demo

if [ "$1" = preview ]; then
  # Small and without captions, because the page draws those itself.
  export FILM_CAPTIONS="$HERE/no_captions.json"
  exec ./target/finitetimeline_demo -o "$4" --from "f$2" --to "f$3" --size 960x540 --scale 1
fi
export FILM_CAPTIONS="$HERE/../demo.captions.json"
exec ./target/finitetimeline_demo -o "$4" --from "f$2" --to "f$3"
