# Atelier : vérifications, journal des erreurs, mémoire

**Avant un lancement.** Chaque moteur (externe ou splats internes) est vérifié : paramètres hors bornes ou contradictoires,
réglages sans effet, chemins saisis introuvables, installation et scripts absents, fichiers de la tête manquants, carte
graphique et disque. Une **erreur** refuse le lancement en donnant toutes les raisons ; un **avertissement** est affiché sans
bloquer. « Vérifier avant de lancer » montre le même résultat sans rien démarrer.

**Journal.** Le bouton « Erreurs » montre les refus, échecs de calcul et erreurs de la page, avec un conseil pour les pannes
connues (mémoire, dépendance Python, disque…). Fichier : `<racine>/logs/atelier.log` (2 Mo puis un archivage). Le journal
complet de chaque moteur est dans `<tête>/journaux/`. Ces fichiers contiennent des chemins locaux : ne pas les publier.

**Libérer la mémoire.** Après confirmation : arrêt du calcul en cours, déchargement des modèles de ComfyUI (ce poste
seulement), arrêt des Python de l'atelier restés sur la carte. Les autres logiciels sont listés, jamais arrêtés. La mémoire
d'un calcul est rendue par la fin de son processus ; il n'existe pas de purge générale de la RAM.

**Limites.** La vérification ne contrôle pas le contenu des poids ni les paquets Python d'un moteur (`diagnostic.py` aide),
et ne garantit pas qu'un lancement accepté réussira. Les seuils GPU (4 Go libres) et disque (10 Go) sont indicatifs.
La liste des programmes sur la carte dépend de `nvidia-smi` ; sous Windows la mémoire par programme peut être absente.

## État de l’installation

Le bouton « État de l’installation » d’un moteur externe donne son dossier, la version du dépôt, Python, torch, CUDA, les scripts manquants et les poids attendus par son lanceur. Les poids ne sont vérifiés que pour Face Anything, LAM, InstantGaussianAvatar, GAGAvatar, SAFE-Hair, RealDenseFace et UP2You (présence, sans contrôle du contenu). Rien n’est installé ni téléchargé.
