import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { flat, type Axis } from "./warp";
import { Tip } from "./Hint";
export const identity = [0, 0, 0, 0, 0, 0, 1, 1, 1];
type Group = {
  title: string;
  unit?: string;
  /** Place des lignes dans les valeurs envoyées. */
  at: number[];
  min: number;
  max: number;
  step: number;
  use: string;
  rec?: string;
  rows: string[];
};
/** Neuf valeurs de position, puis les déformations autour de l'axe du visage. */
const moves: Group[] = [
  {
    title: "Position",
    unit: "m",
    at: [0, 1, 2],
    min: -0.5,
    max: 0.5,
    step: 0.001,
    use: "Moves the object, in metres. X is sideways, Y up, Z towards you. The slider covers half a metre; type a larger number if needed.",
    rows: ["X", "Y", "Z"],
  },
  {
    title: "Rotation",
    unit: "°",
    at: [3, 4, 5],
    min: -180,
    max: 180,
    step: 0.5,
    use: "Turns the object around its origin, in degrees.",
    rows: ["X", "Y", "Z"],
  },
  {
    title: "Scale",
    at: [6, 7, 8],
    min: 0.5,
    max: 2,
    step: 0.005,
    use: "Makes the object larger or smaller. 1 is the original size.",
    rows: ["X", "Y", "Z"],
  },
];
const bends: Group[] = [
  {
    title: "Trapezoid",
    at: [0, 1],
    min: -0.5,
    max: 0.5,
    step: 0.005,
    use: "Width: widens the top of the face and narrows the bottom, or the reverse. Corrects a camera held above or below. Depth: forehead forward and chin back, or the reverse.",
    rec: "within ±0.1",
    rows: ["Width", "Depth"],
  },
  {
    title: "Skew",
    unit: "°",
    at: [2, 3, 4],
    min: -45,
    max: 45,
    step: 0.5,
    use: "Slides the top of the face sideways, or forwards and backwards, without turning it. Eye line: tilts the line of the eyes while the chin-forehead axis stays in place.",
    rec: "within ±5",
    rows: ["Sideways", "Front-back", "Eye line"],
  },
  {
    title: "Twist",
    unit: "°",
    at: [7],
    min: -90,
    max: 90,
    step: 1,
    use: "Turns the forehead one way and the chin the other, around the chin-forehead axis. The line of the eyes does not move. The value is the angle between chin and forehead.",
    rec: "within ±10",
    rows: ["Vertical"],
  },
  {
    title: "Bend",
    unit: "°",
    at: [5, 6],
    min: -90,
    max: 90,
    step: 1,
    use: "Curves the face around its axis, sideways or forwards and backwards. Corrects a face that leans in an arc.",
    rec: "within ±10",
    rows: ["Sideways", "Front-back"],
  },
];
/** Bornes des déformations, dans l'ordre des valeurs envoyées. */
const limit = flat.map((_, k) => bends.find((b) => b.at.includes(k))!.max);

export function Transform({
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
    // un réglage enregistré avant Twist a une valeur de moins
    [curved, shape] = useState(flat.map((v, k) => String(warp[k] ?? v)));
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
      w.every((v, k) => Math.abs(v) <= limit[k])
    )
      live(p, w);
  }
  const edit = (k: number, value: string) =>
      change(
        draft.map((v, j) =>
          j === k || (linked && k > 5 && j > 5) ? value : v,
        ),
      ),
    curve = (k: number, value: string) =>
      change(
        draft,
        curved.map((v, j) => (j === k ? value : v)),
      );
  const same =
    draft.every((v, k) => Number(v) === identity[k]) &&
    curved.every((v) => Number(v) === 0);
  const group = (
    { title, unit, at, min, max, step, use, rec = "", rows }: Group,
    values: string[],
    neutral: number[],
    put: (k: number, value: string) => void,
    strict: boolean,
  ) => (
    <fieldset key={title}>
      <legend>
        {title + (unit ? ` (${unit})` : "")}{" "}
        <Tip
          title={title}
          about={{ use, rec }}
          range={{ value: neutral[at[0]], min, max }}
        />
      </legend>
      {title === "Scale" && (
        <label>
          <input
            type="checkbox"
            checked={linked}
            onChange={(e) => link(e.target.checked)}
          />{" "}
          Keep proportions (untick to stretch one axis)
        </label>
      )}
      {rows.map((row, n) => {
        const k = at[n],
          name = title + " " + row;
        return (
          <div className="slide" key={row}>
            <span>{row}</span>
            <input
              type="range"
              aria-label={name + " slider"}
              min={min}
              max={max}
              step={step}
              value={Number(values[k]) || 0}
              onChange={(e) => put(k, e.target.value)}
            />
            <input
              type="number"
              aria-label={name}
              step="any"
              min={strict ? min : title === "Scale" ? 0.0001 : undefined}
              max={strict ? max : undefined}
              required
              value={values[k]}
              onChange={(e) => put(k, e.target.value)}
            />
            <button
              type="button"
              title={`Reset ${name} to ${neutral[k]}`}
              aria-label={"Reset " + name}
              disabled={values[k] !== "" && Number(values[k]) === neutral[k]}
              onClick={() => put(k, String(neutral[k]))}
            >
              <RotateCcw />
            </button>
          </div>
        );
      })}
    </fieldset>
  );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        apply(draft.map(Number), curved.map(Number));
      }}
    >
      <h3>Live transform</h3>
      {moves.map((g) => group(g, draft, identity, edit, false))}
      {axis ? (
        <>
          <small>
            {axis.approche
              ? "No face found: the settings below turn around the centre of the object."
              : "The settings below turn around the face axis: chin-forehead in green, pupil line in red."}
          </small>
          {bends.map((g) => group(g, curved, flat, curve, true))}
        </>
      ) : find ? (
        <>
          <button type="button" onClick={find}>
            Find the face axis
          </button>
          <small>
            Needed for trapezoid, skew, twist and bend. Looks for the chin,
            forehead and pupils, about 5 s.
          </small>
        </>
      ) : (
        <small>
          Trapezoid, skew, twist and bend need splats or a head generated here:
          the chin, forehead and pupils must be known.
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
        Reset all
      </button>
    </form>
  );
}
