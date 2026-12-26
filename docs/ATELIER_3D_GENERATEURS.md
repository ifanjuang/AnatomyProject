# Audit des dépendances de Générer

Audit statique du pipeline Atelier (pas une mesure CUDA). Un modèle dit « autonome » n'a pas besoin du pipeline RDF/GNM/Sapiens2 de l'Atelier ; son dépôt peut avoir ses propres sous-modèles. Les données et poids installés ne sont pas inclus dans le dépôt.

## Splats

| Générateur | Préparation réellement lancée par l'Atelier | Étapes du moteur |
|---|---|---|
| SHARP natif | Aucune caméra IA, aucune forme, aucun Sapiens2. Focale saisie, EXIF fiable ou hypothèse explicite 35 mm équiv. | Une inférence SHARP sur la photo principale, PLY natif. |
| SHARP posé (Corriger) | Caméra et forme de tête déjà préparées ; besoin de GNM/RDF si elles n'existent pas. | SHARP, isolation de tête et calage le long des rayons ; détail optionnel. Ne pas confondre avec SHARP natif. |
| FlexAvatar | RDF, MediaPipe, Sapiens2, GNM (repli Pixel3DMM) quand la référence manque. | FlexAvatar utilise ses masques, couleurs et caméras ; détail et agrandissement optionnels. |
| Sapiens2 mono | RDF, MediaPipe, Sapiens2, GNM (repli Pixel3DMM) dans le parcours actuel. | Conversion pointmap en splats, calage et complément optionnels. |
| Sapiens2 multi | Même préparation pour toutes les vues. | Fusion par vues, calage, corrections ; super-résolution DAT-SR avec « Plus de définition ». |
| MATCH | RDF, MediaPipe, Sapiens2, GNM (repli Pixel3DMM). | MATCH ; utilise également ses propres features Sapiens. |
| Hybride | Mesh préexistant, caméra et cartes Sapiens2. | SHARP + Sapiens2 + surfels du mesh selon options + optimisation couleur. |
| FaceLift | Autonome si sans mesh ; avec mesh, masque Sapiens2 **déjà calculé** si disponible. | FaceLift 6 vues, MediaPipe pour pose/redressement. |
| UIKA | Autonome. | Inférence UIKA avec mouvement VHAP fourni. |
| CAP4D | Autonome vis-à-vis du pipeline Atelier. | Pixel3DMM pour le suivi, génération multivue CAP4D, entraînement GaussianAvatars, animation. |
| LAM | Autonome. | Inférence LAM, pilotage et export. |
| InstantGaussianAvatar | Autonome. | Inférence IGA, séquence de pilotage. |
| GAGAvatar | Autonome. | Inférence, suivi éventuel. |
| LHM++ | Autonome. | LHM++, pose SMPL-X selon variante. |
| Disco4D | Autonome. | Préparation, maillage SMPL-X, séparation visual hull, gaussiennes. |
| PERSONA | Autonome. | Préparation capturée/générée, poids de peau, entraînement, rendu, pose neutre. |

Si plusieurs moteurs sont sélectionnés et qu'au moins un exige la référence Atelier, le parcours commun construit cette référence une fois. Le cas autonome seul passe par `splats_seuls.py`. Ajouter des splats à un mesh existant ne repasse pas par `tete.py` ; le batch ne lance que les moteurs sélectionnés. Les modes corrigés doivent conserver la caméra de la tête.

## Mesh

- GNM : RDF/FLAME, MediaPipe, cartes Sapiens2, GNM ; repli Pixel3DMM si GNM échoue. Face Anything si relief > 0. Le mesh et la peau peuvent utiliser intrinsèques, FreeUV, corrections de formes, SAFE-Hair, super-résolution et autres options de finition.
- Pixel3DMM : RDF/FLAME, MediaPipe, Sapiens2, suivi Pixel3DMM ; Face Anything si relief > 0. L'ancien `config.json` demandait aussi une sortie GNM par défaut : le lancement Mesh Pixel3DMM de l'UI ne demande désormais plus cette sortie additionnelle.
- Corps SAM-3D-Body, GNM Body, Anny : uniquement la branche corps choisie, avec raccord à la tête si demandé. Les sorties de forme additionnelles Face Anything, UVFaceFusion, VGGTFace, SPARK, PSHuman, UP2You et ETCH-X sont opt-in.
- Les moteurs de splats ne sont plus automatiquement lancés lorsque Générer → Mesh est sélectionné. Les commandes historiques CLI ne sont pas des prescriptions de qualification.

## Suite

Afficher dans le menu commun les prérequis, modèles secondaires et étapes avant lancement. Rendre l'ordre et la réutilisation explicites, notamment pour le parcours Sapiens2 mono/multi natif versus calé, et pour les corrections GNM/Pixel3DMM. Ne pas couper un prérequis réellement consommé sans essai GPU. Les implémentations des dépôts externes installés sur le poste n'ont pas été exécutées ici.
