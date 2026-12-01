"use strict";
// ============================================================ utilitas
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const num = (x, d = 2) => x == null || isNaN(x) ? "—" : Number(x).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const cls = x => x == null ? "" : x > 0 ? "up" : x < 0 ? "dn" : "";
const pct = (x, d = 1) => x == null ? "—" : `<span class="${cls(x)}">${num(x * 100, d)}%</span>`;
const sgn = (x, d = 2, suf = "") => x == null ? "—" : `<span class="${cls(x)}">${x > 0 ? "+" : ""}${num(x, d)}${suf}</span>`;
const dt = t => t ? new Date(t * 1000).toLocaleString("id-ID", {day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit"}) : "—";
const hm = t => t ? new Date(t * 1000).toLocaleTimeString("id-ID", {hour: "2-digit", minute: "2-digit"}) : "—";
const dig = p => p == null ? 2 : p >= 1000 ? 2 : p >= 20 ? 3 : 5;
const px = p => num(p, dig(p));
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function api(path, body) {
  const r = await fetch("/api/" + path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  let j; try { j = await r.json(); } catch (e) { throw new Error("respons tidak valid"); }
  if (!r.ok) throw new Error(j.error || r.statusText);
  $("st-upd").textContent = "update " + new Date().toLocaleTimeString("id-ID");
  return j;
}
const fail = (el, e) => el.innerHTML = `<div class="err" style="padding:6px">GAGAL: ${esc(e.message)}</div>`;
const busy = el => el.innerHTML = '<p class="dim" style="padding:6px">memuat…</p>';

// tabel yang bisa diurutkan: cols = [{h, f(row)->html, v(row)->nilai urut, l}]
function tbl(el, cols, rows, opt = {}) {
  el._t = {cols, rows, opt, k: el._t?.k ?? null, dir: el._t?.dir ?? -1};
  drawTbl(el);
}
function drawTbl(el) {
  const {cols, rows, opt, k, dir} = el._t;
  let rs = rows.map((r, i) => [r, i]);
  if (k != null && cols[k].v) rs.sort((a, b) => { const x = cols[k].v(a[0]), y = cols[k].v(b[0]); return (x == null) - (y == null) || (x < y ? -dir : x > y ? dir : 0); });
  el.innerHTML = `<thead><tr>${cols.map((c, i) => `<th class="${c.l ? "l " : ""}${c.v ? "s" : ""}" data-k="${i}">${esc(c.h)}${k === i ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead><tbody>` +
    (rs.length ? rs.map(([r, i]) => `<tr class="${opt.click ? "click" : ""} ${opt.rowCls ? opt.rowCls(r) : ""}" data-i="${i}">${cols.map(c => `<td class="${c.l ? "l" : ""}">${c.f(r)}</td>`).join("")}</tr>`).join("")
      : `<tr><td class="dim" colspan="${cols.length}">tidak ada data</td></tr>`) + "</tbody>";
  el.querySelectorAll("th.s").forEach(th => th.onclick = () => { const i = +th.dataset.k; el._t.dir = el._t.k === i ? -el._t.dir : -1; el._t.k = i; drawTbl(el); });
  if (opt.click) el.querySelectorAll("tbody tr.click").forEach(tr => tr.onclick = () => opt.click(rows[tr.dataset.i]));
}
function spark(v) {
  if (!v || v.length < 2) return "";
  const mn = Math.min(...v), mx = Math.max(...v), w = 70, h = 16;
  const pts = v.map((y, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - (y - mn) / (mx - mn || 1) * h).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${v.at(-1) >= v[0] ? "#3ddc84" : "#ff4d4d"}" stroke-width="1.2" points="${pts}"/></svg>`;
}
function heat(v, scale = 1) {   // warna latar hijau/merah sebanding nilai
  if (v == null) return "";
  const a = Math.min(Math.abs(v) / scale, 1) * .75 + .08;
  return `background:${v >= 0 ? `rgba(30,170,90,${a})` : `rgba(210,40,40,${a})`}`;
}
function hbar(v, max, label) {
  const w = Math.min(Math.abs(v ?? 0) / (max || 1), 1) * 50;
  return `<div class="hbar"><div class="z"><i style="left:${v >= 0 ? 50 : 50 - w}%;width:${w}%;background:${v >= 0 ? "#3ddc84" : "#ff4d4d"}"></i><i style="left:50%;width:1px;background:#444"></i></div><span style="width:70px;text-align:right">${label}</span></div>`;
}
const kpis = arr => `<div class="kpis">${arr.map(([k, v]) => `<div class="kpi"><span>${k}</span><b>${v ?? "—"}</b></div>`).join("")}</div>`;
const pn = (title, body, extra = "") => `<div class="pn"><div class="ph"><h3>${title}</h3>${extra}</div><div class="pb">${body}</div></div>`;
const LWC = LightweightCharts;
const chartOpts = {layout: {background: {color: "#0a0a0a"}, textColor: "#a0a0a0", fontFamily: "Consolas, monospace", fontSize: 11},
  grid: {vertLines: {color: "#151515"}, horzLines: {color: "#151515"}}, rightPriceScale: {borderColor: "#262626"},
  timeScale: {borderColor: "#262626", timeVisible: true, secondsVisible: false}, crosshair: {mode: 0}, autoSize: true};
function mkChart(el, extra = {}) { el.innerHTML = ""; return LWC.createChart(el, {...chartOpts, ...extra, timeScale: {...chartOpts.timeScale, ...(extra.timeScale || {})}}); }
// menggeser sumbu harga mematikan skala otomatis; pair/TF baru harus menyalakannya lagi, kalau tidak candlenya di luar layar
const autoPrice = c => c.priceScale("right").applyOptions({autoScale: true});
function toast(msg) {
  const d = document.createElement("div"); d.textContent = msg; $("toast").appendChild(d); setTimeout(() => d.remove(), 9000);
}

// ============================================================ halaman & perintah
const PAGES = [
  ["LP", "Launchpad"], ["GP", "Grafik"], ["DEEP", "DeepChart"], ["SCAN", "Scanner"], ["FWD", "Forward test"], ["MOV", "Movers"], ["WEI", "Pasar dunia"], ["TOP", "Berita"],
  ["ECO", "Kalender"], ["ECST", "Makro"], ["EQ", "Saham"], ["BT", "Backtest"], ["OPT", "Ketahanan"], ["SEAS", "Jam & hari"],
  ["RISK", "Risiko"], ["LOT", "Lot"], ["RANK", "Peringkat"], ["MC", "Monte Carlo"], ["PORT", "Portofolio"], ["MULTI", "4 grafik"], ["CS", "Kekuatan FX"],
  ["ALRT", "Alert"], ["ACCT", "Akun MT5"], ["PERF", "Analisis saya"], ["PT", "Paper"], ["JRNL", "Jurnal"], ["HELP", "Bantuan"]];
const HELP = [
  ["XAUUSD", "Buka grafik simbol (sama dengan XAUUSD GP)"], ["XAUUSD GP H4", "Grafik dengan timeframe M5/M15/M30/H1/H4/D1"],
  ["BTCUSD BT", "Backtest simbol"], ["BTCUSD OPT", "Uji ketahanan parameter EMA (heatmap)"], ["XAUUSD SEAS", "Statistik per jam & hari"],
  ["XAUUSD LOT", "Kalkulator lot untuk simbol"], ["XAUUSD ALRT", "Buat alert untuk simbol"], ["XAUUSD PT", "Paper trading simbol"],
  ["LP", "Launchpad: monitor, grafik, indeks, sinyal, berita, kalender"], ["SCAN", "Scanner sinyal semua simbol"], ["FWD", "Forward test EMA smart sejak 29 Nov 2026 (tanpa order)"], ["MOV", "Peta naik/turun semua simbol MT5"],
  ["WEI", "Indeks & aset dunia"], ["TOP [kata]", "Berita, opsional dengan kata kunci — mis. TOP GOLD"], ["ECO", "Kalender ekonomi minggu ini"],
  ["ECST", "Data makro AS (yield, CPI, Fed, M2…)"], ["EQ BBCA.JK", "Fundamental saham (IDX pakai .JK)"], ["RISK", "Volatilitas, VaR, korelasi, portofolio"],
  ["ACCT", "Posisi & riwayat akun MT5 (hanya baca)"], ["PERF", "Analisis trading Anda: di mana untung/rugi (jam, simbol, lama posisi, perilaku)"],
  ["MC", "Monte Carlo: risiko bangkrut & drawdown dari winrate, R, risiko/trade"], ["PORT", "Backtest portofolio multi-simbol"],
  ["DEEP", "DeepChart: footprint jual×beli, delta, CVD, volume profile, time & sales"], ["RANK", "Peringkat semua pair × timeframe × strategi"], ["MULTI", "4 grafik sekaligus"], ["CS", "Kekuatan mata uang"], ["WL ADD XAGUSD / WL DEL XAGUSD", "Tambah / hapus simbol watchlist"], ["JRNL", "Jurnal trading + impor riwayat MT5"], ["HELP", "Halaman ini"],
  ["Ctrl+Z", "Batalkan perubahan gambar terakhir (GP, MULTI, DEEP)"], ["Delete", "Hapus gambar terpilih"], ["Esc", "Kembali ke command line"], ["↑ / ↓", "Riwayat perintah"]];
const loaded = {};
let current = "LP";
function go(code, arg = {}) {
  if (!$(code)) return;
  current = code;
  document.querySelectorAll(".page").forEach(p => p.classList.toggle("on", p.id === code));
  document.querySelectorAll("#fkeys a").forEach(a => a.classList.toggle("on", a.dataset.c === code));
  try { localStorage.setItem("qlt-page", code); } catch (e) {}
  history.replaceState(null, "", "#" + code);
  const L = LOAD[code];
  if (L) L(arg, !loaded[code]);
  LIVE.sync();
  loaded[code] = true;
}
$("fkeys").innerHTML = PAGES.map(([c, l]) => `<a data-c="${c}"><b>${c}</b>${l}</a>`).join("");
document.querySelectorAll("#fkeys a").forEach(a => a.onclick = () => go(a.dataset.c));
$("h-tab").innerHTML = `<tbody>${HELP.map(([a, b]) => `<tr><td>${esc(a)} &lt;GO&gt;</td><td class="l">${esc(b)}</td></tr>`).join("")}</tbody>`;

const TFS = ["M2", "M5", "M15", "M30", "H1", "H4", "D1"];
const cmdHist = []; let cmdPos = 0;
function runCmd(raw) {
  const t = raw.trim().toUpperCase().split(/\s+/).filter(Boolean);
  if (!t.length) return;
  cmdHist.push(raw); cmdPos = cmdHist.length;
  const codes = PAGES.map(p => p[0]);
  if (t[0] === "WL" && t[2]) return wlEdit(t[1] === "DEL" ? "del" : "add", t[2]);
  if (codes.includes(t[0])) {
    if (t[0] === "TOP") { $("n-q").value = t.slice(1).join(" "); return go("TOP", {reload: true}); }
    if (t[0] === "EQ" && t[1]) { $("e-t").value = t[1]; return go("EQ", {reload: true}); }
    if (t[0] === "GP" && t[1]) return go("GP", {sym: t[1], tf: TFS.includes(t[2]) ? t[2] : null});
    return go(t[0], {reload: true});
  }
  const sym = t[0], code = codes.includes(t[1]) ? t[1] : "GP", tf = t.find(x => TFS.includes(x));
  const setv = (id, v) => { if ($(id)) $(id).value = v; };
  if (code === "GP") return go("GP", {sym, tf});
  if (code === "DEEP") { setv("dp-sym", sym); return go("DEEP", {sym}); }
  if (code === "BT") { setv("b-sym", sym); if (tf) setv("b-tf", tf); return go("BT", {run: true}); }
  if (code === "OPT") { setv("o-sym", sym); if (tf) setv("o-tf", tf); return go("OPT", {run: true}); }
  if (code === "SEAS") { setv("z-sym", sym); return go("SEAS", {run: true}); }
  if (code === "LOT") { setv("r-sym", sym); return go("LOT", {sym}); }
  if (code === "ALRT") { setv("al-sym", sym); return go("ALRT"); }
  if (code === "PT") { setv("p-sym", sym); return go("PT"); }
  if (code === "EQ") { setv("e-t", sym); return go("EQ", {reload: true}); }
  go(code, {reload: true});
}
$("cmd").addEventListener("keydown", e => {
  if (e.key === "Enter") { runCmd($("cmd").value); $("cmd").value = ""; }
  else if (e.key === "ArrowUp" && cmdHist.length) { cmdPos = Math.max(0, cmdPos - 1); $("cmd").value = cmdHist[cmdPos]; e.preventDefault(); }
  else if (e.key === "ArrowDown" && cmdHist.length) { cmdPos = Math.min(cmdHist.length, cmdPos + 1); $("cmd").value = cmdHist[cmdPos] || ""; e.preventDefault(); }
});
document.addEventListener("keydown", e => { if (e.key === "Escape") { $("cmd").focus(); $("cmd").select(); } });

// ============================================================ jam & sesi
const SESS = [["SYD", 21, 6], ["TYO", 0, 9], ["LDN", 7, 16], ["NY", 12, 21]];   // perkiraan jam UTC
function clock() {
  const n = new Date(), h = n.getUTCHours() + n.getUTCMinutes() / 60, wd = n.getUTCDay();
  const weekend = wd === 6 || (wd === 0 && h < 21) || (wd === 5 && h >= 21);
  $("sessions").innerHTML = SESS.map(([k, a, b]) => {
    const open = !weekend && (a < b ? h >= a && h < b : h >= a || h < b);
    return `<b class="${open ? "open" : ""}"><i></i>${k}</b>`;
  }).join("");
  $("clk-l").textContent = n.toLocaleString("id-ID", {weekday: "short", day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit"});
  $("clk-u").textContent = "UTC " + n.toISOString().slice(11, 19);
}
setInterval(clock, 1000); clock();

// ============================================================ status, simbol, pita harga
let WATCH = [], WL = [], WEIDATA = [], prevPx = {}, SYMS = null;
// daftar pilihan simbol & saham (sekali saja)
async function loadSymbols() {
  if (SYMS) return;
  try {
    SYMS = await api("symbols");
    const opt = a => a.map(x => `<option value="${esc(x)}">${esc(x)}</option>`).join("");
    $("symlist").innerHTML = SYMS.all.map(x => `<option value="${esc(x)}">`).join("");
    $("g-pick").innerHTML = `<option value="">pilih simbol ▾</option><optgroup label="Market Watch MT5">${opt(SYMS.market_watch)}</optgroup>`;
    const eq = SYMS.equity || {};
    $("e-pick").innerHTML = `<option value="">pilih saham ▾</option>` + Object.entries(eq).map(([g, a]) => `<optgroup label="${esc(g)}">${opt(a)}</optgroup>`).join("");
    $("eqlist").innerHTML = Object.values(eq).flat().map(x => `<option value="${esc(x)}">`).join("");
  } catch (e) { SYMS = null; }
}
// Kotak simbol dengan daftar saran: saat diklik, kosongkan sementara supaya SEMUA saran muncul
// (browser hanya menampilkan saran yang cocok dengan teks di kotak). Bila tidak diisi, nilai lama kembali.
document.addEventListener("focusin", e => {
  const el = e.target;
  if (el.tagName !== "INPUT" || !el.getAttribute("list")) return;
  el.dataset.prev = el.value; el.placeholder = el.value; el.value = "";
});
document.addEventListener("focusout", e => {
  const el = e.target;
  if (el.tagName === "INPUT" && el.getAttribute("list") && !el.value.trim() && el.dataset.prev) el.value = el.dataset.prev;
});
async function status() {
  try {
    const s = await api("status");
    WATCH = s.watchlist;
    $("symlist").innerHTML = WATCH.map(x => `<option value="${esc(x)}">`).join("");
    loadSymbols();
    if (!$("s-syms").value) $("s-syms").value = WATCH.join(",");
    const m = s.mt5;
    $("st-mt5").innerHTML = m.connected ? `MT5 <span class="up">ONLINE</span> ${esc(m.server)} ${m.real ? '<span class="amb">REAL</span>' : "DEMO"}`
      : `MT5 <span class="dn">OFFLINE</span> · data Yahoo`;
  } catch (e) { $("st-mt5").innerHTML = '<span class="dn">server tidak merespons</span>'; }
}
function tape() {
  const items = [...WL.filter(r => !r.error).map(r => [r.symbol, r.last, r.chg_pct]), ...WEIDATA.filter(r => !r.error).map(r => [r.name, r.last, r.chg_pct])];
  if (!items.length) return;
  const html = items.map(([n, p, c]) => `<span data-t="${esc(n)}"><b>${esc(n)}</b><i style="font-style:normal">${px(p)}</i> <span class="${cls(c)}">${c >= 0 ? "▲" : "▼"} ${num(Math.abs(c), 2)}%</span></span>`).join("");
  $("tape").innerHTML = html + html;   // dua kali agar berputar tanpa jeda
}
async function pollWatch() {
  try {
    const w = await api("watchlist");
    if (pointerDown) return;
    WL = w; tape();
    if (current === "LP") drawMonitor();
  } catch (e) {}
}
function drawMonitor() {
  const el = $("lp-wl");
  tbl(el, [
    {h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)}</span>`, v: r => r.symbol},
    {h: "Bid", f: r => r.error ? '<span class="err">—</span>' : `<span class="wh" data-p="${esc(r.symbol)}">${px(r.bid)}</span>`, v: r => r.bid},
    {h: "Ask", f: r => `<span data-a="${esc(r.symbol)}">${px(r.ask)}</span>`},
    {h: "Chg%", f: r => `<span data-g="${esc(r.symbol)}">${sgn(r.chg_pct, 2)}</span>`, v: r => r.chg_pct},
    {h: "Sprd", f: r => `<span class="dim" data-d="${esc(r.symbol)}">${num(r.spread, dig(r.ask))}</span>`},
    {h: "20H", f: r => spark(r.spark)}, {h: "", f: r => `<span class="dim wl-x" data-x="${esc(r.symbol)}" title="hapus dari watchlist">×</span>`}], WL, {click: r => { lpSym = r.symbol; lpChart(); }});
  el.querySelectorAll(".wl-x").forEach(x => x.onclick = e => { e.stopPropagation(); wlEdit("del", x.dataset.x); });
  WL.forEach(r => {
    const old = prevPx[r.symbol], cell = el.querySelector(`[data-p="${CSS.escape(r.symbol)}"]`);
    if (old != null && cell && r.bid !== old) cell.parentElement.classList.add(r.bid > old ? "flash-up" : "flash-dn");
    prevPx[r.symbol] = r.bid;
  });
}

// harga streaming: hanya sel yang berubah
LIVE.onQuote.push((s, q) => {
  const r = WL.find(x => x.symbol === s && !x.error); if (!r) return;
  const prev = r.last / (1 + r.chg_pct / 100), old = r.bid;
  Object.assign(r, {bid: q.bid, ask: q.ask, last: (q.bid + q.ask) / 2, spread: q.ask - q.bid});
  r.chg_pct = (r.last / prev - 1) * 100; prevPx[s] = q.bid;
  const k = CSS.escape(s);
  document.querySelectorAll(`#tape [data-t="${k}"]`).forEach(e => {
    e.children[1].textContent = px(r.last); e.children[2].className = cls(r.chg_pct); e.children[2].textContent = `${r.chg_pct >= 0 ? "▲" : "▼"} ${num(Math.abs(r.chg_pct), 2)}%`;
  });
  if (current !== "LP") return;
  const el = $("lp-wl"), set = (a, h) => { const c = el.querySelector(`[data-${a}="${k}"]`); if (c) c.innerHTML = h; return c; };
  const c = set("p", px(q.bid)); set("a", px(q.ask)); set("g", sgn(r.chg_pct, 2)); set("d", num(r.spread, dig(q.ask)));
  if (c && q.bid !== old) { const td = c.parentElement; td.classList.remove("flash-up", "flash-dn"); void td.offsetWidth; td.classList.add(q.bid > old ? "flash-up" : "flash-dn"); }
});

// ============================================================ LAUNCHPAD
let lpD = null, lpSeq = 0, lpSym = "XAUUSD", lpC, lpS, lpE1, lpE2, lpE3;
async function lpChart() {
  try {
    const my = ++lpSeq, d = await api(`chart?symbol=${encodeURIComponent(lpSym)}&tf=H1&n=300`);
    if (my !== lpSeq) return;
    const lb = LIVE.on() && LIVE.bars[d.symbol + ":H1"]; if (lb) LIVE.merge(d, lb);
    lpD = d; LIVE.sync();
    if (!lpC) {
      lpC = mkChart($("lp-chart"));
      lpS = lpC.addCandlestickSeries({upColor: "#3ddc84", downColor: "#ff4d4d", borderVisible: false, wickUpColor: "#3ddc84", wickDownColor: "#ff4d4d"});
      lpE1 = lpC.addLineSeries({color: "#4fc3f7", lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
      lpE2 = lpC.addLineSeries({color: "#ffa500", lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
      lpE3 = lpC.addLineSeries({color: "#c77dff", lineWidth: 2, priceLineVisible: false, lastValueVisible: false});
    }
    lpS.setData(d.candles.map(c => ({time: c[0], open: c[1], high: c[2], low: c[3], close: c[4]})));
    const ln = a => a.filter(p => p[1] != null).map(p => ({time: p[0], value: p[1]}));
    lpE1.setData(ln(d.ema_fast)); lpE2.setData(ln(d.ema_slow)); lpE3.setData(ln(d.ema_trend));
    lpS.applyOptions({priceFormat: {type: "price", precision: dig(d.candles.at(-1)[4]), minMove: 1 / 10 ** dig(d.candles.at(-1)[4])}});
    if (lpC.sym !== d.symbol) { lpC.sym = d.symbol; autoPrice(lpC); lpC.timeScale().resetTimeScale(); }
    $("lp-ct").textContent = `${lpSym} H1`;
    $("lp-cs").innerHTML = `posisi strategi: ${posTag(d.position)}`;
  } catch (e) { $("lp-cs").innerHTML = `<span class="err">${esc(e.message)}</span>`; }
}
LIVE.page.LP = () => lpD ? [[lpD.symbol, "H1"]] : [];
LIVE.onBar.push((s, tf, b) => {
  if (current !== "LP" || !lpD || lpD.symbol !== s || tf !== "H1") return;
  const last = lpD.candles.at(-1)[0], r = LIVE.merge(lpD, b);
  if (!r) return lpChart();
  LIVE.push(lpD, last, lpS, [[lpE1, lpD.ema_fast], [lpE2, lpD.ema_slow], [lpE3, lpD.ema_trend]]);
});
const posTag = p => p > 0 ? '<span class="tag L">LONG</span>' : p < 0 ? '<span class="tag S">SHORT</span>' : '<span class="tag">FLAT</span>';
function weiTable(el, rows) {
  tbl(el, [{h: "Pasar", f: r => `<span class="amb">${esc(r.name)}</span>`, v: r => r.name}, {h: "Terakhir", f: r => r.error ? "—" : `<span class="wh">${num(r.last, 2)}</span>`},
    {h: "1H%", f: r => sgn(r.chg_pct, 2), v: r => r.chg_pct}, {h: "5H%", f: r => sgn(r.chg5_pct, 2), v: r => r.chg5_pct}], rows);
}
function sigTable(el, rows) {
  tbl(el, [{h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)}</span>`, v: r => r.symbol}, {h: "TF", f: r => esc(r.tf), v: r => r.tf},
    {h: "Harga", f: r => r.error ? `<span class="err">${esc(r.error).slice(0, 30)}</span>` : `<span class="wh">${px(r.close)}</span>`},
    {h: "9>21", f: r => r.error ? "" : r.ema_up ? '<span class="up">▲</span>' : '<span class="dn">▼</span>', v: r => r.ema_up},
    {h: "EMA200", f: r => r.error ? "" : r.above_200 ? '<span class="up">atas</span>' : '<span class="dn">bawah</span>', v: r => r.above_200},
    {h: "Cross", f: r => r.bars_since_cross == null ? "—" : r.bars_since_cross + " bar", v: r => r.bars_since_cross},
    {h: "RSI", f: r => `<span class="${r.rsi > 70 ? "dn" : r.rsi < 30 ? "up" : ""}">${num(r.rsi, 0)}</span>`, v: r => r.rsi},
    {h: "ATR%", f: r => num(r.atr_pct, 2), v: r => r.atr_pct},
    {h: "Posisi", f: r => r.error ? "" : posTag(r.position), v: r => r.position}], rows,
    {click: r => go("GP", {sym: r.symbol, tf: r.tf})});
}
function newsHtml(items) {
  return items.map(i => `<div class="it"><span class="t">${hm(i.time)}</span><span class="src">${esc(i.source)}</span><a href="${esc(i.link)}" target="_blank" rel="noopener noreferrer">${esc(i.title)}</a></div>`).join("") || '<p class="dim">Tidak ada berita.</p>';
}
let CAL = [];
function ecoTable(el, rows) {
  const now = Date.now() / 1000;
  tbl(el, [{h: "Waktu", f: e => `<span class="${e.time < now ? "dim" : "wh"}">${dt(e.time)}</span>`, v: e => e.time}, {h: "Mata uang", f: e => `<span class="amb">${esc(e.country)}</span>`, v: e => e.country},
    {h: "Dampak", f: e => `<span class="imp-${esc(e.impact)}">${e.impact === "High" ? "●●●" : e.impact === "Medium" ? "●●" : e.impact === "Low" ? "●" : esc(e.impact)}</span>`},
    {h: "Peristiwa", l: 1, f: e => esc(e.title)}, {h: "Aktual", f: e => `<span class="wh">${esc(e.actual)}</span>`}, {h: "Perkiraan", f: e => esc(e.forecast)}, {h: "Sebelum", f: e => `<span class="dim">${esc(e.previous)}</span>`}], rows);
}
function nextEvent() {
  const now = Date.now() / 1000, n = CAL.find(e => e.impact === "High" && e.time > now);
  if (!n) return "";
  const s = n.time - now, h = Math.floor(s / 3600), m = Math.floor(s % 3600 / 60);
  return `berikutnya: <span class="amb">${esc(n.country)} ${esc(n.title)}</span> dalam ${h ? h + "j " : ""}${m}m`;
}
async function LP(arg, first) {
  if (first) { lpChart(); }
  drawMonitor();
  api("global").then(g => { WEIDATA = g; weiTable($("lp-wei"), g); tape(); }).catch(e => fail($("lp-wei"), e));
  api("scan?symbols=XAUUSD,BTCUSD,ETHUSD,XAGUSD,EURUSD,US500").then(s => sigTable($("lp-sig"), s.filter(r => r.tf === "H4"))).catch(e => fail($("lp-sig"), e));
  api("news").then(n => $("lp-news").innerHTML = newsHtml(n.slice(0, 40))).catch(e => fail($("lp-news"), e));
  api("calendar").then(c => { CAL = c; ecoTable($("lp-eco"), c.filter(e => e.impact === "High" || e.impact === "Medium")); $("lp-next").innerHTML = nextEvent(); }).catch(e => fail($("lp-eco"), e));
}

// ============================================================ GRAFIK
let G = {};
$("g-tf").innerHTML = TFS.map(t => `<button data-tf="${t}" class="${t === "H1" ? "on" : ""}">${t}</button>`).join("");
let gTF = "H1";
document.querySelectorAll("#g-tf button").forEach(b => b.onclick = () => { gTF = b.dataset.tf; segTF(); gp(true); });
const segTF = () => document.querySelectorAll("#g-tf button").forEach(b => b.classList.toggle("on", b.dataset.tf === gTF));
["g-ema", "g-bb", "g-vwap", "g-sig", "g-low"].forEach(id => $(id).onchange = () => gpDraw());
$("g-sigk").onchange = () => { try { localStorage.setItem("qlt-sig", $("g-sigk").value); } catch (e) {} gp(false, true); };
try { const sv = localStorage.getItem("qlt-sig"); if (sv) $("g-sigk").value = sv; } catch (e) {}
$("g-go").onclick = () => gp(true);
$("g-sym").onkeydown = e => { if (e.key === "Enter" && e.target.value.trim()) { e.target.blur(); gp(true); } };
// memilih dari daftar saran (Chrome/Edge: inputType kosong atau insertReplacementText)
$("g-sym").addEventListener("input", e => { if ((!e.inputType || e.inputType === "insertReplacementText") && e.target.value.trim()) { e.target.blur(); gp(true); } });
$("g-pick").onchange = () => { if ($("g-pick").value) { $("g-sym").value = $("g-pick").value; $("g-pick").value = ""; gp(true); } };
function gpInit() {
  G.c = mkChart($("g-main"));
  G.cs = G.c.addCandlestickSeries({upColor: "#3ddc84", downColor: "#ff4d4d", borderVisible: false, wickUpColor: "#3ddc84", wickDownColor: "#ff4d4d"});
  const L = (color, w = 1, style = 0) => G.c.addLineSeries({color, lineWidth: w, lineStyle: style, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false});
  G.e1 = L("#4fc3f7"); G.e2 = L("#ffa500"); G.e3 = L("#c77dff", 2); G.sma = L("#ffffff", 2, 0);
  G.bu = L("#5c6bc0", 1, 2); G.bm = L("#3949ab", 1, 1); G.bd = L("#5c6bc0", 1, 2); G.vw = L("#ffee58", 1);
  G.v = G.c.addHistogramSeries({priceScaleId: "vol", priceFormat: {type: "volume"}, lastValueVisible: false, priceLineVisible: false});
  G.c.priceScale("vol").applyOptions({scaleMargins: {top: .86, bottom: 0}});
  G.draw = DRAW.lwc(DRAW.pad("GP", $("g-draw")), $("g-main"), G.c, G.cs);
  G.l = mkChart($("g-lowc"), {timeScale: {visible: false}});
  G.l1 = G.l.addLineSeries({color: "#ffa500", lineWidth: 1, priceLineVisible: false});
  G.l2 = G.l.addLineSeries({color: "#4fc3f7", lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
  G.lh = G.l.addHistogramSeries({priceLineVisible: false, lastValueVisible: false});
  G.c.timeScale().subscribeVisibleLogicalRangeChange(r => r && G.l.timeScale().setVisibleLogicalRange(r));
  G.c.priceScale("right").applyOptions({minimumWidth: 80}); G.l.priceScale("right").applyOptions({minimumWidth: 80});
}
const ln = a => (a || []).filter(p => p[1] != null).map(p => ({time: p[0], value: p[1]}));
function gpDraw(keep) {
  const d = G.d; if (!d) return;
  G.draw(d);
  G.cs.setData(d.candles.map(c => ({time: c[0], open: c[1], high: c[2], low: c[3], close: c[4]})));
  G.v.setData(d.candles.map(c => ({time: c[0], value: c[5], color: c[4] >= c[1] ? "#0f3d22" : "#4a1212"})));
  const on = id => $(id).checked;
  G.e1.setData(on("g-ema") ? ln(d.ema_fast) : []); G.e2.setData(on("g-ema") ? ln(d.ema_slow) : []); G.e3.setData(on("g-ema") ? ln(d.ema_trend) : []);
  G.bu.setData(on("g-bb") ? ln(d.bb_up) : []); G.bm.setData(on("g-bb") ? ln(d.bb_mid) : []); G.bd.setData(on("g-bb") ? ln(d.bb_dn) : []);
  G.vw.setData(on("g-vwap") && !["D1"].includes(d.tf) ? ln(d.vwap) : []);
  G.sma.setData(d.signal === "sma_trend" ? ln(d.sma) : []);
  G.cs.setMarkers(on("g-sig") ? d.markers.map(m => m.pos > 0 ? {time: m.time, position: "belowBar", color: "#3ddc84", shape: "arrowUp", text: "L"}
    : m.pos < 0 ? {time: m.time, position: "aboveBar", color: "#ff4d4d", shape: "arrowDown", text: "S"}
    : {time: m.time, position: m.prev > 0 ? "aboveBar" : "belowBar", color: "#8a8a8a", shape: "circle", text: "x"}) : []);
  const p = dig(d.candles.at(-1)[4]);
  G.cs.applyOptions({priceFormat: {type: "price", precision: p, minMove: 1 / 10 ** p}});
  const low = $("g-low").value;
  G.l1.setData([]); G.l2.setData([]); G.lh.setData([]);
  (G.rl || []).forEach(x => G.l1.removePriceLine(x)); G.rl = [];
  if (low === "RSI") { G.l1.setData(ln(d.rsi)); G.rl = [30, 70].map(v => G.l1.createPriceLine({price: v, color: "#444", lineStyle: 2, axisLabelVisible: false})); }
  if (low === "MACD") { G.l1.setData(ln(d.macd)); G.l2.setData(ln(d.macd_sig)); G.lh.setData(ln(d.macd_hist).map(x => ({...x, color: x.value >= 0 ? "#0f5a2a" : "#6a1414"}))); }
  if (low === "ATR") G.l1.setData(ln(d.atr));
  const key = d.symbol + d.tf;
  if (!keep || G.key !== key) {                      // pair/TF berganti: tampilan lama tidak berlaku lagi
    G.key = key; autoPrice(G.c); autoPrice(G.l);
    G.c.timeScale().setVisibleLogicalRange({from: d.candles.length - 220, to: d.candles.length + 6});
  }
}
let gSeq = 0, gManual = 0;
async function gp(reset, keep, auto) {               // auto = penyegaran berkala: pakai permintaan terakhir, bukan isi kotak
  if (!G.c) gpInit();
  if (auto && (!G.req || gManual)) return;           // jangan menyalip permintaan pengguna
  const my = ++gSeq;
  if (!auto) gManual = my;
  const sym = auto ? G.req.sym : ($("g-sym").value.trim() || $("g-sym").dataset.prev || "XAUUSD").toUpperCase();   // kotak bisa kosong sementara saat diketik
  try {
    const req = auto ? G.req : {sym, tf: gTF, p: [$("g-f").value, $("g-s").value, $("g-t").value], sig: $("g-sigk").value};
    const d = await api(`chart?symbol=${encodeURIComponent(sym)}&tf=${req.tf}&n=1200&fast=${req.p[0]}&slow=${req.p[1]}&trend=${req.p[2]}&sig=${req.sig}`);
    if (my !== gSeq) return;                         // sudah ada permintaan yang lebih baru
    const lb = LIVE.on() && LIVE.bars[`${d.symbol}:${d.tf}`]; if (lb) LIVE.merge(d, lb, req.p.map(Number));   // stream lebih baru
    G.req = req; G.d = d; gpDraw(keep && !reset);
    if (!auto) G.mErr = false;
    if (!G.mErr) $("g-src").textContent = `${d.source} · UTC`;
    LIVE.sync();
    if (!auto || Date.now() - (G.side || 0) > 15000) { G.side = Date.now(); gpSide(sym, d); }
  } catch (e) {
    if (my !== gSeq) return;
    if (!auto) G.mErr = true;
    $("g-src").innerHTML = `<span class="err">GAGAL memuat ${esc(sym)} ${esc(gTF)}: ${esc(e.message)}</span>`;
    if (!auto) toast(`Grafik ${sym} ${gTF}: ${e.message}`);
  } finally { if (gManual === my) gManual = 0; }
}
function gpQuote(sym, d) {
  const last = d.candles.at(-1), r = WL.find(r => r.symbol === sym), lq = LIVE.on() && LIVE.quotes[sym];
  const w = lq ? {...r, bid: lq.bid, ask: lq.ask, spread: lq.ask - lq.bid} : r;
  $("g-quote").innerHTML = `<tbody>
    <tr><td class="amb">Bid / Ask</td><td class="wh">${w ? px(w.bid) + " / " + px(w.ask) : px(last[4])}</td></tr>
    <tr><td class="amb">Spread</td><td>${w ? num(w.spread, dig(w.ask)) : "—"}</td></tr>
    <tr><td class="amb">Hari ini</td><td>${w && w.chg_pct != null ? sgn(w.chg_pct, 2, "%") : "—"}</td></tr>
    <tr><td class="amb">Bar O/H/L/C</td><td>${px(last[1])} ${px(last[2])}<br>${px(last[3])} ${px(last[4])}</td></tr></tbody>`;
  return w;
}
LIVE.page.GP = () => G.d ? [[G.d.symbol, G.d.tf]] : [];
LIVE.onBar.push((s, tf, b) => {
  const d = G.d;
  if (current !== "GP" || !d || d.symbol !== s || d.tf !== tf || !d.source.startsWith("MT5")) return;
  const last = d.candles.at(-1)[0], r = LIVE.merge(d, b, G.req.p.map(Number));
  if (!r) return gp(false, true, true);              // ada candle terlewat: muat ulang
  const ema = $("g-ema").checked;
  LIVE.push(d, last, G.cs, ema ? [[G.e1, d.ema_fast], [G.e2, d.ema_slow], [G.e3, d.ema_trend]] : []);
  d.candles.forEach(c => { if (c[0] >= last) G.v.update({time: c[0], value: c[5], color: c[4] >= c[1] ? "#0f3d22" : "#4a1212"}); });
  gpQuote(s, d);
  if (r.added) { G.draw(d); gp(false, true, true); }  // candle baru: indikator & tanda langsung dihitung ulang
});
every("GP", () => LIVE.on() && G.d && G.d.source.startsWith("MT5") ? 2000 : 15000, () => gp(false, true, true));
async function gpSide(sym, d) {
  const c = d.candles, last = c.at(-1), atr = d.atr.at(-1)?.[1], rsi = d.rsi.at(-1)?.[1];
  const w = gpQuote(sym, d);
  $("g-qh").textContent = sym;
  const lastSig = d.markers.at(-1);
  $("g-strat").innerHTML = `<tbody><tr><td class="amb">Sinyal</td><td class="wh">${esc(d.signal_name)}</td></tr>
    <tr><td class="amb">Posisi sekarang</td><td>${posTag(d.position)}</td></tr>
    <tr><td class="amb">Sinyal terakhir</td><td>${lastSig ? dt(lastSig.time) : "—"}</td></tr>
    <tr><td class="amb">RSI 14</td><td>${num(rsi, 1)}</td></tr><tr><td class="amb">ATR 14</td><td>${num(atr, dig(last[4]))}</td></tr>
    <tr><td class="amb">SL 2×ATR</td><td>${num(atr * 2, dig(last[4]))}</td></tr>
    <tr><td colspan="2"><button id="g-tolot">Hitung lot</button> <button id="g-tobt">Backtest</button> <button id="g-toal">Alert</button></td></tr></tbody>`;
  $("g-tolot").onclick = () => { $("r-sym").value = sym; $("r-entry").value = w ? w.ask : last[4]; $("r-sl").value = ((w ? w.ask : last[4]) - 2 * atr).toFixed(dig(last[4])); go("LOT"); };
  $("g-tobt").onclick = () => {
    $("b-sym").value = sym; $("b-tf").value = ["H1", "H4", "D1", "M15"].includes(gTF) ? gTF : "H4";
    const goBT = () => { loaded.BT = true; $("b-strat").value = d.signal === "none" ? "ema_cross" : d.signal; btParams(); go("BT", {run: true}); };
    if (!$("b-strat").options.length) btInit().then(goBT); else goBT();
  };
  $("g-toal").onclick = () => { $("al-sym").value = sym; go("ALRT"); };
  api("spec?symbol=" + encodeURIComponent(sym)).then(s => $("g-spec").innerHTML = `<tbody>
    <tr><td class="amb">Sumber</td><td>${esc(s.source)}</td></tr><tr><td class="amb">Kontrak</td><td>${num(s.contract, 0)}</td></tr>
    <tr><td class="amb">Lot min / step</td><td>${s.min_lot} / ${s.lot_step}</td></tr><tr><td class="amb">Nilai tick</td><td>${num(s.tick_value, 4)} per ${s.tick_size}</td></tr>
    <tr><td class="amb">Swap long / short</td><td>${sgn(s.swap_long)} / ${sgn(s.swap_short)}</td></tr><tr><td class="amb">Mode swap</td><td>${s.swap_mode === 1 ? "poin" : esc(s.swap_mode)}</td></tr></tbody>`).catch(() => {});
}
function GP(arg, first) {
  if (arg.sym) $("g-sym").value = arg.sym;
  if (arg.tf) { gTF = arg.tf; segTF(); }
  gp(true);
}

// ============================================================ SCAN / MOV / WEI
let SCANROWS = [], sTfs = ["H1", "H4", "D1"];
$("s-tfs").innerHTML = TFS.map(t => `<button data-tf="${t}" class="${sTfs.includes(t) ? "on" : ""}">${t}</button>`).join("");
document.querySelectorAll("#s-tfs button").forEach(b => b.onclick = () => {
  const t = b.dataset.tf;
  sTfs = sTfs.includes(t) ? sTfs.filter(x => x !== t) : [...sTfs, t].slice(-4);
  if (!sTfs.length) sTfs = [t];
  document.querySelectorAll("#s-tfs button").forEach(x => x.classList.toggle("on", sTfs.includes(x.dataset.tf)));
});
$("s-mw").onclick = async () => { await loadSymbols(); if (SYMS) $("s-syms").value = SYMS.market_watch.join(","); };
let scanReq = "", scanSeq = 0;
async function SCAN(quiet) {
  quiet = quiet === true;
  if (quiet && (!scanReq || SCANROWS.length > 60)) return;   // daftar besar: hanya lewat tombol
  if (!quiet) { busy($("s-tab")); scanReq = `scan?symbols=${encodeURIComponent($("s-syms").value)}&tfs=${sTfs.join(",")}`; }
  const my = ++scanSeq;
  try {
    const rows = await api(scanReq);
    if (my !== scanSeq || (quiet && pointerDown)) return;
    SCANROWS = rows; scanDraw();
  } catch (e) { if (!quiet) fail($("s-tab"), e); }
}
function scanDraw() {
  const k = $("s-flt").value;
  const keep = r => !r.error && r.streak != null && (!k || (k === "1" && r.streak === 1) || (k === "2" && r.streak === 2) ||
    (k === "12" && (r.streak === 1 || r.streak === 2)) || (k === "3" && r.streak >= 3) || (k === "ready" && r.next_streak >= (r.set_fails || 2)) ||
    (k === "entry" && r.ready_entry) || (k === "raw" && r.ready_raw) || (k === "pos" && r.smart_pos !== 0));
  const ck = (ok, txt) => `<span class="${ok ? "up" : "dn"}">${ok ? "✔" : "✘"} ${txt}</span>`;
  let rows = SCANROWS.filter(r => keep(r) || (!k && r.error)), none = false;
  // tidak ada yang lolos tapi yang dipindai sedikit (mis. XAUUSD H1): tetap tampilkan statusnya
  if (!rows.length && k && SCANROWS.length && SCANROWS.length <= 8) { rows = SCANROWS; none = true; }
  const dots = a => (a || []).map(ok => `<span class="${ok ? "up" : "dn"}">${ok ? "●" : "✕"}</span>`).join("");
  tbl($("s-tab"), [{h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)}</span>`, v: r => r.symbol}, {h: "TF", f: r => esc(r.tf), v: r => r.tf},
    {h: "Harga", f: r => r.error ? `<span class="err">${esc(r.error).slice(0, 30)}</span>` : `<span class="wh">${px(r.close)}</span>`},
    {h: "Gagal beruntun", f: r => r.streak == null ? "—" : `<b class="${r.streak >= 2 ? "amb" : r.streak === 1 ? "wh" : "dim"}">${r.streak}x</b>`, v: r => r.streak},
    {h: "5 sinyal terakhir", f: r => dots(r.last5)},
    {h: "Cross aktif", f: r => r.live_side == null ? "—" : `${r.live_side > 0 ? '<span class="up">▲ naik</span>' : '<span class="dn">▼ turun</span>'} ${r.live_bars} bar lalu`, v: r => r.live_bars},
    {h: "Hasil berjalan", f: r => r.live_atr == null ? "—" : sgn(r.live_atr, 2, " ATR"), v: r => r.live_atr},
    {h: "Jika cross berikutnya", f: r => r.next_streak == null ? "—" : r.next_streak >= 2 ? `<span class="tag L">SIAP · ${r.next_streak}x gagal</span>` : `${r.next_streak}x gagal`, v: r => r.next_streak},
    {h: "Entry berikutnya", f: r => r.next_side == null ? "—" :
      `${r.ready_entry ? '<span class="tag L">SIAP ENTRY</span> ' : ""}${r.next_side > 0 ? '<span class="up">BUY</span>' : '<span class="dn">SELL</span>'} saat cross ${r.next_side > 0 ? "naik" : "turun"}<br>` +
      `${ck(r.chk_fail, r.set_fails + "x gagal")} ${ck(r.chk_trend, "EMA200")} ${r.chk_dist == null ? '<span class="dim">tanpa filter jarak</span>' : ck(r.chk_dist, "&lt;" + r.set_max_atr + " ATR")}` +
      (!r.validated && r.ready_raw ? '<br><span class="dim">syarat terpenuhi, tapi pair/TF ini bukan kandidat riset</span>' : ""),
      v: r => (r.ready_entry ? 10 : 0) + r.chk_fail + r.chk_trend + (r.chk_dist !== false)},
    {h: "Setelan", f: r => r.error ? "" : r.validated ? `<span class="tag L">KANDIDAT</span> <span class="dim">${esc(r.set_note)}</span>` : `<span class="dim">${esc(r.set_note)}</span>`, v: r => r.validated},
    {h: "EMA200", f: r => r.error ? "" : r.above_200 ? '<span class="up">atas</span>' : '<span class="dn">bawah</span>', v: r => r.above_200},
    {h: "Jarak EMA21", f: r => r.dist_atr == null ? "—" : `<span class="${r.dist_atr < 1 ? "up" : "dn"}">${num(r.dist_atr, 2)} ATR</span>`, v: r => r.dist_atr},
    {h: "Posisi EMA smart", f: r => r.error ? "" : posTag(r.smart_pos), v: r => r.smart_pos},
    {h: "Posisi EMA cross", f: r => r.error ? "" : posTag(r.position), v: r => r.position}], rows,
    {click: r => { $("g-sigk").value = "ema_smart"; go("GP", {sym: r.symbol, tf: r.tf}); }});
  $("s-cnt").innerHTML = none ? '<span class="amb">belum ada yang lolos filter — status sekarang ditampilkan di bawah</span>'
    : `${rows.length} dari ${SCANROWS.length} baris`;
}
$("s-go").onclick = SCAN; $("s-flt").onchange = scanDraw;
$("s-xau").onclick = () => {
  $("s-syms").value = "XAUUSD"; sTfs = ["H1"];
  document.querySelectorAll("#s-tfs button").forEach(x => x.classList.toggle("on", x.dataset.tf === "H1"));
  $("s-flt").value = "entry"; SCAN();
};
$("s-ok").onclick = () => {
  $("s-syms").value = "XAUUSD,ETHUSD"; sTfs = ["H1"];
  document.querySelectorAll("#s-tfs button").forEach(x => x.classList.toggle("on", x.dataset.tf === "H1"));
  $("s-flt").value = "entry"; SCAN();
};
$("s-all").onclick = async () => {
  await loadSymbols();
  if (SYMS) $("s-syms").value = SYMS.market_watch.join(",");
  $("s-flt").value = "entry"; SCAN();
};
async function MOV(quiet) {
  if (quiet !== true) busy($("m-tiles"));
  try {
    const m = await api("movers");
    const s = [...m].sort((a, b) => b.chg_pct - a.chg_pct);
    $("m-tiles").innerHTML = s.map(r => `<div class="tile" style="${heat(r.chg_pct, 3)}" data-s="${esc(r.symbol)}"><b>${esc(r.symbol)}</b>${r.chg_pct >= 0 ? "+" : ""}${num(r.chg_pct, 2)}%</div>`).join("");
    $("m-tiles").querySelectorAll(".tile").forEach(t => t.onclick = () => go("GP", {sym: t.dataset.s}));
    tbl($("m-tab"), [{h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)}</span>`, v: r => r.symbol}, {h: "Terakhir", f: r => `<span class="wh">${px(r.last)}</span>`},
      {h: "1 hari %", f: r => sgn(r.chg_pct, 2), v: r => r.chg_pct}, {h: "5 hari %", f: r => sgn(r.chg5_pct, 2), v: r => r.chg5_pct},
      {h: "Range hari ini %", f: r => num(r.range_pct, 2), v: r => r.range_pct}, {h: "Volatilitas 20H %", f: r => num(r.vol20, 2), v: r => r.vol20}], s, {click: r => go("GP", {sym: r.symbol})});
  } catch (e) { fail($("m-tiles"), e); }
}
async function WEI(quiet) { if (quiet !== true) busy($("w-tab")); try { WEIDATA = await api("global"); weiTable($("w-tab"), WEIDATA); tape(); } catch (e) { fail($("w-tab"), e); } }

// ============================================================ BERITA / ECO / MAKRO / EQ
let NEWS = [], nSrc = "";
async function TOP() {
  busy($("n-out"));
  try {
    NEWS = await api("news?q=" + encodeURIComponent($("n-q").value));
    const srcs = [...new Set(NEWS.map(n => n.source))];
    $("n-src").innerHTML = ["", ...srcs].map(s => `<button data-s="${esc(s)}" class="${s === nSrc ? "on" : ""}">${esc(s || "Semua")}</button>`).join("");
    $("n-src").querySelectorAll("button").forEach(b => b.onclick = () => { nSrc = b.dataset.s; TOPdraw(); $("n-src").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); });
    TOPdraw();
  } catch (e) { fail($("n-out"), e); }
}
const TOPdraw = () => $("n-out").innerHTML = newsHtml(NEWS.filter(n => !nSrc || n.source === nSrc));
$("n-go").onclick = TOP; $("n-q").onkeydown = e => e.key === "Enter" && TOP();
async function ECO() { try { CAL = await api("calendar"); ECOdraw(); } catch (e) { fail($("k-tab"), e); } }
const ECOdraw = () => ecoTable($("k-tab"), CAL.filter(e => (!$("k-imp").value || e.impact === $("k-imp").value) && (!$("k-cty").value || e.country === $("k-cty").value)));
$("k-imp").onchange = ECOdraw; $("k-cty").onchange = ECOdraw;
let xC, xS;
async function ECST() {
  try {
    const rows = await api("macro_summary");
    tbl($("x-tab"), [{h: "Indikator", l: 1, f: r => `<span class="amb">${esc(r.name)}</span>`}, {h: "Terakhir", f: r => r.error ? "—" : `<span class="wh">${num(r.last, 2)}</span>`},
      {h: "Sebelum", f: r => num(r.prev, 2)}, {h: "1 thn lalu", f: r => num(r.year_ago, 2)},
      {h: "Δ 1 thn", f: r => r.year_ago == null ? "—" : sgn(r.last - r.year_ago, 2)}, {h: "Tanggal", f: r => r.date ? `<span class="dim">${new Date(r.date * 1000).toISOString().slice(0, 10)}</span>` : ""}],
      rows, {click: r => macroChart(r.id)});
    macroChart("DFII10");
  } catch (e) { fail($("x-tab"), e); }
}
async function macroChart(id) {
  const d = await api("macro?id=" + id);
  $("x-title").textContent = d.name;
  if (!xC) { xC = mkChart($("x-chart"), {timeScale: {timeVisible: false}}); xS = xC.addAreaSeries({lineColor: "#ffa500", topColor: "rgba(255,165,0,.25)", bottomColor: "rgba(255,165,0,0)", lineWidth: 2}); }
  xS.setData(d.points.map(p => ({time: p[0], value: p[1]}))); xC.timeScale().fitContent();
}
const LBL = {longName: "Nama", sector: "Sektor", industry: "Industri", country: "Negara", currency: "Mata uang", marketCap: "Kapitalisasi", currentPrice: "Harga",
  trailingPE: "P/E", forwardPE: "P/E forward", priceToBook: "P/B", pegRatio: "PEG", dividendYield: "Dividend yield", returnOnEquity: "ROE", returnOnAssets: "ROA",
  profitMargins: "Margin laba", operatingMargins: "Margin operasi", revenueGrowth: "Tumbuh pendapatan", earningsGrowth: "Tumbuh laba", debtToEquity: "Utang/ekuitas",
  currentRatio: "Current ratio", freeCashflow: "Free cash flow", totalRevenue: "Pendapatan", netIncomeToCommon: "Laba bersih", beta: "Beta",
  fiftyTwoWeekHigh: "Tertinggi 52 mg", fiftyTwoWeekLow: "Terendah 52 mg", targetMeanPrice: "Target analis", recommendationKey: "Rekomendasi", numberOfAnalystOpinions: "Jumlah analis"};
const RATIO = ["returnOnEquity", "returnOnAssets", "profitMargins", "operatingMargins", "revenueGrowth", "earningsGrowth"];
const big = x => Math.abs(x) >= 1e12 ? num(x / 1e12) + " T" : Math.abs(x) >= 1e9 ? num(x / 1e9) + " M" : Math.abs(x) >= 1e6 ? num(x / 1e6) + " jt" : num(x);
async function EQ(arg, first) {
  if (!first && !arg.reload) return;
  busy($("e-out"));
  try {
    const r = await api("equity?ticker=" + encodeURIComponent($("e-t").value.trim()));
    const fmt = (k, v) => typeof v === "string" ? esc(v) : RATIO.includes(k) ? pct(v) : k === "dividendYield" ? num(v, 2) + "%" : Math.abs(v) >= 1e6 ? big(v) : num(v);
    const fin = Object.entries(r.financials), i = r.info, p = r.prices;
    const r1 = p.length > 250 ? p.at(-1)[1] / p.at(-251)[1] - 1 : null;
    $("e-out").innerHTML = kpis([["Harga", num(i.currentPrice)], ["Return 1 thn", pct(r1)], ["P/E", num(i.trailingPE)], ["P/B", num(i.priceToBook)], ["ROE", pct(i.returnOnEquity)],
      ["Div. yield", i.dividendYield != null ? num(i.dividendYield, 2) + "%" : "—"], ["Kapitalisasi", i.marketCap ? big(i.marketCap) : "—"], ["Rekomendasi", esc(i.recommendationKey || "—")]]) +
      `<div class="grid g23"><div class="pn"><div class="ph"><h3>${esc(i.longName || r.ticker)}</h3><span class="code">DES</span></div><div class="pb flush"><table><tbody>
      ${Object.entries(LBL).filter(([k]) => i[k] != null).map(([k, l]) => `<tr><td class="amb">${l}</td><td class="wh">${fmt(k, i[k])}</td></tr>`).join("")}</tbody></table></div></div>
      <div><div class="pn"><div class="ph"><h3>Harga 2 tahun</h3><span class="code">GP</span></div><div class="pb flush"><div id="e-chart" class="chart mid"></div></div></div>
      ${fin.length ? `<div class="pn"><div class="ph"><h3>Laba rugi tahunan</h3><span class="code">FA</span></div><div class="pb flush"><table><tr><th></th>${Object.keys(fin[0][1]).map(y => `<th>${esc(y.slice(0, 4))}</th>`).join("")}</tr>
        ${fin.map(([k, v]) => `<tr><td class="amb">${esc(k)}</td>${Object.values(v).map(x => `<td>${x == null ? "—" : Math.abs(x) >= 1e6 ? big(x) : num(x)}</td>`).join("")}</tr>`).join("")}</table></div></div>` : ""}</div></div>
      ${i.longBusinessSummary ? pn("Profil", `<p style="margin:0;line-height:1.5">${esc(i.longBusinessSummary)}</p>`) : ""}`;
    const c = mkChart($("e-chart"), {timeScale: {timeVisible: false}});
    c.addAreaSeries({lineColor: "#ffa500", topColor: "rgba(255,165,0,.25)", bottomColor: "rgba(255,165,0,0)", lineWidth: 2}).setData(p.map(x => ({time: x[0], value: x[1]})));
    c.timeScale().fitContent();
  } catch (e) { fail($("e-out"), e); }
}
$("e-go").onclick = () => EQ({reload: true});
$("e-t").onkeydown = e => { if (e.key === "Enter" && e.target.value.trim()) { e.target.blur(); EQ({reload: true}); } };
$("e-t").addEventListener("input", e => { if ((!e.inputType || e.inputType === "insertReplacementText") && e.target.value.trim()) { e.target.blur(); EQ({reload: true}); } });
$("e-pick").onchange = () => { if ($("e-pick").value) { $("e-t").value = $("e-pick").value; $("e-pick").value = ""; EQ({reload: true}); } };

// ============================================================ BACKTEST
const PARAMS = {ema_cross: {fast: 9, slow: 21, trend: 200, long_only: false}, ema_smart: {fast: 9, slow: 21, trend: 200, max_atr: 1, fails: 2, adx_min: 0}, sma_trend: {n: 200}, donchian: {n: 20, long_only: true},
  momentum: {n: 30}, rsi_revert: {n: 14, lo: 30}, hold: {}};
async function btInit() {
  const s = await api("strategies");
  $("b-strat").innerHTML = Object.entries(s).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  $("b-strat").onchange = btParams; btParams();
}
function btParams() {
  $("b-params").innerHTML = Object.entries(PARAMS[$("b-strat").value]).map(([k, v]) => typeof v === "boolean"
    ? `<label><input type="checkbox" data-p="${k}" ${v ? "checked" : ""}>${k === "long_only" ? "long saja" : k}</label>`
    : `<label>${k} <input type="number" data-p="${k}" value="${v}" style="width:52px"></label>`).join(" ");
}
const MON = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"];
async function runBt() {
  const params = {};
  document.querySelectorAll("#b-params [data-p]").forEach(i => params[i.dataset.p] = i.type === "checkbox" ? i.checked : Number(i.value));
  busy($("b-out"));
  try {
    const r = await api("backtest", {symbol: $("b-sym").value.trim().toUpperCase(), tf: $("b-tf").value, strategy: $("b-strat").value, params,
      bars: Number($("b-bars").value), cost_pct: $("b-cost").value, slip_pct: $("b-slip").value, use_swap: $("b-swap").checked, start: $("b-start").value,
      size: Number($("b-size").value) || 1});
    const a = r.all, A = r.first_half, B = r.second_half;
    const good = a.t >= 2 && A.sharpe > 0 && B.sharpe > 0;
    const row = (n, s) => `<tr><td class="amb">${n}</td><td>${s.trades ?? "—"}</td><td>${pct(s.total)}</td><td>${pct(s.cagr)}</td><td>${num(s.sharpe)}</td><td>${pct(s.maxdd)}</td><td>${num(s.t)}</td><td>${s.winrate == null ? "—" : num(s.winrate * 100, 1) + "%"}</td><td>${num(s.pf)}</td></tr>`;
    const years = [...new Set(r.monthly.map(m => m[0]))];
    const mtab = `<table><tr><th>Tahun</th>${MON.map(m => `<th>${m}</th>`).join("")}<th>Total</th></tr>${years.map(y => `<tr><td class="amb">${y}</td>${MON.map((_, i) => {
      const m = r.monthly.find(x => x[0] === y && x[1] === i + 1); return m ? `<td style="${heat(m[2], .1)}">${num(m[2] * 100, 1)}</td>` : "<td></td>"; }).join("")}<td style="${heat(r.yearly[y], .5)}"><b>${num(r.yearly[y] * 100, 1)}</b></td></tr>`).join("")}</table>`;
    const hist = r.hist ? (() => { const mx = Math.max(...r.hist.counts); return `<svg viewBox="0 0 240 80" style="width:100%;height:150px">${r.hist.counts.map((c, i) => {
      const x0 = r.hist.edges[i], h = c / mx * 70; return `<rect x="${i * 10}" y="${75 - h}" width="9" height="${h}" fill="${x0 >= 0 ? "#3ddc84" : "#ff4d4d"}"><title>${num(x0, 1)}% … ${num(r.hist.edges[i + 1], 1)}%: ${c} trade</title></rect>`; }).join("")}</svg>
      <div class="dim" style="display:flex;justify-content:space-between"><span>${num(r.hist.edges[0], 1)}%</span><span>return per trade</span><span>${num(r.hist.edges.at(-1), 1)}%</span></div>`; })() : "";
    $("b-out").innerHTML = kpis([["Total return", pct(a.total)], ["CAGR", pct(a.cagr)], ["Sharpe", num(a.sharpe)], ["Max DD", pct(a.maxdd)], ["t-stat", num(a.t)],
      ["Trade", a.trades], ["Winrate", a.winrate == null ? "—" : num(a.winrate * 100, 1) + "%"], ["Profit factor", num(a.pf)], ["Rata-rata/trade", pct(a.avg_trade, 2)], ["Exposure", num(r.exposure * 100, 0) + "%"]]) +
      `<div class="pn"><div class="ph"><h3>Risiko per trade</h3><span class="sub">ukuran posisi ${num(r.size, 2)}× modal · % dari modal</span></div><div class="pb flush">` +
      kpis([["Rugi biasa (median)", pct(a.med_loss, 2)], ["Rugi terbesar 1 trade", pct(a.worst_trade, 1)], ["Rata-rata menang", pct(a.avg_win, 1)], ["Menang terbesar", pct(a.best_trade, 1)],
        ["Rugi beruntun terpanjang", a.loss_streak ?? "—"], ["Setara risiko/trade*", pct(a.med_loss == null ? null : -a.med_loss, 2)]]) +
      `<p class="dim" style="padding:0 8px 6px">*Strategi ini tidak memakai stop loss tetap; "rugi biasa" adalah rugi median per trade. Ubah <b>ukuran × modal</b> untuk menyesuaikan — semua angka berubah sebanding.</p></div></div>` +
      `<div class="note ${good ? "good" : "bad"}">${good ? `t-stat ${num(a.t)} dan kedua paruh data positif — <b>ada bukti awal</b>. Cek OPT (ketahanan parameter) lalu uji di akun demo.`
        : `t-stat ${num(a.t)}${B.sharpe <= 0 ? ", paruh 2 (out-of-sample) tidak positif" : ""} — <b>belum ada bukti edge</b>; hasil bisa kebetulan.`}</div>
      <p class="dim">${esc(r.strategy)} · ${esc(r.symbol)} ${esc(r.tf)} · ${esc(r.from.slice(0, 10))} → ${esc(r.to.slice(0, 10))} · ${esc(r.source)} · biaya: ${esc(r.cost)} · swap ${r.swap ? "dihitung" : "tidak"} · ukuran posisi ${num(r.size, 2)}× modal</p>
      <div class="grid g32"><div class="pn"><div class="ph"><h3>Kurva ekuitas</h3><span class="sub"><span class="amb">━</span> strategi <span class="dim">━</span> beli &amp; tahan · log</span></div><div class="pb flush"><div id="b-eq" class="chart mid"></div><div id="b-dd" class="chart sm" style="height:110px"></div></div></div>
      <div><div class="pn"><div class="ph"><h3>Paruh data (IS vs OOS)</h3></div><div class="pb flush"><table><tr><th></th><th>Trade</th><th>Total</th><th>CAGR</th><th>Sharpe</th><th>DD</th><th>t</th><th>Win</th><th>PF</th></tr>${row("Semua", a)}${row("Paruh 1", A)}${row("Paruh 2", B)}</table></div></div>
      <div class="pn"><div class="ph"><h3>Distribusi return trade</h3></div><div class="pb">${hist}</div></div></div></div>
      ${pn("Return bulanan (%)", mtab)}
      <div class="pn"><div class="ph"><h3>Trade</h3><span class="sub">300 terakhir</span></div><div class="pb flush scroll"><table id="b-tr"></table></div></div>`;
    const ce = mkChart($("b-eq"), {rightPriceScale: {mode: 1, borderColor: "#262626"}});
    ce.addLineSeries({color: "#666", lineWidth: 1, priceLineVisible: false}).setData(r.equity.map(e => ({time: e[0], value: e[2]})));
    ce.addLineSeries({color: "#ffa500", lineWidth: 2, priceLineVisible: false}).setData(r.equity.map(e => ({time: e[0], value: e[1]})));
    ce.timeScale().fitContent();
    const cd = mkChart($("b-dd"), {timeScale: {visible: false}});
    cd.addAreaSeries({lineColor: "#ff4d4d", topColor: "rgba(255,77,77,0)", bottomColor: "rgba(255,77,77,.4)", lineWidth: 1, priceFormat: {type: "percent"}}).setData(r.equity.map(e => ({time: e[0], value: e[3] * 100})));
    cd.timeScale().fitContent();
    ce.timeScale().subscribeVisibleLogicalRangeChange(x => x && cd.timeScale().setVisibleLogicalRange(x));
    tbl($("b-tr"), [{h: "Masuk", f: t => esc(t.entry.slice(0, 16)), v: t => t.entry}, {h: "Keluar", f: t => esc(t.exit.slice(0, 16)), v: t => t.exit},
      {h: "Arah", f: t => t.side > 0 ? '<span class="up">LONG</span>' : '<span class="dn">SHORT</span>', v: t => t.side}, {h: "Masuk @", f: t => px(t.entry_px)},
      {h: "Keluar @", f: t => px(t.exit_px)}, {h: "Bar", f: t => t.bars, v: t => t.bars}, {h: "Return", f: t => pct(t.ret, 2), v: t => t.ret}], r.trades.slice().reverse());
  } catch (e) { fail($("b-out"), e); }
}
$("b-go").onclick = runBt;
async function BT(arg, first) { if (first) await btInit(); if (arg.run) runBt(); }

// ============================================================ OPT
let OPTD;
async function runOpt() {
  $("o-out").innerHTML = '<p class="dim">menghitung 36 kombinasi… (bisa 10–40 detik)</p>';
  try { OPTD = await api(`optimize?symbol=${encodeURIComponent($("o-sym").value.trim().toUpperCase())}&tf=${$("o-tf").value}&trend=${$("o-trend").value}&start=${$("o-start").value}`); optDraw(); }
  catch (e) { fail($("o-out"), e); }
}
function optDraw() {
  const r = OPTD; if (!r) return;
  const k = $("o-metric").value, sc = k === "t" ? 3 : k === "maxdd" ? .6 : 1;
  const fmt = v => v == null ? "—" : k === "maxdd" ? num(v * 100, 0) + "%" : num(v);
  $("o-out").innerHTML = kpis([["Kombinasi", r.n_tests], ["Sharpe > 0", pct(r.share_positive, 0)], ["Positif di kedua paruh", pct(r.share_both_halves, 0)], ["Data", esc(r.from.slice(0, 10)) + " →"]]) +
    `<div class="note ${r.share_both_halves >= .6 ? "good" : "bad"}">${r.share_both_halves >= .6 ? "Mayoritas kombinasi positif di kedua paruh data — edge cenderung <b>tahan banting</b>, tidak bergantung satu parameter."
      : "Kurang dari 60% kombinasi positif di kedua paruh — hasil <b>sensitif terhadap parameter</b>; hati-hati overfitting."}</div>
    <table style="max-width:820px"><tr><th>cepat ↓ / lambat →</th>${r.slows.map(s => `<th>${s}</th>`).join("")}</tr>
    ${r.grid.map((row, i) => `<tr><td class="amb">EMA ${r.fasts[i]}</td>${row.map(c => c ? `<td style="${heat(k === "maxdd" ? c[k] + .3 : c[k], sc)};text-align:center" title="Sharpe ${num(c.sharpe)} · paruh1 ${num(c.is)} · paruh2 ${num(c.oos)} · t ${num(c.t)} · CAGR ${num(c.cagr * 100, 1)}% · DD ${num(c.maxdd * 100, 0)}%">${fmt(c[k])}</td>` : '<td class="dim" style="text-align:center">·</td>').join("")}</tr>`).join("")}</table>
    <p class="dim">${esc(r.symbol)} ${esc(r.tf)} · filter EMA ${r.trend} · ${esc(r.source)} · arahkan kursor ke kotak untuk detail.</p>`;
}
$("o-go").onclick = runOpt; $("o-metric").onchange = optDraw;
function OPT(arg, first) { if (arg.run || first) runOpt(); }

// ============================================================ SEAS
async function runSeas() {
  busy($("z-out"));
  try {
    const r = await api(`seasonality?symbol=${encodeURIComponent($("z-sym").value.trim().toUpperCase())}&start=${$("z-start").value}`);
    const mxR = Math.max(...r.hours.map(h => h.range_pct)), mxM = Math.max(...r.hours.map(h => Math.abs(h.mean_bp)), 0.01), thr = r.t_threshold;
    const HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"];
    const sig = t => Math.abs(t) >= thr ? `<b class="amb">${num(t)}</b>` : `<span class="dim">${num(t)}</span>`;
    const wib = h => String((h + 7) % 24).padStart(2, "0");
    $("z-out").innerHTML = `<div class="note">Ambang signifikan setelah koreksi ${r.hours.length + r.days.length} uji (Bonferroni): |t| ≥ <b>${num(thr)}</b>. Nilai t yang <b class="amb">kuning</b> lolos ambang. Range rata-rata berguna untuk memilih jam trading (volatilitas), bukan arah.</div>
      <div class="grid g2"><div class="pn"><div class="ph"><h3>Per jam</h3><span class="sub">UTC (WIB = UTC+7)</span></div><div class="pb flush"><table>
        <tr><th>UTC</th><th>WIB</th><th class="l">Range rata-rata</th><th class="l">Return rata-rata (bp)</th><th>Naik</th><th>t</th></tr>
        ${r.hours.map(h => `<tr><td class="amb">${String(h.k).padStart(2, "0")}:00</td><td class="dim">${wib(h.k)}:00</td>
          <td class="l" style="width:30%"><div class="hbar"><div class="z"><i style="left:0;width:${h.range_pct / mxR * 100}%;background:#ffa500"></i></div><span style="width:60px;text-align:right">${num(h.range_pct, 3)}%</span></div></td>
          <td class="l" style="width:30%">${hbar(h.mean_bp, mxM, num(h.mean_bp, 2))}</td><td>${num(h.up_share * 100, 0)}%</td><td>${sig(h.t)}</td></tr>`).join("")}</table></div></div>
      <div class="pn"><div class="ph"><h3>Per hari</h3><span class="sub">return harian</span></div><div class="pb flush"><table>
        <tr><th>Hari</th><th class="l">Return rata-rata (bp)</th><th>Naik</th><th>n</th><th>t</th></tr>
        ${r.days.map(d => `<tr><td class="amb">${HARI[d.k]}</td><td class="l" style="width:50%">${hbar(d.mean_bp, Math.max(...r.days.map(x => Math.abs(x.mean_bp))), num(d.mean_bp, 1))}</td><td>${num(d.up_share * 100, 0)}%</td><td>${d.n}</td><td>${sig(d.t)}</td></tr>`).join("")}</table>
        <p class="dim" style="padding:6px">${esc(r.symbol)} · ${esc(r.from.slice(0, 10))} → ${esc(r.to.slice(0, 10))} · ${esc(r.source)}</p></div></div></div>`;
  } catch (e) { fail($("z-out"), e); }
}
$("z-go").onclick = runSeas;
function SEAS(arg, first) { if (arg.run || first) runSeas(); }

// ============================================================ RISK
async function RISK(arg, first) {
  if (!first && !arg.reload && !arg.force) return;
  busy($("a-out"));
  try {
    const r = await api(`analytics?symbols=${encodeURIComponent($("a-syms").value)}&days=${$("a-days").value}`);
    const per = Object.entries(r.per_symbol), p = r.portfolio;
    $("a-out").innerHTML = kpis([["Portofolio return", pct(p.ret)], ["Volatilitas/thn", num(p.vol * 100, 1) + "%"], ["Sharpe", num(p.sharpe)], ["Max DD", pct(p.maxdd)],
      ["VaR 95% harian", num(p.var95 * 100, 2) + "%"], ["VaR normal", num(p.var95_param * 100, 2) + "%"], ["Hari data", r.days]]) +
      `<div class="grid g2"><div class="pn"><div class="ph"><h3>Per simbol</h3><span class="sub">${esc(r.from)} → ${esc(r.to)}</span></div><div class="pb flush"><table id="a-per"></table></div></div>
      <div class="pn"><div class="ph"><h3>Korelasi return harian</h3></div><div class="pb flush"><table><tr><th></th>${r.symbols.map(s => `<th>${esc(s)}</th>`).join("")}</tr>
        ${r.corr.map((row, i) => `<tr><td class="amb">${esc(r.symbols[i])}</td>${row.map(v => `<td style="${heat(v, 1)};text-align:center">${num(v)}</td>`).join("")}</tr>`).join("")}</table>
        <div class="note">Korelasi tinggi = diversifikasi kecil. Risiko 1% di BTC + 1% di ETH ≈ risiko hampir 2% pada satu taruhan.</div></div></div></div>`;
    tbl($("a-per"), [{h: "Simbol", f: x => `<span class="amb">${esc(x[0])}</span>`, v: x => x[0]}, {h: "Return", f: x => pct(x[1].ret), v: x => x[1].ret},
      {h: "Vol/thn", f: x => num(x[1].vol * 100, 1) + "%", v: x => x[1].vol}, {h: "Sharpe", f: x => num(x[1].sharpe), v: x => x[1].sharpe}, {h: "Max DD", f: x => pct(x[1].maxdd), v: x => x[1].maxdd},
      {h: "VaR95", f: x => num(x[1].var95 * 100, 2) + "%", v: x => x[1].var95}, {h: "CVaR95", f: x => num(x[1].cvar95 * 100, 2) + "%", v: x => x[1].cvar95}, {h: "Terburuk", f: x => pct(x[1].worst, 2), v: x => x[1].worst}], per);
  } catch (e) { fail($("a-out"), e); }
}
$("a-go").onclick = () => RISK({force: true});

// ============================================================ LOT
async function quoteOf(sym) { const w = await api("watchlist?symbols=" + encodeURIComponent(sym)); if (w[0].error) throw new Error(w[0].error); return w[0]; }
$("r-px").onclick = async () => { try { $("r-entry").value = (await quoteOf($("r-sym").value)).ask; } catch (e) { fail($("r-out"), e); } };
$("r-atr").onclick = async () => {
  try {
    const sym = $("r-sym").value.trim().toUpperCase(), d = await api(`chart?symbol=${encodeURIComponent(sym)}&tf=${$("r-atrtf").value}&n=50`);
    const atr = d.atr.at(-1)[1], e = Number($("r-entry").value) || (await quoteOf(sym)).ask;
    $("r-entry").value = e; $("r-sl").value = (e - atr * Number($("r-atrm").value)).toFixed(dig(e));
  } catch (e) { fail($("r-out"), e); }
};
$("r-go").onclick = async () => {
  try {
    const r = await api("risk", {symbol: $("r-sym").value.trim().toUpperCase(), balance: $("r-bal").value, risk_pct: $("r-pct").value, entry: $("r-entry").value, stop: $("r-sl").value, target: $("r-tp").value});
    $("r-out").innerHTML = kpis([["Lot", `<span class="amb">${num(r.lot, 2)}</span>`], ["Arah", esc(r.side)], ["Risiko nyata", "$" + num(r.actual_risk_usd)], ["Target risiko", "$" + num(r.risk_usd)],
      ...(r.rr != null ? [["Risk : reward", "1 : " + num(r.rr)], ["Winrate impas", num(r.breakeven_winrate * 100, 1) + "%"], ["Profit di TP", "$" + num(r.profit_usd)]] : [])]) +
      (r.too_small ? `<div class="note bad">Lot hitungan ${num(r.lot_raw, 4)} di bawah minimum ${r.min_lot}. Dengan lot minimum risikonya melebihi target — perkecil SL atau lewati trade.</div>` : "") +
      `<table><tbody><tr><td class="amb">Jarak stop</td><td>${px(r.stop_dist)}</td></tr><tr><td class="amb">Rugi per 1 lot di SL</td><td>$${num(r.loss_per_lot)}</td></tr>
      <tr><td class="amb">Biaya spread sekarang</td><td>$${num(r.spread_cost)} (spread ${px(r.spread)})</td></tr><tr><td class="amb">Swap per malam</td><td>${sgn(r.swap_per_night)} $</td></tr>
      <tr><td class="amb">Nilai posisi</td><td>$${num(r.notional, 0)}</td></tr><tr><td class="amb">Bid / ask</td><td>${px(r.bid)} / ${px(r.ask)}</td></tr><tr><td class="amb">Spesifikasi</td><td>${esc(r.spec_source)}</td></tr></tbody></table>`;
  } catch (e) { fail($("r-out"), e); }
};
function LOT(arg) { if (arg.sym && !$("r-entry").value) $("r-px").click(); }

// ============================================================ ALERT
let alertSeen = new Set(), audio;
function beep() {
  try { audio = audio || new AudioContext(); const o = audio.createOscillator(), g = audio.createGain(); o.frequency.value = 880; o.connect(g); g.connect(audio.destination); g.gain.value = .08; o.start(); o.stop(audio.currentTime + .35); } catch (e) {}
}
function alertDraw(s) {
  tbl($("al-tab"), [{h: "#", f: a => a.id}, {h: "Simbol", f: a => `<span class="amb">${esc(a.symbol)}</span>`}, {h: "Jenis", f: a => a.kind === "signal" ? `sinyal EMA ${esc(a.tf)}` : a.kind === "above" ? "naik ke atas" : "turun ke bawah"},
    {h: "Level", f: a => a.level == null ? "—" : px(a.level)}, {h: "Sekarang", f: a => a.kind === "signal" ? (a.current == null ? "—" : posTag(a.current)) : px(a.current)},
    {h: "Status", f: a => a.error ? `<span class="err">${esc(a.error).slice(0, 30)}</span>` : a.fired ? `<span class="amb">TERPICU ${dt(a.fired)}</span>` : '<span class="up">aktif</span>'},
    {h: "Catatan", l: 1, f: a => esc(a.note)}, {h: "", f: a => `<button data-del="${a.id}">hapus</button>`}], s.alerts);
  $("al-tab").querySelectorAll("[data-del]").forEach(b => b.onclick = async () => alertDraw(await api("alerts/delete", {id: +b.dataset.del})));
}
async function pollAlerts() {
  try {
    const s = await api("alerts");
    s.fired.forEach(f => {
      const key = f.id + ":" + f.time; if (alertSeen.has(key)) return; alertSeen.add(key);
      toast("ALERT · " + f.text); beep();
      if ("Notification" in window && Notification.permission === "granted") new Notification("Quant Lab Terminal", {body: f.text});
      const log = $("al-log"); if (log.querySelector(".dim")) log.innerHTML = "";
      log.insertAdjacentHTML("afterbegin", `<div><span class="dim">${new Date().toLocaleTimeString("id-ID")}</span> <span class="amb">${esc(f.text)}</span></div>`);
    });
    if (current === "ALRT") alertDraw(s);
  } catch (e) {}
}
$("al-add").onclick = async () => {
  try { alertDraw(await api("alerts/add", {symbol: $("al-sym").value.trim().toUpperCase(), kind: $("al-kind").value, level: $("al-lvl").value, tf: $("al-tf").value, note: $("al-note").value})); $("al-lvl").value = ""; $("al-note").value = ""; }
  catch (e) { toast(e.message); }
};
$("al-perm").onclick = () => "Notification" in window && Notification.requestPermission().then(p => toast("Notifikasi: " + p));
function ALRT() { pollAlerts(); TG(); }
// ---------- Telegram
const TGK = {entry: "Sinyal ENTRY (EMA smart, candle selesai)", exit: "Sinyal CLOSE / keluar (EMA smart)", ready: "Peringatan SIAP ENTRY (belum entry, lebih sering)", alert: "Alert harga & sinyal di atas", paper: "Paper trading kena SL/TP", mt5: "Posisi akun MT5 saya dibuka/ditutup (lot & hasil ikut terkirim)"};
let tgChats = null;
async function TG() { try { tgDraw(await api("notify")); } catch (e) { fail($("tg-out"), e); } }
function tgHead(s) {
  const er = Object.entries(s.errors || {}).map(([k, v]) => `${k}: ${v}`).join(" · ");
  $("tg-st").innerHTML = !s.chat ? '<span class="amb">belum disetel</span>' : s.enabled ? `<span class="up">● aktif</span> → ${esc(s.chat)}` : '<span class="dn">○ dimatikan</span>';
  return `${s.last_check ? "cek terakhir " + hm(s.last_check) : "belum dicek"} · ${s.last_sent ? "pesan terakhir " + dt(s.last_sent) : "belum ada pesan"}${s.pending ? ` · ${s.pending} menunggu kirim` : ""}` +
    (s.last_error ? ` · <span class="err">${esc(s.last_error)}</span>` : "") + (er ? ` · <span class="err">${esc(er)}</span>` : "");
}
function tgDraw(s) {
  const head = tgHead(s), btn = (id, t, c = "") => `<button id="${id}" class="${c}">${t}</button>`;
  $("tg-out").innerHTML = !s.has_token ? `<ol style="margin:4px 0;padding-left:20px;line-height:1.7"><li>Di Telegram buka <b class="amb">@BotFather</b>, kirim <b>/newbot</b>, ikuti sampai mendapat token.</li>
      <li>Tempel token di sini. Jangan bagikan ke siapa pun; token disimpan di komputer ini saja.</li></ol>
      <div class="tb"><input id="tg-tok" type="password" autocomplete="off" placeholder="token dari BotFather" style="width:360px">${btn("tg-save", "SIMPAN TOKEN", "pri")}</div>`
    : `<div class="tb"><span>Bot <a class="amb" href="https://t.me/${encodeURIComponent(s.bot || "")}" target="_blank" rel="noopener noreferrer">@${esc(s.bot)}</a></span>${btn("tg-find", s.chat ? "Ganti chat" : "CARI CHAT", s.chat ? "" : "pri")}
      ${s.chat ? btn("tg-test", "Kirim pesan uji") : '<span class="dim">kirim /start ke bot itu dari Telegram Anda dulu, lalu klik CARI CHAT</span>'}${btn("tg-clear", "Hapus token")}</div>` +
      (tgChats ? `<div class="tb">${tgChats.length ? "Pilih chat Anda: " + tgChats.map(c => `<button data-chat="${esc(c.id)}">${esc(c.name)}</button>`).join(" ") : '<span class="amb">Belum ada pesan masuk. Kirim /start ke bot, lalu cari lagi.</span>'}</div>` : "") +
      (s.chat ? `<div style="padding:6px;display:grid;gap:4px"><label><input type="checkbox" id="tg-on" ${s.enabled ? "checked" : ""}> <b class="amb">Kirim notifikasi</b></label>
        ${Object.entries(TGK).map(([k, t]) => `<label style="padding-left:18px"><input type="checkbox" data-tgk="${k}" ${s.on[k] ? "checked" : ""}> ${t}</label>`).join("")}
        <label>Pair sinyal <input id="tg-pairs" value="${esc(s.pairs.join(", "))}" style="width:420px" title="Format SIMBOL:TF, pisahkan koma"></label>
        <div>${btn("tg-opt", "SIMPAN", "pri")} <span class="dim" id="tg-info">${head}</span></div></div>` : `<p class="dim" id="tg-info">${head}</p>`) +
      `<div class="note">Terminal.bat, MT5, dan internet harus hidup; browser boleh ditutup. Sinyal dikirim setelah candle selesai. XAUUSD:H1 dan ETHUSD:H1 hanya <b>kandidat</b> (belum terbukti); pair lain hanya informasi. Tidak ada order yang dikirim.</div>`;
  const act = (id, path, body, after) => { const b = $(id); if (b) b.onclick = async () => { b.disabled = true; try { const r = await api("notify/" + path, body()); after ? after(r) : tgDraw(r); } catch (e) { toast(e.message); } finally { b.disabled = false; } }; };
  act("tg-save", "token", () => ({token: $("tg-tok").value}), r => { tgChats = null; tgDraw(r); });
  act("tg-find", "chats", () => ({}), r => { tgChats = r.chats; TG(); });
  act("tg-test", "test", () => ({}), r => { tgDraw(r); toast("Pesan uji terkirim"); });
  act("tg-opt", "options", () => ({enabled: $("tg-on").checked, on: Object.fromEntries(Object.keys(TGK).map(k => [k, document.querySelector(`[data-tgk=${k}]`).checked])), pairs: $("tg-pairs").value.split(/[,\s]+/).filter(Boolean)}), r => { tgDraw(r); toast("Setelan Telegram disimpan"); });
  const cl = $("tg-clear"); if (cl) cl.onclick = async () => { if (confirm("Hapus token dan matikan notifikasi Telegram?")) { tgChats = null; try { tgDraw(await api("notify/clear", {})); } catch (e) { toast(e.message); } } };
  $("tg-out").querySelectorAll("[data-chat]").forEach(b => b.onclick = async () => { try { const r = await api("notify/chat", {id: b.dataset.chat}); tgChats = null; tgDraw(r); } catch (e) { toast(e.message); } });
}
every("ALRT", 10000, async () => { const s = await api("notify"); if ($("tg-info")) $("tg-info").innerHTML = tgHead(s); });

// ============================================================ AKUN MT5
async function ACCT(quiet) {
  if (quiet !== true) busy($("ac-out"));
  try {
    const a = await api("account?days=90");
    if (quiet === true && pointerDown) return;
    keepView($("ac-out"), () => acctDraw(a));
  } catch (e) { fail($("ac-out"), e); }
}
function acctDraw(a) {
    if (!a.connected) return $("ac-out").innerHTML = `<p class="err">MT5 tidak tersambung: ${esc(a.error)}</p>`;
    const closed = {};
    a.deals.filter(d => d.type <= 1).forEach(d => { const p = closed[d.position] ||= {sym: d.symbol, pnl: 0, out: false, t: d.time}; p.pnl += d.profit + d.commission + d.swap + (d.fee || 0); if (d.entry) { p.out = true; p.t = d.time; } });
    const tr = Object.values(closed).filter(p => p.out), net = tr.reduce((s, p) => s + p.pnl, 0), wins = tr.filter(p => p.pnl > 0).length;
    $("ac-out").innerHTML = kpis([["Akun", `<span class="${a.login_type === "REAL" ? "amb" : ""}">${esc(a.login_type)}</span>`], ["Saldo", num(a.balance) + " " + esc(a.currency)], ["Ekuitas", num(a.equity)],
      ["Margin", num(a.margin)], ["Margin bebas", num(a.free_margin)], ["Leverage", "1:" + a.leverage], ["Trade 90 hari", tr.length], ["Net 90 hari", sgn(net)], ["Winrate 90 hari", tr.length ? num(wins / tr.length * 100, 1) + "%" : "—"]]) +
      `<div class="pn"><div class="ph"><h3>Posisi terbuka</h3></div><div class="pb flush"><table id="ac-pos"></table></div></div>
       <div class="pn"><div class="ph"><h3>Riwayat deal 90 hari</h3><span class="sub">${a.deals.length} deal</span></div><div class="pb flush scroll"><table id="ac-deals"></table></div></div>`;
    tbl($("ac-pos"), [{h: "Tiket", f: p => p.ticket}, {h: "Simbol", f: p => `<span class="amb">${esc(p.symbol)}</span>`}, {h: "Arah", f: p => p.side === "BUY" ? '<span class="up">BUY</span>' : '<span class="dn">SELL</span>'},
      {h: "Lot", f: p => num(p.lot)}, {h: "Buka", f: p => px(p.open)}, {h: "Sekarang", f: p => px(p.price)}, {h: "SL", f: p => p.sl ? px(p.sl) : "—"}, {h: "TP", f: p => p.tp ? px(p.tp) : "—"},
      {h: "Swap", f: p => sgn(p.swap)}, {h: "Profit", f: p => sgn(p.profit), v: p => p.profit}], a.positions);
    const TY = {0: "BUY", 1: "SELL", 2: "SALDO", 3: "KREDIT"};
    tbl($("ac-deals"), [{h: "Waktu", f: d => dt(d.time), v: d => d.time}, {h: "Tiket", f: d => d.ticket}, {h: "Simbol", f: d => `<span class="amb">${esc(d.symbol)}</span>`, v: d => d.symbol},
      {h: "Jenis", f: d => esc(TY[d.type] ?? d.type)}, {h: "In/Out", f: d => d.entry === 0 ? "IN" : d.entry === 1 ? "OUT" : esc(d.entry)}, {h: "Lot", f: d => num(d.lot)},
      {h: "Harga", f: d => px(d.price)}, {h: "Profit", f: d => sgn(d.profit), v: d => d.profit}, {h: "Komisi+swap", f: d => sgn(d.commission + d.swap + (d.fee || 0))}], a.deals.slice().reverse());
}

// ============================================================ PAPER
function paperDraw(s) {
  const st = s.stats;
  $("p-out").innerHTML = kpis([["Ekuitas", "$" + num(s.equity)], ["Saldo", "$" + num(s.balance)], ["Floating", sgn(s.floating)], ["Trade selesai", st.n || 0],
    ["Winrate", st.winrate == null ? "—" : num(st.winrate * 100, 1) + "%"], ["Profit factor", num(st.pf)], ["Net", sgn(st.net)]]) +
    `<div class="pn"><div class="ph"><h3>Posisi terbuka</h3><span class="sub">diperbarui tiap detik · SL/TP dicek otomatis</span></div><div class="pb flush"><table id="p-pos"></table></div></div>
     <div class="pn"><div class="ph"><h3>Riwayat</h3></div><div class="pb flush scroll"><table id="p-hist"></table></div></div>`;
  tbl($("p-pos"), [{h: "#", f: p => p.id}, {h: "Simbol", f: p => `<span class="amb">${esc(p.symbol)}</span>`}, {h: "Arah", f: p => p.side > 0 ? '<span class="up">BUY</span>' : '<span class="dn">SELL</span>'},
    {h: "Lot", f: p => num(p.lot)}, {h: "Entry", f: p => px(p.entry)}, {h: "Harga", f: p => `<span class="wh">${px(p.price)}</span>`}, {h: "SL", f: p => p.sl ? px(p.sl) : "—"}, {h: "TP", f: p => p.tp ? px(p.tp) : "—"},
    {h: "P/L $", f: p => sgn(p.pnl)}, {h: "", f: p => `<button data-close="${p.id}">TUTUP</button>`}], s.positions);
  $("p-pos").querySelectorAll("[data-close]").forEach(b => b.onclick = async () => paperDraw(await api("paper/close", {id: +b.dataset.close})));
  tbl($("p-hist"), [{h: "Ditutup", f: h => dt(h.closed), v: h => h.closed}, {h: "Simbol", f: h => esc(h.symbol)}, {h: "Arah", f: h => h.side > 0 ? "BUY" : "SELL"}, {h: "Lot", f: h => num(h.lot)},
    {h: "Entry", f: h => px(h.entry)}, {h: "Exit", f: h => px(h.exit)}, {h: "Alasan", f: h => esc(h.reason)}, {h: "P/L $", f: h => sgn(h.pnl), v: h => h.pnl}], s.history.slice().reverse());
}
async function PT() { try { const s = await api("paper"); if (!pointerDown) keepView($("p-out"), () => paperDraw(s)); } catch (e) { fail($("p-out"), e); } }
const openP = side => async () => {
  try { paperDraw(await api("paper/open", {symbol: $("p-sym").value.trim().toUpperCase(), side, lot: +$("p-lot").value, sl: $("p-sl").value ? +$("p-sl").value : null, tp: $("p-tp").value ? +$("p-tp").value : null})); }
  catch (e) { toast(e.message); }
};
$("p-buy").onclick = openP(1); $("p-sell").onclick = openP(-1);
$("p-reset").onclick = async () => { if (confirm("Hapus semua posisi & riwayat paper trading?")) paperDraw(await api("paper/reset", {})); };

// ============================================================ JURNAL
function journalDraw(j) {
  const s = j.stats;
  const grp = g => Object.entries(g);
  $("j-out").innerHTML = (j.imported != null ? `<div class="note good">${j.imported} trade baru diimpor dari riwayat MT5.</div>` : "") +
    kpis([["Trade", s.n], ["Net P/L", sgn(s.net)], ["Winrate", s.winrate == null ? "—" : num(s.winrate * 100, 1) + "%"], ["Profit factor", num(s.pf)], ["Rata menang", sgn(s.avg_win)],
      ["Rata kalah", sgn(s.avg_loss)], ["Ekspektasi", sgn(s.expectancy)], ["Max DD $", sgn(s.max_dd)], ["t-stat", num(s.t)]]) +
    (s.n && s.n < 30 ? `<div class="note">Baru ${s.n} trade — perlu minimal 30–50 trade sebelum statistik ini berarti.</div>` : "") +
    `<div class="grid g32"><div class="pn"><div class="ph"><h3>Kurva P/L kumulatif</h3></div><div class="pb flush"><div id="j-chart" class="chart mid" style="height:260px"></div></div></div>
     <div><div class="pn"><div class="ph"><h3>Per setup</h3></div><div class="pb flush"><table id="j-set"></table></div></div><div class="pn"><div class="ph"><h3>Per simbol</h3></div><div class="pb flush"><table id="j-sym"></table></div></div></div></div>
     <div class="pn"><div class="ph"><h3>Semua trade</h3></div><div class="pb flush scroll"><table id="j-all"></table></div></div>`;
  const gc = [{h: "", f: x => `<span class="amb">${esc(x[0])}</span>`}, {h: "Trade", f: x => x[1].n, v: x => x[1].n}, {h: "Net $", f: x => sgn(x[1].net), v: x => x[1].net},
    {h: "Win", f: x => num(x[1].winrate * 100, 0) + "%", v: x => x[1].winrate}, {h: "PF", f: x => num(x[1].pf), v: x => x[1].pf}];
  tbl($("j-set"), gc, grp(j.by_setup)); tbl($("j-sym"), gc, grp(j.by_symbol));
  tbl($("j-all"), [{h: "Tanggal", f: r => esc(r.date), v: r => r.date}, {h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)}</span>`, v: r => r.symbol}, {h: "Arah", f: r => esc(r.side)},
    {h: "Lot", f: r => num(r.lot)}, {h: "Entry", f: r => px(r.entry)}, {h: "Exit", f: r => px(r.exit)}, {h: "P/L $", f: r => sgn(r.pnl), v: r => r.pnl}, {h: "Setup", f: r => esc(r.setup), v: r => r.setup},
    {h: "Catatan", l: 1, f: r => esc(r.notes)}, {h: "", f: r => `<button data-del="${r.id}">hapus</button>`}], j.rows.slice().reverse());
  $("j-all").querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { if (confirm("Hapus trade ini?")) journalDraw(await api("journal/delete", {id: +b.dataset.del})); });
  if (s.curve?.length) {
    const c = mkChart($("j-chart"), {timeScale: {visible: false}});
    c.addAreaSeries({lineColor: "#ffa500", topColor: "rgba(255,165,0,.2)", bottomColor: "rgba(255,165,0,0)", lineWidth: 2}).setData(s.curve.map((v, i) => ({time: i + 1, value: v})));
    c.timeScale().fitContent();
  }
}
async function JRNL() { try { journalDraw(await api("journal")); } catch (e) { fail($("j-out"), e); } }
$("j-date").valueAsDate = new Date();
$("j-add").onclick = async () => {
  const v = id => $(id).value, n = id => $(id).value === "" ? null : +$(id).value;
  if (v("j-pnl") === "") return toast("Isi P/L dalam $");
  try { journalDraw(await api("journal/add", {date: v("j-date"), symbol: v("j-sym").toUpperCase(), side: v("j-side"), lot: n("j-lot"), entry: n("j-entry"), exit: n("j-exit"), pnl: n("j-pnl"), setup: v("j-setup"), notes: v("j-notes")}));
    ["j-lot", "j-entry", "j-exit", "j-pnl", "j-notes"].forEach(i => $(i).value = ""); } catch (e) { toast(e.message); }
};
$("j-imp").onclick = async () => { busy($("j-out")); try { journalDraw(await api("journal/import", {})); } catch (e) { fail($("j-out"), e); } };

// ============================================================ mulai
const LOAD = {LP, GP, SCAN: (a, f) => (f || a.reload) && SCAN(), MOV: (a, f) => (f || a.reload) && MOV(), WEI: (a, f) => (f || a.reload) && WEI(),
  TOP: (a, f) => (f || a.reload) && TOP(), ECO: (a, f) => (f || a.reload) && ECO(), ECST: (a, f) => f && ECST(), EQ, BT, OPT, SEAS, RISK, LOT, ALRT, ACCT: () => ACCT(), PT, JRNL};
(async () => {
  await status();
  await pollWatch();
  api("global").then(g => { WEIDATA = g; tape(); }).catch(() => {});
  let p = "LP";
  try { p = location.hash.slice(1).toUpperCase() || localStorage.getItem("qlt-page") || "LP"; } catch (e) {}
  go($(p) ? p : "LP");
})();
setInterval(() => document.hidden || pollWatch(), 10000);   // harga di antaranya lewat LIVE
setInterval(() => current === "LP" && LP({}, false), 60000);
every("PT", 1000, PT);
every("ACCT", 2000, () => ACCT(true));
every("SCAN", 15000, () => SCAN(true));
every("MOV", 60000, () => MOV(true));
every("WEI", 120000, () => WEI(true));
every("LP", 15000, async () => { const s = await api("scan?symbols=XAUUSD,BTCUSD,ETHUSD,XAGUSD,EURUSD,US500"); if (!pointerDown) sigTable($("lp-sig"), s.filter(r => r.tf === "H4")); });
every("LP", 30000, lpChart);
setInterval(pollAlerts, 5000);
setInterval(status, 60000);
setInterval(() => { if (current === "LP" && CAL.length) $("lp-next").innerHTML = nextEvent(); }, 30000);
