from decimal import Decimal

import pytest

from freescraperapi.providers.apify import Apify
from freescraperapi.providers.base import ProviderError
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


async def test_instagram_posts_request_and_mapping() -> None:
    h = respond(201, [{
        "id": "1", "shortCode": "AbC", "url": "https://www.instagram.com/p/AbC/", "ownerUsername": "nasa",
        "caption": "hi", "timestamp": "2026-10-11T15:17:28.000Z", "likesCount": 5, "commentsCount": 2,
        "videoViewCount": 100, "displayUrl": "https://cdn/x.jpg", "type": "Video",
    }])
    r = req("instagram", "posts", "@nasa", limit=5)
    reply = await Apify().call(r, ctx_for(h))
    call = h.calls[0]
    assert call.method == "POST"
    assert call.url.path == "/v2/actors/apify~instagram-scraper/run-sync-get-dataset-items"
    assert call.headers["authorization"] == "Bearer test-key"
    assert call.url.params["maxItems"] == "5"
    assert body_of(call) == {"directUrls": ["https://www.instagram.com/nasa/"], "resultsType": "posts", "resultsLimit": 5}
    item = reply.data.items[0]
    assert item.kind == "post" and item.author == "nasa" and item.metrics == {"likes": 5, "comments": 2, "views": 100}
    assert item.media == ["https://cdn/x.jpg"] and item.created_at.year == 2026
    assert Apify().estimate(r)[0].amount == Decimal("0.005") + Decimal("0.0027") * 5


async def test_tiktok_profile_comes_from_author_meta() -> None:
    h = respond(201, [{"id": "9", "authorMeta": {
        "id": "7", "name": "stoolpresidente", "profileUrl": "https://www.tiktok.com/@stoolpresidente",
        "signature": "El Presidente", "fans": 1000, "following": 3, "heart": 5000, "video": 42, "verified": True}}])
    reply = await Apify().call(req("tiktok", "profile", "stoolpresidente"), ctx_for(h))
    assert h.calls[0].url.path.endswith("clockworks~tiktok-scraper/run-sync-get-dataset-items")
    assert body_of(h.calls[0])["profiles"] == ["stoolpresidente"]
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 1000 and item.text == "El Presidente"


async def test_tiktok_comments_use_comments_actor() -> None:
    h = respond(201, [{"cid": "c1", "text": "nice", "createTimeISO": "2026-01-01T00:00:00.000Z", "diggCount": 3,
                       "uniqueId": "bob", "videoWebUrl": "https://www.tiktok.com/@a/video/1"}])
    reply = await Apify().call(req("tiktok", "comments", "https://www.tiktok.com/@a/video/1", limit=10), ctx_for(h))
    assert "tiktok-comments-scraper" in h.calls[0].url.path
    assert body_of(h.calls[0]) == {"postURLs": ["https://www.tiktok.com/@a/video/1"], "commentsPerPost": 10}
    assert reply.data.items[0].kind == "comment" and reply.data.items[0].author == "bob"


async def test_youtube_search_and_transcript() -> None:
    h = respond(201, [{"id": "v1", "title": "T", "url": "https://www.youtube.com/watch?v=v1", "viewCount": 9,
                       "date": "2026-03-05T07:01:30-08:00", "channelName": "C", "likes": 2}])
    reply = await Apify().call(req("youtube", "search", "web scraping", limit=3), ctx_for(h))
    assert body_of(h.calls[0])["searchQueries"] == ["web scraping"] and body_of(h.calls[0])["maxResults"] == 3
    assert reply.data.items[0].text == "T" and reply.data.items[0].metrics["views"] == 9
    h2 = respond(201, [{"data": [{"start": "0.16", "dur": "3.2", "text": "hello"}, {"start": "3.5", "dur": "1", "text": "bye"}]}])
    reply = await Apify().call(req("youtube", "transcript", "abc123"), ctx_for(h2))
    assert body_of(h2.calls[0]) == {"videoUrl": "https://www.youtube.com/watch?v=abc123"}
    seg = reply.data.items[1]
    assert seg.kind == "transcript_segment" and seg.extra == {"start": 3.5, "duration": 1.0}


async def test_x_posts_enforce_actor_minimum() -> None:
    h = respond(201, [{"type": "tweet", "id": "5", "url": "https://x.com/NASA/status/5", "text": "t",
                       "createdAt": "Mon Oct 12 00:06:08 +0000 2026", "likeCount": 4, "viewCount": 80,
                       "author": {"userName": "NASA"}}])
    r = req("x", "posts", "NASA", limit=10)
    reply = await Apify().call(r, ctx_for(h))
    assert body_of(h.calls[0])["twitterHandles"] == ["NASA"] and body_of(h.calls[0])["maxItems"] == 50
    assert Apify().estimate(r)[0].amount == Decimal("0.02")
    assert reply.data.items[0].created_at.year == 2026 and reply.data.items[0].author == "NASA"


async def test_empty_profile_is_not_found_and_error_rows_too() -> None:
    with pytest.raises(ProviderError) as e:
        await Apify().call(req("instagram", "profile", "ghost"), ctx_for(respond(201, [])))
    assert e.value.kind == "not_found"
    rows = [{"error": "no_items", "errorDescription": "Empty or private data"}]
    with pytest.raises(ProviderError) as e:
        await Apify().call(req("instagram", "posts", "ghost"), ctx_for(respond(201, rows)))
    assert e.value.kind == "not_found"


async def test_run_timeout_is_uncertain_and_payment_required_is_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await Apify().call(req("tiktok", "search", "q"), ctx_for(respond(408, {"error": {"type": "run-timeout-exceeded"}})))
    assert e.value.kind == "uncertain"
    with pytest.raises(ProviderError) as e:
        await Apify().call(req("tiktok", "search", "q"), ctx_for(respond(402, {"error": {"message": "Monthly usage hard limit exceeded"}})))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    h = respond(200, {"data": {"limits": {"maxMonthlyUsageUsd": 5}, "current": {"monthlyUsageUsd": 1.25},
                               "monthlyUsageCycle": {"startAt": "2026-12-02T00:00:00.000Z"}}})
    snap = await Apify().fetch_quota(ctx_for(h))
    assert h.calls[0].url.path == "/v2/users/me/limits"
    assert snap.remaining["usd"] == Decimal("3.75") and snap.period_start.day == 2
