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

## Games
- `config.json` → `games`: title keywords (`match`), X hashtag, official X handle, `search` query + `reply_min_faves` for the Reply tab. X drafts use the game hashtag + `always_hashtags` (#TiltShift); unknown games fall back to the first title hashtag.
- Verified handles (Dec 2026): @humanitzgame, @ARCRaidersGame, @RockstarGames, @Battlefield. Reddit blocks automated reads of subreddit rules, so rules aren't stored; drafts link to each sub's rules page.
- Game-specific subreddit drafts were removed at the user's request (they pick subreddits via "Pick a subreddit").
- Reply tab: free X search links per game/topic, rotating `reply_templates` (link / no_link). User copies the text, posts in X manually, then taps "Track reply" (no post link needed; honor system). Link picker lists every video for the game (drafts + channel feed), least-used first; reply counter and link usage are per device (localStorage).
- Ideas on hold: Reddit posting log, best-time hint.

## Native video (planned, not built)
- YouTube blocks yt-dlp from GitHub-hosted runners (datacenter IPs). User's PC is often fully off, so a PC-side downloader at publish time won't work.
- X free accounts: max 140 s / 512 MB per video. Teaser for long videos: 30 s.
- GitHub release-asset downloads don't send CORS headers, so the page can't fetch them for the Web Share API; plan is to copy media into the Pages artifact at deploy time (same origin).
- Leading idea: user runs a PC script when exporting/scheduling videos; it uploads clips to Releases, and the cloud workflow matches them to YouTube uploads by duration once they go public.

## Cache busting
- iPhone home-screen apps can keep an old `index.html`/`app.js`. `check_feed.py` stamps `?v=<hash of app.js+style.css>` into `site/index.html` and writes `app_version` to `drafts.json`; `app.js` reloads once if they differ. Run `python scripts/check_feed.py` after editing the page so the stamp is updated (CI also does it).
- Keep `drafts.json` backward compatible when renaming fields, since a stale page may read new data before it reloads.

## Auto topics
- Titles shaped "Mini <Topic> <emoji / : / - / double space> …" create a topic automatically (stored in `data/state.json` → `topics`), e.g. "Mini Dallas 🏙️" → Dallas, #Dallas, Popular-posts search with min_faves 100. Known `games` in config match first. To customize an auto topic (handle, search, min_faves), move it from state.json into `config.json` → `games`.
- Reply log (`rk-reply-log` in localStorage, 90 days) records topic, text, link/video used, and time; entries can be deleted (also undoes the link usage count); the Reply tab shows today and last-7-days per topic.
