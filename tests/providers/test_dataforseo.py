import base64
from decimal import Decimal

import pytest

from freescraperapi.providers.base import ProviderError
from freescraperapi.providers.dataforseo import DataForSeo
from freescraperapi.testing import body_of, ctx_for, respond
from freescraperapi.types import SearchRequest

pytestmark = pytest.mark.anyio


def serp(items: list[dict], cost: float = 0.002) -> dict:
    return {"status_code": 20000, "cost": cost, "tasks": [
        {"status_code": 20000, "cost": cost, "result": [{"keyword": "q", "items": items}]},
    ]}


async def test_search_request_filters_organic_and_reports_cost() -> None:
    h = respond(200, serp([
        {"type": "paid", "title": "Ad", "url": "https://ad.com"},
        {"type": "organic", "rank_absolute": 2, "title": "T", "url": "https://a.com", "description": "d",
         "timestamp": "2026-11-01 10:00:00 +00:00"},
    ]))
    reply = await DataForSeo().call(SearchRequest(query="q", limit=10, country="KR", freshness="day"), ctx_for(h, api_key="me@x.com:pw"))
    assert [x.url for x in reply.data.hits] == ["https://a.com"]
    assert reply.data.hits[0].snippet == "d" and reply.data.hits[0].published_at.year == 2026
    assert reply.cost[0].amount == Decimal("0.002")
    req = h.calls[0]
    assert req.url == "https://api.dataforseo.com/v3/serp/google/organic/live/regular"
    assert req.headers["authorization"] == "Basic " + base64.b64encode(b"me@x.com:pw").decode()
    task = body_of(req)[0]
    assert task["keyword"] == "q" and task["location_code"] == 2410 and task["language_code"] == "ko"
    assert task["depth"] == 10 and task["search_param"] == "&tbs=qdr:d"


async def test_task_level_insufficient_balance_is_quota_exhausted() -> None:
    body = {"status_code": 20000, "tasks": [{"status_code": 40200, "status_message": "Payment Required."}]}
    with pytest.raises(ProviderError) as e:
        await DataForSeo().call(SearchRequest(query="q"), ctx_for(respond(200, body)))
    assert e.value.kind == "quota_exhausted"


async def test_auth_failure() -> None:
    with pytest.raises(ProviderError) as e:
        await DataForSeo().call(SearchRequest(query="q"), ctx_for(respond(401, {"status_code": 40100})))
    assert e.value.kind == "auth"


def test_estimate_and_unmapped_country() -> None:
    assert DataForSeo().estimate(SearchRequest(query="q", limit=25))[0].amount == Decimal("0.006")
    assert not DataForSeo().supports(SearchRequest(query="q", country="ZZ")).ok


async def test_fetch_quota_reads_balance() -> None:
    body = {"status_code": 20000, "tasks": [{"status_code": 20000, "result": [{"money": {"balance": 0.87}}]}]}
    h = respond(200, body)
    snap = await DataForSeo().fetch_quota(ctx_for(h, api_key="a:b"))
    assert snap.remaining["usd"] == Decimal("0.87")
    assert h.calls[0].url == "https://api.dataforseo.com/v3/appendix/user_data"
