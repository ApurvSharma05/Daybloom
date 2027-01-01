"use strict";

const ENDPOINT = "http://127.0.0.1:8765";
const SERIES = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)"];
const $ = (id) => document.getElementById(id);
const extension = globalThis.browser || globalThis.chrome;

let rankMode = "sites"; // default to Websites inside the browser extension
let paused = false;
let online = false;
let lastSummary = null;
let lastTab = null;
let lastDiag = null;
let devMode = false;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function fmt(seconds) {
  const s = Math.round(Math.max(0, Number(seconds) || 0));
  if (s < 60) return s ? `${s}s` : "0m";
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}

function fmtAge(ms) {
  if (!ms) return "None";
  const sec = Math.max(0, Math.round((Date.now() - ms) / 1000));
  if (sec < 5) return "Just now";
  if (sec < 60) return `${sec}s ago`;
  const min = Math.floor(sec / 60);
  if (min < 60) return `${min}m ago`;
  return `${Math.floor(min / 60)}h ${min % 60}m ago`;
}

function extVersion() {
  try {
    return extension.runtime.getManifest?.().version || "1.9.1";
  } catch {
    return "1.9.1";
  }
}

function browserId() {
  const ua = typeof navigator !== "undefined" ? (navigator.userAgent || "") : "";
  if (typeof navigator !== "undefined" && navigator.brave) return "brave.exe";
  if (ua.includes("Edg/")) return "msedge.exe";
  if (ua.includes("OPR/")) return "opera.exe";
  if (ua.includes("Vivaldi/")) return "vivaldi.exe";
  if (ua.includes("Firefox/")) return "firefox.exe";
  return "chrome.exe";
}

function parseTabInfo(tab) {
  if (!tab) return { kind: "empty", label: "No active tab", domain: "", audible: false };
  if (tab.incognito) return { kind: "private", label: "Private browsing", domain: "", audible: false };
  const raw = tab.url || tab.pendingUrl || "";
  if (!raw) return { kind: "unknown", label: "Unknown page", domain: "", audible: Boolean(tab.audible) };
  try {
    const url = new URL(raw);
    if (url.protocol === "http:" || url.protocol === "https:") {
      const host = url.hostname.toLowerCase().replace(/^www\./, "").replace(/\.+$/, "");
      return { kind: host ? "site" : "unknown", label: host || "Unknown website", domain: host, audible: Boolean(tab.audible) };
    }
    if (url.protocol === "file:") {
      return { kind: "local", label: "Local files", domain: "Local files", audible: Boolean(tab.audible) };
    }
    if (url.href.includes("newtab") || url.href === "about:blank") {
      return { kind: "newtab", label: "New tab", domain: "Browser pages", audible: false };
    }
    return { kind: "internal", label: "Browser pages", domain: "Browser pages", audible: Boolean(tab.audible) };
  } catch {
    return { kind: "unknown", label: "Unknown website", domain: "", audible: Boolean(tab.audible) };
  }
}

function drawWheel(summary) {
  const chart = $("usage-chart"), logo = $("wheel-logo");
  const total = Math.max(0, Number(summary?.total) || 0);
  const apps = total ? (summary.apps || []).slice(0, 3) : [];
  const labels = [];
  chart.replaceChildren();
  logo.replaceChildren();
  let used = 0;
  function segment(seconds, stroke, name) {
    const share = total ? Math.min(1 - used, Math.max(0, seconds / total)) : 1;
    if (!(share > 0)) return;
    const circle = document.createElementNS(chart.namespaceURI, "circle");
    const gap = share === 1 ? 0 : Math.min(1, share * 25);
    const span = share * 100 - gap;
    for (const [key, value] of Object.entries({
      cx: 50, cy: 50, r: 42, pathLength: 100, transform: "rotate(-90 50 50)",
      "stroke-dasharray": span + " " + (100 - span), "stroke-dashoffset": -used * 100 - gap / 2
    })) circle.setAttribute(key, value);
    circle.style.stroke = stroke;
    chart.append(circle);
    used += share;
    if (total) labels.push(name + " " + fmt(seconds));
  }
  apps.forEach((item, i) => segment(item.seconds, paused ? "var(--other)" : SERIES[i], item.name));
  if (used < .99999) segment(total * (1 - used), total ? "var(--other)" : "var(--line)", "Other");
  if (apps.length) {
    const badge = el("span", {textContent: Array.from(apps[0].name || "")[0]?.toUpperCase() || ""});
    logo.replaceChildren(badge);
    showLogo(badge, apps[0].icon);
  }
  const label = labels.join(", ") || (summary ? "No activity yet" : "Tracker offline");
  chart.parentElement.setAttribute("aria-label", label);
  chart.parentElement.title = label;
}

function setHeroTotal(secondsOrNull) {
  const target = $("total");
  if (secondsOrNull === null) {
    target.className = "hero-total";
    target.textContent = "—";
    target.removeAttribute("aria-label");
    return;
  }
  const value = fmt(secondsOrNull);
  target.className = "hero-total" + (value.length >= 7 ? " long" : "");
  target.setAttribute("aria-label", value);
  target.replaceChildren(
    ...value.split(" ").map((part) =>
      el("span", {}, document.createTextNode(part.slice(0, -1)), el("small", { textContent: part.slice(-1) }))
    )
  );
}

function setPill(mode, label) {
  $("pill").className = `pill ${mode}`;
  $("pill-text").textContent = label;
}

function showLogo(node, icon) {
  if (typeof icon !== "string" || !icon.startsWith("data:image/png;base64,")) return;
  const image = el("img", {src: icon, alt: "", className: "logo-img"});
  image.onload = () => node.replaceChildren(image);
}

function setActiveBadge(kind, label) {
  const badge = $("active-badge");
  const init = $("active-initial");
  const icon = $("active-icon");
  const use = icon.firstElementChild;
  badge.className = `badge active-badge state-${kind}`;
  badge.style.removeProperty("--badge");

  const icons = {
    private: "shield",
    local: "file",
    internal: "globe",
    newtab: "spark",
    excluded: "slash",
    paused: "pause",
    offline: "wifi-off",
    unknown: "globe",
    empty: "globe",
  };
  if (kind === "site" && label) {
    init.textContent = Array.from(label.trim())[0]?.toUpperCase() || "?";
    init.hidden = false;
    icon.setAttribute("hidden", "");
    badge.style.setProperty("--badge", "var(--s1)");
  } else {
    init.hidden = true;
    icon.removeAttribute("hidden");
    use.setAttribute("href", `#${icons[kind] || "globe"}`);
  }
}

function renderActiveCard(tabInfo, summary) {
  const isPrivate = tabInfo.kind === "private" || Boolean(summary?.current_private);
  const timeWrap = $("active-time-wrap");
  const audio = $("audio-chip");
  audio.hidden = true;
  timeWrap.hidden = true;

  if (isPrivate) {
    setActiveBadge("private", "");
    $("tab-domain").textContent = "Private browsing";
    $("active-caption").textContent = "Domain & title not saved";
    return;
  }

  if (!online) {
    setActiveBadge("offline", "");
    $("tab-domain").textContent = tabInfo.label || "Tracker offline";
    $("active-caption").textContent = "Desktop app disconnected";
    return;
  }

  if (paused) {
    setActiveBadge("paused", "");
    $("tab-domain").textContent = tabInfo.label || "Tracking paused";
    $("active-caption").textContent = "Paused · not counting";
    return;
  }

  if (summary?.current_excluded) {
    setActiveBadge("excluded", "");
    $("tab-domain").textContent = "Excluded website";
    $("active-caption").textContent = "Ignored by your privacy rules";
    return;
  }

  if (tabInfo.kind === "newtab") {
    setActiveBadge("newtab", "");
    $("tab-domain").textContent = "New tab";
    $("active-caption").textContent = "Waiting for a website";
    return;
  }

  if (tabInfo.kind === "local") {
    setActiveBadge("local", "");
    $("tab-domain").textContent = "Local files";
    $("active-caption").textContent = "Browser local file";
    return;
  }

  if (tabInfo.kind === "internal") {
    setActiveBadge("internal", "");
    $("tab-domain").textContent = "Browser pages";
    $("active-caption").textContent = "Internal browser page";
    return;
  }

  if (tabInfo.kind === "site") {
    const domain = tabInfo.domain;
    setActiveBadge("site", domain);
    if (summary?.current_domain === domain && summary.store_domains !== false) {
      showLogo($("active-initial"), summary.current_icon);
    }
    $("tab-domain").textContent = domain;
    if (summary && summary.store_domains === false) {
      $("active-caption").textContent = "Website saving is off";
      return;
    }
    $("active-caption").textContent = summary?.extension_connected ? "Currently browsing" : "Waiting for sync";
    if (tabInfo.audible) audio.hidden = false;

    let secs = 0;
    if (summary && summary.current_domain === domain && typeof summary.current_domain_seconds === "number") {
      secs = summary.current_domain_seconds;
    } else if (summary && Array.isArray(summary.sites)) {
      const hit = summary.sites.find((s) => s.name === domain);
      if (hit) secs = Number(hit.seconds) || 0;
    }
    if (secs > 0) {
      $("active-seconds").textContent = fmt(secs);
      timeWrap.hidden = false;
    }
    return;
  }

  setActiveBadge(tabInfo.kind, "");
  $("tab-domain").textContent = tabInfo.label;
  $("active-caption").textContent = "Open a webpage to see stats";
}

function renderSkeleton() {
  const list = $("rank-list");
  list.hidden = false;
  $("rank-empty").hidden = true;
  list.replaceChildren(
    ...[0, 1, 2].map(() =>
      el(
        "li",
        { className: "skel-row" },
        el("div", { className: "skel-box" }),
        el("div", { className: "skel-lines" }, el("div", { className: "skel-line" }), el("div", { className: "skel-line wide" }))
      )
    )
  );
}

function renderRanking(summary) {
  const list = $("rank-list");
  const empty = $("rank-empty");
  $("tab-sites").setAttribute("aria-selected", String(rankMode === "sites"));
  $("tab-apps").setAttribute("aria-selected", String(rankMode === "apps"));

  if (!online || !summary) {
    list.hidden = true;
    empty.hidden = false;
    $("empty-use").setAttribute("href", "#wifi-off");
    $("empty-title").textContent = "Desktop app offline";
    $("empty-sub").textContent = "Open Daybloom on Windows to reconnect";
    return;
  }

  const rawItems = rankMode === "sites" ? (summary.sites || []) : (summary.apps || []);
  const items = rawItems.slice(0, 3);
  if (!items.length) {
    list.hidden = true;
    empty.hidden = false;
    $("empty-use").setAttribute("href", rankMode === "sites" ? "#globe" : "#grid");
    if (rankMode === "sites" && summary.store_domains === false) {
      $("empty-title").textContent = "Website saving is off";
      $("empty-sub").textContent = "Enable it in dashboard Settings";
    } else if (rankMode === "sites") {
      $("empty-title").textContent = "No websites yet";
      $("empty-sub").textContent = "Visited sites appear here today";
    } else {
      $("empty-title").textContent = "No apps yet";
      $("empty-sub").textContent = "Active apps appear here today";
    }
    return;
  }

  list.hidden = false;
  empty.hidden = true;
  const maxSec = Math.max(1, summary.total);
  list.replaceChildren(
    ...items.map((item, i) => {
      const name = String(item.name || "Unknown") + (item.estimated ? " *" : "");
      const sec = Number(item.seconds) || 0;
      const hue = paused ? "var(--other)" : SERIES[i % SERIES.length];
      const badge = el("span", { className: "badge", textContent: Array.from(name.trim())[0]?.toUpperCase() || "?" });
      badge.style.setProperty("--badge", hue);
      showLogo(badge, item.icon);
      badge.setAttribute("aria-hidden", "true");
      const fill = el("span", { className: "fill" });
      fill.style.width = `${Math.max(0, Math.min(100, (sec / maxSec) * 100))}%`;
      fill.style.background = hue;
      return el(
        "li",
        { className: "rank-row", title: name },
        badge,
        el("span", { className: "rank-name", textContent: name }),
        el("span", { className: "rank-time", textContent: fmt(sec) }),
        el("span", { className: "track" }, fill)
      );
    })
  );
}

function updatePauseButton() {
  const btn = $("pause-btn");
  btn.disabled = !online;
  $("pause-use").setAttribute("href", `#${paused ? "play" : "pause"}`);
  $("pause-label").textContent = paused ? "Resume" : "Pause";
}

function renderDiagnostics() {
  const d = lastDiag || {};
  const conn = $("diag-conn");
  if (online && paused) {
    conn.textContent = "Paused";
    conn.className = "diag-pill";
  } else if (online) {
    conn.textContent = "Connected";
    conn.className = "diag-pill ok";
  } else {
    conn.textContent = "Offline";
    conn.className = "diag-pill bad";
  }
  $("diag-desktop-ver").textContent = lastSummary?.version || d.serviceVersion || "—";
  $("diag-ext-ver").textContent = extVersion();
  $("diag-last-report").textContent = fmtAge(d.lastReportAt);
  $("diag-heartbeat").textContent = fmtAge(d.lastHeartbeatAt);
  $("diag-browser").textContent = d.browser || browserId();
  const methodMap = {
    extension: "Extension",
    estimated: "Estimated",
    private: "Private",
    excluded: "Excluded",
    paused: "Paused",
    offline: "Offline",
    none: "None",
  };
  const methodKey = lastSummary?.site_source && lastSummary.site_source !== "none"
    ? lastSummary.site_source
    : (d.lastMethod || "none");
  $("diag-method").textContent = methodMap[methodKey] || methodKey;
  const age = lastSummary?.report_age_seconds;
  if (typeof age === "number") {
    $("diag-freshness").textContent = age < 75 ? `${Math.round(age)}s old` : "Stale";
  } else {
    $("diag-freshness").textContent = "—";
  }
  const errEl = $("diag-error");
  const errMsg = !online ? (d.lastError || "Desktop tracker offline") : (d.lastError || "");
  errEl.textContent = errMsg || "None";
  errEl.className = "diag-err" + (errMsg ? " has-err" : "");
}

function applySummary(data) {
  if (!data || typeof data !== "object" || typeof data.total !== "number") {
    throw new Error("Malformed summary");
  }
  online = true;
  paused = Boolean(data.paused);
  lastSummary = data;

  const hero = document.querySelector(".hero");
  hero.classList.toggle("is-paused", paused);
  setHeroTotal(data.total);
  drawWheel(data);
  if (paused) {
    setPill("paused", "Paused");
    $("hero-sub").textContent = "Tracking paused";
  } else if (data.status === "active") {
    setPill("active", "Tracking");
    $("hero-sub").textContent = data.current_app ? `Using ${data.current_app}` : "Tracking active";
  } else if (data.status === "idle") {
    setPill("idle", "Away");
    $("hero-sub").textContent = "Away · not counting";
  } else {
    setPill("active", "Connected");
    const count = Array.isArray(data.sites) ? (data.sites_count ?? data.sites.length) : 0;
    $("hero-sub").textContent = count ? `${count} ${count === 1 ? "site" : "sites"} today` : "No activity yet";
  }

  updatePauseButton();
  renderActiveCard(lastTab || parseTabInfo(null), data);
  renderRanking(data);
  renderDiagnostics();
  extension.runtime.sendMessage({ type: "set_icon", state: paused ? "paused" : "active" }).catch(() => {});
}

function applyOffline() {
  online = false;
  paused = false;
  lastSummary = null;
  document.querySelector(".hero").classList.remove("is-paused");
  setHeroTotal(null);
  drawWheel(null);
  $("hero-sub").textContent = "Tracker offline";
  setPill("offline", "Offline");
  updatePauseButton();
  renderActiveCard(lastTab || parseTabInfo(null), null);
  renderRanking(null);
  renderDiagnostics();
  extension.runtime.sendMessage({ type: "set_icon", state: "offline" }).catch(() => {});
}

async function fetchSummary() {
  const b = browserId();
  let res;
  try {
    res = await fetch(`${ENDPOINT}/api/extension/summary?browser=${encodeURIComponent(b)}`, {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(3000),
    });
    if (res.status === 404) {
      // Seamless fallback when paired with Daybloom 1.4.0.
      res = await fetch(`${ENDPOINT}/api/summary?range=today`, {
        cache: "no-store",
        redirect: "error",
        signal: AbortSignal.timeout(3000),
      });
    }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    applySummary(data);
  } catch {
    applyOffline();
  }
}

async function refreshDiagnostics() {
  try {
    const res = await extension.runtime.sendMessage({ type: "diagnostics" });
    if (res && typeof res === "object") lastDiag = res;
  } catch {
    lastDiag = null;
  }
  renderDiagnostics();
}

async function loadPrefs() {
  let stored = { appearance: "system", developerMode: false };
  try {
    if (extension.storage?.local?.get) {
      stored = await extension.storage.local.get({ appearance: "system", developerMode: false });
    }
  } catch {
    // Use defaults if storage is unavailable (e.g. minimal fixture).
  }
  const mode = ["system", "light", "dark"].includes(stored.appearance) ? stored.appearance : "system";
  document.documentElement.dataset.theme = mode;
  $("appearance").value = mode;
  devMode = Boolean(stored.developerMode);
  $("dev-toggle").checked = devMode;
  $("dev-panel").hidden = !devMode;
}

async function savePref(patch) {
  try {
    if (extension.storage?.local?.set) {
      await extension.storage.local.set(patch);
    }
  } catch {
    // Ignore storage write errors gracefully.
  }
}

async function loadActiveTab() {
  try {
    const tabs = await extension.tabs.query({ active: true, currentWindow: true });
    lastTab = parseTabInfo(tabs && tabs[0]);
  } catch {
    lastTab = parseTabInfo(null);
  }
  renderActiveCard(lastTab, lastSummary);
}

function showView(name) {
  const showSettings = name === "settings";
  $("view-main").hidden = showSettings;
  $("view-settings").hidden = !showSettings;
  if (showSettings) refreshDiagnostics();
}

async function init() {
  const ver = extVersion();
  $("ext-version").textContent = ver;
  $("diag-ext-ver").textContent = ver;
  $("hdr-ver").textContent = `v${ver}`;
  renderSkeleton();
  await loadPrefs();
  await loadActiveTab();
  extension.runtime.sendMessage({ type: "report" }).catch(() => {});
  await fetchSummary();
  await refreshDiagnostics();
}

$("tab-sites").onclick = () => { rankMode = "sites"; renderRanking(lastSummary); };
$("tab-apps").onclick = () => { rankMode = "apps"; renderRanking(lastSummary); };
$("open-btn").onclick = () => { extension.tabs.create({ url: `${ENDPOINT}/` }); window.close(); };
$("view-all-btn").onclick = () => { extension.tabs.create({ url: `${ENDPOINT}/` }); window.close(); };
$("full-settings-btn").onclick = () => { extension.tabs.create({ url: `${ENDPOINT}/` }); window.close(); };
$("settings-btn").onclick = () => showView("settings");
$("back-btn").onclick = () => showView("main");

$("appearance").onchange = (e) => {
  const mode = ["system", "light", "dark"].includes(e.target.value) ? e.target.value : "system";
  document.documentElement.dataset.theme = mode;
  savePref({ appearance: mode });
};

$("dev-toggle").onchange = (e) => {
  devMode = Boolean(e.target.checked);
  $("dev-panel").hidden = !devMode;
  savePref({ developerMode: devMode });
  if (devMode) refreshDiagnostics();
};

$("pause-btn").onclick = async () => {
  if (!online) return;
  $("pause-btn").disabled = true;
  try {
    const res = await fetch(`${ENDPOINT}/api/pause`, {
      method: "POST",
      redirect: "error",
      signal: AbortSignal.timeout(3000),
      headers: {
        "Content-Type": "application/json",
        [/^1\.(?:[0-8]\.|9\.0$)/.test(lastSummary?.version) ? "X-Wellbeing" : "X-Daybloom"]: "1",
      },
      body: JSON.stringify({ paused: !paused }),
    });
    if (!res.ok) throw new Error("Denied");
    if (paused) extension.runtime.sendMessage({ type: "report", force: true }).catch(() => {});
  } catch {
    // Re-fetching summary below keeps state truthful.
  }
  await fetchSummary();
  await refreshDiagnostics();
};

$("reconnect-btn").onclick = async () => {
  const fb = $("diag-feedback");
  fb.textContent = "Reconnecting…";
  fb.hidden = false;
  try {
    await extension.runtime.sendMessage({ type: "report", force: true });
  } catch {
    // Ignore message error.
  }
  await fetchSummary();
  await refreshDiagnostics();
  fb.textContent = online ? "Connected to desktop tracker." : "Desktop tracker still offline.";
};

$("test-report-btn").onclick = async () => {
  const fb = $("diag-feedback");
  fb.textContent = "Sending synthetic test report…";
  fb.hidden = false;
  try {
    const res = await extension.runtime.sendMessage({ type: "test_report" });
    fb.textContent = res?.ok ? "Test report accepted (no real data saved)." : "Test report failed.";
  } catch {
    fb.textContent = "Could not reach extension background worker.";
  }
  await refreshDiagnostics();
};

init();
