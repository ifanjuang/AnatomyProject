import unittest
import numpy as np
from gs_correspondence import associate, associate_proxy
from unittest.mock import patch
from types import ModuleType

class CorrespondenceTests(unittest.TestCase):
    def setUp(self):
        self.K=np.array([[4.,0,2],[0,4,2],[0,0,1]])
        self.x=np.array([[-1.,-1,2],[1,-1,2],[-1,1,2]])
        self.f=np.array([[0,1,2]])
        xy=np.array([(u,v) for v in range(5) for u in range(5)])
        self.surface=dict(source_grid_xy=xy,vertices=np.column_stack(((xy-2)*.5,np.full(len(xy),2.))),normal_phys=np.tile([0,0,1.],(len(xy),1)),semantic_label=np.ones(len(xy),int),geometry_confidence=np.ones(len(xy)),alpha=np.ones(len(xy)))
        self.p=np.array([[-.5,-.5,2.],[-.25,-.25,2.]])
        self.compat=np.array([[False,False,False],[False,True,False],[False,False,False]])
    def run_assoc(self,**kw):
        args=dict(centers=self.p,source_K=self.K,target_K=self.K,source_hw=(5,5),scale=1.,rotation=np.eye(3),translation=np.zeros(3),body=self.x,faces=self.f,regions=[1,1,1],face_map=np.zeros((5,5),int),surface=self.surface,body_labels={1},shell_labels={2},compatible=self.compat,max_offset_m=.1,max_observed_error_m=.4)
        args.update(kw); return associate(**args)
    def test_subpixel(self):
        a=self.run_assoc(); self.assertEqual(a.status.tolist(),['body','body']); np.testing.assert_allclose(a.barycentric@self.x,self.p); np.testing.assert_array_equal(a.centers_m,self.p)
    def test_scale(self):
        a=self.run_assoc(centers=self.p*.5,scale=2.); self.assertTrue((a.status=='body').all()); np.testing.assert_allclose(a.centers_m,self.p)
    def test_projection(self):
        a=self.run_assoc(translation=[1.,0,0],max_reprojection_px=.1); self.assertTrue((a.status=='projection').all())
    def test_shell(self):
        self.surface['semantic_label'][:]=2; a=self.run_assoc(); self.assertTrue((a.status=='shell').all()); self.assertTrue((a.face_ids==-1).all())
    def test_anatomy(self):
        a=self.run_assoc(regions=[2,2,2]); self.assertTrue((a.status=='anatomy').all())
    def test_depth(self):
        self.surface['vertices'][:,2]+=1.; self.assertTrue((self.run_assoc().status=='observed_distance').all())
    def test_normal(self):
        self.surface['normal_phys'][:]=[1,0,0]; self.assertTrue((self.run_assoc().status=='normal').all())
    def test_low_evidence(self):
        self.surface['geometry_confidence'][:]=.3; self.assertTrue((self.run_assoc().status=='low_evidence').all())
    def test_boundary(self):
        self.surface['semantic_label'][12]=2; a=self.run_assoc(); self.assertEqual(a.status.tolist(),['body','low_evidence'])
    def test_ray_miss(self):
        a=self.run_assoc(centers=[[.5,.5,2.]]); self.assertEqual(a.status.tolist(),['ray_miss'])
    def test_missing_face(self):
        a=self.run_assoc(face_map=np.full((5,5),-1)); self.assertTrue((a.status=='no_face').all())
    def test_chunk_order(self):
        p=np.vstack((self.p,[[np.nan,0,1.]],self.p[::-1])); a=self.run_assoc(centers=p,chunk_size=1); b=self.run_assoc(centers=p,chunk_size=9); np.testing.assert_array_equal(a.status,b.status); np.testing.assert_array_equal(a.face_ids,b.face_ids); np.testing.assert_allclose(a.barycentric,b.barycentric)
    def test_bad_registration(self):
        with self.assertRaises(ValueError): self.run_assoc(rotation=np.diag([-1,1,1]))
    def test_duplicate_pixel(self):
        self.surface['source_grid_xy'][1]=self.surface['source_grid_xy'][0]
        with self.assertRaises(ValueError): self.run_assoc()
    def test_offset(self):
        self.assertTrue((self.run_assoc(body=self.x*1.1).status=='body_offset').all())

    def test_proxy_adapter_contract(self):
        # Mock only the existing upstream API; assert correct scale and size.
        worker=ModuleType('sphysics.workers.physics_proxy')
        worker.BODY_LABELS={1}; worker.SHELL_LABELS={2}; worker.REGION_NAMES=['unknown','body','other']
        worker.semantic_region_penalty=lambda label,regions,np: np.where(regions==1,0.,.45)
        seen=[]
        def raster(body,faces,K,W,H,w,h,np):
            seen.append((W,H,w,h)); np.testing.assert_array_equal(body,self.x)
            return np.zeros((h,w),int),None,None
        worker.rasterize_mhr_projection=raster
        proxy=dict(body_surface=self.x,body_faces=self.f,body_region=[1,1,1])
        pm=dict(schema='sphysics.physics_proxy.v1',scale=dict(global_scale_factor=2.))
        am=dict(schema='sphysics.geometry_alignment.v1',source_size_hw=[5,5])
        sm=dict(schema='sphysics.surface_mesh.v1',raster_size_hw=[5,5])
        surface=dict(self.surface,vertices=self.surface['vertices']*.5)
        with patch.dict('sys.modules',{'sphysics.workers.physics_proxy':worker}):
            a=associate_proxy(self.p*.5,self.K,(5,5),2.,np.eye(3),np.zeros(3),proxy,pm,dict(pointmap_intrinsics=self.K),am,surface,sm,max_offset_m=.1,max_observed_error_m=.4)
            self.assertTrue((a.status=='body').all()); self.assertEqual(seen,[(5,5,5,5)])
            with self.assertRaises(ValueError):
                associate_proxy(self.p,self.K,(7,5),1.,np.eye(3),np.zeros(3),proxy,pm,dict(pointmap_intrinsics=self.K),am,surface,sm,max_offset_m=.1,max_observed_error_m=.4)

if __name__=='__main__': unittest.main()
