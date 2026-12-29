const APP_VERSION = new URL(document.currentScript.src).searchParams.get("v");
const DONE_KEY = "rk-poster-done";
const done = new Set(JSON.parse(localStorage.getItem(DONE_KEY) || "[]"));
const saveDone = () => localStorage.setItem(DONE_KEY, JSON.stringify([...done]));
const tagOn = new Set();
const list = document.getElementById("list");
const tabs = document.getElementById("tabs");
let data = { drafts: [], timezone: "America/Chicago" };

const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

function toast(msg) {
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (t.hidden = true), 1600);
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const ta = Object.assign(document.createElement("textarea"), { value: text });
    document.body.append(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }
  toast("Copied");
}

function xTarget(d) {
  const tagged = d.x.mention && tagOn.has(d.id);
  const text = tagged ? d.x.text_tagged : d.x.text;
  return {
    key: `${d.id}:x`,
    group: "x",
    label: hasMedia(d) && d.x.video_text ? "X · link post" : "X",
    preview: text,
    open: tagged ? d.x.intent_url_tagged : d.x.intent_url,
    cls: "x",
    openLabel: "Post to X",
    copies: [["Copy", text]],
    toggle: d.x.mention ? { id: d.id, on: tagged, label: `Tag @${d.x.mention}` } : null,
  };
}

const mediaFiles = new Set();
const fileCache = new Map();
const endcardOn = (kind) => (localStorage.getItem(`rk-endcard-${kind}`) ?? (kind === "video" ? "1" : "0")) === "1";
const clipName = (d) => `${d.id}_${endcardOn(d.kind) ? "endcard" : "corner"}.mp4`;
const hasMedia = (d) => mediaFiles.has(`${d.id}_endcard.mp4`) && mediaFiles.has(`${d.id}_corner.mp4`);

function xVideoTarget(d) {
  const tagged = d.x.mention && tagOn.has(d.id);
  const text = tagged ? d.x.video_text_tagged : d.x.video_text;
  return {
    key: `${d.id}:xvideo`,
    group: "x",
    label: "X · video post",
    preview: text,
    share: "x",
    cls: "x",
    openLabel: "📤 Share video to X",
    copies: [["Copy text", text], ["Copy reply link", d.link]],
    toggle: d.x.mention ? { id: d.id, on: tagged, label: `Tag @${d.x.mention}` } : null,
    endcard: true,
    hint: "After posting, reply to your own post with your YouTube link (Copy reply link).",
  };
}

function targets(d) {
  const media = hasMedia(d) && d.x.video_text;
  return [
    ...(media ? [xVideoTarget(d)] : []),
    xTarget(d),
    ...d.reddit.map((r) => ({
      group: `reddit:${r.name}`,
      extraShare: media ? "reddit" : null,
      key: `${d.id}:reddit:${r.name}`,
      label: `Reddit · ${r.name}`,
      preview: `${r.title}\n${r.url}`,
      open: r.submit_url,
      cls: "reddit",
      openLabel: r.button,
      hint: r.hint,
      copies: [["Copy title", r.title], ["Copy link", r.url]],
    })),
  ];
}

const videoKey = (d) => `${d.id}:video`;
const isVideoDone = (d) => done.has(videoKey(d));
const short = (t) => (t.key.endsWith(":xvideo") ? "X video" : t.key.endsWith(":x") ? "X" : t.label.replace("Reddit · ", "").replace("My profile", "Profile"));

function fmtDate(iso) {
  return new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" }).format(new Date(iso));
}

function cardHtml(d, opts = {}) {
  const ts = targets(d);
  const vDone = isVideoDone(d);
  return `
  <article class="card">
    <a class="thumb" href="${esc(d.link)}" target="_blank" rel="noopener">
      <img src="${esc(d.thumbnail)}" alt="" loading="lazy">
      <span class="badge">${d.kind === "short" ? "SHORTS" : "VIDEO"}</span>
    </a>
    <div class="body">
      <div><div class="title">${esc(d.title)}</div><div class="meta">${d.game ? `${esc(d.game)} · ` : ""}${fmtDate(d.published)}</div></div>
      ${ts.map((t) => `
        <section class="target">
          <h3>${esc(t.label)} ${done.has(t.key) ? '<span class="ok">✓ Done</span>' : ""}</h3>
          <pre>${esc(t.preview)}</pre>
          ${t.toggle ? `<label class="tag-toggle"><input type="checkbox" data-tag="${esc(t.toggle.id)}" ${t.toggle.on ? "checked" : ""}> ${esc(t.toggle.label)} <span class="meta">(now and then, not every post)</span></label>` : ""}
          ${t.endcard ? `<label class="tag-toggle"><input type="checkbox" data-endcard="${esc(d.kind)}" ${endcardOn(d.kind) ? "checked" : ""}> End card (“${d.kind === "video" ? "Full video" : "More Shorts"} on YouTube”) <span class="meta">off = corner label</span></label>` : ""}
          ${t.hint ? `<div class="hint">${esc(t.hint)}</div>` : ""}
          <div class="row">
            ${t.share
              ? `<button class="btn ${t.cls}" data-share="${t.share}" data-id="${esc(d.id)}">${t.openLabel}</button>`
              : `<a class="btn ${t.cls}" href="${esc(t.open)}" target="_blank" rel="noopener">${t.openLabel}</a>`}
            ${t.extraShare ? `<button class="btn ${t.cls}" data-share="${t.extraShare}" data-id="${esc(d.id)}">📤 Share video</button>` : ""}
            ${t.endcard ? `<a class="btn" href="media/${esc(clipName(d))}" download>⬇ Save video</a>` : ""}
            ${t.copies.map(([l, v]) => `<button class="btn" data-copy="${esc(v)}">${l}</button>`).join("")}
            <button class="btn done-btn" data-done="${esc(t.key)}">${done.has(t.key) ? "Undo" : "Mark done"}</button>
          </div>
        </section>`).join("")}
      ${opts.library ? requestHtml(d) : `<button class="btn move-btn" data-video="${esc(d.id)}">${vDone ? "↩ Move back to To post" : "✓ Move to Done"}</button>`}
    </div>
  </article>`;
}

function rowHtml(d) {
  const posted = targets(d).filter((t) => done.has(t.key)).map(short);
  return `
  <a class="done-row" href="#v/${esc(d.id)}">
    <img src="${esc(d.thumbnail)}" alt="" loading="lazy">
    <div class="done-info">
      <div class="title clamp">${esc(d.title)}</div>
      <div class="meta">${d.kind === "short" ? "Shorts" : "Video"} · ${fmtDate(d.published)}</div>
      <div class="chips">${posted.length ? posted.map((p) => `<span class="chip">✓ ${esc(p)}</span>`).join("") : '<span class="meta">Not marked as posted</span>'}</div>
    </div>
    <span class="chev">›</span>
  </a>`;
}

function route() {
  const h = location.hash;
  if (h.startsWith("#v/")) return { view: "video", id: decodeURIComponent(h.slice(3)) };
  if (h.startsWith("#lib/")) return { view: "libvideo", id: decodeURIComponent(h.slice(5)) };
  return { view: { "#done": "done", "#reply": "reply", "#library": "library", "#studio": "studio" }[h] || "todo" };
}

function render() {
  const todo = data.drafts.filter((d) => !isVideoDone(d));
  const finished = data.drafts.filter(isVideoDone);
  const r = route();
  const active = r.view === "video" ? "" : r.view === "libvideo" ? "library" : r.view;
  tabs.innerHTML = `
    <a href="#todo" class="tab ${active === "todo" ? "active" : ""}">To post <span class="count">${todo.length}</span></a>
    <a href="#done" class="tab ${active === "done" ? "active" : ""}">Done <span class="count">${finished.length}</span></a>
    <a href="#reply" class="tab ${active === "reply" ? "active" : ""}">Reply</a>
    <a href="#library" class="tab ${active === "library" ? "active" : ""}">Library</a>
    <a href="#studio" class="tab ${active === "studio" ? "active" : ""}">Studio</a>`;
  if (r.view === "video") {
    const d = data.drafts.find((x) => x.id === r.id);
    list.innerHTML = d
      ? `<a class="back" href="${isVideoDone(d) ? "#done" : "#todo"}">‹ Back</a>${cardHtml(d)}`
      : '<p class="empty">That video is no longer on the page (older than 30 days).</p><a class="back" href="#done">‹ Back</a>';
  } else if (r.view === "reply") {
    renderReply();
  } else if (r.view === "library" || r.view === "libvideo") {
    renderLibrary(r);
  } else if (r.view === "studio") {
    renderStudio();
  } else if (r.view === "done") {
    list.innerHTML = finished.map(rowHtml).join("") || '<p class="empty">Nothing here yet. Videos move here when you tap "Move to Done" or mark every option done.</p>';
  } else {
    list.innerHTML = todo.map(cardHtml).join("") || `<p class="empty">${data.drafts.length ? "All caught up 🎉" : "No new videos yet. Drafts appear here after your next upload goes public."}</p>`;
  }
}

function autoMove(d) {
  const groups = new Map();
  for (const t of targets(d)) groups.set(t.group || t.key, (groups.get(t.group || t.key) || false) || done.has(t.key));
  if ([...groups.values()].every(Boolean)) done.add(videoKey(d));
}

async function loadClip(name, btn) {
  if (!fileCache.has(name)) {
    const r = await fetch(`media/${name}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const total = Number(r.headers.get("content-length")) || 0;
    const reader = r.body.getReader();
    const chunks = [];
    let received = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      chunks.push(value);
      received += value.length;
      if (btn) btn.textContent = total ? `Loading ${Math.floor((received / total) * 100)}%…` : `Loading ${(received / 1e6).toFixed(0)} MB…`;
    }
    fileCache.set(name, new File(chunks, name, { type: "video/mp4" }));
  }
  return fileCache.get(name);
}

async function shareVideo(btn) {
  const d = findVideo(btn.dataset.id);
  const name = clipName(d);
  const label = btn.textContent;
  const cached = fileCache.has(name);
  let file;
  try {
    if (!cached) btn.textContent = "Loading video…";
    file = await loadClip(name, btn);
  } catch (e) {
    btn.textContent = label;
    return toast("Could not load the video");
  }
  const tagged = d.x.mention && tagOn.has(d.id);
  const payload = btn.dataset.share === "x" ? { files: [file], text: tagged ? d.x.video_text_tagged : d.x.video_text } : { files: [file] };
  if (!navigator.canShare || !navigator.canShare({ files: [file] })) {
    btn.textContent = label;
    return toast("This browser can't share videos. Use Save video.");
  }
  try {
    await navigator.share(payload);
    btn.textContent = label;
  } catch (e) {
    btn.textContent = e.name === "NotAllowedError" ? "Ready, tap again to share" : label;
  }
}

list.addEventListener("click", (e) => {
  const sh = e.target.closest("[data-share]");
  if (sh) return shareVideo(sh);
  const c = e.target.closest("[data-copy]");
  if (c) return copy(c.dataset.copy);
  const t = e.target.closest("[data-done]");
  if (t) {
    const k = t.dataset.done;
    done.has(k) ? done.delete(k) : done.add(k);
    if (done.has(k)) recordShare(k.split(":")[0]);
    const d = data.drafts.find((x) => k.startsWith(`${x.id}:`));
    if (d && done.has(k)) autoMove(d);
    saveDone();
    return render();
  }
  const v = e.target.closest("[data-video]");
  if (v) {
    const d = data.drafts.find((x) => x.id === v.dataset.video);
    const wasDone = isVideoDone(d);
    wasDone ? done.delete(videoKey(d)) : done.add(videoKey(d));
    saveDone();
    toast(wasDone ? "Moved back to To post" : "Moved to Done");
    if (route().view === "todo") render();
    else location.hash = wasDone ? "#todo" : "#done";
  }
});
list.addEventListener("change", (e) => {
  if (e.target.dataset.endcard) {
    localStorage.setItem(`rk-endcard-${e.target.dataset.endcard}`, e.target.checked ? "1" : "0");
    return render();
  }
  const id = e.target.dataset.tag;
  if (!id) return;
  e.target.checked ? tagOn.add(id) : tagOn.delete(id);
  render();
});
window.addEventListener("hashchange", () => {
  render();
  window.scrollTo(0, 0);
});

const REPO = "AaronnRoycee/ContentCreatingPoster";
const TOKEN_KEY = "rk-gh-token";
const SHARED_KEY = "rk-lib-shared";
const lib = { catalog: null, loading: false, q: "", topic: "all", type: "all", sort: "newest", limit: 30, requests: new Set() };
const sharedMap = () => JSON.parse(localStorage.getItem(SHARED_KEY) || "{}");
const findVideo = (id) => data.drafts.find((x) => x.id === id) || lib.catalog?.videos.find((x) => x.id === id);
const compact = (n) => new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);
const topicOf = (v) => v.topic || v.game || "Other";

function recordShare(id) {
  const m = sharedMap();
  m[id] = { count: (m[id]?.count || 0) + 1, last: new Date().toISOString() };
  localStorage.setItem(SHARED_KEY, JSON.stringify(m));
}

function sharedLabel(id) {
  const u = sharedMap()[id];
  if (!u) return '<span class="meta">Never shared</span>';
  const day = new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric" }).format(new Date(u.last));
  return `<span class="chip">Shared ${u.count}× · ${day}</span>`;
}

function gh(path, options = {}) {
  const token = localStorage.getItem(TOKEN_KEY);
  return fetch(`https://api.github.com/repos/${REPO}${path}`, {
    ...options,
    headers: { Accept: "application/vnd.github+json", ...(token ? { Authorization: `Bearer ${token}` } : {}), ...(options.headers || {}) },
  });
}

async function loadRequests() {
  try {
    const r = await gh(`/issues?state=open&creator=${REPO.split("/")[0]}&per_page=100`);
    if (!r.ok) return;
    const issues = await r.json();
    lib.requests = new Set(issues.filter((i) => i.title.startsWith("clip:")).map((i) => i.title.slice(5).trim()));
    lib.montageRequests = issues.filter((i) => i.title.startsWith("montage:")).map((i) => {
      let settings = {};
      try {
        const body = i.body || "";
        settings = JSON.parse(body.slice(body.indexOf("{"), body.lastIndexOf("}") + 1));
      } catch {}
      return { number: i.number, title: i.title.slice(8).trim(), settings };
    });
    if (["library", "libvideo", "studio"].includes(route().view)) render();
  } catch {}
}

async function loadCatalog() {
  if (lib.catalog || lib.loading) return;
  lib.loading = true;
  try {
    const r = await fetch(`catalog.json?t=${Date.now()}`, { cache: "no-store" });
    lib.catalog = r.ok ? await r.json() : { videos: [] };
  } catch {
    lib.catalog = { videos: [] };
  }
  lib.loading = false;
  loadRequests();
  if (["library", "libvideo", "studio"].includes(route().view)) render();
}

function requestHtml(d) {
  if (hasMedia(d)) return '<div class="hint ok">✅ Video clip ready: use the X · video post section above.</div>';
  if (lib.requests.has(d.id)) return '<div class="hint">⏳ Clip requested. It will be ready after the next morning run (5:45 / 6:45 AM) or when you sign in to your PC.</div>';
  if (!localStorage.getItem(TOKEN_KEY)) return '<div class="hint">To request a video clip of this video, set up clip requests at the top of the Library tab.</div>';
  return `<button class="btn move-btn" data-request="${esc(d.id)}">📹 Request video clip</button>
    <div class="meta">Ready after the next morning run or when you sign in to your PC. Kept for 3 days.</div>`;
}

function libRowHtml(v) {
  const status = hasMedia(v) ? '<span class="chip">✅ Clip ready</span>' : lib.requests.has(v.id) ? '<span class="chip warn">⏳ Requested</span>' : "";
  const date = new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric", year: "numeric" }).format(new Date(v.published));
  return `
  <a class="done-row" href="#lib/${esc(v.id)}">
    <img src="${esc(v.thumbnail)}" alt="" loading="lazy">
    <div class="done-info">
      <div class="title clamp">${esc(v.title)}</div>
      <div class="meta">${v.kind === "short" ? "📱 Short" : "🎬 Video"} · ${compact(v.views || 0)} views · ${date}</div>
      <div class="chips">${sharedLabel(v.id)}${status}</div>
    </div>
    <span class="chev">›</span>
  </a>`;
}

function filteredLibrary() {
  const q = lib.q.trim().toLowerCase();
  const shared = sharedMap();
  const items = lib.catalog.videos.filter((v) =>
    (lib.topic === "all" || topicOf(v) === lib.topic) &&
    (lib.type === "all" || v.kind === lib.type) &&
    (!q || v.title.toLowerCase().includes(q)));
  const sorters = {
    newest: (a, b) => b.published.localeCompare(a.published),
    oldest: (a, b) => a.published.localeCompare(b.published),
    views: (a, b) => (b.views || 0) - (a.views || 0),
    shared: (a, b) => (shared[a.id]?.last || "").localeCompare(shared[b.id]?.last || "") || b.published.localeCompare(a.published),
  };
  return items.sort(sorters[lib.sort]);
}

function tokenHtml() {
  const set = Boolean(localStorage.getItem(TOKEN_KEY));
  return `
  <details class="stats card body" ${set ? "" : "open"}>
    <summary>⚙️ Clip requests: ${set ? '<span class="ok">set up</span>' : "not set up"}</summary>
    ${set
      ? '<button class="btn done-btn small" id="tokenRemove">Remove token from this device</button>'
      : `<div class="meta">Paste your phone GitHub token (Issues: Read and write on ContentCreatingPoster). It stays on this device only.</div>
         <input id="tokenInput" class="field" type="password" autocomplete="off" placeholder="github_pat_…">
         <button class="btn track-btn" id="tokenSave">Save token</button>`}
  </details>`;
}

function libListHtml(items) {
  const rows = items.slice(0, lib.limit).map(libRowHtml).join("");
  const more = items.length > lib.limit ? `<button class="btn move-btn" id="libMore">Show more (${items.length - lib.limit} left)</button>` : "";
  return rows + more || '<p class="empty">No videos match.</p>';
}

function renderLibrary(r) {
  if (!lib.catalog) {
    list.innerHTML = '<p class="empty">Loading your videos…</p>';
    return loadCatalog();
  }
  if (r.view === "libvideo") {
    const v = findVideo(r.id);
    list.innerHTML = v ? `<a class="back" href="#library">‹ Back to Library</a>${cardHtml(v, { library: true })}` : '<p class="empty">Video not found.</p><a class="back" href="#library">‹ Back</a>';
    return;
  }
  if (!lib.catalog.videos.length) {
    list.innerHTML = `${tokenHtml()}<p class="empty">Your full video list isn't available yet. It appears once the YouTube API key is set up.</p>`;
    return;
  }
  const topics = [...new Set(lib.catalog.videos.map(topicOf))].sort((a, b) => (a === "Other") - (b === "Other") || a.localeCompare(b));
  const items = filteredLibrary();
  const updated = lib.catalog.updated_at
    ? ` · list updated ${new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(lib.catalog.updated_at))}`
    : "";
  const opts = (pairs, current) => pairs.map(([v, l]) => `<option value="${v}" ${v === current ? "selected" : ""}>${l}</option>`).join("");
  list.innerHTML = `
    ${tokenHtml()}
    <section class="card body lib-filters">
      <input id="libSearch" class="field" type="search" placeholder="Search ${lib.catalog.videos.length} videos" value="${esc(lib.q)}">
      <div class="row">
        <select id="libTopic" class="field">${opts([["all", "All games / topics"], ...topics.map((t) => [esc(t), esc(t)])], lib.topic === "all" ? "all" : esc(lib.topic))}</select>
        <select id="libType" class="field">${opts([["all", "Shorts + Videos"], ["short", "Shorts"], ["video", "Videos"]], lib.type)}</select>
      </div>
      <select id="libSort" class="field">${opts([["newest", "Newest first"], ["views", "Most viewed"], ["shared", "Least recently shared"], ["oldest", "Oldest first"]], lib.sort)}</select>
      <div class="meta">${items.length} videos${updated}</div>
    </section>
    <div id="libList">${libListHtml(items)}</div>`;
}

list.addEventListener("input", (e) => {
  if (e.target.id !== "libSearch") return;
  lib.q = e.target.value;
  lib.limit = 30;
  document.getElementById("libList").innerHTML = libListHtml(filteredLibrary());
});
list.addEventListener("change", (e) => {
  const key = { libTopic: "topic", libType: "type", libSort: "sort" }[e.target.id];
  if (!key) return;
  lib[key] = e.target.value;
  lib.limit = 30;
  render();
});
list.addEventListener("click", async (e) => {
  if (e.target.id === "libMore") {
    lib.limit += 30;
    document.getElementById("libList").innerHTML = libListHtml(filteredLibrary());
  } else if (e.target.id === "tokenSave") {
    const value = document.getElementById("tokenInput").value.trim();
    if (!value) return toast("Paste the token first");
    localStorage.setItem(TOKEN_KEY, value);
    const r = await gh("/issues?state=open&per_page=1");
    if (!r.ok) {
      localStorage.removeItem(TOKEN_KEY);
      return toast(`Token didn't work (${r.status})`);
    }
    toast("Clip requests set up ✓");
    loadRequests();
    render();
  } else if (e.target.id === "tokenRemove") {
    localStorage.removeItem(TOKEN_KEY);
    render();
  } else if (e.target.closest("[data-request]")) {
    const btn = e.target.closest("[data-request]");
    const v = findVideo(btn.dataset.request);
    btn.disabled = true;
    btn.textContent = "Sending request…";
    const r = await gh("/issues", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: `clip:${v.id}`,
        body: `Clip request from RK Poster for:\n${v.title}\n${v.link}\n\nThe PC picks this up on its next run and closes this issue when the clip is ready.`,
      }),
    });
    if (!r.ok) {
      btn.disabled = false;
      btn.textContent = "📹 Request video clip";
      return toast(r.status === 401 || r.status === 403 ? "Token problem: set it up again" : `Request failed (${r.status})`);
    }
    lib.requests.add(v.id);
    toast("Clip requested ✓");
    render();
  }
});

const OUTRO_SECONDS = 2.6;
const MAX_SEGMENTS = 40;
const PACES = {
  fast: [1.5, 2.5, 2, "⚡ Fast (~2 s clips)"],
  medium: [3, 5, 4, "Medium (~4 s clips)"],
  relaxed: [6, 8, 7, "Relaxed (~6–8 s clips)"],
  long: [12, 15, 13.5, "Long (~12–15 s clips)"],
  cinematic: [20, 30, 25, "🎬 Cinematic (~20–30 s clips)"],
};
const LENGTHS = [[30, "30 s"], [45, "45 s"], [65, "TikTok Rewards (~65 s)"], [90, "90 s"], [120, "2 min"]];
const TEMPLATES = [
  ["best", "Best of [Game]", "One game, its best moments"],
  ["tour", "Mini Gaming Tour", "1+ games, labeled"],
  ["top5", "Top 5 moments", "#5 → #1 countdown"],
];
const studio = { template: "best", topics: [], length: 65, pace: "long", title: "", titleEdited: false, sending: false };
let montages = [];

function segmentPlan(s) {
  const content = s.length - OUTRO_SECONDS;
  if (s.template === "top5") return { n: 5, clip: content / 5 };
  const [low, high, target] = PACES[s.pace];
  const fewest = Math.max(1, Math.ceil(content / high));
  const most = Math.max(fewest, Math.floor(content / low));
  let n = Math.min(Math.max(Math.round(content / target), fewest), most);
  if (s.template === "tour") n = Math.min(Math.max(n, s.topics.length), most);
  n = Math.min(n, MAX_SEGMENTS);
  return { n, clip: content / n };
}

function defaultTitle(s) {
  const names = s.topics.map((t) => `Mini ${t}`);
  if (s.template === "best") return names[0] ? `Best of ${names[0]}` : "Best of Mini Gaming";
  if (s.template === "top5") return `Top 5 Mini ${s.topics.length ? s.topics.join(" & ") : "Gaming"} Moments`;
  return s.topics.length === 1 ? `Mini ${s.topics[0]} Tour` : "Mini Gaming Tour";
}

function studioCheck() {
  const s = studio;
  const { n, clip } = segmentPlan(s);
  const pool = lib.catalog.videos.filter((v) => s.topics.includes(topicOf(v)) && (v.duration || 0) >= clip + 1);
  const problems = [];
  if (s.template === "best" && s.topics.length !== 1) problems.push("Pick exactly 1 game for Best of.");
  if (s.template === "tour" && !s.topics.length) problems.push("Pick at least 1 game for a tour.");
  if (s.template === "top5" && !s.topics.length) problems.push("Pick at least 1 game.");
  if (s.topics.length && pool.length < n) problems.push(`Only ${pool.length} ${pool.length === 1 ? "video is" : "videos are"} long enough for ${clip.toFixed(0)}-second clips (${n} needed). Try a faster pace, a shorter length, or more games.`);
  if (s.template === "tour" && s.topics.length > n) problems.push(`Only ${n} ${n === 1 ? "clip fits" : "clips fit"} at this pace, so not every game can appear. Pick a faster pace or a longer video.`);
  for (const t of s.topics) {
    if (s.template === "tour" && !pool.some((v) => topicOf(v) === t)) problems.push(`No ${t} videos are long enough for this pace.`);
  }
  return { n, clip, pool: pool.length, problems };
}

function montageCard(m) {
  const created = m.created ? new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(m.created)) : "";
  return `
  <article class="card body montage">
    <div class="title">${esc(m.title)}</div>
    <div class="meta">${esc(TEMPLATES.find((t) => t[0] === m.template)?.[1] || m.template)} · ${Math.round(m.length)} s · ${m.clips} clips · ${esc(m.topics.join(", "))}${created ? ` · made ${created}` : ""}</div>
    <video src="media/${esc(m.files.audio)}" ${m.files.poster ? `poster="media/${esc(m.files.poster)}"` : ""} controls playsinline preload="none"></video>
    <div class="row">
      <button class="btn reddit" data-share-file="${esc(m.files.audio)}">📤 Share / Save (game audio)</button>
      <button class="btn reddit" data-share-file="${esc(m.files.silent)}">📤 Share / Save (silent, add music)</button>
    </div>
    <div class="meta">In the share sheet, tap <b>Save Video</b> to keep it in Photos, or pick TikTok / Instagram to post.</div>
    <button class="btn" data-copy="${esc(m.caption)}">Copy caption</button>
  </article>`;
}

function renderStudio() {
  if (!lib.catalog) {
    list.innerHTML = '<p class="empty">Loading your videos…</p>';
    return loadCatalog();
  }
  if (!lib.catalog.videos.length) {
    list.innerHTML = '<p class="empty">Your full video list isn\'t available yet.</p>';
    return;
  }
  if (!studio.titleEdited) studio.title = defaultTitle(studio);
  const counts = {};
  for (const v of lib.catalog.videos) counts[topicOf(v)] = (counts[topicOf(v)] || 0) + 1;
  const topics = Object.keys(counts).sort((a, b) => (a === "Other") - (b === "Other") || counts[b] - counts[a]);
  const check = studioCheck();
  const ready = montages.filter((m) => mediaFiles.has(m.files.audio));
  const queued = lib.montageRequests || [];
  const token = Boolean(localStorage.getItem(TOKEN_KEY));
  list.innerHTML = `
    ${token ? "" : tokenHtml()}
    <section class="card body studio">
      <h2>🎬 Create a video</h2>
      <div class="meta">Template</div>
      <div class="row">${TEMPLATES.map(([id, name, sub]) => `<button class="btn tpl ${studio.template === id ? "active" : ""}" data-template="${id}"><b>${name}</b><span class="meta">${sub}</span></button>`).join("")}</div>
      <div class="meta">Games / topics ${studio.template === "best" ? "(pick 1)" : "(pick 1+)"}</div>
      <div class="chips topic-chips">${topics.map((t) => `<button class="chip pick ${studio.topics.includes(t) ? "on" : ""}" data-topic="${esc(t)}">${esc(t)} <span class="meta">${counts[t]}</span></button>`).join("")}</div>
      <div class="row">
        <label class="meta grow">Length<select id="stLength" class="field">${LENGTHS.map(([v, l]) => `<option value="${v}" ${v === studio.length ? "selected" : ""}>${l}</option>`).join("")}</select></label>
        <label class="meta grow">Pace<select id="stPace" class="field" ${studio.template === "top5" ? "disabled" : ""}>${Object.entries(PACES).map(([k, p]) => `<option value="${k}" ${k === studio.pace ? "selected" : ""}>${p[3]}</option>`).join("")}</select></label>
      </div>
      <label class="meta">Title on screen<input id="stTitle" class="field" maxlength="60" value="${esc(studio.title)}"></label>
      <div class="hint ${check.problems.length ? "" : "ok"}">${check.problems.length ? check.problems.map(esc).join("<br>") : `✓ ${check.n} ${check.n === 1 ? "clip" : "clips"} of ~${check.clip.toFixed(1)} s · ${check.pool} ${check.pool === 1 ? "video" : "videos"} to pick from`}</div>
      <button class="btn track-btn" id="stCreate" ${check.problems.length || !token || studio.sending ? "disabled" : ""}>${studio.sending ? "Sending…" : "Create video"}</button>
      <div class="meta">Built on your PC at the next morning run (5:45 / 6:45 AM) or when you sign in, up to 2 per run. Kept for 3 days.</div>
    </section>
    ${queued.length ? `<section class="card body"><h2>⏳ Queued</h2>${queued.map((q) => `<div class="queued"><b>${esc(q.settings.title || q.title)}</b><div class="meta">${esc(TEMPLATES.find((t) => t[0] === q.settings.template)?.[1] || "")} · ${q.settings.length} s · ${esc((q.settings.topics || []).join(", "))}</div></div>`).join("")}</section>` : ""}
    ${ready.length ? `<h2 class="section-title">✅ Ready</h2>${ready.map(montageCard).join("")}` : ""}`;
}

async function shareFile(btn) {
  const name = btn.dataset.shareFile;
  const label = btn.textContent;
  let file;
  try {
    if (!fileCache.has(name)) btn.textContent = "Loading video…";
    file = await loadClip(name, btn);
  } catch {
    btn.textContent = label;
    return toast("Could not load the video");
  }
  if (!navigator.canShare || !navigator.canShare({ files: [file] })) {
    btn.textContent = label;
    return toast("This browser can't share videos. Use Save.");
  }
  try {
    await navigator.share({ files: [file] });
    btn.textContent = label;
  } catch (e) {
    btn.textContent = e.name === "NotAllowedError" ? "Ready, tap again to share" : label;
  }
}

list.addEventListener("click", async (e) => {
  const tpl = e.target.closest("[data-template]");
  const topic = e.target.closest("[data-topic]");
  const share = e.target.closest("[data-share-file]");
  if (share) return shareFile(share);
  if (tpl) {
    studio.template = tpl.dataset.template;
    if (studio.template === "best") studio.topics = studio.topics.slice(0, 1);
    return render();
  }
  if (topic) {
    const t = topic.dataset.topic;
    if (studio.template === "best") studio.topics = studio.topics[0] === t ? [] : [t];
    else studio.topics = studio.topics.includes(t) ? studio.topics.filter((x) => x !== t) : [...studio.topics, t];
    return render();
  }
  if (e.target.id !== "stCreate") return;
  const settings = { template: studio.template, topics: studio.topics, length: studio.length, pace: studio.template === "top5" ? "top5" : studio.pace, title: studio.title.trim() || defaultTitle(studio) };
  studio.sending = true;
  render();
  const r = await gh("/issues", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title: `montage: ${settings.title}`, body: `Studio request from RK Poster. The PC builds it on its next run.\n\n\`\`\`json\n${JSON.stringify(settings, null, 2)}\n\`\`\`` }),
  });
  studio.sending = false;
  if (!r.ok) {
    render();
    return toast(r.status === 401 || r.status === 403 ? "Token problem: set it up again in Library" : `Request failed (${r.status})`);
  }
  const issue = await r.json();
  lib.montageRequests = [...(lib.montageRequests || []), { number: issue.number, title: issue.title, settings }];
  studio.titleEdited = false;
  toast("Video requested ✓");
  render();
});
list.addEventListener("change", (e) => {
  if (e.target.id === "stLength") studio.length = Number(e.target.value);
  else if (e.target.id === "stPace") studio.pace = e.target.value;
  else return;
  render();
});
list.addEventListener("input", (e) => {
  if (e.target.id !== "stTitle") return;
  studio.title = e.target.value;
  studio.titleEdited = true;
});

const REPLY_IDX_KEY = "rk-reply-idx";
const USED_KEY = "rk-reply-used";
const reply = { game: 0, withLink: false, text: "", videoId: "" };
const usedMap = () => JSON.parse(localStorage.getItem(USED_KEY) || "{}");
const usedCount = (id) => usedMap()[id]?.count || 0;

function markUsed(id) {
  const m = usedMap();
  m[id] = { count: (m[id]?.count || 0) + 1, last: new Date().toISOString() };
  localStorage.setItem(USED_KEY, JSON.stringify(m));
}

function usageLabel(id) {
  const u = usedMap()[id];
  if (!u) return "Never used in a reply";
  const day = new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric" }).format(new Date(u.last));
  return `Used ${u.count}× · last ${day}`;
}

const kindLabel = (v) => (v?.kind === "short" ? "📱 Short" : v?.kind === "video" ? "🎬 Video" : "");

function videoOrder(g) {
  return [...g.videos].sort((a, b) => usedCount(a.id) - usedCount(b.id) || b.published.localeCompare(a.published));
}

const currentVideo = (g) => g.videos.find((v) => v.id === reply.videoId);

function chooseVideo(g, different) {
  const order = videoOrder(g);
  if (!order.length) return (reply.videoId = "");
  const i = order.findIndex((v) => v.id === reply.videoId);
  reply.videoId = (different && i >= 0 ? order[(i + 1) % order.length] : order[0]).id;
}

function swapVideo(g, newId) {
  const old = currentVideo(g);
  reply.videoId = newId;
  const now = currentVideo(g);
  if (old && now && reply.text.includes(old.link) && !reply.text.includes(shortTitle(old, g.name))) reply.text = reply.text.replace(old.link, now.link);
  else suggestReply(false);
}

const LOG_KEY = "rk-reply-log";
const dayOf = (d) => new Intl.DateTimeFormat("en-CA", { timeZone: data.timezone }).format(new Date(d));
const replyLog = () => JSON.parse(localStorage.getItem(LOG_KEY) || "[]");
const repliesToday = () => replyLog().filter((e) => dayOf(e.t) === dayOf(Date.now())).length;

function logReply(entry) {
  const cutoff = Date.now() - 90 * 864e5;
  const log = replyLog().filter((e) => new Date(e.t) >= cutoff);
  log.push({ id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`, t: new Date().toISOString(), ...entry });
  localStorage.setItem(LOG_KEY, JSON.stringify(log));
}

function deleteReply(id) {
  const log = replyLog();
  const entry = log.find((e) => e.id === id);
  if (!entry) return;
  if (entry.link && entry.videoId) {
    const m = usedMap();
    if (m[entry.videoId] && --m[entry.videoId].count <= 0) delete m[entry.videoId];
    localStorage.setItem(USED_KEY, JSON.stringify(m));
  }
  localStorage.setItem(LOG_KEY, JSON.stringify(log.filter((e) => e.id !== id)));
}

function historyHtml() {
  const log = replyLog().filter((e) => e.text).reverse();
  if (!log.length) return "";
  const fmt = new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  return `
  <section class="card body">
    <details class="stats">
      <summary>Tracked replies · <b>${log.length}</b></summary>
      ${log.slice(0, 30).map((e) => `
        <div class="history-item">
          <div class="meta">${fmt.format(new Date(e.t))} · ${esc(e.topic || "Untracked")}${e.link ? ' · <span class="ok">🔗 link</span>' : ""}</div>
          <div class="history-text">${esc(e.text)}</div>
          <button class="btn done-btn small" data-del-reply="${esc(e.id)}">Delete</button>
        </div>`).join("")}
    </details>
  </section>`;
}

function migrateOldCounts() {
  const log = replyLog();
  for (const k of Object.keys(localStorage).filter((k) => /^rk-replies-\d{4}-\d{2}-\d{2}$/.test(k))) {
    const day = k.slice(11);
    for (let i = 0; i < Number(localStorage.getItem(k)); i++) log.push({ t: `${day}T18:00:00Z`, topic: null, link: false });
    localStorage.removeItem(k);
  }
  localStorage.setItem(LOG_KEY, JSON.stringify(log));
}

function countBy(entries) {
  const m = {};
  for (const e of entries) m[e.topic || "Untracked"] = (m[e.topic || "Untracked"] || 0) + 1;
  return Object.entries(m).sort((a, b) => b[1] - a[1]);
}

function statsHtml(goal) {
  const log = replyLog();
  const today = dayOf(Date.now());
  const todays = log.filter((e) => dayOf(e.t) === today);
  const chips = (entries) => countBy(entries).map(([t, n]) => `<span class="chip">${esc(t)} ${n}</span>`).join("") || '<span class="meta">None yet</span>';
  const days = [...Array(7)].map((_, i) => dayOf(Date.now() - i * 864e5));
  const week = log.filter((e) => days.includes(dayOf(e.t)));
  const fmtDay = (d) => new Intl.DateTimeFormat("en-US", { timeZone: "UTC", weekday: "short", month: "short", day: "numeric" }).format(new Date(`${d}T12:00:00Z`));
  return `
    <div class="reply-count">Replies today: <b>${todays.length}</b> / ${goal} <span class="meta">· quality beats quantity</span></div>
    <div class="chips">${chips(todays)}</div>
    <details class="stats">
      <summary>Reply stats · last 7 days: <b>${week.length}</b></summary>
      <div class="meta">By game / topic</div>
      <div class="chips">${chips(week)}</div>
      <table>${days.map((d) => {
        const e = log.filter((x) => dayOf(x.t) === d);
        return `<tr><td>${fmtDay(d)}</td><td><b>${e.length}</b></td><td class="meta">${countBy(e).map(([t, n]) => `${esc(t)} ${n}`).join(" · ")}</td></tr>`;
      }).join("")}</table>
      <div class="meta">Saved on this device only.</div>
    </details>`;
}

function pickTemplate(kind, pool) {
  const key = `rk-reply-recent-${kind}`;
  let recent = JSON.parse(localStorage.getItem(key) || "[]").filter((i) => i < pool.length);
  let choices = pool.map((_, i) => i).filter((i) => !recent.includes(i));
  if (!choices.length) choices = pool.map((_, i) => i);
  const pick = choices[Math.floor(Math.random() * choices.length)];
  recent = [...recent, pick].slice(-Math.max(1, Math.min(8, pool.length - 1)));
  localStorage.setItem(key, JSON.stringify(recent));
  return pick;
}

function shortTitle(video, game) {
  return video.title
    .replace(new RegExp(`^\\s*mini\\s+${game.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*[:\\-|]?\\s*`, "i"), "")
    .replace(/[\[(][^\])]*tilt[^\])]*[\])]/gi, "")
    .replace(/\s+/g, " ")
    .trim();
}

function suggestReply(next) {
  const cfg = data.reply;
  const g = cfg.games[reply.game];
  const video = reply.withLink && currentVideo(g);
  const kind = video ? "link" : "no_link";
  const pool = cfg.templates[kind];
  if (next || reply.tplKind !== kind || reply.tpl == null || reply.tpl >= pool.length) {
    reply.tpl = pickTemplate(kind, pool);
    reply.tplKind = kind;
  }
  reply.text = pool[reply.tpl]
    .replaceAll("{game}", g.name)
    .replaceAll("{title}", video ? shortTitle(video, g.name) : "")
    .replaceAll("{link}", video ? video.link : "");
}

function renderReply() {
  const cfg = data.reply;
  if (!cfg || !cfg.games.length) {
    list.innerHTML = '<p class="empty">No games set up for replies yet.</p>';
    return;
  }
  const g = cfg.games[reply.game];
  if (!reply.text) suggestReply(false);
  list.innerHTML = `
  <section class="card body">
    ${statsHtml(cfg.daily_goal)}
  </section>
  <section class="card body">
    <h2>1 · Find a post</h2>
    <p class="meta">Reply early to official posts and to popular posts about your games and topics. New topics from your titles (like "Mini Dallas") are added automatically.</p>
    ${cfg.games.map((x) => `
      <div class="game-block">
        <div class="title">${esc(x.name)}</div>
        <div class="row">${x.searches.map((s) => `<a class="btn x" href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.label)}</a>`).join("")}</div>
      </div>`).join("")}
  </section>
  <section class="card body">
    <h2>2 · Write your reply</h2>
    <p class="meta">Pick the game/topic, copy the reply and post it in X, then tap Track reply.</p>
    <label class="meta">Game / topic
      <select id="replyGame" class="field">${cfg.games.map((x, i) => `<option value="${i}" ${i === reply.game ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select>
    </label>
    <label class="tag-toggle"><input type="checkbox" id="replyLink" ${reply.withLink && g.videos.length ? "checked" : ""} ${g.videos.length ? "" : "disabled"}>
      Include a link to one of my ${esc(g.name)} videos ${g.videos.length ? "" : '<span class="meta">(no videos found yet)</span>'}</label>
    ${reply.withLink && currentVideo(g) ? `
      <select id="replyVideo" class="field">${videoOrder(g).map((v) => `<option value="${esc(v.id)}" ${v.id === reply.videoId ? "selected" : ""}>${usedCount(v.id) ? `✓${usedCount(v.id)}× ` : "🆕 "}${kindLabel(v) ? `${kindLabel(v)} · ` : ""}${esc(v.title)}</option>`).join("")}</select>
      <div class="row video-pick">
        <span>${kindLabel(currentVideo(g)) ? `<span class="kind kind-${currentVideo(g).kind}">${kindLabel(currentVideo(g))}</span> ` : ""}<span class="${usedCount(reply.videoId) ? "hint" : "ok"}">${esc(usageLabel(reply.videoId))}</span></span>
        <button class="btn" id="replyNextVideo">🔀 Different video</button>
      </div>` : ""}
    <div class="hint">Use links sparingly. X shows link replies to fewer people, and the same reply over and over can get flagged as spam.</div>
    <textarea id="replyText" class="field" rows="4">${esc(reply.text)}</textarea>
    <div class="row">
      <button class="btn" id="replyShuffle">🔀 New suggestion</button>
      <button class="btn" data-copy-reply>Copy text</button>
    </div>
    <button class="btn track-btn" id="replyTrack">✓ Track reply</button>
  </section>
  ${historyHtml()}`;
}

list.addEventListener("input", (e) => {
  if (e.target.id === "replyText") reply.text = e.target.value;
});
list.addEventListener("change", (e) => {
  if (e.target.id === "replyGame") {
    reply.game = Number(e.target.value);
    const g = data.reply.games[reply.game];
    if (!g.videos.length) reply.withLink = false;
    chooseVideo(g, false);
    suggestReply(false);
    renderReply();
  } else if (e.target.id === "replyLink") {
    reply.withLink = e.target.checked;
    if (reply.withLink && !currentVideo(data.reply.games[reply.game])) chooseVideo(data.reply.games[reply.game], false);
    suggestReply(false);
    renderReply();
  } else if (e.target.id === "replyVideo") {
    swapVideo(data.reply.games[reply.game], e.target.value);
    renderReply();
  }
});
list.addEventListener("click", (e) => {
  if (e.target.id === "replyNextVideo") {
    const g = data.reply.games[reply.game];
    const before = reply.videoId;
    chooseVideo(g, true);
    const next = reply.videoId;
    reply.videoId = before;
    swapVideo(g, next);
    renderReply();
  } else if (e.target.id === "replyShuffle") {
    suggestReply(true);
    renderReply();
  } else if (e.target.closest("[data-copy-reply]")) {
    copy(reply.text);
  } else if (e.target.id === "replyTrack") {
    const g = data.reply.games[reply.game];
    const v = currentVideo(g);
    const text = reply.text.trim();
    if (!text) return toast("Write a reply first");
    const linked = Boolean(v && text.includes(v.link));
    if (linked) markUsed(v.id);
    logReply({ topic: g.name, link: linked, text, videoId: linked ? v.id : null, url: linked ? v.link : null });
    toast("Reply tracked ✓");
    suggestReply(true);
    renderReply();
  } else if (e.target.closest("[data-del-reply]")) {
    deleteReply(e.target.closest("[data-del-reply]").dataset.delReply);
    toast("Deleted");
    renderReply();
  }
});

async function load() {
  try {
    const r = await fetch(`drafts.json?t=${Date.now()}`, { cache: "no-store" });
    data = await r.json();
    try {
      const m = await fetch(`media/index.json?t=${Date.now()}`, { cache: "no-store" });
      mediaFiles.clear();
      if (m.ok) {
        const index = await m.json();
        index.files.forEach((f) => mediaFiles.add(f));
        montages = index.montages || [];
      }
    } catch {}
    if (data.app_version && data.app_version !== APP_VERSION && sessionStorage.getItem("rk-reloaded") !== data.app_version) {
      sessionStorage.setItem("rk-reloaded", data.app_version);
      location.replace(`./?v=${data.app_version}${location.hash}`);
      return;
    }
    data.drafts.forEach(autoMove);
    migrateOldCounts();
    saveDone();
  } catch {
    list.innerHTML = '<p class="empty">Could not load drafts. Pull to refresh.</p>';
    return;
  }
  render();
}
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
load();
