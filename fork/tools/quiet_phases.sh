# The phases that need a quiet machine (A1 on sse, A3, A4): upstream's base (openems-dev:base, c4f1f50 + docs) against
# the fork ($FORK). A phase of orchestrate.sh; results in $RESULTS/a-quiet/. PHASES picks some of a1 a3 a4.
S=${S:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
clean() { tr -d '\r' < $1 | sed '1s/^\xEF\xBB\xBF//'; }
FORK=${FORK:-latest}; BASE=${BASE:-base}; PHASES=${PHASES:-a1 a3 a4}; Q=${Q:-a-quiet}
R=$RESULTS/$Q; W=$WORK/$Q; rm -rf $W; mkdir -p $R $W
F='^(==|CUDA Version|Container image|This container|By pulling|https://|A copy|WARNING: The NVIDIA|   Use the NVIDIA|   https|$)'
dr() { local img=$1 name=$2; shift 2; docker run --rm --name oe-q-$name --gpus all --network none --cpus 24 --memory 24g --memory-swap 24g \
         --user $(id -u):$(id -g) -e HOME=/tmp -e MPLBACKEND=Agg -e MPLCONFIGDIR=/tmp/mpl -v $W:/w ${DOPTS:-} openems-dev:$img "$@"; }
has() { [[ " $PHASES " == *" $1 "* ]]; }
for img in $BASE $FORK; do echo "$img: $(dr $img ver openEMS 2>&1 | grep -oE 'version v[^ ]+')"; done

if has a1; then
  echo "$(date -u +%T) == A1 on sse: upstream's suite (--unittests), base then fork, one at a time"
  for img in $BASE $FORK; do
    t0=$SECONDS
    dr $img a1-$img sh -c "mkdir -p /w/a1-$img && cd /w/a1-$img && python3 /src/openEMS/python/Tests/run_testsuite.py --unittests --engine=sse" 2>&1 \
      | grep -vE "$F" > $R/a1-sse-$img.log
    echo "$img: exit ${PIPESTATUS[0]} in $((SECONDS - t0)) s"; tail -8 $R/a1-sse-$img.log
    rm -rf $W/a1-$img
  done
fi

if has a3; then
  echo "$(date -u +%T) == A3: every sample's unbroken outputs, base against fork (sse, then gpu)"
  clean $S/slice_harness.py > $W/slice_harness.py
  cat > $W/a3_base.py <<'EOF'
# Runs every simulation the fork exported under the given folder on this (the base) build, unbroken, and compares
# its outputs with the fork's, bit for bit. One JSON line per simulation in /w/a3-compare.jsonl.
import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "/w")
import slice_harness as h
for d in sorted(Path(sys.argv[1]).glob("runs/*/run*_*")):
    if not (d / "sim.xml").is_file() or not (d / "unbroken").is_dir():
        continue
    engine = d.name.split("_", 1)[1]
    b = d / "base"; b.mkdir(exist_ok=True)
    t0 = time.time()
    # the environment the fork's run had (the script's OPENEMS_* settings: Engine_Compare's variants), else none
    env = {**os.environ, **(json.loads((d / "env.json").read_text()) if (d / "env.json").is_file() else {})}
    r = subprocess.run(["openEMS", str(d / "sim.xml"), f"--engine={engine}", "--exact-endcriteria"], cwd=b, capture_output=True, text=True, env=env)
    diffs = h.compare(d / "unbroken", b) if r.returncode == 0 else [f"base exit {r.returncode}: {r.stdout[-300:]}{r.stderr[-300:]}"]
    rec = {"script": Path(sys.argv[1]).name, "run": d.name, "engine": engine, "equal": not diffs, "diffs": diffs[:4],
           "files": sum(1 for p in b.rglob("*") if p.is_file()), "seconds": round(time.time() - t0, 1)}
    open("/w/a3-compare.jsonl", "a").write(json.dumps(rec) + "\n")
    print(("EQUAL " if not diffs else "DIFFERENT ") + f"{rec['script']} {d.name} ({rec['files']} files)" + ("" if not diffs else f" {diffs[:3]}"), flush=True)
EOF
  P=$(cd "$S/../../python" && pwd)
  scripts=${A3_SCRIPTS:-$(cd $P && ls Tests/*.py Examples/*.py Tutorials/*.py | grep -vE "/(test_|run_testsuite|Resume_Slices|Engine_Compare)")}
  for e in ${A3_ENGINES:-sse gpu}; do
    for s in $scripts; do
      stem=$(basename $s .py); d=$W/a3/$e/$stem; mkdir -p $d/tmp
      timeout 3600 docker run --rm --name oe-q-a3 --gpus all --network none --cpus 24 --memory 24g --memory-swap 24g --user $(id -u):$(id -g) \
        -e HOME=/tmp -e MPLBACKEND=Agg -e MPLCONFIGDIR=/tmp/mpl -e TMPDIR=/w/a3/$e/$stem/tmp -e OPENEMS_ENGINE=$e -e SLICE_EXPORT=${SLICE_EXPORT:-1} \
        -e SLICE_REPORT=/w/a3-export-$e.jsonl -e SLICE_WORK=/w/a3/$e/$stem/runs -v $W:/w -w /w/a3/$e/$stem openems-dev:$FORK \
        python /w/slice_harness.py /src/openEMS/python/$s > $d/script.log 2>&1
      code=$?
      timeout 3600 docker run --rm --name oe-q-a3b --gpus all --network none --cpus 24 --memory 24g --memory-swap 24g --user $(id -u):$(id -g) \
        -e HOME=/tmp -v $W:/w openems-dev:$BASE python3 /w/a3_base.py /w/a3/$e/$stem 2>&1 | grep -vE "$F" | sed "s/^/$e /"
      [ $code = 0 ] || { echo "$e $s: the fork's script exit $code"; tail -3 $d/script.log; }
      rm -rf $d
    done
  done
  cp -a $W/a3-compare.jsonl $W/a3-export-*.jsonl $R/ 2>/dev/null
  python3 - <<EOF
import json, collections
rows = [json.loads(l) for l in open("$W/a3-compare.jsonl") if l.strip()]
for e in sorted({x["engine"] for x in rows}):
    r = [x for x in rows if x["engine"] == e]
    print(f"A3 {e}: {sum(x['equal'] for x in r)} of {len(r)} simulations equal bit for bit, base against fork ({sum(x['files'] for x in r)} files)")
EOF
fi

if has a4; then
  echo "$(date -u +%T) == A4: upstream's benchmark, base and fork interleaved"
  cat > $W/Dockerfile.bench <<EOF
FROM openems-dev:$FORK
COPY --from=openems-dev:$BASE /opt/openEMS /opt/base-openEMS
RUN printf '#!/bin/sh\nLD_LIBRARY_PATH=/opt/base-openEMS/lib exec /opt/base-openEMS/bin/openEMS "\$@"\n' > /usr/local/bin/openEMS-base && chmod +x /usr/local/bin/openEMS-base
EOF
  docker build -q -f $W/Dockerfile.bench -t openems-dev:bench $W >/dev/null && echo "bench image built"
  dr bench a4v sh -c 'openEMS-base 2>&1 | grep -oE "version v[^ ]+" | head -1; openEMS 2>&1 | grep -oE "version v[^ ]+" | head -1' 2>&1 | grep -vE "$F"
  DOPTS="-w /w" dr bench a4 python3 /src/openEMS/benchmark/bench.py run --openems /usr/local/bin/openEMS-base --label base \
      --openems /opt/openEMS/bin/openEMS --label fork --size ${A4_SIZE:-S,M} --workdir /w/bench 2>&1 | grep -vE "$F" > $R/a4-bench.log
  echo "bench exit ${PIPESTATUS[0]}"; tail -40 $R/a4-bench.log
  cp -a $W/bench/result.json $R/a4-result.json 2>/dev/null
  rm -rf $W/bench
fi
echo "$(date -u +%T) == quiet phases done"
