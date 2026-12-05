from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    request_json,
)
from freescraperapi.types import Platform, SocialData, SocialItem, SocialOp, SocialRequest

API = "https://apidirect.io"
PRICE = Decimal("0.006")


@dataclass(frozen=True)
class Endpoint:
    path: str
    key: str
    kind: str
    per_page: int = 0
    param: str = "username"

    @property
    def paged(self) -> bool:
        return self.per_page > 0


ENDPOINTS: dict[tuple[Platform, SocialOp], Endpoint] = {
    ("instagram", "profile"): Endpoint("/v1/instagram/user", "user", "profile"),
    ("instagram", "posts"): Endpoint("/v1/instagram/user/posts", "posts", "post", 12),
    ("instagram", "post"): Endpoint("/v1/instagram/post", "post", "post"),
    ("instagram", "comments"): Endpoint("/v1/instagram/post/comments", "comments", "comment", 15),
    ("instagram", "search"): Endpoint("/v1/instagram/posts", "posts", "post", 10, "query"),
    ("x", "profile"): Endpoint("/v1/twitter/user", "user", "profile"),
    ("x", "posts"): Endpoint("/v1/twitter/user/tweets", "tweets", "post", 20),
    ("x", "post"): Endpoint("/v1/twitter/tweet", "tweet", "post"),
    ("x", "comments"): Endpoint("/v1/twitter/tweet/comments", "comments", "comment", 20),
    ("x", "search"): Endpoint("/v1/twitter/posts", "posts", "post", 20, "query"),
    ("tiktok", "profile"): Endpoint("/v1/tiktok/user", "user", "profile"),
    ("tiktok", "posts"): Endpoint("/v1/tiktok/user/videos", "videos", "post", 30),
    ("tiktok", "post"): Endpoint("/v1/tiktok/video", "video", "post"),
    ("tiktok", "comments"): Endpoint("/v1/tiktok/video/comments", "comments", "comment", 50),
    ("tiktok", "search"): Endpoint("/v1/tiktok/videos", "videos", "post", 10, "query"),
    ("threads", "profile"): Endpoint("/v1/threads/user", "user", "profile"),
    ("threads", "posts"): Endpoint("/v1/threads/user/posts", "posts", "post", 35),
    ("threads", "search"): Endpoint("/v1/threads/posts", "posts", "post", 10, "query"),
}

_MAX_PAGES = 5
_METRICS = {
    "likes": "likes", "comments": "comments", "replies": "comments", "shares": "shares", "retweets": "shares",
    "reposts": "reposts", "views": "views", "play_count": "views", "quotes": "quotes", "bookmarks": "bookmarks",
    "saves": "saves", "downloads": "downloads", "reply_count": "replies",
}
_PROFILE_METRICS = {
    "follower_count": "followers", "followers_count": "followers", "followers": "followers",
    "following_count": "following", "following": "following", "media_count": "posts", "tweet_count": "posts",
    "video_count": "posts", "likes": "likes",
}
_MEDIA_KEYS = ("thumbnail_url", "image_url", "cover", "video_url", "profile_pic_url_hd", "profile_pic_url",
               "avatar_hd", "avatar", "profile_image_url")


def _limit_id(platform: str, op: str) -> str:
    return f"{platform}_{op}"


def _limits() -> tuple[Limit, ...]:
    return tuple(Limit(_limit_id(p, o), "request", Decimal(50), "month", unit_usd=PRICE) for p, o in ENDPOINTS)


class ApiDirect(Provider):
    spec = ProviderSpec(
        id="api_direct",
        name="API Direct",
        tasks=frozenset({"social"}),
        limits=_limits(),
        key_env=("API_DIRECT_API_KEY",),
        overage="unknown",
        quality={"social": 0.8},
        social=frozenset(ENDPOINTS),
        signup_url="https://apidirect.io/signup",
        key_url="https://apidirect.io/dashboard/keys",
        docs_url="https://apidirect.io/docs",
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        ep = ENDPOINTS[(req.platform, req.operation)]
        return [Cost(_limit_id(req.platform, req.operation), Decimal(_pages(ep, req.limit)))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        ep = ENDPOINTS[(req.platform, req.operation)]
        params = _params(req, ep)
        if ep.paged:
            params["pages"] = _pages(ep, req.limit)
        body = await request_json(ctx, "GET", f"{API}{ep.path}", headers={"X-API-Key": ctx.api_key or ""}, params=params)
        if body.get("error") and ep.key not in body:
            raise ProviderError("transient", str(body["error"])[:200], charged=None)
        raw = body.get(ep.key)
        rows = raw if isinstance(raw, list) else ([raw] if raw else [])
        if not rows and not ep.paged:
            raise ProviderError("not_found", "empty result", charged=True)
        items = [_item(ep.kind, r, req) for r in rows][: req.limit if ep.paged else None]
        return ProviderReply(SocialData(platform=req.platform, operation=req.operation, items=items))


def _pages(ep: Endpoint, limit: int) -> int:
    return min(_MAX_PAGES, -(-limit // ep.per_page)) if ep.paged else 1


def _params(req: SocialRequest, ep: Endpoint) -> dict[str, Any]:
    t = req.target.strip()
    is_url = t.startswith("http")
    if ep.param == "query":
        return {"query": t}
    p, op = req.platform, req.operation
    if p == "instagram":
        if op in ("post", "comments"):
            return {"url": t} if is_url else {"code": t}
        return {"url": t} if is_url else {"username": t.lstrip("@")}
    if p == "x":
        if op in ("post", "comments"):
            m = re.search(r"/status/(\d+)", t)
            return {"tweet_id": m.group(1) if m else t}
        m = re.search(r"(?:x|twitter)\.com/([^/?#]+)", t)
        return {"username": (m.group(1) if m else t).lstrip("@")}
    if p == "tiktok":
        if op in ("post", "comments"):
            return {"url": t} if is_url else {"video_id": t}
        return {"url": t} if is_url else {"username": t.lstrip("@")}
    m = re.search(r"threads\.(?:com|net)/@([^/?#]+)", t)
    return {"username": (m.group(1) if m else t).lstrip("@")}


def _when(value: Any) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc) if value else None
    except (TypeError, ValueError):
        return None


def _metrics(row: dict[str, Any], names: dict[str, str]) -> dict[str, float]:
    out: dict[str, float] = {}
    for src, dst in names.items():
        v = row.get(src)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and dst not in out:
            out[dst] = float(v)
    return out


def _media(row: dict[str, Any]) -> list[str]:
    urls = [row[k] for k in _MEDIA_KEYS if isinstance(row.get(k), str) and row[k]]
    for slide in row.get("carousel_media") or []:
        urls += [u for u in (slide.get("image_url"), slide.get("video_url")) if u]
    return list(dict.fromkeys(urls))


def _item(kind: str, r: dict[str, Any], req: SocialRequest) -> SocialItem:
    if kind == "profile":
        return SocialItem(
            kind="profile", id=r.get("user_id") or r.get("id"), url=r.get("url"), author=r.get("username"),
            text=r.get("biography") or r.get("bio") or r.get("description"),
            created_at=_when(r.get("date_joined")), metrics=_metrics(r, _PROFILE_METRICS), media=_media(r),
            extra={k: r[k] for k in ("full_name", "name", "nickname", "category", "external_url") if r.get(k)}
            | {"verified": r.get("is_verified", r.get("verified"))},
        )
    ident = r.get("comment_id") or r.get("media_id") or r.get("video_id") or r.get("id") or r.get("url")
    return SocialItem(
        kind="comment" if kind == "comment" else "post", id=str(ident) if ident is not None else None,
        url=r.get("url"), author=r.get("author"), text=r.get("text") or r.get("snippet"),
        created_at=_when(r.get("date")), metrics=_metrics(r, _METRICS), media=_media(r),
        extra={k: r[k] for k in ("media_type", "duration", "video_duration", "lang", "hashtags", "mentions", "region")
               if r.get(k) not in (None, "", [])},
    )
