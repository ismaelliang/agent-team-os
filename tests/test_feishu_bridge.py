#!/usr/bin/env python3
"""Unit tests for the minimal Feishu bridge (no network, no LLM)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import feishu_bridge as fb  # noqa: E402


class DummyClient:
    def __init__(self):
        self.sent: list[tuple[str, str]] = []

    def bot_info(self):
        return {"open_id": "ou_bot", "app_name": "agent-team-bridge"}

    def send_text(self, chat_id: str, text: str):
        self.sent.append((chat_id, text))
        return {"message_id": f"om_test_{len(self.sent)}"}


def make_msg(text: str, *, mentions=None, sender="ou_me", sender_type="user", msg_type="text"):
    if mentions is None:
        mentions = [{"id": "ou_bot", "id_type": "open_id", "key": "@_user_1", "name": "agent-team-bridge"}]
    return {
        "message_id": "om_test",
        "msg_type": msg_type,
        "create_time": "1",
        "sender": {"id": sender, "id_type": "open_id", "sender_type": sender_type},
        "mentions": mentions,
        "body": {"content": json.dumps({"text": text}, ensure_ascii=False)},
    }


class ParseAndRouteTests(unittest.TestCase):
    def test_strip_mentions(self):
        mentions = [{"key": "@_user_1"}, {"key": "@_user_2"}]
        self.assertEqual(fb.strip_mentions("@_user_1 汇报项目现状 @_user_2 总体进度", mentions), "汇报项目现状 总体进度")

    def test_mention_and_sender_checks(self):
        msg = make_msg("@_user_1 汇报项目现状")
        self.assertTrue(fb.bot_mentioned(msg, "ou_bot", "agent-team-bridge"))
        self.assertTrue(fb.sender_allowed(msg, {"ou_me"}))
        self.assertFalse(fb.sender_allowed(make_msg("hi", sender="ou_other"), {"ou_me"}))
        self.assertFalse(fb.bot_mentioned(make_msg("hi", mentions=[]), "ou_bot", "agent-team-bridge"))

    def test_route_status_natural_language(self):
        for q in ["汇报项目现状，总体进度", "现在项目做到哪了？", "有哪些阻塞", "/status", "项目现在什么情况"]:
            r = fb.route_intent(q)
            self.assertEqual((r["intent"], r["role"]), ("status", "reporter"), q)

    def test_route_help_policy_thanks(self):
        self.assertEqual(fb.route_intent("/help")["intent"], "help")
        self.assertEqual(fb.route_intent("你能merge吗")["intent"], "policy")
        self.assertEqual(fb.route_intent("谢谢")["intent"], "thanks")


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.client = DummyClient()
        self.bridge = fb.Bridge(self.client, "oc_test", {"ou_me"})
        self.orig_query = fb.query_status

    def tearDown(self):
        fb.query_status = self.orig_query

    def test_help_reply(self):
        res = self.bridge.handle_message(make_msg("@_user_1 /help"))
        self.assertEqual(res["intent"], "help")
        self.assertEqual(len(self.client.sent), 1)
        self.assertIn("agent-team-bridge", self.client.sent[0][1])

    def test_policy_no_merge(self):
        res = self.bridge.handle_message(make_msg("@_user_1 你能直接 merge 吗"))
        self.assertEqual(res["intent"], "policy")
        self.assertIn("不 approve / merge / tag", self.client.sent[0][1])

    def test_ignores_unauthorized_and_no_mention(self):
        res = self.bridge.handle_message(make_msg("@_user_1 汇报项目现状", sender="ou_other"))
        self.assertEqual(res["action"], "ignored")
        res = self.bridge.handle_message(make_msg("汇报项目现状", mentions=[]))
        self.assertEqual(res["action"], "ignored")
        self.assertEqual(self.client.sent, [])

    def test_status_routes_to_reporter(self):
        calls = {}

        def fake_query(question, project="qt-snapshot-recorder", timeout=540):
            calls["question"] = question
            calls["project"] = project
            return {
                "text": "【项目现状】测试简报",
                "role": "reporter",
                "fallback": False,
                "facts": "runs/status/x.json",
                "run": None,
                "elapsed_s": 1.0,
                "error": "",
            }

        fb.query_status = fake_query
        res = self.bridge.handle_message(make_msg("@_user_1 汇报项目现状，总体进度"))
        self.assertEqual(res["action"], "replied")
        self.assertEqual(res["role"], "reporter")
        self.assertEqual(calls["question"], "汇报项目现状，总体进度")
        self.assertEqual(len(self.client.sent), 2)  # ack + final
        self.assertIn("reporter", self.client.sent[0][1])
        self.assertIn("测试简报", self.client.sent[1][1])


if __name__ == "__main__":
    unittest.main()


class WsTransportTests(unittest.TestCase):
    def _fake_event(self, text="@_user_1 汇报项目现状", chat_id="oc_test", message_id="om_evt_1"):
        from types import SimpleNamespace

        return SimpleNamespace(
            event=SimpleNamespace(
                sender=SimpleNamespace(
                    sender_id=SimpleNamespace(open_id="ou_me"),
                    sender_type="user",
                ),
                message=SimpleNamespace(
                    message_id=message_id,
                    message_type="text",
                    create_time=1234567890000,
                    chat_id=chat_id,
                    thread_id="",
                    root_id="",
                    parent_id="",
                    content=json.dumps({"text": text}, ensure_ascii=False),
                    mentions=[
                        SimpleNamespace(
                            key="@_user_1",
                            id=SimpleNamespace(open_id="ou_bot"),
                            name="agent-team-bridge",
                        )
                    ],
                ),
            )
        )

    def test_event_to_message(self):
        msg = fb.event_to_message(self._fake_event())
        self.assertEqual(msg["message_id"], "om_evt_1")
        self.assertEqual(msg["msg_type"], "text")
        self.assertEqual(msg["chat_id"], "oc_test")
        self.assertEqual(msg["sender"]["id"], "ou_me")
        self.assertEqual(msg["sender"]["sender_type"], "user")
        self.assertEqual(msg["mentions"][0]["id"], "ou_bot")
        self.assertEqual(fb.extract_text(msg["body"]["content"]), "@_user_1 汇报项目现状")

    def test_ws_runner_dedupe_and_filters(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            bridge = fb.Bridge(DummyClient(), "oc_test", {"ou_me"})
            runner = fb.WsRunner(bridge, seen_path=Path(td) / "seen.json")
            self.assertTrue(runner.on_event(self._fake_event()))
            self.assertFalse(runner.on_event(self._fake_event()))  # duplicate
            self.assertEqual(runner.queue.qsize(), 1)
            self.assertFalse(runner.on_event(self._fake_event(chat_id="oc_other")))
            msg = runner.queue.get_nowait()
            self.assertEqual(msg["message_id"], "om_evt_1")
            # dedupe persists across restart
            runner2 = fb.WsRunner(bridge, seen_path=Path(td) / "seen.json")
            self.assertFalse(runner2.on_event(self._fake_event()))

    def test_ws_runner_process_routes_to_reporter(self):
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            bridge = fb.Bridge(DummyClient(), "oc_test", {"ou_me"})
            runner = fb.WsRunner(bridge, seen_path=Path(td) / "seen.json")
            calls = {}

            def fake_query(question, project="qt-snapshot-recorder", timeout=540):
                calls["question"] = question
                return {"text": "【项目现状】ws 测试", "role": "reporter", "fallback": False, "elapsed_s": 1.0}

            orig = fb.query_status
            fb.query_status = fake_query
            try:
                runner.on_event(self._fake_event(text="@_user_1 汇报项目现状，总体进度"))
                msg = runner.queue.get_nowait()
                res = runner.process_one(msg)
            finally:
                fb.query_status = orig
            self.assertEqual(res["role"], "reporter")
            self.assertEqual(calls["question"], "汇报项目现状，总体进度")
            self.assertEqual(len(bridge.client.sent), 2)
