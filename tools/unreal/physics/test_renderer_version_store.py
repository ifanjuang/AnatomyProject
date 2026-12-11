import json
from pathlib import Path
import tempfile
import unittest

import renderer_version_store as store


class RendererVersionStoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.registry = self.root / "versions.json"
        self.data = store.read_registry(self.registry)

    def build(self, label):
        root = self.root / label
        root.mkdir()
        (root / "Splatviewer.exe").write_bytes(label.encode())
        (root / "Content.pak").write_bytes(b"fixture")
        return root

    def add(self, label, root, **kwargs):
        return store.register(self.data, label, root, "Splatviewer.exe",
                              renderer="guwinston", upstream="a"*40, viewer="b"*40,
                              engine="5.9 Preview", **kwargs)

    def test_explicit_switch_and_rollback(self):
        a,b = self.build("a"),self.build("b")
        self.add("a", a, features=["async_ply"])
        self.add("b", b, features=["async_ply","gpu_static_cache","gpu_prewarm"])
        self.assertIsNone(self.data["active"])
        self.assertEqual(store.activate(self.data,"a"),a/"Splatviewer.exe")
        self.assertEqual(store.activate(self.data,"b"),b/"Splatviewer.exe")
        self.assertEqual(self.data["previous"],"a")
        self.assertEqual(store.rollback(self.data),a/"Splatviewer.exe")
        store.write_registry(self.registry,self.data)
        self.assertEqual(store.read_registry(self.registry),self.data)
        self.assertEqual(self.data["builds"]["a"]["qualification"],"unverified")

    def test_failed_activation_leaves_selection_unchanged(self):
        a,b = self.build("a"),self.build("b")
        self.add("a",a)
        self.add("b",b)
        store.activate(self.data,"a")
        (b/"Content.pak").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            store.activate(self.data,"b")
        self.assertEqual(self.data["active"],"a")
        self.assertIsNone(self.data["previous"])

    def test_inventory_detects_extra_file_and_missing_file(self):
        a = self.build("a")
        self.add("a",a)
        (a/"extra").touch()
        with self.assertRaises(ValueError):
            store.verify(self.data,"a")
        (a/"extra").unlink()
        (a/"Content.pak").unlink()
        with self.assertRaises(ValueError):
            store.verify(self.data,"a")

    def test_disjoint_builds_and_feature_dependencies(self):
        a = self.build("a")
        with self.assertRaises(ValueError):
            self.add("a",a,features=["gpu_prewarm"])
        with self.assertRaises(ValueError):
            self.add("a",a,features=["prepared_disk_cache"])
        entry=self.add("a",a,features=["async_ply","prepared_disk_cache"])
        self.assertIn("prepared_disk_cache",entry["declared_features"])
        with self.assertRaises(ValueError):
            self.add("other",a)
        with self.assertRaises(ValueError):
            self.add("a",a)

    def test_no_path_escape(self):
        a,b = self.build("a"),self.build("b")
        with self.assertRaises(ValueError):
            store.register(self.data,"a",a,"../b/Splatviewer.exe",renderer="guwinston",
                           upstream="a"*40,viewer="b"*40,engine="5.9")

    def test_dangling_pointer_rejected(self):
        self.registry.write_text(json.dumps({"schema":1,"active":"absent","builds":{}}))
        with self.assertRaises(ValueError):
            store.read_registry(self.registry)


if __name__ == "__main__":
    unittest.main()
