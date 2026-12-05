from __future__ import annotations

import base64
from datetime import datetime
from decimal import Decimal

from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, QuotaSnapshot,
    Request, Support, request_json,
)
from freescraperapi.types import SearchData, SearchHit, SearchRequest

API = "https://api.dataforseo.com/v3"
_PAGE_USD = Decimal("0.002")
_TBS = {"day": "qdr:d", "week": "qdr:w", "month": "qdr:m", "year": "qdr:y"}
# country -> (Google location_code, language_code)
_LOCALES = {
    "US": (2840, "en"), "GB": (2826, "en"), "CA": (2124, "en"), "AU": (2036, "en"),
    "DE": (2276, "de"), "FR": (2250, "fr"), "ES": (2724, "es"), "IT": (2380, "it"),
    "NL": (2528, "nl"), "BR": (2076, "pt"), "MX": (2484, "es"), "IN": (2356, "en"),
    "JP": (2392, "ja"), "KR": (2410, "ko"), "SG": (2702, "en"),
}


def _auth(ctx: CallContext) -> dict[str, str]:
    key = ctx.api_key or ""
    token = base64.b64encode(key.encode()).decode() if ":" in key else key
    return {"Authorization": f"Basic {token}"}


def _when(value: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace(" +00:00", "+00:00")) if value else None
    except (ValueError, AttributeError):
        return None


def _task_error(code: int, message: str) -> ProviderError:
    if code in (40101, 40102, 40103) or 40100 <= code < 40200:
        return ProviderError("auth", f"{code} {message}", charged=False)
    if code == 40202:
        return ProviderError("rate_limited", f"{code} {message}", charged=False)
    if 40200 <= code < 40300:
        return ProviderError("quota_exhausted", f"{code} {message}", charged=False)
    if code == 40400:
        return ProviderError("not_found", f"{code} {message}", charged=False)
    if 40000 <= code < 40100 or 40500 <= code < 40600:
        return ProviderError("invalid", f"{code} {message}", charged=False)
    return ProviderError("transient", f"{code} {message}", charged=None)


class DataForSeo(Provider):
    """api_key is `login:password` (or an already base64-encoded Basic token)."""

    spec = ProviderSpec(
        id="dataforseo",
        name="DataForSEO",
        tasks=frozenset({"search"}),
        limits=(Limit("usd", "usd", Decimal(1), "once", spend="signup_credit", unit_usd=Decimal(1)),),
        key_env=("DATAFORSEO_AUTH",),
        quality={"search": 0.9},
        signup_url="https://app.dataforseo.com/register",
        key_url="https://app.dataforseo.com/api-access",
        docs_url="https://docs.dataforseo.com/v3/serp/google/organic/live/regular",
    )

    def supports(self, req: Request) -> Support:
        sup = super().supports(req)
        if sup.ok and isinstance(req, SearchRequest) and (req.country or "US").upper() not in _LOCALES:
            return Support(False, f"country {req.country} not mapped")
        return sup

    def estimate(self, req: Request) -> list[Cost]:
        assert isinstance(req, SearchRequest)
        return [Cost("usd", _PAGE_USD * -(-req.limit // 10))]

    async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
        assert isinstance(req, SearchRequest)
        location, language = _LOCALES[(req.country or "US").upper()]
        task: dict = {
            "keyword": req.query, "location_code": location, "language_code": language, "depth": req.limit,
        }
        if req.freshness:
            task["search_param"] = f"&tbs={_TBS[req.freshness]}"
        body = await request_json(
            ctx, "POST", f"{API}/serp/google/organic/live/regular", headers=_auth(ctx), json=[task],
        )
        if body.get("status_code") != 20000:
            raise _task_error(int(body.get("status_code") or 0), str(body.get("status_message", "")))
        tasks = body.get("tasks") or []
        if not tasks:
            raise ProviderError("transient", "no tasks in response", charged=None)
        t = tasks[0]
        if t.get("status_code") != 20000:
            raise _task_error(int(t.get("status_code") or 0), str(t.get("status_message", "")))
        items = ((t.get("result") or [{}])[0].get("items")) or []
        hits = [
            SearchHit(
                title=i.get("title") or i["url"], url=i["url"], snippet=i.get("description"),
                published_at=_when(i.get("timestamp")),
            )
            for i in items if i.get("type") == "organic" and i.get("url")
        ]
        cost = [Cost("usd", Decimal(str(t["cost"])))] if t.get("cost") is not None else None
        return ProviderReply(SearchData(hits=hits[: req.limit]), cost=cost)

    async def fetch_quota(self, ctx: CallContext) -> QuotaSnapshot | None:
        body = await request_json(ctx, "GET", f"{API}/appendix/user_data", headers=_auth(ctx))
        try:
            balance = body["tasks"][0]["result"][0]["money"]["balance"]
        except (KeyError, IndexError, TypeError):
            return None
        return QuotaSnapshot(remaining={"usd": Decimal(str(balance))})
