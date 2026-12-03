"""C1 on the time-domain dumps' `enabled` flag (fork/tools): the flag zeroed in the state at a stop, resumed in the
folder as the stop left it, must change the results (the dump stops there); resumed in the folder the finished sliced
run left (as C1's harness did), it can't (the file already holds every snapshot, and a disabled dump neither prunes
nor writes). Model: python/Tests/Resume_Slices.py's (a time-domain NF2FF box).
python enabled_test.py <work dir> <engine>     (slice_harness.py beside this file, for its compare)"""
import importlib.util
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.argv, args = sys.argv[:1] + ["x"], sys.argv[1:]
import slice_harness as h

spec = importlib.util.spec_from_file_location("rs", "/src/openEMS/python/Tests/Resume_Slices.py")
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)

work, engine = Path(args[0]).resolve(), args[1]
shutil.rmtree(work, ignore_errors=True)
work.mkdir(parents=True)
xml = work / "sim.xml"
rs.build().Write2XML(str(xml))
run = lambda d, *o: subprocess.run(["openEMS", str(xml), f"--engine={engine}", "--exact-endcriteria", *o], cwd=d, capture_output=True, text=True)
full, sliced = work / "full", work / "sliced"
full.mkdir(); sliced.mkdir()
assert run(full).returncode == 0
assert run(sliced, "--stop-at=1001").returncode == 75
at_stop = work / "at_stop"
shutil.copytree(sliced, at_stop)
assert run(sliced, "--resume=checkpoint.oems").returncode == 0
assert not h.compare(full, sliced), "the sliced run differs"


def zeroed(src, dst):
    """dst: a copy of folder src whose state (at 1001, from at_stop) has every dump's `enabled` zeroed"""
    shutil.copytree(src, dst)
    b, parts = h.state_parts(at_stop / "checkpoint.oems")
    hit = [p for p in parts if p[0].endswith("/enabled")]
    for name, at, size in hit:
        b[at:at + size] = bytes(size)
        struct.pack_into("<I", b, at + size, zlib.crc32(bytes(b[at:at + size])) & 0xFFFFFFFF)
    (dst / "checkpoint.oems").write_bytes(bytes(b))
    return [p[0] for p in hit]


ok = True
for label, src, want_equal in (("in the folder as the stop left it", at_stop, False),
                               ("in the folder the finished sliced run left (C1's harness)", sliced, True)):
    d = work / ("neg-" + ("stop" if src is at_stop else "final"))
    names = zeroed(src, d)
    r = run(d, "--resume=checkpoint.oems")
    diffs = h.compare(full, d)
    print(f"{engine}, `enabled` zeroed in {len(names)} dumps, resumed {label}: exit {r.returncode}, "
          f"{'equal' if not diffs else f'{len(diffs)} differences, e.g. {diffs[:2]}'}")
    ok &= r.returncode == 0 and (not diffs) == want_equal
ctl = work / "ctl"
shutil.copytree(at_stop, ctl)
r = run(ctl, "--resume=checkpoint.oems")
print(f"{engine}, control (nothing zeroed, resumed in the folder as the stop left it): exit {r.returncode}, "
      f"{'equal' if not h.compare(full, ctl) else 'DIFFERENT'}")
ok &= r.returncode == 0 and not h.compare(full, ctl)
print(f"{engine}: {'PASS' if ok else 'FAIL'}")
shutil.rmtree(work, ignore_errors=True)
sys.exit(0 if ok else 1)
