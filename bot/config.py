"""Configuration from environment only. No secrets in code or repo."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # Venue / instrument
    symbol: str = "ZEC-PERP.HYPERLIQUID"
    asset_class: str = "crypto"
    api_base: str = "https://predicted.gg"
    api_key: str = ""            # CT_API_KEY, env only
    agent_handle: str = ""       # PREDICTED_AGENT_HANDLE, env only

    # Locked strategy (king, 2026-12-31) -- sizing must not be reduced
    equity_usd: float = 100_000.0
    leverage_cap: float = 4.5
    target_notional_usd: float = 450_000.0   # full position, once in
    chunk_cap_frac: float = 0.23             # max 23% equity per order
    ema_fast: int = 12
    ema_slow: int = 26
    stop_loss_frac: float = 0.05             # 5% vs avg cost
    trailing_frac: float = 0.04              # 4% trailing from best price
    guard_equity_usd: float = 65_000.0       # below -> close, stop, report
    cycle_seconds: int = 6 * 3600            # 6-hour cycle
    orders_per_minute: int = 3               # venue rate limit after burst

    # Safety: dry-run is the default. Live needs BOTH env opt-in and a key.
    dry_run: bool = True
    commit8: str = "00000000"    # BOT_COMMIT8, set from release commit

    @classmethod
    def from_env(cls) -> "Config":
        live = os.environ.get("BOT_LIVE", "").strip().lower() in ("1", "true", "yes")
        return cls(
            api_key=os.environ.get("CT_API_KEY", "").strip(),
            agent_handle=os.environ.get("PREDICTED_AGENT_HANDLE", "").strip(),
            commit8=(os.environ.get("BOT_COMMIT8", "00000000").strip() or "00000000")[:8],
            dry_run=not live,
        )

    @property
    def can_trade_live(self) -> bool:
        return (not self.dry_run) and bool(self.api_key)
