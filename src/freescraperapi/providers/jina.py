from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, one, request_json,
)
from freescraperapi.types import ExtractData, ExtractRequest

_FORMAT = {"markdown": "markdown", "text": "text", "html": "html"}


class Jina(Provider):
    spec = ProviderSpec(
        id="jina",
        name="Jina Reader",
        tasks=frozenset({"extract"}),
        limits=(Limit("rpm", "request", Decimal(20), "minute"),),
        needs_key=False,
        key_env=("JINA_API_KEY",),
        quality={"extract": 0.7},
        docs_url="https://jina.ai/reader/",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("rpm")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, ExtractRequest)
        headers = {"Accept": "application/json", "X-Return-Format": _FORMAT[req.format], **bearer(ctx)}
        if req.render_js:
            headers["X-Engine"] = "browser"
        body = await request_json(ctx, "GET", f"https://r.jina.ai/{req.url}", headers=headers)
        data = body.get("data") or {}
        content = data.get("content") or data.get("html") or data.get("text") or ""
        if body.get("code") not in (None, 200):
            raise ProviderError("transient", f"jina code {body.get('code')}")
        return ProviderReply(ExtractData(
            url=data.get("url") or str(req.url), title=data.get("title"), content=content, format=req.format,
        ))
