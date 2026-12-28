import { useState } from "react";
import type { Item } from "./library";
import type { Bridge, Values } from "./Native";

export function Tabs({
  names,
  value,
  change,
}: {
  names: string[];
  value: string;
  change: (name: string) => void;
}) {
  return (
    <nav role="tablist" aria-label="Paramètres" className="tabs">
      {names.map((name, i) => (
        <button
          key={name}
          role="tab"
          aria-selected={name === value}
          tabIndex={name === value ? 0 : -1}
          onClick={() => change(name)}
          onKeyDown={(e) => {
            const step = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
            if (!step) return;
            const n = (i + step + names.length) % names.length;
            change(names[n]);
            (e.currentTarget.parentElement!.children[n] as HTMLElement).focus();
          }}
        >
          {name}
        </button>
      ))}
    </nav>
  );
}

export type Fixable = { cle: string; groupe: string; nom: string };
const head = (engine?: string) => engine === "gnm" || engine === "p3d";

/** Corrections du moteur qui a produit l'objet, pour un onglet. */
export function fixesOf(item: Item, bridge: Bridge, tab: string): Fixable[] {
  const id = item.generation?.moteur;
  if (head(id)) return bridge.headOptions.fixes.filter((f) => f.onglet === tab);
  const engine = bridge.engines.find((e) => e.cle === id);
  if (!engine || tab !== "fix") return [];
  return engine.parametres
    .filter((p) => engine.fixes.includes(p.cle))
    .map((p) => ({ cle: p.cle, groupe: engine.nom, nom: p.nom }));
}

/** Avant les sorties brutes, les réglages effectifs n'étaient pas enregistrés. */
export const known = (item: Item, bridge: Bridge) =>
  !head(item.generation?.moteur) ||
  bridge.headOptions.fixes.some(
    (f) => f.cle in (item.generation?.valeurs ?? {}),
  );

/** Cocher des fix puis recalculer : toujours une nouvelle génération à côté. */
export function Recalculate({
  item,
  bridge,
  tab,
  blocked,
  run,
}: {
  item: Item;
  bridge: Bridge;
  tab: "fix" | "details";
  blocked: string;
  run: (values: Values) => void;
}) {
  const fixes = fixesOf(item, bridge, tab),
    before: Values = item.generation?.valeurs ?? {},
    sized = tab === "details" && head(item.generation?.moteur),
    size = String(before.texture ?? "2048");
  const [draft, set] = useState<Values>({});
  const on = (key: string) => Boolean(draft[key] ?? before[key] ?? false);
  const changed = [
    ...fixes.filter((f) => on(f.cle) !== Boolean(before[f.cle])),
    ...(sized && String(draft.texture ?? size) !== size
      ? [{ nom: "Texture " + draft.texture }]
      : []),
  ];
  if (!fixes.length)
    return <p>Aucune correction connue pour le moteur de cet objet.</p>;
  if (!known(item, bridge))
    return (
      <p>
        Objet calculé avant les sorties brutes : ses fix étaient actifs sans
        être notés. Refaire une génération depuis l’onglet Génération pour
        repartir d’une base brute.
      </p>
    );
  const tick = (value: boolean) =>
    set({ ...draft, ...Object.fromEntries(fixes.map((f) => [f.cle, value])) });
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run({ ...before, ...draft });
      }}
    >
      <div className="pair">
        <button type="button" onClick={() => tick(true)}>
          Tout cocher
        </button>
        <button type="button" onClick={() => tick(false)}>
          Tout décocher
        </button>
      </div>
      {Array.from(new Set(fixes.map((f) => f.groupe))).map((group) => (
        <fieldset key={group}>
          <legend>{group}</legend>
          {fixes
            .filter((f) => f.groupe === group)
            .map((f) => (
              <label key={f.cle} className="check">
                <input
                  type="checkbox"
                  checked={on(f.cle)}
                  onChange={(e) => set({ ...draft, [f.cle]: e.target.checked })}
                />
                <span>
                  {f.nom}
                  {Boolean(before[f.cle]) && <small>déjà dans l’objet</small>}
                </span>
              </label>
            ))}
        </fieldset>
      ))}
      {sized && (
        <label>
          Taille de la texture
          <select
            value={String(draft.texture ?? size)}
            onChange={(e) => set({ ...draft, texture: e.target.value })}
          >
            {bridge.headOptions.textures.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      )}
      <small>
        {blocked ||
          (changed.length
            ? "Change : " + changed.map((f) => f.nom).join(", ")
            : "Cocher un seul fix à la fois permet de voir ce qu’il apporte.")}
      </small>
      <button className="primary" disabled={!!blocked || !changed.length}>
        Lancer les fix
      </button>
      <small>
        Le calcul est refait depuis la photo avec ces fix. Le résultat se range
        à gauche sous la génération de base, qui n’est jamais modifiée.
      </small>
    </form>
  );
}

/** Ce qui a été demandé au moteur, en clair. */
export function Recipe({ item, bridge }: { item: Item; bridge?: Bridge }) {
  if (!item.generation)
    return <p>Objet chargé sans génération : réglages inconnus.</p>;
  const active = bridge
    ? [...fixesOf(item, bridge, "fix"), ...fixesOf(item, bridge, "details")]
        .filter((f) => item.generation!.valeurs?.[f.cle])
        .map((f) => f.nom)
    : [];
  return (
    <>
      <p>
        Moteur · {item.generation.moteur}
        {item.generation.focale ? " · " + item.generation.focale + " mm" : ""}
      </p>
      <p>
        {bridge && !known(item, bridge)
          ? "Fix · actifs, non notés (ancienne version)"
          : active.length
            ? "Fix · " + active.join(", ")
            : "Sortie brute · aucun fix"}
      </p>
      <details>
        <summary>Paramètres demandés</summary>
        <pre>{JSON.stringify(item.generation, null, 2)}</pre>
      </details>
    </>
  );
}
