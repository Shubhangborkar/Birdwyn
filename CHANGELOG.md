# Changelog

## 1.0.0 (2026-12-23): first public release

- Identifies birds by sound from any RTSP camera, any other go2rtc source (`CAMERA_URL`:
  ONVIF, XMeye/DVRIP, Tapo, …) or a USB microphone (`MIC_DEVICE`), with BirdNET V2.4 running locally and a
  location / this-week species filter.
- Phone app (installable PWA): today's birds, activity by hour (colour-coded by species), 7-day
  trend, life list, milestones, weather vs. birds, recordings of each visit.
- Push alerts: every bird, new and rare only, or smart (same species at most once per 15 min),
  plus an evening summary.
- Fix detections from the phone: relabel, false alarm, "not a bird" (dogs, trains).
- TV dashboard and full-screen bird spotlight with a chime on Chromecast / Google TV, plus a
  laptop dashboard at `http://localhost:8767/`.
- Log in by scanning a QR code (`birdapp.py --link`); rotate the key with `--new-key`.
- Optional Cloudflare Worker relay for a permanent HTTPS address, and an Android (TWA) build
  script.
- One-command setup (`scripts/setup.sh`) and start (`scripts/start.sh`); settings in `birdwyn.env`.
