# Third-party notices

Birdwyn's own code is MIT-licensed (see [LICENSE](LICENSE)). It relies on the following projects,
which keep their own licenses.

## BirdNET (bird identification model)

Birdwyn uses the **BirdNET GLOBAL 6K V2.4** model (`BirdNET_GLOBAL_6K_V2.4_Model_FP16.tflite`,
`BirdNET_GLOBAL_6K_V2.4_MData_Model_V2_FP16.tflite` and `BirdNET_GLOBAL_6K_V2.4_Labels.txt`).

- **Authors:** the BirdNET team at the K. Lisa Yang Center for Conservation Bioacoustics,
  Cornell Lab of Ornithology, and Chemnitz University of Technology.
- **License:** [Creative Commons Attribution-NonCommercial-ShareAlike 4.0 International
  (CC BY-NC-SA 4.0)](https://creativecommons.org/licenses/by-nc-sa/4.0/), as stated in the
  [BirdNET-Analyzer README](https://github.com/birdnet-team/BirdNET-Analyzer#license).
  (The Zenodo record lists CC BY-NC 4.0; Birdwyn follows the stricter of the two.)
- **Not bundled.** The model is not in this repository. `scripts/setup.sh` downloads it from the
  BirdNET team's Zenodo record:
  [doi:10.5281/zenodo.15050749](https://doi.org/10.5281/zenodo.15050749).
- **Unchanged.** Birdwyn uses the model files as published and doesn't modify or retrain them.
- **Non-commercial use only.** The BirdNET team counts educational and research use as
  non-commercial. For anything else, contact them first (ccb-birdnet@cornell.edu).
- **Attribution.** The app credits BirdNET on the dashboard. If you publish results, cite:

  > Kahl, S., Wood, C. M., Eibl, M., & Klinck, H. (2021). BirdNET: A deep learning solution for
  > avian diversity monitoring. *Ecological Informatics*, 61, 101236.
  > https://doi.org/10.1016/j.ecoinf.2021.101236

  and state the version: *BirdNET GLOBAL 6K V2.4 model, used via Birdwyn*.

This means you can use Birdwyn freely for personal, educational and research use. Selling it, or
a product built on it, is a commercial use of the BirdNET model and needs the BirdNET team's
permission.

## Other software

| Project | Used for | License |
|---|---|---|
| [BirdNET-Analyzer](https://github.com/birdnet-team/BirdNET-Analyzer) | Reference for running the model (no code copied) | MIT |
| [LiteRT / ai-edge-litert](https://github.com/google-ai-edge/LiteRT) | Running the TFLite model | Apache-2.0 |
| [NumPy](https://numpy.org) | Audio processing | BSD-3-Clause |
| [OpenCV](https://opencv.org) (`opencv-python-headless`) | Dashboard images and video | Apache-2.0 |
| [pywebpush](https://github.com/web-push-libs/pywebpush), [py-vapid](https://github.com/web-push-libs/vapid) | Push notifications | MPL-2.0 |
| [cryptography](https://github.com/pyca/cryptography) | Push keys | Apache-2.0 / BSD |
| [go2rtc](https://github.com/AlexxIT/go2rtc) (downloaded by setup) | Camera streaming | MIT |
| [cloudflared](https://github.com/cloudflare/cloudflared) (downloaded by setup) | Tunnel | Apache-2.0 |
| [FFmpeg](https://ffmpeg.org) (system package) | Reading camera audio | LGPL/GPL |
| [Wrangler](https://github.com/cloudflare/workers-sdk) | Deploying the relay | MIT / Apache-2.0 |
| [Bubblewrap](https://github.com/GoogleChromeLabs/bubblewrap) | Generated the Android project in `apk/project` | Apache-2.0 |
| [Gradle wrapper](https://gradle.org) | Android build | Apache-2.0 |

## Content

- **Bird photos and descriptions** are fetched at runtime from Wikipedia / Wikimedia Commons and
  cached on your computer. Each photo keeps its own license (usually CC BY-SA); the dashboards
  credit Wikimedia Commons. The screenshots in `docs/images/` include such photos.
- **Weather** comes from [Open-Meteo](https://open-meteo.com) (CC BY 4.0).
