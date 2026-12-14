"""Outbound callback safety for Nexus MCP Events.

A subscriber hands us a URL and we POST to it. That is a server-side request forgery surface, so the
specification's rules are enforced here, in one place, before any byte leaves:

* HTTPS only; no userinfo in the URL; no redirects (a 3xx is a failure, never followed);
* the host is resolved, EVERY resulting address must be public, and the connection is made to that exact
  validated IP while TLS still verifies the ORIGINAL hostname (otherwise DNS could change between the check
  and the dial);
* private, loopback, link-local, carrier-grade NAT, benchmarking, documentation and multicast ranges are
  refused, including IPv4-mapped IPv6;
* a bounded timeout and a bounded response size.

``validate_callback`` decides; ``post_pinned`` delivers to an address that has already been decided on. They
are separate so the delivery can be tested against a local TLS server without a flag that weakens production.
"""
from __future__ import annotations

import http.client
import ipaddress
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urlsplit

TIMEOUT_SECONDS = 10.0
MAX_RESPONSE_BYTES = 64 * 1024

#: Ranges that are not "the public internet". Python's ``is_private`` covers most; the explicit list also
#: names the ones the specification calls out (100.64.0.0/10 carrier-grade NAT, 198.18.0.0/15, 192.0.0.0/24).
_BLOCKED = tuple(ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12",
    "192.0.0.0/24", "192.0.2.0/24", "192.168.0.0/16", "198.18.0.0/15", "198.51.100.0/24",
    "203.0.113.0/24", "224.0.0.0/4", "240.0.0.0/4",
    "::/128", "::1/128", "64:ff9b::/96", "100::/64", "2001:db8::/32", "fc00::/7", "fe80::/10", "ff00::/8",
))


class CallbackRefused(ValueError):
    """The URL or its resolved addresses are not an acceptable public HTTPS callback. ``reason`` is stable."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


@dataclass(frozen=True)
class Target:
    """A callback that has been decided on: dial ``ip``, speak TLS to ``host``."""

    host: str
    ip: str
    port: int
    path: str


def is_public(ip: str) -> bool:
    """False for anything that is not a globally routable unicast address."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:  # not an IP literal at all, so by definition not a public address
        return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    if any(addr in net for net in _BLOCKED):
        return False
    return not (addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
                or addr.is_reserved or addr.is_unspecified)


def validate_callback(url: str, *, resolver=socket.getaddrinfo) -> Target:
    """Parse and check a callback URL; return the Target to dial. Raises ``CallbackRefused`` otherwise."""
    parts = urlsplit(str(url or "").strip())
    if parts.scheme != "https":
        raise CallbackRefused("https_required")
    if parts.username or parts.password:
        raise CallbackRefused("userinfo_not_allowed")
    host = parts.hostname or ""
    if not host:
        raise CallbackRefused("host_missing")
    try:
        port = parts.port or 443
    except ValueError as exc:
        raise CallbackRefused("port_invalid") from exc
    try:
        infos = resolver(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise CallbackRefused("dns_failed", type(exc).__name__) from exc
    addresses = []
    for info in infos:
        ip = info[4][0]
        if ip not in addresses:
            addresses.append(ip)
    if not addresses:
        raise CallbackRefused("dns_empty")
    # EVERY address must be public: a name that resolves to one public and one internal address is the classic
    # rebinding trick, and we cannot know which one a later lookup would pick.
    blocked = [ip for ip in addresses if not is_public(ip)]
    if blocked:
        raise CallbackRefused("address_not_public", blocked[0])
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    return Target(host=host, ip=addresses[0], port=port, path=path)


def post_pinned(target: Target, headers: dict[str, str], body: bytes, *,
                ssl_context: ssl.SSLContext | None = None,
                timeout: float = TIMEOUT_SECONDS) -> tuple[int, bytes]:
    """POST to the already-validated address. Returns (status, response bytes). Never follows a redirect.

    The TCP connection goes to ``target.ip``; the TLS handshake verifies ``target.host`` and the Host header
    carries it. Network and TLS failures propagate as ``OSError``/``ssl.SSLError`` for the caller to classify.
    """
    context = ssl_context or ssl.create_default_context()
    raw = socket.create_connection((target.ip, target.port), timeout=timeout)
    try:
        tls = context.wrap_socket(raw, server_hostname=target.host)
    except Exception:
        raw.close()
        raise
    conn = http.client.HTTPSConnection(target.host, target.port, timeout=timeout, context=context)
    conn.sock = tls  # a pre-set socket stops http.client from dialling the hostname again
    try:
        conn.request("POST", target.path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, response.read(MAX_RESPONSE_BYTES)
    finally:
        conn.close()
