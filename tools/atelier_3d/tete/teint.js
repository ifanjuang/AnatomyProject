// Rougeur (sang) et bronzage (melanine) de la peau, en direct, tete et corps. Table de couleurs fabriquee par teint.py avec BioSkin ; l'export applique la meme.
// Duvet : poils tres fins, rendus par un voile clair sur les bords (sheen), pas de geometrie.
import * as THREE from 'three';
const N = 33, U = { teintLut: { value: null }, teintYeux: { value: null }, teintP: { value: new THREE.Vector4() }, teintBord: { value: 0 }, teintEau: { value: new THREE.Vector2() } }, reglages = { rougeur: 0, bronzage: 0, duvet: 0, mouille: 0, sueur: 0 }, peaux = new Set();
export const pret = Promise.all([fetch('/teint_lut.bin').then(r => { if (!r.ok) throw Error('table de teint absente'); return r.arrayBuffer(); }), new THREE.TextureLoader().loadAsync('/teint_yeux.png')]).then(([b, y]) => {
  const t = new THREE.Data3DTexture(new Uint16Array(b), N, N, N * 4); t.type = THREE.HalfFloatType; t.format = THREE.RGBAFormat; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; U.teintLut.value = t; y.flipY = false; y.needsUpdate = true; U.teintYeux.value = y; return true;
}).catch(e => { console.warn('teint :', e.message); return false; });
const GLSL = `uniform highp sampler3D teintLut; uniform sampler2D teintYeux; uniform vec4 teintP; uniform float teintBord; uniform vec2 teintEau; float teintP1;
float teintH(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float teintGoutte(vec2 uv, float n, float part) { vec2 q = uv * n, c = floor(q); float h = 0.0; for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++) { vec2 g = c + vec2(x, y); float r = teintH(g); if (r > part) continue; vec2 o = g + 0.25 + 0.5 * vec2(teintH(g + 7.3), teintH(g + 3.1)); float ra = 0.16 + 0.26 * teintH(g + 9.7), d = length(q - o) / ra; float b = max(0.0, 1.0 - d * d); h = max(h, b * b * ra * 0.7); } return h / n; }
vec4 teintLit(vec3 s, float vol) { return texture(teintLut, vec3((s.r * 32.0 + 0.5) / 33.0, (s.g * 32.0 + 0.5) / 33.0, (vol * 33.0 + s.b * 32.0 + 0.5) / 132.0)); }
vec3 teintPeau(vec3 c, float garde) { if (teintP.y == 0.0 && teintP.w == 0.0) return c; vec3 q = clamp(c, 0.0, 1.0), s = mix(q * 12.92, 1.055 * pow(max(q, 1e-6), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, q));
  return c * exp2((teintLit(s, teintP.x).rgb * teintP.y + teintLit(s, teintP.z).rgb * teintP.w) * garde); }
`;
const part = t => t >= 0 ? [0, (3 ** (t / 2) - 1) / (3 ** .5 - 1)] : [1, (1 - 3 ** (t / 2)) / (1 - 3 ** -.5)];
export function teinte(m, tete = false) {      // a appeler une fois par materiau, apres ses autres modifications
  if (!m || m.userData.teint) return; m.userData.teint = true; const av = m.onBeforeCompile, cle = m.customProgramCacheKey.call(m), oeil = tete;
  m.onBeforeCompile = (sh, r) => { av?.call(m, sh, r); Object.assign(sh.uniforms, U); sh.fragmentShader = GLSL + sh.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\n diffuseColor.rgb = teintPeau(diffuseColor.rgb, ' + (oeil ? '\n#ifdef USE_MAP\n 1.0 - texture2D(teintYeux, vMapUv).r\n#else\n 1.0\n#endif\n' : '1.0') + ');\n teintP1 = smoothstep(1.12, 1.4, diffuseColor.r / max(diffuseColor.b, 0.001)); diffuseColor.rgb *= 1.0 - 0.16 * teintEau.x * teintP1;')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor *= 1.0 - teintP1 * max(0.55 * teintEau.x, 0.22 * teintEau.y);')
      .replace('#include <clearcoat_normal_fragment_maps>', `#include <clearcoat_normal_fragment_maps>
#if defined( USE_CLEARCOAT ) && defined( USE_MAP )
 float teintG = teintEau.y > 0.0 ? teintP1 * max(teintGoutte(vMapUv, GOUTTES, 0.30 * teintEau.y), teintGoutte(vMapUv + 0.37, GOUTTES * 0.45, 0.10 * teintEau.y)) : 0.0;
 if (teintEau.y > 0.0) { vec3 px = dFdx(-vViewPosition), py = dFdy(-vViewPosition); vec2 dh = vec2(dFdx(teintG), dFdy(teintG)) * TAILLE; vec3 r1 = cross(py, clearcoatNormal), r2 = cross(clearcoatNormal, px); float de = dot(px, r1); vec3 np = normalize(abs(de) * clearcoatNormal - sign(de) * (dh.x * r1 + dh.y * r2)), vd = normalize(vViewPosition); np = normalize(np + vd * max(0.0, 0.35 - dot(np, vd))); clearcoatNormal = normalize(mix(clearcoatNormal, np, 0.75)); }
#endif`.replace(/GOUTTES/g, oeil ? '85.0' : '230.0').replace('TAILLE', oeil ? '0.30' : '0.9'))
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
#if defined( USE_CLEARCOAT ) && defined( USE_MAP )
 material.clearcoat = teintP1 * max(teintEau.x, max(0.40 * teintEau.y, smoothstep(0.00002, 0.0004, teintG))); material.clearcoatRoughness = mix(0.30, 0.12, max(teintEau.x, smoothstep(0.00002, 0.0004, teintG)));
#endif`)
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
#if defined( STANDARD ) && NUM_DIR_LIGHTS > 0
 if (teintBord > 0.0) for (int i = 0; i < NUM_DIR_LIGHTS; i++) { float nl = dot(normal, directionalLights[i].direction); reflectedLight.directDiffuse += teintBord * diffuseColor.rgb * directionalLights[i].color * vec3(0.050, 0.013, 0.006) * RECIPROCAL_PI * smoothstep(-0.30, 0.02, nl) * (1.0 - smoothstep(0.02, 0.35, nl)); }
#endif
`); };      // contre-jour : la lumiere diffuse un peu dans la peau au bord de l'ombre, surtout le rouge
  m.customProgramCacheKey = () => cle + '|teint' + (oeil ? 1 : 0); if (m.isMeshPhysicalMaterial) peaux.add(m); m.needsUpdate = true; duvet();
}
function duvet() { for (const m of peaux) { const v = reglages.duvet, avant = m.sheen > 0; m.sheen = v * .55; m.sheenRoughness = .32; m.sheenColor.setRGB(1, .9, .8); const eau = Math.max(reglages.mouille, reglages.sueur), c0 = m.clearcoat > 0; m.clearcoat = eau > 0 ? 1 : 0; if (avant !== v > 0 || c0 !== eau > 0) m.needsUpdate = true; } }
export function regle(o) {
  for (const k in reglages) if (o?.[k] !== undefined) reglages[k] = Math.min(1, Math.max(k === 'rougeur' || k === 'bronzage' ? -1 : 0, +o[k] || 0)); const [a, p] = part(reglages.rougeur), [b, q] = part(reglages.bronzage); U.teintP.value.set(a, p, 2 + b, q); U.teintEau.value.set(reglages.mouille, reglages.sueur); duvet(); return { ...reglages };
}
export const bord = v => { U.teintBord.value = v; };
export const oublie = () => peaux.clear();
