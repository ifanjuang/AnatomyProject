// Deux mesures que les maps ne contiennent pas, pour le mode WebGPU : epaisseur par sommet et creux lus dans la normal map.

// Epaisseur : distance jusqu'a la surface d'en face, en partant d'un sommet vers l'interieur (meme unite que les positions).
// pos et nor : Float32Array (xyz) ; index : indices des triangles. Au-dela de `max`, ou sans rien en face, la valeur est `max`.
export function epaisseurs(pos, nor, index, max = 0.03) {
  const nv = pos.length / 3, nt = index.length / 3, c = max / 3, grille = new Map(), cle = (i, j, k) => i + ',' + j + ',' + k, vu = new Uint32Array(nt), out = new Float32Array(nv).fill(max);
  for (let t = 0; t < nt; t++) {
    const b = [0, 1, 2].map(a => [pos[3 * index[3 * t] + a], pos[3 * index[3 * t + 1] + a], pos[3 * index[3 * t + 2] + a]]).map(v => [Math.floor(Math.min(...v) / c), Math.floor(Math.max(...v) / c)]);
    for (let i = b[0][0]; i <= b[0][1]; i++) for (let j = b[1][0]; j <= b[1][1]; j++) for (let k = b[2][0]; k <= b[2][1]; k++) { const q = cle(i, j, k); let l = grille.get(q); if (!l) grille.set(q, l = []); l.push(t); }
  }
  for (let s = 0; s < nv; s++) {
    const L = Math.hypot(nor[3 * s], nor[3 * s + 1], nor[3 * s + 2]) || 1, d = [-nor[3 * s] / L, -nor[3 * s + 1] / L, -nor[3 * s + 2] / L], o = [pos[3 * s], pos[3 * s + 1], pos[3 * s + 2]];
    const depart = max * 0.002; let cellule = '';
    for (let u = 0; u <= max + c; u += c / 4) {
      const q = cle(...[0, 1, 2].map(a => Math.floor((o[a] + d[a] * u) / c))); if (q === cellule) continue; cellule = q;
      for (const t of grille.get(q) || []) {
        if (vu[t] === s + 1) continue; vu[t] = s + 1;
        const A = 3 * index[3 * t], B = 3 * index[3 * t + 1], C = 3 * index[3 * t + 2];
        const e1 = [pos[B] - pos[A], pos[B + 1] - pos[A + 1], pos[B + 2] - pos[A + 2]], e2 = [pos[C] - pos[A], pos[C + 1] - pos[A + 1], pos[C + 2] - pos[A + 2]];
        const p = [d[1] * e2[2] - d[2] * e2[1], d[2] * e2[0] - d[0] * e2[2], d[0] * e2[1] - d[1] * e2[0]], det = e1[0] * p[0] + e1[1] * p[1] + e1[2] * p[2]; if (Math.abs(det) < 1e-14) continue;
        const v = [o[0] - pos[A], o[1] - pos[A + 1], o[2] - pos[A + 2]], a = (v[0] * p[0] + v[1] * p[1] + v[2] * p[2]) / det; if (a < -1e-6 || a > 1 + 1e-6) continue;
        const r = [v[1] * e1[2] - v[2] * e1[1], v[2] * e1[0] - v[0] * e1[2], v[0] * e1[1] - v[1] * e1[0]], g = (d[0] * r[0] + d[1] * r[1] + d[2] * r[2]) / det; if (g < -1e-6 || a + g > 1 + 1e-6) continue;
        const h = (e2[0] * r[0] + e2[1] * r[1] + e2[2] * r[2]) / det; if (h > depart && h < out[s]) out[s] = h;
      }
      if (out[s] <= u) break;                       // rien de plus proche dans les cellules suivantes
    }
  }
  return out;
}

// Creux : la ou les normales convergent (pores, plis). rgba : pixels de la normal map glTF (+Y vers le haut de l'image).
// Rend un gris par pixel : 255 = a plat, plus sombre = creux.
export function creux(rgba, l, h, gain = 3, limite = 0.6) {
  const out = new Uint8ClampedArray(l * h), n = (x, y, c) => rgba[4 * (Math.min(h - 1, Math.max(0, y)) * l + Math.min(l - 1, Math.max(0, x))) + c] / 127.5 - 1;
  for (let y = 0; y < h; y++) for (let x = 0; x < l; x++) {
    const v = -(n(x + 1, y, 0) - n(x - 1, y, 0)) + (n(x, y + 1, 1) - n(x, y - 1, 1));
    out[y * l + x] = 255 * (1 - Math.min(limite, Math.max(0, v * gain)));
  }
  return out;
}
