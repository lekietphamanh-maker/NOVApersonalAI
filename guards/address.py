"""Where an outside-chosen address may point. Every URL that came from a model, a web page, a mail or a paste goes
through check_url before Nova opens or fetches it; Nova's own settings (Ollama, its own servers) don't.

Blocks file:// and other non-web schemes, cloud metadata hosts, and any host that is or resolves to a private, loopback,
link-local or reserved address, so text on a web page can't steer Nova into the owner's router page or another PC on
the network. The owner can still open one of those on purpose (allow_private=True after they said yes).

Ported from OpenJarvis security/ssrf.py (Apache-2.0): the blocked ranges, the embedded-IPv4 and disguised-IPv4
checks, and failing closed when a name can't be resolved.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

WEB_SCHEMES = ("http", "https")
_METADATA_HOSTS = frozenset({"169.254.169.254", "metadata.google.internal", "metadata.google.com", "100.100.100.200"})
_BLOCKED_NETWORKS = tuple(ipaddress.ip_network(network) for network in (
    "0.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "169.254.0.0/16",
    "100.64.0.0/10",  # shared address space, where one cloud's metadata service lives
    "192.0.0.0/24", "198.18.0.0/15", "224.0.0.0/4", "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "64:ff9b:1::/48", "fc00::/7", "fe80::/10", "ff00::/8"))
_PUBLIC_PROTOCOL_ADDRESSES = frozenset(ipaddress.ip_address(ip) for ip in ("192.0.0.9", "192.0.0.10"))
_LOCAL_NAMES = ("localhost", ".localhost", ".local", ".lan", ".home", ".internal", ".home.arpa")


def _embedded_ipv4(address: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """The IPv4 inside an IPv4-mapped, IPv4-compatible, NAT64 or 6to4 IPv6 address (so ::ffff:127.0.0.1 is loopback)."""
    if address.ipv4_mapped is not None:
        return address.ipv4_mapped
    packed = address.packed
    if packed[:12] == bytes.fromhex("0064ff9b0000000000000000"):
        return ipaddress.IPv4Address(packed[12:])
    if packed[:2] == b"\x20\x02":
        return ipaddress.IPv4Address(packed[2:6])
    if packed[:12] == b"\x00" * 12 and address not in (ipaddress.IPv6Address("::"), ipaddress.IPv6Address("::1")):
        return ipaddress.IPv4Address(packed[12:])
    return None


def is_private_address(text: str) -> bool:
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        address = _embedded_ipv4(address) or address
    return address not in _PUBLIC_PROTOCOL_ADDRESSES and any(address in network for network in _BLOCKED_NETWORKS)


def _disguised_ipv4(host: str) -> ipaddress.IPv4Address | None:
    """2130706433, 0x7f000001 and 127.1 all mean 127.0.0.1 to the system resolver, though not to ipaddress."""
    try:
        address = ipaddress.IPv4Address(socket.inet_aton(host))
    except OSError:
        return None
    return None if str(address) == host else address


def _literal_problem(host: str) -> str | None:
    if host in _METADATA_HOSTS:
        return f"{host} is a cloud metadata address"
    return f"{host} is a private or local address" if is_private_address(host) else None


def check_url(url: str, allow_private: bool = False, resolve: bool = True, fail_closed: bool = True) -> str | None:
    """None when the address is safe to open; otherwise why not, in words the owner can be told. fail_closed=False lets
    a name that can't be looked up through (for the browser, which then fails on its own)."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in WEB_SCHEMES:
        return f"only web addresses (http, https) can be opened this way, not {parsed.scheme or 'this'}:"
    host = (parsed.hostname or "").rstrip(".").lower()
    if not host:
        return "the address has no host"
    if host in _METADATA_HOSTS:
        return f"{host} is a cloud metadata address"
    if allow_private:
        return None
    if host == "localhost" or host.endswith(_LOCAL_NAMES):
        return f"{host} is on this PC or the home network"
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        embedded = _embedded_ipv4(literal) if isinstance(literal, ipaddress.IPv6Address) else None
        return _literal_problem(str(embedded)) if embedded else _literal_problem(host)
    disguised = _disguised_ipv4(host)
    if disguised is not None:
        return _literal_problem(str(disguised))
    if not resolve:
        return None
    try:
        resolved = socket.getaddrinfo(host, None, socket.AF_UNSPEC, socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        return f"{host} could not be looked up" if fail_closed else None
    for *_, socket_address in resolved:
        if is_private_address(str(socket_address[0])):
            return f"{host} points to a private address ({socket_address[0]})"
    return None
