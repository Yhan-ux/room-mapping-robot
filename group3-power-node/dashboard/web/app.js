/* Dashboard page logic.
 *
 * Receives the hub's events from the Python program (Server-Sent Events on /events) and sends
 * commands back with POST /api/cmd and /api/drive; the Python program publishes them on MQTT.
 *
 * Driving: while an arrow / WASD key or a pad button is held, {l, r} goes out every 100 ms
 * (robot/remote/drive); on release one {0, 0}, then silence, so the robot node's 300 ms timeout
 * holds the robot. If this page loses focus, every held key is released.
 */
"use strict";

const $ = id => document.getElementById(id);
const DRIVE_MS = 100;
// A phone opens the link printed by the laptop (…/?key=123456); the key goes with every request.
const KEY = new URLSearchParams(location.search).get("key") || "";

const state = {
  cfg: { max_speed_mm_s: 400, default_speed_mm_s: 200, turn_ratio: 0.5, pack_full_mv: 12600, pack_low_mv: 10500,
         pack_critical_mv: 9900, pack_empty_mv: 9000, rail_min_mv: 4750, rail_max_mv: 5250 },
  status: null,
  scans: [],          // [{scan, row}]
  selected: -1,
  keyHeld: new Set(),
  padHeld: new Set(),
  driving: false,
  quitting: false,
  modePending: null,  // "manual" / "auto" just sent, until robot/mode reports it or 2 s pass
  modeTimer: null,
};

const map = new RobotMap($("map"), { onSelect: i => selectScan(i, true) });

// ---------- helpers ----------
const fmt = (v, p = 0) => (v === null || v === undefined || Number.isNaN(v)) ? "—" : Number(v).toFixed(p);
const signed = (v, p = 1) => (v === null || v === undefined) ? "—" : (v > 0 ? "+" : "") + Number(v).toFixed(p);
const metres = mm => (mm ? (mm / 1000).toFixed(3) + " m" : "—");
const cap = t => (t ? String(t).charAt(0).toUpperCase() + String(t).slice(1) : t);
const ago = s => (s === null || s === undefined) ? "" : s < 60 ? `${Math.floor(s)} s` : s < 3600 ? `${Math.floor(s / 60)} min` : `${Math.floor(s / 3600)} h`;
const clock = s => [s / 3600, (s / 60) % 60, s % 60].map(v => String(Math.floor(v)).padStart(2, "0")).join(":");

async function post(path, body, headers = {}) {
  try {
    const r = await fetch(path, { method: "POST", body, headers: Object.assign({ "X-Key": KEY }, headers) });
    return await r.json();
  } catch (e) {
    return { ok: false, error: "The dashboard program is not reachable." };
  }
}

// ---------- notices: short messages in the bottom-right corner, newest at the bottom, at most three ----------
// level: info (neutral), ok, warn, error; the stripe on the left carries the level, the text stays plain.
const NOTICE_MS = { info: 3000, ok: 3500, warn: 6000, error: 8000 };
function notify(level, title, text = "") {
  const box = $("notices");
  const n = document.createElement("div");
  n.className = "notice";
  n.dataset.level = level;
  n.setAttribute("role", level === "error" || level === "warn" ? "alert" : "status");
  n.innerHTML = '<div class="notice-body"><b></b><span></span></div>' +
    '<button class="notice-close" type="button" aria-label="Dismiss" title="Dismiss">' +
    '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg></button>';
  n.querySelector("b").textContent = title;
  const sp = n.querySelector("span");
  if (text) sp.textContent = text; else sp.remove();
  const close = () => { if (n.isConnected) n.remove(); };
  n.querySelector("button").addEventListener("click", close);
  box.appendChild(n);
  while (box.children.length > 3) box.firstElementChild.remove();
  setTimeout(close, NOTICE_MS[level] || 4000);
}

// ---------- commands ----------
const CMD_NAMES = { stop: "Stop", manual: "Manual mode", auto: "Auto mode", scan: "Scan", start: "Start" };
async function cmd(word) {
  if (word === "stop") {
    state.keyHeld.clear(); state.padHeld.clear(); renderPad();
    if (navigator.vibrate) navigator.vibrate(60);
    const s = $("btn-stop"); s.classList.add("flash"); setTimeout(() => s.classList.remove("flash"), 150);
  }
  const r = await post("/api/cmd", JSON.stringify({ cmd: word }), { "Content-Type": "application/json" });
  const name = CMD_NAMES[word] || cap(word);
  if (!r.ok) { notify("error", `${name} not sent`, r.error || "No connection to the broker."); return; }
  const st = state.status;
  if (st && st.nodes.power !== "online") {
    if (word === "stop") notify("warn", "Stop sent", "The robot node is offline. When it loses the broker it stops the robot by itself.");
    else notify("warn", word === "scan" ? "Scan not taken" : `${name} not applied`, "The robot node is offline, so nothing acts on this command.");
    return;
  }
  notify("info", { stop: "Stop sent", scan: "Scan requested", start: "Start sent" }[word] || `${name} requested`);
  if (word === "manual" || word === "auto") watchMode(word);
}

// The mode switch shows what the robot node reports, so a mode command that the robot node does not act on
// (auto mode not built, OPT-1) would otherwise look like a dead button. Mark the side as pending and, if
// robot/mode has not changed within 2 s, say so.
function watchMode(word) {
  clearTimeout(state.modeTimer);
  document.querySelectorAll("[data-mode-btn]").forEach(b => { b.dataset.pending = String(b.dataset.modeBtn === word); });
  state.modePending = word;
  state.modeTimer = setTimeout(() => {
    const now = state.status && state.status.mode;
    if (state.modePending === word && now !== word)
      notify("warn", `${CMD_NAMES[word]} not confirmed`, now
        ? `The robot node still reports ${now} mode.` + (word === "auto" ? " Auto mode may not be built on the robot node yet (OPT‑1)." : "")
        : "The robot node does not report a mode.");
    endModeWatch();
  }, 2000);
}
function endModeWatch() {
  clearTimeout(state.modeTimer);
  state.modePending = null;
  document.querySelectorAll("[data-mode-btn]").forEach(b => { b.dataset.pending = "false"; });
}

document.querySelectorAll("[data-cmd]").forEach(b => b.addEventListener("click", () => { cmd(b.dataset.cmd); b.blur(); }));
$("btn-stop").addEventListener("click", e => { cmd("stop"); e.currentTarget.blur(); });

// ---------- driving ----------
const KEYS = { ArrowUp: "up", KeyW: "up", ArrowDown: "down", KeyS: "down", ArrowLeft: "left", KeyA: "left", ArrowRight: "right", KeyD: "right" };

function held() { return new Set([...state.keyHeld, ...state.padHeld]); }

function wheelSpeeds() {
  const h = held();
  const f = (h.has("up") ? 1 : 0) - (h.has("down") ? 1 : 0);
  const t = (h.has("left") ? 1 : 0) - (h.has("right") ? 1 : 0);   // left = counterclockwise
  const v = Number($("speed").value), w = v * state.cfg.turn_ratio;
  return [Math.round(f * v - t * w), Math.round(f * v + t * w)];
}

function renderWheels(l, r) {
  const top = state.cfg.max_speed_mm_s * (1 + state.cfg.turn_ratio);
  for (const [bar, val, v] of [["wl", "wl-v", l], ["wr", "wr-v", r]]) {
    const pct = Math.min(50, Math.abs(v) / top * 50);
    const el = $(bar);
    el.style.width = pct + "%";
    el.style.left = v >= 0 ? "50%" : (50 - pct) + "%";
    $(val).textContent = v;
  }
}

function renderPad() {
  const h = held();
  document.querySelectorAll("#dpad button").forEach(b => {
    const dirs = b.dataset.dir.split(" ");
    b.classList.toggle("held", dirs.every(d => h.has(d)) && dirs.length === h.size);
  });
}

setInterval(() => {
  const [l, r] = wheelSpeeds();
  if (l || r) {
    post("/api/drive", JSON.stringify({ l, r }), { "Content-Type": "application/json" });
    state.driving = true;
    renderWheels(l, r);
  } else if (state.driving) {
    post("/api/drive", JSON.stringify({ l: 0, r: 0 }), { "Content-Type": "application/json" });
    state.driving = false;
    renderWheels(0, 0);
  }
}, DRIVE_MS);

document.addEventListener("keydown", e => {
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.target.tagName === "INPUT" && e.target.type !== "range" && e.target.type !== "checkbox") return;
  if (e.code === "Space" || e.code === "Escape") {
    // Stop works everywhere, even with a dialog open. preventDefault keeps Space from also clicking a focused
    // button, but it also cancels the browser's own Esc-closes-the-dialog, so close open dialogs here.
    e.preventDefault();
    if (e.code === "Escape") document.querySelectorAll("dialog[open]").forEach(d => d.close());
    if (!e.repeat) cmd("stop");
    return;
  }
  if (document.querySelector("dialog[open]")) {           // no driving or mode keys behind a dialog
    if (e.key === "?" && !e.repeat) { e.preventDefault(); toggleHelp(); }
    return;
  }
  if (KEYS[e.code]) {
    e.preventDefault();
    if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
    state.keyHeld.add(KEYS[e.code]); renderPad();
  } else if (e.code === "KeyM" && !e.repeat) cmd("manual");
  else if (e.code === "KeyC" && !e.repeat) cmd("scan");
  else if (e.key === "?" && !e.repeat) { e.preventDefault(); toggleHelp(); }
});
document.addEventListener("keyup", e => {
  if (KEYS[e.code]) { state.keyHeld.delete(KEYS[e.code]); renderPad(); }
  if (e.code === "Space") e.preventDefault();        // a focused button must not also "click"
});
// Safety: if the page loses focus while a key is held, the key-up never arrives.
const releaseAll = () => { state.keyHeld.clear(); state.padHeld.clear(); renderPad(); };
window.addEventListener("blur", releaseAll);
document.addEventListener("visibilitychange", () => { if (document.hidden) releaseAll(); });

document.querySelectorAll("#dpad button").forEach(b => {
  const dirs = b.dataset.dir.split(" ");
  const down = e => { e.preventDefault(); b.setPointerCapture(e.pointerId); state.padHeld = new Set(dirs); renderPad(); };
  const up = () => { state.padHeld.clear(); renderPad(); };
  b.addEventListener("pointerdown", down);
  b.addEventListener("pointerup", up);
  b.addEventListener("pointercancel", up);
  b.addEventListener("lostpointercapture", up);
});

$("speed").addEventListener("input", e => {
  $("speed-out").textContent = `${e.target.value} mm/s`;
  $("speed-center").textContent = e.target.value;
});
$("speed").addEventListener("change", e => e.target.blur());

// ---------- status ----------
function renderStatus(st) {
  state.status = st;
  const pill = $("broker-pill");
  pill.dataset.state = st.link_up ? "online" : "offline";
  $("broker-text").textContent = cap(st.link_up ? "connected" : st.link);

  const mode = st.mode || "unknown";
  $("mode-badge").dataset.mode = mode;
  $("mode-text").textContent = st.mode || "—";
  $("drive-card").classList.toggle("inactive", !!st.mode && st.mode !== "manual");
  // the switch shows what the robot node reports; neither side is lit while it is stopped or unknown
  document.querySelectorAll("[data-mode-btn]").forEach(b => b.setAttribute("aria-checked", String(st.mode === b.dataset.modeBtn)));
  if (state.modePending && st.mode === state.modePending) endModeWatch();
  $("btn-start").disabled = st.mode !== "auto";
  $("session").textContent = clock(st.uptime || 0);

  for (const sp of document.querySelectorAll("#mini [data-node]")) sp.dataset.state = st.nodes[sp.dataset.node];
  $("mini-batt").textContent = st.telemetry && !st.telemetry.stale ? `${(st.telemetry.pack_mv / 1000).toFixed(1)} V` : "— V";
  $("mini-batt").dataset.state = st.telemetry && !st.telemetry.stale ? st.telemetry.state : "unknown";
  for (const li of document.querySelectorAll(".nodes li")) {
    const v = st.nodes[li.dataset.node];
    li.dataset.state = v;
    li.querySelector("b").textContent = v;
    li.querySelector(".age").textContent = st.node_age ? ago(st.node_age[li.dataset.node]) : "";
  }
  $("nodes-note").textContent = !st.link_up ? "No connection to the broker."
    : st.nodes.power !== "online" ? "Robot node offline. Drive and lidar are unknown." : "";

  // battery
  const t = st.telemetry, c = state.cfg;
  if (t) {
    $("pack-v").textContent = (t.pack_mv / 1000).toFixed(2);
    const chip = $("batt-state");
    chip.dataset.state = t.stale ? "unknown" : t.state;
    chip.textContent = t.stale ? "no data" : (t.state || "?");
    const railOk = t.rail5_mv >= c.rail_min_mv && t.rail5_mv <= c.rail_max_mv;
    $("rail-v").innerHTML = `${(t.rail5_mv / 1000).toFixed(2)} V <span class="${railOk ? "ok" : "bad"}">${railOk ? "In range" : "Out of range"}</span>`;
    $("tel-age").textContent = t.stale ? `Stale, ${fmt(t.age)} s` : "";
  }
  drawChart();

  // pose
  const o = st.odom;
  if (o) {
    $("pose-x").textContent = fmt(o.x) + " mm";
    $("pose-y").textContent = fmt(o.y) + " mm";
    $("pose-h").textContent = fmt(o.h, 1) + "°";
    $("pose-s").textContent = cap(o.state_name);
    $("odom-age").textContent = o.stale ? `Stale, ${fmt(o.age)} s` : "";
    map.setRobot(o, st.mode === "stopped");
  }

  // recording, or the file being shown
  const rec = $("rec");
  if (st.source !== "live") {
    rec.dataset.rec = "file"; $("rec-k").textContent = "Showing"; $("rec-text").textContent = st.source;
    rec.title = `Replaying ${st.source}`;
  } else if (state.cfg.broker === null || !st.record) {
    rec.dataset.rec = "off"; $("rec-k").textContent = "Recording"; $("rec-text").textContent = "Off"; rec.title = "";
  } else {
    rec.dataset.rec = "on"; $("rec-k").textContent = "Recording";
    $("rec-text").textContent = `${st.recorded} scan${st.recorded === 1 ? "" : "s"}`;
    rec.title = "Writing to group3-power-node/logs/: " + [st.record, ...(st.trace || [])].join(", ")
      + ". Each file is created at its first message.";
  }

  renderHint();
}

function renderHint() {
  const st = state.status, h = $("hint");
  let level = null, text = "";
  if (!st) return;
  if (state.cfg.broker === null) { level = "warn"; text = "<b>Replay only</b><span>No broker is used, so commands are not sent.</span>"; }
  else if (!st.link_up) { level = "error"; text = "<b>No connection to the broker</b><span>Commands are not delivered. Check that Mosquitto is running.</span>"; }
  else if (st.nodes.power !== "online") { level = "warn"; text = "<b>Robot node offline</b><span>Commands are not delivered.</span>"; }
  else if (st.telemetry && !st.telemetry.stale && st.telemetry.state === "critical") { level = "error"; text = "<b>Battery critical</b><span>The robot has stopped. Charge the pack.</span>"; }
  else if (st.mode === "stopped") { level = "warn"; text = "<b>Robot stopped</b><span>Press Manual to drive again.</span>"; }
  else if (st.nodes.lidar !== "online") { level = "warn"; text = "<b>Lidar offline</b><span>Scans will not arrive.</span>"; }
  h.hidden = !level;
  if (level) { h.dataset.level = level; h.innerHTML = text; }
}

// ---------- scans ----------
function addRow(item, i) {
  const r = item.row;
  const tr = document.createElement("tr");
  const bad = r.err !== null && Math.abs(r.err) > 10;
  // every cell goes through fmt / signed, which only ever produce numbers or a dash
  tr.innerHTML = `<td><b>${fmt(r.seq)}</b></td><td>${fmt(r.x)}</td><td>${fmt(r.y)}</td><td>${fmt(r.h, 1)}</td>
    <td>${r.length ? fmt(r.length) : "—"}</td><td>${r.width ? fmt(r.width) : "—"}</td><td>${signed(r.turn)}</td><td>${signed(r.dh)}</td>
    <td class="${bad ? "flag" : ""}">${signed(r.err)}</td><td>${fmt(r.corr, 3)}</td><td>${fmt(r.valid)}/360</td>`;
  tr.addEventListener("click", () => selectScan(i, false));
  $("scan-rows").appendChild(tr);
}

function renderScans() {
  $("scan-rows").innerHTML = "";
  state.scans.forEach(addRow);
  $("scan-count").textContent = state.scans.length;
  $("table-empty").hidden = state.scans.length > 0;
  $("map-empty").hidden = state.scans.length > 0;
}

function selectScan(i, fromMap) {
  state.selected = i;
  map.select(i);
  [...$("scan-rows").children].forEach((tr, j) => tr.classList.toggle("selected", j === i));
  const tr = $("scan-rows").children[i];
  if (tr && fromMap) {          // scroll only the table's own box, never the page (a finger may be on the pad)
    const box = $("tab-scans"), head = box.querySelector("thead").offsetHeight;
    if (tr.offsetTop - head < box.scrollTop) box.scrollTop = tr.offsetTop - head;
    else if (tr.offsetTop + tr.offsetHeight > box.scrollTop + box.clientHeight) box.scrollTop = tr.offsetTop + tr.offsetHeight - box.clientHeight;
  }
  renderRoom();
}

function renderRoom() {
  const item = state.scans[state.selected];
  if (!item) {
    ["room-l", "room-w", "room-turn", "room-corr", "room-valid", "room-rpm"].forEach(id => ($(id).textContent = "—"));
    $("room-l-mm").textContent = $("room-w-mm").textContent = $("room-seq").textContent = "";
    $("room-top").textContent = "—";
    return;
  }
  const r = item.row;
  $("room-seq").textContent = `Scan ${fmt(r.seq)}`;
  $("room-l").textContent = metres(r.length);
  $("room-w").textContent = metres(r.width);
  $("room-l-mm").textContent = r.length ? `${fmt(r.length)} mm` : "No wall seen";
  $("room-w-mm").textContent = r.width ? `${fmt(r.width)} mm` : "No wall seen";
  $("room-turn").innerHTML = r.dh === null ? `${signed(r.turn)}° <span class="word">First scan</span>`
    : `${signed(r.turn)}° vs ${signed(r.dh)}° <span class="${Math.abs(r.err) > 10 ? "bad" : "ok"}">${Math.abs(r.err) > 10 ? "Over 10°" : "OK"}</span>`;
  $("room-corr").textContent = fmt(r.corr, 3);
  $("room-valid").textContent = `${fmt(r.valid)} / 360`;
  $("room-rpm").textContent = r.rpm == null ? "—" : `${fmt(r.rpm, 1)} rpm`;
  const last = state.scans[state.scans.length - 1].row;
  $("room-top").textContent = last.length || last.width ? `${metres(last.length)} × ${metres(last.width)}` : "—";
}

// ---------- event log ----------
function addLog(e) {
  const li = document.createElement("li");
  li.innerHTML = `<time>${e.t}</time><span class="lv ${e.level}"></span><span></span>`;
  li.lastChild.textContent = e.text;
  const ul = $("log");
  ul.insertBefore(li, ul.firstChild);
  while (ul.children.length > 300) ul.removeChild(ul.lastChild);
}

// ---------- events from the dashboard program ----------
function connect() {
  const es = new EventSource("/events" + (KEY ? "?key=" + encodeURIComponent(KEY) : ""));
  es.addEventListener("open", () => { if (!state.quitting) { $("banner").hidden = true; document.body.classList.remove("lost"); } });
  es.addEventListener("error", () => {
    document.body.classList.add("lost");           // what is on screen is no longer live: dim it under the banner
    if (state.quitting) { es.close(); return; }
    const b = $("banner");
    b.className = "banner"; b.hidden = false;
    b.textContent = state.local === false
      ? "No contact with the laptop. Check the Wi-Fi, that the dashboard is still running, and that the link has the right key."
      : "Lost contact with the dashboard program. Check that it is still running (python dashboard.py).";
  });
  es.addEventListener("snapshot", ev => {
    const d = JSON.parse(ev.data);
    Object.assign(state.cfg, d.config);
    const sp = $("speed");
    sp.max = state.cfg.max_speed_mm_s;
    if (!sp.dataset.init) {
      sp.value = Math.min(state.cfg.default_speed_mm_s, state.cfg.max_speed_mm_s); sp.dataset.init = "1";
      sp.dispatchEvent(new Event("input"));
    }
    map.setGeometry(state.cfg);
    telHist = (d.tel_history || []).slice();
    state.scans = d.scans;
    map.setScans(d.scans.map(x => x.scan));
    map.setTrail(d.trail);
    map.fit();
    renderScans();
    selectScan(state.scans.length - 1, true);
    $("log").innerHTML = "";
    d.events.forEach(addLog);
    renderStatus(d.status);
  });
  es.addEventListener("status", ev => renderStatus(JSON.parse(ev.data)));
  es.addEventListener("odom", ev => {
    const o = JSON.parse(ev.data);
    map.setRobot(Object.assign(o, { stale: false }), state.status && state.status.mode === "stopped");
  });
  es.addEventListener("scan", ev => {
    const item = JSON.parse(ev.data);
    state.scans.push(item);
    map.addScan(item.scan);
    addRow(item, state.scans.length - 1);
    $("scan-count").textContent = state.scans.length;
    $("table-empty").hidden = $("map-empty").hidden = true;
    selectScan(state.scans.length - 1, true);
    const r = item.row;
    notify("ok", `Scan ${fmt(r.seq)} received`, r.length || r.width
      ? `Room ${metres(r.length)} × ${metres(r.width)}.` : "No room size in this scan.");
  });
  es.addEventListener("telemetry", ev => {
    telHist.push(JSON.parse(ev.data));
    if (telHist.length > 240) telHist.splice(0, telHist.length - 240);
    drawChart();
  });
  es.addEventListener("log", ev => addLog(JSON.parse(ev.data)));
}

// ---------- pack voltage strip chart: the last 60 s, with the low and critical thresholds ----------
const CHART_S = 60;
let telHist = [];                                  // [t (s since the dashboard started), pack_mv, rail5_mv, state]
const chartEl = $("pack-chart");
function drawChart() {
  const r = chartEl.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
  const w = Math.max(1, r.width), h = Math.max(1, r.height);
  if (chartEl.width !== Math.round(w * dpr) || chartEl.height !== Math.round(h * dpr)) {
    chartEl.width = Math.round(w * dpr); chartEl.height = Math.round(h * dpr);
  }
  const ctx = chartEl.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const cs = getComputedStyle(document.documentElement), col = n => cs.getPropertyValue("--" + n).trim();
  ctx.font = `10px ${cs.getPropertyValue("--mono")}`;
  const now = state.status ? state.status.uptime : (telHist.length ? telHist[telHist.length - 1][0] : 0);
  const pts = telHist.filter(p => p[0] >= now - CHART_S - 1);
  if (!pts.length) {
    ctx.fillStyle = col("text-2"); ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.fillText("No data", w / 2, h / 2);
    return;
  }
  const c = state.cfg;
  let lo = Math.min(...pts.map(p => p[1])), hi = Math.max(...pts.map(p => p[1]));
  const span = Math.max(600, hi - lo) * 1.25, mid = (lo + hi) / 2;   // at least 0.75 V tall, so noise does not fill it
  lo = mid - span / 2; hi = mid + span / 2;
  const L = 4, R = 44, T = 6, B = 16;
  const x = t => L + (t - (now - CHART_S)) / CHART_S * (w - L - R);
  const y = mv => T + (hi - mv) / (hi - lo) * (h - T - B);
  ctx.lineWidth = 1;
  ctx.textAlign = "left"; ctx.textBaseline = "middle";
  for (const [mv, name, cv] of [[c.pack_low_mv, "Low", "warn"], [c.pack_critical_mv, "Crit.", "crit"]]) {
    if (mv <= lo || mv >= hi) continue;
    const Y = Math.round(y(mv)) + 0.5;
    ctx.strokeStyle = col(cv); ctx.setLineDash([3, 3]);
    ctx.beginPath(); ctx.moveTo(L, Y); ctx.lineTo(w - R, Y); ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = col(cv); ctx.fillText(name, w - R + 4, Y);
  }
  // the pack voltage; a gap of more than 3 s (no telemetry) breaks the line
  ctx.strokeStyle = col("text"); ctx.lineWidth = 1.5; ctx.lineJoin = "round";
  ctx.beginPath();
  pts.forEach((p, i) => {
    const X = x(Math.max(p[0], now - CHART_S)), Y = y(p[1]);
    if (i && p[0] - pts[i - 1][0] <= 3) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
  });
  ctx.stroke();
  const last = pts[pts.length - 1];
  ctx.fillStyle = col("text");
  ctx.beginPath(); ctx.arc(x(last[0]), y(last[1]), 2.5, 0, 2 * Math.PI); ctx.fill();
  // scale: top and bottom of the range (V), and the time axis
  ctx.fillStyle = col("text-2");
  ctx.textBaseline = "top"; ctx.fillText((hi / 1000).toFixed(2), w - R + 4, T - 4);
  ctx.textBaseline = "bottom"; ctx.fillText((lo / 1000).toFixed(2), w - R + 4, h - B + 4);
  ctx.textAlign = "left"; ctx.fillText(`-${CHART_S} s`, L, h - 2);
  ctx.textAlign = "right"; ctx.fillText("Now", w - R, h - 2);
}
new ResizeObserver(drawChart).observe(chartEl);
// Who is this page? The laptop gets every button; another device (a phone) needs the key and only drives.
(async () => {
  let hello = { authorized: true, local: true, lan_urls: [] };
  try { hello = await (await fetch("/api/hello" + (KEY ? "?key=" + encodeURIComponent(KEY) : ""))).json(); } catch (e) { /* offline */ }
  state.local = hello.local;
  document.body.classList.toggle("remote-client", !hello.local);
  if (!hello.authorized) {
    const b = $("banner");
    b.className = "banner"; b.hidden = false;
    b.textContent = "Wrong or missing key. Open the phone link shown on the laptop (Phone button).";
    return;
  }
  if (hello.local && hello.lan_urls.length) {
    $("btn-phone").hidden = false;
    const ul = $("phone-links");
    hello.lan_urls.forEach(u => { const li = document.createElement("li"); li.textContent = u; ul.appendChild(li); });
    const port = new URL(hello.lan_urls[0]).port;
    $("phone-fw").textContent = `New-NetFirewallRule -DisplayName "Robot dashboard ${port}" -Direction Inbound -Protocol TCP -LocalPort ${port} -Action Allow -Profile Private,Public`;
  }
  connect();
})();
$("btn-phone").addEventListener("click", () => $("phone-dialog").showModal());

// ---------- tabs ----------
document.querySelectorAll(".tab-btn").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll(".tab-btn").forEach(x => {
    const on = x === b;
    x.classList.toggle("active", on);
    x.setAttribute("aria-selected", String(on));
  });
  $("tab-scans").hidden = b.dataset.tab !== "scans";
  $("tab-log").hidden = b.dataset.tab !== "log";
  b.blur();
}));

// ---------- keyboard help ----------
const helpDlg = $("help-dialog");
function toggleHelp() { if (helpDlg.open) helpDlg.close(); else helpDlg.showModal(); }
$("btn-help").addEventListener("click", toggleHelp);
$("help-close").addEventListener("click", () => helpDlg.close());
$("phone-close").addEventListener("click", () => $("phone-dialog").close());

// ---------- map tools ----------
$("m-fit").addEventListener("click", () => map.fit());
$("m-in").addEventListener("click", () => map.zoom(1.4));
$("m-out").addEventListener("click", () => map.zoom(1 / 1.4));
const followBtn = $("m-follow");
followBtn.addEventListener("click", () => {
  map.follow = !map.follow;
  followBtn.setAttribute("aria-pressed", map.follow);
  if (map.follow && map.robot) { map.cx = map.robot.x; map.cy = map.robot.y; map.userMoved = true; map.dirty = true; }
});
map.onFollowChange = on => followBtn.setAttribute("aria-pressed", on);
map.onCursor = (x, y) => { $("cursor").textContent = x === null ? "" : `X ${(x / 1000).toFixed(2)} m, Y ${(y / 1000).toFixed(2)} m`; };
// ---------- map filters (layers) ----------
// The checkboxes are set from the map's layers at start, so a browser that restores old form values on reload
// cannot show a box that disagrees with the map. The choice is remembered per browser (a convenience only).
const LAYER_DEFAULTS = { ...map.layers };
const layerBoxes = [...document.querySelectorAll("[data-layer]")];
const layersBtn = $("layers-btn"), layersMenu = $("layers-menu");
function renderLayers() {
  layerBoxes.forEach(cb => { cb.checked = !!map.layers[cb.dataset.layer]; });
  $("layers-count").textContent = `${layerBoxes.filter(cb => cb.checked).length}/${layerBoxes.length}`;
}
function saveLayers() { try { localStorage.setItem("layers", JSON.stringify(map.layers)); } catch (e) { /* ignore */ } }
try {
  const saved = JSON.parse(localStorage.getItem("layers") || "null");
  if (saved) for (const k of Object.keys(LAYER_DEFAULTS)) if (typeof saved[k] === "boolean") map.setLayer(k, saved[k]);
} catch (e) { /* storage blocked or bad value: defaults */ }
renderLayers();
layerBoxes.forEach(cb => cb.addEventListener("change", () => {
  map.setLayer(cb.dataset.layer, cb.checked);
  renderLayers(); saveLayers();
  cb.blur();                                     // keep the arrow keys for driving
}));
$("layers-reset").addEventListener("click", () => {
  for (const [k, v] of Object.entries(LAYER_DEFAULTS)) map.setLayer(k, v);
  renderLayers(); saveLayers();
});
function setLayersOpen(open) {
  layersMenu.hidden = !open;
  layersBtn.setAttribute("aria-expanded", open);
}
layersBtn.addEventListener("click", () => setLayersOpen(layersMenu.hidden));
document.addEventListener("pointerdown", e => { if (!layersMenu.hidden && !e.target.closest("#layers")) setLayersOpen(false); });
document.addEventListener("keydown", e => { if (e.key === "Escape") setLayersOpen(false); });   // Esc still sends stop too

// ---------- top bar ----------
$("btn-load").addEventListener("click", () => $("file").click());
$("file").addEventListener("change", async e => {
  const f = e.target.files[0];
  if (!f) return;
  const r = await post("/api/load", await f.text(), { "X-Filename": f.name, "Content-Type": "text/plain" });
  if (r.ok) notify(r.bad ? "warn" : "ok", `${r.scans} scan${r.scans === 1 ? "" : "s"} loaded`,
    r.bad ? `${r.bad} unreadable line${r.bad === 1 ? " was" : "s were"} skipped.` : `From ${f.name}.`);
  else notify("error", "Load failed", r.error);
  e.target.value = "";
});
$("btn-clear").addEventListener("click", async () => {
  const r = await post("/api/clear", "");
  if (r.ok) notify("info", "Map cleared"); else notify("error", "Map not cleared", r.error);
});
$("btn-png").addEventListener("click", async () => {
  const n = state.scans.length;
  const caption = `Room-mapping robot · ${n} scan${n === 1 ? "" : "s"} · ${new Date().toLocaleString()}`;
  const r = await post("/api/png", await map.toPNG(caption), { "Content-Type": "image/png" });
  if (r.ok) notify("ok", "Map saved", `group3-power-node/logs/${r.file}`); else notify("error", "Map not saved", r.error);
});

function applyTheme(t) {
  if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  map.refreshColors();
  drawChart();
}
try { applyTheme(localStorage.getItem("theme")); } catch (e) { /* storage blocked: follow the OS */ }
$("btn-theme").addEventListener("click", () => {
  const dark = document.documentElement.dataset.theme
    ? document.documentElement.dataset.theme === "dark"
    : matchMedia("(prefers-color-scheme: dark)").matches;
  const t = dark ? "light" : "dark";
  applyTheme(t);
  try { localStorage.setItem("theme", t); } catch (e) { /* ignore */ }
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { map.refreshColors(); drawChart(); });

const dlg = $("quit-dialog");
$("btn-quit").addEventListener("click", () => dlg.showModal());
$("quit-no").addEventListener("click", () => dlg.close());
$("quit-yes").addEventListener("click", async () => {
  dlg.close();
  state.quitting = true;
  releaseAll();
  await post("/api/quit", "");
  const b = $("banner");
  b.className = "banner info"; b.hidden = false;
  b.textContent = "The dashboard has closed and published offline on robot/remote/status. This tab can be closed.";
});

document.addEventListener("pointerup", e => { if (e.target.closest && e.target.closest("button")) e.target.closest("button").blur(); });
