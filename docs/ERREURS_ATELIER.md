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

Le bouton « État de l’installation » d’un moteur externe donne son dossier, la version du dépôt, Python, torch, CUDA, les scripts manquants et les poids attendus par son lanceur. Les poids ne sont vérifiés que pour Face Anything, LAM, InstantGaussianAvatar, GAGAvatar, SAFE-Hair, RealDenseFace et UP2You (présence, sans contrôle du contenu). Cette vérification n’installe ni ne télécharge rien.

## Installer, mettre à jour, réinstaller

Dans « Installation de <moteur> » :

- les outils du poste d’abord (git, pilote NVIDIA, et selon le moteur Python 3.10, CUDA, outils C++, ffmpeg, conda, Docker) : « Installer » passe par `winget` quand il le peut. Ces boutons sont séparés : « Installer ce qui manque » ne touche pas au système. Le pilote NVIDIA, la charge « C++ » de Visual Studio et WSL2 restent à la main ;
- « Vérifier » : dépôt, environnement Python, chaque paquet des `requirements*.txt`, conflits (`pip check`) et poids ;
- « Installer ce qui manque », ou « Réinstaller » quand rien ne manque ; chaque élément a aussi son bouton ;
- les commandes sont affichées avant d’être lancées, le journal est dans `_installation/journaux/` sous le dossier des sorties.

Seuls le dépôt et l’environnement créés par l’atelier sont modifiés. Une installation faite à la main est lue, jamais touchée. Le dépôt est pris au commit relevé le 24 décembre 2026 (`tete/installe.py`). `TETE_PYTHON_BASE` choisit le Python qui crée les environnements.

Recettes reprises des dépôts : FaceLift (torch CUDA 12.4 et paquets de `setup_env.sh`), LAM (torch CUDA 11.8, Python 3.10) ; poids téléchargés pour LAM (3,6 Go) et GAGAvatar (0,8 Go), avec contrôle de la taille. GAGAvatar s’installe par conda : ses paquets restent à installer à la main. Le poids FLAME de GAGAvatar suppose d’accepter la licence FLAME.

Limites : les autres poids ne sont pas téléchargés ; les lignes `git+`, URL ou `-e` d’un requirements restent à installer à la main ; les extensions à compiler restent à la main, ainsi que torch et les scripts `setup` des moteurs sans recette. Aucune installation n’a été essayée avec un vrai moteur.
