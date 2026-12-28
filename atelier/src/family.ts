import type { Item } from "./library";
import type { Bridge } from "./Native";

/** Fix qui se remplacent au lieu de s'additionner (même règle que native.py). */
export function family(key: string, empty: string[]) {
  if (empty.includes(key)) return "vide";
  if (key.startsWith("cheveux_")) return "cheveux";
  if (key === "peau_photo" || key === "peau_avatar") return "couleur";
  if (/^(completer|visage)_|^net$/.test(key) && key !== "visage_contour")
    return "splats";
  return key.startsWith("iris_") ? "iris" : undefined;
}
/** Onglet où se règle un fix déjà calculé. */
export function tabOf(key: string, bridge?: Bridge) {
  if (/^(cheveux|iris)_/.test(key)) return "details";
  return bridge?.headOptions.fixes.find((f) => f.cle === key)?.onglet ?? "fix";
}
export const tabName = {
  fix: "Fix",
  details: "Détails",
  materiaux: "Matériaux",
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
