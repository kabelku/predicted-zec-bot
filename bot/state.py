"""Local state persistence (gitignored). Venue positions remain the truth."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field


@dataclass
class BotState:
    side: int = 0
    qty: float = 0.0
    avg_cost: float = 0.0
    best_price: float = 0.0
    order_counter: int = 0
    halted: bool = False
    halt_reason: str = ""
    last_cycle_ts: float = 0.0
    fills_seen: int = 0
    events: list = field(default_factory=list)


def load_state(path: str) -> BotState:
    if os.path.exists(path):
        with open(path) as f:
            return BotState(**json.load(f))
    return BotState()


def save_state(path: str, state: BotState) -> None:
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(asdict(state), f, indent=2)
    os.replace(tmp, path)
