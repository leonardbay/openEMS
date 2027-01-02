# openEMS with checkpoint and resume

A fork of [thliebig/openEMS](https://github.com/thliebig/openEMS), modified from 2026-12-02 on. It breaks a long FDTD
simulation into pieces of a fixed duration, each with memory needs known before it starts, so the simulation fits a GPU
scheduler, a batch queue or a shared machine instead of holding a device for as long as it takes.

## Why

An openEMS run is one process from start to end: minutes for a small antenna, hours or days for a large model. That is
hard to schedule, wherever the run goes:

- **Shared GPUs**: one long run blocks every shorter job behind it on the device.
- **Time-limited jobs**: HPC queues (Slurm walltime), Kubernetes jobs, serverless GPU platforms and cloud functions
  stop a job after a set time.
- **Preemptible machines**: spot and preemptible instances can be taken away at any moment, and the run is lost with them.
- **Offline processing**: simulations queued to run when a machine is idle (overnight, between interactive work) have
  to give way when it is needed again.

This fork makes a run **checkpointable**: it stops when you say, saves its whole state, and a new process carries on
from there, now or days later, on the same machine or another.

## What you get

- **Slices of a fixed duration.** `--max-seconds=S` stops a run after S seconds of wall-clock time and saves its state;
  `--resume` continues it. A simulation of any length becomes a series of jobs of the length your scheduler wants.
- **Predictable resources.** Each slice needs the memory of the whole run, known from the model before it starts, and
  the time you give it: a resumed slice peaks at the same host and GPU memory as the unbroken run (measured up to
  200 M cells). A scheduler can place slices like any other short job.
- **The same results as an unbroken run, bit for bit.** Every probe value and every field dump of a sliced run equals
  the unbroken run's, on every engine: basic, SSE, the CPU engine and the GPU engine (HIP/CUDA, and the reference
  backend). Tested on every simulation of openEMS's own samples: absorbing boundaries (PML, Mur, impedance), Lorentz, Drude and
  Debye materials, conducting sheets, lumped RLC elements and ports, plane waves, cylindrical meshes, SAR, mode
  matching, NF2FF boxes, steady-state detection, time- and frequency-domain dumps.
- **Fault tolerance.** A crash, a preemption or a reboot costs at most one slice, not the whole simulation, and the
  slice is simply run again: a resume cuts the probes' files and the time-domain dumps back to where its state was
  saved, so a retried job writes nothing twice, and it refuses a folder that lacks the files of the slices before.
- **Fair sharing.** Long simulations give the device back between slices, so short jobs don't wait hours behind them.
- **Portable state.** A state file resumes on any machine with a build of the same commit and the same engine type: a
  slice stopped on an RTX 5080 continued on an RTX PRO 6000, and the other way round, bit for bit.
- **Safe state files.** A state file is written to a temporary file and renamed when complete, carries a checksum per
  part, and records the build, engine, mesh, timestep, processings and the simulation itself. A file that doesn't
  match is refused with the first difference quoted, before any output file is touched, never half-loaded.
- **Nothing else changes.** A run without the new options is upstream's run: the same output files bit for bit, at the
  same speed.

## Use

Command line:

```bash
openEMS sim.xml --engine=gpu --max-seconds=300                         # stops after 5 min: exit code 75, checkpoint.oems saved
openEMS sim.xml --engine=gpu --max-seconds=300 --resume=checkpoint.oems   # the next slice; exit code 0 when the run is done
```

Python:

```python
# one slice per process (per job): the first one starts the run, every later one resumes it
kw = {"resume": "checkpoint.oems"} if later_slice else {}
fdtd.Run(sim_path, engine="gpu", max_seconds=300, **kw)
if fdtd.Stopped():   # stopped early, its state saved in sim_path: run the next slice
    ...
```

Matlab/Octave:

```matlab
% the same, through RunOpenEMS: it returns true for a slice that stopped early
opts = '--max-seconds=300';
if later_slice
    opts = [opts ' --resume=checkpoint.oems'];
end
stopped = RunOpenEMS(Sim_Path, 'sim.xml', opts);
```

Each slice is a process of its own: in a scheduler, a job. It builds the same simulation (the same XML or script)
and runs in the simulation folder of the slices before, which holds the state file and the probes' and dumps' files;
that folder is what a job hands to the next.

| Option | Python | |
|---|---|---|
| `--max-seconds=S` | `max_seconds=` | stop after S seconds of wall-clock time, counted from the setup, and save the state (exit code 75); every slice runs at least one batch of timesteps |
| `--stop-at=TS` | `stop_at=` | stop at timestep TS and save the state (exit code 75): reproducible slices, for tests |
| `--checkpoint=FILE` | `checkpoint=` | where the state is saved (default `checkpoint.oems` in the simulation folder) |
| `--resume=FILE` | `resume=` | resume from a saved state |

A slice whose fields overflowed saves no state: it ends with the error of an unbroken run that overflows (exit code 1,
a `RuntimeError` in Python), and a resumed one leaves the state file it came from as it was.

## Cost

What a slice adds, measured on an RTX 5080, an RTX PRO 6000 and an i9-14900K (SSE):

- **The state file**: the fields and every running sum, about 24 to 27 bytes per cell for models with PML and lossy
  materials (2.4 to 2.7 GB at 100 M cells, 5.3 GB at 200 M).
- **Save and resume**: about 1 GB/s on the GPU (a 5 GB state: 4 s to save, 6 s to read and check), bound by the copies
  between GPU and host and the checksums; the disk hardly matters.
- **The setup**, which every slice repeats: 0.12 to 0.19 s per million cells, most of a slice's overhead. To keep the
  overhead under 5%, give a slice about 20 times its setup, save and resume: about 5 minutes at 100 M cells, and
  under a minute below 10 M.

## Limits

- A state resumes only with a build of the same commit (the state is in the engine's own layout); a state of another
  simulation, build or engine is refused, naming what differs.
- A finished run keeps its last state file: delete it once the results are safe (a retry of the last slice resumes
  from it).
- Not yet: the Metal backend (macOS), refused with a message. The GPU backend built as a plugin builds and loads on
  Linux and Windows (upstream's CI), with the same HIP code; a run in slices through the plugin on a GPU is not tested
  yet.
- The SYCL backend (Intel GPUs) saves and resumes its state with the HIP backend's code, under the same names. Tested
  bit for bit with its kernels on the CPU (the OpenCL CPU device that comes with Intel's compiler, as upstream's CI
  runs it), not yet on an Intel GPU.
- Exit code 75 (`EX_TEMPFAIL`, "try again later") marks a stopped slice: every other code means what it means in
  upstream openEMS. In Python, `Run()` returns what it returns upstream, and `Stopped()` tells a stopped slice.
- An unbroken run with the default end criteria stops at a timestep that depends on machine speed; with
  `--exact-endcriteria` both runs stop at the same timestep, which is how the results are compared bit for bit.

## Testing

Every claim above is tested. The plan, with each test's pass criterion and its status:
[fork/TESTING.md](fork/TESTING.md); what was run, on which hardware and build, with its results:
[fork/TEST-RESULTS.md](fork/TEST-RESULTS.md). In short:

- **A sliced run equals an unbroken one, bit for bit,** for every simulation of openEMS's own samples (python/Tests,
  Examples, Tutorials) on every engine: basic, SSE, the CPU engine, the GPU engine and its reference backend, on two
  GPUs. Slices after one step, at the excitation's peak, on a probe's sample step, near the end, every 50 steps, of 5
  to 60 seconds, 250 slices of one run; the end criteria across slices; a 4.9 M-cell antenna board in 3 and 8 slices.
- **The tests can fail.** Each part of the saved state, zeroed in turn (2,843 parts in 161 simulations on three
  engines), changes the results, except for parts that can't matter in that run, each one explained (for example, a
  buffer written before it is read).
- **Nothing else changes.** Upstream's test suites (C++, Python, Octave) pass the same on upstream and on the fork;
  every sample simulation run unbroken by both gives the same files bit for bit; upstream's benchmark, interleaved,
  shows no slowdown (fork against upstream: 0.995 on the CPU, 0.999 on the GPU, within the noise).
- **Accidents are handled.** A slice killed while running or while saving, a full disk, a damaged state file, a
  resume with another model, engine or build, a resume without the slices' files: a retried slice gives the same
  results, and everything else is refused with the reason, with no output file touched.
- **Across machines**: GPU states between an RTX 5080 and an RTX PRO 6000, and CPU states between two machines,
  both ways, bit for bit.
- **As the jobs of a GPU scheduler**: each slice a job, with the run's folder carried in the job or kept on the GPU's
  machine between jobs; slices of 30 and 60 s across an RTX PRO 6000, an RTX 5090 and an RTX 5080, a slice cancelled
  and sent again, models of 5 M and 50 M cells and the antenna board: all bit for bit.
- **Reviews**: two independent reviews of the whole change and a check against upstream's house rules (AGENTS.md):
  every finding fixed and tested, each with a control that fails on the code before the fix where one can.

## Status

This release: **fork-v0.37.0-230-g88c4413**, upstream's master at `88c4413` (v0.37.0-230-g88c4413) with this change,
complete and tested. Build it with CSXCAD `239cd2e` or later, which it is tested with. The first lines openEMS prints name the release it was built from
(`openEMS 64bit -- version fork-…`). The design and the state a run keeps: [fork/RESUME.md](fork/RESUME.md),
[fork/state-inventory.md](fork/state-inventory.md). The test tools: [fork/tools](fork/tools). The change in short:
[CHANGELOG.md](CHANGELOG.md) under `Unreleased`.

## Releases and upstream

Each release of this fork is named `fork-` and the upstream version it is based on, and is a single commit: the first
on top of that upstream version, each later one a merge of the new upstream version with the change, carried over and
tested again. The Python package takes its version from upstream's tags only (`v…`): a release tag
of the fork is not a Python version number.

- `fork-v0.37.0-88-gc4f1f50` (2026-12-03): the first.
- `fork-v0.37.0-91-g39529db` (2026-12-09): upstream's three commits since (the Python module refuses CSXCAD's
  self-contained package from PyPI; matplotlib no longer comes with it; Cython 3 in upstream's CI) and a fix to this
  fork's upstream watch. Upstream's later work is listed by the watch and comes in a later release.
- `fork-v0.37.0-102-g37022fc` (2026-12-19): upstream's eleven commits since: the SYCL backend for Intel GPUs, whose
  state this fork saves and resumes too (tested with its kernels on the CPU, not yet on an Intel GPU); a conducting
  sheet gets the sheet model only when it lies flat in a mesh plane (needs CSXCAD `ff72b26` or later); nf2ff refuses a
  plane it can't use and computes its far-field sums faster; the memory check moved into openEMS's global settings.
- `fork-v0.37.0-127-gdcb4af7` (2026-12-26): upstream's 25 commits since: metal meshed without gaps (`SeamlessMetal`,
  needs a newer CSXCAD); lumped elements replace the material of their edges; fixes for closed cylindrical meshes, Mur
  boundaries, absorbing sheets and weak Debye poles; a run whose fields overflow ends with an error. In this fork, a
  slice whose fields overflowed saves no state and ends with that error.
- `fork-v0.37.0-161-gee3722d` (2026-12-29): upstream's 34 commits since: the loss of solid and of rough conductors; a series
  R-L-C element in small mesh cells keeps its impedance; frequency-domain dumps and probes without aliasing; a faster
  setup; many fixes. In this fork, the saved state follows the new lumped elements.
- `fork-v0.37.0-171-g30c9814` (2026-12-29): upstream's 10 commit(s) since.
- `fork-v0.37.0-196-gfe26101` (2026-12-30): upstream's 25 commit(s) since.
- `fork-v0.37.0-213-gb57b436` (2026-12-30): upstream's 17 commit(s) since.
- `fork-v0.37.0-230-g88c4413` (2027-01-01): upstream's 17 commit(s) since.

## Licence

GPLv3, as upstream ([COPYING](COPYING)). Every change here is under the same licence.
