const base = "http://127.0.0.1:8765";

async function bridgeHeaders(json = false) {
  const stored = await chrome.storage.local.get("bridgeToken");
  const token = typeof stored.bridgeToken === "string" ? stored.bridgeToken.trim() : "";
  if (!/^[A-Za-z0-9_-]{32,128}$/.test(token)) return null;
  const headers = json ? {"Content-Type": "application/json"} : {};
  headers["X-YAA-Token"] = token;
  return headers;
}

async function post(path, data, headers) {
  return fetch(base + path, {method: "POST", headers, body: JSON.stringify(data)});
}

async function hello() {
  try {
    const tabs = await chrome.tabs.query({});
    const headers = await bridgeHeaders(true);
    if (headers) await post("/hello", {browser: navigator.userAgent, tabs: tabs.length}, headers);
  } catch (_) {}
}

async function activeTab() {
  const tabs = await chrome.tabs.query({active: true, currentWindow: true});
  if (!tabs.length) throw new Error("No active tab");
  return tabs[0];
}

async function inTab(tabId, func, args=[]) {
  const results = await chrome.scripting.executeScript({target: {tabId}, func, args});
  return results && results.length ? results[0].result : null;
}

async function waitForTab(tabId, timeoutMs=20000) {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    const tab = await chrome.tabs.get(tabId);
    if (tab.status === "complete") return tab;
    await new Promise(r => setTimeout(r, 250));
  }
  throw new Error("Page did not finish loading before the timeout");
}

async function discoverFacebookGroups(limit, deep=false) {
  const tab = await chrome.tabs.create({url: "https://www.facebook.com/groups/joins/", active: false});
  try {
    await waitForTab(tab.id, deep ? 25000 : 8000);
    const result = await inTab(tab.id, async (wanted, fullScan) => {
      const sleep = ms => new Promise(r => setTimeout(r, ms));
      const blocked = () => {
        const u = String(location.href || "").toLowerCase();
        return u.includes("/login") || u.includes("/checkpoint") ||
          !!document.querySelector("input[name='email'],input[name='pass']");
      };
      if (blocked()) return {ok:false, error:"facebook_login_required", groups:[], url:location.href};

      const reserved = new Set(["feed","discover","create","joins","for_you","notifications","gaming","category","search","membership","requests"]);
      const found = new Map();
      const scan = () => {
        for (const a of document.querySelectorAll("a[href*='/groups/']")) {
          let u;
          try { u = new URL(a.href || a.getAttribute("href") || "", location.href); }
          catch (_) { continue; }
          if (!/(^|\.)facebook\.com$/i.test(u.hostname)) continue;
          const parts = u.pathname.split("/").filter(Boolean);
          if (parts.length < 2 || parts[0].toLowerCase() !== "groups") continue;
          const slug = String(parts[1] || "").trim();
          if (!slug || reserved.has(slug.toLowerCase())) continue;
          const raw = String(a.innerText || a.textContent || a.getAttribute("aria-label") || a.getAttribute("title") || "").trim();
          const name = raw.split(/\r?\n/).map(x => x.replace(/\s+/g," ").trim()).find(Boolean) || "";
          if (!name) continue;
          const url = `https://www.facebook.com/groups/${slug}`;
          if (!found.has(url)) found.set(url, {name:name.slice(0,180), url});
          if (found.size >= wanted) return true;
        }
        return false;
      };

      let stagnant = 0;
      let previous = 0;
      for (let round=0; round<(fullScan ? 24 : 5); round++) {
        if (scan()) break;
        if (found.size === previous) stagnant++; else stagnant = 0;
        previous = found.size;
        if (stagnant >= (fullScan ? 4 : 2)) break;
        window.scrollBy(0, Math.max(1500, Math.floor(window.innerHeight * 1.8)));
        await sleep(fullScan ? 900 : 350);
        if (blocked()) return {ok:false, error:"facebook_checkpoint_or_login", groups:[...found.values()], url:location.href};
      }
      scan();
      return {ok:true, groups:[...found.values()].slice(0,wanted), url:location.href};
    }, [Math.max(1, Math.min(1000, Number(limit || 500))), deep]);
    return result || {ok:false, error:"empty_discovery_result", groups:[]};
  } finally {
    try { await chrome.tabs.remove(tab.id); } catch (_) {}
  }
}

async function facebookSession() {
  const tab = await chrome.tabs.create({url: "https://www.facebook.com/me", active: false});
  try {
    await waitForTab(tab.id, 8000);
    const result = await inTab(tab.id, async () => {
      const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
      for (let attempt = 0; attempt < 8; attempt++) {
        const url = new URL(location.href);
        const path = url.pathname.toLowerCase();
        if (!/(^|\.)facebook\.com$/i.test(url.hostname)) {
          return {ok: false, status: "unknown", error: "unexpected_facebook_redirect"};
        }
        if (/^\/(checkpoint|two_step_verification)(?:\/|$)/.test(path)) {
          return {ok: true, status: "checkpoint", url: location.href};
        }
        if (/^\/(login|recover|reg)(?:\/|\.|$)/.test(path) ||
            document.querySelector("input[name='email'],input[name='pass']")) {
          return {ok: true, status: "not_connected", url: location.href};
        }
        const account = document.querySelector(
          '[role="button"][aria-label="Account"], [role="button"][aria-label="Your profile"], ' +
          '[role="button"][aria-label="حسابك"], [role="button"][aria-label="ملفك الشخصي"]');
        // A profile URL can be public. Only rendered account controls provide
        // positive evidence that this browser has an authenticated session.
        if (account) {
          return {ok: true, status: "connected", url: location.href};
        }
        if (attempt < 7) await sleep(250);
      }
      return {ok: false, status: "unknown", error: "facebook_session_unverified", url: location.href};
    });
    return result || {ok: false, status: "unknown", error: "empty_session_result"};
  } finally {
    try { await chrome.tabs.remove(tab.id); } catch (_) {}
  }
}

async function facebookPageResults(name, expiresAt) {
  const tab = await activeTab();
  const query = String(name || "").trim();
  if (!query || query.length > 180) return {ok:false, error:"invalid_page_name"};
  const search = new URL("https://www.facebook.com/search/pages/");
  search.searchParams.set("q", query);
  await chrome.tabs.update(tab.id, {url: search.href});
  const deadline = Math.min(Date.now() + 12000, expiresAt ? expiresAt * 1000 : Infinity);
  let previousMatches = "";
  while (Date.now() < deadline) {
    const current = await chrome.tabs.get(tab.id);
    if (current.status === "complete") {
      const inspected = await inTab(tab.id, (query, expectedQuery) => {
        const url = new URL(location.href);
        if (url.hostname !== "www.facebook.com") return {blocked:true};
        if (url.pathname.startsWith("/login") || url.pathname.startsWith("/checkpoint")) return {blocked:true};
        if (url.pathname.replace(/\/$/, "") !== "/search/pages"
            || url.searchParams.get("q") !== expectedQuery) return {moved:true};
        const normalize = value => value.normalize("NFKC").toLowerCase()
          .replace(/[أإآٱ]/g, "ا").replace(/[\u064b-\u065f\u0670\u0640]/g, "").replace(/\s+/g, " ").trim();
        const matches = new Map();
        for (const link of document.querySelectorAll("main a[href], [role=main] a[href]")) {
          const name = (link.innerText || link.getAttribute("aria-label") || "").trim();
          if (!name || normalize(name) !== normalize(query) || !link.getClientRects().length) continue;
          const href = new URL(link.href);
          if (href.origin !== url.origin || !/^\/[a-z0-9._-]+\/?$/i.test(href.pathname)) continue;
          if (/^\/(?:profile\.php|search|login|checkpoint|groups|pages|watch|events|marketplace|reel|gaming|help|share|photo|feed)\/?$/i.test(href.pathname)) continue;
          const canonical = href.origin + href.pathname.replace(/\/$/, "");
          matches.set(canonical, {name, url:canonical});
          if (matches.size > 5) break;
        }
        return {matches:[...matches.values()]};
      }, [query, query]);
      if (inspected?.blocked || inspected?.moved) return {ok:false, error:"search_not_available"};
      if (inspected?.matches?.length) {
        const key = JSON.stringify(inspected.matches);
        if (key === previousMatches) return {ok:true, tabId:tab.id, query, matches:inspected.matches};
        previousMatches = key;
      } else {
        previousMatches = "";
      }
    }
    await new Promise(resolve => setTimeout(resolve, 600));
  }
  return {ok:true, matches:[]};
}

async function openFacebookPageResult(args) {
  const tab = await activeTab();
  if (tab.id !== args.tabId) return {ok:false, error:"active_tab_changed"};
  const target = new URL(args.url);
  if (target.origin !== "https://www.facebook.com") return {ok:false, error:"invalid_result"};
  const visible = await inTab(tab.id, (url, query, name) => {
    const current = new URL(location.href);
    if (current.origin !== "https://www.facebook.com" || current.pathname.replace(/\/$/, "") !== "/search/pages"
        || current.searchParams.get("q") !== query) return false;
    return [...document.querySelectorAll("main a[href], [role=main] a[href]")].some(link => {
      const href = new URL(link.href);
      return href.origin + href.pathname.replace(/\/$/, "") === url
          && (link.innerText || link.getAttribute("aria-label") || "").trim() === name
          && link.getClientRects().length;
    });
  }, [target.href, args.query, args.name]);
  if (!visible) return {ok:false, error:"result_not_visible"};
  await chrome.tabs.update(tab.id, {url:target.href});
  const loaded = await waitForTab(tab.id, 10000);
  const actual = new URL(loaded.url);
  const confirmed = actual.origin === target.origin && actual.pathname.replace(/\/$/, "") === target.pathname.replace(/\/$/, "");
  return {ok:confirmed, url:confirmed ? actual.origin + actual.pathname : ""};
}

// Keep the document ID inside this worker. A restart invalidates the review.
let draftTarget = null;

async function chatDraft(command) {
  const x = command.arguments || {};
  const preparing = command.action === "prepare_chatgpt_draft";
  const previous = draftTarget;
  draftTarget = null;
  const changed = {ok:false, error:"draft_changed"};
  const expired = {ok:false, error:"draft_expired"};
  if (typeof x.nonce !== "string" || !/^[a-f0-9]{32}$/.test(x.nonce)) return changed;
  if (!Number.isFinite(command.expires_at) || Date.now() >= command.expires_at * 1000) return expired;
  const tab = await activeTab();
  if (!tab || typeof tab.url !== "string" || new URL(tab.url).origin !== "https://chatgpt.com") return changed;
  if (preparing) {
    const deadline = Date.now() + 15000;
    const [frame] = await chrome.scripting.executeScript({
      target:{tabId:tab.id, frameIds:[0]}, world:"ISOLATED",
      args:[x.nonce, tab.url, deadline, command.expires_at],
      func:(nonce, url, deadline, expiresAt) => {
        if (location.href !== url || location.origin !== "https://chatgpt.com" ||
            !document.hasFocus() || Date.now() >= expiresAt * 1000) return false;
        const selector = '#prompt-textarea[contenteditable="true"], textarea#prompt-textarea';
        const editor = document.querySelector(selector);
        if (!editor || editor !== document.activeElement || editor.disabled || editor.readOnly) return false;
        const read = () => (editor.tagName === "TEXTAREA" ? editor.value : editor.innerText).replace(/\r\n/g, "\n");
        const before = read();
        if (before.length > 32000) return false;
        const textarea = editor.tagName === "TEXTAREA";
        const selection = textarea ? null : document.getSelection();
        if (textarea ? editor.selectionStart !== editor.selectionEnd :
            !selection?.isCollapsed || !editor.contains(selection.anchorNode)) return false;
        const caret = textarea ? editor.selectionStart : selection.anchorOffset;
        const node = selection?.anchorNode;
        globalThis.__yaaDraftReview?.clear();
        const clear = () => {
          if (globalThis.__yaaDraftReview?.nonce === nonce) delete globalThis.__yaaDraftReview;
          editor.removeEventListener("blur", clear);
          editor.removeEventListener("input", clear);
          globalThis.removeEventListener("pagehide", clear);
          globalThis.removeEventListener("blur", clear);
        };
        const insert = (text, expires) => {
          clear();
          const current = textarea ? null : document.getSelection();
          if (Date.now() >= Math.min(deadline, expires * 1000)) return {ok:false, error:"draft_expired"};
          if (!document.hasFocus() || location.href !== url || editor !== document.activeElement ||
              editor !== document.querySelector(selector) || editor.disabled || editor.readOnly ||
              read() !== before || (textarea ? editor.selectionStart !== caret || editor.selectionEnd !== caret :
                !current?.isCollapsed || current.anchorNode !== node || current.anchorOffset !== caret)) {
            return {ok:false, error:"draft_changed"};
          }
          const inserted = document.execCommand("insertText", false, text);
          const after = read();
          const normalized = text.replace(/\r\n/g, "\n");
          if (!inserted || location.href !== url || document.querySelector(selector) !== editor ||
              after.length !== before.length + normalized.length) return {ok:false};
          if (textarea) return {ok:after === before.slice(0, caret) + normalized + before.slice(caret)};
          // Verify that removing exactly the inserted text restores the original.
          let prefix = 0;
          while (prefix < before.length && before[prefix] === after[prefix]) prefix++;
          const offset = after.lastIndexOf(normalized, prefix);
          return {ok:offset >= 0 && before === after.slice(0, offset) + after.slice(offset + normalized.length)};
        };
        globalThis.__yaaDraftReview = {nonce, clear, insert};
        editor.addEventListener("blur", clear);
        editor.addEventListener("input", clear);
        globalThis.addEventListener("pagehide", clear);
        globalThis.addEventListener("blur", clear);
        setTimeout(clear, 15000);
        return true;
      },
    });
    if (frame?.result !== true || !frame.documentId || frame.frameId !== 0) {
      return {ok:false, error:"editor_not_focused"};
    }
    draftTarget = {nonce:x.nonce, tabId:tab.id, url:tab.url, documentId:frame.documentId, deadline};
    setTimeout(() => {
      if (draftTarget?.nonce === x.nonce) draftTarget = null;
    }, 15000);
    return {ok:true, nonce:x.nonce};
  }
  if (!previous || previous.nonce !== x.nonce || previous.tabId !== tab.id || previous.url !== tab.url) return changed;
  if (Date.now() >= previous.deadline) return expired;
  if (typeof x.text !== "string" || !x.text || x.text.length > 4000 || x.text.includes("\0")) return changed;
  const [frame] = await chrome.scripting.executeScript({
    target:{tabId:tab.id, documentIds:[previous.documentId]}, world:"ISOLATED",
    args:[x.nonce, x.text, command.expires_at],
    func:(nonce, text, expires) => {
      const review = globalThis.__yaaDraftReview;
      if (!review || review.nonce !== nonce) return {ok:false, error:"draft_changed"};
      return review.insert(text, expires);
    },
  });
  return frame?.result || {ok:false};
}

async function execute(command) {
  const a = command.action;
  const x = command.arguments || {};
  if (a === "prepare_chatgpt_draft" || a === "apply_chatgpt_draft") return chatDraft(command);
  if (a === "facebook_page_results") return facebookPageResults(x.name, command.expires_at);
  if (a === "open_facebook_page_result") return openFacebookPageResult(x);
  if (a === "open_url") {
    let target;
    try {
      if (typeof x.url !== "string" || !/^https?:\/\//i.test(x.url.trim())) throw new Error();
      target = new URL(x.url.trim());
    } catch (_) {
      return {ok:false, error:"invalid_navigation_url"};
    }
    if (!/^https?:$/.test(target.protocol) || !target.hostname || target.username || target.password) {
      return {ok:false, error:"invalid_navigation_url"};
    }
    const tab = await chrome.tabs.create({url: target.href, active: x.active !== false});
    return {ok: true, tabId: tab.id, url: tab.url || target.href};
  }
  if (a === "probe_url") {
    const r = await fetch(String(x.url || ""), {credentials: "include", redirect: "follow"});
    const text = await r.text();
    return {ok: r.ok, status: r.status, url: r.url, text: text.slice(0, Number(x.max_chars || 5000))};
  }
  if (a === "facebook_session") {
    return facebookSession();
  }
  if (a === "discover_facebook_groups") {
    return discoverFacebookGroups(x.limit, x.deep === true);
  }
  if (a === "click_text" && (typeof x.text !== "string" || !x.text.trim())) {
    return {ok:false, error:"click_target_required"};
  }
  if ((a === "click_selector" || a === "type_selector")
      && (typeof x.selector !== "string" || !x.selector.trim())) {
    return {ok:false, error:"selector_required"};
  }
  const tab = await activeTab();
  if (a === "active_page") {
    const info = await inTab(tab.id, () => ({url: location.href, title: document.title, text: (document.body?.innerText || "").slice(0, 5000)}));
    return {ok: true, tabId: tab.id, ...info};
  }
  if (a === "extract_links") {
    const result = await inTab(tab.id, (needle, limit) => {
      const out=[]; const n=String(needle||"").toLowerCase();
      for (const el of document.querySelectorAll("a[href]")) {
        const href=el.href||""; const text=(el.innerText||el.textContent||"").trim();
        if (!n || href.toLowerCase().includes(n) || text.toLowerCase().includes(n)) out.push({text,href});
        if (out.length>=limit) break;
      }
      return out;
    }, [String(x.contains || ""), Math.min(1000, Number(x.limit || 200))]);
    return {ok: true, links: result || []};
  }
  if (a === "click_selector") {
    const ok = await inTab(tab.id, (selector) => { const el=document.querySelector(selector); if(!el)return false; el.click(); return true; }, [String(x.selector||"")]);
    return {ok: !!ok};
  }
  if (a === "click_text") {
    const ok = await inTab(tab.id, (needle) => {
      const n=String(needle||"").trim().toLowerCase();
      const els=[...document.querySelectorAll("button,a,[role=button]")];
      const el=els.find(e => (e.innerText||e.textContent||"").trim().toLowerCase().includes(n));
      if(!el)return false; el.click(); return true;
    }, [String(x.text||"")]);
    return {ok: !!ok};
  }
  if (a === "type_selector") {
    const ok = await inTab(tab.id, (selector, value) => {
      const el=document.querySelector(selector); if(!el)return false; el.focus();
      const setter=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value")?.set;
      if(setter)setter.call(el,String(value)); else el.value=String(value);
      el.dispatchEvent(new Event("input",{bubbles:true})); el.dispatchEvent(new Event("change",{bubbles:true})); return true;
    }, [String(x.selector||""), String(x.value||"")]);
    return {ok: !!ok};
  }
  throw new Error("Unsupported action");
}

// One command at a time: overlapping intervals must never drive different pages
// concurrently while a previous discovery or click is still running.
let polling = false;
let pendingResult = null;

async function deliverResult() {
  const headers = await bridgeHeaders(true);
  // Changing the pairing must never redirect a previous session's page data.
  if (!headers || headers["X-YAA-Token"] !== pendingResult.token) {
    pendingResult = null;
    return;
  }
  const ack = await post("/command-result", pendingResult.payload, headers);
  if (ack.ok) {
    pendingResult = null;
  } else if (ack.status === 413 || ack.status === 400) {
    // A permanent payload rejection would otherwise block every later command.
    // Report a small failure once, retaining it across transient outages.
    if (pendingResult.fallback) {
      pendingResult = null;
    } else {
      pendingResult.fallback = true;
      pendingResult.payload.result = {ok: false, error: ack.status === 413 ? "result_too_large" : "invalid_result"};
    }
  }
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    // Keep a completed result until the app acknowledges it. A transient bridge
    // failure must not lose the result or cause the command to run twice.
    if (pendingResult) {
      await deliverResult();
      if (pendingResult) return;
    }
    const headers = await bridgeHeaders();
    if (!headers) return;
    const token = headers["X-YAA-Token"];
    // POST supplies an extension Origin even where a GET omits it.
    let r = await post("/next-command", {}, {...headers, "Content-Type": "application/json"});
    if (r.status === 404) r = await fetch(base + "/next-command", {headers});
    if (!r.ok) return;
    const data = await r.json();
    if (data.command) {
      const current = await bridgeHeaders();
      if (!current || current["X-YAA-Token"] !== token) return;
      let result;
      try {
        if (data.command.expires_at && Date.now() >= data.command.expires_at * 1000) {
          result = {ok: false, error: "command_expired"};
        } else {
          result = await execute(data.command);
        }
      }
      catch (e) { result = {ok: false, error: String(e && e.message || e)}; }
      pendingResult = {token, payload: {id: data.command.id, result}};
      await deliverResult();
    }
  } catch (_) {
    // The desktop app can be closed; the next wakeup will reconnect.
  } finally {
    polling = false;
  }
}

const WAKE_ALARM = "yaa-browser-bridge";
async function wakeBridge() {
  try {
    // Unlike setInterval, alarms survive Manifest V3 worker suspension. Chrome
    // 120+ supports 30-second alarms; older browsers may clamp this to a minute.
    await chrome.alarms.create(WAKE_ALARM, {periodInMinutes: 0.5});
  } catch (_) {}
  await hello();
  await poll();
}

// Register listeners synchronously, before any asynchronous startup work.
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === WAKE_ALARM) {
    void hello();
    void poll();
  }
});
chrome.runtime.onStartup.addListener(() => { void wakeBridge(); });
chrome.runtime.onInstalled.addListener(() => { void wakeBridge(); });
chrome.action.onClicked.addListener(() => { void wakeBridge(); });

void wakeBridge();
setInterval(hello, 3000);
setInterval(poll, 650);
