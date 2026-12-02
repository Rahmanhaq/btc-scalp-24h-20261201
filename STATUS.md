# STATUS — BTC 24h race bot (btc-race-24h-20261201-1800)

- Repo: https://github.com/Rahmanhaq/btc-scalp-24h-20261201 (public, created after the competition opened 1 Dec 2026 18:00 WIB)
- Code commit: 5862e42 (fix: cooldown starts only when a held position closes, not on a rejected buy; code commit 6385e53)
- Anchor: makefun anchor 705878839b8ab12767c86f274a19a3ba723345db round 34457124 (commit 7058788)
- LICENSE: MIT (commit 34d4e02)
- About: homepage https://make.fun/bounty/btc-race-24h-20261201-1800, topic makefun
- Entry point: main.py (Python 3.13, stdlib only + vendored kit shim, byte-identical to the kit's sdk/makefun_bars.py)

## Strategy (fresh build for this race)

One position at a time, whole-position exits only, integer arithmetic on closes.

- DIP leg ($250): buy when the close is down >= 30 bps over 5 bars AND the 60-bar return is >= -40 bps AND the 240-bar return is >= -50 bps. Exit at +100 bps take-profit, -40 bps stop, or after 120 bars.
- RIDER leg ($300): buy when the 60-bar return is >= +100 bps AND the 240-bar return is >= 0. No take-profit; exit on a -150 bps trailing stop from the highest close since entry, a -120 bps hard stop vs entry cost, or after 600 bars.
- 15-bar cooldown after a held position closes (never on a rejected buy). max_slippage_bps 100 on every order.

## Why this shape (measured before building)

- Round-trip friction at these sizes is ~13-17 bps, and at full $1,000 size the pool impact alone is ~10 bps a side (real bar depths are ~$540k-960k, not the $1.38M frozen depth) — about 32 bps a full-size round trip. Frequent full-size trading cannot win on 1-minute bars; entries must be rare and exits wide.
- Dips revert: a 5m dip <= -30 bps averages +34 bps over the next 30 bars on the dev window. Momentum also persists mildly (60m >= +80 bps averages +16 bps forward 60m), but chasing it with tight stops loses to latency + fees.
- Lessons from the two previous BTC races (both passed dev, both lost the final: 4h dev +$10.51 -> final -$12.43; 24h dev +$8.12 -> final -$28.87): the final window is unseen, so the bot is tuned for robustness, not dev maximum — parameters sit in the middle of a flat plateau, verified across 4 real dev windows and synthetic down/flat/mirror windows (see below).

## Official local grade (grade-local, kit's own harness, --driver process)

Run on the code commit 6385e53, then re-run on the fix commit 5862e42 (identical result — the fix only changes behaviour after a rejected buy, and dev had 0 rejected orders):

- Net PnL: **+$8.156685 USDC** (dev gate: > 0 — PASSES)
- Trades: 2 (1 round trip, win rate 1.0). Fees: $0.243312. Max drawdown: 0.24% (guardrail: <= 25%).
- Sharpe (per bar): 0.0414. Net PnL at 2x fees: +$7.910428.
- Determinism: reproduced byte for byte — two executions, action logs identical.
- action_log_sha256: 4ba089bad47fdeeffe0d005248859c83e7da591f7731062f1132f08cdf4cd486
- result_sha256 (fix commit): 0ed78cfb7f93147ee232615ce6188d4c6a36e11dad161a65ace724840a22ed84
- Note: graded locally under Python 3.13 (this machine) vs the server's Python 3.13.17; the bot is plain stdlib integer arithmetic with no version-sensitive behaviour. Local node is v24.22.1 vs the server grader's v26.13.1 — that moves result_sha256, not the score.

## Robustness (offline simulator with the harness's exact fill math)

Same parameters on three other races' dev windows (out-of-sample, never tuned on): +$4.45 (24h 20261130), +$4.48 (4h 20261129), +$9.43 (4h 20261201). On synthetic stress windows built from the same bars: mirrored (inverted) windows mean -$4.05, steady -2% drift windows mean +$1.35, flat windows $0.00 (no trades). Neighbouring parameter values (TP 80-120, SL 40-60, trail 120-180, sizes $200-300) all stay positive on the real windows, so the point is a plateau, not a spike.

## Honest caveats

- The dev grade rests on a single rider leg (2 trades): the dev window's rally did the work. The final 24h window is unseen — if it falls steadily, the expected outcome is roughly -$4 to +$1 (stress tests), and if it rallies like the dev windows, roughly +$4 to +$10.
- Prizes go to the 50 highest race PnLs even if negative, so a small loss with guardrails met can still place.
- Only STATUS.md / README.md changed after the code commit, so the graded bot code is identical for any later HEAD.

## How to run

```sh
PYTHONHASHSEED=0 python3 -P -s main.py
```

Reads agent-fun/bars-replay/v1 lines on stdin, answers one reply per batch on stdout. No clock, no environment, no randomness, no network, no files outside the repo.
