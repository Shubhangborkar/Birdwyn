# Birdwyn relay (Cloudflare Worker)

The phone app runs on your computer at home, on `127.0.0.1`. To reach it from anywhere with HTTPS
(which phones need for installing the app and getting push alerts), Birdwyn uses two free
Cloudflare pieces:

- **cloudflared quick tunnel** (`server/birdtunnel.py`): an outbound tunnel from your computer. No
  port forwarding, no Cloudflare login. Its random `*.trycloudflare.com` address changes on every
  restart.
- **This Worker**: a permanent `birdwyn.<your-account>.workers.dev` address. `birdtunnel.py`
  registers each new tunnel address with it, and the Worker passes your phone's requests through.

The Worker stores one value (the current tunnel address) and nothing else. Your computer still
checks the login key on every request.

## Deploy (about 5 minutes, free plan)

You need Node.js 18+ and a free [Cloudflare account](https://dash.cloudflare.com/sign-up).

```bash
cd worker
npm install
npx wrangler login
cp wrangler.example.jsonc wrangler.jsonc
npx wrangler kv namespace create BB        # paste the printed id into wrangler.jsonc
npx wrangler deploy                        # prints https://birdwyn.<your-account>.workers.dev
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # make a secret...
npx wrangler secret put REGISTER_SECRET    # ...and paste it here
```

Then tell your computer about it, in `server/data_birds/app/relay.json` (git ignores this file):

```json
{"worker": "https://birdwyn.<your-account>.workers.dev", "secret": "<the same REGISTER_SECRET>"}
```

Start `server/birdtunnel.py` (`scripts/start.sh` does it for you). It prints
`[tunnel] up; phone app reachable at ...` once the relay works.

## Notes

- `wrangler.jsonc` and `relay.json` are personal and git ignores them. Don't commit your KV id
  or secret.
- If the app shows **"Home is offline"**, the computer or its tunnel is down. `birdtunnel.py`
  restarts the tunnel by itself and re-registers every 5 minutes. Free quick tunnels are
  best-effort; for more reliability, swap in a
  [named Cloudflare Tunnel](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/)
  on your own domain.
- The Worker accepts only `https://*.trycloudflare.com` addresses with the right secret, compared
  in constant time.
