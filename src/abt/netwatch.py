"""Socket samples from inside an emulator container (review IMPL-v0.2 m-09).

The egress gate covers requests from abt's own clients and OpenTofu. It does not see the
emulator container, which sits on Docker's default bridge and could open connections of
its own. After every fixture, Docker backends read the container's /proc/net socket
tables (`docker exec <name> cat ...`) and this module classifies every remote peer.

What a sample can show: any TCP socket open at that moment, including connections
closed within the last minute (Linux keeps them in TIME_WAIT for 60 s), and UDP sockets
that are still bound. What it cannot show: a short UDP exchange (for example one DNS
lookup) that ended before the sample, or anything between samples older than TIME_WAIT.
It is a sample, not a firewall.
"""

from __future__ import annotations

import ipaddress

PROC_FILES = ("tcp", "tcp6", "udp", "udp6")
LISTEN = "0A"


def _addr(hexaddr: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    if len(hexaddr) == 8:
        return ipaddress.IPv4Address(bytes.fromhex(hexaddr)[::-1])
    raw = b"".join(bytes.fromhex(hexaddr[i:i + 8])[::-1] for i in range(0, 32, 8))
    ip6 = ipaddress.IPv6Address(raw)
    return ip6.ipv4_mapped or ip6


def _is_local(ip) -> bool:
    return ip.is_loopback or ip.is_unspecified


def _is_private(ip) -> bool:
    return ip.is_private or ip.is_link_local


def classify(tables: dict[str, str]) -> dict[str, list[str]]:
    """Remote peers by kind. `external` is everything outside loopback, unspecified,
    private and link-local ranges; `private` is the bridge and VM side (the host's
    published-port traffic arrives from the bridge gateway)."""
    external, private = set(), set()
    for proto, text in tables.items():
        for line in text.splitlines()[1:]:
            parts = line.split()
            if len(parts) < 4 or ":" not in parts[2]:
                continue
            rem_hex, rem_port_hex = parts[2].rsplit(":", 1)
            if parts[3] == LISTEN:
                continue
            ip = _addr(rem_hex)
            port = int(rem_port_hex, 16)
            if _is_local(ip) or port == 0:
                continue
            peer = f"{proto} {ip}:{port}"
            (private if _is_private(ip) else external).add(peer)
    return {"external": sorted(external), "private": sorted(private)}

