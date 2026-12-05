from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.scrapely import Scrapely
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


async def test_instagram_comments() -> None:
    h = respond(201, [{"id": "18", "text": "Mobile rn", "timestamp": "2026-10-11T15:17:28.000Z",
                       "ownerUsername": "snacky", "likesCount": 2}])
    reply = await Scrapely().call(req("instagram", "comments", "https://www.instagram.com/p/DPq5/", limit=20), ctx_for(h))
    call = h.calls[0]
    assert call.url.host == "api.scrape.ly"
    assert call.url.path == "/v2/actors/echofield~instagram-scraper/run-sync-get-dataset-items"
    assert call.headers["authorization"] == "Bearer test-key"
    assert body_of(call) == {"directUrls": ["https://www.instagram.com/p/DPq5/"], "resultsType": "comments", "resultsLimit": 20}
    assert reply.data.items[0].kind == "comment" and reply.data.items[0].author == "snacky"


async def test_tiktok_search_maps_video_rows() -> None:
    h = respond(201, [{"id": "7", "text": "pasta", "webVideoUrl": "https://www.tiktok.com/@c/video/7",
                       "createTimeISO": "2026-03-13T15:11:17.000Z", "diggCount": 9, "playCount": 100,
                       "authorMeta": {"name": "c"}, "videoMeta": {"coverUrl": "https://cdn/c.jpg"}}])
    r = req("tiktok", "search", "pasta recipe", limit=5)
    reply = await Scrapely().call(r, ctx_for(h))
    assert body_of(h.calls[0]) == {"searchQueries": ["pasta recipe"], "resultsPerPage": 5}
    assert int(h.calls[0].url.params["timeout"]) <= 90
    item = reply.data.items[0]
    assert item.author == "c" and item.metrics == {"likes": 9, "views": 100} and item.media == ["https://cdn/c.jpg"]
    assert Scrapely().estimate(r)[0].amount == Decimal("0.016") + Decimal("0.00035") * 5


async def test_x_profile_from_author_and_post_by_url() -> None:
    row = {"type": "tweet", "id": "1", "url": "https://x.com/NASA/status/1", "text": "t", "likeCount": 3,
           "author": {"userName": "NASA", "id": "11348282", "url": "https://x.com/NASA", "followers": 80, "following": 1,
                      "description": "bio", "statusesCount": 5}}
    h = respond(201, [row])
    reply = await Scrapely().call(req("x", "profile", "@NASA"), ctx_for(h))
    assert body_of(h.calls[0])["twitterHandles"] == ["NASA"]
    assert reply.data.items[0].kind == "profile" and reply.data.items[0].metrics["followers"] == 80
    h2 = respond(201, [row])
    await Scrapely().call(req("x", "post", "https://x.com/NASA/status/1"), ctx_for(h2))
    assert body_of(h2.calls[0])["startUrls"] == ["https://x.com/NASA/status/1"]


async def test_sync_timeout_is_uncertain_and_402_is_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await Scrapely().call(req("youtube", "search", "q"), ctx_for(respond(408, {"error": {"type": "run-timeout-exceeded"}})))
    assert e.value.kind == "uncertain"
    with pytest.raises(ProviderError) as e:
        await Scrapely().call(req("youtube", "search", "q"), ctx_for(respond(402, {"error": {"type": "payment-required"}})))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota_reads_free_credit() -> None:
    h = respond(200, {"data": {"billing": {"balance": 7.5, "promo": {"remaining": 4.2}}}})
    snap = await Scrapely().fetch_quota(ctx_for(h))
    assert h.calls[0].url.path == "/v2/users/me/plan"
    assert snap.remaining["usd"] == Decimal("4.2")
