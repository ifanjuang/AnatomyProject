"""Reuse the shared StableSplat launcher, with a pinned standalone fallback."""
from importlib import import_module
from pathlib import Path
import sys

# The monorepo import script places Sharp2 alongside the stablesplat package.
# Only expose that known sibling, not arbitrary working directories.

def shared_modules():
    repo = Path(__file__).resolve().parents[2]
    if (repo / 'stablesplat' / 'viewer_launch.py').is_file():
        if str(repo) not in sys.path:
            sys.path.insert(0, str(repo))
        # Let import/API errors surface rather than silently masking a broken upgrade.
        return import_module('stablesplat.viewer_asset'), import_module('stablesplat.viewer_launch')
    return import_module('.viewer_asset', __name__), import_module('.viewer_launch', __name__)
