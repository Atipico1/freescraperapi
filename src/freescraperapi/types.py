from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, HttpUrl

Task = Literal["extract", "search", "social"]
Unit = Literal["request", "credit", "usd", "record", "second", "unit"]

Platform = Literal[
    "instagram", "tiktok", "youtube", "x", "threads", "reddit", "linkedin",
    "facebook", "bluesky", "google_maps",
]
SocialOp = Literal["profile", "posts", "post", "comments", "search", "transcript"]


class ExtractRequest(BaseModel):
    task: Literal["extract"] = "extract"
    url: HttpUrl
    format: Literal["markdown", "text", "html"] = "markdown"
    render_js: bool = False


class SearchRequest(BaseModel):
    task: Literal["search"] = "search"
    query: str = Field(min_length=1)
    limit: int = Field(10, ge=1, le=50)
    country: str | None = Field(None, min_length=2, max_length=2)
    freshness: Literal["day", "week", "month", "year"] | None = None


class SocialRequest(BaseModel):
    """`target` is a handle for profile/posts, a URL or id for post/comments/transcript,
    and a query for search."""

    task: Literal["social"] = "social"
    platform: Platform
    operation: SocialOp
    target: str = Field(min_length=1)
    limit: int = Field(20, ge=1, le=100)
    cursor: str | None = None
    lang: str | None = None


Request = Annotated[ExtractRequest | SearchRequest | SocialRequest, Field(discriminator="task")]

Strategy = Literal["balanced", "cheapest", "quality", "fastest"]
Spend = Literal["free_only", "allow_signup_credit", "allow_paid"]


class RoutePolicy(BaseModel):
    provider: str | None = None
    allow: list[str] | None = None
    deny: list[str] = []
    strategy: Strategy = "balanced"
    spend: Spend = "free_only"
    max_cost_usd: Decimal | None = None
    deadline_ms: int = Field(45_000, ge=1_000, le=600_000)
    max_attempts: int = Field(3, ge=1, le=10)
    use_cache: bool = True
    explain: bool = False


class ExtractData(BaseModel):
    url: str
    title: str | None = None
    content: str
    format: str


class SearchHit(BaseModel):
    title: str
    url: str
    snippet: str | None = None
    published_at: datetime | None = None


class SearchData(BaseModel):
    hits: list[SearchHit]


class SocialItem(BaseModel):
    kind: Literal["profile", "post", "comment", "transcript_segment", "place"]
    id: str | None = None
    url: str | None = None
    author: str | None = None
    text: str | None = None
    created_at: datetime | None = None
    metrics: dict[str, float] = {}
    media: list[str] = []
    extra: dict[str, Any] = {}


class SocialData(BaseModel):
    platform: Platform
    operation: SocialOp
    items: list[SocialItem]
    next_cursor: str | None = None


Data = ExtractData | SearchData | SocialData


class Usage(BaseModel):
    provider: str
    limit_id: str
    bucket: str
    amount: Decimal
    unit: Unit
    spend: Literal["free", "signup_credit", "paid"]


Outcome = Literal[
    "ok", "quota_exhausted", "rate_limited", "transient", "empty",
    "not_found", "invalid", "auth", "uncertain", "skipped",
]


class Attempt(BaseModel):
    provider: str
    outcome: Outcome
    ms: int
    detail: str | None = None


class Candidate(BaseModel):
    provider: str
    eligible: bool
    score: float | None = None
    cost_usd: Decimal | None = None
    reason: str | None = None


class Meta(BaseModel):
    request_id: str
    provider: str | None = None
    usage: list[Usage] = []
    cost_usd: Decimal = Decimal(0)
    cached: bool = False
    attempts: list[Attempt] = []
    plan: list[Candidate] | None = None


ErrorCode = Literal[
    "invalid_input", "blocked_target", "not_found", "no_route",
    "all_failed", "deadline", "auth",
]


class ErrorBody(BaseModel):
    code: ErrorCode
    message: str


T = TypeVar("T", ExtractData, SearchData, SocialData)


class Envelope(BaseModel, Generic[T]):
    ok: bool
    data: T | None = None
    meta: Meta
    error: ErrorBody | None = None
