# Dev14.23.4 — menu et handoff viewer

## Architecture
`desktop_menu.py` : interface Tk/ttk légère. `viewer_bridge.py` : sélection vérifiée de résultat, construction de commandes, lancement non-shell. `viewer_sources.py` : récupération Git du laboratoire Unreal au commit audité. Le moteur de reconstruction et les formats existants ne sont pas remplacés. Aucune nouvelle dépendance ML. Tk est requis dans l'interpréteur Windows sélectionné par `menu.ps1`.

Le registre Dev14.23.3 centralise les profils et déclarations de fournisseurs, sans mettre à jour les modèles ni leurs versions. Il ne garantit pas la disponibilité effective des moteurs.

## Windows
Dans le dossier Sharp2 :

```powershell
.\menu.ps1
```

Choisir une source, une destination optionnelle, la qualité, le modèle DP2, la résolution, la focale et l'échelle. Le raffinement topologique est réservé à Enhanced sur une photo. Les séquences d'images et vidéos produisent des frames; ne pas confondre avec une reconstruction 4D à identités persistantes.

Pour visualiser un résultat existant, choisir un PLY ou un dossier de job. Le candidat Enhanced est sélectionné seulement si accepté et si les SHA-256 du PLY source et du candidat correspondent au rapport; sinon l'original est conservé avec avertissement. Le manifeste d'asset peut être ouvert mais les sidecars ne sont pas consommés par les viewers. Le rendu peut être lancé automatiquement après la sortie du processus de préparation, ou manuellement.

### Unity
Deux exécutables : VR (mode historique avec fallback) et Desktop (XR non initialisé, manifeste requis). Le second build est préparé dans [PR #34](https://github.com/ifanjuang/Splatviewer_VR/pull/34), non fusionnée et non compilée à cette date. Ouvrir un PLY existant dans le viewer VR historique reste possible. Formats supportés : PLY, SPZ, SPX, SOG.

### Récupération UE5 depuis le dépôt viewer

```powershell
python .\viewer_sources.py 'Q:\GS_Tools\Splatviewer_UE_source'
cd Q:\GS_Tools\Splatviewer_UE_source
$engine = 'C:\Program Files\Epic Games\UE_5.9'
$lab = 'Q:\GS_Lab_StableSplat'
& .\tools\unreal\PrepareRenderer.ps1 -Candidate guwinston -LabRoot $lab
# Use the known prepared project path, independently of stdout from git.
$project = Join-Path $lab 'guwinston\project\Splatviewer.uproject'
.\tools\unreal\Build.ps1 -EngineRoot $engine -ProjectPath $project -Editor
.\tools\unreal\GenerateLabMap.ps1 -EngineRoot $engine -ProjectPath $project
.\tools\unreal\Package.ps1 -EngineRoot $engine -ProjectPath $project -ArchiveDirectory 'Q:\GS_Builds\StableSplat_UE'
```

Use a new lab directory and an installed UE toolchain. This procedure calls the audited existing scripts; it has not been run on Windows. The source checkout retains `projects/Splatviewer_UE` and `tools/unreal` (cone mode also retains ancestor files), preserving Git history/commit. Upstream renderer retrieval remains the responsibility of PrepareRenderer.ps1 and its pinned RendererCandidates.json. No Unity project or model weights are vendored into Sharp2. The optional physics and RDG patches are not enabled for first static qualification. The existing lab's Entry map and generated RendererLab must be checked during packaging.

In the menu select UE5 and the real packaged Game binary under Binaries/Win64, not an outer launcher that may exit after spawning a child. UE5 uses the existing ASplatLabGameMode and FGuwinstonRenderer; only PLY is accepted. UE flags are `-vr` or `-desktop -nohmd`. Absolute paths with spaces are quoted after `-Splat=` on Windows. No secondary scaling: Guwinston performs its own meter-to-centimeter / axis conversion. No physics enabled. UE5 lab does not yet support the movie mode; first-frame playback only.

### Qualification
- Native UE/Unity compilation, OpenXR headset, actual import, color/scale/axis, stereo, GPU and memory: not run here.
- CPU tests use synthetic files and mocked launch commands; real Tk smoke tests use a synthetic worker process, not ML inference. Sparse Git retrieval tested against local fixture, real GitHub clone blocked by network/DNS in this environment.
- One viewer process is tracked by this menu; externally launched viewers or detached subprocesses cannot be detected. Close all viewers before heavy reconstruction if GPU memory is constrained.
- No automatic semantic migration, LOD, viewer-side IDs, temporal playback in UE, physics activation or source branch updates in this release.
