// Shelf's service worker (served at /sw.js, so it covers the whole app).
//
// - Novels you save for reading offline (on their page, or under Offline reading) are kept:
//   all their chapters, or the next so many from your place, with their images. Opening one
//   of their chapters online tops them up, at most every 10 minutes: new chapters, and the
//   window of chapters ahead moving on with you.
// - Chapters you open are kept too, the last 30 unless you choose otherwise (0 to 100).
// - Online, pages always come from Shelf.
// - The reader asks for the next chapter ahead of time (in browsers that can't load it in
//   the background themselves): it's then shown at once when you move on, if that's within
//   30 minutes and no form was sent meanwhile (a trim rule or a hidden chapter could change it).
// - Signing out forgets every kept and saved chapter.
// - Offline, other pages show /static/offline.html, which lists what's kept.
//
// Pages talk to it with messages: {offline: "save", novel, ahead} (ahead 0 for every
// chapter), {offline: "update", novel} (download again), {offline: "remove", novel},
// {offline: "sync", novel}, {offline: "recent", keep} and {offline: "clear-recent"}. It
// answers every page with {offline: "progress", novel, done, total} while it downloads,
// and {offline: "changed", novel?, error?} when what's kept has changed. What's kept is
// listed in the "shelf-saved" cache at /__shelf/saved.json.
"use strict";

const VERSION = "__VERSION__";
const STATIC = "shelf-static-" + VERSION; // scripts, styles and icons (their URLs change with them)
const PAGES = "shelf-pages"; // chapters you've opened, for reading offline
const READY = "shelf-ready"; // the next chapter, fetched ahead, shown once
const SAVED = "shelf-saved"; // novels you saved for reading offline, and their list
const MANIFEST = "/__shelf/saved.json"; // in SAVED: {novels: {id: entry}}
const SETTINGS = "/__shelf/settings.json"; // in SAVED: {recent: how many opened chapters to keep}
const OFFLINE = "/static/offline.html";
const OFFLINE_ICON = "/static/icons/icon.svg"; // shown on the offline page
const KEEP_PAGES = 30;
const MAX_RECENT = 100;
const READY_AGE = 30 * 60 * 1000;
const SYNC_EVERY = 10 * 60 * 1000;
const PARALLEL = 4;
const CHAPTER = /^\/chapter\/\d+$/;
const NOVEL = /^\/novel\/\d+$/;
const CONTINUE = /^\/novel\/(\d+)\/read$/;
const IMAGE = /^\/(novel\/\d+\/(image\/|archive-image)|epub-image|covers\/)/;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(STATIC).then((c) => c.addAll([OFFLINE, OFFLINE_ICON])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const name of await caches.keys()) {
      if (name.startsWith("shelf-static-") && name !== STATIC) await caches.delete(name);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  if (req.method !== "GET") {
    if (req.mode === "navigate") {
      // A form was sent: chapters fetched ahead may be out of date.
      e.waitUntil(url.pathname === "/logout" ? forgetAll() : caches.delete(READY));
    }
    return;
  }
  if (url.pathname.startsWith("/static/")) e.respondWith(fromStatic(req));
  else if (req.mode === "navigate") e.respondWith(navigate(e, req, url));
  else if (IMAGE.test(url.pathname)) e.respondWith(image(req));
});

self.addEventListener("message", (e) => {
  const data = e.data || {};
  if (typeof data.keep === "string") {
    const url = new URL(data.keep, location.origin);
    if (url.origin === location.origin && CHAPTER.test(url.pathname) && !url.search) {
      e.waitUntil(fetchAhead(url.href));
    }
  } else if (typeof data.offline === "string") {
    e.waitUntil(handle(data).catch(() => {}));
  }
});

async function fromStatic(req) {
  const cache = await caches.open(STATIC);
  const hit = await cache.match(req);
  if (hit) return hit;
  const resp = await fetch(req);
  if (resp.ok && resp.type === "basic") await cache.put(req, resp.clone());
  return resp;
}

async function navigate(e, req, url) {
  const chapter = CHAPTER.test(url.pathname) && !url.search;
  if (chapter) {
    const ready = await caches.open(READY);
    const hit = await ready.match(req);
    if (hit) {
      await ready.delete(req);
      if (Date.now() - Number(hit.headers.get("x-shelf-fetched")) < READY_AGE) return hit;
    }
  }
  try {
    const resp = await fetch(req);
    if (chapter && resp.ok && resp.type === "basic") {
      e.waitUntil(Promise.all([remember(req, resp.clone()), refreshSaved(req.url, resp.clone())]));
    }
    return resp;
  } catch (err) {
    return (await offlineCopy(url)) || (await caches.match(OFFLINE)) || Response.error();
  }
}

// Offline: a saved or kept copy of the page, if there is one.
async function offlineCopy(url) {
  if (url.search) return null;
  const opts = { ignoreVary: true };
  if (CHAPTER.test(url.pathname) || NOVEL.test(url.pathname)) {
    return (await caches.match(url.href, { ...opts, cacheName: SAVED }))
      || (await caches.match(url.href, { ...opts, cacheName: PAGES }));
  }
  const m = CONTINUE.exec(url.pathname);
  if (m) {  // "Continue" on a saved novel: your place when it was saved, else its first chapter
    const entry = (await manifest()).novels[m[1]];
    const pages = entry ? Object.keys(entry.pages) : [];
    const at = entry && entry.place && `/chapter/${entry.place}`;
    const target = pages.includes(at) ? at : pages.find((p) => CHAPTER.test(p));
    if (target) return Response.redirect(target, 302);
  }
  return null;
}

async function image(req) {
  try {
    const resp = await fetch(req);
    if (resp.ok || resp.status === 304) return resp;
    return (await caches.match(req, { cacheName: SAVED, ignoreVary: true })) || resp;
  } catch (err) {
    return (await caches.match(req, { cacheName: SAVED, ignoreVary: true })) || Response.error();
  }
}

async function fetchAhead(href) {
  let resp;
  try {
    resp = await fetch(href, { credentials: "same-origin", redirect: "manual" });
  } catch {
    return;
  }
  if (!resp.ok || resp.type !== "basic") return; // signed out, or gone
  const headers = new Headers(resp.headers);
  headers.set("x-shelf-fetched", String(Date.now()));
  const copy = new Response(await resp.blob(),
    { status: resp.status, statusText: resp.statusText, headers });
  // Only the chapter after the one you're reading is worth having ready.
  await caches.delete(READY);
  await (await caches.open(READY)).put(href, copy.clone());
  await Promise.all([remember(new Request(href), copy.clone()), refreshSaved(href, copy)]);
}

async function remember(req, resp) {
  const keep = await recentLimit();
  const cache = await caches.open(PAGES);
  await cache.delete(req); // re-added last: the cache keeps the order things were added in
  if (keep > 0) await cache.put(req, resp);
  await trimRecent(keep);
}

async function trimRecent(keep) {
  const cache = await caches.open(PAGES);
  const keys = await cache.keys();
  for (const old of keys.slice(0, Math.max(0, keys.length - keep))) await cache.delete(old);
}

async function recentLimit() {
  const settings = await readJSON(SETTINGS, {});
  return Number.isInteger(settings.recent) ? settings.recent : KEEP_PAGES;
}

async function forgetAll() {
  await caches.delete(PAGES);
  await caches.delete(READY);
  await caches.delete(SAVED);
  await broadcast({ offline: "changed" });
}

// ---- novels saved for reading offline ------------------------------------------------

// A saved novel's entry in the manifest:
//   {id, title, url, ahead (0: every chapter), place, total (shown chapters then),
//    chapters: [{id, title, url, season}] (the ones to have), pages: {url: {bytes, images}},
//    images: {url: bytes}, savedAt, syncedAt, error}

let manifestLock = Promise.resolve();
const jobs = new Map(); // novel id -> its running job, so one novel's jobs take turns

async function readJSON(key, fallback) {
  const hit = await (await caches.open(SAVED)).match(key);
  try {
    return hit ? await hit.json() : fallback;
  } catch {
    return fallback;
  }
}

async function writeJSON(key, data) {
  await (await caches.open(SAVED)).put(key, new Response(JSON.stringify(data),
    { headers: { "content-type": "application/json" } }));
}

async function manifest() {
  const m = await readJSON(MANIFEST, null);
  return m && typeof m.novels === "object" ? m : { novels: {} };
}

// Change the manifest, one change at a time.
function changeManifest(fn) {
  const run = manifestLock.then(async () => {
    const m = await manifest();
    const out = await fn(m);
    await writeJSON(MANIFEST, m);
    return out;
  });
  manifestLock = run.catch(() => {});
  return run;
}

function job(id, fn) {
  const run = (jobs.get(id) || Promise.resolve()).then(fn, fn);
  const done = run.catch(() => {});
  jobs.set(id, done);
  done.then(() => { if (jobs.get(id) === done) jobs.delete(id); });
  return run;
}

async function broadcast(msg) {
  for (const c of await self.clients.matchAll({ includeUncontrolled: true })) c.postMessage(msg);
}

async function handle(data) {
  const id = String(data.novel ?? "");
  const valid = /^\d+$/.test(id);
  switch (data.offline) {
    case "save":
      if (valid) await job(id, () => save(id, Math.max(0, Math.floor(Number(data.ahead) || 0)), false));
      break;
    case "update":
      if (valid) await job(id, async () => {
        const entry = (await manifest()).novels[id];
        if (entry) await save(id, entry.ahead, true);
      });
      break;
    case "sync":
      if (valid) await job(id, async () => {
        const entry = (await manifest()).novels[id];
        if (entry && Date.now() - (entry.syncedAt || 0) > SYNC_EVERY) await save(id, entry.ahead, false);
      });
      break;
    case "remove":
      if (valid) await job(id, () => remove(id));
      break;
    case "recent": {
      const keep = Math.min(MAX_RECENT, Math.max(0, Math.floor(Number(data.keep) || 0)));
      await manifestLock;
      await writeJSON(SETTINGS, { ...(await readJSON(SETTINGS, {})), recent: keep });
      await trimRecent(keep);
      await broadcast({ offline: "changed" });
      break;
    }
    case "clear-recent":
      await caches.delete(PAGES);
      await broadcast({ offline: "changed" });
      break;
  }
}

// The page as Shelf sends it, or why it can't be had.
async function download(url) {
  let resp;
  try {
    resp = await fetch(url, { credentials: "same-origin", redirect: "manual" });
  } catch {
    throw new Error("Shelf can't be reached");
  }
  if (resp.type === "opaqueredirect" || resp.status === 401) throw new Error("You're signed out of Shelf");
  if (!resp.ok || resp.type !== "basic") throw new Error(`Shelf answered ${resp.status}`);
  const blob = await resp.blob();
  return { blob, resp: new Response(blob, { status: resp.status, statusText: resp.statusText, headers: resp.headers }) };
}

function linksIn(html, pattern) {
  const out = new Set();
  for (const m of html.matchAll(pattern)) {
    const url = new URL(m[1].replaceAll("&amp;", "&"), location.origin);
    if (url.origin === location.origin) out.add(url.pathname + url.search);
  }
  return [...out];
}
const imagesIn = (html) => linksIn(html, /<img\b[^>]*?\ssrc="([^"]+)"/g).filter((u) => IMAGE.test(u.split("?")[0]));
const assetsIn = (html) => linksIn(html, /\s(?:src|href)="(\/static\/[^"]+)"/g);

// Download what's missing (everything, with `force`) of the novel's chapters to have, and
// let go of the ones it no longer needs.
async function save(id, ahead, force) {
  const cache = await caches.open(SAVED);
  let info;
  try {
    const { blob } = await download(`/api/novels/${id}/offline?ahead=${ahead}`);
    info = JSON.parse(await blob.text());
  } catch (err) {
    await changeManifest((m) => { if (m.novels[id]) m.novels[id].error = err.message; });
    await broadcast({ offline: "changed", novel: id, error: err.message });
    return;
  }
  const old = (await manifest()).novels[id] || { pages: {}, images: {} };
  const entry = {
    id: info.id, title: info.title, url: info.url, ahead, place: info.place, total: info.total,
    chapters: info.chapters, pages: {}, images: {}, savedAt: old.savedAt || Date.now(),
    syncedAt: Date.now(), error: null,
  };
  const wanted = [info.url, ...info.chapters.map((c) => c.url)];
  const todo = [];
  for (const url of wanted) {
    if (!force && old.pages[url] && (await cache.match(url))) entry.pages[url] = old.pages[url];
    else todo.push(url);
  }
  // Pages first (they say which images they need), a few at a time; then their images.
  let done = 0, total = todo.length, failed = null, assets = [];
  const progress = () => broadcast({ offline: "progress", novel: id, done, total });
  await progress();
  await inParallel(todo, async (url) => {
    try {
      const { blob, resp } = await download(url);
      const html = await blob.text();
      await cache.put(url, resp);
      entry.pages[url] = { bytes: blob.size, images: imagesIn(html) };
      if (!assets.length && CHAPTER.test(url)) assets = assetsIn(html);
    } catch (err) {
      failed = failed || err.message;
    }
    done++;
    if (done % 10 === 0) await progress();
  });
  const images = new Set(Object.values(entry.pages).flatMap((p) => p.images));
  const fetchImages = [...images].filter((u) => !(u in entry.images));
  for (const u of fetchImages) if (!force && old.images[u] && (await cache.match(u))) entry.images[u] = old.images[u];
  const missing = fetchImages.filter((u) => !(u in entry.images));
  total += missing.length;
  await inParallel(missing, async (url) => {
    try {
      const { blob, resp } = await download(url);
      await cache.put(url, resp);
      entry.images[url] = blob.size;
    } catch {
      // An image that can't be had is left out, as when reading online.
    }
    done++;
    if (done % 10 === 0) await progress();
  });
  // The reader's scripts and styles, so a saved chapter opens before any was used online.
  const statics = await caches.open(STATIC);
  for (const u of assets) {
    if (!(await statics.match(u))) {
      try { const { resp } = await download(u); await statics.put(u, resp); } catch {}
    }
  }
  entry.error = failed && `Some chapters couldn't be saved: ${failed}`;
  await changeManifest(async (m) => {
    m.novels[id] = entry;
    await dropUnused(cache, m, old);
  });
  await progress();
  await broadcast({ offline: "changed", novel: id, error: entry.error });
}

async function inParallel(items, fn) {
  let next = 0;
  const worker = async () => { while (next < items.length) await fn(items[next++]); };
  await Promise.all(Array.from({ length: Math.min(PARALLEL, items.length) }, worker));
}

// Let go of the pages and images `old` had that no saved novel uses now.
async function dropUnused(cache, m, old) {
  const pages = new Set(), images = new Set();
  for (const e of Object.values(m.novels)) {
    Object.keys(e.pages).forEach((u) => pages.add(u));
    Object.keys(e.images).forEach((u) => images.add(u));
  }
  for (const u of Object.keys(old.pages || {})) if (!pages.has(u)) await cache.delete(u);
  for (const u of Object.keys(old.images || {})) if (!images.has(u)) await cache.delete(u);
}

async function remove(id) {
  const cache = await caches.open(SAVED);
  await changeManifest(async (m) => {
    const old = m.novels[id];
    delete m.novels[id];
    if (old) await dropUnused(cache, m, old);
  });
  await broadcast({ offline: "changed", novel: id });
}

// A saved chapter you open online is saved again as it is now.
async function refreshSaved(href, resp) {
  const url = new URL(href);
  const cache = await caches.open(SAVED);
  if (!(await cache.match(url.pathname))) return;
  const blob = await resp.blob();
  await cache.put(url.pathname, new Response(blob, { status: resp.status, statusText: resp.statusText, headers: resp.headers }));
}
