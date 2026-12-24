// Prereglages de lumiere de l'apercu PBR, communs a la vue WebGL (studio.html) et au mode WebGPU (pbr_webgpu.html).
// az : azimut de la lumiere principale (degres, 0 = face a la camera) ; el : hauteur ; env : part du decor ; feux : [couleur, intensite, ecart d'azimut, hauteur]
export const PRESETS = {
  studio:    { nom: 'Studio',            az: 35, el: 30, cle: [0xfff4e8, 2.2], env: 0.55, ciel: 0.15, feux: [[0xdfe8ff, 0.5, -90, 10], [0xffffff, 0.9, 175, 35]] },
  fenetre:   { nom: 'Fenêtre latérale',  az: 70, el: 20, cle: [0xf4f7ff, 2.8], env: 0.30, ciel: 0.10, feux: [] },
  exterieur: { nom: 'Extérieur',         az: 30, el: 55, cle: [0xfff0d6, 3.0], env: 0.35, ciel: 0.90, feux: [] },
  actuel:    { nom: 'Actuel (sans décor)' },
};
export function direction(az, el) { const a = az * Math.PI / 180, e = el * Math.PI / 180; return [Math.sin(a) * Math.cos(e), Math.sin(e), Math.cos(a) * Math.cos(e)]; }
