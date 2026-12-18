# 9E — Bilan de clôture et portes restantes (11 décembre 2026)

**État : socle de développement multi-source opérationnel, qualification complète ouverte.** Ne pas confondre clôture du développement natif expérimental, validation métrique/anatomique et capacité de développer 9F en mode diagnostic. Aucune nouvelle publication qualifiée. Flags metric_validated=false, independent_view_validated=false, geometry_published=false, F_ready=false restent inchangés.

## Acquis et éléments traçables

- Base Windows historique : 1007 réussis / 5 ignorés, avant les correctifs ultérieurs ; ne pas présenter comme suite actuelle.
- PR #6 : hypothèses de caméra et recalage rigide à XYZ fixes, tests synthétiques ; pas de calibration physique démontrée.
- PR #7 : précision explicite des normales, contrôles et mémoire ; 5B FP32 offload des normales non implémenté.
- PR #8 : export direct SAPIENS XYZ FP32 / DP2 Z+K depuis contextes scellés sans PLY SHARP. Sur un pilote réel : 1 000 382 et 1 105 163 GS, intersection UV de 983 646. Les supports appariés ne sont pas un recalage 3D.
- PR #9 : comparaison des quatre PLY en ortho et mesures de covariance, rugosité et support. Essai réel réussi sur ce pilote ; SAPIENS visuellement plus régulier, DP2 parfois plus détaillé mais bruit possible. Ni exactitude ni classement universel établis. La translation d'affichage échoue au gate (médiane 19,43 px, P95 79,89 px). B2 non conservatif ; pas de fusion directe.
- PR #10 : normales robustes multiscale facultatives, centres, valeurs propres des covariances, RGB, opacité et support préservés. Merge 4a66438a4b9d0d084e61c7da098c58ea0554ffd9 ; [CI CPU réussie](https://github.com/ifanjuang/AnatomyProject/actions/runs/48844341453). Le rendu réel des candidats robustes a terminé le 14 décembre (voir résultats ci-dessous) ; inspection qualitative des images encore à effectuer.
- Transport mono/multifaces synthétique historiquement validé, pas de liaison anatomique réelle qualifiée. Les données personnelles restent hors Git.

## Résultats de la campagne du 14 décembre 2026

Rapports utilisateur examinés ; données, images, PLY, NPZ et chemins personnels non publiés. Pas de nouvelle exécution CUDA par l'assistant.

### Raffinement géométrique N0/N1
Audit natif complet, 7 angles par variante, gsplat 1.5.3, résolution de rendu 948 × 1580. 983 646 UV communes. Les deux candidats robustes conservent les centres, les valeurs propres des covariances, le nombre de lignes, le support, RGB et opacité selon les contrôles du rapport. Les rotations peuvent modifier l'empreinte projetée ; égalité d'aire alpha n'est pas égalité pixel à pixel.

| Mesure (médiane) | SAPIENS natif | SAPIENS robuste | DP2 natif | DP2 robuste |
|---|---:|---:|---:|---:|
| GS modifiés | — | 94 699 / 1 000 382 (9,47 %) | — | 64 487 / 1 105 163 (5,84 %) |
| Angle voisin X (°) | 4,090 | 3,650 | 4,333 | 4,311 |
| Angle voisin Y (°) | 4,002 | 3,571 | 4,367 | 4,336 |
| Résidu chord-normal X / espacement | 0,018718 | 0,016882 | 0,106028 | 0,106081 |
| Résidu chord-normal Y / espacement | 0,018420 | 0,016535 | 0,320120 | 0,320069 |

Écart maximal de décompte alpha > 0,5 : 2 pixels SAPIENS, 7 pixels DP2 sur les sept angles. Cela ne démontre ni l'absence de déplacement de bord individuel ni une amélioration perceptive. Résidu et angle locaux ne constituent pas une mesure de vérité géométrique. N1 est un candidat facultatif intéressant pour SAPIENS (gain de ~10 % sur les indicateurs médians), sans promotion par défaut avant revue RGB/gris. Gain DP2 négligeable ; garder N0 comme référence. Rayon 1/2 dominant pour SAPIENS, rayon 8 pour une partie des corrections DP2. Ne pas élargir les gates pour augmenter artificiellement les corrections.

### Caméra : diagnostics terminés, pas de fusion autorisée
Trois rapports complets : deux séries de cinq pilotes (1B et 5B BF16 identifiées par correspondance avec les diagnostics historiques) et un pilote 5B FP32. Comptage des gates de cohérence projective sur tuiles retenues, mêmes données d'entrée par essai :

| Hypothèse | 1B BF16 | 5B BF16 | 5B FP32 |
|---|---:|---:|---:|
| XYZ bruts, K référence | 0/5 | 0/5 | 0/1 |
| Translation | 0/5 | 2/5 | 0/1 |
| Rotation + translation, K fixe | 2/5 | 2/5 | 0/1 |
| Focale seule, XYZ fixes | 0/5 | 0/5 | 0/1 |
| Focale + point principal, XYZ fixes | 5/5 | 5/5 | 1/1 |
| fx/fy indépendants + point principal | 5/5 | 5/5 | 1/1 |

Pilote FP32 : translation 19,43/79,89 px (médiane/P95) ; rigide 16,18/58,50 px ; focale+centre 4,78/11,33 px ; quatre intrinsics 4,73/10,86 px. K de référence f=1397,24 px ; hypothèse native ajustée f=2899,72 px, cx=665,03, cy=903,40. Le modèle à trois paramètres est le premier comparateur à retenir, sans promotion automatique. Conserver XYZ natifs et K par fournisseur ; aucune déformation B2. Le holdout spatial appartient à la même photo ; un K ajusté sur un pointmap prouve seulement sa cohérence projective interne. DP2 a reçu sa focale en entrée ; ce n'est pas une calibration indépendante. Le gate inter-source reste ouvert.

### Normales directes : les deux inférences réussies
Même contexte RGB, même raster, Transformers 5.24.1. Résolution native 768 × 1024, export 1049 × 1748, aucun détail indépendant créé par le redimensionnement.

| Modèle | Révision | Précision | Paramètres Gio | Pic VRAM allouée Gio |
|---|---|---|---:|---:|
| SAPIENS2 normal 1B | 3480505c6690732dfdc91e7078213dba14844ab3 | FP32 | 5,73 | 7,81 |
| SAPIENS2 normal 5B | 898f7c3a0273d3132028789d242257a0aa87314e | BF16 | 9,90 | 12,90 |

Post-traitement FP32 dans les deux cas, retours 0, evidence_ready. Le premier essai 5B interrompu pendant le téléchargement est conservé comme échec historique, supersédé par l'essai local réussi ; aucun échec d'inférence 5B final. Le rapport 1B reçu deux fois est un doublon exact. Les axes identité sont une hypothèse non qualifiée. Ces deux configurations changent simultanément taille du modèle et précision ; ne pas en déduire un effet isolé du BF16 ou un classement de fidélité.

### Décision
Campagne caméra terminée, exécution réelle N1 et inférences directes terminées sur un pilote. Conserver les références indépendantes N0, N1 optionnel SAPIENS, DP2 N0 ; les normales prédites restent des observations séparées. Il manque la comparaison effective des normales directes sur support commun (et repère/signe), la revue des images N0/N1 et le rapport complet de régression Windows. Réutiliser les NPZ et rapports existants, sans nouvelle inférence. Ne pas publier de tag de clôture tant que ces contrôles de socle ne sont pas examinés. Les flags de qualification restent false.

### Régression Linux CPU sur la préparation 9F

Sur la branche locale de préparation basée sur `60cbf802014f958266062ad8988951c36a24180f`, la suite Sharp2 a donné **1 049 réussites, 28 tests ignorés et aucun échec**. Les tests ignorés demandent CUDA ou gsplat natif (24), une session Tk (3) ou les sources épinglées SHARP et Sharp_Depth_Injection (1). Le test du processeur SAPIENS sous Transformers 5.24.1 couvre la division d'échelle sur des tenseurs synthétiques sans charger de poids.

Exécution depuis `generation/sharp2` avec `python -m pytest -q -rs -p no:cacheprovider` et chargement automatique des plugins pytest désactivé. Environnement isolé Linux avec Python 3.13.5, PyTorch 2.10.0+cpu, torchvision 0.25.0+cpu, NumPy 2.3.5, SciPy 1.17.0, Pillow 12.3.0, OpenCV headless 4.11.0.86, plyfile 1.1.5 et pytest 9.0.2. Les **8 tests racine** ont aussi réussi, dont trois vérifiant le refus des rapports 9E sans aucun cas. Le rapport du worker Windows legacy reste à examiner.

### Régression Windows CPU du worker legacy (14 décembre 2026)

Commit `93fd128`, depuis `generation/sharp2` : **1 072 réussites, 27 tests ignorés, aucun échec**, et 8 tests racine réussis. Python 3.13.15, torch 2.7.1+cu128, torchvision 0.22.1+cu128, gsplat 1.5.3, transformers 5.24.1, accelerate 1.16.0. GPU masqué (`CUDA_VISIBLE_DEVICES=-1`), chargement automatique des plugins pytest désactivé. Les ignorés demandent CUDA ou gsplat natif (24) ou une session Tk (3). Le code GPU et le chemin SHARP stable ne sont pas couverts par cette exécution.

### Worker legacy propre à AnatomyProject (15 décembre 2026)

AnatomyProject est le seul dépôt de développement ; l'ancienne installation Sharp2 (hors dépôt) ne sert plus que d'archive et n'a été ni modifiée ni supprimée. Un worker indépendant a été créé dans `generation/sharp2/.sharp2-worker` (ignoré par git) avec `setup.ps1 -WorkerProfile legacy`, sans migration de version. Les profils Modern et Next restent définis dans `engine-registry.json`, mais n'ont pas été construits.

- **Versions** : Python 3.13.15 (même Python géré par uv que l'ancien worker), torch 2.7.1+cu128, torchvision 0.22.1+cu128, gsplat 1.5.3, transformers 5.24.1, NumPy 2.5.4, OpenCV 4.11.0, CUDA 12.8, MSVC 14.44.35207, RTX 4090 (arch 8.9). Les quatre sources épinglées (`ml-depth-pro-2`, `Sharp_Depth_Injection`, `ml-sharp`, `splatreg`) sont clonées sous `generation/sharp2/sources` (ignoré) à leurs révisions de `sources-lock.json`, puis installées dans le worker (installation non éditable).
- **Écart avec l'ancien worker** : 78 paquets de part et d'autre ; seules quatre dépendances transitives non épinglées diffèrent d'une version de correctif : pyyaml 6.0.4 → 6.0.5, regex 2026.12.8 → 2026.12.10, timm 1.0.31 → 1.0.32, urllib3 2.8.0 → 2.8.1. Tous les paquets épinglés sont identiques. `uv pip check` ne signale aucun conflit.
- **Résultats** (commit de la PR #21, Windows) : avec GPU, **1 160 réussites, 5 ignorés** (Tk absent, API sparse de gsplat indisponible) ; GPU masqué, **1 134 réussites, 31 ignorés** ; 8 tests racine réussis dans les deux cas. Le test CUDA `test_native_gsplat_selected_fit`, qui échouait sans chaîne de compilation, réussit avec `cuda-env.ps1`.
- **Indépendance** : aucun fichier de code, script ou configuration suivi ne référence l'ancien dossier Sharp2 ; seules des notes Markdown historiques le citent. Aucune référence à l'ancien dossier dans `pyvenv.cfg`, les métadonnées d'installation ni les chemins d'import (`sys.prefix`, `sharp`, `depth_pro_2`, `sharp_ext`, `splatreg` résolus dans le nouveau worker). Le lien de jonction temporaire vers l'ancien worker est supprimé.
- **Particularités** : (1) uv n'a pas accepté le certificat TLS du réseau local ; le téléchargement a réussi avec `UV_SYSTEM_CERTS=true` (magasin de certificats Windows), sans désactiver aucune vérification. (2) `uv` réutilise son cache de téléchargement existant (déjà sur Q:) ; le Python géré par uv reste dans `%APPDATA%\uv`, déjà installé. Les poids des modèles ne sont pas dans le worker et n'ont pas été dupliqués ni retéléchargés. (3) Pour le profil legacy par défaut, `cuda-env.ps1` ne fixe pas `TORCH_EXTENSIONS_DIR` : le cache de compilation gsplat suit alors `%TEMP%`. Pour le garder sur Q:, définir `TORCH_EXTENSIONS_DIR` vers `generation/sharp2/.sharp2-worker/torch_extensions` (utilisé pour cette validation) ou placer `TEMP` sur Q:. (4) Le dossier `sources/` contient les tests de ses dépôts ; `pyproject.toml` ajoute `--ignore=sources` pour que pytest ne les collecte pas. (5) `.sharp2-worker-local.json` est désormais ignoré par git.
- **Profil Modern (tentative du 15 décembre 2026)** : `migrate-gsplat.ps1 -PrepareOnly` échoue à la compilation de gsplat 1.6.0 à la révision épinglée `512d366b` (CUDA 12.8, MSVC 14.44, torch 2.7.1+cu128) : `gsplat/cuda/include/Cameras.cuh:782` appelle `std::isfinite` depuis du code device, ce que nvcc refuse (`calling a __host__ function ... from a __device__ function`), dans `ProjectionUT3DGSFused.cu`. Ce n'est pas un problème d'environnement local : la doc d'origine précise que l'extension n'avait pas été compilée avant. Aucun profil n'a été activé (`.sharp2-raster-profile` absent), le worker legacy reste actif, et le checkout amont épinglé n'a pas été modifié. Débloquer Modern n'est pas possible pour l'instant. Deux essais ultérieurs, tous deux sans installation ni modification du dépôt, n'ont pas abouti : (1) la révision `512d366b` est la pointe de `main` amont, donc il n'existe pas de révision plus récente à épingler ; la branche amont non fusionnée `vcauxbrisebo/fix-builds` (`846c0793`, corrections Windows/MSVC) compile les 51 objets CUDA mais échoue à l'édition de liens sur `launch_rasterize_to_pixels_from_world_3dgs_parallel_batch_fwd_kernel` (LNK2001) ; (2) le commit épinglé avec un correctif d'une ligne de `std::isfinite` dans `Cameras.cuh` passe cette erreur mais échoue ensuite sur `std::array<float,0>` dans `SphericalHarmonicsL1PlusCUDA.cu` et sur `__builtin_clzll` (absent de MSVC) dans `RasterizeToPixelsFromWorld3DGSParallelBatchBwd.cu`. Ce gsplat 1.6 ne se compile donc pas sous Windows avec ce toolkit sans plusieurs correctifs. Les restes de ces essais ont été supprimés ; Modern est mis en veille jusqu'à une version amont qui compile sous Windows. Le profil Next reste bloqué par l'absence de CUDA 13.2 (la version 13.2.0 est publiée, mais elle ne règlerait pas ces défauts de compilation).
- **Portée** : ces résultats qualifient l'environnement d'exécution et la non-régression de la suite. Les tests CUDA ne constituent ni une validation photographique ni une validation anatomique. `metric_validated`, `independent_view_validated`, `geometry_published` et `F_ready` restent `false`.

## Dernière campagne pour figer le socle natif 9E

1. **Non-régression de la représentation** : le comparateur PR #10 a terminé sur les PLY déjà calculés avec --refine-normals --render. Réutiliser les images et rapports existants. Comparer N0/N1 RGB, gris, alpha et silhouettes, nombre de lignes, résidus, distribution des changements et radii. Vérifier préservation exacte des champs non rotationnels. Rejeter les orientations si dégradation ; conserver N0 si le gain n'est pas démontré. Pas besoin de nouvelle inférence.
2. **Caméra et précision** : diagnostics --camera-hypotheses terminés et interprétés. Comparer les normales directes déjà calculées, par exemple via Sharp2-9E-visual-ortho.py --normal-report (un rapport à la fois, mêmes supports ; angle de plan non signé, ne valide pas le signe). Compléter le contrôle de précision sur les autres pilotes seulement si requis pour trancher la politique de précision. Aucun classement global sur un cas. Chaque source incompatible reste native, non fusionnée. L'identifiabilité de K et l'échelle physique exigent preuves indépendantes. Ne pas forcer de B2 ou ARAP pour passer un gate.
3. **Suite de régression Windows** : exécuter la suite CPU complète du moteur importé avec le worker legacy existant, sans upgrade. Archiver résumé, commit, version et skips motivés ; ne pas extrapoler CI ciblée ou résultats historiques. Vérifier également l'absence de changement du chemin SHARP stable.
4. **Bilan de qualification** : documenter résultats de la campagne, candidats retenus et rejets ; conserver une référence native immuable. Si ces contrôles passent, figer une pré-release 9E de développement natif, explicitement non qualifiée anatomiquement. Pas de modification du tag v0.1.0-9e.1.

## Portes qui restent ouvertes même après le gel expérimental

- T1 : matrice 1B/5B BF16/FP16/FP32 contrôlée incomplète. Aucun besoin de faire passer toutes les combinaisons si elles sont explicitement rejetées/non supportées.
- T2 : axes, focale et échelle physique, recalage inter-source réel non démontré. Bloque fusion de géométrie, pas RGB/normal HD sur candidat natif indépendant.
- T3 : normales directes 1B FP32 / 5B BF16, repère et signe, comparaison aux normales géométriques. À qualifier avant usage Ndetail ou fusion ; 5B FP32 à développer seulement si nécessaire.
- T4 : fusion géométrique multifréquence, corrections ARAP/transport si justifiées. Reste opt-in et bloquée sans repère commun fiable ; ne pas conditionner l'analyse HD monoculaire à une fusion qui n'apporte pas de gain.
- T5 : mapping sémantique vérifié, ressources et runtimes RDF/Pixel3DMM/MHR/SAM3D, bindings anatomiques réels et quatre modes mono/multifaces, validation indépendante et non-régression. Portes obligatoires avant promotion canonique/atlas anatomique et fusion multiphoto. Ne pas les supprimer ou les déclarer réussies en déplaçant leur implémentation vers 9G.

**Décision de séquencement** : 9F peut avancer expérimentalement sur UV0 et géométries natives scellées sans attendre la résolution de tous les problèmes de caméra ou de binding ; les features exigeant le repère commun restent bloquées. Priorité 9F : RGB original HD, normales directes et Ndetail distinctes, inférences locales avec transformations explicites, analyse de résolution, empreintes et densité utile, stockage d'observations versionnées. 9G anatomie canonique, 9H atlas UV0/UV1/UV2 construit et testé avant 9I fusion multiphoto. Fusion de géométrie en 3D canonique, observations surfaciques indexées par atlas, atlas dérivé itératif. Voir [roadmap](../ROADMAP.md) et [plan de convergence](research/SHARP2_INTEGRATION_PLAN.md).

## Exécution locale

Utiliser le comparateur déjà exécuté avec le même --native-report et --alignment-report, ajouter --refine-normals et choisir une nouvelle sortie. Voir [normal refinement](9E_NATIVE_NORMAL_REFINEMENT.md). Pour la suite CPU Windows, depuis generation/sharp2, lancer `python -m pytest -q` avec le chemin explicite du Python du worker legacy existant. La compilation UE native reste une qualification séparée.
