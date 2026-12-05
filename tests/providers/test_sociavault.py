from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.sociavault import SociaVault, parse_vtt
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


AWEME = {"aweme_id": "749", "desc": "pizza", "create_time": 1746000000, "author": {"unique_id": "stoolpresidente"},
         "statistics": {"play_count": 1000, "digg_count": 90, "comment_count": 7, "share_count": 3, "collect_count": 1},
         "video": {"dynamic_cover": {"url_list": ["https://c/d.jpg"]}}}


async def test_tiktok_profile_uses_api_key_header() -> None:
    h = respond(200, {"success": True, "data": {"user": {"id": "66", "uniqueId": "stoolpresidente", "nickname": "Dave",
                                                         "signature": "sig", "secUid": "S", "verified": True},
                                                "stats": {"followerCount": 5, "heartCount": 9, "videoCount": 3}}})
    reply = await SociaVault().call(req("tiktok", "profile", "@stoolpresidente"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/v1/scrape/tiktok/profile" and r.url.params["handle"] == "stoolpresidente"
    assert r.headers["x-api-key"] == "test-key"
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 5 and item.extra["verified"] is True
    assert SociaVault().estimate(req("tiktok", "profile", "x"))[0].amount == 1


async def test_tiktok_posts_cursor_roundtrip() -> None:
    h = respond(200, {"success": True, "data": {"aweme_list": [AWEME], "max_cursor": 1734562353000, "has_more": 1}})
    reply = await SociaVault().call(req("tiktok", "posts", "stoolpresidente"), ctx_for(h, cursor="123"))
    assert h.calls[0].url.params["max_cursor"] == "123"
    assert reply.next_cursor == "1734562353000"
    item = reply.data.items[0]
    assert item.metrics["views"] == 1000 and item.url == "https://www.tiktok.com/@stoolpresidente/video/749"
    assert item.media == ["https://c/d.jpg"]


async def test_tiktok_transcript_parses_webvtt() -> None:
    vtt = "WEBVTT\n\n00:00:00.120 --> 00:00:01.840\nAlright, pizza review time.\n\n00:00:01.841 --> 00:00:03.761\nSal's Pizza.\n"
    h = respond(200, {"success": True, "data": {"id": "1", "transcript": vtt}})
    reply = await SociaVault().call(req("tiktok", "transcript", "https://www.tiktok.com/@a/video/1", lang="en"), ctx_for(h))
    assert h.calls[0].url.params["language"] == "en"
    seg = reply.data.items[0]
    assert seg.kind == "transcript_segment" and seg.text == "Alright, pizza review time."
    assert seg.extra == {"start": 0.12, "duration": 1.72}
    assert len(parse_vtt(vtt)) == 2


async def test_tiktok_comments_and_search() -> None:
    h = respond(200, {"success": True, "data": {"comments": [{"cid": "c", "text": "yo", "create_time": 1746000000,
                                                              "digg_count": 2, "user": {"unique_id": "bob"}}],
                                                "cursor": 20, "has_more": 1, "total": 50}})
    reply = await SociaVault().call(req("tiktok", "comments", "https://www.tiktok.com/@a/video/1"), ctx_for(h))
    assert reply.next_cursor == "20" and reply.data.items[0].author == "bob"
    h = respond(200, {"success": True, "data": {"search_item_list": [{"aweme_info": AWEME}], "cursor": 10}})
    reply = await SociaVault().call(req("tiktok", "search", "pizza"), ctx_for(h))
    assert h.calls[0].url.path == "/v1/scrape/tiktok/search/keyword" and h.calls[0].url.params["query"] == "pizza"
    assert reply.next_cursor == "10" and len(reply.data.items) == 1


async def test_instagram_profile_and_posts() -> None:
    h = respond(200, {"success": True, "data": {"data": {"user": {
        "id": "9", "username": "opi", "full_name": "Opi", "biography": "b", "edge_followed_by": {"count": 100},
        "edge_follow": {"count": 4}, "edge_owner_to_timeline_media": {"count": 12}, "is_verified": False}}}})
    reply = await SociaVault().call(req("instagram", "profile", "opi"), ctx_for(h))
    assert reply.data.items[0].metrics == {"followers": 100, "following": 4, "posts": 12}
    h = respond(200, {"success": True, "data": {"more_available": True, "next_max_id": "NMI", "user": {"username": "opi"},
                                                "items": [{"pk": "1", "code": "Zz", "caption": {"text": "c"}, "taken_at": 1746000000,
                                                           "like_count": 4, "play_count": 40}]}})
    reply = await SociaVault().call(req("instagram", "posts", "opi"), ctx_for(h, cursor="X"))
    assert h.calls[0].url.params["next_max_id"] == "X" and reply.next_cursor == "NMI"
    assert reply.data.items[0].author == "opi" and reply.data.items[0].metrics["views"] == 40


async def test_youtube_search_and_video() -> None:
    h = respond(200, {"success": True, "data": {"continuationToken": "CT", "videos": [{
        "id": "v", "url": "https://www.youtube.com/watch?v=v", "title": "T", "viewCountInt": 7,
        "publishedTime": "2026-01-01T00:00:00Z", "channel": {"title": "Ch"}}]}})
    reply = await SociaVault().call(req("youtube", "search", "ai"), ctx_for(h))
    assert reply.next_cursor == "CT" and reply.data.items[0].author == "Ch" and reply.data.items[0].metrics["views"] == 7


async def test_errors_and_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await SociaVault().call(req("tiktok", "profile", "x"), ctx_for(respond(402, {"success": False, "error": "Insufficient credits"})))
    assert e.value.kind == "quota_exhausted"
    with pytest.raises(ProviderError) as e:
        await SociaVault().call(req("tiktok", "post", "1"), ctx_for(respond(200, {"success": False, "error": "Video not found"})))
    assert e.value.kind == "not_found"
    snap = await SociaVault().fetch_quota(ctx_for(respond(200, {"credits": 44, "subscriptionStatus": "none"})))
    assert snap.remaining["credits"] == Decimal(44)
