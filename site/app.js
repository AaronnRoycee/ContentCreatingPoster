const DONE_KEY = "rk-poster-done";
const done = new Set(JSON.parse(localStorage.getItem(DONE_KEY) || "[]"));
const saveDone = () => localStorage.setItem(DONE_KEY, JSON.stringify([...done]));
const list = document.getElementById("list");
const showDone = document.getElementById("showDone");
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

function targets(d) {
  return [
    { key: `${d.id}:x`, label: "X", preview: d.x.text, open: d.x.intent_url, cls: "x", openLabel: "Post to X", copies: [["Copy", d.x.text]] },
    ...d.reddit.map((r) => ({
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

function render() {
  const fmt = new Intl.DateTimeFormat("en-US", { timeZone: data.timezone, weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZoneName: "short" });
  const cards = data.drafts
    .map((d) => {
      const ts = targets(d);
      const allDone = ts.every((t) => done.has(t.key));
      if (allDone && !showDone.checked) return "";
      return `
      <article class="card ${allDone ? "done" : ""}">
        <a class="thumb" href="${esc(d.link)}" target="_blank" rel="noopener">
          <img src="${esc(d.thumbnail)}" alt="" loading="lazy">
          <span class="badge">${d.kind === "short" ? "SHORTS" : "VIDEO"}</span>
        </a>
        <div class="body">
          <div><div class="title">${esc(d.title)}</div><div class="meta">${fmt.format(new Date(d.published))}</div></div>
          ${ts.map((t) => `
            <section class="target">
              <h3>${esc(t.label)} ${done.has(t.key) ? '<span class="ok">✓ Done</span>' : ""}</h3>
              <pre>${esc(t.preview)}</pre>
              ${t.hint ? `<div class="hint">${esc(t.hint)}</div>` : ""}
              <div class="row">
                <a class="btn ${t.cls}" href="${esc(t.open)}" target="_blank" rel="noopener">${t.openLabel}</a>
                ${t.copies.map(([l, v]) => `<button class="btn" data-copy="${esc(v)}">${l}</button>`).join("")}
                <button class="btn done-btn" data-done="${esc(t.key)}">${done.has(t.key) ? "Undo" : "Mark done"}</button>
              </div>
            </section>`).join("")}
        </div>
      </article>`;
    })
    .join("");
  list.innerHTML = cards || `<p class="empty">${data.drafts.length ? "All caught up 🎉" : "No new videos yet. Drafts appear here after your next upload goes public."}</p>`;
}

list.addEventListener("click", (e) => {
  const c = e.target.closest("[data-copy]");
  if (c) return copy(c.dataset.copy);
  const d = e.target.closest("[data-done]");
  if (d) {
    const k = d.dataset.done;
    done.has(k) ? done.delete(k) : done.add(k);
    saveDone();
    render();
  }
});
showDone.addEventListener("change", render);

async function load() {
  try {
    const r = await fetch(`drafts.json?t=${Date.now()}`, { cache: "no-store" });
    data = await r.json();
  } catch {
    list.innerHTML = '<p class="empty">Could not load drafts. Pull to refresh.</p>';
    return;
  }
  render();
}
document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && load());
load();
