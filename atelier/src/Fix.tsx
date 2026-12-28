import { useState } from "react";
export const identity = [0, 0, 0, 0, 0, 0, 1, 1, 1];
const parts = [
  { title: "Position (m)", min: -0.5, max: 0.5, step: 0.001 },
  { title: "Rotation (°)", min: -180, max: 180, step: 0.5 },
  { title: "Échelle", min: 0.5, max: 2, step: 0.005 },
];
export function Fix({
  pose,
  splat,
  live,
  apply,
}: {
  pose: number[];
  splat: boolean;
  live: (p: number[]) => void;
  apply: (p: number[]) => void;
}) {
  const [draft, set] = useState(pose.map(String)),
    [linked, link] = useState(true);
  function change(next: string[]) {
    set(next);
    const p = next.map(Number);
    if (
      next.every((v) => v !== "") &&
      p.every(Number.isFinite) &&
      Math.min(...p.slice(6)) > 0
    )
      live(p);
  }
  const edit = (k: number, value: string) =>
    change(
      draft.map((v, j) => (j === k || (linked && k > 5 && j > 5) ? value : v)),
    );
  const same = draft.every((v, k) => Number(v) === identity[k]);
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        apply(draft.map(Number));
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
      <small>
        {splat
          ? "Appliquer crée un nouveau splat sous celui-ci. L’original ne change pas."
          : "Appliquer place l’objet dans la scène. Son fichier ne change pas."}
      </small>
      <button className="primary" disabled={splat && same}>
        {splat ? "Appliquer : créer un splat modifié" : "Appliquer"}
      </button>
      <button type="button" onClick={() => change(identity.map(String))}>
        Réinitialiser
      </button>
    </form>
  );
}
