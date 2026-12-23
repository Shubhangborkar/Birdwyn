"""Reads birdwyn.env (KEY=value lines) from the repository root.

Environment variables of the same name win, so `TV_IP= python birdboard.py`
works for a one-off run.
"""
import os

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "birdwyn.env")


def load():
    out = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip()
                if v[:1] in "'\"" and v[:1] and v.find(v[0], 1) > 0:  # quoted: keep # and & inside
                    v = v[1:v.find(v[0], 1)]
                else:  # unquoted: a " #" starts a comment
                    v = v.split(" #", 1)[0].strip()
                out[k.strip()] = v
    except OSError:
        pass
    for k in list(out) + ["CAMERA_URL", "CAMERA_IP", "CAMERA_RTSP_PORT", "CAMERA_RTSP_PATH", "MIC_DEVICE", "TV_IP", "LAT", "LON"]:
        if k in os.environ:
            out[k] = os.environ[k]
    return out


def get(key, default=""):
    return load().get(key) or default
