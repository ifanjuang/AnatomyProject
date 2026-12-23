// Atelier 3D : la page qui entoure le studio. Le studio (studio.html?ecran=nu, dans un cadre) dessine la 3D ; cette page le pilote.
const q = i => document.getElementById(i), E = t => String(t ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`), NEUF = '__neuf', url = encodeURIComponent;
const attends = ms => new Promise(r => setTimeout(r, ms));
async function api(u, o) { const r = await fetch(u, o), j = await r.json().catch(() => ({ erreur: 'réponse illisible' })); if (!r.ok || j.erreur) throw Error(j.erreur || r.status); return j; }
const poste = (u, j) => api(u, { method: 'POST', body: JSON.stringify(j || {}) });
let minuterie;
function avis(t) { q('avis').textContent = t; q('avis').hidden = !t; clearTimeout(minuterie); minuterie = setTimeout(() => q('avis').hidden = true, 9000); }
const essaie = f => async (...a) => { try { return await f(...a); } catch (e) { avis(e.message); } };

const ETAPES = ['Photos', 'Visage', 'Peau', 'Cheveux', 'Corps', 'Export'], MAT0 = { brut: 50, spec: 50, sss: 50, relief: 50 };
let qui = NEUF, nom = '', per = null, ph = [], opt = {}, opt0 = {}, ph0 = '', etape = 0, carte = null, libre = false;
let aff = { mode: 'duo', aspect: 'pbr', vue: 0 }, tache = { fini: true }, log = [], mat = { ...MAT0 }, choixExp = 'Blender', chemins = '';
let coif = null, courbe = 'epaisseur', filtre = 'tous', expAuto = true, accordAuto = true;
const signe = L => JSON.stringify(L.map(p => [p.chemin, p.role, p.focale, !!p.principale]));

// --- petits controles : chacun porte son action, attachee apres insertion dans la page
function splats() {                      // nuage de points : une methode au choix, avec ses corrections ; le maillage ne change pas
  if (!per || occupe()) return ''; const L = per.methodes_splats, m = L.find(x => x.cle === methode), f = L.filter(x => x.fait);
  return '<h2>Tête en splats</h2><p class="s">Pour regarder, avec la lumière des photos : pas de maillage, pas de rééclairage.</p>' + liste('Méthode', L.map(x => [x.cle, x.nom + (x.fait ? ' (fait)' : '')]), methode, v => { methode = v; panneau(); }) + `<p class="s">${m.texte}</p>` + m.fixes.map(x => caseA(x.nom, x.actif, v => x.actif = v)).join('')
    + bouton(enAvatar ? 'En cours…' : (m.fait ? 'Refaire avec ' : 'Créer avec ') + m.nom, faitAvatar, 'w', enAvatar || !tache.fini) + (f.length > 1 ? liste('Afficher', f.map(x => [x.cle, x.nom]), splat, v => { splat = v; aff.aspect = 'avatar'; if (!etape) va(1); else scene(); }) : '');
}
let nCtl = 0; const aBrancher = [];
const ctl = (h, f) => { const id = 'c' + nCtl++; aBrancher.push([id, f]); return h.replaceAll('#ID', id); };
const branche = () => { for (const [id, f] of aBrancher.splice(0)) { const e = q(id); if (e) f(e); } };
const caseA = (l, v, f, off) => ctl(`<div class="o ${off ? 'off' : ''}"><input type="checkbox" id="#ID" ${v ? 'checked' : ''} ${off ? 'disabled' : ''}><label for="#ID">${l}</label></div>`, e => e.onchange = () => f(e.checked));
const curs = (l, v, d, f, mi = 0, ma = 100, pas = 1, u = '') => ctl(`<div class="o"><label for="#ID">${l}</label><input type="range" id="#ID" min="${mi}" max="${ma}" step="${pas}" value="${v}" title="Double-clic : valeur de départ"><output class="${v == d ? '' : 'ch'}">${v}${u}</output></div>`,
  e => { e.oninput = () => { const o = e.nextElementSibling; o.value = e.value + u; o.className = +e.value === +d ? '' : 'ch'; f(+e.value); }; e.ondblclick = () => { e.value = d; e.oninput(); }; });
const liste = (l, o, v, f) => ctl(`<div class="o"><label for="#ID">${l}</label><select id="#ID">${o.map(([k, t]) => `<option value="${k}" ${k === v ? 'selected' : ''}>${t}</option>`).join('')}</select></div>`, e => e.onchange = () => f(e.value));
const bouton = (t, f, c = 'w', off) => ctl(`<button id="#ID" class="${c}" ${off ? 'disabled' : ''}>${t}</button>`, e => e.onclick = f);
const plus = (h, t = 'Plus de réglages') => `<details><summary>${t}</summary>${h}</details>`, calcul = h => `<div class="k"><h2>Demande un calcul</h2>${h}</div>`;
const O = (k, l) => caseA(l, opt[k], v => { opt[k] = v; pied(); });
const OL = (k, l, o) => liste(l, o, String(opt[k]), v => { opt[k] = v; pied(); });
const OC = (k, l, d, mi, ma, pas) => curs(l, opt.couleur?.[k] ?? d, d, v => { opt.couleur = { ...opt.couleur, [k]: v }; if (v === d) delete opt.couleur[k]; pied(); }, mi, ma, pas);

// --- moteur 3D
const W = () => q('s3').contentWindow, D = i => W()?.document?.getElementById(i), St = () => W()?.studio;
function met(i, v) { const e = D(i); if (!e) return; if (e.type === 'checkbox') e.checked = v; else e.value = v; for (const t of ['input', 'change']) e.dispatchEvent(new (W().Event)(t)); }
const couche = n => [...(D('couches')?.querySelectorAll('input') || [])].find(e => e.parentElement.textContent.trim().startsWith(n));
const voir = (n, v) => { const e = couche(n); if (e) { e.checked = v; e.onchange({ target: e }); } };
const CC = (n, l, manque = 'absent') => { const e = couche(n); return e ? caseA(l, e.checked, v => voir(n, v)) : libre ? caseA(`${l} (${manque})`, false, () => {}, true) : ''; };
let essaiOuvre = 0;
const aMeches = () => St()?.donnees?.()?.couches?.some(c => c.meches);
async function meches(moi) { while (moi === essaiOuvre && aMeches()) { if (St()?.cheveux?.reglages()) { if (etape === 3) panneau(); return; } await attends(200); } }      // les meches arrivent apres le visage
async function ouvre(n) {
  const moi = ++essaiOuvre, t0 = Date.now(); libre = false; cachees = null; q('s3').src = `/studio.html?ecran=nu&tete=${url(n)}&t=${t0}`;
  while (moi === essaiOuvre && Date.now() - t0 < 90000) { await attends(200); try { if (St()?.pret() && St().donnees()?.nom === n) { libre = true; meches(moi); return true; } } catch { /* page en cours de chargement */ } }
  return false;
}
function zoomVisage(v) {                      // environ 40 cm de haut autour du visage
  if (!v) return 4; const cote = v.K[0][0] * .4 / Math.hypot(...v.position); return Math.min(10, Math.max(1, Math.round(2 * Math.min(...v.taille) / cote) / 2));
}
let vuePosee = '', cachees = null;
const faits = () => (per?.methodes_splats || []).filter(m => m.fait && couche(m.couche)); let splat = 'avatar';
function montreSplat() { const L = faits(); if (!L.some(m => m.cle === splat)) splat = L[0]?.cle || 'avatar'; const m = L.find(m => m.cle === splat); for (const x of L) voir(x.couche, x === m); voir('complement FLAME', m?.cle === 'sapiens'); }
function avatar(v) {                      // les splats remplacent la tete : les autres couches sont cachees, puis remises comme elles etaient
  if (v && cachees) return montreSplat();
  if (v && faits().length) { cachees = [...D('couches').querySelectorAll('input')].filter(e => e.checked); for (const e of cachees) { e.checked = false; e.onchange({ target: e }); } montreSplat(); }
  else if (!v && cachees) { for (const m of faits()) voir(m.couche, false); voir('complement FLAME', false); for (const e of cachees) if (e.isConnected) { e.checked = true; e.onchange({ target: e }); } cachees = null; }
}
let enAvatar = false, methode = 'avatar';
const faitAvatar = essaie(async () => {
  if (enAvatar) return; enAvatar = true; const n = qui; const M = per.methodes_splats.find(m => m.cle === methode); panneau(); avis(`Splats ${M.nom} en cours…`);
  try { const r = await poste('/api/splats/' + url(n), { methode: M.cle, fixes: Object.fromEntries(M.fixes.map(f => [f.cle, f.actif])) }); if (!r.ok) throw Error(r.texte); if (qui !== n) return; const p = await api('/api/personne/' + url(n)); if (qui !== n) return; per.methodes_splats = p.methodes_splats; per.avatar = p.avatar; splat = M.cle; if (await ouvre(n)) { vuePosee = ''; aff.aspect = 'avatar'; if (aff.mode === 'seul') aff.mode = 'duo'; if (!etape) etape = 1; } avis(`Splats ${M.nom} prêts.`); }
  finally { enAvatar = false; panneau(); scene(); }
});
// --- comparer deux formes : chacune a sa couleur, visible la ou elle depasse
const cmp = { a: 'actuelle', b: 'sapiens', mode: 'ecart', seuil: 2, texture: true }; let bilan = null, imgCmp = 0;
function poidsDe(s) { const p = { ...St().poids() }; if (s === 'actuelle') return p; for (const m of St().expr().morphs) if (m.groupe === 'forme') p[m.nom] = s === 'brute' && m.nom.startsWith('zone ') ? (m.nom === 'zone yeux' ? -.5 : -1) : m.nom.startsWith(`mix ${s} `) ? 1 : 0; return p; }
function compare() {
  const C = St().comparer; if (aff.aspect !== 'cmp') { if (C.actif()) C.fermer(); St().surForme(null); return; }
  bilan = C.montre({ a: poidsDe(cmp.a), b: poidsDe(cmp.b), mode: cmp.mode, seuil: cmp.seuil, texture: cmp.texture }); legende(); St().surForme(() => { cancelAnimationFrame(imgCmp); imgCmp = requestAnimationFrame(() => { if (aff.aspect === 'cmp' && libre) compare(); }); });
}
const mmTxt = v => v.toFixed(1).replace('.', ',') + ' mm';
function legende() { const e = q('lgc'); if (e && bilan) e.innerHTML = cmp.a === cmp.b ? 'Les deux formes sont les mêmes.' : `<span class="pt" style="background:#ff8a1e"></span>${E(NC()[cmp.a])} dépasse, jusqu’à ${mmTxt(bilan.sort)}<br><span class="pt" style="background:#2f8fff"></span>${E(NC()[cmp.b])} dépasse, jusqu’à ${mmTxt(bilan.rentre)}<br>Écart moyen : ${mmTxt(bilan.moyen)}`; }
const NC = () => { const M = St().expr().morphs.map(m => m.nom); return Object.fromEntries([['actuelle', 'Forme affichée'], ['calculee', 'Notre forme'], ['brute', 'GNM sans correction'], ...[['sapiens', 'Sapiens2'], ['p3d', 'Pixel3DMM']].filter(([s]) => M.some(n => n.startsWith(`mix ${s} `)))]); };
function comparaison() {
  if (aff.aspect !== 'cmp' || !libre || !St().expr()) return ''; const L = Object.entries(NC()), f = k => v => { cmp[k] = v; vue3d(); };
  return '<div class="k"><h2>Comparer deux formes</h2>' + liste('Orange', L, cmp.a, f('a')) + liste('Bleu', L, cmp.b, f('b')) + liste('Affichage', [['ecart', 'Écart coloré sur la peau'], ['deux', 'Les deux maillages']], cmp.mode, v => { cmp.mode = v; vue3d(); panneau(); }) + (cmp.mode === 'ecart' ? curs('Couleur pleine à', cmp.seuil, 2, f('seuil'), .5, 10, .5, ' mm') + caseA('Montrer la texture dessous', cmp.texture, f('texture')) : '') + '<p class="s" id="lgc" style="margin:8px 0 0"></p></div>';
}
function vue3d() {
  const d = St()?.donnees?.(); if (!libre || !d) return; const v = d.vues[aff.vue], photo = aff.mode !== 'seul' && v?.url, melange = q('mel').firstElementChild.value;
  W().document.body.classList.toggle('sansphoto', aff.mode === 'duo'); D('zoom').value = zoomVisage(v); D('opaTete').value = aff.mode === 'sur' ? melange : 1;
  if (photo) met('vue', String(aff.vue)); else if (vuePosee !== '') met('vue', '');
  vuePosee = photo ? String(aff.vue) : ''; D('c').style.clipPath = aff.mode === 'rideau' ? `inset(0 0 0 ${melange * 100}%)` : 'none';
  avatar(aff.aspect === 'avatar');
  St().calques.plat(aff.aspect === 'plat');
  const r = ['avatar', 'plat', 'cmp'].includes(aff.aspect) ? 'pbr' : aff.aspect === 'aretes' ? 'argile' : aff.aspect; if (D('rendu').value !== r) met('rendu', r); if (D('aretes').checked !== (aff.aspect === 'aretes')) met('aretes', aff.aspect === 'aretes');
  compare();
  St().redimensionner(); St().accord(accordAuto && !!photo); cadrePhoto(); if (expAuto) expression(photo ? v.photo : '');
}
function expression(n) {                 // la 3D prend l'expression de la photo montree : un visage au repos ressemble moins
  const x = St()?.expr?.(); if (!x) return; if (!x.morphs.some(m => m.groupe === 'photo' && m.nom === n)) n = ''; if (n !== '' && D('exprPhoto').value === n && St().poids()[n]) return; if (n === '' && !Object.values(St().poids()).some(w => w)) return;
  met('exprPhoto', n); if (etape === 1) panneau();
}
function cadrePhoto() {
  const f = q('ph'); if (f.hidden) return;
  if (carte) { f.innerHTML = `<img src="${E(carte.url)}" alt=""><figcaption>${E(carte.nom)}</figcaption>`; return; }
  const c = St()?.cadrage?.(); if (!c) { f.innerHTML = ''; return; }
  if (f.dataset.url !== c.url || !f.querySelector('.cad')) { f.dataset.url = c.url; f.innerHTML = `<div class="cad"><img alt="" src="${E(c.url)}"></div><figcaption>${E(c.photo)}</figcaption>`; }
  Object.assign(f.querySelector('.cad').style, { width: c.l, height: c.h }); Object.assign(f.querySelector('img').style, c.css);
}
new ResizeObserver(() => { if (libre && !q('td').hidden) requestAnimationFrame(vue3d); }).observe(q('td'));
const seg = (id, L, v, f) => { q(id).innerHTML = L.map(([k, t]) => `<button data-k="${k}" class="${k === v ? 'on' : ''}">${t}</button>`).join(''); q(id).onclick = e => { const k = e.target.dataset.k; if (k) { f(k); scene(); } }; };
const occupe = () => !tache.fini && tache.nom === nom;
function scene() {
  const photos = etape === 0 || !per || occupe();
  q('grille').hidden = !photos; q('b').hidden = q('td').hidden = photos; q('ph').hidden = photos || aff.mode !== 'duo'; q('mel').hidden = photos || !['sur', 'rideau'].includes(aff.mode);
  if (photos) { q('pop').style.display = 'none'; grille(); film(); return; }
  seg('mode', [['duo', 'Photo + 3D'], ['seul', '3D seule'], ['sur', 'Superposé'], ['rideau', 'Rideau']], aff.mode, k => { aff.mode = k; carte = null; });
  seg('aspect', [['pbr', 'Rendu'], ['unlit', 'Texture'], ['argile', 'Argile'], ['aretes', 'Arêtes'], ...(etape === 2 ? [['plat', 'Dépliée']] : etape === 1 && St()?.expr?.()?.morphs.some(m => m.nom.startsWith('mix ')) ? [['cmp', 'Comparer']] : []), ...(libre && faits().length ? [['avatar', 'Splats']] : [])], aff.aspect, k => { const c = k === 'cmp' || aff.aspect === 'cmp'; aff.aspect = k; if (c) { panneau(); if (k === 'cmp') q('g').scrollTop = 0; } });
  q('leg').textContent = !libre ? 'Chargement de la 3D…' : aff.mode === 'seul' && aff.aspect !== 'plat' ? 'Glisse pour tourner, molette pour zoomer' : aff.aspect === 'plat' ? 'Texture dépliée : molette pour zoomer' : aff.aspect === 'cmp' ? 'Comparaison de deux formes' : aff.aspect === 'avatar' ? 'Splats ' + (faits().find(m => m.cle === splat)?.nom || '') : '3D, même angle'; film(); vue3d();
}
q('mel').firstElementChild.oninput = e => { if (aff.mode === 'sur') met('opaTete', e.target.value); else D('c').style.clipPath = `inset(0 0 0 ${e.target.value * 100}%)`; };
let angle = 35, force = 50, champ = 30;
function lumiere() { const s = St().soleil, r = angle * Math.PI / 180; s.position.set(Math.sin(r) * 1.1, .6, Math.cos(r) * 1.1); s.intensity = 1.4 * force / 50; }
q('aff').onclick = () => {
  const p = q('pop'); if (p.style.display === 'block') { p.style.display = 'none'; return; }
  p.innerHTML = '<h2>Couches</h2>' + [...(D('couches')?.querySelectorAll('label') || [])].map(l => { const e = l.querySelector('input'); return caseA(E(l.textContent.trim()), e.checked, v => { e.checked = v; e.onchange({ target: e }); panneau(); }); }).join('')
    + '<h2>Lumière</h2>' + caseA('Accorder à la peau de la photo', accordAuto, v => { accordAuto = v; vue3d(); }) + curs('Angle', angle, 35, v => { angle = v; lumiere(); }, -90, 90) + curs('Force', force, 50, v => { force = v; lumiere(); })
    + '<h2>Caméra (3D seule)</h2>' + curs('Champ', champ, 30, v => { champ = v; met('fov', v); }, 5, 90, 1, '°');
  p.style.display = 'block'; branche();
};
const vignette = c => '/api/vignette?chemin=' + url(c);
function film() {
  const f = q('f'); if (q('td').hidden) { f.innerHTML = '<span>Conseil : une photo de face, une de trois quarts et une de profil donnent la meilleure forme.</span>'; return; }
  const vues = St()?.donnees?.()?.vues || [];
  f.innerHTML = vues.map((v, i) => { const p = per?.photos.find(x => x.vue === v.vue); return v.url ? `<button data-i="${i}" class="${i === aff.vue && aff.mode !== 'seul' && !carte ? 'on' : ''}" aria-label="${E(v.photo)}" title="${E(v.photo)}"><img src="${E(p ? vignette(p.chemin) : v.url)}" alt=""></button>` : ''; }).join('') + '<span class="sp"></span><span>Clique une photo : la 3D prend le même angle.</span>';
  f.querySelectorAll('button').forEach(b => b.onclick = () => { aff.vue = +b.dataset.i; carte = null; if (aff.mode === 'seul') aff.mode = 'duo'; panneau(); scene(); });
}

// --- photos
function grille() {
  const g = q('grille'), fige = !tache.fini && tache.nom === nom ? 'disabled' : '';
  if (!ph.length) { g.innerHTML = '<div class="z grand">Dépose tes photos ici<br>ou clique pour les choisir</div>'; depose(g.firstElementChild); return; }
  g.innerHTML = '<div class="gr">' + ph.map((p, i) => `<div class="${p.principale ? 'pr' : ''}"><img src="${E(vignette(p.chemin))}" alt="" loading="lazy"><p title="${E(p.nom)}">${E(p.nom)}</p><small>${p.taille.join(' × ')}${p.principale ? ', principale' : ''}<br>Focale EXIF : ${E(p.exif || p.exif_note || 'absente')}</small>
    <select data-i="${i}" data-k="role" aria-label="Rôle" ${fige}>${['Tête', 'Corps', 'Tête + corps', 'Contrôle'].map(x => `<option ${x === p.role ? 'selected' : ''}>${x}</option>`).join('')}</select>
    <input type="text" data-i="${i}" data-k="focale" value="${E(p.focale)}" aria-label="Focale" title="Focale : auto, exif ou un nombre de pixels" ${fige}>
    <div class="ligne"><button data-i="${i}" data-b="pr" class="${p.principale ? 'on' : ''}" ${fige}>Principale</button><button data-i="${i}" data-b="x" ${fige}>Retirer</button></div></div>`).join('') + '</div>';
  g.querySelectorAll('select,input').forEach(e => e.onchange = () => { ph[e.dataset.i][e.dataset.k] = e.value; panneau(); });
  g.querySelectorAll('button').forEach(e => e.onclick = () => { const p = ph[e.dataset.i]; if (e.dataset.b === 'x') ph = ph.filter(x => x !== p); else { const v = !p.principale; ph.forEach(x => x.principale = false); p.principale = v; } panneau(); grille(); });
}
function depose(e) {
  e.onclick = () => q('fic').click(); e.ondragover = v => { v.preventDefault(); e.classList.add('sur'); }; e.ondragleave = () => e.classList.remove('sur');
  e.ondrop = v => { v.preventDefault(); v.stopPropagation(); e.classList.remove('sur'); ajoute([...v.dataTransfer.files]); };
}
function range(L) { for (const p of L) if (!ph.some(x => x.chemin === p.chemin)) ph.push(p); panneau(); scene(); }
const ajoute = essaie(async F => {
  if (!nom.trim()) nom = 'tete-' + new Date().toISOString().slice(0, 16).replace(/\D/g, ''); const L = [];
  for (const f of F) L.push(await api(`/api/depot/${url(nom)}/${url(f.name)}`, { method: 'POST', body: f })); range(L);
});
q('fic').onchange = e => { ajoute([...e.target.files]); e.target.value = ''; };
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => e.preventDefault());

// --- calcul
const QUAL = { rapide: { peau: false, texture: '1024', sr_photos: false }, equilibre: { peau: true, texture: '2048', sr_photos: false }, max: { peau: true, texture: 'auto', sr_photos: true } };
const qualite = () => Object.keys(QUAL).find(k => Object.entries(QUAL[k]).every(([a, b]) => opt[a] === b)) || 'perso';
const modifs = () => Object.keys(opt).filter(k => JSON.stringify(opt[k]) !== JSON.stringify(opt0[k])).length + (per && signe(ph) !== ph0 ? 1 : 0);
const demande = t => new Promise(ok => { const d = q('dq'); d.querySelector('p').textContent = t; let r = false; q('dqo').onclick = () => { r = true; d.close(); }; q('dqn').onclick = () => d.close(); d.onclose = () => ok(r); d.showModal(); });
const lance = essaie(async () => {
  const n = nom.trim(); if (!n) throw Error('Donne un nom à la personne.'); const j = { nom: n, photos: ph, options: opt }; let r = await poste('/api/generer', j);
  if (r.existe) { if (!await demande(`Recalculer « ${n} » ? Le résultat actuel sera remplacé.`)) return; r = await poste('/api/generer', { ...j, remplacer: true }); }
  nom = r.nom; log = []; tache = { fini: false, nom: r.nom, secondes: 0 }; carte = null; libre = false; vuePosee = ''; essaiOuvre++; q('s3').src = 'about:blank'; va(etape); suivre();
});
const JALONS = [['Photos et focales', /FLAME|MediaPipe|focale|masques/], ['Forme du visage', /^GNM|forme|photo principale|contour|^nez|dos du nez|levres calees|Face Anything/], ['Couleur et peau', /projection|Intrinsic|assemblage|FreeUV|peau|texture|brillance/i], ['Yeux et cils', /cils|yeux|iris|visionneuse|corps/i], ['Cheveux en mèches', /cheveux en meches/], ['Contrôle', /controle des yeux|^fini/]];
function rang() { let r = 0; for (const l of log) { const m = /^\[\s*\d+ s\] (\S.*)/.exec(l); if (m) for (let i = JALONS.length - 1; i >= 0; i--) if (JALONS[i][1].test(m[1])) { if (i <= r + 2) r = Math.max(r, i); break; } } return r; }
let suit = false;
async function suivre() {
  if (suit) return; suit = true;
  for (;;) {
    let j; try { j = await api('/api/etat?depuis=' + log.length); } catch { await attends(2000); continue; }
    log.push(...j.lignes); tache = j; if (q('dj').open) journal();
    if (!j.fini) { if (j.nom === nom) panneau(); else pied(); await attends(1200); continue; }
    suit = false; await personnes();
    if (j.code === 0) { avis('Terminé : ' + j.nom); if (nom === j.nom) { etape = Math.max(1, etape); await choisir(j.nom); } else pied(); }
    else { avis(j.arret ? 'Calcul arrêté.' : 'Le calcul a échoué. Ouvre le Journal pour voir où.'); if (per && qui === j.nom) await choisir(qui); else { panneau(); scene(); } }
    return;
  }
}
function journal() { const p = q('dj').querySelector('pre'); p.textContent = log.join('\n'); p.scrollTop = p.scrollHeight; }
q('bj').onclick = essaie(async () => { q('dj').showModal(); if (log.length && tache.nom === nom) return journal(); const p = q('dj').querySelector('pre'); p.textContent = per ? await (await fetch('/api/journal/' + url(qui))).text() : 'Aucun calcul lancé.'; p.scrollTop = p.scrollHeight; });
q('djf').onclick = () => q('dj').close();

// --- panneaux
function express() {
  const x = St()?.expr?.(); if (!libre || !x) return ''; const p = St().poids(), sel = x.morphs.find(m => m.groupe === 'photo' && p[m.nom])?.nom || '';
  return `<details open><summary>Expression</summary>` + caseA('Suivre la photo affichée', expAuto, v => { expAuto = v; if (v) vue3d(); panneau(); }) + ctl(`<div class="o"><label for="#ID">Prendre celle de</label><select id="#ID"><option value="">aucune photo</option>${x.morphs.filter(m => m.groupe === 'photo').map(m => `<option ${m.nom === sel ? 'selected' : ''}>${E(m.nom)}</option>`).join('')}</select></div>`, e => e.onchange = () => { expAuto = false; met('exprPhoto', e.value); panneau(); })
    + x.morphs.filter(m => m.groupe !== 'photo' && m.groupe !== 'forme').map(m => curs(E(m.nom[0].toUpperCase() + m.nom.slice(1)), Math.round(100 * (p[m.nom] || 0)), 0, v => { expAuto = false; const i = [...D('exprCurseurs').querySelectorAll('input')].find(e => e.dataset.morph === m.nom); i.value = v / 100; i.oninput(); })).join('')
    + bouton('Visage au repos', () => { expAuto = false; D('exprRaz').click(); panneau(); }) + '</details>';
}
// --- iris : la forme vient d'un vrai iris, la couleur des photos ou de l'iris choisi ; les yeux seuls sont refaits
let yeux = null, yeuxDe = '', enYeux = false;
const changeYeux = essaie(async o => {
  if (enYeux) return; enYeux = true; const n = qui; yeux = { ...yeux, ...o }; avis('Yeux en cours… (environ une minute)'); panneau();
  try { const r = await poste('/api/yeux/' + url(n), yeux); if (!r.ok) throw Error(r.texte); if (qui !== n) return; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Yeux changés.'); }
  finally { enYeux = false; yeuxDe = ''; panneau(); scene(); }
});
function iris() {
  if (yeuxDe !== qui) { const n = yeuxDe = qui; yeux = null; api('/api/yeux/' + url(n)).then(j => { if (qui === n) { yeux = j; if (etape === 1) panneau(); } }).catch(() => {}); } if (!yeux) return '';
  return `<details><summary>Changer l’iris</summary><div class="m iris ${enYeux ? 'off' : ''}"><button data-iris="auto" class="${yeux.iris === 'auto' ? 'on' : ''}"><span class="vide">Auto</span>Auto</button>` + [0, 1, 2, 3, 4, 5, 6, 7].map(k => `<button data-iris="${k}" class="${yeux.iris === String(k) ? 'on' : ''}"><img src="/iris/${k}.jpg" alt="">Iris ${k + 1}</button>`).join('') + '</div>'
    + liste('Couleur', [['photo', 'Celle des photos'], ['iris', 'Celle de l’iris choisi']], yeux.couleur, v => changeYeux({ couleur: v })) + ctl(`<div class="o"><label for="#ID">Pupille</label><input type="range" id="#ID" min="20" max="60" value="${Math.round(yeux.pupille * 100)}"><output>${Math.round(yeux.pupille * 100)}%</output></div>`, e => { e.oninput = () => e.nextElementSibling.value = e.value + '%'; e.onchange = () => changeYeux({ pupille: e.value / 100 }); }) + '</details>';
}
q('g').addEventListener('click', e => { const b = e.target.closest('[data-iris]'); if (b) changeYeux({ iris: b.dataset.iris }); });
const glissiere = n => [...D('exprCurseurs').querySelectorAll('input')].find(e => e.dataset.morph === n);
const ZM = [['crane', 'Crâne', 'zone crane'], ['front', 'Front', 'zone front'], ['yeux', 'Contour des yeux', 'zone yeux'], ['nez', 'Nez', 'zone nez'], ['pommettes', 'Pommettes', 'zone pommettes'], ['joues', 'Joues', 'zone joues'], ['levres', 'Lèvres', 'zone levres'], ['machoire', 'Mâchoire', 'zone machoire'], ['menton', 'Menton', 'zone menton']];
const ZONES = ZM.map(([, t, n]) => [n, t]);
function zones() {                       // une correction de forme par zone : 100 % = telle que calculee, 0 % = retiree
  const M = libre && St()?.expr?.()?.morphs || [], L = ZONES.filter(([n]) => M.some(m => m.nom === n)); if (!L.length) return '<h2>Forme</h2>' + (libre && M.length ? '<p class="s">Pas de correction par zone sur cette tête : relance un calcul pour les avoir.</p>' : '');
  return '<h2>Forme, zone par zone</h2>' + L.map(([n, t]) => { const i = glissiere(n); return curs(t, Math.round(100 * (1 + (St().poids()[n] || 0))), 100, v => { i.value = v / 100 - 1; i.oninput(); }, n === 'zone yeux' ? 50 : 0, 150, 5, '%'); }).join('')
    + bouton('Tout remettre à 100 %', () => { for (const [n] of L) { const i = glissiere(n); i.value = 0; i.oninput(); } panneau(); }) + '<p class="s">100 % : correction calculée. 0 % : retirée (les yeux s’arrêtent à 50 %, sinon la paupière se décolle). Double-clic sur un curseur : retour à 100 %.</p>';
}
const NS = { calculee: 'Notre forme', brute: 'GNM sans correction', sapiens: 'Sapiens2', p3d: 'Pixel3DMM' };
const pose1 = (n, v) => { const i = glissiere(n); if (i) { i.value = v; i.oninput(); } }, sourceDe = (z, n) => { const p = St().poids(); return p[`mix sapiens ${z}`] > 0 ? 'sapiens' : p[`mix p3d ${z}`] > 0 ? 'p3d' : n !== 'zone yeux' && p[n] === -1 ? 'brute' : 'calculee'; };
function source(z, n, s, dose = 1) { pose1('correction Sapiens2', 0); for (const k of ['sapiens', 'p3d']) pose1(`mix ${k} ${z}`, k === s ? dose : 0); if (s === 'brute') pose1(n, -1); else if ((St().poids()[n] || 0) === -1 || s !== 'calculee') pose1(n, 0); }
const changeFondu = essaie(async mm => { const n = qui; avis('Fondu entre les zones en cours…'); await poste('/api/fondu/' + url(n), { mm }); if (qui !== n) return; per.fondu = mm; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Fondu réglé.'); panneau(); scene(); });
let enP3d = false;
const faitP3d = essaie(async () => {
  if (enP3d) return; enP3d = true; const n = qui; panneau(); avis('Pixel3DMM en cours, quelques minutes…');
  try { const r = await poste('/api/pixel3dmm/' + url(n), {}); if (!r.ok) throw Error(r.texte); if (qui !== n) return; per.p3d = true; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Pixel3DMM prêt : choisis-le zone par zone.'); } finally { enP3d = false; panneau(); scene(); }
});
let auto_ = null, enAuto = false, selon = 'deux';
const reglerAuto = essaie(async () => {     // cherche source et dosage par zone ; seules les zones ou le gain tient sur une photo cachee changent
  if (enAuto) return; enAuto = true; const n = qui; panneau(); avis('Je cherche le meilleur réglage…');
  try { const r = await poste('/api/juge_auto/' + url(n), { selon }); if (qui !== n) return; const p = { ...St().poids() }; auto_ = { nom: n, ...r, avant: Object.fromEntries(St().expr().morphs.filter(m => m.groupe === 'forme').map(m => [m.nom, p[m.nom] || 0])) };
    for (const [z, b] of Object.entries(r.zones)) if (b.raison === 'amélioré') { const m = ZM.find(x => x[0] === z)[2]; source(z, m, b.source, b.dose); if (b.source === 'calculee') pose1(m, b.dose - 1); }
    const k = Object.values(r.zones).filter(b => b.raison === 'amélioré').length; avis(k ? `Meilleur réglage appliqué : ${k} zone${k > 1 ? 's' : ''} changée${k > 1 ? 's' : ''}.` : 'Rien à changer : aucun autre réglage ne fait mieux de façon sûre.'); }
  finally { enAuto = false; panneau(); }
});
function reglage() {
  const v = x => x == null ? '–' : String(x).replace('.', ','), Q = { deux: [0, 1], 'face-alignment': [0], mediapipe: [1] }[selon], T_ = auto_?.nom === qui ? Object.entries(auto_.zones).map(([z, b]) => `<tr><td>${ZM.find(x => x[0] === z)[1]}</td><td>${b.raison === 'amélioré' ? E(NS[b.source]) + ' ' + Math.round(b.dose * 100) + ' %' : E(b.raison)}</td><td>${Q.map(i => v(b.avant[i]) + (b.raison === 'amélioré' ? ' → ' + v(b.apres[i]) : '')).join('<br>')}</td></tr>`).join('') : '';
  return '<div class="k"><h2>Réglage automatique</h2>' + liste('Selon', [['deux', 'Les deux juges (sûr)'], ['face-alignment', 'face-alignment seul'], ['mediapipe', 'MediaPipe seul']], selon, x => { selon = x; auto_ = null; panneau(); }) + bouton(enAuto ? 'Recherche…' : 'Trouver le meilleur réglage', reglerAuto, 'p', enAuto || !tache.fini)
    + (T_ ? `<table class="s"><tr><th>Zone</th><th>Résultat</th><th>Écart %</th></tr>${T_}</table>` + bouton('Revenir au réglage d’avant', () => { for (const [n, w] of Object.entries(auto_.avant)) pose1(n, w); auto_ = null; panneau(); }) : '<p class="s">Essaie chaque moteur et dosage sur les yeux, le nez, les lèvres et le menton. Ne garde que ce qui améliore aussi une photo cachée.</p>') + '</div>';
}
function melange() {                     // chaque zone du visage prend la forme d'un moteur, dosee ; les zones se fondent entre elles
  const M = libre && St()?.expr?.()?.morphs || [], a = n => M.some(m => m.nom === n); if (!M.length) return zones(); const p = St().poids(), NJ = z => juge?.comparaison?.[z];
  const L = ZM.map(([z, t, n]) => [z, t, n, ['calculee', ...(a(n) && z !== 'yeux' ? ['brute'] : []), ...['sapiens', 'p3d'].filter(s => a(`mix ${s} ${z}`))]]).filter(x => x[3].length > 1 || a(x[2]));
  return '<h2>Forme, zone par zone</h2><p class="s">Choisis le moteur de chaque zone, puis dose-le.</p>' + reglage() + L.map(([z, t, n, S]) => {
    const s = sourceDe(z, n), c = NJ(z), k = `mix ${s} ${z}`; let h = liste(t, S.map(x => [x, NS[x] + (c?.[x] !== undefined ? ` · écart ${String(c[x]).replace('.', ',')} %` : '') + (juge?.conseil?.[z] === x ? ' ✓' : '')]), s, v => { source(z, n, v); panneau(); });
    if (s === 'sapiens' || s === 'p3d') h += curs('Dosage', Math.round(100 * (p[k] || 0)), 100, v => pose1(k, v / 100), 5, 100, 5, '%'); else if (s === 'calculee' && a(n)) h += curs('Correction', Math.round(100 * (1 + (p[n] || 0))), 100, v => pose1(n, v / 100 - 1), n === 'zone yeux' ? 50 : 5, 150, 5, '%'); return h; }).join('')
    + (juge?.conseil ? bouton('Suivre le juge', () => { for (const [z, , n, S] of L) if (juge.conseil[z] && S.includes(juge.conseil[z])) source(z, n, juge.conseil[z]); panneau(); }) + '<p class="s">✓ : la source la plus proche des photos selon le juge, s’il y a un gain net. Il juge les yeux, le nez, les lèvres et le menton ; il ne voit pas la profondeur.</p>' : '<p class="s">Lance le juge, plus bas, pour voir l’écart de chaque moteur.</p>')
    + ctl(`<div class="o"><label for="#ID">Fondu entre les zones</label><input type="range" id="#ID" min="2" max="40" value="${per.fondu}" title="Recalculé quand tu lâches le curseur"><output>${per.fondu} mm</output></div>`, e => { e.oninput = () => e.nextElementSibling.value = e.value + ' mm'; e.onchange = () => changeFondu(+e.value); })
    + bouton('Notre forme partout', () => { for (const [z, , n] of L) { source(z, n, 'calculee'); pose1(n, 0); } panneau(); }) + (per?.p3d ? '' : bouton(enP3d ? 'Pixel3DMM en cours…' : 'Ajouter Pixel3DMM au choix', faitP3d, 'w', enP3d || !tache.fini)) + '<p class="s">Gardé et exporté avec la tête. La texture suit la peau, elle n’est pas recalculée.</p>';
}
function sapiens() {                     // forme GNM corrigee par Sapiens2, a doser ; part dans l'export comme le reste
  const m = libre && St()?.expr?.()?.morphs.find(m => m.nom === 'correction Sapiens2'); if (!m) return zones(); const i = glissiere(m.nom);
  return zones() + curs('Correction Sapiens2', Math.round(100 * (St().poids()[m.nom] || 0)), 0, v => { i.value = v / 100; i.oninput(); }, 0, 100, 5, '%') + '<p class="s">0 % : sans Sapiens2. Les réglages de forme sont gardés et partent dans l’export. La texture suit la peau, elle n’est pas recalculée.</p>';
}
let juge = null;                         // dernier resultat du juge independant (face-alignment)
function juger() {
  const Z = juge ? Object.entries(juge.zones).map(([z, v]) => `<tr><td>${E(z)}</td><td>${v.hauteur_mediane > 0 ? '+' : ''}${v.hauteur_mediane} %</td><td>${Math.round(v.accord * 100)} %</td><td>${v.corrigeable ? 'oui' : (v.note ? 'non (définition)' : 'non')}</td></tr>`).join('') : '';
  const I = juge ? Object.entries(juge.images).map(([v, u], i) => bouton('Photo ' + (i + 1), () => { carte = { url: u + '?' + Date.now(), nom: 'Juge : photo en vert, 3D en magenta' }; aff.mode = 'duo'; scene(); })).join('') : '';
  const Rl = juge?.reliefs ? Object.entries(juge.reliefs).map(([v, u], i) => bouton('Relief ' + (i + 1), () => { carte = { url: u + '?' + Date.now(), nom: 'Sapiens2 : rouge = la 3D sort, bleu = elle rentre (±4 mm)' }; aff.mode = 'duo'; scene(); })).join('') : '';
  const m = juge?.menton_applique_mm ?? 0;
  return '<h2>Juge</h2>' + bouton(juge ? 'Relancer le juge' : 'Lancer le juge (face-alignment)', essaie(async () => { avis('Juge en cours…'); juge = await poste('/api/juge/' + url(qui), { expression: { ...St().poids() } }); avis('Juge fini : écarts par zone ci-dessous.'); const u = Object.values(juge.images)[0]; if (u) { carte = { url: u + '?' + Date.now(), nom: 'Juge : photo en vert, 3D en magenta' }; aff.mode = 'duo'; } panneau(); scene(); }))
    + (juge ? `<table class="s"><tr><th>Zone</th><th>Écart</th><th>Accord</th><th>Corrigeable</th></tr>${Z}</table><p class="s">Écart en part de l’écart entre les yeux ; + = plus bas sur la photo que sur la 3D.</p>` + I + Rl + '<p class="s">Relief : écart à Sapiens2 après alignement ; indique où regarder, ne mesure pas.</p>'
      + curs('Menton (mm)', m, juge.menton_applique_mm ?? 0, v => { clearTimeout(juge.t); juge.t = setTimeout(essaie(async () => { avis('Menton : ' + v + ' mm…'); const r = await poste('/api/menton/' + url(qui), { mm: +v }); avis(r.texte); juge.menton_applique_mm = +v; await choisir(qui); }), 700); }, -6, 6, .25, ' mm')
      + '<p class="s">Valeur de départ : celle que le juge a validée (photo cachée). La texture suit au prochain calcul.</p>' : '');
}
function verifier() {
  const L = ph.filter(p => p.role === 'Contrôle');
  return juger() + plus((L.map(p => bouton('Comparer à ' + E(p.nom), essaie(async () => { avis('Contrôle en cours…'); const r = await poste('/api/controle/' + url(qui), { photo: p.chemin }); avis(r.texte); if (r.ok) { carte = { url: r.image + '?' + Date.now(), nom: 'Contour : photo en rouge, 3D en jaune' }; aff.mode = 'duo'; scene(); } }))).join('') || '<p class="s">Marque une photo « Contrôle » à l’étape Photos : elle vérifie la forme sans servir au calcul.</p>')
    + (per?.controle_yeux ? bouton('Voir le contrôle des yeux', () => { carte = { url: per.controle_yeux + '?' + Date.now(), nom: 'Yeux : photo et 3D' }; aff.mode = 'duo'; scene(); }) : ''), 'Vérifier');
}
function maps() {
  const L = (St()?.donnees?.()?.liste_maps || []).find(g => g.groupe === 'textures')?.fichiers || [];
  return '<div class="m">' + bouton('<span class="vide">Photo</span>Photo', () => { carte = null; panneau(); scene(); }, carte ? '' : 'on') + [['albedo', 'Albedo'], ['roughness', 'Rugosité'], ['sss', 'SSS'], ['specular', 'Reflets'], ['normal', 'Relief']].map(([k, t]) => {
    const f = L.find(x => x.nom === k + '.png'); return f ? bouton(`<img src="${E(f.url)}" alt="">${t}`, () => { carte = { url: f.url, nom: t + ', ' + f.info, k }; aff.mode = 'duo'; panneau(); scene(); }, carte?.k === k ? 'on' : '') : ''; }).join('') + '</div>';
}
let enTexture = false;
const assure = async v => {               // calcule la texture d'une methode si elle manque ; rend son adresse
  const c = (St().donnees().maps.choix || []).find(x => x.cle === v); if (!c || c.url) return c?.url; if (enTexture) throw Error('Une texture est déjà en cours.');
  enTexture = true; const n = qui; avis('Texture « ' + c.nom + ' » en cours, une dizaine de secondes…'); try { const r = await poste('/api/texture/' + url(n), { methode: v }); if (!r.ok) throw Error(r.texte); if (qui !== n) throw Error('Texture prête.'); c.url = `/tetes/${url(n)}/textures/choix/${v}.png?${Date.now()}`; avis('Texture prête.'); return c.url; } finally { enTexture = false; }
};
const choixPeau = essaie(async v => {      // une autre texture est calculee la premiere fois, puis gardee
  if (v === 'calques') { await St().ouvreCalques(); St().calques.finTrait(gardeCalques); if (!St().calques.liste().length) await ajouteCalque(); return panneau(); }
  if (St().calques.pinceau.outil) St().calques.outil('');
  const L = St().donnees().maps.choix || [], c = L.find(x => x.cle === v); if (!c) { await St().peau(v); return panneau(); }
  await assure(v);
  await St().peau(v, c); panneau();
});
// --- calques : la texture normale dessous, puis une texture par calque
let minCalq, calqSale = false; const NOMS_T = () => Object.fromEntries([['albedo', 'Notre albédo'], ['photo', 'Photo principale'], ...(St().donnees().maps.choix || []).map(c => [c.cle, c.nom])]);
async function ecritCalques() { clearTimeout(minCalq); calqSale = false; await poste('/api/calques/' + url(qui), St().calques.exporte()); if (q('ec')) q('ec').textContent = 'Mélange enregistré.'; }
function gardeCalques() { calqSale = true; clearTimeout(minCalq); if (q('ec')) q('ec').textContent = 'Enregistrement…'; const n = qui; minCalq = setTimeout(essaie(async () => { if (qui === n && libre && St().calques.ouvert()) await ecritCalques(); }), 1500); }
const ajouteCalque = async (v = 'photo') => { const s = await St().texDe(v, await assure(v)); if (!s) throw Error('Cette texture n’existe pas pour cette tête.'); St().calques.ajouter(s, { mode: v === 'photo' ? 'detail' : 'normal' }); gardeCalques(); };
function melangeur() {
  const C = St().calques, L = C.liste(), a = C.actif(), T_ = NOMS_T(), P = C.pinceau, fait = f => (...x) => { f(...x); gardeCalques(); }, re = f => fait((...x) => { f(...x); setTimeout(panneau); });
  const un = (c, i) => `<div class="cq${i === a ? ' on' : ''}">` + bouton(`${E(T_[c.src])}<small>${C.MODES[c.mode]}, ${c.op} %${c.vu ? '' : ', caché'}</small>`, () => { C.actif(i); panneau(); }, 'c1' + (i === a ? ' on' : '')) + (i !== a ? '' :
    liste('Texture', Object.entries(T_), c.src, essaie(async v => { const s = await St().texDe(v, await assure(v)); C.source(i, s); gardeCalques(); panneau(); })) + liste('Mode', Object.entries(C.MODES), c.mode, re(v => C.regle(i, { mode: v }))) + curs('Opacité', c.op, 100, fait(v => C.regle(i, { op: v })), 0, 100, 5, '%') + caseA('Visible', c.vu, re(v => C.regle(i, { vu: v })))
    + '<div class="lg">' + bouton('Monter', re(() => C.bouger(i, 1)), 'w', i === L.length - 1) + bouton('Descendre', re(() => C.bouger(i, -1)), 'w', !i) + bouton('Retirer', re(() => C.retirer(i))) + '</div>'
    + '<h2>Masque</h2><p class="s">Le calque se voit là où le masque est plein. Touche une zone pour l’ajouter ou l’enlever.</p><div class="zn">' + (St().expr()?.zones ? ZM.map(([z, t]) => bouton(t, re(() => C.zone(z)), 'w' + (C.aZone(z) ? ' on' : ''))).join('') : '') + '</div>' + curs('Fondu des zones', P.fondu, 12, fait(v => C.fondu(v)), 0, 40, 1, ' mm') + '<div class="lg">' + [['tout', 'Tout'], ['rien', 'Rien'], ['inverser', 'Inverser'], ['annuler', 'Annuler']].map(([k, t]) => bouton(t, fait(() => C.masque(k)))).join('') + '</div><div class="lg">' + [['peindre', 'Pinceau'], ['effacer', 'Gomme']].map(([k, t]) => bouton(t, () => { C.outil(P.outil === k ? '' : k); if (P.outil && aff.mode !== 'seul' && aff.aspect !== 'plat') { aff.mode = 'seul'; carte = null; scene(); } panneau(); }, 'w' + (P.outil === k ? ' on' : ''))).join('') + '</div>'
    + (P.outil ? '<p class="s">Glisse sur la tête pour peindre, à côté pour tourner. La vue « Dépliée » permet aussi de peindre à plat.</p>' + curs('Taille', P.taille, 12, v => P.taille = v, 2, 80, 1, ' mm') + curs('Douceur', P.doux, 60, v => P.doux = v, 0, 100, 5, '%') + curs('Force', P.force, 100, v => P.force = v, 5, 100, 5, '%') + caseA('Peindre aussi de l’autre côté', P.miroir, v => P.miroir = v) + caseA('Montrer le masque en orange', !!P.vu, v => { P.vu = v; C.voir(v); }) : '')) + '</div>';
  return L.map(un).reverse().join('') + '<p class="s">Dessous : notre albédo.</p>' + (L.length < 12 ? liste('Ajouter un calque', [['', 'Choisir…'], ...Object.entries(T_)], '', essaie(async v => { if (v) { await ajouteCalque(v); panneau(); } })) : '')
    + (L.some(c => ['detail', 'couleur'].includes(c.mode)) ? curs('Taille du détail', C.detail(), 6, fait(v => C.detail(v)), 1, 40, 1) : '') + '<p class="s" id="ec"></p>';
}
const TX = { albedo: 'Les photos, débarrassées de leur lumière, avec toutes nos retouches. À garder pour éclairer la tête ailleurs.', photo: 'La photo principale telle quelle, ombres et reflets compris. Rien n’est rajouté dessus.', unie: 'Teint moyen, pour juger la forme.', brute: 'Les photos sans leur lumière, avant nos retouches de peau.', photos: 'Toutes les photos mélangées, ombres et reflets compris. Raccords parfois visibles.', freeuv: 'Peau régulière et sans trou, mais en partie imaginée.', calques: 'Empile plusieurs textures et peins où chacune se voit.', avatar: 'Détail repris de l’avatar photo. Plus lisse, perd des taches de rousseur.' };
function texture() {
  const v = St()?.quellePeau?.() || 'albedo', L = St()?.donnees?.()?.maps?.choix || [];
  return '<h2>Couleur de la peau</h2>' + liste('Méthode', [['albedo', 'Notre albédo (conseillé)'], ['photo', 'Photo principale'], ...L.map(c => [c.cle, c.nom + (c.url ? '' : ' (à calculer)')]), ['unie', 'Unie, sans texture'], ['calques', 'Mélange de calques']], v, choixPeau) + `<p class="s">${TX[v] || ''}</p>` + (v === 'calques' ? melangeur() : '')
    + '<h2>Maps utilisées</h2>' + [['normal', 'Relief (normal)'], ['roughness', 'Rugosité'], ['specular', 'Reflets'], ['sss', 'SSS']].map(([k, t]) => caseA(t, St()?.maps?.(k), e => St().maps(k, e))).join('') + '<p class="s">La texture et les maps cochées partent aussi dans l’export.</p>';
}
const surMesure = { f: ['glb'], u: 'm', e: 1 };
const EXPORTS = { 'Splats': ['Nuage de points affiché, PLY et SPLAT', { f: ['splats_ply', 'splat'], u: 'm' }], Blender: ['GLB en mètres, maps à côté', { f: ['glb'], u: 'm' }], Unreal: ['GLB et USD en centimètres, cheveux Groom', { f: ['glb', 'usda'], u: 'cm' }], MetaHuman: ['Tête et corps séparés, pose en A'], 'Sur mesure': ['Choisir les formats, l’unité, l’échelle', surMesure] };
function liens(L) { const f = q('fi'); if (f) f.innerHTML = L.length ? '<h2>Fichiers, clique pour télécharger</h2>' + L.map(x => `<a href="${E(x.url)}" download="${E(x.nom)}">${E(x.nom)} (${x.mo} Mo)</a>`).join('') : ''; }
const exporte = essaie(async () => {
  if (St().quellePeau() === 'calques') await ecritCalques();
  avis('Export en cours…'); if (choixExp === 'MetaHuman') { const r = await poste('/api/metahuman/' + url(qui), { expression: { ...St().poids() } }); if (!r.ok) throw Error(r.sortie); liens(r.fichiers); return avis('Export prêt.'); }
  const c = EXPORTS[choixExp][1], e = c.e || 1; if (!c.f.length) throw Error('Coche au moins un format.');
  const r = await poste('/api/export/' + url(qui), { formats: c.f, unite: c.u, echelle: [e, e, e], peau: St().quellePeau(), maps: ['normal', 'roughness', 'specular', 'sss'].filter(k => St().maps(k)), splats: splat, expression: Object.fromEntries(Object.entries(St().poids()).filter(([, w]) => w)) });
  if (!r.ok) throw Error(r.sortie); liens(await api('/api/fichiers/' + url(qui))); avis('Export prêt.');
});
// --- cheveux : les reglages s'appliquent tout de suite dans l'apercu, puis sont enregistres et refont le fichier Unreal
let minCoif, coifSale = false;
function coiffe(o, tarder = 900) { St().cheveux.regle(o); coifSale = true; clearTimeout(minCoif); const n = qui, r = St().cheveux.reglages(); minCoif = setTimeout(essaie(async () => { coifSale = false; await poste('/api/coiffure/' + url(n), r); if (etape === 3 && qui === n && !coifSale) q('cs').textContent = 'Enregistré, fichier Unreal à jour.'; }), tarder); if (q('cs')) q('cs').textContent = 'Enregistrement…'; }
const CX = 270, CY = 120, px = x => 10 + x * (CX - 20), py = y => CY - 10 - y / 2 * (CY - 20);
function traceCourbe(svg, c) {
  const P = [[0, c[0]], [c[1], c[2]], [c[3], c[4]], [1, c[5]]].map(([x, y]) => [px(x), py(y)]);
  svg.innerHTML = `<path d="M${px(0)} ${py(1)}H${px(1)}" stroke="#4a4a55" stroke-dasharray="3 4"/><path d="M${P[0]}L${P[1]}M${P[3]}L${P[2]}" stroke="#77777f"/><path d="M${P[0]}C${P[1]} ${P[2]} ${P[3]}" stroke="#f6a04d" stroke-width="2.5" fill="none"/>` + P.map((p, i) => `<circle cx="${p[0]}" cy="${p[1]}" r="7" data-i="${i}" fill="${i % 3 ? '#1c1c21' : '#f6a04d'}" stroke="#f6a04d" stroke-width="2"/>`).join('');
}
function editeur() {
  const c = St().cheveux.reglages().courbes;
  return liste('Courbe', [['epaisseur', 'Épaisseur'], ['frisottis', 'Frisottis'], ['clarte', 'Clarté']], courbe, v => { courbe = v; panneau(); })
    + ctl(`<svg id="#ID" class="courbe" viewBox="0 0 ${CX} ${CY}" role="img" aria-label="Courbe de la racine à la pointe"></svg>`, s => {
      traceCourbe(s, c[courbe]); let i = null;
      s.onpointerdown = e => { i = e.target.dataset.i ?? null; if (i !== null) { i = +i; s.setPointerCapture(e.pointerId); } };
      s.onpointermove = e => { if (i === null) return; const b = s.getBoundingClientRect(), x = Math.min(1, Math.max(0, ((e.clientX - b.left) / b.width * CX - 10) / (CX - 20))), y = Math.min(2, Math.max(0, (CY - 10 - (e.clientY - b.top) / b.height * CY) / (CY - 20) * 2)), k = structuredClone(St().cheveux.reglages().courbes), v = k[courbe]; if (i === 0) v[0] = y; else if (i === 3) v[5] = y; else { v[2 * i - 1] = x; v[2 * i] = y; } traceCourbe(s, v); coiffe({ courbes: k }); };
      s.onpointerup = s.onpointercancel = () => i = null;
    }) + '<div class="rp"><span>Racine</span><span>Pointe</span></div>';
}
let enCoiffe = false;
const coiffer = essaie(async src => {
  if (enCoiffe) return; enCoiffe = true; const n = qui; avis('Coiffure en cours… (quelques secondes, une minute la première fois)');
  try { clearTimeout(minCoif); const r = await poste('/api/coiffer/' + url(n), { source: src }); if (!r.ok) throw Error(r.texte); if (qui !== n) return; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Coiffure changée.'); }
  finally { enCoiffe = false; panneau(); scene(); }
});
function cheveux() {
  const r = libre && St().cheveux.reglages(), s = St()?.donnees?.()?.couches?.find(c => c.meches)?.source || 'photo', d = coif?.defaut; if (!coif) api('/api/coiffures').then(j => { coif = j; if (etape === 3) panneau(); });
  if (!libre || !coif || (!r && aMeches())) return '<h1>Cheveux</h1><p class="s">Chargement…</p>';
  if (!r) return '<h1>Cheveux</h1><p class="s">Pas encore de cheveux en mèches pour cette personne.</p>' + bouton('Fabriquer depuis la photo', () => coiffer('photo'));
  const C = (k, l, a, b, u = '') => curs(l, r[k], d[k], v => coiffe({ [k]: v }), a, b, 1, u), F = { tous: () => 1, courts: x => x.cm < 15, moyens: x => x.cm >= 15 && x.cm < 32, longs: x => x.cm >= 32 };
  return '<h1>Cheveux</h1><p class="s">Chaque réglage se voit tout de suite et part dans le fichier Unreal.</p>' + CC('cheveux en meches', 'Afficher les cheveux')
    + '<h2>Couleur</h2>' + ctl(`<div class="o"><label for="#ID">Teinture</label><input type="color" id="#ID" value="${r.couleur}"></div>`, e => e.oninput = () => { const f = St().cheveux.reglages().force; coiffe({ couleur: e.value, force: f || 80 }); if (!f) panneau(); }) + C('force', 'Force', 0, 100, '%') + C('teinte', 'Teinte', -180, 180, '°') + C('saturation', 'Saturation', 0, 200, '%') + C('clarte', 'Clarté', -100, 100)
    + '<h2>Forme</h2>' + C('longueur', 'Longueur', 10, 150, '%') + C('epaisseur', 'Épaisseur', 10, 400, '%') + C('frisottis', 'Frisottis', 0, 100) + C('segments', 'Segments', 4, 39)
    + '<h2>De la racine à la pointe</h2>' + editeur() + '<p class="s" id="cs"></p>' + bouton('Remettre les cheveux d’origine', () => { coiffe(d); panneau(); })
    + `<details ${filtre !== 'tous' ? 'open' : ''}><summary>Changer de coiffure</summary>` + bouton('Celle de la photo', () => coiffer('photo'), 'w' + (s === 'photo' ? ' on' : '')) + liste('Longueur', [['tous', 'Toutes'], ['courts', 'Courtes'], ['moyens', 'Mi-longues'], ['longs', 'Longues']], filtre, v => { filtre = v; panneau(); })
    + '<div class="m">' + coif.liste.filter(F[filtre]).map(x => `<button data-coif="${x.id}" class="${s === 'usc:' + x.id ? 'on' : ''}" title="${x.cm} cm"><img src="/coiffures/${x.id}.jpg" alt="Coiffure ${+x.id}" loading="lazy">${Math.round(x.cm)} cm</button>`).join('') + '</div></details>';
}
q('g').addEventListener('click', e => { const b = e.target.closest('[data-coif]'); if (b) coiffer('usc:' + b.dataset.coif); });
const PANNEAUX = [
  () => `<h1>${per ? E(qui) : 'Nouvelle personne'}</h1><p class="s">${per ? 'Ajoute ou retire des photos, puis recalcule.' : 'Dépose tes photos, le reste est automatique.'}</p>`
    + (per ? '' : ctl(`<input type="text" id="#ID" placeholder="Nom" value="${E(nom)}" aria-label="Nom" style="margin-bottom:12px">`, e => e.oninput = () => { nom = e.value; pied(); }))
    + ctl('<div class="z" id="#ID">Déposer des photos<br>ou cliquer pour choisir</div>', depose)
    + liste('Qualité', [['rapide', 'Rapide'], ['equilibre', 'Équilibrée'], ['max', 'Maximale'], ...(qualite() === 'perso' ? [['perso', 'Personnalisée']] : [])], qualite(), v => { Object.assign(opt, QUAL[v]); panneau(); })
    + O('groom', 'Cheveux en mèches') + O('corps', 'Ajouter le corps') + O('avatar_photo', 'Splats FlexAvatar') + splats()
    + plus(OL('couleur_photos', 'Couleur des photos', [['non', 'Inchangée'], ['peau', 'Peau harmonisée'], ['hvd', 'Blanc auto'], ['hvd+peau', 'Blanc auto + peau']])
      + ctl(`<p class="s" style="margin:12px 0 4px">Chemins sur le disque, un par ligne</p><textarea id="#ID" rows="3" aria-label="Chemins de photos">${E(chemins)}</textarea>`, e => e.oninput = () => chemins = e.value)
      + bouton('Ajouter ces chemins', essaie(async () => { const L = await poste('/api/chemins', { texte: chemins }); chemins = ''; range(L); }))
      + '<p class="s" style="margin-top:12px">Focale : écris « auto », « exif » ou un nombre de pixels sous chaque photo.</p>'),
  () => '<h1>Visage</h1><p class="s">Ressemble-t-il à la photo ?</p>' + comparaison() + (St()?.expr?.()?.morphs.some(m => m.nom.startsWith('mix ')) ? melange() : sapiens()) + '<h2>Yeux</h2>' + CC('cils', 'Cils') + CC('sourcils', 'Sourcils') + CC('cornee', 'Reflet de l’œil') + CC('bord interne', 'Bord humide des paupières') + iris()
    + express()
    + calcul(OL('forme', 'Moteur', [['gnm', 'GNM (conseillé)'], ['p3d', 'Pixel3DMM']]) + O('visage_contour', 'Front, joues et menton sur les contours') + O('menton', 'Hauteur du menton (juge)') + O('nez_forme', 'Nez calé sur les photos') + O('nez_dos', 'Dos du nez lu sur un profil') + O('paupieres', 'Contour des yeux calé') + O('levres_forme', 'Lèvres calées') + O('levres', 'Lèvres réalistes'))
    + plus(curs('Relief', opt.relief, 1, v => { opt.relief = v; pied(); }, 0, 2, .1) + O('mediane', 'Médiane (3 photos ou plus)') + O('cils', 'Fabriquer les cils') + O('sourcils', 'Fabriquer les sourcils') + O('humide', 'Fabriquer le bord humide') + O('cornee', 'Fabriquer le reflet')) + verifier(),
  () => '<h1>Peau</h1><p class="s">Clique une map pour la voir à la place de la photo.</p>' + maps() + texture() + '<h2>Aperçu immédiat</h2>' + [['brut', 'Rugosité'], ['spec', 'Reflets'], ['sss', 'SSS'], ['relief', 'Relief de peau']].map(([k, l]) => curs(l, mat[k], 50, v => { mat[k] = v; St().matiere({ [k]: v / 50 }); pied(); })).join('')
    + '<p class="s">Pour juger à l’écran : ces quatre curseurs ne changent pas les fichiers.</p>'
    + calcul(OL('texture', 'Texture', [['1024', '1K'], ['2048', '2K'], ['4096', '4K'], ['8192', '8K'], ['16384', '16K'], ['auto', 'Auto']]) + O('peau', 'Peau détaillée') + O('sr_photos', 'Super-résolution') + OC('temperature', 'Température', 6500, 3000, 10000, 100) + OC('saturation', 'Saturation', 1, 0, 2, .05) + OC('exposition', 'Exposition', 0, -2, 2, .1))
    + plus(OC('teinte', 'Teinte', 0, -100, 100, 5) + OC('gamma', 'Gamma', 1, .5, 2, .05) + OC('dominante', 'Dominante', 0, 0, 1, .05) + curs('Kandinsky', opt.kandinsky, 0, v => { opt.kandinsky = v; pied(); }, 0, 1, .05) + O('freeuv', 'Compléter les zones non vues')),
  () => cheveux(),
  () => '<h1>Corps</h1><p class="s">À partir des photos marquées « Corps ».</p>' + (per?.corps ? bouton('Voir le corps entier', () => { aff.mode = 'seul'; carte = null; voir('corps', true); scene(); D('corpsEntier').click(); }) + bouton('Voir la tête', () => { aff.mode = 'seul'; scene(); D('teteSeule').click(); }) : '<p>Pas encore de corps pour cette personne.</p>')
    + calcul(O('corps', 'Fabriquer le corps')) + '<p class="s" style="margin-top:14px">Proportions approximatives. Sous les habits, une sous-couche grise unie.</p>',
  () => '<h1>Export</h1><p class="s">Pour quel logiciel ?</p>' + Object.entries(EXPORTS).filter(([k]) => k !== 'Splats' || faits().length).map(([k, [t]]) => bouton(`${k}<small>${t}</small>`, () => { choixExp = k; panneau(); }, 'c1' + (k === choixExp ? ' on' : ''))).join('')
    + (choixExp === 'Sur mesure' ? '<h2>Formats</h2>' + ['obj', 'ply', 'glb', 'usda', 'splats_ply', 'splat'].map(f => caseA(f.toUpperCase().replace('_', ' '), surMesure.f.includes(f), v => surMesure.f = v ? [...surMesure.f, f] : surMesure.f.filter(x => x !== f), f.startsWith('splat') && !per?.splats)).join('') + liste('Unité', [['m', 'Mètres'], ['cm', 'Centimètres']], surMesure.u, v => surMesure.u = v) + curs('Échelle', surMesure.e, 1, v => surMesure.e = v, .1, 3, .05) : '') + '<div id="fi"></div>'];
function pied() {
  const n = modifs(), ici = occupe(), occ = !tache.fini; let h;
  if (ici) h = 'Tu peux regarder une autre personne pendant le calcul.' + bouton('Arrêter', essaie(() => poste('/api/arreter')));
  else if (!per) { const t = ph.filter(p => p.role.startsWith('Tête')).length; h = `<b>${t} photo${t > 1 ? 's' : ''} pour la tête.</b> Tu pourras tout retoucher ensuite.` + bouton(nom.trim() ? `Créer ${E(nom.trim())} en 3D` : 'Créer en 3D', lance, 'p', !t || occ); }
  else if (etape === 5) { const mh = choixExp === 'MetaHuman'; h = `<b>Contenu :</b> ${choixExp === 'Splats' ? 'splats ' + (faits().find(m => m.cle === splat)?.nom || '') + ', sans maillage' : 'tête'}${choixExp === 'Splats' ? '' : mh ? ' et corps' : ', maps'}${choixExp === 'Unreal' && per.cheveux ? ', cheveux' : ''}.` + (mh && !per.corps ? ' Il faut d’abord le corps (étape 5).' : '') + bouton(choixExp === 'Sur mesure' ? 'Exporter' : choixExp === 'Splats' ? 'Exporter les splats' : 'Exporter pour ' + choixExp, exporte, 'p', mh && !per.corps || !libre); }
  else h = n ? `<b>${n} changement${n > 1 ? 's' : ''} en attente.</b>` + bouton('Recalculer', lance, 'p', occ) + bouton('Annuler les changements', () => { opt = structuredClone(opt0); ph = structuredClone(per.photos); panneau(); scene(); })
    : '<b>À jour.</b> Aucun calcul en attente.' + (etape === 2 && Object.values(mat).some(v => v !== 50) ? bouton('Remettre l’aperçu', () => { mat = { ...MAT0 }; St().matiere({ brut: 1, spec: 1, sss: 1, relief: 1 }); panneau(); }) : '');
  q('a').innerHTML = h + (occ && !ici ? `<p class="s" style="margin:8px 0 0">Calcul en cours : ${E(tache.nom)}</p>` : ''); branche();
}
function panneau() {
  const g = q('g'), y = g.scrollTop, ici = occupe();
  q('nav').innerHTML = ETAPES.map((x, j) => `<button data-j="${j}" ${j && (!per || ici) ? 'disabled' : ''} class="${j === etape ? 'on' : ''}">${j + 1}. ${x}</button>`).join(''); q('nav').onclick = e => { const j = e.target.dataset.j; if (j != null) va(+j); };
  if (ici) {
    const r = rang(), s = tache.secondes || 0;
    g.innerHTML = `<h1>Création en cours</h1><p class="s">${Math.floor(s / 60)} min ${s % 60} s. Compte 10 à 20 minutes, cheveux compris.</p><div class="bar"><div style="width:${Math.round(100 * (r + .5) / JALONS.length)}%"></div></div><ol>${JALONS.map(([t], i) => `<li class="${i < r ? 'ok' : i === r ? 'en' : 'no'}">${t}</li>`).join('')}</ol><p class="s">${E((log.filter(l => l.trim()).at(-1) || '').slice(0, 160))}</p>`;
  } else {
    const ouverts = Object.fromEntries([...g.querySelectorAll('details')].map(d => [d.firstElementChild.textContent, d.open]));
    g.innerHTML = PANNEAUX[etape](); g.querySelectorAll('details').forEach(d => { const o = ouverts[d.firstElementChild.textContent]; if (o !== undefined) d.open = o; }); branche();
    if (etape === 5 && per) api('/api/fichiers/' + url(qui)).then(liens).catch(() => {});
  }
  legende(); pied(); g.scrollTop = y;
}
function va(j) {
  if (j === 5) aff.mode = 'seul'; else if (j && j < 4 && aff.mode === 'seul') aff.mode = 'duo'; if (j !== etape) { q('g').innerHTML = ''; carte = null; }
  if (j !== 1 && aff.aspect === 'cmp') aff.aspect = 'pbr';
  if (j !== 2) { if (aff.aspect === 'plat') aff.aspect = 'pbr'; if (libre && St().calques.pinceau.outil) St().calques.outil(''); }
  etape = j; q('g').scrollTop = 0; history.replaceState(null, '', `#${url(qui)}/${j + 1}`); panneau(); scene();
}
async function personnes() { const L = await api('/api/personnes'); q('qui').innerHTML = `<option value="${NEUF}">Nouvelle personne</option>` + L.map(n => `<option>${E(n)}</option>`).join(''); q('qui').value = L.includes(qui) ? qui : NEUF; return L; }
async function choisir(n) {
  qui = n; q('qui').value = n; carte = null; splat = 'avatar'; methode = 'avatar'; juge = null; if (choixExp === 'Splats') choixExp = 'Blender'; mat = { ...MAT0 }; aff = { mode: 'duo', aspect: 'pbr', vue: 0 }; vuePosee = ''; angle = 35; force = 50; champ = 30; q('pop').style.display = 'none';
  if (n === NEUF) { per = null; nom = !tache.fini ? tache.nom : ''; ph = []; opt = structuredClone(defaut); opt0 = structuredClone(defaut); libre = false; essaiOuvre++; q('s3').src = 'about:blank'; va(0); return; }
  const p = await api('/api/personne/' + url(n)); if (qui !== n) return; per = p; nom = n; ph = structuredClone(p.photos); opt = structuredClone(p.options); opt0 = structuredClone(p.options); ph0 = signe(ph); va(etape);
  if (occupe()) return; const ok = await ouvre(n); if (qui !== n) return; if (!ok) { avis('La vue 3D ne répond pas.'); return; }
  aff.vue = Math.max(0, St().donnees().vues.findIndex(v => v.principale)); panneau(); scene();
  const pv = St().peauVoulue(), mp_ = St().donnees().maps; if (pv === 'calques' ? mp_.calques : (mp_.choix || []).some(c => c.cle === pv && c.url)) await choixPeau(pv);
}
q('qui').onchange = essaie(e => { if (!etape && e.target.value !== NEUF) etape = 1; return choisir(e.target.value); });
const defaut = await api('/api/defaut'), toutes = await personnes(), h = decodeURIComponent(location.hash.slice(1)).split('/');
tache = await api('/api/etat'); log = tache.lignes; etape = Math.min(5, Math.max(0, (+h[1] || 2) - 1));
if (!tache.fini) suivre();
window.atelier = { etat: () => ({ qui, nom, etape, aff, libre, opt, modifs: modifs(), tache }) };
await essaie(choisir)(toutes.includes(h[0]) ? h[0] : NEUF);
