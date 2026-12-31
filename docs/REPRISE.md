# Reprise : à tester, améliorer, corriger

État au 2026-12-30. Un seul calcul graphique à la fois. Chaque essai est noté (méthode, réglages, résultat) avant le suivant, et chaque aperçu porte ces informations dans l'image. Les photos, noms et chemins locaux restent hors du dépôt.

## Chantier actif — Programme B, anatomie et physique

Travail sur `feat/atelier-english-generate`, sans fusion vers main. Aucun aperçu automatique, uniquement sur demande. Le [bilan détaillé et les commandes](research/FEM_UE5.md) distinguent les résultats CPU, les refus et les étapes Unreal encore à effectuer.

- Réalisé : audit Écorché, compression multicouche, contact symétrique et relâchement dynamique sur volumes synthétiques, transfert indexé depuis une surface locale.
- Réalisé : pilote Anny sur bras, fessier et poitrine, deux morphologies adultes et variantes avec poitrine augmentée. 32 constructions locales acceptées sur 36, quatre refus de poitrine pour tétraèdres retournés. Deux des quatre exports sont identiques car le curseur poitrine ne modifie pas le genre 0. Aucune validation physiologique.
- Vérification CPU avant publication : 42 tests et 3 sous-tests passent sur les modules concernés, dont les tours en hauteur déjà modifiés localement.

Suite mesurée : [volume fermé Anny, modes, gravité et contact](research/ANNY_VOLUME_FERME.md). Le support intérieur reste inféré ; les compartiments et le contact entre deux corps restent ouverts.

### Plan par priorité

1. **Volumes Anny.** Corriger le proxy épais de poitrine augmentée, garder chaque échec, vérifier intersections globales, qualité et convergence avec raffinement. Comparer extrusion actuelle, normales calculées sur le corps complet et tétraédrisation d'un volume fermé. Aucune correction silencieuse des indices de surface.
2. **Physique régionale.** Définir les supports thoraciques et osseux, puis indentation, gravité et relâchement. Suivre pénétration, J, étirements, réaction, affaissement, énergie, retour à l'équilibre et sensibilité au pas de temps. Tester ensuite deux volumes indépendants et asymétriques.
3. **Physiologie adaptable.** Séparer forme, épaisseurs, paramètres passifs et activation. Comparer plusieurs morphologies, charges et épaisseurs avec données réservées. Ajouter glissement entre couches et muscles identifiés après validation des attaches.
4. **MetaHuman et UE5.** Transférer les volumes qualifiés vers une vraie cible MetaHuman en conservant indices et UV. Comparer les mêmes cas en Chaos Flesh natif, avec propriétés par élément et ancres mobiles. Vérifier mécanique, rendu et performance séparément avant réduction ou distillation.

### Inventaire local et GitHub

Les branches historiques `docs/atelier-3d`, `feat/metahuman-template-handoff`, `test/flesh-volume-compression`, `test/held-out-detail` et `work` sont déjà contenues dans `origin/main` au commit `1ab0105`. Leurs worktrees étaient propres. Suppression locale de ces cinq branches et des trois worktrees associés demandée par l'utilisateur, sans nouvelle fusion. Les avancées encore inédites restent sur la branche active et sont publiées avec ce suivi. Aucun modèle, poids, sortie d'expérience ou donnée personnelle ajouté au dépôt.

## Acquis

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

## Reprise des essais en hauteur

Corrections 3 et 4 vérifiées sur CPU uniquement. Depuis `tools/atelier_3d/tete/`, avec le Python du worker, partir d’une sortie InfiniSplat **avant** affinage. Remplacer `SORTIE` par son dossier. Si le tour à 0° est déjà affiné et que `tour/` est conservé, commencer à `guides`.

```sh
python -I orbite360.py nettoie SORTIE garde-tour
python -I entraine_tour.py SORTIE 3000 --garde-tour
python -I tours_hauteur.py guides SORTIE SORTIE/gaussians.ply 30 -30
python -I tours_hauteur.py redessine SORTIE 30
python -I tours_hauteur.py redessine SORTIE -30
python -I tours_hauteur.py entraine SORTIE court 3000 30 -30
```

- Noter les résultats et examiner `gaussians_court.ply` en 3D. Le bilan `entrainement_court.json` donne les dB avant/après par hauteur sur les images réservées et les réglages CrossView. Si `garde` vaut `false`, le PLY de l’essai est une copie du nuage de départ.
- Pour comparer, conserver les mêmes guides et la même graine (4). Sauvegarder les dossiers `cv_30/` et `cv_-30/` hors de la sortie avant de refaire les deux `redessine` avec `--consigne "…"` (phrase originale à retrouver). Ces commandes remplacent les images. Relancer `entraine` avec le nom `long`.
- Témoin à 0° seul, depuis le nuage initial : `python -I tours_hauteur.py entraine SORTIE temoin 6000 --depuis-brut`. Si le premier affinage a été refusé, `gaussians.ply` est déjà le nuage initial, omettre `--depuis-brut`.

## À tester

[Tableaux des essais, réglages lus et incidents](ESSAIS_ORBITE.md)

[Classement des dépôts par domaine et protocole Orbite à cinq hauteurs](research/DEPOTS_PAR_TYPE.md)

Voir les [neuf pistes complémentaires et le protocole FEM réduit pour UE5](research/ATELIER_PISTES.md). Les essais GPU à ±30° restent prioritaires.
Pour la physique, voir les [14 dépôts et les sept cas de comparaison FEM pour UE5](research/FEM_UE5.md).

### Tours en hauteur (`tools/atelier_3d/tete/tours_hauteur.py`)
1. **La version nettoyée du script n'a jamais tourné sur carte graphique** : refaire d'abord ±30° et retrouver les chiffres ci-dessus. L'essai réussi utilisait une phrase longue ; le script envoie le seul mot « crossview », légende d'entraînement du LoRA. Comparer les deux.
2. ±60°, interrompu par une panne de la carte. Comparer comme référence le tour à 0° et le tour à ±30° : le LoRA n'est sans doute pas prévu pour 60° d'un coup. Essayer ±45° si ±60° casse.
3. Témoin : tour à 0° seul, entraîné 6000 pas, pour savoir si le gain d'identité vient des hauteurs ou de la durée.
4. Repartir de zéro (InfiniSplat sur les trois hauteurs) au lieu d'affiner les splats du tour à 0°.
5. Seconde et troisième personne, plusieurs graines.
6. Gros plan du visage et spirale ; 73 images en 1 Mpx contre 124 en 0,4 Mpx.

### Références et tour à 0°
7. Photos de côté du même moment, même coiffure : cas non testé, le seul où elles devraient aider.
8. Vraies photos données à l'entraînement des splats, à leur angle mesuré, avec plus de poids que les images inventées.
9. Dos inversé sur d'autres personnes, plusieurs graines, jugé en 3D.
10. Formats d'origine d'ORB360 : 1024 px × 73 et 1600 px × 22 ; style 360 Orbit en 73 images ; 20 étapes contre 4.
11. ControlNet de profondeur avec références. Agrandissement dans l'espace latent H3, en option, sur la meilleure version.

### Écran
12. Formulaire Orbite : cases des photos de côté, photo de dos, dos inventé, et moteur Orbite 360 en « all photos ». Tests automatiques seulement, jamais essayé à la main.

### Autres pistes
13. TaoMate-RefVSR pour agrandir un tour guidé par des photos : environ 1,9 Go en plus de MiniMax H3 ; adresse des poids à trouver, téléchargement à faire valider.
14. Turbo Fusion léger (808 Mo, à faire valider) contre les turbos actuels.
15. Splats depuis une vraie vidéo ; InfiniSplat v3 et instantgs-vk sur vraies photos.
16. GNM Body ajusté aux photos ; Pixel3DMM et Sapiens2 en multi-vues ; WorldMirror 2 sur vidéo ; fix `peau_photos`.

## À améliorer

1. Tours en hauteur dans l'écran, comme option d'Orbite 360, une fois les points 1 à 5 vérifiés (environ 14 min de plus par tête).
2. Note de cohérence 3D affichée pour chaque tour, avec avertissement si elle est basse.
3. Avertissement si la coiffure ou les habits diffèrent entre les photos de référence.
4. Remplissage de la joue par une vraie photo de profil : en faire un vrai fix. Bon sur deux personnes, faible sur une photo de face surexposée.
5. Pores de vrais scans sur nos cartes de peau, d'après Real skin (code MIT, peaux HSRD-100 en CC BY 4.0) : relief fin et luminance seulement, lèvres et barbe exclues.
6. Nettoyage des splats d'après splat-edit : points flottants, choix par couleur, morceau relié, teinte d'une zone.
7. Tissus mous : muscles Écorché (CC BY-SA 4.0, homme adulte, sans squelette animé ni outil d'ajustement) à recaler sur GNM Body ou MHR.
8. Mix : corps et tête avec alignement automatique, pose et expression comparées, relief zone par zone, pinceau en dernier.
9. Écran : bouton « Not fixed » et juge avant/après dans Fix ; maillages dans le labo de fix ; « Apply » sur un maillage ; autres formats d'export ; réglages GNM et Pixel3DMM manquants.
10. Conversion MHR et MetaHuman avec cheveux, iris, remplissages et déformations.

## À corriger

1. Photo de côté qui réapparaît au dos : aujourd'hui détectée et refusée, cause non trouvée. L'ordre des références ne suffit pas.
2. Angle mesuré d'une photo de côté : 7 à 18° d'écart avec les anciennes mesures sur deux personnes sur trois. Dire lequel est juste.
3. **Corrigé sur CPU** : `tours_hauteur.py entraine` passe les angles et le nom de l’essai à `entraine_tour.principal`.
4. **Corrigé sur CPU** : `entraine_tour.py --garde-tour` conserve `tour/` pour les hauteurs. Le parcours ordinaire le supprime après succès.
5. Focale très courte (28 mm) : plantage dans `flame_outils.pose`.
6. « Remove background » garde les personnes qui touchent le sujet.
7. Défauts connus des moteurs : relief SHARP faux de côté, FaceLift trop large, nez étroit avec UIKA et LAM, taches sombres avec LAM.
8. MetaHuman : paupières trop fermées, 1 à 9 triangles retournés, tête locale dans Unreal.
9. Raccord de cou Anny visible.

## Bloqué

- LHM++, UP2You, PERSONA, Disco4D, ETCH-X : fichiers SMPL-X, inscription personnelle.
- Flash4DGS : plusieurs caméras synchronisées, Linux ou WSL2. ComfyUI-MeRiTA : 27 Go de mémoire graphique, Linux. GTAvatar : Linux.
- Ideogram 4.6 : poids absents (environ 9 Go), téléchargement à valider.

Voir aussi [`atelier/SUIVI.md`](../atelier/SUIVI.md).
