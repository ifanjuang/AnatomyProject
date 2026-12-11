"""Numerical pipeline regression; only the hardware rasterizer is substituted.
This is NOT a physical rendering test or a model inference test.
"""
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
import torch

from qualify_asset import ROLES, STATUS, digest, grid_intrinsics, run


def center_compositor(means, quats, scales, opacities, features, view, K,
                      width, height, **kwargs):
    """Test-only front-to-back composition at projected centers.
    Actual gsplat coverage, Gaussian footprints and clipping tails are not modeled.
    """
    assert means.device.type == 'cpu'
    p = means.numpy()
    k = K[0].numpy()
    uv = p[:, :2] / p[:, 2, None] * np.diag(k)[:2] + k[:2, 2] - .5
    xy = np.rint(uv).astype(int)
    out = np.zeros((height, width, features.shape[1]), np.float32)
    alpha = np.zeros((height, width), np.float32)
    for i in np.argsort(p[:, 2], kind='stable'):
        x, y = xy[i]
        if (not 0 <= x < width or not 0 <= y < height
                or not kwargs['near_plane'] <= p[i, 2] <= kwargs['far_plane']):
            continue
        w = (1 - alpha[y, x]) * float(opacities[i])
        out[y, x] += w * features[i].numpy()
        alpha[y, x] += w
    return torch.from_numpy(out[None]), torch.from_numpy(alpha[None, ..., None]), {}


class AssetIntegrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def fixture(self, incompatible=False):
        root = self.root
        hw, rhw = (64, 80), (32, 40)
        h, w = rhw
        K = np.array([[80., 0, 39.25], [0, 82., 31.4], [0, 0, 1.]])
        Kr = grid_intrinsics(K, hw, rhw)
        v, u = np.indices(rhw)
        xy = np.column_stack((u.ravel(), v.ravel()))
        rays = np.column_stack(((xy - Kr[:2, 2]) / np.diag(Kr)[:2], np.ones(len(xy))))
        p = rays * 1.5
        self.layer_pixel = (20, 16)
        self.layer_index = self.layer_pixel[1]*w + self.layer_pixel[0]
        self.body_index = 12*w + 15
        self.shell_index = 12*w + 1
        self.far_index = len(p)
        # One extra center behind the same pixel: mixture, not calibration support.
        p = np.vstack((p, p[self.layer_index]*2))
        n = len(p)
        alpha = np.full(n, .95, np.float32)
        alpha[self.layer_index] = .6
        depth = np.full(len(xy), 2.)
        if incompatible:
            depth += .5*np.sin(xy[:, 0]*.7)
        observed = rays*depth[:, None]
        labels = np.full(len(xy), 3, np.uint8)  # Sapiens FACE, MHR head_neck.
        labels[xy[:, 0] < 4] = 23  # UPPER_CLOTHING, never admitted to body.
        labels[xy[:, 0] >= w-4] = 0  # Background.
        body = np.array([[-3.,-3,3],[6,-3,3],[-3,6,3]])
        Image.new('RGB',(hw[1],hw[0])).save(root/'image.png')
        source_K = K.copy()
        source_K[:2,2] += .5
        np.savez(root/'geometry.npz', means=p.astype(np.float32),
                 quats=np.tile([1.,0,0,0],(n,1)), scales=np.full((n,3),.005),
                 opacities=alpha, K=source_K, source_hw=hw)
        np.savez(root/'proxy.npz', body_surface=body, body_faces=[[0,1,2]],
                 body_region=np.full(3,2,np.int32))
        np.savez(root/'alignment.npz', pointmap_intrinsics=K)
        np.savez(root/'surface.npz', source_grid_xy=xy, vertices=observed,
                 normal_phys=np.tile([0.,0,1],(len(xy),1)), semantic_label=labels,
                 geometry_confidence=np.ones(len(xy)), alpha=np.ones(len(xy)))
        for key, meta in (
            ('proxy_meta',dict(schema='sphysics.physics_proxy.v1',scale=dict(global_scale_factor=1.5))),
            ('alignment_meta',dict(schema='sphysics.geometry_alignment.v1',source_size_hw=hw)),
            ('surface_meta',dict(schema='sphysics.surface_mesh.v1',raster_size_hw=rhw))):
            (root/(key+'.json')).write_text(json.dumps(meta))
        files={}
        for key in ROLES:
            path=root/(key+('.png' if key=='image' else '.json' if key.endswith('_meta') else '.npz'))
            files[key]=dict(path=path.name,sha256=digest(path))
        m=dict(schema='gs.qualify_input.v1',geometry_kind='native_npz',
               camera_local_meters=True,source_pixel_center=.5,files=files,
               shared_source_image_sha256=files['image']['sha256'],
               policy=dict(clip_m=[.1,10],window_m=[1,4],max_grid_error_px=.1,
                           depth=dict(max_std_m=.03),
                           calibration=dict(max_error_m=.01,max_reprojection_px=.5,block=4,min_samples=64),
                           correspondence=dict(max_offset_m=.03,max_observed_error_m=.03,
                                               max_reprojection_px=.5,min_confidence=.7)))
        path=root/'manifest.json'
        path.write_text(json.dumps(m))
        return path

    def test_numeric_chain(self):
        events=[]
        report=run(self.fixture(),self.root/'out',rasterize=center_compositor,log=events.append)
        self.assertEqual(events[0]['event'],'start')
        self.assertEqual(events[-1]['event'],'complete')
        self.assertTrue(report['surface_bindings_present'])
        self.assertIn('render_and_readback',report['stage_timings_s'])
        self.assertEqual(report['cuda_memory_by_stage'],{})
        self.assertTrue(report['accepted'],report)
        self.assertEqual(report['mode'],'scale')
        self.assertAlmostEqual(report['scale'],2.,places=6)
        self.assertGreater(report['binding_count'],500)
        self.assertEqual(report['renderer'],'mock')
        self.assertFalse(report['runtime_cache'])
        out=self.root/'out'
        with np.load(out/'depth_diagnostics.npz') as data:
            x,y=self.layer_pixel
            self.assertFalse(data['valid'][y,x])
            self.assertEqual(data['calibration_confidence'][y,x],0)
            self.assertAlmostEqual(data['target_m'][12,15],3.)
        with np.load(out/'binding_diagnostics.npz') as data:
            self.assertTrue(data['admitted'][self.body_index])
            self.assertEqual(data['face_ids'][self.body_index],0)
            self.assertEqual(data['status_code'][self.shell_index],STATUS.index('shell'))
            self.assertFalse(data['admitted'][self.shell_index])
            self.assertFalse(data['admitted'][self.far_index])
            self.assertEqual(data['face_ids'][self.far_index],-1)
        for key,sha in report['output_sha256'].items():
            self.assertEqual(digest(out/key),sha)

    def test_nonlinear_mismatch_rejects_chain(self):
        report=run(self.fixture(incompatible=True),self.root/'out',rasterize=center_compositor)
        self.assertFalse(report['accepted'],report)
        self.assertEqual(report['binding_count'],0)
        self.assertFalse((self.root/'out'/'binding_diagnostics.npz').exists())


if __name__=='__main__':
    unittest.main()
