"""D6 (a slice that died before its save, retried) and D7 (a resume without the files of the slices before), with
resume_test.py's board. python d67_test.py <work dir> <engine>"""
import shutil
import subprocess
import sys
from pathlib import Path

import resume_test as t

work, engine = Path(sys.argv[1]), sys.argv[2]
work.mkdir(parents=True, exist_ok=True)
N = 4000


def slice_(path, stop, resume):
    r = subprocess.run([sys.executable, "resume_test.py", "slice", str(path), engine, str(N), str(stop), "1" if resume else "0"],
                       capture_output=True, text=True)
    lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(("SLICE", "RunFDTD", "openEMS:")) or "can't resume" in l]
    return r.returncode, lines


full = work / f"full_{engine}"
if not (full / "port_ut_1").is_file():
    code, _ = slice_(full, 0, False)
    assert code == 0, "the unbroken run failed"

ok = True
# D6: slice 1 to 1500 (its state kept), slice 2 to 3000 (writes lines, saves), then slice 1's state put back: as a
# slice 2 that died before its save left it. The retry resumes from it to the end.
d6 = work / f"d6_{engine}"
shutil.rmtree(d6, ignore_errors=True)
print("D6:", slice_(d6, 1500, False))
shutil.copy2(d6 / "checkpoint.oems", work / f"state1500_{engine}.oems")
print("   ", slice_(d6, 3000, True))
shutil.copy2(work / f"state1500_{engine}.oems", d6 / "checkpoint.oems")
code, lines = slice_(d6, 0, True)
print("    retry:", code, lines)
same = t.compare(full, d6)
cut = any("cut back" in l for l in lines)
print(f"D6 {engine}: {'PASS' if same and code == 0 and cut else 'FAIL'} (equal: {same}, exit {code}, cut back: {cut})")
ok &= same and code == 0 and cut

# D7: a folder with only the state file; then the folder of the slices before with a probe file cut short
for case in ("empty folder", "short probe file"):
    d7 = work / f"d7_{engine}"
    shutil.rmtree(d7, ignore_errors=True)
    if case == "empty folder":
        d7.mkdir(parents=True)
        shutil.copy2(work / f"state1500_{engine}.oems", d7 / "checkpoint.oems")
    else:
        slice_(d7, 1500, False)
        p = d7 / "port_ut_1"
        p.write_bytes(p.read_bytes()[:-100])
    code, lines = slice_(d7, 0, True)
    refused = code not in (0, 3) and any("missing or shorter" in l for l in lines)
    print(f"D7 {engine}, {case}: {'PASS' if refused else 'FAIL'} (exit {code}) {[l for l in lines if 'resume' in l][:1]}")
    ok &= refused
sys.exit(0 if ok else 1)
