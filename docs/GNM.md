# GNM (Google) dans l’atelier

Lecture du 25 décembre 2026 de [google/GNM](https://github.com/google/GNM) (Apache 2.0) et des modèles [google/gnm-v4](https://huggingface.co/google/gnm-v4) et [google/gnm-expression-mapper-v4](https://huggingface.co/google/gnm-expression-mapper-v4). La page `google.github.io/GNM` n’était pas joignable depuis la session.

| Élément | Dans l’atelier | Remarque |
|---|---|---|
| GNM Head v4 | oui | forme du visage (`gnm_fit.py`), yeux, bouche, expressions ; venv GNM (Python 3.12) |
| Prédiction (repères, régresseur, ajusteur) | oui | utilisée par `gnm_fit.py` |
| Traducteur d’expressions vers OpenXR | oui | `openxr.py`, à l’export |
| GNM Body (préversion du 21 décembre 2026) | oui | `gnm_corps.py`, au choix à l’étape Corps |
| Variante `OPENXR_HEAD`, conversion OpenXR → GNM | non | pas d’entrée OpenXR dans l’atelier |
| Regard depuis la rotation des yeux, filtres image par image | non | utiles à une animation filmée seulement |
| Échantillonneurs sémantiques (identités, expressions) | non | tirent des visages au hasard : sans intérêt pour la ressemblance |
| Textures UDIM du dépôt, visionneuses, démos | non | textures génériques |
| Extensions Unreal, Blender, convertisseurs FLAME / ARKit / MetaHuman | — | aucun dans le dépôt de Google |

## Choix du moteur de corps (étape Corps)

- **SAM-3D-Body** (défaut) : depuis les photos, raccordé à la tête, texturé, avec habits.
- **GNM Body** : depuis les seules mesures (stature obligatoire ; masse, tours, bras, entrejambe si connus). Corps nu gris en pose en A, tête GNM retirée au-dessus du cou et remplacée par la tête de la personne. **Jonction non fondue** ; pas de photo, de texture, d’habits, de poils ni d’export MetaHuman. Le fichier complet (`corps_gnm.obj`, avec UV) reste dans le dossier de travail.

Vérifié sur le modèle réel (hors atelier) : trois jeux de mesures atteints à 0,1 près, environ 40 s sur CPU. Ces écarts mesurent l’ajustement, pas la ressemblance : la hauteur des tours est un choix de l’atelier, à comparer au ruban. La masse suppose une densité de 1000 kg/m³. Le modèle n’a pas de paramètre de sexe et ses données sont surtout des adultes nord-américains et européens.

## Expressions OpenXR

À l’export, si la tête a des coefficients GNM : `<nom>_openxr.json` contient les 68 paramètres `XR_ANDROID_face_tracking` pour le neutre, chaque curseur, chaque photo et l’expression affichée. Il faut `ai-edge-litert` (ou TensorFlow) dans le venv GNM ; sinon l’export continue et le signale.

## Téléchargements

Au premier usage, dans `<ATELIER_RACINE>/models/gnm/v4_0/` : `gnm_body.npz` (79 Mo) et le traducteur (2,7 Mo), vérifiés par empreinte SHA-256. Hugging Face peut limiter le débit : relancer.

## Non vérifié

Rien n’a été exécuté sous Windows ni sur une tête de l’atelier : raccord au cou, affichage du corps, export.
