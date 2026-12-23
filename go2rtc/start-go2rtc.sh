#!/usr/bin/env bash
# Optional, Tapo cameras only: starts go2rtc with two-way audio (talk through
# the camera from go2rtc's web page). Birdwyn itself only needs start-tv-feed.sh.
# First run: asks for your TP-Link (Tapo app) account password and saves it
# to go2rtc.yaml next to this script (readable only by you).
# Delete go2rtc.yaml to be asked again.
set -e
cd "$(dirname "$0")"
[ -f ../birdwyn.env ] && { set -a; . ../birdwyn.env; set +a; }
CAM_IP="${CAMERA_IP:?Set CAMERA_IP in birdwyn.env}"

if [ ! -f go2rtc.yaml ]; then
  read -rsp "TP-Link / Tapo account password: " TP_PASS; echo
  # Newer Tapo firmware wants the password hashed; we offer all three forms
  # as separate streams and keep whichever the camera accepts.
  read -r ENC MD5 SHA < <(TP_PASS="$TP_PASS" python3 -I -c 'import os,urllib.parse,hashlib;p=os.environ["TP_PASS"];print(urllib.parse.quote(p,safe=""),hashlib.md5(p.encode()).hexdigest().upper(),hashlib.sha256(p.encode()).hexdigest().upper())')
  unset TP_PASS
  umask 077
  cat > go2rtc.yaml <<EOF
# Everything listens on this laptop only, not the rest of the network.
api:
  listen: "127.0.0.1:1984"
rtsp:
  listen: "127.0.0.1:8554"
webrtc:
  listen: "127.0.0.1:8555"
streams:
  tapo_cam: tapo://admin:${ENC}@${CAM_IP}
  tapo_cam_md5: tapo://admin:${MD5}@${CAM_IP}
  tapo_cam_sha: tapo://admin:${SHA}@${CAM_IP}
EOF
  unset ENC MD5 SHA
  echo "Saved go2rtc.yaml."
fi

echo "Starting go2rtc (Ctrl-C to stop). Web UI: http://127.0.0.1:1984"
exec ./go2rtc -config go2rtc.yaml
