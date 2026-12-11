import unittest,tempfile
from pathlib import Path
from PIL import Image
from camera import focal_metadata
class CameraTest(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.png'; Image.new('RGB',(120,80)).save(p); self.assertEqual(focal_metadata(p)['focal_px'],0)
    def test_equivalent(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.jpg'; im=Image.new('RGB',(360,240)); ex=im.getexif(); ex[41989]=35; im.save(p,exif=ex); self.assertAlmostEqual(focal_metadata(p)['focal_px'],350)
    def test_nested_fuji_exif_upright_preview(self):
        import json,subprocess,sys,math
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fuji.jpg'; out=Path(d)/'preview.png'
            im=Image.new('RGB',(624,416)); ex=im.getexif()
            ex[271]='FUJIFILM'; ex[272]='X-T3'; ex[274]=6
            ex[34665]={37386:35,41989:53,42036:'XF35mmF2 R WR',33437:2}
            im.save(p,exif=ex)
            result=json.loads(subprocess.check_output([sys.executable,str(Path(__file__).with_name('preview_media.py')),str(p),str(out)],text=True))
            self.assertEqual((result['width'],result['height']),(416,624))
            self.assertAlmostEqual(result['focal_px'],53*math.hypot(416,624)/math.hypot(36,24))
            self.assertTrue(result['has_exif']); self.assertEqual(result['focal_mm'],35)
            self.assertEqual(result['focal_eq_mm'],53); self.assertEqual(result['aperture'],2)
            self.assertEqual(result['lens_model'],'XF35mmF2 R WR'); self.assertEqual(result['camera_model'],'X-T3')
            with Image.open(out) as thumb:self.assertLess(thumb.width,thumb.height)
    def test_physical_only_is_not_equivalent(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.jpg'; im=Image.new('RGB',(360,240)); ex=im.getexif();ex[34665]={37386:35};im.save(p,exif=ex)
            m=focal_metadata(p);self.assertEqual(m['focal_px'],0);self.assertEqual(m['focal_mm'],35);self.assertTrue(m['has_exif'])
if __name__=='__main__': unittest.main()
