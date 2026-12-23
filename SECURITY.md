# Security policy

Birdwyn runs on your home computer, and its phone app can be reachable from the internet through
the relay. Please report security problems privately.

## Reporting a vulnerability

Use **[Report a vulnerability](https://github.com/Shubhangborkar/Birdwyn/security/advisories/new)**
(GitHub private vulnerability reporting). Please don't open a public issue. You should hear back
within a week.

## How Birdwyn protects your data

- The app server listens only on `127.0.0.1`. From outside, it can only be reached through your
  own tunnel and relay.
- Every page and API call needs a 192-bit random access key, kept as an `HttpOnly`, `Secure`,
  `SameSite=Lax` cookie and compared in constant time. `birdapp.py --new-key` rotates it and logs
  out every device.
- The relay accepts tunnel registrations only with a secret, and stores nothing but the current
  tunnel address.
- Camera logins are saved in `~/.config/birdwyn/` with owner-only permissions. go2rtc's config is a
  temporary file, and its network API exposes only the video playback paths the TV needs.
- Recordings, detections, push subscriptions and keys stay in `server/data_birds/`, which git
  ignores.

## Your part

- Keep your login link private. Anyone with it can see your bird data and change app settings.
- Don't commit `birdwyn.env`, `relay.json`, `wrangler.jsonc` or anything in `server/data_birds/`.
