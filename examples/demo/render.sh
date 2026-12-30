#!/bin/sh
# Renders the demo with Bloodshot.
# It is called as: render.sh WHAT FIRST END OUT
# where WHAT is one of these, and FIRST up to END are the frames:
#   preview        a small, quick copy without captions
#   film           the finished film, with captions and sound
#   part           the same as film, without sound
#   sound          the whole film's sound, as a WAV file
#   check          prints a fingerprint of every picture in the film, to see which scenes changed
#   check-preview  the same for the preview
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

if [ -z "$ALREADY_BUILT" ]; then  # set for the second and later calls of one render
  COPY="$BLOODSHOT/src/examples/studies/finitetimeline_demo"
  mkdir -p "$COPY"
  # Bloodshot stops if a file changes while it builds, so copy only what is different.
  WORK="$(mktemp -d)"
  cp "$HERE"/*.blood "$WORK/"
  sed 's/bloodshot.your_film/bloodshot.finitetimeline_demo/' "$HERE/../captions.blood" > "$WORK/captions.blood"
  rsync -rc --delete "$WORK/" "$COPY/"
  rm -r "$WORK"
fi

export FILM_PICTURES="$HERE/../pictures"
cd "$BLOODSHOT"
[ -n "$ALREADY_BUILT" ] || ./scripts/bloodshot build finitetimeline_demo

render() { ./target/finitetimeline_demo --from "f$FIRST" --to "f$END" "$@"; }
WHAT="$1" FIRST="$2" END="$3" OUT="$4"
case "$WHAT" in
  # The page draws the captions of the preview itself.
  preview|check-preview) export FILM_CAPTIONS="$HERE/no_captions.json" ;;
  *) export FILM_CAPTIONS="$HERE/../demo.captions.json" ;;
esac
case "$WHAT" in
  preview) render -o "$OUT" --size 960x540 --scale 1 ;;
  film) render -o "$OUT" ;;
  part) render -o "$OUT" --no-audio ;;
  sound) ./target/finitetimeline_demo --audio-out "$OUT" ;;
  check|check-preview)
    if [ "$WHAT" = check ]; then render --lint; fi  # finds most problems before the long render
    # Two quick passes. The first shows all the detail at the lowest quality. A film is laid out at 960x540, and a
    # smaller size would cut off the captions. The second is tiny, and shows when the quality was changed.
    BLOODSHOT_SPP=1 render -o "$OUT" --size 960x540 --scale 1 --no-audio --no-verify --frame-hashes
    render -o "$OUT" --size 160x90 --scale 1 --no-audio --no-verify --frame-hashes ;;
  *) echo "Unknown kind of render: $WHAT"; exit 2 ;;
esac
