# BTC15 alert scorecard

lean: 124 settled, won 113 (91%) vs model's 87%; paper P&L +12.7c/contract (+/-2.6c) over 124 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 4 | 75% | 86% | -0.3c |
| Against alert | 0 | - | - | - |
| No break | 49 | 92% | 89% | +11.8c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 41 | 90% | 91% | 84% | +10.1c |
| Not tagged | 12 | 92% | 83% | 78% | +13.5c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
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
| 2026-12-23T01:50:13Z | lean | 5:45-6:00 PM PT | no | 88% | 80c | none | no | +17c |
| 2026-12-23T01:07:47Z | lean | 5:00-5:15 PM PT | no | 85% | 76c | none | no | +21c |
| 2026-12-22T20:25:35Z | lean | 12:15-12:30 PM PT | yes | 100% | 91c | none | yes | +6c |
| 2026-12-22T00:37:33Z | lean | 4:30-4:45 PM PT | no | 92% | 81c | none | yes | -84c |
| 2026-12-21T06:06:49Z | lean | 10:00-10:15 PM PT | no | 81% | 67c | none | no | +30c |
| 2026-12-21T05:35:45Z | lean | 9:30-9:45 PM PT | no | 82% | 71c | none | no | +26c |
| 2026-12-21T05:08:59Z | lean | 9:00-9:15 PM PT | no | 87% | 71c | none | no | +26c |
| 2026-12-21T04:20:29Z | lean | 8:15-8:30 PM PT | yes | 86% | 76c | none | yes | +21c |
| 2026-12-21T02:51:09Z | lean | 6:45-7:00 PM PT | no | 92% | 72c | none | no | +25c |
| 2026-12-21T02:06:12Z | lean | 6:00-6:15 PM PT | no | 90% | 69c | agrees | yes | -72c |
| 2026-12-21T01:05:08Z | lean | 5:00-5:15 PM PT | no | 98% | 87c | none | no | +10c |
| 2026-12-20T22:51:04Z | lean | 2:45-3:00 PM PT | no | 93% | 85c | none | no | +12c |
| 2026-12-20T22:36:40Z | lean | 2:30-2:45 PM PT | no | 99% | 92c | none | no | +5c |
| 2026-12-20T21:05:00Z | lean | 1:00-1:15 PM PT | yes | 82% | 65c | none | yes | +32c |
| 2026-12-20T20:50:23Z | lean | 12:45-1:00 PM PT | no | 86% | 73c | none | no | +24c |
| 2026-12-20T20:09:00Z | lean | 12:00-12:15 PM PT | yes | 85% | 77c | none | yes | +20c |
| 2026-12-19T22:54:08Z | lean | 2:45-3:00 PM PT | no | 84% | 73c | agrees | no | +24c |
| 2026-12-19T21:07:57Z | lean | 1:00-1:15 PM PT | yes | 92% | 75c | agrees | yes | +22c |
| 2026-12-19T18:05:40Z | lean | 10:00-10:15 AM PT | no | 100% | 76c | none | no | +21c |
