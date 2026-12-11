import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from splatreg_refine import _rigid_from_pose_scale, evaluate_guard, heldout_geometry


class SplatRegGuardTests(unittest.TestCase):
    def test_pose_scale_to_candidate_target_transform(self):
        r={"accepted":True,"anchor_from_candidate_R":np.eye(3).tolist(),"anchor_from_candidate_t_m":[.2,-.1,.05]}
        T=_rigid_from_pose_scale(r)
        self.assertTrue(np.allclose(T[:3,:3],np.eye(3)))
        self.assertTrue(np.allclose(T[:3,3],[.2,-.1,.05]))

    def test_heldout_prefers_correct_alignment(self):
        rng=np.random.default_rng(4)
        tgt=rng.normal(size=(600,3))*.1
        source=tgt-np.array([.04,0,0])
        Tgood=np.eye(4);Tgood[0,3]=.04
        Tbad=np.eye(4)
        good=heldout_geometry(source,tgt,Tgood,samples=500)
        bad=heldout_geometry(source,tgt,Tbad,samples=500)
        self.assertLess(good['median'],bad['median'])
        self.assertLess(good['p90'],bad['p90'])

    def test_guard_accepts_small_verified_correction(self):
        T0=np.eye(4);T1=np.eye(4);T1[0,3]=.002
        info={"covariance":np.eye(6)*1e-5,"ambiguous":False}
        g=evaluate_guard(T0,T1,{"median":.010,"p90":.030},{"median":.008,"p90":.025},info,
                         converged=True,target_extent=1.0)
        self.assertTrue(g['accepted'],g)

    def test_guard_rejects_large_correction(self):
        T0=np.eye(4);T1=np.eye(4);a=np.deg2rad(12);T1[:3,:3]=[[np.cos(a),0,np.sin(a)],[0,1,0],[-np.sin(a),0,np.cos(a)]]
        info={"covariance":np.eye(6)*1e-5,"ambiguous":False}
        g=evaluate_guard(T0,T1,{"median":.010,"p90":.030},{"median":.007,"p90":.024},info,
                         converged=True,target_extent=1.0)
        self.assertFalse(g['accepted']);self.assertIn('correction_rotation_too_large',g['reasons'])

    def test_guard_rejects_ambiguous_or_singular(self):
        T=np.eye(4)
        g=evaluate_guard(T,T,{"median":.01,"p90":.02},{"median":.009,"p90":.019},
                         {"covariance":None,"ambiguous":True},converged=True,target_extent=1.0)
        self.assertFalse(g['accepted']);self.assertIn('splatreg_ambiguous',g['reasons']);self.assertIn('covariance_unreliable',g['reasons'])

    def test_guard_rejects_heldout_tail_regression(self):
        T=np.eye(4)
        g=evaluate_guard(T,T,{"median":.01,"p90":.02},{"median":.009,"p90":.03},
                         {"covariance":np.eye(6)*1e-5,"ambiguous":False},converged=True,target_extent=1.0)
        self.assertFalse(g['accepted']);self.assertIn('heldout_tail_regressed',g['reasons'])

if __name__=='__main__':unittest.main()
