# The state a run keeps (openEMS c4f1f50, read 2026-12-02)

Everything that changes during `openEMS::RunFDTD` (openems.cpp 1628-1813) and so must be saved for a resume. Read from
the code, not run: the "unsure" items are marked. "Transient" = written and used within one half step: not saved.

## 1. Engines

- **`Engine`** (FDTD/engine.h): `numTS` (engine.h:143; 0 in the constructor and `Init()`; advanced by the thread pool's
  thread 0, engine_threadpool.cpp:92,104,122; **no setter**). `volt_ptr`/`curr_ptr` `ArrayNIJK<FDTD_FLOAT>`, 3 x Nx x Ny x Nz,
  host (engine.cpp:103-104); virtual `Get/SetVolt/Curr`, raw `GetVoltageArray()`. Sub-grid engines have their own `numTS`.
  Trials and thread-count members: reporting and speed only.
- **`Engine_ThreadPool`**: no physics state; flat/blocked choice by wall-clock trials, thread ramp in `NextInterval`.
- **`Engine_sse`**: `f4_volt_ptr`/`f4_curr_ptr` `ArrayENG<f4vector>`, 3 x Nx x Ny x ceil(Nz/4) x 4 (engine_sse.cpp:50);
  z is lane z/numVectors of vector z%numVectors; base `volt_ptr` is NULL. Padding lanes stay 0, so restoring through
  `SetVolt` over the real z is enough (inferred).
- **`Engine_CPU`**: `volt_ptr`/`curr_ptr` in layout `"N"+split+mid+fast` (engine_cpu.cpp:176); `std::vector<float>
  m_State[2][3]` (engine_cpu.h:132): fused UPML flux and dispersive ADE per run along the fast axis (cell_model.cpp:902-920),
  **no accessor**. Layout from `ChooseLayout()` (engine_cpu.cpp:136-179): deterministic for a model and environment
  (`OPENEMS_CPU_FAST_AXIS`, `OPENEMS_CPU_INERT`). Temporal blocking (engine_cpu.cpp:424-561) doesn't change the layout;
  "the results are the same either way" (engine_cpu.h:59, **unsure** bit for bit).
- **`Engine_GPU`**: `numTS` in `NextTimestep()` (engine_gpu.cpp:737-742). Host mirror `volt_ptr`/`curr_ptr` (a view on
  Metal, else stale after each batch: `UpdateHostMirror()`, `VoltagesToHost()`). `SetVolt/SetCurr` **not** overridden: they
  never reach the device. Trials (`m_Block`, `m_Fused`, `m_FlatSplit`; engine_gpu.cpp:143-347, 426-492) may release the
  fused buffers (471-476).
- **`GPU_Backend`** (gpu_backend.h): `DeviceField()`, `Download()`, `DeviceDownload()`, `DeviceAlloc(bytes, host)` (copies
  only at allocation). **No upload of an existing buffer.**
  - Reference backend (gpu_backend_reference.h:79-84): `m_volt`, `m_curr`, `std::vector<float> m_State[2]` (no accessor),
    `m_Memory`; no device DFT.
  - HIP (hip/hip_internal.h:88-140): `volt`, `curr` (3 x numCells); `cm_field[f].state` (`cm_state_size[f]` floats);
    the fused step's ping-pong `fused.volt/curr/vstate` swaps with `d->volt`, `cm_field[0].state` (hip_cell_model.hip:369-370)
    and `d->curr` (385): always read through the current pointers. `field_dfts[id].sums` `float2` count x region.total
    (gpu_backend_hip.hip:609-628), read with `ReadFieldDFT`, no write. Transient: energy, snapshot buffers.
  - SYCL (upstream since 56983a2; sycl/sycl_internal.h:121-171, a port of HIP): the same members under the same names,
    `volt`, `curr`, `cm_field[f].state` (`cm_state_size[f]` floats), the fused step's `fused.volt/curr/vstate` swapped
    the same way (sycl_cell_model.cpp:391-392, 422), `field_dfts[id].sums` `SYCL_Float2` count x region.total. Its
    `GetState()` and `DeviceUpload()` are HIP's (sycl_ext_ops.cpp), through the in-order work queue. Transient:
    energy, snapshot buffers (on the second, copy queue).
  - Metal: shared buffers; `cm_field[].state` kept as a gpuAddress (**unsure** how to reach its host pointer).
- Engine selection: C++ default SSE (openems.cpp:97); `gpu` = `GPU_Backend::New("auto")` (HIP or SYCL plugin, or Metal,
  never the reference); Python `Run(engine=...)` passes `--engine=`, else `OPENEMS_ENGINE`, else SSE (openEMS.pyx:700-702).

## 2. Fused UPML and dispersive state

CPU (engine_cpu_kernels.inc): UPML 1 float of flux per cell per run (168-180); DISP per cell J per Drude/Lorentz pole, L
when k_lor != 0, W per Debye pole (45-124; sizes cell_model.cpp:911-917); in `Engine_CPU::m_State`. GPU
(kernels/cell_update.h): the same per node, its floats one after the other from `slot[node]` on (since upstream's 4567aa9), in the backend's
`cm_field[f].state`; the GPU cell model always along z (engine_gpu.cpp:101). Not fused (basic/SSE always; cylinder, more
than 4 poles, UPML with dispersive; cell_model.h:116-118): the state is in the extensions.

## 3. Engine extensions and their GPU twins (gpu_ext.cpp)

- UPML (engine_ext_upml.h:64-65): `volt_flux`, `curr_flux` ArrayNIJK over the PML region, persistent; no GPU twin (fused).
- Mur, absorbing BC, excitation, TFSF, cylinder, sub-grid coupling: transient or stateless (excitation is a function of `numTS`).
- Impedance ABC (`IMP`, engine_ext_impedance_abc.h, since upstream's 0225aec): `m_Hn`, the normal current on the wall, persistent;
  with a PML beside the wall also `m_volt[2]` (the last voltages there) and `m_W[3]` (the fluxes), else `m_volt` is transient.
  GPU `GPU_Ext_Impedance_ABC` `op.Hn`, `op.s[2]`, `op.W`. What a sub-grid leaves for the base grid is in the field.
- Lorentz/Drude (engine_ext_dispersive.h:58,62; engine_ext_lorentzmaterial.h:51,55): `volt_ADE/curr_ADE[order][3][count]`,
  `volt_Lor_ADE/curr_Lor_ADE`, where `m_*_ADE_On[o]`; GPU `GPU_Ext_Dispersive` `op.ade` (gpu_ext.cpp:717), `op.lor` (646).
- Debye (engine_ext_debyematerial.h:79,85): `volt_pole_ADE[poles][3][count]` persistent; `volt_pre_ADE`, `volt_ADE[0]`
  transient; GPU `op.pole` persistent (gpu_ext.cpp:660).
- Conducting sheet: `Operator_Ext_ConductingSheet` is an `Operator_Ext_LorentzMaterial` (operator_ext_conductingsheet.h:30):
  its state is the Lorentz extension's, or the fused DISP state, or `GPU_Ext_Dispersive`'s.
- Lumped RLC (engine_ext_lumpedRLC.h): `v_Il[RLC_count]`, `v_U[..]` and `v_X[..]` (a series element's capacitor and inductor),
  `v_Vdn[2][..]`, a ring by `ts%2`; GPU `m_Op.Il`, `m_Op.U`, `m_Op.X`, `m_Vd[2]` (GPU_Ext_LumpedRLC). A pure-R lumped port has `RLC_count = 0` (operator_ext_lumpedRLC.cpp:216-218).
- Steady state (engine_ext_steadystate.h:57-61): `m_E_records` per probe `double[2*period]` at `ts%(2p)`,
  `m_last_max_diff` (1), `last_total_energy` (0); GPU `op.records` (float) + host `m_Host` (gpu_ext.cpp:510-530).

## 4. Excitation

Nothing changes in the loop, but the signal depends on `NrTS` (Gaussian capped at nTS, excitation.cpp:193-197; custom
length = nTS, 264), and `NrTS` on `m_maxTime` (openems.cpp:1475-1477); Mur's `m_start_TS` on the signal length.

## 5. Processing (Common/)

- `Processing` (processing.h:135-175): `m_PS_pos` (processing.cpp:84-107), `m_Flush`, `m_FD_SampleCount` (unused in
  output); intervals and start/stop set at setup; schedule `ts % interval`. `ProcessingArray`: no state; `PreProcess` no-op.
- `ProcessIntegral` (voltage, current, field probe, mode match; processintegral.h:65-66): `m_FD_Results[n][f]`
  `vector<double_complex>` FD sums; `InitProcess` truncates the TD file and writes a header with `ctime`
  (processintegral.cpp:41-81, processing.cpp:240-250); TD lines appended with `endl`; `_FD` file rewritten on flush/PostProcess.
- `ProcessFieldsTD`: HDF5 created with `H5F_ACC_TRUNC` (processfields.cpp:163-180), datasets per timestep on the async thread.
- `ProcessFieldsFD` (processfields_fd.h:50-57): `m_FD_Fields` per frequency, host; or, on HIP without `OPENEMS_GPU_DUMPS`,
  only the device's raw sums, interpolated by `ReadFieldDFT`/`EvaluateSums` (engine_interface_gpu_fdtd.cpp:102-116).
- `ProcessFieldsSAR` (processfields_sar.h:63): `m_FD_Fields`, `m_J_FD_Fields`.
- `AsyncDumps` (async_dumps.h:40-146): a background thread; drain with `FinishAsync` before a save.
- Python `CreateNF2FFBox` (openEMS.pyx:464-521): two dump boxes `<name>_E`, `<name>_H`, HDF5, cell mode; with `frequency`
  types 10/11 (FD sums), else 0/1 (TD HDF5).
- Python `AddLumpedPort` (ports.py:266-296): R only (no RLC state), excitation, probes `port_ut<n>` and `port_it<n>`
  (`ProcessIntegral`, TD text plus FD sums when FD samples are set).
- The end-criteria `ProcessFields` (openems.cpp:1645-1672): `m_ProcessSteps = {maxExcite}`, `m_PS_pos`, its interval
  (Nyquist while exact, 0 after 60 s).

## 6. `RunFDTD` (openems.cpp:1628-1813)

Locals: `maxE`, `currE`, `change` (1), `exactEndCrit` (flips after 60 s), `step`, `startTime`. With the steady-state
extension `change = GetLastDiff()`. **`PA->Process()` before the loop (1692) would sample the resumed timestep twice.**
After the loop `PA->PostProcess()` and `FreeSimulation()`: a save comes before them. Members (openems.h:147-182): `NrTS`,
`endCrit`, `m_exactEndCriteria`, `m_maxTime`, `m_Abort` (never reset), `m_FDDumpRequest`, `m_DumpStats` (its file
truncated), `Eng_Ext_SSD`. Abort sources (1582-1604): `m_Abort`, SIGINT, an `ABORT` file; no wall-clock limit yet.

## 7. Choices that change bits

End criteria checked on a wall-clock schedule after 60 s (unless `--exact-endcriteria`): unbroken runs stop at
machine-dependent steps, the fields at a given step are unaffected. Machine choices that do change bits: `Engine_CPU`'s
ISA (generic or AVX2+FMA, `OPENEMS_CPU_ISA`) and fast axis; the GPU backend (HIP bit-equal to the reference per
gpu_backend_reference.h:39-42; Metal within single precision); `OPENEMS_GPU_DUMPS`. **Unsure:** the GPU's blocked, fused
and split paths bit-identical (HIP's fused currents are a separate implementation, hip_cell_model.hip:74+).

## 8. Python `Run` (openEMS.pyx:655-716)

In process: chdir to the run folder (cleanup optional), kwargs to `--key[=val]` (`_SetLibraryArguments`, 589-620),
`SetupFDTD()` and `RunFDTD()` without the GIL; `SetAbort`, `RequestFDDump` from another thread. New options go in as kwargs.
