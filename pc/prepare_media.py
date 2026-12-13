"""Make X/Reddit-ready clips for recent drafts and upload them to the repo's "media" release.

Runs on the PC because YouTube blocks downloads from GitHub's servers. Task Scheduler starts it
(wake-from-sleep in the morning, plus at log on). The GitHub token is read from Windows
Credential Manager (generic credential "RKPoster-GitHub").
"""
import ctypes
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from ctypes import wintypes
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

import montage
import render

REPO = "AaronnRoycee/ContentCreatingPoster"
PAGES = "https://aaronnroycee.github.io/ContentCreatingPoster"
WORKFLOW = "check-and-deploy.yml"
TAG = "media"
CRED_NAME = "RKPoster-GitHub"
HOME = Path(os.environ["LOCALAPPDATA"]) / "RKPoster"
ROOT = Path(__file__).resolve().parent.parent
FORMAT = "bv*[vcodec^=avc1][height<=1920][width<=1920]+ba[ext=m4a]/b[ext=mp4]"
STYLES = ("endcard", "corner")
USED_MOMENTS = HOME / "used_moments.json"
log = logging.getLogger("rkposter")


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


def fail(message):
    log.error(message)
    sys.exit(1)


def read_token():
    ptr = ctypes.POINTER(CREDENTIAL)()
    if not ctypes.windll.advapi32.CredReadW(CRED_NAME, 1, 0, ctypes.byref(ptr)):
        fail(f"GitHub token not found. Add it with:  cmdkey /generic:{CRED_NAME} /user:github /pass")
    try:
        blob = ctypes.string_at(ptr.contents.CredentialBlob, ptr.contents.CredentialBlobSize)
    finally:
        ctypes.windll.advapi32.CredFree(ptr)
    return blob.decode("utf-16-le").strip()


def setup():
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    (HOME / "work").mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(HOME / "logs" / "prepare.log", maxBytes=500_000, backupCount=2, encoding="utf-8")
    handlers = [handler]
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
        handlers.append(logging.StreamHandler(sys.stdout))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=handlers)
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    winget = Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "WinGet"
    extra = [str(winget / "Links")]
    for tool in ("yt-dlp", "ffmpeg", "ffprobe", "deno"):
        if not shutil.which(tool, path=os.pathsep.join([os.environ.get("PATH", ""), *extra])):
            found = next((winget / "Packages").rglob(f"{tool}.exe"), None)
            if found:
                extra.append(str(found.parent))
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), *extra])


def api(method, path, token, data=None, raw=None, content_type=None):
    url = path if path.startswith("https://") else f"https://api.github.com/repos/{REPO}{path}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "RKPoster"}
    body = raw
    if data is not None:
        body, headers["Content-Type"] = json.dumps(data).encode(), "application/json"
    if content_type:
        headers["Content-Type"] = content_type
    with urllib.request.urlopen(urllib.request.Request(url, data=body, method=method, headers=headers), timeout=600) as r:
        text = r.read()
    return json.loads(text) if text else None


def fetch_page_json(name):
    for attempt in range(10):
        try:
            with urllib.request.urlopen(f"{PAGES}/{name}?t={int(time.time())}", timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise
        except (urllib.error.URLError, TimeoutError) as e:
            log.info(f"Network not ready ({e}), retrying in 15 s")
            time.sleep(15)
    fail(f"Could not reach {name} on the page")


def get_release(token):
    try:
        return api("GET", f"/releases/tags/{TAG}", token)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    log.info("Creating the media release")
    return api("POST", "/releases", token, {
        "tag_name": TAG, "target_commitish": "main", "name": "Media (auto-managed)", "prerelease": True,
        "body": "Video clips for the RK Poster page. Managed by pc/prepare_media.py; old files are deleted automatically.",
    })


def teaser_window(info, length, start_fraction):
    duration = info["duration"]
    if duration <= length + 5:
        return 0, duration
    heat = info.get("heatmap") or []
    if heat:
        peak = max(heat, key=lambda h: h["value"])
        mid = (peak["start_time"] + peak["end_time"]) / 2
        start = min(max(0, mid - length / 2), duration - length)
    else:
        start = duration * start_fraction
    return int(start), int(start) + length


def download(draft, folder, cfg):
    out = folder / "source.mp4"
    args = ["yt-dlp", "-q", "--no-warnings", "--no-playlist", "-f", FORMAT, "--merge-output-format", "mp4", "-o", str(out)]
    if draft["kind"] == "video":
        info = json.loads(subprocess.run(["yt-dlp", "-J", "--no-warnings", draft["link"]], capture_output=True, text=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW).stdout)
        start, end = teaser_window(info, cfg["teaser_seconds"], cfg["teaser_start_fraction"])
        args += ["--download-sections", f"*{start}-{end}", "--force-keyframes-at-cuts"]
        log.info(f"  teaser {start}s-{end}s of {info['duration']}s")
    subprocess.run([*args, draft["link"]], check=True, creationflags=subprocess.CREATE_NO_WINDOW)
    return out


def prepare(draft, token, release, cfg):
    with tempfile.TemporaryDirectory(dir=HOME / "work") as tmp:
        folder = Path(tmp)
        src = download(draft, folder, cfg)
        limit = cfg["x_max_seconds"]
        outputs = {
            "endcard": (render.end_card, (draft["kind"], limit - cfg["end_card_seconds"])),
            "corner": (render.corner_label, (limit,)),
        }
        for style, (fn, args) in outputs.items():
            name = f"{draft['id']}_{style}.mp4"
            dst = folder / name
            fn(src, dst, *args)
            size = dst.stat().st_size
            upload = release["upload_url"].split("{")[0] + f"?name={name}"
            api("POST", upload, token, raw=dst.read_bytes(), content_type="video/mp4")
            log.info(f"  uploaded {name} ({size / 1e6:.1f} MB)")


def published_clips():
    try:
        with urllib.request.urlopen(f"{PAGES}/media/index.json?t={int(time.time())}", timeout=30) as r:
            return set(json.loads(r.read().decode("utf-8"))["files"])
    except (urllib.error.URLError, TimeoutError, ValueError):
        return set()


def republish(token, wanted):
    for attempt in range(3):
        api("POST", f"/actions/workflows/{WORKFLOW}/dispatches", token, {"ref": "main", "inputs": {"redeploy": "true"}})
        log.info("Asked GitHub to republish the page")
        for _ in range(16):
            time.sleep(30)
            if published_clips() == wanted:
                log.info("Page is live with the new clips")
                return
    log.info("Page did not update yet; the next run will try again")


def upload_file(token, release, path, content_type):
    url = release["upload_url"].split("{")[0] + f"?name={path.name}"
    api("POST", url, token, raw=path.read_bytes(), content_type=content_type)


def parse_settings(issue):
    body = issue.get("body") or ""
    start, end = body.find("{"), body.rfind("}")
    settings = json.loads(body[start:end + 1])
    settings["id"] = f"{issue['number']}"
    settings["length"] = int(settings["length"])
    return settings


def handle_montages(catalog, token, release, cfg):
    owner = REPO.split("/")[0]
    issues = [i for i in api("GET", f"/issues?state=open&creator={owner}&per_page=100", token)
              if i["title"].startswith("montage:") and "pull_request" not in i]
    used = json.loads(USED_MOMENTS.read_text(encoding="utf-8")) if USED_MOMENTS.exists() else {}
    made = 0
    for issue in sorted(issues, key=lambda i: i["number"])[: cfg["montages_per_run"]]:
        try:
            settings = parse_settings(issue)
            log.info(f"Building montage #{issue['number']}: {settings['title']}")
            with tempfile.TemporaryDirectory(dir=HOME / "work") as tmp:
                work = Path(tmp)
                audio, silent, meta, new_used = montage.build(settings, catalog, used, work, log=log.info)
                meta["created"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                meta["size"] = audio.stat().st_size + silent.stat().st_size
                meta_path = work / f"montage_{settings['id']}.json"
                meta_path.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
                for path in (audio, silent):
                    upload_file(token, release, path, "video/mp4")
                upload_file(token, release, work / meta["files"]["poster"], "image/jpeg")
                upload_file(token, release, meta_path, "application/json")
            for vid, windows in new_used.items():
                used.setdefault(vid, []).extend(windows)
            USED_MOMENTS.write_text(json.dumps(used), encoding="utf-8")
            note = f"Video ready ({meta['length']:.0f} s, {meta['clips']} clips). It shows up in the Studio tab in a minute or two and is kept for {cfg['montage_days']} days."
            log.info(f"  uploaded montage #{issue['number']} ({meta['size'] / 1e6:.1f} MB)")
            made += 1
        except montage.NotEnoughFootage as e:
            note = f"Couldn't build this video: {e}"
        except (ValueError, KeyError) as e:
            note = f"Couldn't read the request settings: {e}"
        except (subprocess.CalledProcessError, urllib.error.URLError) as e:
            log.info(f"  montage FAILED, will retry next run: {e}")
            continue
        api("POST", f"/issues/{issue['number']}/comments", token, {"body": note})
        api("PATCH", f"/issues/{issue['number']}", token, {"state": "closed"})
    return made


def cleanup_montages(token, release, cfg):
    assets = [a for a in api("GET", f"/releases/{release['id']}/assets?per_page=100", token) if a["name"].startswith("montage_")]
    groups = {}
    for a in assets:
        groups.setdefault(a["name"][len("montage_"):].split("_")[0].split(".")[0], []).append(a)
    cutoff = datetime.now(timezone.utc) - timedelta(days=cfg["montage_days"])
    total, removed = 0, False
    for key, group in sorted(groups.items(), key=lambda kv: max(a["created_at"] for a in kv[1]), reverse=True):
        created = datetime.fromisoformat(max(a["created_at"] for a in group).replace("Z", "+00:00"))
        size = sum(a["size"] for a in group)
        if created >= cutoff and total + size <= cfg["montage_max_mb"] * 1e6:
            total += size
            continue
        for a in group:
            api("DELETE", f"/releases/assets/{a['id']}", token)
        log.info(f"Removed old montage #{key}")
        removed = True
    return removed


def clip_names(video_id):
    return [f"{video_id}_{s}.mp4" for s in STYLES]


def make_clips(video, token, release, assets, cfg):
    for n in clip_names(video["id"]):
        if n in assets:
            api("DELETE", f"/releases/assets/{assets.pop(n)['id']}", token)
    log.info(f"Preparing {video['kind']}: {video['title']}")
    try:
        prepare(video, token, release, cfg)
        return True
    except (subprocess.CalledProcessError, urllib.error.URLError) as e:
        log.info(f"  FAILED, will retry next run: {e}")
        return False


def handle_requests(videos, token, release, assets, cfg):
    owner = REPO.split("/")[0]
    issues = api("GET", f"/issues?state=open&creator={owner}&per_page=100", token)
    ready = set()
    for issue in (i for i in issues if i["title"].startswith("clip:") and "pull_request" not in i):
        video = videos.get(issue["title"][5:].strip())
        if not video:
            note = "That video isn't in the channel's public video list, so no clip was made."
        elif all(n in assets for n in clip_names(video["id"])) or make_clips(video, token, release, assets, cfg):
            note = "Clip ready. It shows up on the page in a minute or two and is kept for 3 days."
            ready.add(video["id"])
        else:
            continue
        api("POST", f"/issues/{issue['number']}/comments", token, {"body": note})
        api("PATCH", f"/issues/{issue['number']}", token, {"state": "closed"})
    return ready


def library_keep(token, assets, cfg):
    owner = REPO.split("/")[0]
    since = datetime.now(timezone.utc) - timedelta(days=cfg["library_days"])
    issues = api("GET", f"/issues?state=closed&creator={owner}&since={since.isoformat(timespec='seconds')}&per_page=100", token)
    requested = sorted(
        ((i["closed_at"], i["title"][5:].strip()) for i in issues
         if i["title"].startswith("clip:") and i.get("closed_at") and datetime.fromisoformat(i["closed_at"].replace("Z", "+00:00")) >= since),
        reverse=True,
    )
    keep, total = set(), 0
    for _, video_id in requested:
        names = clip_names(video_id)
        size = sum(assets[n]["size"] for n in names if n in assets)
        if not size or video_id in keep:
            continue
        if total + size > cfg["library_max_mb"] * 1e6:
            break
        keep.add(video_id)
        total += size
    return keep


def main():
    setup()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["media"]
    token = read_token()
    drafts = fetch_page_json("drafts.json")["drafts"]
    catalog = (fetch_page_json("catalog.json") or {}).get("videos", [])
    videos = {v["id"]: v for v in catalog + drafts}
    cutoff = datetime.now(timezone.utc) - timedelta(days=cfg["days"])
    recent = [d for d in drafts if datetime.fromisoformat(d["published"]) >= cutoff]
    release = get_release(token)
    all_videos = lambda: {a["name"]: a for a in api("GET", f"/releases/{release['id']}/assets?per_page=100", token) if a["name"].endswith(".mp4")}
    list_assets = lambda: {n: a for n, a in all_videos().items() if not n.startswith("montage_")}
    assets = list_assets()
    changed = False

    for draft in recent:
        if not all(n in assets for n in clip_names(draft["id"])):
            changed |= make_clips(draft, token, release, assets, cfg)

    ready = handle_requests(videos, token, release, assets, cfg)
    changed |= bool(ready)

    assets = list_assets()
    keep = {d["id"] for d in recent} | ready | library_keep(token, assets, cfg)
    wanted = {n for vid in keep for n in clip_names(vid)}
    for name, asset in assets.items():
        if name not in wanted:
            api("DELETE", f"/releases/assets/{asset['id']}", token)
            log.info(f"Removed old clip {name}")
            changed = True

    changed |= handle_montages(catalog, token, release, cfg) > 0
    changed |= cleanup_montages(token, release, cfg)

    live = set(all_videos())
    if changed or published_clips() != live:
        republish(token, live)
    else:
        log.info("Nothing new to prepare")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        log.exception("Run failed")
        raise
