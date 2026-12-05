from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://api.toolzerhub.com"


class ToolzerHub(Provider):
    spec = ProviderSpec(
        id="toolzerhub",
        name="ToolzerHub",
        tasks=frozenset({"social"}),
        limits=(
            Limit("credits", "credit", Decimal(100), "month", "anniversary", unit_usd=Decimal("0.0019")),
            Limit("rpm", "request", Decimal(180), "minute"),
        ),
        key_env=("TOOLZERHUB_API_KEY",),
        quality={"social": 0.7},
        social=frozenset({("instagram", "profile"), ("instagram", "posts"), ("instagram", "post")}),
        signup_url="https://toolzerhub.com/",
        key_url="https://toolzerhub.com/dashboard",
        docs_url="https://docs.toolzerhub.com",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return [*one("credits"), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        headers = {"x-api-key": ctx.api_key or ""}
        if req.operation == "profile":
            path, params = "/v1/instagram/user/info", {"username_or_url": req.target.lstrip("@")}
        elif req.operation == "posts":
            path = "/v1/instagram/user/posts"
            params = {"username_or_url": req.target.lstrip("@"), "count": min(req.limit, 50), "cursor": ctx.cursor}
        else:
            key = "url" if req.target.startswith("http") else "code"
            path, params = "/v1/instagram/media", {key: req.target}
        body = await request_json(ctx, "GET", f"{API}{path}", headers=headers, params=params)
        data = body.get("data")
        if data is None:
            reason = (body.get("details") or {}).get("reason")
            raise ProviderError("not_found", str(reason), charged=True)
        if req.operation == "profile":
            return _reply(req, [_profile(data)])
        if req.operation == "post":
            return _reply(req, [_media(data)])
        items = [_media(m) for m in data.get("items") or []]
        return _reply(req, items, data.get("next_max_id") if data.get("more_available") else None)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/v1/credits", headers={"x-api-key": ctx.api_key or ""})
        data = body.get("data") or {}
        start = data.get("period_start")
        try:
            period = datetime.fromisoformat(start.replace("Z", "+00:00")) if start else None
        except ValueError:
            period = None
        return QuotaSnapshot(remaining={"credits": Decimal(str(data.get("balance", 0)))}, period_start=period)


def _reply(req: SocialRequest, items: list[SocialItem], cursor: str | None = None) -> ProviderReply:
    data = SocialData(platform=req.platform, operation=req.operation, items=items)
    return ProviderReply(data, next_cursor=cursor)


def _count(node: Any) -> float | None:
    return float(node["count"]) if isinstance(node, dict) and node.get("count") is not None else None


def _profile(p: dict[str, Any]) -> SocialItem:
    username = p.get("username")
    pairs = {"followers": _count(p.get("edge_followed_by")), "following": _count(p.get("edge_follow"))}
    return SocialItem(
        kind="profile", id=p.get("id"), url=f"https://www.instagram.com/{username}/" if username else None,
        author=username, text=p.get("biography"), metrics={k: v for k, v in pairs.items() if v is not None},
        media=[p["profile_pic_url"]] if p.get("profile_pic_url") else [],
        extra={"full_name": p.get("full_name"), "is_verified": p.get("is_verified"),
               "is_private": p.get("is_private"), "is_partial": p.get("is_partial")},
    )


def _media(m: dict[str, Any]) -> SocialItem:
    caption = m.get("caption")
    text = caption.get("text") if isinstance(caption, dict) else caption
    taken = m.get("taken_at")
    pairs = {"likes": m.get("like_count"), "comments": m.get("comment_count"),
             "views": m.get("play_count") or m.get("view_count"), "shares": m.get("reshare_count")}
    code = m.get("code")
    return SocialItem(
        kind="post", id=str(m.get("pk")) if m.get("pk") is not None else code,
        url=f"https://www.instagram.com/p/{code}/" if code else None,
        author=(m.get("user") or {}).get("username"), text=text,
        created_at=datetime.fromtimestamp(taken, tz=timezone.utc) if isinstance(taken, (int, float)) else None,
        metrics={k: float(v) for k, v in pairs.items() if v is not None},
        extra={"media_type": m.get("media_type"), "product_type": m.get("product_type")},
    )
