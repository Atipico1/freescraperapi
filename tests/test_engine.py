from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from freescraperapi.config import Config, ProviderPrefs
from freescraperapi.engine import Engine
from freescraperapi.providers.base import (
    CallContext, Cost, Limit, Provider, ProviderError, ProviderReply, ProviderSpec, Request, one,
)
from freescraperapi.types import RoutePolicy, SearchData, SearchHit, SearchRequest, SocialData, SocialItem, SocialRequest

pytestmark = pytest.mark.anyio
D = Decimal


def search_provider(pid: str, cap: int, quality: float, *, fail: str | None = None, hits: int = 1,
                    unit_usd: str | None = None, spend: str = "free", period: str = "month") -> Provider:
    class Fake(Provider):
        spec = ProviderSpec(
            id=pid, name=pid, tasks=frozenset({"search", "social"}), needs_key=False,
            limits=(Limit("credits", "credit", D(cap), period, spend=spend,
                          unit_usd=D(unit_usd) if unit_usd else None),
                    Limit("rpm", "request", D(100), "minute")),
            quality={"search": quality, "social": quality},
            social=frozenset({("bluesky", "posts")}),
        )
        calls = 0

        def estimate(self, req: Request) -> list[Cost]:
            return [*one("credits", 2), *one("rpm")]

        async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
            type(self).calls += 1
            if fail:
                raise ProviderError(fail, "boom", charged=False)
            if isinstance(req, SocialRequest):
                return ProviderReply(SocialData(platform="bluesky", operation="posts",
                                                items=[SocialItem(kind="post", id=ctx.cursor or "first")]),
                                     next_cursor="page2")
            return ProviderReply(SearchData(hits=[SearchHit(title=pid, url=f"https://{pid}.com")] * hits),
                                 cost=one("credits", 1))
    return Fake()


def engine(tmp_path: Path, *providers: Provider, **cfg) -> Engine:
    return Engine(Config(home=tmp_path, **cfg), providers={p.spec.id: p for p in providers})


async def test_picks_best_and_charges_real_cost(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("good", 100, 0.9), search_provider("meh", 100, 0.5))
    env = await eng.search("q", RoutePolicy(use_cache=False))
    assert env.ok and env.meta.provider == "good"
    assert [u.amount for u in env.meta.usage] == [D(1)]
    good = next(r for r in eng.quota() if r.provider == "good" and r.limit_id == "credits")
    assert good.remaining == D(99) and good.reserved == 0


async def test_falls_back_on_quota_exhausted_and_blocks_that_bucket(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("dry", 100, 0.9, fail="quota_exhausted"), search_provider("wet", 100, 0.5))
    env = await eng.search("q", RoutePolicy(use_cache=False))
    assert env.ok and env.meta.provider == "wet"
    assert [a.outcome for a in env.meta.attempts] == ["quota_exhausted", "ok"]
    dry = next(c for c in eng.route(SearchRequest(query="q")) if c.provider == "dry")
    assert not dry.eligible and "quota" in dry.reason


async def test_rate_limited_provider_cools_down(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("hot", 100, 0.9, fail="rate_limited"), search_provider("cool", 100, 0.5))
    assert (await eng.search("q", RoutePolicy(use_cache=False))).meta.provider == "cool"
    hot = next(c for c in eng.route(SearchRequest(query="q")) if c.provider == "hot")
    assert "cooling down" in hot.reason


async def test_never_exceeds_free_cap(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("tiny", 3, 0.9))
    results = [await eng.search(q, RoutePolicy(use_cache=False)) for q in "abc"]
    assert [r.ok for r in results] == [True, True, False]
    assert results[2].error.code == "no_route"


async def test_paid_requires_policy_and_budget(tmp_path: Path) -> None:
    paid = search_provider("paid", 10**9, 0.9, unit_usd="0.01", spend="paid")
    eng = engine(tmp_path, paid, paid_usd_per_month=D("0.05"))
    assert (await eng.search("q", RoutePolicy(use_cache=False))).error.code == "no_route"
    env = await eng.search("q", RoutePolicy(use_cache=False, spend="allow_paid"))
    assert env.ok and env.meta.cost_usd == D("0.01")
    budget = next(r for r in eng.quota() if r.provider == "budget")
    assert budget.used == D("0.01")


async def test_not_found_stops_without_fallback(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("a", 100, 0.9, fail="not_found"), search_provider("b", 100, 0.5))
    env = await eng.search("q", RoutePolicy(use_cache=False))
    assert env.error.code == "not_found" and len(env.meta.attempts) == 1


async def test_empty_result_falls_through(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("blank", 100, 0.9, hits=0), search_provider("full", 100, 0.5))
    env = await eng.search("q", RoutePolicy(use_cache=False))
    assert env.meta.provider == "full" and [a.outcome for a in env.meta.attempts] == ["empty", "ok"]


async def test_cache_hit_spends_nothing(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("c", 100, 0.9))
    await eng.search("same")
    env = await eng.search("same")
    assert env.meta.cached
    assert next(r for r in eng.quota() if r.limit_id == "credits").used == D(1)


async def test_social_cursor_pins_issuing_provider(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("one", 100, 0.9), search_provider("two", 100, 0.95))
    first = await eng.social("bluesky", "posts", "alice", RoutePolicy(use_cache=False, deny=["two"]))
    assert first.meta.provider == "one"
    nxt = await eng.social("bluesky", "posts", "alice", RoutePolicy(use_cache=False), cursor=first.data.next_cursor)
    assert nxt.meta.provider == "one" and nxt.data.items[0].id == "page2"


async def test_disabled_provider_and_explain(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("off", 100, 0.9), search_provider("on", 100, 0.5),
                 providers={"off": ProviderPrefs(enabled=False)})
    env = await eng.search("q", RoutePolicy(use_cache=False, explain=True))
    assert env.meta.provider == "on"
    assert {c.provider: c.reason for c in env.meta.plan}["off"] == "disabled in config"


async def test_blocks_private_targets(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("x", 100, 0.9))
    env = await eng.extract("http://127.0.0.1:8080/admin")
    assert env.error.code == "blocked_target"


async def test_balanced_prefers_expiring_free_quota(tmp_path: Path) -> None:
    daily = search_provider("daily", 100, 0.8, period="day")
    once = search_provider("once", 100, 0.8, period="once")
    eng = engine(tmp_path, daily, once)
    ranked = [c.provider for c in eng.route(SearchRequest(query="q")) if c.eligible]
    assert ranked[0] == "daily"


async def test_quota_exhausted_cools_down_until_reset_and_keeps_other_buckets(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("dry", 100, 0.9, fail="quota_exhausted"))
    await eng.search("q", RoutePolicy(use_cache=False))
    row = next(r for r in eng.quota() if r.provider == "dry" and r.limit_id == "credits")
    assert row.remaining == D(100)
    assert "quota exhausted" in eng.route(SearchRequest(query="q"))[0].reason


async def test_cached_answer_respects_policy(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("a", 100, 0.9), search_provider("b", 100, 0.5))
    await eng.search("same")
    env = await eng.search("same", RoutePolicy(deny=["a"]))
    assert not env.meta.cached and env.meta.provider == "b"


async def test_forged_cursor_is_invalid_input(tmp_path: Path) -> None:
    eng = engine(tmp_path, search_provider("a", 100, 0.9))
    env = await eng.social("bluesky", "posts", "x", cursor="not-a-cursor")
    assert env.error.code == "invalid_input"


async def test_slow_provider_hits_deadline_and_stays_uncertain(tmp_path: Path) -> None:
    import anyio

    class Slow(Provider):
        spec = ProviderSpec(id="slow", name="slow", tasks=frozenset({"search"}), needs_key=False,
                            limits=(Limit("credits", "credit", D(10), "month"),))

        def estimate(self, req: Request) -> list[Cost]:
            return one("credits", 2)

        async def call(self, req: Request, ctx: CallContext) -> ProviderReply:
            await anyio.sleep(5)
            raise AssertionError("unreachable")

    eng = engine(tmp_path, Slow())
    env = await eng.search("q", RoutePolicy(use_cache=False, deadline_ms=1000))
    assert env.meta.attempts[0].outcome == "uncertain"
    row = next(r for r in eng.quota() if r.provider == "slow")
    assert row.used == D(2) and row.reserved == 0
