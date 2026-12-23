#!/usr/bin/env python3
"""Keeps the phone app reachable from anywhere.

Runs a free Cloudflare quick tunnel to the app server (127.0.0.1:8770), and
registers the tunnel's address with the Birdwyn Worker, which gives the
phone a permanent workers.dev address. Restarts the tunnel if it drops and
re-registers every few minutes.

  .venv/bin/python birdtunnel.py
"""
import json, os, re, subprocess, threading, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CLOUDFLARED = os.path.join(HERE, "..", "tools", "cloudflared")
RELAY_FILE = os.path.join(HERE, "data_birds", "app", "relay.json")
if not os.path.exists(RELAY_FILE):
    raise SystemExit("No relay set up yet. Deploy the Worker (worker/README.md), then create\n"
                     f"{RELAY_FILE} with:\n"
                     '  {"worker": "https://birdwyn.<your-account>.workers.dev", "secret": "<your REGISTER_SECRET>"}')
RELAY = json.load(open(RELAY_FILE))
APP_PORT = 8770
URL_RE = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


def register(origin):
    req = urllib.request.Request(RELAY["worker"] + "/__register", data=json.dumps({"origin": origin}).encode(),
                                 headers={"Content-Type": "application/json", "x-register-secret": RELAY["secret"],
                                          "User-Agent": "Birdwyn-tunnel/1.0"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status == 200


def main():
    print(f"Phone app address: {RELAY['worker']}")
    while True:
        p = subprocess.Popen([CLOUDFLARED, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{APP_PORT}"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
        origin, stop = None, threading.Event()

        def keep_registered():
            while not stop.wait(300):
                try:
                    register(origin)
                except Exception as ex:
                    print(f"[tunnel] re-register failed: {ex}")

        for line in p.stderr:
            m = URL_RE.search(line)
            if m and not origin:
                origin = m.group(0)
                time.sleep(4)  # give the new tunnel a moment to become routable
                for attempt in range(10):
                    try:
                        if register(origin):
                            print(f"[tunnel] up; phone app reachable at {RELAY['worker']}")
                            break
                    except Exception as ex:
                        print(f"[tunnel] register failed ({ex}); retrying")
                        time.sleep(5)
                threading.Thread(target=keep_registered, daemon=True).start()
        stop.set()
        p.wait()
        print("[tunnel] dropped; restarting in 10 s")
        time.sleep(10)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
