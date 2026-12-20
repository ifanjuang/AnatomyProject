# Pression locale — effet d’une frontière figée

Essai CPU sur un volume synthétique de 120 × 60 × 60 mm, avec deux régions adjacentes et une base figée. Gmsh 5.0.0 génère les maillages nominaux de 16 et 10 mm, qui comptent respectivement 760 et 2 172 tétraèdres. Newton 1.8.0 / Warp 1.20.0 simule une capsule de rayon 12 mm et de demi-longueur axiale 8 mm. La capsule suit le même trajet de 9 mm à l’aller puis au retour, sur 60 pas à 300 Hz, sans gravité ni friction. La raideur et la densité de chaque région restent identiques entre variantes.

- **Frontière figée**. Seuls les nœuds propres à la zone chargée sont mobiles. La zone voisine et l’interface restent fixes.
- **Domaine élargi**. Les deux zones sont mobiles hors des ancrages de base, avec les mêmes matériaux.
- **Bande de 25 mm**. Seuls les premiers 25 mm de la zone voisine peuvent suivre le contact. Les nœuds au-delà de cette bande et les ancres de base restent fixes. Cette variante est testée au maillage de 10 mm.

Le déplacement vertical est interpolé sur le triangle extérieur situé sous l’axe de la capsule, en coordonnées de repos. Le point de charge est à 30 mm de l’interface au centre et à 12 mm près de la frontière.

| Taille nominale | Point de charge | Frontière figée | Domaine élargi | Bande de 25 mm |
|---|---|---:|---:|---:|
| 16 mm | Centre | 4,00 mm | 4,02 mm | — |
| 16 mm | Près de la frontière | 4,41 mm | 5,05 mm | — |
| 10 mm | Centre | 5,07 mm | 5,12 mm | 5,12 mm |
| 10 mm | Près de la frontière | 4,63 mm | 4,99 mm | 4,98 mm |

Les dix essais terminent leurs 60 pas, avec une dérive des nœuds figés inférieure à 4 nm et des déterminants de déformation positifs. À 10 mm, près de la frontière, le déterminant minimal passe de 0,718 avec la frontière figée à 0,877 avec la bande. La bande reproduit presque le déplacement sous la capsule du domaine élargi et limite la propagation à la zone autorisée. On mesure jusqu’à 3,12 mm de déplacement dans cette bande. La différence au centre entre les deux maillages atteint environ 1 mm. Deux résolutions ne suffisent donc pas à établir une convergence. Il s’agit d’un contact à déplacement prescrit, avec un résultat dépendant du maillage et des paramètres mécaniques synthétiques.

## Comparaison à réaliser dans Chaos Flesh

Le fichier OpenUSD rejoue les six variantes à 10 mm et sert de référence visuelle. `surface-repos.obj` contient l’enveloppe fermée en centimètres, Y vers le haut. Confirmer dans l’éditeur les dimensions de 12 × 6 × 6 cm et la conversion d’axes. Le fichier Gmsh `proxy-10mm.msh` contient les tétraèdres en mètres, les régions 10 et 20 et la base 101.

Dans le build UE5.9 cible, utiliser une collection Chaos Flesh avec les mêmes points, régions et sélections cinématiques si le chemin d’import le permet. Sinon, étiqueter le résultat comme une comparaison des chaînes complètes avec remaillage Dataflow. Pour une première comparaison, reprendre le point à 12 mm de la frontière et les variantes frontière figée et bande. Fixer la base dans les deux cas, puis appliquer le même trajet de capsule et aligner la durée et les échantillons de sortie. Mesurer le déplacement sous la capsule, la compression locale, la dérive des ancres et la propagation dans la zone voisine. Comparer les temps d’exécution dans un essai à part sur la machine cible. [Démarrage Chaos Flesh et contraintes cinématiques](https://dev.epicgames.com/documentation/en-us/unreal-engine/chaos-flesh-quickstart?application_version=5.9)

Ce pilote a été exécuté dans Newton. La scène a été relue avec OpenUSD 26.11. Le chargement de la scène, le calcul Chaos Flesh dans UE5.9 et le transfert aux splats restent à vérifier sur la machine cible. [Référence Newton](NewtonUE.md) · [Revue des briques](UpstreamAnatomyPhysics.md)

Le protocole complémentaire couvre la gravité, l’amortissement par région et les limites entre tissus, crâne et cheveux. [Gravité, amortissement et limites anatomiques](FleshAnatomyPilot.md)
