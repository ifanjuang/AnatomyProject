# Essai sur le poste : aperçu PBR (#47)

Rien de ce qui suit n’a été vu sur un écran réel ni sur une tête de l’atelier. Compter 15 à 30 minutes. Noter le navigateur, la carte graphique et la version de three.js du dossier `web3d`.

## Vue 3D (WebGL)

1. Ouvrir une tête, étape Visage, vue « Rendu », puis **Affichage → Lumière**.
2. Comparer « Studio » et « Actuel ». Attendu : plus de volume et des ombres sous le nez et le menton ; couleurs proches.
3. **Sens du relief** : choisir « Fenêtre latérale », puis « Extérieur » (lumière haute). Les rides et les pores doivent paraître **creux**. S’ils paraissent en bosses, le noter avec une capture : la normal map de l’atelier serait dans l’autre sens.
4. La peau ne doit pas virer au rose du côté à l’ombre.
5. Passer en « Texture seule », puis sur une photo superposée : l’image doit rester comme avant.
6. Cocher « Contre-jour », puis le décocher : retour au préréglage choisi.

## Mode WebGPU

1. **Affichage → Lumière → Ouvrir en mode WebGPU (peau)**. La tête doit s’afficher. Sinon, recopier le message rouge.
2. Bouger un curseur à la fois : diffusion, zones fines, second reflet, creux. Noter ce qui est trop fort ou invisible.
3. **Importer un modèle** (GLB ou FBX avec ses textures), essayer « Visage » et « Personnage entier », puis décocher la reconnaissance de la peau par la couleur et comparer.
4. Tourner la vue : noter les saccades et les bords anormaux.

## À rapporter

| Point | Résultat | Capture |
|---|---|---|
| Studio contre Actuel | | |
| Sens du relief | | |
| Affichage WebGPU | | |
| Réglages à changer | | |
