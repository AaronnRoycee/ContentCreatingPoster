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


def fetch_drafts():
    for attempt in range(10):
        try:
            with urllib.request.urlopen(f"{PAGES}/drafts.json?t={int(time.time())}", timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))["drafts"]
        except (urllib.error.URLError, TimeoutError) as e:
            log.info(f"Network not ready ({e}), retrying in 15 s")
            time.sleep(15)
    fail("Could not reach the drafts page")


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


def main():
    setup()
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))["media"]
    token = read_token()
    drafts = fetch_drafts()
    cutoff = datetime.now(timezone.utc) - timedelta(days=cfg["days"])
    recent = [d for d in drafts if datetime.fromisoformat(d["published"]) >= cutoff]
    release = get_release(token)
    assets = {a["name"]: a for a in api("GET", f"/releases/{release['id']}/assets?per_page=100", token)}
    wanted = {f"{d['id']}_{s}.mp4" for d in recent for s in STYLES}
    changed = False

    for draft in recent:
        names = [f"{draft['id']}_{s}.mp4" for s in STYLES]
        if all(n in assets for n in names):
            continue
        for n in names:
            if n in assets:
                api("DELETE", f"/releases/assets/{assets[n]['id']}", token)
        log.info(f"Preparing {draft['kind']}: {draft['title']}")
        try:
            prepare(draft, token, release, cfg)
            changed = True
        except (subprocess.CalledProcessError, urllib.error.URLError) as e:
            log.info(f"  FAILED, will retry next run: {e}")

    for name, asset in assets.items():
        if name not in wanted:
            api("DELETE", f"/releases/assets/{asset['id']}", token)
            log.info(f"Removed old clip {name}")
            changed = True

    live = {a["name"] for a in api("GET", f"/releases/{release['id']}/assets?per_page=100", token)}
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
