from __future__ import annotations

import multiprocessing as mp
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from freescraperapi.providers.base import Limit
from freescraperapi.quota.ledger import BucketSpec, Denied, Ledger, Reservation
from freescraperapi.quota.periods import window

NOW = datetime(2026, 12, 2, 12, tzinfo=UTC)
D = Decimal


def bucket(cap: int, limit_id: str = "credits", start: datetime = datetime(2026, 12, 1, tzinfo=UTC)) -> BucketSpec:
    return BucketSpec("firecrawl", limit_id, D(cap), start, start + timedelta(days=31))


def test_reserve_is_all_or_nothing_across_buckets(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "s.db")
    credits, rpm = bucket(10), bucket(1, "rpm")
    first = ledger.reserve("r1", [(credits, D(2)), (rpm, D(1))], NOW)
    assert isinstance(first, Reservation)
    denied = ledger.reserve("r2", [(credits, D(2)), (rpm, D(1))], NOW)
    assert isinstance(denied, Denied) and denied.bucket == rpm.key
    assert ledger.state(credits).remaining == D(8)


def test_settle_release_uncertain(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "s.db")
    b = bucket(10)
    a = ledger.reserve("r1", [(b, D(4))], NOW)
    c = ledger.reserve("r2", [(b, D(4))], NOW)
    assert isinstance(ledger.reserve("r3", [(b, D(4))], NOW), Denied)
    ledger.settle(a, {b.key: D(1)})
    ledger.release(c)
    assert ledger.state(b).remaining == D(9)
    u = ledger.reserve("r4", [(b, D(3))], NOW)
    ledger.mark_uncertain(u)
    assert ledger.state(b).remaining == D(6)


def test_observe_overrides_estimate_and_clears_uncertain(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "s.db")
    b = bucket(1000)
    u = ledger.reserve("r1", [(b, D(5))], NOW)
    ledger.mark_uncertain(u)
    held = ledger.reserve("r2", [(b, D(5))], NOW)
    ledger.observe(b, D(100), NOW)
    assert ledger.state(b).remaining == D(95)
    ledger.settle(held, {b.key: D(5)})
    assert ledger.state(b).remaining == D(95)


def test_stale_held_reservation_becomes_uncertain(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "s.db")
    b = bucket(10)
    ledger.reserve("r1", [(b, D(3))], NOW)
    assert ledger.reap(NOW + timedelta(hours=1)) == 1
    assert ledger.state(b).remaining == D(7) and ledger.state(b).reserved == 0


def test_settle_after_reap_corrects_the_uncertain_charge(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path / "s.db")
    b = bucket(10)
    res = ledger.reserve("r1", [(b, D(3))], NOW)
    ledger.reap(NOW + timedelta(hours=1))
    ledger.settle(res, {b.key: D(1)})
    ledger.settle(res, {b.key: D(1)})
    assert ledger.state(b).remaining == D(9)


def test_anniversary_from_the_31st_never_leaves_a_gap() -> None:
    limit = Limit("c", "credit", D(1), "month", "anniversary")
    anchor = datetime(2026, 1, 31, tzinfo=UTC)
    day = datetime(2027, 2, 1, tzinfo=UTC)
    while day < datetime(2027, 6, 1, tzinfo=UTC):
        start, end = window(limit, day, anchor)
        assert start <= day < end, day
        day += timedelta(hours=7)


def test_windows() -> None:
    monthly = Limit("c", "credit", D(1), "month")
    assert window(monthly, NOW)[0] == datetime(2026, 12, 1, tzinfo=UTC)
    anniversary = Limit("c", "credit", D(1), "month", "anniversary")
    anchor = datetime(2026, 1, 31, 6, tzinfo=UTC)
    start, end = window(anniversary, datetime(2027, 2, 15, tzinfo=UTC), anchor)
    assert start == datetime(2027, 1, 31, 6, tzinfo=UTC) and end == datetime(2027, 2, 28, 6, tzinfo=UTC)
    daily_pt = Limit("u", "unit", D(1), "day", "pacific")
    start, end = window(daily_pt, NOW)
    assert start == datetime(2026, 12, 2, 8, tzinfo=UTC) and end == datetime(2026, 12, 3, 8, tzinfo=UTC)
    assert window(Limit("o", "credit", D(1), "once"), NOW)[1].year == 9999


def _worker(path: str, tries: int, out: mp.Queue) -> None:
    ledger = Ledger(path)
    granted = sum(isinstance(ledger.reserve(f"w{i}", [(bucket(100), D(1))], NOW), Reservation) for i in range(tries))
    ledger.close()
    out.put(granted)


def test_concurrent_processes_never_over_reserve(tmp_path: Path) -> None:
    path = str(tmp_path / "s.db")
    Ledger(path).close()
    ctx = mp.get_context("spawn")
    out: mp.Queue = ctx.Queue()
    procs = [ctx.Process(target=_worker, args=(path, 25, out)) for _ in range(8)]
    for p in procs:
        p.start()
    for p in procs:
        p.join(60)
        assert p.exitcode == 0
    assert sum(out.get() for _ in procs) == 100
    assert Ledger(path).state(bucket(100)).remaining == 0
