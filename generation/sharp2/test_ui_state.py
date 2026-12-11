import unittest,json, tempfile
from pathlib import Path
from types import SimpleNamespace
from ui_state import lens_get,lens_set,marker,loupe_geometry,Progress,PREFIX
from engine import known_frame_total

class UIStateTests(unittest.TestCase):
    def test_slider_clamp_and_order(self):
        s=lens_set('0,0,0,0,0','p1',.02)
        s=lens_set(s,'k1',-99)
        self.assertEqual(s,'-0.5,0,0.02,0,0');self.assertEqual(lens_get(s,'p1'),.02)
        with self.assertRaises(ValueError):lens_set(s,'k1',float('nan'))
    def test_marker_position_and_validation(self):
        self.assertEqual(marker('500,250',1001,501),(50.,50.))
        self.assertEqual(marker('1000,500',1001,501),(100.,100.))
        for t in ('','nan,1','-1,0','1001,0','1,2,3'):self.assertIsNone(marker(t,1001,501))
    def test_loupe_centers_on_hover(self):
        w,h,x,y=loupe_geometry(.25,.75,320,180,220,132,4)
        self.assertEqual((w,h),(1280,720));self.assertEqual((x+.25*w,y+.75*h),(110,66))
    def test_progress_unknown_and_complete(self):
        p=Progress();self.assertTrue(p.update(PREFIX+json.dumps(dict(phase='depth',done=3,total=None))))
        self.assertIsNone(p.total);self.assertEqual(p.percent,0);self.assertIn('3 frames',p.label)
        self.assertTrue(p.update(PREFIX+json.dumps(dict(phase='sharp',done=1,total=4))));self.assertEqual(p.percent,25)
        self.assertFalse(p.update(PREFIX+'{"phase":"sharp","done":5,"total":4}'));self.assertEqual(p.percent,25)
        self.assertTrue(p.update(PREFIX+'{"phase":"sharp","done":4,"total":4,"complete":true}'));self.assertEqual(p.percent,100)
    def test_frame_totals(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for i in range(7):(root/f'{i}.png').touch()
            a=SimpleNamespace(start=1,end=5,step=2)
            self.assertEqual(known_frame_total(root,a),3);self.assertIsNone(known_frame_total(root/'video.mp4',a))
            a.start=0;self.assertEqual(known_frame_total(root/'1.png',a),1)

    def test_cpu_lens_preview(self):
        import numpy as np
        from PIL import Image
        from lens_preview import preview
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); a=np.arange(20*30*3,dtype=np.uint8).reshape(20,30,3)
            src=root/'source.png';out=root/'out.png';Image.fromarray(a).save(src)
            preview(src,out,30,'-0.1,0,0,0,0')
            with Image.open(out) as im:self.assertFalse(np.array_equal(a,np.asarray(im)))
            with self.assertRaises(ValueError):preview(src,out,30,'0.3,0,0,0,0')
