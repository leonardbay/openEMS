# The test tools

What runs the tests of [../TESTING.md](../TESTING.md), recorded in [../TEST-RESULTS.md](../TEST-RESULTS.md). Every
test runs in a throwaway container of a build of this fork:

```bash
docker build -f fork/tools/Dockerfile.dev -t openems-dev .     # from the repository's root, a full clone (git describe)
docker build -f fork/tools/Dockerfile.sycl -t openems-sycl .   # the SYCL backend, run with ONEAPI_DEVICE_SELECTOR=opencl:cpu
```

A GPU in the container: `--gpus all` (NVIDIA Container Toolkit). Work folders belong on a disk with room: the tutorials'
time-domain dumps take gigabytes, and on some machines `/tmp` is a RAM disk.

| Tool | Test | Run (in the container, the tool's folder mounted at /w, the work folder its working directory) |
|---|---|---|
| `resume_test.py` | B1 on a small board: unbroken against slices at 1500 and 3000 of 4000 steps, bit for bit | `python /w/resume_test.py <work> <engine> [steps] [stops...]` |
| `d67_test.py` | D6 (a retried slice) and D7 (a resume without the slices' files) | `python /w/d67_test.py <work> <engine>` (needs resume_test.py beside it) |
| `b7_test.py` | B7: one Python object runs a slice, resumes, then another simulation | `python /w/b7_test.py <work> <engine>` |
| `slice_harness.py` | B1/C1 on openEMS's samples: each simulation of a script also run unbroken and in three slices by the command line, compared bit for bit; `SLICE_NEGATIVE=1`: each part of the state zeroed in turn | `OPENEMS_ENGINE=<engine> SLICE_REPORT=... SLICE_WORK=... python /w/slice_harness.py /src/openEMS/python/Tests/<script>.py` |
| `ckpt.py` | lists a state file's parts, or zeroes one (negative controls) | `python ckpt.py <state> [zero <name text>]` |
| `neg_test.py` | C1 on resume_test.py's board: per name text, a run stopped at 1500, those parts zeroed, resumed; each must differ from the unbroken run | `python /w/neg_test.py <work> <engine> <text> [<text> ...]` (e.g. `device/volt device/cell_state`) |
| `orchestrate.sh` | runs phases under a watchdog: free disk, free `/tmp`, available memory, the work folder's size | `orchestrate.sh <phase.sh> ...` |
| `b1_run.sh`, `b1_one.sh` | B1 over every sample script and engine, through the harness, in parallel containers | a phase of `orchestrate.sh` |
| `enabled_test.py` | C1 on the time-domain dumps' `enabled` flag: zeroed at a stop, resumed in the folder as the stop left it (must differ) and in the finished one (can't) | `python /w/enabled_test.py <work> <engine>` (needs slice_harness.py beside it) |
| `c1_run.sh`, `c1_summary.py` | C1 over the python/Tests scripts per engine; the parts without effect, counted | a phase of `orchestrate.sh`; `python3 c1_summary.py` |
| `quiet_phases.sh` | A1 (upstream's suite), A3 (every sample unbroken, base against the fork, bit for bit; `SLICE_EXPORT=1`) and A4 (upstream's benchmark, interleaved) on a quiet machine | a phase of `orchestrate.sh` (`BASE`, `FORK`: image tags) |
| `a2_rest.sh` | A2 on the engines A1 didn't cover (cpu, basic, gpu-reference): upstream's suite, base then fork | a phase of `orchestrate.sh` |
| `g1_test.py`, `g1_run.sh` | G1: one stop and resume against model size (the state's size, save, resume, setup, overhead), bit for bit | `python /w/g1_test.py <work> <engine> <M cells> <steps>` (timing_test.py beside it); `g1_run.sh` a phase of `orchestrate.sh` |
| `d1_test.py` | D1, D2: a state resumed with a changed material or another engine is refused, naming what differs, every file untouched | `python /w/d1_test.py <work>` (resume_test.py beside it) |
| `small_tests.py` | B6, D3, D8, D9 on resume_test.py's board | `python /w/small_tests.py <work>` |
| `progress_test.py` | B3: `--max-seconds` far below the setup's time; every slice makes progress, the outputs bit for bit | `python /w/progress_test.py <work> <engine> <seconds> <max slices>` |
| `td_retry_test.py` | D6 with a time-domain HDF5 dump: a retried slice removes the snapshots past its state | `python /w/td_retry_test.py <work> <engine>` |
| `mem_test.py` | G2: the GPU engine's peak host memory, unbroken against saving and resuming slices | `python /w/mem_test.py <work> <N> [engine]` |
| `misc_test.py` | the final review's small fixes | `python /w/misc_test.py <work>` |
| `timing_test.py`, `timing_runs.sh` | B3, B4 and G3 on M2 through the command line: unbroken against `--max-seconds` slices | `timing_runs.sh <b3\|b4a\|b4b\|g3> <work>` |
| `extra_test.py` | M2's extras: GPU variants per slice, the folder moved between slices, a GPU state resumed by other engines, large models | `python extra_test.py <variants\|moved\|mismatch\|big> <work> ...` |
| `g1_cli.py` | G1 on M2: what one save and resume cost against model size, through the command line | `python g1_cli.py <work> <steps> <stop> <M cells,...> <checkpoint dirs,...>` |
| `d5_kill9.sh` | D5 on a large model: a slice killed while it writes its state | `d5_kill9.sh <M cells> <steps> <work>` |
| `battery.sh`, `b1_batch.sh` | M2's run of the battery; B1 on one engine, a few containers at a time | `battery.sh <phase> <work>`; `b1_batch.sh <work with slice_harness.py and scripts.txt> [engine]` |

The engines: `basic`, `sse`, `cpu`, `gpu-reference` (all on the CPU) and `gpu`. openEMS's own suite also holds a test of
the run in slices: `python/Tests/Resume_Slices.py` (`run_testsuite.py Resume_Slices`).
