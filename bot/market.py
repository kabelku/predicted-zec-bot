"""Market data: Hyperliquid public API (predicted.gg has no quote endpoint).

Verified live 2026-12-31: POST https://api.hyperliquid.xyz/info with
{"type":"candleSnapshot","req":{"coin":"ZEC","interval":"1h",...}} returns
hourly candles; {"type":"metaAndAssetCtxs"} returns markPx/funding.
Stdlib only. Honors http(s)_proxy env via urllib defaults.
"""
from __future__ import annotations

import json
import time
import urllib.request

HL_INFO = "https://api.hyperliquid.xyz/info"


def _post(payload: dict, timeout: float = 30.0) -> object:
    body = json.dumps(payload).encode()
    req = urllib.request.Request(
        HL_INFO, data=body,
        headers={"Content-Type": "application/json", "User-Agent": "predicted-zec-bot/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def fetch_1h_closes(coin: str = "ZEC", hours: int = 72) -> list[float]:
    """Completed + current 1h candle closes, oldest first.

    The last candle may still be forming; callers that need completed
    candles only should drop the final element. We keep it and let the
    6-hour cycle cadence make the forming candle a minor input.
    """
    end = int(time.time() * 1000)
    start = end - hours * 3600 * 1000
    data = _post({"type": "candleSnapshot",
                  "req": {"coin": coin, "interval": "1h", "startTime": start, "endTime": end}})
    closes = [float(c["c"]) for c in data]  # type: ignore[union-attr]
    if len(closes) < 27:
        raise RuntimeError(f"only {len(closes)} ZEC 1h candles returned, need >=27 for EMA26")
    return closes


def fetch_mark_and_funding(coin: str = "ZEC") -> tuple[float, float]:
    meta, ctxs = _post({"type": "metaAndAssetCtxs"})  # type: ignore[misc]
    for asset, ctx in zip(meta["universe"], ctxs):
        if asset["name"] == coin:
            return float(ctx["markPx"]), float(ctx["funding"])
    raise RuntimeError(f"{coin} not found in Hyperliquid universe")
