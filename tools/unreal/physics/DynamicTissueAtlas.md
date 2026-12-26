# Atlas dynamique personnalisé des tissus

Proposition pour les lots L1 à L5 du [plan physique](TissuePhysicsPlan.md). Aucun changement du solveur ou de `.sphys`. Les exemples anatomiques ci-dessous sont des hypothèses à tester sur chaque sujet.

**Décision proposée.** La segmentation indique où chercher. Le maillage de référence propre au sujet porte les transitions. Les mouvements observés déterminent quels paramètres on peut personnaliser. Une frontière visible, une attache profonde et une limite de matériau peuvent suivre trois trajets différents.

## Du premier cliché au profil du sujet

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
