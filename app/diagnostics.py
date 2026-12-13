"""Read-only network diagnostics that run before an engineer looks at a ticket.

Safety rules:
- only hosts on the allowlist are ever contacted (no scanning of arbitrary targets),
- every check is read-only and has a short timeout.
"""

from __future__ import annotations

import fnmatch
import ipaddress
import shutil
import socket
import ssl
import subprocess
import sys
import time
from datetime import datetime, timezone

import httpx
from cryptography import x509

from app.models import Category, CheckResult


def is_allowed(host: str, allowlist: list[str]) -> bool:
    host = host.lower().strip()
    for rule in allowlist:
        rule = rule.lower().strip()
        if "/" in rule:  # CIDR, e.g. 10.20.0.0/16
            try:
                if ipaddress.ip_address(host) in ipaddress.ip_network(rule, strict=False):
                    return True
            except ValueError:
                continue
        elif fnmatch.fnmatch(host, rule):  # exact name or wildcard, e.g. *.corp.example
            return True
    return False


def _ms(start: float) -> float:
    return round((time.perf_counter() - start) * 1000, 1)


def check_dns(host: str) -> CheckResult:
    start = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
        addresses = sorted({info[4][0] for info in infos})
        return CheckResult(
            check="dns", target=host, ok=True,
            detail=f"resolves to {', '.join(addresses)}", latency_ms=_ms(start),
        )
    except socket.gaierror as exc:
        return CheckResult(
            check="dns", target=host, ok=False,
            detail=f"name resolution failed: {exc.strerror}", latency_ms=_ms(start),
        )


def check_ping(host: str, timeout_s: float) -> CheckResult:
    if shutil.which("ping") is None:
        return CheckResult(check="ping", target=host, ok=False, skipped=True,
                           detail="ping not available in this environment")
    start = time.perf_counter()
    try:
        if sys.platform == "win32":  # Windows ping: -n count, -w timeout in ms
            cmd = ["ping", "-n", "1", "-w", str(max(1, int(timeout_s * 1000))), host]
        else:
            cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout_s))), host]
        proc = subprocess.run(
            cmd,
            capture_output=True, text=True, timeout=timeout_s + 1,
        )
        ok = proc.returncode == 0
        if sys.platform == "win32":  # Windows returns 0 for "Destination host unreachable"
            ok = ok and "TTL=" in proc.stdout.upper()
        return CheckResult(check="ping", target=host, ok=ok, latency_ms=_ms(start),
                           detail="host answers ICMP echo" if ok else "no ICMP reply")
    except (subprocess.TimeoutExpired, OSError) as exc:
        return CheckResult(check="ping", target=host, ok=False, detail=f"ping failed: {exc}")


def check_tcp(host: str, port: int, timeout_s: float) -> CheckResult:
    target = f"{host}:{port}"
    start = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout_s):
            return CheckResult(check="tcp", target=target, ok=True,
                               detail="port open", latency_ms=_ms(start))
    except TimeoutError:
        return CheckResult(check="tcp", target=target, ok=False,
                           detail="connection timed out (filtered or host down)", latency_ms=_ms(start))
    except ConnectionRefusedError:
        return CheckResult(check="tcp", target=target, ok=False,
                           detail="connection refused (host up, service not listening)", latency_ms=_ms(start))
    except OSError as exc:
        return CheckResult(check="tcp", target=target, ok=False,
                           detail=f"connection failed: {exc}", latency_ms=_ms(start))


def _trusted_context(ca_bundle: str | None) -> ssl.SSLContext:
    """Certificate and hostname validation on; an internal CA bundle can be added."""
    return ssl.create_default_context(cafile=ca_bundle) if ca_bundle else ssl.create_default_context()


def _untrusted_tls(exc: BaseException) -> bool:
    return "CERTIFICATE_VERIFY_FAILED" in str(exc) or isinstance(
        exc.__cause__ or exc.__context__, ssl.SSLCertVerificationError)


def check_http(url: str, timeout_s: float, ca_bundle: str | None = None) -> CheckResult:
    start = time.perf_counter()
    try:
        # Redirects are not followed: they could lead to a host that is not on the allowlist.
        # The response is streamed and its body is never read - only the status code matters -
        # so a large or highly compressed body cannot exhaust memory (httpx CVE-2026-142228).
        with httpx.stream("GET", url, timeout=timeout_s, follow_redirects=False,
                          verify=_trusted_context(ca_bundle)) as resp:
            status = resp.status_code
        return CheckResult(check="http", target=url, ok=status < 500, latency_ms=_ms(start),
                           detail=f"HTTP {status}")
    except httpx.TimeoutException:
        return CheckResult(check="http", target=url, ok=False, latency_ms=_ms(start),
                           detail="request timed out (service may be hanging)")
    except httpx.HTTPError as exc:
        detail = ("TLS certificate not trusted (see the tls check; internal CA: "
                  "set DIAGNOSTICS_CA_BUNDLE)" if _untrusted_tls(exc)
                  else f"request failed: {exc.__class__.__name__}")
        return CheckResult(check="http", target=url, ok=False, latency_ms=_ms(start),
                           detail=detail)


def _peer_cert(host: str, port: int, ctx: ssl.SSLContext, timeout_s: float) -> bytes:
    with socket.create_connection((host, port), timeout=timeout_s) as sock:
        with ctx.wrap_socket(sock, server_hostname=host) as tls:
            return tls.getpeercert(binary_form=True)


def check_tls(host: str, port: int, timeout_s: float, warn_days: int = 14,
              ca_bundle: str | None = None) -> CheckResult:
    """Is the certificate trusted, and how long until it expires?

    The handshake is validated first. Only when validation fails is the certificate read a
    second time without validation, to report *why* it fails (expired, self-signed, wrong
    host). Nothing is sent over that connection and the check is then reported as failed.
    """
    target = f"{host}:{port}"
    start = time.perf_counter()
    problem = None
    try:
        try:
            der = _peer_cert(host, port, _trusted_context(ca_bundle), timeout_s)
        except ssl.SSLCertVerificationError as exc:
            problem = exc.verify_message or exc.reason or "verification failed"
            inspect = ssl.create_default_context()
            inspect.check_hostname = False
            inspect.verify_mode = ssl.CERT_NONE  # read-only inspection of a certificate already rejected above
            der = _peer_cert(host, port, inspect, timeout_s)
        not_after = _cert_not_after(der)
        days = (not_after - datetime.now(timezone.utc)).days
        expiry = (f"certificate expired {-days} days ago" if days < 0
                  else f"certificate valid for {days} more days (until {not_after:%Y-%m-%d})")
        ok = problem is None and days >= warn_days
        detail = f"certificate not trusted ({problem}); {expiry}" if problem else expiry
        return CheckResult(check="tls", target=target, ok=ok, detail=detail, latency_ms=_ms(start))
    except (OSError, ssl.SSLError, ValueError) as exc:
        return CheckResult(check="tls", target=target, ok=False, latency_ms=_ms(start),
                           detail=f"TLS handshake failed: {exc}")


def _cert_not_after(der: bytes) -> datetime:
    """Expiry date of a DER certificate (works for expired / self-signed certs too)."""
    return x509.load_der_x509_certificate(der).not_valid_after_utc


def run_diagnostics(
    host: str,
    port: int | None,
    category: Category,
    allowlist: list[str],
    timeout_s: float = 2.0,
    ca_bundle: str | None = None,
) -> list[CheckResult]:
    """Pick checks that make sense for the ticket and run them against an allowed host."""
    if not is_allowed(host, allowlist):
        return [CheckResult(check="allowlist", target=host, ok=False, skipped=True,
                            detail="host is not on the diagnostics allowlist - checks skipped")]

    results = [check_dns(host)]
    if not results[0].ok:
        return results  # nothing else can work without name resolution

    results.append(check_ping(host, timeout_s))
    if category in (Category.NETWORK, Category.SERVER, Category.APPLICATION):
        port = port or 443
        tcp = check_tcp(host, port, timeout_s)
        results.append(tcp)
        if tcp.ok and port in (443, 8443):
            results.append(check_tls(host, port, timeout_s, ca_bundle=ca_bundle))
            results.append(check_http(f"https://{host}:{port}/", timeout_s, ca_bundle))
        elif tcp.ok and port in (80, 8080, 8000):
            results.append(check_http(f"http://{host}:{port}/", timeout_s))
    return results


def summarize(results: list[CheckResult]) -> str:
    if not results:
        return "no diagnostics run"
    return "; ".join(
        f"{r.check} {r.target}: {'SKIPPED' if r.skipped else ('OK' if r.ok else 'FAIL')} - {r.detail}"
        for r in results
    )
