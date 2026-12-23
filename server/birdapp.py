#!/usr/bin/env python3
"""Birdwyn phone app.

Serves an installable web app (PWA) with the bird dashboard, and sends a push
notification to your phone whenever a bird is heard at home. Runs next to
birdboard.py (which does the listening) and reads the same data files.

It listens on 127.0.0.1 only; a Cloudflare tunnel makes it reachable from
your phone anywhere. Every page and API call needs the secret access key
(opened once via the login link, then kept as a cookie).

  .venv/bin/python birdapp.py            # run the app server
  .venv/bin/python birdapp.py --link     # show the login link and its QR code
  .venv/bin/python birdapp.py --new-key  # new key; logs every phone out (if a link leaked)
"""
import argparse, base64, csv, hmac, http.server, json, os, secrets, subprocess, sys, threading, time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import birdinfo, birdinsights, birdstats  # noqa: E402

DATA = os.path.join(HERE, "data_birds")
LOG = os.path.join(DATA, "detections.csv")
DB = os.path.join(DATA, "species.json")
TV_OFF = os.path.join(DATA, "tv_off")
APP = os.path.join(DATA, "app")
CONF = os.path.join(APP, "config.json")
SUBS = os.path.join(APP, "subscriptions.json")
VAPID_PEM = os.path.join(APP, "vapid_private.pem")
WEB = os.path.join(HERE, "app_web")
PORT = 8770
COOKIE = "bb_key"
SAME_BIRD_GAP = 60  # seconds; matches birdboard: calls closer than this are one visit


# ---------------------------------------------------------------- config --
def load_conf():
    os.makedirs(APP, exist_ok=True)
    c = json.load(open(CONF)) if os.path.exists(CONF) else {}
    changed = False
    if "key" not in c:
        c["key"] = secrets.token_urlsafe(24)
        changed = True
    if not os.path.exists(VAPID_PEM) or "vapid_public" not in c:
        from py_vapid import Vapid
        from cryptography.hazmat.primitives import serialization
        v = Vapid()
        v.generate_keys()
        v.save_key(VAPID_PEM)
        os.chmod(VAPID_PEM, 0o600)
        raw = v.public_key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        c["vapid_public"] = base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
        changed = True
    c.setdefault("alerts", "smart")      # smart | all | new | off
    c.setdefault("cooldown_min", 15)     # smart mode: same species at most once per N minutes
    c.setdefault("min_conf", 0.5)
    c.setdefault("public_url", "")
    c.setdefault("summary", True)        # evening summary notification
    c.setdefault("summary_time", "20:00")
    c.setdefault("summary_sent", "")     # date of the last one sent
    c.setdefault("lat", None)            # for sunrise/sunset and weather (set from the phone)
    c.setdefault("lon", None)
    if changed:
        save_conf(c)
    return c


def save_conf(c):
    tmp = CONF + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f, indent=1)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONF)


CONFIG = load_conf()
LOCK = threading.Lock()


def load_subs():
    return json.load(open(SUBS)) if os.path.exists(SUBS) else []


def save_subs(subs):
    tmp = SUBS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(subs, f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, SUBS)


# ------------------------------------------------------------------ stats --
def photo_url(sci, common):
    try:
        i = birdinfo.info(sci, common)
    except Exception:
        return "", ""
    p = i.get("photo")
    return ("/photo/" + os.path.basename(p) if p else ""), (i.get("desc") or "")


def _t(d):
    return d.isoformat(timespec="seconds") if isinstance(d, datetime) else d


_cache = {"t": 0, "v": None}


def settings_json():
    corr = birdstats.load_corrections()
    names = {}
    for sci in corr["ignored"]:
        names[sci] = SCI2COMMON().get(sci, sci)
    return {"min_conf": birdstats.get_threshold(), "alerts": CONFIG["alerts"], "cooldown_min": CONFIG["cooldown_min"], "tv_on": not os.path.exists(TV_OFF),
            "summary": CONFIG["summary"], "summary_time": CONFIG["summary_time"],
            "has_location": CONFIG["lat"] is not None,
            "location": [round(CONFIG["lat"], 2), round(CONFIG["lon"], 2)] if CONFIG["lat"] is not None else None,
            "ignored": [{"sci": k, "common": v} for k, v in names.items()],
            "hidden_count": len(corr["hidden"]), "relabel_count": len(corr["relabel"]),
            "false_count": len(corr["false"])}


_labels = []


def LABELS():
    """All BirdNET species (sci, common), for the 'it was actually...' picker."""
    if not _labels:
        path = os.path.join(HERE, "models", "birdnet", "BirdNET_GLOBAL_6K_V2.4_Labels.txt")
        skip = ("Human", "Dog", "Engine", "Siren", "Gun", "Power tools", "Fireworks", "Noise", "Environmental")
        for line in open(path, encoding="utf-8"):
            sci, _, common = line.strip().partition("_")
            if common and not common.startswith(skip):
                _labels.append((sci, common))
    return _labels


def SCI2COMMON():
    return dict(LABELS())


def search_labels(q, limit=15):
    q = q.strip().lower()
    if len(q) < 2:
        return []
    heard = {s["sci"] for s in stats_json()["species"]}
    try:
        local = set(json.load(open(os.path.join(DATA, "local_species.json"))))
    except (OSError, ValueError):
        local = set()
    hits = [(sci, c) for sci, c in LABELS() if q in c.lower() or q in sci.lower()]
    hits.sort(key=lambda x: (x[0] not in heard, x[0] not in local, not x[1].lower().startswith(q), x[1]))
    return [{"sci": sci, "common": c, "heard": sci in heard, "local": sci in local} for sci, c in hits[:limit]]


_icache = {"t": 0, "v": None}


def insights_json():
    with LOCK:
        if _icache["v"] and time.time() - _icache["t"] < 30:
            return _icache["v"]
    v = birdinsights.insights(CONFIG["lat"], CONFIG["lon"], photo=lambda sci, c: photo_url(sci, c)[0])
    with LOCK:
        _icache.update(t=time.time(), v=v)
    return v


def invalidate():
    _cache["t"] = 0
    _icache["t"] = 0


def stats_json():
    with LOCK:
        if _cache["v"] and time.time() - _cache["t"] < 5:
            return _cache["v"]
    st = birdstats.compute()
    sp = []
    for s in st["top_all"]:
        url, desc = photo_url(s["sci"], s["common"])
        sp.append({"sci": s["sci"], "common": s["common"], "total": s["total"], "today": s["today"],
                   "week": s["week"], "days": s["n_days"], "usual": s["usual"], "rarity": s["rarity"],
                   "first": _t(s["first"]), "last": _t(s["last"]), "best": round(s["best"], 3),
                   "photo": url, "desc": desc})
    recent = [{"sci": v["sci"], "common": v["common"], "t": _t(v["t"]), "conf": round(v["conf"], 3),
               "calls": v.get("calls", 1)} for v in st["recent"]]
    out = {"now": _t(st["now"]), "species": sp, "top_today": [s["sci"] for s in st["top_today"]],
           "rare": [s["sci"] for s in st["rare"]], "recent": recent, "hourly": st["hourly"], "hourly_sp": st["hourly_sp"],
           "hourly_is_today": st["hourly_is_today"], "daily": st["daily"], "kpi": st["kpi"],
           "rarity_mix": dict(st["rarity_mix"]),
           "settings": settings_json()}
    with LOCK:
        _cache.update(t=time.time(), v=out)
    return out


# ------------------------------------------------------------------- push --
def push_all(payload):
    """Send a notification to every subscribed phone. Returns how many got it."""
    from pywebpush import webpush, WebPushException
    subs, ok, keep = load_subs(), 0, []
    for sub in subs:
        try:
            webpush(sub, json.dumps(payload), vapid_private_key=VAPID_PEM, ttl=3600,
                    vapid_claims={"sub": "mailto:noreply@birdwyn.invalid"},
                    headers={"Urgency": "high"})
            ok += 1
            keep.append(sub)
        except WebPushException as ex:
            code = getattr(ex.response, "status_code", None)
            if code in (404, 410):  # phone unsubscribed or app removed: forget it
                print(f"[push] dropping an expired subscription ({code})")
                continue
            print(f"[push] failed: {ex}")
            keep.append(sub)
        except Exception as ex:
            print(f"[push] failed: {ex}")
            keep.append(sub)
    if len(keep) != len(subs):
        save_subs(keep)
    return ok


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class Notifier(threading.Thread):
    """Watches the detections log and pushes a notification for new bird visits."""

    def __init__(self):
        super().__init__(daemon=True)
        self.pos = os.path.getsize(LOG) if os.path.exists(LOG) else 0
        self.last_call, self.last_push = {}, {}
        self.known = set()
        if os.path.exists(LOG):  # remember what's already been heard
            with open(LOG, newline="") as f:
                for r in csv.DictReader(f):
                    self.known.add(r["scientific"])
                    self.last_call[r["scientific"]] = datetime.fromisoformat(r["time"]).timestamp()

    def run(self):
        while True:
            time.sleep(3)
            try:
                self.poll()
                self.maybe_summary()
            except Exception as ex:
                print(f"[notify] {ex}")

    def maybe_summary(self):
        now = datetime.now()
        if not CONFIG["summary"] or CONFIG["summary_sent"] == now.date().isoformat():
            return
        hh, mm = map(int, CONFIG["summary_time"].split(":"))
        if (now.hour, now.minute) < (hh, mm):
            return
        CONFIG["summary_sent"] = now.date().isoformat()
        save_conf(CONFIG)
        if (now.hour * 60 + now.minute) - (hh * 60 + mm) > 120:
            return  # app was off at summary time; don't send a stale one hours later
        print(f"[push] evening summary: sent to {send_summary()} phone(s)")

    def poll(self):
        if not os.path.exists(LOG):
            return
        size = os.path.getsize(LOG)
        if size < self.pos:  # log was rewritten (e.g. a record removed): start from the end
            self.pos = size
            return
        if size == self.pos:
            return
        with open(LOG, newline="") as f:
            f.seek(self.pos)
            chunk = f.read()
            self.pos = f.tell()
        for line in chunk.splitlines():
            parts = next(csv.reader([line]), [])
            if len(parts) < 4 or parts[0] == "time":
                continue
            t, sci, common, conf = datetime.fromisoformat(parts[0]).timestamp(), parts[1], parts[2], float(parts[3])
            if conf < birdstats.get_threshold():
                continue  # below the app's threshold: not a bird visit
            new_visit = t - self.last_call.get(sci, 0) > SAME_BIRD_GAP
            self.last_call[sci] = t
            first_ever = sci not in self.known
            self.known.add(sci)
            if new_visit:
                self.maybe_push(sci, common, conf, first_ever)

    def maybe_push(self, sci, common, conf, first_ever):
        mode = CONFIG["alerts"]
        if mode == "off" or not load_subs() or sci in birdstats.load_corrections()["ignored"]:
            return
        invalidate()
        st = stats_json()
        s = next((x for x in st["species"] if x["sci"] == sci), None)
        rare = bool(s and s["rarity"] in ("Rare", "New"))
        if mode == "new" and not (first_ever or rare):
            return
        if mode == "smart" and not first_ever:
            if time.time() - self.last_push.get(sci, 0) < CONFIG["cooldown_min"] * 60:
                return
        self.last_push[sci] = time.time()
        now = datetime.now().strftime("%I:%M %p").lstrip("0")
        if first_ever:
            title = f"🆕 New bird at home: {common}"
            body = f"First time heard on your balcony · {now} · {conf:.0%} match"
        else:
            n = s["today"] if s else 1
            title = f"🐦 {common} at home"
            body = f"Heard at {now} · {conf:.0%} match · {ordinal(n)} visit today"
        url, _ = photo_url(sci, common)
        n = push_all({"title": title, "body": body, "image": url, "tag": "bird-" + sci.replace(" ", "-"),
                      "url": "/#bird=" + sci.replace(" ", "_")})
        print(f"[push] {common}: sent to {n} phone(s)")


def send_summary():
    sm = birdinsights.daily_summary()
    st = stats_json()
    top = st["species"][0]["photo"] if st["species"] else ""
    return push_all({"title": sm["title"], "body": sm["body"], "image": top, "tag": "summary", "url": "/#tab=insights"})


def correct(body):
    """Apply a fix from the app. The raw detection log is never changed, so every fix can be undone."""
    c = birdstats.load_corrections()
    act, key, sci = body.get("action"), str(body.get("key") or ""), str(body.get("sci") or "")
    known = {s for s, _ in LABELS()}
    if act == "hide" and "|" in key:
        if key not in c["hidden"]:
            c["hidden"].append(key)
    elif act == "not_bird" and "|" in key:  # a dog, train or other noise: drop the visit, and keep a note of it
        if key not in c["hidden"]:
            c["hidden"].append(key)
        if key not in c["not_bird"]:
            c["not_bird"].append(key)
    elif act == "unhide":
        c["not_bird"] = [k for k in c["not_bird"] if k != key]
        c["hidden"] = [k for k in c["hidden"] if k != key]
    elif act == "relabel" and "|" in key and body.get("to") in known:
        to = body["to"]
        if to == key.split("|")[0]:
            c["relabel"].pop(key, None)
        else:
            c["relabel"][key] = [to, SCI2COMMON()[to]]
    elif act == "false_call" and sci and body.get("t"):
        k = f"{sci}|{str(body['t'])[:19]}"
        if k not in c["false"]:
            c["false"].append(k)
    elif act == "unfalse":
        c["false"] = [k for k in c["false"] if k != key]
    elif act == "ignore" and sci:
        if sci not in c["ignored"]:
            c["ignored"].append(sci)
    elif act == "unignore":
        c["ignored"] = [s for s in c["ignored"] if s != sci]
    elif act == "reset":
        c = {"hidden": [], "relabel": {}, "ignored": [], "false": [], "not_bird": []}
    else:
        return None
    birdstats.save_corrections(c)
    invalidate()
    return c


# ------------------------------------------------------------------- http --
PUBLIC = {"/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png", "/icon-maskable.png",
          "/badge.png", "/logo-mark.png", "/login", "/favicon.ico"}
TYPES = {".m4a": "audio/mp4", ".json": "application/json", ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".css": "text/css"}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "Birdwyn"
    sys_version = ""

    def log_message(self, *a):
        pass

    def _authed(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == COOKIE and hmac.compare_digest(v.encode(), CONFIG["key"].encode()):
                return True
        return False

    def _send(self, code, body=b"", ctype="text/plain; charset=utf-8", headers=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj), "application/json", {"Cache-Control": "no-store"})

    def _file(self, path, cache="no-cache"):
        if not os.path.isfile(path):
            return self._send(404, "not found")
        self._send(200, open(path, "rb").read(), TYPES.get(Path(path).suffix, "application/octet-stream"),
                   {"Cache-Control": cache})

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        if p == "/login":
            key = (parse_qs(u.query).get("key") or [""])[0].strip()
            if "key=" in key:  # the whole login link was pasted into the box
                key = (parse_qs(urlparse(key).query).get("key") or [""])[0]
            if key and hmac.compare_digest(key.encode(), CONFIG["key"].encode()):
                return self._send(302, "", headers={
                    "Location": "/",
                    "Set-Cookie": f"{COOKIE}={key}; Max-Age=31536000; Path=/; HttpOnly; Secure; SameSite=Lax"})
            return self._send(403, LOCKED_PAGE, "text/html; charset=utf-8")
        if p.startswith("/photo/"):  # public reference photos (Wikimedia), used in notifications
            name = os.path.basename(p)
            return self._file(os.path.join(birdinfo.CACHE, name), "public, max-age=86400")
        if p == "/.well-known/assetlinks.json":  # lets the Android app open full screen
            return self._file(os.path.join(APP, "assetlinks.json"))  # written by apk/build.sh
        if p in PUBLIC:
            name = {"/favicon.ico": "icon-192.png"}.get(p, p.lstrip("/"))
            return self._file(os.path.join(WEB, name))
        if not self._authed():
            return self._send(403, LOCKED_PAGE, "text/html; charset=utf-8")
        if p in ("/", "/index.html"):
            return self._file(os.path.join(WEB, "index.html"))
        if p == "/api/stats":
            return self._json(stats_json())
        if p == "/api/bird":
            sci = (parse_qs(u.query).get("sci") or [""])[0]
            d = birdstats.bird_detail(sci)
            if d:
                d["season"] = birdinsights.season_of(sci)
            return self._json(d) if d else self._send(404, "unknown bird")
        if p == "/api/threshold_preview":
            try:
                t = min(0.95, max(0.5, float((parse_qs(u.query).get("t") or ["0.75"])[0])))
            except ValueError:
                return self._send(400, "bad threshold")
            vs = birdstats.load_visits(threshold=t)
            now_sp = {v["common"] for v in birdstats.load_visits()}
            sp_ = {v["common"] for v in vs}
            return self._json({"t": t, "visits": len(vs), "species": len(sp_),
                               "dropped": sorted(now_sp - sp_), "added": sorted(sp_ - now_sp)})
        if p == "/api/insights":
            return self._json(insights_json())
        if p == "/api/labels":
            return self._json(search_labels((parse_qs(u.query).get("q") or [""])[0]))
        if p.startswith("/api/clip/"):
            name = os.path.basename(p)
            if not name.endswith(".m4a"):
                return self._send(404, "not found")
            return self._file(os.path.join(birdstats.CLIPS, name), "private, max-age=86400")
        if p == "/api/vapid":
            return self._json({"key": CONFIG["vapid_public"]})
        return self._send(404, "not found")

    def do_POST(self):
        p = urlparse(self.path).path
        if not self._authed() or self.headers.get("X-BB") != "1":
            return self._send(403, "forbidden")
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(min(n, 65536)) or b"{}")
        except ValueError:
            return self._send(400, "bad json")
        if p == "/api/subscribe":
            sub = body.get("subscription") or {}
            if not str(sub.get("endpoint", "")).startswith("https://") or "keys" not in sub:
                return self._send(400, "bad subscription")
            subs = [s for s in load_subs() if s.get("endpoint") != sub["endpoint"]]
            subs.append({"endpoint": sub["endpoint"], "keys": sub["keys"]})
            save_subs(subs)
            print(f"[push] phone subscribed ({len(subs)} total)")
            return self._json({"ok": True})
        if p == "/api/unsubscribe":
            ep = (body.get("subscription") or {}).get("endpoint")
            save_subs([s for s in load_subs() if s.get("endpoint") != ep])
            return self._json({"ok": True})
        if p == "/api/test":
            st = stats_json()
            s = st["species"][0] if st["species"] else None
            n = push_all({"title": "🐦 Test alert from Birdwyn",
                          "body": "Alerts are working. You'll get one like this when a bird is heard at home.",
                          "image": s["photo"] if s else "", "tag": "test", "url": "/"})
            return self._json({"sent": n})
        if p == "/api/settings":
            if body.get("alerts") in ("smart", "all", "new", "off"):
                CONFIG["alerts"] = body["alerts"]
            if isinstance(body.get("cooldown_min"), (int, float)) and 1 <= body["cooldown_min"] <= 240:
                CONFIG["cooldown_min"] = int(body["cooldown_min"])
            if isinstance(body.get("min_conf"), (int, float)) and 0.5 <= body["min_conf"] <= 0.95:
                v = birdstats.set_threshold(body["min_conf"])
                print(f"[settings] detection threshold set to {v:.0%}")
            if isinstance(body.get("summary"), bool):
                CONFIG["summary"] = body["summary"]
            st_ = str(body.get("summary_time") or "")
            if len(st_) == 5 and st_[2] == ":" and st_[:2].isdigit() and st_[3:].isdigit() \
                    and int(st_[:2]) < 24 and int(st_[3:]) < 60:
                if st_ != CONFIG["summary_time"]:
                    CONFIG["summary_time"], CONFIG["summary_sent"] = st_, ""
                    if (datetime.now().hour, datetime.now().minute) >= (int(st_[:2]), int(st_[3:])):
                        CONFIG["summary_sent"] = datetime.now().date().isoformat()  # next one tomorrow
            if "lat" in body and "lon" in body:
                try:
                    la, lo = float(body["lat"]), float(body["lon"])
                    if -90 <= la <= 90 and -180 <= lo <= 180:
                        CONFIG["lat"], CONFIG["lon"] = round(la, 2), round(lo, 2)  # ~1 km is plenty
                except (TypeError, ValueError):
                    if body["lat"] is None:
                        CONFIG["lat"] = CONFIG["lon"] = None
            save_conf(CONFIG)
            if "tv_on" in body:
                if body["tv_on"]:
                    if os.path.exists(TV_OFF):
                        os.remove(TV_OFF)
                else:
                    open(TV_OFF, "w").close()
            invalidate()
            return self._json(settings_json())
        if p == "/api/summary":
            return self._json({"sent": send_summary(), **birdinsights.daily_summary()})
        if p == "/api/correct":
            c = correct(body)
            if c is None:
                return self._send(400, "bad correction")
            return self._json({"ok": True, "settings": settings_json()})
        return self._send(404, "not found")


LOCKED_PAGE = """<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">
<title>Birdwyn</title><body style="margin:0;min-height:100vh;display:grid;place-items:center;
background:#070b16;color:#e2e8f0;font-family:system-ui,sans-serif;text-align:center;padding:24px">
<div><img src="/icon-192.png" width="88" height="88" alt="" style="border-radius:20px"><h2>Birdwyn</h2>
<p style="color:#94a3b8">This is a private app. Open your personal login link,<br>or paste that link (or just its key) here.</p>
<form action="/login" method="get" style="display:flex;gap:8px;justify-content:center;margin-top:14px">
<input name="key" placeholder="Login link or key" autocomplete="off" style="padding:12px;border-radius:12px;border:1px solid #334155;
background:#0f172a;color:#e2e8f0;font-size:15px;width:210px">
<button style="padding:12px 16px;border:0;border-radius:12px;font-weight:700;background:#a5b4fc;color:#0b1222">Open</button></form></div>"""


def link():
    base = CONFIG.get("public_url")
    if not base:  # the relay address from birdtunnel's relay.json, if one is set up
        try:
            base = json.load(open(os.path.join(APP, "relay.json")))["worker"]
        except (OSError, ValueError, KeyError):
            base = f"http://127.0.0.1:{PORT}"
    return f"{base.rstrip('/')}/login?key={CONFIG['key']}"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--link", action="store_true", help="show the login link and a QR code to scan, then exit")
    ap.add_argument("--public-url", help="save the app's public https address (the tunnel hostname)")
    ap.add_argument("--new-key", action="store_true",
                    help="make a new access key: every phone is logged out until it opens the new link")
    a = ap.parse_args()
    if a.new_key:
        CONFIG["key"] = secrets.token_urlsafe(24)
        save_conf(CONFIG)
        print("New access key made. Restart birdapp.py if it is running, then open the new link:")
        a.link = True
    if a.public_url:
        CONFIG["public_url"] = a.public_url.rstrip("/")
        save_conf(CONFIG)
    if a.link:
        url = link()
        if url.startswith("https://"):
            import birdqr
            print("\nScan this with your phone's camera to log in (keep it private):\n")
            print(birdqr.terminal(url))
            print()
        else:
            print("No relay set up yet, so this link only works on this computer (see worker/README.md).")
        print(url)
        return
    Notifier().start()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    srv.handle_error = lambda *x: None
    print(f"Birdwyn app on http://127.0.0.1:{PORT}  (public: {CONFIG.get('public_url') or 'not set'})")
    print(f"Alerts: {CONFIG['alerts']}; {len(load_subs())} phone(s) subscribed. Ctrl-C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
