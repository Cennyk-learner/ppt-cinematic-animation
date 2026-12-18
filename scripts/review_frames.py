"""Make a whole-deck contact sheet or compare three playback stills with a reference."""

import argparse
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


ASSETS = Path(__file__).resolve().parents[1] / "assets"


def natural(path):
    return [int(s) if s.isdigit() else s.casefold() for s in re.split(r"(\d+)", str(path))]


def sheet(paths, columns, width, reference=None):
    height = round(width * 9 / 16)

    def thumbnail(image):
        return ImageOps.contain(image.convert("RGB"), (width, height), Image.Resampling.LANCZOS)

    cells = []
    if reference:
        with Image.open(reference) as src:
            if src.n_frames < 3:
                raise ValueError("Use an animated reference with at least three frames")
            for ratio in (0.08, 0.5, 0.92):
                src.seek(round((src.n_frames - 1) * ratio))
                cells.append(("REF", thumbnail(src)))
    for index, path in enumerate(paths, 1):
        with Image.open(path) as im:
            label = ("START", "ACTION", "END")[index - 1] if reference else str(index)
            cells.append((label, thumbnail(im)))
    rows = (len(cells) + columns - 1) // columns
    out = Image.new("RGB", (columns * width, rows * (height + 20)), "#15191e")
    draw = ImageDraw.Draw(out)
    for n, (label, thumb) in enumerate(cells):
        x, y = n % columns * width, n // columns * (height + 20)
        draw.text((x + 5, y + 3), label, fill="white")
        out.paste(thumb, (x + (width - thumb.width) // 2, y + 20 + (height - thumb.height) // 2))
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--overview", type=Path, help="Directory with one numbered still per slide")
    mode.add_argument("--compare", type=Path, nargs=3, metavar=("START", "ACTION", "END"))
    parser.add_argument("--reference", type=Path, help="Animated WebP or name from assets/")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a fresh output file")
    if args.overview:
        if args.reference:
            parser.error("Use --reference with --compare")
        paths = sorted((p for p in args.overview.iterdir() if p.is_file() and
                        p.suffix.lower() in (".png", ".jpg", ".jpeg")), key=natural)
        if not paths:
            parser.error("No slide stills found")
        grid = sheet(paths, min(4, len(paths)), 380)
    else:
        ref = args.reference or ASSETS / "lighthouse.webp"
        if not ref.is_file():
            ref = ASSETS / ref
        grid = sheet(args.compare, 3, 480, reference=ref)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    grid.save(args.output)
    print(args.output)


if __name__ == "__main__":
    main()
