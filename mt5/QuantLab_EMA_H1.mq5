//+------------------------------------------------------------------+
//| QuantLab_EMA_H1.mq5                                              |
//| EMA 9/21 cross + filter EMA 200 (+ OBV TV searah / + sesi)       |
//| Stop-and-reverse, sesuai backtest Python di scalp/obv_tv.py      |
//+------------------------------------------------------------------+
#property copyright   "Quant Lab"
#property version     "1.20"
#property description "XAUUSD H1. Cross EMA cepat/lambat, searah EMA tren."
#property description "Varian 1: + warna OBV TV searah | 2: + sesi London/NY | 3: EMA 200 saja."
#property description "Posisi ditahan sampai cross berlawanan (stop-and-reverse). Default: hanya akun demo."

#include <Trade\Trade.mqh>

enum ENUM_VARIAN
  {
   V_OBV    = 1, // 1: EMA cross + EMA200 + OBV TV searah
   V_SESI   = 2, // 2: EMA cross + EMA200 + sesi London/NY
   V_EMA200 = 3  // 3: EMA cross + EMA200 saja
  };

enum ENUM_MODE_LOT
  {
   LOT_TETAP  = 0, // Lot tetap (input Lot)
   LOT_RISIKO = 1  // Lot dari risiko % saldo dan jarak SL ATR
  };

input ENUM_VARIAN   Varian            = V_EMA200;   // Varian strategi
input ENUM_MODE_LOT Mode_Lot          = LOT_RISIKO; // Cara menentukan lot
input double        Lot               = 0.01;       // Lot tetap (Mode_Lot = Lot tetap)
input double        Risiko_Persen     = 1.0;        // Risiko per trade, % saldo (Mode_Lot = risiko)
input double        SL_ATR_Kali       = 5.0;        // SL = kali x ATR(14) H1 (5 = DD terendah di backtest). 0 = tanpa SL ATR
input int           ATR_Periode       = 14;         // Periode ATR (Wilder, sama dengan backtest)
input bool          Lewati_Jika_Lot_Kecil = true;   // Lewati trade jika lot minimum melebihi risiko
input int         EMA_Cepat           = 9;       // EMA cepat
input int         EMA_Lambat          = 21;      // EMA lambat
input int         EMA_Tren            = 200;     // EMA tren (filter arah)
input int         Sesi_Mulai_UTC      = 7;       // Varian 2: jam mulai entry (UTC)
input int         Sesi_Selesai_UTC    = 20;      // Varian 2: jam akhir entry (UTC, eksklusif)
input int         Selisih_Server_UTC  = 0;       // Jam server - UTC (Exness = 0)
input int         OBV_Bar             = 5000;    // Varian 1: jumlah bar untuk menghitung OBV TV
input bool        Jangan_Kejar        = true;    // Filter: entry hanya jika close < Kejar_Maks_ATR x ATR dari EMA lambat
input double      Kejar_Maks_ATR      = 1.0;     // Jarak maksimum close ke EMA lambat (kali ATR)
input int         Min_Gagal_Beruntun  = 2;       // Entry hanya setelah N sinyal cross sebelumnya gagal beruntun. 0 = mati
input int         Gagal_Bar_Riwayat   = 3000;    // Jumlah bar riwayat untuk menghitung sinyal gagal
input double      ADX_Min             = 0;       // Filter ADX Wilder(14) minimum (mis. 25). 0 = mati
input double      SL_Darurat_Harga    = 0;       // SL darurat (jarak harga, mis. 30 = $30/ons). 0 = mati
input bool        Izinkan_Akun_Real   = false;   // Izinkan trading di akun REAL
input long        Magic_Dasar         = 921000;  // Magic = Magic_Dasar + nomor varian
input int         Deviasi_Poin        = 50;      // Slippage maksimum (poin)

CTrade   trade;
long     g_magic;
int      hFast = INVALID_HANDLE, hSlow = INVALID_HANDLE, hTrend = INVALID_HANDLE, hAdx = INVALID_HANDLE;
datetime g_lastBar = 0;
string   g_status  = "";

// ------------------------------------------------------------------ util NaN
double NaN() { return MathSqrt(-1.0); }
bool   Ok(const double x) { return MathIsValidNumber(x); }

// ------------------------------------------------------------------ OBV TV (port obvTvSeq di terminal.js)
void EmaNa(const double &src[], const int n, double &out[])
  {
   int N = ArraySize(src);
   ArrayResize(out, N);
   double k = 2.0 / (n + 1), p = NaN(), s = 0;
   int cnt = 0;
   for(int i = 0; i < N; i++)
     {
      double v = src[i];
      if(Ok(v))
        {
         if(Ok(p)) p = v * k + p * (1 - k);
         else { s += v; cnt++; if(cnt == n) p = s / n; }
        }
      out[i] = p;
     }
  }

void SmaNa(const double &x[], const int n, double &out[])
  {
   int N = ArraySize(x);
   ArrayResize(out, N);
   for(int i = 0; i < N; i++)
     {
      if(i < n - 1) { out[i] = NaN(); continue; }
      double s = 0; bool ok = true;
      for(int j = i - n + 1; j <= i; j++) { if(!Ok(x[j])) { ok = false; break; } s += x[j]; }
      out[i] = ok ? s / n : NaN();
     }
  }

void StdevNa(const double &x[], const int n, double &out[])
  {
   double m[];
   SmaNa(x, n, m);
   int N = ArraySize(x);
   ArrayResize(out, N);
   for(int i = 0; i < N; i++)
     {
      if(!Ok(m[i])) { out[i] = NaN(); continue; }
      double s = 0;
      for(int j = i - n + 1; j <= i; j++) s += (x[j] - m[i]) * (x[j] - m[i]);
      out[i] = MathSqrt(s / n);
     }
  }

// Warna OBV TV pada bar tertutup terakhir: 1 = biru (naik), -1 = merah (turun), 0 = belum ada
int ObvTvColor()
  {
   int avail = Bars(_Symbol, PERIOD_CURRENT) - 1;
   int N = MathMin(OBV_Bar, avail);
   if(N < 200) return 0;
   double h[], l[], c[];
   long   tv[];
   if(CopyHigh(_Symbol, PERIOD_CURRENT, 1, N, h) != N) return 0;
   if(CopyLow(_Symbol, PERIOD_CURRENT, 1, N, l) != N) return 0;
   if(CopyClose(_Symbol, PERIOD_CURRENT, 1, N, c) != N) return 0;
   if(CopyTickVolume(_Symbol, PERIOD_CURRENT, 1, N, tv) != N) return 0;

   double v[], rng[], dev[], smooth[], vDev[], pDev[], outp[], e1[], e2[], ma[], slow[], macd[];
   ArrayResize(v, N); ArrayResize(rng, N); ArrayResize(dev, N); ArrayResize(outp, N);
   ArrayResize(ma, N); ArrayResize(macd, N);
   double acc = 0;
   for(int i = 0; i < N; i++)
     {
      double vol = tv[i] > 0 ? (double)tv[i] : 0.0;
      if(i > 0) acc += (c[i] > c[i - 1] ? 1.0 : (c[i] < c[i - 1] ? -1.0 : 0.0)) * vol;
      v[i] = acc;
      rng[i] = h[i] - l[i];
     }
   SmaNa(v, 14, smooth);
   for(int i = 0; i < N; i++) dev[i] = Ok(smooth[i]) ? v[i] - smooth[i] : NaN();
   StdevNa(dev, 28, vDev);
   StdevNa(rng, 28, pDev);
   for(int i = 0; i < N; i++)
     {
      if(!Ok(dev[i]) || !Ok(vDev[i]) || vDev[i] == 0 || !Ok(pDev[i])) { outp[i] = NaN(); continue; }
      double sh = dev[i] / vDev[i] * pDev[i];
      outp[i] = sh > 0 ? h[i] + sh : l[i] + sh;
     }
   EmaNa(outp, 9, e1);
   EmaNa(e1, 9, e2);
   EmaNa(c, 26, slow);
   for(int i = 0; i < N; i++)
     {
      ma[i] = (Ok(e1[i]) && Ok(e2[i])) ? 2 * e1[i] - e2[i] : NaN();
      macd[i] = (Ok(ma[i]) && Ok(slow[i])) ? ma[i] - slow[i] : NaN();
     }
   // regresi linear 2 bar (x = 2, 3) lalu T-Channel
   double b = NaN(), cum = 0;
   int o = 0;
   for(int i = 0; i < N; i++)
     {
      double s = NaN();
      if(i >= 1 && Ok(macd[i - 1]) && Ok(macd[i]))
        {
         double y1 = macd[i - 1], y2 = macd[i];
         double sy = y1 + y2, sxy = 2 * y1 + 3 * y2, sx = 5, sxx = 13, L = 2;
         double m = (L * sxy - sx * sy) / (L * sxx - sx * sx);
         s = sy / L - m * sx / L + m + m * L;
        }
      double lalu = Ok(b) ? b : s;
      if(Ok(s)) cum += MathAbs(s - lalu);
      double ap = i > 0 ? cum / i : NaN();
      double baru = lalu;
      if(Ok(s) && Ok(lalu) && Ok(ap) && (s > lalu + ap || s < lalu - ap)) baru = s;
      if(Ok(b) && Ok(baru) && baru > b) o = 1;
      else if(Ok(b) && Ok(baru) && baru < b) o = -1;
      b = baru;
     }
   return o;
  }

// ------------------------------------------------------------------ posisi
ulong MyPosition(int &side)
  {
   side = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong tk = PositionGetTicket(i);
      if(tk == 0 || !PositionSelectByTicket(tk)) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      if(PositionGetInteger(POSITION_MAGIC) != g_magic) continue;
      side = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      return tk;
     }
   return 0;
  }

double NormLot(double lot)
  {
   double mn = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN), mx = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   double st = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   lot = MathMax(mn, MathMin(mx, MathRound(lot / st) * st));
   return NormalizeDouble(lot, 2);
  }

// ATR Wilder pada bar tertutup terakhir (sama dengan ewm(alpha=1/n) di backtest Python)
double AtrWilder()
  {
   int N = MathMin(1000, Bars(_Symbol, PERIOD_CURRENT) - 2);
   if(N < ATR_Periode + 2) return 0;
   double h[], l[], c[];
   if(CopyHigh(_Symbol, PERIOD_CURRENT, 1, N, h) != N || CopyLow(_Symbol, PERIOD_CURRENT, 1, N, l) != N ||
      CopyClose(_Symbol, PERIOD_CURRENT, 1, N, c) != N) return 0;
   double a = h[0] - l[0];
   for(int i = 1; i < N; i++)
     {
      double tr = MathMax(h[i] - l[i], MathMax(MathAbs(h[i] - c[i - 1]), MathAbs(l[i] - c[i - 1])));
      a += (tr - a) / ATR_Periode;
     }
   return a;
  }

// Lot dari risiko: rugi di SL = Risiko_Persen % saldo. Mengembalikan 0 jika harus dilewati.
double LotRisiko(double slJarak, string &info)
  {
   double tv = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE), ts = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double st = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP), mn = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double mx = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(tv <= 0 || ts <= 0 || slJarak <= 0) { info = "data simbol/ATR belum siap"; return 0; }
   double uangRisiko = AccountInfoDouble(ACCOUNT_BALANCE) * Risiko_Persen / 100.0;
   double rugiPerLot = slJarak / ts * tv;                       // rugi 1 lot bila SL kena
   double lot = MathFloor(uangRisiko / rugiPerLot / st + 1e-9) * st;
   if(lot < mn)
     {
      double risikoMin = mn * rugiPerLot / AccountInfoDouble(ACCOUNT_BALANCE) * 100.0;
      info = StringFormat("lot minimum %.2f = risiko %.1f%% saldo (> %.1f%%)", mn, risikoMin, Risiko_Persen);
      if(Lewati_Jika_Lot_Kecil) return 0;
      lot = mn;
     }
   lot = MathMin(lot, mx);
   info = StringFormat("lot %.2f, SL $%.2f, risiko $%.2f", lot, slJarak, lot * rugiPerLot);
   return NormalizeDouble(lot, 2);
  }

// 1 = terbuka, 0 = dilewati (aturan risiko), -1 = ditolak broker
int OpenPos(int side, string &info)
  {
   double slJarak = 0;
   if(SL_ATR_Kali > 0) slJarak = SL_ATR_Kali * AtrWilder();
   else if(SL_Darurat_Harga > 0) slJarak = SL_Darurat_Harga;
   double lot;
   if(Mode_Lot == LOT_RISIKO)
     {
      if(slJarak <= 0) { info = "mode risiko butuh SL (isi SL_ATR_Kali)"; return 0; }
      lot = LotRisiko(slJarak, info);
      if(lot <= 0) return 0;
     }
   else
     {
      lot = NormLot(Lot);
      info = StringFormat("lot %.2f%s", lot, slJarak > 0 ? StringFormat(", SL $%.2f", slJarak) : ", tanpa SL");
     }
   string cmt = StringFormat("QL V%d", (int)Varian);
   if(side > 0)
     {
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double sl = slJarak > 0 ? NormalizeDouble(ask - slJarak, _Digits) : 0;
      return trade.Buy(lot, _Symbol, 0, sl, 0, cmt) ? 1 : -1;
     }
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double sl = slJarak > 0 ? NormalizeDouble(bid + slJarak, _Digits) : 0;
   return trade.Sell(lot, _Symbol, 0, sl, 0, cmt) ? 1 : -1;
  }

// Jumlah sinyal cross GAGAL beruntun s/d bar tertutup terakhir (termasuk cross di bar itu).
// Tiap cross = trade bayangan: masuk di open bar sesudahnya, dinilai di close bar cross berikutnya
// (rugi = gagal). Sama dengan pos_ema_smart() di terminal/quant.py. -1 = data belum cukup.
int FailStreak()
  {
   int N = MathMin(Gagal_Bar_Riwayat, Bars(_Symbol, PERIOD_CURRENT) - 2);
   if(N < 50) return -1;
   double f[], s[], o[], c[];
   if(CopyBuffer(hFast, 0, 1, N, f) != N || CopyBuffer(hSlow, 0, 1, N, s) != N ||
      CopyOpen(_Symbol, PERIOD_CURRENT, 0, N + 1, o) != N + 1 || CopyClose(_Symbol, PERIOD_CURRENT, 1, N, c) != N)
      return -1;
   // f, s, c: indeks 0 = bar tertua ... N-1 = bar 1. o: indeks i+1 = open bar sesudah bar f[i]
   int streak = 0, sh = 0;
   double ent = 0;
   for(int i = 1; i < N; i++)
     {
      int g = (f[i - 1] <= s[i - 1] && f[i] > s[i]) ? 1 : ((f[i - 1] >= s[i - 1] && f[i] < s[i]) ? -1 : 0);
      if(g == 0) continue;
      if(sh != 0) streak = ((c[i] - ent) * sh < 0) ? streak + 1 : 0;
      sh = g; ent = o[i + 1];
     }
   return streak;
  }

bool InSession(datetime barOpen)
  {
   MqlDateTime t;
   TimeToStruct(barOpen - Selisih_Server_UTC * 3600, t);
   return t.hour >= Sesi_Mulai_UTC && t.hour < Sesi_Selesai_UTC;
  }

// ------------------------------------------------------------------ siklus EA
int OnInit()
  {
   g_magic = Magic_Dasar + (long)Varian;
   bool tester = (bool)MQLInfoInteger(MQL_TESTER);
   if(!tester && AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_REAL && !Izinkan_Akun_Real)
     {
      Alert("QuantLab EA: ini akun REAL. EA tidak akan trading. Pakai akun DEMO, atau nyalakan Izinkan_Akun_Real dengan sadar risiko.");
      return INIT_FAILED;
     }
   if(Period() != PERIOD_H1)
      Print("QuantLab EA: backtest dibuat untuk H1. Timeframe sekarang: ", EnumToString((ENUM_TIMEFRAMES)Period()));
   hFast  = iMA(_Symbol, PERIOD_CURRENT, EMA_Cepat, 0, MODE_EMA, PRICE_CLOSE);
   hSlow  = iMA(_Symbol, PERIOD_CURRENT, EMA_Lambat, 0, MODE_EMA, PRICE_CLOSE);
   hTrend = iMA(_Symbol, PERIOD_CURRENT, EMA_Tren, 0, MODE_EMA, PRICE_CLOSE);
   if(hFast == INVALID_HANDLE || hSlow == INVALID_HANDLE || hTrend == INVALID_HANDLE) return INIT_FAILED;
   if(ADX_Min > 0)
     {
      hAdx = iADXWilder(_Symbol, PERIOD_CURRENT, 14);
      if(hAdx == INVALID_HANDLE) return INIT_FAILED;
     }
   trade.SetExpertMagicNumber(g_magic);
   trade.SetDeviationInPoints(Deviasi_Poin);
   trade.SetTypeFillingBySymbol(_Symbol);
   g_lastBar = iTime(_Symbol, PERIOD_CURRENT, 0);      // tunggu bar baru pertama, jangan entry di tengah bar
   Comment("");
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   IndicatorRelease(hFast); IndicatorRelease(hSlow); IndicatorRelease(hTrend);
   if(hAdx != INVALID_HANDLE) IndicatorRelease(hAdx);
   Comment("");
  }

void OnTick()
  {
   datetime t0 = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(t0 == 0 || t0 == g_lastBar) return;

   double f[2], s[2], tr[2];
   if(CopyBuffer(hFast, 0, 1, 2, f) != 2 || CopyBuffer(hSlow, 0, 1, 2, s) != 2 || CopyBuffer(hTrend, 0, 1, 1, tr) != 1)
      return;                                            // data belum siap: coba lagi di tick berikutnya
   g_lastBar = t0;
   // CopyBuffer tanpa series: indeks 0 = bar lebih lama (bar 2), indeks 1 = bar 1 (baru tutup)
   double f2 = f[0], f1 = f[1], s2 = s[0], s1 = s[1], ema200 = tr[0];
   double c1 = iClose(_Symbol, PERIOD_CURRENT, 1);
   int sig = 0;
   if(f2 <= s2 && f1 > s1) sig = 1;
   else if(f2 >= s2 && f1 < s1) sig = -1;

   int obv = (Varian == V_OBV && sig != 0) ? ObvTvColor() : 0;   // hanya dibutuhkan saat ada cross
   int side;
   ulong tk = MyPosition(side);
   string aksi = "tidak ada cross";

   if(sig != 0)
     {
      aksi = sig > 0 ? "cross NAIK" : "cross TURUN";
      if(tk != 0 && side == -sig)
        {
         if(trade.PositionClose(tk)) { aksi += " -> tutup posisi lama"; tk = 0; side = 0; }
         else aksi += " -> GAGAL tutup: " + trade.ResultRetcodeDescription();
        }
      if(tk == 0)
        {
         bool trend_ok = (sig > 0 && c1 > ema200) || (sig < 0 && c1 < ema200);
         bool extra_ok = true;
         string why = "";
         if(!trend_ok) why = "melawan EMA" + IntegerToString(EMA_Tren);
         if(Varian == V_OBV && obv != sig) { extra_ok = false; why = "OBV TV tidak searah"; }
         if(Varian == V_SESI && !InSession(t0)) { extra_ok = false; why = "di luar sesi London/NY"; }
         if(trend_ok && extra_ok && Jangan_Kejar)
           {
            double a = AtrWilder();
            if(a <= 0 || MathAbs(c1 - s1) >= Kejar_Maks_ATR * a)
              { extra_ok = false; why = StringFormat("terlalu jauh dari EMA%d (%.2f > %.1f ATR)", EMA_Lambat, MathAbs(c1 - s1), Kejar_Maks_ATR); }
           }
         if(trend_ok && extra_ok && ADX_Min > 0)
           {
            double ad[1] = {0};
            if(CopyBuffer(hAdx, 0, 1, 1, ad) != 1 || ad[0] <= ADX_Min)
              { extra_ok = false; why = StringFormat("ADX %.1f <= %.1f", ad[0], ADX_Min); }
           }
         if(trend_ok && extra_ok && Min_Gagal_Beruntun > 0)
           {
            int fs = FailStreak();
            if(fs < Min_Gagal_Beruntun)
              { extra_ok = false; why = fs < 0 ? "riwayat belum cukup" : StringFormat("baru %d sinyal gagal beruntun (< %d)", fs, Min_Gagal_Beruntun); }
           }
         if(trend_ok && extra_ok)
           {
            string info = "";
            int r = OpenPos(sig, info);
            if(r > 0) aksi += (sig > 0 ? " -> BUY (" : " -> SELL (") + info + ")";
            else if(r == 0) aksi += " -> dilewati: " + info;
            else aksi += " -> GAGAL buka: " + trade.ResultRetcodeDescription();
           }
         else aksi += " -> tidak entry (" + why + ")";
        }
     }
   g_status = StringFormat("QuantLab EMA H1 · Varian %d · magic %I64d\nBar %s | EMA%d %.2f  EMA%d %.2f  EMA%d %.2f  close %.2f%s\nAksi: %s",
                           (int)Varian, g_magic, TimeToString(t0), EMA_Cepat, f1, EMA_Lambat, s1, EMA_Tren, ema200, c1,
                           Varian == V_OBV ? StringFormat("  OBV TV %s", obv > 0 ? "BIRU" : obv < 0 ? "MERAH" : "-") : "",
                           aksi);
   Comment(g_status);
   if(sig != 0) Print(g_status);
  }
//+------------------------------------------------------------------+
