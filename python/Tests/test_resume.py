# -*- coding: utf-8 -*-
"""The run in slices from Python: Run()'s max_seconds, stop_at, checkpoint and resume, and Stopped(). That a sliced
run's results equal an unbroken run's is Resume_Slices.py's job (run_testsuite.py)."""

import os
import tempfile
import unittest

import numpy as np

from CSXCAD import ContinuousStructure
from openEMS.openEMS import openEMS


def _build(nrts=60):
    fdtd = openEMS(NrTS=nrts, EndCriteria=0)
    fdtd.SetGaussExcite(1e9, 1e9)
    fdtd.SetBoundaryCond(['PEC'] * 6)
    csx = ContinuousStructure()
    fdtd.SetCSX(csx)
    grid = csx.GetGrid()
    grid.SetDeltaUnit(1e-3)
    for ax in 'xyz':
        grid.SetLines(ax, np.linspace(-10, 10, 11))
    csx.AddExcitation('exc', exc_type=0, exc_val=[0, 0, 1]).AddBox([0, 0, -2], [0, 0, 2])
    csx.AddProbe('ut', 0).AddBox([4, 4, -2], [4, 4, 2])
    return fdtd


class Test_Resume(unittest.TestCase):
    def setUp(self):
        self.cwd = os.getcwd()   # Run() changes into sim_path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, 'sim')

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def test_not_stopped_before_a_run(self):
        self.assertFalse(_build().Stopped())

    def test_stop_and_resume(self):
        # the model built again in this process: CSXCAD's random display colours differ, the simulation doesn't
        fdtd = _build()
        self.assertIsNone(fdtd.Run(self.path, stop_at=20))
        self.assertTrue(fdtd.Stopped())
        self.assertTrue(os.path.isfile(os.path.join(self.path, 'checkpoint.oems')))
        fdtd = _build()
        self.assertIsNone(fdtd.Run(self.path, resume='checkpoint.oems'))
        self.assertFalse(fdtd.Stopped())

    def test_checkpoint_file(self):
        fdtd = _build()
        fdtd.Run(self.path, stop_at=20, checkpoint='state.oems')
        self.assertTrue(fdtd.Stopped())
        self.assertTrue(os.path.isfile(os.path.join(self.path, 'state.oems')))
        self.assertFalse(os.path.exists(os.path.join(self.path, 'checkpoint.oems')))
        fdtd = _build()
        fdtd.Run(self.path, resume='state.oems', checkpoint='state.oems')
        self.assertFalse(fdtd.Stopped())

    def test_options_of_none_are_left_out(self):
        fdtd = _build()
        fdtd.Run(self.path, max_seconds=None, stop_at=None, resume=None)
        self.assertFalse(fdtd.Stopped())
        self.assertFalse(os.path.exists(os.path.join(self.path, 'checkpoint.oems')))

    def test_cleanup_with_resume_raises(self):
        os.mkdir(self.path)
        probe = os.path.join(self.path, 'ut')
        open(probe, 'w').close()
        with self.assertRaises(ValueError):
            _build().Run(self.path, cleanup=True, resume='checkpoint.oems')
        self.assertTrue(os.path.exists(probe), 'the refused Run() deleted a file')

    def test_another_model_is_refused(self):
        _build().Run(self.path, stop_at=20)
        with self.assertRaisesRegex(RuntimeError, 'resume'):
            _build(nrts=80).Run(self.path, resume='checkpoint.oems')


    def test_overflowed_slice_saves_no_state(self):
        # fields that overflowed before the stop end the slice with the error of an unbroken run, and no state is
        # saved to resume: at five times the largest stable timestep they overflow within 20 timesteps, and the stop
        # at 100 comes before the first look at the energy, once per period of the sine (500 timesteps)
        fdtd = _build(nrts=1000)
        fdtd.SetTimeStep(2e-11)
        fdtd.SetSinusExcite(1e8)
        with self.assertRaisesRegex(RuntimeError, 'unstable'):
            fdtd.Run(self.path, stop_at=100)
        self.assertFalse(fdtd.Stopped())
        self.assertFalse(os.path.exists(os.path.join(self.path, 'checkpoint.oems')))

if __name__ == '__main__':
    unittest.main()
