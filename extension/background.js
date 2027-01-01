"use strict";

const ENDPOINT = "http://127.0.0.1:8765";
// A browser update may arrive before the desktop update.
let serviceHeader = "X-Daybloom";
const HEARTBEAT_ALARM = "daybloom-heartbeat";
const FETCH_TIMEOUT_MS = 2000;
const DEDUP_WINDOW_MS = 4000;
const extension = globalThis.browser || globalThis.chrome;

const ICONS = {
  active: { 16: "icons/icon16.png", 32: "icons/icon32.png" },
  paused: { 16: "icons/paused16.png", 32: "icons/paused32.png" },
  offline: { 16: "icons/offline16.png", 32: "icons/offline32.png" },
};

// Privacy rule: never persist browsing titles, URLs, domains, or legacy port keys.
extension.storage.local.remove(["lastState", "port"]).catch(() => {});

let sequence = 0;
let lastSentSig = "";
let lastSentAt = 0;
let currentIconState = "";
let cachedBrowser = "";

// In-memory diagnostics only (cleared automatically on service worker restart).
const diag = {
  connected: false,
  paused: false,
  serviceVersion: "",
  lastReportAt: 0,
  lastHeartbeatAt: 0,
  lastError: "",
  lastMethod: "none",
  browser: "",
};

function parseDomain(rawUrl) {
  if (!rawUrl) return null;
  try {
    const url = new URL(rawUrl);
    if (url.protocol === "http:" || url.protocol === "https:") {
      return url.hostname.toLowerCase().replace(/^www\./, "").replace(/\.+$/, "");
    }
    if (url.protocol === "file:") return "Local files";
    return "Browser pages";
  } catch {
    return null;
  }
}

function browserName() {
  if (cachedBrowser) return cachedBrowser;
  const ua = typeof navigator !== "undefined" ? (navigator.userAgent || "") : "";
  const brands = (typeof navigator !== "undefined" && navigator.userAgentData?.brands) || [];
  const hasBrand = (needle) => brands.some((b) => String(b.brand || "").toLowerCase().includes(needle));
  if ((typeof navigator !== "undefined" && navigator.brave) || hasBrand("brave")) {
    cachedBrowser = "brave.exe";
  } else if (ua.includes("Edg/") || hasBrand("edge")) {
    cachedBrowser = "msedge.exe";
  } else if (ua.includes("OPR/") || hasBrand("opera")) {
    cachedBrowser = "opera.exe";
  } else if (ua.includes("Vivaldi/") || hasBrand("vivaldi")) {
    cachedBrowser = "vivaldi.exe";
  } else if (ua.includes("Firefox/")) {
    cachedBrowser = "firefox.exe";
  } else {
    cachedBrowser = "chrome.exe";
  }
  return cachedBrowser;
}

async function resolveBrowserName() {
  if (cachedBrowser) return cachedBrowser;
  try {
    if (typeof navigator !== "undefined" && navigator.brave && typeof navigator.brave.isBrave === "function") {
      if (await navigator.brave.isBrave()) {
        cachedBrowser = "brave.exe";
        return cachedBrowser;
      }
    }
  } catch {
    // Fall back to synchronous UA/brands check below.
  }
  return browserName();
}

function setToolbarIcon(state) {
  const next = ICONS[state] ? state : "active";
  if (next === currentIconState) return;
  currentIconState = next;
  try {
    if (extension.action && typeof extension.action.setIcon === "function") {
      extension.action.setIcon({ path: ICONS[next] }).catch(() => {});
    }
  } catch {
    // Ignore in environments without extension.action (e.g. unit test mocks).
  }
}

async function getActiveTab() {
  try {
    const tabs = await extension.tabs.query({ active: true, lastFocusedWindow: true });
    return tabs && tabs.length ? tabs[0] : null;
  } catch {
    return null;
  }
}

// The tab's favicon URL may be remote. Use it only as a presence flag.
// _favicon is private to the extension and uses the browser's existing cache.
async function shareIcon(tab, body, serial, signal) {
  if (body.browser === "firefox.exe") return; // Chromium's private favicon cache has no Firefox equivalent.
  if (!tab?.favIconUrl || tab.incognito || !body.domain || !/^https?:\/\//i.test(tab.url)) return;
  const local = new URL(extension.runtime.getURL("/_favicon/"));
  local.searchParams.set("pageUrl", tab.url);
  local.searchParams.set("size", "32");
  const icon = await fetch(local.href, {redirect: "error", signal});
  if (!icon.ok) return;
  const bytes = new Uint8Array(await icon.arrayBuffer());
  if (!bytes.length || bytes.length > 16384 || serial !== sequence) return;
  const png = btoa(String.fromCharCode(...bytes));
  if (!png.startsWith("iVBORw0KGgo")) return;
  await fetch(ENDPOINT + "/api/favicon", {
    method: "POST", redirect: "error", signal,
    headers: {[serviceHeader]: "1", "Content-Type": "application/json"},
    body: JSON.stringify({domain: body.domain, browser: body.browser, png}),
  });
}

async function report(opts = {}) {
  const force = Boolean(opts && opts.force);
  const n = ++sequence;
  const browser = await resolveBrowserName();
  diag.browser = browser;

  const tab = await getActiveTab();
  if (n !== sequence) return { ok: false, reason: "superseded" };

  const incognito = Boolean(tab?.incognito);
  const body = {
    title: incognito ? "" : String(tab?.title || "").slice(0, 1500),
    domain: incognito ? "" : (parseDomain(tab?.url || tab?.pendingUrl) || ""),
    audible: !incognito && Boolean(tab?.audible),
    incognito,
    browser,
  };

  // Suppress rapid duplicate events for the exact same active tab state.
  const sig = JSON.stringify(body);
  const now = Date.now();
  if (!force && diag.connected && !diag.paused && sig === lastSentSig && now - lastSentAt < DEDUP_WINDOW_MS) {
    return { ok: true, deduped: true };
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const health = await fetch(`${ENDPOINT}/api/health`, {
      headers: {"X-Daybloom": "1"},
      cache: "no-store",
      redirect: "error",
      signal: controller.signal,
    });
    if (!health.ok) {
      diag.connected = false;
      diag.lastError = `Health check failed (HTTP ${health.status})`;
      setToolbarIcon("offline");
      return { ok: false, status: health.status };
    }
    const state = await health.json();
    const known = state?.app === "daybloom" || state?.app === "wellbeing";
    if (!known || n !== sequence) {
      if (!known) {
        diag.connected = false;
        diag.lastError = "Unexpected local service on port 8765";
        setToolbarIcon("offline");
      }
      return { ok: false, reason: !known ? "wrong-service" : "superseded" };
    }
    serviceHeader = state.app === "daybloom" ? "X-Daybloom" : "X-Wellbeing";
    diag.connected = true;
    diag.paused = Boolean(state.paused);
    diag.serviceVersion = typeof state.version === "string" ? state.version : "";
    if (diag.paused) {
      diag.lastMethod = "paused";
      diag.lastError = "";
      lastSentSig = "";
      setToolbarIcon("paused");
      return { ok: false, reason: "paused" };
    }
    const res = await fetch(`${ENDPOINT}/api/tab`, {
      method: "POST",
      redirect: "error",
      headers: { "Content-Type": "application/json", [serviceHeader]: "1" },
      body: sig,
      signal: controller.signal,
    });
    if (res.ok || res.status === 204) {
      lastSentSig = sig;
      lastSentAt = Date.now();
      diag.lastReportAt = lastSentAt;
      diag.lastError = "";
      diag.lastMethod = incognito ? "private" : (body.domain ? "extension" : "none");
      setToolbarIcon("active");
      if (!incognito && n === sequence && res.headers?.get(serviceHeader + "-Icon") === "1") {
        // Icon failure must never interrupt reporting on browsers without _favicon.
        await shareIcon(tab, body, n, controller.signal).catch(() => {});
      }
      return { ok: true, status: res.status };
    }
    diag.lastError = `Report rejected (HTTP ${res.status})`;
    return { ok: false, status: res.status };
  } catch (err) {
    diag.connected = false;
    diag.paused = false;
    diag.lastMethod = "offline";
    diag.lastError = err && err.name === "AbortError"
      ? "Local tracker timed out"
      : "Desktop tracker offline";
    lastSentSig = "";
    setToolbarIcon("offline");
    return { ok: false, reason: "offline" };
  } finally {
    clearTimeout(timer);
  }
}

async function sendTestReport() {
  const browser = await resolveBrowserName();
  diag.browser = browser;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), FETCH_TIMEOUT_MS);
  try {
    const res = await fetch(`${ENDPOINT}/api/tab`, {
      method: "POST",
      redirect: "error",
      headers: { "Content-Type": "application/json", [serviceHeader]: "1" },
      body: JSON.stringify({
        title: "__daybloom_ping__",
        domain: "test.invalid",
        audible: false,
        incognito: false,
        browser,
        test: true,
      }),
      signal: controller.signal,
    });
    if (res.ok || res.status === 204) {
      diag.connected = true;
      diag.lastError = "";
      diag.lastReportAt = Date.now();
      setToolbarIcon(diag.paused ? "paused" : "active");
      return { ok: true, status: res.status };
    }
    diag.lastError = `Test report rejected (HTTP ${res.status})`;
    return { ok: false, status: res.status };
  } catch {
    diag.connected = false;
    diag.lastError = "Desktop tracker offline";
    setToolbarIcon("offline");
    return { ok: false, reason: "offline" };
  } finally {
    clearTimeout(timer);
  }
}

function ensureHeartbeat() {
  if (extension.alarms && typeof extension.alarms.create === "function") {
    extension.alarms.create(HEARTBEAT_ALARM, { periodInMinutes: 0.5 });
  }
}

extension.runtime.onInstalled.addListener(() => {
  ensureHeartbeat();
  report({ force: true });
});

extension.runtime.onStartup.addListener(() => {
  ensureHeartbeat();
  report({ force: true });
});

extension.tabs.onActivated.addListener(() => {
  report();
});

extension.tabs.onUpdated.addListener((_id, change, tab) => {
  if (!tab || !tab.active) return;
  if (
    change.favIconUrl !== undefined ||
    change.title !== undefined ||
    change.url !== undefined ||
    change.audible !== undefined ||
    change.status === "complete"
  ) {
    report({force: Boolean(change.favIconUrl)});
  }
});

extension.windows.onFocusChanged.addListener((windowId) => {
  if (windowId !== extension.windows.WINDOW_ID_NONE) {
    report();
  }
});

extension.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === HEARTBEAT_ALARM) {
    diag.lastHeartbeatAt = Date.now();
    report({ force: true });
  }
});

extension.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return false;
  if (msg.type === "report") {
    report({ force: Boolean(msg.force) }).then(sendResponse);
    return true;
  }
  if (msg.type === "diagnostics") {
    resolveBrowserName().then((browser) => {
      diag.browser = browser;
      sendResponse({ ...diag });
    });
    return true;
  }
  if (msg.type === "test_report") {
    sendTestReport().then(sendResponse);
    return true;
  }
  if (msg.type === "set_icon") {
    setToolbarIcon(msg.state);
    sendResponse({ ok: true });
    return false;
  }
  return false;
});
