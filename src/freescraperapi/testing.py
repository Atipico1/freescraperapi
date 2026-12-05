"""Helpers for provider tests: run a provider against a fake HTTP handler."""

from __future__ import annotations

import json as jsonlib
from collections.abc import Callable
from typing import Any

import httpx

from freescraperapi.providers.base import CallContext

Handler = Callable[[httpx.Request], httpx.Response]


def ctx_for(handler: Handler, api_key: str | None = "test-key", cursor: str | None = None) -> CallContext:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return CallContext(http=client, api_key=api_key, timeout_s=5, cursor=cursor)


def respond(status: int = 200, body: Any = None, headers: dict[str, str] | None = None) -> Handler:
    """Handler that records every request in `.calls` and returns one canned response."""
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if isinstance(body, str):
            return httpx.Response(status, text=body, headers=headers)
        return httpx.Response(status, json=body, headers=headers)

    handler.calls = calls  # type: ignore[attr-defined]
    return handler


def body_of(request: httpx.Request) -> Any:
    return jsonlib.loads(request.content) if request.content else None
