"""M2's extra tests, in the container, cwd fork/tools:

    python extra_test.py variants <work>                      unbroken GPU runs repeated and per variant; slices with a variant each
    python extra_test.py moved <work> <engine>                slice 1 in one folder, the folder moved, slices 2-3 there
    python extra_test.py mismatch <work>                      a GPU state resumed by other engines: refused, files untouched
    python extra_test.py big <work> <Mcells> <steps> [engine] a large model: unbroken against 2 slices, sizes, times, peak RSS
    python extra_test.py bigslice <path> <Mcells> <steps> <stop> <resume> [engine]   one slice of the large model"""
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

import resume_test as t

HERE = Path(__file__).resolve().parent


def slice_(path, engine, stop, resume, env=None, nrts=4000):
    r = subprocess.run([sys.executable, str(HERE / "resume_test.py"), "slice", str(path), engine, str(nrts), str(stop), "1" if resume else "0"],
                       capture_output=True, text=True, env={**os.environ, **(env or {})})
    keep = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("SLICE", "RunFDTD", "openEMS:")) or "resume" in l.lower() or "GPU" in l]
    return r.returncode, keep


def digest(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).iterdir()) if p.is_file()}


def variants(work):
    work.mkdir(parents=True, exist_ok=True)
    cases = {"default_a": {}, "default_b": {}, "fused0_tblock0": {"OPENEMS_GPU_FUSED": "0", "OPENEMS_GPU_TBLOCK": "0"},
             "fused1": {"OPENEMS_GPU_FUSED": "1"}, "fused0": {"OPENEMS_GPU_FUSED": "0"}, "dumps1": {"OPENEMS_GPU_DUMPS": "1"},
             "dumps2": {"OPENEMS_GPU_DUMPS": "2"}}
    ok = True
    for name, env in cases.items():
        p = work / f"full_{name}"
        shutil.rmtree(p, ignore_errors=True)
        code, lines = slice_(p, "gpu", 0, False, env)
        print(f"{name}: exit {code} {[l for l in lines if 'GPU' in l][:2]}")
        ok &= code == 0
    ref = work / "full_default_a"
    for name in cases:
        if name != "default_a":
            same = t.compare(ref, work / f"full_{name}")
            print(f"unbroken {name} vs default_a: {'equal' if same else 'DIFFERENT'}")
            ok &= same
    mixed = work / "sliced_mixed"
    shutil.rmtree(mixed, ignore_errors=True)
    plan = [(1500, False, {"OPENEMS_GPU_FUSED": "0", "OPENEMS_GPU_TBLOCK": "0"}), (3000, True, {"OPENEMS_GPU_FUSED": "1", "OPENEMS_GPU_DUMPS": "2"}),
            (0, True, {"OPENEMS_GPU_DUMPS": "1"})]
    codes = []
    for stop, res, env in plan:
        code, lines = slice_(mixed, "gpu", stop, res, env)
        codes.append(code)
        print(f"mixed slice {env}: exit {code}")
    same = t.compare(ref, mixed)
    ok &= same and codes == [3, 3, 0]
    print(f"VARIANTS: {'PASS' if ok else 'FAIL'} (mixed slices equal: {same}, exits {codes})")
    return ok


def moved(work, engine):
    work.mkdir(parents=True, exist_ok=True)
    full, a, b = work / f"full_{engine}", work / f"a_{engine}", work / "elsewhere" / f"b_{engine}"
    for p in (full, a, b):
        shutil.rmtree(p, ignore_errors=True)
    slice_(full, engine, 0, False)
    c1, _ = slice_(a, engine, 1500, False)
    b.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(a), str(b))
    c2, l2 = slice_(b, engine, 3000, True)
    c3, l3 = slice_(b, engine, 0, True)
    same = t.compare(full, b)
    ok = same and [c1, c2, c3] == [3, 3, 0]
    print(f"MOVED {engine}: {'PASS' if ok else 'FAIL'} (exits {[c1, c2, c3]}, equal {same}) {l2[:1] + l3[:1]}")
    return ok


def mismatch(work):
    work.mkdir(parents=True, exist_ok=True)
    src = work / "gpu_state"
    shutil.rmtree(src, ignore_errors=True)
    code, _ = slice_(src, "gpu", 1500, False)
    assert code == 3
    ok = True
    for engine in ("sse", "basic", "cpu", "gpu-reference"):
        p = work / f"into_{engine}"
        shutil.rmtree(p, ignore_errors=True)
        shutil.copytree(src, p)
        time.sleep(1.1)
        before = digest(p), {f.name: f.stat().st_mtime_ns for f in p.iterdir()}
        code, lines = slice_(p, engine, 0, True)
        after = digest(p), {f.name: f.stat().st_mtime_ns for f in p.iterdir()}
        untouched = before == after
        refused = code not in (0, 3)
        why = [l for l in lines if "resume" in l.lower()][:2]
        print(f"MISMATCH gpu state -> {engine}: {'PASS' if refused and untouched else 'FAIL'} (exit {code}, files untouched {untouched}) {why}")
        if not untouched:
            print("   changed:", [k for k in set(before[0]) | set(after[0]) if before[0].get(k) != after[0].get(k)], "mtimes kept:", before[1] == after[1])
        ok &= refused and untouched
    return ok


def damaged(work, engine="gpu"):
    work.mkdir(parents=True, exist_ok=True)
    src = work / f"state_{engine}"
    shutil.rmtree(src, ignore_errors=True)
    code, _ = slice_(src, engine, 1500, False)
    assert code == 3
    other = work / f"other_{engine}"
    shutil.rmtree(other, ignore_errors=True)
    slice_(other, engine, 1500, False, nrts=4500)
    good = (src / "checkpoint.oems").read_bytes()
    cases = {"cut short": good[:-1000], "a flipped byte": good[:len(good) // 2] + bytes([good[len(good) // 2] ^ 0x40]) + good[len(good) // 2 + 1:],
             "bytes appended": good + b"\0" * 64, "another run's state": (other / "checkpoint.oems").read_bytes()}
    ok = True
    for name, data in cases.items():
        p = work / f"case_{engine}_{name.replace(' ', '_').replace(chr(39), '')}"
        shutil.rmtree(p, ignore_errors=True)
        shutil.copytree(src, p)
        (p / "checkpoint.oems").write_bytes(data)
        time.sleep(1.1)
        before = digest(p), {f.name: f.stat().st_mtime_ns for f in p.iterdir()}
        code, lines = slice_(p, engine, 0, True)
        after = digest(p), {f.name: f.stat().st_mtime_ns for f in p.iterdir()}
        why = [l for l in lines if "can't resume" in l or "Error" in l][:1]
        good_case = code not in (0, 3) and before == after
        print(f"DAMAGED {engine}, {name}: {'PASS' if good_case else 'FAIL'} (exit {code}, untouched {before[0] == after[0]}, mtimes kept {before[1] == after[1]}) {why}")
        ok &= good_case
    return ok


def big_build(mcells, nrts):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    n = int(round((mcells * 1e6) ** (1 / 3)))
    fdtd = openEMS(NrTS=nrts, EndCriteria=0)
    fdtd.SetGaussExcite(1.5e9, 1.2e9)
    fdtd.SetBoundaryCond(["PML_8"] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    g = csx.GetGrid()
    g.SetDeltaUnit(1e-3)
    for ax in "xyz":
        g.SetLines(ax, np.linspace(-n / 2, n / 2, n + 1))
    on = lambda v: -n / 2 + round(v + n / 2)   # on a mesh line: with n odd the lines are at half millimetres
    fr4 = csx.AddMaterial("FR4", epsilon=4.4, kappa=0.005)
    fr4.AddBox([on(-n / 4), on(-n / 4), on(-2)], [on(n / 4), on(n / 4), on(0)], priority=1)
    cu = csx.AddConductingSheet("copper", conductivity=5.8e7, thickness=35e-6)
    cu.AddBox([on(-n / 8), on(-n / 8), on(0)], [on(n / 8), on(n / 8), on(0)], priority=10)
    fdtd.AddLumpedPort(1, 50, [on(0), on(-3), on(-2)], [on(0), on(-3), on(0)], "z", 1.0, priority=60)
    csx.AddProbe("ut_far", 0).AddBox([on(n / 4), on(n / 4), on(5)], [on(n / 4), on(n / 4), on(6)])
    csx.AddDump("E_mid", dump_type=0, dump_mode=0, file_type=1, frequency=[1.5e9]).AddBox([-n / 2, -n / 2, on(0)], [n / 2, n / 2, on(0)])
    return fdtd, n


def bigslice(path, mcells, nrts, stop, resume, engine="gpu"):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fdtd, n = big_build(mcells, nrts)
    kw = {"engine": engine}
    if stop:
        kw["stop_at"] = stop
    if resume:
        kw["resume"] = "checkpoint.oems"
    t0 = time.time()
    fdtd.Run(path, cleanup=False, **kw)
    wall = time.time() - t0
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print("BIGSLICE " + json.dumps({"cells": n ** 3, "stop": stop, "resume": resume, "done": not fdtd.Stopped(), "wall_s": round(wall, 1), "peak_rss_mib": round(rss)}), flush=True)
    sys.exit(0 if not fdtd.Stopped() else 3)


def big(work, mcells, nrts, engine="gpu"):
    work.mkdir(parents=True, exist_ok=True)
    full, sliced = work / f"big{mcells}_full", work / f"big{mcells}_sliced"
    for p in (full, sliced):
        shutil.rmtree(p, ignore_errors=True)
    run = lambda path, stop, res: subprocess.run([sys.executable, __file__, "bigslice", str(path), str(mcells), str(nrts), str(stop), "1" if res else "0", engine],
                                                  capture_output=True, text=True)
    out = []
    for path, stop, res in ((full, 0, False), (sliced, nrts // 3, False), (sliced, 2 * nrts // 3, True), (sliced, 0, True)):
        r = run(path, stop, res)
        info = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("BIGSLICE", "RunFDTD", "Time for")) or "saved" in l or "resumed" in l]
        out.append(r.returncode)
        print(f"big {mcells}M exit {r.returncode}:", *info, sep="\n  ")
        if r.returncode not in (0, 3):
            print(r.stdout[-2000:], r.stderr[-2000:])
            return False
        if path == sliced and (sliced / "checkpoint.oems").exists():
            print(f"  state file: {(sliced / 'checkpoint.oems').stat().st_size / 2**20:.1f} MiB")
    same = t.compare(full, sliced)
    ok = same and out == [0, 3, 3, 0]
    print(f"BIG {mcells}M: {'PASS' if ok else 'FAIL'} (exits {out}, equal {same})")
    return ok


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "bigslice":
        bigslice(args[0], float(args[1]), int(args[2]), int(args[3]), args[4] == "1", *(args[5:6]))
    ok = {"variants": lambda: variants(Path(args[0])), "moved": lambda: moved(Path(args[0]), args[1]),
          "mismatch": lambda: mismatch(Path(args[0])), "damaged": lambda: damaged(Path(args[0]), *(args[1:2])),
          "big": lambda: big(Path(args[0]), float(args[1]) if "." in args[1] else int(args[1]), int(args[2]), *(args[3:4]))}[cmd]()
    sys.exit(0 if ok else 1)
