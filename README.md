# ContentCreatingPoster

Every 15 minutes a GitHub Action checks the YouTube channel feed. When a new video or Short goes public, it writes share drafts for X and Reddit. The phone page at https://aaronnroycee.github.io/ContentCreatingPoster/ shows each draft with one-tap **Post to X** / **Post to Reddit** buttons; you review and press Post yourself. No API keys, no cost.

- `config.json` – channel ID, time zone, X and Reddit templates. Add subreddits to the `reddit` list (use `"templates": {"short": "{title}", "video": "{title}"}` for subreddits to avoid self-promo flags).
- `scripts/check_feed.py` – feed checker (Python stdlib only). Run locally with `python scripts/check_feed.py`.
- `site/` – the page (GitHub Pages). `site/drafts.json` is generated.
- `data/state.json` – seen video IDs, created on first run (only videos published after that get drafts).
