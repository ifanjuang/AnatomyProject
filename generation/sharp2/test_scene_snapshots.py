import tempfile
import unittest
from pathlib import Path

from scene_snapshots import SnapshotStack


class Node:
    def __init__(self, name):
        self.name = name
        self.visible = True
    def set(self, key, value):
        if key != "visible":
            raise KeyError(key)
        self.visible = bool(value)


class Scene:
    def __init__(self):
        self.nodes = {}
    def add_splat(self, name, **kwargs):
        if name in self.nodes:
            raise RuntimeError("duplicate")
        self.nodes[name] = Node(name)
    def get_node(self, name):
        return self.nodes.get(name)
    def remove_node(self, name):
        self.nodes.pop(name, None)
    def rename_node(self, old, new):
        if old not in self.nodes or new in self.nodes:
            return False
        n = self.nodes.pop(old); n.name = new; self.nodes[new] = n
        return True


class Payload:
    means_raw = sh0_raw = shN_raw = scaling_raw = rotation_raw = opacity_raw = object()
    active_sh_degree = 3
    scene_scale = 1.0


def loader(path):
    if Path(path).name == "bad.ply":
        raise RuntimeError("bad")
    return Payload()


class SnapshotTests(unittest.TestCase):
    def make_files(self, root, names):
        out = []
        for name in names:
            p = Path(root) / name
            p.write_bytes(b"ply\n")
            out.append(p)
        return out

    def test_commit_hides_previous(self):
        with tempfile.TemporaryDirectory() as td:
            a,b = self.make_files(td,["a.ply","b.ply"])
            s=Scene(); h=SnapshotStack("Sharp2",warm_hidden_limit=1)
            r0=h.commit(s,a,"sharp",loader)
            r1=h.commit(s,b,"dp2",loader)
            self.assertFalse(s.get_node(r0.node_name).visible)
            self.assertTrue(s.get_node(r1.node_name).visible)
            self.assertEqual(h.active_index,1)

    def test_failed_import_leaves_previous_visible(self):
        with tempfile.TemporaryDirectory() as td:
            a,bad = self.make_files(td,["a.ply","bad.ply"])
            s=Scene(); h=SnapshotStack("Sharp2")
            r0=h.commit(s,a,"sharp",loader)
            with self.assertRaises(RuntimeError): h.commit(s,bad,"bad",loader)
            self.assertTrue(s.get_node(r0.node_name).visible)
            self.assertEqual(len(h.records),1)

    def test_cold_storage_bounds_loaded_history_and_revert_reloads(self):
        with tempfile.TemporaryDirectory() as td:
            a,b,c = self.make_files(td,["a.ply","b.ply","c.ply"])
            s=Scene(); h=SnapshotStack("Sharp2",warm_hidden_limit=1)
            r0=h.commit(s,a,"sharp",loader)
            r1=h.commit(s,b,"dp2",loader)
            r2=h.commit(s,c,"refined",loader)
            self.assertNotIn(r0.node_name,s.nodes)
            self.assertIn(r1.node_name,s.nodes)
            self.assertIn(r2.node_name,s.nodes)
            back=h.revert(s,loader)
            self.assertEqual(back.index,1)
            self.assertTrue(s.get_node(r1.node_name).visible)
            self.assertFalse(s.get_node(r2.node_name).visible)

    def test_zero_warm_hidden_removes_previous_node(self):
        with tempfile.TemporaryDirectory() as td:
            a,b = self.make_files(td,["a.ply","b.ply"])
            s=Scene(); h=SnapshotStack("Sharp2",warm_hidden_limit=0)
            r0=h.commit(s,a,"sharp",loader)
            h.commit(s,b,"dp2",loader)
            self.assertNotIn(r0.node_name,s.nodes)

if __name__ == '__main__':
    unittest.main()
