from __future__ import annotations

from decimal import Decimal

from freescraperapi.providers.apify import (
    Actor, ActorProvider, Key, _dt, _one, _per_page, handle, ig_comments, ig_posts, ig_profile, ig_url,
    tt_posts, tt_profile, tt_video_url, tweet_url, x_posts, x_profile, yt_channel_url, yt_videos, yt_video_url,
)
from freescraperapi.providers.base import CallContext, Limit, ProviderSpec, QuotaSnapshot, bearer, request_json
from freescraperapi.types import SocialRequest

API = "https://api.scrape.ly/v2"

_IG = Decimal("0.00229")
_TT = Decimal("0.00035")
_YT = Decimal("0.0034")
_X = Decimal("0.0004")
_RUN = Decimal("0.016")


def _x_count(req: SocialRequest) -> int:
    return req.limit


SCRAPELY_ACTORS: dict[Key, Actor] = {
    ("instagram", "profile"): Actor(
        "echofield~instagram-scraper", _IG, _one,
        lambda r: {"directUrls": [ig_url(r.target, "profile")], "resultsType": "details", "resultsLimit": 1},
        ig_profile, _RUN),
    ("instagram", "posts"): Actor(
        "echofield~instagram-scraper", _IG, _per_page,
        lambda r: {"directUrls": [ig_url(r.target, "profile")], "resultsType": "posts", "resultsLimit": r.limit},
        ig_posts, _RUN),
    ("instagram", "post"): Actor(
        "echofield~instagram-scraper", _IG, _one,
        lambda r: {"directUrls": [ig_url(r.target, "post")], "resultsType": "posts", "resultsLimit": 1},
        ig_posts, _RUN),
    ("instagram", "comments"): Actor(
        "echofield~instagram-scraper", _IG, _per_page,
        lambda r: {"directUrls": [ig_url(r.target, "post")], "resultsType": "comments", "resultsLimit": r.limit},
        ig_comments, _RUN),
    ("tiktok", "profile"): Actor(
        "echofield~tiktok-scraper", _TT, _one,
        lambda r: {"profiles": [handle(r.target)], "resultsPerPage": 1, "profileScrapeSections": ["videos"]},
        tt_profile, _RUN),
    ("tiktok", "posts"): Actor(
        "echofield~tiktok-scraper", _TT, _per_page,
        lambda r: {"profiles": [handle(r.target)], "resultsPerPage": r.limit, "profileScrapeSections": ["videos"]},
        tt_posts, _RUN),
    ("tiktok", "post"): Actor(
        "echofield~tiktok-scraper", _TT, _one,
        lambda r: {"postURLs": [tt_video_url(r.target)], "resultsPerPage": 1},
        tt_posts, _RUN),
    ("tiktok", "search"): Actor(
        "echofield~tiktok-scraper", _TT, _per_page,
        lambda r: {"searchQueries": [r.target], "resultsPerPage": r.limit},
        tt_posts, _RUN),
    ("youtube", "posts"): Actor(
        "echofield~youtube-scraper", _YT, _per_page,
        lambda r: {"startUrls": [{"url": yt_channel_url(r.target)}], "maxResults": r.limit,
                   "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("youtube", "post"): Actor(
        "echofield~youtube-scraper", _YT, _one,
        lambda r: {"startUrls": [{"url": yt_video_url(r.target)}], "maxResults": 1,
                   "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("youtube", "search"): Actor(
        "echofield~youtube-scraper", _YT, _per_page,
        lambda r: {"searchQueries": [r.target], "maxResults": r.limit, "maxResultsShorts": 0, "maxResultStreams": 0},
        yt_videos, _RUN),
    ("x", "profile"): Actor(
        "echofield~tweet-scraper", _X, _one,
        lambda r: {"twitterHandles": [handle(r.target)], "maxItems": 1, "sort": "Latest"},
        x_profile, Decimal("0.002")),
    ("x", "posts"): Actor(
        "echofield~tweet-scraper", _X, _x_count,
        lambda r: {"twitterHandles": [handle(r.target)], "maxItems": r.limit, "sort": "Latest"},
        x_posts, Decimal("0.002")),
    ("x", "post"): Actor(
        "echofield~tweet-scraper", _X, _one,
        lambda r: {"startUrls": [tweet_url(r.target)], "maxItems": 1},
        x_posts, Decimal("0.002")),
    ("x", "search"): Actor(
        "echofield~tweet-scraper", _X, _x_count,
        lambda r: {"searchTerms": [r.target], "maxItems": r.limit, "sort": "Latest"},
        x_posts, Decimal("0.002")),
}


class Scrapely(ActorProvider):
    spec = ProviderSpec(
        id="scrapely",
        name="Scrape.ly",
        tasks=frozenset({"social"}),
        limits=(Limit("usd", "usd", Decimal(5), "month", "anniversary", unit_usd=Decimal(1)),),
        key_env=("SCRAPELY_TOKEN", "SCRAPELY_API_KEY"),
        quality={"social": 0.75},
        social=frozenset(SCRAPELY_ACTORS),
        signup_url="https://scrape.ly/signup",
        key_url="https://scrape.ly/dashboard/settings/api",
        docs_url="https://scrape.ly/docs/api",
        verified=True,
    )
    base = API
    sync_wait_s = 90
    actors = SCRAPELY_ACTORS

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{API}/users/me/plan", headers=bearer(ctx))
        billing = (body.get("data") or {}).get("billing") or {}
        promo = billing.get("promo") or {}
        remaining = promo.get("remaining", billing.get("balance", 0))
        return QuotaSnapshot(remaining={"usd": Decimal(str(remaining))}, period_start=_dt(promo.get("grantedAt")))
