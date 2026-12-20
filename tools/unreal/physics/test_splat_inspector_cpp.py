"""Compile the actual inspector navigation policy with the local CPU compiler."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest


class SplatInspectorCppTests(unittest.TestCase):
    def test_native_inspector_policy(self):
        compiler = os.environ.get("CXX") or shutil.which("c++") or shutil.which("clang++")
        if not compiler:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail("C++17 compiler required for inspector CI")
            self.skipTest("C++17 compiler unavailable")
        here = Path(__file__).resolve().parent
        include = here.parents[2] / "projects/Splatviewer_UE/Source/Splatviewer/Public"
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / ("inspector_test.exe" if os.name == "nt" else "inspector_test")
            subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-pedantic", "-I", str(include),
                            str(here / "splat_inspector_policy_test.cpp"), "-o",
                            str(executable)], check=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, timeout=30,
                                    capture_output=True, text=True)
            self.assertIn("inspector policy scenarios passed", result.stdout)

    def test_candidate_pins_and_preparer_agree(self):
        here = Path(__file__).resolve().parent
        manifest = json.loads((here.parents[2] / "projects/Splatviewer_UE/RendererCandidates.json").read_text())
        prepare = (here.parent / "PrepareRenderer.ps1").read_text()
        ids = [candidate["id"] for candidate in manifest["candidates"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(ids), set(re.findall(r"'([^']+)'", re.search(r"ValidateSet\(([^)]+)\)", prepare)[1])))
        for candidate in manifest["candidates"]:
            self.assertRegex(candidate["commit"], r"^[0-9a-f]{40}$")
            self.assertTrue(candidate["license"])
            self.assertTrue(candidate["repository"].startswith("https://github.com/"))


if __name__ == "__main__":
    unittest.main()
