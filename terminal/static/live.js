"use strict";
// ============================================================ LIVE — aliran harga & candle realtime (SSE dari MT5)
// Tiap halaman mendaftarkan candle yang dibutuhkan lewat LIVE.page[kode] = () => [[simbol, tf], ...].
const LIVE = (() => {
  let es = null, key = "", lastMsg = 0, mt5 = false, lastTick = 0, t0 = 0;
  const page = {}, bars = {}, quotes = {}, onBar = [], onQuote = [];
  const on = () => mt5 && Date.now() - lastMsg < 8000;
  function close() { if (es) es.close(); es = null; key = ""; mt5 = false; Object.keys(bars).forEach(k => delete bars[k]); }
  function sync() {
    if (document.hidden) return close();
    const b = (page[current] ? page[current]() : []).filter(x => x && x[0] && x[1]);
    const q = [...new Set([...WL.map(r => r.symbol), ...b.map(x => x[0])])].sort();
    const u = `/api/stream?bars=${b.map(x => encodeURIComponent(x[0]) + ":" + x[1]).sort().join(",")}&quotes=${q.map(encodeURIComponent).join(",")}`;
    if (u === key && es && es.readyState !== 2) return;
    close(); key = u; t0 = Date.now();
    es = new EventSource(u);
    es.onmessage = e => {
      const m = JSON.parse(e.data);
      lastMsg = Date.now(); mt5 = m.mt5;
      if (m.q) for (const s in m.q) {
        const [bid, ask, t] = m.q[s];
        quotes[s] = {bid, ask, t}; lastTick = Math.max(lastTick, t);
        onQuote.forEach(f => f(s, quotes[s]));
      }
      if (m.b) for (const k in m.b) { bars[k] = m.b[k]; const i = k.lastIndexOf(":"); onBar.forEach(f => f(k.slice(0, i), k.slice(i + 1), m.b[k])); }
    };
    es.onerror = () => { mt5 = false; };          // EventSource menyambung ulang sendiri
  }
  // gabungkan candle stream ke data grafik d; hasil: null bila ada celah (perlu muat ulang), atau {from, added}
  function merge(d, bs, p = [9, 21, 200]) {
    const C = d.candles, last = C.at(-1)[0];
    if (bs[0][0] > last) return null;
    let from = C.length, added = false;
    const E = [d.ema_fast, d.ema_slow, d.ema_trend];
    for (const b of bs) {
      let i = C.length - 1;
      while (i >= 0 && C[i][0] > b[0]) i--;
      if (i < 0) continue;
      if (C[i][0] === b[0]) C[i] = b;
      else if (i === C.length - 1) { C.push(b); i++; added = true; }
      else continue;
      from = Math.min(from, i);
      E.forEach((a, j) => {                       // EMA dihitung maju dari bar sebelumnya
        if (!a || i < 1 || a.length < i || a[i - 1][1] == null) return;
        a[i] = [b[0], a[i - 1][1] + 2 / (p[j] + 1) * (b[4] - a[i - 1][1])];
      });
    }
    return {from, added};
  }
  // perbarui series tanpa menggambar ulang semuanya
  const candle = c => ({time: c[0], open: c[1], high: c[2], low: c[3], close: c[4]});
  function push(d, last, series, emas) {
    d.candles.forEach((c, i) => {
      if (c[0] < last) return;
      series.update(candle(c));
      (emas || []).forEach(([s, a]) => a && a[i] && a[i][1] != null && s.update({time: a[i][0], value: a[i][1]}));
    });
  }
  setInterval(() => {
    const el = $("st-live"); if (!el) return;
    const st = document.hidden ? "" : on() ? '<span class="up">● LIVE</span>' : '<span class="dn">○ tidak live</span>';
    el.innerHTML = st + (lastTick ? ` <span class="dim">tick ${new Date(lastTick).toLocaleTimeString("id-ID")}</span>` : "");
    sync();
  }, 1000);
  document.addEventListener("visibilitychange", sync);
  return {page, bars, quotes, onBar, onQuote, on, sync, merge, push};
})();
// jangan menggambar ulang tabel selagi tombol tetikus ditekan (klik bisa hilang)
let pointerDown = false;
window.addEventListener("pointerdown", () => { pointerDown = true; }, true);
["pointerup", "pointercancel", "blur"].forEach(t => window.addEventListener(t, () => { setTimeout(() => { pointerDown = false; }, 50); }, true));
// jalankan fn() berkala hanya saat halaman itu terlihat; tidak pernah bertumpuk
function every(code, ms, fn) {
  let busyNow = false, last = 0;
  setInterval(async () => {
    const now = Date.now(), wait = typeof ms === "function" ? ms() : ms;
    if (busyNow || document.hidden || pointerDown || current !== code || now - last < wait) return;
    busyNow = true;
    try { await fn(); } catch (e) {} finally { busyNow = false; last = Date.now(); }
  }, 250);
}
// ganti isi el tanpa kehilangan posisi scroll dan urutan tabel
function keepView(el, fn) {
  const sc = [...el.querySelectorAll(".scroll")].map(x => x.scrollTop), T = [...el.querySelectorAll("table[id]")].map(t => [t.id, t._t && t._t.k, t._t && t._t.dir]);
  fn();
  T.forEach(([id, k, dir]) => { const t = $(id); if (t && t._t && k != null) { t._t.k = k; t._t.dir = dir; drawTbl(t); } });
  [...el.querySelectorAll(".scroll")].forEach((x, i) => { if (sc[i]) x.scrollTop = sc[i]; });
}
