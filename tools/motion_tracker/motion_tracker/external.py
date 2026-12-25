"""Results of external motion tools: Sports2D (run or read) and OpenCap (read only)."""
import subprocess
from pathlib import Path

import numpy as np


def read_mot(path):
    """OpenSim .mot/.sto table: (time, {column: values}, in_degrees)."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    try:
        end = next(i for i, line in enumerate(lines) if line.strip().lower() == "endheader")
    except StopIteration:
        raise ValueError("Fichier .mot sans « endheader »") from None
    degrees = any(line.strip().lower() == "indegrees=yes" for line in lines[:end])
    names = [c.strip() for c in lines[end + 1].split("\t")]
    rows = [line.split("\t") for line in lines[end + 2:] if line.strip()]
    table = np.array([[float(v) if v.strip() else np.nan for v in row[:len(names)]] for row in rows])
    if not names or names[0].lower() != "time" or not len(table):
        raise ValueError("Première colonne « time » attendue")
    return table[:, 0], {name: table[:, i] for i, name in enumerate(names) if i}, degrees


def read_trc(path):
    """OpenSim .trc marker file: (time, {marker: (n, 3)}, units)."""
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) < 6 or not lines[0].startswith("PathFileType"):
        raise ValueError("Ce n'est pas un fichier .trc")
    meta = dict(zip(lines[1].split("\t"), lines[2].split("\t")))
    names = [n.strip() for n in lines[3].split("\t")[2:] if n.strip()]
    rows = []
    for line in lines[5:]:
        cells = line.split("\t")
        if len(cells) > 2 and cells[0].strip().isdigit():
            cells += [""] * (2 + 3 * len(names) - len(cells))
            rows.append([float(v) if v.strip() else np.nan for v in cells[1:2 + 3 * len(names)]])
    table = np.array(rows)
    if not len(table):
        raise ValueError("Fichier .trc vide")
    return table[:, 0], {n: table[:, 1 + 3 * i:4 + 3 * i] for i, n in enumerate(names)}, meta.get("Units", "")


def _values(array):
    return [None if not np.isfinite(v) else round(float(v), 4) for v in array]


def load(paths):
    """Merge .mot and .trc files into one JSON-ready block, kept in their own units and times."""
    out = []
    for path in map(Path, paths):
        if path.suffix.lower() == ".trc":
            time, markers, units = read_trc(path)
            out.append(dict(file=path.name, type="marqueurs", units=units, time_s=_values(time),
                            markers={n: [_values(row) for row in v] for n, v in markers.items()}))
        elif path.suffix.lower() in (".mot", ".sto"):
            time, columns, degrees = read_mot(path)
            out.append(dict(file=path.name, type="angles", degrees=degrees, time_s=_values(time),
                            columns={n: _values(v) for n, v in columns.items()}))
        else:
            raise ValueError(f"Format non pris en charge : {path.suffix}")
    return out


def run_sports2d(video, result_dir, command="sports2d"):
    """Run an installed Sports2D (BSD-3-Clause) and return its .mot and .trc files."""
    result_dir = Path(result_dir)
    result_dir.mkdir(parents=True, exist_ok=True)
    process = subprocess.run(
        [command, "-i", str(Path(video).resolve()), "-r", str(result_dir.resolve()), "-R", "false", "-G", "false",
         "--save_graphs", "false", "-V", "false", "-I", "false", "-P", "true", "-c", "true", "-A", "true",
         "-n", "1", "--person_ordering_method", "greatest_displacement"],
        cwd=result_dir, capture_output=True, text=True, errors="replace")
    files = sorted(result_dir.rglob("*.mot")) + sorted(result_dir.rglob("*_px_*.trc"))
    if process.returncode or not files:
        raise RuntimeError("Sports2D a échoué : " + (process.stderr or process.stdout)[-800:])
    return files
