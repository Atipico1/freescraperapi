from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, one, request_json,
)
from freescraperapi.types import SocialData, SocialItem, SocialRequest

ROOT = "https://api.sociavault.com/v1"

Parse = Callable[[dict[str, Any], SocialRequest], tuple[list[SocialItem], str | None]]


def _dt(value: Any) -> datetime | None:
    if value in (None, "", 0):
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, UTC)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def metrics(**kw: Any) -> dict[str, float]:
    return {k: float(v) for k, v in kw.items() if isinstance(v, int | float) and not isinstance(v, bool)}


def urls(*vals: Any) -> list[str]:
    return [v for v in vals if isinstance(v, str) and v]


def aweme_item(a: dict[str, Any]) -> SocialItem:
    """TikTok app-style video object (`aweme`), also returned by EnsembleData."""
    s = a.get("statistics") or {}
    name = (a.get("author") or {}).get("unique_id")
    aid = a.get("aweme_id")
    video = a.get("video") or {}
    cover = (video.get("dynamic_cover") or video.get("cover") or {}).get("url_list") or []
    return SocialItem(
        kind="post", id=str(aid) if aid else None,
        url=a.get("share_url") or (f"https://www.tiktok.com/@{name}/video/{aid}" if name and aid else None),
        author=name, text=a.get("desc"), created_at=_dt(a.get("create_time")),
        metrics=metrics(
            views=s.get("play_count"), likes=s.get("digg_count"), comments=s.get("comment_count"),
            shares=s.get("share_count"), saves=s.get("collect_count"),
        ),
        media=urls(*cover[:1]),
    )


def _tt_profile(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    u, s = d.get("user") or {}, d.get("stats") or {}
    if not u:
        raise ProviderError("not_found", "no such TikTok user", charged=True)
    name = u.get("uniqueId")
    return [SocialItem(
        kind="profile", id=u.get("id"), url=f"https://www.tiktok.com/@{name}" if name else None, author=name,
        text=u.get("signature"), created_at=_dt(u.get("createTime")),
        metrics=metrics(followers=s.get("followerCount"), following=s.get("followingCount"),
                        likes=s.get("heartCount"), posts=s.get("videoCount")),
        media=urls(u.get("avatarLarger")),
        extra={k: u[k] for k in ("nickname", "verified", "secUid") if u.get(k) is not None},
    )], None


def _tt_videos(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    nxt = str(d["max_cursor"]) if d.get("has_more") in (1, True) and d.get("max_cursor") else None
    return [aweme_item(a) for a in d.get("aweme_list") or []], nxt


def _tt_video(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    detail = d.get("aweme_detail")
    if not detail:
        raise ProviderError("not_found", "no such TikTok video", charged=True)
    return [aweme_item(detail)], None


def _tt_comments(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    items = [SocialItem(
        kind="comment", id=c.get("cid"), author=(c.get("user") or {}).get("unique_id"), text=c.get("text"),
        created_at=_dt(c.get("create_time")),
        metrics=metrics(likes=c.get("digg_count"), replies=c.get("reply_comment_total")),
    ) for c in d.get("comments") or []]
    return items, str(d["cursor"]) if d.get("has_more") in (1, True) and d.get("cursor") is not None else None


def _tt_search(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    items = [aweme_item(e["aweme_info"]) for e in d.get("search_item_list") or [] if e.get("aweme_info")]
    return items, str(d["cursor"]) if d.get("cursor") not in (None, "") and items else None


_CUE = re.compile(r"(\d+):(\d\d):(\d\d)[.,](\d+)\s*-->\s*(\d+):(\d\d):(\d\d)[.,](\d+)")


def _secs(h: str, m: str, s: str, frac: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + float(f"0.{frac}")


def parse_vtt(text: str) -> list[SocialItem]:
    items: list[SocialItem] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        m = _CUE.search(lines[i])
        i += 1
        if not m:
            continue
        start, end = _secs(*m.group(1, 2, 3, 4)), _secs(*m.group(5, 6, 7, 8))
        body: list[str] = []
        while i < len(lines) and lines[i].strip():
            body.append(lines[i].strip())
            i += 1
        items.append(SocialItem(
            kind="transcript_segment", text=" ".join(body),
            extra={"start": start, "duration": round(end - start, 3)},
        ))
    return items


def _tt_transcript(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    items = parse_vtt(d.get("transcript") or "")
    if not items:
        raise ProviderError("not_found", "no transcript available", charged=True)
    return items, None


def _ig_profile(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    u = ((d.get("data") or d).get("user")) or {}
    if not u:
        raise ProviderError("not_found", "no such Instagram user", charged=True)
    name = u.get("username")
    return [SocialItem(
        kind="profile", id=u.get("id"), url=f"https://www.instagram.com/{name}/" if name else None, author=name,
        text=u.get("biography"),
        metrics=metrics(followers=(u.get("edge_followed_by") or {}).get("count"),
                        following=(u.get("edge_follow") or {}).get("count"),
                        posts=(u.get("edge_owner_to_timeline_media") or {}).get("count")),
        media=urls(u.get("profile_pic_url_hd") or u.get("profile_pic_url")),
        extra={k: u[k] for k in ("full_name", "is_verified", "is_private", "external_url") if u.get(k) is not None},
    )], None


def _ig_posts(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    owner = (d.get("user") or {}).get("username")
    items = []
    for p in d.get("items") or []:
        code = p.get("code")
        cands = (p.get("image_versions2") or {}).get("candidates") or []
        caption = p.get("caption")
        items.append(SocialItem(
            kind="post", id=str(p.get("pk") or p.get("id") or "") or None,
            url=f"https://www.instagram.com/p/{code}/" if code else None,
            author=(p.get("user") or {}).get("username") or owner,
            text=caption.get("text") if isinstance(caption, dict) else caption, created_at=_dt(p.get("taken_at")),
            metrics=metrics(likes=p.get("like_count"), comments=p.get("comment_count"), views=p.get("play_count")),
            media=urls(*(c.get("url") for c in cands[:1])),
            extra={"code": code} if code else {},
        ))
    return items, (d.get("next_max_id") or None) if d.get("more_available") else None


def _ig_comments(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    items = [SocialItem(
        kind="comment", id=str(c.get("id")) if c.get("id") else None, author=(c.get("user") or {}).get("username"),
        text=c.get("text"), created_at=_dt(c.get("created_at")),
    ) for c in d.get("comments") or []]
    return items, str(d["cursor"]) if d.get("cursor") not in (None, "") and items else None


def _yt_video(v: dict[str, Any]) -> SocialItem:
    channel = v.get("channel") or {}
    return SocialItem(
        kind="post", id=v.get("id"), url=v.get("url"), author=channel.get("handle") or channel.get("title"),
        text=v.get("title"), created_at=_dt(v.get("publishDate") or v.get("publishedTime")),
        metrics=metrics(views=v.get("viewCountInt"), likes=v.get("likeCountInt"), comments=v.get("commentCountInt")),
        media=urls(v.get("thumbnail")),
        extra={k: v[k] for k in ("lengthSeconds", "durationMs", "description") if v.get(k) is not None},
    )


def _yt_list(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    return [_yt_video(v) for v in d.get("videos") or []], d.get("continuationToken") or None


def _yt_one(d: dict[str, Any], _: SocialRequest) -> tuple[list[SocialItem], str | None]:
    if not d.get("id"):
        raise ProviderError("not_found", "no such YouTube video", charged=True)
    return [_yt_video(d)], None


def _handle(target: str) -> str:
    m = re.search(r"(?:tiktok|instagram|youtube)\.com/@?([^/?#]+)", target)
    return (m.group(1) if m else target).lstrip("@").strip("/")


def _tt_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.tiktok.com/@/video/{target}"


def _yt_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.youtube.com/watch?v={target}"


def _ig_url(target: str) -> str:
    return target if target.startswith("http") else f"https://www.instagram.com/p/{target}/"


Endpoint = tuple[str, Callable[[SocialRequest, str | None], dict[str, Any]], Parse]

ENDPOINTS: dict[tuple[str, str], Endpoint] = {
    ("tiktok", "profile"): ("tiktok/profile", lambda r, c: {"handle": _handle(r.target)}, _tt_profile),
    ("tiktok", "posts"): ("tiktok/videos", lambda r, c: {"handle": _handle(r.target), "max_cursor": c}, _tt_videos),
    ("tiktok", "post"): ("tiktok/video-info", lambda r, c: {"url": _tt_url(r.target)}, _tt_video),
    ("tiktok", "comments"): ("tiktok/comments", lambda r, c: {"url": _tt_url(r.target), "cursor": c}, _tt_comments),
    ("tiktok", "search"): ("tiktok/search/keyword", lambda r, c: {"query": r.target, "cursor": c}, _tt_search),
    ("tiktok", "transcript"): ("tiktok/transcript", lambda r, c: {"url": _tt_url(r.target), "language": r.lang}, _tt_transcript),
    ("instagram", "profile"): ("instagram/profile", lambda r, c: {"handle": _handle(r.target)}, _ig_profile),
    ("instagram", "posts"): ("instagram/posts", lambda r, c: {"handle": _handle(r.target), "next_max_id": c}, _ig_posts),
    ("instagram", "comments"): ("instagram/comments", lambda r, c: {"url": _ig_url(r.target), "cursor": c}, _ig_comments),
    ("youtube", "posts"): ("youtube/channel-videos", lambda r, c: {"handle": _handle(r.target), "continuationToken": c}, _yt_list),
    ("youtube", "post"): ("youtube/video", lambda r, c: {"url": _yt_url(r.target), "language": r.lang}, _yt_one),
    ("youtube", "search"): ("youtube/search", lambda r, c: {"query": r.target, "continuationToken": c}, _yt_list),
}


class SociaVault(Provider):
    spec = ProviderSpec(
        id="sociavault",
        name="SociaVault",
        tasks=frozenset({"social"}),
        limits=(Limit("credits", "credit", Decimal(50), "once", spend="signup_credit", unit_usd=Decimal("0.00483")),),
        key_env=("SOCIAVAULT_API_KEY",),
        overage="blocked",
        quality={"social": 0.8},
        social=frozenset(ENDPOINTS),
        signup_url="https://sociavault.com/signup",
        key_url="https://sociavault.com/dashboard",
        docs_url="https://docs.sociavault.com",
        verified=True,
    )

    def estimate(self, req: Request) -> list[Cost]:
        return one("credits")

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SocialRequest)
        path, build, parse = ENDPOINTS[(req.platform, req.operation)]
        body = await request_json(ctx, "GET", f"{ROOT}/scrape/{path}", headers={"X-API-Key": ctx.api_key or ""},
                                  params=build(req, ctx.cursor))
        if isinstance(body, dict) and body.get("success") is False:
            msg = str(body.get("error") or body.get("message") or "")[:200]
            low = msg.lower()
            kind = "not_found" if "not found" in low else "quota_exhausted" if "credit" in low else "transient"
            raise ProviderError(kind, msg, charged=False)  # type: ignore[arg-type]
        items, nxt = parse((body.get("data") or {}) if isinstance(body, dict) else {}, req)
        data = SocialData(platform=req.platform, operation=req.operation, items=items[: req.limit], next_cursor=nxt)
        return ProviderReply(data, next_cursor=nxt)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot:
        body = await request_json(ctx, "GET", f"{ROOT}/credits", headers={"X-API-Key": ctx.api_key or ""})
        return QuotaSnapshot(remaining={"credits": Decimal(str(body.get("credits", 0)))})
