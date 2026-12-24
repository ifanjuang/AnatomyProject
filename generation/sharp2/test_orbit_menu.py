import sys
import time
from pathlib import Path
from unittest.mock import patch

import pytest

import artifixer_run

pytest.importorskip("tkinter")
import orbit_menu  # noqa: E402


def test_command_lines(tmp_path):
    base = dict(photo="p.png", comfy_dir="C:/ComfyUI", out=str(tmp_path))
    args = orbit_menu.arguments("orbit", dict(base, ply="s.ply", focal="3200", mesh="", latent=True, refine=True))
    assert args[0].endswith("orbit_run.py") and args[args.index("--angle") + 1] == "30"
    assert ["--ply", "s.ply", "--focale", "3200"] == args[args.index("--ply"):args.index("--ply") + 4]
    assert "--optimiser" in args and "--latent" in args and "--crossview" not in args
    args = orbit_menu.arguments("orbit360", dict(base, mesh="corps.npz", faces="f.npz", prompt="long red hair"))
    assert args[args.index("--angle") + 1] == "360" and "--maillage" in args and "--ply" not in args
    assert args[args.index("--prompt") + 1] == "long red hair"
    assert orbit_menu.ANGLES == ("15", "30", "45", "60", "75", "90", "360")
    wide = orbit_menu.arguments("orbit", dict(base, mesh="corps.npz", faces="f.npz", angle="75"))
    assert wide[wide.index("--angle") + 1] == "75"
    with pytest.raises(ValueError, match="45"):
        orbit_menu.arguments("orbit", dict(base, ply="s.ply", focal="3200", angle="60"))
    turn = orbit_menu.arguments("orbit", dict(base, ply="s.ply", mesh="corps.npz", faces="f.npz", angle="360",
                                              end_photo="dos.png", end_angle="180"))
    assert "--maillage" in turn and "--ply" not in turn  # un tour complet passe par le maillage
    assert turn[turn.index("--angle-finale") + 1] == "180"
    assert "--angle-finale" not in orbit_menu.arguments("orbit360", dict(base, mesh="c.npz", end_photo="f.png",
                                                                          end_angle="end"))
    with pytest.raises(ValueError, match="Mesh"):
        orbit_menu.arguments("orbit360", base)
    with pytest.raises(ValueError, match="COLMAP scene"):
        orbit_menu.arguments("artifixer", {})


def test_parameters_and_presets(tmp_path):
    base = dict(photo="p.png", comfy_dir="c", out=str(tmp_path), mesh="m.npz", **orbit_menu.DEFAULTS)
    plain = orbit_menu.arguments("orbit360", base)
    assert not any(o in plain for o in orbit_menu.OPTIONS.values())  # valeurs de départ : rien à passer
    tuned = orbit_menu.arguments("orbit360", dict(base, width="768", seed="7", strength="0.8", images="90"))
    for option, value in [("--largeur", "768"), ("--graine", "7"), ("--force", "0.8"), ("--images", "90")]:
        assert tuned[tuned.index(option) + 1] == value
    for kind, presets in orbit_menu.PRESETS.items():
        keys = {k for k, _, _ in orbit_menu.FIELDS[kind]}
        assert all(set(p) <= keys for p in presets.values()), kind
    big = orbit_menu.arguments("artifixer", dict(scene="s", repo="r", data="d", model="14b"))
    assert big[big.index("--modele") + 1] == "14b"


def test_artifixer_stages_the_scene_and_keeps_the_photo_as_anchor(tmp_path, capsys):
    scene = tmp_path / "run" / "colmap"
    (scene / "sparse" / "0").mkdir(parents=True)
    (scene / "sparse" / "0" / "images.bin").write_bytes(b"")
    (scene / "images").mkdir()
    for name in ["photo.png"] + [f"orbite_{i:04d}.png" for i in range(13)]:
        (scene / "images" / name).write_bytes(b"x")
    repo = tmp_path / "ArtiFixer" / "data_processing"
    repo.mkdir(parents=True)
    (repo / "prepare_colmap_artifixer_inputs.py").write_text("")
    artifixer_run.main([str(scene), "--depot", str(tmp_path / "ArtiFixer"), "--donnees", str(tmp_path / "data"),
                        "--simuler"])
    staged = next((tmp_path / "data" / "scenes").iterdir())
    assert (staged / "ancres.txt").read_text().split() == ["photo.png", "orbite_0000.png", "orbite_0006.png",
                                                          "orbite_0012.png"]
    out = capsys.readouterr().out
    for part in ("--gpus all", "prepare_colmap_artifixer_inputs", "--selected_image_names_file",
                 "model_eval.run_inference", "artifixer-1.3b.pt", "ARTIFIXER_DONE="):
        assert part in out


def test_menu_buttons_launch_and_report(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import desktop_menu as m
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("pas d'affichage")
    root.withdraw()
    monkeypatch.setattr(m, "CONFIG", tmp_path / "menu.json")
    seen, real, played = [], m.subprocess.Popen, []

    def fake(args, **kw):
        seen.append(args)
        code = f"print('ORBIT_VIDEO=v.mp4'); print('ORBIT_DONE=' + {str(tmp_path / 'run')!r})"
        return real([sys.executable, "-c", code], **kw)

    try:
        menu = m.Menu(root)
        monkeypatch.setattr(menu, "play", played.append)
        assert list(menu.orbit_buttons) == ["orbit", "orbit360", "artifixer"]
        dialog = orbit_menu.open_dialog(menu, "orbit360", tmp_path / "orbit.json")
        for key, value in dict(photo="p.png", comfy_dir="c", out=str(tmp_path), mesh="m.npz").items():
            dialog.values[key].set(value)
        dialog.preset.set('Preview (turbo)')
        dialog.apply_preset()
        assert dialog.values['turbo'].get() and not dialog.values['kandinsky'].get() and dialog.values['mesh'].get() == 'm.npz'
        with patch.object(m.subprocess, "Popen", fake):
            dialog.start()
        deadline = time.monotonic() + 8
        while menu.proc is not None and time.monotonic() < deadline:
            root.update()
            time.sleep(.02)
        assert Path(seen[0][2]).name == "orbit_run.py" and played == ["v.mp4"]
        assert menu.status.get().startswith("Done:")
        again = orbit_menu.open_dialog(menu, "artifixer", tmp_path / "orbit.json")
        assert again.values["scene"].get().endswith("colmap")
    finally:
        root.destroy()
