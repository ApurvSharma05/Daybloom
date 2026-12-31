"use strict";
const $ = id => document.getElementById(id);
let range = "today", data = null, selected = null; // {type:"app"|"site"|"hour"|"day", key}
let lastRender = "";
const slots = new Map(); // app -> colour slot, so a colour stays with its app

function applyTheme() {
  const mode = localStorage.getItem("wellbeing-theme") || "system";
  document.documentElement.dataset.theme = mode;
  $("appearance").value = mode;
}
$("appearance").onchange = e => {
  localStorage.setItem("wellbeing-theme", e.target.value);
  applyTheme();
};
applyTheme();

function showAdvanced(enabled) {
  $("developer").checked = enabled;
  $("advanced").disabled = $("advanced").hidden = !enabled;
}
function showDetails(target) {
  if (!target.open) target.showModal();
  $("tip").hidden = true;
}
document.querySelectorAll("[data-close]").forEach(b => b.onclick = () => b.closest("dialog").close());
$("breakdown").onclick = () => { if (data) showDetails($("split")); };
$("inspect").onclose = () => { selected = null; if (data) donut(); };
let directoryKey = "apps", weeklyHours = false;
const directory = $("directory");
const activity = $("activity-dialog");
for (const key of ["apps", "sites"]) {
  $("more-" + key).onclick = () => {
    if (!data) return;
    directoryKey = key;
    $("filter").value = "";
    renderDirectory();
    showDetails(directory);
    $("results").scrollTop = 0;
  };
}
$("filter").oninput = () => { renderDirectory(); $("results").scrollTop = 0; };
$("activity-open").onclick = () => {
  if (!data) return;
  activity.append($("activity-plot"));
  showDetails(activity);
};
activity.onclose = () => $("activity-slot").append($("activity-plot"));
$("show-hours").onclick = () => { weeklyHours = true; switchPlot(); $("show-days").focus(); };
$("show-days").onclick = () => { weeklyHours = false; switchPlot(); $("show-hours").focus(); };
function switchPlot() {
  const days = range === "week" && !weeklyHours;
  $("hours-card").hidden = days;
  $("days-card").hidden = !days;
  $("show-days").hidden = range !== "week";
  $("activity-text").textContent = days ? "Daily activity" : $("hours-title").textContent;
  $("activity-caption").textContent = $(days ? "avg-label" : "peak").textContent;
}

function rankedItem(key, item, i) {
  const app = key === "apps";
  const hue = app ? color(item.name) : "var(--s" + ((i+1)%6+1) + ")";
  const li = row(item.name + (item.estimated ? " *" : ""), item.seconds, data[key][0].seconds,
    hue, () => select(app ? "app" : "site", item.name), false, data.total);
  const badge = el("span", {className: "badge", textContent: Array.from(item.name.trim())[0]?.toUpperCase() || "?"});
  badge.style.setProperty("--badge", hue);
  badge.setAttribute("aria-hidden", "true");
  if (item.icon?.startsWith("data:image/png;base64,")) {
    const image = el("img", {alt: ""});
    image.onload = () => badge.replaceChildren(image);
    image.src = item.icon;
  }
  li.firstChild.prepend(badge);
  return li;
}
function renderDirectory() {
  if (!data) return;
  const key = directoryKey, all = data[key];
  const label = key === "apps" ? "apps" : "websites";
  $("directory-title").textContent = "All " + label;
  $("directory-period").textContent = $("sub").textContent + " · " + fmt(data.total) + " screen time";
  const field = $("filter");
  field.placeholder = "Search " + all.length + " " + label;
  const query = field.value.trim().toLocaleLowerCase();
  const rows = [];
  all.forEach((item, i) => {
    if (item.name.toLocaleLowerCase().includes(query)) rows.push(rankedItem(key, item, i));
  });
  list("results", rows, "No matching " + label);
  $("estimate-key").hidden = !all.some(item => item.estimated);
}

function fmt(s) {
  s = Math.round(Math.max(0, s));
  if (s < 60) return s ? s + "s" : "0m";
  const h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return h ? `${h}h ${m}m` : `${m}m`;
}
function pct(part, total) {
  if (!total) return "0%";
  const v = part / total * 100;
  return v > 0 && v < 1 ? "<1%" : `${Math.round(v)}%`;
}
// Titles come from websites and documents, so they are only ever set as text.
function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
function tip(node, text) {
  node.addEventListener("mousemove", e => {
    const t = $("tip"); t.textContent = text; t.hidden = false;
    t.style.left = Math.min(e.clientX + 12, innerWidth - t.offsetWidth - 8) + "px";
    t.style.top = Math.max(8, e.clientY - t.offsetHeight - 10) + "px";
  });
  node.addEventListener("mouseleave", () => $("tip").hidden = true);
}
function select(type, key) {
  if (!data) return;
  $("back").hidden = !(directory.open || $("split").open || activity.open);
  selected = {type, key};
  detail();
  showDetails($("inspect"));
}
function color(name) { return slots.has(name) ? `var(--s${slots.get(name)})` : "var(--other)"; }

function assignColors() {
  const top = data.apps.slice(0, 6).map(a => a.name);
  for (const name of top) {
    if (slots.has(name)) continue;
    const used = new Set(slots.values());
    let free = [1, 2, 3, 4, 5, 6].find(n => !used.has(n));
    if (!free) {
      const old = [...slots.keys()].find(k => !top.includes(k));
      free = slots.get(old); slots.delete(old);
    }
    slots.set(name, free);
  }
  for (const k of [...slots.keys()]) if (!top.includes(k)) slots.delete(k);
}

function calendar(day, full = false) {
  return new Date(day + "T12:00:00").toLocaleDateString("en-US", full ?
    {weekday:"long", month:"long", day:"numeric"} : {month:"short",day:"numeric"});
}
const HERO_PALETTE = {1:"#5d3fd3", 2:"#149e8d", 3:"#f07442", 4:"#df539b", 5:"#3b7bf2", 6:"#d19a1c"};
function heroColor(name) { return slots.has(name) ? HERO_PALETTE[slots.get(name)] : "#6e638e"; }
function heroDefaultSub() {
  return range === "week" ? fmt(data.total / 7) + " daily average" :
    data.apps.length ? data.apps.length + (data.apps.length === 1 ? " app " : " apps ") + (range === "today" ? "today" : "yesterday") : "No activity yet";
}
function heroWheel() {
  const svg = $("hero-donut");
  if (!svg) return;
  const R = 78, C = 2 * Math.PI * R;
  svg.replaceChildren();
  const parts = data.apps.slice(0, 6).map(a => ({...a}));
  const rest = data.apps.slice(6).reduce((n, a) => n + a.seconds, 0);
  if (rest) parts.push({name: "Other", seconds: rest, other: true});
  const ring = (stroke, length, offset) => {
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    for (const [k, v] of Object.entries({
      cx: 100, cy: 100, r: R, transform: "rotate(-90 100 100)",
      "stroke-dasharray": `${length} ${Math.max(0, C - length)}`, "stroke-dashoffset": -offset
    })) c.setAttribute(k, v);
    c.style.stroke = stroke;
    svg.append(c);
    return c;
  };
  if (!data.total) {
    ring("rgba(255,255,255,0.52)", C, 0);
    return;
  }
  let offset = 0;
  const circles = [];
  for (const p of parts) {
    const length = p.seconds / data.total * C;
    const stroke = p.other ? "#6e638e" : heroColor(p.name);
    const gap = parts.length > 1 ? 2.5 : 0;
    const c = ring(stroke, Math.max(length - gap, 1), offset);
    offset += length;
    const share = pct(p.seconds, data.total);
    c.setAttribute("aria-label", `${p.name}: ${fmt(p.seconds)} (${share})`);
    tip(c, `${p.name}: ${fmt(p.seconds)} (${share})`);
    c.addEventListener("mouseenter", () => {
      circles.forEach(x => x.classList.toggle("dim", x !== c));
      $("kpi-total-sub").textContent = `${p.name} · ${fmt(p.seconds)} (${share})`;
    });
    c.addEventListener("mouseleave", () => {
      circles.forEach(x => x.classList.remove("dim"));
      $("kpi-total-sub").textContent = heroDefaultSub();
    });
    if (!p.other) c.onclick = () => select("app", p.name);
    circles.push(c);
  }
}

function renderHero() {
  $("sub").textContent = data.from === data.to ? calendar(data.from, true) :
    calendar(data.from) + " \u2013 " + calendar(data.to);
  $("kpi-total-label").textContent = range === "week" ? "Weekly screen time" : "Screen time";
  const value = fmt(data.total);
  $("kpi-total").classList.toggle("long", value.length >= 7);
  $("kpi-total").setAttribute("aria-label", value);
  $("kpi-total").replaceChildren(...value.split(" ").map(part => el("span", {},
    document.createTextNode(part.slice(0,-1)), el("small",{textContent:part.slice(-1)}))));
  $("kpi-total-sub").textContent = heroDefaultSub();
  $("kpi-total-sub").title = $("kpi-total-sub").textContent;
  $("breakdown").disabled = !data.total;

  $("diagnostics").textContent = "127.0.0.1:8765 \u00b7 " + (data.extension_connected ? "Recent tab report" : "No recent tab report");
  heroWheel();
}

function donut() {
  const svg = $("donut"), R = 98, C = 2 * Math.PI * R;
  svg.replaceChildren(); $("legend").replaceChildren();
  const parts = data.apps.slice(0, 6).map(a => ({...a}));
  const rest = data.apps.slice(6).reduce((n, a) => n + a.seconds, 0);
  if (rest) parts.push({name: "Other", seconds: rest, other: true});
  const ring = (stroke, length, offset) => {
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    for (const [k, v] of Object.entries({
      cx: 120, cy: 120, r: R, transform: "rotate(-90 120 120)",
      "stroke-dasharray": `${length} ${Math.max(0, C - length)}`, "stroke-dashoffset": -offset
    })) c.setAttribute(k, v);
    c.style.stroke = stroke; svg.append(c); return c;
  };
  if (!data.total) ring("var(--line-soft)", C, 0);
  let offset = 0;
  const picked = selected && selected.type === "app" ? selected.key : null;
  for (const p of parts) {
    const length = p.seconds / data.total * C, stroke = p.other ? "var(--other)" : color(p.name);
    const c = ring(stroke, Math.max(length - (parts.length > 1 ? 2 : 0), 1), offset);
    offset += length;
    const share = pct(p.seconds, data.total);
    c.setAttribute("aria-label", p.name);
    tip(c, `${p.name}: ${fmt(p.seconds)} (${share})`);
    if (picked && picked !== p.name) c.classList.add("dim");
    const dot = el("span", {className: "dot"}); dot.style.background = stroke;
    const item = el("button", {className: picked === p.name ? "selected" : ""},
      dot,
      el("span", {className: "lname", textContent: p.name}),
      el("span", {className: "lmeta", textContent: `${fmt(p.seconds)} · ${share}`}));
    if (!p.other) { c.onclick = item.onclick = () => select("app", p.name); }
    else item.disabled = true;
    $("legend").append(el("li", {}, item));
  }
  const app = picked && data.apps.find(a => a.name === picked);
  $("total").textContent = fmt(app ? app.seconds : data.total);
  $("center-label").textContent = app ? app.name : (range === "week" ? "7-day total" : "screen time");
  $("center-pct").textContent = app ? `${pct(app.seconds, data.total)} of total` : "";
}

function row(name, seconds, max, fill, onclick, isSelected, totalForShare, swatchColor) {
  const bar = el("span", {className: "fill"});
  bar.style.width = (max ? seconds / max * 100 : 0) + "%";
  bar.style.background = fill;
  const nameWrap = el("span", {className: "name"});
  if (swatchColor) {
    const sw = el("span", {className: "swatch"}); sw.style.background = swatchColor;
    nameWrap.append(sw);
  }
  nameWrap.append(el("span", {className: "name-text", textContent: name}));
  const meta = el("span", {className: "meta"},
    el("span", {className: "time", textContent: fmt(seconds)}));
  if (totalForShare) meta.append(el("span", {className: "share", textContent: pct(seconds, totalForShare)}));
  const node = el(onclick ? "button" : "div", {className: "row" + (isSelected ? " selected" : ""), title: name},
    nameWrap, meta, el("span", {className: "track"}, bar));
  if (onclick) node.onclick = onclick;
  return el("li", {}, node);
}
function list(id, items, empty) {
  $(id).replaceChildren(...(items.length ? items : [el("li", {className: "empty", textContent: empty})]));
}

function detail() {
  let title = "Details", rows = [], empty = "Click an app, website, hour, or day to inspect its breakdown.";
  $("detail-caption").textContent = "";
  if (selected) {
    if (selected.type === "hour") {
      const h = selected.key, entries = Object.entries(data.hours[h]).sort((a, b) => b[1] - a[1]);
      const hSum = entries.reduce((a, [, s]) => a + s, 0);
      title = `${String(h).padStart(2, "0")}:00 – ${String((h + 1) % 24).padStart(2, "0")}:00 · ${fmt(hSum)}`;
      rows = entries.map(([n, s]) => row(n, s, entries[0][1], color(n), null, false, hSum, color(n)));
      empty = "No activity recorded in this hour.";
    } else if (selected.type === "day") {
      const day = data.days.find(d => d.date === selected.key);
      title = `${selected.key} · ${fmt(day ? day.seconds : 0)}`;
      if (day && day.apps && day.apps.length) {
        rows = day.apps.map(([n, s]) => row(n, s, day.apps[0][1], color(n), null, false, day.seconds, color(n)));
      }
      empty = "No activity recorded on this day.";
    } else {
      const source = selected.type === "app" ? data.apps : data.sites;
      const item = source.find(x => x.name === selected.key);
      title = item ? `${selected.key} · ${fmt(item.seconds)}` : selected.key;
      const fill = selected.type === "app" ? color(selected.key) : "var(--s1)";
      if (item) rows = item.titles.map(([n, s]) => row(n, s, item.titles[0][1], fill, null, false, item.seconds));
      if (item && !rows.length) {
        $("detail-caption").textContent = "Time by hour";
        const totals = selected.type === "app" ? data.hours.map(h => h[item.name]) : (item.hours || []);
        const hours = totals.map((n, i) => [hourLabel(i), n]).filter(([,n]) => typeof n === "number" && n > 0);
        const max = Math.max(1, ...hours.map(([, n]) => n));
        rows = hours.map(([hour,n]) => row(hour, n, max, fill, null, false, item.seconds));
      }
      if (item && !rows.length) {
        $("detail-caption").textContent = pct(item.seconds, data.total) + " of screen time";
      }
      empty = "No window titles saved for this period.";
    }
  }
  $("detail-title").textContent = title;
  if (selected?.type === "site" || selected?.type === "app") {
    const entry = data[selected.type + "s"].find(x => x.name === selected.key);
    if (entry?.icon) $("detail-title").prepend(el("img", {src: entry.icon, className: "detail-logo", alt: ""}));
  }

  list("detail", rows, empty);
}

function hourLabel(i) {
  return (i % 12 || 12) + (i < 12 ? " AM" : " PM");
}

function stackedColumns(id, items, showAvgLine) {
  const container = $(id);
  const max = Math.max(...items.map(i => i.seconds), 0) || 3600;
  const nodes = items.map(i => {
    const stack = el("div", {className: "stack"});
    stack.style.height = (i.seconds / max * 100) + "%";
    if (i.segments && i.segments.length) {
      for (const seg of i.segments) {
        const piece = el("i", {className: "seg-bar"});
        piece.style.height = (seg.seconds / i.seconds * 100) + "%";
        piece.style.background = seg.color;
        stack.append(piece);
      }
    } else if (i.seconds > 0) {
      const piece = el("i", {className: "seg-bar"});
      piece.style.height = "100%";
      piece.style.background = "var(--s1)";
      stack.append(piece);
    }
    const col = el("button", {className: "col" + (i.selected ? " selected" : ""), title: i.tip || `${i.full}: ${fmt(i.seconds)}`},
      stack, el("span", {textContent: i.label, className: i.isPeak ? "peak-lbl" : ""}));
    col.setAttribute("aria-label", `${i.full}: ${fmt(i.seconds)}`);
    if (i.isPeak && items.length === 24 && max > 1) {
      col.append(el("b", {textContent: fmt(max)}));
    }
    tip(col, i.tip || `${i.full}: ${fmt(i.seconds)}`);
    if (i.onclick) col.onclick = i.onclick;
    return col;
  });
  if (showAvgLine && items.length > 1) {
    const avg = items.reduce((a, b) => a + b.seconds, 0) / items.length;
    if (avg > 0 && avg < max) {
      const line = el("div", {className: "avg-line"});
      line.style.bottom = (avg / max * 100) + "%";
      nodes.push(line);
    }
  }
  const lines = [0, .5, 1].map(factor => {
    const line = el("div", {className:"gridline"});
    line.style.bottom = factor * 100 + "%";
    line.append(el("span", {textContent:fmt(factor * max)}));
    return line;
  });
  container.replaceChildren(...lines, ...nodes);
}

const startupNotes = {
  registered: "Registered for sign-in. Windows should start Wellbeing quietly each time you sign in.",
  other: "Windows startup points to another copy. Switch off and back on to use this one.",
  off: "No startup entry detected. Open Wellbeing manually or enable Start with Windows in Settings."
};
const welcome = $("welcome"), startupToggle = $("startup-toggle");
let startupBusy = false;
welcome.onclose = () => localStorage.setItem("wellbeing-welcome", "seen");
$("welcome-go").onclick = () => welcome.close();
$("welcome-options").onclick = () => {
  welcome.close();
  $("settings-btn").click();
};
function showStartup(state) {
  if (startupBusy || !Object.hasOwn(startupNotes, state)) return;
  $("startup-row").hidden = false;
  startupToggle.checked = state !== "off";
  $("startup-note").textContent = startupNotes[state];
  $("welcome-start").textContent = startupNotes[state];
  if (!localStorage.getItem("wellbeing-welcome") && !document.querySelector("dialog[open]")) {
    welcome.showModal();
  }
}
startupToggle.onchange = async () => {
  startupBusy = startupToggle.disabled = true;
  feedback("");
  try {
    const result = await localPost("startup", {enabled: startupToggle.checked});
    const saved = await result.json();
    if (data) data.startup = saved.startup;
  } catch {
    feedback("Could not change Windows startup. Check the tray menu and try again.");
  } finally {
    startupBusy = startupToggle.disabled = false;
    showStartup(data?.startup);
    await load();
  }
};

function render() {
  showStartup(data?.startup);
  const startup = {registered: "Registered for sign-in", other: "Startup points to another copy", off: "Startup off or unavailable"};
  $("installation").textContent = ["Version " + data.version, startup[data.startup]].filter(Boolean).join(" \u00b7 ");
  assignColors();
  $("tip").hidden = true;

  const isPaused = !!data.paused;
  const rawState = isPaused ? "paused" : data.status;
  const stateLabel = {
    active: "Tracking", idle: "Away (idle)", paused: "Paused",
    error: "Tracking unavailable", excluded: "Excluded", locked: "Screen locked", starting: "Starting"
  }[rawState] || rawState;
  const pill = $("status-pill");
  pill.className = "pill " + (rawState === "active" ? "active" : rawState === "idle" ? "idle" : "");
  $("status-text").textContent = stateLabel;


  $("connection").dataset.live = String(data.extension_connected && !isPaused);
  $("connection").textContent = isPaused ? "Tracking paused" :
    data.site_source === "estimated" ? "Website estimated" :
    data.site_source === "extension" && data.extension_connected ? "Browser connected" :
    data.extension_connected ? "Browser connected" : "Waiting for browser";
  $("pause").textContent = isPaused ? "Resume" : "Pause";
  $("pause").dataset.paused = String(isPaused);

  if (typeof data.widget_visible === "boolean") {
    $("widget-btn").hidden = false;
    $("widget-btn").setAttribute("aria-pressed", String(data.widget_visible));
    $("widget-caption").textContent = data.widget_visible ? "Widget" : "Widget off";
    $("widget-btn").title = data.widget_visible ? "Hide floating desktop widget" : "Show floating desktop widget";
  } else {
    $("widget-btn").hidden = true;
  }

  for (const b of $("ranges").children) b.setAttribute("aria-pressed", b.dataset.range === range);

  renderHero();
  donut();
  if (selected) detail();

  for (const key of ["apps", "sites"]) {
    const all = data[key];
    $(key + "-count").textContent = String(all.length);
    $("more-" + key).hidden = !all.length;
    list(key, all.slice(0,3).map((item, i) => rankedItem(key, item, i)),
      key === "apps" ? "Your most-used apps will appear here." :
      "Use the browser extension to see website activity.");
  }
  if (directory.open && !$("inspect").open) renderDirectory();
  $("est").hidden = !data.sites.slice(0,3).some(s => s.estimated);

  $("hours-title").textContent = range === "week" ? "Hours across the week" : "Hourly activity";
  const hourTotals = data.hours.map(h => Object.values(h).reduce((a, b) => a + b, 0));
  const peakHourIdx = hourTotals.reduce((best, val, idx) => (best < 0 || val > hourTotals[best] ? idx : best), -1);
  $("peak").textContent = hourTotals[peakHourIdx] > 0 ? "Peak " + hourLabel(peakHourIdx) : "";
  const hasPeak = peakHourIdx >= 0 && hourTotals[peakHourIdx] > 0;
  stackedColumns("hours", data.hours.map((h, i) => {
    const entries = Object.entries(h).sort((a, b) => b[1] - a[1]);
    const total = hourTotals[i];
    const topLabel = entries[0] ? ` · top: ${entries[0][0]}` : "";
    const isPeak = hasPeak && i === peakHourIdx;
    return {
      label: i % 4 === 0 ? hourLabel(i).replace(" ","").toLowerCase() : "",
      isPeak,
      full: `${String(i).padStart(2, "0")}:00`,
      tip: `${String(i).padStart(2, "0")}:00 – ${String((i + 1) % 24).padStart(2, "0")}:00: ${fmt(total)}${topLabel}`,
      seconds: total,
      segments: entries.map(([name, seconds]) => ({seconds, color: color(name)})),
      selected: selected?.type === "hour" && selected.key === i,
      onclick: () => select("hour", i)
    };
  }), false);


  if (range === "week") {
    const avg = data.days.length ? data.total / data.days.length : 0;
    $("avg-label").textContent = "Avg " + fmt(avg) + " / day";
    stackedColumns("days", data.days.map(d => {
      const label = new Date(d.date + "T00:00").toLocaleDateString(undefined, {weekday: "short"});
      const segs = (d.apps || []).slice(0, 6).map(([name, seconds]) => ({seconds, color: color(name)}));
      const rest = (d.apps || []).slice(6).reduce((a, [, s]) => a + s, 0);
      if (rest > 0) segs.push({seconds: rest, color: "var(--other)"});
      return {
        label, full: d.date, seconds: d.seconds, segments: segs,
        selected: selected?.type === "day" && selected.key === d.date,
        onclick: () => select("day", d.date)
      };
    }), true);
  }
  switchPlot();
}

let requestId = 0;
async function load() {
  if ($("stopped").open) return;
  const wanted = range, current = ++requestId;
  try {
    const response = await fetch("/api/summary?range=" + wanted, {redirect:"error", signal:AbortSignal.timeout(7000)});
    if (!response.ok) throw new Error();
    const text = await response.text();
    if (wanted !== range || current !== requestId) return;
    data = JSON.parse(text);
    if (text !== lastRender) {
      const focus = document.activeElement;
      const list = focus.closest("#apps, #sites, #hours, #days, #legend, #results");
      const index = list ? Array.from(list.querySelectorAll("button")).indexOf(focus) : -1;
      lastRender = text;
      render();
      if (index >= 0) list.querySelectorAll("button")[index]?.focus({preventScroll:true});
    }
  } catch {
    if (current !== requestId) return;
    data = null;
    lastRender = "";
    $("status-pill").className = "pill";
    $("status-text").textContent = "Offline";
    $("connection").dataset.live = "false";
    $("connection").textContent = "Unavailable";
    $("sub").textContent = "Showing the last available data. Open Wellbeing to reconnect.";
  }
}

$("ranges").onclick = e => {
  if (!e.target.dataset.range) return;
  range = e.target.dataset.range; weeklyHours = false; selected = null; lastRender = ""; load();
};

async function changeState(button, path, body) {
  button.disabled = true;
  $("action-error").hidden = true;
  try {
    await localPost(path, body);
  } catch {
    $("action-error").hidden = false;
    $("action-error").textContent = "Could not update the tracker. Check its status and try again.";
  } finally {
    await load();
    button.disabled = false;
  }
}
$("pause").onclick = () => data && changeState($("pause"), "pause", {paused: !data.paused});
$("widget-btn").onclick = () => data && changeState($("widget-btn"), "widget", {visible: !data.widget_visible});
document.addEventListener("visibilitychange", () => { if (!document.hidden) load(); });
load();
setInterval(() => { if (!document.hidden) load(); }, 5000);

const dialog = $("settings"), prefs = $("preferences");
let original = {};
function feedback(text) {
  $("feedback").textContent = text;
  if (text) $("feedback").scrollIntoView({block: "nearest"});
}
async function localPost(path, body) {
  const response = await fetch("/api/" + path, {
    method: "POST", redirect: "error",
    headers: {"X-Wellbeing": "1", "Content-Type": "application/json"},
    body: JSON.stringify(body),
  });
  if (!response.ok) throw new Error("Request failed. Check the values and try again.");
  return response;
}
$("settings-btn").onclick = async () => {
  $("manage").open = false;
  showAdvanced(localStorage.getItem("wellbeing-developer") === "1");
  dialog.showModal();
  feedback("");
  prefs.hidden = true;
  try {
    const response = await fetch("/api/settings", {redirect:"error"});
    if (!response.ok) throw new Error();
    original = await response.json();
    for (const [key, value] of Object.entries(original)) {
      const field = prefs.elements.namedItem(key);
      if (typeof value === "boolean") field.checked = value;
      else field.value = Array.isArray(value) ? value.join("\n") : value;
    }
    prefs.hidden = false;
  } catch { feedback("Unable to load settings. Check that the tracker is running."); }
};
$("close-settings").onclick = () => dialog.close();
$("developer").onchange = () => {
  const enabled = $("developer").checked;
  showAdvanced(enabled);
  localStorage.setItem("wellbeing-developer", enabled ? "1" : "0");
  if (!enabled) {
    for (const field of $("advanced").elements) {
      const value = original[field.name];
      if (typeof value === "boolean") field.checked = value;
      else field.value = Array.isArray(value) ? value.join("\n") : value;
    }
  }
};
prefs.onsubmit = async event => {
  event.preventDefault();
  const patch = {};
  for (const [key, value] of Object.entries(original)) {
    const field = prefs.elements.namedItem(key);
    if (field.matches(":disabled")) continue;
    patch[key] = typeof value === "boolean" ? field.checked :
      Array.isArray(value) ? field.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean) :
      Number(field.value);
  }
  const days = patch.retention_days;
  if (days && days !== original.retention_days &&
      !confirm("Keep only the last " + days + " calendar days? Older sessions will be permanently deleted.")) return;
  try {
    $("save-settings").disabled = true;
    await localPost("settings", patch);
    Object.assign(original, patch);
    feedback("Settings saved on this PC.");
    load();
  } catch (err) { feedback(err.message + " Use .exe names and domains without URLs."); }
  finally { $("save-settings").disabled = false; }
};
for (const format of ["csv", "json"]) {
  $(format).onclick = async () => {
    try {
      const res = await localPost("export", {format});
      const a = document.createElement("a");
      a.href = URL.createObjectURL(await res.blob());
      a.download = "wellbeing-sessions." + format;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 30000);
    } catch (err) { feedback(err.message); }
  };
}
async function removeHistory(before) {
  if (!before) return feedback("Select a date first.");
  const what = before === "all" ? "all activity history" : "activity before " + before;
  if (!confirm("Permanently delete " + what + "? This cannot be undone.")) return;
  try {
    await localPost("delete", {before, confirm: "DELETE"});
    selected = null;
    lastRender = "";
    feedback("History deleted. Tracking preferences are unchanged.");
    load();
  } catch (err) { feedback("Deletion failed. Choose today or an earlier date."); }
}
$("quit-app").onclick = async () => {
  if (!confirm("Quit Wellbeing? Tracking will stop and the widget will close. Unsaved settings will be lost.")) return;
  $("quit-app").disabled = true;
  try {
    await localPost("quit", {confirm: "QUIT"});
    ++requestId;
    dialog.close();
    $("stopped").showModal();
  } catch {
    feedback("Couldn't confirm shutdown. Check the Windows tray.");
    $("quit-app").disabled = false;
  }
};
$("stopped").oncancel = event => event.preventDefault();
$("prune").onclick = () => removeHistory($("cutoff").value);
$("erase").onclick = () => removeHistory("all");
