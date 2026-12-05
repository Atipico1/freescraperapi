from decimal import Decimal

import httpx
import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.youtube import YouTube
from freescraperapi.testing import ctx_for
from freescraperapi.types import SocialRequest

pytestmark = pytest.mark.anyio

VIDEO = {
    "id": "dQw4w9WgXcQ",
    "snippet": {"title": "Never Gonna", "channelTitle": "Rick", "channelId": "UCuA", "publishedAt": "2009-10-25T06:57:33Z",
                "thumbnails": {"high": {"url": "https://i.ytimg.com/h.jpg"}}},
    "statistics": {"viewCount": "1000", "likeCount": "50", "commentCount": "7"},
    "contentDetails": {"duration": "PT3M33S"},
}


def req(op: str, target: str, **kw) -> SocialRequest:
    return SocialRequest(platform="youtube", operation=op, target=target, **kw)


def routed(routes: dict[str, dict]):
    calls: list[httpx.Request] = []

    def handler(r: httpx.Request) -> httpx.Response:
        calls.append(r)
        return httpx.Response(200, json=routes[r.url.path.rsplit("/", 1)[-1]])

    handler.calls = calls  # type: ignore[attr-defined]
    return handler


async def test_profile_by_handle() -> None:
    h = routed({"channels": {"items": [{"id": "UCabc", "snippet": {"title": "T", "customUrl": "@t", "description": "d"},
                                       "statistics": {"subscriberCount": "99", "videoCount": "4", "viewCount": "1000"}}]}})
    reply = await YouTube().call(req("profile", "@t"), ctx_for(h, api_key="K"))
    q = h.calls[0].url.params
    assert q["forHandle"] == "@t" and q["key"] == "K" and "channels" in h.calls[0].url.path
    assert reply.data.items[0].metrics["followers"] == 99


async def test_post_extracts_video_id() -> None:
    h = routed({"videos": {"items": [VIDEO]}})
    reply = await YouTube().call(req("post", "https://youtu.be/dQw4w9WgXcQ?t=3"), ctx_for(h))
    assert h.calls[0].url.params["id"] == "dQw4w9WgXcQ"
    item = reply.data.items[0]
    assert item.metrics == {"views": 1000.0, "likes": 50.0, "comments": 7.0} and item.extra["duration"] == "PT3M33S"


async def test_uploads_resolves_playlist_then_hydrates() -> None:
    h = routed({
        "channels": {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UUabc"}}}]},
        "playlistItems": {"items": [{"contentDetails": {"videoId": "dQw4w9WgXcQ"}}], "nextPageToken": "P2"},
        "videos": {"items": [VIDEO]},
    })
    reply = await YouTube().call(req("posts", "@t", limit=5), ctx_for(h))
    assert [c.url.path.rsplit("/", 1)[-1] for c in h.calls] == ["channels", "playlistItems", "videos"]
    assert reply.next_cursor == "UUabc|P2"
    h2 = routed({"playlistItems": {"items": []}})
    await YouTube().call(req("posts", "@t"), ctx_for(h2, cursor="UUabc|P2"))
    assert h2.calls[0].url.params["playlistId"] == "UUabc" and h2.calls[0].url.params["pageToken"] == "P2"


async def test_comments_and_search() -> None:
    h = routed({"commentThreads": {"items": [{"id": "t1", "snippet": {"totalReplyCount": 2, "topLevelComment": {
        "id": "c1", "snippet": {"authorDisplayName": "Bob", "textDisplay": "nice", "likeCount": 3,
                                "publishedAt": "2024-01-01T00:00:00Z", "videoId": "dQw4w9WgXcQ"}}}}], "nextPageToken": "N"}})
    reply = await YouTube().call(req("comments", "dQw4w9WgXcQ"), ctx_for(h))
    assert h.calls[0].url.params["videoId"] == "dQw4w9WgXcQ" and reply.next_cursor == "N"
    assert reply.data.items[0].kind == "comment" and reply.data.items[0].metrics["replies"] == 2
    s = routed({"search": {"items": [{"id": {"videoId": "abc12345678"}, "snippet": {"title": "x", "channelTitle": "c"}}]}})
    reply = await YouTube().call(req("search", "cats"), ctx_for(s))
    assert s.calls[0].url.params["q"] == "cats" and reply.data.items[0].id == "abc12345678"
    assert YouTube().estimate(req("search", "cats"))[0].amount == Decimal(101)


async def test_quota_exceeded_maps() -> None:
    def handler(r: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": {"code": 403, "message": "quota exceeded", "errors": [{"reason": "quotaExceeded"}]}})

    with pytest.raises(ProviderError) as e:
        await YouTube().call(req("search", "cats"), ctx_for(handler))
    assert e.value.kind == "quota_exhausted"
