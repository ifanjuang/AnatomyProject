import { useState } from "react";
export const identity = [0, 0, 0, 0, 0, 0, 1, 1, 1];
export function Fix({
  pose,
  save,
}: {
  pose: number[];
  save: (p: number[]) => void;
}) {
  const [draft, set] = useState(pose.map(String));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        save(draft.map(Number));
      }}
    >
      <h3>Fix · Transformation</h3>
      {["Position", "Rotation (°)", "Échelle"].map((title, i) => (
        <fieldset key={title}>
          <legend>{title}</legend>
          <div className="axes">
            {["X", "Y", "Z"].map((axis, n) => {
              const k = i * 3 + n;
              return (
                <label key={k}>
                  {axis}
                  <input
                    type="number"
                    step="any"
                    min={i === 2 ? 0.0001 : undefined}
                    required
                    value={draft[k]}
                    onChange={(e) =>
                      set(draft.map((v, j) => (j === k ? e.target.value : v)))
                    }
                  />
                </label>
              );
            })}
          </div>
        </fieldset>
      ))}
      <small>
        Transformation de scène uniquement · le fichier source est conservé.
      </small>
      <button>Appliquer</button>
      <button
        type="button"
        onClick={() => {
          set(identity.map(String));
          save(identity);
        }}
      >
        Réinitialiser
      </button>
    </form>
  );
}
