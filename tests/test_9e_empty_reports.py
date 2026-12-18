import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("script", [
    "Sharp2-9E-pointmap-align.py",
    "Sharp2-9E-visual-compare-v2.py",
    "Sharp2-9E-visual-ortho.py",
])
def test_diagnostic_rejects_empty_reports(tmp_path, script):
    reports = tmp_path / "reports"
    reports.mkdir()
    point = reports / "point.json"
    dp2 = reports / "dp2.json"
    point.write_text(json.dumps({
        "schema": "sharp2.9e.pointmap_batch/1",
        "cases": {},
    }), encoding="utf-8")
    dp2.write_text(json.dumps({
        "schema": "sharp2.9e.evidence_batch/1",
        "stage": "dp2",
        "execute": True,
        "cases": {},
    }), encoding="utf-8")
    output = tmp_path / "output"
    command = [
        sys.executable, str(ROOT / "tools" / "9e" / script),
        "--repo", str(ROOT / "generation" / "sharp2"),
        "--point-report", str(point),
        "--dp2-report", str(dp2),
        "--output", str(output),
    ]
    if script != "Sharp2-9E-pointmap-align.py":
        alignment = reports / "alignment.json"
        alignment.write_text(json.dumps({
            "schema": "sharp2.9e.pointmap_align_diagnostic/1",
            "pointmap_report_sha256": hashlib.sha256(point.read_bytes()).hexdigest(),
            "dp2_report_sha256": hashlib.sha256(dp2.read_bytes()).hexdigest(),
            "cases": {},
        }), encoding="utf-8")
        command.extend(["--alignment-report", str(alignment)])

    result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode != 0
    assert "at least one case required" in result.stderr
    assert not output.exists()
