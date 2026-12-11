"""Explicit CPU optical preview; uses exactly the production rectifier."""
import argparse
from pathlib import Path
from PIL import Image
from media_io import upright_rgb
from optics import rectify


def preview(source, output, focal, distortion):
    with Image.open(source) as image:
        rgb=upright_rgb(image)
    result=Image.fromarray(rectify(rgb,focal,'brown',distortion))
    result.thumbnail((960,720), Image.Resampling.LANCZOS)
    result.save(output,format='PNG')


def main():
    p=argparse.ArgumentParser(); p.add_argument('input',type=Path);p.add_argument('output',type=Path)
    p.add_argument('--focal',type=float,required=True);p.add_argument('--distortion',required=True)
    a=p.parse_args();preview(a.input,a.output,a.focal,a.distortion)

if __name__=='__main__':main()
