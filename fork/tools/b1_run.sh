# B1: every sample script through slice_harness.py, per engine (ENGINES, default all five); results in
# $W/report-<engine>.jsonl and scripts-<engine>.txt, copied to $RESULTS/b1-$IMG at the end. Run under orchestrate.sh.
S=${S:-$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)}
export IMG=${IMG:-latest} WORK=${WORK:-$HOME/oe-work} RESULTS=${RESULTS:-$HOME/oe-results}
export W=${W:-$WORK/b1-$IMG}
mkdir -p $W $RESULTS/b1-$IMG
tr -d '\r' < $S/slice_harness.py > $W/slice_harness.py
tr -d '\r' < $S/b1_one.sh > $W/b1_one.sh
P=$(cd "$S/../../python" && pwd)
tests=$(cd $P && ls Tests/*.py | grep -vE '/(test_|run_testsuite)')
more=$(cd $P && ls Examples/*.py Tutorials/*.py)
run() {   # engine, parallel jobs, scripts...
  local e=$1 par=$2; shift 2
  echo "$(date -u +%T) == $e: $# scripts, $par at a time"
  printf '%s\n' "$@" | xargs -P $par -I{} bash $W/b1_one.sh $e {}
  cp -a $W/report-$e.jsonl $W/scripts-$e.txt $RESULTS/b1-$IMG/ 2>/dev/null
}
for e in ${ENGINES:-sse gpu cpu basic gpu-reference}; do
  case $e in
    sse) run sse 3 $tests $more ;;
    gpu) run gpu 2 $(echo $tests | tr ' ' '\n' | grep -v Engine_Compare) $more ;;
    *)   run $e 3 $(echo $tests | tr ' ' '\n' | grep -v Engine_Compare) ;;
  esac
done
echo "$(date -u +%T) == all done"
