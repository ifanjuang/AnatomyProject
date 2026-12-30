import { useEffect, useState } from "react";
import type { Item } from "./library";
import type { Bridge } from "./Native";
import { Hint, Tip } from "./Hint";

export type Point = { nom: string; x: number; y: number; reference: boolean };
const lenses = [24, 28, 35, 50, 85, 135];
const list = (text: string) =>
  text
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);

/** Focal length: guessed, or tried on a quick SHARP render to see the perspective. */
export function FocalTest({
  item,
  tests,
  bridge,
  blocked,
  run,
  keep,
  open,
}: {
  item: Item;
  tests: Item[];
  bridge: Bridge;
  blocked: string;
  run: (values: object) => void;
  keep: (focal: number) => void;
  open: (test: Item) => void;
}) {
  const [own, type] = useState(String(item.focal));
  const test = (focal: string) => run({ tool: "focal", focal });
  return (
    <fieldset>
      <legend>
        Focal length <Tip title="Focal length" about={bridge.help.focal} />
      </legend>
      <small>Used now · {item.focal} mm</small>
      <div className="pair">
        <button disabled={!!blocked} onClick={() => test("auto")}>
          Guess it
        </button>
        <button disabled={!!blocked} onClick={() => test("exif")}>
          Camera data
        </button>
      </div>
      <div className="trio">
        {lenses.map((mm) => (
          <button key={mm} disabled={!!blocked} onClick={() => test(mm + "mm")}>
            {mm} mm
          </button>
        ))}
      </div>
      <form
        className="mod"
        onSubmit={(e) => {
          e.preventDefault();
          test(+own + "mm");
        }}
      >
        <input
          type="number"
          aria-label="Other focal length to try, in mm"
          min={8}
          max={2000}
          step="any"
          required
          value={own}
          onChange={(e) => type(e.target.value)}
        />
        <button disabled={!!blocked}>Try</button>
      </form>
      {tests.map((t) => (
        <div className="mod" key={t.id}>
          <span>{t.name.replace("Focal test · ", "")}</span>
          <button onClick={() => open(t)}>See in 3D</button>
          <button
            aria-pressed={t.tried === item.focal}
            onClick={() => keep(t.tried!)}
          >
            Use
          </button>
        </div>
      ))}
      <small>
        Each try is a light SHARP render: turn it a little and check that nose
        and ears keep natural sizes. Compare two tries with + on the left.
      </small>
    </fieldset>
  );
}
/** Image engines run on a photo, or on part of a video. */
export function Analyses({
  item,
  bridge,
  blocked,
  run,
}: {
  item: Item;
  bridge: Bridge;
  blocked: string;
  run: (values: object) => void;
}) {
  const [picked, pick] = useState<string[]>([]),
    [words, write] = useState("person, hair"),
    [v, set] = useState({ threshold: 0.5, start: 0, duration: 3, rate: 6 });
  const video = item.kind === "video",
    number = (
      key: keyof typeof v,
      title: string,
      min: number,
      max: number,
      initial: number,
    ) => (
      <label key={key}>
        {title}{" "}
        <Tip
          title={title}
          about={bridge.help[key]}
          range={{ value: initial, min, max }}
        />
        <input
          type="number"
          min={min}
          max={max}
          step="any"
          required
          value={v[key]}
          onChange={(e) => set({ ...v, [key]: +e.target.value })}
        />
      </label>
    );
  if (!bridge.analyses.length) return null;
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run({ tool: "analyse", engines: picked, words: list(words), ...v });
      }}
    >
      <h3>Analyse the image</h3>
      {bridge.analyses.map((a) => (
        <label key={a.cle} className="check">
          <input
            type="checkbox"
            checked={picked.includes(a.cle)}
            onChange={(e) =>
              pick(
                e.target.checked
                  ? [...picked, a.cle]
                  : picked.filter((k) => k !== a.cle),
              )
            }
          />
          <span>{a.nom}</span>
          <Hint title={a.nom}>
            <p>{a.texte}</p>
          </Hint>
        </label>
      ))}
      {picked.includes("sam3") && (
        <>
          <label>
            Words <Tip title="Words" about={bridge.help.words} />
            <input
              required
              value={words}
              onChange={(e) => write(e.target.value)}
            />
          </label>
          {number("threshold", "Certainty", 0.1, 0.95, 0.5)}
        </>
      )}
      {video && (
        <>
          {number("start", "Start (s)", 0, 36000, 0)}
          {number("duration", "Duration (s)", 0.2, 120, 3)}
          {number("rate", "Images per second", 0.2, 60, 6)}
        </>
      )}
      <button className="primary" disabled={!!blocked || !picked.length}>
        Run
      </button>
      {blocked && <small>{blocked}</small>}
    </form>
  );
}
/** Scores the heads of this photo on photos no engine has seen. */
export function Likeness({
  item,
  items,
  bridge,
  blocked,
  run,
}: {
  item: Item;
  items: Item[];
  bridge: Bridge;
  blocked: string;
  run: (values: object) => void;
}) {
  const [picked, pick] = useState<string[]>([]),
    [control, choose] = useState("");
  const raw = items.filter(
      (v) => v.kind === "gs" && v.generation && !v.generation.base && !v.parent,
    ),
    heads = raw.filter((v) => v.source === item.id).length,
    photos = items.filter((v) => v.kind === "photo" && v.id !== item.id),
    others = photos.filter(
      (v) => !picked.includes(v.id) && raw.some((h) => h.source === v.id),
    );
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run({ tool: "likeness", photos: picked, control: control || null });
      }}
    >
      <h3>
        Likeness test <Tip title="Likeness test" about={bridge.help.likeness} />
      </h3>
      {!heads ? (
        <small>Generate a splat head from this photo first.</small>
      ) : !photos.length ? (
        <small>Import other photos of the same person first.</small>
      ) : (
        <>
          <small>
            {heads} head{heads > 1 && "s"} to score. Choose other photos of the
            same person:
          </small>
          {photos.map((p) => (
            <label key={p.id} className="check">
              <input
                type="checkbox"
                checked={picked.includes(p.id)}
                disabled={!picked.includes(p.id) && picked.length > 7}
                onChange={(e) => {
                  pick(
                    e.target.checked
                      ? [...picked, p.id]
                      : picked.filter((k) => k !== p.id),
                  );
                  if (control === p.id) choose("");
                }}
              />
              <span>{p.name}</span>
            </label>
          ))}
          <label>
            Control, another person{" "}
            <Tip title="Control" about={bridge.help.control} />
            <select value={control} onChange={(e) => choose(e.target.value)}>
              <option value="">None</option>
              {others.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <button className="primary" disabled={!!blocked || !picked.length}>
            Test
          </button>
          {blocked && <small>{blocked}</small>}
        </>
      )}
    </form>
  );
}
/** Follows points placed by hand on one image of the video. */
export function Tracking({
  item,
  bridge,
  blocked,
  points,
  place,
  time,
  seek,
  run,
}: {
  item: Item;
  bridge: Bridge;
  blocked: string;
  points: Point[];
  place: (points: Point[]) => void;
  time: number;
  seek: (time: number) => void;
  run: (values: object) => void;
}) {
  const [v, set] = useState({
    duration: 3,
    camera: "auto",
    pose: false,
    capture: 0,
    scale: 0,
  });
  const names = new Set(points.map((p) => p.nom));
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        run({ tool: "track", start: time, points, ...v });
      }}
    >
      <h3>Follow movement</h3>
      <small>
        Click the image to place points on sharp details: a mole, a seam, a
        button. Tick Reference on one that should stay still.
      </small>
      <label>
        Start (s){" "}
        <Tip
          title="Start"
          about={bridge.help.start}
          range={{ value: 0, min: 0 }}
        />
        <input
          type="number"
          min={0}
          max={36000}
          step={0.1}
          required
          value={time}
          onChange={(e) => {
            seek(+e.target.value);
            place([]);
          }}
        />
      </label>
      {points.map((p, i) => (
        <div className="mod" key={i}>
          <input
            aria-label={"Name of point " + (i + 1)}
            maxLength={30}
            pattern="[\w \-]+"
            required
            value={p.nom}
            onChange={(e) =>
              place(
                points.map((q, j) =>
                  j === i ? { ...q, nom: e.target.value } : q,
                ),
              )
            }
          />
          <button
            type="button"
            aria-pressed={p.reference}
            title="Movement is measured relative to this point"
            onClick={() =>
              place(
                points.map((q, j) => ({
                  ...q,
                  reference: j === i && !q.reference,
                })),
              )
            }
          >
            Reference
          </button>
          <button
            type="button"
            aria-label={"Remove " + p.nom}
            onClick={() => place(points.filter((_, j) => j !== i))}
          >
            ✕
          </button>
        </div>
      ))}
      <label>
        Duration (s){" "}
        <Tip
          title="Duration"
          about={bridge.help.duration}
          range={{ value: 3, min: 0.2, max: 120 }}
        />
        <input
          type="number"
          min={0.2}
          max={120}
          step="any"
          required
          value={v.duration}
          onChange={(e) => set({ ...v, duration: +e.target.value })}
        />
      </label>
      <label>
        Camera{" "}
        <Tip
          title="Camera"
          about={bridge.help.camera}
          range={{ value: "auto" }}
        />
        <select
          value={v.camera}
          onChange={(e) => set({ ...v, camera: e.target.value })}
        >
          <option value="auto">Auto</option>
          <option value="fixe">Fixed</option>
          <option value="mobile">Moving</option>
        </select>
      </label>
      <label className="check">
        <input
          type="checkbox"
          checked={v.pose}
          onChange={(e) => set({ ...v, pose: e.target.checked })}
        />
        <span>Use the body pose</span>
        <Tip
          title="Body pose"
          about={bridge.help.pose}
          range={{ value: false }}
        />
      </label>
      <details>
        <summary>Filming rate and scale</summary>
        <label>
          Filming rate (images/s){" "}
          <Tip
            title="Filming rate"
            about={bridge.help.capture}
            range={{ value: 0, min: 0, max: 1000 }}
          />
          <input
            type="number"
            min={0}
            max={1000}
            step="any"
            required
            value={v.capture}
            onChange={(e) => set({ ...v, capture: +e.target.value })}
          />
        </label>
        <label>
          Millimetres per pixel{" "}
          <Tip
            title="Millimetres per pixel"
            about={bridge.help.scale_mm}
            range={{ value: 0, min: 0, max: 100 }}
          />
          <input
            type="number"
            min={0}
            max={100}
            step="any"
            required
            value={v.scale}
            onChange={(e) => set({ ...v, scale: +e.target.value })}
          />
        </label>
      </details>
      <button
        className="primary"
        disabled={
          !!blocked ||
          names.size !== points.length ||
          !points.some((p) => !p.reference)
        }
      >
        {points.some((p) => !p.reference)
          ? "Follow the points"
          : "Place a point first"}
      </button>
      {blocked && <small>{blocked}</small>}
      {item.track && <small>Result of an earlier tracking.</small>}
    </form>
  );
}
/** One image of the video, upright, where points are placed. */
export function Frame({
  url,
  points,
  place,
}: {
  url: string;
  points: Point[];
  place: (points: Point[]) => void;
}) {
  const [state, set] = useState("loading");
  useEffect(() => set("loading"), [url]);
  return (
    <div className="frame">
      <img
        alt="Image where the tracking starts"
        src={url}
        onLoad={() => set("")}
        onError={() => set("failed")}
        onClick={(e) => {
          if (points.length >= 12) return;
          const r = e.currentTarget.getBoundingClientRect();
          let n = 1;
          while (points.some((p) => p.nom === "point " + n)) n++;
          place([
            ...points,
            {
              nom: "point " + n,
              x: (e.clientX - r.left) / r.width,
              y: (e.clientY - r.top) / r.height,
              reference: false,
            },
          ]);
        }}
      />
      {points.map((p, i) => (
        <i
          key={i}
          data-reference={p.reference}
          style={{ left: p.x * 100 + "%", top: p.y * 100 + "%" }}
        >
          {p.nom}
        </i>
      ))}
      {state && (
        <p role="status">
          {state === "loading"
            ? "Reading the video…"
            : "This moment of the video cannot be read."}
        </p>
      )}
    </div>
  );
}
