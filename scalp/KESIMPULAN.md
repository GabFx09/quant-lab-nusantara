# Kesimpulan riset XAUUSD (Exness MT5)

Diperbarui: 14 November 2026. Data: M1 XAUUSD dari akun Exness MT5, Mei 2017 – November 2026
(3,37 juta bar). Semua angka dalam **USD per 0,01 lot (1 ons)**.

## Biaya akun (terukur dari tick akun)
- Spread XAUUSD hampir selalu **$0,168** (tampil sebagai "1.8"). Melebar s/d ~$0,48 di jam rollover 21–23 UTC.
- Tanpa komisi, tapi spread tetap biaya: BUY dibuka di ask, SELL di bid. Setiap trade langsung minus ~$0,17.
- Swap long −471,7 poin = **−$0,47 per malam** (Rabu 3×). Swap short 0.
- Backtest memakai spread per bar = maks(spread historis, $0,168).

## Aturan backtest (meniru backtest.js di terminal Parapat FX)
- Sinyal di penutupan bar, eksekusi di open bar berikutnya. BUY di ask, SELL di bid.
- Stop-and-reverse: sinyal berlawanan menutup posisi lalu (jika lolos filter) langsung membalik.
- EMA standar (k = 2/(n+1)). OBV TV = port 1:1 dari obvTvSeq() (sudah diverifikasi identik).

## Hasil utama
| Strategi | TF | Trade | PF | Total | Max DD | Sebelum 2025 |
|---|---|---|---|---|---|---|
| EMA 9/21 SAR | M2 | 79.187 | 0,85 | −$15.112 | −$15.266 | rugi tiap tahun |
| EMA 9/21 + EMA200 + sesi | M2 | 24.096 | 0,89 | −$3.899 | −$4.048 | – |
| EMA 9/21 + EMA200 + sesi | M15 | 3.237 | 0,97 | −$409 | −$1.169 | −$988 |
| EMA 9/21 | M30 | 5.011 | 1,04 | +$885 | −$1.597 | −$1.234 |
| EMA 9/21 + EMA200 + OBV TV searah | M30 | 2.291 | 1,08 | +$995 | −$738 | −$205 |
| OBV TV (biru buy / merah sell) | M30 | 13.054 | 0,92 | −$4.044 | −$4.966 | −$4.234 |
| EMA 9/21 | H1 | 2.493 | 1,12 | +$2.083 | −$849 | +$111 |
| **EMA 9/21 + EMA200 + sesi** | **H1** | **890** | **1,21** | **+$1.270** | **−$518** | **+$217** |
| **EMA 9/21 + EMA200 + OBV TV searah** | **H1** | **1.102** | **1,19** | **+$1.511** | **−$591** | **+$78** |
| OBV TV | H1 | 6.836 | 0,95 | −$1.638 | −$2.667 | −$2.289 |
| OBV TV + EMA200 | H1 | 3.429 | 1,01 | +$200 | −$1.249 | −$961 |
| EMA + EMA200 + bias OBV TV H4 | H1 | 435 | 0,92 | −$227 | −$535 | −$190 |

## Kesimpulan
1. **Timeframe kecil (M1–M15) tidak layak** untuk EMA cross: tanpa biaya hasilnya ~nol, spread membuatnya rugi.
2. **Kandidat terbaik: H1, EMA 9/21 + filter EMA 200** (opsional: entry hanya sesi London/NY 07–20 UTC
   atau konfirmasi OBV TV searah). PF ~1,2, drawdown ~−$500–600 per 0,01 lot.
3. **Edge belum terbukti**: t-stat ~1,3–1,4 (< 2). Hampir semua keuntungan dari tren emas 2025–2026;
   sebelum 2025 hanya ~+$80 s/d +$220 dalam 7,7 tahun.
4. **OBV TV sebagai sinyal entry sendiri merugi** (M30 & H1). Sebagai **konfirmasi** EMA cross sedikit membantu
   di M30, hampir netral di H1. Bias OBV TV H4 sebagai filter justru memperburuk.
5. **Siklus kalender** (hari, bulan, jadwal strategi per hari) tidak berulang dan merusak hasil di walk-forward.
   Satu-satunya pola waktu yang konsisten: **hindari 16:00–21:00 UTC** untuk scalping.
6. Jangan dipakai di akun real sebelum **forward test di akun demo minimal 3–6 bulan**.

## EA MQL5 untuk forward test (demo)
`mt5/QuantLab_EMA_H1.mq5` (sudah terpasang & terkompilasi di Experts\QuantLab terminal Exness). Satu EA, 3 varian
(magic 921001/921002/921003), stop-and-reverse, menolak akun real kecuali `Izinkan_Akun_Real` dinyalakan.

| Varian | Aturan | Backtest Python H1 2017–2026 |
|---|---|---|
| 1 | EMA 9/21 cross + EMA200 + OBV TV searah | 1.102 trade, PF 1,19, +$1.511, DD −$591 |
| 2 | EMA 9/21 cross + EMA200 + entry sesi 07–20 UTC | 890 trade, PF 1,21, +$1.270, DD −$518 |
| 3 | EMA 9/21 cross + EMA200 saja | 1.319 trade, PF 1,18, +$1.575, DD −$563 |

## Modal kecil ($100) — tidak layak (scalp/risk_sim.py)
- Lot 0,01 tanpa SL: akun HABIS di ketiga varian, baik mulai 2017, 2023, maupun 2025.
- Risiko 10% dengan SL 2×ATR H1: sejak 2025 semua trade terlewat (ATR H1 2026 ≈ $19, jadi SL ≈ $38 > $10 risiko);
  mulai 2017 saldo jatuh ke ~$30 (maxDD ~90%).
- Kalah beruntun terpanjang 17–19 trade; maxDD per 0,01 lot −$518 s/d −$591 (terjadi 2025–26).
- Modal realistis untuk 0,01 lot: ≥ ~$2.000 (DD ~30%); dengan risiko 1–2% per trade dan SL 2×ATR: ~$2.000–4.000.

## File
- `scalp/ema_sar.py` — EMA cross stop-and-reverse.
- `scalp/ema_filter.py` — + filter EMA 200 & sesi.
- `scalp/obv_tv.py` — OBV TV (port terminal) + perbandingan strategi M30/H1.
- `scalp/cycles.py` — siklus kalender & walk-forward.
- `scalp/engine.py`, `scalp/research.py` — mesin scalping & walk-forward awal.

## Update 28 November 2026: filter konfirmasi & "masuk setelah sinyal gagal" (XAUUSD, scalp/ema_filters.py, after_fail.py)
- Peluang sinyal "jalan" (1 ATR searah sebelum 1 ATR melawan) tetap 44-47% dengan filter apa pun.
- Close lilin kuat / body besar saat cross MEMPERBURUK hasil (entry di pucuk).
- H1, keluar di cross berlawanan, per 0,01 lot: EMA200 saja PF 1,24 t 1,83 DD -$547;
  + jangan kejar (<1 ATR dari EMA21) PF 1,47 t 2,32 DD -$305;
  + jangan kejar + setelah 2 sinyal gagal beruntun PF 1,76 t 3,05 DD -$144 (453 trade).
  Masuk setelah 1 sinyal BERHASIL justru rugi (PF 0,88-0,97).
- Mesin terminal (dengan swap): ema_smart Sharpe 0,86, t 2,64, maxDD -10% vs ema_cross Sharpe 0,49, t 1,49, DD -23%.
- Belum lolos Bonferroni (~44 uji, ambang t ~3,2); paruh pertama (2017-2022) hanya sedikit positif.
- EA v1.20: input Jangan_Kejar, Min_Gagal_Beruntun (default 2), ADX_Min (default mati), varian default 3.

## Update 28 Nov: aturan EMA smart di pair lain

Script: `ema_smart_multi.py` dan `ema_smart_multi_long.py`, mesin Quant Lab dengan spread dan swap Exness.

Varian "+kejar+2 gagal" = EMA200 + jarak <1 ATR + setelah 2 sinyal gagal. Sh1/Sh2 = Sharpe paruh data pertama/kedua.

| Simbol | H1 Sharpe (t) | H1 Sh1 / Sh2 | H4 Sharpe (t) |
|---|---|---|---|
| XAUUSD | **0,72 (2,57)** | 0,35 / 1,02 | 0,46 (1,64) |
| ETHUSD | 0,62 (1,62) | 0,50 / 0,86 | −0,10 |
| US30 | 0,41 (1,20) | 0,29 / 0,69 | −0,10 |
| BTCUSD | 0,22 (0,57) | 0,41 / −0,18 | 0,47 (1,69) |
| USTEC | 0,12 | | 0,29 |
| US500 | −0,09 | | 0,06 |
| JP225 | −0,35 | | 0,12 |
| XAGUSD | −0,23 | | −0,19 |
| UK100 | −0,50 | | −0,43 |

Kesimpulan:
- Hanya XAUUSD H1 yang konsisten: positif di kedua paruh data dan filter memperbaiki hasil di setiap tahap.
- ETHUSD H1 dan US30 H1 positif, tapi t < 2. Di H4 keduanya negatif, jadi kemungkinan kebetulan.
- Crypto H4 lebih baik dengan EMA cross biasa long-only (BTC Sharpe 0,69, t 2,47). Filter "setelah gagal" justru merusak ETH H4.
- Indeks (UK100, US500, US30, JP225, USTEC) dan XAGUSD: EMA cross rugi atau impas setelah biaya. Filter hanya mengecilkan drawdown, tidak menciptakan edge.

### Berapa kali gagal yang terbaik per pair? (`ema_fails_grid.py`, gagal 0–4x, dengan/tanpa jangan kejar)

Total sekitar 180 kombinasi, jadi ambang Bonferroni t ≈ 3,6. Tidak ada yang lolos. Pilih **area** yang stabil, bukan satu angka terbaik.

| Pair | Setelan terbaik | Sharpe (t) | Paruh 1 / 2 | Catatan |
|---|---|---|---|---|
| XAUUSD H1 | jangan kejar, gagal 1–4x | 0,72–0,75 (t ~2,6) | positif semua | Stabil di semua jumlah gagal |
| ETHUSD H1 | tanpa jangan kejar, gagal 2–4x | 0,79–1,01 (t 2,1–2,65) | 1,16 / 0,84 (3x) | Kandidat kedua |
| BTCUSD H4 | tanpa jangan kejar, gagal 1–3x | 0,63–0,75 (t 2,3–2,7) | 1,08 / 0,20 (2x) | Paruh 2 lemah; edge memudar |
| ETHUSD H4 | tanpa jangan kejar, setiap cross atau gagal 2x | ~0,7 (t ~2,1) | 1,1 / ~0,1 | Paruh 2 ≈ 0 |
| US30 / USTEC H1 | gagal 2–4x | 0,4–0,5 (t ~1,2) | positif | Lemah, bisa kebetulan |
| US500, JP225, XAGUSD, UK100 | tidak ada | ≤ 0,2 atau negatif | | Jumlah gagal berapa pun tidak menolong |
