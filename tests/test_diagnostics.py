import http.server
import socket
import sys
import threading
import time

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


class EndlessBodyHandler(http.server.BaseHTTPRequestHandler):
    """Promises a 1 GB gzip body and then sends it very slowly."""

    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(10**9))
        self.end_headers()
        try:
            for _ in range(50):
                self.wfile.write(b"\x00" * 1024)
                self.wfile.flush()
                time.sleep(0.1)
        except OSError:  # the client closed the connection without reading the body
            pass

    def log_message(self, *args):
        pass


def test_http_check_does_not_read_the_body():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), EndlessBodyHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        start = time.perf_counter()
        result = check_http(f"http://127.0.0.1:{server.server_address[1]}/", 2.0)
        assert result.ok and result.detail == "HTTP 200"
        assert time.perf_counter() - start < 1.5  # returned after the headers, body not consumed
    finally:
        server.shutdown()


def test_run_diagnostics_on_local_service(http_server):
    results = run_diagnostics("127.0.0.1", http_server, Category.SERVER, ALLOW, 1.0)
    checks = {r.check: r for r in results}
    assert checks["dns"].ok and checks["tcp"].ok


# --- TLS: certificates are validated; an untrusted one is still inspected and reported -------

import datetime as _dt  # noqa: E402
import ssl  # noqa: E402

from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import NameOID  # noqa: E402

from app.diagnostics import check_tls  # noqa: E402


@pytest.fixture(scope="module")
def tls_server(tmp_path_factory):
    """HTTPS server on 127.0.0.1 with a self-signed certificate (valid for 30 days)."""
    tmp = tmp_path_factory.mktemp("tls")
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = _dt.datetime.now(_dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - _dt.timedelta(days=1)).not_valid_after(now + _dt.timedelta(days=30))
            .add_extension(x509.SubjectAlternativeName([x509.DNSName("localhost")]), critical=False)
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    cert_file, key_file = tmp / "cert.pem", tmp / "key.pem"
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    server = http.server.HTTPServer(("127.0.0.1", 0), http.server.SimpleHTTPRequestHandler)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_file, key_file)
    server.socket = ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1], str(cert_file)
    server.shutdown()


def test_tls_untrusted_certificate_is_reported_with_expiry(tls_server):
    port, _ = tls_server
    result = check_tls("localhost", port, 2.0)
    assert not result.ok
    assert "not trusted" in result.detail and "more days" in result.detail


def test_tls_trusted_with_internal_ca_bundle(tls_server):
    port, ca_bundle = tls_server
    result = check_tls("localhost", port, 2.0, warn_days=14, ca_bundle=ca_bundle)
    assert result.ok, result.detail


def test_http_rejects_untrusted_certificate(tls_server):
    port, ca_bundle = tls_server
    untrusted = check_http(f"https://localhost:{port}/", 2.0)
    assert not untrusted.ok and "not trusted" in untrusted.detail
    trusted = check_http(f"https://localhost:{port}/", 2.0, ca_bundle)
    assert trusted.ok, trusted.detail
