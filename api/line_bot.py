"""Private, owner-only LINE webhook. No scheduled or broadcast sending."""
import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from api import market
from http.client import HTTPSConnection
from http.server import BaseHTTPRequestHandler

TEXT = "晨盤｜LINE 推播連線測試"
TEST = "測試推播"
# One authorization for this project, independent of recipient or deployment.
CLAIM = "morning-desk-owner-test-20261213"
RETRY = str(uuid.uuid5(uuid.NAMESPACE_URL, "https://morning-desk-iota.vercel.app/" + CLAIM))
PREFIX = "/v2/bot/message/"


def signed(raw, signature, secret):
    if not secret or not signature or not signature.isascii():
        return False
    expected = base64.b64encode(hmac.digest(secret.encode(), raw, "sha256")).decode()
    return hmac.compare_digest(expected, signature)


def request(method, path, body=None, retry=None):
    conn = HTTPSConnection("api.line.me", timeout=5)
    try:
        headers = {"Authorization": "Bearer " + os.environ["LINE_CHANNEL_ACCESS_TOKEN"],
                   "Content-Type": "application/json"}
        if retry:
            headers["X-Line-Retry-Key"] = retry
        endpoint = "/v2/bot/info" if path == "info" else PREFIX + path
        conn.request(method, endpoint, json.dumps(body).encode() if body else None, headers)
        res = conn.getresponse()
        if path == "push":
            if res.status == 200 or (res.status == 409 and res.getheader("x-line-accepted-request-id")):
                return "accepted"
            return "unknown" if res.status >= 500 else "rejected"
        if res.status != 200:
            raise ValueError("preflight failed")
        return json.loads(res.read(65536))
    finally:
        conn.close()


def bot_id():
    configured = os.getenv("LINE_BOT_USER_ID", "")
    if configured:
        return configured
    expected = os.getenv("LINE_BOT_BASIC_ID", "")
    if not expected or not os.getenv("LINE_CHANNEL_ACCESS_TOKEN"):
        return ""
    info = request("GET", "info")
    uid = info.get("userId", "")
    if info.get("basicId") != expected or not re.fullmatch("U[a-f0-9]{32}", uid):
        return ""
    return uid


def preflight(content):
    # A limited quota alone cannot establish the plan's price.
    cap = int(os.environ.get("LINE_VERIFIED_FREE_LIMIT", "0"))
    if cap <= 0 or not os.getenv("LINE_CHANNEL_ACCESS_TOKEN"):
        return False
    quota = request("GET", "quota")
    if quota.get("type") != "limited" or type(quota.get("value")) is not int or quota["value"] != cap:
        return False
    used = request("GET", "quota/consumption").get("totalUsage")
    if type(used) is not int or used < 0 or used + 1 > cap * 9 // 10:
        return False
    return request("POST", "validate/push", {"messages": content}) == {}


def messages():
    return [{"type": "text", "text": TEXT}]


def connect():
    import psycopg
    return psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=4, sslmode="require")


def record(key, stop=False):
    # Commit before network I/O. Never release an ambiguous reservation.
    with connect() as db:
        row = db.execute(
            "INSERT INTO morning_line_once (id,state) VALUES (%s,%s) "
            "ON CONFLICT (id) DO NOTHING RETURNING id",
            (key, "cancelled" if stop else "reserved")).fetchone()
        if stop:
            db.execute("UPDATE morning_line_once SET state='cancelled' "
                       "WHERE id=%s AND state='reserved'", (key,))
        return bool(row)


def claim_send(key):
    with connect() as db:
        return bool(db.execute("UPDATE morning_line_once SET state='sending' "
                               "WHERE id=%s AND state='reserved' RETURNING id", (key,)).fetchone())


def finish(key, state):
    with connect() as db:
        db.execute("UPDATE morning_line_once SET state=%s, updated_at=now() "
                   "WHERE id=%s AND state='sending'", (state, key))


def owner_event(e, owner):
    source = e.get("source", {})
    return (e.get("mode") == "active" and source.get("type") == "user"
            and source.get("userId") == owner)


def text_command(e):
    msg = e.get("message", {})
    if e.get("type") == "message" and msg.get("type") == "text":
        return msg.get("text", "").strip()
    return ""


def handle(body):
    owner = os.getenv("LINE_OWNER_USER_ID", "")
    bot = bot_id()
    if (not re.fullmatch("U[a-f0-9]{32}", owner)
            or not re.fullmatch("U[a-f0-9]{32}", bot) or body.get("destination") != bot):
        return "disabled"
    events = [e for e in body["events"] if owner_event(e, owner)]
    for e in sorted(events, key=lambda x: x.get("timestamp", 0)):
        cmd = text_command(e)
        if not e.get("webhookEventId") or not e.get("timestamp"):
            continue
        if e.get("type") == "unfollow" or cmd in ("退訂", "停止推播"):
            save(owner, "", e["timestamp"])
            if os.getenv("LINE_TEST_ENABLED") == "1":
                record(CLAIM, stop=True)
        elif cmd.startswith("訂閱 ") and os.getenv("LINE_DAILY_ENABLED") == "1":
            ids = list(dict.fromkeys(cmd.split()[1:]))
            if ids and all(code in market.NAMES for code in ids):
                save(owner, " ".join(ids), e["timestamp"])
        elif cmd == "取消測試":
            record(CLAIM, stop=True)
    if os.getenv("LINE_TEST_ENABLED") != "1":
        return "processed"
    for e in events:
        if text_command(e) != TEST or not e.get("webhookEventId"):
            continue
        if not 0 <= time.time() - e.get("timestamp", 0)/1000 <= 300:
            continue
        if not preflight(messages()):
            return "blocked"
        if not record(CLAIM) or not claim_send(CLAIM):
            return "duplicate_or_cancelled"
        state = "unknown"
        try:
            state = request("POST", "push", {"to": owner, "messages": messages()}, RETRY)
        finally:
            finish(CLAIM, state)
        return state
    return "processed"


def owner_key(owner):
    bot = bot_id()
    if not re.fullmatch("U[a-f0-9]{32}", bot):
        raise ValueError("bot identity unavailable")
    return hashlib.sha256((bot + "|" + owner).encode()).hexdigest()


def save(owner, symbols, timestamp):
    with connect() as db:
        db.execute("INSERT INTO morning_line_owner(owner_hash,symbols,event_ms) "
                   "VALUES (%s,%s,%s) ON CONFLICT(owner_hash) DO UPDATE SET "
                   "symbols=excluded.symbols,event_ms=excluded.event_ms "
                   "WHERE excluded.event_ms > morning_line_owner.event_ms OR "
                   "(excluded.event_ms = morning_line_owner.event_ms AND excluded.symbols='')",
                   (owner_key(owner), symbols, timestamp))


def subscribed(owner):
    with connect() as db:
        row = db.execute("SELECT symbols FROM morning_line_owner WHERE owner_hash=%s",
                         (owner_key(owner),)).fetchone()
        return row[0].split() if row else []


def process(raw, signature):
    if not signed(raw, signature, os.getenv("LINE_CHANNEL_SECRET")):
        return 403
    body = json.loads(raw)
    if not isinstance(body, dict) or not isinstance(body.get("events"), list):
        return 400
    if not body["events"]:
        return 200
    result = handle(body)
    print("line_owner_test", result)
    return 200


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            code = process(self.rfile.read(n), self.headers.get("X-Line-Signature")) if 0 < n <= 1048576 else 413
        except Exception:
            # Do not log request bodies, credentials or database errors.
            code = 503
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.end_headers()
