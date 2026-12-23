import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gs_multivues import main, plan  # noqa: E402


def photos(folder, n):
    folder.mkdir()
    for i in range(n):
        (folder / f"{i}.jpg").write_bytes(b"x")
    return folder


def fake(out, views, calls):
    """imite les trois commandes de Nerfstudio."""
    def run(command):
        calls.append(command)
        if command[0] == "ns-process-data":
            (out / "donnees").mkdir()
            (out / "donnees" / "transforms.json").write_text(json.dumps({"frames": [{}] * views}))
        elif command[0] == "ns-train":
            config = out / "entrainement" / "donnees" / "splatfacto" / "date"
            config.mkdir(parents=True)
            (config / "config.yml").write_text("")
        else:
            (out / "splat").mkdir()
            (out / "splat" / "splat.ply").write_text("ply")
    return run


def test_video_and_360_commands(tmp_path):
    video = tmp_path / "tour.MP4"
    video.write_bytes(b"x")
    kind, command = plan(video, tmp_path / "o", equirect=True, images=120)
    assert kind == "video" and command[:2] == ["ns-process-data", "video"]
    assert command[command.index("--num-frames-target") + 1] == "120"
    assert command[-4:] == ["--camera-type", "equirectangular", "--images-per-equirect", "14"]


def test_too_few_photos_or_wrong_input(tmp_path):
    with pytest.raises(ValueError, match="au moins 20"):
        plan(photos(tmp_path / "p", 5), tmp_path / "o")
    with pytest.raises(ValueError, match="ni vidéo"):
        plan(tmp_path / "absent.mp4", tmp_path / "o")


def test_full_chain(tmp_path):
    out, calls = tmp_path / "o", []
    report = main([str(photos(tmp_path / "p", 25)), str(out)], runner=fake(out, 24, calls))
    assert [c[0] for c in calls] == ["ns-process-data", "ns-train", "ns-export"]
    assert calls[2][calls[2].index("--load-config") + 1].endswith("config.yml")
    assert report["vues_placees"] == 24 and report["metric_validated"] is False
    with pytest.raises(SystemExit, match="pas vide"):
        main([str(tmp_path / "p"), str(out)], runner=fake(out, 24, calls))


def test_stops_before_training_when_colmap_fails(tmp_path):
    out, calls = tmp_path / "o", []
    with pytest.raises(SystemExit, match="placé que 3"):
        main([str(photos(tmp_path / "p", 25)), str(out)], runner=fake(out, 3, calls))
    assert len(calls) == 1
