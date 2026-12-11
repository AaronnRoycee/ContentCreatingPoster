"""Check the YouTube RSS feed for new uploads and write share drafts for the page."""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
STATE = ROOT / "data" / "state.json"
DRAFTS = ROOT / "site" / "drafts.json"
CATALOG = ROOT / "site" / "catalog.json"
INDEX = ROOT / "site" / "index.html"

NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
UA = {"User-Agent": "Mozilla/5.0 (compatible; ContentCreatingPoster/1.0)", "Accept-Language": "en-US,en"}
X_LIMIT, X_URL_WEIGHT = 280, 23


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(url, follow=True, retries=3):
    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    for attempt in range(retries):
        try:
            with opener.open(urllib.request.Request(url, headers=UA), timeout=20) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if 300 <= e.code < 400 or e.code == 404:
                return e.code, ""
            err = e
        except (urllib.error.URLError, TimeoutError) as e:
            err = e
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {err}")


def load_json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def parse_feed(xml_text):
    root = ET.fromstring(xml_text)
    return [
        {
            "id": e.findtext("yt:videoId", namespaces=NS),
            "title": e.findtext("a:title", namespaces=NS).strip(),
            "published": e.findtext("a:published", namespaces=NS),
        }
        for e in root.findall("a:entry", NS)
    ]


def is_short(video):
    status, _ = fetch(f"https://www.youtube.com/shorts/{video['id']}", follow=False)
    if status == 200:
        return True
    if 300 <= status < 400:
        return False
    return "#shorts" in video["title"].lower()


def is_public_now(video_id):
    _, html = fetch(f"https://www.youtube.com/watch?v={video_id}")
    return '"isUpcoming":true' not in html and '"status":"LIVE_STREAM_OFFLINE"' not in html


def x_weight(text):
    return sum(1 if ord(c) <= 0x10FF else 2 for c in text)


def strip_hashtags(title):
    return re.sub(r"\s+", " ", re.sub(r"#[\w-]+", "", title)).strip()


def detect_game(title, cfg):
    lower = title.lower()
    return next((g for g in cfg.get("games", []) if any(m in lower for m in g["match"])), None)


def extract_topic(title):
    m = re.match(r"\s*Mini\s+(.+)", title, re.IGNORECASE)
    if not m:
        return None
    rest = m.group(1)
    stop = re.search(r"\s{2,}|[^\w\s.'&-]| - ", rest)
    name = " ".join((rest[: stop.start()] if stop else rest).split()[:3]).strip(" .-'&")
    return name or None


def ensure_topic(title, cfg, state):
    if detect_game(title, cfg):
        return
    name = extract_topic(title)
    if not name:
        return
    compact = re.sub(r"[^\w]", "", name)
    hashtag = next((h for h in re.findall(r"#[\w-]+", title) if h[1:].lower() == compact.lower()), f"#{compact}")
    topic = {"name": name, "match": [name.lower()], "hashtag": hashtag, "search": f'"{name}"', "reply_min_faves": 100, "auto": True}
    state.setdefault("topics", []).append(topic)
    cfg["games"].append(topic)
    print(f"New topic detected: {name} ({hashtag})")


def x_hashtags(title, game, cfg):
    skip = {h.lower() for h in cfg["x"].get("fallback_skip_hashtags", [])}
    main = game["hashtag"] if game else next((h for h in re.findall(r"#[\w-]+", title) if h.lower() not in skip), None)
    tags = []
    for tag in ([main] if main else []) + cfg["x"].get("always_hashtags", []):
        if tag.lower() not in {t.lower() for t in tags}:
            tags.append(tag)
    return " ".join(tags)


def fit_x(template, title, hashtags, link, reserve=0):
    fixed = template.replace("{title}", "").replace("{link}", "").replace("{hashtags}", hashtags)
    budget = X_LIMIT - X_URL_WEIGHT - x_weight(fixed) - reserve
    if x_weight(title) > budget:
        while title and x_weight(title + "…") > budget:
            title = title[:-1]
        title = title.rstrip() + "…"
    return template.format(title=title, hashtags=hashtags, link=link)


def intent_url(text):
    return "https://x.com/intent/post?" + urllib.parse.urlencode({"text": text}, quote_via=urllib.parse.quote)


def build_drafts(video, kind, cfg):
    link = f"https://youtube.com/shorts/{video['id']}" if kind == "short" else f"https://youtu.be/{video['id']}"
    game = detect_game(video["title"], cfg)
    template = cfg["x"]["templates"][kind]
    hashtags = x_hashtags(video["title"], game, cfg)
    clean = strip_hashtags(video["title"])
    mention = game.get("x_handle") if game else None
    x_text = fit_x(template, clean, hashtags, link, reserve=x_weight(f" @{mention}") if mention else 0)
    x = {"text": x_text, "intent_url": intent_url(x_text), "mention": mention}
    tag = lambda text: text.replace(f" {hashtags}\n", f" {hashtags} @{mention}\n", 1) if hashtags else text.replace("\n", f" @{mention}\n", 1)
    if mention:
        tagged = tag(x_text)
        x.update({"text_tagged": tagged, "intent_url_tagged": intent_url(tagged)})
    video_template = cfg["x"].get("video_templates", {}).get(kind)
    if video_template:
        x["video_text"] = fit_x(video_template, clean, hashtags, "", reserve=x_weight(f" @{mention}") if mention else 0)
        if mention:
            x["video_text_tagged"] = tag(x["video_text"])
    reddit = []
    for dest in cfg["reddit"]:
        title = strip_hashtags(video["title"]) if dest.get("strip_hashtags") else video["title"]
        reddit_title = dest["templates"][kind].format(title=title)[:300]
        if dest.get("profile"):
            path, button, hint = f"User/{dest['profile']}/submit/", "Post to profile", "Opens in Safari (log in to Reddit there once)."
        elif dest.get("subreddit"):
            path, button, hint = f"r/{dest['subreddit']}/submit/", f"Post to r/{dest['subreddit']}", ""
        else:
            path, button, hint = "submit/", "Choose subreddit", ""
        query = urllib.parse.urlencode({"type": "LINK", "url": link, "title": reddit_title}, quote_via=urllib.parse.quote)
        reddit.append({
            "name": dest["name"],
            "title": reddit_title,
            "url": link,
            "submit_url": f"https://www.reddit.com/{path}?{query}",
            "button": button,
            "hint": hint,
        })
    return {
        "id": video["id"],
        "kind": kind,
        "title": video["title"],
        "game": game["name"] if game else None,
        "published": video["published"],
        "link": link,
        "thumbnail": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
        "x": x,
        "reddit": reddit,
    }


def x_search_url(query):
    return "https://x.com/search?" + urllib.parse.urlencode({"q": query, "src": "typed_query", "f": "live"}, quote_via=urllib.parse.quote)


def build_reply(cfg, drafts, feed, kinds, catalog):
    games = []
    for g in cfg.get("games", []):
        videos = [
            {"id": d["id"], "title": strip_hashtags(d["title"]), "link": d["link"], "kind": d["kind"], "published": d["published"]}
            for d in drafts if d.get("game") == g["name"]
        ]
        known = {v["id"] for v in videos}
        videos += [
            {"id": v["id"], "title": strip_hashtags(v["title"]), "link": f"https://youtu.be/{v['id']}", "kind": kinds.get(v["id"]), "published": v["published"]}
            for v in feed if v["id"] not in known and detect_game(v["title"], cfg) is g
        ]
        known = {v["id"] for v in videos}
        videos += [
            {"id": v["id"], "title": strip_hashtags(v["title"]), "link": v["link"], "kind": v["kind"], "published": v["published"]}
            for v in catalog if v["id"] not in known and detect_game(v["title"], cfg) is g
        ]
        videos.sort(key=lambda v: v["published"], reverse=True)
        searches = [{"label": f"Popular {g['name']} posts", "url": x_search_url(f"{g['search']} min_faves:{g['reply_min_faves']} -filter:replies lang:en")}]
        if g.get("x_handle"):
            searches.insert(0, {"label": f"Latest from @{g['x_handle']}", "url": x_search_url(f"from:{g['x_handle']} -filter:replies")})
        games.append({"name": g["name"], "searches": searches, "videos": videos, "latest": videos[0] if videos else None})
    return {"games": games, "templates": cfg["reply_templates"], "daily_goal": cfg.get("reply_daily_goal", 10)}


def yt_api(endpoint, params, key):
    url = f"https://www.googleapis.com/youtube/v3/{endpoint}?" + urllib.parse.urlencode({**params, "key": key})
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def iso_seconds(value):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", value or "")
    if not m:
        return 0
    d, h, mi, sec = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + sec


def catalog_kind(video_id, title, duration, known):
    if known:
        return known
    if duration > 180:
        return "video"
    try:
        return "short" if is_short({"id": video_id, "title": title}) else "video"
    except RuntimeError:
        return "short" if duration <= 60 else "video"


def update_catalog(cfg, key):
    old = load_json(CATALOG, {"videos": []})
    age = datetime.now(timezone.utc) - datetime.fromisoformat(old["updated_at"]) if old.get("updated_at") else None
    if age is not None and age < timedelta(hours=cfg.get("catalog_refresh_hours", 6)):
        return old
    try:
        ids, token = [], None
        while True:
            params = {"part": "contentDetails", "playlistId": "UU" + cfg["youtube_channel_id"][2:], "maxResults": 50}
            page = yt_api("playlistItems", {**params, **({"pageToken": token} if token else {})}, key)
            ids += [i["contentDetails"]["videoId"] for i in page.get("items", [])]
            token = page.get("nextPageToken")
            if not token:
                break
        known = {v["id"]: v["kind"] for v in old.get("videos", [])}
        videos = []
        for i in range(0, len(ids), 50):
            batch = yt_api("videos", {"part": "snippet,contentDetails,statistics,status", "id": ",".join(ids[i:i + 50])}, key)
            for item in batch.get("items", []):
                sn = item["snippet"]
                if item["status"].get("privacyStatus") != "public" or sn.get("liveBroadcastContent") == "upcoming":
                    continue
                duration = iso_seconds(item["contentDetails"].get("duration"))
                video = {"id": item["id"], "title": sn["title"], "published": sn["publishedAt"].replace("Z", "+00:00")}
                entry = build_drafts(video, catalog_kind(item["id"], sn["title"], duration, known.get(item["id"])), cfg)
                entry.update({"views": int(item["statistics"].get("viewCount", 0)), "duration": duration, "topic": entry["game"] or extract_topic(sn["title"])})
                videos.append(entry)
    except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
        print(f"WARNING: could not refresh the video catalog, keeping the old one: {e}")
        return old
    videos.sort(key=lambda v: v["published"], reverse=True)
    catalog = {"updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "videos": videos}
    save_json(CATALOG, catalog)
    print(f"Catalog refreshed: {len(videos)} public videos")
    return catalog


def stamp_app_version():
    digest = hashlib.sha1(b"".join((ROOT / "site" / f).read_bytes() for f in ("app.js", "style.css"))).hexdigest()[:10]
    html = INDEX.read_text(encoding="utf-8")
    new_html = re.sub(r"(app\.js|style\.css)\?v=[\w]+", lambda m: f"{m.group(1)}?v={digest}", html)
    if new_html != html:
        INDEX.write_text(new_html, encoding="utf-8", newline=chr(10))
    return digest


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = load_json(CONFIG, None)
    try:
        _, xml_text = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={cfg['youtube_channel_id']}")
        feed = parse_feed(xml_text)
    except (RuntimeError, ET.ParseError) as e:
        print(f"WARNING: could not read feed, will retry next run: {e}")
        return

    state = load_json(STATE, None)
    drafts = load_json(DRAFTS, {"timezone": cfg["timezone"], "drafts": []})

    if state is None:
        state = {"launched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "seen": [v["id"] for v in feed]}
        save_json(STATE, state)
        print(f"First run: marked {len(feed)} existing videos as seen. Only newer uploads get drafts.")
    else:
        cfg["games"] = cfg.get("games", []) + state.get("topics", [])
        for video in feed:
            ensure_topic(video["title"], cfg, state)
        drafts["drafts"] = [
            build_drafts({k: d[k] for k in ("id", "title", "published")}, d["kind"], cfg) if not d.get("game") and detect_game(d["title"], cfg) else d
            for d in drafts["drafts"]
        ]
        seen = set(state["seen"])
        launched = datetime.fromisoformat(state["launched_at"])
        for video in reversed(feed):
            if video["id"] in seen:
                continue
            if datetime.fromisoformat(video["published"]) < launched:
                state["seen"].append(video["id"])
                continue
            if not is_public_now(video["id"]):
                print(f"Not public yet, will check again: {video['title']}")
                continue
            kind = "short" if is_short(video) else "video"
            drafts["drafts"].append(build_drafts(video, kind, cfg))
            state["seen"].append(video["id"])
            print(f"New {kind}: {video['title']}")
        state["seen"] = state["seen"][-300:]
        save_json(STATE, state)

    draft_ids = {d["id"] for d in drafts["drafts"]}
    kinds = {k: v for k, v in state.get("kinds", {}).items() if k in {f["id"] for f in feed}}
    for video in feed:
        if video["id"] in draft_ids or video["id"] in kinds or not detect_game(video["title"], cfg):
            continue
        try:
            kinds[video["id"]] = "short" if is_short(video) else "video"
        except RuntimeError as e:
            print(f"WARNING: could not check Shorts status for {video['id']}: {e}")
    state["kinds"] = kinds
    save_json(STATE, state)

    key = os.environ.get("YOUTUBE_API_KEY")
    catalog = update_catalog(cfg, key) if key else load_json(CATALOG, {"videos": []})

    cutoff = datetime.now(timezone.utc) - timedelta(days=cfg["keep_days"])
    drafts["timezone"] = cfg["timezone"]
    drafts["app_version"] = stamp_app_version()
    drafts["reply"] = build_reply(cfg, sorted(drafts["drafts"], key=lambda d: d["published"], reverse=True), feed, kinds, catalog["videos"])
    drafts["drafts"] = sorted(
        (d for d in drafts["drafts"] if datetime.fromisoformat(d["published"]) >= cutoff),
        key=lambda d: d["published"],
        reverse=True,
    )
    save_json(DRAFTS, drafts)


if __name__ == "__main__":
    sys.exit(main())
