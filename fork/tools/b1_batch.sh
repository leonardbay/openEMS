#!/usr/bin/env bash
# B1 on M2: every sample script through slice_harness.py on one engine, PAR containers at a
# time, as b1_one.sh does on M1 (8 CPUs, 12 GB, 90 min each). A script's folder is deleted when it passes.
# Usage: b1_batch.sh <work dir with slice_harness.py and scripts.txt> [engine]
W=$1 E=${2:-gpu} IMG=${IMG:-openems-dev}
one() {
  s=$1; stem=$(basename "$s" .py); d=$W/$E/$stem; rm -rf "$d"; mkdir -p "$d/tmp"
  gpu=""; case $E in gpu*) gpu="--gpus all";; esac
  t0=$SECONDS
  timeout 5400 docker run --rm $gpu --network none --cpus 8 --memory 12g --memory-swap 12g --user "$(id -u):$(id -g)" \
    -e HOME=/tmp -e MPLBACKEND=Agg -e MPLCONFIGDIR=/tmp/mpl -e TMPDIR="/w/$E/$stem/tmp" -e OPENEMS_ENGINE="$E" \
    -e SLICE_REPORT="/w/report-$E.jsonl" -e SLICE_WORK="/w/$E/$stem/slices" -v "$W:/w" -w "/w/$E/$stem" "$IMG" \
    python /w/slice_harness.py "/src/openEMS/python/$s" > "$d/script.log" 2>&1
  code=$?
  [ $code = 0 ] && rm -rf "$d"
  echo "$(date +%T) $E $s: exit $code in $((SECONDS - t0)) s" >> "$W/scripts-$E.txt"
}
export -f one; export W E IMG
xargs -P "${PAR:-3}" -I{} bash -c 'one "$@"' _ {} < "${SCRIPTS:-$W/scripts.txt}"
