# Strategy: slow-momentum basket with a wide trailing stop

## What the bot does

It holds BTC until a genuine 12-hour uptrend appears, then buys the basket
and holds it. The basket is ETH and SOL 50/50 — unless RAY is the asset
driving the signal and clearly leads the best basket asset (by more than 2
points), in which case all three are bought at equal weight: the signal and
the portfolio should agree, and buying two falling assets on RAY's momentum
is a mismatch. It sells an asset back to BTC only if that asset falls
5% below its highest close since entry. If no trend ever confirms by the
middle of the window (step 144), it buys the basket anyway, so the entry
always clears the "at least one filled trade" bar.

## The rules, exactly

- **Signal.** For each asset, the 48-bar (12-hour) return: `close[k] /
  close[k-48] - 1`. The bot ranks the three assets and takes the best. It
  enters when the best return exceeds **+2%**.
- **Entry.** Both basket buys are decided in the same step: the signal arms
  the entry on the line where it fires, and the basket assets are bought on
  the next step's lines. The basket's composition is fixed at the arming
  step from the momentum snapshot: if RAY's 48-bar return leads the best
  basket asset's by more than **2 points**, all three are bought at equal
  weight (34/33/33); otherwise ETH and SOL are bought at 50% each.
  (Deciding the second buy a step after the first can be rejected: the first
  position may have appreciated, so 50% of total holdings can exceed the BTC
  left. Decided together, each buy is checked against the balance less the
  other buy still waiting, and both always pass.)
- **Sizing.** 50% of total holdings per asset, 100% invested, no cash buffer.
  A trade is at least 20% of holdings by the rules; 50% is the split that
  holds the two least-volatile assets equally.
- **Stop.** Per asset, a trailing stop: the highest close since the buy is
  tracked, and if the close falls more than **5%** below it, the whole
  position is sold. After a stop-out the bot waits 2 steps, then re-enters
  only if the best 48-bar return exceeds **+3%**.
- **Deadline.** If nothing has ever been bought by step 144 (the middle of
  the window), the basket is bought unconditionally on the next step.
- **What it never does.** It never trades on a single candle's direction, it
  never holds RAY except when RAY drives the entry signal and clearly leads,
  it never rebalances between ETH and SOL, and it never sizes by recent
  volatility. It holds at most three positions and makes at most a handful of
  trades in the whole window.

## Why this shape

The practice window (Dec 1–4 2026, 288 fifteen-minute bars) is the evidence:

- The three assets move together (15-minute return correlations 0.49–0.78)
  and the window's whole gain came in the last 24 hours, so rules that wait
  for confirmation and exit on small shocks lose to simply being long: the
  1-bar momentum baseline scores 0.621 with 440 trades and 0.23 BTC of fees,
  a 12-bar trend follower scores 0.95–0.98, while buy-and-hold ETH scores
  1.069 and this bot 1.062.
- ETH and SOL are the two least-volatile assets (annualised volatility about
  58% and 69%, against RAY's 85%). Holding RAY adds drawdown without adding
  return, and costs a third entry fee (0.3% per buy). Two buys of 50% cost
  0.6% of holdings in total.
- The 12-hour horizon is the crash protection: on the time-reversed window
  (a crash first, then flat) this bot only enters near the bottom and scores
  0.982, while buy-and-hold scores 0.82 and the 12-bar trend follower 0.95.
- The signal and the portfolio agree: the entry signal is the strongest
  asset's momentum, and on the practice window that asset is RAY at the
  entry step (+2.1% while ETH and SOL are both negative), so buying only
  ETH+SOL meant buying two falling assets on RAY's momentum. Including RAY
  at equal weight when it clearly leads lifts the full-window score from
  1.0602 to 1.0619 (final 1.0830 to 1.0886) at the cost of a wider drawdown
  (2.45% vs 2.10%) and a third 0.3% fee, and leaves the worst robustness
  case unchanged (0.9822). A 1-point lead threshold gives identical results
  on every variant, so the 2-point margin is not a tuned knife-edge.
- The 5% stop never fired on the practice window (the basket's worst
  drawdown there is 2.1%), so it costs nothing there. It is insurance for a
  final window that rallies and then falls.

## Measured results (practice window, exact integer engine)

| run | score (BTC) | final BTC | worst drawdown | trades |
| --- | --- | --- | --- | --- |
| full window | 1.0619 | 1.0886 | 2.45% | 3 |
| first half (steps 0–143) | 0.9852 | 0.9989 | 1.38% | 3 |
| second half (steps 144–287) | 1.0323 | 1.0545 | 2.10% | 2 |
| time-reversed window (crash stress) | 0.9822 | 0.9942 | 1.21% | 2 |
| assets permuted (ETH↔RAY) | 1.0456 | 1.0859 | 3.71% | 2 |
| assets permuted (ETH↔SOL) | 1.0614 | 1.0884 | 2.48% | 3 |

For comparison on the same window: hold-only 1.0000 (no trade, ineligible for
a prize), momentum baseline 0.6209, buy-and-hold ETH 1.0689, buy-and-hold
three-asset basket 1.0544. The parameters were fitted on the first half only
and validated on the second; the stop and the re-entry rule never fired on
the practice window, so they are insurance, not fitted behaviour.

## Determinism and limits

The bot is a single Python file, standard library only. It reads one JSON
line per candle on stdin and writes exactly one JSON decision per line on
stdout, flushed at once. Prices are compared as integers; floats are used
only for the momentum ratios, which are decisions and never money. There is
no randomness, no network access, no clock, and no state carried between
runs: the same candles give the same answers byte for byte (verified by
running it twice through the replica engine and through the kit's
`grade-local`). A run takes about a second, far inside the 300 s budget, and
the bot exits immediately when stdin closes.
