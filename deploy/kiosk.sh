#!/bin/sh
# Run from the Pi's graphical desktop autostart, not from the background server.
set -eu
URL=http://127.0.0.1:5006/display
until curl -fsS http://127.0.0.1:5006/api/health >/dev/null; do sleep 2; done
BROWSER="$(command -v chromium || command -v chromium-browser)"
while true; do
  "$BROWSER" --kiosk --no-first-run --no-default-browser-check --disable-session-crashed-bubble --user-data-dir="$HOME/.config/rccc-timer-kiosk" "$URL" || true
  sleep 2
done
