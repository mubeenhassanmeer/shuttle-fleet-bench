"""Fleet simulation with planned reservations (policies RES and ZONE).

RES  : a shuttle is given a job only when its whole plan can be reserved in
       space and time: to the pallet, lift, to the destination, set down, and
       on to its own parking cell (haven), where it may stay for ever.
ZONE : the same, but each shuttle keeps to its own block (one shuttle per zone).

The workload is saturated: there is always a queue of orders, half storage
(port -> free cell) and half retrieval (stored pallet -> port). A retrieval
whose pallet is boxed in first moves the blocking pallet (a relocation).
"""
from __future__ import annotations

import heapq
import math
import random
from collections import deque
from dataclasses import dataclass, field

from planner import INF, Table, plan_leg
from rack import Layout, TimeModel, static_route


# ---------------------------------------------------------------------------
def reachable_loaded(layout, src, pallets, allowed=None):
    """Cells a loaded shuttle can reach from src, ignoring other shuttles."""
    seen = set()
    out = set()
    dq = deque([(src, "X"), (src, "Y")] if layout.is_aisle(src) else [(src, "X")])
    while dq:
        c, ax = dq.popleft()
        if (c, ax) in seen:
            continue
        seen.add((c, ax))
        out.add(c)
        if layout.is_aisle(c):
            dq.append((c, "Y" if ax == "X" else "X"))
        for sign in (1, -1):
            for nc in layout.neighbours_along(c, ax, sign):
                if nc in pallets or (allowed is not None and nc not in allowed):
                    break
                dq.append((nc, ax))
    return out


@dataclass
class Job:
    kind: str            # store | retrieve | relocate
    src: tuple
    dst: tuple | None
    port: tuple
    zone: int | None
    t_created: float
    jid: int = 0


@dataclass
class Shuttle:
    sid: int
    haven: tuple
    cell: tuple
    axis: str = "X"
    t_av: float = 0.0
    parked: bool = True
    zone: int | None = None
    allowed: set | None = None
    busy_time: float = 0.0


@dataclass
class Config:
    layout: str = "twin"         # twin | medium
    n: int = 2
    policy: str = "RES"          # RES | ZONE
    router: str = "sipp"         # cells | twin | time | sipp
    dispatch: str = "time"       # cells | time
    world: str = "twin"          # twin | unit
    rack: str = "open"
    margin: str = "nominal"
    fill: float = 0.6
    hours: float = 2.0
    warm_h: float = 0.25
    seed: int = 0
    plan_world: str | None = None   # model the planner believes (default = world)
    keep_history: bool = False      # keep all reservations (for the validity test)
    hold_stores: bool = False       # warehouse rule: hold stores back when the rack is too full


def make_layout(name):
    if name == "twin":
        return Layout(blocks=1, w=3, H=3, name="twin")
    if name == "medium":
        return Layout(blocks=3, w=3, H=6, name="medium")
    if name == "wide":
        return Layout(blocks=2, w=5, H=4, name="wide")
    raise ValueError(name)


class FleetSim:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.rng = random.Random(cfg.seed)
        self.L = make_layout(cfg.layout)
        self.tm = TimeModel(cfg.world, cfg.rack, cfg.margin)
        self.table = Table()
        self.T_end = 3600 * (cfg.hours + cfg.warm_h)
        self.warm = 3600 * cfg.warm_h
        L = self.L
        # pallets
        k = int(round(cfg.fill * len(L.storage)))
        for c in self.rng.sample(L.storage, k):
            self.table.pallet_put(c, 0.0)
        self.targeted = set()
        self.dst_res = set()
        # stores wait above the fill target plus a 10 % dig-out reserve
        self.store_cap = k + max(1, int(round(0.1 * len(L.storage))))
        # shuttles
        self.sh = []
        if cfg.policy == "ZONE":
            n = min(cfg.n, L.blocks)
            for b in range(n):
                zc = L.zone_cells(b)
                hv = [h for h in L.havens if h in zc][0]
                self.sh.append(Shuttle(b, hv, hv, zone=b, allowed=zc))
        else:
            for i in range(cfg.n):
                hv = L.havens[i]
                self.sh.append(Shuttle(i, hv, hv))
        for s in self.sh:
            self.table.add(s.sid, [(s.cell, 0.0, INF, False)])
        self.pending = []
        self.jid = 0
        self.done = []          # (t_done, kind, job lead time)
        self.relocs = 0
        self.plan_fail = 0
        self.stalled = False
        self.events = []

    # ---- pallet bookkeeping ---------------------------------------------------
    def present(self, c, t):
        return any(p[0] <= t < p[1] for p in self.table.pal.get(c, ()))

    def occupancy(self, t):
        """Pallets in the rack now plus pallets on their way to a cell."""
        return sum(self.present(c, t) for c in self.L.storage) + len(self.dst_res)

    def static_pallets(self, t):
        return {c for c, lst in self.table.pal.items() if any(p[1] > t for p in lst)}

    def zone_of(self, c):
        b = self.L.block_of_col.get(c[0])
        if b is None:
            b = self.L.block_of_col.get(c[0] + 1, self.L.blocks - 1)
        return b

    # ---- orders -------------------------------------------------------------
    def new_order(self, t, zone=None):
        L = self.L
        kind = "store" if (self.jid % 2 == 0) else "retrieve"
        if self.cfg.hold_stores and self.occupancy(t) >= self.store_cap:
            kind = "retrieve"   # stores are on hold: order a retrieval instead
        self.jid += 1
        if kind == "retrieve":
            cands = [c for c in L.storage if self.present(c, t) and c not in self.targeted
                     and c not in [j.src for j in self.pending]
                     and (zone is None or self.zone_of(c) == zone)]
            if not cands:
                kind = "store"
            else:
                c = self.rng.choice(cands)
                b = self.zone_of(c)
                return Job("retrieve", c, L.ports[b], L.ports[b], zone, t, self.jid)
        b = zone if zone is not None else self.rng.randrange(L.blocks)
        return Job("store", L.ports[b], None, L.ports[b], zone, t, self.jid)

    def fill_orders(self, t):
        if self.cfg.policy == "ZONE":   # each zone keeps its own short queue
            for z in range(len(self.sh)):
                while sum(j.zone == z for j in self.pending) < 4:
                    self.pending.append(self.new_order(t, z))
            return
        while len(self.pending) < 2 * len(self.sh) + 2:
            self.pending.append(self.new_order(t))

    # ---- destination choice ----------------------------------------------------
    def choose_dst(self, src, t, zone, exclude=frozenset()):
        L = self.L
        pal = self.static_pallets(t) - {src}
        allowed = L.zone_cells(zone) if zone is not None else None
        reach = reachable_loaded(L, src, pal, allowed)
        free = [c for c in L.storage if c not in pal and c not in self.dst_res
                and c in reach and c not in exclude and c != src]
        if not free:
            return []
        reach_free = set(free)

        def keeps_others(c):
            r2 = reachable_loaded(L, src, pal | {c}, allowed)
            return all(f in r2 for f in reach_free if f != c)

        def dist(c):
            return abs(c[0] - src[0]) * 1.4 + abs(c[1] - src[1]) * 1.2
        free.sort(key=dist)
        good = [c for c in free if keeps_others(c)]
        return (good + [c for c in free if c not in good])[:4]

    def blocker(self, job, t):
        """For a boxed-in retrieval, the pallet to move first (or None if free)."""
        L = self.L
        pal = self.static_pallets(t) - {job.src}
        allowed = L.zone_cells(job.zone) if job.zone is not None else None
        if job.dst in reachable_loaded(L, job.src, pal, allowed):
            return None, None
        x, y = job.src
        aisles = sorted(L.aisles)
        left = max(a for a in aisles if a < x)
        right = min(a for a in aisles if a > x)
        lb = [(xx, y) for xx in range(left + 1, x) if (xx, y) in pal]
        rb = [(xx, y) for xx in range(x + 1, right) if (xx, y) in pal]
        if allowed is not None:
            if (right, y) not in allowed:
                rb = None
            if (left, y) not in allowed:
                lb = None
        sides = [s for s in ((lb, "L"), (rb, "R")) if s[0] is not None]
        sides.sort(key=lambda s: len(s[0]))
        blk, side = sides[0]
        if not blk:
            return None, None
        b = min(blk) if side == "L" else max(blk)
        seg = {(xx, y) for xx in (range(left + 1, x) if side == "L" else range(x + 1, right))}
        return b, seg | {job.src}

    # ---- planning ---------------------------------------------------------------
    def estimate(self, s, c):
        dx, dy = abs(s.cell[0] - c[0]), abs(s.cell[1] - c[1])
        if self.cfg.dispatch == "cells":
            return dx + dy
        if self.tm.world == "unit":
            return dx + dy
        return dx * self.tm.drive("X", 0, 1)[0] + dy * self.tm.drive("Y", 0, 1)[0]

    def try_plan(self, s, job, dst, t):
        tb = self.table
        snap = [(c, r[0], r[1], r[3]) for c, lst in tb.res.items() for r in lst if r[2] == s.sid]
        tb.remove_owner_after(s.sid, t)
        ptm = self.plan_tm
        router = self.cfg.router
        pal = self.static_pallets(t)
        args = dict(allowed=s.allowed)
        L1 = plan_leg(tb, s.sid, ptm, self.L, s.cell, s.axis, t, job.src, False, pal, router,
                      end_dur=ptm.platform(True), **args)
        L2 = L3 = None
        if L1:
            c1, a1, t1 = L1.end
            pal2 = pal - {job.src}
            tb.add(s.sid, L1.entries)
            L2 = plan_leg(tb, s.sid, ptm, self.L, c1, a1, t1, dst, True, pal2, router,
                          end_dur=ptm.platform(False), **args)
            if L2:
                c2, a2, t2 = L2.end
                if job.kind != "retrieve" and tb.loaded_after(dst, t2, s.sid):
                    L2 = None
                else:
                    tb.add(s.sid, L2.entries)
                    L3 = plan_leg(tb, s.sid, ptm, self.L, c2, a2, t2, s.haven, False, pal2,
                                  router, forever=True, **args)
        # restore table, then either commit or give the snapshot back
        for c in tb.res:
            tb.res[c] = [r for r in tb.res[c] if r[2] != s.sid]
        if not (L1 and L2 and L3):
            tb.add(s.sid, snap)
            return None
        keep = [e for e in snap if e[1] < t]
        keep = [(c, a, min(b, t), ld) for c, a, b, ld in keep]
        tb.add(s.sid, keep + L1.entries + L2.entries + L3.entries)
        return L1, L2, L3

    def execute_real_time(self, legs):
        """When planner and world differ, re-time the plan in the true world.

        Not used for the RES policy (plans are executed as reserved); see run_mismatch."""
        return legs

    def commit(self, s, job, dst, legs, t):
        L1, L2, L3 = legs
        t_up_end = L1.end[2]
        t_down_end = L2.end[2]
        if job.kind != "store":
            self.table.pallet_take(job.src, t_up_end - self.plan_tm.platform(True))
            self.targeted.add(job.src)
        if job.kind != "retrieve":
            self.table.pallet_put(dst, t_down_end)
            self.dst_res.add(dst)
        if job.kind == "relocate":   # the moved pallet may itself be on order
            for p in self.pending:
                if p.kind == "retrieve" and p.src == job.src:
                    p.src = dst
        s.busy_time += max(0.0, min(t_down_end, self.T_end) - t)
        s.cell, s.axis = L2.end[0], L2.end[1]
        s.t_av = t_down_end
        s.parked = False
        s.haven_arrival = L3.end[2]
        s.haven_axis = L3.end[1]
        heapq.heappush(self.events, (t_down_end, s.sid, "free", job, dst))

    def dispatch(self, t, avail):
        self.fill_orders(t)
        progress = True
        while progress and avail:
            progress = False
            look = list(self.pending)
            if self.cfg.hold_stores and self.occupancy(t) >= self.store_cap:
                look = [j for j in look if j.kind != "store"]   # held stores do not block the queue
            for job in look[:max(6, len(look) if self.cfg.policy == 'ZONE' else 6)]:
                todo = job
                dst = job.dst
                if job.kind == "retrieve":
                    if job.src in self.targeted or not self.present(job.src, t):
                        continue
                    b, seg = self.blocker(job, t)
                    if b is not None:
                        if b in self.targeted:
                            continue
                        dsts = self.choose_dst(b, t, job.zone, exclude=seg)
                        todo = Job("relocate", b, None, job.port, job.zone, t, -1)
                    else:
                        dsts = [job.dst]
                else:
                    if self.cfg.hold_stores and self.occupancy(t) >= self.store_cap:
                        continue
                    dsts = self.choose_dst(job.src, t, job.zone)
                if not dsts:
                    continue
                cand = [s for s in avail if job.zone is None or s.zone == job.zone]
                cand.sort(key=lambda s: self.estimate(s, todo.src))
                done = False
                for s in cand:
                    for d in dsts[:2]:
                        legs = self.try_plan(s, todo, d, t)
                        if legs:
                            self.commit(s, todo, d, legs, t)
                            avail.remove(s)
                            if todo is job:
                                self.pending.remove(job)
                            else:
                                self.relocs += 1
                            done = True
                            break
                        self.plan_fail += 1
                    if done:
                        break
                if done:
                    progress = True
                    break

    def run(self):
        cfg = self.cfg
        pw = cfg.plan_world or cfg.world
        self.plan_tm = TimeModel(pw, cfg.rack, cfg.margin)
        self.fill_orders(0.0)
        t = 0.0
        self.dispatch(t, [s for s in self.sh])
        n_iter = 0
        while self.events:
            t, sid, kind, job, dst = heapq.heappop(self.events)
            if t > self.T_end:
                break
            s = self.sh[sid]
            if kind == "free":
                if job.kind != "store":
                    self.targeted.discard(job.src)
                if job.kind != "retrieve":
                    self.dst_res.discard(dst)
                if job.kind in ("store", "retrieve"):
                    self.done.append((t, job.kind, t - job.t_created))
                avail = [s] + [x for x in self.sh if x.parked]
                self.dispatch(t, avail)
                if s in avail:   # not given a job: it goes home
                    heapq.heappush(self.events, (s.haven_arrival, sid, "home", None, None))
            else:   # arrived at haven
                s.cell, s.axis, s.parked = s.haven, s.haven_axis, True
                self.dispatch(t, [x for x in self.sh if x.parked])
            n_iter += 1
            if n_iter % 200 == 0 and not cfg.keep_history:
                self.table.prune(t)
        if not self.events and t < self.T_end:
            self.stalled = True
            self.t_stall = t
        return self.metrics()

    def metrics(self):
        win = [d for d in self.done if self.warm <= d[0] < self.T_end]
        hours = (self.T_end - self.warm) / 3600
        lead = [d[2] for d in win]
        return {
            "jobs_per_h": len(win) / hours,
            "lead_mean_s": sum(lead) / len(lead) if lead else math.nan,
            "relocations_per_h": self.relocs / ((self.T_end) / 3600),
            "stalled": self.stalled,
            "t_stall_s": getattr(self, "t_stall", math.nan),
            "plan_fail": self.plan_fail,
            "busy_frac": sum(s.busy_time for s in self.sh) / (len(self.sh) * self.T_end),
        }


if __name__ == "__main__":
    import sys
    import time
    for n in (1, 2, 3):
        t0 = time.time()
        m = FleetSim(Config(n=n, hours=1, seed=1)).run()
        print(n, {k: (round(v, 2) if isinstance(v, float) else v) for k, v in m.items()},
              f"{time.time()-t0:.1f}s")
