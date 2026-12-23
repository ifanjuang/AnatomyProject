# Dev14.23.5 — viewer convergence

## Audited upstream revisions (2026-12-07)
- StableSplat main: 0e2a198a604fb58c50060d170b6814d199f4b722; merged PRs 22 (folder asset), 23 (launcher), 24 (async option and panel fix), 25 (Dev14.11 exchange references).
- Splatviewer_VR main: 687f7e2034a529d0660d00a5635a10ff643621e6; merged PRs 34, 37, 39, 40, 43–48. UE is the sole active viewer target upstream. PRs 41/42 are older competing control profiles; PR 49 is open, reported nonmergeable at audit. They are not imported.

## Behavior
- Default UE viewer, legacy Unity retained. Inspect source identity/origin/status. Retrieve pinned sparse UE sources alongside existing versions, no auto-update or replacement. Detect known packaged game executable layouts, not the top-level UAT bootstrap. Detection is not executable or capability qualification.
- Reuse the authoritative StableSplat `viewer_asset` and `viewer_launch` modules in monorepo; exact audited blob copies in `viewer_exchange/` for standalone installation. Folder discovery order matches UE. Explicit `-AsyncPly` option resets when the executable changes and is allowed only for a folder launch.
- Flat folders: every direct PLY belongs to the sequence. No recursion. A selected individual PLY remains direct `-Splat`; mixed-format sequences are rejected for UE. Accepted Enhanced output is digest-checked; use direct PLY if other PLYs share its directory or a second scale would be applied.
- `asset.json` (UE folder metadata) is distinct from `<frame>.asset.json` (Sharp2 integrity/identity metadata). No implicit physics/sidecar activation. No viewer patch or C++ modifications in this release.

## Tests performed
Python 3.13.5 Linux: `xvfb-run -a python -m pytest -q`: 617 passed, 23 skipped in 34.06s, exit 0. Three GUI tests deliberately skipped in default suite; separately `STABLESPLAT_GUI_TEST=1 xvfb-run -a python -m pytest -q test_desktop_menu.py`: 3 passed in 1.41s. Total distinct passing tests 620, 20 remaining skipped. GUI uses a real Tk display with a synthetic producer and mocked viewer launch; not Windows/UE. No native GPU, model inference, packaging or VR test. Source retrieval tested locally; actual remote clone not performed. No remote merge of the cumulative Sharp2 history.

## Next: multisource
See `DEV14_23_6_MULTISOURCE_DESIGN.md`. This is a design, not an implemented fusion upgrade.
