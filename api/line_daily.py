"""Owner's single combined morning push. Only the authenticated scheduler may trigger it."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import hmac
from http.server import BaseHTTPRequestHandler
import os
import re
import uuid

from api import market, line_bot as bot


def now():
    return datetime.now(market.TW)


def in_window(dt):
    return dt.hour == 8 and dt.minute < 5


def section(task):
    code, end = task
    q = market.safe(market.quote, code, end)
    news = market.safe(market.news, code, end)
    price = f"{q['date']} 收盤 {q['price']} 元" if q else "無可核對的收盤價"
    if news:
        n = news[0]
        clean = " ".join(n["title"].split())[:76]
        headline = f"{n['at'][:10]} {n['source'][:24]}｜{clean}"
    else:
        headline = "新聞來源暫時無法讀取" if news is None else "近七日無相符新聞"
    return f"{market.NAMES[code][0]} {code}｜{price}\n{headline}"


def summary(ids, dt):
    end = dt.replace(hour=0, minute=0, second=0, microsecond=0)
    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(section, [(code, end) for code in ids]))
    title = f"晨盤｜{dt.date()} 臺北早報\n行情依交易日，新聞截至 {(end-timedelta(days=1)).date()} 23:59"
    footer = "查閱個股與來源 https://morning-desk-iota.vercel.app/\n回覆「退訂」停止每日推播"
    return [{"type":"text", "text":"\n\n".join([title, *rows, footer])}]


def run():
    dt = now()
    owner = os.getenv("LINE_OWNER_USER_ID", "")
    if (os.getenv("LINE_DAILY_ENABLED") != "1" or not in_window(dt)
            or not all(re.fullmatch("U[a-f0-9]{32}", x)
                       for x in (owner, os.getenv("LINE_BOT_USER_ID","")))):
        return "inactive"
    ids = bot.subscribed(owner)
    if not ids or len(ids) > 6 or not all(code in market.NAMES for code in ids):
        return "unsubscribed"
    key = "morning-desk-daily-" + dt.date().isoformat()
    content = summary(ids, dt)
    if not bot.preflight(content):
        return "blocked"
    if not bot.record(key):
        return "duplicate"
    if bot.subscribed(owner) != ids or not in_window(now()):
        bot.record(key, stop=True)
        return "cancelled"
    if not bot.claim_send(key):
        return "duplicate"
    state = "unknown"
    try:
        state = bot.request("POST", "push", {"to":owner, "messages":content},
                            str(uuid.uuid5(uuid.NAMESPACE_URL, key + bot.owner_key(owner))))
    finally:
        bot.finish(key, state)
    return state


def authorized(value):
    secret = os.getenv("LINE_CRON_SECRET", "")
    return len(secret) >= 32 and value.isascii() and hmac.compare_digest(value, "Bearer " + secret)


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if not authorized(self.headers.get("Authorization","")):
            self.send_error(403)
            return
        try:
            state = run()
            print("line_daily", state)
            code = 200 if state in ("accepted","duplicate","unsubscribed") else 503
        except Exception:
            code = 503
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()
