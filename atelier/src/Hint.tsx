import { useId, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";

export type Help = Record<string, { use: string; rec: string }>;
/** Bounds shown under the explanation; they come from the compute server. */
export type Range = {
  value?: unknown;
  min?: number;
  max?: number;
  unit?: string;
};
const shown = (v: unknown, unit = "") =>
  v === true ? "on" : v === false ? "off" : v === "" ? "empty" : v + unit;

/** Small "i": explanation on hover, focus or tap. */
export function Hint({
  title,
  children,
  icon,
}: {
  title: string;
  children: React.ReactNode;
  icon?: React.ReactNode;
}) {
  const [at, place] = useState<{
      left: number;
      top?: number;
      bottom?: number;
    }>(),
    ref = useRef<HTMLSpanElement>(null),
    id = useId();
  function open() {
    const r = ref.current!.getBoundingClientRect(),
      left = Math.max(8, Math.min(r.right - 280, innerWidth - 288));
    place(
      r.top > innerHeight / 2
        ? { left, bottom: innerHeight - r.top + 6 }
        : { left, top: r.bottom + 6 },
    );
  }
  return (
    <span
      ref={ref}
      className="hint"
      role="button"
      tabIndex={0}
      aria-label={"About " + title}
      aria-describedby={at && id}
      onPointerEnter={open}
      onPointerLeave={() => place(undefined)}
      onFocus={open}
      onBlur={() => place(undefined)}
      onKeyDown={(e) => e.key === "Escape" && place(undefined)}
      onClick={(e) => {
        // inside a label or a summary: explains, never ticks nor folds
        e.preventDefault();
        e.stopPropagation();
        open();
      }}
    >
      {icon ?? <Info />}
      {at &&
        createPortal(
          <div role="tooltip" id={id} className="bubble" style={at}>
            <b>{title}</b>
            {children}
          </div>,
          document.body,
        )}
    </span>
  );
}
/** Help of one setting: use, default, bounds, advice. */
export function Tip({
  title,
  about,
  range = {},
}: {
  title: string;
  about?: { use: string; rec: string };
  range?: Range;
}) {
  if (!about) return null;
  const { value, min, max, unit } = range,
    facts = [
      value !== undefined && ["Default", shown(value, unit)],
      min !== undefined && ["Minimum", min + (unit ?? "")],
      max !== undefined && max < 2 ** 31 - 1 && ["Maximum", max + (unit ?? "")],
      about.rec && ["Recommended", about.rec],
    ].filter(Boolean) as [string, string][];
  return (
    <Hint title={title}>
      <p>{about.use}</p>
      {facts.map(([k, v]) => (
        <div key={k}>
          <i>{k}</i> {v}
        </div>
      ))}
    </Hint>
  );
}
