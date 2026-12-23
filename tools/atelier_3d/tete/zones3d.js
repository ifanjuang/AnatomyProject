// Zones du visage sur la tete 3D : survol, choix au toucher, et vignettes de chaque forme possible (l'ecart en couleur).
import * as THREE from 'three';
const LUM = 'float l = 0.55 + 0.45 * clamp(dot(normalize(n), normalize(vec3(0.3, 0.4, 1.0))), 0.0, 1.0);';
export function zones3d({ renderer, scene, camera, canvas, tete, maillage, zones, noms, champ, couches, libre }) {
  const Z = { zone: null, survol: null, actif: false, choix: null, passe: null };
  // --- surbrillance : le meme maillage redessine par dessus, visible dans la zone seulement
  const mH = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2, uniforms: { force: { value: .3 } },
    vertexShader: 'attribute float zone; varying float z; void main() { z = zone; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform float force; varying float z; void main() { float d = (z * 255.0 - 128.0) / 3.0, a = 1.0 - smoothstep(-3.0, 3.0, d); if (a < 0.01) discard; gl_FragColor = vec4(1.0, 0.56, 0.12, a * force); }' });
  const voile = new THREE.Mesh(new THREE.BufferGeometry(), mH); voile.frustumCulled = false; voile.visible = false; voile.renderOrder = 0.2; let voileDe = '';
  function montre() {
    const n = Z.actif && libre() ? Z.survol || Z.zone : null, m = n && maillage(), p = m && zones(n); voile.visible = !!p; if (!p) return;
    const k = n + m.geometry.uuid; if (voileDe !== k) { voileDe = k; voile.geometry = new THREE.BufferGeometry().setAttribute('position', m.geometry.attributes.position).setAttribute('zone', new THREE.BufferAttribute(p, 1, true)).setIndex(m.geometry.index); }
    if (voile.parent !== tete) tete.add(voile);      // hors du groupe du maillage : les expressions deformeraient aussi le voile
    voile.position.copy(m.position); voile.quaternion.copy(m.quaternion); voile.scale.copy(m.scale); mH.uniforms.force.value = Z.survol ? .34 : .2;
  }
  const ray = new THREE.Raycaster();
  function sous(e) {
    const m = maillage(); if (!m) return null; const b = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), camera); m.geometry.computeBoundingSphere();
    const h = ray.intersectObject(m, false)[0]; if (!h) return null; let r = null, d = 128 + 3 * 6;      // 6 mm de marge au bord des zones ; oreilles et cou : rien
    for (const n of noms()) { const p = zones(n), v = p && Math.min(p[h.face.a], p[h.face.b], p[h.face.c]); if (p && v < d) { d = v; r = n; } } return r;
  }
  let depart = null, img = 0;
  canvas.addEventListener('pointerdown', e => { depart = e.isPrimary && !e.button ? { x: e.clientX, y: e.clientY, t: performance.now() } : null; });
  canvas.addEventListener('pointerup', e => { const d = depart; depart = null; if (!d || !Z.actif || !libre() || Math.hypot(e.clientX - d.x, e.clientY - d.y) > 6 || performance.now() - d.t > 500) return; const n = sous(e); if (n) Z.choix?.(n); });      // glisser tourne, toucher choisit
  canvas.addEventListener('pointermove', e => { if (!Z.actif || !libre() || e.pointerType === 'touch' || e.buttons) return; cancelAnimationFrame(img); img = requestAnimationFrame(() => { const n = sous(e); if (n !== Z.survol) { Z.survol = n; canvas.style.cursor = n ? 'pointer' : ''; montre(); } Z.passe?.(n, e.clientX, e.clientY); }); });
  canvas.addEventListener('pointerleave', () => { cancelAnimationFrame(img); if (Z.survol) { Z.survol = null; montre(); } Z.passe?.(null); canvas.style.cursor = ''; });

  // --- vignettes : une geometrie par forme, gardee ; chaque zone n'en montre que son morceau
  const mV = new THREE.ShaderMaterial({ vertexShader: 'attribute float ecart, zone; varying vec3 n; varying float e, z; void main() { e = ecart; z = zone; n = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `varying vec3 n; varying float e, z; void main() { ${LUM} float m = 1.0 - smoothstep(-4.0, 4.0, (z * 255.0 - 128.0) / 3.0), k = clamp((abs(e) - 0.3) / 2.7, 0.0, 1.0) * m; vec3 c = mix(vec3(0.5), e > 0.0 ? vec3(1.0, 0.25, 0.013) : vec3(0.028, 0.274, 1.0), sqrt(k) * 0.85); gl_FragColor = vec4(c * l, 1.0);\n#include <colorspace_fragment>\n }` });
  const mP = new THREE.ShaderMaterial({ uniforms: { map: { value: null } }, vertexShader: 'varying vec2 v; varying vec3 n; void main() { v = uv; n = normalMatrix * normal; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }', fragmentShader: `uniform sampler2D map; varying vec2 v; varying vec3 n; void main() { ${LUM} gl_FragColor = vec4(texture2D(map, v).rgb * l, 1.0);\n#include <colorspace_fragment>\n }` });
  const lot = new THREE.Mesh(new THREE.BufferGeometry(), mV), camV = new THREE.PerspectiveCamera(22, 260 / 226, .01, 5), LV = 520, HV = 452; lot.frustumCulled = false; let G = {}, de = null, cible = null, tampon;
  function lisse(g) { g.computeVertexNormals(); const p = g.attributes.position.array, n = g.attributes.normal, S = new Map(); for (let i = 0; i < n.count; i++) { const k = `${p[3 * i].toFixed(6)},${p[3 * i + 1].toFixed(6)},${p[3 * i + 2].toFixed(6)}`, s = S.get(k); if (s) s.push(i); else S.set(k, [i]); } for (const L of S.values()) if (L.length > 1) { let x = 0, y = 0, z = 0; for (const i of L) { x += n.getX(i); y += n.getY(i); z += n.getZ(i); } const l = Math.hypot(x, y, z) || 1; for (const i of L) n.setXYZ(i, x / l, y / l, z / l); } }
  function forme(cle, poids) {
    const m = maillage(); if (de !== m) { for (const k in G) G[k].dispose(); G = {}; de = m; } if (G[cle]) return G[cle];
    const P = champ(poids), g = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(P, 3)).setAttribute('uv', m.geometry.attributes.uv).setIndex(m.geometry.index); lisse(g); const b = cle === 'calculee' ? g : forme('calculee', {}), B = b.attributes.position.array, N = g.attributes.normal, e = new Float32Array(N.count);
    for (let i = 0; i < e.length; i++) e[i] = 1000 * ((P[3 * i] - B[3 * i]) * N.getX(i) + (P[3 * i + 1] - B[3 * i + 1]) * N.getY(i) + (P[3 * i + 2] - B[3 * i + 2]) * N.getZ(i)); g.setAttribute('ecart', new THREE.BufferAttribute(e, 1)); return G[cle] = g;
  }
  const SRGB = Uint8ClampedArray.from({ length: 256 }, (_, i) => { const x = i / 255; return 255 * (x < .0031308 ? 12.92 * x : 1.055 * x ** (1 / 2.4) - .055); });
  function photo(fond) {                       // rendu hors ecran, meme encodage que l'ecran
    cible ||= (new THREE.WebGLRenderTarget(LV, HV, { type: THREE.UnsignedByteType })); tampon ||= new Uint8Array(LV * HV * 4);
    const m = maillage(), garde = [], ref = renderer.getRenderTarget(), cc = renderer.getClearColor(new THREE.Color()), ca = renderer.getClearAlpha(), oeil = o => { for (const [k, c] of Object.entries(couches())) if (!k.startsWith('coin') && !k.startsWith('cornee')) { garde.push([c, c.visible]); c.visible = false; } };
    oeil(); for (const o of scene.children) if (o.isLine || o.isLineLoop) { garde.push([o, o.visible]); o.visible = false; } const v = voile.visible; voile.visible = false; tete.add(lot); lot.position.copy(m.position); lot.quaternion.copy(m.quaternion); lot.scale.copy(m.scale);
    renderer.setRenderTarget(cible); renderer.setClearColor(fond, 1); renderer.clear(); renderer.render(scene, camV); renderer.readRenderTargetPixels(cible, 0, 0, LV, HV, tampon); renderer.setRenderTarget(ref); renderer.setClearColor(cc, ca); lot.removeFromParent(); voile.visible = v; for (const [o, x] of garde) o.visible = x;
    const c = document.createElement('canvas'), d = new Uint8ClampedArray(LV * HV * 4); c.width = LV; c.height = HV; for (let y = 0; y < HV; y++) d.set(tampon.subarray((HV - 1 - y) * LV * 4, (HV - y) * LV * 4), y * LV * 4); for (let i = 0; i < d.length; i += 4) { d[i] = SRGB[d[i]]; d[i + 1] = SRGB[d[i + 1]]; d[i + 2] = SRGB[d[i + 2]]; d[i + 3] = 255; } c.getContext('2d').putImageData(new ImageData(d, LV, HV), 0, 0); return c;
  }
  function viser(p, c, dist, lacet = 24) { const a = lacet * Math.PI / 180, o = tete.matrixWorld; camV.up.set(0, 1, 0).transformDirection(o); camV.position.set(c.x + Math.sin(a) * dist, c.y + .03 * dist, c.z + Math.cos(a) * dist).applyMatrix4(o); camV.lookAt(c.clone().applyMatrix4(o)); camV.updateMatrixWorld(); }
  function vignette(cle, poids, zone) {        // rend { image, mm } : ecart moyen dans la zone
    const g = forme(cle, poids), p = zones(zone); if (!p) return null; const P = g.attributes.position.array, e = g.attributes.ecart.array, b = new THREE.Box3(), v = new THREE.Vector3(); let s = 0, k = 0, mx = 0;
    for (let i = 0; i < p.length; i++) if (p[i] < 128) { v.fromArray(P, 3 * i); if (v.x > -.012 || zone === 'nez' || zone === 'crane') b.expandByPoint(v); s += Math.abs(e[i]); mx = Math.max(mx, Math.abs(e[i])); k++; }
    const c = b.getCenter(new THREE.Vector3()), t = b.getSize(new THREE.Vector3()); g.setAttribute('zone', new THREE.BufferAttribute(p, 1, true)); lot.geometry = g; lot.material = mV; viser(g, c, Math.min(.75, Math.max(.2, 3.6 * Math.max(t.x * .85, t.y, t.z * .6))), zone === 'nez' ? 32 : 26);
    return { image: photo(0x18181c), mm: k ? s / k : 0, max: mx };
  }
  function vignettePeau(tex) { const g = forme('calculee', {}); lot.geometry = g; lot.material = mP; mP.uniforms.map.value = tex; viser(g, new THREE.Vector3(0, .015, -.02), .62, 22); return photo(0x18181c); }
  return { regle: o => { Object.assign(Z, o); if (!Z.actif) { Z.survol = null; canvas.style.cursor = ''; } montre(); }, suivre: montre, vignette, vignettePeau, zone: () => Z.zone };
}
