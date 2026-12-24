(() => {
  const KEY = "shelf.reader";
  const DEFAULTS = { theme: "auto", font: "serif", size: 19, leading: 1.7, width: 40, align: "left", gloss: "all", tap: "page", voice: "", rate: 1 };
  const root = document.documentElement;
  const form = document.getElementById("settings");
  const article = document.getElementById("chapter");
  const chapterId = Number(article.dataset.chapterId);

  // ---- settings -----------------------------------------------------------
  const load = () => { try { return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || "{}") }; } catch { return { ...DEFAULTS }; } };
  const save = (s) => { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch {} };

  function apply(s) {
    if (s.theme === "auto") delete root.dataset.theme; else root.dataset.theme = s.theme;
    root.style.setProperty("--reader-size", s.size + "px");
    root.style.setProperty("--reader-leading", s.leading);
    root.style.setProperty("--reader-width", s.width + "rem");
    root.style.setProperty("--reader-align", s.align);
    root.dataset.readerFont = s.font;
    root.dataset.glossMode = s.gloss;
  }

  let settings = load();
  apply(settings);
  for (const [k, v] of Object.entries(settings)) if (form.elements[k]) form.elements[k].value = v;
  form.addEventListener("input", (e) => {
    const el = e.target;
    settings[el.name] = el.type === "range" ? Number(el.value) : el.value;
    apply(settings); save(settings);
  });

  const toggle = document.getElementById("settings-toggle");
  const showSettings = (show) => {
    form.hidden = !show;
    toggle.setAttribute("aria-expanded", String(show));
  };
  toggle.addEventListener("click", () => showSettings(form.hidden));
  // The settings float over the text: a click elsewhere, or Escape, closes them.
  document.addEventListener("click", (e) => {
    if (!form.hidden && !form.contains(e.target) && !toggle.contains(e.target)) showSettings(false);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !form.hidden) { showSettings(false); toggle.focus(); }
  });

  document.getElementById("toc").addEventListener("change", (e) => { location.href = "/chapter/" + e.target.value; });

  // ---- keyboard navigation -------------------------------------------------
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, select, textarea") || e.altKey || e.ctrlKey || e.metaKey) return;
    const link = (rel) => document.querySelector(`a[rel="${rel}"]`);
    if (e.key === "ArrowLeft" && link("prev")) location.href = link("prev").href;
    if (e.key === "ArrowRight" && link("next")) location.href = link("next").href;
    if (e.key === "e" && !e.shiftKey) location.href = document.getElementById("edit-chapter").href;
  });

  // ---- touch: tap the edges to move on, the bar hides while you read ----------------
  // Only taps (not mouse clicks): the left or right 30% of the screen turns the page (or
  // changes chapter, per the settings); the middle shows or hides the bar.
  const readerBar = document.querySelector(".reader-bar");
  const touchScreen = matchMedia("(pointer: coarse)");
  const smooth = () => (matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth");
  const maxScroll = () => document.documentElement.scrollHeight - innerHeight;
  const hideBar = (hide) => readerBar.classList.toggle("bar-hidden", hide && form.hidden);
  const INTERACTIVE = "a, button, input, select, textarea, label, summary, dialog, [tabindex], " +
    ".gloss, .gloss-pop, .reader-bar, .trim-fab, .chapter-nav, .gap-notice";

  function goChapter(dir) {
    const link = document.querySelector(`a[rel="${dir > 0 ? "next" : "prev"}"]`);
    // Going back from the top of a chapter lands at the end of the one before.
    if (link) location.href = link.href + (dir < 0 && settings.tap === "page" ? "#end" : "");
  }
  function turnPage(dir) {
    const overlap = 2 * (parseFloat(getComputedStyle(chapterBody).lineHeight) || 30);
    if (dir > 0) {
      if (scrollY >= maxScroll() - 2) return goChapter(1);
      hideBar(true);
      const progressLine = 3; // what stays of the bar when it's hidden
      scrollBy({ top: innerHeight - progressLine - overlap, behavior: smooth() });
    } else {
      if (scrollY <= 2) return goChapter(-1);
      scrollBy({ top: -(innerHeight - readerBar.offsetHeight - overlap), behavior: smooth() });
    }
  }

  let pointer = "mouse";
  addEventListener("pointerdown", (e) => { pointer = e.pointerType; }, { capture: true, passive: true });
  // In the capture phase, before the glossary's own click handlers: a tap that closes the
  // glossary popup or ends a selection does just that.
  document.addEventListener("click", (e) => {
    if (pointer !== "touch" || e.target.closest(INTERACTIVE)) return;
    if (!pop.hidden || getSelection().toString() || !form.hidden) return;
    const x = e.clientX / innerWidth;
    if (x > 0.3 && x < 0.7) return hideBar(!readerBar.classList.contains("bar-hidden"));
    if (settings.tap === "off") return;
    const dir = x < 0.3 ? -1 : 1;
    if (settings.tap === "chapter") goChapter(dir); else turnPage(dir);
  }, { capture: true });

  let lastY = scrollY;
  addEventListener("scroll", () => {
    const dy = scrollY - lastY;
    if (Math.abs(dy) < 6) return;
    lastY = scrollY;
    if (touchScreen.matches) hideBar(dy > 0 && scrollY > readerBar.offsetHeight);
  }, { passive: true });
  toggle.addEventListener("click", () => hideBar(false));

  // What language a raw Chinese, Japanese or Korean text is in ("" for anything else).
  function guessLang(text) {
    const count = (re) => (text.match(re) || []).length;
    const letters = count(/\p{L}/gu) || 1;
    if (count(/\p{Script=Hangul}/gu) / letters > 0.3) return "ko";
    if (count(/[\p{Script=Hiragana}\p{Script=Katakana}]/gu) / letters > 0.1) return "ja";
    if (count(/\p{Script=Han}/gu) / letters > 0.3) return "zh";
    return "";
  }
  const chapterLang = () => guessLang(chapterBody.textContent.slice(0, 3000));

  // ---- trim selected text, add it to the glossary, or look it up -----------------
  const fab = document.getElementById("selection-actions");
  const dialog = document.getElementById("trim-dialog");
  const glossDialog = document.getElementById("gloss-dialog");
  const chapterBody = article.querySelector(".chapter-body");
  const selectedText = () => {
    const sel = getSelection();
    if (!sel || sel.isCollapsed || !sel.rangeCount) return "";
    const range = sel.getRangeAt(0);
    if (!chapterBody.contains(range.commonAncestorContainer)) return "";
    return sel.toString().replace(/\s+/g, " ").trim();
  };
  document.addEventListener("selectionchange", () => {
    const text = selectedText();
    if (!text) { fab.hidden = true; return; }
    const rect = getSelection().getRangeAt(0).getBoundingClientRect();
    fab.style.top = (scrollY + rect.bottom + 8) + "px";
    fab.style.left = Math.max(scrollX + 8, Math.min(scrollX + rect.left, scrollX + innerWidth - 300)) + "px";
    // A word or a few, not a passage.
    if (defineButton) defineButton.hidden = text.length > 60 || text.split(" ").length > 4;
    fab.hidden = false;
  });
  fab.addEventListener("mousedown", (e) => e.preventDefault()); // keep the selection
  document.getElementById("trim-selection").addEventListener("click", () => {
    dialog.querySelector("textarea").value = selectedText();
    fab.hidden = true;
    dialog.showModal();
  });
  document.getElementById("gloss-selection").addEventListener("click", () => {
    const text = selectedText().slice(0, 200);
    fab.hidden = true;
    openGlossDialog(text, { guess: true });
  });
  const defineButton = document.getElementById("define-selection");
  defineButton?.addEventListener("click", () => {
    const text = selectedText();
    const rect = getSelection().getRangeAt(0).getBoundingClientRect();
    fab.hidden = true;
    if (text) showDefinition(text, rect);
  });
  document.getElementById("trim-cancel").addEventListener("click", () => dialog.close());
  for (const b of document.querySelectorAll("dialog [data-close]")) {
    b.addEventListener("click", () => b.closest("dialog").close());
  }

  // Add the selection as a new term, or as another name for one already in the glossary.
  const termForm = document.getElementById("gloss-term-form");
  const aliasForm = document.getElementById("gloss-alias-form");
  const setMode = (mode) => {
    const radio = glossDialog.querySelector(`[name="gloss-mode"][value="${mode}"]`);
    if (radio) radio.checked = true;
    termForm.hidden = mode === "alias";
    if (aliasForm) aliasForm.hidden = mode !== "alias";
  };
  glossDialog.addEventListener("change", (e) => { if (e.target.name === "gloss-mode") setMode(e.target.value); });
  aliasForm?.addEventListener("submit", () => {
    aliasForm.action = `/glossary/${aliasForm.elements.term_id.value}/alias`;
  });
  // The term a name most likely belongs to: one sharing a word with it ("Ashdown", "Mira Ashdown").
  function likelyTerm(text) {
    const words = (t) => t.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 1);
    const mine = new Set(words(text));
    if (!aliasForm || !mine.size) return null;
    const options = [...aliasForm.elements.term_id.options];
    if (options.some((o) => o.text.toLowerCase() === text.toLowerCase())) return null; // already a term
    return options.find((o) => words(o.text).some((w) => mine.has(w))) || null;
  }
  function openGlossDialog(text, { guess = false, description = "" } = {}) {
    termForm.elements.term.value = text;
    termForm.elements.description.value = description;
    const match = guess ? likelyTerm(text) : null;
    if (aliasForm) {
      aliasForm.elements.alias.value = text;
      if (match) aliasForm.elements.term_id.value = match.value;
    }
    setMode(match ? "alias" : "term");
    glossDialog.showModal();
    (match ? aliasForm.querySelector("[type=submit]") : termForm.elements.description).focus();
  }

  // Edit a term without leaving the chapter.
  const editDialog = document.getElementById("gloss-edit-dialog");
  function openEditDialog(id) {
    const entry = glossary[id];
    const f = editDialog.querySelector("form");
    f.action = `/glossary/${id}/edit`;
    f.elements.term.value = entry.term;
    f.elements.category.value = entry.category || "";
    f.elements.aliases.value = (entry.aliases || []).join("\n");
    f.elements.description.value = entry.description || "";
    f.elements.ignore_case.checked = !!entry.ignore_case;
    editDialog.querySelector(".gloss-page-link").href = `/novel/${article.dataset.novelId}/glossary#term-${id}`;
    editDialog.showModal();
    f.elements.description.focus();
  }

  // ---- glossary ------------------------------------------------------------------
  // Terms are marked by the server; hovering, focusing or tapping one shows what it is.
  const glossary = JSON.parse(document.getElementById("glossary-data").textContent || "{}");
  const pop = document.getElementById("gloss-pop");
  const seen = new Set();
  const marks = [...chapterBody.querySelectorAll(".gloss")];
  for (const el of marks) {
    if (!seen.has(el.dataset.gloss)) { seen.add(el.dataset.gloss); el.classList.add("gloss-first"); }
  }
  const active = (el) => {
    const mode = settings.gloss;
    return el && mode !== "off" && (mode !== "first" || el.classList.contains("gloss-first"));
  };
  // Only marked terms can be reached with Tab.
  const updateMarks = () => marks.forEach((el) => {
    // (No role="button": the page's styles would draw each one as a button.)
    if (active(el)) { el.tabIndex = 0; el.setAttribute("aria-describedby", "gloss-pop"); }
    else { el.removeAttribute("tabindex"); el.removeAttribute("aria-describedby"); }
  });
  updateMarks();
  let shownFor = null, pinned = false, hideTimer;
  function showGloss(el) {
    const entry = glossary[el.dataset.gloss];
    if (!entry) return;
    clearTimeout(hideTimer);
    pop.replaceChildren();
    const head = document.createElement("strong");
    head.textContent = entry.term;
    pop.append(head);
    if (entry.category) {
      const cat = document.createElement("small");
      cat.className = "muted";
      cat.textContent = " · " + entry.category;
      pop.append(cat);
    }
    const desc = document.createElement("p");
    desc.textContent = entry.description || "No description yet.";
    if (!entry.description) desc.className = "muted";
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Edit";
    edit.className = "gloss-edit link-button";
    const id = el.dataset.gloss;
    edit.addEventListener("click", () => { hideGloss(); openEditDialog(id); });
    pop.append(desc, edit);
    placePop(el.getBoundingClientRect());
    shownFor = el;
  }
  // Below the word if there's room, else above it.
  function placePop(r) {
    pop.hidden = false;
    const width = Math.min(360, innerWidth - 16);
    pop.style.width = width + "px";
    pop.style.left = Math.max(8, Math.min(r.left, innerWidth - width - 8)) + scrollX + "px";
    const below = r.bottom + pop.offsetHeight + 8 < innerHeight || r.top < pop.offsetHeight + 8;
    pop.style.top = (below ? r.bottom + 6 : r.top - pop.offsetHeight - 6) + scrollY + "px";
  }

  // Definitions from Wiktionary (asked through Shelf: see dictionary.py), in the same pop-up.
  let lookup = 0;
  async function showDefinition(word, rect) {
    const mine = ++lookup;
    clearTimeout(hideTimer);
    const el = (tag, text, cls) => {
      const e = document.createElement(tag);
      if (text) e.textContent = text;
      if (cls) e.className = cls;
      return e;
    };
    pop.replaceChildren(el("strong", word), el("p", "Looking it up…", "muted"));
    placePop(rect);
    shownFor = null; pinned = true;
    let data, problem;
    try {
      const r = await fetch("/api/define?" + new URLSearchParams({ word, lang: guessLang(word) ? chapterLang() || guessLang(word) : "" }));
      if (r.ok) data = await r.json();
      else problem = (await r.json().catch(() => ({}))).detail || "Couldn't look this up.";
    } catch {
      problem = "Couldn't look this up: you're offline, or Shelf can't be reached.";
    }
    if (mine !== lookup || pop.hidden) return; // closed, or another word looked up since
    if (!data) {
      pop.replaceChildren(el("strong", word), el("p", problem, "muted"));
      placePop(rect);
      return;
    }
    const nodes = [el("strong", data.word)];
    for (const entry of data.entries.slice(0, 8)) {
      const head = [entry.word !== data.word ? entry.word : "", entry.part, entry.language]
        .filter(Boolean).join(" · ");
      const list = el("ol", "", "define-senses");
      for (const sense of entry.senses) {
        const li = el("li", sense.text);
        if (sense.example) li.append(el("span", sense.example, "define-example"));
        list.append(li);
      }
      nodes.push(el("small", head, "define-part"), list);
    }
    const foot = el("p", "", "define-foot");
    const more = el("a", "Wiktionary ↗");
    more.href = data.url; more.target = "_blank"; more.rel = "noopener noreferrer";
    const add = el("button", "Add to glossary", "link-button");
    add.type = "button";
    add.addEventListener("click", () => {
      hideGloss();
      openGlossDialog(word.slice(0, 200), { description: data.entries[0]?.senses[0]?.text || "" });
    });
    foot.append(more, " · ", add);
    nodes.push(foot);
    pop.replaceChildren(...nodes);
    placePop(rect);
  }
  function hideGloss() { pop.hidden = true; shownFor = null; pinned = false; }
  const later = () => { if (!pinned) hideTimer = setTimeout(hideGloss, 200); };

  chapterBody.addEventListener("mouseover", (e) => {
    const el = e.target.closest(".gloss");
    if (active(el) && !pinned) showGloss(el);
  });
  chapterBody.addEventListener("mouseout", (e) => { if (e.target.closest(".gloss")) later(); });
  pop.addEventListener("mouseover", () => clearTimeout(hideTimer));
  pop.addEventListener("mouseout", later);
  chapterBody.addEventListener("focusin", (e) => {
    const el = e.target.closest(".gloss");
    if (active(el)) showGloss(el);
  });
  chapterBody.addEventListener("focusout", (e) => {
    if (e.target.closest(".gloss") && !pop.contains(e.relatedTarget)) later();
  });
  chapterBody.addEventListener("click", (e) => {
    const el = e.target.closest(".gloss");
    if (!active(el) || getSelection().toString()) return;
    if (pinned && shownFor === el) return hideGloss();
    showGloss(el);
    pinned = true;
  });
  chapterBody.addEventListener("keydown", (e) => {
    const el = e.target.closest(".gloss");
    if (active(el) && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); showGloss(el); pinned = true; }
  });
  document.addEventListener("click", (e) => {
    if (!pop.hidden && !pop.contains(e.target) && !e.target.closest(".gloss, .trim-fab")) hideGloss();
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !pop.hidden) hideGloss(); });
  form.addEventListener("input", () => { updateMarks(); if (shownFor && !active(shownFor)) hideGloss(); });

  // ---- progress ------------------------------------------------------------
  const bar = document.getElementById("progress-bar");
  const fraction = () => {
    const max = document.documentElement.scrollHeight - innerHeight;
    return max > 0 ? Math.min(1, Math.max(0, scrollY / max)) : 1;
  };
  const body = () => JSON.stringify({ chapter_id: chapterId, position: fraction() });
  const send = () => fetch("/api/progress", { method: "POST", headers: { "Content-Type": "application/json" }, body: body(), keepalive: true }).catch(() => {});

  let timer;
  addEventListener("scroll", () => {
    bar.style.width = (fraction() * 100).toFixed(1) + "%";
    clearTimeout(timer); timer = setTimeout(send, 800);
  }, { passive: true });
  addEventListener("pagehide", () => navigator.sendBeacon?.("/api/progress", new Blob([body()], { type: "application/json" })));

  // Restore position when resuming (or go to the end, coming back from the next chapter),
  // otherwise mark this chapter as current.
  const resume = Number(article.dataset.resume || 0);
  const toEnd = location.hash === "#end";
  if (toEnd) history.replaceState(null, "", location.pathname + location.search);
  // A chapter loaded ahead in the background (see reader.html) isn't being read yet: it
  // saves your place when it's shown.
  const shown = () => new Promise((resolve) => {
    if (document.prerendering) document.addEventListener("prerenderingchange", resolve, { once: true });
    else resolve();
  });
  addEventListener("load", async () => {
    if (toEnd) scrollTo(0, maxScroll());
    else if (resume > 0 && resume < 1) scrollTo(0, resume * maxScroll());
    bar.style.width = (fraction() * 100).toFixed(1) + "%";
    await shown();
    await send();
    keepNext();
  });

  // Once this chapter's place is saved: browsers that don't load the next chapter ahead
  // themselves ask Shelf's service worker to (see sw.js), and a novel saved offline is
  // topped up.
  function keepNext() {
    const worker = navigator.serviceWorker?.controller;
    // A novel saved for reading offline: the chapters now ahead, and new ones.
    worker?.postMessage({ offline: "sync", novel: article.dataset.novelId });
    const next = article.dataset.next;
    if (!next || HTMLScriptElement.supports?.("speculationrules")) return;
    worker?.postMessage({ keep: next });
  }

  // ---- reading aloud -------------------------------------------------------------
  // With the browser's own voices (the Web Speech API): nothing leaves the device unless the
  // voice chosen is an online one. Reads from the first paragraph on screen, marks the one
  // being read and keeps it in view, then goes on to the next chapter.
  const speech = window.speechSynthesis;
  const listen = document.getElementById("listen");
  const note = document.getElementById("listen-note");
  const say = (text) => { note.textContent = text; note.hidden = !text; };
  if (speech && window.SpeechSynthesisUtterance) {
    listen.hidden = false;
    form.querySelectorAll("[data-speech]").forEach((el) => { el.hidden = false; });
    const CONTINUE = "shelf.listen"; // sessionStorage: the chapter to go on reading aloud
    const BLOCKS = "p, div, li, h1, h2, h3, h4, h5, h6, blockquote, pre, td, th, dt, dd, figcaption, section, article";
    const voiceSelect = form.elements.voice;
    const voices = () => speech.getVoices();
    const docLang = (document.documentElement.lang || "en").toLowerCase().split("-")[0];

    function fillVoices() {
      const list = [...voices()].sort((a, b) =>
        (b.lang.toLowerCase().startsWith(docLang) - a.lang.toLowerCase().startsWith(docLang)) ||
        a.lang.localeCompare(b.lang) || a.name.localeCompare(b.name));
      voiceSelect.length = 1;
      for (const v of list) voiceSelect.add(new Option(`${v.name} (${v.lang})${v.localService ? "" : " · online"}`, v.voiceURI));
      voiceSelect.value = list.some((v) => v.voiceURI === settings.voice) ? settings.voice : "";
    }
    fillVoices();
    speech.addEventListener?.("voiceschanged", fillVoices);

    // What to read: the chapter's title, then each run of text in the body, grouped by the
    // block it's in (so a paragraph is marked as a whole), cut into sentences.
    function blocks() {
      const out = [];
      const title = article.querySelector("h1");
      if (title?.textContent.trim()) out.push({ el: title, text: title.textContent });
      const walker = document.createTreeWalker(chapterBody, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
      let cur = null;
      for (let n; (n = walker.nextNode());) {
        if (n.nodeType === Node.ELEMENT_NODE) {
          if (n.tagName === "BR" && cur) cur.text += "\n";
          continue;
        }
        const parent = n.parentElement;
        if (parent.closest("script, style, rt, rp, [hidden]")) continue;
        let el = parent.closest(BLOCKS);
        if (!el || !chapterBody.contains(el)) el = chapterBody;
        if (!cur || cur.el !== el) out.push(cur = { el, text: "" });
        cur.text += n.data;
      }
      return out.filter((b) => b.text.trim());
    }
    const segmenter = window.Intl?.Segmenter ? new Intl.Segmenter(undefined, { granularity: "sentence" }) : null;
    // Short pieces: some voices stop after about 15 seconds of one utterance.
    function sentences(text) {
      text = text.replace(/\s+/g, " ").trim();
      const parts = segmenter ? [...segmenter.segment(text)].map((s) => s.segment)
        : text.split(/(?<=[.!?。！？…]["'”’」』)]*\s*)/);
      const out = [];
      for (const part of parts) {
        if (out.length && out[out.length - 1].length + part.length < 160) out[out.length - 1] += part;
        else out.push(part);
      }
      return out.map((s) => s.trim()).filter(Boolean);
    }

    let list = [], at = 0, part = 0, parts = [], playing = false, utter = null, lang = "", lock = null;
    const visible = (el) => {
      const r = el.getBoundingClientRect();
      return r.bottom > readerBar.getBoundingClientRect().bottom && r.top < innerHeight;
    };
    const mark = (el) => {
      chapterBody.parentElement.querySelectorAll(".speaking").forEach((m) => m.classList.remove("speaking"));
      if (el && el !== chapterBody) el.classList.add("speaking");
    };
    function setPlaying(on) {
      playing = on;
      listen.setAttribute("aria-pressed", String(on));
      listen.title = on ? "Stop reading aloud" : "Read aloud";
      listen.setAttribute("aria-label", listen.title);
      if (on) { listen.classList.remove("listen-waiting"); say(""); }
      if (on && navigator.wakeLock && !lock) {
        navigator.wakeLock.request("screen").then((l) => { lock = l; l.addEventListener("release", () => { lock = null; }); }, () => {});
      }
      if (!on) { lock?.release().catch(() => {}); mark(null); }
    }

    function start(fromTop) {
      list = blocks();
      if (!list.length) return;
      // Raw Chinese, Japanese or Korean chapters: ask for a voice that speaks the language.
      lang = chapterLang();
      if (fromTop) { at = 0; part = 0; }
      else if (!(list[at] && visible(list[at].el))) { // (else go on from where you stopped)
        // From the first paragraph that starts on screen (the title, at the top of the page),
        // or the one filling it.
        const top = readerBar.getBoundingClientRect().bottom - 4;
        const starts = list.findIndex((b) => { const r = b.el.getBoundingClientRect(); return r.top >= top && r.top < innerHeight; });
        at = scrollY < 2 ? 0 : Math.max(0, starts >= 0 ? starts : list.findIndex((b) => visible(b.el)));
        part = 0;
      }
      parts = sentences(list[at].text);
      setPlaying(true);
      utter = null; // (some browsers end the sentence being cancelled at once: ignore that)
      speech.cancel();
      speakBlock(true);
    }
    function stop() {
      setPlaying(false);
      utter = null;
      speech.cancel();
    }

    function speakBlock(first) {
      const block = list[at];
      const wasVisible = first || visible(list[Math.max(0, at - 1)].el);
      mark(block.el);
      // Follow along, unless you've scrolled away to look at something else.
      const r = block.el.getBoundingClientRect();
      if (wasVisible && (r.top < readerBar.getBoundingClientRect().bottom || r.bottom > innerHeight)) {
        scrollTo({ top: scrollY + r.top - innerHeight * 0.25, behavior: smooth() });
      }
      speakPart();
    }
    function speakPart() {
      const u = new SpeechSynthesisUtterance(parts[part]);
      const voice = voices().find((v) => v.voiceURI === settings.voice);
      if (voice) { u.voice = voice; u.lang = voice.lang; } else if (lang) u.lang = lang;
      u.rate = settings.rate;
      u.onend = () => { if (utter === u) next(); };
      u.onerror = (e) => {
        if (utter !== u || e.error === "interrupted" || e.error === "canceled") return;
        stop();
        // Browsers that only speak after a tap or a click on the page.
        if (e.error === "not-allowed") {
          listen.classList.add("listen-waiting");
          say("Tap the speaker button to go on listening.");
        } else {
          say("Your browser couldn't read this aloud" +
            (voices().length ? ` (${e.error}). Try another voice in the Aa settings.` : ": it has no voices installed."));
        }
      };
      utter = u; // (held on to: some browsers drop an utterance's events once it's collected)
      speech.speak(u);
    }
    function next() {
      if (++part < parts.length) return speakPart();
      part = 0;
      if (++at < list.length) { parts = sentences(list[at].text); return speakBlock(false); }
      stop();
      const link = document.querySelector('a[rel="next"]');
      if (link) {
        try { sessionStorage.setItem(CONTINUE, new URL(link.href).pathname); } catch {}
        location.href = link.href;
      }
    }

    listen.addEventListener("click", () => {
      if (playing) return stop();
      const waiting = listen.classList.contains("listen-waiting");
      listen.classList.remove("listen-waiting");
      start(waiting && scrollY < 2);
    });
    form.addEventListener("input", (e) => {
      // A new voice or speed: say the current sentence again with it.
      if (playing && (e.target.name === "voice" || e.target.name === "rate")) { utter = null; speech.cancel(); speakPart(); }
    });
    document.addEventListener("keydown", (e) => {
      if (e.target.closest("input, select, textarea, button") || e.altKey || e.ctrlKey || e.metaKey) return;
      if (e.key === "l") { e.preventDefault(); listen.click(); }
    });
    document.addEventListener("visibilitychange", () => {
      if (playing && !lock && document.visibilityState === "visible") setPlaying(true);
    });
    addEventListener("pagehide", () => speech.cancel());

    // Coming from the end of the chapter before, read on (once this page is shown).
    shown().then(() => {
      let go = false;
      try { go = sessionStorage.getItem(CONTINUE) === location.pathname; sessionStorage.removeItem(CONTINUE); } catch {}
      if (go) start(true);
    });
  }
})();
