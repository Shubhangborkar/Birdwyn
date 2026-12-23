"""Bird photo + one-line description from Wikipedia, cached on disk.

Only the species name is sent to Wikipedia; nothing about you or your home.
Photos are from Wikimedia Commons (various free licences), for personal display.
"""
import json, os, re, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "data_birds", "birds")
UA = {"User-Agent": "Birdwyn/1.0 (https://github.com/Shubhangborkar/Birdwyn)"}
API = "https://en.wikipedia.org/api/rest_v1/page/summary/"


def _slug(sci):
    return re.sub(r"[^A-Za-z0-9]+", "_", sci).strip("_")


def _get(url, timeout=15):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return r.read()


def _one_liner(text, limit=170):
    text = re.sub(r"\s*\([^)]*\)", "", text or "").strip()   # drop parentheticals
    first = re.split(r"(?<=[.!?])\s+", text)[0] if text else ""
    if len(first) <= limit:
        return first
    cut = first[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def info(sci, common):
    """Returns {'photo': path or None, 'desc': str, 'title': str}. Never raises."""
    os.makedirs(CACHE, exist_ok=True)
    slug = _slug(sci)
    meta_path = os.path.join(CACHE, slug + ".json")
    if os.path.exists(meta_path):
        try:
            return json.load(open(meta_path))
        except Exception:
            pass
    out = {"photo": None, "desc": "", "title": common}
    for q in (sci, common):
        try:
            d = json.loads(_get(API + urllib.parse.quote(q.replace(" ", "_"))))
        except Exception:
            continue
        if d.get("type") == "disambiguation":
            continue
        out["desc"] = _one_liner(d.get("extract", ""))
        out["title"] = d.get("title") or common
        orig = ((d.get("originalimage") or {}).get("source") or "").split("?")[0]
        cands = []
        m = re.match(r"(https://upload\.wikimedia\.org/wikipedia/commons)/(\w)/(\w\w)/([^/]+)$", orig)
        if m:  # Wikimedia only serves standard thumbnail widths
            base, a, ab, name = m.groups()
            thumb_name = name + (".png" if name.lower().endswith(".svg") else "")
            for w in (1920, 1280, 960):  # full-TV-size first
                cands.append(f"{base}/thumb/{a}/{ab}/{name}/{w}px-{thumb_name}")
        if orig and not orig.lower().endswith(".svg"):
            cands.append(orig)
        for src in cands:
            try:
                data = _get(src, timeout=40)
            except Exception:
                continue
            if len(data) < 2000:
                continue
            p = os.path.join(CACHE, slug + ".jpg")
            try:  # normalise to a <=1920 px JPEG
                import cv2, numpy as np
                img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
                if img is None:
                    continue
                s = 1920 / max(img.shape[:2])
                if s < 1:
                    img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
                cv2.imwrite(p, img, [cv2.IMWRITE_JPEG_QUALITY, 90])
            except ImportError:
                open(p, "wb").write(data)
            out["photo"] = p
            break
        break
    if out["desc"] or out["photo"]:
        json.dump(out, open(meta_path, "w"))
    return out
