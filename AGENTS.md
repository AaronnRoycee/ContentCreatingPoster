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
- Reply tab: free X search links per game/topic, random non-repeating `reply_templates` (link / no_link; placeholders {game}, {title}, {link}). User copies the text, posts in X manually, then taps "Track reply" (no post link needed; honor system). Link picker lists every video for the game (drafts + channel feed), least-used first; reply counter and link usage are per device (localStorage).
- Ideas on hold: Reddit posting log, best-time hint.

## Native video
- YouTube blocks yt-dlp on GitHub-hosted runners, so `pc/prepare_media.py` runs on the user's PC via the "RK Poster - prepare videos" task (`pc/install_task.ps1`: wake at 5:45 / 6:45 + at log on, Interactive logon so no stored password; the user signs in with a PIN, which Task Scheduler can't use). Runs hidden with pythonw.exe. Use `C:\Program Files\Python311\python.exe` (has Pillow); tools from winget (yt-dlp 2026.11.23, FFmpeg 9.1, Deno 2.9.8) are found via `%LOCALAPPDATA%\Microsoft\WinGet`.
- For drafts from the last `media.days` (config), it downloads the Short (or a 30 s teaser of a long video: YouTube "most replayed" peak if available, else 10% in), renders `<id>_endcard.mp4` and `<id>_corner.mp4` (`pc/render.py`, Pillow graphics + ffmpeg), uploads them to the `media` GitHub release, deletes older clips, and dispatches the workflow with `redeploy=true`. It then polls `media/index.json` and re-dispatches if a queued run got replaced.
- The deploy job copies release clips into `site/media/` + writes `media/index.json` (same-origin so the Web Share API can fetch them). `site/media/` is gitignored.
- Token: fine-grained PAT (Contents + Actions read/write on this repo) in Windows Credential Manager, generic credential `RKPoster-GitHub`. Logs: `%LOCALAPPDATA%\RKPoster\logs\prepare.log`.
- iPhone share sheet: X keeps video + text; Reddit keeps the video only when no text is shared. X free accounts: max 140 s / 512 MB; end-card clips trim the source to 137 s.

## Cache busting
- iPhone home-screen apps can keep an old `index.html`/`app.js`. `check_feed.py` stamps `?v=<hash of app.js+style.css>` into `site/index.html` and writes `app_version` to `drafts.json`; `app.js` reloads once if they differ. Run `python scripts/check_feed.py` after editing the page so the stamp is updated (CI also does it).
- Keep `drafts.json` backward compatible when renaming fields, since a stale page may read new data before it reloads.

## Auto topics
- Titles shaped "Mini <Topic> <emoji / : / - / double space> …" create a topic automatically (stored in `data/state.json` → `topics`), e.g. "Mini Dallas 🏙️" → Dallas, #Dallas, Popular-posts search with min_faves 100. Known `games` in config match first. To customize an auto topic (handle, search, min_faves), move it from state.json into `config.json` → `games`.
- Reply log (`rk-reply-log` in localStorage, 90 days) records topic, text, link/video used, and time; entries can be deleted (also undoes the link usage count); the Reply tab shows today and last-7-days per topic.

## Library (full channel)
- `check_feed.py` builds `site/catalog.json` (all public videos as full drafts + views/duration/topic) from the YouTube Data API when the `YOUTUBE_API_KEY` secret is set, at most every `catalog_refresh_hours` (6). The catalog (~1 MB for 425 videos) is stored as `catalog.json` on the `media` release, not in git (`site/catalog.json` is gitignored); the workflow downloads it before the check and uploads it if it changed, and the deploy job copies it into Pages.
- Library tab: search/filter/sort (newest, most viewed, least recently shared), share tracking per device (`rk-lib-shared`), video detail page reuses the draft card.
- Clip requests: the phone stores a fine-grained token (Issues read/write) in localStorage and opens an issue titled `clip:<videoId>`. `pc/prepare_media.py` only acts on open issues created by the repo owner for videos in the catalog/drafts, makes clips, comments and closes the issue. Requested clips are kept `media.library_days` (3) after the issue closed, newest first, up to `media.library_max_mb` (300). The PC token needs Contents + Actions + Issues read/write.

## Studio (montages)
- Studio tab: templates `best` (1 topic, "Best of Mini X"), `tour` (1+ topics, "Mini Gaming Tour" or "Mini X Tour", "Mini X" labels), `top5` (#5→#1 by views); lengths 30/45/65/90/120 s (65 = TikTok Creator Rewards needs >60 s); paces fast/medium/relaxed/long/cinematic with clip-length ranges. `segmentPlan` in app.js mirrors `montage.segment_plan` in pc/montage.py; keep them in sync.
- Request = GitHub issue titled `montage: <title>` with a JSON settings block. `prepare_media.py` builds up to `media.montages_per_run` (2) per run via `pc/montage.py` (70% most-viewed / 30% random, most-replayed windows, skips moments in `%LOCALAPPDATA%\RKPoster\used_moments.json`), uploads `montage_<issue>.mp4`, `_silent.mp4`, `.json` meta to the media release, closes the issue. Kept `media.montage_days` (3), cap `media.montage_max_mb` (400).
- Text is added in one final pass (`add_text`): title near the top (y=110) once, "Mini <Game>" label near the bottom (y=1610) at the start and whenever the game changes, each clip's cleaned source title above the label, Top 5 badges per moment (fade after ~5 s), and a small "n/total" counter top-left for the whole clip (not in Top 5). Segments are encoded as high-quality intermediates first.
- Montages are ~3 Mbps (~20 MB per 65 s) with a `montage_<issue>.jpg` poster; the page uses preload="none" + poster and shows download % on share buttons (saving goes through the share sheet). Deploy copies montage files + meta + poster into `site/media`; `scripts/media_index.py` writes `media/index.json` with `files` and `montages`.

## AI (Gemini free tier)
- The page calls the Gemini API directly from the browser with a key stored per device (`rk-gemini-key`); `aiModel()` lists models and picks the newest non-preview `gemini-*-flash-lite` (else flash, else gemma), cached in `rk-gemini-model`. Free tier: ~500 requests/day for Flash-Lite; prompts may be used by Google, so only public info is sent.
- Reply game picker and AI title ideas both have a "✏️ New game (type it)" option for games not in the list yet (`replyGame()` returns a stand-in game with no videos; `reply.game === -1`).
- Features: Reply tab "✨ Write replies with AI" (paste an X post link: text/author/likes/media are read via api.fxtwitter.com, falling back to publish.x.com oEmbed, both CORS-enabled and free; the game picker auto-switches if the post mentions a game; link appended when the link toggle is on), AI tab (title ideas from top/recent titles per topic, "What's working" 30-day analysis with Studio suggestions), Studio "✨ AI captions".
- Not possible for free (checked Dec 2026): X API posting is pay-per-use; Reddit closed new Data API access on 2026-10-31 (public access ends March 2027); GitHub Models was retired 2026-07-30.
