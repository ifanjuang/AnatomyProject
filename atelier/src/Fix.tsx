import { useState } from "react";
import { flat, type Axis } from "./warp";
export const identity = [0, 0, 0, 0, 0, 0, 1, 1, 1];
const parts = [
  { title: "Position (m)", min: -0.5, max: 0.5, step: 0.001 },
  { title: "Rotation (°)", min: -180, max: 180, step: 0.5 },
  { title: "Échelle", min: 0.5, max: 2, step: 0.005 },
];
const bends = [
  { title: "Trapèze · largeur (haut +, bas −)", max: 0.5, step: 0.005 },
  { title: "Trapèze · profondeur (haut +, bas −)", max: 0.5, step: 0.005 },
  { title: "Cisaillement de côté (°)", max: 45, step: 0.5 },
  { title: "Cisaillement avant-arrière (°)", max: 45, step: 0.5 },
  { title: "Cisaillement de la ligne des yeux (°)", max: 45, step: 0.5 },
  { title: "Courbure de côté (°)", max: 90, step: 1 },
  { title: "Courbure avant-arrière (°)", max: 90, step: 1 },
];
export function Fix({
  pose,
  warp,
  axis,
  find,
  splat,
  live,
  apply,
}: {
  pose: number[];
  warp: number[];
  axis?: Axis;
  find?: () => void;
  splat: boolean;
  live: (pose: number[], warp: number[]) => void;
  apply: (pose: number[], warp: number[]) => void;
}) {
  const [draft, set] = useState(pose.map(String)),
    [linked, link] = useState(true),
    [curved, shape] = useState(warp.map(String));
  function change(next: string[], bent = curved) {
    set(next);
    shape(bent);
    const p = next.map(Number),
      w = bent.map(Number);
    if (
      next.every((v) => v !== "") &&
      p.every(Number.isFinite) &&
      Math.min(...p.slice(6)) > 0 &&
      bent.every((v) => v !== "") &&
      w.every((v, k) => Math.abs(v) <= bends[k].max)
    )
      live(p, w);
  }
  const edit = (k: number, value: string) =>
    change(
      draft.map((v, j) => (j === k || (linked && k > 5 && j > 5) ? value : v)),
    );
  const same =
    draft.every((v, k) => Number(v) === identity[k]) &&
    curved.every((v) => Number(v) === 0);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        apply(draft.map(Number), curved.map(Number));
      }}
    >
      <h3>Transformation en direct</h3>
      {parts.map(({ title, ...range }, i) => (
        <fieldset key={title}>
          <legend>{title}</legend>
          {i === 2 && (
            <label>
              <input
                type="checkbox"
                checked={linked}
                onChange={(e) => link(e.target.checked)}
              />{" "}
              Garder les proportions (décocher pour étirer un seul axe)
            </label>
          )}
          {["X", "Y", "Z"].map((axis, n) => {
            const k = i * 3 + n;
            return (
              <div className="slide" key={k}>
                <span>{axis}</span>
                <input
                  type="range"
                  aria-label={title + " " + axis + " curseur"}
                  {...range}
                  value={Number(draft[k]) || 0}
                  onChange={(e) => edit(k, e.target.value)}
                />
                <input
                  type="number"
                  aria-label={title + " " + axis}
                  step="any"
                  min={i === 2 ? 0.0001 : undefined}
                  required
                  value={draft[k]}
                  onChange={(e) => edit(k, e.target.value)}
                />
              </div>
            );
          })}
        </fieldset>
      ))}
      <h3>Déformation du visage</h3>
      {axis ? (
        <>
          <small>
            {axis.approche
              ? "Visage non reconnu : le pivot est pris au centre de l’objet."
              : "Pivot : axe menton-front en vert, ligne des pupilles en rouge, centre entre les pupilles."}
          </small>
          {bends.map(({ title, max, step }, k) => (
            <label key={title}>
              {title}
              <div className="slide">
                <span />
                <input
                  type="range"
                  aria-label={title + " curseur"}
                  min={-max}
                  max={max}
                  step={step}
                  value={Number(curved[k]) || 0}
                  onChange={(e) =>
                    change(
                      draft,
                      curved.map((v, j) => (j === k ? e.target.value : v)),
                    )
                  }
                />
                <input
                  type="number"
                  aria-label={title}
                  min={-max}
                  max={max}
                  step="any"
                  required
                  value={curved[k]}
                  onChange={(e) =>
                    change(
                      draft,
                      curved.map((v, j) => (j === k ? e.target.value : v)),
                    )
                  }
                />
              </div>
            </label>
          ))}
        </>
      ) : find ? (
        <>
          <button type="button" onClick={find}>
            Trouver l’axe du visage
          </button>
          <small>
            Cherche le menton, le front et les pupilles, environ 5 s. Trapèze,
            cisaillement et courbure tournent autour de cet axe.
          </small>
        </>
      ) : (
        <small>
          Disponible pour des splats ou une tête générée ici : il faut connaître
          le menton, le front et les pupilles.
        </small>
      )}
      <small>
        {splat
          ? "Appliquer crée un nouveau splat sous celui-ci. L’original ne change pas."
          : "Appliquer garde ce réglage. Le fichier ne change pas ; la déformation passe dans la version finale."}
      </small>
      <button className="primary" disabled={splat && same}>
        {splat ? "Appliquer : créer un splat modifié" : "Appliquer"}
      </button>
      <button
        type="button"
        onClick={() => change(identity.map(String), flat.map(String))}
      >
        Réinitialiser
      </button>
    </form>
  );
}
