// Fusion de deux nuages en direct : chaque curseur agit tout de suite, point par point. Memes calculs que splats_fusion.py (degrade, applique) : le fichier enregistre est ce qui est montre.
// Le masque peint est une image dans le cadre de la photo principale : 128 = neutre, 255 = autre moteur, 0 = tete complete.
export const ZONES = ['front', 'yeux', 'nez', 'pommettes', 'joues', 'levres', 'machoire', 'menton'], DEPART = { mode: 'remplacer', raccord_mm: 20, decalage_mm: 0, douceur: 0, relief: 100, couleur: 100, ...Object.fromEntries(ZONES.map(z => ['z_' + z, 100])) };
const borne = (x, a = 0, b = 1) => x < a ? a : x > b ? b : x;
export function table(champs) { const o = {}; let n = 0; for (const [k, d] of champs) { o[k] = n; n += d; } return { ...o, n }; }

export function degrade(a, i, C, o, m) {       // a : flottants, i : debut du point, C : place de chaque champ, m : { l, h, d } ou null
  let t = borne((a[i + C.s] - o.decalage_mm) / Math.max(o.raccord_mm, .5)), z = 1; const d = o.douceur / 100; t = t * (1 - d) + t * t * (3 - 2 * t) * d;
  for (let k = 0; k < 8; k++) z -= a[i + C.z + k] * (1 - o['z_' + ZONES[k]] / 100);
  let w = t * a[i + C.a] * borne(z); if (!m) return w;
  const x = Math.floor(a[i + C.px] * m.l), y = Math.floor(a[i + C.px + 1] * m.h); if (x < 0 || y < 0 || x >= m.l || y >= m.h) return w;
  const p = (m.d[y * m.l + x] - 128) / 127; return p < 0 ? w * (1 + Math.max(p, -1)) : w + (1 - w) * Math.min(p, 1);
}

export function point(a, i, C, o, m, base, r) { // r : [x, y, z, rouge, vert, bleu, opacite, W]
  const w = degrade(a, i, C, o, m), f = o.relief / 100, k = o.couleur / 100; const u = (1 - w) ** 2 * (1 + 2 * w); let g = 0, dep = 0, rec = 0, op = a[i + C.o];
  if (o.mode === 'adapter') { if (base) { g = a[i + C.p] * w * k; dep = a[i + C.p] * w * f; } else op = 0; }
  else if (base) { g = a[i + C.t] * k; const v = a[i + C.p] * (1 - u), e = a[i + C.e0] - a[i + C.dz] * f * (u + v); rec = v * f; if (e > -.03 && e < .022) op *= 1 - borne(2 * w - 1) * a[i + C.vu]; }
  else { dep = f * u; op *= borne(2 * w) * a[i + C.vu]; }
  for (let c = 0; c < 3; c++) { r[c] = a[i + C.P + c] + a[i + C.D + c] * dep - a[i + C.R + c] * rec; r[3 + c] = borne(a[i + C.c + c] * (1 + (a[i + C.G + c] - 1) * g)); } r[6] = op; r[7] = w; return r;
}

export function fusion({ THREE, SplatMesh, PackedSplats, tete, camera, canvas, orbit, couches }) {
  let j = null, a = null, C = null, mesh = null, P = null, o = { ...DEPART }, m = null, voir = false, prevu = 0, pinceau = null, annule = [], fini = () => {}, visible = false; const r = new Float32Array(8), v = new THREE.Vector3(), s = new THREE.Vector3(), q = new THREE.Quaternion(), c = new THREE.Color();
  function pose() {
    prevu = 0; if (!mesh) return; const n = j.base + j.visage;
    for (let i = 0; i < n; i++) { const b = i * C.n; point(a, b, C, o, m, i < j.base, r); v.set(r[0], r[1], r[2]); s.set(a[b + C.e], a[b + C.e + 1], a[b + C.e + 2]); q.set(a[b + C.q], a[b + C.q + 1], a[b + C.q + 2], a[b + C.q + 3]); c.setRGB(r[3], r[4], r[5]); if (voir) { const w = r[7] * .65 * (o.mode !== 'adapter' && i < j.base ? 0 : 1); c.r += (1 - c.r) * w; c.g += (.42 - c.g) * w; c.b += (.05 - c.b) * w; } P.setSplat(i, v, s, q, r[6] > .004 ? r[6] : 0, c); }
    P.needsUpdate = true; mesh.updateVersion();
  }
  const bientot = () => { prevu ||= requestAnimationFrame(pose); };
  const NOM = 'fusion en direct'; function ferme() { if (mesh) { delete couches()[NOM]; tete.remove(mesh); mesh.dispose?.(); } mesh = P = a = j = null; visible = false; }
  async function charge(u, masque) {
    const J = await (await fetch(u + 'fusion.json?' + Date.now())).json(), A = new Float32Array(await (await fetch(u + 'fusion.bin?' + Date.now())).arrayBuffer()); ferme(); j = J; a = A; C = table(j.champs); P = new PackedSplats({ maxSplats: j.base + j.visage }); mesh = new SplatMesh({ packedSplats: P }); mesh.visible = false; tete.add(mesh); couches()[NOM] = mesh;
    m = { l: Math.ceil(j.cadre[0] / 2), h: Math.ceil(j.cadre[1] / 2) }; m.d = new Uint8ClampedArray(m.l * m.h).fill(128); annule = []; if (masque) await image(masque, false); pose();
  }
  function toile() { const t = document.createElement('canvas'); t.width = m.l; t.height = m.h; return t; }
  async function image(src, alpha = true) {      // alpha : image de l'utilisateur, transparence si elle en a, sinon clarte ; sinon : notre propre masque
    const I = new Image(); I.src = src; await I.decode(); const t = toile(), g = t.getContext('2d', { willReadFrequently: true }); g.drawImage(I, 0, 0, m.l, m.h); const d = g.getImageData(0, 0, m.l, m.h).data; let transp = false; for (let i = 3; i < d.length; i += 4) if (d[i] < 250) { transp = true; break; }
    if (alpha) garde(); for (let i = 0; i < m.d.length; i++) { const x = transp ? d[4 * i + 3] : (d[4 * i] + d[4 * i + 1] + d[4 * i + 2]) / 3; m.d[i] = alpha ? 128 + x * 127 / 255 : x; } bientot();
  }
  const garde = () => { annule.push(m.d.slice()); if (annule.length > 12) annule.shift(); };
  function exporte() { if (m.d.every(x => x === 128)) return null; const t = toile(), g = t.getContext('2d'), I = g.createImageData(m.l, m.h); for (let i = 0; i < m.d.length; i++) { I.data[4 * i] = I.data[4 * i + 1] = I.data[4 * i + 2] = m.d[i]; I.data[4 * i + 3] = 255; } g.putImageData(I, 0, 0); return t.toDataURL('image/png'); }
  // --- pinceau : le point du nuage sous le curseur donne sa place sur la photo, le disque est peint la
  const M = new THREE.Matrix4();
  function vise(e) {
    const R = canvas.getBoundingClientRect(), X = (e.clientX - R.left) / R.width * 2 - 1, Y = 1 - (e.clientY - R.top) / R.height * 2, kx = R.width / 2, ky = R.height / 2; mesh.updateWorldMatrix(true, false); M.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(mesh.matrixWorld); const E = M.elements, n = j.base + j.visage; let mieux = -1, prof = Infinity;
    for (let i = 0; i < n; i++) { const b = i * C.n, x = a[b], y = a[b + 1], z = a[b + 2], w = E[3] * x + E[7] * y + E[11] * z + E[15]; if (w <= 0 || w >= prof || a[b + C.px] > 1 || a[b + C.o] < .3) continue; const dx = ((E[0] * x + E[4] * y + E[8] * z + E[12]) / w - X) * kx, dy = ((E[1] * x + E[5] * y + E[9] * z + E[13]) / w - Y) * ky; if (dx * dx + dy * dy < 30) { prof = w; mieux = b; } }
    return mieux < 0 ? null : [a[mieux + C.px] * m.l, a[mieux + C.px + 1] * m.h];
  }
  function trait(A, B) {
    const R = pinceau.taille / 2 * j.px_mm / 2, d = Math.hypot(B[0] - A[0], B[1] - A[1]), sens = pinceau.outil === 'ajouter' ? 1 : -1, x0 = Math.max(0, Math.floor(Math.min(A[0], B[0]) - R)), x1 = Math.min(m.l - 1, Math.ceil(Math.max(A[0], B[0]) + R)), y0 = Math.max(0, Math.floor(Math.min(A[1], B[1]) - R)), y1 = Math.min(m.h - 1, Math.ceil(Math.max(A[1], B[1]) + R)), dur = 1 - pinceau.doux / 100;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const t = d ? borne(((x - A[0]) * (B[0] - A[0]) + (y - A[1]) * (B[1] - A[1])) / (d * d)) : 0, e = Math.hypot(x - A[0] - t * (B[0] - A[0]), y - A[1] - t * (B[1] - A[1])) / R; if (e >= 1) continue; const f = borne((1 - e) / Math.max(1 - dur, .02)), i = y * m.l + x, k = pinceau.force / 100 * f * f * (3 - 2 * f); m.d[i] = pinceau.outil === 'neutre' ? m.d[i] + (128 - m.d[i]) * k : sens > 0 ? Math.max(m.d[i], m.d[i] + (255 - m.d[i]) * k) : Math.min(m.d[i], m.d[i] * (1 - k)); }
    bientot();
  }
  let dernier = null; const peint = () => pinceau?.outil && visible && mesh;
  canvas.addEventListener('pointerdown', e => { if (!peint() || e.button) return; const p = vise(e); if (!p) return; garde(); dernier = p; orbit.enabled = false; canvas.setPointerCapture(e.pointerId); trait(p, p); e.stopImmediatePropagation(); }, true);
  canvas.addEventListener('pointermove', e => { if (!dernier) return; const p = vise(e); if (p) { if (Math.hypot(p[0] - dernier[0], p[1] - dernier[1]) < 4 * pinceau.taille * j.px_mm) trait(dernier, p); else trait(p, p); dernier = p; } e.stopImmediatePropagation(); }, true);
  for (const t of ['pointerup', 'pointercancel']) canvas.addEventListener(t, () => { if (!dernier) return; dernier = null; orbit.enabled = true; fini(); }, true);
  return { charge, ferme, image, exporte, pret: () => !!mesh, infos: () => j, regle: x => { Object.assign(o, x); bientot(); }, degrade: x => { voir = x; bientot(); }, montre: x => { visible = !!mesh && x; if (mesh) mesh.visible = visible; }, pinceau: (p, f) => { pinceau = p; if (f) fini = f; }, annuler: () => { if (!annule.length) return false; m.d = annule.pop(); bientot(); return true; }, vide: () => { garde(); m.d.fill(128); bientot(); }, peint: () => !!m && m.d.some(x => x !== 128) };
}
