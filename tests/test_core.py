"""Checks of the benchmark simulator. Run: python tests/test_core.py"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from calibrate import main as calibrate          # noqa: E402
from lock_sim import LockSim                     # noqa: E402
from rack import Layout, TimeModel, static_route  # noqa: E402
from sim import Config, FleetSim                 # noqa: E402

EPS = 1e-4


def test_time_model_matches_twin():
    calibrate()
    s = json.load(open(os.path.join(os.path.dirname(__file__), "..", "results", "calibration.json")))
    assert s["jobs"]["worst_abs_rel_err_pct"] < 2.0, s
    assert s["drive"]["worst_abs_err_s"] < 0.5, s


def test_occupancy_is_ordered():
    for world in ("twin", "unit"):
        for margin in ("none", "nominal", "fault17"):
            tm = TimeModel(world, "open", margin)
            for ax in "XY":
                for ld in (0, 1):
                    for n in (1, 2, 4):
                        T, occ = tm.occupancy(ax, ld, n)
                        for j, (a, b) in enumerate(occ):
                            assert 0 <= a <= b <= T + EPS
                            if j:  # a cell is entered before the previous one is left
                                assert a <= occ[j - 1][1] + EPS


def test_loaded_route_avoids_pallets():
    L = Layout()
    pal = {(0, 0), (1, 0), (0, 1)}
    acts, _ = static_route(L, (2, 0), "X", (0, 2), True, pal, cost="twin")
    cells = [c for a in acts if a[0] == "drive" for c in a[2]]
    assert not set(cells) & pal


def check_reservations(sim):
    """No cell is ever held by two shuttles at once, and no loaded shuttle is
    ever in a cell while a pallet is stored there."""
    tb = sim.table
    for c, lst in tb.res.items():
        lst = sorted(lst)
        for i in range(len(lst)):
            for j in range(i + 1, len(lst)):
                a, b = lst[i], lst[j]
                if b[0] >= a[1] - EPS:
                    break
                assert a[2] == b[2], f"cell {c}: {a} overlaps {b}"
        for t0, t1, o, ld in lst:
            if not ld:
                continue
            for p0, p1 in tb.pal.get(c, ()):
                assert not (p0 < t1 - 1e-3 and p1 > t0 + 1e-3), f"loaded in pallet cell {c}"


def test_res_reservations_valid():
    for lay, n in (("twin", 3), ("medium", 5)):
        for seed in (0, 1):
            sim = FleetSim(Config(layout=lay, n=n, hours=0.5, warm_h=0.0, seed=seed,
                                  keep_history=True))
            m = sim.run()
            assert not m["stalled"]
            assert m["jobs_per_h"] > 0
            check_reservations(sim)


def test_store_hold_keeps_small_rack_alive():
    """Twin rack, 4 shuttles: without the rule the rack fills and RES stalls;
    with it the fleet keeps working and the reservations stay valid."""
    for seed in (0, 2):
        sim = FleetSim(Config(layout="twin", n=4, hours=1.0, warm_h=0.0, seed=seed,
                              keep_history=True, hold_stores=True))
        m = sim.run()
        assert not m["stalled"]
        assert m["jobs_per_h"] > 50
        check_reservations(sim)


def test_lock_finds_deadlock():
    m = LockSim(Config(layout="twin", n=2, policy="LOCK", router="time", hours=1, seed=2)).run()
    assert m["deadlock"] and m["deadlock_kind"] == "cycle"


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print("PASS", name)
            except AssertionError as e:
                fails += 1
                print("FAIL", name, str(e)[:300])
    sys.exit(1 if fails else 0)
