"use strict";
// common.js (loaded first) has shelfApi, shelfCall and the badge.
const api = shelfApi;
const $ = (id) => document.getElementById(id);
const NEW = "new";

let server = DEFAULT_SERVER;
let password = ""; // Shelf's password, if it has one (sent with HTTP Basic auth)
let page = null; // what capture.js returned
let tabId = null;
let previewSeq = 0;
let identified = null; // the novel Shelf is sure this page belongs to

function setStatus(text, { error = false, link = null } = {}) {
  const el = $("status");
  el.className = "status" + (error ? " error" : "");
  el.textContent = text;
  if (link) {
    el.append(" ");
    const a = document.createElement("a");
    a.href = link.href;
    a.textContent = link.text;
    a.addEventListener("click", (e) => {
      e.preventDefault();
      api.tabs.create({ url: link.href });
    });
    el.append(a);
  }
}

async function call(path, body) {
  return shelfCall({ server, password }, path, body);
}

async function capture(selectionOnly = false) {
  await api.scripting.executeScript({ target: { tabId }, files: ["capture.js"] });
  const [res] = await api.scripting.executeScript({
    target: { tabId },
    func: (sel) => shelfCapture(sel), // defined by capture.js
    args: [selectionOnly],
  });
  return res.result;
}

async function coverPayload(url) {
  if (!url) return null;
  try {
    const resp = await fetch(url);
    if (!resp.ok) return null;
    const blob = await resp.blob();
    const data = await new Promise((resolve, reject) => {
      const r = new FileReader();
      r.onload = () => resolve(String(r.result).split(",", 2)[1]);
      r.onerror = reject;
      r.readAsDataURL(blob);
    });
    return { data, mime: blob.type || "image/jpeg" };
  } catch {
    return null; // Shelf will try to download it itself
  }
}

function fillNovels(select, novels, { allowNew }) {
  select.textContent = "";
  for (const n of novels) {
    const o = document.createElement("option");
    o.value = n.id;
    o.textContent = n.title + (n.chapters ? ` (${n.chapters})` : "");
    select.append(o);
  }
  if (allowNew) {
    const o = document.createElement("option");
    o.value = NEW;
    o.textContent = "+ New novel…";
    select.append(o);
  }
}

function formatNumber(n) {
  return n == null ? "" : String(Number.isInteger(n) ? n : +n.toFixed(3));
}

// -- NovelUpdates series page ---------------------------------------------

async function showSeries(novels) {
  $("series").hidden = false;
  const match = novels.find((n) => n.match >= 1000);
  if (match) {
    $("create-novel").textContent = `Update “${match.title}” from this page`;
  }
  fillNovels($("metadata-novel"), novels, { allowNew: false });
  $("existing-novel").hidden = !novels.length;

  $("create-novel").addEventListener("click", async () => {
    $("create-novel").disabled = true;
    try {
      setStatus("Sending…");
      const cover = await coverPayload(page.cover);
      if (match) {
        await call(`/api/novels/${match.id}/metadata`, { url: page.url, html: page.html, cover });
        setStatus("Metadata updated.", { link: { href: server + match.url, text: "Open in Shelf" } });
        return;
      }
      const res = await call("/api/novels", {
        novelupdates: { url: page.url, html: page.html }, cover,
      });
      setStatus(res.created ? `Created “${res.novel.title}”.` : `“${res.novel.title}” already exists.`,
        { link: { href: server + res.novel.url, text: "Open in Shelf" } });
    } catch (e) {
      setStatus(e.message, { error: true });
    } finally {
      $("create-novel").disabled = false;
    }
  });

  $("apply-metadata").addEventListener("click", async () => {
    const id = $("metadata-novel").value;
    $("apply-metadata").disabled = true;
    try {
      setStatus("Sending…");
      const cover = await coverPayload(page.cover);
      const res = await call(`/api/novels/${id}/metadata`, { url: page.url, html: page.html, cover });
      setStatus(`Metadata applied to “${res.novel.title}”.`,
        { link: { href: server + res.novel.url, text: "Open in Shelf" } });
    } catch (e) {
      setStatus(e.message, { error: true });
    } finally {
      $("apply-metadata").disabled = false;
    }
  });
}

// -- chapter page -----------------------------------------------------------

function chapterBody(dryRun) {
  const number = $("number").value.trim();
  return {
    url: page.url,
    html: page.html,
    title: $("title").value.trim(),
    number: number ? Number(number) : null,
    dry_run: dryRun,
  };
}

async function preview() {
  const seq = ++previewSeq;
  const id = $("novel").value;
  const box = $("preview");
  if (id === NEW) {
    box.textContent = "The chapter will be the first in a new novel.";
    return;
  }
  box.textContent = "Checking…";
  try {
    const res = await call(`/api/novels/${id}/chapters`, chapterBody(true));
    if (seq !== previewSeq) return;
    const ch = res.chapter;
    box.textContent = "";
    const head = document.createElement("div");
    head.textContent = ch.title;
    const info = document.createElement("div");
    info.className = "muted";
    const parts = [];
    if (ch.number != null) parts.push(`#${formatNumber(ch.number)}`);
    if (ch.season_label) parts.push(ch.season_label);
    parts.push(`${ch.chars.toLocaleString()} characters`);
    parts.push({
      added: "new chapter",
      replaced: `replaces archived “${res.replaced_title}”`,
      updated: "replaces your earlier capture",
    }[res.action]);
    info.textContent = parts.join(" · ");
    box.append(head, info);
    if (res.other_page) {
      const warn = document.createElement("div");
      warn.className = "warn";
      warn.textContent = `“${res.replaced_title}” came from a different page. Check that this ` +
        "is the right novel. The old version stays in the chapter's history.";
      box.append(warn);
    }
    $("title").placeholder = ch.title;
    $("number").placeholder = formatNumber(ch.number) || "—";
    $("send").disabled = false;
  } catch (e) {
    if (seq !== previewSeq) return;
    box.innerHTML = "";
    const warn = document.createElement("span");
    warn.className = "warn";
    warn.textContent = e.message;
    box.append(warn);
    $("send").disabled = true;
  }
}

// The chapter's images Shelf has no copy of, read the way the page reads them (often from
// the browser's cache), else fetched from here. Sent in small batches.
async function sendImages(novelId, urls) {
  if (!urls || !urls.length) return 0;
  let found = [];
  try {
    const [res] = await api.scripting.executeScript({
      target: { tabId },
      func: async (list) => {
        const out = [];
        for (const url of list) {
          try {
            const r = await fetch(url, { cache: "force-cache" });
            if (!r.ok) continue;
            const blob = await r.blob();
            if (!blob.type.startsWith("image/") || blob.size > 20e6) continue;
            const data = await new Promise((resolve, reject) => {
              const fr = new FileReader();
              fr.onload = () => resolve(String(fr.result).split(",", 2)[1]);
              fr.onerror = reject;
              fr.readAsDataURL(blob);
            });
            out.push({ url, data });
          } catch { /* not readable from the page: tried below */ }
        }
        return out;
      },
      args: [urls],
    });
    found = res.result || [];
  } catch { /* the page can't be scripted any more */ }
  for (const url of urls) {
    if (found.some((i) => i.url === url)) continue;
    const p = await coverPayload(url);
    if (p && p.mime.startsWith("image/")) found.push({ url, data: p.data });
  }
  let saved = 0;
  for (let i = 0; i < found.length; i += 8) {
    const res = await call(`/api/novels/${novelId}/images`, { images: found.slice(i, i + 8) });
    saved += res.saved;
  }
  return saved;
}

async function sendChapter(id) {
  setStatus("Sending…");
  const res = await call(`/api/novels/${id}/chapters`, chapterBody(false));
  await api.storage.local.set({ lastNovel: id });
  compareHere();
  const verb = { added: "Added", replaced: "Replaced", updated: "Updated" }[res.action];
  const num = res.chapter.number != null ? ` (#${formatNumber(res.chapter.number)})` : "";
  let images = "";
  if (res.images_wanted && res.images_wanted.length) {
    setStatus("Saving the chapter's images…");
    const saved = await sendImages(res.novel.id, res.images_wanted).catch(() => 0);
    const missed = res.images_wanted.length - saved;
    images = saved ? ` With ${saved} image${saved === 1 ? "" : "s"}.` : "";
    if (missed) images += ` ${missed} image${missed === 1 ? "" : "s"} couldn't be saved.`;
  }
  setStatus(`${verb} “${res.chapter.title}”${num} in ${res.novel.title}.${images}`,
    { link: { href: server + res.chapter.url, text: "Read" } });
  return res;
}

// Opened with the "send automatically" shortcut: send without asking when the novel and
// the chapter number are both clear. Returns false to fall back to the menu, with a note.
async function quickSend() {
  if (identified == null) {
    $("preview").textContent = "Shelf couldn't tell which novel this page belongs to.";
    return false;
  }
  let dry;
  try {
    dry = await call(`/api/novels/${identified}/chapters`, chapterBody(true));
  } catch (e) {
    return false; // the preview shows why
  }
  if (dry.chapter.number == null) {
    $("preview").textContent = "Shelf couldn't find the chapter number on this page.";
    return false;
  }
  if (dry.other_page) {
    // Replacing a chapter captured from a different page: maybe the wrong novel. Ask (the
    // preview shown next explains why).
    return false;
  }
  $("chapter").hidden = true;
  try {
    await sendChapter(identified);
  } catch (e) {
    setStatus(e.message, { error: true });
    $("chapter").hidden = false;
    return true;
  }
  setTimeout(() => window.close(), 2500);
  return true;
}

async function showChapter(novels, quick) {
  $("chapter").hidden = false;
  fillNovels($("novel"), novels, { allowNew: true });
  const remembered = (await api.storage.local.get({ lastNovel: null })).lastNovel;
  const best = novels.find((n) => n.id === identified) ||
    (novels[0]?.match > 0 ? novels[0] : novels.find((n) => String(n.id) === String(remembered)));
  $("novel").value = best ? best.id : (novels.length ? novels[0].id : NEW);
  $("new-title-label").hidden = $("novel").value !== NEW;
  $("selection-label").hidden = !page.hasSelection;

  $("novel").addEventListener("change", () => {
    $("new-title-label").hidden = $("novel").value !== NEW;
    $("send").disabled = false;
    preview();
  });
  let timer;
  $("number").addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(preview, 400);
  });
  $("selection-only").addEventListener("change", async () => {
    page = await capture($("selection-only").checked);
    preview();
  });

  $("chapter").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("send").disabled = true;
    try {
      let id = $("novel").value;
      if (id === NEW) {
        const title = $("new-title").value.trim();
        if (!title) throw new Error("Give the new novel a title.");
        id = (await call("/api/novels", { title })).novel.id;
      }
      await sendChapter(id);
    } catch (err) {
      setStatus(err.message, { error: true });
      $("send").disabled = false;
    }
  });
  if (quick && await quickSend()) return;
  const note = quick ? $("preview").textContent : "";
  await preview();
  if (note && !$("preview").querySelector(".warn")) {
    const n = document.createElement("div");
    n.className = "muted";
    n.textContent = note + " Pick it below.";
    $("preview").prepend(n);
  }
}

async function openedQuick() {
  try {
    return (await api.runtime.sendMessage({ type: "take-quick" }))?.quick === true;
  } catch {
    return false;
  }
}

// -- settings -----------------------------------------------------------------

async function showSettings(show) {
  $("settings").hidden = !show;
  $("server").value = server;
  $("password").value = password;
  const { badge } = await connection();
  $("badge").checked = badge && await api.permissions.contains(ALL_SITES);
}

// Badges as pages load need access to all sites, asked for right here (browsers ask only
// on a click). Turning them off gives that access back.
// (Firefox closes the popup to ask, so the setting is saved first: the background script
// only uses it once the access is granted.)
$("badge").addEventListener("change", async () => {
  const on = $("badge").checked;
  if (!on) {
    await api.storage.local.set({ badge: false });
    await api.permissions.remove(ALL_SITES).catch(() => {});
    return;
  }
  const asked = api.permissions.request(ALL_SITES); // first, while it's still the click
  await api.storage.local.set({ badge: true });
  const granted = await asked.catch(() => false);
  if (!granted) {
    $("badge").checked = false;
    await api.storage.local.set({ badge: false });
    $("settings-status").textContent = "Not allowed: badges need access to all sites.";
  }
});

// Whether Shelf already has this page, and if its text has changed since: shown here, and
// on the toolbar button for this tab.
async function compareHere() {
  const box = $("in-shelf");
  let badge = null;
  try {
    badge = badgeFor((await call("/api/captures/compare", { url: page.url, html: page.html })).chapters);
  } catch {
    return; // the menu shows what's wrong with the connection
  }
  // The button is marked only with "Show on this button…" on, so it doesn't look as if it
  // works only after a click.
  const marking = (await connection()).badge && (await api.permissions.contains(ALL_SITES));
  if (tabId != null && marking) await showBadge(tabId, badge);
  box.hidden = !badge;
  if (!badge) return;
  box.className = "in-shelf " + badge.state;
  box.textContent = badge.title.replace(/^In Shelf: /, "Already in Shelf: ");
  if (!marking) {
    const hint = document.createElement("span");
    hint.className = "muted small";
    hint.textContent = " To see this on the button as pages load, turn on “Show on this button" +
      " whether pages are in Shelf” in Settings.";
    box.append(hint);
  }
}

$("toggle-settings").addEventListener("click", () => showSettings($("settings").hidden));
$("settings").addEventListener("submit", async (e) => {
  e.preventDefault();
  server = $("server").value.trim().replace(/\/+$/, "") || DEFAULT_SERVER;
  password = $("password").value;
  await api.storage.local.set({ server, password });
  try {
    const res = await call("/healthz");
    await call("/api/novels"); // checks the password
    $("settings-status").textContent = `Connected (Shelf ${res.version})`;
    location.reload();
  } catch (err) {
    $("settings-status").textContent = err.message;
  }
});

async function main() {
  ({ server, password } = await api.storage.local.get({ server: DEFAULT_SERVER, password: "" }));
  const [tab] = await api.tabs.query({ active: true, currentWindow: true });
  tabId = tab?.id;
  $("page-title").textContent = tab?.title || "";
  try {
    page = await capture(false);
  } catch (e) {
    setStatus("This page can't be captured (browser pages and extension stores are off limits).",
      { error: true });
    return;
  }
  const quick = await openedQuick();
  let novels;
  try {
    const q = `url=${encodeURIComponent(page.url)}&title=${encodeURIComponent(page.title || "")}`;
    const res = await call(`/api/novels?${q}`);
    novels = res.novels;
    identified = res.identified ?? null;
  } catch (e) {
    setStatus(e.message, { error: true });
    showSettings(true);
    return;
  }
  if (page.isSeries) await showSeries(novels);
  else {
    compareHere();
    await showChapter(novels, quick);
  }
}

main();
