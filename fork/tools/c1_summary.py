import json, glob, collections, os, re
from pathlib import Path
H = Path(os.environ.get("WORK", Path.home() / "oe-work"))   # c1_run.sh's work folder
for f in sorted(glob.glob(str(H / "c1-resume*/report-*.jsonl"))):
    rows = [json.loads(l) for l in open(f) if l.strip()]
    tag = os.path.relpath(f, H)
    c = collections.Counter(r["result"] for r in rows)
    neg = [r for r in rows if r["result"] in ("negative", "VACUOUS")]
    print(f"== {tag}: {dict(c)}; scripts {len({r['script'] for r in rows})}; parts zeroed {sum(r.get('tried', 0) for r in neg)}")
    agg = collections.Counter()
    for r in neg:
        if r["result"] == "VACUOUS":
            continue
        for p in r.get("no_effect", []):
            agg[re.sub(r"proc\d+", "procN", re.sub(r"\.\d+(\.\d+)*", ".*", p))] += 1
    for k, v in agg.most_common():
        print(f"   {v:3d} {k}")
    for r in rows:
        if r["result"] not in ("pass", "negative"):
            print("   !", r["script"], r["run"], r["result"], r.get("detail", "")[:160])
