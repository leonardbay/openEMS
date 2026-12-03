"""A run in slices (--stop-at, --resume) against the same run unbroken.

A small board -- PML on every side, FR-4 with loss, copper as conducting sheets,
a lumped port, a lumped L and a lumped C -- with a time-domain NF2FF box and a
frequency-domain field dump, 3005 timesteps (not a multiple of the probes'
interval, so the last slice ends between two samples). It runs unbroken, then in
slices stopped at 1, 1001, 2003 and 3002 timesteps, each slice a process of its
own resuming from the state the one before saved. Every output file -- the
probes' time-domain files, every dataset of the HDF5 dumps -- must equal the
unbroken run's bit for bit. The engine is the runner's (OPENEMS_ENGINE).
"""
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

NRTS = 3005
STOPS = [1, 1001, 2003, 3002]


def build():
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    fdtd = openEMS(NrTS=NRTS, EndCriteria=0)
    fdtd.SetGaussExcite(1.5e9, 1.2e9)
    fdtd.SetBoundaryCond(['PML_8'] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    grid = csx.GetGrid()
    grid.SetDeltaUnit(1e-3)
    grid.SetLines('x', np.linspace(-30, 30, 31))
    grid.SetLines('y', np.linspace(-30, 30, 31))
    grid.SetLines('z', np.r_[np.linspace(-24, -2, 12), -1.0, 0.0, np.linspace(2, 24, 12)])
    csx.AddMaterial('FR4', epsilon=4.4, kappa=0.005).AddBox([-16, -16, -1], [16, 16, 0], priority=1)
    copper = csx.AddConductingSheet('copper', conductivity=5.8e7, thickness=35e-6)
    copper.AddBox([-8, -8, 0], [8, 8, 0], priority=10)
    copper.AddBox([-16, -16, -1], [16, 16, -1], priority=10)
    csx.AddLumpedElement('C1', ny='z', caps=True, C=1e-12, R=0.5, LEtype=1).AddBox([6, 6, -1], [6, 6, 0], priority=50)
    csx.AddLumpedElement('L1', ny='z', caps=True, L=10e-9, LEtype=0).AddBox([-6, 6, -1], [-6, 6, 0], priority=50)
    fdtd.AddLumpedPort(1, 50, [0, -6, -1], [0, -6, 0], 'z', 1.0, priority=60)
    fdtd.CreateNF2FFBox()   # no frequency: dumped in the time domain
    csx.AddDump('J_top', dump_type=13, dump_mode=0, file_type=1, frequency=[1.5e9]).AddBox([-16, -16, 0], [16, 16, 0])
    return fdtd


def run_slice(path, stop, resume):
    """One slice in this process: stopped at `stop` (0: to the end), resumed from the state of the one before"""
    kw = {}
    if stop:
        kw['stop_at'] = stop
    if resume:
        kw['resume'] = 'checkpoint.oems'
    fdtd = build()
    fdtd.Run(path, **kw)
    sys.exit(3 if fdtd.Stopped() else 0)


def text_lines(path):
    # a probe file's first line holds its date
    with open(path, errors='replace') as f:
        return [ln for ln in f.read().splitlines() if 'by openEMS' not in ln]


def compare(a, b):
    import h5py
    names = sorted(n for n in os.listdir(a) if n not in ('checkpoint.oems',) and not n.endswith('.tmp'))
    assert names == sorted(n for n in os.listdir(b) if n not in ('checkpoint.oems',) and not n.endswith('.tmp')), \
        'the two runs wrote different files'
    for n in names:
        pa, pb = os.path.join(a, n), os.path.join(b, n)
        if os.path.isdir(pa):
            continue
        if n.endswith('.h5'):
            with h5py.File(pa, 'r') as fa, h5py.File(pb, 'r') as fb:
                sets = []
                fa.visititems(lambda k, v: sets.append(k) if isinstance(v, h5py.Dataset) else None)
                assert sets, n + ' holds no dataset'
                for k in sets:
                    assert k in fb, '{}: {} missing in the sliced run'.format(n, k)
                    assert np.array_equal(fa[k][()], fb[k][()]), '{}: {} differs'.format(n, k)
        else:
            assert text_lines(pa) == text_lines(pb), n + ' differs'
    return names


def main():
    if len(sys.argv) == 4 and sys.argv[1] == '--slice':
        run_slice(sys.argv[2], int(sys.argv[3]), os.path.exists(os.path.join(sys.argv[2], 'checkpoint.oems')))

    base = os.path.join(tempfile.gettempdir(), 'Resume_Slices')
    shutil.rmtree(base, ignore_errors=True)
    whole, sliced = os.path.join(base, 'unbroken'), os.path.join(base, 'sliced')
    os.makedirs(base)

    fdtd = build()
    fdtd.Run(whole)
    assert not fdtd.Stopped(), 'an unbroken run stopped'

    codes = []
    for stop in STOPS + [0]:
        codes.append(subprocess.run([sys.executable, os.path.abspath(__file__), '--slice', sliced, str(stop)]).returncode)
    assert codes == [3] * len(STOPS) + [0], 'the slices exited with {} (3: stopped, 0: done)'.format(codes)

    names = compare(whole, sliced)
    print('PASS: {} slices equal the unbroken run bit for bit ({} files)'.format(len(STOPS) + 1, len(names)))


if __name__ == '__main__':
    main()
