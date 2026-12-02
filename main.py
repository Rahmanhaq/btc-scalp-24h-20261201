"""BTC 24h race bot: dip-reversion + trend rider, one small position at a time.

Strategy (built fresh for btc-race-24h-20261201-1800; see STATUS.md for the
measured evidence behind every number):

  * DIP leg ($250): after a sharp 5-minute dip (close down >= 30 bps over
    5 bars) while the 1-hour and 4-hour trend are not falling hard
    (r60 >= -40 bps, r240 >= -50 bps), buy the dip. Exit at +100 bps
    take-profit, -40 bps stop, or after 120 bars. Dips revert on this
    tape (a <= -30 bps 5m dip averages +34 bps over the next 30 bars
    on the dev window), but only when the wider trend is not down.
  * RIDER leg ($300): after a strong hour (r60 >= +100 bps) while the
    4-hour trend is up (r240 >= 0), ride the move. No take-profit:
    exit on a -150 bps trailing stop from the highest close since
    entry, a -120 bps hard stop vs entry cost, or after 600 bars.
    Riding captures the multi-hour rallies that dominate these
    windows; the trailing stop is the only loss control it needs.
  * One position at a time, whole-position exits only (no partial
    sells, so no below-min-notional trap), 15-bar cooldown after a
    position closes so a dip cascade is not re-bought bar after bar.
  * Every comparison is integer arithmetic on the bar closes, so two
    executions on the same bars produce byte-identical replies. No
    clock, no environment, no randomness, no network, stdlib only.

Fills land one bar after the decision (the harness's latency), at the
next bar's open plus fee/slippage/impact, so every entry already pays
roughly 13-17 bps a round trip at these sizes; that is why entries are
rare and exits are wide. max_slippage_bps is 100 on every order.

Leg state (kind / entry_cost / peak / held) is cleared only when the
account shows no position: a sell the harness rejects leaves the leg
intact, so the exit is simply retried on the next bar while its
condition still holds. The 15-bar cooldown likewise starts only when
a held position actually closes, never on a buy the harness rejected.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"

# --- dip leg ---
DIP_D_BPS = 30        # 5-bar dip that triggers a buy
DIP_G60_BPS = -40     # 60-bar return must be at least this (not falling hard)
DIP_G240_BPS = -50    # 240-bar return must be at least this
DIP_SIZE = 250_000_000       # micro-USDC ($250)
DIP_TP_BPS = 100
DIP_SL_BPS = 40
DIP_MAX_HOLD = 120    # bars

# --- rider leg ---
RIDER_E60_BPS = 100   # 60-bar return that triggers a ride
RIDER_SIZE = 300_000_000     # micro-USDC ($300)
RIDER_TRAIL_BPS = 150
RIDER_HS_BPS = 120
RIDER_MAX_HOLD = 600  # bars

COOLDOWN_BARS = 15
MAX_SLIPPAGE_BPS = 100
WARMUP_NEED = 241     # bars of closes before any signal (r240 needs 241)

closes = []           # closes as ints (price_scale units), oldest first
held = 0              # bars the current position has been held
cooldown = 0          # bars left before a new entry is allowed
kind = None           # "dip" | "rider" | None
peak = 0              # highest close since entry (same units as closes)
entry_cost = 0        # micro-USDC spent on the current position
had_pos = False       # whether the previous batch showed a position


def _at_least(now, then, bps):
    """now/then - 1 >= bps/10000, in integers: now*10000 >= then*(10000+bps)."""
    return now * 10000 >= then * (10000 + bps)


def _at_most(now, then, bps):
    """now/then - 1 <= bps/10000, in integers: now*10000 <= then*(10000+bps)."""
    return now * 10000 <= then * (10000 + bps)


def on_batch(state, batch):
    global held, cooldown, kind, peak, entry_cost, had_pos
    bar = state.latest.get(SYMBOL)
    if bar is not None:
        closes.append(int(bar["c"]))
    if state.warming_up:
        return []
    pos = state.positions.get(SYMBOL)
    if pos is None:
        if had_pos:
            # A held position just closed (our sell filled): pace the
            # next entry. A buy the harness rejected sets kind without
            # ever holding, so it must not start a cooldown here.
            cooldown = COOLDOWN_BARS
        had_pos = False
        kind = None
        entry_cost = 0
        held = 0
    else:
        had_pos = True
        held += 1
        c = closes[-1]
        if c > peak:
            peak = c
        value = state.value(SYMBOL, pos.qty)
        exit_now = False
        if kind == "dip":
            if (value * 10000 >= entry_cost * (10000 + DIP_TP_BPS)
                    or value * 10000 <= entry_cost * (10000 - DIP_SL_BPS)
                    or held >= DIP_MAX_HOLD):
                exit_now = True
        elif kind == "rider":
            if (c * 10000 <= peak * (10000 - RIDER_TRAIL_BPS)
                    or value * 10000 <= entry_cost * (10000 - RIDER_HS_BPS)
                    or held >= RIDER_MAX_HOLD):
                exit_now = True
        if exit_now:
            # Leg state stays until the account shows the position gone,
            # so a rejected sell is retried while its condition holds.
            return [{"side": "sell", "symbol": SYMBOL, "qty": pos.qty,
                     "max_slippage_bps": MAX_SLIPPAGE_BPS}]
        return []
    # Flat: look for an entry.
    if cooldown > 0:
        cooldown -= 1
    if len(closes) < WARMUP_NEED or cooldown > 0:
        return []
    c = closes[-1]
    c5 = closes[-6]
    c60 = closes[-61]
    c240 = closes[-241]
    size = 0
    leg = None
    if (_at_most(c, c5, -DIP_D_BPS)
            and _at_least(c, c60, DIP_G60_BPS)
            and _at_least(c, c240, DIP_G240_BPS)):
        size, leg = DIP_SIZE, "dip"
    elif _at_least(c, c60, RIDER_E60_BPS) and c >= c240:
        size, leg = RIDER_SIZE, "rider"
    if size == 0:
        return []
    size = min(size, state.cash)
    if size < 1_000_000:  # below the $1 minimum notional: buy nothing
        return []
    kind = leg
    entry_cost = size
    peak = c
    held = 0
    return [{"side": "buy", "symbol": SYMBOL, "notional_quote_units": size,
             "max_slippage_bps": MAX_SLIPPAGE_BPS}]


makefun_bars.run(on_batch)
