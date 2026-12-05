from decimal import Decimal

import pytest

from freescraperapi.providers.api_direct import ApiDirect
from freescraperapi.providers.base import ProviderError
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


IG_POST = {"title": "@natgeo on Instagram", "url": "https://instagram.com/p/DZkn1f0Flsc", "date": "2026-06-14 16:00:06",
           "author": "natgeo", "snippet": "A curious fox", "likes": 530176, "comments": 5608, "shares": 9536, "views": None,
           "media_type": "carousel_container", "media_id": "3520497851234567890", "thumbnail_url": "https://cdn/c.jpg",
           "video_url": "", "carousel_media": [{"image_url": "https://cdn/s1.jpg", "video_url": ""}], "hashtags": [], "mentions": ["petelas"]}


async def test_instagram_posts_pages_and_auth() -> None:
    h = respond(200, {"posts": [IG_POST], "count": 1})
    r = req("instagram", "posts", "@natgeo", limit=30)
    reply = await ApiDirect().call(r, ctx_for(h))
    call = h.calls[0]
    assert call.url.path == "/v1/instagram/user/posts" and call.headers["x-api-key"] == "test-key"
    assert call.url.params["username"] == "natgeo" and call.url.params["pages"] == "3"
    item = reply.data.items[0]
    assert item.id == "3520497851234567890" and item.created_at.year == 2026 and item.author == "natgeo"
    assert item.metrics == {"likes": 530176.0, "comments": 5608.0, "shares": 9536.0}
    assert item.media == ["https://cdn/c.jpg", "https://cdn/s1.jpg"] and item.extra["mentions"] == ["petelas"]
    cost = ApiDirect().estimate(r)[0]
    assert cost.limit_id == "instagram_posts" and cost.amount == Decimal(3)


async def test_instagram_profile_by_url() -> None:
    h = respond(200, {"user": {"username": "natgeo", "user_id": "787132", "full_name": "National Geographic",
                               "biography": "bio", "follower_count": 280000000, "following_count": 100, "media_count": 31000,
                               "is_verified": True, "profile_pic_url_hd": "https://cdn/p.jpg", "url": "https://instagram.com/natgeo"}})
    reply = await ApiDirect().call(req("instagram", "profile", "https://instagram.com/natgeo"), ctx_for(h))
    assert h.calls[0].url.params["url"] == "https://instagram.com/natgeo" and "username" not in h.calls[0].url.params
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 280000000.0 and item.metrics["posts"] == 31000.0
    assert item.extra["verified"] is True


async def test_instagram_comments_shortcode() -> None:
    h = respond(200, {"comments": [{"comment_id": "1805", "text": "Nice post!", "author": "garcia99.r", "likes": 23,
                                    "reply_count": 0, "date": "2025-03-09 13:20:14", "url": "https://www.instagram.com/p/C/c/1805/"}]})
    reply = await ApiDirect().call(req("instagram", "comments", "CxYQJO8xuC6"), ctx_for(h))
    assert h.calls[0].url.params["code"] == "CxYQJO8xuC6"
    item = reply.data.items[0]
    assert item.kind == "comment" and item.text == "Nice post!" and item.metrics == {"likes": 23.0, "replies": 0.0}


async def test_x_tweet_from_url_and_search() -> None:
    tweet = {"url": "https://x.com/a/status/9", "author": "a", "snippet": "hi", "date": "2026-01-02 03:04:05", "likes": 3,
             "retweets": 2, "replies": 1, "quotes": 0, "views": 100}
    h = respond(200, {"tweet": tweet})
    reply = await ApiDirect().call(req("x", "post", "https://x.com/a/status/12345?s=20"), ctx_for(h))
    assert h.calls[0].url.path == "/v1/twitter/tweet" and h.calls[0].url.params["tweet_id"] == "12345"
    assert reply.data.items[0].metrics["shares"] == 2.0 and reply.data.items[0].metrics["comments"] == 1.0
    h2 = respond(200, {"posts": [tweet, tweet]})
    reply = await ApiDirect().call(req("x", "search", "ai agents", limit=1), ctx_for(h2))
    assert h2.calls[0].url.params["query"] == "ai agents" and len(reply.data.items) == 1


async def test_tiktok_and_threads_paths() -> None:
    h = respond(200, {"videos": [{"video_id": "75", "url": "https://tiktok.com/@t/video/75", "author": "t", "snippet": "c",
                                  "play_count": 9, "likes": 2, "duration": 15, "cover": "https://c/1.jpg"}]})
    reply = await ApiDirect().call(req("tiktok", "posts", "@tiktok"), ctx_for(h))
    assert h.calls[0].url.path == "/v1/tiktok/user/videos" and reply.data.items[0].metrics["views"] == 9.0
    h2 = respond(200, {"user": {"username": "zuck", "user_id": "1", "follower_count": 5}})
    await ApiDirect().call(req("threads", "profile", "https://www.threads.com/@zuck"), ctx_for(h2))
    assert h2.calls[0].url.params["username"] == "zuck"


async def test_per_endpoint_limits_and_error_mapping() -> None:
    spec = ApiDirect.spec
    ids = {limit.id for limit in spec.limits}
    assert {"instagram_posts", "x_search", "tiktok_comments"} <= ids
    assert all(limit.cap == 50 and limit.period == "month" for limit in spec.limits)
    for platform, op in spec.social:
        assert f"{platform}_{op}" in ids
    with pytest.raises(ProviderError) as e:
        await ApiDirect().call(req("instagram", "profile", "nobody"), ctx_for(respond(404, {"error": "User not found", "code": "not_found"})))
    assert e.value.kind == "not_found"
    with pytest.raises(ProviderError) as e:
        await ApiDirect().call(req("instagram", "profile", "x"), ctx_for(respond(402, {"error": "Insufficient balance", "code": "payment_required"})))
    assert e.value.kind == "quota_exhausted"
