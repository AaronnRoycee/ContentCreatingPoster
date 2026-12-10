"""Add a YouTube end card or a corner label to a clip (graphics via Pillow, video via ffmpeg)."""
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ICON = Path(__file__).resolve().parent.parent / "site" / "icon-512.png"
FONT = "C:/Windows/Fonts/segoeuib.ttf"
HANDLE = "@RoyceeKeanuu"
END_CARD_SECONDS = 3
ENCODE = ["-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"]


def trim(max_seconds):
    return ["-t", f"{max_seconds:.2f}"] if max_seconds else []


def probe(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, check=True, creationflags=subprocess.CREATE_NO_WINDOW,
    ).stdout
    info = json.loads(out)
    s = info["streams"][0]
    num, den = s["r_frame_rate"].split("/")
    return {"w": s["width"], "h": s["height"], "fps": round(int(num) / int(den), 3), "duration": float(info["format"]["duration"])}


def centered(draw, y, text, font, fill, width):
    tw = draw.textlength(text, font=font)
    draw.text(((width - tw) / 2, y), text, font=font, fill=fill)


def end_card_image(w, h, kind, path):
    unit = min(w, h)
    vertical = h > w
    img = Image.new("RGB", (w, h), "#0f0f12")
    icon_size = int(unit * (0.34 if vertical else 0.26))
    icon = Image.open(ICON).convert("RGBA").resize((icon_size, icon_size), Image.LANCZOS)
    y = int(h * (0.30 if vertical else 0.17))
    img.paste(icon, ((w - icon_size) // 2, y), icon)
    d = ImageDraw.Draw(img)
    y += icon_size + int(unit * 0.05)
    centered(d, y, "Full video on YouTube" if kind == "video" else "More Shorts on YouTube", ImageFont.truetype(FONT, int(unit * 0.07)), "white", w)
    y += int(unit * 0.11)
    centered(d, y, HANDLE, ImageFont.truetype(FONT, int(unit * 0.065)), "#ff3355", w)
    img.save(path)


def corner_label_image(w, h, path):
    unit = min(w, h)
    font = ImageFont.truetype(FONT, int(unit * 0.036))
    icon_size = int(unit * 0.055)
    pad, gap = int(unit * 0.018), int(unit * 0.012)
    probe_draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    tw = int(probe_draw.textlength(HANDLE, font=font))
    pw, ph = pad + icon_size + gap + tw + pad, icon_size + 2 * pad // 2 + pad
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    margin = int(unit * 0.04)
    x0, y0 = w - margin - pw, margin
    d.rounded_rectangle([x0, y0, x0 + pw, y0 + ph], radius=ph // 2, fill=(0, 0, 0, 120))
    icon = Image.open(ICON).convert("RGBA").resize((icon_size, icon_size), Image.LANCZOS)
    img.alpha_composite(icon, (x0 + pad, y0 + (ph - icon_size) // 2))
    asc, desc = font.getmetrics()
    d.text((x0 + pad + icon_size + gap, y0 + (ph - asc - desc) / 2), HANDLE, font=font, fill="white")
    img.save(path)


def end_card(src, dst, kind, max_seconds=None):
    i = probe(src)
    w, h, fps = i["w"], i["h"], i["fps"]
    with tempfile.TemporaryDirectory() as tmp:
        card = Path(tmp) / "card.png"
        end_card_image(w, h, kind, card)
        graph = (
            f"[0:v]fps={fps},format=yuv420p,setsar=1[main];"
            f"[1:v]fps={fps},format=yuv420p,setsar=1,fade=t=in:st=0:d=0.3[card];"
            f"anullsrc=r=48000:cl=stereo,atrim=duration={END_CARD_SECONDS}[silence];"
            f"[0:a]aresample=48000,aformat=channel_layouts=stereo[a0];"
            f"[main][a0][card][silence]concat=n=2:v=1:a=1[v][a]"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *trim(max_seconds), "-i", str(src), "-loop", "1", "-t", str(END_CARD_SECONDS), "-i", str(card),
             "-filter_complex", graph, "-map", "[v]", "-map", "[a]", *ENCODE, str(dst)],
            check=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )


def corner_label(src, dst, max_seconds=None):
    i = probe(src)
    with tempfile.TemporaryDirectory() as tmp:
        label = Path(tmp) / "label.png"
        corner_label_image(i["w"], i["h"], label)
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *trim(max_seconds), "-i", str(src), "-i", str(label), "-filter_complex", "[0:v][1:v]overlay=0:0,format=yuv420p[v]",
             "-map", "[v]", "-map", "0:a?", *ENCODE, str(dst)],
            check=True, creationflags=subprocess.CREATE_NO_WINDOW,
        )
