# Test results: checkpoint and resume

How the run in slices was tested, on which hardware, and what came out. The plan and the pass criteria are in
[TESTING.md](TESTING.md) (the ids A1 … H2 below are its tests); this file records what was run. Newest entries at the
end of each section; dates are UTC.

## Machines

| Id | CPU | RAM | GPU | Used for |
|---|---|---|---|---|
| M1 | Intel Core i9-14900K, 32 threads (AVX2 and FMA, no AVX-512) | 96 GB (64 GB visible to WSL2) | NVIDIA GeForce RTX 5080, 16 GB, Blackwell (compute capability 12.0), driver 610.88 | most tests: the CPU engines on the CPU, the GPU engine on the RTX 5080; in F2 a GPU of the scheduler |
| M2 | Intel Core i9-14900K (AVX2, no AVX-512) | | NVIDIA RTX PRO 6000 Blackwell, 96 GB, driver 595.99.02 | E1, E2, and an independent run of the battery with its own extras: A2, A4 and A5, B1 on every engine of the last build, B3 to B5, C1 on the GPU, D4, D5, G1 to G3; F2's scheduler and most of its slices |
| M3 | | | NVIDIA GeForce RTX 5090, 32 GB, Blackwell | F2: a GPU of the scheduler |

## Software

- Windows 11, WSL2 (kernel 6.18.58.1), Docker 29.9.3; every build and test in a throwaway container.
- Image: `nvidia/cuda:13.2.0-devel-ubuntu24.04`, CUDA 13.2 (nvcc V13.2.51), HIP headers of ROCm 7.2.4, the GPU engine built
  as HIP on CUDA for sm_120 (`-DOPENEMS_HIP_AS_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=120`), Python 3.12.3, CSXCAD and fparser
  at their master of 2026-12-02 (build 16: CSXCAD `ff72b26` of 2026-12-18; build 17: `ce729a6` of 2026-12-26). The Dockerfile: the build of the fork's working tree with `-DOPENEMS_BUILD_TESTS=ON`.
- Octave 8.4.0 (Ubuntu 24.04's `octave` and `octave-dev`) in a layer on the dev image, for A5 and H2.
- Builds: base is upstream's master as forked (`c4f1f50`, v0.37.0-88-gc4f1f50), unchanged. The fork's builds during
  its development are numbered in order: build 1 (the CPU engines), 2 (the GPU engine), 3 (the probe files on resume,
  D6/D7), 4 (the first review's fixes, resumable time-domain dumps), 5 (E1 and M2's first battery), 6 to 9 (the fixes the
  tests found, each named where it was found), 10 (the final review's fixes), 11, 12 (the code as vetted by A1-A4 and
  E2) and 13 (the Matlab layer and the header's colours, H2). Build 13's code is the first release's code,
  fork-v0.37.0-88-gc4f1f50: only the documents and test tools changed after it. Build 14 is build 13's code merged
  with upstream's `39529db`, which changes no C++: the code of fork-v0.37.0-91-g39529db. Build 15 is build 14 merged
  with upstream's nine commits up to `6890c3a`, with the SYCL backend's state added; build 16 is build 15 merged with
  upstream's two commits up to `37022fc`: the code of fork-v0.37.0-102-g37022fc. Build 17 is build 16 merged with
  upstream's 25 commits up to `dcb4af7`, and a slice whose fields overflowed saves no state: the code of
  fork-v0.37.0-127-gdcb4af7. Build 18 is build 17 merged with upstream's 34 commits up to `ee3722d`: the code of
  fork-v0.37.0-161-gee3722d.

## Engines and where they ran

| Engine (`--engine=`) | Runs on |
|---|---|
| `basic`, `sse` (the default), `cpu` | M1's CPU |
| `gpu-reference` (the GPU engine's code on the reference backend) | M1's CPU |
| `gpu` (HIP on CUDA) | M1's RTX 5080, M2's RTX PRO 6000 |

## Results

### B1 in part: a small board on every engine (fork/tools/resume_test.py)

The board: 53,792 cells, PML_8 on all sides, FR-4 with loss, conducting sheets (copper), a lumped port, a lumped series
L-R and a lumped series C-R, an NF2FF box (12 frequency-domain dumps) and a frequency-domain current dump. 4000 timesteps
(no end criteria), unbroken against three slices (stopped at 1500 and 3000), each slice a process of its own.

| Date | Build | Engine | Hardware | Result |
|---|---|---|---|---|
| 12-02 | build 1 | basic, sse, cpu | M1 CPU | pass: probe files and all 13 FD dumps equal bit for bit; exit codes 3, 3, 0 |
| 12-02 | build 2 | gpu-reference | M1 CPU | pass, bit for bit |
| 12-02 | build 2 | gpu | M1 RTX 5080 | pass, bit for bit (the NF2FF sums on the device) |
| 12-02 | build 3 | basic, sse, cpu, gpu-reference, gpu | M1 CPU, RTX 5080 | pass, bit for bit |

### C1 in part: negative controls (fork/tools/ckpt.py zeroes one part of the state)

| Date | Build | Engine | Hardware | Part zeroed | Result |
|---|---|---|---|---|---|
| 12-02 | build 1 | sse | M1 CPU | the PML flux; the lumped RLC state; the conducting sheets' ADE; the FD sums; the timestep | each makes the results differ |
| 12-02 | build 1 | sse | M1 CPU | the end criteria's peak energy | no effect: this board runs a fixed number of steps (explained) |
| 12-02 | build 2 | gpu | M1 RTX 5080 | the device cell state (voltages; currents: the fused PML and the sheets); the RLC rings on the device; the device DFT sums; the fields | each makes the results differ |

### D6 and D7: the probe files on resume (fork/tools/d67_test.py)

| Date | Build | Engine | Hardware | Result |
|---|---|---|---|---|
| 12-02 | build 2 (before the fix) | sse | M1 CPU | fails as expected: a retried slice leaves 348 lines in a probe file where the unbroken run has 254; resumes in an empty folder and with a probe file cut short go on silently |
| 12-02 | build 3 | sse, gpu | M1 CPU, RTX 5080 | pass: the retried slice's files cut back (about 3.4 KB each) and the results equal the unbroken run's; both bad resumes refused with the file and its lengths |

### B1 and C1 with the harness (fork/tools/slice_harness.py)

Each sample script of openEMS runs as it is; each of its simulations is also exported to XML and run by the command
line unbroken and in three slices (at 1/3 and 2/3 of its steps), both with `--exact-endcriteria`, and every output
file is compared bit for bit. With `SLICE_NEGATIVE=1` each part of the state at the first stop is zeroed in turn.

| Date | Build | Engine | Hardware | Script | Result |
|---|---|---|---|---|---|
| 12-02 | build 3 | sse | M1 CPU | python/Tests/LumpedRLC.py: 8 simulations (parallel and series RLC, RL, RC; a 30,000-step run) | pass: all 8 equal bit for bit; the script's own checks against the closed-form answers pass |
| 12-02 | build 3 | sse | M1 CPU | the same, negative controls: 9 to 28 parts per simulation | every part changes the results except: the elapsed time (exact end criteria), RLC ring slots written before they are read at that step, the end criteria's step list past its one step, and the peak energy before the energy peaks (all explained; the peak energy is now also zeroed at the second stop) |
| 12-02 | build 3 | sse | M1 CPU | the same, the peak energy also zeroed at the second stop | it changes the results in 4 of the 8 simulations: the end criteria's peak energy is restored and used; in the other 4 the energy hasn't peaked by 2/3 either |
| 12-02 | build 3 | sse | M1 CPU | every script of python/Tests, Examples and Tutorials: 121 simulations | 48 pass bit for bit; 47 refused (time-domain field dumps: the NF2FF boxes of the tutorials dump in the time domain by default, so far more common than assumed); **26 fail**: a probe named `et` or `ht` writes into the file of the excitation's dump, which the setup of a resumed slice wrote anew over the probe's lines (a bug, fixed: a resumed run doesn't dump the excitation again); `LumpedRLC.py` not run (a container name taken by the run above). Stopped before the other engines: rerun after the fixes |

### H1: independent review of the whole change (2026-12-02)

A reviewer who hadn't seen the design notes read the diff against `c4f1f50`. No missing state that changes results; no
regression of ordinary runs found. Findings, each fixed (build 4) and tested (build 4, see below):

| # | Finding | Planned fix | Status |
|---|---|---|---|
| 1 | `suseconds_t` doesn't exist on MSVC: libopenEMS wouldn't compile there | the start-time shift in double | fixed, tested |
| 2 | Windows' `rename()` fails when the target exists: only the first state file could be written | `std::filesystem::rename` | fixed, tested |
| 3 | Loading holds a second copy of the whole state in RAM; the GPU engine also saves host buffers it never uses, and FD dumps save zero host sums when the device keeps them | check the checksums while streaming, then read each part into its place; skip the unused buffers | fixed, tested |
| 4 | A resumed run's first batch isn't limited to the remaining timesteps: a stop just before the end overshoots the limit | clamp the first step after the resume | fixed, tested |
| 5 | Exit code 3 is also a setup error; `Run()`'s True/False mixes with the setup's error codes | `Run()` returns as upstream; a stopped run is told by `Stopped()` and its own exit code | fixed, tested |
| 6 | The state file's close isn't checked and there's no fsync; an exception while saving leaves the `.tmp` | check the close, sync before the rename, clean up on exceptions | fixed, tested |
| 7 | The Windows HIP plugin calls `StateList` functions that aren't exported | export them | fixed, tested |
| 8 | The header misses a changed material or lumped element and the CPU kernels' instruction set | a hash of the simulation's XML and the instruction set in the header | fixed, tested |
| 9 | Lesser: the resume flag not reset after an exception; slice options kept between two `Run()` calls of one Python object; `--max-seconds` counts from after the setup | an RAII guard; reset the options per `Run()`; count from the setup's start | fixed, tested |

### F1: a real board

An antenna board's RF model: 4.9 M cells (169 x 283 x 103 lines, smallest cell 0.15 mm), PML_8, FR-4 with loss,
copper as conducting sheets, lumped L and C parts, a lumped port, an NF2FF box and current dumps of both copper sides.
Two runs (the antenna alone, and with its matching network), each unbroken and in slices by `--max-seconds`, each slice a
process of its own, both with `--exact-endcriteria` (-40 dB).

| Date | Build | Engine | Hardware | Run | Result |
|---|---|---|---|---|---|
| 12-02 | build 3 | gpu | M1 RTX 5080 | A: 80,316 steps, 3 slices of 15 s | pass: the same stopping step; all 19 output files equal bit for bit (probes, current dumps, NF2FF dumps and nf2ff.h5); S11 over 1002 frequencies, Z and radiation efficiency at f0 the same |
| 12-02 | build 3 | gpu | M1 RTX 5080 | B: 758,336 steps, 8 slices of 60 s | pass: the same, all 19 files equal bit for bit |

Cost seen on the way (G1 measures it properly): the state file is 180-182 MB for 4.9 M cells; a 60 s slice took about 83 s
from its start to its exit (building the model in Python, openEMS's setup, the GPU engine's trials, the state's load and
save), so slices of 60 s took 633 s for a run of 447 s unbroken.

### The review's fixes, tested (build 4, 12-02)

| Test | Engine | Hardware | Result |
|---|---|---|---|
| resume_test.py, stops 1500 and 3000 | basic, sse, cpu, gpu-reference, gpu | M1 CPU, RTX 5080 | pass, bit for bit |
| stops near the ends (review #4): after 1 step, at 3990 and 3999 of 4000 | sse, gpu | M1 CPU, RTX 5080 | pass |
| control for #4: 4005 steps, stops at 4001 and 4003 (the first resumed batch would run past the end) | sse | M1 CPU | before the fix (build 3): fails, a probe line too many (255 against 254); with it: pass. (Stops in a 4000-step run can't show it: 4000 is a multiple of the probes' interval) |
| D6 and D7 again | sse, gpu | M1 CPU, RTX 5080 | pass |
| B7, review #9: one Python object runs a slice, resumes without `stop_at`, then runs another simulation without `resume` | sse, gpu | M1 CPU, RTX 5080 | pass: only the first stops, both results equal the unbroken run's |
| the command line's exit code 75 (the harness on LumpedRLC.py's 8 simulations) | sse | M1 CPU | pass |
| time-domain dumps (the harness): FieldProbes.py, Material_Table.py (5 simulations), Tutorials/Simple_Patch_Antenna.py (an NF2FF box in the time domain) | sse | M1 CPU | pass, all 7 bit for bit (refused before) |

### A test in upstream's suite (python/Tests/Resume_Slices.py)

A board with PML, lossy FR-4, conducting sheets, a lumped port, L and C, a time-domain NF2FF box and a frequency-domain
dump; 3005 timesteps (the last slice ends between two probe samples), unbroken against slices stopped at 1, 1001, 2003
and 3002, each a process of its own; every output file bit for bit. Run by `run_testsuite.py` like upstream's tests.

| Date | Build | Engine | Hardware | Result |
|---|---|---|---|---|
| 12-02 | build 4 | sse, gpu | M1 CPU, RTX 5080 | pass (3.5 s and 3.9 s); `test_sim_scripts.py`, which checks every script's simulation folder and viewer, passes with it |

### E1: stop on one GPU, resume on another

Both machines built the same commit (build 5) with fork/tools/Dockerfile.dev, and ran
resume_test.py's board on the GPU engine (default variant): unbroken, and a slice stopped at 1500 (a state of 2,740,420
bytes on both). Each machine's folders went to the other, which resumed the state, stopped at 3000
and finished.

| Date | State saved on | Resumed on | Result |
|---|---|---|---|
| 12-02 | M1 RTX 5080 | M2 RTX PRO 6000 | pass: equal bit for bit (17 files) to the unbroken runs of both machines |
| 12-02 | M2 RTX PRO 6000 | M1 RTX 5080 | pass: the same |
| 12-02 | (no slices) M2 unbroken | against M1 unbroken | equal bit for bit: the two cards compute the same results |

The version is part of the state's header: builds of different commits refuse each other's states, so a slice must
resume on a build of the same commit (the GitHub copy needs upstream's tags for `git describe`, see the tools' README).

### E2: the CPU engines' states across machines (12-02)

As E1, on the CPU engines: both machines built build 12 and ran resume_test.py's board unbroken
and stopped at 1500 on sse, cpu and basic; each machine's folders went to the other, which
resumed them, stopped at 3000 and finished. M2's CPU is the same model as M1's (i9-14900K, AVX2, no AVX-512): the cpu
engine's instruction set matched and nothing was refused. A state of another instruction set is refused by design,
naming it (B6).

| Date | State saved on | Resumed on | Result |
|---|---|---|---|
| 12-02 | M1 | M2 | pass on sse, cpu and basic: equal bit for bit (17 files) to the unbroken runs of both machines |
| 12-02 | M2 | M1 | pass: the same |
| 12-02 | (no slices) M1 unbroken | against M2 unbroken | equal bit for bit on all three engines |

### B1 complete (build 4 with the excitation and time-domain fixes, 12-02)

Every simulation of every script of python/Tests, python/Examples and python/Tutorials (python/Tests only on the cpu,
basic and gpu-reference engines; `Engine_Compare.py`, which picks its own engines, on sse), unbroken against three
slices, by fork/tools/b1_run.sh under fork/tools/orchestrate.sh:

| Engine | Hardware | Simulations | Result |
|---|---|---|---|
| sse | M1 CPU | 130 | all equal bit for bit |
| gpu | M1 RTX 5080 | 78 | all equal bit for bit |
| cpu | M1 CPU | 57 | all equal bit for bit |
| basic | M1 CPU | 57 | all equal bit for bit |
| gpu-reference | M1 CPU | 57 | all equal bit for bit |

379 simulations, none refused, none failed. They hold Lorentz, Drude and Debye materials, conducting sheets, steady-state
detection, plane waves (TFSF), cylindrical meshes and their sub-grids, SAR, Mur and local absorbers, PML, lumped RLC,
field probes, mode matching, NF2FF boxes, time- and frequency-domain dumps. (C1 on M2 later found one script's
comparison vacuous: `Tests/CPU_CellModel.py` runs 10 steps, too few for any state to reach its outputs.)

### B1 again on the last build (build 13, M2, 12-02)

The same runs on M2 with fork/tools/slice_harness.py, each script in a container of its own
(8 CPUs, 12 GB, a 90-minute limit), three at a time; python/Tests only on cpu, basic and gpu-reference, as before:

| Engine | Hardware | Simulations | Result | Time |
|---|---|---|---|---|
| gpu | M2 RTX PRO 6000 | 79 | all equal bit for bit (1,587,970 timesteps) | about 4 min |
| sse | M2 CPU | 131 (45 scripts, `Engine_Compare.py`'s 52 included) | all equal bit for bit (1,845,870 timesteps) | 66 min (MRI_Loop_Coil alone 50 min) |
| cpu | M2 CPU | 58 | all equal bit for bit (1,364,066 timesteps) | 3 min |
| basic | M2 CPU | 58 | all equal bit for bit | 8 min |
| gpu-reference | M2 CPU | 58 | all equal bit for bit | 22 min |

384 simulations on the last build, none refused, none failed, every script exits 0. (Three of each CPU engine's
runs are `CPU_CellModel.py`'s, which picks the cpu engine itself.)

### `--max-seconds` shorter than a slice's setup (found on M2, fixed in build 7)

Counting `--max-seconds` from the setup's start (the review's fix #9) let a slice whose setup took longer than the limit
stop at the step it started from, every time: a scheduler re-queuing exit 75 would loop forever. Fix: the limit is
checked only after the slice's first batch, so every slice makes progress; a slice whose setup alone took the limit
says so. fork/tools/progress_test.py:

| Build | Engine | `--max-seconds` | Result |
|---|---|---|---|
| build 6 (before) | sse | 0.001 | fails as expected: 4 slices all stopped at timestep 0 |
| build 7 | sse, gpu | 0.001 | pass: 251 slices of one batch (16 steps) each, the run finished, equal bit for bit |
| build 7 | sse | 0.3 | pass: 10 slices, equal bit for bit |

### B2, B6, D3, D8, D9 (fork/tools/small_tests.py, resume_test.py; 12-02)

| Test | Engine | Hardware | Result |
|---|---|---|---|
| B2: stops at the excitation's peak (413) and on a probe's sample step (1600) | sse, gpu | M1 | pass, bit for bit |
| B2: a stop every 50 steps, 80 slices | sse, gpu | M1 | pass, bit for bit |
| B6: the thread count 1, 8, 3 in the three slices | sse, cpu | M1 CPU | pass, bit for bit |
| B6: the CPU engine's fast axis or instruction set changed between slices | cpu | M1 CPU | refused by the header (layout `NIJK avx2` against `NJKI avx2`, `avx2` against `generic`), as designed |
| D3: the state file cut short, a byte flipped, bytes appended, another simulation's state, not a state file | sse | M1 CPU | build 7: refused with the right reason, **but the FD dumps were already opened** (the parts' checksums were read after the processings' setup). build 8: the whole file (header, every part's checksum, nothing after the end) is checked before any file is opened: refused, the folder untouched (content and modification time) |
| D8: an `ABORT` file in a resumed slice | sse | M1 CPU | pass: an abort as upstream (results written, exit 0), the state file unchanged |
| D9: `cleanup` with `resume`; `setup_only`; a refused resume | sse | M1 CPU | pass: `ValueError`; `Run()` 0 and `Stopped()` false; a `RuntimeError` with the reason |

build 8 passes besides: D1, resume_test.py on all five engines, D6 and D7 on sse and gpu, and the
251-slice progress test. A resumed slice now reads its state file three times (the whole file's check, the parts'
check against the run, the load): about 2.4 s each per 5 GB (M2), against a setup of 30 s at 200 M cells.

### Timing on M2 (build 5; 12-02)

| Test | Model | Result |
|---|---|---|
| B3: `--max-seconds` 60 s | 50 M cells, 70,000 steps, exact end criteria; unbroken 131.8 s (setup 8.6 s) | 3 slices, 154.1 s in all (+17%); each stopped 1.46 s past the limit at the save (the 1.4 GB save), 1.64 s at its exit; bit for bit |
| B3: 15 s | the same | 22 slices, 364 s (+176%: the setup each slice repeats); 1.4-1.6 s past the limit; bit for bit |
| B3: 5 s | the same | stuck at timestep 0 (the setup is longer than the limit): the bug fixed in build 7 |
| B4(a): default end criteria | 1 M-cell PEC box, lossy fill, -50 dB; unbroken stopped at 6,911,712 (-50.03 dB) | 12 slices of 20 s stopped at 7,086,096 (-50.82 dB): 1.3 progress-report spacings later; a resumed slice evaluated the end criteria only at its first report, 4 s in (fixed in build 9: at its first batch) |
| B4(b): exact end criteria | a box decaying faster | the same stopping step, 1,732,032 (-50.01 dB), bit for bit |
| G3: 81 slices of 5 s | 10 M cells, 1,000,000 steps | bit for bit; per slice 5.35-5.48 s, setup 1.2-1.6 s, past the limit 0.26-0.39 s, RSS 551-560 MiB, the first ten as the last ten (nothing grows) |
| G2: memory | 10 M and 1 M-cell boxes, a lossy fill everywhere, gpu | a slice peaked about 110 MiB (10 M) above the unbroken run: see the next section |

### The GPU engine's memory at a save and a load (G2; fixed in build 9)

A device buffer went through a host buffer of its whole size at a save and a load: the GPU engine's fields (12 B per
cell) more at the peak, where the run (not the setup) sets the peak. Now copied by ranges of 8 MiB. fork/tools/mem_test.py
samples the RSS every 10 ms after the setup (the process's whole peak is the setup's on this model, so it can't show it):

| Build | 8 M cells, gpu, M1 RTX 5080: peak after the setup | unbroken | slice 1 (save) | slice 2 (resume, save) | slice 3 (resume) |
|---|---|---|---|---|---|
| build 8 (before) | | 485 MiB | +5 | +89 | +88 |
| build 9 | | 484 MiB | -3 | +0 | +0 |

### Re-tests on build 10 (M2 RTX PRO 6000, and M1; 12-02)

| Test | Result |
|---|---|
| G2 on M2's 10 M-cell lossy-fill box, gpu (where the run sets the peak) | fixed: unbroken 446 MiB, slice 1 445, a resumed slice 446, the last 444 (before: 442/444 against 552-556 for every slice); the 1 M box +7-9 MiB, the 8 MiB copy buffer; all bit for bit |
| `kill -9` mid-stepping with a time-domain HDF5 dump (M2, 200 M cells, a snapshot every 24 steps): killed 8 s and 2 s into a resumed slice | pass: the retry opened the dump, removed the snapshots the killed slice wrote past the state (15 and 4), cut the probes back, and finished bit for bit with the unbroken run (all 66 snapshots) |
| `kill -9` mid-save (M2, a 5.2 GB state, 252 MB of it written) | pass: the state before intact, the retry bit for bit |
| 200 M cells (excited), unbroken against stops at 500 and 1000 (M2) | bit for bit; RSS 8,604 MiB in all |
| A retried slice with time-domain dumps (fork/tools/td_retry_test.py, M1, sse and gpu, build 11): slice 2 ran on to 2003, its state replaced by slice 1's (1001) | pass: the retry says "nf2ff_E_0.h5: 63 timestep(s) after 1001 removed" for each of the 12 dumps (new: M2 asked for it, as the probes say theirs), and all 17 files are bit for bit |

### M2's second batch (12-02)

| Test | Build | Result |
|---|---|---|
| B4(a): the default end criteria, a 1 M-cell lossy box, 12 slices of 20 s against unbroken | build 10 | pass: the sliced run stops 74,928 steps (0.6 of a progress report's spacing) from the unbroken run's stop, its last slice checking at its first batch (on build 5: 1.3 spacings later) |
| B4(b): the exact end criteria, the same box | build 10 | pass: both stop at 6,899,424 (-50.00 dB), bit for bit |
| A1/A2 on the GPU: `run_testsuite.py --unittests --engine=gpu`, base c4f1f50 against the fork | build 10 | the same tests pass on both (37 and 38, the fork's Resume_Slices the one more); Engine_Compare 701.5 s on base, 699.3 s on the fork: its long GPU time is upstream's (another process and two short jobs shared the card) |
| C1 on the GPU engine: 19 of 25 python/Tests scripts (stopped to free the card), 47 simulations, 688 parts zeroed | build 5 | every part without effect explained: scratch within a half step (Debye `ade`, RLC ring slots), refilled within two periods (the steady-state records), unused (`FD_SampleCount`), a step list past its one step (`PS_pos`), the exact-end-criteria flag in runs that end at their step limit (all 16 checked); `CPU_CellModel.py` (10 steps) vacuous |

### C1 complete: negative controls on the CPU engines (M1, 12-02)

Each simulation of the python/Tests scripts (fork/tools/slice_harness.py, `SLICE_NEGATIVE=1`): each part of the state
at the first stop zeroed in turn, the end criteria's peak energy also at the second stop, resumed to the end and
compared bit for bit with the unbroken run. A part whose loss changes nothing has to be explained.

| Engine | Build | Simulations sliced (all pass) | Negative controls | Parts zeroed |
|---|---|---|---|---|
| sse | build 4 for 14 scripts; build 11 for the 10 not finished there (three of them had run into the old 3600 s limit: a part whose loss keeps a run from decaying runs on to its step limit; now 4x the unbroken run's time, counted as an effect) | 57 | 57 | 1,094 |
| cpu | build 11 | 57 | 57 | 1,061 |
| gpu | build 5, on M2 (above) | 47 | 47 | 688 |

Every part without effect is explained:

- `run/elapsed`, `run/stepping` (every run): wall-clock times. The elapsed time feeds only `--max-seconds` and the
  default end criteria's timed checks, which `--exact-endcriteria` replaces; the stepping time only the speed reported.
- `run/maxE`: the energy hadn't peaked at the first stop. Zeroed at the second stop, it changes the results wherever
  it had.
- `run/exactEndCrit`: runs that end at their step limit. `PS_pos`: a step list already past its one step.
  `FD_SampleCount`: not used by the results (as on M2).
- The lumped RLC's ring slots (`Vd`, `J`) and the Debye material's `volt_ADE`: written before they are read in the step
  after the stop. The steady-state detection's `E_records`: filled again within two periods.
- The PML's `volt_flux` in `Dispersive_Materials.py` run 1 (sse): at the first stop the wave had barely reached that
  PML (6 nonzero values, the largest 2.8e-26). In every other run the PML's flux changes the results.
- The time-domain dumps' `enabled` flag (the CPU engines' runs with time-domain dumps): an artifact of the harness,
  which resumed in a copy of the folder the finished slices left. A disabled dump neither prunes nor writes, and the
  file already held every snapshot. fork/tools/enabled_test.py shows the flag at work. Zeroed in the state at step
  1001 of Resume_Slices.py's model, and resumed in the folder as that stop left it, the 12 time-domain NF2FF dumps
  stop there (1500 differences; sse and gpu). Resumed in the finished folder, nothing differs; the control (nothing
  zeroed) is equal. The harness now resumes its negative controls in a copy of the folder as each stop left it, as a
  retry would. Only a part that keeps something from being written could hide this way, and every other part in
  this list is explained without it.
- `CPU_CellModel.py` (10 steps, 3 simulations): vacuous. Its outputs can't show the state: the fields' loss changes
  nothing (as on M2).

### A3: every sample's outputs, unbroken, base against the fork (M1, 12-02)

Each simulation of the scripts of python/Tests, Examples and Tutorials exported by the fork's harness
(`SLICE_EXPORT=1`), run unbroken by the fork (build 12) and by upstream's base (c4f1f50) on the same XML,
with `--exact-endcriteria`, and every output file compared bit for bit (fork/tools/quiet_phases.sh).

| Engine | Hardware | Scripts | Simulations | Files | Result |
|---|---|---|---|---|---|
| sse | M1 CPU | 41 | 71 | 1,664 | all equal bit for bit |
| gpu | M1 RTX 5080 | 41 | 71 | 1,664 | all equal bit for bit |
| cpu (`CPU_CellModel.py` chooses it) | M1 CPU | 1 | 2 | 4 | equal |

Not covered by this pass: `Engine_Compare.py` (left out: it runs every engine itself), and the later simulations of
`CPU_CellModel.py` and `Material_Table.py`, which read their own run's console output (in this mode the script went
on with the exported run's files instead of running again, and stopped after its first simulation). Those three
followed on build 13, the script also running its simulations (`SLICE_EXPORT=run`):

| Script | Engine | Simulations | Files | Result |
|---|---|---|---|---|
| `CPU_CellModel.py` | cpu | 6 | 12 | all equal bit for bit |
| `Material_Table.py` | sse, gpu | 5 + 5 | 64 | all equal bit for bit |
| `Engine_Compare.py`, run with sse | basic, multithreaded | 26 + 26 | 272 | all equal bit for bit |
| `Engine_Compare.py`, run with gpu | basic, cpu (its reference kernels), gpu (flat and blocked), gpu-reference (flat and blocked) | 26 + 26 + 52 + 52 | 816 | all equal bit for bit |

`Engine_Compare.py` picks its engines' variants through the environment (`OPENEMS_CPU_ISA`, `OPENEMS_CPU_FAST_AXIS`,
`OPENEMS_GPU_TBLOCK`, `OPENEMS_GPU_DUMPS`, ...). The first comparison ran base without them, so base ran other
kernels: the 26 cpu runs (generic kernels against AVX2 with FMA) and 2 gpu runs (the host's DFT against the device's)
differed in the last bits (1e-34 to 1e-9). The harness now keeps each run's `OPENEMS_*` settings beside its XML
(`env.json`) and the other build's run uses them; run so, all 156 are equal. With the first pass: 368 simulations and
4,496 files, base and fork bit for bit (the CPU engine's flat and blocked variants are B1's and C1's: A3 ran the sse
and gpu sets).

### A4: upstream's benchmark, base against the fork (12-02)

`benchmark/bench.py`, both binaries in one container (each loading its own libopenEMS), interleaved, 3 repeats.

| Machine | Build | Engines, sizes | Result |
|---|---|---|---|
| M2 | build 12 | gpu and multithreaded (8 threads), S, M, L: 216 runs | probes identical in all 36 case/engine pairs. gpu: fork/base geometric mean 1.004 over 18 cases (median 1.001, 0.975 to 1.054; the three beyond 2% each within its own run-to-run spread of 7.5 to 19.8%): no slowdown. multithreaded: 0.983, with spreads up to 53% from other load on that machine: inconclusive, see M1 |
| M1 | build 12 | multithreaded (16 threads) and gpu (RTX 5080), S and M: 24 points, 3 repeats each, on a quiet machine (11 min) | probes identical in all 24 points; every point "noise" by bench.py's verdict. multithreaded: fork/base geometric mean 0.995 (median 0.994, 0.975 to 1.018, each within its own spread of 1.1 to 7.5%); gpu: 0.999 (median 1.000, 0.980 to 1.006). The setup takes the same time (0.999 and 1.014). No slowdown beyond the noise, on either engine |

<details><summary>M1's table (bench.py compare)</summary>

```
compare base (A) with fork (B)
  A: openEMS v0.37.0-89-g1e324f6, Intel(R) Core(TM) i9-14900K, 16 cores, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.39, 2026-12-02T20:58:12
  B: openEMS build 12, Intel(R) Core(TM) i9-14900K, 16 cores, Linux-6.18.58.1-microsoft-standard-WSL2-x86_64-with-glibc2.39, 2026-12-02T20:58:12
case           size engine         thr A/B    A MC/s    B MC/s    B/A  spread   change setup B/A  probes
ideal          S    multithreaded    16/16    2996.0    2967.0  0.990    1.1%    noise      0.98  identical
ideal          S    gpu              16/16   14530.7   14620.4  1.006    3.9%    noise      1.34  identical
ideal          M    multithreaded    16/16     754.6     736.0  0.975    3.8%    noise      1.01  identical
ideal          M    gpu              16/16   22297.0   22323.9  1.001    0.6%    noise      0.97  identical
pml            S    multithreaded    16/16     532.4     538.9  1.012    7.5%    noise      1.01  identical
pml            S    gpu              16/16   10254.2   10308.0  1.005    1.1%    noise      1.14  identical
pml            M    multithreaded    16/16     333.2     331.4  0.995    6.6%    noise      1.01  identical
pml            M    gpu              16/16   14339.3   14403.7  1.004    1.5%    noise      0.95  identical
inhomogeneous  S    multithreaded    16/16     568.8     561.9  0.988    7.0%    noise      1.01  identical
inhomogeneous  S    gpu              16/16    8778.1    8834.5  1.006    3.2%    noise      0.99  identical
inhomogeneous  M    multithreaded    16/16     336.8     335.4  0.996    2.1%    noise      0.99  identical
inhomogeneous  M    gpu              16/16   12586.2   12585.8  1.000    1.0%    noise      1.03  identical
dispersive     S    multithreaded    16/16     153.2     153.9  1.005    6.9%    noise      0.99  identical
dispersive     S    gpu              16/16   12656.2   12596.5  0.995    2.6%    noise      0.87  identical
dispersive     M    multithreaded    16/16     127.2     126.2  0.992    3.0%    noise      1.01  identical
dispersive     M    gpu              16/16   15622.9   15627.1  1.000    2.0%    noise      0.94  identical
antenna        S    multithreaded    16/16     380.6     380.8  1.001    3.5%    noise      0.98  identical
antenna        S    gpu              16/16   10366.2   10226.1  0.986    2.0%    noise      0.88  identical
antenna        M    multithreaded    16/16     266.4     271.2  1.018    3.4%    noise      1.00  identical
antenna        M    gpu              16/16   12222.6   12166.0  0.995    0.7%    noise      1.02  identical
cylindrical    S    multithreaded    16/16    2615.0    2576.4  0.985    2.3%    noise      0.98  identical
cylindrical    S    gpu              16/16   12128.5   11890.1  0.980   28.1%    noise      1.10  identical
cylindrical    M    multithreaded    16/16     699.3     691.0  0.988    3.4%    noise      1.02  identical
cylindrical    M    gpu              16/16   14850.3   14904.0  1.004    2.9%    noise      1.02  identical
```

</details>

### G1: what one stop and resume costs (12-02)

The GPU engine on M2's RTX PRO 6000 (build 12): a model of 1 to 200 M cells, 600 steps, stopped at 300 and resumed, the
state on the data NVMe, the system NVMe and a RAM disk, evicted from the page cache before each resume. Every resumed
run equals the unbroken one bit for bit, at every size on every store.

| Cells | State | Save: written, to the exit | Resume: the state read and checked | Setup (every slice) |
|---|---|---|---|---|
| 10 M | 305 MB | 0.27-0.34 s, 0.36-0.41 s | 0.40-0.46 s | 2.3 s |
| 50 M | 1,397 MB | 0.94-1.15 s, 1.12-1.36 s | 1.61-1.88 s | |
| 100 M | 2,720 MB | 1.88-2.25 s, 2.16-2.53 s | 3.15-3.22 s | |
| 200 M | 5,321 MB | 3.58-4.31 s, 3.94-4.74 s | 5.95-6.22 s | 37.5 s |

- The state: about 26.6 bytes per cell (fields, PML and sums of that model).
- Save about 1.2 GB/s and load about 0.9 GB/s, bound by the copies between GPU and host and the checksums: the disk
  hardly matters (RAM saves about 17% faster than NVMe and loads no faster).
- Peak GPU memory is the same unbroken, stopped and resumed (200 M: 8,091 MiB unbroken, 7,959 to 8,091 stopped or
  resumed): a save or a load adds none.
- The setup dominates: about 0.19 s per million cells. At 200 M cells a slice spends about 49 s on its setup, load and
  save; with slices of 10 minutes that is 8%.

On M1 (build 13; fork/tools/g1_test.py): the same kind of model, a closed box with a lossy fill (about 24 bytes
per cell), unbroken against stopped at half and resumed, the state on the NVMe behind WSL2, in the page cache (not
evicted). "Overhead" is what the second process adds: both slices' wall time less the unbroken run's.

| Engine | Cells | State | Save | Resume | Setup | Overhead | Bit for bit |
|---|---|---|---|---|---|---|---|
| gpu (RTX 5080) | 1 M | 25 MB | 0.03 s | 0.02 s | 0.35 s | 0.55 s | yes |
| gpu | 10 M | 242 MB | 0.17 s | 0.13 s | 1.28 s | 1.47 s | yes |
| gpu | 50 M | 1,206 MB | 0.87 s | 0.65 s | 5.81 s | 8.28 s | yes |
| gpu | 100 M | 2,413 MB | 1.50 s | 1.57 s | 12.1 s | 14.8 s | yes |
| sse (i9-14900K) | 1 M | 26 MB | 0.02 s | 0.02 s | 0.14 s | 0.15 s | yes |
| sse | 10 M | 242 MB | 0.16 s | 0.12 s | 1.35 s | 2.55 s | yes |
| sse | 50 M | 1,216 MB | 0.73 s | 0.59 s | 6.57 s | 9.34 s | yes |

The overhead of a slice is its setup plus the save and the resume (100 M cells on the GPU: 12.1 + 1.5 + 1.6 s); the
setup, about 0.12 s per million cells here, is most of it. To keep it under 5%, a slice should run about 20 times its
overhead: 5 minutes at 100 M cells.

### The final review (C2 and a second review of the whole diff, 12-02)

C2 (the code audit of every class written during the time loop, against the state): nothing missing that changes the
results; what isn't saved is scratch within a half step, rebuilt by the setup, or speed only. The second review's
findings, fixed in build 9 and tested there (fork/tools/misc_test.py and the runs named):

| Finding | Fix | Test |
|---|---|---|
| Time-domain HDF5 dumps stay open, unflushed, through a slice: a killed slice could leave a file the retry can't open; a failed delete when pruning counted as done | in a sliced run each dataset is flushed when written; the file closed before the save; a failed delete refuses the resume | the harness on FieldProbes.py and Simple_Patch_Antenna.py (time-domain dumps), sse and gpu: pass |
| Whether the FD sums are kept on the GPU or on the host depends on its free memory: the other place refused unclearly | the refusal says so (no conversion between the two) | |
| `Stopped()` kept the value of the run before a failed setup | reset at the setup | pass |
| A time-domain dump that disabled itself (a failed write) blocked every later resume | its enabled flag in the state | |
| `--stop-at` at or before the resumed step: exit 75 with no progress, again and again | an error ("nothing to run") | pass |
| Python passed `None` on as a value (`--resume=None`) | an option given as `None` is not given | pass |
| The header lacked the GPU backend, the exact end criteria and the legacy HDF5 option | in it (the backend's kind, not the device: a state goes from one GPU to another) | pass |

Known edges, not fixed: a refusal that only the run's part list shows (the FD sums kept in the other place) comes after
the processings opened their files; in a cylindrical multigrid, `--stop-at` adds a batch end an unbroken run doesn't have,
which only a steady-state probe inside the sub-grid's radius could see.

build 9 also passes: small_tests.py 13/13, D1, resume_test.py on all five engines, D6/D7 on sse and gpu, the 251-slice
progress test on gpu, Resume_Slices on sse and gpu.

### C1 on the end criteria (M2, 12-02)

On python/Tests/Coaxial_Resonator.py: in its run that ends by the end criteria (-50 dB at 271,410 steps) zeroing the
peak energy or the exact-end-criteria flag changes the results (only the elapsed time doesn't); in its run that ends
at its step limit (400,000) they don't, as expected. So both are restored and used.

### An independent run on M2

A second tester ran the plan on M2 from a clone of the repository, judging the results before reading this file: every
test of its brief passed (upstream's suite with Resume_Slices on sse and gpu, resume_test.py on all five engines, D6,
D7, B7, the harness on four large samples, E1 both ways), and its own extras passed too: GPU variants mixed per slice,
the run folder moved between slices, 50 M and 200 M cells bit for bit, `kill -9` while a 5 GB state was being written,
a full disk while saving. G1 there: the state is about 26 B per cell; saving or loading 5 GB takes about 2.4 s; the
setup a slice repeats takes 30 s at 200 M cells (the operator, built on the CPU); a resumed slice's memory peak equals
the unbroken run's (8,602 and 8,603 MiB at 200 M cells). Its findings, each fixed:

| Finding | Fix | Test (build 6, 12-02) |
|---|---|---|
| A refused resume rewrote the mesh of the 13 frequency-domain HDF5 dumps (3 bytes each): "no output file touched" failed | the state's header is checked before any processing opens its file (`Checkpoint::CheckHeader()`) | fork/tools/d1_test.py, a material changed and another engine: refused, no file of the folder changed (content and time); before the fix (build 4) the same test changes the 13 files |
| A changed model was refused as "simulation <hash> vs <hash>" | the simulation's XML itself in the header: the refusal quotes the first line that differs | the same test: it quotes `<Property Epsilon="4.400000e+00...` against `4.500000e+00` (the XML holds 7 significant digits) |
| FORK.md said a resume holds the state twice in memory | stale since the review's fix #3: FORK.md corrected with M2's measurement | |
| A finished run left a half-written `.tmp` of a save that died | removed at the end of a sliced or resumed run; the last state file stays on purpose (a retry of the last slice resumes from it), and the run says so | the same test |
| A sliced run's "Time for N iterations" counted its saves and loads | the stepping time of every slice, in the state, is the run's time | 4000 steps: 3.25 s unbroken, 3.57 s in three slices |

### A1: upstream's own tests (base `c4f1f50` against the fork `build 2`)

| Date | Test | base | fork |
|---|---|---|---|
| 12-02 | `ctest` (C++ unit tests) | 3 of 3 pass | 3 of 3 pass |
| 12-02 | Python unit tests | 320 OK (1 skipped) | 320 OK (1 skipped) |
| 12-02 | `run_testsuite.py`, 25 full simulations with closed-form checks (sse) | 25 pass | 24 pass; `Engine_Compare` cut off at its 1800 s limit (914 s on base), run while the harness loaded the machine: to be run again on a quiet machine |
| 12-02 | `run_testsuite.py --unittests` (sse) again on a quiet M1, base against build 12 | 37 pass in 183.9 s; `Engine_Compare` 38.3 s | 38 pass in 184.5 s (its `Resume_Slices` the one more); `Engine_Compare` 37.7 s. The timeout above was the load |
| 12-02 | the same on build 13, while A3 ran | | 39 pass (`Resume_Slices` and the new `test_resume`) |
| 12-02 | A2: `run_testsuite.py --unittests --engine=cpu` on a quiet M1, base against build 13 | 37 pass in 165.4 s | 39 pass in 166.9 s |
| 12-02 | A2: the same with `--engine=basic` | 37 pass in 236.8 s | 39 pass in 233.2 s |
| 12-02 | A2: the same with `--engine=gpu-reference` (the GPU engine's reference backend, on the CPU) | 37 pass in 2,938.8 s | 39 pass in 3,001.1 s |
| 12-02 | A5: upstream's Matlab/Octave suite (M2, CPU, Octave 8.4.0; the fork at build 12) | 10 groups, 48 checks pass (47.1 s) | the same 10 groups and 48 checks pass (47.9 s); every check line equal, values included |
| 12-02 | A5 again on build 13 (M2) | | 11 groups pass: base's 48 check lines unchanged, and the 14 of the new `resume_slices` |

Upstream's Octave suite, on base as on the fork: `setup()` needs openEMS's and CSXCAD's `matlab` folders on the path
first (`addpath`). It calls `isOctave` before it compiles the HDF5 helpers.

### H2: upstream's house rules (AGENTS.md; 12-02)

| Rule | Result |
|---|---|
| no trailing whitespace (`git diff --check` of c4f1f50 against the fork) | none |
| no allocation, branching or virtual calls added to the update loops | none: no kernel, cell model or engine/extension update function changed; the state is gathered outside the time loop, and the run loop checks a stop once per batch |
| no new dependency | none: CRC32 is zlib's, already a dependency (compressed VTK) |
| a CHANGELOG entry under `Unreleased` | there, for Python and now Matlab |
| no build output or results committed | none |
| a user-visible feature in C++, Python and Matlab | **Matlab was missing**: `RunOpenEMS` raised an error on a stopped slice (exit code 75), and with a log file shown on screen (through `tee`) it couldn't see the exit code at all. Fixed in build 13: it returns `stopped`, the exit code taken from a file when piped |
| focused tests: `python/Tests/test_*.py` for Python, `TESTSUITE/` for Matlab | added: `test_resume.py` (6 tests of Run's slicing options and `Stopped()`), `TESTSUITE/combinedtests/resume_slices.m` (slices through `RunOpenEMS`, every file equal). Both compare exactly, not within a tolerance: the claim is bit for bit, and they say so |

The new Python tests found a bug: the header held the simulation's XML with CSXCAD's display colours, random for a
property without one. A fresh process repeats the same ones (so every test so far, each slice a process, passed),
but a model built again in the same process gets others, and its resume was refused over a colour. Fixed in
build 13: the header leaves the colours out.

Tested on build 13 (M1): `test_resume.py` 6 of 6 (on build 12 the two tests that build the model again fail: the
control); Octave's suite (Octave 8.4.0, in a container) 11 of 11, `resume_slices` with them, both silent (the exit code
seen) and on its own (through `tee`); with upstream's `RunOpenEMS` the test can't run (it returns nothing); D1/D2
(`d1_test.py`) still refuse a changed material and another engine, naming each, every file untouched;
resume_test.py's board on all five engines; `run_testsuite.py --unittests` (sse) 39 of 39.

### F2: a run as a chain of a GPU scheduler's jobs (12-03)

Each slice is a job of a GPU scheduler with a RunPod-style job API (a job carries its input files and returns the files it
made or changed), on a worker built from build 13's code. A stopped slice comes back as a completed job with exit code
75, and the next slice is sent. Every job is a process of its own, with `--exact-endcriteria`. The run's folder goes
from one slice to the next in one of two ways:

- **in the job**: each job carries the whole folder, the state included, in its input and its output;
- **on the GPU's machine**: the folder stays on the machine of the run's first slice, and every later slice runs there;
  the first job carries the model, and each job returns only the files the client asks for.

Two models: a box of 5 M cells, 700,000 timesteps, its end criteria at 1e-30 so that every run takes all its steps,
each job running the command line; and F1's board, run B (4.98 M cells, 758,336 timesteps), each job building the
model in Python and running it through the bindings (`Run(max_seconds=…, resume=…)`, `Stopped()`).

| Model | Folder | GPU | Slices (exit codes) | Job time per slice | GPU memory | Result |
|---|---|---|---|---|---|---|
| box | | M2 RTX PRO 6000 | unbroken (0) | 240.8 s | 694 MiB | the reference |
| box | in the job | M2 RTX PRO 6000 | 3 of 60 s (75, 75, 0) | 60.2, 60.2, 10.3 s | 694 MiB each | **pass**: bit for bit |
| box, slice 2 cancelled after 20 s and sent again | in the job | M2 RTX PRO 6000 | 3 of 60 s (75, 75, 0) | 60.2, 60.2, 1.7 s | 694 MiB each | **pass**: bit for bit |
| box | in the job | M3 RTX 5090 and M1 RTX 5080, in turn | 4 of 30 s (75, 75, 75, 0) | 30.1, 30.3, 30.1, 27.8 s | 642 MiB (5090), 401 MiB (5080) | **pass**: bit for bit with the unbroken run on the PRO 6000 |
| box | on the machine | M2 RTX PRO 6000 | 2 of 60 s (75, 0) | 60.3, 31.6 s | 694 MiB | **pass**: bit for bit |
| box | on the machine | M1 RTX 5080 | 6 of 30 s (75 five times, 0) | 30.3-30.4 s, 10.6 s | 401 MiB | **pass**: bit for bit |
| box | on the machine | M3 RTX 5090 | 2 of 60 s (75, 0) | 60.2, 31.5 s | 642 MiB | **pass**: bit for bit |
| box, slice 2 cancelled after 20 s and sent again | on the machine | M2 RTX PRO 6000 | 2 of 60 s (75, 0) and the cancelled one | 60.2, 30.8 s | 694 MiB | **pass**: bit for bit |
| a box of 50 M cells | on the machine | M2 RTX PRO 6000 | 4 of 60 s (75, 75, 75, 0) | 61.3, 61.8, 61.8, 37.3 s | 1,902 MiB, as unbroken | **pass**: bit for bit |
| run B | | M2 RTX PRO 6000 | unbroken (0) | 208.7 s | 788 MiB | the reference |
| run B | in the job | M2 RTX PRO 6000 | 5 of 60 s (75 four times, 0) | 60.5-60.6 s, 28.9 s | 788 MiB each | **pass**: the same stopping step; all 19 output files bit for bit |
| run B | on the machine | M3 RTX 5090 | 4 of 60 s (75, 75, 75, 0) | 60.4, 60.4, 60.4, 39.6 s | 736 MiB | **pass**: all 19 files bit for bit with the unbroken job on the PRO 6000; its analysis (S11, impedance and radiation efficiency at f0) ran in the last slice |

- **Every slice ended within about one save of its limit:** at most 60.6 s for 60 s at 5 M cells, 61.8 s at 50 M cells
  (a 1.2 GB save), 30.4 s for 30 s; the job's setup included.
- **A slice's GPU memory equals the unbroken run's,** as in G2.
- **Carrying the state:** 122 MB for the box, 174 MB for run B, 1.2 GB at 50 M cells.
  - In the job, as base64 in JSON: 164-236 MB each way per slice, which added 7-18 s per slice, and 24-33 s
    for run B sent from another machine: 399 s from its first slice sent to its last result, against 211 s unbroken.
  - On the machine: 0.8-2.8 s per slice; run B took 225 s from its first slice sent to its last result.
- **50 M cells:** 192.7 s unbroken against 222.2 s of job time in four slices, so 29.5 s for three saves, loads and setups.
- **Python's `Run()` changes into the simulation folder and stays there** (upstream's behaviour): a relative path given
  to it is wrong afterwards, so a job that analyses its results after `Run()` should hold the folder's absolute path.
- The times are not a speed comparison between GPUs: some runs shared a GPU with others. Bit for bit was not affected.

### Found by the tests and fixed (not in the review)

- A probe named `et` or `ht` shares its file with the excitation's dump, which every setup wrote anew: a resumed slice wiped
  the probe's lines (B1). A resumed run doesn't dump the excitation again (the same in every slice).
- Time-domain field dumps were refused in sliced runs, and they are common (B1). Now resumable: a resumed run goes on in
  the dump's HDF5 file; the state records how many timesteps each dump wrote; on resume the timesteps a slice wrote after
  the save it resumed from are removed, and a dump with fewer than the state says is refused. (VTK dumps are a file per
  timestep, rewritten by the slice that reaches it.)
- Matlab's `RunOpenEMS` raised an error on a stopped slice (H2). It returns `stopped`.
- A model built again in the same process was refused over CSXCAD's random display colours (H2's new tests). The
  header leaves them out.

### The second release: build 14 (fork-v0.37.0-91-g39529db, M1, 12-09)

Build 13 merged with upstream's three commits since `c4f1f50`: the Python module refuses CSXCAD's self-contained
package (the wheel on PyPI), matplotlib no longer comes with it, and upstream's CI installs Cython 3 where a
distribution ships an older one. None of them changes the C++ or any part of the state a run saves, so the tests
repeat A1 and B1's small board rather than the whole battery.

| Test | Result |
|---|---|
| A1: `ctest` | 3 of 3 pass |
| A1: the Python unit tests | 326 OK, 1 skipped: upstream's 320 and the 6 of `test_resume.py` |
| A1: `run_testsuite.py --unittests --engine=sse` | 39 pass, as on build 13 (`Resume_Slices` and `test_resume` included) |
| B1's small board (fork/tools/resume_test.py): unbroken against slices | equal bit for bit on `sse`, `cpu` and `gpu` (M1's RTX 5080) |
| upstream's new check: the Python module next to a self-contained CSXCAD | refused, with upstream's message |

### The third release: builds 15 and 16 (fork-v0.37.0-102-g37022fc, M1, 12-11 and 12-19)

Build 15 (12-11): build 14 merged with upstream's nine commits up to `6890c3a`: the SYCL backend for Intel GPUs (with
its fixes and CI), the memory check flag moved into openEMS's global settings (the one conflict, beside this fork's
members in openems.cpp/.h), the conducting sheet's fallback to PEC reported once, and nf2ff's changes (a
post-processing tool, no run state). The state review: the SYCL backend holds the HIP backend's device state under the
same names, so it takes the HIP backend's `GetState()` and `DeviceUpload()`; nothing else changes the state. The SYCL
build: fork/tools/Dockerfile.sycl (Intel's icpx 2026.2), its kernels on the OpenCL CPU device of M1's i9-14900K; no
Intel GPU here.

| Test | Result |
|---|---|
| A1: `ctest` | 3 of 3 pass |
| A1: the Python unit tests | 326 OK, 1 skipped |
| A1: `run_testsuite.py --unittests --engine=sse` | 39 pass in 195 s |
| B1's small board (fork/tools/resume_test.py): unbroken against slices | equal bit for bit on `basic`, `sse`, `cpu`, `gpu-reference` and `gpu` (M1's RTX 5080) |
| upstream's `Engine_Compare` on `gpu` (M1's RTX 5080) | pass in 1297 s; HIP on the cell model 1.1e-07 from the reference backend |
| B1's small board on SYCL (`gpu`, the OpenCL CPU device; "backend: SYCL (Intel(R) Core(TM) i9-14900K)") | equal bit for bit (3 slices, 2.7 MB state) |
| C1 on SYCL (fork/tools/neg_test.py): `device/volt`, `device/curr`, `device/cell_state` (2 parts), `device/field_dft` (12 parts) zeroed at the stop | each differs from the unbroken run |
| upstream's `Engine_Compare` on SYCL, as its CI runs it | pass in 3020 s: 26 SYCL comparisons, at most 3.6e-06 of the peak value (on the cell model up to 1.5e-07) from the reference backend |

Build 16 (12-19): build 15 merged with upstream's two commits up to `37022fc`: a conducting sheet gets the sheet model
only when it lies flat in a mesh plane (a curved or tilted one falls back to PEC), which needs CSXCAD's new
`GetBoundBoxDimension()` (CSXCAD `ff72b26`), and a test's absorber limit. Neither changes the state a run saves. The
board of B1's small test has a conducting sheet on top, so its runs cover the change.

| Test | Result |
|---|---|
| A1: `ctest` | 3 of 3 pass |
| A1: the Python unit tests | 327 run, OK (1 skipped): upstream's new conducting-sheet test included |
| A1: `run_testsuite.py --unittests --engine=sse` | 39 pass in 178 s |
| B1's small board (fork/tools/resume_test.py): unbroken against slices | equal bit for bit on `basic`, `sse`, `cpu`, `gpu-reference` and `gpu` (M1's RTX 5080) |

### The fourth release: build 17 (fork-v0.37.0-127-gdcb4af7, M1, 12-26)

Build 16 merged with upstream's 25 commits up to `dcb4af7`. Two conflicts, both resolved by keeping both sides: the
dump files' new `closed_alpha` attribute goes with the header that a resumed dump keeps (Common/processfields.cpp), and
upstream's check for overflowed fields stands beside the slices' stop (openems.cpp). One change of this fork: a slice
whose fields overflowed after the loop's last look at the energy saves no state and ends with upstream's error.

The state review: lumped RLC elements and Debye materials compute with another coefficient (the poles' share instead of
a factor near 1), which every slice sets up again; seamless metal, the lumped elements' edges, the excitation, the Mur,
absorbing-sheet and cylindrical fixes act on the setup; the probes' closed boxes come from the mesh. Nothing new changes
during a run, so the state a run saves is the same. The tests cover what upstream changed: its samples with Debye,
Drude and Lorentz materials, lumped elements in and out of materials, cylindrical meshes, seamless metal, Mur, absorbing
sheets and waveguide ports.

| Test | Result |
|---|---|
| A1: `ctest` | 4 of 4 pass |
| A1: the Python unit tests | 338 run, OK (1 skipped): upstream's new overflow test and this fork's `test_overflowed_slice_saves_no_state` included |
| the new overflow test on the code before the change | fails: the slice stops, saves its state and raises nothing |
| A1: `run_testsuite.py --unittests --engine=sse` | 42 pass in 259 s |
| B1's small board (fork/tools/resume_test.py): unbroken against slices | equal bit for bit on `basic`, `sse`, `cpu`, `gpu-reference` and `gpu` (M1's RTX 5080) |
| B1 on the 13 samples upstream's changes touch (Debye_Water, Debye_Substrate, Dispersive_Materials, Lumped_In_Material, LumpedRLC, Cylindrical_Axis, Cylindrical_Cavity, Cylindrical_Wire, CircWaveguide, Seamless_Metal, MSL_With_Local_Absorbers, Rect_Waveguide_W_Local_Absorbers, Rect_WG_W_WG_Ports) | 68 simulations on each of the five engines, all equal bit for bit |
| C1 on the two changed extensions (Debye_Water, LumpedRLC), `sse` and `gpu` | 20 runs, 320 parts of the state zeroed in turn: 217 change the results, the other 103 are all among the parts explained under C1 above |
| B1's small board on SYCL (`gpu`, the OpenCL CPU device) | equal bit for bit |

### The fifth release: build 18 (fork-v0.37.0-161-gee3722d, M1 and a GPU scheduler, 12-29)

Build 17 merged with upstream's 34 commits up to `ee3722d`. One conflict, in FDTD/gpu_ext.cpp: a series lumped element
keeps the voltage of its capacitor (`U`) and the current of its inductor (`X`) now, instead of its currents `J`, and its
ring of voltages has two timesteps instead of three. The saved state is `Il`, `U`, `X` and that ring, on the CPU and on
the GPU.

The state review: the loss of solid and rough conductors (`Operator_Ext_SurfaceImpedance`) is a Lorentz material to the
engines, whose state is saved already; the sampling of the frequency-domain boxes, the sources, the faster setup and the
other fixes act on the setup, which every slice does again. HDF5 files have a random `data_id` now, new with every write:
that attribute differs between any two runs, the data do not.

A limited test, of what changed: one representative simulation, the small board with a series R-L-C element and a solid
copper body added (fork/tools/resume_test.py: 4000 timesteps, stopped at 1500 and 3000).

| Test | Result |
|---|---|
| A1: `ctest` | 7 of 7 pass |
| A1: the Python unit tests | 353 run, OK (1 skipped): upstream's new tests of the lumped elements against their circuits included |
| the board on `sse`: unbroken against slices | equal bit for bit |
| the board on `gpu`: unbroken (RTX PRO 6000) against slices (RTX 5090), each a job of the scheduler | equal bit for bit |
| the board's port voltage and current, `gpu` against `sse` | within 8e-7 of the peak |
| negative controls on `sse`: `U`, `X` or the copper body's state zeroed at the first stop | each changes the results; with nothing zeroed they are equal |
| not run on this build | the `basic`, `cpu` and `gpu-reference` engines, the SYCL backend, `run_testsuite.py` |

### fork-v0.37.0-171-g30c9814 (2026-12-29, by the nightly job)

The release before merged with upstream's 10 commit(s) up to `30c9814`. The state review: no data member of the engines, their extensions or the processings changed.
Built with CSXCAD `4ccdcbf`.

| Test | Result |
|---|---|
| `ctest` | 100% tests passed, 0 tests failed out of 7 |
| the Python unit tests | Ran 354 tests, OK (skipped=1) |
| upstream's suite (`run_testsuite.py --unittests`, `sse`) | 46 passed, none failed |
| a small board (fork/tools/resume_test.py), unbroken against slices, on `basic`, `sse`, `cpu`, `gpu-reference`, `gpu` | equal bit for bit |

### fork-v0.37.0-196-gfe26101 (2026-12-30, by the nightly job)

The release before merged with upstream's 25 commit(s) up to `fe26101`. The state review: done by hand.
Built with CSXCAD `4cddef4`.

| Test | Result |
|---|---|
| `ctest` | 100% tests passed, 0 tests failed out of 7 |
| the Python unit tests | Ran 386 tests, OK (skipped=1) |
| upstream's suite (`run_testsuite.py --unittests`, `sse`) | 48 passed, none failed |
| a small board (fork/tools/resume_test.py), unbroken against slices, on `basic`, `sse`, `cpu`, `gpu-reference`, `gpu` | equal bit for bit |

### fork-v0.37.0-213-gb57b436 (2026-12-30, by the nightly job)

The release before merged with upstream's 17 commit(s) up to `b57b436`. The state review: done by hand.
Built with CSXCAD `4cddef4`.

| Test | Result |
|---|---|
| `ctest` | 100% tests passed, 0 tests failed out of 7 |
| the Python unit tests | Ran 401 tests, OK (skipped=1) |
| upstream's suite (`run_testsuite.py --unittests`, `sse`) | 48 passed, none failed |
| a small board (fork/tools/resume_test.py), unbroken against slices, on `basic`, `sse`, `cpu`, `gpu-reference`, `gpu` | equal bit for bit |

### The impedance ABC (`IMP`), 2027-01-01

Upstream's new boundary (`0225aec`) keeps values of its own. Its models in `Engine_Compare.py` (box, beside a PML,
cylinder, two nested multi-grids) and the dispersive cylinder, unbroken against three slices with `slice_harness.py`
on `basic`, `sse`, `cpu`, `gpu-reference` and `gpu` (RTX 5080): equal bit for bit. Each saved part zeroed in turn
(`SLICE_NEGATIVE=1`): the loss of any of the boundary's own parts changes the results.

### fork-v0.37.0-230-g88c4413 (2027-01-01, by the nightly job)

The release before merged with upstream's 17 commit(s) up to `88c4413`. The state review: done by hand.
Built with CSXCAD `239cd2e`.

| Test | Result |
|---|---|
| `ctest` | 100% tests passed, 0 tests failed out of 7 |
| the Python unit tests | Ran 414 tests, OK (skipped=1) |
| upstream's suite (`run_testsuite.py --unittests`, `sse`) | 49 passed, none failed |
| a small board (fork/tools/resume_test.py), unbroken against slices, on `basic`, `sse`, `cpu`, `gpu-reference`, `gpu` | equal bit for bit |

## Incidents

- 12-02: the harness's work folders were in `/tmp`, which on M1 is a 32 GB tmpfs held in RAM. Once time-domain dumps
  resumed, the tutorials' dumps (written three times per simulation: the script's own run, the unbroken one, the
  slices) filled it: the last simulations of that B1 run failed with "No space left on device", and 32 GB of the
  machine's memory was taken until the folders were deleted (at once; no other process was harmed). Since then every
  test runs under `fork/tools/orchestrate.sh`: a preflight and a watchdog (every 10 s) on free disk, free `/tmp`,
  available memory and the size of the work folder, which stops every test container on a breach (proven with a 1 GB
  cap); the work is on disk (`~/oe-work`), and a simulation that passes keeps nothing.

## Open

Nothing.
