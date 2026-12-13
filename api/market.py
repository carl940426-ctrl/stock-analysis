"""Read-only public market panel. No credentials or model calls."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

TW = timezone(timedelta(hours=8))
NAMES = {
    "2330": ("台積電", "TSMC"), "2317": ("鴻海", "Foxconn"),
    "2454": ("聯發科", "MediaTek"), "2603": ("長榮海運", "長榮航運", "長榮(2603)", "Evergreen Marine"),
    "2881": ("富邦金", "Fubon Financial"), "2308": ("台達電", "Delta Electronics")
}


def read(url):
    with urlopen(Request(url, headers={"User-Agent": "MorningDesk/1.0"}), timeout=4) as r:
        data = r.read(4000001)
    if len(data) > 4000000:
        raise ValueError("oversized")
    return data


def news(symbol, end):
    names = NAMES[symbol]
    query = " OR ".join(f'"{name}"' for name in names)
    url = "https://news.google.com/rss/search?" + urlencode(
        dict(q=query, hl="zh-TW", gl="TW", ceid="TW:zh-Hant"))
    raw = read(url)
    if b"<!ENTITY" in raw.upper():
        raise ValueError("invalid feed")
    items = []
    for item in ET.fromstring(raw).findall("./channel/item"):
        try:
            stamp = parsedate_to_datetime(item.findtext("pubDate") or "")
            if stamp.tzinfo is None:
                continue
            at = stamp.astimezone(TW)
            link = (item.findtext("link") or "").strip()
            if not (end - timedelta(days=7) <= at < end and link.startswith("https://news.google.com/")):
                continue
            source = (item.findtext("source") or "").strip()
            title = (item.findtext("title") or "").removesuffix(" - " + source).strip()
            if not source or not any(n.casefold() in title.replace("臺", "台").casefold() for n in names):
                continue
            items.append(dict(title=title, source=source, link=link, at=at.isoformat()))
        except (ValueError, TypeError, OverflowError):
            continue
    seen = set()
    result = []
    for item in sorted(items, key=lambda x: x["at"], reverse=True):
        key = re.sub(r"\W", "", item["title"].casefold())
        if key not in seen and item["link"] not in seen:
            seen.update((key, item["link"]))
            result.append(item)
    return result[:15]


def quote(symbol, end):
    for row in json.loads(read("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")):
        if row["Code"] == symbol:
            date = row["Date"]
            day = datetime(int(date[:-4]) + (1911 if len(date) == 7 else 0),
                           int(date[-4:-2]), int(date[-2:]), tzinfo=TW)
            price = row["ClosingPrice"]
            if day >= end or not re.fullmatch(r"\d+(?:\.\d+)?", price):
                return None
            return dict(date=day.date().isoformat(), price=price)
    return None


def safe(fn, symbol, end):
    try:
        return fn(symbol, end)
    except Exception:
        return None


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        symbol = parse_qs(urlsplit(self.path).query).get("symbol", [""])[0]
        if symbol not in NAMES:
            self.send_error(400)
            return
        now = datetime.now(TW)
        end = now.replace(hour=0, minute=0, second=0, microsecond=0)
        with ThreadPoolExecutor(2) as pool:
            feed = pool.submit(safe, news, symbol, end)
            closing = safe(quote, symbol, end)
        data = dict(symbol=symbol, news=feed.result(), quote=closing, checked=now.isoformat(),
                    through=(end - timedelta(days=1)).date().isoformat())
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, max-age=0, s-maxage=300")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
