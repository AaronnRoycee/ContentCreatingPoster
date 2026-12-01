# Project notes

- No API keys or paid services: drafts open X/Reddit with prefilled text, user posts manually.
- `python scripts/check_feed.py` runs the checker locally (stdlib only). On Windows set `PYTHONIOENCODING=utf-8` if printing fails.
- Test the page locally: `cd site && python -m http.server 8765`.
- Workflow `.github/workflows/check-and-deploy.yml` runs every 15 min, commits `data/` + `site/drafts.json`, deploys `site/` to GitHub Pages.
- Shorts detection: `youtube.com/shorts/<id>` returns 200 for Shorts, 303 for regular videos.

## Reddit behavior (iPhone)
- The Reddit iOS app claims `/user/*` and `/r/*` links (case-sensitive) and drops submit prefill; `/submit/*` opens the app's post screen but can't preselect a profile.
- Current profile button uses `/User/<name>/submit/` (capital U) so it opens in Safari; Reddit web shows the generic post form, user picks their profile. Title/link prefill works.
- To revisit: try `old.reddit.com/R/u_<name>/submit?url=...&title=...` to preselect the profile.
