"""Section animation from measured simulation frames, no temporal interpolation."""
from pathlib import Path
import subprocess
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from paired_press import REGIONS


def draw(data, i):
    im = Image.new("RGB", (1080, 620), "#f4f6fa")
    pen = ImageDraw.Draw(im)

    def label(x, y, s, size=17, color="#153046"):
        font = ImageFont.truetype("DejaVuSans.ttf", size)
        pen.text((x, y), s, fill=color, font=font)

    phase = "Approche" if i < 40 else "Maintien" if i < 60 else "Retrait" if i < 80 else "Rebond et amortissement"
    label(26, 13, "Contact symétrique  /  "+phase, 26)
    label(902, 15, f"{i*5:03d} ms   •   × ⅛", 20)
    label(27, 55, "FEM dynamique   •   Gravité ↓   •   25 % de graisse en profondeur   •   Coupes synthétiques", 17)
    for k, (name, a) in enumerate(data.items()):
        left = 20 + k*350
        cx = left+168
        pen.rounded_rectangle((left, 98, left+336, 544), 14, fill="white")
        label(left+14, 111, REGIONS[name][0], 20)
        grid = a["grid"]
        section = a["frames"][i, grid[len(grid)//2]][:, :, [2, 1]]
        scale = [1640, 1450, 1980][k]
        for sign in (-1, 1):
            points = section * [scale*sign, -scale] + [cx, 290]
            for j in range(len(points)-1):
                for lo, hi, color in [(0, 2.5, "#bb5061"), (2.5, 3.5, "#f5b946"), (3.5, 4, "#884227")]:
                    def at(row, z):
                        l = int(z)
                        return tuple(points[row,l]+(points[row,min(4,l+1)]-points[row,l])*(z-l))
                    path = [lo]+[l for l in range(4) if lo < l < hi]+[hi]
                    pen.polygon([at(j,z) for z in path]+[at(j+1,z) for z in reversed(path)], fill=color)
            for row in points:
                pen.line(list(map(tuple,row)),fill="#733645")
        pen.line((cx,146,cx,431),fill="#8ea3b1")
        label(left+14, 440, f"Contact   {a['force'][i]:.2f} N", 18)
        # Displacement of one original surface marker relative to moving supports.
        from paired_motion import approach
        y = a["signal"]-np.array([1000*approach(t/200) for t in range(161)])
        label(left+14, 468, f"Surface   {y[i]:+.2f} mm", 16, "#126d73")
        pen.line((left+15,502,left+320,502), fill="#a2bcc0")
        pen.line([(left+15+t*1.9,502-z*4) for t,z in enumerate(y[:i+1])], fill="#126d73",width=3)
    label(27, 557, "● Muscle", 17, "#bb5061")
    label(151, 557, "● Graisse", 17, "#986000")
    label(281, 557, "● Peau", 17, "#884227")
    label(402, 557, "Déplacement du repère par rapport au support mobile", 16)
    a = data["arm"]
    label(27, 588, f"Pas 1/{int(a['hz'])} s   •   Amortissement {float(a['damping']):g} s⁻¹   •   Force moyenne sur 5 ms   •   Échelle propre à chaque région", 15)
    return im


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    data = {n: dict(np.load(folder/f"{n}.npz")) for n in REGIONS}
    cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "1080x620", "-r", "25", "-i", "-", "-pix_fmt", "yuv420p",
           "-c:v", "libx264", "-movflags", "+faststart", str(folder/"contact.mp4")]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for i in range(161):
            frame = draw(data, i)
            proc.stdin.write(frame.tobytes())
            if i == 55:
                frame.save(folder/"compression.png")
    if proc.returncode:
        raise RuntimeError("Video encoding failed")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(3, 1, figsize=(10, 4.7), sharex=True, sharey=True)
    for ax, (key, a), color in zip(axes, data.items(), ["#106967", "#ab571d", "#8d3964"]):
        y = a["signal"][80:]
        ax.axhline(0, color="#abbcc2", lw=.9)
        ax.plot(np.arange(len(y))*5, y, color=color, lw=1.6)
        ax.set_ylabel(REGIONS[key][0], rotation=0, ha="right", labelpad=10)
        ax.set_xlim(0, 400)
        ax.grid(axis="x", alpha=.2)
        ax.spines[["top", "right"]].set_visible(False)
    axes[-1].set_xlabel("Temps après la fin du retrait (ms)")
    fig.suptitle("Retour du repère de surface à son équilibre sous gravité (mm)\n"
                 "FEM dynamique CPU  •  volumes synthétiques  •  un échantillon toutes les 5 ms")
    fig.tight_layout()
    fig.savefig(folder/"rebond.png", dpi=110)
