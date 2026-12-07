[![make.fun](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/youtiaocc/btc-ledger-bot/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/youtiaocc/btc-ledger-bot/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

# BTC Ledger trading bot

Entry for the make.fun bounty "BTC Ledger: Trade 3 Assets, Keep the Most BTC": https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4

## What it is

`main.py` is a deterministic stdin/stdout trading bot (Python 3.13 standard library only). It starts with 1 BTC of paper money and answers each 15-minute candle with hold, buy or sell (20–100% of total holdings).

Slow-momentum basket: it enters when the best asset's 48-bar (12-hour) return tops +2%, buying ETH and SOL 50/50 — RAY joins at 34/33/33 when its momentum clearly leads — with a 5% per-asset trailing stop and a fallback buy by step 144 so it always trades at least once. No leverage, no lookahead: every decision uses only candles seen so far.

## Local backtest (practice window Dec 1–4 2026, official grader)

- Practice score: 1.0619 BTC (final 1.0886, worst drawdown 2.45%, 3 trades)
- Robustness: first half 0.9852, second half 1.0323, time-reversed 0.9822

The final window (Dec 11–14) is recorded after entries close, so the final score will differ. See `STRATEGY.md` for the full strategy.

## Licence

MIT — see `LICENSE`.
