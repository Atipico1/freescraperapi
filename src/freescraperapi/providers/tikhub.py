from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, bearer, request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://api.tikhub.io/api/v1"

# Per-request prices differ by endpoint (from $0.001); these are worst-case guesses for the free-credit budget.
PRICE = {"tiktok": Decimal("0.002"), "instagram": Decimal("0.004"), "x": Decimal("0.002")}

SUPPORTED = frozenset({
    ("tiktok", "profile"), ("tiktok", "posts"), ("tiktok", "post"), ("tiktok", "comments"), ("tiktok", "search"),
    ("instagram", "profile"), ("instagram", "posts"),
    ("x", "profile"), ("x", "posts"), ("x", "search"),
})


class TikHub(Provider):
    spec = ProviderSpec(
        id="tikhub",
        name="TikHub",
        tasks=frozenset({"social"}),
        limits=(
            Limit("usd", "usd", Decimal("0.05"), "once", spend="signup_credit", unit_usd=Decimal(1)),
            Limit("rpm", "request", Decimal(600), "minute"),
        ),
        key_env=("TIKHUB_API_KEY",),
        overage="blocked",
        quality={"social": 0.8},
        social=SUPPORTED,
        signup_url="https://user.tikhub.io/register",
        key_url="https://user.tikhub.io/users/api_keys",
        docs_url="https://docs.tikhub.io",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        calls = 2 if (req.platform, req.operation) == ("tiktok", "posts") and not req.cursor else 1
        return [Cost("usd", PRICE[req.platform] * calls), Cost("rpm", Decimal(calls))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        handler = {"tiktok": self._tiktok, "instagram": self._instagram, "x": self._x}[req.platform]
        items, cursor = await handler(req, ctx)
        data = SocialData(platform=req.platform, operation=req.operation, items=items[: req.limit], next_cursor=cursor)
        return ProviderReply(data, next_cursor=cursor)

    async def _get(self, ctx: CallContext, path: str, **params: Any) -> dict[str, Any]:
        body = await request_json(ctx, "GET", f"{API}/{path}", headers=bearer(ctx), params=params)
        code = body.get("code", 200) if isinstance(body, dict) else 200
        if code != 200:
            msg = str(body.get("message") or body.get("detail") or code)[:200]
            kind = {402: "quota_exhausted", 429: "rate_limited", 404: "not_found", 400: "invalid", 422: "invalid",
                    401: "auth", 403: "auth"}.get(code, "transient")
            raise ProviderError(kind, msg, charged=False)  # type: ignore[arg-type]
        return body.get("data") or {}

    async def _tiktok(self, req: SocialRequest, ctx: CallContext) -> tuple[list[SocialItem], str | None]:
        op, target = req.operation, req.target.strip()
        if op == "profile":
            data = await self._get(ctx, "tiktok/web/fetch_user_profile", uniqueId=_handle(target))
            info = data.get("userInfo") or {}
            if not info.get("user"):
                raise ProviderError("not_found", "no such TikTok user", charged=False)
            return [_tt_profile(info)], None
        if op == "posts":
            sec, _, cur = (ctx.cursor or "").partition("|")
            if not sec:
                if target.startswith("MS4w"):
                    sec = target
                else:
                    prof = await self._get(ctx, "tiktok/web/fetch_user_profile", uniqueId=_handle(target))
                    sec = ((prof.get("userInfo") or {}).get("user") or {}).get("secUid") or ""
                    if not sec:
                        raise ProviderError("not_found", "no such TikTok user", charged=False)
            data = await self._get(ctx, "tiktok/web/fetch_user_post", secUid=sec, cursor=cur or 0, count=15)
            nxt = f"{sec}|{data['cursor']}" if data.get("hasMore") and data.get("cursor") is not None else None
            return [_tt_post(p) for p in data.get("itemList") or []], nxt
        if op == "post":
            data = await self._get(ctx, "tiktok/web/fetch_post_detail", itemId=_video_id(target))
            struct = (data.get("itemInfo") or {}).get("itemStruct")
            if not struct:
                raise ProviderError("not_found", "no such TikTok video", charged=False)
            return [_tt_post(struct)], None
        if op == "comments":
            data = await self._get(ctx, "tiktok/web/fetch_post_comment", aweme_id=_video_id(target),
                                   cursor=ctx.cursor or 0, count=20)
            nxt = str(data["cursor"]) if data.get("has_more") and data.get("cursor") is not None else None
            return [_tt_comment(c) for c in data.get("comments") or []], nxt
        offset, _, search_id = (ctx.cursor or "").partition("|")
        data = await self._get(ctx, "tiktok/web/fetch_search_video", keyword=target, offset=offset or 0,
                               count=min(req.limit, 20), search_id=search_id or None)
        logid = (data.get("extra") or {}).get("logid") or (data.get("log_pb") or {}).get("impr_id") or search_id
        nxt = f"{data['cursor']}|{logid}" if data.get("has_more") and data.get("cursor") is not None else None
        return [_tt_post(e.get("aweme_info") or e) for e in data.get("search_item_list") or []], nxt

    async def _instagram(self, req: SocialRequest, ctx: CallContext) -> tuple[list[SocialItem], str | None]:
        name = _handle(req.target)
        if req.operation == "profile":
            data = await self._get(ctx, "instagram/v2/fetch_user_info", username=name)
            user = data.get("data") or {}
            if not user.get("username"):
                raise ProviderError("not_found", "no such Instagram user", charged=False)
            return [_ig_profile(user)], None
        data = await self._get(ctx, "instagram/v2/fetch_user_posts", username=name, pagination_token=ctx.cursor)
        return [_ig_post(p, name) for p in data.get("items") or []], data.get("pagination_token") or None

    async def _x(self, req: SocialRequest, ctx: CallContext) -> tuple[list[SocialItem], str | None]:
        op = req.operation
        if op == "profile":
            data = await self._get(ctx, "twitter/web/fetch_user_profile", screen_name=_handle(req.target))
            user = data.get("user") or data.get("user_result") or data
            if not (user.get("screen_name") or (user.get("legacy") or {}).get("screen_name")):
                raise ProviderError("not_found", "no such X user", charged=False)
            return [_x_profile(user)], None
        if op == "posts":
            data = await self._get(ctx, "twitter/web/fetch_user_post_tweet", screen_name=_handle(req.target),
                                   cursor=ctx.cursor)
        else:
            data = await self._get(ctx, "twitter/web/fetch_search_timeline", keyword=req.target,
                                   search_type="Latest", cursor=ctx.cursor)
        return [_x_tweet(t) for t in data.get("timeline") or []], data.get("next_cursor") or None

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/tikhub/user/get_user_info", headers=bearer(ctx))
        user = (body.get("data") or {}).get("user_data") or {}
        return QuotaSnapshot(remaining={"usd": Decimal(str(user.get("free_credit", 0)))})


def _handle(target: str) -> str:
    m = re.search(r"(?:tiktok|instagram|twitter|x)\.com/@?([^/?#]+)", target)
    return (m.group(1) if m else target).lstrip("@").strip("/")


def _video_id(target: str) -> str:
    m = re.search(r"/video/(\d+)", target)
    return m.group(1) if m else target


def _dt(value: Any) -> datetime | None:
    if value in (None, "", 0):
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        try:
            return parsedate_to_datetime(str(value))
        except (TypeError, ValueError):
            return None


def _metrics(**kw: Any) -> dict[str, float]:
    out: dict[str, float] = {}
    for k, v in kw.items():
        if isinstance(v, str) and v.isdigit():
            v = int(v)
        if isinstance(v, int | float) and not isinstance(v, bool):
            out[k] = float(v)
    return out


def _urls(*vals: Any) -> list[str]:
    return [v for v in vals if isinstance(v, str) and v]


def _tt_profile(info: dict[str, Any]) -> SocialItem:
    u, s = info.get("user") or {}, info.get("stats") or {}
    name = u.get("uniqueId")
    return SocialItem(
        kind="profile", id=u.get("id"), url=f"https://www.tiktok.com/@{name}" if name else None, author=name,
        text=u.get("signature"), created_at=_dt(u.get("createTime")),
        metrics=_metrics(followers=s.get("followerCount"), following=s.get("followingCount"),
                         likes=s.get("heartCount"), posts=s.get("videoCount")),
        media=_urls(u.get("avatarLarger")),
        extra={k: u[k] for k in ("nickname", "verified", "secUid", "privateAccount") if u.get(k) is not None},
    )


def _tt_post(p: dict[str, Any]) -> SocialItem:
    author = p.get("author")
    author = author if isinstance(author, dict) else {"uniqueId": author}
    name = author.get("uniqueId") or author.get("unique_id")
    pid = p.get("id") or p.get("aweme_id")
    s = p.get("stats") or p.get("statistics") or {}
    video = p.get("video") or {}
    cover = video.get("cover")
    if isinstance(cover, dict):
        cover = (cover.get("url_list") or [None])[0]
    return SocialItem(
        kind="post", id=str(pid) if pid else None,
        url=f"https://www.tiktok.com/@{name}/video/{pid}" if name and pid else None, author=name,
        text=p.get("desc"), created_at=_dt(p.get("createTime") or p.get("create_time")),
        metrics=_metrics(
            likes=s.get("diggCount", s.get("digg_count")), comments=s.get("commentCount", s.get("comment_count")),
            views=s.get("playCount", s.get("play_count")), shares=s.get("shareCount", s.get("share_count")),
            saves=s.get("collectCount", s.get("collect_count")),
        ),
        media=_urls(cover),
    )


def _tt_comment(c: dict[str, Any]) -> SocialItem:
    return SocialItem(
        kind="comment", id=c.get("cid"), author=(c.get("user") or {}).get("unique_id"), text=c.get("text"),
        created_at=_dt(c.get("create_time")),
        metrics=_metrics(likes=c.get("digg_count"), replies=c.get("reply_comment_total")),
    )


def _ig_profile(u: dict[str, Any]) -> SocialItem:
    name = u.get("username")
    return SocialItem(
        kind="profile", id=str(u.get("pk") or u.get("id") or "") or None,
        url=f"https://www.instagram.com/{name}/" if name else None, author=name, text=u.get("biography"),
        metrics=_metrics(followers=u.get("follower_count"), following=u.get("following_count"),
                         posts=u.get("media_count")),
        media=_urls(u.get("profile_pic_url_hd") or u.get("profile_pic_url")),
        extra={k: u[k] for k in ("full_name", "is_verified", "is_private", "external_url") if u.get(k) is not None},
    )


def _ig_post(p: dict[str, Any], fallback_author: str) -> SocialItem:
    code = p.get("code")
    cands = (p.get("image_versions2") or {}).get("candidates") or []
    caption = p.get("caption")
    return SocialItem(
        kind="post", id=str(p.get("pk") or p.get("id") or "") or None,
        url=f"https://www.instagram.com/p/{code}/" if code else None,
        author=(p.get("user") or {}).get("username") or fallback_author,
        text=caption.get("text") if isinstance(caption, dict) else caption,
        created_at=_dt(p.get("taken_at")),
        metrics=_metrics(likes=p.get("like_count"), comments=p.get("comment_count"),
                         views=p.get("play_count") or p.get("view_count")),
        media=_urls(*(c.get("url") for c in cands[:1])),
        extra={"code": code} if code else {},
    )


def _x_profile(u: dict[str, Any]) -> SocialItem:
    legacy = u.get("legacy") or u
    name = legacy.get("screen_name")
    return SocialItem(
        kind="profile", id=u.get("rest_id") or legacy.get("id_str") or (str(u["id"]) if u.get("id") else None),
        url=f"https://x.com/{name}" if name else None, author=name, text=legacy.get("description"),
        created_at=_dt(legacy.get("created_at")),
        metrics=_metrics(followers=legacy.get("followers_count"), following=legacy.get("friends_count"),
                         posts=legacy.get("statuses_count")),
        media=_urls(legacy.get("profile_image_url_https") or legacy.get("profile_image_url")),
        extra={k: legacy[k] for k in ("name", "location") if legacy.get(k)},
    )


def _x_tweet(t: dict[str, Any]) -> SocialItem:
    tid = t.get("tweet_id") or t.get("id") or t.get("rest_id")
    author = t.get("author") or t.get("user") or {}
    name = author.get("screen_name")
    return SocialItem(
        kind="post", id=str(tid) if tid else None,
        url=f"https://x.com/{name}/status/{tid}" if name and tid else None, author=name,
        text=t.get("text") or t.get("full_text"), created_at=_dt(t.get("created_at")),
        metrics=_metrics(
            likes=t.get("favorite_count"), retweets=t.get("retweets", t.get("retweet_count")),
            replies=t.get("replies", t.get("reply_count")), quotes=t.get("quotes", t.get("quote_count")),
            views=t.get("views"), bookmarks=t.get("bookmarks"),
        ),
        media=_urls(*(m.get("media_url_https") or m.get("url") for m in t.get("media") or [] if isinstance(m, dict))),
    )
