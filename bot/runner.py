"""One trading cycle: signal -> guard/stop checks -> open/hold/flip.

Reporting rule (locked): report only order / close-flip / guard / error
(+ entering top 50, checked by the operator lane, not here).
Dry-run is default: orders are computed and logged, never sent.
Live requires BOT_LIVE=1 AND CT_API_KEY in env.
"""
from __future__ import annotations

import time

from . import market, strategy
from .client import PredictedClient
from .config import Config
from .state import BotState, load_state, save_state

STATE_PATH = "bot_state.json"


def _side_word(side: int) -> str:
    return "buy" if side > 0 else "sell"


def _execute_chunks(cfg: Config, client: PredictedClient | None, state: BotState,
                    side: int, total_notional: float, price: float,
                    position_effect: str, report: list[str]) -> None:
    """Send (or dry-run log) chunked market orders, each tagged mf1.<commit8>.<n>."""
    chunks = strategy.chunk_orders(total_notional, cfg.equity_usd, cfg.chunk_cap_frac)
    for notional in chunks:
        state.order_counter += 1
        cid = strategy.tag(cfg.commit8, state.order_counter)
        qty = strategy.qty_for_notional(notional, price)
        label = (f"ORDER {_side_word(side)} {qty:.6f} ZEC (~${notional:,.0f}) "
                 f"effect={position_effect} id={cid}")
        if cfg.can_trade_live and client is not None:
            resp = client.place_market_order(
                client_order_id=cid, symbol=cfg.symbol, asset_class=cfg.asset_class,
                side=_side_word(side), qty=qty, position_effect=position_effect)
            order = resp.get("order", resp)
            filled = order.get("filled_qty", "?")
            report.append(f"{label} -> filled_qty={filled}")
            state.fills_seen += 1
        else:
            report.append(f"[dry-run] {label}")


def run_cycle(cfg: Config, closes: list[float] | None = None,
              price: float | None = None, equity: float | None = None,
              state_path: str = STATE_PATH) -> list[str]:
    """Run one cycle. Market inputs injectable for tests. Returns report lines."""
    report: list[str] = []
    state = load_state(state_path)
    if state.halted:
        return [f"GUARD halted ({state.halt_reason}); no entry"]

    client = PredictedClient(cfg.api_base, cfg.api_key, cfg.orders_per_minute) \
        if cfg.can_trade_live else None

    if closes is None:
        closes = market.fetch_1h_closes()
    if price is None:
        price, _funding = market.fetch_mark_and_funding()
    if equity is None:
        equity = cfg.equity_usd
        if client is not None:
            acct = client.account()
            equity = float(acct.get("equity", cfg.equity_usd))

    pos = strategy.Position(side=state.side, qty=state.qty,
                            avg_cost=state.avg_cost, best_price=state.best_price)

    # 1) Drawdown guard first: equity < $65k -> close, stop entry, report.
    if strategy.guard_triggered(equity, cfg.guard_equity_usd):
        if pos.side != 0:
            _execute_chunks(cfg, client, state, -pos.side,
                            pos.qty * price, price, "close", report)
        state.side, state.qty, state.avg_cost, state.best_price = 0, 0.0, 0.0, 0.0
        state.halted, state.halt_reason = True, f"equity ${equity:,.0f} < guard ${cfg.guard_equity_usd:,.0f}"
        report.append(f"GUARD triggered: {state.halt_reason}; position closed, entries stopped")
        state.last_cycle_ts = time.time()
        save_state(state_path, state)
        return report

    # 2) Stop-loss / trailing on open position.
    stop = strategy.stop_triggered(pos, price, cfg.stop_loss_frac, cfg.trailing_frac)
    state.best_price = pos.best_price
    if stop and pos.side != 0:
        _execute_chunks(cfg, client, state, -pos.side, pos.qty * price, price, "close", report)
        report.append(f"CLOSE ({stop}) side={pos.side} avg_cost={pos.avg_cost:.2f} price={price:.2f}")
        state.side, state.qty, state.avg_cost, state.best_price = 0, 0.0, 0.0, 0.0
        pos = strategy.Position()

    # 3) Trend signal -> open / hold / flip at full locked sizing.
    signal = strategy.trend_signal(closes, cfg.ema_fast, cfg.ema_slow)
    action = strategy.decide(signal, state.side)
    if action == "flip":
        _execute_chunks(cfg, client, state, -state.side, state.qty * price, price, "close", report)
        report.append(f"FLIP close side={state.side} -> open side={signal} price={price:.2f}")
        state.side, state.qty, state.avg_cost, state.best_price = 0, 0.0, 0.0, 0.0
        action = "open"
    if action == "open":
        _execute_chunks(cfg, client, state, signal, cfg.target_notional_usd, price, "open", report)
        state.side = signal
        state.qty = strategy.qty_for_notional(cfg.target_notional_usd, price)
        state.avg_cost = price
        state.best_price = price
        report.append(f"OPEN side={signal} notional=${cfg.target_notional_usd:,.0f} "
                      f"({cfg.leverage_cap}x) price={price:.2f}")
    # hold / flat: no report (locked reporting rule)

    state.last_cycle_ts = time.time()
    save_state(state_path, state)
    return report


def run_loop(cfg: Config) -> None:
    while True:
        try:
            for line in run_cycle(cfg):
                print(line, flush=True)
        except Exception as e:  # report errors, keep the 6h cadence
            print(f"ERROR {type(e).__name__}: {e}", flush=True)
        time.sleep(cfg.cycle_seconds)
