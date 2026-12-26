# Physique des tissus mous : recherches, données, réglages et méthodes

Voir le [plan de personnalisation des zones et du mouvement](DynamicTissueAtlas.md) pour les extensions des lots L1 à L5.

Statut : **proposition documentaire**, 26 décembre 2026. Aucun résultat humain qualifié, aucun paramètre validé, aucune activation de `.sphys`. Expérimentation interne, sans usage commercial.

Ce document complète, sans les remplacer, le plan anatomie et biomécanique et les tolérances de la [PR #50](https://github.com/ifanjuang/AnatomyProject/pull/50) (fusionnée dans `main` le 26 décembre 2026), la [feuille de route Chaos Flesh](../../sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md), le [pilote Flesh](FleshAnatomyPilot.md) et [Newton pour UE](NewtonUE.md). Il ajoute la mesure du mouvement sur vidéo et le calage.

Mots utilisés : **constaté** (vérifié dans le dépôt ou par un essai), **source** (lu dans une publication), **proposé** (réglage de départ à éprouver), **hypothèse** (non vérifié).

## 1. Objectif et principe

Reproduire le mouvement des tissus (poitrine, ventre, hanches, fessiers, bras, cuisses, mollets) à partir d'un mesh riggé, et le caler sur des mouvements mesurés.

1. La physique est dans le **volume** (tétraèdres), pas sur la surface.
2. **Peu de paramètres libres** : une échelle de raideur et un amortissement par zone ; le reste vient de priors déclarés.
3. Les cartes par sommet sont calculées depuis le rig puis transférées dans le volume. Les UV ne servent qu'à retoucher.
4. Le squelette est cinématique et entraîne les tissus, sans retour.
5. Une référence hors ligne (Newton) précède le temps réel.

## 2. Existant dans le dépôt (constaté)

| Brique | Ce qu'elle fait | Ce qu'elle ne fait pas |
|---|---|---|
| [`motion_tracker`](../../motion_tracker/README.md) | Suivi de points sur vidéo, pose, fréquence, amortissement, amplitudes | Pas de profondeur ni de volume ; pas de comparaison avec une simulation |
| [`tissue_maps.py`](TissueMaps.md) | Par sommet : distance à l'os, peau, graisse, muscle, ancrage, mobilité | Jamais appliqué à un proxy réel ; os réduits à des segments |
| `newton_case_runner.py`, `nedo_case.py` | Newton VBD 1.8.0 ; Young et densité **par tétraèdre** ; amortissement par région ; ancrages cinématiques | Poisson commun au cas ; pas d'attache souple, de fibres ni de peau en coque |
| [`blind_recovery.py`](BlindRecovery.md) | Recherche de raideur et d'amortissement | Poitrine : amortissement faux d'un facteur 2 à 3 |
| [`gravity_free.py`](GravityFree.md) | Forme sans gravité par point fixe | Poitrine synthétique seulement, matériau uniforme |
| `tissue_field.py`, `material_field.py` | Couches et transitions continues | Profils illustratifs |
| `export_flesh_import.py`, [`ue_import`](ue_import/LISEZ-MOI.md) | Import **exact** de sommets, tétraèdres et ancrages dans un `FleshAsset`, essai sous gravité | Ni compilé ni exécuté sous UE 5.9 ; pas de matériaux par région |
| `AnatomyFleshRig` | Acteur Flesh, solveur, sonde | Jamais compilé |

## 3. Recherches

Statut de lecture : **lu**, **partiel** (texte tronqué ou résumé automatique), **résumé** (abstract seul), **refusé**.

### 3.1 Mouvement mesuré

| Source | Contenu utile | Lecture |
|---|---|---|
| Chen et al. 2025, *J. Eng. Fibers Fabrics*, [doi](https://doi.org/10.1177/15589250251352192) | 6 femmes (80C), Vicon 120 images/s, filtre 6 Hz, sans soutien et avec. Ni fréquence propre ni amortissement | lu |
| [Mills et al. 2025](https://pmc.ncbi.nlm.nih.gov/articles/PMC11967444/) (CC BY 4.0) | Course, 1 personne. Densité 945 kg/m³, sein ≈ 0,75 kg (34DD). Mamelon sans soutien : 57 mm vertical, 34 latéral, 35 avant-arrière. Filtre 5 Hz | partiel |
| [Wakeling et al. 2002](https://doi.org/10.1152/japplphysiol.00142.2002) | 20 sportifs debout sur plateforme vibrante : fréquence propre tibial antérieur 14,4 Hz, triceps sural 15,9, quadriceps 14,7, ischios 15,2. De ≈ 10 Hz relâché à ≈ 50 Hz contracté (littérature citée) | lu en partie |
| [Wakeling et Nigg 2001](https://doi.org/10.1152/jappl.2001.90.2.412) | Fréquence et amortissement montent avec la force ; plus élevés perpendiculairement à la peau | résumé |
| [DynaBreastLite](https://huggingface.co/datasets/liu-qilong/dyna-breast-lite) ([UdMC](https://liu-qilong.github.io/udmc/), CC BY-NC-SA 4.0) | 1 personne, marche 6 km/h, 121 maillages, 30 repères Vicon, sans texture | partiel |

Chen et al., mamelon sans soutien, moyennes (mm, et g en vertical) :

| Activité | Vertical | Latéral | Accélération verticale |
|---|---|---|---|
| Corde 100 / 120 / 140 par min | 47,9 / 58,1 / 63,7 | 9,1 / 11,8 / 14,1 | 2,38 / 3,75 / 4,06 |
| Course 4 / 6 / 8 km/h | 9,7 / 20,0 / 36,6 | 15,7 / 31,7 / 49,2 | |
| Montées de genoux | 68,5 / 71,8 / 74,9 | 47,0 / 57,9 / 66,0 | |

Réserve : les amplitudes de la figure 4 (180 à 260 mm à la corde) ne concordent pas avec la figure 5 ; hypothèse, elles incluent le saut du corps.

### 3.2 Propriétés des tissus

| Source | Valeurs | Lecture et limites |
|---|---|---|
| [Chen et al. 2025, *Sci. Rep.*](https://pmc.ncbi.nlm.nih.gov/articles/PMC11779907/) (CC BY-NC-ND) | Éléments finis, sein, 3 femmes. Densités : graisse 950, couche molle 1050, muscle 1050, Cooper 1040, glande 1070, peau 1100 kg/m³. Young : peau 500 kPa, couche molle, muscle et glande 10 kPa, Cooper 100 kPa. Graisse en Mooney-Rivlin ajustée par sujet (recherche 0,5 à 25 kPa). ν = 0,49. Tétraèdres de 4 à 8 mm. Erreur rapportée 5 à 9 % | partiel |
| [Galbreath et Goswami 2025](https://www.mdpi.com/2673-8430/5/1/5) (CC BY, revue) | Graisse 0,43 kPa (élastographie IRM), glande 2 à 66 kPa, peau du thorax 0,2 à 3 MPa, Cooper 5,8 ± 4,2 MPa (cadavre) | partiel ; valeurs contradictoires pour Cooper |
| [Goodbrake et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC10116697/) | Néo-hookéen anisotrope sur échantillons de sein | partiel ; unités non précisées, non utilisé |
| [Remus et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11157078/) (CC BY) | Abdomen, 10 hommes, indentation. Ogden, paramètre c : 6,6 kPa relâché et 17,8 contracté (avant et côtés) ; 25 et 100 kPa (dos) ; exposant 18 à 23 | lu en partie ; c n'est pas un module de Young |
| [Étude cuisse 2015](https://doi.org/10.1371/journal.pone.0138873) (CC BY) | Élastographie IRM à 90 Hz, 29 personnes. Cisaillement : muscles 3,9 à 6,2 kPa, graisse 3,0 kPa | lu en partie ; à 90 Hz |
| Indentation du mollet 1996 (*Indentor tests and finite element modeling of bulk muscular tissue in vivo*) | James-Green-Simpson : C10 2,6, C01 0,64, C11 5,7 kPa | résumé |

Deux articles ScienceDirect ([S2666990022000040](https://www.sciencedirect.com/science/article/pii/S2666990022000040), [S0021929017306826](https://www.sciencedirect.com/science/article/abs/pii/S0021929017306826)) : **refusés**, rien n'en est tiré. Aucune valeur fiable trouvée pour les fessiers, les hanches ni le bras.

### 3.3 Anatomie, articulations, méthodes voisines

| Source | Usage envisagé | Droits et limites |
|---|---|---|
| [HIT](https://github.com/MarilynKeller/HIT) (318 sujets IRM) | Graisse, maigre, os depuis une forme SMPL ; entrée `--fat` de `tissue_maps.py` | Données et poids non commerciaux ; « maigre » mêle muscles et organes ; SMPL requis |
| [OSSO](https://download.is.tue.mpg.de/osso/OSSO.pdf), [SKEL](https://skel.is.tue.mpg.de/) | Surface osseuse au lieu de segments (ventre, dos) | Non commerciaux |
| [Akhter et Black 2015](https://openaccess.thecvf.com/content_cvpr_2015/papers/Akhter_Pose-Conditioned_Joint_Angle_2015_CVPR_paper.pdf) | Limites articulaires dépendant de la posture | |
| [Moment passif des articulations](https://www.sciencedirect.com/science/article/abs/pii/S0021929007000322) | Résistance exponentielle près de la butée | non lu au-delà du résultat de recherche |
| [HUMOS](https://arxiv.org/html/2409.03944v1) | Mouvements selon la morphologie, pour exciter la simulation | Aucun tissu mou |
| [JiggleLab](https://github.com/dubiousvibecoder/JiggleLab) | Idées : quelques modes par zone, raideur par axe, raidissement | Sans licence : aucun code repris ; simulateur visuel |

NaturalMotion Endorphin : rien d'exploitable trouvé.

## 4. Chaîne de traitement

```
mesh riggé ── proxy fermé ── volume tétraédrique ── couches et zones ── matériaux
                                                                          │
vidéo ── motion_tracker ── mouvement du tronc + trajectoires ── calage ───┤
                                                                          │
                            référence Newton ── Chaos Flesh local ── ressorts temps réel
```

## 5. Volume, couches, ancrages (commun aux deux solveurs)

**Maillage (proposé).** Proxy fermé MHR, mètres. Tétraédrisation externe (fTetWild, MPL-2.0, à qualifier ; Gmsh a servi aux essais mais sa licence est à éclaircir). Taille d'élément 8 à 10 mm, 4 à 5 mm sur la zone étudiée. La surface observée reste la cible visuelle, liée par `tet_bridge.py`.

**Priors de profondeur (constatés dans `tissue_maps.py`, illustratifs, en mm).**

| Région | Rayon d'os | Peau | Graisse | Profondeur souple max. |
|---|---|---|---|---|
| Tronc | 20 | 2,2 | 12 | 60 |
| Bras | 13 | 1,5 | 6 | 70 |
| Avant-bras | 12 | 1,5 | 4 | 50 |
| Cuisse | 16 | 2,0 | 12 | 110 |
| Jambe | 15 | 1,8 | 6 | 70 |

**Transfert vers les tétraèdres (à écrire).** Pour chaque tétraèdre : profondeur du centre sous la surface, comparée aux épaisseurs interpolées des sommets voisins → peau, graisse, muscle ; transitions lissées avec `material_field.py` (moyenne logarithmique des modules).

**Zones (proposé).** Sein G/D, ventre, flanc, fessier G/D, hanche, bras, avant-bras, cuisse, mollet, zone `inconnue` explicite. La classification actuelle regroupe thorax et bassin : le découpage est un préalable (étape BIO-1 de la PR #50).

**Ancrages.** Nœuds proches de l'os : cinématiques, pilotés par le squelette. Manque : l'**attache souple** (ressorts vers la cible skinnée), nécessaire pour le glissement et les lignes d'accroche. À ajouter au format de cas et au runner.

**Peau.** Première version en tétraèdres ; une coque séparée seulement si les mesures l'exigent. Des tétraèdres de 4 mm ne résolvent pas 2 mm de peau : sa raideur sera alors une valeur équivalente.

## 6. Réglages de départ (tous **proposés**)

| Couche | Densité (kg/m³) | Young (kPa) | Origine |
|---|---|---|---|
| Graisse | 950 | 9 | Densité Chen ; Young = 3 × cisaillement mesuré sur la cuisse (calcul, tissu quasi incompressible) |
| Muscle relâché | 1050 | 12 | Densité Chen ; bas de la plage cuisse |
| Muscle contracté | 1050 | relâché × 3 | Rapport c contracté/relâché de l'abdomen (2,7 à 4) |
| Glande (sein) | 1070 | 10 | Chen |
| Peau (équivalente) | 1100 | 200 | Bas de la plage de la revue ; 500 chez Chen |

- **Recherche** par zone : multiplicateur de raideur du volume souple de 0,25 à 4 ; amortissement Newton de 5 à 600 Pa·s. Ce coefficient de viscosité n'est pas le taux ζ : il se déduit du calage.
- **Poisson** : 0,45 (pilotes du dépôt). Essai de sensibilité à 0,49, avec contrôle du verrouillage des tétraèdres linéaires.
- **Gravité** : 9,81 m/s².
- Les données d'élastographie à 90 Hz surestiment probablement la raideur à 5 à 15 Hz (hypothèse).

## 7. Méthode Newton (référence hors ligne)

**Environnement (constaté).** Newton 1.8.0, Warp 1.20.0, environnement isolé. CPU pour les essais ; GPU non qualifié. Loi néo-hookéenne stable, VBD.

**Réglages du solveur.** Départ : 60 images/s × 8 sous-pas, 48 itérations (retenu dans l'épreuve à l'aveugle, convergence vérifiée sur la poitrine seule). Le pilote de pression utilise 1/300 s et 90 à 180 itérations. À chaque nouveau volume : doubler sous-pas puis itérations, et raffiner le maillage, avant tout calage.

**Étapes.**
1. Construire le cas `gs.nedo_tet_case.v1` : sommets, tétraèdres, régions, densité et Young par élément, ancrages, trajectoire des ancrages.
2. Retrouver la forme sans gravité : point fixe de `gravity_free.py`, à généraliser au volume réel et à plusieurs couches. Ne jamais appliquer la gravité à la forme observée sans cela.
3. Stabiliser sous gravité.
4. Imposer aux ancrages le mouvement mesuré du tronc (`motion_tracker`).
5. Extraire la trajectoire du sommet correspondant au repère vidéo, projetée comme la caméra.
6. L'analyser avec **le même code** que la vidéo (à écrire : import d'une trajectoire simulée).
7. Ajuster (recherche par motifs de `blind_recovery.py`) sur la trajectoire, la fréquence et l'amortissement servant de contrôle.

**Sortie vers UE.** Rejeu hors ligne des positions, topologie et ordre des nœuds vérifiés ([NewtonUE](NewtonUE.md)).

## 8. Méthode Chaos Flesh (UE 5.9)

**Constaté dans les pages Epic lues.** Temps réel annoncé pour un volume basse résolution, haute résolution mise en cache ; masse et amortissement réglables par particule ; `SetFleshDefaultProperties` : `Density` 1, `VertexStiffness` 1 000 000, `VertexDamping` 0, `VertexIncompressibility` 0,6, `VertexInflation` 0,5, **sans unités**. Aucun statut de maturité, chiffre de performance ou réglage par tétraèdre trouvé.

**Étapes.**
1. Compiler `ue_import` et `AnatomyFleshRig` sous 5.9 Windows (jamais fait).
2. Importer sans remaillage le volume symétrique (`export_flesh_import.py`, puis le commandlet) ; relire l'asset.
3. Essai sous gravité (`-RunGravity`) : attaches immobiles, volumes positifs.
4. Comparer au rejeu Newton sur le même maillage (`measure_thoracic_press.py --reference … --trace …`) et caler `VertexStiffness` puis `VertexDamping`. La densité équivalente du pilote est 0,001 kg/cm³ si le réglage attend cette unité.
5. **Porte décisive** : donner deux raideurs à deux régions et vérifier l'effet. Voies à essayer : attributs par particule (champs), peinture sur le skeletal mesh puis transfert (documentée, invalidée par tout changement de topologie), écriture par le commandlet (hypothèse).
6. Sous-pas et itérations : partir de 5 et 20 (valeurs du tutoriel muscle, obtenues en quasi statique), passer en dynamique, raffiner jusqu'à convergence.
7. Muscles actifs : plus tard (fibres, origines, insertions, activation).

Les valeurs Newton en pascals **ne se transposent pas** : Chaos se cale sur des courbes.

## 9. Temps réel

**Ressorts par zone** sur des os secondaires, avec la même équation que l'ajustement : `x'' + 4πζf x' + (2πf)² x = -a`, intégration semi-implicite en sous-pas. Les fréquences mesurées y entrent directement.

- Un ressort linéaire ne s'affaisse que de g/(2πf)², soit environ 8 mm à 5,5 Hz : la **forme sous gravité** demande des correctifs de posture et d'orientation à part.
- Ni volume, ni contact, ni propagation : un Chaos Flesh local les apporte si nécessaire.
- ML Deformer : forme liée à la posture, entraîné sur des états au repos, pour ne pas compter le mouvement deux fois. Hypothèse à vérifier : il ne restitue pas le mouvement dépendant du passé.
- VR : aucune promesse sans mesure sur le matériel.

**Articulations** (si la physique pilote le squelette) : limites par axe, couple nul au milieu, résistance exponentielle amortie près de la butée. Les limites souples d'Unreal n'agissent qu'[au-delà de la limite](https://dev.epicgames.com/documentation/en-us/unreal-engine/physics-constraint-reference-in-unreal-engine).

## 10. Mesure et calage

**Cibles** : trajectoire 2D du repère, fréquence, amortissement, creux à crête. Les valeurs tirées de vidéos de personnes réelles restent **hors du dépôt**.

**Limites connues de la mesure (constatées).** Une caméra ; échelle parfois estimée. Sur signal synthétique, un lissage de 0,1 s abaissait la fréquence (4,75 au lieu de 5,25 Hz), corrigé à 33 ms ; au-dessus de 10 Hz, sous-estimation d'environ 1 Hz et sensibilité au bruit. Membres : 120 à 240 images/s ([protocole](../../motion_tracker/TEST_PROTOCOL.md)).

**Identifiabilité.** Une fréquence ne sépare pas raideur, masse et attaches. Fixer la masse (densité × volume) et les ancrages, faire varier un paramètre à la fois, publier les combinaisons équivalentes. Prévoir 3 à 5 repères par zone.

**Séparation.** Calage sur les chutes sur les talons ; validation sur les sauts, sans retouche.

## 11. Essais et critères (proposés)

| N° | Essai | Réussi si |
|---|---|---|
| M1 | Deux prises vidéo identiques | fréquence à 0,5 Hz, ζ à 0,1, amplitude à 15 % |
| N1 | Repos sous gravité | dérive < 0,5 mm |
| N2 | Sans gravité puis gravité rétablie | forme observée retrouvée à 0,5 mm |
| N3 | Sous-pas, itérations, maillage × 2 | fréquence et amplitude changent de moins de 5 % |
| N4 | Compression et lâcher | aucun J ≤ 0 ; distribution de J publiée avant tout seuil |
| N5 | Paramètres connus retrouvés | raideur et amortissement à 20 % (**échoue aujourd'hui sur la poitrine**) |
| C1 | Zone calée contre la mesure | fréquence à 0,5 Hz, ζ à 0,1, amplitude à 15 % |
| V1 | Mouvement non utilisé au réglage | mêmes seuils |
| U1 | UE : compilation, import exact, gravité | relecture conforme, attaches < 0,01 mm |
| U2 | UE : deux raideurs par région | effet mesurable |
| U3 | UE : temps par image | mesuré et publié, sans objectif annoncé |

Pénétration, résidus d'ancrage et refus : reprendre les [tolérances de la PR #50](https://github.com/ifanjuang/AnatomyProject/pull/50).

## 12. Lots de travail

| Lot | Contenu | Besoin | Livrable |
|---|---|---|---|
| L1 | Import d'une trajectoire simulée dans `motion_tracker` | ici | comparaison simulée / mesurée, essai synthétique |
| L2 | Volume en couches depuis `tissue_maps` ; attaches souples | ici ; un proxy pour le réel | cas Newton, essais synthétiques |
| L3 | N1 à N5, reprise de la poitrine avec maillage intermédiaire | ici | rapport, échecs compris |
| L4 | M1 puis calage poitrine, puis cuisse | prises sur PC | C1, V1 |
| L5 | U1 à U3 | PC avec UE 5.9 | rapports natifs |
| L6 | Ressorts temps réel et correctifs | après L4 et le choix de la sortie | nœud UE |

## 13. Décisions à prendre et inconnues

- **Sortie visée** : rendu précalculé (Newton suffit) ou temps réel.
- **Rig** : les FBX de `GS_Tools` n'ont pas été vus.
- Licences : « interne » en agence n'équivaut pas forcément à « recherche non commerciale » (HIT, SKEL, OSSO).
- Sans valeur ni mesure : fessiers, hanches, bras ; profondeur du mouvement ; activation musculaire pendant le geste.
- Données de personnes : adultes consentants, hors dépôt.
