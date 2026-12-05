"""SQLite quota ledger.

A bucket is one provider limit for one window. Before a provider call the
router reserves the worst-case amount on every bucket the call touches, in one
BEGIN IMMEDIATE transaction, so processes sharing the state file never
over-commit. After the call each line is settled to the real charge, released,
or left counted as uncertain.
"""

from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS bucket (
  key          TEXT PRIMARY KEY,
  provider     TEXT NOT NULL,
  limit_id     TEXT NOT NULL,
  period_start TEXT NOT NULL,
  period_end   TEXT NOT NULL,
  cap          TEXT NOT NULL,
  used         TEXT NOT NULL DEFAULT '0',
  reserved     TEXT NOT NULL DEFAULT '0',
  observed_remaining TEXT,
  observed_at  TEXT
);
CREATE INDEX IF NOT EXISTS bucket_provider ON bucket(provider, limit_id, period_end);
CREATE TABLE IF NOT EXISTS reservation (
  id         TEXT NOT NULL,
  bucket     TEXT NOT NULL REFERENCES bucket(key),
  amount     TEXT NOT NULL,
  state      TEXT NOT NULL,
  request_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  settled_amount TEXT,
  PRIMARY KEY (id, bucket)
);
CREATE INDEX IF NOT EXISTS reservation_state ON reservation(state, created_at);
"""


@dataclass(frozen=True)
class BucketSpec:
    provider: str
    limit_id: str
    cap: Decimal
    start: datetime
    end: datetime

    @property
    def key(self) -> str:
        return f"{self.provider}/{self.limit_id}/{self.start.isoformat()}"


@dataclass(frozen=True)
class Line:
    bucket: str
    amount: Decimal


@dataclass(frozen=True)
class Reservation:
    id: str
    lines: tuple[Line, ...]


@dataclass(frozen=True)
class Denied:
    bucket: str
    remaining: Decimal
    requested: Decimal


@dataclass(frozen=True)
class BucketState:
    key: str
    provider: str
    limit_id: str
    start: datetime
    end: datetime
    cap: Decimal
    used: Decimal
    reserved: Decimal
    observed_at: datetime | None

    @property
    def remaining(self) -> Decimal:
        return self.cap - self.used - self.reserved


class Ledger:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def reserve(
        self, request_id: str, lines: list[tuple[BucketSpec, Decimal]], now: datetime
    ) -> Reservation | Denied:
        """All-or-nothing reservation across buckets."""
        merged: dict[str, tuple[BucketSpec, Decimal]] = {}
        for spec, amount in lines:
            prev = merged.get(spec.key)
            merged[spec.key] = (spec, amount + (prev[1] if prev else Decimal(0)))
        try:
            with self._tx():
                for spec, amount in merged.values():
                    self._ensure(spec)
                    remaining = self._remaining(spec.key)
                    if amount > remaining:
                        raise _Deny(Denied(spec.key, remaining, amount))
                res = Reservation(uuid.uuid4().hex, tuple(Line(s.key, a) for s, a in merged.values()))
                for line in res.lines:
                    self._add(line.bucket, "reserved", line.amount)
                    self._db.execute(
                        "INSERT INTO reservation(id, bucket, amount, state, request_id, created_at)"
                        " VALUES (?, ?, ?, 'held', ?, ?)",
                        (res.id, line.bucket, str(line.amount), request_id, now.isoformat()),
                    )
                return res
        except _Deny as deny:
            return deny.denied

    def settle(self, res: Reservation, actual: dict[str, Decimal]) -> None:
        """Charge each bucket its real amount; buckets missing from `actual` charge 0."""
        self._close(res, "settled", lambda line: actual.get(line.bucket, Decimal(0)))

    def release(self, res: Reservation) -> None:
        self._close(res, "released", lambda line: Decimal(0))

    def mark_uncertain(self, res: Reservation) -> None:
        """Outcome unknown: keep the full reserved amount counted."""
        self._close(res, "uncertain", lambda line: line.amount, record=False)

    def observe(self, spec: BucketSpec, remaining: Decimal, at: datetime) -> None:
        """Align a bucket with the remaining amount the provider reports."""
        with self._tx():
            self._ensure(spec)
            self._db.execute(
                "UPDATE bucket SET used = ?, observed_remaining = ?, observed_at = ? WHERE key = ?",
                (str(spec.cap - remaining), str(remaining), at.isoformat(), spec.key),
            )
            self._db.execute(
                "UPDATE reservation SET state = 'settled', settled_amount = amount"
                " WHERE bucket = ? AND state = 'uncertain'",
                (spec.key,),
            )

    def state(self, spec: BucketSpec) -> BucketState:
        row = self._db.execute(
            "SELECT key, provider, limit_id, period_start, period_end, cap, used, reserved, observed_at"
            " FROM bucket WHERE key = ?", (spec.key,),
        ).fetchone()
        if row is None:
            return BucketState(spec.key, spec.provider, spec.limit_id, spec.start, spec.end,
                               spec.cap, Decimal(0), Decimal(0), None)
        return _bucket_state(row)

    def buckets(self, now: datetime) -> list[BucketState]:
        rows = self._db.execute(
            "SELECT key, provider, limit_id, period_start, period_end, cap, used, reserved, observed_at"
            " FROM bucket WHERE period_end > ? ORDER BY provider, limit_id", (now.isoformat(),),
        ).fetchall()
        return [_bucket_state(r) for r in rows]

    def reap(self, now: datetime, held_for: timedelta = timedelta(minutes=15)) -> int:
        """Held reservations whose process died become uncertain; expired short buckets are dropped."""
        cutoff = (now - held_for).isoformat()
        stale = self._db.execute(
            "SELECT DISTINCT id FROM reservation WHERE state = 'held' AND created_at < ?", (cutoff,),
        ).fetchall()
        for (rid,) in stale:
            lines = self._db.execute(
                "SELECT bucket, amount FROM reservation WHERE id = ?", (rid,),
            ).fetchall()
            self.mark_uncertain(Reservation(rid, tuple(Line(b, Decimal(a)) for b, a in lines)))
        old = (now - timedelta(days=2)).isoformat()
        with self._tx():
            self._db.execute(
                "DELETE FROM reservation WHERE bucket IN (SELECT key FROM bucket WHERE period_end < ?)", (old,),
            )
            self._db.execute("DELETE FROM bucket WHERE period_end < ?", (old,))
        return len(stale)

    def _close(self, res: Reservation, state: str, charge, record: bool = True) -> None:
        """Idempotent. A held line moves its reservation into `used`. A line already
        marked uncertain (e.g. reaped while the call was still running) is corrected
        to the real charge. Lines that are already final are left alone."""
        with self._tx():
            current = dict(self._db.execute(
                "SELECT bucket, state FROM reservation WHERE id = ?", (res.id,),
            ).fetchall())
            for line in res.lines:
                was = current.get(line.bucket)
                amount = charge(line)
                if was == "held":
                    self._add(line.bucket, "reserved", -line.amount)
                    self._add(line.bucket, "used", amount)
                elif was == "uncertain" and state != "uncertain":
                    self._add(line.bucket, "used", amount - line.amount)
                else:
                    continue
                self._db.execute(
                    "UPDATE reservation SET state = ?, settled_amount = ? WHERE id = ? AND bucket = ?",
                    (state, str(amount) if record else None, res.id, line.bucket),
                )

    def _ensure(self, spec: BucketSpec) -> None:
        self._db.execute(
            "INSERT OR IGNORE INTO bucket(key, provider, limit_id, period_start, period_end, cap)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (spec.key, spec.provider, spec.limit_id, spec.start.isoformat(), spec.end.isoformat(), str(spec.cap)),
        )
        self._db.execute("UPDATE bucket SET cap = ? WHERE key = ?", (str(spec.cap), spec.key))

    def _add(self, key: str, column: str, delta: Decimal) -> None:
        (value,) = self._db.execute(f"SELECT {column} FROM bucket WHERE key = ?", (key,)).fetchone()
        self._db.execute(f"UPDATE bucket SET {column} = ? WHERE key = ?", (str(Decimal(value) + delta), key))

    def _remaining(self, key: str) -> Decimal:
        cap, used, reserved = self._db.execute(
            "SELECT cap, used, reserved FROM bucket WHERE key = ?", (key,),
        ).fetchone()
        return Decimal(cap) - Decimal(used) - Decimal(reserved)

    def _tx(self):
        return _Tx(self._db)


class _Deny(Exception):
    def __init__(self, denied: Denied) -> None:
        self.denied = denied


class _Tx:
    def __init__(self, db: sqlite3.Connection) -> None:
        self.db = db

    def __enter__(self) -> None:
        self.db.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc_type, exc, tb) -> bool:
        self.db.execute("COMMIT" if exc_type is None else "ROLLBACK")
        return False


def _bucket_state(row) -> BucketState:
    key, provider, limit_id, start, end, cap, used, reserved, observed_at = row
    return BucketState(
        key, provider, limit_id, datetime.fromisoformat(start), datetime.fromisoformat(end),
        Decimal(cap), Decimal(used), Decimal(reserved),
        datetime.fromisoformat(observed_at) if observed_at else None,
    )
