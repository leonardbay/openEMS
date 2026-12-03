# G1 on M1: one stop and resume against model size, gpu (RTX 5080) and sse (i9-14900K). A phase of orchestrate.sh;
# results in $RESULTS/g1/g1.jsonl. SIZES_GPU / SIZES_SSE: "<M cells>:<steps> ...".
S=${S:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
clean() { tr -d '\r' < $1 | sed '1s/^\xEF\xBB\xBF//'; }
IMG=${IMG:-latest}; W=$WORK/g1; R=$RESULTS/g1; rm -rf $W; mkdir -p $W $R
for f in g1_test.py timing_test.py; do clean $S/$f > $W/$f; done
F='^(==|CUDA Version|Container image|This container|By pulling|https://|A copy|WARNING: The NVIDIA|   Use the NVIDIA|   https|$)'
one() {   # <engine> <M cells> <steps>
  timeout 3600 docker run --rm --name oe-g1-$1 --gpus all --network none --cpus 24 --memory 40g --memory-swap 40g \
    --user $(id -u):$(id -g) -e HOME=/tmp -e TMPDIR=/w -v $W:/w openems-dev:$IMG python /w/g1_test.py /w $1 $2 $3 2>&1 | grep -vE "$F"
}
nvidia-smi --query-gpu=name,memory.used,memory.total --format=csv,noheader
for x in ${SIZES_GPU:-1:8000 10:3000 50:1000 100:600}; do one gpu ${x%:*} ${x#*:}; done
for x in ${SIZES_SSE:-1:4000 10:1000 50:300}; do one sse ${x%:*} ${x#*:}; done
cp -a $W/g1.jsonl $R/
python3 - <<EOF
import json
for r in map(json.loads, open("$W/g1.jsonl")):
    s1, s2, u = r["slice1"], r["slice2"], r["unbroken"]
    print(f"{r['engine']:4} {r['mcells']:>5g} M cells: state {r['state_mb']} MB, save {s1.get('save_s')} s, resume {s2.get('resume_s')} s, "
          f"setup {u.get('setup_s')} s, overhead {r['overhead_s']} s (unbroken {u['wall_s']} s), equal {r['equal']}")
EOF
rm -rf $W
