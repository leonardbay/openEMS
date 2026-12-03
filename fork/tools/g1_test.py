"""G1: what one stop and resume cost against model size. timing_test.py's closed box with a lossy fill, <steps>
steps: unbroken, then stopped at half and resumed. Measured from the processes' output and the state file:
the save (the .tmp file's first sight to the state file's), the resume (from "Running FDTD engine" to "resumed at",
the state read and checked), the setup, the state's size, and the whole overhead (both slices' wall time minus the
unbroken run's). The results are compared bit for bit. One JSON line per run in <work>/g1.jsonl.
    python g1_test.py <work> <engine> <M cells> <steps>       (timing_test.py beside this file)"""
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import timing_test as at

work, engine, mc, n = Path(sys.argv[1]).resolve(), sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
d = work / f"{engine}-{mc:g}M"
shutil.rmtree(d, ignore_errors=True)
at.write_xml(d, "box", mc, n, 0.001, 1e-12)


def run(folder, *opts):
    folder.mkdir(parents=True, exist_ok=True)
    seen, done = {}, threading.Event()

    def watch():   # the save: the .tmp file appears, then the state file (renamed into place)
        tmp, final = folder / "checkpoint.oems.tmp", folder / "checkpoint.oems"
        had = final.exists() and final.stat().st_mtime_ns
        while not done.is_set():
            now = time.monotonic()
            if "tmp" not in seen and tmp.exists():
                seen["tmp"] = now
            if "tmp" in seen and "final" not in seen and final.exists() and final.stat().st_mtime_ns != had:
                seen["final"] = now
            time.sleep(0.01)

    w = threading.Thread(target=watch)
    w.start()
    t0 = time.monotonic()
    p = subprocess.Popen(["openEMS", str(d / "sim.xml"), f"--engine={engine}", *opts], cwd=folder,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    marks, tail = {}, []
    for line in p.stdout:
        now = time.monotonic() - t0
        tail = (tail + [line.rstrip()])[-12:]
        for key, text in (("running", "Running FDTD engine"), ("resumed", "RunFDTD: resumed at"),
                          ("stopped", "RunFDTD: stopped at")):
            if text in line:
                marks[key] = now
        if line.startswith("Setup time:"):
            marks["setup_s"] = float(line.split()[2])
    code = p.wait()
    wall = time.monotonic() - t0
    done.set()
    w.join()
    rec = {"exit": code, "wall_s": round(wall, 2), "setup_s": marks.get("setup_s")}
    if "resumed" in marks and "running" in marks:
        rec["resume_s"] = round(marks["resumed"] - marks["running"], 2)
    if "tmp" in seen and "final" in seen:
        rec["save_s"] = round(seen["final"] - seen["tmp"], 2)
    if code not in (0, 75):
        rec["tail"] = tail
    return rec


u = run(d / "unbroken")
s1 = run(d / "sliced", f"--stop-at={n // 2}")
size = (d / "sliced" / "checkpoint.oems").stat().st_size if s1["exit"] == 75 else None
s2 = run(d / "sliced", "--resume=checkpoint.oems") if s1["exit"] == 75 else {"exit": None}
equal = s2["exit"] == 0 and at.compare(d / "unbroken", d / "sliced")
rec = {"engine": engine, "mcells": mc, "steps": n, "state_mb": size and round(size / 1e6, 1), "unbroken": u,
       "slice1": s1, "slice2": s2, "equal": equal,
       "overhead_s": round(s1["wall_s"] + s2["wall_s"] - u["wall_s"], 2) if s2.get("wall_s") else None}
with open(work / "g1.jsonl", "a") as f:
    f.write(json.dumps(rec) + "\n")
print("G1", json.dumps(rec), flush=True)
shutil.rmtree(d, ignore_errors=True)
