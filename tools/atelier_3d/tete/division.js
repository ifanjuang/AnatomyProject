// Vue divisee : deux sorties cote a cote ou l'une sur l'autre, meme camera. Un cote montre le maillage (la scene du studio, avec ses
// lumieres, son propre style et ses propres couches) ou un nuage de points. « meme » : les deux occupent toute la vue et une ligne les partage. Chaque nuage affiche passe dans sa propre scene avec son propre tri : Spark melange sinon tous les
// nuages visibles d'une scene. En sortant, tout revient sous la tete.
import * as THREE from 'three';
import { SparkRenderer } from '@sparkjsdev/spark';

export function faireDivision({ renderer, scene, camera, tete, couches, spark, copie, habille }) {
  const hotes = [null, null]; let etat = null, cle = '';
  const hote = i => hotes[i] ||= (() => { const s = new THREE.Scene(), g = new THREE.Group(); g.matrixAutoUpdate = false; s.add(g); s.add(new SparkRenderer({ renderer })); const cible = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, colorSpace: THREE.SRGBColorSpace, samples: 4 }); cible.isXRRenderTarget = true; return { s, g, cible }; })();
  const cams = [0, 1].map(() => new THREE.PerspectiveCamera()), taille = new THREE.Vector2();
  function range() { for (const h of hotes) if (h) for (const m of [...h.g.children]) { h.g.remove(m); if (Object.values(couches()).includes(m)) { tete.add(m); m.visible = false; } } }
  // o : null, ou { sens: 'v' | 'h', meme, part: 0 a 1, cotes: [{ nuages: noms ou null pour le maillage, rendu, aretes, montre: {couche: visible} }] x 2 }
  function regle(o) {
    if (etat && o) etat.part = o.part; const k = JSON.stringify(o && { ...o, part: 0 }); if (k === cle) return; cle = k; range(); etat = null; if (!o) return;
    const c = couches(), N = o.cotes.map(x => x.nuages), pareils = N[0] && JSON.stringify(N[0]) === JSON.stringify(N[1]);
    N.forEach((L, i) => { if (L && !(i && pareils)) for (const n of L) if (c[n]) { tete.remove(c[n]); hote(i).g.add(c[n]); } });
    etat = { ...o, qui: N.map((L, i) => !L ? -1 : i && pareils ? 0 : i) };
  }
  function dessine() {
    if (!etat) return false; renderer.getSize(taille); const v = etat.sens === 'v', L = taille.x, H = taille.y, w = v ? L / 2 : L, h = v ? H : H / 2, r = renderer.getPixelRatio();
    tete.updateMatrixWorld(true); renderer.setScissorTest(true);
    etat.qui.forEach((n, i) => {
      // le cadrage de la vue entiere est garde : une moitie etroite recule au lieu de couper le visage
      const p = etat.part, bx = v && i ? L * p : 0, by = !v && !i ? H * (1 - p) : 0, bw = v ? L * (i ? 1 - p : p) : L, bh = v ? H : H * (i ? 1 - p : p);
      const x = etat.meme || !v ? 0 : i * w, y = etat.meme || v ? 0 : (1 - i) * h, a = etat.meme ? camera.aspect : w / h, c = cams[i], lw = etat.meme ? L : w, lh = etat.meme ? H : h, t = etat.meme ? Math.tan(camera.fov * Math.PI / 360) : Math.tan(camera.fov * Math.PI / 360) * Math.max(1, Math.min(camera.aspect, .85) / a);
      c.near = camera.near; c.far = camera.far; c.aspect = a; c.fov = Math.atan(t) * 360 / Math.PI; c.updateProjectionMatrix(); camera.matrixWorld.decompose(c.position, c.quaternion, c.scale); c.updateMatrixWorld(true);
      renderer.setViewport(x, y, lw, lh); if (etat.meme) renderer.setScissor(bx, by, bw, bh); else renderer.setScissor(x, y, w, h);
      if (n < 0) { const fini = habille(etat.cotes[i]); spark.visible = false; try { renderer.render(scene, c); } finally { spark.visible = true; fini(); } return; }
      const q = hote(n), W = Math.max(1, Math.round(lw * r)), h_ = Math.max(1, Math.round(lh * r)), ton = renderer.toneMapping; if (q.cible.width !== W || q.cible.height !== h_) q.cible.setSize(W, h_);
      q.g.matrix.copy(tete.matrixWorld); q.g.matrixWorldNeedsUpdate = true; for (const m of q.g.children) m.visible = true;
      renderer.toneMapping = THREE.NoToneMapping; renderer.setRenderTarget(q.cible); renderer.clear(); renderer.render(q.s, c); renderer.setRenderTarget(null); renderer.toneMapping = ton; copie(q.cible.texture);
    });
    renderer.setScissorTest(false); renderer.setViewport(0, 0, L, H); return true;
  }
  return { regle, dessine, actif: () => !!etat };
}
