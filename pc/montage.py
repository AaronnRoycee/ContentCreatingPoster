"""Plan and render Studio montages (vertical 9:16) from older videos in the catalog."""
import json
import math
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import render

W, H, FPS = 1080, 1920, 30
OUTRO = 2.6
PACES = {"fast": (1.5, 2.5, 2), "medium": (3, 5, 4), "relaxed": (6, 8, 7), "long": (12, 15, 13.5), "cinematic": (20, 30, 25)}
MAX_SEGMENTS = 40
BOLD, BLACK = render.FONT, "C:/Windows/Fonts/seguibl.ttf"
NAME, HANDLE = "RK | Mini Gaming", render.HANDLE
FORMAT = "bv*[vcodec^=avc1][height<=1920][width<=1920]+ba[ext=m4a]/b[ext=mp4]"
NO_WINDOW = subprocess.CREATE_NO_WINDOW
ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "24", "-maxrate", "3M", "-bufsize", "6M", "-pix_fmt", "yuv420p",
          "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


class NotEnoughFootage(Exception):
    pass


def run(args, **kw):
    return subprocess.run(args, check=True, creationflags=NO_WINDOW, **kw)


def topic_of(video):
    return video.get("topic") or video.get("game") or "Other"


def segment_plan(settings):
    content = settings["length"] - OUTRO
    if settings["template"] == "top5":
        return 5, content / 5
    low, high, target = PACES[settings["pace"]]
    fewest = max(1, math.ceil(content / high))
    most = max(fewest, math.floor(content / low))
    n = min(max(round(content / target), fewest), most)
    if settings["template"] == "tour":
        n = min(max(n, len(settings["topics"])), most)
    n = min(n, MAX_SEGMENTS)
    return n, content / n


def overlaps(start, end, windows):
    return any(start < b and end > a for a, b in windows)


def mix(pool, k, used, rng):
    ranked = sorted(pool, key=lambda v: (len(used.get(v["id"], [])), -(v.get("views") or 0)))
    top = ranked[: round(k * 0.7)]
    rest = [v for v in ranked if v not in top]
    return top + rng.sample(rest, min(k - len(top), len(rest)))


def pick_videos(settings, catalog, used, n, clip, rng):
    topics = settings["topics"]
    pool = [v for v in catalog if topic_of(v) in topics and (v.get("duration") or 0) >= clip + 1]
    if len(pool) < n:
        raise NotEnoughFootage(f"Only {len(pool)} videos are long enough for {clip:.0f}-second clips, and {n} are needed. Try a faster pace or add games.")
    if settings["template"] == "tour":
        by_topic = {t: [v for v in pool if topic_of(v) == t] for t in topics}
        quotas = {t: 0 for t in topics}
        for i in range(n):
            open_topics = [t for t in topics if quotas[t] < len(by_topic[t])]
            quotas[min(open_topics, key=lambda t: quotas[t])] += 1
        lanes = [mix(by_topic[t], quotas[t], used, rng) for t in topics]
        rng.shuffle(lanes)
        picks = [lane[i] for i in range(max(map(len, lanes))) for lane in lanes if i < len(lane)]
    else:
        picks = mix(pool, n, used, rng)
        if settings["template"] == "top5":
            picks.sort(key=lambda v: v.get("views") or 0)
        else:
            best = max(picks, key=lambda v: v.get("views") or 0)
            rest = [v for v in picks if v is not best]
            rng.shuffle(rest)
            picks = [best] + rest
    return picks


def pick_window(info, clip, taken):
    duration = info["duration"]
    latest = max(0.0, duration - clip - 0.3)
    candidates = []
    heat = info.get("heatmap") or []
    if heat:
        peak = max(heat, key=lambda h: h["value"])
        candidates.append((peak["start_time"] + peak["end_time"]) / 2 - clip / 2)
    skip = duration * 0.1 if duration > 120 else 0.0
    step = max(1.0, clip / 2)
    s = skip
    while s <= latest:
        candidates.append(s)
        s += step
    candidates = [min(max(0.0, c), latest) for c in candidates] or [0.0]
    return next((c for c in candidates if not overlaps(c, c + clip, taken)), candidates[0])


def fit_font(draw, text, path, size, min_size, max_width):
    while size > min_size and draw.textlength(text, font=ImageFont.truetype(path, size)) > max_width:
        size -= 4
    return ImageFont.truetype(path, size)


def wrap(draw, text, font, max_width):
    words, lines = text.split(), [""]
    for w in words:
        trial = f"{lines[-1]} {w}".strip()
        if draw.textlength(trial, font=font) <= max_width or not lines[-1]:
            lines[-1] = trial
        else:
            lines.append(w)
    return lines[:2]


def overlay_png(path, title, label=None, number=None):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(560):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(150 * (1 - y / 560) ** 1.5)))
    d = ImageDraw.Draw(img)
    font = fit_font(d, title, BLACK, 96, 64, (W - 120) * 2)
    y = 220
    for line in wrap(d, title, font, W - 120):
        d.text(((W - d.textlength(line, font=font)) / 2, y), line, font=font, fill="white", stroke_width=7, stroke_fill=(0, 0, 0, 230))
        y += int(font.size * 1.15)
    if number is not None:
        r, cx, cy = 110, W // 2, y + 140
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#ff3355", outline="white", width=8)
        nf = ImageFont.truetype(BLACK, 130)
        text = f"#{number}"
        asc, desc = nf.getmetrics()
        d.text((cx - d.textlength(text, font=nf) / 2, cy - (asc + desc) / 2), text, font=nf, fill="white")
    if label:
        lf = ImageFont.truetype(BOLD, 66)
        tw = d.textlength(label, font=lf)
        pw, ph, ly = tw + 90, 118, 1400
        x0 = (W - pw) / 2
        d.rounded_rectangle([x0, ly, x0 + pw, ly + ph], radius=ph / 2, fill=(15, 15, 18, 200), outline=(255, 51, 85, 255), width=5)
        asc, desc = lf.getmetrics()
        d.text((x0 + 45, ly + (ph - asc - desc) / 2), label, font=lf, fill="white")
    img.save(path)


def outro_png(path):
    glow = Image.new("RGB", (W, H), "#0f0f12")
    ImageDraw.Draw(glow).ellipse([W / 2 - 520, 560, W / 2 + 520, 1360], fill="#4a0f1c")
    img = glow.filter(ImageFilter.GaussianBlur(160))
    d = ImageDraw.Draw(img)
    icon = Image.open(render.ICON).convert("RGBA").resize((240, 240), Image.LANCZOS)
    img.paste(icon, ((W - 240) // 2, 520), icon)
    lines = [(NAME, BLACK, 104, "white", 820), (HANDLE, BOLD, 70, "#ff3355", 970), ("Follow for more Mini Gaming", BOLD, 56, "#c9c9d1", 1080)]
    for text, font_path, size, color, y in lines:
        f = ImageFont.truetype(font_path, size)
        d.text(((W - d.textlength(text, font=f)) / 2, y), text, font=f, fill=color)
    img.save(path)


def detect_crop(src):
    log = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-t", "2", "-vf", "cropdetect=limit=24:round=2", "-f", "null", "-"],
                         capture_output=True, text=True, creationflags=NO_WINDOW).stderr
    found = [line.split("crop=")[1].split()[0] for line in log.splitlines() if "crop=" in line]
    return found[-1] if found else None


def has_audio(src):
    out = run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index", "-of", "csv=p=0", str(src)], capture_output=True, text=True).stdout
    return bool(out.strip())


def render_segment(src, png, clip, dst):
    crop = detect_crop(src)
    cw, ch = (int(x) for x in crop.split(":")[:2]) if crop else (render.probe(src)["w"], render.probe(src)["h"])
    fg_width = int(W * 1.25) if cw / ch > 1.2 else W
    audio = has_audio(src)
    inputs = ["-i", str(src), "-i", str(png)] + ([] if audio else ["-f", "lavfi", "-t", f"{clip:.3f}", "-i", "anullsrc=r=48000:cl=stereo"])
    graph = (
        f"[0:v]{f'crop={crop},' if crop else ''}fps={FPS},trim=duration={clip:.3f},setpts=PTS-STARTPTS,setsar=1,split[s][f];"
        f"[s]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,eq=brightness=-0.12[b];"
        f"[f]scale={fg_width}:-2,crop='min(iw,{W})':'min(ih,{H})'[g];"
        f"[b][g]overlay=(W-w)/2:(H-h)/2,setsar=1[c];[c][1:v]overlay=0:0,format=yuv420p[v];"
        f"[{'0' if audio else '2'}:a]atrim=duration={clip:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
        f"afade=t=in:d=0.08,afade=t=out:st={max(0, clip - 0.12):.3f}:d=0.12[a]"
    )
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *ENCODE, str(dst)])


def render_outro(png, dst):
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(OUTRO), "-i", str(png), "-f", "lavfi", "-t", str(OUTRO), "-i", "anullsrc=r=48000:cl=stereo",
         "-vf", f"fps={FPS},format=yuv420p,fade=t=in:d=0.25", "-map", "0:v", "-map", "1:a", *ENCODE, str(dst)])


def make_poster(video, dst):
    run(["ffmpeg", "-y", "-v", "error", "-ss", "1.5", "-i", str(video), "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "4", str(dst)])


def caption(settings):
    tags = " ".join(f"#{re.sub(r'[^0-9A-Za-z]', '', t).lower()}" for t in settings["topics"] if t != "Other")
    return f"{settings['title']} 🎮\nWhich moment was your favorite? 👇\n\n#minigaming #tiltshift #miniature #gaming {tags}".strip()


def build(settings, catalog, used, work, log=print):
    rng = random.Random(settings["id"])
    n, clip = segment_plan(settings)
    videos = pick_videos(settings, catalog, used, n, clip, rng)
    log(f"  {settings['template']} · {settings['length']} s · {len(videos)} clips of {clip:.1f} s")
    labels = settings.get("labels", settings["template"] == "tour")
    parts, new_used = [], {}
    for i, video in enumerate(videos):
        info = json.loads(run(["yt-dlp", "-J", "--no-warnings", video["link"]], capture_output=True, text=True).stdout)
        start = pick_window(info, clip, used.get(video["id"], []) + new_used.get(video["id"], []))
        src = work / f"src_{i}.mp4"
        run(["yt-dlp", "-q", "--no-warnings", "-f", FORMAT, "--merge-output-format", "mp4", "--download-sections",
             f"*{start:.2f}-{start + clip + 0.6:.2f}", "--force-keyframes-at-cuts", "-o", str(src), video["link"]])
        png = work / f"overlay_{i}.png"
        number = 5 - i if settings["template"] == "top5" else None
        overlay_png(png, settings["title"], f"Mini {topic_of(video)}" if labels and topic_of(video) != "Other" else None, number)
        seg = work / f"seg_{i:02d}.mp4"
        render_segment(src, png, clip, seg)
        src.unlink()
        parts.append(seg)
        new_used.setdefault(video["id"], []).append([round(start, 1), round(start + clip, 1)])
        log(f"    {i + 1}/{len(videos)} {video['title'][:60]} @ {start:.0f}s")
    outro_img = work / "outro.png"
    outro_png(outro_img)
    outro = work / "seg_outro.mp4"
    render_outro(outro_img, outro)
    parts.append(outro)
    listing = work / "parts.txt"
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    with_audio, silent = work / f"montage_{settings['id']}.mp4", work / f"montage_{settings['id']}_silent.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", "-movflags", "+faststart", str(with_audio)])
    run(["ffmpeg", "-y", "-v", "error", "-i", str(with_audio), "-c:v", "copy", "-an", "-movflags", "+faststart", str(silent)])
    poster = work / f"montage_{settings['id']}.jpg"
    make_poster(with_audio, poster)
    meta = {
        "id": settings["id"], "template": settings["template"], "title": settings["title"], "topics": settings["topics"],
        "pace": settings.get("pace"), "length": round(render.probe(with_audio)["duration"], 1), "clips": len(videos),
        "caption": caption(settings), "files": {"audio": with_audio.name, "silent": silent.name, "poster": poster.name},
    }
    return with_audio, silent, meta, new_used
