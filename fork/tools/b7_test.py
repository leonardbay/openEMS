"""B7 and review #9: two Run() of one Python openEMS object; the slicing options don't carry over.
python b7_test.py <work dir> <engine>"""
import sys
from pathlib import Path
import resume_test as t

work, engine = Path(sys.argv[1]), sys.argv[2]
work.mkdir(parents=True, exist_ok=True)
p = work / f"b7_{engine}"
f = t.build(4000)
f.Run(str(p), cleanup=True, engine=engine, stop_at=1500)
first = f.Stopped()
f.Run(str(p), engine=engine, resume="checkpoint.oems")   # no stop_at: must run to the end
second = f.Stopped()
q = work / f"b7_plain_{engine}"
f.Run(str(q), cleanup=True, engine=engine)                # no resume: must start from step 0
third = f.Stopped()
full = work / f"full_{engine}"
if not (full / "port_ut_1").is_file():
    t.build(4000).Run(str(full), cleanup=True, engine=engine)
same_sliced = t.compare(full, p)
same_plain = t.compare(full, q)
ok = first and not second and not third and same_sliced and same_plain
print(f"B7 {engine}: {'PASS' if ok else 'FAIL'} (stopped: {first}, {second}, {third}; sliced equal {same_sliced}; plain equal {same_plain})")
sys.exit(0 if ok else 1)
