# Dev14.18.3 — Resident Raster & Visibility

Base : Dev14.18.3 Transaction Integration. Cette livraison est une consolidation du socle, pas l'intégralité de Dev14.19–15.0.

## Résidence des tenseurs

`ResidentAttributes` conserve les cinq attributs canoniques float32 sur le device durant la validation Direct GS HD. La géométrie et les IDs sont comparés à la référence à chaque appel; une modification géométrique est refusée par cet adaptateur spécialisé. Les modifications de couleur et d'opacité sont comparées à la dernière version rendue, y compris après un rejet. Jusqu'à 25 % des lignes, `index_copy_` transfère les seuls indices et valeurs modifiés; au-delà, copie de la colonne complète dans le tenseur résident. Un échec de transfert invalide le cache. `validation_transfer_bytes` est une estimation des octets de tenseurs et indices transférés (hors copies internes, caméra, masques, allocator et D2H), pas une mesure PCIe. Le CPU reste autoritatif et conserve ses copies défensives. Ce n'est pas encore un store GPU topologique général. Ne pas partager le renderer résident entre sessions.

## Contributions visibles (option explicite)

`--hd-visibility` (engine) ou `--visibility` (refine_surface.py), `-Visibility` (refine-hd.ps1). Après décision, rend l'état final avec couleurs RGB directes différentiables et géométrie/opacité fixes. Le gradient par rapport à la couleur d'un Gaussian est le poids de composition alpha si le rasterizer est linéaire en RGB. Deux canaux permettent de sommer, dans un backward, la masse de contribution sur le masque et la masse pondérée par le MAE RGB par pixel. Le résidu est détaché. Les sommes doivent correspondre aux sommes alpha et alpha × erreur, à tolérance numérique près; contrôle de signe et du canal non utilisé. Ce contrôle est nécessaire, pas une preuve de conformité de chaque pixel ou poids. Les valeurs sont conditionnées par le masque, la caméra et la résolution du rendu, pas des propriétés absolues du Gaussian. La méthode ne fournit pas de carte par pixel, profondeur de première surface, ni sens du déplacement. Les poids sont utiles pour présélectionner des candidats; une couleur différente ne peut pas garantir une baisse du résidu et aucun split n'est exécuté ici. Ne pas utiliser avec SH, tonemapping ou mélange de canaux. Le diagnostic optionnel échoue fermé si incohérent, le PLY original n'est jamais réécrit et le pointeur final n'est pas publié. `contributions.npz` contient `ids`, `visible_mass`, `weighted_residual`, `mean_residual`. Normaliser les scores pour comparer des résolutions ou des vues différentes. La sonde CUDA est complétée par un test de contribution. Aucun nouveau package ni mise à jour automatique de gsplat. Détection seulement (pas invocation) de `rasterize_top_contributing_gaussian_ids` si présent dans une version récente.

Références : https://docs.gsplat.studio/versions/1.5.3/apis/rasterization.html ; https://github.com/nerfstudio-project/gsplat ; https://docs.gsplat.studio/main/apis/utils.html . Implémentation originale basée sur la dérivée de la composition alpha, pas une intégration de code FastGS.

## Checkpoints et verrou

Snapshots complets à R0, toutes les 8 révisions et lors des changements topologiques; les patches suffisamment compacts sur des IDs et un ordre inchangés sont persistés sous forme de deltas immuables par attribut avec indices de lignes et hash du parent. Le gain est estimé de façon conservatrice (payload + 4096 < 50 % des octets de l'état). Chaque maillon est vérifié au chargement, chaîne bornée à 7 deltas. Les anciens NPZ complets sont lisibles, mais les anciennes versions du logiciel ne savent pas lire les nouveaux deltas. Conserver la version du lecteur avec les checkpoints; ne pas supprimer individuellement les parents. Le head reste atomique. La comparaison charge le checkpoint précédent : le gain de stockage ne garantit pas un gain CPU ou mémoire. Pas de GC automatique. Le verrou utilise flock sous POSIX et msvcrt sous Windows; le fichier `.writer-lock` reste présent, seul son verrou OS indique un writer actif. Ne jamais le supprimer pendant une session. Un ancien verrou sous forme de répertoire doit être supprimé manuellement après vérification de l'absence de writer ancien. Pas de garantie pour systèmes de fichiers réseau, coupure électrique ou panne matérielle.

## Test Windows cible

Dans le worker isolé déjà installé :

```powershell
. .\worker-env.ps1
& $Sharp2Python .\gsplat_probe.py
& .\run.ps1 'Q:\Inputs\test.jpg' --quality direct --formats PLY --hd-mode color --hd-max-mp 1 --hd-visibility
```

Ou sur un job Direct existant : `& .\refine-hd.ps1 -Job 'Q:\Inputs\job' -Mode color -Visibility`.

Comparer le même job sans puis avec diagnostic, et vérifier rapport, alpha, contributions, provenance et PLY dans LichtFeld. Monter progressivement la résolution. Les tests CPU de ce paquet utilisent un rasterizer simulé. Le véritable backend CUDA, le verrou Windows, la performance UHD, les transactions topologiques GPU, le chemin Enhanced et les étapes 14.19–15.0 ne sont pas validés. Pas de revendication d'amélioration photographique réelle ni de gain VRAM mesuré.
