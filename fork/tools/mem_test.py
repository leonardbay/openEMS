"""G2: peak host memory (RSS) of the GPU engine: an unbroken run, a slice that saves, a slice that resumes and saves,
the last slice that resumes; a box of N^3 cells with a lossy fill everywhere, PML, a lumped port and an NF2FF box.
python mem_test.py <work dir> <N> [engine]     (one process per measurement: getrusage of its one child)"""
import json
import resource
import subprocess
import sys
from pathlib import Path

import numpy as np


def build(n):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    fdtd = openEMS(NrTS=600, EndCriteria=0)
    fdtd.SetGaussExcite(1.5e9, 1.2e9)
    fdtd.SetBoundaryCond(["PML_8"] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    g = csx.GetGrid()
    g.SetDeltaUnit(1e-3)
    lines = np.linspace(-n / 2, n / 2, n + 1)
    for a in "xyz":
        g.SetLines(a, lines)
    csx.AddMaterial("fill", epsilon=2.0, kappa=1e-3).AddBox([-n / 4] * 3, [n / 4] * 3, priority=1)
    fdtd.AddLumpedPort(1, 50, [0, 0, -2], [0, 0, 2], "z", 1.0, priority=60)
    fdtd.CreateNF2FFBox(frequency=[1.5e9])
    return fdtd


if sys.argv[1] == "--measure":   # one openEMS run in a child: its peak RSS, and its peak once the run started (after the setup)
    import threading
    import time
    _, _, folder, *opts = sys.argv
    p = subprocess.Popen(["openEMS", "../sim.xml", *opts], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    started = threading.Event()

    def read():
        for line in p.stdout:
            if "Running FDTD engine" in line:
                started.set()
    threading.Thread(target=read, daemon=True).start()
    run_peak = 0
    while p.poll() is None:
        if started.is_set():
            try:
                rss = next(int(l.split()[1]) for l in open(f"/proc/{p.pid}/status") if l.startswith("VmRSS"))
                run_peak = max(run_peak, rss // 1024)
            except (OSError, StopIteration):
                pass
        time.sleep(0.01)
    print(json.dumps({"code": p.returncode, "rss_mib": resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "run_mib": run_peak}))
    sys.exit(0)

work, n = Path(sys.argv[1]).resolve(), int(sys.argv[2])
engine = sys.argv[3] if len(sys.argv) > 3 else "gpu"
work.mkdir(parents=True, exist_ok=True)
build(n).Write2XML(str(work / "sim.xml"))


def measure(name, *opts):
    d = work / name
    d.mkdir(exist_ok=True)
    out = subprocess.run([sys.executable, __file__, "--measure", str(d), f"--engine={engine}", *opts], capture_output=True, text=True).stdout
    return json.loads(out.strip().splitlines()[-1])


u = measure("full")
s1 = measure("sliced", "--stop-at=200")
s2 = measure("sliced", "--resume=checkpoint.oems", "--stop-at=400")
s3 = measure("sliced", "--resume=checkpoint.oems")
state = (work / "sliced" / "checkpoint.oems").stat().st_size // 2**20
print(f"{n**3/1e6:.1f} M cells, state {state} MiB, {engine}: peak RSS unbroken {u['rss_mib']} MiB; slice 1 (save) {s1['rss_mib']}, "
      f"slice 2 (resume, save) {s2['rss_mib']}, slice 3 (resume) {s3['rss_mib']} MiB; exits {u['code']}, {s1['code']}, {s2['code']}, {s3['code']}")
print(f"  after the setup (stepping, loads, saves): unbroken {u['run_mib']} MiB; slice 1 {s1['run_mib']} (+{s1['run_mib'] - u['run_mib']}), "
      f"slice 2 {s2['run_mib']} (+{s2['run_mib'] - u['run_mib']}), slice 3 {s3['run_mib']} (+{s3['run_mib'] - u['run_mib']})")
