from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, ErrorKind, Limit, Provider, ProviderError, ProviderReply, ProviderSpec,
    QuotaSnapshot, Request, request_json,
)
from freescraperapi.types import (
    ExtractData, ExtractRequest, SearchData, SearchHit, SearchRequest, SocialData, SocialItem,
    SocialRequest,
)

API = "https://www.monocrawl.com/v1"
_DATE_POSTED = {"day": "last-day", "week": "last-week", "month": "last-month", "year": "last-year"}

# (platform, operation) -> (path, query param carrying the target, credits per call)
_SOCIAL = {
    ("instagram", "profile"): ("instagram/profile", "handle", 1),
    ("instagram", "posts"): ("instagram/posts", "handle", 1),
    ("tiktok", "profile"): ("tiktok/profile", "handle", 1),
    ("threads", "profile"): ("threads/profile", "handle", 1),
    ("x", "profile"): ("x/profile", "handle", 1),
    ("x", "post"): ("x/tweet", "url", 1),
    ("youtube", "transcript"): ("youtube/post-transcript", "url", 2),
}
_ERROR_KINDS: dict[str, ErrorKind] = {
    "insufficient_credits": "quota_exhausted", "rate_limited": "rate_limited", "not_found": "not_found",
    "invalid_request": "invalid", "unauthorized": "auth", "invalid_api_key": "auth",
}


def _headers(ctx: CallContext) -> dict[str, str]:
    return {"x-api-key": ctx.api_key or ""}


def _unwrap(body: dict) -> dict:
    if body.get("success") is False:
        err = body.get("error") or {}
        kind = _ERROR_KINDS.get(str(err.get("type", "")).lower(), "transient")
        raise ProviderError(kind, str(err.get("message", ""))[:200], charged=body.get("credits_used") not in (0, None) or None)
    return body


def _used(body: dict) -> list[Cost] | None:
    used = body.get("credits_used")
    return [Cost("credits", Decimal(str(used)))] if isinstance(used, (int, float)) else None


def _num(value: Any) -> float | None:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _item(raw: dict, kind: str, author: str | None = None) -> SocialItem:
    metrics = {k: v for k in ("followers", "following", "likes", "comments", "views", "shares", "posts")
               if (v := _num(raw.get(k) if k in raw else raw.get(f"{k}_count"))) is not None}
    created = raw.get("created_at") or raw.get("timestamp")
    try:
        created_at = datetime.fromisoformat(created.replace("Z", "+00:00")) if isinstance(created, str) else None
    except ValueError:
        created_at = None
    media = [m for m in (raw.get("media") or []) if isinstance(m, str)]
    return SocialItem(
        kind=kind,  # type: ignore[arg-type]
        id=str(raw["id"]) if raw.get("id") is not None else None,
        url=raw.get("url"),
        author=raw.get("handle") or raw.get("username") or raw.get("author") or author,
        text=raw.get("text") or raw.get("caption") or raw.get("bio") or raw.get("description"),
        created_at=created_at,
        metrics=metrics,
        media=media,
        extra={k: raw[k] for k in ("name", "verified", "location") if k in raw},
    )


class Monocrawl(Provider):
    spec = ProviderSpec(
        retired="service shut down (DEPLOYMENT_NOT_FOUND, 2026-12-05)",
        id="monocrawl",
        name="Monocrawl",
        tasks=frozenset({"extract", "search", "social"}),
        limits=(Limit("credits", "credit", Decimal(150), "once", spend="signup_credit"),),
        key_env=("MONOCRAWL_API_KEY",),
        quality={"extract": 0.7, "search": 0.7, "social": 0.7},
        social=frozenset(_SOCIAL),
        signup_url="https://www.monocrawl.com/",
        key_url="https://www.monocrawl.com/dashboard/api/keys",
        docs_url="https://www.monocrawl.com/docs/endpoints",
    )

    def estimate(self, req: Request) -> list[Cost]:
        if isinstance(req, SearchRequest):
            return [Cost("credits", Decimal(3))]
        if isinstance(req, SocialRequest):
            return [Cost("credits", Decimal(_SOCIAL[(req.platform, req.operation)][2]))]
        return [Cost("credits", Decimal(1))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        if isinstance(req, SearchRequest):
            return await self._search(req, ctx)
        if isinstance(req, SocialRequest):
            return await self._social(req, ctx)
        assert isinstance(req, ExtractRequest)
        body = _unwrap(await request_json(ctx, "GET", f"{API}/web/scrape", headers=_headers(ctx), params={
            "url": str(req.url), "format": "html" if req.format == "html" else "markdown",
            "render_js": "true" if req.render_js else None,
        }))
        data = body.get("data") or {}
        if data.get("status_code") == 404:
            raise ProviderError("not_found", "target returned 404", charged=True)
        content = data.get("content")
        if not isinstance(content, str):
            raise ProviderError("transient", "no content in response", charged=None)
        return ProviderReply(ExtractData(url=data.get("url") or str(req.url), content=content, format=req.format), cost=_used(body))

    async def _search(self, req: SearchRequest, ctx: CallContext) -> ProviderReply:
        body = _unwrap(await request_json(ctx, "GET", f"{API}/google/search", headers=_headers(ctx), params={
            "query": req.query,
            "region": req.country.upper() if req.country else None,
            "date_posted": _DATE_POSTED[req.freshness] if req.freshness else None,
        }))
        data = body.get("data") or {}
        rows = data.get("items") or data.get("results") or data.get("organic") or []
        hits = []
        for h in rows:
            url = h.get("url") or h.get("link")
            if url:
                hits.append(SearchHit(title=h.get("title") or url, url=url, snippet=h.get("description") or h.get("snippet")))
        return ProviderReply(SearchData(hits=hits[: req.limit]), cost=_used(body))

    async def _social(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        path, param, _ = _SOCIAL[(req.platform, req.operation)]
        target = req.target.lstrip("@") if param == "handle" else req.target
        body = _unwrap(await request_json(ctx, "GET", f"{API}/{path}", headers=_headers(ctx), params={
            param: target, "cursor": ctx.cursor,
        }))
        data = body.get("data") or {}
        if req.operation == "transcript":
            segments = data.get("segments") or data.get("transcript") or []
            items = [
                SocialItem(kind="transcript_segment", text=s.get("text"),
                           extra={"start": s.get("start"), "duration": s.get("duration")})
                for s in segments if isinstance(s, dict)
            ]
        elif req.operation == "posts":
            items = [_item(p, "post", target) for p in data.get("items") or []][: req.limit]
        else:
            items = [_item(data, "profile" if req.operation == "profile" else "post")]
        return ProviderReply(
            SocialData(platform=req.platform, operation=req.operation, items=items, next_cursor=data.get("cursor")),
            cost=_used(body), next_cursor=data.get("cursor"),
        )

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot | None:
        body = await request_json(ctx, "GET", f"{API}/credits/balance", headers=_headers(ctx))
        remaining = (body.get("data") or {}).get("credits_remaining")
        if remaining is None:
            return None
        return QuotaSnapshot(remaining={"credits": Decimal(str(remaining))})
