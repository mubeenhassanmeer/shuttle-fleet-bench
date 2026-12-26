"""Rack layout, shuttle time model and static routing.

All shuttle numbers come from the public twin data (simulated with a digital
twin, not measured):
https://github.com/mubeenhassanmeer/amr-warehouse-robot/blob/9a2aa0e/v3/data/README.md

Grid conventions
----------------
Cells are (x, y). X rails run along every row. Y rails exist only in the
"aisle" columns. Axis changes are only possible on aisle cells. Storage cells
hold at most one pallet. A loaded shuttle may not enter a cell that holds a
pallet; an empty shuttle drives underneath. Rows -1 and H are a free ring.
"""
from __future__ import annotations

import csv
import heapq
import math
import os
from dataclasses import dataclass, field

DATA = os.path.join(os.path.dirname(__file__), "..", "data", "twin_v3")

PITCH = {"X": 1.4, "Y": 1.2}
SPEED = {"open": {"X": 0.40, "Y": 0.18}, "fenced": {"X": 0.45, "Y": 0.45}}
ACCEL = {0: (0.8, 0.8), 1: (0.5, 0.5)}
UNIT_CELL_S = 6.0   # unit world: one cell = 6 s (between the twin's X and Y cell times)          # (speeding up, braking), m/s2
# envelope half-length along the travel axis (bumper for empty, pallet for loaded)
HALF = {("X", 0): (1.4 - 0.204) / 2, ("Y", 0): (1.2 - 0.34) / 2,
        ("X", 1): 0.6, ("Y", 1): 0.5}


def _load_fit():
    extra = {}
    with open(os.path.join(DATA, "drive_time_fit.csv")) as f:
        for r in csv.DictReader(f):
            extra[(r["axis"], int(r["loaded"]), r["rack"])] = float(r["extra_s"])
    phase = {}
    with open(os.path.join(DATA, "phase_summary.csv")) as f:
        for r in csv.DictReader(f):
            phase[(r["type"], r["what"], int(r["loaded"]))] = float(r["mean_s"])
    stops = {}
    with open(os.path.join(DATA, "stopping_distances.csv")) as f:
        for r in csv.DictReader(f):
            key = (r["rack"], r["how"])
            stops[key] = max(stops.get(key, 0.0), float(r["travel_mm"]) / 1000)
    return extra, phase, stops


EXTRA, PHASE, STOPS = _load_fit()


@dataclass
class TimeModel:
    """Durations of shuttle actions.

    world = "twin": calibrated on the twin data.
    world = "unit": the usual MAPF abstraction: the same time per cell on both
                    axes (UNIT_CELL_S, so that numbers are of the same size as
                    in the twin world), axis changes and lifts take no time.
    margin = "none" | "nominal" | "fault17": distance claimed ahead while moving
             (stop-command distance, or the one-E-stop-channel-broken distance).
    """
    world: str = "twin"
    rack: str = "open"
    margin: str = "nominal"

    def speed(self, axis):
        return SPEED[self.rack][axis]

    def drive(self, axis, loaded, n):
        """Return (total time T, start latency, motion time Tm, profile fn)."""
        d = n * PITCH[axis]
        if self.world == "unit":
            Tm = float(n) * UNIT_CELL_S
            return Tm, 0.0, Tm, (lambda x, Tm=Tm, d=d: x / d * Tm)
        v = self.speed(axis)
        au, ad = ACCEL[loaded]
        c = EXTRA[(axis, loaded, self.rack)]
        xa, xd = v * v / (2 * au), v * v / (2 * ad)
        if xa + xd > d:   # triangular profile (never happens for one cell or more)
            raise ValueError("segment too short for trapezoid")
        Tm = d / v + v / 2 * (1 / au + 1 / ad)

        def t_at(x):  # time (from motion start) when position x is reached
            if x <= 0:
                return 0.0
            if x >= d:
                return Tm
            if x < xa:
                return math.sqrt(2 * x / au)
            if x <= d - xd:
                return v / au + (x - xa) / v
            return Tm - math.sqrt(2 * (d - x) / ad)
        return Tm + c, c / 2, Tm, t_at

    def axis_change(self, to_axis, loaded):
        if self.world == "unit":
            return 0.0
        return PHASE[("axis_change", to_axis, loaded)]

    def platform(self, up):
        if self.world == "unit":
            return 0.0
        return PHASE[("platform", "up" if up else "down", 0 if up else 1)] + 0.004

    def claim_ahead(self, axis):
        if self.margin == "none" or self.world == "unit":
            return 0.0
        how = {"nominal": "stop command",
               "fault17": "one emergency-stop channel broken"}[self.margin]
        m = STOPS[(self.rack, how)]
        # the table is for X at full speed; scale with speed for Y
        return m * self.speed(axis) / self.speed("X")

    def occupancy(self, axis, loaded, n):
        """Occupancy windows (rel. to segment start) for cells j = 0..n.

        Returns list of (a_j, b_j); b_n is the segment end T (the shuttle then
        stays). A cell is occupied while the envelope [x-h, x+h+m] overlaps it.
        """
        T, lat, Tm, t_at = self.drive(axis, loaded, n)
        p = PITCH[axis]
        h = HALF[(axis, loaded)]
        m = self.claim_ahead(axis)
        out = []
        for j in range(n + 1):
            if j == 0:
                a = 0.0
            else:
                a = lat + t_at(max(0.0, j * p - p / 2 - h - m))
            if j == n:
                b = T
            else:
                b = lat + t_at(min(n * p, j * p + p / 2 + h))
            out.append((a, b))
        return T, out


@dataclass
class Layout:
    """B storage blocks of width w and height H, separated by aisle columns.

    Columns: aisle -1, block 0..w-1, aisle w, block w+1.., ...
    Rows: ring -1, storage 0..H-1, ring H.
    """
    blocks: int = 1
    w: int = 3
    H: int = 3
    name: str = "twin"
    cells: set = field(default_factory=set)
    aisles: set = field(default_factory=set)
    storage: list = field(default_factory=list)
    ports: list = field(default_factory=list)
    havens: list = field(default_factory=list)
    block_of_col: dict = field(default_factory=dict)

    def __post_init__(self):
        xs = [-1]
        col = -1
        for b in range(self.blocks):
            for i in range(self.w):
                col += 1
                xs.append(col)
                self.block_of_col[col] = b
            col += 1
            xs.append(col)
            self.aisles.add(col)
        self.aisles.add(-1)
        self.xmin, self.xmax = -1, col
        for x in xs:
            for y in range(-1, self.H + 1):
                self.cells.add((x, y))
                if x not in self.aisles and 0 <= y < self.H:
                    self.storage.append((x, y))
        for b in range(self.blocks):
            cols = [c for c, bb in self.block_of_col.items() if bb == b]
            self.ports.append((cols[len(cols) // 2], -1))
        top = [(x, self.H) for x in xs if x not in self.aisles]
        bottom = [(x, -1) for x in xs if x not in self.aisles and (x, -1) not in self.ports]
        self.havens = top + bottom

    def is_aisle(self, c):
        return c[0] in self.aisles

    def neighbours_along(self, c, axis, sign):
        """Cells reachable by driving straight from c along axis, in order."""
        out = []
        x, y = c
        if axis == "Y" and x not in self.aisles:
            return out
        while True:
            x, y = (x + sign, y) if axis == "X" else (x, y + sign)
            if (x, y) not in self.cells:
                break
            out.append((x, y))
        return out

    def zone_cells(self, b):
        """Cells of zone b: block b, its left aisle (and the right one for the last block)."""
        cols = {c for c, bb in self.block_of_col.items() if bb == b}
        left = min(cols) - 1
        cols.add(left)
        if b == self.blocks - 1:
            cols.add(max(cols) + 1)
        return {c for c in self.cells if c[0] in cols}


def static_route(layout, start, start_axis, goal, loaded, pallets, cost="twin",
                 tm=None, blocked=frozenset(), allowed=None):
    """Dijkstra over (cell, axis). Returns a list of actions or None.

    cost: "cells" (1 per cell), "twin" (1 per cell, 5 per axis change: the
    twin's own rule) or "time" (seconds from the time model, no other shuttles).
    Actions: ("turn", cell, new_axis) or ("drive", axis, [cells...]).
    """
    def ok(c):
        if allowed is not None and c not in allowed:
            return False
        if c in blocked and c != goal:
            return False
        if loaded and c in pallets and c != start:
            return False
        return True

    def drive_cost(axis, n):
        if cost == "time":
            return tm.drive(axis, loaded, n)[0]
        return float(n)

    def turn_cost(axis):
        if cost == "time":
            return tm.axis_change(axis, loaded)
        return 5.0 if cost == "twin" else 0.0

    start_state = (start, start_axis)
    dist = {start_state: 0.0}
    prev = {}
    pq = [(0.0, 0, start, start_axis)]
    k = 0
    while pq:
        d, _, c, ax = heapq.heappop(pq)
        if d > dist.get((c, ax), math.inf):
            continue
        if c == goal:
            acts = []
            s = (c, ax)
            while s != start_state:
                ps, act = prev[s]
                acts.append(act)
                s = ps
            return acts[::-1], d
        succ = []
        if layout.is_aisle(c):
            nax = "Y" if ax == "X" else "X"
            succ.append(((c, nax), turn_cost(nax), ("turn", c, nax)))
        for sign in (1, -1):
            path = []
            for nc in layout.neighbours_along(c, ax, sign):
                if not ok(nc):
                    break
                path.append(nc)
                succ.append(((nc, ax), drive_cost(ax, len(path)), ("drive", ax, list(path))))
        for s2, w, act in succ:
            nd = d + w
            if nd < dist.get(s2, math.inf) - 1e-9:
                dist[s2] = nd
                prev[s2] = ((c, ax), act)
                k += 1
                heapq.heappush(pq, (nd, k, s2[0], s2[1]))
    return None
