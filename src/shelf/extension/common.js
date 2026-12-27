"use strict";
// Shared by the popup and the background script: talking to Shelf, and the toolbar
// button's badge for a page already in Shelf.
/* exported shelfApi, DEFAULT_SERVER, ALL_SITES, connection, shelfCall, badgeFor, showBadge, clearBadge */
const shelfApi = globalThis.browser ?? globalThis.chrome;
const DEFAULT_SERVER = "http://localhost:8000";
// Asked for when "Show whether pages are in Shelf" is turned on: to see each tab's address
// as it loads, and read the page when it's in Shelf.
const ALL_SITES = { origins: ["<all_urls>"] };

async function connection() {
  return shelfApi.storage.local.get({ server: DEFAULT_SERVER, password: "", badge: false,
    autoSend: false });
}

function authHeaders(password) {
  if (!password) return {};
  const bytes = new TextEncoder().encode(":" + password);
  return { Authorization: "Basic " + btoa(String.fromCharCode(...bytes)) };
}

async function shelfCall({ server, password }, path, body) {
  let resp;
  try {
    resp = await fetch(server + path, body === undefined ? { headers: authHeaders(password) } : {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders(password) },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new Error(`Can't reach Shelf at ${server}. Check the address in Settings.`);
  }
  const data = await resp.json().catch(() => ({}));
  if (resp.status === 401) {
    throw new Error(password ? "Shelf didn't accept the password. Check it in Settings."
      : data.detail === "Shelf needs its password."
        ? "Shelf needs its password: enter it in Settings."
        : `Shelf answered 401: ${data.detail || "not signed in"}`);
  }
  if (!resp.ok) throw new Error(data.detail || `Shelf answered ${resp.status}`);
  return data;
}

// What the badge says about a page, from the chapters Shelf has from it (as
// /api/captures/compare or /api/captures lists them).
function badgeFor(chapters) {
  if (!chapters || !chapters.length) return null;
  const names = chapters.map((c) => `“${c.title}” in ${c.novel.title}` +
    (c.hidden ? " (hidden there; sending the page shows it again)" : "")).join(", ");
  const changed = chapters.filter((c) => c.same === false);
  if (changed.length) {
    const c = changed[0];
    const delta = c.chars - c.captured_chars;
    const size = delta ? ` (${delta > 0 ? "+" : "−"}${Math.abs(delta).toLocaleString()} characters)` : "";
    return { state: "changed", text: "≠", color: "#d9730d",
      title: `In Shelf: ${names}. The page's text has changed since it was captured${size}.` };
  }
  if (chapters.every((c) => c.same === true)) {
    return { state: "same", text: "✓", color: "#2f855a",
      title: `In Shelf: ${names}. The page's text is the same as the capture.` };
  }
  return { state: "captured", text: "✓", color: "#6b7280", title: `In Shelf: ${names}.` };
}

async function showBadge(tabId, badge) {
  if (!badge) return clearBadge(tabId);
  await Promise.all([
    shelfApi.action.setBadgeText({ tabId, text: badge.text }),
    shelfApi.action.setBadgeBackgroundColor({ tabId, color: badge.color }),
    shelfApi.action.setTitle({ tabId, title: badge.title }),
    shelfApi.action.setBadgeTextColor?.({ tabId, color: "#ffffff" }),
  ].map((p) => Promise.resolve(p).catch(() => {})));
}

async function clearBadge(tabId) {
  await Promise.all([
    shelfApi.action.setBadgeText({ tabId, text: "" }),
    shelfApi.action.setTitle({ tabId, title: "Send to Shelf" }),
  ].map((p) => Promise.resolve(p).catch(() => {})));
}
