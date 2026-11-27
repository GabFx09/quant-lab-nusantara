"use strict";
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const num = (x, d = 2) => x == null || isNaN(x) ? "—" : Number(x).toLocaleString("en-US", {minimumFractionDigits: d, maximumFractionDigits: d});
const pct = (x, d = 1) => x == null ? "—" : `<span class="${x >= 0 ? "up" : "dn"}">${num(x * 100, d)}%</span>`;
const sgn = (x, d = 2, suf = "") => x == null ? "—" : `<span class="${x >= 0 ? "up" : "dn"}">${x >= 0 ? "+" : ""}${num(x, d)}${suf}</span>`;
const dt = t => t ? new Date(t * 1000).toLocaleString("id-ID", {dateStyle: "short", timeStyle: "short"}) : "—";
const dig = p => p >= 1000 ? 2 : p >= 10 ? 3 : 5;

async function api(path, body) {
  const r = await fetch("/api/" + path, body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {});
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function fail(el, e) { el.innerHTML = `<div class="err">Gagal: ${esc(e.message)}</div>`; }
function table(cols, rows, opts = {}) {
  return `<thead><tr>${cols.map(c => `<th class="${c.l ? "l" : ""}">${esc(c.h)}</th>`).join("")}</tr></thead><tbody>` +
    rows.map((r, i) => `<tr class="${opts.click ? "click" : ""}" data-i="${i}">${cols.map(c => `<td class="${c.l ? "l" : ""}">${c.f(r)}</td>`).join("")}</tr>`).join("") + "</tbody>";
}
function spark(v) {
  if (!v || v.length < 2) return "";
  const mn = Math.min(...v), mx = Math.max(...v), w = 80, h = 20;
  const pts = v.map((y, i) => `${(i / (v.length - 1) * w).toFixed(1)},${(h - (y - mn) / (mx - mn || 1) * h).toFixed(1)}`).join(" ");
  return `<svg class="spark" viewBox="0 0 ${w} ${h}"><polyline fill="none" stroke="${v[v.length - 1] >= v[0] ? "#26a69a" : "#ef5350"}" stroke-width="1.3" points="${pts}"/></svg>`;
}
const chartOpts = {layout: {background: {color: "#12161b"}, textColor: "#9aa5b1", fontFamily: "Consolas, monospace"},
  grid: {vertLines: {color: "#1b222a"}, horzLines: {color: "#1b222a"}}, rightPriceScale: {borderColor: "#222a33"},
  timeScale: {borderColor: "#222a33", timeVisible: true}, crosshair: {mode: 0}, autoSize: true};

// ---------------------------------------------------------------- navigasi
const loaded = {};
document.querySelectorAll("nav a").forEach(a => a.onclick = () => show(a.dataset.tab));
function show(tab) {
  document.querySelectorAll("nav a").forEach(x => x.classList.toggle("on", x.dataset.tab === tab));
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("on", x.id === tab));
  try { localStorage.setItem("qlt-tab", tab); } catch (e) {}
  if (!loaded[tab] && loaders[tab]) { loaded[tab] = true; loaders[tab](); }
}
setInterval(() => $("clock").textContent = new Date().toLocaleString("id-ID") + " · UTC " + new Date().toISOString().slice(11, 16), 1000);

let WATCH = [];
async function status() {
  try {
    const s = await api("status");
    WATCH = s.watchlist;
    $("symlist").innerHTML = WATCH.map(x => `<option value="${esc(x)}">`).join("");
    $("s-syms").value = WATCH.join(",");
    const m = s.mt5;
    $("status").innerHTML = m.connected
      ? `MT5 <span class="up">tersambung</span> · ${esc(m.server)} · ${m.real ? '<span class="acc">AKUN REAL — terminal hanya membaca data</span>' : "demo"} · saldo ${num(m.balance)} ${esc(m.currency)}`
      : `MT5 <span class="dn">tidak tersambung</span> · data dari Binance/Yahoo`;
  } catch (e) { $("status").textContent = "server tidak merespons"; }
}

// ---------------------------------------------------------------- dashboard
async function dash() {
  api("watchlist").then(w => {
    $("wl").innerHTML = table([
      {h: "Simbol", f: r => `<b>${esc(r.symbol)}</b>`}, {h: "Bid", f: r => r.error ? `<span class="err">${esc(r.error).slice(0, 40)}</span>` : num(r.bid, dig(r.bid))},
      {h: "Ask", f: r => num(r.ask, dig(r.ask))}, {h: "Spread", f: r => num(r.spread, dig(r.ask))},
      {h: "Hari ini", f: r => sgn(r.chg_pct, 2, "%")}, {h: "20 hari", f: r => spark(r.spark)}], w, {click: true});
    $("wl-src").textContent = "klik untuk grafik";
    $("wl").querySelectorAll("tr.click").forEach(tr => tr.onclick = () => { $("c-sym").value = w[tr.dataset.i].symbol; show("chart"); loadChart(); });
  }).catch(e => fail($("wl"), e));
  api("global").then(g => $("gm").innerHTML = table([
    {h: "Pasar", f: r => esc(r.name)}, {h: "Terakhir", f: r => r.error ? "—" : num(r.last, 2)},
    {h: "1 hari", f: r => sgn(r.chg_pct, 2, "%")}, {h: "5 hari", f: r => sgn(r.chg5_pct, 2, "%")}], g)).catch(e => fail($("gm"), e));
  api("scan?symbols=XAUUSD,BTCUSD,ETHUSD").then(s => $("dash-sig").innerHTML = sigTable(s.filter(r => r.tf === "H4"))).catch(e => fail($("dash-sig"), e));
  api("news").then(n => $("dash-news").innerHTML = newsHtml(n.slice(0, 12))).catch(e => fail($("dash-news"), e));
}
function sigTable(rows) {
  return table([{h: "Simbol", f: r => `<b>${esc(r.symbol)}</b>`}, {h: "TF", f: r => esc(r.tf)},
    {h: "Harga", f: r => r.error ? `<span class="err">${esc(r.error).slice(0, 40)}</span>` : num(r.close, dig(r.close))},
    {h: "EMA 9>21", f: r => r.error ? "" : r.ema_up ? '<span class="up">naik</span>' : '<span class="dn">turun</span>'},
    {h: "vs EMA200", f: r => r.error ? "" : r.above_200 ? '<span class="up">di atas</span>' : '<span class="dn">di bawah</span>'},
    {h: "Cross terakhir", f: r => r.bars_since_cross == null ? "—" : r.bars_since_cross + " bar lalu"},
    {h: "RSI", f: r => num(r.rsi, 0)}, {h: "ATR %", f: r => num(r.atr_pct, 2)},
    {h: "Posisi strategi", f: r => r.error ? "" : `<span class="tag ${r.position > 0 ? "LONG" : r.position < 0 ? "SHORT" : ""}">${r.position > 0 ? "LONG" : r.position < 0 ? "SHORT" : "flat"}</span>`}], rows);
}

// ---------------------------------------------------------------- grafik
let cMain, cRsi, sC, sF, sS, sT, sV, sR, cTimer;
function initChart() {
  cMain = LightweightCharts.createChart($("c-main"), chartOpts);
  sC = cMain.addCandlestickSeries({upColor: "#26a69a", downColor: "#ef5350", borderVisible: false, wickUpColor: "#26a69a", wickDownColor: "#ef5350"});
  sF = cMain.addLineSeries({color: "#4ea1ff", lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
  sS = cMain.addLineSeries({color: "#ff9f1c", lineWidth: 1, priceLineVisible: false, lastValueVisible: false});
  sT = cMain.addLineSeries({color: "#b388ff", lineWidth: 2, priceLineVisible: false, lastValueVisible: false});
  sV = cMain.addHistogramSeries({priceScaleId: "vol", priceFormat: {type: "volume"}, color: "#2a3440"});
  cMain.priceScale("vol").applyOptions({scaleMargins: {top: 0.85, bottom: 0}});
  cRsi = LightweightCharts.createChart($("c-rsi"), {...chartOpts, timeScale: {...chartOpts.timeScale, visible: false}});
  sR = cRsi.addLineSeries({color: "#ff9f1c", lineWidth: 1});
  [30, 70].forEach(v => sR.createPriceLine({price: v, color: "#3a4450", lineStyle: 2, axisLabelVisible: false}));
  cMain.timeScale().subscribeVisibleLogicalRangeChange(r => r && cRsi.timeScale().setVisibleLogicalRange(r));
}
let lastKey = "";
async function loadChart(keepView) {
  if (!cMain) initChart();
  const sym = $("c-sym").value.trim().toUpperCase(), tf = $("c-tf").value;
  const q = `chart?symbol=${encodeURIComponent(sym)}&tf=${tf}&fast=${$("c-fast").value}&slow=${$("c-slow").value}&trend=${$("c-trend").value}&n=1000`;
  try {
    const d = await api(q);
    const key = sym + tf;
    sC.setData(d.candles.map(c => ({time: c[0], open: c[1], high: c[2], low: c[3], close: c[4]})));
    sV.setData(d.candles.map(c => ({time: c[0], value: c[5], color: c[4] >= c[1] ? "#1c3b38" : "#3d2224"})));
    const ln = a => a.filter(p => p[1] != null).map(p => ({time: p[0], value: p[1]}));
    sF.setData(ln(d.ema_fast)); sS.setData(ln(d.ema_slow)); sT.setData(ln(d.ema_trend)); sR.setData(ln(d.rsi));
    sC.setMarkers(d.markers.map(m => m.pos > 0 ? {time: m.time, position: "belowBar", color: "#26a69a", shape: "arrowUp", text: "LONG"}
      : m.pos < 0 ? {time: m.time, position: "aboveBar", color: "#ef5350", shape: "arrowDown", text: "SHORT"}
      : {time: m.time, position: m.prev > 0 ? "aboveBar" : "belowBar", color: "#7d8896", shape: "circle", text: "exit"}));
    sC.applyOptions({priceFormat: {type: "price", precision: dig(d.candles.at(-1)[4]), minMove: 1 / 10 ** dig(d.candles.at(-1)[4])}});
    if (!keepView || key !== lastKey) cMain.timeScale().setVisibleLogicalRange({from: d.candles.length - 200, to: d.candles.length + 5});
    lastKey = key;
    const pos = d.position > 0 ? '<span class="up">LONG</span>' : d.position < 0 ? '<span class="dn">SHORT</span>' : "flat";
    $("c-info").innerHTML = `${esc(d.source)} · waktu UTC · posisi strategi saat ini: ${pos} · <span style="color:#4ea1ff">EMA ${esc($("c-fast").value)}</span> <span class="acc">EMA ${esc($("c-slow").value)}</span> <span style="color:#b388ff">EMA ${esc($("c-trend").value)}</span>`;
  } catch (e) { $("c-info").innerHTML = `<span class="err">${esc(e.message)}</span>`; }
}
$("c-go").onclick = () => loadChart();
$("c-tf").onchange = () => loadChart();
function chartTimer() { clearInterval(cTimer); if ($("c-auto").checked) cTimer = setInterval(() => $("chart").classList.contains("on") && loadChart(true), 30000); }
$("c-auto").onchange = chartTimer;

// ---------------------------------------------------------------- scanner
async function scan() {
  $("s-tab").innerHTML = '<tr><td class="muted">memindai…</td></tr>';
  try { $("s-tab").innerHTML = sigTable(await api("scan?symbols=" + encodeURIComponent($("s-syms").value))); } catch (e) { fail($("s-tab"), e); }
}
$("s-go").onclick = scan;

// ---------------------------------------------------------------- backtest
const PARAMS = {ema_cross: {fast: 9, slow: 21, trend: 200, long_only: false}, sma_trend: {n: 200}, donchian: {n: 20, long_only: true},
  momentum: {n: 30}, rsi_revert: {n: 14, lo: 30}, hold: {}};
async function btInit() {
  const s = await api("strategies");
  $("b-strat").innerHTML = Object.entries(s).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  $("b-strat").onchange = btParams; btParams();
}
function btParams() {
  const p = PARAMS[$("b-strat").value];
  $("b-params").innerHTML = Object.entries(p).map(([k, v]) => typeof v === "boolean"
    ? `<label><input type="checkbox" data-p="${k}" ${v ? "checked" : ""}> ${k === "long_only" ? "long saja" : k}</label>`
    : `${k} <input type="number" class="n" data-p="${k}" value="${v}">`).join(" ");
}
let btChart;
async function runBt() {
  const params = {};
  document.querySelectorAll("#b-params [data-p]").forEach(i => params[i.dataset.p] = i.type === "checkbox" ? i.checked : Number(i.value));
  $("b-out").innerHTML = '<p class="muted">menghitung…</p>';
  try {
    const r = await api("backtest", {symbol: $("b-sym").value.trim().toUpperCase(), tf: $("b-tf").value, strategy: $("b-strat").value, params,
      bars: Number($("b-bars").value), cost_pct: $("b-cost").value, slip_pct: $("b-slip").value, use_swap: $("b-swap").checked});
    const a = r.all, row = (n, s) => `<tr><td>${n}</td><td>${s.trades ?? "—"}</td><td>${pct(s.total)}</td><td>${pct(s.cagr)}</td><td>${num(s.sharpe)}</td><td>${pct(s.maxdd)}</td><td>${num(s.t)}</td><td>${s.winrate == null ? "—" : num(s.winrate * 100, 1) + "%"}</td><td>${num(s.pf)}</td></tr>`;
    const verdict = a.t == null ? "" : a.t >= 2 && r.first_half.sharpe > 0 && r.second_half.sharpe > 0
      ? `<div class="warn">t-stat ${num(a.t)} dan kedua paruh data positif — <b>ada bukti awal</b>. Tetap uji di akun demo dulu; ingat bias dari mencoba banyak parameter.</div>`
      : `<div class="warn">t-stat ${num(a.t)}${r.second_half.sharpe <= 0 ? ", paruh kedua (out-of-sample) tidak positif" : ""} — <b>belum ada bukti edge</b>. Hasil ini bisa saja kebetulan.</div>`;
    $("b-out").innerHTML = `
      <div class="kpis">${[["Total return", pct(a.total)], ["CAGR", pct(a.cagr)], ["Sharpe", num(a.sharpe)], ["Max drawdown", pct(a.maxdd)],
        ["t-stat", num(a.t)], ["Trade", a.trades ?? "—"], ["Winrate", a.winrate == null ? "—" : num(a.winrate * 100, 1) + "%"], ["Profit factor", num(a.pf)],
        ["Exposure", num(r.exposure * 100, 0) + "%"]].map(([k, v]) => `<div class="kpi"><b>${v}</b><span>${k}</span></div>`).join("")}</div>
      ${verdict}
      <p class="muted">${esc(r.strategy)} · ${esc(r.symbol)} ${esc(r.tf)} · ${esc(r.from.slice(0, 10))} → ${esc(r.to.slice(0, 10))} · data ${esc(r.source)} · biaya: ${esc(r.cost)} · swap ${r.swap ? "dihitung" : "tidak"} · return per 1× notional (tanpa leverage)</p>
      <div class="panel"><h2>Kurva ekuitas <small>oranye = strategi, abu = beli & tahan</small></h2><div id="b-chart" class="chartbox" style="height:340px"></div></div>
      <div class="grid2"><div class="panel"><h2>Uji paruh data (in-sample vs out-of-sample)</h2><table><thead><tr><th>Periode</th><th>Trade</th><th>Total</th><th>CAGR</th><th>Sharpe</th><th>Max DD</th><th>t</th><th>Winrate</th><th>PF</th></tr></thead>
        ${row("Semua", a)}${row("Paruh 1", r.first_half)}${row("Paruh 2", r.second_half)}</table></div>
      <div class="panel"><h2>Per tahun</h2><table>${Object.entries(r.yearly).map(([y, v]) => `<tr><td>${esc(y)}</td><td>${pct(v)}</td></tr>`).join("")}</table></div></div>
      <div class="panel"><h2>Trade terakhir</h2><table>${table([{h: "Masuk", f: t => esc(t.entry.slice(0, 16))}, {h: "Keluar", f: t => esc(t.exit.slice(0, 16))},
        {h: "Arah", f: t => t.side > 0 ? '<span class="up">LONG</span>' : '<span class="dn">SHORT</span>'}, {h: "Harga masuk", f: t => num(t.entry_px, dig(t.entry_px))},
        {h: "Harga keluar", f: t => num(t.exit_px, dig(t.exit_px))}, {h: "Bar", f: t => t.bars}, {h: "Return", f: t => pct(t.ret, 2)}], r.trades.slice().reverse().slice(0, 60))}</table></div>`;
    btChart = LightweightCharts.createChart($("b-chart"), chartOpts);
    btChart.addLineSeries({color: "#7d8896", lineWidth: 1}).setData(r.equity.map(e => ({time: e[0], value: e[2]})));
    btChart.addLineSeries({color: "#ff9f1c", lineWidth: 2}).setData(r.equity.map(e => ({time: e[0], value: e[1]})));
    btChart.timeScale().fitContent();
  } catch (e) { fail($("b-out"), e); }
}
$("b-go").onclick = runBt;

// ---------------------------------------------------------------- analitik
async function ana() {
  $("a-out").innerHTML = '<p class="muted">menghitung…</p>';
  try {
    const r = await api(`analytics?symbols=${encodeURIComponent($("a-syms").value)}&days=${$("a-days").value}`);
    const per = Object.entries(r.per_symbol), p = r.portfolio;
    const color = v => v == null ? "" : `background:${v >= 0 ? `rgba(38,166,154,${Math.abs(v) * .6})` : `rgba(239,83,80,${Math.abs(v) * .6})`}`;
    $("a-out").innerHTML = `<p class="muted">Data harian ${esc(r.from)} → ${esc(r.to)} (${r.days} hari bersama). VaR 95% = rugi harian yang hanya terlampaui 5% hari.</p>
      <div class="panel"><h2>Per simbol</h2><table>${table([{h: "Simbol", f: x => `<b>${esc(x[0])}</b>`}, {h: "Return", f: x => pct(x[1].ret)},
        {h: "Volatilitas/thn", f: x => num(x[1].vol * 100, 1) + "%"}, {h: "Sharpe", f: x => num(x[1].sharpe)}, {h: "Max DD", f: x => pct(x[1].maxdd)},
        {h: "VaR 95% harian", f: x => num(x[1].var95 * 100, 2) + "%"}, {h: "CVaR 95%", f: x => num(x[1].cvar95 * 100, 2) + "%"},
        {h: "Hari terbaik", f: x => pct(x[1].best, 2)}, {h: "Hari terburuk", f: x => pct(x[1].worst, 2)}], per)}</table></div>
      <div class="grid2"><div class="panel"><h2>Korelasi return harian</h2><table><tr><th></th>${r.symbols.map(s => `<th>${esc(s)}</th>`).join("")}</tr>
        ${r.corr.map((row, i) => `<tr><td><b>${esc(r.symbols[i])}</b></td>${row.map(v => `<td style="${color(v)}">${num(v)}</td>`).join("")}</tr>`).join("")}</table></div>
      <div class="panel"><h2>Portofolio bobot sama</h2><table>
        <tr><td>Return</td><td>${pct(p.ret)}</td></tr><tr><td>Volatilitas/thn</td><td>${num(p.vol * 100, 1)}%</td></tr>
        <tr><td>Sharpe</td><td>${num(p.sharpe)}</td></tr><tr><td>Max drawdown</td><td>${pct(p.maxdd)}</td></tr>
        <tr><td>VaR 95% harian (historis)</td><td>${num(p.var95 * 100, 2)}%</td></tr><tr><td>VaR 95% harian (normal)</td><td>${num(p.var95_param * 100, 2)}%</td></tr></table>
        <p class="muted">Korelasi tinggi (mis. BTC–ETH) berarti diversifikasinya kecil: risiko 1% di masing-masing ≈ risiko ~2% sekaligus.</p></div></div>`;
  } catch (e) { fail($("a-out"), e); }
}
$("a-go").onclick = ana;

// ---------------------------------------------------------------- kalkulator
$("r-px").onclick = async () => {
  try { const w = await api("watchlist?symbols=" + encodeURIComponent($("r-sym").value)); $("r-entry").value = w[0].ask; } catch (e) { fail($("r-out"), e); }
};
$("r-go").onclick = async () => {
  try {
    const r = await api("risk", {symbol: $("r-sym").value.trim().toUpperCase(), balance: $("r-bal").value, risk_pct: $("r-pct").value,
      entry: $("r-entry").value, stop: $("r-sl").value, target: $("r-tp").value});
    $("r-out").innerHTML = `<div class="kpis"><div class="kpi"><b class="acc">${num(r.lot, 2)} lot</b><span>${esc(r.side)} ${esc(r.symbol)}</span></div>
      <div class="kpi"><b>$${num(r.actual_risk_usd)}</b><span>risiko sebenarnya (target $${num(r.risk_usd)})</span></div>
      ${r.rr != null ? `<div class="kpi"><b>1 : ${num(r.rr)}</b><span>risk/reward</span></div><div class="kpi"><b>${num(r.breakeven_winrate * 100, 1)}%</b><span>winrate impas</span></div>` : ""}</div>
      ${r.too_small ? `<div class="warn">Lot hitungan (${num(r.lot_raw, 4)}) di bawah lot minimum ${r.min_lot}. Dengan lot minimum risikonya lebih besar dari target — perkecil jarak SL atau lewati trade ini.</div>` : ""}
      <table><tr><td>Jarak stop</td><td>${num(r.stop_dist, 5)}</td></tr><tr><td>Rugi per 1 lot di SL</td><td>$${num(r.loss_per_lot)}</td></tr>
      ${r.profit_usd != null ? `<tr><td>Profit di TP</td><td>$${num(r.profit_usd)}</td></tr>` : ""}
      <tr><td>Biaya spread sekarang</td><td>$${num(r.spread_cost)} (spread ${num(r.spread, 5)})</td></tr>
      <tr><td>Swap per malam</td><td>${sgn(r.swap_per_night)}</td></tr><tr><td>Nilai posisi (notional)</td><td>$${num(r.notional, 0)}</td></tr>
      <tr><td>Harga bid / ask</td><td>${num(r.bid, dig(r.bid))} / ${num(r.ask, dig(r.ask))}</td></tr>
      <tr><td>Spesifikasi</td><td>${esc(r.spec_source)}</td></tr></table>`;
  } catch (e) { fail($("r-out"), e); }
};

// ---------------------------------------------------------------- berita, kalender, makro
function newsHtml(items) {
  return items.map(i => `<div class="item"><a href="${esc(i.link)}" target="_blank" rel="noopener noreferrer">${esc(i.title)}</a>
    <div class="meta">${esc(i.source)} · ${dt(i.time)}</div></div>`).join("") || '<p class="muted">Tidak ada berita.</p>';
}
async function news() {
  $("n-out").innerHTML = '<p class="muted">memuat…</p>';
  try { $("n-out").innerHTML = newsHtml(await api("news?q=" + encodeURIComponent($("n-q").value))); } catch (e) { fail($("n-out"), e); }
}
$("n-go").onclick = news; $("n-q").onkeydown = e => e.key === "Enter" && news();

let CAL = [];
async function cal() {
  try { CAL = await api("calendar"); calRender(); } catch (e) { fail($("k-tab"), e); }
}
function calRender() {
  const imp = $("k-imp").value, cty = $("k-cty").value, now = Date.now() / 1000;
  const rows = CAL.filter(e => (!imp || e.impact === imp) && (!cty || e.country === cty));
  $("k-tab").innerHTML = table([{h: "Waktu", f: e => `<span class="${e.time < now ? "muted" : ""}">${dt(e.time)}</span>`}, {h: "Mata uang", f: e => esc(e.country)},
    {h: "Dampak", f: e => `<span class="imp-${esc(e.impact)}">${esc(e.impact)}</span>`}, {h: "Peristiwa", l: 1, f: e => esc(e.title)},
    {h: "Aktual", f: e => `<b>${esc(e.actual)}</b>`}, {h: "Perkiraan", f: e => esc(e.forecast)}, {h: "Sebelumnya", f: e => esc(e.previous)}], rows);
}
$("k-imp").onchange = calRender; $("k-cty").onchange = calRender;

let mChart, mSeries;
async function macro() {
  try {
    const rows = await api("macro_summary");
    $("m-tab").innerHTML = table([{h: "Indikator", l: 1, f: r => esc(r.name)}, {h: "Terakhir", f: r => r.error ? "—" : num(r.last, 2)},
      {h: "Sebelumnya", f: r => num(r.prev, 2)}, {h: "1 thn lalu", f: r => num(r.year_ago, 2)},
      {h: "Tanggal", f: r => r.date ? new Date(r.date * 1000).toISOString().slice(0, 10) : ""}], rows, {click: true});
    $("m-tab").querySelectorAll("tr.click").forEach(tr => tr.onclick = () => macroChart(rows[tr.dataset.i].id));
    macroChart("DFII10");
  } catch (e) { fail($("m-tab"), e); }
}
async function macroChart(id) {
  const d = await api("macro?id=" + id);
  $("m-title").textContent = d.name;
  if (!mChart) { mChart = LightweightCharts.createChart($("m-chart"), {...chartOpts, timeScale: {...chartOpts.timeScale, timeVisible: false}}); mSeries = mChart.addLineSeries({color: "#ff9f1c", lineWidth: 2}); }
  mSeries.setData(d.points.map(p => ({time: p[0], value: p[1]})));
  mChart.timeScale().fitContent();
}

// ---------------------------------------------------------------- riset saham
const LBL = {longName: "Nama", sector: "Sektor", industry: "Industri", country: "Negara", currency: "Mata uang", marketCap: "Kapitalisasi pasar",
  currentPrice: "Harga", trailingPE: "P/E", forwardPE: "P/E forward", priceToBook: "P/B", pegRatio: "PEG", dividendYield: "Dividend yield",
  returnOnEquity: "ROE", returnOnAssets: "ROA", profitMargins: "Margin laba", operatingMargins: "Margin operasi", revenueGrowth: "Pertumbuhan pendapatan",
  earningsGrowth: "Pertumbuhan laba", debtToEquity: "Utang/ekuitas", currentRatio: "Current ratio", freeCashflow: "Free cash flow",
  totalRevenue: "Pendapatan", netIncomeToCommon: "Laba bersih", beta: "Beta", fiftyTwoWeekHigh: "Tertinggi 52 mgg", fiftyTwoWeekLow: "Terendah 52 mgg",
  targetMeanPrice: "Target analis (rata-rata)", recommendationKey: "Rekomendasi analis", numberOfAnalystOpinions: "Jumlah analis"};
const RATIO = ["returnOnEquity", "returnOnAssets", "profitMargins", "operatingMargins", "revenueGrowth", "earningsGrowth"];
const big = x => Math.abs(x) >= 1e12 ? num(x / 1e12) + " T" : Math.abs(x) >= 1e9 ? num(x / 1e9) + " M" : Math.abs(x) >= 1e6 ? num(x / 1e6) + " jt" : num(x);
let eChart;
async function equity() {
  $("e-out").innerHTML = '<p class="muted">memuat…</p>';
  try {
    const r = await api("equity?ticker=" + encodeURIComponent($("e-t").value.trim()));
    const fmt = (k, v) => typeof v === "string" ? esc(v) : RATIO.includes(k) ? pct(v) : k === "dividendYield" ? num(v, 2) + "%" : Math.abs(v) >= 1e6 ? big(v) : num(v);
    const fin = Object.entries(r.financials);
    $("e-out").innerHTML = `<div class="grid2"><div class="panel"><h2>${esc(r.info.longName || r.ticker)}</h2><table>
      ${Object.entries(LBL).filter(([k]) => r.info[k] != null).map(([k, l]) => `<tr><td>${l}</td><td>${fmt(k, r.info[k])}</td></tr>`).join("")}</table></div>
      <div><div class="panel"><h2>Harga 2 tahun</h2><div id="e-chart" class="chartbox" style="height:300px"></div></div>
      ${fin.length ? `<div class="panel"><h2>Laporan laba rugi tahunan</h2><table><tr><th></th>${Object.keys(fin[0][1]).map(y => `<th>${esc(y.slice(0, 4))}</th>`).join("")}</tr>
        ${fin.map(([k, v]) => `<tr><td>${esc(k)}</td>${Object.values(v).map(x => `<td>${x == null ? "—" : Math.abs(x) >= 1e6 ? big(x) : num(x)}</td>`).join("")}</tr>`).join("")}</table></div>` : ""}</div></div>
      ${r.info.longBusinessSummary ? `<div class="panel"><h2>Profil</h2><p>${esc(r.info.longBusinessSummary)}</p></div>` : ""}`;
    eChart = LightweightCharts.createChart($("e-chart"), {...chartOpts, timeScale: {...chartOpts.timeScale, timeVisible: false}});
    eChart.addAreaSeries({lineColor: "#ff9f1c", topColor: "rgba(255,159,28,.25)", bottomColor: "rgba(255,159,28,0)"}).setData(r.prices.map(p => ({time: p[0], value: p[1]})));
    eChart.timeScale().fitContent();
  } catch (e) { fail($("e-out"), e); }
}
$("e-go").onclick = equity; $("e-t").onkeydown = e => e.key === "Enter" && equity();

// ---------------------------------------------------------------- paper trading
function paperRender(s) {
  const st = s.stats;
  $("p-out").innerHTML = `<div class="kpis"><div class="kpi"><b>$${num(s.equity)}</b><span>ekuitas</span></div><div class="kpi"><b>$${num(s.balance)}</b><span>saldo (modal awal $${num(s.start, 0)})</span></div>
    <div class="kpi"><b>${sgn(s.floating)}</b><span>floating</span></div><div class="kpi"><b>${st.n || 0}</b><span>trade selesai</span></div>
    <div class="kpi"><b>${st.winrate == null ? "—" : num(st.winrate * 100, 1) + "%"}</b><span>winrate</span></div><div class="kpi"><b>${num(st.pf)}</b><span>profit factor</span></div></div>
    <div class="panel"><h2>Posisi terbuka</h2><table>${table([{h: "#", f: p => p.id}, {h: "Simbol", f: p => esc(p.symbol)}, {h: "Arah", f: p => p.side > 0 ? '<span class="up">BUY</span>' : '<span class="dn">SELL</span>'},
      {h: "Lot", f: p => num(p.lot)}, {h: "Entry", f: p => num(p.entry, dig(p.entry))}, {h: "Harga", f: p => num(p.price, dig(p.entry))}, {h: "SL", f: p => p.sl ?? "—"}, {h: "TP", f: p => p.tp ?? "—"},
      {h: "P/L $", f: p => sgn(p.pnl)}, {h: "", f: p => `<button data-close="${p.id}">Tutup</button>`}], s.positions)}</table></div>
    <div class="panel"><h2>Riwayat</h2><table>${table([{h: "Ditutup", f: h => dt(h.closed)}, {h: "Simbol", f: h => esc(h.symbol)}, {h: "Arah", f: h => h.side > 0 ? "BUY" : "SELL"},
      {h: "Lot", f: h => num(h.lot)}, {h: "Entry", f: h => num(h.entry, dig(h.entry))}, {h: "Exit", f: h => num(h.exit, dig(h.exit))}, {h: "Alasan", f: h => esc(h.reason)}, {h: "P/L $", f: h => sgn(h.pnl)}], s.history.slice().reverse())}</table></div>`;
  $("p-out").querySelectorAll("[data-close]").forEach(b => b.onclick = async () => paperRender(await api("paper/close", {id: Number(b.dataset.close)})));
}
async function paper() { try { paperRender(await api("paper")); } catch (e) { fail($("p-out"), e); } }
const openP = side => async () => {
  try { paperRender(await api("paper/open", {symbol: $("p-sym").value.trim().toUpperCase(), side, lot: Number($("p-lot").value),
    sl: $("p-sl").value ? Number($("p-sl").value) : null, tp: $("p-tp").value ? Number($("p-tp").value) : null})); } catch (e) { alert(e.message); }
};
$("p-buy").onclick = openP(1); $("p-sell").onclick = openP(-1);
$("p-reset").onclick = async () => { if (confirm("Hapus semua posisi & riwayat paper trading?")) paperRender(await api("paper/reset", {})); };
setInterval(() => $("paper").classList.contains("on") && paper(), 10000);

// ---------------------------------------------------------------- jurnal
let jChart;
function journalRender(j) {
  const s = j.stats, grp = (title, g) => `<div class="panel"><h2>${title}</h2><table>${table([{h: "", f: x => esc(x[0])}, {h: "Trade", f: x => x[1].n},
    {h: "Net $", f: x => sgn(x[1].net)}, {h: "Winrate", f: x => num(x[1].winrate * 100, 1) + "%"}, {h: "PF", f: x => num(x[1].pf)}, {h: "Ekspektasi $", f: x => sgn(x[1].expectancy)}], Object.entries(g))}</table></div>`;
  $("j-out").innerHTML = `<div class="kpis">${[["Trade", s.n], ["Net P/L", sgn(s.net)], ["Winrate", s.winrate == null ? "—" : num(s.winrate * 100, 1) + "%"], ["Profit factor", num(s.pf)],
    ["Rata-rata menang", sgn(s.avg_win)], ["Rata-rata kalah", sgn(s.avg_loss)], ["Ekspektasi/trade", sgn(s.expectancy)], ["Max drawdown $", sgn(s.max_dd)], ["t-stat", num(s.t)]]
    .map(([k, v]) => `<div class="kpi"><b>${v ?? "—"}</b><span>${k}</span></div>`).join("")}</div>
    ${s.n && s.n < 30 ? `<div class="warn">Baru ${s.n} trade — butuh minimal ~30–50 trade sebelum statistik ini berarti.</div>` : ""}
    <div class="panel"><h2>Kurva P/L kumulatif</h2><div id="j-chart" class="chartbox" style="height:240px"></div></div>
    <div class="grid2">${grp("Per setup", j.by_setup)}${grp("Per simbol", j.by_symbol)}</div>
    <div class="panel"><h2>Semua trade</h2><table>${table([{h: "Tanggal", f: r => esc(r.date)}, {h: "Simbol", f: r => esc(r.symbol)}, {h: "Arah", f: r => esc(r.side)}, {h: "Lot", f: r => num(r.lot)},
      {h: "Entry", f: r => num(r.entry, dig(r.entry || 1))}, {h: "Exit", f: r => num(r.exit, dig(r.exit || 1))}, {h: "P/L $", f: r => sgn(r.pnl)}, {h: "Setup", f: r => esc(r.setup)},
      {h: "Catatan", l: 1, f: r => esc(r.notes)}, {h: "", f: r => `<button data-del="${r.id}" class="ghost">hapus</button>`}], j.rows.slice().reverse())}</table></div>`;
  $("j-out").querySelectorAll("[data-del]").forEach(b => b.onclick = async () => { if (confirm("Hapus trade ini?")) journalRender(await api("journal/delete", {id: Number(b.dataset.del)})); });
  if (s.curve && s.curve.length) {
    jChart = LightweightCharts.createChart($("j-chart"), {...chartOpts, timeScale: {visible: false}});
    jChart.addLineSeries({color: "#ff9f1c", lineWidth: 2}).setData(s.curve.map((v, i) => ({time: i + 1, value: v})));
    jChart.timeScale().fitContent();
  }
}
async function journal() { try { journalRender(await api("journal")); } catch (e) { fail($("j-out"), e); } }
$("j-date").valueAsDate = new Date();
$("j-add").onclick = async () => {
  const v = id => $(id).value, n = id => $(id).value === "" ? null : Number($(id).value);
  if ($("j-pnl").value === "") return alert("Isi P/L dalam $");
  try { journalRender(await api("journal/add", {date: v("j-date"), symbol: v("j-sym").toUpperCase(), side: v("j-side"), lot: n("j-lot"), entry: n("j-entry"),
    exit: n("j-exit"), pnl: n("j-pnl"), setup: v("j-setup"), notes: v("j-notes")})); ["j-lot", "j-entry", "j-exit", "j-pnl", "j-notes"].forEach(i => $(i).value = ""); } catch (e) { alert(e.message); }
};

// ---------------------------------------------------------------- mulai
const loaders = {dash, chart: () => { loadChart(); chartTimer(); }, scan, bt: btInit, ana, news, cal, macro, eq: equity, paper, journal};
status().then(() => {
  let t = "dash";
  try { t = location.hash.slice(1) || localStorage.getItem("qlt-tab") || "dash"; } catch (e) {}
  show(document.getElementById(t) ? t : "dash");
});
setInterval(() => { if ($("dash").classList.contains("on")) dash(); }, 60000);
setInterval(status, 60000);
