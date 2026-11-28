# Kesimpulan riset crypto (Exness MT5, akun Pro)

Diperbarui: 15 November 2026. Data: H1 dari terminal MT5 Exness, Maret 2018 – November 2026
(data BTC sebelum 2018 rusak dan dibuang). 11 koin. Parameter standar, tidak dioptimasi.
Return per 1× notional, sudah dipotong spread per bar dan swap long akun.

## Biaya akun
| Koin | Spread median | Swap long |
|---|---|---|
| BTCUSD | ~0,04% (2026: ~0,01%) | −$16,33 per BTC per malam (≈ 9%/tahun di harga $65 ribu) |
| ETHUSD | ~0,07% | −$0,46 per ETH per malam (≈ 9%/tahun di harga $1.800) |
| XRP, BNB, ADA, DOT, DOGE, SOL | 0,17–0,31% | 0 (swap nonaktif) |
| LINK, UNI, LTC | 0,45–0,75% (LTC 2026 ~2,4%) | 0 |
Catatan: swap dihitung dengan nilai sekarang untuk seluruh sejarah, jadi beban swap 2018–2020 (harga rendah)
terlalu besar dalam %; strategi long terlihat lebih buruk daripada kenyataan di tahun-tahun awal.

## Hasil utama (median 11 koin)
| Strategi | Sharpe median | Koin positif |
|---|---|---|
| Long jika > SMA50 harian | 0,37 | 9/11 |
| Donchian 20 hari (long/kas) | 0,29 | 9/11 |
| Momentum 30 hari (long/kas) | 0,24 | 9/11 |
| EMA 9/21+EMA200 D1 | 0,19 | 8/11 |
| EMA 9/21+EMA200 H4 | 0,08 | 6/11 |
| EMA 9/21+EMA200 H1 | −1,01 | 4/11 (biaya) |
| Beli & tahan | 0,25 | – (DD ~ −90%) |

## Portofolio BTC + ETH 50/50 (koin dengan biaya terendah)
| Strategi | CAGR | Sharpe | Max DD | t-stat |
|---|---|---|---|---|
| EMA 9/21+EMA200 H4 | 35,1% | 0,84 | −48% | 2,47 |
| Long jika > SMA50 harian | 30,6% | 0,82 | −60% | 2,42 |
| Momentum 30 hari | 26,7% | 0,74 | −70% | 2,20 |
| EMA 9/21+EMA200 D1 | 24,0% | 0,73 | −57% | 2,15 |
| Beli & tahan (dengan swap) | −14,8% | 0,12 | −96% | 0,37 |
EMA H4 per tahun: 2018 +71%, 2019 +44%, 2020 +160%, 2021 +54%, 2022 +1%, 2023 −3%, 2024 +24%, 2025 +2%, 2026 +12%
(edge melemah sejak 2022).

## Musiman
- Hari: tidak ada yang signifikan (ambang |t| 2,69). Jumat & Sabtu positif di kedua paruh (t 1,9 / 1,7).
- Jam: tidak ada yang signifikan (ambang 3,08). Jam 22 UTC paling kuat (t 2,93, konsisten), tapi hanya ~3,7 bp
  per jam — lebih kecil dari spread BTC, tidak bisa diperdagangkan.

## Kesimpulan
1. Crypto adalah satu-satunya pasar di riset ini di mana **trend following lolos t > 2** dengan parameter standar,
   sejalan dengan literatur. Pakai **BTCUSD dan ETHUSD** (spread rendah), timeframe **H4 atau D1**.
2. **Jangan H1** (biaya), dan hindari altcoin dengan spread > 0,3%.
3. **Swap long Exness mahal** (~9%/tahun BTC/ETH). Strategi yang sering di kas / bisa short (swap short 0) diuntungkan.
4. Drawdown tetap besar (−48% s/d −70%) dan edge melemah sejak 2022 → ukuran posisi kecil, forward test di demo.
5. Siklus hari/jam tidak bisa dijadikan aturan.

## File
- `crypto/fetch.py` — ambil data H1 dari MT5.
- `crypto/research.py` — strategi, biaya, musiman.
