# Suivi consolidé

Liste unique des chantiers. État au 31 décembre 2026. Elle remplace `atelier/SUIVI.md`, `atelier/PLAN.md`, `docs/REPRISE.md` et les tableaux de lots physiques.

## Mode d'emploi

| Statut | Sens |
|---|---|
| **Intégré** | Code ou document sur `main` |
| **Partiel** | Une partie est faite ; le reste est listé |
| **À faire** | Rien de constaté sur `main` |
| **À essayer** | Code sur `main`, aucun essai réel versionné trouvé |
| **À vérifier** | Peut-être fait depuis la rédaction ; non contrôlé |
| **Proposé** | Idée non décidée |
| **Bloqué** | Dépend d'un élément extérieur |
| **Rejeté** | Écarté, avec la raison |

Pour clore une ligne : cocher ou changer le statut, et ajouter la preuve (PR, test, rapport) avec la limite matérielle. Un essai CPU ou simulé ne vaut pas essai GPU, Windows ou Unreal. Les photos, vidéos, noms et chemins personnels restent hors du dépôt.

Les statuts « À vérifier » et « À essayer » reposent sur les descriptions des PR et les documents, pas sur une relecture complète du code.

## 1. Prochaines actions

1. Essai de mesure sur PC, prises A et B (MES-1). Il débloque le calage physique.
2. Contrôles physiques qui ne demandent aucune donnée réelle (PHY-S1 à PHY-S4).
3. Tours à ±30° rejoués avec le script nettoyé (TOUR).
4. Décider du durcissement du workflow Gemini (DEP-4).

## 2. Atelier 3D

### Interface

### UI-0 · Interface unique React — **Partiel**

- [x] Retirer la maquette, les pages Atelier, focale et aperçu rig et le lien Atelier avancé. Rediriger les entrées web du worker vers React. Conserver les scripts, le rendu des tests oculaires et la visionneuse des exports.
- [x] Colonne droite en onglets. Tête : Génération, Inspect, Fix, Détails, Matériaux, Mix, Convert, Export. Génération ne montre que le moteur qui a fait l’objet ; les moteurs au choix sont des menus repliés sur la photo. Splats et points : Génération, Inspect, Fix, Export. Photo : Définition, Modifier, Analyser, Générer. Mix de deux maillages : comparaison seulement, calcul non raccordé.
- [ ] Vérifier ui.bat sur Windows depuis un chemin avec espaces, tester démarrage lent, modèle absent, port occupé, fermeture et redémarrage sans worker orphelin.
- [ ] Reprendre les commandes retirées via les contrats Python. Comparer les parcours à la référence Git 58990ed, notamment corps Anny/GNM, contrôle focale, analyse, expressions, corrections, coiffure, file et export. Signaler toute fonction indisponible.

### UI-1 · Inputs en haut, Générations en bas — **À vérifier**

Correction demandée : séparateur réglable, défilements indépendants ; le parent ouvre la source, variations dessous, tests sous Analyses, sans entrée « Original » ni catégories portrait ou profil.

- [ ] Conserver deux listes à gauche, actions à droite, centre dédié au rendu. Icônes par type, bordure moteur 4 px, nom, miniature et états distincts de sélection, visibilité et participation au calcul.

### UI-2 · Assets à plat sous chaque génération — **À vérifier**

Miniature sur la génération, une icône par type, nom du moteur accessible, bordure gauche 4 px, versions et modificateurs dans les paramètres.

- [ ] Afficher les assets à plat sous chaque génération. Pour les inputs, parent = source, variations analysables, tests sous Analyses. Ne pas imposer de rôles portrait/profil.

*Vérification :* avec deux photos, une vidéo et une génération (deux meshes, trois cartes), ouvrir les cinq fichiers en un dépliage ; changer de source sans perdre la position de la liste ; clavier ; sans les couleurs.

### UI-3 · Composants communs, clavier, réglages — **À faire**

Mutualiser lignes, onglets, champs et focus clavier ; recherche, favoris, notes, navigation source ↔ résultats (y compris multisources).

- [ ] Onglets contextuels sans doublons pour zéro, une ou deux sélections. Vérifier clavier, DPI 4K, panneaux réduits, navigation sans souris, focus après changement et raccourcis personnalisables.
- [ ] Remplacer les dialogues navigateur, ajouter annulation/rétablissement, recherche Ctrl+K, favoris, FR/EN, fenêtres détachables et mémorisation multi-écrans.
- [ ] Distinguer réglages globaux, workspace et asset. Couvrir unités, viewers, calcul, cache, éditeurs, chemins, profils import/export, diagnostic, confidentialité et permissions.
- [ ] À améliorer : Écran : bouton « Not fixed » et juge avant/après dans Fix ; maillages dans le labo de fix ; « Apply » sur un maillage ; autres formats d'export ; réglages GNM et Pixel3DMM manquants.

### Workspace et provenance

### WS-1 · Dossiers, import et conflits de noms — **À faire**

Copier chaque source dans `Input/nom/`. En cas de collision : Charger, Renommer, Remplacer (nouvelle révision, ancien RGB conservé), Annuler. Dossier présent hors index : vérifier avant rattachement.

- [ ] Unifier Input, Output, Exports avec les dossiers natifs. Identifiants durables, chemins relatifs, manifeste par génération, index SQLite reconstructible à évaluer, cache et logs séparés.
- [ ] Dépôt multiple et conflits par fichier. Proposer charger, renommer ou remplacer avec confirmation et conservation des références. Tester Unicode, chemins longs et médias invalides.

*Vérification :* deux fichiers homonymes, les quatre choix, puis réouverture ; anciens octets et exports conservés ; changer la focale ne périme que les calculs qui en dépendent.

### WS-2 · Provenance de chaque résultat — **À faire**

Ranger variations, analyses et tests sous la source avec le parent exact ; conserver réglages, versions moteur et modèle, focale, graine, statut observé, inféré ou généré ; manifeste associé si le format refuse ces données.

- [ ] Relier chaque asset à ses sources versionnées, moteur, paramètres effectifs, caméra, transformations, dépendances, UV et fichiers. Vérifier portabilité après déplacement sans serveur d’origine.
- [ ] Tracer par zone les données observées, mesurées, reconstruites, inférées, générées, transférées et manuelles. Afficher couverture et confiance sans présenter une estimation comme une mesure.

### WS-3 · Versions, dépendances, nettoyage — **Partiel**

Relier chaque résultat aux révisions consommées, signaler les descendants obsolètes, recalcul ciblé, archivage et suppression avec inventaire des dépendances.

- [x] Retirer une génération du workspace et la remettre. Les fichiers restent sur le disque.
- [ ] Écriture atomique, verrou entre processus, récupération après crash, migrations de schéma, relocalisation des absents, sauvegarde et restauration après disque plein.
- [ ] Versions légères, branches, notes, référence, historique, déduplication et nettoyage des seuls fichiers sans référence. Mesurer l’espace avec des textures 8K et plusieurs générations GS.
- [ ] Graphe de dépendances et cache. Rotation locale sans calcul moteur, rugosité limitée au matériau, crop et caméra invalidant les analyses concernées. Marquer les résultats obsolètes et conserver leur consultation.

### Moteurs, analyses et presets

### MO-1 · Inventaire des moteurs et prérequis — **Partiel**

Décrire par adaptateur entrées, sorties, paramètres, bornes, presets, modèles requis et incompatibilités depuis les scripts réels ; distinguer moteur absent, modèle absent, fonction non prise en charge.

- [x] Corriger le rejet des sorties /nuages/{sujet}/{moteur}.splat. Tester une scène externe seule et refuser les routes d’un autre sujet.
- [x] Transmettre texture, peau, super-résolution et corrections mono-photo exposées pour GNM et Pixel3DMM. Tester absent, faux, vrai, auto et valeur invalide avant envoi. Validation du contrat HTTP uniquement.
- [ ] Générer les fiches depuis le registre et les scripts. Comparer pour chaque clé type, bornes, valeur initiale, aide, dépendances, preset puis charge réellement reçue. Tester les 35 fiches historiques, 206 paramètres et 38 presets puis compter dynamiquement.
- [ ] Vérifier chaque prérequis par opération. Hybride exige un mesh texturé, netteté et conversion de GS exigent une source reconnue, Mix et Adapt deux rôles compatibles. Refuser les combinaisons invalides côté API.
- [ ] Inventorier installation, commit, poids, licence, Python, CUDA, Torch, extensions, VRAM, disque et dernier autotest. Isoler l’absence de FLAME_masks.zip au lieu de bloquer tous les moteurs.

### MO-2 · Recadrage, agrandissement, types de fichiers — **Partiel**

Recadrage libre et chaînes compatibles ; vérifier séparément agrandissement IA, détourage, vidéo et 360° ; ne pas présenter Lanczos comme une inférence IA.

- [x] Agrandir une photo (Modify) : FIBO 2, FLUX 3 Klein, Ideogram 4.6, 4xFaceUpDAT ou Kandinsky, avec consignes couleur, lumière, détail et texte libre pour les modèles qui les suivent. Comparés à de vraies photos réduites : SeedVR2 s’éloigne le plus du visage, il est réservé aux orbites, à demi-force : à pleine force, cils et taches sont exagérés et le détail suit moins bien le mouvement. Tuiles et raccords faits dans `tete/agrandir.py`, tests `test_agrandir.py`.
- [ ] Ideogram 4.6 : poids absents du poste d’essai, jamais lancé.
- [ ] Inspecter en-tête et attributs PLY pour distinguer points, splats et maillage. Vérifier masques, cheveux, GLB multiples, images et vidéos seules. Lister les fichiers écartés avec la raison.

### MO-3 · Presets — **À faire**

Plusieurs analyses par moteur ; toute modification passe en Personnalisé ; suppression des seuls presets utilisateur.

- [ ] Gérer Custom, sauvegarde nommée, suppression des seuls presets utilisateur et migration des presets après changement du moteur.

*Vérification :* sur une variation, deux analyses compatibles ; preset personnel rechargé après redémarrage, arguments transmis comparés ; carte d'un autre cadrage refusée.

### MO-4 · Réutiliser profondeur, normales, masques et repères — **Proposé**

Après contrôle de la révision, du cadrage, de la caméra, des unités et des conventions ; dire pourquoi une carte ne convient pas.


### Fix, détails, conversion

### 3D-1 · Transformations et déformations — **Partiel**

Position, rotation, échelle XYZ et déformations réunies ; échelle seulement avec une référence, orientation avec des repères fiables ; remise à zéro par groupe.

- [x] Section « Transform » avant « Fix » : position, rotation, échelle, trapèze, cisaillement, torsion (nouvelle) et courbure présentés de la même façon, avec une remise à zéro par réglage. Un réglage non appliqué est gardé en changeant d’onglet. Essayé sur des splats ; torsion pas encore vue sur un maillage.
- [x] Transformation en direct (position, rotation, échelle par axe). Sur un splat, Appliquer crée un fichier modifié rangé sous l’original, jamais écrasé. Test du calcul : `node --test splat.test.ts`.
- [ ] Même chose pour un maillage : aujourd’hui Appliquer ne change que sa place dans la scène.
- [x] Déformation du visage en direct : trapèze, cisaillement, courbure autour de l’axe menton-front et de la ligne des pupilles (`tete/axe_visage.py`, `src/warp.ts`, `src/deform.ts`, tests `warp.test.ts` et `test_deformation_autour_du_visage`). Splat : Appliquer crée un fichier sous l’original. Tête : réglage gardé, écrit dans la version finale, cheveux compris.
- [ ] La déformation ne suit pas la conversion MHR ou MetaHuman. Visage non reconnu (profil) : pivot pris au centre de l’objet, signalé.

### 3D-2 · Pile de fix — **Partiel**

Séparer fix moteur, topologie, zones anatomiques et splats ; indiquer les zones sur l'objet.

- [x] Sortie brute : une génération n’applique aucun fix. Un fix se lance depuis l’onglet Fix, refait un résultat séparé et se range sous la génération de base, jamais modifiée. Réglages effectifs enregistrés avec chaque résultat. Tests : `test_fix_goes_under_its_base`, `test_sortie_brute.py`.
- [x] Fix isolés, comme des modificateurs : plusieurs fix cochés donnent un calcul chacun, seul face à la base, à la suite (file gardée sur disque dans `.queue.json`). Ensuite chaque fix s’active ou se coupe dans l’onglet Fix sans recalcul : la vue additionne les écarts de points et de pixels avec la base. Aucun fichier modifié. Tests `test_fix_isoles_activables_et_retrait` et `mods.test.ts`.
- [x] Onglet Fix en deux blocs : pile des fix calculés (interrupteur, force 0 à 150 %, calcul en cours, attente), puis fix à ajouter avec durée estimée. Colonne gauche rangée par photo : tête de base, puis Fix, Versions finales et Fichiers.
- [x] Zones vides remplies par FlexAvatar ou FaceLift : l’autre tête est créée d’abord si elle manque, puis reprise. Un seul remplissage actif à la fois, il recouvre les autres fix. `tete/remplir_texture.py`, tests `test_remplissage.py` et `test_remplissage_force_et_version`.
- [x] Version finale : le maillage affiché, fix et forces compris, enregistré en un GLB sous la base.
- [x] Fix proposés seulement s’ils agissent : selon le moteur, et avec une seule photo (`native.fits`).
- [x] Fix séparés en deux sections : ceux de la topologie (tête en maillage, ou splats de n’importe quel moteur) et ceux du moteur, refaits depuis la photo. `tete/fix_tete.py`, tests `test_fix_par_topologie` et `test_fix_tete.py`.
- [x] Tête : ajout de forme du crâne, relief Sapiens2, balance des blancs, teinte des lèvres, peau de la photo, peau de FlexAvatar, détail Kandinsky. Splats : côtés et arrière pris sur FaceLift ou FlexAvatar, visage pris sur Sapiens2 ou SHARP, netteté. Un fix de splats remplace la base à l’affichage, un seul actif.
- [x] Joues déchirées des têtes Sapiens2 à une photo : « Complete the head » essayé sur cinq personnes, peau manquante de 8 à 9 % ramenée sous 1 % sur les plus touchées, ressemblance presque gardée. FaceLift posé trop petit quand des repères tombent sur l’arrière de la tête : corrigé (`facelift_tete.py`). Reste une tête à 8 %.
- [x] Fix « Whole face depth » : le relief Sapiens2 étiré est ramené à la tête ajustée ; refusé quand il est déjà juste. Même correction avant « Face from Sapiens2 » et dans les calques du Mix.
- [x] Fix « Face depth measured on other photos » : visage trop plat de profil, corrigé d’après une ou plusieurs autres photos (repères et bord du profil). Part toujours de la sortie brute ; « Complete the head » reprend cette mesure à la place de son estimation, jamais en plus. Refusé si les photos ne sont pas assez tournées, ne correspondent pas ou se contredisent. Cinq sujets, 105 essais sur photo cachée : aucun moins bon en position des repères. La note ArcFace baisse de 0,00 à 0,03 en moyenne, à surveiller. Pas essayé dans l’interface avec le serveur réel.
- [x] Fix « Straighten face depth » : axe du visage et lignes des yeux, du nez, de la bouche ; retire l’inclinaison et la torsion d’ensemble au-delà de l’asymétrie naturelle. L’avant-arrière n’est pas corrigé : une seule photo ne le distingue pas d’une tête penchée.
- [ ] La somme des fix est une approximation quand deux fix touchent la même zone ; mesurer l’écart avec « Recalculer avec les fix actifs ». Un splat change de nombre de points : ses fix restent des versions séparées.
- [x] Mèches, grain et pores sortis de la génération : à la demande aussi. Barre du haut : journal refermable, moteurs relus automatiquement, anciens calculs repliés sous les générations.
- [ ] Mesurer l’apport de chaque fix un par un face à la sortie brute, sur plusieurs sujets, puis décider lesquels garder.

### 3D-2b · Détails : cheveux, iris, matériaux — **Partiel**

- [x] Détails : cheveux de la photo ou de la bibliothèque (couleur, clarté, saturation, longueur, frisottis en direct, export Alembic), iris, cils, sourcils, paupières. Rangés comme des fix, une seule coiffure et un seul iris actifs. `tete/details_tete.py`, tests `test_details_cheveux_et_iris`, `test_details_tete.py`, `hair.test.ts`.
- [x] Matériaux : cartes et finesse de la peau, à part des Détails.
- [x] Racines des mèches reposées sur la peau après le calage du contour (`replanter` dans `tete/meches3d.py`, test `test_meches_racines.py`). Les têtes déjà coiffées gardent l’ancienne pose jusqu’au prochain calcul.
- [ ] Cheveux et iris ne suivent pas encore la conversion MHR ou MetaHuman. L’épaisseur des mèches ne se voit que dans Unreal. L’iris automatique demande des yeux nets sur la photo.
- [ ] Remplissage : seule la couleur est remplie, pas la normale ni la rugosité. Mesurer sur photos nettes multi-angles avec une photo cachée. La conversion MHR ou MetaHuman part encore de la tête de calcul, sans ce remplissage.

### 3D-3 · Mix et Adapt — **À faire**

Réservés aux paires admissibles ; vérifier identité et correspondances avant fusion ; résultat indépendant lié aux deux sources. Aujourd'hui : comparaison seulement, calcul non raccordé.

- [ ] À améliorer : Mix : corps et tête avec alignement automatique, pose et expression comparées, relief zone par zone, pinceau en dernier.

*Vérification :* essayer tête, pièce, version, GS et nuage ; une paire admise et son inverse ; une identité non vérifiée ; désactiver un fix restitue l'état antérieur.

### 3D-4 · Conversion, UV, formats d'export — **Partiel**

Documenter par conversion ce qui passe (mesh, pièces, cartes, normales, poids, rig, expressions), annoncer les pertes avant calcul, préserver UV0 / UV1 / UV2.

- [ ] Distinguer remeshing, conversion de format, extraction GS, transfert de forme, de rig et de textures. MHR requiert LOD0 et rig, MetaHuman un FBX. Tester prérequis et échec sans perte de la cible précédente.
- [ ] Choisir explicitement la version utilisée pour conversion, Mix, Adapt, export et UE5. Aujourd’hui le calcul natif ignore poses et cartes locales. Tester albedo remplacée et rotation modifiée de bout en bout.
- [ ] Éditeur choisi dans Settings, copie de travail, détection des sauvegardes par renommage, validation dimensions et canaux, aperçu, accepter ou annuler. Vérifier retour à chaque version.
- [ ] Rapporter après conversion les morphs, poids, os, contraintes, attaches et animations conservés, perdus ou à reconstruire. Tester export neutre et posé.
- [ ] Matrice import/export GLB, OBJ, FBX, PLY, SPLAT, SPZ, Alembic, EXR, NPZ et JSON. Étudier USD pour scènes et variantes. Qualifier chaque format par réimport.
- [ ] À améliorer : Conversion MHR et MetaHuman avec cheveux, iris, remplissages et déformations.
- [ ] À corriger : MetaHuman : paupières trop fermées, 1 à 9 triangles retournés, tête locale dans Unreal.
- [ ] À corriger : Raccord de cou Anny visible.

### 3D-5 · Cartes et éditeur externe — **À faire**

Remplacement et restauration des cartes, rechargement contrôlé, affichage du canal, de la résolution et de l'espace colorimétrique.

- [ ] Lier carte, mesh, matériau, canal et UV. Préserver UV0 photo, UV1 anatomique et UV2 atlas. Vérifier qu’une carte peau ne touche ni yeux ni vêtements.
- [ ] Définir sRGB ou linéaire, normales DirectX/OpenGL, rugosité/brillance, spéculaire, displacement et amplitude, cavity, épaisseur, SSS, clearcoat, direction et masques MetaHuman. Tester PNG 16 bits, TIFF et EXR sans perte silencieuse.

### Reconstruction, orbites et juges

### TOUR · Orbite 360 et tours en hauteur — **Partiel**

Script des tours : `tools/atelier_3d/tete/tours_hauteur.py`. Un seul calcul graphique à la fois ; noter méthode, réglages et résultat de chaque essai.

- [x] Orbite : trois styles de caméra, chacun avec son LoRA et sa consigne, dont un avec une vraie photo de dos ; mode turbo à 4 étapes.
- [x] Orbit 360 : splats affinés sur tout le tour (`tete/entraine_tour.py`, gsplat), personne seule, vraie photo prioritaire. Une image sur huit gardée de côté ; résultat rendu seulement s’il y fait mieux. Au choix, coupé au départ.
- [ ] Tour sans décor : les personnes collées au sujet restent dans l’image.
- [ ] À essayer : **La version nettoyée du script n'a jamais tourné sur carte graphique** : refaire d'abord ±30° et retrouver les chiffres ci-dessus. L'essai réussi utilisait une phrase longue ; le script envoie le seul mot « crossview », légende d'entraînement du LoRA. Comparer les deux.
- [ ] À essayer : ±60°, interrompu par une panne de la carte. Comparer comme référence le tour à 0° et le tour à ±30° : le LoRA n'est sans doute pas prévu pour 60° d'un coup. Essayer ±45° si ±60° casse.
- [ ] À essayer : Témoin : tour à 0° seul, entraîné 6000 pas, pour savoir si le gain d'identité vient des hauteurs ou de la durée.
- [ ] À essayer : Repartir de zéro (InfiniSplat sur les trois hauteurs) au lieu d'affiner les splats du tour à 0°.
- [ ] À essayer : Seconde et troisième personne, plusieurs graines.
- [ ] À essayer : Gros plan du visage et spirale ; 73 images en 1 Mpx contre 124 en 0,4 Mpx.
- [ ] À essayer : Photos de côté du même moment, même coiffure : cas non testé, le seul où elles devraient aider.
- [ ] À essayer : Vraies photos données à l'entraînement des splats, à leur angle mesuré, avec plus de poids que les images inventées.
- [ ] À essayer : Dos inversé sur d'autres personnes, plusieurs graines, jugé en 3D.
- [ ] À essayer : Formats d'origine d'ORB360 : 1024 px × 73 et 1600 px × 22 ; style 360 Orbit en 73 images ; 20 étapes contre 4.
- [ ] À essayer : ControlNet de profondeur avec références. Agrandissement dans l'espace latent H3, en option, sur la meilleure version.
- [ ] À essayer : Formulaire Orbite : cases des photos de côté, photo de dos, dos inventé, et moteur Orbite 360 en « all photos ». Tests automatiques seulement, jamais essayé à la main.
- [x] Tours en hauteur et réparation des vues par Difix : deux réglages du moteur Orbite 360, décochés et indépendants. Essais : `docs/ESSAIS_ORBITE.md`.
- [x] Les deux réglages lancés de bout en bout par l'atelier (01/01) : 34 min en tout sur une 4090. Le premier essai a montré que les images du tour étaient effacées avant les tours en hauteur et Difix ; corrigé.
- [x] Une tête penchée de plus de 45° est refusée dès le départ par Orbite 360, au lieu d'échouer à la pose après 30 min.
- [ ] À améliorer : Note de cohérence 3D affichée pour chaque tour, avec avertissement si elle est basse.
- [ ] À améliorer : Avertissement si la coiffure ou les habits diffèrent entre les photos de référence.
- [ ] À corriger : Photo de côté qui réapparaît au dos : aujourd'hui détectée et refusée, cause non trouvée. L'ordre des références ne suffit pas.
- [ ] À corriger : Angle mesuré d'une photo de côté : 7 à 18° d'écart avec les anciennes mesures sur deux personnes sur trois. Dire lequel est juste.
- [x] Corrigé : `tours_hauteur.py entraine` passe par un vrai paramètre d'`entraine_tour.py`.
- [x] Corrigé : `tour/` est gardé quand des hauteurs ou Difix suivent.

**Acquis** (photo cachée, un tirage par essai)

Notes prises sur une photo cachée au calcul, un seul tirage par essai.

| Essai | Résultat |
|---|---|
| Tour à 0°, une photo de face (sujet A) | 28,1 dB sur des images jamais apprises, tête propre en 3D |
| Avec un vrai profil, autre coiffure (sujet A) | 26,5 dB ; avec le dos en plus : 24,3 dB et visage dédoublé, malgré de meilleures notes image par image |
| Avec le dos par contour inversé seul (sujet A) | 27,0 dB |
| Dos ajouté à un trois-quarts (sujet B) | recouvrement des silhouettes face/dos : 0,75 → 0,94 ; mais la photo de côté réapparaît au dos dans 3 tirages sur 4 (détecté, refait une fois, puis refusé) |
| Tours à +30° et −30° (sujet A) | cohérence 21,8 → 27,9 dB et 23,0 → 30,7 dB, vue à 0° inchangée, identité 0,62 → 0,70 |

- Un tour se juge **en 3D** : les notes image par image ont donné un mauvais classement.
- Le dos par contour inversé sert à **tenir la forme**, pas à améliorer le visage : le juger sur la silhouette et la cohérence.
- Sans zones en magenta, CrossView recopie les défauts du guide.

### REC · Moteurs de reconstruction et juges — **Partiel**

- [x] Juge commun : relief, contour, identité locale et surface abîmée ajoutés au banc sur photo cachée ; visage lu à l’envers ou devant un décor lointain corrigé, tête mal posée non notée. `tete/banc_relief.py`, tests `test_banc.py`, limites dans `docs/BANC.md`.
- [x] Test de ressemblance (Inspect, sur une photo) : têtes notées sur plusieurs photos cachées, avec têtes d’une autre personne en contrôle ; planche et tableau dans l’espace de travail. Juge corrigé : tête notée à l’envers, visage cherché autour du décor. `tete/banc_test.py`, tests `test_banc_test.py`.
- [ ] Juge commun : visible dans la page React, et essayé sur plus de deux personnes.
- [ ] Compléter des splats par un autre moteur demande une photo de face : de profil, les deux têtes ne se superposent pas et le fix s’arrête en le disant. MATCH écarté pour ce fix avec une seule photo : taches sombres derrière la tête.
- [x] Moteur Sapiens2 : la focale devinée par Sapiens2 est lue dans ses points, éloigner le visage n’étire plus son relief. « Whole face depth » reste pour les anciennes générations et les restes.
- [ ] Peau des côtés prise sur la vraie photo de profil : essai concluant sur deux personnes, faible sur une photo de face surexposée ; pas encore un fix.
- [x] Moteur WorldMirror 3 (nuage de points, plusieurs photos). La personne doit rester immobile : c’est la caméra qui tourne.
- [ ] À essayer : TaoMate-RefVSR pour agrandir un tour guidé par des photos : environ 1,9 Go en plus de MiniMax H3 ; adresse des poids à trouver, téléchargement à faire valider.
- [ ] À essayer : Turbo Fusion léger (808 Mo, à faire valider) contre les turbos actuels.
- [ ] À essayer : Splats depuis une vraie vidéo ; InfiniSplat v3 et instantgs-vk sur vraies photos.
- [ ] À essayer : GNM Body ajusté aux photos ; Pixel3DMM et Sapiens2 en multi-vues ; WorldMirror 2 sur vidéo ; fix `peau_photos`.
- [ ] À améliorer : Remplissage de la joue par une vraie photo de profil : en faire un vrai fix. Bon sur deux personnes, faible sur une photo de face surexposée.
- [ ] À améliorer : Pores de vrais scans sur nos cartes de peau, d'après Real skin (code MIT, peaux HSRD-100 en CC BY 4.0) : relief fin et luminance seulement, lèvres et barbe exclues.
- [ ] À améliorer : Nettoyage des splats d'après splat-edit : points flottants, choix par couleur, morceau relié, teinte d'une zone.
- [ ] À améliorer : Tissus mous : muscles Écorché (CC BY-SA 4.0, homme adulte, sans squelette animé ni outil d'ajustement) à recaler sur GNM Body ou MHR.
- [ ] À corriger : Focale très courte (28 mm) : plantage dans `flame_outils.pose`.
- [ ] À corriger : « Remove background » garde les personnes qui touchent le sujet.
- [ ] À corriger : Défauts connus des moteurs : relief SHARP faux de côté, FaceLift trop large, nez étroit avec UIKA et LAM, taches sombres avec LAM.

### Calibration et comparaison

### CAL · Focale, repères, zones — **À faire**

- [ ] Import multi-photo avec sujet commun vérifié, photo principale et focale individuelle EXIF, estimée ou manuelle. Conserver capteur, distorsion, paramètres intrinsèques et extrinsèques, résolution et point principal après crop décentré.
- [ ] Définir les conventions internes et adaptateurs. Évaluer mètres, Y haut, main droite, quaternion interne, Euler XYZ en degrés dans l’UI. Vérifier par aller-retour vers UE5, sans inverser normales et échelle.
- [ ] Landmarks 2D/3D versionnés, réparables à la main. Auto position, rotation, échelle uniforme et global avec pivot, axes verrouillés et confiance. Tester asymétrie, occlusion, repères dégénérés et absence de référence métrique.
- [ ] Zones communes entre analyse, Fix, matériaux, détails, physique et export. Transférer les masques par correspondance validée. Sélection par clic, pinceau, matériau, composant, miroir, union, différence, inversion et contours progressifs.
- [ ] Pile non destructive de corrections activables. Séparer forme neutre, correction, expression, pose et simulation. Vérifier yeux, cheveux, poils, cils et cou après raccord.

### Viewer

### VU-1 · Three.js par défaut, UE5 sur demande — **Partiel**

Caméra, vues, projection, grille, repères et inspection dans le viewer ; superposition bleu/rouge sinon côte à côte.

- [x] Splats affichés sur 16 bits par couleur : sur 8 bits, les arrondis de centaines de points presque transparents viraient au vert et au rose.
- [ ] Three.js par défaut. UE5 externe seulement sur action explicite. Contrat versionné de chargement, caméra, matériaux, transformation, fermeture et retour d’erreur. Prévoir modes VR, GS, mesh, animation et Chaos Flesh sans recompilation de l’UI.

### VU-2 · Comparaison A/B avancée — **À faire**

Caméras synchronisées, balayage, coupe, mesures ; carte de distances seulement entre objets recalés.

- [ ] Comparaison A/B bleu et rouge y compris GS, opacité, split, alternance, silhouette, coupe, distance, carte thermique et reprojection photo. Distinguer avant/après recalage. Unités métriques seulement si calibrées.

*Vérification :* deux meshes puis un mesh et un GS ; masquer un objet sans modifier la pile ; restaurer la caméra sans relancer de génération.

### VU-3 · Scène portable et viewer VR — **Proposé**

Assets, unités, transformations, caméra, visibilité ; réutilisée par le viewer VR.

- [ ] Adapter la base existante du viewer VR au contrat React. Inventorier ses commandes et tests, puis vérifier changement de scène, GS, mesh, animation et retour au bureau en conservant la sélection. Three.js reste la vue par défaut.

### Infrastructure, diagnostic, automatisation

### INF-1 · File de tâches — **Partiel**

Attente, en cours, annulée, échouée ; retirer le suivi n'est pas arrêter le worker.

- [x] Suivi persistant d’une génération native, rattachement au workspace source et reprise sans duplication après réouverture. Test API sur worker simulé.
- [ ] La file avance quand l’interface est ouverte ; page fermée, elle attend.
- [ ] Tâches persistantes par workspace et identifiant, file, dépendances, progression, annulation et reprise après coupure. Garder l’UI disponible pendant la conversion. Rattacher automatiquement le bon résultat après changement de workspace.

*Vérification :* simuler coupure, modèle absent et annulation ; nombre de tâches, état des fichiers, retour du viewer, aucun secret dans le rapport.

### INF-2 · Mémoire graphique et rendu — **À faire**

Aucun gain annoncé sans essai sur poste GPU.

- [ ] Réserver la VRAM avant lancement, suspendre ou décharger les viewers, gérer workers et OOM, restaurer la scène. Mesurer mémoire avant et après répétitions et minimisation.
- [ ] Conserver renderer, géométrie et caméra lors des changements de matrices. Rendu à la demande au repos, en tenant compte du tri asynchrone des GS. Tester navigation prolongée et perte du contexte WebGL.
- [ ] Prévisualisation LOD, textures réduites, densité GS et cheveux réglable, SSS et physique simplifiés. Indiquer la simplification et exporter à résolution native.

### INF-3 · Paramètres et journal — **À faire**

Chemins, modèles, interpréteurs, éditeurs, cache ; diagnostic expurgé des données personnelles.

- [ ] Corréler UI, API, worker, GPU, assets et moteur par identifiant de tâche. Enregistrer versions, durées et paramètres effectifs. Export de diagnostic expurgé de secrets, données biométriques et chemins personnels.

### INF-4 · API, MCP, recettes — **Partiel**

Séparer proposition, validation et exécution explicite.

- [x] Serveur MCP limité aux fix, avec labo pour en écrire de nouveaux : `mcp_server.py`, `FIX_PAR_IA.md`. Splats seulement ; bouton « Not fixed » et maillages à venir.
- [ ] Enrichir GET /assistant avec métriques, capacités réelles et raisons des refus. MCP éventuel sur les mêmes services. Séparer lecture, proposition, validation, aperçu et exécution autorisée sur nouvelle version.
- [ ] Vérifier fonctionnement hors ligne, consentement pour rendus de contrôle transmis, restrictions des modèles et absence de télémétrie implicite.
- [ ] Recettes versionnées et batch avec vérification des entrées, étapes optionnelles, interruption, reprise et approbation des actions irréversibles.

### QUA · Contrôles qualité et tests — **À faire**

- [ ] Contrôle mesh des faces inversées, doublons, triangles dégénérés, bords, trous, intersections, composants et densité. Localiser chaque anomalie dans le viewer.
- [ ] Contrôler GS isolés, tailles, opacités, valeurs invalides et angles de vue. Contrôler UV, coutures, éclairage résiduel, résolutions et cartes manquantes. Tester sur défauts synthétiques connus.
- [ ] Maintenir des tests de contrats, de parcours React, de non-régression visuelle, de performances GPU et de reprise. Documenter séparément tests CPU, simulations de serveur et exécutions Windows/GPU réelles.

*Vérification :* rejouer sur Windows création et réouverture d'un workspace, import, génération, chargement, correction, conversion, récupération après erreur.

## 3. Mesure du mouvement

Méthode : [protocole PC](../tools/motion_tracker/TEST_PROTOCOL.md), [corps entier](../tools/motion_tracker/protocol/README.md), [vidéo 3D, méthodes M1 à M6](../tools/motion_tracker/VIDEO_3D.md).

| Réf. | Sujet | Statut | Détail |
|---|---|---|---|
| MES-0 | Outil de mesure, corrections de revue, bilan par sujet | Intégré | #51, #53, #56 et commits suivants |
| MES-1 | Prises A (chutes) et B (sauts), deux fois, face et dos | À essayer | Critères : fréquence 0,5 Hz, amortissement 0,1, creux à crête 15 % |
| MES-2 | Prises C (ventre, fesses, membres, relâché et contracté) et D (articulations) | À essayer | Cadrage serré, 120 à 240 images/s |
| MES-3 | Interface essayée à la main sous Windows, ralenti et cadence réelle | À essayer | CI Windows : autotest et tests seulement |
| MES-4 | Onglet Mouvement dans l'exécutable PyInstaller du Baker | À faire | |
| MES-5 | Méthodes profondeur, normales et suivi 3D (M1 à M6) | Proposé | Aucun modèle installé par #55 |
| MES-6 | Limites connues | Ouvert | Une caméra, profondeur non mesurée ; au-delà de 10 Hz, essais synthétiques sous-estimés d'environ 1 Hz |

## 4. Physique

Références : [plan](../tools/unreal/physics/TissuePhysicsPlan.md) (réglages, méthodes, essais §11), [atlas dynamique](../tools/unreal/physics/DynamicTissueAtlas.md), [épreuve à l'aveugle](../tools/unreal/physics/BlindRecovery.md).

### Lots

| Réf. | Contenu et critère de passage | Statut |
|---|---|---|
| PHY-L1 | Import des trajectoires simulées dans `motion_tracker`, lecture synchronisée ; rig seul = résidu nul, délai injecté retrouvé à une image près, occultations absentes des scores | Partiel : `protocol/compare.html` compare des CSV, pas d'import |
| PHY-L2 | Volume en couches, attaches souples, deux proxies de proportions différentes ; poids ≥ 0, somme 1 à 10⁻⁶, aucune fuite entre surfaces disjointes ; une rotation globale du corps et des charges conserve la réponse locale | À faire |
| PHY-L3 | Impulsions sur trois axes, frontière dure / dégradé ; N1 à N5, poitrine avec maillage intermédiaire ; convergence, inversions, réflexions artificielles, et un mouvement commun sans onde | Partiel : épreuve à l'aveugle faite, N5 échoue sur la poitrine |
| PHY-L4 | Répétabilité M1 puis calage poitrine, cuisse ; comparaison A/B/C par sujet et par côté (C1, V1) sur répétitions et geste réservé ; réglages gelés avant évaluation, échecs publiés par région | Bloqué : attend MES-1 |
| PHY-L5 | Newton et Chaos Flesh sur les mêmes sollicitations (U1 à U3) ; courbes, directions et retards comparés, contraintes non prises en charge documentées | À essayer : PC avec UE 5.9 |
| PHY-L6 | Ressorts temps réel et correctifs | À faire : après L4 et le choix de sortie |

### Essais

| Réf. | Essai | Statut |
|---|---|---|
| M1 | Deux prises vidéo identiques | À essayer |
| N1, N2 | Repos sous gravité, forme sans gravité retrouvée | À vérifier : [pilote](../tools/unreal/physics/GravityFree.md) |
| N3, N4 | Convergence, compression et lâcher | Partiel : convergence sur la poitrine seulement |
| N5 | Paramètres connus retrouvés à 20 % | Échoue : amortissement de la poitrine faux d'un facteur 2 à 3 |
| C1, V1 | Zone calée, mouvement non utilisé au réglage | Bloqué : attend M1 |
| U1 à U3 | UE 5.9 : compilation et import, deux raideurs, temps par image | À essayer |

### Suggestions d'amélioration

| Réf. | Proposition | Statut |
|---|---|---|
| PHY-S1 | Témoin à amortissement nul : mesurer la dissipation propre du solveur avant d'ajuster un amortissement | Proposé |
| PHY-S2 | Identifier en deux temps : raideur sur la forme sous gravité, amortissement sur le retour libre après impulsion | Proposé |
| PHY-S3 | Ajuster aussi sur fréquence, amortissement, amplitude et phase, pas seulement sur l'écart moyen des marqueurs | Proposé |
| PHY-S4 | Au moins dix graines, plusieurs excitations ; publier des intervalles et les corrélations entre paramètres | Proposé |
| PHY-S5 | Vérifier le verrouillage des tétraèdres quasi incompressibles : faire varier Poisson et le maillage | Proposé |
| PHY-S6 | Attaches souples à la place des points imposés | Proposé (PHY-L2) |

### Autres programmes (non démarrés)

| Réf. | Contenu | Statut |
|---|---|---|
| BIO-1 à BIO-8 | Découpage du torse, avant-bras, calibration MULTIS, capture, atlas multicouche, Bath, muscles actifs, résidu appris : [plan](research/BIOMECHANICS_ANATOMY_PLAN.md) | Proposé |
| CF-1 à CF-3 | Chair passive, groupes musculaires, muscles actifs : [Chaos Flesh](../tools/sapiens_physics_baker/docs/CHAOS_FLESH_ROADMAP.md) | Proposé |
| DATA P0 à P2 | Acquisition locale d'atlas et de jeux de données : [liste et liens](research/LOCAL_ANATOMY_ASSETS.md) | À faire : état du poste inconnu |

## 5. Essais réels restés ouverts dans les PR

| Origine | À essayer ou vérifier | Statut |
|---|---|---|
| #7 | Normales SAPIENS 5B FP32 avec déchargement | À vérifier |
| #15, #16 | Parité CUDA des diagnostics 9F et adaptateur natif | À vérifier |
| #21 | Profils Modern et Next | Bloqué : compilation gsplat 1.6.0 en échec ([9E](9E_CLOSURE.md)) |
| #22, #23, #27, #30 | Compilation et essais Chaos Flesh sous UE 5.9 | À essayer |
| #25, #31 | Texture, relief et ressemblance sur sujet réel ; rig UE | À essayer |
| #34 | Raccord du cou et rig des gabarits MetaHuman | À faire |
| #38, #39 | Morphs Daz et transfert de textures sur fichiers réels, rendu Unreal | À essayer |
| #40 | ComfyUI, ArtiFixer, Windows | À vérifier |
| #42 | UP2You, ETCH-X | Bloqué : fichiers SMPL-X |
| #42 | SIPP 2.0 | À essayer |
| #44 | Diagnostic du poste Windows avec GPU | À essayer |
| #46 | SPARK | À essayer |
| #46 | PERSONA, Disco4D ; GTAvatar | Bloqué : SMPL-X ; Linux |
| #41 | PhysHead | À vérifier |
| #47 | Aperçu peau WebGPU | À essayer |
| #48 | Installation de FaceLift par les boutons | À vérifier |
| #49 | Tête issue de photos en GNM, « From Template » dans Unreal | À essayer |
| #58, #59, #60, #61 | Focale SHARP, splats interactifs, repère GNM/MHR sur GPU et sujet réel | À essayer |

### Blocages matériels et de droits

| Sujet | Statut |
|---|---|
| LHM++, UP2You, PERSONA, Disco4D, ETCH-X : fichiers SMPL-X, inscription personnelle. | Bloqué |
| Flash4DGS : plusieurs caméras synchronisées, Linux ou WSL2. ComfyUI-MeRiTA : 27 Go de mémoire graphique, Linux. GTAvatar : Linux. | Bloqué |
| Ideogram 4.6 : poids absents (environ 9 Go), téléchargement à valider. | Bloqué |

## 6. Qualification 9E

Détail : [9E_CLOSURE.md](9E_CLOSURE.md), [roadmap](../ROADMAP.md). `metric_validated`, `independent_view_validated`, `geometry_published` et `F_ready` restent `false`.

| Réf. | Porte | Statut |
|---|---|---|
| T1 | Matrice de précision 1B/5B, BF16/FP16/FP32 | Partiel |
| T2 | Axes, focale, échelle physique, recalage entre sources | À faire |
| T3 | Normales directes : repère et signe | Partiel |
| T4 | Fusion géométrique multifréquence | Bloqué : repère commun (T2) |
| T5 | Liaisons anatomiques réelles et validation indépendante | À faire |

## 7. Écarté

| Sujet | Raison |
|---|---|
| Maquette HTML et anciennes pages Atelier, interface Gradio | Remplacées par React (#44, #68) |
| 4xFaceUpSharpDAT | Dérive de couleur, rendu plastique |
| HonestFace, NeRVFace | Code non disponible à la lecture |
| Keenface | Service en ligne : règle « local uniquement » |
| Avat3r, FlexAvatar++, AniGS, LayGA, LoGAvatar, TaoAvatar | Code non trouvé ou non publié (lecture du 24 décembre) |
| HRM2Avatar | Affichage Apple seulement |
| IDOL, DiGS-Avatar | Écartés après lecture ([MOTEURS.md](MOTEURS.md)) |
| MATCH pour compléter des splats avec une photo | Taches sombres derrière la tête |
| SeedVR2 pour agrandir une photo | S'éloigne le plus du visage ; réservé aux orbites à demi-force |

## 8. Dépôt

| Réf. | Sujet | Statut |
|---|---|---|
| DEP-1 | Branche `feat/atelier-english-generate` | Intégré (#70) |
| DEP-2 | Plan de corrections Atelier (#69) | Intégré, fusionné dans cette liste |
| DEP-3 | Suppression des branches déjà intégrées | À faire : 28 branches vérifiées, suppression refusée depuis la session Claude |
| DEP-4 | Durcir le workflow Gemini : il lit les commentaires de tous avec des droits d'écriture | À décider |
| DEP-5 | Provenance des images d'iris | En attente, à la demande |
| DEP-6 | Essais physiques de Codex, commit local `ba3ef0d` | En attente : absent de GitHub |
