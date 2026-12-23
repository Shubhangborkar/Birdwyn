#!/usr/bin/env python3
"""Bird board: listens to the camera's microphone, identifies birds by their
calls with BirdNET (runs locally), and shows a board of species heard on the TV.

Listens to the camera feed (go2rtc/start-tv-feed.sh must be running), or to a
local microphone if MIC_DEVICE is set in birdwyn.env.

  .venv/bin/python birdboard.py                        # run
  .venv/bin/python birdboard.py --lat 19.07 --lon 72.88  # only birds found near you (recommended)
  .venv/bin/python birdboard.py --min-conf 0.4         # more sensitive (more mistakes)
  .venv/bin/python birdboard.py --no-tv                # don't cast; board saved to data_birds/board.jpg
  .venv/bin/python birdboard.py --reset                # forget all detections

BirdNET v2.4 by the K. Lisa Yang Center for Conservation Bioacoustics (Cornell)
and Chemnitz University of Technology - CC BY-NC-SA 4.0, personal use.
"""
import argparse, csv, http.server, json, os, shutil, socket, subprocess, sys, threading, time
from datetime import datetime
from functools import partial

import cv2
import numpy as np
from ai_edge_litert.interpreter import Interpreter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "go2rtc"))
from cast import Cast  # noqa: E402
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import birdenv  # noqa: E402  (birdwyn.env settings)
import birdstats  # noqa: E402  (shared confidence threshold)

SOURCE = "rtsp://127.0.0.1:8554/birdwyn_feed"  # served by go2rtc/start-tv-feed.sh
M = os.path.join(HERE, "models", "birdnet")
MODEL = os.path.join(M, "BirdNET_GLOBAL_6K_V2.4_Model_FP16.tflite")
MDATA = os.path.join(M, "BirdNET_GLOBAL_6K_V2.4_MData_Model_V2_FP16.tflite")
LABELS = os.path.join(M, "BirdNET_GLOBAL_6K_V2.4_Labels.txt")
DATA = os.path.join(HERE, "data_birds")
SERVE = os.path.join(DATA, "serve")
DB = os.path.join(DATA, "species.json")
LOG = os.path.join(DATA, "detections.csv")
CHIME = os.path.join(HERE, "..", "go2rtc", "sounds", "chime.mp3")
CLIPS = os.path.join(DATA, "clips")            # one short recording per visit (its clearest call)
CORRECTIONS = os.path.join(DATA, "corrections.json")  # edits made in the phone app
TV_OFF = os.path.join(DATA, "tv_off")  # present = TV switched off from the phone app
PORT = 8767

SR, WIN = 48000, 144000      # BirdNET: 3 s windows at 48 kHz
HOP = WIN // 2               # analyse every 1.5 s (overlapping windows)
SAME_BIRD_GAP = 60           # seconds: repeated calls within this count as one "heard"
CAST_MIN_GAP = 20
# Not birds - BirdNET also knows these; ignore them on a bird board.
NON_BIRDS = ("Human", "Dog", "Engine", "Siren", "Gun", "Power tools", "Fireworks", "Noise", "Environmental")
# Loud non-bird sounds (dogs, trains, traffic, horns) often get matched to a bird. When BirdNET itself
# hears one of these in the same 3 s, only very clear bird calls are kept from that moment.
NOISE_SOUNDS = ("Dog", "Engine", "Siren", "Gun", "Power tools", "Fireworks")
NOISE_GATE = 0.25            # how sure BirdNET must be that it heard such a sound
NOISE_KEEP = 0.80            # bird matches at least this sure are kept even then


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))  # no packet is sent; this just picks the LAN interface
        return s.getsockname()[0]
    finally:
        s.close()


def load_labels():
    out = []
    for line in open(LABELS, encoding="utf-8"):
        line = line.strip()
        if line:
            sci, _, common = line.partition("_")
            out.append((sci, common or sci))
    return out


def region_mask(lat, lon, n):
    """Species BirdNET's range model says occur at this place this week."""
    d = datetime.now()
    week = (d.month - 1) * 4 + min(4, (d.day - 1) // 7 + 1)  # BirdNET's 48-week year
    it = Interpreter(model_path=MDATA)
    it.allocate_tensors()
    it.set_tensor(it.get_input_details()[0]["index"], np.array([[lat, lon, week]], np.float32))
    it.invoke()
    p = it.get_tensor(it.get_output_details()[0]["index"])[0][:n]
    return p >= 0.03


# Spread of points across India: used when no exact location is given but the
# laptop's timezone is India, so only birds found somewhere in India are allowed.
INDIA_POINTS = [(28.6, 77.2), (19.1, 72.9), (12.97, 77.6), (22.6, 88.4), (13.1, 80.3), (17.4, 78.5),
                (26.1, 91.7), (23.0, 72.6), (9.9, 76.3), (26.9, 75.8), (21.1, 79.1), (30.7, 76.8),
                (25.3, 83.0), (15.5, 73.8), (20.3, 85.8), (34.1, 74.8), (11.0, 76.9), (23.3, 77.4)]


def india_mask(n):
    m = np.zeros(n, bool)
    for lat, lon in INDIA_POINTS:
        m |= region_mask(lat, lon, n)
    return m


def local_timezone():
    try:
        return open("/etc/timezone").read().strip()
    except OSError:
        return ""


def audio_command():
    """The command that streams float32 mono 48 kHz audio to stdout: a local
    microphone (MIC_DEVICE in birdwyn.env) or the camera feed from go2rtc."""
    mic = birdenv.get("MIC_DEVICE")
    if mic:  # a USB or built-in microphone, read with ALSA's arecord (alsa-utils)
        return ["arecord", "-q", "-D", mic, "-f", "FLOAT_LE", "-r", str(SR), "-c", "1", "-t", "raw"], \
            f"microphone {mic}", "is the microphone plugged in? (list them with: arecord -L)"
    ff = shutil.which("ffmpeg") or os.path.expanduser("~/.local/bin/ffmpeg")
    return [ff, "-hide_banner", "-loglevel", "error", "-rtsp_transport", "tcp",
            "-i", SOURCE, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], \
        "the camera", "is the camera online and go2rtc/start-tv-feed.sh running?"


def audio_chunks():
    """Yield float32 mono 48 kHz windows from the microphone or camera, reconnecting as needed."""
    cmd, what, hint = audio_command()
    while True:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        print(f"[audio] listening to {what}")
        buf = np.zeros(0, np.float32)
        while True:
            raw = p.stdout.read(HOP * 4)
            if not raw:
                break
            buf = np.concatenate([buf, np.frombuffer(raw, np.float32)])
            if len(buf) >= WIN:
                yield buf[-WIN:].copy()
                buf = buf[-(WIN - HOP):]
        p.kill()
        print(f"[audio] lost the sound - {hint} retrying in 5s")
        time.sleep(5)


CLIP_SPACING = 4      # seconds: calls closer than this share one recording (windows overlap)
CLIPS_PER_VISIT = 15  # at most this many recordings per visit
CLIP_KEEP_DAYS = 30   # after this, keep only the clearest recording per species per hour


def clip_name(sci, t, conf):
    """One recording per call: species, call time and confidence (so the app can filter and rank)."""
    return f"{sci.replace(' ', '_')}_{t.strftime('%Y%m%dT%H%M%S')}_{int(round(conf * 1000)):03d}.m4a"


def thin_old_clips():
    """Keep storage small: older than CLIP_KEEP_DAYS, keep the best recording per species per hour."""
    cutoff, groups = time.time() - CLIP_KEEP_DAYS * 86400, {}
    for n in os.listdir(CLIPS):
        p = os.path.join(CLIPS, n)
        if not n.endswith(".m4a") or os.path.getmtime(p) > cutoff:
            continue
        parts = n[:-4].split("_")
        conf = int(parts[-1]) if len(parts[-1]) == 3 and parts[-1].isdigit() else 0
        ts = parts[-2] if conf or (len(parts[-1]) == 3 and parts[-1].isdigit()) else parts[-1]
        groups.setdefault(("_".join(parts[:2]), ts[:11]), []).append((conf, p))
    for files in groups.values():
        for _, p in sorted(files)[:-1]:
            try:
                os.remove(p)
            except OSError:
                pass


def save_clip(audio, path, replaces=None):
    """Write float32 48 kHz audio as a small AAC file, loudness-boosted for listening."""
    ff = shutil.which("ffmpeg") or os.path.expanduser("~/.local/bin/ffmpeg")
    peak = float(np.abs(audio).max()) or 1.0
    audio = np.clip(audio * min(0.9 / peak, 30.0), -1, 1).astype(np.float32)
    tmp = path + ".tmp.m4a"
    try:
        subprocess.run([ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "f32le", "-ar", str(SR), "-ac", "1",
                        "-i", "-", "-af", "highpass=f=250,afade=t=in:d=0.08,areverse,afade=t=in:d=0.15,areverse",
                        "-c:a", "aac", "-b:a", "64k", tmp], input=audio.tobytes(), check=True, timeout=30)
        os.replace(tmp, path)
        if replaces and replaces != path:
            try:
                os.remove(replaces)
            except OSError:
                pass
    except Exception as ex:
        print(f"[clip] could not save: {ex}")
        try:
            os.remove(tmp)
        except OSError:
            pass


_ign = {"mtime": None, "set": set()}


def ignored_species():
    """Species the user marked 'never detect here' in the phone app."""
    try:
        m = os.path.getmtime(CORRECTIONS)
    except OSError:
        return set()
    if m != _ign["mtime"]:
        try:
            _ign["set"] = set(json.load(open(CORRECTIONS)).get("ignored", []))
        except (OSError, ValueError):
            pass
        _ign["mtime"] = m
    return _ign["set"]


def render_board(species, highlight=None):
    W, H = 1920, 1080
    img = np.full((H, W, 3), (30, 34, 24), np.uint8)
    cv2.putText(img, "Birdwyn", (70, 105), cv2.FONT_HERSHEY_DUPLEX, 2.2, (235, 245, 235), 3, cv2.LINE_AA)
    cv2.putText(img, datetime.now().strftime("updated %d %b %H:%M"), (W - 520, 100),
                cv2.FONT_HERSHEY_SIMPLEX, 1.1, (160, 175, 160), 2, cv2.LINE_AA)
    rows = sorted(species.values(), key=lambda s: (s["sci"] != highlight, -s["last"]))[:9]
    if not rows:
        cv2.putText(img, "Listening... no birds yet", (70, 300), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (180, 190, 180), 2, cv2.LINE_AA)
    y = 220
    for s in rows:
        hl = s["sci"] == highlight
        if hl:
            cv2.rectangle(img, (50, y - 62), (W - 50, y + 40), (60, 90, 50), -1)
        cv2.putText(img, s["common"][:34], (80, y), cv2.FONT_HERSHEY_DUPLEX, 1.55, (120, 230, 255) if hl else (235, 240, 235), 2, cv2.LINE_AA)
        cv2.putText(img, s["sci"][:34], (80, y + 32), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (150, 165, 150), 1, cv2.LINE_AA)
        cv2.putText(img, f"heard {s['count']}x", (1050, y), cv2.FONT_HERSHEY_SIMPLEX, 1.3, (120, 230, 255), 2, cv2.LINE_AA)
        cv2.putText(img, "last " + datetime.fromtimestamp(s["last"]).strftime("%H:%M"), (1350, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.1, (170, 180, 170), 2, cv2.LINE_AA)
        cv2.putText(img, f"{s['best']:.0%}", (1650, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (170, 180, 170), 2, cv2.LINE_AA)
        y += 95
    cv2.putText(img, "Identified by sound with BirdNET (Cornell Lab / TU Chemnitz). % = best confidence.",
                (70, H - 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (130, 140, 130), 1, cv2.LINE_AA)
    return img


class Display(threading.Thread):
    """Decides what the TV shows: the analytics dashboard while it's quiet, a
    full-screen spotlight for SPOTLIGHT_SECS when a bird is heard."""
    SPOTLIGHT_SECS = 10
    DASH_REFRESH = 120
    MIN_CAST_GAP = 10
    CHIME_GAP = 15 * 60  # chime for every bird, but the same species at most once per 15 min

    def __init__(self, ip, cast=True):
        super().__init__(daemon=True)
        import birddash, birdstats
        self.dash, self.stats = birddash, birdstats
        self.ip, self.cast = ip, cast
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.pending, self.dirty = None, True
        self.spot_until = self.last_cast = self.last_dash = 0.0
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

        def serve(host):
            srv = http.server.ThreadingHTTPServer((host, PORT), partial(Quiet, directory=SERVE))
            srv.handle_error = lambda *a: None  # TV hanging up mid-video is normal
            threading.Thread(target=srv.serve_forever, daemon=True).start()

        try:  # this computer only: http://localhost:8767/ shows the dashboard
            serve("127.0.0.1")
        except OSError as ex:
            print(f"[tv] laptop page unavailable: {ex}")
        if cast:  # the TV fetches its screens from this computer over the home network
            shutil.copy(CHIME, os.path.join(SERVE, "chime.mp3"))
            serve(ip)

    def bird(self, sci, conf, first_ever):
        with self.lock:
            self.pending, self.dirty = (sci, conf, first_ever), True
        self.wake.set()

    def _show(self, path, chime, title):
        """Cast a screen: a still .jpg, or an .mp4 with pulsing LIVE dots (looped)."""
        name = os.path.basename(path)
        is_video = name.endswith(".mp4")
        baked = False
        if chime and is_video:
            # Put the chime inside the video itself, so the TV plays it without
            # switching to its audio-player screen first.
            try:
                ff = shutil.which("ffmpeg") or os.path.expanduser("~/.local/bin/ffmpeg")
                subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-i", path, "-i", CHIME,
                                "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                                "-movflags", "+faststart", os.path.join(SERVE, name)], check=True, timeout=60)
                baked = True
            except Exception as ex:
                print(f"[tv] couldn't add the chime to the video ({ex})")
        if not baked:
            shutil.copy(path, os.path.join(SERVE, name))
        for f in os.listdir(SERVE):
            if f.endswith((".jpg", ".mp4")) and f != name:
                os.remove(os.path.join(SERVE, f))
        still = os.path.join(os.path.dirname(path), name.split("-")[0] + "_still.jpg") if is_video else path
        if os.path.exists(still):
            shutil.copy(still, os.path.join(DATA, "board.jpg"))
        if not self.cast:
            return "saved"
        if chime and not baked:  # still-image fallback: chime as its own cast
            Cast().play(f"http://{self.ip}:{PORT}/chime.mp3", title)
            time.sleep(2.2)
        state, _ = Cast().play(f"http://{self.ip}:{PORT}/{name}", title, loop=is_video)
        return state

    def run(self):
        chimed = {}  # species -> when it last chimed on the TV
        while True:
            self.wake.wait(timeout=5)
            self.wake.clear()
            if os.path.exists(TV_OFF):  # TV switched off from the phone app: leave it alone
                if not getattr(self, "tv_paused", False):
                    self.tv_paused = True
                    print("[tv] paused from the phone app")
                    try:
                        Cast().stop()  # close the cast so the TV can sleep
                    except Exception:
                        pass
                with self.lock:
                    self.pending = None
                continue
            if getattr(self, "tv_paused", False):
                self.tv_paused, self.last_dash, self.dirty = False, 0, True
                print("[tv] resumed from the phone app")
            now = time.time()
            try:
                with self.lock:
                    p = self.pending if now - self.last_cast >= self.MIN_CAST_GAP else None
                    if p:
                        self.pending = None
                if p:
                    sci, conf, first = p
                    chime = first or time.time() - chimed.get(sci, 0) >= self.CHIME_GAP
                    if chime:
                        chimed[sci] = time.time()
                    jpg = self.dash.spotlight(self.stats.compute(), sci, conf)
                    print(f"[tv] spotlight: {sci}{' with chime' if chime else ''} ({self._show(jpg, chime, 'Birdwyn')})")
                    shown = time.time()
                    self.last_cast, self.spot_until = shown, shown + self.SPOTLIGHT_SECS
                    # Prepare the dashboard while the bird is on screen, so it can
                    # switch back right on time (rendering takes a few seconds).
                    dash = self.dash.dashboard(self.stats.compute())
                    time.sleep(max(0.0, self.spot_until - time.time()))
                    with self.lock:
                        newer = self.pending is not None
                    if newer:
                        self.last_dash = 0  # another bird is waiting: show it next
                        continue
                    state = self._show(dash, False, "Birdwyn")
                    print(f"[tv] back to dashboard after {time.time() - shown:.0f}s ({state})")
                    self.last_cast = self.last_dash = time.time()
                    self.dirty = False
                elif now >= self.spot_until and (now - self.last_dash >= self.DASH_REFRESH
                                                 or (self.dirty and now - self.last_dash >= 60)):
                    jpg = self.dash.dashboard(self.stats.compute())
                    state = self._show(jpg, False, "Birdwyn")
                    if self.last_dash == 0 or self.dirty:
                        print(f"[tv] dashboard ({state})")
                    self.last_cast = self.last_dash = time.time()
                    self.dirty = False
            except Exception as ex:
                print(f"[tv] update failed: {ex}")
                time.sleep(5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lat", type=float)
    ap.add_argument("--lon", type=float)
    ap.add_argument("--min-conf", type=float, default=birdstats.LOG_FLOOR,
                    help="log floor; what counts as a bird is the threshold set in the phone app")
    ap.add_argument("--no-tv", action="store_true")
    ap.add_argument("--reset", action="store_true")
    a = ap.parse_args()
    env = birdenv.load()
    if a.lat is None and a.lon is None and env.get("LAT") and env.get("LON"):
        a.lat, a.lon = float(env["LAT"]), float(env["LON"])
    if not env.get("TV_IP") and not a.no_tv:
        print("No TV_IP in birdwyn.env - running without a TV.")
        a.no_tv = True
    if a.reset:
        shutil.rmtree(DATA, ignore_errors=True)
        print("Forgot all detections.")
        return
    os.makedirs(SERVE, exist_ok=True)

    labels = load_labels()
    keep = np.array([not any(c.startswith(nb) for nb in NON_BIRDS) for _, c in labels])
    noise_idx = np.array([i for i, (_, c) in enumerate(labels) if any(c.startswith(nb) for nb in NOISE_SOUNDS)], dtype=int)
    noise_said = 0.0
    if a.lat is not None and a.lon is not None:
        keep &= region_mask(a.lat, a.lon, len(labels))
        print(f"Region filter on: {int(keep.sum())} species possible here this week.")
    elif local_timezone() in ("Asia/Kolkata", "Asia/Calcutta"):
        keep &= india_mask(len(labels))
        print(f"India filter on (from timezone): {int(keep.sum())} species possible this week. "
              "Set LAT/LON in birdwyn.env for your exact area.")
    else:
        print("No location given - all ~6,500 species allowed (set LAT/LON in birdwyn.env for fewer mistakes).")

    try:  # lets the phone app suggest local birds first when fixing a wrong detection
        with open(os.path.join(DATA, "local_species.json"), "w") as fh:
            json.dump([labels[i][0] for i in np.where(keep)[0]], fh)
    except OSError:
        pass
    it = Interpreter(model_path=MODEL, num_threads=2)
    it.allocate_tensors()
    inp, out = it.get_input_details()[0]["index"], it.get_output_details()[0]["index"]

    species = json.load(open(DB)) if os.path.exists(DB) else {}
    display = Display(lan_ip(), cast=not a.no_tv)
    display.start()
    new_file = not os.path.exists(LOG)
    logf = open(LOG, "a", newline="")
    log = csv.writer(logf)
    if new_file:
        log.writerow(["time", "scientific", "common", "confidence"])
    print(f"Logging calls above {a.min_conf:.0%}; counting birds above {birdstats.get_threshold():.0%} "
          "(change in the app: Settings > Detection threshold). Ctrl-C to stop.")

    os.makedirs(CLIPS, exist_ok=True)
    visit = {}  # sci -> [visit start, last call time, best confidence so far]
    prev = None
    last_status = time.time()
    for win in audio_chunks():
        clip_audio = win if prev is None else np.concatenate([prev[:HOP], win])  # 4.5 s with a little lead-in
        prev = win
        peak = float(np.abs(win).max())
        if peak < 1e-4:
            continue  # silence
        it.set_tensor(inp, win[None])  # as recorded: boosting quiet audio just amplifies noise
        it.invoke()
        prob = 1 / (1 + np.exp(-np.clip(it.get_tensor(out)[0][:len(labels)], -15, 15)))
        noise_i = noise_idx[np.argmax(prob[noise_idx])] if len(noise_idx) else None
        noise = float(prob[noise_i]) if noise_i is not None else 0.0
        prob[~keep] = 0
        idx = np.where(prob >= a.min_conf)[0]
        if noise >= NOISE_GATE and len(idx):
            dropped = [labels[i][1] for i in idx if prob[i] < NOISE_KEEP]
            idx = np.array([i for i in idx if prob[i] >= NOISE_KEEP], dtype=int)
            if dropped and time.time() - noise_said > 30:
                noise_said = time.time()
                print(f"[noise] heard {labels[noise_i][1]} ({noise:.0%}); skipped {', '.join(dropped)}")
        ign = ignored_species()
        if ign:
            idx = np.array([i for i in idx if labels[i][0] not in ign], dtype=int)
        stamp = datetime.now().replace(microsecond=0)
        thr = birdstats.get_threshold()
        changed, first, changed_conf = None, False, 0.0
        for i in idx[np.argsort(-prob[idx])][:3]:
            sci, common = labels[i]
            conf, now = float(prob[i]), time.time()
            log.writerow([stamp.isoformat(), sci, common, f"{conf:.3f}"])
            logf.flush()
            v = visit.get(sci)
            if v is None or (stamp - v["last"]).total_seconds() > SAME_BIRD_GAP:
                v = visit[sci] = {"last": stamp, "n": 0, "prev": None}  # same rule the stats use to split visits
            v["last"] = stamp
            pv = v["prev"]  # (time, conf, path) of the latest recording in this visit
            path = os.path.join(CLIPS, clip_name(sci, stamp, conf))
            if pv and (stamp - pv[0]).total_seconds() < CLIP_SPACING:
                if conf > pv[1]:  # same call, clearer take: replace that recording
                    v["prev"] = (stamp, conf, path)
                    threading.Thread(target=save_clip, args=(clip_audio.copy(), path, pv[2]), daemon=True).start()
            elif v["n"] < CLIPS_PER_VISIT:  # a separate call: its own recording
                v["n"] += 1
                v["prev"] = (stamp, conf, path)
                threading.Thread(target=save_clip, args=(clip_audio.copy(), path), daemon=True).start()
            if conf < thr:
                continue  # logged (and recorded) but below the threshold: not counted as a bird
            s = species.get(sci)
            if s is None:
                species[sci] = {"sci": sci, "common": common, "count": 1, "first": now, "last": now, "best": conf}
                if not first:
                    changed, first, changed_conf = sci, True, conf
                print(f"[bird] NEW {common} ({sci}) {conf:.0%}")
            else:
                if now - s["last"] > SAME_BIRD_GAP:
                    s["count"] += 1
                    if not changed:
                        changed, changed_conf = sci, conf
                    print(f"[bird] {common} again - heard {s['count']}x ({conf:.0%})")
                s["last"], s["best"] = now, max(s["best"], conf)
        if changed:
            with open(DB + ".tmp", "w") as fh:
                json.dump(species, fh, indent=2)
            os.replace(DB + ".tmp", DB)
            display.bird(changed, changed_conf, first)
        elif len(idx):
            display.dirty = True  # same bird still calling: refresh counts on the next dashboard
        if time.time() - last_status > 120:
            last_status = time.time()
            if int(last_status) % 3600 < 120:
                threading.Thread(target=thin_old_clips, daemon=True).start()
            print(f"[status] listening; {len(species)} species so far")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
