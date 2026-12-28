import { useState, useEffect } from "react";
import type { Item } from "./library";

type Values = Record<string, string | number | boolean>;
type Engine = {
  cle: string;
  nom: string;
  pret: boolean;
  valeurs: Values;
  presets: { nom: string; valeurs: Values }[];
  parametres: {
    cle: string;
    nom: string;
    type: string;
    min?: number;
    max?: number;
    choix?: string[];
    aide?: string;
  }[];
};
export type Bridge = {
  headOptions: { flags: Record<string, string>; textures: string[] };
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
  return (
    <dialog open>
      <button onClick={close}>Fermer</button>
      <h3>Requêtes et calculs récents</h3>
      <pre>{lines.join("\n")}</pre>
      <a href="/docs" target="_blank" rel="noreferrer">
        Documentation OpenAPI
      </a>
    </dialog>
  );
}
export function Generate({
  headOptions,
  engines,
  run,
}: {
  headOptions: Bridge["headOptions"];
  engines: Engine[];
  run: (id: string, values: Values) => void;
}) {
  const [id, select] = useState("gnm"),
    [values, set] = useState<Values>({}),
    [preset, choose] = useState("");
  const engine = engines.find((e) => e.cle === id);
  const params = engine?.parametres.filter((p) => p.type !== "chemin") ?? [];
  const current = { ...engine?.valeurs, ...values };
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run(
          id,
          !engine
            ? values
            : Object.fromEntries(params.map((p) => [p.cle, current[p.cle]])),
        );
      }}
    >
      <label>
        Moteur
        <select
          value={id}
          onChange={(e) => {
            select(e.target.value);
            set({});
            choose("");
          }}
        >
          <option value="gnm">GNM</option>
          <option value="p3d">Pixel3DMM</option>
          {engines.map((m) => (
            <option key={m.cle} value={m.cle} disabled={!m.pret}>
              {m.nom}
              {!m.pret ? " · indisponible" : ""}
            </option>
          ))}
        </select>
      </label>
      {!engine &&
        Object.entries({ texture: "Texture", ...headOptions.flags }).map(
          ([key, title]) => (
            <label key={key}>
              {title}
              <select
                value={String(values[key] ?? "")}
                onChange={(e) => {
                  const next = { ...values },
                    v = e.target.value;
                  if (!v) delete next[key];
                  else next[key] = key === "texture" ? v : v === "true";
                  set(next);
                }}
              >
                <option value="">Défaut Atelier</option>
                {key === "texture" ? (
                  headOptions.textures.map((n) => <option key={n}>{n}</option>)
                ) : (
                  <>
                    <option value="true">Oui</option>
                    <option value="false">Non</option>
                  </>
                )}
              </select>
            </label>
          ),
        )}
      {engine && (
        <label>
          Preset
          <select
            value={preset}
            onChange={(e) => {
              choose(e.target.value);
              set(
                engine.presets.find((p) => p.nom === e.target.value)?.valeurs ??
                  {},
              );
            }}
          >
            <option value="">Réglages actuels</option>
            {engine.presets.map((p) => (
              <option key={p.nom}>{p.nom}</option>
            ))}
          </select>
        </label>
      )}
      {params.map((p) => {
        const change = (x: string | boolean | number) => {
          choose("");
          set({ ...values, [p.cle]: x });
        };
        const numeric = ["nombre", "entier"].includes(p.type);
        return (
          <label title={p.aide} key={p.cle}>
            {p.nom}
            {p.choix ? (
              <select
                value={String(current[p.cle])}
                onChange={(e) => change(e.target.value)}
              >
                {p.choix.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            ) : p.type === "case" ? (
              <input
                type="checkbox"
                checked={Boolean(current[p.cle])}
                onChange={(e) => change(e.target.checked)}
              />
            ) : (
              <input
                type={numeric ? "number" : "text"}
                required={numeric}
                min={p.min}
                max={p.max}
                step={p.type === "nombre" ? "any" : 1}
                value={String(current[p.cle] ?? "")}
                onChange={(e) =>
                  change(
                    numeric && e.target.value
                      ? +e.target.value
                      : e.target.value,
                  )
                }
              />
            )}
          </label>
        );
      })}
      <button>Générer avec Atelier</button>
    </form>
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
            "Recalculer " +
              target +
              " pour " +
              item.native +
              " ? Le résultat courant de cette cible sera remplacé sur le serveur Atelier.",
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
      <h3>Fix · Topologie</h3>
      <label>
        Cible
        <select value={target} onChange={(e) => set(e.target.value)}>
          <option value="mhr">MHR</option>
          <option value="metahuman">MetaHuman</option>
        </select>
      </label>
      <small>
        Source native · {item.native}.{" "}
        {target === "mhr" ? "LOD0 et rig MHR requis." : "FBX MetaHuman requis."}{" "}
        Les copies retouchées localement sont exclues.
      </small>
      {Object.entries({
        photos: "Projection photo",
        sss: "Cartes SSS",
        visage: "UV du visage",
      }).map(([k, v]) => (
        <label key={k}>
          <input type="checkbox" name={k} defaultChecked />
          {v}
        </label>
      ))}
      {Object.entries({ grain: 0.6, relief: 0.5 }).map(([k, v]) => (
        <label key={k}>
          {k}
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
      <button>Convertir mesh et maps</button>
    </form>
  );
}
