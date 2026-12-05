from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request, bearer,
    one, request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

API = "https://api.socialdata.tools"
PER_ITEM = Decimal("0.0002")
PAGE_ITEMS = 20


class SocialDataTools(Provider):
    spec = ProviderSpec(
        id="socialdata",
        name="SocialData.tools",
        tasks=frozenset({"social"}),
        limits=(
            Limit("usd", "usd", Decimal("Infinity"), "month", spend="paid", unit_usd=Decimal(1)),
            Limit("rpm", "request", Decimal(120), "minute"),
        ),
        key_env=("SOCIALDATA_API_KEY",),
        overage="blocked",
        quality={"social": 0.85},
        social=frozenset({
            ("x", "profile"), ("x", "posts"), ("x", "post"), ("x", "comments"), ("x", "search"),
        }),
        signup_url="https://socialdata.tools/",
        key_url="https://socialdata.tools/dashboard",
        docs_url="https://docs.socialdata.tools",
    )

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        items = 1 if req.operation in ("profile", "post") else PAGE_ITEMS
        return [Cost("usd", PER_ITEM * items), *one("rpm")]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        op, target = req.operation, req.target.strip()
        headers = {**bearer(ctx), "Accept": "application/json"}
        if op == "profile":
            body = await request_json(ctx, "GET", f"{API}/twitter/user/{target.lstrip('@')}", headers=headers)
            _check(body)
            return _reply(req, [_profile(body)], None)
        if op == "post":
            body = await request_json(ctx, "GET", f"{API}/twitter/tweets/{_tweet_id(target)}", headers=headers)
            _check(body)
            return _reply(req, [_tweet(body)], None)
        if op == "comments":
            url = f"{API}/twitter/tweets/{_tweet_id(target)}/comments"
            params: dict[str, Any] = {"cursor": ctx.cursor}
        else:
            query = f"from:{target.lstrip('@')}" if op == "posts" else target
            url = f"{API}/twitter/search"
            params = {"query": query, "type": "Latest", "cursor": ctx.cursor}
        body = await request_json(ctx, "GET", url, headers=headers, params=params)
        _check(body)
        tweets = [_tweet(t) for t in body.get("tweets") or []][: req.limit]
        return _reply(req, tweets, body.get("next_cursor") or None)


def _check(body: Any) -> None:
    if isinstance(body, dict) and body.get("status") == "error":
        msg = str(body.get("message", ""))
        if "not found" in msg.lower():
            raise ProviderError("not_found", msg[:200], charged=False)
        if "balance" in msg.lower():
            raise ProviderError("quota_exhausted", msg[:200], charged=False)
        raise ProviderError("transient", msg[:200], charged=False)


def _reply(req: SocialRequest, items: list[SocialItem], cursor: str | None) -> ProviderReply:
    data = SocialData(platform=req.platform, operation=req.operation, items=items, next_cursor=cursor)
    return ProviderReply(data, next_cursor=cursor)


def _tweet_id(target: str) -> str:
    m = re.search(r"status(?:es)?/(\d+)", target)
    return m.group(1) if m else target


def _dt(value: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def _metrics(**kw: Any) -> dict[str, float]:
    return {k: float(v) for k, v in kw.items() if isinstance(v, int | float) and not isinstance(v, bool)}


def _profile(u: dict[str, Any]) -> SocialItem:
    name = u.get("screen_name")
    return SocialItem(
        kind="profile",
        id=u.get("id_str") or (str(u["id"]) if u.get("id") is not None else None),
        url=f"https://x.com/{name}" if name else None,
        author=name,
        text=u.get("description"),
        created_at=_dt(u.get("created_at")),
        metrics=_metrics(
            followers=u.get("followers_count"), following=u.get("friends_count"),
            posts=u.get("statuses_count"), listed=u.get("listed_count"),
        ),
        media=[u["profile_image_url_https"]] if u.get("profile_image_url_https") else [],
        extra={k: u[k] for k in ("name", "verified", "protected", "location") if u.get(k) is not None},
    )


def _tweet(t: dict[str, Any]) -> SocialItem:
    user = t.get("user") or {}
    name = user.get("screen_name")
    tid = t.get("id_str")
    media = (t.get("extended_entities") or t.get("entities") or {}).get("media") or []
    return SocialItem(
        kind="post",
        id=tid,
        url=f"https://x.com/{name}/status/{tid}" if name and tid else None,
        author=name,
        text=t.get("full_text") or t.get("text"),
        created_at=_dt(t.get("tweet_created_at")),
        metrics=_metrics(
            likes=t.get("favorite_count"), retweets=t.get("retweet_count"), replies=t.get("reply_count"),
            quotes=t.get("quote_count"), views=t.get("views_count"), bookmarks=t.get("bookmark_count"),
        ),
        media=[m["media_url_https"] for m in media if m.get("media_url_https")],
        extra={k: t[k] for k in ("lang", "in_reply_to_status_id_str") if t.get(k)},
    )
