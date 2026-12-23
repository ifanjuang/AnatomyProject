// Calques de texture : plusieurs textures de peau empilees, chacune avec un mode de melange, une opacite et un masque peint sur la tete 3D.
// Tout se calcule sur la carte graphique, dans l'espace de la texture ; le resultat est la texture affichee, et le meme fichier part dans l'export.
import * as THREE from 'three';
export const MODES = { normal: 'Normal', detail: 'Détail seulement', couleur: 'Couleur seulement', teinte: 'Teinte seulement', eclaircir: 'Éclaircir', assombrir: 'Assombrir', multiplier: 'Multiplier' };
const NUM = Object.keys(MODES), PLEIN = 'varying vec2 v; void main() { v = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }', TM = 1024;
const MELANGE = `precision highp float; uniform sampler2D dessous, calque, masque; uniform float op, lod, cote, voir; uniform int mode; varying vec2 v;
vec3 flou(sampler2D t) { vec3 s = vec3(0.0); float p = 0.0, e = exp2(lod) / cote; for (int y = -2; y <= 2; y++) for (int x = -2; x <= 2; x++) { float g = exp(-0.5 * float(x * x + y * y) / 1.6); s += textureLod(t, v + vec2(x, y) * e * 0.9, lod).rgb * g; p += g; } return s / p; }
void main() { vec3 a = texture2D(dessous, v).rgb, l = texture2D(calque, v).rgb, r = l; const vec3 Y = vec3(0.2126, 0.7152, 0.0722); const float z = 0.004;
  if (mode == 1) r = a * clamp((l + z) / (flou(calque) + z), 0.25, 3.0);
  else if (mode == 2) r = flou(calque) * clamp((a + z) / (flou(dessous) + z), 0.25, 3.0);
  else if (mode == 3) r = l * (dot(a, Y) + z) / (dot(l, Y) + z);
  else if (mode == 4) r = max(a, l); else if (mode == 5) r = min(a, l); else if (mode == 6) r = a * l;
  float m = texture2D(masque, v).r; r = mix(a, clamp(r, 0.0, 1.0), m * op); gl_FragColor = vec4(mix(r, vec3(1.0, 0.3, 0.02), m * voir), 1.0); }`;
const SORTIE = 'uniform sampler2D t; uniform float srgb; varying vec2 v; void main() { vec3 c = clamp(texture2D(t, v).rgb, 0.0, 1.0); gl_FragColor = vec4(srgb > 0.5 ? mix(c * 12.92, 1.055 * pow(max(c, 1e-6), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)) : c, 1.0); }';

export function calques({ zones, renderer, scene, camera, canvas, orbit, maillage, chargeTex, change }) {
  const cam = new THREE.Camera(), quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2)); quad.frustumCulled = false; const sq = new THREE.Scene(); sq.add(quad);
  const mat = (f, u) => new THREE.ShaderMaterial({ uniforms: Object.fromEntries(Object.entries(u).map(([k, value]) => [k, { value }])), vertexShader: PLEIN, fragmentShader: f, depthTest: false, depthWrite: false, blending: THREE.NoBlending });
  const mM = mat(MELANGE, { dessous: null, calque: null, masque: null, op: 1, lod: 4, cote: 1024, voir: 0, mode: 0 }), mS = mat(SORTIE, { t: null, srgb: 0 });
  // pinceau : le maillage est deplie dans l'espace de la texture, chaque texel connait sa position 3D ; le rayon est donc en vrais millimetres et passe les coutures
  const mP = new THREE.ShaderMaterial({ side: THREE.DoubleSide, depthTest: false, depthWrite: false, transparent: true, uniforms: { p0: { value: new THREE.Vector3() }, p1: { value: new THREE.Vector3() }, r: { value: .01 }, doux: { value: .6 }, force: { value: 1 }, face: { value: new THREE.Vector3() } },
    vertexShader: 'varying vec3 q, n; void main() { q = position; n = normal; gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0); }',
    fragmentShader: 'uniform vec3 p0, p1, face; uniform float r, doux, force; varying vec3 q, n; void main() { vec3 d = p1 - p0; float t = clamp(dot(q - p0, d) / max(dot(d, d), 1e-12), 0.0, 1.0), e = distance(q, p0 + t * d); float a = (1.0 - smoothstep(r * (1.0 - doux), r, e)) * force * step(0.0, dot(normalize(n), face)); gl_FragColor = vec4(vec3(a), a); }' });
  const deplie = new THREE.Mesh(new THREE.BufferGeometry(), mP); deplie.frustumCulled = false; const sp = new THREE.Scene(); sp.add(deplie);
  const rt = (n, type, mip) => new THREE.WebGLRenderTarget(n, n, { type, depthBuffer: false, generateMipmaps: mip, minFilter: mip ? THREE.LinearMipmapLinearFilter : THREE.LinearFilter, magFilter: THREE.LinearFilter, anisotropy: mip ? 8 : 1 });
  const passe = (m, cible, s = sq) => { const c = renderer.getRenderTarget(), ac = renderer.autoClear; renderer.autoClear = false; if (m) quad.material = m; renderer.setRenderTarget(cible); renderer.render(s, cam); renderer.setRenderTarget(c); renderer.autoClear = ac; };
  const remplir = (cible, x) => { const c = renderer.getRenderTarget(), k = renderer.getClearColor(new THREE.Color()), a = renderer.getClearAlpha(); renderer.setRenderTarget(cible); renderer.setClearColor(new THREE.Color().setRGB(x, x, x, THREE.LinearSRGBColorSpace), 1); renderer.clear(); renderer.setRenderTarget(c); renderer.setClearColor(k, a); };
  const copier = (de, vers) => { mS.uniforms.t.value = de; mS.uniforms.srgb.value = 0; passe(mS, vers); };
  let N = 0, A, B, fin, base = null, L = [], actif = -1, no = 0, detail = 6, voir = false, avant = null, avantTrait = null; const tous = new Set();      // avant : appele avant chaque changement (historique) ; tous : masques vivants
  const pinceau = { fondu: 12, outil: '', taille: 12, doux: 60, force: 100, miroir: false };

  function compose(masqueVu = voir) {
    if (!base) return; copier(base.tex, A); let a = A, b = B;
    L.forEach((c, i) => { const m = masqueVu && i === actif && pinceau.outil; if (!c.vu && !m) return; const u = mM.uniforms; u.dessous.value = a.texture; u.calque.value = c.tex; u.masque.value = c.masque.texture; u.op.value = c.vu ? c.op / 100 : 0; u.mode.value = NUM.indexOf(c.mode); u.cote.value = N; u.lod.value = Math.max(0, Math.log2(detail * N / 1024 * 1.6)); u.voir.value = m ? .55 : 0; passe(mM, b); [a, b] = [b, a]; });
    copier(a.texture, fin); change?.();
  }
  async function ouvrir(src, etat) {           // src : [{cle, tex}] ; la premiere est la base
    fermer(); base = src[0]; N = Math.min(4096, Math.max(1024, base.tex.image.width)); A = rt(N, THREE.HalfFloatType, true); B = rt(N, THREE.HalfFloatType, true); fin = rt(N, THREE.HalfFloatType, true);
    for (const t of src) { t.tex.generateMipmaps = true; t.tex.minFilter = THREE.LinearMipmapLinearFilter; t.tex.needsUpdate = true; }
    detail = etat?.detail ?? 6; for (const c of etat?.calques || []) { const s = src.find(x => x.cle === c.src); if (!s) continue; ajouter(s, c, false); if (c.masque) { const t = await chargeTex(c.masque, false); if (t) { t.flipY = false; copier(t, L.at(-1).masque); t.dispose(); } } }
    actif = L.length - 1; compose(); return fin.texture;
  }
  const masqueNeuf = () => { const x = rt(TM, THREE.UnsignedByteType, false); tous.add(x); return x; };
  function memoire() { return base && { detail, actif, L: L.map(c => ({ ...c, zones: c.zones && new Set(c.zones) })) }; }
  function rappeler(m) { if (!base || !m) return; detail = m.detail; actif = m.actif; L = m.L.map(c => ({ ...c, zones: c.zones && new Set(c.zones) })); compose(); }
  function menage(memoires) { const u = new Set(L.map(c => c.masque)); for (const m of memoires) for (const c of m?.L || []) u.add(c.masque); for (const x of tous) if (!u.has(x)) { x.dispose(); tous.delete(x); } }
  function ajouter(s, o = {}, dessiner = true) { if (dessiner) avant?.('calque'); s.tex.generateMipmaps = true; s.tex.minFilter = THREE.LinearMipmapLinearFilter; s.tex.needsUpdate = true; const c = { id: ++no, src: s.cle, tex: s.tex, mode: MODES[o.mode] ? o.mode : 'normal', op: o.op ?? 100, vu: o.vu ?? true, masque: masqueNeuf() }; c.plein = !o.masque; remplir(c.masque, 1); L.push(c); actif = L.length - 1; if (dessiner) compose(); }
  function fermer() { pinceau.outil = ''; anneau.visible = false; for (const x of tous) x.dispose(); tous.clear(); for (const x of [A, B, fin]) x?.dispose(); L = []; base = null; actif = -1; }
  function garderMasque() { const c = L[actif]; if (!c) return; avant?.('masque'); const x = masqueNeuf(); copier(c.masque.texture, x); const v = c.masque; c.masque = x; return v; }
  // zone du visage ajoutee ou retiree du masque ; un masque encore plein repart de zero
  const mZ = v => new THREE.ShaderMaterial({ uniforms: { f: { value: Math.max(.6, pinceau.fondu) } }, side: THREE.DoubleSide, depthTest: false, depthWrite: false, transparent: true, blending: THREE.CustomBlending, blendEquation: v ? THREE.MaxEquation : THREE.AddEquation, blendSrc: v ? THREE.OneFactor : THREE.ZeroFactor, blendDst: v ? THREE.OneFactor : THREE.OneMinusSrcColorFactor, vertexShader: 'attribute float zone; varying float z; void main() { z = zone; gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0); }', fragmentShader: 'uniform float f; varying float z; void main() { float d = (z * 255.0 - 128.0) / 3.0; gl_FragColor = vec4(vec3(1.0 - smoothstep(-0.5 * f, 0.5 * f, d)), 1.0); }' });
  function dessineZone(c, nom, met) {
    const m = maillage(), p = zones?.(nom); if (!m || !p) return false; const g = new THREE.BufferGeometry().setAttribute('position', m.geometry.attributes.position).setAttribute('uv', m.geometry.attributes.uv).setAttribute('zone', new THREE.BufferAttribute(p, 1, true)).setIndex(m.geometry.index), t = new THREE.Mesh(g, mZ(met)), s = new THREE.Scene();
    t.frustumCulled = false; s.add(t); passe(null, c.masque, s); t.material.dispose(); return true;
  }
  const refaire = c => { remplir(c.masque, 0); for (const n of c.zones) dessineZone(c, n, true); };      // zones voisines : pas de creux entre elles
  function fondu(v) { const c = L[actif], f = c?.zones?.size && !c.peint; if (f) garderMasque(); pinceau.fondu = v; if (f) { refaire(c); compose(); } }
  function zone(nom) {
    const c = L[actif]; if (!c || !zones?.(nom)) return; garderMasque(); const ote = c.zones?.has(nom), neuf = c.plein; if (neuf) remplir(c.masque, 0); c.peint = !neuf && (c.peint || !c.zones); c.plein = false; c.zones ||= new Set(); if (ote) c.zones.delete(nom); else c.zones.add(nom);
    if (c.peint) dessineZone(c, nom, !ote); else refaire(c); compose();
  }
  function masque(quoi) {
    const c = L[actif]; if (!c) return;
    const v = garderMasque(); c.zones = null; c.peint = false; c.plein = quoi === 'tout'; if (quoi === 'tout') remplir(c.masque, 1); else if (quoi === 'rien') remplir(c.masque, 0);
    else { const m = mat('uniform sampler2D t; varying vec2 v; void main() { gl_FragColor = vec4(1.0 - texture2D(t, v).rgb, 1.0); }', { t: v.texture }); passe(m, c.masque); m.dispose(); }
    compose();
  }
  // --- pinceau
  const ray = new THREE.Raycaster(), anneau = new THREE.LineLoop(new THREE.BufferGeometry().setFromPoints(Array.from({ length: 64 }, (_, i) => new THREE.Vector3(Math.cos(i / 32 * Math.PI), Math.sin(i / 32 * Math.PI), 0))), new THREE.LineBasicMaterial({ color: 0xf6a04d, depthTest: false, transparent: true })); anneau.visible = false; anneau.renderOrder = 99; scene.add(anneau);
  let dernier = null, trait = false, orb = true;
  // --- vue depliee : la texture a plat ; le meme pinceau y peint, en passant par le triangle touche pour retrouver le point sur la tete
  const plat = { actif: false, x: .5, y: .5, zoom: 1, glisse: null }, camP = new THREE.OrthographicCamera(-1, 1, 1, -1, -1, 1), sceneP = new THREE.Scene(), matP = new THREE.MeshBasicMaterial({ toneMapped: false }), feuille = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), matP), etale = new THREE.Mesh(); let etaleDe = null;
  sceneP.background = new THREE.Color(0x16161a); { const u = feuille.geometry.attributes.uv; for (let i = 0; i < u.count; i++) u.setY(i, 1 - u.getY(i)); feuille.position.set(.5, .5, 0); sceneP.add(feuille); }
  const anneauP = new THREE.LineLoop(anneau.geometry, anneau.material); anneauP.visible = false; sceneP.add(anneauP);
  function cadreP() { const b = canvas.getBoundingClientRect(), a = b.width / Math.max(1, b.height), h = .5 / plat.zoom * Math.max(1, 1 / a); camP.left = plat.x - h * a; camP.right = plat.x + h * a; camP.top = plat.y + h; camP.bottom = plat.y - h; camP.updateProjectionMatrix(); camP.updateMatrixWorld(); return b; }
  function dessinePlat() { const m = maillage()?.material; cadreP(); const t = maillage()?.userData.modes.pbr.map; if (matP.map !== t) { matP.map = t; matP.needsUpdate = true; } if (m) renderer.render(sceneP, camP); }
  const surPlat = (e, b = cadreP()) => [camP.left + (e.clientX - b.left) / b.width * (camP.right - camP.left), camP.top - (e.clientY - b.top) / b.height * (camP.top - camP.bottom)];
  function touchePlat(e) {
    const m = maillage(); if (!m) return null; const g = m.geometry, U = g.attributes.uv, P = g.attributes.position; if (etaleDe !== g) { const a = new Float32Array(U.count * 3); for (let i = 0; i < U.count; i++) { a[3 * i] = U.getX(i); a[3 * i + 1] = 1 - U.getY(i); } etale.geometry = new THREE.BufferGeometry().setAttribute('position', new THREE.BufferAttribute(a, 3)).setIndex(g.index); etale.material = new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }); etaleDe = g; }
    const [x, y] = surPlat(e); ray.ray.origin.set(x, y, 1); ray.ray.direction.set(0, 0, -1); const h = ray.intersectObject(etale, false)[0]; if (!h) return null; const f = h.face, V = i => new THREE.Vector3().fromBufferAttribute(P, i), T = i => new THREE.Vector3().fromBufferAttribute(etale.geometry.attributes.position, i), A = [f.a, f.b, f.c], w = THREE.Triangle.getBarycoord(h.point, T(A[0]), T(A[1]), T(A[2]), new THREE.Vector3()); if (!w) return null;
    const v = A.map(V), t = A.map(T), p = new THREE.Vector3().addScaledVector(v[0], w.x).addScaledVector(v[1], w.y).addScaledVector(v[2], w.z), n = v[1].clone().sub(v[0]).cross(v[2].clone().sub(v[0])), n2 = new THREE.Vector3().fromBufferAttribute(g.attributes.normal, A[0]), s3 = n.length(), s2 = t[1].clone().sub(t[0]).cross(t[2].clone().sub(t[0])).length(); n.normalize(); if (n.dot(n2) < 0) n.negate();
    return { p, n, m, plat: h.point, ech: Math.sqrt(s2 / Math.max(s3, 1e-12)) };      // ech : unites de texture par metre, pour dessiner le cercle a la bonne taille
  }
  canvas.addEventListener('wheel', e => { if (!plat.actif) return; e.preventDefault(); e.stopImmediatePropagation(); const a = surPlat(e); plat.zoom = Math.min(24, Math.max(.8, plat.zoom * Math.exp(-e.deltaY * .0015))); const b = surPlat(e); plat.x += a[0] - b[0]; plat.y += a[1] - b[1]; }, { capture: true, passive: false });
  canvas.addEventListener('pointerdown', e => { if (!plat.actif || (pinceau.outil && !e.button && touchePlat(e))) return; e.preventDefault(); e.stopImmediatePropagation(); plat.glisse = surPlat(e); canvas.setPointerCapture(e.pointerId); }, true);
  canvas.addEventListener('pointermove', e => { if (!plat.actif || !plat.glisse) return; e.stopImmediatePropagation(); const b = surPlat(e); plat.x = Math.min(1, Math.max(0, plat.x + plat.glisse[0] - b[0])); plat.y = Math.min(1, Math.max(0, plat.y + plat.glisse[1] - b[1])); }, true);
  for (const t of ['pointerup', 'pointercancel']) canvas.addEventListener(t, () => plat.glisse = null, true);
  function touche(e) { if (plat.actif) return touchePlat(e); const m = maillage(); if (!m) return null; const b = canvas.getBoundingClientRect(); ray.setFromCamera(new THREE.Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), camera); m.geometry.computeBoundingSphere(); const h = ray.intersectObject(m, false)[0]; return h && { p: m.worldToLocal(h.point.clone()), n: h.face.normal.clone(), monde: h.point, m }; }
  function montreAnneau(h) { anneauP.visible = !!h?.plat && !!pinceau.outil; if (anneauP.visible) { anneauP.position.copy(h.plat); anneauP.scale.setScalar(pinceau.taille / 2000 * h.ech); } anneau.visible = !!h && !h.plat && !!pinceau.outil; if (!anneau.visible) return; const nm = h.n.clone().transformDirection(h.m.matrixWorld), s = h.m.getWorldScale(new THREE.Vector3()).x; anneau.position.copy(h.monde); anneau.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), nm); anneau.scale.setScalar(pinceau.taille / 2000 * s); }
  function peindre(h) {
    const c = L[actif]; if (!c) return; c.plein = false; c.peint = true; deplie.geometry = h.m.geometry; const u = mP.uniforms, d = dernier || h.p, eff = pinceau.outil === 'effacer'; u.r.value = pinceau.taille / 2000; u.doux.value = Math.max(.02, pinceau.doux / 100); u.force.value = pinceau.force / 100;
    mP.blending = THREE.CustomBlending; mP.blendEquation = eff ? THREE.AddEquation : THREE.MaxEquation; mP.blendSrc = eff ? THREE.ZeroFactor : THREE.OneFactor; mP.blendDst = eff ? THREE.OneMinusSrcColorFactor : THREE.OneFactor; mP.blendSrcAlpha = THREE.ZeroFactor; mP.blendDstAlpha = THREE.OneFactor; mP.blendEquationAlpha = THREE.AddEquation;
    for (const s of pinceau.miroir ? [1, -1] : [1]) { u.p0.value.set(d.x * s, d.y, d.z); u.p1.value.set(h.p.x * s, h.p.y, h.p.z); u.face.value.set(h.n.x * s, h.n.y, h.n.z); passe(null, c.masque, sp); }
    dernier = h.p; compose();
  }
  const stop = e => { e.preventDefault(); e.stopImmediatePropagation(); };
  canvas.addEventListener('pointerdown', e => { if (!pinceau.outil || e.button) return; const h = touche(e); if (!h) return; stop(e); if (avantTrait?.() === false) return; trait = true; dernier = null; orb = orbit.enabled; orbit.enabled = false; canvas.setPointerCapture(e.pointerId); garderMasque(); peindre(h); }, true);      // hors de la tete : la souris tourne la vue
  canvas.addEventListener('pointermove', e => { if (!pinceau.outil) return; const h = touche(e); montreAnneau(h); if (!trait) return; stop(e); if (h) peindre(h); else dernier = null; }, true);
  for (const t of ['pointerup', 'pointercancel']) canvas.addEventListener(t, e => { if (!trait) return; trait = false; dernier = null; orbit.enabled = orb; surFin?.(); }, true);
  let surFin = null;
  function image(cible, n, srgb) {             // cible -> PNG ; la premiere ligne de la texture est la premiere ligne de l'image
    const o = rt(n, THREE.UnsignedByteType, false); mS.uniforms.t.value = cible.texture; mS.uniforms.srgb.value = srgb ? 1 : 0; passe(mS, o); const p = new Uint8Array(n * n * 4); renderer.readRenderTargetPixels(o, 0, 0, n, n, p); o.dispose(); for (let i = 3; i < p.length; i += 4) p[i] = 255;
    const c = document.createElement('canvas'); c.width = c.height = n; c.getContext('2d').putImageData(new ImageData(new Uint8ClampedArray(p.buffer), n, n), 0, 0); return c.toDataURL('image/png');
  }
  return {
    plat: v => { if (v !== undefined && v !== plat.actif) { plat.actif = v; anneau.visible = anneauP.visible = false; orbit.enabled = !v; } return plat.actif && !!maillage(); }, dessinePlat,
    MODES, ouvrir, fermer, ajouter, masque, zone, fondu, aZone: n => !!L[actif]?.zones?.has(n), pinceau, ouvert: () => !!base, texture: () => fin?.texture, actif: i => { if (i !== undefined) { actif = i; compose(); } return actif; }, detail: v => { if (v !== undefined) { avant?.('detail'); detail = v; compose(); } return detail; }, voir: v => { voir = v; compose(); },
    outil: o => { pinceau.outil = o; if (!o) anneau.visible = anneauP.visible = false; compose(); }, finTrait: f => surFin = f, liste: () => L.map(({ id, src, mode, op, vu }) => ({ id, src, mode, op, vu })),
    estPlein: i => !!L[i ?? actif]?.plein, memoire, rappeler, menage, avant: f => avant = f, avantTrait: f => avantTrait = f, regle: (i, o) => { avant?.('regle' + i + Object.keys(o)); Object.assign(L[i], o); compose(); }, source: (i, s) => { avant?.('source'); s.tex.generateMipmaps = true; s.tex.minFilter = THREE.LinearMipmapLinearFilter; s.tex.needsUpdate = true; L[i].src = s.cle; L[i].tex = s.tex; compose(); },
    retirer: i => { avant?.('retirer'); L.splice(i, 1); actif = Math.min(actif, L.length - 1); compose(); }, bouger: (i, d) => { const j = i + d; if (j < 0 || j >= L.length) return; avant?.('bouger'); [L[i], L[j]] = [L[j], L[i]]; if (actif === i) actif = j; else if (actif === j) actif = i; compose(); },
    exporte: () => { compose(false); const r = { image: image(fin, N, true), etat: { detail, calques: L.map(c => ({ src: c.src, mode: c.mode, op: c.op, vu: c.vu, masque: image(c.masque, TM, false) })) } }; compose(); return r; },
  };
}
