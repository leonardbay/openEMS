#!/usr/bin/env bash
# M2's run of the battery: each test in a throwaway container of the image, GPU tests on
# the RTX PRO 6000, logs and exit codes in $W/logs. Usage: battery.sh <phase> <work dir>
set -u
IMG=${IMG:-openems-dev}
W=${2:?work dir}
mkdir -p "$W/logs" "$W/home" "$W/tmp"
phase=$1

TOOLS=$(cd "$(dirname "$0")" && pwd)
run() {
  local name=$1; shift
  docker run --rm --gpus all --user "$(id -u):$(id -g)" -e HOME=/work/home -e MPLCONFIGDIR=/work/home -e MPLBACKEND=Agg -e TMPDIR=/work/tmp \
    -v "$W:/work" -v "$TOOLS:/w:ro" -w /w ${EXTRA_ARGS:-} "$IMG" "$@" > "$W/logs/$name.log" 2>&1
  echo $? > "$W/logs/$name.exit"
}

case $phase in
  tools)
    for e in basic sse cpu gpu-reference gpu; do run "resume_$e" python resume_test.py "/work/resume" "$e" & done
    for e in sse gpu; do
      run "d67_$e" python d67_test.py "/work/d67" "$e" &
      run "b7_$e" python b7_test.py "/work/b7" "$e" &
    done
    wait ;;
  suite)
    for e in sse gpu; do
      run "suite_$e" bash -c "mkdir -p /work/suite_$e && cd /work/suite_$e && python /src/openEMS/python/Tests/run_testsuite.py --unittests --engine=$e" &
    done
    wait ;;
  harness)
    for s in Tutorials/Horn_Antenna Tutorials/RCS_Sphere Tutorials/Simple_Patch_Antenna Tests/PlaneWave_TFSF; do
      n=$(basename "$s")
      run "harness_$n" bash -c "mkdir -p /work/harness/$n && cd /work/harness/$n && OPENEMS_ENGINE=gpu SLICE_REPORT=/work/harness/report.jsonl SLICE_WORK=/work/harness/slices python /w/slice_harness.py /src/openEMS/python/$s.py" &
    done
    wait ;;
  e1save)
    mkdir -p "$W/e1"
    run e1_full python resume_test.py slice /work/e1/full_gpu gpu 4000 0 0
    run e1_slice1 python resume_test.py slice /work/e1/sliced_gpu gpu 4000 1500 0 ;;
  e1resume)
    run e1_slice2 python resume_test.py slice /work/e1/sliced_gpu gpu 4000 3000 1
    run e1_slice3 python resume_test.py slice /work/e1/sliced_gpu gpu 4000 0 1 ;;
  extra)
    run x_variants python extra_test.py variants /work/x/variants &
    for e in sse gpu; do run "x_moved_$e" python extra_test.py moved /work/x/moved "$e" & done
    run x_mismatch python extra_test.py mismatch /work/x/mismatch &
    wait ;;
  big)
    run "x_big_$3" python extra_test.py big /work/x/big "$3" "$4" ;;
  diskfull)
    EXTRA_ARGS="--tmpfs /work/x/df:size=4m,mode=1777" run x_diskfull bash -c '
      set -x; d=/work/x/df/run; python resume_test.py slice $d gpu 4000 1500 0; echo "slice1 exit $?"
      sha256sum $d/checkpoint.oems | tee /tmp/a; df -k /work/x/df
      python resume_test.py slice $d gpu 4000 3000 1; echo "slice2 exit $?"; ls -la $d; df -k /work/x/df
      sha256sum -c /tmp/a && echo "STATE INTACT"
      rm -rf /work/x/d4 && cp -r $d /work/x/d4 && rm -f /work/x/d4/*.tmp
      python resume_test.py slice /work/x/d4 gpu 4000 0 1; echo "retry exit $?"
      python resume_test.py slice /work/x/d4_full gpu 4000 0 0
      python -c "import sys, resume_test as t; from pathlib import Path; sys.exit(0 if t.compare(Path(\"/work/x/d4_full\"), Path(\"/work/x/d4\")) else 1)"; echo "compare exit $?"' ;;
  c1)
    ls "$TOOLS/../../python/Tests/"*.py | xargs -n1 basename | grep -vE '^(test_|run_testsuite)|Engine_Compare' | sed 's/\.py$//' \
      | ${ORDER:-cat} | xargs -P "${PAR:-3}" -I{} "$0" c1one "$W" {} ;;
  c1one)
    n=$3; [ -e "$W/logs/c1_$n.log" ] && exit 0
    mkdir -p "$W/c1/$n/tmp"
    run "c1_$n" bash -c "cd /work/c1/$n && TMPDIR=/work/c1/$n/tmp SLICE_NEGATIVE=1 OPENEMS_ENGINE=gpu SLICE_REPORT=/work/c1/report-gpu.jsonl SLICE_WORK=/work/c1/$n/slices python /w/slice_harness.py /src/openEMS/python/Tests/$n.py"
    [ "$(cat "$W/logs/c1_$n.exit")" = 0 ] && rm -rf "$W/c1/$n/tmp" ;;
  compare)
    run "compare_$3" python -c "import sys, resume_test as t; from pathlib import Path; sys.exit(0 if t.compare(Path(sys.argv[1]), Path(sys.argv[2])) else 1)" "$4" "$5" ;;
esac
