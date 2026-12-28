"""Do repeated takes of one subject agree? Reads exported tracks and compares them marker by marker."""
import csv
import html
import json
import re
from pathlib import Path

from .export import SCHEMA

# measure -> (label, unit, accepted gap, True when that gap is a share of the mean). From TEST_PROTOCOL.md,
# except the joint slope, which is a proposal of the same kind.
LIMITS = {"frequence": ("Fréquence", "Hz", .5, False), "amortissement": ("Amortissement", "", .1, False),
          "amplitude": ("Creux à crête vertical", "mm", .15, True), "pente": ("Suit l'articulation", "mm/10°", .25, True)}
COLUMNS = ("sujet", "geste", "repere", "mesure", "unite", "prises", "valeurs", "moyenne", "ecart", "ecart_accepte", "verdict", "remarque")


def gesture(name):
    """"face_A1" and "face_A2" are two takes of "face_A"."""
    return re.sub(r"[\s_.-]*\d+$", "", name.strip()) or name.strip()


def read(folder):
    """Every export found under a folder, in the order of the paths."""
    out = []
    for path in sorted(Path(folder).rglob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        if isinstance(data, dict) and data.get("schema") == SCHEMA and "analysis" in data:
            out.append(data)
    if not out:
        raise ValueError("Aucun export du suivi dans ce dossier")
    return out


def _measures(data, name):
    """{measure: (value or None, why it is missing, joint)} for one marker of one take."""
    found = data["analysis"]["moteurs"]

    def part(engine):
        value = found.get(engine)
        return value if isinstance(value, dict) else {}

    out = {}
    swing = part("ballottement").get(name)
    if isinstance(swing, dict):
        good = swing.get("exploitable")
        for key, source in (("frequence", "frequence_Hz"), ("amortissement", "amortissement")):
            out[key] = (swing[source], "", "") if good else (None, swing.get("reason", "non exploitable"), "")
    heights = part("amplitudes").get("points", {}).get(name, {}).get("SI")
    if isinstance(heights, dict):
        out["amplitude"] = (heights.get("creux_a_crete_mm"), heights.get("erreur", ""), "")
    joint = part("articulations").get(name)
    joint = joint.get("vertical_mm") if isinstance(joint, dict) else None
    if isinstance(joint, dict):
        out["pente"] = ((joint["par_10_deg"], "", joint["articulation"]) if joint.get("exploitable")
                        else (None, joint.get("erreur", "mal expliqué par l'angle"), ""))
    return out


def compare(exports):
    """One line per subject, gesture, marker and measure."""
    groups = {}
    for data in exports:
        clip = data.get("clip") or {}
        name = clip.get("name") or Path(data["video"]).stem
        key = (clip.get("subject", ""), gesture(name), data.get("settings", ""))
        take = (data["video"], clip.get("first", 0), clip.get("last", data["frames"]))
        # the same part of the same video analysed twice is not a second take
        groups.setdefault(key, {}).setdefault(take, (name, data))
    lines = []
    for (subject, move, settings), takes in sorted(groups.items()):
        names, exported = zip(*takes.values())
        rates, scales = {round(d["fps"]) for d in exported}, {d["scale"]["source"] for d in exported}
        notes = []
        if len(rates) > 1:
            notes.append("cadences différentes : " + ", ".join(map(str, sorted(rates))) + " images/s")
        if min(rates) < 60:
            notes.append("moins de 60 images/s")
        markers = dict.fromkeys(n for d in exported for n, t in d["tracks"].items() if t["role"] != "reference")
        for marker in markers:
            each = [_measures(d, marker) for d in exported]
            for measure, (_, unit, limit, relative) in LIMITS.items():
                found = [m.get(measure) for m in each]
                if all(f is None for f in found):
                    continue
                found = [f or (None, "non calculé", "") for f in found]
                values = [f[0] for f in found]
                known, said = [v for v in values if v is not None], list(notes)
                said += [f"{n} : {f[1]}" for n, f in zip(names, found) if f[0] is None]
                if measure in ("amplitude", "pente") and scales != {"mesuree"}:
                    said.append("échelle non mesurée : millimètres indicatifs")
                line = dict(sujet=subject, geste=move, reglages=settings, repere=marker, mesure=measure, unite=unit,
                            prises=list(names), valeurs=values, moyenne=None, ecart=None)
                line["ecart_accepte"] = f"{limit * 100:.0f} %" if relative else f"{limit:g} {unit}".strip()
                joints = {f[2] for f in found if f[2]}
                if known:
                    line["moyenne"] = round(sum(known) / len(known), 3)
                if not subject:
                    line["verdict"] = "à compléter"
                    said.insert(0, "sujet non renseigné : rien ne dit que c'est la même personne")
                elif len(takes) < 2:
                    line["verdict"] = "à compléter"
                    said.insert(0, "une seule prise")
                elif len(known) < len(values):
                    line["verdict"] = "non mesurable"
                elif len(joints) > 1:
                    line["verdict"] = "désaccord"
                    said.insert(0, "articulations différentes : " + ", ".join(sorted(joints)))
                else:
                    gap = max(known) - min(known)
                    line["ecart"] = round(gap, 3)
                    accepted = limit * abs(line["moyenne"]) if relative else limit
                    line["verdict"] = "concordent" if gap <= accepted + 1e-9 else "désaccord"
                    if len(joints) == 1:
                        said.insert(0, "articulation : " + joints.pop())
                line["remarque"] = " ; ".join(said)
                lines.append(line)
    return lines


def _number(value):
    return "–" if value is None else f"{value:g}".replace(".", ",")


def _gap(line):
    """The gap, also as a share of the mean when that is how it is judged."""
    shown = _number(line["ecart"])
    if LIMITS[line["mesure"]][3] and line["ecart"] is not None and line["moyenne"]:
        shown += f" ({_number(round(100 * line['ecart'] / abs(line['moyenne']), 1))} %)"
    return shown


def write(folder, lines):
    """bilan.csv for a spreadsheet and bilan.html to read; returns the page."""
    folder = Path(folder)
    with open(folder / "bilan.csv", "w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, COLUMNS + ("reglages",), restval="")
        writer.writeheader()
        for line in lines:
            row = {k: "" if v is None else v for k, v in line.items()}
            writer.writerow(dict(row, prises=" | ".join(line["prises"]),
                                 valeurs=" | ".join("" if v is None else str(v) for v in line["valeurs"])))
    marks = {"concordent": ("ok", "✓"), "désaccord": ("ko", "✗"), "non mesurable": ("na", "?"), "à compléter": ("na", "…")}
    body, last = [], None
    for line in lines:
        key = (line["sujet"], line["geste"], line["reglages"])
        if key != last:
            if last is not None:
                body.append("</table></div>")
            last = key
            title = f"{line['sujet'] or 'Sujet non renseigné'} · {line['geste']}"
            body.append(f"<h2>{html.escape(title)}</h2><p>{html.escape(line['reglages'])}</p><div><table><tr><th>Repère<th>Mesure"
                        + "".join(f"<th class=n>{html.escape(n)}" for n in line["prises"]) + "<th class=n>Écart<th class=n>Accepté<th>Verdict<th>Remarque")
        kind, sign = marks[line["verdict"]]
        label = LIMITS[line["mesure"]][0] + (f" ({line['unite']})" if line["unite"] else "")
        body.append(f"<tr><td>{html.escape(line['repere'])}<td>{html.escape(label)}"
                    + "".join(f"<td class=n>{_number(v)}" for v in line["valeurs"])
                    + f"<td class=n>{_gap(line)}<td class=n>{line['ecart_accepte'].replace('.', ',')}"
                    f"<td class={kind}>{sign} {line['verdict']}<td class=r>{html.escape(line['remarque'])}")
    body.append("</table></div>" if lines else "<p>Aucun repère mesuré.</p>")
    page = folder / "bilan.html"
    page.write_text("""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>Bilan par sujet</title><style>
body{font:15px system-ui;color:#20262e;background:#f6f7f9;max-width:1200px;margin:24px auto;padding:0 16px}
h2{margin:28px 0 2px;font-size:19px}p{margin:2px 0 8px;color:#5a6470}div{overflow-x:auto}
table{border-collapse:collapse;background:#fff;width:100%}th,td{padding:7px 10px;border-bottom:1px solid #e3e6ea;text-align:left}
.n{text-align:right;font-variant-numeric:tabular-nums}.ok{color:#0a6b2d;font-weight:600}.ko{color:#b3261e;font-weight:600}
.na{color:#6b5200;font-weight:600}td{white-space:nowrap}.r{color:#5a6470;font-size:13px;white-space:normal;min-width:220px}</style>
<h1>Bilan par sujet</h1><p>Compare des prises d'un même geste. Un accord montre que la mesure se répète, pas qu'elle est exacte.</p>
""" + "\n".join(body) + "\n</html>\n", encoding="utf-8")
    return page


def report(folder):
    """Compare all exports of a folder; returns the lines and the page."""
    lines = compare(read(folder))
    return lines, write(folder, lines)
