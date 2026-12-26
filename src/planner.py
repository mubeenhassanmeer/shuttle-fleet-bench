"""Continuous-time cell reservations and leg planning.

A shuttle occupies a cell from the moment its envelope (body or pallet, plus
the distance claimed ahead) overlaps the cell until its rear leaves it. Plans
reserve those windows; two shuttles never hold one cell at the same time.
Pallets are tracked as time windows too, because a loaded shuttle may not
enter a cell while a pallet is stored there.
"""
from __future__ import annotations

import heapq
import math

from rack import PITCH, static_route

INF = math.inf
EPS = 1e-6


class Table:
    def __init__(self):
        self.res = {}      # cell -> list of [t0, t1, owner, loaded]
        self.pal = {}      # cell -> list of [t0, t1]

    # ---- shuttle reservations -------------------------------------------
    def add(self, owner, entries):
        for c, t0, t1, ld in entries:
            if t1 > t0 + 1e-9 or t1 == INF:
                self.res.setdefault(c, []).append([t0, t1, owner, ld])

    def remove_owner_after(self, owner, t):
        """Drop the owner's reservations from time t on (truncate those that span t)."""
        for c, lst in self.res.items():
            keep = []
            for r in lst:
                if r[2] != owner:
                    keep.append(r)
                elif r[1] <= t + 1e-9:
                    keep.append(r)
                elif r[0] < t:
                    keep.append([r[0], t, owner, r[3]])
            self.res[c] = keep

    def prune(self, t):
        for c in self.res:
            self.res[c] = [r for r in self.res[c] if r[1] > t - 1.0]

    def bump(self, c, a, b, owner):
        """If [a,b] overlaps another owner's window on c, return that window's end."""
        worst = None
        for t0, t1, o, _ in self.res.get(c, ()):
            if o != owner and t0 < b - EPS and t1 > a + EPS:
                worst = t1 if worst is None else max(worst, t1)
        return worst

    def hold_end(self, c, t, owner):
        """End of the free window on c that contains t (None if t is not free)."""
        end = INF
        for t0, t1, o, _ in self.res.get(c, ()):
            if o == owner:
                continue
            if t0 <= t + EPS < t1:
                return None
            if t0 > t and t0 < end:
                end = t0
        return end

    def loaded_after(self, c, t, owner):
        return any(o != owner and ld and t1 > t + EPS for t0, t1, o, ld in self.res.get(c, ()))

    # ---- pallets ----------------------------------------------------------
    def pallet_bump(self, c, a, b):
        worst = None
        for t0, t1 in self.pal.get(c, ()):
            if t0 < b - EPS and t1 > a + EPS:
                worst = t1 if worst is None else max(worst, t1)
        return worst

    def pallet_put(self, c, t):
        self.pal.setdefault(c, []).append([t, INF])

    def pallet_take(self, c, t):
        for p in self.pal.get(c, ()):
            if p[1] == INF:
                p[1] = t
                return
        raise RuntimeError(f"no pallet at {c}")


def earliest_departure(table, owner, cells, occ, t_min, hold, loaded, max_iter=200):
    """Earliest t0 >= t_min at which a drive over `cells` (cells[0] = start) fits.

    occ: windows (a_j, b_j) relative to t0. hold: the shuttle may stay in the
    start cell only until `hold`. Returns t0 or None.
    """
    t = t_min
    for _ in range(max_iter):
        if t + occ[0][1] > hold + EPS:
            return None
        moved = False
        for j in range(1, len(cells)):
            a, b = occ[j]
            if j == len(cells) - 1:
                b = b + 0.5   # must be able to stay a moment after arriving
            e = table.bump(cells[j], t + a, t + b, owner)
            if e is None and loaded:
                e = table.pallet_bump(cells[j], t + a, t + b)
            if e is not None:
                if e == INF:
                    return None
                t = e - a + EPS
                moved = True
                break
        if not moved:
            return t
    return None


class Leg:
    """Result of planning one leg: reservations, end state and action log."""

    def __init__(self):
        self.entries = []
        self.log = []
        self.end = None   # (cell, axis, t)


def schedule_actions(table, owner, tm, actions, start, axis, t, loaded, end_dur, forever):
    """Schedule a fixed list of route actions in time (waiting where needed)."""
    leg = Leg()
    c, ax, t_arr = start, axis, t
    stay_from = t
    for act in actions:
        hold = table.hold_end(c, t_arr, owner)
        if hold is None:
            return None
        if act[0] == "turn":
            d = tm.axis_change(act[2], loaded)
            t0 = t_arr
            if t0 + d > hold + EPS:
                return None
            leg.log.append(("turn", c, act[2], t0, t0 + d))
            t_arr = t0 + d
            ax = act[2]
            continue
        _, dax, path = act
        n = len(path)
        cells = [c] + path
        T, occ = tm.occupancy(dax, loaded, n)
        t0 = earliest_departure(table, owner, cells, occ, t_arr, hold, loaded)
        if t0 is None:
            return None
        leg.entries.append((c, stay_from, t0 + occ[0][1], loaded))
        for j in range(1, n):
            leg.entries.append((cells[j], t0 + occ[j][0], t0 + occ[j][1], loaded))
        leg.log.append(("drive", c, path[-1], dax, n, t0, t0 + T))
        c, ax = path[-1], dax
        stay_from = t0 + occ[n][0]
        t_arr = t0 + T
    hold = table.hold_end(c, t_arr, owner)
    if hold is None:
        return None
    if forever:
        if hold != INF:
            return None
        leg.entries.append((c, stay_from, INF, loaded))
        leg.end = (c, ax, t_arr)
        return leg
    if t_arr + end_dur > hold + EPS:
        return None
    leg.entries.append((c, stay_from, t_arr + end_dur, loaded))
    leg.end = (c, ax, t_arr + end_dur)
    leg.stay_from = t_arr + end_dur
    return leg


def plan_leg(table, owner, tm, layout, start, axis, t, goal, loaded, pallets,
             router, end_dur=0.0, forever=False, allowed=None, blocked=frozenset()):
    """Plan one leg. router: "cells" | "twin" | "time" (fixed route, then timed)
    or "sipp" (search in space and time)."""
    if router == "sipp":
        return sipp_leg(table, owner, tm, layout, start, axis, t, goal, loaded,
                        end_dur, forever, allowed)
    r = static_route(layout, start, axis, goal, loaded, pallets, cost=router, tm=tm,
                     blocked=blocked, allowed=allowed)
    if r is None:
        return None
    return schedule_actions(table, owner, tm, r[0], start, axis, t, loaded, end_dur, forever)


def sipp_leg(table, owner, tm, layout, start, axis, t, goal, loaded, end_dur, forever, allowed):
    """Earliest-arrival search over (cell, axis, free window) with waiting.

    Drives stop only at aisle cells, at the goal, or anywhere along an aisle;
    each drive leaves at the earliest feasible time (no later departures are
    tried, so the search is not complete)."""
    from rack import UNIT_CELL_S
    vx = tm.speed("X") if tm.world == "twin" else PITCH["X"] / UNIT_CELL_S
    vy = tm.speed("Y") if tm.world == "twin" else PITCH["Y"] / UNIT_CELL_S

    def h(c):
        return abs(c[0] - goal[0]) * PITCH["X"] / vx + abs(c[1] - goal[1]) * PITCH["Y"] / vy

    def ok_cell(c):
        return allowed is None or c in allowed

    hold0 = table.hold_end(start, t, owner)
    if hold0 is None:
        return None
    best = {}
    pq = [(t + h(start), 0, start, axis, t, None)]
    parent = {}
    k = 0
    while pq:
        f, _, c, ax, ta, pkey = heapq.heappop(pq)
        hold = table.hold_end(c, ta, owner)
        if hold is None:
            continue
        key = (c, ax, round(hold, 4) if hold != INF else INF)
        if key in best and best[key] <= ta + 1e-9:
            continue
        best[key] = ta
        parent[key] = pkey
        if c == goal:
            okgoal = (hold == INF) if forever else (ta + end_dur <= hold + EPS)
            if okgoal:
                acts = []
                kk = key
                while parent[kk] is not None:
                    pk, act = parent[kk]
                    acts.append(act)
                    kk = pk
                acts.reverse()
                return schedule_actions(table, owner, tm, acts, start, axis, t, loaded,
                                        end_dur, forever)
        if layout.is_aisle(c):
            nax = "Y" if ax == "X" else "X"
            d = tm.axis_change(nax, loaded)
            if ta + d <= hold + EPS:
                k += 1
                heapq.heappush(pq, (ta + d + h(c), k, c, nax, ta + d, (key, ("turn", c, nax))))
        for sign in (1, -1):
            path = []
            for nc in layout.neighbours_along(c, ax, sign):
                if not ok_cell(nc):
                    break
                path.append(nc)
                if not (layout.is_aisle(nc) or nc == goal or ax == "Y"):
                    continue
                n = len(path)
                T, occ = tm.occupancy(ax, loaded, n)
                t0 = earliest_departure(table, owner, [c] + path, occ, ta, hold, loaded)
                if t0 is None:
                    continue
                k += 1
                heapq.heappush(pq, (t0 + T + h(nc), k, nc, ax, t0 + T,
                                    (key, ("drive", ax, list(path)))))
    return None
