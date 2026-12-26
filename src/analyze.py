"""Tables and figures for questions 1-4 from results/e*.jsonl."""
import json
import math
import os
import statistics as st

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from scipy import stats  # noqa: E402

R = os.path.join(os.path.dirname(__file__), "..", "results")
F = os.path.join(os.path.dirname(__file__), "..", "figures")
os.makedirs(F, exist_ok=True)


def load(exp):
    p = os.path.join(R, f"{exp}.jsonl")
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def ci(xs):
    xs = [x for x in xs if not (isinstance(x, float) and math.isnan(x))]
    if len(xs) < 2:
        return (xs[0] if xs else math.nan), 0.0
    m = st.mean(xs)
    h = stats.t.ppf(0.975, len(xs) - 1) * st.stdev(xs) / math.sqrt(len(xs))
    return m, h


def group(rows, keys):
    g = {}
    for r in rows:
        k = tuple(r["cfg"][x] for x in keys)
        g.setdefault(k, []).append(r["m"])
    return g


out = []


def e1():
    rows = load("e1")
    if not rows:
        return
    g = group(rows, ["world", "n", "router", "dispatch"])
    by_seed = {}
    for r in rows:
        c = r["cfg"]
        by_seed[(c["world"], c["n"], c["router"], c["dispatch"], c["seed"])] = r["m"]
    ns = sorted({k[1] for k in g})
    worlds = ("twin", "unit")
    out.append("## Q1: does shuttle physics change which policy wins?\n")
    out.append("Medium rack (3 blocks of 3 x 6 cells), RES coordination, 5 seeds x 2 h, same seeds in "
               "every cell (paired). Routers: cells = fewest cells; twin = 1 per cell + 5 per axis "
               "change; time = fastest in the time model; sipp = fastest in space and time, around "
               "other shuttles. Dispatch: nearest shuttle by cells or by time.\n")
    # 1. which configurations are in fact the same run?
    same = []
    for w in worlds:
        for n in ns:
            for d in ("cells", "time"):
                runs = [tuple((by_seed[(w, n, r, d, s)]["jobs_per_h"], by_seed[(w, n, r, d, s)]["plan_fail"])
                              for s in range(5)) for r in ("cells", "twin", "time")]
                same.append(len(set(runs)) == 1)
    out.append(f"**Finding 1: the three fixed-route routers give identical runs** in {sum(same)} of "
               f"{len(same)} (world, fleet, dispatch) cells: same jobs and same failed plans, seed by seed. "
               "In this rack Y travel happens only in the aisle columns, so almost every trip is "
               "X-aisle-X and fewest cells, fewest turns and fastest pick the same route. They differ "
               "only when a shuttle starts in an aisle cell. Below they are one row, 'fixed'.\n")
    # 2. table with merged rows
    pols = [("fixed", "cells"), ("fixed", "time"), ("sipp", "cells"), ("sipp", "time")]
    def runs(w, n, p, d):
        r = "cells" if p == "fixed" else p
        return [by_seed[(w, n, r, d, s)]["jobs_per_h"] for s in range(5)]
    out.append("| shuttles | router | dispatch | twin world | unit world |\n|---|---|---|---|---|")
    for n in ns:
        for p, d in pols:
            a, b = ci(runs("twin", n, p, d)), ci(runs("unit", n, p, d))
            out.append(f"| {n} | {p} | {d} | {a[0]:.1f} +- {a[1]:.1f} | {b[0]:.1f} +- {b[1]:.1f} |")
    out.append("\nIn the unit world both dispatch rules are the same rule (every cell takes the same "
               "time), so dispatch can only matter in the twin world.\n")
    # 3. paired gain of space-time routing over the fixed route
    out.append("**Finding 2: gain of space-time routing (sipp) over the fixed route**, paired by seed, "
               "time dispatch, mean +- 95 % CI:\n\n| shuttles | twin world | unit world | "
               "difference (twin - unit), points |\n|---|---|---|---|")
    summ = []
    for n in ns:
        gain = {}
        for w in worlds:
            gain[w] = [100 * (by_seed[(w, n, "sipp", "time", s)]["jobs_per_h"] /
                              by_seed[(w, n, "cells", "time", s)]["jobs_per_h"] - 1) for s in range(5)]
        diff = [a - b for a, b in zip(gain["twin"], gain["unit"])]
        gt, gu, dd = ci(gain["twin"]), ci(gain["unit"]), ci(diff)
        p = stats.ttest_1samp(diff, 0).pvalue
        out.append(f"| {n} | {gt[0]:+.1f} % +- {gt[1]:.1f} | {gu[0]:+.1f} % +- {gu[1]:.1f} | "
                   f"{dd[0]:+.1f} +- {dd[1]:.1f} (paired t, p = {p:.2f}) |")
        summ.append({"n": n, "gain_twin_pct": gt, "gain_unit_pct": gu, "diff_pts": dd, "p": p})
    out.append("\nFive seeds is few: read the last column as a direction, not a settled effect.")
    json.dump(summ, open(os.path.join(R, "e1_summary.json"), "w"), indent=1)
    # figure
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    for ax, w in zip(axs, worlds):
        for p, d in pols:
            if w == "unit" and d == "time":
                continue
            ys = [ci(runs(w, n, p, d)) for n in ns]
            ax.errorbar(ns, [y[0] for y in ys], yerr=[y[1] for y in ys], marker="o", capsize=3,
                        label=f"{p} / {d}" if w == "twin" else f"{p}")
        ax.set_title(f"{w} world")
        ax.set_xlabel("shuttles")
        ax.set_ylabel("jobs per hour")
        ax.grid(alpha=.3)
        ax.legend(fontsize=7)
    fig.suptitle("Q1: fixed-route vs space-time routing, twin-calibrated and unit-step worlds")
    fig.tight_layout()
    fig.savefig(os.path.join(F, "q1_ranking.png"), dpi=130)


def e2(exp="e2"):
    rows = load(exp)
    if not rows:
        return
    hold = exp == "e2h"
    if hold:
        out.append("\n### Q2 with the store-hold rule\n\nA warehouse system would not accept a "
                   "store order into a rack with no room to dig pallets out. With this rule a store "
                   "waits while the rack holds more than the fill target (60 %) plus 10 % of the "
                   "cells. Everything else is as above.\n")
    else:
        out.append("\n## Q2: fleet size\n\nWithout the store-hold rule. On the 3 x 3 rack with 4 or "
                   "more shuttles, stores outrun retrievals until the rack is full and RES stalls "
                   "(see the stall line under Q3).\n")
    g = group(rows, ["layout", "rack", "policy", "n"])
    fig, axs = plt.subplots(1, 2, figsize=(10, 4))
    for ax, lay in zip(axs, ("twin", "medium")):
        out.append(f"\n**{lay} rack** (RES, sipp router, time dispatch)\n\n| shuttles | open rack | fenced rack | open: share of no-interference bound | stalled runs (open / fenced) |\n|---|---|---|---|---|")
        res = {}
        for rack in ("open", "fenced"):
            ns = sorted(k[3] for k in g if k[0] == lay and k[1] == rack and k[2] == "RES")
            ys = [ci([m["jobs_per_h"] for m in g[(lay, rack, "RES", n)]]) for n in ns]
            res[rack] = dict(zip(ns, ys))
            ax.errorbar(ns, [y[0] for y in ys], yerr=[y[1] for y in ys], marker="o", capsize=3,
                        label=f"RES, {rack} rack")
            one = res[rack][1][0]
            ax.plot(ns, [one * n for n in ns], ":", color=ax.lines[-1].get_color(), alpha=.6,
                    label=f"n x one shuttle ({rack})")
        for n in sorted(res["open"]):
            o, f_ = res["open"][n], res["fenced"].get(n, (math.nan, 0))
            st_o = sum(m["stalled"] for m in g[(lay, "open", "RES", n)])
            st_f = sum(m["stalled"] for m in g.get((lay, "fenced", "RES", n), []))
            out.append(f"| {n} | {o[0]:.1f} +- {o[1]:.1f} | {f_[0]:.1f} +- {f_[1]:.1f} | "
                       f"{100 * o[0] / (n * res['open'][1][0]):.0f} % | {st_o} / {st_f} |")
        if lay == "medium":
            for rack in ("open", "fenced"):
                z = g.get(("medium", rack, "ZONE", 3))
                if z:
                    zc = ci([m["jobs_per_h"] for m in z])
                    ax.errorbar([3], [zc[0]], yerr=[zc[1]], marker="s", ms=8, ls="none", capsize=3,
                                label=f"ZONE, {rack} rack")
                    out.append(f"\nZONE (one shuttle per block, 3 shuttles), {rack} rack: {zc[0]:.1f} +- {zc[1]:.1f} jobs/h.")
        ax.set_title(f"{lay} rack")
        ax.set_xlabel("shuttles")
        ax.set_ylabel("jobs per hour")
        ax.grid(alpha=.3)
        ax.legend(fontsize=7)
    fig.suptitle("Q2: throughput against fleet size (dotted: no-interference bound)"
                 + (", store-hold rule on" if hold else ""))
    for ax in axs:
        ax.xaxis.get_major_locator().set_params(integer=True)
    fig.tight_layout()
    fig.savefig(os.path.join(F, "q2_fleet_size_hold.png" if hold else "q2_fleet_size.png"), dpi=130)


def e3():
    rows = load("e3")
    if not rows:
        return
    out.append("\n## Q3: deadlocks\n")
    out.append("Reactive control (LOCK: lock the cells of the next drive; LOCKR: also go round held cells). "
               "20 seeds per cell, each up to 2.25 h of simulated time.\n\n"
               "| policy | rack | shuttles | runs with a deadlock | median time to deadlock (min) | cycle / standstill |\n|---|---|---|---|---|---|")
    g = group(rows, ["policy", "layout", "n"])
    for k in sorted(g):
        ms = g[k]
        dl = [m for m in ms if m["deadlock"]]
        ttd = [m["t_deadlock_s"] / 60 for m in dl]
        kinds = sum(m.get("deadlock_kind") == "cycle" for m in dl), sum(m.get("deadlock_kind") == "standstill" for m in dl)
        out.append(f"| {k[0]} | {k[1]} | {k[2]} | {len(dl)} / {len(ms)} | "
                   f"{st.median(ttd):.1f} | {kinds[0]} / {kinds[1]} |" if dl else
                   f"| {k[0]} | {k[1]} | {k[2]} | 0 / {len(ms)} | - | - |")
    allres = [r for e in ("e1", "e2", "e4") for r in load(e)]
    stalls = sum(r["m"]["stalled"] for r in allres)
    where = {}
    for r in allres:
        if r["m"]["stalled"]:
            k = (r["cfg"]["layout"], r["cfg"]["n"])
            where[k] = where.get(k, 0) + 1
    tot = {}
    for r in allres:
        k = (r["cfg"]["layout"], r["cfg"]["n"])
        tot[k] = tot.get(k, 0) + 1
    txt = "; ".join(f"{k[0]} rack, {k[1]} shuttles: {v} of {tot[k]}" for k, v in sorted(where.items()))
    out.append(f"\nRES (planned reservations to a haven) never deadlocks in the sense above, but it can "
               f"stall: no shuttle can plan a job any more. The cause found here is the workload: stores "
               f"outrun retrievals until the small rack is full and no pallet can be dug out, while "
               f"the shuttles wait at their havens. Stalls: {stalls} in {len(allres)} runs of Q1, Q2 and Q4 "
               f"({txt or 'none'}). RES guarantees no deadlock but not progress (docs/derivations.md). With the store-hold rule (Q2, second table) no run stalled.")


def e4():
    rows = load("e4")
    if not rows:
        return
    out.append("\n## Q4: the price of safety margins\n")
    out.append("Medium rack, RES. Claimed distance ahead of a moving shuttle: none; the stop-command distance "
               "(39 mm open rack, simulated with the twin); or the distance with one emergency-stop channel broken "
               "(456 mm, fault 17).\n\n| shuttles | none | nominal | fault 17 | loss, fault 17 vs none |\n|---|---|---|---|---|")
    g = group(rows, ["margin", "n"])
    fig, ax = plt.subplots(figsize=(6, 4))
    ns = sorted({k[1] for k in g})
    vals = {}
    for mg in ("none", "nominal", "fault17"):
        ys = [ci([m["jobs_per_h"] for m in g[(mg, n)]]) for n in ns]
        vals[mg] = ys
        ax.errorbar(ns, [y[0] for y in ys], yerr=[y[1] for y in ys], marker="o", capsize=3, label=mg)
    for i, n in enumerate(ns):
        a, b, c = vals["none"][i], vals["nominal"][i], vals["fault17"][i]
        out.append(f"| {n} | {a[0]:.1f} +- {a[1]:.1f} | {b[0]:.1f} +- {b[1]:.1f} | {c[0]:.1f} +- {c[1]:.1f} | "
                   f"{100 * (1 - c[0] / a[0]):.1f} % |")
    ax.set_xlabel("shuttles")
    ax.set_ylabel("jobs per hour")
    ax.set_title("Q4: throughput with different safety margins")
    ax.grid(alpha=.3)
    ax.legend(title="margin")
    fig.tight_layout()
    fig.savefig(os.path.join(F, "q4_safety_margin.png"), dpi=130)


if __name__ == "__main__":
    calib = json.load(open(os.path.join(R, "calibration.json")))
    out.append("# Results\n\nAll shuttle numbers are simulated with a digital twin of one shuttle; every fleet "
               "result comes from this benchmark's own simulator.\n")
    out.append(f"Time model against the twin's 30 jobs: worst job error {calib['jobs']['worst_abs_rel_err_pct']} % "
               f"(in-sample); held-out 'loads' series: worst {calib['held_out_loads_series']['worst_abs_rel_err_pct']} %.\n")
    e1()
    e2("e2")
    e2("e2h")
    e3()
    e4()
    open(os.path.join(R, "RESULTS.md"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))
