#!/bin/sh
# Renders a Bloodshot film for Finite Timeline. Copy this file, set the four values below,
# and start the page with --render pointing at your copy.
#
# It is called as: SCRIPT WHAT FIRST END OUT
# where WHAT is one of these, and FIRST up to END are the frames:
#   preview        a small, quick copy without captions
#   film           the finished film, with captions and sound
#   part           the same as film, without sound
#   sound          the whole film's sound, as a WAV file
#   check          prints a fingerprint of every picture in the film, to see which scenes changed
#   check-preview  the same for the preview
set -e
STUDIO="$HOME/bloodshot"                   # your Bloodshot folder
FILM="your_film"                           # the name you use with "bloodshot build"
CAPTIONS="assets/your_film.captions.json"  # the captions file
NO_CAPTIONS="assets/no_captions.json"      # a captions file with an empty list

cd "$STUDIO"
export BLOODSHOT_DENOISE="${BLOODSHOT_DENOISE:-oidn}"
[ -n "$ALREADY_BUILT" ] || ./scripts/bloodshot build "$FILM"  # set for the second and later calls of one render

render() { caffeinate -i "./target/$FILM" --from "f$FIRST" --to "f$END" "$@"; }
WHAT="$1" FIRST="$2" END="$3" OUT="$4"
case "$WHAT" in
  # The page draws the captions of the preview itself.
  preview|check-preview) export FILM_CAPTIONS="$NO_CAPTIONS" BLOODSHOT_SPP=12 ;;
  *) export FILM_CAPTIONS="$CAPTIONS" ;;
esac
case "$WHAT" in
  preview) render -o "$OUT" --size 960x540 --scale 1 ;;
  film) render -o "$OUT" ;;
  part) render -o "$OUT" --no-audio ;;
  sound) "./target/$FILM" --audio-out "$OUT" ;;
  check|check-preview)
    if [ "$WHAT" = check ]; then render --lint; fi  # finds most problems before the long render
    # Two quick passes. The first shows all the detail at the lowest quality. A film is laid out at 960x540, and a
    # smaller size would cut off the captions. The second is tiny, and shows when the quality was changed.
    BLOODSHOT_SPP=1 render -o "$OUT" --size 960x540 --scale 1 --no-audio --no-verify --frame-hashes
    render -o "$OUT" --size 160x90 --scale 1 --no-audio --no-verify --frame-hashes ;;
  *) echo "Unknown kind of render: $WHAT"; exit 2 ;;
esac
