import unittest
from unittest.mock import patch

from qualify_environment import md, probe


class EnvironmentVersionTests(unittest.TestCase):
    @patch("qualify_environment.driver_info", return_value="not probed")
    @patch("qualify_environment.md.version", return_value="1.19.0")
    def test_exact_mismatch_fails_before_backend_import(self, version, driver):
        result = probe("newton", {"warp-lang": "1.20.0"})
        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["packages"]["warp-lang"], "1.19.0")
        self.assertIn("expected 1.20.0, found 1.19.0", result["error"])

    @patch("qualify_environment.driver_info", return_value="not probed")
    @patch("qualify_environment.md.version", side_effect=md.PackageNotFoundError)
    def test_missing_package_fails_before_backend_import(self, version, driver):
        result = probe("newton", {"newton": "1.8.0"})
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["packages"]["newton"])
        self.assertIn("expected 1.8.0, found None", result["error"])
