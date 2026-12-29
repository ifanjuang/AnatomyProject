import type { Item } from "./library";
import type { Bridge } from "./Native";

/** Fix qui se remplacent au lieu de s'additionner (même règle que native.py). */
export function family(key: string, empty: string[]) {
  if (empty.includes(key)) return "vide";
  if (key.startsWith("cheveux_")) return "cheveux";
  if (key === "poils" || key === "expressions") return key;
  if (/^(seg|ia|recette)_/.test(key)) return "splats";
  if (key === "peau_photo" || key === "peau_avatar") return "couleur";
  if (/^(completer|visage)_|^net$/.test(key) && key !== "visage_contour")
    return "splats";
  return key.startsWith("iris_") ? "iris" : undefined;
}
/** Entire pieces worn by the head, not a difference with it. */
export const piece = (key?: string | null) =>
  /^cheveux_|^(poils|expressions)$/.test(key ?? "");
/** Key of a segmentation fix, same rule as native.py. */
export const segmentKey = (mode: string, threshold: number, words: string[]) =>
  `seg_${mode}_${Math.round(threshold)}_` +
  words
    .map((w) =>
      w
        .toLowerCase()
        .replace(/[^a-z0-9]+/g, "-")
        .replace(/^-|-$/g, ""),
    )
    .filter(Boolean)
    .slice(0, 8)
    .join("_");
/** Pile affichée de haut en bas : l'ordre choisi à la main ; sinon les fix qui recouvrent, puis les plus récents. */
export function stacked(mods: Item[], empty: string[]) {
  const rank = (v: Item) => v.order ?? (family(v.modifier!, empty) ? -2 : -1);
  return mods
    .map((v, i) => ({ v, i }))
    .sort((a, b) => rank(a.v) - rank(b.v) || b.i - a.i)
    .map(({ v }) => v);
}
/** Déplace un élément dans la liste. */
export function moved(ids: string[], id: string, to: number) {
  const left = ids.filter((v) => v !== id);
  return [...left.slice(0, to), id, ...left.slice(to)];
}
/** Onglet où se règle un fix déjà calculé. */
export function tabOf(key: string, bridge?: Bridge) {
  if (/^(cheveux|iris)_|^(poils|expressions)$/.test(key)) return "details";
  if (/^(seg|ia)_/.test(key)) return "fix";
  return bridge?.headOptions.fixes.find((f) => f.cle === key)?.onglet ?? "fix";
}
export const tabName = {
  fix: "Fix",
  details: "Details",
  materiaux: "Materials",
} as const;
export type Side = keyof typeof tabName;
export const titleOf = (item: Item) => item.name.replace("Fix · ", "");

/** Fix actifs après un appui ; un seul par famille. */
export function toggled(mods: Item[], mod: Item, empty: string[]) {
  const on = mods.filter((v) => v.active && v.id !== mod.id);
  if (mod.active) return on.map((v) => v.id);
  const kind = family(mod.modifier!, empty);
  return [
    ...on.filter((v) => !kind || family(v.modifier!, empty) !== kind),
    mod,
  ].map((v) => v.id);
}
