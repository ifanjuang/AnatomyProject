# 9G / 9H — TOPOS, MetaHuman et atlas observés (opt-in)

Décision et première brique CPU, 14 décembre 2026. Aucune inférence, dépendance, ressource ou qualification activée. Continuer 9E/9F indépendamment. Voir [atlas roadmap](../generation/sharp2/FIDELITY-ATLAS-ROADMAP.md) et [research review](research/SHARP2_REVIEW_2026-12-14.md).

## Sources auditées et distinctions

- [TOPOS](https://github.com/ymxbj/TOPOS/tree/581ad9e218cc7559072960ea44464014c808cef3), [article](https://arxiv.org/abs/2605.14594). README : 24049 sommets / 24002 faces du template, exemple 32k points, Python 3.12 / Torch 2.11 / CUDA 12.8; SDPA alternatif à flash-attn. `train_vae.py` accepte points+normales, écrit seulement les positions des sommets dans une copie textuelle du template. **Les vn copiées ne sont pas les normales prédites ni celles de la surface déformée** : recalculer les normales et les tangentes. `tools/sphere_normalize.py` centre AABB puis rayon max; sa CLI modifie l'entrée en place. Notre adaptateur garde la rotation explicite, le centre et l'échelle pour retour au repère natif. Aucun prétraitement d'orientation automatique. Une tête monoculaire partielle n'est pas le scan complet d'entraînement. VAE initialisation, pas vérité ni remplacement des XYZ SAPIENS. DiT est un comparateur génératif indépendant. Texture script Qwen Image Edit + LoRA, traitement ~1K et sortie planche concaténée avec l'entrée : extraire précisément l'atlas (ne pas appliquer la planche entière). Pas de contrôle de fidélité par texel ni d'offload explicite. Modèles et checkpoints annoncés accessibles, non téléchargés/testés. MIT déclaré par auteurs; vérifier droits tiers (notamment assets Epic, Qwen et LoRA) avant redistribution. Aucun asset TOPOS/Epic dans notre dépôt.
- [NERVFace](https://arxiv.org/abs/2611.38891) : correspondances surfaciques et texture guidée par géométrie, atlas 1K, résultats auteurs favorables vs TOPOS-DiT; code et poids non confirmés. Ne pas extrapoler à TOPOS-VAE sur nos points.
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

`python -m pytest -q test_topos_adapter.py test_canonical_topology.py test_canonical_uv_reference.py`. Tests synthétiques : rotation et retour, normalisation, quads/cycles, UV de coutures, ordre et winding, mapping bijectif, triangles existants, indices OBJ relatifs et erreurs. Pas de test des véritables modèles/OBJ, pas d'inférence, aucun asset tiers ajouté. F_ready=false.
