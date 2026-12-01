"""Notifikasi Telegram: sinyal EMA smart saat candle SELESAI (entry / close), alert, paper trading, posisi MT5.

Berjalan di thread server, jadi browser boleh tertutup, tetapi Terminal.bat, MT5, dan internet harus hidup.
Hanya membaca MT5 dan mengirim pesan ke chat yang dipilih pengguna; tidak ada order.
Token bot disimpan lokal di data_cache/terminal.db dan tidak pernah dikirim balik ke browser atau dicetak ke layar.
"""
import json
import re
import threading
import time

import pandas as pd
import requests

from . import data, quant, store

API = "https://api.telegram.org/bot{}/{}"
KINDS = {"entry": True, "exit": True, "ready": False, "alert": True, "paper": True, "mt5": False}
PAIRS = ["XAUUSD:H1", "ETHUSD:H1"]
BARS = 1900                 # <= 2000 supaya data.rates selalu segar
MAX_AGE = 24 * 3600         # sinyal/pesan lebih tua dari ini tidak dikirim
TOKEN_RE = re.compile(r"\d{6,12}:[A-Za-z0-9_-]{30,60}")

_lock = threading.RLock()
_wake = threading.Event()
_started = False
_status = {"last_sent": None, "last_error": None, "last_check": None, "errors": {}}
_mt5_pos = None             # tiket -> info posisi pada pemeriksaan sebelumnya


# ------------------------------------------------------------------ setelan
def _cfg():
    try:
        c = json.loads(store.kv_get("tg") or "{}")
    except ValueError:
        c = {}
    c["on"] = {k: bool(c.get("on", {}).get(k, v)) for k, v in KINDS.items()}
    c.setdefault("pairs", list(PAIRS))
    c.setdefault("enabled", False)
    return c


def _save(c):
    store.kv_set("tg", json.dumps(c))


def status():
    c = _cfg()
    return {"has_token": bool(c.get("token")), "bot": c.get("bot"), "chat": c.get("chat_name"), "enabled": c["enabled"],
            "on": c["on"], "pairs": c["pairs"], "pending": len(_outbox()), "running": _started, **_status}


class TgError(Exception):
    def __init__(self, msg, permanent=False, wait=0):
        super().__init__(msg)
        self.permanent, self.wait = permanent, wait


def _call(token, method, **params):
    # pesan galat requests memuat URL (berisi token), jadi tidak pernah diteruskan
    try:
        r = requests.post(API.format(token, method), json=params, timeout=15)
        js = r.json()
    except (requests.RequestException, ValueError) as e:
        raise TgError(f"Tidak bisa menghubungi Telegram ({type(e).__name__})") from None
    if js.get("ok"):
        return js["result"]
    code, desc = js.get("error_code"), str(js.get("description", ""))[:120]
    if code == 429:
        raise TgError("Telegram membatasi kiriman", wait=int(js.get("parameters", {}).get("retry_after", 30)))
    if code in (401, 404):
        raise TgError("Token bot ditolak Telegram", permanent=True)
    raise TgError(f"Telegram: {desc}", permanent=code in (400, 403))


def set_token(token):
    token = str(token or "").strip()
    if not TOKEN_RE.fullmatch(token):
        raise ValueError("Format token salah. Contoh bentuknya: 123456789:ABC... (dari @BotFather)")
    me = _call(token, "getMe")
    with _lock:
        c = _cfg()
        if c.get("token") != token:
            c.update({"chat": None, "chat_name": None, "enabled": False})
        c.update({"token": token, "bot": me.get("username")})
        _save(c)
    return status()


def _updates(c):
    if not c.get("token"):
        raise ValueError("Isi token bot dulu")
    out = {}
    for u in _call(c["token"], "getUpdates", timeout=0):
        ch = (u.get("message") or u.get("my_chat_member") or u.get("channel_post") or {}).get("chat")
        if ch:
            name = ch.get("title") or " ".join(x for x in (ch.get("first_name"), ch.get("last_name")) if x) or "?"
            out[int(ch["id"])] = name + (f" (@{ch['username']})" if ch.get("username") else "") + \
                ("" if ch.get("type") == "private" else f" [{ch.get('type')}]")
    return out


def chats():
    return {"chats": [{"id": str(k), "name": v} for k, v in _updates(_cfg()).items()]}


def set_chat(chat_id):
    c = _cfg()
    found = _updates(c)
    cid = int(chat_id)
    if cid not in found:
        raise ValueError("Chat tidak ditemukan; kirim pesan ke bot lalu cari lagi")
    with _lock:
        c = _cfg()
        c.update({"chat": cid, "chat_name": found[cid], "enabled": True})
        _save(c)
        store.kv_set("tg_state", "{}")          # mulai dari candle sekarang, tanpa sinyal lama
    _wake.set()
    return status()


def set_options(b):
    pairs = []
    for x in b.get("pairs", []):
        s, _, tf = str(x).upper().strip().partition(":")
        if not (0 < len(s) <= 20 and s.replace(".", "").isalnum() and tf in data.TF_MIN):
            raise ValueError(f"Pair tidak valid: {str(x)[:30]} (contoh: XAUUSD:H1)")
        if f"{s}:{tf}" not in pairs:
            pairs.append(f"{s}:{tf}")
    if len(pairs) > 20:
        raise ValueError("Maksimal 20 pair")
    with _lock:
        c = _cfg()
        was = c["enabled"]
        c["on"] = {k: bool(b.get("on", {}).get(k)) for k in KINDS}
        c["pairs"] = pairs
        c["enabled"] = bool(b.get("enabled")) and bool(c.get("chat"))
        _save(c)
        if c["enabled"] and not was:
            store.kv_set("tg_state", "{}")
    _wake.set()
    return status()


def clear():
    with _lock:
        store.kv_set("tg", "{}")
        store.kv_set("tg_state", "{}")
        store.kv_set("tg_outbox", "[]")
        _status.update(last_error=None, errors={})
    return status()


def test():
    c = _cfg()
    if not c.get("chat"):
        raise ValueError("Pilih chat dulu")
    _call(c["token"], "sendMessage", chat_id=c["chat"], text="✅ Quant Lab Terminal terhubung. Notifikasi sinyal akan masuk ke chat ini.")
    _status.update(last_sent=int(time.time()), last_error=None)
    return status()


# ------------------------------------------------------------------ antrean kirim (tahan restart)
def _outbox():
    try:
        return json.loads(store.kv_get("tg_outbox") or "[]")
    except ValueError:
        return []


def push(kind, text):
    """Antrekan pesan; tidak memblokir pemanggil. Aman dipanggil walau Telegram belum disetel."""
    c = _cfg()
    if not (c["enabled"] and c.get("chat") and c["on"].get(kind)):
        return False
    with _lock:
        q = _outbox()
        q.append({"t": int(time.time()), "text": text})
        store.kv_set("tg_outbox", json.dumps(q[-200:]))
    _wake.set()
    return True


def _flush():
    """Kirim antrean berurutan. Mengembalikan jeda (detik) sebelum dicoba lagi."""
    while True:
        c, q = _cfg(), _outbox()
        if not q or not c.get("chat") or not c["enabled"]:
            return 0
        m = q[0]
        if time.time() - m["t"] < MAX_AGE:
            try:
                _call(c["token"], "sendMessage", chat_id=c["chat"], text=m["text"])
                _status.update(last_sent=int(time.time()), last_error=None)
            except TgError as e:
                _status["last_error"] = str(e)
                if not e.permanent:
                    return max(e.wait, 10)
        with _lock:
            q = _outbox()
            if q and q[0] == m:
                store.kv_set("tg_outbox", json.dumps(q[1:]))


# ------------------------------------------------------------------ sinyal
def _wib(ts):
    return (pd.Timestamp(ts) + pd.Timedelta(hours=7)).strftime("%d %b %H:%M WIB")


def _closed(symbol, tf):
    """Candle yang pasti selesai: sudah ada candle sesudahnya (aman bila MT5 sempat putus dari broker)."""
    d, src = data.rates(symbol, tf, BARS)
    if not src.startswith("MT5"):
        return None
    return d.iloc[:-1], float(d.open.iloc[-1])


def signals(symbol, tf, since):
    """Pesan untuk perubahan posisi EMA smart pada candle selesai setelah `since`.
    Mengembalikan (daftar (kind, teks), waktu candle selesai terakhir) atau None bila data MT5 tidak ada."""
    r = _closed(symbol, tf)
    if r is None:
        return None
    d, next_open = r
    last = d.index[-1]
    if since is None or len(d) < 300:
        return [], last
    st, valid = quant.smart_setup(symbol, tf)
    note = "kandidat riset, belum terbukti" if valid else "BUKAN kandidat riset, hanya informasi"
    pos = quant.pos_ema_smart(d, fails=st["fails"], max_atr=st["max_atr"] or 1e9)
    at, se, c, o = quant.atr(d), quant.ema(d.close, 21), d.close.values, d.open.values
    dg = 2 if c[-1] >= 1000 else 3 if c[-1] >= 20 else 5
    step = pd.Timedelta(minutes=data.TF_MIN[tf])
    now = pd.Timestamp.now("UTC").tz_localize(None)
    out = []
    for i in range(max(1, len(d) - 500), len(d)):
        if d.index[i] <= since or pos[i] == pos[i - 1]:
            continue
        closed_at = d.index[i] + step
        late = (now - closed_at).total_seconds()
        if late > MAX_AGE:
            continue
        tail = f"\nCandle tutup {_wib(closed_at)}" + (f" (terlambat {late / 60:.0f} menit)" if late > 300 else "")
        px = o[i + 1] if i + 1 < len(d) else next_open          # open candle berikutnya = harga eksekusi aturan
        if pos[i - 1]:
            j = i - 1
            while j > 0 and pos[j - 1] == pos[i - 1]:
                j -= 1
            side, ent = int(pos[i - 1]), o[j + 1]
            out.append(("exit", f"🔔 CLOSE {'BUY' if side > 0 else 'SELL'} {symbol} {tf}\n"
                        f"EMA 9/21 cross berlawanan: aturan EMA smart keluar.\n"
                        f"Masuk {ent:.{dg}f} ({_wib(d.index[j + 1])}) → keluar {px:.{dg}f}\n"
                        f"Hasil {side * (px / ent - 1) * 100:+.2f}% sebelum spread & swap{tail}\nStatus: {note}."))
        if pos[i]:
            side, a = int(pos[i]), float(at.iloc[i])
            out.append(("entry", f"{'🟢 ENTRY BUY' if side > 0 else '🔴 ENTRY SELL'} {symbol} {tf}\n"
                        f"Harga {px:.{dg}f} · ATR {a:.{dg}f}\n"
                        f"Syarat: ≥{st['fails']}x gagal ✔, searah EMA200 ✔, "
                        + (f"jarak EMA21 {abs(c[i] - se.iloc[i]) / a:.2f} ATR (<{st['max_atr']:g}) ✔\n" if st["max_atr"] else "tanpa filter jarak\n")
                        + f"Acuan risiko 2×ATR: {px - side * 2 * a:.{dg}f}. Aturan ini tidak memakai SL; keluar saat cross berlawanan.{tail}\n"
                        f"Status: {note}. Bukan jaminan untung."))
    # siap entry: semua syarat terpenuhi bila cross berikutnya muncul (hanya saat baru berubah menjadi siap)
    if last > since and _ready(d, st) and not _ready(d.iloc[:-1], st):
        nx = -quant.fail_state(d)["live_side"]
        if pos[-1] != nx:
            out.append(("ready", f"⏳ SIAP ENTRY {'BUY' if nx > 0 else 'SELL'} {symbol} {tf}\n"
                        f"Syarat terpenuhi bila EMA 9/21 cross {'naik' if nx > 0 else 'turun'}. Belum entry.\n"
                        f"Candle tutup {_wib(last + step)}\nStatus: {note}."))
    return out, last


def _ready(d, st):
    fs = quant.fail_state(d)
    if not fs.get("live_side"):
        return False
    c, te = d.close.iloc[-1], quant.ema(d.close, 200).iloc[-1]
    nx = -fs["live_side"]
    ok = fs["next_streak"] >= st["fails"] and (c > te if nx > 0 else c < te)
    if ok and st["max_atr"]:
        ok = abs(c - quant.ema(d.close, 21).iloc[-1]) < st["max_atr"] * quant.atr(d).iloc[-1]
    return bool(ok)


def check_signals(c):
    with _lock:
        state = json.loads(store.kv_get("tg_state") or "{}")
    for p in c["pairs"]:
        s, tf = p.split(":")
        try:
            r = signals(s, tf, pd.Timestamp(state[p], unit="s") if p in state else None)
            if r is None:
                raise ValueError("MT5 tidak tersambung")
            msgs, last = r
            for kind, text in msgs:
                push(kind, text)
            ts = int(last.timestamp())
            if state.get(p) != ts:
                with _lock:
                    cur = json.loads(store.kv_get("tg_state") or "{}")
                    cur[p] = ts
                    store.kv_set("tg_state", json.dumps(cur))
            _status["errors"].pop(p, None)
        except Exception as e:
            _status["errors"][p] = str(e)[:120]


def check_mt5():
    """Posisi akun MT5 yang baru dibuka / ditutup (hanya membaca)."""
    global _mt5_pos
    m = data.mt5()
    if m is None:
        return
    with data._lock:
        raw = m.positions_get()
    if raw is None:
        return
    cur = {p.ticket: (p.symbol, "BUY" if p.type == 0 else "SELL", p.volume, p.price_open) for p in raw}
    old, _mt5_pos = _mt5_pos, cur
    if old is None:
        return
    for t in cur.keys() - old.keys():
        s, side, lot, px = cur[t]
        push("mt5", f"📥 Posisi MT5 dibuka: {side} {s} {lot:g} lot @ {px:g}")
    for t in old.keys() - cur.keys():
        s, side, lot, px = old[t]
        with data._lock:
            deals = m.history_deals_get(position=t) or []
        out = [x for x in deals if x.entry != 0]
        pl = sum(x.profit + x.swap + x.commission + getattr(x, "fee", 0.0) for x in deals)
        push("mt5", f"📤 Posisi MT5 ditutup: {side} {s} {lot:g} lot, masuk {px:g}"
             + (f" → keluar {out[-1].price:g}\nHasil bersih {pl:+.2f}" if out else ""))


# ------------------------------------------------------------------ thread
def _loop_check():
    n = 0
    while True:
        try:
            c = _cfg()
            if c["enabled"] and c.get("chat"):
                if n % 2 == 0 and any(c["on"][k] for k in ("entry", "exit", "ready")):
                    check_signals(c)
                if c["on"]["alert"]:
                    store.alerts_check()         # pesan dikirim dari alerts_check
                if c["on"]["paper"]:
                    store.paper_state()          # SL/TP dicek; pesan dikirim saat tertutup
                if c["on"]["mt5"]:
                    check_mt5()
                _status["last_check"] = int(time.time())
        except Exception as e:
            _status["last_error"] = f"{type(e).__name__}: {str(e)[:100]}"
        n += 1
        time.sleep(5)


def _loop_send():
    while True:
        try:
            wait = _flush()
        except Exception as e:
            _status["last_error"] = f"kirim: {type(e).__name__}"
            wait = 10
        _wake.clear()
        if wait:
            time.sleep(min(wait, 300))
        elif not _outbox():
            _wake.wait(30)


def start():
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop_check, daemon=True).start()
    threading.Thread(target=_loop_send, daemon=True).start()
