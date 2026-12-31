# Fiche par moteur : entrées, sorties, variantes, réglages

Établie le 24 décembre 2026 depuis le code. Les mesures, limites de résolution et correctifs sont dans [METHODES.md](METHODES.md).

Les **presets sont des points de départ non mesurés** : aucun n’a été comparé aux autres sur de vraies photos.

## 1. Où régler

| Moteurs | Interface | Ligne de commande |
|---|---|---|
| Tête en splats de l’atelier (FlexAvatar, Sapiens2, SHARP, hybride, MATCH) | atelier, bouton *Splats* : preset puis paramètres | `splats_choix.py <tête> <moteur> '{json}'` |
| Moteurs externes (tête, corps, cheveux) | atelier, *Moteurs externes* | `moteurs.py <tête> <moteur> '{json}' [--simuler]` |
| Orbite ±15–90°, 360°, ArtiFixer | menu Sharp2 : preset puis champs | `orbit_run.py`, `artifixer_run.py` |
| Multi-vues Nerfstudio | aucune | `gs_multivues.py` |

Le registre des moteurs de tête est `tools/atelier_3d/tete/moteurs.py` : y ajouter un paramètre ou un preset le fait apparaître dans l’atelier.

## 2. Tête en splats, moteurs de l’atelier

### FlexAvatar

- **Entrées** : Photos des vues de la tête (1 suffit)
- **Sorties** : avatar_photo.ply (splats, lumière des photos)
- **Durée** : 2 à 4 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Détail des photos sur le visage (`detail`) | oui | oui / non |
| Agrandir les petites photos (détail deviné) (`agrandir`) | oui | oui / non |
| Définition du détail (`resolution`) | 2048 | 1024 / 2048 ; avec détail seulement |
| Pas de réglage fin (`pas`) | 300 | 0 à 1000 ; 0 : sortie directe du réseau |

Presets : **Défaut**, **Rapide, sans détail** (`detail`=non), **Sans détail deviné** (`agrandir`=non).

### Sapiens2 5B, toutes les photos

- **Entrées** : Toutes les photos (pointmaps et normales Sapiens2)
- **Sorties** : tete_sapiens.ply
- **Durée** : 1 à 5 min

Chaque photo est calée en bloc : une rotation, une échelle, une position. Le calage point par point déformait le relief ; il est
désormais décoché par défaut dans « une photo » et dans SHARP. Les deux versions de Sapiens2 écrivent le même fichier : la dernière
calculée remplace l'autre.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Caler chaque photo sur la principale (`affiner`) | oui | oui / non |
| Finir le calage sur les traits du visage (essai) (`image`) | non | oui / non |
| Retirer ce qui contredit la photo principale (`contredit`) | oui | oui / non |
| Accorder les couleurs entre photos (`couleur`) | oui | oui / non |
| Côté jamais photographié : l'autre en miroir (`miroir`) | oui | oui / non |
| Orienter les points avec les normales 5B (`normales`) | oui | oui / non |
| Boucher les fentes de peau (`fentes`) | oui | oui / non |
| Plus de définition (`definition`) | non | oui / non ; environ 5 min, détail inventé par l'agrandissement |

Presets : **Défaut**, **Plus de définition** (`definition`=oui), **Sans miroir** (`miroir`=non).

### Sapiens2 5B, une photo

- **Entrées** : Photo principale (pointmap Sapiens2) et albedo
- **Sorties** : tete_sapiens.ply, comble_flame.ply
- **Durée** : 10 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Relief forcé sur notre forme (`caler`) | non | oui / non |
| Combler le non-vu avec la texture (`combler`) | non | oui / non |
| Force du calage (`force_calage`) | 0.7 | 0.0 à 1.0 ; sans effet si le calage est décoché |
| Un point tous les n pixels (`pas`) | 2 | 1 à 4 |
| Ruptures de profondeur (`net`) | 0 | 0 à 15 px ; 0 désactivé, 1 automatique |
| Seuil de rupture (`net_saut`) | 0.006 | 0.001 à 0.03 ; seuil de référence en m, adapté à la profondeur |
| Limiter le calage à la peau (`conformer_peau_seule`) | non | oui / non |
| Lissage par classe (`lisse`) | 0 | 0 à 5 pixels de grille |
| Seuil de pente parasite (`rampe`) | 0 | 0 à 100 ; 0 désactivé |
| Lissage du détecteur de pente (`rampe_lisse`) | 1.5 | 0.1 à 5 |
| Lissage des normales (`normale_mm`) | 0 | 0 à 10 mm |
| Limiter l’étirement (`limiter_etirement`) | non | oui / non |
| Étirement maximal (`etirement_max`) | 10 | 1 à 100 empreintes pixel, si limitation activée |
| Seuil des points volants (`volants`) | 0 | 0 à 0.05 m ; 0 désactivé |
| Seuil des rideaux (`rasant`) | 0 | 0 à 1 (cosinus) ; 0 désactivé |
| Points de comblement (`points_comble`) | 150000 | 1000 à 500000 ; si comblement activé |

Ces réglages expérimentaux réutilisent le worker existant. Bornes provisoires, pas de qualification GPU ni d'édition en temps réel ; les nouveaux correctifs sont désactivés par défaut.

Presets : **Défaut**, **Dense, 1 point par pixel** (`pas`=1), **Calé et comblé (ancien réglage)** (`caler`=oui, `combler`=oui).

### SHARP natif

- **Entrées** : photo principale entière (ou crop explicite), caméra scalaire.
- **Sorties** : sharp_natif.ply, camera.json ; repère caméra natif sans calage.
- **Durée** : non mesurée sur GPU ; une seule inférence, ni GNM ni Sapiens2.
- **Focale de remplacement** (`focale`) : vide pour le choix caméra de la photo principale, sinon focale ou EXIF.
- **Photo source de remplacement** (`photo_source`) : vide pour la principale ; permet de tester une nouvelle version sans reconstruire le mesh existant.

Preset : **Défaut**. Réutilise le worker et les poids ML-SHARP locaux ; pas de dépôt ou environnement supplémentaire à installer.

### SHARP posé sur la tête

- **Entrées** : Photo principale
- **Sorties** : tete_sharp.ply
- **Durée** : 20 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Relief forcé sur notre forme (`caler`) | non | oui / non |
| Plus de définition (`definition`) | non | oui / non ; points découpés, détail pris dans la photo |
| Force du calage (`force_calage`) | 0.7 | 0.0 à 1.0 ; sans effet si le calage est décoché |
| Marge autour de la tête (`marge`) | 0.25 | 0.0 à 1.0 |

Presets : **Défaut**, **Brut** (`caler`=non), **Calé (ancien réglage)** (`caler`=oui), **Plus de définition** (`definition`=oui).

### Hybride

- **Entrées** : Toutes les photos, maillage et textures de la tête
- **Sorties** : tete_hybride.ply
- **Durée** : 40 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Peau posée sur le maillage (`maillage`) | oui | oui / non |
| Cheveux SHARP au lieu de Sapiens2 (`cheveux_sharp`) | non | oui / non |
| Couleur réglée sur toutes les photos (`couleur`) | oui | oui / non |
| Points de peau (`points`) | 800000 | 100000 à 2000000 |
| Densité près des détails (`dense`) | 10.0 | 1.0 à 30.0 |
| Coque des cheveux (mm) (`coque_mm`) | 8.0 | 0.0 à 30.0 |
| Itérations de couleur (`iterations_couleur`) | 300 | 0 à 3000 |
| Pas d’optimisation de la couleur (`lr_couleur`) | 0.01 | 0.0001 à 0.1 |

Presets : **Défaut**, **Léger** (`points`=400000, `iterations_couleur`=100), **Cheveux SHARP** (`cheveux_sharp`=oui).

### MATCH

- **Entrées** : Toutes les photos (multi-vues)
- **Sorties** : tete_match.ply
- **Durée** : 25 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos aussi en miroir (`miroir`) | oui | oui / non |

Presets : **Défaut**, **Sans miroir** (`miroir`=non).

### Fusion de deux splats

Une tête complète, avec le visage plus net d’un autre moteur. « remplacer » met le visage de l’autre nuage à la place ; « adapter » garde les points de la tête complète et les déplace vers la forme de l’autre. « Régler en direct » prépare les deux nuages une fois (5 s) : largeur, bord, douceur, relief, couleurs et dose par zone agissent ensuite tout de suite dans la vue, avec un pinceau pour ajouter ou retirer une zone et le chargement d’une image alpha. La page (`fusion.js`) et le fichier (`splats_fusion.py`) font le même calcul.

- **Entrées** : Deux splats déjà créés
- **Sorties** : tete_fusion.ply
- **Durée** : 30 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Tête complète (`base`) | facelift | facelift / avatar / match |
| Visage (`visage`) | sapiens | sapiens / sharp |
| Façon de faire (`mode`) | remplacer | remplacer / adapter |
| Zone reprise (`zone`) | visage | visage / visage et cheveux / peinte |
| Largeur (mm) (`raccord_mm`) | 20 | 1 à 40 |
| Bord rentré (mm) (`decalage_mm`) | 0 | -8 à 25 |
| Douceur (%) (`douceur`) | 0 | 0 à 100 |
| Relief (%) (`relief`) | 100 | 0 à 100 |
| Couleurs (%) (`couleur`) | 100 | 0 à 100 |
| Front (%) (`z_front`) | 100 | 0 à 100 |
| Contour des yeux (%) (`z_yeux`) | 100 | 0 à 100 |
| Nez (%) (`z_nez`) | 100 | 0 à 100 |
| Pommettes (%) (`z_pommettes`) | 100 | 0 à 100 |
| Joues (%) (`z_joues`) | 100 | 0 à 100 |
| Lèvres (%) (`z_levres`) | 100 | 0 à 100 |
| Mâchoire (%) (`z_machoire`) | 100 | 0 à 100 |
| Menton (%) (`z_menton`) | 100 | 0 à 100 |

Presets : **Défaut**.

### Splats plus nets

Détail ajouté par agrandissement (deviné), forme inchangée.

- **Entrées** : Des splats déjà créés, ComfyUI local
- **Sorties** : tete_net.ply
- **Durée** : 2 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Splats à rendre plus nets (`source`) | facelift | fusion / facelift / avatar / match / sapiens / sharp |
| Agrandissement (`modele`) | kandinsky | seedvr2 / kandinsky / dlss5 / faceup / nomos / ultrasharp / seedvr2_7b |
| Pas de réglage (`pas`) | 500 | 100 à 2000 |

Presets : **Défaut**.

### Tête et corps en splats

La tête en splats posée sur le corps, en un seul nuage.

- **Entrées** : Des splats de tête et le corps
- **Sorties** : tete_corps.ply
- **Durée** : 30 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Tête (`source`) | avatar | avatar / facelift / fusion / net / match |
| Teinte du corps prise sur le cou (`couleur`) | oui | oui / non |
| Lumière de la photo sur le corps (`lumiere`) | oui | oui / non |
| Garder les habits de la tête (`habits`) | non | oui / non |
| Points du corps (`points`) | 700000 | 100000 à 2000000 |

Presets : **Défaut**.

## 3. Moteurs externes

**Jamais exécutés depuis ce dépôt.** Les lignes de commande suivent les dépôts officiels tels que lus le 24 décembre 2026 ; seules la simulation et un faux moteur ont été essayés. Il faut les installer à part, chacun avec son environnement.

| Moteur | Dépôt | Licence annoncée | Emplacements (variables) |
|---|---|---|---|
| UIKA | [ant-research/UIKA](https://github.com/ant-research/UIKA) | voir `LICENSE` et `LICENSES/` du dépôt ; FLAME et DINOv3 à obtenir à part | `TETE_UIKA`, `TETE_UIKA_PYTHON` |
| FaceLift | [weijielyu/FaceLift](https://github.com/weijielyu/FaceLift) | Apache 2.0 et *Adobe Research License* | `TETE_FACELIFT`, `TETE_FACELIFT_PYTHON` |
| Orbite 360 | [zju3dv/InfiniSplat](https://github.com/zju3dv/InfiniSplat) (v3), MiniMax H3 et son LoRA ORB360 par ComfyUI | voir `LICENSE` du dépôt et les fiches des modèles | `TETE_ORBITE360`, `TETE_ORBITE360_PYTHON`, `TETE_COMFY`, `TETE_COMFY_MODELES` |
| WorldMirror 3 | [Wang-pengfei/WorldMirror-3](https://github.com/Wang-pengfei/WorldMirror-3) | Apache 2.0 | `TETE_WORLDMIRROR3`, `_PYTHON` ; poids `weights/WorldMirror-3/model.safetensors` |
| CAP4D | [felixtaubner/cap4d](https://github.com/felixtaubner/cap4d) | CC BY-NC 4.0 | `TETE_CAP4D`, `TETE_CAP4D_PYTHON`, `TETE_PIXEL3DMM`, `TETE_BASH` |
| Face Anything | [kocasariumut/FaceAnything](https://github.com/kocasariumut/FaceAnything) | CC BY-NC 4.0 | `TETE_FACEANYTHING`, `TETE_FACEANYTHING_PYTHON` |
| UVFaceFusion | [grignarder/UVFaceFusion](https://github.com/grignarder/UVFaceFusion) | GPL v3 ; VGGT et Pixel3DMM sous leurs propres licences | `TETE_UVFACEFUSION`, `TETE_UVFACEFUSION_PYTHON` |
| RealDenseFace | [LinzhouLi/RealDenseFace](https://github.com/LinzhouLi/RealDenseFace) | MIT ; FLAME à part | installation actuelle `Face3D/RealDenseFace` et `venv-rdf` ; `TETE_REALDENSE`, `_PYTHON` |
| UP2You | [zcai0612/UP2You](https://github.com/zcai0612/UP2You) | MIT (code) ; corps SMPL-X à part | `TETE_UP2YOU`, `_PYTHON` ; poids dans `pretrained_models/` et `human_models/` |
| SIPP 2.0 | [biomac-group/sipp2](https://github.com/biomac-group/sipp2) | voir `LICENSE` ; SMPL, SKEL, HIT non commerciaux | tourne à part (`docker compose up`) ; `tete/sipp_client.py` lui envoie la photo, sur ce poste seulement |
| ETCH-X | [XiaobenLi00/ETCH-X](https://github.com/XiaobenLi00/ETCH-X) | voir le dépôt | `TETE_ETCHX`, `_PYTHON` (premier environnement) ; le second python est un paramètre |
| VGGTFace | [grignarder/vggtface](https://github.com/grignarder/vggtface) | MIT ; VGGT et Pixel3DMM à part | `TETE_VGGTFACE`, `_PYTHON` |
| LAM | [aigc3d/LAM](https://github.com/aigc3d/LAM) | Apache 2.0 | `TETE_LAM`, `_PYTHON` |
| InstantGaussianAvatar | [RaymondJiangkw/InstantGaussianAvatar](https://github.com/RaymondJiangkw/InstantGaussianAvatar) | non trouvée | `TETE_IGA`, `_PYTHON` |
| GAGAvatar | [xg-chu/GAGAvatar](https://github.com/xg-chu/GAGAvatar) | MIT | `TETE_GAGAVATAR`, `_PYTHON` |
| SAFE-Hair | [SAFE-Hair/Code](https://github.com/SAFE-Hair/Code) | poids non commerciaux (données d’entraînement) | `TETE_SAFEHAIR` (sous-dossier `SAFE-Hair/`), `_PYTHON` ; gabarit `assets/usc_template.npz` à construire |
| LHM++ | [aigc3d/LHM-plusplus](https://github.com/aigc3d/LHM-plusplus) | Apache 2.0 | `TETE_LHMPP`, `_PYTHON` |
| PSHuman | [pengHTYX/PSHuman](https://github.com/pengHTYX/PSHuman) | voir `LICENSE.txt` du dépôt | `TETE_PSHUMAN`, `_PYTHON` |
| GaussianAvatar | [aipixel/GaussianAvatar](https://github.com/aipixel/GaussianAvatar) | voir `LICENSE` ; SMPL à part | `TETE_GSAVATAR`, `_PYTHON` ; fichiers à déposer soi-même, voir sa fiche |
| GTAvatar | [KelianB/GTAvatar](https://github.com/KelianB/GTAvatar) | Apache 2.0 ; FLAME et rasteriseur gaussien non commerciaux | `TETE_GTAVATAR`, `_PYTHON` |
| PERSONA | [mks0601/PERSONA_RELEASE](https://github.com/mks0601/PERSONA_RELEASE) | non indiquée | `TETE_PERSONA`, `_PYTHON` |
| Disco4D | [disco-4d/Disco4D](https://github.com/disco-4d/Disco4D) | S-Lab License annoncée, fichier non trouvé | `TETE_DISCO4D`, `_PYTHON` |
| SPARK | [KelianB/SPARK](https://github.com/KelianB/SPARK) | CC BY-NC-SA ; parties MPI non commerciales | `TETE_SPARK`, `_PYTHON` |
| WebAvatar | [1231234zhan/webavatar](https://github.com/1231234zhan/webavatar) | MIT ; SMPL-X non commercial | `TETE_WEBAVATAR`, `_PYTHON` |

**Candidats non intégrés** (lecture du 24 décembre 2026) : Avat3r et FlexAvatar++ (pas de code trouvé), AniGS (code non publié), LayGA et LoGAvatar (dépôt non trouvé), TaoAvatar (page de projet seulement), HumanSplat (aucun script trouvé qui charge des poids et produise des gaussiennes depuis une photo), HAHA (aucun moyen documenté d’y faire entrer nos vidéos), PhysHead (captures multivues Ava-256). Les pages `github.io` et l’université de Tianjin n’étaient pas joignables depuis la session : « non trouvé » ne veut pas dire « n’existe pas ».

Non intégré comme générateur : [HRM2Avatar](https://github.com/alibaba/Taobao3D/tree/main/HRM2Avatar) (Apache 2.0). Le code publié affiche et anime des avatars déjà construits, sur iOS, visionOS et macOS seulement ; ni reconstruction ni entraînement.

Écartés après lecture : [IDOL](https://github.com/yiyuzhuang/IDOL) (entrées écrites en dur dans `run_demo.py`, poses SMPL-X exigées), [DiGS-Avatar](https://github.com/KLMAV-CUC/DiGS-Avatar) (ne lit que des lots prétraités), Fast SAM 3D Body et Human3R (orientés vitesse ou scène), 3DRealHead (lien du modèle en « TODO »), LHM (remplacé par LHM++).


Par défaut : `<ATELIER_RACINE>/Engines/UIKA`, `Engines/FaceLift`, `Engines/UVFaceFusion`, etc. (voir `chemins.moteur` ; un moteur resté à la racine est encore trouvé), avec `venv/Scripts/python.exe` ; Face Anything réutilise `<ATELIER_RACINE>/FaceAnything/src` et son `venv`, comme le reste de l’atelier. Le code de UVFaceFusion annonce un nettoyage à venir et attend `pretrained_weights/vggt_weights.pt` et `fusion_net.pth`. Si vos installations sont ailleurs, renseigner les variables.

Les sorties vont dans `<tête>/splats/externe/<moteur>/` avec `run.json` (paramètres et commandes). Elles sont **dans le repère du moteur, pas calées sur la tête de l’atelier**, donc absentes du studio. FaceLift fait exception (voir sa section). CAP4D demande un shell bash pour le suivi FLAME (WSL ou Git Bash, non essayé) et annonce plus de 64 Go de RAM.

### UIKA

- **Entrées** : 1 à N photos sans pose ; en option une séquence de mouvement suivie par VHAP
- **Sorties** : uika.ply (splats au repos) ; avec un mouvement : video.mp4, frames/ RGBA, metadata.json
- **Durée** : 1 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |
| Dossier de mouvement (VHAP) (`motion_dir`) | vide | chemin ; vide : la tête au repos, sans vidéo |
| Caméra (`camera_path`) | motion | motion / orbit |
| Taille de rendu (`render_size`) | 512 | 256 à 2048 |
| Images par passe (0 : toutes) (`render_chunk_size`) | 0 | 0 à 512 ; baisser si la mémoire manque |
| Orbite : rayon x (`radius_x`) | 0.35 | 0.0 à 2.0 |
| Orbite : rayon y (`radius_y`) | 0.8 | 0.0 à 2.0 |
| Enregistrer la vidéo (`save_video`) | oui | oui / non |
| Enregistrer les images (`save_frames`) | oui | oui / non |
| Planche des références (`ref_grid`) | non | oui / non |

Presets : **Défaut**, **Tour en orbite** (`camera_path`=orbit), **Peu de mémoire** (`render_chunk_size`=16).

### FaceLift

- **Entrées** : Une photo (chaque photo est traitée seule)
- **Sorties** : gaussians.ply, multiview.png, output.png, turntable.mp4 ; tete_facelift.ply une fois posé
- **Durée** : 1 à 2 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale / toutes |
| Graine (`seed`) | 4 | 0 à 2147483647 |
| Guidage des vues générées (`guidance_scale_2D`) | 3.0 | 0.0 à 20.0 |
| Étapes de diffusion (`step_2D`) | 50 | 1 à 200 |
| Détourer avec Sapiens2 (`detourage`) | oui | oui / non |
| Poser sur la tête (`poser`) | oui | oui / non |

Presets : **Défaut**, **Aperçu** (`step_2D`=20), **Poussé** (`step_2D`=75).

`facelift_tete.py` détoure la photo avec le masque Sapiens2 (le détourage de FaceLift garde aussi les personnes derrière), puis pose tout le nuage sur la tête : une rotation, une échelle, une position, par les repères du visage. Le résultat devient une couche du studio, exportable et notée comme les autres splats. Les côtés et l’arrière sont inventés par le modèle. Essayé sous Windows avec une RTX 4090 : environ 1 minute et 16 Go de mémoire vidéo. Au premier lancement, FaceLift télécharge ses poids (9,3 Go) et un fichier VGG19 (0,5 Go), rangés dans son dossier.

### Orbite 360

- **Entrées** : Une photo de face, ComfyUI local avec MiniMax H3
- **Sorties** : tete_orbite360.ply, vues/ (images générées)
- **Durée** : 4 à 6 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Graine (`seed`) | 4 | 0 à 2147483647 |
| Étapes de diffusion (`etapes`) | 20 | 8 à 50 |
| Vues gardées pour les splats (`vues`) | 16 | 10 à 24 ; au-delà de 16, une carte de 24 Go déborde et ralentit beaucoup |
| Inventer le dos depuis le contour (`dos_auto`) | non | oui / non ; contour de face retourné puis FLUX 3 Klein ; utile avec une photo de profil |
| Force du LoRA d’orbite (`force`) | 1.0 | 0.0 à 1.5 |
| Style d’orbite (`style`) | orb360 | orb360, fige ; orb360 : tour horaire minuté ; fige : instant figé, la photo au début et à la fin |
| Turbo, 4 étapes (`turbo`) | non | oui / non ; bien plus rapide, moins régulier |
| Entraîner les splats sur tout le tour (`entrainer`) | non | oui / non ; environ 2 min de plus ; gardé seulement s’il fait mieux sur des images jamais apprises |
| Tours d’en haut et d’en bas (±30°) (`hauteurs`) | non | oui / non ; environ 20 min de plus ; bien meilleur vu de haut et de bas, rien de visible à hauteur des yeux ; inventé |
| Réparer les vues avec Difix (`difix`) | non | oui / non ; quelques minutes de plus ; nettoie surtout les yeux et le bas du visage ; peut un peu changer la forme ; recherche, non commercial |

Presets : **Défaut**, **Aperçu** (`etapes`=12, `vues`=12).

`orbite360.py` recadre la photo sur la tête, demande un tour complet à MiniMax H3 (LoRA `minimax_h3_orb360_step1500`, 124 images de 768 px) dans un ComfyUI à part, détoure les vues gardées avec Sapiens2, lance InfiniSplat v3 sans lui donner de caméras, retire les splats qui tombent sur le fond, puis pose la tête comme FaceLift. Seule la vue de face est une vraie photo : **les côtés et l’arrière sont inventés**. InfiniSplat v3 ne sert pas avec 2 ou 3 photos éloignées : ses caméras sont alors fausses et le visage se dédouble. Un seul sujet a servi aux essais.

### CAP4D

- **Entrées** : 1 à 100 photos ; suivi FLAME par Pixel3DMM
- **Sorties** : images générées, modèle d’avatar, animation et exported_animation.ply
- **Durée** : des heures (annoncé par le dépôt)

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |
| Vues générées (`generation`) | default | debug / low_quality / medium_quality / default ; 28, 210, 420 ou 840 images de 512 px |
| Entraînement de l’avatar (`avatar`) | default | debug / low_quality / medium_quality / default / high_quality ; 1 000 à 100 000 itérations |
| Taille de lot (`batch_size`) | 1 | 1 à 16 |
| Animation (fit.npz) (`animation`) | vide | chemin ; vide : exemple du dépôt CAP4D |
| Trajectoire caméra (.npz) (`trajectoire`) | vide | chemin ; vide : orbite d’exemple |
| Exporter le PLY animé (`export_ply`) | oui | oui / non |
| PLY compressé (`compress_ply`) | non | oui / non ; peut provoquer un tremblement |

Presets : **Défaut**, **Essai d’installation** (`generation`=debug, `avatar`=debug), **Rapide** (`generation`=low_quality, `avatar`=low_quality), **Moyen** (`generation`=medium_quality, `avatar`=medium_quality).

### Face Anything

- **Entrées** : Une photo, plusieurs, ou une vidéo (ici : les photos de la tête)
- **Sorties** : ply/ (géométrie, canonique, suivi), cameras.json, raw_predictions.npz, maps/, vidéos
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |
| Sorties (`outputs`) | all | all / ply,raw / pointcloud,depth,normals / canonical,tracks |
| Traitement (`process_mode`) | all-at-once | all-at-once / one-by-one ; ensemble : plus cohérent ; une par une : plus détaillé |
| Définition du modèle (`process_res`) | 504 | 252 à 2016 |
| Taille des vidéos (`render_size`) | 1024 | 256 à 4096 |
| Mouvement de caméra (`orbit`) | sway | sway / turntable / none |
| Amplitude (degrés) (`orbit_amplitude`) | 80 | 0 à 180 |
| Images d’orbite (une seule photo) (`orbit_frames`) | 80 | 1 à 600 |
| Écarter les points peu sûrs (centile) (`conf_percentile`) | 0.0 | 0.0 à 99.0 |
| Repère commun aux vues (poses prédites) (`use_predicted_poses`) | non | oui / non |
| Garder le fond (`no_background_removal`) | non | oui / non |
| Poids (`checkpoint`) | vide | chemin ; vide : checkpoints/checkpoint.pt du dépôt |

Presets : **Défaut**, **Géométrie seule** (`outputs`=ply,raw), **Détail, une par une** (`process_mode`=one-by-one, `process_res`=756).

### UVFaceFusion

- **Entrées** : Plusieurs photos (la démo en ligne en demande 16)
- **Sorties** : result.ply (maillage, résolution de base), cartes UV et masques du prétraitement
- **Durée** : moins de 3 s annoncées, hors prétraitement

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |

Presets : **Défaut**.

### VGGTFace

- **Entrées** : Plusieurs photos
- **Sorties** : result.ply (maillage), prétraitement
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |

Presets : **Défaut**.

### LAM

- **Entrées** : Une photo ; en option une séquence de mouvement
- **Sorties** : lam.ply (splats au repos) ; avec un mouvement : vidéo, images
- **Durée** : 1 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Séquence de mouvement (`mouvement`) | vide | chemin ; vide : la tête au repos, sans vidéo |
| Poids (`modele`) | vide | chemin ; vide : LAM-20K dans model_zoo/ |
| Images par seconde (`render_fps`) | 30 | 1 à 60 |
| Exporter le PLY (`save_ply`) | oui | oui / non |

Presets : **Défaut**.

### InstantGaussianAvatar

- **Entrées** : Une photo et un dossier d’images de pilotage
- **Sorties** : images animées
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Images de pilotage (`pilotage`) | vide | chemin ; vide : demo/motion_sequences |
| Dossier des poids (`poids`) | vide | chemin ; vide : checkpoints/ |
| Modèle de l’article (ancien) (`legacy`) | non | oui / non |
| Même cadrage pour toutes les images de pilotage (`cadrage_fixe`) | non | oui / non |

Presets : **Défaut**, **Modèle de l’article** (`legacy`=oui).

### GAGAvatar

- **Entrées** : Une photo ; en option un pilote (image ou dossier)
- **Sorties** : gagavatar.ply (splats au repos, première couleur du moteur) ; avec un pilote : images
- **Durée** : 1 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Image ou dossier pilote (`pilote`) | vide | chemin ; vide : la tête au repos, sans images animées |
| Poids (`poids`) | vide | chemin ; vide : assets/GAGAvatar.pt |
| Refaire le suivi (`resuivre`) | non | oui / non |

Presets : **Défaut**.

### WorldMirror 3

- **Entrées** : Plusieurs photos du même moment, ou une vidéo
- **Sorties** : pointcloud.ply (points colorés), caméras
- **Durée** : 20 s

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |
| Écart entre les points (`voxel_size`) | 0.0005 | 0.0001 à 0.02 ; petit : plus de détail et de points |
| Points au plus (`max_points`) | 1500000 | 100000 à 5000000 |
| Retrait des points au bord des objets (`edge_threshold`) | 0.03 | 0.0 à 1.0 ; 0 : aucun |

Presets : **Défaut**, **Aperçu** (`voxel_size`=0.002, `max_points`=500000).

Essayé le 29 décembre 2026 sous Windows 11, RTX 4090 : 32 photos en 17 s. Très précis quand la caméra tourne autour d’un sujet immobile ; faux quand la personne tourne la tête d’une photo à l’autre. Python 3.11 avec l’environnement commun des têtes et `pypose==0.9.5`. Le filtre de visibilité demande Triton, il est coupé.

### WorldMirror 2

- **Entrées** : Plusieurs photos du même moment, ou une vidéo
- **Sorties** : gaussians.ply, points, caméras, cartes
- **Durée** : 1 min

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | toutes | principale / toutes |
| Taille de calcul (`target_size`) | 952 | 280 à 952 ; côté long, en pixels ; baisser si la mémoire manque |
| Points incertains retirés (%) (`confidence_percentile`) | 0.0 | 0.0 à 90.0 |
| Splats au plus (`compress_gs_max_points`) | 5000000 | 100000 à 5000000 |

Presets : **Défaut**, **Aperçu** (`target_size`=518).

### SAFE-Hair

- **Entrées** : Un portrait
- **Sorties** : mèches .npz, .ply, .obj, .hair, .data et aperçu
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Formats (`formats`) | npz,ply,obj,hair,data | npz,ply,obj,hair,data / obj,ply / hair |
| Itérations d’affinage (`iters`) | 500 | 0 à 5000 |
| Sans affinage (`no_refine`) | non | oui / non |
| Hauteur de la tête dans l’image (max) (`fill`) | 0.5 | 0.2 à 0.9 |
| Graine (-1 : au hasard) (`seed`) | -1 | -1 à 2147483647 |
| Garder aussi la sortie brute (`save_raw`) | non | oui / non |
| Poids (`poids`) | vide | chemin ; vide : checkpoints/safehair_hair20k.pt |

Presets : **Défaut**, **Affinage long** (`iters`=1500), **Réseau seul** (`no_refine`=oui, `save_raw`=non).

### LHM++

- **Entrées** : Photos du corps
- **Sorties** : corps.ply (splats)
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps / principale |
| Modèle (`modele`) | LHMPP-700M-PixelShuffle | LHMPP-700M-PixelShuffle / LHMPP-700M-SMPLX-FREE |
| Vues de référence au plus (`ref_view`) | 8 | 1 à 64 |
| Pose SMPL-X (.json) (`pose`) | vide | chemin ; vide : pose en T |

Presets : **Défaut**, **Sans SMPL-X** (`modele`=LHMPP-700M-SMPLX-FREE).

### PSHuman

- **Entrées** : Une photo du corps (chaque photo est traitée seule)
- **Sorties** : vues générées et maillage
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps / principale |
| Taille du sujet dans la vue (`crop_size`) | 740 | 400 à 768 |
| Graine (`seed`) | 600 | 0 à 2147483647 |
| Guidage (`guidage`) | 3.0 | 0.0 à 20.0 |
| Étapes de diffusion (`etapes`) | 40 | 1 à 200 |
| Itérations du maillage (`iters`) | 700 | 50 à 3000 |
| Itérations de couleur (`clr_iters`) | 200 | 0 à 2000 |
| Exporter en GLB (`save_glb`) | non | oui / non |
| Remplacer les mains (`replace_hand`) | non | oui / non |

Presets : **Défaut**, **Aperçu** (`etapes`=20, `iters`=300), **Poussé** (`iters`=1200, `clr_iters`=400).

### RealDenseFace

- **Entrées** : Une photo
- **Sorties** : paramètres FLAME (.npz) et planche de contrôle (.jpg)
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Modèle (`modele`) | vitb | vitb / vits ; ViT-B : une image ; ViT-S : plus rapide |
| Champ vertical (degrés, 0 : cherché) (`fov`) | 0.0 | 0.0 à 120.0 |
| Coefficients d’expression (`expressions`) | 100 | 100 / 50 |
| Opacité du maillage sur la planche (`alpha`) | 0.5 | 0.0 à 1.0 |
| Compiler le modèle (plus rapide après le premier passage) (`compile`) | non | oui / non ; peut demander les outils Visual C++ |

Presets : **Défaut**, **Rapide** (`modele`=vits).

### UP2You

- **Entrées** : Plusieurs photos de la personne
- **Sorties** : vues redressées, normales et maillage .obj
- **Durée** : non mesurée (1,5 min annoncées par les auteurs)

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps / toutes / principale |
| Modèle de diffusion de base (`base`) | Manojb/stable-diffusion-2-1-base | texte |
| Modèle de détourage (`segmentation`) | ZhengPeng7/BiRefNet | texte |

Presets : **Défaut**.

### SIPP 2.0 (anatomie)

- **Entrées** : Une photo en pied, stature, masse et sexe (mesures de la personne) ; SIPP démarré sur ce poste
- **Sorties** : paquet SIPP (modèle OpenSim, tissus)
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps / principale |
| Adresse de SIPP (`url`) | http://127.0.0.1:8080 | texte ; ce poste seulement |
| Modèle de tissus (`tissus`) | hit | hit / soma / smpl ; smpl : sans tissus internes |

Presets : **Défaut**.

### ETCH-X

- **Entrées** : Maillage habillé à l’échelle du mètre (scan, ou sortie d’un autre moteur remise à l’échelle)
- **Sorties** : corps SMPL-X recalé
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Maillage habillé (.obj, .ply) (`maillage`) | vide | chemin ; obligatoire |
| Données d’entraînement (`variante`) | 4d-dress | 4d-dress / cape / cloth3d_amass |
| Ajuster aussi les mains (`mains`) | non | oui / non |
| Python du second environnement (`python2`) | vide | chemin ; obligatoire (étape de recalage) |

Presets : **Défaut**.

### Orbite H3 ControlNet

- **Entrées** : Photo principale et export GLB de la tête (ou autre maillage) ; ComfyUI démarré
- **Sorties** : images, vidéo, scène COLMAP avec provenance
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | principale | principale |
| Angle (± degrés, ou 360) (`angle`) | 30 | 15 / 30 / 45 / 60 / 75 / 90 / 360 |
| Dossier de ComfyUI (`comfy_dir`) | vide | chemin ; obligatoire |
| Adresse de ComfyUI (`comfy`) | http://127.0.0.1:8188 | texte |
| Maillage (.glb ou .npz) (`maillage`) | vide | chemin ; vide : export GLB de la tête |
| Caméra du maillage (.json) (`camera`) | vide | chemin ; vide : celle de l’export |
| Largeur (`largeur`) | 576 | 64 à 2048 |
| Images 17n+5 (0 : auto) (`images`) | 0 | 0 à 600 |
| Graine (`graine`) | 1 | 0 à 2147483647 |
| Force du ControlNet (`force`) | 1.0 | 0.0 à 2.0 |
| Part des étapes guidées (`fin`) | 1.0 | 0.0 à 1.0 |
| Description (cheveux, vêtements) (`prompt`) | vide | texte |
| RefMod (`refmod`) | vide | texte |
| Turbo (4 étapes) (`turbo`) | non | oui / non |
| Agrandissement latent H3 (`latent`) | non | oui / non |
| Kandinsky 2x (`kandinsky`) | non | oui / non |
| CrossView (`crossview`) | non | oui / non |
| Seconde photo (`photo_finale`) | vide | chemin ; facultative |
| Azimut de la seconde photo (0 : fin) (`angle_finale`) | 0 | 0 à 360 |

Presets : **Défaut**, **Aperçu turbo** (`turbo`=oui), **Haute définition** (`latent`=oui, `kandinsky`=oui), **Tour complet** (`angle`=360).

### ArtiFixer

- **Entrées** : Scène COLMAP
- **Sorties** : vues corrigées
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Scène COLMAP (`scene`) | vide | chemin ; vide : dernière orbite de cette personne |
| Dossier des modèles et résultats (`donnees`) | vide | chemin ; vide : <racine>/ArtiFixer-data |
| Modèle (`modele`) | 1.3b | 1.3b / 14b |
| Une ancre toutes les n vues (0 : toutes) (`ancres`) | 6 | 0 à 100 |

Presets : **Défaut**, **14B** (`modele`=14b), **Toutes les vues en ancres** (`ancres`=0).

### Multi-vues Nerfstudio

- **Entrées** : Vidéo, dossier de photos ou panoramas 360
- **Sorties** : scène COLMAP, PLY
- **Durée** : non mesurée

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Vidéo ou dossier (`source`) | vide | chemin ; obligatoire |
| Entrée équirectangulaire (360) (`equirect`) | non | oui / non |
| Images tirées d’une vidéo (`images`) | 300 | 20 à 2000 |
| Itérations (`iterations`) | 30000 | 1000 à 100000 |

Presets : **Défaut**, **Aperçu** (`images`=120, `iterations`=7000).

### GaussianAvatar

- **Entrées** : Dossier d’une vidéo préparée : images/, masks/, cameras.npz et poses SMPL (poses_optimized.npz)
- **Sorties** : corps.ply (splats, pose neutre) et images dans d’autres poses
- **Durée** : non mesurée sur une vraie vidéo

Corps entier depuis une seule vidéo (à ne pas confondre avec GaussianAvatars, qui fait la tête). Code des auteurs de février 2024. **Essayé ici avec un corps et une vidéo de synthèse seulement** : la chaîne va jusqu’au bout sous Windows, la qualité sur une vraie personne n’est pas connue.

À déposer dans `assets/` du dépôt :

- `assets.zip` (16,5 Mo, lien Google Drive de leur page), à extraire ;
- dans `smpl_files/smpl/`, `SMPL_NEUTRAL`, `SMPL_FEMALE` ou `SMPL_MALE` (`.npz` ou `.pkl`, selon le modèle choisi), SMPL 1.1.0, compte gratuit sur [smpl.is.tue.mpg.de](https://smpl.is.tue.mpg.de).

La vidéo doit déjà être préparée, au format d’InstantAvatar : l’atelier n’extrait pas encore les poses SMPL. Une seule caméra est attendue ; si elle bouge, donner les poses dans le repère de la caméra. `gsavatar_lance.py` enchaîne leurs scripts sans modifier leur dépôt, et refait en calcul simple leur carte des positions, qui demandait une fenêtre OpenGL.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Dossier de la vidéo préparée (`donnees`) | vide | chemin ; obligatoire |
| Modèle SMPL (`genre`) | neutral | neutral / female / male |
| Tours d’entraînement (`epoques`) | 200 | 1 à 1000 |
| Images par pas (`lot`) | 2 | 1 à 8 |
| Apparence selon la pose (`apparence`) | non | oui / non |
| Images dans d’autres poses (`images_test`) | 60 | 1 à 480 |

Presets : **Défaut**, **Aperçu** (`epoques`=40, `images_test`=10).

### GTAvatar

Installer selon le dépôt (`setup_env.sh`, FLAME 2020 à la main, `setup_assets.sh`) ; 5 Go de GPU annoncés. La vidéo se prétraite hors de l’atelier. Sorties : `atelier/checkpoints/`, `atelier/render/`. Aucun export de maillage n’est documenté.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Dossier de données prétraitées (`donnees`) | vide | chemin ; obligatoire |
| Prétraitement utilisé (`type`) | MonoFace | MonoFace, HRAvatar |
| Époques (`epochs`) | 15 | 1 à 100 |
| Images de test réservées (fin de vidéo) (`test`) | 350 | 1 à 5000 |
| Images par seconde de la vidéo (`ips`) | 25 | 1 à 120 |

Presets : **Défaut**, **Aperçu** (`epochs`=5).

### PERSONA

Une photo, mais les vues d’entraînement sont **générées** (MimicMotion) : rien n’est observé hors de la photo. Ses scripts écrivent dans son dépôt (`avatar/data`, `avatar/output`) et créent un lien avec `ln -s`. L’animation (pose tirée d’une vidéo) n’est pas lancée. La lecture des données par `avatar/` n’a pas été vérifiée : le transfert du dossier préparé est à confirmer au premier essai.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps, principale |

Presets : **Défaut**.

### Disco4D

Enchaînement de `run_img_synthesis.sh`, avec nos noms de dossier ; les vues de côté et de dos sont **générées** (SV3D). Testé par les auteurs sous Ubuntu 22, CUDA 11.8. Photo et intermédiaires restent dans `data/` du dépôt.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Photos données au moteur (`photos`) | corps | corps, principale |
| Détourer et recentrer la photo (`detourer`) | oui | oui / non |

Presets : **Défaut**.

### SPARK (MultiFLARE)

Depuis `MultiFLARE/` ; FLAME 2020 et texture BFM convertie à installer selon le dépôt. Sorties : `atelier/meshes/mesh_latest.obj`, `atelier/network_weights/`. L’adaptation du suivi temps réel (seconde étape) n’est pas lancée. La priorité de la ligne de commande sur le fichier de configuration est celle de configargparse, non vérifiée ici.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Dossier des vidéos prétraitées (`donnees`) | vide | chemin |
| Sous-dossiers d’entraînement (`sequences`) | 1 2 3 4 | texte libre |
| Itérations (`iterations`) | 3000 | 100 à 20000 |
| Configuration de base (`config`) | configs/example.txt | chemin |

Presets : **Défaut**, **Aperçu** (`iterations`=600).

### WebAvatar

Code de l’article « High-Fidelity Mobile Avatars with Pruned Local Blendshapes » (CVPR 2026). C’est un entraînement sur capture multivue calibrée : des photos isolées d’une personne ne suffisent pas. Étapes : grille de poids si elle manque, `train.py`, puis `test.py`. À fournir : `smpl_model/smplx/SMPLX_NEUTRAL.npz` et l’exécutable `script/PointInterpolant` (AnimatableGaussians). Installation de leur README : `pip install uv` puis `uv sync` (Python 3.10, CUDA 12.1, torch 2.4.1). Aucune instruction Windows. Leur visionneuse WebGPU est un dépôt séparé ([webavatar-rust](https://github.com/1231234zhan/webavatar-rust)), non intégré. Les noms des fichiers de `config/` n’ont pas été lus.

| Paramètre | Défaut | Valeurs |
|---|---|---|
| Dossier du sujet (`donnees`) | vide | chemin |
| Configuration (`config`) | vide | chemin relatif au dépôt |
| Itérations (`iterations`) | 1100000 | 1000 à 2000000 |
| Images de contrôle (`images_test`) | 500 | 1 à 5000 |

Presets : **Défaut**, **Aperçu** (`iterations`=20000, `images_test`=20).

### Environnement commun des têtes

LAM, UIKA, GAGAvatar et WorldMirror 2 partagent un seul environnement, essayé sous Windows 11 avec une RTX 4090. Le choisir comme python de chacun dans ses réglages.

1. Python 3.11, `torch==2.7.1+cu128`, `torchvision==0.22.1+cu128`, `xformers==0.0.31.post1`, `numpy==1.26.4`, `transformers==4.45.2`, `pytorch3d` 0.7.8, `nvdiffrast` 0.4.0, `chumpy==0.70`, `tensorboard`, `onnx2torch`, `face-detection-tflite==0.6.0` (sans ses dépendances) et `ai-edge-litert`.
2. À compiler avec Visual Studio 2022 (14.44) et CUDA 12.8 : `diff_gaussian_rasterization` (ashawkey), `diff_gaussian_rasterization_32d` (GAGAvatar), `gsplat==1.5.3` depuis ses sources, et FaceBoxesV2 de LAM.
3. `flash_attn` n’existe pas pour Windows : un module `flash_attn_interface` dont `flash_attn_func` appelle l’attention de PyTorch le remplace pour WorldMirror 2.
4. GAGAvatar télécharge aussi DINOv2, Mask2Former et deux réseaux d’entraînement au premier lancement ; il faut donc un premier lancement en ligne.

`tete/avatars_splats.py` règle les autres écarts (noms retirés de NumPy et SciPy, chemins Linux) sans modifier les dépôts.

## 4. Réglages dans l’atelier

Chaque moteur est rangé à son étape : *Visage* (RealDenseFace, Face Anything, UVFaceFusion, VGGTFace), *Cheveux* (SAFE-Hair), *Corps* (LHM++, PSHuman, UP2You, SIPP 2.0, ETCH-X, GaussianAvatar), *Splats* (les autres, plus l’orbite, ArtiFixer et le multi-vues). Sous chaque moteur :

- **Installation** : dossier et python, enregistrés dans `<ATELIER_RACINE>/moteurs_local.json` (hors du dépôt, chemins relatifs à la racine) ; vide revient à `chemins.py` ;
- les réglages sont **gardés par personne** dès qu’on les change (`<tête>/splats/moteurs.json`) ;
- **Mon preset** enregistre le réglage courant sous un nom, pour toutes les personnes.

Selon le mode de l’atelier : **Simple** ne montre aucun moteur ; **Par zone** montre moteurs, presets et paramètres ; **Expert** ajoute l’installation et les presets personnels (l’installation s’affiche aussi tant qu’un moteur n’est pas installé).

### Mesures de la personne

Étape *Corps* : stature, masse, sexe et tours au mètre ruban, gardés dans `<tête>/mesures.json`. L’écart entre la hauteur du modèle et la stature s’affiche ; la case « Caler l’échelle de l’export sur la stature » met le maillage exporté à cette taille (échelle uniforme : les proportions ne changent pas). Les tours sont enregistrés pour comparaison, sans calcul automatique.

Non branchés : [SOMA-X](https://github.com/NVlabs/SOMA-X) (son convertisseur lit les fichiers d’entraînement de SAM 3D Body, pas nos sorties), [SKEL-X](https://github.com/MiliLab/SKELX) (code annoncé, pas publié), Anny (modèle de corps, pas une reconstruction). HIT est appelé par SIPP 2.0.

## 5. Autres moteurs du dépôt

| Moteur | Entrées | Sorties | Variantes | Réglages (défaut) |
|---|---|---|---|---|
| Atelier, tête (maillage) | 1 à N photos | OBJ, PLY, GLB, USDA ; albedo, normal, roughness, specular, SSS ; cheveux | forme `gnm` / `p3d` ; calcul médian (3 photos) | texture 1024 à 16384 ou auto (1024) ; couleur des photos `non`/`peau`/`hvd`/`hvd+peau` (non) ; relief (1) ; coque des cheveux (8 mm) ; corrections en cases |
| Atelier, textures au choix | tête faite | albedo choisi | sans retouches, toutes les photos, FreeUV, depuis l’avatar, mélange de calques | par calque : mode, opacité, masque |
| Atelier, corps | photos « Corps » | maillage MHR au repos, textures | à l’échelle ou non | texture 4096 |
| Sharp2 une photo | 1 photo | PLY 3DGS | SHARP natif, Depth Pro 2 → Direct GS, SHARP + DP2 (*Enhanced*), Sapiens XYZ | menu *Prepare* : 4 MP (0 = natif) |
| Orbite H3, ±15–90° ou 360° | photo, splat ou maillage, photo finale facultative | images, MP4, scène COLMAP avec provenance | guide splat (45° au plus) ou maillage ; CrossView ; turbo ; latent ; Kandinsky | angle (30), largeur (576), images (auto), graine (1), force (1), part guidée (1), prompt, RefMod |
| ArtiFixer | scène COLMAP | vues corrigées | 1.3B / 14B | modèle (1.3b), une ancre toutes les 6 vues (0 = toutes) |
| Multi-vues Nerfstudio | vidéo, photos ou 360 | COLMAP, PLY | équirectangulaire `--360` | `--images` (300), `--iterations` (30000) |
| VGGT-Ω + RoMa-Ω + pycolmap | plusieurs vues | PLY, export COLMAP | — | voir `multiview_pipeline.py` |

Presets de la fenêtre Orbite : *Default*, *Preview (turbo)*, *High definition (latent + Kandinsky)* ; ArtiFixer : *Default (1.3B)*, *14B*, *Every view as anchor*. Le turbo avec ControlNet Union 2.0 n’a pas été essayé.

## 6. Gérer les moteurs

Le bouton « Moteurs » liste chaque moteur externe : état, version, dépendances, installation, mise à jour. « Désinstaller » déplace son dossier dans `_moteurs_retires` ; « Restaurer » le remet, « Effacer du disque » le supprime pour de bon. Un dossier partagé avec l’atelier ou un autre moteur n’est jamais déplacé (`gestion.py`).

## 7. Agrandissement par ComfyUI

`TETE_COMFY`, `TETE_COMFY_PYTHON`, `TETE_COMFY_PAQUETS` et `TETE_COMFY_MODELES` désignent une installation existante, lue sans être modifiée (`comfy_local.py`). Sur un même visage agrandi deux fois : Kandinsky garde le mieux le regard et les couleurs, SeedVR2 est le plus net mais invente des reflets dans les yeux, DLSS 5 ternit les couleurs.
