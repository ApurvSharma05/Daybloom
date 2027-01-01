const assert = require("node:assert/strict");
const vm = require("node:vm");
const fs = require("node:fs");
const path = require("node:path");

// Verify manifest & every referenced asset exists.
const extDir = "extension";
const manifest = JSON.parse(fs.readFileSync(path.join(extDir, "manifest.json"), "utf8"));
assert.equal(manifest.manifest_version, 3);
assert.equal(manifest.incognito, "spanning");
assert.deepEqual(manifest.host_permissions, ["http://127.0.0.1:8765/*"]);
for (const rel of [
  ...Object.values(manifest.icons),
  ...Object.values(manifest.action.default_icon),
  manifest.action.default_popup,
  manifest.background.service_worker,
  "assets/cloud.webp",
  "assets/logo.svg",
  "assets/icons.svg",
  "icons/paused16.png",
  "icons/paused32.png",
  "icons/offline16.png",
  "icons/offline32.png",
]) {
  const full = path.join(extDir, rel);
  assert.ok(fs.existsSync(full) && fs.statSync(full).size > 0, `Missing asset: ${full}`);
}

function makeEnv(options = {}) {
  const listeners = { alarm: [], msg: [], focus: [], activated: [], updated: [] };
  const iconCalls = [];
  const removedKeys = [];
  let tab = options.tab || { title: "Private name", url: "https://secret.example", audible: true, incognito: true };
  let health = options.health || { app: "daybloom", version: "1.9.1", paused: false };
  const sentList = [];
  let fetchDelay = 0;

  const chrome = {
    storage: {
      local: {
        remove: async (keys) => { removedKeys.push(...keys); },
      },
    },
    action: {
      setIcon: async (info) => { iconCalls.push(info.path); },
    },
    tabs: {
      query: async () => {
        if (options.queryHook) return options.queryHook();
        return tab ? [tab] : [];
      },
      onActivated: { addListener: (fn) => listeners.activated.push(fn) },
      onUpdated: { addListener: (fn) => listeners.updated.push(fn) },
    },
    windows: { WINDOW_ID_NONE: -1, onFocusChanged: { addListener: (fn) => listeners.focus.push(fn) } },
    alarms: { create: () => {}, onAlarm: { addListener: (fn) => listeners.alarm.push(fn) } },
    runtime: {
      getURL: path => "chrome-extension://aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" + path,
      onInstalled: { addListener: () => {} },
      onStartup: { addListener: () => {} },
      onMessage: { addListener: (fn) => listeners.msg.push(fn) },
    },
  };

  let offline = false;
  const ctx = vm.createContext({
    chrome,
    navigator: options.navigator || { userAgent: "Chrome/", brave: {} },
    URL,
    AbortController, btoa,
    setTimeout,
    clearTimeout,
    Date,
    fetch: async (url, opts) => {
      if (offline) throw new Error("ECONNREFUSED");
      if (fetchDelay) await new Promise((r) => setTimeout(r, fetchDelay));
      if (url.endsWith("/api/health")) {
        return { ok: true, status: 200, json: async () => health };
      }
      sentList.push({ url, opts });
      if (url.startsWith("chrome-extension://")) {
        return {ok:true, arrayBuffer: async () => fs.readFileSync("extension/icons/icon32.png")};
      }
      return { ok: true, status: 204, headers:{get: key => options.want && key === "X-Daybloom-Icon" ? "1" : null} };
    },
  });
  vm.runInContext(fs.readFileSync("extension/background.js", "utf8"), ctx);
  return {
    ctx,
    listeners,
    iconCalls,
    removedKeys,
    sentList,
    setTab: (t) => { tab = t; },
    setHealth: (h) => { health = h; },
    setOffline: (v) => { offline = v; },
    setDelay: (ms) => { fetchDelay = ms; },
  };
}

(async () => {
  const env = makeEnv();
  // Legacy storage keys cleared on startup.
  assert.deepEqual(env.removedKeys.sort(), ["lastState", "port"]);

  const previous = makeEnv({health: {app: "wellbeing", version: "1.9.0", paused: false}});
  await previous.ctx.report();
  assert.equal(previous.sentList[0].opts.headers["X-Wellbeing"], "1");

  // 1. Incognito sends zero title/domain/audio.
  await env.ctx.report();
  assert.equal(env.sentList.length, 1);
  assert.equal(env.sentList[0].url, "http://127.0.0.1:8765/api/tab");
  assert.equal(env.sentList[0].opts.headers["X-Daybloom"], "1");
  assert.deepEqual(JSON.parse(env.sentList[0].opts.body), {
    title: "", domain: "", audible: false, incognito: true, browser: "brave.exe",
  });

  // 2. Normal tab URL normalization (lowercase, strip www., strip trailing dot).
  env.setTab({ title: "Docs", url: "https://WWW.Example.ORG./guide", audible: true, incognito: false });
  await env.ctx.report();
  assert.equal(env.sentList.length, 2);
  assert.equal(JSON.parse(env.sentList[1].opts.body).domain, "example.org");
  assert.equal(JSON.parse(env.sentList[1].opts.body).audible, true);

  // 3. Duplicate identical event suppressed inside dedup window.
  const dup = await env.ctx.report();
  assert.equal(dup.deduped, true);
  assert.equal(env.sentList.length, 2);

  // 4. Forced heartbeat bypasses dedup and records heartbeat timestamp.
  env.listeners.alarm[0]({ name: "daybloom-heartbeat" });
  await new Promise((r) => setTimeout(r, 20));
  assert.equal(env.sentList.length, 3);
  assert.ok(vm.runInContext("diag.lastHeartbeatAt", env.ctx) > 0);

  // 5. Paused state stops sending /api/tab and switches icon to paused.
  env.setHealth({ app: "daybloom", version: "1.9.1", paused: true });
  await env.ctx.report({ force: true });
  assert.equal(env.sentList.length, 3);
  assert.ok(env.iconCalls.some((ic) => ic[16].includes("paused16.png")));

  // 6. Wrong service rejected.
  env.setHealth({ app: "other" });
  const wrong = await env.ctx.report({ force: true });
  assert.equal(wrong.reason, "wrong-service");
  assert.equal(env.sentList.length, 3);

  // 7. Offline recovery + offline icon.
  env.setOffline(true);
  const off = await env.ctx.report({ force: true });
  assert.equal(off.reason, "offline");
  assert.ok(env.iconCalls.some((ic) => ic[16].includes("offline16.png")));
  env.setOffline(false);
  env.setHealth({ app: "daybloom", version: "1.9.1", paused: false });
  await env.ctx.report({ force: true });
  assert.equal(env.sentList.length, 4);

  // 8. Synthetic test report uses test:true and never includes active tab info.
  const tr = await env.ctx.sendTestReport();
  assert.equal(tr.ok, true);
  const testPayload = JSON.parse(env.sentList[4].opts.body);
  assert.equal(testPayload.test, true);
  assert.equal(testPayload.domain, "test.invalid");
  assert.equal(testPayload.incognito, false);

  // 9. Diagnostics never expose private titles/domains.
  const diag = vm.runInContext("diag", env.ctx);
  assert.ok(!("title" in diag) && !("domain" in diag) && !("url" in diag));

  // 10. File & internal URL parsing.
  assert.equal(env.ctx.parseDomain("file:///C:/notes.txt"), "Local files");
  assert.equal(env.ctx.parseDomain("chrome://settings"), "Browser pages");
  assert.equal(env.ctx.parseDomain("not a url"), null);

  // 11. Browser identification checks.
  assert.equal(makeEnv({ navigator: { userAgent: "Mozilla/5.0 Edg/120.0" } }).ctx.browserName(), "msedge.exe");
  assert.equal(makeEnv({ navigator: { userAgent: "Mozilla/5.0 OPR/110.0" } }).ctx.browserName(), "opera.exe");
  assert.equal(makeEnv({ navigator: { userAgent: "Mozilla/5.0 Vivaldi/6.0" } }).ctx.browserName(), "vivaldi.exe");
  assert.equal(makeEnv({ navigator: { userAgent: "Mozilla/5.0 Chrome/120.0" } }).ctx.browserName(), "chrome.exe");

  // 12. Rapid tab switching supersedes older report without overwriting newer one.
  let callNum = 0;
  const raceEnv = makeEnv({
    queryHook: async () => {
      callNum++;
      if (callNum === 1) {
        await new Promise((r) => setTimeout(r, 40));
        return [{ title: "Stale", url: "https://stale.example", audible: false, incognito: false }];
      }
      return [{ title: "Fresh", url: "https://fresh.example", audible: false, incognito: false }];
    },
  });
  const p1 = raceEnv.ctx.report({ force: true });
  const p2 = raceEnv.ctx.report({ force: true });
  const [r1, r2] = await Promise.all([p1, p2]);
  assert.equal(r1.reason, "superseded");
  assert.equal(r2.ok, true);
  assert.equal(raceEnv.sentList.length, 1);
  assert.equal(JSON.parse(raceEnv.sentList[0].opts.body).domain, "fresh.example");

  // No page/remote favicon URL in the local upload. The browser lookup stays inside the extension.
  const withIcon = {title:"Title",url:"https://example.org/private-path",incognito:false,
    favIconUrl:"https://other.invalid/icon.ico"};
  const capture = makeEnv({tab:withIcon,want:true});
  await capture.ctx.report();
  assert.equal(capture.sentList.length, 3);
  assert.match(capture.sentList[1].url, /^chrome-extension:\/\/[a-p]+\/_favicon\//);
  assert.equal(capture.sentList[2].url, "http://127.0.0.1:8765/api/favicon");
  const upload=JSON.parse(capture.sentList[2].opts.body);
  assert.deepEqual(Object.keys(upload).sort(), ["browser","domain","png"]);
  assert.equal(upload.domain,"example.org");
  assert.ok(upload.png.startsWith("iVBOR"));
  for (const tab of [{...withIcon,incognito:true},{...withIcon,url:"file:///C:/private.html"},
                     {...withIcon,url:"chrome://settings"}, {...withIcon,favIconUrl:""}]) {
    const skip = makeEnv({tab,want:true});
    await skip.ctx.report();
    assert.equal(skip.sentList.length,1);
  }
  const denied = makeEnv({tab:withIcon});
  await denied.ctx.report();
  assert.equal(denied.sentList.length,1);
  assert.ok(manifest.permissions.includes("favicon") && !manifest.web_accessible_resources);
  console.log("Extension payload, privacy and favicon checks passed");
})();
