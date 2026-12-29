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
TEXT_SECONDS, FADE_IN, FADE_OUT = 5.0, 0.25, 0.5
TITLE_Y, LABEL_Y = 110, 1610
INTERMEDIATE = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-r", str(FPS),
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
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
    if settings["template"] == "tour" or (settings["template"] == "top5" and len(topics) > 1):
        by_topic = {t: [v for v in pool if topic_of(v) == t] for t in topics}
        quotas = {t: 0 for t in topics}
        for i in range(n):
            open_topics = [t for t in topics if quotas[t] < len(by_topic[t])]
            quotas[min(open_topics, key=lambda t: quotas[t])] += 1
        lanes = [mix(by_topic[t], quotas[t], used, rng) for t in topics]
        rng.shuffle(lanes)
        picks = [lane[i] for i in range(max(map(len, lanes))) for lane in lanes if i < len(lane)]
        if settings["template"] == "top5":
            picks.sort(key=lambda v: v.get("views") or 0)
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


def title_png(path, title):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for y in range(380):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, int(140 * (1 - y / 380) ** 1.6)))
    font = fit_font(d, title, BLACK, 92, 60, (W - 120) * 2)
    y = TITLE_Y
    for line in wrap(d, title, font, W - 120):
        d.text(((W - d.textlength(line, font=font)) / 2, y), line, font=font, fill="white", stroke_width=7, stroke_fill=(0, 0, 0, 230))
        y += int(font.size * 1.15)
    img.save(path)
    return y


def badge_png(path, number, top):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    r, cx, cy = 95, W // 2, top + 115
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#ff3355", outline="white", width=7)
    font = ImageFont.truetype(BLACK, 112)
    text = f"#{number}"
    asc, desc = font.getmetrics()
    d.text((cx - d.textlength(text, font=font) / 2, cy - (asc + desc) / 2), text, font=font, fill="white")
    img.save(path)


def clean_clip_title(video):
    t = re.sub(r"#[\w-]+", "", video["title"])
    t = "".join(c for c in t if ord(c) <= 0xFFFF and c not in "\u200d\ufe0f" and not 0x2300 <= ord(c) <= 0x2BFF)
    t = re.sub(r"[\[(][^\])]*tilt[^\])]*[\])]", "", t, flags=re.IGNORECASE)
    t = re.sub(rf"^\s*mini\s+{re.escape(topic_of(video))}\s*[:\-\u2013|]?\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"^\s*mini\s+[^:]{1,30}:\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(rf"^\s*{re.escape(topic_of(video))}\s*[:\-–|]\s*", "", t, flags=re.IGNORECASE)
    t = re.sub(r"\s+", " ", t).strip(" -|:\u2013")
    return t or None


def clip_title_png(path, text):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = fit_font(d, text, BOLD, 48, 40, (W - 160) * 2)
    lines = wrap(d, text, font, W - 160)
    line_h = int(font.size * 1.2)
    y = LABEL_Y - 24 - line_h * len(lines)
    for line in lines:
        d.text(((W - d.textlength(line, font=font)) / 2, y), line, font=font, fill="white", stroke_width=5, stroke_fill=(0, 0, 0, 220))
        y += line_h
    img.save(path)


def counter_png(path, index, total):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(BOLD, 38)
    text = f"{index}/{total}"
    tw = d.textlength(text, font=font)
    x0, y0, pw, ph = 36, 36, tw + 44, 64
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=ph / 2, fill=(15, 15, 18, 150))
    asc, desc = font.getmetrics()
    d.text((x0 + 22, y0 + (ph - asc - desc) / 2), text, font=font, fill=(255, 255, 255, 235))
    img.save(path)


def label_png(path, label):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype(BOLD, 62)
    tw = d.textlength(label, font=font)
    pw, ph = tw + 84, 110
    x0 = (W - pw) / 2
    d.rounded_rectangle([x0, LABEL_Y, x0 + pw, LABEL_Y + ph], radius=ph / 2, fill=(15, 15, 18, 200), outline=(255, 51, 85, 255), width=5)
    asc, desc = font.getmetrics()
    d.text((x0 + 42, LABEL_Y + (ph - asc - desc) / 2), label, font=font, fill="white")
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


def render_segment(src, clip, dst):
    crop = detect_crop(src)
    cw, ch = (int(x) for x in crop.split(":")[:2]) if crop else (render.probe(src)["w"], render.probe(src)["h"])
    fg_width = int(W * 1.25) if cw / ch > 1.2 else W
    audio = has_audio(src)
    inputs = ["-i", str(src)] + ([] if audio else ["-f", "lavfi", "-t", f"{clip:.3f}", "-i", "anullsrc=r=48000:cl=stereo"])
    graph = (
        f"[0:v]{f'crop={crop},' if crop else ''}fps={FPS},trim=duration={clip:.3f},setpts=PTS-STARTPTS,setsar=1,split[s][f];"
        f"[s]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,eq=brightness=-0.12[b];"
        f"[f]scale={fg_width}:-2,crop='min(iw,{W})':'min(ih,{H})'[g];"
        f"[b][g]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v];"
        f"[{'0' if audio else '1'}:a]atrim=duration={clip:.3f},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,"
        f"afade=t=in:d=0.08,afade=t=out:st={max(0, clip - 0.12):.3f}:d=0.12[a]"
    )
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *INTERMEDIATE, str(dst)])


def render_outro(png, dst):
    run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-t", str(OUTRO), "-i", str(png), "-f", "lavfi", "-t", str(OUTRO), "-i", "anullsrc=r=48000:cl=stereo",
         "-vf", f"fps={FPS},format=yuv420p,fade=t=in:d=0.25", "-map", "0:v", "-map", "1:a", *INTERMEDIATE, str(dst)])


def text_events(settings, videos, clip, work):
    events = []
    title = work / "text_title.png"
    title_bottom = title_png(title, settings["title"])
    events.append((title, 0.0, TEXT_SECONDS))
    starts = [i * clip for i in range(len(videos))]
    changes = [i for i, v in enumerate(videos) if topic_of(v) != "Other" and (i == 0 or topic_of(v) != topic_of(videos[i - 1]))]
    for k, i in enumerate(changes):
        nxt = starts[changes[k + 1]] if k + 1 < len(changes) else float("inf")
        png = work / f"text_label_{i}.png"
        label_png(png, f"Mini {topic_of(videos[i])}")
        events.append((png, starts[i], min(TEXT_SECONDS, nxt - starts[i])))
    for i, video in enumerate(videos):
        text = clean_clip_title(video)
        if text:
            png = work / f"text_clip_{i}.png"
            clip_title_png(png, text)
            events.append((png, starts[i], min(TEXT_SECONDS, clip)))
        if settings["template"] == "top5":
            png = work / f"text_badge_{i}.png"
            badge_png(png, 5 - i, title_bottom)
            events.append((png, starts[i], min(TEXT_SECONDS, clip)))
        elif len(videos) > 1:
            png = work / f"text_count_{i}.png"
            counter_png(png, i + 1, len(videos))
            events.append((png, starts[i], clip))
    return events


def add_text(base, events, dst):
    inputs, graph, last = ["-i", str(base)], [], "0:v"
    for k, (png, start, duration) in enumerate(events, start=1):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{duration:.3f}", "-i", str(png)]
        fade_out = max(FADE_IN, duration - FADE_OUT)
        graph.append(
            f"[{k}:v]format=rgba,fade=t=in:st=0:d={FADE_IN}:alpha=1,fade=t=out:st={fade_out:.3f}:d={min(FADE_OUT, duration):.3f}:alpha=1,"
            f"setpts=PTS-STARTPTS+{start:.3f}/TB[t{k}];[{last}][t{k}]overlay=0:0:eof_action=pass[v{k}]"
        )
        last = f"v{k}"
    run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", ";".join(graph) + f";[{last}]format=yuv420p[out]",
         "-map", "[out]", "-map", "0:a", *ENCODE, "-movflags", "+faststart", str(dst)])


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
    parts, new_used = [], {}
    for i, video in enumerate(videos):
        info = json.loads(run(["yt-dlp", "-J", "--no-warnings", video["link"]], capture_output=True, text=True).stdout)
        start = pick_window(info, clip, used.get(video["id"], []) + new_used.get(video["id"], []))
        src = work / f"src_{i}.mp4"
        run(["yt-dlp", "-q", "--no-warnings", "-f", FORMAT, "--merge-output-format", "mp4", "--download-sections",
             f"*{start:.2f}-{start + clip + 0.6:.2f}", "--force-keyframes-at-cuts", "-o", str(src), video["link"]])
        seg = work / f"seg_{i:02d}.mp4"
        render_segment(src, clip, seg)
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
    base = work / "base.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(base)])
    with_audio, silent = work / f"montage_{settings['id']}.mp4", work / f"montage_{settings['id']}_silent.mp4"
    add_text(base, text_events(settings, videos, clip, work), with_audio)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(with_audio), "-c:v", "copy", "-an", "-movflags", "+faststart", str(silent)])
    poster = work / f"montage_{settings['id']}.jpg"
    make_poster(with_audio, poster)
    meta = {
        "id": settings["id"], "template": settings["template"], "title": settings["title"], "topics": settings["topics"],
        "pace": settings.get("pace"), "length": round(render.probe(with_audio)["duration"], 1), "clips": len(videos),
        "caption": caption(settings), "files": {"audio": with_audio.name, "silent": silent.name, "poster": poster.name},
    }
    return with_audio, silent, meta, new_used
