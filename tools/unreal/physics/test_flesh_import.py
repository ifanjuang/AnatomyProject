import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from export_flesh_import import export
from newton_case_runner import digest
from thoracic_press_fixture import export_fixture, ue_cm


class FleshImportTests(unittest.TestCase):
    def test_symmetric_fixture_export_preserves_indices_and_orientation(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fixture = root / "fixture"
            meta = export_fixture(fixture, 6, symmetric=True)
            output = root / "flesh-input.json"
            export(fixture, output)
            data = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(data["source_case_sha256"], digest(fixture / "volume.npz"))
            with np.load(fixture / "volume.npz", allow_pickle=False) as case:
                np.testing.assert_array_equal(data["vertices_cm"], ue_cm(case["rest"]))
                np.testing.assert_array_equal(data["tetrahedra"], case["tets"])
                np.testing.assert_array_equal(data["fixed_indices"], np.flatnonzero(case["pinned"]))
            tet = np.asarray(data["vertices_cm"], dtype=np.float32)[data["tetrahedra"]]
            self.assertTrue(np.all(np.linalg.det(tet[:, 1:] - tet[:, :1]) > 0))
            self.assertEqual(data["marker_index"], meta["tip_node"])
            self.assertEqual(len(data["fixed_indices"]), 49)
            with self.assertRaises(FileExistsError):
                export(fixture, output)

    def test_incomplete_wall_and_stale_marker_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            fixture = root / "fixture"
            meta = export_fixture(fixture, 4)
            settings = fixture / "fixture.json"
            settings.write_text(json.dumps(dict(meta, tip_node=0)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "marker"):
                export(fixture, root / "stale-marker.json")

            case_path = fixture / "volume.npz"
            with np.load(case_path, allow_pickle=False) as archive:
                case = dict(archive)
            case["pinned"][0] = False
            case["pin_targets"] = np.repeat(case["rest"][case["pinned"]][None], 2, axis=0)
            np.savez_compressed(case_path, **case)
            settings.write_text(json.dumps(dict(meta, fixed_nodes=meta["fixed_nodes"] - 1)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "wall anchors"):
                export(fixture, root / "missing-anchor.json")
