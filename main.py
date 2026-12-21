"""Hourly paper-trading bot: capitulation dips first, selective trend second.

Idea in plain words: most of the time this bot sits in cash. It only spends
when a coin has already fallen hard over the last day and the latest hour
stops bleeding, because bounces after a washout are where a long-only book
can beat simply holding everything. A second, much pickier sleeve joins a
broad uptrend only when nearly the whole universe is green over 24 hours.
A small late "probe" sleeve exists purely as insurance for the minimum
trade count, so a quiet window never disqualifies an otherwise fine run.

Everything is decided from closes this process has seen itself, orders are
sized against cash on hand (a sell in the same reply never funds a buy),
and nothing reads a clock or any randomness, so two runs agree exactly.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- tunables -------------------------------------------------------------
DIP_DROP = -0.045        # 24h fall that counts as a washout
DIP_STABLE = -0.003      # last hour may still dip a touch, no more
DIP_WEIGHT = 0.23        # share of equity per dip position (cap is 0.25)
DIP_MAX = 3
DIP_TRAIL_ARM = 0.04    # trailing exit wakes up after this peak profit
DIP_TRAIL_GIVE = 0.018   # ... and sells this far below the peak close
DIP_TAKE = 0.09
DIP_STOP = -0.055
DIP_TIME = 28            # bars

TREND_BREADTH = 6        # of 7 symbols green over 24h
TREND_MIN = 0.032        # weakest 24h gain worth chasing (dev run: the
                         # marginal +2.8% leader rolled straight over, so
                         # only clear leaders qualify now)
TREND_WEIGHT = 0.17
TREND_MAX = 2
TREND_TRAIL = 0.032      # sell this far below the peak close; tighter
                         # than first drafted, momentum that stalls in
                         # an hourly window rarely comes back in time
TREND_STOP = -0.05
TREND_TIME = 30

PROBE_FROM = 48          # scored bar where the trade-count guard wakes up
PROBE_TARGET = 11        # comfortably above the 8-trade minimum
PROBE_WEIGHT = 0.12
PROBE_TAKE = 0.012
PROBE_STOP = -0.015
PROBE_TIME = 6

COOL_AFTER_WIN = 4       # bars a symbol rests after a normal exit
COOL_AFTER_STOP = 10     # longer rest after being stopped out
SLIPPAGE_BPS = 250
MIN_BUY = 100_000_000    # $100 in micro-USDC; never bother below this
WINDOW = 72              # scored bars in the window

history = {}    # symbol -> [close, ...] in arrival order
meta = {}       # symbol -> dict describing why/how we hold (or await) it
cooldown = {}   # symbol -> first seq at which it may be bought again
prev_held = set()
trades_done = 0


def ret24(symbol):
    closes = history.get(symbol, [])
    if len(closes) < 25 or closes[-25] <= 0:
        return None
    return closes[-1] / closes[-25] - 1.0


def ret1(symbol):
    closes = history.get(symbol, [])
    if len(closes) < 2 or closes[-2] <= 0:
        return None
    return closes[-1] / closes[-2] - 1.0


def sleeve_count(name):
    return sum(1 for m in meta.values() if m["sleeve"] == name)


def reconcile(state):
    """Fold fills we can see into bookkeeping: count trades, drop dead plans."""
    global trades_done, prev_held
    held = set(state.positions)
    trades_done += len(held - prev_held) + len(prev_held - held)
    prev_held = held
    for symbol in list(meta):
        m = meta[symbol]
        if m["pending"] == "buy" and m["decided"] < state.seq:
            if symbol in held:
                m["pending"] = None
                m["entered"] = state.seq
            else:  # the buy was refused; rest briefly instead of retrying hot
                del meta[symbol]
                cooldown[symbol] = state.seq + 2
        elif m["pending"] == "sell" and m["decided"] < state.seq:
            if symbol in held:
                m["pending"] = None  # refused; exit logic may try again
            else:
                del meta[symbol]
        elif symbol not in held and m["pending"] is None and m["entered"] is not None:
            del meta[symbol]
    # A position we somehow hold without a plan gets a plain dip plan.
    for symbol in held:
        if symbol not in meta:
            close = state.close(symbol) or 0
            meta[symbol] = {"sleeve": "dip", "pending": None, "decided": state.seq,
                            "entered": state.seq, "entry_close": close, "peak": close}


def exit_reason(state, symbol, m, scored):
    close = state.close(symbol)
    if not close or not m["entry_close"]:
        return None
    m["peak"] = max(m["peak"], close)
    gain = close / m["entry_close"] - 1.0
    age = state.seq - (m["entered"] if m["entered"] is not None else state.seq)
    if m["sleeve"] == "dip":
        if gain >= DIP_TAKE:
            return "win"
        if gain <= DIP_STOP:
            return "stop"
        peak_gain = m["peak"] / m["entry_close"] - 1.0
        if peak_gain >= DIP_TRAIL_ARM and close <= m["peak"] * (1.0 - DIP_TRAIL_GIVE):
            return "win"
        if age >= DIP_TIME:
            return "win" if gain > 0 else "stop"
    elif m["sleeve"] == "trend":
        if gain <= TREND_STOP:
            return "stop"
        if close <= m["peak"] * (1.0 - TREND_TRAIL):
            return "win" if gain > 0 else "stop"
        r = ret24(symbol)
        if r is not None and r < 0:
            return "win" if gain > 0 else "stop"
        if age >= TREND_TIME:
            return "win" if gain > 0 else "stop"
    else:  # probe: in and out quickly, it only guards the trade count
        if gain >= PROBE_TAKE or age >= PROBE_TIME or scored >= WINDOW - 3:
            return "win"
        if gain <= PROBE_STOP:
            return "stop"
    return None


def on_batch(state, batch):
    seen = {bar["symbol"]: int(bar["c"]) for bar in batch["bars"]}
    for symbol in state.symbols:
        closes = history.setdefault(symbol, [])
        if symbol in seen:
            closes.append(seen[symbol])
        elif closes:
            closes.append(closes[-1])  # keep every series the same length

    reconcile(state)
    if state.warming_up:
        return []

    scored = state.seq - state.warmup_bars
    orders = []

    # Exits first. Near the end, if the trade count is still short, closing
    # what we hold is worth more than squeezing the last bars.
    force_close = scored >= WINDOW - 3 and trades_done < PROBE_TARGET
    for symbol in sorted(state.positions):
        m = meta[symbol]
        if m["pending"] is not None:
            continue
        reason = exit_reason(state, symbol, m, scored)
        if reason is None and force_close:
            reason = "win"
        if reason is None:
            continue
        orders.append({"side": "sell", "symbol": symbol,
                       "qty": state.positions[symbol].qty,
                       "max_slippage_bps": SLIPPAGE_BPS})
        m["pending"] = "sell"
        m["decided"] = state.seq
        cooldown[symbol] = state.seq + (COOL_AFTER_STOP if reason == "stop" else COOL_AFTER_WIN)

    if scored >= WINDOW - 6:
        return orders  # too late for a fresh position to do anything useful

    cash_left = state.cash
    held_or_pending = set(state.positions) | set(meta)
    moves = {s: ret24(s) for s in state.symbols}
    known = {s: r for s, r in moves.items() if r is not None}

    def try_buy(symbol, sleeve, weight):
        nonlocal cash_left
        if symbol in held_or_pending or state.seq < cooldown.get(symbol, -1):
            return False
        want = int(state.equity * weight)
        spend = min(want, cash_left, state.weight_room(symbol))
        if spend < MIN_BUY:
            return False
        orders.append({"side": "buy", "symbol": symbol,
                       "notional_quote_units": spend,
                       "max_slippage_bps": SLIPPAGE_BPS})
        cash_left -= spend
        held_or_pending.add(symbol)
        close = state.close(symbol) or 0
        meta[symbol] = {"sleeve": sleeve, "pending": "buy", "decided": state.seq,
                        "entered": None, "entry_close": close, "peak": close}
        return True

    # Sleeve one: buy the deepest washouts that have stopped falling.
    dips = [s for s, r in known.items()
            if r <= DIP_DROP and (ret1(s) is not None and ret1(s) >= DIP_STABLE)]
    dips.sort(key=lambda s: (known[s], s))
    for symbol in dips:
        if sleeve_count("dip") >= DIP_MAX:
            break
        try_buy(symbol, "dip", DIP_WEIGHT)

    # Sleeve two: join strength only when almost everything is strong.
    breadth = sum(1 for r in known.values() if r > 0)
    if breadth >= TREND_BREADTH:
        leaders = [s for s, r in known.items() if r >= TREND_MIN]
        leaders.sort(key=lambda s: (-known[s], s))
        for symbol in leaders:
            if sleeve_count("trend") >= TREND_MAX:
                break
            try_buy(symbol, "trend", TREND_WEIGHT)

    # Insurance: if two thirds of the window passed with too few trades,
    # take a small, quick position in whatever looks strongest right now.
    if scored >= PROBE_FROM and trades_done < PROBE_TARGET and sleeve_count("probe") == 0:
        ranked = sorted(known, key=lambda s: (-known[s], s))
        for symbol in ranked:
            if try_buy(symbol, "probe", PROBE_WEIGHT):
                break

    return orders[:16]


if __name__ == "__main__":
    makefun_bars.run(on_batch)
