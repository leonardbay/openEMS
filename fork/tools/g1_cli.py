"""G1 on M2: what one checkpoint costs against model size, the command line on the GPU engine.

    python g1_cli.py <work> <steps> <stop> <Mcells,...> <checkpoint dir,...>

Per size: an unbroken run, then per checkpoint folder a run stopped at <stop> (its state written there with --checkpoint)
and its resume to the end (the state evicted from the page cache first, so the load reads the disk). Save: from the
state's .tmp appearing to its rename, and to the exit; load: from "Running FDTD engine" to "resumed at timestep";
peak GPU memory: nvidia-smi's memory.used every 100 ms, less the second before the run. One JSON line per run in
<work>/g1.jsonl; every resumed run is compared with the unbroken one."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import timing_test


class GpuSampler:
    def __init__(self):
        self.samples = []
        self.p = subprocess.Popen(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits", "-lms", "100"],
                                  stdout=subprocess.PIPE, text=True)
        threading.Thread(target=self.read, daemon=True).start()

    def read(self):
        for line in self.p.stdout:
            try:
                self.samples.append((time.monotonic(), int(line.strip())))
            except ValueError:
                pass

    def peak(self, start, end):
        before = [m for t, m in self.samples if start - 1.0 <= t < start] or [m for t, m in self.samples if t < start][-1:]
        during = [m for t, m in self.samples if start <= t <= end]
        return (max(during) - min(before)) if before and during else None


def run(sim, folder, opts, gpu, state=None):
    folder.mkdir(parents=True, exist_ok=True)
    marks = {}
    stop_watch = threading.Event()

    def watch():
        if not state:
            return
        tmp = Path(str(state) + ".tmp")
        while not stop_watch.is_set():
            now = time.monotonic()
            if "tmp" not in marks and tmp.exists():
                marks["tmp"] = now
            if "tmp" in marks and "renamed" not in marks and not tmp.exists() and state.exists():
                marks["renamed"] = now
            time.sleep(0.005)

    time.sleep(1.2)
    t0 = time.monotonic()
    threading.Thread(target=watch, daemon=True).start()
    p = subprocess.Popen(["openEMS", str(sim), "--engine=gpu", *opts], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    rec = {}
    for line in p.stdout:
        now = time.monotonic()
        if m := re.search(r"Setup time: ([\d.]+)", line):
            rec["setup_s"] = float(m.group(1))
        if "Running FDTD engine" in line:
            marks["running"] = now
        if "resumed at timestep" in line:
            marks["resumed"] = now
        if m := re.search(r"Time for (\d+) iterations .*: ([\d.]+) sec", line):
            rec["steps"], rec["stepping_s"] = int(m.group(1)), float(m.group(2))
        if m := re.search(r"stopped at timestep (\d+)", line):
            rec["stopped_at"] = int(m.group(1))
    p.wait()
    t1 = time.monotonic()
    stop_watch.set()
    rec.update(exit=p.returncode, wall_s=round(t1 - t0, 2), gpu_peak_mib=gpu.peak(t0, t1))
    if "tmp" in marks:
        rec["save_write_s"] = round(marks.get("renamed", t1) - marks["tmp"], 2)
        rec["save_to_exit_s"] = round(t1 - marks["tmp"], 2)
    if "resumed" in marks and "running" in marks:
        rec["load_s"] = round(marks["resumed"] - marks["running"], 2)
    if state and state.exists():
        rec["state_mb"] = round(state.stat().st_size / 1e6, 1)
    return rec


def evict(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def main():
    work, steps, stop = Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    sizes = [float(x) for x in sys.argv[4].split(",")]
    places = [Path(x) for x in sys.argv[5].split(",")]
    gpu = GpuSampler()
    log = work / "g1.jsonl"

    def note(**rec):
        with open(log, "a") as f:
            f.write(json.dumps(rec) + "\n")
        print(json.dumps(rec), flush=True)

    for mcells in sizes:
        d = work / f"m{mcells:g}"
        shutil.rmtree(d, ignore_errors=True)
        timing_test.write_xml(d, "open", mcells, steps)
        sim = d / "sim.xml"
        note(size=mcells, run="unbroken", **run(sim, d / "full", ["--exact-endcriteria"], gpu))
        for place in places:
            state = place / f"m{mcells:g}.oems"
            sliced = d / f"sliced_{place.name}"
            note(size=mcells, place=str(place), run="stopped", **run(sim, sliced, ["--exact-endcriteria", f"--stop-at={stop}", f"--checkpoint={state}"], gpu, state))
            evict(state)
            note(size=mcells, place=str(place), run="resumed (cold)", **run(sim, sliced, ["--exact-endcriteria", f"--resume={state}", f"--checkpoint={state}"], gpu))
            same = timing_test.compare(d / "full", sliced)
            note(size=mcells, place=str(place), run="compare", equal=same)
            state.unlink(missing_ok=True)
            shutil.rmtree(sliced, ignore_errors=True)
        shutil.rmtree(d / "full", ignore_errors=True)


if __name__ == "__main__":
    main()
