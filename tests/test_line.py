from datetime import datetime
import os, sqlite3, time, unittest, json, base64, hmac
from pathlib import Path
from unittest.mock import patch
from api import line_bot as b, line_daily as d

OWNER="U"+"a"*32
BOT="U"+"b"*32
ENV=dict(LINE_TEST_ENABLED="1",LINE_DAILY_ENABLED="1",LINE_CHANNEL_SECRET="test",
         LINE_OWNER_USER_ID=OWNER, LINE_BOT_USER_ID=BOT,LINE_CHANNEL_ACCESS_TOKEN="test",
         LINE_VERIFIED_FREE_LIMIT="100", LINE_CRON_SECRET="q"*32)
def body(text,uid=OWNER):
    return dict(destination=BOT,events=[dict(type="message",mode="active",webhookEventId="event",
        source=dict(type="user",userId=uid),timestamp=int(time.time()*1000),
        message=dict(type="text",text=text))])

class DB(sqlite3.Connection):
    def execute(self,sql,params=()):
        return super().execute(sql.replace("%s","?").replace("now()","CURRENT_TIMESTAMP"),params)


@patch.dict(os.environ,ENV,clear=True)
class Tests(unittest.TestCase):
    def setUp(self):
        db=sqlite3.connect(":memory:",factory=DB)
        db.executescript(Path("line_schema.sql").read_text().replace("now()","CURRENT_TIMESTAMP"))
        self.addCleanup(db.close)
        self.db=db
        for obj,name,val in [(b,"connect",db),(d,"now",datetime(2026,12,13,8,tzinfo=d.market.TW))]:
            p=patch.object(obj,name,return_value=val)
            p.start()
            self.addCleanup(p.stop)

    def test_webhook(self):
        raw=json.dumps(body("訂閱 2330 2317")).encode()
        sig=base64.b64encode(hmac.digest(b"test",raw,"sha256")).decode()
        self.assertEqual(b.process(raw+b" ",sig),403)
        self.assertEqual(b.process(raw,sig),200)
        self.assertEqual(b.subscribed(OWNER),["2330","2317"])
        b.handle(body("退訂"))
        b.process(raw,sig)
        self.assertFalse(b.subscribed(OWNER))

    def test_not_owner(self):
        b.handle(body("訂閱 2330", "U"+"c"*32))
        self.assertFalse(b.subscribed(OWNER))
        self.assertFalse(d.authorized("Bearer wrong"))
        self.assertTrue(d.authorized("Bearer "+"q"*32))

    @patch.object(b,"request")
    def test_quota(self,req):
        req.side_effect=[dict(type="none"),dict(type="limited",value=100),dict(totalUsage=90),
                         dict(type="limited",value=100),dict(totalUsage=10),{}]
        self.assertFalse(b.preflight(b.messages()))
        self.assertFalse(b.preflight(b.messages()))
        self.assertTrue(b.preflight(b.messages()))

    @patch.object(b,"preflight",return_value=True)
    @patch.object(b,"request",return_value="accepted")
    def test_once(self,req,pre):
        self.assertEqual(b.handle(body("測試推播")),"accepted")
        self.assertEqual(b.handle(body("測試推播")),"duplicate_or_cancelled")
        self.assertEqual(req.call_count,1)
        self.assertEqual(req.call_args.args[2],dict(to=OWNER,messages=[dict(type="text",text="晨盤｜LINE 推播連線測試")]))

    @patch.object(d.market,"safe",return_value=None)
    @patch.object(b,"preflight",return_value=True)
    @patch.object(b,"request",return_value="accepted")
    def test_daily(self,req,pre,safe):
        self.assertEqual(d.run(),"unsubscribed")
        b.handle(body("訂閱 2330 2317 2330"))
        self.assertEqual(d.run(),"accepted")
        self.assertEqual(d.run(),"duplicate")
        self.assertEqual(req.call_count,1)
        payload=req.call_args.args[2]
        self.assertEqual(len(payload["messages"]),1)
        self.assertEqual(payload["messages"][0]["text"].count("無可核對"),2)
        self.assertEqual(payload["to"],OWNER)

    @patch.object(d,"summary",return_value=[])
    @patch.object(b,"preflight",return_value=True)
    @patch.object(b,"request",side_effect=TimeoutError)
    def test_no_duplicate_after_timeout(self,req,pre,summary):
        b.handle(body("訂閱 2330"))
        with self.assertRaises(TimeoutError): d.run()
        self.assertEqual(d.run(),"duplicate")
        self.assertEqual(self.db.execute("SELECT state FROM morning_line_once").fetchone()[0],"unknown")
        self.assertEqual(req.call_count,1)

    def test_window(self):
        for h,m,allowed in [(7,59,False),(8,0,True),(8,4,True),(8,5,False),(9,0,False)]:
            self.assertEqual(d.in_window(datetime(2026,12,13,h,m)),allowed)

    @patch.object(b, "request")
    def test_bot_identity(self, req):
        with patch.dict(os.environ, LINE_BOT_USER_ID="", LINE_BOT_BASIC_ID="@official"):
            req.return_value = dict(userId=BOT, basicId="@different")
            self.assertEqual(b.handle(body("訂閱 2330")), "disabled")
            req.return_value = dict(userId=BOT, basicId="@official")
            self.assertEqual(b.bot_id(), BOT)
            self.assertEqual(b.owner_key(OWNER), b.hashlib.sha256((BOT+"|"+OWNER).encode()).hexdigest())
