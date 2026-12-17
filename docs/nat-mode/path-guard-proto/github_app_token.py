#!/usr/bin/env python3
"""Mint a short-lived (1h) GitHub App installation token without printing secrets.

Uses Python 3 stdlib + `cryptography` (RS256 JWT) so no extra packages are needed.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

API_BASE = "https://api.github.com"


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def make_jwt(app_id: str, pem_path: Path) -> str:
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT"}
    payload = {"iat": now - 60, "exp": now + 540, "iss": str(app_id)}
    signing_input = "{}.{}".format(
        b64url(json.dumps(header, separators=(",", ":")).encode("utf-8")),
        b64url(json.dumps(payload, separators=(",", ":")).encode("utf-8")),
    ).encode("ascii")

    private_key = serialization.load_pem_private_key(
        pem_path.read_bytes(), password=None, backend=default_backend()
    )
    signature = private_key.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return "{}.{}".format(signing_input.decode("ascii"), b64url(signature))


def api_request(
    method: str, path: str, bearer: str, body: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    url = API_BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": "Bearer {}".format(bearer),
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "agent-team-path-guard-proto",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            "GitHub API {} {} failed ({}): {}".format(method, path, exc.code, detail)
        )


def get_app_info(jwt_token: str) -> Dict[str, Any]:
    return api_request("GET", "/app", jwt_token)


def get_installation_id(jwt_token: str, repo: str) -> int:
    info = api_request("GET", "/repos/{}/installation".format(repo), jwt_token)
    return int(info["id"])


def mint_installation_token(jwt_token: str, installation_id: int) -> Dict[str, Any]:
    return api_request(
        "POST",
        "/app/installations/{}/access_tokens".format(installation_id),
        jwt_token,
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Mint a GitHub App installation token for a repository."
    )
    parser.add_argument("--app-id", required=True, help="GitHub App numeric ID")
    parser.add_argument("--pem", required=True, help="Path to App private key (.pem)")
    parser.add_argument("--repo", required=True, help="owner/repo (e.g. ismaelliang/agent-team-os)")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("whoami", help="Print App slug, bot login, and installation status")
    sub.add_parser("token", help="Print raw installation token to stdout")
    p_exec = sub.add_parser("exec", help="Run a command with GH_TOKEN injected")
    p_exec.add_argument("command", nargs=argparse.REMAINDER)

    args = parser.parse_args()
    pem_path = Path(args.pem).expanduser().resolve()
    if not pem_path.exists():
        print("ERROR: PEM file not found: {}".format(pem_path), file=sys.stderr)
        return 1

    try:
        jwt_token = make_jwt(args.app_id, pem_path)
        if args.cmd == "whoami":
            app = get_app_info(jwt_token)
            inst_id = get_installation_id(jwt_token, args.repo)
            out = {
                "app_id": app.get("id"),
                "name": app.get("name"),
                "slug": app.get("slug"),
                "bot_login": "{}[bot]".format(app.get("slug")),
                "installation_id": inst_id,
                "permissions": app.get("permissions"),
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0

        inst_id = get_installation_id(jwt_token, args.repo)
        tok = mint_installation_token(jwt_token, inst_id)["token"]

        if args.cmd == "token":
            sys.stdout.write(tok)
            return 0

        cmd = args.command
        if cmd and cmd[0] == "--":
            cmd = cmd[1:]
        if not cmd:
            print("ERROR: missing command after exec --", file=sys.stderr)
            return 2
        env = os.environ.copy()
        env["GH_TOKEN"] = tok
        env["GITHUB_TOKEN"] = tok
        return subprocess.call(cmd, env=env)
    except RuntimeError as exc:
        print("ERROR: {}".format(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
