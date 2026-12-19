# BTC15 alert scorecard

lean: 97 settled, won 88 (91%) vs model's 87%; paper P&L +12.8c/contract (+/-3.0c) over 97 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 2 | 100% | 88% | +23.0c |
| Against alert | 0 | - | - | - |
| No break | 24 | 88% | 89% | +7.9c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 20 | 90% | 92% | 85% | +10.0c |
| Not tagged | 6 | 83% | 82% | 77% | +6.2c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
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
| 2026-12-15T06:20:35Z | lean | 10:15-10:30 PM PT | no | 87% | 76c | none | no | +21c |
| 2026-12-15T06:05:07Z | lean | 10:00-10:15 PM PT | no | 90% | 79c | none | no | +18c |
| 2026-12-15T04:05:14Z | lean | 8:00-8:15 PM PT | no | 96% | 81c | none | no | +16c |
| 2026-12-15T03:52:18Z | lean | 7:45-8:00 PM PT | no | 80% | 61c | none | no | +36c |
| 2026-12-15T03:35:33Z | lean | 7:30-7:45 PM PT | no | 79% | 71c | none | no | +26c |
| 2026-12-15T02:37:14Z | lean | 6:30-6:45 PM PT | no | 93% | 77c | none | no | +20c |
| 2026-12-14T21:05:18Z | lean | 1:00-1:15 PM PT | no | 100% | 89c | none | no | +8c |
| 2026-12-14T20:06:34Z | lean | 12:00-12:15 PM PT | no | 82% | 75c | none | no | +22c |
| 2026-12-14T07:20:49Z | lean | 11:15-11:30 PM PT | no | 88% | 80c | - | no | +17c |
| 2026-12-14T07:06:14Z | lean | 11:00-11:15 PM PT | yes | 86% | 77c | - | yes | +20c |
| 2026-12-14T06:20:10Z | lean | 10:15-10:30 PM PT | no | 86% | 76c | - | no | +21c |
| 2026-12-14T06:06:35Z | lean | 10:00-10:15 PM PT | yes | 81% | 74c | - | yes | +23c |
