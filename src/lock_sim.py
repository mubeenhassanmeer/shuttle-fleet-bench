"""Reactive fleet control (policy LOCK), as many simple fleet managers work.

Each shuttle follows a static shortest route (re-computed before every drive)
and, before each drive, locks every cell it will pass. It keeps the lock on
its current cell while it waits. Locks are released as the shuttle's rear
leaves each cell. Parked shuttles are routed around. If the shuttles that wait
form a cycle (each waits for a cell another one holds), that is a deadlock:
the run stops and records it.
"""
from __future__ import annotations

import heapq
import math

from planner import INF
from rack import static_route
from sim import Config, FleetSim, Job


class LockSim(FleetSim):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.lock = {}            # cell -> sid
        for s in self.sh:
            self.lock[s.cell] = s.sid
            s.prog = []           # list of (goal, loaded, end action)
            s.job = None
            s.waiting_on = set()
            s.state = "parked"
        self.deadlock = False
        self.deadlock_kind = ""
        self.t_deadlock = math.nan
        self.last_progress = 0.0
        self.k = 0
        self.waits = 0

    def push(self, t, *ev):
        self.k += 1
        heapq.heappush(self.events, (t, self.k) + ev)

    # ---- job start ---------------------------------------------------------
    def assign(self, t):
        free = [s for s in self.sh if s.state in ("parked", "idle", "homing")]
        self.fill_orders(t)
        while free:
            given = False
            for job in list(self.pending)[:6]:
                todo, dsts = job, None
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
                    dsts = self.choose_dst(job.src, t, job.zone)
                if not dsts:
                    continue
                cand = sorted(free, key=lambda s: self.estimate(s, todo.src))
                s = cand[0]
                d = dsts[0]
                if todo.kind != "store":
                    self.targeted.add(todo.src)
                if todo.kind != "retrieve":
                    self.dst_res.add(d)
                if todo is job:
                    self.pending.remove(job)
                else:
                    self.relocs += 1
                    for p in self.pending:
                        if p.kind == "retrieve" and p.src == todo.src:
                            p.src = d
                s.job = (todo, d, t)
                s.prog = [(todo.src, False, "up"), (d, True, "down"), (s.haven, False, "park")]
                s.state = "busy"
                free.remove(s)
                self.push(t, "step", s.sid)
                given = True
                break
            if not given:
                break

    # ---- execution -----------------------------------------------------------
    def blocked_cells(self, s):
        return frozenset(x.cell for x in self.sh if x is not s and x.state == "parked")

    def step(self, s, t):
        if not s.prog:
            return
        goal, loaded, end = s.prog[0]
        if s.cell == goal:
            if end == "park":
                s.prog.pop(0)
                s.state = "parked"
                self.assign(t)
                return
            d = self.tm.platform(end == "up")
            todo, dst, t0 = s.job
            if end == "up" and todo.kind != "store":
                self.table.pallet_take(todo.src, t)
            s.prog.pop(0)
            s.state = "lifting" if s.state == "busy" else s.state
            self.push(t + d, "lifted", s.sid, end)
            return
        pal = self.static_pallets(t) - ({s.cell} if loaded else set())
        cost = self.cfg.router if self.cfg.router != "sipp" else "time"
        r = None
        if self.cfg.policy == "LOCKR":
            # route round the cells other shuttles hold right now, if possible
            held = frozenset(c for c, o in self.lock.items() if o != s.sid)
            r = static_route(self.L, s.cell, s.axis, goal, loaded, pal, cost=cost, tm=self.tm,
                             blocked=self.blocked_cells(s) | held, allowed=s.allowed)
        if r is None:
            r = static_route(self.L, s.cell, s.axis, goal, loaded, pal, cost=cost, tm=self.tm,
                             blocked=self.blocked_cells(s), allowed=s.allowed)
        if r is None:
            s.waiting_on = {"route"}
            self.waits += 1
            return
        act = r[0][0]
        if act[0] == "turn":
            d = self.tm.axis_change(act[2], loaded)
            s.axis = act[2]
            self.push(t + d, "step", s.sid)
            return
        _, ax, path = act
        holders = {self.lock[c] for c in path if self.lock.get(c, s.sid) != s.sid}
        if holders:
            s.waiting_on = holders
            self.waits += 1
            if self.cycle(s):
                self.deadlock = True
                self.deadlock_kind = "cycle"
                self.t_deadlock = t
            return
        s.waiting_on = set()
        self.last_progress = t
        for c in path:
            self.lock[c] = s.sid
        T, occ = self.tm.occupancy(ax, loaded, len(path))
        cells = [s.cell] + path
        for j in range(len(path)):
            self.push(t + occ[j][1], "release", s.sid, cells[j])
        s.cell = path[-1]
        s.axis = ax
        self.push(t + T, "step", s.sid)

    def cycle(self, s0):
        """Is s0 part of a cycle in the wait-for graph?"""
        seen = set()
        stack = [s0.sid]
        while stack:
            u = stack.pop()
            for v in self.sh[u].waiting_on:
                if v == "route":
                    continue
                if v == s0.sid:
                    return True
                if v not in seen and self.sh[v].waiting_on:
                    seen.add(v)
                    stack.append(v)
        return False

    def run(self):
        self.plan_tm = self.tm
        self.fill_orders(0.0)
        self.assign(0.0)
        t = 0.0
        while self.events and not self.deadlock:
            ev = heapq.heappop(self.events)
            t = ev[0]
            if t > self.T_end:
                break
            kind, sid = ev[2], ev[3]
            s = self.sh[sid]
            if t - self.last_progress > 900 and any(x.state not in ("parked",) for x in self.sh):
                # nobody has started a drive for 15 min although work is open
                self.deadlock, self.deadlock_kind = True, "standstill"
                self.t_deadlock = self.last_progress
                break
            if kind == "step":
                self.step(s, t)
            elif kind == "release":
                c = ev[4]
                if self.lock.get(c) == sid and s.cell != c:
                    del self.lock[c]
                for x in self.sh:
                    if x.waiting_on and sid in x.waiting_on or "route" in x.waiting_on:
                        x.waiting_on = set()
                        self.push(t, "step", x.sid)
            elif kind == "lifted":
                end = ev[4]
                todo, dst, t0 = s.job
                if end == "down":
                    if todo.kind != "retrieve":
                        self.table.pallet_put(dst, t)
                        self.dst_res.discard(dst)
                    if todo.kind != "store":
                        self.targeted.discard(todo.src)
                    if todo.kind in ("store", "retrieve"):
                        self.done.append((t, todo.kind, t - todo.t_created))
                    self.last_progress = t
                    s.busy_time += max(0.0, min(t, self.T_end) - t0)
                    s.state = "homing"
                    self.assign(t)
                    if s.state == "homing":
                        self.push(t, "step", s.sid)
                    # a parked shuttle may now be routable; retry the waiting ones
                    for x in self.sh:
                        if x.waiting_on:
                            x.waiting_on = set()
                            self.push(t, "step", x.sid)
                else:
                    self.push(t, "step", s.sid)
        if not self.deadlock and not self.events and t < self.T_end:
            self.deadlock, self.deadlock_kind = True, "standstill"
            self.t_deadlock = t
        m = self.metrics()
        m["deadlock"] = self.deadlock
        m["t_deadlock_s"] = self.t_deadlock
        m["deadlock_kind"] = self.deadlock_kind
        if self.deadlock:   # throughput only over the time it ran
            win = [d for d in self.done if self.warm <= d[0] < self.t_deadlock]
            span = max(self.t_deadlock - self.warm, 1.0)
            m["jobs_per_h_until_deadlock"] = len(win) / span * 3600
        return m


if __name__ == "__main__":
    import time
    for pol in ("LOCK", "LOCKR"):
        for lay, ns in (("twin", (2, 3)), ("medium", (2, 4, 6))):
            for n in ns:
                t0 = time.time()
                m = LockSim(Config(layout=lay, n=n, policy=pol, router="time", hours=1,
                                   seed=2)).run()
                print(pol, lay, n, {k: (round(v, 1) if isinstance(v, float) else v)
                                    for k, v in m.items() if k in ("jobs_per_h", "deadlock",
                                    "t_deadlock_s", "stalled", "jobs_per_h_until_deadlock")},
                      f"{time.time()-t0:.1f}s")
