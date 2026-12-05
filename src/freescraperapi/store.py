"""Per-provider health, cooldowns, signup anchors and the response cache (same SQLite file as the ledger)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS health (
  provider TEXT NOT NULL,
  task     TEXT NOT NULL,
  ok       INTEGER NOT NULL DEFAULT 0,
  fail     INTEGER NOT NULL DEFAULT 0,
  success_ewma REAL NOT NULL DEFAULT 1.0,
  latency_ewma_ms REAL,
  last_error TEXT,
  PRIMARY KEY (provider, task)
);
CREATE TABLE IF NOT EXISTS cooldown (
  provider TEXT PRIMARY KEY,
  until    TEXT NOT NULL,
  reason   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS anchor (
  provider TEXT PRIMARY KEY,
  at       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache (
  key     TEXT PRIMARY KEY,
  value   TEXT NOT NULL,
  provider TEXT NOT NULL,
  expires TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS requests (
  id       TEXT PRIMARY KEY,
  at       TEXT NOT NULL,
  task     TEXT NOT NULL,
  target   TEXT NOT NULL,
  provider TEXT,
  ok       INTEGER NOT NULL,
  code     TEXT,
  cached   INTEGER NOT NULL,
  ms       INTEGER NOT NULL,
  attempts TEXT NOT NULL,
  usage    TEXT NOT NULL,
  cost_usd TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS requests_at ON requests(at);
"""

KEEP_REQUESTS = 2000

ALPHA = 0.2


@dataclass(frozen=True)
class Health:
    success: float
    latency_ms: float | None
    ok: int
    fail: int
    last_error: str | None


NEUTRAL = Health(1.0, None, 0, 0, None)


class Store:
    def __init__(self, path: Path | str) -> None:
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA busy_timeout=30000")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def health(self, provider: str, task: str) -> Health:
        row = self._db.execute(
            "SELECT success_ewma, latency_ewma_ms, ok, fail, last_error FROM health WHERE provider=? AND task=?",
            (provider, task),
        ).fetchone()
        return Health(*row) if row else NEUTRAL

    def record(self, provider: str, task: str, ok: bool, latency_ms: int, error: str | None = None) -> None:
        h = self.health(provider, task)
        success = (1 - ALPHA) * h.success + ALPHA * (1.0 if ok else 0.0)
        latency = h.latency_ms
        if ok:
            latency = latency_ms if latency is None else (1 - ALPHA) * latency + ALPHA * latency_ms
        self._db.execute(
            "INSERT INTO health(provider, task, ok, fail, success_ewma, latency_ewma_ms, last_error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(provider, task) DO UPDATE SET ok=excluded.ok, fail=excluded.fail,"
            " success_ewma=excluded.success_ewma, latency_ewma_ms=excluded.latency_ewma_ms,"
            " last_error=COALESCE(excluded.last_error, health.last_error)",
            (provider, task, h.ok + ok, h.fail + (not ok), success, latency, error),
        )

    def cool(self, provider: str, until: datetime, reason: str) -> None:
        self._db.execute(
            "INSERT INTO cooldown(provider, until, reason) VALUES (?, ?, ?)"
            " ON CONFLICT(provider) DO UPDATE SET until=excluded.until, reason=excluded.reason",
            (provider, until.isoformat(), reason),
        )

    def clear_cooldown(self, provider: str) -> None:
        self._db.execute("DELETE FROM cooldown WHERE provider=?", (provider,))

    def cooldown(self, provider: str, now: datetime) -> tuple[datetime, str] | None:
        row = self._db.execute("SELECT until, reason FROM cooldown WHERE provider=?", (provider,)).fetchone()
        if row is None:
            return None
        until = datetime.fromisoformat(row[0])
        return (until, row[1]) if until > now else None

    def anchor(self, provider: str) -> datetime | None:
        row = self._db.execute("SELECT at FROM anchor WHERE provider=?", (provider,)).fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def set_anchor(self, provider: str, at: datetime) -> None:
        self._db.execute(
            "INSERT INTO anchor(provider, at) VALUES (?, ?) ON CONFLICT(provider) DO UPDATE SET at=excluded.at",
            (provider, at.isoformat()),
        )

    def cache_get(self, key: str, now: datetime) -> tuple[str, dict] | None:
        row = self._db.execute("SELECT provider, value, expires FROM cache WHERE key=?", (key,)).fetchone()
        if row is None or datetime.fromisoformat(row[2]) <= now:
            return None
        return row[0], json.loads(row[1])

    def cache_put(self, key: str, provider: str, value: dict, now: datetime, ttl: timedelta) -> None:
        self._db.execute(
            "INSERT INTO cache(key, value, provider, expires) VALUES (?, ?, ?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value, provider=excluded.provider, expires=excluded.expires",
            (key, json.dumps(value), provider, (now + ttl).isoformat()),
        )
        self._db.execute("DELETE FROM cache WHERE expires < ?", (now.isoformat(),))

    def log_request(self, row: dict) -> None:
        """Keep the last KEEP_REQUESTS calls for the dashboard's activity view."""
        self._db.execute(
            "INSERT OR REPLACE INTO requests(id, at, task, target, provider, ok, code, cached, ms, attempts, usage, cost_usd)"
            " VALUES (:id, :at, :task, :target, :provider, :ok, :code, :cached, :ms, :attempts, :usage, :cost_usd)",
            {**row, "attempts": json.dumps(row["attempts"]), "usage": json.dumps(row["usage"])},
        )
        self._db.execute(
            "DELETE FROM requests WHERE id NOT IN (SELECT id FROM requests ORDER BY at DESC LIMIT ?)", (KEEP_REQUESTS,)
        )

    def recent_requests(self, limit: int = 100) -> list[dict]:
        cur = self._db.execute(
            "SELECT id, at, task, target, provider, ok, code, cached, ms, attempts, usage, cost_usd"
            " FROM requests ORDER BY at DESC LIMIT ?", (limit,),
        )
        cols = [c[0] for c in cur.description]
        rows = [dict(zip(cols, r)) for r in cur.fetchall()]
        for r in rows:
            r["ok"], r["cached"] = bool(r["ok"]), bool(r["cached"])
            r["attempts"], r["usage"] = json.loads(r["attempts"]), json.loads(r["usage"])
        return rows
