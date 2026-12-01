# Quant Lab Terminal

Terminal riset pribadi bergaya Fincept Terminal. Jalan di komputer sendiri, di `http://127.0.0.1:8765` (bila port itu dipakai aplikasi lain, otomatis pindah ke 8766, dst.; alamatnya tampil di jendela).

**Cara menjalankan:** klik dua kali `Terminal.bat` di folder proyek, atau jalankan `python -m terminal.server`.

## Modul
| Menu | Isi | Sumber data |
|---|---|---|
| Dashboard | Watchlist bid/ask/spread, pasar global, sinyal H4, berita | MT5 Exness, Yahoo |
| Grafik & Sinyal | Candlestick, EMA 9/21/200, RSI, penanda sinyal strategi, auto refresh | MT5 (cadangan: Binance/Yahoo) |
| Scanner | Status EMA, RSI, ATR, dan posisi strategi untuk semua simbol di H1/H4/D1 | MT5 |
| Backtest | 6 strategi; biaya spread historis per bar dan swap; uji paruh 1 vs 2; hasil per tahun; daftar trade | MT5 |
| Analitik Risiko | Volatilitas, Sharpe, max drawdown, VaR/CVaR 95%, korelasi, portofolio | MT5 harian |
| Kalkulator Lot | Lot dari % risiko memakai tick value MT5, biaya spread, swap per malam, R:R, winrate impas | MT5 |
| Berita | RSS FXStreet, CoinDesk, Cointelegraph, Investing, CNBC, Kitco | RSS publik |
| Kalender Ekonomi | Jadwal rilis data minggu ini, bisa disaring per dampak dan mata uang | faireconomy (ForexFactory) |
| Makro | Yield AS, yield riil, Fed rate, CPI, pengangguran, dolar, M2, VIX | FRED (tanpa API key) |
| Riset Saham | Fundamental, rasio, laporan laba rugi, grafik 2 tahun (IDX: `BBCA.JK`) | Yahoo (tidak resmi) |
| Paper Trading | Akun simulasi $10.000 dengan SL/TP, harga live | lokal (SQLite) |
| Jurnal | Catatan trade nyata; statistik per setup dan per simbol; kurva P/L | lokal (SQLite) |

## Tambahan (versi 3)
Tampilan gaya terminal profesional: command line (`XAUUSD GP H4`, `BTCUSD BT`, `HELP`), pita harga, dan lampu sesi pasar.

| Kode | Isi |
|---|---|
| LP | Launchpad 6 panel; watchlist bisa diubah (`WL ADD XAGUSD`) |
| MOV / CS | Peta naik-turun semua simbol MT5; kekuatan 8 mata uang |
| OPT / SEAS | Heatmap ketahanan parameter; statistik per jam/hari dengan koreksi Bonferroni |
| PORT | Backtest portofolio multi-simbol |
| MC | Monte Carlo: peluang bangkrut, drawdown, rugi beruntun |
| PERF | Analisis trading sendiri dari riwayat MT5: kebocoran per jam/simbol/lama posisi, balas dendam, overtrading |
| MULTI | 4 grafik sekaligus |
| ALRT / ACCT | Alert harga/sinyal; monitor akun MT5 (hanya baca) |
| DEEP | DeepChart order flow dari tick MT5: footprint jual×beli per level, imbalance, POC per bar, delta, CVD, volume profile (POC/VAH/VAL), time & sales. Volume = jumlah tick, arah = aturan tick (Exness tidak punya volume nyata/DOM) |
| GP sinyal | Pilihan sinyal grafik: EMA cross+EMA200, EMA smart (EMA200 + jangan kejar <1 ATR dari EMA21 + hanya setelah 2 sinyal gagal beruntun), Long di atas SMA 200, Donchian 20, Momentum 30. EMA smart juga ada di BT/RANK/PORT |
| SCAN gagal | Scanner: jumlah sinyal EMA cross gagal beruntun per pair/TF, 5 sinyal terakhir, cross aktif (hasil dalam ATR), status SIAP bila cross berikutnya = entry 'setelah 2 gagal'; filter gagal 1x/2x; pilih TF; tombol semua Market Watch |
| SCAN setelan per pair | SIAP ENTRY hanya untuk pair kandidat (`quant.SMART_SETUPS`, belum lolos uji banyak-percobaan): XAUUSD H1 = <1 ATR + 2x gagal, ETHUSD H1 = tanpa filter jarak + 3x gagal. Pair lain hanya informasi (filter "syarat terpenuhi"). Grafik sinyal EMA smart memakai setelan yang sama |
| FWD | Forward test EMA smart (XAUUSD H1, ETHUSD H1) sejak 29 Nov 2026 tanpa order; dihitung ulang dari candle MT5 yang sudah selesai, dibandingkan dengan backtest. Setelan dibekukan di `forward.py` |
| ALRT Telegram | Notifikasi Telegram dari server (browser boleh tertutup): entry/close EMA smart saat candle selesai, alert, SL/TP paper, dan (opsional) posisi MT5. Token bot disimpan lokal di `terminal.db`, tidak ikut ke GitHub. Hanya baca, tanpa order |
| Realtime | Candle GP/MULTI/LP, pita harga, watchlist, dan harga DEEP bergerak per tick MT5 lewat `/api/stream` (dibaca tiap 0,15 detik, hanya baca). EMA ikut per tick; RSI/MACD/ATR/Bollinger/VWAP/tanda dihitung ulang tiap ~2 detik. Tanda pada candle yang belum selesai bisa berubah |
| Server tahan macet | MT5 dijalankan di proses terpisah (`mt5proc.py`, hanya fungsi baca), jadi MT5 yang macet tidak membekukan server. `Terminal.bat` menyalakan ulang server yang berhenti sendiri. Catatan: `data_cache/terminal.log` |
| Gambar (GP, MULTI, DEEP) | Toolbar gambar di grafik: garis tren, posisi short/long (TP, SL, R:R), kotak, jalur panah, ukur harga & waktu, panah naik/turun. Klik gambar untuk memilih: muncul panel isi pips/harga (entry, TP, SL), warna, tebal, dan ukuran 1 pip per simbol. Geser titiknya, Delete = hapus, Esc = batal, Ctrl+Z = undo. Tersimpan per simbol (sama di GP/MULTI/DEEP) di `terminal.db`; hanya gambar, tidak mengirim order |

## Keamanan
- **Tidak ada fungsi kirim order.** Kode hanya membaca data MT5 (`copy_rates`, `symbol_info`, `tick`, `account_info`). Paper trading murni simulasi lokal.
- Server hanya bisa dibuka dari komputer ini (127.0.0.1). Permintaan dari host lain dan form lintas situs ditolak.
- Data jurnal dan paper trading tersimpan di `data_cache/terminal.db`, tidak diunggah ke mana pun.

## Tidak disertakan (dibanding Fincept)
Agen AI (butuh API key berbayar), feed real-time berbayar, order langsung ke broker (sengaja tidak ada),
opsi/derivatif, dan data institusional.
