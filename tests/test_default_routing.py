"""What free-only routing leaves out by default."""

from decimal import Decimal
from pathlib import Path

import pytest

from freescraperapi import registry
from freescraperapi.config import Config
from freescraperapi.engine import Engine
from freescraperapi.providers.brightdata import BrightData
from freescraperapi.providers.monocrawl import Monocrawl
from freescraperapi.testing import ctx_for, respond
from freescraperapi.types import ExtractRequest, RoutePolicy, SearchRequest, SocialRequest

pytestmark = pytest.mark.anyio

REQ = SearchRequest(query="q")


def route(tmp_path: Path, monkeypatch, pid: str, **policy):
    monkeypatch.setenv(f"FSA_{pid.upper()}_API_KEY", "k")
    eng = Engine(Config(home=tmp_path), providers={pid: registry.load()[pid]})
    return eng, eng.route(REQ, RoutePolicy(**policy))[0]


@pytest.mark.parametrize("policy", [{}, {"provider": "monocrawl"}, {"spend": "allow_paid"}])
def test_retired_provider_is_never_routed(tmp_path: Path, monkeypatch, policy) -> None:
    eng, choice = route(tmp_path, monkeypatch, "monocrawl", **policy)
    assert not choice.eligible and "shut down" in choice.reason
    assert eng.status()[0].enabled is False
    assert Monocrawl.spec.retired


async def test_retired_provider_is_not_asked_for_quota(tmp_path: Path, monkeypatch) -> None:
    eng, _ = route(tmp_path, monkeypatch, "monocrawl")
    assert await eng.sync_quota() == {}


@pytest.mark.parametrize(("spend", "eligible"), [
    ("free_only", False), ("allow_signup_credit", False), ("allow_paid", True),
])
@pytest.mark.parametrize("pid", ["brightdata", "api_direct", "hyperbrowser", "oxylabs"])
def test_unknown_overage_needs_allow_paid(tmp_path: Path, monkeypatch, pid: str, spend: str, eligible: bool) -> None:
    monkeypatch.setenv(f"FSA_{pid.upper()}_API_KEY", "k")
    spec = registry.load()[pid].spec
    assert spec.overage == "unknown"
    request = {
        "brightdata": REQ,
        "api_direct": SocialRequest(platform="instagram", operation="profile", target="nasa"),
        "hyperbrowser": ExtractRequest(url="https://a.com"),
        "oxylabs": REQ,
    }[pid]
    eng = Engine(Config(home=tmp_path), providers={pid: registry.load()[pid]})
    choice = eng.route(request, RoutePolicy(spend=spend))[0]
    assert choice.eligible is eligible
    if not eligible:
        assert "overage" in choice.reason


async def test_brightdata_search_uses_the_account_serp_zone(monkeypatch) -> None:
    monkeypatch.delenv("BRIGHTDATA_SERP_ZONE", raising=False)
    h = respond(200, {"organic": []})
    await BrightData().call(REQ, ctx_for(h))
    assert b'"mcp_serp"' in h.calls[0].content.replace(b" ", b"")
