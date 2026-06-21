"""
figmagen/app.py — sample Python application

Demonstrates calling the Hermes Agent API server (running as a sidecar
container) from inside the same Docker Compose stack.

The Hermes container is reachable at http://hermes:8642 on the shared
hermes-net Docker network.  HERMES_API_URL and HERMES_API_KEY are injected
as environment variables in docker-compose.yml.
"""

import os
import json
import http.server
import urllib.request
import urllib.error
from typing import Any

HERMES_API_URL = os.environ.get("HERMES_API_URL", "http://localhost:8642")
HERMES_API_KEY = os.environ.get("HERMES_API_KEY", "")
PORT = int(os.environ.get("PORT", "8000"))


def call_hermes(prompt: str, model: str = "gemma3") -> str:
    """
    Send a single-turn chat request to the Hermes OpenAI-compatible API server
    and return the assistant's reply text.
    """
    payload = json.dumps(
        {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
        }
    ).encode()

    req = urllib.request.Request(
        f"{HERMES_API_URL}/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {HERMES_API_KEY}",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=120) as resp:
        body: Any = json.loads(resp.read())

    return body["choices"][0]["message"]["content"]


class RequestHandler(http.server.BaseHTTPRequestHandler):
    """Minimal HTTP server for demonstration purposes."""

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
        elif self.path.startswith("/generate"):
            # ?prompt=<text>  — quick demo endpoint
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            prompt = qs.get("prompt", ["Describe a Figma component"])[0]
            try:
                reply = call_hermes(prompt)
                self._send_json(200, {"response": reply})
            except urllib.error.URLError as exc:
                self._send_json(502, {"error": str(exc)})
        else:
            self._send_json(404, {"error": "not found"})

    def _send_json(self, status: int, body: Any) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, fmt: str, *args: Any) -> None:  # quieter logs
        print(f"[app] {fmt % args}")


if __name__ == "__main__":
    print(f"[app] Starting on port {PORT}")
    print(f"[app] Hermes API → {HERMES_API_URL}")
    server = http.server.HTTPServer(("0.0.0.0", PORT), RequestHandler)
    server.serve_forever()
