"""Write site/media/index.json listing video clips and Studio montages for the page."""
import json
from pathlib import Path

media = Path(__file__).resolve().parent.parent / "site" / "media"
montages = sorted((json.loads(p.read_text(encoding="utf-8")) for p in media.glob("montage_*.json")), key=lambda m: m.get("created", ""), reverse=True)
files = sorted(p.name for p in media.glob("*.mp4"))
(media / "index.json").write_text(json.dumps({"files": files, "montages": montages}, ensure_ascii=False), encoding="utf-8")
print(f"{len(files)} videos, {len(montages)} montages")
