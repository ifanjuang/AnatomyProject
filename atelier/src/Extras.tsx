import { useEffect, useState } from "react";
import { read, type Bridge } from "./Native";
import type { Item } from "./library";
import { plain, type Hair } from "./hair";
import { segmentKey } from "./family";
import type { Shapes } from "./face";
import { Tip } from "./Hint";

const common = [
  "Hair",
  "Face skin",
  "Eyes",
  "Glasses",
  "Hat",
  "Earrings",
  "Beard",
  "Clothing",
  "Hands",
  "Background",
];
/** Hide or isolate parts found by name on any result. */
export function Segment({
  bridge,
  mesh,
  compute,
}: {
  bridge: Bridge;
  mesh: boolean;
  compute: (key: string) => void;
}) {
  const [picked, pick] = useState<string[]>([]),
    [more, write] = useState(""),
    [mode, choose] = useState("hide"),
    [threshold, limit] = useState(40);
  const words = [...picked, ...more.split(",").map((v) => v.trim())].filter(
      Boolean,
    ),
    known = common.filter((w) => !mesh || w !== "Background");
  return (
    <details>
      <summary>
        Hide or isolate parts{" "}
        <Tip title="Hide or isolate" about={bridge.help.segment_words} />
      </summary>
      <div className="pair">
        <button
          type="button"
          aria-pressed={mode === "hide"}
          onClick={() => choose("hide")}
        >
          Hide
        </button>
        <button
          type="button"
          aria-pressed={mode === "keep"}
          onClick={() => choose("keep")}
        >
          Keep only
        </button>
      </div>
      <div className="chips">
        {known.map((w) => (
          <button
            type="button"
            key={w}
            aria-pressed={picked.includes(w)}
            onClick={() =>
              pick(
                picked.includes(w)
                  ? picked.filter((k) => k !== w)
                  : [...picked, w],
              )
            }
          >
            {w}
          </button>
        ))}
      </div>
      <label>
        Other words, separated by commas
        <input
          value={more}
          placeholder="necklace, scarf"
          onChange={(e) => write(e.target.value)}
        />
      </label>
      <label>
        Agreement between views · {threshold}%{" "}
        <Tip
          title="Agreement between views"
          about={bridge.help.segment_threshold}
          range={{ value: 40, min: 10, max: 90, unit: "%" }}
        />
        <input
          type="range"
          min={10}
          max={90}
          step={5}
          value={threshold}
          onChange={(e) => limit(+e.target.value)}
        />
      </label>
      <button
        className="primary"
        disabled={!words.length || words.length > 8}
        onClick={() => compute(segmentKey(mode, threshold, words))}
      >
        {words.length > 8
          ? "8 words at most"
          : words.length
            ? `${mode === "hide" ? "Hide" : "Keep only"} ${words.join(", ").toLowerCase()} · about 1 min`
            : "Choose at least one part"}
      </button>
      <small>
        {mesh
          ? "On a mesh this removes triangles: what was hidden leaves a hole. Lashes and other separate parts stay."
          : "The original splats are kept: turn the fix off to see them again."}
      </small>
    </details>
  );
}
const fine: [keyof Hair, string, number, number][] = [
  ["densite", "Density", 5, 100],
  ["epaisseur", "Thickness", 10, 400],
  ["longueur", "Length", 10, 150],
  ["force", "Colour amount", 0, 100],
  ["clarte", "Lightness", -100, 100],
];
/** Fine hair of the face, one curve per hair, driven by a length map. */
export function FuzzPanel({
  bridge,
  made,
  length,
  busy,
  compute,
  adjust,
  open,
  regrow,
}: {
  bridge: Bridge;
  made?: Item;
  length?: Item;
  busy: boolean;
  compute: () => void;
  adjust: (item: Item, hair: Hair, done: boolean) => void;
  open: (map: Item) => void;
  regrow: () => void;
}) {
  const hair = { ...plain, densite: 100, ...made?.hair };
  return (
    <details>
      <summary>Fine hair</summary>
      {!made ? (
        <>
          <small>
            Adds the short hairs of the skin. Colour is taken from the hair on
            the head, or from the eyebrows. Length, density and direction are
            plausible, not measured.
          </small>
          <button onClick={compute}>Add fine hair · about 10 s</button>
        </>
      ) : (
        <>
          <label className="force">
            Colour
            <input
              type="color"
              value={hair.couleur}
              onChange={(e) =>
                adjust(
                  made,
                  {
                    ...hair,
                    couleur: e.target.value,
                    force: hair.force || 100,
                  },
                  true,
                )
              }
            />
          </label>
          {fine.map(([key, title, min, max]) => {
            const unit = key === "clarte" ? "" : "%",
              set = (e: { currentTarget: HTMLInputElement }, done: boolean) =>
                adjust(made, { ...hair, [key]: +e.currentTarget.value }, done);
            return (
              <label key={key}>
                {title} · {hair[key]}
                {unit}{" "}
                <Tip
                  title={title}
                  about={bridge.help[key]}
                  range={{
                    value: key === "densite" ? 100 : plain[key],
                    min,
                    max,
                    unit,
                  }}
                />
                <input
                  type="range"
                  min={min}
                  max={max}
                  value={hair[key]}
                  onChange={(e) => set(e, false)}
                  onPointerUp={(e) => set(e, true)}
                  onKeyUp={(e) => set(e, true)}
                />
              </label>
            );
          })}
          <div className="pair">
            <button
              onClick={() => adjust(made, { ...plain, densite: 100 }, true)}
            >
              Original settings
            </button>
            {length && (
              <button onClick={() => open(length)}>Edit the length map</button>
            )}
          </div>
          {length && (
            <button disabled={busy} onClick={regrow}>
              {length.versions?.length
                ? "Grow again from the edited map"
                : "Compute again with the hair colour"}
            </button>
          )}
          <small>Length map · black is no hair, white is 10 mm.</small>
        </>
      )}
    </details>
  );
}
/** Teeth, tongue and expressions, moved live. */
export function FacePanel({
  made,
  list,
  compute,
  dose,
}: {
  made?: Item;
  /** Address of the list of expressions. */
  list?: string;
  compute: () => void;
  dose: (item: Item, weights: Record<string, number>, done: boolean) => void;
}) {
  const [shapes, set] = useState<Shapes>(),
    [failed, fail] = useState("");
  useEffect(() => {
    if (list)
      read(list)
        .then(set)
        .catch((e) => fail(String(e.message)));
  }, [list]);
  const weights = made?.morphs ?? {},
    all = shapes?.morphs ?? [];
  return (
    <details>
      <summary>Expressions and teeth</summary>
      {!made ? (
        <>
          <small>
            Replaces the closed mouth with teeth, gums and tongue from the GNM
            model, and adds expressions. Teeth have a generic colour.
          </small>
          <button onClick={compute}>
            Add expressions and teeth · about 5 s
          </button>
        </>
      ) : (
        <>
          {failed && <p role="alert">{failed}</p>}
          {Array.from(new Set(all.map((m) => m.group))).map((group) => (
            <fieldset key={group}>
              <legend>{group}</legend>
              {all
                .filter((m) => m.group === group)
                .map((m) => {
                  const value = Math.round((weights[m.id] ?? 0) * 100),
                    move = (
                      e: { currentTarget: HTMLInputElement },
                      done: boolean,
                    ) =>
                      dose(
                        made,
                        { ...weights, [m.id]: +e.currentTarget.value / 100 },
                        done,
                      );
                  return (
                    <label key={m.id}>
                      {m.name} · {value}%
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={value}
                        onChange={(e) => move(e, false)}
                        onPointerUp={(e) => move(e, true)}
                        onKeyUp={(e) => move(e, true)}
                      />
                    </label>
                  );
                })}
            </fieldset>
          ))}
          <button onClick={() => dose(made, {}, true)}>Neutral face</button>
          <small>
            Eyelashes, eyebrow hairs and fine hair do not follow the skin yet.
          </small>
        </>
      )}
    </details>
  );
}
