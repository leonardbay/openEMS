"""B3, B4 and G3 on M2: the command line, unbroken and in --max-seconds slices.

    python timing_test.py xml <dir> open <Mcells> <steps>                   extra_test.py's model, a fixed number of steps
    python timing_test.py xml <dir> box <Mcells> <steps> <kappa> <endcrit>   a closed PEC box with a lossy fill: a slow decay
    python timing_test.py full <dir> <name> [openEMS options...]             the unbroken run, in <dir>/<name>
    python timing_test.py slices <dir> <name> <S> <max> [options...]         slices of S s in <dir>/<name>; after <max> slices the rest in one
    python timing_test.py compare <dir> <a> <b>

Each run's record (one JSON line in <dir>/<name>.jsonl): exit code, wall time to the state's save message and to the
exit (from the process's start), setup time, the timestep reached, the decay printed, peak RSS (os.wait4)."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

DATE_LINE = re.compile(r"^%.*by openEMS.*@")
SKIP = re.compile(r"^(checkpoint\.oems.*|openEMS_.*stats\.txt)$")


def write_xml(d, model, mcells, steps, kappa=None, endcrit=None):
    d.mkdir(parents=True, exist_ok=True)
    if model == "open":
        import extra_test
        fdtd, _ = extra_test.big_build(mcells, steps)
    else:
        from CSXCAD import ContinuousStructure
        from openEMS import openEMS
        n = int(round((mcells * 1e6) ** (1 / 3)))
        fdtd = openEMS(NrTS=steps, EndCriteria=endcrit)
        fdtd.SetGaussExcite(1.5e9, 1.2e9)
        fdtd.SetBoundaryCond(["PEC"] * 6)
        csx = ContinuousStructure()
        fdtd.SetCSX(csx)
        g = csx.GetGrid()
        g.SetDeltaUnit(1e-3)
        for ax in "xyz":
            g.SetLines(ax, np.linspace(-n / 2, n / 2, n + 1))
        csx.AddMaterial("lossy", epsilon=1.0, kappa=kappa).AddBox([-n / 2] * 3, [n / 2] * 3, priority=1)
        on = lambda v: -n / 2 + round(v + n / 2)
        csx.AddExcitation("exc", exc_type=0, exc_val=[0, 0, 1]).AddBox([on(n / 7), on(n / 9), on(-2)], [on(n / 7), on(n / 9), on(2)], priority=5)
        csx.AddProbe("ut_a", 0).AddBox([on(-n / 5), on(n / 6), on(-3)], [on(-n / 5), on(n / 6), on(3)])
        csx.AddProbe("ut_b", 0).AddBox([on(n / 4), on(-n / 3), on(0)], [on(n / 4), on(-n / 3), on(4)])
    fdtd.Write2XML(str(d / "sim.xml"))
    print(f"XML {model} {mcells} M cells, {steps} steps -> {d / 'sim.xml'}")


def run_once(d, folder, opts):
    folder.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()
    p = subprocess.Popen(["openEMS", str(d / "sim.xml"), "--engine=gpu", *opts], cwd=folder, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, bufsize=1)
    rec = {"opts": opts, "saved_s": None, "setup_s": None, "step": None, "decay": None}
    tail = []
    for line in p.stdout:
        now = time.monotonic() - t0
        tail = (tail + [line.rstrip()])[-30:]
        if m := re.search(r"Setup time: ([\d.]+)", line):
            rec["setup_s"] = float(m.group(1))
        if m := re.search(r"stopped at timestep (\d+) \(.*?\) \(([-\d.]+)dB\)", line):
            rec.update(step=int(m.group(1)), decay=float(m.group(2)), saved_s=round(now, 2))
        if m := re.search(r"end-criteria of -[\d.]+dB reached after (\d+) timesteps \(-([\d.]+)dB\)", line):
            rec.update(step=int(m.group(1)), decay=-float(m.group(2)))
        if m := re.search(r"Time for (\d+) iterations", line):
            rec["step"] = rec["step"] or int(m.group(1))
    _, status, ru = os.wait4(p.pid, 0)
    rec.update(exit=os.waitstatus_to_exitcode(status), wall_s=round(time.monotonic() - t0, 2), rss_mib=round(ru.ru_maxrss / 1024))
    if rec["exit"] not in (0, 75):
        rec["tail"] = tail
    return rec


def log(d, name, rec):
    with open(d / f"{name}.jsonl", "a") as f:
        f.write(json.dumps(rec) + "\n")
    print(name, json.dumps({k: v for k, v in rec.items() if k != "tail"}), flush=True)
    for line in rec.get("tail", []):
        print("   ", line)


def full(d, name, opts):
    rec = run_once(d, d / name, opts)
    log(d, name, rec)
    return rec["exit"] == 0


def slices(d, name, seconds, most, opts):
    folder = d / name
    for k in range(most + 1):
        last = k == most
        o = [*opts, *([] if last else [f"--max-seconds={seconds}"]), *(["--resume=checkpoint.oems"] if k else [])]
        rec = run_once(d, folder, o)
        rec.update(slice=k + 1, limit_s=None if last else seconds)
        if rec["saved_s"] is not None and not last:
            rec["over_save_s"] = round(rec["saved_s"] - seconds, 2)
            rec["over_exit_s"] = round(rec["wall_s"] - seconds, 2)
        log(d, name, rec)
        if rec["exit"] == 0:
            return True
        if rec["exit"] != 75:
            return False
    return False


def compare(a, b):
    import h5py
    files = lambda d: {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and not SKIP.match(p.name)}
    fa, fb = files(a), files(b)
    diffs = [f"only in one: {sorted(fa ^ fb)}"] if fa != fb else []
    for n in sorted(fa & fb):
        pa, pb = a / n, b / n
        if n.endswith(".h5"):
            with h5py.File(pa) as x, h5py.File(pb) as y:
                names = []
                x.visit(lambda k: names.append(k) if isinstance(x[k], h5py.Dataset) else None)
                bad = [k for k in names if k not in y or not np.array_equal(x[k][()], y[k][()])]
                if bad:
                    diffs.append(f"{n}: {bad[:4]}")
        else:
            la = [l for l in pa.read_text(errors="replace").splitlines() if not DATE_LINE.match(l)]
            lb = [l for l in pb.read_text(errors="replace").splitlines() if not DATE_LINE.match(l)]
            if la != lb:
                i = next((i for i, (p, q) in enumerate(zip(la, lb)) if p != q), min(len(la), len(lb)))
                diffs.append(f"{n}: {len(la)} and {len(lb)} lines, first difference at line {i}")
    print(f"COMPARE {a.name} {b.name}: {len(fa & fb)} files, {'equal bit for bit' if not diffs else 'DIFFERENT'}")
    for x in diffs:
        print("   ", x)
    return not diffs


if __name__ == "__main__":
    cmd, d, rest = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
    if cmd == "xml":
        model, mcells, steps = rest[0], float(rest[1]), int(rest[2])
        write_xml(d, model, mcells, steps, *(float(x) for x in rest[3:5]))
        ok = True
    elif cmd == "full":
        ok = full(d, rest[0], rest[1:])
    elif cmd == "slices":
        ok = slices(d, rest[0], float(rest[1]), int(rest[2]), rest[3:])
    else:
        ok = compare(d / rest[0], d / rest[1])
    sys.exit(0 if ok else 1)
