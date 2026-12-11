import json,tempfile,unittest
from pathlib import Path
import numpy as np
from PIL import Image
from back_anchor_control import prepare
from back_anchor_validate import validate

class BackAnchorControlTests(unittest.TestCase):
    def _fixture(self,root):
        h,w=120,80;rgb=np.zeros((h,w,3),np.uint8);rgb[:]=80
        mask=np.zeros((h,w),np.uint8);mask[15:110,24:56]=255;mask[5:28,30:50]=255
        # Reliable source lateral cue: screen-left of subject brighter.
        rgb[:, :40]=180;rgb[:,40:]=60
        Image.fromarray(rgb).save(root/'source.png');Image.fromarray(mask).save(root/'mask.png')
        return root/'source.png',root/'mask.png'
    def test_prepare_controls_and_prompt(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);src,mask=self._fixture(r);m=prepare(src,mask,r/'ctrl')
            self.assertTrue(Path(m['controls']['silhouette_image']).is_file());self.assertTrue(Path(m['controls']['head_control_image']).is_file())
            self.assertIn('ONLY THE CAMERA MOVES',m['prompt']);self.assertEqual(m['policy']['lighting'],'world_locked')
            orig=np.asarray(Image.open(mask))>=128;strict=np.asarray(Image.open(m['controls']['silhouette_strict']))>=128
            self.assertTrue(np.array_equal(strict,np.fliplr(orig)))
    def test_validation_accepts_geometry_and_flipped_lighting(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);src,mask=self._fixture(r);m=prepare(src,mask,r/'ctrl');target=Path(m['controls']['silhouette_image'])
            gm=r/'generated-mask.png';Image.open(target).save(gm)
            # Rear image has opposite screen-side brightness cue.
            im=np.zeros((120,80,3),np.uint8);im[:,:40]=60;im[:,40:]=180;Image.fromarray(im).save(r/'rear.png')
            v=validate(r/'ctrl'/'back-anchor-control.json',r/'rear.png',gm)
            self.assertTrue(v['accepted'],v)
    def test_validation_rejects_screen_locked_lighting(self):
        with tempfile.TemporaryDirectory() as td:
            r=Path(td);src,mask=self._fixture(r);m=prepare(src,mask,r/'ctrl');target=Path(m['controls']['silhouette_image']);Image.open(target).save(r/'gm.png')
            # Same screen-side lighting as source => obvious screen-locked cue.
            im=np.zeros((120,80,3),np.uint8);im[:,:40]=180;im[:,40:]=60;Image.fromarray(im).save(r/'rear.png')
            v=validate(r/'ctrl'/'back-anchor-control.json',r/'rear.png',r/'gm.png',strict_lighting=True)
            self.assertFalse(v['accepted']);self.assertIn('screen_locked_lighting',v['failures'])
if __name__=='__main__':unittest.main()
