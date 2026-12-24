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
| Identité | Cosinus InsightFace, seulement si `TETE_ID_PYTHON` désigne un Python qui a `insightface` (poids à usage non commercial) ; non installé par l'atelier |

`resultats.json` contient aussi le détail par région, le PSNR après ajustement de la couleur, la couverture et la focale retrouvée.

## Limites mesurées

- Essai sur un visage synthétique (maillage canonique MediaPipe, vrai détecteur, rendu CPU) : nez élargi de 60 % et bouche élargie de 25 % ne changent **pas** l'écart global (3,0 à 3,8 % dans les deux cas, soit le bruit du banc) ; les largeurs relevées ne montent que de 4 % (nez) et 6 % (bouche). MediaPipe ramène les visages vers sa moyenne.
- **Sous un point d'écart, le banc ne départage rien.** Il élimine les échecs francs et les décalages nets ; le choix entre deux bonnes têtes se fait sur la planche, ou avec l'identité si elle est installée (non essayée ici).
- L'expression du témoin pénalise tous les moteurs de la même façon, surtout à la bouche et à la mâchoire.
- La structure et le PSNR dépendent de l'éclairage du témoin : à ne comparer qu'à témoin identique.
- Sans GPU, le rendu par points est approximatif pour des splats.

## Vérifié / non vérifié

Vérifié en conteneur, sans GPU : chaîne complète avec le détecteur MediaPipe réel sur visages synthétiques, lancement depuis la page, tests automatiques avec pastilles de couleur.

Non vérifié : rendu gsplat, sorties réelles des moteurs (formats, repères, noms de fichiers lus dans leur code seulement), photo réelle, face-alignment, InsightFace.

## Avant le premier banc : diagnostic du poste

```
python -I -X utf8 tools/atelier_3d/tete/diagnostic.py
python -I -X utf8 tools/atelier_3d/tete/diagnostic.py --essai <dossier tête> facelift,lam
```

La première commande ne lance aucun moteur : carte et mémoire libre, disque, versions de Python et de torch, dossiers et scripts manquants, réglages obligatoires. Elle ne vérifie pas les poids. La seconde lance les moteurs cités l'un après l'autre et note durée, pic de mémoire GPU (relevé sur toute la carte : fermer les autres logiciels) et fichiers produits. Le rapport (`<racine>/diagnostic/rapport.md`) contient des chemins du poste : ne pas le publier tel quel.
