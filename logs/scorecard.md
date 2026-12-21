# BTC15 alert scorecard

lean: 109 settled, won 99 (91%) vs model's 87%; paper P&L +12.8c/contract (+/-2.8c) over 109 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 3 | 67% | 89% | -8.7c |
| Against alert | 0 | - | - | - |
| No break | 35 | 91% | 89% | +12.0c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 30 | 90% | 90% | 83% | +10.9c |
| Not tagged | 8 | 88% | 83% | 78% | +8.6c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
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
| 2026-12-19T17:53:31Z | lean | 9:45-10:00 AM PT | no | 100% | 80c | none | no | +17c |
| 2026-12-19T17:35:03Z | lean | 9:30-9:45 AM PT | no | 100% | 88c | none | yes | -91c |
| 2026-12-18T22:22:31Z | lean | 2:15-2:30 PM PT | no | 87% | 75c | none | no | +22c |
| 2026-12-17T23:20:47Z | lean | 3:15-3:30 PM PT | no | 85% | 70c | none | no | +27c |
| 2026-12-17T22:21:00Z | lean | 2:15-2:30 PM PT | no | 93% | 71c | none | no | +26c |
| 2026-12-17T20:20:25Z | lean | 12:15-12:30 PM PT | yes | 100% | 91c | none | yes | +6c |
| 2026-12-17T00:22:22Z | lean | 4:15-4:30 PM PT | no | 85% | 75c | none | yes | -78c |
| 2026-12-16T10:10:00Z | lean | 2:00-2:15 AM PT | yes | 88% | 73c | none | yes | +24c |
| 2026-12-16T00:20:34Z | lean | 4:15-4:30 PM PT | yes | 84% | 77c | none | yes | +20c |
| 2026-12-15T23:05:02Z | lean | 3:00-3:15 PM PT | no | 92% | 74c | none | no | +23c |
| 2026-12-15T21:38:57Z | lean | 1:30-1:45 PM PT | no | 79% | 72c | none | yes | -75c |
| 2026-12-15T20:22:26Z | lean | 12:15-12:30 PM PT | yes | 80% | 73c | none | yes | +24c |
| 2026-12-15T14:36:01Z | lean | 6:30-6:45 AM PT | no | 96% | 82c | none | no | +15c |
| 2026-12-15T07:21:08Z | lean | 11:15-11:30 PM PT | no | 84% | 77c | none | no | +20c |
| 2026-12-15T06:50:13Z | lean | 10:45-11:00 PM PT | no | 87% | 75c | none | no | +22c |
