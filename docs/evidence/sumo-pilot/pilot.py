"""Isolated four-strip feasibility probe. No game access, no inferred city demand."""
import argparse
import csv
import hashlib
import random
import statistics
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import libsumo as sim
except ModuleNotFoundError as exc:
    if exc.name != "libsumo":
        raise
    # The frozen-input audit uses the pure request serializers only.
    sim = None


HERE = Path(__file__).resolve().parent
STEP = 0.5
SCENES = ("tidal", "balanced", "late")
POLICIES = ("fixed", "clock", "recent")
PAIRS = (("in_1", "out_2"), ("in_2", "out_1"))
DIRECTIONS = ("in", "out")
# Use half-second ticks for exact, reproducible release times.
END = 1980
LIMIT = 3600


def demand(scene, seed):
    """Same planned trips for every policy. Jitter order within fixed batches."""
    rng = random.Random(seed)
    lag = 240 if scene == "late" else 0
    peak = 400 if scene == "balanced" else 700
    start = 300 + lag
    blocks = [(0, start, start // 4, start // 4),
              (start, 600, peak, 800 - peak),
              (start + 600, 180, 45, 45),
              (start + 780, 600, 800 - peak, peak),
              (start + 1380, 300 - lag, (300 - lag) // 4, (300 - lag) // 4)]
    trips = []
    for t, duration, inbound, outbound in blocks:
        for direction, n in zip(DIRECTIONS, (inbound, outbound)):
            for _ in range(n):
                tick = rng.randrange(2 * t, 2 * (t + duration))
                trips.append((tick, direction, f"{direction}{len(trips)}"))
    return sorted(trips)


def routes(trips):
    car = ('<vType id="car" vClass="passenger" speedFactor="1.0" speedDev="0" '
           'sigma="0.5" tau="1.0" length="5" minGap="2.5"/>')
    lines = ["<routes>", car, '<route id="in" edges="in"/>',
             '<route id="out" edges="out"/>']
    for tick, direction, vid in trips:
        lines.append(f'<vehicle id="{vid}" type="car" route="{direction}" '
                     f'depart="{tick * STEP}" departLane="free" departSpeed="max"/>')
    return "\n".join(lines + ["</routes>"]) + "\n"


def request(policy, t, last_minute):
    if policy == "fixed":
        return 2
    if policy == "clock":
        return 3 if 300 <= t < 900 else 1 if 1080 <= t < 1680 else 2
    # Ideal upstream detector, never the throttled exit count or future demand.
    a, b = last_minute
    if a >= 50 and a >= 2 * b:
        return 3
    if b >= 50 and b >= 2 * a:
        return 1
    return 2


def run(network, route_file, trips, seed, policy, *, end=END, controller=None,
        return_events=False):
    """Close entry, drain, require 5 s empty, then release the paired lane."""
    if sim is None:
        raise RuntimeError("Install the pinned SUMO packages before simulating")
    tripinfo = network.with_name("tripinfo.xml")
    cmd = ["sumo", "-n", str(network), "-r", str(route_file), "--seed", str(seed),
           "--tripinfo-output", str(tripinfo),
           "--step-length", str(STEP), "--time-to-teleport", "-1",
           "--no-step-log", "--no-duration-log", "--collision.action", "warn"]
    sim.start(cmd)
    try:
        result, entered, arrivals = simulate(trips, policy, end=end, controller=controller)
    finally:
        sim.close()
    # Compare event clock against SUMO's independent per-trip accounting.
    released = {vid: tick * STEP for tick, _, vid in trips}
    for row in ET.parse(tripinfo).getroot().findall("tripinfo"):
        vid = row.attrib["id"]
        expected = released.pop(vid)
        if (row.get("vaporized") or float(row.get("depart")) != entered[vid]
                or float(row.get("arrival")) != arrivals[vid]
                or float(row.get("duration")) + float(row.get("departDelay"))
                != arrivals[vid] - expected):
            raise RuntimeError(f"TripInfo disagrees for {vid}")
    if released:
        raise RuntimeError("Incomplete TripInfo")
    return (result, entered, arrivals) if return_events else result


def simulate(trips, policy, *, end=END, controller=None):
    if end <= 0 or end % 60 or not trips or trips[0][0] < 0 or trips[-1][0] * STEP >= end:
        raise ValueError("Invalid demand horizon")
    planned = {vid: (tick * STEP, d) for tick, d, vid in trips}
    arrivals, entered = {}, {}
    by_minute = [[0, 0] for _ in range(end // 60)]
    for tick, d, _ in trips:
        by_minute[tick // 120][DIRECTIONS.index(d)] += 1
    if len(planned) != len(trips):
        raise ValueError("Duplicate request")
    for a, b in PAIRS:
        if sim.lane.getShape(a) != tuple(reversed(sim.lane.getShape(b))):
            raise ValueError(f"Not the same physical strip: {a}, {b}")

    # A connected approach can feed a strip through the junction. Gate its
    # upstream source and let the whole group drain before changing direction.
    groups = getattr(controller, "groups", {})
    def members(lane):
        return groups.get(lane, (lane,))

    def vehicles(lane):
        return {vid for link in members(lane) for vid in sim.lane.getLastStepVehicleIDs(link)}

    def access():
        return {lane for pair in PAIRS for lane in pair
                if "passenger" not in sim.lane.getDisallowed(members(lane)[0])}

    active = {"in_1", "out_1"}
    if access() != active:
        raise RuntimeError("Unexpected initial permissions")
    layout = target = previous = 2
    pending = None
    changes, worst_queue, released = [], 0, 0
    queue_counts = [0, 0]
    for tick in range(2 * (end + LIMIT - END)):
        t = tick * STEP
        if hasattr(controller, "before_step"):
            controller.before_step(t)
        if controller is not None and tick % 120 == 0:
            # Limit the controller to whole minutes that have already elapsed.
            if hasattr(controller, 'observe_queue'):
                controller.observe_queue(tuple(queue_counts))
            target = controller(int(t), by_minute[:tick // 120], layout) if t < end else 2
            if target not in (1, 2, 3):
                raise ValueError("Unsupported lane allocation")
        elif tick % 120 == 0 and t > 0:
            last = by_minute[tick // 120 - 1] if t <= end else (0, 0)
            proposal = request(policy, t, last)
            if policy != "recent" or previous == proposal:
                target = proposal
            previous = proposal
        if pending is None and layout != target:
            diff = 1 if target > layout else -1
            pair = PAIRS[min(layout, layout + diff) - 1]
            new, old = pair if diff == 1 else reversed(pair)
            if hasattr(controller, "close_entry"):
                controller.close_entry(old)
            else:
                sim.lane.setAllowed(members(old)[0], ["authority"])
            active.remove(old)
            if access() != active or new in active:
                raise RuntimeError("Closure not confirmed")
            pending = (old, new, diff, t)
            empty_since = None
            remaining = vehicles(old)
        sim.simulationStep()
        if hasattr(controller, "after_step"):
            controller.after_step(t + STEP)
        now = t + STEP
        if sim.simulation.getStartingTeleportNumber() or sim.simulation.getCollidingVehiclesNumber():
            raise RuntimeError(f"Teleport or collision at {now}")
        for vid in sim.simulation.getDepartedIDList():
            if vid in entered or vid not in planned:
                raise RuntimeError("Invalid departure")
            entered[vid] = t
            queue_counts[DIRECTIONS.index(planned[vid][1])] -= 1
        for vid in sim.simulation.getArrivedIDList():
            if vid in arrivals or vid not in entered:
                raise RuntimeError("Invalid arrival")
            # SUMO reports the start time of the step in which arrival occurred.
            arrivals[vid] = t
        while released < len(trips) and trips[released][0] <= tick:
            queue_counts[DIRECTIONS.index(trips[released][1])] += 1
            released += 1
        if min(queue_counts) < 0 or sum(queue_counts) != released - len(entered):
            raise RuntimeError("Bad pending count")
        worst_queue = max(worst_queue, released - len(entered))
        for a, b in PAIRS:
            if sim.lane.getLastStepVehicleNumber(a) and sim.lane.getLastStepVehicleNumber(b):
                raise RuntimeError("Both directions occupied the same strip")
        if pending:
            old, new, diff, started = pending
            current = vehicles(old)
            if current - remaining or vehicles(new):
                raise RuntimeError("Entry during clearance")
            remaining = current
            if current:
                empty_since = None
            elif empty_since is None:
                empty_since = now
                if groups:
                    sim.lane.setAllowed(members(old)[0], ["authority"])
                    sim.lane.setAllowed(old, ["authority"])
            if now - started > getattr(controller, "clearance_limit", 120):
                sample = [(v, sim.vehicle.getLanePosition(v), sim.vehicle.getSpeed(v))
                          for v in sorted(current)[:4]]
                raise RuntimeError(f"Clearance timeout {old} {policy} {started} {now} {len(current)} {sample}")
            if empty_since is not None and now - empty_since >= 5:
                if "passenger" not in sim.lane.getDisallowed(old):
                    raise RuntimeError("Physical strip still open")
                sim.lane.setAllowed(new, ["passenger"])
                if members(new)[0] != new:
                    sim.lane.setAllowed(members(new)[0], ["passenger"])
                active.add(new)
                if access() != active or old in active:
                    raise RuntimeError("Reopening not confirmed")
                layout += diff
                changes.append(f"{started:g}>{now:g}={layout}")
                pending = None
        if now >= end and len(arrivals) == len(planned) and pending is None and layout == 2:
            break
    if (arrivals.keys() != planned.keys() or entered.keys() != planned.keys()
            or pending or layout != 2):
        unfinished = set(planned) - set(arrivals)
        sample = [(v, sim.vehicle.getLaneID(v), sim.vehicle.getLanePosition(v))
                  for v in sorted(unfinished.intersection(entered))[:5]]
        raise RuntimeError(f"Incomplete run {policy} {len(entered)} {len(arrivals)} {len(planned)} {sample}")
    times = [arrivals[k] - planned[k][0] for k in planned]
    wait = [entered[k] - planned[k][0] for k in planned]
    per_dir = [statistics.mean(arrivals[k] - r for k, (r, d) in planned.items() if d == direction)
               for direction in DIRECTIONS]
    result = dict(requested=len(planned), arrived=len(arrivals), total_s=sum(times),
                  mean_s=round(statistics.mean(times), 3),
                  entry_wait_s=round(statistics.mean(wait), 3),
                  p95_s=sorted(times)[(95 * len(times) + 99) // 100 - 1],
                  in_s=round(per_dir[0], 3), out_s=round(per_dir[1], 3),
                  peak_pending=worst_queue, changes=len(changes), trace="|".join(changes))
    if controller is not None:
        for direction in DIRECTIONS:
            values = sorted(arrivals[k] - r for k, (r, d) in planned.items() if d == direction)
            result[direction + "_p95_s"] = values[(95 * len(values) + 99) // 100 - 1]
    return result, entered, arrivals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New CSV path, not overwritten")
    parser.add_argument("--pairs", type=int, default=20, help="Seeds, starting at 11")
    args = parser.parse_args()
    if args.output.exists() or args.pairs < 1:
        parser.error("Choose a new output file and a positive seed count")
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        network = Path(tmp) / "road.net.xml"
        route_file = Path(tmp) / "traffic.rou.xml"
        subprocess.run(["netconvert", "-n", str(HERE / "road.nod.xml"),
                        "-e", str(HERE / "road.edg.xml"), "--no-turnarounds",
                        "-o", str(network)], check=True)
        for scene in SCENES:
            for seed in range(11, 11 + args.pairs):
                trips = demand(scene, seed)
                xml = routes(trips).encode()
                route_file.write_bytes(xml)
                for policy in POLICIES:
                    row = dict(scene=scene, seed=seed, policy=policy,
                               demand_sha256=hashlib.sha256(xml).hexdigest())
                    row.update(run(network, route_file, trips, seed, policy))
                    rows.append(row)
                    print(scene, seed, policy, row["mean_s"], row["trace"], flush=True)
    with args.output.open("x", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
