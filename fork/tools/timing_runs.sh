#!/usr/bin/env bash
# B3, B4, G3 on M2 through timing_test.py. Usage: timing_runs.sh <b3|b4a|b4b|g3> <work dir>
set -u
IMG=${IMG:-openems-dev}
W=${2:?work dir}
TOOLS=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W/logs" "$W/home" "$W/timing"
t() { docker run --rm --gpus all --user "$(id -u):$(id -g)" -e HOME=/work/home -v "$W:/work" -v "$TOOLS:/w:ro" -w /w "$IMG" python timing_test.py "$@"; }
D=/work/timing
case $1 in
  b3)
    t xml $D/b3 open 50 70000
    t full $D/b3 full --exact-endcriteria
    t slices $D/b3 s60 60 10 --exact-endcriteria
    t slices $D/b3 s15 15 40 --exact-endcriteria
    t slices $D/b3 s5 5 3 --exact-endcriteria
    for s in s60 s15 s5; do t compare $D/b3 full $s; done ;;
  b4a)
    t xml $D/b4a box 1 100000000 3e-6 1e-5
    t full $D/b4a full
    t slices $D/b4a s20 20 60
    t compare $D/b4a full s20 ;;
  b4b)
    t xml $D/b4b box 1 100000000 3e-6 1e-5
    t full $D/b4b full --exact-endcriteria
    t slices $D/b4b s20 20 60 --exact-endcriteria
    t compare $D/b4b full s20 ;;
  g3)
    t xml $D/g3 box 10 1000000 1.2e-5 0
    t full $D/g3 full --exact-endcriteria
    t slices $D/g3 s5 5 100 --exact-endcriteria
    t compare $D/g3 full s5 ;;
esac > "$W/logs/timing_$1.log" 2>&1
