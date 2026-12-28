import { useState } from "react";
import type { Item } from "./library";
import type { Bridge, Values } from "./Native";
import { family, tabOf, titleOf, toggled, type Side } from "./family";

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
  if (head(id))
    return bridge.headOptions.fixes.filter(
      (f) => f.onglet === tab && f.topologie === "tete",
    );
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

/** Fix d'une tête pour un onglet : en haut la pile des fix calculés, en bas ceux qu'on peut ajouter. */
export function Modifiers({
  side,
  children,
  base,
  items,
  bridge,
  running,
  progress,
  queue,
  blocked,
  bare,
  strip,
  compute,
  activate,
  force,
  finish,
  together,
  open,
  cancel,
}: {
  side: Side;
  /** Contenu propre à l'onglet, entre la pile et les fix à ajouter. */
  children?: React.ReactNode;
  base: Item;
  items: Item[];
  bridge: Bridge;
  running?: string;
  progress: string;
  queue: string[];
  blocked: string;
  bare: boolean;
  strip: (bare: boolean) => void;
  compute: (keys: string[]) => void;
  activate: (ids: string[]) => void;
  force: (item: Item, value: number, done: boolean) => void;
  finish: () => void;
  together: (values: Values) => void;
  open: (item: Item) => void;
  cancel: (key: string) => void;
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
  const { fixes, empty } = bridge.headOptions,
    name = (key: string) => fixes.find((f) => f.cle === key)?.nom ?? key,
    swap = base.kind === "gs",
    engine =
      { gnm: "GNM", p3d: "Pixel3DMM" }[base.generation?.moteur ?? ""] ?? "",
    all = items.filter((v) => v.parent === base.id && v.modifier),
    here = (key: string) => tabOf(key, bridge) === side,
    mods = all.filter((v) => here(v.modifier!)),
    on = mods.filter((v) => v.active),
    lit = all.filter((v) => v.active),
    free = fixes.filter(
      (f) =>
        f.onglet === side &&
        f.topologie === (swap ? "splats" : "tete") &&
        f.moteurs.includes(base.generation?.moteur ?? "") &&
        !mods.some((v) => v.modifier === f.cle) &&
        running !== f.cle &&
        !queue.includes(f.cle) &&
        !before[f.cle],
    ),
    chosen = free.filter((f) => picked.includes(f.cle)),
    minutes = chosen.reduce((n, f) => n + f.minutes, 0);
  return (
    <>
      <div className="mod">
        <h3>
          {
            {
              fix: swap
                ? "Fix de la topologie · splats"
                : "Fix de la topologie · tête",
              details: "Détails de cette tête",
              materiaux: "Peau de cette tête",
            }[side]
          }
          <small>
            {bare
              ? "base brute affichée"
              : mods.length
                ? `${on.length} actif${on.length > 1 ? "s" : ""} sur ${mods.length}`
                : "aucun pour l’instant"}
          </small>
        </h3>
        {lit.length > 0 && !(swap && !on.length) && (
          <button aria-pressed={bare} onClick={() => strip(!bare)}>
            {bare ? "Revoir les fix" : "Voir la base"}
          </button>
        )}
      </div>
      {side === "fix" && (
        <small>
          {swap
            ? "Valables pour des splats de n’importe quel moteur. Le résultat s’affiche à la place de la base ; un seul actif à la fois."
            : "Valables pour une tête GNM ou Pixel3DMM : mêmes points, mêmes UV. Ils s’additionnent."}
        </small>
      )}
      {mods.map((mod) => (
        <div className="row" key={mod.id}>
          <div className="mod" data-on={!!mod.active}>
            <button
              role="switch"
              aria-checked={!!mod.active}
              aria-label={titleOf(mod)}
              onClick={() => {
                strip(false);
                activate(toggled(all, mod, empty));
              }}
            >
              {mod.active ? "Actif" : "Coupé"}
            </button>
            <span>{titleOf(mod)}</span>
            {family(mod.modifier!, empty) !== "cheveux" && (
              <button onClick={() => open(mod)}>Voir seul</button>
            )}
          </div>
          {mod.active &&
            !swap &&
            family(mod.modifier!, empty) !== "cheveux" && (
              <label className="force">
                Force
                <input
                  type="range"
                  min={0}
                  max={150}
                  step={5}
                  value={mod.force ?? 100}
                  onChange={(e) => force(mod, +e.target.value, false)}
                  onPointerUp={(e) => force(mod, +e.currentTarget.value, true)}
                  onKeyUp={(e) => force(mod, +e.currentTarget.value, true)}
                />
                <output>{mod.force ?? 100} %</output>
              </label>
            )}
        </div>
      ))}
      {running && here(running) && (
        <div className="row mod" role="status">
          <span>{fixName(fixes, running)}</span>
          <small>{progress || "Calcul en cours"}</small>
        </div>
      )}
      {queue.filter(here).map((key) => (
        <div className="row mod" key={key}>
          <span>{fixName(fixes, key)}</span>
          <small>en attente</small>
          <button
            aria-label={"Retirer de l’attente " + name(key)}
            onClick={() => cancel(key)}
          >
            ✕
          </button>
        </div>
      ))}
      {children}
      {side === "fix" && !swap && lit.length > 0 && (
        <>
          <button className="primary" disabled={bare} onClick={finish}>
            Créer la version finale
          </button>
          <small>
            Enregistre la tête telle qu’affichée, fix, détails et force compris,
            dans un seul fichier à exporter.
          </small>
        </>
      )}
      {free.length > 0 && side === "fix" && <h3>Ajouter des fix</h3>}
      {Array.from(new Set(free.map((f) => f.groupe))).map((group, i) => (
        <details key={group} open={i === 0}>
          <summary>
            {group} ({free.filter((f) => f.groupe === group).length})
          </summary>
          {free
            .filter((f) => f.groupe === group)
            .map((f) => (
              <label key={f.cle} className="check">
                <input
                  type="checkbox"
                  checked={picked.includes(f.cle)}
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
                  {f.propre && <small>propre à {engine}</small>}
                </span>
              </label>
            ))}
          {group === "Zones vides" && (
            <small>
              Remplit la peau que la photo ne voit pas : c’est inventé. Si
              l’autre tête n’existe pas encore, elle est créée d’abord.
            </small>
          )}
        </details>
      ))}
      {!swap && fixes.some((f) => f.onglet === side && f.manque) && (
        <small>
          Pas proposés avec une seule photo :{" "}
          {fixes
            .filter((f) => f.onglet === side && f.manque)
            .map((f) => `${f.nom.replace(/ \(.*/, "")} (${f.manque})`)
            .join(", ")}
          .
        </small>
      )}
      {free.length > 0 && (
        <button
          className={chosen.length ? "stick primary" : undefined}
          disabled={!chosen.length}
          onClick={() => {
            compute(chosen.map((f) => f.cle));
            choose([]);
          }}
        >
          {chosen.length
            ? `Calculer ${chosen.length} fix · environ ${minutes} min`
            : "Cocher des fix à calculer"}
        </button>
      )}
      {side === "fix" && !swap && (
        <>
          <h3>Fix du moteur · {engine}</h3>
          <small>
            {engine === "GNM"
              ? "Cornée et iris, propres à GNM, sont dans l’onglet Détails."
              : "Aucun fix propre à ce moteur."}
          </small>
        </>
      )}
      {side === "materiaux" && (
        <details>
          <summary>Recalcul complet depuis la photo</summary>
          <label>
            Taille de la texture
            <select value={size} onChange={(e) => resize(e.target.value)}>
              {bridge.headOptions.textures.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          </label>
          <button
            disabled={!!blocked}
            onClick={() =>
              together({
                ...before,
                ...Object.fromEntries(
                  lit
                    .filter(
                      (v) =>
                        !v.modifier!.startsWith("remplir_") &&
                        fixes.some((f) => f.cle === v.modifier),
                    )
                    .map((v) => [v.modifier!, true]),
                ),
                texture: size,
              })
            }
          >
            Recalculer avec les fix actifs
          </button>
          <small>
            {blocked ||
              "Plus long, à force 100 %. Utile pour changer la taille de la texture ou convertir en MHR ou MetaHuman. Les zones prises sur FlexAvatar ou FaceLift, les cheveux et l’iris n’y sont pas repris."}
          </small>
        </details>
      )}
    </>
  );
}
const fixName = (fixes: Bridge["headOptions"]["fixes"], key: string) => {
  const f = fixes.find((v) => v.cle === key);
  if (key.startsWith("cheveux_")) return "Cheveux";
  if (key.startsWith("iris_")) return "Iris";
  return f ? (f.groupe === "Zones vides" ? "Zones vides · " : "") + f.nom : key;
};
/** Ce qui a été demandé au moteur, en clair. */
export function Recipe({ item, bridge }: { item: Item; bridge?: Bridge }) {
  if (item.version)
    return (
      <p>
        Version finale ·{" "}
        {item.recipe?.map((r) => `${r.nom} ${r.force} %`).join(", ") ||
          "sans fix"}
      </p>
    );
  if (!item.generation)
    return <p>Objet chargé sans génération : réglages inconnus.</p>;
  const active = bridge
    ? [
        ...fixesOf(item, bridge, "fix"),
        ...fixesOf(item, bridge, "details"),
        ...fixesOf(item, bridge, "materiaux"),
      ]
        .filter((f) => item.generation!.valeurs?.[f.cle])
        .map((f) => f.nom)
    : [];
  if (
    item.modifier &&
    (item.kind === "gs" || /^(cheveux|iris)_/.test(item.modifier))
  )
    active.push(titleOf(item));
  return (
    <>
      <p>
        Moteur ·{" "}
        {{ gnm: "GNM", p3d: "Pixel3DMM" }[item.generation.moteur] ??
          bridge?.engines.find((e) => e.cle === item.generation!.moteur)?.nom ??
          item.generation.moteur}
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
