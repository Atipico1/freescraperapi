from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.ensembledata import EnsembleData
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio


def req(platform: str, op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform=platform, operation=op, target=target, **kw)


AWEME = {"aweme_id": "7401", "desc": "bucket list", "create_time": 1723334132, "author": {"unique_id": "daviddobrik"},
         "statistics": {"play_count": 4250687, "digg_count": 589428, "comment_count": 1434, "share_count": 25037,
                        "collect_count": 18834},
         "video": {"cover": {"url_list": ["https://c/1.jpeg"]}}}


async def test_profile_sends_token_param() -> None:
    h = respond(200, {"data": {"user": {"id": "1", "uniqueId": "daviddobrik", "nickname": "DAVID", "signature": "tap",
                                        "verified": True, "secUid": "S"},
                               "stats": {"followerCount": 26357770, "followingCount": 214, "heartCount": 1, "videoCount": 629}}})
    reply = await EnsembleData().call(req("tiktok", "profile", "@daviddobrik"), ctx_for(h))
    r = h.calls[0]
    assert r.url.path == "/apis/tt/user/info"
    assert r.url.params["username"] == "daviddobrik" and r.url.params["token"] == "test-key"
    item = reply.data.items[0]
    assert item.metrics["followers"] == 26357770 and item.author == "daviddobrik"


async def test_posts_depth_cost_and_cursor() -> None:
    r = req("tiktok", "posts", "daviddobrik", limit=25)
    assert EnsembleData().estimate(r)[0].amount == Decimal(4)
    h = respond(200, {"data": [AWEME], "nextCursor": 1698533373000})
    reply = await EnsembleData().call(r, ctx_for(h, cursor="55"))
    q = h.calls[0].url.params
    assert q["depth"] == "3" and q["start_cursor"] == "55"
    assert reply.next_cursor == "1698533373000"
    item = reply.data.items[0]
    assert item.metrics["views"] == 4250687 and item.url == "https://www.tiktok.com/@daviddobrik/video/7401"


async def test_post_comments_search() -> None:
    h = respond(200, {"data": [AWEME]})
    r = req("tiktok", "post", "https://www.tiktok.com/@a/video/7401")
    reply = await EnsembleData().call(r, ctx_for(h))
    assert h.calls[0].url.path == "/apis/tt/post/info" and h.calls[0].url.params["url"] == r.target
    assert reply.data.items[0].id == "7401" and EnsembleData().estimate(r)[0].amount == 2

    h = respond(200, {"data": {"nextCursor": 30, "total": 5, "comments": [
        {"cid": "c1", "text": "hi", "create_time": 1723334132, "digg_count": 2, "user": {"unique_id": "bob"}}]}})
    reply = await EnsembleData().call(req("tiktok", "comments", "https://www.tiktok.com/@a/video/7401"), ctx_for(h))
    assert h.calls[0].url.params["aweme_id"] == "7401" and reply.next_cursor == "30"
    assert reply.data.items[0].author == "bob"

    h = respond(200, {"data": {"nextCursor": 20, "data": [{"type": 1, "aweme_info": AWEME}]}})
    reply = await EnsembleData().call(req("tiktok", "search", "tesla"), ctx_for(h))
    assert h.calls[0].url.params["name"] == "tesla" and reply.next_cursor == "20" and len(reply.data.items) == 1


async def test_x_profile_and_post() -> None:
    h = respond(200, {"data": {"rest_id": "50393960", "legacy": {"screen_name": "BillGates", "name": "Bill Gates",
                                                                  "description": "d", "followers_count": 65, "friends_count": 590,
                                                                  "created_at": "Wed Jun 24 18:44:10 +0000 2009"}}})
    reply = await EnsembleData().call(req("x", "profile", "BillGates"), ctx_for(h))
    assert h.calls[0].url.path == "/apis/twitter/user/info" and h.calls[0].url.params["name"] == "BillGates"
    assert reply.data.items[0].metrics["followers"] == 65 and reply.data.items[0].created_at.year == 2009
    h = respond(200, {"data": {"rest_id": "169", "views": {"count": "1200"},
                               "core": {"user_results": {"result": {"legacy": {"screen_name": "BillGates"}}}},
                               "legacy": {"full_text": "hey", "favorite_count": 7, "created_at": "Wed Aug 23 12:00:00 +0000 2023"}}})
    reply = await EnsembleData().call(req("x", "post", "https://x.com/BillGates/status/169"), ctx_for(h))
    assert h.calls[0].url.params["id"] == "169"
    item = reply.data.items[0]
    assert item.metrics == {"likes": 7, "views": 1200} and item.url == "https://x.com/BillGates/status/169"


async def test_error_codes_and_quota() -> None:
    with pytest.raises(ProviderError) as e:
        await EnsembleData().call(req("tiktok", "profile", "x"), ctx_for(respond(495, {"detail": "All daily units used"})))
    assert e.value.kind == "quota_exhausted"
    with pytest.raises(ProviderError) as e:
        await EnsembleData().call(req("tiktok", "profile", "x"), ctx_for(respond(491, {"detail": "Token not found"})))
    assert e.value.kind == "auth"
    with pytest.raises(ProviderError) as e:
        await EnsembleData().call(req("tiktok", "profile", "x"), ctx_for(respond(200, {"data": None})))
    assert e.value.kind == "not_found"
    h = respond(200, {"data": {"tiktok": 12, "instagram": 3}})
    snap = await EnsembleData().fetch_quota(ctx_for(h))
    assert h.calls[0].url.path == "/apis/customer/get-used-units" and snap.remaining["units"] == Decimal(35)
