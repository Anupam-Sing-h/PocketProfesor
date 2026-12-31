"""Build and exercise the Next staging proxy in a clean, disposable export."""

import json
import os
import secrets
import socket
import subprocess
from contextlib import ExitStack, closing
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

from dashboard import HOST, ROOT, server


def main():
    web = ROOT / "frontend"
    if any(path.name != ".env.example" for path in web.glob(".env*")):
        raise RuntimeError("Use a clean export without environment files")
    secret = secrets.token_hex(32)
    os.environ.update(
        NEXT_TELEMETRY_DISABLED="1",
        APP_MODE="synthetic-staging",
        NEXT_PUBLIC_APP_MODE="synthetic-staging",
        NEXT_PUBLIC_API_URL="/api",
        NEXT_PUBLIC_SUPABASE_URL="http://127.0.0.1:55431",
        NEXT_PUBLIC_SUPABASE_ANON_KEY="synthetic",
        NEXT_PUBLIC_STAGING_PDF_MIB="4",
        BACKEND_URL="http://127.0.0.1:8001",
        STAGING_PROXY_SECRET=secret,
        SEEDED_DEMO="0",
    )
    node = ["node", "node_modules/next/dist/bin/next"]
    subprocess.run([*node, "build", "--turbopack"], check=True, cwd=web)
    for overrides, reason in (
        ({"NEXT_PUBLIC_STAGING_PDF_MIB": "2"}, "Public settings differ"),
        ({"APP_MODE": "local", "NEXT_PUBLIC_APP_MODE": "local", "STAGING_PROXY_SECRET": "",
          "BACKEND_URL": "http://127.0.0.1:8000", "NEXT_PUBLIC_SUPABASE_URL": "https://production.invalid",
          "NEXT_PUBLIC_STAGING_PDF_MIB": None}, "Public settings differ"),
        ({"HTTP_PROXY": "http://proxy.invalid"}, "Unsafe staging configuration"),
    ):
        env = {k: v for k, v in {**os.environ, **overrides}.items() if v is not None}
        result = subprocess.run([*node, "start", "-H", HOST, "-p", "3001"], cwd=web, env=env,
                                capture_output=True, timeout=15)
        assert result.returncode and reason.encode() in result.stdout + result.stderr
    print("Changed cap, profile mismatch and proxy environment each prevented startup")
    chunks = list((web / ".next/static").rglob("*.js"))
    assert chunks and not any(secret.encode() in path.read_bytes() for path in chunks)
    print("No proxy credential in browser scripts")
    calls = []

    class Receiver(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            hop = self.headers.get_all("X-Study-Proxy", [])
            if self.server.server_port == 55431:
                assert not hop and self.path == "/auth/v1/user"
                body = {"role": "authenticated", "id": "sample"}
            else:
                assert hop == [secret]
                calls.append((self.path, len(data)))
                body = {"ok": True}
            assert self.headers["Authorization"] == "Bearer sample"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        do_POST = do_GET

    def request(path, body=None):
        with closing(HTTPConnection(HOST, 3001, timeout=20)) as connection:
            headers = {"Authorization": "Bearer sample", "X-Study-Proxy": "caller-controlled"}
            if body:
                headers["Content-Type"] = "multipart/form-data; boundary=sample"
            connection.request("POST" if body else "GET", "/api/" + path, body, headers)
            response = connection.getresponse()
            assert secret not in str(response.headers) and secret.encode() not in response.read()
            return response.status

    with ExitStack() as stack:
        with socket.socket() as probe:
            probe.bind((HOST, 3001))
        for port in (55431, 8001):
            target = stack.enter_context(ThreadingHTTPServer((HOST, port), Receiver))
            Thread(target=target.serve_forever, daemon=True).start()
            stack.callback(target.shutdown)
        stack.enter_context(server("frontend", [*node, "start", "-H", HOST, "-p", "3001"], 3001, "/"))
        with closing(HTTPConnection(HOST, 3001, timeout=20)) as page:
            page.request("GET", "/")
            response = page.getresponse()
            policy = response.headers["Content-Security-Policy"]
            assert "img-src 'self' data:" in policy and "connect-src 'self' http://127.0.0.1:55431" in policy
            assert secret.encode() not in response.read()
            print("Browser policy restricts images and connections to local fixtures")
        assert request("contents") == 200
        assert request("process-video", b"blocked") == 403
        prefix = b'--sample\r\nContent-Disposition: form-data; name="file"; filename="sample.pdf"\r\nContent-Type: application/pdf\r\n\r\n'
        end = b"\r\n--sample--\r\n"
        content = prefix + bytes(4 * 1024**2)
        assert request("process-pdf", content + b"x" + end) == 413
        assert request("process-pdf", content + end) == 200
        assert calls == [("/contents", 0), ("/process-pdf", len(content + end))]
        print("Proxy replaced the caller header, kept Auth separate and forwarded only the library and 4 MiB PDF")
        print("Video 403, oversized PDF 413, no credential in browser responses")


if __name__ == "__main__":
    main()
