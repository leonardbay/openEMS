"""Negative controls on one engine: unbroken once, then for each given text a run stopped at 1500 of 4000 steps, the
state's parts whose name has that text zeroed (ckpt.py), resumed to the end, compared with the unbroken run. Each must
differ, or the test could not see that part.   python neg_test.py <work> <engine> <text> [<text> ...]"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/w")
import resume_test as rt  # noqa: E402

work, engine, texts = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
nrts = 4000


def run(path, stop, resume):
    return subprocess.run([sys.executable, "/w/resume_test.py", "slice", str(path), engine, str(nrts), str(stop), "1" if resume else "0"],
                          capture_output=True, text=True)


full = work / "full"
r = run(full, 0, False)
assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
print("backend lines:", [ln for ln in r.stdout.splitlines() if "SYCL" in ln or "backend" in ln.lower()][:6], flush=True)
bad = 0
for k, text in enumerate(texts):
    d = work / f"neg{k}"
    r = run(d, 1500, False)
    assert r.returncode == 3, r.stdout[-2000:] + r.stderr[-2000:]
    if k == 0:
        print(subprocess.run([sys.executable, "/w/ckpt.py", str(d / "checkpoint.oems")], capture_output=True, text=True).stdout, flush=True)
    z = subprocess.run([sys.executable, "/w/ckpt.py", str(d / "checkpoint.oems"), "zero", text], capture_output=True, text=True)
    print(f"zero '{text}': {z.stdout.strip()} {z.stderr.strip()[-300:]}", flush=True)
    r = run(d, 0, True)
    if r.returncode != 0:
        print(f"NEG {text}: resume exit {r.returncode} (refused or failed): DIFFERENT (good)")
        continue
    same = rt.compare(full, d)
    bad += same
    print(f"NEG {text}: {'EQUAL (BAD: the test cannot see this part)' if same else 'DIFFERENT (good)'}", flush=True)
sys.exit(1 if bad else 0)
