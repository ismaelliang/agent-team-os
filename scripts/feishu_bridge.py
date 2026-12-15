#!/usr/bin/env python3
"""Minimal Feishu/Lark group bot bridge for the Agent Team.

@bot in the Feishu group with natural language (e.g. "汇报项目现状，总体进度").
The bridge polls group messages via the Feishu IM API, filters allowed senders
and bot @mentions, routes the request to the matching agent role, and replies
in the group.

Current routes:
  - status / progress question -> reporter agent (scripts/query_project_status.py)
  - help                      -> inline help
  - merge/approve request     -> policy notice (human must merge on GitHub)

Auth/fact rules:
  - only FEISHU_ME_OPEN_ID / FEISHU_ALLOWED_USERS may trigger
  - bot messages are ignored
  - facts come from GitHub/git/docs; Feishu chat is only context

Transport:
  - default: lark-oapi WebSocket long connection (events push; requires Feishu app event
    subscription "使用长连接接收事件" + im.message.receive_v1)
  - fallback: REST polling (--transport poll)

Usage:
  python scripts/feishu_bridge.py                      # ws long connection (default)
  python scripts/feishu_bridge.py --transport poll --interval 3
  python scripts/feishu_bridge.py --once               # poll once / baseline
  python scripts/feishu_bridge.py --simulate "汇报项目现状，总体进度" --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import feishu_notify as fn  # noqa: E402
from query_project_status import query_status  # noqa: E402

TZ = timezone(timedelta(hours=8))
API_BASE = "https://open.feishu.cn/open-apis"
STATE_PATH = ROOT / "runs" / "bridge" / "state.json"
SEEN_PATH = ROOT / "runs" / "bridge" / "ws_seen.json"
LOG_PATH = ROOT / "runs" / "bridge" / "bridge.log"

HELP_TEXT = """我是 agent-team-bridge，可以帮你转给对应 agent：
- 自然语言直接问：@我 汇报项目现状 / 总体进度 / 现在做到哪了 / 有哪些阻塞
- 也支持快捷命令：/status、/help（效果一样）
- 我只汇总权威事实：GitHub PR/merge/release、git commit、docs 状态；飞书聊天不算审批事实
- 审批/merge/tag 仍需你在 GitHub 页面人工操作，我不会代点"""

POLICY_TEXT = """审批 / merge / tag 必须由人在 GitHub 页面完成，agent 不 approve / merge / tag。
当前状态、待批准项和 PR 链接可以问我：@我 汇报项目现状"""

STATUS_KEYWORDS = [
    "现状", "进度", "状态", "进展", "汇报", "报告", "总体", "概况", "总结",
    "做到哪", "怎么样", "什么情况", "情况", "阻塞", "卡在", "下一步", "计划",
    "日报", "周报", "月报", "待办", "风险", "已完成", "完成了",
    "status", "progress", "report", "overview", "daily", "summary",
    "t-001", "t-002", "项目",
]
HELP_KEYWORDS = ["help", "帮助", "怎么用", "你能做什么", "支持什么", "用法", "指令", "命令"]
POLICY_KEYWORDS = ["merge", "合并", "approve", "点通过", "打 tag", "帮我发布", "直接发布"]
THANKS_KEYWORDS = ["谢谢", "多谢", "thanks", "thank you", "好的", "收到", "ok"]


class FeishuError(RuntimeError):
    pass


def log(event: str, **fields) -> None:
    entry = {"ts": datetime.now(TZ).isoformat(timespec="seconds"), "event": event, **fields}
    line = json.dumps(entry, ensure_ascii=False)
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    print(line, flush=True)


class FeishuClient:
    def __init__(self, app_id: str, app_secret: str):
        self.app_id = app_id
        self.app_secret = app_secret
        self._token = ""
        self._token_exp = 0.0
        self.session = requests.Session()

    def token(self, force: bool = False) -> str:
        now = time.time()
        if not force and self._token and now < self._token_exp:
            return self._token
        resp = self.session.post(
            f"{API_BASE}/auth/v3/tenant_access_token/internal",
            json={"app_id": self.app_id, "app_secret": self.app_secret},
            timeout=30,
        ).json()
        if resp.get("code") != 0:
            raise FeishuError(f"tenant token failed: code={resp.get('code')} msg={resp.get('msg')}")
        self._token = resp["tenant_access_token"]
        self._token_exp = now + max(60, int(resp.get("expire") or 7200) - 120)
        return self._token

    def request(self, method: str, path: str, params: dict | None = None, body: dict | None = None) -> dict:
        resp = self.session.request(
            method,
            f"{API_BASE}{path}",
            params=params,
            json=body,
            headers={"Authorization": f"Bearer {self.token()}"},
            timeout=30,
        )
        try:
            data = resp.json()
        except Exception as exc:  # noqa: BLE001
            raise FeishuError(f"Feishu HTTP {resp.status_code}: {resp.text[:300]}") from exc
        if resp.status_code >= 400 or data.get("code") != 0:
            raise FeishuError(
                f"Feishu {method} {path} failed: HTTP {resp.status_code} code={data.get('code')} msg={data.get('msg')}"
            )
        payload = data.get("data")
        return payload if isinstance(payload, dict) else data

    def bot_info(self) -> dict:
        data = self.request("GET", "/bot/v3/info")
        return data.get("bot") or {}

    def list_messages(self, chat_id: str, page_size: int = 50) -> list[dict]:
        data = self.request(
            "GET",
            "/im/v1/messages",
            params={
                "container_id_type": "chat",
                "container_id": chat_id,
                "sort_type": "ByCreateTimeDesc",
                "page_size": page_size,
            },
        )
        return data.get("items") or []

    def send_text(self, chat_id: str, text: str) -> dict:
        return self.request(
            "POST",
            "/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            body={
                "receive_id": chat_id,
                "msg_type": "text",
                "content": json.dumps({"text": text}, ensure_ascii=False),
            },
        )


def extract_text(content: str | None) -> str:
    if not content:
        return ""
    try:
        obj = json.loads(content)
    except Exception:
        return content.strip()
    if isinstance(obj, dict):
        text = obj.get("text")
        if isinstance(text, str):
            return text.strip()
    return ""


def strip_mentions(text: str, mentions: list[dict] | None) -> str:
    out = text or ""
    for m in mentions or []:
        key = m.get("key")
        if key:
            out = out.replace(key, "")
    return " ".join(out.split()).strip()


def bot_mentioned(msg: dict, bot_open_id: str, bot_name: str = "") -> bool:
    for m in msg.get("mentions") or []:
        if bot_open_id and m.get("id") == bot_open_id:
            return True
        if bot_name and (m.get("name") or "") == bot_name:
            return True
    return False


def sender_allowed(msg: dict, allowed_users: set[str]) -> bool:
    sender = msg.get("sender") or {}
    if sender.get("sender_type") != "user":
        return False
    if sender.get("id_type") != "open_id":
        return False
    return sender.get("id") in allowed_users


def route_intent(text: str) -> dict:
    raw = " ".join((text or "").split()).strip()
    low = raw.lower()
    if not raw or low in {"/help", "help"} or any(k in low for k in HELP_KEYWORDS):
        return {"intent": "help", "role": "bridge", "reason": "help"}
    if any(k in low for k in POLICY_KEYWORDS):
        return {"intent": "policy", "role": "bridge", "reason": "approval-policy"}
    if low in {"/status"} or low in {"/report"} or any(k in low for k in STATUS_KEYWORDS):
        return {"intent": "status", "role": "reporter", "reason": "keyword"}
    if any(k in low for k in THANKS_KEYWORDS):
        return {"intent": "thanks", "role": "bridge", "reason": "thanks"}
    # Natural-language fallback: let the reporter agent interpret project questions.
    return {"intent": "status", "role": "reporter", "reason": "natural-language-fallback"}


def load_state() -> dict | None:
    if not STATE_PATH.exists():
        return None
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return None


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


class Bridge:
    def __init__(self, client: FeishuClient, chat_id: str, allowed_users: set[str], dry_run: bool = False):
        self.client = client
        self.chat_id = chat_id
        self.allowed_users = allowed_users
        self.dry_run = dry_run
        self.sent: list[dict] = []
        self.bot_info: dict = {}

    def ensure_bot_info(self) -> None:
        if not self.bot_info:
            self.bot_info = self.client.bot_info()
            log("bot_info", open_id=self.bot_info.get("open_id"), name=self.bot_info.get("app_name"))

    def send(self, text: str) -> None:
        text = text.strip()
        if len(text) > 6000:
            text = text[:6000] + "\n…（内容过长已截断）"
        if self.dry_run:
            self.sent.append({"text": text})
            print("\n[DRY-RUN SEND]\n" + text, flush=True)
            return
        resp = self.client.send_text(self.chat_id, text)
        log("sent", message_id=resp.get("message_id"), chars=len(text))

    def at_user(self, open_id: str) -> str:
        name = os.getenv("FEISHU_ME_NAME", "Nat") if open_id == os.getenv("FEISHU_ME_OPEN_ID") else "你"
        return f'<at user_id="{open_id}">{name}</at>'

    def handle_message(self, msg: dict, question_override: str | None = None) -> dict:
        sender = msg.get("sender") or {}
        sender_id = sender.get("id") or ""
        if sender.get("sender_type") != "user":
            log("ignore", reason="not-user", message_id=msg.get("message_id"))
            return {"action": "ignored", "reason": "not-user"}
        if sender_id not in self.allowed_users:
            log("ignore", reason="unauthorized-sender", sender_id=sender_id, message_id=msg.get("message_id"))
            return {"action": "ignored", "reason": "unauthorized"}
        if msg.get("msg_type") != "text":
            log("ignore", reason="non-text", message_id=msg.get("message_id"), msg_type=msg.get("msg_type"))
            return {"action": "ignored", "reason": "non-text"}

        mentions = msg.get("mentions") or []
        self.ensure_bot_info()
        bot_open_id = self.bot_info.get("open_id") or os.getenv("FEISHU_BOT_OPEN_ID", "")
        bot_name = self.bot_info.get("app_name") or ""
        if not bot_mentioned(msg, bot_open_id, bot_name):
            log("ignore", reason="no-bot-mention", message_id=msg.get("message_id"))
            return {"action": "ignored", "reason": "no-mention"}

        content_text = extract_text((msg.get("body") or {}).get("content"))
        question = " ".join((question_override if question_override is not None else strip_mentions(content_text, mentions)).split())
        route = route_intent(question)
        log(
            "route",
            message_id=msg.get("message_id"),
            sender_id=sender_id,
            question=question[:200],
            role=route["role"],
            intent=route["intent"],
            reason=route["reason"],
        )

        mention = self.at_user(sender_id)
        if route["intent"] == "help":
            self.send(f"{mention}\n{HELP_TEXT}")
            return {"action": "replied", "role": "bridge", "intent": "help"}
        if route["intent"] == "policy":
            self.send(f"{mention}\n{POLICY_TEXT}")
            return {"action": "replied", "role": "bridge", "intent": "policy"}
        if route["intent"] == "thanks":
            self.send(f"{mention} 不客气。需要项目现状随时 @ 我。")
            return {"action": "replied", "role": "bridge", "intent": "thanks"}

        # status -> reporter agent
        self.send(
            f"{mention} 收到，正在让 reporter 汇总项目现状（以 GitHub PR/merge、git commit、docs 为准），稍等…"
        )
        started = time.time()
        result = query_status(
            question,
            project=os.getenv("FEISHU_BRIDGE_PROJECT", "qt-snapshot-recorder"),
            timeout=int(os.getenv("FEISHU_BRIDGE_TIMEOUT", "540")),
        )
        reply = result["text"].strip()
        self.send(f"{mention}\n{reply}")
        log(
            "status_replied",
            message_id=msg.get("message_id"),
            role=result.get("role"),
            fallback=result.get("fallback"),
            elapsed_s=result.get("elapsed_s"),
            facts=result.get("facts"),
            run=result.get("run"),
            error=(result.get("error") or "")[:300],
        )
        return {"action": "replied", "role": result.get("role"), "intent": "status", "fallback": result.get("fallback")}

    def poll_once(self) -> dict:
        self.ensure_bot_info()
        items = self.client.list_messages(self.chat_id, 50)
        state = load_state()
        if state is None:
            latest = max((int(it.get("create_time") or 0) for it in items), default=0)
            state = {
                "last_create_time": latest,
                "processed_ids": [],
                "baseline_at": datetime.now(TZ).isoformat(timespec="seconds"),
            }
            save_state(state)
            log("baseline", latest_create_time=latest, messages=len(items))
            return {"baseline": True, "messages": len(items), "handled": 0}

        last_ct = int(state.get("last_create_time") or 0)
        seen = set(state.get("processed_ids") or [])
        items_sorted = sorted(items, key=lambda x: int(x.get("create_time") or 0))
        handled = 0
        for item in items_sorted:
            ct = int(item.get("create_time") or 0)
            mid = item.get("message_id") or ""
            if ct <= last_ct or (mid and mid in seen):
                continue
            last_ct = ct
            if mid:
                seen.add(mid)
            state["last_create_time"] = last_ct
            state["processed_ids"] = list(seen)[-200:]
            save_state(state)
            if (item.get("sender") or {}).get("sender_type") != "user":
                continue
            try:
                res = self.handle_message(item)
                if res.get("action") == "replied":
                    handled += 1
            except Exception as exc:  # noqa: BLE001
                log("error", message_id=mid, error=str(exc)[:500])
        return {"baseline": False, "messages": len(items), "handled": handled}



def event_to_message(data) -> dict | None:
    """Convert a lark-oapi P2ImMessageReceiveV1 event to our internal message dict."""
    ev = getattr(data, "event", None)
    if ev is None:
        return None
    message = getattr(ev, "message", None)
    sender = getattr(ev, "sender", None)
    if message is None or sender is None:
        return None
    sender_id_obj = getattr(sender, "sender_id", None)
    open_id = getattr(sender_id_obj, "open_id", "") if sender_id_obj is not None else ""
    mentions = []
    for m in (getattr(message, "mentions", None) or []):
        mid = getattr(m, "id", None)
        mentions.append(
            {
                "key": getattr(m, "key", "") or "",
                "id": (getattr(mid, "open_id", "") if mid is not None else "") or "",
                "id_type": "open_id",
                "name": getattr(m, "name", "") or "",
            }
        )
    return {
        "message_id": getattr(message, "message_id", "") or "",
        "msg_type": getattr(message, "message_type", "") or "",
        "create_time": str(getattr(message, "create_time", 0) or 0),
        "chat_id": getattr(message, "chat_id", "") or "",
        "thread_id": getattr(message, "thread_id", "") or "",
        "root_id": getattr(message, "root_id", "") or "",
        "parent_id": getattr(message, "parent_id", "") or "",
        "sender": {
            "id": open_id or "",
            "id_type": "open_id",
            "sender_type": getattr(sender, "sender_type", "") or "",
        },
        "mentions": mentions,
        "body": {"content": getattr(message, "content", "") or ""},
    }


class SeenStore:
    """Persistent message-id dedupe for long-connection events (at-least-once delivery)."""

    def __init__(self, path: Path = SEEN_PATH, limit: int = 500):
        self.path = path
        self.limit = limit
        self._lock = threading.Lock()
        self._ids: list[str] = []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._ids = [str(x) for x in (data.get("processed_ids") or [])]
        except Exception:
            self._ids = []

    def mark(self, message_id: str) -> bool:
        if not message_id:
            return False
        with self._lock:
            if message_id in self._ids:
                return False
            self._ids.append(message_id)
            self._ids = self._ids[-self.limit :]
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps({"processed_ids": self._ids}, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.path)
            except OSError:
                pass
            return True


class WsRunner:
    """Queue events from the lark-oapi handler and process them serially in a worker."""

    def __init__(self, bridge: "Bridge", seen_path: Path = SEEN_PATH):
        self.bridge = bridge
        self.seen = SeenStore(seen_path)
        self.queue: queue.Queue = queue.Queue(maxsize=100)

    def on_event(self, data) -> bool:
        msg = event_to_message(data)
        if not msg:
            return False
        if msg.get("chat_id") and msg["chat_id"] != self.bridge.chat_id:
            log("ws_ignore", reason="other-chat", chat_id=msg.get("chat_id"), message_id=msg.get("message_id"))
            return False
        mid = msg.get("message_id") or ""
        if not self.seen.mark(mid):
            log("ws_ignore", reason="duplicate-event", message_id=mid)
            return False
        log(
            "ws_event",
            message_id=mid,
            chat_id=msg.get("chat_id"),
            msg_type=msg.get("msg_type"),
            sender_type=(msg.get("sender") or {}).get("sender_type"),
        )
        try:
            self.queue.put_nowait(msg)
        except queue.Full:
            log("ws_error", reason="queue-full", message_id=mid)
            return False
        return True

    def process_one(self, msg: dict) -> dict:
        try:
            res = self.bridge.handle_message(msg)
            if res.get("action") != "replied":
                log("ws_handled", message_id=msg.get("message_id"), result=res)
            return res
        except Exception as exc:  # noqa: BLE001
            log("ws_error", message_id=msg.get("message_id"), error=str(exc)[:500])
            return {"action": "error", "error": str(exc)}

    def worker(self) -> None:
        while True:
            msg = self.queue.get()
            try:
                self.process_one(msg)
            finally:
                self.queue.task_done()


def run_ws_bridge(bridge: "Bridge", runner: WsRunner | None = None) -> int:
    """Receive im.message.receive_v1 via lark-oapi WebSocket long connection."""
    try:
        import lark_oapi as lark
    except ImportError as exc:  # noqa: BLE001
        raise SystemExit("lark-oapi not installed; run: python -m pip install lark-oapi") from exc
    bridge.ensure_bot_info()
    runner = runner or WsRunner(bridge)
    worker = threading.Thread(target=runner.worker, name="bridge-worker", daemon=True)
    worker.start()

    def _on_p2_message_receive(data) -> None:
        # Must return quickly; actual status query runs in the worker thread.
        runner.on_event(data)

    handler = (
        lark.EventDispatcherHandler.builder("", "")
        .register_p2_im_message_receive_v1(_on_p2_message_receive)
        .build()
    )
    log(
        "bridge_start",
        transport="ws",
        chat_id=bridge.chat_id,
        bot_open_id=bridge.bot_info.get("open_id"),
    )
    client = lark.ws.Client(
        bridge.client.app_id,
        bridge.client.app_secret,
        event_handler=handler,
        log_level=lark.LogLevel.INFO,
    )
    try:
        client.start()
    except KeyboardInterrupt:
        log("bridge_stop", reason="keyboard-interrupt")
        return 0
    except Exception as exc:  # noqa: BLE001
        log("bridge_error", transport="ws", error=str(exc)[:500])
        print(
            "长连接连接失败：请检查飞书开放平台 事件与回调 → 事件配置 → "
            "订阅方式选择“使用长连接接收事件”，已添加事件 im.message.receive_v1，并发布应用版本。",
            file=sys.stderr,
        )
        return 1
    return 0

def make_bridge(dry_run: bool = False) -> Bridge:
    fn.load_env()
    app_id = os.getenv("LARK_APP_ID")
    app_secret = os.getenv("LARK_APP_SECRET")
    chat_id = os.getenv("FEISHU_CHAT_ID")
    me = os.getenv("FEISHU_ME_OPEN_ID")
    if not (app_id and app_secret and chat_id):
        raise SystemExit("missing LARK_APP_ID / LARK_APP_SECRET / FEISHU_CHAT_ID (put in agent-team/.env)")
    allowed = {x.strip() for x in (os.getenv("FEISHU_ALLOWED_USERS") or "").split(",") if x.strip()}
    if me:
        allowed.add(me.strip())
    if not allowed:
        raise SystemExit("missing FEISHU_ME_OPEN_ID / FEISHU_ALLOWED_USERS")
    return Bridge(FeishuClient(app_id, app_secret), chat_id, allowed, dry_run=dry_run)


def simulate_bridge(bridge: Bridge, text: str, send: bool) -> dict:
    bridge.ensure_bot_info()
    bot = bridge.bot_info
    sender_id = os.getenv("FEISHU_ME_OPEN_ID") or next(iter(bridge.allowed_users))
    fake = {
        "message_id": f"sim-{int(time.time() * 1000)}",
        "msg_type": "text",
        "create_time": str(int(time.time() * 1000)),
        "sender": {"id": sender_id, "id_type": "open_id", "sender_type": "user"},
        "mentions": [{"id": bot.get("open_id"), "id_type": "open_id", "key": "@_user_1", "name": bot.get("app_name", "")}],
        "body": {"content": json.dumps({"text": f"@_user_1 {text}"}, ensure_ascii=False)},
    }
    if not send:
        bridge.dry_run = True
    return bridge.handle_message(fake, question_override=text)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--transport", choices=["ws", "poll"], default="ws", help="ws long connection (default) or poll")
    parser.add_argument("--once", action="store_true", help="poll once and exit")
    parser.add_argument("--interval", type=float, default=3.0, help="poll interval seconds (poll transport)")
    parser.add_argument("--baseline-only", action="store_true", help="set cursor to latest message and exit")
    parser.add_argument("--simulate", default=None, help="simulate an @bot text message")
    parser.add_argument("--dry-run", action="store_true", help="with --simulate: do not send to Feishu")
    parser.add_argument("--max-polls", type=int, default=0, help="for testing: stop after N polls (0 = unlimited)")
    args = parser.parse_args()

    bridge = make_bridge(dry_run=args.dry_run)

    if args.simulate is not None:
        res = simulate_bridge(bridge, args.simulate, send=not args.dry_run)
        log("simulate_done", result=res)
        return 0

    if args.once or args.baseline_only:
        if args.baseline_only and load_state() is not None:
            # force baseline refresh: remove state only if user explicitly asked baseline-only?
            # safer: set cursor to current latest without deleting processed history semantics.
            items = bridge.client.list_messages(bridge.chat_id, 50)
            latest = max((int(it.get("create_time") or 0) for it in items), default=0)
            save_state({"last_create_time": latest, "processed_ids": [], "baseline_at": datetime.now(TZ).isoformat(timespec="seconds")})
            log("baseline", latest_create_time=latest, forced=True)
            return 0
        res = bridge.poll_once()
        log("poll_done", result=res)
        return 0

    if args.transport == "ws":
        return run_ws_bridge(bridge)

    log("bridge_start", transport="poll", interval=args.interval, chat_id=bridge.chat_id)
    polls = 0
    while True:
        try:
            res = bridge.poll_once()
            if res.get("baseline"):
                log("bridge_ready", note="listening for new @bot messages")
        except KeyboardInterrupt:
            log("bridge_stop", reason="keyboard-interrupt")
            return 0
        except Exception as exc:  # noqa: BLE001
            log("poll_error", error=str(exc)[:500])
        polls += 1
        if args.max_polls and polls >= args.max_polls:
            return 0
        time.sleep(max(0.5, args.interval))


if __name__ == "__main__":
    raise SystemExit(main())
