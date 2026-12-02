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
    label: "X",
    preview: text,
    open: tagged ? d.x.intent_url_tagged : d.x.intent_url,
    cls: "x",
    openLabel: "Post to X",
    copies: [["Copy", text]],
    toggle: d.x.mention ? { id: d.id, on: tagged, label: `Tag @${d.x.mention}` } : null,
  };
}

function targets(d) {
  return [
    xTarget(d),
    ...d.reddit.map((r) => ({
      key: `${d.id}:reddit:${r.name}`,
      label: `Reddit · ${r.name}`,
      preview: `${r.title}\n${r.url}`,
      open: r.submit_url,
      cls: "reddit",
      openLabel: r.button,
      hint: r.hint,
      rules: r.rules_url,
      copies: [["Copy title", r.title], ["Copy link", r.url]],
    })),
  ];
}

const videoKey = (d) => `${d.id}:video`;
const isVideoDone = (d) => done.has(videoKey(d));
const short = (t) => (t.label === "X" ? "X" : t.label.replace("Reddit · ", "").replace("My profile", "Profile"));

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
          ${t.hint ? `<div class="hint">${esc(t.hint)}${t.rules ? ` <a href="${esc(t.rules)}" target="_blank" rel="noopener">View rules</a>` : ""}</div>` : ""}
          <div class="row">
            <a class="btn ${t.cls}" href="${esc(t.open)}" target="_blank" rel="noopener">${t.openLabel}</a>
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
  return { view: h === "#done" ? "done" : "todo" };
}

function render() {
  const todo = data.drafts.filter((d) => !isVideoDone(d));
  const finished = data.drafts.filter(isVideoDone);
  const r = route();
  const active = r.view === "video" ? "" : r.view;
  tabs.innerHTML = `
    <a href="#todo" class="tab ${active === "todo" ? "active" : ""}">To post <span class="count">${todo.length}</span></a>
    <a href="#done" class="tab ${active === "done" ? "active" : ""}">Done <span class="count">${finished.length}</span></a>`;
  if (r.view === "video") {
    const d = data.drafts.find((x) => x.id === r.id);
    list.innerHTML = d
      ? `<a class="back" href="${isVideoDone(d) ? "#done" : "#todo"}">‹ Back</a>${cardHtml(d)}`
      : '<p class="empty">That video is no longer on the page (older than 30 days).</p><a class="back" href="#done">‹ Back</a>';
  } else if (r.view === "done") {
    list.innerHTML = finished.map(rowHtml).join("") || '<p class="empty">Nothing here yet. Videos move here when you tap "Move to Done" or mark every option done.</p>';
  } else {
    list.innerHTML = todo.map(cardHtml).join("") || `<p class="empty">${data.drafts.length ? "All caught up 🎉" : "No new videos yet. Drafts appear here after your next upload goes public."}</p>`;
  }
}

function autoMove(d) {
  if (targets(d).every((t) => done.has(t.key))) done.add(videoKey(d));
}

list.addEventListener("click", (e) => {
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
  const id = e.target.dataset.tag;
  if (!id) return;
  e.target.checked ? tagOn.add(id) : tagOn.delete(id);
  render();
});
window.addEventListener("hashchange", () => {
  render();
  window.scrollTo(0, 0);
});

async function load() {
  try {
    const r = await fetch(`drafts.json?t=${Date.now()}`, { cache: "no-store" });
    data = await r.json();
    data.drafts.forEach(autoMove);
    saveDone();
  } catch {
    list.innerHTML = '<p class="empty">Could not load drafts. Pull to refresh.</p>';
    return;
  }
  render();
}
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
load();
