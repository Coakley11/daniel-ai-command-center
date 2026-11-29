#!/usr/bin/env python3
"""Derive the AMI and Basketball Companion emblem PNGs from the approved originals.

Presentation only. The approved artwork is never redrawn: each emblem is a crop of the
original's rounded-square tile, resized with LANCZOS. An original that already carries its own
transparency (the AMI PNG) keeps its alpha exactly and is cropped to its opaque tile; an opaque
original (Basketball Companion) gets a rounded-corner mask over the dark outer background.

Outputs: branding/logos/{ami,nba}_emblem_{256,96}.png. Command Center ships the 256 px files;
the apps own the copies they serve (nba-playoff-companion-ai and Applied-mathematical-intelligence
static/branding/, plus ami_emblem_96.png beside suite_ami_brand.py in every app with AMI).

If better-quality originals are supplied later, replace the files in branding/originals,
update the crop boxes below if the framing differs, and re-run this script.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ORIGINALS = ROOT / "branding" / "originals"
LOGOS = ROOT / "branding" / "logos"

# (source file, tile crop box l,t,r,b or None = the original's own alpha bounds,
#  corner radius as a fraction of the tile side or None = keep the original's alpha)
SPECS = {
    "ami": ("AMI_Approved_Logo.png", None, None),
    "nba": ("Basketball_Companion_Approved_Logo.png", (37, 37, 1217, 1217), 0.15),
}
SIZES = (256, 96)


def emblem(source: Path, box: tuple[int, int, int, int] | None, radius: float | None) -> Image.Image:
    image = Image.open(source).convert("RGBA")
    if box is None:
        box = image.getchannel("A").point(lambda a: 255 if a >= 128 else 0).getbbox()
    tile = image.crop(box)
    side = max(tile.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(tile, ((side - tile.width) // 2, (side - tile.height) // 2))
    if radius is None:
        return square
    # Supersampled rounded-rectangle mask for a smooth edge.
    scale = 4
    mask = Image.new("L", (side * scale, side * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, side * scale - 1, side * scale - 1),
                                           radius=int(side * radius * scale), fill=255)
    square.putalpha(mask.resize((side, side), Image.LANCZOS))
    return square


def main() -> int:
    LOGOS.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for key, (name, box, radius) in SPECS.items():
        src = ORIGINALS / name
        master = emblem(src, box, radius)
        for size in SIZES:
            out = LOGOS / f"{key}_emblem_{size}.png"
            master.resize((size, size), Image.LANCZOS).save(out, optimize=True)
            manifest[out.name] = hashlib.sha256(out.read_bytes()).hexdigest()
        manifest[name] = hashlib.sha256(src.read_bytes()).hexdigest()
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
