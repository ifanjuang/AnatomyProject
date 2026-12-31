# Atelier 3D — décisions d’interface

Cette note décrit la refonte issue de la maquette V2. La maquette illustre le parcours avec des images fixes. Le premier jalon dans le viewer Unreal Engine 5 est la comparaison sur poste de travail avec un rendu réel.

## Parcours

| Écran | Action principale |
|---|---|
| **Photos** | Choisir la photo principale. Affecter d’autres vues à la tête, au corps ou au contrôle. Une photo de contrôle est réservée à l’évaluation et exclue de l’ajustement, du réglage des paramètres et de la fabrication des textures. La focale et les réglages de couleur sont accessibles dans les options avancées. |
| **Résultat** | Vérifier la ressemblance dans une visionneuse commune aux panneaux **Visage**, **Corps** et **Peau**. Conserver la photo sélectionnée, le cadrage et le zoom entre panneaux. |
| **Export** | Choisir **Splats**, **Maillage** ou **Les deux**, puis une destination compatible. Afficher le contenu exact avant la confirmation. |

- **Visage**. Vérifier la forme en argile et les détails en rendu, notamment yeux, cils et sourcils. Présenter GNM et Pixel3DMM comme des choix comparables. Sur trois sujets testés en local, les écarts fournis diminuent avec GNM pour les yeux et le bas du visage, et augmentent pour la pointe et les ailes du nez. Les résultats pour la bouche et la silhouette varient par sujet. Le protocole commun et les données de référence restent à vérifier avant de recommander un moteur par défaut. [Contexte du prototype tête](9F_HEAD_SPLATS.md)
- **Corps**. La reconstruction du corps est facultative. Proposer un cadrage **Raccord au cou** de face et de profil pour examiner le volume, la jonction et la teinte. Le cadrage ciblé est une action explicite qui conserve un retour à la vue précédente.
- **Peau**. Afficher d’abord le rendu sur la tête et le corps disponibles. Sous **Voir les cartes**, présenter l’albédo, les normales, la rugosité, le spéculaire, les microdétails et la diffusion sous-cutanée (SSS), selon les cartes disponibles. Signaler les matériaux inférés et les approximations. Rendre consultable la provenance des zones observées, inférées, générées et inconnues. L’enrichissement multivue, la super-résolution et la complétion sont des options dont les sorties gardent leur provenance. [Contrat des atlas](../generation/sharp2/FIDELITY-ATLAS-ROADMAP.md)
- **Export**. Indiquer tête, corps, textures, rig, unités et fichiers effectivement produits. Le skinning et la destination MetaHuman sont facultatifs selon la qualification. Identifier la compatibilité des GS texturés avec le lecteur cible et la sortie RGB par splat lorsque c’est le format disponible.

## Comparaison A/B

A désigne la **Photo** et B le **Résultat 3D** dans la comparaison de référence. Les mêmes commandes servent à comparer deux moteurs ou deux versions, avec des libellés explicites pour chaque source.

| Disposition | Comportement |
|---|---|
| **Côte à côte** | Vue initiale avec les deux images complètes au même cadrage. |
| **Rideau vertical** | Séparateur vertical déplaçable. A à gauche, B à droite. |
| **Rideau horizontal** | Séparateur horizontal déplaçable. A en haut, B en bas. |
| **Superposition** | B sur A avec une opacité réglable de 0 à 100 %. |
| **A seule** / **B seule** | Chaque source occupe toute la visionneuse et la bascule conserve le cadrage. |

Synchroniser zoom et déplacement pour les vues appariées. Conserver le mode et la position du rideau ou l’opacité quand on passe d’un panneau à l’autre. En comparaison photo/3D, utiliser la caméra de la photo sélectionnée avec sa focale, sa pose et ses transformations d’orientation et de recadrage. Afficher **Alignement estimé** lorsque la pose ou la calibration est estimée. Si les données nécessaires manquent, afficher les vues côte à côte et expliquer l’indisponibilité des modes qui demandent un alignement. La perspective de la photo reste la référence de ces modes. L’orbite libre sert à inspecter la 3D.

## Rendu de la 3D

La disposition A/B et le rendu 3D sont deux commandes indépendantes. Par exemple, le rideau peut rester en place au niveau du cou pendant le passage d’Unlit à PBR.

| Mode | Usage |
|---|---|
| **Photo · Unlit** | Mode de référence pour une comparaison photo/3D. Affiche la couleur photographique avec l’éclairage déjà capturé. Les lumières de la scène n’agissent pas sur le rendu. Respecter les couleurs, l’alpha et les harmoniques sphériques disponibles sur la sortie GS. |
| **Matériaux · PBR** | Rééclairage pour examiner la peau, les yeux et le raccord tête-corps lorsque les matériaux sont disponibles. |
| **Argile** | Matériau neutre et lumière contrôlée pour juger la forme. |
| **Arêtes** | Affichage du maillage lorsqu’il est disponible. |

**Voir l’albédo** affiche la carte seule. L’albédo est une estimation de la couleur propre du matériau. Le RGB photographique utilisé en Unlit contient les ombres et reflets de la capture. [Politique de rendu UE](../projects/Splatviewer_UE/RenderingPolicy.md)

## Recalcul et versions

Les réglages d’affichage répondent immédiatement. Un recalcul produit une version candidate et laisse consultable le résultat courant. Le client voit l’avancement et peut ensuite comparer et retenir l’une des versions. Un recalcul du corps réutilise la tête déjà validée et reconstruit le raccord selon les dépendances du résultat. Un échec conserve la version affichée et indique quelle étape a échoué.

## Premier jalon dans le viewer UE5

Réutiliser le chargement d’assets et de frames du viewer desktop et son rendu Unlit. Commencer par une paire photo et asset explicitement appariés par leur caméra et leur révision. Mettre la comparaison dans la visionneuse, avec le même cadrage pour tous les modes et indépendamment des traitements de préparation. Vérifier dans l’éditeur UE5.9 puis dans un build Windows. [Viewer UE5](../projects/Splatviewer_UE/README.md)

- Sur une photo de contrôle, vérifier que les deux rideaux se déplacent dans le bon sens et que les extrêmes d’opacité correspondent à A et B.
- Vérifier le cadrage après changement de mode, de panneau et de taille de fenêtre, y compris sur portable. Comparer les modes 3D disponibles au même angle.
- Vérifier qu’une caméra estimée est signalée et qu’une paire sans caméra exploitable ouvre le côte à côte.
- Sur un asset avec corps, mettre en évidence le raccord au cou avec un cadrage identique entre versions et vérifier le contenu annoncé à l’export.

Le code de l’atelier local est dans [tools/atelier_3d](../tools/atelier_3d/README.md).

## Contrat commun de sélection

Un clic simple remplace la sélection. Comparer ajoute explicitement B. Quitter la comparaison restaure A et sa caméra. La visibilité dans la scène, l’activation d’un modificateur et le verrouillage d’un objet restent indépendants de la sélection.

| Sélection | Actions candidates à droite | Condition de présentation |
|---|---|---|
| Aucune | Workspace | Créer ou ouvrir sans imposer une source |
| Photo, vidéo ou variation | Définition, Modifier, Analyser, Générer | Filtrer par format accepté. Générer reste à droite. |
| Analyse ou test | Infos, Utiliser, Exporter | Utiliser liste les consommateurs compatibles |
| Mesh | Infos, Fix, Détails, Matériaux, Convertir, Exporter | Distinguer tête principale, pièce et version finale |
| GS ou nuage de points | Infos, Fix, Convertir, Exporter | Vérifier le type réel, même si les deux fichiers portent l’extension PLY |
| Carte | Infos, Modifier, Exporter | Identifier matériau, canal et UV |
| Deux objets | Comparer, Aligner, Mix, Adapt | Vérifier la paire et le sens A vers B |
| Plusieurs objets | Assembler, Exporter | Proposition sous réserve d’une méthode disponible |

Masquer une action non implémentée. Pour une action compatible temporairement bloquée, afficher la cause et le moyen de la débloquer. Le serveur revalide les conditions au lancement. Aucun onglet vide ni bouton qui ouvre seulement une explication.
