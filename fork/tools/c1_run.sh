# C1: negative controls (SLICE_NEGATIVE=1) over python/Tests scripts, per engine; results in $W/report-<engine>.jsonl
# ("negative" rows: parts zeroed, those without effect; "VACUOUS": the fields' loss changes nothing). A phase of
# orchestrate.sh. SSE_SCRIPTS (optional): the sse share only these (the rest done in an earlier run).
S=${S:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
export IMG=${IMG:-latest} WORK=${WORK:-$HOME/oe-work} RESULTS=${RESULTS:-$HOME/oe-results}
export W=${W:-$WORK/c1-$IMG} NEGATIVE=1
mkdir -p $W $RESULTS/c1-$IMG
tr -d '\r' < $S/slice_harness.py | sed '1s/^\xEF\xBB\xBF//' > $W/slice_harness.py
tr -d '\r' < $S/b1_one.sh | sed '1s/^\xEF\xBB\xBF//' > $W/b1_one.sh
P=$(cd "$S/../../python" && pwd)
tests=$(cd $P && ls Tests/*.py | grep -vE '/(test_|run_testsuite|Engine_Compare|Resume_Slices)')
for e in ${ENGINES:-sse cpu}; do
  list=$tests
  [ $e = sse ] && [ -n "${SSE_SCRIPTS:-}" ] && list=$SSE_SCRIPTS
  echo "$(date -u +%T) == $e: C1 over $(echo $list | wc -w) scripts, ${PAR:-4} at a time, ${CPUS:-6} CPUs each"
  printf '%s\n' $list | CPUS=${CPUS:-6} TAG=n xargs -P ${PAR:-4} -I{} bash $W/b1_one.sh $e {}
  cp -a $W/report-$e.jsonl $W/scripts-$e.txt $RESULTS/c1-$IMG/ 2>/dev/null
done
echo "$(date -u +%T) == C1 done"
