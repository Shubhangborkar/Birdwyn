"""Analytics over the detection log (data_birds/detections.csv).

A "visit" = a species heard again after more than VISIT_GAP seconds of quiet;
repeated calls within that gap are one visit.
"""
import csv, json, os
from collections import Counter, defaultdict
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "data_birds", "detections.csv")
CORRECTIONS = os.path.join(HERE, "data_birds", "corrections.json")
CLIPS = os.path.join(HERE, "data_birds", "clips")
THRESHOLD_FILE = os.path.join(HERE, "data_birds", "threshold.json")
DEFAULT_THRESHOLD = 0.75  # BirdNET must be at least this sure; lower = more birds but more false alarms
LOG_FLOOR = 0.5           # the listener logs anything above this, so the threshold can be lowered later
_thr = {"mtime": None, "v": DEFAULT_THRESHOLD}


def get_threshold():
    """The user's confidence threshold (set in the phone app), shared by stats, alerts, TV and listener."""
    try:
        m = os.path.getmtime(THRESHOLD_FILE)
    except OSError:
        return DEFAULT_THRESHOLD
    if m != _thr["mtime"]:
        try:
            _thr["v"] = min(0.99, max(LOG_FLOOR, float(json.load(open(THRESHOLD_FILE))["min_conf"])))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        _thr["mtime"] = m
    return _thr["v"]


def set_threshold(v):
    v = round(min(0.95, max(LOG_FLOOR, float(v))), 2)
    with open(THRESHOLD_FILE + ".tmp", "w") as f:
        json.dump({"min_conf": v}, f)
    os.replace(THRESHOLD_FILE + ".tmp", THRESHOLD_FILE)
    return v
VISIT_GAP = 60
FALSE_WINDOW = 4  # seconds around a call marked as a false alarm (one recording covers ~4 s)


def fmt_hour(h):
    return f"{(h % 12) or 12} {'AM' if h < 12 else 'PM'}"


def fmt_time(t):
    return t.strftime("%I:%M %p").lstrip("0")


def rarity(total, days, share):
    """How common a bird is on this balcony, relative to the other birds heard.
    share = this bird's fraction of all visits logged so far."""
    if total <= 2:
        return "Rare"
    if share >= 0.25 or days >= 3:
        return "Common"
    if share >= 0.10:
        return "Frequent"
    return "Occasional"


def visit_key(sci, t):
    return f"{sci}|{t.isoformat(timespec='seconds')}"


def clip_name(sci, t):
    return sci.replace(" ", "_") + "_" + t.strftime("%Y%m%dT%H%M%S") + ".m4a"


def load_corrections():
    """Edits made in the phone app: {"hidden": [visit keys], "relabel": {visit key: [sci, common]},
    "ignored": [sci]}. Applied on top of the raw log, which is never rewritten."""
    try:
        c = json.load(open(CORRECTIONS))
    except (OSError, ValueError):
        c = {}
    c.setdefault("hidden", [])
    c.setdefault("relabel", {})
    c.setdefault("ignored", [])
    c.setdefault("not_bird", [])
    c.setdefault("false", [])  # single calls marked as false alarms: "sci|time"
    return c


def save_corrections(c):
    tmp = CORRECTIONS + ".tmp"
    with open(tmp, "w") as f:
        json.dump(c, f, indent=1)
    os.replace(tmp, CORRECTIONS)


def _clips_by_species():
    out = {}
    try:
        names = os.listdir(CLIPS)
    except OSError:
        return out
    for n in names:
        if not n.endswith(".m4a") or ".tmp" in n:
            continue
        parts = n[:-4].split("_")
        conf = None
        if len(parts) >= 4 and parts[-1].isdigit() and len(parts[-1]) == 3:  # new: sci_time_conf
            conf = int(parts.pop()) / 1000
        try:
            t = datetime.strptime(parts[-1], "%Y%m%dT%H%M%S")
        except ValueError:
            continue
        out.setdefault(" ".join(parts[:-1]), []).append((t, n, conf))
    return out


def load_visits(log=LOG, raw=False, threshold=None):
    """Visits built from calls at or above the confidence threshold (the app's setting by default)."""
    thr = get_threshold() if threshold is None else threshold
    if not os.path.exists(log):
        return []
    rows = []
    with open(log, newline="") as fh:
        for r in csv.DictReader(fh):
            try:
                rows.append((datetime.fromisoformat(r["time"]), r["scientific"], r["common"], float(r["confidence"])))
            except (KeyError, ValueError):
                continue
    rows.sort()
    false = defaultdict(list)
    if not raw:
        for k in load_corrections()["false"]:
            s_, _, ts = k.partition("|")
            try:
                false[s_].append(datetime.fromisoformat(ts))
            except ValueError:
                pass
    last, visits = {}, []
    for t, sci, common, conf in rows:
        if conf < thr:
            continue
        if sci in false and any(abs((t - f).total_seconds()) < FALSE_WINDOW for f in false[sci]):
            continue  # the user marked this call as a false alarm
        if sci in last and (t - last[sci][0]).total_seconds() <= VISIT_GAP:
            v = last[sci][1]
            v["conf"] = max(v["conf"], conf)
            v["calls"] += 1
            v["end"] = t
        else:
            v = {"t": t, "end": t, "sci": sci, "common": common, "conf": conf, "calls": 1}
            visits.append(v)
        last[sci] = (t, v)
    clips = _clips_by_species()
    for v in visits:
        v["key"] = visit_key(v["sci"], v["t"])
        # the recording saved during this visit (named by its clearest call, or by visit start in older files)
        cands = sorted((ts, n, c) for ts, n, c in clips.get(v["sci"], ())
                       if v["t"] - timedelta(seconds=90) <= ts <= v["end"] and (c is None or c >= thr)
                       and not any(abs((ts - f).total_seconds()) < FALSE_WINDOW for f in false.get(v["sci"], ())))
        v["clips"] = [{"name": n, "t": ts.isoformat(), "conf": c} for ts, n, c in cands]
        best = max(cands, key=lambda x: (x[2] or 0, x[0])) if cands else None
        v["clip"] = best[1] if best else None
    if raw:
        return visits
    c = load_corrections()
    # a fix is tied to a moment, so it still applies if the threshold shifts the visit's start
    marks = defaultdict(list)
    for k in c["hidden"]:
        s_, _, ts = k.partition("|")
        marks[s_].append((datetime.fromisoformat(ts), k, None))
    for k, to in c["relabel"].items():
        s_, _, ts = k.partition("|")
        marks[s_].append((datetime.fromisoformat(ts), k, to))
    ignored = set(c["ignored"])
    out = []
    for v in visits:
        hit = next((m for m in marks.get(v["sci"], ()) if v["t"] - timedelta(seconds=VISIT_GAP) <= m[0] <= v["end"]), None)
        if hit and hit[2] is None:
            continue
        if hit:
            v["key"] = hit[1]
            v["heard_as"] = v["common"]
            v["sci"], v["common"] = hit[2]
        if v["sci"] in ignored:
            continue
        out.append(v)
    return out


def compute(now=None, log=LOG):
    now = now or datetime.now()
    today, week_ago = now.date(), now - timedelta(days=7)
    visits = load_visits(log)
    sp = defaultdict(lambda: {"total": 0, "today": 0, "week": 0, "days": set(), "hours": Counter(),
                              "first": None, "last": None, "best": 0.0, "common": "", "sci": ""})
    hourly_today, hourly_all = [0] * 24, [0] * 24
    sp_today, sp_all = [Counter() for _ in range(24)], [Counter() for _ in range(24)]  # species per hour
    for v in visits:
        s = sp[v["sci"]]
        s["sci"], s["common"] = v["sci"], v["common"]
        s["total"] += 1
        s["days"].add(v["t"].date())
        s["hours"][v["t"].hour] += 1
        s["first"] = s["first"] or v["t"]
        s["last"] = v["t"]
        s["best"] = max(s["best"], v["conf"])
        hourly_all[v["t"].hour] += 1
        sp_all[v["t"].hour][v["sci"]] += 1
        if v["t"].date() == today:
            s["today"] += 1
            hourly_today[v["t"].hour] += 1
            sp_today[v["t"].hour][v["sci"]] += 1
        if v["t"] >= week_ago:
            s["week"] += 1
    species = []
    history_days = len({v["t"].date() for v in visits})
    n_visits = len(visits) or 1
    for s in sp.values():
        s["n_days"] = len(s["days"])
        s["usual_hour"] = s["hours"].most_common(1)[0][0] if s["hours"] else None
        s["usual"] = fmt_hour(s["usual_hour"]) if s["usual_hour"] is not None else "-"
        s["rarity"] = rarity(s["total"], s["n_days"], s["total"] / n_visits)
        if s["rarity"] == "Rare" and (history_days < 2 or (now - s["first"]).total_seconds() < 86400):
            s["rarity"] = "New"  # too early to call it rare
        del s["days"]
        species.append(s)

    daily = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        dv = [v for v in visits if v["t"].date() == d]
        daily.append({"label": "Today" if i == 0 else d.strftime("%a"), "visits": len(dv),
                      "species": len({v["sci"] for v in dv})})

    hourly = hourly_today if sum(hourly_today) >= 5 else hourly_all
    peak = max(range(24), key=lambda h: hourly[h]) if sum(hourly) else None
    today_sp = sorted([s for s in species if s["today"]], key=lambda s: (-s["today"], -s["best"]))
    week_first = [s for s in species if s["first"] and s["first"] >= week_ago]
    return {
        "now": now,
        "species": species,
        "by_sci": {s["sci"]: s for s in species},
        "top_today": today_sp,
        "top_all": sorted(species, key=lambda s: (-s["total"], -s["best"])),
        "rare": sorted([s for s in species if s["rarity"] in ("Rare", "New")],
                       key=lambda s: (s["rarity"] != "Rare", s["total"], -s["last"].timestamp())),
        "recent": list(reversed(visits[-8:])),
        "hourly": hourly,
        "hourly_sp": [dict(c) for c in (sp_today if sum(hourly_today) >= 5 else sp_all)],
        "hourly_is_today": sum(hourly_today) >= 5,
        "daily": daily,
        "kpi": {
            "species_today": len(today_sp),
            "visits_today": sum(s["today"] for s in species),
            "visits_week": sum(s["week"] for s in species),
            "species_week": len([s for s in species if s["week"]]),
            "species_all": len(species),
            "new_week": len(week_first),
            "calls_today": sum(v["calls"] for v in visits if v["t"].date() == today),
            "peak": fmt_hour(peak) if peak is not None else "-",
        },
        "rarity_mix": Counter(s["rarity"] for s in species),
    }


def bird_detail(sci, now=None, log=LOG):
    """Everything about one species: patterns, trend and its visit log."""
    now = now or datetime.now()
    visits = load_visits(log)
    mine = [v for v in visits if v["sci"] == sci]
    if not mine:
        return None
    today = now.date()
    hourly = [0] * 24
    for v in mine:
        hourly[v["t"].hour] += 1
    trend = []
    for i in range(13, -1, -1):
        d = today - timedelta(days=i)
        n = sum(1 for v in mine if v["t"].date() == d)
        trend.append({"label": "Today" if i == 0 else d.strftime("%a %d").replace(" 0", " "), "visits": n})
    days = sorted({v["t"].date() for v in mine})
    span_days = max(1, (today - days[0]).days + 1)
    # streak of consecutive days heard, ending today or yesterday
    streak, d = 0, today if today in days else today - timedelta(days=1)
    dayset = set(days)
    while d in dayset:
        streak += 1
        d -= timedelta(days=1)
    gaps = [(b["t"] - a["t"]).total_seconds() for a, b in zip(mine, mine[1:])]
    others = Counter(v["common"] for v in visits if v["sci"] != sci and
                     any(abs((v["t"] - m["t"]).total_seconds()) <= 600 for m in mine))
    parts = {"Morning": range(5, 12), "Afternoon": range(12, 17), "Evening": range(17, 20), "Night": list(range(20, 24)) + list(range(0, 5))}
    return {
        "sci": sci, "common": mine[0]["common"],
        "hourly": hourly,
        "trend": trend,
        "parts": {k: sum(hourly[h] for h in r) for k, r in parts.items()},
        "calls": sum(v["calls"] for v in mine),
        "avg_conf": sum(v["conf"] for v in mine) / len(mine),
        "share": len(mine) / (len(visits) or 1),
        "per_day": len(mine) / span_days,
        "streak": streak,
        "avg_gap_h": (sum(gaps) / len(gaps) / 3600) if gaps else None,
        "heard_with": [n for n, _ in others.most_common(4)],
        "visits": [{"t": v["t"].isoformat(timespec="seconds"), "conf": round(v["conf"], 3), "calls": v["calls"],
                    "key": v["key"], "heard_as": v.get("heard_as"),
                    "clip": v["clip"], "clips": v["clips"]}
                   for v in reversed(mine)][:300],
    }
