"use strict";
// The settings form, in the popup and on the extension's options page (its details page).
// The Android extension has "Send right away" (#auto-send) where this one has the badge.
/* exported fillSettings, initSettings */

const settingsEl = (id) => document.getElementById(id);

async function fillSettings() {
  const { server, password, badge, autoSend } = await connection();
  settingsEl("server").value = server;
  settingsEl("password").value = password;
  if (settingsEl("badge")) {
    settingsEl("badge").checked = badge && await shelfApi.permissions.contains(ALL_SITES);
  }
  if (settingsEl("auto-send")) settingsEl("auto-send").checked = autoSend;
}

// onSaved runs once the address and password have been saved and Shelf answered.
function initSettings(onSaved) {
  const status = (text) => { settingsEl("settings-status").textContent = text; };

  // Saving sets the address, the password and whether to mark the button. Marking it needs
  // access to all sites, asked for at the start of the click (browsers ask only during
  // one, before anything is awaited); unticking gives that access back. (Firefox closes the
  // popup to ask, so everything is saved before the answer: the background script marks
  // pages only once the access is granted.)
  settingsEl("settings").addEventListener("submit", async (e) => {
    e.preventDefault();
    const badge = settingsEl("badge")?.checked ?? false;
    const asked = badge ? shelfApi.permissions.request(ALL_SITES) : null;
    const conn = {
      server: settingsEl("server").value.trim().replace(/\/+$/, "") || DEFAULT_SERVER,
      password: settingsEl("password").value,
    };
    const extra = settingsEl("auto-send") ? { autoSend: settingsEl("auto-send").checked } : {};
    await shelfApi.storage.local.set({ ...conn, badge, ...extra });
    if (!badge) {
      // (Android has no badge, and never asks for the access.)
      if (settingsEl("badge")) await shelfApi.permissions.remove(ALL_SITES).catch(() => {});
    }
    else if (!(await asked.catch(() => false))) {
      settingsEl("badge").checked = false;
      await shelfApi.storage.local.set({ badge: false });
      status("Saved, but the button can't be marked without access to all sites.");
      return;
    }
    status("Checking…");
    try {
      const res = await shelfCall(conn, "/healthz");
      await shelfCall(conn, "/api/novels"); // checks the password
      status(`Connected (Shelf ${res.version})`);
      onSaved?.();
    } catch (err) {
      status(err.message);
    }
  });

  // Saved elsewhere (the popup, or this page in another tab): show it here too.
  shelfApi.storage.onChanged.addListener(async (change, area) => {
    if (area !== "local" || !("badge" in change) || !settingsEl("badge")) return;
    settingsEl("badge").checked = change.badge.newValue
      && await shelfApi.permissions.contains(ALL_SITES);
  });
}
