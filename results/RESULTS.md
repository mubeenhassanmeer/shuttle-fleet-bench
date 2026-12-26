# Results

All shuttle numbers are simulated with a digital twin of one shuttle; every fleet result comes from this benchmark's own simulator.

Time model against the twin's 30 jobs: worst job error 0.9 % (in-sample); held-out 'loads' series: worst 0.84 %.

## Q1: does shuttle physics change which policy wins?

Medium rack (3 blocks of 3 x 6 cells), RES coordination, 5 seeds x 2 h, same seeds in every cell (paired). Routers: cells = fewest cells; twin = 1 per cell + 5 per axis change; time = fastest in the time model; sipp = fastest in space and time, around other shuttles. Dispatch: nearest shuttle by cells or by time.

**Finding 1: the three fixed-route routers give identical runs** in 12 of 12 (world, fleet, dispatch) cells: same jobs and same failed plans, seed by seed. In this rack Y travel happens only in the aisle columns, so almost every trip is X-aisle-X and fewest cells, fewest turns and fastest pick the same route. They differ only when a shuttle starts in an aisle cell. Below they are one row, 'fixed'.

| shuttles | router | dispatch | twin world | unit world |
|---|---|---|---|---|
| 2 | fixed | cells | 71.6 +- 3.7 | 86.9 +- 8.1 |
| 2 | fixed | time | 71.6 +- 3.7 | 86.9 +- 8.1 |
| 2 | sipp | cells | 73.2 +- 3.7 | 81.7 +- 4.8 |
| 2 | sipp | time | 73.2 +- 3.7 | 81.7 +- 4.8 |
| 4 | fixed | cells | 107.6 +- 6.1 | 129.7 +- 3.0 |
| 4 | fixed | time | 107.6 +- 6.1 | 129.7 +- 3.0 |
| 4 | sipp | cells | 117.6 +- 3.4 | 136.0 +- 4.3 |
| 4 | sipp | time | 117.6 +- 3.4 | 136.0 +- 4.3 |
| 6 | fixed | cells | 130.0 +- 4.7 | 155.0 +- 11.2 |
| 6 | fixed | time | 130.1 +- 4.7 | 155.0 +- 11.2 |
| 6 | sipp | cells | 148.9 +- 7.8 | 171.6 +- 7.8 |
| 6 | sipp | time | 148.9 +- 7.8 | 171.6 +- 7.8 |

In the unit world both dispatch rules are the same rule (every cell takes the same time), so dispatch can only matter in the twin world.

**Finding 2: gain of space-time routing (sipp) over the fixed route**, paired by seed, time dispatch, mean +- 95 % CI:

| shuttles | twin world | unit world | difference (twin - unit), points |
|---|---|---|---|
| 2 | +2.4 % +- 7.9 | -5.6 % +- 10.5 | +8.0 +- 6.9 (paired t, p = 0.03) |
| 4 | +9.4 % +- 3.2 | +4.9 % +- 5.3 | +4.5 +- 4.7 (paired t, p = 0.06) |
| 6 | +14.6 % +- 8.9 | +10.8 % +- 4.1 | +3.8 +- 10.1 (paired t, p = 0.36) |

Five seeds is few: read the last column as a direction, not a settled effect.

## Q2: fleet size

Without the store-hold rule. On the 3 x 3 rack with 4 or more shuttles, stores outrun retrievals until the rack is full and RES stalls (see the stall line under Q3).


**twin rack** (RES, sipp router, time dispatch)

| shuttles | open rack | fenced rack | open: share of no-interference bound | stalled runs (open / fenced) |
|---|---|---|---|---|
| 1 | 63.2 +- 0.9 | 78.0 +- 1.3 | 100 % | 0 / 0 |
| 2 | 86.4 +- 3.3 | 108.7 +- 3.0 | 68 % | 0 / 0 |
| 3 | 89.1 +- 5.4 | 119.4 +- 7.0 | 47 % | 0 / 0 |
| 4 | 27.8 +- 34.9 | 14.1 +- 9.4 | 11 % | 4 / 4 |
| 5 | 8.4 +- 14.0 | 6.4 +- 11.3 | 3 % | 5 / 5 |

**medium rack** (RES, sipp router, time dispatch)

| shuttles | open rack | fenced rack | open: share of no-interference bound | stalled runs (open / fenced) |
|---|---|---|---|---|
| 1 | 46.1 +- 1.1 | 59.8 +- 1.8 | 100 % | 0 / 0 |
| 2 | 73.2 +- 3.7 | 98.8 +- 4.0 | 79 % | 0 / 0 |
| 3 | 91.4 +- 2.9 | 126.3 +- 3.6 | 66 % | 0 / 0 |
| 4 | 117.6 +- 3.4 | 163.5 +- 7.0 | 64 % | 0 / 0 |
| 5 | 138.0 +- 2.6 | 193.2 +- 2.5 | 60 % | 0 / 0 |
| 6 | 148.9 +- 7.8 | 210.0 +- 3.8 | 54 % | 0 / 0 |
| 7 | 163.7 +- 4.8 | 233.4 +- 2.9 | 51 % | 0 / 0 |
| 8 | 177.4 +- 5.4 | 252.8 +- 2.3 | 48 % | 0 / 0 |
| 9 | 187.5 +- 3.2 | 262.5 +- 3.9 | 45 % | 0 / 0 |

ZONE (one shuttle per block, 3 shuttles), open rack: 79.8 +- 14.8 jobs/h.

ZONE (one shuttle per block, 3 shuttles), fenced rack: 93.1 +- 16.2 jobs/h.

### Q2 with the store-hold rule

A warehouse system would not accept a store order into a rack with no room to dig pallets out. With this rule a store waits while the rack holds more than the fill target (60 %) plus 10 % of the cells. Everything else is as above.


**twin rack** (RES, sipp router, time dispatch)

| shuttles | open rack | fenced rack | open: share of no-interference bound | stalled runs (open / fenced) |
|---|---|---|---|---|
| 1 | 68.3 +- 1.4 | 80.8 +- 1.6 | 100 % | 0 / 0 |
| 2 | 91.5 +- 6.4 | 114.7 +- 1.9 | 67 % | 0 / 0 |
| 3 | 95.5 +- 3.0 | 128.0 +- 2.2 | 47 % | 0 / 0 |
| 4 | 108.1 +- 3.8 | 143.8 +- 4.0 | 40 % | 0 / 0 |
| 5 | 104.5 +- 2.0 | 131.3 +- 2.6 | 31 % | 0 / 0 |

**medium rack** (RES, sipp router, time dispatch)

| shuttles | open rack | fenced rack | open: share of no-interference bound | stalled runs (open / fenced) |
|---|---|---|---|---|
| 1 | 46.1 +- 1.1 | 59.8 +- 1.8 | 100 % | 0 / 0 |
| 2 | 73.2 +- 3.7 | 98.8 +- 4.0 | 79 % | 0 / 0 |
| 3 | 91.4 +- 2.9 | 126.3 +- 3.6 | 66 % | 0 / 0 |
| 4 | 118.3 +- 2.7 | 165.0 +- 5.6 | 64 % | 0 / 0 |
| 5 | 136.8 +- 2.0 | 193.8 +- 2.7 | 59 % | 0 / 0 |
| 6 | 150.0 +- 7.1 | 210.9 +- 3.8 | 54 % | 0 / 0 |
| 7 | 167.0 +- 5.7 | 231.8 +- 4.9 | 52 % | 0 / 0 |
| 8 | 177.9 +- 6.0 | 254.7 +- 2.8 | 48 % | 0 / 0 |
| 9 | 190.9 +- 6.8 | 266.5 +- 4.5 | 46 % | 0 / 0 |

ZONE (one shuttle per block, 3 shuttles), open rack: 77.6 +- 10.0 jobs/h.

ZONE (one shuttle per block, 3 shuttles), fenced rack: 102.2 +- 21.7 jobs/h.

## Q3: deadlocks

Reactive control (LOCK: lock the cells of the next drive; LOCKR: also go round held cells). 20 seeds per cell, each up to 2.25 h of simulated time.

| policy | rack | shuttles | runs with a deadlock | median time to deadlock (min) | cycle / standstill |
|---|---|---|---|---|---|
| LOCK | medium | 2 | 20 / 20 | 7.3 | 20 / 0 |
| LOCK | medium | 3 | 20 / 20 | 3.0 | 20 / 0 |
| LOCK | medium | 4 | 20 / 20 | 2.4 | 19 / 1 |
| LOCK | medium | 6 | 20 / 20 | 1.8 | 20 / 0 |
| LOCK | medium | 8 | 20 / 20 | 1.6 | 20 / 0 |
| LOCK | twin | 2 | 20 / 20 | 2.2 | 19 / 1 |
| LOCK | twin | 3 | 20 / 20 | 1.2 | 19 / 1 |
| LOCK | twin | 4 | 20 / 20 | 1.4 | 19 / 1 |
| LOCKR | medium | 2 | 2 / 20 | 74.4 | 0 / 2 |
| LOCKR | medium | 3 | 19 / 20 | 31.4 | 16 / 3 |
| LOCKR | medium | 4 | 20 / 20 | 10.7 | 18 / 2 |
| LOCKR | medium | 6 | 20 / 20 | 1.9 | 20 / 0 |
| LOCKR | medium | 8 | 20 / 20 | 1.9 | 20 / 0 |
| LOCKR | twin | 2 | 5 / 20 | 69.1 | 0 / 5 |
| LOCKR | twin | 3 | 20 / 20 | 1.7 | 17 / 3 |
| LOCKR | twin | 4 | 20 / 20 | 1.4 | 19 / 1 |

RES (planned reservations to a haven) never deadlocks in the sense above, but it can stall: no shuttle can plan a job any more. The cause found here is the workload: stores outrun retrievals until the small rack is full and no pallet can be dug out, while the shuttles wait at their havens. Stalls: 18 in 450 runs of Q1, Q2 and Q4 (twin rack, 4 shuttles: 8 of 10; twin rack, 5 shuttles: 10 of 10). RES guarantees no deadlock but not progress (docs/derivations.md). With the store-hold rule (Q2, second table) no run stalled.

## Q4: the price of safety margins

Medium rack, RES. Claimed distance ahead of a moving shuttle: none; the stop-command distance (39 mm open rack, simulated with the twin); or the distance with one emergency-stop channel broken (456 mm, fault 17).

| shuttles | none | nominal | fault 17 | loss, fault 17 vs none |
|---|---|---|---|---|
| 2 | 73.6 +- 3.1 | 73.2 +- 3.7 | 75.0 +- 3.4 | -1.9 % |
| 4 | 117.5 +- 2.3 | 117.6 +- 3.4 | 117.2 +- 3.1 | 0.3 % |
| 6 | 148.2 +- 4.7 | 148.9 +- 7.8 | 144.1 +- 1.6 | 2.8 % |
| 8 | 177.3 +- 4.8 | 177.4 +- 5.4 | 173.2 +- 4.9 | 2.3 % |
