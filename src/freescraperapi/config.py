"""User config at ~/.freescraperapi/config.toml (all keys optional)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from freescraperapi.types import Spend, Strategy

EXAMPLE = """\
[routing]
strategy = "balanced"      # balanced | cheapest | quality | fastest
spend = "free_only"        # free_only | allow_signup_credit | allow_paid

[budget]
paid_usd_per_month = 0     # hard cap on real money when spend = allow_paid

[server]
# token = "set one to require Authorization: Bearer <token>"

# [providers.firecrawl]
# enabled = true
# boost = 0.2              # added to the routing score; negative to demote
"""


@dataclass(frozen=True)
class ProviderPrefs:
    enabled: bool = True
    boost: float = 0.0


@dataclass(frozen=True)
class Config:
    home: Path
    strategy: Strategy = "balanced"
    spend: Spend = "free_only"
    paid_usd_per_month: Decimal = Decimal(0)
    server_token: str | None = None
    providers: dict[str, ProviderPrefs] = field(default_factory=dict)

    @property
    def state_path(self) -> Path:
        return self.home / "state.db"

    def prefs(self, provider: str) -> ProviderPrefs:
        return self.providers.get(provider, ProviderPrefs())


def default_home() -> Path:
    return Path(os.environ.get("FSA_HOME", Path.home() / ".freescraperapi"))


def load(home: Path | None = None) -> Config:
    home = home or default_home()
    home.mkdir(parents=True, exist_ok=True)
    path = home / "config.toml"
    if not path.exists():
        path.write_text(EXAMPLE)
    raw = tomllib.loads(path.read_text())
    routing, budget, server = raw.get("routing", {}), raw.get("budget", {}), raw.get("server", {})
    return Config(
        home=home,
        strategy=routing.get("strategy", "balanced"),
        spend=routing.get("spend", "free_only"),
        paid_usd_per_month=Decimal(str(budget.get("paid_usd_per_month", 0))),
        server_token=os.environ.get("FSA_SERVER_TOKEN") or server.get("token"),
        providers={k: ProviderPrefs(bool(v.get("enabled", True)), float(v.get("boost", 0)))
                   for k, v in raw.get("providers", {}).items()},
    )
