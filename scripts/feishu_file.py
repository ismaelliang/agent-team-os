#!/usr/bin/env python3
"""Upload a file and send it to a Feishu chat as a file message.

Usage:
  python scripts/feishu_file.py --path reports/PLAN-001.md
  python scripts/feishu_file.py --path reports/PLAN-001.md --dry-run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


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


def tenant_token(app_id: str, app_secret: str) -> str:
    import requests

    resp = requests.post(
        "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
        json={"app_id": app_id, "app_secret": app_secret},
        timeout=20,
    ).json()
    if resp.get("code") != 0:
        raise SystemExit(f"tenant token failed: {resp}")
    return resp["tenant_access_token"]


def main() -> int:
    load_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--path", required=True)
    parser.add_argument("--chat-id", default=os.getenv("FEISHU_CHAT_ID"))
    parser.add_argument("--app-id", default=os.getenv("LARK_APP_ID"))
    parser.add_argument("--app-secret", default=os.getenv("LARK_APP_SECRET"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        raise SystemExit(f"missing file: {path}")
    if not (args.chat_id and args.app_id and args.app_secret):
        raise SystemExit("missing FEISHU_CHAT_ID / LARK_APP_ID / LARK_APP_SECRET")

    print("file:", path, "size:", path.stat().st_size)
    if args.dry_run:
        print("dry run: would upload and send file")
        return 0

    import requests

    token = tenant_token(args.app_id, args.app_secret)
    headers = {"Authorization": f"Bearer {token}"}

    with path.open("rb") as fh:
        upload = requests.post(
            "https://open.feishu.cn/open-apis/im/v1/files",
            headers=headers,
            data={"file_type": "stream", "file_name": path.name},
            files={"file": (path.name, fh, "application/octet-stream")},
            timeout=60,
        ).json()
    print("upload_code:", upload.get("code"), "msg:", upload.get("msg"))
    file_key = (upload.get("data") or {}).get("file_key")
    if upload.get("code") != 0 or not file_key:
        print(json.dumps(upload, ensure_ascii=False)[:800])
        return 1
    print("file_key_len:", len(file_key))

    send = requests.post(
        "https://open.feishu.cn/open-apis/im/v1/messages?receive_id_type=chat_id",
        headers={**headers, "Content-Type": "application/json; charset=utf-8"},
        json={
            "receive_id": args.chat_id,
            "msg_type": "file",
            "content": json.dumps({"file_key": file_key}),
        },
        timeout=30,
    ).json()
    print("send_code:", send.get("code"), "msg:", send.get("msg"))
    print("message_id:", (send.get("data") or {}).get("message_id"))
    if send.get("code") != 0:
        print(json.dumps(send, ensure_ascii=False)[:800])
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
