#!/usr/bin/env bash
# D5 on a large model: a slice killed (docker kill, SIGKILL) while it writes its state. Pass: the last good state file
# intact, the stray temporary file ignored, the run resumed from that state to the end equal to the unbroken run
# (big<M>_full from `battery.sh big`). Usage: d5_kill9.sh <Mcells> <steps> <work dir>
set -u
M=$1 N=$2
IMG=${IMG:-openems-dev}
W=${3:?work dir}
TOOLS=$(cd "$(dirname "$0")" && pwd)
D=$W/x/big/k${M}
LOG=$W/logs/x_kill9_$M${KILL_AFTER_S:+_step}.log
rm -rf "$D"
dr() { docker run --rm --gpus all --user "$(id -u):$(id -g)" -e HOME=/work/home -v "$W:/work" -v "$TOOLS:/w:ro" -w /w "$@"; }
{
  dr "$IMG" python extra_test.py bigslice /work/x/big/k$M "$M" "$N" $((N / 3)) 0; echo "slice1 exit $?"
  sha256sum "$D/checkpoint.oems" > "$W/x/big/k$M.sha"; ls -la "$D/checkpoint.oems"
  docker run -d --name "oems-kill9-$M" --gpus all --user "$(id -u):$(id -g)" -e HOME=/work/home -v "$W:/work" -v "$TOOLS:/w:ro" -w /w "$IMG" python extra_test.py bigslice /work/x/big/k$M "$M" "$N" $((2 * N / 3)) 1 > /dev/null
  t0=$(date +%s)
  if [ -n "${KILL_AFTER_S:-}" ]; then   # mid-stepping: the time-domain dump open and being written, no save begun
    until docker logs "oems-kill9-$M" 2>&1 | grep -q "Timestep:"; do sleep 0.2; done   # the first progress report: stepping
    sleep "$KILL_AFTER_S"; ls -la "$D"/E_mid.h5; docker logs "oems-kill9-$M" 2>&1 | grep -E "Timestep:|saved" | tail -2
  else
  until [ "$(stat -c %s "$D/checkpoint.oems.tmp" 2>/dev/null || echo 0)" -gt ${KILL_AT_BYTES:-100000000} ]; do
    sleep 0.05
    if [ $(( $(date +%s) - t0 )) -gt 1800 ] || ! docker ps -q --filter name="oems-kill9-$M" | grep -q .; then echo "no temporary file seen"; break; fi
  done
  fi
  ls -la "$D"/*.tmp 2>/dev/null
  docker kill -s KILL "oems-kill9-$M"; echo "killed at $(date +%T)"
  docker wait "oems-kill9-$M" 2>/dev/null; docker rm "oems-kill9-$M" > /dev/null 2>&1
  ls -la "$D"
  sha256sum -c "$W/x/big/k$M.sha" && echo "STATE INTACT"
  dr "$IMG" python extra_test.py bigslice /work/x/big/k$M "$M" "$N" 0 1; echo "retry exit $?"
  ls -la "$D"
  dr "$IMG" python -c "import sys, resume_test as t; from pathlib import Path; sys.exit(0 if t.compare(Path('/work/x/big/big${M}_full'), Path('/work/x/big/k$M')) else 1)"
  echo "compare exit $?"
} > "$LOG" 2>&1
