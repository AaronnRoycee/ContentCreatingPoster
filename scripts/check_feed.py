"""Check the YouTube RSS feed for new uploads and write share drafts for the page."""
import json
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


def fit_x(template, title, link):
    budget = X_LIMIT - X_URL_WEIGHT - x_weight(template.replace("{title}", "").replace("{link}", ""))
    if x_weight(title) > budget:
        while title and x_weight(title + "…") > budget:
            title = title[:-1]
        title = title.rstrip() + "…"
    return template.format(title=title, link=link)


def build_drafts(video, kind, cfg):
    link = f"https://youtube.com/shorts/{video['id']}" if kind == "short" else f"https://youtu.be/{video['id']}"
    x_text = fit_x(cfg["x"]["templates"][kind], video["title"], link)
    reddit = []
    for dest in cfg["reddit"]:
        title = strip_hashtags(video["title"]) if dest.get("strip_hashtags") else video["title"]
        reddit_title = dest["templates"][kind].format(title=title)[:300]
        if dest.get("profile"):
            # Capital "U" keeps the Reddit iOS app from claiming the link, so Safari opens the real profile submit page.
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
        "published": video["published"],
        "link": link,
        "thumbnail": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg",
        "x": {"text": x_text, "intent_url": "https://x.com/intent/post?" + urllib.parse.urlencode({"text": x_text}, quote_via=urllib.parse.quote)},
        "reddit": reddit,
    }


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

    cutoff = datetime.now(timezone.utc) - timedelta(days=cfg["keep_days"])
    drafts["timezone"] = cfg["timezone"]
    drafts["drafts"] = sorted(
        (d for d in drafts["drafts"] if datetime.fromisoformat(d["published"]) >= cutoff),
        key=lambda d: d["published"],
        reverse=True,
    )
    save_json(DRAFTS, drafts)


if __name__ == "__main__":
    sys.exit(main())
