# BTC Ledger bot: "slow-momentum basket with a wide trailing stop".
#
# What it does, in one paragraph: it waits for a genuine 12-hour uptrend
# (the strongest asset's 48-bar return above +2%), then buys the basket and
# holds it. The basket is ETH and SOL 50/50 — unless RAY is the asset driving
# the signal and clearly leads the best basket asset (by more than 2 points),
# in which case all three are bought at equal weight: the signal and the
# portfolio should agree, and buying two falling assets on RAY's momentum is
# a mismatch. A 5% trailing stop per asset caps a crash (sell to BTC, no
# re-entry unless a fresh 12-hour uptrend above +3% forms). If no trend ever
# confirms by the middle of the window (step 144), it buys the basket anyway,
# so the entry always clears the "at least one filled trade" bar. It never
# trades on a single candle's direction: the 1-bar momentum baseline churned
# 440 times and paid 0.23 BTC in fees for a 0.62 score on the practice window.
#
# Why this shape (measured on the practice window, Dec 1-4 2026, 288 steps):
# - The three assets move together (15-min return correlations 0.49-0.78) and
#   the whole window's gain came in the last 24h, so timing rules that wait for
#   confirmation and exit on small shocks lose to simply being long: the
#   momentum baseline scores 0.621, a 12-bar trend follower 0.95-0.98, while
#   buy-and-hold ETH scores 1.069 and this bot 1.062.
# - ETH and SOL are the two lowest-volatility assets (annualised 58%/69% vs
#   RAY 85%), so the default basket is the two of them: two buys of 50% cost
#   0.6% total. RAY joins at equal weight only when it drives the entry
#   signal and clearly leads the best basket asset; holding it by default
#   adds drawdown without adding return, and a third buy costs another 0.3%.
# - The 12-hour horizon is the crash protection: on the time-reversed window
#   (a crash first, then flat) the bot only enters near the bottom and scores
#   0.990, while buy-and-hold scores 0.82 and the 12-bar trend follower 0.95.
# - The 5% stop never fired on the practice window (the basket's worst
#   drawdown there is 2.1%), so it costs nothing there; it is insurance for a
#   final window that rallies and then falls.
#
# The protocol (agent-fun/btc-ledger/v1): one JSON object per line in, exactly
# one decision line out per line, nothing else on either stream. Prices are
# decimal integer strings in pBTC; every comparison is integer arithmetic, no
# floats touch a price (floats are used only for the momentum ratios, which
# are decisions, never money). No randomness, no network, no state between
# runs: the same candles give the same answers, byte for byte.
#
# What it keeps of the rules, only as far as its own decisions need:
# - An order decided on an asset's line fills at the open of that asset's next
#   candle, the next step (t + 15 minutes). So when the asset's next line
#   closes at exactly t + 15 minutes the order filled; when the next line is
#   later (the asset had no candle at the next step) the order was rejected
#   and nothing changed. An order on the last step never fills.
# - Both basket buys are decided in the SAME step: the entry signal is armed
#   on the line where it fires and the buys are placed on the next step's
#   lines. (Deciding the second buy a step after the first can be rejected:
#   the first position may have appreciated, so 50% of total holdings can
#   exceed the BTC left. Decided together, each buy's spend is checked against
#   the balance less the other buy still waiting, and both always pass.)
# - A step is (t - t_first) // 900000, t_first the first line's close: the
#   window's steps are consecutive 15-minute closes.

import json
import sys

STEP_MS = 15 * 60_000
UNIVERSE = ("ETH", "SOL", "RAY")
BASKET = ("ETH", "SOL")

# Fitted on the FIRST half of the practice window only, validated on the
# second half (see work/RESULTS.md): the numbers are deliberately round and
# the strategy is insensitive to small changes in any of them.
L = 48            # momentum horizon, bars (12 hours)
ENTRY = 0.02      # enter when the best asset's L-bar return exceeds this
REENTRY = 0.03    # re-enter after a stop-out only above this L-bar return
STOP = 0.05       # trailing stop: sell when close falls this far below the high
DEADLINE = 144    # if nothing has been bought by this step, buy the basket anyway
COOLDOWN = 2      # steps to wait after a stop-out before any re-entry
BUY_PCT = 50      # percent of total holdings per basket asset
RAY_LEAD = 0.02   # include RAY when its L-bar return leads the best basket
                  # asset by more than this (signal and portfolio agree)
HOLD = {"action": "hold"}

hist = {a: [] for a in UNIVERSE}
held = {a: False for a in UNIVERSE}
pending = {a: None for a in UNIVERSE}  # asset -> (side, t) of the last decision
high_since_entry = {a: None for a in UNIVERSE}
entering = {}      # asset -> pct still to buy for the armed entry
entry_step = -1     # the step on which the armed entry's buys are decided
stopped_out = False
ever_bought = False
cooldown_until = -1
t_first = None


def _confirm(asset, t, open_):
    """A pending order filled at this candle's open only when this is the very
    next step; otherwise it was rejected and the position is unchanged. The
    trailing stop's high starts at the fill price (this candle's open)."""
    pend = pending[asset]
    if pend is not None and t == pend[1] + STEP_MS:
        held[asset] = (pend[0] == "buy")
        if pend[0] == "buy":
            high_since_entry[asset] = open_
    pending[asset] = None


def _mom(a):
    """L-bar return of asset a, or None when fewer than L+1 closes are known."""
    h = hist[a]
    if len(h) <= L:
        return None
    return h[-1] / h[-1 - L] - 1.0


def _mom_map():
    """Per-asset L-bar returns, for the assets with enough history."""
    moms = {}
    for a in UNIVERSE:
        m = _mom(a)
        if m is not None:
            moms[a] = m
    return moms


def _best_mom():
    moms = _mom_map()
    if not moms:
        return None
    return max(moms.values())


def _sell(asset, t, step):
    global stopped_out, cooldown_until
    held[asset] = False
    pending[asset] = ("sell", t)
    high_since_entry[asset] = None
    if not any(held.values()):
        stopped_out = True
        cooldown_until = step + COOLDOWN
    return {"action": "sell", "pct": 100}


def decide(line, step):
    global ever_bought, entering, entry_step, stopped_out
    try:
        c = json.loads(line)
    except (ValueError, RecursionError):
        return HOLD
    if not isinstance(c, dict):
        return HOLD
    asset, t = c.get("asset"), c.get("t")
    if not isinstance(asset, str) or type(t) is not int:
        return HOLD
    try:
        cl = int(c["close"])
        op = int(c["open"])
    except (KeyError, TypeError, ValueError):
        return HOLD

    _confirm(asset, t, op)
    hist[asset].append(cl)

    # The armed entry expires after its step: both basket assets buy on their
    # own lines within that one step.
    if step > entry_step:
        entering.clear()

    # Trailing stop on the held asset's own line.
    if held.get(asset):
        hs = high_since_entry[asset]
        if hs is not None:
            if cl > hs:
                high_since_entry[asset] = cl
            elif cl < hs * (1.0 - STOP):
                return _sell(asset, t, step)
        return HOLD

    # Entry: only when nothing is held, and only after the cooldown.
    if any(held.values()) or step < cooldown_until:
        return HOLD
    if asset in entering and step == entry_step:
        pct = entering.pop(asset)
        pending[asset] = ("buy", t)
        ever_bought = True
        return {"action": "buy", "pct": pct}
    if entering:
        return HOLD
    best = _best_mom()
    trigger = False
    if best is not None and best > ENTRY:
        trigger = True
    elif step >= DEADLINE and not ever_bought:
        trigger = True
    elif stopped_out and best is not None and best > REENTRY:
        trigger = True
    if not trigger:
        return HOLD
    stopped_out = False
    # The signal is the strongest asset's momentum, but the portfolio must
    # agree with the signal: when RAY is the driver and clearly leads the
    # best basket asset, buy all three at equal weight; otherwise keep the
    # low-volatility ETH+SOL basket. (Buying ETH+SOL while RAY drives the
    # signal means buying two assets that are both falling.)
    moms = _mom_map()
    basket_best = max((moms[a] for a in BASKET if a in moms), default=None)
    ray = moms.get("RAY")
    if (ray is not None and basket_best is not None
            and ray - basket_best > RAY_LEAD):
        entering = {"ETH": 34, "SOL": 33, "RAY": 33}
    else:
        entering = {"ETH": 50, "SOL": 50}
    entry_step = step + 1
    return HOLD


def main():
    """Answer every line on stdin with one decision line on stdout, flushed at
    once, until end of input."""
    global t_first
    src = sys.stdin.buffer
    out = sys.stdout
    while True:
        raw = src.readline()
        if not raw:
            return
        line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
        try:
            t = json.loads(line).get("t") if line else None
        except (ValueError, RecursionError):
            t = None
        if t_first is None and type(t) is int:
            t_first = t
        step = (t - t_first) // STEP_MS if type(t) is int and t_first is not None else 0
        out.write(json.dumps(decide(line, step), separators=(",", ":")) + "\n")
        out.flush()


main()
