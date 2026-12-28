#!/bin/sh
# Starts the demo, using whatever is installed. Set BLOODSHOT if yours is in an unusual place.
set -e
cd "$(dirname "$0")"

for tool in python3 ffmpeg ffprobe; do
  command -v "$tool" >/dev/null || { echo "$tool is needed. On a Mac: brew install python ffmpeg"; exit 1; }
done

# Play with a copy, so that the original demo stays as it is.
[ -d my-demo ] || cp -R examples my-demo

found=
for folder in "$BLOODSHOT" "$HOME/bloodshot" ../bloodshot; do
  if [ -n "$folder" ] && [ -x "$folder/scripts/bloodshot" ]; then
    found="$(cd "$folder" && pwd)"
    break
  fi
done

if [ -z "$found" ]; then
  echo "Bloodshot was not found, so the demo cannot render. Notes and captions still work."
elif command -v claude >/dev/null; then
  export BLOODSHOT="$found"
  set -- --render my-demo/demo/render.sh --code my-demo/demo "$@"
else
  echo "Claude Code was not found, so the demo can render but cannot act on notes."
  export BLOODSHOT="$found"
  set -- --render my-demo/demo/render.sh "$@"
fi
exec python3 finitetimeline.py my-demo/demo.mp4 --port 8128 "$@"
