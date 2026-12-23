#!/usr/bin/env bash
# Starts everything in one terminal (Ctrl-C stops it all):
# camera feed (unless MIC_DEVICE is set), bird listener, phone app and, if a relay is set up, the away-from-home link.
#   scripts/start.sh            # everything
#   scripts/start.sh --awake    # also keep the laptop awake with the lid closed (systemd)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="$ROOT/server/.venv/bin/python"
pids=()
run() { local name="$1"; shift; ( "$@" 2>&1 | sed -u "s/^/[$name] /" ) & pids+=($!); }
trap 'kill "${pids[@]}" 2>/dev/null; wait; exit 0' INT TERM

if [ "${1:-}" = "--awake" ] && command -v systemd-inhibit >/dev/null; then
  run awake systemd-inhibit --what=handle-lid-switch:sleep:idle --who=Birdwyn --why="Listening for birds" --mode=block sleep infinity
fi
[ -f "$ROOT/birdwyn.env" ] && { set -a; . "$ROOT/birdwyn.env"; set +a; }
if [ -n "${MIC_DEVICE:-}" ]; then
  echo "Listening to the microphone $MIC_DEVICE (no camera needed)."
else
  # The camera feed asks for the camera login the first time, so run that once on its own first.
  [ -n "${CAMERA_URL:-}" ] || [ -s "$HOME/.config/birdwyn/camera-account" ] \
    || { echo "First run: start  go2rtc/start-tv-feed.sh  once on its own to save the camera login."; exit 1; }
  run camera "$ROOT/go2rtc/start-tv-feed.sh"
  sleep 3
fi
cd "$ROOT/server"
run listener "$PY" -u birdboard.py
run app "$PY" -u birdapp.py
[ -f data_birds/app/relay.json ] && run tunnel "$PY" -u birdtunnel.py
echo "Birdwyn is running. Dashboard: http://localhost:8767/   Phone app login link: server/.venv/bin/python server/birdapp.py --link"
wait
