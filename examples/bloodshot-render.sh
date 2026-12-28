#!/bin/sh
# Renders a Bloodshot film for finiteTimeline. Copy this file, set the three values below,
# and start the page with --render pointing at your copy.
#
# It is called as: SCRIPT preview|film FIRST END OUT
set -e
STUDIO="$HOME/bloodshot"                   # your Bloodshot folder
FILM="your_film"                           # the name you use with "bloodshot build"
NO_CAPTIONS="assets/no_captions.json"      # a captions file with an empty list

cd "$STUDIO"
export BLOODSHOT_DENOISE="${BLOODSHOT_DENOISE:-oidn}"
./scripts/bloodshot build "$FILM"

if [ "$1" = preview ]; then
  # Small, quick and without captions, because the page draws those itself.
  export FILM_CAPTIONS="$NO_CAPTIONS" BLOODSHOT_SPP=12
  exec caffeinate -i "./target/$FILM" -o "$4" --from "f$2" --to "f$3" --size 960x540 --scale 1
fi
exec caffeinate -i "./target/$FILM" -o "$4" --from "f$2" --to "f$3"
