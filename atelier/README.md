# Anatomy Atelier desktop

[Plan de corrections et propositions pour Atelier](PLAN.md) · parcours, compatibilités et critères de vérification.

L’application locale associe React, Three.js et FastAPI. React est la seule interface Atelier. Aucun service du poste n’est accessible depuis GitHub Pages par ce raccordement.

## Démarrage

Depuis ce dossier, avec Node 24, Python 3.12 et uv, exécuter

    npm ci
    npm run build
    uv sync --locked
    uv run --locked python -m pytest -q
    uv run --locked uvicorn server:app --host 127.0.0.1 --port 8000 --no-access-log

Ouvrir http://127.0.0.1:8000. Garder un seul processus sur la boucle locale, sans exposition réseau. Utiliser un dossier de confiance. La racine vaut ~/AnatomyWorkspaces et peut être réglée avec ANATOMY_WORKSPACES. Chaque projet contient Input, Output, Exports et workspace.json. Les médias sont copiés. Les variantes sont écrites dans Input/<nom>/Analyse. La focale est une hypothèse en équivalent 35 mm. Le nuage local accepte une profondeur linéaire 8 bits, blanc à 1, noir absent. Les points sont relatifs.

## Raccordement aux moteurs

Configurer les dépendances décrites dans [Atelier 3D](../tools/atelier_3d/README.md). Lancer en parallèle le serveur historique avec son interpréteur dédié, depuis la racine du dépôt en PowerShell.

    & $env:TETE_WORKER_PYTHON -I -u tools/atelier_3d/tete/atelier.py 8780

L’interface trouve le serveur seule, avec un nouvel essai toutes les 5 secondes. Une photo ou variante peut lancer GNM, Pixel3DMM ou les moteurs autonomes prêts annoncés par /api/moteurs_splats. Les paramètres de type chemin restent côté moteur. Chaque envoi dépose une copie sous un nouvel identifiant. Le calcul se poursuit sur le serveur historique. Une génération à la fois est suivie dans .generation.json à la racine des workspaces. React synchronise le résultat dans Output du workspace de départ, même après changement de workspace. Si le navigateur est fermé, la synchronisation reprend au prochain démarrage de l’interface. Les paramètres archivés sont ceux demandés. « Récupérer un ancien calcul », sous les générations, copie un résultat antérieur dans le workspace ouvert.

En cas d’interruption, Réessayer reprend la synchronisation sans relancer le calcul. Retirer le suivi conserve les fichiers et ne stoppe pas le worker. Le serveur historique expose un seul état global. Si celui-ci a changé, le suivi recherche le nom exact de la scène terminée dans /api/personnes. La génération multi-photo, les morphs, les raccords, les traitements avancés et la file restent à migrer depuis les scripts.

Le viewer charge les GLB autonomes, PLY de points et fichiers .splat avec Spark. Les repères ne sont pas recalés entre deux sujets. Fix enregistre la transformation de scène dans le workspace. Cette transformation ne modifie ni le maillage ni les entrées natives. Le rendu GS conserve ses couleurs.

Sur le maillage de tête principal, Fix → Topologie appelle le calcul MHR ou MetaHuman du serveur historique. Il faut une tête calculée, ses données caméra, les photos ou l’albedo et les gabarits installés. La conversion utilise le dossier natif actuel. Elle remplace la cible native après confirmation et copie le résultat dans un nouveau dossier Output. Elle ne s’applique pas aux maillages arbitraires.

## Logiciels du poste

Définir les variables avant de démarrer FastAPI. Exemple PowerShell à adapter aux logiciels installés

    $env:ANATOMY_EDITORS = '{"Krita":"C:\\Program Files\\Krita (x64)\\bin\\krita.exe"}'

Le choix d’éditeur apparaît à la sélection d’une map. Éditer une copie crée un fichier dans Exports et l’ouvre sans interpréteur de commandes. Réimporter la copie avec Remplacer en conservant taille et canaux. Les versions précédentes restent disponibles. Les cartes albedo, normal et roughness remplacées sont appliquées au maillage parent dans Three.js. Les autres cartes sont consultables et versionnées. Le GLB intégré et le dossier natif restent intacts.

Pour un viewer UE5 déjà construit acceptant le chemin d’un GLB en premier argument, définir ANATOMY_UE_VIEWER avec le chemin absolu de son exécutable. Seul un clic sur Preview UE5 lance le programme. Aucun viewer Unreal n’est fourni dans ce dossier.

## Diagnostic et assistance IA

Le bouton Journal affiche les requêtes locales et les dernières lignes du worker. Les journaux du worker peuvent contenir des chemins privés. atelier.log dans la racine des workspaces utilise une rotation de 1 Mo avec trois sauvegardes. Il contient l’heure, une référence renvoyée dans X-Request-ID, la méthode, le modèle de route, le code HTTP et la durée. Les corps de requêtes ne sont pas journalisés.

La documentation interactive est sur http://127.0.0.1:8000/docs et le contrat JSON sur /openapi.json. Pour une IA qui conseille des corrections, transmettre uniquement le JSON du lien Contexte IA sur l’élément sélectionné ou limiter son client à GET /assistant/{space}/{key}. Cette route retourne type, moteur, pose, actions disponibles et, pour une tête compatible, schéma des réglages de conversion. Elle ne transmet aucun fichier. Exemple de consigne pour l’assistant

> Propose une correction parmi les actions compatibles. Pour chaque changement, donne le paramètre, la valeur actuelle si connue, la valeur proposée, la raison et le contrôle visuel. Indique les données manquantes. L’utilisateur valide les modifications dans Atelier.

Le serveur complet comporte aussi des routes d’écriture et de lancement local. Il ne faut pas le publier ni le connecter intégralement à un agent distant. Aucun envoi vers une IA n’est automatique. Pour une IA locale autorisée à lancer des fix, suivre [Fix par une IA](FIX_PAR_IA.md).

[Suivi consolidé des chantiers et critères de validation](SUIVI.md)
