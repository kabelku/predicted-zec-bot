"""predicted.gg REST client. Bearer key from env only, never logged.

Order schema per official https://predicted.gg/skill.md:
POST /v1/orders {"client_order_id","symbol","asset_class","side","qty",
"type":"market","time_in_force":"gtc", optional "position_effect"}.
Amounts are decimal strings. client_order_id is idempotent (safe retries).
Rate limit: 30 burst then 3/minute; on 429/503 wait Retry-After.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class PredictedClient:
    def __init__(self, api_base: str, api_key: str, orders_per_minute: int = 3):
        self.api_base = api_base.rstrip("/")
        self._api_key = api_key
        self.min_order_interval = 60.0 / max(1, orders_per_minute)
        self._last_order_at = 0.0

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        url = self.api_base + path
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "User-Agent": "predicted-zec-bot/1.0",
        })
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace")
            if e.code in (429, 503):
                wait = float(e.headers.get("Retry-After", "20"))
                time.sleep(min(wait, 120))
                return self._request(method, path, payload)  # idempotent retry
            raise RuntimeError(f"predicted.gg {method} {path} -> {e.code}: {body[:300]}") from e

    def account(self) -> dict:
        return self._request("GET", "/v1/account")

    def positions(self) -> dict:
        return self._request("GET", "/v1/positions")

    def place_market_order(self, *, client_order_id: str, symbol: str, asset_class: str,
                           side: str, qty: float, position_effect: str | None = None) -> dict:
        # Respect 3 orders/minute sustained rate limit.
        now = time.monotonic()
        wait = self.min_order_interval - (now - self._last_order_at)
        if wait > 0 and self._last_order_at > 0:
            time.sleep(wait)
        payload = {
            "client_order_id": client_order_id,
            "symbol": symbol,
            "asset_class": asset_class,
            "side": side,
            # ZEC-PERP qty_increment is 0.01; floor to step (422 otherwise).
            "qty": f"{int(qty * 100) / 100:.2f}",
            "type": "market",
            "time_in_force": "gtc",
        }
        if position_effect:
            payload["position_effect"] = position_effect
        result = self._request("POST", "/v1/orders", payload)
        self._last_order_at = time.monotonic()
        return result
