"""Check the benchmark's time model against every phase of the 30 twin jobs.

For each job the twin's own phase sequence is replayed through the time model
and the modelled duration is compared with the twin's duration.
"""
import csv
import json
import os
import statistics as st

from rack import DATA, TimeModel

OUT = os.path.join(os.path.dirname(__file__), "..", "results")


def main():
    rows = list(csv.DictReader(open(os.path.join(DATA, "phases.csv"))))
    errs = {"drive": [], "axis_change": [], "platform": []}
    jobs = {}
    for r in rows:
        tm = TimeModel("twin", r["rack"])
        loaded = int(r["loaded"])
        dur = float(r["duration_s"])
        if r["type"] == "drive":
            mod = tm.drive(r["what"], loaded, int(r["cells"]))[0]
        elif r["type"] == "axis_change":
            mod = tm.axis_change(r["what"], loaded)
        elif r["type"] == "platform":
            mod = tm.platform(r["what"] == "up")
        else:
            mod = 0.002
        if r["type"] in errs:
            errs[r["type"]].append(mod - dur)
        key = (r["series"], r["job"])
        jobs.setdefault(key, [0.0, 0.0])
        jobs[key][0] += mod
        jobs[key][1] += dur
    summary = {}
    for k, e in errs.items():
        summary[k] = {"n": len(e), "mean_err_s": round(st.mean(e), 3),
                      "worst_abs_err_s": round(max(abs(x) for x in e), 3)}
    rel = [(m - d) / d for m, d in jobs.values()]
    summary["jobs"] = {"n": len(jobs),
                       "mean_rel_err_pct": round(100 * st.mean(rel), 2),
                       "worst_abs_rel_err_pct": round(100 * max(abs(x) for x in rel), 2),
                       "worst_abs_err_s": round(max(abs(m - d) for m, d in jobs.values()), 2)}
    # held-out check: fit the drive constant c on the open and fenced series
    # only, then predict the 10 jobs of the 'loads' series (0-150 kg of goods)
    from rack import ACCEL, PITCH, SPEED
    fit = {}
    for r in rows:
        if r["type"] != "drive" or r["series"] == "loads":
            continue
        ax, ld, rk = r["what"], int(r["loaded"]), r["rack"]
        v = SPEED[rk][ax]
        au, ad = ACCEL[ld]
        base = int(r["cells"]) * PITCH[ax] / v + v / 2 * (1 / au + 1 / ad)
        fit.setdefault((ax, ld, rk), []).append(float(r["duration_s"]) - base)
    cfit = {k: st.mean(v) for k, v in fit.items()}
    held = {}
    for r in rows:
        if r["series"] != "loads":
            continue
        tm = TimeModel("twin", r["rack"])
        ld = int(r["loaded"])
        if r["type"] == "drive":
            ax = r["what"]
            v = SPEED[r["rack"]][ax]
            au, ad = ACCEL[ld]
            mod = int(r["cells"]) * PITCH[ax] / v + v / 2 * (1 / au + 1 / ad) + cfit[(ax, ld, r["rack"])]
        elif r["type"] == "axis_change":
            mod = tm.axis_change(r["what"], ld)
        elif r["type"] == "platform":
            mod = tm.platform(r["what"] == "up")
        else:
            mod = 0.002
        k = r["job"]
        held.setdefault(k, [0.0, 0.0])
        held[k][0] += mod
        held[k][1] += float(r["duration_s"])
    hrel = [(m - d) / d for m, d in held.values()]
    summary["held_out_loads_series"] = {
        "n": len(held), "mean_rel_err_pct": round(100 * st.mean(hrel), 2),
        "worst_abs_rel_err_pct": round(100 * max(abs(x) for x in hrel), 2),
        "note": "c fitted on the open and fenced series only"}
    os.makedirs(OUT, exist_ok=True)
    json.dump(summary, open(os.path.join(OUT, "calibration.json"), "w"), indent=1)
    with open(os.path.join(OUT, "calibration_jobs.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["series", "job", "twin_s", "model_s", "err_s"])
        for (s, j), (m, d) in jobs.items():
            w.writerow([s, j, round(d, 3), round(m, 3), round(m - d, 3)])
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
