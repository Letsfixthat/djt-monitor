# BTC15 alert scorecard

lean: 168 settled, won 150 (89%) vs model's 88%; paper P&L +10.2c/contract (+/-2.4c) over 168 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 8 | 88% | 87% | +10.2c |
| Against alert | 2 | 100% | 95% | +12.0c |
| No break | 87 | 87% | 89% | +7.0c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 65 | 92% | 91% | 83% | +11.9c |
| Not tagged | 32 | 78% | 86% | 80% | -1.9c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
| 2027-01-01T20:53:43Z | lean | 12:45-1:00 PM PT | no | 100% | 91c | none | no | +6c |
| 2027-01-01T20:21:58Z | lean | 12:15-12:30 PM PT | no | 88% | 77c | none | no | +20c |
| 2027-01-01T19:05:41Z | lean | 11:00-11:15 AM PT | no | 88% | 79c | none | no | +18c |
| 2027-01-01T12:20:48Z | lean | 4:15-4:30 AM PT | no | 95% | 86c | none | no | +11c |
| 2027-01-01T12:05:09Z | lean | 4:00-4:15 AM PT | yes | 82% | 70c | agrees | yes | +27c |
| 2027-01-01T11:20:42Z | lean | 3:15-3:30 AM PT | no | 82% | 69c | agrees | no | +28c |
| 2027-01-01T11:05:18Z | lean | 3:00-3:15 AM PT | yes | 97% | 88c | none | yes | +9c |
| 2027-01-01T10:24:38Z | lean | 2:15-2:30 AM PT | no | 98% | 89c | none | no | +8c |
| 2027-01-01T09:50:18Z | lean | 1:45-2:00 AM PT | yes | 96% | 88c | none | no | -91c |
| 2027-01-01T09:05:52Z | lean | 1:00-1:15 AM PT | yes | 98% | 90c | none | yes | +7c |
| 2027-01-01T00:39:27Z | lean | 4:30-4:45 PM PT | no | 82% | 66c | none | no | +31c |
| 2026-12-31T22:20:41Z | lean | 2:15-2:30 PM PT | yes | 80% | 68c | none | no | -71c |
| 2026-12-31T22:05:34Z | lean | 2:00-2:15 PM PT | yes | 84% | 66c | none | yes | +31c |
| 2026-12-31T21:39:53Z | lean | 1:30-1:45 PM PT | no | 83% | 74c | none | yes | -77c |
| 2026-12-31T21:21:00Z | lean | 1:15-1:30 PM PT | yes | 99% | 88c | against | yes | +9c |
| 2026-12-31T21:10:10Z | lean | 1:00-1:15 PM PT | no | 91% | 81c | none | yes | -84c |
| 2026-12-29T23:22:13Z | lean | 3:15-3:30 PM PT | no | 86% | 78c | none | no | +19c |
| 2026-12-29T22:20:40Z | lean | 2:15-2:30 PM PT | yes | 85% | 75c | none | yes | +22c |
| 2026-12-29T22:05:17Z | lean | 2:00-2:15 PM PT | no | 89% | 76c | none | yes | -79c |
| 2026-12-29T21:53:41Z | lean | 1:45-2:00 PM PT | yes | 91% | 82c | against | yes | +15c |
| 2026-12-29T05:20:34Z | lean | 9:15-9:30 PM PT | no | 85% | 77c | none | no | +20c |
| 2026-12-29T04:09:47Z | lean | 8:00-8:15 PM PT | yes | 89% | 77c | none | yes | +20c |
| 2026-12-29T02:35:09Z | lean | 6:30-6:45 PM PT | yes | 84% | 69c | none | yes | +28c |
| 2026-12-29T02:25:36Z | lean | 6:15-6:30 PM PT | yes | 89% | 80c | agrees | yes | +17c |
| 2026-12-29T01:22:06Z | lean | 5:15-5:30 PM PT | no | 80% | 70c | none | no | +27c |
| 2026-12-28T21:06:03Z | lean | 1:00-1:15 PM PT | yes | 81% | 70c | none | yes | +27c |
| 2026-12-28T20:52:25Z | lean | 12:45-1:00 PM PT | no | 90% | 80c | none | yes | -83c |
| 2026-12-28T20:24:54Z | lean | 12:15-12:30 PM PT | yes | 97% | 86c | agrees | yes | +11c |
| 2026-12-28T07:51:25Z | lean | 11:45-12:00 AM PT | yes | 78% | 63c | none | yes | +34c |
| 2026-12-28T06:50:25Z | lean | 10:45-11:00 PM PT | yes | 95% | 85c | none | yes | +12c |
