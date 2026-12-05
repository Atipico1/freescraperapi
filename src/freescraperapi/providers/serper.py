from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request, request_json,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://google.serper.dev/search"
TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}


class Serper(Provider):
    spec = ProviderSpec(
        id="serper",
        name="Serper",
        tasks=frozenset({"search"}),
        limits=(Limit("credits", "credit", Decimal(2500), "once", spend="signup_credit", unit_usd=Decimal("0.001")),),
        key_env=("SERPER_API_KEY",),
        quality={"search": 0.9},
        signup_url="https://serper.dev/signup",
        key_url="https://serper.dev/api-keys",
        docs_url="https://serper.dev/",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SearchRequest)
        return [Cost("credits", Decimal(1 if req.limit <= 10 else 2))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        payload: dict = {"q": req.query, "num": req.limit}
        if req.country:
            payload["gl"] = req.country.lower()
        if req.freshness:
            payload["tbs"] = TBS[req.freshness]
        try:
            body = await request_json(ctx, "POST", API, headers={"X-API-KEY": ctx.api_key or ""}, json=payload)
        except ProviderError as exc:
            if exc.kind == "invalid" and "credits" in exc.detail.lower():
                raise ProviderError("quota_exhausted", exc.detail, charged=False) from exc
            raise
        hits = [
            SearchHit(title=r.get("title") or r["link"], url=r["link"], snippet=r.get("snippet"),
                      published_at=_when(r.get("date")))
            for r in body.get("organic") or [] if r.get("link")
        ]
        credits = body.get("credits")
        cost = [Cost("credits", Decimal(str(credits)))] if credits is not None else None
        return ProviderReply(SearchData(hits=hits), cost=cost)


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value) if value else None
    except ValueError:
        return None
