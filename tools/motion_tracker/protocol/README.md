# Corps entier — comparer la vidéo, le rig et la simulation

Voir les [valeurs, conditions et calculs par site](VALEURS.md) et le [registre des protocoles](conditions.csv).

Extension de [l’atlas dynamique](../../unreal/physics/DynamicTissueAtlas.md). Deux fichiers complémentaires sont disponibles. [references.csv](references.csv) rassemble des statistiques publiées. [compare.html](compare.html) est un prototype hors ligne pour trajectoires individuelles déjà synchronisées. Les deux formats ont des usages distincts. Aucune vidéo personnelle, aucun poids ni extrait de PDF dans le dépôt.

## Essayer la comparaison

Télécharger le HTML et l’ouvrir dans un navigateur. Sélectionner une ligne de la carte pour comparer les courbes. La démonstration utilise des sinusoïdes fictives. Pour ses propres calculs, fournir une ligne par paire temps–zone visible, avec le point décimal.

~~~csv
time_s,zone,unit,observed,rig,simulated
0,A,mm,9,3,6
1,A,mm,2,3,6
~~~

Un fichier par sujet, prise, grandeur, axe et caméra. Exemple de grandeur possible pour un fichier entier, la largeur d’une section en pixels. Les trois colonnes donnent cette même largeur, au même instant et dans le même repère. Pour une trajectoire, exprimer les trois positions selon un même axe signé. Les entrées en mm exigent une échelle vérifiée dans le plan mesuré ou une 3D calibrée.

- Courbes verte et violette = observation − rig et simulation − rig. Carte = observation − simulation. Rouge positif et bleu négatif, avec zéro blanc. Le signe dépend de l’axe choisi. Il ne prouve ni compression ni traction.
- Pour chaque zone, MAE = moyenne des valeurs absolues des erreurs. RMSE = racine de la moyenne des erreurs au carré. L’exemple donne +3 et −4 mm, MAE 3,50 mm et RMSE 3,54 mm. L’export contient les résidus et ces scores répétés par ligne.
- Scores à poids égal par échantillon. Utiliser une cadence commune. Les colonnes de la carte représentent les instants présents dans au moins une région. Gris = région absente à cet instant. Une lacune commune à toutes les régions est invisible sur la carte. Vérifier les horodatages avant import. Comparer les variantes dans un même fichier avec des noms distincts pour partager l’échelle de couleur et conserver le même masque de visibilité.

## Comment les études procèdent

[Chen et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC11779907/) étudient trois sujets avec 30 caméras de surface 4D et 12 caméras Vicon à 120 Hz. Ils enregistrent 30 s par condition. La clavicule pilote le volume éléments finis après filtrage Butterworth d’ordre 4 à 6 Hz sans déphasage. Ils estiment une configuration sans gravité, réappliquent la gravité puis ajustent des coefficients de Mooney–Rivlin par recherche progressive. Ils comparent 20 marqueurs. Le tableau 2 fournit 45 erreurs relatives moyennes, de 1,90 à 8,89 %. Les valeurs 8,8681, 7,0026 et 5,3133 % concernent la fonction d’ajustement des trois sujets. Ne pas confondre ces deux résultats ni les appliquer comme tolérances universelles.

| Lecture des cinq documents fournis | Transfert proposé et limite |
|---|---|
| [Hui et al.](https://doi.org/10.1177/15589250251333421) | Cinq participantes pour régler le mouvement du mannequin. Rejouer une excitation identique et comparer séparément amplitude et forme de courbe par axe. Une bonne corrélation peut masquer un biais d’amplitude. |
| [Modèle corps entier et colonne](https://doi.org/10.1002/ejsc.12290) | Une participante, capture 250 Hz et forces 1 000 Hz. Comparer conditions à commande rig identique puis libre. Les 52 mm verticaux approximatifs du centre de masse en course sans soutien sont un résultat de ce cas modélisé. |
| [Trajectoires 3D](https://doi.org/10.1177/0040517511435004) | Repère local construit à partir de quatre repères thoraciques. Validation du repère sur 11 personnes, démonstration du mouvement sur deux. Comparer les boucles entre axes et les pics multiples sans imposer leur forme. |
| [Revue des propriétés](https://doi.org/10.3390/biomed5010005) | Séparer composition, essais sur matériaux, conditions de charge et réponse de l’ensemble. |
| [Revue physiologique](https://doi.org/10.1152/physiol.00024.2019) | Contrôler la représentativité des sujets, du geste et des marqueurs. Un point isolé ne décrit pas la surface entière. |

## Lire et calculer avec les 115 entrées de référence

Chaque ligne indique région, site, condition, grandeur, valeur, unité, type de statistique et URL. Les coefficients, erreurs types, contrastes et erreurs de modèle ne sont pas interchangeables. Filtrer par grandeur et statistique avant toute agrégation.

| Étude et effectif | Clé et calcul possible |
|---|---|
| Chen, 3 | X médiolatéral, Y vertical. Course en km/h, corde et montées de genoux en répétitions/min. Pour la corde, seul Y figure dans le tableau. Aucun Z imputé. |
| [Omoplate, 10 hommes](https://pmc.ncbi.nlm.nih.gov/articles/PMC9460682/) | Médianes des migrations peau–os entre deux postures au scanner debout. 30,4 mm à l’angle acromial, 53,1 à la racine de l’épine, 70 à l’angle inférieur. Tester la sensibilité au choix de repère. |
| [MULTIS, 95 dossiers complets](https://pmc.ncbi.nlm.nih.gov/articles/PMC10121013/) | Tableau 1, bras UA, avant-bras LA, cuisse UL, jambe LL, antérieur A ou postérieur P. Extraire les deux coefficients du même site. Pour une surface de sonde A en mm² et les épaisseurs muscle et graisse en mm, estimation simplifiée à effets fixes k = A / (coefMuscle × hMuscle + coefFat × hFat) en N/mm. Les erreurs types sont séparées. La peau est omise dans ce modèle. |
| [Abdomen, 10 sujets](https://pmc.ncbi.nlm.nih.gov/articles/PMC11157078/) | R1 à R6 selon tableau 2. Au repos, pente initiale jusqu’à 45 % de l’enfoncement maximal puis pente finale. Pour R1, le rapport final/initial vaut 0,56 / 0,34 ≈ 1,65. La pente active est ajustée sur la partie linéaire. Ce sont des pentes force–déplacement propres au montage. |
| [Sous l’ischion, 10 sujets, résumé consulté](https://doi.org/10.1016/j.clinbiomech.2010.01.019) | IRM assise en charge, lat et ant indiquent direction et angle en degrés. Réduction = 100 × (1 − épaisseur chargée / épaisseur sans charge). Les deux inclinaisons antérieures sont regroupées pour la graisse dans le résumé, 42 % commun. La diminution locale d’épaisseur n’implique aucune perte équivalente de volume. |
| [Vaste latéral, 20 hommes dont 16 analysés en accélérométrie](https://pmc.ncbi.nlm.nih.gov/articles/PMC12092359/) | Course en descente, comparaison avec compression sur une seule cuisse. Vibrations accélérométriques réduites en amplitude et fréquence. Ne pas transposer les pourcentages au déplacement vidéo. |

Pour les vibrations, consulter aussi la [revue sur la course](https://pmc.ncbi.nlm.nih.gov/articles/PMC9588116/) et [l’étude sur les impacts inattendus](https://pmc.ncbi.nlm.nih.gov/articles/PMC6339545/). Conserver le signal brut. Analyser séparément fréquence dominante et décroissance par axe. Un filtre à 6 Hz utilisé pour la commande du thorax supprimerait des vibrations plus rapides. Tester la bande passante du suivi et le décalage temporel sur signaux connus avant de dériver vitesse ou accélération.

## Protocole à implémenter dans le générateur

| Région ou paire gauche/droite | Repère à estimer | Geste et mesure principale |
|---|---|---|
| Tête, joues, cou | Crâne, mandibule et thorax | Rotation et arrêt, retard local hors mimique |
| Scapula, épaule, bras | Thorax, clavicule, humérus | Élévation, courbure et déplacement peau–rig |
| Avant-bras, main, doigts | Radius, paume, phalanges | Pronation et fermeture, sections et erreur articulaire |
| Thorax, poitrine, dos | Sternum et rachis | Respiration puis marche, trajectoires et expansion |
| Abdomen et flancs | Bassin et thorax | Rotation et flexion, largeur par niveau et asymétrie |
| Hanche, fessier, pli | Bassin et fémur | Transfert d’appui puis assise, profil et variation d’épaisseur si mesurable |
| Cuisse et genou | Fémur et tibia | Flexion et marche, déformation par face et glissement |
| Jambe, mollet, cheville, pied | Tibia, calcanéus et avant-pied | Montée sur pointes puis appui, onde, amortissement et profil plantaire visible |

1. Enregistrer repos, répétitions et geste réservé. Synchroniser les vues et contacts. Utiliser [Bath, MULTIS et Dyna](../../unreal/physics/BiomechanicsDatasets.md) selon leurs droits pour tester respectivement le pilotage, l’indentation et la surface. Les zones sans valeur comparable restent inconnues.
2. Figer la morphologie par sujet. Comparer SAM 3D Body/MHR à des repères articulaires indépendants. Estimer caméra et rig sur des points stables distincts des points évalués. Mesurer la dérive au repos et sous panoramique.
3. Projeter les masques SAM 3 et Sapiens2 sur la pose de référence. Séparer faces et côtés. Extraire les courbes à pas d’arc constant, lisser à échelle déclarée et comparer distance signée au contour, courbure et inflexions visibles. Une silhouette change d’identité avec la vue. Suivre la matière séparément avec TAPIR ou CoTracker et vérifier le flux aller-retour. Suspendre les scores en cas d’occultation ou de désaccord inexpliqué.
4. Placer les sections à fractions fixes de la longueur osseuse, perpendiculaires au segment. Superposer les profils observé, riggé et simulé dans la caméra. Conserver largeur et centre projetés en pixels. Réserver périmètre, aire complète et composantes U/V/N aux reconstructions identifiées comme telles avec incertitude.
5. Conserver par source les observations et leur confiance avant fusion robuste. Limiter le poids cumulé des méthodes corrélées. Comparer chaque méthode seule puis la fusion sur une prise exclue du réglage. Publier couverture, MAE, RMSE, erreur au 95e percentile et déphasage en ms par zone et par sujet. Conserver le temps réel en plus des cycles de marche ramenés à 0–100 %.
6. Prévoir des cartes UV1 distinctes pour le mouvement, l’erreur signée et la confiance. Afficher les zones inconnues en gris, les amplitudes sur une échelle séquentielle et les erreurs sur une échelle divergente commune. Comparer les mêmes profils en coupe à l’appui, au pic et au retour. Vérifier la réprojection sur des silhouettes synthétiques connues avant toute interprétation mécanique.

## Contrôles contre les faux bons résultats

**Erreur relative.** La [formule 2 de Chen](https://pmc.ncbi.nlm.nih.gov/articles/PMC11779907/#Equ2) place les barres de valeur absolue autour de la moyenne des écarts relatifs signés. Les erreurs peuvent se compenser. Pour deux déplacements expérimentaux de 10 et 10 mm et une simulation de 8 et 12 mm, cette lecture donne 0 % malgré une MAE de 2 mm. La division devient indéfinie à zéro. Garder les chiffres publiés comme références de leur protocole, sans présumer du code des auteurs. Pour une comparaison entre régions, publier d’abord MAE et RMSE dans les unités originales. Ajouter éventuellement 100 × MAE / amplitude crête à crête observée du résidu au rig seulement si l’amplitude dépasse le bruit de répétition. Signaler sinon une valeur indisponible.

**Répétabilité et justesse.** Hui rapporte un coefficient de variation de 0,09 à 4,15 % sur le mannequin. C’est la répétabilité de l’appareil. Vérifier séparément le biais par rapport à la personne. Dans MULTIS, les écarts absolus relatifs de compliance rapportés en moyenne atteignent 29,7 % par site et 25,4 % pour le modèle regroupé. Commencer par un modèle commun et ne retenir la spécialisation par région que si elle améliore les gestes réservés.

**Contrôles négatifs avant identification.**

| Essai | Défaut recherché | Décision |
|---|---|---|
| Caméra mobile, proxy rigide | Mouvement artificiel après recalage | Corriger la caméra avant de modifier la matière |
| Rotation rigide sans déformation | Confusion entre point de silhouette et point matériel | Vérifier le contour reprojeté, sans suivre son indice comme un marqueur |
| Même pose, deux reconstructions de forme | Absorption du mouvement par la morphologie | Figer une forme par sujet et quantifier la sensibilité |
| Segment occulté ou hors champ | Interpolation prise pour une observation | Marquer absent, publier la couverture, comparer sur support commun |
| Repère d’appui déplacé artificiellement | Retard commun imputé à plusieurs tissus | Recalculer avec un second ensemble d’ancrages et publier l’écart |
| Paramètres différents, projections indiscernables | Ambiguïté profondeur, masse, raideur et attaches | Conserver une plage compatible, demander une seconde vue ou une charge connue pour lever l’ambiguïté |

Le premier pilote doit associer une articulation (épaule), une section déformable (abdomen), une zone d’appui (fessier) et une zone d’impact (mollet). Valider d’abord les distances projetées sans optimisation mécanique. Ajouter ensuite le mouvement simulé et tester sur des gestes distincts. Découper par prise et par sujet avant tout réglage pour éviter qu’une foulée voisine serve de validation.
