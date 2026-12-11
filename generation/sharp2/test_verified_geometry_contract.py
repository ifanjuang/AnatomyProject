import json
import math
import sys
import tempfile
import types
import unittest
from pathlib import Path

import numpy as np

from colmap_multiview import rotation_to_qvec
from engine import resize_source
from geometry import unproject
from metric_contract import injection_scale_diagnostic
from semantic_geometry import refine as semantic_refine
from surface_footprint import footprints


class VerifiedGeometryContractTests(unittest.TestCase):
    def test_resize_focal_preserves_camera_rays(self):
        rgb=np.zeros((600,1000,3),np.uint8)
        f0=800.0
        small,f1=resize_source(rgb,f0,0.15)
        h1,w1=small.shape[:2]
        self.assertAlmostEqual(f1/f0,w1/1000.0,places=12)
        # Same normalized location in both images must keep the same ray slope.
        u0=.73*(1000-1); v0=.31*(600-1)
        u1=.73*(w1-1); v1=.31*(h1-1)
        x0=(u0-(1000-1)/2)/f0; y0=(v0-(600-1)/2)/f0
        x1=(u1-(w1-1)/2)/f1; y1=(v1-(h1-1)/2)/f1
        # Integer resize dimensions introduce sub-pixel rounding only.
        self.assertAlmostEqual(x0,x1,delta=2e-3)
        self.assertAlmostEqual(y0,y1,delta=2e-3)

    def test_depth_unprojection_is_camera_z_not_ray_distance(self):
        d=np.full((3,5),4.0,np.float32)
        p=unproject(d,100.0)
        np.testing.assert_allclose(p[...,2],4.0)
        np.testing.assert_allclose(p[1,2],[0,0,4],atol=1e-7)

    def test_measured_injection_scale_drives_correction(self):
        d=np.linspace(1.,10.,10000)
        for k in (3.2,3.4,3.8):
            layer0=d*k
            r=injection_scale_diagnostic(np.concatenate([layer0,layer0*1.04]),d)
            self.assertEqual(r['status'],'passed')
            self.assertAlmostEqual(r['measured_distribution_scale'],k,places=10)
            self.assertAlmostEqual(r['applied_correction'],1.0/k,places=10)

    def test_nonuniform_injection_scale_fails_closed(self):
        d=np.linspace(1.,10.,10000)
        # Quantile-dependent distortion, not a uniform scale.
        layer0=d*(2.5+0.25*d)
        r=injection_scale_diagnostic(np.concatenate([layer0,layer0]),d)
        self.assertEqual(r['status'],'warning')
        self.assertIsNone(r['applied_correction'])

    def test_marigold_facing_normal_is_canonicalized_before_geometry_use(self):
        d=np.full((20,30),3,np.float32)
        # Converted Marigold front-facing normal in OpenCV is -Z.
        n=np.zeros((*d.shape,3),np.float32); n[...,2]=-1
        out,report=semantic_refine(d,100,n)
        np.testing.assert_allclose(out,d)
        self.assertGreaterEqual(report['corrected_fraction'],0.0)

    def test_direct_gs_footprint_is_uniform_scale_covariant(self):
        d=np.full((64,80),5.0,np.float32); valid=np.ones_like(d,bool)
        x=np.array([20,40,60]); y=np.array([20,32,44]); w=np.array([2,3,4]); h=np.array([2,3,4])
        s1,q1=footprints(d,valid,x,y,w,h,500.0)
        s2,q2=footprints(d*2.5,valid,x,y,w,h,500.0)
        np.testing.assert_allclose(s2,s1*2.5,rtol=2e-6,atol=1e-8)
        # Uniform world scaling must not change orientation. q and -q are equivalent.
        self.assertTrue(np.all(np.abs(np.sum(q1*q2,axis=1))>1-1e-6))

    def test_colmap_quaternion_roundtrip_nontrivial_rotation(self):
        a=math.radians(37.0); c,s=math.cos(a),math.sin(a)
        R=np.array([[c,0,s],[0,1,0],[-s,0,c]],float)
        qw,qx,qy,qz=rotation_to_qvec(R)
        # Standard COLMAP Hamilton qvec -> rotation matrix.
        R2=np.array([
            [1-2*qy*qy-2*qz*qz, 2*qx*qy-2*qz*qw, 2*qx*qz+2*qy*qw],
            [2*qx*qy+2*qz*qw, 1-2*qx*qx-2*qz*qz, 2*qy*qz-2*qx*qw],
            [2*qx*qz-2*qy*qw, 2*qy*qz+2*qx*qw, 1-2*qx*qx-2*qy*qy],
        ])
        np.testing.assert_allclose(R2,R,atol=1e-10)


class PycolmapQualityGateTests(unittest.TestCase):
    def _run_fake(self,before,after):
        import pycolmap_refine
        class Opt:
            def __init__(self):
                self.refine_focal_length=True; self.refine_principal_point=True
                self.refine_extra_params=True; self.refine_points3D=False
                self.min_track_length=0; self.print_summary=True
        class Rec:
            def __init__(self,path): self.calls=0
            def num_points3D(self): return 100
            def num_reg_images(self): return 4
            def compute_mean_reprojection_error(self):
                self.calls+=1; return before if self.calls==1 else after
            def write(self,path): Path(path,'written.marker').write_text('ok')
        fake=types.SimpleNamespace(Reconstruction=Rec,BundleAdjustmentOptions=Opt,
                                   bundle_adjustment=lambda rec,opt:'fake-summary')
        old=sys.modules.get('pycolmap');sys.modules['pycolmap']=fake
        try:
            with tempfile.TemporaryDirectory() as td:
                src=Path(td,'src');src.mkdir();dst=Path(td,'dst')
                r=pycolmap_refine.refine(src,dst)
                return r,dst.exists()
        finally:
            if old is None: sys.modules.pop('pycolmap',None)
            else: sys.modules['pycolmap']=old

    def test_ba_regression_is_rejected_and_not_written(self):
        r,exists=self._run_fake(1.0,1.2)
        self.assertFalse(r['accepted']);self.assertFalse(exists)
        self.assertEqual(r['reason'],'reprojection_regressed_or_nonfinite')

    def test_ba_improvement_is_accepted(self):
        r,exists=self._run_fake(1.0,.8)
        self.assertTrue(r['accepted']);self.assertTrue(exists)
        self.assertFalse(r['refine_focal_length'])


class InstallationAndUxContractTests(unittest.TestCase):
    def test_semantic_installer_uses_uv_and_hub_v1_compatible_stack(self):
        root=Path(__file__).parent
        s=(root/'semantic-deps.ps1').read_text(encoding='utf-8')
        self.assertIn('uv pip install --python',s)
        self.assertNotIn('-m pip install',s)
        from engine_registry import load_registry
        self.assertIn('$Sharp2Registry.semantic_packages',s)
        self.assertTrue({'transformers==5.24.1','diffusers==0.43.0','huggingface-hub>=1.32,<2'} <= set(load_registry()['semantic_packages']))

    def test_ui_no_longer_claims_manual_only_import(self):
        s=Path(__file__).with_name('panel.rml').read_text(encoding='utf-8')
        self.assertNotIn('Automatic scene insertion remains disabled',s)
        self.assertIn('previous GS is hidden only after a successful import',s)

    def test_validate_can_skip_optional_semantics(self):
        py=Path(__file__).with_name('validate.py').read_text(encoding='utf-8')
        ps=Path(__file__).with_name('validate.ps1').read_text(encoding='utf-8')
        self.assertIn('--skip-semantic',py);self.assertIn('SkipSemantic',ps)

if __name__=='__main__':
    unittest.main()
