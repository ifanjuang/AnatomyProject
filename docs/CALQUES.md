# Atelier 3D : architecture en calques

Proposition, rien n'est codé. L'interface sera en anglais ; les noms anglais ci-dessous sont ceux de l'écran.

## 1. L'idée

Un calque est **un objet 3D que l'on peut voir** : un nuage de splats, une tête en mesh, des cheveux, un corps, un mélange, un mesh converti. Il garde son moteur, ses photos, ses réglages, ses corrections et tous ses résultats.

Trois étages, jamais mélangés :

| Étage | Répond à | Où |
|---|---|---|
| Photos | Avec quoi ? | page **Input** |
| Calques | Quoi, et corrigé comment ? | page **Build** |
| Sortie | Pour quel logiciel ? | page **Export** |

Les sept sections actuelles ne disparaissent pas, elles changent de forme : Générer, Mélanger et Convertir deviennent des sortes de calques ; Corriger et Skins deviennent des onglets du calque choisi.

## 2. Les sortes de calques

| Calque | Part de | Onglets à droite | Peut servir à |
|---|---|---|---|
| **Splats** | photos | Settings, Fixes, Make, Results | Merge, Join, Splats to mesh, Sharpen |
| **Head mesh** | photos | Settings, Fixes, Eyes, Skin, Make, Results | Shape mix, Hair, Join, Skeleton |
| **Hair** | photos et une tête | Settings, Fixes, Results | Head mesh, Export |
| **Body** | photos, mesures ou curseurs | Settings, Fixes, Skin, Make, Results | Join, Skeleton |
| **Merge** | deux Splats | Blend, Zones, Mask, Fixes, Make, Results | comme Splats |
| **Shape mix** | deux Head mesh ou plus | Zones, Fixes, Eyes, Skin, Make, Results | comme Head mesh |
| **Join** | une tête et un corps | Settings, Fixes, Make, Results | Skeleton, Export |
| **Sharpen** | un Splats ou un Merge | Settings, Make, Results | comme Splats |
| **Splats to mesh** | un Splats ou un Merge | Settings, Skin, Make, Results | Export |
| **Clean topology** (MHR ou MetaHuman) | un Head mesh, un Splats ou un Merge | Settings, Fixes, Make, Results | Export |
| **Skeleton** | une tête, avec ou sans corps | Settings, Results | Export |

Une combinaison impossible reste visible, grisée, avec la raison (« Needs two head meshes »). Deux corps de moteurs différents ne se mélangent pas par curseur : leurs points ne se correspondent pas.

## 3. Les états d'un calque

| État | Ce que l'on voit | Ce que l'on peut faire |
|---|---|---|
| Draft | réglages prêts, pas de résultat | Run |
| Queued | sa place dans la file | Move up, Remove |
| Running | étape, temps passé | Stop |
| Ready | l'objet | tout |
| Changed | un réglage lourd a bougé, l'ancien objet reste affiché | Update, Discard changes |
| Outdated | un calque ou une photo utilisé a changé | Update, Keep as is |
| Failed | la cause en clair, l'ancien objet reste affiché | Try again, Open log |
| Unavailable | moteur désinstallé, l'objet reste visible | Install |

## 4. Les règles

1. **Rien n'est écrasé.** Chaque calcul ajoute un résultat dans l'onglet Results. Revenir à un ancien résultat ne recalcule rien.
2. **Rien de long ne part tout seul.** Un curseur léger agit tout de suite. Un réglage lourd met le calque en Changed, et le bouton dit ce qu'il va faire : « Update, 2 layers, about 4 min ».
3. **Dupliquer est immédiat** et ne prend presque pas de place : les fichiers sont partagés jusqu'au premier changement.
4. **Un calque qui sert ailleurs est protégé.** Le supprimer montre qui l'utilise. Il part dans Trash, d'où il se récupère.
5. **Un changement en amont se propage en signalant**, jamais en recalculant. « Keep as is » fige l'entrée utilisée.
6. **Affiché, choisi et exporté sont trois choses.** L'œil affiche, le clic choisit, la page Export dit elle-même ce qui sort.
7. **Undo** couvre réglages, ordre, noms, visibilité, peinture. Results couvre les calculs. **Versions** garde toute la pile sous un nom.
8. **Un fix se coche.** Actif par défaut, décochable, avec sa dose. Son badge dit « live » ou sa durée.
9. **Un réglage a une seule place.** La vue ne contient que des outils de regard : rien de ce qu'on y touche ne change l'export.
10. **Cinq réglages visibles au plus**, le reste sous « More settings ». Le mode Expert ajoute les juges et les données brutes.

## 5. L'écran

- **Barre du haut :** personne, Input, Build, Export, puis Undo, Redo, Versions, Activity, Engines et un menu More (Free memory, Errors, Expert mode).
- **Gauche :** la pile de calques. Œil, vignette, nom, état. Menu du calque : Duplicate, Rename, Lock, Solo, Use in…, Delete.
- **Centre :** la vue, avec sa barre en haut (détail au §5 bis).
- **Droite :** les onglets du calque choisi. Le bouton d'action reste en bas, toujours au même endroit.
- **Activity :** la file de calcul, un calcul lourd à la fois, avec Stop, le journal et les anciens calculs. Fermer la page n'arrête rien.
- **Téléphone :** la vue et sa barre de regard en haut ; en bas, deux boutons, Layers et Edit, changent le contenu de la moitié basse.

### 5 bis. La vue

| Groupe | Choix | Aujourd'hui |
|---|---|---|
| Caméra | Perspective, Orthographic, From photo (une photo au choix) | Orthographic à créer |
| From photo | 3D only, Overlay, Curtain, Photo | existe |
| Mesh | PBR, WebGPU, Unlit, Clay, Unwrapped | WebGPU s'ouvre dans une page à part, à ramener dans la vue |
| Edges | se coche par-dessus n'importe quel rendu | existe |
| Splats | Splats, Points, Depth | Points et Depth à créer |
| Maps | On et Alone pour Colour, Normal, Roughness, Specular, Subsurface, Crease shading, puis Wet, Moist, Sweat drops, Fine hair, Tan | interrupteurs à créer, Moist aussi |
| Light, Camera, Parts, Compare | lumière, angle de vue, éléments affichés, comparaison | existe en grande partie |

Ces interrupteurs ne changent que l'affichage. Les quantités restent dans l'onglet Skin et l'export ne bouge pas. Une carte absente du calque n'est pas proposée. Les splats n'ont pas de cartes, donc Maps y est grisé.

### 5 ter. L'onglet Make

Améliorer, combiner et convertir ne sont pas dans Add layer, qui ne contient que ce qui part des photos ou des vidéos. Ces actions sont dans l'onglet **Make** du calque, après Fixes. Chacune crée un nouveau calque relié au premier, qui ne change pas.

### 5 quater. La page Input

- Chaque photo et chaque vidéo a ses propres réglages et ses propres analyses.
- Analyses : Zones, Objects by words, Cut-out, Depth, Normals, Face points. Plusieurs moteurs possibles pour une même analyse. Aujourd'hui, seule Depth en a deux (Sapiens2 5B, Depth Pro 2).
- Un point marque le résultat dont les calques se servent. Le changer rend Outdated les calques concernés.
- Vidéo : début, durée, images par seconde, prendre une image comme photo, chercher les meilleures images.

### Les mesures ajoutées

| Groupe | Mesure | Moteur proposé | Sert à | État |
|---|---|---|---|---|
| Image | Photo quality | UniFace | choisir la photo principale | à installer |
| Face | Head angle | UniFace | ranger face, trois quarts, profil | à installer |
| Face | Gaze and eyes | UniFace | écarter les yeux fermés, orienter le regard | à installer |
| Body | Body points | Sapiens2 Pose, 308 points | corps, mains, pieds | modèle à télécharger |
| Body | Body measurements | calcul sur le corps 3D de SAM 3D Body | tours et longueurs, par-dessus les habits | calcul à écrire |
| Movement | Point tracking | BootsTAPIR, comme dans la PR 51 | trajets, distances, vitesses sur une vidéo | à installer |

- L'onglet Analysis est rangé en quatre groupes : Image, Face, Body, Movement.
- « Suggest the main photo » s'active quand Photo quality et Head angle sont faits. Il propose, il ne change rien seul.
- Body measurements demande d'abord Body in 3D. Sans taille connue, les centimètres sont marqués comme estimés.
- Point tracking ne s'applique qu'aux vidéos. Les mesures de rebond du corps de la PR 51 ne sont pas reprises.
- L'âge, le sexe, l'origine et la reconnaissance de personnes d'UniFace ne sont pas proposés.
- Ces moteurs passent par la page Engines, comme les autres. Aucun n'a encore été essayé ici.

## 6. Les allers-retours, vérifiés un par un

| Situation | Ce qui se passe |
|---|---|
| Une photo, vite | Déposer la photo, « Start » propose le moteur conseillé, un seul clic. |
| Mélanger deux calques | Le Merge s'affiche, ses deux sources se masquent toutes seules. |
| Essayer trois moteurs | Add layer, cocher plusieurs moteurs : un calque chacun, l'un après l'autre. |
| Garder l'avant et l'après | Dupliquer, corriger la copie, Compare. |
| Corriger, puis regretter | Décocher le fix, ou Undo, ou reprendre un résultat. |
| Changer FaceLift après l'avoir mélangé | Le Merge devient Outdated et continue de s'afficher. Update ou Keep as is. |
| Changer une photo ou sa focale | Seuls les calques qui l'utilisent deviennent Outdated. |
| Changer la photo principale | Elle fixe le repère : tout devient Outdated. L'atelier le dit avant, et propose de garder une version. |
| Repeindre, puis recalculer la forme | La peinture suit l'UV de la tête, elle reste. Sur un Splats to mesh, l'UV change à chaque calcul : l'atelier prévient et garde l'ancien résultat. |
| Deux calques différents d'un même moteur | Permis : chaque calque a son dossier. |
| Arrêter au milieu | Les étapes finies restent, « Resume » reprend là. |
| Changer de personne pendant un calcul | La file continue, Activity dit pour qui. |
| Lancer pendant un autre calcul | Le calque attend dans la file. |
| Moteur absent ou désinstallé | On peut préparer le calque, Run devient Install. L'ancien résultat reste visible. |
| Mémoire pleine | Free memory arrête la file après confirmation, les calques restent Draft ou Changed. |
| Disque plein | Results montre la taille. « Clean old results » liste avant d'effacer. |
| Seulement des splats | Head mesh et Skin ne sont pas proposés tant qu'aucun mesh n'existe. |
| Ajouter un mesh après coup | Add layer, Head mesh : les splats existants ne sont pas recalculés. |
| Tester une focale | Input, Test focal length : un essai SHARP de cette photo, à regarder tourné, jamais ajouté à la pile. |
| Partir d'une vidéo | Input : choisir une image, ou « Best frames ». |
| Noter les moteurs | Compare, Score : notes par photo, ou classement à l'aveugle. |
| Exporter plusieurs choses | Export coche un ou plusieurs calques, un dossier par calque. |
| Ouvrir une ancienne personne | Ses résultats deviennent des calques, sans déplacer ni recalculer un fichier. |
| Deux onglets ouverts | Le second lit la pile à jour ; en cas de conflit, il recharge au lieu d'écraser. |

## 7. Ce qui bloque aujourd'hui

- **Un seul mesh de tête par personne.** `tete.py` écrit toujours dans les mêmes dossiers (`textures`, `cils`, `cheveux`, `studio`). Un calque mesh doit avoir son dossier. Compter jusqu'à environ 0,5 Go par calque s'il ne partageait rien, d'où les liens entre fichiers identiques ; il faut d'abord vérifier qu'aucune étape n'écrit sur place dans un fichier partagé.
- **Un seul nuage affiché par moteur.** Les anciens résultats existent déjà dans `splats/generations`, mais pour quatre moteurs seulement. Il faut l'étendre à tous.
- **Beaucoup de fix du mesh sont des options de calcul** (nez, lèvres, menton, contour des yeux). Ils seront cochables, mais resteront lourds : le badge le dira.
- **Pas de file de calcul.** Aujourd'hui, un second lancement est refusé.
- **Textes et clés mêlés.** Certains mots français sont aussi des valeurs enregistrées. Ils restent sur le disque, seule leur traduction s'affiche.

## 8. Les données

`pile/pile.json`, un par personne (`calques.json` est déjà le nom du mélange de textures) :

```
{ "version": 1, "repere": "<photo principale + focale>", "calques": [
  { "id", "nom", "sorte", "moteur", "photos", "reglages", "fix", "peau", "masque",
    "utilise": [ { "id", "resultat" | "dernier" } ],
    "resultats": [ { "id", "date", "reglages", "empreinte", "fichiers", "octets" } ],
    "montre", "visible", "verrou", "dossier" } ] }
```

L'état n'est pas enregistré, il se calcule : un calque est Outdated quand l'empreinte de ce qu'il utilise ne correspond plus à celle notée dans son résultat.

### Ce qui est en place (étape 1)

| Fichier | Rôle |
|---|---|
| `tete/pile.py` | calques, états déduits, reprise des personnes existantes, annuler et refaire, versions, corbeille |
| `tete/pile_calcul.py` | calcule un calque dans un programme à part et range son résultat |
| `tete/file_calcul.py` | file : un calcul à la fois, une source qui échoue arrête ce qui en dépend |

- `GET /api/pile/<personne>` donne la pile ; `POST` y fait une action (`ajouter`, `dupliquer`, `regler`, `entree`, `choisir`, `lancer`, `supprimer`, `annuler`…). `lancer` sans `confirme` dit seulement ce qui serait calculé.
- `GET /api/file` donne la file ; `POST` : `retirer`, `monter`, `pause`, `reprendre`. Après un redémarrage, la file attend « reprendre ».
- Un fichier de résultat est rangé sous son empreinte dans `pile/objets/` : dupliquer un calque ne copie rien.
- Ce que l'ancien écran a fait est repris sans copie, puis mis à l'abri avant tout calcul qui le remplacerait.
- Calculables par calque : splats, fusion, netteté, tête et corps, splats en mesh. La tête en mesh, les cheveux et le corps sont montrés dans la pile, mais se calculent encore dans l'ancien écran.
- Les versions complètes d'une personne ne contiennent pas la pile, qui a ses propres versions.

## 9. L'ordre de travail

1. **Le socle, fait :** `pile/pile.json`, dossiers, empreintes, file de calcul, reprise des personnes existantes, tests. Aucun changement à l'écran.
2. **L'écran en anglais pour les splats :** Splats, Merge, Sharpen, Compare, Results. L'ancien écran reste accessible.
3. **La tête en mesh :** Head mesh, Hair, Fixes, Eyes, Skin, Shape mix.
4. **Le reste :** Body, Join, Splats to mesh, Skeleton, Export.
5. **Le contrôle :** chaque ligne du tableau suivant est essayée à l'écran. L'ancien écran n'est retiré qu'après.

La recherche de doublons devient un fix du calque Splats et du calque Merge (étape 2).

## 10. La place de chaque commande

Tableau tiré du code de la page : une commande sans place fait échouer sa génération.

| Place | Commandes actuelles |
|---|---|
| Activity | Arrêter le moteur ; Arrêter |
| Activity › Log | Voir le journal |
| Activity › Resume | Finir seulement les splats |
| Build › Add layer | Choisir les moteurs ; Ajouter le mesh ; Changer seulement les splats |
| Build › Add layer › Hair | Cheveux en mèches |
| Build › Body › Settings | Fabriquer le corps ; Taille du corps calée sur les photos |
| Build › Body › Settings › Measurements | Sexe (modèle anatomique) |
| Build › Body › Skin | Texture ; Raccordé à la tête ; Raccorder la peau au cou ; Couleur prise sur ; Force |
| Build › Hair › Fixes | Courbe |
| Build › Hair › Settings et Fixes | Fabriquer depuis la photo ; Remettre les cheveux d’origine ; Celle de la photo ; Longueur |
| Build › Head mesh › Eyes | Cils ; Sourcils ; Reflet de l’œil ; Bord humide des paupières ; Fabriquer les cils ; Fabriquer les sourcils ; Fabriquer le bord humide ; Fabriquer le reflet |
| Build › Head mesh › Eyes › Expression | Suivre la photo affichée ; Visage au repos |
| Build › Head mesh › Eyes › Iris | Couleur |
| Build › Head mesh › Fixes | Front, joues et menton sur les contours ; Hauteur du menton (juge) ; Nez calé sur les photos ; Dos du nez lu sur un profil ; Contour des yeux calé ; Lèvres calées ; Lèvres réalistes ; Relief ; Médiane (3 photos ou plus) |
| Build › Head mesh › Fixes › Zones | Tout remettre à 100 % ; Intensité ; Intensité de la correction ; Correction Sapiens2 |
| Build › Head mesh › Fixes, mode Expert | Juges suivis ; Notre forme partout |
| Build › Head mesh › Settings | Qualité |
| Build › Head mesh › Skin | Texture ; Peau détaillée ; Super-résolution ; Température ; Saturation ; Exposition ; Teinte ; Gamma ; Dominante ; Kandinsky ; Compléter les zones non vues ; Peindre sur la tête ; Remettre l’aperçu |
| Build › Merge › Blend et Mask | Montrer le dégradé en orange ; Taille (mm) ; Douceur ; Force ; Annuler ; Effacer ; Charger une image alpha ; Valeurs par défaut |
| Build › Shape mix › Zones | Tout le visage ; Dose |
| Build › Skeleton › Results | Aperçu avec poses d’essai |
| Build › Skeleton › Settings | Vers ; Squelette |
| Build › Skeleton › bouton d’action | Convertir |
| Build › Skin › Maps | Remplacer ; Source ; Remettre cette carte ; Remettre toutes les cartes |
| Build › Skin › Paint | Terminé ; Fondu des zones ; Opacité du calque ; Mélange ; Taille du détail ; Monter ; Descendre ; Retirer ; Montrer le masque en orange ; Peindre aussi de l’autre côté |
| Build › Splats to mesh › Settings | Splats ; Densité ; Finesse (mm) ; Texture ; Dépliage ; Garder seulement la partie principale |
| Build › calque › Results | Partir de ; Afficher cette génération ; Reprendre ses réglages |
| Build › calque › Settings | Preset ; Valeurs par défaut ; Valeurs de départ ; Moteur |
| Build › calque › Settings › Preset | Enregistrer sous… ; Remplacer ; Supprimer |
| Build › calque › bouton d’action | Lancer … ; Vérifier avant de lancer |
| Build › calque › bouton d’action (Update, Discard) | Recalculer ; Annuler les changements |
| Build › pile, œil du calque Hair | Afficher les cheveux |
| Build › vue › Camera | Voir le corps entier ; Voir la tête |
| Build › vue › Compare › Check | Comparer à ; Voir le contrôle des yeux |
| Build › vue › Compare › Check, mode Expert | Photo ; Relief ; Menton (mm) |
| Build › vue › Compare › Score | Voir la planche ; Voir la planche à l’aveugle ; Valider mon classement ; Voir les notes sans classer ; Lancer d’abord … ; Banc : comparer les sorties à |
| Build › vue › Compare › Shapes | Orange ; Bleu ; Affichage ; Couleur pleine à ; Montrer la texture dessous |
| Build › vue › Light et Camera | Éclairage (rendu PBR) ; Contre-jour, ambiance sombre ; Accorder à la peau de la photo ; Angle ; Force ; Exposition ; Ouvrir en mode WebGPU (peau) ; Champ |
| Engines | Mettre à jour ; filtres de la liste ; Arrêter ; Installer Anny ; Ouvrir la liste des moteurs |
| Engines › moteur | État de l’installation ; Vérifier ; Enregistrer les dossiers |
| Engines, et Build › Body | Installer Anny |
| Export | Caler l’échelle de l’export sur la stature ; choix du logiciel ; Unité ; Échelle ; Télécharger les splats ; Exporter les splats |
| Input | Cacher l’arrière-plan de toutes les photos ; Couleur des photos ; Ajouter ces chemins |
| Input › Analysis | Source ; Ajouter une vidéo ; Taille de travail ; Garder les données brutes (.npz) ; Arrêter l’analyse ; Analyser |
| Input › Start | Choisir quoi générer |
| Input › Video | Prendre les meilleures images de la vidéo |
| More › Expert mode | Expert : |
| Versions | Fermer ; Revenir ici ; Supprimer ; Voir le journal du dernier calcul |

Commandes écrites à la main dans la page, donc absentes de ce relevé :

| Place | Commandes |
|---|---|
| Barre du haut | personne ; Undo ; Redo ; Engines ; Versions |
| More | libérer la mémoire ; erreurs |
| Input | déposer, retirer, rôle, focale et capteur, photo principale, cacher le fond, agrandir (ComfyUI), tester la focale, version précédente, vidéo et choix d’images |
| Input › Setup | repères du visage, masques et caméra : calculés une fois, communs à tous les calques |
| Input › Analysis | choix des analyses, objets à chercher, début, durée et images par seconde, résultats |
| Build › Add layer | sortie voulue, moteur du visage, du corps et des splats, autres sorties de forme |
| Build › vue › Shading | PBR, WebGPU, sans éclairage, argile, texture dépliée, arêtes |
| Build › vue › Maps | chaque carte et chaque effet de peau : affiché ou non, ou seul |
| Build › vue › Parts | éléments affichés |
| Build › vue › Compare | diviser gauche et droite ou haut et bas, même vue superposée, comparer deux formes, maintenir : avant |
| Build › vue › Over photo | superposer, rideau, mélange, photo côte à côte |
| Build › Splats › Fixes | quart de tour ; doublons (à créer) |
| Build › Merge › Mask | pinceau : ajouter, retirer, gommer |
| Build › Merge › Zones | les huit zones du visage |
| Build › Skin › Paint | calques de peinture, zones, pores, bronzage, sueur, mouillé, veines, matière |
| Build › Hair › Settings | couleur, boucles, volume et longueur |
| Build › Body › Settings | curseurs Anny, mesures du corps |
| Build › Skeleton › Settings | retouches du visage |
| Build › calque › Settings | tous les paramètres des moteurs, rangés sous Preset puis More settings |
