# Contributing to Birdwyn

Thanks for helping! Birdwyn is a small hobby project, so keep changes focused and easy to review.

## Ways to help

- **Report a bug:** open an issue with what you did, what you expected, and the terminal output.
- **Share your setup:** which camera worked, its RTSP path, and how accurate detection was.
  That makes great documentation.
- **Code:** Docker support, Raspberry Pi notes, camera presets, insights for regions outside South
  Asia, translations and accessibility are all welcome.

## Development setup

```bash
scripts/setup.sh
cp birdwyn.env.example birdwyn.env   # point it at a camera, or any RTSP source with birdsong
scripts/start.sh
```

- Python code lives in `server/` and uses only the standard library plus `server/requirements.txt`.
- The phone app (`server/app_web/index.html`) is plain HTML, CSS and JavaScript with no build step.
  When you change it, bump `SHELL` in `server/app_web/sw.js` so phones pick up the new version.
- Check your Python before sending a PR: `python3 -m py_compile server/*.py go2rtc/cast.py`.

## Pull requests

1. Fork, then branch from `main`.
2. Keep one change per PR and describe how you tested it (a screenshot helps for UI changes).
3. **Never commit personal data:** `birdwyn.env`, `server/data_birds/`, `relay.json`,
   `wrangler.jsonc`, keystores, recordings or real IP addresses. Git ignores them already;
   please keep it that way.
4. Don't add the BirdNET model files to the repo. They're CC BY-NC-SA and downloaded by
   `scripts/setup.sh`.

By contributing, you agree that your contributions are licensed under the MIT License.
Please follow our [Code of Conduct](CODE_OF_CONDUCT.md).
