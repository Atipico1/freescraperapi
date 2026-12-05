from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.toolzerhub import ToolzerHub
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio

MEDIA = {"pk": "3520497851", "code": "DZpQwxqimz2", "media_type": 2, "taken_at": 1_780_000_000, "like_count": 120,
         "comment_count": 4, "play_count": 9000, "caption": {"text": "hi"}, "user": {"username": "natgeo"}}


def req(op: str, target: str = "natgeo", **kw) -> SocialRequest:
    return SocialRequest(platform="instagram", operation=op, target=target, **kw)


async def test_profile() -> None:
    h = respond(200, {"data": {"id": "1", "username": "natgeo", "full_name": "NG", "biography": "bio", "is_verified": True,
                               "edge_followed_by": {"count": 280}, "edge_follow": {"count": 5}}})
    reply = await ToolzerHub().call(req("profile", "@natgeo"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/v1/instagram/user/info" and r.url.params["username_or_url"] == "natgeo"
    assert r.headers["x-api-key"] == "test-key"
    assert reply.data.items[0].metrics == {"followers": 280.0, "following": 5.0}


async def test_posts_cursor_roundtrip() -> None:
    h = respond(200, {"data": {"items": [MEDIA], "more_available": True, "next_max_id": "NEXT"}})
    reply = await ToolzerHub().call(req("posts", limit=12), ctx_for(h, cursor="PREV"))
    q = h.calls[0].url.params
    assert q["cursor"] == "PREV" and q["count"] == "12"
    assert reply.next_cursor == "NEXT"
    item = reply.data.items[0]
    assert item.url == "https://www.instagram.com/p/DZpQwxqimz2/" and item.metrics["views"] == 9000.0 and item.text == "hi"


async def test_post_by_url_vs_code() -> None:
    h = respond(200, {"data": MEDIA})
    await ToolzerHub().call(req("post", "https://www.instagram.com/p/DZpQwxqimz2/"), ctx_for(h))
    assert "url" in h.calls[0].url.params
    await ToolzerHub().call(req("post", "DZpQwxqimz2"), ctx_for(h))
    assert h.calls[1].url.params["code"] == "DZpQwxqimz2"


async def test_null_data_is_not_found() -> None:
    h = respond(200, {"data": None, "details": {"reason": "record_not_found", "message": "gone"}})
    with pytest.raises(ProviderError) as e:
        await ToolzerHub().call(req("post", "XXXX"), ctx_for(h))
    assert e.value.kind == "not_found"


async def test_payment_required_and_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await ToolzerHub().call(req("profile"), ctx_for(respond(402, {"error": {"code": "INSUFFICIENT_CREDITS"}})))
    assert e.value.kind == "quota_exhausted"
    h = respond(200, {"data": {"balance": 87, "allowance": 100, "period_start": "2026-12-01T00:00:00Z"}})
    snap = await ToolzerHub().fetch_quota(ctx_for(h))
    assert snap.remaining["credits"] == Decimal(87) and h.calls[0].url.path == "/v1/credits"
