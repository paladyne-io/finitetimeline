#!/bin/sh
# Starts Finite Timeline. Double-click it, or run it in Terminal.
#   ./start.command            set up the first time, then open the welcome page
#   ./start.command --setup    check everything again, and offer updates
#   ./start.command --check    only report what is installed
cd "$(dirname "$0")" || exit 1

# On a Mac without Apple's tools, "python3" only opens a dialog. So check for the tools first.
if [ "$(uname)" = Darwin ] && ! xcode-select -p >/dev/null 2>&1; then
  echo "Finite Timeline needs Apple's command line tools, which include Python and Git."
  echo "They are free, come from Apple, and take about 10 minutes to install."
  if [ -t 0 ]; then
    printf "Install them now? [y/N] "
    read -r answer
    case "$answer" in
      [Yy]*) xcode-select --install
             echo "Follow the window that opened. When it has finished, start Finite Timeline again."
             exit 0 ;;
    esac
  fi
  echo "To install them later, run: xcode-select --install"
  exit 1
fi

for python in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    exec "$python" app/start.py "$@"
  fi
done
echo "Finite Timeline needs Python 3.9 or later. Get it from https://www.python.org/downloads/"
exit 1
