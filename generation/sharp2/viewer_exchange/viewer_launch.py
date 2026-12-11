"""Launch the explicitly configured packaged Unreal viewer, without a shell.

This adapter validates the folder contract, not the renderer or the PLY data.
Windows launch uses quotes after '=' for Unreal's FParse::Value.
"""
import os
from pathlib import Path
import subprocess

from .viewer_asset import inspect_asset


def _ue_path(value):
    path = Path(value).expanduser().resolve(strict=True)
    s = path.as_posix()
    if any(c in s for c in ('"', '\r', '\n', '\x00')):
        raise ValueError("Unsupported path characters")
    return path, s


def build_launch(executable, folder, *, mode="desktop", async_ply=False):
    if type(async_ply) is not bool:
        raise ValueError("async_ply must be boolean")
    if mode not in ("desktop", "vr"):
        raise ValueError("Expected desktop or vr")
    exe, _ = _ue_path(executable)
    if not exe.is_file() or exe.suffix.lower() != ".exe":
        raise ValueError("Select the packaged Unreal viewer .exe")
    asset = inspect_asset(folder)
    _, root = _ue_path(asset.root)
    _, library = _ue_path(asset.root.parent)
    # Forward slashes also avoid a trailing backslash escaping a closing quote.
    command = (subprocess.list2cmdline([str(exe)])
               + f' -Asset="{root}" -Library="{library}" -LibraryUI'
               + (" -vr" if mode == "vr" else " -desktop -nohmd"))
    if async_ply:
        command += " -AsyncPly"
    return exe, command


def launch_viewer(executable, folder, *, mode="desktop", async_ply=False):
    exe, command = build_launch(executable, folder, mode=mode, async_ply=async_ply)
    if os.name != "nt":
        raise OSError("Packaged Win64 viewer requires Windows")
    return subprocess.Popen(command, executable=str(exe), cwd=str(exe.parent),
                            shell=False)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder")
    parser.add_argument("--viewer", default=os.environ.get("STABLESPLAT_UE_VIEWER", ""))
    parser.add_argument("--mode", choices=("desktop", "vr"), default="desktop")
    parser.add_argument("--async-ply", action="store_true", help="Requires the patched async viewer build")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(build_launch(args.viewer, args.folder, mode=args.mode, async_ply=args.async_ply)[1])
    else:
        process = launch_viewer(args.viewer, args.folder, mode=args.mode, async_ply=args.async_ply)
        print(f"Viewer process launched: {process.pid}; rendering not verified")
