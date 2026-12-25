// Rougeur (sang) et bronzage (melanine) de la peau, en direct, tete et corps. Table de couleurs fabriquee par teint.py avec BioSkin ; l'export applique la meme.
// Duvet : poils tres fins, rendus par un voile clair sur les bords (sheen), pas de geometrie.
import * as THREE from 'three';
const neutre = () => { const t = new THREE.DataTexture(new Uint8Array([128, 128, 128, 128]), 1, 1); t.needsUpdate = true; return t; };      // cartes de grain facultatives : sans elles, ni relief ni couleur ajoutes (une texture absente se lit noire et assombrissait la tete)
const vide = () => { const t = new THREE.DataTexture(new Uint8Array([0, 0, 0, 255]), 1, 1); t.needsUpdate = true; return t; };
const N = 33, U = { teintLut: { value: null }, teintYeux: { value: null }, teintP: { value: new THREE.Vector4() }, teintBord: { value: 0 },  grainT: { value: neutre() }, grainC: { value: neutre() }, grainK: { value: 1 }, eauT: { value: vide() }, eauP: { value: new THREE.Vector4() }, matR: { value: new THREE.Vector4(.5, 1, 1, 1) }, matS: { value: new THREE.Vector4(.5, 1, 1, 1) }, matP: { value: new THREE.Vector3(1, 1, 1) }, corpsPres: { value: new THREE.Vector3(1, 1, 1) }, corpsLoin: { value: new THREE.Vector3(1, 1, 1) } }, reglages = { rougeur: 0, bronzage: 0, duvet: 0, mouille: 0, sueur: 0, coulures: 0, suivi: .4, grain: .5 }, peaux = new Set();
export const pret = Promise.all([fetch('/teint_lut.bin').then(r => { if (!r.ok) throw Error('table de teint absente'); return r.arrayBuffer(); }), new THREE.TextureLoader().loadAsync('/teint_yeux.png')]).then(([b, y]) => {
  const t = new THREE.Data3DTexture(new Uint16Array(b), N, N, N * 4); t.type = THREE.HalfFloatType; t.format = THREE.RGBAFormat; t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; U.teintLut.value = t; y.flipY = false; y.needsUpdate = true; U.teintYeux.value = y; return true;
}).catch(e => { console.warn('teint :', e.message); return false; });
const GLSL = `uniform highp sampler3D teintLut; uniform sampler2D teintYeux; uniform vec4 teintP; uniform float teintBord; uniform vec4 eauP; uniform vec4 matR, matS; uniform vec3 matP; float teintP1, eauH = 0.0;
vec3 matDose(vec3 c) { if (matP == vec3(1.0)) return c; c = pow(max(c, 0.0), vec3(matP.y)) * matP.x; return clamp(mix(vec3(dot(c, vec3(0.2126, 0.7152, 0.0722))), c, matP.z), 0.0, 1.0); }      // intensite, gamma, saturation de la peau : meme calcul que matieres.py
vec4 teintLit(vec3 s, float vol) { return texture(teintLut, vec3((s.r * 32.0 + 0.5) / 33.0, (s.g * 32.0 + 0.5) / 33.0, (vol * 33.0 + s.b * 32.0 + 0.5) / 132.0)); }
vec3 teintPeau(vec3 c, float garde) { if (teintP.y == 0.0 && teintP.w == 0.0) return c; vec3 q = clamp(c, 0.0, 1.0), s = mix(q * 12.92, 1.055 * pow(max(q, 1e-6), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, q));
  return c * exp2((teintLit(s, teintP.x).rgb * teintP.y + teintLit(s, teintP.z).rgb * teintP.w) * garde); }
`;
const part = t => t >= 0 ? [0, (3 ** (t / 2) - 1) / (3 ** .5 - 1)] : [1, (1 - 3 ** (t / 2)) / (1 - 3 ** -.5)];
for (const [f, k] of [['/grain_peau.png', 'grainT'], ['/grain_couleur.png', 'grainC'], ['/eau.png', 'eauT']]) new THREE.TextureLoader().loadAsync(f).then(t => { t.flipY = false; t.premultiplyAlpha = false; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 8; t.needsUpdate = true; U[k].value = t; }).catch(() => {});
// grain de peau en vraies dimensions (52 mm par motif) sur trois axes du corps, tissu a cotes sur la sous-couche : memes formules que corps_peau.py
const GRAIN = `uniform sampler2D grainT, grainC; uniform float grainK; uniform mat3 normalMatrix; varying vec3 vGP, vGN; vec4 grainV; vec3 grainG;
void grainLit() { vec3 n = normalize(vGN), w = n * n; w *= w; w /= w.x + w.y + w.z; vec3 p = vGP * 1000.0 / 52.0; vec4 a = texture2D(grainT, p.zy) * 2.0 - 1.0, b = texture2D(grainT, p.xz) * 2.0 - 1.0, c = texture2D(grainT, p.xy) * 2.0 - 1.0; grainV = a * w.x + b * w.y + c * w.z; grainG = vec3(b.x * w.y + c.x * w.z, a.y * w.x + c.y * w.z, a.x * w.x + b.y * w.y); }
vec3 grainTeinte() { vec3 n = normalize(vGN), w = n * n; w *= w; w /= w.x + w.y + w.z; vec3 p = vGP * 1000.0 / 104.0; return texture2D(grainC, p.zy).rgb * w.x + texture2D(grainC, p.xz).rgb * w.y + texture2D(grainC, p.xy).rgb * w.z - 0.5; }
// eau : eau.py, 150 mm par motif, posee de face et de cote pour que les coulures descendent. eauP : film, gouttes, coulures, suivi du relief
uniform sampler2D eauT; vec3 eauG = vec3(0.0);
float eauLit(vec2 p) { vec2 e = texture2D(eauT, vec2(p.x, -p.y)).rg; return max(eauP.y > 0.0 ? clamp((e.r - 0.08 - 0.75 * (1.0 - sqrt(eauP.y))) / 0.8, 0.0, 1.0) : 0.0, eauP.z > 0.0 ? 0.6 * clamp((e.g - 0.08 - 0.7 * (1.0 - sqrt(eauP.z))) / 0.7, 0.0, 1.0) : 0.0); }
void eauPose() { if (eauP.y + eauP.z <= 0.0) return; vec3 n = normalize(vGN), w = n * n; w *= w * w; w.y *= 0.0; w /= max(w.x + w.z, 0.02); vec3 p = vGP * 1000.0 / 150.0; const float d = 2.0 / 1024.0;
  if (w.z > 0.02) { float h = eauLit(p.xy); eauH += h * w.z; eauG.x += (eauLit(p.xy + vec2(d, 0.0)) - h) * w.z; eauG.y += (eauLit(p.xy + vec2(0.0, d)) - h) * w.z; }
  if (w.x > 0.02) { vec2 q = p.zy + vec2(0.37, 0.0); float h = eauLit(q); eauH += h * w.x; eauG.z += (eauLit(q + vec2(d, 0.0)) - h) * w.x; eauG.y += (eauLit(q + vec2(0.0, d)) - h) * w.x; }
  eauH *= teintP1; eauG *= teintP1; }
`;
export function teinte(m, tete = false, grain = false) {      // a appeler une fois par materiau, apres ses autres modifications
  if (!m || m.userData.teint) return; m.userData.teint = true; const av = m.onBeforeCompile, cle = m.customProgramCacheKey.call(m), oeil = tete;
  if (grain) m.userData.grain = true;
  m.onBeforeCompile = (sh, r) => { av?.call(m, sh, r); Object.assign(sh.uniforms, U); if (grain) { sh.vertexShader = 'varying vec3 vGP, vGN;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vGP = position; vGN = normal;');
    sh.fragmentShader = GRAIN + sh.fragmentShader.replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
 { vec3 gn = normalize(vGN), t6 = vGP * 1000.0 / 1.6 * 6.2831853; float net = 1.0 - smoothstep(0.25, 0.8, max(fwidth(t6.x), fwidth(t6.y)) / 6.2831853); vec3 cotes = vec3(cos(t6.x) * 0.17, cos(t6.y * 1.3) * 0.10, 0.0) * net, g = grainG * 0.40 * teintP1 + cotes * (1.0 - teintP1); g -= gn * dot(g, gn); normal = normalize(normal + normalMatrix * g * grainK); }`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n grainLit(); { float creux = teintP1 * GPEAU * min(grainK, 3.0); diffuseColor.rgb *= 1.0 + 0.055 * grainV.b * creux; ' + (oeil ? 'diffuseColor.rgb *= exp2(grainTeinte() * 0.45 * creux);' : '') + ' } roughnessFactor = clamp(roughnessFactor + 0.05 + 0.06 * grainV.a * teintP1 * grainK, 0.05, 1.0);')
      .replace('#include <lights_physical_fragment>', '#include <lights_physical_fragment>\n material.specularColor *= 1.0 + 0.24 * grainV.b * teintP1 * grainK;');
    sh.fragmentShader = sh.fragmentShader.replaceAll('GPEAU', oeil ? '((1.0 - texture2D(teintYeux, vMapUv).r) * (1.0 - smoothstep(2.6, 3.8, diffuseColor.r / max(diffuseColor.b, 0.001))))' : '1.0').replace('g = grainG * 0.40 * teintP1 + cotes * (1.0 - teintP1)', oeil ? 'g = grainG * 0.30 * teintP1 * (1.0 - texture2D(teintYeux, vMapUv).r)' : 'g = grainG * 0.40 * teintP1 + cotes * (1.0 - teintP1)'); }
    if (!oeil) { sh.vertexShader = 'attribute float loinCou; varying float vLoin;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vLoin = loinCou;'); sh.fragmentShader = 'varying float vLoin; uniform vec3 corpsPres, corpsLoin;\n' + sh.fragmentShader; }      // raccord au cou : gains poses par peauCorps (studio.html), memes formules que corps_accord.py
    sh.fragmentShader = GLSL + sh.fragmentShader.replace('#include <map_fragment>', '#include <map_fragment>\n' + (oeil ? '' : ' float peauC = clamp((diffuseColor.r / max(diffuseColor.b, 0.001) - 1.12) / 0.28, 0.0, 1.0);') + (oeil ? ' diffuseColor.rgb = matDose(diffuseColor.rgb);' : ' diffuseColor.rgb = mix(diffuseColor.rgb, matDose(diffuseColor.rgb), peauC);') + ' diffuseColor.rgb = teintPeau(diffuseColor.rgb, ' + (oeil ? '\n#ifdef USE_MAP\n 1.0 - texture2D(teintYeux, vMapUv).r\n#else\n 1.0\n#endif\n' : '1.0') + ');' + (oeil ? '' : ' diffuseColor.rgb *= 1.0 + peauC * (mix(corpsPres, corpsLoin, vLoin) - 1.0);') + '\n teintP1 = smoothstep(1.12, 1.4, diffuseColor.r / max(diffuseColor.b, 0.001)); diffuseColor.rgb *= 1.0 - 0.16 * eauP.x * teintP1;')
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n' + (oeil && grain ? ' roughnessFactor = mix(matR.x, clamp(pow(roughnessFactor, matR.w) * matR.z, 0.0, 1.0), matR.y);' : '') + (grain ? ' eauPose();' : '') + ' roughnessFactor *= 1.0 - max(teintP1 * max(0.55 * eauP.x, 0.12 * max(eauP.y, eauP.z)), 0.6 * eauH); diffuseColor.rgb *= 1.0 - 0.05 * eauH;' + (grain ? ' diffuseColor.rgb *= 1.0 + 0.9 * clamp(eauG.y, -0.15, 0.5);' : ''))      /* une goutte fait loupe : sombre en haut, claire en bas */
      .replace('#include <clearcoat_normal_fragment_maps>', `#include <clearcoat_normal_fragment_maps>
#if defined( USE_CLEARCOAT ) && defined( USE_MAP )
 float mouil = teintP1 * max(eauP.x, 0.5 * max(eauP.y, eauP.z));
 #if defined( USE_NORMALMAP_TANGENTSPACE )
 if (mouil * eauP.w > 0.0) { vec3 nf = texture2D(normalMap, vNormalMapUv, 2.5).xyz * 2.0 - 1.0; nf.xy *= normalScale * eauP.w; clearcoatNormal = normalize(mix(clearcoatNormal, normalize(tbn * nf), min(1.0, 2.0 * mouil))); }      // le film suit les creux de la peau, en flou : l'eau les remplit a moitie
 #endif
 EAUN
#endif`.replace('EAUN', grain ? 'if (eauP.y + eauP.z > 0.0) { vec3 gn = normalize(vGN), g = eauG * 3.0; g -= gn * dot(g, gn); vec3 np = normalize(clearcoatNormal - normalMatrix * g), vd = normalize(vViewPosition); clearcoatNormal = normalize(np + vd * max(0.0, 0.2 - dot(np, vd))); }' : ''))
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
#if defined( USE_CLEARCOAT ) && defined( USE_MAP )
 material.clearcoat = teintP1 * max(0.20, max(eauP.x, max(0.28 * max(eauP.y, eauP.z), smoothstep(0.02, 0.35, eauH)))); material.clearcoatRoughness = mix(0.34, 0.12, max(eauP.x, smoothstep(0.02, 0.35, eauH)));
 SPEC
#endif`.replace('SPEC', oeil && grain ? '\n#ifdef USE_SPECULAR_INTENSITYMAP\n { float si = texture2D(specularIntensityMap, vSpecularIntensityMapUv).a; material.specularColor *= mix(matS.x, clamp(pow(si, matS.w) * matS.z, 0.0, 1.0), matS.y) / max(si, 0.02); }\n#endif\n' : ''))
      .replace('#include <lights_fragment_end>', `#include <lights_fragment_end>
#if defined( STANDARD ) && NUM_DIR_LIGHTS > 0
 if (teintBord > 0.0) for (int i = 0; i < NUM_DIR_LIGHTS; i++) { float nl = dot(normal, directionalLights[i].direction); reflectedLight.directDiffuse += teintBord * diffuseColor.rgb * directionalLights[i].color * vec3(0.050, 0.013, 0.006) * RECIPROCAL_PI * smoothstep(-0.30, 0.02, nl) * (1.0 - smoothstep(0.02, 0.35, nl)); OREILLES }
#endif
`.replace('OREILLES', oeil ? '\n#ifdef USE_MAP\n reflectedLight.directDiffuse += teintBord * texture2D(teintYeux, vMapUv).g * directionalLights[i].color * vec3(0.20, 0.034, 0.014) * RECIPROCAL_PI * (0.35 + 0.65 * max(0.0, -nl));\n#endif\n' : '')); };      // contre-jour : la lumiere diffuse un peu dans la peau au bord de l'ombre, surtout le rouge
  m.customProgramCacheKey = () => cle + '|teint' + (oeil ? 1 : 0) + (grain ? 'g' : ''); if (m.isMeshPhysicalMaterial) peaux.add(m); m.needsUpdate = true; duvet();
}
function duvet() { for (const m of peaux) { const v = reglages.duvet, avant = m.sheen > 0; m.sheen = v * .55; m.sheenRoughness = .32; m.sheenColor.setRGB(1, .9, .8); const c0 = m.clearcoat > 0; m.clearcoat = 1;      /* second reflet, plus net et faible : la peau en a deux (gras de surface), un seul fait plastique */ if (avant !== v > 0 || c0 !== true) m.needsUpdate = true; } }
export function regle(o) {
  for (const k in reglages) if (o?.[k] !== undefined) reglages[k] = Math.min(1, Math.max(k === 'rougeur' || k === 'bronzage' ? -1 : 0, +o[k] || 0)); const [a, p] = part(reglages.rougeur), [b, q] = part(reglages.bronzage); U.teintP.value.set(a, p, 2 + b, q); U.grainK.value = reglages.grain * 4; U.eauP.value.set(reglages.mouille, reglages.sueur, reglages.coulures, reglages.suivi); duvet(); return { ...reglages };
}
export const matiere = (rug, spec, coul) => { U.matP.value.set(...coul); U.matR.value.set(...rug); U.matS.value.set(...spec); };
export const raccordCorps = (pres, loin) => { U.corpsPres.value.fromArray(pres); U.corpsLoin.value.fromArray(loin); };
export const bord = v => { U.teintBord.value = v; };
export const oublie = () => peaux.clear();
