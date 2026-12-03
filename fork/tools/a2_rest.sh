# A2 on the engines not run yet: upstream's suite (run_testsuite.py --unittests) per engine, base against the fork,
# one at a time on a quiet machine. A phase of orchestrate.sh; logs in $RESULTS/a-quiet/a2-<engine>-<image>.log.
FORK=${FORK:-latest}; BASE=${BASE:-base}; R=$RESULTS/a-quiet; W=$WORK/a2; rm -rf $W; mkdir -p $R $W
F='^(==|CUDA Version|Container image|This container|By pulling|https://|A copy|WARNING: The NVIDIA|   Use the NVIDIA|   https|$)'
for e in ${ENGINES:-cpu basic gpu-reference}; do
  for img in $BASE $FORK; do
    t0=$SECONDS
    timeout 5400 docker run --rm --name oe-a2-$e-$img --network none --cpus 24 --memory 24g --memory-swap 24g --user $(id -u):$(id -g) \
      -e HOME=/tmp -e MPLBACKEND=Agg -e MPLCONFIGDIR=/tmp/mpl -v $W:/w openems-dev:$img \
      sh -c "mkdir -p /w/$e-$img && cd /w/$e-$img && python3 /src/openEMS/python/Tests/run_testsuite.py --unittests --engine=$e" 2>&1 | grep -vE "$F" > $R/a2-$e-$img.log
    echo "$(date -u +%T) $e $img: exit ${PIPESTATUS[0]} in $((SECONDS - t0)) s: $(grep -E 'passed|failed' $R/a2-$e-$img.log | tail -1)"
    grep -E 'FAIL|ERROR|TIMEOUT' $R/a2-$e-$img.log | head -5
    rm -rf $W/$e-$img
  done
done
echo "$(date -u +%T) == A2 done"
