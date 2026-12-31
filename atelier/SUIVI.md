# Atelier · audit consolidé et suivi des chantiers parallèles

État de départ au commit 58990ed. Les cases indiquent la portée vérifiée et ne définissent aucun ordre. Pour fermer une case, joindre un test reproductible, le contrat modifié et les limites matérielles. Les nombres de moteurs et de presets de la maquette ne prouvent pas leur disponibilité dans React.

## Interface unique et migration

- [x] Retirer la maquette, les pages Atelier, focale et aperçu rig et le lien Atelier avancé. Rediriger les entrées web du worker vers React. Conserver les scripts, le rendu des tests oculaires et la visionneuse des exports.
- [ ] Vérifier ui.bat sur Windows depuis un chemin avec espaces, tester démarrage lent, modèle absent, port occupé, fermeture et redémarrage sans worker orphelin.
- [ ] Reprendre les commandes retirées via les contrats Python. Comparer les parcours à la référence Git 58990ed, notamment corps Anny/GNM, contrôle focale, analyse, expressions, corrections, coiffure, file et export. Signaler toute fonction indisponible.
- [ ] Conserver deux listes à gauche, actions à droite, centre dédié au rendu. Icônes par type, bordure moteur 4 px, nom, miniature et états distincts de sélection, visibilité et participation au calcul.
- [ ] Afficher les assets à plat sous chaque génération. Pour les inputs, parent = source, variations analysables, tests sous Analyses. Ne pas imposer de rôles portrait/profil.
- [x] Colonne droite en onglets. Tête : Génération, Inspect, Fix, Détails, Matériaux, Mix, Convert, Export. Génération ne montre que le moteur qui a fait l’objet ; les moteurs au choix sont des menus repliés sur la photo. Splats et points : Génération, Inspect, Fix, Export. Photo : Définition, Modifier, Analyser, Générer. Mix de deux maillages : comparaison seulement, calcul non raccordé.
- [ ] Onglets contextuels sans doublons pour zéro, une ou deux sélections. Vérifier clavier, DPI 4K, panneaux réduits, navigation sans souris, focus après changement et raccourcis personnalisables.
- [ ] Remplacer les dialogues navigateur, ajouter annulation/rétablissement, recherche Ctrl+K, favoris, FR/EN, fenêtres détachables et mémorisation multi-écrans.
- [ ] Distinguer réglages globaux, workspace et asset. Couvrir unités, viewers, calcul, cache, éditeurs, chemins, profils import/export, diagnostic, confidentialité et permissions.

## Moteurs et paramètres

- [x] Sortie brute : une génération n’applique aucun fix. Un fix se lance depuis l’onglet Fix, refait un résultat séparé et se range sous la génération de base, jamais modifiée. Réglages effectifs enregistrés avec chaque résultat. Tests : `test_fix_goes_under_its_base`, `test_sortie_brute.py`.
- [x] Fix isolés, comme des modificateurs : plusieurs fix cochés donnent un calcul chacun, seul face à la base, à la suite (file gardée sur disque dans `.queue.json`). Ensuite chaque fix s’active ou se coupe dans l’onglet Fix sans recalcul : la vue additionne les écarts de points et de pixels avec la base. Aucun fichier modifié. Tests `test_fix_isoles_activables_et_retrait` et `mods.test.ts`.
- [x] Onglet Fix en deux blocs : pile des fix calculés (interrupteur, force 0 à 150 %, calcul en cours, attente), puis fix à ajouter avec durée estimée. Colonne gauche rangée par photo : tête de base, puis Fix, Versions finales et Fichiers.
- [x] Zones vides remplies par FlexAvatar ou FaceLift : l’autre tête est créée d’abord si elle manque, puis reprise. Un seul remplissage actif à la fois, il recouvre les autres fix. `tete/remplir_texture.py`, tests `test_remplissage.py` et `test_remplissage_force_et_version`.
- [x] Version finale : le maillage affiché, fix et forces compris, enregistré en un GLB sous la base.
- [x] Détails : cheveux de la photo ou de la bibliothèque (couleur, clarté, saturation, longueur, frisottis en direct, export Alembic), iris, cils, sourcils, paupières. Rangés comme des fix, une seule coiffure et un seul iris actifs. `tete/details_tete.py`, tests `test_details_cheveux_et_iris`, `test_details_tete.py`, `hair.test.ts`.
- [x] Matériaux : cartes et finesse de la peau, à part des Détails.
- [x] Racines des mèches reposées sur la peau après le calage du contour (`replanter` dans `tete/meches3d.py`, test `test_meches_racines.py`). Les têtes déjà coiffées gardent l’ancienne pose jusqu’au prochain calcul.
- [x] Fix proposés seulement s’ils agissent : selon le moteur, et avec une seule photo (`native.fits`).
- [x] Fix séparés en deux sections : ceux de la topologie (tête en maillage, ou splats de n’importe quel moteur) et ceux du moteur, refaits depuis la photo. `tete/fix_tete.py`, tests `test_fix_par_topologie` et `test_fix_tete.py`.
- [x] Tête : ajout de forme du crâne, relief Sapiens2, balance des blancs, teinte des lèvres, peau de la photo, peau de FlexAvatar, détail Kandinsky. Splats : côtés et arrière pris sur FaceLift ou FlexAvatar, visage pris sur Sapiens2 ou SHARP, netteté. Un fix de splats remplace la base à l’affichage, un seul actif.
- [x] Juge commun : relief, contour, identité locale et surface abîmée ajoutés au banc sur photo cachée ; visage lu à l’envers ou devant un décor lointain corrigé, tête mal posée non notée. `tete/banc_relief.py`, tests `test_banc.py`, limites dans `docs/BANC.md`.
- [x] Test de ressemblance (Inspect, sur une photo) : têtes notées sur plusieurs photos cachées, avec têtes d’une autre personne en contrôle ; planche et tableau dans l’espace de travail. Juge corrigé : tête notée à l’envers, visage cherché autour du décor. `tete/banc_test.py`, tests `test_banc_test.py`.
- [x] Joues déchirées des têtes Sapiens2 à une photo : « Complete the head » essayé sur cinq personnes, peau manquante de 8 à 9 % ramenée sous 1 % sur les plus touchées, ressemblance presque gardée. FaceLift posé trop petit quand des repères tombent sur l’arrière de la tête : corrigé (`facelift_tete.py`). Reste une tête à 8 %.
- [ ] Juge commun : visible dans la page React, et essayé sur plus de deux personnes.
- [ ] Compléter des splats par un autre moteur demande une photo de face : de profil, les deux têtes ne se superposent pas et le fix s’arrête en le disant. MATCH écarté pour ce fix avec une seule photo : taches sombres derrière la tête.
- [x] Splats affichés sur 16 bits par couleur : sur 8 bits, les arrondis de centaines de points presque transparents viraient au vert et au rose.
- [x] Serveur MCP limité aux fix, avec labo pour en écrire de nouveaux : `mcp_server.py`, `FIX_PAR_IA.md`. Splats seulement ; bouton « Not fixed » et maillages à venir.
- [x] Fix « Whole face depth » : le relief Sapiens2 étiré est ramené à la tête ajustée ; refusé quand il est déjà juste. Même correction avant « Face from Sapiens2 » et dans les calques du Mix.
- [x] Moteur Sapiens2 : la focale devinée par Sapiens2 est lue dans ses points, éloigner le visage n’étire plus son relief. « Whole face depth » reste pour les anciennes générations et les restes.
- [x] Fix « Face depth measured on other photos » : visage trop plat de profil, corrigé d’après une ou plusieurs autres photos (repères et bord du profil). Part toujours de la sortie brute ; « Complete the head » reprend cette mesure à la place de son estimation, jamais en plus. Refusé si les photos ne sont pas assez tournées, ne correspondent pas ou se contredisent. Cinq sujets, 105 essais sur photo cachée : aucun moins bon en position des repères. La note ArcFace baisse de 0,00 à 0,03 en moyenne, à surveiller. Pas essayé dans l’interface avec le serveur réel.
- [x] Agrandir une photo (Modify) : FIBO 2, FLUX 3 Klein, Ideogram 4.6, 4xFaceUpDAT ou Kandinsky, avec consignes couleur, lumière, détail et texte libre pour les modèles qui les suivent. Comparés à de vraies photos réduites : SeedVR2 s’éloigne le plus du visage, il est réservé aux orbites, à demi-force : à pleine force, cils et taches sont exagérés et le détail suit moins bien le mouvement. Tuiles et raccords faits dans `tete/agrandir.py`, tests `test_agrandir.py`.
- [ ] Ideogram 4.6 : poids absents du poste d’essai, jamais lancé.
- [x] Orbite : trois styles de caméra, chacun avec son LoRA et sa consigne, dont un avec une vraie photo de dos ; mode turbo à 4 étapes.
- [x] Orbit 360 : splats affinés sur tout le tour (`tete/entraine_tour.py`, gsplat), personne seule, vraie photo prioritaire. Une image sur huit gardée de côté ; résultat rendu seulement s’il y fait mieux. Au choix, coupé au départ.
- [x] Orbit 360 : photos de côté placées à leur angle mesuré, dos au choix par contour inversé ; un tour où un visage apparaît au dos est refusé. Écran pas encore essayé à la main.
- [ ] Tours en hauteur (`tete/tours_hauteur.py`) : essai réussi à ±30° sur un sujet, pas dans l’écran. Voir `docs/REPRISE.md`.
- [ ] Tour sans décor : les personnes collées au sujet restent dans l’image.
- [ ] Peau des côtés prise sur la vraie photo de profil : essai concluant sur deux personnes, faible sur une photo de face surexposée ; pas encore un fix.
- [x] Section « Transform » avant « Fix » : position, rotation, échelle, trapèze, cisaillement, torsion (nouvelle) et courbure présentés de la même façon, avec une remise à zéro par réglage. Un réglage non appliqué est gardé en changeant d’onglet. Essayé sur des splats ; torsion pas encore vue sur un maillage.
- [x] Fix « Straighten face depth » : axe du visage et lignes des yeux, du nez, de la bouche ; retire l’inclinaison et la torsion d’ensemble au-delà de l’asymétrie naturelle. L’avant-arrière n’est pas corrigé : une seule photo ne le distingue pas d’une tête penchée.
- [x] Moteur WorldMirror 3 (nuage de points, plusieurs photos). La personne doit rester immobile : c’est la caméra qui tourne.
- [ ] Cheveux et iris ne suivent pas encore la conversion MHR ou MetaHuman. L’épaisseur des mèches ne se voit que dans Unreal. L’iris automatique demande des yeux nets sur la photo.
- [ ] Remplissage : seule la couleur est remplie, pas la normale ni la rugosité. Mesurer sur photos nettes multi-angles avec une photo cachée. La conversion MHR ou MetaHuman part encore de la tête de calcul, sans ce remplissage.
- [ ] La somme des fix est une approximation quand deux fix touchent la même zone ; mesurer l’écart avec « Recalculer avec les fix actifs ». Un splat change de nombre de points : ses fix restent des versions séparées.
- [ ] La file avance quand l’interface est ouverte ; page fermée, elle attend.
- [x] Retirer une génération du workspace et la remettre. Les fichiers restent sur le disque.
- [x] Mèches, grain et pores sortis de la génération : à la demande aussi. Barre du haut : journal refermable, moteurs relus automatiquement, anciens calculs repliés sous les générations.
- [x] Transformation en direct (position, rotation, échelle par axe). Sur un splat, Appliquer crée un fichier modifié rangé sous l’original, jamais écrasé. Test du calcul : `node --test splat.test.ts`.
- [ ] Même chose pour un maillage : aujourd’hui Appliquer ne change que sa place dans la scène.
- [x] Déformation du visage en direct : trapèze, cisaillement, courbure autour de l’axe menton-front et de la ligne des pupilles (`tete/axe_visage.py`, `src/warp.ts`, `src/deform.ts`, tests `warp.test.ts` et `test_deformation_autour_du_visage`). Splat : Appliquer crée un fichier sous l’original. Tête : réglage gardé, écrit dans la version finale, cheveux compris.
- [ ] La déformation ne suit pas la conversion MHR ou MetaHuman. Visage non reconnu (profil) : pivot pris au centre de l’objet, signalé.
- [ ] Mesurer l’apport de chaque fix un par un face à la sortie brute, sur plusieurs sujets, puis décider lesquels garder.

- [x] Corriger le rejet des sorties /nuages/{sujet}/{moteur}.splat. Tester une scène externe seule et refuser les routes d’un autre sujet.
- [x] Transmettre texture, peau, super-résolution et corrections mono-photo exposées pour GNM et Pixel3DMM. Tester absent, faux, vrai, auto et valeur invalide avant envoi. Validation du contrat HTTP uniquement.
- [ ] Générer les fiches depuis le registre et les scripts. Comparer pour chaque clé type, bornes, valeur initiale, aide, dépendances, preset puis charge réellement reçue. Tester les 35 fiches historiques, 206 paramètres et 38 presets puis compter dynamiquement.
- [ ] Gérer Custom, sauvegarde nommée, suppression des seuls presets utilisateur et migration des presets après changement du moteur.
- [ ] Vérifier chaque prérequis par opération. Hybride exige un mesh texturé, netteté et conversion de GS exigent une source reconnue, Mix et Adapt deux rôles compatibles. Refuser les combinaisons invalides côté API.
- [ ] Inspecter en-tête et attributs PLY pour distinguer points, splats et maillage. Vérifier masques, cheveux, GLB multiples, images et vidéos seules. Lister les fichiers écartés avec la raison.
- [ ] Inventorier installation, commit, poids, licence, Python, CUDA, Torch, extensions, VRAM, disque et dernier autotest. Isoler l’absence de FLAME_masks.zip au lieu de bloquer tous les moteurs.

## Workspace, intégrité et reproductibilité

- [ ] Unifier Input, Output, Exports avec les dossiers natifs. Identifiants durables, chemins relatifs, manifeste par génération, index SQLite reconstructible à évaluer, cache et logs séparés.
- [ ] Relier chaque asset à ses sources versionnées, moteur, paramètres effectifs, caméra, transformations, dépendances, UV et fichiers. Vérifier portabilité après déplacement sans serveur d’origine.
- [ ] Dépôt multiple et conflits par fichier. Proposer charger, renommer ou remplacer avec confirmation et conservation des références. Tester Unicode, chemins longs et médias invalides.
- [ ] Écriture atomique, verrou entre processus, récupération après crash, migrations de schéma, relocalisation des absents, sauvegarde et restauration après disque plein.
- [ ] Versions légères, branches, notes, référence, historique, déduplication et nettoyage des seuls fichiers sans référence. Mesurer l’espace avec des textures 8K et plusieurs générations GS.
- [ ] Graphe de dépendances et cache. Rotation locale sans calcul moteur, rugosité limitée au matériau, crop et caméra invalidant les analyses concernées. Marquer les résultats obsolètes et conserver leur consultation.
- [ ] Tracer par zone les données observées, mesurées, reconstruites, inférées, générées, transférées et manuelles. Afficher couverture et confiance sans présenter une estimation comme une mesure.

## Calibration, géométrie et comparaison

- [ ] Import multi-photo avec sujet commun vérifié, photo principale et focale individuelle EXIF, estimée ou manuelle. Conserver capteur, distorsion, paramètres intrinsèques et extrinsèques, résolution et point principal après crop décentré.
- [ ] Définir les conventions internes et adaptateurs. Évaluer mètres, Y haut, main droite, quaternion interne, Euler XYZ en degrés dans l’UI. Vérifier par aller-retour vers UE5, sans inverser normales et échelle.
- [ ] Landmarks 2D/3D versionnés, réparables à la main. Auto position, rotation, échelle uniforme et global avec pivot, axes verrouillés et confiance. Tester asymétrie, occlusion, repères dégénérés et absence de référence métrique.
- [ ] Zones communes entre analyse, Fix, matériaux, détails, physique et export. Transférer les masques par correspondance validée. Sélection par clic, pinceau, matériau, composant, miroir, union, différence, inversion et contours progressifs.
- [ ] Pile non destructive de corrections activables. Séparer forme neutre, correction, expression, pose et simulation. Vérifier yeux, cheveux, poils, cils et cou après raccord.
- [ ] Comparaison A/B bleu et rouge y compris GS, opacité, split, alternance, silhouette, coupe, distance, carte thermique et reprojection photo. Distinguer avant/après recalage. Unités métriques seulement si calibrées.

## Topologie, maps et export

- [ ] Distinguer remeshing, conversion de format, extraction GS, transfert de forme, de rig et de textures. MHR requiert LOD0 et rig, MetaHuman un FBX. Tester prérequis et échec sans perte de la cible précédente.
- [ ] Choisir explicitement la version utilisée pour conversion, Mix, Adapt, export et UE5. Aujourd’hui le calcul natif ignore poses et cartes locales. Tester albedo remplacée et rotation modifiée de bout en bout.
- [ ] Lier carte, mesh, matériau, canal et UV. Préserver UV0 photo, UV1 anatomique et UV2 atlas. Vérifier qu’une carte peau ne touche ni yeux ni vêtements.
- [ ] Définir sRGB ou linéaire, normales DirectX/OpenGL, rugosité/brillance, spéculaire, displacement et amplitude, cavity, épaisseur, SSS, clearcoat, direction et masques MetaHuman. Tester PNG 16 bits, TIFF et EXR sans perte silencieuse.
- [ ] Éditeur choisi dans Settings, copie de travail, détection des sauvegardes par renommage, validation dimensions et canaux, aperçu, accepter ou annuler. Vérifier retour à chaque version.
- [ ] Rapporter après conversion les morphs, poids, os, contraintes, attaches et animations conservés, perdus ou à reconstruire. Tester export neutre et posé.
- [ ] Matrice import/export GLB, OBJ, FBX, PLY, SPLAT, SPZ, Alembic, EXR, NPZ et JSON. Étudier USD pour scènes et variantes. Qualifier chaque format par réimport.

## Calculs, rendu et ressources

- [x] Suivi persistant d’une génération native, rattachement au workspace source et reprise sans duplication après réouverture. Test API sur worker simulé.
- [ ] Tâches persistantes par workspace et identifiant, file, dépendances, progression, annulation et reprise après coupure. Garder l’UI disponible pendant la conversion. Rattacher automatiquement le bon résultat après changement de workspace.
- [ ] Réserver la VRAM avant lancement, suspendre ou décharger les viewers, gérer workers et OOM, restaurer la scène. Mesurer mémoire avant et après répétitions et minimisation.
- [ ] Conserver renderer, géométrie et caméra lors des changements de matrices. Rendu à la demande au repos, en tenant compte du tri asynchrone des GS. Tester navigation prolongée et perte du contexte WebGL.
- [ ] Prévisualisation LOD, textures réduites, densité GS et cheveux réglable, SSS et physique simplifiés. Indiquer la simplification et exporter à résolution native.
- [ ] Three.js par défaut. UE5 externe seulement sur action explicite. Contrat versionné de chargement, caméra, matériaux, transformation, fermeture et retour d’erreur. Prévoir modes VR, GS, mesh, animation et Chaos Flesh sans recompilation de l’UI.
- [ ] Recettes versionnées et batch avec vérification des entrées, étapes optionnelles, interruption, reprise et approbation des actions irréversibles.

## Diagnostic, IA et validation

- [ ] Contrôle mesh des faces inversées, doublons, triangles dégénérés, bords, trous, intersections, composants et densité. Localiser chaque anomalie dans le viewer.
- [ ] Contrôler GS isolés, tailles, opacités, valeurs invalides et angles de vue. Contrôler UV, coutures, éclairage résiduel, résolutions et cartes manquantes. Tester sur défauts synthétiques connus.
- [ ] Corréler UI, API, worker, GPU, assets et moteur par identifiant de tâche. Enregistrer versions, durées et paramètres effectifs. Export de diagnostic expurgé de secrets, données biométriques et chemins personnels.
- [ ] Enrichir GET /assistant avec métriques, capacités réelles et raisons des refus. MCP éventuel sur les mêmes services. Séparer lecture, proposition, validation, aperçu et exécution autorisée sur nouvelle version.
- [ ] Vérifier fonctionnement hors ligne, consentement pour rendus de contrôle transmis, restrictions des modèles et absence de télémétrie implicite.
- [ ] Maintenir des tests de contrats, de parcours React, de non-régression visuelle, de performances GPU et de reprise. Documenter séparément tests CPU, simulations de serveur et exécutions Windows/GPU réelles.

## Reprise après stabilisation de l’UI React

- [ ] Adapter la base existante du viewer VR au contrat React. Inventorier ses commandes et tests, puis vérifier changement de scène, GS, mesh, animation et retour au bureau en conservant la sélection. Three.js reste la vue par défaut.
- [ ] Reprendre les recherches, décisions et premiers essais Chaos Flesh et Newton existants. Rejouer les cas de référence sur la même scène, comparer unités, stabilité, temps de calcul, mémoire et transfert des déformations. Conserver les résultats antérieurs et documenter les écarts avant de choisir l’intégration physique.

Pour évaluer la stabilité, rejouer sur Windows la création et réouverture d’un workspace, l’import, la génération, le chargement, la correction, la conversion et la récupération après erreur. Vérifier la persistance des références et la stabilité du contrat de scène.
