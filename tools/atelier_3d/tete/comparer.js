// Comparaison de deux formes sur la meme tete : ou l'une depasse, elle montre sa couleur ; ou elles se touchent, on voit la texture.
import * as THREE from 'three';
export const COULEURS = { a: 0xff8a1e, b: 0x2f8fff };
export function comparer({ tete, maillage, champ }) {
  // champ(poids) : deplacements (Float32Array) des sommets du maillage pour ces poids, expression comprise
  let G = null, o = null, etat = null, nb = 0;
  const S = `varying vec2 v; varying vec3 n; varying float e; `, U = { map: { value: null }, seuil: { value: 2 }, force: { value: .85 }, ca: { value: new THREE.Color(COULEURS.a) }, cb: { value: new THREE.Color(COULEURS.b) }, avecTexture: { value: 1 } };
  const lum = 'float l = 0.55 + 0.45 * clamp(dot(normalize(n), normalize(vec3(0.3, 0.4, 1.0))), 0.0, 1.0);';
  const mE = new THREE.ShaderMaterial({ uniforms: U, vertexShader: S + 'attribute float ecart; void main() { v = uv; e = ecart; n = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: S + `uniform sampler2D map; uniform float seuil, force, avecTexture; uniform vec3 ca, cb; void main() { ${lum} vec3 t = mix(vec3(0.5), texture2D(map, v).rgb, avecTexture); float k = clamp((abs(e) - 0.15 * seuil) / (0.85 * seuil), 0.0, 1.0); vec3 c = mix(t, e > 0.0 ? ca : cb, sqrt(k) * force); gl_FragColor = vec4(c * l, 1.0); #include <colorspace_fragment>\n }`.replace(' #include', '\n#include') });
  const uni = c => new THREE.ShaderMaterial({ uniforms: { c: { value: new THREE.Color(c) } }, vertexShader: 'attribute float ecart; varying vec3 n; varying float e; void main() { e = ecart; n = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: `uniform vec3 c; varying vec3 n; varying float e; void main() { ${lum} gl_FragColor = vec4(mix(vec3(0.45), c, smoothstep(0.05, 0.25, abs(e))) * l, 1.0);\n#include <colorspace_fragment>\n }` }), mA = uni(COULEURS.a), mB = uni(COULEURS.b);
  function normales(g) { g.computeVertexNormals(); const p = g.attributes.position, n = g.attributes.normal, S_ = new Map(); for (let i = 0; i < p.count; i++) { const k = p.getX(i).toFixed(6) + p.getY(i).toFixed(6) + p.getZ(i).toFixed(6), s = S_.get(k); if (s) { s.v.x += n.getX(i); s.v.y += n.getY(i); s.v.z += n.getZ(i); s.i.push(i); } else S_.set(k, { v: new THREE.Vector3(n.getX(i), n.getY(i), n.getZ(i)), i: [i] }); } for (const { v, i } of S_.values()) { v.normalize(); for (const j of i) n.setXYZ(j, v.x, v.y, v.z); } }      // sommets dedoubles aux coutures : une seule normale
  function geo(P, g0) { const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(P, 3)); g.setAttribute('uv', g0.attributes.uv); g.setIndex(g0.index); normales(g); return g; }
  function fermer() { if (!G) return; G.removeFromParent(); G.traverse(x => x.geometry?.dispose()); G = null; if (o) o.visible = true; o = null; etat = null; }
  function montre({ a, b, mode = 'ecart', seuil = 2, texture = true }) {      // a, b : { poids, base } ; rend un bilan en mm
    if (G) { G.removeFromParent(); G.traverse(x => x.geometry?.dispose()); } o = maillage(); if (!o) return null; const PA = champ(a), PB = champ(b), gA = geo(PA, o.geometry), gB = geo(PB, o.geometry), nA = gA.attributes.normal, N = PA.length / 3, e = new Float32Array(N); let s = 0, m = 0, r = 0, k = 0;
    for (let i = 0; i < N; i++) { const x = PA[3 * i] - PB[3 * i], y = PA[3 * i + 1] - PB[3 * i + 1], z = PA[3 * i + 2] - PB[3 * i + 2]; e[i] = 1000 * (x * nA.getX(i) + y * nA.getY(i) + z * nA.getZ(i)); if (Math.hypot(x, y, z) > 2e-5) { k++; s += Math.abs(e[i]); } m = Math.max(m, e[i]); r = Math.min(r, e[i]); }
    G = new THREE.Group(); U.map.value = o.userData.modes.pbr.map || o.userData.modes.pbr.userData.orig.map; U.seuil.value = seuil; U.avecTexture.value = texture ? 1 : 0;
    gA.setAttribute('ecart', new THREE.BufferAttribute(e, 1)); gB.setAttribute('ecart', gA.attributes.ecart);
    if (mode === 'deux') { G.add(new THREE.Mesh(gA, mA), new THREE.Mesh(gB, mB)); } else { G.add(new THREE.Mesh(gA, mE)); gB.dispose(); }
    G.traverse(x => { x.frustumCulled = false; }); o.parent.add(G); G.position.copy(o.position); G.quaternion.copy(o.quaternion); G.scale.copy(o.scale); o.visible = false; etat = { moyen: k ? s / k : 0, sort: m, rentre: -r }; return etat;
  }
  return { montre, fermer, actif: () => !!G, COULEURS };
}
