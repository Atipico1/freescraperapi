from __future__ import annotations

import json
import os
from decimal import Decimal
from urllib.parse import urlencode

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    bearer, one, request_json, send,
)
from freescraperapi.types import ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest

API = "https://api.brightdata.com/request"
DEFAULT_UNLOCKER_ZONE = "web_unlocker1"
DEFAULT_SERP_ZONE = "mcp_serp"
_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}


class BrightData(Provider):
    """Zones come from BRIGHTDATA_UNLOCKER_ZONE (default web_unlocker1) and BRIGHTDATA_SERP_ZONE (default mcp_serp)."""

    spec = ProviderSpec(
        id="brightdata",
        name="Bright Data",
        tasks=frozenset({"extract", "search"}),
        limits=(Limit("requests", "request", Decimal(5000), "month", "anniversary", unit_usd=Decimal("0.0015")),),
        key_env=("BRIGHTDATA_API_KEY",),
        overage="unknown",
        quality={"extract": 0.9, "search": 0.8},
        signup_url="https://brightdata.com/",
        key_url="https://brightdata.com/cp/setting/users",
        docs_url="https://docs.brightdata.com/api-reference/rest-api/unlocker/unlock-website",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("requests")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        assert isinstance(req, ExtractRequest)
        payload = {
            "zone": os.environ.get("BRIGHTDATA_UNLOCKER_ZONE") or DEFAULT_UNLOCKER_ZONE,
            "url": str(req.url),
            "format": "raw",
        }
        if req.format != "html":
            payload["data_format"] = "markdown"
        resp = await send(ctx, "POST", API, headers=bearer(ctx), json=payload)
        return ProviderReply(ExtractData(url=str(req.url), content=resp.text, format=req.format))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        query = {"q": req.query, "brd_json": 1}
        if req.country:
            query["gl"] = req.country.lower()
        if req.freshness:
            query["tbs"] = _TBS[req.freshness]
        payload = {
            "zone": os.environ.get("BRIGHTDATA_SERP_ZONE") or DEFAULT_SERP_ZONE,
            "url": f"https://www.google.com/search?{urlencode(query)}",
            "format": "raw",
        }
        body = await request_json(ctx, "POST", API, headers=bearer(ctx), json=payload)
        if isinstance(body, dict) and isinstance(body.get("body"), str):
            try:
                body = json.loads(body["body"])
            except ValueError as exc:
                raise ProviderError("transient", "unparseable SERP body", charged=None) from exc
        organic = body.get("organic") if isinstance(body, dict) else None
        hits = [
            SearchHit(title=h.get("title") or h["link"], url=h["link"], snippet=h.get("description"))
            for h in organic or [] if h.get("link")
        ][: req.limit]
        return ProviderReply(SearchData(hits=hits))
