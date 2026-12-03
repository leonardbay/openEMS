"""D6 with a time-domain HDF5 dump: a slice that ran on and died before its save, retried from the state before; the
retry removes the dump's snapshots past that state (and says how many), cuts the probes back, and the results equal the
unbroken run's bit for bit. Model: python/Tests/Resume_Slices.py's (a time-domain NF2FF box).
python td_retry_test.py <work dir> <engine>"""
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("rs", "/src/openEMS/python/Tests/Resume_Slices.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)

work, engine = Path(sys.argv[1]).resolve(), sys.argv[2]
work.mkdir(parents=True, exist_ok=True)
xml = work / "sim.xml"
rs.build().Write2XML(str(xml))
full, sliced = work / "full", work / "sliced"
full.mkdir()
sliced.mkdir()
run = lambda d, *o: subprocess.run(["openEMS", str(xml), f"--engine={engine}", *o], cwd=d, capture_output=True, text=True)
assert run(full).returncode == 0
assert run(sliced, "--stop-at=1001").returncode == 75
shutil.copy2(sliced / "checkpoint.oems", work / "state1001.oems")
assert run(sliced, "--resume=checkpoint.oems", "--stop-at=2003").returncode == 75
shutil.copy2(work / "state1001.oems", sliced / "checkpoint.oems")   # as a slice that died before its save left it
r = run(sliced, "--resume=checkpoint.oems")
said = [l for l in r.stdout.splitlines() if "removed" in l or "cut back" in l]
print(f"retry: exit {r.returncode}")
for l in said:
    print("  " + l)
names = rs.compare(str(full), str(sliced))
removed = any("timestep(s) after 1001 removed" in l for l in said)
print(f"{engine}: {'PASS' if r.returncode == 0 and removed else 'FAIL'} ({len(names)} files equal bit for bit, snapshots removed and said: {removed})")
sys.exit(0 if r.returncode == 0 and removed else 1)
