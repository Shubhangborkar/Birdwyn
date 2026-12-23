"""TV screens for the bird board, designed as HTML and rendered to a 1920x1080
image with headless Google Chrome (the TV's cast player shows still images).

  dashboard(stats)            -> path to JPEG  (shown while it's quiet)
  spotlight(stats, sci, conf) -> path to JPEG  (shown when a bird is heard)
"""
import base64, html, os, shutil, subprocess, time
from pathlib import Path

import birdinfo

_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app_web", "logo-mark.png")
LOGO = ('<img src="data:image/png;base64,' + base64.b64encode(open(_ICON, "rb").read()).decode()
        + '" style="width:100%;height:100%;display:block" alt="">') if os.path.exists(_ICON) else "🪶"
from birdstats import fmt_time

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "data_birds", "render")
PROFILE = os.path.join(HERE, "data_birds", ".chrome-profile")  # separate from your own Chrome profile
CHROME = shutil.which("google-chrome") or shutil.which("google-chrome-stable") or "google-chrome"

RARITY_COLORS = {"Common": ("#7dd3fc", "#0c4a6e"), "Frequent": ("#60a5fa", "#1e3a8a"),
                 "Occasional": ("#a5b4fc", "#312e81"), "Rare": ("#f9a8d4", "#831843"),
                 "New": ("#e0e7ff", "#3730a3")}
GRADS = ["linear-gradient(135deg,#ffffff,#93c5fd)", "linear-gradient(135deg,#bfdbfe,#60a5fa)",
         "linear-gradient(135deg,#93c5fd,#818cf8)", "linear-gradient(135deg,#c7d2fe,#6366f1)",
         "linear-gradient(135deg,#e0f2fe,#3b82f6)"]

e = lambda s: html.escape(str(s))


def _photo(s):
    i = birdinfo.info(s["sci"], s["common"])
    return (Path(i["photo"]).as_uri() if i.get("photo") else None), i.get("desc", "")


def _img(uri, cls=""):
    if uri:
        return f'<div class="img {cls}" style="background-image:url(\'{uri}\')"></div>'
    return f'<div class="img noimg {cls}">🐦</div>'


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1920px;height:1080px;overflow:hidden}
body{font-family:'Ubuntu','DejaVu Sans',sans-serif;color:#e8eef7;
 background:#060a18;position:relative}
.bg{position:absolute;inset:0;z-index:0;
 background:
  radial-gradient(1100px 700px at 6% -12%,rgba(37,99,235,.42),transparent 62%),
  radial-gradient(900px 700px at 105% 24%,rgba(99,102,241,.30),transparent 60%),
  radial-gradient(900px 600px at 40% 125%,rgba(56,189,248,.14),transparent 60%),
  linear-gradient(160deg,#08102a,#060a18 55%,#070c1f)}
.mosaic{position:absolute;inset:-40px;z-index:0;display:grid;grid-template-columns:repeat(6,1fr);
 opacity:.07;filter:blur(24px) saturate(1.1)}
.mosaic div{background-size:cover;background-position:center}
.wrap{position:relative;z-index:1;padding:34px 44px;height:100%;display:flex;flex-direction:column;gap:22px}
.glass{background:linear-gradient(155deg,rgba(18,28,60,.78),rgba(9,14,34,.86));
 border:1px solid rgba(147,197,253,.16);border-radius:26px;
 box-shadow:0 20px 50px rgba(0,0,0,.35),inset 0 1px 0 rgba(255,255,255,.08)}
.h{display:flex;align-items:center;justify-content:space-between}
.brand{display:flex;align-items:center;gap:18px}
.logo{width:72px;height:72px;display:grid;place-items:center;font-size:34px;filter:drop-shadow(0 6px 20px rgba(59,130,246,.5))}
.title{font-size:46px;font-weight:700;letter-spacing:-.5px}
.sub{font-size:20px;color:#aab8d6;margin-top:2px}
.right{display:flex;align-items:center;gap:22px}
.pill{display:flex;align-items:center;gap:10px;padding:10px 20px;border-radius:999px;font-size:20px;font-weight:600;
 background:rgba(37,99,235,.16);border:1px solid rgba(96,165,250,.4);color:#c7dbff}
.dot{width:12px;height:12px;border-radius:50%;background:#60a5fa;box-shadow:0 0 0 6px rgba(96,165,250,.18),0 0 18px #60a5fa}
.clock{text-align:right}.clock b{font-size:44px;font-weight:700}.clock span{display:block;font-size:18px;color:#b4c0d3}
.kpis{display:grid;grid-template-columns:repeat(5,1fr);gap:20px}
.kpi{padding:20px 26px;position:relative;overflow:hidden}
.kpi .lab{font-size:18px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1.5px}
.kpi .val{font-size:62px;font-weight:700;line-height:1.1;margin-top:6px;-webkit-background-clip:text;background-clip:text;color:transparent}
.kpi .note{font-size:17px;color:#cbd5e1;margin-top:2px}
.kpi .glow{position:absolute;right:-40px;top:-40px;width:150px;height:150px;border-radius:50%;opacity:.25;filter:blur(10px)}
.sec{font-size:22px;font-weight:700;letter-spacing:.3px;display:flex;justify-content:space-between;align-items:baseline;margin-bottom:14px}
.sec small{font-size:16px;color:#b4c0d3;font-weight:400}
.img{background-size:cover;background-position:center;background-color:#1e293b}
.noimg{display:grid;place-items:center;font-size:60px}
.row{display:grid;gap:20px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;height:100%}
.card{position:relative;border-radius:22px;min-height:0;overflow:hidden;border:1px solid rgba(255,255,255,.12);box-shadow:0 14px 34px rgba(0,0,0,.4)}
.card .img{position:absolute;inset:0}
.card .shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,0) 22%,rgba(3,7,18,.82) 55%,rgba(3,7,18,.97) 80%)}
.card .rank{position:absolute;top:14px;left:14px;width:44px;height:44px;border-radius:14px;display:grid;place-items:center;
 font-weight:700;font-size:22px;background:rgba(3,7,18,.6);border:1px solid rgba(255,255,255,.2)}
.tag{display:inline-block;padding:5px 12px;border-radius:999px;font-size:15px;font-weight:700;letter-spacing:.5px}
.card .tag{position:absolute;top:18px;right:14px}
.card .info{position:absolute;left:18px;right:18px;bottom:16px}
.card .nm{font-size:25px;font-weight:700;line-height:1.1}
.card .sci{font-size:15px;color:#c3cede;font-style:italic;margin-top:3px}
.stats3{display:flex;gap:8px;margin-top:10px}
.stats3 div{flex:1;background:rgba(15,23,42,.85);border-radius:12px;padding:6px 9px;min-width:0}
.stats3 b{display:block;font-size:22px;white-space:nowrap}.stats3 span{font-size:13px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1px}
.panel{padding:20px 24px;overflow:hidden;min-height:0}
.bars{display:flex;align-items:flex-end;gap:6px;height:112px;padding-top:6px}
.bars div{flex:1;border-radius:7px 7px 3px 3px;background:linear-gradient(180deg,#93c5fd,#4f46e5);min-height:4px;position:relative}
.bars div.z{background:rgba(255,255,255,.08)}
.bars div.pk{background:linear-gradient(180deg,#ffffff,#60a5fa);box-shadow:0 0 20px rgba(96,165,250,.6)}
.axis{display:flex;justify-content:space-between;font-size:14px;color:#8b98ad;margin-top:8px}
.bars.stk{height:98px;padding-top:20px;gap:5px}
.bars.stk div.st{background:none;box-shadow:none;display:flex;flex-direction:column-reverse;gap:1px;border-radius:7px}
.bars.stk div.st i{display:block;min-height:2px;border-radius:2px}
.bars.stk div.st i:last-child{border-radius:6px 6px 2px 2px}
.bars.stk div.st em{position:absolute;top:-19px;left:50%;transform:translateX(-50%);font-size:13px;font-weight:700;font-style:normal;color:#cbd5f5}
.hleg{display:flex;gap:12px;font-size:13px;font-weight:400;letter-spacing:0;color:#b4c2e0;white-space:nowrap;overflow:hidden}
.hleg span{display:flex;align-items:center;gap:6px}
.hleg i{width:11px;height:11px;border-radius:3px;display:inline-block}
.week{display:flex;gap:12px;align-items:flex-end;height:118px}
.week .c{flex:1;text-align:center}
.week .b{border-radius:10px;background:linear-gradient(180deg,#818cf8,#2563eb);margin:0 auto;width:70%;min-height:6px}
.week .b.z{background:rgba(255,255,255,.08)}
.week .l{font-size:15px;color:#b4c0d3;margin-top:6px}.week .n{font-size:15px;color:#e2e8f0;margin-bottom:4px}
.rare{display:flex;gap:18px}
.rare .r{text-align:center;width:118px}
.rare .img{width:96px;height:96px;border-radius:50%;margin:0 auto;border:3px solid transparent;
 background-clip:padding-box;box-shadow:0 0 0 3px #60a5fa,0 10px 25px rgba(0,0,0,.4)}
.rare .n{font-size:15px;margin-top:10px;line-height:1.2}.rare .t{font-size:13px;color:#b4c0d3}
.feed .it{display:flex;align-items:center;gap:14px;padding:6px 0;border-bottom:1px solid rgba(255,255,255,.06)}
.feed .it:last-child{border-bottom:0}
.feed .img{width:46px;height:46px;border-radius:12px;flex:none}
.feed .n{font-size:19px;flex:1;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.feed .t{font-size:16px;color:#b4c0d3}
.donut{display:flex;align-items:center;gap:26px}
.legend div{display:flex;align-items:center;gap:10px;font-size:17px;margin:7px 0}
.legend i{width:14px;height:14px;border-radius:4px;display:inline-block}
.empty{display:grid;place-items:center;height:100%;color:#b4c0d3;font-size:22px;text-align:center}
.foot{font-size:14px;color:#8b98ad;display:flex;justify-content:space-between}
/* spotlight */
.sp-bg{position:absolute;inset:-60px;background-size:cover;background-position:center;filter:blur(40px) brightness(.3) saturate(1.2);z-index:0}
.sp-tint{position:absolute;inset:0;z-index:0;background:linear-gradient(90deg,rgba(7,11,23,.7),rgba(7,11,23,.92) 55%,rgba(7,11,23,.97))}
.sp{display:grid;grid-template-columns:840px 1fr;gap:56px;flex:1;min-height:0}
.hero{border-radius:34px;overflow:hidden;position:relative;box-shadow:0 30px 80px rgba(0,0,0,.6);border:1px solid rgba(255,255,255,.18)}
.hero .img{position:absolute;inset:0}
.hero .cap{position:absolute;left:0;right:0;bottom:0;padding:22px 28px;background:linear-gradient(180deg,transparent,rgba(0,0,0,.7));font-size:16px;color:#cbd5e1}
.live{display:inline-flex;align-items:center;gap:14px;padding:12px 24px;border-radius:999px;font-size:24px;font-weight:700;
 background:rgba(37,99,235,.2);border:1px solid rgba(96,165,250,.55);color:#dbeafe}
.live .dot{background:#60a5fa;box-shadow:0 0 0 8px rgba(96,165,250,.22),0 0 22px #60a5fa}
.big{font-size:96px;font-weight:700;letter-spacing:-2px;line-height:1.02;margin-top:26px;
 background:linear-gradient(90deg,#fff,#bfdbfe);-webkit-background-clip:text;background-clip:text;color:transparent}
.bsci{font-size:30px;font-style:italic;color:#c3cede;margin-top:10px}
.desc{font-size:27px;line-height:1.45;color:#dbe4f0;margin-top:26px;max-width:880px}
.conf{margin-top:30px}.conf .lab{font-size:18px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1.5px;display:flex;justify-content:space-between;width:640px}
.meter{height:16px;width:640px;border-radius:999px;background:rgba(255,255,255,.1);margin-top:10px;overflow:hidden}
.meter div{height:100%;border-radius:999px;background:linear-gradient(90deg,#60a5fa,#6366f1)}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:34px}
.tile{padding:18px 22px}.tile b{display:block;font-size:46px;font-weight:700}
.tile span{font-size:16px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1.2px}
.strip{display:grid;grid-template-columns:1fr 1fr 1.4fr 2fr;gap:18px;height:150px}
.strip .s{padding:18px 24px;display:flex;flex-direction:column;justify-content:center}
.strip .s b{font-size:40px}.strip .s span{font-size:15px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1.2px}
.mini{display:flex;align-items:flex-end;gap:4px;height:70px;margin-top:8px}
.mini div{flex:1;border-radius:4px;background:linear-gradient(180deg,#93c5fd,#4f46e5);min-height:3px}
.mini div.z{background:rgba(255,255,255,.08)}
.topb{display:flex;align-items:center;gap:16px}.topb .img{width:86px;height:86px;border-radius:18px;flex:none}
"""


def _tag(r):
    fg, bg = RARITY_COLORS.get(r, ("#e2e8f0", "#334155"))
    return f'<span class="tag" style="color:{fg};background:{bg}cc;border:1px solid {fg}66">{e(r.upper())}</span>'


def _header(st, subtitle):
    now = st["now"]
    return f"""<div class="h"><div class="brand"><div class="logo">{LOGO}</div><div>
 <div class="title">Birdwyn</div><div class="sub">{e(subtitle)}</div></div></div>
 <div class="right"><div class="pill"><span class="dot"></span>LISTENING LIVE</div>
 <div class="clock"><b>{e(fmt_time(now))}</b><span>{e(now.strftime('%A, %d %B'))}</span></div></div></div>"""


def _mosaic(st):
    uris = [u for u in (_photo(s)[0] for s in st["top_all"][:12]) if u]
    if not uris:
        return ""
    cells = "".join(f'<div style="background-image:url(\'{uris[i % len(uris)]}\')"></div>' for i in range(24))
    return f'<div class="mosaic">{cells}</div>'


def _bars(hourly):
    m = max(hourly) or 1
    pk = hourly.index(max(hourly)) if max(hourly) else -1
    out = ""
    for h, v in enumerate(hourly):
        cls = "z" if v == 0 else ("pk" if h == pk else "")
        out += f'<div class="{cls}" style="height:{max(3, v / m * 100):.0f}%"></div>'
    return out


HPAL = ["#60a5fa", "#f472b6", "#fbbf24", "#a78bfa", "#22d3ee", "#fb923c", "#f87171"]
HOTHER = "rgba(148,163,184,.5)"


def _stacked(st, legend_n=3):
    """Hourly bars split by species (same colours as the phone app); number on top = species that hour."""
    hourly, hs = st["hourly"], st.get("hourly_sp") or [{} for _ in st["hourly"]]
    tot = {}
    for c in hs:
        for k, n in c.items():
            tot[k] = tot.get(k, 0) + n
    ranked = sorted(tot, key=lambda k: -tot[k])
    col = {k: HPAL[i] for i, k in enumerate(ranked[:legend_n])}  # only the named ones get a colour
    m = max(hourly) or 1
    bars = ""
    for h, v in enumerate(hourly):
        if not v:
            bars += '<div class="z" style="height:3%"></div>'
            continue
        segs = sorted(hs[h].items(), key=lambda x: -x[1])
        bars += (f'<div class="st" style="height:{max(3, v / m * 100):.0f}%"><em>{len(segs)}</em>'
                 + "".join(f'<i style="flex:{n};background:{col.get(k, HOTHER)}"></i>' for k, n in segs) + "</div>")
    name = lambda k: (st["by_sci"].get(k) or {}).get("common", k)
    leg = "".join(f'<span><i style="background:{col[k]}"></i>{e(name(k))}</span>' for k in ranked[:legend_n])
    if len(ranked) > legend_n:
        leg += f'<span><i style="background:{HOTHER}"></i>+{len(ranked) - legend_n}</span>'
    return bars, leg


def _donut(mix):
    order = ["Common", "Frequent", "Occasional", "New", "Rare"]
    total = sum(mix.values())
    if not total:
        return '<div class="empty">No birds yet</div>'
    r, c, acc, segs, leg = 70, 2 * 3.14159 * 70, 0, "", ""
    for k in order:
        n = mix.get(k, 0)
        if not n:
            continue
        frac = n / total
        segs += (f'<circle r="{r}" cx="90" cy="90" fill="none" stroke="{RARITY_COLORS[k][0]}" stroke-width="26" '
                 f'stroke-dasharray="{frac * c:.1f} {c:.1f}" stroke-dashoffset="{-acc * c:.1f}" transform="rotate(-90 90 90)"/>')
        acc += frac
        leg += f'<div><i style="background:{RARITY_COLORS[k][0]}"></i>{k} <b style="margin-left:auto;padding-left:14px">{n}</b></div>'
    return (f'<div class="donut"><svg width="180" height="180"><circle r="{r}" cx="90" cy="90" fill="none" '
            f'stroke="rgba(255,255,255,.07)" stroke-width="26"/>{segs}<text x="90" y="88" text-anchor="middle" '
            f'fill="#fff" font-size="40" font-weight="700" font-family="Ubuntu">{total}</text><text x="90" y="114" '
            f'text-anchor="middle" fill="#b4c0d3" font-size="15" font-family="Ubuntu">SPECIES</text></svg>'
            f'<div class="legend">{leg}</div></div>')


def _kpi(lab, val, note, i):
    g = GRADS[i % len(GRADS)]
    return (f'<div class="kpi glass"><div class="glow" style="background:{g}"></div><div class="lab">{e(lab)}</div>'
            f'<div class="val" style="background-image:{g}">{e(val)}</div><div class="note">{e(note)}</div></div>')


def dashboard_html(st):
    k = st["kpi"]
    top = (st["top_today"] or st["top_all"])[:4]
    cards = ""
    for i, s in enumerate(top):
        uri, _ = _photo(s)
        cards += f"""<div class="card">{_img(uri)}<div class="shade"></div><div class="rank">{i + 1}</div>{_tag(s['rarity'])}
 <div class="info"><div class="nm">{e(s['common'])}</div><div class="sci">{e(s['sci'])}</div>
 <div class="stats3"><div><b>{s['today']}</b><span>today</span></div><div><b>{s['week']}</b><span>week</span></div>
 <div><b>{e(s['usual'])}</b><span>usual</span></div></div></div></div>"""
    if not cards:
        cards = '<div class="empty" style="grid-column:1/-1">Listening for the first bird…</div>'
    for _ in range(4 - len(top)) if top else []:
        cards += '<div class="card glass" style="display:grid;place-items:center;color:#475569;font-size:20px">waiting for more birds…</div>'

    wk = st["daily"]
    wm = max(d["visits"] for d in wk) or 1
    week = "".join(f'<div class="c"><div class="n">{d["visits"] or ""}</div><div class="b {"z" if not d["visits"] else ""}" '
                   f'style="height:{max(6, d["visits"] / wm * 70):.0f}px"></div><div class="l">{e(d["label"])}</div></div>' for d in wk)
    rare = "".join(f'<div class="r">{_img(_photo(s)[0])}<div class="n">{e(s["common"])}</div>'
                   f'<div class="t">{e(s["rarity"])} · {e(fmt_time(s["last"]))}</div></div>' for s in st["rare"][:5]) \
        or '<div class="empty">None yet</div>'
    feed = "".join(f'<div class="it">{_img(_photo(v)[0])}<div class="n">{e(v["common"])}</div>'
                   f'<div class="t">{e(fmt_time(v["t"]))} · {v["conf"]:.0%}</div></div>' for v in st["recent"][:4]) \
        or '<div class="empty">Nothing heard yet</div>'

    hb, hl = _stacked(st)
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}</style></head><body>
<div class="bg"></div>{_mosaic(st)}<div class="wrap">
{_header(st, "Live bird analytics from the balcony mic")}
<div class="kpis">
 {_kpi("Species today", k["species_today"], f"{k['calls_today']} calls analysed", 0)}
 {_kpi("Visits today", k["visits_today"], "a visit = 1+ min apart", 1)}
 {_kpi("This week", k["visits_week"], f"{k['species_week']} species", 2)}
 {_kpi("All-time species", k["species_all"], f"{k['new_week']} new this week", 3)}
 {_kpi("Peak hour", k["peak"], "busiest time " + ("today" if st["hourly_is_today"] else "overall"), 4)}
</div>
<div class="row" style="grid-template-columns:1.62fr 1fr;height:430px">
 <div class="glass panel" style="display:flex;flex-direction:column"><div class="sec">Top birds {"today" if st["top_today"] else "so far"}<small>photo · visits today · this week · usual time</small></div>
  <div class="cards" style="flex:1">{cards}</div></div>
 <div class="row" style="grid-template-rows:1fr 1fr;gap:20px">
  <div class="glass panel"><div class="sec" style="align-items:center;gap:16px"><span style="white-space:nowrap">Activity by hour</span><div class="hleg">{hl}</div></div>
   <div class="bars stk">{hb}</div><div class="axis"><span>12 AM</span><span>6 AM</span><span>12 PM</span><span>6 PM</span><span>11 PM</span></div></div>
  <div class="glass panel"><div class="sec">Last 7 days<small>visits per day</small></div><div class="week">{week}</div></div>
 </div>
</div>
<div class="row" style="grid-template-columns:1.25fr .9fr 1.1fr;flex:1;min-height:0">
 <div class="glass panel"><div class="sec">Rare &amp; new visitors<small>heard only once or twice</small></div><div class="rare">{rare}</div></div>
 <div class="glass panel"><div class="sec">Species mix<small>by how often they visit</small></div>{_donut(st["rarity_mix"])}</div>
 <div class="glass panel feed"><div class="sec">Recently heard<small>time · confidence</small></div>{feed}</div>
</div>
<div class="foot"><span>Identified by sound with BirdNET (Cornell Lab of Ornithology · TU Chemnitz). Photos &amp; descriptions: Wikipedia / Wikimedia Commons.</span><span>Camera mic is low-fidelity: high-pitched songbirds may be missed.</span></div>
</div></body></html>"""


FS_CSS = """
.fs{position:absolute;inset:0;overflow:hidden;background:#060a18}
.fs .back{position:absolute;inset:-80px;background-size:cover;background-position:center;filter:blur(46px) brightness(.42) saturate(1.25)}
.fs .photo{position:absolute;top:0;right:0;bottom:0;width:1500px;background-size:cover;background-position:center 28%;
 -webkit-mask-image:linear-gradient(90deg,transparent 0,#000 34%);mask-image:linear-gradient(90deg,transparent 0,#000 34%)}
.fs .shadeL{position:absolute;inset:0;background:linear-gradient(90deg,rgba(4,7,15,.96) 0,rgba(4,7,15,.86) 30%,rgba(4,7,15,.35) 58%,rgba(4,7,15,0) 75%)}
.fs .shadeB{position:absolute;left:0;right:0;bottom:0;height:420px;background:linear-gradient(180deg,transparent,rgba(4,7,15,.9))}
.fs .shadeT{position:absolute;left:0;right:0;top:0;height:200px;background:linear-gradient(180deg,rgba(4,7,15,.75),transparent)}
.fs .top{position:absolute;top:36px;left:48px;right:48px;display:flex;justify-content:space-between;align-items:center}
.fs .mini-brand{display:flex;align-items:center;gap:14px;font-size:26px;font-weight:700}
.fs .mini-brand .logo{width:56px;height:56px;font-size:26px}
.fs .content{position:absolute;left:84px;top:210px;width:900px}
.fs .big{font-size:128px;letter-spacing:-3px;margin-top:30px;line-height:.98}
.fs .bsci{font-size:34px}
.fs .desc{font-size:29px;max-width:860px;color:#e6edf7}
.fs .tiles{grid-template-columns:repeat(4,1fr);gap:16px;margin-top:38px;width:880px}
.fs .tile{background:rgba(9,14,34,.86);border:1px solid rgba(147,197,253,.18);border-radius:22px;padding:18px 22px}
.fs .tile b{font-size:50px}
.fs .bar{position:absolute;left:48px;right:48px;bottom:38px;display:flex;gap:16px;align-items:stretch}
.fs .chip{background:rgba(9,14,34,.86);border:1px solid rgba(147,197,253,.18);border-radius:20px;padding:14px 22px;
 display:flex;flex-direction:column;justify-content:center;min-width:190px}
.fs .chip b{font-size:32px}.fs .chip span{font-size:14px;color:#b4c0d3;text-transform:uppercase;letter-spacing:1.2px}
.fs .credit{position:absolute;right:52px;bottom:12px;font-size:14px;color:rgba(226,232,240,.7)}
.fs .back-note{margin-left:auto;display:flex;align-items:center;gap:10px;font-size:18px;color:#cbd5e1}
"""


def spotlight_html(st, sci, conf):
    s = st["by_sci"].get(sci)
    if not s:
        return dashboard_html(st)
    uri, desc = _photo(s)
    k = st["kpi"]
    first = s["first"].strftime("%d %b, ") + fmt_time(s["first"]) if s["first"] else "-"
    hm = max(st["hourly"]) or 1
    mini = "".join(f'<div class="{"z" if not v else ""}" style="height:{max(4, v / hm * 100):.0f}%"></div>' for v in st["hourly"])
    photo = (f'<div class="back" style="background-image:url(\'{uri}\')"></div>'
             f'<div class="photo" style="background-image:url(\'{uri}\')"></div>') if uri else '<div class="bg"></div>'
    now = st["now"]
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{CSS}{FS_CSS}</style></head><body>
<div class="fs">{photo}<div class="shadeL"></div><div class="shadeT"></div><div class="shadeB"></div>
<div class="top"><div class="mini-brand"><div class="logo">{LOGO}</div>Birdwyn</div>
 <div class="clock"><b style="font-size:38px">{e(fmt_time(now))}</b><span>{e(now.strftime('%A, %d %B'))}</span></div></div>
<div class="content">
 <div><span class="live"><span class="dot"></span>LIVE · HEARD JUST NOW</span><span style="margin-left:14px">{_tag(s['rarity'])}</span></div>
 <div class="big">{e(s['common'])}</div>
 <div class="bsci">{e(s['sci'])}</div>
 <div class="desc">{e(desc or 'A bird identified by its call.')}</div>
 <div class="conf"><div class="lab"><span>Match confidence</span><b style="color:#e2e8f0">{conf:.0%}</b></div>
  <div class="meter"><div style="width:{conf * 100:.0f}%"></div></div></div>
 <div class="tiles">
  <div class="tile"><b>{s['today']}</b><span>visits today</span></div>
  <div class="tile"><b>{s['week']}</b><span>this week</span></div>
  <div class="tile"><b>{s['total']}</b><span>all time</span></div>
  <div class="tile"><b>{e(s['usual'])}</b><span>usual time</span></div>
 </div>
 <div style="margin-top:18px;font-size:20px;color:#cbd5e1">First heard here {e(first)} · heard on {s['n_days']} day{'s' if s['n_days'] != 1 else ''}</div>
</div>
<div class="bar">
 <div class="chip"><b>{k['species_today']}</b><span>species today</span></div>
 <div class="chip"><b>{k['visits_today']}</b><span>visits today</span></div>
 <div class="chip" style="min-width:420px"><span>activity by hour · peak {e(k['peak'])}</span><div class="mini" style="height:46px">{mini}</div></div>
 <div class="back-note">↩ back to the dashboard shortly</div>
</div>
<div class="credit">Reference photo of the species · Wikimedia Commons</div>
</div></body></html>"""


def _shot(page_html, name):
    """Screenshot HTML at 1920x1080 with headless Chrome; returns a BGR image."""
    import cv2
    os.makedirs(OUT, exist_ok=True)
    src = os.path.join(OUT, name + ".html")
    png = os.path.join(OUT, name + ".png")
    open(src, "w", encoding="utf-8").write(page_html)
    if os.path.exists(png):
        os.remove(png)  # never reuse an old screenshot if Chrome fails
    import signal, tempfile
    os.makedirs(PROFILE, exist_ok=True)
    prof = tempfile.mkdtemp(prefix="render-", dir=PROFILE)  # fresh profile: no lock left by a stuck run
    p = subprocess.Popen([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                          "--no-default-browser-check", "--disable-extensions", "--mute-audio",
                          f"--user-data-dir={prof}", "--force-device-scale-factor=1",
                          "--window-size=1920,1080", "--virtual-time-budget=4000",
                          f"--screenshot={png}", Path(src).as_uri()],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    try:
        p.wait(timeout=45)
    except subprocess.TimeoutExpired:
        pass
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)  # take down every Chrome helper process too
        except ProcessLookupError:
            pass
        shutil.rmtree(prof, ignore_errors=True)
    img = cv2.imread(png)
    if img is None:
        raise RuntimeError("Chrome did not produce a screenshot")
    return img


def _fresh(name, ext):
    for f in os.listdir(OUT):
        if f.startswith(name + "-") and f.endswith(ext):
            os.remove(os.path.join(OUT, f))
    return os.path.join(OUT, f"{name}-{int(time.time() * 1000)}{ext}")


def render(page_html, name):
    """Render HTML to a 1920x1080 JPEG; returns the JPEG path."""
    import cv2
    img = _shot(page_html, name)
    jpg = _fresh(name, ".jpg")
    cv2.imwrite(jpg, img, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return jpg


# "Off" state of the pulse: live dots fade out and their pills dim slightly.
PULSE_OFF = ".dot{opacity:.1!important;box-shadow:none!important}.pill,.live{opacity:.72}"
FPS, CYCLE_S = 15, 1.6


def render_live(page_html, name, seconds):
    """Render a looping MP4 (about `seconds` long) in which the LIVE dots pulse.
    The TV's cast player can't animate a still image, so the screen is sent as
    a video instead. Falls back to a still JPEG if anything goes wrong."""
    import cv2
    import numpy as np
    try:
        on = _shot(page_html, name).astype(np.float32)
        off = _shot(page_html.replace("</style>", PULSE_OFF + "</style>", 1), name + "-off").astype(np.float32)
        ff = shutil.which("ffmpeg") or os.path.expanduser("~/.local/bin/ffmpeg")
        n = int(FPS * CYCLE_S)
        cycle = os.path.join(OUT, name + "_cycle.mp4")
        enc = subprocess.Popen([ff, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                                "-s", "1920x1080", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                                "-tune", "stillimage", "-crf", "20", "-pix_fmt", "yuv420p", "-g", str(n),
                                "-keyint_min", str(n), "-sc_threshold", "0", "-movflags", "+faststart", cycle],
                               stdin=subprocess.PIPE)
        for i in range(n):
            a = 0.5 + 0.5 * np.cos(2 * np.pi * i / n)  # 1 -> 0 -> 1: a smooth breathing pulse
            enc.stdin.write((on * a + off * (1 - a)).clip(0, 255).astype(np.uint8).tobytes())
        enc.stdin.close()
        if enc.wait(timeout=60) != 0:
            raise RuntimeError("ffmpeg failed to encode the pulse")
        mp4 = _fresh(name, ".mp4")
        loops = max(1, int(seconds / CYCLE_S))
        subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", "-stream_loop", str(loops - 1), "-i", cycle,
                        "-c", "copy", "-movflags", "+faststart", mp4], check=True, timeout=60)
        jpg = os.path.join(OUT, name + "_still.jpg")  # still copy, e.g. for previews
        cv2.imwrite(jpg, on.astype(np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 92])
        return mp4
    except Exception as ex:
        print(f"[render] pulse video failed ({ex}); using a still image")
        return render(page_html, name)


LAPTOP_PAGE = os.path.join(HERE, "data_birds", "serve", "index.html")
LAPTOP_EXTRA = ('<meta http-equiv="refresh" content="60">'
                '<style>html{background:#060a18;overflow:hidden}</style>'
                '<script>addEventListener("DOMContentLoaded",()=>{const f=()=>document.body.style.zoom='
                'Math.min(innerWidth/1920,innerHeight/1080);f();addEventListener("resize",f)})</script>')


def save_laptop_page(page_html):
    """The same dashboard as the TV, as a page for a browser on the laptop; it reloads every minute."""
    try:
        os.makedirs(os.path.dirname(LAPTOP_PAGE), exist_ok=True)
        tmp = LAPTOP_PAGE + ".tmp"
        open(tmp, "w", encoding="utf-8").write(page_html.replace("</head>", LAPTOP_EXTRA + "</head>", 1))
        os.replace(tmp, LAPTOP_PAGE)
    except OSError:
        pass


def dashboard(st, live=True):
    h = dashboard_html(st)
    save_laptop_page(h)
    return render_live(h, "dashboard", 180) if live else render(h, "dashboard")


def spotlight(st, sci, conf, live=True):
    h = spotlight_html(st, sci, conf)
    return render_live(h, "spotlight", 20) if live else render(h, "spotlight")
