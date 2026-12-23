#!/usr/bin/env bash
# One-time setup for Birdwyn on Linux (Ubuntu/Debian tested; x86_64 or arm64).
#   scripts/setup.sh
# Installs the Python packages into server/.venv and downloads:
#   - the BirdNET v2.4 model (CC BY-NC-SA 4.0, from the BirdNET team's Zenodo record)
#   - go2rtc (camera feed) and cloudflared (only needed for the away-from-home link)
# Nothing is sent anywhere; it only downloads.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

case "$(uname -m)" in
  x86_64|amd64) ARCH=amd64 ;;
  aarch64|arm64) ARCH=arm64 ;;
  *) echo "Unsupported CPU: $(uname -m)"; exit 1 ;;
esac
need() { command -v "$1" >/dev/null || { echo "Please install $1 first ($2)."; exit 1; }; }
need python3 "sudo apt install python3 python3-venv"
need ffmpeg "sudo apt install ffmpeg"
need curl "sudo apt install curl"
need unzip "sudo apt install unzip"
command -v arecord >/dev/null || echo "Note: for a USB microphone (MIC_DEVICE), install alsa-utils."
command -v google-chrome >/dev/null || command -v arecord >/dev/null || echo "Note: for a USB microphone (MIC_DEVICE), install alsa-utils."
command -v google-chrome-stable >/dev/null || command -v chromium >/dev/null \
  || echo "Note: Google Chrome (or Chromium) is needed to draw the TV/laptop dashboard."

echo "== Python packages"
[ -d server/.venv ] || python3 -m venv server/.venv
server/.venv/bin/python -m pip install -q --upgrade pip
server/.venv/bin/python -m pip install -q -r server/requirements.txt

echo "== BirdNET model (CC BY-NC-SA 4.0 - non-commercial use only, see server/models/README.md)"
M=server/models/birdnet
if [ ! -f "$M/BirdNET_GLOBAL_6K_V2.4_Model_FP16.tflite" ]; then
  TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  curl -fL --progress-bar -o "$TMP/birdnet.zip" \
    "https://zenodo.org/records/15050749/files/BirdNET_v2.4_tflite_fp16.zip?download=1"
  unzip -q "$TMP/birdnet.zip" -d "$TMP/x"
  mkdir -p "$M"
  pick() { find "$TMP/x" -type f -name "$1" | head -1; }
  MODEL="$(pick '*Model_FP16.tflite')"; MDATA="$(pick '*MData*FP16.tflite')"; LABELS="$(pick '*Labels*.txt')"
  [ -n "$MODEL" ] && [ -n "$MDATA" ] && [ -n "$LABELS" ] || { echo "Unexpected zip layout:"; find "$TMP/x" -type f; exit 1; }
  cp "$MODEL" "$M/BirdNET_GLOBAL_6K_V2.4_Model_FP16.tflite"
  cp "$MDATA" "$M/BirdNET_GLOBAL_6K_V2.4_MData_Model_V2_FP16.tflite"
  cp "$LABELS" "$M/BirdNET_GLOBAL_6K_V2.4_Labels.txt"
fi

echo "== go2rtc (camera feed)"
if [ ! -x go2rtc/go2rtc ]; then
  curl -fL --progress-bar -o go2rtc/go2rtc "https://github.com/AlexxIT/go2rtc/releases/latest/download/go2rtc_linux_$ARCH"
  chmod +x go2rtc/go2rtc
fi

echo "== cloudflared (away-from-home link, optional)"
if [ ! -x tools/cloudflared ]; then
  mkdir -p tools
  curl -fL --progress-bar -o tools/cloudflared \
    "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$ARCH"
  chmod +x tools/cloudflared
fi

[ -f birdwyn.env ] || { cp birdwyn.env.example birdwyn.env; echo "Created birdwyn.env - put your camera's IP in it."; }
echo
echo "Setup done. Next: edit birdwyn.env, then follow 'Run it' in the README."
