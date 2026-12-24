"use strict";
// The settings form, in the popup and on the extension's options page (its details page).
/* exported fillSettings, initSettings */

const settingsEl = (id) => document.getElementById(id);

async function fillSettings() {
  const { server, password, badge } = await connection();
  settingsEl("server").value = server;
  settingsEl("password").value = password;
  settingsEl("badge").checked = badge && await shelfApi.permissions.contains(ALL_SITES);
}

// onSaved runs once the address and password have been saved and Shelf answered.
function initSettings(onSaved) {
  const status = (text) => { settingsEl("settings-status").textContent = text; };

  // Badges as pages load need access to all sites, asked for right here (browsers ask only
  // on a click). Turning them off gives that access back.
  // (Firefox closes the popup to ask, so the setting is saved first: the background script
  // only uses it once the access is granted.)
  settingsEl("badge").addEventListener("change", async () => {
    const box = settingsEl("badge");
    status("");
    if (!box.checked) {
      await shelfApi.storage.local.set({ badge: false });
      await shelfApi.permissions.remove(ALL_SITES).catch(() => {});
      return;
    }
    const asked = shelfApi.permissions.request(ALL_SITES); // first, while it's still the click
    await shelfApi.storage.local.set({ badge: true });
    const granted = await asked.catch(() => false);
    if (!granted) {
      box.checked = false;
      await shelfApi.storage.local.set({ badge: false });
      status("Not allowed: badges need access to all sites.");
    }
  });

  settingsEl("settings").addEventListener("submit", async (e) => {
    e.preventDefault();
    const conn = {
      server: settingsEl("server").value.trim().replace(/\/+$/, "") || DEFAULT_SERVER,
      password: settingsEl("password").value,
    };
    await shelfApi.storage.local.set(conn);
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

  // Changed elsewhere (the popup, or this page in another tab): show it here too.
  shelfApi.storage.onChanged.addListener((change, area) => {
    if (area === "local" && "badge" in change) fillSettings();
  });
}
