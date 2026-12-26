// Atelier 3D : la page qui entoure le studio. Le studio (studio.html?ecran=nu, dans un cadre) dessine la 3D ; cette page le pilote.
const q = i => document.getElementById(i), E = t => String(t ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt()};`), NEUF = '__neuf', url = encodeURIComponent;
const attends = ms => new Promise(r => setTimeout(r, ms));
async function api(u, o) {
  let r; try { r = await fetch(u, o); } catch { throw Error('Le serveur de l’atelier ne répond pas : vérifier qu’il est toujours lancé, puis recharger la page.'); }
  const j = await r.json().catch(() => ({ erreur: `réponse illisible (${r.status})` }));
  if (!r.ok || j.erreur) throw Object.assign(Error(j.erreur || r.status), { conseil: j.conseil, serveur: true }); return j;
}
const poste = (u, j) => api(u, { method: 'POST', body: JSON.stringify(j || {}) });
let minuterie;
function avis(t, b, f) { const a = q('avis'); a.textContent = t; if (b) { const x = document.createElement('button'); x.textContent = b; x.onclick = () => { a.hidden = true; f(); }; a.append(x); } a.hidden = !t; clearTimeout(minuterie); minuterie = setTimeout(() => q('avis').hidden = true, 9000); }
// une erreur reste affichee jusqu'a fermeture, avec le detail et le conseil ; elle est aussi dans le journal du poste
function alerte(titre, lignes, conseil) {
  const d = q('de'); d.querySelector('h1').textContent = titre; d.querySelector('pre').textContent = lignes.join('\n\n') + (conseil ? '\n\nQue faire : ' + conseil : ''); if (!d.open) d.showModal();
}
const signale = (m, detail) => fetch('/api/log', { method: 'POST', body: JSON.stringify({ message: m, detail }) }).catch(() => {});
function erreur(e) {
  if (!e?.serveur) signale(e?.message || String(e), e?.stack);                  // celles du serveur y sont deja
  const m = e?.message || String(e); alerte('Erreur', m.startsWith('Lancement refusé : ') ? ['Lancement refusé :', ...m.slice(19).split(' ; ').map(x => '• ' + x)] : [m], e?.conseil);
}
const essaie = f => async (...a) => { try { return await f(...a); } catch (e) { erreur(e); } };
const previent = (L, titre = 'Avertissement') => { if (L?.length) alerte(titre, L.map(x => '• ' + x)); };
addEventListener('error', e => signale(e.message, `${e.filename}:${e.lineno}\n${e.error?.stack || ''}`));
addEventListener('unhandledrejection', e => erreur(e.reason));

// panneaux : numeros gardes dans les adresses ; la barre les range en sections, dans l'ordre du travail
const ETAPES = ['Photos', 'Visage', 'Peau', 'Cheveux', 'Corps', 'Export', 'Conversion', 'Générer', 'Splats', 'Mesh', 'Analyser'], SECTIONS = [['Photos', [0]], ['Analyser', [10]], ['Générer', [7]], ['Corriger', [1, 3]], ['Mélanger', [8, 9, 4]], ['Skins', [2]], ['Convertir', [6]], ['Exporter', [5]]];
const sections = () => per?.seul ? [['Photos', [0]], ['Analyser', [10]], ['Générer', [7]], ['Corriger', [1]], ['Mélanger', [8]], ['Skins', [2]], ['Convertir', [6]]] : SECTIONS, sectionDe = j => sections().find(x => x[1].includes(j)) || sections()[0], MAT0 = { brut: 50, spec: 50, sss: 50, relief: 50 };
let qui = NEUF, nom = '', per = null, ph = [], opt = {}, opt0 = {}, ph0 = '', etape = 0, carte = null, libre = false;
let aff = { mode: 'seul', aspect: 'pbr', vue: 0 }, tache = { fini: true }, log = [], mat = { ...MAT0 }, choixExp = 'Blender', chemins = '';
let coif = null, courbe = 'epaisseur', filtre = 'tous', expAuto = true, accordAuto = true;
let niv = localStorage.getItem('atelier-niveau') === 'expert' ? 'expert' : 'zone', zone = 'nez', peinture = null;      // niveau : simple, zone, expert ; peinture : null ou la texture a peindre
const signe = L => JSON.stringify(L.map(p => [p.chemin, p.role, p.focale, !!p.principale]));

// --- historique : un etat = curseurs, peau, maps et calques ; tout changement garde d'abord l'etat d'avant
let H = [], R_ = [], dernierGeste = '', tGeste = 0, muet = false;
const MAPS = ['normal', 'roughness', 'specular', 'sss'], forme_ = p => Object.fromEntries(Object.entries(p).filter(([k, w]) => w && (k.startsWith('zone ') || k.startsWith('mix ') || k === 'correction Sapiens2')));
const corpsMemo = () => { const { peau, accord, reference } = St().corps(); return { peau, accord, reference }; };
const memo = () => ({ poids: forme_(St().poids()), peau: St().quellePeau(), maps: Object.fromEntries(MAPS.map(k => [k, St().maps(k)])), teint: St().teint(), poils: St().poils(), corps: corpsMemo(), matieres: St().matieres(), cal: St().calques.memoire() });
const menage = () => St().calques.menage([...H, ...R_].map(m => m.cal));
function pousse(geste = '') {               // geste : un curseur qu'on fait glisser ne compte qu'une fois
  if (muet || !libre) return; const t = performance.now(); if (geste && geste === dernierGeste && t - tGeste < 900) { tGeste = t; return; } dernierGeste = geste; tGeste = t; H.push(memo()); R_ = []; if (H.length > 60) H.shift(); menage(); entete();
}
async function applique(m) {
  muet = true;
  try {
    const p = St().poids(), autres = Object.fromEntries(Object.entries(p).filter(([k]) => !(k.startsWith('zone ') || k.startsWith('mix ') || k === 'correction Sapiens2'))); St().posePoids({ ...autres, ...m.poids }); for (const k of MAPS) if (St().maps(k) !== m.maps[k]) St().maps(k, m.maps[k]);
    if (m.teint) St().teint(m.teint); if (m.poils) St().poils(m.poils); if (m.corps) await St().peauCorps(m.corps); if (m.matieres) await St().matieres({ ...Object.fromEntries(Object.keys(St().matieres()).map(k => [k, null])), ...m.matieres });
    if (m.cal && St().calques.ouvert()) { St().calques.rappeler(m.cal); gardeCalques(); } if (m.peau !== St().quellePeau()) await posePeau(m.peau);
  } finally { muet = false; }
}
const annuler = essaie(async () => { if (q('an').disabled) return; dernierGeste = ''; R_.push(memo()); await applique(H.pop()); panneau(); scene(); }), retablir = essaie(async () => { if (q('re').disabled) return; dernierGeste = ''; H.push(memo()); await applique(R_.pop()); panneau(); scene(); });
function entete() { const fige = !libre || etape === 0 || aff.aspect === 'avatar'; q('an').disabled = !H.length || fige; q('re').disabled = !R_.length || fige; q('ver').disabled = !per || occupe(); q('avant').hidden = !H.length || !libre || q('td').hidden || !!peinture || !!aff.div || ['avatar', 'plat', 'cmp'].includes(aff.aspect); }
let etatAvant = null;
for (const [t, v] of [['pointerdown', 1], ['pointerup', 0], ['pointerleave', 0], ['pointercancel', 0]]) q('avant').addEventListener(t, essaie(async () => { if (v && !etatAvant && H.length) { etatAvant = memo(); await applique(H.at(-1)); } else if (!v && etatAvant) { const m = etatAvant; etatAvant = null; await applique(m); } }));
q('avant').onkeydown = e => { if (e.key === ' ' && !e.repeat) q('avant').dispatchEvent(new Event('pointerdown')); }; q('avant').onkeyup = e => { if (e.key === ' ') q('avant').dispatchEvent(new Event('pointerup')); }; q('avant').oncontextmenu = e => e.preventDefault();
q('an').onclick = () => annuler(); q('re').onclick = () => retablir();
addEventListener('keydown', e => { if ((e.ctrlKey || e.metaKey) && !(e.target.matches?.('textarea,input:not([type=range]):not([type=checkbox])'))) { const k = e.key.toLowerCase(); if (k === 'z' || k === 'y') { e.preventDefault(); k === 'y' || e.shiftKey ? retablir() : annuler(); } } });
// --- versions : gardees sur le disque, avant chaque recalcul ou a la demande
const mini = () => { try { const c = document.createElement('canvas'), i = D('c'); c.width = 200; c.height = 200; const n = Math.min(i.width, i.height); return new Promise(ok => { const m = new Image(); m.onload = () => { const x = c.getContext('2d'); x.fillStyle = '#18181c'; x.fillRect(0, 0, 200, 200); x.drawImage(m, (m.width - n) / 2, (m.height - n) / 2, n, n, 0, 0, 200, 200); ok(c.toDataURL('image/jpeg', .85)); }; m.onerror = () => ok(null); m.src = St().capture(); }); } catch { return null; } };
const ecran = () => libre ? { poids: forme_(St().poids()), peau: St().quellePeau(), maps: Object.fromEntries(MAPS.map(k => [k, St().maps(k)])), teint: St().teint(), poils: St().poils(), corps: corpsMemo() } : {};
const quand = t => new Date(t * 1000).toLocaleString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' });
let enVersion = false;
const agit = essaie(async (action, o = {}) => {
  if (enVersion) return; enVersion = true; const n = qui; versions();
  try {
    if (calqSale && St().calques.ouvert()) await ecritCalques(); const r = await poste('/api/versions/' + url(n), { action, etat: ecran(), image: libre ? await mini() : null, ...o }); if (qui !== n) return; per.versions = r.versions;
    if (action === 'remettre') { try { localStorage.removeItem('studio:' + n); } catch { /* rien */ } const e = r.etat || {}; await choisir(n); if (qui === n && libre && e.poids) { await applique({ poids: e.poids, peau: e.peau || 'albedo', maps: e.maps || {}, teint: { rougeur: 0, bronzage: 0, duvet: 0, mouille: 0, sueur: 0, coulures: 0, suivi: .4, grain: .5, ...e.teint }, poils: e.poils, cal: null }); H = []; R_ = []; panneau(); scene(); } q('tir').hidden = true; avis('Version remise. L’état d’avant est gardé dans Versions.'); } else avis(action === 'garder' ? 'Version gardée.' : 'Version supprimée.');
  } finally { enVersion = false; if (!q('tir').hidden) versions(); entete(); }
});
function versions() {
  const L = per?.versions || []; q('tir').hidden = false;
  q('tir').innerHTML = '<div class="dt"><h1>Versions</h1>' + bouton('Fermer', () => q('tir').hidden = true, '') + '</div><p class="s">Une version est gardée avant chaque recalcul : forme, peau, peinture et splats compris. Les cinq dernières automatiques restent, les tiennes toujours.</p>' + bouton(enVersion ? 'En cours…' : 'Garder l’état actuel', () => agit('garder'), 'p', enVersion || !libre)
    + (L.length ? L.map(v => `<div class="ve">${v.image ? `<img src="${E(v.image)}" alt="">` : '<span></span>'}<div><b>${E(v.nom)}</b><div class="s">${quand(v.date)}</div><div class="lg">` + bouton('Revenir ici', essaie(async () => { if (await demande(`Revenir à « ${v.nom} » du ${quand(v.date)} ? L’état actuel sera gardé.`, 'Revenir', 'Rester ici')) agit('remettre', { id: v.id }); }), 'w', enVersion) + bouton('Supprimer', essaie(async () => { if (await demande(`Supprimer définitivement « ${v.nom} » du ${quand(v.date)} ?`, 'Supprimer', 'Garder')) agit('supprimer', { id: v.id }); }), 'w', enVersion) + '</div></div></div>').join('') : '<p class="s" style="margin-top:14px">Aucune version pour l’instant.</p>') + bouton('Voir le journal du dernier calcul', () => ouvreJournal()); branche();
}
q('ver').onclick = () => q('tir').hidden ? versions() : q('tir').hidden = true;

// --- petits controles : chacun porte son action, attachee apres insertion dans la page
const sousOnglets = () => { const S = per ? sectionDe(etape)[1] : []; return S.length < 2 ? '' : '<div class="seg niv" role="group" aria-label="Dans cette section">' + S.map(j => bouton(ETAPES[j], () => va(j), j === etape ? 'on' : '')).join('') + '</div>'; };
const choixObjet = () => !per || per.seul || ![1, 2].includes(etape) ? '' : '<div class="seg niv" role="group" aria-label="Type de tête">' + [['tete', 'Mesh'], ['splats', 'Splats']].map(([k, t]) => bouton(t, () => objet(k), (aff.aspect === 'avatar') === (k === 'splats') ? 'on' : '')).join('') + '</div>';
// --- fusion en direct : ingredients calcules une fois (5 s), puis curseurs et pinceau sans attendre
let direct = null, pin = { outil: '', taille: 14, doux: 60, force: 100 }, voirDeg = false; const fus = () => St()?.fusion, LIVE = ['raccord_mm', 'decalage_mm', 'douceur', 'relief', 'couleur'], cleDirect = x => [qui, x.valeurs.base, x.valeurs.visage, x.valeurs.zone].join('|');
const directOK = x => x && direct?.cle === cleDirect(x) && !!fus()?.pret(), laFusion = () => per?.methodes_splats.find(m => m.cle === 'fusion');
function vueFusion() { const x = laFusion(), v = etape === 8 && aff.aspect === 'avatar' && !aff.div && methode === 'fusion' && !plie && directOK(x); fus()?.montre(v); if (v) { for (const n of nuages()) voir(n, false); fus().pinceau(pin, gardeMasque); } else { fus()?.pinceau(null); if (libre && aff.aspect === 'avatar' && cachees && !aff.div) montreSplat(); } q('z').classList.toggle('peint', !!peinture || v && !!pin.outil); if (v) q('leg').textContent = pin.outil ? 'Peins sur la tête ; à côté, glisse pour tourner' : 'Fusion en direct'; }
const gardeMasque = essaie(async () => { const n = qui; await poste('/api/fusion_masque/' + url(n), { image: fus().exporte() }); });
const enDirect = essaie(async x => { if (direct?.attente) return; const n = qui, c = cleDirect(x); direct = { cle: '', attente: true }; panneau(); avis('Je prépare la fusion…'); try { const r = await poste('/api/fusion_direct/' + url(n), { valeurs: x.valeurs }); if (qui !== n) return; await fus().charge(r.url, r.masque); fus().regle(x.valeurs); fus().degrade(voirDeg); direct = { cle: c }; avis('Prêt : les curseurs agissent tout de suite.'); } finally { if (direct?.attente) direct = null; panneau(); scene(); } });
let minFus = 0; const regleFusion = (x, k, v) => { x.valeurs[k] = v; fus()?.regle({ [k]: v }); clearTimeout(minFus); minFus = setTimeout(() => gardeReglages(x), 500); };
function panneauFusion(x) {
  const V = x.valeurs, D_ = k => x.parametres.find(p => p.cle === k), ok = directOK(x), src = k => liste(E(D_(k).nom), D_(k).choix.map(c => [c, E(nomChoix(x, D_(k), c))]), V[k], v => { V[k] = v; gardeReglages(x); if (ok) enDirect(x); else panneau(); scene(); }), cu = k => { const p = D_(k); return curs(E(p.nom), V[k], p.defaut, v => regleFusion(x, k, v), p.min, p.max, k.startsWith('z_') ? 5 : 1); }, outil = (k, t) => bouton(t, () => { pin.outil = pin.outil === k ? '' : k; panneau(); scene(); }, pin.outil === k ? 'on' : '');
  return '<div class="seg niv" role="group" aria-label="Façon de faire">' + [['remplacer', 'Remplacer'], ['adapter', 'Adapter']].map(([k, t]) => bouton(t, () => { regleFusion(x, 'mode', k); panneau(); }, V.mode === k ? 'on' : '')).join('') + `</div><p class="s">${V.mode === 'adapter' ? 'Les points de la tête complète restent, ils se déplacent vers la forme de l’autre.' : 'Le visage de l’autre moteur prend la place, avec un dégradé au bord.'}</p>`
    + src('base') + src('visage') + src('zone')
    + (ok ? '' : bouton(direct?.attente ? 'Préparation…' : 'Régler en direct<small>environ 5 s, puis tout est immédiat</small>', () => enDirect(x), 'p', !!direct?.attente || !tache.fini || !libre))
    + '<h2>Dégradé</h2>' + LIVE.map(cu).join('') + (ok ? caseA('Montrer le dégradé en orange', voirDeg, v => { voirDeg = v; fus().degrade(v); }) : '')
    + '<h2>Part de l’autre moteur, par zone</h2>' + x.parametres.filter(p => p.cle.startsWith('z_')).map(p => cu(p.cle)).join('')
    + (ok ? '<h2>Zone à la main</h2><div class="pu">' + outil('ajouter', 'Ajouter') + outil('retirer', 'Retirer') + outil('neutre', 'Gommer') + '</div>' + (pin.outil ? curs('Taille (mm)', pin.taille, 14, v => pin.taille = v, 3, 60) + curs('Douceur', pin.doux, 60, v => pin.doux = v, 0, 100, 5, ' %') + curs('Force', pin.force, 100, v => pin.force = v, 5, 100, 5, ' %') : '')
      + '<div class="ligne">' + bouton('Annuler', () => { if (fus().annuler()) gardeMasque(); }, 'w') + bouton('Effacer', () => { fus().vide(); gardeMasque(); }, 'w') + '</div>'
      + ctl('<input type="file" id="#ID" accept="image/*" hidden data-alpha>', e => e.onchange = essaie(async () => { const f = e.files[0]; if (!f) return; if (V.zone !== 'peinte') { V.zone = 'peinte'; await gardeReglages(x); await enDirect(x); } const u = URL.createObjectURL(f); try { await fus().image(u); } finally { URL.revokeObjectURL(u); } await gardeMasque(); panneau(); scene(); })) + bouton('Charger une image alpha<small>au cadre de la photo ; blanc ou opaque = autre moteur</small>', () => q('g').querySelector('[data-alpha]').click(), 'w') : '')
    + bouton('Valeurs par défaut', () => { for (const p of x.parametres) if (!['base', 'visage', 'zone'].includes(p.cle)) V[p.cle] = p.defaut; fus()?.regle(V); gardeReglages(x); panneau(); });
}
function splats() {                      // nuage de points : un moteur, ses presets et parametres ; le maillage ne change pas
  if (!externe) { externe = { fini: true }; essaie(suisExterne)(); }
  if (per.seul && !per.methodes_splats.some(x => x.fait) && !per.moteurs_externes.some(x => x.couche)) return '<h1>Splats</h1><p class="s">Aucun nuage à montrer : choisis des moteurs dans Générer.</p>';
  const fin = etape === 2, mix = etape === 8 || fin, L = per.methodes_splats.filter(x => (x.categorie === 'mix') === mix && (!mix || (x.cle === 'net') === fin)), X = mix ? [] : per.moteurs_externes || [], m = [...L, ...X].find(x => x.cle === methode) || L[0], f = L.filter(x => x.fait), A = L.find(x => x.cle === 'avatar'), D_ = { avatar: 'Cheveux compris, la plus fidèle de côté', sapiens: 'Toutes les photos réunies, fidèle de face et de côté', sapiens1: 'Très fidèle de face, vide sur les côtés', sharp: 'Une seule photo, trouée de côté', hybride: 'Mélange de Sapiens2 et SHARP', match: 'Tête complète, plus floue', facelift: 'Une seule photo, tête complète ; côtés et arrière inventés', fusion: 'Cheveux et arrière d’un moteur, visage plus net d’un autre', net: 'Chaque vue agrandie par ComfyUI, puis remise dans le nuage ; détail deviné', tete_corps: 'La tête en splats sur le corps, cou et teinte raccordés' }, T_ = { avatar: '2 à 4 min', sapiens: '1 à 5 min', sapiens1: '10 s', sharp: '20 s', hybride: '40 s', match: '25 s', fusion: '30 s', net: '2 min', tete_corps: '30 s' }, P = X.filter(x => x.posable), Y = X.filter(x => x.nuage && !x.posable && x.categorie !== 'vues'), cam = !per.seul || L.some(x => x.fait);
  const note = c => { const r = per.ressemblance?.[c]; return r ? `<small>Visage : ${r.face.toFixed(2)} de face${r.autres === null ? '' : `, ${r.autres.toFixed(2)} aux autres angles`}</small>` : ''; };
  const une = x => bouton(`<span><b>${E(x.nom)}</b><small>${D_[x.cle] || E(x.texte)}</small>${note(x.cle)}</span><span class="et ${x.fait ? '' : 'n'}">${x.externe && !x.couche ? (x.fait ? 'Créé' : x.manque.length ? 'Non installé' : 'Prêt') : x.externe || x.fait ? (x.cle === splat && couche(x.couche) ? 'Affichée' : 'Créée') : 'environ ' + T_[x.cle]}</span>`, () => { plie = x === m && !plie; methode = x.cle; if (x.externe ? x.couche : x.fait) splat = x.cle; panneau(); scene(); if (!plie) q('g').querySelector('.li.on')?.scrollIntoView({ block: 'nearest' }); }, 'li' + (x === m ? ' on' : '')) + (x === m && !plie ? `<div class="sous">${x.cle === 'fusion' ? panneauFusion(x) : reglagesMoteur(x)}${x.nuage && !x.posable && x.couche ? tourneNuage(x) : ''}${x.externe ? boutonExterne(x) : bouton(enAvatar ? 'En cours…' : `${x.cle === 'fusion' ? 'Enregistrer cette fusion' : `${x.fait ? 'Refaire' : 'Créer'} avec ${E(x.nom)}`}<small>environ ${T_[x.cle]}</small>`, faitAvatar, 'w', enAvatar || !tache.fini)}${generationsDe(x)}</div>` : '');
  if (mix) {
    methode = m.cle;
    const pret = k => per.methodes_splats.some(x => x.cle === k && x.fait) || (per.moteurs_externes || []).some(x => x.cle === k && x.couche);
    for (const x of L) for (const p of x.parametres) if (['base', 'visage', 'source'].includes(p.cle) && !pret(x.valeurs[p.cle])) x.valeurs[p.cle] = p.choix.find(pret) || x.valeurs[p.cle];
    const V = L.filter(x => x.cle !== 'tete_corps' || per.corps && !per.seul);
    return (fin ? '<h1>Finition des splats</h1><p class="s">Plus de points, plus de détail. À faire en dernier, sur le résultat choisi. Le détail ajouté est deviné, pas mesuré.</p>' : '<h1>Mélanger</h1><p class="s">À partir de splats déjà créés. Les originaux sont gardés.</p>') + V.map(une).join('') + (V.length < L.length ? `<p class="s">Tête et corps en splats : ${per.seul ? 'demande un mesh et un corps.' : 'demande d’abord un corps (Générer).'}</p>` : '') + '<div id="fi"></div>';
  }
  if (!cam) return '<h1>Splats</h1><p class="s">Sans mesh. Taille estimée à partir de l’écart moyen entre les yeux.</p>' + [...P, ...Y].filter(x => x.fait || x.couche).map(une).join('') + '<h2>Autres moteurs</h2><p class="s">Sapiens2, FlexAvatar, SHARP posé et MATCH ont besoin de la caméra : environ 4 min la première fois.</p>' + bouton('Choisir les moteurs', () => va(7));
  return '<h1>Splats</h1><p class="s">Très ressemblants, à regarder. Ils gardent la lumière des photos, sans rééclairage.</p>' + une(A) + L.filter(x => x.cle === 'sapiens').map(une).join('') + P.map(une).join('') + `<details ${L.some(x => !['avatar', 'sapiens'].includes(x.cle) && (x.cle === methode || x.fait)) ? 'open' : ''}><summary>Autres méthodes, moins fidèles de côté</summary>` + L.filter(x => x !== A && x.cle !== 'sapiens' && !(per.seul && x.cle === 'hybride')).map(une).join('') + '</details>'
    + (Y.length ? `<details ${Y.includes(m) || Y.some(x => x.fait) ? 'open' : ''}><summary>Autres moteurs, non calés sur la tête</summary><p class="s">Tête ou corps entier. Taille et place estimées d’après l’encombrement.</p>` + Y.map(une).join('') + '</details>' : '')
    + (per.seul ? '<h2>Aller plus loin</h2><p class="s">Un mesh donne la peau rééclairable, les cheveux et le corps.</p>' + bouton('Ajouter le mesh', () => { opt.forme = 'gnm'; va(7); }) : f.length || P.some(x => x.couche) ? bouton(enNote ? 'Mesure en cours…' : 'Mesurer la ressemblance<small>1 à 5 min, contre tes photos (1 = identique)</small>', mesureNotes, '', enNote || !tache.fini) : '') + '<div id="fi"></div>' + (per.seul ? '' : blocMoteurs('vues', 'Splats depuis une vidéo ou des vues autour'));
}
// moteurs rangés à l'étape qu'ils servent ; un moteur ouvert à la fois par catégorie
const CATEGORIE = { 1: ['visage', 'Autres moteurs de visage'], 3: ['cheveux', 'Autres moteurs de cheveux'], 4: ['corps', 'Autres moteurs de corps'] }, ouvert = {};
function blocMoteurs(cat, titre) {
  const X = (per?.moteurs_externes || []).filter(x => x.categorie === cat && (cat === 'vues' || !x.nuage || x.aussi_mesh)); if (!X.length) return '';
  if (!externe) { externe = { fini: true }; essaie(suisExterne)(); }
  const m = X.find(x => x.cle === ouvert[cat]);
  return `<details ${m ? 'open' : ''}><summary>${titre}</summary>` + X.map(x => bouton(`<span><b>${E(x.nom)}</b><small>${E(x.texte)}</small></span><span class="et ${x.fait ? '' : 'n'}">${x.fait ? 'Créé' : x.manque.length ? 'Non installé' : x.cle === 'sipp' ? 'À démarrer' : 'Prêt'}</span>`, () => { ouvert[cat] = x.cle === ouvert[cat] ? '' : x.cle; panneau(); }, 'li' + (x === m ? ' on' : '')) + (x === m ? `<div class="sous">${reglagesMoteur(m)}${boutonExterne(m)}</div>` : '')).join('') + '</details>';
}
// un nuage non cale peut arriver couche ou retourne : quarts de tour, gardes pour la prochaine fois
const tourneNuage = x => '<p class="s">Mal orienté ? Un quart de tour à la fois.</p><div class="ligne">' + ['Bascule', 'Tourne', 'Penche'].map((t, i) => bouton(t, essaie(async () => { const n = qui; await poste('/api/nuage_tour/' + url(n), { methode: x.cle, axe: i }); if (await ouvre(n) && qui === n) { splat = x.cle; vuePosee = ''; aff.aspect = 'avatar'; panneau(); scene(); } }))).join('') + '</div>';
async function relitMoteurs() { const n = qui, p = await api('/api/personne/' + url(n)); if (qui !== n) return; per.moteurs_externes = p.moteurs_externes; per.methodes_splats = p.methodes_splats; panneau(); }
const gardeReglages = m => m.creation ? (opt.splats_reglages = { ...opt.splats_reglages, [m.cle]: { ...m.valeurs } }) : essaie(() => poste('/api/moteur_config/' + url(qui), { methode: m.cle, valeurs: m.valeurs }))();
let plie = false; const reference = {};    // generation choisie, par moteur
function generationsDe(m) {              // resultats conserves : en remettre un a l'ecran, ou repartir de ses reglages
  const G = m.generations || []; if (!G.length) return '';
  const g = G.find(x => x.id === reference[m.cle]) || G.find(x => x.affichee) || G[0], n = qui, nomG = x => new Date(x.date * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' }) + (x.affichee ? ' (affichée)' : '');
  const ecarts = m.parametres.filter(p => Object.hasOwn(g.valeurs, p.cle) && g.valeurs[p.cle] !== m.valeurs[p.cle]).map(p => p.nom), libre_ = tache.fini && (!externe || externe.fini) && !enAvatar;
  return '<h2>Génération de référence</h2>' + liste('Partir de', G.map(x => [x.id, nomG(x)]), g.id, v => { reference[m.cle] = v; panneau(); })
    + `<p class="s">${ecarts.length ? 'Réglages différents : ' + ecarts.map(E).join(', ') + '.' : 'Mêmes réglages que ceux ci-dessus.'}</p>`
    + (g.affichee ? '' : bouton('Afficher cette génération<small>sans recalcul, l’autre reste conservée</small>', essaie(async () => {
        await poste('/api/generation/' + url(n), { methode: m.cle, id: g.id }); if (qui !== n) return; delete reference[m.cle]; await relitMoteurs(); avis('Je charge cette génération…');
        if (await ouvre(n) && qui === n) { splat = m.cle; vuePosee = ''; aff.aspect = 'avatar'; panneau(); scene(); avis('Génération remise à l’écran.'); } }), 'w', !libre_))
    + (ecarts.length ? bouton('Reprendre ses réglages<small>puis relancer le calcul</small>', essaie(async () => {
        const v = { ...m.valeurs }; for (const p of m.parametres) if (Object.hasOwn(g.valeurs, p.cle)) v[p.cle] = g.valeurs[p.cle];
        await poste('/api/moteur_config/' + url(n), { methode: m.cle, valeurs: v }); if (qui === n) { await relitMoteurs(); avis('Réglages repris, sans recalcul.'); } })) : '');
}
const nomChoix = (m, x, k) => { if (m.categorie !== 'mix') return k; if (x.cle === 'modele') { const a = agrandisseurs.find(a => a.cle === k); return a ? a.nom + (a.manque.length ? ' (non installé)' : '') : k; }
  const s = ['base', 'visage', 'source'].includes(x.cle) && [...per.methodes_splats, ...(per.moteurs_externes || [])].find(y => y.cle === k); return s ? s.nom + (s.fait || s.couche ? '' : ' (pas créé)') : k; };
function reglagesMoteur(m) {              // presets puis chaque parametre, avec sa valeur de depart
  const egal = p => m.parametres.every(x => x.type === 'chemin' || p.valeurs[x.cle] === m.valeurs[x.cle]), choisi = m.presets.find(egal)?.nom || '';
  const applique = n => { const p = m.presets.find(x => x.nom === n); if (!p) return; for (const x of m.parametres) if (x.type !== 'chemin' || (p.perso && p.valeurs[x.cle])) m.valeurs[x.cle] = p.valeurs[x.cle]; gardeReglages(m); panneau(); };
  const change = (cle, v) => { m.valeurs[cle] = v; gardeReglages(m); };
  const saisie = (x, type, v, extra, lire) => ctl(`<div class="o"><label for="#ID" title="${E(x.aide)}">${E(x.nom)}</label><input type="${type}" id="#ID" value="${E(String(v))}" ${extra}></div>`, e => e.onchange = () => change(x.cle, lire(e.value)));
  const un = x => { const v = m.valeurs[x.cle];
    if (x.type === 'case') return caseA(E(x.nom), v, n => change(x.cle, n));
    if (x.type === 'choix') return liste(E(x.nom), x.choix.map(k => [k, E(nomChoix(m, x, k))]), v, n => change(x.cle, n));
    if (x.type === 'chemin' || x.type === 'texte') return saisie(x, 'text', v, `placeholder="${E(x.aide)}"`, t => t);

    return saisie(x, 'number', v, `min="${x.min}" max="${x.max}" step="${x.type === 'entier' ? 1 : 'any'}"`, Number); };
  return `<p class="s">Entrées : ${E(m.entrees)}<br>Sorties : ${E(m.sorties)}<br>Durée : ${E(m.duree)}</p>`
    + liste('Preset', [...(choisi ? [] : [['', 'Personnalisé']]), ...m.presets.map(p => [p.nom, E(p.nom)])], choisi, applique) + (m.parametres.some(x => x.type === 'case') && (!m.externe || m.posable || niv === 'expert') ? '<h2>Améliorations</h2>' : '') + [...m.parametres].sort((a, b) => (b.type === 'case') - (a.type === 'case') || a.cle.startsWith('z_') - b.cle.startsWith('z_')).filter(x => niv === 'expert' || m.creation || m.categorie === 'mix' || ((!m.externe || m.posable) && x.type === 'case')).map(un).join('')
    + (m.creation ? '' : bouton('Valeurs par défaut', () => applique('Défaut')) + '<details><summary>Gérer les presets</summary>' + mesPresets(m, choisi) + '</details>' + (m.externe ? bouton('État de l’installation', essaie(() => etatInstallation(m))) : '') + (m.externe && (niv === 'expert' || m.manque.length) ? installation(m) : ''));
}
// mesures prises sur la personne : la vérité de référence des moteurs de corps, reprise par l'export et par SIPP
const MESURES = [['stature_cm', 'Stature (cm)'], ['masse_kg', 'Masse (kg)'], ['tour_poitrine_cm', 'Tour de poitrine (cm)'], ['tour_taille_cm', 'Tour de taille (cm)'], ['tour_hanches_cm', 'Tour de hanches (cm)'], ['longueur_bras_cm', 'Longueur du bras (cm)'], ['entrejambe_cm', 'Entrejambe (cm)']];
function mesuresPersonne() {
  if (!per) return '';
  const M = per.mesures || (per.mesures = {}), h = M.hauteur_modele_cm, garde = essaie(async () => { const n = qui, r = await poste('/api/mesures/' + url(n), M); if (qui === n) { per.mesures = r; panneau(); } });
  const champ = ([k, t]) => ctl(`<div class="o"><label for="#ID">${t}</label><input type="number" step="any" id="#ID" value="${E(String(M[k] ?? ''))}"></div>`, e => e.onchange = () => { M[k] = e.value; garde(); });
  return '<div class="k"><h2>Mesures de la personne</h2>' + champ(MESURES[0])
    + (h ? `<p class="s">Hauteur du modèle : ${h} cm${M.stature_cm ? ` ; écart ${(100 * (h / M.stature_cm - 1)).toFixed(1)} %` : ''}</p>` : '')
    + caseA('Caler l’échelle de l’export sur la stature', M.caler_export, v => { M.caler_export = v; garde(); }, !M.stature_cm)
    + plus(MESURES.slice(1).map(champ).join('') + liste('Sexe (modèle anatomique)', [['', 'Non renseigné'], ['female', 'Féminin'], ['male', 'Masculin']], M.sexe || '', v => { M.sexe = v; garde(); }), 'Autres mesures') + '</div>';
}
const nomsPreset = {};
function mesPresets(m, choisi) {
  const personnels = m.presets.filter(p => p.perso);
  const sauver = async nom => {
    nom = String(nom || '').trim().slice(0, 60);
    if (!nom) throw Error('Nom de preset vide.');
    const ancien = m.presets.find(p => p.nom === nom);
    if (ancien && !ancien.perso) throw Error('Preset fourni protégé.');
    if (ancien && !await demande('Remplacer le preset « ' + nom + ' » ?', 'Remplacer', 'Annuler')) return;
    await poste('/api/moteur_preset', { methode: m.cle, nom, valeurs: { ...m.valeurs }, confirme: !!ancien });
    await relitMoteurs(); avis('Preset enregistré.');
  };
  return ctl(`<div class="o"><label for="#ID">Mon preset</label><input type="text" id="#ID" value="${E(nomsPreset[m.cle] || '')}" placeholder="nom"></div>`, e => e.oninput = () => nomsPreset[m.cle] = e.value)
    + bouton('Enregistrer sous…', essaie(() => sauver(nomsPreset[m.cle])))
    + (personnels.length ? personnels.map(p => '<div class="lg"><span>' + E(p.nom) + '</span>'
      + bouton('Remplacer', essaie(() => sauver(p.nom)), 'w')
      + bouton('Supprimer', essaie(async () => {
        if (!await demande('Supprimer le preset « ' + p.nom + ' » ?', 'Supprimer', 'Annuler')) return;
        await poste('/api/moteur_preset', { methode: m.cle, nom: p.nom, valeurs: null, confirme: true }); await relitMoteurs(); avis('Preset supprimé.');
      }), 'w') + '</div>').join('') : '');
}
async function etatInstallation(m) {
  const r = await poste('/api/moteur_etat', { methode: m.cle }), P = r.poids || [];
  alerte(`${r.nom} : ${r.etat}`, [`Dossier : ${r.dossier}`, ...(r.depot ? [`Version du dépôt : ${r.depot}`] : []),
    ...(r.python ? [`Python ${r.python}` + (r.torch ? `, torch ${r.torch}, CUDA ${r.cuda ? 'disponible' : 'non disponible'}` : '')] : []),
    ...(r.torch_erreur ? ['torch : ' + r.torch_erreur] : []), ...(r.erreur ? ['Python : ' + r.erreur] : []),
    ...r.manque.map(x => 'Manque : ' + x), ...P.filter(x => x.present).map(x => 'Poids présents : ' + x.fichier),
    ...(r.a_regler ? ['À régler avant de lancer : ' + r.a_regler] : []),
    ...(r.depot !== undefined && !P.length ? ['Poids : non vérifiés pour ce moteur, voir son dépôt.'] : [])]);
}
const dependances = {};                    // par moteur, relues a la demande et apres chaque installation
const litDependances = async m => { dependances[m.cle] = (await poste('/api/moteur_dependances', { methode: m.cle })).dependances; panneau(); };
async function installeMoteur(m, cle) {
  const { commandes } = await poste('/api/moteur_installer', { methode: m.cle, cle });
  const winget = commandes.some(c => c.startsWith('winget ')) ? ' Windows peut demander les droits administrateur ; la licence du paquet est acceptée. Relancer l’atelier ensuite pour qu’il voie le nouvel outil.' : '';
  const efface = commandes.some(c => /--force |--clear/.test(c)) ? ' La réinstallation écrase les modifications locales du dépôt et les paquets de l’environnement.' : '';
  if (!await demande(commandes.join(' ; ') + ' — Cela télécharge et exécute du code tiers.' + efface + winget, 'Lancer', 'Annuler')) return;
  await poste('/api/moteur_installer', { methode: m.cle, cle, confirme: true }); await suisExterne();
}
function listeDependances(m) {
  const D = dependances[m.cle], occupe_ = externe && !externe.fini, b = (t, cle) => bouton(t, essaie(() => installeMoteur(m, cle)), 'w', occupe_);
  const P = (D || []).filter(x => !x.cle.startsWith('outil:')), manque = P.some(x => x.action === 'Installer' || x.action === 'Mettre à jour'), gere = P.some(x => x.action);
  return bouton('Vérifier', essaie(() => litDependances(m))) + (gere ? b(manque ? 'Installer ce qui manque' : 'Réinstaller', 'tout') : '')
    + (D ? D.map(x => `<p class="s" style="overflow-wrap:anywhere"><b>${E(x.nom)}</b> : ${E(x.etat)}</p>` + (x.action ? b(x.action, x.cle) : '')).join('') : '');
}
function installation(m) {
  const I = m.installation, champ = (l, cle, d) => ctl(`<div class="o"><label for="#ID">${l}</label><input type="text" id="#ID" value="${E(I[cle])}" placeholder="${E(d)}" title="${E(d)}"></div>`, e => e.oninput = () => I[cle] = e.value);
  if (!dependances[m.cle] && !['orbite', 'multivues'].includes(m.cle)) { dependances[m.cle] = []; essaie(() => litDependances(m))(); }
  return `<details ${m.manque.length ? 'open' : ''}><summary>Installation de ${E(m.nom)}</summary>` + (['orbite', 'multivues'].includes(m.cle) ? '' : listeDependances(m)) + champ('Dossier', 'dossier', I.defaut[0]) + champ('Python', 'python', I.defaut[1])
    + bouton('Enregistrer les dossiers', essaie(async () => { await poste('/api/moteur_install', { methode: m.cle, dossier: I.dossier, python: I.python }); await relitMoteurs(); })) + '</details>';
}
// --- tous les moteurs : etat, installation, mise a jour, retrait. Retirer deplace le dossier, rien n'est efface sans une seconde confirmation
let lesMoteurs = null, filtreM = 'installes', ouvertM = '', enLigne = {}, tailles = {};
const litMoteurs = async () => { lesMoteurs = await api('/api/moteurs'); dessineMoteurs(); };
const ouvreMoteurs = essaie(async () => { if (!externe) { externe = { fini: true }; essaie(suisExterne)(); } q('dmo').showModal(); dessineMoteurs(); await litMoteurs(); });
const CATS = { splats: 'Splats', visage: 'Visage', cheveux: 'Cheveux', corps: 'Corps', vues: 'Vues' }, GO = o => o >= 1e9 ? (o / 1e9).toFixed(1) + ' Go' : Math.round(o / 1e6) + ' Mo';
async function gereMoteur(m, action) {
  if (action === 'taille') { const t = await poste('/api/moteur_gerer', { methode: m.cle, action }); tailles[m.cle] = (t.complet ? '' : 'plus de ') + GO(t.octets); return dessineMoteurs(); }
  if (action === 'version') { enLigne[m.cle] = await poste('/api/moteur_gerer', { methode: m.cle, action }).catch(e => ({ erreur: e.message })); return dessineMoteurs(); }
  const Q = { retirer: [`Désinstaller ${m.nom} ? Son dossier est mis de côté : tu pourras le restaurer. Les têtes déjà faites ne changent pas.`, 'Désinstaller'], vider: [`Effacer définitivement ${m.nom} du disque${tailles[m.cle] ? ` (${tailles[m.cle]})` : ''} ? Impossible à annuler : il faudra tout retélécharger.`, 'Effacer'], restaurer: null }[action];
  if (Q && !await demande(Q[0], Q[1], 'Annuler')) return;
  const r = await poste('/api/moteur_gerer', { methode: m.cle, action, confirme: true }); delete dependances[m.cle]; delete tailles[m.cle]; if (r.texte) avis(r.texte + '.'); else await suisExterne(); await litMoteurs(); if (per) await relitMoteurs();
}
function dessineMoteurs() {
  const g = q('dmo').querySelector('.corps'), y = g.scrollTop, L = lesMoteurs || [], occ = externe && !externe.fini || !tache.fini, C_ = { pret: 'Installé', incomplet: 'Incomplet', absent: 'Non installé', atelier: 'Intégré' };
  const F = { installes: x => x.etat !== 'absent' || x.retire, maj: x => x.etat === 'incomplet' || !x.a_jour, tous: () => true }, V = L.filter(F[filtreM]);
  const agir = (t, m, a, c = 'w', off) => bouton(t, essaie(() => gereMoteur(m, a)), c, off);
  const detail = m => { const l = enLigne[m.cle]; return `<div class="sous"><p class="s">${E(m.texte)}</p>` + (m.version ? `<p class="s">Version ${m.version}${m.a_jour ? ', celle attendue par l’atelier' : `, l’atelier attend ${m.attendue}`}${m.main ? '. Installé à la main : l’atelier le lit sans modifier ses fichiers.' : '.'}</p>` : '') + (m.linux ? '<p class="s">Prévu pour Linux : sous Windows, échec probable.</p>' : '')
    + (m.retirable || m.retire ? (tailles[m.cle] ? `<p class="s">Place sur le disque : ${tailles[m.cle]}</p>` : agir('Mesurer la place', m, 'taille')) : '') + (m.raison ? `<p class="s">Pas de désinstallation : ${E(m.raison)}.</p>` : '')
    + (m.depot ? agir('Chercher une nouvelle version', m, 'version') + (l ? `<p class="s">${l.erreur ? E(l.erreur) : l.plus_recente ? `Version ${l.derniere} publiée. L’atelier reste sur ${l.attendue}, dont la commande est connue.` : 'Aucune version plus récente.'}</p>` : '') + '<h2>Dépendances</h2>' + listeDependances(m) : '') + '</div>'; };
  const une = m => { const o = ouvertM === m.cle; return bouton(`<span><b>${E(m.nom)}</b><small>${CATS[m.categorie] || E(m.categorie)}${m.manque.length && m.etat === 'incomplet' ? ' · ' + E(m.manque[0].split(' (')[0]) : ''}${m.retire ? ' · mis de côté' : ''}</small></span><span class="et ${m.etat === 'pret' || m.etat === 'atelier' ? '' : m.etat === 'incomplet' ? 'mo' : 'n'}">${C_[m.etat]}</span>`, () => { ouvertM = o ? '' : m.cle; dessineMoteurs(); }, 'li' + (o ? ' on' : ''))
    + (m.depot && m.etat !== 'pret' || m.retirable || m.retire || !m.a_jour ? '<div class="ligne act">' + (m.retire && m.etat === 'absent' ? agir('Restaurer', m, 'restaurer', 'w', occ) : m.depot && m.etat !== 'pret' ? bouton(m.etat === 'absent' ? 'Installer' : 'Compléter', essaie(() => installeMoteur(m, 'tout')), 'w', occ) : '') + (!m.a_jour && m.gere ? bouton('Mettre à jour', essaie(() => installeMoteur(m, 'depot')), 'w', occ) : '') + (m.retirable ? agir('Désinstaller', m, 'retirer', 'w', occ) : '') + (m.retire ? agir('Effacer du disque', m, 'vider', 'w', occ) : '') + '</div>' : '') + (o ? detail(m) : ''); };
  g.innerHTML = '<div class="seg niv">' + [['installes', 'Installés'], ['maj', 'À compléter'], ['tous', 'Tous']].map(([k, t]) => bouton(`${t} (${L.filter(F[k]).length})`, () => { filtreM = k; dessineMoteurs(); }, filtreM === k ? 'on' : '')).join('') + '</div>' + (externe && !externe.fini ? `<p class="s etat-ext">${etatExterne()}</p>` + bouton('Arrêter', essaie(() => poste('/api/moteur_arreter'))) : '')
    + (!lesMoteurs ? '<p class="s">Lecture des moteurs…</p>' : V.map(une).join('') || '<p class="s">Rien ici.</p>') + '<h2>Agrandissement (ComfyUI)</h2>' + agrandisseurs.map(a => `<div class="lg"><span><b>${E(a.nom)}</b><small>${E(a.manque.length ? 'Manque : ' + a.manque.join(', ') : a.texte)}</small></span><span class="et ${a.manque.length ? 'n' : ''}">${a.manque.length ? 'Non installé' : 'Installé'}</span></div>`).join('') + '<p class="s">Ces modèles viennent de ton ComfyUI : l’atelier les utilise sans les modifier ni les désinstaller.</p>';
  g.scrollTop = y; branche();
}
let externe = null;                        // moteur externe en cours : etat relu toutes les 5 s
const etatExterne = () => `${E(externe.nom)} : ${E(externe.moteur)} en cours depuis ${Math.round(externe.secondes / 60)} min.<br>${externe.lignes.slice(-3).map(E).join('<br>')}`;
function boutonExterne(m) {
  if (externe && !externe.fini) return `<p class="s etat-ext">${etatExterne()}</p>` + bouton('Arrêter le moteur', essaie(async () => { if (await demande('Arrêter le moteur externe ? Le travail en cours est perdu.', 'Arrêter', 'Continuer')) await poste('/api/moteur_arreter'); }));
  return (m.echec ? `<p class="s"><b>Dernier lancement en échec</b> : ${E(m.echec)}${m.fait ? '. Le résultat affiché est le précédent.' : ''}</p>` : '') + (m.manque.length ? `<p class="s">Non installé :<br>${m.manque.map(E).join('<br>')}</p>` : '') + bouton(`Lancer ${E(m.nom)}<small>${per?.seul ? 'refait le nuage de la photo principale' : m.posable && m.valeurs.poser ? 'posé sur la tête à la fin' : 'sortie à part, non calée sur la tête'}</small>`, () => faitExterne(m), 'w', m.manque.length || !tache.fini) + (per?.seul ? '' : bouton('Vérifier avant de lancer', essaie(async () => {
    const c = await poste('/api/verifie/' + url(qui), { methode: m.cle, valeurs: m.valeurs });
    alerte(c.erreurs.length ? 'Ne peut pas être lancé' : 'Peut être lancé', [...c.erreurs.map(x => 'Erreur : ' + x), ...c.avertissements.map(x => 'Avertissement : ' + x), ...(c.erreurs.length || c.avertissements.length ? [] : ['Rien à signaler. La vérification ne garantit pas le résultat.'])]);
  }))) + (m.dossier ? `<p class="s" style="overflow-wrap:anywhere">Sorties : ${E(m.dossier)}</p>` : '') + '<p class="s">Les autres calculs sont refusés tant qu’il tourne.</p>';
}
let selectionBatch = [];
const faitExterne = m => essaie(async () => {
  const n = qui;
  const lance_ = await poste('/api/moteur/' + url(n), { methode: m.cle, valeurs: m.valeurs }); previent(lance_.avertissements, 'Lancé avec des avertissements'); externe = { fini: false, nom: n, moteur: m.cle, secondes: 0, lignes: [] }; await suisExterne();
})();
async function suisExterne() {            // aussi au premier affichage : un moteur lance avant de recharger la page est retrouve
  const tournait = externe && !externe.fini; externe = await api('/api/moteur');
  const etats = document.querySelectorAll('.etat-ext');
  if (tournait && !externe.fini && etats.length) etats.forEach(x => { x.innerHTML = etatExterne(); });
  else if (aff.aspect === 'avatar' || CATEGORIE[etape] || etape === 10 && externe.moteur === 'analyse' || etape === 7) panneau();
  if (q('dmo').open) dessineMoteurs();
  if (!externe.fini) return setTimeout(essaie(suisExterne), 5000);
  if (!tournait) return;
  if (externe.code && !externe.arret) alerte(`${externe.moteur} : échec`, [externe.lignes.slice(-8).join('\n') || 'Aucun message du programme.', ...(externe.journal ? ['Journal complet : ' + externe.journal] : [])], externe.conseil);
  else avis(`${externe.moteur} ${externe.code ? 'arrêté' : 'terminé'}.`);
  if (externe.moteur === 'analyse') { await litAnalyses(); if (etape === 10) q('grille').querySelector('.large')?.previousElementSibling?.scrollIntoView({ block: 'start' }); return; }
  if (externe.nom === '_installation') await litMoteurs();
  if (externe.nom === '_installation' && per) { delete dependances[externe.moteur.replace('installation-', '')]; return relitMoteurs(); }
  if (externe.nom === qui) {
    if (externe.moteur === 'splats_selection') {
      const n = qui, p = await api('/api/personne/' + url(n)); if (qui !== n) return;
      per = p; const m = [...p.methodes_splats, ...p.moteurs_externes].find(x => selectionBatch.includes(x.cle) && (x.fait || x.couche));
      if (m && await ouvre(n)) { splat = m.cle; vuePosee = ''; aff.aspect = 'avatar'; }
      panneau(); scene(); return;
    }
    const p = await api('/api/personne/' + url(qui)); per.moteurs_externes = p.moteurs_externes; per.banc = p.banc; panneau(); const m = p.moteurs_externes.find(x => x.cle === externe.moteur); if (m?.couche && !externe.code && await ouvre(externe.nom)) { splat = m.cle; vuePosee = ''; aff.aspect = 'avatar'; scene(); } panneau(); }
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
// Anny : adultes seulement (l'age d'Anny descend jusqu'au nourrisson) ; memes bornes que anny_corps.CURSEURS
const ANNY = [['anny_genre', 'Genre (masculin → féminin)', .5, -.5, 1.5], ['anny_age', 'Âge', 25, 18, 110, 1, ' ans'], ['anny_muscle', 'Musculature', .5, -.5, 1.5], ['anny_poids', 'Poids', .5, -.5, 1.5], ['anny_taille', 'Taille', .5, -.5, 1.5], ['anny_proportions', 'Proportions', .5, -.5, 1.5], ['anny_poitrine', 'Poitrine', .5, -.5, 1.5], ['anny_fermete', 'Fermeté', .5, -.5, 1.5], ['anny_afrique', 'Origine africaine', .5], ['anny_asie', 'Origine asiatique', .5], ['anny_europe', 'Origine européenne', .5]];
const VISAGE = [['anny_nez_largeur', 'Nez : largeur'], ['anny_nez_longueur', 'Nez : longueur'], ['anny_nez_saillie', 'Nez : saillie'], ['anny_nez_bosse', 'Nez : bosse'], ['anny_bouche_largeur', 'Bouche : largeur'], ['anny_levre_sup', 'Lèvre du haut'], ['anny_levre_inf', 'Lèvre du bas'], ['anny_front', 'Front : avancée'], ['anny_menton_saillie', 'Menton : saillie'], ['anny_menton_largeur', 'Menton : largeur'], ['anny_menton_hauteur', 'Menton : hauteur'], ['anny_machoire', 'Mâchoire']];
const curseursAnny = () => (per?.anny_pret ? '' : '<p class="s">Anny n’est pas installé (environ 1,5 Go).</p>' + bouton('Installer Anny', essaie(async () => { await poste('/api/anny_installer', {}); await suisExterne(); })))
  + '<h2>Corps Anny</h2>' + ANNY.map(([k, l, d, mi = 0, ma = 1, pas = .01, u = '']) => curs(l, opt[k] ?? d, d, v => { opt[k] = v; pied(); }, mi, ma, pas, u)).join('') + '<p class="s">Les trois origines sont mélangées en proportion. Âge à partir de 18 ans. Pour les autres, 0,5 = moyenne, 0 à 1 = plage du modèle, au-delà il extrapole. Ces curseurs reflètent les choix des artistes de MakeHuman, pas une mesure de la personne ; la stature, la masse et le tour de taille obtenus s’affichent dans le journal.</p>';
// --- conversion vers une autre topologie : ses reglages ne comptent pas comme des changements a recalculer
let conv = {}, convDe = null, convRig = 'anny';
const RIGS = [['anny', 'Anny (104 os)'], ['mixamo', 'Mixamo (52 os)'], ['game_engine', 'Moteur de jeu (53 os)']];
const curseurConv = (k, l, d, mi = 0, ma = 1, pas = .01, u = '') => curs(l, conv[k] ?? d, d, v => { conv[k] = v; }, mi, ma, pas, u);
// --- nuage de splats -> mesh deplie et texture
const sm = { source: '', triangles: 60000, finesse_mm: 2, texture: 4096, morceau: true, uv: 'continue' }; let smFait = null, enMesh = false;
const versMesh = essaie(async () => { if (enMesh) return; enMesh = true; const n = qui; panneau(); avis('Splats vers mesh…'); try { const r = await poste('/api/splats_mesh/' + url(n), { source: sm.source, valeurs: sm }); if (qui !== n) return; smFait = { ...r, qui: n }; avis('Mesh prêt.'); } finally { enMesh = false; panneau(); } });
function splatsEnMesh() {
  const L = per.methodes_splats.filter(m => m.fait && !['hybride', 'sapiens1'].includes(m.cle)).concat((per.moteurs_externes || []).filter(m => m.cle === 'facelift' && m.couche)); if (!L.length) return '<h2>Splats vers mesh</h2><p class="s">Pas encore de splats : crée-les dans Générer.</p>'; if (!L.some(m => m.cle === sm.source)) sm.source = (L.find(m => m.cle === splat) || L[0]).cle; const F = smFait?.qui === qui ? smFait : null;
  return '<h2>Splats vers mesh</h2><p class="s">Une surface continue, dépliée, avec sa texture. Les cheveux deviennent une masse ; la lumière des photos reste dans la texture.</p>' + liste('Splats', L.map(m => [m.cle, E(m.nom)]), sm.source, v => sm.source = v)
    + liste('Densité', [['20000', '20 000 triangles'], ['60000', '60 000'], ['150000', '150 000'], ['400000', '400 000']], String(sm.triangles), v => sm.triangles = +v) + curs('Finesse (mm)', sm.finesse_mm, 2, v => sm.finesse_mm = v, 1, 6, .5) + liste('Texture', [['2048', '2K'], ['4096', '4K'], ['8192', '8K']], String(sm.texture), v => sm.texture = +v) + liste('Dépliage', [['continue', 'Continu, une couture derrière'], ['morceaux', 'En îlots, plus fidèle dans les creux']], sm.uv, v => sm.uv = v) + caseA('Garder seulement la partie principale', sm.morceau, v => sm.morceau = v)
    + bouton(enMesh ? 'En cours…' : 'Créer le mesh<small>moins d’une minute</small>', versMesh, 'p', enMesh || !tache.fini) + (F ? `<p class="s">${F.triangles.toLocaleString('fr-FR')} triangles, texture ${F.texture} px, ${(F.octets / 1e6).toFixed(1).replace('.', ',')} Mo.</p><a class="dl" href="${E(F.url)}" download>${E(F.nom)}</a>` : '');
}
const TOPO = [['photos', 'Project the photos'], ['agrandir', 'Upscale small faces (adds invented detail)'], ['miroir', 'Mirror the side no photo shows'], ['front', 'Remove hair strands from the skin'], ['racines', 'Hair root shadow on the scalp'], ['pores', 'Skin cells and pores (generated)'], ['levres', 'Lip lines (generated)'], ['taches', 'Freckles and moles in the skin colour (always saved as a layer)'], ['visage', 'Face close-up maps, own tighter UV'], ['sss', 'Under-skin maps: shallow, mid, deep (estimated)'], ['naturel', 'Natural blending: photo edges, hairline, shine']];
const TOPO_FIX = [['traits', 'Remove projected lashes and stray strands'], ['ombres', 'Lighten hair shadows on the skin'], ['teintes', 'Match skin, lip and brow tones to the photos'], ['paupieres', 'Clean eyelids and lips: engine shape kept, open iris, no eyeball colour'], ['larmes', 'Thin tear line and small eye corner'], ['cils', 'Full-length lashes (8.5 to 11 mm)'], ['cou', 'Clean round neck edge'], ['regard', 'Both eyes look straight ahead (from splats)'], ['cote', 'Remove large dark marks seen on one side only (nose shadow, strand)'], ['implantation', 'Plant hair strands on the converted scalp'], ['proportions', 'Keep head proportions: hair no longer shrinks the skull or pulls the eyes']];
const topo = { vers: 'mhr', source: 'mesh', valeurs: { photos: true, agrandir: true, miroir: true, front: true, racines: true, pores: true, levres: true, taches: true, visage: true, sss: true, naturel: true, ...Object.fromEntries(TOPO_FIX.map(([k]) => [k, true])), grain: .6, relief: .5 } }; let topoEnCours = false;
const versTopo = essaie(async () => {
  if (topoEnCours) return; topoEnCours = true; const n = qui, t = topo.vers; panneau(); avis('Converting topology…');
  try { const r = await poste('/api/topologie/' + url(n), topo); if (qui !== n) return; per.topologie[t] = r; await ouvre(n); voir('maillage', false); voir(r.nom + ' topology', true); avis(r.nom + ' ready.'); } finally { topoEnCours = false; panneau(); }
});
function versTopologie() {
  const L = [['mesh', 'Head mesh (no hair)'], ...per.methodes_splats.filter(m => m.fait && !['hybride', 'sapiens1'].includes(m.cle)).concat((per.moteurs_externes || []).filter(m => m.cle === 'facelift' && m.couche)).map(m => [m.cle, E(m.nom) + ', hair removed'])], T = per.topologie || {}, d = T[topo.vers], v = topo.valeurs, i = d?.infos; if (!L.some(x => x[0] === topo.source)) topo.source = 'mesh';
  return '<h2>Clean topology</h2><p class="s">Moves the head and its textures to a standard mesh, ready to animate.</p>' + liste('Topology', Object.entries(T).map(([k, x]) => [k, E(x.nom) + (x.manque.length ? ' (not installed)' : '')]), topo.vers, x => { topo.vers = x; panneau(); }) + liste('From', L, topo.source, x => { topo.source = x; panneau(); })
    + (topo.source === 'mesh' ? '' : '<p class="s">The skull under the hair is a guess: no photo shows it.</p>')
    + TOPO.map(([k, l]) => caseA(l, v[k], x => { v[k] = x; })).join('') + curs('Photo grain', v.grain, .6, x => v.grain = x, 0, 1, .05) + curs('Fine relief (displacement, normal, roughness)', v.relief, .5, x => v.relief = x, 0, 1, .05)
    + `<h3>Fixes for ${E(d?.nom || '')}</h3>` + TOPO_FIX.map(([k, l]) => caseA(l, v[k], x => { v[k] = x; })).join('') + bouton(TOPO_FIX.every(([k]) => v[k]) ? 'Untick all fixes' : 'Tick all fixes', () => { const x = !TOPO_FIX.every(([k]) => v[k]); TOPO_FIX.forEach(([k]) => v[k] = x); panneau(); }, 'w')
    + (d?.manque.length ? `<p class="s">Missing: ${d.manque.map(E).join(', ')}</p>` : '') + bouton(topoEnCours ? 'Working…' : `Convert to ${E(d?.nom || '')}<small>2 to 4 min</small>`, versTopo, 'p', topoEnCours || !tache.fini || !!d?.manque.length)
    + (i ? `<p class="s">${i.sommets.toLocaleString('en-US')} vertices, ${i.texture} px textures, ${i.photos} photo(s), median gap to the head ${i.ecart_mm} mm.</p>` + bouton('Preview the skin (WebGPU)', () => window.open('/pbr_webgpu.html?tete=' + url(qui) + '&mesh=' + topo.vers, '_blank')) : '') + (d?.fichiers || []).filter(f => !/npz|infos/.test(f.nom)).map(f => `<a class="dl" href="${E(f.url)}" download>${E(f.nom)} (${f.mo} MB)</a>`).join('<br>');
}
function conversion() {
  if (!per) return '<h1>Conversion</h1><p class="s">Créer d’abord la personne.</p>'; if (per.seul) return '<h1>Conversion</h1>' + splatsEnMesh();
  if (convDe !== qui) { convDe = qui; const { expression, rig, ...garde } = per.conversion || {}; convRig = rig || 'anny'; conv = { ...Object.fromEntries(ANNY.map(([k]) => [k, opt[k]]).filter(([, v]) => v !== undefined)), ...garde }; }
  return '<h1>Conversion</h1><p class="s">La tête issue des photos, posée sur un corps avec squelette.</p>' + liste('Vers', [['anny', 'Anny']], 'anny', () => {}) + liste('Squelette', RIGS, convRig, v => { convRig = v; })
    + `<p class="s">${per.mhc?.gabarits.length ? 'MetaHuman : le corps et la tête sortent aussi dans la topologie du gabarit (' + per.mhc.gabarits.map(E).join(', ') + ').' : 'Pour sortir aussi en topologie MetaHuman, déposer le FBX du maillage MetaHuman exporté d’Unreal dans ' + E(per.mhc?.dossier || '') + ' puis rouvrir la personne.'}</p>`
    + (per.anny_pret ? '' : '<p class="s">Anny n’est pas installé (environ 1,5 Go).</p>' + bouton('Installer Anny', essaie(async () => { await poste('/api/anny_installer', {}); await suisExterne(); })))
    + (per.conversion_prete ? bouton('Aperçu avec poses d’essai', () => window.open(`/apercu_rig.html?f=${encodeURIComponent(`/tetes/${url(qui)}/conversion/personne_anny.glb`)}&t=${Date.now()}`, '_blank')) : '')
    + '<h2>Corps</h2>' + ANNY.map(([k, ...r]) => curseurConv(k, ...r)).join('')
    + '<h2>Retouches du visage</h2><p class="s">0 : le visage des photos, sans retouche.</p>' + VISAGE.map(([k, l]) => curseurConv(k, l, 0, -1, 1, .05)).join('') + versTopologie() + splatsEnMesh() + '<div id="fi"></div>';
}
const convertit = essaie(async () => {
  avis('Conversion en cours…'); const r = await poste('/api/conversion/' + url(qui), { valeurs: conv, rig: convRig, expression: { ...St().poids() } });
  if (!r.ok) throw Error(r.sortie); per.conversion = { ...conv, rig: convRig }; per.conversion_prete = true; panneau(); liens(r.fichiers);
  avis(/MetaHuman non produit[^\n]*/.exec(r.sortie)?.[0] || 'Conversion prête.');
});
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
  while (moi === essaiOuvre && Date.now() - t0 < 90000) { await attends(200); if (moi === essaiOuvre && St()?.echec?.()) return false; try { if (St()?.pret() && St().donnees()?.nom === n && St().donnees().seul) { libre = true; return moi === essaiOuvre; } if (St()?.pret() && St().donnees()?.nom === n && St().maillagePret()) { libre = true; for (const m of [...H, ...R_]) m.cal = null; brancheTete(); meches(moi); const pv = St().peauVoulue(), mp_ = St().donnees().maps; if (pv === 'calques' ? mp_.calques : pv && pv !== St().quellePeau() && (pv === 'photo' || pv === 'unie' || (mp_.choix || []).some(c => c.cle === pv && c.url))) try { await posePeau(pv); } catch (e) { avis(e.message); } else if (pv && pv !== St().quellePeau()) await St().peau('albedo'); return moi === essaiOuvre; } } catch { /* page en cours de chargement */ } }
  return false;
}
function zoomVisage(v) {                      // environ 40 cm de haut autour du visage
  if (!v) return 4; const cote = v.K[0][0] * .4 / Math.hypot(...v.position); return Math.min(10, Math.max(1, Math.round(2 * Math.min(...v.taille) / cote) / 2));
}
let vuePosee = '', cachees = null;
const faits = () => [...(per?.methodes_splats || []).filter(m => m.fait), ...(per?.moteurs_externes || []).filter(m => m.couche)].filter(m => couche(m.couche)); let splat = 'avatar';
function montreSplat() { const L = faits(); if (!L.some(m => m.cle === splat)) splat = L[0]?.cle || 'avatar'; const m = L.find(m => m.cle === splat); for (const x of L) voir(x.couche, x === m); voir('complement FLAME', m?.cle === 'sapiens1'); }
const nuages = () => (St()?.donnees?.()?.couches || []).filter(c => c.type === 'splat').map(c => c.nom);
function avatar(v) {                      // les splats remplacent la tete : les autres couches sont cachees, puis remises comme elles etaient
  if (v && cachees) return montreSplat();
  if (v && faits().length) { cachees = [...D('couches').querySelectorAll('input')].filter(e => e.checked); for (const e of cachees) { e.checked = false; e.onchange({ target: e }); } montreSplat(); }
  else if (!v && cachees) { for (const n of nuages()) voir(n, false); for (const e of cachees) if (e.isConnected) { e.checked = true; e.onchange({ target: e }); } cachees = null; }
}
let enNote = false;
const mesureNotes = essaie(async () => {   // InsightFace (ArcFace) : chaque methode a l'angle de chaque photo
  if (enNote) return; enNote = true; const n = qui; panneau(); avis('Mesure de la ressemblance…');
  try { const r = await poste('/api/ressemblance/' + url(n)); if (!r.ok) throw Error(r.texte); if (qui === n) per.ressemblance = r.notes; avis('Ressemblance mesurée.'); }
  finally { enNote = false; panneau(); }
});
let enAvatar = false, methode = 'avatar';
const faitAvatar = essaie(async () => {
  if (enAvatar) return; enAvatar = true; const n = qui; const M = per.methodes_splats.find(m => m.cle === methode); panneau(); avis(`Splats ${M.nom} en cours…`);
  try { const r = await poste('/api/splats/' + url(n), { methode: M.cle, valeurs: M.valeurs }); if (!r.ok) throw Object.assign(Error(r.texte || 'Le calcul a échoué.'), { conseil: r.conseil, serveur: true }); if (qui !== n) return; const p = await api('/api/personne/' + url(n)); if (qui !== n) return; per.methodes_splats = p.methodes_splats; per.avatar = p.avatar; splat = M.cle; if (await ouvre(n)) { vuePosee = ''; aff.aspect = 'avatar'; } avis(`Splats ${M.nom} prêts.`); }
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
  if (!aff.div) St().division(null); avatar(aff.aspect === 'avatar' && !aff.div); if (aff.div) St().division(divStudio());
  vueFusion(); St().calques.plat(aff.aspect === 'plat');
  const r = ['avatar', 'plat', 'cmp'].includes(aff.aspect) ? 'pbr' : aff.div && aff.div.cotes.some(c => c.k === 'mesh:pbr') ? 'pbr' : aff.aspect === 'aretes' ? 'argile' : aff.aspect; if (D('rendu').value !== r) met('rendu', r); if (D('aretes').checked !== (aff.aspect === 'aretes')) met('aretes', aff.aspect === 'aretes');
  compare();
  St().redimensionner(); St().accord(accordAuto && !!photo); cadrePhoto(); St().zones?.regle({ actif: etape === 1 && ['pbr', 'argile', 'unlit'].includes(aff.aspect) && !peinture, zone: etape === 1 ? zone : null }); if (expAuto) expression(photo ? v.photo : '');
}
function expression(n) {                 // la 3D prend l'expression de la photo montree : un visage au repos ressemble moins
  const x = St()?.expr?.(); if (!x) return; if (!x.morphs.some(m => m.groupe === 'photo' && m.nom === n)) n = ''; if (n !== '' && D('exprPhoto').value === n && St().poids()[n]) return; if (n === '' && !Object.values(St().poids()).some(w => w)) return;
  met('exprPhoto', n); if (etape === 1) panneau();
}
function cadrePhoto() {
  const f = q('ph'); if (f.hidden) return;
  if (carte) { f.innerHTML = `<img src="${E(carte.url)}" alt=""><figcaption>${E(carte.nom)} · touche pour fermer</figcaption>`; return; }
  const c = St()?.cadrage?.(); if (!c) { f.innerHTML = ''; return; }
  if (f.dataset.url !== c.url || !f.querySelector('.cad')) { f.dataset.url = c.url; f.innerHTML = `<div class="cad"><img alt="" src="${E(c.url)}"></div><figcaption>${E(c.photo)} · touche pour réduire</figcaption>`; }
  Object.assign(f.querySelector('.cad').style, { width: c.l, height: c.h }); Object.assign(f.querySelector('img').style, c.css);
}
new ResizeObserver(() => { if (libre && !q('td').hidden) requestAnimationFrame(vue3d); }).observe(q('td'));
const occupe = () => !tache.fini && tache.nom === nom;
const DIV = () => !per?.seul || faits().length > 1 ? [['d:v', 'Diviser : gauche et droite'], ['d:h', 'Diviser : haut et bas']] : [];
const VUES = () => { if (aff.aspect === 'avatar') return [['a:avatar', 'Splats'], ...DIV(), ...(per?.seul ? [] : [['m:sur', 'Superposer à la photo'], ['m:rideau', 'Rideau sur la photo']])]; const cmp_ = etape === 1 && St()?.expr?.()?.morphs.some(m => m.nom.startsWith('mix ')); return [['a:pbr', 'Rendu'], ['a:argile', 'Forme seule'], ['a:unlit', 'Texture seule'], ...(cmp_ ? [['a:cmp', 'Comparer deux formes']] : []), ...(etape === 2 ? [['a:plat', 'Texture dépliée']] : []), ...(niv === 'expert' ? [['a:aretes', 'Arêtes']] : []), ...DIV(), ['m:sur', 'Superposer à la photo'], ['m:rideau', 'Rideau sur la photo']]; };
const fermeAff = () => { q('pop').style.display = 'none'; };      // ses couches dependent du mode et de l'etape
// vue divisee : le meme viewer en double. Chaque moitie a son style (mesh ou moteur de splats) et ses elements ; meme angle des deux cotes
const STYLES = [['pbr', 'Rendu'], ['argile', 'Forme seule'], ['unlit', 'Texture seule'], ['aretes', 'Arêtes']]; let coteOuvert = -1;
const cote = k => ({ k, montre: {} }), estMesh = k => k.startsWith('mesh:');
const elements = () => [...(D('couches')?.querySelectorAll('label') || [])].map(l => [l.textContent.trim(), l.querySelector('input').checked]).filter(([n]) => !nuages().includes(n));
const coteStudio = c => { const m = estMesh(c.k) && c.k.slice(5); return { nuages: m ? null : coucheDe(c.k), rendu: m === 'aretes' ? 'argile' : m || 'pbr', aretes: m === 'aretes', montre: c.montre }; };
function barreDiv() {
  const b = q('dv'), d = aff.div; b.hidden = !d; if (!d) { coteOuvert = -1; return; }
  const G = [...(per.seul ? [] : [['Mesh', STYLES.map(([k, t]) => ['mesh:' + k, t])]]), ...(faits().length ? [['Splats', faits().map(m => [m.cle, m.nom])]] : [])], K = G.flatMap(([, L]) => L.map(([k]) => k)); b.className = d.sens + (d.meme ? ' meme' : ''); b.style.setProperty('--p', (d.meme ? d.part : .5) * 100 + '%');
  b.querySelectorAll('.cote').forEach((e, i) => {
    const c = d.cotes[i]; if (!K.includes(c.k)) c.k = K[i] || K[0];
    e.innerHTML = (coteOuvert === i && estMesh(c.k) ? '<div class="el">' + elements().map(([n, v]) => `<label><input type="checkbox" data-n="${E(n)}" ${c.montre[n] ?? v ? 'checked' : ''}> ${E(n[0].toUpperCase() + n.slice(1))}</label>`).join('') + '</div>' : '')
      + `<select aria-label="${i ? 'Seconde' : 'Première'} vue">${G.map(([t, L]) => `<optgroup label="${t}">${L.map(([k, n]) => `<option value="${k}" ${k === c.k ? 'selected' : ''}>${E(n)}</option>`).join('')}</optgroup>`).join('')}</select>` + (estMesh(c.k) ? `<button aria-expanded="${coteOuvert === i}">Éléments</button>` : '');
    e.querySelector('select').onchange = x => { c.k = x.target.value; barreDiv(); vue3d(); }; const o = e.querySelector('button'); if (o) o.onclick = () => { coteOuvert = coteOuvert === i ? -1 : i; barreDiv(); };
    e.querySelectorAll('[data-n]').forEach(x => x.onchange = () => { c.montre[x.dataset.n] = x.checked; vue3d(); });
  });
  const m = q('dm'); m.textContent = d.meme ? 'Séparer' : 'Même vue'; m.onclick = () => { d.meme = !d.meme; d.part = .5; barreDiv(); vue3d(); };
}
{ const i = q('dv').firstElementChild; i.onpointerdown = e => { if (!aff.div?.meme) return; e.preventDefault(); i.setPointerCapture(e.pointerId); };      // la ligne se glisse : chaque cote reste a sa place
  i.onpointermove = e => { if (!i.hasPointerCapture(e.pointerId)) return; const r = q('dv').getBoundingClientRect(), d = aff.div; d.part = Math.min(.97, Math.max(.03, d.sens === 'v' ? (e.clientX - r.left) / r.width : (e.clientY - r.top) / r.height)); q('dv').style.setProperty('--p', d.part * 100 + '%'); St().division(divStudio()); }; }
const divStudio = () => ({ sens: aff.div.sens, meme: !!aff.div.meme, part: aff.div.part, cotes: aff.div.cotes.map(coteStudio) });
const coucheDe = k => { if (k === 'tete') return null; const m = faits().find(x => x.cle === k), n = m && nuages().find(x => x.startsWith(m.couche)); return [n, ...(k === 'sapiens1' ? nuages().filter(x => x.startsWith('complement FLAME')) : [])].filter(Boolean); };
function objet(v) { fermeAff(); q('avis').hidden = true; if (peinture) finPeinture(); if (v === 'splats') { aff.aspect = 'avatar'; } else if (aff.aspect === 'avatar') aff.aspect = 'pbr'; q('g').scrollTop = 0; panneau(); scene(); }
function scene() {
  const photos = [0,10].includes(etape) || !per || occupe(), sp = aff.aspect === 'avatar', d = St()?.donnees?.();
  q('grille').hidden = !photos; q('b').hidden = q('td').hidden = photos; q('ph').hidden = photos || aff.mode !== 'duo'; q('mel').hidden = photos || !['sur', 'rideau'].includes(aff.mode); q('z').classList.toggle('peint', !!peinture); entete();
  if (photos) { q('dv').hidden = true; q('pop').style.display = 'none'; q('pip').hidden = q('ou').hidden = true; q('f').hidden = false; grille(); film(); return; }
  if (aff.mode !== 'seul' || peinture || ['plat', 'cmp'].includes(aff.aspect) || !libre || !DIV().length) aff.div = null;
  const V = VUES(), v = aff.div ? 'd:' + aff.div.sens : ['sur', 'rideau'].includes(aff.mode) ? 'm:' + aff.mode : 'a:' + aff.aspect, e = q('vues'); e.hidden = !!per.seul && V.length < 2; e.innerHTML = V.map(([k, t]) => `<option value="${k}" ${k === v ? 'selected' : ''}>${t}</option>`).join('');
  const p = d?.vues.find(x => x.principale) || d?.vues[0], pp = per.photos.find(x => x.vue === p?.vue); q('pip').hidden = aff.mode !== 'seul' || !pp || !libre || !!aff.div; barreDiv(); if (pp) { const u = vignette(pp.chemin), i = q('pip').firstElementChild; if (i.getAttribute('src') !== u) i.src = u; }
  q('f').hidden = aff.mode === 'seul'; q('ou').hidden = !peinture; if (peinture) outils();
  q('leg').hidden = !!aff.div || ['sur', 'rideau'].includes(aff.mode); q('leg').textContent = !libre ? 'Chargement de la 3D…' : sp ? (faits().length ? 'Splats ' + (faits().find(m => m.cle === splat)?.nom || '') : 'Pas encore de splats : crée-les dans le panneau') : aff.aspect === 'plat' ? 'Texture dépliée : molette pour zoomer' : aff.aspect === 'cmp' ? 'Comparaison de deux formes' : aff.mode === 'seul' ? (peinture ? 'Peins sur la tête, glisse à côté pour tourner' : etape === 1 ? 'Touche une zone, glisse pour tourner' : 'Glisse pour tourner, molette pour zoomer') : '3D, même angle'; film(); vue3d();
}
q('vues').onchange = e => { const [t, k] = e.target.value.split(':'), c = k === 'cmp' || aff.aspect === 'cmp'; if (t === 'd') { const F_ = faits().map(m => m.cle), s_ = F_.includes(splat) ? splat : F_[0]; aff.div = { cotes: per.seul ? [cote(s_), cote(F_.find(m => m !== s_))] : [cote('mesh:' + (STYLES.some(([x]) => x === aff.aspect) ? aff.aspect : 'pbr')), cote(s_ || 'mesh:argile')], meme: false, part: .5, ...aff.div, sens: k }; aff.mode = 'seul'; carte = null; if (['plat', 'cmp'].includes(aff.aspect)) aff.aspect = 'pbr'; if (c) panneau(); return scene(); } aff.div = null; if (t === 'm') { aff.mode = k; carte = null; if (aff.aspect === 'plat' || aff.aspect === 'cmp') aff.aspect = 'pbr'; } else { if (['sur', 'rideau'].includes(aff.mode)) aff.mode = 'seul'; aff.aspect = k; } if (c) { panneau(); if (k === 'cmp') q('g').scrollTop = 0; } scene(); };
q('pip').onclick = () => { aff.mode = 'duo'; carte = null; if (libre) if (per.seul && !faits().some(m => m.cle === splat)) { splat = faits()[0]?.cle || splat; methode = splat; }
  aff.vue = Math.max(0, St().donnees().vues.findIndex(v => v.principale)); scene(); };
q('ph').addEventListener('click', () => { if (carte) { carte = null; panneau(); } aff.mode = 'seul'; scene(); });
q('mel').firstElementChild.oninput = e => { if (aff.mode === 'sur') met('opaTete', e.target.value); else D('c').style.clipPath = `inset(0 0 0 ${e.target.value * 100}%)`; };
let champ = 30;
// lumiere de l'apercu : le studio garde l'etat ; ici on ne fait que le montrer et le changer
const lumiere = r => St().eclairage(r);
const GROUPES = [['Tête', /^(maillage|cornee|coins|bord|film|cils|sourcils|interieur|sapiens_maillage)/], ['Cheveux et poils', /^(cheveux|poils)/], ['Corps et habits', /^(corps|habit|chaussures)/]];
function panneauCouches() {               // jamais les deux familles melangees : celle qui est affichee se regle, l'autre s'ouvre
  const sp = aff.aspect === 'avatar', S = new Set(nuages()), F = faits(), L = [...(D('couches')?.querySelectorAll('label') || [])].map(l => [l.textContent.trim(), l.querySelector('input')]), rouvre = () => { q('aff').onclick(); q('aff').onclick(); };
  const un = ([n, e], t = n) => caseA(E(t[0].toUpperCase() + t.slice(1)), e.checked, v => { e.checked = v; e.onchange({ target: e }); panneau(); }), G = L.filter(([n]) => !S.has(n)), reste = G.filter(([n]) => !GROUPES.some(([, r]) => r.test(n)));
  const moteurs_ = F.map(m => bouton(E(m.nom), () => { splat = methode = m.cle; if (!sp) objet('splats'); else { panneau(); scene(); } rouvre(); }, 'w' + (sp && splat === m.cle ? ' on' : ''))).join('');
  if (!sp) return '<h2>Couches du maillage</h2>' + [...GROUPES.map(([t, r]) => [t, G.filter(([n]) => r.test(n))]), ['Autres moteurs', reste]].filter(([, x]) => x.length).map(([t, x]) => `<h3>${t}</h3>` + x.map(l => un(l)).join('')).join('') + (F.length ? '<h2>Voir les splats</h2>' + moteurs_ : '');
  const bruts = L.filter(([n]) => S.has(n) && !F.some(m => n.startsWith(m.couche)));
  return '<h2>Splats, par moteur</h2>' + (moteurs_ || '<p class="s">Pas encore de splats.</p>') + (bruts.length ? plus(bruts.map(l => un(l)).join(''), 'Nuages bruts et compléments') : '') + (per?.seul ? '' : plus(G.map(l => un(l)).join(''), 'Superposer le maillage'));
}
q('aff').onclick = () => {
  const p = q('pop'); if (p.style.display === 'block') { p.style.display = 'none'; return; }
  p.innerHTML = panneauCouches()
    + '<h2>Lumière</h2>' + (St()?.eclairage ? liste('Éclairage (rendu PBR)', lumiere().choix, lumiere().preset, v => { lumiere({ preset: v }); q('aff').onclick(); q('aff').onclick(); }) : '') + caseA('Contre-jour, ambiance sombre', !!St()?.ambiance?.(), v => { St().ambiance(v); }) + caseA('Accorder à la peau de la photo', accordAuto, v => { accordAuto = v; vue3d(); }) + (St()?.eclairage ? curs('Angle', lumiere().angle, 35, v => lumiere({ angle: v }), -180, 180) + curs('Force', Math.round(lumiere().force * 50), 50, v => lumiere({ force: v / 50 })) + curs('Exposition', Math.round(lumiere().expo * 100), 100, v => lumiere({ expo: v / 100 }), 40, 200, 5, ' %')
      + bouton('Open the WebGPU skin view', () => window.open('/pbr_webgpu.html?tete=' + url(qui), '_blank')) : '')
    + '<h2>Caméra (3D seule)</h2>' + curs('Champ', champ, 30, v => { champ = v; met('fov', v); }, 5, 90, 1, '°');
  p.style.display = 'block'; branche();
};
const vignette = c => '/api/vignette?chemin=' + url(c);
function film() {
  const f = q('f'); if (q('td').hidden) { f.innerHTML = '<span>Conseil : une photo de face, une de trois quarts et une de profil donnent la meilleure forme.</span>'; return; }
  const vues = St()?.donnees?.()?.vues || [];
  f.innerHTML = vues.map((v, i) => { const p = per?.photos.find(x => x.vue === v.vue); return v.url ? `<button data-i="${i}" class="${i === aff.vue && aff.mode !== 'seul' && !carte ? 'on' : ''}" aria-label="${E(v.photo)}" title="${E(v.photo)}"><img src="${E(p ? vignette(p.chemin) : v.url)}" alt=""></button>` : ''; }).join('') + '<span class="sp"></span><span>' + (['sur', 'rideau'].includes(aff.mode) ? 'Molette ou deux doigts : zoomer. Glisser : déplacer. Double clic : revenir.' : 'Clique une photo : la 3D prend le même angle.') + '</span>';
  f.querySelectorAll('button').forEach(b => b.onclick = () => { aff.vue = +b.dataset.i; carte = null; if (aff.mode === 'seul') aff.mode = 'duo'; panneau(); scene(); });
}

// --- photos
// focale en mm, comme sur l'objectif, puis ramenee au plein format par le capteur ; gardee sous la forme « 45mm*2 »
const CAPTEURS = [[1, 'Plein format'], [1.5, 'APS-C'], [1.6, 'APS-C Canon'], [2, 'Micro 4/3'], [2.7, '1 pouce'], [.79, 'Moyen format']], nb = x => String(Math.round(x * 10) / 10).replace('.', ',');
const lisFocale = v => { const m = /^([\d.]+)mm(?:\*([\d.]+))?$/.exec(v || ''); return m && { mm: +m[1], k: +(m[2] || 1) }; };
function regleFocale(p, quoi, v) {
  const o = p.optique || {}, a = lisFocale(p.focale) || (o.mm && o.facteur ? { mm: o.mm, k: o.facteur } : { mm: o.f35 || 50, k: 1 });
  if (quoi === 'mode') { p.focale = v === 'mm' ? `${a.mm}mm*${a.k}` : v; return; }
  if (quoi === 'mm') { const x = Number(String(v).replace(',', '.')); if (Number.isFinite(x) && x > 0) a.mm = x; } else a.k = +v;
  p.focale = `${a.mm}mm*${a.k}`;
}
function champFocale(p, i, fige) {
  const o = p.optique || {}, a = lisFocale(p.focale), lu = o.f35 ? (o.mm && Math.abs(o.mm - o.f35) > .6 ? `${nb(o.mm)} mm, soit ${nb(o.f35)} mm en plein format` : `${nb(o.f35)} mm en plein format`) : o.mm ? `${nb(o.mm)} mm, capteur inconnu` : 'absente du fichier', K = a && !CAPTEURS.some(c => c[0] === a.k) ? [[a.k, `Capteur × ${nb(a.k)}`], ...CAPTEURS] : CAPTEURS;
  return `<small>Focale lue : ${lu}${o.f35 && !p.exif ? '<br>Image recadrée ou réduite : la focale lue ne s’applique pas telle quelle' : ''}</small>
    <select data-i="${i}" data-f="mode" aria-label="Focale" ${fige}>${[['auto', 'Focale estimée'], ...(p.exif || p.focale === 'exif' ? [['exif', `Focale de la photo (${nb(o.f35)} mm)`]] : []), ['mm', 'Focale saisie en mm']].map(([k, t]) => `<option value="${k}" ${k === (a ? 'mm' : p.focale) ? 'selected' : ''}>${t}</option>`).join('')}</select>`
    + (a ? `<div class="ligne"><input type="text" inputmode="decimal" data-i="${i}" data-f="mm" value="${nb(a.mm)}" aria-label="Focale en mm" title="Focale en mm, comme sur l’objectif" ${fige}><select data-i="${i}" data-f="k" aria-label="Capteur" ${fige}>${K.map(([k, t]) => `<option value="${k}" ${k === a.k ? 'selected' : ''}>${t}</option>`).join('')}</select></div><small>= <b>${nb(a.mm * a.k)} mm</b> en plein format</small>` : '')
    + (Number.isFinite(p.focale_calculee_px) ? `<small>Dernière caméra RDF : ${nb(p.focale_calculee_px * 43.27 / Math.hypot(...p.taille))} mm équiv. · ${nb(p.focale_calculee_px)} px (dernier calcul, pas la saisie actuelle)</small>` : '');
}
function focalesGeneration() {
  const L = ph.map((p,i) => [p,i]).filter(([p]) => p.role.startsWith('Tête'));
  if (!L.length) return '';
  const off = !tache.fini || outil ? 'disabled' : '';
  return '<h2>Caméras et focales</h2><p class="s">Réglage par photo. En mode automatique, la génération utilise RealDenseFace ; l’essai SHARP utilise Depth Pro 2, SHARP natif utilise EXIF fiable ou l’hypothèse 35 mm. Verrouille les mm pour comparer une même hypothèse. Les moteurs externes autonomes et Pixel3DMM peuvent utiliser leur propre caméra.</p>' + L.map(([p,i]) => ctl(`<div id="#ID" class="regs"><b>${E(p.nom)}</b>${champFocale(p,i,off)}<button data-test ${off}>Tester la focale dans Photos</button></div>`, e => {
    e.querySelectorAll('[data-f]').forEach(c => c.onchange = () => { regleFocale(p,c.dataset.f,c.value); panneau(); if (!q('grille').hidden) grille(); });
    e.querySelector('[data-test]').onclick = () => { va(0); testeFocale(p); };
  })).join('');
}
// Crop centré : la caméra scalaire SHARP ne peut pas représenter un point principal décentré.
function cadreRecadrage(p) {
  const d = document.createElement('dialog'); d.style.cssText = 'max-width:92vw;max-height:92vh;padding:16px;overflow:auto';
  const w = Math.min(640, 520 * p.taille[0] / p.taille[1]);
  d.innerHTML = `<h2>Recadrer la photo</h2><p class="s">Glisse les limites du rectangle ou utilise les deux curseurs. Le centre optique est conservé.</p><div data-zone style="width:${w}px;max-width:75vw;position:relative;overflow:hidden;touch-action:none;cursor:crosshair"><img src="${E(vignette(p.chemin))}" alt="Photo à recadrer" style="width:100%;display:block;pointer-events:none"><div data-rect style="position:absolute;border:2px solid #fff;box-shadow:0 0 0 1000px #0008;pointer-events:none;box-sizing:border-box"></div></div><label>Largeur <input data-large type="range" min="10" max="100" value="80"></label><label>Hauteur <input data-haut type="range" min="10" max="100" value="80"></label><p data-info class="s"></p><div class="ligne"><button data-annuler>Annuler</button><button data-valider class="p">Recadrer et adapter la focale</button></div>`;
  document.body.append(d);
  const zone = d.querySelector('[data-zone]'), rect = d.querySelector('[data-rect]'), a = d.querySelector('[data-large]'), b = d.querySelector('[data-haut]');
  const maj = () => {
    const x = +a.value, y = +b.value; Object.assign(rect.style,{left:(100-x)/2+'%',top:(100-y)/2+'%',width:x+'%',height:y+'%'});
    const W = p.taille[0], H = p.taille[1], ww = W-2*Math.round(W*(1-x/100)/2), hh = H-2*Math.round(H*(1-y/100)/2), f = Math.hypot(W,H)/Math.hypot(ww,hh), mm = lisFocale(p.focale), eq = mm ? mm.mm*mm.k : p.exif ? p.optique?.f35 : null;
    d.querySelector('[data-info]').textContent = `${ww} × ${hh} px · facteur crop ×${nb(f)}${eq ? ' · ' + nb(eq*f) + ' mm équiv. après crop' : ' · focale d’origine à établir si inconnue'}`;
  };
  const drag = e => { const r = zone.getBoundingClientRect(); a.value = Math.max(10, Math.min(100, 200*Math.abs((e.clientX-r.left)/r.width-.5))); b.value = Math.max(10, Math.min(100, 200*Math.abs((e.clientY-r.top)/r.height-.5))); maj(); };
  zone.onpointerdown = e => { zone.setPointerCapture(e.pointerId); drag(e); }; zone.onpointermove = e => { if (zone.hasPointerCapture(e.pointerId)) drag(e); };
  a.oninput = b.oninput = maj; d.querySelector('[data-annuler]').onclick = () => d.close(); d.addEventListener('close', () => d.remove());
  d.querySelector('[data-valider]').onclick = essaie(async () => { const fractions = [+a.value/100,+b.value/100]; d.close(); await appliqueCrop(p,'crop',fractions); });
  d.showModal(); maj();
}
const appliqueCrop = async (p, quoi, fractions) => {
  const [f] = await faitOutil(quoi === 'crop' ? 'Recadrage' : 'Photo avant recadrage', {quoi, photo:p.chemin, focale:p.focale || 'auto', fractions});
  const role = p.role, principale = p.principale; Object.assign(p,f,{role,principale}); delete p.focale_calculee_px;
  avis(quoi === 'crop' ? 'Recadrage créé, focale équivalente adaptée.' : 'Photo précédente restaurée.'); panneau(); grille();
};
function grille() {
  const g = q('grille'); if (etape === 10 && !occupe()) { g.innerHTML = analyseResultats() || '<p class="s" style="padding:16px">Les résultats apparaîtront ici après une analyse.</p>'; return; }
  const fige = !tache.fini && tache.nom === nom ? 'disabled' : '';
  if (!ph.length) { g.innerHTML = (videos().length ? '' : '<div class="z grand">Dépose tes photos ou ta vidéo ici<br>ou clique pour les choisir</div>') + videosVues() + dejaVu(); if (!videos().length) depose(g.firstElementChild); videosBranche(g); return; }
  g.innerHTML = '<div class="gr">' + ph.map((p, i) => `<div class="${p.principale ? 'pr' : ''}"><img src="${E(vignette(p.chemin))}" alt="" loading="lazy"><p title="${E(p.nom)}">${E((p.origine || p.nom).split('/').pop())}</p><small>${p.taille.join(' × ')}${p.principale ? ', principale' : ''}${p.agrandie ? ', agrandie' : ''}</small>
    <label class="cf"><input type="checkbox" data-i="${i}" data-v="fond" ${p.sans_fond ? 'checked' : ''} ${fige || outil ? 'disabled' : ''}>Cacher l’arrière-plan</label>
    ${agrandisseurs.some(a => !a.manque.length) || p.agrandie ? `<select data-i="${i}" data-v="agrandie" aria-label="Agrandissement" ${fige || outil ? 'disabled' : ''}><option value="">Taille d’origine</option>${agrandisseurs.map(a => `<option value="${a.cle}" ${a.cle === p.agrandie ? 'selected' : ''} ${a.manque.length ? 'disabled' : ''}>Agrandie × 2, ${E(a.nom)}</option>`).join('')}</select>` : ''}
    <select data-i="${i}" data-k="role" aria-label="Rôle" ${fige}>${['Tête', 'Corps', 'Tête + corps', 'Contrôle'].map(x => `<option ${x === p.role ? 'selected' : ''}>${x}</option>`).join('')}</select>
    ${p.crop ? '<small>Recadrage centré · focale équiv. adaptée · source conservée</small>' : ''}
    ${champFocale(p, i, fige || (outil ? 'disabled' : ''))}
    <div class="ligne"><button data-i="${i}" data-b="crop" ${fige || outil ? 'disabled' : ''}>Recadrer</button>${p.crop ? `<button data-i="${i}" data-b="crop_retour" ${fige || outil ? 'disabled' : ''}>Annuler le crop</button>` : ''}</div>
    <div class="ligne"><button data-i="${i}" data-b="foc" ${fige || outil ? 'disabled' : ''}>Tester la focale</button></div>
    <div class="ligne"><button data-i="${i}" data-b="pr" class="${p.principale ? 'on' : ''}" ${fige}>Principale</button><button data-i="${i}" data-b="x" ${fige}>Retirer</button></div></div>`).join('') + '</div>' + essaisFocale() + videosVues() + dejaVu(); videosBranche(g);
  g.querySelectorAll('[data-v]').forEach(e => e.onchange = () => versionne([ph[e.dataset.i]], e.dataset.v === 'fond' ? { sans_fond: e.checked } : { agrandie: e.value }));
  g.querySelectorAll('[data-foc-open]').forEach(e => e.onclick = () => { focaleVue = focaleVue === e.dataset.focOpen ? '' : e.dataset.focOpen; grille(); });
  g.querySelectorAll('[data-mm]').forEach(e => e.onclick = () => { const p = ph.find(p => p.chemin === e.dataset.p); if (!p) return; p.focale = `${e.dataset.mm}mm*1`; avis(`Focale de ${p.nom} : ${e.dataset.mm} mm en plein format.`); panneau(); grille(); });
  g.querySelectorAll('[data-k]').forEach(e => e.onchange = () => { ph[e.dataset.i][e.dataset.k] = e.value; panneau(); });
  g.querySelectorAll('[data-f]').forEach(e => e.onchange = () => { regleFocale(ph[e.dataset.i], e.dataset.f, e.value); panneau(); grille(); });
  g.querySelectorAll('button[data-b]').forEach(e => e.onclick = () => { const p = ph[e.dataset.i]; if (e.dataset.b === 'foc') { testeFocale(p); return; } if (e.dataset.b === 'crop') { cadreRecadrage(p); return; } if (e.dataset.b === 'crop_retour') { essaie(() => appliqueCrop(p,'crop_retour'))(); return; } if (e.dataset.b === 'x') ph = ph.filter(x => x !== p); else { const v = !p.principale; ph.forEach(x => x.principale = false); p.principale = v; } panneau(); grille(); });
}
// --- outils des photos : video, fond, agrandissement, essai de focale. Un seul a la fois ; la photo deposee n'est jamais modifiee
let agrandisseurs = [], outil = null, nbImages = 5;
const videos = () => anaDe === nomAna() ? anaFaites.videos : [];
async function faitOutil(titre, corps) {
  if (outil) throw Error('Attends la fin de : ' + outil); if (!nom.trim()) nom = 'tete-' + new Date().toISOString().slice(0, 16).replace(/\D/g, '');
  const n = nomAna(); outil = titre; panneau(); grille();
  try {
    let r = await poste('/api/photos_outil/' + url(n), corps);
    if (r.id) { externe = { fini: false, nom: '_photos', moteur: titre, secondes: 0, lignes: [] };
      let phase = ''; for (;;) { await attends(700); const e = await api('/api/moteur'); if (e.nom !== '_photos' || e.fini) { externe = e; break; } phase = e.lignes.filter(l => l.startsWith('Focale ·')).pop() || phase; avis(`${titre} : ${titre === 'Essai de focale' ? (phase || 'démarrage') : (e.lignes.filter(Boolean).pop() || 'démarrage')} (${e.secondes} s écoulées)`); }
      r = await api(`/api/photos_outil/${url(n)}/${r.id}`); if (!r.ok) throw Error(titre + ' : ' + r.texte); }
    return r.fait;
  } finally { outil = null; panneau(); if (q('grille').hidden === false) grille(); }
}
const versionne = essaie(async (P, v) => {          // autre version des memes photos : role, choix de principale et focale restent
  const F = await faitOutil(v.agrandie ? 'Agrandissement' : 'sans_fond' in v ? 'Fond' : 'Photo', { quoi: 'variantes', photos: P.map(p => ({ chemin: p.chemin, sans_fond: p.sans_fond, agrandie: p.agrandie, ...v })) });
  P.forEach((p, i) => { const f = F[i]; Object.assign(p, { chemin: f.chemin, nom: f.nom, taille: f.taille, exif: f.exif, exif_note: f.exif_note, optique: f.optique, sans_fond: f.sans_fond, agrandie: f.agrandie }); if (p.focale === 'exif' && !f.exif) p.focale = 'auto'; });
  avis(v.sans_fond ? 'Arrière-plan caché : c’est cette version qui servira.' : v.agrandie ? 'Photo agrandie : le détail ajouté est deviné.' : 'Version d’origine remise.'); panneau(); grille();
});
let focaleVue = '';
const testeFocale = essaie(async p => {
  const n = nomAna(), photo = p.chemin, mode = p.focale || 'auto';
  await faitOutil('Essai de focale', { quoi: 'focale', photo: p.chemin, focale: p.focale || 'auto' });
  if (nomAna() !== n && n !== 'libre') return;
  await litAnalyses();
  if (!ph.some(x => x.chemin === photo && (x.focale || 'auto') === mode)) return;
  focaleVue = photo; avis('Nuage SHARP prêt.'); grille(); q('grille').querySelector('.foc')?.scrollIntoView({ block: 'start' });
});
function essaisFocale() {
  const L = anaDe === nomAna() ? (anaFaites.focales || []).filter(x => ph.some(p => p.chemin === x.photo && (p.focale || 'auto') === x.mode) && x.essais?.length === 1 && x.essais[0].fichier === 'apercu.splat') : [];
  return L.filter((x,i) => L.findIndex(y => y.photo === x.photo) === i).map(x => {
    const p = ph.find(p => p.chemin === x.photo), e = x.essais[0], ouvert = focaleVue === x.photo;
    const u = '/focale_viewer.html?' + new URLSearchParams({nom:nomAna(), id:x.id, f:e.f_px, w:e.taille[0], h:e.taille[1], z:e.pivot_z});
    return `<h2 class="foc">Essai SHARP : ${E(x.nom)}</h2><p class="s" style="margin:0 14px 8px">${nb(e.mm)} mm équiv. plein format · ${nb(e.f_px)} px · ${E(e.taille.join(' × '))}${e.estimee ? ' · estimée par Depth Pro 2 (verrouille cette valeur pour la réutiliser)' : ''}<br>Nuage natif, sans recadrage ni recalage sur le mesh. La vue libre ne valide pas à elle seule la focale.</p><div style="margin:0 14px 12px"><button data-foc-open="${E(x.photo)}">${ouvert ? 'Fermer le nuage' : 'Afficher le nuage 3D'}</button> <a href="${E(u)}" target="_blank" rel="noopener">Ouvrir en grand</a>${ouvert ? `<iframe title="Gaussian Splat SHARP" src="${E(u)}" style="width:100%;height:420px;border:0;margin-top:8px"></iframe>` : ''}<div class="ligne"><button data-mm="${e.mm}" data-p="${E(p.chemin)}" ${outil ? 'disabled' : ''}>Verrouiller ${nb(e.mm)} mm équiv.</button></div></div>`;
  }).join('');
}
const tVideo = {};
function videosVues() {
  const L = videos(); if (!L.length) return '';
  return '<h2>Vidéo</h2><p class="s" style="margin:0 14px 8px">Avance jusqu’à une image nette et prends-la, ou laisse choisir les plus nettes sous des angles différents.</p><div class="gr large">' + L.map((v, i) => `<div><video data-j="${i}" src="/videos/${url(nomAna())}/${url(v.nom)}" controls playsinline preload="metadata"></video><p title="${E(v.nom)}">${E(v.nom)}</p><small>${nb(v.mo)} Mo</small>
    <div class="ligne"><button data-j="${i}" data-w="une" ${outil ? 'disabled' : ''}>Prendre cette image</button></div>
    <div class="ligne"><select data-j="${i}" data-w="n" aria-label="Nombre d’images">${[1, 3, 5, 8].map(n => `<option value="${n}" ${n === nbImages ? 'selected' : ''}>${n} image${n > 1 ? 's' : ''}</option>`).join('')}</select><button data-j="${i}" data-w="auto" ${outil ? 'disabled' : ''}>Choisir les meilleures</button></div>
    <div class="ligne"><button data-j="${i}" data-w="x">Retirer</button></div></div>`).join('') + '</div>';
}
const meilleures = async v => { const F = await faitOutil('Images de la vidéo', { quoi: 'video', fichier: v.nom, nombre: nbImages }); range(F); if (!ph.some(p => p.principale)) ph.find(p => p.chemin === F[0].chemin).principale = true; panneau(); grille(); avis(`${F.length} image${F.length > 1 ? 's' : ''} ajoutée${F.length > 1 ? 's' : ''} aux photos.`); };
function videosBranche(g) {
  const L = videos();
  g.querySelectorAll('video[data-j]').forEach(e => { const v = L[e.dataset.j], k = v.nom; e.onloadedmetadata = () => { if (tVideo[k]) e.currentTime = tVideo[k]; }; e.ontimeupdate = () => { tVideo[k] = e.currentTime; };
    const repli = async () => {               // format que ce navigateur ne lit pas : une image et une ligne de temps
      if (!e.isConnected) return; const d = await api(`/api/duree_video/${url(nomAna())}/${url(k)}`), b = document.createElement('div'); b.className = 'repli'; b.innerHTML = `<img alt="Image de la vidéo"><input type="range" min="0" max="${Math.max(0, d.duree - .05)}" step="0.04" value="${tVideo[k] || 0}" aria-label="Instant">`; e.replaceWith(b);
      const im = b.firstElementChild, r = b.lastElementChild; (r.onchange = () => { tVideo[k] = +r.value; im.src = `/api/image_video/${url(nomAna())}/${url(k)}?t=${r.value}`; })(); };
    e.onerror = essaie(repli); });
  g.querySelectorAll('select[data-w]').forEach(e => e.onchange = () => { nbImages = +e.value; });
  g.querySelectorAll('button[data-w]').forEach(e => e.onclick = essaie(async () => { const v = L[e.dataset.j];
    if (e.dataset.w === 'auto') return meilleures(v);
    if (e.dataset.w === 'x') { await poste('/api/video_retirer/' + url(nomAna()), { fichier: v.nom }); await litAnalyses(); grille(); return; }
    const p = await poste('/api/image_video/' + url(nomAna()), { fichier: v.nom, t: tVideo[v.nom] || 0 }); range([p]); grille(); avis('Image ajoutée aux photos.'); }));
}
function depose(e) {
  e.onclick = () => q('fic').click(); e.ondragover = v => { v.preventDefault(); e.classList.add('sur'); }; e.ondragleave = () => e.classList.remove('sur');
  e.ondrop = v => { v.preventDefault(); v.stopPropagation(); e.classList.remove('sur'); ajoute([...v.dataTransfer.files]); };
}
function range(L) { for (const p of L) if (!ph.some(x => x.chemin === p.chemin)) ph.push(p); panneau(); scene(); }
const ajoute = essaie(async F => {
  if (!nom.trim()) nom = 'tete-' + new Date().toISOString().slice(0, 16).replace(/\D/g, ''); const L = [];
  const V = F.filter(f => f.type.startsWith('video/')); F = F.filter(f => !V.includes(f)); for (const v of V) await deposeVideo(v);
  for (const f of F) L.push(await api(`/api/depot/${url(nom)}/${url(f.name)}`, { method: 'POST', body: f })); range(L);
});
q('fic').onchange = e => { ajoute([...e.target.files]); e.target.value = ''; };
addEventListener('dragover', e => e.preventDefault()); addEventListener('drop', e => e.preventDefault());

// --- calcul
const QUAL = { rapide: { peau: false, texture: '1024', sr_photos: false }, equilibre: { peau: true, texture: '2048', sr_photos: false }, max: { peau: true, texture: 'auto', sr_photos: true } };
const qualite = () => Object.keys(QUAL).find(k => Object.entries(QUAL[k]).every(([a, b]) => opt[a] === b)) || 'perso';
const modifs = () => Object.keys(opt).filter(k => JSON.stringify(opt[k]) !== JSON.stringify(opt0[k])).length + (per && signe(ph) !== ph0 ? 1 : 0);
const demande = (t, oui = 'Recalculer', non = 'Garder l’actuel') => new Promise(ok => { const d = q('dq'); d.querySelector('p').textContent = t; q('dqo').textContent = oui; q('dqn').textContent = non; let r = false; q('dqo').onclick = () => { r = true; d.close(); }; q('dqn').onclick = () => d.close(); d.onclose = () => ok(r); d.showModal(); });
const lance = essaie(async () => {
  const n = nom.trim(); if (!n) throw Error('Donne un nom à la personne.');
  const selection = choisis(), multiple = etape === 7 ? multiGeneration : !SEUL();
  const options = SEUL() ? {...opt, mesh_plus:'', splats_moteur:selection[0] || 'non', splats_plus:selection.slice(1).join(',')}
    : {...opt,splats_moteur:'non',splats_plus:'',sharp:false,splats_sapiens:false,combler:false,...(!multiple ? {mesh_plus:'',corps:false,groom:false} : {})};
  const j = { nom:n, photos:ph, options, multiple }; let r = await poste('/api/generer', j);
  if (r.externe) { selectionBatch = r.moteurs; externe = {fini:false,nom:n,moteur:'splats_selection',secondes:0,lignes:[]}; avis('Splats en cours, mesh conservé.'); await suisExterne(); return; }
  if (r.existe) { if (!await demande(`Recalculer « ${n} » ? Une version de l’état actuel est gardée. Tes choix de forme et ta peinture sont repris.`)) return; if (libre && calqSale && !per?.seul && St().calques.ouvert()) await ecritCalques(); r = await poste('/api/generer', { ...j, remplacer: true, ...(libre && qui === n && !per.seul ? { etat: ecran(), image: await mini() } : {}) }); }
  previent(r.avertissements, 'Lancé avec des avertissements'); nom = r.nom; log = []; tache = { fini: false, nom: r.nom, secondes: 0 }; carte = null; libre = false; vuePosee = ''; essaiOuvre++; q('s3').src = 'about:blank'; va(etape === 0 ? 7 : etape); suivre();
});
const JALONS = [['Photos et focales', /FLAME|MediaPipe|focale|masques/], ['Forme du visage', /^GNM|forme|photo principale|contour|^nez|dos du nez|levres calees|Face Anything/], ['Couleur et peau', /projection|Intrinsic|assemblage|FreeUV|peau|texture|brillance/i], ['Yeux et cils', /cils|yeux|iris|visionneuse|corps/i], ['Cheveux en mèches', /cheveux en meches/], ['Contrôle', /controle des yeux|^fini/]];
const jalons = () => !SEUL() ? JALONS : choisis().every(k => moteursSplats.find(m => m.cle === k)?.externe) ? [['Nuage de splats', /splats/], ['Prêt', /^fini/]] : [['Photos et focales', /FLAME|MediaPipe|focale/], ['Cartes Sapiens2', /Sapiens2/], ['Caméra', /^GNM|forme|photo principale/], ['Splats', /splats/], ['Prêt', /^fini/]];
function rang() { const JALONS = jalons(); let r = 0; for (const l of log) { const m = /^\[\s*\d+ s\] (\S.*)/.exec(l); if (m) for (let i = JALONS.length - 1; i >= 0; i--) if (JALONS[i][1].test(m[1])) { if (i <= r + 2) r = Math.max(r, i); break; } } return r; }
let suit = false;
async function suivre() {
  if (suit) return; suit = true;
  for (;;) {
    let j; try { j = await api('/api/etat?depuis=' + log.length); } catch { await attends(2000); continue; }
    if (j.lignes.length && !j.fini && nom === j.nom) litDeja(j.nom);
    log.push(...j.lignes); tache = j; if (q('dj').open) journal();
    if (!j.fini) { if (j.nom === nom) panneau(); else pied(); await attends(1200); continue; }
    suit = false; await personnes();
    if (j.code === 0) { avis('Terminé : ' + j.nom); if (nom === j.nom) { if (etape === 0) etape = 7; await choisir(j.nom); } else pied(); }
    else { if (j.arret) avis('Calcul arrêté.'); else alerte(`Le calcul de ${j.nom} a échoué`, [log.slice(-10).join('\n') || 'Aucun message.', 'Le détail est dans le Journal et dans « Erreurs ».']); if (per && qui === j.nom) await choisir(qui); else { if (nom === j.nom) await litDeja(j.nom); panneau(); scene(); } }
    return;
  }
}
// memoire : etat, puis liberation (les calculs en cours ne sont arretes qu'apres confirmation)
const go = mo => mo == null ? '?' : (mo / 1024).toFixed(1) + ' Go';
const texteMemoire = m => [m.gpu.length ? m.gpu.map(g => `GPU ${g.nom} : ${go(g.libre_mo)} libres sur ${go(g.total_mo)}`).join('\n') : 'Aucune carte NVIDIA vue.', `RAM : ${go(m.ram.libre_mo)} libres sur ${go(m.ram.total_mo)}`,
  ...(m.processus.length ? ['Programmes sur la carte :\n' + m.processus.map(p => `${p.atelier ? '• atelier ' : '• autre '}${p.pid} ${p.nom} ${go(p.mo)}`).join('\n')] : [])];
const liberer = essaie(async () => {
  const m = await api('/api/memoire'), nous = m.processus.filter(p => p.atelier);
  if (!await demande(`Libérer la mémoire ?${m.calcul ? ` Le calcul en cours (${m.calcul}) sera arrêté et perdu.` : ''} ComfyUI décharge ses modèles${nous.length ? `, ${nous.length} programme(s) Python de l’atelier resté(s) sur la carte seront arrêtés` : ''}. Les autres logiciels ne sont pas touchés.`, 'Libérer', 'Annuler')) return;
  const r = await poste('/api/memoire', { arreter: true, pids: nous.map(p => p.pid) });
  alerte('Mémoire', [...r.faits, 'Après :', ...texteMemoire(r.apres)]);
});
const erreursRecentes = essaie(async () => {
  const r = await api('/api/erreurs'); q('de').close();
  alerte('Erreurs et avertissements', r.evenements.length ? [...r.evenements.slice(0, 40).map(e => `${e.date} · ${e.niveau} · ${e.source}\n${e.message}${e.conseil ? '\nQue faire : ' + e.conseil : ''}${e.detail ? '\n' + e.detail.slice(-800) : ''}`), 'Journal complet : ' + r.fichier] : ['Rien d’enregistré.']);
});
q('mot').onclick = () => ouvreMoteurs(); q('dmof').onclick = () => q('dmo').close(); q('mem').onclick = liberer; q('err').onclick = erreursRecentes; q('def').onclick = () => q('de').close();
function journal() { const p = q('dj').querySelector('pre'); p.textContent = log.join('\n'); p.scrollTop = p.scrollHeight; }
const ouvreJournal = essaie(async () => { q('dj').showModal(); if (log.length && tache.nom === nom) return journal(); const p = q('dj').querySelector('pre'); p.textContent = per ? await (await fetch('/api/journal/' + url(qui))).text() : 'Aucun calcul lancé.'; p.scrollTop = p.scrollHeight; });
q('djf').onclick = () => q('dj').close();

// --- panneaux
function express() {
  const x = St()?.expr?.(); if (!libre || !x) return ''; const p = St().poids(), sel = x.morphs.find(m => m.groupe === 'photo' && p[m.nom])?.nom || '';
  return `<details><summary>Expression</summary>` + caseA('Suivre la photo affichée', expAuto, v => { expAuto = v; if (v) vue3d(); panneau(); }) + ctl(`<div class="o"><label for="#ID">Prendre celle de</label><select id="#ID"><option value="">aucune photo</option>${x.morphs.filter(m => m.groupe === 'photo').map(m => `<option ${m.nom === sel ? 'selected' : ''}>${E(m.nom)}</option>`).join('')}</select></div>`, e => e.onchange = () => { expAuto = false; met('exprPhoto', e.value); panneau(); })
    + x.morphs.filter(m => m.groupe !== 'photo' && m.groupe !== 'forme').map(m => curs(E(m.nom[0].toUpperCase() + m.nom.slice(1)), Math.round(100 * (p[m.nom] || 0)), 0, v => { expAuto = false; const i = [...D('exprCurseurs').querySelectorAll('input')].find(e => e.dataset.morph === m.nom); i.value = v / 100; i.oninput(); })).join('')
    + bouton('Visage au repos', () => { expAuto = false; D('exprRaz').click(); panneau(); }) + '</details>';
}
// --- iris : la forme vient d'un iris de reference, la couleur des photos ou de l'iris choisi ; les yeux seuls sont refaits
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
const pose1 = (n, v) => { const i = glissiere(n); if (i) { i.value = v; i.oninput(); } }, sourceDe = (z, n) => { const p = St().poids(); return p[`mix sapiens ${z}`] > 0 ? 'sapiens' : p[`mix p3d ${z}`] > 0 ? 'p3d' : n !== 'zone yeux' && p[n] === -1 ? 'brute' : 'calculee'; };
function source(z, n, s, dose = 1) { pousse(); muet = true; try { source1(z, n, s, dose); } finally { muet = false; } }
function source1(z, n, s, dose) { pose1('correction Sapiens2', 0); for (const k of ['sapiens', 'p3d']) pose1(`mix ${k} ${z}`, k === s ? dose : 0); if (s === 'brute') pose1(n, -1); else if ((St().poids()[n] || 0) === -1 || s !== 'calculee') pose1(n, 0); }
const changeFondu = essaie(async mm => { const n = qui; avis('Fondu entre les zones en cours…'); await poste('/api/fondu/' + url(n), { mm }); if (qui !== n) return; per.fondu = mm; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Fondu réglé.'); panneau(); scene(); });
let enP3d = false;
const faitP3d = essaie(async () => {
  if (enP3d) return; enP3d = true; const n = qui; panneau(); avis('Pixel3DMM en cours, quelques minutes…');
  try { const r = await poste('/api/pixel3dmm/' + url(n), {}); if (!r.ok) throw Error(r.texte); if (qui !== n) return; per.p3d = true; const v = aff.vue; if (await ouvre(n)) { aff.vue = v; vuePosee = ''; } avis('Pixel3DMM prêt : choisis-le zone par zone.'); } finally { enP3d = false; panneau(); scene(); }
});
let auto_ = null, enAuto = false, selon = 'deux';
const reglerAuto = essaie(async () => {     // cherche source et dosage par zone ; seules les zones ou le gain tient sur une photo cachee changent
  if (enAuto) return; enAuto = true; const n = qui; panneau(); avis('Je compare la tête aux photos…');
  try { const r = await poste('/api/juge_auto/' + url(n), { selon }); if (qui !== n) return; auto_ = { nom: n, ...r }; per.juge_auto = r; if (Object.values(r.zones).some(b => b.raison === 'amélioré')) pousse(); muet = true;
    try { for (const [z, b] of Object.entries(r.zones)) if (b.raison === 'amélioré') { const m = ZM.find(x => x[0] === z)[2]; source(z, m, b.source, b.dose); if (b.source === 'calculee') pose1(m, b.dose - 1); } } finally { muet = false; }
    const k = Object.values(r.zones).filter(b => b.raison === 'amélioré').length; k ? avis(`C’est mieux : ${Object.entries(r.zones).filter(([, b]) => b.raison === 'amélioré').map(([z]) => ZM.find(x => x[0] === z)[1].toLowerCase()).join(', ')}.`, 'Annuler', annuler) : avis('Rien à changer : aucune autre forme n’est plus proche des photos de façon sûre.'); }
  finally { enAuto = false; panneau(); }
});
const FN = { calculee: ['Calée sur les photos', 'Notre forme'], brute: ['Naturelle', 'GNM sans correction'], sapiens: ['D’après le relief', 'Sapiens2'], p3d: ['Autre modèle', 'Pixel3DMM'] };
const jugement = () => auto_?.nom === qui ? auto_ : per?.juge_auto || null, conseil = z => { const b = jugement()?.zones[z]; return b?.raison === 'amélioré' ? b : null; };
function etatZone(z, n) { const b = jugement()?.zones[z], c = conseil(z); if (c) return sourceDe(z, n) === c.source ? ['Bien calée', ''] : ['À améliorer', 'mo']; return !b || /une seule photo|non vue/.test(b.raison) ? ['Pas jugée', 'n'] : sourceDe(z, n) === 'calculee' ? ['Bien calée', ''] : ['Ton choix', 'n']; }
const sourcesDe = (z, n) => { const M = St().expr().morphs, a = x => M.some(m => m.nom === x); return ['calculee', ...(a(n) && z !== 'yeux' ? ['brute'] : []), ...['sapiens', 'p3d'].filter(s => a(`mix ${s} ${z}`))]; };
const v_ = x => x == null ? '–' : String(x).replace('.', ',');
let vign = {}, vignDe = null, tourV = 0;
async function vignettes() {               // dessinees une a une, apres le panneau ; gardees tant que la tete ne change pas
  const moi = ++tourV, d = St()?.donnees?.(); if (!libre || !d) return; if (vignDe !== d) { vign = {}; vignDe = d; }
  const pose = (c, i) => { if (!c.isConnected) return; c.width = i.width; c.height = i.height; c.getContext('2d').drawImage(i, 0, 0); c.dataset.ok = 1; };
  for (const c of q('g').querySelectorAll('canvas[data-f],canvas[data-p]')) {
    if (moi !== tourV || !libre) return; const { f, z, p } = c.dataset, k = f ? `${z}|${f}` : p;
    try { if (!vign[k] || p === 'calques') { await attends(0); if (moi !== tourV || !c.isConnected) return; vign[k] = f ? St().zones.vignette(f, formePure(f), z) : { image: await St().vignettePeau(p, d.maps.minis?.[p] && '/api/vignette?chemin=' + url(d.maps.minis[p])) }; } } catch { continue; }
    const r = vign[k]; if (!r?.image) continue; pose(c, r.image); const t = q('mm-' + f); if (f && t && f !== 'calculee' && sourceDe(z, ZM.find(x => x[0] === z)[2]) !== f) t.textContent = r.mm < .25 ? 'Presque pareille' : niv === 'expert' ? `${mmTxt(r.mm)} en moyenne` : 'Touche pour essayer';
  }
}
const formePure = s => { const p = {}; for (const m of St().expr().morphs) if (m.groupe === 'forme') { const w = s === 'brute' && m.nom.startsWith('zone ') ? (m.nom === 'zone yeux' ? -.5 : -1) : m.nom.startsWith(`mix ${s} `) ? 1 : 0; if (w) p[m.nom] = w; } return p; };
const jauge = (l, v, d, f, g, mi, ma, pas, u) => ctl(`<div class="cu"><label for="#ID">${l}</label><output>${v}${u}</output><input type="range" id="#ID" min="${mi}" max="${ma}" step="${pas}" value="${v}" title="Double-clic : valeur de départ"></div>`, e => { e.oninput = () => { pousse(g); e.previousElementSibling.value = e.value + u; muet = true; try { f(+e.value); } finally { muet = false; } }; e.ondblclick = () => { e.value = d; e.oninput(); }; });
const niveaux = () => '<div class="seg niv">' + bouton('Expert : ' + (niv === 'expert' ? 'activé' : 'désactivé'), () => { niv = niv === 'expert' ? 'zone' : 'expert'; localStorage.setItem('atelier-niveau', niv); if (niv !== 'expert' && aff.aspect === 'aretes') aff.aspect = 'pbr'; panneau(); scene(); }, niv === 'expert' ? 'on' : '') + '</div>';
function mixMesh() {                     // toutes ces formes ont les memes 5023 sommets : une source et une dose par zone, sans marche entre elles
  if (!libre) return '<h1>Mélanger les formes</h1><p class="s">Chargement de la 3D…</p>'; const p = St().poids(), L = ZM.map(([z, t, n]) => [z, t, n, sourcesDe(z, n)]).filter(x => x[3].length > 1);
  if (!L.length) return '<h1>Mélanger les formes</h1><p class="s">Une seule forme sur cette tête : rien à mélanger.</p>';
  const T = [...new Set(L.flatMap(x => x[3]))], fini_ = () => { panneau(); };
  return '<h1>Mélanger les formes</h1><p class="s">Chaque zone prend sa forme où tu veux. Toutes ont les mêmes points, le passage est continu.</p>' + liste('Tout le visage', [['', 'Choisir…'], ...T.map(s => [s, FN[s][1]])], '', s => { if (!s) return; pousse(); muet = true; try { for (const [z, , n, S] of L) source1(z, n, S.includes(s) ? s : 'calculee', 1); } finally { muet = false; } fini_(); })
    + L.map(([z, t, n, S]) => { const s = sourceDe(z, n), k = `mix ${s} ${z}`; return liste(t, S.map(f => [f, FN[f][1]]), s, f => { source(z, n, f, 1); fini_(); }) + (s === 'sapiens' || s === 'p3d' ? jauge('Dose', Math.round(100 * (p[k] || 0)), 100, v => pose1(k, v / 100), 'dose' + z, 5, 100, 5, ' %') : ''); }).join('')
    + (per.p3d ? '' : bouton(enP3d ? 'Pixel3DMM en cours…' : 'Ajouter la forme Pixel3DMM<small>environ 1 min</small>', faitP3d, 'w', enP3d || !tache.fini)) + '<p class="s">Les corps SAM-3D-Body, GNM Body et Anny n’ont pas les mêmes points : pas de curseur entre eux.</p>';
}
function visageZone() {
  const [z, t, n] = ZM.find(x => x[0] === zone), S = sourcesDe(z, n), s = sourceDe(z, n), p = St().poids(), [a, c] = etatZone(z, n), cs = conseil(z), b = jugement()?.zones[z], k = `mix ${s} ${z}`, x = niv === 'expert';
  return `<div class="ti"><h1>${t}</h1><span class="et ${c}">${a}</span></div><p class="s">Touche une autre zone sur la tête, ou choisis-la ici.</p>` + (x ? '' : bouton(enAuto ? 'Je compare aux photos…' : 'Améliorer automatiquement<small>environ 20 s</small>', reglerAuto, 'p', enAuto || !libre || !tache.fini) + (Object.values(jugement()?.zones || {}).some(o => /une seule photo/.test(o.raison)) ? '<p class="s">Une seule photo est assez de face pour juger. Ajoute une deuxième vue presque de face.</p>' : '')) + `<div class="pu">` + ZM.map(([z2, t2, n2]) => bouton(t2, () => { zone = z2; panneau(); scene(); }, (z2 === z ? 'on' : '') + (sourceDe(z2, n2) !== 'calculee' || (p[n2] || 0) ? ' mo' : ''))).join('') + '</div>'
    + '<h2>Choisis la forme</h2><p class="s"><span class="pt" style="background:#ff8a1e"></span>dépasse <span class="pt" style="background:#2f8fff;margin-left:8px"></span>rentre, par rapport à la forme de départ</p><div class="vi">' + S.map(f => bouton(`<canvas data-f="${f}" data-z="${z}"></canvas>${cs?.source === f ? '<span class="tag">Conseillé</span>' : ''}<b>${FN[f][x ? 1 : 0]}</b><small id="mm-${f}">${s === f ? 'Affichée' : f === 'calculee' ? 'Forme de départ' : 'Touche pour essayer'}</small>`, () => { if (f === s) return; source(z, n, f, cs?.source === f ? cs.dose : 1); avis(`${t} : ${FN[f][x ? 1 : 0].toLowerCase()}.`, 'Annuler', annuler); panneau(); }, f === s ? 'on' : '')).join('')
    + (per.p3d ? '' : bouton(`<span class="pls">+</span><b>${FN.p3d[x ? 1 : 0]}</b><small>${enP3d ? 'En cours…' : 'À calculer, environ 1 min'}</small>`, faitP3d, '', enP3d || !tache.fini)) + '</div>'
    + (s === 'sapiens' || s === 'p3d' ? jauge('Intensité', Math.round(100 * (p[k] || 0)), 100, v => pose1(k, v / 100), 'dose' + z, 5, 100, 5, ' %') : s === 'calculee' && St().expr().morphs.some(m => m.nom === n) ? jauge('Intensité de la correction', Math.round(100 * (1 + (p[n] || 0))), 100, v => pose1(n, v / 100 - 1), 'dose' + z, z === 'yeux' ? 50 : 5, 150, 5, ' %') : '')
    + (z === 'yeux' ? '<h2>Yeux</h2>' + CC('cils', 'Cils') + CC('sourcils', 'Sourcils') + CC('cornee', 'Reflet de l’œil') + CC('bord interne', 'Bord humide des paupières') + iris() : '')
    + (x && b ? `<p class="s" style="margin-top:10px">Juge : ${E(b.raison)}. Écart ${b.avant.map(v_).join(' et ')} %${b.raison === 'amélioré' ? `, puis ${b.apres.map(v_).join(' et ')} %` : ''} (face-alignment et MediaPipe, en part de l’écart entre les yeux).</p>` : '');
}
function visageExpert() {
  return '<h2>Réglages communs</h2>' + ctl(`<div class="cu"><label for="#ID">Fondu entre les zones</label><output>${per.fondu} mm</output><input type="range" id="#ID" min="2" max="40" value="${per.fondu}" title="Recalculé quand tu lâches le curseur"></div>`, e => { e.oninput = () => e.previousElementSibling.value = e.value + ' mm'; e.onchange = () => changeFondu(+e.value); })
    + liste('Juges suivis', [['deux', 'Les deux (sûr)'], ['face-alignment', 'face-alignment'], ['mediapipe', 'MediaPipe']], selon, x => { selon = x; }) + bouton(enAuto ? 'Je compare aux photos…' : 'Améliorer automatiquement', reglerAuto, 'w', enAuto || !tache.fini) + bouton('Notre forme partout', () => { pousse(); muet = true; try { for (const [z, , n] of ZM) { source1(z, n, 'calculee', 1); pose1(n, 0); } } finally { muet = false; } panneau(); });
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
  return '<h2>Juge, photo par photo</h2>' + bouton(juge ? 'Relancer le juge' : 'Lancer le juge (face-alignment)', essaie(async () => { avis('Juge en cours…'); juge = await poste('/api/juge/' + url(qui), { expression: { ...St().poids() } }); avis('Juge fini : écarts par zone ci-dessous.'); const u = Object.values(juge.images)[0]; if (u) { carte = { url: u + '?' + Date.now(), nom: 'Juge : photo en vert, 3D en magenta' }; aff.mode = 'duo'; } panneau(); scene(); }))
    + (juge ? `<table class="s"><tr><th>Zone</th><th>Écart</th><th>Accord</th><th>Corrigeable</th></tr>${Z}</table><p class="s">Écart en part de l’écart entre les yeux ; + = plus bas sur la photo que sur la 3D.</p>` + I + Rl + '<p class="s">Relief : écart à Sapiens2 après alignement ; indique où regarder, ne mesure pas.</p>'
      + curs('Menton (mm)', m, juge.menton_applique_mm ?? 0, v => { clearTimeout(juge.t); juge.t = setTimeout(essaie(async () => { avis('Menton : ' + v + ' mm…'); const r = await poste('/api/menton/' + url(qui), { mm: +v }); avis(r.texte); juge.menton_applique_mm = +v; await choisir(qui); }), 700); }, -6, 6, .25, ' mm')
      + '<p class="s">Valeur de départ : celle que le juge a validée (photo cachée). La texture suit au prochain calcul.</p>' : '');
}
// banc : chaque sortie 3D rendue sous la caméra d'une photo témoin, puis notée contre elle
let serie = false, ordreAveugle = '', devoile = null;      // devoile : notes montrées sans avoir classé
const aLancer = () => (per?.moteurs_externes || []).filter(m => ['visage', 'splats'].includes(m.categorie) && !m.manque.length && !m.fait);
function tableBanc() {
  const b = per?.banc; if (!b) return '';
  if (b.aveugle && Object.keys(b.aveugle).length > 1 && !b.classement && devoile !== b.dossier) return aveugle(b);
  const u = `/tetes/${url(qui)}/banc/${url(b.dossier)}/planche.jpg`, v = x => x ?? '–', l = r => ['nez', 'bouche', 'visage'].map(k => r.largeurs?.[k] === undefined ? '–' : Math.round((r.largeurs[k] - 1) * 100)).join(' / ');
  const extra = [['identite', 'Identité'], ['face_alignment_pct', '2e juge']].filter(([k]) => b.resultats.some(r => r[k] !== undefined));   // colonnes vides masquées : le panneau est étroit
  const L = b.resultats.map(r => r.echec ? `<tr><td>${E(r.nom)}</td><td colspan="${3 + extra.length}">${E(r.echec)}</td></tr>`
    : `<tr><td>${E(r.nom)}${r.couleur ? '' : ' (forme seule)'}</td><td>${r.global_pct} %</td><td>${l(r)}</td><td>${v(r.structure)}</td>${extra.map(([k]) => `<td>${v(r[k])}</td>`).join('')}</tr>`).join('');
  const mien = b.classement ? '<p class="s">Votre classement à l’aveugle : <b>' + b.classement.map(E).join('</b> › <b>') + '</b></p>' : '';
  return mien + `<p class="s">Témoin : ${E(b.temoin)} · rendu ${E(b.rendu)}</p><table class="s" style="width:100%"><tr><th>Sortie</th><th>Écart</th><th>Largeurs</th><th>Structure</th>${extra.map(([, t]) => `<th>${t}</th>`).join('')}</tr>${L}</table>`
    + '<p class="s">Écart et 2e juge : en part de l’écart entre les yeux, plus petit = mieux. Largeurs nez / bouche / visage : en % de plus ou de moins que la photo, 0 = identique. Structure et identité : plus grand = mieux.<br>L’écart élimine les échecs francs ; sous un point, il ne départage rien : regarder la planche.</p>'
    + bouton('Voir la planche', () => { carte = { url: u + '?' + Date.now(), nom: 'Banc : témoin puis les sorties, de la meilleure à la moins bonne' }; aff.mode = 'duo'; scene(); });
}
// d'abord l'œil, sans noms ni notes : la planche mélangée, puis l'ordre donné par l'utilisateur
function aveugle(b) {
  const u = `/tetes/${url(qui)}/banc/${url(b.dossier)}/aveugle.jpg`, L = Object.keys(b.aveugle);
  return `<p class="s">Témoin : ${E(b.temoin)}. Classez les rendus ${L.join(', ')} du plus ressemblant au moins ressemblant, avant de voir les noms et les notes.</p>`
    + bouton('Voir la planche à l’aveugle', () => { carte = { url: u + '?' + Date.now(), nom: 'Banc à l’aveugle : témoin puis les rendus mélangés' }; aff.mode = 'duo'; scene(); })
    + ctl(`<div class="o"><label for="#ID">Mon ordre</label><input type="text" id="#ID" value="${E(ordreAveugle)}" placeholder="${L.join(' ')}"></div>`, e => e.oninput = () => ordreAveugle = e.value)
    + bouton('Valider mon classement', essaie(async () => { per.banc = await poste('/api/banc_classement/' + url(qui), { ordre: ordreAveugle.toUpperCase().match(/[A-Z]/g) || [] }); ordreAveugle = ''; panneau(); }))
    + bouton('Voir les notes sans classer', () => { devoile = b.dossier; panneau(); });
}
function banc_() {
  const L = ph.filter(p => p.role === 'Contrôle');
  if (!L.length) return '<p class="s">Marque une photo « Contrôle » à l’étape Photos (jamais utilisée pour construire la tête) : chaque sortie y sera comparée.</p>' + tableBanc();
  if (externe && !externe.fini && externe.moteur === 'banc') return `<p class="s">${E(externe.nom)} : banc en cours depuis ${Math.round(externe.secondes / 60)} min.<br>${externe.lignes.slice(-3).map(E).join('<br>')}</p>`;
  const n = aLancer();
  return (n.length ? caseA(`Lancer d’abord ${n.map(m => m.nom).join(', ')}`, serie, v => { serie = v; }) : '')
    + L.map(p => bouton('Banc : comparer les sorties à ' + E(p.nom), essaie(async () => {
      await poste('/api/banc/' + url(qui), { photo: p.chemin, lancer: serie ? n.map(m => m.cle) : [] }); avis('Banc lancé.'); await suisExterne(); }), 'w', !tache.fini || (externe && !externe.fini))).join('') + tableBanc();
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
const branchePeinture = () => { const C = St().calques; C.finTrait(() => { gardeCalques(); panneau(); }); C.avant(() => { if (saute) saute = false; else pousse(); }); C.avantTrait(preTrait); };
async function posePeau(v) {               // sans historique
  if (v === 'calques') { for (const c of St().donnees().maps.calques?.calques || []) await assure(c.src); await St().ouvreCalques(); branchePeinture(); if (St().donnees().maps.calques?.a_refaire) { St().donnees().maps.calques.a_refaire = false; gardeCalques(); } return; }
  if (St().calques.pinceau.outil) St().calques.outil(''); const c = (St().donnees().maps.choix || []).find(x => x.cle === v); if (c) { const u = await assure(v); St().donnees().maps.minis[v] ||= c.chemin; return St().peau(v, { ...c, url: u }); } await St().peau(v);
}
const choixPeau = essaie(async v => { if (v === St().quellePeau()) return; const m = memo(); await posePeau(v); if (!muet) { H.push(m); R_ = []; if (H.length > 60) H.shift(); dernierGeste = ''; menage(); } panneau(); scene(); });
// --- peindre : la texture choisie apparait sous le pinceau ; un calque par texture, cree au premier trait
let sousPinceau = null, saute = false;      // saute : le calque tout neuf et son premier trait s'annulent ensemble
function preTrait() {
  const C = St().calques; if (C.pinceau.outil === 'effacer') return C.liste().length > 0; const L = C.liste(), a = L[C.actif()]; if (a?.src === peinture && !C.estPlein()) return true; const i = L.findLastIndex((c, j) => c.src === peinture && !C.estPlein(j)); if (i >= 0) { C.actif(i); return true; }
  if (!sousPinceau || sousPinceau.cle !== peinture) { avis('La texture arrive, repasse le pinceau dans un instant.'); return false; } pousse(); muet = true; try { C.ajouter(sousPinceau, { mode: 'normal' }); C.masque('rien'); } finally { muet = false; } saute = true; return true;
}
const aPeindre = essaie(async v => { peinture = v; const L = St().calques.liste(), i = L.findLastIndex((c, j) => c.src === v && !St().calques.estPlein(j)); if (i >= 0) St().calques.actif(i); panneau(); sousPinceau = await St().texDe(v, await assure(v)); if (peinture === v) panneau(); });
const debutPeinture = essaie(async () => {
  const v = St().quellePeau(), base = v !== 'calques' && v !== 'albedo' && v !== 'unie' ? v : null, m = memo(); await posePeau('calques'); const C = St().calques;
  muet = true; try { if (base && !C.liste().some(c => c.src === base)) { C.ajouter(await St().texDe(base, await assure(base)), { mode: 'normal' }); gardeCalques(); } } finally { muet = false; } if (v !== 'calques') { H.push(m); R_ = []; }
  if (aff.aspect !== 'plat') { aff.aspect = 'pbr'; aff.mode = 'seul'; } carte = null; C.outil('peindre'); q('app').classList.add('replie'); q('g').scrollTop = 0; peinture = base === 'photo' ? 'brute' : 'photo'; scene(); await aPeindre(peinture);
});
const finPeinture = essaie(async () => { if (!peinture) return; peinture = null; St().calques.outil(''); St().calques.voir(false); St().calques.pinceau.vu = false; if (aff.aspect === 'plat') aff.aspect = 'pbr'; q('app').classList.remove('replie'); panneau(); scene(); await ecritCalques(); if (!St().calques.liste().length) await posePeau('albedo'); panneau(); });
function outils() {
  const C = St().calques, P = C.pinceau, o = (k, t, d) => bouton(`<svg viewBox="0 0 24 24"><path d="${d}"/></svg>${t}`, () => { C.outil(k); outils(); }, 'ou' + (P.outil === k ? ' on' : '')), g = (l, k, a, b) => ctl(`<label for="#ID">${l}<input type="range" id="#ID" min="${a}" max="${b}" value="${P[k]}"></label>`, e => e.oninput = () => P[k] = +e.value);
  q('ou').innerHTML = o('peindre', 'Pinceau', 'M20 4 10 14m-2 0c-3 0-3 4-5 6 4 0 7-1 7-4') + o('effacer', 'Gomme', 'm4 15 9-10 7 6-8 9H7zM9 20h11') + g('Taille', 'taille', 2, 60) + g('Douceur', 'doux', 0, 100) + bouton('Terminé', finPeinture, 'p'); branche();
}
// --- calques : la texture normale dessous, puis une texture par calque
let minCalq, calqSale = false; const NOMS_T = () => Object.fromEntries([['albedo', 'Notre albédo'], ['photo', 'Photo principale'], ...(St().donnees().maps.choix || []).map(c => [c.cle, c.nom])]);
async function ecritCalques() { clearTimeout(minCalq); calqSale = false; await poste('/api/calques/' + url(qui), St().calques.exporte()); if (q('ec')) q('ec').textContent = 'Mélange enregistré.'; }
function gardeCalques() { calqSale = true; clearTimeout(minCalq); if (q('ec')) q('ec').textContent = 'Enregistrement…'; const n = qui; minCalq = setTimeout(essaie(async () => { if (qui === n && libre && St().calques.ouvert()) await ecritCalques(); }), 1500); }
function peintre() {                     // panneau du mode peinture
  const C = St().calques, L = C.liste(), a = C.actif(), T_ = NOMS_T(), P = C.pinceau, c = L[a], fait = f => (...x) => { f(...x); gardeCalques(); }, re = f => fait((...x) => { f(...x); setTimeout(panneau); }), prep = f => () => { if (preTrait()) { muet = false; f(); gardeCalques(); setTimeout(panneau); } };
  return '<h1>Peindre la peau</h1><p class="s">Passe le pinceau sur la tête : la texture choisie apparaît dessous.</p><h2>Texture à peindre</h2><div class="pu">' + Object.keys(T_).map(k => bouton(E(PN[k]?.[0] || T_[k]), () => aPeindre(k), k === peinture ? 'on' : '', enTexture)).join('') + '</div><h2>Remplir une zone d’un coup</h2><div class="pu">' + (St().expr()?.zones ? ZM.map(([z, t]) => bouton(t, prep(() => C.zone(z)), c?.src === peinture && C.aZone(z) ? 'on' : '')).join('') : '') + '</div>' + jauge('Fondu des zones', P.fondu, 12, fait(v => C.fondu(v)), 'fonduC', 0, 40, 1, ' mm')
    + '<h2>Calques</h2>' + (L.length ? L.map((x, i) => `<div class="kq ${i === a ? 'on' : ''}">` + bouton(`<canvas data-p="${x.src}"></canvas><span>${E(PN[x.src]?.[0] || T_[x.src])}<small>${x.mode === 'normal' ? '' : C.MODES[x.mode] + ', '}${x.op} %${x.vu ? '' : ', caché'}</small></span>`, () => { C.actif(i); peinture = x.src; aPeindre(x.src); }, 'nu') + bouton(x.vu ? 'Cacher' : 'Montrer', re(() => C.regle(i, { vu: !x.vu })), '') + '</div>').reverse().join('') : '<p class="s">Aucun pour l’instant : le premier coup de pinceau en crée un.</p>')
    + (c ? jauge('Opacité du calque', c.op, 100, fait(v => C.regle(a, { op: v })), 'op' + c.id, 0, 100, 5, ' %') + liste('Mélange', Object.entries(C.MODES), c.mode, re(v => C.regle(a, { mode: v }))) + (['detail', 'couleur'].includes(c.mode) ? jauge('Taille du détail', C.detail(), 6, fait(v => C.detail(v)), 'det', 1, 40, 1, '') : '') + '<div class="lg">' + bouton('Monter', re(() => C.bouger(a, 1)), 'w', a === L.length - 1) + bouton('Descendre', re(() => C.bouger(a, -1)), 'w', !a) + bouton('Retirer', re(() => C.retirer(a))) + '</div><div class="lg">' + [['tout', 'Tout couvrir'], ['rien', 'Vider'], ['inverser', 'Inverser']].map(([k, t]) => bouton(t, re(() => C.masque(k)))).join('') + '</div>' : '')
    + caseA('Montrer le masque en orange', !!P.vu, v => { P.vu = v; C.voir(v); }) + caseA('Peindre aussi de l’autre côté', P.miroir, v => P.miroir = v) + '<p class="s" id="ec"></p>';
}
const PN = { albedo: ['Peau sans ombres', 'À garder pour rééclairer', 'Notre albédo'], photo: ['Photo directe', 'Avec ses ombres', 'Photo principale'], brute: ['Sans retouches', 'Grain d’origine', 'Albédo brut'], photos: ['Toutes les photos', 'Ombres mélangées', 'Toutes les photos'], freeuv: ['Redessinée', 'Régulière, en partie inventée', 'FreeUV'], avatar: ['Lissée', 'Perd des taches de rousseur', 'Depuis l’avatar'], perso: ['Mon image', 'Fournie par toi', 'Image fournie'], calques: ['Ma peinture', 'Tes calques', 'Mélange de calques'], unie: ['Unie', 'Pour juger la forme', 'Sans texture'] };
const ELTS = { peau: 'Peau', yeux: 'Yeux', cils: 'Cils', sourcils: 'Sourcils', paupiere: 'Bord des paupières' }, CARTES_ = { peau: ['couleur', 'normal', 'roughness', 'specular', 'sss'], yeux: ['couleur'], cils: ['couleur', 'normal', 'roughness'], sourcils: ['couleur', 'normal', 'roughness'], paupiere: ['couleur', 'normal', 'roughness'] }, CNOM = { couleur: 'Couleur', normal: 'Relief', roughness: 'Rugosité', specular: 'Reflets', sss: 'Diffusion sous la peau' };
let elt = 'peau', carteOuv = '';
function matieres_() {                    // les cartes affichees : chacune se remplace (generee, par defaut, image fournie), se melange et se dose
  if (!libre || !St()?.matieres) return ''; const E_ = St().matieres(), M = St().donnees().maps, P = M.perso ||= {}, DF = St().matieresDefaut, pose = essaie(async (c, v) => { pousse(); await St().matieres({ [c]: v }); panneau(); pied(); });
  const envoi = c => ctl('<input type="file" id="#ID" accept="image/png,image/jpeg,image/webp" hidden data-carte="' + c + '">', e => e.onchange = essaie(async () => {
    const f = e.files[0]; if (!f) return; const n = qui, d = await new Promise((ok, non) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = () => non(Error('image illisible')); r.readAsDataURL(f); }), r = await poste('/api/matiere/' + url(n), { carte: c, image: d }); if (qui !== n) return;
    if (c === 'peau.couleur') { const x = (M.choix ||= []).find(m => m.cle === 'perso'); if (x) { x.url = null; delete vign.perso; } else M.choix.push({ cle: 'perso', nom: 'Mon image', url: null }); return choixPeau('perso'); }
    P[c] = r.url; await pose(c, { src: 'perso', op: E_[c]?.op ?? 1 }); }));
  const choisir_ = c => document.querySelector(`input[data-carte="${c}"]`)?.click(), fich = (g, n) => (St().donnees().liste_maps || []).find(x => x.groupe === g)?.fichiers.find(x => x.nom === n)?.url, pv = St().quellePeau();
  const image = c => { const [e, k] = c.split('.'), v = E_[c]; if (v?.src === 'defaut') return null; if (v?.src === 'perso') return P[c]; if (c === 'peau.couleur') return pv === 'photo' ? M.photo : (M.choix || []).find(x => x.cle === pv)?.url || fich('textures', 'albedo.png'); return e === 'peau' ? fich('textures', k + '.png') : fich('cils', e === 'yeux' ? 'coin_fond.png' : e + '_' + k + '.png'); };
  const nomSrc = c => E_[c]?.src === 'defaut' ? 'Par défaut' : E_[c]?.src === 'perso' ? 'Mon image' : c === 'peau.couleur' ? PN[pv]?.[0] || 'Générée' : 'Générée';
  return '<h2>Cartes affichées</h2><p class="s">Touche une carte pour la remplacer, la mélanger ou la doser.</p><div class="pu">' + Object.entries(ELTS).map(([k, t]) => bouton(t, () => { elt = k; carteOuv = ''; panneau(); }, k === elt ? 'on' : '')).join('') + '</div>'
    + CARTES_[elt].map(k => {
      const c = elt + '.' + k, v = { src: 'genere', op: 1, int: 1, gam: 1, sat: 1, ...E_[c] }, col = k === 'couleur', base = c === 'peau.couleur', im = image(c), ouv = carteOuv === c, J = (q, l, d, mi, ma) => jauge(l, Math.round(v[q] * 100), 100, w => { St().matieres({ [c]: { [q]: w / 100 } }); }, 'mat' + c + q, mi, ma, 5, ' %');
      const vg = `<span style="flex:none;width:52px;height:52px;border-radius:8px;background:${im ? `#0f0f12 url('${E(im)}') center/cover` : col ? v.teinte || DF[c] : '#808080'}"></span>`;
      return `<div class="kq ${ouv ? 'on' : ''}">` + bouton(vg + `<span>${CNOM[k]}<small>${E(nomSrc(c))}${E_[c] && v.src !== 'defaut' ? ', modifiée' : ''}</small></span>`, () => { carteOuv = ouv ? '' : c; panneau(); }, 'nu') + bouton('Remplacer', () => choisir_(c), '') + envoi(c) + '</div>'
        + (!ouv ? '' : (base ? '<p class="s">La source se choisit dans les préréglages en haut, ou avec « Remplacer ».</p>' : liste('Source', [['genere', 'Générée'], ['defaut', 'Par défaut'], ...(P[c] ? [['perso', 'Mon image']] : [])], v.src, s => pose(c, { src: s, op: s === 'defaut' ? 1 : v.op })))
          + (v.src === 'defaut' ? '' : J('int', 'Intensité', 100, 0, 200) + (k === 'normal' ? '' : J('gam', 'Gamma', 100, 30, 300)) + (col ? J('sat', 'Saturation', 100, 0, 200) : '') + (base ? '' : J('op', 'Mélange avec la matière par défaut', 100, 0, 100)))
          + (col && !base ? ctl(`<div class="o"><label for="#ID">Teinte par défaut</label><input type="color" id="#ID" value="${v.teinte || DF[c]}"></div>`, e => e.onchange = () => pose(c, { ...v, teinte: e.value })) : '')
          + (E_[c] ? bouton('Remettre cette carte', () => pose(c, null)) : '')); }).join('')
    + (elt === 'yeux' ? '<p class="s">Ici le blanc de l’œil. L’iris se choisit dans Visage, Contour des yeux.</p>' : elt === 'peau' ? '<p class="s">Intensité, gamma et saturation de la couleur s’appliquent aussi au corps.</p>' : '') + (Object.keys(E_).length ? bouton('Remettre toutes les cartes', essaie(async () => { pousse(); await St().matieres(Object.fromEntries(Object.keys(E_).map(k => [k, null]))); panneau(); pied(); })) : '') + '<p class="s">Part aussi dans l’export.</p>';
}
function peauDuCorps() {                  // le corps suit la tete : texture, puis raccord des couleurs sur le cou
  const c = St()?.corps?.(); if (!per?.corps || !c?.present) return per?.corps ? '' : '<h2>Peau du corps</h2><p class="s">Pas encore de corps : choisis-en un dans Générer.</p>';
  const change = essaie(async o => { pousse(); await St().peauCorps(o); panneau(); pied(); }), pc = c.gains ? c.gains.loin.map(g => Math.round(100 * (g - 1))) : null, sg = n => (n > 0 ? '+' : '') + n;
  return '<h2>Peau du corps</h2>' + (c.unie ? liste('Texture', [['detail', 'Détaillée (rougeurs, grain)'], ['unie', 'Unie']], c.peau, v => change({ peau: v })) : '<p class="s">Ce corps est gris, avec la peau au cou seulement. Pour des bras et des jambes texturés : moteur SAM-3D-Body, étape Corps.</p>')
    + (c.accord ? bouton('Raccordé à la tête<small>touche pour enlever</small>', () => change({ accord: 0 }), 'w on') : bouton('Raccorder la peau au cou<small>automatique, sans recalcul</small>', () => change({ accord: 1 })))
    + (c.accord ? liste('Couleur prise sur', [['cou', 'Le cou'], ['visage', 'Le visage']], c.reference, v => change({ reference: v })) + jauge('Force', Math.round(c.accord * 100), 100, w => { St().peauCorps({ accord: Math.max(.05, w / 100) }); }, 'corps', 5, 100, 5, ' %') + `<p class="s">${pc ? `Bras et jambes : rouge ${sg(pc[0])} %, vert ${sg(pc[1])} %, bleu ${sg(pc[2])} %. Part aussi dans l’export.` : 'Raccord impossible : pas assez de peau visible au cou.'}</p>` : '')
    + bouton('Voir le corps entier', () => { aff.mode = 'seul'; carte = null; voir('corps', true); scene(); D('corpsEntier').click(); }) + bouton('Voir la tête', () => { aff.mode = 'seul'; scene(); D('teteSeule').click(); });
}
function peau() {
  if (peinture) return peintre(); const v = St()?.quellePeau?.() || 'albedo', M = St()?.donnees?.()?.maps || {}, x = niv === 'expert', C = M.choix || [], L = ['albedo', ...(M.photo ? ['photo'] : []), ...C.map(c => c.cle), ...(St().calques.liste().length || M.calques ? ['calques'] : []), ...(x ? ['unie'] : [])], ok = k => k === 'calques' ? St().calques.ouvert() : k === 'unie' ? false : M.minis?.[k];
  return `<h1>La peau</h1><h2>Préréglages</h2><p class="s">Choisis la base, puis peins là où une autre te plaît mieux. Chaque carte se règle ensuite en bas.</p><div class="vi">` + L.map(k => { const f = C.find(c => c.cle === k), faire = f && !f.url; return bouton((ok(k) ? `<canvas data-p="${k}"></canvas>` : `<span class="pls">${faire ? '+' : ''}</span>`) + (k === 'albedo' ? '<span class="tag">Conseillé</span>' : '') + `<b>${PN[k][x ? 2 : 0]}</b><small>${faire ? 'À calculer, environ 10 s' : v === k ? 'Affichée' : PN[k][1]}</small>`, () => choixPeau(k), v === k ? 'on' : '', enTexture); }).join('') + '</div>'
    + '<h2>Teint</h2>' + [['rougeur', 'Rougeur', -100], ['bronzage', 'Bronzage', -100], ['duvet', 'Duvet', 0], ['mouille', 'Peau mouillée', 0], ['sueur', 'Gouttes', 0], ['coulures', 'Coulures', 0], ...(['mouille', 'sueur', 'coulures'].some(k => St().teint()[k] > 0) ? [['suivi', 'L’eau suit le relief', 0]] : []), ['grain', 'Grain de peau', 0]].map(([k, l, m]) => jauge(l, Math.round(St().teint()[k] * 100), k === 'grain' ? 50 : k === 'suivi' ? 40 : 0, w => St().teint({ [k]: w / 100 }), 'teint' + k, m, 100, 5, '')).join('') + '<p class="s">Rougeur et bronzage changent aussi le corps et partent dans l’export. Duvet et eau : à l’écran seulement. Pour bien les voir : Affichage, puis Contre-jour.</p>'
    + peauDuCorps() + '<h2>Poils</h2>' + (St().aPoils?.() ? jauge('Densité générale', Math.round((St().poils().densite ?? 1)*100), 100, w => St().poils({densite:w/100}), 'poilsdensite', 0, 200, 5, ' %') + [['visage', 'Visage'], ['bras', 'Bras et cou'], ['jambes', 'Jambes']].map(([k, l]) => jauge(l, Math.round(St().poils()[k] * 100), k === 'jambes' ? 15 : 50, w => St().poils({ [k]: w / 100 }), 'poils' + k, 0, 100, 5, '')).join('') + '<p class="s">De vrais poils, à la couleur des cheveux. La densité générale multiplie les quantités par zone, dans la limite des poils disponibles ; la longueur ne change pas. Même sélection dans l’export Groom Unreal.</p>' : '<p class="s">Les poils arrivent…</p>') + matieres_()
    + (x ? '<h2>Maps utilisées</h2>' + [['normal', 'Relief (normal)'], ['roughness', 'Rugosité'], ['specular', 'Reflets'], ['sss', 'Diffusion sous la peau']].map(([k, t]) => caseA(t, St()?.maps?.(k), e => { pousse(); St().maps(k, e); })).join('') + '<p class="s">La texture et les maps cochées partent dans l’export. Touche une map pour la voir en grand.</p>' + maps() + '<h2>Aperçu immédiat</h2>' + [['brut', 'Rugosité'], ['spec', 'Reflets'], ['sss', 'SSS'], ['relief', 'Relief de peau']].map(([k, l]) => curs(l, mat[k], 50, v => { mat[k] = v; St().matiere({ [k]: v / 50 }); pied(); })).join('') + '<p class="s">Pour juger à l’écran : ces quatre curseurs ne changent pas les fichiers.</p>' : '');
}
const surMesure = { f: ['glb'], u: 'm', e: 1 };
const EXPORTS = { 'Splats': ['Nuage de points affiché, PLY et SPLAT', { f: ['splats_ply', 'splat'], u: 'm' }], Blender: ['GLB en mètres, maps à côté', { f: ['glb'], u: 'm' }], Unreal: ['GLB et USD en centimètres, cheveux Groom', { f: ['glb', 'usda'], u: 'cm' }], MetaHuman: ['Tête et corps séparés, pose en A'], 'Sur mesure': ['Choisir les formats, l’unité, l’échelle', surMesure] };
function liens(L) { const f = q('fi'); if (f) f.innerHTML = L.length ? '<h2>Fichiers, clique pour télécharger</h2>' + L.map(x => `<a href="${E(x.url)}" download="${E(x.nom)}">${E(x.nom)} (${x.mo} Mo)</a>`).join('') : ''; }
const exporte = essaie(async () => {
  if (St().quellePeau() === 'calques') await ecritCalques();
  avis('Export en cours…'); if (choixExp === 'MetaHuman') { const r = await poste('/api/metahuman/' + url(qui), { expression: { ...St().poids() } }); if (!r.ok) throw Error(r.sortie); liens(r.fichiers); return avis('Export prêt.'); }
  const c = EXPORTS[choixExp][1], e = c.e || 1; if (!c.f.length) throw Error('Coche au moins un format.');
  const r = await poste('/api/export/' + url(qui), { formats: c.f, unite: c.u, ...(St().exportCorrection?.(e) || {echelle:[e,e,e]}), peau: St().quellePeau(), maps: ['normal', 'roughness', 'specular', 'sss'].filter(k => St().maps(k)), teint: St().teint(), matieres: St().matieres(), poils: St().poils(), corps_peau: { peau: St().corps().peau, ...St().corps().gains }, splats: splat, expression: Object.fromEntries(Object.entries(St().poids()).filter(([, w]) => w)) });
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
// moteurs choisis des la premiere page : la forme du maillage, puis la tete en splats
const NOTE_SPLATS = { hybride: 'Le mesh et ses splats réunis.', non: 'Tu pourras en ajouter plus tard, sans tout recalculer.', avatar: 'La plus ressemblante avec plusieurs photos. 2 à 4 min de plus.', facelift: 'La meilleure avec une seule photo : côtés et arrière inventés. 1 à 2 min de plus.', sapiens: 'Réunit toutes les photos, fidèle de face et de trois quarts.', sapiens1: 'Une seule photo, vide sur les côtés.', sharp_natif: 'SHARP seul, sans GNM ni Sapiens2. Focale manuelle, EXIF ou hypothèse 35 mm.', match: 'Très rapide, moins ressemblante.' };
const SEUL = () => opt.forme === 'aucune';      // splats seuls : ni maillage, ni GNM, ni Sapiens2
// un ou plusieurs moteurs de splats : le premier coche dans l'ordre conseille est montre d'abord
let multiGeneration = false;
const choisis = () => {
  const L = [...new Set([opt.splats_moteur, ...String(opt.splats_plus || '').split(',')])].filter(k => moteursSplats.some(m => m.cle === k));
  return multiGeneration ? L : L.slice(0,1);
};
function coche(k, v) {
  if (!multiGeneration) { opt.splats_moteur = v ? k : 'non'; opt.splats_plus = ''; panneau(); return; }
  let L = choisis().filter(x => x !== k && !(v && k.startsWith('sapiens') && x.startsWith('sapiens'))); if (v) L.push(k);
  L = moteursSplats.map(m => m.cle).filter(x => L.includes(x)); opt.splats_moteur = L[0] || 'non'; opt.splats_plus = L.slice(1).join(','); panneau();
}
let reglageOuvert = '', derniereForme = 'gnm';
const reglagesCreation = m => { if (m.cle === 'sharp_natif') return ''; const precedent = [...(per?.methodes_splats || []), ...(per?.moteurs_externes || [])].find(x => x.cle === m.cle); const o = reglageOuvert === m.cle, g = opt.splats_reglages?.[m.cle]; return bouton(o ? 'Fermer les réglages' : `Réglages de ${E(m.nom)}`, () => { reglageOuvert = o ? '' : m.cle; panneau(); }, 'reg') + (o ? '<div class="regs">' + reglagesMoteur({ ...m, creation: true, valeurs: { ...m.valeurs, ...(precedent?.valeurs || {}), ...g } }) + (g ? bouton('Valeurs de départ', () => { const { [m.cle]: _, ...r } = opt.splats_reglages; opt.splats_reglages = r; panneau(); }) : '') + '</div>' : ''); };
function moteursCreation() {
  const une = ph.filter(p => p.role.startsWith('Tête')).length === 1, C = choisis(), G = moteursSplats.filter(m => m.pret || C.includes(m.cle)), N = moteursSplats.filter(m => !m.pret && !C.includes(m.cle));
  const ligne = m => {
    const precedent = [...(per?.methodes_splats || []), ...(per?.moteurs_externes || [])].find(x => x.cle === m.cle), actif = C.includes(m.cle);
    const off = SEUL() && !m.seul && (!per || per.seul);
    const texte = NOTE_SPLATS[m.cle] || m.texte;
    return ctl(`<label class="o generation-choix ${actif ? 'selectionne' : ''}" style="display:flex;align-items:flex-start;gap:8px;padding:10px;border:${actif ? '3px solid #68aaff' : '1px solid #666'};border-radius:8px;margin:6px 0;cursor:pointer"><input id="#ID" type="${multiGeneration ? 'checkbox' : 'radio'}" name="splat-generation" ${actif ? 'checked' : ''} ${off ? 'disabled' : ''}><span><b>${E(m.nom)}</b>${precedent?.fait || precedent?.couche ? ' · Créé' : ''}<small>${E(texte)}${off ? ' · Demande un mesh.' : ''}</small></span></label>`, e => e.onchange = () => coche(m.cle,e.checked)) + (actif && !off ? reglagesCreation(m) : '');
  };
  const forme = x => { opt.forme = x; panneau(); };
  const base = [['gnm', 'GNM (conseillé)', 'Forme de Google : la plus fidèle, avec dents et yeux.'], ['p3d', 'Pixel3DMM', 'Forme FLAME, si GNM tombe à côté.']], corps = [['', 'Aucun', 'La tête seule.'], ['sam3d', 'SAM-3D-Body (conseillé)', 'Depuis les photos marquées « Corps ».'], ['gnm', 'GNM Body', 'Depuis les mesures : stature obligatoire.'], ['anny', 'Anny', 'Réglé par des curseurs, squelette complet.']];
  const radio = (groupe, B, v, f) => '<div class="gs">' + B.map(([k, t, n]) => ctl(`<div class="o" style="border:${v === k ? '3px solid #68aaff' : '1px solid #666'};padding:8px;border-radius:8px;margin:6px 0"><input type="radio" name="${groupe}" id="#ID" ${v === k ? 'checked' : ''}><label for="#ID"><b>${t}</b><small>${n}</small></label></div>`, e => e.onchange = () => f(k))).join('') + '</div>';
  const genre = SEUL() ? 'splats' : 'mesh', versGenre = k => { if (k === 'splats') { derniereForme = SEUL() ? derniereForme : opt.forme; return forme('aucune'); } if (SEUL()) opt.forme = derniereForme; panneau(); };
  const mesh = genre !== 'splats', splat_ = genre !== 'mesh';
  const MP = String(opt.mesh_plus || '').split(',').filter(Boolean), plusMesh = m => caseA(`<b>${E(m.nom)}</b><small>${E(m.texte)}${m.pret ? '' : ' À installer.'}</small>`, MP.includes(m.cle), v => { opt.mesh_plus = (v ? [...MP, m.cle] : MP.filter(x => x !== m.cle)).join(','); panneau(); }, !m.pret && !MP.includes(m.cle)) + (MP.includes(m.cle) ? reglagesCreation(m) : '');
  return '<h1>Générer</h1><p class="s">Que veux-tu fabriquer ?</p><div class="seg niv" role="group" aria-label="Sortie">' + [['splats', 'Splats'], ['mesh', 'Mesh']].map(([k, t, off]) => bouton(t, () => versGenre(k), k === genre ? 'on' : '', off).replace('<button ', '<button style="border:' + (k === genre ? '3px solid #68aaff' : '1px solid #666') + '" ')).join('') + '</div>'
    + bouton(multiGeneration ? 'Génération multiple : activée' : 'Génération multiple', () => { const L = choisis(); multiGeneration = !multiGeneration; if (!multiGeneration) { opt.splats_moteur = L[0] || 'non'; opt.splats_plus = ''; } panneau(); }, multiGeneration ? 'on' : '')
    + focalesGeneration()
    + (mesh ? '<h2>Mesh : visage</h2>' + radio('mesh', base, String(opt.forme), forme) + (multiGeneration ? '<h2>Mesh : corps</h2>' + radio('corps', corps, opt.corps ? String(opt.corps_moteur || 'sam3d') : '', k => { opt.corps = !!k; if (k) opt.corps_moteur = k; panneau(); }) : '') + '<h2>Finition</h2>' + liste('Qualité', [['rapide', 'Rapide'], ['equilibre', 'Équilibrée'], ['max', 'Maximale'], ...(qualite() === 'perso' ? [['perso', 'Personnalisée']] : [])], qualite(), v => { Object.assign(opt, QUAL[v]); panneau(); }) + (multiGeneration ? O('groom', 'Cheveux en mèches') : '')
    + (multiGeneration ? `<details ${MP.length || moteursMesh.some(m => m.cle === reglageOuvert) ? 'open' : ''}><summary>Autres sorties de forme</summary><p class="s">Calculées à part, à télécharger : elles ne remplacent pas le mesh de la tête.</p><div class="gs">` + moteursMesh.map(plusMesh).join('') + '</div></details>' : '') : '')
    + (SEUL() ? '<p class="s">Les moteurs sélectionnés seuls. SHARP natif et les moteurs autonomes ne calculent pas le mesh ; les moteurs calés nécessitent une caméra de référence.</p>' : '')
    + (splat_ ? `<h2>Splats</h2><p class="s">${C.length > 1 ? C.length + ' moteurs, calculés l’un après l’autre.' : multiGeneration ? 'Plusieurs moteurs possibles.' : 'Un seul moteur est lancé.'}</p><div class="gs">` + G.map(ligne).join('') + '</div>'
    + (N.length ? `<details><summary>À installer (${N.length})</summary><p class="s">Pas encore utilisables sur ce poste. </p>' + bouton('Ouvrir la liste des moteurs', () => ouvreMoteurs()) + '<p class="s"><div class="gs">` + N.map(m => caseA(`<b>${E(m.nom)}</b><small>${m.genre === 'corps' ? 'Corps entier' : 'Tête'}</small>`, false, () => {}, true)).join('') + '</div></details>' : '') : '')
    + (per && !per.seul && SEUL() ? '<p class="s">Le mesh existant est conservé.</p>' : '');
}
// --- analyse : masques, profondeur, normales... de photos ou de videos, sans creer de tete
const ana = { finesse: 1.2, camera: 'auto', resolutionRbsm: 256, metrique: false, distanceMm: 0, colorise: false, moteurs: ['sam3'], mots: 'person, face, hair', source: 'photos', debut: 0, duree: 5, ips: 6, taille: 1536, brut: false }; let anaListe = [], anaFaites = { faites: [], videos: [] }, anaDe = '';
const nomAna = () => nom.trim().replace(/[^\w\-]/g, '-') || 'libre';
const litAnalyses = essaie(async () => { const n = nomAna(); if (!anaListe.length) anaListe = await api('/api/analyses'); const r = await api('/api/analyses/' + url(n)); if (n !== nomAna()) return; anaFaites = r; anaDe = n; if ([0,10].includes(etape)) { panneau(); scene(); } });
const videoAna = () => anaFaites.videos.find(v => v.chemin === ana.source);
function analysePanneau() {
  if (anaDe !== nomAna()) { anaDe = nomAna(); anaFaites = { faites: [], videos: [] }; litAnalyses(); }
  const S = [...(ph.length ? [['photos', ph.length > 1 ? `Les ${ph.length} photos` : 'La photo']] : []), ...(ph.length > 1 ? ph.map(p => [p.chemin, p.nom]) : []), ...anaFaites.videos.map(v => [v.chemin, 'Vidéo : ' + v.nom])]; if (S.length && !S.some(([k]) => k === ana.source)) ana.source = S[0][0];
  const vid = videoAna(), n = Math.min(300, Math.ceil(ana.duree * ana.ips)), marche = externe && !externe.fini;
  const disponibles = anaListe.filter(m => vid || !m.videoSeule);
  ana.moteurs = ana.moteurs.filter(k => !anaListe.some(m => m.cle === k && m.videoSeule && !vid));
  const nb_ = (l, k, mi, ma, pas) => ctl(`<div class="o"><label for="#ID">${l}</label><input type="number" id="#ID" min="${mi}" max="${ma}" step="${pas}" value="${ana[k]}"></div>`, e => e.onchange = () => { ana[k] = Math.min(ma, Math.max(mi, +e.value || 0)); panneau(); });
  return '<h1>Analyser</h1><p class="s">Masques, profondeur, normales d’une photo ou d’une vidéo. Aucune tête n’est créée.</p>'
    + (S.length ? liste('Source', S.map(([k, t]) => [E(k), E(t)]), E(ana.source), v => { ana.source = v; panneau(); }) : '') + ctl('<input type="file" id="#ID" accept="video/*" hidden data-video>', e => e.onchange = () => { if (e.files[0]) deposeVideo(e.files[0]); }) + bouton('Ajouter une vidéo', () => q('g').querySelector('[data-video]').click())
    + (vid ? '<p class="s">iRBSM et Local iRBSM utilisent la vidéo entière. Place les six repères dans la fenêtre de l’ordinateur qui exécute Atelier puis valide avec Entrée. Les réglages d’images concernent les autres analyses.</p>' : '')
    + (vid ? nb_('Début (s)', 'debut', 0, 36000, .5) + nb_('Durée (s)', 'duree', .5, 600, .5) + nb_('Images par seconde', 'ips', .5, 60, .5) + `<p class="s">${n} image${n > 1 ? 's' : ''} analysée${n > 1 ? 's' : ''}${n === 300 ? ' (300 au plus)' : ''}.</p>` : '')
    + '<div class="gs">' + disponibles.map(m => caseA(`<b>${E(m.nom)}</b><small>${E(m.manque.length ? 'Pas disponible : ' + m.manque.join(' ; ') : m.texte)}</small>`, ana.moteurs.includes(m.cle), v => { ana.moteurs = v ? [...ana.moteurs, m.cle] : ana.moteurs.filter(x => x !== m.cle); panneau(); }, !!m.manque.length)).join('') + '</div>'
    + (vid && ana.moteurs.some(k => ['irbsm', 'lirbsm'].includes(k)) ?
      liste('Résolution de la grille 3D', [128, 256, 384, 512].map(n => [String(n), n + '³']), String(ana.resolutionRbsm), v => ana.resolutionRbsm = +v) : '')
    + (vid && ana.moteurs.includes('lirbsm') ?
      '<h3>Local iRBSM</h3>' + caseA('Échelle métrique (Metrical)', ana.metrique, v => { ana.metrique = v; panneau(); })
      + (ana.metrique ? nb_('Distance entre les mamelons (mm, 0 = estimation)', 'distanceMm', 0, 1000, .1) : '')
      + caseA('Coloriser le maillage (Colorize)', ana.colorise, v => ana.colorise = v) : '')
    + (ana.moteurs.includes('scene') ? liste('Caméra', [['auto', 'Automatique'], ['fixe', 'Fixe (sur pied)'], ['mobile', 'En mouvement (à la main)']], ana.camera, v => ana.camera = v) : '')
    + (ana.moteurs.includes('courbure') ? liste('Taille des détails de courbure', [['0.6', 'Fins (plis, rides)'], ['1.2', 'Moyens'], ['3', 'Larges (formes)']], String(ana.finesse), v => ana.finesse = +v) : '')
    + (ana.moteurs.includes('sam3') ? ctl(`<p class="s" style="margin:8px 0 4px">Objets à chercher, en anglais, séparés par des virgules</p><input type="text" id="#ID" value="${E(ana.mots)}" aria-label="Objets à chercher">`, e => e.oninput = () => ana.mots = e.value) : '')
    + plus(liste('Taille de travail', [['1024', '1024 px'], ['1536', '1536 px'], ['2048', '2048 px'], ['4096', '4096 px']], String(ana.taille), v => ana.taille = +v) + caseA('Garder les données brutes (.npz)', ana.brut, v => ana.brut = v))
    + (marche && externe.moteur === 'analyse' ? `<p class="s etat-ext">${etatExterne()}</p>` + bouton('Arrêter l’analyse', essaie(() => poste('/api/moteur_arreter'))) : bouton('Analyser', faitAnalyse, 'w', !S.length || !ana.moteurs.length || marche || !tache.fini));
}
const faitAnalyse = essaie(async () => {
  const sources = ana.source === 'photos' ? ph.map(p => p.chemin) : [ana.source]; await poste('/api/analyse/' + url(nomAna()), { ...ana, sources, mots: ana.mots.split(',') });
  externe = { fini: false, nom: '_analyse', moteur: 'analyse', secondes: 0, lignes: [] }; panneau(); await suisExterne();
});
const deposeVideo = essaie(async f => { if (!nom.trim()) nom = 'tete-' + new Date().toISOString().slice(0, 16).replace(/\D/g, ''); avis('Je copie la vidéo…'); const v = await api(`/api/depot_video/${url(nomAna())}/${url(f.name)}`, { method: 'POST', body: f }); ana.source = v.chemin; avis('Vidéo ajoutée : prends-y des images, elles servent de photos.'); await litAnalyses(); if (q('grille').hidden === false) grille(); });
function analyseResultats() {
  const F = anaDe === nomAna() ? anaFaites.faites : []; if (!F.length) return '';
  const une = a => '<div class="gr large">' + a.sorties.map(s => { const u = `/analyses/${url(anaDe)}/${a.id}/`, t = E(anaListe.find(m => m.cle === s.moteur)?.nom || s.moteur); const points = s.reperes ? `<a href="${u + url(s.reperes)}" target="_blank"><img src="${u + url(s.reperes)}" alt="Six repères anatomiques" loading="lazy"></a><small>1 Fourchette sternale · 2 Nombril · 3–4 Mamelons · 5–6 Coracoïdes (gauche puis droite du sujet)</small>` : ''; if (s.maillage) return `<div>${points}<p>${t}</p><small>${E(s.source)}<br>${E(s.info)}</small><a class="dl" href="${u + url(s.donnees[0])}" download>Télécharger le maillage .ply</a></div>`; return s.erreur ? `<div>${points}<p>${t}</p><small>${E(s.source)} : impossible. ${E(s.erreur)}</small></div>` : `<div>${s.video ? `<video src="${u + url(s.fichier)}" controls loop muted playsinline preload="metadata"></video>` : `<a href="${u + url(s.fichier)}" target="_blank"><img src="${u + url(s.fichier)}" alt="${t}" loading="lazy"></a>`}<p>${t}</p><small>${E(s.source)}<br>${E(s.info)}</small>${s.donnees.map(d => `<a class="dl" href="${u + url(d)}" download>${E(d.split('.').pop() === 'csv' ? 'Tableau .csv' : d.split('.').pop() === 'npz' ? 'Données .npz' : 'Image détourée .png')}</a>`).join('')}</div>`; }).join('') + '</div>';
  const q_ = a => new Date(a.date * 1000).toLocaleString('fr-FR', { dateStyle: 'short', timeStyle: 'short' });
  return `<h2>Analyse du ${q_(F[0])}</h2>` + une(F[0]) + F.slice(1).map(a => `<details><summary>Analyse du ${q_(a)}</summary>${une(a)}</details>`).join('');
}
// --- ce qui est deja calcule : pendant la creation, apres un arret ou un echec
let deja = null, inacheve = '';
const litDeja = essaie(async n => { const r = await api('/api/deja/' + url(n)); if (nom !== n) return; const c = JSON.stringify(r) !== JSON.stringify(deja); deja = r; if (c && q('grille').hidden === false) { grille(); if (!occupe()) panneau(); } });
const dejaVu = () => deja?.images.length && (!per || occupe()) ? `<h2>Déjà calculé</h2>${deja.images.map(x => `<figure class="dej"><a href="${E(x.url)}" target="_blank"><img src="${E(x.url)}" alt="${E(x.nom)}"></a><figcaption>${E(x.nom)}</figcaption></figure>`).join('')}` : '';
const reprendre = () => !per && deja?.pret_splats && !occupe() ? '<h2>Calcul arrêté</h2><p class="s">La caméra et les cartes Sapiens2 sont gardées : elles ne seront pas refaites.</p>' + bouton(`Finir seulement les splats<small>${E(choisis().filter(k => k !== 'hybride').map(k => moteursSplats.find(m => m.cle === k)?.nom || k).join(', ') || 'Sapiens2')}, sans mesh</small>`, () => { opt.forme = 'aucune'; if (!choisis().length) coche('sapiens', true); coche('hybride', false); lance(); }, 'w', !tache.fini || !ph.length) + (ph.length ? '' : '<p class="s">Photos introuvables : dépose-les à nouveau, avec les mêmes noms.</p>') : '';
function workflowsPhotos() {
  const off = !ph.some(p => p.role.startsWith('Tête')) || !nom.trim() || !!outil || !tache.fini || !!(externe && !externe.fini);
  const lanceWorkflow = (forme, moteur) => {
    multiGeneration = false;
    opt.forme = forme; opt.splats_moteur = moteur; opt.splats_plus = ''; opt.splats_reglages = {};
    if (forme !== 'aucune') Object.assign(opt, QUAL.equilibre);
    va(7); lance();
  };
  return '<h2>Workflows en un clic</h2><p class="s">Lance directement un moteur avec les focales des photos et les réglages de caméra actuels.</p>'
    + bouton('SHARP natif<small>Splats seuls, sans recalage ni mesh</small>', () => lanceWorkflow('aucune','sharp_natif'), 'w', off || !moteursSplats.find(m => m.cle === 'sharp_natif')?.pret)
    + bouton('Mesh GNM<small>Visage texturé, qualité équilibrée</small>', () => lanceWorkflow('gnm','non'), 'w', off)
    + bouton('Mesh Pixel3DMM<small>Visage texturé, qualité équilibrée</small>', () => lanceWorkflow('p3d','non'), 'w', off);
}
let echelleLiee = false;
function echellesCorrection() {
  if (!libre || per?.seul || !St()?.echelleCorrection) return '';
  const v = St().echelleCorrection();
  const applique = (k, n) => {
    const a = St().echelleCorrection(); a[k] = n;
    aff.mode = 'seul'; aff.div = null; St().echelleCorrection(echelleLiee ? [n,n,n] : a); scene();
  };
  return '<h2>Échelle de la tête</h2><p class="s">Axes locaux, pivot au centre du crâne, sur le plan médian de la tête. Le centre reste fixe ; toutes les couches suivent, sans recalcul. L’échelle figure dans l’export standard.</p>'
    + caseA('Lier X, Y et Z', echelleLiee, x => { echelleLiee = x; panneau(); })
    + ['X · largeur','Y · hauteur','Z · profondeur'].map((l,k) => ctl(`<div class="o"><label for="#ID">${l}</label><input id="#ID" type="number" min="0.5" max="1.5" step="0.01" value="${v[k].toFixed(3)}"></div>`,e => e.onchange = () => { const n = Number(e.value); if (Number.isFinite(n)) applique(k,Math.max(.5,Math.min(1.5,n))); panneau(); })).join('')
    + bouton('Réinitialiser X, Y, Z', () => { aff.mode = 'seul'; aff.div = null; St().echelleCorrection([1,1,1]); panneau(); scene(); });
}
const PANNEAUX = [
  () => `<h1>${per ? E(qui) : 'Nouvelle personne'}</h1><p class="s">${per ? 'Ajoute ou retire des photos, puis recalcule.' : 'Dépose tes photos, le reste est automatique.'}</p>`
    + (per ? '' : ctl(`<input type="text" id="#ID" placeholder="Nom" value="${E(nom)}" aria-label="Nom" style="margin-bottom:12px">`, e => e.oninput = () => { nom = e.value; pied(); }))
    + ctl('<div class="z" id="#ID">Déposer des photos ou une vidéo<br>ou cliquer pour choisir</div>', depose)
    + (ph.length > 1 ? caseA('Cacher l’arrière-plan de toutes les photos', ph.every(p => p.sans_fond), v => versionne(ph, { sans_fond: v }), !!outil) : '')
    + reprendre() + workflowsPhotos()
    + (SEUL() ? '' : plus(OL('couleur_photos', 'Couleur des photos', [['non', 'Inchangée'], ['peau', 'Peau harmonisée'], ['hvd', 'Blanc auto'], ['hvd+peau', 'Blanc auto + peau']])
      + ctl(`<p class="s" style="margin:12px 0 4px">Chemins sur le disque, un par ligne</p><textarea id="#ID" rows="3" aria-label="Chemins de photos">${E(chemins)}</textarea>`, e => e.oninput = () => chemins = e.value)
      + bouton('Ajouter ces chemins', essaie(async () => { const L = await poste('/api/chemins', { texte: chemins }); chemins = ''; range(L); }))
      + '<p class="s" style="margin-top:12px">Focale : en mm, comme sur l’objectif. Choisis le capteur, la valeur est convertie en plein format.</p>')),
  () => { if (!libre) return '<h1>Visage</h1><p class="s">Chargement de la 3D…</p>'; const M = St().expr()?.morphs.some(m => m.nom.startsWith('mix ')); if (!M) return '<h1>Visage</h1>' + sapiens() + '<h2>Yeux</h2>' + CC('cils', 'Cils') + CC('sourcils', 'Sourcils') + iris() + express() + calcul(OL('forme', 'Moteur', [['gnm', 'GNM (conseillé)'], ['p3d', 'Pixel3DMM']]) + O('visage_contour', 'Front, joues et menton sur les contours') + O('menton', 'Hauteur du menton (juge)') + O('nez_forme', 'Nez calé sur les photos') + O('nez_dos', 'Dos du nez lu sur un profil') + O('paupieres', 'Contour des yeux calé') + O('levres_forme', 'Lèvres calées') + O('levres', 'Lèvres réalistes'))
    + plus(curs('Relief', opt.relief, 1, v => { opt.relief = v; pied(); }, 0, 2, .1) + O('mediane', 'Médiane (3 photos ou plus)') + O('cils', 'Fabriquer les cils') + O('sourcils', 'Fabriquer les sourcils') + O('humide', 'Fabriquer le bord humide') + O('cornee', 'Fabriquer le reflet'));
    return niveaux() + comparaison() + visageZone() + (niv === 'expert' ? visageExpert() : '') + express() + (niv === 'expert' ? verifier() + calcul(OL('forme', 'Moteur', [['gnm', 'GNM (conseillé)'], ['p3d', 'Pixel3DMM']]) + O('visage_contour', 'Front, joues et menton sur les contours') + O('menton', 'Hauteur du menton (juge)') + O('nez_forme', 'Nez calé sur les photos') + O('nez_dos', 'Dos du nez lu sur un profil') + O('paupieres', 'Contour des yeux calé') + O('levres_forme', 'Lèvres calées') + O('levres', 'Lèvres réalistes'))
    + plus(curs('Relief', opt.relief, 1, v => { opt.relief = v; pied(); }, 0, 2, .1) + O('mediane', 'Médiane (3 photos ou plus)') + O('cils', 'Fabriquer les cils') + O('sourcils', 'Fabriquer les sourcils') + O('humide', 'Fabriquer le bord humide') + O('cornee', 'Fabriquer le reflet')) : ''); },
  () => !libre ? '<h1>La peau</h1><p class="s">Chargement de la 3D…</p>' : peinture ? peintre() : niveaux() + peau() + (niv === 'expert' ? calcul(OL('texture', 'Texture', [['1024', '1K'], ['2048', '2K'], ['4096', '4K'], ['8192', '8K'], ['16384', '16K'], ['auto', 'Auto']]) + O('peau', 'Peau détaillée') + O('sr_photos', 'Super-résolution') + OC('temperature', 'Température', 6500, 3000, 10000, 100) + OC('saturation', 'Saturation', 1, 0, 2, .05) + OC('exposition', 'Exposition', 0, -2, 2, .1))
    + plus(OC('teinte', 'Teinte', 0, -100, 100, 5) + OC('gamma', 'Gamma', 1, .5, 2, .05) + OC('dominante', 'Dominante', 0, 0, 1, .05) + curs('Kandinsky', opt.kandinsky, 0, v => { opt.kandinsky = v; pied(); }, 0, 1, .05) + O('freeuv', 'Compléter les zones non vues')) : ''),
  () => cheveux(),
  () => niveaux() + '<h1>Corps</h1><p class="s">À partir des photos marquées « Corps ».</p>' + (per?.corps ? bouton('Voir le corps entier', () => { aff.mode = 'seul'; carte = null; voir('corps', true); scene(); D('corpsEntier').click(); }) + bouton('Voir la tête', () => { aff.mode = 'seul'; scene(); D('teteSeule').click(); }) : '<p>Pas encore de corps pour cette personne.</p>')
    + calcul(O('corps', 'Fabriquer le corps') + liste('Moteur', [['sam3d', 'SAM-3D-Body (photos)'], ['gnm', 'GNM Body (mesures)'], ['anny', 'Anny (curseurs)']], String(opt.corps_moteur), v => { opt.corps_moteur = v; pied(); panneau(); }) + O('corps_echelle', 'Taille du corps calée sur les photos')) + '<p class="s" style="margin-top:14px">SAM-3D-Body : proportions approximatives, sous-couche grise sous les habits. GNM Body (préversion) : corps gris uni ajusté sur les mesures ci-dessous (stature obligatoire), sans photo ni habits. Anny : corps gris uni réglé par les curseurs ; la stature saisie ci-dessous, si elle existe, l’emporte sur le curseur « Taille ». Pour ces deux corps, la proportion tête-corps vient des photos en pied si un corps SAM-3D-Body a déjà été fabriqué avec, sinon du modèle ; la hauteur affichée peut donc différer de la stature.</p>' + (opt.corps_moteur === 'anny' ? curseursAnny() : '') + mesuresPersonne(),
  () => '<h1>Export</h1><p class="s">Pour quel logiciel ?</p>' + Object.entries(EXPORTS).filter(([k]) => k !== 'Splats' || faits().length).map(([k, [t]]) => bouton(`${k}<small>${t}</small>`, () => { choixExp = k; panneau(); }, 'c1' + (k === choixExp ? ' on' : ''))).join('')
    + (choixExp === 'Sur mesure' ? '<h2>Formats</h2>' + ['obj', 'ply', 'glb', 'usda', 'splats_ply', 'splat'].map(f => caseA(f.toUpperCase().replace('_', ' '), surMesure.f.includes(f), v => surMesure.f = v ? [...surMesure.f, f] : surMesure.f.filter(x => x !== f), f.startsWith('splat') && !per?.splats)).join('') + liste('Unité', [['m', 'Mètres'], ['cm', 'Centimètres']], surMesure.u, v => surMesure.u = v) + curs('Échelle', surMesure.e, 1, v => surMesure.e = v, .1, 3, .05) : '') + '<div id="fi"></div>',
  () => conversion(),
  () => moteursCreation(), () => splats(), () => mixMesh(), () => analysePanneau()];
function pied() {
  const n = modifs(), ici = occupe(), occ = !tache.fini; let h; entete();
  if (etape === 10 && !ici) { q('a').innerHTML = ''; return; }
  if (per?.seul && !ici && etape && etape !== 7) { const f = faits().find(m => m.cle === splat), K = St()?.donnees?.()?.couches || [], u = (K.find(c => f && c.nom === f.couche && c.ply) || K[0])?.ply; q('a').innerHTML = u ? bouton('Télécharger les splats<small>fichier .ply</small>', () => { const a = document.createElement('a'); a.href = u; a.download = qui + '_splats.ply'; a.click(); }, 'p', !libre) : ''; branche(); return; }
  if (per && !ici && etape && etape !== 7 && aff.aspect === 'avatar') { const m = faits().find(m => m.cle === splat); q('a').innerHTML = m ? bouton('Exporter les splats ' + m.nom, essaie(async () => { choixExp = 'Splats'; try { await exporte(); } finally { choixExp = 'Blender'; } }), 'p', !libre) : ''; branche(); return; }
  if (peinture) { q('a').innerHTML = ''; return; }
  if (ici) h = 'Tu peux regarder une autre personne pendant le calcul.' + bouton('Arrêter', essaie(() => poste('/api/arreter')));
  else if (etape === 0 && !ici && per) h = bouton('Choisir quoi générer', () => va(7), 'p', occ || !!outil);
  else if (!per) { const t = ph.filter(p => p.role.startsWith('Tête')).length; h = `<b>${t} photo${t > 1 ? 's' : ''} pour la tête.</b> Tu pourras tout retoucher ensuite.` + (!t && videos().length ? bouton('Prendre les meilleures images de la vidéo', essaie(() => meilleures(videos()[0])), 'p', !!outil || occ) : (etape === 7 ? bouton(SEUL() ? 'Générer les splats sélectionnés' : 'Générer le mesh', lance, 'p', !t || occ || !!outil || !!(externe && !externe.fini) || (SEUL() && !choisis().length)) : bouton('Choisir quoi générer', () => va(7), 'p', !t || !!outil))); }
  else if (etape === 7) h = bouton(SEUL() ? 'Générer les splats sélectionnés' : 'Générer le mesh', lance, 'p', occ || !!outil || !!(externe && !externe.fini) || (SEUL() && !choisis().length)) + (SEUL() && !choisis().length ? '<p class="s">Choisis un moteur de splats.</p>' : '');
  else if (etape === 6) h = '<b>Contenu :</b> GLB avec squelette, OBJ et texture.' + bouton('Convertir', convertit, 'p', occ || !libre || !per.anny_pret);
  else if (etape === 5) { const mh = choixExp === 'MetaHuman'; h = `<b>Contenu :</b> ${choixExp === 'Splats' ? 'splats ' + (faits().find(m => m.cle === splat)?.nom || '') + ', sans maillage' : 'tête'}${choixExp === 'Splats' ? '' : mh ? ' et corps' : ', maps'}${choixExp === 'Unreal' && per.cheveux ? ', cheveux' : ''}.` + (mh && !per.corps ? ' Il faut d’abord un corps (Générer).' : '') + bouton(choixExp === 'Sur mesure' ? 'Exporter' : choixExp === 'Splats' ? 'Exporter les splats' : 'Exporter pour ' + choixExp, exporte, 'p', mh && !per.corps || !libre); }
  else h = n ? `<b>${n} changement${n > 1 ? 's' : ''} en attente.</b>` + bouton(SEUL() ? 'Recalculer les splats sélectionnés' : 'Recalculer le mesh', lance, 'p', occ) + bouton('Annuler les changements', () => { opt = structuredClone(opt0); ph = structuredClone(per.photos); panneau(); scene(); })
    : (etape === 2 ? bouton('Peindre sur la tête', debutPeinture, 'p', !libre || enTexture) : '<b>À jour.</b> Aucun calcul en attente.') + (etape === 2 && Object.values(mat).some(v => v !== 50) ? bouton('Remettre l’aperçu', () => { mat = { ...MAT0 }; St().matiere({ brut: 1, spec: 1, sss: 1, relief: 1 }); panneau(); }) : '');
  q('a').classList.toggle('calme', !!per && !ici && !n && ![2, 5, 7].includes(etape) && !occ); q('a').innerHTML = h + (occ && !ici ? `<p class="s" style="margin:8px 0 0">Calcul en cours : ${E(tache.nom)}</p>` : ''); branche();
}
function panneau() {
  const g = q('g'), y = g.scrollTop, ici = occupe();
  q('nav').innerHTML = sections().map(([x, S]) => { const on = S.includes(etape), j = on ? etape : S[0]; return `<button data-j="${j}" ${j && (!per && ![7,10].includes(j) || ici) ? 'disabled' : ''} class="${on ? 'on' : ''}" ${on ? 'aria-current="step"' : ''}>${x}</button>`; }).join(''); q('nav').onclick = e => { const j = e.target.dataset.j; if (j != null) va(+j); };
  if (ici) {
    const r = rang(), s = tache.secondes || 0;
    g.innerHTML = `<h1>Création en cours</h1><p class="s">${Math.floor(s / 60)} min ${s % 60} s. ${SEUL() ? (jalons().length < 3 ? 'Moteur autonome, durée selon le modèle.' : 'Compte 3 à 6 minutes, sans mesh ni textures.') : 'Compte 10 à 20 minutes, cheveux compris.'}</p><div class="bar"><div style="width:${Math.round(100 * (r + .5) / jalons().length)}%"></div></div><ol>${jalons().map(([t], i) => `<li class="${i < r ? 'ok' : i === r ? 'en' : 'no'}">${t}</li>`).join('')}</ol><p class="s">${E((log.filter(l => l.trim()).at(-1) || '').slice(0, 160))}</p>`;
  } else {
    const ouverts = Object.fromEntries([...g.querySelectorAll('details')].map(d => [d.firstElementChild.textContent, d.open]));
    const pos = [...g.querySelectorAll('.vi,.pu')].map(x => x.scrollLeft); g.innerHTML = sousOnglets() + choixObjet() + (per && ![0, 6, 7, 8, 10].includes(etape) && aff.aspect === 'avatar' ? splats() : PANNEAUX[etape]() + (per && !per.seul && etape === 1 ? bouton('SHARP posé sur la tête', () => { methode = 'sharp'; plie = false; objet('splats'); }) : '') + (per && etape === 1 ? echellesCorrection() + plus(banc_(), 'Banc de comparaison') : '') + (per && CATEGORIE[etape] ? blocMoteurs(...CATEGORIE[etape]) : '')); g.querySelectorAll('.vi,.pu').forEach((x, i) => { x.scrollLeft = pos[i] || 0; const o = x.querySelector('.on'); if (o && x.classList.contains('pu') && x.scrollWidth > x.clientWidth) x.scrollLeft = o.offsetLeft - x.offsetLeft - 60; }); g.querySelectorAll('details').forEach(d => { const o = ouverts[d.firstElementChild.textContent]; if (o !== undefined) d.open = o; }); branche();
    if (etape === 5 && per) api('/api/fichiers/' + url(qui)).then(liens).catch(() => {});
  }
  if (ici) { g.insertAdjacentHTML('beforeend', bouton('Voir le journal', () => ouvreJournal())); branche(); }
  legende(); pied(); if (q('dmo').open) dessineMoteurs(); g.scrollTop = y; if (!ici && libre) vignettes();
}
function va(j) {
  fermeAff(); if (peinture) finPeinture(); if (aff.aspect === 'avatar') aff.aspect = 'pbr'; q('app').classList.remove('replie'); q('avis').hidden = true; if (j === 5) aff.mode = 'seul'; if (j !== etape) { q('g').innerHTML = ''; carte = null; }
  if (j !== 1 && aff.aspect === 'cmp') aff.aspect = 'pbr';
  if (j !== 2) { if (aff.aspect === 'plat') aff.aspect = 'pbr'; if (libre && St().calques.pinceau.outil) St().calques.outil(''); }
  if (per?.seul && j) { if (![2, 6, 7, 8, 10].includes(j)) j = 1; aff.aspect = 'avatar'; aff.mode = 'seul'; }
  if (j === 8) { aff.aspect = 'avatar'; aff.mode = 'seul'; if (per && !faits().some(m => m.cle === splat)) splat = faits()[0]?.cle || splat; }
  etape = j; if ([0,10].includes(j) && anaDe !== nomAna()) { anaDe = nomAna(); anaFaites = { faites: [], videos: [] }; litAnalyses(); } q('g').scrollTop = 0; history.replaceState(null, '', `#${url(qui)}/${j + 1}`); panneau(); scene();
}
async function personnes() { const [L, I] = await Promise.all([api('/api/personnes'), api('/api/personnes?inachevees=1').catch(() => [])]); q('qui').innerHTML = `<option value="${NEUF}">Nouvelle personne</option>` + L.map(n => `<option>${E(n)}</option>`).join('') + (I.length ? '<optgroup label="Inachevées">' + I.map(n => `<option value="~${E(n)}">${E(n)}</option>`).join('') + '</optgroup>' : ''); q('qui').value = L.includes(qui) ? qui : NEUF; return L; }
function brancheTete() {                   // a refaire a chaque ouverture de la 3D
  St().surLoupe(cadrePhoto);
  St().zones?.regle({ choix: z => { zone = z; q('app').classList.remove('replie'); q('g').scrollTop = 0; panneau(); scene(); }, passe: (z, x, y) => { const b = q('bulle'); b.hidden = !z; if (!z) return; const f = q('s3').getBoundingClientRect(), m = q('z').getBoundingClientRect(); b.textContent = ZM.find(k => k[0] === z)[1]; b.style.left = f.left - m.left + x + 'px'; b.style.top = f.top - m.top + y + 'px'; } });
}
async function choisir(n) {
  const reste = n.startsWith('~') ? n.slice(1) : ''; if (reste) n = NEUF; deja = null;
  qui = n; q('qui').value = n; anaDe = ''; carte = null; derniereForme = 'gnm'; multiGeneration = false; splat = 'avatar'; methode = 'avatar'; juge = null; if (choixExp === 'Splats') choixExp = 'Blender'; mat = { ...MAT0 }; aff = { mode: 'seul', aspect: 'pbr', vue: 0 }; H = []; R_ = []; peinture = null; auto_ = null; q('tir').hidden = true; q('app').classList.remove('replie'); vuePosee = ''; champ = 30; q('pop').style.display = 'none';
  if (n === NEUF) { per = null; nom = reste || (!tache.fini ? tache.nom : ''); ph = []; opt = structuredClone(defaut); opt0 = structuredClone(defaut); if (nom) { const r = await api('/api/inachevee/' + url(nom)).catch(() => null); if (r) { ph = r.photos; opt = { ...opt, ...r.options }; deja = r; } if (reste) q('qui').value = '~' + reste; } libre = false; essaiOuvre++; q('s3').src = 'about:blank'; va(0); return; }
  const p = await api('/api/personne/' + url(n)); if (qui !== n) return; per = p; nom = n; ph = structuredClone(p.photos); opt = structuredClone(p.options); opt0 = structuredClone(p.options); ph0 = signe(ph); va(etape);
  if (occupe()) return; const ok = await ouvre(n); if (qui !== n) return; if (!ok) { const m = St()?.echec?.(); if (m) va(0); avis(m || 'La vue 3D ne répond pas.'); return; }
  if (per.seul && !faits().some(m => m.cle === splat)) { splat = faits()[0]?.cle || splat; methode = splat; }
  aff.vue = Math.max(0, St().donnees().vues.findIndex(v => v.principale)); brancheTete(); panneau(); scene();
}
q('qui').onchange = essaie(e => { if (!etape && e.target.value !== NEUF && e.target.value[0] !== '~') etape = 7; return choisir(e.target.value); });
agrandisseurs = await api('/api/agrandir');
const moteursSplats = await api('/api/moteurs_splats'), moteursMesh = await api('/api/moteurs_mesh'), defaut = await api('/api/defaut'), toutes = await personnes(), h = decodeURIComponent(location.hash.slice(1)).split('/');
tache = await api('/api/etat'); log = tache.lignes; etape = Math.min(ETAPES.length - 1, Math.max(0, (+h[1] || 8) - 1));
if (!tache.fini) suivre();
q('poi').onclick = () => q('app').classList.toggle('replie');
window.atelier = { etat: () => ({ niv, zone, peinture, hist: [H.length, R_.length], qui, nom, etape, aff, libre, opt, modifs: modifs(), tache }) };
await essaie(choisir)(toutes.includes(h[0]) ? h[0] : NEUF);
