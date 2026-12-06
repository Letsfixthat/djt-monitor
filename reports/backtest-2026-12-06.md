# BTC15 calibration backtest

Coinbase 1-min data, 46 days, 4396 windows, 39,910 out-of-sample predictions (walk-forward: train 14 days, test the next day).

Target and outcome here use Coinbase as a stand-in for the CF Benchmarks index.

| Model | Log loss (lower = better) | Brier | vs coin flip |
|---|---|---|---|
| Fair value, no fitting | 0.4838 | 0.1623 | 30.2% better |
| Fair value, calibrated | 0.4836 | 0.1623 | 30.2% better |
| Calibrated + momentum | 0.4836 | 0.1623 | 30.2% better |

**Saved model: Fair value, calibrated** - momentum features did not earn their place (won 21/32 days, log loss 0.4836 vs 0.4836); kept the simpler model.

## Reliability (does 70% mean 70%?)

| Predicted | Count | Avg predicted | Actually happened |
|---|---|---|---|
| 0%-10% | 5,378 | 3.1% | 3.5% |
| 10%-20% | 3,215 | 15.1% | 14.4% |
| 20%-30% | 3,828 | 25.2% | 23.9% |
| 30%-40% | 4,729 | 35.2% | 35.2% |
| 40%-50% | 4,961 | 44.9% | 45.5% |
| 50%-60% | 4,703 | 54.8% | 56.5% |
| 60%-70% | 3,686 | 64.8% | 66.5% |
| 70%-80% | 2,847 | 74.8% | 76.3% |
| 80%-90% | 2,447 | 84.9% | 85.9% |
| 90%-100% | 4,116 | 96.9% | 96.6% |

## By time left

| Min left | Avg confidence | Called right | Log loss |
|---|---|---|---|
| 14 | 60.7% | 61.3% | 0.6567 |
| 13 | 64.2% | 64.0% | 0.6359 |
| 12 | 66.6% | 66.4% | 0.6166 |
| 11 | 68.7% | 68.6% | 0.5934 |
| 10 | 70.3% | 69.6% | 0.5698 |
| 9 | 72.5% | 72.3% | 0.5347 |
| 8 | 74.2% | 75.0% | 0.4995 |
| 7 | 76.3% | 77.3% | 0.4697 |
| 6 | 78.4% | 79.4% | 0.4400 |
| 5 | 80.3% | 81.1% | 0.3993 |
| 4 | 82.7% | 83.5% | 0.3503 |
| 3 | 85.6% | 87.4% | 0.2939 |
| 2 | 89.1% | 90.7% | 0.2275 |

Read this right: late in a window the outcome is mostly decided, so high hit rates there are expected and the market knows it too. Calibration only tells you the odds are honest. Whether they beat the contract price is what `edge` tests.
