import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from multiview_splatreg import augment_edges


class BatchSplatRegTests(unittest.TestCase):
    def test_missing_metric_pose_is_skip_not_reject(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/'a.ply').write_bytes(b'x');(d/'b.ply').write_bytes(b'x')
            edges=d/'edges.json';edges.write_text(json.dumps({'images':['a','b'],'edges':[{'a':0,'b':1,'accepted':True}]}))
            splats=d/'splats.json';splats.write_text(json.dumps({'views':[{'index':0,'ply':'a.ply'},{'index':1,'ply':'b.ply'}]}))
            out=augment_edges(edges,splats,d/'out')
            self.assertEqual(out['splatreg']['stats']['skipped'],1)
            self.assertEqual(out['edges'][0]['splatreg_skip_reason'],'missing_metric_pose_report')

    def test_list_manifest_and_stale_veto(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            (d/'edges.json').write_text(json.dumps({'edges':[{'a':0,'b':1,'accepted':True,'report':'roma.json','splatreg_accepted':False,'splatreg_report':'old.json'}]}))
            (d/'splats.json').write_text(json.dumps([{'index':0,'ply':'missing.ply'}]))
            out=augment_edges(d/'edges.json',d/'splats.json',d/'out')
            edge=out['edges'][0]
            self.assertNotIn('splatreg_report',edge)
            self.assertNotIn('splatreg_accepted',edge)
            self.assertEqual(edge['report'],str(d/'roma.json'))
            self.assertEqual(edge['splatreg_skip_reason'],'missing_local_splat')

    def test_refine_report_is_attached(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/'a.ply').write_bytes(b'x');(d/'b.ply').write_bytes(b'x');(d/'pose.json').write_text('{}')
            edges=d/'edges.json';edges.write_text(json.dumps({'images':['a','b'],'edges':[{'a':0,'b':1,'accepted':True,'pose_scale_report':'pose.json'}]}))
            splats=d/'splats.json';splats.write_text(json.dumps({'views':[{'index':0,'ply':'a.ply'},{'index':1,'ply':'b.ply'}]}))
            def fake(*args,**kwargs):
                Path(args[3]).write_text(json.dumps({'accepted':True}))
                return {'accepted':True}
            with patch('multiview_splatreg.refine_edge',side_effect=fake):
                out=augment_edges(edges,splats,d/'out')
            self.assertEqual(out['splatreg']['stats']['accepted'],1)
            self.assertTrue(out['edges'][0]['splatreg_accepted'])
            self.assertTrue(Path(out['edges'][0]['splatreg_report']).is_file())

    def test_runtime_failure_stays_optional(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/'a.ply').write_bytes(b'x');(d/'b.ply').write_bytes(b'x');(d/'pose.json').write_text('{}')
            edges=d/'edges.json';edges.write_text(json.dumps({'edges':[{'a':0,'b':1,'accepted':True,'pose_scale_report':'pose.json'}]}))
            splats=d/'splats.json';splats.write_text(json.dumps({'views':[{'index':0,'ply':'a.ply'},{'index':1,'ply':'b.ply'}]}))
            with patch('multiview_splatreg.refine_edge',side_effect=RuntimeError('not installed')):
                out=augment_edges(edges,splats,d/'out')
            self.assertEqual(out['splatreg']['stats']['skipped'],1)
            self.assertTrue(out['edges'][0]['splatreg_skip_reason'].startswith('runtime_unavailable:'))

if __name__=='__main__':unittest.main()
