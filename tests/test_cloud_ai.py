import json
import unittest
from unittest.mock import patch
from datetime import datetime, timezone
from worker import free_ai as ai

ACCOUNT = "a"*32
ENV = dict(DESK_CLOUD_AI="1", CLOUDFLARE_API_TOKEN="test-only",
           CLOUDFLARE_ACCOUNT_ID=ACCOUNT,
           DESK_VERIFIED_FREE=ACCOUNT+"/"+datetime.now(timezone.utc).date().isoformat())
SNAP = dict(symbol="2330", through="2026-12-12", quote=None,
            news=[dict(title="測試", at="2026-12-11", source="測試來源", link="private-link")])


def reply(ref="N1", chat=False):
    content = json.dumps(dict(topic="財報", refs=[ref]))
    result = dict(choices=[dict(finish_reason="stop", message=dict(content=content))]) if chat else dict(response=content)
    return json.dumps(dict(success=True, result=result)).encode()


@patch.dict(ai.os.environ, ENV, clear=True)
@patch.object(ai, "HTTPSConnection")
class Tests(unittest.TestCase):
    def test_disabled(self, conn):
        for k in ENV:
            with patch.dict(ai.os.environ, {k:""}):
                self.assertEqual(ai.run("2330")["status"], "disabled")
        for value in ("paid", ACCOUNT+"/2000-01-01", "b"*32+ENV["DESK_VERIFIED_FREE"][32:]):
            with patch.dict(ai.os.environ, DESK_VERIFIED_FREE=value):
                self.assertEqual(ai.run("2330")["status"], "disabled")
        conn.assert_not_called()

    def test_no_news(self, conn):
        for ns in [None, []]:
            self.assertNotIn("models", ai.analyze(dict(SNAP, news=ns)))
        conn.assert_not_called()

    def test_three_models(self, conn):
        r = conn.return_value.getresponse.return_value
        r.status = 200
        r.read.side_effect = [reply(chat=True), reply(), reply()]
        d = ai.analyze(SNAP)
        self.assertEqual(d["status"], "complete")
        self.assertEqual(d["shared_topics"], ["財報"])
        calls = conn.return_value.request.call_args_list
        self.assertEqual(len(calls),3)
        self.assertEqual(len(set(c.args[2] for c in calls)),1)
        for call, name in zip(calls, ai.MODELS):
            self.assertTrue(call.args[1].endswith("/ai/run/"+name))
            self.assertNotIn(b"private-link",call.args[2])
        self.assertTrue(all(c.args == ("api.cloudflare.com",) for c in conn.call_args_list))

    def test_quota_and_redirect(self, conn):
        for status in [302,401,402,429,500]:
            conn.reset_mock()
            conn.return_value.getresponse.return_value.status = status
            self.assertEqual(ai.analyze(SNAP)["status"], "unavailable")
            self.assertEqual(conn.call_count, 1)

    def test_partial(self, conn):
        r = conn.return_value.getresponse.return_value
        r.status = 200
        r.read.side_effect = [reply("N99"),reply(),TimeoutError()]
        d = ai.analyze(SNAP)
        self.assertEqual(d["status"], "partial")
        self.assertEqual(d["shared_topics"], [])

    def test_no_fallback(self, conn):
        with self.assertRaises(ai.StopBatch):
            ai.classify("other", "", {})
        conn.assert_not_called()
