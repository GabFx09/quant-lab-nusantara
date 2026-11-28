"""Berita (RSS), kalender ekonomi, data makro (FRED tanpa API key), riset saham (Yahoo)."""
import csv
import io
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

from .data import cached

UA = {"User-Agent": "Mozilla/5.0 (local research terminal)"}
NEWS_FEEDS = {
    "FXStreet": "https://www.fxstreet.com/rss/news",
    "CoinDesk": "https://www.coindesk.com/arc/outboundfeeds/rss/",
    "Cointelegraph": "https://cointelegraph.com/rss",
    "Investing.com": "https://www.investing.com/rss/news_25.rss",
    "CNBC Markets": "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=10000664",
    "Kitco Gold": "https://www.kitco.com/rss/KitcoNews.xml",
}
MACRO = {
    "DGS10": "Yield obligasi AS 10 tahun (%)",
    "DGS2": "Yield obligasi AS 2 tahun (%)",
    "FEDFUNDS": "Suku bunga The Fed (%)",
    "CPIAUCSL": "Indeks harga konsumen AS (CPI)",
    "UNRATE": "Tingkat pengangguran AS (%)",
    "DTWEXBGS": "Indeks dolar AS (broad)",
    "T10YIE": "Ekspektasi inflasi 10 tahun (%)",
    "DFII10": "Yield riil AS 10 tahun (%) — penggerak utama emas",
    "M2SL": "Jumlah uang beredar M2 AS",
    "VIXCLS": "VIX",
}
_tag = re.compile(r"<[^>]+>")


def _clean(s, n=300):
    s = _tag.sub("", s or "").replace("&nbsp;", " ").strip()
    return s[:n]


def _ts(s):
    try:
        return int(parsedate_to_datetime(s).timestamp())
    except Exception:
        try:
            return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
        except Exception:
            return 0


def news(query=""):
    def one(src, url):
        try:
            root = ET.fromstring(requests.get(url, headers=UA, timeout=8).content)
        except Exception:
            return []
        items = []
        for it in root.iter("item"):
            link = (it.findtext("link") or "").strip()
            if not link.startswith(("http://", "https://")):
                continue
            items.append({"source": src, "title": _clean(it.findtext("title"), 200), "link": link,
                          "summary": _clean(it.findtext("description")), "time": _ts(it.findtext("pubDate"))})
        return items

    def load():
        with ThreadPoolExecutor(len(NEWS_FEEDS)) as ex:
            items = [i for part in ex.map(lambda kv: one(*kv), NEWS_FEEDS.items()) for i in part]
        items.sort(key=lambda i: -i["time"])
        return items
    items = cached("news", 300, load)
    if query:
        q = query.lower()
        items = [i for i in items if q in i["title"].lower() or q in i["summary"].lower()]
    return items[:150]


def calendar():
    def load():
        js = requests.get("https://nfs.faireconomy.media/ff_calendar_thisweek.json", headers=UA, timeout=15).json()
        out = []
        for e in js:
            out.append({"title": str(e.get("title", ""))[:120], "country": str(e.get("country", ""))[:5],
                        "time": _ts(e.get("date", "")), "impact": str(e.get("impact", ""))[:10],
                        "forecast": str(e.get("forecast", ""))[:20], "previous": str(e.get("previous", ""))[:20],
                        "actual": str(e.get("actual", "") or "")[:20]})
        out.sort(key=lambda e: e["time"])
        return out
    return cached("calendar", 900, load)


def macro(series):
    if series not in MACRO:
        raise ValueError("Seri tidak dikenal")

    def load():
        x = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": series},
                         headers=UA, timeout=20)
        rows = list(csv.reader(io.StringIO(x.text)))[1:]
        pts = []
        for r in rows:
            try:
                t = int(datetime.strptime(r[0], "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())
                pts.append([t, float(r[1])])
            except (ValueError, IndexError):
                continue
        return {"id": series, "name": MACRO[series], "points": pts[-3000:]}
    return cached(("macro", series), 3600, load)


def macro_summary():
    out = []
    for k, name in MACRO.items():
        try:
            p = macro(k)["points"]
            last, prev = p[-1], p[-2]
            yr = [x for x in p if x[0] <= last[0] - 365 * 86400]
            out.append({"id": k, "name": name, "last": last[1], "date": last[0], "prev": prev[1],
                        "year_ago": yr[-1][1] if yr else None})
        except Exception:
            out.append({"id": k, "name": name, "error": "tidak tersedia"})
    return out


FIELDS = ["longName", "sector", "industry", "country", "currency", "marketCap", "currentPrice", "trailingPE",
          "forwardPE", "priceToBook", "pegRatio", "dividendYield", "returnOnEquity", "returnOnAssets",
          "profitMargins", "operatingMargins", "revenueGrowth", "earningsGrowth", "debtToEquity", "currentRatio",
          "freeCashflow", "totalRevenue", "netIncomeToCommon", "beta", "fiftyTwoWeekHigh", "fiftyTwoWeekLow",
          "targetMeanPrice", "recommendationKey", "numberOfAnalystOpinions", "longBusinessSummary"]


EQ_LIST = {
    "IDX": ["BBCA.JK", "BBRI.JK", "BMRI.JK", "BBNI.JK", "TLKM.JK", "ASII.JK", "UNVR.JK", "ICBP.JK", "INDF.JK",
            "GOTO.JK", "ANTM.JK", "ADRO.JK", "PTBA.JK", "ITMG.JK", "MDKA.JK", "INCO.JK", "UNTR.JK", "AMRT.JK",
            "CPIN.JK", "KLBF.JK", "SMGR.JK", "PGAS.JK", "MEDC.JK", "BRPT.JK", "TPIA.JK", "AMMN.JK", "BREN.JK",
            "EXCL.JK", "ISAT.JK", "BUKA.JK", "ARTO.JK", "BRIS.JK", "MAPI.JK", "ACES.JK", "HRUM.JK", "TOWR.JK"],
    "AS": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "AVGO", "AMD", "NFLX", "JPM", "V", "MA",
           "BRK-B", "XOM", "LLY", "UNH", "COST", "WMT", "KO", "DIS", "INTC", "PLTR", "COIN", "MSTR"],
}


def equity(ticker):
    ticker = re.sub(r"[^A-Za-z0-9.\-^=]", "", ticker)[:20].upper()
    if not ticker:
        raise ValueError("Kode saham kosong")
    r = _equity(ticker)
    # kode IDX tanpa akhiran (mis. TLKM) -> coba TLKM.JK
    if not r["prices"] and "." not in ticker and "=" not in ticker and "^" not in ticker:
        r2 = _equity(ticker + ".JK")
        if r2["prices"]:
            return r2
    if not r["prices"]:
        raise ValueError(f"Data {ticker} tidak ditemukan di Yahoo. Saham IDX pakai akhiran .JK (mis. TLKM.JK)")
    return r


def _equity(ticker):
    def load():
        import yfinance as yf
        t = yf.Ticker(ticker)
        try:
            info = t.info or {}
        except Exception:
            info = {}
        try:
            h = t.history(period="2y", interval="1d")
        except Exception:
            import pandas as pd
            h = pd.DataFrame()
        prices = [[int(i.timestamp()), float(c)] for i, c in zip(h.index, h.Close) if c == c] if not h.empty else []
        fin = {}
        try:
            inc = t.income_stmt
            for row in ["Total Revenue", "Net Income", "Operating Income", "Diluted EPS"]:
                if row in inc.index:
                    fin[row] = {str(c.date()): (float(v) if v == v else None) for c, v in inc.loc[row].items()}
        except Exception:
            pass
        return {"ticker": ticker, "info": {k: info.get(k) for k in FIELDS if info.get(k) is not None},
                "prices": prices, "financials": fin}
    return cached(("equity", ticker), 900, load)
