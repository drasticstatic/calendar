#!/usr/bin/env python3
"""Every home's calendar in one view: read each home's published feeds/events.json, write one static page.

  python3 -I tools/combine.py build [--out dist] [--offline] [--today YYYY-MM-DD]
  python3 -I tools/combine.py refresh      read every home's feed now and keep it as feeds/<slug>/events.json

When: at BUILD time, never in the page. publish.yml builds on every push, every morning, and by hand, so the page
asks no other address for anything. If a home's feed cannot be read, the build uses the last copy kept in this
repository (feeds/<slug>/events.json, tracked: `refresh` updates it) and the home's card says "as of" that copy's
day; with no copy at all, the card says the calendar could not be read today, and the rest of the page builds.
Standard library only; the page, its stylesheet and its script are the calendar template's own.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import sys
import tomllib
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import calgen  # noqa: E402
import page  # noqa: E402

ESC = page.ESC
MARK = '<span class="cal-mark" aria-hidden="true"></span>'  # drawn by theme/homes.css; the home's name is always beside it in words
UTC = dt.timezone.utc


def homes() -> list[dict]:
    with open(os.path.join(ROOT, "homes.toml"), "rb") as fh:
        hs = tomllib.load(fh).get("home", [])
    for h in hs:
        if not (re.fullmatch(r"[a-z0-9-]+", h.get("slug", "")) and h.get("name") and str(h.get("calendar", "")).startswith("https://")):
            raise SystemExit("homes.toml: each [[home]] needs a slug, a name and an https:// calendar address")
        if not h["calendar"].endswith("/"):
            h["calendar"] += "/"
        also = h.get("also_when_titled", [])
        if not (isinstance(also, list) and all(isinstance(w, str) and w.strip() for w in also)):
            raise SystemExit("homes.toml: also_when_titled is a list of words, e.g. [\"Psanctuary\"]")
        look = h.get("look")
        if look is not None:
            if not all(re.fullmatch(r"#[0-9a-f]{6}", str(look.get(side, {}).get(k, ""))) for side in ("light", "dark")
                       for k in ("ground", "ink", "mark")):
                raise SystemExit(f"homes.toml: {h['slug']}'s look needs ground, ink and mark, as #rrggbb, in light and in dark")
            if not os.path.isfile(os.path.join(ROOT, "theme", "marks", h["slug"] + ".svg")):
                raise SystemExit(f"homes.toml: {h['slug']} has a look but no theme/marks/{h['slug']}.svg")
    return hs


def label(h: dict) -> str:
    """The home's name as this page says it: a home its person did not ask for is always called unofficial."""
    return h["name"] + (" (unofficial)" if h.get("unofficial") else "")


def looks_css(hs: list[dict]) -> str:
    """theme/homes.css: each home's stub, from homes.toml. theme/theme.css says where the four names are used."""
    dressed = [h for h in hs if h.get("look")]

    def tones(side: str, root: str) -> str:
        return "".join(f'{root}[data-home="{h["slug"]}"] {{ --home-ground: {h["look"][side]["ground"]}; '
                       f'--home-ink: {h["look"][side]["ink"]}; --home-mark: {h["look"][side]["mark"]}; }}\n' for h in dressed)

    def mark(h: dict) -> str:
        url = f'url("marks/{h["slug"]}.svg") center / contain no-repeat'
        where = f'[data-home="{h["slug"]}"] .cal-mark, .cal-chip[data-home="{h["slug"]}"]::after'
        if h["look"].get("as_drawn"):
            return f'{where} {{ background: {url}; border: 0; }}\n'
        return (f'{where} {{ background: var(--home-mark); border: 0; border-radius: 0; '
                f'-webkit-mask: {url}; mask: {url}; }}\n')
    return ("/* Written by tools/combine.py from homes.toml: change it there. */\n" + tones("dark", "")
            + tones("light", ':root[data-theme="light"] ')
            + "@media (prefers-color-scheme: light) {\n" + tones("light", ":root:not([data-theme]) ") + "}\n"
            + "".join(mark(h) for h in dressed))


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "drasticstatic-calendar/1.0 (combines homes' public feeds)"})
    with urllib.request.urlopen(req, timeout=25) as r:
        doc = json.loads(r.read().decode("utf-8"))
    if not str(doc.get("version", "")).startswith("1.") or not isinstance(doc.get("events"), list):
        raise ValueError("not a calendar feed of version 1")
    return doc


def snapshot_path(slug: str) -> str:
    return os.path.join(ROOT, "feeds", slug, "events.json")


def refuse_private(h: dict, doc: dict | None) -> None:
    """A home's public feed never holds a private lane's event; if one does, nothing is built or kept."""
    def marked(d: dict) -> bool:  # any one of the lane's marks is enough: its uid, its words as fields, its lane
        return (str(d.get("uid", "")).startswith(calgen.PRIVATE_UID) or str(d.get("lane", "")).lower() == "private"
                or any(d.get(k) for k in calgen.PRIVATE_SCHEMA))
    doc = doc or {}
    if marked(doc) or any(marked(e) for e in doc.get("events", [])):
        raise SystemExit(f"{h['name']}: its feed holds a private lane's event. Nothing was written. Tell the home's keeper "
                         "(PRIVATE-LANE.md in calendar-template, \"If something slipped\")")


def read_home(h: dict, offline: bool) -> tuple[dict | None, str]:
    """(feed, state): state is "live", "as of <day>" or "unreachable"."""
    if not offline:
        try:
            return fetch(h["calendar"] + "feeds/events.json"), "live"
        except Exception:
            pass
    try:
        with open(snapshot_path(h["slug"]), encoding="utf-8") as fh:
            doc = json.load(fh)
        return doc, "as of " + str(doc.get("generated", ""))[:10]
    except (OSError, ValueError):
        return None, "unreachable"


def google_link(e: dict) -> str:
    if e["all_day"]:
        s = dt.date.fromisoformat(e["start"][:10])
        en = dt.date.fromisoformat(e["end"][:10]) + dt.timedelta(days=1)
        dates = f"{s:%Y%m%d}/{en:%Y%m%d}"
    else:
        dates = e["start"].replace("-", "").replace(":", "")[:15] + "/" + e["end"].replace("-", "").replace(":", "")[:15]
    q = {"action": "TEMPLATE", "text": e["title"], "dates": dates, "details": f"{e['summary']}\n\n{e['url']}",
         "location": e["where"]}
    if not e["all_day"]:
        q["ctz"] = e["timezone"]
    if e.get("repeat"):
        q["recur"] = "RRULE:" + e["repeat"]
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode(q)


def build(out: str, offline: bool, today: dt.date | None) -> int:
    cfg = calgen.load_config(ROOT)
    cfg["_root"] = ROOT
    calgen.private_traces(ROOT, cfg)  # no file here, a kept copy included, bears a private lane's mark
    words = page.words_of(cfg)
    now = dt.datetime.now(UTC).replace(microsecond=0)
    if today:
        now = dt.datetime.combine(today, dt.time(12)).replace(tzinfo=UTC)
    events, occ, cards, states = [], [], [], []
    hs = homes()
    for h in hs:
        doc, state = read_home(h, offline)
        refuse_private(h, doc)
        states.append({"slug": h["slug"], "name": label(h), "calendar": h["calendar"], "state": state})
        n = 0
        for e in (doc or {}).get("events", []):
            if e.get("status") == "cancelled":
                continue
            uid = f"{h['slug']}--{e['uid']}"
            events.append({"uid": uid, "title": e["title"], "tz": e["timezone"], "allDay": e["all_day"],
                           "where": words["online"] if e.get("online") else e["where"], "summary": e["summary"],
                           "tags": [h["slug"]], "status": e["status"], "ticket": e.get("ticketing_url"),
                           "google": google_link(e), "url": e["url"], "ics": e["ics"], "home": label(h), "slug": h["slug"]})
            for o in e.get("next", []):
                s = dt.datetime.strptime(o["start"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                en = dt.datetime.strptime(o["end"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                item = {"u": uid, "s": int(s.timestamp() * 1000), "e": int(en.timestamp() * 1000)}
                if e["all_day"]:
                    item["d"] = s.astimezone(ZoneInfo(e["timezone"])).date().isoformat()
                occ.append(item)
                n += 1
        state_line = {"live": "Read today.", "unreachable": "Could not be read today; open its own calendar."}.get(
            state, f"Could not be read today; shown {state} (the last copy kept here).")
        if doc is not None and not n:
            state_line += " No gathering is listed yet."
        cards.append(f'<li><a class="cal-neighbour" data-home="{ESC(h["slug"])}" href="{ESC(h["calendar"])}">{MARK}<strong>{ESC(label(h))}</strong>'
                     f'<span>{ESC(h.get("note", ""))}</span><span class="cal-home-state">{ESC(state_line)}</span></a></li>')
    occ.sort(key=lambda o: (o["s"], o["u"]))
    # A home's tab may also show the gatherings other homes list for it (homes.toml: also_when_titled): the gathering
    # stays the listing home's, marked with that home's name, and is only filed under both tabs.
    for h in hs:
        titled = [w.lower() for w in h.get("also_when_titled", [])]
        for e in events:
            if titled and not e["uid"].startswith(h["slug"] + "--") and h["slug"] not in e["tags"] \
                    and any(w in e["title"].lower() for w in titled):
                e["tags"].append(h["slug"])
    by = {e["uid"]: e for e in events}

    # The list without JavaScript: the next two weeks, by day in New York time, each marked with its home.
    tz0 = ZoneInfo(cfg["default_timezone"])
    horizon = (now + dt.timedelta(days=14)).timestamp() * 1000
    groups: dict = {}
    for o in occ:
        if o["e"] >= now.timestamp() * 1000 and o["s"] < horizon:
            day = dt.datetime.fromtimestamp(o["s"] / 1000, UTC).astimezone(tz0).date()
            groups.setdefault(day, []).append(o)
    blocks = []
    for day in sorted(groups):
        items = []
        for o in groups[day]:
            e = by[o["u"]]
            s = dt.datetime.fromtimestamp(o["s"] / 1000, UTC).astimezone(ZoneInfo(e["tz"]))
            en = dt.datetime.fromtimestamp(o["e"] / 1000, UTC).astimezone(ZoneInfo(e["tz"]))
            when = (f'<span class="cal-time">{ESC(words["all_day"])}</span>' if e["allDay"] else
                    f'<time class="cal-time" datetime="{s.astimezone(UTC):%Y-%m-%dT%H:%M:%SZ}" data-ms="{o["s"]}" data-end="{o["e"]}" '
                    f'data-tz="{ESC(e["tz"])}">{s:%H:%M}–{en:%H:%M}</time><span class="cal-own">{ESC(calgen.city(e["tz"]))}</span>')
            items.append(f'<li class="cal-item" data-home="{ESC(e["slug"])}"><div class="cal-when">{MARK}{when}</div><div class="cal-what">'
                         f'<h4 class="cal-title"><a href="{ESC(e["url"])}">{ESC(e["title"])}</a></h4>'
                         f'<p class="cal-where">{ESC(e["home"])} · {ESC(e["where"])}</p><p class="cal-sum">{ESC(e["summary"])}</p>'
                         f'<p class="cal-acts"><a href="{ESC(e["google"])}" rel="noopener">{ESC(words["google"])}</a> '
                         f'<a href="{ESC(e["ics"])}">{ESC(words["add"])}</a></p></div></li>')
        blocks.append(f'<h3 class="cal-day">{page.DAYS[day.weekday()]} {day.day} {day:%B}</h3><ul class="cal-items">{"".join(items)}</ul>')
    list_html = "".join(blocks) or f'<p class="cal-empty">{ESC(words["nothing"])}</p>'
    chips = "".join(f'<button type="button" class="cal-chip" aria-pressed="false" data-home="{ESC(h["slug"])}" data-tag="{ESC(h["slug"])}">{ESC(h["name"])}</button>'
                    for h in states)
    data = {"homes": True, "events": events, "occ": occ, "prefix": cfg["storage_prefix"], "zone": cfg["default_timezone"],
            "words": {k: words[k] for k in ("online", "all_day", "add", "google", "tickets", "nothing", "show_more")},
            "built": int(now.timestamp() * 1000)}
    data_json = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    header = page.read_theme(ROOT, "header.html")
    doc = page.head(cfg, cfg["name"], cfg["description"], "", cfg["base_url"], page.read_theme(ROOT, "head.html")) + f"""<body class="cal-body">
<a class="cal-skip" href="#main">Skip to the calendar</a>
{page.fill(header, {'base': ''})}
<main id="main" class="cal">
<section class="cal-intro">
<p class="cal-kicker">drasticstatic</p>
<h1>{ESC(cfg['name'])}</h1>
<p class="cal-lead">{ESC(cfg['description'])}</p>
<p class="cal-join">{ESC(cfg['join_note'])} To follow one home in Google Calendar or any other app, open its calendar below and choose "Add this calendar to yours".</p>
</section>
<section class="cal-board" aria-labelledby="board-h">
<div class="cal-toolbar">
<h2 id="board-h">What's on across the homes</h2>
<div class="cal-views" role="group" aria-label="View" hidden>
<button type="button" class="cal-chip" aria-pressed="true" data-view="list">{ESC(words['upcoming'])}</button>
<button type="button" class="cal-chip" aria-pressed="false" data-view="month">{ESC(words['month'])}</button>
</div>
</div>
{page.find_block(words)}
<div class="cal-tags" role="group" aria-label="Show only" hidden>
<button type="button" class="cal-chip" aria-pressed="true" data-tag="">{ESC(words['all'])}</button>{chips}
</div>
<p class="cal-zone" id="cal-zone">Times are in each gathering's own zone; with JavaScript on, they are shown in yours.</p>
<p class="cal-status" id="cal-status" role="status" aria-live="polite"></p>
<div id="cal-list" class="cal-list">{list_html}</div>
<div id="cal-month" class="cal-month" hidden></div>
<p class="cal-more-wrap"><button type="button" class="cal-btn" id="cal-more" hidden>{ESC(words['show_more'])}</button></p>
</section>
<section class="cal-neighbours" aria-labelledby="homes-h">
<h2 id="homes-h">Each home's own calendar</h2>
<ul class="cal-neighbour-list">{''.join(cards)}</ul>
<p class="cal-note">More homes join as their calendars open. Each home keeps its own; this page only gathers them.</p>
</section>
</main>
<footer class="cal-foot"><div class="cal-foot-in">
{page.remembers_block(cfg, words)}
<ul class="cal-links">{''.join(f'<li><a href="{ESC(l["href"])}">{ESC(l["label"])}</a></li>' for l in cfg['links'])}</ul>
<p class="cal-built">Built {now:%-d %B %Y} from each home's published feed. Nothing on this page is fetched from elsewhere.</p>
</div></footer>
<script type="application/json" id="cal-data">{data_json}</script>
<script src="calendar.js" defer></script>
</body>
</html>
"""
    calgen.write(os.path.join(out, "index.html"), doc)
    calgen.write(os.path.join(out, ".nojekyll"), "")
    calgen.write(os.path.join(out, "feeds", "homes.json"), json.dumps(
        {"version": "1.0", "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "homes": states}, indent=2) + "\n")
    for f in ("calendar.css", "calendar.js"):
        shutil.copyfile(os.path.join(ROOT, "tools", "web", f), os.path.join(out, f))
    os.makedirs(os.path.join(out, "theme"), exist_ok=True)
    for f in os.listdir(os.path.join(ROOT, "theme")):
        if f.endswith(".css"):
            shutil.copyfile(os.path.join(ROOT, "theme", f), os.path.join(out, "theme", f))
    calgen.write(os.path.join(out, "theme", "homes.css"), looks_css(hs))
    os.makedirs(os.path.join(out, "theme", "marks"), exist_ok=True)
    for h in hs:
        if h.get("look"):
            shutil.copyfile(os.path.join(ROOT, "theme", "marks", h["slug"] + ".svg"), os.path.join(out, "theme", "marks", h["slug"] + ".svg"))
    print(f"built {len(events)} events from {len(states)} homes ({', '.join(s['name'] + ': ' + s['state'] for s in states)}), "
          f"{len(occ)} dates, into {os.path.relpath(out, ROOT)}/")
    return 0


def refresh() -> int:
    for h in homes():
        try:
            doc = fetch(h["calendar"] + "feeds/events.json")
        except Exception as e:
            print(f"{h['name']}: could not be read ({e.__class__.__name__}); the kept copy stays")
            continue
        refuse_private(h, doc)
        # Keep only what this page shows: no event's longer text, so a name in a home's own words stays with the home.
        keep = ("uid", "title", "summary", "start", "end", "all_day", "timezone", "repeat", "where", "online", "status",
                "url", "ics", "ticketing_url", "next")
        doc = {"version": doc["version"], "generated": doc.get("generated"), "calendar": doc.get("calendar"),
               "events": [{k: e.get(k) for k in keep} for e in doc["events"]]}
        calgen.write(snapshot_path(h["slug"]), json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
        print(f"{h['name']}: {len(doc['events'])} events kept in feeds/{h['slug']}/events.json")
    return 0


def main(argv) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--out", default="dist")
    b.add_argument("--offline", action="store_true")
    b.add_argument("--today", type=dt.date.fromisoformat)
    sub.add_parser("refresh")
    a = ap.parse_args(argv)
    if a.cmd == "refresh":
        return refresh()
    return build(os.path.join(ROOT, a.out), a.offline, a.today)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
