#!/bin/sh
# Renders a film made with "Create a new movie". finiteTimeline calls it as:
#   render.sh preview|film FIRST END OUT
# with FILM set to the film's folder and BLOODSHOT to Bloodshot's.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME="ft_$(basename "$FILM")"

# Bloodshot stops if a file changes while it builds, so copy only what is different.
WORK="$(mktemp -d)"
cp -R "$FILM/code/." "$WORK"
cp "$HERE/../examples/captions.blood" "$WORK/captions.blood"
find "$WORK" -type f ! -name '*.blood' -delete
find "$WORK" -name '*.blood' -exec sed -i.old "s/bloodshot\.your_film/bloodshot.$NAME/" {} +
find "$WORK" -name '*.old' -delete
mkdir -p "$BLOODSHOT/src/examples/studies/$NAME"
rsync -rc --delete "$WORK/" "$BLOODSHOT/src/examples/studies/$NAME/"
rm -r "$WORK"

if [ -f "$FILM/music.wav" ]; then export FILM_MUSIC="$FILM/music.wav"; fi
export BLOODSHOT_DENOISE="${BLOODSHOT_DENOISE:-oidn}"
cd "$BLOODSHOT"
./scripts/bloodshot build "$NAME"

if [ "$1" = preview ]; then
  # Small, quick and without captions, because the page draws those itself.
  export FILM_CAPTIONS="$HERE/../examples/demo/no_captions.json" BLOODSHOT_SPP=12
  exec "./target/$NAME" -o "$4" --from "f$2" --to "f$3" --size 960x540 --scale 1
fi
export FILM_CAPTIONS="$FILM/preview.captions.json"
exec "./target/$NAME" -o "$4" --from "f$2" --to "f$3"
