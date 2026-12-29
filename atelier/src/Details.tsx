import { useEffect, useState } from "react";
import { read } from "./Native";
import type { Item } from "./library";
import { plain, type Hair } from "./hair";
import { Tip, type Help } from "./Hint";

type Style = { id: string; cm: number };
const lengths: [string, number, number][] = [
  ["Short", 0, 15],
  ["Medium", 15, 35],
  ["Long", 35, 1000],
];
const sliders: [keyof Hair, string, number, number, string][] = [
  ["force", "Colour amount", 0, 100, "%"],
  ["clarte", "Lightness", -100, 100, ""],
  ["saturation", "Saturation", 0, 200, "%"],
  ["longueur", "Length", 10, 150, "%"],
  ["frisottis", "Frizz", 0, 100, "%"],
  ["epaisseur", "Thickness · Unreal only", 10, 400, "%"],
];
/** Coiffure : celle de la photo ou une de la bibliothèque, puis ses réglages en direct. */
export function HairPanel({
  help,
  worn,
  owned,
  compute,
  wear,
  adjust,
  groom,
}: {
  help: Help;
  /** Cheveux affichés sur la tête. */
  worn?: Item;
  /** Fix déjà calculés, à remettre sans recalcul. */
  owned: Item[];
  compute: (key: string) => void;
  wear: (item: Item) => void;
  adjust: (item: Item, hair: Hair, done: boolean) => void;
  groom: (item: Item) => string;
}) {
  const [styles, list] = useState<Style[]>(),
    [failed, fail] = useState(""),
    [size, choose] = useState(0),
    [shown, more] = useState(12);
  const hair = { ...plain, ...worn?.hair };
  function ask(key: string) {
    const made = owned.find((v) => v.modifier === key);
    if (!made) compute(key);
    else if (!made.active) wear(made);
  }
  const some = styles?.filter(
    (s) => s.cm >= lengths[size][1] && s.cm < lengths[size][2],
  );
  return (
    <>
      <h3>Hair</h3>
      {worn && (
        <>
          <label className="force">
            Colour
            <input
              type="color"
              value={hair.couleur}
              onChange={(e) =>
                adjust(
                  worn,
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
          {sliders.map(([key, title, min, max, unit]) => (
            <label key={key}>
              {title} · {hair[key]}
              {unit}{" "}
              <Tip
                title={title}
                about={help[key]}
                range={{ value: plain[key], min, max, unit }}
              />
              <input
                type="range"
                min={min}
                max={max}
                value={hair[key]}
                onChange={(e) =>
                  adjust(worn, { ...hair, [key]: +e.target.value }, false)
                }
                onPointerUp={(e) =>
                  adjust(worn, { ...hair, [key]: +e.currentTarget.value }, true)
                }
                onKeyUp={(e) =>
                  adjust(worn, { ...hair, [key]: +e.currentTarget.value }, true)
                }
              />
            </label>
          ))}
          <div className="pair">
            <button onClick={() => adjust(worn, plain, true)}>
              Original settings
            </button>
            <a className="button" href={groom(worn)} download>
              Unreal groom (.abc)
            </a>
          </div>
        </>
      )}
      <button onClick={() => ask("cheveux_photo")}>
        Hair from the photo · about 1 min
      </button>
      <details
        onToggle={(e) => {
          if (e.currentTarget.open && !styles)
            read("/native/coiffures")
              .then(list)
              .catch((err) => fail(String(err.message)));
        }}
      >
        <summary>Choose a hairstyle</summary>
        {failed && <p role="alert">{failed}</p>}
        <div className="trio">
          {lengths.map(([title], i) => (
            <button
              key={title}
              aria-pressed={i === size}
              onClick={() => {
                choose(i);
                more(12);
              }}
            >
              {title}
            </button>
          ))}
        </div>
        <div className="trio maps">
          {some?.slice(0, shown).map((s) => (
            <button
              key={s.id}
              aria-pressed={worn?.modifier === "cheveux_" + s.id}
              onClick={() => ask("cheveux_" + s.id)}
            >
              <img
                alt={"Hairstyle " + s.id}
                loading="lazy"
                src={`/native/coiffures/${s.id}.jpg`}
              />
              {Math.round(s.cm)} cm
            </button>
          ))}
        </div>
        {some && !some.length && <p>No hairstyle of this length.</p>}
        {some && some.length > shown && (
          <button onClick={() => more(shown + 12)}>
            Show more ({some.length - shown})
          </button>
        )}
        <small>
          Hairstyle from the library, tinted with the hair colour of the photo.
        </small>
      </details>
    </>
  );
}
/** Iris : automatique depuis la photo, ou pris dans la bibliothèque. */
export function EyePanel({
  help,
  compute,
}: {
  help: Help;
  compute: (key: string) => void;
}) {
  const [iris, pick] = useState("auto"),
    [colour, tint] = useState("photo"),
    [pupil, widen] = useState(38);
  return (
    <details>
      <summary>Iris</summary>
      <div className="quad maps">
        {["auto", ..."01234567"].map((n) => (
          <button key={n} aria-pressed={iris === n} onClick={() => pick(n)}>
            {n === "auto" ? (
              "Auto"
            ) : (
              <img
                alt={"Iris " + (+n + 1)}
                loading="lazy"
                src={`/native/iris/${n}.jpg`}
              />
            )}
          </button>
        ))}
      </div>
      <label>
        Colour
        <select value={colour} onChange={(e) => tint(e.target.value)}>
          <option value="photo">From the photo</option>
          <option value="iris">From the chosen iris</option>
        </select>
      </label>
      <label>
        Pupil · {pupil}% of the iris{" "}
        <Tip
          title="Pupil"
          about={help.pupil}
          range={{ value: 38, min: 20, max: 60, unit: "%" }}
        />
        <input
          type="range"
          min={20}
          max={60}
          value={pupil}
          onChange={(e) => widen(+e.target.value)}
        />
      </label>
      <button onClick={() => compute(`iris_${iris}_${colour}_${pupil}`)}>
        Apply this iris · about 1 min
      </button>
      <small>
        If the eyes are too small or blurred in the photo, pick an iris from the
        library: it is then applied with its own colour.
      </small>
    </details>
  );
}
const titles: Record<string, string> = {
  albedo: "Colour",
  normal: "Relief",
  roughness: "Roughness",
  specular: "Specular",
  iris: "Iris",
  sss: "Light under the skin",
  oeil_left: "Left eye",
  oeil_right: "Right eye",
};
export function Maps({
  maps,
  url,
  open,
}: {
  maps: Item[];
  url: (id: string) => string;
  open: (map: Item) => void;
}) {
  return (
    <>
      <h3>Maps</h3>
      <div className="pair maps">
        {maps.map((m) => {
          const role = m.name.split(".")[0];
          return (
            <button key={m.id} onClick={() => open(m)}>
              <img
                alt=""
                loading="lazy"
                src={url(m.id) + "?v=" + (m.versions?.length || 0)}
              />
              {titles[role] ?? role}
              {!!m.versions?.length && <small>edited</small>}
            </button>
          );
        })}
      </div>
      {maps.length ? (
        <small>Open a map to replace or download it.</small>
      ) : (
        <p>No map attached to this object.</p>
      )}
    </>
  );
}
