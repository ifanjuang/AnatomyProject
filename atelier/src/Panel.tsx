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

/** Fix d'une tête : chacun est calculé seul, puis s'active ou se coupe comme un modificateur. */
export function Modifiers({
  base,
  items,
  bridge,
  tab,
  running,
  queue,
  blocked,
  compute,
  activate,
  together,
  open,
  empty,
}: {
  base: Item;
  items: Item[];
  bridge: Bridge;
  tab: "fix" | "details";
  running?: string;
  queue: string[];
  blocked: string;
  compute: (keys: string[]) => void;
  activate: (ids: string[]) => void;
  together: (values: Values) => void;
  open: (item: Item) => void;
  empty: () => void;
}) {
  const [picked, choose] = useState<string[]>([]);
  const before: Values = base.generation?.valeurs ?? {},
    [size, resize] = useState(String(before.texture ?? "2048"));
  if (!known(base, bridge))
    return (
      <p>
        Objet calculé avant les sorties brutes : ses fix étaient actifs sans
        être notés. Refaire une génération depuis l’onglet Génération pour
        repartir d’une base brute.
      </p>
    );
  const fixes = fixesOf(base, bridge, tab),
    mods = items.filter((v) => v.parent === base.id && v.modifier),
    on = mods.filter((v) => v.active),
    made = (key: string) => mods.filter((v) => v.modifier === key).at(-1),
    busy = (key: string) => running === key || queue.includes(key),
    free = fixes.filter((f) => !made(f.cle) && !busy(f.cle) && !before[f.cle]),
    chosen = picked.filter((k) => free.some((f) => f.cle === k)),
    resized = size !== String(before.texture ?? "2048");
  const toggle = (id: string) =>
    activate(
      on.some((v) => v.id === id)
        ? on.filter((v) => v.id !== id).map((v) => v.id)
        : [...on.map((v) => v.id), id],
    );
  return (
    <>
      {Array.from(new Set(fixes.map((f) => f.groupe))).map((group) => (
        <fieldset key={group}>
          <legend>{group}</legend>
          {fixes
            .filter((f) => f.groupe === group)
            .map((f) => {
              const mod = made(f.cle);
              return mod ? (
                <div className="mod" key={f.cle} data-on={!!mod.active}>
                  <button
                    role="switch"
                    aria-checked={!!mod.active}
                    aria-label={f.nom}
                    onClick={() => toggle(mod.id)}
                  >
                    {mod.active ? "Actif" : "Coupé"}
                  </button>
                  <span>{f.nom}</span>
                  <button onClick={() => open(mod)}>Voir seul</button>
                </div>
              ) : (
                <label key={f.cle} className="check">
                  <input
                    type="checkbox"
                    disabled={busy(f.cle) || !!before[f.cle]}
                    checked={chosen.includes(f.cle) || !!before[f.cle]}
                    onChange={(e) =>
                      choose(
                        e.target.checked
                          ? [...picked, f.cle]
                          : picked.filter((k) => k !== f.cle),
                      )
                    }
                  />
                  <span>
                    {f.nom}
                    {running === f.cle ? (
                      <small>calcul en cours</small>
                    ) : queue.includes(f.cle) ? (
                      <small>en attente</small>
                    ) : (
                      !!before[f.cle] && <small>déjà dans l’objet</small>
                    )}
                  </span>
                </label>
              );
            })}
        </fieldset>
      ))}
      <button
        className="primary"
        disabled={!chosen.length || !bridge}
        onClick={() => {
          compute(chosen);
          choose([]);
        }}
      >
        Calculer{" "}
        {chosen.length > 1 ? "ces " + chosen.length + " fix" : "le fix"}
      </button>
      <small>
        Chaque fix est calculé seul, l’un après l’autre, puis s’active ou se
        coupe sans recalcul. La base n’est jamais modifiée.
      </small>
      {queue.length > 0 && (
        <button onClick={empty}>Annuler l’attente ({queue.length})</button>
      )}
      {on.length > 0 && (
        <button onClick={() => activate([])}>
          Tout couper : voir la base brute
        </button>
      )}
      {tab === "details" && (
        <label>
          Taille de la texture
          <select value={size} onChange={(e) => resize(e.target.value)}>
            {bridge.headOptions.textures.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      )}
      {(on.length > 1 || resized) && (
        <>
          <button
            disabled={!!blocked}
            onClick={() =>
              together({
                ...before,
                ...Object.fromEntries(on.map((v) => [v.modifier!, true])),
                texture: size,
              })
            }
          >
            Calculer l’ensemble en une fois
          </button>
          <small>
            {blocked ||
              "À l’écran, les fix actifs sont additionnés. Ce calcul les refait ensemble et crée un maillage à exporter."}
          </small>
        </>
      )}
    </>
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
