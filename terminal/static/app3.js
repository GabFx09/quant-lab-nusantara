"use strict";
// ============================================================ DEEP — DeepChart (footprint order flow, canvas)
const DP = {d: null, barW: 74, off: 0, drag: null, hover: null};
const DPC = {bg: "#0a0a0a", grid: "#161616", text: "#cfcfcf", dim: "#6e6e6e", up: "#3ddc84", dn: "#ff4d4d", amber: "#ffa500", poc: "#ffd400", va: "rgba(255,165,0,.06)"};

let dpSeq = 0, dpManual = 0;
async function dpLoad(keep) {                        // keep = penyegaran berkala: pakai permintaan terakhir
  if (keep && (!DP.req || dpManual)) return;
  const my = ++dpSeq;
  if (!keep) dpManual = my;
  const sym = ($("dp-sym").value.trim() || $("dp-sym").dataset.prev || "XAUUSD").toUpperCase();
  // ukuran level pair lama (mis. 0.5 untuk XAU) tidak cocok untuk pair baru: kembali ke otomatis, kecuali baru diisi
  if (!keep) { if (DP.sym && DP.sym !== sym && $("dp-step").value === DP.step) $("dp-step").value = ""; DP.sym = sym; DP.step = $("dp-step").value; }
  const q = keep ? DP.req : `deep?symbol=${encodeURIComponent(sym)}&tf=${$("dp-tf").value}&hours=${$("dp-h").value}${$("dp-step").value ? "&step=" + encodeURIComponent($("dp-step").value) : ""}`;
  try {
    const d = await api(q);
    if (my !== dpSeq) return;
    if (!keep) DP.off = 0;
    DP.req = q; DP.d = d; LIVE.sync();
    $("dp-title").textContent = `${d.symbol} · ${d.tf_min}m · level ${d.step}`;
    $("dp-info").textContent = `${d.bars.length} bar · ${num(d.stats.ticks, 0)} tick · update ${new Date(d.stats.last_t).toLocaleTimeString("id-ID")}`;
    dpStats(d); dpTape(d); dpDraw();
  } catch (e) { if (my === dpSeq) $("dp-info").innerHTML = `<span class="err">${esc(e.message)}</span>`; }
  finally { if (dpManual === my) dpManual = 0; }
}

function dpStats(d) {
  const s = d.stats, b = d.bars.at(-1);
  const bs = s.buy_share * 100;
  $("dp-stats").innerHTML = `<tbody>
    <tr><td class="amb">Harga</td><td class="wh">${num(s.last, d.digits)}</td></tr>
    <tr><td class="amb">Spread (median)</td><td>${num(s.spread, d.digits)}</td></tr>
    <tr><td class="amb">Beli / jual (tick)</td><td><span class="up">${num(s.buy, 0)}</span> / <span class="dn">${num(s.sell, 0)}</span></td></tr>
    <tr><td colspan="2"><div style="display:flex;height:8px"><i style="width:${bs}%;background:${DPC.up}"></i><i style="flex:1;background:${DPC.dn}"></i></div></td></tr>
    <tr><td class="amb">Delta jendela</td><td>${sgn(s.delta, 0)}</td></tr>
    <tr><td class="amb">Delta bar terakhir</td><td>${b ? sgn(b.delta, 0) : "—"}</td></tr>
    <tr><td class="amb">POC / VAH / VAL</td><td>${num(d.poc, d.digits)}<br><span class="dim">${num(d.vah, d.digits)} / ${num(d.val, d.digits)}</span></td></tr>
    <tr><td class="amb">Kecepatan tick</td><td>${num(s.speed_now, 0)}/mnt <span class="dim">(rata ${num(s.speed_avg, 0)})</span> ${s.speed_now > 1.8 * s.speed_avg ? '<span class="amb">● ramai</span>' : ""}</td></tr></tbody>`;
}
function dpTape(d) {
  $("dp-tape").innerHTML = `<thead><tr><th>Waktu</th><th>Bid</th><th>Ask</th><th></th></tr></thead><tbody>` + d.tape.map(t => {
    const tm = new Date(t.t), ms = String(tm.getMilliseconds()).padStart(3, "0");
    return `<tr><td class="dim">${tm.toLocaleTimeString("id-ID")}.${ms}</td><td class="${t.dir > 0 ? "up" : "dn"}">${num(t.px, d.digits)}</td><td class="dim">${num(t.ask, d.digits)}</td><td class="${t.dir > 0 ? "up" : "dn"}">${t.dir > 0 ? "▲" : "▼"}</td></tr>`;
  }).join("") + "</tbody>";
}

function dpDraw() {
  const d = DP.d, cv = $("dp-cv"); if (!d || !cv.offsetWidth) return;
  const dpr = window.devicePixelRatio || 1, W = cv.offsetWidth, H = cv.offsetHeight;
  if (cv.width !== W * dpr || cv.height !== H * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.fillStyle = DPC.bg; g.fillRect(0, 0, W, H);
  const AX = 72, PROF = $("dp-prof").checked ? 120 : 0, BOT = 104, TOP = 6;
  const plotW = W - AX - PROF, plotH = H - BOT - TOP;
  const bw = DP.barW, nVis = Math.max(1, Math.floor(plotW / bw));
  const bars = d.bars, end = Math.max(0, bars.length - DP.off), start = Math.max(0, end - nVis), vis = bars.slice(start, end);
  if (!vis.length) return;
  const step = d.step, dg = d.digits;
  let hi = Math.max(...vis.map(b => b.h)), lo = Math.min(...vis.map(b => b.l));
  hi = Math.ceil(hi / step) * step + step; lo = Math.floor(lo / step) * step - step;
  const rows = Math.round((hi - lo) / step) + 1, rowH = plotH / rows;
  const Y = p => TOP + (hi - p) / step * rowH;          // atas sel untuk level p
  const font = Math.max(8, Math.min(11, rowH - 2));
  g.font = `${font}px Consolas, monospace`; g.textBaseline = "middle";
  // area nilai (value area) & grid
  if (d.vah != null) { g.fillStyle = DPC.va; g.fillRect(0, Y(d.vah), plotW + PROF, Y(d.val) - Y(d.vah) + rowH); }
  g.strokeStyle = DPC.grid; g.lineWidth = 1;
  const labEvery = Math.max(1, Math.ceil(14 / rowH));
  for (let i = 0; i <= rows; i++) {
    const p = hi - i * step, y = Y(p);
    if (i % labEvery === 0) { g.beginPath(); g.moveTo(0, y + rowH / 2); g.lineTo(plotW + PROF, y + rowH / 2); g.stroke();
      g.fillStyle = DPC.dim; g.textAlign = "left"; g.fillText(p.toFixed(dg > 3 ? dg : Math.max(0, String(step).split(".")[1]?.length || 0)), plotW + PROF + 6, y + rowH / 2); }
  }
  const mode = $("dp-mode").value, imb = Number($("dp-imb").value);
  const maxCell = Math.max(1, ...vis.flatMap(b => b.levels.map(l => mode === "bidask" ? Math.max(l[1], l[2]) : mode === "delta" ? Math.abs(l[2] - l[1]) : l[1] + l[2])));
  const showTxt = rowH >= 9 && bw >= 44;
  vis.forEach((b, i) => {
    const x0 = i * bw, cw = bw - 8, cx = x0 + 6;
    const map = new Map(b.levels.map(l => [Math.round(l[0] / step), l]));
    b.levels.forEach(([p, s, by]) => {
      const y = Y(p);
      if (mode === "bidask") {
        g.fillStyle = `rgba(255,77,77,${0.08 + 0.72 * s / maxCell})`; g.fillRect(cx, y + 0.5, cw / 2 - 1, rowH - 1);
        g.fillStyle = `rgba(61,220,132,${0.08 + 0.72 * by / maxCell})`; g.fillRect(cx + cw / 2, y + 0.5, cw / 2 - 1, rowH - 1);
      } else if (mode === "delta") {
        const dv = by - s; g.fillStyle = dv >= 0 ? `rgba(61,220,132,${0.1 + 0.8 * dv / maxCell})` : `rgba(255,77,77,${0.1 + 0.8 * -dv / maxCell})`; g.fillRect(cx, y + 0.5, cw - 1, rowH - 1);
      } else {
        g.fillStyle = `rgba(255,165,0,${0.08 + 0.8 * (s + by) / maxCell})`; g.fillRect(cx, y + 0.5, cw - 1, rowH - 1);
      }
      // imbalance diagonal: beli di level p vs jual di level p-1 ; jual di p vs beli di p+1
      let bImb = false, sImb = false;
      if (imb) {
        const below = map.get(Math.round(p / step) - 1), above = map.get(Math.round(p / step) + 1);
        bImb = by >= 4 && by >= imb * Math.max(below ? below[1] : 0, 1);
        sImb = s >= 4 && s >= imb * Math.max(above ? above[2] : 0, 1);
      }
      if (showTxt) {
        g.textAlign = "center";
        if (mode === "bidask") {
          g.fillStyle = sImb ? "#ff9e9e" : DPC.text; g.font = `${sImb ? "bold " : ""}${font}px Consolas, monospace`; g.fillText(s, cx + cw / 4, y + rowH / 2);
          g.fillStyle = bImb ? "#9effc8" : DPC.text; g.font = `${bImb ? "bold " : ""}${font}px Consolas, monospace`; g.fillText(by, cx + 3 * cw / 4, y + rowH / 2);
        } else {
          g.fillStyle = DPC.text; g.font = `${font}px Consolas, monospace`; g.fillText(mode === "delta" ? by - s : s + by, cx + cw / 2, y + rowH / 2);
        }
      }
      if (imb && (bImb || sImb)) { g.strokeStyle = bImb ? DPC.up : DPC.dn; g.lineWidth = 1; g.strokeRect(bImb ? cx + cw / 2 : cx, y + 1, mode === "bidask" ? cw / 2 - 2 : cw - 2, rowH - 2); }
    });
    // POC bar
    if (b.poc != null) { g.strokeStyle = DPC.poc; g.lineWidth = 1.2; g.strokeRect(cx - 0.5, Y(b.poc), cw, rowH); }
    // candle tipis di kiri
    const col = b.c >= b.o ? DPC.up : DPC.dn;
    g.strokeStyle = col; g.lineWidth = 1; g.beginPath(); g.moveTo(x0 + 3, Y(b.h)); g.lineTo(x0 + 3, Y(b.l) + rowH); g.stroke();
    g.fillStyle = col; const yo = Y(b.o) + rowH / 2, yc = Y(b.c) + rowH / 2; g.fillRect(x0 + 1, Math.min(yo, yc), 4, Math.max(2, Math.abs(yc - yo)));
    // baris delta & volume
    g.textAlign = "center"; g.font = "11px Consolas, monospace";
    g.fillStyle = b.delta >= 0 ? DPC.up : DPC.dn; g.fillText((b.delta > 0 ? "+" : "") + b.delta, x0 + bw / 2, H - BOT + 12);
    g.fillStyle = DPC.dim; g.fillText(b.v, x0 + bw / 2, H - BOT + 26);
    if (bw >= 40 && (i % Math.ceil(60 / bw) === 0)) { const t = new Date(b.t * 1000); g.fillText(t.toLocaleTimeString("id-ID", {hour: "2-digit", minute: "2-digit"}), x0 + bw / 2, H - 6); }
  });
  // label baris bawah
  g.textAlign = "left"; g.fillStyle = DPC.amber; g.font = "10px Consolas, monospace";
  g.fillText("DELTA", plotW + PROF + 6, H - BOT + 12); g.fillText("TICK", plotW + PROF + 6, H - BOT + 26); g.fillText("CVD", plotW + PROF + 6, H - BOT + 56);
  // CVD
  const cvd = vis.map(b => b.cvd), cmax = Math.max(...cvd), cmin = Math.min(...cvd), cy0 = H - BOT + 36, ch = 46;
  g.strokeStyle = DPC.amber; g.lineWidth = 1.5; g.beginPath();
  cvd.forEach((v, i) => { const x = i * bw + bw / 2, y = cy0 + ch - (v - cmin) / ((cmax - cmin) || 1) * ch; i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
  g.strokeStyle = "#262626"; g.beginPath(); g.moveTo(0, H - BOT + 1); g.lineTo(W, H - BOT + 1); g.moveTo(0, H - BOT + 32); g.lineTo(plotW, H - BOT + 32); g.stroke();
  // profil volume (seluruh jendela) di kanan
  if (PROF) {
    const px0 = plotW + 2, vmax = Math.max(1, ...d.profile.map(r => r[1] + r[2]));
    g.fillStyle = "#050505"; g.fillRect(plotW, 0, PROF, H - BOT);
    d.profile.forEach(([p, s, by]) => {
      if (p < lo || p > hi) return;
      const y = Y(p), ws = s / vmax * (PROF - 6), wb = by / vmax * (PROF - 6);
      const isPoc = Math.abs(p - d.poc) < step / 2, inVA = p <= d.vah && p >= d.val;
      g.fillStyle = isPoc ? DPC.poc : inVA ? "rgba(255,77,77,.75)" : "rgba(255,77,77,.35)"; g.fillRect(px0, y + 0.5, ws, Math.max(1, rowH - 1));
      g.fillStyle = isPoc ? DPC.poc : inVA ? "rgba(61,220,132,.75)" : "rgba(61,220,132,.35)"; g.fillRect(px0 + ws, y + 0.5, wb, Math.max(1, rowH - 1));
    });
    g.fillStyle = DPC.amber; g.font = "10px Consolas, monospace"; g.textAlign = "left"; g.fillText("PROFIL", plotW + 4, 10);
  }
  // garis POC/VAH/VAL dan harga terakhir
  const hline = (p, color, label, dash) => { if (p == null || p < lo || p > hi) return; const y = Y(p) + rowH / 2; g.setLineDash(dash); g.strokeStyle = color; g.lineWidth = 1;
    g.beginPath(); g.moveTo(0, y); g.lineTo(plotW + PROF, y); g.stroke(); g.setLineDash([]); g.fillStyle = color; g.fillRect(plotW + PROF, y - 8, AX, 16);
    g.fillStyle = "#000"; g.textAlign = "left"; g.font = "10px Consolas, monospace"; g.fillText(`${label} ${num(p, dg)}`, plotW + PROF + 3, y); };
  hline(d.vah, "#8a6d2a", "VAH", [2, 3]); hline(d.val, "#8a6d2a", "VAL", [2, 3]); hline(d.poc, DPC.poc, "POC", [6, 3]);
  if (DP.off === 0) hline(d.stats.last, d.bars.at(-1).c >= d.bars.at(-1).o ? DPC.up : DPC.dn, "", []);
  DP.geo = {bw, start, vis, plotW, PROF, Y, hi, lo, step, rowH, TOP, H, BOT};
  if (DP.draw) {
    DP.draw.sync(d.symbol, bars.map(b => b.t), dg);
    g.save(); g.beginPath(); g.rect(0, 0, plotW, H - BOT); g.clip(); DP.draw.paint(g); g.restore();
  }
}
// alat gambar: harga p ada di tengah barisnya, sama dengan label sumbu & garis harga
function dpDrawInit() {
  const cv = $("dp-cv"), q = () => DP.geo; let raf = 0;
  DP.draw = DRAW.canvas(DRAW.pad("DEEP", $("dp-draw")), {host: cv.parentNode, minBars: 3,
    W: () => q() ? q().plotW : 0, H: () => q() ? q().H - q().BOT : 0,
    k: () => q() ? [(0.5 - q().start) * q().bw, q().bw] : null,
    p2y: p => q().TOP + (q().hi - p) / q().step * q().rowH + q().rowH / 2,
    y2p: y => q().hi - (y - q().TOP - q().rowH / 2) / q().rowH * q().step,
    risk: () => { const b = DP.d.bars.slice(-14); return Math.min(2 * b.reduce((a, x) => a + x.h - x.l, 0) / b.length, (q().hi - q().lo) * .2) || q().step; },
    redraw: () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; if (current === "DEEP") dpDraw(); }); },
    setCursor: c => { cv.style.cursor = c || "crosshair"; }});
}

// interaksi: zoom, geser, tooltip
(() => {
  const cv = $("dp-cv");
  cv.addEventListener("wheel", e => { e.preventDefault(); DP.barW = Math.max(14, Math.min(180, DP.barW * (e.deltaY < 0 ? 1.15 : 0.87))); dpDraw(); }, {passive: false});
  cv.addEventListener("mousedown", e => { DP.drag = {x: e.clientX, off: DP.off}; });
  window.addEventListener("mouseup", () => { DP.drag = null; });
  cv.addEventListener("dblclick", () => { DP.off = 0; dpDraw(); });
  cv.addEventListener("mousemove", e => {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    if (DP.drag && DP.d) { DP.off = Math.max(0, Math.min(DP.d.bars.length - 3, DP.drag.off + Math.round((x - (DP.drag.x - r.left)) / DP.barW))); dpDraw(); return; }
    const G = DP.geo; if (!G) return;
    const i = Math.floor(x / G.bw), b = G.vis[i], tip = $("dp-tip");
    if (!b || x > G.plotW || y > G.H - G.BOT) { tip.style.display = "none"; return; }
    const p = G.hi - Math.floor((y - G.TOP) / G.rowH) * G.step, lv = b.levels.find(l => Math.abs(l[0] - p) < G.step / 2);
    tip.innerHTML = `<b class="amb">${new Date(b.t * 1000).toLocaleTimeString("id-ID", {hour: "2-digit", minute: "2-digit"})}</b> O ${num(b.o, DP.d.digits)} H ${num(b.h, DP.d.digits)} L ${num(b.l, DP.d.digits)} C ${num(b.c, DP.d.digits)}<br>
      delta ${sgn(b.delta, 0)} · tick ${b.v} · CVD ${num(b.cvd, 0)}<br>level <span class="wh">${num(p, DP.d.digits)}</span>: ${lv ? `<span class="dn">jual ${lv[1]}</span> × <span class="up">beli ${lv[2]}</span>` : "—"}`;
    tip.style.display = "block"; tip.style.left = Math.min(x + 14, r.width - 260) + "px"; tip.style.top = (y + 14) + "px";
  });
  cv.addEventListener("mouseleave", () => { $("dp-tip").style.display = "none"; });
  window.addEventListener("resize", () => current === "DEEP" && dpDraw());
  ["dp-mode", "dp-imb", "dp-prof"].forEach(id => $(id).onchange = dpDraw);
  ["dp-tf", "dp-h"].forEach(id => $(id).onchange = () => dpLoad());
  $("dp-go").onclick = () => dpLoad();
  $("dp-sym").onkeydown = e => e.key === "Enter" && dpLoad();
})();

function DEEP(arg) {
  if (arg.sym) $("dp-sym").value = arg.sym;
  if (!DP.draw) dpDrawInit();
  dpLoad();
}
// footprint dihitung ulang tiap ~1 detik (lebih jarang bila jendela data berat); harga bergerak per tick
let dpCost = 0;
every("DEEP", () => Math.max(1000, dpCost * 4), async () => {
  if (!$("dp-auto").checked || DP.drag) return;
  const t = performance.now(); await dpLoad(true); dpCost = performance.now() - t;
});
LIVE.page.DEEP = () => DP.d ? [[DP.d.symbol, "M5"]] : [];
let dpRaf = 0;
LIVE.onQuote.push((s, q) => {
  const d = DP.d;
  if (current !== "DEEP" || !d || d.symbol !== s || !$("dp-auto").checked || !d.bars.length) return;
  const b = d.bars.at(-1), t = q.t / 1000;
  d.stats.last = q.bid;
  if (t >= b.t && t < b.t + d.tf_min * 60) { b.c = q.bid; b.h = Math.max(b.h, q.bid); b.l = Math.min(b.l, q.bid); }
  if (!dpRaf) dpRaf = requestAnimationFrame(() => { dpRaf = 0; if (current === "DEEP") dpDraw(); });
});
LOAD.DEEP = DEEP;

// ============================================================ FWD — forward test EMA smart (tanpa order)
async function FWD() {
  busy($("fw-sum")); $("fw-tab").innerHTML = "";
  try {
    const d = await api("forward"), pc = v => v == null ? "—" : sgn(v * 100, 2, "%");
    const wr = s => s && s.n ? num(s.winrate * 100, 1) + "%" : "—", pf = s => s && s.pf != null ? num(s.pf, 2) : "—";
    $("fw-sub").textContent = `tanpa order · sinyal sejak ${d.cutoff} (UTC)`;
    tbl($("fw-sum"), [{h: "Simbol", f: r => `<span class="amb">${esc(r.symbol)} ${esc(r.tf)}</span>`, v: r => r.symbol},
      {h: "Setelan", f: r => r.error ? `<span class="err">${esc(r.error)}</span>` : `${r.fails}x gagal · ${r.max_atr == null ? "tanpa filter jarak" : "&lt;" + r.max_atr + " ATR"}`},
      {h: "Trade forward", f: r => r.fwd ? r.fwd.n : "—", v: r => r.fwd?.n}, {h: "Win fwd", f: r => wr(r.fwd)}, {h: "PF fwd", f: r => pf(r.fwd)},
      {h: "Rata2 fwd", f: r => pc(r.fwd?.avg)}, {h: "Total fwd", f: r => pc(r.fwd?.total)},
      {h: "Trade backtest", f: r => r.base ? r.base.n : "—"}, {h: "Win bt", f: r => wr(r.base)}, {h: "PF bt", f: r => pf(r.base)}, {h: "Rata2 bt", f: r => pc(r.base?.avg)},
      {h: "Trade/bln bt", f: r => r.per_month == null ? "—" : num(r.per_month, 1)},
      {h: "Z", f: r => r.z == null ? "—" : num(r.z, 2) + (r.fwd.n < 20 ? ' <span class="dim">(sampel kecil)</span>' : "")},
      {h: "Bar terakhir", f: r => esc(r.last_bar || "—")}], d.rows);
    const rows = d.rows.flatMap(r => (r.trades || []).map(t => ({...t, symbol: r.symbol})));
    tbl($("fw-tab"), [{h: "Simbol", f: t => `<span class="amb">${esc(t.symbol)}</span>`, v: t => t.symbol}, {h: "Bar sinyal (UTC)", f: t => esc(t.signal), v: t => t.signal},
      {h: "Arah", f: t => t.side > 0 ? '<span class="up">BUY</span>' : '<span class="dn">SELL</span>', v: t => t.side}, {h: "Masuk", f: t => px(t.entry)},
      {h: "Keluar", f: t => t.open ? `<span class="dim">berjalan · ${px(t.exit)}</span>` : px(t.exit)}, {h: "Waktu keluar", f: t => esc(t.exit_time || "—")},
      {h: "Bar", f: t => t.bars, v: t => t.bars}, {h: "Hasil bersih", f: t => pc(t.ret), v: t => t.ret}], rows);
    $("fw-info").textContent = rows.length ? `${rows.length} trade` : "belum ada sinyal sejak tanggal mulai";
  } catch (e) { fail($("fw-sum"), e); }
}
$("fw-go").onclick = FWD;
LOAD.FWD = FWD;
