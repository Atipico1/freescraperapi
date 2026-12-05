from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.monocrawl import Monocrawl
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, SearchRequest, SocialRequest

pytestmark = pytest.mark.anyio


async def test_extract_scrape() -> None:
    h = respond(200, {"success": True, "data": {"url": "https://a.com/", "status_code": 200, "content": "# Hi", "format": "markdown"}, "credits_used": 1, "credits_remaining": 149})
    reply = await Monocrawl().call(ExtractRequest(url="https://a.com", render_js=True), ctx_for(h))
    assert reply.data.content == "# Hi"
    assert reply.cost[0].amount == Decimal(1)
    sent = h.calls[0]
    assert sent.url.path == "/v1/web/scrape"
    assert sent.headers["x-api-key"] == "test-key"
    assert dict(sent.url.params) == {"url": "https://a.com/", "format": "markdown", "render_js": "true"}


async def test_search_maps_items_and_costs_three() -> None:
    h = respond(200, {"success": True, "data": {"items": [
        {"position": 1, "title": "T", "url": "https://x.com", "description": "d"},
    ]}, "credits_used": 3})
    req = SearchRequest(query="espresso", country="us", freshness="month")
    reply = await Monocrawl().call(req, ctx_for(h))
    assert reply.data.hits[0].snippet == "d"
    assert dict(h.calls[0].url.params) == {"query": "espresso", "region": "US", "date_posted": "last-month"}
    assert Monocrawl().estimate(req)[0].amount == Decimal(3)


async def test_social_posts_with_cursor() -> None:
    h = respond(200, {"success": True, "data": {"items": [
        {"id": "1", "url": "https://instagram.com/p/1", "handle": "nasa", "caption": "hi", "likes": 10, "comments_count": 2, "created_at": "2026-01-02T03:04:05Z"},
    ], "cursor": "NEXT"}, "credits_used": 1})
    req = SocialRequest(platform="instagram", operation="posts", target="@nasa")
    reply = await Monocrawl().call(req, ctx_for(h, cursor="CUR"))
    item = reply.data.items[0]
    assert item.text == "hi" and item.metrics == {"likes": 10.0, "comments": 2.0} and item.created_at.year == 2026
    assert reply.next_cursor == "NEXT"
    assert dict(h.calls[0].url.params) == {"handle": "nasa", "cursor": "CUR"}


async def test_social_profile_and_transcript() -> None:
    prof = respond(200, {"success": True, "data": {"id": 7, "handle": "nasa", "bio": "space", "followers": 99}, "credits_used": 1})
    reply = await Monocrawl().call(SocialRequest(platform="tiktok", operation="profile", target="nasa"), ctx_for(prof))
    assert reply.data.items[0].kind == "profile" and reply.data.items[0].metrics["followers"] == 99
    tr = respond(200, {"success": True, "data": {"segments": [{"text": "hello", "start": 1.5, "duration": 2}]}, "credits_used": 2})
    reply = await Monocrawl().call(SocialRequest(platform="youtube", operation="transcript", target="https://youtu.be/x"), ctx_for(tr))
    assert reply.data.items[0].kind == "transcript_segment" and reply.data.items[0].extra == {"start": 1.5, "duration": 2}
    assert dict(tr.calls[0].url.params) == {"url": "https://youtu.be/x"}


async def test_supports_only_implemented_social_pairs() -> None:
    p = Monocrawl()
    assert p.supports(SocialRequest(platform="instagram", operation="posts", target="a")).ok
    assert not p.supports(SocialRequest(platform="linkedin", operation="profile", target="a")).ok


async def test_envelope_error_maps_kind() -> None:
    h = respond(200, {"success": False, "error": {"type": "insufficient_credits", "message": "no credits"}, "credits_used": 0})
    with pytest.raises(ProviderError) as e:
        await Monocrawl().call(ExtractRequest(url="https://a.com"), ctx_for(h))
    assert e.value.kind == "quota_exhausted" and e.value.charged is None


async def test_fetch_quota_reads_balance() -> None:
    h = respond(200, {"success": True, "data": {"credits_remaining": 120, "credits_lifetime": 150}})
    snap = await Monocrawl().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(120)
    assert h.calls[0].url.path == "/v1/credits/balance"
