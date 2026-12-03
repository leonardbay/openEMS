# One sample script through slice_harness.py on one engine: b1_one.sh <engine> <path under python/, e.g. Tests/LumpedRLC.py>
# Work in $W (on disk, never /tmp: it is RAM here); the script's own folder is deleted when the script passes.
e=$1; s=$2; IMG=${IMG:-latest}; W=${W:-$HOME/oe-work/b1}
stem=$(basename $s .py); d=$W/$e/$stem; rm -rf $d; mkdir -p $d/tmp
gpu=""; case $e in gpu*) gpu="--gpus all";; esac
t0=$SECONDS
timeout ${LIMIT:-5400} docker run --rm --name "oe-b1-$e-$(echo $stem | tr 'A-Z_' 'a-z-' | cut -c1-40)" $gpu --network none --cpus ${CPUS:-8} \
  --memory 12g --memory-swap 12g --user $(id -u):$(id -g) -e HOME=/tmp -e MPLBACKEND=Agg -e MPLCONFIGDIR=/tmp/mpl \
  -e TMPDIR=/w/$e/$stem/tmp -e OPENEMS_ENGINE=$e -e SLICE_REPORT=/w/report-$e.jsonl -e SLICE_WORK=/w/$e/$stem/slices \
  ${NEGATIVE:+-e SLICE_NEGATIVE=1} -v $W:/w -w /w/$e/$stem openems-dev:$IMG python /w/slice_harness.py /src/openEMS/python/$s > $d/script.log 2>&1
code=$?
[ $code = 0 ] && rm -rf $d/tmp
echo "$(date -u +%T) $e $s: script exit $code in $((SECONDS - t0)) s; $(grep -c '^SLICECHECK' $d/script.log) checked" | tee -a $W/scripts-$e.txt
