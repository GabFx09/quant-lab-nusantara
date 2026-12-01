"use strict";
// Modul tambahan: watchlist, PERF, MC, PORT, MULTI, CS. Memakai helper dari app.js.

// ============================================================ watchlist
async function wlEdit(op, sym) {
  sym = sym.trim().toUpperCase(); if (!sym) return;
  const w = WATCH.filter(x => x !== sym);
  if (op === "add") w.push(sym);
  try { await api("watchlist/set", {symbols: w}); toast(`Watchlist: ${op === "add" ? "tambah" : "hapus"} ${sym}`); await status(); await pollWatch(); }
  catch (e) { toast(e.message); }
}
$("wl-add").onkeydown = e => { if (e.key === "Enter") { wlEdit("add", $("wl-add").value); $("wl-add").value = ""; } };

// ============================================================ PERF — analisis trading saya
let PERFD;
function grpTable(el, rows, label, fmtK = k => esc(k)) {
  const mx = Math.max(...rows.map(r => Math.abs(r.net || 0)), 1);
  tbl(el, [{h: label, f: r => `<span class="amb">${fmtK(r.k)}</span>`, v: r => r.k}, {h: "Trade", f: r => r.n, v: r => r.n},
    {h: "Net $", f: r => `<div style="min-width:150px">${hbar(r.net, mx, sgn(r.net))}</div>`, v: r => r.net},
    {h: "Win", f: r => num(r.winrate * 100, 0) + "%", v: r => r.winrate}, {h: "Rata $", f: r => sgn(r.avg), v: r => r.avg}, {h: "PF", f: r => num(r.pf), v: r => r.pf}], rows);
}
async function PERF(arg, first) {
  if (!first && !arg.reload) return;
  busy($("pf-out"));
  try {
    const r = PERFD = await api("perf?days=" + $("pf-days").value);
    if (!r.summary) { $("pf-out").innerHTML = '<p class="dim">Belum ada trade tertutup pada periode ini.</p>'; return; }
    const s = r.summary, rv = r.revenge;
    $("pf-out").innerHTML = kpis([["Trade", s.n], ["Net P/L", sgn(s.net)], ["Winrate", num(s.winrate * 100, 1) + "%"], ["Profit factor", num(s.pf)],
      ["Rata menang", sgn(s.avg_win)], ["Rata kalah", sgn(s.avg_loss)], ["Payoff (W/L)", num(s.payoff)], ["Ekspektasi/trade", sgn(s.expectancy)],
      ["Max DD $", sgn(s.max_dd)], ["Rugi beruntun", s.loss_streak], ["Rata lama posisi", num(s.avg_hold_min, 1) + " mnt"], ["Hari trading", s.trading_days],
      ["Komisi+swap", sgn(s.costs)], ["t-stat", num(s.t)]]) +
      `<p class="dim">${dt(s.from)} → ${dt(s.to)} · dengan payoff ${num(s.payoff)} Anda butuh winrate ≥ ${s.payoff ? num(100 / (1 + s.payoff), 1) + "%" : "—"} untuk impas (sekarang ${num(s.winrate * 100, 1)}%). Spread sudah termasuk dalam harga, jadi tidak muncul di kolom biaya.</p>
      ${r.leaks.length ? `<div class="pn"><div class="ph"><h3>Kebocoran terbesar</h3><span class="sub">kelompok ≥10 trade dengan rugi bersih terbesar</span></div><div class="pb flush"><table>
        <tr><th>Kelompok</th><th class="l">Kondisi</th><th>Trade</th><th>Net $</th><th>Winrate</th></tr>
        ${r.leaks.map(l => `<tr><td class="amb">${esc(l.group)}</td><td class="l wh">${esc(l.k)}</td><td>${l.n}</td><td>${sgn(l.net)}</td><td>${num(l.winrate * 100, 0)}%</td></tr>`).join("")}</table></div></div>` : ""}
      <div class="grid g2">
        <div class="pn"><div class="ph"><h3>Kurva P/L kumulatif</h3></div><div class="pb flush"><div id="pf-curve" class="chart mid" style="height:300px"></div></div></div>
        <div><div class="pn"><div class="ph"><h3>Perilaku</h3></div><div class="pb"><table><tbody>
          <tr><td class="amb">Masuk ≤15 mnt setelah rugi</td><td>${rv.n} trade · rata ${sgn(rv.avg)} · win ${rv.winrate == null ? "—" : num(rv.winrate * 100, 0) + "%"}</td></tr>
          <tr><td class="amb">Trade lainnya</td><td>${rv.n_other} trade · rata ${sgn(rv.avg_other)}</td></tr></tbody></table>
          <table style="margin-top:6px"><tr><th>Trade per hari</th><th>Hari</th><th>Net $</th><th>Rata/hari</th><th>Hari hijau</th></tr>
          ${r.overtrade.map(o => `<tr><td class="amb">${esc(o.k)}</td><td>${o.days}</td><td>${sgn(o.net)}</td><td>${sgn(o.avg_day)}</td><td>${num(o.green_days * 100, 0)}%</td></tr>`).join("")}</table></div></div>
        <div class="pn"><div class="ph"><h3>Lama posisi</h3></div><div class="pb flush"><table id="pf-hold"></table></div></div></div>
      </div>
      <div class="grid g3">
        <div class="pn"><div class="ph"><h3>Per simbol</h3></div><div class="pb flush"><table id="pf-sym"></table></div></div>
        <div class="pn"><div class="ph"><h3>Per jam masuk (WIB)</h3></div><div class="pb flush scroll"><table id="pf-hour"></table></div></div>
        <div><div class="pn"><div class="ph"><h3>Per hari</h3></div><div class="pb flush"><table id="pf-wd"></table></div></div>
          <div class="pn"><div class="ph"><h3>Arah</h3></div><div class="pb flush"><table id="pf-side"></table></div></div>
          <div class="pn"><div class="ph"><h3>Ukuran lot</h3></div><div class="pb flush"><table id="pf-lot"></table></div></div></div>
      </div>`;
    grpTable($("pf-sym"), r.by_symbol, "Simbol"); grpTable($("pf-hour"), r.by_hour, "Jam", k => String(k).padStart(2, "0") + ":00");
    grpTable($("pf-wd"), r.by_weekday, "Hari"); grpTable($("pf-side"), r.by_side, "Arah"); grpTable($("pf-lot"), r.by_lot, "Lot"); grpTable($("pf-hold"), r.by_hold, "Lama");
    const c = mkChart($("pf-curve"));
    let lastT = 0;
    const pts = r.curve.map(([t, v]) => { t = Math.max(t, lastT + 1); lastT = t; return {time: t, value: v}; });
    c.addAreaSeries({lineColor: "#ffa500", topColor: "rgba(255,165,0,.2)", bottomColor: "rgba(255,165,0,0)", lineWidth: 2}).setData(pts);
    c.timeScale().fitContent();
  } catch (e) { fail($("pf-out"), e); }
}
$("pf-go").onclick = () => PERF({reload: true});

// ============================================================ MC — Monte Carlo
async function runMC() {
  busy($("mc-out"));
  try {
    const r = await api("montecarlo", {winrate: $("mc-wr").value, rr: $("mc-rr").value, risk_pct: $("mc-risk").value, n_trades: $("mc-n").value,
      start: $("mc-start").value, ruin_pct: $("mc-ruin").value, compounding: $("mc-comp").checked});
    const F = r.final, pos = r.expectancy_r > 0.005, flat = Math.abs(r.expectancy_r) <= 0.005;
    $("mc-out").innerHTML = kpis([["Ekspektasi / trade", `<span class="${cls(r.expectancy_r)}">${num(r.expectancy_r, 3)} R</span>`], ["Winrate impas", num(r.breakeven_winrate * 100, 1) + "%"],
      ["Peluang untung", num(r.prob_profit * 100, 1) + "%"], [`Peluang turun ${r.ruin_pct}%`, `<span class="${r.prob_ruin > .05 ? "dn" : ""}">${num(r.prob_ruin * 100, 1)}%</span>`],
      ["Saldo akhir median", "$" + num(F.p50, 0)], ["5% terburuk", "$" + num(F.p5, 0)], ["5% terbaik", "$" + num(F.p95, 0)],
      ["Max DD median", pct(r.maxdd.p50)], ["Max DD (95%)", pct(r.maxdd.p95)], ["Rugi beruntun median", r.loss_streak.p50], ["Rugi beruntun (95%)", r.loss_streak.p95]]) +
      `<div class="note ${pos ? "good" : "bad"}">${flat ? `Ekspektasi ≈ 0: sistem ini <b>impas sebelum biaya</b>; setelah spread/komisi hasilnya negatif.` : pos ? `Ekspektasi positif ${num(r.expectancy_r, 3)}R per trade. Tetap siap mental untuk drawdown ${pct(r.maxdd.p95)} dan ${r.loss_streak.p95} rugi beruntun — itu wajar terjadi.`
        : `Ekspektasi <b>negatif</b>: dengan R ${esc($("mc-rr").value)} butuh winrate minimal ${num(r.breakeven_winrate * 100, 1)}%. Manajemen risiko tidak bisa membuat sistem ini untung — hanya memperlambat rugi.`}</div>
      <div class="pn"><div class="ph"><h3>Jalur saldo</h3><span class="sub">40 contoh jalur · putih = median · putus-putus = 5% terburuk & 5% terbaik</span></div><div class="pb flush"><div id="mc-chart" class="chart" style="height:440px"></div></div></div>`;
    const c = mkChart($("mc-chart"), {timeScale: {timeVisible: false}, localization: {timeFormatter: t => "trade " + t}});
    c.applyOptions({timeScale: {tickMarkFormatter: t => String(t)}});
    const step = Math.max(1, Math.floor(r.n_trades / 200));
    const toS = arr => arr.map((v, i) => ({time: i * step + 1, value: v}));
    r.paths.forEach(p => c.addLineSeries({color: "rgba(255,165,0,.18)", lineWidth: 1, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false}).setData(toS(p)));
    c.addLineSeries({color: "#ff4d4d", lineWidth: 1, lineStyle: 2, priceLineVisible: false}).setData(toS(r.bands["5"]));
    c.addLineSeries({color: "#3ddc84", lineWidth: 1, lineStyle: 2, priceLineVisible: false}).setData(toS(r.bands["95"]));
    const med = c.addLineSeries({color: "#fff", lineWidth: 2, priceLineVisible: false});
    med.setData(toS(r.bands["50"]));
    med.createPriceLine({price: r.start, color: "#666", lineStyle: 1, axisLabelVisible: true, title: "modal"});
    c.timeScale().fitContent();
  } catch (e) { fail($("mc-out"), e); }
}
$("mc-go").onclick = runMC;
$("mc-mine").onclick = async () => {
  try {
    const r = PERFD || await api("perf?days=365"); PERFD = r;
    if (!r.summary) return toast("Belum ada riwayat trade");
    $("mc-wr").value = (r.summary.winrate * 100).toFixed(1); $("mc-rr").value = (r.summary.payoff || 1).toFixed(2); runMC();
  } catch (e) { toast(e.message); }
};
function MC(arg, first) { if (first) runMC(); }

// ============================================================ PORT — backtest portofolio
async function runPort() {
  busy($("po-out"));
  const k = $("po-strat").value;
  try {
    const r = await api("portfolio", {symbols: $("po-syms").value.split(",").map(x => x.trim()).filter(Boolean), tf: $("po-tf").value, strategy: k,
      params: PARAMS[k], start: $("po-start").value, use_swap: $("po-swap").checked, size: Number($("po-size").value) || 1});
    const a = r.all, A = r.first_half, B = r.second_half, good = a.t >= 2 && A.sharpe > 0 && B.sharpe > 0;
    const row = (n, s) => `<tr><td class="amb">${n}</td><td>${pct(s.total)}</td><td>${pct(s.cagr)}</td><td>${num(s.sharpe)}</td><td>${pct(s.maxdd)}</td><td>${num(s.t)}</td></tr>`;
    $("po-out").innerHTML = kpis([["Total", pct(a.total)], ["CAGR", pct(a.cagr)], ["Sharpe", num(a.sharpe)], ["Max DD", pct(a.maxdd)], ["t-stat", num(a.t)], ["Volatilitas/thn", pct(a.vol)]]) +
      `<div class="note ${good ? "good" : "bad"}">${good ? "Portofolio positif di kedua paruh data dengan t ≥ 2 — <b>bukti awal</b> edge." : "Belum memenuhi syarat bukti (t ≥ 2 dan kedua paruh positif)."}</div>
      <p class="dim">${esc(r.strategy)} · ${esc(r.tf)} · ${esc(r.from.slice(0, 10))} → ${esc(r.to.slice(0, 10))} · ${esc(r.source)}</p>
      <div class="grid g32"><div class="pn"><div class="ph"><h3>Ekuitas portofolio (oranye tebal) vs komponen</h3><span class="sub">skala log</span></div><div class="pb flush"><div id="po-chart" class="chart mid" style="height:380px"></div><div id="po-dd" class="chart sm" style="height:100px"></div></div></div>
      <div><div class="pn"><div class="ph"><h3>Paruh data</h3></div><div class="pb flush"><table><tr><th></th><th>Total</th><th>CAGR</th><th>Sharpe</th><th>DD</th><th>t</th></tr>${row("Semua", a)}${row("Paruh 1", A)}${row("Paruh 2", B)}</table></div></div>
        <div class="pn"><div class="ph"><h3>Per simbol</h3></div><div class="pb flush"><table><tr><th></th><th>CAGR</th><th>Sharpe</th><th>DD</th><th>t</th></tr>
          ${Object.entries(r.per_symbol).map(([s, x]) => x.error ? `<tr><td class="amb">${esc(s)}</td><td colspan="4" class="err">${esc(x.error)}</td></tr>` : `<tr><td class="amb">${esc(s)}</td><td>${pct(x.cagr)}</td><td>${num(x.sharpe)}</td><td>${pct(x.maxdd)}</td><td>${num(x.t)}</td></tr>`).join("")}</table></div></div>
        <div class="pn"><div class="ph"><h3>Korelasi return strategi</h3></div><div class="pb flush"><table><tr><th></th>${r.corr.symbols.map(s => `<th>${esc(s)}</th>`).join("")}</tr>
          ${r.corr.m.map((row, i) => `<tr><td class="amb">${esc(r.corr.symbols[i])}</td>${row.map(v => `<td style="${heat(v)};text-align:center">${num(v)}</td>`).join("")}</tr>`).join("")}</table></div></div>
        <div class="pn"><div class="ph"><h3>Per tahun</h3></div><div class="pb flush"><table>${Object.entries(r.yearly).map(([y, v]) => `<tr><td class="amb">${y}</td><td style="${heat(v, .5)}">${pct(v)}</td></tr>`).join("")}</table></div></div></div></div>`;
    const c = mkChart($("po-chart"), {rightPriceScale: {mode: 1, borderColor: "#262626"}});
    const COL = ["#4fc3f7", "#c77dff", "#3ddc84", "#ff4d4d", "#ffee58", "#26c6da"];
    Object.entries(r.components).forEach(([s, v], i) => c.addLineSeries({color: COL[i % COL.length], lineWidth: 1, priceLineVisible: false, title: s}).setData(v.map((x, j) => ({time: r.time[j], value: x}))));
    c.addLineSeries({color: "#ffa500", lineWidth: 3, priceLineVisible: false, title: "PORT"}).setData(r.equity.map((x, j) => ({time: r.time[j], value: x})));
    c.timeScale().fitContent();
    const d = mkChart($("po-dd"), {timeScale: {visible: false}});
    d.addAreaSeries({lineColor: "#ff4d4d", topColor: "rgba(255,77,77,0)", bottomColor: "rgba(255,77,77,.4)", lineWidth: 1}).setData(r.dd.map((x, j) => ({time: r.time[j], value: x * 100})));
    d.timeScale().fitContent();
    c.timeScale().subscribeVisibleLogicalRangeChange(x => x && d.timeScale().setVisibleLogicalRange(x));
  } catch (e) { fail($("po-out"), e); }
}
$("po-go").onclick = runPort;
async function PORT(arg, first) {
  if (!first) return;
  const s = await api("strategies");
  $("po-strat").innerHTML = Object.entries(s).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("");
  runPort();
}

// ============================================================ MULTI — 4 grafik
const MU = [["XAUUSD", "H1"], ["BTCUSD", "H4"], ["ETHUSD", "H4"], ["EURUSD", "H1"]];
let muCharts = [], muSeq = 0, muManual = 0;
function muInit() {
  try { const sv = JSON.parse(localStorage.getItem("qlt-multi") || "null"); if (Array.isArray(sv) && sv.length === 4) sv.forEach((x, i) => { MU[i] = x; }); } catch (e) {}
  $("mu-ctl").innerHTML = MU.map(([s, t], i) => `<input class="sym" id="mu-s${i}" value="${esc(s)}" list="symlist" style="width:80px"><select id="mu-t${i}">${TFS.map(x => `<option ${x === t ? "selected" : ""}>${x}</option>`).join("")}</select>`).join(" ");
  $("mu-grid").innerHTML = MU.map((_, i) => `<div class="pn"><div class="ph"><h3 id="mu-h${i}" title="klik dua kali untuk grafik penuh" style="cursor:pointer"></h3><span class="sub" id="mu-p${i}"></span><span class="code">GP</span></div><div class="pb flush"><div id="mu-c${i}" class="chart mid" style="height:340px"></div></div></div>`).join("");
  const pad = DRAW.pad("MULTI", $("mu-draw"));
  muCharts = MU.map((_, i) => {
    const c = mkChart($("mu-c" + i));
    const L = (color, w) => c.addLineSeries({color, lineWidth: w, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false});
    const k = c.addCandlestickSeries({upColor: "#3ddc84", downColor: "#ff4d4d", borderVisible: false, wickUpColor: "#3ddc84", wickDownColor: "#ff4d4d"});
    return {c, k, draw: DRAW.lwc(pad, $("mu-c" + i), c, k),
      e1: L("#4fc3f7", 1), e2: L("#ffa500", 1), e3: L("#c77dff", 2), key: ""};
  });
  MU.forEach((_, i) => { $("mu-h" + i).ondblclick = () => go("GP", {sym: $("mu-s" + i).value.trim().toUpperCase(), tf: $("mu-t" + i).value}); });
}
async function muLoad(auto) {                        // auto = penyegaran berkala: jangan membaca kotak yang sedang diketik
  if (auto !== true) {
    MU.forEach((_, i) => { const el = $("mu-s" + i); MU[i] = [(el.value.trim() || el.dataset.prev || MU[i][0]).toUpperCase(), $("mu-t" + i).value]; });
    try { localStorage.setItem("qlt-multi", JSON.stringify(MU)); } catch (e) {}
  }
  if (auto === true && muManual) return;
  const my = ++muSeq;
  if (auto !== true) muManual = my;
  await Promise.all(MU.map(async ([s, t], i) => {
    const m = muCharts[i];
    try {
      const d = await api(`chart?symbol=${encodeURIComponent(s)}&tf=${t}&n=300`);
      if (my !== muSeq) return;
      const lb = LIVE.on() && LIVE.bars[`${d.symbol}:${d.tf}`]; if (lb) LIVE.merge(d, lb);
      m.d = d;
      m.draw(d);
      m.k.setData(d.candles.map(c => ({time: c[0], open: c[1], high: c[2], low: c[3], close: c[4]})));
      m.e1.setData(ln(d.ema_fast)); m.e2.setData(ln(d.ema_slow)); m.e3.setData(ln(d.ema_trend));
      const p = dig(d.candles.at(-1)[4]);
      m.k.applyOptions({priceFormat: {type: "price", precision: p, minMove: 1 / 10 ** p}});
      if (m.key !== s + t) { autoPrice(m.c); m.c.timeScale().fitContent(); m.key = s + t; }
      muHead(i);
    } catch (e) { $("mu-p" + i).innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  }));
  if (muManual === my) muManual = 0;
  LIVE.sync();
}
function muHead(i) {
  const d = muCharts[i].d, last = d.candles.at(-1)[4], prev = d.candles.at(-2)[4];
  $("mu-h" + i).innerHTML = `${esc(d.symbol)} ${esc(d.tf)} <span class="wh">${px(last)}</span>`;
  $("mu-p" + i).innerHTML = `${sgn((last / prev - 1) * 100, 2, "%")} bar ini · ${posTag(d.position)}`;
}
LIVE.page.MULTI = () => muCharts.map(m => m.d && [m.d.symbol, m.d.tf]);
LIVE.onBar.push((s, tf, b) => {
  if (current !== "MULTI") return;
  muCharts.forEach((m, i) => {
    const d = m.d;
    if (!d || d.symbol !== s || d.tf !== tf || !d.source.startsWith("MT5")) return;
    const last = d.candles.at(-1)[0], r = LIVE.merge(d, b);
    if (!r) return void muLoad(true);
    LIVE.push(d, last, m.k, [[m.e1, d.ema_fast], [m.e2, d.ema_slow], [m.e3, d.ema_trend]]);
    if (r.added) m.draw(d);
    muHead(i);
  });
});
every("MULTI", () => LIVE.on() ? 15000 : 30000, () => muLoad(true));
$("mu-go").onclick = () => muLoad();
function MULTI(arg, first) {
  if (first) muInit();
  muLoad();
}

// ============================================================ CS — kekuatan mata uang
every("CS", 60000, () => CS(true));
async function CS(quiet) {
  if (quiet !== true) busy($("cs-out"));
  try {
    const r = await api("cs");
    const per = [["1", "1 hari"], ["5", "5 hari"], ["20", "20 hari"]];
    const blocks = per.map(([k, lab]) => {
      const e = Object.entries(r.strength[k]).filter(x => x[1] != null).sort((a, b) => b[1] - a[1]);
      const mx = Math.max(...e.map(x => Math.abs(x[1])), .01);
      return `<div class="pn"><div class="ph"><h3>${lab}</h3></div><div class="pb">${e.map(([c, v]) => `<div style="display:flex;gap:8px;align-items:center;margin:4px 0"><b class="amb" style="width:36px">${c}</b><div style="flex:1">${hbar(v, mx, sgn(v, 2, "%"))}</div></div>`).join("")}</div></div>`;
    }).join("");
    const top = Object.entries(r.strength["5"]).filter(x => x[1] != null).sort((a, b) => b[1] - a[1]);
    $("cs-out").innerHTML = `<div class="grid g3">${blocks}</div>` + (top.length > 1 ?
      `<div class="note">5 hari terakhir: terkuat <b class="up">${esc(top[0][0])}</b>, terlemah <b class="dn">${esc(top.at(-1)[0])}</b> → pasangan dengan tren paling jelas: <b class="amb">${esc(top[0][0])}/${esc(top.at(-1)[0])}</b>. Ini gambaran masa lalu, bukan prediksi.</div>` : "") +
      `<p class="dim">${r.pairs} pasangan dari MT5 · ${esc(r.tf)}</p>`;
  } catch (e) { fail($("cs-out"), e); }
}

// ============================================================ RANK — peringkat strategi
let RK, rkTimer;
const RK_PARAMS = {ema_cross: {fast: 9, slow: 21, trend: 200, long_only: false}, ema_smart: {fast: 9, slow: 21, trend: 200, max_atr: 1, fails: 2, adx_min: 0}, sma_trend: {n: 200}, donchian: {n: 20, long_only: true},
  momentum: {n: 30}, rsi_revert: {n: 14, lo: 30}, hold: {}};
async function rkStart() {
  const tfs = [...document.querySelectorAll(".rk-tf:checked")].map(x => x.value);
  try { RK = await api("rank/start", {symbols: $("rk-syms").value.split(",").map(x => x.trim()).filter(Boolean), tfs, start: $("rk-start").value, size: Number($("rk-size").value) || 1}); rkDraw(); rkPoll(); }
  catch (e) { toast(e.message); }
}
function rkPoll() {
  clearInterval(rkTimer);
  rkTimer = setInterval(async () => {
    try { RK = await api("rank"); rkDraw(); if (!RK.running) clearInterval(rkTimer); } catch (e) {}
  }, 3000);
}
function rkDraw() {
  if (!RK) return;
  const thr = RK.t_bonf, key = $("rk-sort").value;
  const ok = RK.rows.filter(r => r.strat);
  const robust = r => r.t >= thr && r.is > 0 && r.oos > 0;
  const good = r => r.t >= 2 && r.is > 0 && r.oos > 0;
  let rows = $("rk-robust").checked ? ok.filter(good) : ok;
  rows = rows.slice().sort((a, b) => (b[key] ?? -1e9) - (a[key] ?? -1e9));
  const errs = RK.rows.filter(r => r.error);
  const prog = RK.total ? RK.done / RK.total : 0;
  const best = ok.filter(good).sort((a, b) => b.cagr - a.cagr)[0];
  $("rk-out").innerHTML = (RK.running ? `<div class="note">Menguji <b class="amb">${esc(RK.current)}</b> … ${RK.done}/${RK.total}
      <div class="hbar"><div class="z"><i style="left:0;width:${prog * 100}%;background:#ffa500"></i></div><span style="width:50px;text-align:right">${num(prog * 100, 0)}%</span></div></div>` : "") +
    kpis([["Uji selesai", RK.n_tests], ["Positif (CAGR > 0)", ok.filter(r => r.cagr > 0).length], ["Lolos t ≥ 2 + 2 paruh", ok.filter(good).length],
      [`Lolos Bonferroni (t ≥ ${num(thr)})`, ok.filter(robust).length], ["Gagal data", errs.length]]) +
    (best ? `<div class="note good">Return tertinggi yang <b>juga lolos uji</b> (t ≥ 2, positif di kedua paruh): <b class="amb">${esc(best.sym)} ${esc(best.tf)} — ${esc(best.name)}</b>, CAGR ${pct(best.cagr)}, Sharpe ${num(best.sharpe)}, max DD ${pct(best.maxdd)}.</div>` : "") +
    `<p class="dim">Ukuran posisi: <b class="amb">${num((RK.params && RK.params.size) || 1, 2)}× modal</b> (1 = 100% modal tanpa leverage, tanpa stop loss tetap).</p>
    <div class="note">Ada ${RK.n_tests} kombinasi yang diuji, jadi beberapa akan terlihat bagus <b>hanya karena kebetulan</b>. Peringkat teratas menurut return belum tentu yang terbaik: perhatikan kolom t, paruh 2, dan Max DD. Baris <span class="up">hijau</span> = t ≥ 2 & kedua paruh positif; ★ = lolos ambang Bonferroni (t ≥ ${num(thr)}). Klik baris untuk backtest detail.</div>
    <div class="scroll" style="max-height:640px"><table id="rk-tab"></table></div>` +
    (errs.length ? `<p class="dim">Tidak ada data: ${errs.map(e => esc(e.sym + " " + e.tf)).join(", ")}</p>` : "");
  tbl($("rk-tab"), [{h: "#", f: r => rows.indexOf(r) + 1}, {h: "Pair", f: r => `<span class="amb">${esc(r.sym)}</span>`, v: r => r.sym}, {h: "TF", f: r => esc(r.tf), v: r => r.tf},
    {h: "Strategi", l: 1, f: r => esc(r.name) + (robust(r) ? ' <span class="amb">★</span>' : ""), v: r => r.strat},
    {h: "CAGR", f: r => pct(r.cagr), v: r => r.cagr}, {h: "Total", f: r => pct(r.total, 0), v: r => r.total}, {h: "Sharpe", f: r => num(r.sharpe), v: r => r.sharpe},
    {h: "Max DD", f: r => pct(r.maxdd, 0), v: r => r.maxdd}, {h: "t", f: r => `<span class="${r.t >= 2 ? "up" : ""}">${num(r.t)}</span>`, v: r => r.t},
    {h: "Sharpe paruh 1", f: r => sgn(r.is), v: r => r.is}, {h: "Sharpe paruh 2", f: r => sgn(r.oos), v: r => r.oos},
    {h: "Trade", f: r => r.trades, v: r => r.trades}, {h: "Exposure", f: r => num(r.exposure * 100, 0) + "%", v: r => r.exposure},
    {h: "Periode", f: r => `<span class="dim">${esc(r.from.slice(0, 7))}→${esc(r.to.slice(0, 7))}</span>`}], rows,
    {rowCls: r => good(r) ? "bg-up" : "", click: r => {
      $("b-sym").value = r.sym; $("b-tf").value = r.tf; $("b-start").value = $("rk-start").value; $("b-size").value = (RK.params && RK.params.size) || 1;
      const go2 = () => { loaded.BT = true; $("b-strat").value = r.strat; btParams(); go("BT", {run: true}); };
      if (!$("b-strat").options.length) btInit().then(go2); else go2();
    }});
}
$("rk-go").onclick = rkStart; $("rk-sort").onchange = rkDraw; $("rk-robust").onchange = rkDraw;
async function RANK(arg, first) { try { RK = await api("rank"); rkDraw(); if (RK.running) rkPoll(); } catch (e) {} }

Object.assign(LOAD, {PERF, MC, PORT, MULTI, CS: (a, f) => CS(), RANK});
