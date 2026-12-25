// Vue divisee : deux sorties cote a cote ou l'une sur l'autre, meme camera. Un cote montre le maillage (la scene du studio, avec ses
// lumieres) ou un nuage de points. Chaque nuage affiche passe dans sa propre scene avec son propre tri : Spark melange sinon tous les
// nuages visibles d'une scene. En sortant, tout revient sous la tete.
import * as THREE from 'three';
import { SparkRenderer } from '@sparkjsdev/spark';

export function faireDivision({ renderer, scene, camera, tete, couches, spark, copie }) {
  const hotes = [null, null]; let etat = null, cle = '';
  const hote = i => hotes[i] ||= (() => { const s = new THREE.Scene(), g = new THREE.Group(); g.matrixAutoUpdate = false; s.add(g); s.add(new SparkRenderer({ renderer })); const cible = new THREE.WebGLRenderTarget(1, 1, { type: THREE.HalfFloatType, colorSpace: THREE.SRGBColorSpace, samples: 4 }); cible.isXRRenderTarget = true; return { s, g, cible }; })();
  const cams = [0, 1].map(() => new THREE.PerspectiveCamera()), taille = new THREE.Vector2();
  function range() { for (const h of hotes) if (h) for (const m of [...h.g.children]) { h.g.remove(m); if (Object.values(couches()).includes(m)) { tete.add(m); m.visible = false; } } }
  // o : null, ou { sens: 'v' | 'h', cotes: [noms de nuages, ou null pour le maillage] x 2 }
  function regle(o) {
    const k = JSON.stringify(o || null); if (k === cle) return; cle = k; range(); etat = null; if (!o) return;
    const c = couches(), pareils = o.cotes[0] && JSON.stringify(o.cotes[0]) === JSON.stringify(o.cotes[1]);
    o.cotes.forEach((L, i) => { if (L && !(i && pareils)) for (const n of L) if (c[n]) { tete.remove(c[n]); hote(i).g.add(c[n]); } });
    etat = { sens: o.sens, qui: o.cotes.map((L, i) => !L ? -1 : i && pareils ? 0 : i) };
  }
  function dessine() {
    if (!etat) return false; renderer.getSize(taille); const v = etat.sens === 'v', L = taille.x, H = taille.y, w = v ? L / 2 : L, h = v ? H : H / 2, r = renderer.getPixelRatio();
    tete.updateMatrixWorld(true); renderer.setScissorTest(true);
    etat.qui.forEach((n, i) => {
      // le cadrage de la vue entiere est garde : une moitie etroite recule au lieu de couper le visage
      const x = v ? i * w : 0, y = v ? 0 : (1 - i) * h, a = w / h, c = cams[i], t = Math.tan(camera.fov * Math.PI / 360) * Math.max(1, Math.min(camera.aspect, .85) / a);
      c.near = camera.near; c.far = camera.far; c.aspect = a; c.fov = Math.atan(t) * 360 / Math.PI; c.updateProjectionMatrix(); camera.matrixWorld.decompose(c.position, c.quaternion, c.scale); c.updateMatrixWorld(true);
      renderer.setViewport(x, y, w, h); renderer.setScissor(x, y, w, h);
      if (n < 0) { spark.visible = false; renderer.render(scene, c); spark.visible = true; return; }
      const q = hote(n), W = Math.max(1, Math.round(w * r)), h_ = Math.max(1, Math.round(h * r)), ton = renderer.toneMapping; if (q.cible.width !== W || q.cible.height !== h_) q.cible.setSize(W, h_);
      q.g.matrix.copy(tete.matrixWorld); q.g.matrixWorldNeedsUpdate = true; for (const m of q.g.children) m.visible = true;
      renderer.toneMapping = THREE.NoToneMapping; renderer.setRenderTarget(q.cible); renderer.clear(); renderer.render(q.s, c); renderer.setRenderTarget(null); renderer.toneMapping = ton; copie(q.cible.texture);
    });
    renderer.setScissorTest(false); renderer.setViewport(0, 0, L, H); return true;
  }
  return { regle, dessine, actif: () => !!etat };
}
