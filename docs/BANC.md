# Banc de comparaison des têtes

`tools/atelier_3d/tete/banc.py` compare ce que produisent les moteurs pour **une même personne**, sur **une photo témoin** qui n'a servi à construire aucune tête. Il sert à écarter les moteurs qui n'apportent rien ; il ne qualifie rien et ne prouve pas la ressemblance.

## Protocole conseillé

1. Un seul sujet, mêmes photos de construction pour tous les moteurs.
2. Une photo témoin mise de côté avant tout calcul : visage dégagé, expression proche du neutre, focale EXIF conservée, angle différent des photos de construction (15 à 45°).
3. Lancer les moteurs, puis le banc.
4. Lire le tableau **et** la planche.
5. Refaire avec une seconde photo témoin avant d'écarter un moteur.

## Usage

Dans l'atelier : étape Photos, marquer la photo « Contrôle » ; étape Visage (modes « Par zone » ou « Expert »), « Banc de comparaison ». La case « Lancer d'abord… » enchaîne les moteurs de visage installés qui n'ont pas encore tourné.

En ligne de commande, avec le Python du worker :

```
python -I -X utf8 tools/atelier_3d/tete/banc.py <dossier tête> <photo témoin> [--actif nom=fichier.ply|obj] [--lancer facelift,uika] [--seulement]
```

Sorties : `<tête>/banc/<photo>/resultats.json` et `planche.jpg` (témoin, puis les sorties de la meilleure à la moins bonne). Elles restent hors du dépôt.

## Classement à l'aveugle

Après un banc, la page montre d'abord les rendus **mélangés, sans noms ni notes** (`aveugle.jpg`). Donnez les lettres du plus ressemblant au moins ressemblant ; les noms et les notes apparaissent ensuite. Le classement est gardé dans `<tête>/banc/classements.jsonl`. C'est le juge à privilégier pour la ressemblance. « Voir les notes sans classer » reste possible, mais le classement qui suivrait ne serait plus aveugle.

Limite : les rendus restent reconnaissables à leur style (splats, maillage gris, sans cheveux).

## Ce qui est comparé

Les splats de l'atelier (FlexAvatar, Sapiens2, SHARP, hybride, MATCH), le maillage exporté, et les fichiers PLY ou OBJ des moteurs externes de visage et de splats. Un moteur qui ne rend que des images ou une vidéo est listé « non comparable ».

Pour chaque sortie : le visage est cherché tout autour de l'objet (repère et unité quelconques), ses repères sont relevés en 3D, la caméra du témoin est retrouvée sur les points peu mobiles (focale EXIF si elle existe), puis les repères sont détectés de nouveau sur le rendu, par la même méthode que sur la photo.

| Colonne | Sens |
|---|---|
| Écart | Écart médian des repères MediaPipe, en % de la distance entre les yeux ; plus petit = mieux |
| Largeurs | Nez, bouche, visage : % de plus ou de moins que la photo ; 0 = identique |
| Structure | Corrélation des détails (LoG) dans le visage ; absente pour un maillage sans couleur |
| 2e juge | face-alignment, si le venv de l'atelier existe |
| Identité | Cosinus ArcFace du témoin contre le rendu : outil local de l’atelier s’il est installé, ou Python désigné par `TETE_ID_PYTHON`. Vide pour un maillage sans couleur |
| Relief | Écart moyen, en degrés, entre les pentes du rendu et celles que Sapiens2 lit sur la photo, sur la peau, au même flou |
| Contour | Distance entre le bord peau / fond de la photo et le bord du rendu, en % de l’écart des yeux ; vide si les cheveux cachent le bord |
| Abîmé | Maillages seulement : % du visage qui fait une arête vive ou manque ; signalé au-delà de 1 % |

`resultats.json` contient aussi le détail par région, le PSNR après ajustement de la couleur, la couverture et la focale retrouvée.

## Limites mesurées

- Essai sur un visage synthétique (maillage canonique MediaPipe, vrai détecteur, rendu CPU) : nez élargi de 60 % et bouche élargie de 25 % ne changent **pas** l'écart global (3,0 à 3,8 % dans les deux cas, soit le bruit du banc) ; les largeurs relevées ne montent que de 4 % (nez) et 6 % (bouche). MediaPipe ramène les visages vers sa moyenne.
- **Sous un point d'écart, le banc ne départage rien.** Il élimine les échecs francs et les décalages nets ; le choix entre deux bonnes têtes se fait sur la planche, ou avec l'identité si elle est installée (non essayée ici).
- L'expression du témoin pénalise tous les moteurs de la même façon, surtout à la bouche et à la mâchoire.
- La structure et le PSNR dépendent de l'éclairage du témoin : à ne comparer qu'à témoin identique.
- Sans GPU, le rendu par points est approximatif pour des splats.

## Essai des notes de relief et de surface

- Joue traversée fabriquée exprès, vue sous trois angles : 1,8 à 2,8 % de surface abîmée, contre 0,65 % au plus pour les autres têtes d'essai. Elle est signalée ; les autres défauts fabriqués ne le sont pas.
- Visage étiré de moitié en profondeur : le relief passe de 11 à 16 degrés à environ 25, il est donc bien vu.
- Nez élargi ou aplati, ou tête d'une **autre personne** : le relief ne change que de 0 à 2 degrés. Il ne prouve donc pas la ressemblance.
- Sur des splats, la surface est granuleuse : l'alerte « abîmé » n'y est pas calculée.
- Le détecteur peut lire un visage à l'envers, et un décor lointain éloigne la recherche : le banc essaie les deux sens et se recale jusqu'à cinq fois. Au-delà de 15 % d'écart, la tête est déclarée mal posée et **n'est pas notée**.
- De profil, la plupart des repères sont devinés : les notes y sont peu fiables, et un maillage gris peut ne pas être reconnu.

## Test de ressemblance (plusieurs photos cachées)

Dans l'atelier : une photo, onglet *Inspect*, *Likeness test*. On coche d'autres photos de la même personne ; toutes les têtes en splats faites depuis la photo sont notées sur chacune. Script : `tete/banc_test.py` (planche, tableau CSV et `resume.json`).

- **Photos écartées** : la même image que l'entrée ou qu'une autre photo du test, un visage non lu, ou une personne qu'ArcFace ne reconnaît pas (moins de 0,30). Une photo donnée à un moteur est refusée comme photo cachée.
- **Ressemblance** : ArcFace du rendu contre la photo cachée, en % de ce qu'obtient la photo d'entrée elle-même. L'âge, l'angle et la lumière de la photo cachée ne pénalisent donc plus la tête seule.
- **Contrôle** : des têtes d'une autre personne notées sur les mêmes photos. Essai sur 32 comparaisons : la bonne tête bat celle d'une autre personne 21 fois sur les repères, 19 fois sur le relief, 32 fois sur la ressemblance. Seule cette dernière dit « c'est la bonne personne ».
- **Peau manquante** : part de la peau visible sur la photo cachée (visage et cou, loin des bords) où le rendu est vide. Elle voit les joues déchirées, qu'ArcFace ne pénalise presque pas.
- **Faux visage** : un visage trouvé dans les cheveux n'est gardé que s'il est encore lu une fois regardé de face.
- **Sens de lecture** : quand les deux sens de lecture du visage tombent juste, l'identité (ou le relief pour un maillage) choisit. Avant cela, des têtes étaient notées à l'envers.
- **Scène complète** (SHARP) : le visage est d'abord cherché depuis la caméra d'origine. Le contour n'est pas noté quand le décor est gardé dans le rendu.
- Limites : de profil, la caméra se retrouve mal et la plupart des têtes ne sont pas notées ; deux à quatre photos par personne ne donnent pas une moyenne solide.

## Vérifié / non vérifié

Vérifié en conteneur, sans GPU : chaîne complète avec le détecteur MediaPipe réel sur visages synthétiques, lancement depuis la page, tests automatiques avec pastilles de couleur.

Vérifié sur poste, avec gsplat, sur cinq personnes et dix-huit photos témoins : Sapiens2, SHARP, FaceLift, FlexAvatar, UIKA, LAM et des maillages GNM, avec face-alignment et ArcFace.

Non vérifié : les autres moteurs, et la fiabilité du classement sur davantage de personnes.

## Avant le premier banc : diagnostic du poste

```
python -I -X utf8 tools/atelier_3d/tete/diagnostic.py
python -I -X utf8 tools/atelier_3d/tete/diagnostic.py --essai <dossier tête> facelift,lam
```

La première commande ne lance aucun moteur : carte et mémoire libre, disque, versions de Python et de torch, dossiers et scripts manquants, réglages obligatoires. Elle ne vérifie pas les poids. La seconde lance les moteurs cités l'un après l'autre et note durée, pic de mémoire GPU (relevé sur toute la carte : fermer les autres logiciels) et fichiers produits. Le rapport (`<racine>/diagnostic/rapport.md`) contient des chemins du poste : ne pas le publier tel quel.
