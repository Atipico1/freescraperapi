import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.bluesky import Bluesky
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio

POST = {
    "uri": "at://did:plc:abc/app.bsky.feed.post/3kxyz", "cid": "bafy",
    "author": {"did": "did:plc:abc", "handle": "alice.bsky.social"},
    "record": {"text": "hello", "createdAt": "2026-11-01T10:00:00.000Z", "langs": ["en"]},
    "embed": {"images": [{"fullsize": "https://cdn.bsky.app/img/1.jpg"}]},
    "likeCount": 5, "replyCount": 2, "repostCount": 1, "quoteCount": 0,
}


def req(op: str, target: str = "alice.bsky.social") -> SocialRequest:
    return SocialRequest(platform="bluesky", operation=op, target=target)


async def test_profile() -> None:
    h = respond(200, {"did": "did:plc:abc", "handle": "alice.bsky.social", "description": "bio", "followersCount": 10,
                      "followsCount": 3, "postsCount": 7, "avatar": "https://a/x.jpg", "displayName": "Alice"})
    reply = await Bluesky().call(req("profile", "@alice.bsky.social"), ctx_for(h, api_key=None))
    r = h.calls[0]
    assert r.url.path == "/xrpc/app.bsky.actor.getProfile" and r.url.params["actor"] == "alice.bsky.social"
    assert "authorization" not in r.headers
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 10


async def test_posts_paginate() -> None:
    h = respond(200, {"feed": [{"post": POST}], "cursor": "next1"})
    reply = await Bluesky().call(req("posts"), ctx_for(h, api_key=None, cursor="c0"))
    r = h.calls[0]
    assert r.url.path == "/xrpc/app.bsky.feed.getAuthorFeed" and r.url.params["cursor"] == "c0"
    assert reply.next_cursor == "next1"
    item = reply.data.items[0]
    assert item.url == "https://bsky.app/profile/alice.bsky.social/post/3kxyz"
    assert item.metrics["likes"] == 5 and item.media == ["https://cdn.bsky.app/img/1.jpg"]


async def test_post_from_url_and_comments() -> None:
    thread = {"thread": {"post": POST, "replies": [{"post": POST}, {"notFound": True}]}}
    h = respond(200, thread)
    url = "https://bsky.app/profile/alice.bsky.social/post/3kxyz"
    reply = await Bluesky().call(req("post", url), ctx_for(h, api_key=None))
    assert h.calls[0].url.params["uri"] == "at://alice.bsky.social/app.bsky.feed.post/3kxyz"
    assert reply.data.items[0].kind == "post"
    reply = await Bluesky().call(req("comments", url), ctx_for(h, api_key=None))
    assert [i.kind for i in reply.data.items] == ["comment"]


async def test_missing_post_is_not_found() -> None:
    h = respond(200, {"thread": {"notFound": True}})
    with pytest.raises(ProviderError) as e:
        await Bluesky().call(req("post", "at://x/app.bsky.feed.post/1"), ctx_for(h, api_key=None))
    assert e.value.kind == "not_found"


async def test_rate_limit_maps() -> None:
    with pytest.raises(ProviderError) as e:
        await Bluesky().call(req("profile"), ctx_for(respond(429, {"error": "RateLimitExceeded"}), api_key=None))
    assert e.value.kind == "rate_limited"
