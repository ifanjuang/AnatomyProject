import { useState } from "react";
import { flat, type Axis } from "./warp";
export const identity = [0, 0, 0, 0, 0, 0, 1, 1, 1];
const parts = [
  { title: "Position (m)", min: -0.5, max: 0.5, step: 0.001 },
  { title: "Rotation (°)", min: -180, max: 180, step: 0.5 },
  { title: "Scale", min: 0.5, max: 2, step: 0.005 },
];
const bends = [
  { title: "Trapezoid · width (top +, bottom −)", max: 0.5, step: 0.005 },
  { title: "Trapezoid · depth (top +, bottom −)", max: 0.5, step: 0.005 },
  { title: "Skew sideways (°)", max: 45, step: 0.5 },
  { title: "Skew front to back (°)", max: 45, step: 0.5 },
  { title: "Skew of the eye line (°)", max: 45, step: 0.5 },
  { title: "Bend sideways (°)", max: 90, step: 1 },
  { title: "Bend front to back (°)", max: 90, step: 1 },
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
      <h3>Live transform</h3>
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
              Keep proportions (untick to stretch one axis)
            </label>
          )}
          {["X", "Y", "Z"].map((axis, n) => {
            const k = i * 3 + n;
            return (
              <div className="slide" key={k}>
                <span>{axis}</span>
                <input
                  type="range"
                  aria-label={title + " " + axis + " slider"}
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
      <h3>Face deformation</h3>
      {axis ? (
        <>
          <small>
            {axis.approche
              ? "No face found: the pivot is the centre of the object."
              : "Pivot: chin-forehead axis in green, pupil line in red, centre between the pupils."}
          </small>
          {bends.map(({ title, max, step }, k) => (
            <label key={title}>
              {title}
              <div className="slide">
                <span />
                <input
                  type="range"
                  aria-label={title + " slider"}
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
            Find the face axis
          </button>
          <small>
            Looks for the chin, forehead and pupils, about 5 s. Trapezoid, skew
            and bend turn around this axis.
          </small>
        </>
      ) : (
        <small>
          Available for splats or a head generated here: the chin, forehead and
          pupils must be known.
        </small>
      )}
      <small>
        {splat
          ? "Apply creates a new splat under this one. The original does not change."
          : "Apply keeps this setting. The file does not change; the deformation goes into the final version."}
      </small>
      <button className="primary" disabled={splat && same}>
        {splat ? "Apply: create a modified splat" : "Apply"}
      </button>
      <button
        type="button"
        onClick={() => change(identity.map(String), flat.map(String))}
      >
        Reset
      </button>
    </form>
  );
}
