// Saving novels for reading offline: "Save offline" on a novel's page, and the Offline reading
// page (/offline). Shelf's service worker does the downloading (see sw.js); this shows what
// it keeps, from its caches, and sends it what to do.
(() => {
  const unsupported = document.getElementById("offline-unsupported");
  if (!("serviceWorker" in navigator && "caches" in self && isSecureContext)) {
    if (unsupported) unsupported.hidden = false;
    return;
  }
  const SAVED = "shelf-saved", PAGES = "shelf-pages";
  const progress = {}; // novel id -> {done, total} while it's saved
  const problems = {}; // novel id -> why the last save went wrong

  const send = async (msg) => (await navigator.serviceWorker.ready).active.postMessage(msg);

  async function readJSON(key, fallback) {
    const hit = await (await caches.open(SAVED)).match(key);
    try { return hit ? await hit.json() : fallback; } catch { return fallback; }
  }
  async function manifest() {
    const m = await readJSON("/__shelf/saved.json", null);
    return m && typeof m.novels === "object" ? m : { novels: {} };
  }
  const sum = (xs) => xs.reduce((a, b) => a + b, 0);
  const sizeOf = (e) => sum(Object.values(e.pages).map((p) => p.bytes)) + sum(Object.values(e.images));
  const savedCount = (e) => e.chapters.filter((c) => c.url in e.pages).length;
  function bytes(n) {
    if (n < 1024 * 1024) return `${Math.max(1, Math.round(n / 1024))} KB`;
    if (n < 1024 ** 3) return `${(n / 1024 / 1024).toFixed(1)} MB`;
    return `${(n / 1024 ** 3).toFixed(2)} GB`;
  }
  const keeps = (e) => (e.ahead ? `The next ${e.ahead} chapters` : "Every chapter");
  function state(id, e) {
    const p = progress[id];
    if (p) return p.total ? `Saving… ${p.done} of ${p.total}` : "Saving…";
    if (!e) return problems[id] || "";
    const n = savedCount(e);
    const text = `${n} chapter${n === 1 ? "" : "s"} saved` +
      (n < e.chapters.length ? ` of ${e.chapters.length}` : "") + ` · ${bytes(sizeOf(e))}`;
    return text + (problems[id] || e.error ? ` · ${problems[id] || e.error}` : "");
  }

  async function save(id, ahead) {
    progress[id] = { done: 0, total: 0 };
    delete problems[id];
    render();
    // Ask the browser not to clear what's saved when it runs low on space.
    navigator.storage?.persist?.().catch(() => {});
    await send({ offline: "save", novel: id, ahead: Number(ahead) });
  }
  function act(what, id) {
    if (what === "update") { progress[id] = { done: 0, total: 0 }; render(); }
    send({ offline: what, novel: id });
  }

  // ---- a novel's page -------------------------------------------------------------
  const widget = document.querySelector("[data-offline-novel]");
  async function renderWidget() {
    const id = widget.dataset.offlineNovel;
    const e = (await manifest()).novels[id];
    widget.hidden = false;
    widget.querySelector("summary").textContent = e ? "Saved offline" : "Save offline";
    const status = widget.querySelector(".offline-status");
    status.textContent = state(id, e);
    status.hidden = !status.textContent;
    if (e && !progress[id]) widget.querySelector("select").value = String(e.ahead);
    for (const b of widget.querySelectorAll("[data-offline]")) b.hidden = !e || Boolean(progress[id]);
  }
  if (widget) {
    const form = widget.querySelector("form");
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      save(widget.dataset.offlineNovel, form.elements.ahead.value);
    });
    for (const b of widget.querySelectorAll("[data-offline]")) {
      b.addEventListener("click", () => act(b.dataset.offline, widget.dataset.offlineNovel));
    }
  }

  // ---- the Offline reading page ---------------------------------------------------
  const manager = document.getElementById("offline-manager");
  async function renderManager() {
    manager.hidden = false;
    const novels = Object.values((await manifest()).novels)
      .sort((a, b) => a.title.localeCompare(b.title));
    const extra = Object.keys(progress).filter((id) => !novels.some((e) => String(e.id) === id));
    const list = document.getElementById("saved-list");
    list.replaceChildren();
    for (const e of novels) list.append(row(String(e.id), e));
    for (const id of extra) list.append(row(id, null));
    document.getElementById("saved-table").hidden = !list.children.length;
    document.getElementById("saved-empty").hidden = Boolean(list.children.length);

    const settings = await readJSON("/__shelf/settings.json", {});
    const keep = Number.isInteger(settings.recent) ? settings.recent : 30;
    document.querySelector('#recent-form [name="keep"]').value = String(keep);
    const cache = await caches.open(PAGES);
    const kept = await cache.keys();
    const size = sum(await Promise.all(kept.map(async (r) => (await (await cache.match(r))?.blob())?.size || 0)));
    document.getElementById("recent-summary").textContent = kept.length
      ? `${kept.length} chapter${kept.length === 1 ? "" : "s"} kept · ${bytes(size)}`
      : "None kept.";
    document.getElementById("recent-clear").hidden = !kept.length;

    const est = await navigator.storage?.estimate?.();
    const persisted = await navigator.storage?.persisted?.();
    document.getElementById("storage-summary").textContent = est
      ? `Shelf uses ${bytes(est.usage || 0)} on this device, of ${bytes(est.quota || 0)} the browser allows.` +
        (persisted ? " The browser won't clear it to make room." :
          " The browser may clear it when space runs low.")
      : "";
  }
  function row(id, e) {
    const title = e ? e.title : document.querySelector(`#save-form option[value="${id}"]`)?.textContent || `Novel ${id}`;
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    const link = document.createElement("a");
    link.href = `/novel/${id}`;
    link.textContent = title;
    name.append(link);
    const what = document.createElement("td");
    what.textContent = e ? keeps(e) : "";
    const size = document.createElement("td");
    size.textContent = state(id, e);
    const buttons = document.createElement("td");
    buttons.className = "offline-buttons";
    if (e && !progress[id]) {
      for (const [label, action] of [["Update", "update"], ["Remove", "remove"]]) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "small secondary outline";
        b.textContent = label;
        b.addEventListener("click", () => act(action, id));
        buttons.append(b);
      }
    }
    tr.append(name, what, size, buttons);
    return tr;
  }
  if (manager) {
    const form = document.getElementById("save-form");
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      save(form.elements.novel.value, form.elements.ahead.value);
    });
    document.querySelector('#recent-form [name="keep"]').addEventListener("change", (ev) =>
      send({ offline: "recent", keep: Number(ev.target.value) }));
    document.getElementById("recent-clear").addEventListener("click", () => send({ offline: "clear-recent" }));
    document.getElementById("remove-all").addEventListener("click", async () => {
      if (!confirm("Remove every saved novel and kept chapter from this device?")) return;
      for (const id of Object.keys((await manifest()).novels)) await send({ offline: "remove", novel: id });
      await send({ offline: "clear-recent" });
    });
  }

  let pending = false;
  function render() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(async () => {
      pending = false;
      if (widget) await renderWidget();
      if (manager) await renderManager();
    });
  }
  navigator.serviceWorker.addEventListener("message", (ev) => {
    const d = ev.data || {};
    if (d.offline === "progress") progress[d.novel] = { done: d.done, total: d.total };
    else if (d.offline === "changed") {
      if (d.novel !== undefined) {
        delete progress[d.novel];
        if (d.error) problems[d.novel] = d.error; else delete problems[d.novel];
      }
    } else return;
    render();
  });
  render();
})();
