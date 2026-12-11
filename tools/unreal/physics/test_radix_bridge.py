"""CPU oracle and installer tests; not execution of the upstream GPU radix kernels."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import patch_guwinston_radix as bridge


def prefix_count(sorted_keys):
    lo,hi=0,len(sorted_keys)
    while lo<hi:
        mid=lo+(hi-lo)//2
        if sorted_keys[mid]==0xffffffff: hi=mid
        else: lo=mid+1
    return lo


class RadixBridgeTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.plugin=self.root/'renderer'
        self.lab=self.root/'lab'
        self.pin={}
        for rel in bridge.PIN:
            path=self.plugin/rel
            path.parent.mkdir(parents=True,exist_ok=True)
            data=('fixture '+rel+'\n').encode()
            path.write_bytes(data)
            self.pin[rel]=bridge.blob(data)
        self.build=self.lab/'Source/SplatDeformationLab/SplatDeformationLab.Build.cs'
        self.build.parent.mkdir(parents=True)
        self.build.write_text('PrivateDependencyModuleNames.AddRange(new[] { "Projects" });')
        self.desc=self.lab/'SplatDeformationLab.uplugin'
        self.desc.write_text(json.dumps({'Modules':[]}))
        self.header=self.plugin/'Source/GaussianSplatting/Public/SplatLabRadixBridge.h'
        self.header.parent.mkdir(exist_ok=True)
    def test_patch_preserves_upstream(self):
        before={p:(self.plugin/p).read_bytes() for p in self.pin}
        with patch.object(bridge,'PIN',self.pin):
            bridge.apply(self.plugin,self.lab)
            with self.assertRaises(ValueError): bridge.apply(self.plugin,self.lab)
        self.assertIn('GAUSSIANSPLATTING_API',self.header.read_text())
        self.assertIn('SPLATLAB_WITH_GUWINSTON_RADIX=1',self.build.read_text())
        self.assertEqual(json.loads(self.desc.read_text())['Plugins'],[{'Name':'GaussianSplattingRenderer','Enabled':True}])
        for p,data in before.items(): self.assertEqual((self.plugin/p).read_bytes(),data)
    def test_reject_modified_upstream(self):
        path=self.plugin/next(iter(self.pin))
        path.write_text('changed')
        with patch.object(bridge,'PIN',self.pin):
            with self.assertRaisesRegex(ValueError,'Unexpected pinned'): bridge.apply(self.plugin,self.lab)
        self.assertFalse(self.header.exists())
        self.assertNotIn('SPLATLAB_WITH',self.build.read_text())
    def test_reject_bad_build_rules(self):
        self.build.write_text('changed')
        with patch.object(bridge,'PIN',self.pin):
            with self.assertRaisesRegex(ValueError,'build rules'): bridge.apply(self.plugin,self.lab)
        self.assertFalse(self.header.exists())
    def test_prefix_extremes(self):
        for a,want in [([0xffffffff],0),([0],1),([0,0xfffffffe],2),([0,2,0xffffffff,0xffffffff],2)]:
            self.assertEqual(prefix_count(np.array(a,np.uint32)),want)
    def test_all_bits_and_ties(self):
        a=np.array([0xffffffff,0xfffffffe,0x100,0x101,0x100,0,0xffffffff],np.uint32)
        order=np.argsort(a,kind='stable')
        np.testing.assert_array_equal(order,[5,2,4,3,1,0,6])
        self.assertEqual(prefix_count(a[order]),5)
    def test_multi_partition_prefix(self):
        rng=np.random.default_rng(42)
        for n in (257,3839,3840,3841,12001):
            a=rng.integers(0,0xffffffff,size=n,dtype=np.uint32)
            a[::3]=0xffffffff
            ordered=a[np.argsort(a,kind='stable')]
            self.assertEqual(prefix_count(ordered),int(np.count_nonzero(a!=0xffffffff)))

if __name__=='__main__': unittest.main()
