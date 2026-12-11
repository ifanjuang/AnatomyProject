import json
import tempfile
import unittest
from pathlib import Path
import numpy as np
from xr_hand_capture import SCHEMA,read_capture,write_capture,replay_intervals,validate_frame,proxies

HEADER=dict(schema=SCHEMA,space="asset_local",basis="right_handed_y_up",units="m")

def hand(offset=0.,source="synthetic",missing_radius=False):
    p=np.zeros((26,3))
    p[0]=[0,.03,0]
    for j in range(2,26):
        p[j]=[(j//5-2)*.018,.04+(j%5)*.02,0]
    p[:,0]+=offset
    joints=[dict(p=list(map(float,v)),q=[0,0,0,1],r=.008) for v in p]
    if missing_radius:
        joints[10]["r"]=None
    return dict(source=source,joints=joints)

def frame(i,epoch=0,left=None,right=None,time_ns=None):
    return dict(seq=i,time_ns=i*10_000_000 if time_ns is None else time_ns,
                epoch=epoch,left=left,right=right)


class CaptureTests(unittest.TestCase):
    def test_roundtrip(self):
        frames=[frame(0,left=hand()),frame(1,left=hand(.001),right=hand(.1))]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"hands.jsonl"
            write_capture(p,HEADER,frames)
            self.assertEqual(read_capture(p),(HEADER,frames))
            with self.assertRaises(FileExistsError):
                write_capture(p,HEADER,frames)

    def test_null_radius_keeps_pose_but_disables_contact(self):
        a=frame(0,left=hand(missing_radius=True))
        self.assertIsNotNone(a["left"]["joints"][10]["p"])
        self.assertNotIn(33,[c.primitive_id for c in proxies(a,"left")])

    def test_replay_loss_source_switch_and_epoch(self):
        frames=[frame(0,left=hand(),right=hand(.1)),
                frame(1,left=hand(.003),right=hand(.101)),
                frame(2,left=None,right=hand(.102,source="optical")),
                frame(3,left=hand(),right=hand(.103,source="optical")),
                frame(4,epoch=1,left=hand(),right=hand(.104,source="optical"))]
        a,b,c,d=list(replay_intervals(HEADER,frames))
        self.assertEqual(len(a["samples"]),2)
        self.assertEqual(b["samples"],[()])
        self.assertTrue(b["discarded"])
        self.assertTrue(all(x.primitive_id>=100 for x in c["samples"][-1]))
        self.assertTrue(d["gap_or_epoch_reset"])
        self.assertEqual(d["samples"],[])

    def test_gap_and_explicit_world_transform(self):
        f=[frame(0,left=hand()),frame(1,left=hand(),time_ns=200_000_000)]
        q=list(replay_intervals(HEADER,f))[0]
        self.assertTrue(q["gap_or_epoch_reset"])
        self.assertEqual(q["samples"],[])
        h=dict(HEADER,space="capture_world")
        with self.assertRaises(ValueError):
            list(replay_intervals(h,f))
        f[1]["time_ns"]=10_000_000
        a=list(replay_intervals(h,f,basis=np.eye(3),origin=[1,0,0]))[0]
        p=a["samples"][-1][0]
        np.testing.assert_allclose(p.a,proxies(f[1],"left")[0].a+[1,0,0])

    def test_reject_bad_frames(self):
        a=frame(0,left=hand())
        for b in (frame(2),frame(1,time_ns=0),dict(frame(1),epoch=-1)):
            with self.assertRaises(ValueError):
                validate_frame(b,a)
        bad=frame(0,left=hand())
        bad["left"]["joints"][1]["q"]=[0,0,0,2]
        with self.assertRaises(ValueError):
            validate_frame(bad)

    def test_reject_duplicate_and_truncated_json(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"capture"
            for bad in ('{"seq":0,"seq":0}', '{"seq":'):
                p.write_text(json.dumps(HEADER)+"\n"+bad)
                with self.assertRaises(ValueError):
                    read_capture(p)
