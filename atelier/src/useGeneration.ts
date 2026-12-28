import { useEffect, useState } from "react";
import type { Item } from "./library";
import { read } from "./Native";

type Waiting = { space: string; base: string; cle: string };
type Ticket = {
  nom: string;
  space: string;
  source: string;
  request?: {
    base?: string | null;
    valeurs?: Record<string, string | number | boolean>;
  };
};
export function useGeneration(
  space: string,
  busy: boolean,
  set: React.Dispatch<React.SetStateAction<Item[]>>,
  note: (msg: string) => void,
) {
  const [job, track] = useState<Ticket | null>(null);
  const [progress, report] = useState("");
  const [paused, pause] = useState(false);
  const [retry, check] = useState(0);
  const [queue, line] = useState<Waiting[]>([]);
  useEffect(() => {
    if (busy || paused) return;
    let stopped = false,
      timer: number;
    async function poll() {
      try {
        if (!job) {
          const pending = await read("/native/job");
          if (stopped) return;
          line(pending?.fixes ?? []);
          if (pending?.nom) track(pending);
          // atelier occupé ailleurs : la file attend
          else if (pending) timer = window.setTimeout(poll, 5000);
          return;
        }
        const response = await fetch(
          "/native/job/" + encodeURIComponent(job.nom),
          { method: "POST" },
        );
        const state = await response.json();
        if (stopped) return;
        if (response.status === 409) {
          timer = window.setTimeout(poll, 2500);
          return;
        }
        if (response.status === 404) {
          track(null);
          report("");
          if (space === job.space) {
            const items: Item[] = await read(
              "/api/" + encodeURIComponent(space),
            );
            if (!stopped) set(items);
          }
          return;
        }
        if (!response.ok) throw Error(state.detail);
        if (state.phase === "running") {
          report("Calcul · " + state.seconds + " s");
          timer = window.setTimeout(poll, 2500);
          return;
        }
        if (state.phase === "unknown")
          throw Error("Résultat introuvable sur le worker");
        if (state.phase === "done") {
          if (space === job.space) {
            const items: Item[] = await read(
              "/api/" + encodeURIComponent(space),
            );
            if (!stopped) set(items);
          }
          note("Résultat enregistré dans " + job.space + " · " + job.nom);
        } else note("Échec du calcul · " + job.nom + " · consulter le journal");
        report("");
        track(null);
      } catch (e) {
        if (!stopped) {
          report(String(e));
          pause(true);
        }
      }
    }
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
    };
  }, [job, space, busy, paused, retry, set, note]);
  function resume() {
    pause(false);
    report("");
    check((n) => n + 1);
  }
  /** Retire un fix de l'attente. */
  async function empty(base: string, cle: string) {
    await fetch("/native/queue?" + new URLSearchParams({ base, cle }), {
      method: "DELETE",
    });
    line((old) => old.filter((q) => q.base !== base || q.cle !== cle));
    resume();
  }
  async function detach() {
    if (
      !job ||
      !confirm("Retirer le suivi ? Le calcul et les fichiers seront conservés.")
    )
      return;
    try {
      const response = await fetch(
        "/native/job/" + encodeURIComponent(job.nom),
        { method: "DELETE" },
      );
      if (!response.ok) throw Error("Synchronisation occupée");
      track(null);
      resume();
    } catch (e) {
      report(String(e));
    }
  }
  return { job, progress, paused, resume, detach, queue, empty };
}
