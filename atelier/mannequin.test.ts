// node --test mannequin.test.ts : les zones du mannequin sont celles du serveur, toutes visibles, et le clic suit la règle validée
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  ZONES,
  clicked,
  drawing,
  figure,
  owner,
  shortcut,
  target,
  wording,
  zonesIn,
} from "./src/mannequin.ts";

const both = { both: true, keep: false };
test("every zone can be reached on both figures", () => {
  for (const who of ["woman", "man"] as const) {
    assert.equal(
      new Set(figure(who).faces.map((f) => f.key)).size,
      ZONES.length,
    );
    const seen = new Set<string>();
    for (const back of [false, true])
      for (const turn of [-60, -30, 0, 30, 60])
        for (const zoom of [true, false])
          drawing(who, back, turn, zoom).list.forEach((f) => seen.add(f.key));
    assert.deepEqual(
      ZONES.filter((k) => !seen.has(k)),
      [],
    );
  }
});
test("same names as the server", () => {
  const py = readFileSync(new URL("./native.py", import.meta.url), "utf8");
  for (const k of zonesIn(true))
    assert.ok(py.includes(`"${k.split(":")[1]}"`), k);
  assert.ok(zonesIn(false).every((k) => k[1] === "f"));
});
test("whole part, then one zone, then more", () => {
  const all = zonesIn(true);
  let s = clicked({ zones: [], focus: "head" }, "hf:nose:L", all, both);
  assert.equal(wording(s.zones, all), "whole head");
  s = clicked(s, "hf:nose:L", all, both);
  assert.deepEqual(s.zones, ["hf:nose:L", "hf:nose:R"]);
  s = clicked(s, "hf:lips:R", all, both);
  assert.equal(wording(s.zones, all), "nose, lips");
  s = clicked(s, "hf:nose:R", all, both);
  assert.equal(wording(s.zones, all), "lips");
  const neck = clicked(s, "bf:neck:L", all, both);
  assert.ok(
    neck.focus === "body" && neck.zones.every((k) => k.includes("neck")),
  );
  assert.ok(
    clicked(s, "bf:neck:L", all, { both: true, keep: true }).zones.includes(
      "hf:lips:L",
    ),
  );
  assert.deepEqual(
    clicked(s, "hf:eye:L", all, { both: false, keep: false }).zones.slice(-1),
    ["hf:eye:L"],
  );
  // hors de la tête : la personne revient, les zones restent ; la tête se rouvre comme on l'a laissée
  assert.deepEqual(
    clicked({ zones: s.zones, focus: "body" }, "hf:chin:L", all, {
      ...both,
      block: true,
    }),
    { zones: s.zones, focus: "head" },
  );
  assert.equal(
    wording(clicked(s, "hf:chin:L", all, { ...both, block: true }).zones, all),
    "whole head",
  );
  assert.deepEqual(target(s, "hf:eye:L", all, true), ["hf:eye:L", "hf:eye:R"]);
  assert.equal(target(s, "bf:neck:L", all, true).length, 4);
  assert.equal(clicked(s, "hb:crown:L", zonesIn(false), both), s);
});
test("the top layer wins, an off layer does not", () => {
  const a = { on: true, zones: ["hf:eye:L"] },
    b = { on: true, zones: ["hf:eye:L", "hf:nose:L"] };
  assert.equal(owner([a, b], "hf:eye:L"), a);
  assert.equal(owner([{ ...a, on: false }, b], "hf:eye:L"), b);
  assert.equal(owner([a, b], "hf:chin:L"), undefined);
  assert.equal(shortcut("Eyes", zonesIn(false)).length, 4);
});
