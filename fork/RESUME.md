# A run in slices: design (branch `resume`)

The goal: an openEMS run stops after a set wall-clock time, saves its whole state to a file and exits as unfinished. A
later run of the same model resumes from that file, on any machine with the same build and engine. The results of a
sliced run equal an unbroken run's at the same timestep. State inventory with file:line references: [state-inventory.md](state-inventory.md).

## Options

| C++ (command line) | Python `Run(...)` | |
|---|---|---|
| `--max-seconds=<s>` | `max_seconds=` | stop after this much wall-clock time (at the next batch end) and save the state |
| `--stop-at=<timestep>` | `stop_at=` | stop at exactly this timestep and save the state (tests: a slice at a known step) |
| `--checkpoint=<file>` | `checkpoint=` | where the state is saved (default `checkpoint.oems` in the run folder) |
| `--resume=<file>` | `resume=` | resume from this state; the run folder must hold the slice before's output files |

A slice that stopped exits with code 75 (`openEMS::EXIT_STOPPED`, EX_TEMPFAIL; `openEMS::Stopped()`, Python `Stopped()`);
everything else as upstream (`RunFDTD()`, `Run()`'s return value). `--max-seconds` counts from the start of the setup.
Python's `cleanup` must be off when resuming (refused otherwise); the slices' options are reset for each `Run()`.

## The state file

One binary file, `OEMSCKPT` + version, then a header and named sections. Each section: name, byte count, bytes, CRC32.
The reader requires every section the run has, by name and size, and nothing else: a model or build that differs is
refused with the first section that doesn't match, never resumed with a partial state.

Header (checked on resume, refused on any difference): the simulation's XML (materials, lumped elements,
excitation, probes, dumps, settings; without CSXCAD's display colours, random for a property without one, so a model
built again in the same process still matches), the build's version (git describe), engine type and its layout (the CPU engine's
instruction set too),
number of lines per axis and a hash of the mesh lines, the timestep (dT), `NrTS`, the excitation length, the number of
processings and their names, the fused/fast-axis layout strings of the CPU and GPU cell models.

Sections:
- `engine/numTS`, the fields in the engine's own layout (`engine/volt`, `engine/curr`; SSE: its f4 arrays), each sub-grid level the same under `subgrid<k>/`.
- The cell model's state: `Engine_CPU::m_State[f][n]`; on the GPU the backend's `cm_field[f].state` (through the current pointers: the fused step swaps buffers).
- Each engine extension's persistent state (UPML flux, dispersive/Lorentz/Debye ADE, lumped RLC `Il`, `U`, `X` and its ring, steady-state records and its two scalars), and its GPU twin's device buffers.
- The device DFT sums of the field dumps (HIP's and SYCL's `field_dfts[id].sums`).
- Each processing: `m_PS_pos`, the FD sums (`ProcessIntegral::m_FD_Results`, `ProcessFieldsFD::m_FD_Fields`, SAR's), and the end-criteria processing's interval.
- The run loop: `maxE`, `change`, whether the end criteria is still checked every Nyquist period, the elapsed wall time.

Everything goes through one list of state buffers (`name`, pointer, bytes, host or device) that the engine, the
extensions, the GPU backend and the processings fill; the writer downloads device buffers through the backend, the
reader uploads them (`GPU_Backend::DeviceUpload`, new). Async dumps are drained (`FinishAsync`) before a save.

## The run folder

The time-domain probe files (`port_ut1`, `port_it1`, …) grow over the whole run. On resume the processings open them for
appending, without a new header, instead of truncating, and the excitation's files (`et`, `ht`) are not written again:
a probe may have the same name. The state records each file's length at the save: a resume cuts
a longer file back to it (a slice that died after the save it resumed from had written more: a retried job) and refuses
a missing or shorter one (not the folder of the slices before). The FD files are written at the end as before. Time-domain
HDF5 field dumps go on in their file: the state records how many timesteps each wrote, a resume removes those a dead
slice wrote after the save (`HDF5_File_Writer::PruneNumbered()`) and refuses a dump with fewer. So the state of a sliced
run is the run folder: the checkpoint file, the probe files and the time-domain dumps, which is what a job carries from
one slice to the next.

## Resume pitfalls (from the inventory)

- `RunFDTD` calls `PA->Process()` once before the loop: on resume that would sample the resumed timestep twice. Skipped on resume.
- `numTS` has no setter: `Engine::SetNumberOfTimesteps()` (and the sub-grids').
- The GPU engine's `SetVolt/SetCurr` write only the host mirror: the restore uploads.
- `NrTS` and the max time shape the excitation signal and Mur's start: the resumed run must have the same (checked).
- The end criteria is checked on a wall-clock schedule after 60 s, so unbroken runs stop at machine-dependent timesteps. Bit-for-bit tests compare at a fixed timestep (`--stop-at`, or `NrTS`).

## Order of work

1. The state list, the file, `--max-seconds`/`--stop-at`/`--checkpoint`/`--resume`, the processings and the run loop; basic and SSE engines. Test: unbroken against sliced at a fixed timestep, probe files and FD dumps equal.
2. `Engine_CPU` (cell-model state) and the extensions' state.
3. The GPU engine: `DeviceUpload`, the HIP and reference backends, the GPU extensions, the device DFT sums. Test on the 5080 and with `--engine=gpu-reference`.
4. Using it: a job runner that runs a simulation in slices, carrying the run folder from one slice to the next.
