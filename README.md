# Shuttle fleet benchmark: scheduling and deadlocks for rail shuttles in a pallet rack

An open benchmark for coordinating several pallet shuttles in a storage rack. It asks how
the choice of coordination policy changes throughput and deadlocks once the shuttles move
with realistic physics, not on a unit-step grid.

**Draft. Results are first results and may change.**

## Where the numbers come from

- **One shuttle:** the timings (drive, axis change, lift), clearances and stopping distances
  come from a digital twin of one shuttle. They are *simulated with a digital twin*, not
  measured on hardware.
  Source: [amr-warehouse-robot, v3/data/README.md](https://github.com/mubeenhassanmeer/amr-warehouse-robot/blob/master/v3/data/README.md),
  fixed version commit `9a2aa0e`. The data files used here are copied in `data/twin_v3/`.
- **Fleets:** the twin has one shuttle only. **Every result with more than one shuttle comes
  from this benchmark's own simulator** (`src/`), which uses the twin's single-shuttle timings.
- This benchmark makes no claim about stopping accuracy. The twin itself could not confirm
  the shuttle's +-0.5 mm target in simulation.

## Rack model

- Rack grid: pitch 1.4 m in X and 1.2 m in Y. Storage blocks are surrounded by a free ring.
  X rails run in every row; Y rails run only in the aisle columns, so a shuttle can change
  axis only there.
- A loaded shuttle cannot enter a cell that holds a pallet; an empty shuttle drives under it.
  A pallet that is boxed in is first moved aside (relocation).
- Three layouts: `twin` (one 3 x 3 block, as in the twin), `medium` (3 blocks of 3 x 6) and
  `wide` (2 blocks of 5 x 4).
- Time model: trapezoid drive profile, `d/v + v/2 (1/a_up + 1/a_down) + c`, with speeds and
  accelerations from the twin. Open rack 0.40 m/s in X and 0.18 m/s in Y; fenced rack
  0.45 m/s. A shuttle holds the cells it occupies, including its bumper clearance and the
  stopping distance ahead of it. Derivations: `docs/derivations.md`.
- Check against the twin: replaying the twin's 30 jobs, the worst job is off by 0.9 %
  (in-sample). Fitted on two series and tested on the third ("loads"), the worst job is
  off by 0.84 %.

## Policies

| name | idea |
|---|---|
| RES | A shuttle takes a job only if its whole plan, ending at its own parking cell (haven), can be reserved in space and time. No deadlock under exact execution, but it can stall (see results). |
| ZONE | One shuttle per storage block. |
| LOCK | Reactive: lock the cells of the next drive, wait if they are taken. |
| LOCKR | LOCK, but route around cells that other shuttles hold. |

Routers for RES: `cells`, `twin` (1 per cell + 5 per axis change, the twin's own rule),
`time`, and `sipp` (search in space and time).

## First results (questions 1-4)

Full tables: [results/RESULTS.md](results/RESULTS.md). Figures: `figures/`.

1. **Does physics change which policy wins?**
   - The three fixed-route routers make the same choices in this rack, so they tie exactly.
   - Space-time routing (`sipp`) gains more over a fixed route in the twin-calibrated world
     than in a unit-step world (+8, +4.5 and +3.8 points at 2, 4 and 6 shuttles). Only the
     2-shuttle case passes p < 0.05, so the effect is suggestive, not settled.
2. **Fleet size.** On the medium rack, throughput rises from 46 jobs/h with one shuttle to
   191 jobs/h with nine (open rack), 46 % of the no-interference bound.
   - On the twin's 3 x 3 rack it levels off at about 105-108 jobs/h (open rack) from four
     shuttles on, and dips at five.
   - **The workload rule matters on a small rack.** If store orders are accepted while
     retrievals wait, stores outrun retrievals, the rack fills up and RES stalls (18 of 20
     runs with four or five shuttles). A store-hold rule fixes this: a store waits while the
     rack is fuller than the 60 % target plus 10 % of the cells. With it there are no
     stalls in 150 runs. Both versions are in the results.
3. **Deadlocks.**
   - Reactive locking (LOCK) deadlocks in every run, within a median of 1-7 minutes. The
     usual case is a head-on meeting on a single-track ring row
     (`figures/q3_deadlock_example.png`).
   - Routing around held cells (LOCKR) helps only with two shuttles.
4. **Safety margin.** Claiming the stopping distance with one E-stop channel broken (fault 17,
   456 mm) costs at most about 3 % of throughput on the medium rack. That is within the
   seed-to-seed spread at 2 and 4 shuttles.

## Limits

- All fleet results are simulation; no fleet of real shuttles was tested.
- Plans are executed exactly as reserved: no timing noise or faults yet (planned: question 5).
- RES guarantees no deadlock, but not progress: without the store-hold rule it stalls on
  the small rack (see above).
- The store-hold rule is used only in the second fleet-size run (`e2h`). Questions 1 and 4
  ran without it, on the medium rack, where the fill stays near its target anyway.
- Five seeds per setting in questions 1, 2 and 4, 20 in question 3.
- Battery charging is left out: the twin estimates about 1,150 jobs per charge.

## Run it

```
pip install -r requirements.txt
python tests/test_core.py
cd src
python calibrate.py              # time model against the twin's jobs
python experiments.py e3 e4 e2 e1 e2h   # about 3.5 h on 2 CPU cores; resumes if stopped
python analyze.py                # results/RESULTS.md and figures/
python draw_deadlock.py
```

## Author

Muhammad Mubeen Hassan. Code under the MIT licence (`LICENSE`). The twin data in
`data/twin_v3/` belongs to the amr-warehouse-robot project; cite it as above.
