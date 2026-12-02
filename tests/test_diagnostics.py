import http.server
import socket
import sys
import threading

import pytest

from app.diagnostics import check_dns, check_http, check_tcp, is_allowed, run_diagnostics
from app.models import Category

ALLOW = ["localhost", "127.0.0.1", "*.corp.example", "10.20.0.0/16"]


@pytest.mark.parametrize("host,allowed", [
    ("localhost", True),
    ("srv-erp01.corp.example", True),
    ("SRV-ERP01.CORP.EXAMPLE", True),
    ("10.20.1.15", True),
    ("10.21.0.1", False),
    ("google.com", False),
    ("corp.example.attacker.com", False),
])
def test_allowlist(host, allowed):
    assert is_allowed(host, ALLOW) is allowed


def test_disallowed_host_is_never_contacted():
    results = run_diagnostics("example.org", 443, Category.SERVER, ALLOW)
    assert len(results) == 1 and results[0].skipped and results[0].check == "allowlist"


def test_dns_localhost():
    assert check_dns("localhost").ok


def test_dns_unknown_host():
    assert not check_dns("does-not-exist.invalid").ok


@pytest.fixture()
def http_server():
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_tcp_open_and_closed(http_server):
    assert check_tcp("127.0.0.1", http_server, 1.0).ok
    closed = check_tcp("127.0.0.1", free_port(), 3.0)
    assert not closed.ok
    if sys.platform != "win32":  # Windows retries the SYN and may report a timeout instead
        assert "refused" in closed.detail


def test_http_check(http_server):
    result = check_http(f"http://127.0.0.1:{http_server}/", 2.0)
    assert result.ok and result.detail.startswith("HTTP 200")


class RedirectHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(302)
        self.send_header("Location", "http://example.org/")  # not on the allowlist
        self.end_headers()

    def log_message(self, *args):
        pass


def test_http_check_does_not_follow_redirects():
    server = http.server.HTTPServer(("127.0.0.1", 0), RedirectHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        result = check_http(f"http://127.0.0.1:{server.server_address[1]}/", 2.0)
        assert result.ok and result.detail == "HTTP 302"
    finally:
        server.shutdown()


def test_run_diagnostics_on_local_service(http_server):
    results = run_diagnostics("127.0.0.1", http_server, Category.SERVER, ALLOW, 1.0)
    checks = {r.check: r for r in results}
    assert checks["dns"].ok and checks["tcp"].ok
