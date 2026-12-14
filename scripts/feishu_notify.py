#!/usr/bin/env python3
"""Send a Feishu/Lark message via a group webhook or a self-built app.

Fast path (no app):
  export FEISHU_WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/..."
  python scripts/feishu_notify.py --plan

Full path (self-built app, bot identity):
  python scripts/feishu_notify.py --app-id cli_xxx --app-secret xxx \
      --chat-id oc_xxx --plan

Dry run:
  python scripts/feishu_notify.py --plan --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "reports" / "PLAN-001.md"


def load_env() -> None:
    path = ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def http_post(url: str, payload: dict, headers: dict | None = None) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json; charset=utf-8")
    for key, value in (headers or {}).items():
        req.add_header(key, value)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {body}")
    except urllib.error.URLError as exc:
        raise SystemExit(f"network error: {exc}")


def text_payload(text: str) -> dict:
    return {"msg_type": "text", "content": {"text": text}}


def plan_payload(plan_path: Path, title: str | None = None) -> dict:
    markdown = plan_path.read_text(encoding="utf-8")
    if len(markdown) > 7000:
        markdown = markdown[:7000] + "\n\n…（完整计划见 `reports/PLAN-001.md`）"
    return {
        "msg_type": "interactive",
        "card": {
            "config": {"wide_screen_mode": True},
            "header": {
                "template": "blue",
                "title": {
                    "tag": "plain_text",
                    "content": title or "PLAN-001 · T-001 au 500ms 快照录制器",
                },
            },
            "elements": [
                {"tag": "markdown", "content": markdown},
                {"tag": "hr"},
                {
                    "tag": "note",
                    "elements": [
                        {
                            "tag": "plain_text",
                            "content": "审批人：leader / me。回复：批准 / 修改 / 拒绝。最终点通过必须由人完成。",
                        }
                    ],
                },
            ],
        },
    }


def send_webhook(url: str, payload: dict, dry_run: bool) -> None:
    if dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return
    response = http_post(url, payload)
    print(json.dumps(response, ensure_ascii=False, indent=2))


def tenant_token(app_id: str, app_secret: str) -> str:
    response = http_post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        {"app_id": app_id, "app_secret": app_secret},
    )
    if response.get("code") != 0:
        raise SystemExit(f"tenant token failed: {response}")
    return response["tenant_access_token"]


def send_app(
    app_id: str,
    app_secret: str,
    chat_id: str,
    payload: dict,
    dry_run: bool,
) -> None:
    if dry_run:
        print(
            json.dumps(
                {"chat_id": chat_id, "payload": payload},
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    token = tenant_token(app_id, app_secret)
    msg_type = payload["msg_type"]
    content_obj = payload["content"] if msg_type == "text" else payload["card"]
    body = {
        "receive_id": chat_id,
        "msg_type": msg_type,
        "content": json.dumps(content_obj, ensure_ascii=False),
    }
    response = http_post(
        "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
        body,
        {"Authorization": f"Bearer {token}"},
    )
    print(json.dumps(response, ensure_ascii=False, indent=2))


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--webhook", default=os.getenv("FEISHU_WEBHOOK_URL"))
    parser.add_argument("--app-id", default=os.getenv("LARK_APP_ID"))
    parser.add_argument("--app-secret", default=os.getenv("LARK_APP_SECRET"))
    parser.add_argument("--chat-id", default=os.getenv("FEISHU_CHAT_ID"))
    parser.add_argument("--text", default=None)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--file", default=None)
    parser.add_argument("--title", default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.text:
        payload = text_payload(args.text)
    elif args.plan:
        if not PLAN.exists():
            raise SystemExit(f"missing plan: {PLAN}")
        payload = plan_payload(PLAN, args.title)
    elif args.file:
        path = Path(args.file)
        if not path.exists():
            raise SystemExit(f"missing file: {path}")
        payload = plan_payload(path, args.title)
    else:
        raise SystemExit("use --text, --plan or --file")

    if args.webhook:
        send_webhook(args.webhook, payload, args.dry_run)
        return 0
    if args.app_id and args.app_secret and args.chat_id:
        send_app(args.app_id, args.app_secret, args.chat_id, payload, args.dry_run)
        return 0
    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        print("(dry run: no transport configured)", file=sys.stderr)
        return 0

    print(
        "No Feishu credentials.\n\n"
        "Fast path: create a group custom bot and export the webhook:\n"
        "  export FEISHU_WEBHOOK_URL=https://open.feishu.cn/open-apis/bot/v2/hook/...\n\n"
        "Full path: create a self-built app and export:\n"
        "  export LARK_APP_ID=cli_xxx LARK_APP_SECRET=xxx FEISHU_CHAT_ID=oc_xxx\n\n"
        "See docs/FEISHU_SETUP.md for the exact steps.",
        file=sys.stderr,
    )
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
