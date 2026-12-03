"""D1/D2: a state resumed with another model (a material changed) or another engine must be refused, naming what
differs, and leave every file of the folder as it was (content and modification time).
python d1_test.py <work dir>     (resume_test.py beside it; the command line openEMS of the build)"""
import hashlib
import os
import subprocess
import sys
from pathlib import Path

import resume_test as t

work = Path(sys.argv[1]).resolve()
work.mkdir(parents=True, exist_ok=True)
a, b = work / "a.xml", work / "b.xml"
t.build(4000).Write2XML(str(a))
x = a.read_text()
assert x.count('Epsilon="4.400000e+00') == 1, "the FR-4's permittivity not found once in the XML"
b.write_text(x.replace('Epsilon="4.400000e+00', 'Epsilon="4.500000e+00'))
s = work / "sliced"
s.mkdir(exist_ok=True)


def cli(xml, *opts):
    r = subprocess.run(["openEMS", str(xml), *opts], cwd=s, capture_output=True, text=True)
    return r.returncode, [l for l in (r.stdout + r.stderr).splitlines() if "can't resume" in l or "RunFDTD: stopped" in l]


def snapshot():
    return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), os.stat(p).st_mtime_ns) for p in s.iterdir() if p.is_file()}


code, lines = cli(a, "--stop-at=1500")
print("slice 1:", code, lines)
assert code == 75, "slice 1 should stop with exit code 75"
before = snapshot()
ok = True
for case, xml, opts, want in (("a material changed (FR-4 4.4 -> 4.5)", b, [], "Epsilon"),
                              ("another engine (basic)", a, ["--engine=basic"], "engine")):
    code, lines = cli(xml, "--resume=checkpoint.oems", *opts)
    after = snapshot()
    changed = sorted(n for n in set(before) | set(after) if before.get(n) != after.get(n))
    named = any(want in l for l in lines)
    good = code not in (0, 75) and named and not changed
    ok &= good
    print(f"D1 {case}: {'PASS' if good else 'FAIL'} (exit {code}, names it: {named}, files changed: {changed})")
    print("   ", lines[:1])
sys.exit(0 if ok else 1)
