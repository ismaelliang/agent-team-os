#!/usr/bin/env python3
"""Local one-click GitHub App Manifest helper.

Starts on 127.0.0.1:8765, serves two manifest POST buttons (dev & verifier),
receives the OAuth-like conversion code from GitHub, and writes:
  - creds/<role>.pem  (chmod 600)
  - creds/<role>.json (non-secret metadata: id, slug, name, html_url)
"""

import html
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
CREDS_DIR = ROOT_DIR / "creds"
PORT = int(os.environ.get("MANIFEST_PORT", "8765"))
REPO_URL = "https://github.com/ismaelliang/agent-team-os"

APPS = {
    "dev-agent": {
        "name": "ismaelliang-dev-agent",
        "description": "Isolated dev agent for nat-mode path-guard demo (no workflows/admin).",
    },
    "verifier-agent": {
        "name": "ismaelliang-verifier-agent",
        "description": "Isolated verifier agent for nat-mode path-guard demo (no workflows/admin).",
    },
}


def make_manifest(role: str) -> str:
    spec = APPS[role]
    data = {
        "name": spec["name"],
        "url": REPO_URL,
        "hook_attributes": {
            "url": "https://example.com/webhook",
            "active": False,
        },
        "redirect_url": "http://127.0.0.1:{}/callback".format(PORT),
        "description": spec["description"],
        "public": False,
        "default_events": [],
        "default_permissions": {
            "contents": "write",
            "pull_requests": "write",
            "metadata": "read",
        },
    }
    return json.dumps(data)


def convert_code(code: str) -> dict:
    url = "https://api.github.com/app-manifests/{}/conversions".format(
        urllib.parse.quote(code, safe="")
    )
    req = urllib.request.Request(
        url,
        data=b"",
        headers={
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "agent-team-manifest-helper",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write("[manifest] " + (fmt % args) + "\n")
        sys.stderr.flush()

    def send_html(self, body: str, status: int = 200):
        raw = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            blocks = []
            for role, spec in APPS.items():
                meta_path = CREDS_DIR / "{}.json".format(role)
                if meta_path.exists():
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    install_url = "{}/installations/new".format(meta["html_url"])
                    blocks.append(
                        "<div style='margin:24px 0;padding:20px;border:2px solid #2da44e;border-radius:8px;'>"
                        "<h2>✅ {role}: {slug} (ID: {id})</h2>"
                        "<a href='{url}' style='font-size:20px;display:inline-block;padding:12px 24px;background:#2da44e;color:#fff;text-decoration:none;border-radius:6px;'>Install {slug}</a>"
                        "</div>".format(
                            role=html.escape(role),
                            slug=html.escape(meta["slug"]),
                            id=html.escape(str(meta["id"])),
                            url=html.escape(install_url),
                        )
                    )
                else:
                    manifest_json = html.escape(make_manifest(role), quote=True)
                    action = "https://github.com/settings/apps/new?state={}".format(
                        urllib.parse.quote(role)
                    )
                    blocks.append(
                        "<form method='post' action='{action}' style='margin:24px 0;padding:20px;border:2px solid #0969da;border-radius:8px;'>"
                        "<input type='hidden' name='manifest' value=\"{manifest}\">"
                        "<button type='submit' style='font-size:24px;padding:16px 32px;background:#0969da;color:#fff;border:none;border-radius:8px;cursor:pointer;'>Create {name}</button>"
                        "</form>".format(
                            action=html.escape(action, quote=True),
                            manifest=manifest_json,
                            name=html.escape(spec["name"]),
                        )
                    )
            self.send_html(
                "<!doctype html><html><body style='font-family:sans-serif;max-width:720px;margin:40px auto;'>"
                "<h1>GitHub App Manifest Setup</h1>"
                + "".join(blocks)
                + "</body></html>"
            )
            return

        if parsed.path == "/callback":
            qs = urllib.parse.parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            role = (qs.get("state") or ["unknown"])[0]
            if not code or role not in APPS:
                self.send_html("<h1>Invalid callback params</h1>", status=400)
                return
            try:
                data = convert_code(code)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                self.send_html(
                    "<h1>Conversion failed ({})</h1><pre>{}</pre>".format(
                        exc.code, html.escape(detail)
                    ),
                    status=500,
                )
                return
            CREDS_DIR.mkdir(parents=True, exist_ok=True)
            pem_path = CREDS_DIR / "{}.pem".format(role)
            pem_path.write_text(data["pem"], encoding="utf-8")
            os.chmod(str(pem_path), 0o600)

            meta = {
                "id": data["id"],
                "slug": data["slug"],
                "name": data["name"],
                "html_url": data["html_url"],
                "client_id": data.get("client_id"),
            }
            meta_path = CREDS_DIR / "{}.json".format(role)
            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
            sys.stderr.write(
                "[manifest] Saved {} (id={}, slug={})\n".format(
                    role, meta["id"], meta["slug"]
                )
            )
            sys.stderr.flush()
            self.send_response(302)
            self.send_header("Location", "/")
            self.end_headers()
            return

        self.send_html("<h1>Not found</h1>", status=404)


def main():
    CREDS_DIR.mkdir(parents=True, exist_ok=True)
    server = HTTPServer(("127.0.0.1", PORT), Handler)
    sys.stderr.write("[manifest] Listening on http://127.0.0.1:{}\n".format(PORT))
    sys.stderr.flush()
    server.serve_forever()


if __name__ == "__main__":
    main()
