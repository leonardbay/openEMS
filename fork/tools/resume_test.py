"""Save and resume against an unbroken run, per engine: a small board with an 8-cell PML and two impedance matching walls beside it, conducting sheets, FR-4 with
loss, a copper body (surface impedance), a lumped port, a lumped L, a lumped C and a series R-L-C (RLC state), an NF2FF box
and a current dump (FD sums). A fixed number of
timesteps (no end criteria), so both runs stop at the same step. Pass: the probes' time-domain files (their header's
date line aside) and every FD dump dataset equal, bit for bit.

    python resume_test.py <work dir> <engine> [N] [stops...]    (one process per slice, like jobs)"""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

N = 4000


def build(nrts):
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    fdtd = openEMS(NrTS=nrts, EndCriteria=0)
    fdtd.SetGaussExcite(1.5e9, 1.2e9)
    fdtd.SetBoundaryCond(["IMP", "PML_8", "PML_8", "PML_8", "PML_8", "IMP"])
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    g = csx.GetGrid()
    g.SetDeltaUnit(1e-3)
    g.SetLines("x", np.linspace(-40, 40, 41))
    g.SetLines("y", np.linspace(-40, 40, 41))
    g.SetLines("z", np.r_[np.linspace(-30, -2, 15), -1.0, 0.0, np.linspace(2, 30, 15)])
    fr4 = csx.AddMaterial("FR4", epsilon=4.4, kappa=0.005)
    fr4.AddBox([-20, -20, -1], [20, 20, 0], priority=1)
    cu = csx.AddConductingSheet("copper", conductivity=5.8e7, thickness=35e-6)
    cu.AddBox([-10, -10, 0], [10, 10, 0], priority=10)
    cu.AddBox([-20, -20, -1], [20, 20, -1], priority=10)
    c = csx.AddLumpedElement("C1", ny="z", caps=True, C=1e-12, R=0.5, LEtype=1)
    c.AddBox([6, 6, -1], [6, 6, 0], priority=50)
    l = csx.AddLumpedElement("L1", ny="z", caps=True, L=10e-9, LEtype=0)
    l.AddBox([-6, 6, -1], [-6, 6, 0], priority=50)
    s = csx.AddLumpedElement("RLC1", ny="z", caps=True, R=0.5, L=0.4e-9, C=1e-9, LEtype=1)
    s.AddBox([0, 6, -1], [0, 6, 0], priority=50)
    body = csx.AddConductingSheet("body", conductivity=5.8e7, thickness=2e-3)
    body.AddBox([-4, -2, 0], [4, 2, 4], priority=10)
    fdtd.AddLumpedPort(1, 50, [0, -6, -1], [0, -6, 0], "z", 1.0, priority=60)
    fdtd.CreateNF2FFBox(frequency=[1.5e9])
    csx.AddDump("J_top", dump_type=13, dump_mode=0, file_type=1, frequency=[1.5e9]).AddBox([-20, -20, 0], [20, 20, 0])
    return fdtd


def slice_main(path, engine, nrts, stop, resume):
    Path(path).parent.mkdir(parents=True, exist_ok=True)   # Run() makes only the last level
    kw = {"engine": engine}
    if stop:
        kw["stop_at"] = stop
    if resume:
        kw["resume"] = "checkpoint.oems"
    fdtd = build(nrts)
    fdtd.Run(path, cleanup=False, **kw)
    done = not fdtd.Stopped()
    print(f"SLICE engine={engine} stop={stop} resume={resume} done={done}", flush=True)
    sys.exit(0 if done else 3)


def td_lines(f):
    return [ln for ln in Path(f).read_text().splitlines() if not ln.startswith("% time-domain")]


def compare(a, b):
    import h5py
    same = True
    texts = sorted(p.name for p in a.iterdir() if p.suffix not in (".h5", ".oems", ".tmp", ".vtk"))
    if sorted(p.name for p in b.iterdir() if p.suffix not in (".h5", ".oems", ".tmp", ".vtk")) != texts:
        print("  the text files differ in name")
        same = False
    for name in texts:
        x, y = td_lines(a / name), td_lines(b / name)
        eq = x == y
        same &= eq
        print(f"  {name}: {len(x)} and {len(y)} lines, {'equal' if eq else 'DIFFERENT'}")
        if not eq:
            for i, (p, q) in enumerate(zip(x, y)):
                if p != q:
                    print(f"    first difference at line {i}: {p!r} / {q!r}")
                    break
    for h5 in sorted(a.glob("*.h5")):
        with h5py.File(h5) as fa, h5py.File(b / h5.name) as fb:
            names = []
            fa.visit(lambda n: names.append(n) if isinstance(fa[n], h5py.Dataset) else None)
            diff = [n for n in names if n not in fb or not np.array_equal(fa[n][()], fb[n][()])]
            maxabs = max((float(np.max(np.abs(np.asarray(fa[n][()]) - np.asarray(fb[n][()])))) for n in diff if n in fb), default=0)
            same &= not diff
            print(f"  {h5.name}: {len(names)} datasets, {'equal' if not diff else f'{len(diff)} DIFFERENT (max abs diff {maxabs:g}): {diff[:4]}'}")
    return same


def main():
    if sys.argv[1] == "slice":
        _, _, path, engine, nrts, stop, resume = sys.argv
        slice_main(path, engine, int(nrts), int(stop), resume == "1")
    work, engine = Path(sys.argv[1]), sys.argv[2]
    nrts = int(sys.argv[3]) if len(sys.argv) > 3 else N
    stops = [int(s) for s in sys.argv[4:]] or [1500, 3000]
    full, sliced = work / f"full_{engine}", work / f"sliced_{engine}"
    run = lambda path, stop, resume: subprocess.run([sys.executable, __file__, "slice", str(path), engine, str(nrts), str(stop), "1" if resume else "0"],
                                                     capture_output=True, text=True)
    r = run(full, 0, False)
    print(f"{engine}: unbroken exit {r.returncode}; " + " | ".join(l for l in r.stdout.splitlines() if l.startswith(("SLICE", "Time for", "RunFDTD"))))
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit(1)
    codes = []
    for k, stop in enumerate(stops + [0]):
        r = run(sliced, stop, k > 0)
        codes.append(r.returncode)
        print(f"{engine}: slice {k + 1} exit {r.returncode}; " + " | ".join(l for l in r.stdout.splitlines() if l.startswith(("SLICE", "Time for", "RunFDTD"))))
        if r.returncode not in (0, 3):
            print(r.stdout[-3000:], r.stderr[-3000:])
            sys.exit(1)
    ok_codes = codes == [3] * len(stops) + [0]
    same = compare(full, sliced)
    print(f"{engine}: {'PASS' if same and ok_codes else 'FAIL'} (exit codes {codes})")
    sys.exit(0 if same and ok_codes else 1)


if __name__ == "__main__":
    main()
