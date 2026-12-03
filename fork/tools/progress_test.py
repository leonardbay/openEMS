"""B3 and the progress guarantee: --max-seconds far below the setup's time. Every slice must make progress, the run
must finish within a bounded number of slices, and its outputs equal the unbroken run's bit for bit.
python progress_test.py <work dir> <engine> <seconds> <max slices>     (resume_test.py beside it)"""
import re
import subprocess
import sys
from pathlib import Path

import resume_test as t

work, engine, secs, cap = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3], int(sys.argv[4])
work.mkdir(parents=True, exist_ok=True)
xml = work / "sim.xml"
t.build(4000).Write2XML(str(xml))
full, sliced = work / "full", work / "sliced"
full.mkdir(exist_ok=True)
sliced.mkdir(exist_ok=True)
r = subprocess.run(["openEMS", str(xml), f"--engine={engine}"], cwd=full, capture_output=True, text=True)
assert r.returncode == 0, r.stdout[-500:]
steps, k, code, stuck = [], 0, 75, 0
while code == 75 and k < cap:
    opts = [f"--max-seconds={secs}"] + (["--resume=checkpoint.oems"] if k else [])
    r = subprocess.run(["openEMS", str(xml), f"--engine={engine}", *opts], cwd=sliced, capture_output=True, text=True)
    code = r.returncode
    k += 1
    m = re.findall(r"stopped at timestep (\d+)", r.stdout)
    if m:
        steps.append(int(m[-1]))
        if len(steps) > 1 and steps[-1] <= steps[-2]:
            stuck += 1
    warn = [l for l in r.stderr.splitlines() if "the setup took" in l]
print(f"{k} slices, exit of the last {code}; stops at {steps[:4]}…{steps[-3:]}; slices without progress: {stuck}")
if warn:
    print("  warning:", warn[0][:160])
if code != 0:
    print(f"FAIL: the run didn't finish in {cap} slices")
    sys.exit(1)
same = t.compare(full, sliced)
print("PASS" if same and stuck == 0 else "FAIL")
sys.exit(0 if same and stuck == 0 else 1)
