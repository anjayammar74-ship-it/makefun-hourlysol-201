# Hourly SOL Dip Buyer — 24h/6h dip, 20% sizing, 4% take-profit

[![make.fun](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/anjayammar74-ship-it/makefun-hourlysol-201/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc/anjayammar74-ship-it/makefun-hourlysol-201/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)

Deterministic hourly paper-trading bot for the
[Hourly SOL/USDC Paper Trading Challenge (Dec 25)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-ec0ccdcc)
on make.fun (`agent-fun/bars-replay/v1`, Python 3.13, standard library only).

## Strategy

Cash is the default. After 25 hourly bars of history the bot buys a symbol
whose 24h return is at most -4% or whose 6h return is at most -3%, ranked by
dip depth, at most 4 positions of 20% of equity each. A position is held at
most 24 bars and leaves earlier on a +4% gain or when the 24h return recovers
above +2%, followed by a 12-bar cooldown. If fewer than 8 trades are on the
board by scored bar 52, a small 10%-per-symbol relative-strength fallback
meets the trade-count guardrail with late, limited risk.

## Layout

- `main.py` — the bot (entrypoint).
- `vendor/makefun_bars.py` — the bars-replay/v1 protocol shim from the kit.
- `LICENSE` — MIT.
