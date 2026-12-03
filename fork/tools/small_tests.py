"""B6, D3, D8, D9 on resume_test.py's board (B2 runs through resume_test.py itself). python small_tests.py <work dir>
Each test prints PASS or FAIL with what it saw; exit 1 if any failed."""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import resume_test as t

work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
xml = work / "sim.xml"
t.build(4000).Write2XML(str(xml))
results = []


def cli(folder, *opts, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run(["openEMS", str(xml), *opts], cwd=folder, capture_output=True, text=True, env=e)
    return r.returncode, r.stdout + r.stderr


def snapshot(folder):
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), os.stat(p).st_mtime_ns) for p in folder.iterdir() if p.is_file()}


def check(name, ok, seen):
    results.append(ok)
    print(f"{name}: {'PASS' if ok else 'FAIL'} ({seen})", flush=True)


def unbroken(engine, *opts, env=None):
    d = work / f"full-{engine}-{len(list(work.iterdir()))}"
    d.mkdir()
    code, _ = cli(d, f"--engine={engine}", *opts, env=env)
    assert code == 0
    return d


def why(out):
    return next((l.strip()[:150] for l in out.splitlines() if "can't resume" in l or "Error" in l), out.strip()[-150:])


# B6: the thread count changed between slices (sse and cpu engines): the same results
for engine in ("sse", "cpu"):
    full = unbroken(engine)
    d = work / f"b6-threads-{engine}"
    d.mkdir()
    c1, _ = cli(d, f"--engine={engine}", "--numThreads=1", "--stop-at=1500")
    c2, _ = cli(d, f"--engine={engine}", "--numThreads=8", "--resume=checkpoint.oems", "--stop-at=3000")
    c3, _ = cli(d, f"--engine={engine}", "--numThreads=3", "--resume=checkpoint.oems")
    same = t.compare(full, d)
    check(f"B6 {engine}, threads 1 / 8 / 3 per slice", (c1, c2, c3) == (75, 75, 0) and same, f"exits {c1, c2, c3}, equal {same}")

# B6: the CPU engine's layout or kernels changed between slices: refused (the header), the folder untouched
for var, a, b in (("OPENEMS_CPU_FAST_AXIS", "z", "x"), ("OPENEMS_CPU_ISA", "avx2", "generic")):
    d = work / f"b6-{var}"
    d.mkdir()
    c1, _ = cli(d, "--engine=cpu", "--stop-at=1500", env={var: a})
    before = snapshot(d)
    c2, out = cli(d, "--engine=cpu", "--resume=checkpoint.oems", env={var: b})
    check(f"B6 cpu, {var} {a} then {b}", c1 == 75 and c2 not in (0, 75) and snapshot(d) == before, f"exits {c1, c2}: {why(out)}")

# D3: damaged state files: refused, the folder untouched
base = work / "d3-base"
base.mkdir()
assert cli(base, "--stop-at=1500")[0] == 75
good = (base / "checkpoint.oems").read_bytes()
other = work / "d3-other"
other.mkdir()
subprocess.run(["sed", "-i", "s/Epsilon=\"4.400000e+00/Epsilon=\"4.300000e+00/", str(xml)], check=True)
assert cli(other, "--stop-at=1500")[0] == 75
subprocess.run(["sed", "-i", "s/Epsilon=\"4.300000e+00/Epsilon=\"4.400000e+00/", str(xml)], check=True)
damage = {
    "cut short": good[: len(good) // 2],
    "a byte flipped": good[:2000000] + bytes([good[2000000] ^ 0xFF]) + good[2000001:],
    "bytes appended": good + b"extra",
    "another simulation's state": (other / "checkpoint.oems").read_bytes(),
    "not a state file": b"hello" * 100,
}
for case, data in damage.items():
    d = work / f"d3-{case.replace(' ', '-').replace(chr(39), '')}"
    shutil.copytree(base, d)
    (d / "checkpoint.oems").write_bytes(data)
    before = snapshot(d)
    code, out = cli(d, "--resume=checkpoint.oems")
    check(f"D3 {case}", code not in (0, 75) and snapshot(d) == before, f"exit {code}: {why(out)}")

# D8: an ABORT file during a sliced run: an abort as upstream (results written, exit 0), no state saved
d = work / "d8"
shutil.copytree(base, d)
state_before = (d / "checkpoint.oems").read_bytes()
(d / "ABORT").write_text("")
code, out = cli(d, "--resume=checkpoint.oems", "--stop-at=3000")
aborted = "aborted" in out
check("D8 ABORT file in a resumed slice", code == 0 and aborted and (d / "checkpoint.oems").read_bytes() == state_before,
      f"exit {code}, aborted {aborted}, state unchanged {(d / 'checkpoint.oems').read_bytes() == state_before}")

# D9: Python
from openEMS import openEMS  # noqa: E402
f = t.build(4000)
try:
    f.Run(str(work / "d9a"), cleanup=True, resume="checkpoint.oems")
    check("D9 cleanup with resume refused", False, "no error")
except ValueError as e:
    check("D9 cleanup with resume refused", True, f"ValueError: {str(e)[:80]}")
f = t.build(4000)
r = f.Run(str(work / "d9b"), setup_only=True)
check("D9 setup_only: Run() as upstream, Stopped() false", r == 0 and not f.Stopped(), f"Run() {r}, Stopped() {f.Stopped()}")
shutil.copytree(work / "d3-another-simulations-state", work / "d9c")
f = t.build(4000)
try:
    f.Run(str(work / "d9c"), resume="checkpoint.oems")
    check("D9 a refused resume raises", False, "no exception")
except Exception as e:
    check("D9 a refused resume raises", "can't resume" in str(e), f"{type(e).__name__}: {str(e)[:100]}")

print(f"{sum(results)} of {len(results)} passed")
sys.exit(0 if all(results) else 1)
