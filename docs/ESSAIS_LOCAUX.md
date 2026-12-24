# Essais sur le poste (Windows, RTX 4090) — moteurs et installation

Protocole de reprise, à jouer sur `main` (PR #46 et #47 fusionnées le 24 décembre 2026).
Rédigé le 24 décembre 2026. **Rien de ce qui suit n’a été exécuté sous Windows ni avec un vrai moteur.**

## Reprise en bref (à lire par la session locale)

- Lire `AGENTS.md`, ce fichier, puis `docs/ERREURS_ATELIER.md` et `docs/MOTEURS.md`.
- Objectif : vérifier que les boutons installent et lancent réellement, en commençant par **FaceLift**, puis LAM, puis GAGAvatar.
- Une installation faite à la main (FaceAnything, RealDenseFace, environnement du worker) ne doit **jamais** être modifiée. Si un bouton propose de le faire, c'est un défaut : arrêter et le signaler.
- Dépôt public : ne committer ni photo, ni sortie, ni journal brut, ni chemin du poste, ni poids.
- Corriger sur la même branche ; ne pas fusionner sans accord.

## 0. Préparation

Travailler dans une copie séparée pour ne pas toucher la version en service (PowerShell, depuis le dépôt local) :

```powershell
git fetch origin main
git worktree add ..\AnatomyProject-essais -b essais origin/main
cd ..\AnatomyProject-essais
```

Les corrections issues des essais vont sur une nouvelle branche, avec sa propre PR.

Prévoir de la place : LAM télécharge environ 3,6 Go de poids, GAGAvatar 0,8 Go, et chaque environnement Python avec torch CUDA pèse plusieurs Go (ordre de grandeur, non mesuré).

## 1. Tests automatiques (sans GPU)

Dans un environnement **neuf**, sans toucher à celui du worker. Versions reprises de la CI, qui tourne en Python 3.13 sous Linux :

```powershell
py -3.13 -m venv $env:TEMP\essais-cpu
& $env:TEMP\essais-cpu\Scripts\Activate.ps1
python -m pip install numpy==2.3.5 scipy==1.17.0 Pillow==12.3.0 pytest==9.0.2 opencv-python-headless==4.11.0.86 plyfile==1.1.5 playwright==1.66.1
python -m pip install torch==2.10.0 torchvision==0.25.0 --index-url https://download.pytorch.org/whl/cpu
python -m playwright install chromium
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD = "1"
python -m pytest -q tools/atelier_3d/tests
deactivate
```

Attendu : **233 tests réussis** (résultat de la CI Linux). Sous Windows, tout écart est à noter avec le nom du test.

## 2. État du poste, sans rien installer

```powershell
$env:ATELIER_RACINE = "<racine des outils>"
$env:TETE_WORKER_PYTHON = "$env:ATELIER_RACINE\AnatomyProject-9F\generation\sharp2\.sharp2-worker\Scripts\python.exe"
& $env:TETE_WORKER_PYTHON -I -X utf8 tools/atelier_3d/tete/diagnostic.py
```

Le rapport (`<racine>\diagnostic\rapport.md`) contient des chemins du poste : ne pas le publier tel quel.

Pour voir les commandes d'un moteur sans les lancer :

```powershell
& $env:TETE_WORKER_PYTHON -I -X utf8 tools/atelier_3d/tete/installe.py facelift tout --simuler
```

## 3. L'interface

Lancer `tools\atelier_3d\ui.bat` depuis la copie d'essai, puis ouvrir http://127.0.0.1:8780.

| N° | Essai | Attendu |
|---|---|---|
| 3.1 | Ouvrir un moteur externe absent | « Non installé », volet « Installation » ouvert, liste des prérequis puis des dépendances |
| 3.2 | « Vérifier » sur **FaceAnything** puis **RealDenseFace** (installés à la main) | « installé à la main, non modifié », « existant, non modifié » ; **aucun** bouton sur le dépôt, l'environnement ni les paquets |
| 3.3 | Prérequis comparés à la réalité | git, pilote, Python 3.10, CUDA, outils C++, ffmpeg détectés correctement |
| 3.4 | Cliquer « Installer ce qui manque », puis **Annuler** | les commandes s'affichent, rien n'est créé sur le disque |
| 3.5 | « Vérifier avant de lancer » sur un moteur sans poids | erreur nommant le fichier manquant |
| 3.6 | « Erreurs » et « Libérer la mémoire » | le journal s'ouvre ; la mémoire est rendue |
| 3.7 | Fenêtre réduite à la largeur d'un téléphone | boutons lisibles, rien ne déborde |

## 4. Installation réelle : FaceLift

Recette : Python 3.10, torch 2.4.0 / CUDA 12.4, les paquets de leur `setup_env.sh`, `onnxruntime` (que `rembg` n’installe plus seul) et `diff-gaussian-rasterization`, compilé à un commit fixé. Les poids se téléchargent au premier lancement. Leur dépôt ne décrit que Linux.

1. Prérequis : installer avec les boutons ce qui manque (Python 3.10, CUDA 12.4, outils C++, ffmpeg). Dans Visual Studio Installer, cocher « Développement Desktop en C++ ». **Fermer puis relancer l’atelier** pour qu’il voie `CUDA_PATH` et ffmpeg.
2. « Installer ce qui manque ». Suivre le journal dans `_installation\journaux\` sous le dossier des sorties. La compilation est la dernière étape et la plus fragile.
3. « Vérifier » : dépôt à la version attendue, paquets installés, torch en `+cu124` et non `+cpu`, conflits `pip check`.
4. « État de l’installation » : CUDA disponible.
5. Lancer FaceLift sur une personne de test. Noter la durée, la mémoire GPU et les fichiers produits :

```powershell
& $env:TETE_WORKER_PYTHON -I -X utf8 tools/atelier_3d/tete/diagnostic.py --essai <dossier tête> facelift
```

Si la compilation échoue : envoyer la fin du journal. Causes probables, non vérifiées : `CUDA_PATH` pointant sur une autre version que 12.4, ou `cl.exe` introuvable (relancer l’atelier depuis « x64 Native Tools Command Prompt »).

Réussite : un PLY et une vidéo dans les sorties. La ressemblance se juge séparément (section 7).

## 5. LAM puis GAGAvatar

**LAM** — Python 3.10 requis (`py -3.10` doit répondre, sinon définir `TETE_PYTHON_BASE`). Torch 2.3.0 / CUDA 11.8. Leur guide Windows (`scripts/install/WINDOWS_INSTALL.md`) part de la **branche `feat/windows`** avec Visual Studio 2019, alors que l'atelier fixe un commit de la branche principale : si la compilation échoue, c'est la première piste. Restent à la main : `pytorch3d`, `diff-gaussian-rasterization`, `nvdiffrast`, `simple-knn`, et `FaceBoxesV2`.

**GAGAvatar** — leur installation passe par conda (`environment.yml`) : l'atelier clone le dépôt et télécharge les poids, les paquets se font à la main. Le poids `FLAME_with_eye.pt` suppose d'accepter la licence sur https://flame.is.tue.mpg.de. Leur sous-module `GAGAvatar_track` a son propre script de ressources, non pris en charge. Indiquer ensuite le python conda dans « Installation ».

## 6. Robustesse (après FaceLift)

| N° | Essai | Attendu |
|---|---|---|
| 6.1 | « Réinstaller » un paquet, puis le dépôt | confirmation avec avertissement d'écrasement ; les poids restent en place |
| 6.2 | Couper le réseau pendant une installation | échec signalé, détail dans « Erreurs » ; le bouton « Installer » reste proposé et la reprise aboutit (un dossier `.atelier-tmp` peut rester après un clonage coupé : il est effacé au suivant) |
| 6.3 | « Arrêter le moteur » pendant une installation | processus arrêtés (vérifier le gestionnaire des tâches) |
| 6.4 | Lancer un calcul pendant une installation | refus avec message clair |
| 6.5 | Télécharger les poids LAM, puis « Vérifier » | tailles correctes ; archives marquées « extrait » |

## 7. Comparaison des résultats

Avec le banc (`docs/BANC.md`), sur la même personne et la même photo : FlexAvatar (référence actuelle), FaceLift, LAM, GAGAvatar. Classer à l'aveugle avant de regarder les noms. Une photo vue par un moteur ne sert pas de témoin.

## Ensuite seulement

- Recettes des autres moteurs, à partir des journaux obtenus.
- Moteurs visant Linux (GTAvatar, PERSONA, Disco4D, SIPP) : WSL2 ou Docker, à décider.
- GTAvatar et SPARK demandent des vidéos prétraitées.

## Compte rendu à renvoyer

Pour chaque essai : numéro, réussi ou échec, dernières lignes du journal **après retrait des chemins du poste**, versions (Python, torch, CUDA, pilote). Dans la PR : un tableau récapitulatif, sans image ni journal complet.

| Moteur | Installation | Lancement | Durée | Pic GPU | Étapes manuelles ajoutées |
|---|---|---|---|---|---|
| FaceLift | | | | | |
| LAM | | | | | |
| GAGAvatar | | | | | |
