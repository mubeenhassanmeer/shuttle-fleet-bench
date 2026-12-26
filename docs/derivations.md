# Derivation notes

These notes derive every model the benchmark uses, so each number can be re-checked by hand.

## 1. Drive time

A drive of n cells along axis a covers d = n·p_a, where p_X = 1.4 m and p_Y = 1.2 m. The shuttle accelerates at a_up, cruises at v and brakes at a_down. Both ramps fit inside one cell: v²/(2a) ≤ 0.21 m for every case in the data (loaded, fenced: 0.45²/(2·0.5) = 0.20 m). The profile is therefore a trapezoid, and its motion time is

  T_m = d/v + v/2 · (1/a_up + 1/a_down)

because each ramp takes v/a seconds but covers only half the distance a cruise would in that time. The twin's phases also contain a constant c (control and stop-flag search), fitted per axis, load state and rack mode (`drive_time_fit.csv`):

  T = T_m + c.

Example, one loaded cell in X in an open rack: 1.4/0.40 + 0.40/2 · (2/0.5) + 1.421 = 3.5 + 0.8 + 1.421 = 5.72 s. The twin's mean for this phase is 5.741 s.

**Check.** Replaying all 30 twin jobs phase by phase gives a worst job error of 0.9 % (`results/calibration.json`). This is an in-sample check, because c was fitted on these phases. For a held-out check, c is fitted on the open and fenced series only and the 10 jobs of the "loads" series are predicted: worst error 0.84 %.

## 2. Position during a drive

Let t be measured from the start of motion. With x_a = v²/(2a_up) and x_d = v²/(2a_down), the time at which the shuttle reaches position x is

- t = √(2x/a_up) for x < x_a;
- t = v/a_up + (x − x_a)/v while cruising;
- t = T_m − √(2(d − x)/a_down) for x > d − x_d.

The constant c is split equally: half before motion starts and half after it ends. In both halves the shuttle stands in a cell, so the split only moves when cells are entered and left by c/2, at most 0.75 s.

## 3. Which cells a shuttle occupies

The shuttle is an interval along its travel axis: from x − h behind its centre to x + h + m ahead of it.

- h is half the bumper length when empty (X: (1.4 − 0.204)/2 = 0.598 m; Y: (1.2 − 0.34)/2 = 0.43 m) and half the pallet length when loaded (0.60 m and 0.50 m). Both come from the twin's clearances.
- m is the distance claimed ahead while moving (Q4): 0, the stop-command distance, or the fault-17 distance. These are taken from `stopping_distances.csv` for X at full speed and scaled by v_Y/v_X for Y.

Cell j of a drive spans [j·p − p/2, j·p + p/2]. It is occupied from the moment the front x + h + m passes j·p − p/2 until the rear x − h passes j·p + p/2. Inverting the profile of section 2 gives the window (a_j, b_j) of every cell. Because h is larger than the gap to the next cell, a moving shuttle always holds two cells.

This makes conflict detection cell-level and conservative: two shuttles never hold one cell at the same time, even where their bodies would just miss each other.

## 4. Reservations and deadlock freedom (policy RES)

**Rule.** A shuttle is given a job only if one plan can be reserved for all of it: the drive to the pallet, the lift, the drive to the destination, setting the pallet down, and the drive on to the shuttle's own parking cell (haven). The plan is a set of time windows on cells, and it ends with an open window [t_h, ∞) at the haven. It must not overlap any other shuttle's windows, and a loaded window must not overlap a pallet's presence on that cell. When the shuttle later gets a new job, its windows after that moment are replaced by a new plan of the same kind.

**Proposition.** If every shuttle follows its plan exactly, no shuttle ever waits for a cell that another shuttle holds, so no deadlock can occur.

**Proof.** At any time t, every shuttle is inside windows of its own current plan.

- Windows of different shuttles on one cell are disjoint. This holds when each plan is made, and later plans are built around all existing windows.
- A plan changes only when its owner takes a new job. Then the windows after that moment are dropped, and the new plan again avoids all others.
- So no shuttle ever needs a cell during a window that someone else holds. Every wait is already part of the waiting shuttle's own plan, which reserved the cell it waits in.

A deadlock is a cycle of shuttles, each waiting for a cell held by the next. No such waiting exists, so there is no cycle. ∎

**What the proposition does not say.**

1. **Liveness is not guaranteed.** A job can stay unplannable while parked shuttles or pallets cut every route. The benchmark counts such stalls; none occurred in the runs reported (see `results/RESULTS.md`).
2. **Exact execution is assumed.** A late or stopped shuttle (a fault) breaks it. That is question 5, not yet studied.
3. **The rule is not new.** Reserving a whole path to a safe resting cell is the idea behind well-formed infrastructures (Ma et al., AAMAS 2017) and the 2026 Fixed-Haven Reservation planner. What this benchmark adds is the test of the rule on this rack, with its rail, axis-change and pallet constraints.

## 5. Why reactive locking deadlocks here

Y rails exist only in the aisle columns, and every row is a single track in X. Two shuttles that meet head-on in one row, or on the ring, cannot pass each other. A controller that locks only the next drive will sooner or later let two shuttles enter such a track from both ends. Going round held cells (LOCKR) removes the simplest cases, but not cycles of three or more shuttles, nor a shuttle boxed in by parked ones (standstill). `figures/q3_deadlock_example.png` shows the first deadlock found on the twin's rack.

## 6. The unit-step world (Q1)

The unit-step world is the usual MAPF abstraction:

- every cell takes the same time (6 s, between the twin's X and Y cell times);
- axis changes and lifts are free;
- no safety margin is claimed.

Policies are ranked in both worlds. The test is whether the ranking from the unit-step world predicts the ranking in the twin-calibrated world.
