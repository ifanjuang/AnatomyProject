# Mesurer le mouvement de surface sur le corps entier

**Question expérimentale.** À caméra, sujet et mouvement égaux, l’ajout de profondeur, de normales ou de trajectoires 3D améliore-t-il la prédiction sur une vue ou une prise réservée ? Le premier résultat attendu est un tableau des gains et des échecs par région. Un moteur de rendu ou un solveur différent doit pouvoir réutiliser les observations.

Ce protocole complète le [test de répétabilité](TEST_PROTOCOL.md) et la [proposition d’atlas physique nº 54](https://github.com/ifanjuang/AnatomyProject/pull/54). Il décrit des travaux à réaliser. Le suivi actuel de points et de zones sert de témoin. Aucun modèle supplémentaire, poids ou résultat humain n’est livré ici.

## 1. Définir les comparaisons avant la capture

Pour un même instant, produire trois séries dans le même repère. O est l’observation, R la prédiction du rig animé avec ses correctifs de pose, S la simulation entraînée par ce même rig. Conserver O−R, S−R et O−S pour chaque grandeur comparable. O−R contient aussi l’erreur de caméra, de pose et de correspondance. Ajuster le rig sur des repères stables distincts des points utilisés pour le noter. Fixer la morphologie par sujet sur les vues de calibration.

| Région | Repère et geste | Mesure principale | Confusion à contrôler |
|---|---|---|---|
| Visage, cou | Crâne, rotation puis arrêt | Retard de la joue | Mimique, mandibule |
| Épaule, clavicule, bras | Thorax et humérus, élévation | Glissement et courbure du deltoïde | Mobilité de la scapula |
| Avant-bras, main, doigts | Segments osseux, pronation et flexion | Rotation et dérive du suivi | Occultation, erreur articulaire |
| Poitrine, dos | Sternum et rachis, marche puis arrêt | Oscillation et profil relatif | Respiration, maintien textile |
| Ventre, flancs | Bassin et thorax, rotation lente puis rapide | Largeur et déplacement normal | Activation et phase respiratoire |
| Hanche, fessier, cuisse | Bassin et fémur, transfert d’appui | Coupe et redistribution latérale | Appui, pli et contact entre cuisses |
| Genou, mollet, cheville, pied | Tibia et pied, montée sur pointes puis appui | Propagation après impact | Chaussure, fréquence d’acquisition |

Consigner les conditions par prise et par côté. Conserver séparément les données individuelles et les statistiques de groupe. Noter la masse, la taille et la géométrie locale si connues, le support observé (peau, marqueur, textile), la tenue, les pressions et appuis connus, le sol, la pente, les charges, la respiration, l’ordre, la fatigue et la récupération. Enregistrer vitesse, amplitude, cadence et accélération du segment mesurées ainsi que les consignes. Un même rythme de marche ne garantit pas la même excitation.

Commencer par repos, geste lent, même excursion plus rapide, répétition du témoin et geste inédit. Comparer à cadence fixe puis à accélération comparable. Pour une translation sinusoïdale, diviser l’amplitude par quatre quand on double la fréquence conserve le pic d’accélération. Réserver les prises avant réglage. Isoler aussi des sujets entiers pour évaluer la généralisation. Suivre les règles de consentement et de stockage du [protocole PC](TEST_PROTOCOL.md).

## 2. Contrat de mesure proposé

- **Session** — version du proxy, unités, pose de référence, segments, latéralité anatomique, transformations monde–rig et identifiants de topologie. Refaire les correspondances après changement de topologie. Préserver RGB et UV0. UV1 indexe les observations sur la surface canonique.
- **Caméra et temps** — horodatages d’acquisition en secondes, exposition, images manquantes, décalage entre capteurs, focale, centre optique, distorsion, recadrage et lecture ligne par ligne si connue. Utiliser les temps réels, y compris au ralenti. Projeter les trois séries avec la même caméra. Une caméra de contrôle synchronisée reste exclue de la reconstruction et du réglage.
- **Mesure** — prise, vue, temps, région, côté, identifiant du point ou de la section, grandeur, axe, unité, valeur, méthode, version, provenance, visibilité, incertitude et motif de rejet. Conserver brut et filtré. Signaler les données manquantes par un masque. Un zéro représente une valeur mesurée.
- **Provenance** — distinguer observation image, prédiction monoculaire, triangulation, capteur de profondeur, rig et simulation. Ne qualifier les mm qu’après contrôle sur une longueur indépendante et à différentes profondeurs. Sans échelle fiable, publier pixels, angles ou rapports en précisant leur origine.

Pour le comparateur proposé en nº 54, dériver un CSV par prise, caméra, grandeur et axe avec les champs `time_s,zone,unit,observed,rig,simulated` uniquement en px ou mm. Garder les angles, tenseurs, incertitudes et masques dans le fichier de mesures complet. Exclure les lignes invalides du CSV et publier la couverture sur la durée totale.

## 3. M1 — Profondeur, normales et contours

1. Revenir aux pixels originaux après chaque redimensionnement. En convention caméra OpenCV, X vers la droite, Y vers le bas et Z vers l’avant. Pour un pixel corrigé p = (u,v,1), définir r = K⁻¹p. Avec une profondeur axiale, P = Zr. Avec une distance au centre optique, P = distance × r / ‖r‖. Tester la convention sur un plan oblique.
2. Comparer Depth Pro, Sapiens2 et les candidats ci-dessous sur les mêmes images. Pour une profondeur relative, identifier la convention (profondeur ou inverse) et ajuster son échelle sur un support stable indépendant. Geler la transformation sur la prise si elle reste valide. Mesurer sa dérive en arrière-plan. Un recalage indépendant de chaque région à chaque image peut effacer une vraie oscillation.
3. Calculer Ngeom par ajustement local robuste du nuage à plusieurs rayons selon la [référence 9E](../../docs/9E_NATIVE_NORMAL_REFINEMENT.md). Conserver séparément les normales prédites, les détails d’apparence et les normales physiques. Vérifier orientation, longueur unitaire et conversion monde–caméra. Pour une transformation non rigide inversible, transporter la normale par l’inverse transposée puis normaliser.
4. Comparer les normales en degrés avec `acos(clamp(dot(nO,nS),−1,1)) × 180/π`. Pour le signe, conserver les composantes de rotation tangentielles. Calculer ΔZ = ZO−ZS sur les rayons qui voient la même couche. Une normale qui tourne ne donne pas une distance. Une translation frontale d’un plan peut modifier Z sans modifier sa normale.
5. Pour fusionner, conserver une branche profondeur seule. Dans l’autre, ajuster la surface par morceaux en pénalisant les écarts de profondeur et d’orientation pondérés par leur incertitude. Couper les voisinages aux silhouettes, discontinuités et contacts. Régler la pondération sur les prises de calibration. Mesurer le gain sur une vue réservée. Les normales dérivées de Z ne constituent pas une seconde observation indépendante.
6. Pour Gaussian Splats, tenir compte de la [dispersion de profondeur](../unreal/physics/DepthEvidence.md). Refuser un rayon traversant plusieurs couches ambiguës même si son opacité est élevée. Pour MetaHuman, contrôler le maillage et le niveau de détail. Comparer d’abord le proxy commun, puis chaque rendu pour isoler les défauts visuels.

Extraire les contours à pas d’arc constant, avec échelle de lissage déclarée. Mesurer les distances signées aux silhouettes dans les deux sens et la courbure apparente. Une silhouette est une frontière visible dont le point matériel peut changer. Placer les sections à fractions fixes de la longueur d’un segment, dans un plan lié à l’os. Superposer les profils O, R et S aux mêmes phases. Publier largeur et centre projetés. Réserver périmètre et aire de coupe aux sections 3D fermées, en marquant les parties complétées.

## 4. M2 et M3 — Du suivi de surface à la déformation

Initialiser les points dans les masques visibles du sujet. Comparer le suivi TAPIR existant, CoTracker3, un flux dense et TAPIP3D. Mesurer le retour au point initial après suivi aller-retour, la cohérence entre vues et la visibilité par profondeur. Suspendre une trajectoire en cas de contact ambigu. Après réapparition, confirmer l’identité avant de relier les deux portions. Garder une piste textile distincte.

Quand la 3D est contrôlée, transformer P(t) et P(t+Δt) dans le même repère monde avant soustraction. Pour isoler le mouvement relatif au rig, exprimer P(t)−R(t) dans la base anatomique mobile U,V,N du point correspondant, puis retirer le résidu de référence. U et V décrivent les tangentes locales et N la normale. Un déplacement suivant N ne mesure pas directement la compression interne. En monoculaire non calibré, conserver aussi la comparaison 2D indépendante.

**Calcul sur un triangle matériel.** Déplier le triangle de référence dans son plan tangent. D0 est la matrice 2×2 des deux arêtes dans ce plan, Dt la matrice 3×2 des arêtes actuelles en 3D. Calculer F = Dt D0⁻¹, C = FᵀF et E = (C−I)/2. Les racines des valeurs propres de C sont les étirements principaux. Le rapport d’aire vaut √det(C). Rejeter triangles mal conditionnés, changements de couche et correspondances incohérentes. Publier le seuil de conditionnement et la couverture. Pour la flexion, suivre aussi l’angle entre normales de triangles voisins.

| Cas analytique | Résultat attendu |
|---|---|
| Translation et rotation rigides | E nul et aire conservée, même si les normales caméra changent |
| Allongement U de 10 %, V inchangé | Euu = 0,105 et rapport d’aire 1,10 |
| Cisaillement simple U ← U + 0,2 V | Euv = 0,10, Evv = 0,02 et aire conservée |
| Changement de perspective sans déformation | Contrôle 3D rigide, aire projetée susceptible de changer |

Le rapport d’aire ne fournit pas le volume. Une mesure de J = det(F volumique) exige une déformation 3D interne. Garder ce résultat du solveur distinct des mesures surfaciques.

## 5. M4 — Oscillation et onde

Découper le signal par événement physique, par exemple contact du pied. Synchroniser avant filtrage. Vérifier cadence effective, flou et réponse du suivi sur des fréquences connues. Limiter l’analyse à la bande validée strictement sous la moitié de la fréquence d’échantillonnage. À 120 images/s, 60 Hz est déjà la limite théorique. Conserver les lacunes hors des calculs de vitesse et d’accélération. Caractériser l’atténuation et le retard de tout filtre.

- Mouvement périodique stable. Comparer amplitude, spectre, phase et cohérence avec l’accélération du segment. Indiquer durée de fenêtre et résolution fréquentielle. Ne pas interpréter le pic de cadence comme une fréquence propre.
- Après lâcher. Estimer la décroissance sur les pics de même signe d’un mode isolé au-dessus du bruit. Refuser un amortissement unique si plusieurs modes ou une excitation continue dominent.
- Impact. Utiliser une carte temps–fréquence et plusieurs lignes de points matériels. Ajuster le temps d’arrivée selon la distance géodésique et vérifier l’ordre sur une autre ligne. Exemple synthétique, 60 mm en 30 ms donnent 2 m/s. Refuser la vitesse si le retard est compatible avec zéro, un décalage de capteur ou plusieurs périodes. Tester un témoin en mouvement commun sans onde.

## 6. M5 — Décider si une méthode apporte une information

Commencer M5 avant les réglages. Générer séparément les trajectoires et le rendu de référence. Conserver RGB, caméra, identifiants, profondeur axiale, normales, masques, mouvement et positions réelles des points matériels. Donner uniquement les entrées autorisées à chaque variante. Séparer clairement les essais avec profondeur parfaite de ceux avec profondeur estimée. Varier maillage, bruit, éclairage, texture, direction, cadence, focale et durée d’exposition.

| Essai | Défaut recherché | Indicateur |
|---|---|---|
| Corps fixe et caméra mobile, puis rig seul | Faux mouvement secondaire | P95 du résidu et dérive au repos |
| Géométrie fixe, éclairage variable | Ombre prise pour un pli | Erreur angulaire et faux relief |
| Plan en translation puis rotation | Confusion profondeur–normale | ΔZ et angle mesurés séparément |
| Deux couches en contact, occultation puis retour | Échange d’identité | Taux d’échanges et durée manquante |
| Compression, glissement et relâchement | Déformation perdue par le suivi | Erreur de section, étirement et aire |
| Sinusoïde, onde et excitation commune | Lissage, faux retard ou propagation | Gain, phase, vitesse et faux positifs |

**Ordre des comparaisons.** A = rig, silhouettes et points 2D. B = A + profondeur. C = A + normales. D = A + profondeur et normales. E = D + suivi 3D. Pour E, répéter avec les mêmes profondeurs et caméras que D. Comparer aussi les fournisseurs individuellement. Regrouper les sorties partageant un même modèle pour éviter un double vote. Conserver les désaccords bruts.

**Critère de choix.** Définir avant réglage le score principal par geste, la tolérance issue des répétitions et la couverture minimale attendue. Publier MAE, RMSE, P95, couverture, coût et taux d’échec sur le support visible commun et sur le domaine complet pour la couverture. Agréger par prise puis sujet. Estimer l’incertitude par rééchantillonnage des sujets, ou présenter les cas séparément si trop peu nombreux. Retenir la variante la plus simple dont le gain dépasse la variabilité sur les gestes réservés sans dégrader les témoins rigides ni masquer les zones difficiles. Sinon garder le témoin et documenter la limite.

**Vue de contrôle.** Synchroniser RGB, Z, normales, vecteurs, simulation et erreur. Montrer courbes et coupes en sélectionnant une région. Limites de couleur fixes par grandeur et unité, zéro blanc pour les écarts signés, palette séquentielle pour les amplitudes et gris pour les absences. Afficher la confiance séparément. Zoom et caméra libre ne modifient jamais les scores.

## 7. Candidats à évaluer dans des environnements isolés

| Dépôt | Essai décisif |
|---|---|
| [MoGe-2](https://github.com/microsoft/MoGe) | Tester ensemble puis séparément points, focale et normales. Contrôler la dérive sur un plan fixe. |
| [Video Depth Anything](https://github.com/DepthAnything/Video-Depth-Anything) | Quantifier scintillement et atténuation d’une oscillation connue, y compris aux jonctions des fenêtres. |
| [DSINE](https://github.com/baegwangbin/DSINE) | Comparer les normales à focale mesurée puis perturbée. |
| [CoTracker3](https://github.com/facebookresearch/co-tracker) | Comparer à TAPIR sur les mêmes points, particulièrement aux réapparitions. |
| [TAPIP3D](https://github.com/zbw001/TAPIP3D) | Isoler l’erreur du suivi de celle des profondeurs et des poses caméra fournies. |
| [RAFT](https://github.com/princeton-vl/RAFT) | Vérifier les petits déplacements et l’accumulation de dérive par composition du flux. |

Avant tout essai, relever révision, licence du code, droits des poids et dépendances, conventions, mémoire et temps de calcul. Les poids MoGe et plusieurs variantes de Video Depth Anything ainsi que CoTracker comportent des restrictions non commerciales. Vérifier chaque artefact retenu. Aucun téléchargement implicite. Pour départager des modèles corrélés, privilégier une seconde caméra synchronisée, un capteur RGB-D étalonné ou des marqueurs indépendants. La stéréophotométrie demande un éclairage calibré et une capture compatible avec le mouvement.
