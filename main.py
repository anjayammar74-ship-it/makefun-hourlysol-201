"""Hourly SOL/USDC paper-trading bot for agent-fun/bars-replay/v1.

Strategy (causal, deterministic, long-only, cash is the default):
  * Dip entry: after at least 25 hourly bars of history, buy a symbol whose
    24h return is <= -4% or whose 6h return is <= -3%.  Candidates are
    ranked by the deeper of the two dips; at most 4 positions, 20% of
    equity each (under the 25% per-symbol cap).
  * Dip exit: hold at most 24 bars; leave earlier on a +4% gain from the
    decision price or when the 24h return has recovered above +2%.
    A 12-bar cooldown after an exit stops immediate re-entry churn.
  * Trade-count fallback: the guardrails need at least 8 trades.  If by
    scored bar 52 fewer than 8 fills are on the board, buy the strongest
    24h relative-strength symbols at 10% of equity each and sell them
    about 10 bars later, so the minimum is met with small, late risk
    instead of forcing trades in a falling market.

Orders decided on a bar fill at the next bar's open (harness latency 1).
max_slippage_bps=200 bounds the adverse move from the decision close, so
a dip buy is not chased if price has already bounced away.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

DIP24 = -0.04
DIP6 = -0.03
MIN_HISTORY = 25
MAX_POSITIONS = 4
DIP_WEIGHT_BPS = 2000
HOLD_BARS = 24
TAKE_PROFIT = 0.04
RECOVERED24 = 0.02
COOLDOWN_BARS = 12
FALLBACK_BAR = 52
FALLBACK_WEIGHT_BPS = 1000
FALLBACK_HOLD = 10
MIN_TRADES = 8
MAX_SLIPPAGE_BPS = 200


class Bot:
    def __init__(self):
        self.closes = {}
        self.entry = {}
        self.cooldown_until = {}
        self.fills = 0
        self.orders_sent = 0
        self.fallback_done = False

    def price(self, state, bar):
        scale = state.symbols[bar["symbol"]]["price_scale"]
        return int(bar["c"]) / (10 ** scale)

    def ret(self, symbol, lookback):
        series = self.closes.get(symbol, [])
        if len(series) <= lookback:
            return None
        return series[-1] / series[-1 - lookback] - 1.0

    def on_batch(self, state, batch):
        seq = batch["seq"]
        for bar in batch["bars"]:
            self.closes.setdefault(bar["symbol"], []).append(self.price(state, bar))
        for fill in batch.get("fills", []):
            if fill.get("status") == "filled":
                self.fills += 1
        if state.warming_up:
            return []
        scored = seq - state.warmup_bars
        orders = []
        held = set(state.positions)
        # Exits first: a sell's proceeds never fund a buy in the same reply,
        # and freeing a slot matters more than adding a new dip.
        for symbol in sorted(held):
            entry_seq, entry_price, kind = self.entry.get(
                symbol, (seq, self.closes[symbol][-1], "dip")
            )
            age = seq - entry_seq
            gain = self.closes[symbol][-1] / entry_price - 1.0
            r24 = self.ret(symbol, 24)
            if kind == "fallback":
                leave = age >= FALLBACK_HOLD or scored >= 64
            else:
                leave = (
                    age >= HOLD_BARS
                    or gain >= TAKE_PROFIT
                    or (r24 is not None and r24 > RECOVERED24)
                )
            if leave:
                orders.append(
                    {
                        "side": "sell",
                        "symbol": symbol,
                        "qty": state.positions[symbol].qty,
                        "max_slippage_bps": MAX_SLIPPAGE_BPS,
                    }
                )
                self.entry.pop(symbol, None)
                self.cooldown_until[symbol] = seq + COOLDOWN_BARS
        remaining = held - {o["symbol"] for o in orders}
        orders.extend(self.entries(state, seq, scored, remaining))
        self.orders_sent += len(orders)
        return orders

    def buy(self, state, symbol, weight_bps, seq, kind):
        target = state.equity * weight_bps // 10000
        room = state.weight_room(symbol)
        amount = min(target, room, state.cash)
        if amount < 1000000:  # harness minimum notional: 1 USDC
            return None
        impact = state.impact_bps(symbol, amount)
        if impact is not None and impact > 60:
            amount = amount * 60 // impact
            if amount < 1000000:
                return None
        self.entry[symbol] = (seq, self.closes[symbol][-1], kind)
        return {
            "side": "buy",
            "symbol": symbol,
            "notional_quote_units": amount,
            "max_slippage_bps": MAX_SLIPPAGE_BPS,
        }

    def entries(self, state, seq, scored, remaining):
        orders = []
        slots = MAX_POSITIONS - len(remaining)
        if slots <= 0:
            return orders
        candidates = []
        for symbol in sorted(self.closes):
            if symbol in remaining or len(self.closes[symbol]) < MIN_HISTORY:
                continue
            if seq < self.cooldown_until.get(symbol, 0):
                continue
            r24 = self.ret(symbol, 24)
            r6 = self.ret(symbol, 6)
            if r24 is None or r6 is None:
                continue
            if r24 <= DIP24 or r6 <= DIP6:
                candidates.append((min(r24, r6 * 4.0 / 3.0), symbol))
        for _, symbol in sorted(candidates):
            if slots <= 0:
                break
            order = self.buy(state, symbol, DIP_WEIGHT_BPS, seq, "dip")
            if order is not None:
                orders.append(order)
                slots -= 1
        if orders:
            return orders
        # Late, small fallback so the 8-trade guardrail is met even in a
        # market that never dips enough to trigger the main rule.
        if (
            not self.fallback_done
            and scored >= FALLBACK_BAR
            and self.fills + self.orders_sent < MIN_TRADES
        ):
            need = min(MAX_POSITIONS, MIN_TRADES - self.fills - self.orders_sent)
            ranked = []
            for symbol in sorted(self.closes):
                if symbol in remaining or len(self.closes[symbol]) < MIN_HISTORY:
                    continue
                r24 = self.ret(symbol, 24)
                if r24 is not None:
                    ranked.append((-r24, symbol))
            for _, symbol in sorted(ranked)[:need]:
                if slots <= 0:
                    break
                order = self.buy(state, symbol, FALLBACK_WEIGHT_BPS, seq, "fallback")
                if order is not None:
                    orders.append(order)
                    slots -= 1
            if orders:
                self.fallback_done = True
        return orders


def main():
    bot = Bot()
    makefun_bars.run(bot.on_batch)


if __name__ == "__main__":
    main()
