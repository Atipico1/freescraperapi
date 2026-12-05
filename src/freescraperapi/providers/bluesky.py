from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request, one,
    request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://public.api.bsky.app/xrpc"
_POST_URL = re.compile(r"bsky\.app/profile/([^/]+)/post/([^/?#]+)")


class Bluesky(Provider):
    spec = ProviderSpec(
        id="bluesky",
        name="Bluesky public AppView",
        tasks=frozenset({"social"}),
        limits=(Limit("rpm", "request", Decimal(300), "minute"),),
        needs_key=False,
        quality={"social": 0.85},
        social=frozenset({
            ("bluesky", "profile"), ("bluesky", "posts"), ("bluesky", "post"), ("bluesky", "comments"),
        }),
        docs_url="https://docs.bsky.app/docs/advanced-guides/rate-limits",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("rpm")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        if req.operation == "profile":
            body = await request_json(ctx, "GET", f"{API}/app.bsky.actor.getProfile", params={"actor": _actor(req.target)})
            return _reply(req, [_profile(body)])
        if req.operation == "posts":
            body = await request_json(ctx, "GET", f"{API}/app.bsky.feed.getAuthorFeed", params={
                "actor": _actor(req.target), "limit": min(req.limit, 100), "cursor": ctx.cursor,
                "filter": "posts_no_replies",
            })
            items = [_post(e["post"]) for e in body.get("feed", []) if e.get("post")]
            return _reply(req, items, body.get("cursor"))
        thread = (await request_json(ctx, "GET", f"{API}/app.bsky.feed.getPostThread", params={
            "uri": _post_uri(req.target), "depth": 1 if req.operation == "comments" else 0, "parentHeight": 0,
        })).get("thread") or {}
        if thread.get("notFound") or "post" not in thread:
            raise ProviderError("not_found", "post not found", charged=False)
        if req.operation == "post":
            return _reply(req, [_post(thread["post"])])
        replies = [_comment(r["post"]) for r in thread.get("replies", []) if r.get("post")]
        return _reply(req, replies[: req.limit])


def _actor(target: str) -> str:
    t = target.strip()
    m = re.search(r"bsky\.app/profile/([^/?#]+)", t)
    return (m.group(1) if m else t).lstrip("@")


def _post_uri(target: str) -> str:
    if target.startswith("at://"):
        return target
    m = _POST_URL.search(target)
    if not m:
        raise ProviderError("invalid", "expected an at:// URI or a bsky.app post URL", charged=False)
    return f"at://{m.group(1)}/app.bsky.feed.post/{m.group(2)}"


def _web_url(post: dict[str, Any]) -> str | None:
    handle = (post.get("author") or {}).get("handle")
    rkey = (post.get("uri") or "").rsplit("/", 1)[-1]
    return f"https://bsky.app/profile/{handle}/post/{rkey}" if handle and rkey else None


def _dt(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None
    except ValueError:
        return None


def _media(embed: dict[str, Any] | None) -> list[str]:
    if not embed:
        return []
    urls = [i.get("fullsize") for i in embed.get("images") or []]
    media = embed.get("media") or {}
    urls += [i.get("fullsize") for i in media.get("images") or []]
    urls.append(embed.get("thumbnail"))
    return [u for u in urls if u]


def _post(p: dict[str, Any]) -> SocialItem:
    record = p.get("record") or {}
    return SocialItem(
        kind="post", id=p.get("uri"), url=_web_url(p), author=(p.get("author") or {}).get("handle"),
        text=record.get("text"), created_at=_dt(record.get("createdAt")),
        metrics={"likes": p.get("likeCount", 0), "comments": p.get("replyCount", 0),
                 "shares": p.get("repostCount", 0), "quotes": p.get("quoteCount", 0)},
        media=_media(p.get("embed")), extra={"cid": p.get("cid"), "langs": record.get("langs")},
    )


def _comment(p: dict[str, Any]) -> SocialItem:
    item = _post(p)
    item.kind = "comment"
    return item


def _profile(p: dict[str, Any]) -> SocialItem:
    return SocialItem(
        kind="profile", id=p.get("did"), url=f"https://bsky.app/profile/{p.get('handle')}", author=p.get("handle"),
        text=p.get("description"), created_at=_dt(p.get("createdAt")),
        metrics={"followers": p.get("followersCount", 0), "following": p.get("followsCount", 0),
                 "posts": p.get("postsCount", 0)},
        media=[u for u in (p.get("avatar"), p.get("banner")) if u],
        extra={"display_name": p.get("displayName")},
    )


def _reply(req: SocialRequest, items: list[SocialItem], cursor: str | None = None) -> ProviderReply:
    return ProviderReply(SocialData(platform=req.platform, operation=req.operation, items=items), next_cursor=cursor)
