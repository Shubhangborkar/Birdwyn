<div align="center">

<img src="docs/images/logo-tile.png" width="112" alt="Birdwyn logo">

# Birdwyn

**Hear every bird on your balcony.**

Birdwyn listens through the microphone of an ordinary home security camera (or a cheap USB mic), identifies birds by
their calls with on-device AI ([BirdNET](https://github.com/birdnet-team/BirdNET-Analyzer)), and
turns them into a live phone app, push alerts and a TV dashboard. It runs on a laptop at home,
and the audio never leaves your house.

[![License: MIT](https://img.shields.io/badge/code-MIT-3b82f6)](LICENSE)
[![BirdNET model: CC BY-NC-SA 4.0](https://img.shields.io/badge/BirdNET%20model-CC%20BY--NC--SA%204.0-8b5cf6)](THIRD_PARTY_NOTICES.md)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-0ea5e9)
![Platform: Linux](https://img.shields.io/badge/runs%20on-Linux-64748b)

[![Watch it in action on Instagram](https://img.shields.io/badge/%E2%96%B6%20Watch%20it%20in%20action-Instagram%20reel-E4405F?style=for-the-badge&logo=instagram&logoColor=white)](https://www.instagram.com/reel/DhQWhLLzznI/)

<img src="docs/images/phone-screens.png" alt="Birdwyn phone app: home, today's birds, weather insights and milestones" width="100%">

</div>

## Why

I pointed a cheap Wi-Fi camera at my balcony and wondered what was out there. In the first four
days Birdwyn heard **33 species**, including koels at dawn, a barn owl, a shikra and an Indian
roller. None of them would have shown up on video.

## Features

- 🎧 **Identifies birds by sound**, 24×7, with BirdNET running locally (about 6,500 species
  worldwide, narrowed to the ones found near you).
- 📱 **Phone app** you install from the browser (PWA). It shows today's birds, an activity-by-hour
  chart, a 7-day trend, a life list, milestones, and weather vs. bird activity.
- 🔔 **Push alerts** when a bird is heard: every bird, only new and rare ones, or a smart mode that
  alerts about the same species at most once every 15 minutes. Plus an optional evening summary.
- 🔊 **A recording of every visit**, so you can play the call back and check it.
- ✏️ **Fix mistakes from the phone**: relabel a bird, mark a false alarm, or tag dogs and trains as
  "not a bird". The stats update at once.
- 📺 **TV dashboard** on any Chromecast / Google TV. When a bird is heard, the TV shows a full-screen
  spotlight with a photo and a chime.
- 💻 **Laptop dashboard** at `http://localhost:8767/`.
- 🌍 **Away from home too**: an optional free Cloudflare relay gives the app a permanent HTTPS address.
- 🔒 **Private by design**: no account, no cloud service, no tracking.
  [What leaves your house](#privacy) is listed below.

<p align="center"><img src="docs/images/tv-spotlight.jpg" width="49%" alt="TV spotlight when a bird is heard">
<img src="docs/images/tv-dashboard.jpg" width="49%" alt="TV analytics dashboard"></p>

## How it works

```mermaid
flowchart LR
  cam["IP camera<br>(mic, RTSP / ONVIF / …)"] --> go2rtc["go2rtc<br>camera feed"]
  go2rtc --> listener["birdboard.py<br>BirdNET on 3 s windows"]
  mic["or a USB mic"] --> listener
  listener --> data[("detections.csv<br>clips, stats")]
  data --> app["birdapp.py<br>phone app + push"]
  data --> tv["TV / laptop<br>dashboard"]
  app -. optional .-> tunnel["birdtunnel.py<br>Cloudflare quick tunnel"]
  tunnel -.-> relay["Cloudflare Worker<br>permanent address"]
  relay -.-> phone["📱 your phone"]
```

1. **go2rtc** pulls the camera's stream and re-serves it locally. (With a USB mic, this step is
   skipped.)
2. **birdboard.py** reads the audio with ffmpeg (or `arecord` for a microphone) and runs BirdNET on overlapping 3-second windows.
   It filters out species that don't occur near you this week, merges repeated calls into
   "visits", saves the clearest clip of each visit, and drives the TV.
3. **birdapp.py** serves the phone app and its API on `127.0.0.1`, and sends Web Push alerts.
4. **birdtunnel.py** + **worker/** (optional) make the app reachable from anywhere with HTTPS,
   which phones need for installable apps and push alerts.

## What you need

| | |
|---|---|
| A computer that stays on | Any Linux laptop, mini-PC or similar (tested on Ubuntu, x86_64). It uses about 10–15% of one CPU core and 300 MB of RAM. |
| Something that hears the birds | **An IP camera with a microphone** (see [Cameras](#cameras-and-microphones)), **or a USB microphone** by the window. A ₹500 / $10 USB mic often hears birds better than a camera does. |
| Optional: Chromecast / Google TV | For the TV dashboard and spotlights. |
| Optional: a free Cloudflare account | For the phone app outside your home Wi-Fi (and for push alerts). |

## Quick start

```bash
git clone https://github.com/Shubhangborkar/Birdwyn.git && cd Birdwyn
sudo apt install python3 python3-venv ffmpeg curl unzip alsa-utils   # plus Google Chrome for the dashboards
scripts/setup.sh          # Python packages, the BirdNET model, go2rtc, cloudflared
nano birdwyn.env          # your camera's IP and stream path (see birdwyn.env.example)
```

If you use a camera with `CAMERA_IP`, start the camera feed on its own the first time, so it can
ask for the camera login and save it (on a Tapo camera, create a **Camera Account** in the Tapo
app first). You can skip this with `CAMERA_URL` or `MIC_DEVICE`:

```bash
go2rtc/start-tv-feed.sh
```

After that, start everything with one command (Ctrl-C stops it all):

```bash
scripts/start.sh            # add --awake to keep a laptop running with the lid closed
```

Open **http://localhost:8767/** to watch the dashboard fill up as birds call.

### Cameras and microphones

Birdwyn only needs sound. Pick whichever you have:

| Source | How to set it up | Status |
|---|---|---|
| **TP-Link Tapo** (C200, C210, C310, …) | Create a *Camera Account* in the Tapo app, then `CAMERA_IP` + `CAMERA_RTSP_PATH=stream1` | ✅ Tested (C210) |
| **Most RTSP cameras**: Reolink, Hikvision, Dahua, Amcrest, Imou, Annke, Wyze (RTSP firmware) | `CAMERA_IP` + your camera's RTSP path, or the full address in `CAMERA_URL` | Should work |
| **ONVIF cameras** | `CAMERA_URL='onvif://user:password@IP'` | Should work |
| **Cheap "XMeye" / DVRIP cameras** | `CAMERA_URL='dvrip://user:password@IP:34567?channel=0&subtype=0'` | Should work |
| **USB or laptop microphone** | `MIC_DEVICE=default` (needs `alsa-utils`); no camera, no go2rtc | ✅ Tested |
| **An old Android phone** | Any "IP camera" app that serves an RTSP stream, then `CAMERA_URL` | Should work |

`CAMERA_URL` takes any source [go2rtc](https://github.com/AlexxIT/go2rtc) supports. If your camera
works, please [tell us](https://github.com/Shubhangborkar/Birdwyn/issues/new?template=camera_report.yml)
and we'll mark it as tested.

### Settings (`birdwyn.env`)

| Setting | What it does |
|---|---|
| `CAMERA_IP`, `CAMERA_RTSP_PORT`, `CAMERA_RTSP_PATH` | Where the camera's RTSP stream is. Tapo uses `stream1`. |
| `CAMERA_URL` | Instead of the three above: any camera address go2rtc understands, login included (ONVIF, XMeye/DVRIP, Tapo, …). |
| `MIC_DEVICE` | Use a USB or built-in microphone instead of a camera, e.g. `default` (list them with `arecord -L`). |
| `TV_IP` | Chromecast / Google TV address. Leave it empty to run without a TV. |
| `LAT`, `LON` | Your rough location (1 decimal place is enough). BirdNET then considers only birds that occur there this week, which cuts down mistakes a lot. |

The detection threshold, alert mode, quiet summary and similar settings live in the phone app,
under **Settings**.

## The phone app

The app server only listens on `127.0.0.1`. Phones need HTTPS to install the app and receive push
alerts, so the easiest way to reach it, at home and away, is the free relay:

1. **Deploy the relay** (once, takes about 5 minutes): see [worker/README.md](worker/README.md).
2. Save its address and secret in `server/data_birds/app/relay.json`:
   ```json
   {"worker": "https://birdwyn.<your-account>.workers.dev", "secret": "<your REGISTER_SECRET>"}
   ```
3. Restart `scripts/start.sh`, then show your private login link:
   ```bash
   server/.venv/bin/python server/birdapp.py --link
   ```
   It prints the link and a **QR code**.
4. Put it on your phone (below). It stays logged in for a year, and nobody needs a username or
   password.

**Android (Chrome)**

1. Scan the QR code with the camera and open the link in **Chrome**.
2. Tap **Install** on the banner, or ⋮ → **Add to Home screen** → **Install**.
3. Open Birdwyn from your home screen and tap **Turn on** to get bird alerts.

**iPhone and iPad (Safari, iOS 16.4 or newer)**

1. Scan the QR code with the camera and open the link in **Safari** (alerts don't work from
   other browsers).
2. Tap **Share** (the square with an arrow) → **Add to Home Screen** → **Add**.
3. Open Birdwyn **from the home screen icon**. iOS keeps home-screen apps separate from Safari, so
   the first time it may ask you to log in again: paste the same login link into the box and tap
   **Open**.
4. Tap **Turn on**, then **Allow**. On iPhone, alerts only work in the home-screen app, not in a
   Safari tab.

If alerts don't arrive, check the phone's notification settings for Birdwyn (on Android, Chrome's
too) and use **Send test** in the app.

Every page and API call needs the secret access key in that link. It is 192 bits of randomness,
created on first run and kept in `server/data_birds/app/config.json`. If a link ever leaks, run
`birdapp.py --new-key`: that logs out every phone.

### Android app (optional)

The home-screen app above is all most people need. If you'd rather have a real APK, there's a
Trusted Web Activity wrapper in `apk/`. It opens your relay full screen and gets notifications
like a native app:

```bash
apk/build.sh                # reads your relay address from relay.json; needs Java 17 + Android SDK
adb install -r dist/Birdwyn.apk
```

An APK is tied to one relay address, so each person builds their own. The script makes your
signing key the first time and publishes the matching `/.well-known/assetlinks.json` for you.

## Privacy

Birdwyn keeps everything on your computer. These are the only things that go out:

| What | Where | Why |
|---|---|---|
| Species names | Wikipedia | Bird photos and short descriptions (cached) |
| Location rounded to about 10 km | Open-Meteo | Weather for the insights tab (only if you share your location in the app) |
| Phone app traffic | Your own Cloudflare relay | Only if you set up the relay; it stores nothing but the tunnel address |
| Alert text | Your phone's push service (Google / Apple / Mozilla) | Only if you turn on alerts |

No audio is uploaded. Recordings, detections and settings stay in `server/data_birds/`, which git
ignores.

## Repository layout

| Path | What it is |
|---|---|
| `server/birdboard.py` | The listener: camera audio → BirdNET → detections, clips, TV |
| `server/birdapp.py` | Phone app server: stats API, corrections, Web Push alerts |
| `server/app_web/` | The phone web app (PWA), plain HTML/JS with no build step |
| `server/birddash.py` | Renders the TV / laptop dashboard and the bird spotlight |
| `server/birdstats.py`, `birdinsights.py`, `birdinfo.py` | Stats, insights (weather, migrants, milestones), Wikipedia lookups |
| `server/birdtunnel.py` | Keeps the relay pointed at your current Cloudflare quick tunnel |
| `worker/` | The Cloudflare Worker relay |
| `go2rtc/` | Camera feed scripts and a tiny dependency-free Chromecast sender |
| `apk/` | Android (Trusted Web Activity) project and build script |
| `scripts/` | `setup.sh` and `start.sh` |

## FAQ

**Does it work outside India?** Yes. BirdNET covers about 6,500 species worldwide. Set `LAT`/`LON`
so it only considers your local birds. (Some insights, such as the migrant notes, are tuned for
South Asia for now. PRs for other regions are welcome!)

**How accurate is it?** Very good for loud, common callers; camera microphones miss some quiet,
high-pitched songbirds. The default threshold (75%) favours fewer false alarms, and you can change
it in Settings. Mark mistakes in the app and they drop out of the stats.

**Windows / macOS / Raspberry Pi?** It's developed on Linux. Pi 4/5 (arm64) should work with
`setup.sh`, and Docker and macOS support are on the wish list. Contributions are welcome.

**Can I use it commercially?** The Birdwyn code is MIT, but the BirdNET model it downloads is
licensed for **non-commercial use only**. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Contributing

Issues and pull requests are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md). Good first
ideas: Docker image, Raspberry Pi guide, more camera presets, insights for other regions,
translations.

If Birdwyn helped you discover a bird you didn't know lived next door, a ⭐ helps others find it.

## Credits and license

- Bird identification: **BirdNET** by the K. Lisa Yang Center for Conservation Bioacoustics at the
  Cornell Lab of Ornithology and Chemnitz University of Technology. Kahl, S., Wood, C. M.,
  Eibl, M., & Klinck, H. (2021). *BirdNET: A deep learning solution for avian diversity
  monitoring.* Ecological Informatics, 61, 101236.
  [doi:10.1016/j.ecoinf.2021.101236](https://doi.org/10.1016/j.ecoinf.2021.101236)
- Camera streaming: [go2rtc](https://github.com/AlexxIT/go2rtc). Tunnel: [cloudflared](https://github.com/cloudflare/cloudflared).
  Android wrapper: [Bubblewrap](https://github.com/GoogleChromeLabs/bubblewrap).
- Bird photos and descriptions: Wikipedia / Wikimedia Commons (each photo under its own license).

Birdwyn's code is released under the [MIT License](LICENSE). The BirdNET model is **not** part of
this repository: `scripts/setup.sh` downloads it, and it stays under its own CC BY-NC-SA 4.0
license.

<p align="center">Made with ♥ in India by <a href="https://github.com/Shubhangborkar">Shubhang Borkar</a></p>
