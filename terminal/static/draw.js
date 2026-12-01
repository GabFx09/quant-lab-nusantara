"use strict";
// ============================================================ alat gambar di grafik GP, MULTI, DEEP
// Gambar disimpan sebagai titik [waktu, harga] per simbol dan dipakai bersama oleh semua grafik.
// pad = satu toolbar per halaman; view = satu grafik (lightweight-charts atau canvas DEEP).
const DRAW = (() => {
  const LINE = "#4fc3f7", HIT = 7;
  // warna bawaan [utama, kedua]; kedua = SL untuk posisi, "turun" untuk ukur
  const COL = {trend: [LINE], path: [LINE], rect: [LINE], range: ["#2962ff", "#c0392b"], long: ["#1f9d5c", "#d0413c"], short: ["#1f9d5c", "#d0413c"], up: ["#3ddc84"], down: ["#ff4d4d"]};
  const SWATCH = ["#ffffff", "#9e9e9e", "#ff4d4d", "#ff9800", "#ffd400", "#3ddc84", "#1f9d5c", "#4fc3f7", "#2962ff", "#c77dff"];
  const hex = x => /^#[0-9a-f]{6}$/i.test(x || "");
  const c1 = o => hex(o.c) ? o.c : COL[o.k][0], c2 = o => hex(o.c2) ? o.c2 : COL[o.k][1] || c1(o);
  const wd = o => [1, 2, 3, 4].includes(o.w) ? o.w : isPos(o) ? 1 : 2;
  const ink = c => { const n = parseInt(c.slice(1), 16); return (n >> 16) * .3 + (n >> 8 & 255) * .59 + (n & 255) * .11 > 150 ? "#000" : "#fff"; };
  const ic = p => `<svg viewBox="0 0 28 28" fill="none" stroke="currentColor" stroke-width="1.4">${p}</svg>`;
  const dot = (x, y) => `<circle cx="${x}" cy="${y}" r="2"/>`;
  const lv = s => ic(`${dot(5, 6)}<path d="M7 6h17M4 14h5M19 14h5M7 22h17"/>${dot(5, 22)}<text x="14" y="17.5" text-anchor="middle" font-size="10" font-weight="700" fill="currentColor" stroke="none">${s}</text>`);
  const TOOLS = [
    ["trend", "Garis tren: klik 2 titik", ic(`${dot(5, 23)}${dot(23, 5)}<path d="M6.5 21.5l15-15"/>`)],
    ["short", "Posisi short: klik harga entry", lv("S")],
    ["long", "Posisi long: klik harga entry", lv("L")],
    ["rect", "Kotak: klik 2 sudut", ic(`<path d="M8 6h12M8 22h12M6 8v12M22 8v12"/>${dot(6, 6)}${dot(22, 6)}${dot(6, 22)}${dot(22, 22)}`)],
    ["path", "Jalur panah: klik tiap titik, klik dua kali / Enter untuk selesai", ic(`${dot(4, 20)}${dot(10, 12)}${dot(16, 17)}<path d="M5.2 18.4l3.6-4.8M11.6 13.3l2.8 2.4M17.4 15.6L25 7M19.5 7H25v5.5"/>`)],
    ["range", "Ukur harga & waktu: klik 2 sudut", ic(`<path d="M5 5h18v18H5zM10 23V9M7.5 11.5L10 9l2.5 2.5M5 17h15M17.5 14.5L20 17l-2.5 2.5"/>`)],
    ["up", "Panah naik: klik posisi", ic(`<path d="M14 4l9 10h-5v10h-8V14H5z"/>`)],
    ["down", "Panah turun: klik posisi", ic(`<path d="M14 24l9-10h-5V4h-8v10H5z"/>`)]];
  const NPT = {trend: 2, rect: 2, range: 2, short: 1, long: 1, up: 1, down: 1, path: 99};
  const isPos = o => o.k === "long" || o.k === "short", isBox = o => o.k === "rect" || o.k === "range";

  // ---------- koordinat: waktu <-> indeks bar (boleh di antara bar / di masa depan) <-> piksel
  const t2l = (v, t) => {
    const T = v.times, n = T.length;
    if (t <= T[0]) return (t - T[0]) / v.step;
    if (t >= T[n - 1]) return n - 1 + (t - T[n - 1]) / v.step;
    let a = 0, b = n - 1;
    while (b - a > 1) { const m = (a + b) >> 1; if (T[m] <= t) a = m; else b = m; }
    return a + (t - T[a]) / (T[b] - T[a]);
  };
  const l2t = (v, l) => {
    const T = v.times, n = T.length;
    if (l <= 0) return Math.round(T[0] + l * v.step);
    if (l >= n - 1) return Math.round(T[n - 1] + (l - n + 1) * v.step);
    const i = Math.floor(l);
    return Math.round(T[i] + (l - i) * (T[i + 1] - T[i]));
  };
  const XY = (v, p) => { const k = v.k(); return {x: k ? k[0] + t2l(v, p[0]) * k[1] : null, y: v.p2y(p[1])}; };
  const at = (v, x, y) => { const k = v.k(), p = v.y2p(y); return !k || p == null ? null : [l2t(v, Math.round((x - k[0]) / k[1])), +p.toFixed(v.dig)]; };
  const ready = v => v.st && v.times.length > 1 && v.k() != null;

  // ---------- gambar per simbol + undo
  const PADS = [], STORES = {}, UNDO = [];
  const copy = x => JSON.parse(JSON.stringify(x));
  const lkey = s => "qlt-draw-" + s;
  const okItem = o => o && TOOLS.some(t => t[0] === o.k) && Array.isArray(o.pts) &&
    o.pts.length >= ({trend: 2, rect: 2, range: 2, path: 2, short: 3, long: 3}[o.k] || 1) &&
    o.pts.every(p => Array.isArray(p) && p.length === 2 && p.every(Number.isFinite));
  const viewsOf = st => PADS.flatMap(p => p.views).filter(v => v.st === st);
  const redraw = st => viewsOf(st).forEach(v => v.redraw());
  // 1 pip bawaan per simbol; bisa diubah di kolom "1 pip ="
  function defPip(s) {
    if (/^XAU/.test(s)) return .1;
    if (/^XAG/.test(s)) return .01;
    if (/^(BTC|ETH)/.test(s) || /\d/.test(s)) return 1;         // crypto & indeks
    if (/^[A-Z]{3}JPY/.test(s)) return .01;
    if (/^(EUR|GBP|AUD|NZD|USD|CAD|CHF)[A-Z]{3}/.test(s)) return .0001;
    return .01;
  }
  function store(sym) {
    if (STORES[sym]) return STORES[sym];
    const st = STORES[sym] = {sym, items: [], loaded: false, timer: null, pip: defPip(sym)};
    (async () => {
      let local = null, srv = null;
      try { local = JSON.parse(localStorage.getItem(lkey(sym)) || "null"); } catch (e) {}
      try { const r = await api("drawings?symbol=" + encodeURIComponent(sym)); srv = r.items; if (r.pip > 0 && !st.pipSet) st.pip = r.pip; } catch (e) {}
      const got = (Array.isArray(srv) ? srv : Array.isArray(local) ? local : []).filter(okItem), fresh = st.items.length || UNDO.some(u => u.st === st);
      st.items = got.concat(st.items);           // gambar yang dibuat selagi memuat tidak hilang
      UNDO.forEach(u => { if (u.st === st) u.before = copy(got).concat(u.before); });
      st.loaded = true; redraw(st); PADS.forEach(panel);
      if (fresh) save(st);
    })();
    return st;
  }
  const payload = st => ({symbol: st.sym, items: st.items, ...(st.pipSet ? {pip: st.pip} : {})});
  function save(st) {
    if (!st.loaded) return;
    try { localStorage.setItem(lkey(st.sym), JSON.stringify(st.items)); } catch (e) {}
    clearTimeout(st.timer);
    st.timer = setTimeout(() => { st.timer = null; api("drawings/set", payload(st)).catch(e => toast("Gambar hanya tersimpan di browser ini: " + e.message)); }, 300);
  }
  // halaman ditutup sebelum sempat terkirim
  window.addEventListener("pagehide", () => Object.values(STORES).forEach(st => {
    if (!st.timer) return;
    clearTimeout(st.timer); st.timer = null;
    fetch("/api/drawings/set", {method: "POST", keepalive: true, headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload(st))}).catch(() => {});
  }));
  // tab browser lain mengubah gambar simbol yang sama
  window.addEventListener("storage", e => {
    const st = Object.values(STORES).find(x => e.key === lkey(x.sym));
    if (!st || !st.loaded || e.newValue == null) return;
    try { const it = JSON.parse(e.newValue); if (Array.isArray(it)) replace(st, it.filter(okItem)); } catch (err) { return; }
    for (let i = UNDO.length - 1; i >= 0; i--) if (UNDO[i].st === st) UNDO.splice(i, 1);
    clearTimeout(st.timer); st.timer = null;
  });
  function replace(st, items) {
    const old = st.items; st.items = items;
    PADS.forEach(p => {
      const i = p.sel ? old.indexOf(p.sel) : -1;  // tetap terpilih bila gambarnya masih ada
      if (i >= 0) p.sel = items.length === old.length && items[i].k === p.sel.k ? items[i] : null;
      if (p.drag && p.drag.st === st) p.drag = null;
      bar(p);
    });
    redraw(st);
  }
  function commit(st, before) { UNDO.push({st, before}); if (UNDO.length > 200) UNDO.shift(); save(st); redraw(st); PADS.forEach(panel); }
  function undo(pad) {
    if (pad.drag) return;
    if (pad.draft) {                             // sedang menggambar: buang titik terakhir
      pad.draft.pts.pop(); const v = pad.draft.v;
      if (!pad.draft.pts.length) pad.draft = null;
      return v.redraw();
    }
    for (let i = UNDO.length - 1; i >= 0; i--) if (pad.views.some(v => v.st === UNDO[i].st)) {
      const u = UNDO.splice(i, 1)[0];
      replace(u.st, u.before); save(u.st); return;
    }
  }

  // ---------- render
  const HANDLES = o => isPos(o) ? [o.pts[0], o.pts[1], o.pts[2], [o.pts[1][0], o.pts[0][1]]] :
    isBox(o) && o.pts[1] ? [o.pts[0], o.pts[1], [o.pts[0][0], o.pts[1][1]], [o.pts[1][0], o.pts[0][1]]] : o.pts;
  const dur = s => {
    s = Math.abs(s);
    const D = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.round(s % 3600 / 60);
    return [D && D + " hari", h && h + " jam", m && m + " mnt"].filter(Boolean).join(" ") || "0 mnt";
  };
  function label(c, txt, x, y, bg, W, fs = 11) {
    c.font = fs + "px Consolas, monospace";
    const w = c.measureText(txt).width + 10, l = x + w / 2 < 0 || x - w / 2 > W ? x - w / 2 : Math.max(0, Math.min(W - w, x - w / 2));
    c.fillStyle = bg; c.fillRect(l, y - fs * .8, w, fs * 1.6);
    c.fillStyle = ink(bg); c.textAlign = "left"; c.textBaseline = "middle"; c.fillText(txt, l + 5, y);
  }
  function arrowHead(c, a, b, s = 9) {
    const g = Math.atan2(b.y - a.y, b.x - a.x);
    c.beginPath(); c.moveTo(b.x - s * Math.cos(g - .5), b.y - s * Math.sin(g - .5)); c.lineTo(b.x, b.y);
    c.lineTo(b.x - s * Math.cos(g + .5), b.y - s * Math.sin(g + .5)); c.stroke();
  }
  const seg = (c, a, b) => { c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.stroke(); };
  const arrowPoly = (q, k, w) => {               // ujung panah tepat di titik klik; tebal = ukuran
    const s = k === "up" ? 1 : -1, z = .5 + w * .25;
    return [[0, 0], [9, 10], [4, 10], [4, 22], [-4, 22], [-4, 10], [-9, 10]].map(([x, y]) => [q.x + x * z, q.y + s * y * z]);
  };
  const pips = (v, x, sign) => `${sign && x >= 0 ? "+" : ""}${num(x / v.st.pip, 1)} pips`;
  function paint(c, v, o, W, on) {
    const q = o.pts.map(p => XY(v, p)), pf = p => num(p, v.dig);
    if (q.some(p => p.x == null || p.y == null)) return;
    const C = c1(o), C2 = c2(o), w0 = wd(o);
    c.lineWidth = w0; c.strokeStyle = C; c.lineJoin = "round";
    const [a, b] = q;
    if (o.k === "trend") { if (b) seg(c, a, b); }
    else if (o.k === "path") {
      c.beginPath(); q.forEach((p, i) => i ? c.lineTo(p.x, p.y) : c.moveTo(p.x, p.y)); c.stroke();
      if (q.length > 1) arrowHead(c, q.at(-2), q.at(-1), 7 + w0 * 2);
    } else if (o.k === "rect" && b) {
      c.fillStyle = C + "22"; c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y); c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
    } else if (o.k === "range" && b) {
      const [p0, p1] = o.pts, up = p1[1] >= p0[1], col = up ? C : C2, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      c.fillStyle = col + "2e"; c.fillRect(a.x, a.y, b.x - a.x, b.y - a.y);
      c.strokeStyle = col; c.strokeRect(a.x, a.y, b.x - a.x, b.y - a.y);
      const vl = [{x: mx, y: a.y}, {x: mx, y: b.y}], h = [{x: a.x, y: my}, {x: b.x, y: my}];
      seg(c, ...vl); if (Math.abs(b.y - a.y) > 8) arrowHead(c, ...vl, 7);
      seg(c, ...h); if (Math.abs(b.x - a.x) > 8) arrowHead(c, ...h, 7);
      const y = b.y + (up ? -22 : 22), diff = p1[1] - p0[1], bars = Math.round(t2l(v, p1[0]) - t2l(v, p0[0]));
      label(c, `${diff >= 0 ? "+" : ""}${pf(diff)} · ${pips(v, diff, true)} (${diff >= 0 ? "+" : ""}${num(diff / p0[1] * 100, 2)}%)`, mx, y - 9, col, W);
      label(c, `${bars} bar, ${dur(p1[0] - p0[0])}`, mx, y + 9, col, W);
    } else if (isPos(o)) {
      const sl = q[2], w = b.x - a.x, E = o.pts[0][1], T = o.pts[1][1], S = o.pts[2][1], mx = a.x + w / 2, s = o.k === "long" ? -1 : 1;
      c.fillStyle = C + "2e"; c.fillRect(a.x, a.y, w, b.y - a.y);
      c.fillStyle = C2 + "2e"; c.fillRect(a.x, a.y, w, sl.y - a.y);
      [[b.y, C], [sl.y, C2], [a.y, "#bbbbbb"]].forEach(([y, col]) => { c.strokeStyle = col; seg(c, {x: a.x, y}, {x: a.x + w, y}); });
      const rr = Math.abs(T - E) / Math.abs(E - S), df = z => `${pips(v, Math.abs(z - E))} (${num(Math.abs(z / E - 1) * 100, 2)}%)`;
      if (on) {                                  // teks hanya saat dipilih, supaya grafik tidak tertutup
      label(c, `TP ${pf(T)}  ${df(T)}`, mx, b.y + s * 8, C, W, 9);
      label(c, `SL ${pf(S)}  ${df(S)}`, mx, sl.y - s * 8, C2, W, 9);
      label(c, `${o.k === "long" ? "LONG" : "SHORT"} ${pf(E)}  R:R ${Number.isFinite(rr) ? num(rr, 2) : "—"}`, mx, a.y, "#333333", W, 9);
      }
    } else if (o.k === "up" || o.k === "down") {
      c.fillStyle = C;
      c.beginPath(); arrowPoly(a, o.k, w0).forEach(([x, y], i) => i ? c.lineTo(x, y) : c.moveTo(x, y)); c.closePath(); c.fill();
      if (on) { c.strokeStyle = "#fff"; c.lineWidth = 1; c.stroke(); }
      return;
    }
    if (on) HANDLES(o).map(p => XY(v, p)).forEach(p => {
      c.beginPath(); c.arc(p.x, p.y, 4.5, 0, 7); c.fillStyle = "#0a0a0a"; c.fill(); c.strokeStyle = LINE; c.lineWidth = 1.5; c.stroke();
    });
  }
  function paintAll(v, c, W) {
    if (!ready(v)) return;
    const pad = v.pad, f = pad.draft;
    c.save();
    v.st.items.forEach(o => paint(c, v, o, W, o === pad.sel));
    if (f && f.v === v) paint(c, v, {...style(f.k), k: f.k, pts: f.cur ? [...f.pts, f.cur] : f.pts}, W, true);
    c.restore();
  }
  const cursor = (v, x, y) => v.pad.tool ? "crosshair" : v.pad.drag ? "grabbing" : ready(v) && hit(v, x, y) ? "pointer" : null;

  // ---------- uji kena
  const dseg = (x, y, a, b) => {
    const dx = b.x - a.x, dy = b.y - a.y, L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, ((x - a.x) * dx + (y - a.y) * dy) / L)) : 0;
    return Math.hypot(x - a.x - t * dx, y - a.y - t * dy);
  };
  const inBox = (x, y, x0, x1, ys) => x >= Math.min(x0, x1) - 3 && x <= Math.max(x0, x1) + 3 && y >= Math.min(...ys) - 3 && y <= Math.max(...ys) + 3;
  function hitBody(v, o, x, y) {
    const q = o.pts.map(p => XY(v, p));
    if (q.some(p => p.x == null || p.y == null)) return false;
    if (o.k === "trend" || o.k === "path") return q.slice(1).some((p, i) => dseg(x, y, q[i], p) <= HIT);
    if (o.k === "up" || o.k === "down") { const z = .5 + wd(o) * .25; return inBox(x, y, q[0].x - 9 * z, q[0].x + 9 * z, [q[0].y, q[0].y + (o.k === "up" ? 22 : -22) * z]); }
    return inBox(x, y, q[0].x, q[1].x, q.map(p => p.y));
  }
  function hit(v, x, y) {
    const sel = v.pad.sel, items = v.st.items;
    if (sel && sel.pts.length > 1 && items.includes(sel)) {
      const h = HANDLES(sel).map(p => XY(v, p)).findIndex(p => p.x != null && p.y != null && Math.hypot(x - p.x, y - p.y) <= HIT + 2);
      if (h >= 0) return {o: sel, h};
    }
    for (let i = items.length - 1; i >= 0; i--) if (hitBody(v, items[i], x, y)) return {o: items[i], h: -1};
    return null;
  }

  // ---------- ubah bentuk
  function moveHandle(o, h, p, step) {
    const pts = o.pts;
    if (isPos(o)) {
      const L = o.k === "long", [e, t, s] = pts;
      if (h === 0) {
        const v = Math.max(Math.min(t[1], s[1]), Math.min(Math.max(t[1], s[1]), p[1])), t0 = Math.min(p[0], t[0] - step);
        pts[0] = [t0, v]; pts[2] = [t0, s[1]];
      }
      if (h === 1) pts[1] = [t[0], L ? Math.max(p[1], e[1]) : Math.min(p[1], e[1])];
      if (h === 2) pts[2] = [s[0], L ? Math.min(p[1], e[1]) : Math.max(p[1], e[1])];
      if (h === 3) pts[1] = [Math.max(p[0], e[0] + step), t[1]];
    } else if (isBox(o) && h === 2) { pts[0] = [p[0], pts[0][1]]; pts[1] = [pts[1][0], p[1]]; }
    else if (isBox(o) && h === 3) { pts[1] = [p[0], pts[1][1]]; pts[0] = [pts[0][0], p[1]]; }
    else pts[h] = p;
  }
  function moveAll(g, x, y) {
    const v = g.v, dl = Math.round((x - g.x) / v.k()[1]);
    const np = g.orig.map(([t, p]) => [dl ? l2t(v, t2l(v, t) + dl) : t, v.y2p(v.p2y(p) + y - g.y)]);
    if (np.every(p => p.every(Number.isFinite))) g.o.pts = np;
  }

  // warna & tebal terakhir diingat per alat
  const style = k => { try { const r = JSON.parse(localStorage.getItem("qlt-drawstyle") || "{}")[k]; return r && typeof r === "object" ? {...(hex(r.c) && {c: r.c}), ...(hex(r.c2) && {c2: r.c2}), ...(r.w && {w: r.w})} : {}; } catch (e) { return {}; } };
  const keepStyle = o => { try { const r = JSON.parse(localStorage.getItem("qlt-drawstyle") || "{}"); r[o.k] = {c: o.c, c2: o.c2, w: o.w}; localStorage.setItem("qlt-drawstyle", JSON.stringify(r)); } catch (e) {} };

  // ---------- membuat
  function position(v, k, p) {                   // awal: SL 2×ATR, TP 4×ATR; lalu geser sesuka hati
    const s = k === "long" ? 1 : -1, r = v.risk(p[1]), w = Math.max(v.minBars, Math.round(v.W() / v.k()[1] * .15));
    return [p, [l2t(v, t2l(v, p[0]) + w), p[1] + s * 2 * r], [p[0], p[1] - s * r]];
  }
  function finish(pad, v, k, pts) {
    const before = copy(v.st.items), o = {...style(k), k, pts};
    v.st.items.push(o); pad.draft = null; setTool(pad, null); pad.sel = o; pad.selV = v; bar(pad); commit(v.st, before);
  }
  function cancel(pad) { pad.draft = null; setTool(pad, null); }
  function endPath(pad) { const f = pad.draft; if (f.pts.length > 1) finish(pad, f.v, f.k, f.pts); else cancel(pad); }
  function place(pad, v, p) {
    if (pad.draft && pad.draft.v !== v) { const o = pad.draft.v; pad.draft = null; o.redraw(); }   // pindah grafik: mulai lagi di sini
    const k = pad.tool;
    if (NPT[k] === 1) return finish(pad, v, k, k === "long" || k === "short" ? position(v, k, p) : [p]);
    if (!pad.draft) pad.draft = {k, v, pts: []};
    const f = pad.draft, last = f.pts.at(-1);
    if (last && last[0] === p[0] && last[1] === p[1]) return;
    f.pts.push(p); f.cur = null;
    if (f.pts.length >= NPT[k]) finish(pad, v, k, f.pts);
    v.redraw();
  }
  function setTool(pad, t) { pad.tool = t; if (t) pad.sel = null; bar(pad); pad.views.forEach(v => v.redraw()); }
  function remove(pad) {
    const st = pad.sel && Object.values(STORES).find(x => x.items.includes(pad.sel));
    if (!st) return;
    const before = copy(st.items);
    st.items = st.items.filter(o => o !== pad.sel); pad.sel = null; pad.drag = null; bar(pad); commit(st, before);
  }

  // ---------- tetikus / sentuh (fase capture supaya grafik tidak ikut bergeser)
  const local = (v, e) => { const r = v.host.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  function bind(v) {
    const pad = v.pad; let block = false, lastClick = null;
    v.host.addEventListener("pointerdown", e => {
      block = false;
      if (!ready(v) || e.button > 0 || e.target.closest(".drawbar,.drawpanel")) return;
      const [x, y] = local(v, e);
      if (x < 0 || y < 0 || x >= v.W() || y >= v.H()) return;
      document.activeElement?.blur?.();           // supaya Delete/Esc/Ctrl+Z langsung bekerja
      if (pad.tool) {
        block = true;
        const p = at(v, x, y); if (!p) return;
        const dbl = pad.draft && pad.draft.v === v && pad.draft.k === "path" && lastClick && e.timeStamp - lastClick.t < 350 && Math.hypot(x - lastClick.x, y - lastClick.y) < 6;
        lastClick = {t: e.timeStamp, x, y};
        if (dbl) return endPath(pad);
        pad.down = {x, y}; place(pad, v, p); return;
      }
      const h = hit(v, x, y);
      if (h) { block = true; pad.sel = h.o; pad.selV = v; pad.drag = {v, st: v.st, o: h.o, h: h.h, x, y, orig: copy(h.o.pts), before: copy(v.st.items), moved: false}; }
      else pad.sel = null;
      bar(pad); pad.views.forEach(w => w.redraw());
    }, true);
    const stop = e => { if (block) { e.stopPropagation(); if (e.type === "touchstart" && e.cancelable) e.preventDefault(); } };
    ["mousedown", "touchstart", "dblclick"].forEach(t => v.host.addEventListener(t, stop, {capture: true, passive: false}));
    v.host.addEventListener("contextmenu", e => { if (pad.tool) { e.preventDefault(); if (pad.draft && pad.draft.k === "path") endPath(pad); else cancel(pad); } });
    if (v.setCursor) v.host.addEventListener("pointermove", e => { const [x, y] = local(v, e); v.setCursor(x < v.W() && y < v.H() ? cursor(v, x, y) : null); });
  }
  const active = () => PADS.find(p => p.page === current);
  window.addEventListener("pointermove", e => {
    const pad = active(), g = pad && pad.drag, f = pad && pad.draft;
    if (g) {
      const [x, y] = local(g.v, e);
      if (!g.moved && Math.hypot(x - g.x, y - g.y) < 3) return;
      g.moved = true;
      const p = at(g.v, x, y); if (!p) return;
      if (g.h >= 0) moveHandle(g.o, g.h, p, g.v.step); else moveAll(g, x, y);
      redraw(g.st); PADS.forEach(panelVals);
    } else if (f && ready(f.v)) { f.cur = at(f.v, ...local(f.v, e)); f.v.redraw(); }
  });
  const onUp = e => {
    const pad = active(); if (!pad) return;
    const g = pad.drag, f = pad.draft;
    if (g) { pad.drag = null; if (g.moved) commit(g.st, g.before); }
    else if (f && pad.down && NPT[f.k] === 2 && f.pts.length === 1) {       // tekan-geser-lepas juga boleh
      const [x, y] = local(f.v, e);
      if (Math.hypot(x - pad.down.x, y - pad.down.y) > 8) { const p = at(f.v, x, y); if (p) place(pad, f.v, p); }
    }
    pad.down = null;
  };
  ["pointerup", "pointercancel"].forEach(t => window.addEventListener(t, onUp));
  window.addEventListener("keydown", e => {
    const pad = active();
    const ae = document.activeElement;
    if (!pad || (/^(INPUT|SELECT|TEXTAREA)$/.test(ae?.tagName || "") && ae.type !== "color")) return;
    if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "z") { e.preventDefault(); undo(pad); }
    else if (e.key === "Escape" && (pad.tool || pad.sel)) { e.stopImmediatePropagation(); if (pad.tool) cancel(pad); else { pad.sel = null; bar(pad); pad.views.forEach(v => v.redraw()); } }
    else if (e.key === "Enter" && pad.draft && pad.draft.k === "path") { e.preventDefault(); endPath(pad); }
    else if ((e.key === "Delete" || e.key === "Backspace") && pad.sel) { e.preventDefault(); remove(pad); }
  }, true);

  // ---------- toolbar
  function bar(pad) {
    pad.el.querySelectorAll("button[data-k]").forEach(b => b.classList.toggle("on", b.dataset.k === pad.tool));
    pad.el.querySelector(".del").disabled = !pad.sel;
    panel(pad);
  }

  // ---------- panel setelan gambar terpilih (pips, harga, warna, tebal)
  const NAME = {trend: "Garis tren", short: "Posisi short", long: "Posisi long", rect: "Kotak", path: "Jalur panah", range: "Ukur harga & waktu", up: "Panah naik", down: "Panah turun"};
  // terima "12,5" "12.5" "4,200.50" "4.200,50"
  function parse(t, ref) {
    t = String(t).replace(/\s/g, "");
    // "4,200" / "4.200" bisa ribuan atau desimal: untuk harga pilih yang paling dekat dengan harga sekarang
    if (ref > 0 && /^\d{1,3}[.,]\d{3}$/.test(t)) {
      const a = Number(t.replace(/[.,]/, "")), b = Number(t.replace(",", ".")), far = x => Math.abs(Math.log(x / ref));
      return far(a) < far(b) ? a : b;
    }
    const c = t.lastIndexOf(","), d = t.lastIndexOf(".");
    if (c >= 0 && d >= 0) t = c > d ? t.replace(/\./g, "").replace(",", ".") : t.replace(/,/g, "");
    else if (/^-?\d{1,3}(,\d{3})+$/.test(t) && !/^-?0,/.test(t)) t = t.replace(/,/g, "");
    else t = t.replace(",", ".");
    return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(t) ? Number(t) : NaN;
  }
  // kolom per jenis: [id, label, ambil(o, pip), terapkan(o, nilai, pip) -> pesan galat | undefined, satuan]
  function fields(o) {
    const P = i => o.pts[i][1], set = (q, i, p) => { q.pts[i] = [q.pts[i][0], p]; };
    if (isPos(o)) {
      const s = o.k === "long" ? 1 : -1;
      const lvl = (id, i, dir, nm) => [
        [id + "p", nm, (q, pip) => Math.abs(q.pts[i][1] - q.pts[0][1]) / pip, (q, n, pip) => n > 0 ? set(q, i, q.pts[0][1] + dir * n * pip) : "Pips harus lebih dari 0", "pips"],
        [id, "harga " + nm, q => q.pts[i][1], (q, n) => (n - q.pts[0][1]) * dir > 0 ? set(q, i, n) : `Harga ${nm} harus di ${dir > 0 ? "atas" : "bawah"} entry`, "px"]];
      return [["e", "Entry", () => P(0), (q, n) => { if (!(n > 0)) return "Harga tidak valid"; const d = n - q.pts[0][1]; q.pts = q.pts.map(([t, p]) => [t, p + d]); }, "px"],
        ...lvl("tp", 1, s, "TP"), ...lvl("sl", 2, -s, "SL")];
    }
    if (o.k === "trend" || isBox(o)) return [
      ["dp", "Selisih", (q, pip) => (q.pts[1][1] - q.pts[0][1]) / pip, (q, n, pip) => set(q, 1, q.pts[0][1] + n * pip), "pips"],
      ["a", "Harga awal", q => q.pts[0][1], (q, n) => n > 0 ? set(q, 0, n) : "Harga tidak valid", "px"],
      ["b", "Harga akhir", q => q.pts[1][1], (q, n) => n > 0 ? set(q, 1, n) : "Harga tidak valid", "px"]];
    if (o.k === "up" || o.k === "down") return [["a", "Harga", q => q.pts[0][1], (q, n) => n > 0 ? set(q, 0, n) : "Harga tidak valid", "px"]];
    return [];
  }
  const ownerOf = o => Object.values(STORES).find(x => x.items.includes(o));
  function edit(pad, fn) {                       // satu perubahan = satu langkah Ctrl+Z
    const o = pad.sel, st = o && ownerOf(o); if (!st) return;
    const before = copy(st.items), err = fn(o, st);
    if (err) { st.items.forEach((x, i) => Object.assign(x, before[i])); toast(err); panelVals(pad); return; }
    if (JSON.stringify(before) !== JSON.stringify(st.items)) commit(st, before);
    panelVals(pad);
  }
  function panel(pad) {
    const o = pad.sel, st = o && ownerOf(o);
    if (!o || !st || !pad.selV || pad.selV.st !== st) { if (pad.pn) { const n = pad.pn; pad.pn = pad.pnFor = null; n.remove(); } return; }
    if (pad.pn && pad.pnFor === o) return panelVals(pad);
    const same = pad.pn && pad.pnK === o.k && pad.pnV === pad.selV && pad.pnIx === st.items.indexOf(o) && !pad.drag;   // mis. setelah Ctrl+Z
    const pos = same ? [pad.pn.offsetLeft, pad.pn.offsetTop] : null;
    if (pad.pn) pad.pn.remove();
    const n = document.createElement("div"); n.className = "drawpanel";
    pad.pn = n; pad.pnFor = o; pad.pnK = o.k; pad.pnV = pad.selV; pad.pnIx = st.items.indexOf(o);
    const F = fields(o), sw = (key, nm) => `<div class="row"><span>${nm}</span><span class="sw" data-c="${key}">${SWATCH.map(c => `<i data-v="${c}" style="background:${c}" title="${c}"></i>`).join("")}<input type="color" title="Warna lain"></span></div>`;
    n.innerHTML = `<div class="hd"><b>${NAME[o.k]} · ${esc(st.sym)}</b><button class="x" title="Tutup (Esc)" aria-label="Tutup">×</button></div>` +
      F.map(([id, nm, , , u]) => `<label class="row"><span>${nm}</span><span><input data-f="${id}" inputmode="decimal" autocomplete="off"><em>${u === "pips" ? "pips" : ""}</em></span></label>`).join("") +
      (isPos(o) ? '<div class="row"><span>R:R</span><b data-rr></b></div>' : "") +
      (F.some(f => f[4] === "pips") ? '<label class="row dimr" title="Ukuran 1 pip dalam harga untuk simbol ini"><span>1 pip =</span><span><input data-pip inputmode="decimal" autocomplete="off"><em></em></span></label>' : "") +
      (COL[o.k][1] ? sw("c", isPos(o) ? "Warna TP" : "Warna naik") + sw("c2", isPos(o) ? "Warna SL" : "Warna turun") : sw("c", "Warna")) +
      `<div class="row"><span>${o.k === "up" || o.k === "down" ? "Ukuran" : "Tebal"}</span><span class="wd">${[1, 2, 3, 4].map(w => `<button data-w="${w}" title="${w}" aria-label="Tebal ${w}"><i style="height:${w}px"></i></button>`).join("")}</span></div>`;
    pad.el.parentNode.appendChild(n);
    n.querySelector(".x").onclick = () => { pad.sel = null; bar(pad); pad.views.forEach(v => v.redraw()); };
    n.querySelectorAll("input[data-f]").forEach(inp => {
      const f = F.find(x => x[0] === inp.dataset.f);
      inp.onchange = () => edit(pad, (q, t) => { const x = parse(inp.value, f[4] === "px" ? q.pts[0][1] : 0); return Number.isFinite(x) ? f[3](q, x, t.pip) : "Angka tidak valid"; });
    });
    const pi = n.querySelector("[data-pip]");
    if (pi) pi.onchange = () => {
      const x = parse(pi.value);
      if (x > 0) { st.pip = x; st.pipSet = true; save(st); redraw(st); } else toast("Ukuran pip harus lebih dari 0");
      PADS.forEach(panelVals);
    };
    n.querySelectorAll(".sw").forEach(box => {
      const key = box.dataset.c, ci = box.querySelector("input"); let live = null;
      box.querySelectorAll("i").forEach(i => i.onclick = () => edit(pad, q => { q[key] = i.dataset.v; keepStyle(q); }));
      ci.oninput = () => { const q = pad.sel, t = q && ownerOf(q); if (!t) return; live = live || copy(t.items); q[key] = ci.value; redraw(t); };   // pratinjau
      ci.onchange = () => {
        const q = pad.sel, t = q && ownerOf(q), b = live; live = null; ci.blur();
        if (!t) return;
        if (!b) return edit(pad, z => { z[key] = ci.value; keepStyle(z); });
        q[key] = ci.value; keepStyle(q); commit(t, b);
      };
    });
    n.querySelectorAll("[data-w]").forEach(b => b.onclick = () => { b.blur(); edit(pad, q => { q.w = Number(b.dataset.w); keepStyle(q); }); });
    n.addEventListener("keydown", e => {
      if (e.target.tagName !== "INPUT") return;
      if (e.key === "Enter") { e.preventDefault(); e.target.blur(); }
      if (e.key === "Escape") { e.stopPropagation(); panelVals(pad, true); e.target.blur(); }
    });
    n.querySelectorAll("input[data-f],[data-pip]").forEach(i => i.addEventListener("focus", () => i.select()));
    panelVals(pad);
    // letak: di samping gambar, tetap di dalam grafiknya
    const par = n.offsetParent || pad.el.parentNode, pr = par.getBoundingClientRect(), hr = pad.selV.host.getBoundingClientRect(), W = pad.selV.W(), H = hr.height;
    const q = o.pts.map(p => XY(pad.selV, p)).filter(p => p.x != null && p.y != null), xs = q.map(p => p.x), ys = q.map(p => p.y);
    const put = (x, y) => { n.style.left = Math.max(0, Math.min(par.clientWidth - n.offsetWidth, x)) + "px"; n.style.top = Math.max(0, Math.min(Math.max(0, par.clientHeight - n.offsetHeight), y)) + "px"; };
    if (pos) put(...pos);
    else {
      let x = Math.max(...xs) + 70; if (!(x + n.offsetWidth <= W)) x = Math.min(...xs) - 70 - n.offsetWidth;
      if (!(x >= 0)) x = W - n.offsetWidth - 4;
      put(hr.left - pr.left + x, hr.top - pr.top + Math.max(44, Math.min(H - n.offsetHeight - 4, Math.min(...ys) || 0)));
    }
    const hd = n.querySelector(".hd"); let g = null;
    hd.onpointerdown = e => { if (e.target.closest(".x")) return; g = [e.clientX - n.offsetLeft, e.clientY - n.offsetTop]; hd.setPointerCapture(e.pointerId); e.preventDefault(); };
    hd.onpointermove = e => g && put(e.clientX - g[0], e.clientY - g[1]);
    hd.onpointerup = hd.onpointercancel = () => { g = null; };
  }
  function panelVals(pad, force) {
    const n = pad.pn, o = pad.pnFor, st = n && ownerOf(o); if (!st) return;
    const F = fields(o), v = pad.pnV, put = (i, t) => { if (force || i !== document.activeElement) i.value = t; };
    n.querySelectorAll("input[data-f]").forEach(i => {
      const f = F.find(x => x[0] === i.dataset.f), x = f[2](o, st.pip);
      put(i, f[4] === "pips" ? String(+x.toFixed(2)) : x.toFixed(v.dig));
    });
    const pi = n.querySelector("[data-pip]"); if (pi) put(pi, String(+st.pip.toPrecision(10)));
    const rr = n.querySelector("[data-rr]");
    if (rr) { const r = Math.abs(o.pts[1][1] - o.pts[0][1]) / Math.abs(o.pts[2][1] - o.pts[0][1]); rr.textContent = Number.isFinite(r) ? num(r, 2) : "—"; }
    n.querySelectorAll(".sw").forEach(b => {
      const c = (b.dataset.c === "c" ? c1(o) : c2(o)).toLowerCase();
      b.querySelectorAll("i").forEach(i => i.classList.toggle("on", i.dataset.v === c)); b.querySelector("input").value = c;
    });
    n.querySelectorAll("[data-w]").forEach(b => b.classList.toggle("on", Number(b.dataset.w) === wd(o)));
  }
  function toolbar(pad) {
    const el = pad.el, key = "qlt-drawbar" + (pad.page === "GP" ? "" : "-" + pad.page);
    el.innerHTML = `<span class="grip" title="Geser toolbar">⠿</span>` +
      TOOLS.map(([k, t, s]) => `<button data-k="${k}" title="${esc(t)}" aria-label="${esc(t)}">${s}</button>`).join("") +
      `<button class="del" disabled title="Hapus gambar terpilih (Delete)" aria-label="Hapus gambar terpilih">${ic('<path d="M6 8h16M11 8V5h6v3M8 8l1 15h10l1-15M12 12v7M16 12v7"/>')}</button>`;
    el.querySelectorAll("button[data-k]").forEach(b => b.onclick = () => { b.blur(); pad.draft = null; setTool(pad, pad.tool === b.dataset.k ? null : b.dataset.k); });
    el.querySelector(".del").onclick = e => { e.currentTarget.blur(); remove(pad); };
    const put = (x, y) => {
      const w = el.parentNode;
      el.style.left = Math.max(0, Math.min(w.clientWidth - el.offsetWidth, x)) + "px";
      el.style.top = Math.max(0, Math.min(w.clientHeight - el.offsetHeight, y)) + "px";
    };
    const grip = el.querySelector(".grip"); let g = null;
    grip.onpointerdown = e => { g = [e.clientX - el.offsetLeft, e.clientY - el.offsetTop]; grip.setPointerCapture(e.pointerId); e.preventDefault(); };
    grip.onpointermove = e => g && put(e.clientX - g[0], e.clientY - g[1]);
    grip.onpointerup = grip.onpointercancel = () => {
      if (!g) return;
      g = null; try { localStorage.setItem(key, JSON.stringify([el.offsetLeft, el.offsetTop])); } catch (e) {}
    };
    try { const p = JSON.parse(localStorage.getItem(key) || "null"); if (Array.isArray(p) && p.every(Number.isFinite)) put(...p); } catch (e) {}
    window.addEventListener("resize", () => el.offsetWidth && put(el.offsetLeft, el.offsetTop));
  }
  function pad(page, el) {
    const p = {page, el, views: [], tool: null, draft: null, sel: null, selV: null, drag: null, down: null, pn: null, pnFor: null};
    PADS.push(p); toolbar(p); bar(p);
    return p;
  }
  function addView(p, o) {
    const v = {pad: p, st: null, times: [], step: 3600, dig: 2, minBars: 5, redraw() {}, ...o};
    p.views.push(v); bind(v);
    v.sync = (symbol, times, digits) => {
      if (times.length > 1) { const g = times.slice(1).map((x, i) => x - times[i]).sort((a, b) => a - b); v.step = g[g.length >> 1]; }
      v.times = times; v.dig = digits;
      const st = store(symbol);
      if (v.st === st) return;
      if (p.draft && p.draft.v === v) p.draft = null;
      if (p.drag && p.drag.v === v) p.drag = null;
      v.st = st;
      if (p.sel && !p.views.some(w => w.st && w.st.items.includes(p.sel))) p.sel = null;
      bar(p); v.redraw();
    };
    return v;
  }
  return {
    pad,
    // grafik lightweight-charts
    lwc(p, host, chart, series) {
      let atr = 0;
      const ts = chart.timeScale();
      const v = addView(p, {host, W: () => ts.width(), H: () => host.clientHeight - ts.height(),
        k: () => { const x0 = ts.logicalToCoordinate(0), x1 = ts.logicalToCoordinate(1); return x0 == null || x1 == null ? null : [x0, x1 - x0]; },
        p2y: q => series.priceToCoordinate(q), y2p: y => series.coordinateToPrice(y), risk: q => 2 * (atr || Math.abs(q) * .005)});
      const view = {zOrder: () => "top", renderer: () => ({draw: tg => tg.useMediaCoordinateSpace(({context: c, mediaSize: m}) => paintAll(v, c, m.width))})};
      series.attachPrimitive({attached: q => { v.redraw = q.requestUpdate; }, detached() {}, updateAllViews() {}, paneViews: () => [view],
        hitTest: (x, y) => { const cur = cursor(v, x, y); return cur ? {cursorStyle: cur, externalId: "draw", zOrder: "top"} : null; }});
      return d => { atr = d.atr.at(-1)?.[1] || 0; v.sync(d.symbol, d.candles.map(c => c[0]), dig(d.candles.at(-1)[4])); };
    },
    // canvas sendiri (DEEP): o = {host, W, H, k, p2y, y2p, risk, redraw, setCursor}
    canvas(p, o) { const v = addView(p, o); v.paint = c => paintAll(v, c, v.W()); return v; },
    state: page => { const p = PADS.find(x => x.page === page); return {tool: p.tool, sel: p.sel, draft: p.draft, views: p.views}; },
    pip: sym => STORES[sym] && STORES[sym].pip,
    items: sym => STORES[sym] ? STORES[sym].items : null,
  };
})();
