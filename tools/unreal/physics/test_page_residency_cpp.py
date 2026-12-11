"""Compile and execute the actual backend-neutral UE residency ledger on CPU.

No Unreal, GPU or mock implementation. The Ubuntu workflow has a C++ compiler;
on a workstation without a compatible compiler this test explicitly skips.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class PageResidencyCppTests(unittest.TestCase):
    def test_native_ledger(self):
        compiler = os.environ.get("CXX") or shutil.which("c++") or shutil.which("clang++")
        if not compiler:
            if os.environ.get("GITHUB_ACTIONS") == "true":
                self.fail("C++ compiler required for residency policy CI")
            self.skipTest("C++17 compiler unavailable")
        here = Path(__file__).resolve().parent
        include = here.parents[2] / "projects/Splatviewer_UE/Source/Splatviewer/Public"
        with tempfile.TemporaryDirectory() as tmp:
            executable = Path(tmp) / ("page_test.exe" if os.name == "nt" else "page_test")
            subprocess.run([compiler, "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-pedantic", "-I", str(include),
                            str(here / "page_residency_ledger_test.cpp"), "-o",
                            str(executable)], check=True, timeout=60)
            result = subprocess.run([str(executable)], check=True, timeout=30,
                                    capture_output=True, text=True)
            self.assertIn("all four native CPU scenarios passed", result.stdout)


if __name__ == "__main__":
    unittest.main()
