from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, send,
)
from freescraperapi.types import Platform, SocialData, SocialItem, SocialRequest

API = "https://api.supadata.ai/v1"
_TRANSCRIPT: tuple[Platform, ...] = ("youtube", "tiktok", "instagram", "x", "facebook")
_ERRORS = {"transcript-unavailable": "not_found", "not-found": "not_found", "forbidden": "not_found",
           "invalid-request": "invalid", "unauthorized": "auth", "limit-exceeded": "quota_exhausted"}


class Supadata(Provider):
    spec = ProviderSpec(
        id="supadata",
        name="Supadata",
        tasks=frozenset({"social"}),
        limits=(
            Limit("credits", "credit", Decimal(100), "month", "anniversary", unit_usd=Decimal("0.0057")),
            Limit("rpm", "request", Decimal(60), "minute"),
        ),
        key_env=("SUPADATA_API_KEY",),
        quality={"social": 0.8},
        social=frozenset(
            {(p, "transcript") for p in _TRANSCRIPT} | {(p, "post") for p in _TRANSCRIPT}
        ),
        signup_url="https://dash.supadata.ai/signup",
        key_url="https://dash.supadata.ai/",
        docs_url="https://docs.supadata.ai",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return [*one("credits"), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        headers = {"x-api-key": ctx.api_key or ""}
        if req.operation == "post":
            resp = await send(ctx, "GET", f"{API}/metadata", headers=headers, params={"url": req.target})
            return ProviderReply(_data(req, [_metadata(resp.json())]))
        resp = await send(ctx, "GET", f"{API}/transcript", headers=headers, params={
            "url": req.target, "lang": req.lang, "mode": "native",
        })
        body = resp.json()
        if resp.status_code == 206 or (body.get("error") and "content" not in body):
            kind = _ERRORS.get(str(body.get("error")), "transient")
            raise ProviderError(kind, str(body.get("message") or body.get("error"))[:200], charged=False)  # type: ignore[arg-type]
        content = body.get("content")
        if isinstance(content, str):
            chunks: list[dict[str, Any]] = [{"text": content, "offset": 0, "duration": 0}]
        else:
            chunks = content or []
        items = [
            SocialItem(
                kind="transcript_segment", text=c.get("text"),
                extra={"start": c.get("offset", 0) / 1000, "duration": c.get("duration", 0) / 1000,
                       "lang": c.get("lang") or body.get("lang")},
            )
            for c in chunks
        ]
        return ProviderReply(_data(req, items))

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        resp = await send(ctx, "GET", f"{API}/me", headers={"x-api-key": ctx.api_key or ""})
        body = resp.json()
        left = Decimal(str(body.get("maxCredits", 0))) - Decimal(str(body.get("usedCredits", 0)))
        return QuotaSnapshot(remaining={"credits": max(left, Decimal(0))})


def _data(req: SocialRequest, items: list[SocialItem]) -> SocialData:
    return SocialData(platform=req.platform, operation=req.operation, items=items)


def _metadata(m: dict[str, Any]) -> SocialItem:
    author, stats, media = m.get("author") or {}, m.get("stats") or {}, m.get("media") or {}
    created = m.get("createdAt")
    try:
        when = datetime.fromisoformat(created.replace("Z", "+00:00")) if created else None
    except ValueError:
        when = None
    metrics = {k: float(v) for k, v in stats.items() if v is not None}
    return SocialItem(
        kind="post", id=m.get("id"), url=m.get("url"), author=author.get("username") or author.get("displayName"),
        text=m.get("description") or m.get("title"), created_at=when, metrics=metrics,
        media=[u for u in (media.get("thumbnailUrl"),) if u],
        extra={"title": m.get("title"), "type": m.get("type"), "duration": media.get("duration"),
               "tags": m.get("tags"), "additional": m.get("additionalData")},
    )
