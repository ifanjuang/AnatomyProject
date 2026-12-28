import { useEffect, useState } from "react";
import { read } from "./Native";
import type { Item } from "./library";
import { plain, type Hair } from "./hair";

type Style = { id: string; cm: number };
const lengths: [string, number, number][] = [
  ["Courts", 0, 15],
  ["Mi-longs", 15, 35],
  ["Longs", 35, 1000],
];
const sliders: [keyof Hair, string, number, number, string][] = [
  ["force", "Dose de la couleur", 0, 100, " %"],
  ["clarte", "Clarté", -100, 100, ""],
  ["saturation", "Saturation", 0, 200, " %"],
  ["longueur", "Longueur", 10, 150, " %"],
  ["frisottis", "Frisottis", 0, 100, " %"],
  ["epaisseur", "Épaisseur · Unreal seulement", 10, 400, " %"],
];
/** Coiffure : celle de la photo ou une de la bibliothèque, puis ses réglages en direct. */
export function HairPanel({
  worn,
  owned,
  compute,
  wear,
  adjust,
  groom,
}: {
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
      <h3>Cheveux</h3>
      {worn && (
        <>
          <label className="force">
            Couleur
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
              {unit}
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
              Réglages d’origine
            </button>
            <a className="button" href={groom(worn)} download>
              Groom Unreal (.abc)
            </a>
          </div>
        </>
      )}
      <button onClick={() => ask("cheveux_photo")}>
        Cheveux de la photo · environ 1 min
      </button>
      <details
        onToggle={(e) => {
          if (e.currentTarget.open && !styles)
            read("/native/coiffures")
              .then(list)
              .catch((err) => fail(String(err.message)));
        }}
      >
        <summary>Choisir une coiffure</summary>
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
                alt={"Coiffure " + s.id}
                loading="lazy"
                src={`/native/coiffures/${s.id}.jpg`}
              />
              {Math.round(s.cm)} cm
            </button>
          ))}
        </div>
        {some && !some.length && <p>Aucune coiffure de cette longueur.</p>}
        {some && some.length > shown && (
          <button onClick={() => more(shown + 12)}>
            En voir plus ({some.length - shown})
          </button>
        )}
        <small>
          Coiffure de la bibliothèque, teintée avec les cheveux de la photo.
        </small>
      </details>
    </>
  );
}
/** Iris : automatique depuis la photo, ou pris dans la bibliothèque. */
export function EyePanel({ compute }: { compute: (key: string) => void }) {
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
        Couleur
        <select value={colour} onChange={(e) => tint(e.target.value)}>
          <option value="photo">Celle de la photo</option>
          <option value="iris">Celle de l’iris choisi</option>
        </select>
      </label>
      <label>
        Pupille · {pupil} % de l’iris
        <input
          type="range"
          min={20}
          max={60}
          value={pupil}
          onChange={(e) => widen(+e.target.value)}
        />
      </label>
      <button onClick={() => compute(`iris_${iris}_${colour}_${pupil}`)}>
        Poser cet iris · environ 1 min
      </button>
      <small>
        Si les yeux sont trop petits ou flous sur la photo, choisir un iris de
        la bibliothèque : il est alors posé avec sa propre couleur.
      </small>
    </details>
  );
}
const french: Record<string, string> = {
  albedo: "Couleur",
  normal: "Relief",
  roughness: "Rugosité",
  specular: "Reflet",
  iris: "Iris",
  sss: "Lumière sous la peau",
  oeil_left: "Œil gauche",
  oeil_right: "Œil droit",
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
      <h3>Cartes</h3>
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
              {french[role] ?? role}
              {!!m.versions?.length && <small>modifiée</small>}
            </button>
          );
        })}
      </div>
      {maps.length ? (
        <small>Ouvrir une carte pour la remplacer ou la télécharger.</small>
      ) : (
        <p>Aucune carte rattachée à cet objet.</p>
      )}
    </>
  );
}
