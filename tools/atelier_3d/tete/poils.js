// Vrais poils fins (poils.py) : un ruban courbe par poil, couche par couche de peau visible. Quantite par zone, couleur des cheveux ; plus le poil est fin, plus il est clair.
// Un poil plus mince qu'un pixel est dessine d'un pixel de large mais plus transparent : pas de fil de fer de loin.
import * as THREE from 'three';
const S = 5, groupes = ['visage', 'bras', 'jambes'], r = { visage: .5, bras: .5, jambes: .15, densite: 1 }; let U = null, obj = null, racines = null, donnees = null;
export async function charge(info, contre) {
  obj = null; const b = new Float32Array(await (await fetch(info.url)).arrayBuffer()), n = info.n, g = new THREE.InstancedBufferGeometry(), d = new THREE.InstancedInterleavedBuffer(b, 16), at = (nom, t, o) => g.setAttribute(nom, new THREE.InterleavedBufferAttribute(d, t, o)); donnees = b; racines = d;
  at('rac', 3, 0); at('nor', 3, 3); at('sens', 3, 6); at('forme', 4, 9);
  const p = [], ix = []; for (let i = 0; i <= S; i++) { p.push(i / S, -1, 0, i / S, 1, 0); if (i < S) { const a = 2 * i; ix.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); } } g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(ix); g.instanceCount = n;
  U = { col: { value: new THREE.Vector3(...info.couleur) }, part: { value: new THREE.Vector4() }, haut: { value: 800 }, contreL: contre.lum, contreD: contre.dirs, contreC: contre.cols };
  const m = new THREE.ShaderMaterial({ uniforms: U, transparent: true, depthWrite: false, side: THREE.DoubleSide,
    vertexShader: `attribute vec3 rac, nor, sens; attribute vec4 forme; uniform vec3 col; uniform vec4 part; uniform float haut; varying vec3 vT, vP, vC, vN; varying float vA;
void main() { float g = forme.w, q = g < 0.5 ? part.x : g < 1.5 ? part.y : g < 2.5 ? part.z : part.y; float h = fract(forme.z * 91.7); if (q <= 0.0 || h > q) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
  float t = position.x, L = forme.x * 0.001; vec3 lat = cross(nor, sens) * (forme.z - 0.5) * 0.7, p = rac + L * (nor * 0.42 * (t - 0.62 * t * t) + sens * (0.45 * t + 0.5 * t * t) + lat * t * t), dp = nor * 0.42 * (1.0 - 1.24 * t) + sens * (0.45 + t) + lat * 2.0 * t;
  vec4 v = modelViewMatrix * vec4(p, 1.0); vT = normalize(mat3(modelViewMatrix) * dp); vN = normalize(mat3(modelViewMatrix) * nor); float px = 2.0 * -v.z / (projectionMatrix[1][1] * haut), e = forme.y * 1e-6 * (1.0 - 0.75 * t * t), l = max(e, px * 0.9); vA = min(1.0, e / l * 1.6) * (1.0 - 0.5 * t);
  v.xyz += normalize(cross(vT, normalize(-v.xyz)) + 1e-9) * position.y * 0.5 * l; vP = v.xyz; float fin = 1.0 - clamp((forme.y - 14.0) / 45.0, 0.0, 1.0); vec3 clair = mix(col, vec3(0.62, 0.42, 0.25), 0.55); vC = mix(col * 1.2, clair, fin * (0.6 + 0.4 * fract(forme.z * 13.3))); gl_Position = projectionMatrix * v; }`,
    fragmentShader: `varying vec3 vT, vP, vC, vN; varying float vA; uniform vec3 contreD[2], contreC[2]; uniform float contreL;
void main() { vec3 t = normalize(vT), v = normalize(-vP), l = normalize(vec3(0.35, 0.7, 0.8)); float d = dot(t, l), f = 0.55 + 0.45 * smoothstep(-0.2, 0.7, dot(normalize(vN), l)); vec3 c = vC * f * (0.35 + 0.75 * sqrt(max(0.0, 1.0 - d * d))) + 0.10 * pow(max(0.0, 1.0 - pow(dot(t, normalize(l + v)), 2.0)), 30.0) * f; float a = vA;
  if (contreL > 0.5) { c *= 0.10; for (int i = 0; i < 2; i++) { vec3 b = normalize((viewMatrix * vec4(contreD[i], 0.0)).xyz); float s = sqrt(max(0.0, 1.0 - dot(t, b) * dot(t, b))), o = smoothstep(-0.35, 0.25, dot(normalize(vN), b)); c += contreC[i] * o * s * mix(vC, vec3(1.0), 0.45) * (0.8 + 4.0 * pow(max(0.0, dot(b, -v)), 2.0)); } a = min(1.0, a * 1.6); }
  gl_FragColor = vec4(c, a);
  #include <colorspace_fragment>
}` });
  obj = new THREE.Mesh(g, m); obj.frustumCulled = false; obj.renderOrder = 2.5; const w = new THREE.Vector2(); obj.onBeforeRender = q => { U.haut.value = q.getDrawingBufferSize(w).y; }; regle(); return obj;
}
let vuT = true, vuC = true;
// le duvet suit la couche qui le porte : tete ou corps caches (splats affiches, par exemple), leurs poils aussi
export function montre(tete, corps) { vuT = tete; vuC = corps; regle(); }
export function regle(o) { for (const k of groupes) if (o?.[k] !== undefined) r[k] = Math.min(1, Math.max(0, +o[k] || 0)); if (o?.densite !== undefined) r.densite = Math.min(2, Math.max(0, +o.densite || 0)); const p = [vuT ? r.visage : 0, vuC ? r.bras : 0, vuC ? r.jambes : 0].map(x => Math.min(1,x*r.densite)); U?.part.value.set(...p, 0); if (obj) obj.visible = p[0] + p[1] + p[2] > 0; return { ...r }; }
export const present = () => !!obj;
// le duvet du visage suit l'expression : chaque racine garde son triangle ; l'ordre des sommets du fichier peut etre retourne, on prend celui qui tombe juste
export function suivre(mesh) {
  if (!obj || !mesh) return; const P = mesh.geometry.attributes.position, I = mesh.geometry.index, b = donnees, a = new THREE.Vector3(), q = new THREE.Vector3(); let sens = mesh.userData.poilsSens;
  const lit = (t, w1, w2, s) => { const i = [0, 1, 2].map(k => I.getX(3 * t + (s ? 2 - k : k))); a.set(0, 0, 0); [1 - w1 - w2, w1, w2].forEach((w, k) => a.addScaledVector(q.fromBufferAttribute(P, i[k]), w)); return a; };
  if (sens === undefined) { const e = [0, 0]; let n = 0; for (let k = 0; k < b.length && n < 200; k += 16) if (b[k + 13] >= 0) { n++; for (const s of [0, 1]) e[s] += lit(b[k + 13], b[k + 14], b[k + 15], s).distanceTo(q.set(b[k], b[k + 1], b[k + 2])); } if (Math.min(...e) / Math.max(n, 1) > .004) return; sens = mesh.userData.poilsSens = e[1] < e[0] ? 1 : 0; }
  for (let k = 0; k < b.length; k += 16) if (b[k + 13] >= 0) { lit(b[k + 13], b[k + 14], b[k + 15], sens); b[k] = a.x; b[k + 1] = a.y; b[k + 2] = a.z; } racines.needsUpdate = true;
}
