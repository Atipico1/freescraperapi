"""Python SDK. Runs the router in-process by default, or talks to a running `fsa serve` with base_url."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import httpx
from anyio.from_thread import start_blocking_portal

from freescraperapi.engine import Engine, LimitStatus, ProviderStatus
from freescraperapi.types import Candidate, Envelope, RoutePolicy

POLICY_FIELDS = frozenset(RoutePolicy.model_fields)


def _split(kwargs: dict[str, Any]) -> tuple[dict[str, Any], RoutePolicy | None]:
    policy = {k: kwargs.pop(k) for k in list(kwargs) if k in POLICY_FIELDS}
    return kwargs, RoutePolicy(**policy) if policy else None


class AsyncClient:
    """`await client.search("query", limit=5, strategy="cheapest")` — request fields and
    RoutePolicy fields can be mixed as keyword arguments."""

    def __init__(self, base_url: str | None = None, token: str | None = None, home: Path | None = None) -> None:
        self._engine = None if base_url else Engine.open(home)
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), timeout=660,
            headers={"Authorization": f"Bearer {token}"} if token else {},
        ) if base_url else None

    async def __aenter__(self) -> AsyncClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._engine:
            await self._engine.aclose()
            self._engine.close()
        if self._http:
            await self._http.aclose()

    async def extract(self, url: str, **kw: Any) -> Envelope:
        return await self.run({"task": "extract", "url": url, **kw})

    async def search(self, query: str, **kw: Any) -> Envelope:
        return await self.run({"task": "search", "query": query, **kw})

    async def social(self, platform: str, operation: str, target: str, **kw: Any) -> Envelope:
        return await self.run({"task": "social", "platform": platform, "operation": operation, "target": target, **kw})

    async def run(self, request: dict[str, Any], policy: RoutePolicy | None = None) -> Envelope:
        fields, kw_policy = _split(dict(request))
        policy = policy or kw_policy
        if self._engine:
            return await self._engine.run(self._engine.parse_request(fields), policy)
        resp = await self._post("/v1/run", {"request": fields, "policy": _dump(policy)})
        if "meta" not in resp:
            return Envelope.model_validate({"ok": False, "meta": {"request_id": ""},
                                            "error": resp.get("error") or {"code": "invalid_input", "message": str(resp)[:500]}})
        return Envelope.model_validate(resp)

    async def route(self, request: dict[str, Any], policy: RoutePolicy | None = None) -> list[Candidate]:
        fields, kw_policy = _split(dict(request))
        policy = policy or kw_policy
        if self._engine:
            return self._engine.route(self._engine.parse_request(fields), policy)
        resp = await self._post("/v1/route", {"request": fields, "policy": _dump(policy)})
        return [Candidate.model_validate(c) for c in resp]

    async def providers(self) -> list[ProviderStatus]:
        if self._engine:
            return self._engine.status()
        return [ProviderStatus.model_validate(p) for p in await self._get("/v1/providers")]

    async def quota(self) -> list[LimitStatus]:
        if self._engine:
            return self._engine.quota()
        return [LimitStatus.model_validate(q) for q in await self._get("/v1/quota")]

    async def sync_quota(self) -> dict[str, str]:
        if self._engine:
            return await self._engine.sync_quota()
        return await self._post("/v1/quota/sync", {})

    async def _get(self, path: str) -> Any:
        assert self._http is not None
        resp = await self._http.get(path)
        resp.raise_for_status()
        return resp.json()

    async def _post(self, path: str, body: dict) -> Any:
        assert self._http is not None
        resp = await self._http.post(path, json=body)
        try:
            payload = resp.json()
        except ValueError:
            resp.raise_for_status()
            raise
        if resp.status_code in (401, 403, 422) or (resp.status_code >= 400 and not isinstance(payload, dict)):
            resp.raise_for_status()
        return payload


class Client:
    """Synchronous twin of AsyncClient."""

    def __init__(self, base_url: str | None = None, token: str | None = None, home: Path | None = None) -> None:
        self._portal_cm = start_blocking_portal()
        self._portal = self._portal_cm.__enter__()
        self._client = self._portal.call(lambda: _make(base_url, token, home))

    def __enter__(self) -> Client:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._portal.call(self._client.aclose)
        self._portal_cm.__exit__(None, None, None)

    def __getattr__(self, name: str):
        method = getattr(self._client, name)
        return lambda *a, **kw: self._portal.call(lambda: method(*a, **kw))


async def _make(base_url: str | None, token: str | None, home: Path | None) -> AsyncClient:
    return AsyncClient(base_url, token, home)


def _dump(policy: RoutePolicy | None) -> dict | None:
    return policy.model_dump(mode="json", exclude_unset=True) if policy else None
