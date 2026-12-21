# 9G / 9H — TOPOS, MetaHuman et atlas observés (opt-in)

Décision et première brique CPU, 14 décembre 2026. Aucune inférence, dépendance, ressource ou qualification activée. Continuer 9E/9F indépendamment. Voir [atlas roadmap](../generation/sharp2/FIDELITY-ATLAS-ROADMAP.md) et [research review](research/SHARP2_REVIEW_2026-12-14.md).

## Sources auditées et distinctions

- [TOPOS](https://github.com/ymxbj/TOPOS/tree/581ad9e218cc7559072960ea44464014c808cef3), [article](https://arxiv.org/abs/2605.14594). README : 24049 sommets / 24002 faces du template, exemple 32k points, Python 3.12 / Torch 2.11 / CUDA 12.8; SDPA alternatif à flash-attn. `train_vae.py` accepte points+normales, écrit seulement les positions des sommets dans une copie textuelle du template. **Les vn copiées ne sont pas les normales prédites ni celles de la surface déformée** : recalculer les normales et les tangentes. `tools/sphere_normalize.py` centre AABB puis rayon max; sa CLI modifie l'entrée en place. Notre adaptateur garde la rotation explicite, le centre et l'échelle pour retour au repère natif. Aucun prétraitement d'orientation automatique. Une tête monoculaire partielle n'est pas le scan complet d'entraînement. VAE initialisation, pas vérité ni remplacement des XYZ SAPIENS. DiT est un comparateur génératif indépendant. Texture script Qwen Image Edit + LoRA, traitement ~1K et sortie planche concaténée avec l'entrée : extraire précisément l'atlas (ne pas appliquer la planche entière). Pas de contrôle de fidélité par texel ni d'offload explicite. Modèles et checkpoints annoncés accessibles, non téléchargés/testés. MIT déclaré par auteurs; vérifier droits tiers (notamment assets Epic, Qwen et LoRA) avant redistribution. Aucun asset TOPOS/Epic dans notre dépôt.
- [NERVFace](https://arxiv.org/abs/2611.38891) : correspondances surfaciques et texture guidée par géométrie, atlas 1K, résultats auteurs favorables vs TOPOS-DiT; au 15 décembre 2026 le dépôt public ne contient qu'un README « TO BE RELEASED » (ni code ni poids). Ne pas extrapoler à TOPOS-VAE sur nos points.
- RealDenseFace et Pixel3DMM : contraintes denses faciales FLAME, transfert explicite requis. Faceform Wrap : comparateur externe contrôlé, pas dépendance obligatoire. MARCUS-Avatar ([repo](https://github.com/Luh1124/MARCUS-Avatar)) : matériaux estimés et atlas HiFi3D++, pas MetaHuman natif. Conserver Ngeom/Ndetail séparées, pas de displacement inféré appliqué automatiquement.
- MetaHuman 5.9 / [pack Conform Topology](https://www.fab.com/listings/98f7b49d-f5dc-45c4-b590-52dbb4f951c0) : référence locale licenciée par l'utilisateur. TOPOS et pack Epic pas encore comparés octet à octet. UV semblables ou même nombre de sommets ne prouvent pas le rig, LOD, yeux/dents, neutralité ou compatibilité DNA.

## Exécutable CPU

Depuis generation/sharp2, avec le Python existant (NumPy). Exporter séparément les deux OBJ de référence, en conservant les control points et les UV par coin. Aucun weld/triangulation implicite. Les OBJ à triangles ou quads sont supportés; en cas de connectivités différentes ou d'UV manquants, bloquer et préparer une correspondance explicite. Les objets composites/LOD différents demandent séparation et adaptation. Un résultat index_hypothesis_match n'est qu'une comparaison d'indices; même une permutation déclarée n'est pas une validation anatomique. Une différence UV ou winding est à examiner, jamais corrigée automatiquement. Les quads ne sont pas triangulés par l'audit; pour la liaison 9E il faudra une triangulation commune documentée et validée via canonical_topology.match.

```powershell
# Chemins locaux licenciés; $out = nouveau fichier en dehors du dépôt
& $py .\topos_adapter.py audit --reference $officialObj --candidate $toposObj --output $out
# Si les indices diffèrent : --vertex-map $mappingNpy (bijection déjà vérifiée)
# Préparer une tête préalablement sélectionnée avec normales signées unitaires :
& $py .\topos_adapter.py prepare --input $headNpz --rotation $explicitRotationJson --output $preparedNpz
```

Le NPZ préparé contient points,normals float32 et paramètres de normalisation. TOPOS lit seulement points/normals. Garder ce fichier comme provenance. Aucun choix automatique des axes, sélection anatomique ou sous-échantillonnage; commencer par 32k points réellement observés, puis comparer échantillonnage et masque. Ne pas normaliser le corps entier ni utiliser le centre d'un crop différent pour dénormaliser une prédiction. Le résultat restore() est un candidat; géométrie et transformations restent à qualifier.

## Plan d'essais et raccordement

1. Vérifier template TOPOS et template Epic LOD0 tête séparée (faces/coins/UV/winding/repères/sous-meshs). Utiliser un mapping officiel ou établi explicitement; jamais nearest UV sur une couture. Audit synthétique ici, vraie comparaison locale à faire. Recalculer normales après export TOPOS. Vérifier maillage neutre, bouche, yeux, oreilles et cou.
2. Worker TOPOS-VAE indépendant, démarrer par exemple officiel puis tête SAPIENS scellée (crop tête, exclure cheveux flottants et fond, normales orientées). Pas d'installation automatique, préserver legacy. Mesurer temps, pic mémoire, provenance, distances point->surface sur observations valides, profils, landmarks et silhouette; évaluer oreilles, lèvres, yeux séparément. Écart sur zones non observées = inconnu. Comparer à RDF/Pixel3DMM + wrapping contraint. TOPOS-DiT facultatif.
3. Projeter les RGB natifs avec observed_uv_bake.bake et multiview_uv.accumulate sur les faces autorisées, après pose/caméra et correspondances validées. Tous les triangles occultants restent dans l'enveloppe; masks de coverage et confidence par capture. RGB observé != albédo. Rendu source et holdout distincts. Atlas partiel d'abord, UV1 Epic inchangé; UV2 optionnel haute résolution/UDIM, réversible. L'actuel bake borné à 4MP par appel, 8K exige tuilage/qualification, pas prétendre avoir déjà 8K.
4. Fournisseurs optionnels de complétion NERVFace/TOPOS/MARCUS et générique. Aucun overwrite des texels observés; score et provenance séparés, bande de raccord locale. Regional SR uniquement dérivé, désactivable, pas observation indépendante. Albedo/normal/roughness/displacement estimés séparément. Ne pas utiliser une map générique pour modifier la morphologie.
5. Conserver chaque Gaussian natif; support triangle, barycentriques, UV, chart, offset local 3D (W normal + tangentes), covariance, couche, identifiant. Réutiliser canonical_uv_reference, canonical_transport, multiface_support et contrats de binding. Pas de nouvelle attache sans T5 et correspondance validée. Rig MetaHuman/OpenRigLogic facultatif, MHR/FLAME restent disponibles. Pas de double déformation.
6. Options par composant : off/manual/auto, presets modifiables, backend TOPOS-VAE/Wrap/RDF/Pixel3DMM, texture native/générique/générative, SR global et régional, géométrie verrouillée par défaut. Ce sont des spécifications, pas encore une interface ou orchestration implémentée.

## Qualification

### Préparer le maillage pour MetaHuman Creator

Le [script de transfert](../generation/sharp2/metahuman_template_handoff.py) produit un OBJ à importer dans le workflow **From Template**. Il prend un template Epic local et une tête déjà ajustée dans le même repère, avec la même échelle, le même LOD et des UV par coin compatibles. Un mapping candidat → template peut être fourni si l’ordre des sommets a changé. Il faut établir ce mapping avant le transfert.

```powershell
python metahuman_template_handoff.py --template $officialObj --fit $fittedObj --out $handoff
```

Le résultat `fit-on-template.obj` conserve l’ordre et les UV du template. Le rapport enregistre les empreintes des fichiers et les déplacements en unités d’entrée. Importer localement comme maillage statique, avec recalcul des normales, puis suivre **From Template** dans MetaHuman Creator. Le premier contrôle UE compare le neutre de face et de profil, les orbites, les lèvres et le raccord du cou avant création du rig. Le script suppose la correspondance et le fit déjà réalisés. Le test CPU utilise une petite géométrie synthétique et la qualification du rig reste à faire sur un template Epic local. [Workflow Epic](https://dev.epicgames.com/documentation/metahuman/metahuman-creator-from-template-tool-in-unreal-engine)

Après export des rendus, comparer la photo, la tête corrigée et MetaHuman avec les mêmes repères et les mêmes vues. Le diagnostic isole la variation lors du transfert et écarte les mesures sur des paires dont la pose ou la caméra diffère. L’ouverture reprise de la photo principale par le correctif 9F doit avoir son propre identifiant de pose quand elle diffère du neutre du rig. [Comparaison de ressemblance](../tools/head_eyes/README.md#comparer-la-ressemblance-après-transfert-metahuman)

### Enregistrer la tête et le corps ensemble

Utiliser deux OBJ de référence Epic issus du même jeu de gabarits tête et corps. Ajuster le gabarit tête sur la tête GNM corrigée au neutre. Pour le corps, utiliser le maillage SAM 3D Body/MHR comme cible de proportions et de points anatomiques visibles, en tenant compte de la pose de la capture. L’ajustement doit produire un corps sur le gabarit Epic dans le repère et les unités de la tête. Vérifier la pose du corps et les deux bords du raccord au cou. L’exporteur prend ces ajustements en entrée.

```powershell
python metahuman_template_handoff.py --template $epicHead --fit $fittedHead --body-template $epicBody --body-fit $fittedBody --out $handoff
```

Le dossier contient `head/fit-on-template.obj`, `body/fit-on-template.obj`, deux rapports d’audit et un rapport d’ensemble. Chaque OBJ reprend l’ordre, les faces, le winding et les UV par coin de son propre gabarit. En cas d’ordre différent, fournir la bijection vérifiée avec `--vertex-map` pour la tête ou `--body-vertex-map` pour le corps. Le dossier final est publié localement après les deux audits. Les maillages GNM et SAM 3D Body bruts ont leurs propres topologies et doivent passer par l’ajustement aux gabarits avant cet export.

Dans **MetaHuman Creator → From Template → Mesh Fit**, utiliser les deux OBJ comme sources tête et corps. Le rapport d’export confirme la correspondance topologique aux références fournies. Le raccord du cou, la ressemblance, la pose, le rig et le DNA nécessitent des contrôles dans Unreal. [Mesh Fit tête et corps](https://dev.epicgames.com/documentation/metahuman/metahuman-creator-from-template-tool-in-unreal-engine)

`python -m pytest -q test_topos_adapter.py test_canonical_topology.py test_canonical_uv_reference.py`. Tests synthétiques : rotation et retour, normalisation, quads/cycles, UV de coutures, ordre et winding, mapping bijectif, triangles existants, indices OBJ relatifs et erreurs. Pas de test des véritables modèles/OBJ, pas d'inférence, aucun asset tiers ajouté. F_ready=false.

## Revue de convergence — inspection du template réel et priorités de qualification (14 décembre 2026)

PR #19 fusionnée à `646771a5365f6b0fb7a3b3fa865cc4757da4c8e7`, CI ciblée 107 réussis / 0 échec. Aucun GPU ni modèle externe exécuté. Les analyses suivantes sont des inspections statiques, pas des essais de reconstruction.

### Faits mesurés sur le vrai OBJ TOPOS

Source : [data/template.obj](https://github.com/ymxbj/TOPOS/blob/581ad9e218cc7559072960ea44464014c808cef3/data/template.obj), Git blob `7eabdffdd5af4f339a306618e9a18b5c07fb781e`, 2 388 255 octets, tête LOD0. Inspection du fichier entier, aucune copie dans AnatomyProject :

- 24 049 positions, 24 408 enregistrements UV et 24 002 quadrilatères, tous avec UV par coin. Aucun enregistrement vn. 357 sommets référencés avec plusieurs positions UV (coutures). 24 408 positions UV distinctes; aucune position UV exacte partagée par des control points différents dans ce fichier. Zéro indice invalide, sommet inutilisé, ensemble de sommets de face dupliqué, quad d'aire UV signée nulle au seuil 1e-12, arête incidente à plus de deux faces; 92 arêtes frontière. Ces tests ne certifient ni absence de chevauchement UV ou d'auto-intersection, ni identité anatomique.
- Bornes XYZ du fichier livré : x [-17.124496,17.124170], y [153.520935,188.856781], z [-11.984315,10.597280]. UV dans [0.002848,0.997152] x [0.007813,0.992188]. L'OBJ de référence n'est donc pas dans la sphère unitaire annoncée par le README général. Ne pas en déduire une unité physique; les assets de graphe `template_vertices.npz` et les sorties du réseau doivent être contrôlés séparément. `train_vae._save_pred` écrit les positions prédites directement à la place des v du template, sans dénormalisation. Aucun vn dans cet OBJ précis; recalculer les normales et tangentes dans tous les cas, ne pas confondre prédiction des normales et export OBJ.
- L'unicité exacte des UV par control point rend la correspondance par UV prometteuse, mais ne valide pas le pack Epic, les tolérances, les splits à coutures ou LOD. Le [workflow officiel From Template](https://dev.epicgames.com/documentation/metahuman/metahuman-creator-from-template-tool-in-unreal-engine) accepte la topologie standard ou le layout UV standard; son mode Match Vertices by UVs gère les réordonnancements et les exports triangulés/splits. Notre audit strict par cycles est un premier cas, pas un refus définitif des autres représentations. Tester cette voie officielle localement, conserver une permutation/bijection explicite et vérifier sémantiquement les coutures. Pas de déduction automatique de correspondances entre FLAME, MHR et MetaHuman par UV identiques.

### Trois objectifs et quatre gates indépendants

Le support anatomique, le GS natif et la texture sont trois objets versionnés. TOPOS-VAE/DiT, RDF+Pixel3DMM+FLAME, Wrap, MHR et conform Epic sont des candidats sélectionnables; TOPOS n'est ni requis pour un atlas UV0/UV2 ni la nouvelle vérité. Le mesh anime et adresse la surface; les GS observés conservent leurs XYZ, covariances, offsets et couleur. Hair, eyes/teeth, vêtement et accessoires ont des couches dédiées. Ne pas coller les GS de cheveux/volume à la peau.

Gates :
1. **G-UV** : famille, template, LOD, control points et corners/UV, charts, orientation, couture, correspondances bijectives ou barycentriques explicites; tester checkerboard et export/import. Comparer les vrais templates locaux. Un mapping UV réussi n'est pas preuve de fit morphologique.
2. **G-Morph** : alignement rigide/similitude par landmarks fiables + validation sur points/regions distincts, mêmes axes et repère, reprojection et silhouettes. Comparer SAPIENS natif vs VAE vs fit contraint. Évaluer yeux/lèvres/nez/oreilles/mâchoire séparément, profils et profondeur, pas seulement Chamfer global. L'observation monoculaire ne qualifie ni l'arrière ni l'échelle absolue. La normalisation AABB de tête partielle est sensible au crop, au cou et à la visibilité; sauvegarder transform par capture et tester perturbations, ne pas renormaliser indépendamment chaque sous-crop puis fusionner. Revenir au repère source, aligner et vérifier; pas de fit non rigide qui force les XYZ natifs à suivre TOPOS. Expression neutre séparée de la pose photographique, ne pas baked-rig une expression comme identité.
3. **G-Atlas** : commencer par une UV1 partielle observée via `observed_uv_bake.bake`, aucune génération. En parallèle tester le transfert dense RDF/Pixel3DMM (FLAME -> mesh commun -> MetaHuman avec mapping surface/triangle/corner, pas correspondance UV 2D naïve). Pour les zones sans correspondance qualifiée, garder UV0 et unknown. Projeter la photo HD d'origine avec K, mask, profondeur, occlusion (y compris les faces rejetées), incidence et résolution. La source RGB n'est pas un albédo. Texture native, générée, upscalée, générique et conflit séparés; ne pas mélanger deux identités. Utiliser `multiview_uv.accumulate` comme baseline sans moyenne, évolution 9I par observations réversibles et pondération résolution/fréquence. PBR inféré optionnel, normals tangentes transférées via TBN et orientation des charts, pas simple copie RGB de normal map. Gutter/mips par chart, jamais à travers bouche/peau/cheveux. 2K première référence, 4K/8K/UDIM après tuilage et mesure de résolution effective. Le bake a un plafond 4 194 304 texels par appel : un atlas 8192² exige un véritable découpage intra-tile au moins 16 blocs de 2048²; changer UDIM ne fait pas ce découpage. 8K RGBA16F non compressée = 512 MiB par map hors mips; privilégier sparse CPU + streaming et budgets GPU.
4. **G-Rig** : passage MetaHuman Creator From Template Mesh Fit puis création du rig de tête, audit de DNA/OpenRigLogic, LOD, yeux/dents, neutralité, couture cou et morph targets. Garder MHR indépendant (corps). Vérifier même anatomie et repère dans plusieurs poses/expression; transport covariance J C J^T, normales J^-T, offset local 3D. Réutiliser canonical_transport/multiface_support. Pas de double déformation ni activation automatique. T5 réel reste obligatoire avant publication.

### Priorité pratique après 9F

Ne pas multiplier les modèles avant un résultat local. 9E clôture et 9F diagnostics natifs d'abord. 9G en parallèle uniquement préparatoire : (i) audit des deux vrais templates LOD0; (ii) exemple TOPOS-VAE officiel, worker externe SDPA si nécessaire, puis une tête SAPIENS déjà calculée et orientée, 32k points en référence; (iii) variantes échantillonnage et partialité, VAE vs transfert contrôlé vs RDF/Pixel3DMM; (iv) première carte RGB partielle 1K/2K + coverage/provenance sur un mapping validé. Le `facial_registration.register` actuel est un oracle O(P*F) plafonné à 20M paires; avec environ 48k triangles après triangulation documentée, quelques centaines de rayons par appel seulement. Besoin d'une accélération BVH/raster vérifiée contre oracle pour HD; ne pas lever arbitrairement le budget. Le viewer n'a pas besoin de consommer un atlas MetaHuman pour afficher les PLY natifs. Conserver les deux branches.

Sélection locale et SR : SAPIENS segmentation comme fournisseur candidat, SAM3D Body réutilisé s'il est déjà disponible, SAM3 et correspondances faciales optionnels. Crop natif HD d'abord, upscale comparé à Lanczos, non preuve indépendante de détail, SR provenance distincte, géométrie verrouillée. Paramètres héritables global/région/local et états off/on/auto; auto propose et ne contourne jamais les gates. Toute branche manquante/désactivée doit retomber sur natif, sans chargement caché. Évaluation de texture via reprojection des pixels protégés et holdout; aucune priorité à la génération invisible tant que l'atlas observé n'est pas contrôlé.

NERVFace reste candidat pour complétion guidée par correspondance, [MARCUS](https://luh1124.github.io/MARCUS-Avatar-Projectpage/) pour matériaux estimés 4K et TOPOS-Texture pour alternative générative. Rien ne prouve qu'ils améliorent le rendu photo de notre sujet; le module de texture TOPOS demande une stratégie mémoire adaptée. Aucun nouveau poids ni dépendance/pin ajouté ici.

## Mise à jour du 15 décembre 2026 : compléteurs de texture UV plus récents que FreeUV
Lecture directe des dépôts et pages de projet ; rien n'a été exécuté ici et aucune qualité n'est prouvée sur nos photos.
- [AutoHuman](https://arxiv.org/abs/2612.21482) (rapport technique, publié le 14 décembre 2026, [dépôt](https://github.com/yxuhan/AutoHuman), GPL-3.0) : vidéo de smartphone vers MetaHuman personnalisé, géométrie et cartes de matériaux dans l'UV MetaHuman natif. Il demande UE 5.8 sous Windows et un serveur Ubuntu ou WSL2 avec au moins 24 Go de VRAM ; seul le profil standard local respecte la règle « local uniquement » ; le profil basse VRAM appelle une API Qwen externe et est exclu. Entrée vidéo : l'usage sur photos fixes n'est pas vérifié. Candidat le plus direct pour la sortie `metahuman`, non vérifié.
- [MARCUS-Avatar](https://github.com/Luh1124/MARCUS-Avatar) (ECCV 2026) : code et poids publiés, portrait unique vers UV et matériaux PBR ; atlas HiFi3D++, non MetaHuman natif.
- [FreeUV](https://github.com/YangXingchao/FreeUV) (CVPR 2025) : code et checkpoints publics, complète une texture UV partielle en topologie FLAME ; dépendances (SD1.5, CLIP ViT-L/14, Nvdiffrast, modèles FLAME à télécharger après inscription) hors du runtime figé. Une note antérieure disant « pas de code » était fausse.
- NERVFace : dépôt vide (README seul) ; TOPOS : voir ci-dessus.
Tous restent `derived` : le contenu généré pour les zones non vues n'est jamais une observation. Statuts dans `generation/sharp2/method-status.json`.
- KeenTools (lu le 15 décembre 2026, rien exécuté) : **FaceBuilder** (Blender, Nuke, Houdini ; abonnement par application) ajuste un modèle de tête sur des photos puis projette les photos ; l'option d'UV « mh » exporte une texture alignée sur l'UV MetaHuman (taille 1024 dans un guide plus ancien, version 2026 non vérifiée). Sa texture vient de pixels observés, ce qui en fait un intermédiaire intéressant pour la sortie `metahuman`. **KeenFace** (keenface.ai) est un service en ligne (Studio et API REST) : maillage MetaHuman avec cou et épaules, cartes 4K base color/normal/roughness/specular, export MetaHuman ZIP, blendshapes ARKit, mode Scan depuis des photos. Les photos partent chez un tiers : écarté par la règle « local uniquement, aucune API externe » (décision du 15 décembre 2026).

### 15 décembre 2026 : premier audit G-UV sur un template réel (MHR v1.2.2, LOD0)

Téléchargé hors dépôt (code à la révision `eaa6b64`, assets `common` et `lod0`, tailles et SHA-256 vérifiés contre `mhr-assets-v1.json`), rien installé ni exécuté, runtime legacy intact. `uv1_contract` (CPU) sur `lod0.npz` :

- 73 639 sommets, 147 274 triangles, UV par coin (`texcoords` 75 666 × 2 et `texcoord_faces`), UV dans [0,0029 ; 0,9968], une seule tuile.
- 2 014 sommets de couture ; 19 944 triangles (13,5 %) d'orientation UV minoritaire (îlots retournés, à comprendre avant tout transfert).
- Audit de chevauchement à 2048² : 0 texel couvert par deux faces ; 3 871 292 texels couverts.
- Aller-retour face↔UV avec damier (1 point intérieur par face) : 140 009 résolus sur 147 274, tous sur la bonne face, erreur barycentrique maximale 6e-13 ; 7 265 `unresolved` (triangles plus petits que la trame de 2048², jamais devinés).
- Digests : topologie `06146c6a…`, UV `6de82231…`.

**Ce que cela prouve** : cohérence combinatoire et UV du template. **Ne prouve pas** : ajustement morphologique, visibilité, qualité de texture ; aucune photo n'est alignée sur ce template, `validated` et les quatre drapeaux restent faux. Le jeu `lod0.npz` fait 2,76 Go décompressé.

### 15 décembre 2026 : worker SAM-3D-Body installé (hors dépôt) et audit du template LOD1

Poids `facebook/sam-3d-body-dinov3` (`model.ckpt` 2 109 129 346 octets, `mhr_model.pt` 696 110 248 octets) téléchargés hors dépôt, SHA-256 identiques à ceux publiés par Hugging Face ; code à `b5c765a`. Worker isolé : Python 3.11.17, torch 2.7.1+cu128, torchvision 0.22.1+cu128, sans Detectron2, MoGe ni SAM3 ; le runtime legacy est inchangé. Le worker importe `sam_3d_body` et charge le MHR TorchScript en CPU ; **aucune inférence du modèle n'a été lancée**.

Faits mesurés :

- `process_one_image` accepte des boîtes (`bboxes`) et des intrinsèques (`cam_int`) : notre caméra peut remplacer la focale estimée, qui reste une hypothèse.
- Avec `MOMENTUM_ENABLED` défini, le MHR est chargé en TorchScript (sans pymomentum). Ce MHR est en **LOD1** : 18 439 sommets, 36 874 faces, 19 455 coordonnées UV, et non le LOD0 (73 639 sommets) audité plus haut.
- Audit G-UV du LOD1 (2048²) : 0 texel couvert par deux faces ; 1 003 sommets de couture ; 4 986 faces d'orientation UV minoritaire ; aller-retour face↔UV : 73 138 résolus sur 73 748 points, tous sur la bonne face, erreur barycentrique maximale 4e-13. Digests : topologie `28ce2252…`, UV `8d5ce56e…`.
- `uv1_contract.compatible` refuse de confondre LOD0 et LOD1 (identifiant, LOD, topologie et UV différents). Un passage LOD1 vers LOD0 passera par `tools/mhr_LOD_conversion/lod1_to_lod0_mapping.npz` de MHR, à qualifier.

Ne prouve pas : la justesse d'une estimation sur photo, la visibilité ni la texture. Les quatre drapeaux restent faux.

### 15 décembre 2026 : premier essai GPU de SAM-3D-Body (photo assise, une seule personne)

Worker `generation/sharp2/workers/sam3d_worker.py` (environnement isolé, hors ligne, sans Detectron2/MoGe/SAM3, boîte englobante fournie à la main et vérifiée à l'œil). Image lue orientée EXIF (4160 × 6240). Deux runs dans un seul chargement du modèle, sur une photo locale (objectif 35 mm, équivalent 53 mm d'après l'EXIF, orientation 8).

| Hypothèse de caméra | focale (px) | profondeur du maillage | bbox du maillage projeté |
|---|---|---|---|
| EXIF 53 mm équivalent (53/36 × 6240) | 9 187 | 2,08 à 2,78 m | 620,1775 → 4023,6118 |
| défaut du modèle (diagonale de l'image) | 7 500 | 1,64 à 2,35 m | 625,1782 → 4039,6124 |

Faits : un corps trouvé par run ; 18 439 sommets (LOD1) ; 100 % des sommets projetés dans l'image ; projection superposée à la photo : tête, torse, bras, jambes et pose assise suivent la photo (contrôle visuel). **La focale et la profondeur se compensent** : les deux hypothèses donnent des silhouettes presque identiques (écart de bbox inférieur à 20 px) pour des profondeurs différentes de 0,4 m ; une seule photo ne détermine donc pas la focale.

Constats et limites :

- Le maillage est celui d'un corps sans vêtement ; la chemise ample dépasse ou est en retrait par endroits, ce n'est pas une erreur de pose.
- Le chargement signale des clés absentes du checkpoint (`mask_token`, correctifs et expressions MHR, `hand_pose_comps_ori`) : comportement amont avec `strict=False`, à vérifier avant d'interpréter les mains et le visage.
- Aucune métrique indépendante (silhouette, repères) n'est calculée : seul le contrôle visuel a été fait. `metric_validated` et les trois autres drapeaux restent faux.
- `torch.hub` télécharge la branche flottante `main` de DINOv3 dans `C:` : le worker doit être lancé avec `TORCH_HOME` sur Q: et un cache pré-rempli à un SHA figé (`6876159a11b4df116f30f667f8c9888617df0751`). Une exécution non protégée avait créé un cache sur `C:` ; il a été supprimé.
- Dépendance ajoutée au worker : `termcolor` 3.4.0 (requise par le `hubconf` de DINOv3).

### 15 décembre 2026 : première UV1 partielle observée sur le template MHR LOD1 (CPU)

`observed_uv_bake.bake_mesh_only` : cuisson sans carte de profondeur indépendante. L'enveloppe du maillage (grille au sixième de la photo) remplace la profondeur ; seule l'occultation par le maillage lui-même est testée, preuve plus faible que `bake` avec une profondeur mesurée. L'orientation des faces est `auto` (volume signé) **seulement pour un maillage fermé et cohérent** ; un maillage ouvert exige un choix explicite (`outward`/`inward`), car son volume dépend de l'origine. Le MHR LOD1 est fermé (55 311 arêtes, aucune de bord, 100 % d'arêtes orientées appariées) et à normales sortantes (65 L pour l'estimation, 84 L au repos).

Cuisson de la photo assise (tuile 1001, atlas 2048², maillage estimé par SAM-3D-Body, photo orientée EXIF) :

| Caméra | texels observés | inconnus | ambigus | rejetés face arrière/rasante | rejetés profondeur/occultation |
|---|---|---|---|---|---|
| EXIF (9 187 px) | 1 070 765 (27,7 % des 3 871 269 texels couverts) | 2 800 504 | 0 | 2 355 573 | 443 026 |
| défaut (7 500 px) | 1 052 029 | 2 819 240 | 0 | 2 359 713 | 457 003 |

Sensibilité à la caméra : 1 031 432 texels communs ; 39 333 seulement avec l'EXIF, 20 597 seulement avec le défaut ; écart moyen de couleur sur les texels communs 8,0 (99e centile 47 ; 87 041 texels, soit 8,4 %, avec un canal écarté de plus de 20, surtout aux bords et aux coutures). Visuellement, le visage, le cou, le torse, les bras et les jambes de la photo se retrouvent aux bons endroits du template.

Limites : (1) pas de profondeur indépendante ni de masque de la personne : un maillage qui déborde peut cuire du fond près de sa silhouette ; (2) seule la vue de la photo est observée (27,7 % de la surface) : le reste est `unknown`, sans remplissage ; (3) le visage apparaît verticalement inversé dans l'atlas, donc l'axe V du template MHR est probablement descendant alors que la cuisson suppose un V montant ; l'image n'a pas été retournée en silence et la convention reste à qualifier avant l'export ; (4) corps sans vêtement contre chemise ample : la texture observée est celle des vêtements projetée sur le corps ; (5) l'estimation SAM-3D-Body n'a qu'un contrôle visuel. `metric_validated`, `independent_view_validated`, `geometry_published` et `F_ready` restent faux.

### 15 décembre 2026 : axe V du template MHR qualifié (origine en haut)

Le code et les docs de MHR v1.2.2 ne déclarent aucune convention V (les tableaux `texcoords` et `texcoord_faces` sont transmis tels quels). Mesure sur la pose de repos (axe vertical vérifié contre un maillage estimé dans le repère caméra, corrélation −0,949) :

| Template | V moyen des 3 % de sommets les plus hauts (tête) | V moyen des 3 % les plus bas (pieds) | corrélation hauteur / V |
|---|---|---|---|
| LOD0 (73 639 sommets) | 0,070 | 0,967 | −0,719 |
| LOD1 (18 439 sommets) | 0,070 | 0,967 | −0,721 |

Le V **décroît** quand on monte : origine **en haut** (rangée = V × hauteur), comme une image. Vérification objective sur la photo assise : dans les 1 750 faces de la tête, la corrélation entre la rangée de l'atlas et la hauteur dans la photo vaut −0,977 avec une origine supposée en bas (visage à l'envers) et +0,977 avec l'origine en haut ; les 1 070 765 texels observés sont identiques dans les deux cas. Contrôle visuel : yeux, nez et bouche dans le bon ordre.

Mise en œuvre : `uv1_contract.make_template(..., v_origin=)` déclare l'origine ; `lookup_v_origin` la lit dans `uv1-template-conventions.json` (clé : famille, LOD, digests de topologie et d'UV ; absent = non qualifié, jamais deviné) ; `to_bake_uv` retourne le V dans sa tuile avant `observed_uv_bake`, qui attend un V montant. Une origine non déclarée est refusée.

Limites : mesure sur un seul rig de repos et une seule estimation ; la symétrie gauche/droite n'est pas contrôlée ; la qualification vaut pour ces deux templates identifiés par digest, pas pour d'autres. Les quatre drapeaux restent faux.

### 15 décembre 2026 : symétrie gauche/droite de l'atlas (MHR LOD1)

Côté des sommets d'après les poids de skinning (joints `l_*` / `r_*`, 5 307 sommets dominants de chaque côté). Le MHR est le rig d'un sujet vu de face : **+x au repos = gauche du sujet**.

| Contrôle | Résultat |
|---|---|
| Symétrie du maillage de repos (x → −x) | distance médiane 0,000, p99 0,007, max 0,051 (hauteur 172,7) ; les 5 307 sommets gauches ont un partenaire |
| UV des paires miroir | même V (écart médian 0,0000) ; le sommet gauche a le plus grand U dans 84,2 % des paires |
| Maillage estimé de la photo assise (sujet de face) | sommets gauches à x image moyen 2 580 px, droits à 2 415 px : estimation non inversée |
| Atlas observé | texels gauches à la colonne moyenne 1 599/2 048, droits à 1 113 : le côté gauche du sujet est dans la moitié droite de l'atlas |

Lecture : l'atlas n'est pas inversé ; les deux moitiés sont des îlots miroir (même V, U opposé), et la cuisson n'a pas pu les échanger puisqu'elle passe par les coordonnées barycentriques de chaque triangle. Consigné dans `uv1-template-conventions.json`.

Limites : écart image de seulement 165 px (pose assise, bras et jambes mêlés) : le signe est cohérent mais l'écart n'est pas une mesure fine ; le LOD0 n'a pas été mesuré séparément ; la distinction gauche/droite du sujet s'appuie sur le nom des joints du rig et sur un visage vu de face, pas sur une vérité terrain indépendante. Les quatre drapeaux restent faux.

### 15 décembre 2026 : essai GPU sur sept autres photos (SAM-3D-Body, puis cuisson UV1 LOD1 sur CPU)

Sept photos de quatre personnes, choisies pour varier le cadrage (A à G ci-dessous ; aucun nom ni chemin publié). Inférence sur la RTX 4090, une personne par photo, boîte tracée à la main (le détecteur n'est pas installé), photo orientée EXIF, un maillage par caméra. Caméra « EXIF » quand la focale équivalente 35 mm est lue (sinon valeur par défaut de SAM-3D-Body uniquement). Cuisson `bake_mesh_only`, V d'origine haut via `uv1-template-conventions.json`.

| Photo | Cadrage | Caméra | texels observés (sur 3 871 269 couverts) | faces observées | sommets dans l'image | V : corr. rangée atlas / hauteur photo (tête) | gauche/droite (jambes) |
|---|---|---|---|---|---|---|---|
| A | trois quarts, bras croisés, jambes coupées | défaut 5 760 px | 23,3 % | 31,9 % | 79,4 % | +0,983 | gauche à droite de l'image |
| B | assise, corps entier | défaut 5 760 px | 32,1 % | 43,3 % | 100 % | +0,966 | idem |
| C | debout, jusqu'à mi-cuisse | EXIF 9 187 px | 31,3 % | 39,6 % | 79,9 % | +0,985 | idem |
| D | debout, corps entier, cadrage étroit, autre personne au bord | défaut 3 878 px | 28,9 % | 40,3 % | 100 % | +0,935 | idem |
| E | debout, corps entier, lunettes de soleil, contre-jour | EXIF 1 793 px | 24,9 % | 37,5 % | 100 % | +0,981 | idem |
| F | jusqu'à mi-cuisse | EXIF 4 407 px | 27,9 % | 33,2 % | 80,6 % | +0,969 | idem |
| G | tête et buste seulement, très proche | EXIF 980 px | 9,3 % | 20,5 % | 63,0 % | +0,990 | idem |

Caméra par défaut sur les photos avec EXIF : texels observés à 0,5 à 4,4 points près (C 30,9 % ; E 29,2 % ; F 26,9 % ; G 13,9 %), mais profondeurs différentes (E : 1,13 m avec l'EXIF contre 1,98 m par défaut ; G : 0,39 m contre 0,80 m).

Constats :
- **Axe V** : visage à l'endroit sur les sept photos (corrélation +0,935 à +0,990). La convention « origine en haut » tient.
- **Gauche/droite** : sur les sept photos, les jambes gauches du rig sont à droite dans l'image (sujet de face). La moyenne de tous les sommets gauches échoue sur la photo A, bras croisés (gauche 1 224 px, droite 1 553 px) : le bras gauche passe devant le corps, la moyenne globale n'est donc pas un critère fiable sur un corps asymétrique ; le test sur les jambes l'est.
- **Corps partiel** : les parties hors cadre restent `unknown` (jusqu'à 37 % des sommets hors image, G ; aucun remplissage, aucune erreur). Part observée de 9 % (tête et buste très proches) à 32 % (corps entier assis).

Limites : contrôle visuel de la qualité du maillage seulement (superposition des sommets projetés ; la pose suit bien le corps sur A à F) ; la photo G, très proche et grand-angle, donne un visage étiré et des artefacts rasants ; mains et doigts sont filiformes dans l'atlas (pose de main estimée) ; E est sombre ; sur D, le bord droit contient une autre personne et la boîte la touche (non contrôlé dans l'atlas) ; les boîtes sont manuelles ; pas de masque de personne ni de profondeur indépendante, donc le fond peut être cuit près de la silhouette ; les caméras restent des hypothèses (focale et profondeur se compensent). Les quatre drapeaux restent faux.

### 15 décembre 2026 : analyse du décalage et correction de la grille de visibilité

Question : le maillage estimé est-il décalé par rapport aux photos ? Trois mesures sur les sept photos A à G.

**1. Alignement des yeux** (centre sombre autour du repère d'œil de SAM-3D-Body, en fraction de la distance interoculaire) : écart moyen de −0,07 à +0,08 (A 0,011/−0,069 ; B 0,043/−0,004 ; C 0,035/−0,009 ; D −0,017/0,076 ; F −0,019/−0,003 ; G 0,019/−0,013 ; E non fiable, lunettes de soleil). C'est du même ordre que l'incertitude de la mesure (iris, paupières) : pas de décalage grossier du visage. Les repères 2D du modèle et la projection de ses repères 3D avec notre convention diffèrent d'une constante de 0,5 px en x et en y (écart moyen 0,7 px sur 70 repères) : convention de bord de pixel, négligeable, non corrigée.

**2. Causes des traînées noires et des faces rayées : la grille de visibilité, pas un décalage.** `bake_mesh_only` utilisait une grille de profondeur au sixième de la photo ; sur les petites photos (188 × 505 px pour E) elle rejette à tort des texels visibles (rejets profondeur/occultation 600 523 pour E, 874 349 pour G). Avec la plus fine grille permise par le budget (≤ 1,1 million de pixels), les rejets tombent à 163 314 (E) et 609 466 (G) et le visage devient net sur les planches. Correction : `grid_scale=None` (défaut) choisit cette grille ; deux tests ajoutés.

| Photo | observés avant (grille 1/6) | observés après (grille automatique) |
|---|---|---|
| A | 23,3 % | 24,3 % |
| B | 32,1 % | 34,2 % |
| C | 31,3 % | 31,7 % |
| D | 28,9 % | 34,1 % |
| E | 24,9 % | 36,2 % |
| F | 27,9 % | 31,3 % |
| G | 9,3 % | 16,2 % |

**3. Ce qui décale vraiment : l'hypothèse de caméra.** Avec l'EXIF puis la focale par défaut, les sommets projetés se déplacent de : C 5,0 px médian (tête 2,5 px, 0,008 interoculaire) ; E 8,2 px (tête 16,5 px, 0,145) ; F 4,4 px (tête 5,3 px, 0,030) ; G 41,3 px (tête 35,2 px, 0,204). Les atlas des deux caméras diffèrent d'un écart de couleur moyen de 12,1 (C), 15,2 (E), 8,7 (F) et 32,6 (G, 47 % des texels écartés de plus de 20). Sur un visage proche et grand-angle, le choix de caméra change donc nettement l'atlas ; sur un visage éloigné, peu. Aucune des deux n'est prouvée meilleure.

Défauts restants, non corrigés : le maillage nu est plus large que la personne par endroits, donc le fond (arbres de E) ou les cheveux sont cuits en haut du crâne ; trous au nez et à la bouche (intérieur non observé, attendu) ; pas de masque de personne ; la forme du visage estimée est parfois plus ronde que le sujet (forme, pas alignement). Pistes : masque de personne local pour écarter le fond et le bord ; choix de la caméra par cohérence interne (contours, repères) ; réglage de la pose sur les repères 2D. Les quatre drapeaux restent faux.

### 15 décembre 2026 : la bouche du maillage est décalée vers le bas

Constat visuel sur l'atlas : la ligne réelle des lèvres se retrouve au-dessus d'un grand trou noir (cavité buccale), au même endroit et de même taille sur tous les visages.

**Mesure.** Les sommets du bord de la cavité (faces de la cavité détectées dans l'atlas, sommets partagés avec des faces observées) forment une fente fine : largeur 0,68 à 0,75 de la distance interoculaire, hauteur 0,07 à 0,12 (70 sommets en moyenne), soit environ 5 cm sur 0,5 cm au repos comme dans les estimations. Le grand trou de l'atlas vient donc du dépliage UV (une petite fente occupe une grande surface d'atlas pour l'intérieur de la bouche), pas d'une bouche grande ouverte.

**Position.** En projetant cette fente sur des gros plans de la photo (lecture à l'œil, ordre de grandeur) :

| Photo | fente par rapport à la vraie ligne des lèvres |
|---|---|
| A (bras croisés) | environ 0,06 de la distance interoculaire trop bas |
| B | environ 0,08 trop bas |
| C | environ 0,08 trop bas |
| D | environ 0,27 trop bas, sur le menton |
| E (lunettes) | environ 0,37 trop bas |
| F (bouche ouverte) | environ 0,12 trop bas, sur les dents du bas |
| G (tête et buste) | environ 0,19 trop bas |

La fente est toujours en dessous des lèvres, jamais au-dessus. Le repère de nez du modèle est lui aussi un peu sous le bout du nez (même sens, environ 0,1). Les yeux, eux, sont alignés (voir plus haut) : c'est le bas du visage (nez, bouche, menton) qui est trop long ou trop bas, probablement la mâchoire et la forme du visage estimées par le modèle, pas la caméra (la bouche est décalée de la même façon avec l'EXIF et avec la focale par défaut).

Effet sur l'atlas : la texture des lèvres est cuite sur la peau au-dessus de la fente, et la lèvre inférieure réelle tombe sur la cavité, donc rejetée (inconnue). La texture de la zone bouche et menton est décalée vers le haut sur l'atlas, par une distance variable d'une photo à l'autre. SAM-3D-Body ne fournit aucun repère de bouche (70 repères : yeux, nez, oreilles, épaules, mains, pieds), donc je ne peux pas corriger l'alignement sans ajouter un détecteur de repères du visage.

Pistes (aucune réalisée) : (1) détecteur de repères du visage en local (nécessite un téléchargement, à valider) puis ajustement des paramètres d'expression et de mâchoire du MHR sur les lèvres ; (2) en attendant, marquer la zone périphérique de la bouche en `unknown` plutôt qu'`observed`, pour ne pas présenter un décalage comme une observation. Les quatre drapeaux restent faux.
