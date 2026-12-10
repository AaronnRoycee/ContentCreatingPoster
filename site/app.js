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

function cardHtml(d) {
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
      <button class="btn move-btn" data-video="${esc(d.id)}">${vDone ? "↩ Move back to To post" : "✓ Move to Done"}</button>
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
  return { view: h === "#done" ? "done" : h === "#reply" ? "reply" : "todo" };
}

function render() {
  const todo = data.drafts.filter((d) => !isVideoDone(d));
  const finished = data.drafts.filter(isVideoDone);
  const r = route();
  const active = r.view === "video" ? "" : r.view;
  tabs.innerHTML = `
    <a href="#todo" class="tab ${active === "todo" ? "active" : ""}">To post <span class="count">${todo.length}</span></a>
    <a href="#done" class="tab ${active === "done" ? "active" : ""}">Done <span class="count">${finished.length}</span></a>
    <a href="#reply" class="tab ${active === "reply" ? "active" : ""}">Reply</a>`;
  if (r.view === "video") {
    const d = data.drafts.find((x) => x.id === r.id);
    list.innerHTML = d
      ? `<a class="back" href="${isVideoDone(d) ? "#done" : "#todo"}">‹ Back</a>${cardHtml(d)}`
      : '<p class="empty">That video is no longer on the page (older than 30 days).</p><a class="back" href="#done">‹ Back</a>';
  } else if (r.view === "reply") {
    renderReply();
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

async function loadClip(name) {
  if (!fileCache.has(name)) {
    const r = await fetch(`media/${name}`);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    fileCache.set(name, new File([await r.blob()], name, { type: "video/mp4" }));
  }
  return fileCache.get(name);
}

async function shareVideo(btn) {
  const d = data.drafts.find((x) => x.id === btn.dataset.id);
  const name = clipName(d);
  const label = btn.textContent;
  const cached = fileCache.has(name);
  let file;
  try {
    if (!cached) btn.textContent = "Loading video…";
    file = await loadClip(name);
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
  if (old && now && reply.text.includes(old.link)) reply.text = reply.text.replace(old.link, now.link);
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

function suggestReply(next) {
  const cfg = data.reply;
  const g = cfg.games[reply.game];
  const video = reply.withLink && currentVideo(g);
  const canLink = Boolean(video);
  const pool = cfg.templates[canLink ? "link" : "no_link"];
  let idx = Number(localStorage.getItem(REPLY_IDX_KEY) || 0);
  if (next) localStorage.setItem(REPLY_IDX_KEY, String(++idx));
  reply.text = pool[idx % pool.length].replaceAll("{game}", g.name).replaceAll("{link}", canLink ? video.link : "");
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
      if (m.ok) (await m.json()).files.forEach((f) => mediaFiles.add(f));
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
