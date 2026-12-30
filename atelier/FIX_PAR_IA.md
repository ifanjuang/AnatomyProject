# Lancer les fix depuis une IA (ou un serveur MCP)

Tout passe par le serveur local `http://127.0.0.1:8000`. Une IA fait exactement ce que fait l'onglet Fix. Contrat complet : `/openapi.json`.

## Règles

- La génération de base n'est jamais modifiée. Un fix est un élément de plus, rangé sous elle, que l'on active ou coupe.
- Un seul calcul à la fois ; les autres attendent dans la file. Compter environ 6 min par fix de tête.
- Lancer un fix à la fois, regarder le résultat, puis décider du suivant.
- Demander à l'utilisateur avant de lancer un calcul, de créer une version finale ou de retirer un élément.
- Ne rien envoyer hors du poste : ni photo, ni rendu, ni nom de fichier.
- Un fix qui invente (`freeuv`, `remplir_*`, `completer_*`, `peau_avatar`, `kandinsky`, `net`, `sr_photos`) doit être annoncé comme tel. Aucun résultat n'est une mesure.

## Marche à suivre

| Étape | Appel | À lire dans la réponse |
|---|---|---|
| 1. Trouver la tête | `GET /api/{space}` | l'élément avec `head: true`, `generation.moteur` à `gnm` ou `p3d` (tête en maillage), ou `kind: "gs"` avec `generation` (splats), sans `modifier` ni `version` : son `id` est la base |
| 2. Lister les fix possibles | `GET /native` | `headOptions.fixes` : garder ceux dont `moteurs` contient le moteur de la tête ; `photos` : nombre de photos en plus à donner |
| 3. Lancer | `POST /api/{space}/fixes/{base}` avec `{"cles": ["menton"]}` | `nom` : le calcul en cours ; `waiting` : nombre en attente |
| 4. Suivre et ranger | `POST /native/job/{nom}` toutes les 5 s | `phase` : `running`, puis `done` ; `failed` ou `unknown` est un échec, raison dans `code` |
| 5. Passer au suivant | `GET /native/job` | démarre le prochain fix en attente ; `null` quand tout est fini |
| 6. Retrouver le résultat | `GET /api/{space}` | l'élément avec `parent` = base et `modifier` = la clé |
| 7. Choisir les fix actifs | `POST /api/{space}/active/{base}` avec `{"ids": ["..."], "forces": {"...": 60}}` | la liste remplace la précédente ; vide : base seule ; force de 0 à 150 %, facultative ; `order` : tous les fix du haut vers le bas, le premier passe par-dessus |

Dans l'interface, « GNM head 1 » est la première tête GNM de cette liste pour sa photo, « GNM head 2 » la suivante.

L'étape 4 est obligatoire : c'est elle qui copie le résultat dans le workspace. L'interface ouverte dans le navigateur la fait aussi.

Exemple en Python, sans dépendance :

```python
import json, time, urllib.error, urllib.request

def appel(route, corps=None):
    d = None if corps is None else json.dumps(corps).encode()
    q = urllib.request.Request("http://127.0.0.1:8000" + route, d, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(q))

def tetes(space):
    return [(x["id"], x["name"], x["generation"]["moteur"]) for x in appel(f"/api/{space}")
            if x.get("head") and x.get("generation") and not x.get("modifier")]

def fix(space, base, cle):
    appel(f"/api/{space}/fixes/{base}", {"cles": [cle]})
    while suivi := appel("/native/job"):
        if "nom" in suivi:
            try:
                etat = appel("/native/job/" + suivi["nom"], {})
            except urllib.error.HTTPError as erreur:
                if erreur.code not in (404, 409):  # rangé, ou en train de l'être, par l'interface ouverte
                    raise
                etat = {"phase": "running"}
            if etat["phase"] not in ("running", "done"):
                raise RuntimeError(etat)
        time.sleep(5)
    return next(x for x in appel(f"/api/{space}") if x.get("parent") == base and x.get("modifier") == cle)
```

## Clés

Les fix simples sont dans `headOptions.fixes`. Deux familles portent leur choix dans la clé :

- `cheveux_photo` ou `cheveux_<numéro>` : numéros dans `GET /native/coiffures`. Réglages ensuite avec `POST /api/{space}/hair/{id}`.
- `iris_<auto ou 0 à 7>_<photo ou iris>_<pupille 20 à 60>` : par exemple `iris_3_iris_38`. Tête GNM seulement.

## Photos en plus

Les fix avec `photos` (`nez_profil`, `contour_profil`, `peau_photos`) lisent d'autres photos de la même personne : `{"cles": ["nez_profil"], "media": ["<id de photo>"], "frames": 16}`. Une vidéo ou une orbite donne `frames` images. Refus 422 s'il en manque.

## Mélanges

`GET /api/{space}/mix/{id}` liste les paires possibles, `POST /api/{space}/mix` lance celle choisie. Le résultat est une génération de plus, rangée sous A.

## Topologie ou moteur

Chaque fix de `headOptions.fixes` dit ce qu'il corrige : `topologie` vaut `tete` (tête en maillage, GNM ou Pixel3DMM : mêmes points, mêmes UV, les fix s'additionnent) ou `splats` (n'importe quel nuage de splats : le résultat prend la place de la base, un seul actif). `propre: true` signale un fix qui dépend des données d'un moteur précis.

Les fix du moteur de splats sont ailleurs : `engines[].fixes`. Ils refont une génération, avec `POST /api/{space}/generate/{photo}` et `base`.

Un seul élément actif dans chacune de ces familles : zones vides (`freeuv`, `remplir_avatar`, `remplir_facelift`), cheveux, iris, couleur (`peau_photo`, `peau_avatar`), splats.

## Quel fix pour quel défaut

| Défaut vu | Clé à essayer |
|---|---|
| Moitié du visage noire ou vide | `remplir_facelift`, puis `remplir_avatar` |
| Mèches imprimées sur la peau | `meches`, puis `peau_visage` |
| Ombre dure au pli du nez | `nez_peau` |
| Yeux mal ouverts | `paupieres` |
| Bouche, nez ou menton mal placés | `levres_forme`, `nez_forme`, `menton` |
| Joues ou front trop larges ou étroits | `visage_contour` |
| Peau lisse, plastique | `pores`, `grain`, `peau`, puis `kandinsky` |
| Peau trop jaune, trop bleue | `balance` |
| Crâne trop haut sous les cheveux | `crane` |
| Splats vides sur les côtés ou derrière | `completer_facelift`, puis `completer_avatar`, puis `completer_orbite360` (le plus long, tout est généré) |
| Tête en splats complète mais visage peu ressemblant | `visage_sapiens` |
| Visage entier étiré en profondeur, `depth_stretch` au-dessus de 1,1 (Sapiens2 surtout) : à essayer en premier | `recette_profondeur` |
| Visage penché ou tordu en bloc dans sa profondeur (`face_axis`, `refused` vide) | `recette_equerre` |
| Nez trop long ou lèvres trop en avant de profil (Sapiens2 surtout) | `recette_relief` |
| Splats complets mais visage flou ou peu ressemblant | `visage_sapiens`, puis `visage_sharp`, puis `net` |

C'est un ordre d'essai, pas une garantie : comparer toujours avec la base (`ids` vide).

## Refus

- `422` : fix inconnu, ou sans effet sur cette tête. Ne pas insister, le message dit pourquoi.
- `409` : le serveur est occupé, par un calcul ou par l'interface ouverte. Attendre et réessayer.
- `503` : serveur de calcul fermé. Demander à l'utilisateur de lancer l'Atelier.
- `failed` : le suivi se libère seul, la file continue. Montrer la raison à l'utilisateur.
- `unknown` : le serveur de calcul a perdu ce travail et la file reste bloquée. Avec l'accord de l'utilisateur, `DELETE /native/job/{nom}` ; aucun fichier n'est effacé.
- `404` à l'étape 4 : l'interface ouverte a déjà rangé le résultat. Continuer à l'étape 5.
- `403` : appel qui ne vient pas du poste.

## Serveur MCP et labo : quand aucun fix ne suffit

`mcp_server.py` est un serveur MCP local (stdio, aucune dépendance). L'Atelier doit tourner. Pour Claude Code, depuis le dossier `atelier` :

```
claude mcp add atelier-lab -- python mcp_server.py
```

| Outil | Rôle |
|---|---|
| `list_results` | workspaces, puis résultats 3D d'un workspace |
| `diagnose` | mesures par zone, défauts, fix connus, essais déjà faits |
| `fix_guide` | méthode, données reçues par un fix, exemple complet (`GUIDE_LABO.md`) |
| `run_known_fix`, `wait_for_result`, `set_active` | étapes 3 à 7 ci-dessus |
| `try_new_fix` | essaie un fix écrit par l'IA, rangé sous la base avec la mention « Experimental » |
| `check_on_others` | même fix sur d'autres résultats ; vérifie que ce sont d'autres personnes |
| `history`, `read_fix` | essais réussis et ratés, code compris |
| `record_user_verdict` | l'avis de l'utilisateur, jamais celui de l'IA |
| `show_board` | planche face, 3/4, profil, arrière ; coupé par défaut |

- Valable sur les splats placés dans la caméra de la photo : FaceLift, Orbit 360, FlexAvatar, MATCH, Sapiens2, SHARP, et leurs mélanges. Pas encore sur les maillages.
- L'IA reçoit des nombres et des textes, dont les noms des workspaces. Les images de visages restent sur le poste, sauf si l'utilisateur lance le serveur avec `ATELIER_MCP_IMAGES=1`.
- Le code écrit par l'IA tourne dans un programme à part, sur une copie : texte contrôlé, fichiers, réseau et autres programmes refusés, mémoire et durée limitées. Cela arrête les erreurs et les abus courants ; ce n'est pas une prison étanche contre un code malveillant. Ne pas y coller un code d'origine inconnue.
- Les mesures comparent à la tête ajustée sur la photo. C'est une estimation : l'avis de l'utilisateur passe avant.
- Un fix est proposé comme général seulement s'il améliore au moins une autre personne, n'en dégrade aucune, et que deux autres personnes au moins ont été vérifiées. L'ajouter à l'outil reste une décision de l'utilisateur.
- Les essais sont gardés dans `.lab`, à côté des workspaces, hors du dépôt.

Ne sont pas exposés : `open` (lance un logiciel du poste), `replace`, `unload`, `import` et toute suppression.

## Cacher ou garder des éléments, poils fins, expressions

- `POST /api/{espace}/fixes/{id}` accepte aussi `seg_hide_40_hair_glasses` ou `seg_keep_40_face-skin`. Forme : `seg_`, `hide` ou `keep`, seuil d'accord entre les vues en %, puis un à huit mots anglais séparés par `_`, tiret pour un mot composé. Valable sur tout résultat généré, splats ou maillage, et sur un mélange de splats. Sur un maillage, la partie cachée laisse un trou.
- `poils` et `expressions` : têtes GNM et Pixel3DMM seulement. Le dosage passe par `POST /api/{espace}/hair/{id}` et `POST /api/{espace}/morph/{id}` (poids de 0 à 1). La carte « Hair length » se retouche comme une texture, puis `POST /api/{espace}/fuzz/{id}` refait les poils.

## Inspecter une photo ou une vidéo

`POST /api/{espace}/inspect/{id}` avec `tool` : `focal` (photo : rendu SHARP léger pour juger la perspective), `analyse` (moteurs d'image listés par `/native`), `track` (vidéo : points posés sur l'image rendue par `/api/{espace}/frame/{id}?t=`). `POST /api/{espace}/focal/{id}` retient une focale. Les mesures sont estimées, jamais validées.

Les textes d'aide, les liens et les recommandations sont dans `guide.py` ; valeurs par défaut et bornes viennent du serveur de calcul.
