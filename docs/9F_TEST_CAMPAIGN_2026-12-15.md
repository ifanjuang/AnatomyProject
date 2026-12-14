# Campagne de qualification locale — 15 décembre 2026

**Ne pas réinstaller les modèles, ne pas modifier le worker legacy, ne pas écraser les résultats 9E.** PR #15 : diagnostic expérimental. Premier CI 45 réussis / 2 échecs (écart relatif 2,64e-5 de sommes FP32). Correction : oracle indépendant par ligne et couverture FP32/FP64 ; tolérance du test de sommation FP32 5e-5, FP64 1e-10. Aucun seuil de production ni gate géométrique modifié. Une nouvelle CI est nécessaire.

## 0. Préparation et séparation

- Utiliser un checkout propre de la PR #15 (ou sa fusion exacte dans main), séparé du checkout 9E qui a produit les résultats. Ne pas reset, stash ou remplacer l'installation existante. Relever HEAD des deux arbres et état du worker. Les tests de ce document sont explicitement lancés par l'utilisateur; aucun traitement différé.
- Python explicite du worker legacy existant, Torch 2.7.1+cu128 / CUDA 12.8 / gsplat 1.5.3 attendus. Conserver les contraintes réelles et les versions dans les logs. Ne pas employer le Python base. Aucun téléchargement ni pip install automatique.
- Choisir un répertoire de résultats nouveau hors dépôt, jobs, cache et dossier d'entrée. Conserver les rapports/PLY/NPZ/PNG en local. Une version différente doit être signalée et non assimilée à la référence.
- Vérifier que le GPU est libre. Les tests CPU et CUDA sont séquentiels, dans des processus séparés. En cas d'échec, arrêter l'étape dépendante, conserver les logs.

## A — Clôture expérimentale 9E (d'abord, sans relancer les inférences)

1. Lire [9E_CLOSURE.md](9E_CLOSURE.md). Réutiliser les PLY natifs et robustes déjà rendus, les planches RGB/gris/alpha sur 7 angles, les rapports de caméra et les deux NPZ normal 1B FP32 / 5B BF16. Vérifier la provenance et le repère/signe des normales; les angles non signés ne qualifient pas le signe.
2. Sur les cas 9E déjà calculés, reprendre la comparaison ci-dessous deux fois, avec chaque rapport normal, même pointmap et DP2, même rapport d'alignement, mêmes cas et budget. Examiner visage (paupières, nez, lèvres, oreilles, mâchoire), profil, silhouette, plis et mains si présents. Aucune fusion des personnes entre cas. Si les planches N0/N1 existent, ne pas recalculer. SAPIENS N1 candidat facultatif; DP2 N0 référence. Aucun changement de focale pour embellir un rendu.
3. Suite complète Windows depuis le dossier moteur 9E, avec le Python existant et CUDA_VISIBLE_DEVICES vide uniquement dans un processus CPU séparé. Conserver liste des skips et erreurs; ne pas relancer automatiquement les tests qui requièrent un GPU.

```powershell
# Variables locales à renseigner : $repo9e, $py, $out, $point, $dp2,
# $alignment, $normal1b, $normal5b (rapports existants, pas NPZ seuls).
# $case = une clé exacte commune aux cinq rapports (p.ex. Groupe:Image).
# $out doit être un dossier existant dédié, hors repo et entrées.
$ortho = Join-Path $repo9e 'tools/9e/Sharp2-9E-visual-ortho.py'
$engine9e = Join-Path $repo9e 'generation/sharp2'
& $py $ortho --repo $engine9e --case $case --point-report $point --dp2-report $dp2 --alignment-report $alignment --normal-report $normal1b --output (Join-Path $out 'normal-1b')
if ($LASTEXITCODE -ne 0) { throw 'Comparaison 1B en échec' }
& $py $ortho --repo $engine9e --case $case --point-report $point --dp2-report $dp2 --alignment-report $alignment --normal-report $normal5b --output (Join-Path $out 'normal-5b')
if ($LASTEXITCODE -ne 0) { throw 'Comparaison 5B en échec' }
```

Le comparateur nécessite le worker CUDA existant, mais ne relance aucune inférence. Réutiliser les comparaisons déjà terminées si elles existent. Si le script/rapport appartient à une autre révision locale, vérifier --help et ne pas convertir un rapport à la main. Pas de publication anatomique : T1–T5 et F_ready=false restent ouverts même si le socle est figé.

## B — 9F : tests exécutables préparés

Depuis generation/sharp2 du checkout expérimental 9F :

```powershell
# $py = chemin absolu du worker existant; $out = nouveau dossier local
& $py -m pytest -q test_direct_xyz.py test_direct_anatomy.py test_adaptive_direct.py test_structure_direct.py test_native_surface_audit.py test_native_normal_refinement.py test_frequency_evidence.py -rA --junitxml (Join-Path $out '9f-cpu.xml') 2>&1 | Tee-Object (Join-Path $out '9f-cpu.log')
if ($LASTEXITCODE -ne 0) { throw 'CPU 9F en échec' }
& $py .\gsplat_probe.py 2>&1 | Tee-Object (Join-Path $out 'gsplat-legacy.log')
if ($LASTEXITCODE -ne 0) { throw 'Backend CUDA en échec' }
& $py -c "import torch; assert torch.cuda.is_available(); print(torch.cuda.get_device_name())"
if ($LASTEXITCODE -ne 0) { throw 'CUDA indisponible' }
& $py -m pytest -q test_frequency_native.py -rA --junitxml (Join-Path $out '9f-cuda.xml') 2>&1 | Tee-Object (Join-Path $out '9f-cuda.log')
if ($LASTEXITCODE -ne 0) { throw 'Parité fréquence CUDA en échec' }
```

Attendus : CPU zéro échec; 4 cas CUDA réellement exécutés (classic/antialiased × packed/dense), zéro skip pour ce fichier. Trois GS, dont un hors champ, overlap réel des deux autres. One-hot RGB = poids par primitive dans cette fixture; comparer alpha, masse et tenseurs à oracle FP64, conservation et NaN sur non-observé. Aucun modèle ou PLY requis. Le probe standard peut compiler les extensions CUDA existantes. Ne pas migrer modern pour réussir. Vérifier XML et logs; des skips ne sont pas un succès GPU.

## C — 9F sur photographies réelles : programme suivant, pas encore automatisé

Conserver les cas distincts et les caméras propres aux fournisseurs. Utiliser d'abord un seul pilote SAPIENS 5B FP32 natif déjà exporté et son UV0; comparer ensuite SHARP, DP2, et les deux autres pilotes de qualification. Un crop visage HD et un crop de zone régulière par pilote, max 1 MP par tuile, halo >= 12 pixels pour rayon 4. Masques sujets scellés et érosion des supports; aucun arrière-plan modifié. Les résultats d'un crop ne valent pas rapport pleine image. Ce module n'a pas encore d'adaptateur scellé PLY/report/camera/masque/couleur; ne pas l'appeler via une CLI inventée. Développer ce raccord après B.

Ablations proposées (une variable à la fois, mêmes supports, caméra, alpha/renderer et échelle d'évaluation) :
- V0 : native N0; V1 : N1 rotation seulement; V2 : RGB SH0 à géométrie/opacité fixes; V3 : opacité à géométrie fixe; V4 : covariance tangentielle puis épaisseur, centres fixes; V5 : split directionnel de la zone sujet seulement; V6 : patch texture ou atlas partagé (prototype renderer dédié, non disponible demain).
- Comparer chaque variante à V0 et à la précédente acceptée, et à SHARP comme référence d'apparence lorsque les caméras permettent une comparaison honnête; comparer PSNR, SSIM, LPIPS si déjà disponibles, résidu RGB linéaire, détail directionnel, alpha pixel, silhouette, contours, profondeur et normales. Rapporter régions séparément. Vues orbitales synthétiques = diagnostic; holdout réel indépendant requis pour promotion.
- Mesurer temps, mémoire GPU maximale, RAM, nombre de GS, taux de couverture, taux de cellules non observées et régions protégées. Ne pas imposer de seuil de PSNR universel; définir protocole et limites avant optimisation. Pas de gains compensatoires entre régions. Toute dégradation visuelle majeure, fuite vers fond, trou, double surface, changement inattendu des centres ou fichiers source => rejet/rollback.

## D — Plan de développement et recherche ciblée

1. **9F.8a** : preuve directionnelle et parité native ci-dessus. SADGS et CAFe-GS : attribuer structure et résidu aux contributeurs, pas une preuve de fréquence absolue. La documentation [gsplat utils](https://docs.gsplat.studio/main/apis/utils.html) expose top-K de contributions : conserver masse omise et alpha entière; quantiles tronqués jamais renormalisés en vérité. Maintenir legacy 1.5.3; modern seulement dans environnement déjà qualifié et séparé.
2. **9F.8b** : réutiliser camera_contract.projection_jacobian, topology_moments.covariances et footprint_guard. Calculer J Sigma J^T, axes tangents, épaisseur normale, fréquence observable directionnelle et couverture. Ne pas confondre covariance filtrée du raster avec géométrie. Priorité aux scores normalisés par résolution et confiance, pas aux pixels bruts. Cas synthétiques : échelle/focale, anisotropie, rotation, masques, profondeur différente, covariance SPD et budget.
3. **9F.9** : contrat de sélection fournisseur par composant, preset SAPIENS Native HD / SHARP Preserve HD / DP2 / MoGe / Custom, Adaptive Hybrid seulement avec repère commun qualifié. Ngeom/Nsapiens/Ndetail/Nphys séparées. UV0 immuable, provenance et révisions. Utiliser les modules source_adapters et HD existants, pas un deuxième moteur.
4. **9F.10–11** : cache/tuiles, mesures de qualité et protection cumulative, pilote couleur/covariances. Comparer les budgets géométrie/apparence; LiteTex, FACT-GS, GTAvatar en spike texturing isolé. Pas de densification du fond. Les 162 tests du prototype historique restent à mapper, et non déclarés portés.
5. **9G–9M** : MHR v1.2.2, RDF/Pixel3DMM, bridge OpenRigLogic MetaHuman 5.9, atlas UV1/UV2, enrichissement RAGA, complétion et animation. Pas de dépendance nouvelle pour les essais de demain.

Recherches supplémentaires du 14/12 : [GS-Filter (8 décembre)](https://arxiv.org/abs/2612.12680) filtre neural en espace écran, intéressant comme comparateur d'aliasing mais pas correction persistante ni runtime VR par défaut ; code non confirmé. [BudgetGS](https://www.sciencedirect.com/science/article/pii/S0097849326002712), numéro décembre 2026, sélection régionale progressive pour budgets variables : piste LOD et VR, texte intégral non accessible lors de cette revue, pas de performance ni de disponibilité code affirmée. [Point-cloud-aware initialization](https://www.sciencedirect.com/science/article/pii/S0262885626003495), numéro décembre 2026, initialisation tenant compte de la distribution des points : piste à examiner avant de remplacer les tangentes natives ; texte intégral non accessible. [Opacity-aware density control](https://www.sciencedirect.com/science/article/abs/pii/S016786552600351X) : évaluer la préservation du rendu lors des subdivisions. Aucun de ces articles ne modifie les pins.

## E — Livrables locaux à renvoyer après la campagne

HEAD exact, versions Python/Torch/CUDA/gsplat, GPU, logs et JUnit CPU/GPU, résumés 9E N0/N1, rapports normal/caméra, planches comparatives et limites. Pas de dump personnel dans Git. Si un test échoue, transmettre sa trace complète et ne pas réinstaller. F_ready=false; aucun passage automatique à la complétion ou à la fusion.
