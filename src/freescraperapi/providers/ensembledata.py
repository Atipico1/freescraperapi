from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot, Request,
    request_json,
)
from freescraperapi.providers.sociavault import aweme_item, metrics, urls
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://ensembledata.com/apis"

_HTTP_CODE = re.compile(r"HTTP (\d+)")
_AUTH_CODES = {"491", "492", "493"}


class EnsembleData(Provider):
    spec = ProviderSpec(
        id="ensembledata",
        name="EnsembleData",
        tasks=frozenset({"social"}),
        limits=(Limit("units", "unit", Decimal(50), "day", "calendar", unit_usd=Decimal("0.0022")),),
        key_env=("ENSEMBLEDATA_TOKEN", "ENSEMBLEDATA_API_KEY"),
        overage="blocked",
        quality={"social": 0.8},
        social=frozenset({
            ("tiktok", "profile"), ("tiktok", "posts"), ("tiktok", "post"), ("tiktok", "comments"),
            ("tiktok", "search"), ("x", "profile"), ("x", "post"),
        }),
        signup_url="https://dashboard.ensembledata.com/register",
        key_url="https://dashboard.ensembledata.com",
        docs_url="https://ensembledata.com/apis/docs",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        key = (req.platform, req.operation)
        if key == ("tiktok", "posts"):
            units = 1 + _depth(req)
        else:
            units = {("tiktok", "post"): 2, ("x", "profile"): 2, ("x", "post"): 2}.get(key, 1)
        return [Cost("units", Decimal(units))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        op, target = req.operation, req.target.strip()
        nxt: str | None = None
        if req.platform == "x":
            if op == "profile":
                data = await self._get(ctx, "twitter/user/info", name=_handle(target))
                items = [_x_profile(data)]
            else:
                data = await self._get(ctx, "twitter/post/info", id=_post_id(target))
                items = [_x_tweet(data)]
        elif op == "profile":
            data = await self._get(ctx, "tt/user/info", username=_handle(target))
            items = [_tt_profile(data)]
        elif op == "posts":
            body = await self._get(ctx, "tt/user/posts", full=True, username=_handle(target), depth=_depth(req),
                                   start_cursor=ctx.cursor)
            items = [aweme_item(a) for a in body.get("data") or []]
            nxt = _cursor(body.get("nextCursor"), items)
        elif op == "post":
            data = await self._get(ctx, "tt/post/info", url=_video_url(target))
            first = (data or [None])[0] if isinstance(data, list) else data
            if not first:
                raise ProviderError("not_found", "no such TikTok video", charged=True)
            items = [aweme_item(first)]
        elif op == "comments":
            data = await self._get(ctx, "tt/post/comments", aweme_id=_post_id(target), cursor=ctx.cursor)
            items = [_tt_comment(c) for c in (data or {}).get("comments") or []]
            nxt = _cursor((data or {}).get("nextCursor"), items)
        else:
            data = await self._get(ctx, "tt/keyword/search", name=target, cursor=ctx.cursor)
            items = [aweme_item(e["aweme_info"]) for e in (data or {}).get("data") or [] if e.get("aweme_info")]
            nxt = _cursor((data or {}).get("nextCursor"), items)
        out = SocialData(platform=req.platform, operation=op, items=items[: req.limit], next_cursor=nxt)
        return ProviderReply(out, next_cursor=nxt)

    async def _get(self, ctx: CallContext, path: str, full: bool = False, **params: Any) -> Any:
        try:
            body = await request_json(ctx, "GET", f"{API}/{path}", params={**params, "token": ctx.api_key})
        except ProviderError as exc:
            m = _HTTP_CODE.search(exc.detail)
            code = m.group(1) if m else ""
            if code in _AUTH_CODES:
                raise ProviderError("auth", exc.detail, charged=False) from exc
            if code == "495":
                raise ProviderError("quota_exhausted", "all daily units used", charged=False) from exc
            if code == "463":
                raise ProviderError("not_found", "invalid username or user id", charged=True) from exc
            raise
        if full:
            return body
        data = body.get("data") if isinstance(body, dict) else None
        if data is None:
            raise ProviderError("not_found", "provider returned null", charged=True)
        return data

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        today = datetime.now(UTC).date().isoformat()
        body = await request_json(ctx, "GET", f"{API}/customer/get-used-units",
                                  params={"date": today, "token": ctx.api_key})
        used = sum(Decimal(str(v)) for v in (body.get("data") or {}).values())
        cap = self.spec.limits[0].cap
        return QuotaSnapshot(remaining={"units": max(Decimal(0), cap - used)})


def _depth(req: SocialRequest) -> int:
    return -(-req.limit // 10)


def _cursor(value: Any, items: list[SocialItem]) -> str | None:
    return str(value) if value not in (None, "", 0) and items else None


def _handle(target: str) -> str:
    m = re.search(r"(?:tiktok|twitter|x)\.com/@?([^/?#]+)", target)
    return (m.group(1) if m else target).lstrip("@").strip("/")


def _video_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.tiktok.com/@/video/{target}"


def _post_id(target: str) -> str:
    m = re.search(r"/(?:video|status(?:es)?)/(\d+)", target)
    return m.group(1) if m else target


def _dt(value: Any) -> datetime | None:
    if value in (None, "", 0):
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    try:
        return parsedate_to_datetime(str(value))
    except (TypeError, ValueError):
        return None


def _tt_profile(d: dict[str, Any]) -> SocialItem:
    u, s = d.get("user") or {}, d.get("stats") or {}
    name = u.get("uniqueId")
    return SocialItem(
        kind="profile", id=u.get("id"), url=f"https://www.tiktok.com/@{name}" if name else None, author=name,
        text=u.get("signature"),
        metrics=metrics(followers=s.get("followerCount"), following=s.get("followingCount"),
                        likes=s.get("heartCount"), posts=s.get("videoCount")),
        media=urls(u.get("avatarLarger")),
        extra={k: u[k] for k in ("nickname", "verified", "secUid", "region") if u.get(k) is not None},
    )


def _tt_comment(c: dict[str, Any]) -> SocialItem:
    return SocialItem(
        kind="comment", id=c.get("cid"), author=(c.get("user") or {}).get("unique_id"), text=c.get("text"),
        created_at=_dt(c.get("create_time")),
        metrics=metrics(likes=c.get("digg_count"), replies=c.get("reply_comment_total")),
    )


def _x_profile(d: dict[str, Any]) -> SocialItem:
    legacy = d.get("legacy") or {}
    name = legacy.get("screen_name") or (d.get("core") or {}).get("screen_name")
    return SocialItem(
        kind="profile", id=d.get("rest_id"), url=f"https://x.com/{name}" if name else None, author=name,
        text=legacy.get("description"), created_at=_dt(legacy.get("created_at")),
        metrics=metrics(followers=legacy.get("followers_count"), following=legacy.get("friends_count"),
                        posts=legacy.get("statuses_count")),
        media=urls(legacy.get("profile_image_url_https")),
        extra={"name": legacy["name"]} if legacy.get("name") else {},
    )


def _x_tweet(d: dict[str, Any]) -> SocialItem:
    legacy = d.get("legacy") or {}
    user = ((d.get("core") or {}).get("user_results") or {}).get("result") or {}
    name = (user.get("legacy") or {}).get("screen_name")
    tid = d.get("rest_id")
    views = (d.get("views") or {}).get("count")
    return SocialItem(
        kind="post", id=tid, url=f"https://x.com/{name}/status/{tid}" if name and tid else None, author=name,
        text=legacy.get("full_text"), created_at=_dt(legacy.get("created_at")),
        metrics=metrics(
            likes=legacy.get("favorite_count"), retweets=legacy.get("retweet_count"),
            replies=legacy.get("reply_count"), quotes=legacy.get("quote_count"),
            views=int(views) if isinstance(views, str) and views.isdigit() else views,
        ),
    )
