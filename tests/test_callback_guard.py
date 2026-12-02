"""Nexus MCP Events: the outbound callback guard (SSRF safety and pinned delivery)."""
from __future__ import annotations

import http.server
import json
import shutil
import socket
import ssl
import subprocess
import threading

import pytest

from core.services.nexus_events import callback_guard as guard



def _resolver(*ips):
    return lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]


def _tls_server(tmp_path, handler_cls):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("openssl not available")
    key, crt = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt),
                    "-days", "1", "-subj", "/CN=hooks.test", "-addext", "subjectAltName=DNS:hooks.test"],
                   check=True, capture_output=True)
    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    srv_ctx.load_cert_chain(str(crt), str(key))
    server = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
    server.socket = srv_ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client_ctx = ssl.create_default_context(cafile=str(crt))
    return server, client_ctx


def _handler(status, record):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            record.append((self.headers.get("Host"), dict(self.headers), self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            self.send_response(status)
            if status in (301, 302):
                self.send_header("Location", "https://elsewhere.test/")
            self.end_headers()
            self.wfile.write(json.dumps({"challenge": "c"}).encode())

        def log_message(self, *a):
            pass
    return H


@pytest.mark.parametrize("ip, public", [
    ("8.8.8.8", True), ("2606:4700:4700::1111", True), ("52.6.94.121", True),
    ("127.0.0.1", False), ("10.0.0.39", False), ("192.168.1.1", False), ("172.16.5.5", False),
    ("169.254.169.254", False), ("100.64.0.1", False), ("100.75.136.21", False), ("198.18.0.1", False),
    ("192.0.0.5", False), ("0.0.0.0", False), ("224.0.0.1", False), ("240.0.0.1", False),
    ("::1", False), ("fe80::1", False), ("fc00::1", False), ("::ffff:10.0.0.1", False), ("::ffff:8.8.8.8", True),
    # mapped forms of ranges the standard library does not flag by itself: only our explicit unwrapping catches them
    ("::ffff:100.64.0.1", False), ("::ffff:198.18.0.1", False), ("::ffff:192.0.0.5", False),
    ("not-an-ip", False),
])
def test_only_globally_routable_addresses_are_public(ip, public):
    assert guard.is_public(ip) is public


def _resolver(*ips):
    return lambda host, port, type=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port)) for ip in ips]


@pytest.mark.parametrize("url, reason", [
    ("http://hooks.example.com/cb", "https_required"),
    ("ftp://hooks.example.com/cb", "https_required"),
    ("hooks.example.com/cb", "https_required"),
    ("https://user:pw@hooks.example.com/cb", "userinfo_not_allowed"),  # pragma: allowlist secret  (userinfo: must be refused)
    ("https:///cb", "host_missing"),
    ("https://hooks.example.com:notaport/cb", "port_invalid"),
])
def test_malformed_or_insecure_callbacks_are_refused_before_any_lookup(url, reason):
    def boom(*a, **k):
        raise AssertionError("resolved a refused URL")
    with pytest.raises(guard.CallbackRefused) as exc:
        guard.validate_callback(url, resolver=boom)
    assert exc.value.reason == reason


def test_every_resolved_address_must_be_public_so_rebinding_to_an_internal_one_is_refused():
    with pytest.raises(guard.CallbackRefused) as exc:
        guard.validate_callback("https://hooks.example.com/cb", resolver=_resolver("8.8.8.8", "10.0.0.39"))
    assert (exc.value.reason, str(exc.value)) == ("address_not_public", "address_not_public: 10.0.0.39")


def test_dns_failure_and_empty_answer_are_refusals_not_crashes():
    def fail(*a, **k):
        raise socket.gaierror("nope")
    with pytest.raises(guard.CallbackRefused) as exc:
        guard.validate_callback("https://hooks.example.com/cb", resolver=fail)
    assert exc.value.reason == "dns_failed"
    with pytest.raises(guard.CallbackRefused) as exc2:
        guard.validate_callback("https://hooks.example.com/cb", resolver=_resolver())
    assert exc2.value.reason == "dns_empty"


def test_a_public_callback_yields_the_exact_target_to_dial():
    target = guard.validate_callback("https://hooks.example.com:8443/mcp-events/cb_1?x=1", resolver=_resolver("8.8.8.8", "8.8.8.8"))
    assert target == guard.Target(host="hooks.example.com", ip="8.8.8.8", port=8443, path="/mcp-events/cb_1?x=1")


# ------------------------------------------------------------ delivery against a real local TLS server

def _tls_server(tmp_path, handler_cls):
    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("openssl not available")
    key, crt = tmp_path / "k.pem", tmp_path / "c.pem"
    subprocess.run([openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(crt),
                    "-days", "1", "-subj", "/CN=hooks.test", "-addext", "subjectAltName=DNS:hooks.test"],
                   check=True, capture_output=True)
    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    srv_ctx.load_cert_chain(str(crt), str(key))
    server = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
    server.socket = srv_ctx.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client_ctx = ssl.create_default_context(cafile=str(crt))
    return server, client_ctx


def _handler(status, record):
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            record.append((self.headers.get("Host"), dict(self.headers), self.rfile.read(int(self.headers.get("Content-Length", 0)))))
            self.send_response(status)
            if status in (301, 302):
                self.send_header("Location", "https://elsewhere.test/")
            self.end_headers()
            self.wfile.write(json.dumps({"challenge": "c"}).encode())

        def log_message(self, *a):
            pass
    return H


def test_post_pinned_dials_the_validated_ip_but_verifies_and_sends_the_original_hostname(tmp_path):
    seen: list = []
    server, ctx = _tls_server(tmp_path, _handler(200, seen))
    target = guard.Target(host="hooks.test", ip="127.0.0.1", port=server.server_address[1], path="/cb")
    status, payload = guard.post_pinned(target, {"Content-Type": "application/json"}, b'{"x":1}', ssl_context=ctx)
    assert (status, json.loads(payload)) == (200, {"challenge": "c"})
    assert seen[0][0] == f"hooks.test:{server.server_address[1]}" and seen[0][2] == b'{"x":1}'


def test_tls_hostname_mismatch_is_a_failure_so_a_pinned_ip_cannot_impersonate_another_host(tmp_path):
    server, ctx = _tls_server(tmp_path, _handler(200, []))
    wrong = guard.Target(host="other.test", ip="127.0.0.1", port=server.server_address[1], path="/cb")
    with pytest.raises(ssl.SSLCertVerificationError):
        guard.post_pinned(wrong, {}, b"", ssl_context=ctx)


def test_a_redirect_is_returned_as_a_status_and_never_followed(tmp_path):
    seen: list = []
    server, ctx = _tls_server(tmp_path, _handler(302, seen))
    target = guard.Target(host="hooks.test", ip="127.0.0.1", port=server.server_address[1], path="/cb")
    status, _ = guard.post_pinned(target, {}, b"x", ssl_context=ctx)
    assert status == 302 and len(seen) == 1
