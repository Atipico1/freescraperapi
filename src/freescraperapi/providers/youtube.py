from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request,
    request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://www.googleapis.com/youtube/v3"
_VIDEO_ID = re.compile(r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([\w-]{11})")
_CHANNEL_ID = re.compile(r"(?:^|/channel/)(UC[\w-]{22})(?:$|[/?#])")


class YouTube(Provider):
    spec = ProviderSpec(
        id="youtube",
        name="YouTube Data API v3",
        tasks=frozenset({"social"}),
        limits=(Limit("units", "unit", Decimal(10_000), "day", "pacific"),),
        key_env=("YOUTUBE_API_KEY",),
        quality={"social": 0.95},
        social=frozenset({
            ("youtube", "profile"), ("youtube", "posts"), ("youtube", "post"),
            ("youtube", "comments"), ("youtube", "search"),
        }),
        signup_url="https://console.cloud.google.com/",
        key_url="https://console.cloud.google.com/apis/credentials",
        docs_url="https://developers.google.com/youtube/v3/determine_quota_cost",
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        cost = {"profile": 1, "post": 1, "comments": 1, "search": 101, "posts": 3}[req.operation]
        return [Cost("units", Decimal(cost))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        op = req.operation
        if op == "profile":
            return await self._profile(req, ctx)
        if op == "post":
            return await self._video(req, ctx)
        if op == "comments":
            return await self._comments(req, ctx)
        if op == "search":
            return await self._search(req, ctx)
        return await self._uploads(req, ctx)

    async def _get(self, ctx: CallContext, path: str, **params: Any) -> dict[str, Any]:
        return await request_json(ctx, "GET", f"{API}/{path}", params={**params, "key": ctx.api_key})

    async def _profile(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        body = await self._get(ctx, "channels", part="snippet,statistics,contentDetails", maxResults=1, **_channel_selector(req.target))
        if not body.get("items"):
            raise ProviderError("not_found", "channel not found", charged=True)
        return _reply(req, [_channel(body["items"][0])])

    async def _video(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        body = await self._get(ctx, "videos", part="snippet,statistics,contentDetails", id=_video_id(req.target))
        if not body.get("items"):
            raise ProviderError("not_found", "video not found", charged=True)
        return _reply(req, [_video(body["items"][0])])

    async def _comments(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        body = await self._get(
            ctx, "commentThreads", part="snippet", videoId=_video_id(req.target), order="relevance",
            maxResults=min(req.limit, 100), pageToken=ctx.cursor, textFormat="plainText",
        )
        return _reply(req, [_comment(i) for i in body.get("items", [])], body.get("nextPageToken"))

    async def _search(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        body = await self._get(
            ctx, "search", part="snippet", type="video", q=req.target, maxResults=min(req.limit, 50),
            pageToken=ctx.cursor, relevanceLanguage=req.lang,
        )
        items = [_search_hit(i) for i in body.get("items", []) if (i.get("id") or {}).get("videoId")]
        return _reply(req, items, body.get("nextPageToken"))

    async def _uploads(self, req: SocialRequest, ctx: CallContext) -> ProviderReply:
        playlist, _, page = (ctx.cursor or "").partition("|")
        if not playlist:
            ch = await self._get(ctx, "channels", part="contentDetails", maxResults=1, **_channel_selector(req.target))
            if not ch.get("items"):
                raise ProviderError("not_found", "channel not found", charged=True)
            playlist = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        body = await self._get(
            ctx, "playlistItems", part="contentDetails", playlistId=playlist,
            maxResults=min(req.limit, 50), pageToken=page or None,
        )
        ids = [i["contentDetails"]["videoId"] for i in body.get("items", []) if i.get("contentDetails")]
        items: list[SocialItem] = []
        if ids:
            videos = await self._get(ctx, "videos", part="snippet,statistics,contentDetails", id=",".join(ids))
            items = [_video(v) for v in videos.get("items", [])]
        nxt = body.get("nextPageToken")
        return _reply(req, items, f"{playlist}|{nxt}" if nxt else None)


def _channel_selector(target: str) -> dict[str, str]:
    t = target.strip()
    m = _CHANNEL_ID.search(t)
    if m:
        return {"id": m.group(1)}
    handle = re.search(r"youtube\.com/@([^/?#]+)", t)
    name = handle.group(1) if handle else t.lstrip("@")
    return {"forHandle": f"@{name}"}


def _video_id(target: str) -> str:
    m = _VIDEO_ID.search(target)
    if m:
        return m.group(1)
    if re.fullmatch(r"[\w-]{11}", target.strip()):
        return target.strip()
    raise ProviderError("invalid", "could not find a video id in target", charged=False)


def _dt(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _num(stats: dict[str, Any], key: str) -> float | None:
    return float(stats[key]) if stats.get(key) is not None else None


def _metrics(stats: dict[str, Any], names: dict[str, str]) -> dict[str, float]:
    out = {name: v for key, name in names.items() if (v := _num(stats, key)) is not None}
    return out


def _thumb(snippet: dict[str, Any]) -> list[str]:
    thumbs = snippet.get("thumbnails") or {}
    best = thumbs.get("maxres") or thumbs.get("high") or thumbs.get("default") or {}
    return [best["url"]] if best.get("url") else []


def _channel(c: dict[str, Any]) -> SocialItem:
    s, st = c.get("snippet") or {}, c.get("statistics") or {}
    return SocialItem(
        kind="profile", id=c["id"], url=f"https://www.youtube.com/channel/{c['id']}",
        author=s.get("customUrl"), text=s.get("description"), created_at=_dt(s.get("publishedAt")),
        metrics=_metrics(st, {"subscriberCount": "followers", "videoCount": "posts", "viewCount": "views"}),
        media=_thumb(s),
        extra={"title": s.get("title"), "country": s.get("country"),
               "hidden_subscribers": st.get("hiddenSubscriberCount")},
    )


def _video(v: dict[str, Any]) -> SocialItem:
    s, st = v.get("snippet") or {}, v.get("statistics") or {}
    return SocialItem(
        kind="post", id=v["id"], url=f"https://www.youtube.com/watch?v={v['id']}", author=s.get("channelTitle"),
        text=s.get("title"), created_at=_dt(s.get("publishedAt")),
        metrics=_metrics(st, {"viewCount": "views", "likeCount": "likes", "commentCount": "comments"}),
        media=_thumb(s),
        extra={"description": s.get("description"), "channel_id": s.get("channelId"),
               "duration": (v.get("contentDetails") or {}).get("duration"), "tags": s.get("tags")},
    )


def _search_hit(i: dict[str, Any]) -> SocialItem:
    s, vid = i.get("snippet") or {}, i["id"]["videoId"]
    return SocialItem(
        kind="post", id=vid, url=f"https://www.youtube.com/watch?v={vid}", author=s.get("channelTitle"),
        text=s.get("title"), created_at=_dt(s.get("publishedAt")), media=_thumb(s),
        extra={"description": s.get("description"), "channel_id": s.get("channelId")},
    )


def _comment(thread: dict[str, Any]) -> SocialItem:
    top = (thread.get("snippet") or {}).get("topLevelComment") or {}
    s = top.get("snippet") or {}
    return SocialItem(
        kind="comment", id=top.get("id") or thread.get("id"), author=s.get("authorDisplayName"),
        text=s.get("textDisplay"), created_at=_dt(s.get("publishedAt")),
        metrics={"likes": float(s.get("likeCount", 0)),
                 "replies": float((thread.get("snippet") or {}).get("totalReplyCount", 0))},
        extra={"video_id": s.get("videoId"), "author_channel_url": s.get("authorChannelUrl")},
    )


def _reply(req: SocialRequest, items: list[SocialItem], cursor: str | None = None) -> ProviderReply:
    return ProviderReply(SocialData(platform=req.platform, operation=req.operation, items=items), next_cursor=cursor)
