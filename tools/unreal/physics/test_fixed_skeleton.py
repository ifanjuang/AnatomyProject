import unittest
import numpy as np
from fixed_skeleton import FixedSkeleton
from xpbd_reference import ReferenceSolver, Edge


class FixedSkeletonTests(unittest.TestCase):
    def test_initial_pose_frozen_and_gravity_deforms_only_free_node(self):
        frame=np.eye(4)[None]
        frame[0,:3,3]=[0.,1.,0.]
        skeleton=FixedSkeleton.capture(frame)
        frame[0,1,3]=8.
        anchor=skeleton.targets([0],[[0.,0.,0.]])[0]
        solver=ReferenceSolver([anchor,anchor+[.1,0.,0.]],[0.,1.],
                               [Edge(0,1,.1,.001)])
        for _ in range(30):
            solver.step(1/300,gravity=(0.,-9.81,0.),anchors={0:tuple(anchor)})
        np.testing.assert_array_equal(solver.x[0],anchor)
        self.assertLess(solver.x[1][1],anchor[1])
        np.testing.assert_array_equal(skeleton.poses()[0,:3,3],[0.,1.,0.])

    def test_rigid_attachment_rotation(self):
        f=np.eye(4)[None]
        f[0,:3,:3]=[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]
        f[0,:3,3]=[1.,2.,3.]
        s=FixedSkeleton.capture(f)
        np.testing.assert_allclose(s.targets([0],[[1.,0.,0.]]),[[1.,3.,3.]])
        with self.assertRaises(ValueError):
            s.targets([-1],[[0.,0.,0.]])
        f[0,2,2]=2.
        with self.assertRaises(ValueError):
            FixedSkeleton.capture(f)
