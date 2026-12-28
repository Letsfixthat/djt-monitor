# BTC15 alert scorecard

lean: 143 settled, won 130 (91%) vs model's 88%; paper P&L +12.2c/contract (+/-2.4c) over 143 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 5 | 80% | 88% | +2.0c |
| Against alert | 0 | - | - | - |
| No break | 67 | 91% | 89% | +10.9c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 54 | 93% | 91% | 84% | +12.3c |
| Not tagged | 18 | 83% | 84% | 78% | +4.4c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
| 2026-12-28T21:06:03Z | lean | 1:00-1:15 PM PT | yes | 81% | 70c | none | yes | +27c |
| 2026-12-28T20:52:25Z | lean | 12:45-1:00 PM PT | no | 90% | 80c | none | yes | -83c |
| 2026-12-28T20:24:54Z | lean | 12:15-12:30 PM PT | yes | 97% | 86c | agrees | yes | +11c |
| 2026-12-28T07:51:25Z | lean | 11:45-12:00 AM PT | yes | 78% | 63c | none | yes | +34c |
| 2026-12-28T06:50:25Z | lean | 10:45-11:00 PM PT | yes | 95% | 85c | none | yes | +12c |
| 2026-12-28T06:36:02Z | lean | 10:30-10:45 PM PT | no | 95% | 76c | none | no | +21c |
| 2026-12-28T05:23:26Z | lean | 9:15-9:30 PM PT | yes | 88% | 79c | none | yes | +18c |
| 2026-12-28T01:35:28Z | lean | 5:30-5:45 PM PT | no | 97% | 81c | none | no | +16c |
| 2026-12-28T01:06:30Z | lean | 5:00-5:15 PM PT | yes | 95% | 84c | none | yes | +13c |
| 2026-12-27T23:05:56Z | lean | 3:00-3:15 PM PT | no | 92% | 75c | none | no | +22c |
| 2026-12-27T22:24:22Z | lean | 2:15-2:30 PM PT | no | 100% | 87c | none | no | +10c |
| 2026-12-27T21:37:31Z | lean | 1:30-1:45 PM PT | no | 98% | 88c | none | no | +9c |
| 2026-12-27T21:21:54Z | lean | 1:15-1:30 PM PT | no | 89% | 75c | none | no | +22c |
| 2026-12-27T20:50:40Z | lean | 12:45-1:00 PM PT | no | 90% | 75c | none | no | +22c |
| 2026-12-27T18:06:23Z | lean | 10:00-10:15 AM PT | no | 83% | 75c | none | yes | -78c |
| 2026-12-26T22:20:01Z | lean | 2:15-2:30 PM PT | no | 93% | 77c | none | no | +20c |
| 2026-12-26T21:51:05Z | lean | 1:45-2:00 PM PT | yes | 85% | 72c | none | yes | +25c |
| 2026-12-26T21:35:45Z | lean | 1:30-1:45 PM PT | no | 89% | 74c | none | no | +23c |
| 2026-12-26T21:05:18Z | lean | 1:00-1:15 PM PT | no | 86% | 76c | none | no | +21c |
| 2026-12-25T21:36:56Z | lean | 1:30-1:45 PM PT | yes | 83% | 76c | none | yes | +21c |
| 2026-12-25T01:24:22Z | lean | 5:15-5:30 PM PT | no | 82% | 72c | none | no | +25c |
| 2026-12-24T22:20:00Z | lean | 2:15-2:30 PM PT | yes | 99% | 89c | none | yes | +8c |
| 2026-12-24T22:05:53Z | lean | 2:00-2:15 PM PT | yes | 96% | 76c | none | yes | +21c |
| 2026-12-24T21:05:35Z | lean | 1:00-1:15 PM PT | no | 83% | 70c | none | no | +27c |
| 2026-12-24T00:40:42Z | lean | 4:30-4:45 PM PT | no | 75% | 67c | none | no | +30c |
| 2026-12-24T00:20:44Z | lean | 4:15-4:30 PM PT | yes | 79% | 72c | agrees | yes | +25c |
| 2026-12-23T20:50:13Z | lean | 12:45-1:00 PM PT | no | 98% | 87c | none | no | +10c |
| 2026-12-23T20:37:04Z | lean | 12:30-12:45 PM PT | yes | 82% | 69c | none | yes | +28c |
| 2026-12-23T20:21:23Z | lean | 12:15-12:30 PM PT | yes | 84% | 75c | none | yes | +22c |
| 2026-12-23T02:05:07Z | lean | 6:00-6:15 PM PT | no | 100% | 92c | none | no | +5c |
