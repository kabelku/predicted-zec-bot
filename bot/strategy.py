"""Pure strategy logic: EMA signal, chunking, risk checks. No I/O here."""
from __future__ import annotations

import math
from dataclasses import dataclass


def ema_series(values: list[float], period: int) -> list[float]:
    """Exponential moving average, seeded with the SMA of the first period."""
    if period <= 0:
        raise ValueError("period must be positive")
    if len(values) < period:
        return []
    k = 2.0 / (period + 1)
    seed = sum(values[:period]) / period
    out = [seed]
    for v in values[period:]:
        out.append(v * k + out[-1] * (1 - k))
    return out


def trend_signal(closes: list[float], fast: int = 12, slow: int = 26) -> int:
    """+1 long (EMAfast > EMAslow), -1 short, 0 not enough data / flat cross."""
    if len(closes) < slow:
        return 0
    f = ema_series(closes, fast)
    s = ema_series(closes, slow)
    if not f or not s:
        return 0
    if f[-1] > s[-1]:
        return 1
    if f[-1] < s[-1]:
        return -1
    return 0


def chunk_orders(target_notional: float, equity: float, chunk_cap_frac: float = 0.23) -> list[float]:
    """Split a target notional into chunks each <= chunk_cap_frac * equity.

    Locked sizing: full $450k on $100k equity with a 23% ($23k) chunk cap
    yields 20 chunks (19 x $23k + $13k). Chunking respects the venue's 25%
    equity size_cap with headroom. Returns [] for non-positive targets.
    """
    if target_notional <= 0 or equity <= 0:
        return []
    cap = equity * chunk_cap_frac
    chunks: list[float] = []
    remaining = float(target_notional)
    while remaining > 1e-9:
        take = min(cap, remaining)
        chunks.append(round(take, 2))
        remaining -= take
    return chunks


def qty_for_notional(notional_usd: float, price: float) -> float:
    if price <= 0:
        raise ValueError("price must be positive")
    return notional_usd / price


@dataclass
class Position:
    side: int = 0            # +1 long, -1 short, 0 flat
    qty: float = 0.0         # absolute quantity in ZEC
    avg_cost: float = 0.0
    best_price: float = 0.0  # best mark since entry (for trailing stop)


def stop_triggered(pos: Position, price: float, stop_loss_frac: float = 0.05,
                   trailing_frac: float = 0.04) -> str | None:
    """Return 'stop_loss', 'trailing', or None. Updates best_price in place."""
    if pos.side == 0 or pos.avg_cost <= 0 or price <= 0:
        return None
    if pos.best_price <= 0:
        pos.best_price = pos.avg_cost
    if pos.side > 0:
        pos.best_price = max(pos.best_price, price)
        if price <= pos.avg_cost * (1 - stop_loss_frac):
            return "stop_loss"
        if price <= pos.best_price * (1 - trailing_frac) and pos.best_price > pos.avg_cost:
            return "trailing"
    else:
        pos.best_price = min(pos.best_price, price)
        if price >= pos.avg_cost * (1 + stop_loss_frac):
            return "stop_loss"
        if price >= pos.best_price * (1 + trailing_frac) and pos.best_price < pos.avg_cost:
            return "trailing"
    return None


def guard_triggered(equity: float, guard_equity: float = 65_000.0) -> bool:
    return equity < guard_equity


def decide(signal: int, current_side: int) -> str:
    """Map signal + current position to an action.

    'open'  : flat -> enter full position in signal direction
    'flip'  : in position, signal reversed -> close + open full opposite
    'hold'  : already aligned (or no signal while in position)
    'flat'  : no signal and no position
    """
    if signal == 0:
        return "hold" if current_side != 0 else "flat"
    if current_side == 0:
        return "open"
    if current_side == signal:
        return "hold"
    return "flip"


def tag(commit8: str, n: int) -> str:
    """make.fun order tag: mf1.<commit8>.<n> (>=80% of orders must carry it)."""
    c = "".join(ch for ch in commit8.lower() if ch in "0123456789abcdef")[:8].rjust(8, "0")
    return f"mf1.{c}.{n}"
