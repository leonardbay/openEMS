"""The final review's small fixes: --stop-at at the resumed step, Stopped() after a failed setup, None options, the
header's lines. python misc_test.py <work dir>   (resume_test.py beside it)"""
import subprocess
import sys
from pathlib import Path

import resume_test as t

work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
ok = []


def check(name, good, seen):
    ok.append(good)
    print(f"{name}: {'PASS' if good else 'FAIL'} ({seen})", flush=True)


xml = work / "sim.xml"
t.build(4000).Write2XML(str(xml))
d = work / "s"
d.mkdir()
run = lambda *o: subprocess.run(["openEMS", str(xml), *o], cwd=d, capture_output=True, text=True)
r1 = run("--stop-at=1500")
r2 = run("--resume=checkpoint.oems", "--stop-at=1500")
check("--stop-at at the resumed timestep", r1.returncode == 75 and r2.returncode not in (0, 75) and "nothing to run" in r2.stdout + r2.stderr,
      f"exits {r1.returncode}, {r2.returncode}")
head = (d / "checkpoint.oems").read_bytes()[:4000].decode("latin-1")
check("the header's end criteria and engine lines", "end criteria" in head and "legacy HDF5" in head,
      [l for l in head.splitlines() if l.startswith(("engine", "end criteria"))])

f = t.build(4000)
f.Run(str(work / "a"), stop_at=1000)
first = f.Stopped()
from CSXCAD import ContinuousStructure  # noqa: E402
f.SetCSX(ContinuousStructure())   # an empty structure: the setup fails (no excitation)
r = f.Run(str(work / "b"))
check("Stopped() after a failed setup", first and r not in (None, 0) and not f.Stopped(), f"first {first}, Run() {r}, Stopped() {f.Stopped()}")

f = t.build(4000)
f.Run(str(work / "c"), resume=None, max_seconds=None, stop_at=None)
check("None options are not given", not f.Stopped() and (work / "c" / "port_ut_1").is_file(), f"Stopped() {f.Stopped()}")
print(f"{sum(ok)} of {len(ok)} passed")
sys.exit(0 if all(ok) else 1)
