"""Runs one of openEMS's sample scripts (python/Tests, Tutorials, Examples) as it is, and checks every simulation it runs
in slices on the side (fork/TESTING.md, B1): the simulation exported to XML, run unbroken by the openEMS command line,
then in three slices (stopped at 1/3 and 2/3 of its steps, each slice a process of its own), both with
--exact-endcriteria, and every output file of the two compared bit for bit. Then the script's own run goes on.

    python slice_harness.py <script.py>     (engine: OPENEMS_ENGINE, else the script's, else sse)

One JSON line per simulation in $SLICE_REPORT (default /tmp/slice_report.jsonl): script, run, engine, steps, result
(pass, FAIL, refused, error), detail, seconds.

SLICE_NEGATIVE=1: also C1's negative controls (see negative()). SLICE_EXPORT=1 (A3): only the XML and the unbroken
run, kept in $SLICE_WORK for another build to run and compare (result "exported"); the script goes on with those
outputs instead of running the simulation again."""
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPORT = os.environ.get("SLICE_REPORT", "/tmp/slice_report.jsonl")
TIMEOUT = int(os.environ.get("SLICE_TIMEOUT", "3600"))
SCRIPT = Path(sys.argv[1]).resolve()
WORK = Path(os.environ.get("SLICE_WORK", "/tmp/slice_work")) / SCRIPT.stem
NOT_COMPARED = ("checkpoint.oems", "openEMS_stats.txt", "openEMS_run_stats.txt")
DATE_LINE = re.compile(r"^%.*by openEMS.*@")
STOPPED = int(os.environ.get("SLICE_STOPPED_EXIT", "75"))   # openEMS::EXIT_STOPPED (3 before the review's fixes)
count = [0]


def report(**rec):
    with open(REPORT, "a") as f:
        f.write(json.dumps({"script": SCRIPT.name, **rec}) + "\n")
    print(f"SLICECHECK {SCRIPT.name} run {rec['run']} {rec['engine']}: {rec['result']} {rec.get('detail', '')}", flush=True)


def cli(xml, cwd, engine, extra, timeout=None):
    cmd = ["openEMS", str(xml), f"--engine={engine}", "--exact-endcriteria", *extra]
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout or TIMEOUT)
    return r.returncode, r.stdout + r.stderr


UNBROKEN_SECONDS = {}   # per run: how long its unbroken run took (a negative control's resume gets a few times that)


def text_lines(data):
    return [ln for ln in data.decode("utf-8", "replace").splitlines() if not DATE_LINE.match(ln)]


def compare(a, b):
    """The differences between the output files of folders a and b (empty: all equal bit for bit)."""
    import numpy as np
    diffs = []
    names = lambda d: {p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file()
                       and p.name not in NOT_COMPARED and not p.name.endswith(".tmp")}
    na, nb = names(a), names(b)
    for n in sorted(na ^ nb):
        diffs.append(f"{n} only in {'the unbroken run' if n in na else 'the slices'}")
    for n in sorted(na & nb):
        pa, pb = a / n, b / n
        if n.endswith(".h5"):
            import h5py
            with h5py.File(pa) as fa, h5py.File(pb) as fb:
                sets = []
                fa.visit(lambda k: sets.append(k) if isinstance(fa[k], h5py.Dataset) else None)
                for k in sets:
                    if k not in fb:
                        diffs.append(f"{n}:{k} missing in the slices")
                        continue
                    x, y = np.asarray(fa[k][()]), np.asarray(fb[k][()])
                    same = x.shape == y.shape and (np.array_equal(x, y, equal_nan=True) if x.dtype.kind in "fc" else np.array_equal(x, y))
                    if not same:
                        d = float(np.max(np.abs(x - y))) if x.shape == y.shape and x.dtype.kind in "fciu" else None
                        diffs.append(f"{n}:{k} differs" + (f" (max abs {d:g})" if d is not None else ""))
            continue
        da, db = pa.read_bytes(), pb.read_bytes()
        if da == db:
            continue
        la, lb = text_lines(da), text_lines(db)
        if la != lb:
            i = next((i for i, (x, y) in enumerate(zip(la, lb)) if x != y), min(len(la), len(lb)))
            diffs.append(f"{n} differs from line {i} ({len(la)} and {len(lb)} lines)")
    return diffs


def state_parts(path):
    """The parts of a state file (tools/checkpoint.cpp): (file bytes, [(name, offset, size)])."""
    import struct
    b = bytearray(Path(path).read_bytes())
    assert b[:8] == b"OEMSCKPT"
    _, hlen = struct.unpack_from("<II", b, 8)
    p = 16 + hlen
    (count,) = struct.unpack_from("<I", b, p)
    p += 4
    parts = []
    for _ in range(count):
        (nlen,) = struct.unpack_from("<I", b, p)
        name = b[p + 4:p + 4 + nlen].decode()
        p += 4 + nlen
        (size,) = struct.unpack_from("<Q", b, p)
        parts.append((name, p + 8, size))
        p += 8 + size + 4
    return b, parts


def negative(xml, engine, base, whole, sliced, run, n):
    """C1: each part of the state at the first stop that holds data, zeroed (its checksum made to fit) and resumed to
    the end: the parts whose loss changes nothing are reported, to be explained. The end criteria's peak energy
    (run/maxE) is zeroed in the state at the second stop too: at the first the energy may not have peaked yet, and a
    resumed run then finds the same peak again. Each resumes in a copy of the folder as that stop left it (at1, at2),
    as a retry would: in the folder the finished slices left, a part whose loss only keeps a dump from writing (its
    `enabled` flag) can't show, since the files already hold what the slices wrote (fork/tools/enabled_test.py)."""
    import struct
    import zlib
    t0 = time.time()
    limit = int(os.environ.get("SLICE_NEGATIVE_PARTS", "60"))
    tried, no_effect = 0, []
    cases = [("state1.oems", "", lambda name: True, base / "at1")]
    if (base / "state2.oems").is_file():
        cases.append(("state2.oems", " (2nd stop)", lambda name: name == "run/maxE", base / "at2"))
    neg = base / "negative"

    def without(b, at, size, folder):
        """True if the run resumed from state b with that part zeroed, in a copy of folder, equals the unbroken run"""
        c = bytearray(b)
        c[at:at + size] = bytes(size)
        struct.pack_into("<I", c, at + size, zlib.crc32(bytes(c[at:at + size])) & 0xFFFFFFFF)
        shutil.rmtree(neg, ignore_errors=True)
        shutil.copytree(folder, neg)
        (neg / "checkpoint.oems").write_bytes(bytes(c))
        # a part whose loss keeps the run from decaying (e.g. the PML's flux) would run on to NrTS: 4x the unbroken
        # run's time is enough to call it different
        try:
            code, _ = cli(xml, neg, engine, ["--resume=checkpoint.oems"], timeout=max(60, 4 * UNBROKEN_SECONDS.get(run, 60)))
        except subprocess.TimeoutExpired:
            return False
        return code == 0 and not compare(whole, neg)

    fields = []   # the field parts zeroed: if none of them changes the results, the comparison can't see the state
    for state, tag, wanted, folder in cases:
        b, parts = state_parts(base / state)
        for name, at, size in parts:
            if not size or not any(b[at:at + size]) or tried >= limit or not wanted(name):
                continue
            tried += 1
            if re.search(r"(^|/)(f4_)?(volt|curr)$", name):
                fields.append(name)
            if without(b, at, size, folder):
                no_effect.append(name + tag)
    shutil.rmtree(neg, ignore_errors=True)
    vacuous = bool(fields) and all(f in no_effect for f in fields)
    report(run=run, engine=engine, steps=n, result="VACUOUS" if vacuous else "negative", tried=tried, no_effect=no_effect,
           detail=(f"the fields' loss changes nothing: this simulation's outputs can't show the state; " if vacuous else "")
           + f"{tried} parts zeroed, {len(no_effect)} without effect: {no_effect}", seconds=round(time.time() - t0, 1))


def check(fdtd, kw):
    """The simulation the script is about to run, unbroken and in slices."""
    count[0] += 1
    run = count[0]
    engine = kw.get("engine") or os.environ.get("OPENEMS_ENGINE") or "sse"
    base = WORK / f"run{run}_{engine}"
    shutil.rmtree(base, ignore_errors=True)
    whole, sliced = base / "unbroken", base / "sliced"
    whole.mkdir(parents=True)
    sliced.mkdir(parents=True)
    t0 = time.time()
    try:
        xml = base / "sim.xml"
        fdtd.Write2XML(str(xml))
        # the openEMS settings the script set in the environment (Engine_Compare picks its variants so: OPENEMS_CPU_ISA,
        # OPENEMS_CPU_TBLOCK, OPENEMS_GPU_DUMPS, ...), which every run here inherits: kept for A3's other build to run
        # the same
        (base / "env.json").write_text(json.dumps({k: v for k, v in os.environ.items() if k.startswith("OPENEMS_")}))
        tu = time.time()
        code, out = cli(xml, whole, engine, [])
        UNBROKEN_SECONDS[run] = time.time() - tu
        steps = [int(s) for s in re.findall(r"Time for (\d+) iterations", out)]
        if code != 0 or not steps:
            report(run=run, engine=engine, steps=None, result="error", detail=f"the unbroken run: exit {code}: {out.strip().splitlines()[-1:]}",
                   seconds=round(time.time() - t0, 1))
            return
        n = steps[-1]
        if os.environ.get("SLICE_EXPORT"):   # A3: only the simulation and its unbroken run, kept for another build to run
            report(run=run, engine=engine, steps=n, result="exported", seconds=round(time.time() - t0, 1))
            return whole
        stops = sorted({max(1, n // 3), max(1, 2 * n // 3)} - {n})
        codes = []
        for k, stop in enumerate(stops + [0]):
            extra = ([f"--stop-at={stop}"] if stop else []) + (["--resume=checkpoint.oems"] if k else [])
            code, out = cli(xml, sliced, engine, extra)
            codes.append(code)
            if k < 2 and code == STOPPED:
                shutil.copy2(sliced / "checkpoint.oems", base / f"state{k + 1}.oems")
                if os.environ.get("SLICE_NEGATIVE"):   # the folder as this stop left it: what a retry resumes in
                    shutil.copytree(sliced, base / f"at{k + 1}")
            if code not in (0, STOPPED):
                why = [l for l in out.splitlines() if "openEMS:" in l or "rror" in l][-1:]
                refused = any("can't be run in slices" in l for l in why)
                report(run=run, engine=engine, steps=n, result="refused" if refused else "FAIL",
                       detail=f"slice {k + 1} (stop {stop or 'end'}): exit {code}: {why}", seconds=round(time.time() - t0, 1))
                return
        want = [STOPPED] * len(stops) + [0]
        diffs = compare(whole, sliced)
        ok = codes == want and not diffs
        report(run=run, engine=engine, steps=n, stops=stops, result="pass" if ok else "FAIL",
               detail="" if ok else f"exit codes {codes} (want {want}); {diffs[:6]}{' …' if len(diffs) > 6 else ''}",
               seconds=round(time.time() - t0, 1))
        if ok and os.environ.get("SLICE_NEGATIVE") and (base / "state1.oems").is_file():
            negative(xml, engine, base, whole, sliced, run, n)
        if ok and not os.environ.get("SLICE_KEEP"):   # a pass keeps nothing: the dumps can be large
            shutil.rmtree(base, ignore_errors=True)
    except Exception as e:   # the harness's own trouble: recorded, the script goes on
        report(run=run, engine=engine, steps=None, result="error", detail=f"{type(e).__name__}: {e}", seconds=round(time.time() - t0, 1))


def main():
    import openEMS as pkg
    mod = sys.modules["openEMS.openEMS"]   # the package's name openEMS.openEMS is the class, the module is here

    class Sliced(mod.openEMS):
        def Run(self, sim_path, cleanup=False, setup_only=False, **kw):
            if not setup_only:
                whole = check(self, kw)
                # A3's export: the script goes on with the unbroken run's outputs, the simulation not run twice;
                # SLICE_EXPORT=run: the script runs it too (a script that reads its run's console output)
                if whole and os.environ.get("SLICE_EXPORT") != "run":
                    sim_path = os.path.abspath(sim_path)
                    if cleanup and os.path.exists(sim_path):
                        self._cleanup_sim_path(sim_path, verbose=kw.get("verbose"))
                    shutil.copytree(whole, sim_path, dirs_exist_ok=True)
                    return None
            return super().Run(sim_path, cleanup=cleanup, setup_only=setup_only, **kw)

    pkg.openEMS = mod.openEMS = Sliced
    sys.argv = [str(SCRIPT)]
    sys.path.insert(0, str(SCRIPT.parent))
    runpy.run_path(str(SCRIPT), run_name="__main__")


if __name__ == "__main__":
    main()
