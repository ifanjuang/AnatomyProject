import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from nedo_case import compression_case
from xpbd_case_runner import build_reference, simulate, run
from compare_mechanical_rollouts import compare, digest


class CommonSolverCaseTests(unittest.TestCase):
    def setUp(self):
        self.c=compression_case(steps=5,cells=2,strain=.02)

    def test_mass_and_rest_parameters(self):
        solver,mass=build_reference(self.c)
        x,t=self.c["rest"],self.c["tets"]
        volume=np.linalg.det((x[t[:,1:]]-x[t[:,:1]]).transpose(0,2,1))/6
        self.assertAlmostEqual(mass.sum(),float(np.dot(volume,self.c["density"])))
        self.assertEqual(len(solver.tets),len(t))
        self.assertTrue(all(e.compliance>0 for e in solver.edges))
        np.testing.assert_array_equal(np.array(solver.w)==0,self.c["pinned"])

    def test_rest_invariance(self):
        c=dict(self.c,pin_targets=np.repeat(self.c["pin_targets"][:1],6,axis=0))
        y,r=simulate(c,iterations=3)
        self.assertTrue(r["accepted"],r)
        np.testing.assert_allclose(y,np.repeat(c["initial"][None],6,axis=0),atol=1e-12)

    def test_compression(self):
        y,r=simulate(self.c,iterations=12)
        self.assertTrue(r["accepted"],r)
        self.assertEqual(r["steps"],5)
        np.testing.assert_allclose(y[:,self.c["pinned"]],self.c["pin_targets"],atol=1e-12)

    def test_comparison_and_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"case.npz"
            np.savez(p,**self.c)
            a=root/"a"
            b=root/"b"
            run(p,a,iterations=6)
            run(p,b,iterations=6)
            q=compare(p,a,b)
            self.assertTrue(q["both_qualified"])
            self.assertEqual(q["free_node_rms_difference_m"],0.)
            path=b/"mechanical_rollout.npz"
            with np.load(path,allow_pickle=False) as archive:
                payload=dict(archive)
            payload["tets"]=payload["tets"][:,[0,2,1,3]]
            np.savez(path,**payload)
            with self.assertRaises(ValueError):
                compare(p,a,b)
            report=json.loads((b/"report.json").read_text())
            report["rollout_sha256"]=digest(path)
            (b/"report.json").write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                compare(p,a,b)

    def test_reject_incomplete_trajectory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            p=root/"case.npz"
            np.savez(p,**self.c)
            a=root/"a"
            b=root/"b"
            run(p,a,iterations=6)
            run(p,b,iterations=6)
            path=b/"mechanical_rollout.npz"
            with np.load(path,allow_pickle=False) as archive:
                payload=dict(archive)
            payload["positions"]=payload["positions"][:-1]
            payload["times"]=payload["times"][:-1]
            np.savez(path,**payload)
            report=json.loads((b/"report.json").read_text())
            report["rollout_sha256"]=digest(path)
            report["steps"]-=1
            (b/"report.json").write_text(json.dumps(report))
            self.assertFalse(compare(p,a,b)["both_qualified"])
