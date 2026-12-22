# Import exact du volume symétrique dans Chaos Flesh

Le commandlet Unreal crée un `FleshAsset` à partir des tableaux de sommets et de tétraèdres du cas Newton. Les positions sont en centimètres avec Z vertical. Les 49 indices cinématiques correspondent à la paroi X = 0. Le repère antérieur reste le sommet 318.

## Exécution Windows

Extraire le dossier. Ouvrir PowerShell dans ce dossier avec UE5.9 et les outils C++ Windows déjà installés. Adapter le chemin du moteur à l’installation locale. Le dossier de sortie sera créé pour cet essai.

```powershell
$engine = 'C:\Program Files\Epic Games\UE_5.9'
$run = Join-Path 'Q:\GS_Tools\TESTS\Outputs' ('FleshImport-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\Run-ThoracicFleshImport.ps1 -EngineRoot $engine -WorkDir $run
```

Le script crée et compile un projet C++ de contrôle indépendant. Il lance `UnrealEditor-Cmd` une première fois pour créer et sauver `/Game/Diagnostics/ThoracicFixedWall`, puis une seconde fois pour relire l’asset depuis le disque. Chaque lancement produit son propre rapport dans le dossier du projet.

En cas d’échec de compilation, lire `UBT.log` dans le dossier du projet de contrôle. Si `Build.bat` s’arrête avant le démarrage d’UnrealBuildTool, le détail figure dans la sortie PowerShell.

- `import.json` vérifie la collection en mémoire et consigne la sauvegarde.
- `readback.json` vérifie les **343 sommets**, les **1 296 tétraèdres ordonnés** et les **49 indices cinématiques** de l’asset rouvert. Plus précisément, les coordonnées sont comparées aux valeurs attendues après conversion au format float32 de la collection. `passed: true` confirme cette correspondance.
- `Content/Diagnostics/ThoracicFixedWall.uasset` est le volume à utiliser dans le projet de contrôle pour monter l’essai sur la gravité et le retrait de la sonde.

La configuration des matériaux, le déplacement de la sonde et la mesure d’un pas de simulation viennent après cette vérification. Pour le protocole et la courbe Newton, utiliser le cas `symetrie` du dossier `pilote-UE5-thorax-maillages`. [API FFleshCollection](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFlesh/FFleshCollection/NewFleshCollection?application_version=5.9) · [API UFleshAsset](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFleshEngine/UFleshAsset?application_version=5.9)

## Contrôle natif sous gravité seule

Lancer la même commande avec `-RunGravity` pour ajouter le témoin sans gravité et l’essai avec gravité, dans deux processus Unreal séparés. Utiliser un nouveau dossier de sortie.

```powershell
$run = Join-Path 'Q:\GS_Tools\TESTS\Outputs' ('FleshGravity-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
.\Run-ThoracicFleshImport.ps1 -EngineRoot $engine -WorkDir $run -RunGravity
```

Chaque processus relit et vérifie l’asset, puis crée un monde de contrôle en mémoire avec un acteur Flesh à l’origine et son solveur. Le moteur demande un pas fixe de 1/300 s, pendant 180 pas, avec le sol du solveur désactivé et une gravité de monde de −981 cm/s² suivant Z. Le contrôle observe le compteur de simulation et exige un pas publié par tick. Le repère 318 doit descendre avec la gravité. Dans le témoin, le volume doit rester au repos à 0,01 mm près. Les 49 attaches doivent rester immobiles à la même tolérance et chaque tétraèdre doit conserver un volume signé positif. Ce sont des contrôles de fonctionnement du montage synthétique.

| Sortie | Contenu |
|---|---|
| `gravity-off.json`, `gravity-on.json` | Statut par essai, réglages et résultats du contrôle. Si une étape échoue, lire `gravity_smoke.failure` quand le rapport a pu être écrit, puis le journal Unreal dans `Saved/Logs`. |
| `gravity-off.csv`, `gravity-on.csv` | Positions du repère en centimètres, dérive maximale des attaches, déplacement maximal de la forme et ratio de volume minimal par pas. |
| `reference-newton` | Courbes Newton CPU sur le même volume, sans sonde. Avec gravité, le repère descend de 1,70 mm en 0,60 s. Dans le témoin, le déplacement maximal est inférieur à 0,001 mm. |

La compilation et l’exécution dans UE5.9 restent à contrôler. Les matériaux de départ de Chaos et de Newton ont leurs propres réglages. Comparer d’abord le sens du mouvement, les attaches et l’absence d’inversion. Le contrôle sous la sonde nécessite ensuite une correspondance des matériaux et des conditions de contact. [API du solveur](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFleshEngine/UDeformableSolverComponent?application_version=5.9) · [Lecture de la collection dynamique](https://dev.epicgames.com/documentation/en-us/unreal-engine/API/Plugins/ChaosFleshEngine/UFleshDynamicAsset?application_version=5.9)

## Reconstituer le JSON à partir d’un cas Newton

Depuis la racine d’AnatomyProject, fournir le dossier contenant `volume.npz` et `fixture.json`. Le fichier `flesh-input.json` est déjà fourni dans le dossier de transfert pour le pilote symétrique.

```powershell
python tools/unreal/physics/export_flesh_import.py --fixture 'C:\chemin\symetrie\cas-commun' --out flesh-input.json
```
