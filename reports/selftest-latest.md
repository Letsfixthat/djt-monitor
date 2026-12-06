# BTC15 selftest

```
PASS  fair-value formula matches simulation  (worst gap 0.012)
PASS  model is informative  (log loss 0.487 vs coin flip 0.693)
PASS  probabilities are calibrated  (worst bin gap 0.031)
PASS  no fake momentum edge selected  (chose fair_value)
PASS  edge test catches a mispriced market  (189 trades, +9.4c avg, t=+2.7)
PASS  basis noise estimated  ($1.98)
PASS  no false edge vs a well-priced market  (17 trades, t=-0.27)
PASS  found a test window  
PASS  live session sends exactly one alert per window  (['BTC 15m: YES (at/above) up to 86c'])
PASS  alert picks the underpriced side  
PASS  scorecard grades the alert  (pnl 0.1800)
PASS  session pushes start/end notices  
```

ALL PASSED
