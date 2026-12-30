#!/bin/sh
# Renders a film made with "Create a new movie". FILM is the film's folder and BLOODSHOT is Bloodshot's.
# It is called as: render.sh WHAT FIRST END OUT
# where WHAT is one of these, and FIRST up to END are the frames:
#   preview        a small, quick copy without captions
#   film           the finished film, with captions and sound
#   part           the same as film, without sound
#   sound          the whole film's sound, as a WAV file
#   check          prints a fingerprint of every picture in the film, to see which scenes changed
#   check-preview  the same for the preview
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
NAME="ft_$(basename "$FILM")"

if [ -z "$ALREADY_BUILT" ]; then  # set for the second and later calls of one render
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
fi

if [ -f "$FILM/music.wav" ]; then export FILM_MUSIC="$FILM/music.wav"; fi
export BLOODSHOT_DENOISE="${BLOODSHOT_DENOISE:-oidn}"
export FILM_PICTURES="$FILM/pictures"
cd "$BLOODSHOT"
[ -n "$ALREADY_BUILT" ] || ./scripts/bloodshot build "$NAME"

render() { "./target/$NAME" --from "f$FIRST" --to "f$END" "$@"; }
WHAT="$1" FIRST="$2" END="$3" OUT="$4"
case "$WHAT" in
  # The page draws the captions of the preview itself.
  preview|check-preview) export FILM_CAPTIONS="$HERE/../examples/demo/no_captions.json" BLOODSHOT_SPP=12 ;;
  *) export FILM_CAPTIONS="$FILM/preview.captions.json" ;;
esac
case "$WHAT" in
  preview) render -o "$OUT" --size 960x540 --scale 1 ;;
  film) render -o "$OUT" ;;
  part) render -o "$OUT" --no-audio ;;
  sound) "./target/$NAME" --audio-out "$OUT" ;;
  check|check-preview)
    if [ "$WHAT" = check ]; then render --lint; fi  # finds most problems before the long render
    # Two quick passes. The first shows all the detail at the lowest quality. A film is laid out at 960x540, and a
    # smaller size would cut off the captions. The second is tiny, and shows when the quality was changed.
    BLOODSHOT_SPP=1 render -o "$OUT" --size 960x540 --scale 1 --no-audio --no-verify --frame-hashes
    render -o "$OUT" --size 160x90 --scale 1 --no-audio --no-verify --frame-hashes ;;
  *) echo "Unknown kind of render: $WHAT"; exit 2 ;;
esac
