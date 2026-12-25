// Matieres : pour chaque carte de la peau, des yeux, des cils, des sourcils et des paupieres, la carte generee, une matiere par defaut ou une image fournie, a melanger.
// En direct a l'ecran ; l'export fait le meme melange (matieres.py, memes valeurs par defaut).
import * as THREE from 'three';
export const CARTES = { peau: ['couleur', 'normal', 'roughness', 'specular', 'sss'], yeux: ['couleur'], cils: ['couleur', 'normal', 'roughness'], sourcils: ['couleur', 'normal', 'roughness'], paupiere: ['couleur', 'normal', 'roughness'] };
export const DEFAUT = { 'peau.roughness': .5, 'peau.specular': .5, 'peau.sss': .5, 'cils.roughness': .45, 'sourcils.roughness': .55, 'paupiere.roughness': .3, 'yeux.couleur': '#e6ded6', 'cils.couleur': '#17100d', 'sourcils.couleur': '#3a2a20', 'paupiere.couleur': '#b8766c' };
const vide = () => { const t = new THREE.DataTexture(new Uint8Array([128, 128, 255, 255]), 1, 1); t.needsUpdate = true; return t; };
let etat = {}, elements = {}, images = {};
export const part = c => { const v = etat[c]; return !v ? 1 : v.src === 'defaut' ? 0 : v.op; };
// intensite, gamma, saturation : appliques a la carte avant le melange avec la matiere par defaut
export const dose = c => { const v = etat[c] || {}; return [v.int ?? 1, 1 / (v.gam ?? 1), v.sat ?? 1]; };
export const image = c => etat[c]?.src === 'perso' ? images[c]?.tex || null : null;
export const lire = () => JSON.parse(JSON.stringify(etat));
export const element = nom => nom.startsWith('coin') ? 'yeux' : nom.startsWith('cils') ? 'cils' : nom.startsWith('sourcils') ? 'sourcils' : nom.startsWith('bord') ? 'paupiere' : null;
export function vider() { etat = {}; elements = {}; for (const k in images) images[k].tex?.dispose(); images = {}; }
export async function regler(o, urls, chargeTex, texAlpha) {      // urls : images fournies presentes sur le disque
  for (const [c, v] of Object.entries(o || {})) {
    const [e, k] = c.split('.'); if (!CARTES[e]?.includes(k)) continue; if (!v) { delete etat[c]; continue; }
    const n = { src: 'genere', op: 1, ...etat[c], ...v }; if (n.src === 'perso') { const u = urls[c]; if (!u) n.src = 'genere'; else if (images[c]?.url !== u) { const t = await (k === 'specular' ? texAlpha(u) : chargeTex(u, k === 'couleur')); if (!t) throw Error('image illisible'); images[c]?.tex.dispose(); images[c] = { url: u, tex: t }; } }
    if (c === 'peau.couleur') { n.src = 'genere'; n.op = 1; } n.op = Math.min(1, Math.max(0, +n.op || 0)); for (const [q, a, b] of [['int', 0, 2], ['gam', .3, 3], ['sat', 0, 2]]) if (n[q] !== undefined) { const w = +n[q]; if (Number.isFinite(w) && w !== 1) n[q] = Math.min(b, Math.max(a, w)); else delete n[q]; }
    if (n.src === 'genere' && n.op === 1 && [n.int, n.gam, n.sat].every(w => w === undefined)) delete etat[c]; else etat[c] = n;
  }
  for (const e in elements) pose(e);
}
function pose(e) {
  for (const x of elements[e] || []) {
    const c = etat[e + '.couleur'], tc = image(e + '.couleur'), u = x.u; u.matC.value.set(c?.teinte || DEFAUT[e + '.couleur']); u.matK.value.set(part(e + '.couleur'), tc ? 1 : 0, part(e + '.roughness'), DEFAUT[e + '.roughness'] ?? .5); u.matA.value.set(...dose(e + '.couleur')); u.matB.value.set(...dose(e + '.roughness')); if (tc) u.matT.value = tc;
    if (!x.pbr) continue; x.m.normalMap = image(e + '.normal') || x.normal; x.m.roughnessMap = image(e + '.roughness') || x.rug; x.m.normalScale.copy(x.force).multiplyScalar(part(e + '.normal') * dose(e + '.normal')[0]); x.m.needsUpdate = true;
  }
}
export function brancher(o, nom) {              // apres les autres modifications du materiau
  const e = element(nom); if (!e) return; const L = elements[e] ||= [];
  for (const k of ['pbr', 'simple', 'unlit', 'unlit_albedo']) {
    const m = o.userData.modes[k]; if (!m || m.userData.matiere) continue; m.userData.matiere = true; const pbr = k === 'pbr', u = { matC: { value: new THREE.Color() }, matT: { value: vide() }, matK: { value: new THREE.Vector4(1, 0, 1, .5) }, matA: { value: new THREE.Vector3(1, 1, 1) }, matB: { value: new THREE.Vector3(1, 1, 1) } }, av = m.onBeforeCompile, cle = m.customProgramCacheKey.call(m);
    m.onBeforeCompile = (sh, r) => { av?.call(m, sh, r); Object.assign(sh.uniforms, u); sh.fragmentShader = 'uniform vec3 matC; uniform sampler2D matT; uniform vec4 matK; uniform vec3 matA, matB;\n' + sh.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\n#ifdef USE_MAP\n if (matK.y > .5) diffuseColor.rgb = texture2D(matT, vMapUv).rgb; diffuseColor.rgb = pow(max(diffuseColor.rgb, 0.0), vec3(matA.y)) * matA.x; diffuseColor.rgb = clamp(mix(vec3(dot(diffuseColor.rgb, vec3(0.2126, 0.7152, 0.0722))), diffuseColor.rgb, matA.z), 0.0, 1.0); diffuseColor.rgb = mix(matC, diffuseColor.rgb, matK.x);\n#endif').replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor = mix(matK.w, clamp(pow(roughnessFactor, matB.y) * matB.x, 0.0, 1.0), matK.z);'); };      // branche en dernier, donc place juste apres la lecture de la carte : l'iris et la lumiere de la photo viennent par-dessus
    m.customProgramCacheKey = () => cle + '|mat'; m.needsUpdate = true; L.push({ m, u, pbr, normal: m.normalMap, rug: m.roughnessMap, force: m.normalScale?.clone() });
  }
  pose(e);
}
