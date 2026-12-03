# Vetting checkpoint and resume: the test battery

What has to hold before the run in slices is called done, how each part is checked, and what counts as a pass. What was run, on which hardware, with its results: [TEST-RESULTS.md](TEST-RESULTS.md). Every
test runs in a throwaway container on a build of this fork; "base" is the same build without the fork's changes
(upstream c4f1f50). Results are recorded under "Status" with their date.

## A. Nothing else changed (runs without slices)

The changes touch code every run goes through (the run loop, the probes' files), so first: an ordinary run is the same.

| # | Test | Pass |
|---|---|---|
| A1 | upstream's own tests on base and on the fork: `ctest` (C++), the Python unit tests, `python/Tests/run_testsuite.py` (full simulations against closed-form references) | the same tests pass on both |
| A2 | the full simulations of A1 per engine: basic, sse, cpu, gpu, gpu-reference (`run_testsuite.py --engine=`) | the same tests pass on both |
| A3 | every simulation of `python/Tests` and `python/Tutorials` run on base and on the fork, outputs compared | every probe file and dump equal bit for bit (headers' dates aside) |
| A4 | `benchmark/bench.py compare`, base against the fork, interleaved on one machine | no slowdown beyond the noise of the interleaved runs |
| A5 | the Octave/Matlab test suite (`TESTSUITE/run_testsuite.m`) on base and on the fork | the same tests pass on both |

## B. A sliced run equals an unbroken run

The harness (fork/tools): each simulation is exported to XML and run twice through the command line, both with
`--exact-endcriteria` (the same stopping step on any machine): unbroken, and in slices, each slice a process of its own.
Every output file is compared bit for bit.

| # | Test | Pass |
|---|---|---|
| B1 | every simulation of `python/Tests`, `python/Tutorials` and `python/Examples`, sliced at 1/3 and 2/3 of its steps, on every engine (basic, sse, cpu, gpu, gpu-reference). Together they cover Lorentz, Drude and Debye materials, conducting sheets, steady-state detection, plane waves (TFSF), cylindrical meshes and their sub-grids, SAR, Mur and local absorbers, PML, lumped RLC, field probes, mode matching, NF2FF | equal bit for bit (time-domain field dumps included) |
| B2 | where the slices fall: after 1 step, at the step the excitation peaks, on a step a probe samples, one step before the end, at or past the last step, every 50 steps (many slices) | equal bit for bit; a stop at or past the end just finishes |
| B3 | `--max-seconds`: wall-clock slices of 5 to 60 s | equal bit for bit; each slice stops within one batch of its limit (the overshoot measured) |
| B4 | the end criteria across slices: the default (wall-clock) criteria on a run longer than 60 s in slices of 20 s; the exact criteria; steady-state detection | exact: the same stopping step; default: the decay at the stop within the progress report's spacing of the unbroken run's |
| B5 | the GPU engine's variants, chosen differently in each slice: `OPENEMS_GPU_FUSED=0/1`, `OPENEMS_GPU_TBLOCK=0` or tiles, `OPENEMS_GPU_DUMPS=0/1/2` (sums on the device, from snapshots, on the host) | equal bit for bit |
| B6 | the CPU engines with other settings in each slice: thread counts (1 and all), `OPENEMS_CPU_FAST_AXIS`, `OPENEMS_CPU_ISA` | equal, or refused because the state's layout differs (stated in the header) |
| B7 | slices of several simulations in one Python process, and a slice followed by an ordinary run in the same process | each equals its unbroken run; nothing carries over from one run to the next |

## C. The test can fail (negative controls)

| # | Test | Pass |
|---|---|---|
| C1 | for every part of the state file, per engine and simulation of B1: zero that part, resume, compare | every part whose loss changes nothing is explained (a value only the stopping decision uses, a buffer written before it is read); every other part makes the results differ |
| C2 | an audit of the code: every engine, extension, device extension and processing with a member written during the time loop adds it to the state | the list matches fork/state-inventory.md, every entry covered by B1 or explained |

## D. Mistakes and accidents

| # | Test | Pass |
|---|---|---|
| D1 | resume with another model: another mesh, material, excitation, number of timesteps, probe set | refused, naming what differs; no output file touched |
| D2 | resume with another build or engine | refused, naming the build or engine |
| D3 | a damaged state file: cut short, a flipped byte, bytes appended, another file renamed | refused (checksum, size or format); no output file touched |
| D4 | a save that fails: a full disk, a read-only folder | the run ends with an error, the last good state file intact |
| D5 | a slice killed (`kill -9`) while it saves | the last good state file intact, a stray `.tmp` ignored |
| D6 | a slice that dies before it saves (a crash, a kill, a preempted machine), run again from the same state: a job retried | the state records each probe file's length and a resume cuts the file back to it: the results equal an unbroken run's |
| D7 | a resume without the files of the slices before: an empty folder, a probe file cut short | refused, naming the file and its length against the state's |
| D8 | SIGINT or an `ABORT` file during a slice | an abort as before (results written, no state), not a stop |
| D9 | Python: `cleanup=True` with `resume`, `Run()`'s return values, an exception in a slice | `ValueError`; `True`/`False`/the setup's error code; the exception reaches the caller |

## E. Another machine

| # | Test | Pass |
|---|---|---|
| E1 | GPU: stop on one GPU, resume on another model of GPU, the same build (e.g. RTX 5080, RTX 5090, RTX PRO 6000) | equal bit for bit, or within single precision and explained |
| E2 | CPU engine: stop on one CPU, resume on another (AVX2 and generic kernels) | within single precision; documented if not bit for bit |

## F. Real workloads

| # | Test | Pass |
|---|---|---|
| F1 | an antenna board of 4.8 M cells (lumped parts, conducting sheets, PML, NF2FF, current dumps), each of its two runs, unbroken and in 60 s slices on the GPU | S11 curve, impedance and radiation efficiency at f0 and the current maps equal bit for bit |
| F2 | the same as jobs on a GPU scheduler, slices sent one after another, the folder carried between jobs | the same results as F1 |

## G. Cost

| # | Test | Pass |
|---|---|---|
| G1 | per model size (1, 5, 20 M cells): the state file's size, the time to save and to load, the setup time a slice repeats | measured and written down, to choose a slice length |
| G2 | peak host memory of a resuming slice | the run's own plus about the state file's size, as FORK.md says |
| G3 | 100 slices of 5 s of one run | the same results; no growth of time or memory per slice |

## H. Review

| # | Test | Pass |
|---|---|---|
| H1 | an independent review of the whole diff, by a reviewer who hasn't seen the design notes | every finding fixed or answered |
| H2 | upstream's house rules (AGENTS.md): no trailing whitespace, no allocation, branching or virtual calls added to the update loops, CHANGELOG entry | none broken |

## Order

1. A1, A2 (running: base against the fork), F1, then the harness and B1, C1.
2. B2 to B7, D1 to D5, D8, D9, G1 to G3.
3. H1 and H2, then E1, E2 and F2 (other machines, the scheduler).

## Status

As of 2026-12-03. M1: Intel Core i9-14900K with an NVIDIA GeForce RTX 5080; M2: Intel Core i9-14900K with an NVIDIA
RTX PRO 6000 Blackwell; M3: an NVIDIA GeForce RTX 5090. Every result with its build and details: [TEST-RESULTS.md](TEST-RESULTS.md).

| # | Result | Where |
|---|---|---|
| A1 | pass: `ctest` 3 of 3, the Python unit tests 320 on both, `run_testsuite.py --unittests` 37 on base and 38 on the fork (its `Resume_Slices` the one more; 39 with `test_resume` on the last build) | M1 |
| A2 | pass: the same tests pass on base and the fork on gpu (M2) and sse (M1); and on cpu, basic and gpu-reference (M1): 37 on base, 39 on the fork (its two new tests) | M1, M2 |
| A3 | pass: 144 simulations of the samples, unbroken on base and on the fork, equal bit for bit (sse and gpu, 3,332 files); then the three scripts it lacked on build 13, `Engine_Compare.py`'s variants of the sse and gpu sets included: 224 more, all equal (368 simulations, 4,496 files in all) | M1 |
| A4 | pass: no slowdown beyond the noise (fork/base 0.995 on the CPU, 0.999 on the GPU on a quiet M1; 1.004 on M2's GPU); the probes identical | M1, M2 |
| A5 | pass: the same 48 checks with the same values on base and the fork; the fork's own `resume_slices` passes too | M2 |
| B1 | pass: 379 simulations on all five engines (M1); on the last build 79 on the GPU engine of M2, 131 on sse and 58 each on cpu, basic and gpu-reference (384 in all), all bit for bit; none refused, none failed | M1, M2 |
| B2 | pass: stops after 1 step, at the excitation's peak, on a probe's sample step, near and past the end, every 50 steps (80 slices) | M1 |
| B3 | pass: slices of 5 to 60 s stop about one save past the limit (1.4 s for 1.4 GB); a setup longer than the limit still makes progress (found and fixed) | M2, M1 |
| B4 | pass: exact end criteria stop at the same step; the default ones within 0.6 of a progress report's spacing (after a fix); steady-state detection in B1 | M2 |
| B5 | pass: the GPU engine's variants mixed per slice | M2 |
| B6 | pass: thread counts equal; another layout or instruction set refused, naming it | M1 |
| B7 | pass | M1 |
| C1 | pass: 2,843 parts of 161 simulations' states zeroed one by one (sse, cpu, gpu); each part without effect explained | M1, M2 |
| C2 | pass: nothing missing that changes the results | review |
| D1, D2 | pass: refused, quoting what differs, every file untouched (after a fix) | M1, M2 |
| D3 | pass: every damaged file refused before any output file is opened (after a fix) | M1 |
| D4, D5 | pass: a full disk and `kill -9` while saving leave the last state intact | M2 |
| D6, D7 | pass (they failed as expected before the fix) | M1, M2 |
| D8, D9 | pass | M1 |
| E1 | pass: RTX 5080 to RTX PRO 6000 and back, bit for bit | M1, M2 |
| E2 | pass: the CPU engines' states between M1 and M2 both ways, bit for bit (the same CPU model; another instruction set is refused by design) | M1, M2 |
| F1 | pass: a 4.9 M-cell antenna board in 3 and 8 slices, all 19 files bit for bit | M1 |
| F2 | pass: as jobs of a GPU scheduler, all bit for bit, with the run's folder carried in each job or kept on the GPU's machine: a 5 M-cell box in 60 s slices on an RTX PRO 6000 and in 30 s slices across an RTX 5090 and an RTX 5080, a slice cancelled and sent again, a 50 M-cell box, and F1's run B through the Python bindings; carrying the state costs 1-3 s per slice when the folder stays on the machine | M1, M2, M3 |
| G1 | measured: the state about 24-27 bytes per cell; a save or a resume about 1 GB/s on the GPU (5 GB in 4-6 s), the disk hardly matters; a slice's overhead is mostly its setup (0.12-0.19 s per million cells) | M1, M2 |
| G2 | pass: a resumed slice peaks at the unbroken run's memory, host and GPU (after a fix) | M1, M2 |
| G3 | pass: 81 slices of 5 s, nothing grows; 251 one-batch slices | M2, M1 |
| H1 | done: two independent reviews of the whole diff; every finding fixed and tested | |
| H2 | pass, after two fixes it found: the Matlab layer, and the display colours in the header | M1 |
