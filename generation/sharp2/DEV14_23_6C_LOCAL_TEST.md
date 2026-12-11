# Dev14.23.6C — R0/R1 multisource et qualification locale

Scope: Sharp2 / StableSplat uniquement. Base 1ab1d12. StableSplat distant `main` contrôlé au commit 0e2a198a604fb58c50060d170b6814d199f4b722, PR 22–25 déjà fusionnées; aucun changement distant. Reuse du code `refine_surface.reference`, `sapiens_guidance.prepare`, `source_adapters.moge3_prediction`, `geometry_evidence.propose`, `enhanced_transaction.apply` et `enhanced_ply.write`. Aucun nouveau modèle ni rasterizer intégré. MoGe-3: révision source 74fbce054ebed49800de42d0ad0e83495065719a, revue 6A; code `infer` avec `force_projection=True`, `fov_x`, carte de profondeur, pointmap et K associé; `from_pretrained` v2 hérité accepte un checkpoint local et peut émettre des avertissements de poids manquants, à ne pas ignorer. Pas de nouveau worker d'inférence MoGe dans 6C.

## Installation / test Windows

Extraire l'archive dans le dossier Sharp2 existant **après sauvegarde des fichiers de code modifiés localement**. Les archives `git archive` ne contiennent ni worker Python, ni profil actif, ni sources externes, ni modèles. Ne pas supprimer `.sharp2-worker*`, `.sharp2-raster-profile`, `sources/` ou les caches existants. Si l'installation n'existe pas, utiliser la procédure `setup.ps1` et le profil déjà choisi; ne pas lancer de migration CUDA pour ce test. Vérifier la révision de base si l'on utilise Git au lieu de l'archive. Le script ne télécharge ni n'installe de dépendance.

```powershell
cd Q:\GS_Tools\Sharp2
.\qualify-multisource.ps1
```

Cette commande utilise **le worker actif**, vérifie CUDA, teste les modules multisource et transport, exige les deux tests de parité CUDA non ignorés (JUnit), et exécute `gsplat_probe.py` (RGB+ED, alpha, gradients; peut déclencher une compilation JIT). L'autoload des plugins pytest tiers est désactivé pour isoler les régressions. Ajouter `-FullSuite` pour tous les tests. `-CpuOnly` cache les GPU et ne lance que les tests; ne pas l'utiliser pour qualifier CUDA. Pour produire une vraie reconstruction de référence (R0):

```powershell
.\qualify-multisource.ps1 -SmokeImage "Q:\Inputs\test.jpg"
```

La photo est un exemple, remplacer son chemin. Depth Pro 2 `s`, Enhanced, grade bounded, 1 MP, sans raffinement, sans clipping, PLY/NPZ/RGB. Les poids usuels peuvent être téléchargés par les moteurs existants. Ne pas tester simultanément avec ComfyUI ou un autre processus GPU consommant beaucoup de VRAM. Le script imprime `SHARP2_QUALIFICATION_REPORT=...` et enregistre le dossier R0 dans `report.json` (`job`); rapport et logs dans `validation_reports/multisource-...`. `-ReportDir` choisit un dossier neuf. Le test R0 ne lance ni SAPIENS2 ni MoGe.

## Tester la vraie fusion avec des prédictions natives

`$job` doit désigner le sous-dossier horodaté contenant `cache/`, `PLY/`, `animation.json`, `metric_local.json` et `metric_artifacts/`. Utiliser EXACTEMENT `$job/cache/000000.png` comme image d'inférence. Lire `focal_px`, `width` et `height` dans `animation.json`. Ne pas réencoder la PNG ni modifier sa résolution. Si nécessaire reconstruire R0 avec `--max-mp 1`; le pilote refuse plus de 1.1 MP plutôt que de changer la caméra implicitement.

SAPIENS2: fichier NPZ natif tel que `sapiens_hf_export.py` (voir DEV14_20_2_SOURCE_ADAPTERS.md) avec `convention='sapiens2_hf_xyz_explicit'`, `points`, `alpha`, `axes`, `rgb_to_map`, `image_sha256`, `model_id`, `model_revision`, `pointmap_stage`, et `predicted_scale` uniquement si canonical. Masque humain réel, axes et mapping explicitement vérifiés. Le postprocesseur ne doit appliquer son diviseur qu'une seule fois. La préparation vérifie la reprojection sur un échantillon, pas une preuve d'exactitude métrique. Normales optionnelles `normal_convention='pointmap_xyz'`; provenance du normal head non indépendante du fichier de pointmap.

MoGe-3: export NPZ natif **non rééchantillonné** de `infer(image, force_projection=True, apply_mask=True, fov_x=...)` dans un environnement MoGe séparé. Champs `points`, `depth`, `mask` booléen, `intrinsics` normalisées (tous de la même itération), `image_sha256`, `model_id`, `model_revision`, `metric_checkpoint=True` (attestation du vrai checkpoint métrique). Pour un R0 centré avec focale f en pixels et largeur W, `fov_x = degrees(2*atan(W/(2*f)))`. Adapter vérifie toutes les valeurs admises, Z et reprojection native, puis compare K à la référence à 0.001 px près. Refuser tout désaccord; aucune reprojection arbitraire entre caméras. Ne pas appliquer un deuxième facteur métrique. La licence, l'installation Windows et les poids MoGe doivent être vérifiés avant une inférence réelle. Ce document ne suppose pas que ces fichiers sont déjà disponibles.

```powershell
$job = 'Q:\Outputs\Sharp2\20261208-xxxxxx-xxxxxxxx'
.\multisource.ps1 $job --sapiens 'Q:\Guidance\sapiens2.raw.npz' --moge 'Q:\Guidance\moge3.raw.npz'
# Un seul fichier de profondeur supplémentaire suffit pour un premier essai.
.\multisource.ps1 $job --sapiens 'Q:\Guidance\sapiens2.raw.npz' --transport
```

`--device cpu` possible pour la fusion diagnostique sans transport. `--preset balanced` ou `preserve-detail`, `structure`, `normal-detail`. Par défaut dossier de sortie neuf à côté de R0, `--output` permet d'en choisir un (hors R0). `evidence.npz` contient profondeur de référence, proposition, poids, désaccords, source_bits, masques, coupures, et admission de transport. Les cartes de poids sont heuristiques. `report.json` porte les empreintes des sources et le résultat. `diagnostic` = proposition numérique uniquement; `rollback` = pas de PLY candidat; `accepted_single_view_candidate` = PLY R1 séparé sous `R1/`, comparaison selon la même image et profondeur attendue. La fusion multiplie les poids ni par le nombre de modèles ni par une confiance supposée. Seuls les GS de support complet (>=.999) et hors coupures sont admissibles au transport. Le solveur peut accepter la carte et le transport rejeter toute modification. Les opacités saturées restent soumises aux protections historiques; ne pas contourner les erreurs. Aucun raccourci de sélection automatique dans le menu. Le test ne justifie pas une amélioration réelle en vues inédites.

R2 reste interdit tant qu'une validation cumulative R0/R1/R2 avec prior et masque figés n'est pas implémentée. Ne pas éditer les manifestes R0 pour forcer `refine_topology.py` à accepter R1. Aucune variation de la géométrie de référence, aucune modification UE5.

## Ce qu'il faut transmettre

`report.json` de qualification et `01-gpu.log`, `02-tests.log`, `03-cuda-parity.log`, `04-raster.log`, `05-r0.log` si présents. Après fusion, transmettre son `report.json` et éventuellement les images/NPZ utiles si tu veux les partager. Ne pas envoyer de poids ni de dossiers clients complets. Le rapport indique aussi les pics de mémoire du processus de fusion; ce n'est pas la VRAM totale de la machine.

## Qualification effectuée dans le conteneur

Python 3.13.5, torch 2.10.0+cpu. Test de qualification CPU réel: 48 passed, 2 skipped, exit 0. Suite complète: 647 passed, 24 skipped, 29.94 s, exit 0 avec `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=2 python -m pytest -q -rs`. Sans désactivation des plugins externes, le rapport de la suite a atteint 647/24 mais le processus n'a pas quitté avant le délai; aucune cause précise certifiée. Six nouveaux tests couvrent les vrais adaptateurs sur tableaux synthétiques, la fusion, le refus de caméra et d'intégrité, le transport accepté/rejeté et la préservation des couleurs/opacités encodées. Les décisions positives/négatives du transport utilisent un raster de test injecté; pas une mesure de gain réel. Le poste Windows, CUDA, JIT gsplat et les modèles réels ne sont pas exécutés ici. La compilation PowerShell n'a pas été exécutée dans le conteneur. Pas de test UHD. Voir TEST_DEV14_23_6C_CPU.txt.
