"""Refuse extraction targets that point at the local machine or private networks."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit


class BlockedTarget(Exception):
    pass


async def check_public_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise BlockedTarget(f"scheme {parts.scheme!r} not allowed")
    host = parts.hostname
    if not host:
        raise BlockedTarget("missing host")
    if host.lower() in ("localhost", "metadata.google.internal") or host.lower().endswith(".local"):
        raise BlockedTarget(f"host {host} is local")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise BlockedTarget(f"cannot resolve {host}") from exc
    for info in infos:
        addr = ipaddress.ip_address(info[4][0])
        if not addr.is_global:
            raise BlockedTarget(f"{host} resolves to non-public address {addr}")
