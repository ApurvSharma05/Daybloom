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
let rankKey = "apps", directoryKey = "apps", weeklyHours = false, comparePeriods = true;
const directory = $("directory");
const activity = $("activity-dialog");
for (const key of ["apps", "sites"]) {
  $("rank-" + key).onclick = () => { rankKey = key; if (data) renderRanking(); };
}
$("more-ranked").onclick = () => {
  if (!data) return;
  directoryKey = rankKey;
  $("filter").value = "";
  renderDirectory();
  showDetails(directory);
  $("results").scrollTop = 0;
};
$("filter").oninput = () => { renderDirectory(); $("results").scrollTop = 0; };
$("activity-open").onclick = () => {
  if (!data) return;
  activity.append($("activity-plot"));
  showDetails(activity);
};
activity.onclose = () => $("activity-slot").append($("activity-plot"));
$("show-hours").onclick = () => { weeklyHours = true; switchPlot(); $("show-days").focus(); };
$("show-days").onclick = () => { weeklyHours = false; switchPlot(); $("show-hours").focus(); };
$("compare").onclick = () => {
  if (!data?.comparison) return;
  comparePeriods = !comparePeriods;
  render();
};

function switchPlot() {
  const days = range === "month" || (range === "week" && !weeklyHours);
  $("hours-card").hidden = days;
  $("days-card").hidden = !days;
  $("show-days").hidden = range !== "week";
  $("show-hours").hidden = range !== "week";
  $("compare").hidden = !data.comparison;
  $("compare").textContent = range === "month" ? "Compare to last month" : "Compare to previous 7 days";
  $("compare").setAttribute("aria-pressed", comparePeriods);
  $("activity-text").textContent = days ? "Daily activity" : $("hours-title").textContent;
}

function rankedItem(key, item, i) {
  const app = key === "apps";
  const hue = app ? color(item.name) : "var(--s" + ((i+1)%6+1) + ")";
  const li = row(item.name + (item.estimated ? " *" : ""), item.seconds, data[key][0].seconds,
    hue, () => select(app ? "app" : "site", item.name), false, data.total);
  li.firstChild.prepend(badgeFor(item));
  return li;
}

function badgeFor(item) {
  const badge = el("span", {className: "badge", textContent: Array.from(item.name.trim())[0]?.toUpperCase() || "?"});
  badge.setAttribute("aria-hidden", "true");
  if (item.icon?.startsWith("data:image/png;base64,")) {
    const image = el("img", {alt: ""});
    image.onload = () => badge.replaceChildren(image);
    image.src = item.icon;
  }
  return badge;
}

function renderRanking() {
  const apps = rankKey === "apps", all = data[rankKey];
  const comparing = comparePeriods && data.comparison;
  $("rank-apps").setAttribute("aria-pressed", apps);
  $("rank-sites").setAttribute("aria-pressed", !apps);
  $("rank-name").textContent = apps ? "App" : "Website";
  $("rank-secondary").textContent = comparing ? "Change" : "Share";
  $("more-ranked").hidden = !all.length;
  const visible = all.slice(0, 4);
  const rows = visible.map(item => {
    const name = item.name + (item.estimated ? " *" : "");
    const open = el("button", {className: "rank-item", title: name,
      onclick: () => select(apps ? "app" : "site", item.name)},
      badgeFor(item), el("span", {className: "name-text", textContent: name}));
    const change = Math.round(item.change_seconds);
    const amount = comparing ? (Number.isFinite(change) ?
      (change > 0 ? "+" : change < 0 ? "−" : "") + fmt(Math.abs(change)) : "—") : pct(item.seconds, data.total);
    const secondary = el("td", {textContent: amount});
    if (comparing && Number.isFinite(change)) secondary.className = "delta";
    return el("tr", {}, el("td", {}, open), el("td", {textContent: fmt(item.seconds)}), secondary);
  });
  if (!rows.length) {
    rows.push(el("tr", {}, el("td", {colSpan: 3, className: "empty", textContent: apps ?
      "No app activity recorded for this period." : "No website activity recorded for this period."})));
  }
  $("rank-rows").replaceChildren(...rows);
  $("est").hidden = !visible.some(item => item.estimated);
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
  $("category-feedback").textContent = "";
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
function period(from, to) {
  return from === to ? calendar(from) : calendar(from) + " – " + calendar(to);
}

function monthName(date) {
  return new Date(date + "T12:00:00").toLocaleDateString(undefined, {month: "long"});
}

function renderScreenTime() {
  $("sub").textContent = data.from === data.to ? calendar(data.from, true) : period(data.from, data.to);
  const value = fmt(data.total);
  $("kpi-total").setAttribute("aria-label", value);
  $("kpi-total").replaceChildren(...value.split(" ").map(part => el("span", {},
    document.createTextNode(part.slice(0,-1)), el("small", {textContent: part.slice(-1)}))));
  $("kpi-total-sub").textContent = (range === "week" || range === "month") ?
    fmt(data.total / data.days.length) + " daily average" :
    data.apps.length ? data.apps.length + (data.apps.length === 1 ? " app used" : " apps used") : "No activity recorded";
  $("breakdown").disabled = !data.total;
  $("diagnostics").textContent = location.host + " · " +
    (data.extension_connected ? "Recent tab report" : "No recent tab report");

  const comparison = data.comparison;
  $("comparison-summary").hidden = !comparePeriods || !comparison || (range === "week" && !comparison.total);
  if (!comparePeriods || !comparison) return;
  const change = Math.round(comparison.current_total - comparison.total);
  $("comparison-change").textContent = comparison.total ?
    (change ? fmt(Math.abs(change)) + (change > 0 ? " more" : " less") : "Same screen time") :
    (range === "month" ? "No activity recorded last month" : "No activity recorded in the previous 7 days");
  $("comparison-period").textContent = period(data.from, comparison.current_to) +
    " vs " + period(comparison.from, comparison.to);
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
  $("detail-category").hidden = true;
  $("detail-timeline").hidden = true;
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
        const rest = day.seconds - day.apps.reduce((sum, [, seconds]) => sum + seconds, 0);
        const max = Math.max(rest, day.apps[0][1]);
        rows = day.apps.map(([n, s]) => row(n, s, max, color(n), null, false, day.seconds, color(n)));
        if (rest >= .5) rows.push(row("Other apps", rest, max, "var(--other)", null, false, day.seconds));
      }
      const earlier = comparePeriods && data.comparison?.total && data.comparison.days[data.days.indexOf(day)];
      if (earlier) $("detail-caption").textContent = `${calendar(earlier.date)} · ${fmt(earlier.seconds)}`;
      $("detail-timeline").hidden = false;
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
    if (entry && data.category_options) {
      $("detail-category").hidden = false;
      const automatic = entry.category_overridden ? "Automatic" : `Automatic · ${entry.category}`;
      $("category-picker").replaceChildren(el("option", {value: "", textContent: automatic}),
        ...data.category_options.map(category => el("option", {value: category, textContent: category})));
      $("category-picker").value = entry.category_overridden ? entry.category : "";
    }
  }

  list("detail", rows, empty);
}

$("category-picker").onchange = async e => {
  if (!selected) return;
  const item = selected;
  e.target.disabled = true;
  try {
    await localPost("category", {kind: item.type, name: item.key, category: e.target.value || null});
    $("category-feedback").textContent = "Category saved on this PC.";
    await load();
  } catch {
    $("category-feedback").textContent = "Couldn’t save this category. Try again.";
  } finally {
    e.target.disabled = false;
  }
};

function hourLabel(i) {
  return (i % 12 || 12) + (i < 12 ? " AM" : " PM");
}

function stackedColumns(id, items, showAvgLine, paired = false) {
  const container = $(id);
  const max = Math.max(...items.flatMap(i => [i.seconds, i.previous || 0]), 0) || 3600;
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
      piece.style.background = "var(--bar)";
      stack.append(piece);
    }
    const description = i.tip || `${i.full}: ${fmt(i.seconds)}`;
    const col = el("button", {className: "col" + (i.selected ? " selected" : ""), title: description},
      stack, el("span", {textContent: i.label, className: i.isPeak ? "peak-lbl" : ""}));
    col.setAttribute("aria-label", description);
    if (paired) {
      const previous = el("div", {className: "previous-bar"});
      if (i.previous > 0) previous.style.height = (i.previous / max * 100) + "%";
      else previous.classList.add("zero");
      col.prepend(previous);
    }
    if (i.isPeak && items.length === 24 && max > 1) {
      col.append(el("b", {textContent: fmt(max)}));
    }
    tip(col, description);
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

function renderDaily() {
  const monthly = range === "month";
  const comparison = comparePeriods && data.comparison?.total ? data.comparison : null;
  $("avg-label").textContent = monthly ? "" : "Avg " + fmt(data.total / data.days.length) + " / day";
  $("comparison-legend").hidden = !comparison;
  if (comparison) {
    $("current-month").textContent = monthly ? monthName(data.from) : "Current 7 days";
    $("previous-month").textContent = monthly ? monthName(comparison.from) : "Previous 7 days";
  }
  $("days").classList.toggle("monthly-bars", monthly);
  $("days").classList.toggle("paired-bars", !!comparison);
  $("days").style.setProperty("--day-count", data.days.length);
  stackedColumns("days", data.days.map((day, index) => {
    const label = monthly ? (index % 5 === 0 ? String(index + 1) : "") :
      new Date(day.date + "T12:00:00").toLocaleDateString(undefined, {weekday: "short"});
    const earlier = comparison?.days[index];
    const full = calendar(day.date);
    let segments;
    if (!monthly && !comparison) {
      segments = day.apps.slice(0, 6).map(([name, seconds]) => ({seconds, color: color(name)}));
      const rest = day.seconds - segments.reduce((sum, item) => sum + item.seconds, 0);
      if (rest > 0) segments.push({seconds: rest, color: "var(--other)"});
    }
    return {
      label, full, seconds: day.seconds, segments, previous: earlier?.seconds,
      tip: `${full}: ${fmt(day.seconds)}` + (earlier ? ` · ${calendar(earlier.date)}: ${fmt(earlier.seconds)}` :
        comparison ? " · No matching day in the previous period" : ""),
      selected: selected?.type === "day" && selected.key === day.date,
      onclick: () => select("day", day.date)
    };
  }), !monthly, !!comparison);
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

  renderScreenTime();
  donut();
  if (selected) detail();

  renderRanking();
  if (directory.open && !$("inspect").open) renderDirectory();

  if (range !== "month") renderHourly();
  if (range === "week" || range === "month") renderDaily();
  switchPlot();
}

function renderHourly() {
  $("hours-title").textContent = range === "week" ? "Hours across the week" : "Hourly activity";
  const hourTotals = data.hours.map(h => Object.values(h).reduce((a, b) => a + b, 0));
  const peak = hourTotals.indexOf(Math.max(...hourTotals));
  $("peak").textContent = hourTotals[peak] > 0 ? "Peak " + hourLabel(peak) : "";
  stackedColumns("hours", data.hours.map((h, i) => {
    const entries = Object.entries(h).sort((a, b) => b[1] - a[1]);
    const topLabel = entries[0] ? ` · top: ${entries[0][0]}` : "";
    const start = `${String(i).padStart(2, "0")}:00`;
    const end = `${String((i + 1) % 24).padStart(2, "0")}:00`;
    return {
      label: i % 4 === 0 ? hourLabel(i).replace(" ", "").toLowerCase() : "",
      isPeak: hourTotals[peak] > 0 && i === peak,
      tip: `${start} – ${end}: ${fmt(hourTotals[i])}${topLabel}`,
      seconds: hourTotals[i],
      segments: entries.map(([name, seconds]) => ({seconds, color: color(name)})),
      selected: selected?.type === "hour" && selected.key === i,
      onclick: () => select("hour", i)
    };
  }), false);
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
      const list = focus.closest("#rank-rows, #hours, #days, #legend, #results");
      const index = list ? Array.from(list.querySelectorAll("button")).indexOf(focus) : -1;
      lastRender = text;
      render();
      if (index >= 0) list.querySelectorAll("button")[index]?.focus({preventScroll:true});
    }
  } catch {
    if (current !== requestId) return;
    data = null;
    lastRender = "";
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

const timeline = $("timeline");
let timelineOffset = 0, timelineRequest = 0;

function showTimeline(day) {
  const now = new Date();
  const localDay = new Date(now - now.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  $("timeline-date").max = localDay;
  $("timeline-date").value = day || localDay;
  showDetails(timeline);
  loadTimeline();
}

async function loadTimeline(append = false) {
  const request = ++timelineRequest;
  const day = $("timeline-date").value;
  const entries = $("timeline-entries");
  if (!append) {
    entries.replaceChildren();
    timelineOffset = 0;
  }
  $("timeline-more").hidden = true;
  $("timeline-feedback").textContent = day ? "Loading activity…" : "Choose a date.";
  if (!day) return;
  try {
    const response = await localPost("history", {action: "timeline", day, offset: timelineOffset});
    const result = await response.json();
    if (request !== timelineRequest || !timeline.open) return;
    const clock = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit", second: "2-digit"});
    for (const entry of result.sessions) {
      const detail = [entry.site, `${clock.format(entry.start * 1000)} – ${clock.format(entry.end * 1000)}`,
        fmt(entry.end - entry.start)].filter(Boolean).join(" · ");
      const erase = el("button", {className: "danger", textContent: "Delete",
        onclick: () => deleteSession(entry)});
      erase.setAttribute("aria-label", `Delete activity for ${entry.app} at ${clock.format(entry.start * 1000)}`);
      entries.append(el("li", {}, el("div", {}, el("strong", {textContent: entry.app}),
        el("small", {textContent: detail})), erase));
    }
    timelineOffset += result.sessions.length;
    $("timeline-more").hidden = !result.more;
    $("timeline-feedback").textContent = entries.children.length ? "" : "No activity recorded on this day.";
  } catch {
    if (request === timelineRequest) $("timeline-feedback").textContent = "Couldn’t load activity. Choose a date and try again.";
  }
}

async function deleteSession(entry) {
  if (!confirm(`Delete this activity record for ${entry.app}?`)) return;
  try {
    await localPost("history", {action: "delete-session", id: entry.id, started: entry.started, confirm: "DELETE"});
    await Promise.all([loadTimeline(), load()]);
  } catch {
    $("timeline-feedback").textContent = "Couldn’t delete this record. Refresh the day and try again.";
  }
}

$("timeline-date").onchange = () => loadTimeline();
$("timeline-more").onclick = () => loadTimeline(true);
$("review-history").onclick = () => showTimeline();
$("detail-timeline").onclick = () => { if (selected?.type === "day") showTimeline(selected.key); };
timeline.onclose = () => { ++timelineRequest; };

$("delete-range").onclick = async () => {
  const first = $("delete-from").value, last = $("delete-through").value;
  if (!first || !last || first > last) return feedback("Choose a valid start and end date.");
  if (!confirm(`Delete all recorded activity from ${first} through ${last}?`)) return;
  try {
    await localPost("history", {action: "delete-range", first, last, confirm: "DELETE"});
    feedback("Activity in this date range was deleted.");
    load();
  } catch {
    feedback("Deletion failed. Choose today or an earlier end date.");
  }
};

let insightData = null;

function monthlyStats(month) {
  const day = month.days.reduce((best, next) => next.seconds > (best?.seconds || 0) ? next : best, null);
  const hours = month.hours.map(hour => Object.values(hour).reduce((sum, seconds) => sum + seconds, 0));
  return {day, peak: hours.indexOf(Math.max(...hours)), gaming: month.categories.find(([name]) => name === "Gaming")?.[1] || 0};
}

function renderInsights(month) {
  const {day, peak} = monthlyStats(month);
  const comparison = month.comparison;
  $("insights-period").textContent = `${period(month.from, month.to)} · ${fmt(month.total)} screen time`;
  const facts = [];
  if (day) {
    facts.push(`${calendar(day.date, true)} was your most active day at ${fmt(day.seconds)}.`,
      `Your busiest hour starts at ${hourLabel(peak)}.`);
  }
  if (month.apps.length) facts.push(`${month.apps[0].name} was your most used app at ${fmt(month.apps[0].seconds)}.`);
  if (comparison?.total) {
    const change = Math.round(comparison.current_total - comparison.total);
    const result = change ? `${fmt(Math.abs(change))} ${change > 0 ? "more" : "less"} screen time` : "Same screen time";
    facts.push(`${result} on matching days (${period(month.from, comparison.current_to)} vs ${period(comparison.from, comparison.to)}).`);
  }
  $("insight-list").replaceChildren(...facts.map(textContent => el("li", {textContent})));
  $("heatmap").replaceChildren(...["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map(textContent => el("small", {textContent})),
    ...month.days.map((item, i) => {
      const date = new Date(item.date + "T12:00:00");
      const name = `${calendar(item.date, true)}: ${item.seconds ? fmt(item.seconds) : "no recorded activity"}`;
      const cell = el("button", {type: "button", textContent: String(date.getDate()), title: name,
        onclick: () => showTimeline(item.date)});
      cell.setAttribute("aria-label", name);
      if (i === 0) cell.style.gridColumnStart = date.getDay() + 1;
      if (item.seconds) cell.style.setProperty("--level", `${16 + 40 * item.seconds / day.seconds}%`);
      return cell;
    }));
  list("category-list", month.categories.map(([name, seconds]) =>
    row(name, seconds, month.categories[0][1], "var(--bar)", null, false, month.total)), "No categories recorded yet.");
  $("recap-btn").hidden = !month.total;
}

$("insights-btn").onclick = async () => {
  $("insights-period").textContent = "Loading monthly insights…";
  for (const id of ["insight-list", "heatmap", "category-list"]) $(id).replaceChildren();
  $("recap-btn").hidden = true;
  showDetails($("insights"));
  try {
    const response = await fetch("/api/summary?range=month", {redirect: "error", signal: AbortSignal.timeout(7000)});
    if (!response.ok) throw new Error();
    insightData = await response.json();
    renderInsights(insightData);
  } catch {
    $("insights-period").textContent = "Couldn’t load monthly activity. Check that Wellbeing is running.";
  }
};

function drawRecap() {
  const month = insightData;
  const {day, peak, gaming} = monthlyStats(month);
  const canvas = $("recap-image"), context = canvas.getContext("2d");
  const heading = `${monthName(month.from)} in Wellbeing`;
  context.fillStyle = "#f4f1f7";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = "#302541";
  context.font = "600 51px Segoe UI, sans-serif";
  context.fillText(heading, 54, 103, 732);
  context.font = "700 86px Segoe UI, sans-serif";
  context.fillText(fmt(month.total), 50, 226, 730);
  context.font = "28px Segoe UI, sans-serif";
  context.fillText("PC screen time this month", 54, 272);

  const facts = [["Top app", month.apps[0]?.name], ["Gaming", fmt(gaming)],
    ["Busiest day", day && calendar(day.date)], ["Peak hour", hourLabel(peak)]];
  if ($("recap-site").checked && month.sites.length) facts.push(["Top website", month.sites[0].name]);
  facts.forEach(([label, value], i) => {
    const top = 332 + i * 48;
    context.fillStyle = "#655b73";
    context.fillText(label, 54, top, 245);
    context.fillStyle = "#302541";
    context.fillText(value || "—", 306, top, 480);
  });
  const max = day?.seconds || 1;
  context.fillStyle = "#7958ad";
  const width = 730 / month.days.length;
  month.days.forEach((entry, i) => {
    const height = 145 * entry.seconds / max;
    context.fillRect(54 + i * width, 745 - height, Math.min(35, width * .67), height);
  });
  context.fillStyle = "#655b73";
  context.font = "23px Segoe UI, sans-serif";
  context.fillText(period(month.from, month.to), 54, 797);
  canvas.setAttribute("aria-label", `${heading}. ${fmt(month.total)} PC screen time. ${facts.map(([k, v]) => `${k}: ${v || "—"}`).join(". ")}`);
}

$("recap-btn").onclick = () => {
  if (!insightData?.total) return;
  $("recap-site").checked = false;
  $("recap-site").closest("label").hidden = !insightData.sites.length;
  drawRecap();
  showDetails($("recap"));
};
$("recap-site").onchange = drawRecap;
$("recap-save").onclick = () => $("recap-image").toBlob(blob => {
  if (blob) download(blob, `wellbeing-${insightData.from.slice(0, 7)}.png`);
});
$("settings-btn").onclick = async () => {
  $("manage").open = false;
  $("companion-settings").open = false;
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
function download(blob, filename) {
  const link = URL.createObjectURL(blob);
  el("a", {href: link, download: filename}).click();
  setTimeout(() => URL.revokeObjectURL(link), 30000);
}

function renderThemeGallery(gallery) {
  const applyButton = (id, label) => {
    const button = el("button", {textContent: label, disabled: gallery.selected === id,
      onclick: () => themeRequest("apply", {id}, button)});
    button.setAttribute("aria-pressed", gallery.selected === id);
    return button;
  };
  $("themes-defaults").replaceChildren(...Object.entries(gallery.built_in).map(([id, name]) => applyButton(id, name)));
  $("theme-gallery").replaceChildren(...gallery.packs.map(pack => {
    const preview = el("div", {className: "theme-sample"}, el("div", {}, el("small", {textContent: "Screen time"}),
      el("strong", {textContent: "3h 42m"})), el("img", {src: "/cloud.png", alt: ""}));
    for (const [key, color] of [["top", pack.hero[0]], ["bottom", pack.hero[2]], ["ink", pack.ink], ["border", pack.border]]) {
      preview.style.setProperty("--theme-" + key, color);
    }
    const install = el("button", {textContent: "Install", onclick: () => themeRequest("install", {id: pack.id}, install)});
    const save = el("button", {textContent: "Download", onclick: () => themeRequest("download", {id: pack.id}, save)});
    save.setAttribute("aria-label", `Download ${pack.name} theme file`);
    return el("article", {className: "theme-pack"}, preview, el("h3", {textContent: pack.name}),
      el("p", {textContent: pack.description}), el("div", {className: "actions"},
        pack.installed ? applyButton(pack.id, gallery.selected === pack.id ? "Applied" : "Apply") : install, save));
  }));
}

async function themeRequest(action, fields = {}, button = null) {
  if (button) button.disabled = true;
  try {
    const response = await localPost("widget-themes", {action, ...fields});
    if (action === "download") {
      download(await response.blob(), `${fields.id}.wellbeing-theme.json`);
      $("theme-status").textContent = "Theme file downloaded.";
    } else {
      renderThemeGallery(await response.json());
      $("theme-status").textContent = ({install: "Theme installed. Choose Apply to use it.",
        apply: "Widget theme applied."})[action] || "";
    }
  } catch {
    $("theme-status").textContent = "Couldn’t use that theme pack. Choose a valid Wellbeing theme file or try again.";
  } finally {
    if (button) button.disabled = false;
  }
}

function openThemeGallery() {
  $("theme-status").textContent = "Loading theme packs…";
  showDetails($("widget-themes"));
  themeRequest("list");
}

$("theme-gallery-btn").onclick = openThemeGallery;
if (new URLSearchParams(location.search).has("widget-themes")) openThemeGallery();

function showCompanion(state) {
  const sharing = !!state.host;
  $("companion-network").hidden = sharing || !state.addresses.length;
  $("companion-start").hidden = sharing || !state.addresses.length;
  $("companion-stop").hidden = !sharing;
  $("companion-pair").hidden = !sharing;
  $("companion-host").replaceChildren(...state.addresses.map(ip => el("option", {value: ip, textContent: ip})));
  $("companion-status").textContent = state.listening ?
    `Sharing on ${state.host}. Wellbeing restores sharing on launch. Keep the pairing file private.` :
    sharing ? `Waiting for ${state.host}. Wellbeing will retry automatically.` :
    state.addresses.length ? "Sharing is off." : "No private network address found. You can still export a snapshot.";
}

async function changeCompanion(action, button) {
  if (button) button.disabled = true;
  try {
    const body = {action};
    if (action === "start") body.host = $("companion-host").value;
    const response = await localPost("companion", body);
    if (action === "pairing" || action === "snapshot") {
      download(await response.blob(), action === "pairing" ? "wellbeing-pairing.json" : "wellbeing-pc-summary.json");
    } else {
      showCompanion(await response.json());
    }
  } catch {
    $("companion-status").textContent = "Could not update the Android connection. Check the PC address and try again.";
  } finally {
    if (button) button.disabled = false;
  }
}

$("companion-settings").ontoggle = () => {
  if ($("companion-settings").open) changeCompanion("status");
};
for (const [id, action] of [["start", "start"], ["stop", "stop"], ["pair", "pairing"], ["snapshot", "snapshot"]]) {
  const button = $("companion-" + id);
  button.onclick = () => changeCompanion(action, button);
}

for (const format of ["csv", "json"]) {
  $(format).onclick = async () => {
    try {
      const res = await localPost("export", {format});
      download(await res.blob(), "wellbeing-sessions." + format);
    } catch (err) { feedback(err.message); }
  };
}

$("backup-download").onclick = async () => {
  try {
    const response = await localPost("backup", {action: "export"});
    download(await response.blob(), "wellbeing-history-backup.json");
    feedback("Backup downloaded. It can include private window titles.");
  } catch {
    feedback("Couldn’t create a backup. Backups from the dashboard have a 32 MB limit.");
  }
};

$("backup-restore").onclick = () => $("backup-file").click();
$("backup-file").onchange = async e => {
  const file = e.target.files[0];
  e.target.value = "";
  if (!file) return;
  if (file.size > 32 * 1024 * 1024) return feedback("Choose a Wellbeing backup smaller than 32 MB.");
  if (!confirm("Replace this PC’s activity history and category choices with this backup?")) return;
  try {
    const backup = JSON.parse(await file.text());
    await localPost("backup", {action: "restore", confirm: "REPLACE", backup});
    feedback("History restored.");
    load();
  } catch {
    feedback("Couldn’t restore this file. Existing history was kept.");
  }
};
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
