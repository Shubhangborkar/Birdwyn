#!/usr/bin/env bash
# Serves the camera's live feed: to the listener (birdboard.py) on this
# computer, and to the TV on your home network.
# Camera address and stream path come from birdwyn.env in the repository root.
# The first time it asks for the camera's RTSP login (on Tapo: the Camera
# Account from the Tapo app) and saves it in ~/.config/birdwyn/camera-account
# (readable only by you), so later runs start without asking. To change it, delete that file.
# The running config is a temporary file (also only yours) deleted when go2rtc stops.
set -e
cd "$(dirname "$0")"
if [ -f ../birdwyn.env ]; then set -a; . ../birdwyn.env; set +a
else echo "No birdwyn.env yet: run  cp birdwyn.env.example birdwyn.env  and set CAMERA_IP."; exit 1; fi
if [ -n "${CAMERA_URL:-}" ]; then  # any go2rtc source, login included (see birdwyn.env.example)
  SOURCE_URL="$CAMERA_URL"
else
  CAM_IP="${CAMERA_IP:?Set CAMERA_IP (or CAMERA_URL) in birdwyn.env}"
fi
CAM_PORT="${CAMERA_RTSP_PORT:-554}"
CAM_PATH="${CAMERA_RTSP_PATH:-stream1}"
[ -x ./go2rtc ] || { echo "go2rtc is missing: run scripts/setup.sh first."; exit 1; }

SAVED="$HOME/.config/birdwyn/camera-account"
if [ -n "${SOURCE_URL:-}" ]; then
  echo "Using CAMERA_URL from birdwyn.env."
elif [ -s "$SAVED" ]; then
  read -r U P < "$SAVED"
  echo "Using the saved camera login (delete $SAVED to change it)."
else
  read -rp  "Camera username: " CAM_USER
  read -rsp "Camera password: " CAM_PASS; echo
  read -r U P < <(CAM_USER="$CAM_USER" CAM_PASS="$CAM_PASS" python3 -I -c 'import os,urllib.parse as u;q=lambda s:u.quote(s,safe="");print(q(os.environ["CAM_USER"]),q(os.environ["CAM_PASS"]))')
  unset CAM_USER CAM_PASS
  ( umask 077; mkdir -p "$(dirname "$SAVED")"; printf '%s %s\n' "$U" "$P" > "$SAVED" )
  chmod 700 "$(dirname "$SAVED")"; chmod 600 "$SAVED"
  echo "Saved - next time it starts without asking."
fi

CONF="$(mktemp -p "${XDG_RUNTIME_DIR:-/tmp}" tvfeed.XXXXXX.yaml)"
trap 'rm -f "$CONF"' EXIT
chmod 600 "$CONF"
cat > "$CONF" <<EOF
# The TV must reach this, so it listens on the home network - but only the
# video playback paths are allowed; the rest of go2rtc's API is blocked.
api:
  listen: ":1984"
  allow_paths:
    - /api/stream.m3u8
    - /api/hls/playlist.m3u8
    - /api/hls/segment.ts
    - /api/hls/segment.m4s
    - /api/hls/init.mp4
rtsp:
  listen: "127.0.0.1:8554"
webrtc:
  listen: "127.0.0.1:8555"
streams:
  birdwyn_feed: '${SOURCE_URL:-rtsp://${U}:${P}@${CAM_IP}:${CAM_PORT}/${CAM_PATH}}'
EOF
unset U P

echo "Serving the feed on port 1984 (Ctrl-C to stop)."
./go2rtc -config "$CONF"
