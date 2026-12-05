from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.tikhub import TikHub
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


def ok(data: dict) -> dict:
    return {"code": 200, "request_id": "r", "data": data}


PROFILE = ok({"userInfo": {
    "user": {"id": "1", "uniqueId": "tiktok", "nickname": "TikTok", "signature": "bio", "secUid": "MS4wSEC",
             "verified": True, "createTime": 1500000000},
    "stats": {"followerCount": 80, "followingCount": 2, "heartCount": 900, "videoCount": 10}}})


async def test_tiktok_profile() -> None:
    h = respond(200, PROFILE)
    reply = await TikHub().call(req("tiktok", "profile", "@tiktok"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/api/v1/tiktok/web/fetch_user_profile" and r.url.params["uniqueId"] == "tiktok"
    assert r.headers["authorization"] == "Bearer test-key"
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 80 and item.extra["secUid"] == "MS4wSEC"


async def test_tiktok_posts_resolves_secuid_then_pages() -> None:
    calls: list[str] = []
    posts = ok({"itemList": [{"id": "77", "desc": "d", "createTime": 1700000000, "author": {"uniqueId": "tiktok"},
                              "stats": {"diggCount": 5, "commentCount": 1, "playCount": 99, "shareCount": 0, "collectCount": 2},
                              "video": {"cover": "https://c/x.jpg"}}], "cursor": "1699", "hasMore": True})

    import httpx

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json=PROFILE if request.url.path.endswith("fetch_user_profile") else posts)

    reply = await TikHub().call(req("tiktok", "posts", "tiktok"), ctx_for(handler))
    assert [c.rsplit("/", 1)[1] for c in calls] == ["fetch_user_profile", "fetch_user_post"]
    assert reply.next_cursor == "MS4wSEC|1699"
    item = reply.data.items[0]
    assert item.url == "https://www.tiktok.com/@tiktok/video/77" and item.metrics["views"] == 99
    assert item.media == ["https://c/x.jpg"]
    assert {c.limit_id: c.amount for c in TikHub().estimate(req("tiktok", "posts", "tiktok"))} == {"usd": Decimal("0.004"), "rpm": Decimal(2)}

    h = respond(200, posts)
    await TikHub().call(req("tiktok", "posts", "tiktok"), ctx_for(h, cursor="MS4wSEC|1699"))
    assert len(h.calls) == 1
    q = h.calls[0].url.params
    assert q["secUid"] == "MS4wSEC" and q["cursor"] == "1699" and q["count"] == "15"


async def test_tiktok_comments_and_search() -> None:
    h = respond(200, ok({"comments": [{"cid": "c1", "text": "hi", "create_time": 1700000000, "digg_count": 3,
                                       "user": {"unique_id": "bob"}}], "cursor": 20, "has_more": 1}))
    reply = await TikHub().call(req("tiktok", "comments", "https://www.tiktok.com/@a/video/555"), ctx_for(h))
    assert h.calls[0].url.params["aweme_id"] == "555" and reply.next_cursor == "20"
    assert reply.data.items[0].author == "bob"
    h = respond(200, ok({"search_item_list": [{"aweme_info": {
        "aweme_id": "9", "desc": "pasta", "create_time": 1700000000, "author": {"unique_id": "chef"},
        "statistics": {"digg_count": 4, "play_count": 40}, "video": {"cover": {"url_list": ["https://c/y.jpg"]}}}}],
        "cursor": 20, "has_more": 1, "extra": {"logid": "LOG"}}))
    reply = await TikHub().call(req("tiktok", "search", "pasta"), ctx_for(h))
    assert h.calls[0].url.params["keyword"] == "pasta" and h.calls[0].url.params["offset"] == "0"
    assert reply.next_cursor == "20|LOG"
    assert reply.data.items[0].metrics == {"likes": 4, "views": 40} and reply.data.items[0].author == "chef"


async def test_instagram_profile_and_posts() -> None:
    # Shape of the live v2 response (2026-12-05): the user object is nested at data.data and has `id`, no `pk`.
    h = respond(200, ok({"data": {"id": "608", "username": "nasa", "full_name": "NASA", "biography": "b",
                                   "follower_count": 99, "following_count": 1, "media_count": 7,
                                   "profile_pic_url_hd": "https://i/p.jpg"}}))
    reply = await TikHub().call(req("instagram", "profile", "nasa"), ctx_for(h))
    profile = reply.data.items[0]
    assert profile.id == "608" and profile.author == "nasa" and profile.media == ["https://i/p.jpg"]
    assert h.calls[0].url.path == "/api/v1/instagram/v2/fetch_user_info"
    assert reply.data.items[0].metrics["followers"] == 99
    h = respond(200, ok({"items": [{"pk": "1", "code": "AbC", "caption": {"text": "cap"}, "taken_at": 1700000000,
                                    "like_count": 3, "comment_count": 1,
                                    "image_versions2": {"candidates": [{"url": "https://i/1.jpg"}]},
                                    "user": {"username": "nasa"}}], "pagination_token": "TOK"}))
    reply = await TikHub().call(req("instagram", "posts", "nasa"), ctx_for(h, cursor="PREV"))
    assert h.calls[0].url.params["pagination_token"] == "PREV" and reply.next_cursor == "TOK"
    item = reply.data.items[0]
    assert item.text == "cap" and item.url == "https://www.instagram.com/p/AbC/" and item.metrics["likes"] == 3


async def test_x_search_and_posts() -> None:
    tl = ok({"timeline": [{"tweet_id": "1", "text": "hello", "favorite_count": 2, "created_at": "Mon Oct 12 00:06:08 +0000 2026",
                           "author": {"screen_name": "nasa"}}], "next_cursor": "NC"})
    h = respond(200, tl)
    reply = await TikHub().call(req("x", "search", "ai"), ctx_for(h))
    q = h.calls[0].url.params
    assert h.calls[0].url.path == "/api/v1/twitter/web/fetch_search_timeline" and q["keyword"] == "ai"
    assert reply.next_cursor == "NC" and reply.data.items[0].url == "https://x.com/nasa/status/1"
    assert reply.data.items[0].created_at.year == 2026
    h = respond(200, tl)
    await TikHub().call(req("x", "posts", "@nasa"), ctx_for(h, cursor="C1"))
    assert h.calls[0].url.params["screen_name"] == "nasa" and h.calls[0].url.params["cursor"] == "C1"


async def test_error_mapping_and_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await TikHub().call(req("x", "search", "ai"), ctx_for(respond(402, {"detail": {"message": "Insufficient balance"}})))
    assert e.value.kind == "quota_exhausted"
    with pytest.raises(ProviderError) as e:
        await TikHub().call(req("tiktok", "profile", "ghost"), ctx_for(respond(200, ok({"userInfo": {}}))))
    assert e.value.kind == "not_found"
    h = respond(200, ok({"user_data": {"balance": 0, "free_credit": 0.037}}))
    snap = await TikHub().fetch_quota(ctx_for(h))
    assert h.calls[0].url.path == "/api/v1/tikhub/user/get_user_info" and snap.remaining["usd"] == Decimal("0.037")
