"""CLI client for the persistent Sharp2 VGGT-Omega worker."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from vggt_provider import VGGTOmegaProvider, VGGTOmegaError


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("images", nargs="*")
    p.add_argument("--output")
    p.add_argument("--url", default="http://127.0.0.1:8790")
    p.add_argument("--resolution", type=int, choices=[256,416,512], default=512)
    p.add_argument("--mode", choices=["balanced","max_size"], default="balanced")
    p.add_argument("--check", action="store_true")
    a=p.parse_args(argv)
    try:
        q=VGGTOmegaProvider(a.url)
        if a.check:
            print(json.dumps(q.health(),indent=2)); return 0
        if not a.images or not a.output: raise ValueError("images and --output are required unless --check is used")
        print(json.dumps(q.infer([Path(x) for x in a.images],Path(a.output),image_resolution=a.resolution,mode=a.mode),indent=2)); return 0
    except (VGGTOmegaError,ValueError,OSError) as e:
        print(f"ERROR: {e}"); return 2

if __name__=="__main__": raise SystemExit(main())
