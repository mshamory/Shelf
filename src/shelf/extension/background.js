"use strict";
// Chrome runs this as a service worker, which loads common.js itself; Firefox loads both
// (see "background" in manifest.json).
if (typeof importScripts === "function" && typeof shelfApi === "undefined") importScripts("common.js");
const api = shelfApi;

// Keyboard shortcut "Send to Shelf automatically": open the popup in quick mode. The popup
// sends the page by itself when Shelf can tell which novel and chapter it is, and stays
// open as the normal menu otherwise. (Browsers only let the popup open from the shortcut
// handler itself, so the popup does the work rather than this script.)
let quickAt = 0;

api.commands.onCommand.addListener((command) => {
  if (command !== "quick-send") return;
  quickAt = Date.now();
  const opened = api.action.openPopup();
  if (opened && opened.catch) opened.catch(() => { quickAt = 0; });
});

api.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg?.type === "take-quick") {
    const quick = Date.now() - quickAt < 5000;
    quickAt = 0;
    reply({ quick });
  }
  return false;
});

// ---- the badge: is this page already in Shelf? ------------------------------------
// With "Show whether pages are in Shelf" on (and access to all sites granted), each page
// that finishes loading is looked up in Shelf by its address. Only when Shelf has it is the
// page read, as displayed, and sent to Shelf to compare with the capture. The popup does
// the same for the page it's opened on, so the badge is right there too.
const SETTLE = 1500; // ms after loading, for pages that fill in their text with scripts
const checks = new Map(); // tab id -> the latest check, so an older one doesn't win

api.tabs.onUpdated.addListener((tabId, change, tab) => {
  if (change.status === "loading") {
    clearBadge(tabId);
    checks.set(tabId, (checks.get(tabId) || 0) + 1); // drop a check of the previous page
  } else if (change.status === "complete") {
    check(tabId, tab.url);
  } else if (change.url && tab.status === "complete") {
    // The address changed without a new page loading: a site that moves between chapters
    // with its scripts (history.pushState, #links). Check the new address.
    clearBadge(tabId);
    check(tabId, change.url);
  }
});
api.tabs.onRemoved.addListener((tabId) => checks.delete(tabId));
api.permissions.onAdded.addListener(async () => {
  for (const t of await api.tabs.query({ active: true })) check(t.id, t.url);
});
api.storage.onChanged.addListener(async (change, area) => {
  if (area !== "local" || !("badge" in change)) return;
  const tabs = await api.tabs.query({});
  if (!change.badge.newValue) tabs.forEach((t) => clearBadge(t.id));
  else tabs.filter((t) => t.active).forEach((t) => check(t.id, t.url));
});

async function check(tabId, url) {
  const seq = (checks.get(tabId) || 0) + 1;
  checks.set(tabId, seq);
  const current = () => checks.get(tabId) === seq;
  const conn = await connection();
  if (!conn.badge || !url || !/^https?:/.test(url) || url.startsWith(conn.server)) return;
  if (!(await api.permissions.contains(ALL_SITES))) return;
  let found = false;
  try {
    const { chapters } = await shelfCall(conn, `/api/captures?url=${encodeURIComponent(url)}`);
    if (!current() || !chapters.length) return;
    found = true;
    await showBadge(tabId, badgeFor(chapters));
    await new Promise((r) => setTimeout(r, SETTLE));
    if (!current()) return;
    await api.scripting.executeScript({ target: { tabId }, files: ["capture.js"] });
    const [res] = await api.scripting.executeScript({
      target: { tabId }, func: () => shelfCapture(false), // defined by capture.js
    });
    const page = res?.result;
    if (!current() || !page || page.url !== url) return; // moved on meanwhile
    const compared = await shelfCall(conn, "/api/captures/compare", { url, html: page.html });
    if (current()) await showBadge(tabId, badgeFor(compared.chapters));
  } catch {
    // Shelf can't be reached or needs its password: no badge. The page can't be read, or
    // Shelf couldn't compare: the badge just says it's in Shelf.
    if (current() && !found) await clearBadge(tabId);
  }
}
