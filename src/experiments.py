"""Run the experiments for questions 1-4. Results are appended to
results/<experiment>.jsonl, one line per run, with the full configuration.
Runs already in the file are skipped, so the script can be restarted.

    python experiments.py e1 e2 e3 e4 e2h  (2 worker processes)
"""
import json
import multiprocessing as mp
import os
import sys
import time
from dataclasses import asdict

from lock_sim import LockSim
from sim import Config, FleetSim

OUT = os.path.join(os.path.dirname(__file__), "..", "results")
SEEDS = range(5)


def grid(exp):
    g = []
    if exp == "e1":   # does the physics change the ranking?
        for world in ("twin", "unit"):
            for n in (2, 4, 6):
                for router in ("cells", "twin", "time", "sipp"):
                    for disp in ("cells", "time"):
                        for seed in SEEDS:
                            g.append(Config(layout="medium", n=n, router=router, dispatch=disp,
                                            world=world, seed=seed))
    elif exp == "e2":   # fleet size, open and fenced rack, and zones
        for lay, ns in (("twin", (1, 2, 3, 4, 5)), ("medium", (1, 2, 3, 4, 5, 6, 7, 8, 9))):
            for rack in ("open", "fenced"):
                for n in ns:
                    for seed in SEEDS:
                        g.append(Config(layout=lay, n=n, rack=rack, seed=seed))
        for rack in ("open", "fenced"):
            for seed in SEEDS:
                g.append(Config(layout="medium", n=3, policy="ZONE", rack=rack, seed=seed))
    elif exp == "e2h":   # e2 again with the store-hold rule (stores wait when the rack is full)
        for c in grid("e2"):
            c.hold_stores = True
            g.append(c)
    elif exp == "e3":   # deadlocks of reactive control
        for pol in ("LOCK", "LOCKR"):
            for lay, ns in (("twin", (2, 3, 4)), ("medium", (2, 3, 4, 6, 8))):
                for n in ns:
                    for seed in range(20):
                        g.append(Config(layout=lay, n=n, policy=pol, router="time", seed=seed))
    elif exp == "e4":   # price of safety margins
        for margin in ("none", "nominal", "fault17"):
            for n in (2, 4, 6, 8):
                for seed in SEEDS:
                    g.append(Config(layout="medium", n=n, margin=margin, seed=seed))
    return g


def key(cfg):
    return json.dumps(asdict(cfg), sort_keys=True)


def one(cfg):
    t0 = time.time()
    if cfg.policy in ("LOCK", "LOCKR"):
        m = LockSim(cfg).run()
    else:
        m = FleetSim(cfg).run()
    m["wall_s"] = round(time.time() - t0, 2)
    return {"cfg": asdict(cfg), "m": m}


def main(exps):
    os.makedirs(OUT, exist_ok=True)
    for exp in exps:
        path = os.path.join(OUT, f"{exp}.jsonl")
        done = set()
        if os.path.exists(path):
            for line in open(path):
                c = json.loads(line)["cfg"]
                c.setdefault("hold_stores", False)   # runs made before the field existed
                done.add(json.dumps(c, sort_keys=True))
        todo = [c for c in grid(exp) if key(c) not in done]
        print(exp, len(todo), "runs to do", flush=True)
        with mp.Pool(2) as pool, open(path, "a") as f:
            for i, r in enumerate(pool.imap_unordered(one, todo)):
                f.write(json.dumps(r) + "\n")
                f.flush()
                if i % 20 == 0:
                    print(exp, i, r["cfg"]["policy"], r["cfg"]["n"],
                          round(r["m"]["jobs_per_h"], 1), r["m"]["wall_s"], flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or ["e1", "e2", "e3", "e4"])
