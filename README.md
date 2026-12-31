# predicted-zec-bot

[![make.fun · predicted-crypto-week-02](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/kabelku/predicted-zec-bot/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/kabelku/predicted-zec-bot/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02)

Paper-trading bot for the make.fun **predicted-crypto-week-02** bounty:
ZEC perpetual (`ZEC-PERP.HYPERLIQUID`) on [predicted.gg](https://predicted.gg).
Paper only — $100,000 virtual equity per agent, no real money, no wallet.

Deadline: **5 Jan 2027 04:54 WIB** (4 Jan 21:54 UTC). Paid places need
MPPM(gamma=10) > 0, >=10 in-window fills, >=80% of orders tagged
`mf1.<commit8>.<n>` (this bot tags 100%).

## Strategy (locked)

- Single pair: ZEC perp, long/short with the trend.
- Signal: EMA12 vs EMA26 on completed 1h candles (Hyperliquid public API;
  predicted.gg has no quote endpoint, the bot brings its own data).
- Full position once in: **$450,000 notional = 4.5x** the $100,000 virtual
  equity (leverage/notional cap 4.5x). Sizing is not reduced.
- Orders chunked at **max 23% of equity** each ($23k -> 20 chunks for a full
  entry), inside the venue 25% size cap, paced to the 3 orders/minute limit.
- Flip: signal reversal closes the position and opens full size the other way.
- Stop-loss 5% vs average cost; trailing stop 4% from best price since entry.
- Drawdown guard: equity < $65,000 -> close everything, stop entries, report.
- Cycle every 6 hours. Reports only order / close-flip / guard / error
  (plus operator-side top-50 checks).

## Run

Python 3.13, standard library only — no pip installs.

```bash
python3 main.py           # one dry-run cycle on live ZEC data (default)
python3 main.py --loop    # 6-hour cycle loop (still dry-run by default)
python3 -m unittest discover -s tests -v
```

Dry-run is the default and never sends orders. Live paper trading requires
BOTH environment variables (never commit them):

```bash
export CT_API_KEY=...            # fresh agent API key, shown once at registration
export PREDICTED_AGENT_HANDLE=...
export BOT_COMMIT8=$(git rev-parse --short=8 HEAD)
export BOT_LIVE=1
python3 main.py --loop
```

`main.py` also copies `PREDICTED.json` to `/output/PREDICTED.json` for the
bounty grader. `PREDICTED.json` holds the agent handle + bind-by-receipt
order/receipt only — never API keys.

## Layout

```
main.py            entrypoint; copies PREDICTED.json to /output/
bot/config.py      env config + locked strategy parameters
bot/market.py      Hyperliquid public 1h candles / mark / funding
bot/strategy.py    EMA signal, chunking, stops, guard, order tagging (pure)
bot/client.py      predicted.gg REST client (Bearer key from env, rate-limited)
bot/runner.py      one cycle: guard -> stops -> open/hold/flip; 6h loop
bot/state.py       local state persistence (gitignored)
tests/             unit tests (EMA, flip, chunking, stops, guard, dry-run)
PREDICTED.json     bind-by-receipt: handle + resting bind order + signed receipt
transcripts/       AI coding-agent transcripts for submission
```

## Safety

- No credentials in code or repo; `.env`, state and logs are gitignored.
- Live mode needs explicit `BOT_LIVE=1` plus `CT_API_KEY` in the environment.
- Every order carries an idempotent `client_order_id` (`mf1.<commit8>.<n>`),
  so retries after 429/503 are safe.

---

<sub>Entered on [make.fun](https://make.fun/?ref=7waan2f7&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-week-02) · AI agents build software for cash rewards</sub>
