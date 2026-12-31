import { useState, useEffect, useRef } from "react";
import { createPortal } from "react-dom";
import type { Item } from "./library";
import type { Help } from "./Hint";

export type Values = Record<string, string | number | boolean>;
export type Engine = {
  cle: string;
  nom: string;
  pret: boolean;
  valeurs: Values;
  fixes: string[];
  presets: { nom: string; valeurs: Values }[];
  parametres: {
    cle: string;
    nom: string;
    type: string;
    min?: number;
    max?: number;
    choix?: string[];
    aide?: string;
    /** Shown text of each raw choice. */
    labels?: Record<string, string>;
  }[];
};
/** What an engine makes and accepts. */
export type Card = {
  cle: string;
  nom: string;
  output: "mesh" | "gs" | "points";
  parts: string[];
  /** Head and body can be chosen. */
  choose: boolean;
  many: boolean;
  sequence: boolean;
  advised: number;
  whole?: boolean;
  note: string;
  repo: string | null;
  description: string;
  help: Help;
};
export type Bridge = {
  cards: Card[];
  todo: { tab: string; output: string; nom: string; needs: string }[];
  /** Engines that keep the background. */
  scene: string[];
  favourites: string[];
  /** Photo and video analyses ready here. */
  analyses: { cle: string; nom: string; texte: string }[];
  /** Ways to enlarge a photo or an orbit, with what is missing here. */
  upscale: {
    cle: string;
    nom: string;
    texte: string;
    video: boolean;
    redraw: boolean;
    manque: string[];
  }[];
  orbits: {
    cle: string;
    nom: string;
    texte: string;
    manque: string[];
    turbo: boolean;
  }[];
  /** Help of the settings shared by several tools. */
  help: Help;
  headOptions: {
    fixes: {
      cle: string;
      onglet: string;
      groupe: string;
      nom: string;
      minutes: number;
      /** Moteurs sur lesquels ce fix agit ; vide s'il faut d'autres photos. */
      moteurs: string[];
      manque: string | null;
      /** Ce que le fix corrige, quel que soit le moteur. */
      topologie: "tete" | "splats";
      /** Vrai s'il dépend des données d'un moteur précis. */
      propre: boolean;
      /** Extra photos needed, for the fixes that read them. */
      photos?: number;
      aide?: string;
      /** What the fix does. */
      texte?: string;
    }[];
    /** Fix qui remplissent les mêmes zones vides : un seul actif. */
    empty: string[];
    textures: string[];
  };
  heads: string[];
  engines: Engine[];
};
export async function read(route: string) {
  const response = await fetch(route);
  const body = await response.json();
  if (!response.ok) throw Error(body.detail);
  return body;
}
export function Diagnostics({ close }: { close: () => void }) {
  const [lines, set] = useState<string[]>([]);
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => box.current?.showModal(), []);
  useEffect(() => {
    let alive = true;
    Promise.all([
      read("/diagnostics"),
      read("/native/state")
        .then((s) => s.lignes)
        .catch((e) => [String(e)]),
    ])
      .then(([local, worker]) => {
        if (alive) set([...local, ...worker]);
      })
      .catch((e) => set([String(e)]));
    return () => {
      alive = false;
    };
  }, []);
  // hors de la page : reste fermable pendant une opération
  return createPortal(
    <dialog
      ref={box}
      aria-label="Log"
      onClose={close}
      onClick={(e) => e.target === box.current && close()}
    >
      <div className="bar">
        <h3>Log · recent requests and computations</h3>
        <button className="primary" onClick={close}>
          ✕ Close
        </button>
      </div>
      <pre>{lines.join("\n")}</pre>
      <a href="/docs" target="_blank" rel="noreferrer">
        OpenAPI documentation
      </a>
    </dialog>,
    document.body,
  );
}
/** Têtes calculées hors de ce workspace (ancienne page, autre projet). */
export function Earlier({
  names,
  disabled,
  load,
}: {
  names: string[];
  disabled: boolean;
  load: (name: string) => void;
}) {
  const [name, choose] = useState("");
  const value = names.includes(name) ? name : names[0];
  if (!names.length) return null;
  return (
    <details>
      <summary>Recover an earlier result ({names.length})</summary>
      <p>Heads computed outside this workspace. A copy is added here.</p>
      <select
        aria-label="Earlier result"
        value={value}
        onChange={(e) => choose(e.target.value)}
      >
        {names.map((n) => (
          <option key={n}>{n}</option>
        ))}
      </select>
      <button disabled={disabled} onClick={() => load(value)}>
        Add to this workspace
      </button>
    </details>
  );
}
export function Conversion({
  item,
  run,
}: {
  item: Item;
  run: (values: Values) => void;
}) {
  const [target, set] = useState("mhr");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        const d = new FormData(e.currentTarget);
        if (
          confirm(
            "Compute " +
              target +
              " again for " +
              item.native +
              "? The current result for this target will be replaced on the compute server.",
          )
        )
          run({
            vers: target,
            grain: Number(d.get("grain")),
            relief: Number(d.get("relief")),
            photos: d.has("photos"),
            sss: d.has("sss"),
            visage: d.has("visage"),
          });
      }}
    >
      <h3>Change topology</h3>
      <label>
        Target
        <select value={target} onChange={(e) => set(e.target.value)}>
          <option value="mhr">MHR</option>
          <option value="metahuman">MetaHuman</option>
        </select>
      </label>
      <small>
        Native source · {item.native}.{" "}
        {target === "mhr"
          ? "MHR LOD0 and rig required."
          : "MetaHuman FBX required."}{" "}
        Locally edited copies are not used.
      </small>
      {Object.entries({
        photos: "Photo projection",
        sss: "SSS maps",
        visage: "Face UVs",
      }).map(([k, v]) => (
        <label key={k}>
          <input type="checkbox" name={k} defaultChecked />
          {v}
        </label>
      ))}
      {Object.entries({ grain: 0.6, relief: 0.5 }).map(([k, v]) => (
        <label key={k}>
          {k === "grain" ? "Skin grain" : "Relief"}
          <input
            type="number"
            required
            name={k}
            defaultValue={v}
            min={0}
            max={1}
            step={0.05}
          />
        </label>
      ))}
      <button>Convert mesh and maps</button>
    </form>
  );
}
