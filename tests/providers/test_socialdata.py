from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.socialdata import SocialDataTools
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio

TWEET = {
    "tweet_created_at": "2023-12-13T05:39:09.000000Z",
    "id_str": "1734810168053956719",
    "full_text": "Pace of Progress",
    "favorite_count": 10,
    "retweet_count": 2,
    "reply_count": 1,
    "quote_count": 0,
    "views_count": 500,
    "lang": "en",
    "user": {"screen_name": "elonmusk"},
    "entities": {"media": [{"media_url_https": "https://pbs.twimg.com/a.jpg"}]},
}


def req(op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform="x", operation=op, target=target, **kw)


async def test_profile() -> None:
    h = respond(200, {"id_str": "44196397", "screen_name": "elonmusk", "name": "Elon", "description": "bio",
                      "followers_count": 166, "friends_count": 5, "statuses_count": 9, "verified": True})
    reply = await SocialDataTools().call(req("profile", "@elonmusk"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/twitter/user/elonmusk"
    assert r.headers["authorization"] == "Bearer test-key"
    item = reply.data.items[0]
    assert item.kind == "profile" and item.metrics["followers"] == 166 and item.url == "https://x.com/elonmusk"


async def test_posts_use_from_search_and_cursor() -> None:
    h = respond(200, {"next_cursor": "NEXT", "tweets": [TWEET]})
    reply = await SocialDataTools().call(req("posts", "elonmusk"), ctx_for(h, cursor="CUR"))
    q = h.calls[0].url.params
    assert h.calls[0].url.path == "/twitter/search"
    assert q["query"] == "from:elonmusk" and q["cursor"] == "CUR" and q["type"] == "Latest"
    assert reply.next_cursor == "NEXT"
    item = reply.data.items[0]
    assert item.id == "1734810168053956719" and item.metrics["likes"] == 10 and item.metrics["views"] == 500
    assert item.media == ["https://pbs.twimg.com/a.jpg"]
    assert item.url == "https://x.com/elonmusk/status/1734810168053956719"
    assert item.created_at.year == 2023


async def test_post_extracts_id_from_url_and_comments_path() -> None:
    h = respond(200, TWEET)
    await SocialDataTools().call(req("post", "https://x.com/a/status/123?s=20"), ctx_for(h))
    assert h.calls[0].url.path == "/twitter/tweets/123"
    h2 = respond(200, {"next_cursor": None, "tweets": [TWEET]})
    reply = await SocialDataTools().call(req("comments", "123"), ctx_for(h2))
    assert h2.calls[0].url.path == "/twitter/tweets/123/comments"
    assert reply.next_cursor is None and len(reply.data.items) == 1


async def test_search_truncates_to_limit_and_estimates_page() -> None:
    h = respond(200, {"tweets": [TWEET, TWEET, TWEET]})
    r = req("search", "ai agents", limit=2)
    reply = await SocialDataTools().call(r, ctx_for(h))
    assert h.calls[0].url.params["query"] == "ai agents" and len(reply.data.items) == 2
    costs = {c.limit_id: c.amount for c in SocialDataTools().estimate(r)}
    assert costs == {"usd": Decimal("0.004"), "rpm": Decimal(1)}


async def test_error_mapping() -> None:
    with pytest.raises(ProviderError) as e:
        await SocialDataTools().call(req("profile", "x"), ctx_for(respond(402, {"status": "error", "message": "Insufficient balance"})))
    assert e.value.kind == "quota_exhausted"
    with pytest.raises(ProviderError) as e:
        await SocialDataTools().call(req("profile", "nobody"), ctx_for(respond(404, {"status": "error", "message": "User not found"})))
    assert e.value.kind == "not_found"
