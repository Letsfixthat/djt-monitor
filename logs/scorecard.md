# BTC15 alert scorecard

lean: 73 settled, won 67 (92%) vs model's 86%; paper P&L +14.1c/contract (+/-3.2c) over 73 priced.  
live: 4 settled, won 1 (25%) vs model's 77%; paper P&L -45.5c/contract (+/-23.5c) over 4 priced.

Paper P&L assumes you paid the contract ask + markup at alert time. Under ~100 alerts, treat it as noise.

## Minute trendline break vs your moderate alerts

Tracks the one lead from the backtest: alerts won more often when a 1-min trendline break pointed the same way. Nothing here changes your alerts. If 'Agrees' keeps beating 'Model said' and 'Against' keeps falling short as the counts grow past ~100, the lead is real.

| Trendline break | Settled | Won | Model said | Paper P&L |
|---|---|---|---|---|
| Agrees with alert | 0 | - | - | - |
| Against alert | 0 | - | - | - |
| No break | 2 | 100% | 91% | +15.0c |
| Not recorded (older alerts) | 71 | 92% | 86% | +14.1c |

## STRONG (blend agrees) vs other moderate alerts

STRONG = the model + market blend also said the price was worth it after costs. If STRONG keeps winning more and earning more as the counts grow, favor those alerts.

| Alerts | Settled | Won | Model said | Blend said | Paper P&L |
|---|---|---|---|---|---|
| STRONG | 1 | 100% | 100% | 98% | +8.0c |
| Not tagged | 1 | 100% | 82% | 77% | +22.0c |
| No blend recorded | 71 | 92% | 86% | - | +14.1c |

## Last 30 alerts

| Time (UTC) | Mode | Window | Side | Model | Ask | 1m trend | Result | P&L |
|---|---|---|---|---|---|---|---|---|
| 2026-12-14T21:05:18Z | lean | 1:00-1:15 PM PT | no | 100% | 89c | none | no | +8c |
| 2026-12-14T20:06:34Z | lean | 12:00-12:15 PM PT | no | 82% | 75c | none | no | +22c |
| 2026-12-14T07:20:49Z | lean | 11:15-11:30 PM PT | no | 88% | 80c | - | no | +17c |
| 2026-12-14T07:06:14Z | lean | 11:00-11:15 PM PT | yes | 86% | 77c | - | yes | +20c |
| 2026-12-14T06:20:10Z | lean | 10:15-10:30 PM PT | no | 86% | 76c | - | no | +21c |
| 2026-12-14T06:06:35Z | lean | 10:00-10:15 PM PT | yes | 81% | 74c | - | yes | +23c |
| 2026-12-14T05:20:01Z | lean | 9:15-9:30 PM PT | yes | 79% | 69c | - | yes | +28c |
| 2026-12-14T04:22:40Z | lean | 8:15-8:30 PM PT | no | 88% | 81c | - | no | +16c |
| 2026-12-14T01:35:02Z | lean | 5:30-5:45 PM PT | no | 95% | 85c | - | no | +12c |
| 2026-12-14T01:20:54Z | lean | 5:15-5:30 PM PT | yes | 85% | 71c | - | yes | +26c |
| 2026-12-14T01:08:46Z | lean | 5:00-5:15 PM PT | no | 87% | 78c | - | no | +19c |
| 2026-12-14T00:37:41Z | lean | 4:30-4:45 PM PT | no | 98% | 86c | - | no | +11c |
| 2026-12-14T00:08:36Z | lean | 4:00-4:15 PM PT | yes | 84% | 72c | - | yes | +25c |
| 2026-12-13T23:22:37Z | lean | 3:15-3:30 PM PT | no | 87% | 80c | - | no | +17c |
| 2026-12-13T01:25:25Z | lean | 5:15-5:30 PM PT | yes | 83% | 75c | - | yes | +22c |
| 2026-12-12T22:20:54Z | lean | 2:15-2:30 PM PT | yes | 91% | 83c | - | yes | +14c |
| 2026-12-12T21:24:35Z | lean | 1:15-1:30 PM PT | yes | 86% | 71c | - | yes | +26c |
| 2026-12-12T20:20:59Z | lean | 12:15-12:30 PM PT | yes | 91% | 73c | - | yes | +24c |
| 2026-12-12T12:36:13Z | lean | 4:30-4:45 AM PT | no | 82% | 64c | - | no | +33c |
| 2026-12-12T12:25:40Z | lean | 4:15-4:30 AM PT | no | 98% | 80c | - | no | +17c |
| 2026-12-12T07:20:13Z | lean | 11:15-11:30 PM PT | yes | 97% | 85c | - | no | -88c |
| 2026-12-11T21:05:23Z | lean | 1:00-1:15 PM PT | yes | 79% | 71c | - | yes | +26c |
| 2026-12-11T20:54:31Z | lean | 12:45-1:00 PM PT | no | 90% | 77c | - | no | +20c |
| 2026-12-11T20:37:50Z | lean | 12:30-12:45 PM PT | yes | 91% | 75c | - | yes | +22c |
| 2026-12-11T19:35:49Z | lean | 11:30-11:45 AM PT | no | 78% | 70c | - | no | +27c |
| 2026-12-11T19:20:08Z | lean | 11:15-11:30 AM PT | no | 87% | 76c | - | no | +21c |
| 2026-12-11T07:50:05Z | lean | 11:45-12:00 AM PT | no | 98% | 89c | - | no | +8c |
| 2026-12-10T21:20:02Z | lean | 1:15-1:30 PM PT | no | 90% | 69c | - | no | +28c |
| 2026-12-10T21:08:38Z | lean | 1:00-1:15 PM PT | yes | 90% | 80c | - | yes | +17c |
| 2026-12-10T20:51:57Z | lean | 12:45-1:00 PM PT | no | 84% | 72c | - | no | +25c |
