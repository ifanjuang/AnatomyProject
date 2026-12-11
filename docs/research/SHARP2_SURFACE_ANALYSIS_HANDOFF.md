# Sharp2 — archive du socle Surface Analysis (9F.0–9F.7 historique) et spécifications

> **Archive technique de la branche R&D parallèle — portée documentaire uniquement.** Les labels 9F.0–9F.11, 9G–9L et 10A–E ci-dessous sont les noms historiques de cette branche. Ils ne remplacent pas la [roadmap officielle](../../ROADMAP.md), le [contrat UV0/UV1/UV2](../../generation/sharp2/FIDELITY-ATLAS-ROADMAP.md), ni les résultats [9E](../9E_GEOMETRY_HANDOFF.md). Lire d'abord [SHARP2_INTEGRATION_PLAN.md](SHARP2_INTEGRATION_PLAN.md) pour la correspondance. Les chemins et noms de modules du prototype désignent l'archive privée, pas des fichiers déjà intégrés dans AnatomyProject. Aucune qualification GPU, nouvelle installation, ni activation du pipeline n'est implicite.

**11 décembre 2026 — R&D GS / Sharp2**  
Statut : prototype autonome de diagnostic CPU, jamais un remplacement de Sharp2 9E.  
Objectif : fournir à une nouvelle session de développement toutes les briques, les contrats et les critères de décision pour reprendre sans perdre les avancées de 9E.

## 0. Point de départ et décisions non négociables

- La référence active est AnatomyProject, consolidation 9E expérimentale à `2c2d9bf2f4c6d100a02da8cff6401c491ee7a66d`. Voir [sources et versions](../../dependencies/sources.json), [reprise 9E](../9E_GEOMETRY_HANDOFF.md) et [preuves anonymisées](../9E_GEOMETRY_EVIDENCE.json). Les anciens comptes rendus 9E de la branche parallèle ne prévalent pas sur ces documents ni sur une nouvelle qualification réelle. F_ready=false.
- Le prototype Surface Analysis a été archivé séparément (sources, tests, rapports synthétiques et documentation). Son historique Git privé reste intact et identifiable par [provenance](SHARP2_RESEARCH_PROVENANCE.json). Ne pas fusionner les historiques Git ni créer un deuxième moteur. Aucun code de cette archive n'est importé par cette opération documentaire.
- Runtime legacy connu : Windows, RTX 4090 24 Go, Python 3.13, Torch 2.7.1+cu128, gsplat 1.5.3. Vérifier l'environnement réel via les scripts de Sharp2 et le manifeste de dépendances. Pas de migration CUDA/Torch/gsplat simultanée, téléchargement de modèles ou entraînement automatique.
- Les pilotes historiques distincts ne constituent pas un groupe de vues d'un même individu. Le test mono/multifaces/multifaces courbes 9E doit conserver ses entrées, caméras, modèles et réglages. Aucune modification du PLY, création de GS ou publication de géométrie par le socle diagnostique.
- Qualité prioritaire : **Preserve HD**. GS originaux et meilleure observation photographique préservés; aucune moyenne aveugle, aucune amélioration de dos compensant une régression de visage. Mesures par région, couche et vue; comparaison à l'original SHARP et à la version précédente. Les hypothèses anatomiques/génératives ne sont jamais des preuves réelles.

## 1. Ce qui a réellement été développé

Les fichiers du dossier `prototype/` sont la version cumulative de l'archive `Sharp2-9F.7-preview.zip`, sans modification du code de cette archive. Les rapports d'exemple sont synthétiques. Le journal de reproduction à la racine documente une nouvelle exécution des 162 tests CPU. Linux, Python 3.13.5, NumPy 2.3.5. Pas de preuve de parité CUDA/Windows, de validité sur photos réelles, de performances HD ni d'intégration 9E.

| Étape | Fichiers et résultats | Limite |
|---|---|---|
| 9F.0 | `sharp2_coverage_ref.py`, `quality_gate.py`, 34 tests à l'époque. Poids alpha composités, classification et gate par vue/région. | Rayons et métriques fournis par un appelant; pas de preuve indépendante. |
| 9F.1 | `ray_replay.py`, `gpu_probe_9f.py`. Rejeu CPU sparse des intersections triées de gsplat 1.5.3; contrôle alpha et profondeur D; sonde one-hot CUDA. | Le raster GPU couvre l'image entière; rejeu ≠ lecture native des poids; CUDA non exécuté ici. |
| 9F.2 | `surface_atlas.py`. Échantillonnage métrique barycentrique uniforme, normales, projection canonique→posée→caméra, UV0/UV1 par coin, pondération aire. 60 tests cumulés. | Visibilité/indices doivent être certifiés. Identité historique liée à géométrie. |
| 9F.3 | `uv_sparse.py`, `footprint.py`, `run_9f34.py`. Découpage surfacique exact en texels, tuiles et couches; quatre sous-rayons; deux pixels distincts au minimum. | Pas de texture matérielle, ni streaming 8K; quatre rayons insuffisants pour certaines cellules. |
| 9F.4 | `depth_consensus.py`. Diagnostics par groupe, quantiles et résidus relatifs à la tolérance. 100 tests cumulés. | Quantiles de centres projetés, pas de profondeur réelle ni de probabilités calibrées. |
| 9F.5 | `completion_plan.py`, 123 tests cumulés. Plan conservateur, candidat observé seulement si ancrage et transparence suffisants; conflits bloqués. | Aucun nouveau GS, position, covariance, opacité ou texture. |
| 9F.6 | `surface_identity.py`. Hash topologie, géométrie canonique et UV séparés; adresse stable par face et chemin quaternaire; révision obligatoire des preuves. | Changement topologique nécessite migration; pas d'héritage automatique des observations parent→enfant. |
| 9F.7 | `surface_hierarchy.py`, `run_9f67.py`. Subdivision adaptative, aire conservée, graphe anatomique à barrières, hystérésis, blocage des cellules non résolues. 162 tests cumulés. | Graphe de faces approximatif, signaux externes par face, pas encore de mesures HD natives. |

Tests : `test_preview.py`, `test_9f12.py`, `test_9f34.py`, `test_9f5.py`, `test_9f67.py`. Reproduction synthétique 9F.7 : 65 feuilles (64 + 1), aire 0,0004 m², aucune feuille non résolue; grille uniforme de même profondeur = 128 feuilles. Réduction 49,2 % dans ce seul exemple, pas un benchmark. Les docs historiques `README.md`, `QUALIFICATION_9F5.md`, `QUALIFICATION_9F67.md` décrivent le comportement exact.

## 2. Reproduire l'archive autonome (hors de l'arbre de production)

Les commandes historiques ci-dessous supposent que le prototype privé a été récupéré localement dans un dossier de travail séparé. Ce dossier n'est pas livré dans cette PR; les noms de scripts sont ceux de l'archive. Utiliser le worker legacy existant obtenu via `generation/sharp2/worker-env.ps1`, sans le réinstaller. Sous PowerShell, après avoir sélectionné le worker validé et s'être placé dans le dossier autonome :

```powershell
$py = $Sharp2Python
if (!(Test-Path -LiteralPath $py)) { throw 'Worker legacy à vérifier' }
& $py -m unittest discover -v
if ($LASTEXITCODE -ne 0) { throw 'CPU non qualifié' }
& $py .\run_9f34.py .\example_9f34_input.json .\local-9f35.json --resolution 8
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic en échec' }
& $py .\run_9f67.py .\local-9f67.json
if ($LASTEXITCODE -ne 0) { throw 'Diagnostic en échec' }
# Après libération du GPU et qualification du worker :
& $py .\gpu_probe_9f.py --output .\local-gpu-probe.json
if ($LASTEXITCODE -ne 0) { throw 'CUDA non qualifié' }
```

Utiliser de nouveaux chemins de sortie hors Git. Le probe compare six configurations synthétiques, classic/antialiased, poids individuels one-hot, alpha et D (9 870 pixels si complet). Sur Linux, `python -m unittest discover -v` depuis le prototype avec NumPy. Le journal de 162 tests appartient à l'archive, pas à une nouvelle CI AnatomyProject. La future intégration portera les tests sémantiques dans l'arbre unique; elle ne copie pas un moteur.

## 3. Contrat de raccordement au véritable 9E — première PR d'intégration

### Inventaire avant modification

Exporter depuis le dépôt local 9E : `git status --short`, `git rev-parse HEAD`, `git log -8 --oneline`, `git remote -v`, `git diff --stat`, inventaire `git ls-files`, dernier rapport CPU/CUDA et un contexte synthétique ou anonymisé. Inspecter les APIs actuelles autour de `canonical_topology.py`, `canonical_transport.py`, `facial_registration.py`, `multiface_support.py`, `qualify_canonical_binding.py` (noms historiques, à confirmer). Réutiliser les objets existants, sans inventer des options CLI ni dupliquer le transport. Identifier les axes, conventions de quaternion, covariance, opacité brute/activée, PLY Enhanced, correspondance d'indices et révision de topologie. Conserver les changements non committés; pas de reset/force-push. Le futur import d'un bundle 9E doit se faire dans un arbre temporaire, avec vérification d'ascendance et diff, puis PR; éviter de remplacer tout un dossier si l'historique a divergé.

### Adaptateur versionné (nouveau, non implémenté)

Créer un adaptateur **en lecture seule** de 9E vers 9F, pas l'inverse. API proposée `build_context()` → `build_observations()` → `diagnose()`; noms à adapter à la véritable API 9E. Un manifeste contient :

- Sujet pseudonymisé / namespace, HEAD 9E, version schéma, empreintes des fichiers GS, ordre/ID stables et parents des GS, repère canonique, unités mètres et transforms explicites.
- Topologie canonique : sommets `[V,3]`, triangles `[F,3]`, région/couche par face, UV0 et UV1 `[F,3,2]`, révisions séparées; maillage posé et correspondances. Ne pas supposer que UV0/UV1 désignent toujours les mêmes usages dans 9E : documenter leur convention, origine et orientation.
- Rattachements 9E : face(s) support, barycentriques, poids et validité, déformation/Jacobienne, stabilité du support, empreinte UV, covariance et provenance. Une association multifaces n'est pas une fusion de deux photos. Les couches distinctes ne sont jamais fusionnées par simple distance XYZ ou égalité UV.
- Caméra : identifiant vue, groupe de capture/session indépendant, kind réel/synthétique, intrinsics K, dimensions exactes, transformation monde→caméra, crop/resize/orientation EXIF, distorsion, pose/expression/tenue, qualité locale, masque et visibilité **indépendante** de l'alpha GS. Si focale inconnue, estimation documentée et incertitude; ne pas prétendre avoir une échelle métrique validée sans ancrage.
- Rayon : ID de cellule, révisions geometry/UV, pixel, profondeur attendue camera-z en mètres, tolérance, visibilité `visible/occluded/unknown`, liste des contributeurs ordonnés et `same_surface` établi par support et géométrie. L'opacité par pixel doit être celle de composition, pas le champ PLY brut. Contrôler exactement la correspondance ID→index rasterizer après tout filtrage/tri.
- Rapport : provenance réelle/synthétique, hashes, révisions, état de qualification, mesures par vue/région/couche, violations, budgets; `diagnostic_only=true`, `geometry_published=false`, `geometry_generation_allowed=false` tant que non qualifié.

Les dataclasses et structures existantes du prototype sont décrites dans le code. `surface_identity.identify()` et `cell_id()` fixent les révisions; `validate_evidence()` rejette les observations périmées, mais ne certifie pas leur véracité. `surface_hierarchy.qualified_atlas()` est le nouveau chemin opt-in. Ne pas mélanger le sampler historique et le sampler révisionné. `surface_atlas.make_ray()` exige la liste explicite des GS compatibles; aucune association manquante ne devient un trou. La visibilité du mesh posé doit gérer les occlusions et couches, avec état inconnu en cas d'ambiguïté.

### Qualification par étapes

1. Test synthétique de projection : caméra/crop/rééchelonnement, profondeur, orientation, indices et Jacobiennes. Vérifier covariance symétrique définie positive, transport et aller-retour sur supports mono/multifaces, sans double transformation.
2. Parité gsplat native : alpha, D et poids one-hot. Parité sur pixels frontaliers et rayons critiques, classic/antialiased, tie-break, terminaison, opacité activée. Interdire la poursuite si erreur d'ordre ou de parité. Ne pas substituer une profondeur moyenne ED à la distribution.
3. Un cas 9E réel en lecture seule : établir carte visibilité, vérifier masques, profondeur et associations de régions. Puis trois cas initiaux distincts, chaque photo en mode monoculaire, puis A/B/C. Aucun vote multi-capture entre ces sujets. Comparer les cartes sur les mêmes cellules canoniques, pas le simple nombre de GS.
4. Ensuite seulement, plusieurs images de la **même personne** (groupes/sessions réelles distincts, pose et éclairage explicités), avec vues réservées avant tout apprentissage. Mesurer temps, RAM, VRAM, nombre de rayons, de cellules, de tuiles et de GS candidats. En cas d'échec, archiver diagnostic et rester lecture seule.

## 4. Roadmap 9F.8–9F.11 — spécification à implémenter

### 9F.8 — Densité utile, anisotropie, résolution effective

Ne pas confondre nombre de GS, masse alpha et qualité spatiale. Construire quatre cartes indépendantes : optique (contributions), géométrique (résidus, support, covariance), photographique (pixels/mètre utiles, angle, netteté, validité) et fréquentielle (détails effectivement reproduits). Ne pas les fusionner prématurément en un score.

Pour chaque GS supporté, en espace canonique métrique : covariance `Σ = R diag(s²) Rᵀ` avec la vraie convention 9E (activer les scales seulement une fois). Pour une base tangentielle orthonormée `T=[t1,t2]`, normale `n`, calculer `Σ_t=TᵀΣT`, `σ_n²=nᵀΣn`; valeurs propres donnent tailles et orientation principales, et couplage tangente-normale à conserver/diagnostiquer. Au besoin conditionner la covariance sur la surface plutôt que la projeter : décider explicitement quel estimateur est utilisé, comparer sur cas synthétiques. Pour un point p et caméra K, dérivée de projection `J_π` sur les deux tangentes (pixels/mètre); valeurs singulières et Jacobienne UV/XYZ déterminent anisotropie et résolution utile par direction. Déclasser incidence rasante, occultation, flou et distorsion forte. Calculer recouvrement local pondéré par contributions **et** distance géodésique. Indicateurs possibles : aire effective des empreintes, densité par m², anisotropie, redondance locale et nombre effectif `N_eff=(Σw)²/Σw²` (indicateur, pas preuve de résolution). Rester indépendant des répétitions de points.

Profondeur complémentaire (pas de changement du raster) : pour rayon `o+t d`, moyenne `μ`, inverse covariance `A`, maximum de densité `t*=dᵀA(μ−o)/(dᵀAd)`, variance `1/(dᵀAd)` en paramètre t. Si direction unitaire, t métrique le long du rayon; convertir explicitement en camera-z. Gérer near plane, rayon arrière, covariances invalides et supports tronqués. Ce modèle est une approximation géométrique, pas le poids effectivement composité par gsplat. Conserver les quantiles de centre natifs et les nouvelles estimations séparément.

Livrables : module proposé `surface_resolution.py`, rapports par cellule et vue, métriques tangentielles et normales, tests d'invariance à rotation/échelle, ellipse analytique, diagonales, surface rasante, redondance vs vraie densité, surfaces parallèles non jointives, stabilité sous transport multifaces. Ne pas générer les GS; produire un plan d'espacement/covariance optionnel seulement si qualifié. Priorité au visage, oreilles, paupières, lèvres, articulations et plis; cheveux/vêtements traités à part. Mesures de normales SAPIENS2/Depth Pro 2 uniquement si validées dans le bon repère.

### 9F.9 — Atlas HD sparse, UDIM, observations et fréquences

Séparer résolution des textures (4/8/16K par tuile si source utile) de résolution des diagnostics. 8K=67 108 864 texels par tuile; ne jamais allouer un tableau dense d'objets Python ni un GS/texel. Stockage hiérarchique par blocs (p.ex. 128/256² configurable), index `(topology_revision, uv_revision, uv_set, tile_u, tile_v, block, region, layer)` plus ID cellule/face et masque d'intersection. Éviter la collision d'UV superposés; garde aux coutures avec voisinage sur mesh et non seule proximité UV; ne pas extrapoler à travers une autre couche. Si un format UDIM ne couvre pas des coordonnées hors convention, conserver les tuiles `(u,v)` et signaler l'incompatibilité.

Stream rasteriseur et observations par lots; cache fingerprinté par code, dépendances, caméra, modèle, maillage/UV et source. Écrire par transaction vers sortie temporaire puis commit de manifeste; vérifier budget RAM/VRAM; reprise interrompue sans mélange de révisions. Mesurer le débit sur RTX 4090, ne pas annoncer un budget garanti avant profilage. Conserver les photos originales privées hors Git, leurs références et empreintes. Garder les K meilleures observations par cellule/échelle, et un journal de provenance. Correction d'exposition et de couleur sur chevauchements fiables, basses fréquences robustes; hautes fréquences par meilleure vue locale compatible, jamais par moyenne de photos non alignées. Travailler en couleur linéaire et distinguer rendu SH, couleur observée et albédo estimé. Lumière, spéculaire, roughness et SSS restent incertains sous éclairage non calibré.

Livrables : stockage par blocs et carte qualité photo, détail par bande (pyramide/Laplacien ou autre filtre contrôlé), métrique comparant au détail de référence et pénalisant bruit/artefacts. Tests : conservation d'aire, couture UDIM, UV superposé, recadrage, aliasing, éclairage, flou, deux couches, crash/reprise, limites mémoire, meilleure vue HD non dégradée par des vues plus floues. Le prototype `uv_sparse.bake` ne doit pas être utilisé comme moteur dense 16K. Pas de dépendance de modèle génératif nécessaire.

### 9F.10 — Raffinement adaptatif et décision par région

Étendre le chemin quaternaire pour des signaux intra-face et un nombre adaptatif de rayons: erreur sur quadrature imbriquée, variation des normales, silhouette/masque, covariance, qualité photo et dispersion des profondeurs. Sous-échantillonnage insuffisant = `unresolved`, jamais une preuve de déficit. Conserver aire et liens parent/enfant; les enfants exigent des observations nouvelles. Utiliser voisinage géodésique par graphe avec barrières au départ; comparer à Heat Method si précision nécessaire. Le graphe historique n'est pas une distance intrinsèque exacte; garder des frontières peau/vêtement/cheveux, plis, lèvres, paupières, doigts, maillages non-manifold. Ne pas propager via UV seul.

Calibrer les seuils par région et résolution à partir de répétabilité et contrôle synthétique. Garder la zone d'hystérésis (`coverage>=.85`, déficit `<=.80` dans chemin revisionné) et l'état incertain accessible; ne pas traiter le vote incertain comme positif. Le plan actuel requiert deux groupes réels, quatre rayons, >=2 pixels distincts, transmittance >=.15, masses concurrentes <=.10 chacune, ancrage local; ce sont seuils exploratoires et non garanties. En monoculaire, signaler un déficit mais ne pas autoriser automatiquement une complétion. Une surface réellement cachée sur toutes les photos peut relever d'un prior anatomique distinct, jamais d'un candidat observé. Prévoir schéma de compatibilité pour l'ancienne politique exacte à quatre rayons avant de changer son comportement.

Livrables : politiques régionales versionnées, plan de raffinement/complétion conservateur, rapports de causes et tests de budget, occlusion, conflict, aucun rayon, indépendance de captures, seuils et barrières. Réserver un budget par région afin qu'une zone très détaillée ne bloque pas tout le corps. Ne pas confondre le déficit d'alpha avec l'opacité à attribuer au futur GS.

### 9F.11 — Gate cumulatif, qualification et passage 9G

Étendre `quality_gate.check()` par wrapper de comparaison à la baseline immuable SHARP/9E et à la version précédente, avec mêmes empreintes image/masque/protocole caméra/rendu/métriques, et mêmes régions. Si le rasterizer, la focale ou les métriques changent, re-rendre la baseline avant comparaison, ne pas élargir les seuils pour passer. Les vues sources utilisées pour apprendre sont des ancrages (diagnostic en monoculaire), les holdouts de vraies sessions sont disjoints du train; les vues synthétiques peuvent révéler un conflit mais ne valident pas une reconstruction réelle. Aucun score moyen ne compense une régression locale. Seuils exploratoires existants : PSNR −0,10 dB, SSIM −0,002, LPIPS +0,005, détail −0,02, IoU −0,005, reprojection +0,25 px. Ajouter métriques de géométrie, stabilité des normales, double surface, fuite d'opacité, couture, détail par bande et déformation; calibrer avant décision. Gate bloqué si donnée manquante, empreinte incohérente, budget non résolu, ou résultat non reproductible. Écrire manifeste de version, différences, rollback local; profils Preserve HD, Balanced Identity, Full Reconstruction opt-in. Pas de changement automatique du PLY à 9F.

Livrables : tests de régression cumulative (petites pertes successives), holdouts, régions critiques, fixtures réelles anonymisées si autorisées, profils, benchmark et rapport qualification CPU/CUDA. **Condition sortie 9F :** contrat 9E audité, parité native CUDA réelle, mesures métriques et contrôles de visibilité fiables, tests CPU et Windows, budgets mesurés, aucun changement des exports 9E, et candidats de complétion toujours séparés des preuves. Si non rempli, rester en mode diagnostic.

## 5. Après 9F : ne pas perdre l'objectif 360° et Identity

- **9G Canonical Identity** : MHR/SAM 3D Body pour morphologie/squelette corps et raccord crâne-cou; comparer RealDenseFace/Pixel3DMM/MICA/DECA pour visage et identité. SAPIENS2 (cohérence anatomique observée dans les essais) et Depth Pro 2 comme contraintes, SHARP et photos HD pour détails. Optimiser un référentiel commun, pas une moyenne de maillages; FLAME↔MHR exige des correspondances explicites et raccord géométrique, UV et poids. Cheveux/vêtements séparés. Évaluer les outils actuels et leurs licences/checkpoints avant de les intégrer, sans présumer leur disponibilité ou leur supériorité.
- **9H Multi-Observation Fusion** : chaque photo reconstruit éventuellement ses GS; caméra/pose/expression/éclairage/tenue propres à l'image, morphologie commune. Ramener observations en pose canonique par transport inverse qualifié (Jacobiens et non-bijectivité). Sélection qualité par région, fusion de GS redondants basée sur correspondances anatomiques et visibilité, pas simple concaténation PLY. Reprojection selon plusieurs hypothèses de profondeur (Sample&Fuse comme principe de recherche, pas une dépendance). Tenir les changements de vêtement/coiffure dans couches séparées; groupes réels indépendants et holdouts. Images de même personne uniquement, consentement et confidentialité.
- **9I HD Material Atlas** : projection UV0/UV1/UDIM, photos en couleur linéaire, basse fréquence corrigée, détails haute fréquence conservés; atlas générique ajusté uniquement là où données absentes, marqué comme prior. Cartes albédo, normal, roughness, spéculaire, SSS si justifiées; conserver incertitude et SH distinct. Étudier GIGA/GTAvatar/MATCH pour surfaces UV-gaussiennes; pas de dépendance acquise.
- **9J Gaussian Completion** : commencer par zones réellement observées à déficit corroboré; prior seul opt-in et isolé. Position candidate `p=Σ b_i v_i + δ` sur maillage personnalisé (δ=champ de correction de surface extrapolé localement avec barrières); orientation base tangente/normal, covariance SPD et empreinte adaptées à courbure, détail, densité voisine, résolution photo; poids de déformation mono/multifaces du 9E qualifié. Échantillonnage métrique anisotrope, budget, collisions/occlusions; jamais un GS par texel. Pas de correction automatique dans les conflits. Définir confiance/provenance, ID stable et version; rapporter couche observée vs hypothétique.
- **9K Seamless Fusion** : ancrages fiables figés par défaut, optimiser nouveaux GS puis bande de transition géodésique. Transport du champ de déplacement (Poisson surfacique avec ancrages et barrières), continuité des orientations/covariances, correction colorimétrique basse fréquence et préservation haute fréquence. Pour deux couches alpha composée `1-(1-α1)(1-α2)` ; pas de conversion naïve du déficit en opacité. Optimiser avec rasterizer différentiable sur plusieurs vues, éviter double silhouette, surépaisseur, bande sombre. Gating par région et rollback local. Distillation éventuelle seulement après qualification, pas de modification des GS originaux obligatoire.
- **9L Export et 360°** : PLY Enhanced autonome UE5/Unity (pas de réseau obligatoire au rendu), exporter les attributs/ancrages/déformations supplémentaires via contrat compatible, séparer hypothèses, niveaux de détail et couches; vérifier import, unités, axes, quaternions, VRAM et stabilité sous animation.
- **10A–E Sharp2 Identity** : profil individuel persistant, 20–50 photos variées comme point de départ indicatif, sessions holdout séparées. Optimisation alternée identité/caméra/pose/expression/éclairage; conserver chaque observation et ancrage original. 10A identité; 10B expressions/blendshapes et microreliefs; 10C pose/tissu; 10D matériaux/éclairage; 10E incrémental avec rejeu des observations et non-régression cumulative. Commencer par optimisation individuelle gsplat, pas de réentraînement de SHARP/SAPIENS/DP2; petit réseau résiduel seulement si gain vérifié. Profils Preserve HD (défaut), Balanced Identity, Full Reconstruction. Une vue générée ne compte jamais comme validation indépendante. Pour diverses coiffures/tenues/âges, gérer états distincts et ne pas imposer une morphologie unique à des observations incompatibles.

## 6. Références techniques à revalider au moment d'implémenter

Les liens suivants sont des points de départ documentés par les prototypes et les discussions; ils ne constituent pas une intégration, une vérification d'exécution ou une garantie de disponibilité de poids. Avant tout nouvel algo, inspecter code, licence, version, conventions, benchmarks et dépendances; épingler le commit, comparer à baseline, module optionnel. Ne pas migrer gsplat 1.6 avant qualification séparée.

- gsplat 1.5.3 : https://docs.gsplat.studio/versions/1.5.3/apis/rasterization.html ; https://docs.gsplat.studio/versions/1.5.3/_modules/gsplat/rendering.html ; https://docs.gsplat.studio/versions/1.5.3/apis/utils.html
- Heat Method (distance géodésique) : https://www.cs.cmu.edu/~kmcrane/Projects/HeatMethod/index.html
- Sample&Fuse (distribution de profondeur, reprojection) : https://huggingface.co/papers/2612.13496 ; vérifier disponibilité du code.
- GIGA (UV/GS corps) : https://vcai.mpi-inf.mpg.de/projects/GIGA/ ; GTAvatar (textures et matériaux) : https://github.com/KelianB/GTAvatar ; MATCH (visage) : https://malteprinzler.github.io/projects/match/
- SAM 3D Body : https://github.com/facebookresearch/sam-3d-body ; Pixel3DMM : https://simongiebenhain.github.io/pixel3dmm/ ; MICA : https://github.com/Zielon/MICA ; DECA : https://deca.is.tue.mpg.de/ ; vérifier RealDenseFace et SAPIENS2 à l'intégration.

## 7. Instructions à la prochaine session de développement

Lire ce dossier et les sources avant de coder. Vérifier le vrai état de 9E (HEAD, diff et rapports). Rejouer les 162 tests du prototype, puis ajouter les tests de l'adaptateur; conserver l'ancien chemin opt-in. Développer 9F.8 d'abord hors production; 9F.9–11 peuvent avancer indépendamment du GPU, mais aucune affirmation de qualification réelle sans logs. Faire des commits petits, chaque étape avec tests, doc et état. Ne jamais écraser ou revenir à un état antérieur de 9E. Ne jamais exporter automatiquement une géométrie hypothétique. Le snapshot 9E importé existe désormais dans AnatomyProject : inspecter le HEAD et les évolutions, puis faire des PR additives sur cet arbre, sans réimport historique. Le code de production ne doit importer les modules de recherche qu'après adaptation et tests dédiés. Lorsque la génération sera activée, chaque étape doit préserver les GS d'origine et enregistrer un rollback.

## 8. Registre complémentaire des recherches et analyses

Lire aussi [SHARP2_RESEARCH_AND_DECISIONS.md](SHARP2_RESEARCH_AND_DECISIONS.md) : catalogue thématique, sources, raisons des choix, méthodes écartées ou différées, stratégie d'ablation et apprentissage individuel. Ce document conserve la littérature discutée sans prétendre à une intégration ou un audit exhaustif de code.
