"""Draw the first deadlock of the reactive LOCK policy on the twin's rack."""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, Rectangle  # noqa: E402

from lock_sim import LockSim  # noqa: E402
from sim import Config  # noqa: E402

F = os.path.join(os.path.dirname(__file__), "..", "figures")

snap = {}
orig = LockSim.step


def step(self, s, t):
    orig(self, s, t)
    if self.deadlock and not snap:
        snap["t"] = t
        snap["sh"] = [(x.sid, x.cell, x.prog[0][0] if x.prog else None, x.prog[0][1] if x.prog else None)
                      for x in self.sh]
        snap["pal"] = sorted(self.static_pallets(t))
        snap["L"] = self.L


LockSim.step = step
LockSim(Config(layout="twin", n=2, policy="LOCK", router="time", hours=1, seed=2)).run()
L = snap["L"]
fig, ax = plt.subplots(figsize=(5.5, 5))
for (x, y) in L.cells:
    col = "#dde6f0" if L.is_aisle((x, y)) else ("#f4f4f4" if (x, y) not in L.storage else "white")
    ax.add_patch(Rectangle((x - .5, y - .5), 1, 1, fc=col, ec="#999"))
for (x, y) in snap["pal"]:
    ax.add_patch(Rectangle((x - .42, y - .42), .84, .84, fc="#d9b48f", ec="#8a6d4f"))
for p in L.ports:
    ax.text(p[0], p[1] - .32, "port", ha="center", fontsize=8)
colors = ["#1f77b4", "#d62728"]
for (sid, c, goal, loaded), col in zip(snap["sh"], colors):
    ax.add_patch(Rectangle((c[0] - .3, c[1] - .25), .6, .5, fc=col, ec="k"))
    ax.text(c[0], c[1], f"S{sid}", color="w", ha="center", va="center", fontweight="bold")
    if goal:
        ax.add_patch(FancyArrowPatch((c[0], c[1] + .3), (goal[0], goal[1] + .3), connectionstyle="arc3,rad=-.3",
                                     arrowstyle="->", mutation_scale=14, color=col))
ax.set_xlim(L.xmin - .6, L.xmax + .6)
ax.set_ylim(-1.6, L.H + .6)
ax.set_aspect("equal")
ax.set_xticks(range(L.xmin, L.xmax + 1))
ax.set_yticks(range(-1, L.H + 1))
ax.set_title(f"LOCK, 2 shuttles: deadlock after {snap['t']:.0f} s\n"
             "arrows: next goal; each waits for the cell the other holds\n(blue: aisle columns with Y rails, brown: stored pallets)", fontsize=9)
fig.tight_layout()
fig.savefig(os.path.join(F, "q3_deadlock_example.png"), dpi=130)
print(snap["t"], snap["sh"])
