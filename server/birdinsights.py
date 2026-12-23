"""Deeper insights for the Birdwyn app: period comparison, calendar heatmap,
dawn chorus (activity vs sunrise/sunset), weather, seasonal visitors, life list,
milestones and the evening summary.

Sunrise/sunset are computed locally. Weather comes from Open-Meteo (free, no key);
only the location rounded to ~10 km is sent, and results are cached for an hour.
"""
import json, math, os, time, urllib.request
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone

import birdstats

HERE = os.path.dirname(os.path.abspath(__file__))
WEATHER_CACHE = os.path.join(HERE, "data_birds", "weather.json")

# --------------------------------------------------------------- seasonal --
WINTER, PASSAGE, MONSOON, SUMMER = "Winter visitor", "Passage migrant", "Monsoon visitor", "Summer visitor"
SEASON_MONTHS = {WINTER: [10, 11, 12, 1, 2, 3, 4], PASSAGE: [3, 4, 5, 8, 9, 10], MONSOON: [6, 7, 8, 9],
                 SUMMER: [3, 4, 5, 6]}
SEASON_TEXT = {WINTER: "usually here Oct–Apr, breeds up north", PASSAGE: "passes through in spring and autumn",
               MONSOON: "arrives with the monsoon, Jun–Sep", SUMMER: "usually here Mar–Jun"}
# Birds that are migratory over most of India (scientific names as BirdNET reports them).
MIGRANTS = {
    "Ficedula parva": WINTER, "Ficedula albicilla": WINTER, "Ficedula superciliaris": WINTER,
    "Ficedula strophiata": WINTER, "Muscicapa dauurica": WINTER, "Muscicapa sibirica": WINTER,
    "Muscicapa muttui": WINTER, "Cyornis rubeculoides": WINTER, "Eumyias thalassinus": WINTER,
    "Phylloscopus trochiloides": WINTER, "Phylloscopus humei": WINTER, "Phylloscopus collybita": WINTER,
    "Phylloscopus nitidus": WINTER, "Phylloscopus fuscatus": WINTER, "Phylloscopus griseolus": WINTER,
    "Phylloscopus magnirostris": WINTER, "Phylloscopus occipitalis": WINTER, "Phylloscopus inornatus": WINTER,
    "Acrocephalus dumetorum": WINTER, "Acrocephalus stentoreus": WINTER, "Iduna caligata": WINTER,
    "Iduna rama": WINTER, "Curruca curruca": WINTER, "Sylvia curruca": WINTER, "Curruca hortensis": WINTER,
    "Hirundo rustica": WINTER, "Delichon urbicum": WINTER, "Motacilla alba": WINTER, "Motacilla cinerea": WINTER,
    "Motacilla flava": WINTER, "Motacilla citreola": WINTER, "Anthus hodgsoni": WINTER, "Anthus trivialis": WINTER,
    "Lanius cristatus": WINTER, "Lanius isabellinus": WINTER, "Lanius phoenicuroides": WINTER,
    "Monticola solitarius": WINTER, "Monticola cinclorhyncha": WINTER, "Luscinia svecica": WINTER,
    "Phoenicurus ochruros": WINTER, "Tarsiger cyanurus": WINTER, "Saxicola maurus": WINTER,
    "Pastor roseus": WINTER, "Oenanthe isabellina": WINTER, "Emberiza melanocephala": WINTER,
    "Emberiza bruniceps": WINTER, "Accipiter nisus": WINTER, "Circus aeruginosus": WINTER,
    "Circus macrourus": WINTER, "Circus pygargus": WINTER, "Falco tinnunculus": WINTER,
    "Actitis hypoleucos": WINTER, "Tringa ochropus": WINTER, "Tringa glareola": WINTER, "Tringa nebularia": WINTER,
    "Tringa stagnatilis": WINTER, "Gallinago gallinago": WINTER, "Charadrius dubius": WINTER,
    "Anas acuta": WINTER, "Spatula querquedula": WINTER, "Anas crecca": WINTER, "Mareca strepera": WINTER,
    "Ciconia nigra": WINTER, "Grus grus": WINTER, "Coracias garrulus": PASSAGE, "Oriolus oriolus": PASSAGE,
    "Cuculus canorus": PASSAGE, "Merops persicus": PASSAGE, "Apus apus": PASSAGE, "Merops philippinus": SUMMER,
    "Clamator jacobinus": MONSOON, "Pitta brachyura": MONSOON, "Hierococcyx sparverioides": SUMMER,
    "Cuculus micropterus": SUMMER, "Eudynamys scolopaceus": None,  # resident, louder in summer
}


def seasonal(visits, now):
    """Migratory birds heard, with their season and whether they're still around."""
    by = defaultdict(list)
    for v in visits:
        by[v["sci"]].append(v)
    out = []
    for sci, vs in by.items():
        kind = MIGRANTS.get(sci)
        months = sorted({v["t"].month for v in vs})
        span = (now - vs[0]["t"]).days
        if not kind and span >= 300 and len(months) <= 7:  # data-driven, after ~a year of listening
            kind = "Seasonal"
        if not kind:
            continue
        # this season's arrival = first visit after a quiet spell of 60+ days
        arrived = vs[0]["t"]
        for a, b in zip(vs, vs[1:]):
            if (b["t"] - a["t"]).days >= 60:
                arrived = b["t"]
        quiet = (now - vs[-1]["t"]).days
        out.append({"sci": sci, "common": vs[-1]["common"], "kind": kind,
                    "about": SEASON_TEXT.get(kind, "only around some months"),
                    "in_season": now.month in SEASON_MONTHS.get(kind, months),
                    "arrived": arrived.isoformat(timespec="seconds"), "last": vs[-1]["t"].isoformat(timespec="seconds"),
                    "visits": len(vs), "status": "Around now" if quiet <= 7 else f"Not heard for {quiet} days"})
    return sorted(out, key=lambda x: x["last"], reverse=True)


def season_of(sci):
    k = MIGRANTS.get(sci)
    return {"kind": k, "about": SEASON_TEXT[k]} if k else None


# ---------------------------------------------------------------- compare --
def compare(visits, now, days):
    if days == 1:
        cur0 = datetime.combine(now.date(), datetime.min.time())
        prev0, prev1 = cur0 - timedelta(days=1), now - timedelta(days=1)
        labels = ("Today so far", "Yesterday, same time")
    else:
        cur0 = now - timedelta(days=days)
        prev0, prev1 = now - timedelta(days=2 * days), cur0
        labels = (f"Last {days} days", f"{days} days before")
    cur = [v for v in visits if cur0 <= v["t"] <= now]
    prev = [v for v in visits if prev0 <= v["t"] < prev1]
    cc, pc = Counter(v["sci"] for v in cur), Counter(v["sci"] for v in prev)
    names = {v["sci"]: v["common"] for v in cur + prev}
    rows = []
    for sci in set(cc) | set(pc):
        a, b = cc[sci], pc[sci]
        status = "new" if not b else "gone" if not a else "up" if a > b else "down" if a < b else "same"
        rows.append({"sci": sci, "common": names[sci], "cur": a, "prev": b, "status": status})
    rows.sort(key=lambda r: (-(r["cur"] - r["prev"]) if r["status"] != "gone" else 1e9, -r["cur"]))
    return {"labels": labels,
            "cur": {"visits": len(cur), "species": len(cc), "calls": sum(v["calls"] for v in cur)},
            "prev": {"visits": len(prev), "species": len(pc), "calls": sum(v["calls"] for v in prev)},
            "rows": rows}


# ---------------------------------------------------------------- heatmap --
def heatmap(visits, now, weeks=26):
    today = now.date()
    start = today - timedelta(days=today.weekday() + 7 * (weeks - 1))  # a Monday
    per = defaultdict(list)
    for v in visits:
        if v["t"].date() >= start:
            per[v["t"].date()].append(v["sci"])
    days = []
    d = start
    while d <= today:
        days.append({"d": d.isoformat(), "visits": len(per[d]), "species": len(set(per[d]))})
        d += timedelta(days=1)
    first = visits[0]["t"].date().isoformat() if visits else today.isoformat()
    return {"start": start.isoformat(), "days": days, "listening_since": first}


# -------------------------------------------------------------------- sun --
def sun_times(d, lat, lon):
    """Local sunrise and sunset (naive datetimes) for date d - NOAA approximation, ~1 min accuracy."""
    n = d.timetuple().tm_yday
    g = 2 * math.pi / 365 * (n - 1)
    eq = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
                   - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    decl = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
            + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    la = math.radians(lat)
    x = math.cos(math.radians(90.833)) / (math.cos(la) * math.cos(decl)) - math.tan(la) * math.tan(decl)
    if not -1 <= x <= 1:
        return None, None  # polar day/night
    ha = math.degrees(math.acos(x))
    base = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)

    def local(mins):
        return (base + timedelta(minutes=mins)).astimezone().replace(tzinfo=None, microsecond=0)
    return local(720 - 4 * (lon + ha) - eq), local(720 - 4 * (lon - ha) - eq)


def dawn_chorus(visits, now, lat, lon):
    if lat is None or lon is None:
        return None
    rise_bins = list(range(-90, 300, 30))    # minutes from sunrise
    set_bins = list(range(-240, 120, 30))    # minutes from sunset
    rb, sb = [0] * len(rise_bins), [0] * len(set_bins)
    first_by_day, cache = {}, {}
    for v in visits:
        d = v["t"].date()
        if d not in cache:
            cache[d] = sun_times(d, lat, lon)
        sr, ss = cache[d]
        if not sr:
            continue
        m1 = (v["t"] - sr).total_seconds() / 60
        m2 = (v["t"] - ss).total_seconds() / 60
        if -90 <= m1 < 300:
            rb[int((m1 + 90) // 30)] += 1
        if -240 <= m2 < 120:
            sb[int((m2 + 240) // 30)] += 1
        if v["t"].hour >= 3 and d not in first_by_day:
            first_by_day[d] = (v, m1)
    sr, ss = sun_times(now.date(), lat, lon)
    ft = first_by_day.get(now.date())
    offs = [m for _, m in first_by_day.values()]
    return {"sunrise": sr.isoformat() if sr else None, "sunset": ss.isoformat() if ss else None,
            "rise_bins": rise_bins, "rise": rb, "set_bins": set_bins, "set": sb,
            "first_today": {"common": ft[0]["common"], "t": ft[0]["t"].isoformat(), "min": round(ft[1])} if ft else None,
            "avg_first_min": round(sum(offs) / len(offs)) if offs else None, "days": len(offs)}


# ---------------------------------------------------------------- weather --
WMO = {0: "Clear", 1: "Mostly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog", 51: "Drizzle",
       53: "Drizzle", 55: "Drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain",
       67: "Freezing rain", 71: "Snow", 73: "Snow", 75: "Snow", 80: "Showers", 81: "Showers", 82: "Heavy showers",
       95: "Thunderstorm", 96: "Thunderstorm", 99: "Thunderstorm"}
def wicon(code):
    """Icon name for a WMO weather code (matches the app's icon set)."""
    if code in (0, 1):
        return "sun"
    if code == 2:
        return "partly"
    if code == 3:
        return "cloud"
    if code in (45, 48):
        return "fog"
    return "storm" if code >= 95 else "rain" if code >= 51 else "cloud"


def fetch_weather(lat, lon):
    lat, lon = round(lat, 1), round(lon, 1)  # ~10 km: enough for weather, vague enough for privacy
    try:
        c = json.load(open(WEATHER_CACHE))
        if c.get("loc") == [lat, lon] and time.time() - c.get("at", 0) < 3600:
            return c["data"]
    except (OSError, ValueError):
        c = None
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&timezone=auto&past_days=31"
           "&forecast_days=1&hourly=temperature_2m,precipitation,weather_code"
           "&current=temperature_2m,weather_code,precipitation,relative_humidity_2m" % (lat, lon))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Birdwyn/1.0"})
        data = json.load(urllib.request.urlopen(req, timeout=8))
        with open(WEATHER_CACHE + ".tmp", "w") as f:
            json.dump({"loc": [lat, lon], "at": time.time(), "data": data}, f)
        os.replace(WEATHER_CACHE + ".tmp", WEATHER_CACHE)
        return data
    except Exception as ex:
        print(f"[weather] {ex}")
        return c["data"] if c else None


def weather(visits, now, lat, lon):
    if lat is None or lon is None:
        return None
    w = fetch_weather(lat, lon)
    if not w or "hourly" not in w:
        return {"error": "Weather unavailable right now"}
    H = w["hourly"]
    hours = {datetime.fromisoformat(t): (temp, rain or 0, code)
             for t, temp, rain, code in zip(H["time"], H["temperature_2m"], H["precipitation"], H["weather_code"])}
    vc = Counter(v["t"].replace(minute=0, second=0) for v in visits)
    today = [{"h": h, "temp": hours.get(datetime.combine(now.date(), datetime.min.time()) + timedelta(hours=h), (None,))[0],
              "rain": hours.get(datetime.combine(now.date(), datetime.min.time()) + timedelta(hours=h), (0, 0))[1],
              "visits": vc[datetime.combine(now.date(), datetime.min.time()) + timedelta(hours=h)]} for h in range(24)]
    # daytime hours since listening began: how activity varies with rain and temperature
    start = visits[0]["t"].replace(minute=0, second=0) if visits else now
    bands = [("Below 20°", -99, 20), ("20–25°", 20, 25), ("25–30°", 25, 30), ("30–35°", 30, 35), ("35°+", 35, 99)]
    agg = {"rain": [0, 0], "dry": [0, 0]}
    bagg = {b[0]: [0, 0] for b in bands}
    for t, (temp, rain, code) in hours.items():
        if t < start or t > now or not 6 <= t.hour <= 19 or temp is None:
            continue
        n = vc[t]
        agg["rain" if rain >= 0.2 else "dry"][0] += n
        agg["rain" if rain >= 0.2 else "dry"][1] += 1
        for name, lo, hi in bands:
            if lo <= temp < hi:
                bagg[name][0] += n
                bagg[name][1] += 1
    avg = lambda a: round(a[0] / a[1], 1) if a[1] else None
    rain_avg, dry_avg = avg(agg["rain"]), avg(agg["dry"])
    if rain_avg is not None and dry_avg:
        diff = (dry_avg - rain_avg) / dry_avg * 100
        insight = (f"Birds are {abs(diff):.0f}% {'quieter' if diff > 0 else 'busier'} when it rains"
                   if abs(diff) >= 10 else "Rain doesn't seem to change much")
    else:
        insight = "No rainy hours logged yet. The comparison will appear after some rain."
    cur = w.get("current", {})
    return {"now": {"temp": cur.get("temperature_2m"), "code": cur.get("weather_code"),
                    "text": WMO.get(cur.get("weather_code"), ""), "icon": wicon(cur.get("weather_code") or 0),
                    "humidity": cur.get("relative_humidity_2m"), "rain": cur.get("precipitation")},
            "today": today, "rain_avg": rain_avg, "dry_avg": dry_avg, "rain_hours": agg["rain"][1],
            "dry_hours": agg["dry"][1], "insight": insight,
            "bands": [{"band": n, "avg": avg(bagg[n]), "hours": bagg[n][1]} for n, _, _ in bands if bagg[n][1]]}


# ----------------------------------------------------- life list & badges --
GROUPS = [("Raptor", "bird", ("Shikra", "Hawk", "Eagle", "Kite", "Falcon", "Kestrel", "Buzzard", "Harrier", "Sparrowhawk",
                           "Goshawk", "Baza", "Osprey")),
          ("Owl", "bird", ("Owl",)), ("Kingfisher", "bird", ("Kingfisher",)),
          ("Woodpecker", "bird", ("Woodpecker", "Flameback")), ("Hornbill", "bird", ("Hornbill",)),
          ("Parrot", "bird", ("Parrot", "Parakeet")), ("Sunbird", "bird", ("Sunbird",)),
          ("Cuckoo", "bird", ("Cuckoo", "Koel", "Coucal")), ("Heron", "bird", ("Heron", "Egret", "Bittern")),
          ("Barbet", "bird", ("Barbet",)), ("Flycatcher", "bird", ("Flycatcher",))]


def life_list(visits, photo=lambda sci, common: ""):
    first, total = {}, Counter()
    for v in visits:
        first.setdefault(v["sci"], v)
        total[v["sci"]] += 1
    out = []
    for i, (sci, v) in enumerate(sorted(first.items(), key=lambda kv: kv[1]["t"]), 1):
        g = next(((n, ic) for n, ic, keys in GROUPS if any(k in v["common"] for k in keys)), None)
        out.append({"n": i, "sci": sci, "common": v["common"], "first": v["t"].isoformat(timespec="seconds"),
                    "total": total[sci], "group": g[0] if g else None, "icon": g[1] if g else None,
                    "season": MIGRANTS.get(sci), "photo": photo(sci, v["common"])})
    return out


def milestones(visits, now):
    got, nxt = [], []
    sp_seen, days_seen, nvis = {}, set(), 0
    species_goals, visit_goals, day_goals = [1, 5, 10, 15, 25, 40, 50, 75, 100, 150, 200], \
        [10, 50, 100, 250, 500, 1000, 2500, 5000, 10000], [1, 3, 7, 14, 30, 60, 100, 200, 365]
    groups_hit = {}
    for v in visits:
        nvis += 1
        if nvis in visit_goals:
            got.append({"icon": "trend", "title": f"{nvis:,} visits logged", "t": v["t"].isoformat()})
        if v["sci"] not in sp_seen:
            sp_seen[v["sci"]] = v["t"]
            n = len(sp_seen)
            if n in species_goals:
                got.append({"icon": "trophy" if n >= 10 else "feather", "title": "First bird heard" if n == 1 else f"{n} species",
                            "sub": f"{ordinal(n)}: {v['common']}", "t": v["t"].isoformat()})
            for name, icon, keys in GROUPS:
                if name not in groups_hit and any(k in v["common"] for k in keys):
                    groups_hit[name] = 1
                    got.append({"icon": icon, "title": f"First {name.lower()}", "sub": v["common"], "t": v["t"].isoformat()})
            if MIGRANTS.get(v["sci"]):
                got.append({"icon": "globe", "title": "Migrant spotted", "sub": f"{v['common']} · {MIGRANTS[v['sci']]}",
                            "t": v["t"].isoformat()})
        if v["t"].date() not in days_seen:
            days_seen.add(v["t"].date())
            if len(days_seen) in day_goals and len(days_seen) > 1:
                got.append({"icon": "calendar", "title": f"{len(days_seen)} days of birds", "t": v["t"].isoformat()})
    ns, nd = len(sp_seen), len(days_seen)
    goal = lambda goals, x: next((g for g in goals if g > x), None)
    for icon, label, x, goals in (("trophy", "species", ns, species_goals), ("trend", "visits", nvis, visit_goals),
                                  ("calendar", "days with birds", nd, day_goals)):
        g = goal(goals, x)
        if g:
            nxt.append({"icon": icon, "title": f"{g:,} {label}", "have": x, "goal": g})
    for name, icon, _ in GROUPS:
        if name not in groups_hit:
            nxt.append({"icon": icon, "title": f"First {name.lower()}", "have": 0, "goal": 1})
    return {"got": sorted(got, key=lambda m: m["t"], reverse=True), "next": nxt}


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# -------------------------------------------------------- evening summary --
def daily_summary(now=None):
    now = now or datetime.now()
    visits = birdstats.load_visits()
    today = [v for v in visits if v["t"].date() == now.date()]
    if not today:
        return {"title": "🌙 A quiet day on the balcony", "body": "No birds were heard today."}
    before = {v["sci"] for v in visits if v["t"].date() < now.date()}
    c = Counter(v["common"] for v in today)
    new = sorted({v["common"] for v in today if v["sci"] not in before})
    hours = Counter(v["t"].hour for v in today)
    peak = max(hours, key=hours.get)
    top = ", ".join(f"{n} ({k})" for n, k in c.most_common(3))
    body = f"{len(c)} species · {len(today)} visits. Most heard: {top}. Busiest around {birdstats.fmt_hour(peak)}."
    if new and before:
        names = ", ".join(new[:3]) + (f" and {len(new) - 3} more" if len(new) > 3 else "")
        body = f"New: {names}! " + body
    return {"title": f"🌙 Today on your balcony: {len(c)} species", "body": body}


# ------------------------------------------------------------------- all --
def insights(lat=None, lon=None, photo=lambda sci, common: "", now=None):
    now = now or datetime.now()
    visits = birdstats.load_visits()
    return {"compare": {str(n): compare(visits, now, n) for n in (1, 7, 30)},
            "heatmap": heatmap(visits, now),
            "sun": dawn_chorus(visits, now, lat, lon),
            "weather": weather(visits, now, lat, lon),
            "seasonal": seasonal(visits, now),
            "life": life_list(visits, photo),
            "milestones": milestones(visits, now),
            "has_location": lat is not None and lon is not None}
