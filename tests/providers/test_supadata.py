from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.supadata import Supadata
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(op: str, platform: str = "youtube", target: str = "https://youtu.be/dQw4w9WgXcQ", **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


async def test_transcript_segments_use_seconds() -> None:
    h = respond(200, {"content": [{"text": "Never gonna", "offset": 1500, "duration": 2000, "lang": "en"},
                                  {"text": "give you up", "offset": 3500, "duration": 1000, "lang": "en"}],
                      "lang": "en", "availableLangs": ["en"]})
    reply = await Supadata().call(req("transcript", lang="en"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/v1/transcript" and r.headers["x-api-key"] == "test-key"
    assert r.url.params["mode"] == "native" and r.url.params["lang"] == "en"
    first = reply.data.items[0]
    assert first.kind == "transcript_segment" and first.extra["start"] == 1.5 and first.extra["duration"] == 2.0


async def test_post_metadata_normalized() -> None:
    h = respond(200, {"platform": "youtube", "type": "video", "id": "dQw4w9WgXcQ", "url": "https://youtu.be/x",
                      "title": "T", "description": "D", "author": {"displayName": "Rick"},
                      "stats": {"views": 10, "likes": 2, "comments": None, "shares": None},
                      "media": {"duration": 213, "thumbnailUrl": "https://i/t.jpg"}, "createdAt": "2009-10-25T00:00:00Z"})
    reply = await Supadata().call(req("post"), ctx_for(h))
    assert h.calls[0].url.path == "/v1/metadata"
    item = reply.data.items[0]
    assert item.metrics == {"views": 10.0, "likes": 2.0} and item.author == "Rick" and item.created_at.year == 2009


async def test_unavailable_transcript_is_not_found() -> None:
    h = respond(206, {"error": "transcript-unavailable", "message": "No transcript"})
    with pytest.raises(ProviderError) as e:
        await Supadata().call(req("transcript"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_rate_limit_and_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await Supadata().call(req("transcript"), ctx_for(respond(429, {"error": "limit-exceeded", "message": "Plan quota exceeded"})))
    assert e.value.kind == "quota_exhausted"


async def test_fetch_quota() -> None:
    h = respond(200, {"organizationId": "o", "plan": "free", "maxCredits": 100, "usedCredits": 12})
    snap = await Supadata().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(88) and h.calls[0].url.path == "/v1/me"
