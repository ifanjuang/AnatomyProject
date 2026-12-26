# Atlas dynamique personnalisé des tissus

Proposition pour les lots L1 à L5 du [plan physique](TissuePhysicsPlan.md). Aucun changement du solveur ou de `.sphys`. Les exemples anatomiques ci-dessous sont des hypothèses à tester sur chaque sujet.

**Décision proposée.** La segmentation indique où chercher. Le maillage de référence propre au sujet porte les transitions. Les mouvements observés déterminent quels paramètres on peut personnaliser. Une frontière visible, une attache profonde et une limite de matériau peuvent suivre trois trajets différents.

## Du premier cliché au profil du sujet

Voir le [pilote de calibration gravitationnelle](GravityFree.md) pour les hypothèses de fermeté, les essais sur trois orientations et les limites de la forme seule.

1. Initialiser forme, caméra et rig sur la première image fiable. Affiner une seule morphologie sur plusieurs vues du même sujet avec des poses distinctes. Conserver les horodatages, la gravité et les incertitudes de caméra. Une pose photographiée sous gravité est déjà chargée. Tester la récupération du repos avec N1 et N2 avant de réappliquer le poids.
2. Projeter les probabilités des segments et les repères visibles sur le proxy en pose de référence. Pondérer par visibilité, angle et cohérence temporelle. Rejeter les contacts ambigus, les vêtements mobiles et les points occultés. Garder les zones inconnues. UV1 permet de retrouver les observations sur la surface, même aux coutures. Conserver UV0 et les images originales.
3. Transférer les repères de l’atlas générique par correspondance anatomique puis recalculer sur ce sujet les distances, normales, aires, volumes et largeurs des transitions. Partir des [cartes du proxy](TissueMaps.md). La distance au segment osseux est un indice géométrique. Les épaisseurs internes, trajets de fibres et insertions restent hypothétiques sans observations complémentaires.
4. Ajuster pose et caméra avec des repères stables. Comparer à pose identique le rig avec ses correctifs, puis le même rig avec la simulation. Une rotation de caméra, une respiration ou une erreur de pose peut imiter une déformation. Écarter les séquences où ces contributions restent indissociables.

### Même atlas, morphologies différentes

Entre deux repères espacés de 100 puis 160 mm sur deux proxies synthétiques, une bande initiale de 20 % du trajet mesure 20 puis 32 mm. Cet exemple vérifie le transfert proportionnel. Le pourcentage ne constitue pas un réglage humain. Réestimer la largeur localement selon la courbure, les attaches et le mouvement mesuré. Raffiner le maillage si la bande est trop étroite pour être résolue.

À matériau identique, la géométrie et la répartition des masses modifient déjà la réponse. Comparer successivement sur la même prise réservée les prédictions de trois variantes ajustées sans cette prise.

| Variante | Ce qui change | Question |
|---|---|---|
| A | Rig et forme du sujet, poids génériques transférés | Quel écart reste après adaptation de la forme ? |
| B | A avec zones, volumes, largeurs et attaches recalculés | La géométrie locale explique-t-elle l’écart ? |
| C | B avec corrections mécaniques régionales | Le gain persiste-t-il sur un autre geste ? |

Partager au départ les paramètres des deux côtés avec une pénalité souple sur leur différence. Garder des géométries distinctes. Autoriser une correction asymétrique si elle est reproductible après changement de vue. Revenir au modèle le plus simple si le gain reste dans le bruit de répétition. Lors d’un changement de sujet, réinitialiser les corrections individuelles. Pour un modèle commun appris sur plusieurs sujets, réserver des personnes entières pour l’évaluation.

## Dégradés sur la surface et dans le volume

Définir des noyaux régionaux autour de repères corrigibles. Mesurer la distance géodésique sur la surface de référence pour éviter un raccourci entre bras et thorax ou entre deux surfaces en contact. Utiliser [material_field.py](material_field.py) pour les poids et mélanges scalaires.

- Entre deux noyaux A et B, calculer `t = dA / (dA + dB)`, puis `wB = smootherstep(t)` et `wA = 1 - wB`. Les distances sont nulles dans leur noyau. Signaler les noyaux contradictoires si les deux distances sont nulles.
- À une jonction multiple, donner à chaque région un rayon intérieur et extérieur par propriété. Calculer `radial_weight` sur sa distance géodésique et normaliser tous les poids ensemble. Une somme nulle marque une zone inconnue. Conserver la confiance séparément pour éviter qu’un faible indice isolé passe pour une certitude.
- Mélanger les raideurs strictement positives en logarithme, les fractions bornées linéairement. Utiliser des champs distincts pour viscosité, tension, mobilité tangentielle et attache normale. Préserver une attache imposée ou un plan de glissement explicite. Une transition côté peau peut recouvrir une interface profonde nette.
- Prolonger les poids dans chaque couche par diffusion harmonique sur les tétraèdres avec valeurs imposées aux noyaux et frontières profondes connues. Bloquer la diffusion aux interfaces disjointes. Vérifier bornes, somme unité et masse intégrée. Stocker les valeurs au repos pour éviter que les zones se déplacent sur la peau à chaque image.

| Trajet pilote | Découpage à affiner sur le sujet | Épreuve discriminante |
|---|---|---|
| Hanche → fessier → cuisse | Crête iliaque, face latérale du bassin, voisinage du grand trochanter, volume fessier supérieur et inférieur, pli et cuisse postérieure. Distinguer une bande d’attache étroite du gradient plus large de mobilité. | Comparer transfert d’appui latéral, flexion et arrêt vertical. Contrôler le glissement près du pli et le retard au centre. |
| Épaule → clavicule → poitrine → côtes | Séparer deltoïde, bande claviculaire, plan pectoral, volume superficiel, sillon et paroi costale latérale. Prévoir un embranchement vers l’aisselle et des ancrages distincts sur ceinture scapulaire et thorax. | Comparer élévation du bras, rotation du thorax et respiration isolée. Vérifier qu’aucun poids ne traverse l’espace bras–côtes. |

## Quelles directions contraindre ?

Séparer trois effets par des essais indépendants.

1. **Orientation du corps.** Garder la gravité dans le monde. Incliner le rig modifie sa projection locale et les contacts. Une même matière peut donc bouger différemment sans changer de coefficients.
2. **Attaches.** Au repos, construire un repère orthonormé R avec normale et deux tangentes anatomiques. Pour le déplacement relatif au support profond animé, proposer une raideur `K = R diag(k1, k2, kn) Rᵀ` et un amortissement positif analogue. Transporter le repère avec la rotation locale. Séparer compression de contact et traction des attaches. Tester des sollicitations normales et tangentielles indépendantes.
3. **Anisotropie du matériau.** Introduire une direction préférentielle de fibre seulement si le cas isotrope avec attaches directionnelles échoue de façon reproductible. Mélanger les projecteurs `a aᵀ` dans un repère commun pour rendre les axes a et −a équivalents. Si la direction est ambiguë, conserver l’isotropie. Vérifier la capacité du solveur avant export. Une activation musculaire dépendante de la pose constitue une hypothèse supplémentaire à isoler.

## Traction, compression et glissement par couche

Deux questions distinctes guident le choix des paramètres. À charge identique, la réponse change-t-elle quand on tourne la direction de l’effort (anisotropie) ? Sur un même axe, évolue-t-elle différemment en allongement et en raccourcissement (asymétrie traction–compression) ? Tester ces effets séparément des attaches et des contacts.

Définir au repos U le long d’une direction anatomique, V dans le plan tangent perpendiculairement à U et N suivant la normale extérieure. Ces axes matériels sont indépendants du dépliage UV. Mesurer le glissement **relatif au support profond animé**, dans le repère transporté. Une translation rigide du sujet ne doit consommer aucune marge de glissement.

### Cartes d’édition envisagées

Les colonnes proposent un rangement RGBA par couche. Les valeurs sont des paramètres d’entrée pour le générateur. Chaque export doit préciser les unités, la conversion, le domaine de validité et les champs ignorés. Conserver orientation, provenance et confiance à part.

| Carte | R | G | B | A |
|---|---|---|---|---|
| Traction | Module U | Module V | Module N | Seuil de raidissement |
| Compression | Module U | Module V | Module N | Seuil de raidissement |
| Cisaillement et volume | Module UV | Module UN | Module VN | Module volumique |
| Limites de déformation | Allongement U | Allongement V | Allongement N | Raccourcissement normal |
| Courses relatives | Glissement U | Glissement V | Décollement normal | Enfoncement |
| Anatomie | Épaisseur de peau | Épaisseur graisseuse | Épaisseur de muscle | Distance au support rigide |

Utiliser les Pa pour les modules, des fractions de longueur initiale pour les déformations et des mètres pour les courses et épaisseurs (affichage en mm). Séparer les limites de course des raideurs d’attache. Pour une membrane cutanée, traiter les efforts dans le plan et déléguer la réponse normale au contact et aux couches sous-jacentes.

Commencer par une matrice hyperélastique quasi incompressible et un amortissement commun. Garder densité et module volumique scalaires. Ajouter des fibres se tendant progressivement en traction si les essais directionnels le justifient. Une résistance en compression peut aussi venir du confinement contre le support profond. Pour les interfaces, distinguer adhérence, glissement et séparation. Modéliser l’activation musculaire séparément. N’ouvrir des coefficients directionnels de dissipation que si les décroissances mesurées le justifient.

Les canaux ne sont pas tous indépendants. Dériver les efforts d’une énergie cohérente, vérifier la continuité au changement de signe, la stabilité et une dissipation non négative. Prévoir des courbes par matériau avec pente initiale, seuil et raidissement progressif. Une pénalité souple peut dépasser sa course cible. Si une butée stricte est nécessaire, utiliser une contrainte explicite et publier son dépassement maximal.

### Volume et profondeur disponible

Pour une colonne de couches d’épaisseurs de repos hᵢ et de raccourcissements admissibles cᵢ, prendre comme estimation initiale de course normale `Σ hᵢ cᵢ`. Ne compter chaque couche qu’une fois. Revoir cette estimation avec la distance au support, la surface du contact, la posture et les attaches. Une pression locale peut chasser du tissu sur les côtés sans perte notable de volume. L’épaisseur de graisse seule ne détermine donc ni la course ni la force.

Calculer la carte dynamique `VolumeRatio` par tétraèdre avec `J = det(F) = V_actuel / V_repos` en volumes orientés. Le produit des trois étirements principaux donne J pour une déformation sans inversion. Les longueurs des axes U, V, N déformés ne suffisent plus en présence de cisaillement. Refuser toute inversion ou dégénérescence (J ≤ 0). Suivre les extrêmes, la distribution locale et le rapport global pondéré par les volumes initiaux. Une moyenne proche de 1 peut masquer deux erreurs locales opposées.

Cas analytique synthétique à volume constant, avec deux directions transversales libres équivalentes. Pour un facteur axial λ, chacune s’étire de `1 / √λ`.

| Chargement | Facteur axial | Facteur transversal par axe | J théorique |
|---|---:|---:|---:|
| Compression de 30 % | 0,70 | 1,1952 | 1 |
| Repos | 1,00 | 1,0000 | 1 |
| Traction de 20 % | 1,20 | 0,9129 | 1 |

Sur le sujet, une attache peut bloquer un côté et déplacer le renflement ailleurs. Mesurer la section et le profil de surface en plus de J. Pour une méthode limitée à la surface, mesurer le volume global seulement si l’enveloppe est fermée et orientée. Indiquer J interne comme indisponible.

### Banc synthétique avant calibration individuelle

1. Comprimer puis relâcher à 5, 10, 20 et 30 % de l’épaisseur sur des volumes synthétiques de profondeurs différentes. Comparer force, renflement latéral, J et retour au repos. Répéter avec un flanc bloqué.
2. Étirer selon U puis V, inverser les axes de fibres à géométrie fixe et suivre l’amincissement. Comparer les courbes force–déplacement en charge et décharge.
3. Déplacer le contact dans huit directions tangentielles, à plusieurs précharges normales. Séparer déplacement de surface, glissement à l’interface et cisaillement interne.
4. Imposer la même accélération articulaire à un témoin fortement attaché puis à un volume mobile. Balayer les fréquences et mesurer amplitude, phase et décroissance. Un doigt peut suivre presque immédiatement son os tandis qu’un volume mammaire oscille par rapport au thorax. Laisser le déphasage émerger de la masse, des attaches, de la raideur et de la dissipation. Contrôler le retard de capture et de filtrage avant tout ajustement.
5. Répéter à pas de temps et maillage affinés selon N3 et N4. Afficher séparément traction, compression, cisaillement, proximité des limites et J sur la même chronologie.

### Comparaison optionnelle avec MallangPhysics

Comparer Newton, Chaos Flesh et [MallangPhysics](https://github.com/wjsekrud/MallangPhysics) séparément à mouvement, géométrie de référence et contact identiques. Le plugin MIT annonce UE 5.6 à 5.8 sous Windows. Vérifier compilation sous UE 5.9, coût GPU en VR et transfert aux splats avant toute adoption. Aucune dépendance ajoutée.

Selon les guides [Baking](https://wjsekrud.github.io/MallangPhysics/Baking) et [Softbody Component](https://wjsekrud.github.io/MallangPhysics/Softbody-Component), tester Depth, Jiggle, Skin Tension, Max Displacement et Volume Preservation. Vérifier si le renflement compense effectivement le volume enfoncé. Une limite globale de déplacement ne valide pas les courses directionnelles. Si une combinaison est retenue, désactiver les contributions d’inertie redondantes et comparer à chaque moteur seul.

## Mesurer oscillation et propagation

Dans le [suivi vidéo](../../motion_tracker/README.md), synchroniser vidéo annotée, simulation reprojetée et carte des écarts. Afficher les courbes observées et simulées par repère, la visibilité, les poids et les axes locaux. Séparer les coordonnées 2D mesurées des trajectoires 3D prédites. Rapporter les écarts en pixels sans calibration et réserver les distances 3D mesurées aux prises où la profondeur est vérifiable.

- **Oscillation locale (jiggle)**. Après une impulsion ou un arrêt, comparer amplitude relative au support, fréquence, retard et décroissance. Quantifier l’effet du filtrage sur la phase.
- **Onde (ripple)**. Disposer plusieurs lignes de points le long et en travers du trajet. Mesurer les retards par corrélation sur une fenêtre d’impulsion et vérifier leur progression avec la distance. Comparer au témoin entraîné uniquement par le rig. Refuser une vitesse si le retard est indiscernable de zéro, périodiquement ambigu ou inférieur à l’incertitude temporelle. Tester plusieurs cadences et le flou d’exposition.
- **Calage**. Fixer densité et attaches initiales. Estimer d’abord une échelle de raideur puis l’amortissement par grande région avec [l’épreuve à l’aveugle](BlindRecovery.md). Raffiner une sous-zone uniquement si son effet dépasse le bruit et se distingue des paramètres voisins. Publier intervalles, corrélations et paramètres non identifiables. N5 reste ouvert sur la poitrine.

## Ordre de réalisation et critères de passage

| Étape | Livrable prévu | Vérification avant de poursuivre |
|---|---|---|
| L1 | Import des trajectoires simulées et lecture synchronisée | Un rig seul donne un résidu nul sur données synthétiques exactes. Un délai injecté est retrouvé à une image près. Les occultations restent absentes des scores. |
| L2 | Deux proxies synthétiques de proportions différentes, atlas et visualisation des axes | Poids positifs ou nuls, somme à 10⁻⁶ près sur le domaine couvert, aucune fuite entre surfaces disjointes. Une rotation globale du corps et des charges conserve la réponse locale. |
| L3 | Impulsions selon trois axes, comparaison frontière dure, dégradé et domaine élargi | Reprendre le [pilote de frontière](RegionalBoundaryPilot.md) et N1 à N5. Contrôler convergence, inversions et réflexions artificielles. Tester aussi un mouvement commun sans onde. |
| L4 | Comparaison A/B/C par sujet et par côté | Appliquer M1, C1 et V1 sur répétitions et geste réservé. Publier les échecs par région. Geler les réglages avant l’évaluation. |
| L5 | Comparaison Newton et Chaos Flesh sur les mêmes sollicitations | Appliquer U1 à U3 et comparer courbes, directions et retards. Documenter toute approximation des contraintes non prises en charge. |

Conserver par profil la version du proxy et du rig, les unités, les repères, la provenance observée, inférée ou imposée, les paramètres fixes et ajustés, les incertitudes et les prises réservées. Invalider les correspondances si le proxy change. Garder les profils et vidéos de personnes consentantes hors dépôt. Seuls des cas synthétiques documentés entrent dans les tests publics.

## Commandes de mouvement et caméra pour L1

- Proposer deux sources pour le rig. Rejouer les poses horodatées de la vidéo ou lancer un geste paramétrique reproductible (élévation du bras, rotation du thorax, déplacement latéral du bassin, flexion puis arrêt). Régler amplitude, durée, accélération, côté et temps de retour au repos. Conserver le même geste pour chaque variante de matériau.
- Synchroniser lecture, pause, pas image, ralenti et boucle sur les trois vues. Le ralenti change la lecture uniquement. Pour une boucle, restaurer le même état initial, vitesses comprises.
- **Caméra vidéo**. Appliquer la projection estimée à chaque instant, distorsion comprise si nécessaire. Pour un zoom comparatif, recadrer les trois vues avec la même fenêtre. En cas de perte du suivi, signaler les images invalides et suspendre les mesures concernées.
- **Suivi de zone**. Cibler un repère du rig ou une région du proxy entraîné par le rig avant simulation. Afficher aussi une vue entière. Suivre directement le tissu oscillant masquerait une partie du déplacement. Garder la caméra libre orbitale pour l’inspection 3D.
- Vérifier sur une trajectoire synthétique que zoom, suivi, ralenti et orbite laissent les scores identiques dans les coordonnées originales. Tester un panoramique sur un sujet immobile puis une occultation.

## Cartes candidates pour Chaos Flesh, lot L5

D’après la [revue du plan physique, section 8](TissuePhysicsPlan.md), le niveau de preuve varie selon la propriété. Une texture UV1 est ici un support d’édition. Échantillonner sur le proxy, prolonger en profondeur puis transférer vers la collection Flesh. Versionner le transfert avec la topologie. Aucun import direct de texture dans le solveur n’est présumé.

| Carte éditée | Cible envisagée | Vérification nécessaire |
|---|---|---|
| Masse volumique | Masse par particule documentée, Density exposé par défaut | Intégrer la densité sur les volumes de repos et répartir la masse aux nœuds. Vérifier masse totale et unités après remaillage. |
| Amortissement | Amortissement par particule documenté, VertexDamping | Comparer la décroissance après lâcher. |
| Raideur | VertexStiffness | Vérifier le transfert local par compression à charge égale. |
| Incompressibilité | VertexIncompressibility | Mesurer le changement de volume à compression imposée. |
| Gonflement | VertexInflation | Vérifier la réponse au repos et le sens de variation. |
| Attaches | Sélections et contraintes du rig | Tester séparément les points imposés et la souplesse éventuelle. |
| Glissement, fibres, friction locale, raideur directionnelle | Extension à étudier | Conserver ces cartes dans le profil et signaler toute propriété ignorée par l’export. |

Pour chaque propriété, relire les valeurs après import, puis simuler deux régions symétriques avec une carte uniforme, un contraste gauche/droite et le contraste inversé. Garder toutes les autres entrées fixes. Le contraste mesuré doit changer de côté et dépasser la variabilité numérique du témoin uniforme. Vérifier ensuite une rampe continue. Distinguer une valeur enregistrée d’une valeur effectivement utilisée par le solveur. Garder les contrôles de résolution temporelle globaux.

## Deux sorties au choix pour un même profil physique

Pour un sujet donné, sélectionner **Gaussian Splats ou MetaHuman** par session. Le proxy anatomique, le volume, les cartes, le mouvement du rig et les contacts constituent le socle commun. La masse dépend du volume de repos et de la densité physique. Changer la densité visuelle des splats ou le niveau de détail du maillage doit laisser la trajectoire simulée inchangée.

| Sortie | Transfert proposé | Risque à contrôler |
|---|---|---|
| MetaHuman | Recaler pose de référence, échelle et squelette du corps. Transférer sur le maillage animé le déplacement résiduel entre simulation et pose sans physique, exprimé dans le même repère. | Double application du skinning, correctifs de pose, raccord cou–tête et correspondances par niveau de détail. Vérifier la morphologie du corps séparément de la tête. |
| Gaussian Splats | Associer les splats au volume ou à la surface selon les références [BindingCompiler](BindingCompiler.md) et [SurfaceBridge](SurfaceBridge.md). Transporter centres et covariances. | Correspondances ambiguës près des plis, trous, étirement des splats, coût GPU et transitions de [niveau de détail](DeformationAwareLOD.md). |

En mode affine local, appliquer `Σ’ = F Σ Fᵀ` avec F du repos à la pose simulée dans le repère du splat. Sur la surface, préciser le transport de l’épaisseur normale. Refuser les associations ambiguës entre compartiments. Préserver les données sources. Une texture animée ou un déplacement visuel GPU ne suffit pas pour piloter les splats sans accès à la déformation correspondante.

Pour isoler les défauts de rendu, rejouer successivement le même cache physique dans chaque sortie avec la même caméra. Tester repos, rotation rigide, compression et relâchement. Vérifier les trajectoires des repères communs, le résidu nul sans dynamique, les coutures et les changements de niveau de détail. Chronométrer séparément simulation, transfert et rendu. Mesurer J sur le volume commun. Si la forme MetaHuman change, recalculer le transfert et revalider le profil avant comparaison.

Voir le [protocole corps entier, les références chiffrées et le comparateur de trajectoires](../../motion_tracker/protocol/README.md).
