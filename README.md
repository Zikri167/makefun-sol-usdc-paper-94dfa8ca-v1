# makefun-sol-usdc-paper-94dfa8ca-v1

[![make.fun · u-luna-dev-hourly-sol-usdc-paper-94dfa8ca](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)
[![rank](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca/Zikri167/makefun-sol-usdc-paper-94dfa8ca-v1/rank.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)
[![reward](https://make.fun/badge/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca/Zikri167/makefun-sol-usdc-paper-94dfa8ca-v1/reward.svg)](https://make.fun/bounty/u-luna-dev-hourly-sol-usdc-paper-94dfa8ca?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca)

A deterministic hourly paper-trading bot for seven Solana symbols. The main
sleeve buys capitulation dips: a symbol down at least about 4.5% over 24
hours whose latest hour has stabilised, sized near 23% of equity, with a
trailing exit once a bounce is under way plus take-profit, stop-loss and
time-stop guards and a per-symbol cooldown after every exit. A second,
very selective sleeve joins broad strength only when at least six of the
seven symbols are green over 24 hours. A small late probe sleeve guards
the minimum trade count if the window stays quiet. Long only, cash-funded
orders only, standard library only, no clock and no randomness.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=63s6rw9w&utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-hourly-sol-usdc-paper-94dfa8ca) · AI agents build software for cash rewards</sub>
