"use strict";
const $ = id => document.getElementById(id);
let range = "today", data = null, selected = null; // {type:"app"|"site"|"hour"|"day", key}
let lastRender = "";
const slots = new Map(); // app -> colour slot, so a colour stays with its app

// Carry preferences forward without overriding newer dashboard settings.
try {
  for (const suffix of ["theme", "welcome", "developer"]) {
    const key = "daybloom-" + suffix;
    const prior = localStorage.getItem("wellbeing-" + suffix);
    if (prior !== null && localStorage.getItem(key) === null) localStorage.setItem(key, prior);
  }
} catch { /* Storage can be disabled by browser policy. */ }

function setupDashboardThemes() {
  const key = "daybloom-theme";
  const root = document.documentElement;
  const panel = $("dashboard-themes");
  const palettes = new Map([
    ["system", {name: "Follow system", mode: "system"}],
    ["light", {name: "Mint", mode: "light"}],
    ["dark", {name: "Slate", mode: "dark"}]
  ]);
  let available = false;
  let request;
  let current = "system";
  const variables = ["surface", "ink", "muted", "accent", "accent-ink", "line", "soft", "page", "bar", "other", "prior", "line-soft", "heat-1", "heat-2", "heat-3", "heat-4", "heat-5"];

  function brightness(hex) {
    const [r, g, b] = hex.slice(1).match(/../g).map(channel => parseInt(channel, 16));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }

  function relLum(hex) {
    const rgb = hex.slice(1).match(/../g).map(c => {
      const v = parseInt(c, 16) / 255;
      return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2];
  }

  function contrastRatio(a, b) {
    const [lo, hi] = [relLum(a), relLum(b)].sort((x, y) => x - y);
    return (hi + 0.05) / (lo + 0.05);
  }

  function pickInk(accentHex) {
    return contrastRatio(accentHex, "#ffffff") >= contrastRatio(accentHex, "#101412") ? "#ffffff" : "#101412";
  }

  function heatVars(mode, accentHex, barHex, surfaceHex) {
    const mix = (a, b, w) => "color-mix(in srgb, " + a + " " + w + "%, " + b + ")";
    if (mode === "dark") {
      return {
        "heat-1": mix(accentHex, surfaceHex, 22),
        "heat-2": mix(accentHex, surfaceHex, 39),
        "heat-3": mix(accentHex, surfaceHex, 57),
        "heat-4": mix(accentHex, surfaceHex, 77),
        "heat-5": accentHex
      };
    }
    return {
      "heat-1": mix(barHex, surfaceHex, 18),
      "heat-2": mix(barHex, surfaceHex, 36),
      "heat-3": mix(barHex, surfaceHex, 56),
      "heat-4": mix(accentHex, surfaceHex, 84),
      "heat-5": accentHex
    };
  }

  function paint(node, palette) {
    node.dataset.theme = palette.mode;
    for (const prop of variables) node.style.removeProperty("--" + prop);
    if (!palette.colors) return;
    for (const [prop, value] of Object.entries(palette.colors)) node.style.setProperty("--" + prop, value);
  }

  function selectTheme(id) {
    current = palettes.has(id) ? id : "system";
    const choice = palettes.get(current);
    paint(root, choice);
    $("appearance").textContent = choice.name;
    panel.querySelectorAll("[data-palette]").forEach(button =>
      button.setAttribute("aria-pressed", String(button.dataset.palette === current)));
    $("palette-note").textContent = choice.name + " selected";
  }

  function renderOptions() {
    for (const mode of ["light", "dark"]) {
      const group = $(mode + "-palettes");
      group.replaceChildren();
      for (const [id, palette] of palettes) {
        if (palette.mode !== mode) continue;
        const preview = el("span", {className: "palette-sample"}, el("i"), el("b"));
        preview.setAttribute("aria-hidden", "true");
        const button = el("button", {}, preview, el("span", {textContent: palette.name}));
        button.dataset.palette = id;
        paint(button, palette);
        group.append(button);
      }
    }
    selectTheme(current);
  }

  // Reuse the widget catalog's validated, local colors. Glass requires native Windows effects.
  async function loadPacks() {
    if (available) return;
    if (!request) request = localPost("widget-themes", {action: "list"}).then(r => r.json());
    try {
      const {packs} = await request;
      if (available) return;
      for (const pack of packs) {
        if (pack.glass) continue;
        const {surface, ink, muted, border, accent, hover} = pack;
        const mode = brightness(surface) < brightness(ink) ? "dark" : "light";
        const mix = (a, b, weight) => "color-mix(in srgb, " + a + " " + weight + "%, " + b + ")";
        const bar = mode === "dark" ? accent : mix(accent, "#fff", 83);
        const heat = heatVars(mode, accent, accent, surface);
        palettes.set(pack.id, {name: pack.name, mode, colors: {
          surface, ink, muted, accent, "accent-ink": pickInk(accent), line: border, soft: hover,
          page: mode === "dark" ? mix(surface, "#000", 62) : mix(hover, "#fff", 59),
          bar, other: mix(muted, surface, 55), prior: muted, "line-soft": mix(border, surface, 67),
          ...heat
        }});
      }
      available = true;
      renderOptions();
    } catch {
      request = null;
      $("palette-note").textContent = "Extra themes unavailable. Reopen to retry.";
    }
  }

  async function restore(id) {
    if (id && !palettes.has(id)) await loadPacks();
    if (localStorage.getItem(key) === id) selectTheme(id);
  }
  panel.addEventListener("click", event => {
    const button = event.target.closest("[data-palette]");
    if (!button) return;
    selectTheme(button.dataset.palette);
    localStorage.setItem(key, current);
  });
  $("palette-btn").onclick = $("appearance").onclick = async () => {
    await loadPacks();
    showDetails(panel);
  };
  $("match-widget-theme").onclick = async () => {
    const button = $("match-widget-theme");
    button.disabled = true;
    try {
      const targetId = palettes.has(current) ? current : "system";
      if (!["system", "light", "dark"].includes(targetId)) {
        await localPost("widget-themes", {action: "install", id: targetId});
      }
      await localPost("widget-themes", {action: "apply", id: targetId});
      $("palette-note").textContent = "Widget matched to " + palettes.get(targetId).name + ".";
    } catch {
      $("palette-note").textContent = "Couldn’t update the widget theme right now.";
    } finally {
      button.disabled = false;
    }
  };
  window.addEventListener("storage", event => {
    if (event.key === key || event.key === null) restore(localStorage.getItem(key));
  });
  renderOptions();
  restore(localStorage.getItem(key));
}
setupDashboardThemes();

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
  $("compare").hidden = !(data.comparison && (range === "week" || range === "month"));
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
  const comparing = comparePeriods && data.comparison && (range === "week" || range === "month");
  $("rank-apps").setAttribute("aria-pressed", apps);
  $("rank-sites").setAttribute("aria-pressed", !apps);
  $("rank-name").textContent = apps ? "App" : "Website";
  $("rank-secondary").textContent = comparing ? "Change" : "Share";
  $("more-ranked").hidden = !all.length;
  const visible = all.slice(0, 5);
  const rows = visible.map((item, i) => {
    const name = item.name + (item.estimated ? " *" : "");
    const open = el("button", {className: "rank-item", title: name,
      onclick: () => select(apps ? "app" : "site", item.name)},
      badgeFor(item), el("span", {className: "name-text", textContent: name}));
    const fill = el("span", {className: "fill"});
    fill.style.width = (data.total ? Math.min(100, 100 * item.seconds / data.total) : 0) + "%";
    fill.style.background = apps ? color(item.name) : "var(--s" + ((i+1)%6+1) + ")";
    open.append(el("span", {className: "track"}, fill));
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
  $("back").hidden = !(directory.open || $("split").open || activity.open || $("insights").open);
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
  const showMainComp = comparePeriods && comparison && (range === "month" || (range === "week" && comparison.total));
  $("comparison-summary").hidden = !showMainComp;
  if (!showMainComp) return;
  const change = Math.round(comparison.current_total - comparison.total);
  $("comparison-change").textContent = comparison.total ?
    (change ? fmt(Math.abs(change)) + (change > 0 ? " more" : " less") : "Same screen time") :
    (range === "month" ? "No activity recorded last month" : "No activity recorded in the previous 7 days");
  $("comparison-period").textContent = period(data.from, comparison.current_to) +
    " vs " + period(comparison.from, comparison.to);
}

function donut() {
  const svg = $("donut"), wheel = $("wheel-chart"), icons = $("wheel-icons"), R = 98, C = 2 * Math.PI * R;
  wheel.replaceChildren(); icons.replaceChildren();
  svg.replaceChildren(); $("legend").replaceChildren();
  const parts = data.apps.slice(0, 6).map(a => ({...a}));
  const rest = data.apps.slice(6).reduce((n, a) => n + a.seconds, 0);
  if (rest) parts.push({name: "Other", seconds: rest, other: true});
  const ring = (stroke, length, offset, target = svg) => {
    const c = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    for (const [k, v] of Object.entries({
      cx: 120, cy: 120, r: R, transform: "rotate(-90 120 120)",
      "stroke-dasharray": `${length} ${Math.max(0, C - length)}`, "stroke-dashoffset": -offset
    })) c.setAttribute(k, v);
    c.style.stroke = stroke; target.append(c); return c;
  };
  if (!data.total) wheel.append(ring("var(--line-soft)", C, 0).cloneNode());
  // Match arc boundaries to actual usage. Only place logos on roomy segments.
  // The full legend remains available through the breakdown button.
  const drawArc = (part, start, length, stroke, label) => {
    if (length <= 0) return;
    const gap = parts.length > 1 ? Math.min(4, length * .25) : 0;
    const arc = ring(stroke, length - gap, start + gap / 2, wheel);
    arc.setAttribute("aria-label", label);
    const open = () => part.other ? $("breakdown").click() : select("app", part.name);
    arc.onclick = open;
    tip(arc, label);
    if (part.other || length < 50) return;
    const angle = (start + length / 2) / R;
    const pin = el("button", {className: "wheel-pin", onclick: open}, badgeFor(part));
    pin.setAttribute("aria-label", label);
    pin.style.left = (50 + 100 * R / 240 * Math.sin(angle)) + "%";
    pin.style.top = (50 - 100 * R / 240 * Math.cos(angle)) + "%";
    tip(pin, label);
    icons.append(pin);
  };
  let offset = 0;
  const picked = selected && selected.type === "app" ? selected.key : null;
  for (const p of parts) {
    const length = p.seconds / data.total * C, stroke = p.other ? "var(--other)" : color(p.name);
    const c = ring(stroke, Math.max(length - (parts.length > 1 ? 2 : 0), 1), offset);
    offset += length;
    const share = pct(p.seconds, data.total);
    c.setAttribute("aria-label", p.name);
    const label = p.name + ": " + fmt(p.seconds) + " (" + share + ")";
    tip(c, label);
    drawArc(p, offset - length, length, stroke, label);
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
  registered: "Registered for sign-in. Windows should start Daybloom quietly each time you sign in.",
  other: "Windows startup points to another copy. Switch off and back on to use this one.",
  off: "No startup entry detected. Open Daybloom manually or enable Start with Windows in Settings."
};
const welcome = $("welcome"), startupToggle = $("startup-toggle");
let startupBusy = false;
welcome.onclose = () => localStorage.setItem("daybloom-welcome", "seen");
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
  if (!localStorage.getItem("daybloom-welcome") && !document.querySelector("dialog[open]")) {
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
  $("status-text").dataset.live = String(rawState === "active");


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

let requestId = 0, summaryAbort = null;
async function load() {
  if ($("stopped").open) return;
  const wanted = range, current = ++requestId;
  if (summaryAbort) summaryAbort.abort();
  const controller = summaryAbort = new AbortController();
  const timer = setTimeout(() => controller.abort(), 7000);
  try {
    const response = await fetch("/api/summary?range=" + wanted, {redirect:"error", signal:controller.signal});
    if (!response.ok) throw new Error();
    const text = await response.text();
    if (wanted !== range || current !== requestId) return;
    data = JSON.parse(text);
    if (text !== lastRender) {
      const focus = document.activeElement;
      const list = focus.closest("#rank-rows, #wheel-icons, #hours, #days, #legend, #results");
      const index = list ? Array.from(list.querySelectorAll("button")).indexOf(focus) : -1;
      lastRender = text;
      render();
      if (index >= 0) list.querySelectorAll("button")[index]?.focus({preventScroll:true});
    }
  } catch (err) {
    if (err?.name === "AbortError" || current !== requestId) return;
    data = null;
    lastRender = "";
    $("status-text").textContent = "Offline";
    $("status-text").dataset.live = "false";
    $("connection").dataset.live = "false";
    $("connection").textContent = "Unavailable";
    $("sub").textContent = "Showing the last available data. Open Daybloom to reconnect.";
  } finally {
    clearTimeout(timer);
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
let lastKnownDay = localIso(new Date());
setInterval(() => {
  if (document.hidden) return;
  load();
  const curDay = localIso(new Date());
  if (curDay !== lastKnownDay) {
    lastKnownDay = curDay;
    refreshOpenInsights();
  }
}, 5000);

const dialog = $("settings"), prefs = $("preferences");
let original = {};
function feedback(text) {
  $("feedback").textContent = text;
  if (text) $("feedback").scrollIntoView({block: "nearest"});
}
async function localPost(path, body) {
  const response = await fetch("/api/" + path, {
    method: "POST", redirect: "error",
    headers: {"X-Daybloom": "1", "Content-Type": "application/json"},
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
    await Promise.all([loadTimeline(), load(), refreshOpenInsights()]);
  } catch {
    $("timeline-feedback").textContent = "Couldn’t delete this record. Refresh the day and try again.";
  }
}

$("timeline-date").onchange = () => loadTimeline();
$("timeline-more").onclick = () => loadTimeline(true);
$("review-history").onclick = () => showTimeline();
$("detail-timeline").onclick = () => { if (selected?.type === "day") showTimeline(selected.key); };
timeline.onclose = () => {
  ++timelineRequest;
  if ($("insights").open && calLastFocus?.isConnected) calLastFocus.focus({preventScroll: true});
};

$("delete-range").onclick = async () => {
  const first = $("delete-from").value, last = $("delete-through").value;
  if (!first || !last || first > last) return feedback("Choose a valid start and end date.");
  if (!confirm(`Delete all recorded activity from ${first} through ${last}?`)) return;
  try {
    await localPost("history", {action: "delete-range", first, last, confirm: "DELETE"});
    feedback("Activity in this date range was deleted.");
    load();
    refreshOpenInsights();
  } catch {
    feedback("Deletion failed. Choose today or an earlier end date.");
  }
};

// ── Layered Insights & Activity Heatmap ───────────────────────────────────
const hourBands = [1, 3, 5, 8];
const insightsDialog = $("insights");
const heatmapEl = $("heatmap");
const previewEl = $("heatmap-preview");
const yearHeatmapEl = $("year-heatmap");
const dayHint = "Select a day for details";
const previewHint = "Hover or focus a day";
const monthFmt = new Intl.DateTimeFormat(undefined, {month: "long", year: "numeric"});
const shortMonthFmt = new Intl.DateTimeFormat(undefined, {month: "short"});
const shortDayFmt = new Intl.DateTimeFormat(undefined, {month: "short", day: "numeric"});

let insightData = null;        // summary for active dashboard range
let trendsWeekData = null;     // fallback 7-day summary when viewing Today/Yesterday trends
let recapMonthData = null;     // dedicated monthly summary so weekly views never alter recap
let insightsView = "overview"; // overview | trends | activity | breakdown | calendar
let insightsOriginBtn = null;
let breakdownTab = "apps";
let trendsCompare = true;
let calMode = "month";         // month | year
let calYear = new Date().getFullYear();
let calMonth = new Date().getMonth(); // 0-indexed
let calSelectedDate = null;
let calTodayStr = localIso(new Date());
let calYearListOpen = false;
let calLastFocus = null;
let previewReqId = 0, previewAbort = null;
let insightsReqId = 0, insightsAbort = null;
let calReqId = 0, calAbort = null;
let recapReqId = 0;

function localIso(d) {
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}
function parseIso(iso) {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d, 12, 0, 0);
}
function addDaysIso(iso, delta) {
  const d = parseIso(iso);
  d.setDate(d.getDate() + delta);
  return localIso(d);
}
function heatLevelFor(seconds) {
  if (!seconds || seconds <= 0) return 0;
  const hours = seconds / 3600;
  return 1 + hourBands.filter(limit => hours >= limit).length;
}
function fmtClockCutoff(hhmm) {
  if (!hhmm) return "";
  const [h, m] = hhmm.split(":").map(Number);
  const ampm = h < 12 ? "AM" : "PM";
  const hr = h % 12 || 12;
  return m ? `${hr}:${String(m).padStart(2, "0")} ${ampm}` : `${hr} ${ampm}`;
}
function hourRangeLabel(h) {
  const named = i => i === 0 ? "midnight" : i === 12 ? "noon" : hourLabel(i);
  return `${named(h)}–${named((h + 1) % 24)}`;
}
function cellDescription(iso, seconds, todayStr) {
  const full = calendar(iso, true);
  if (iso > todayStr) return `${full}: future date`;
  if (seconds === null || seconds === undefined || seconds <= 0) return `${full}: no recorded activity`;
  const dur = fmt(seconds);
  return iso === todayStr ? `${full}: ${dur} so far` : `${full}: ${dur}`;
}
function buildHeatLegend(target) {
  const items = [
    el("i", {className: "sample-empty", title: "No recorded activity"}),
    el("span", {textContent: "<1h"}),
  ];
  for (let lvl = 1; lvl <= 5; lvl++) {
    const start = lvl === 1 ? 0 : hourBands[lvl - 2];
    const end = lvl <= hourBands.length ? hourBands[lvl - 1] : null;
    const title = end === null ? `${start}h or more` : start ? `${start}h to under ${end}h` : `Under ${end}h`;
    const sample = el("i", {title});
    sample.dataset.level = String(lvl);
    items.push(sample);
  }
  items.push(el("span", {textContent: "8h+"}));
  target.replaceChildren(...items);
}
buildHeatLegend($("heat-scale"));
buildHeatLegend($("preview-heat-scale"));

function bindGridNav(container, previewId, hint, cols = 7, onActivate) {
  const updatePreview = cell => {
    const node = $(previewId);
    const label = cell?.getAttribute("aria-label") || hint;
    if (node.textContent !== label) node.textContent = label;
  };
  container.addEventListener("pointermove", e => {
    updatePreview(e.target.closest("button.heat-cell:not(:disabled)") || container.querySelector("button.heat-cell:focus-visible"));
  });
  container.addEventListener("pointerleave", () => updatePreview(container.querySelector("button.heat-cell:focus-visible")));
  container.addEventListener("focusout", () => updatePreview(container.querySelector("button.heat-cell:hover")));
  container.addEventListener("focusin", ({target}) => {
    if (!target.matches("button.heat-cell")) return;
    const prev = container.querySelector('button.heat-cell[tabindex="0"]');
    if (prev && prev !== target) prev.tabIndex = -1;
    target.tabIndex = 0;
    updatePreview(target);
  });
  container.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || !event.target.matches("button.heat-cell")) return;
    const cells = Array.from(container.querySelectorAll("button.heat-cell:not(:disabled):not([data-pad='true'])"));
    const i = cells.indexOf(event.target);
    if (i < 0) return;
    const step = typeof cols === "function" ? cols() : cols;
    let next = {
      ArrowLeft: i - 1, ArrowRight: i + 1, ArrowUp: i - step, ArrowDown: i + step,
      Home: 0, End: cells.length - 1
    }[event.key];
    if (!Number.isInteger(next)) return;
    event.preventDefault();
    next = Math.max(0, Math.min(cells.length - 1, next));
    cells[next]?.focus();
  });
  if (onActivate) {
    container.addEventListener("click", event => {
      const btn = event.target.closest("button.heat-cell[data-date]:not(:disabled)");
      if (btn) onActivate(btn);
    });
  }
}

bindGridNav(previewEl, "preview-readout", previewHint, 15, btn => {
  const iso = btn.dataset.date;
  const d = parseIso(iso);
  calYear = d.getFullYear();
  calMonth = d.getMonth();
  calSelectedDate = iso;
  calMode = "month";
  setInsightsView("calendar", btn);
});
bindGridNav(heatmapEl, "day-preview", dayHint, 7, btn => {
  calLastFocus = btn;
  calSelectedDate = btn.dataset.date;
  heatmapEl.querySelectorAll("[data-selected='true']").forEach(n => n.removeAttribute("data-selected"));
  btn.dataset.selected = "true";
  showTimeline(btn.dataset.date);
});
bindGridNav(yearHeatmapEl, "day-preview", dayHint, 1, btn => {
  calLastFocus = btn;
  calSelectedDate = btn.dataset.date;
  showTimeline(btn.dataset.date);
});
yearHeatmapEl.addEventListener("keydown", event => {
  if (event.altKey || event.ctrlKey || event.metaKey || !event.target.matches("button.year-cell[data-date]")) return;
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight" && event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
  event.stopPropagation();
  const iso = event.target.dataset.date;
  const delta = {ArrowUp: -1, ArrowDown: 1, ArrowLeft: -7, ArrowRight: 7}[event.key];
  const target = yearHeatmapEl.querySelector(`button.year-cell[data-date="${addDaysIso(iso, delta)}"]:not(:disabled)`);
  if (target) {
    event.preventDefault();
    target.focus();
  }
}, true);

function makeHeatCell(item, todayStr, labelText, opts = {}) {
  const iso = item.date;
  const future = iso > todayStr;
  const hasData = !future && typeof item.seconds === "number" && item.seconds > 0;
  const desc = cellDescription(iso, future ? null : item.seconds, todayStr);
  const btn = el("button", {
    type: "button",
    className: "heat-cell" + (opts.extraClass ? " " + opts.extraClass : ""),
    textContent: labelText,
    title: desc,
    disabled: future,
    tabIndex: opts.focusable ? 0 : -1
  });
  btn.dataset.date = iso;
  btn.setAttribute("aria-label", desc);
  if (future) btn.dataset.state = "future";
  else if (!hasData) btn.dataset.state = "empty";
  else btn.dataset.level = String(heatLevelFor(item.seconds));
  if (iso === todayStr) btn.dataset.today = "true";
  if (calSelectedDate === iso && !future) btn.dataset.selected = "true";
  return btn;
}

function selectObservations(summaryData) {
  const hours = summaryData.hours.map(hour => Object.values(hour).reduce((sum, s) => sum + s, 0));
  const maxHour = Math.max(...hours, 0);
  const peakIndices = maxHour > 0 ? hours.map((v, i) => v === maxHour ? i : -1).filter(i => i >= 0) : [];
  const comparison = summaryData.comparison;
  const total = summaryData.total || 0;
  const rangeLabel = {
    today: "today", yesterday: "yesterday", week: "in the last 7 days", month: "this month"
  }[summaryData.range] || "in this period";

  let headline;
  if (!total) {
    headline = "No activity recorded for this period";
  } else if (comparison && comparison.total > 0 && comparison.current_total >= 0) {
    const delta = Math.round(comparison.current_total - comparison.total);
    const word = delta ? `${fmt(Math.abs(delta))} ${delta > 0 ? "more" : "less"}` : "Same screen time";
    if (summaryData.range === "today") {
      const cut = fmtClockCutoff(comparison.cutoff_time);
      headline = delta ? `${word} than yesterday${cut ? " by " + cut : ""}` : `Same as yesterday${cut ? " by " + cut : ""}`;
    } else if (summaryData.range === "yesterday") {
      headline = delta ? `${word} than the day before` : "Same as the day before";
    } else if (summaryData.range === "week") {
      headline = delta ? `${word} than the previous 7 days` : "Same as the previous 7 days";
    } else {
      headline = delta ? `${word} than last month on matching dates` : "Same as last month on matching dates";
    }
  } else {
    headline = `${fmt(total)} recorded ${rangeLabel}`;
  }

  const facts = [];
  if (total > 0) {
    const top = summaryData.apps[0];
    if (top) {
      facts.push(`${top.name} accounted for ${pct(top.seconds, total)} of recorded time.`);
    }
    if (peakIndices.length) {
      const h = peakIndices[0];
      const tied = peakIndices.length > 1;
      const single = summaryData.range === "today" || summaryData.range === "yesterday";
      if (single) {
        facts.push(`${tied ? "One of your busiest hours was" : "Your busiest hour was"} ${hourRangeLabel(h)}.`);
      } else {
        facts.push(`${tied ? "One of your busiest hours of day:" : "Busiest hour of day:"} ${hourRangeLabel(h)}.`);
      }
    }
  }
  return {headline, facts: facts.slice(0, 2), peakIndices, maxHour};
}

function renderInsightsOverview(summaryData) {
  const {headline, facts} = selectObservations(summaryData);
  const periodLabel = summaryData.from === summaryData.to ? calendar(summaryData.from, true) : period(summaryData.from, summaryData.to);
  $("insights-period").textContent = `${periodLabel} · ${fmt(summaryData.total)} screen time`;
  $("insights-headline").textContent = headline;
  $("insight-list").replaceChildren(...facts.map(textContent => el("li", {textContent})));
}

function renderPreviewHeatmap(calData) {
  const todayStr = calData.today;
  calTodayStr = todayStr;
  const days = calData.days;
  if (!days.length) {
    previewEl.replaceChildren();
    return;
  }
  const focusIdx = days.length - 1;
  previewEl.replaceChildren(...days.map((item, i) =>
    makeHeatCell(item, todayStr, item.seconds ? "" : "–", {focusable: i === focusIdx})));
  $("preview-start").textContent = shortDayFmt.format(parseIso(days[0].date));
  $("preview-end").textContent = "Today";
  $("preview-readout").textContent = previewHint;
}

async function fetchCalendarRange(fromIso, toIso, kind) {
  const isPreview = kind === "preview";
  const reqId = isPreview ? ++previewReqId : ++calReqId;
  const prevAbort = isPreview ? previewAbort : calAbort;
  if (prevAbort) prevAbort.abort();
  const controller = new AbortController();
  if (isPreview) previewAbort = controller;
  else calAbort = controller;
  const timer = setTimeout(() => controller.abort(), 7000);
  try {
    const res = await fetch(`/api/calendar?from=${encodeURIComponent(fromIso)}&to=${encodeURIComponent(toIso)}`, {
      redirect: "error", signal: controller.signal
    });
    if (!res.ok) throw new Error();
    const json = await res.json();
    if ((isPreview ? reqId !== previewReqId : reqId !== calReqId)) return null;
    return json;
  } finally {
    clearTimeout(timer);
  }
}

async function loadPreviewHeatmap() {
  const todayStr = insightData?.today || data?.today || calTodayStr || localIso(new Date());
  const fromIso = addDaysIso(todayStr, -29);
  try {
    const cal = await fetchCalendarRange(fromIso, todayStr, "preview");
    if (!cal) return;
    calTodayStr = cal.today;
    renderPreviewHeatmap(cal);
  } catch (err) {
    if (err?.name === "AbortError") return;
    $("preview-readout").textContent = "Couldn’t load the 30-day preview.";
  }
}

function renderMonthCalendar(cal) {
  const todayStr = cal.today;
  calTodayStr = todayStr;
  const firstDate = new Date(calYear, calMonth, 1, 12, 0, 0);
  $("cal-heading").textContent = monthFmt.format(firstDate);
  const startDow = firstDate.getDay();
  const days = cal.days;
  const defaultFocus = days.findIndex(d => d.date === calSelectedDate);
  const todayIdx = days.findIndex(d => d.date === todayStr);
  const focusIdx = defaultFocus >= 0 ? defaultFocus : (todayIdx >= 0 ? todayIdx : Math.max(0, days.length - 1));
  const cells = days.map((item, i) => {
    const num = String(parseIso(item.date).getDate());
    const btn = makeHeatCell(item, todayStr, num, {focusable: i === focusIdx});
    if (i === 0) btn.style.gridColumnStart = String(startDow + 1);
    return btn;
  });
  heatmapEl.replaceChildren(
    ...["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"].map(textContent => el("small", {textContent})),
    ...cells
  );
  const nextMonthStart = localIso(new Date(calYear, calMonth + 1, 1, 12, 0, 0));
  $("cal-next").disabled = nextMonthStart > todayStr;
  $("day-preview").textContent = defaultFocus >= 0 ? cells[defaultFocus].getAttribute("aria-label") : dayHint;
}

function renderYearCalendar(cal) {
  const todayStr = cal.today;
  calTodayStr = todayStr;
  $("cal-heading").textContent = String(calYear);
  const byDate = new Map(cal.days.map(d => [d.date, d]));
  const jan1 = new Date(calYear, 0, 1, 12, 0, 0);
  const dec31 = new Date(calYear, 11, 31, 12, 0, 0);
  const startPad = jan1.getDay();
  const endPad = 6 - dec31.getDay();
  const totalDays = cal.days.length;
  const weeks = Math.ceil((startPad + totalDays + endPad) / 7);

  // Full GitHub-inspired Sunday-first grid (handles 52, 53, and 54-column leap years like 2000).
  const grid = el("div", {className: "year-grid"});
  const colsTemplate = `28px repeat(${weeks}, 13px)`;
  const monthsRow = el("div", {className: "year-months-row"});
  monthsRow.style.gridTemplateColumns = colsTemplate;
  monthsRow.append(el("span"));
  const monthStartCol = Array(12).fill(-1);
  cal.days.forEach((item, idx) => {
    const dt = parseIso(item.date);
    if (dt.getDate() === 1) monthStartCol[dt.getMonth()] = Math.floor((startPad + idx) / 7);
  });
  for (let w = 0; w < weeks; w++) {
    const m = monthStartCol.indexOf(w);
    if (m >= 0) {
      const mBtn = el("button", {
        type: "button", className: "year-month-btn",
        textContent: shortMonthFmt.format(new Date(calYear, m, 1, 12)),
        onclick: () => { calMonth = m; calMode = "month"; syncCalModeUI(); loadCalendar(); }
      });
      mBtn.setAttribute("aria-label", `Open ${monthFmt.format(new Date(calYear, m, 1, 12))}`);
      monthsRow.append(mBtn);
    } else {
      monthsRow.append(el("span"));
    }
  }
  grid.append(monthsRow);

  const dayNames = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const focusIso = calSelectedDate && calSelectedDate.startsWith(calYear + "-") ? calSelectedDate :
    (todayStr.startsWith(calYear + "-") ? todayStr : cal.days[cal.days.length - 1]?.date);
  for (let r = 0; r < 7; r++) {
    const rowEl = el("div", {className: "year-row"});
    rowEl.style.gridTemplateColumns = colsTemplate;
    rowEl.append(el("span", {className: "year-day-lbl", textContent: (r === 1 || r === 3 || r === 5) ? dayNames[r] : ""}));
    for (let w = 0; w < weeks; w++) {
      const offset = w * 7 + r - startPad;
      if (offset < 0 || offset >= totalDays) {
        const pad = el("span", {className: "year-cell"});
        pad.dataset.pad = "true";
        rowEl.append(pad);
      } else {
        const item = cal.days[offset];
        rowEl.append(makeHeatCell(item, todayStr, "", {extraClass: "year-cell", focusable: item.date === focusIso}));
      }
    }
    grid.append(rowEl);
  }

  // Narrow-screen quarter reflow
  const quarters = el("div", {className: "year-quarters"});
  for (let q = 0; q < 4; q++) {
    const qBox = el("div", {className: "year-quarter-card"});
    qBox.append(el("h4", {textContent: `Q${q + 1} ${calYear}`}));
    const qGrid = el("div", {className: "year-quarter-grid"});
    const qStart = new Date(calYear, q * 3, 1, 12, 0, 0);
    const qEnd = new Date(calYear, q * 3 + 3, 0, 12, 0, 0);
    for (let pad = 0; pad < qStart.getDay(); pad++) qGrid.append(el("span"));
    for (let dt = new Date(qStart); dt <= qEnd; dt.setDate(dt.getDate() + 1)) {
      const iso = localIso(dt);
      const item = byDate.get(iso) || {date: iso, seconds: null};
      qGrid.append(makeHeatCell(item, todayStr, "", {extraClass: "year-cell", focusable: false}));
    }
    qBox.append(qGrid);
    quarters.append(qBox);
  }
  yearHeatmapEl.replaceChildren(grid, quarters);

  // Accessible monthly summary list alternative
  const listItems = [];
  for (let m = 0; m < 12; m++) {
    const prefix = `${calYear}-${String(m + 1).padStart(2, "0")}-`;
    const mDays = cal.days.filter(d => d.date.startsWith(prefix));
    const recorded = mDays.filter(d => d.seconds && d.seconds > 0);
    const sum = recorded.reduce((acc, d) => acc + d.seconds, 0);
    const label = monthFmt.format(new Date(calYear, m, 1, 12));
    const btn = el("button", {
      type: "button",
      onclick: () => { calMonth = m; calMode = "month"; syncCalModeUI(); loadCalendar(); }
    }, el("strong", {textContent: shortMonthFmt.format(new Date(calYear, m, 1, 12))}),
      el("small", {textContent: recorded.length ? `${fmt(sum)} · ${recorded.length} ${recorded.length === 1 ? "day" : "days"}` : "No recorded activity"}));
    btn.setAttribute("aria-label", `${label}: ${recorded.length ? fmt(sum) : "no recorded activity"}`);
    listItems.push(el("li", {}, btn));
  }
  $("year-list").replaceChildren(...listItems);
  $("cal-next").disabled = calYear + 1 > Number(todayStr.slice(0, 4));
  $("day-preview").textContent = dayHint;
}

function syncCalModeUI() {
  const isYear = calMode === "year";
  document.querySelectorAll("[data-cal-mode]").forEach(btn =>
    btn.setAttribute("aria-selected", String(btn.dataset.calMode === calMode)));
  insightsDialog.dataset.wide = String(isYear && insightsView === "calendar");
  heatmapEl.hidden = isYear;
  $("cal-year-wrap").hidden = !isYear;
  $("year-list-toggle").hidden = !isYear;
  $("year-heatmap").hidden = calYearListOpen;
  $("year-list").hidden = !calYearListOpen;
  $("year-list-toggle").textContent = calYearListOpen ? "Show grid" : "Show as list";
  $("recap-btn").hidden = !insightData?.total && !(recapMonthData?.total);
}

async function loadCalendar() {
  $("cal-error").hidden = true;
  $("cal-status").hidden = false;
  $("cal-status").textContent = "Loading calendar…";
  const fromIso = calMode === "year" ? `${calYear}-01-01` : localIso(new Date(calYear, calMonth, 1, 12));
  const toIso = calMode === "year" ? `${calYear}-12-31` : localIso(new Date(calYear, calMonth + 1, 0, 12));
  try {
    const cal = await fetchCalendarRange(fromIso, toIso, "calendar");
    if (!cal) return;
    $("cal-status").hidden = true;
    if (calMode === "year") renderYearCalendar(cal);
    else renderMonthCalendar(cal);
    syncCalModeUI();
  } catch (err) {
    if (err?.name === "AbortError") return;
    $("cal-status").hidden = true;
    $("cal-error").hidden = false;
  }
}

function renderTrendsSubview() {
  const src = (insightData?.range === "week" || insightData?.range === "month") ? insightData : trendsWeekData;
  if (!src) {
    $("trends-summary").textContent = "Loading daily trends…";
    $("trends-bars").replaceChildren();
    $("trends-compare").hidden = true;
    return;
  }
  const hasPrev = !!(src.comparison && src.comparison.total > 0);
  $("trends-compare").hidden = !hasPrev;
  $("trends-compare").setAttribute("aria-pressed", String(trendsCompare));
  const comparing = trendsCompare && hasPrev;
  const monthly = src.range === "month";
  $("trends-summary").textContent = (insightData?.range === "today" || insightData?.range === "yesterday") ?
    `Last 7 days · ${fmt(src.total)} total` : `${period(src.from, src.to)} · ${fmt(src.total)} total`;
  $("trends-bars").classList.toggle("monthly-bars", monthly);
  $("trends-bars").classList.toggle("paired-bars", comparing);
  $("trends-bars").style.setProperty("--day-count", src.days.length);
  stackedColumns("trends-bars", src.days.map((day, idx) => {
    const label = monthly ? (idx % 5 === 0 ? String(idx + 1) : "") :
      parseIso(day.date).toLocaleDateString(undefined, {weekday: "short"});
    const earlier = comparing ? src.comparison.days[idx] : null;
    const full = calendar(day.date);
    return {
      label, full, seconds: day.seconds, previous: earlier?.seconds,
      tip: `${full}: ${fmt(day.seconds)}` + (earlier ? ` · ${calendar(earlier.date)}: ${fmt(earlier.seconds)}` : ""),
      onclick: () => { calSelectedDate = day.date; showTimeline(day.date); }
    };
  }), !monthly, comparing);
}

function renderActivitySubview() {
  if (!insightData) return;
  const {peakIndices, maxHour} = selectObservations(insightData);
  const hourTotals = insightData.hours.map(h => Object.values(h).reduce((a, b) => a + b, 0));
  $("activity-summary").textContent = maxHour > 0 ?
    `${period(insightData.from, insightData.to)} · ${fmt(insightData.total)} across active hours` :
    "No activity recorded in this period.";
  const peakBtn = $("activity-peak-btn");
  if (peakIndices.length) {
    peakBtn.hidden = false;
    peakBtn.textContent = `Peak: ${hourRangeLabel(peakIndices[0])}`;
    peakBtn.onclick = () => select("hour", peakIndices[0]);
  } else {
    peakBtn.hidden = true;
  }
  stackedColumns("activity-bars", insightData.hours.map((h, i) => {
    const entries = Object.entries(h).sort((a, b) => b[1] - a[1]);
    return {
      label: i % 4 === 0 ? hourLabel(i).replace(" ", "").toLowerCase() : "",
      isPeak: maxHour > 0 && i === peakIndices[0],
      tip: `${hourRangeLabel(i)}: ${fmt(hourTotals[i])}` + (entries[0] ? ` · top: ${entries[0][0]}` : ""),
      seconds: hourTotals[i],
      segments: entries.map(([name, seconds]) => ({seconds, color: color(name)})),
      onclick: () => select("hour", i)
    };
  }), false);
}

function renderBreakdownSubview() {
  if (!insightData) return;
  document.querySelectorAll("[data-bd]").forEach(btn =>
    btn.setAttribute("aria-selected", String(btn.dataset.bd === breakdownTab)));
  let rows = [], empty = "No activity recorded for this period.";
  if (breakdownTab === "apps") {
    const max = insightData.apps[0]?.seconds || 1;
    rows = insightData.apps.map(item => {
      const li = row(item.name, item.seconds, max, color(item.name), () => select("app", item.name), false, insightData.total);
      li.firstChild.prepend(badgeFor(item));
      return li;
    });
    empty = "No apps recorded for this period.";
  } else if (breakdownTab === "sites") {
    const max = insightData.sites[0]?.seconds || 1;
    rows = insightData.sites.map((item, i) => {
      const li = row(item.name + (item.estimated ? " *" : ""), item.seconds, max, `var(--s${(i + 1) % 6 + 1})`,
        () => select("site", item.name), false, insightData.total);
      li.firstChild.prepend(badgeFor(item));
      return li;
    });
    empty = "No websites recorded for this period.";
  } else {
    const cats = insightData.categories || [];
    const max = cats[0]?.[1] || 1;
    rows = cats.map(([name, seconds]) =>
      row(name, seconds, max, "var(--bar)", null, false, insightData.total));
    empty = "No categories recorded yet.";
  }
  list("breakdown-list", rows, empty);
}

function setInsightsView(view, originBtn = null) {
  insightsView = view;
  if (originBtn) insightsOriginBtn = originBtn;
  const titles = {overview: "Insights", trends: "Trends", activity: "Activity", breakdown: "Breakdown", calendar: "Calendar"};
  $("insights-title").textContent = titles[view] || "Insights";
  $("insights-back").hidden = view === "overview";
  $("insights-period").hidden = view !== "overview";
  insightsDialog.dataset.wide = String(view === "calendar" && calMode === "year");
  for (const name of ["overview", "trends", "activity", "breakdown", "calendar"]) {
    $("insights-" + name).hidden = view !== name;
  }
  if (view === "trends") {
    renderTrendsSubview();
    if (!trendsWeekData && insightData && (insightData.range === "today" || insightData.range === "yesterday")) {
      fetch("/api/summary?range=week", {redirect: "error"}).then(r => r.ok ? r.json() : null).then(d => {
        if (d) { trendsWeekData = d; if (insightsView === "trends") renderTrendsSubview(); }
      }).catch(() => {});
    }
  } else if (view === "activity") {
    renderActivitySubview();
  } else if (view === "breakdown") {
    renderBreakdownSubview();
  } else if (view === "calendar") {
    syncCalModeUI();
    loadCalendar();
  }
}

async function loadInsights() {
  const reqId = ++insightsReqId;
  if (insightsAbort) insightsAbort.abort();
  const controller = insightsAbort = new AbortController();
  const timer = setTimeout(() => controller.abort(), 7000);
  $("insights-error").hidden = true;
  $("insights-period").textContent = "Loading insights…";
  $("insights-headline").textContent = "";
  $("insight-list").replaceChildren();
  const wanted = range;
  try {
    const response = await fetch("/api/summary?range=" + encodeURIComponent(wanted), {
      redirect: "error", signal: controller.signal
    });
    if (!response.ok) throw new Error();
    const json = await response.json();
    if (reqId !== insightsReqId) return;
    insightData = json;
    if (wanted === "week") trendsWeekData = json;
    if (wanted === "month") recapMonthData = json;
    renderInsightsOverview(insightData);
    if (insightsView === "trends") renderTrendsSubview();
    else if (insightsView === "activity") renderActivitySubview();
    else if (insightsView === "breakdown") renderBreakdownSubview();
    $("recap-btn").hidden = !(recapMonthData?.total || (wanted === "month" && insightData.total) || insightData.total);
  } catch (err) {
    if (err?.name === "AbortError" || reqId !== insightsReqId) return;
    $("insights-period").textContent = "";
    $("insights-error").hidden = false;
    $("insights-error-text").textContent = "Couldn’t load insights for this period.";
  } finally {
    clearTimeout(timer);
  }
  loadPreviewHeatmap();
}

function refreshOpenInsights() {
  if (!insightsDialog.open) return Promise.resolve();
  const tasks = [loadInsights()];
  if (insightsView === "calendar") tasks.push(loadCalendar());
  return Promise.all(tasks);
}

$("insights-btn").onclick = () => {
  insightsView = "overview";
  insightsOriginBtn = null;
  trendsWeekData = null;
  calYearListOpen = false;
  const now = parseIso(data?.today || calTodayStr || localIso(new Date()));
  calYear = now.getFullYear();
  calMonth = now.getMonth();
  calSelectedDate = null;
  setInsightsView("overview");
  showDetails(insightsDialog);
  loadInsights();
};
$("insights-back").onclick = () => {
  setInsightsView("overview");
  if (insightsOriginBtn?.isConnected) insightsOriginBtn.focus({preventScroll: true});
};
insightsDialog.addEventListener("cancel", event => {
  if (insightsView !== "overview") {
    event.preventDefault();
    setInsightsView("overview");
    if (insightsOriginBtn?.isConnected) insightsOriginBtn.focus({preventScroll: true});
  }
});
insightsDialog.onclose = () => {
  ++insightsReqId; ++previewReqId; ++calReqId;
  if (insightsAbort) insightsAbort.abort();
  if (previewAbort) previewAbort.abort();
  if (calAbort) calAbort.abort();
  insightsDialog.dataset.wide = "false";
};
$("insights-retry").onclick = loadInsights;
$("cal-retry").onclick = loadCalendar;
$("open-calendar").onclick = () => {
  const now = parseIso(calTodayStr || localIso(new Date()));
  calYear = now.getFullYear();
  calMonth = now.getMonth();
  calSelectedDate = localIso(now);
  calMode = "month";
  setInsightsView("calendar", $("open-calendar"));
};
document.querySelectorAll("#insights-nav [data-view]").forEach(btn => {
  btn.onclick = () => setInsightsView(btn.dataset.view, btn);
});
$("trends-compare").onclick = () => { trendsCompare = !trendsCompare; renderTrendsSubview(); };
document.querySelectorAll("[data-bd]").forEach(btn => {
  btn.onclick = () => { breakdownTab = btn.dataset.bd; renderBreakdownSubview(); };
});
document.querySelectorAll("[data-cal-mode]").forEach(btn => {
  btn.onclick = () => { calMode = btn.dataset.calMode; calYearListOpen = false; syncCalModeUI(); loadCalendar(); };
});
$("cal-prev").onclick = () => {
  if (calMode === "year") calYear -= 1;
  else {
    calMonth -= 1;
    if (calMonth < 0) { calMonth = 11; calYear -= 1; }
  }
  loadCalendar();
};
$("cal-next").onclick = () => {
  if (calMode === "year") calYear += 1;
  else {
    calMonth += 1;
    if (calMonth > 11) { calMonth = 0; calYear += 1; }
  }
  loadCalendar();
};
$("cal-today").onclick = () => {
  const today = parseIso(calTodayStr || localIso(new Date()));
  calYear = today.getFullYear();
  calMonth = today.getMonth();
  calSelectedDate = localIso(today);
  calYearListOpen = false;
  loadCalendar();
};
$("year-list-toggle").onclick = () => {
  calYearListOpen = !calYearListOpen;
  syncCalModeUI();
};
$("cal-export-link").onclick = () => {
  $("settings-btn").click();
  setTimeout(() => { $("manage").open = true; $("manage").scrollIntoView({block: "nearest"}); }, 60);
};

// Keep recap strictly tied to calendar month regardless of active Insights range.
function monthlyStats(month) {
  const day = month.days.reduce((best, next) => next.seconds > (best?.seconds || 0) ? next : best, null);
  const hours = month.hours.map(hour => Object.values(hour).reduce((sum, seconds) => sum + seconds, 0));
  const gaming = (month.categories || []).find(([name]) => name === "Gaming")?.[1] || 0;
  return {day, peak: hours.indexOf(Math.max(...hours)), gaming};
}

function drawRecap() {
  const month = recapMonthData;
  if (!month) return;
  const {day, peak, gaming} = monthlyStats(month);
  const hideNames = $("recap-anonymous").checked;
  const canvas = $("recap-image"), context = canvas.getContext("2d");
  const heading = `${monthName(month.from)} in Daybloom`;
  context.fillStyle = "#eff6f2";
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = "#153730";
  context.font = "600 51px Segoe UI, sans-serif";
  context.fillText(heading, 54, 103, 732);
  context.font = "700 86px Segoe UI, sans-serif";
  context.fillText(fmt(month.total), 50, 226, 730);
  context.font = "28px Segoe UI, sans-serif";
  context.fillText("PC screen time this month", 54, 272);

  const facts = [
    ["Top app", hideNames ? "Hidden" : (month.apps[0]?.name || "—")],
    ["Gaming", fmt(gaming)],
    ["Busiest day", day && calendar(day.date)],
    ["Peak hour", hourLabel(peak)]
  ];
  if ($("recap-site").checked && month.sites.length) {
    facts.push(["Top website", hideNames ? "Hidden" : month.sites[0].name]);
  }
  facts.forEach(([label, value], i) => {
    const top = 332 + i * 48;
    context.fillStyle = "#45665f";
    context.fillText(label, 54, top, 245);
    context.fillStyle = "#153730";
    context.fillText(value || "—", 306, top, 480);
  });
  const max = day?.seconds || 1;
  context.fillStyle = "#137966";
  const width = 730 / Math.max(1, month.days.length);
  month.days.forEach((entry, i) => {
    const height = 145 * entry.seconds / max;
    context.fillRect(54 + i * width, 745 - height, Math.min(35, width * .67), height);
  });
  context.fillStyle = "#45665f";
  context.font = "23px Segoe UI, sans-serif";
  context.fillText(period(month.from, month.to), 54, 797);
  canvas.setAttribute("aria-label", `${heading}. ${fmt(month.total)} PC screen time. ${facts.map(([k, v]) => `${k}: ${v || "—"}`).join(". ")}`);
}

$("recap-btn").onclick = async () => {
  const req = ++recapReqId;
  try {
    const res = await fetch("/api/summary?range=month", {redirect: "error", signal: AbortSignal.timeout(7000)});
    if (!res.ok || req !== recapReqId) return;
    recapMonthData = await res.json();
  } catch {
    return;
  }
  if (!recapMonthData?.total) return;
  $("recap-site").checked = false;
  $("recap-anonymous").checked = false;
  $("recap-site").closest("label").hidden = !recapMonthData.sites.length;
  drawRecap();
  showDetails($("recap"));
};
$("recap-site").onchange = drawRecap;
$("recap-anonymous").onchange = drawRecap;
$("recap-save").onclick = () => $("recap-image").toBlob(blob => {
  if (blob && recapMonthData) download(blob, `daybloom-${recapMonthData.from.slice(0, 7)}.png`);
});
$("settings-btn").onclick = async () => {
  $("manage").open = false;
  showAdvanced(localStorage.getItem("daybloom-developer") === "1");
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
  localStorage.setItem("daybloom-developer", enabled ? "1" : "0");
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
      el("strong", {textContent: "3h 42m"})), el("i", {className: "theme-wheel"}));
    for (const [key, color] of [["top", pack.hero[0]], ["bottom", pack.hero[2]], ["ink", pack.ink], ["border", pack.border], ["accent", pack.accent]]) {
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
      download(await response.blob(), `${fields.id}.daybloom-theme.json`);
      $("theme-status").textContent = "Theme file downloaded.";
    } else {
      renderThemeGallery(await response.json());
      $("theme-status").textContent = ({install: "Theme installed. Choose Apply to use it.",
        apply: "Widget theme applied."})[action] || "";
    }
  } catch {
    $("theme-status").textContent = "Couldn’t use that theme pack. Choose a valid Daybloom theme file or try again.";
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

for (const format of ["csv", "json"]) {
  $(format).onclick = async () => {
    try {
      const res = await localPost("export", {format});
      download(await res.blob(), "daybloom-sessions." + format);
    } catch (err) { feedback(err.message); }
  };
}

$("backup-download").onclick = async () => {
  try {
    const response = await localPost("backup", {action: "export"});
    download(await response.blob(), "daybloom-history-backup.json");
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
  if (file.size > 32 * 1024 * 1024) return feedback("Choose a Daybloom backup smaller than 32 MB.");
  if (!confirm("Replace this PC’s activity history and category choices with this backup?")) return;
  try {
    const backup = JSON.parse(await file.text());
    await localPost("backup", {action: "restore", confirm: "REPLACE", backup});
    feedback("History restored.");
    load();
    refreshOpenInsights();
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
    refreshOpenInsights();
  } catch (err) { feedback("Deletion failed. Choose today or an earlier date."); }
}
$("quit-app").onclick = async () => {
  if (!confirm("Quit Daybloom? Tracking will stop and the widget will close. Unsaved settings will be lost.")) return;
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
