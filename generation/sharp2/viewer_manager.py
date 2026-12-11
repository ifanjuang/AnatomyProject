"""Explicit, non-destructive UE viewer discovery and pinned source retrieval.
No automatic builds, updates, downloads, or GPU qualification claims.
"""
from dataclasses import dataclass
from pathlib import Path
import subprocess
from viewer_sources import REPOSITORY, REVISION, retrieve

@dataclass(frozen=True)
class SourceStatus:
    path: Path
    revision: str | None
    state: str


def _git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True,
                                   stderr=subprocess.PIPE, timeout=15).strip()


def source_status(path):
    root = Path(path).expanduser().resolve()
    if not root.exists():
        return SourceStatus(root, None, 'missing')
    if not root.is_dir():
        return SourceStatus(root, None, 'not a directory')
    try:
        if Path(_git(root, 'rev-parse', '--show-toplevel')).resolve() != root:
            return SourceStatus(root, None, 'not a source checkout')
        revision = _git(root, 'rev-parse', 'HEAD')
        remote = _git(root, 'remote', 'get-url', 'origin')
        if remote.rstrip('/').removesuffix('.git') != REPOSITORY.removesuffix('.git'):
            return SourceStatus(root, revision, 'foreign origin')
        if not (root/'projects/Splatviewer_UE/Splatviewer.uproject').is_file():
            return SourceStatus(root, revision, 'missing UE project')
        if _git(root, 'status', '--porcelain', '--untracked-files=normal'):
            return SourceStatus(root, revision, 'local modifications — preserved')
        return SourceStatus(root, revision, 'audited source' if revision == REVISION else 'different source revision')
    except (OSError, subprocess.SubprocessError):
        return SourceStatus(root, None, 'unverified checkout')


def retrieve_side_by_side(parent):
    """New revision-specific directory; existing checkouts are never overwritten."""
    parent = Path(parent).expanduser().resolve(strict=True)
    if not parent.is_dir():
        raise ValueError('Select a directory for source checkouts')
    return retrieve(parent / ('Splatviewer_UE-' + REVISION[:12]))


# Bounded search of known UAT output layouts, not arbitrary executable discovery.
_GAME_NAMES = ('Splatviewer.exe', 'Splatviewer-Win64-Development.exe',
               'Splatviewer-Win64-Shipping.exe')
_LAYOUTS = ('Binaries/Win64', 'Splatviewer/Binaries/Win64',
            'Windows/Splatviewer/Binaries/Win64', 'WindowsNoEditor/Splatviewer/Binaries/Win64',
            'Win64/Splatviewer/Binaries/Win64')


def discover_builds(root):
    root = Path(root).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError('Select a packaged build folder')
    candidates = []
    for rel in _LAYOUTS:
        for name in _GAME_NAMES:
            p = root / rel / name
            if p.is_file() and p.stat().st_size and p.resolve().is_relative_to(root):
                candidates.append(p.resolve())
    if root.name.casefold() == 'win64' and root.parent.name.casefold() == 'binaries':
        for name in _GAME_NAMES:
            p = root/name
            if p.is_file() and p.stat().st_size and p.resolve().is_relative_to(root):
                candidates.append(p.resolve())
    return tuple(dict.fromkeys(candidates))
