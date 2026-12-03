#!/usr/bin/env bash
# The test orchestrator: runs the given phases one after another, under a watchdog that protects the machine.
#   orchestrate.sh <phase-script> [<phase-script> ...]     (each a bash script; its output in $LOGS/<name>.log)
# Guards (env, defaults): MIN_DISK_GB=150 free on /, MIN_TMP_GB=8 free on /tmp (RAM), MIN_MEM_GB=12 MemAvailable,
# MAX_WORK_GB=200 for $WORK. Preflight: all of them, before anything starts. While phases run, the watchdog checks
# every 10 s; on a breach it stops every oe-* container, kills the phase, writes ALERT to $LOGS/orchestrate.log, exits 2.
set -u
export WORK=${WORK:-$HOME/oe-work} RESULTS=${RESULTS:-$HOME/oe-results}
LOGS=$RESULTS/logs; mkdir -p $WORK $LOGS
MIN_DISK_GB=${MIN_DISK_GB:-150} MIN_TMP_GB=${MIN_TMP_GB:-8} MIN_MEM_GB=${MIN_MEM_GB:-12} MAX_WORK_GB=${MAX_WORK_GB:-200}
LOG=$LOGS/orchestrate.log
say() { echo "$(date -u +%FT%TZ) $*" | tee -a $LOG; }

gauges() {   # free on / and /tmp, MemAvailable, the size of $WORK, all in GB
  local disk tmp mem work
  disk=$(df -BG --output=avail / | tail -1 | tr -dc 0-9)
  tmp=$(df -BG --output=avail /tmp | tail -1 | tr -dc 0-9)
  mem=$(( $(grep MemAvailable /proc/meminfo | tr -dc 0-9) / 1048576 ))
  work=$(( $(du -s --block-size=1G $WORK 2>/dev/null | cut -f1) + 0 ))
  echo "$disk $tmp $mem $work"
}

breach() {   # the first guard broken, or nothing
  read -r disk tmp mem work <<< "$(gauges)"
  [ "$disk" -lt "$MIN_DISK_GB" ] && { echo "disk: ${disk} GB free on / (floor $MIN_DISK_GB)"; return; }
  [ "$tmp" -lt "$MIN_TMP_GB" ] && { echo "/tmp (RAM): ${tmp} GB free (floor $MIN_TMP_GB)"; return; }
  [ "$mem" -lt "$MIN_MEM_GB" ] && { echo "memory: ${mem} GB available (floor $MIN_MEM_GB)"; return; }
  [ "$work" -gt "$MAX_WORK_GB" ] && { echo "work folder: ${work} GB (cap $MAX_WORK_GB)"; return; }
}

stop_all() {
  docker ps --format '{{.Names}}' | grep -E '^oe-' | xargs -r docker stop -t 5 >/dev/null 2>&1
}

read -r d t m w <<< "$(gauges)"
say "preflight: / ${d} GB free, /tmp ${t} GB free, memory ${m} GB available, $WORK ${w} GB"
why=$(breach)
if [ -n "$why" ]; then say "PREFLIGHT FAILED: $why"; exit 2; fi
# BUSY_CHECK: a command that succeeds when the machine is needed elsewhere (e.g. a GPU scheduler's job is about to start)
if [ -n "${BUSY_CHECK:-}" ] && bash -c "$BUSY_CHECK"; then say "PREFLIGHT FAILED: busy ($BUSY_CHECK)"; exit 2; fi

for phase in "$@"; do
  name=$(basename "$phase" .sh)
  say "phase $name: start"
  bash "$phase" > $LOGS/$name.log 2>&1 &
  pid=$!
  while kill -0 $pid 2>/dev/null; do
    why=$(breach)
    if [ -n "$why" ]; then
      say "ALERT: $why: stopping every oe-* container and phase $name"
      pkill -P $pid 2>/dev/null; kill $pid 2>/dev/null
      stop_all
      read -r d t m w <<< "$(gauges)"
      say "after the stop: / ${d} GB free, /tmp ${t} GB free, memory ${m} GB available, $WORK ${w} GB"
      exit 2
    fi
    sleep 10
  done
  wait $pid; code=$?
  read -r d t m w <<< "$(gauges)"
  say "phase $name: exit $code (/ ${d} GB free, /tmp ${t} GB, memory ${m} GB, $WORK ${w} GB)"
done
say "all phases done"
