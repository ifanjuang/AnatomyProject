# Tolérances et sécurité de simulation

Proposition documentaire. Les valeurs sont des hypothèses numériques de départ, ni des limites physiologiques, ni des seuils de sécurité clinique. Complète le [plan](BIOMECHANICS_ANATOMY_PLAN.md). Rien n'est implémenté ici.

## Trois budgets distincts

1. **Validité numérique** (dure, non modifiable, même en mode Expert).
2. **Budget géométrique** : épaisseur locale, résolution, jeu de contact, incertitude de mesure.
3. **Enveloppe de réponse** : sujet, tissu, région, pose, activation, vitesse et durée de charge.

On applique l'intersection des domaines admissibles. Entrée inconnue ou contradictoire : repli qualifié ou refus, jamais d'élargissement silencieux.

## Refus immédiat

État non fini, J ≤ 0, volume au repos non positif, covariance invalide, liaison incompatible. Les limites déjà codées restent applicables : `tet_bridge.evaluate_frame` refuse les étirements hors de [0,05 ; 20] et `compile_binding` un conditionnement supérieur à 1e4.

## Variation de volume

Pas de seuil fixe avant calibration : il dépend de la compressibilité du matériau. Les pilotes existants descendent nettement sous 1 :

- [essai de frontière régionale](../../tools/unreal/physics/RegionalBoundaryPilot.md) : J minimal 0,718 à frontière figée, 0,877 avec bande de transition ;
- [mailleur externe et runner régional](../../tools/unreal/physics/UpstreamAnatomyPhysics.md) : 0,884.

Procédure : déclarer la loi et le coefficient de Poisson, mesurer la distribution de J sous convergence en pas et maillage, puis fixer alerte et rejet. Un matériau quasi incompressible demande une formulation adaptée ; ne pas imposer Poisson = 0,5. Le volume global seul ne suffit pas.

## Pénétration et ancrages (candidats)

`p_max = min(alpha·h, beta·t, plafond_régional)` avec h longueur locale d'élément et t épaisseur locale. Départ : alpha = 0,15, beta = 0,05, plafond 1 mm ; alerte à 0,05·h.
Exemples : h = 4 mm, t = 3 mm → 0,15 mm ; h = 4 mm, t = 20 mm → 0,6 mm.
Résidu d'ancrage à l'échelle humaine calibrée : alerte à 0,1 mm, intervention à 0,5 mm.
Distinguer glissement et marge de contact voulus de la pénétration. Si la résolution ne tient pas le budget : raffiner ou désactiver la qualification du contact, sans gonfler le budget.

Suivre maximum, centiles, volume touché, durée, grappes spatiales, étirements principaux, énergie et travail, impulsion, auto-intersection, discontinuités temporelles. Une moyenne ne masque pas un échec local.

## Contrôles préventifs

Paramètres SI finis et positifs, bornes propres à la loi et au solveur, fibres normalisées, qualité de maillage, jeu initial de collision, axes du rig, échelle, empreintes. Valider les combinaisons. Borner activation, vitesse de sonde, incréments de charge et sauts de pose. Jamais d'écrêtage silencieux : afficher valeur demandée, valeur effective, raison.

## Récupération

Charges en rampe. Sur alerte : réduire le pas ou augmenter sous-pas et itérations dans le budget mesuré. Sur échec : rejeter l'essai de façon transactionnelle, restaurer positions, vitesses, historique solveur, contacts et activation, réessayer un nombre borné de fois, sans bloquer le rendu stéréo. Ensuite geler le domaine couplé entier (jamais des nœuds isolés), conserver la dernière image cohérente et signaler la cause. Aucun lissage visuel ne vaut correction.

## Rendu et GS

Vérifier gradient de déformation, étirements, positions, covariance symétrique définie positive, normales et tangentes avant publication. Transport `F Σ Fᵀ` seulement depuis une déformation valide. Pas de fuite entre couches, publication après fence RHI, UV0 préservé. Un plafond d'empreinte visuelle est un diagnostic de rendu, sans valeur mécanique.

## Profil de sujet

Versionné et hors Git : identifiant, empreintes d'anatomie, d'échelle et de topologie, stature, masse, mensurations, composition optionnelle, région et côté, épaisseur, densité, loi et paramètres SI, activation, amplitude articulaire, conditions de charge, provenance (mesuré, inféré, atlas, manuel, inconnu), incertitude, date et domaine de validité. Base et surcharges séparées ; gauche et droite indépendantes si les données le justifient. Recalibrer si échelle, topologie, loi ou anatomie changent. Aucune douleur, sécurité ou contrainte maximale déduite de l'apparence.

## Qualification

Chaque paramètre seul, puis par paires et extrêmes : compression, cisaillement, flexion, sonde rapide, contact maintenu, relâchement, gravité, tissus minces, couches adjacentes, os, auto-contact, entrées malformées. Injection de défauts pour le retour arrière et l'épuisement des essais. Comparer le même chargement entre sujets et le même sujet entre poses. CPU, GPU, UE natif et VR qualifiés séparément.
