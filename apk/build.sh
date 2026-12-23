#!/usr/bin/env bash
# Builds and signs the Birdwyn Android app for YOUR relay address.
#
#   apk/build.sh                          # address from server/data_birds/app/relay.json
#   apk/build.sh birdwyn.you.workers.dev  # or give it directly
#
# Needs: Java 17+, the Android SDK (ANDROID_HOME, default ~/Android/Sdk).
# The first run makes a signing key in server/data_birds/app/ (kept out of git).
# Keep that key safe: Android only installs updates signed with the same key.
# Output: dist/Birdwyn.apk, plus data_birds/app/assetlinks.json, which the app
# server publishes so Android opens the app full screen (no browser bar).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPDIR="$ROOT/server/data_birds/app"
mkdir -p "$APPDIR" "$ROOT/dist"

HOST="${1:-}"
if [ -z "$HOST" ] && [ -f "$APPDIR/relay.json" ]; then
  HOST="$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["worker"])' "$APPDIR/relay.json")"
fi
HOST="${HOST#https://}"; HOST="${HOST%%/*}"
[ -n "$HOST" ] || { echo "Give your relay address: apk/build.sh birdwyn.<account>.workers.dev"; exit 1; }

SDK="${ANDROID_HOME:-$HOME/Android/Sdk}"
BT="$(ls -d "$SDK"/build-tools/* 2>/dev/null | sort -V | tail -1)"
[ -n "$BT" ] || { echo "Android build-tools not found under $SDK (set ANDROID_HOME)."; exit 1; }

# Signing key: birdwyn.keystore (alias birdwyn), or the older balcony-birds.keystore (alias birds).
KS="$APPDIR/birdwyn.keystore"; ALIAS="birdwyn"
if [ ! -f "$KS" ] && [ -f "$APPDIR/balcony-birds.keystore" ]; then KS="$APPDIR/balcony-birds.keystore"; ALIAS="birds"; fi
PWFILE="$APPDIR/apk_keystore.json"
if [ ! -f "$KS" ]; then
  echo "Making your signing key (one time)..."
  ( umask 077
    python3 -I -c 'import json,secrets,sys;json.dump({"password":secrets.token_urlsafe(24)},open(sys.argv[1],"w"))' "$PWFILE" )
  KSPW="$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["password"])' "$PWFILE")" \
    keytool -genkeypair -keystore "$KS" -alias "$ALIAS" -keyalg RSA -keysize 2048 -validity 10000 \
      -storepass:env KSPW -keypass:env KSPW -dname "CN=Birdwyn" >/dev/null
  chmod 600 "$KS"
fi
export KSPW="$(python3 -I -c 'import json,sys;print(json.load(open(sys.argv[1]))["password"])' "$PWFILE")"

echo "Building for https://$HOST ..."
( cd "$ROOT/apk/project" && ./gradlew assembleRelease -q -PbirdwynHost="$HOST" )
UNSIGNED="$ROOT/apk/project/app/build/outputs/apk/release/app-release-unsigned.apk"
ALIGNED="$(mktemp --suffix=.apk)"; trap 'rm -f "$ALIGNED"' EXIT
"$BT/zipalign" -f -p 4 "$UNSIGNED" "$ALIGNED"
"$BT/apksigner" sign --ks "$KS" --ks-key-alias "$ALIAS" --ks-pass env:KSPW --out "$ROOT/dist/Birdwyn.apk" "$ALIGNED"
rm -f "$ROOT/dist/Birdwyn.apk.idsig"

FP="$(keytool -list -v -keystore "$KS" -alias "$ALIAS" -storepass:env KSPW | sed -n 's/.*SHA256: *//p' | head -1)"
python3 -I - "$APPDIR/assetlinks.json" "$FP" <<'PY'
import json, sys
path, fp = sys.argv[1], sys.argv[2]
try:
    links = json.load(open(path))
except (OSError, ValueError):
    links = []
if not any(l["target"].get("package_name") == "com.birdwyn.app" and fp in l["target"]["sha256_cert_fingerprints"] for l in links):
    links = [l for l in links if l["target"].get("package_name") != "com.birdwyn.app"]
    links.append({"relation": ["delegate_permission/common.handle_all_urls"],
                  "target": {"namespace": "android_app", "package_name": "com.birdwyn.app", "sha256_cert_fingerprints": [fp]}})
    json.dump(links, open(path, "w"))
PY
unset KSPW
echo "Done: dist/Birdwyn.apk  (install: adb install -r dist/Birdwyn.apk)"
