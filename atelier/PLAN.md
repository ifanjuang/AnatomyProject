# Atelier desktop — plan de corrections et propositions

Cette proposition compare [la maquette compacte](https://github.com/ifanjuang/AnatomyProject/blob/58990ed/docs/maquettes/atelier-compact.html) au code de `dd07d71`. Les constats portent sur le code. Les essais Windows, GPU et UE5 restent à effectuer.

Les six chantiers peuvent avancer en parallèle. Chaque PR de réalisation peut citer les identifiants concernés, joindre le résultat du test et cocher uniquement les comportements vérifiés. **Correction** désigne un écart au parcours convenu. **Proposition** désigne une extension à évaluer.

## État de départ

| Code inspecté | Acquis à conserver | Écart visible |
|---|---|---|
| [Bibliothèque](src/library.tsx) | Icônes, couleurs moteur, filiation | Les générations sont dans l’arbre des photos. Les fichiers sont derrière un groupe supplémentaire. |
| [Sélection et import](src/main.tsx) | Dépôt multiple, copie numérotée, lecture vidéo | Deux choix en cas de doublon. La vidéo ne reçoit que Définition. |
| [Outils locaux](server.py) et [formulaires](src/Native.tsx) | Recadrage centré, Lanczos ×2, contours, test de focale, presets moteur | Ces outils ne couvrent pas le catalogue d’analyses ni la gestion de presets personnels. |
| [Fix](src/Fix.tsx) et [adaptateurs](native.py) | Transformations, déformations, corrections de tête et de splats | Un pivot anatomique ne garantit pas un alignement automatique. Vérifier chaque méthode sur ses sorties admissibles. |
| [Actions 3D](src/main.tsx) | Comparaison, conversion de tête, remplacement et restauration de cartes | Mix renvoie à la comparaison. Adapt manque dans les onglets. La coloration A/B exclut les GS. |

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

## Interface et bibliothèque

- [ ] **UI-1 · Correction** — Rétablir Inputs en haut et Générations en bas, avec séparateur réglable et défilements indépendants. Le parent ouvre la source. Placer les variations dessous et les tests dans Analyses, sans entrée Original ni catégories portrait ou profil.
- [ ] **UI-2 · Correction** — Déplier une génération en une liste directe de meshes, cartes et autres assets. Garder la miniature sur la génération, une icône par type, le nom moteur accessible et une bordure gauche de 4 px. Conserver les versions et modificateurs accessibles dans les paramètres.
- [ ] **UI-3 · Proposition** — Mutualiser lignes, onglets, champs, styles compacts à angles droits et focus clavier. Ajouter recherche, favoris, notes et navigation source ↔ résultats, y compris les résultats multisources.

**Vérification** — Avec deux photos, une vidéo et une génération comportant deux meshes et trois cartes, ouvrir les cinq fichiers en un seul dépliage. Changer de source sans perdre la position de la liste basse. Vérifier au clavier et sans se fier aux couleurs.

## Workspace et provenance

- [ ] **WS-1 · Correction** — Conserver Input, Output et Exports. Copier chaque source dans Input/nom/. En cas de collision offrir Charger, Renommer, Remplacer et Annuler. Remplacer crée une révision et conserve le RGB précédent. Si le dossier existe hors index, proposer une vérification avant rattachement.
- [ ] **WS-2 · Correction** — Ranger variations, analyses et tests sous la source dans Analyse, avec référence au parent exact. Conserver dans la sortie les réglages, versions moteur et modèle, focale, seed si disponible et statut observé, inféré ou généré. Prévoir un manifeste associé si le format refuse ces métadonnées.
- [ ] **WS-3 · Proposition** — Relier chaque résultat aux révisions consommées. Signaler les descendants obsolètes et proposer leur recalcul ciblé. Préserver les versions autonomes. Prévoir archivage, migration, relocalisation et suppression avec inventaire des dépendances.

**Vérification** — Importer deux fichiers homonymes, essayer les quatre choix puis rouvrir le projet. Un remplacement conserve les anciens octets et les exports. Changer la focale ne périme que les calculs qui en dépendent.

## Moteurs, analyses et presets

- [ ] **MO-1 · Correction** — Inventorier par adaptateur les entrées, sorties, paramètres, bornes, valeurs par défaut, presets, modèles requis et incompatibilités depuis les scripts réels. Partager cette description entre FastAPI, React, documentation et tests. Distinguer moteur absent, modèle absent et fonction non prise en charge.
- [ ] **MO-2 · Correction** — Permettre le recadrage libre et les chaînes compatibles. Vérifier séparément agrandissement IA, détourage, vidéo et 360°. Afficher l’ordre et la cause d’un refus avant exécution. Ne pas présenter Lanczos comme une inférence IA.
- [ ] **MO-3 · Correction** — Pour chaque moteur, cocher plusieurs analyses, ouvrir les réglages par type et lancer la sélection sur la source ou sa variation. Toute modification passe en Personnalisé. Enregistrer sous un nom et supprimer uniquement les presets utilisateur.
- [ ] **MO-4 · Proposition** — Réutiliser profondeur, normales, masques et repères après contrôle de la révision, du cadrage, de la caméra, des unités et des conventions. Indiquer pourquoi une carte ne convient pas.

**Vérification** — Sur une variation, lancer deux analyses compatibles. Recharger le preset personnel après redémarrage, comparer les arguments transmis au script et vérifier qu’une carte d’un autre cadrage est refusée.

## Traitements 3D

- [ ] **3D-1 · Correction** — Réunir position, rotation, échelle XYZ et déformations dans Fix. Distinguer centrage, orientation, échelle et auto global. Exiger une référence pour l’échelle et des repères fiables pour l’orientation. Permettre la remise à zéro par groupe.
- [ ] **3D-2 · Correction** — Séparer fix moteur, topologie, zones anatomiques et splats. Indiquer les zones sur l’objet ou par libellé. Réserver à Détails les yeux, cils, poils, cheveux, raccords et expressions réellement disponibles. Conserver la pile, ses influences et l’ordre autorisé.
- [ ] **3D-3 · Correction** — Réserver Mix et Adapt aux paires admissibles. Mix combine des caractéristiques. Adapt ajuste une structure cible à une forme source. Inverser A/B recalcule les possibilités. Vérifier identité et correspondances avant toute fusion. Créer une génération indépendante liée aux deux sources.
- [ ] **3D-4 · Correction** — Documenter pour chaque conversion la prise en charge du mesh, des pièces, cartes, normales, poids, rig et expressions. Préserver les conventions UV0 photo, UV1 anatomique et UV2 atlas. Annoncer les pertes avant calcul. Vérifier GS vers mesh séparément.
- [ ] **3D-5 · Proposition** — Compléter le remplacement et la restauration des cartes par l’édition externe configurable, le rechargement contrôlé et l’affichage du canal, de la résolution et de l’espace colorimétrique.

**Vérification** — Essayer tête, pièce, version, GS et nuage. Tester une paire admise et son inverse, puis une identité non vérifiée. Après conversion contrôler les UV et les cartes sur le mesh exporté. Désactiver un fix doit restituer l’état antérieur ou signaler les dépendances à recalculer.

## Viewer

- [ ] **VU-1 · Correction** — Garder Three.js par défaut et UE5 sur demande. Centraliser caméra, vues, projection, grille, repères et inspection dans le viewer. Comparer en superposition bleu/rouge si possible, sinon proposer une vue côte à côte explicite.
- [ ] **VU-2 · Proposition** — Synchroniser les caméras, ajouter avant/après, balayage, coupe et mesures. Réserver la carte de distances aux objets recalés dans les mêmes unités.
- [ ] **VU-3 · Proposition** — Décrire une scène portable avec assets, unités, transformations, caméra et visibilité. Réutiliser cette description pour le viewer VR existant. VR, Chaos Flesh et Newton restent hors du périmètre de réalisation de cette PR.

**Vérification** — Comparer deux meshes puis un mesh et un GS. Masquer un objet sans modifier la pile. Changer de vue puis restaurer la caméra sans relancer de génération.

## Infrastructure, diagnostic et automatisation

- [ ] **INF-1 · Proposition** — Afficher les tâches en attente, en cours, annulées ou échouées. Distinguer retirer le suivi et arrêter le worker. Restaurer le suivi après reconnexion sans soumettre deux fois le calcul.
- [ ] **INF-2 · Proposition** — Mesurer la VRAM avant et après suspension du rendu et libération des ressources. Restaurer la scène après calcul ou erreur. Valider sur poste GPU avant toute annonce de gain.
- [ ] **INF-3 · Proposition** — Regrouper dans Paramètres les chemins configurables, modèles, interpréteurs, tests moteur, éditeurs, cache et journal. Fournir un diagnostic expurgé des données personnelles.
- [ ] **INF-4 · Proposition** — Documenter les capacités et erreurs dans l’API. Permettre au futur MCP de consulter une recette et de proposer un fix. Séparer proposition, validation et exécution explicite.

**Vérification** — Simuler une coupure, un modèle absent et une annulation. Contrôler le nombre de tâches, l’état des fichiers, le retour du viewer et l’absence de secrets dans le rapport.

## Suivi des réalisations

Pour chaque moteur et méthode, consigner dans la PR associée la version du script, les types testés, les prérequis, les sorties et les pertes observées. Identifier séparément ce qui est confirmé sur CPU, vérifié sur poste cible, incompatible ou encore inconnu. Utiliser des données synthétiques pour les tests publiés.
