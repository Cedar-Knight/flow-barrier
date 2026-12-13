"""Microscopic test of one inward peak on A with a competing approach C and shared exit B."""
import argparse
from collections import deque
from concurrent.futures import ProcessPoolExecutor
import csv
import hashlib
from pathlib import Path
import random
import subprocess
import tempfile
import xml.etree.ElementTree as ET

from field_replay import pilot

sim = pilot.sim
NET = Path(__file__).with_name("network")
SCENES = ("peak", "balanced", "side", "limited")
RULES = ("fixed", "clock", "local", "region")
END = 1560


def make_net(side_green=14):
    if side_green not in range(14,29,2):
        raise ValueError("Signal setting outside test grid")
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / 'road.net.xml'
        subprocess.run(["netconvert", "-n", str(NET / "region.nod.xml"),
                        "-e", str(NET / "region.edg.xml"), "-x", str(NET / "region.con.xml"),
                        "--no-turnarounds", "-o", str(dst)], check=True)
        xml = ET.parse(dst)
    indices = sorted((int(e.get("linkIndex")), e.get("from"), e.get("to"))
                     for e in xml.findall("connection") if e.get("tl") == "J")
    if [(a, b) for _, a, b in indices] != [('return', 'out')]*2 + [('C', 'B')] + [('in', 'B')]*3:
        raise ValueError(indices)
    for lane in xml.findall("edge[@function='internal']/lane"):
        lane.set("changeLeft", "authority")
        lane.set("changeRight", "authority")
    program = xml.find('tlLogic[@id="J"]')
    for e in list(program):
        program.remove(e)
    for duration, state in ((52-side_green, "GGrGGG"), (3, "yyryyy"), (1, "rrrrrr"),
                            (side_green, "rrGrrr"), (3, "rryrrr"), (1, "rrrrrr")):
        ET.SubElement(program, 'phase', duration=str(duration), state=state)
    return ET.tostring(xml.getroot(), encoding='utf-8')


def traffic(scene, seed):
    # The C spike is an addition. Keep the entire A stream unchanged.
    rows = []
    for j, leg in enumerate("ARC"):
        generator = random.Random(10000 * (1 + j) + seed)
        flows = (438, 437, 60) if scene == 'balanced' else (750, 125, 150 if scene == 'side' else 60)
        for start, duration, counts in ((0, 300, (75, 50, 20)), (300, 900, flows),
                                        (1200, 360, (90, 60, 24))):
            for _ in range(counts[j]):
                t = start * 2 + generator.randrange(2 * duration)
                rows.append((t, 'out' if leg == 'R' else 'in', leg + str(len(rows))))
    return sorted(rows)


def xml_routes(trips):
    lines = pilot.routes(trips).splitlines()
    out = lines[:2] + ['<route id="A" edges="in B exit"/>', '<route id="C" edges="C B exit"/>',
                       '<route id="R" edges="return out"/>']
    for tick, _, vid in trips:
        out.append(f'<vehicle id="{vid}" type="car" route="{vid[0]}" depart="{tick*0.5}" '
                   'departLane="free" departSpeed="max"/>')
    return ("\n".join(out + ['</routes>']) + '\n').encode()


class Monitor:
    clearance_limit = 720
    groups = {"in_2": ("in_2", ":J_3_2"), "out_1": ("return_1", ":J_0_1", "out_1")}

    def __init__(self, trips, rule, speed):
        self.rule = rule
        self.speed = speed
        self.observed = [[0, 0, 0] for _ in range(END // 60)]
        for tick, _, vid in trips:
            self.observed[tick//120]["ARC".index(vid[0])] += 1
        self.max_b = self.max_halt = self.b_halt = self.c_halt = 0
        self.spill = 0
        self.max_c = 0
        self.readings = deque(maxlen=120)
        self.active_ids = set()

    def before_step(self, t):
        if t == 0:
            sim.edge.setMaxSpeed("exit", self.speed)
            # netconvert copies the initial entry restriction onto the through
            # connection. Keep the downstream path open so admitted cars can drain.
            sim.lane.setAllowed(":J_3_2", ["passenger", "private"])

    def close_entry(self, old):
        # Preserve through permission for cars that already entered the approach.
        # A new request is always a passenger and cannot use this private class.
        source = self.groups[old][0]
        if old != source:
            sim.lane.setAllowed(old, ["passenger", "private"])
        sim.lane.setAllowed(source, ["passenger", "private"])
        ids = sim.lane.getLastStepVehicleIDs(source)
        for vid in ids:
            sim.vehicle.setVehicleClass(vid, "private")
        sim.lane.setAllowed(source, ["authority", "private"])
        for vid in ids:
            sim.vehicle.updateBestLanes(vid)

    def after_step(self, t):
        # Each observation covers the preceding 0.5 s, including the drain period.
        # A vehicle waiting off-map can retain an obsolete lane choice. Refresh
        # the route cache for every departure under every policy, including fixed.
        for vid in sim.simulation.getDepartedIDList():
            sim.vehicle.updateBestLanes(vid)
        b = sim.edge.getLastStepVehicleNumber("B")
        bh = sim.edge.getLastStepHaltingNumber("B")
        ch = sim.edge.getLastStepHaltingNumber("C")
        self.max_b = max(self.max_b, b)
        self.max_halt = max(self.max_halt, bh)
        self.max_c = max(self.max_c, ch)
        self.b_halt += bh * 0.5
        self.c_halt += ch * 0.5
        self.spill += (b >= 30) * 0.5
        n_exit = sim.edge.getLastStepVehicleNumber("exit")
        self.readings.append((b, n_exit, n_exit*sim.edge.getLastStepMeanSpeed("exit")))
        self.active_ids.update(sim.lane.getLastStepVehicleIDs("in_2"))
        if all(any(sim.lane.getLastStepVehicleNumber(link) for link in group)
               for group in self.groups.values()):
            trace = {lane: [(vid, sim.vehicle.getLaneID(vid), sim.vehicle.getLanePosition(vid))
                            for vid in sim.lane.getLastStepVehicleIDs(lane)]
                     for group in self.groups.values() for lane in group}
            raise RuntimeError(f"Opposing occupancy at J {t} {self.rule} {trace}")

    def __call__(self, t, past, layout):
        if self.rule == "fixed":
            return 2
        if self.rule == "clock":
            return 3 if 300 <= t < 1200 else 2
        if t < 120:
            return 2
        # Only the last two complete minutes are observable.
        a, r, c = (sum(pair) for pair in zip(*self.observed[t//60-2:t//60]))
        if self.rule == "region":
            # Vehicle-weighted observed exit speed, never the scenario or speed limit.
            load, vehicles, speeds = zip(*self.readings)
            if (not sum(vehicles) or sum(speeds) < 8*sum(vehicles) or max(load) >= 36
                    or (max(load) >= 30 and c >= 18)):
                return 2
        if layout == 3:
            return 3 if a >= 60 and r <= 32 else 2
        return 3 if a >= 80 and r <= 26 else 2


def simulate(job, *, rules=RULES, network=None, ledger=None):
    scene, seed = job
    trips = traffic(scene, seed)
    routes = xml_routes(trips)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        road = Path(tmp) / 'road.net.xml'
        road.write_bytes(NETWORK if network is None else network)
        journey = road.with_name("journey.rou.xml")
        journey.write_bytes(routes)
        for rule in rules:
            control = Monitor(trips, rule, 4.0 if scene == 'limited' else 15.0)
            score, entered, arrivals = pilot.run(road, journey, trips, seed, rule, end=END,
                                                   controller=control, return_events=True)
            row = dict(scene=scene, seed=seed, rule=rule, demand_sha256=hashlib.sha256(routes).hexdigest(),
                       speed=control.speed, borrowed=len(control.active_ids), max_b=control.max_b,
                       max_b_stopped=control.max_halt, b_stopped_s=control.b_halt,
                       c_stopped_s=control.c_halt, b_busy_s=control.spill)
            row.update(score)
            for leg in "ARC":
                times = sorted(arrivals[vid] - tick * 0.5 for tick, _, vid in trips if vid[0] == leg)
                row[leg+"_n"] = len(times)
                row[leg+"_s"] = sum(times)
                row[leg+"_p95"] = times[(95*len(times)+99)//100-1]
                row[leg+"_entry_s"] = sum(entered[vid]-tick*0.5 for tick, _, vid in trips if vid[0] == leg)
            if sum(row[k+"_s"] for k in "ARC") != row["total_s"]:
                raise ValueError("Trip time accounting mismatch")
            if ledger is not None:
                ledger.extend((seed,rule,vid,tick*pilot.STEP,entered[vid],arrivals[vid])
                              for tick,_,vid in trips)
            rows.append(row)
    return rows


def init(data):
    global NETWORK
    NETWORK = data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('output', type=Path)
    ap.add_argument('--first', type=int, default=301)
    ap.add_argument('--size', type=int, default=20)
    ap.add_argument('--workers', type=int, default=3)
    ap.add_argument('--scene', choices=SCENES)
    args = ap.parse_args()
    cases = [(s, k) for k in range(args.first, args.first + args.size)
             for s in ([args.scene] if args.scene else SCENES)]
    with args.output.open("x", encoding="utf-8", newline="") as f, ProcessPoolExecutor(
            max_workers=args.workers, initializer=init, initargs=(make_net(),)) as pool:
        for i, rows in enumerate(pool.map(simulate, cases)):
            if not i:
                writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
            print(cases[i], [(r["rule"], r["mean_s"], r["borrowed"], r["b_busy_s"],
                              r["R_p95"],r["C_p95"]) for r in rows], flush=True)


if __name__ == '__main__':
    main()
