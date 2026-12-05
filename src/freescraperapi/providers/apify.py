from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from email.utils import parsedate_to_datetime
from typing import Any, ClassVar

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, bearer, one, request_json,
)
from freescraperapi.types import Platform, SocialData, SocialItem, SocialOp, SocialRequest

API = "https://api.apify.com/v2"

Key = tuple[Platform, SocialOp]
Row = dict[str, Any]


@dataclass(frozen=True)
class Actor:
    id: str
    price: Decimal
    count: Callable[[SocialRequest], int]
    build: Callable[[SocialRequest], dict[str, Any]]
    parse: Callable[[SocialRequest, list[Row]], list[SocialItem]]
    overhead: Decimal = Decimal(0)


class ActorProvider(Provider):
    """Runs a Store Actor synchronously and maps its dataset rows; shared with Apify-compatible hosts."""

    base: ClassVar[str] = API
    sync_wait_s: ClassVar[int] = 300
    actors: ClassVar[dict[Key, Actor]]

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SocialRequest)
        return one("usd", self._usd(self.actors[(req.platform, req.operation)], req))

    @staticmethod
    def _usd(actor: Actor, req: SocialRequest) -> Decimal:
        return actor.overhead + actor.price * actor.count(req)

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        actor = self.actors[(req.platform, req.operation)]
        usd = self._usd(actor, req)
        params = {
            "timeout": max(10, min(self.sync_wait_s, int(ctx.timeout_s) - 5)),
            "maxItems": actor.count(req),
            "maxTotalChargeUsd": str(max(Decimal("0.05"), usd * 2)),
        }
        url = f"{self.base}/actors/{actor.id}/run-sync-get-dataset-items"
        try:
            body = await request_json(ctx, "POST", url, headers=bearer(ctx), params=params, json=actor.build(req))
        except ProviderError as exc:
            if exc.detail == "HTTP 408":
                raise ProviderError("uncertain", "actor run exceeded the synchronous wait", charged=None) from exc
            raise
        rows = [r for r in body if isinstance(r, dict)] if isinstance(body, list) else []
        good = [r for r in rows if not (r.get("error") or r.get("noResults"))]
        if rows and not good:
            raise ProviderError("not_found", str(rows[0].get("errorDescription") or rows[0].get("error"))[:200], charged=False)
        items = actor.parse(req, good)
        if not items and req.operation in ("profile", "post", "transcript"):
            raise ProviderError("not_found", "actor returned no rows", charged=False)
        return ProviderReply(SocialData(platform=req.platform, operation=req.operation, items=items[: req.limit]))


def _dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    text = str(value)
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            return parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None


def metrics(**kw: Any) -> dict[str, float]:
    return {k: float(v) for k, v in kw.items() if isinstance(v, int | float) and not isinstance(v, bool) and v >= 0}


def urls(*vals: Any) -> list[str]:
    return [v for v in vals if isinstance(v, str) and v]


def handle(target: str) -> str:
    m = re.search(r"(?:instagram|tiktok|twitter|x)\.com/@?([^/?#]+)", target)
    return (m.group(1) if m else target).lstrip("@").strip("/")


def ig_url(target: str, kind: str) -> str:
    if target.startswith("http"):
        return target
    return f"https://www.instagram.com/{handle(target)}/" if kind == "profile" else f"https://www.instagram.com/p/{target}/"


def tt_video_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.tiktok.com/@/video/{target}"


def yt_video_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.youtube.com/watch?v={target}"


def yt_channel_url(target: str) -> str:
    if target.startswith("http"):
        return target
    return f"https://www.youtube.com/@{target.lstrip('@')}/videos"


def tweet_url(target: str) -> str:
    return target if target.startswith("http") else f"https://x.com/i/status/{target}"


def ig_profile(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="profile", id=r.get("id"), url=r.get("url") or f"https://www.instagram.com/{r.get('username')}/",
        author=r.get("username"), text=r.get("biography"),
        metrics=metrics(followers=r.get("followersCount"), following=r.get("followsCount"), posts=r.get("postsCount")),
        media=urls(r.get("profilePicUrlHD") or r.get("profilePicUrl")),
        extra={k: r[k] for k in ("fullName", "verified", "private", "externalUrl", "businessCategoryName") if r.get(k) is not None},
    ) for r in rows[:1]]


def ig_posts(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="post", id=r.get("id"), url=r.get("url"), author=r.get("ownerUsername"), text=r.get("caption"),
        created_at=_dt(r.get("timestamp")),
        metrics=metrics(
            likes=r.get("likesCount"), comments=r.get("commentsCount"),
            views=r.get("videoViewCount") or r.get("videoPlayCount"),
        ),
        media=urls(r.get("displayUrl"), r.get("videoUrl")),
        extra={k: r[k] for k in ("shortCode", "type", "productType") if r.get(k)},
    ) for r in rows]


def ig_comments(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="comment", id=r.get("id"), author=r.get("ownerUsername"), text=r.get("text"),
        created_at=_dt(r.get("timestamp")),
        metrics=metrics(likes=r.get("likesCount"), replies=r.get("repliesCount")),
    ) for r in rows]


def tt_profile(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    a = next((r["authorMeta"] for r in rows if r.get("authorMeta")), None)
    if not a:
        return []
    return [SocialItem(
        kind="profile", id=a.get("id"), url=a.get("profileUrl"), author=a.get("name"), text=a.get("signature"),
        metrics=metrics(followers=a.get("fans"), following=a.get("following"), likes=a.get("heart"), posts=a.get("video")),
        media=urls(a.get("originalAvatarUrl") or a.get("avatar")),
        extra={k: a[k] for k in ("nickName", "verified", "privateAccount") if a.get(k) is not None},
    )]


def tt_posts(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="post", id=r.get("id"), url=r.get("webVideoUrl"), author=(r.get("authorMeta") or {}).get("name"),
        text=r.get("text"), created_at=_dt(r.get("createTimeISO") or r.get("createTime")),
        metrics=metrics(
            likes=r.get("diggCount"), comments=r.get("commentCount"), views=r.get("playCount"),
            shares=r.get("shareCount"), saves=r.get("collectCount"),
        ),
        media=urls((r.get("videoMeta") or {}).get("coverUrl")),
        extra={k: r["videoMeta"][k] for k in ("duration",) if (r.get("videoMeta") or {}).get(k) is not None},
    ) for r in rows]


def tt_comments(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="comment", id=r.get("cid"), url=r.get("videoWebUrl"), author=r.get("uniqueId"), text=r.get("text"),
        created_at=_dt(r.get("createTimeISO")),
        metrics=metrics(likes=r.get("diggCount"), replies=r.get("replyCommentTotal")),
    ) for r in rows]


def yt_videos(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="post", id=r.get("id"), url=r.get("url"), author=r.get("channelUsername") or r.get("channelName"),
        text=r.get("title"), created_at=_dt(r.get("date")),
        metrics=metrics(
            views=r.get("viewCount"), likes=r.get("likes"), comments=r.get("commentsCount"),
            subscribers=r.get("numberOfSubscribers"),
        ),
        media=urls(r.get("thumbnailUrl")),
        extra={k: r[k] for k in ("duration", "channelUrl", "channelId", "type") if r.get(k)},
    ) for r in rows]


def x_author(r: Row) -> Row:
    return r.get("author") or {}


def x_profile(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    a = next((x_author(r) for r in rows if x_author(r)), None)
    if not a:
        return []
    return [SocialItem(
        kind="profile", id=a.get("id"), url=a.get("url") or a.get("twitterUrl"), author=a.get("userName"),
        text=a.get("description"), created_at=_dt(a.get("createdAt")),
        metrics=metrics(followers=a.get("followers"), following=a.get("following"), posts=a.get("statusesCount")),
        media=urls(a.get("profilePicture")),
        extra={k: a[k] for k in ("name", "isBlueVerified", "location") if a.get(k) is not None},
    )]


def x_posts(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    return [SocialItem(
        kind="post", id=r.get("id"), url=r.get("url"), author=x_author(r).get("userName"),
        text=r.get("fullText") or r.get("text"), created_at=_dt(r.get("createdAt")),
        metrics=metrics(
            likes=r.get("likeCount"), retweets=r.get("retweetCount"), replies=r.get("replyCount"),
            quotes=r.get("quoteCount"), views=r.get("viewCount"), bookmarks=r.get("bookmarkCount"),
        ),
        media=urls(*(m.get("mediaUrl") for m in r.get("media") or [] if isinstance(m, dict))),
        extra={k: r[k] for k in ("lang",) if r.get(k)},
    ) for r in rows if r.get("type", "tweet") == "tweet"]


def yt_transcript(_: SocialRequest, rows: list[Row]) -> list[SocialItem]:
    segs = [s for r in rows for s in r.get("data") or []]
    return [SocialItem(
        kind="transcript_segment", text=s.get("text"),
        extra={"start": float(s.get("start") or 0), "duration": float(s.get("dur") or 0)},
    ) for s in segs]


def _per_page(req: SocialRequest) -> int:
    return req.limit


def _one(_: SocialRequest) -> int:
    return 1


def _x_min(req: SocialRequest) -> int:
    return max(50, req.limit)


_IG = Decimal("0.0027")
_TT = Decimal("0.0037")
_YT = Decimal("0.004")
_X = Decimal("0.0004")
_RUN = Decimal("0.005")

APIFY_ACTORS: dict[Key, Actor] = {
    ("instagram", "profile"): Actor(
        "apify~instagram-scraper", _IG, _one,
        lambda r: {"directUrls": [ig_url(r.target, "profile")], "resultsType": "details", "resultsLimit": 1},
        ig_profile, _RUN),
    ("instagram", "posts"): Actor(
        "apify~instagram-scraper", _IG, _per_page,
        lambda r: {"directUrls": [ig_url(r.target, "profile")], "resultsType": "posts", "resultsLimit": r.limit},
        ig_posts, _RUN),
    ("instagram", "post"): Actor(
        "apify~instagram-scraper", _IG, _one,
        lambda r: {"directUrls": [ig_url(r.target, "post")], "resultsType": "posts", "resultsLimit": 1},
        ig_posts, _RUN),
    ("instagram", "comments"): Actor(
        "apify~instagram-scraper", _IG, _per_page,
        lambda r: {"directUrls": [ig_url(r.target, "post")], "resultsType": "comments", "resultsLimit": r.limit},
        ig_comments, _RUN),
    ("tiktok", "profile"): Actor(
        "clockworks~tiktok-scraper", _TT, _one,
        lambda r: {"profiles": [handle(r.target)], "resultsPerPage": 1, "profileScrapeSections": ["videos"]},
        tt_profile, _RUN),
    ("tiktok", "posts"): Actor(
        "clockworks~tiktok-scraper", _TT, _per_page,
        lambda r: {"profiles": [handle(r.target)], "resultsPerPage": r.limit, "profileScrapeSections": ["videos"]},
        tt_posts, _RUN),
    ("tiktok", "post"): Actor(
        "clockworks~tiktok-scraper", _TT, _one,
        lambda r: {"postURLs": [tt_video_url(r.target)], "resultsPerPage": 1},
        tt_posts, _RUN),
    ("tiktok", "search"): Actor(
        "clockworks~tiktok-scraper", _TT, _per_page,
        lambda r: {"searchQueries": [r.target], "resultsPerPage": r.limit},
        tt_posts, _RUN),
    ("tiktok", "comments"): Actor(
        "clockworks~tiktok-comments-scraper", _TT, _per_page,
        lambda r: {"postURLs": [tt_video_url(r.target)], "commentsPerPost": r.limit},
        tt_comments, _RUN),
    ("youtube", "posts"): Actor(
        "streamers~youtube-scraper", _YT, _per_page,
        lambda r: {"startUrls": [{"url": yt_channel_url(r.target)}], "maxResults": r.limit,
                   "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("youtube", "post"): Actor(
        "streamers~youtube-scraper", _YT, _one,
        lambda r: {"startUrls": [{"url": yt_video_url(r.target)}], "maxResults": 1,
                   "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("youtube", "search"): Actor(
        "streamers~youtube-scraper", _YT, _per_page,
        lambda r: {"searchQueries": [r.target], "maxResults": r.limit, "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("youtube", "transcript"): Actor(
        "pintostudio~youtube-transcript-scraper", Decimal("0.01"), _one,
        lambda r: {"videoUrl": yt_video_url(r.target)},
        yt_transcript),
    ("x", "profile"): Actor(
        "apidojo~tweet-scraper", _X, _x_min,
        lambda r: {"twitterHandles": [handle(r.target)], "maxItems": 50, "sort": "Latest"},
        x_profile),
    ("x", "posts"): Actor(
        "apidojo~tweet-scraper", _X, _x_min,
        lambda r: {"twitterHandles": [handle(r.target)], "maxItems": _x_min(r), "sort": "Latest"},
        x_posts),
    ("x", "search"): Actor(
        "apidojo~tweet-scraper", _X, _x_min,
        lambda r: {"searchTerms": [r.target], "maxItems": _x_min(r), "sort": "Latest"},
        x_posts),
}


class Apify(ActorProvider):
    spec = ProviderSpec(
        id="apify",
        name="Apify",
        tasks=frozenset({"social"}),
        limits=(Limit("usd", "usd", Decimal(5), "month", "anniversary", unit_usd=Decimal(1)),),
        key_env=("APIFY_TOKEN", "APIFY_API_TOKEN"),
        quality={"social": 0.85},
        social=frozenset(APIFY_ACTORS),
        signup_url="https://console.apify.com/sign-up",
        key_url="https://console.apify.com/settings/integrations",
        docs_url="https://docs.apify.com/api/v2",
    )
    actors = APIFY_ACTORS

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/users/me/limits", headers=bearer(ctx))
        data = body.get("data") or {}
        cap = (data.get("limits") or {}).get("maxMonthlyUsageUsd")
        used = (data.get("current") or {}).get("monthlyUsageUsd", 0)
        start = (data.get("monthlyUsageCycle") or {}).get("startAt")
        return QuotaSnapshot(
            remaining={"usd": max(Decimal(0), Decimal(str(cap if cap is not None else 5)) - Decimal(str(used)))},
            period_start=_dt(start),
        )
