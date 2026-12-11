import tempfile,unittest
from pathlib import Path
import numpy as np
from refine_prune_adapter import restore_nonvertex_elements

class RefineAdapterTests(unittest.TestCase):
    def test_preserves_nonvertex_elements_and_schema(self):
        try: from plyfile import PlyData,PlyElement
        except ImportError: self.skipTest('plyfile not installed')
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            v=np.zeros(5,dtype=[('x','f4'),('y','f4'),('z','f4'),('opacity','f4'),('scale_0','f4'),('scale_1','f4'),('scale_2','f4'),('rot_0','f4'),('rot_1','f4'),('rot_2','f4'),('rot_3','f4')])
            meta=np.zeros(1,dtype=[('focal','f4'),('width','i4')]);meta['focal']=123.;meta['width']=640
            PlyData([PlyElement.describe(v,'vertex'),PlyElement.describe(meta,'intrinsic')],text=False).write(str(d/'src.ply'))
            PlyData([PlyElement.describe(v[:3],'vertex')],text=False).write(str(d/'pruned.ply'))
            r=restore_nonvertex_elements(d/'src.ply',d/'pruned.ply',d/'out.ply')
            out=PlyData.read(str(d/'out.ply'), mmap=False)
            self.assertEqual(len(out['vertex'].data),3);self.assertEqual(out.elements[1].name,'intrinsic')
            self.assertEqual(float(out['intrinsic'].data['focal'][0]),123.)
            self.assertEqual(r['removed_vertices'],2)

    def test_rejects_vertex_schema_change(self):
        try: from plyfile import PlyData,PlyElement
        except ImportError: self.skipTest('plyfile not installed')
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);a=np.zeros(3,dtype=[('x','f4'),('y','f4')]);b=np.zeros(2,dtype=[('x','f4')])
            PlyData([PlyElement.describe(a,'vertex')]).write(str(d/'a.ply'));PlyData([PlyElement.describe(b,'vertex')]).write(str(d/'b.ply'))
            with self.assertRaises(ValueError):restore_nonvertex_elements(d/'a.ply',d/'b.ply',d/'o.ply')
if __name__=='__main__':unittest.main()
